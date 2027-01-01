//! From the moment when the lock is asked for, it alone hears what is typed: not the window that
//! had the keys, no input method, no menu, and nobody on the bus. After unlocking everything goes
//! on as before, and nobody has to ask anew.

use std::sync::{Arc, Mutex};

use smithay::reexports::wayland_protocols::wp::text_input::zv3::client::zwp_text_input_manager_v3::ZwpTextInputManagerV3;
use smithay::reexports::wayland_protocols::wp::text_input::zv3::client::zwp_text_input_v3::{
    self, ChangeCause, ZwpTextInputV3,
};
use smithay::reexports::wayland_protocols_misc::zwp_input_method_v2::client::zwp_input_method_keyboard_grab_v2::{
    self, ZwpInputMethodKeyboardGrabV2,
};
use smithay::reexports::wayland_protocols_misc::zwp_input_method_v2::client::zwp_input_method_manager_v2::ZwpInputMethodManagerV2;
use smithay::reexports::wayland_protocols_misc::zwp_input_method_v2::client::zwp_input_method_v2::{
    self, ZwpInputMethodV2,
};
use wayland_client::protocol::wl_keyboard::KeyState;
use wayland_client::protocol::wl_seat::WlSeat;
use wayland_client::{Connection, Dispatch, QueueHandle, WEnum};

use super::hand::{ask_for_lock, bind, Her};
use super::keys::{heard, Door};
use super::program::{Ears, Heard};
use super::promises::listen;
use super::*;
use crate::tests::client::State;

const PRESSED: KeyState = KeyState::Pressed;
const RELEASED: KeyState = KeyState::Released;
const NOTHING: [u32; 0] = [];

/// What an input method or a text field is told, in words.
#[derive(Clone, Default)]
struct Log(Arc<Mutex<Vec<String>>>);

impl Log {
    fn say(&self, word: impl Into<String>) {
        self.0.lock().unwrap().push(word.into());
    }

    /// What came since the last time.
    fn take(&self) -> Vec<String> {
        std::mem::take(&mut self.0.lock().unwrap())
    }
}

impl Dispatch<ZwpInputMethodV2, Log> for State {
    fn event(
        _: &mut Self,
        _: &ZwpInputMethodV2,
        event: zwp_input_method_v2::Event,
        log: &Log,
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
        match event {
            zwp_input_method_v2::Event::Activate => log.say("on"),
            zwp_input_method_v2::Event::Deactivate => log.say("off"),
            zwp_input_method_v2::Event::SurroundingText { text, .. } => log.say(text),
            _ => (),
        }
    }
}

impl Dispatch<ZwpInputMethodKeyboardGrabV2, Log> for State {
    fn event(
        _: &mut Self,
        _: &ZwpInputMethodKeyboardGrabV2,
        event: zwp_input_method_keyboard_grab_v2::Event,
        log: &Log,
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
        match event {
            zwp_input_method_keyboard_grab_v2::Event::Key { key, state, .. } => {
                let is_down = state == WEnum::Value(PRESSED);
                log.say(format!("{key} {}", if is_down { "down" } else { "up" }));
            }
            zwp_input_method_keyboard_grab_v2::Event::Modifiers { .. } => log.say("modifiers"),
            _ => (),
        }
    }
}

/// A text field in which "secret" stands. It says so as soon as it has the keys, as Qt does.
struct Field(Log);

impl Dispatch<ZwpTextInputV3, Field> for State {
    fn event(
        _: &mut Self,
        text: &ZwpTextInputV3,
        event: zwp_text_input_v3::Event,
        field: &Field,
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
        match event {
            zwp_text_input_v3::Event::Enter { .. } => {
                text.enable();
                text.set_surrounding_text("secret".into(), 6, 6);
                text.set_text_change_cause(ChangeCause::Other);
                text.commit();
            }
            zwp_text_input_v3::Event::CommitString { text } => field.0.say(text.unwrap()),
            _ => (),
        }
    }
}

fn text_field(f: &mut Fixture, client: ClientId) -> Log {
    let seat: WlSeat = bind(f, client);
    let texts: ZwpTextInputManagerV3 = bind(f, client);
    let (log, qh) = (Log::default(), f.client(client).qh.clone());
    texts.get_text_input(&seat, &qh, Field(log.clone()));
    f.double_roundtrip(client);
    log
}

/// A program that says that it is the input method.
struct Method {
    her: Her,
    method: ZwpInputMethodV2,
    log: Log,
}

