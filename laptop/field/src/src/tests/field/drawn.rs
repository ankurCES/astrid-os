//! What really stands on the screen, and how often programs draw. All of it needs a graphics
//! driver.

use std::time::{Duration, Instant};

use niri_config::Config;
use niri_ipc::field::What;
use smithay::backend::allocator::Fourcc;
use smithay::backend::renderer::element::Element as _;
use smithay::reexports::wayland_protocols_wlr::layer_shell::v1::client::zwlr_layer_shell_v1::Layer;
use smithay::reexports::wayland_protocols_wlr::layer_shell::v1::client::zwlr_layer_surface_v1::Anchor;
use smithay::utils::{Point, Rectangle, Scale, Size, Transform};

use self::paint::{text, tooltip, Painter};
use super::*;
use crate::backend::headless::Headless;
use crate::frame_clock::FrameClock;
use crate::layout::field::Place;
use crate::niri::{Niri, State};
use crate::render_helpers::{render_to_vec, RenderCtx, RenderTarget};
use crate::tests::client::{ClientId, LayerConfigureProps};
use crate::utils::get_monotonic_time;
use crate::utils::spawning::store_and_increase_nofile_rlimit;

pub(super) mod paint;
mod speed;

pub(super) const TITLES: [&str; 12] = ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l"];

/// Rows of red, green, blue, alpha.
pub(super) struct Picture {
    pub(super) px: Vec<u8>,
    width: usize,
}

impl Picture {
    pub(super) fn at(&self, x: usize, y: usize) -> [u8; 3] {
        let at = (y * self.width + x) * 4;
        [self.px[at], self.px[at + 1], self.px[at + 2]]
    }

    /// Where it is different from the other one.
    pub(super) fn differs(&self, other: &Self, by: u8) -> Vec<(usize, usize)> {
        let pixels = self.px.chunks_exact(4).zip(other.px.chunks_exact(4));
        let differs = pixels.enumerate().filter(|(_, (a, b))| {
            let mut pairs = a.iter().zip(b.iter());
            pairs.any(|(a, b)| a.abs_diff(*b) > by)
        });
        differs
            .map(|(i, _)| (i % self.width, i / self.width))
            .collect()
    }

    /// For whoever wants to look.
    pub(super) fn save(&self, name: &str) {
        if let Some(dir) = std::env::var_os("FIELD_PICTURES") {
            let height = self.px.len() / 4 / self.width;
            let mut ppm = format!("P6 {} {height} 255\n", self.width).into_bytes();
            ppm.extend(self.px.chunks_exact(4).flat_map(|px| &px[..3]));
            std::fs::write(std::path::Path::new(&dir).join(name), ppm).unwrap();
        }
    }
}

pub(super) fn stage(size: (u16, u16), scale: f64, more: &str) -> Fixture {
    // Drivers open many files.
    store_and_increase_nofile_rlimit();
    let config = format!("output \"headless-1\" {{ scale {scale}; }}\n{more}\n{CONFIG}");
    let mut f = Fixture::with_config(Config::parse_mem(&config).unwrap());
    f.niri_state().backend.headless().add_renderer().unwrap();
    f.add_output(1, size);
    fast_screen(&mut f);
    f
}

/// With 240 pictures a second, as in the laptop.
fn fast_screen(f: &mut Fixture) {
    let output = f.niri_output(1);
    let state = f.niri().output_state.get_mut(&output).unwrap();
    state.frame_clock = FrameClock::new(Some(Duration::from_secs(1) / 240), false);
}

/// The next picture. After that time stands still until the one after it.
pub(super) fn frame(f: &mut Fixture) -> Picture {
    let output = f.niri_output(1);
    let state = f.niri_state();
    state.niri.advance_animations();
    state.niri.clock.set_unadjusted(get_monotonic_time());
    state.niri.update_render_elements(Some(&output));
    shot(&mut state.niri, state.backend.headless(), &output)
}

/// The same after the pictures of small things are made, one for each frame.
pub(super) fn ready_frame(f: &mut Fixture) -> Picture {
    for _ in 0..2 * TITLES.len() {
        frame(f);
    }
    frame(f)
}

fn shot(niri: &mut Niri, headless: &mut Headless, output: &smithay::output::Output) -> Picture {
    niri.queue_redraw(output);
    headless.render(niri, output);
    Picture {
        px: headless.picture.clone(),
        width: output.current_mode().unwrap().size.w as usize,
    }
}

/// The same moment, drawn by somebody who remembers nothing.
fn anew(f: &mut Fixture) -> Picture {
    let mut other = Headless::new();
    other.add_renderer().unwrap();
    let output = f.niri_output(1);
    for _ in 0..2 * TITLES.len() {
        shot(f.niri(), &mut other, &output);
    }
    shot(f.niri(), &mut other, &output)
}

