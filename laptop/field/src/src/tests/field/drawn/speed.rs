//! How long a picture takes, with programs that draw all the time. Not a test: it needs the real
//! chip and a quiet computer. `cargo test --release speed -- --ignored --nocapture`

use std::fs::File;
use std::time::{Duration, Instant};

use niri_config::{Action, Config};
use niri_ipc::field::What;
use smithay::backend::allocator::dmabuf::{AsDmabuf as _, Dmabuf};
use smithay::backend::allocator::gbm::{GbmAllocator, GbmBufferFlags, GbmDevice};
use smithay::backend::allocator::{Allocator as _, Fourcc};
use smithay::backend::egl::{EGLContext, EGLDisplay};
use smithay::backend::input::InputTime;
use smithay::backend::renderer::damage::OutputDamageTracker;
use smithay::backend::renderer::gles::{ffi, GlesRenderer, GlesTexture};
use smithay::backend::renderer::{Bind as _, ImportDma as _, ImportMem as _, Offscreen as _};
use smithay::output::Output;
use smithay::utils::{Physical, Rectangle, Size, Transform};

use super::super::{answer, asked, open, settle, word, Win, CONFIG};
use super::paint::{text, Painter};
use super::{fast_screen, pixels, TITLES};
use crate::render_helpers::{resources, shaders, RenderCtx, RenderTarget};
use crate::tests::fixture::Fixture;
use crate::utils::get_monotonic_time;

const SCREEN: (u16, u16) = (2560, 1600);
const FRAME: Duration = Duration::from_nanos(1_000_000_000 / 240);

struct Stage {
    f: Fixture,
    output: Output,
    renderer: GlesRenderer,
    screens: [GlesTexture; 2],
    tracker: OutputDamageTracker,
    query: u32,
    painters: Vec<Painter>,
    frame: usize,
}

/// Milliseconds for the frames of one scene.
#[derive(Default)]
struct Times {
    /// The engine's own thread: programs' news, and drawing.
    news: Vec<f64>,
    processor: Vec<f64>,
    /// From the first to the last thing the chip does.
    chip: Vec<f64>,
    /// The same in millions of its steps. It changes its speed all the time, so only this can be
    /// compared.
    steps: Vec<f64>,
    /// From the beginning to the finished picture.
    done: Vec<f64>,
    signals: usize,
}

impl Stage {
    fn new(config: &str) -> Self {
        let mut f = Fixture::with_config(Config::parse_mem(config).unwrap());
        f.add_output(1, SCREEN);
        fast_screen(&mut f);
        let output = f.niri_output(1);
        let mut renderer = unsafe {
            let display = EGLDisplay::new(chip()).unwrap();
            GlesRenderer::new(EGLContext::new(&display).unwrap()).unwrap()
        };
        resources::init(&mut renderer);
        shaders::init(&mut renderer);
        let size = (i32::from(SCREEN.0), i32::from(SCREEN.1));
        let screen = |renderer: &mut GlesRenderer| {
            let texture = renderer.create_buffer(Fourcc::Xrgb8888, size.into());
            texture.unwrap()
        };
        let screens = [screen(&mut renderer), screen(&mut renderer)];
        let mut query = 0;
        let get = |gl: &ffi::Gles2| unsafe {
            gl.GenQueriesEXT(1, &mut query);
            std::ffi::CStr::from_ptr(gl.GetString(ffi::RENDERER).cast()).to_owned()
        };
        println!("{:?}", renderer.with_context(get).unwrap());
        let niri = f.niri();
        niri.dmabuf_state
            .create_global::<crate::niri::State>(&niri.display_handle, renderer.dmabuf_formats());
        Self {
            tracker: OutputDamageTracker::from_output(&output),
            f,
            output,
            renderer,
            screens,
            query,
            painters: vec![],
            frame: 0,
        }
    }

