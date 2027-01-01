//! What the person has left open behind the lock, for one device: only that, only for it, and only
//! as long as everything about it is right. The lock keeps the keys whatever happens.

use std::fs::{self, File};
use std::path::PathBuf;
use std::time::SystemTime;

use niri_ipc::field::GuestState;
use serde_json::{json, Value};
#[cfg(feature = "xdp-gnome-screencast")]
use wayland_client::protocol::wl_callback::{self, WlCallback};
#[cfg(feature = "xdp-gnome-screencast")]
use wayland_client::{Connection, Dispatch, QueueHandle};

use super::guest::{deeds, Line, CLICK};
use super::hand::{hold, id, scene, scratch};
use super::keys::Door;
use super::program::{Ears, Heard};
use super::stop::Out;
use super::*;
use crate::niri::LockState;

/// The file of root.
pub(super) struct Left(PathBuf);

impl Drop for Left {
    fn drop(&mut self) {
        let _ = fs::remove_file(&self.0);
    }
}

fn clock() -> u64 {
    let now = SystemTime::now().duration_since(SystemTime::UNIX_EPOCH);
    now.unwrap().as_secs()
}

/// What root would write now: this window or everything, and whether the device may work there.
pub(super) fn open_for(window: Option<u64>, work: bool) -> Value {
    json!({
        "id": "p1",
        "name": "Phone",
        "window": window.map_or(json!("all"), Value::from),
        "thing": "Blender",
        "work": work,
        "since": clock(),
        "until": clock() + 3600,
    })
}

impl Left {
    pub(super) fn new(f: &mut Fixture) -> Self {
        let file = scratch("left");
        let _ = fs::remove_file(&file);
        f.niri().field.left.file = Some(file.clone());
        Self(file)
    }

    pub(super) fn write(&self, open: &Value) {
        self.write_text(&open.to_string());
    }

    /// As root does: nobody ever reads half of it.
    fn write_text(&self, text: &str) {
        let new = self.0.with_extension("new");
        fs::write(&new, text).unwrap();
        fs::rename(new, &self.0).unwrap();
    }

    pub(super) fn touch(&self) {
        self.touch_at(SystemTime::now());
    }

    fn touch_at(&self, when: SystemTime) {
        File::open(&self.0).unwrap().set_modified(when).unwrap();
    }

    fn remove(&self) {
        fs::remove_file(&self.0).unwrap();
    }
}

/// The lock covers every screen.
pub(super) fn shut(f: &mut Fixture) -> Door {
    let door = Door::shut(f);
    wait(f, 100);
    assert!(matches!(f.niri().lock_state, LockState::Locked(_)));
    f.niri_state().pause();
    door
}

/// Three programs behind the lock. The first one was in front, and is what is left open.
fn behind() -> (Fixture, [Win; 3], Ears, Line, Left, Door) {
    let (mut f, wins, ears, _) = scene();
    let (line, _) = Line::new(&mut f);
    let left = Left::new(&mut f);
    let door = shut(&mut f);
    ears.heard();
    left.write(&open_for(Some(id(&mut f, &wins[0])), true));
    (f, wins, ears, line, left, door)
}

/// The keys that the lock hears.
fn password(f: &mut Fixture, door: &Door) -> Vec<u32> {
    let heard = super::keys::heard(f, door.client, &door.surface).into_iter();
    let is_down = wayland_client::protocol::wl_keyboard::KeyState::Pressed;
    heard.filter(|x| x.1 == is_down).map(|x| x.0).collect()
}

