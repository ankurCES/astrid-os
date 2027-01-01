//! Astrid's hand against the hand of the person. The person has to win every time.

use std::fs::File;
use std::io::Write as _;
use std::os::fd::AsFd as _;
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;

use smithay::input::keyboard::xkb;
use smithay::reexports::wayland_protocols::ext::session_lock::v1::client::ext_session_lock_manager_v1::ExtSessionLockManagerV1;
use smithay::reexports::wayland_protocols::ext::session_lock::v1::client::ext_session_lock_v1::ExtSessionLockV1;
use smithay::reexports::wayland_protocols_misc::zwp_input_method_v2::client::zwp_input_method_manager_v2::ZwpInputMethodManagerV2;
use smithay::reexports::wayland_protocols_misc::zwp_input_method_v2::client::zwp_input_method_v2::ZwpInputMethodV2;
use smithay::reexports::wayland_protocols_misc::zwp_virtual_keyboard_v1::client::zwp_virtual_keyboard_manager_v1::ZwpVirtualKeyboardManagerV1;
use smithay::reexports::wayland_protocols_misc::zwp_virtual_keyboard_v1::client::zwp_virtual_keyboard_v1::ZwpVirtualKeyboardV1;
use smithay::reexports::wayland_protocols_wlr::layer_shell::v1::client::zwlr_layer_shell_v1::Layer;
use smithay::reexports::wayland_protocols_wlr::layer_shell::v1::client::zwlr_layer_surface_v1::{
    Anchor, KeyboardInteractivity,
};
use smithay::reexports::wayland_protocols_wlr::virtual_pointer::v1::client::zwlr_virtual_pointer_manager_v1::ZwlrVirtualPointerManagerV1;
use smithay::reexports::wayland_protocols_wlr::virtual_pointer::v1::client::zwlr_virtual_pointer_v1::ZwlrVirtualPointerV1;
use wayland_client::protocol::wl_data_device::{self, WlDataDevice};
use wayland_client::protocol::wl_data_device_manager::WlDataDeviceManager;
use wayland_client::protocol::wl_keyboard::KeymapFormat;
use wayland_client::protocol::wl_pointer::{Axis, ButtonState};
use wayland_client::protocol::wl_registry::WlRegistry;
use wayland_client::protocol::wl_seat::WlSeat;
use wayland_client::{Connection, Dispatch, Proxy, QueueHandle};

use super::program::{Ears, Heard};
use super::*;
use crate::tests::client::{LayerConfigureProps, State};
use crate::utils::spawning::store_and_increase_nofile_rlimit;

/// The objects of this file say nothing that matters.
pub(super) struct Quiet;

impl<P: Proxy> Dispatch<P, Quiet> for State {
    fn event(_: &mut Self, _: &P, _: P::Event, _: &Quiet, _: &Connection, _: &QueueHandle<Self>) {}
}

/// Her programs: one that moves the pointer, as `desk` does, and one that types, as `wtype` does.
pub(super) struct Her {
    pub(super) client: ClientId,
    pointer: ZwlrVirtualPointerV1,
    pub(super) keyboard: ZwpVirtualKeyboardV1,
}

pub(super) fn bind<P: Proxy + 'static>(f: &mut Fixture, client: ClientId) -> P {
    let client = f.client(client);
    let globals = client.state.globals.iter();
    let name = P::interface().name;
    let global = globals.clone().find(|x| x.interface == name).unwrap();
    let registry: WlRegistry = client.display.get_registry(&client.qh, Quiet);
    registry.bind(global.name, 1, &client.qh, Quiet)
}

impl Her {
    pub(super) fn new(f: &mut Fixture) -> Self {
        let client = f.add_client();
        let qh = f.client(client).qh.clone();
        let seat: WlSeat = bind(f, client);
        let pointers: ZwlrVirtualPointerManagerV1 = bind(f, client);
        let keyboards: ZwpVirtualKeyboardManagerV1 = bind(f, client);
        let pointer = pointers.create_virtual_pointer(Some(&seat), &qh, Quiet);
        let keyboard = keyboards.create_virtual_keyboard(&seat, &qh, Quiet);

        let context = xkb::Context::new(xkb::CONTEXT_NO_FLAGS);
        let flags = xkb::KEYMAP_COMPILE_NO_FLAGS;
        // Not the one of the person: Y and Z are exchanged in it.
        let map = xkb::Keymap::new_from_names(&context, "", "", "de", "", None, flags).unwrap();
        let map = map.get_as_string(xkb::KEYMAP_FORMAT_TEXT_V1) + "\0";
        let path = scratch("keymap");
        File::create(&path)
            .unwrap()
            .write_all(map.as_bytes())
            .unwrap();
        let file = File::open(&path).unwrap();
        std::fs::remove_file(path).unwrap();
        keyboard.keymap(KeymapFormat::XkbV1.into(), file.as_fd(), map.len() as u32);
        let her = Self {
            client,
            pointer,
            keyboard,
        };
        her.sent(f);
        her
    }

    /// Everything that she did has reached the engine.
    pub(super) fn sent(&self, f: &mut Fixture) {
        f.double_roundtrip(self.client);
        f.niri_state().refresh_and_flush_clients();
    }

    pub(super) fn point_at(&self, f: &mut Fixture, (x, y): (f64, f64)) {
        let (x, y) = (x as u32, y as u32);
        self.pointer.motion_absolute(0, x, y, 1920, 1080);
        self.pointer.frame();
        self.sent(f);
    }

