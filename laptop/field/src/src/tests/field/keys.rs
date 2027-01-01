//! Who hears the next key: the window that has it, the Line, or the lock. And what no word over the
//! socket does, because only a key of the person may.

use std::io::{Read as _, Write as _};
use std::os::unix::net::UnixStream;

use smithay::reexports::wayland_protocols::ext::session_lock::v1::client::ext_session_lock_surface_v1::{
    self, ExtSessionLockSurfaceV1,
};
use smithay::reexports::wayland_protocols::ext::session_lock::v1::client::ext_session_lock_v1::ExtSessionLockV1;
use smithay::reexports::wayland_protocols::wp::text_input::zv3::client::zwp_text_input_manager_v3::ZwpTextInputManagerV3;
use smithay::reexports::wayland_protocols::wp::text_input::zv3::client::zwp_text_input_v3::{
    self, ZwpTextInputV3,
};
use smithay::reexports::wayland_protocols_misc::zwp_input_method_v2::client::zwp_input_method_v2::ZwpInputMethodV2;
use smithay::reexports::wayland_protocols_wlr::layer_shell::v1::client::zwlr_layer_shell_v1::Layer;
use smithay::reexports::wayland_protocols_wlr::layer_shell::v1::client::zwlr_layer_surface_v1::KeyboardInteractivity;
use wayland_client::protocol::wl_keyboard::KeyState;
use wayland_client::protocol::wl_seat::WlSeat;
use wayland_client::{Connection, Dispatch, QueueHandle};

use super::drawn::frame;
use super::hand::{ask_for_lock, bind, held, hold, scene_with, Her, Quiet};
use super::promises::socket;
use super::*;
use crate::tests::client::{KeyboardEvent, LayerConfigureProps, State};

const T: u32 = 20;
const RED: [u32; 3] = [u32::MAX, 0, 0];
const BLUE: [u32; 3] = [0, 0, u32::MAX];

/// The keys that a surface heard since the last time.
pub(super) fn heard(
    f: &mut Fixture,
    client: ClientId,
    surface: &WlSurface,
) -> Vec<(u32, KeyState)> {
    f.double_roundtrip(client);
    let events = f.client(client).state.recent_keyboard_events(surface);
    let keys = events.filter_map(|event| match event {
        KeyboardEvent::Key { key, state } => Some((*key, *state)),
        _ => None,
    });
    keys.collect()
}

/// Shows one color in this size.
fn paint(
    f: &mut Fixture,
    client: ClientId,
    surface: &WlSurface,
    (w, h): (i32, i32),
    rgb: [u32; 3],
) {
    let state = &mut f.client(client).state;
    let (qh, [r, g, b]) = (state.qh.clone(), rgb);
    let viewport = state.viewporter.as_ref().unwrap();
    let viewport = viewport.get_viewport(surface, &qh, ());
    let page = state.spbm.as_ref().unwrap();
    let page = page.create_u32_rgba_buffer(r, g, b, u32::MAX, &qh, ());
    surface.attach(Some(&page), 0, 0);
    surface.damage(0, 0, i32::MAX, i32::MAX);
    viewport.set_destination(w, h);
    surface.commit();
    f.double_roundtrip(client);
}

/// The lock as it really is: it covers the screen, and has a field for the password.
pub(in crate::tests) struct Door {
    pub(super) client: ClientId,
    pub(super) surface: WlSurface,
    lock: ExtSessionLockV1,
}

impl Dispatch<ExtSessionLockSurfaceV1, Password> for State {
    fn event(
        _: &mut Self,
        surface: &ExtSessionLockSurfaceV1,
        event: ext_session_lock_surface_v1::Event,
        _: &Password,
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
        if let ext_session_lock_surface_v1::Event::Configure { serial, .. } = event {
            surface.ack_configure(serial);
        }
    }
}

/// Says that somebody writes there as soon as it has the keys, as Qt does.
struct Password;

impl Dispatch<ZwpTextInputV3, Password> for State {
    fn event(
        _: &mut Self,
        text: &ZwpTextInputV3,
        event: zwp_text_input_v3::Event,
        _: &Password,
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
        if let zwp_text_input_v3::Event::Enter { .. } = event {
            text.enable();
            text.commit();
        }
    }
}

impl Door {
    pub(in crate::tests) fn shut(f: &mut Fixture) -> Self {
        let lock = ask_for_lock(f);
        Self::of(f, lock)
    }