#[test]
fn a_guest_behind_the_lock() {
    let (mut f, [a, b, c], ears, mut line, _left, door) = behind();
    password(&mut f, &door);
    assert_eq!(line.comes(&mut f, Some(&a)), "works");
    line.tap(&mut f, &[A]);
    line.write(&mut f, "Hi");
    line.click(&mut f, (0.5, 0.5));
    line.say(&mut f, json!({ "wheel": [0, 0.1] }));
    f.double_roundtrip(a.client);
    assert_eq!(ears.wrote(), "aHi");
    let heard = ears.heard();
    assert_eq!(heard[0], Heard::KeysOn(a.surface.clone()));
    let is_on = |x: &Heard| matches!(x, Heard::MouseOn(on, ..) if *on == a.surface);
    assert!(heard.iter().any(is_on));
    let mut end = CLICK.to_vec();
    end.push(Heard::Wheel);
    assert!(heard.ends_with(&end), "{heard:?}");
    // The seat has not moved: its keyboard and its pointer are the lock's.
    let niri = f.niri();
    let lock = niri.lock_surface_focus();
    assert_eq!(niri.keyboard_focus.surface(), lock.as_ref());
    let focus = niri.seat.get_keyboard().unwrap().current_focus();
    assert_eq!(focus, lock);
    assert!(password(&mut f, &door).is_empty());
    assert!(!hold(&mut f, &a));

    // The whole password reaches the lock, its first letter too, and only the lock.
    line.key(&mut f, SHIFT, true);
    line.key(&mut f, Z, true);
    deeds(&mut f, &a, &ears);
    let word = [W, O, R, 32];
    for key in word {
        f.press(&[key]);
        line.tap(&mut f, &[A]);
        line.write(&mut f, "abc");
        line.click(&mut f, (0.5, 0.5));
    }
    assert_eq!(password(&mut f, &door), word);
    let up = [Heard::Key(SHIFT, false), Heard::Key(Z, false)];
    assert_eq!(deeds(&mut f, &a, &ears), up);
    assert_eq!(line.state(&mut f), "waits busy");
    assert_eq!(line.pause(&mut f), "works");
    line.tap(&mut f, &[A]);
    assert_eq!(deeds(&mut f, &a, &ears).len(), 2);
    assert!(password(&mut f, &door).is_empty());

    // Unlocking ends it in the same event, although the file is still good.
    line.key(&mut f, A, true);
    assert_eq!(deeds(&mut f, &a, &ears).len(), 1);
    door.open(&mut f);
    assert_eq!(line.state(&mut f), "no");
    assert_eq!(f.niri_state().field().guest, None);
    f.double_roundtrip(a.client);
    let heard = ears.heard();
    let end = [
        Heard::Key(A, false),
        Heard::KeysOff(a.surface.clone()),
        Heard::KeysOn(a.surface.clone()),
    ];
    let keys = heard
        .iter()
        .filter(|x| !matches!(x, Heard::MouseOff(_) | Heard::MouseOn(..)));
    assert_eq!(keys.cloned().collect::<Vec<_>>(), end);
    settle(&mut f, &[&a, &b, &c]);
    assert_eq!(line.comes(&mut f, Some(&a)), "works");
}

/// Whoever was here before the lock is out with it, also when that window is left open.
#[test]
fn the_lock_ends_a_guest() {
    let (mut f, [a, ..], ears, _) = scene();
    let (mut line, _) = Line::new(&mut f);
    let left = Left::new(&mut f);
    left.write(&open_for(Some(id(&mut f, &a)), true));
    assert_eq!(line.comes(&mut f, Some(&a)), "works");
    line.key(&mut f, A, true);
    let _lock = super::hand::ask_for_lock(&mut f);
    // In the same event, before anything else runs.
    assert_eq!(f.niri_state().field().guest, None);
    assert_eq!(line.state(&mut f), "no");
    let heard = deeds(&mut f, &a, &ears);
    assert_eq!(heard, [Heard::Key(A, true), Heard::Key(A, false)]);
    // Not before the lock is on every screen, either.
    assert_eq!(line.comes(&mut f, Some(&a)), "no");
}