impl Method {
    fn new(f: &mut Fixture) -> Self {
        let her = Her::new(f);
        let methods: ZwpInputMethodManagerV2 = bind(f, her.client);
        let seat: WlSeat = bind(f, her.client);
        let (log, qh) = (Log::default(), f.client(her.client).qh.clone());
        let method = methods.get_input_method(&seat, &qh, log.clone());
        her.sent(f);
        Self { her, method, log }
    }

    fn grab(&self, f: &mut Fixture) {
        let qh = f.client(self.her.client).qh.clone();
        self.method.grab_keyboard(&qh, self.log.clone());
        self.her.sent(f);
        // It is told what is held down at that moment.
        self.heard(f);
    }

    fn heard(&self, f: &mut Fixture) -> Vec<String> {
        f.double_roundtrip(self.her.client);
        self.log.take()
    }
}

/// A window whose program has ears.
fn window_with_ears(f: &mut Fixture) -> (Win, Ears) {
    let client = f.add_client();
    let ears = Ears::new(f, client);
    let a = open_with(f, client, "a", None, |_| ());
    settle(f, &[&a]);
    f.double_roundtrip(client);
    ears.heard();
    (a, ears)
}

/// All that this program hears of the keyboard from now on.
fn hears(f: &mut Fixture, win: &Win, ears: &Ears) -> Vec<u32> {
    f.double_roundtrip(win.client);
    ears.typed()
}

/// The lock may take a second until it shows something. Whoever types their password in that second
/// writes it into nobody's window, and no shortcut does anything.
#[test]
fn nobody_hears_what_is_typed_on_the_way_to_the_lock() {
    let mut f = set_up();
    let (a, ears) = window_with_ears(&mut f);
    f.press(&[A]);
    assert_eq!(hears(&mut f, &a, &ears), [A]);
    let mut hear = listen(&mut f, "field-locking");
    hear(&mut f, "FieldChanged", 50);

    let lock = ask_for_lock(&mut f);
    // Before the engine has done anything else.
    f.key(A, true);
    f.key(A, false);
    f.press(&[SUPER, W]);
    f.key(SUPER, true);
    // Longer than it takes until Super shows the names.
    assert_eq!(hear(&mut f, "FieldChanged", 600), 0);
    f.key(SUPER, false);
    assert!(!f.niri().is_locked());
    assert_eq!(hears(&mut f, &a, &ears), NOTHING);
    assert!(!window(&mut f, &a).close_requested);

    // As soon as it shows something, it has them.
    let door = Door::of(&mut f, lock);
    heard(&mut f, door.client, &door.surface);
    f.press(&[A]);
    let both = [(A, PRESSED), (A, RELEASED)];
    assert_eq!(heard(&mut f, door.client, &door.surface), both);
    assert_eq!(hears(&mut f, &a, &ears), NOTHING);
    door.open(&mut f);
    f.press(&[A]);
    assert_eq!(hears(&mut f, &a, &ears), [A]);
}

/// An input method takes all keys before the window gets them, and gives back what it does not
/// need. Behind the lock they go past it, whenever it has taken them.
#[test]
fn no_input_method_hears_the_password() {
    for is_before in [true, false] {
        let mut f = set_up();
        let (a, ears) = window_with_ears(&mut f);
        let method = Method::new(&mut f);
        if is_before {
            method.grab(&mut f);
            f.press(&[A]);
            assert_eq!(method.heard(&mut f), ["30 down", "30 up"]);
            assert_eq!(hears(&mut f, &a, &ears), NOTHING);
        }
        let door = Door::shut(&mut f);
        if !is_before {
            method.grab(&mut f);
        }
        method.heard(&mut f);
        heard(&mut f, door.client, &door.surface);
        f.press(&[A]);
        f.press(&[SHIFT, A]);
        let all = [
            (A, PRESSED),
            (A, RELEASED),
            (SHIFT, PRESSED),
            (A, PRESSED),
            (A, RELEASED),
            (SHIFT, RELEASED),
        ];
        assert_eq!(heard(&mut f, door.client, &door.surface), all);
        assert_eq!(method.heard(&mut f), [""; 0], "before: {is_before}");
        // What it hands on is not typed there either: it has heard nothing.
        method.her.key(&mut f, A, true);
        method.her.key(&mut f, A, false);
        assert_eq!(heard(&mut f, door.client, &door.surface), []);

        door.open(&mut f);
        method.heard(&mut f);
        f.press(&[A]);
        assert_eq!(method.heard(&mut f), ["30 down", "30 up"]);
        assert_eq!(hears(&mut f, &a, &ears), NOTHING);
    }
}

