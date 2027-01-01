//! Programs that draw. Through memory, as a terminal does, or with a picture that is on the chip
//! already, as a browser does. Like real ones they draw when the engine gives them the signal.

use std::cmp::min;
use std::os::fd::{AsFd as _, FromRawFd as _, OwnedFd};
use std::sync::{Arc, Mutex};
use std::time::Instant;

use pangocairo::cairo::{Context, Format, ImageSurface};
use pangocairo::pango::{FontDescription, SCALE};
use smithay::backend::allocator::dmabuf::Dmabuf;
use smithay::backend::allocator::Buffer as _;
use smithay::reexports::wayland_protocols::wp::linux_dmabuf::zv1::client::zwp_linux_buffer_params_v1::{
    Flags, ZwpLinuxBufferParamsV1,
};
use smithay::reexports::wayland_protocols::wp::linux_dmabuf::zv1::client::zwp_linux_dmabuf_v1::ZwpLinuxDmabufV1;
use smithay::reexports::wayland_protocols::xdg::shell::client::xdg_positioner::{Anchor, Gravity};
use wayland_client::protocol::wl_buffer::WlBuffer;
use wayland_client::protocol::wl_callback::{self, WlCallback};
use wayland_client::protocol::wl_registry::{self, WlRegistry};
use wayland_client::protocol::wl_shm::{self, WlShm};
use wayland_client::protocol::wl_shm_pool::WlShmPool;
use wayland_client::protocol::wl_surface::WlSurface;
use wayland_client::{Connection, Dispatch, Proxy as _, QueueHandle};

use super::super::program::Ears;
use super::super::{window, Win};
use crate::tests::client::{ClientId, State};
use crate::tests::fixture::Fixture;

#[derive(Default)]
struct Inner {
    shm: Option<WlShm>,
    chip: Option<ZwpLinuxDmabufV1>,
    signals: Vec<Instant>,
}

#[derive(Clone, Default)]
pub struct Ways(Arc<Mutex<Inner>>);

/// A window that shows its pages one after the other.
pub struct Painter {
    pub win: Win,
    ways: Ways,
    pages: Vec<WlBuffer>,
    shown: usize,
    /// How many signals it has answered.
    answered: usize,
}

impl Painter {
    pub fn new(f: &mut Fixture, win: &Win) -> Self {
        let ways = Ways::default();
        let program = f.client(win.client);
        program.display.get_registry(&program.qh, ways.clone());
        f.double_roundtrip(win.client);
        Self {
            win: win.clone(),
            ways,
            pages: vec![],
            shown: 0,
            answered: 0,
        }
    }

    /// Adds a page of blue, green, red, alpha.
    pub fn add(&mut self, f: &mut Fixture, (w, h): (i32, i32), data: &[u8]) {
        let fd = unsafe { OwnedFd::from_raw_fd(libc::memfd_create(c"page".as_ptr(), 0)) };
        let mut file = std::fs::File::from(fd);
        std::io::Write::write_all(&mut file, data).unwrap();
        let qh = &f.client(self.win.client).qh;
        let shm = self.ways.0.lock().unwrap().shm.clone().unwrap();
        let pool = shm.create_pool(file.as_fd(), data.len() as i32, qh, self.ways.clone());
        let format = wl_shm::Format::Argb8888;
        self.pages
            .push(pool.create_buffer(0, w, h, w * 4, format, qh, ()));
    }

    /// Adds a page that is on the chip.
    pub fn add_chip(&mut self, f: &mut Fixture, page: &Dmabuf) {
        let qh = &f.client(self.win.client).qh;
        let chip = self.ways.0.lock().unwrap().chip.clone().unwrap();
        let params = chip.create_params(qh, self.ways.clone());
        let modifier = u64::from(page.format().modifier);
        let planes = page.handles().zip(page.offsets()).zip(page.strides());
        for (idx, ((fd, offset), stride)) in planes.enumerate() {
            let (high, low) = ((modifier >> 32) as u32, modifier as u32);
            params.add(fd, idx as u32, offset, stride, high, low);
        }
        let (w, h) = (page.width() as i32, page.height() as i32);
        let format = page.format().code as u32;
        self.pages
            .push(params.create_immed(w, h, format, Flags::empty(), qh, ()));
    }

    /// Shows the next page and asks for a signal. `changed` is x, y, width and height of what is
    /// different in it.
    pub fn show(&mut self, f: &mut Fixture, changed: (i32, i32, i32, i32)) {
        let qh = f.client(self.win.client).qh.clone();
        let window = window(f, &self.win);
        self.shown = (self.shown + 1) % self.pages.len();
        window.surface.attach(Some(&self.pages[self.shown]), 0, 0);
        let (x, y, w, h) = changed;
        window.surface.damage_buffer(x, y, w, h);
        window.surface.frame(&qh, self.ways.clone());
        window.commit();
        f.client(self.win.client).connection.flush().unwrap();
        self.answered = self.signals().len();
    }

    /// When it got its signals.
    pub fn signals(&self) -> Vec<Instant> {
        self.ways.0.lock().unwrap().signals.clone()
    }