/// Each thing that has to be right is wrong once.
#[test]
fn nothing_is_open_when_anything_is_wrong() {
    let (mut f, [a, b, _], ears, mut line, left, door) = behind();
    let ids = [&a, &b].map(|win| id(&mut f, win));
    let good = open_for(Some(ids[0]), true);
    let try_with = |f: &mut Fixture, line: &mut Line, is_good: bool, what: &str| {
        // It is looked at anew after 200 ms.
        wait(f, 210);
        f.niri_state().pause();
        let word = if is_good { "works" } else { "no" };
        assert_eq!(line.comes(f, Some(&a)), word, "{what}");
        line.tap(f, &[A]);
        assert_eq!(
            deeds(f, &a, &ears).len(),
            2 * usize::from(is_good),
            "{what}"
        );
        line.say(f, json!({ "guest": null }));
    };
    try_with(&mut f, &mut line, true, "good");

    let mut wrong: Vec<(String, Value)> = vec![];
    for (key, value) in [
        ("id", json!("p2")),
        ("id", json!(1)),
        ("name", json!(null)),
        ("thing", json!(7)),
        ("window", json!(ids[1])),
        ("window", json!("a")),
        ("window", json!(null)),
        ("work", json!(false)),
        ("work", json!("true")),
        ("since", json!(clock() + 60)),
        ("since", json!(clock() - 60)),
        ("since", json!("now")),
        ("until", json!(clock() - 1)),
        ("until", json!(clock() + 12 * 3600 + 5)),
        ("until", json!(-1)),
    ] {
        let mut open = good.clone();
        let what = format!("{key}: {value}");
        open[key] = value;
        wrong.push((what, open));
    }
    for key in ["id", "name", "window", "thing", "work", "since", "until"] {
        let mut open = good.clone();
        open.as_object_mut().unwrap().remove(key);
        wrong.push((format!("without {key}"), open));
    }
    for (what, open) in wrong {
        left.write(&open);
        try_with(&mut f, &mut line, false, &what);
    }
    let text = good.to_string();
    for text in ["", "{}", "[]", &text[..text.len() - 1]] {
        left.write_text(text);
        try_with(&mut f, &mut line, false, text);
    }
    // Something more in it is no reason.
    let mut open = good.clone();
    open["more"] = json!(1);
    left.write(&open);
    try_with(&mut f, &mut line, true, "more");
    open["window"] = json!("all");
    left.write(&open);
    try_with(&mut f, &mut line, true, "all of the screen");

    // Root touches it as long as everything holds.
    left.write(&good);
    left.touch_at(SystemTime::now() - Duration::from_millis(15_500));
    try_with(&mut f, &mut line, false, "not touched");
    left.touch_at(SystemTime::now() + Duration::from_secs(60));
    try_with(&mut f, &mut line, false, "touched later");
    left.touch();
    try_with(&mut f, &mut line, true, "touched");
    left.remove();
    try_with(&mut f, &mut line, false, "no file");
    left.write(&good);
    try_with(&mut f, &mut line, true, "good again");

    // Someone who is in goes too, and nothing stays down.
    let ends: [(&str, &dyn Fn()); 4] = [
        ("no file", &|| left.remove()),
        ("not touched", &|| {
            left.touch_at(SystemTime::now() - Duration::from_secs(16));
        }),
        ("only looking", &|| {
            left.write(&open_for(Some(ids[0]), false))
        }),
        ("over", &|| {
            let mut open = good.clone();
            open["until"] = json!(clock());
            left.write(&open);
        }),
    ];
    for (what, end) in ends {
        left.write(&good);
        wait(&mut f, 210);
        assert_eq!(line.comes(&mut f, Some(&a)), "works", "{what}");
        line.key(&mut f, A, true);
        end();
        wait(&mut f, 480);
        assert_eq!(line.state(&mut f), "no", "{what}");
        assert_eq!(f.niri_state().field().guest, None);
        let heard = deeds(&mut f, &a, &ears);
        assert_eq!(heard, [Heard::Key(A, true), Heard::Key(A, false)], "{what}");
    }

    // A file from before says nothing about the next lock.
    left.write(&good);
    try_with(&mut f, &mut line, true, "this lock");
    door.open(&mut f);
    wait(&mut f, 3000 - 1000);
    let _door = shut(&mut f);
    wait(&mut f, 1100);
    left.touch();
    deeds(&mut f, &a, &ears);
    let mut open = good.clone();
    open["since"] = json!(clock() - 4);
    left.write(&open);
    wait(&mut f, 210);
    assert_eq!(line.comes(&mut f, Some(&a)), "no");
    left.write(&open_for(Some(ids[0]), true));
    wait(&mut f, 210);
    assert_eq!(line.comes(&mut f, Some(&a)), "works");
}