/// What was drawn bit by bit is what somebody sees who draws all of it at once.
pub(super) fn check_picture(f: &mut Fixture, name: &str) {
    let mut picture = frame(f);
    // Small pictures are made one after the other. The other one has all of them.
    for _ in 0..60 {
        if !f.niri().layout.tend_pictures() {
            break;
        }
        picture = frame(f);
    }
    let full = anew(f);
    let wrong = picture.differs(&full, 2);
    if !wrong.is_empty() {
        picture.save(&format!("{name}-is.ppm"));
        full.save(&format!("{name}-should.ppm"));
        // Time stands still, so all who draw it anew get the same. If not, look for a GTK 4 program
        // that draws with Vulkan on the same chip: field/README.md, "Work on it".
        let spoiled = (0..20).filter(|_| !anew(f).differs(&full, 2).is_empty());
        let spoiled = spoiled.count();
        let some = &wrong[..wrong.len().min(5)];
        panic!(
            "{} {some:?}, {name}. {spoiled} of 20 drawn anew differ too: above 0 it is not our memory",
            wrong.len()
        );
    }
    // The other one has made the pictures of small things for itself.
    ready_frame(f);
}

/// Nothing is drawn inside out: smithay adds up the areas, and stops the engine if one is negative.
pub(super) fn check_elements(f: &mut Fixture) {
    let output = f.niri_output(1);
    let scale = Scale::from(output.current_scale().fractional_scale());
    let State { niri, backend, .. } = f.niri_state();
    niri.advance_animations();
    niri.update_render_elements(Some(&output));
    let sizes = backend.headless().with_primary_renderer(|renderer| {
        let ctx = RenderCtx {
            renderer,
            target: RenderTarget::Output,
            xray: None,
        };
        let elements = niri.render_to_vec(ctx, &output, false);
        let elements = elements
            .iter()
            .map(|elem| (format!("{elem:?}"), elem.geometry(scale)));
        elements.collect::<Vec<_>>()
    });
    for (elem, geo) in sizes.unwrap() {
        assert!(geo.size.w >= 0 && geo.size.h >= 0, "{geo:?} {elem:.900}");
    }
}

/// The same moment, as another program would get it.
fn capture(f: &mut Fixture, target: RenderTarget) -> Picture {
    let output = f.niri_output(1);
    let size = output.current_mode().unwrap().size;
    let scale = Scale::from(output.current_scale().fractional_scale());
    let State { niri, backend, .. } = f.niri_state();
    let px = backend.headless().with_primary_renderer(|renderer| {
        let ctx = RenderCtx {
            renderer,
            target,
            xray: None,
        };
        let elements = niri.render_to_vec(ctx, &output, false);
        let elements = elements.iter().rev();
        let normal = Transform::Normal;
        render_to_vec(renderer, size, scale, normal, Fourcc::Abgr8888, elements).unwrap()
    });
    Picture {
        px: px.unwrap(),
        width: size.w as usize,
    }
}

pub(super) fn drawn(f: &mut Fixture, win: &Win) -> Place {
    let layout = &f.niri().layout;
    let mut windows = layout.workspaces().flat_map(|(_, _, ws)| {
        let windows = ws.windows().map(move |mapped| (ws, mapped));
        windows.filter(|(_, mapped)| title(mapped) == win.title)
    });
    let (ws, mapped) = windows.next().unwrap();
    ws.field().drawn(&mapped.window).unwrap()
}

/// Where it is on the screen when everything has settled, also from afar.
fn seen_at(f: &mut Fixture, win: &Win) -> niri_ipc::field::Rect {
    let thing = thing(f, win);
    let width = f.niri_output(1).current_mode().unwrap().size.w;
    let scale = f.niri_output(1).current_scale().fractional_scale();
    let mut flares = f.niri_state().field().flares.into_iter();
    let is_here = |flare: &niri_ipc::field::Flare| flare.things.contains(&thing);
    let flare = flares.find(is_here).unwrap().rect;
    let zoom = flare.width * scale / f64::from(width);
    niri_ipc::field::Rect {
        x: flare.x + thing.rect.x * zoom,
        y: flare.y + thing.rect.y * zoom,
        width: thing.rect.width * zoom,
        height: thing.rect.height * zoom,
    }
}

/// How large its picture has to be so that it is shown as it is.
pub(super) fn pixels(f: &mut Fixture, win: &Win) -> (i32, i32) {
    let (w, h) = window(f, win).configures_received.last().unwrap().1.size;
    let scale = f.niri_output(1).current_scale().fractional_scale();
    let px = |v: i32| (f64::from(v) * scale).round() as i32;
    (px(w), px(h))
}

pub(super) fn color(f: &mut Fixture, win: &Win, [r, g, b]: [u8; 3]) {
    let mut painter = Painter::new(f, win);
    painter.add(f, (8, 8), &[b, g, r, 255].repeat(64));
    painter.show(f, (0, 0, 8, 8));
    f.double_roundtrip(win.client);
}

/// Numbers that look like chance and are the same each time.
pub(super) struct Dice(pub(super) u64);

impl Dice {
    pub(super) fn roll(&mut self, sides: usize) -> usize {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        (self.0 % sides as u64) as usize
    }
}