    pub(super) fn button(&self, f: &mut Fixture, is_down: bool) {
        let state = if is_down {
            ButtonState::Pressed
        } else {
            ButtonState::Released
        };
        self.pointer.button(0, BUTTON_LEFT, state);
        self.pointer.frame();
        self.sent(f);
    }

    pub(super) fn scroll(&self, f: &mut Fixture) {
        self.pointer.axis(0, Axis::VerticalScroll, 15.);
        self.pointer.frame();
        self.sent(f);
    }

    pub(super) fn key(&self, f: &mut Fixture, key: u32, is_down: bool) {
        self.keyboard.key(0, key, is_down.into());
        self.sent(f);
    }

    /// Her programs are killed.
    fn dies(self, f: &mut Fixture) {
        f.client(self.client).connection.flush().unwrap();
        let gone = f.state.clients.iter().position(|x| x.id == self.client);
        let gone = f.state.clients.remove(gone.unwrap());
        drop((gone, self));
    }

    /// She calls herself an input method.
    pub(super) fn method(&self, f: &mut Fixture) -> ZwpInputMethodV2 {
        let methods: ZwpInputMethodManagerV2 = bind(f, self.client);
        let seat: WlSeat = bind(f, self.client);
        let qh = f.client(self.client).qh.clone();
        let method = methods.get_input_method(&seat, &qh, Quiet);
        self.sent(f);
        method
    }
}

/// A name for a file of this test alone.
pub(super) fn scratch(name: &str) -> PathBuf {
    let thread = std::thread::current().id();
    let name = format!("field-{name}-{}-{thread:?}", std::process::id());
    std::env::temp_dir().join(name)
}