/// A lock screen that dies and comes back is the same lock.
#[test]
fn a_lock_that_comes_back() {
    let (mut f, [a, ..], _, mut line, left, door) = behind();
    wait(&mut f, 3100);
    let kill = |f: &mut Fixture, client: ClientId| {
        let gone = f.state.clients.iter().position(|x| x.id == client);
        drop(f.state.clients.remove(gone.unwrap()));
        wait(f, 50);
        assert!(f.niri().is_locked());
    };
    let client = door.client;
    drop(door);
    kill(&mut f, client);
    left.touch();
    wait(&mut f, 210);
    assert_eq!(line.comes(&mut f, Some(&a)), "works");
    let lock = super::hand::ask_again(&mut f);
    let door = Door::of(&mut f, lock);
    f.niri_state().pause();
    left.touch();
    wait(&mut f, 260);
    assert_eq!(
        f.niri_state().field().guest.unwrap().state,
        GuestState::Works
    );

    // And Escape that was held stays held.
    let out = Out::new(&mut f);
    f.key(ESCAPE, true);
    wait(&mut f, 1050);
    f.key(ESCAPE, false);
    assert_eq!(out.files(), 1);
    assert!(line.state(&mut f).ends_with("waits busy, no"));
    drop(line);
    f.state.server.dispatch();
    let (mut line, _) = Line::new(&mut f);
    f.niri_state().pause();
    assert_eq!(line.comes(&mut f, Some(&a)), "no");
    let client = door.client;
    drop(door);
    kill(&mut f, client);
    let lock = super::hand::ask_again(&mut f);
    let _door = Door::of(&mut f, lock);
    f.niri_state().pause();
    left.touch();
    wait(&mut f, 210);
    assert_eq!(line.comes(&mut f, Some(&a)), "no");
}

/// A menu that they open behind the lock stays, and does not get the keys of the lock. Others go.
#[test]
fn a_menu_behind_the_lock() {
    let (mut f, [a, ..], ears, mut line, _left, door) = behind();
    ears.ask_for_menu(&mut f, a.client, &a.surface);
    assert!(ears.heard().contains(&Heard::MenuGone));
    assert_eq!(line.comes(&mut f, Some(&a)), "works");
    line.click(&mut f, (0.5, 0.5));
    f.double_roundtrip(a.client);
    let menu = ears.open_menu(&mut f, a.client, &a.surface);
    assert!(!ears.heard().contains(&Heard::MenuGone));
    password(&mut f, &door);
    line.click(&mut f, (0.1, 0.1));
    line.tap(&mut f, &[A]);
    f.double_roundtrip(a.client);
    let heard = ears.heard();
    let is_on = |x: &Heard| matches!(x, Heard::MouseOn(on, ..) if *on == menu.surface);
    assert!(heard.iter().any(is_on), "{heard:?}");
    assert!(heard.ends_with(&[
        CLICK[0].clone(),
        CLICK[1].clone(),
        Heard::Key(A, true),
        Heard::Key(A, false)
    ]));
    assert!(f.niri().popup_grab.is_none());
    assert!(password(&mut f, &door).is_empty());
    f.press(&[W]);
    assert_eq!(password(&mut f, &door), [W]);
    // The person is there: the menu goes with the keys.
    f.double_roundtrip(a.client);
    let heard = ears.heard();
    assert!(heard.contains(&Heard::MenuGone), "{heard:?}");
}

/// All of the screen: a click calls a window, and the lock hears nothing of it.
#[test]
fn everything_behind_the_lock() {
    let (mut f, [a, b, c], ears, mut line, left, door) = behind();
    left.write(&open_for(None, true));
    f.niri_state().look_at_all();
    wait(&mut f, 210);
    password(&mut f, &door);
    assert_eq!(line.comes(&mut f, None), "works");
    line.tap(&mut f, &[A]);
    line.click(&mut f, (0.5, 0.5));
    let mut all = vec![Heard::Key(A, true), Heard::Key(A, false)];
    all.extend(CLICK);
    assert_eq!(deeds(&mut f, &a, &ears), all);
    let (x, y) = centre(&mut f, &b);
    line.click(&mut f, (x / 1920., y / 1080.));
    settle(&mut f, &[&a, &b, &c]);
    assert_eq!(middle(&mut f), ["b"]);
    line.tap(&mut f, &[A]);
    assert_eq!(deeds(&mut f, &a, &ears), []);
    line.key(&mut f, SUPER, true);
    line.tap(&mut f, &[TAB]);
    line.key(&mut f, SUPER, false);
    settle(&mut f, &[&a, &b, &c]);
    assert_ne!(middle(&mut f), ["b"]);
    assert!(password(&mut f, &door).is_empty());
    // Without the right to work it is only to be looked at.
    left.write(&open_for(None, false));
    wait(&mut f, 480);
    assert!(line.state(&mut f).ends_with("no"));
}