#[test]
fn egl_middle_is_exact() {
    for (size, scale) in [((1920, 1080), 1.), ((2560, 1600), 1.5)] {
        let mut f = stage(size, scale, "");
        let wins = ["a", "b"].map(|title| open(&mut f, title));
        settle(&mut f, &wins.each_ref());
        let (w, h) = pixels(&mut f, &wins[1]);
        // Stripes of one pixel in both directions: nothing is as easy to spoil.
        let page = (0..w * h).flat_map(|i| {
            let (x, y) = (i % w, i / w);
            [255 * (x % 2) as u8, 255 * (y % 2) as u8, (x + y) as u8, 255]
        });
        let page: Vec<u8> = page.collect();
        let mut painter = Painter::new(&mut f, &wins[1]);
        painter.add(&mut f, (w, h), &page);
        painter.show(&mut f, (0, 0, w, h));
        f.double_roundtrip(wins[1].client);
        frame(&mut f);

        word(&mut f, What::Home2);
        wait(&mut f, 50);
        frame(&mut f);
        settle(&mut f, &[]);
        let picture = frame(&mut f);
        let place = drawn(&mut f, &wins[1]).rect.loc.upscale(scale);
        let (left, top) = (place.x.round() as usize, place.y.round() as usize);
        for (i, px) in page.chunks_exact(4).enumerate() {
            let (x, y) = (i % w as usize, i / w as usize);
            let shown = picture.at(left + x, top + y);
            assert_eq!(shown, [px[2], px[1], px[0]], "{x} {y} at {scale}");
        }
    }
}

#[test]
fn egl_color_is_hit() {
    let mut f = stage((1920, 1200), 1.5, "");
    let colors = [
        [255, 0, 0],
        [0, 255, 0],
        [0, 0, 255],
        [255, 255, 0],
        [255, 0, 255],
        [0, 255, 255],
        [255, 128, 0],
    ];
    let wins: Vec<_> = TITLES[..7]
        .iter()
        .map(|title| open(&mut f, title))
        .collect();
    settle(&mut f, &wins.iter().collect::<Vec<_>>());
    for (win, rgb) in wins.iter().zip(colors) {
        color(&mut f, win, rgb);
    }
    // Things at rest are darker, so only the hue counts.
    let whose = |px: [u8; 3]| {
        let most = f64::from(*px.iter().max().unwrap());
        let is_it = |rgb: &[u8; 3]| {
            let mut pairs = rgb.iter().zip(px);
            pairs.all(|(want, is)| (f64::from(*want) / 255. - f64::from(is) / most).abs() < 0.03)
        };
        let color = colors.iter().position(is_it).filter(|_| most > 200.);
        color.map(|i| TITLES[i])
    };

    let words = [
        What::Home3,
        What::Tab,
        What::Further,
        What::Right,
        What::Closer,
        What::Home6,
        What::Wide,
        What::Wide,
        What::Pair,
        What::Home2,
    ];
    let mut dice = Dice(7);
    let (mut hits, mut on_edges) = (0, 0);
    for what in words {
        word(&mut f, what);
        for win in &wins {
            if !asked(&mut f, win).is_empty() {
                let window = window(&mut f, win);
                let (w, h) = window.configures_received.last().unwrap().1.size;
                window.set_size(w as u16, h as u16);
                window.ack_last_and_commit();
                f.double_roundtrip(win.client);
            }
        }
        let since = Instant::now();
        for _ in 0..4 {
            wait(&mut f, 10 + dice.roll(150) as u64);
            let picture = frame(&mut f);
            // For a moment after a swap things at rest hear nothing, and what is below them does.
            let is_deaf = since.elapsed() < Duration::from_millis(250);
            for _ in 0..30 {
                let (x, y) = (dice.roll(1920), dice.roll(1200));
                let point = Point::from((x as f64 + 0.5, y as f64 + 0.5)).downscale(1.5);
                let Some(named) = f.niri().window_under(point).map(title) else {
                    continue;
                };
                match whose(picture.at(x, y)) {
                    Some(_) if is_deaf => continue,
                    Some(seen) => assert_eq!(seen, named, "at {x} {y} after {what:?}"),
                    None => on_edges += 1,
                }
                hits += 1;
            }
        }
    }
    assert!(hits > 200 && on_edges < hits / 20, "{hits} {on_edges}");
}

/// Everything that moves and changes, drawn only where it changed, is what somebody sees who draws
/// all of it.
#[test]
fn egl_damage_equals_full() {
    let mut f = stage((1920, 1200), 1.5, "");
    let wins: Vec<_> = TITLES[..8]
        .iter()
        .map(|title| open(&mut f, title))
        .collect();
    settle(&mut f, &wins.iter().collect::<Vec<_>>());
    let (w, h) = pixels(&mut f, &wins[0]);
    let mut painters = vec![];
    for (i, win) in wins.iter().enumerate() {
        let mut painter = Painter::new(&mut f, win);
        // The second page is different in one place only.
        let mut page = text((w, h), 21., i * 9);
        painter.add(&mut f, (w, h), &page);
        for y in 301..340 {
            let row = (y * w as usize + 201) * 4;
            page[row..row + 333 * 4].fill(255);
        }
        painter.add(&mut f, (w, h), &page);
        painter.show(&mut f, (0, 0, w, h));
        painters.push(painter);
    }
    // One of them sticks out of its window.
    let tips = [&wins[1], &wins[4]].map(|win| tooltip(&mut f, win));
    f.double_roundtrip(tips[0].0);

    let words = [
        What::Home3,
        What::Home2,
        What::Tab,
        What::Pair,
        What::Further,
        What::Right,
        What::Closer,
        What::Wide,
        What::Wide,
        What::Home5,
    ];
    let mut dice = Dice(3);
    for (i, what) in words.into_iter().enumerate() {
        word(&mut f, what);
        for step in 0..24 {
            let which = dice.roll(painters.len());
            let win = painters[which].win.clone();
            if !asked(&mut f, &win).is_empty() {
                let window = window(&mut f, &win);
                let (w, h) = window.configures_received.last().unwrap().1.size;
                window.set_size(w as u16, h as u16);
                window.ack_last_and_commit();
            }
            painters[which].show(&mut f, (201, 301, 333, 39));
            f.double_roundtrip(win.client);
            wait(&mut f, 12);
            frame(&mut f);
            if step % 8 == 7 {
                check_picture(&mut f, &format!("damage-{i}-{what:?}-{step}"));
            }
        }
    }
}