    /// Pictures as programs make them on the chip.
    fn pages(&mut self, size: (i32, i32), count: usize) -> Vec<Dmabuf> {
        let mut chip = GbmAllocator::new(chip(), GbmBufferFlags::RENDERING);
        let formats = self.renderer.egl_context().dmabuf_render_formats().clone();
        let formats = formats.iter().filter(|f| f.code == Fourcc::Argb8888);
        let modifiers: Vec<_> = formats.map(|f| f.modifier).collect();
        let pages = (0..count).map(|i| {
            let (w, h) = (size.0 as u32, size.1 as u32);
            let page = chip
                .create_buffer(w, h, Fourcc::Argb8888, &modifiers)
                .unwrap();
            let mut page = page.export().unwrap();
            let data = text(size, 21., i * 7);
            let renderer = &mut self.renderer;
            let texture = renderer
                .import_memory(&data, Fourcc::Argb8888, size.into(), false)
                .unwrap();
            let mut target = renderer.bind(&mut page).unwrap();
            let size: Size<i32, Physical> = size.into();
            use smithay::backend::renderer::{Frame as _, Renderer as _};
            let mut frame = renderer
                .render(&mut target, size, Transform::Normal)
                .unwrap();
            let all = Rectangle::from_size(size);
            let src = Rectangle::from_size(texture_size(size));
            frame
                .render_texture_from_to(
                    &texture,
                    src,
                    all,
                    &[all],
                    &[],
                    Transform::Normal,
                    1.,
                    None,
                    &[],
                )
                .unwrap();
            frame.finish().unwrap().wait().unwrap();
            drop(target);
            page
        });
        pages.collect()
    }

    fn add(&mut self, win: &Win, pages: &[Dmabuf]) {
        let mut painter = Painter::new(&mut self.f, win);
        for page in pages {
            painter.add_chip(&mut self.f, page);
        }
        self.painters.push(painter);
    }

    fn frame(&mut self, times: &mut Times) {
        // The programs draw. That is their own time.
        for painter in &mut self.painters {
            self.f.client(painter.win.client).dispatch();
            if painter.may_draw() {
                painter.show(&mut self.f, (0, 0, i32::MAX, i32::MAX));
                times.signals += 1;
            }
        }

        let start = Instant::now();
        self.f.niri().queue_redraw(&self.output);
        self.f.state.server.dispatch();
        let news = start.elapsed();

        // As `Niri::redraw` and `Tty::render` do it.
        let start = Instant::now();
        let query = self.query;
        let begin = |gl: &ffi::Gles2| unsafe { gl.BeginQueryEXT(ffi::TIME_ELAPSED_EXT, query) };
        self.renderer.with_context(begin).unwrap();
        let niri = self.f.niri();
        niri.advance_animations();
        niri.clock.set_unadjusted(get_monotonic_time() + FRAME);
        niri.update_render_elements(Some(&self.output));
        let ctx = RenderCtx {
            renderer: &mut self.renderer,
            target: RenderTarget::Output,
            xray: None,
        };
        let elements = niri.render_to_vec(ctx, &self.output, true);
        let mut target = self
            .renderer
            .bind(&mut self.screens[self.frame % 2])
            .unwrap();
        let age = if self.frame < 2 { 0 } else { 2 };
        let res = self
            .tracker
            .render_output(&mut self.renderer, &mut target, age, &elements, [0.; 4])
            .unwrap();
        niri.update_primary_scanout_output(&self.output, &res.states);
        let sync = res.sync.clone();
        drop((target, elements));
        self.frame += 1;
        let processor = start.elapsed();
        let end = |gl: &ffi::Gles2| unsafe {
            gl.EndQueryEXT(ffi::TIME_ELAPSED_EXT);
            gl.Flush();
        };
        self.renderer.with_context(end).unwrap();
        let mhz = speed();
        sync.wait().unwrap();
        let done = start.elapsed();
        let mut chip = 0;
        let read = |gl: &ffi::Gles2| unsafe {
            gl.GetQueryObjectui64vEXT(query, ffi::QUERY_RESULT, &mut chip);
        };
        self.renderer.with_context(read).unwrap();

        let ms = |time: Duration| time.as_secs_f64() * 1000.;
        times.news.push(ms(news));
        times.processor.push(ms(processor));
        times.chip.push(chip as f64 / 1e6);
        if mhz > 0. {
            times.steps.push(chip as f64 / 1e9 * mhz);
        }
        times.done.push(ms(done));
    }