/// Pictures of it, as real programs have them. This whole test runs in one unit, so from here on it
/// is the one that sends pictures to the devices, or another.
#[cfg(feature = "xdp-gnome-screencast")]
fn be_the_eye(is_eye: bool) {
    let unit = if is_eye {
        let units = fs::read_to_string("/proc/self/cgroup").unwrap();
        units.trim().rsplit('/').next().unwrap().to_owned()
    } else {
        String::from("astrid-guest.service")
    };
    std::env::set_var("EYE_UNIT", unit);
}

#[cfg(feature = "xdp-gnome-screencast")]
#[test]
fn egl_only_what_was_left_open_is_seen_and_only_by_the_eye() {
    use super::stop::cast::{is_black, is_red, middle_of, until, Seen, Stage, Viewer};

    let name = "left::egl_only_what_was_left_open_is_seen_and_only_by_the_eye";
    let Some(mut stage) = Stage::of(name) else {
        return;
    };
    let (a, id_a) = (stage.a.clone(), stage.id);
    let b = open(&mut stage.f, "b");
    settle(&mut stage.f, &[&a, &b]);
    window(&mut stage.f, &b).attach_color([0, u32::MAX, 0], u32::MAX);
    window(&mut stage.f, &b).commit();
    stage.f.double_roundtrip(b.client);
    stage.paint([u32::MAX, 0, 0]);
    let id_b = id(&mut stage.f, &b);
    be_the_eye(true);
    let all = [Some(id_a), Some(id_b), None];
    let mut v: Vec<Viewer> = all.map(Viewer::new).into();
    be_the_eye(false);
    v.extend(all.map(Viewer::new));
    let is_something = |seen: &Seen, closed| !seen.picture.is_empty() && !is_black(seen, closed);
    let f = &mut stage.f;
    assert!(until(f, &mut v, 5000, &is_something));

    // Nothing is left open, or not on every screen yet.
    let left = Left::new(f);
    let door = shut(f);
    left.write(&open_for(None, true));
    until(f, &mut v, 20, &|_, _| false);
    left.remove();
    until(f, &mut v, 400, &|_, _| false);
    assert!(until(f, &mut v, 1000, &is_black));

    let some = |f: &mut Fixture, v: &mut [Viewer], seen: &[usize], what: &str| {
        until(f, v, 500, &|_, _| false);
        for (n, viewer) in v.iter().enumerate() {
            let picture = viewer.seen.borrow();
            assert_eq!(!is_black(&picture, false), seen.contains(&n), "{what}: {n}");
        }
    };
    // One window, for looking alone. It comes by itself, although nothing moves there.
    left.write(&open_for(Some(id_a), false));
    some(f, &mut v, &[0], "one");
    assert!(is_red(&v[0].seen.borrow(), false));
    left.write(&open_for(Some(id_b), false));
    some(f, &mut v, &[1], "the other");
    left.write(&open_for(Some(999), true));
    some(f, &mut v, &[], "one that is gone");
    // All of it: the desktop, and not the lock, which is blue.
    left.write(&open_for(None, true));
    some(f, &mut v, &[0, 1, 2], "all");
    let middle = middle_of(&v[2].seen.borrow());
    assert!(
        middle == Some([0, 0, 255, 255]) || middle == Some([0, 255, 0, 255]),
        "{middle:?}"
    );
    // It ends by itself when root does not touch it any more, or takes it away.
    let long_ago = SystemTime::now() - Duration::from_secs(16);
    left.touch_at(long_ago);
    some(f, &mut v, &[], "old");
    left.touch();
    some(f, &mut v, &[0, 1, 2], "touched");
    // Also when nothing else happens in the engine.
    left.touch_at(long_ago);
    let start = std::time::Instant::now();
    while f.niri().casting.casts.iter().any(|cast| !cast.is_black) {
        let server = &mut f.state.server;
        let state = &mut server.state;
        server
            .event_loop
            .dispatch(Duration::from_secs(2), state)
            .unwrap();
        state.refresh_and_flush_clients();
    }
    assert!(
        start.elapsed() < Duration::from_millis(600),
        "{:?}",
        start.elapsed()
    );
    left.touch();
    some(f, &mut v, &[0, 1, 2], "touched again");
    left.remove();
    some(f, &mut v, &[], "removed");

    // Unlocking ends what has shown something behind the lock, though the file is still good. What
    // was only black goes on.
    left.write(&open_for(Some(id_a), true));
    some(f, &mut v, &[0], "again");
    let casts = f.niri().casting.casts.len();
    door.open(f);
    assert_eq!(f.niri().casting.casts.len(), casts - 3);
    until(f, &mut v, 500, &|_, _| false);
    let is_closed = v
        .iter()
        .map(|x| x.is_closed.load(std::sync::atomic::Ordering::SeqCst));
    assert_eq!(
        is_closed.collect::<Vec<_>>(),
        [true, true, true, false, false, false]
    );

    // Escape ends the picture of a guest too, behind the lock as well.
    be_the_eye(true);
    v.push(Viewer::new(Some(id_a)));
    let _door = shut(f);
    wait(f, 1100);
    left.write(&open_for(Some(id_a), true));
    some(
        f,
        &mut v,
        &[0, 6],
        "the last picture of the first one stays",
    );
    let out = Out::new(f);
    let (mut line, _) = Line::new(f);
    assert_eq!(line.comes(f, Some(&a)), "works");
    f.key(ESCAPE, true);
    until(f, &mut v, 900, &|_, _| false);
    assert_eq!(out.files(), 0);
    assert!(!f.niri().casting.casts.is_empty());
    until(f, &mut v, 200, &|_, _| false);
    f.key(ESCAPE, false);
    assert_eq!(line.state(f), "waits busy, no");
    assert_eq!(f.niri().casting.casts.len(), 0);
    assert_eq!(out.files(), 1);
    assert!(f.niri().left().is_none());
    left.touch();
    v.truncate(0);
    v.push(Viewer::new(Some(id_a)));
    until(f, &mut v, 700, &|_, _| false);
    let is_seen = !v[0].seen.borrow().picture.is_empty() && !is_black(&v[0].seen.borrow(), false);
    assert!(!is_seen);
}