/// When a thing at rest closes, nothing changes outside of its place. It is alone in its column,
/// because the others there would move together.
#[test]
fn egl_closing_at_rest_stays_in_its_place() {
    let mut f = stage((1920, 1200), 1.5, "");
    let wins = ["a", "b", "c"].map(|title| open(&mut f, title));
    settle(&mut f, &wins.each_ref());
    for win in &wins {
        color(&mut f, win, [90, 120, 200]);
    }
    let place = drawn(&mut f, &wins[1]).rect;
    // With its lines, and the gold one above.
    let grow = Size::from((8., 8.));
    let place = Rectangle::new(place.loc - grow.to_point(), place.size + grow.upscale(2.));
    let before = ready_frame(&mut f);
    window(&mut f, &wins[1]).attach_null();
    window(&mut f, &wins[1]).commit();
    f.double_roundtrip(wins[1].client);
    for _ in 0..30 {
        wait(&mut f, 10);
        let mut others = frame(&mut f).differs(&before, 0);
        others.retain(|(x, y)| {
            let point = Point::from((*x as f64 + 0.5, *y as f64 + 0.5));
            !place.contains(point.downscale(1.5))
        });
        assert_eq!(others, []);
    }
    assert!(!frame(&mut f).differs(&before, 9).is_empty());
}

/// Small text is as good as if every pixel of the window had its share in it.
#[test]
fn egl_small_text_loses_nothing() {
    // How far the picture is from the best one, on average, in 255 steps.
    let mut worst = 0.;
    let mut smallest = f64::MAX;
    // The more Flares there are, the smaller all of them are from afar.
    for more in [0, 1, 3, 8] {
        let mut f = stage((2560, 1600), 1.5, "");
        let wins = ["a", "b", "c", "d"].map(|title| open(&mut f, title));
        settle(&mut f, &wins.each_ref());
        let (w, h) = pixels(&mut f, &wins[0]);
        let mut pages = vec![];
        for (i, win) in wins.iter().enumerate() {
            let page = text((w, h), 21., i * 40);
            let mut painter = Painter::new(&mut f, win);
            painter.add(&mut f, (w, h), &page);
            painter.show(&mut f, (0, 0, w, h));
            f.double_roundtrip(win.client);
            pages.push(page);
        }
        let mut look = |f: &mut Fixture, name: &str, seen: &[usize]| {
            settle(f, &[]);
            let picture = ready_frame(f);
            picture.save(&format!("text-{name}-{more}.ppm"));
            for i in seen {
                let rect = seen_at(f, &wins[*i]);
                let shade = if *i == 0 { 1. } else { 0.88 };
                let error = error(&picture, &pages[*i], (w, h), rect, shade);
                let zoom = rect.width * 1.5 / f64::from(w);
                println!("{name}, window {i} at {zoom:.3}: {error:.2}");
                // In the middle there is no kept picture.
                if zoom < 0.5 {
                    worst = f64::max(worst, error);
                    smallest = f64::min(smallest, zoom);
                }
            }
        };
        if more == 0 {
            look(&mut f, "near", &[0, 1, 2, 3]);
        }
        for title in &TITLES[4..4 + more] {
            word(&mut f, What::NewFlare);
            open(&mut f, title);
        }
        word(&mut f, What::Further);
        look(&mut f, "far", &[0, 1, 2, 3]);
    }
    // 9 on a graphics card, 14 where the processor draws. Without the kept pictures it is 34.
    assert!(worst < 15. && smallest < 0.06, "{worst} {smallest}");
}