    /// Frames at 240 Hz. `act` happens before each of them.
    fn run(&mut self, name: &str, frames: usize, mut act: impl FnMut(&mut Self, usize)) {
        let mut times = Times::default();
        let busy = busy();
        let start = Instant::now();
        let mut next = Instant::now();
        for i in 0..frames {
            act(self, i);
            self.frame(&mut times);
            next = (next + FRAME).max(Instant::now());
            while Instant::now() < next {
                std::hint::spin_loop();
            }
        }
        let missed = start.elapsed().as_secs_f64() / FRAME.as_secs_f64() - frames as f64;
        let busy = (self::busy() - busy) / frames as f64;
        let signals = times.signals as f64 / start.elapsed().as_secs_f64();
        println!(
            "{name}: signals {signals:.0}/s, chip busy {busy:.2} ms a frame, late {missed:.0}"
        );
        for (what, mut list) in [
            ("news", times.news),
            ("processor", times.processor),
            ("chip", times.chip),
            ("steps", times.steps),
            ("done", times.done),
        ] {
            // The clock of a chip that has nothing to do says 0.
            if list.is_empty() {
                continue;
            }
            list.sort_by(f64::total_cmp);
            let at = |part: f64| list[((list.len() - 1) as f64 * part) as usize];
            println!(
                "  {what:9} {:6.2} middle {:6.2} of 99% {:6.2} worst",
                at(0.5),
                at(0.99),
                at(1.)
            );
        }
    }
}

/// The chip that draws the screen of the Predator. With two of them EGL may choose the other one.
fn chip() -> GbmDevice<File> {
    let mut file = File::options();
    let file = file.read(true).write(true).open("/dev/dri/renderD128");
    GbmDevice::new(file.unwrap()).unwrap()
}

fn texture_size(size: Size<i32, Physical>) -> Size<f64, smithay::utils::Buffer> {
    Size::from((f64::from(size.w), f64::from(size.h)))
}

/// How fast the chip runs at the moment, in MHz. It goes down when it gets hot or has little to do.
fn speed() -> f64 {
    let speed = std::fs::read_to_string("/sys/class/drm/card1/gt/gt0/rps_act_freq_mhz");
    speed.unwrap_or_default().trim().parse().unwrap_or(0.)
}

/// Milliseconds that the chip has worked for this process.
fn busy() -> f64 {
    let mut clients = std::collections::HashMap::new();
    for entry in std::fs::read_dir("/proc/self/fdinfo").unwrap().flatten() {
        let text = std::fs::read_to_string(entry.path()).unwrap_or_default();
        let get = |key: &str| {
            let line = text.lines().find_map(|line| line.strip_prefix(key))?;
            line.trim().trim_end_matches(" ns").parse::<f64>().ok()
        };
        if let Some((id, time)) = get("drm-client-id:").zip(get("drm-engine-render:")) {
            clients.insert(id as u64, time / 1e6);
        }
    }
    clients.values().sum()
}

const STOCK: &str = r##"
output "headless-1" { scale 1.5; }
hotkey-overlay { skip-at-startup; }
layout { default-column-width { proportion 0.33333; }; focus-ring { off; }; gaps 16; }
"##;

fn stock(draw: usize) {
    let mut stage = Stage::new(STOCK);
    let mut wins = vec![];
    for (i, title) in TITLES.into_iter().enumerate() {
        wins.push(open(&mut stage.f, title));
        if i % 2 == 1 {
            let state = stage.f.niri_state();
            state.do_action(Action::ConsumeOrExpelWindowLeft, false, InputTime::now());
        }
    }
    for win in &wins {
        if !asked(&mut stage.f, win).is_empty() {
            answer(&mut stage.f, win);
        }
    }
    stage
        .f
        .niri_state()
        .do_action(Action::FocusColumn(3), false, InputTime::now());
    let size = pixels(&mut stage.f, &wins[0]);
    println!("windows of {size:?}");
    for win in &wins {
        let pages = stage.pages(size, 2);
        stage.add(win, &pages);
    }
    settle(&mut stage.f, &[]);
    play(&mut stage, draw, "stock", |stage, open| {
        let action = if open {
            Action::OpenOverview
        } else {
            Action::CloseOverview
        };
        stage
            .f
            .niri_state()
            .do_action(action, false, InputTime::now());
    });
}