/// The program may draw its next picture.
#[cfg(feature = "xdp-gnome-screencast")]
struct Next(std::sync::Arc<std::sync::atomic::AtomicBool>);

#[cfg(feature = "xdp-gnome-screencast")]
impl Dispatch<WlCallback, Next> for crate::tests::client::State {
    fn event(
        _: &mut Self,
        _: &WlCallback,
        _: wl_callback::Event,
        next: &Next,
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
        next.0.store(true, std::sync::atomic::Ordering::SeqCst);
    }
}

/// Whoever begins to look at one window sees how it moves, also when nothing else does: behind the
/// lock, and when the monitors are dark.
#[cfg(feature = "xdp-gnome-screencast")]
#[test]
fn egl_one_window_left_open_begins_to_move() {
    use std::sync::atomic::{AtomicBool, Ordering};
    use std::sync::Arc;

    use super::stop::cast::{until, Stage, Viewer};

    let Some(mut stage) = Stage::of("left::egl_one_window_left_open_begins_to_move") else {
        return;
    };
    let (a, id_a) = (stage.a.clone(), stage.id);
    be_the_eye(true);
    let left = Left::new(&mut stage.f);
    let _door = shut(&mut stage.f);
    left.write(&open_for(Some(id_a), false));
    for is_dark in [false, true] {
        if is_dark {
            let state = stage.f.niri_state();
            state.niri.deactivate_monitors(&mut state.backend);
        }
        // It has drawn, and waits for its turn.
        let next = Arc::new(AtomicBool::new(false));
        let program = window(&mut stage.f, &a);
        program.surface.frame(&program.qh, Next(next.clone()));
        stage.paint([0, 0, u32::MAX]);
        let may_draw = |f: &mut Fixture, v: &mut [Viewer]| {
            for _ in 0..50 {
                until(f, v, 10, &|_, _| false);
                f.double_roundtrip(a.client);
            }
            next.load(Ordering::SeqCst)
        };
        assert!(!may_draw(&mut stage.f, &mut []), "{is_dark}");
        let v = &mut [Viewer::new(Some(id_a))];
        assert!(may_draw(&mut stage.f, v), "{is_dark}");
    }
}

