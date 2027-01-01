//! Somebody works here from another device of the person, through the door. They reach what they
//! were let in for and nothing else, and the person has to win every time.

use std::io::{ErrorKind, Read as _, Write as _};
use std::os::unix::net::{UnixListener, UnixStream};
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;

use niri_ipc::field::GuestState;
use serde_json::{json, Value};
use smithay::reexports::wayland_protocols::ext::idle_notify::v1::client::ext_idle_notification_v1::{
    self, ExtIdleNotificationV1,
};
use smithay::reexports::wayland_protocols::ext::idle_notify::v1::client::ext_idle_notifier_v1::ExtIdleNotifierV1;
use smithay::reexports::wayland_protocols_wlr::layer_shell::v1::client::zwlr_layer_shell_v1::Layer;
use smithay::reexports::wayland_protocols_wlr::layer_shell::v1::client::zwlr_layer_surface_v1::KeyboardInteractivity;
use wayland_client::protocol::wl_data_device_manager::WlDataDeviceManager;
use wayland_client::protocol::wl_seat::WlSeat;
use wayland_client::{Connection, Dispatch, QueueHandle};

use super::hand::{bind, held, hold, id, is_stopped, scene, scene_with, scratch};
use super::program::{Ears, Heard};
use super::promises::{dialog, listen, listener};
use super::stop::Out;
use super::*;
use crate::tests::client::{LayerConfigureProps, State};
use crate::utils::get_monotonic_time;

/// The other end of the engine's line to the door.
pub(super) struct Line {
    path: PathBuf,
    listener: UnixListener,
    stream: UnixStream,
    text: Vec<u8>,
    /// The time in the line of the present guest.
    t: u64,
}

impl Drop for Line {
    fn drop(&mut self) {
        let _ = std::fs::remove_file(&self.path);
    }
}

pub(super) fn now() -> u64 {
    get_monotonic_time().as_millis() as u64
}

impl Line {
    /// The engine calls, and says first which letters it has.
    pub(super) fn new(f: &mut Fixture) -> (Self, String) {
        let path = scratch("hand");
        let _ = std::fs::remove_file(&path);
        let listener = UnixListener::bind(&path).unwrap();
        listener.set_nonblocking(true).unwrap();
        f.niri_state().call_door_at(path.clone());
        let stream = listener.accept().unwrap().0;
        stream.set_nonblocking(true).unwrap();
        let mut line = Self {
            path,
            listener,
            stream,
            text: vec![],
            t: 0,
        };
        let said = line.said(f);
        let [letters] = &said[..] else {
            panic!("{said:?}");
        };
        let letters = letters["letters"].as_str().unwrap().to_owned();
        (line, letters)
    }

    /// Everything that the engine has said since the last time.
    pub(super) fn said(&mut self, f: &mut Fixture) -> Vec<Value> {
        f.state.server.dispatch();
        match self.stream.read_to_end(&mut self.text) {
            Err(err) if err.kind() == ErrorKind::WouldBlock => (),
            res => panic!("{res:?}"),
        }
        let text = std::mem::take(&mut self.text);
        let lines = std::str::from_utf8(&text).unwrap().lines();
        lines.map(|x| serde_json::from_str(x).unwrap()).collect()
    }

    /// The same in short. All of it is about the present guest.
    pub(super) fn state(&mut self, f: &mut Fixture) -> String {
        let said = self.said(f);
        let words = said.iter().map(|line| {
            assert_eq!(line["t"], self.t, "{line}");
            if let Some(why) = line["refused"].as_str() {
                return format!("refused {why}");
            }
            let words = ["state", "why"].map(|x| line[x].as_str());
            words.into_iter().flatten().collect::<Vec<_>>().join(" ")
        });
        words.collect::<Vec<_>>().join(", ")
    }

    pub(super) fn say_at(&mut self, f: &mut Fixture, mut line: Value, t: u64) {
        line["t"] = t.into();
        self.stream
            .write_all(format!("{line}\n").as_bytes())
            .unwrap();
        f.state.server.dispatch();
        if line.get("guest").is_some() {
            self.t = t;
        }
    }

    pub(super) fn say(&mut self, f: &mut Fixture, line: Value) {
        self.say_at(f, line, now());
    }

    /// Somebody comes in for this window, or for everything.
    pub(super) fn comes(&mut self, f: &mut Fixture, win: Option<&Win>) -> String {
        let window = win.map_or(json!("all"), |win| id(f, win).into());
        let who = json!({ "device": "p1", "name": "Phone", "window": window });
        self.say(f, json!({ "guest": who }));
        self.state(f)
    }

    pub(super) fn key(&mut self, f: &mut Fixture, key: u32, is_down: bool) {
        self.say(f, json!({ "key": [key, is_down] }));
    }

    pub(super) fn tap(&mut self, f: &mut Fixture, keys: &[u32]) {
        keys.iter().for_each(|key| self.key(f, *key, true));
        keys.iter().rev().for_each(|key| self.key(f, *key, false));
    }

    pub(super) fn write(&mut self, f: &mut Fixture, text: &str) {
        self.say(f, json!({ "text": text }));
    }

    pub(super) fn click(&mut self, f: &mut Fixture, at: (f64, f64)) {
        self.say(f, json!({ "at": at }));
        self.say(f, json!({ "button": [1, true] }));
        self.say(f, json!({ "button": [1, false] }));
    }

    /// As if the person had done nothing for two seconds.
    pub(super) fn pause(&mut self, f: &mut Fixture) -> String {
        f.niri_state().pause();
        self.say(f, json!({ "held": true }));
        self.state(f)
    }
}

/// What a program hears of keys, buttons and the wheel.
pub(super) fn deeds(f: &mut Fixture, win: &Win, ears: &Ears) -> Vec<Heard> {
    f.double_roundtrip(win.client);
    let heard = ears.heard().into_iter();
    let is_deed = |x: &Heard| matches!(x, Heard::Key(..) | Heard::Button(..) | Heard::Wheel);
    heard.filter(is_deed).collect()
}

fn tap(key: u32) -> [Heard; 2] {
    [Heard::Key(key, true), Heard::Key(key, false)]
}

pub(super) const CLICK: [Heard; 2] = [
    Heard::Button(BUTTON_LEFT, true),
    Heard::Button(BUTTON_LEFT, false),
];

