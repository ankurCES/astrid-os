//! A program with a keyboard and a mouse. The other test programs have none, so with them a test
//! only sees where the engine would send a key. Here it sees what arrives.

use std::cmp::min;
use std::fs::File;
use std::os::unix::fs::FileExt as _;
use std::sync::{Arc, Mutex};

use smithay::input::keyboard::{xkb, Keycode};
use smithay::reexports::wayland_protocols::xdg::shell::client::xdg_popup::{self, XdgPopup};
use smithay::reexports::wayland_protocols::xdg::shell::client::xdg_positioner::XdgPositioner;
use smithay::reexports::wayland_protocols::xdg::shell::client::xdg_surface::{self, XdgSurface};
use wayland_client::protocol::wl_keyboard::{self, WlKeyboard};
use wayland_client::protocol::wl_pointer::{self, WlPointer};
use wayland_client::protocol::wl_registry::{self, WlRegistry};
use wayland_client::protocol::wl_seat::{self, WlSeat};
use wayland_client::protocol::wl_surface::WlSurface;
use wayland_client::{Connection, Dispatch, Proxy as _, QueueHandle, WEnum};

use crate::tests::client::{ClientId, State};
use crate::tests::fixture::Fixture;

/// What a program hears. Keys and buttons with their Linux numbers.
#[derive(Debug, Clone, PartialEq)]
pub enum Heard {
    KeysOn(WlSurface),
    KeysOff(WlSurface),
    Key(u32, bool),
    /// It is held, and the engine says so again.
    KeyAgain(u32),
    MouseOn(WlSurface, f64, f64),
    MouseOff(WlSurface),
    Mouse(f64, f64),
    Button(u32, bool),
    Wheel,
    /// The menu was closed by the engine.
    MenuGone,
}

#[derive(Default)]
struct Inner {
    version: u32,
    seat: Option<WlSeat>,
    keyboard: Option<WlKeyboard>,
    pointer: Option<WlPointer>,
    heard: Vec<Heard>,
    /// Of the last press of a button: programs name it when they ask to be moved.
    serial: u32,
    /// What it knows of the keyboard, and which keys went down with which others.
    keymap: String,
    mods: [u32; 4],
    pressed: Vec<(u32, [u32; 4])>,
    /// How far the wheel went. Nothing where it stopped.
    turned: Vec<Option<f64>>,
    /// Since when the pointer is over it.
    entered: u32,
}

#[derive(Clone, Default)]
pub struct Ears(Arc<Mutex<Inner>>);

/// A menu of a window that is open and has the keyboard.
pub struct Menu {
    pub surface: WlSurface,
}

impl Ears {
    pub fn new(f: &mut Fixture, client: ClientId) -> Self {
        Self::of_version(f, client, 5)
    }

    /// Newer programs do not repeat a held key themselves.
    pub fn of_version(f: &mut Fixture, client: ClientId, version: u32) -> Self {
        let ears = Self::default();
        ears.0.lock().unwrap().version = version;
        let program = f.client(client);
        program.display.get_registry(&program.qh, ears.clone());
        // One way for the seat, one for its keyboard and mouse.
        f.double_roundtrip(client);
        f.double_roundtrip(client);
        let inner = ears.0.lock().unwrap();
        assert!(inner.keyboard.is_some() && inner.pointer.is_some());
        drop(inner);
        ears
    }

    /// What was heard since the last time.
    pub fn heard(&self) -> Vec<Heard> {
        std::mem::take(&mut self.0.lock().unwrap().heard)
    }

    /// The keys that went down since the last time. Everything else is forgotten.
    pub fn typed(&self) -> Vec<u32> {
        let heard = self.heard().into_iter();
        let keys = heard.filter_map(|heard| match heard {
            Heard::Key(key, true) => Some(key),
            _ => None,
        });
        keys.collect()
    }

    /// The ways of the wheel since the last time.
    pub fn turned(&self) -> Vec<Option<f64>> {
        std::mem::take(&mut self.0.lock().unwrap().turned)
    }