/// Starts the programs, and goes far and back again and again.
fn play(stage: &mut Stage, draw: usize, name: &str, far: impl Fn(&mut Stage, bool)) {
    let mut painters = std::mem::take(&mut stage.painters);
    for painter in &mut painters {
        painter.show(&mut stage.f, (0, 0, i32::MAX, i32::MAX));
    }
    let which = painters.into_iter().enumerate();
    let which = which.filter(|(i, _)| i % TITLES.len() < draw);
    stage.painters = which.map(|(_, painter)| painter).collect();
    let how = format!("{draw} of 12 draw");
    stage.run("warm", 60, |_, _| ());
    stage.run(&format!("{name}, near, {how}"), 480, |_, _| ());
    stage.run(
        &format!("{name}, zoom out and in, {how}"),
        960,
        |stage, i| {
            if i % 120 == 0 {
                far(stage, i % 240 == 0);
            }
        },
    );
    far(stage, true);
    stage.run("way out", 200, |_, _| ());
    stage.run(&format!("{name}, far, {how}"), 480, |_, _| ());
    far(stage, false);
    stage.run("way in", 200, |_, _| ());
}

fn field(draw: usize, flares: usize, far_zoom: f64) {
    let config = format!(
        "output \"headless-1\" {{ scale 1.5; }}\n{}",
        CONFIG.replace("overview {", &format!("overview {{ zoom {far_zoom};"))
    );
    let mut stage = Stage::new(&config);
    let size = (1584, 1476);
    let pages: Vec<_> = TITLES.map(|_| stage.pages(size, 2)).into();
    for flare in 0..flares {
        if flare > 0 {
            word(&mut stage.f, What::NewFlare);
        }
        let wins = TITLES.map(|title| open(&mut stage.f, title));
        settle(&mut stage.f, &wins.each_ref());
        assert_eq!(pixels(&mut stage.f, &wins[0]), size);
        for (win, pages) in wins.iter().zip(&pages) {
            stage.add(win, pages);
        }
    }
    let name = format!("field, {flares} Flares, far {far_zoom}");
    play(&mut stage, draw, &name, |stage, open| {
        word(
            &mut stage.f,
            if open { What::Further } else { What::Closer },
        );
    });
    let homes = [What::Home2, What::Home3, What::Home4, What::Home5];
    stage.run(
        &format!("{name}, swaps, {draw} of 12 draw"),
        960,
        |stage, i| {
            if i % 120 == 0 {
                word(&mut stage.f, homes[i / 120 % 4]);
            }
        },
    );
}

#[test]
#[ignore = "a measurement"]
fn speed_stock_all_draw() {
    stock(12);
}

#[test]
#[ignore = "a measurement"]
fn speed_stock_few_draw() {
    stock(4);
}

#[test]
#[ignore = "a measurement"]
fn speed_stock_still() {
    stock(0);
}

#[test]
#[ignore = "a measurement"]
fn speed_field_all_draw() {
    field(12, 1, 0.43);
}

#[test]
#[ignore = "a measurement"]
fn speed_field_few_draw() {
    field(4, 1, 0.43);
}

#[test]
#[ignore = "a measurement"]
fn speed_field_still() {
    field(0, 1, 0.43);
}

#[test]
#[ignore = "a measurement"]
fn speed_many_all_draw() {
    field(12, 4, 0.28);
}

#[test]
#[ignore = "a measurement"]
fn speed_many_few_draw() {
    field(4, 4, 0.28);
}

#[test]
#[ignore = "a measurement"]
fn speed_many_still() {
    field(0, 4, 0.28);
}