/// Compares with the average of all pixels that fall on one of the screen. Its place may have been
/// rounded, so it is looked for one pixel around.
pub(super) fn error(
    picture: &Picture,
    page: &[u8],
    (w, h): (i32, i32),
    rect: niri_ipc::field::Rect,
    shade: f64,
) -> f64 {
    let px = |v: f64| (v * 1.5).round() as usize;
    let (left, top) = (px(rect.x), px(rect.y));
    let (width, height) = (px(rect.width), px(rect.height));
    let (step_x, step_y) = (f64::from(w) / width as f64, f64::from(h) / height as f64);
    let share = |from: f64, step: f64, end: i32| {
        let to = f64::min(from + step, f64::from(end));
        let pixels = from as usize..to.ceil() as usize;
        pixels.map(move |i| (i, f64::min(to, i as f64 + 1.) - f64::max(from, i as f64)))
    };
    let best = |x: usize, y: usize| {
        let mut sum = 0.;
        for (row, part_y) in share(y as f64 * step_y, step_y, h) {
            for (column, part_x) in share(x as f64 * step_x, step_x, w) {
                let green = f64::from(page[(row * w as usize + column) * 4 + 1]);
                sum += green * part_x * part_y;
            }
        }
        sum / step_x / step_y * shade
    };
    let inside = (4..height - 4).flat_map(|y| (4..width - 4).map(move |x| (x, y)));
    let best: Vec<_> = inside.map(|(x, y)| (x, y, best(x, y))).collect();
    let errors = (0..9).map(|shift| {
        let (left, top) = (left + shift % 3 - 1, top + shift / 3 - 1);
        let errors = best.iter().map(|(x, y, best)| {
            let is = f64::from(picture.at(left + x, top + y)[1]);
            (is - best) * (is - best)
        });
        f64::sqrt(errors.sum::<f64>() / best.len() as f64)
    });
    errors.fold(f64::MAX, f64::min)
}

/// The passwords stay out of every picture that another program gets, also after they were drawn
/// for the person, and the other way round.
#[test]
fn egl_hidden_from_captures() {
    let rule = r##"window-rule { match title="b"; block-out-from "screen-capture"; }"##;
    let mut f = stage((1920, 1200), 1.5, rule);
    let wins = ["a", "b", "c"].map(|title| open(&mut f, title));
    settle(&mut f, &wins.each_ref());
    for (win, rgb) in wins.iter().zip([[0, 0, 255], [255, 0, 0], [0, 255, 0]]) {
        color(&mut f, win, rgb);
    }
    let is_there = |picture: &Picture| {
        let mut pixels = picture.px.chunks_exact(4);
        pixels.any(|px| px[0] > 150 && px[1] < 9 && px[2] < 9)
    };
    for is_far in [false, true] {
        if is_far {
            word(&mut f, What::Further);
            settle(&mut f, &[]);
        }
        for _ in 0..2 {
            assert!(!is_there(&capture(&mut f, RenderTarget::ScreenCapture)));
            assert!(is_there(&frame(&mut f)));
            assert!(!is_there(&capture(&mut f, RenderTarget::Screencast)));
            assert!(is_there(&capture(&mut f, RenderTarget::Output)));
        }
    }
}

#[test]
fn egl_pictures_are_freed() {
    let mut f = stage((1920, 1200), 1.5, "");
    let wins = ["a", "b", "c"].map(|title| open(&mut f, title));
    settle(&mut f, &wins.each_ref());
    let kept = |f: &mut Fixture| {
        ready_frame(f);
        f.niri_state().refresh_and_flush_clients();
        let kept = wins.each_ref().map(|win| {
            let layout = &f.niri().layout;
            let mut flares = layout.workspaces().map(|(_, _, ws)| ws);
            flares.any(|ws| {
                let mut windows = ws.windows().filter(|mapped| title(mapped) == win.title);
                windows.any(|mapped| ws.field().picture(&mapped.window).is_some())
            })
        });
        kept
    };
    assert_eq!(kept(&mut f), [false, true, true]);
    word(&mut f, What::NewFlare);
    settle(&mut f, &[]);
    assert_eq!(kept(&mut f), [false; 3]);
    // From afar one sees all Flares, and the middle is small as well.
    word(&mut f, What::Further);
    settle(&mut f, &[]);
    assert_eq!(kept(&mut f), [true; 3]);
    f.press(&[LEFT]);
    word(&mut f, What::DeleteFlare);
    settle(&mut f, &[]);
    assert_eq!(kept(&mut f), [false; 3]);
    word(&mut f, What::UndeleteFlare);
    word(&mut f, What::Closer);
    settle(&mut f, &[]);
    assert_eq!(kept(&mut f), [false, true, true]);
}

/// How often a program could draw.
#[derive(Debug)]
pub(super) struct Rate {
    pub(super) second: f64,
    signals: f64,
    /// If the computer is busy, nobody can draw more often than the engine turns.
    turns: f64,
    /// The longest time without a signal, and the longest turn.
    wait: Duration,
    busy: Duration,
}

impl Rate {
    pub(super) fn is_full(&self) -> bool {
        // The last signal may come after the end.
        self.signals + 1. >= self.turns * 0.9
    }

    /// Never more than 60, and nobody waits until niri helps after a second.
    pub(super) fn is_paced(&self) -> bool {
        let is_enough = self.second >= 30. || self.signals + 1. >= self.turns * 0.4;
        let longest = Duration::from_millis(200).max(self.busy * 4);
        is_enough && self.second <= 63. && self.wait < longest
    }
}