    /// What a program would write that was typed since the last time.
    pub fn wrote(&self) -> String {
        let mut inner = self.0.lock().unwrap();
        let context = xkb::Context::new(xkb::CONTEXT_NO_FLAGS);
        let (format, flags) = (xkb::KEYMAP_FORMAT_TEXT_V1, xkb::KEYMAP_COMPILE_NO_FLAGS);
        let keymap = inner.keymap.clone();
        let keymap = xkb::Keymap::new_from_string(&context, keymap, format, flags).unwrap();
        let pressed = std::mem::take(&mut inner.pressed).into_iter();
        let letters = pressed.map(|(key, [down, latched, locked, layout])| {
            let mut state = xkb::State::new(&keymap);
            state.update_mask(down, latched, locked, 0, 0, layout);
            state.key_get_utf8(Keycode::new(key + 8))
        });
        letters.collect()
    }

    /// Shift and the like, as the program knows it.
    pub fn mods(&self) -> [u32; 4] {
        self.0.lock().unwrap().mods
    }

    pub fn seat(&self) -> WlSeat {
        self.0.lock().unwrap().seat.clone().unwrap()
    }

    pub fn serial(&self) -> u32 {
        self.0.lock().unwrap().serial
    }

    pub fn mouse(&self) -> WlPointer {
        self.0.lock().unwrap().pointer.clone().unwrap()
    }

    pub fn entered(&self) -> u32 {
        self.0.lock().unwrap().entered
    }

    /// Asks for a menu at the upper left corner of a window, as after a click.
    pub fn ask_for_menu(&self, f: &mut Fixture, client: ClientId, window: &WlSurface) -> Menu {
        let state = &mut f.client(client).state;
        let qh = state.qh.clone();
        let shell = state.xdg_wm_base.clone().unwrap();
        let surface = state.create_surface();
        let parent = state.window(window).xdg_surface.clone();
        let positioner = shell.create_positioner(&qh, self.clone());
        positioner.set_size(200, 300);
        positioner.set_anchor_rect(10, 10, 1, 1);
        let xdg_surface = shell.get_xdg_surface(&surface, &qh, self.clone());
        let popup = xdg_surface.get_popup(Some(&parent), &positioner, &qh, self.clone());
        popup.grab(&self.seat(), self.serial());
        surface.commit();
        f.double_roundtrip(client);
        Menu { surface }
    }

    pub fn open_menu(&self, f: &mut Fixture, client: ClientId, window: &WlSurface) -> Menu {
        let menu = self.ask_for_menu(f, client, window);
        let state = &mut f.client(client).state;
        let qh = state.qh.clone();
        let spbm = state.spbm.as_ref().unwrap();
        let buffer = spbm.create_u32_rgba_buffer(0, 0, 0, u32::MAX, &qh, ());
        let viewporter = state.viewporter.as_ref().unwrap();
        let viewport = viewporter.get_viewport(&menu.surface, &qh, ());
        menu.surface.attach(Some(&buffer), 0, 0);
        viewport.set_destination(200, 300);
        menu.surface.commit();
        f.double_roundtrip(client);
        menu
    }

    fn hear(&self, heard: Heard) {
        self.0.lock().unwrap().heard.push(heard);
    }
}

impl Dispatch<WlRegistry, Ears> for State {
    fn event(
        _: &mut Self,
        registry: &WlRegistry,
        event: wl_registry::Event,
        ears: &Ears,
        _: &Connection,
        qh: &QueueHandle<Self>,
    ) {
        if let wl_registry::Event::Global {
            name,
            interface,
            version,
        } = event
        {
            if interface == WlSeat::interface().name {
                let version = min(version, ears.0.lock().unwrap().version);
                let seat = registry.bind(name, version, qh, ears.clone());
                ears.0.lock().unwrap().seat = Some(seat);
            }
        }
    }
}

impl Dispatch<WlSeat, Ears> for State {
    fn event(
        _: &mut Self,
        seat: &WlSeat,
        event: wl_seat::Event,
        ears: &Ears,
        _: &Connection,
        qh: &QueueHandle<Self>,
    ) {
        let wl_seat::Event::Capabilities {
            capabilities: WEnum::Value(can),
        } = event
        else {
            return;
        };
        let mut inner = ears.0.lock().unwrap();
        if can.contains(wl_seat::Capability::Keyboard) && inner.keyboard.is_none() {
            inner.keyboard = Some(seat.get_keyboard(qh, ears.clone()));
        }
        if can.contains(wl_seat::Capability::Pointer) && inner.pointer.is_none() {
            inner.pointer = Some(seat.get_pointer(qh, ears.clone()));
        }
    }
}