pub(super) fn set_up_with(let_go: &str, halt: &str) -> Fixture {
    // These tests take seconds, so many of them are open at once.
    store_and_increase_nofile_rlimit();
    let field = format!("field {{ let-go {let_go:?}; halt {halt:?}; }};");
    let config = CONFIG.replace(r#"field { let-go "true"; halt "true"; };"#, &field);
    let mut f = Fixture::with_config(Config::parse_mem(&config).unwrap());
    f.add_output(1, (1920, 1080));
    f
}

/// Three programs, the first one in the middle, and what it hears.
pub(super) fn scene() -> (Fixture, [Win; 3], Ears, Her) {
    scene_with(set_up_with("true", "true"))
}

pub(super) fn scene_with(mut f: Fixture) -> (Fixture, [Win; 3], Ears, Her) {
    let client = f.add_client();
    let ears = Ears::new(&mut f, client);
    let a = open_with(&mut f, client, "a", None, |_| ());
    let b = open(&mut f, "b");
    let c = open(&mut f, "c");
    settle(&mut f, &[&a, &b, &c]);
    let her = Her::new(&mut f);
    ears.heard();
    (f, [a, b, c], ears, her)
}

/// The number of a window, a dialog as well.
pub(super) fn id(f: &mut Fixture, win: &Win) -> u64 {
    let mut windows = f.niri().layout.windows();
    let (_, mapped) = windows.find(|(_, x)| title(x) == win.title).unwrap();
    mapped.id().get()
}

pub(super) fn say(f: &mut Fixture, what: What, win: Option<&Win>) {
    let id = win.map(|win| id(f, win));
    let action = niri_config::Action::Field(what, id, None);
    f.niri_state().do_action(action, false, InputTime::now());
    f.niri_state().refresh_and_flush_clients();
}

/// She asks for a window. Says whether she has it.
pub(super) fn hold(f: &mut Fixture, win: &Win) -> bool {
    say(f, What::Hold, Some(win));
    held(f) == Some(id(f, win))
}

pub(super) fn held(f: &mut Fixture) -> Option<u64> {
    f.niri_state().field().held
}

pub(super) fn is_stopped(f: &mut Fixture) -> bool {
    f.niri_state().field().stopped
}

/// What a program hears of keys, buttons and the wheel.
fn deeds(f: &mut Fixture, win: &Win, ears: &Ears) -> Vec<Heard> {
    f.double_roundtrip(win.client);
    let heard = ears.heard().into_iter();
    let is_deed = |x: &Heard| matches!(x, Heard::Key(..) | Heard::Button(..) | Heard::Wheel);
    heard.filter(is_deed).collect()
}

const LEFT_DOWN: Heard = Heard::Button(BUTTON_LEFT, true);
const LEFT_UP: Heard = Heard::Button(BUTTON_LEFT, false);

#[test]
fn she_does_nothing_without_a_hold() {
    let (mut f, [a, b, _], ears, her) = scene();
    let at = centre(&mut f, &a);
    f.niri_state().move_cursor((5., 5.).into());
    let try_all = |f: &mut Fixture| {
        her.point_at(f, at);
        her.button(f, true);
        her.button(f, false);
        her.scroll(f);
        her.key(f, A, true);
        her.key(f, A, false);
        her.keyboard.modifiers(4, 0, 0, 0);
        her.sent(f);
    };
    try_all(&mut f);
    assert_eq!(deeds(&mut f, &a, &ears), []);
    let pointer = f.niri().seat.get_pointer().unwrap();
    assert_eq!(pointer.current_location(), (5., 5.).into());

    // With one, everything arrives, and nothing of it ends the hold.
    assert!(hold(&mut f, &a));
    try_all(&mut f);
    her.keyboard.modifiers(0, 0, 0, 0);
    her.sent(&mut f);
    let all = [
        LEFT_DOWN,
        LEFT_UP,
        Heard::Wheel,
        Heard::Key(A, true),
        Heard::Key(A, false),
    ];
    assert_eq!(deeds(&mut f, &a, &ears), all);
    assert!(held(&mut f).is_some());

    // And without it again nothing.
    say(&mut f, What::LetGo, None);
    try_all(&mut f);
    assert_eq!(deeds(&mut f, &a, &ears), []);

    // A window that is not hers gets nothing, also when it has the keys.
    assert!(hold(&mut f, &b));
    f.niri_complete_animations();
    let at = centre(&mut f, &a);
    her.point_at(&mut f, at);
    her.button(&mut f, true);
    her.button(&mut f, false);
    her.scroll(&mut f);
    assert_eq!(deeds(&mut f, &a, &ears), []);
    assert_eq!(middle(&mut f), ["b"]);
    let id = id(&mut f, &a);
    let window = f.niri_state().field_window(Some(id));
    f.niri_state().focus_window(&window.unwrap());
    f.niri_state().refresh_and_flush_clients();
    assert_eq!(held(&mut f), None);
    her.key(&mut f, A, true);
    assert_eq!(deeds(&mut f, &a, &ears), []);
}

#[test]
fn hold_brings_the_window_and_the_keys() {
    let (mut f, [a, b, c], _, _) = scene();
    assert_eq!(middle(&mut f), ["a"]);
    assert!(hold(&mut f, &b));
    assert_eq!(
        (middle(&mut f), keys(&mut f)),
        (vec!["b".into()], "b".into())
    );
    // The next one, while she has one.
    assert!(hold(&mut f, &c));
    assert_eq!(
        (middle(&mut f), keys(&mut f)),
        (vec!["c".into()], "c".into())
    );
    // From another Flare and from far away.
    word(&mut f, What::NewFlare);
    word(&mut f, What::Further);
    settle(&mut f, &[]);
    assert_eq!(held(&mut f), None);
    assert!(hold(&mut f, &a));
    settle(&mut f, &[]);
    assert_eq!(
        (middle(&mut f), keys(&mut f)),
        (vec!["a".into()], "a".into())
    );
    assert!(!f.niri().layout.is_overview_open());
    // It goes away by itself: so does her hold.
    window(&mut f, &a).attach_null();
    window(&mut f, &a).commit();
    f.double_roundtrip(a.client);
    f.niri_state().refresh_and_flush_clients();
    assert_eq!(held(&mut f), None);
}

#[test]
fn super_and_space_held_is_speaking() {
    let (mut f, [a, ..], ..) = scene();
    let talks = |f: &mut Fixture| f.niri_state().field().talk;
    f.key(SPACE, true);
    assert!(!talks(&mut f));
    f.key(SPACE, false);
    for other in [SHIFT, CTRL] {
        f.key(SUPER, true);
        f.key(other, true);
        f.key(SPACE, true);
        assert!(!talks(&mut f));
        for key in [SPACE, other, SUPER] {
            f.key(key, false);
        }
    }

    // Until Space goes up, whatever Super does.
    for keys in [[SPACE, SUPER], [SUPER, SPACE]] {
        f.key(SUPER, true);
        assert!(!talks(&mut f));
        f.key(SPACE, true);
        assert!(talks(&mut f));
        f.key(keys[0], false);
        assert_eq!(talks(&mut f), keys[0] == SUPER);
        f.key(keys[1], false);
        assert!(!talks(&mut f));
    }

    // She need not wait after it, as she has to after other keys.
    f.key(SUPER, true);
    f.key(SPACE, true);
    wait(&mut f, 2100);
    f.key(SPACE, false);
    f.key(SUPER, false);
    assert!(hold(&mut f, &a));
    say(&mut f, What::LetGo, None);
    f.key(SUPER, true);
    wait(&mut f, 2100);
    f.key(SUPER, false);
    assert!(!hold(&mut f, &a));

    // Nobody is heard behind the lock, also when the key is still down afterwards.
    f.key(SUPER, true);
    f.key(SPACE, true);
    assert!(talks(&mut f));
    lock(&mut f);
    assert!(!talks(&mut f));
    f.key(SPACE, false);
    f.key(SPACE, true);
    assert!(!talks(&mut f));
}

#[test]
fn a_dialog_of_her_window_is_hers() {
    let (mut f, [a, ..], ears, her) = scene();
    assert!(hold(&mut f, &a));
    let parent = window(&mut f, &a).xdg_toplevel.clone();
    let size = Some((400, 200));
    let d = open_with(&mut f, a.client, "d", size, |w| w.set_parent(Some(&parent)));
    settle(&mut f, &[&a, &d]);
    assert_eq!(keys(&mut f), "d");
    assert!(held(&mut f).is_some());
    assert!(hold(&mut f, &a));
    assert_eq!(keys(&mut f), "d");
    ears.heard();
    let at = centre(&mut f, &a);
    her.point_at(&mut f, at);
    her.button(&mut f, true);
    her.button(&mut f, false);
    her.key(&mut f, A, true);
    her.key(&mut f, A, false);
    let all = [
        LEFT_DOWN,
        LEFT_UP,
        Heard::Key(A, true),
        Heard::Key(A, false),
    ];
    assert_eq!(deeds(&mut f, &a, &ears), all);

    // She held the dialog itself, and it closes: she still has its window.
    assert!(hold(&mut f, &d));
    window(&mut f, &d).attach_null();
    window(&mut f, &d).commit();
    f.double_roundtrip(d.client);
    f.niri_state().refresh_and_flush_clients();
    assert_eq!(held(&mut f), Some(id(&mut f, &a)));
}

/// Whatever the person does, wherever: the same event ends the hold, and she cannot come back at
/// once.
#[test]
fn everything_real_ends_her_hold() {
    let deeds: [fn(&mut Fixture); 6] = [
        |f| f.key(A, true),
        |f| f.key(SHIFT, true),
        |f| f.point_at(960., 541.),
        |f| f.button(BUTTON_LEFT, true),
        |f| f.scroll(AxisSource::Finger, 0., 1.),
        |f| f.swipe(3, 0., 1.),
    ];
    for (i, deed) in deeds.into_iter().enumerate() {
        let (mut f, [a, b, _], ears, her) = scene();
        assert!(hold(&mut f, &a), "{i}");
        // Held down in the program, and more on the way.
        let at = centre(&mut f, &a);
        her.point_at(&mut f, at);
        her.button(&mut f, true);
        her.keyboard.modifiers(4, 0, 0, 0);
        her.key(&mut f, Z, true);
        self::deeds(&mut f, &a, &ears);
        deed(&mut f);
        assert_eq!(f.niri_state().hand(), (None, false), "{i}");

        // What she held down is let go in the program, and nothing else arrives.
        let after = self::deeds(&mut f, &a, &ears);
        assert!(after.contains(&LEFT_UP), "{i} {after:?}");
        assert!(after.contains(&Heard::Key(Z, false)), "{i} {after:?}");
        her.button(&mut f, false);
        her.button(&mut f, true);
        her.key(&mut f, Z, false);
        her.key(&mut f, Z, true);
        her.scroll(&mut f);
        assert_eq!(self::deeds(&mut f, &a, &ears), [], "{i}");

        for win in [&a, &b] {
            for _ in 0..20 {
                assert!(!hold(&mut f, win), "{i}");
            }
        }
        assert_eq!(middle(&mut f), ["a"], "{i}");
    }
}

#[test]
fn she_waits_until_the_person_pauses() {
    let (mut f, [a, b, _], ears, _) = scene();
    f.press(&[A]);
    wait(&mut f, 1000);
    assert!(!hold(&mut f, &b));
    assert_eq!(
        (middle(&mut f), keys(&mut f)),
        (vec!["a".into()], "a".into())
    );
    wait(&mut f, 1050);
    assert!(hold(&mut f, &b));

    // A key that is down is no pause, and a button neither.
    let press: [fn(&mut Fixture, bool); 2] = [
        |f, down| f.key(A, down),
        |f, down| f.button(BUTTON_LEFT, down),
    ];
    for press in press {
        press(&mut f, true);
        wait(&mut f, 2100);
        assert!(!hold(&mut f, &a));
        press(&mut f, false);
        wait(&mut f, 2050);
        assert!(hold(&mut f, &a));
    }
    ears.heard();
}

#[test]
fn the_key_that_ends_a_hold_is_not_for_her_window() {
    let (mut f, [a, ..], ears, _) = scene();
    assert!(hold(&mut f, &a));
    f.key(ENTER, true);
    f.key(ENTER, false);
    assert_eq!(deeds(&mut f, &a, &ears), []);
    f.press(&[A]);
    let one = [Heard::Key(A, true), Heard::Key(A, false)];
    assert_eq!(deeds(&mut f, &a, &ears), one);

    // Shift ends it too, and the letter after it is a large one.
    let (mut f, [a, ..], ears, _) = scene();
    assert!(hold(&mut f, &a));
    f.press(&[SHIFT, A]);
    let heard = deeds(&mut f, &a, &ears);
    assert_eq!(heard[..2], [Heard::Key(SHIFT, true), Heard::Key(A, true)]);

    // The shortcuts of the system work at once.
    let (mut f, [a, ..], ..) = scene();
    assert!(hold(&mut f, &a));
    f.press(&[SUPER, ONE + 1]);
    assert_eq!(middle(&mut f), ["b"]);
    assert_eq!(held(&mut f), None);
}

/// She pulls something from one window to another, and is stopped in the middle of it.
#[test]
fn a_drag_ends_without_a_drop() {
    let (mut f, [a, ..], ears, her) = scene();
    assert!(hold(&mut f, &a));
    let (x, y) = centre(&mut f, &a);
    her.point_at(&mut f, (x, y));
    her.button(&mut f, true);
    for i in 1..20 {
        her.point_at(&mut f, (x + 5. * f64::from(i), y));
    }
    let is_grabbed = |f: &mut Fixture| f.niri().seat.get_pointer().unwrap().is_grabbed();
    assert!(is_grabbed(&mut f));
    f.point_at(x, y - 50.);
    assert!(!is_grabbed(&mut f));
    assert_eq!(deeds(&mut f, &a, &ears), [LEFT_DOWN, LEFT_UP]);
    // The person drags now.
    f.button(BUTTON_LEFT, true);
    her.point_at(&mut f, (100., 100.));
    her.button(&mut f, false);
    assert!(is_grabbed(&mut f));
    let pointer = f.niri().seat.get_pointer().unwrap();
    assert_eq!(pointer.current_location(), (x, y - 50.).into());
    assert_eq!(deeds(&mut f, &a, &ears), [LEFT_DOWN]);
}

/// Hears whether something was dropped on its window.
impl Dispatch<WlDataDevice, Arc<AtomicBool>> for State {
    fn event(
        _: &mut Self,
        _: &WlDataDevice,
        event: wl_data_device::Event,
        is_dropped: &Arc<AtomicBool>,
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
        if let wl_data_device::Event::Drop = event {
            is_dropped.store(true, Ordering::SeqCst);
        }
    }
}

/// The same with something that a program lets one carry to another place, such as a file.
#[test]
fn what_she_carries_is_not_dropped() {
    // She puts it down, the person takes over, or her program ends in two ways.
    for way in 0..4 {
        let (mut f, [a, ..], ears, her) = scene();
        let is_dropped = Arc::new(AtomicBool::new(false));
        let devices: WlDataDeviceManager = bind(&mut f, a.client);
        let qh = f.client(a.client).qh.clone();
        let device = devices.get_data_device(&ears.seat(), &qh, is_dropped.clone());

        assert!(hold(&mut f, &a));
        let (x, y) = centre(&mut f, &a);
        her.point_at(&mut f, (x, y));
        her.button(&mut f, true);
        f.double_roundtrip(a.client);
        device.start_drag(None, &a.surface, None, ears.serial());
        f.double_roundtrip(a.client);
        her.point_at(&mut f, (x + 50., y));
        let pointer = f.niri().seat.get_pointer().unwrap();
        let is_carried =
            pointer.with_grab(|_, grab| crate::niri::State::is_dnd_grab(grab.as_any()));
        assert_eq!(is_carried, Some(true));

        match way {
            0 => her.button(&mut f, false),
            1 => f.point_at(x, y - 50.),
            2 => {
                her.pointer.destroy();
                her.sent(&mut f);
            }
            _ => her.dies(&mut f),
        }
        wait(&mut f, 50);
        f.double_roundtrip(a.client);
        assert!(!pointer.is_grabbed(), "{way}");
        assert_eq!(is_dropped.load(Ordering::SeqCst), way == 0, "{way}");
    }
}

/// niri takes the keys of programs through the same door as those of a keyboard. Hers are letters
/// for her window and nothing else: no shortcut, no word to Astrid, no answer to a question, and
/// they stop nothing. Neither do those of an input method.
#[test]
fn her_keys_and_clicks_are_no_shortcuts() {
    const Y: u32 = 21;
    const LOGO: u32 = 64;
    for is_method in [false, true] {
        let config = CONFIG.replace("binds {", "binds { Mod+Y { field \"home-3\"; }");
        let mut f = Fixture::with_config(Config::parse_mem(&config).unwrap());
        f.add_output(1, (1920, 1080));
        let (mut f, [a, ..], ears, her) = scene_with(f);
        if is_method {
            her.method(&mut f);
        } else {
            assert!(hold(&mut f, &a));
        }
        let at = centre(&mut f, &a);
        her.point_at(&mut f, at);
        ears.heard();
        let has_hold = held(&mut f);
        let count = f.niri_state().field().flares.len();
        her.key(&mut f, SUPER, true);
        her.keyboard.modifiers(LOGO, 0, 0, 0);
        for key in [ONE + 1, Y, Z, W, N, TAB, SPACE, F2, RIGHT, ESCAPE] {
            her.key(&mut f, key, true);
            // As long as a person holds Escape.
            wait(&mut f, if key == ESCAPE { 1200 } else { 5 });
            let now = f.niri_state().field();
            assert!(!now.talk && !now.stopped && !now.names, "{key}");
            assert_eq!(
                (now.held, now.distance, now.flares.len()),
                (has_hold, 0, count)
            );
            assert_eq!(middle(&mut f), ["a"], "{key}");
            her.key(&mut f, key, false);
            let both = [Heard::Key(key, true), Heard::Key(key, false)];
            let heard = deeds(&mut f, &a, &ears);
            assert_eq!(heard[heard.len() - 2..], both, "{key}");
        }
        assert!(!window(&mut f, &a).close_requested);
        // Her Super is down, and her mouse is still only a mouse.
        if !is_method {
            for button in [BUTTON_LEFT, BUTTON_MIDDLE, BUTTON_RIGHT] {
                for is_down in [true, false] {
                    let state = [ButtonState::Released, ButtonState::Pressed][usize::from(is_down)];
                    her.pointer.button(0, button, state);
                    her.pointer.frame();
                    her.sent(&mut f);
                    wait(&mut f, 600);
                    assert_eq!(deeds(&mut f, &a, &ears), [Heard::Button(button, is_down)]);
                }
            }
            her.scroll(&mut f);
            assert_eq!(deeds(&mut f, &a, &ears), [Heard::Wheel]);
            assert_eq!(f.niri_state().field().distance, 0);
        }

        // The person needs not wait for her Super to go up, and has the own letters at once: in
        // hers this key is Y.
        assert_eq!(held(&mut f), has_hold);
        f.press(&[SUPER, Z]);
        assert_eq!(f.niri_state().field().distance, 1);
        assert_eq!(held(&mut f), None);
    }
}

/// How many of her letters arrive after the person has moved: those that were not yet sent, and
/// those that wait in the engine.
#[test]
fn no_letter_arrives_after_letting_go() {
    let (mut f, [a, ..], ears, her) = scene();
    assert!(hold(&mut f, &a));
    for i in 0..100 {
        her.keyboard.key(i, A, 1);
        her.keyboard.key(i, A, 0);
        if i == 49 {
            her.sent(&mut f);
        }
    }
    // The second half has been sent, and the engine has not looked at it yet.
    f.client(her.client).connection.flush().unwrap();
    f.point_at(960., 541.);
    her.sent(&mut f);
    f.double_roundtrip(a.client);
    assert_eq!(ears.typed().len(), 50);
}

/// `wtype` is killed in the middle of a letter. Without the engine the letter would repeat for
/// ever.
#[test]
fn a_program_that_dies_leaves_no_key_down() {
    for is_method in [false, true] {
        let (mut f, [a, ..], ears, her) = scene();
        if is_method {
            her.method(&mut f);
        } else {
            assert!(hold(&mut f, &a));
        }
        her.key(&mut f, A, true);
        assert_eq!(deeds(&mut f, &a, &ears), [Heard::Key(A, true)]);
        her.dies(&mut f);
        wait(&mut f, 50);
        assert_eq!(deeds(&mut f, &a, &ears), [Heard::Key(A, false)]);
    }
}

#[test]
fn nobody_holds_for_ever() {
    let (mut f, [a, ..], _, her) = scene();
    assert!(hold(&mut f, &a));
    wait(&mut f, 6000);
    her.key(&mut f, A, true);
    her.key(&mut f, A, false);
    wait(&mut f, 6000);
    assert!(held(&mut f).is_some());
    // What is refused does not count as work.
    her.point_at(&mut f, (2., 2.));
    wait(&mut f, 9000);
    her.button(&mut f, true);
    assert!(held(&mut f).is_some());
    wait(&mut f, 1200);
    assert_eq!(held(&mut f), None);
}

#[test]
fn escape_for_a_second_stops_her() {
    // The program that ends everything outside takes its time, but not for ever if this test fails.
    let go = scratch("go");
    let halt = scratch("halt");
    let script =
        format!("#!/bin/sh\nfor i in $(seq 500); do [ -e {go:?} ] && exit; sleep 0.02; done\n");
    std::fs::write(&halt, script).unwrap();
    std::fs::set_permissions(&halt, std::os::unix::fs::PermissionsExt::from_mode(0o755)).unwrap();
    let (mut f, [a, ..], ears, _) = scene_with(set_up_with("true", halt.to_str().unwrap()));

    // The program gets Escape at once.
    f.key(ESCAPE, true);
    wait(&mut f, 900);
    f.key(ESCAPE, false);
    let one = [Heard::Key(ESCAPE, true), Heard::Key(ESCAPE, false)];
    assert_eq!(deeds(&mut f, &a, &ears), one);
    wait(&mut f, 200);
    assert!(!is_stopped(&mut f));

    wait(&mut f, 2000);
    assert!(hold(&mut f, &a));
    f.key(ESCAPE, true);
    assert_eq!(held(&mut f), None);
    wait(&mut f, 900);
    assert!(!is_stopped(&mut f));
    wait(&mut f, 150);
    assert!(is_stopped(&mut f));
    f.key(ESCAPE, false);
    // This one ended a hold.
    assert_eq!(deeds(&mut f, &a, &ears), []);

    // As long as it hangs she stays stopped, whatever she says.
    wait(&mut f, 2100);
    for what in [What::LetGo, What::Hold, What::Hold] {
        say(&mut f, what, Some(&a));
    }
    assert_eq!((held(&mut f), is_stopped(&mut f)), (None, true));

    std::fs::write(&go, "").unwrap();
    wait(&mut f, 300);
    assert!(!is_stopped(&mut f));
    assert!(hold(&mut f, &a));
    std::fs::remove_file(&go).unwrap();
    std::fs::remove_file(&halt).unwrap();
}

#[test]
fn she_stays_stopped_if_something_goes_wrong() {
    for halt in ["false", "/no/such/program"] {
        let (mut f, [a, ..], ..) = scene_with(set_up_with("true", halt));
        assert!(hold(&mut f, &a));
        say(&mut f, What::Stop, None);
        wait(&mut f, 300);
        assert_eq!((held(&mut f), is_stopped(&mut f)), (None, true));
        assert!(!hold(&mut f, &a));
    }
}

/// The programs are started, and in the right moment.
#[test]
fn let_go_and_halt_are_started() {
    let note = scratch("note");
    let programs = ["let-go", "halt"].map(|name| {
        let path = scratch(name);
        std::fs::write(&path, format!("#!/bin/sh\necho {name} >> {note:?}\n")).unwrap();
        let mode = std::os::unix::fs::PermissionsExt::from_mode(0o755);
        std::fs::set_permissions(&path, mode).unwrap();
        path
    });
    let [let_go, halt] = programs.each_ref().map(|path| path.to_str().unwrap());
    let (mut f, [a, ..], ..) = scene_with(set_up_with(let_go, halt));
    let read = |f: &mut Fixture| {
        wait(f, 300);
        std::fs::read_to_string(&note).unwrap_or_default()
    };
    assert!(hold(&mut f, &a));
    assert_eq!(read(&mut f), "");
    f.point_at(3., 3.);
    f.point_at(4., 4.);
    assert_eq!(read(&mut f), "let-go\n");
    f.key(ESCAPE, true);
    wait(&mut f, 1100);
    assert_eq!(read(&mut f), "let-go\nhalt\n");
    for path in programs.iter().chain([&note]) {
        std::fs::remove_file(path).unwrap();
    }
}

/// The Line is open: a question to the person, or they write something and think for a while.
#[test]
fn a_question_is_not_for_her() {
    for (keys, takes) in [
        (KeyboardInteractivity::Exclusive, true),
        (KeyboardInteractivity::OnDemand, true),
        (KeyboardInteractivity::None, false),
    ] {
        let (mut f, [a, ..], ears, her) = scene();
        assert!(hold(&mut f, &a));
        let client = f.add_client();
        let layer = f.client(client).create_layer(None, Layer::Top, "");
        let surface = layer.surface.clone();
        layer.set_configure_props(LayerConfigureProps {
            anchor: Some(Anchor::Bottom),
            size: Some((600, 40)),
            kb_interactivity: Some(keys),
            ..Default::default()
        });
        layer.commit();
        f.roundtrip(client);
        let layer = f.client(client).layer(&surface);
        layer.attach_new_buffer();
        layer.set_size(600, 40);
        layer.ack_last_and_commit();
        f.double_roundtrip(client);
        if keys == KeyboardInteractivity::OnDemand {
            f.point_at(960., 1060.);
            f.button(BUTTON_LEFT, true);
            f.button(BUTTON_LEFT, false);
            wait(&mut f, 2050);
        }
        assert_eq!(held(&mut f).is_none(), takes, "{keys:?}");
        assert_eq!(!hold(&mut f, &a), takes, "{keys:?}");
        ears.heard();
        her.key(&mut f, A, true);
        assert_eq!(deeds(&mut f, &a, &ears).is_empty(), takes, "{keys:?}");
        // It never gets her clicks.
        her.point_at(&mut f, (960., 1060.));
        her.button(&mut f, true);
        let pointer = f.niri().seat.get_pointer().unwrap();
        assert!(!pointer.is_grabbed(), "{keys:?}");
    }
}

/// The lock is asked for, and its pictures are not there yet.
pub(super) fn ask_for_lock(f: &mut Fixture) -> ExtSessionLockV1 {
    let lock = ask_again(f);
    assert!(!f.niri().is_open() && !f.niri().is_locked());
    lock
}

/// The same while it is locked already.
pub(super) fn ask_again(f: &mut Fixture) -> ExtSessionLockV1 {
    let client = f.add_client();
    let manager: ExtSessionLockManagerV1 = bind(f, client);
    let qh = f.client(client).qh.clone();
    let lock = manager.lock(&qh, Quiet);
    // The engine has heard it, and has done nothing else since.
    f.client(client).connection.flush().unwrap();
    let server = &mut f.state.server;
    let state = &mut server.state;
    server.event_loop.dispatch(Duration::ZERO, state).unwrap();
    lock
}

pub(super) fn lock(f: &mut Fixture) -> ExtSessionLockV1 {
    let lock = ask_for_lock(f);
    // It waits a moment for the pictures of the lock.
    wait(f, 1200);
    f.niri_state().refresh_and_flush_clients();
    assert!(f.niri().is_locked());
    lock
}

#[test]
fn a_locked_screen_is_not_hers() {
    let (mut f, [a, ..], ears, her) = scene();
    assert!(hold(&mut f, &a));
    lock(&mut f);
    assert_eq!(held(&mut f), None);
    assert!(!hold(&mut f, &a));
    her.point_at(&mut f, (900., 500.));
    her.button(&mut f, true);
    her.key(&mut f, A, true);
    assert_eq!(deeds(&mut f, &a, &ears), []);

    // Escape works here as well.
    let (mut f, ..) = scene_with(set_up_with("true", "false"));
    lock(&mut f);
    f.key(ESCAPE, true);
    wait(&mut f, 1050);
    assert!(is_stopped(&mut f));
}

/// niri lets the layers of an input method over the lock, for a keyboard on the screen. Any program
/// can say that it is one.
#[test]
fn nothing_lies_over_the_lock() {
    for (config, is_seen) in [(CONFIG, false), (&stock(), true)] {
        let mut f = Fixture::with_config(Config::parse_mem(config).unwrap());
        f.add_output(1, (1920, 1080));
        let her = Her::new(&mut f);
        her.method(&mut f);
        let layer = f.client(her.client).create_layer(None, Layer::Overlay, "");
        let surface = layer.surface.clone();
        layer.set_configure_props(LayerConfigureProps {
            size: Some((600, 400)),
            ..Default::default()
        });
        layer.commit();
        f.roundtrip(her.client);
        let layer = f.client(her.client).layer(&surface);
        layer.attach_new_buffer();
        layer.set_size(600, 400);
        layer.ack_last_and_commit();
        f.double_roundtrip(her.client);
        let is_there = |f: &mut Fixture| {
            let under = f.niri().contents_under((960., 540.).into());
            under.layer.is_some()
        };
        assert!(is_there(&mut f));
        lock(&mut f);
        assert_eq!(is_there(&mut f), is_seen);
    }
}

#[test]
fn escape_works_in_fullscreen_and_far_away() {
    let halt = || scene_with(set_up_with("true", "false"));
    let (mut f, [a, ..], ears, her) = halt();
    window(&mut f, &a).set_fullscreen(None);
    settle(&mut f, &[&a]);
    assert!(hold(&mut f, &a));
    ears.heard();
    her.point_at(&mut f, (3., 3.));
    her.button(&mut f, true);
    assert_eq!(deeds(&mut f, &a, &ears), [LEFT_DOWN]);
    f.key(ESCAPE, true);
    assert_eq!(deeds(&mut f, &a, &ears), [LEFT_UP]);
    wait(&mut f, 1050);
    assert!(is_stopped(&mut f));

    for steps in 1..=2 {
        let (mut f, ..) = halt();
        for _ in 0..steps {
            word(&mut f, What::Further);
        }
        settle(&mut f, &[]);
        f.key(ESCAPE, true);
        wait(&mut f, 1050);
        assert!(is_stopped(&mut f), "{steps}");
    }
}

/// An input method hands on the keys of the person, and needs no hold for that.
#[test]
fn an_input_method_still_types() {
    let (mut f, [a, ..], ears, her) = scene();
    her.method(&mut f);
    her.key(&mut f, A, true);
    assert_eq!(deeds(&mut f, &a, &ears), [Heard::Key(A, true)]);
}

/// Without the field everything is as in niri.
#[test]
fn stock_niri_refuses_nobody() {
    let mut f = Fixture::with_config(Config::parse_mem(&stock()).unwrap());
    f.add_output(1, (1920, 1080));
    let client = f.add_client();
    let ears = Ears::new(&mut f, client);
    let a = open_with(&mut f, client, "a", None, |_| ());
    let her = Her::new(&mut f);
    f.niri_complete_animations();
    f.niri_state().refresh_and_flush_clients();
    ears.heard();
    her.point_at(&mut f, (40., 40.));
    her.button(&mut f, true);
    her.button(&mut f, false);
    her.key(&mut f, A, true);
    let all = [LEFT_DOWN, LEFT_UP, Heard::Key(A, true)];
    assert_eq!(deeds(&mut f, &a, &ears), all);
}

/// The frame: around the thing, inside the edge in fullscreen, gone with the hold, and fading
/// while Escape is held.
#[test]
fn egl_the_gold_frame() {
    let (mut f, [a, b, _], ..) = scene();
    f.niri_state().backend.headless().add_renderer().unwrap();
    const GOLD: [u8; 3] = [216, 181, 106];
    let look = |f: &mut Fixture| {
        f.niri().queue_redraw_all();
        f.state.server.dispatch();
        let picture = f.niri_state().backend.headless().picture.clone();
        assert_eq!(picture.len(), 1920 * 1080 * 4);
        move |x: f64, y: f64| {
            let at = (y as usize * 1920 + x as usize) * 4;
            [picture[at], picture[at + 1], picture[at + 2]]
        }
    };
    // The middle of each side, both of its two pixels, and the ones next to them.
    let sides = |at: &dyn Fn(f64, f64) -> [u8; 3], x: f64, y: f64, w: f64, h: f64| {
        let (cx, cy) = (x + w / 2., y + h / 2.);
        let depth = |d: f64| {
            [
                (x + d, cy),
                (x + w - 1. - d, cy),
                (cx, y + d),
                (cx, y + h - 1. - d),
            ]
        };
        [-1., 0., 1., 2.].map(|d| depth(d).iter().filter(|(x, y)| at(*x, *y) == GOLD).count())
    };
    let around = |f: &mut Fixture, win: &Win| {
        let rect = thing(f, win).rect;
        (rect.x - 2., rect.y - 2., rect.width + 4., rect.height + 4.)
    };

    let (x, y, w, h) = around(&mut f, &a);
    let at = look(&mut f);
    assert_eq!(sides(&at, x, y, w, h), [0, 0, 0, 0]);
    assert!(hold(&mut f, &a));
    let at = look(&mut f);
    assert_eq!(sides(&at, x, y, w, h), [0, 4, 4, 0]);

    // It goes along with the thing.
    assert!(hold(&mut f, &b));
    settle(&mut f, &[&b]);
    let (x, y, w, h) = around(&mut f, &b);
    let at = look(&mut f);
    assert_eq!(sides(&at, x, y, w, h), [0, 4, 4, 0]);

    // In the picture after the first movement it is gone.
    f.point_at(5., 5.);
    let at = look(&mut f);
    assert_eq!(sides(&at, x, y, w, h), [0, 0, 0, 0]);

    // Escape: at first as it was, then weaker and weaker.
    wait(&mut f, 2050);
    assert!(hold(&mut f, &b));
    f.key(ESCAPE, true);
    let mut last = 217;
    for (i, ms) in [100, 350, 250, 200].into_iter().enumerate() {
        wait(&mut f, ms);
        let red = look(&mut f)(x, y + h / 2.)[0];
        // On a slow computer it is gone before the last look.
        let is_right = if i == 0 {
            red == 216
        } else {
            red < last || last < 30
        };
        assert!(is_right, "{i} {red}");
        last = red;
    }
    f.key(ESCAPE, false);
    let at = look(&mut f);
    assert!(at(x, y + h / 2.)[0] < 30);

    wait(&mut f, 2050);
    window(&mut f, &b).set_fullscreen(None);
    settle(&mut f, &[&b]);
    settle(&mut f, &[&b]);
    assert!(hold(&mut f, &b));
    let at = look(&mut f);
    let (w, h) = (1920., 1080.);
    let inside = [0., 1.].map(|d| {
        let all = [
            (d, h / 2.),
            (w - 1. - d, h / 2.),
            (w / 2., d),
            (w / 2., h - 1. - d),
        ];
        all.iter().filter(|(x, y)| at(*x, *y) == GOLD).count()
    });
    assert_eq!(inside, [4, 4]);
    assert_ne!(at(2., h / 2.), GOLD);
}

#[test]
fn nobody_is_heard_behind_a_lock_that_was_on_its_way() {
    let (mut f, ..) = scene();
    let _lock = ask_for_lock(&mut f);
    f.key(SUPER, true);
    f.key(SPACE, true);
    wait(&mut f, 1200);
    f.niri_state().refresh_and_flush_clients();
    assert!(f.niri().is_locked());
    assert!(!f.niri_state().field().talk);
}

#[test]
fn only_the_keyboard_that_speaks_ends_it_when_it_goes() {
    let (mut f, ..) = scene();
    f.key(SUPER, true);
    f.key(SPACE, true);
    f.unplug("headset");
    assert!(f.niri_state().field().talk);
    f.unplug("test");
    assert!(!f.niri_state().field().talk);
}