/// A text field tells the input method what stands in it, and lets it write there. That of the lock
/// does neither.
#[test]
fn no_input_method_reads_or_writes_the_password() {
    let mut f = set_up();
    let method = Method::new(&mut f);
    let (a, _) = window_with_ears(&mut f);
    let text = text_field(&mut f, a.client);
    let b = open(&mut f, "b");
    settle(&mut f, &[&a, &b]);
    let write = |f: &mut Fixture| {
        method.method.commit_string("x".into());
        method.method.commit(0);
        method.her.sent(f);
    };
    // Back to its window, and the field has the keys.
    word(&mut f, What::Home2);
    word(&mut f, What::Home1);
    assert_eq!(keys(&mut f), "a");
    f.double_roundtrip(a.client);
    assert!(method
        .heard(&mut f)
        .ends_with(&["on".into(), "secret".into()]));
    write(&mut f);
    f.double_roundtrip(a.client);
    assert_eq!(text.take(), ["x"]);

    let lock = ask_for_lock(&mut f);
    let client = f.state.clients.last().unwrap().id;
    let password = text_field(&mut f, client);
    let door = Door::of(&mut f, lock);
    f.press(&[A]);
    f.double_roundtrip(door.client);
    let heard = method.heard(&mut f);
    assert!(heard.iter().all(|x| x == "off"), "{heard:?}");
    write(&mut f);
    f.double_roundtrip(door.client);
    f.double_roundtrip(a.client);
    assert_eq!((password.take(), text.take()), (vec![], vec![]));

    door.open(&mut f);
    f.double_roundtrip(a.client);
    assert!(method
        .heard(&mut f)
        .ends_with(&["on".into(), "secret".into()]));
    write(&mut f);
    f.double_roundtrip(a.client);
    assert_eq!(text.take(), ["x"]);
}

/// A menu keeps the keys while it is open. The lock closes it, and none opens behind it.
#[test]
fn no_menu_keeps_the_keys_from_the_lock() {
    for is_before in [true, false] {
        let mut f = set_up();
        let (a, ears) = window_with_ears(&mut f);
        f.point_at(960., 540.);
        f.button(BUTTON_LEFT, true);
        f.double_roundtrip(a.client);
        if is_before {
            ears.open_menu(&mut f, a.client, &a.surface);
            assert!(!ears.heard().contains(&Heard::MenuGone));
        }
        let _lock = ask_for_lock(&mut f);
        if !is_before {
            ears.ask_for_menu(&mut f, a.client, &a.surface);
        }
        f.niri_state().refresh_and_flush_clients();
        f.double_roundtrip(a.client);
        assert!(ears.heard().contains(&Heard::MenuGone), "{is_before}");
        f.press(&[A]);
        assert_eq!(hears(&mut f, &a, &ears), NOTHING, "{is_before}");
        assert!(!f.niri().is_locked());
    }
}

/// What the engine repeats while a key is held stops where the lock begins, and does not go on
/// behind it. What is held at the lock repeats there.
#[test]
fn a_held_key_does_not_repeat_into_the_lock() {
    let config = CONFIG.replace("repeat-rate 0;", "repeat-delay 100; repeat-rate 50;");
    let mut f = Fixture::with_config(Config::parse_mem(&config).unwrap());
    f.add_output(1, (1920, 1080));
    let a = open(&mut f, "a");
    settle(&mut f, &[&a]);
    let repeats = |f: &mut Fixture, client, surface: &WlSurface| {
        wait(f, 300);
        let heard = heard(f, client, surface).into_iter();
        let repeated = heard.filter(|(_, state)| *state == KeyState::Repeated);
        repeated.count()
    };
    f.key(DELETE, true);
    assert!(repeats(&mut f, a.client, &a.surface) > 0);
    let lock = ask_for_lock(&mut f);
    f.niri_state().refresh_and_flush_clients();
    heard(&mut f, a.client, &a.surface);
    assert_eq!(repeats(&mut f, a.client, &a.surface), 0);
    let door = Door::of(&mut f, lock);
    assert_eq!(repeats(&mut f, door.client, &door.surface), 0);
    f.key(DELETE, false);
    f.key(DELETE, true);
    assert!(repeats(&mut f, door.client, &door.surface) > 0);
    assert_eq!(repeats(&mut f, a.client, &a.surface), 0);
    door.open(&mut f);
    heard(&mut f, a.client, &a.surface);
    assert_eq!(repeats(&mut f, a.client, &a.surface), 0);
}