/// Something of the shell at the lower edge of the screen, or over all of it.
fn layer(f: &mut Fixture, size: (u16, u16), keys: KeyboardInteractivity) -> (Win, Ears) {
    let client = f.add_client();
    let ears = Ears::new(f, client);
    let layer = f.client(client).create_layer(None, Layer::Top, "");
    let surface = layer.surface.clone();
    layer.set_configure_props(LayerConfigureProps {
        size: Some((size.0.into(), size.1.into())),
        kb_interactivity: Some(keys),
        ..Default::default()
    });
    layer.commit();
    f.roundtrip(client);
    let layer = f.client(client).layer(&surface);
    layer.attach_new_buffer();
    layer.set_size(size.0, size.1);
    layer.ack_last_and_commit();
    f.double_roundtrip(client);
    ears.heard();
    let title = "layer";
    let win = Win {
        client,
        surface,
        title,
    };
    (win, ears)
}

/// Any program can say the word. It calls the door once, and nothing else of it counts.
#[test]
fn only_the_door_makes_a_guest() {
    let (mut f, [a, ..], ears, her) = scene();
    let text = r#"{"Field":{"what":"guest","id":1,"guest":{"device":"p1","name":"x","window":1}}}"#;
    let action: niri_ipc::Action = serde_json::from_str(text).unwrap();
    let ask = |f: &mut Fixture| {
        let action = niri_config::Action::from(action.clone());
        f.niri_state().do_action(action, false, InputTime::now());
        f.niri_state().refresh_and_flush_clients();
    };
    ask(&mut f);
    assert_eq!(f.niri_state().field().guest, None);

    let (mut line, letters) = Line::new(&mut f);
    assert!(letters.contains('a') && letters.contains('?'));
    // It is connected, so it does not call again.
    ask(&mut f);
    let none = line.listener.accept().unwrap_err();
    assert_eq!(none.kind(), ErrorKind::WouldBlock);

    // Without a guest nothing of the door counts either.
    for word in [
        json!({ "key": [A, true] }),
        json!({ "text": "a" }),
        json!({ "at": [0.5, 0.5] }),
        json!({ "button": [1, true] }),
        json!({ "wheel": [0, 0.1] }),
        json!({ "held": true }),
        json!({ "guest": null }),
    ] {
        line.say(&mut f, word);
    }
    her.key(&mut f, A, true);
    assert_eq!(line.said(&mut f), Vec::<Value>::new());
    assert_eq!(deeds(&mut f, &a, &ears), []);
    assert_eq!(f.niri_state().field().guest, None);

    assert_eq!(line.comes(&mut f, Some(&a)), "works");
    line.tap(&mut f, &[A]);
    assert_eq!(deeds(&mut f, &a, &ears), tap(A));
    let guest = f.niri_state().field().guest.unwrap();
    assert_eq!(guest.window, Some(id(&mut f, &a)));
    assert_eq!((&*guest.name, guest.state), ("Phone", GuestState::Works));
}