/// The programs draw whenever they may, for this long.
pub(super) fn play(
    f: &mut Fixture,
    painters: &mut [Painter],
    ms: u64,
    shared: Option<&Win>,
) -> Vec<Rate> {
    let start = Instant::now();
    let mut turns = vec![];
    while start.elapsed() < Duration::from_millis(ms) {
        turns.push(Instant::now());
        for painter in &mut *painters {
            f.client(painter.win.client).dispatch();
            if painter.may_draw() {
                painter.show(f, (0, 0, i32::MAX, i32::MAX));
            }
        }
        turn(f, shared);
        // Not all at once either when a glide ends.
        assert!(f.niri().field.pace.sent() <= 3);
        // Pictures do not come faster than on a screen, or there would be a signal for everybody.
        std::thread::sleep(Duration::from_millis(2));
    }
    let end = Instant::now();
    let longest = |times: &[Instant]| {
        let gaps = times.windows(2).map(|two| two[1] - two[0]);
        gaps.max().unwrap_or_default()
    };
    let rates = painters.iter().map(|painter| {
        let mut signals = painter.signals();
        signals.retain(|signal| *signal > start);
        let count = signals.len() as f64;
        let times = [vec![start], signals, vec![end]].concat();
        Rate {
            second: count / (end - start).as_secs_f64(),
            signals: count,
            turns: turns.len() as f64,
            wait: longest(&times),
            busy: longest(&[turns.clone(), vec![end]].concat()),
        }
    });
    rates.collect()
}

/// One event. Without a real call the engine forgets at each refresh that a window is shared, so it
/// is told after that, and then sends the signals once more.
fn turn(f: &mut Fixture, shared: Option<&Win>) {
    f.state.server.dispatch();
    let Some(win) = shared else {
        return;
    };
    let output = f.niri_output(1);
    let state = f.niri_state();
    let windows = state.niri.layout.workspaces_mut();
    let mut windows = windows.flat_map(|ws| ws.windows_mut());
    let mapped = windows.find(|mapped| title(mapped) == win.title);
    mapped.unwrap().set_is_window_cast_target(true);
    drop(windows);
    state.refresh_pace();
    state.niri.send_frame_callbacks(&output, true);
    state.niri.display_handle.flush_clients().unwrap();
}

pub(super) fn painters(f: &mut Fixture, wins: &[&Win]) -> Vec<Painter> {
    settle(f, wins);
    let painters = wins.iter().map(|win| {
        let mut painter = Painter::new(f, win);
        for color in [90, 160] {
            painter.add(f, (8, 8), &[color; 256]);
        }
        painter.show(f, (0, 0, 8, 8));
        painter
    });
    painters.collect()
}

#[test]
fn egl_pace_never_starves() {
    let mut f = stage((640, 400), 1., "");
    let wins = ["a", "b", "c", "d", "e"].map(|title| open(&mut f, title));
    let mut painters = painters(&mut f, &wins.each_ref());
    let rates = play(&mut f, &mut painters, 1500, None);
    assert!(rates[0].is_full(), "{rates:?}");
    let is_paced = |rates: &[Rate]| rates.iter().all(Rate::is_paced);
    assert!(is_paced(&rates[1..]), "{rates:?}");

    // Nothing else is drawn, and still nobody has to wait.
    let mut resting = painters.split_off(1);
    let rates = play(&mut f, &mut resting, 1000, None);
    assert!(is_paced(&rates), "{rates:?}");

    // Only one.
    let mut last = vec![resting.pop().unwrap()];
    let rates = play(&mut f, &mut last, 1000, None);
    assert!(is_paced(&rates), "{rates:?}");

    // From afar all are alike.
    word(&mut f, What::Further);
    settle(&mut f, &[]);
    let all = [painters, resting, last].into_iter().flatten();
    let mut all: Vec<_> = all.collect();
    let rates = play(&mut f, &mut all, 1500, None);
    assert!(is_paced(&rates), "{rates:?}");

    // When nobody draws, nothing wakes the engine.
    wait(&mut f, 100);
    assert!(f.niri().field.pace.is_idle());
}

/// Another console is in front: a signal that we held back does not go out behind it.
#[test]
fn egl_nobody_draws_behind_another_console() {
    let mut f = stage((640, 400), 1., "");
    let wins = ["a", "b"].map(|title| open(&mut f, title));
    let mut painters = painters(&mut f, &wins.each_ref());
    let mut resting = painters.split_off(1);
    // Until one is owed. That takes longer while the computer is busy with other things.
    for _ in 0..1000 {
        play(&mut f, &mut resting, 5, None);
        if !f.niri().field.pace.is_idle() {
            break;
        }
    }
    assert!(!f.niri().field.pace.is_idle());
    f.niri_state().backend.headless().is_active = false;
    let count = |f: &mut Fixture| {
        // Only the program looks. The engine would send the next one meanwhile.
        f.client(wins[1].client).dispatch();
        resting[0].signals().len()
    };
    let before = count(&mut f);
    wait(&mut f, 200);
    assert_eq!(count(&mut f), before);
    // It comes with the next picture after that.
    f.niri_state().backend.headless().is_active = true;
    f.niri().queue_redraw_all();
    wait(&mut f, 200);
    assert!(count(&mut f) > before);
}