/// Whoever cannot see has a program that hears each key over the bus, or takes some for itself, and
/// reads aloud. It hears nothing of the password, and does not have to ask anew afterwards.
#[cfg(feature = "xdp-gnome-screencast")]
#[test]
fn no_screen_reader_hears_the_password() {
    use std::sync::mpsc::channel;

    use zbus::blocking::{Connection, Proxy};

    use super::stop::cast::{on_the_bus, own_bus};
    use crate::dbus::DBusServers;

    const INSERT: u32 = 110;
    const H: u32 = 35;
    const INSERT_SYM: u32 = 0xff63;
    let Some(_bus) = own_bus("lock::no_screen_reader_hears_the_password") else {
        return;
    };
    let mut f = on_the_bus();
    DBusServers::start(f.niri_state(), false);
    let (a, ears) = window_with_ears(&mut f);

    let bus = Connection::session().unwrap();
    let to = "org.freedesktop.a11y.Manager";
    let path = "/org/freedesktop/a11y/Manager";
    let name = "org.freedesktop.a11y.KeyboardMonitor";
    let reader = Proxy::new(&bus, to, path, name).unwrap();
    let mut keys = reader.receive_signal("KeyEvent").unwrap();
    let (tx, rx) = channel();
    std::thread::spawn(move || {
        while let Some(event) = keys.next() {
            let all: (bool, u32, u32, u32, u16) = event.body().deserialize().unwrap();
            // The number that Linux has for it.
            tx.send((u32::from(all.4) - 8, !all.0)).unwrap();
        }
    });
    let reads = |f: &mut Fixture| {
        wait(f, 100);
        rx.try_iter().collect::<Vec<_>>()
    };
    let call = |what: &str| reader.call::<_, _, ()>(what, &()).unwrap();
    let both = |key: u32| [(key, true), (key, false)];
    let pressed = |key: u32| [(key, PRESSED), (key, RELEASED)];

    // It only listens; it takes everything; or it takes what is typed with its own key.
    for way in ["WatchKeyboard", "GrabKeyboard", "SetKeyGrabs"] {
        let insert_h = |f: &mut Fixture| f.press(&[INSERT, H]);
        if way == "SetKeyGrabs" {
            let nothing = Vec::<(u32, u32)>::new();
            let own = (vec![INSERT_SYM], nothing);
            reader.call::<_, _, ()>(way, &own).unwrap();
            insert_h(&mut f);
            let all = [(INSERT, true), (H, true), (H, false), (INSERT, false)];
            assert_eq!(reads(&mut f), all, "{way}");
            // It holds its key down while the lock comes. A second press within a moment would be
            // meant for the window.
            wait(&mut f, 700);
            f.key(INSERT, true);
            assert_eq!(reads(&mut f), [(INSERT, true)]);
        } else {
            call(way);
            f.press(&[A]);
            assert_eq!(reads(&mut f), both(A), "{way}");
            let hears_too = if way == "WatchKeyboard" {
                &[A][..]
            } else {
                &[]
            };
            assert_eq!(hears(&mut f, &a, &ears), hears_too, "{way}");
        }

        let lock = ask_for_lock(&mut f);
        f.press(&[A]);
        assert_eq!(reads(&mut f), [], "{way}");
        assert!(!f.niri().is_locked());
        let door = Door::of(&mut f, lock);
        heard(&mut f, door.client, &door.surface);
        if way == "SetKeyGrabs" {
            // Or it would believe that this key is still down.
            f.key(INSERT, false);
            assert_eq!(reads(&mut f), [(INSERT, false)]);
        }
        for key in [A, INSERT, H] {
            f.press(&[key]);
            assert_eq!(heard(&mut f, door.client, &door.surface), pressed(key));
        }
        f.press(&[INSERT, H]);
        assert_eq!(reads(&mut f), [], "{way}");
        door.open(&mut f);

        if way == "SetKeyGrabs" {
            wait(&mut f, 700);
            insert_h(&mut f);
            assert_eq!(reads(&mut f).len(), 4);
        } else {
            f.press(&[A]);
            assert_eq!(reads(&mut f), both(A), "{way}");
            call(&format!("Un{}", way.replace('W', "w").replace('G', "g")));
        }
        hears(&mut f, &a, &ears);
    }
}