impl Dispatch<WlKeyboard, Ears> for State {
    fn event(
        _: &mut Self,
        _: &WlKeyboard,
        event: wl_keyboard::Event,
        ears: &Ears,
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
        match event {
            wl_keyboard::Event::Enter { surface, .. } => ears.hear(Heard::KeysOn(surface)),
            wl_keyboard::Event::Leave { surface, .. } => ears.hear(Heard::KeysOff(surface)),
            wl_keyboard::Event::Key { key, state, .. } => {
                if state == WEnum::Value(wl_keyboard::KeyState::Repeated) {
                    return ears.hear(Heard::KeyAgain(key));
                }
                let is_down = state == WEnum::Value(wl_keyboard::KeyState::Pressed);
                ears.hear(Heard::Key(key, is_down));
                let mut inner = ears.0.lock().unwrap();
                let mods = inner.mods;
                inner.pressed.extend(is_down.then_some((key, mods)));
            }
            wl_keyboard::Event::Modifiers {
                mods_depressed: down,
                mods_latched: latched,
                mods_locked: locked,
                group,
                ..
            } => ears.0.lock().unwrap().mods = [down, latched, locked, group],
            wl_keyboard::Event::Keymap { fd, size, .. } => {
                let mut text = vec![0; size as usize - 1];
                File::from(fd).read_exact_at(&mut text, 0).unwrap();
                ears.0.lock().unwrap().keymap = String::from_utf8(text).unwrap();
            }
            _ => (),
        }
    }
}

impl Dispatch<WlPointer, Ears> for State {
    fn event(
        _: &mut Self,
        _: &WlPointer,
        event: wl_pointer::Event,
        ears: &Ears,
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
        match event {
            wl_pointer::Event::Enter {
                surface,
                surface_x,
                surface_y,
                serial,
            } => {
                ears.0.lock().unwrap().entered = serial;
                ears.hear(Heard::MouseOn(surface, surface_x, surface_y));
            }
            wl_pointer::Event::Leave { surface, .. } => ears.hear(Heard::MouseOff(surface)),
            wl_pointer::Event::Motion {
                surface_x,
                surface_y,
                ..
            } => ears.hear(Heard::Mouse(surface_x, surface_y)),
            wl_pointer::Event::Button {
                serial,
                button,
                state,
                ..
            } => {
                let is_down = state == WEnum::Value(wl_pointer::ButtonState::Pressed);
                if is_down {
                    ears.0.lock().unwrap().serial = serial;
                }
                ears.hear(Heard::Button(button, is_down));
            }
            wl_pointer::Event::Axis { value, .. } => {
                ears.0.lock().unwrap().turned.push(Some(value));
                ears.hear(Heard::Wheel);
            }
            wl_pointer::Event::AxisStop { .. } => ears.0.lock().unwrap().turned.push(None),
            _ => (),
        }
    }
}

impl Dispatch<XdgSurface, Ears> for State {
    fn event(
        _: &mut Self,
        surface: &XdgSurface,
        event: xdg_surface::Event,
        _: &Ears,
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
        if let xdg_surface::Event::Configure { serial } = event {
            surface.ack_configure(serial);
        }
    }
}

impl Dispatch<XdgPopup, Ears> for State {
    fn event(
        _: &mut Self,
        _: &XdgPopup,
        event: xdg_popup::Event,
        ears: &Ears,
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
        if let xdg_popup::Event::PopupDone = event {
            ears.hear(Heard::MenuGone);
        }
    }
}

impl Dispatch<XdgPositioner, Ears> for State {
    fn event(
        _: &mut Self,
        _: &XdgPositioner,
        _: <XdgPositioner as wayland_client::Proxy>::Event,
        _: &Ears,
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
    }
}