    /// Whether a signal came that it has not answered yet.
    pub fn may_draw(&self) -> bool {
        self.signals().len() > self.answered
    }
}

/// A page of small text as a terminal shows it, light on dark. `size` is the height of the letters
/// in pixels, `first` the number of the first line.
pub fn text((w, h): (i32, i32), size: f64, first: usize) -> Vec<u8> {
    let mut surface = ImageSurface::create(Format::ARgb32, w, h).unwrap();
    let cr = Context::new(&surface).unwrap();
    cr.set_source_rgb(0.05, 0.05, 0.07);
    cr.paint().unwrap();
    let layout = pangocairo::functions::create_layout(&cr);
    let mut font = FontDescription::from_string("monospace");
    font.set_absolute_size(size * f64::from(SCALE));
    layout.set_font_description(Some(&font));
    let height = (size * 1.4).round();
    let words =
        "let mut field = Some(near); if x > 0 { return } // the line of small text illicit \
                 will minimum error[E0382]:";
    let words: Vec<_> = words.split(' ').collect();
    for line in 0..(f64::from(h) / height).ceil() as usize {
        let number = first + line;
        let picks =
            (0..14 + number * 7 % 11).map(|i| words[(number * 5 + i * i + i) % words.len()]);
        let text = picks.collect::<Vec<_>>().join(" ");
        layout.set_text(&format!("{number:4} {text}"));
        let [r, g, b] = [[0.85; 3], [0.5, 0.75, 0.95], [0.95, 0.6, 0.5]][number % 3];
        cr.set_source_rgb(r, g, b);
        cr.move_to(size, height * line as f64);
        pangocairo::functions::show_layout(&cr, &layout);
        // A line of one pixel, the first thing that gets lost.
        cr.rectangle(0., height * line as f64, size / 2., 1.);
        cr.fill().unwrap();
    }
    drop((cr, layout));
    let data = surface.data().unwrap().to_vec();
    data
}

impl Dispatch<WlRegistry, Ways> for State {
    fn event(
        _: &mut Self,
        registry: &WlRegistry,
        event: wl_registry::Event,
        ways: &Ways,
        _: &Connection,
        qh: &QueueHandle<Self>,
    ) {
        let wl_registry::Event::Global {
            name,
            interface,
            version,
        } = event
        else {
            return;
        };
        let mut inner = ways.0.lock().unwrap();
        if interface == WlShm::interface().name {
            inner.shm = Some(registry.bind(name, 1, qh, ways.clone()));
        } else if interface == ZwpLinuxDmabufV1::interface().name {
            inner.chip = Some(registry.bind(name, min(version, 3), qh, ways.clone()));
        }
    }
}

impl Dispatch<WlCallback, Ways> for State {
    fn event(
        _: &mut Self,
        _: &WlCallback,
        _: wl_callback::Event,
        ways: &Ways,
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
        ways.0.lock().unwrap().signals.push(Instant::now());
    }
}

macro_rules! silent {
    ($($it:ty),*) => {$(
        impl Dispatch<$it, Ways> for State {
            fn event(
                _: &mut Self,
                _: &$it,
                _: <$it as wayland_client::Proxy>::Event,
                _: &Ways,
                _: &Connection,
                _: &QueueHandle<Self>,
            ) {
            }
        }
    )*};
}
silent!(WlShm, WlShmPool, ZwpLinuxDmabufV1, ZwpLinuxBufferParamsV1);

/// Opens a small white window of a window, larger than it at the right and at the bottom.
pub fn tooltip(f: &mut Fixture, win: &Win) -> (ClientId, WlSurface) {
    let state = &mut f.client(win.client).state;
    let (qh, ears) = (state.qh.clone(), Ears::default());
    let shell = state.xdg_wm_base.clone().unwrap();
    let surface = state.compositor.as_ref().unwrap().create_surface(&qh, ());
    let spbm = state.spbm.clone().unwrap();
    let viewporter = state.viewporter.clone().unwrap();
    let viewport = viewporter.get_viewport(&surface, &qh, ());
    let parent = state.window(&win.surface).xdg_surface.clone();
    let (w, h) = state
        .window(&win.surface)
        .configures_received
        .last()
        .unwrap()
        .1
        .size;

    let positioner = shell.create_positioner(&qh, ears.clone());
    positioner.set_size(301, 151);
    positioner.set_anchor_rect(w - 100, h - 50, 1, 1);
    positioner.set_gravity(Gravity::BottomRight);
    positioner.set_anchor(Anchor::BottomRight);
    let xdg_surface = shell.get_xdg_surface(&surface, &qh, ears.clone());
    xdg_surface.get_popup(Some(&parent), &positioner, &qh, ears);
    surface.commit();
    f.double_roundtrip(win.client);

    let buffer = spbm.create_u32_rgba_buffer(u32::MAX, u32::MAX, u32::MAX, u32::MAX, &qh, ());
    surface.attach(Some(&buffer), 0, 0);
    viewport.set_destination(301, 151);
    surface.commit();
    f.double_roundtrip(win.client);
    (win.client, surface)
}