/// Whoever sees all of the screen sees how it moves, also when the monitors are dark.
#[cfg(feature = "xdp-gnome-screencast")]
#[test]
fn egl_everything_left_open_goes_on_moving() {
    use std::sync::atomic::{AtomicBool, Ordering};
    use std::sync::Arc;

    use super::stop::cast::{is_red, until, Stage, Viewer};

    let Some(mut stage) = Stage::of("left::egl_everything_left_open_goes_on_moving") else {
        return;
    };
    let a = stage.a.clone();
    be_the_eye(true);
    let v = &mut [Viewer::new(None)];
    assert!(until(&mut stage.f, v, 5000, &is_red));
    let left = Left::new(&mut stage.f);
    let _door = shut(&mut stage.f);
    let moves = |stage: &mut Stage, v: &mut [Viewer]| {
        // It draws as soon as it is told to, like every program.
        let mut count = 0;
        for n in 0..20 {
            let next = Arc::new(AtomicBool::new(false));
            let rgb = if n % 2 == 0 {
                [0, 0, u32::MAX]
            } else {
                [u32::MAX, 0, 0]
            };
            let program = window(&mut stage.f, &a);
            program.surface.frame(&program.qh, Next(next.clone()));
            stage.paint(rgb);
            let start = std::time::Instant::now();
            while start.elapsed() < Duration::from_millis(100) {
                until(&mut stage.f, v, 1, &|_, _| false);
                stage.f.double_roundtrip(a.client);
                if next.load(Ordering::SeqCst) {
                    count += 1;
                    break;
                }
            }
        }
        count
    };
    for is_dark in [false, true] {
        if is_dark {
            let state = stage.f.niri_state();
            state.niri.deactivate_monitors(&mut state.backend);
        }
        let _ = fs::remove_file(&left.0);
        wait(&mut stage.f, 300);
        // Nothing is seen, so nothing has to be drawn. niri tells such windows once a second.
        let count = moves(&mut stage, v);
        assert!(count <= 3, "{is_dark}: {count}");
        left.write(&open_for(None, true));
        wait(&mut stage.f, 300);
        let count = moves(&mut stage, v);
        assert!(count >= 18, "{is_dark}: {count}");
        assert!(until(&mut stage.f, v, 500, &is_red));
    }

    // Also what the engine moves itself: another window comes into the middle.
    let b = open(&mut stage.f, "b");
    window(&mut stage.f, &b).attach_color([0, u32::MAX, 0], u32::MAX);
    window(&mut stage.f, &b).commit();
    stage.f.double_roundtrip(b.client);
    until(&mut stage.f, v, 1500, &|_, _| false);
    let (mut line, _) = Line::new(&mut stage.f);
    stage.f.niri_state().pause();
    assert_eq!(line.comes(&mut stage.f, None), "works");
    let before = middle(&mut stage.f);
    let mut pictures = std::collections::HashSet::new();
    line.key(&mut stage.f, SUPER, true);
    line.tap(&mut stage.f, &[TAB]);
    line.key(&mut stage.f, SUPER, false);
    for _ in 0..200 {
        until(&mut stage.f, v, 2, &|_, _| false);
        let seen = v[0].seen.borrow();
        let row = seen
            .picture
            .chunks_exact(4)
            .skip(540 * 1920 + 100)
            .take(1720);
        pictures.insert(row.step_by(20).flatten().copied().collect::<Vec<_>>());
    }
    assert_ne!(middle(&mut stage.f), before);
    assert!(pictures.len() > 5, "{}", pictures.len());
}