    /// Now it shows something.
    pub(super) fn of(f: &mut Fixture, lock: ExtSessionLockV1) -> Self {
        let client = f.state.clients.last().unwrap().id;
        let seat: WlSeat = bind(f, client);
        let texts: ZwpTextInputManagerV3 = bind(f, client);
        let state = &mut f.client(client).state;
        let qh = state.qh.clone();
        texts.get_text_input(&seat, &qh, Password);
        let output = state.outputs.keys().next().unwrap().clone();
        let surface = state.create_surface();
        lock.get_lock_surface(&surface, &output, &qh, Password);
        f.double_roundtrip(client);
        let screen = f.niri().global_space.outputs().next().unwrap().clone();
        let size = f.niri().global_space.output_geometry(&screen).unwrap().size;
        paint(f, client, &surface, (size.w, size.h), BLUE);
        for _ in 0..100 {
            wait(f, 10);
            if f.niri().is_locked() {
                break;
            }
        }
        f.niri_state().refresh_and_flush_clients();
        f.double_roundtrip(client);
        let niri = f.niri();
        assert_eq!(
            niri.keyboard_focus.surface(),
            niri.lock_surface_focus().as_ref()
        );
        Self {
            client,
            surface,
            lock,
        }
    }

    pub(in crate::tests) fn open(self, f: &mut Fixture) {
        self.lock.unlock_and_destroy();
        f.double_roundtrip(self.client);
        f.niri_state().refresh_and_flush_clients();
        assert!(f.niri().is_open());
    }
}

/// An input method shows a window of its own where somebody writes, and niri lets it over the lock.
/// Any program can say that it is one, cover the field for the password and get the clicks there.
#[test]
fn egl_no_input_method_covers_the_lock() {
    for (config, is_seen) in [(CONFIG, false), (&stock(), true)] {
        for is_before in [false, true] {
            let mut f = Fixture::with_config(Config::parse_mem(config).unwrap());
            f.niri_state().backend.headless().add_renderer().unwrap();
            f.add_output(1, (1920, 1080));
            let her = Her::new(&mut f);
            let method = her.method(&mut f);
            let cover = |f: &mut Fixture, method: &ZwpInputMethodV2| {
                let state = &mut f.client(her.client).state;
                let (qh, surface) = (state.qh.clone(), state.create_surface());
                method.get_input_popup_surface(&surface, &qh, Quiet);
                paint(f, her.client, &surface, (600, 400), RED);
            };
            if is_before {
                cover(&mut f, &method);
            }
            Door::shut(&mut f);
            if !is_before {
                cover(&mut f, &method);
            }
            wait(&mut f, 50);

            let seen = frame(&mut f);
            let is_lock = |x, y| seen.at(x, y) == [0, 0, 255];
            let all = (0..1080).flat_map(|y| (0..1920).map(move |x| (x, y)));
            let is_covered = !all.clone().all(|(x, y)| is_lock(x, y));
            assert_eq!(is_covered, is_seen, "before: {is_before}");
            let lock = f.niri().lock_surface_focus();
            let goes_there = |(x, y): (usize, usize)| {
                let under = f.niri().contents_under((x as f64, y as f64).into());
                under.surface.map(|(surface, _)| surface) == lock
            };
            let mut some = all.step_by(997);
            assert_eq!(!some.all(goes_there), is_seen, "before: {is_before}");
        }
    }
}

/// niri hands a shortcut that does nothing behind the lock on to the lock, where it would be a
/// letter of the password.
#[test]
fn a_shortcut_is_no_letter_of_the_password() {
    let mut f = set_up();
    let door = Door::shut(&mut f);
    heard(&mut f, door.client, &door.surface);
    // The first two are shortcuts, the last one is none.
    for key in [W, ONE, SPACE] {
        f.press(&[SUPER, key]);
        let both = [(SUPER, KeyState::Pressed), (SUPER, KeyState::Released)];
        assert_eq!(heard(&mut f, door.client, &door.surface), both, "{key}");
    }
    f.press(&[SHIFT, A]);
    let all = [
        (SHIFT, KeyState::Pressed),
        (A, KeyState::Pressed),
        (A, KeyState::Released),
        (SHIFT, KeyState::Released),
    ];
    assert_eq!(heard(&mut f, door.client, &door.surface), all);
}