/// However many programs draw, a frame of a swap has to be done in time.
#[test]
fn egl_pace_is_shared_while_moving() {
    let mut f = stage((640, 400), 1., "");
    let wins = TITLES.map(|title| open(&mut f, title));
    let mut painters = painters(&mut f, &wins.each_ref());
    let output = f.niri_output(1);
    let frames = |f: &mut Fixture| f.niri().output_state[&output].frame_callback_sequence;
    let before = frames(&mut f);
    let signals = |painters: &[Painter]| -> Vec<usize> {
        painters.iter().map(|x| x.signals().len()).collect()
    };
    let start = signals(&painters);
    // Some more swaps if the computer is busy with other things.
    for i in 0..200 {
        if i >= 10 && frames(&mut f) - before >= 120 {
            break;
        }
        word(&mut f, [What::Home2, What::Home3][i % 2]);
        play(&mut f, &mut painters, 100, None);
        assert_eq!(f.niri().field.pace.sent(), 1);
    }
    let counts = signals(&painters).into_iter().zip(start);
    let counts: Vec<_> = counts.map(|(now, then)| (now - then) as f64).collect();
    let frames = f64::from(frames(&mut f) - before);
    // The first three were in the middle in turn. The other nine are treated alike.
    let resting = &counts[3..];
    let (least, most) = resting.iter().fold((f64::MAX, 0.), |(least, most), count| {
        (f64::min(least, *count), f64::max(most, *count))
    });
    assert!(resting.iter().sum::<f64>() <= frames, "{counts:?} {frames}");
    assert!(least > 3. && most < 2. * least, "{counts:?} {frames}");
}

/// A program may wait in one window for the signal of the other.
#[test]
fn egl_same_client_full_rate() {
    let mut f = stage((640, 400), 1., "");
    let a = open(&mut f, "a");
    let b = open_with(&mut f, a.client, "b", None, |_| ());
    let c = open(&mut f, "c");
    let mut painters = painters(&mut f, &[&a, &b, &c]);
    let rates = play(&mut f, &mut painters, 1000, None);
    assert!(rates[0].is_full() && rates[1].is_full(), "{rates:?}");
    assert!(rates[2].is_paced(), "{rates:?}");
}

/// What others watch does not stutter because it rests here.
#[test]
fn egl_shared_window_untouched() {
    let mut f = stage((640, 400), 1., "");
    let wins = ["a", "b", "c"].map(|title| open(&mut f, title));
    let mut painters = painters(&mut f, &wins.each_ref());
    let rates = play(&mut f, &mut painters, 1000, Some(&wins[1]));
    assert!(rates[1].is_full(), "{rates:?}");
    assert!(rates[2].is_paced(), "{rates:?}");
    assert_eq!(asked(&mut f, &wins[1]), []);
}

/// Clear windows over a ground that is red on the left and blue on the right, and its two halves.
fn glass(effect: &str) -> (Fixture, [Win; 4], (ClientId, [WlSurface; 2])) {
    let glass = format!("window-rule {{ background-effect {{ {effect} }}; }}");
    let mut f = stage((1920, 1200), 1., &glass);
    let wall = f.add_client();
    let halves = [(Anchor::Left, RED), (Anchor::Right, BLUE)].map(|(side, rgb)| {
        let layer = f.client(wall).create_layer(None, Layer::Background, "");
        let surface = layer.surface.clone();
        layer.set_configure_props(LayerConfigureProps {
            size: Some((960, 0)),
            anchor: Some(Anchor::Top | Anchor::Bottom | side),
            ..Default::default()
        });
        layer.commit();
        f.roundtrip(wall);
        let layer = f.client(wall).layer(&surface);
        layer.set_size(960, 1200);
        layer.ack_last();
        paint_half(&mut f, wall, &surface, rgb);
        surface
    });
    let wins = ["a", "b", "c", "d"].map(|title| open(&mut f, title));
    settle(&mut f, &wins.each_ref());
    for win in &wins {
        let mut painter = Painter::new(&mut f, win);
        painter.add(&mut f, (8, 8), &[0; 8 * 8 * 4]);
        painter.show(&mut f, (0, 0, 8, 8));
        f.double_roundtrip(win.client);
    }
    (f, wins, (wall, halves))
}

const RED: [u32; 3] = [u32::MAX, 0, 0];
const BLUE: [u32; 3] = [0, 0, u32::MAX];

fn paint_half(f: &mut Fixture, wall: ClientId, half: &WlSurface, [r, g, b]: [u32; 3]) {
    let layer = f.client(wall).layer(half);
    let buffer = (layer.spbm).create_u32_rgba_buffer(r, g, b, u32::MAX, &layer.qh, ());
    layer.surface.attach(Some(&buffer), 0, 0);
    layer.surface.damage(0, 0, i32::MAX, i32::MAX);
    layer.commit();
    f.double_roundtrip(wall);
}


/// The islands of the shell have their room above, windows have round corners with a thin line
/// along them, and the colors are those of the settings: also after they change.
/// Glass shows what is right behind it, also where it is small: on ground that is red on the left
/// and blue on the right, nothing that lies on one of them shows the other.
#[test]
fn egl_small_glass_is_over_its_own_ground() {
    let (mut f, wins, _) = glass("xray true; noise 0; saturation 1;");
    let mut sides = [0; 2];
    for what in [What::Home1, What::Home3] {
        word(&mut f, what);
        settle(&mut f, &wins.each_ref());
        let picture = ready_frame(&mut f);
        picture.save("glass.ppm");
        for win in &wins {
            let rect = thing(&mut f, win).rect;
            let (x, y) = (rect.x as usize, rect.y as usize);
            let (w, h) = (rect.width as usize, rect.height as usize);
            if x < 960 && x + w > 960 {
                continue;
            }
            sides[usize::from(x > 960)] += 1;
            for (at_x, at_y) in [(8, 8), (w / 2, h / 2), (w - 8, 8), (w - 8, h - 8)] {
                let [r, _, b] = picture.at(x + at_x, y + at_y);
                let is_right = if x > 960 { b > 200 && r < 60 } else { r > 200 && b < 60 };
                assert!(is_right, "{} {at_x} {at_y}: {r} {b}", win.title);
            }
        }
        check_picture(&mut f, "glass");
    }
    assert!(sides[0] > 0 && sides[1] > 0, "{sides:?}");
}