/// A door that says something else than the contract is none.
#[test]
fn a_wrong_word_ends_the_line() {
    let long = "x".repeat(9000);
    let words = [
        String::from("{}"),
        String::from("nothing"),
        String::from("[1]"),
        format!(r#"{{"t":{}}}"#, now()),
        String::from(r#"{"key":[30,true]}"#),
        String::from(r#"{"key":[30,true],"t":-1}"#),
        String::from(r#"{"key":[30,true],"text":"a","t":1}"#),
        String::from(r#"{"key":[30],"t":1}"#),
        String::from(r#"{"at":[0.5,1.01],"t":1}"#),
        String::from(r#"{"button":[0,true],"t":1}"#),
        String::from(r#"{"button":[4,true],"t":1}"#),
        String::from(r#"{"wheel":[0,1.1],"t":1}"#),
        String::from(r#"{"text":"","t":1}"#),
        format!(r#"{{"text":"{}","t":1}}"#, "a".repeat(501)),
        String::from(r#"{"held":false,"t":1}"#),
        String::from(r#"{"spawn":["true"],"t":1}"#),
        String::from(r#"{"guest":{"device":"p1","name":"x"},"t":1}"#),
        String::from(r#"{"guest":{"device":"p1","name":"x","window":"some"},"t":1}"#),
        String::from(r#"{"guest":{"device":"p1","name":"x","window":-1},"t":1}"#),
        String::from(r#"{"guest":{"device":"p1","name":"x","window":1,"more":1},"t":1}"#),
        long,
        format!(r#"{{"held":true,{}"t":1}}"#, " ".repeat(8200)),
    ];
    let (mut f, [a, ..], ears, _) = scene();
    for word in words {
        let (mut line, _) = Line::new(&mut f);
        f.niri_state().pause();
        assert_eq!(line.comes(&mut f, Some(&a)), "works");
        line.key(&mut f, A, true);
        line.stream
            .write_all(format!("{word}\n").as_bytes())
            .unwrap();
        f.state.server.dispatch();
        // They are out, and nothing stays down.
        assert_eq!(f.niri_state().field().guest, None, "{word:.60}");
        assert_eq!(deeds(&mut f, &a, &ears), tap(A), "{word:.60}");
        let end = line.stream.read_to_end(&mut vec![]);
        assert!(end.is_ok(), "{word:.60}: {end:?}");
    }

    // Keys that nobody may press are only left out: power, sound, sleep, the text consoles.
    let (mut line, _) = Line::new(&mut f);
    assert_eq!(line.comes(&mut f, Some(&a)), "works");
    for key in [
        0, 58, 69, 70, 99, 113, 114, 115, 116, 126, 142, 183, 240, 999,
    ] {
        line.key(&mut f, key, true);
        line.key(&mut f, key, false);
    }
    assert_eq!(deeds(&mut f, &a, &ears), []);
    // Eight at once are enough for ten fingers.
    for key in 16..26 {
        line.key(&mut f, key, true);
    }
    assert_eq!(deeds(&mut f, &a, &ears).len(), 8);
}

/// What is under two fingers stays there: a tenth of the picture is a tenth of what it shows, in
/// what each program makes of it.
#[test]
fn a_page_goes_as_far_as_the_fingers() {
    let (mut f, [a, ..], ears, _) = scene();
    let (mut line, _) = Line::new(&mut f);
    f.niri_state().look_at_all();
    for (app_id, times, stops) in [("firefox", 4., 2), ("foot", 3., 0), ("org.gnome.x", 2.5, 0)] {
        window(&mut f, &a).xdg_toplevel.set_app_id(app_id.into());
        settle(&mut f, &[&a]);
        for (win, height) in [(Some(&a), f64::from(MIDDLE.1)), (None, 1080.)] {
            assert_eq!(line.comes(&mut f, win), "works");
            line.say(&mut f, json!({ "at": [0.5, 0.5] }));
            ears.turned();
            line.say(&mut f, json!({ "wheel": [0, -0.1] }));
            f.double_roundtrip(a.client);
            let turned = ears.turned();
            let ways: Vec<_> = turned.iter().flatten().collect();
            assert_eq!(turned.len() - ways.len(), stops, "{app_id}");
            let [way] = ways[..] else {
                panic!("{app_id}: {turned:?}");
            };
            assert!((way * times + height / 10.).abs() < 0.1, "{app_id}: {way}");
        }
    }
}

#[test]
fn one_window_and_nothing_else() {
    let (mut f, [a, b, _], ears, _) = scene();
    let (other, others) = listener(&mut f, "other");
    settle(&mut f, &[&a, &b, &other]);
    let (mut line, _) = Line::new(&mut f);
    let act = |f: &mut Fixture, line: &mut Line| {
        line.say(f, json!({ "at": [0.5, 0.5] }));
        line.tap(f, &[A]);
        line.write(f, "b");
        line.say(f, json!({ "wheel": [0, 0.1] }));
    };

    // Everything arrives there, wherever in it they point.
    assert_eq!(line.comes(&mut f, Some(&a)), "works");
    settle(&mut f, &[&a]);
    act(&mut f, &mut line);
    line.click(&mut f, (0.5, 0.5));
    line.click(&mut f, (0., 0.));
    line.click(&mut f, (1., 1.));
    let mut all = vec![];
    all.extend(tap(A));
    all.extend(tap(48));
    all.push(Heard::Wheel);
    (0..3).for_each(|_| all.extend(CLICK));
    assert_eq!(deeds(&mut f, &a, &ears), all);
    assert_eq!(line.state(&mut f), "");
    let places = |ears: &Ears| {
        let heard = ears.heard().into_iter();
        let places = heard.filter_map(|heard| match heard {
            Heard::MouseOn(_, x, y) | Heard::Mouse(x, y) => Some((x, y)),
            _ => None,
        });
        places.collect::<Vec<_>>()
    };
    line.say(&mut f, json!({ "at": [0.25, 0.75] }));
    f.double_roundtrip(a.client);
    let (w, h) = (f64::from(MIDDLE.0), f64::from(MIDDLE.1));
    let [(x, y)] = places(&ears)[..] else {
        panic!("not one place");
    };
    assert!(
        (x - w / 4.).abs() < 0.01 && (y - h * 0.75).abs() < 0.01,
        "{x} {y}"
    );

    // A dialog of it is a window of its own, and not in the picture.
    let question = dialog(&mut f, &a, "question");
    settle(&mut f, &[&a, &question]);
    assert_eq!(keys(&mut f), "question");
    assert_eq!(line.state(&mut f), "waits other");
    act(&mut f, &mut line);
    assert_eq!(deeds(&mut f, &a, &ears), []);
    // A click means what they see: the window itself.
    line.click(&mut f, (0.5, 0.5));
    assert_eq!(deeds(&mut f, &a, &ears), CLICK);
    assert_eq!(keys(&mut f), "a");
    super::promises::close(&mut f, &question);
    settle(&mut f, &[&a]);
    assert_eq!(line.state(&mut f), "works");

    // The Line of the shell has the keys.
    let (shell, shells) = layer(&mut f, (600, 900), KeyboardInteractivity::Exclusive);
    assert_eq!(line.state(&mut f), "waits question");
    act(&mut f, &mut line);
    line.click(&mut f, (0.5, 0.5));
    assert_eq!(deeds(&mut f, &a, &ears), []);
    assert_eq!(deeds(&mut f, &shell, &shells), []);
    let guest = f.niri_state().field().guest.unwrap();
    assert_eq!(guest.state, GuestState::Waits);
    assert_eq!(guest.window, Some(id(&mut f, &a)));
    f.client(shell.client).layer(&shell.surface).attach_null();
    f.client(shell.client).layer(&shell.surface).commit();
    f.double_roundtrip(shell.client);
    assert_eq!(line.state(&mut f), "works");

    // Another window has the keys and hears nothing.
    let (x, y) = centre(&mut f, &other);
    f.point_at(x, y);
    f.button(BUTTON_LEFT, true);
    f.button(BUTTON_LEFT, false);
    settle(&mut f, &[&a, &b, &other]);
    assert_eq!(keys(&mut f), "other");
    deeds(&mut f, &other, &others);
    deeds(&mut f, &a, &ears);
    assert_eq!(line.pause(&mut f), "waits busy, waits other");
    act(&mut f, &mut line);
    assert_eq!(deeds(&mut f, &other, &others), []);
    assert_eq!(deeds(&mut f, &a, &ears), []);

    // One that is gone ends it, and there never was one with this number.
    super::promises::close(&mut f, &a);
    let _ = line.pause(&mut f);
    assert_eq!(f.niri_state().field().guest, None);
    line.say(
        &mut f,
        json!({ "guest": { "device": "p1", "name": "x", "window": 999 } }),
    );
    assert_eq!(line.state(&mut f), "no");
}

/// A key goes nowhere, but a click means the window that they see.
#[test]
fn another_window_in_front() {
    let (mut f, [a, b, c], ears, _) = scene();
    let (mut line, _) = Line::new(&mut f);
    // Theirs comes into the middle, as with Astrid.
    assert_eq!(line.comes(&mut f, Some(&b)), "works");
    settle(&mut f, &[&a, &b, &c]);
    assert_eq!((middle(&mut f), &*keys(&mut f)), (vec!["b".into()], "b"));
    assert_eq!(line.comes(&mut f, Some(&a)), "works");
    settle(&mut f, &[&a, &b, &c]);
    assert_eq!(keys(&mut f), "a");
    ears.heard();

    // The person goes to another one.
    f.press(&[SUPER, TAB]);
    settle(&mut f, &[&a, &b, &c]);
    assert_eq!(line.state(&mut f), "waits busy");
    let there = keys(&mut f);
    assert_ne!(there, "a");
    ears.heard();
    assert_eq!(line.pause(&mut f), "waits other");
    line.tap(&mut f, &[A]);
    line.write(&mut f, "abc");
    line.say(&mut f, json!({ "wheel": [0, 0.1] }));
    wait(&mut f, 300);
    settle(&mut f, &[&a, &b, &c]);
    assert_eq!(line.state(&mut f), "");
    assert_eq!(keys(&mut f), there);
    assert_eq!(deeds(&mut f, &a, &ears), []);

    line.click(&mut f, (0.5, 0.5));
    assert_eq!(line.state(&mut f), "works");
    settle(&mut f, &[&a, &b, &c]);
    assert_eq!((middle(&mut f), &*keys(&mut f)), (vec!["a".into()], "a"));
    assert_eq!(deeds(&mut f, &a, &ears), CLICK);

    // From afar it is the same.
    word(&mut f, What::Further);
    f.niri_complete_animations();
    assert_eq!(line.state(&mut f), "waits other");
    line.click(&mut f, (0.5, 0.5));
    assert_eq!(line.state(&mut f), "works");
    assert_eq!(deeds(&mut f, &a, &ears), CLICK);
}

#[test]
fn the_person_comes_first() {
    let (mut f, [a, ..], ears, _) = scene();
    let (mut line, _) = Line::new(&mut f);
    // Not in the middle of what the person does.
    f.press(&[A]);
    deeds(&mut f, &a, &ears);
    assert_eq!(line.comes(&mut f, Some(&a)), "waits busy");
    line.tap(&mut f, &[A]);
    wait(&mut f, 1700);
    assert_eq!(line.state(&mut f), "");
    wait(&mut f, 500);
    assert_eq!(line.state(&mut f), "works");
    assert_eq!(deeds(&mut f, &a, &ears), []);

    let nothing: [Heard; 0] = [];
    let hands: [(fn(&mut Fixture), &[Heard]); 5] = [
        // The key that stops them is for nobody. The next one is one of the person.
        (|f| f.key(N, true), &nothing),
        (|f| f.point_at(960., 540.), &nothing),
        (|f| f.button(BUTTON_LEFT, true), &CLICK[..1]),
        (|f| f.scroll(AxisSource::Wheel, 0., 15.), &[Heard::Wheel]),
        (|f| f.key(SUPER, true), &[Heard::Key(SUPER, true)]),
    ];
    for (n, (hand, theirs)) in hands.into_iter().enumerate() {
        line.say(&mut f, json!({ "at": [0.5, 0.5] }));
        line.key(&mut f, SHIFT, true);
        line.key(&mut f, Z, true);
        line.say(&mut f, json!({ "button": [3, true] }));
        let down = [
            Heard::Key(SHIFT, true),
            Heard::Key(Z, true),
            Heard::Button(BUTTON_RIGHT, true),
        ];
        assert_eq!(deeds(&mut f, &a, &ears), down, "{n}");
        // What has not been typed yet never comes.
        line.write(&mut f, &"x".repeat(300));
        let some = deeds(&mut f, &a, &ears).len();
        assert!(some > 0 && some < 200, "{n}: {some}");
        hand(&mut f);
        let mut up = vec![
            Heard::Key(SHIFT, false),
            Heard::Key(Z, false),
            Heard::Button(BUTTON_RIGHT, false),
        ];
        up.extend(theirs.iter().cloned());
        // In the same event, before anything else runs.
        assert_eq!(deeds(&mut f, &a, &ears), up, "{n}");
        assert_eq!(line.state(&mut f), "waits busy", "{n}");
        line.tap(&mut f, &[A]);
        line.click(&mut f, (0.5, 0.5));
        line.write(&mut f, "abc");
        wait(&mut f, 100);
        assert_eq!(deeds(&mut f, &a, &ears), [], "{n}");
        f.key(N, false);
        f.button(BUTTON_LEFT, false);
        f.key(SUPER, false);
        deeds(&mut f, &a, &ears);
        assert_eq!(line.pause(&mut f), "works", "{n}");
        wait(&mut f, 50);
        assert_eq!(deeds(&mut f, &a, &ears), [], "{n}");
    }

    // Speaking to Astrid counts too, although it does not stop her: up to its very end.
    f.key(SUPER, true);
    f.key(SPACE, true);
    assert!(f.niri_state().is_talk_held());
    f.key(SUPER, false);
    assert_eq!(line.pause(&mut f), "waits busy");
    f.key(SPACE, false);
    assert!(!f.niri_state().is_talk_held());
    line.key(&mut f, A, true);
    assert_eq!(line.state(&mut f), "");
    wait(&mut f, 1700);
    assert_eq!(line.state(&mut f), "");
    wait(&mut f, 500);
    assert_eq!(line.state(&mut f), "works");
}

/// Whoever goes, goes. After a pause of the engine the word is old, and somebody would work there
/// for ever.
#[test]
fn an_old_word() {
    let (mut f, [a, b, _], ears, _) = scene();
    let (mut line, _) = Line::new(&mut f);
    assert!(hold(&mut f, &a));
    assert_eq!(line.comes(&mut f, Some(&a)), "works");
    assert_eq!(held(&mut f), None);
    for win in [&a, &b] {
        assert!(!hold(&mut f, win));
    }
    line.key(&mut f, A, true);
    assert_eq!(deeds(&mut f, &a, &ears), tap(A)[..1]);
    // Half a second is old, and so is what comes from the future. It does not keep keys down.
    let all = |f: &mut Fixture, line: &mut Line, t: u64| {
        for word in [
            json!({ "key": [Z, true] }),
            json!({ "text": "a" }),
            json!({ "button": [1, true] }),
            json!({ "wheel": [0, 0.1] }),
            json!({ "held": true }),
        ] {
            line.say_at(f, word, t);
        }
    };
    let start = now();
    while now() - start < 900 {
        all(&mut f, &mut line, now() - 501);
        all(&mut f, &mut line, now() + 100);
        wait(&mut f, 50);
    }
    assert_eq!(deeds(&mut f, &a, &ears), []);
    wait(&mut f, 200);
    assert_eq!(deeds(&mut f, &a, &ears), tap(A)[1..]);
    assert_eq!(line.state(&mut f), "");

    line.key(&mut f, A, true);
    line.say_at(&mut f, json!({ "guest": null }), 1);
    assert_eq!(line.said(&mut f), Vec::<Value>::new());
    assert_eq!(f.niri_state().field().guest, None);
    assert_eq!(deeds(&mut f, &a, &ears), tap(A));
    assert!(hold(&mut f, &a));
}

/// What is down goes up: a second without a word, the line that is lost, another guest.
#[test]
fn nothing_stays_down() {
    let (mut f, [a, b, _], ears, _) = scene();
    let (mut line, _) = Line::new(&mut f);
    assert_eq!(line.comes(&mut f, Some(&a)), "works");
    let down = |f: &mut Fixture, line: &mut Line| {
        line.say(f, json!({ "at": [0.5, 0.5] }));
        line.key(f, SHIFT, true);
        line.say(f, json!({ "button": [2, true] }));
        let down = [Heard::Key(SHIFT, true), Heard::Button(BUTTON_MIDDLE, true)];
        assert_eq!(deeds(f, &a, &ears), down);
    };
    let up = [
        Heard::Key(SHIFT, false),
        Heard::Button(BUTTON_MIDDLE, false),
    ];
    down(&mut f, &mut line);
    for _ in 0..4 {
        wait(&mut f, 500);
        line.say(&mut f, json!({ "held": true }));
    }
    assert_eq!(deeds(&mut f, &a, &ears), []);
    wait(&mut f, 1100);
    assert_eq!(deeds(&mut f, &a, &ears), up);
    assert_eq!(ears.mods()[0], 0);

    // The person has Caps Lock on. Their programs know it again as soon as the guest is out.
    down(&mut f, &mut line);
    assert_eq!(line.comes(&mut f, Some(&b)), "works");
    assert_eq!(deeds(&mut f, &a, &ears), up);
    assert_eq!(line.comes(&mut f, Some(&a)), "works");
    settle(&mut f, &[&a, &b]);
    down(&mut f, &mut line);
    line.stream.shutdown(std::net::Shutdown::Both).unwrap();
    f.state.server.dispatch();
    assert_eq!(deeds(&mut f, &a, &ears), up);
    assert_eq!(f.niri_state().field().guest, None);
    // And the engine may call again.
    let (mut line, _) = Line::new(&mut f);
    assert_eq!(line.comes(&mut f, Some(&a)), "works");
}

/// Says whether a program believes that nobody is there.
struct Idle(Arc<AtomicBool>);

impl Dispatch<ExtIdleNotificationV1, Idle> for State {
    fn event(
        _: &mut Self,
        _: &ExtIdleNotificationV1,
        event: ext_idle_notification_v1::Event,
        idle: &Idle,
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
        let is_idle = matches!(event, ext_idle_notification_v1::Event::Idled);
        idle.0.store(is_idle, Ordering::SeqCst);
    }
}

/// Whoever works from outside is no sign that somebody sits here.
#[test]
fn a_guest_is_no_sign_of_the_person() {
    let (mut f, [a, ..], ears, _) = scene();
    let client = f.add_client();
    let seat: WlSeat = bind(&mut f, client);
    let notifier: ExtIdleNotifierV1 = bind(&mut f, client);
    let qh = f.client(client).qh.clone();
    let is_idle = Arc::new(AtomicBool::new(false));
    notifier.get_idle_notification(400, &seat, &qh, Idle(is_idle.clone()));
    f.double_roundtrip(client);
    f.point_at(5., 5.);
    f.niri_state().pause();
    let (mut line, _) = Line::new(&mut f);
    assert_eq!(line.comes(&mut f, Some(&a)), "works");
    let state = f.niri_state();
    state.niri.deactivate_monitors(&mut state.backend);
    for _ in 0..20 {
        line.tap(&mut f, &[A]);
        line.write(&mut f, "a");
        line.click(&mut f, (0.5, 0.5));
        line.say(&mut f, json!({ "wheel": [0, 0.1] }));
        wait(&mut f, 50);
    }
    f.double_roundtrip(client);
    assert!(is_idle.load(Ordering::SeqCst));
    assert!(!f.niri().monitors_active);
    // They are all there nevertheless.
    assert_eq!(deeds(&mut f, &a, &ears).len(), 20 * 7);
    // Astrid does not have to wait for them once they are gone.
    line.say(&mut f, json!({ "guest": null }));
    assert!(hold(&mut f, &a));
    f.point_at(6., 6.);
    f.double_roundtrip(client);
    assert!(!is_idle.load(Ordering::SeqCst));
}

/// Keys that mean something to the system when the person presses them.
#[test]
fn no_key_of_a_guest_is_a_word_to_the_system() {
    const Y: u32 = 21;
    const L: u32 = 38;
    for is_all in [false, true] {
        let bind = "binds { Mod+Y { spawn \"true\"; }; Mod+L { do-screen-transition; };";
        let config = CONFIG.replace("binds {", bind);
        let mut f = Fixture::with_config(Config::parse_mem(&config).unwrap());
        f.add_output(1, (1920, 1080));
        let (mut f, [a, ..], ears, _) = scene_with(f);
        let out = Out::new(&mut f);
        let mut hear = listen(&mut f, if is_all { "guest-all" } else { "guest-one" });
        hear(&mut f, "", 50);
        let (mut line, _) = Line::new(&mut f);
        let win = Some(&a).filter(|_| !is_all);
        if is_all {
            f.niri_state().look_at_all();
        }
        assert_eq!(line.comes(&mut f, win), "works");
        let front = middle(&mut f);

        // Escape is a key of the program, however long.
        line.key(&mut f, ESCAPE, true);
        for _ in 0..5 {
            wait(&mut f, 400);
            line.say(&mut f, json!({ "held": true }));
        }
        line.key(&mut f, ESCAPE, false);
        assert_eq!(deeds(&mut f, &a, &ears), tap(ESCAPE));
        assert_eq!(out.files(), 0);
        assert!(!is_stopped(&mut f));

        for keys in [
            &[SUPER, Y][..],
            &[SUPER, L],
            &[SUPER, ESCAPE],
            &[SUPER, SHIFT, SPACE],
            &[SUPER, W],
            &[SUPER, N],
            &[SUPER, Z],
            &[SUPER, LEFT],
            &[SUPER, ENTER],
        ] {
            line.tap(&mut f, keys);
        }
        if !is_all {
            // Whoever has one window calls no other.
            line.tap(&mut f, &[SUPER, TAB]);
            line.tap(&mut f, &[SUPER, ONE + 1]);
        }
        line.key(&mut f, SUPER, true);
        line.key(&mut f, SPACE, true);
        assert!(!f.niri_state().is_talk_held());
        line.click(&mut f, (0.5, 0.5));
        line.write(&mut f, "y l");
        line.key(&mut f, SPACE, false);
        line.key(&mut f, SUPER, false);
        assert_eq!(hear(&mut f, "HandsFree", 50), 0);
        let mut heard = deeds(&mut f, &a, &ears);
        // Only the click gets there, as one without Super.
        heard.retain(|x| !CLICK.contains(x));
        assert_eq!(heard, [], "{is_all}");
        settle(&mut f, &[&a]);
        assert_eq!(middle(&mut f), front);
        assert_eq!(f.niri().layout.windows().count(), 3);
        assert!(!f.niri().layout.is_overview_open());
        assert_eq!(line.state(&mut f), "");

        // A question of the shell has the keys. Enter would say yes.
        let (shell, shells) = layer(&mut f, (600, 400), KeyboardInteractivity::Exclusive);
        assert_eq!(line.state(&mut f), "waits question");
        line.tap(&mut f, &[ENTER]);
        line.write(&mut f, "\n");
        assert_eq!(deeds(&mut f, &shell, &shells), []);
        assert_eq!(deeds(&mut f, &a, &ears), []);
    }
}

/// What the present layout can type arrives as what it is, whatever the person has locked.
#[test]
fn letters() {
    for layout in ["us", "de"] {
        let layout = format!("keyboard {{ xkb {{ layout {layout:?}; }};");
        let config = CONFIG.replace("keyboard {", &layout);
        let mut f = Fixture::with_config(Config::parse_mem(&config).unwrap());
        f.add_output(1, (1920, 1080));
        let (mut f, [a, ..], ears, _) = scene_with(f);
        let (mut line, letters) = Line::new(&mut f);
        let is_german = layout.contains("de");
        assert_eq!(letters.contains('ß') && letters.contains('€'), is_german);
        assert!(('!'..='~').all(|x| letters.contains(x) || is_german && "^`~".contains(x)));
        for is_locked in [false, true] {
            if is_locked {
                f.press(&[58]);
            }
            f.niri_state().pause();
            f.double_roundtrip(a.client);
            ears.wrote();
            assert_eq!(line.comes(&mut f, Some(&a)), "works");
            line.write(&mut f, &letters);
            line.write(&mut f, "\t\n\u{8}");
            // One that no key has, and one that takes two of them.
            line.write(&mut f, "中é.");
            wait(&mut f, 200);
            f.double_roundtrip(a.client);
            let wrote = ears.wrote();
            assert_eq!(wrote, format!("{letters}\t\r\u{8}."));
            // Afterwards the program knows again what the person has locked.
            line.say(&mut f, json!({ "guest": null }));
            f.double_roundtrip(a.client);
            assert_eq!(ears.mods()[2] & 2 != 0, is_locked);
        }

        // Ctrl goes with a letter, and Shift comes from the letter alone.
        f.press(&[58]);
        f.niri_state().pause();
        assert_eq!(line.comes(&mut f, Some(&a)), "works");
        f.double_roundtrip(a.client);
        ears.wrote();
        line.key(&mut f, CTRL, true);
        line.write(&mut f, "c");
        line.key(&mut f, CTRL, false);
        line.key(&mut f, SHIFT, true);
        line.write(&mut f, "aA");
        line.key(&mut f, A, true);
        line.key(&mut f, A, false);
        line.key(&mut f, SHIFT, false);
        line.tap(&mut f, &[A]);
        f.double_roundtrip(a.client);
        assert_eq!(ears.wrote(), "\u{3}aAAa");
    }
}

#[test]
fn a_new_layout_is_told() {
    let two = r#"keyboard { xkb { layout "us,de"; };"#;
    let config = CONFIG.replace("keyboard {", two);
    let mut f = Fixture::with_config(Config::parse_mem(&config).unwrap());
    f.add_output(1, (1920, 1080));
    let (mut f, [a, ..], ears, _) = scene_with(f);
    let (mut line, letters) = Line::new(&mut f);
    assert!(!letters.contains('ß'));
    let next = niri_config::Action::SwitchLayout(niri_ipc::LayoutSwitchTarget::Next);
    f.niri_state().do_action(next, false, InputTime::now());
    let said = line.said(&mut f);
    assert_eq!(said.len(), 1);
    assert!(said[0]["letters"].as_str().unwrap().contains('ß'));
    f.double_roundtrip(a.client);
    ears.wrote();
    assert_eq!(line.comes(&mut f, Some(&a)), "works");
    line.write(&mut f, "zß");
    line.tap(&mut f, &[Z]);
    f.double_roundtrip(a.client);
    assert_eq!(ears.wrote(), "zßy");
}

/// A long text takes its time. What comes after it waits for its last letter.
#[test]
fn everything_keeps_its_order() {
    let (mut f, [a, ..], ears, _) = scene();
    let (mut line, _) = Line::new(&mut f);
    assert_eq!(line.comes(&mut f, Some(&a)), "works");
    line.write(&mut f, &"a".repeat(200));
    line.key(&mut f, ENTER, true);
    line.key(&mut f, ENTER, false);
    line.click(&mut f, (0.5, 0.5));
    line.write(&mut f, "b");
    assert!(deeds(&mut f, &a, &ears).len() < 400);
    let start = now();
    let mut heard = vec![];
    while heard.len() < 1 && now() - start < 1000 {
        wait(&mut f, 200);
        heard = deeds(&mut f, &a, &ears);
    }
    let mut end = tap(ENTER).to_vec();
    end.extend(CLICK);
    end.extend(tap(48));
    assert!(heard.ends_with(&end), "{heard:?}");

    // What waits is over when the window loses the keys. A click among it would bring it back.
    line.write(&mut f, &"a".repeat(200));
    line.click(&mut f, (0.5, 0.5));
    dialog(&mut f, &a, "question");
    assert_eq!(line.state(&mut f), "waits other");
    wait(&mut f, 300);
    assert_eq!(line.state(&mut f), "");
    assert_eq!(keys(&mut f), "question");
    assert!(!deeds(&mut f, &a, &ears).contains(&CLICK[0]));
}

/// With all of the screen they reach every window that one sees, and nothing that is not a window.
#[test]
fn everything() {
    let rule = r#"window-rule { match title="private"; block-out-from "screencast"; }; binds {"#;
    let config = CONFIG.replace("binds {", rule);
    let mut f = Fixture::with_config(Config::parse_mem(&config).unwrap());
    f.add_output(1, (1920, 1080));
    let (mut f, [a, b, _], ears, _) = scene_with(f);
    let (private, privates) = listener(&mut f, "private");
    settle(&mut f, &[&a, &b, &private]);
    let (mut line, _) = Line::new(&mut f);
    // Nobody looks at the screen, so there is nothing to point at.
    assert_eq!(line.comes(&mut f, None), "no");
    f.niri_state().look_at_all();
    assert_eq!(line.comes(&mut f, None), "works");
    let on = |f: &mut Fixture, win: &Win| {
        let (x, y) = centre(f, win);
        (x / 1920., y / 1080.)
    };

    // Keys go to the window that has them, clicks to the one under them.
    line.tap(&mut f, &[A]);
    line.write(&mut f, "b");
    let at = on(&mut f, &a);
    line.click(&mut f, at);
    let mut all = vec![];
    all.extend(tap(A));
    all.extend(tap(48));
    all.extend(CLICK);
    assert_eq!(deeds(&mut f, &a, &ears), all);
    // One at the side comes into the middle.
    let at = on(&mut f, &b);
    line.click(&mut f, at);
    settle(&mut f, &[&a, &b, &private]);
    assert_eq!(keys(&mut f), "b");
    line.tap(&mut f, &[A]);
    assert_eq!(deeds(&mut f, &a, &ears), []);

    // Super+Tab and Super+1 to 9 walk, also when the figure comes as text. While Super is down each
    // Tab goes one further, and not back to the one before.
    line.key(&mut f, SUPER, true);
    let mut walked = vec![keys(&mut f)];
    for _ in 0..3 {
        line.tap(&mut f, &[TAB]);
        let next = keys(&mut f);
        assert!(!walked.contains(&next), "{walked:?} {next}");
        walked.push(next);
    }
    line.key(&mut f, SUPER, false);
    settle(&mut f, &[&a, &b, &private]);
    assert_eq!(line.state(&mut f).matches("no").count(), 0);
    let number = |f: &mut Fixture, win: &Win| {
        settle(f, &[&a, &b, &private]);
        thing(f, win).number.unwrap()
    };
    for is_text in [false, true] {
        for win in [&a, &b, &a] {
            if keys(&mut f) == win.title {
                continue;
            }
            let number = number(&mut f, win);
            line.key(&mut f, SUPER, true);
            if is_text {
                line.write(&mut f, &number.to_string());
            } else {
                line.tap(&mut f, &[u32::from(number) + 1]);
            }
            line.key(&mut f, SUPER, false);
            assert_eq!(keys(&mut f), win.title, "{is_text} {number}");
        }
    }
    assert_eq!(deeds(&mut f, &a, &ears), []);
    let _ = line.state(&mut f);

    // A private window never gets a key, a click or the wheel, also when it has the keys.
    // Whatever has moved is deaf to clicks for a moment.
    wait(&mut f, 500);
    let at = on(&mut f, &private);
    line.click(&mut f, at);
    line.say(&mut f, json!({ "wheel": [0, 0.1] }));
    assert_eq!(line.state(&mut f), "refused private");
    let number = number(&mut f, &private);
    line.key(&mut f, SUPER, true);
    line.write(&mut f, &number.to_string());
    line.key(&mut f, SUPER, false);
    settle(&mut f, &[&a, &b, &private]);
    assert_eq!(keys(&mut f), "private");
    assert_eq!(line.state(&mut f), "waits private");
    let guest = f.niri_state().field().guest.unwrap();
    assert_eq!((guest.window, guest.state), (None, GuestState::Waits));
    line.tap(&mut f, &[A]);
    line.write(&mut f, "abc");
    let at = on(&mut f, &private);
    line.click(&mut f, at);
    line.say(&mut f, json!({ "wheel": [0, 0.1] }));
    assert_eq!(deeds(&mut f, &private, &privates), []);
    let moves = privates.heard().into_iter();
    assert_eq!(moves.filter(|x| matches!(x, Heard::MouseOn(..))).count(), 0);
    // They can leave it.
    let at = on(&mut f, &a);
    wait(&mut f, 500);
    line.click(&mut f, at);
    settle(&mut f, &[&a, &b, &private]);
    assert_eq!(keys(&mut f), "a");
    assert!(line.state(&mut f).ends_with("works"));
    deeds(&mut f, &a, &ears);

    // Names, rows and the Line are the person's. The pointer does not even go there.
    let (shell, shells) = layer(&mut f, (900, 300), KeyboardInteractivity::None);
    settle(&mut f, &[&a]);
    line.say(&mut f, json!({ "at": [0.5, 0.95] }));
    let pointer = f.niri().seat.get_pointer().unwrap();
    let before = pointer.current_location();
    wait(&mut f, 1000);
    line.click(&mut f, (0.5, 0.5));
    line.say(&mut f, json!({ "wheel": [0, 0.1] }));
    assert_eq!(line.state(&mut f), "refused question");
    assert_eq!(pointer.current_location(), before);
    f.double_roundtrip(shell.client);
    assert_eq!(shells.heard(), []);
    assert_eq!(deeds(&mut f, &a, &ears), []);
    assert_eq!(keys(&mut f), "a");
    f.client(shell.client).layer(&shell.surface).attach_null();
    f.client(shell.client).layer(&shell.surface).commit();
    f.double_roundtrip(shell.client);

    // From afar the keys reach nobody, and a click only calls a window.
    word(&mut f, What::Further);
    f.niri_complete_animations();
    f.niri_state().refresh_and_flush_clients();
    line.tap(&mut f, &[A]);
    let guest = f.niri_state().field().guest.unwrap();
    assert_eq!((guest.window, guest.state), (None, GuestState::Works));
    // It is there from afar, and from near as well.
    line.say(&mut f, json!({ "at": [0.3, 0.45] }));
    line.say(&mut f, json!({ "wheel": [0, 0.1] }));
    line.click(&mut f, (0.3, 0.45));
    assert!(!f.niri().layout.is_overview_open());
    assert_eq!(keys(&mut f), "a");
    assert_eq!(deeds(&mut f, &a, &ears), []);
    line.tap(&mut f, &[A]);
    assert_eq!(deeds(&mut f, &a, &ears), tap(A));
}

/// One private window alone.
#[test]
fn a_private_window() {
    let rule = r#"window-rule { match title="a"; block-out-from "screencast"; }; binds {"#;
    let config = CONFIG.replace("binds {", rule);
    let mut f = Fixture::with_config(Config::parse_mem(&config).unwrap());
    f.add_output(1, (1920, 1080));
    let (mut f, [a, ..], ears, _) = scene_with(f);
    let (mut line, _) = Line::new(&mut f);
    assert_eq!(line.comes(&mut f, Some(&a)), "waits private");
    line.tap(&mut f, &[A]);
    line.write(&mut f, "abc");
    line.click(&mut f, (0.5, 0.5));
    line.say(&mut f, json!({ "wheel": [0, 0.1] }));
    assert_eq!(deeds(&mut f, &a, &ears), []);
    assert_eq!(f.niri_state().field().guest.unwrap().window, None);
}

/// A menu that their click opens is as one that the person opens, and in their picture.
#[test]
fn a_menu() {
    let (mut f, [a, ..], ears, _) = scene();
    let (mut line, _) = Line::new(&mut f);
    assert_eq!(line.comes(&mut f, Some(&a)), "works");
    line.click(&mut f, (0.5, 0.5));
    f.double_roundtrip(a.client);
    let menu = ears.open_menu(&mut f, a.client, &a.surface);
    ears.heard();
    line.click(&mut f, (0.1, 0.1));
    f.double_roundtrip(a.client);
    let heard = ears.heard();
    let is_on = |x: &Heard| matches!(x, Heard::MouseOn(on, ..) if *on == menu.surface);
    assert!(heard.iter().any(is_on), "{heard:?}");
    assert!(heard.ends_with(&CLICK) && !heard.contains(&Heard::MenuGone));
    // Beside it the window hears the click and closes the menu itself, as always.
    line.click(&mut f, (0.9, 0.9));
    f.double_roundtrip(a.client);
    let heard = ears.heard();
    let is_on = |x: &Heard| matches!(x, Heard::MouseOn(on, ..) if *on == a.surface);
    assert!(
        heard.iter().any(is_on) && heard.ends_with(&CLICK),
        "{heard:?}"
    );
    assert_eq!(line.state(&mut f), "");
}

/// Escape is held for a second.
#[test]
fn escape_of_the_person_puts_the_guest_out() {
    let (mut f, [a, ..], ears, _) = scene();
    let out = Out::new(&mut f);
    let (mut line, _) = Line::new(&mut f);
    assert_eq!(line.comes(&mut f, Some(&a)), "works");
    line.key(&mut f, A, true);
    f.key(ESCAPE, true);
    assert_eq!(line.state(&mut f), "waits busy");
    wait(&mut f, 900);
    assert_eq!(line.state(&mut f), "");
    assert_eq!(out.files(), 0);
    wait(&mut f, 150);
    assert_eq!(line.state(&mut f), "no");
    assert_eq!(out.files(), 1);
    f.key(ESCAPE, false);
    assert_eq!(deeds(&mut f, &a, &ears), tap(A));
    // This door is over. Root ends it, and only a new one may bring somebody.
    f.niri_state().pause();
    assert_eq!(line.comes(&mut f, Some(&a)), "no");
    drop(line);
    f.state.server.dispatch();
    let (mut line, _) = Line::new(&mut f);
    assert_eq!(line.comes(&mut f, Some(&a)), "works");
}

/// Without the field nobody works from outside.
#[test]
fn not_without_the_field() {
    let mut f = Fixture::with_config(Config::parse_mem(&stock()).unwrap());
    f.add_output(1, (1920, 1080));
    let a = open(&mut f, "a");
    let (mut line, _) = Line::new(&mut f);
    assert_eq!(line.comes(&mut f, Some(&a)), "no");
}

/// The engine repeats a held key for new programs, as it does for the person, and as long as it is
/// held.
#[test]
fn a_held_key_is_repeated() {
    let again = "keyboard { repeat-rate 50; repeat-delay 200;";
    let config = CONFIG.replace("keyboard { repeat-rate 0;", again);
    let mut f = Fixture::with_config(Config::parse_mem(&config).unwrap());
    f.add_output(1, (1920, 1080));
    let count = [5, 10].map(|version| {
        let client = f.add_client();
        let ears = Ears::of_version(&mut f, client, version);
        let a = open_with(&mut f, client, "a", None, |_| ());
        settle(&mut f, &[&a]);
        let (mut line, _) = Line::new(&mut f);
        assert_eq!(line.comes(&mut f, Some(&a)), "works");
        let again = |f: &mut Fixture, ears: &Ears| {
            f.double_roundtrip(a.client);
            let heard = ears.heard().into_iter();
            heard.filter(|x| *x == Heard::KeyAgain(A)).count()
        };
        line.key(&mut f, A, true);
        wait(&mut f, 150);
        assert_eq!(again(&mut f, &ears), 0);
        wait(&mut f, 550);
        let count = again(&mut f, &ears);
        line.key(&mut f, A, false);
        again(&mut f, &ears);
        wait(&mut f, 300);
        assert_eq!(again(&mut f, &ears), 0);
        super::promises::close(&mut f, &a);
        drop(line);
        f.state.server.dispatch();
        count
    });
    assert!(count[0] == 0 && (15..=30).contains(&count[1]), "{count:?}");
}

/// What they carry is dropped where they let it go, and nowhere when they are stopped.
#[test]
fn what_a_guest_carries() {
    for way in 0..5 {
        let (mut f, [a, b, _], ears, _) = scene();
        let is_dropped = Arc::new(AtomicBool::new(false));
        let devices: WlDataDeviceManager = bind(&mut f, a.client);
        let qh = f.client(a.client).qh.clone();
        let device = devices.get_data_device(&ears.seat(), &qh, is_dropped.clone());
        let (mut line, _) = Line::new(&mut f);
        assert_eq!(line.comes(&mut f, Some(&a)), "works");
        line.say(&mut f, json!({ "at": [0.5, 0.5] }));
        line.say(&mut f, json!({ "button": [1, true] }));
        f.double_roundtrip(a.client);
        device.start_drag(None, &a.surface, None, ears.serial());
        f.double_roundtrip(a.client);
        line.say(&mut f, json!({ "at": [0.6, 0.5] }));
        let pointer = f.niri().seat.get_pointer().unwrap();
        assert!(pointer.is_grabbed());
        match way {
            0 => line.say(&mut f, json!({ "button": [1, false] })),
            1 => f.point_at(5., 5.),
            2 => wait(&mut f, 1100),
            3 => _ = line.comes(&mut f, Some(&b)),
            _ => {
                line.stream.shutdown(std::net::Shutdown::Both).unwrap();
                f.state.server.dispatch();
            }
        }
        f.double_roundtrip(a.client);
        assert!(!pointer.is_grabbed(), "{way}");
        assert_eq!(is_dropped.load(Ordering::SeqCst), way == 0, "{way}");
    }
}

/// The frame around their window stays there while their keys wait, and goes with them.
#[test]
fn egl_the_frame_of_a_guest() {
    let (mut f, [a, b, c], ..) = scene();
    f.niri_state().backend.headless().add_renderer().unwrap();
    let is_framed = |f: &mut Fixture, win: &Win| {
        settle(f, &[&a, &b, &c]);
        let rect = thing(f, win).rect;
        f.niri().queue_redraw_all();
        f.state.server.dispatch();
        let picture = f.niri_state().backend.headless().picture.clone();
        let (x, y) = ((rect.x - 1.) as usize, (rect.y + rect.height / 2.) as usize);
        picture[(y * 1920 + x) * 4..][..3] == [216, 181, 106]
    };
    let (mut line, _) = Line::new(&mut f);
    assert!(!is_framed(&mut f, &b));
    assert_eq!(line.comes(&mut f, Some(&b)), "works");
    assert!(is_framed(&mut f, &b));
    f.press(&[SUPER, TAB]);
    assert_eq!(line.state(&mut f), "waits busy");
    assert_ne!(keys(&mut f), "b");
    assert!(is_framed(&mut f, &b));
    assert_eq!(line.pause(&mut f), "waits other");
    assert!(is_framed(&mut f, &b));
    line.say(&mut f, json!({ "guest": null }));
    assert!(!is_framed(&mut f, &b));

    // With all of the screen it is around the window that has the keys.
    f.niri_state().look_at_all();
    assert_eq!(line.comes(&mut f, None), "works");
    let there = [&a, &b, &c].map(|win| is_framed(&mut f, win) == (keys(&mut f) == win.title));
    assert_eq!(there, [true; 3]);
}