/// The engine repeats a key that is held. What deletes in one window must not go on in the next.
#[test]
fn a_held_key_stays_in_its_window() {
    let config = CONFIG.replace("repeat-rate 0;", "repeat-delay 100; repeat-rate 50;");
    let mut f = Fixture::with_config(Config::parse_mem(&config).unwrap());
    f.add_output(1, (1920, 1080));
    let wins = ["a", "b"].map(|title| open(&mut f, title));
    settle(&mut f, &wins.each_ref());
    let repeats = |f: &mut Fixture, win: &Win| {
        wait(f, 400);
        let heard = heard(f, win.client, &win.surface).into_iter();
        heard
            .filter(|(_, state)| *state == KeyState::Repeated)
            .count()
    };
    assert_eq!(keys(&mut f), "a");
    f.key(DELETE, true);
    assert!(repeats(&mut f, &wins[0]) > 0);
    // Not by a key, as the next key would end it anyway.
    word(&mut f, What::Home2);
    assert_eq!(keys(&mut f), "b");
    assert_eq!(repeats(&mut f, &wins[1]), 0);
    f.key(DELETE, false);
    f.key(DELETE, true);
    assert!(repeats(&mut f, &wins[1]) > 0);
}

/// The Line has the keys until it gives them back: what comes later and wants them all has to wait,
/// or it would hear what the person is writing.
#[test]
fn nobody_takes_the_keys_from_the_line() {
    let mut f = set_up();
    let layer = |f: &mut Fixture, name| {
        let client = f.add_client();
        let layer = f.client(client).create_layer(None, Layer::Overlay, name);
        let surface = layer.surface.clone();
        layer.set_configure_props(LayerConfigureProps {
            size: Some((600, 40)),
            kb_interactivity: Some(KeyboardInteractivity::Exclusive),
            ..Default::default()
        });
        layer.commit();
        f.roundtrip(client);
        let layer = f.client(client).layer(&surface);
        layer.attach_new_buffer();
        layer.set_size(600, 40);
        layer.ack_last_and_commit();
        f.double_roundtrip(client);
        f.niri_state().refresh_and_flush_clients();
        heard(f, client, &surface);
        (client, surface)
    };
    let line = layer(&mut f, "astrid-line");
    let other = layer(&mut f, "other");
    let one = [(A, KeyState::Pressed), (A, KeyState::Released)];
    f.press(&[A]);
    assert_eq!(heard(&mut f, line.0, &line.1), one);
    assert_eq!(heard(&mut f, other.0, &other.1), []);

    let layer = f.client(line.0).layer(&line.1);
    layer.set_configure_props(LayerConfigureProps {
        kb_interactivity: Some(KeyboardInteractivity::None),
        ..Default::default()
    });
    layer.commit();
    f.double_roundtrip(line.0);
    f.niri_state().refresh_and_flush_clients();
    f.press(&[A]);
    assert_eq!(heard(&mut f, line.0, &line.1), []);
    assert_eq!(heard(&mut f, other.0, &other.1), one);
}

/// Every program can say every action of niri over the socket, Astrid's too. Without the touchpad
/// the person could no longer take a window back by a touch, and behind another console neither.
#[test]
fn no_word_takes_the_hands_away() {
    let say = |f: &mut Fixture, socket: &mut UnixStream, action: &str| {
        writeln!(socket, r#"{{"Action":{action}}}"#).unwrap();
        let mut reply = vec![];
        for _ in 0..200 {
            wait(f, 5);
            let _ = socket.read_to_end(&mut reply);
            if reply.ends_with(b"\n") {
                break;
            }
        }
        String::from_utf8(reply).unwrap()
    };
    const DONE: &str = "{\"Ok\":\"Handled\"}\n";
    let words = [r#"{"ToggleTouchpad":{}}"#, r#"{"ChangeVt":{"vt":2}}"#];

    let config = CONFIG.replace("binds {", "binds { Mod+T { toggle-touchpad; }");
    let mut f = Fixture::with_config(Config::parse_mem(&config).unwrap());
    f.add_output(1, (1920, 1080));
    let (mut f, [a, ..], ..) = scene_with(f);
    let mut words_in = socket(&mut f, "field-words");
    assert!(hold(&mut f, &a));
    for word in words {
        let reply = say(&mut f, &mut words_in, word);
        assert!(reply.starts_with("{\"Err\":"), "{word} {reply}");
    }
    assert!(!f.niri().touchpad_disabled_by_toggle);
    assert!(held(&mut f).is_some());
    // The others are for everybody, and a key of the person does this one as well.
    let reply = say(&mut f, &mut words_in, r#"{"Field":{"what":"further"}}"#);
    assert_eq!((reply.as_str(), f.niri_state().field().distance), (DONE, 1));
    f.press(&[SUPER, T]);
    assert!(f.niri().touchpad_disabled_by_toggle);

    // Without the field everybody may say it, as in niri.
    let mut f = Fixture::with_config(Config::parse_mem(&stock()).unwrap());
    let mut words_in = socket(&mut f, "field-words-stock");
    for word in words {
        assert_eq!(say(&mut f, &mut words_in, word), DONE);
    }
    assert!(f.niri().touchpad_disabled_by_toggle);
}