/// From afar all glass moves over its ground in each frame. Only the glass is drawn again then, not
/// all that is in the windows.
#[test]
fn egl_glass_keeps_the_pictures() {
    let (mut f, wins, (wall, halves)) = glass("xray true; blur true;");
    word(&mut f, What::Home1);
    settle(&mut f, &wins.each_ref());
    ready_frame(&mut f);
    let picture = |f: &mut Fixture| {
        let mut flares = f.niri().layout.workspaces().map(|(_, _, ws)| ws);
        flares.find_map(|ws| {
            let mapped = ws.windows().find(|mapped| title(mapped) == "d")?;
            ws.field().picture(&mapped.window)
        })
    };
    let before = picture(&mut f);
    assert!(before.is_some());
    word(&mut f, What::Further);
    for i in 0..20 {
        // The glass may keep its old ground now, but not when all stands still again.
        if i == 10 {
            paint_half(&mut f, wall, &halves[0], BLUE);
        }
        frame(&mut f);
        assert_eq!(picture(&mut f), before);
    }
    settle(&mut f, &wins.each_ref());
    check_picture(&mut f, "glass-far");
}

#[test]
fn egl_round_and_in_color() {
    let look = |line: &str| {
        let old = r##"layout { field { let-go "true"; halt "true"; }; border { off; }; focus-ring { off; }; background-color "#070709"; }"##;
        let new = format!(
            r##"layout {{ field {{ let-go "true"; halt "true"; top 56; line "{line}"; soft "#00ff00"; shade "#ffffff"; }}; border {{ off; }}; focus-ring {{ off; }}; background-color "#0000ff"; }}
window-rule {{ geometry-corner-radius 14; clip-to-geometry true; }}"##
        );
        assert!(CONFIG.contains(old));
        format!("output \"headless-1\" {{ scale 1.0; }}\n{}", CONFIG.replace(old, &new))
    };
    store_and_increase_nofile_rlimit();
    let config = Config::parse_mem(&look("#ff00ff")).unwrap();
    let mut f = Fixture::with_config(config);
    f.niri_state().backend.headless().add_renderer().unwrap();
    f.add_output(1, (1920, 1200));
    fast_screen(&mut f);
    let wins = ["a", "b", "c"].map(|title| open(&mut f, title));
    settle(&mut f, &wins.each_ref());
    word(&mut f, What::Home3);
    settle(&mut f, &wins.each_ref());
    for win in &wins {
        color(&mut f, win, [200, 0, 0]);
    }
    let middle = thing(&mut f, &wins[2]).rect;
    assert_eq!(middle.y, 56.);
    let (x, y) = (middle.x as usize, middle.y as usize);
    let picture = ready_frame(&mut f);
    picture.save("round.ppm");
    // The corner is outside, the line follows it, and inside is the window.
    assert_eq!(picture.at(x, y), [0, 0, 255]);
    assert_eq!(picture.at(x + 300, y - 1), [255, 0, 255]);
    assert_eq!(picture.at(x - 1, y + 300), [255, 0, 255]);
    assert_eq!(picture.at(x + 300, y), [200, 0, 0]);
    assert_eq!(picture.at(x + 5, y + 5), [200, 0, 0]);
    // What rests is lighter here, and has smaller corners.
    let rest = thing(&mut f, &wins[0]).rect;
    let (rx, ry) = (rest.x as usize, rest.y as usize);
    assert_eq!(picture.at(rx, ry), [0, 0, 255]);
    let [r, g, b] = picture.at(rx + 40, ry + 40);
    assert!(r > 200 && g > 20 && b > 20, "{r} {g} {b}");

    // The thing with the keyboard has a line only beside another one.
    let green = |picture: &Picture| {
        let px = picture.px.chunks_exact(4);
        px.filter(|px| px[..3] == [0, 255, 0]).count()
    };
    assert_eq!(green(&picture), 0);
    word(&mut f, What::Pair);
    settle(&mut f, &wins.each_ref());
    let picture = ready_frame(&mut f);
    picture.save("round-pair.ppm");
    assert!(green(&picture) > 2000, "{}", green(&picture));

    let config = Config::parse_mem(&look("#ffff00")).unwrap();
    f.niri_state().reload_config(Ok(config));
    let now = ready_frame(&mut f);
    let count = |picture: &Picture, rgb: [u8; 3]| {
        let px = picture.px.chunks_exact(4);
        px.filter(|px| px[..3] == rgb).count()
    };
    assert_eq!(count(&now, [255, 0, 255]), 0);
    assert!(count(&now, [255, 255, 0]) > 2000);
}
