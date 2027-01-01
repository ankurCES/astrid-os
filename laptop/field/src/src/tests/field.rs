//! The whole engine with the field on: real programs, a real keyboard and a real mouse.

use std::time::Duration;

use niri_config::Config;
use niri_ipc::field::{Thing, What};
use smithay::backend::input::{AxisSource, InputTime};
use smithay::reexports::wayland_protocols::xdg::shell::client::xdg_toplevel;
use smithay::wayland::xdg_activation::XdgActivationHandler as _;
use wayland_client::protocol::wl_surface::WlSurface;

use self::input::*;
use super::client::{ClientId, Window};
use super::*;
use crate::handlers::UrgentOnlyMarker;
use crate::layout::LayoutElement as _;
use crate::utils::with_toplevel_role;
use crate::window::Mapped;

mod boxed;
mod drawn;
mod far;
mod guest;
pub(super) mod hand;
mod input;
mod judge;
pub(super) mod keys;
mod left;
mod lock;
mod program;
mod promises;
mod shared;
pub(super) mod stop;
mod together;

/// The settings of the design, as they stand in the system. Only the two programs are others: a
/// test may not stop the Astrid of the person at whose computer it runs.
const CONFIG: &str = r##"
input { keyboard { repeat-rate 0; }; }
hotkey-overlay { skip-at-startup; }
layout { field { let-go "true"; halt "true"; }; border { off; }; focus-ring { off; }; background-color "#070709"; }
prefer-no-csd
overview { workspace-shadow { off; }; backdrop-color "#070709"; }
recent-windows { off; }
gestures { hot-corners { off; }; }
animations {
    window-movement { spring damping-ratio=1.0 stiffness=400 epsilon=0.00005; }
    window-resize { spring damping-ratio=1.0 stiffness=400 epsilon=0.00005; }
    workspace-switch { spring damping-ratio=1.0 stiffness=230 epsilon=0.0001; }
    overview-open-close { spring damping-ratio=1.0 stiffness=230 epsilon=0.0001; }
}
window-rule { open-maximized-to-edges false; }
window-rule { match title="^Picture.in.[Pp]icture$"; open-focused false; }
binds {
    Mod+Tab { field "tab"; }
    Mod+Shift+Tab { field "tab-back"; }
    Mod+1 { field "home-1"; }
    Mod+2 { field "home-2"; }
    Mod+3 { field "home-3"; }
    Mod+4 { field "home-4"; }
    Mod+5 { field "home-5"; }
    Mod+6 { field "home-6"; }
    Mod+7 { field "home-7"; }
    Mod+8 { field "home-8"; }
    Mod+9 { field "home-9"; }
    Mod+Left { field "left"; }
    Mod+Right { field "right"; }
    Mod+Up { field "up"; }
    Mod+Down { field "down"; }
    Mod+Shift+Left { field "to-left"; }
    Mod+Shift+Right { field "to-right"; }
    Mod+Shift+Up { field "to-up"; }
    Mod+Shift+Down { field "to-down"; }
    Mod+Return repeat=false { field "pair"; }
    Mod+F repeat=false { field "wide"; }
    Mod+MouseMiddle { field "pair-here"; }
    Mod+MouseRight { field "hold-close"; }
    Mod+Z repeat=false { field "further"; }
    Mod+Grave { focus-workspace-previous; }
    Mod+WheelScrollDown cooldown-ms=200 { field "further"; }
    Mod+WheelScrollUp cooldown-ms=200 { field "closer"; }
    Mod+TouchpadScrollDown { field "scroll-further"; }
    Mod+TouchpadScrollUp { field "scroll-closer"; }
    Mod+Page_Down { focus-workspace-down; }
    Mod+Page_Up { focus-workspace-up; }
    Mod+Shift+Page_Down { move-window-to-workspace-down; }
    Mod+Shift+Page_Up { move-window-to-workspace-up; }
    Mod+N { field "new-flare"; }
    Mod+Shift+N { field "undelete-flare"; }
    Mod+R { field "read"; }
    Mod+O { focus-monitor-next; }
    Mod+Shift+O { move-window-to-monitor-next; }
    Mod+W { close-window; }
    Mod+Shift+F { fullscreen-window; }
    Mod+Shift+Space repeat=false allow-inhibiting=false { field "free"; }
}
"##;

/// The same without the field: what niri itself does.
fn stock() -> String {
    let config = CONFIG.replace(r#"field { let-go "true"; halt "true"; };"#, "");
    config[..config.find("binds {").unwrap()].to_owned()
}

/// The size of the middle on the screen of these tests, 1920x1080.
const MIDDLE: (i32, i32) = (1184, 992);
/// The size for reading at rest: 500 wide, in the shape of the middle.
const READ: (i32, i32) = (500, 419);

fn set_up() -> Fixture {
    let mut f = Fixture::with_config(Config::parse_mem(CONFIG).unwrap());
    f.add_output(1, (1920, 1080));
    f
}

/// A window of a program, known by its title.
#[derive(Clone)]
struct Win {
    client: ClientId,
    surface: WlSurface,
    title: &'static str,
}

/// A program of its own opens a window with the size it is asked for.
fn open(f: &mut Fixture, title: &'static str) -> Win {
    let client = f.add_client();
    open_with(f, client, title, None, |_| ())
}

/// `prepare` says what it is, `size` how large it wants to be.
fn open_with(
    f: &mut Fixture,
    client: ClientId,
    title: &'static str,
    size: Option<(u16, u16)>,
    prepare: impl FnOnce(&Window),
) -> Win {
    let window = f.client(client).create_window();
    let surface = window.surface.clone();
    window.set_title(title);
    prepare(window);
    window.commit();
    f.double_roundtrip(client);
    let win = Win {
        client,
        surface,
        title,
    };
    answer_with(f, &win, size);
    win
}

fn window<'a>(f: &'a mut Fixture, win: &Win) -> &'a mut Window {
    f.client(win.client).window(&win.surface)
}

/// The program does what it was asked for last.
fn answer(f: &mut Fixture, win: &Win) {
    answer_with(f, win, None);
}

fn answer_with(f: &mut Fixture, win: &Win, size: Option<(u16, u16)>) {
    let window = window(f, win);
    let asked = window.configures_received.last().unwrap().1.size;
    let (w, h) = size.unwrap_or((asked.0 as u16, asked.1 as u16));
    window.attach_new_buffer();
    window.set_size(w, h);
    window.ack_last_and_commit();
    f.double_roundtrip(win.client);
}

/// The sizes that a window was asked for since the last look.
fn asked(f: &mut Fixture, win: &Win) -> Vec<(i32, i32)> {
    f.double_roundtrip(win.client);
    let sizes = window(f, win).recent_configures().map(|asked| asked.size);
    sizes.collect()
}

/// Everything comes to a stop, and what was asked for is forgotten.
fn settle(f: &mut Fixture, wins: &[&Win]) {
    f.niri_complete_animations();
    f.niri_state().refresh_and_flush_clients();
    for win in wins {
        if !asked(f, win).is_empty() {
            answer(f, win);
            asked(f, win);
        }
    }
    f.niri_complete_animations();
    f.niri_state().refresh_and_flush_clients();
}

/// Time goes by, and the engine works meanwhile.
fn wait(f: &mut Fixture, ms: u64) {
    let end = std::time::Instant::now() + Duration::from_millis(ms);
    while std::time::Instant::now() < end {
        f.state.server.dispatch();
        std::thread::sleep(Duration::from_millis(2));
    }
    f.niri().advance_animations();
}

fn title(mapped: &Mapped) -> String {
    with_toplevel_role(mapped.toplevel(), |role| role.title.clone()).unwrap()
}

/// Titles of the one or two things in the middle, from left to right.
fn middle(f: &mut Fixture) -> Vec<String> {
    let ws = f.niri().layout.active_workspace().unwrap();
    let middle = ws.field().middle();
    let titles = middle.iter().map(|id| {
        let mut windows = ws.windows();
        title(windows.find(|mapped| mapped.window == *id).unwrap())
    });
    titles.collect()
}

/// Title of the window that gets the next key.
fn keys(f: &mut Fixture) -> String {
    let focus = f.niri().seat.get_keyboard().unwrap().current_focus();
    let layout = &f.niri().layout;
    let (mapped, _) = layout.find_window_and_output(&focus.unwrap()).unwrap();
    title(mapped)
}

fn thing(f: &mut Fixture, win: &Win) -> Thing {
    let layout = &f.niri().layout;
    let is_it = |(_, mapped): &(_, &Mapped)| title(mapped) == win.title;
    let id = layout.windows().find(is_it).unwrap().1.id();
    let flares = f.niri_state().field().flares;
    let mut things = flares.into_iter().flat_map(|flare| flare.things);
    things.find(|thing| thing.id == id.get()).unwrap()
}

/// The middle of the place where a thing is drawn.
fn centre(f: &mut Fixture, win: &Win) -> (f64, f64) {
    let rect = thing(f, win).rect;
    (rect.x + rect.width / 2., rect.y + rect.height / 2.)
}

fn word(f: &mut Fixture, what: What) {
    let action = niri_config::Action::Field(what, None, None);
    f.niri_state().do_action(action, false, InputTime::now());
    f.niri_state().refresh_and_flush_clients();
}

#[test]
fn a_window_that_nobody_asked_for_rests() {
    let mut f = set_up();
    let a = open(&mut f, "a");
    assert_eq!(asked(&mut f, &a)[0], MIDDLE);
    let b = open(&mut f, "b");
    assert_eq!(asked(&mut f, &b)[0], MIDDLE);
    assert_eq!(
        (middle(&mut f), keys(&mut f)),
        (vec!["a".into()], "a".into())
    );

    // The number brings it in, and the first letter after that is already for it.
    f.key(SUPER, true);
    f.key(ONE + 1, true);
    f.niri_state().refresh_and_flush_clients();
    assert_eq!(
        (middle(&mut f), keys(&mut f)),
        (vec!["b".into()], "b".into())
    );
    f.key(ONE + 1, false);
    f.key(SUPER, false);

    // A swap asks nobody for another size.
    let sizes = [asked(&mut f, &a), asked(&mut f, &b)].concat();
    assert!(sizes.iter().all(|size| *size == MIDDLE), "{sizes:?}");
}

#[test]
fn every_key_works() {
    let mut f = set_up();
    let wins = ["a", "b", "c", "d"].map(|title| open(&mut f, title));
    let [a, b, c, _] = &wins;
    settle(&mut f, &wins.each_ref());
    let home = |f: &mut Fixture, win: &Win| thing(f, win).home.to_string();

    // a and c live on the left, b and d on the right.
    for (key, title) in [(RIGHT, "b"), (DOWN, "d"), (UP, "b"), (LEFT, "a")] {
        f.press(&[SUPER, key]);
        assert_eq!(
            (middle(&mut f), keys(&mut f)),
            (vec![title.into()], title.into())
        );
    }
    for (key, place, other) in [
        (RIGHT, "right:1", b),
        (LEFT, "left:1", b),
        (DOWN, "left:2", c),
        (UP, "left:1", c),
    ] {
        let old = home(&mut f, a);
        f.press(&[SUPER, SHIFT, key]);
        assert_eq!((home(&mut f, a), home(&mut f, other)), (place.into(), old));
        assert_eq!(middle(&mut f), ["a"]);
    }
    f.press(&[SUPER, SHIFT, TAB]);
    assert_eq!(keys(&mut f), "c");
    f.press(&[SUPER, ONE]);
    settle(&mut f, &wins.each_ref());

    // Super and the middle button: beside it, home again, and wide.
    wait(&mut f, 260);
    let (x, y) = centre(&mut f, b);
    f.key(SUPER, true);
    f.point_at(x, y);
    f.button(BUTTON_MIDDLE, true);
    f.button(BUTTON_MIDDLE, false);
    assert_eq!(
        (middle(&mut f), keys(&mut f)),
        (vec!["a".into(), "b".into()], "a".into())
    );
    settle(&mut f, &wins.each_ref());
    f.point_at(1300., 500.);
    f.button(BUTTON_MIDDLE, true);
    f.button(BUTTON_MIDDLE, false);
    assert_eq!(middle(&mut f), ["a"]);
    settle(&mut f, &wins.each_ref());
    for is_wide in [true, false] {
        f.point_at(960., 500.);
        f.button(BUTTON_MIDDLE, true);
        f.button(BUTTON_MIDDLE, false);
        assert_eq!(f.niri_state().field().flares[0].wide, is_wide);
        settle(&mut f, &wins.each_ref());
    }

    // Super and the wheel.
    f.scroll(AxisSource::Wheel, 0., 15.);
    assert_eq!(f.niri_state().field().distance, 1);
    wait(&mut f, 210);
    f.scroll(AxisSource::Wheel, 0., -15.);
    assert_eq!(f.niri_state().field().distance, 0);
    f.key(SUPER, false);
    f.press(&[SUPER, Z]);
    assert_eq!(f.niri_state().field().distance, 1);
    f.press(&[ENTER]);
    assert_eq!(f.niri_state().field().distance, 0);

    // Flares: the empty one, back, take it along, back to where one was.
    let flare = |f: &mut Fixture| {
        f.niri()
            .layout
            .active_monitor_ref()
            .unwrap()
            .active_workspace_idx()
    };
    f.press(&[SUPER, N]);
    assert_eq!(flare(&mut f), 1);
    f.press(&[SUPER, PAGE_UP]);
    assert_eq!((flare(&mut f), keys(&mut f)), (0, "a".into()));
    f.press(&[SUPER, SHIFT, PAGE_DOWN]);
    assert_eq!((flare(&mut f), middle(&mut f)), (1, vec!["a".into()]));
    f.press(&[SUPER, GRAVE]);
    assert_eq!((flare(&mut f), middle(&mut f)), (0, vec!["c".into()]));
    f.press(&[SUPER, PAGE_DOWN]);
    f.press(&[SUPER, SHIFT, PAGE_UP]);
    assert_eq!((flare(&mut f), middle(&mut f)), (0, vec!["a".into()]));

    f.press(&[SUPER, SHIFT, F]);
    assert_eq!(asked(&mut f, a).last(), Some(&(1920, 1080)));
    f.press(&[SUPER, W]);
    f.double_roundtrip(a.client);
    assert!(window(&mut f, a).close_requested);
}

#[test]
fn who_gets_the_keys() {
    let mut f = set_up();
    let program = |window: &Window| window.xdg_toplevel.set_app_id("p".into());
    let p = f.add_client();
    let a = open_with(&mut f, p, "a", None, program);

    // Asked for in the program that is in the middle: in place of the old one.
    f.press(&[CTRL, N]);
    let b = open_with(&mut f, p, "b", None, program);
    assert_eq!(
        (middle(&mut f), keys(&mut f)),
        (vec!["b".into()], "b".into())
    );

    // The same program, but nobody did anything there for a second.
    wait(&mut f, 1050);
    open_with(&mut f, p, "c", None, program);
    assert_eq!(keys(&mut f), "b");

    // A rule says no.
    f.press(&[CTRL, N]);
    open_with(&mut f, p, "Picture-in-Picture", None, program);
    assert_eq!(keys(&mut f), "b");

    // A dialog of the middle gets them, a dialog of something at rest does not.
    let parent = window(&mut f, &a).xdg_toplevel.clone();
    let size = Some((400, 200));
    open_with(&mut f, p, "of a", size, |w| w.set_parent(Some(&parent)));
    assert_eq!(keys(&mut f), "b");
    let parent = window(&mut f, &b).xdg_toplevel.clone();
    open_with(&mut f, p, "of b", size, |w| w.set_parent(Some(&parent)));
    assert_eq!(
        (middle(&mut f), keys(&mut f)),
        (vec!["b".into()], "of b".into())
    );

    // Whoever calls a thing with a dialog gets the dialog.
    f.press(&[SUPER, ONE]);
    assert_eq!(
        (middle(&mut f), keys(&mut f)),
        (vec!["a".into()], "of a".into())
    );
}

/// Opens a window with a token that was made before `between` happened.
fn open_with_token(f: &mut Fixture, title: &'static str, between: impl FnOnce(&mut Fixture)) {
    let state = &mut f.niri().activation_state;
    let (token, data) = state.create_external_token(None);
    let (token, data) = (token.clone(), data.clone());
    between(f);
    let client = f.add_client();
    let win = f.client(client).create_window();
    let surface = win.surface.clone();
    win.set_title(title);
    win.commit();
    f.double_roundtrip(client);
    let unmapped = f.niri().unmapped_windows.keys().next().unwrap().clone();
    f.niri_state().request_activation(token, data, unmapped);
    let win = Win {
        client,
        surface,
        title,
    };
    answer(f, &win);
}

#[test]
fn a_program_that_was_started_comes_into_the_middle() {
    let mut f = set_up();
    open(&mut f, "a");
    open_with_token(&mut f, "b", |_| ());
    assert_eq!(
        (middle(&mut f), keys(&mut f)),
        (vec!["b".into()], "b".into())
    );

    // But not into what somebody types meanwhile.
    open_with_token(&mut f, "c", |f| f.press(&[A]));
    assert_eq!(
        (middle(&mut f), keys(&mut f)),
        (vec!["b".into()], "b".into())
    );

    // Nor one that nobody asked for, and that made its token itself.
    open_with_token(&mut f, "d", |f| {
        for (_, data) in f.niri().activation_state.tokens() {
            data.user_data.insert_if_missing(|| UrgentOnlyMarker);
        }
    });
    assert_eq!(
        (middle(&mut f), keys(&mut f)),
        (vec!["b".into()], "b".into())
    );
}

#[test]
fn after_closing_comes_the_one_that_was_used_before() {
    let mut f = set_up();
    let a = open(&mut f, "a");
    let b = open(&mut f, "b");
    f.press(&[SUPER, ONE + 1]);
    open(&mut f, "c");
    assert_eq!(keys(&mut f), "b");

    // It has the keys as soon as the other one is gone.
    window(&mut f, &b).attach_null();
    window(&mut f, &b).commit();
    f.double_roundtrip(b.client);
    assert_eq!(
        (middle(&mut f), keys(&mut f)),
        (vec!["a".into()], "a".into())
    );
    let _ = a;
}

#[test]
fn tab_walks_as_long_as_super_is_down() {
    let mut f = set_up();
    let a = open(&mut f, "a");
    open(&mut f, "b");
    open(&mut f, "c");
    for number in [ONE, ONE + 1, ONE + 2] {
        f.press(&[SUPER, number]);
    }

    // Slowly, one after the other.
    f.key(SUPER, true);
    f.press(&[TAB]);
    assert_eq!(keys(&mut f), "b");
    wait(&mut f, 1000);
    f.press(&[TAB]);
    assert_eq!(keys(&mut f), "a");
    f.key(SUPER, false);

    // Now a is the last one used, and c the one before.
    f.press(&[SUPER, TAB]);
    assert_eq!(keys(&mut f), "c");
    f.press(&[SUPER, TAB]);
    assert_eq!(keys(&mut f), "a");
    window(&mut f, &a).attach_null();
    window(&mut f, &a).commit();
    f.double_roundtrip(a.client);
    assert_eq!(keys(&mut f), "c");

    // From a program each word is a whole step.
    word(&mut f, What::Tab);
    assert_eq!(keys(&mut f), "b");
    word(&mut f, What::Tab);
    assert_eq!(keys(&mut f), "c");
}

#[test]
fn a_pair_asks_exactly_two_for_a_new_size() {
    let mut f = set_up();
    let wins = ["a", "b", "c"].map(|title| open(&mut f, title));
    f.press(&[SUPER, ONE + 1]);
    f.press(&[SUPER, ONE]);
    settle(&mut f, &wins.each_ref());

    f.press(&[SUPER, ENTER]);
    assert_eq!(
        (middle(&mut f), keys(&mut f)),
        (vec!["a".into(), "b".into()], "a".into())
    );
    let new = wins.each_ref().map(|win| asked(&mut f, win));
    let half = new[0].last().unwrap().0;
    assert!(half < MIDDLE.0 && new[0].last() == new[1].last());
    assert!(new[2].is_empty(), "{:?}", new[2]);
    answer(&mut f, &wins[0]);
    answer(&mut f, &wins[1]);
    settle(&mut f, &wins.each_ref());

    // Super+F: alone and wide. The other one goes home and keeps its size.
    f.press(&[SUPER, F]);
    assert_eq!(middle(&mut f), ["a"]);
    let new = wins.each_ref().map(|win| asked(&mut f, win));
    assert!(new[0].last().unwrap().0 > 1800, "{new:?}");
    assert!(
        new[1].iter().all(|size| size.0 == half) && new[2].is_empty(),
        "{new:?}"
    );
}

#[test]
fn a_click_only_calls_and_a_double_click_is_not_lost_in_it() {
    let mut f = set_up();
    let a = open(&mut f, "a");
    let b = open(&mut f, "b");
    settle(&mut f, &[&a, &b]);

    let (x, y) = centre(&mut f, &b);
    f.point_at(x, y);
    assert!(f.niri().pointer_contents.surface.is_none());
    f.button(BUTTON_LEFT, true);
    f.button(BUTTON_LEFT, false);
    assert_eq!(
        (middle(&mut f), keys(&mut f)),
        (vec!["b".into()], "b".into())
    );

    // The pointer stands where the thing will be. Within 250 ms it is not there for the program.
    f.point_at(960., 540.);
    wait(&mut f, 60);
    f.button(BUTTON_LEFT, true);
    assert!(f.niri().pointer_contents.surface.is_none());
    f.button(BUTTON_LEFT, false);
    assert_eq!(middle(&mut f), ["b"]);

    // After that it is, although the thing still glides, and at the right point.
    wait(&mut f, 220);
    f.point_at(961., 541.);
    let is_there = |f: &mut Fixture| f.niri().pointer_contents.surface.clone();
    let (_, corner) = is_there(&mut f).expect("the program gets the pointer");
    wait(&mut f, 600);
    f.point_at(960., 540.);
    let (_, last) = is_there(&mut f).unwrap();
    let rect = thing(&mut f, &b).rect;
    assert_eq!((last.x, last.y), (rect.x, rect.y));
    assert!((corner.x - last.x).abs() < 30., "{corner:?} {last:?}");
}

#[test]
fn super_and_the_right_button_close_after_half_a_second() {
    let mut f = set_up();
    let a = open(&mut f, "a");
    f.point_at(960., 540.);
    f.key(SUPER, true);
    f.button(BUTTON_RIGHT, true);
    wait(&mut f, 100);
    f.button(BUTTON_RIGHT, false);
    wait(&mut f, 600);
    f.double_roundtrip(a.client);
    assert!(!window(&mut f, &a).close_requested);

    // Twice in a row is not a long one either.
    f.button(BUTTON_RIGHT, true);
    wait(&mut f, 300);
    f.button(BUTTON_RIGHT, false);
    f.button(BUTTON_RIGHT, true);
    wait(&mut f, 300);
    f.double_roundtrip(a.client);
    assert!(!window(&mut f, &a).close_requested);
    wait(&mut f, 300);
    f.double_roundtrip(a.client);
    assert!(window(&mut f, &a).close_requested);
    f.button(BUTTON_RIGHT, false);
    f.key(SUPER, false);
}

#[test]
fn fullscreen_goes_away_and_comes_back() {
    let mut f = set_up();
    let a = open(&mut f, "a");
    let b = open(&mut f, "b");
    settle(&mut f, &[&a, &b]);
    let is_real = |f: &mut Fixture| {
        f.niri()
            .layout
            .focus()
            .unwrap()
            .sizing_mode()
            .is_fullscreen()
    };

    window(&mut f, &a).set_fullscreen(None);
    assert_eq!(asked(&mut f, &a), [(1920, 1080)]);
    answer(&mut f, &a);
    settle(&mut f, &[&a]);
    assert!(is_real(&mut f));

    // A dialog above it gets the keys, and gives them back.
    let parent = window(&mut f, &a).xdg_toplevel.clone();
    let size = Some((400, 200));
    let d = open_with(&mut f, a.client, "d", size, |w| w.set_parent(Some(&parent)));
    assert_eq!(
        (middle(&mut f), keys(&mut f)),
        (vec!["a".into()], "d".into())
    );
    window(&mut f, &d).attach_null();
    window(&mut f, &d).commit();
    f.double_roundtrip(d.client);
    assert_eq!(keys(&mut f), "a");
    assert!(is_real(&mut f));

    // Something else comes in: for the program it does not end.
    asked(&mut f, &a);
    f.press(&[SUPER, ONE + 1]);
    assert_eq!(
        (middle(&mut f), keys(&mut f)),
        (vec!["b".into()], "b".into())
    );
    settle(&mut f, &[&a, &b]);
    let state = xdg_toplevel::State::Fullscreen;
    let last = |f: &mut Fixture| window(f, &a).configures_received.last().unwrap().1.clone();
    assert!(last(&mut f).states.contains(&state) && last(&mut f).size == (1920, 1080));

    // Back again.
    f.press(&[SUPER, ONE]);
    settle(&mut f, &[&a, &b]);
    settle(&mut f, &[&a, &b]);
    assert!(is_real(&mut f));
    assert!(last(&mut f).states.contains(&state) && last(&mut f).size == (1920, 1080));

    // The program leaves it: an ordinary thing.
    window(&mut f, &a).unset_fullscreen();
    f.double_roundtrip(a.client);
    settle(&mut f, &[&a, &b]);
    assert_eq!(last(&mut f).size, MIDDLE);
    assert!(!last(&mut f).states.contains(&state));
}

#[test]
fn fullscreen_does_not_push_itself_into_the_middle() {
    let mut f = set_up();
    let a = open(&mut f, "a");
    let client = f.add_client();
    let b = open_with(&mut f, client, "b", None, |w| w.set_fullscreen(None));
    settle(&mut f, &[&a, &b]);
    assert_eq!(
        (middle(&mut f), keys(&mut f)),
        (vec!["a".into()], "a".into())
    );

    // The same for one that rests already.
    let c = open(&mut f, "c");
    settle(&mut f, &[&a, &c]);
    window(&mut f, &c).set_fullscreen(None);
    f.double_roundtrip(c.client);
    settle(&mut f, &[&a, &b, &c]);
    assert_eq!(
        (middle(&mut f), keys(&mut f)),
        (vec!["a".into()], "a".into())
    );

    // Whoever calls them gets them as they wish to be.
    for (key, win) in [(ONE + 1, &b), (ONE + 2, &c)] {
        f.press(&[SUPER, key]);
        settle(&mut f, &[&a, &b, &c]);
        settle(&mut f, &[&a, &b, &c]);
        assert_eq!(keys(&mut f), win.title);
        let focus = f.niri().layout.focus().unwrap();
        assert!(focus.sizing_mode().is_fullscreen());
    }
}

#[test]
fn a_late_maximize_is_answered_and_nothing_happens() {
    let mut f = set_up();
    let client = f.add_client();
    let win = f.client(client).create_window();
    let surface = win.surface.clone();
    win.set_title("a");
    win.commit();
    f.double_roundtrip(client);
    let title = "a";
    let a = Win {
        client,
        surface,
        title,
    };
    asked(&mut f, &a);
    window(&mut f, &a).set_maximized();
    assert_eq!(asked(&mut f, &a), [MIDDLE]);
    answer(&mut f, &a);
    window(&mut f, &a).set_maximized();
    assert_eq!(asked(&mut f, &a).last(), Some(&MIDDLE));
    assert_eq!(middle(&mut f), ["a"]);
}

#[test]
fn from_afar_the_arrows_choose_and_enter_goes_in() {
    let mut f = set_up();
    open(&mut f, "a");
    f.press(&[SUPER, PAGE_DOWN]);
    f.niri_state().refresh_and_flush_clients();
    open(&mut f, "b");
    settle(&mut f, &[]);
    assert_eq!(keys(&mut f), "b");
    let first = |f: &mut Fixture| {
        f.niri()
            .layout
            .active_monitor_ref()
            .unwrap()
            .active_workspace_idx()
    };

    word(&mut f, What::Further);
    assert_eq!(f.niri_state().field().distance, 1);
    f.press(&[LEFT]);
    assert_eq!(first(&mut f), 0);
    f.press(&[ESCAPE]);
    assert_eq!((f.niri_state().field().distance, first(&mut f)), (0, 1));
    settle(&mut f, &[]);

    word(&mut f, What::Further);
    f.press(&[LEFT]);
    f.press(&[ENTER]);
    assert_eq!((f.niri_state().field().distance, first(&mut f)), (0, 0));
    f.niri_state().refresh_and_flush_clients();
    assert_eq!(keys(&mut f), "a");
    settle(&mut f, &[]);

    // One movement of two fingers is one step, however many ticks it has.
    f.key(SUPER, true);
    for _ in 0..5 {
        f.scroll(AxisSource::Finger, 0., 15.);
        f.scroll(AxisSource::Finger, 0., -15.);
    }
    assert_eq!(f.niri_state().field().distance, 1);
    wait(&mut f, 260);
    f.scroll(AxisSource::Finger, 0., -15.);
    assert_eq!(f.niri_state().field().distance, 0);
    f.key(SUPER, false);

    // Three fingers sideways: the next Flare.
    settle(&mut f, &[]);
    f.swipe(3, 40., 0.);
    settle(&mut f, &[]);
    assert_eq!(first(&mut f), 1);
}

#[test]
fn names_are_shown_while_super_is_held() {
    let mut f = set_up();
    open(&mut f, "a");
    f.key(SUPER, true);
    wait(&mut f, 200);
    assert!(!f.niri_state().field().names);
    wait(&mut f, 200);
    assert!(f.niri_state().field().names);
    f.key(SUPER, false);
    assert!(!f.niri_state().field().names);
}

#[test]
fn a_terminal_is_read_while_it_rests() {
    let mut f = set_up();
    let client = f.add_client();
    let foot = |w: &Window| w.xdg_toplevel.set_app_id("foot".into());
    let t = open_with(&mut f, client, "t", None, foot);
    let b = open(&mut f, "b");
    settle(&mut f, &[&t, &b]);
    f.press(&[SUPER, ONE + 1]);
    f.niri_complete_animations();
    f.niri_state().refresh_and_flush_clients();
    assert!(!asked(&mut f, &t).contains(&READ));
    let before = thing(&mut f, &t);
    wait(&mut f, 450);
    assert_eq!(asked(&mut f, &t).last(), Some(&READ));
    answer(&mut f, &t);
    // Only its text gets larger. It stays where it is.
    let after = thing(&mut f, &t);
    assert!(after.read && after.zoom > 0.6 && before.zoom < 0.3);
    let (a, b) = (before.rect, after.rect);
    let ways = [a.x - b.x, a.y - b.y, a.width - b.width, a.height - b.height];
    assert!(ways.iter().all(|way| way.abs() < 0.5), "{a:?} {b:?}");

    // Super+R in it: not any more, for all windows of this program.
    f.press(&[SUPER, ONE]);
    assert_eq!(asked(&mut f, &t).last(), Some(&MIDDLE));
    f.press(&[SUPER, R]);
    assert!(!thing(&mut f, &t).read);
}

/// The state of the field that the shell knows.
fn told(f: &mut Fixture) -> niri_ipc::field::Field {
    let server = f.niri().ipc_server.as_ref().unwrap();
    let state = server.event_stream_state.borrow();
    state.field.field.clone().unwrap()
}

#[test]
fn a_glide_is_two_events() {
    let mut f = set_up();
    let a = open(&mut f, "a");
    let b = open(&mut f, "b");
    settle(&mut f, &[&a, &b]);
    let mut events = vec![told(&mut f)];
    f.press(&[SUPER, ONE + 1]);
    for _ in 0..80 {
        wait(&mut f, 10);
        let event = told(&mut f);
        if events.last() != Some(&event) {
            events.push(event);
        }
    }
    // First the new places, then the end of the movement.
    let moving: Vec<_> = events.iter().map(|event| event.moving).collect();
    assert_eq!(moving, [false, true, false]);
    assert_eq!(events[1].flares, events[2].flares);
    assert_ne!(events[0].flares, events[1].flares);
}

#[test]
fn it_settles() {
    let mut f = set_up();
    let wins = ["a", "b", "c"].map(|title| open(&mut f, title));
    let foot = f.add_client();
    let app_id = |w: &Window| w.xdg_toplevel.set_app_id("foot".into());
    open_with(&mut f, foot, "t", None, app_id);
    f.press(&[SUPER, ONE + 1]);
    f.press(&[SUPER, ENTER]);
    wait(&mut f, 50);
    f.press(&[SUPER, F]);
    f.press(&[SUPER, TAB]);
    window(&mut f, &wins[0]).set_fullscreen(None);
    f.double_roundtrip(wins[0].client);
    word(&mut f, What::Further);
    wait(&mut f, 50);
    word(&mut f, What::Closer);
    let button = BUTTON_RIGHT;
    f.point_at(960., 540.);
    f.key(SUPER, true);
    f.button(button, true);
    f.button(button, false);
    f.key(SUPER, false);
    wait(&mut f, 2000);

    let output = f.niri_output(1);
    let niri = f.niri();
    niri.advance_animations();
    assert!(!niri.layout.are_animations_ongoing(Some(&output)));
    assert!(!niri.layout.is_field_moving());
    let redraw = &niri.output_state[&output].redraw_state;
    assert!(
        matches!(redraw, crate::niri::RedrawState::Idle),
        "{redraw:?}"
    );
    let ws = niri.layout.active_workspace().unwrap();
    assert_eq!(ws.field().field_wake(), None);
    assert!(!told(&mut f).moving);
}

#[test]
fn programs_cannot_move_or_resize_it() {
    let mut f = set_up();
    let a = open(&mut f, "a");
    let b = open(&mut f, "b");
    settle(&mut f, &[&a, &b]);
    let before = f.niri_state().field();

    for win in [&a, &b] {
        let id = thing(&mut f, win).id;
        let window = f.niri_state().field_window(Some(id)).unwrap();
        assert!(!f.niri_state().may_move(&window));
        let change = niri_ipc::SizeChange::SetFixed(300);
        for action in [
            niri_ipc::Action::SetWindowWidth {
                id: Some(id),
                change,
            },
            niri_ipc::Action::SetWindowHeight {
                id: Some(id),
                change,
            },
            niri_ipc::Action::MaximizeWindowToEdges { id: Some(id) },
            niri_ipc::Action::ToggleWindowFloating { id: Some(id) },
        ] {
            f.niri_state()
                .do_action(action.into(), false, InputTime::now());
            f.niri_state().refresh_and_flush_clients();
        }
        self::window(&mut f, win).surface.offset(40, 30);
        self::window(&mut f, win).commit();
        settle(&mut f, &[&a, &b]);
        assert_eq!(f.niri_state().field(), before);
    }

    // Its first window becomes a dialog of its second one, long after it opened.
    let c = open_with(&mut f, a.client, "c", Some((300, 200)), |_| ());
    settle(&mut f, &[]);
    assert_eq!(f.niri_state().field().flares[0].things.len(), 3);
    let parent = window(&mut f, &a).xdg_toplevel.clone();
    window(&mut f, &c).set_parent(Some(&parent));
    f.double_roundtrip(a.client);
    settle(&mut f, &[]);
    assert_eq!(f.niri_state().field(), before);
}

#[test]
fn a_pair_of_programs_that_never_answer() {
    let mut f = set_up();
    let a = open(&mut f, "a");
    let b = open(&mut f, "b");
    settle(&mut f, &[&a, &b]);
    f.press(&[SUPER, ENTER]);
    f.niri_complete_animations();
    f.niri_state().refresh_and_flush_clients();
    assert_eq!(asked(&mut f, &a).last(), Some(&(736, 992)));

    // They have their old size, and stand side by side.
    let (a, b) = (thing(&mut f, &a), thing(&mut f, &b));
    assert!(a.zoom < 0.7 && b.zoom < 0.7);
    assert!(a.rect.x + a.rect.width < b.rect.x, "{a:?} {b:?}");
}

#[test]
fn another_screen_gives_another_size() {
    let mut f = set_up();
    f.add_output(2, (1280, 720));
    let a = open(&mut f, "a");
    let parent = window(&mut f, &a).xdg_toplevel.clone();
    let size = Some((400, 200));
    let dialog = |w: &Window| w.set_parent(Some(&parent));
    let d = open_with(&mut f, a.client, "d", size, dialog);
    settle(&mut f, &[&a, &d]);
    assert_eq!(keys(&mut f), "d");

    let (one, two) = (f.niri_output(1), f.niri_output(2));

    // The dialog has the keys, and its window comes along.
    f.press(&[SUPER, SHIFT, O]);
    assert_eq!(
        (middle(&mut f), keys(&mut f)),
        (vec!["a".into()], "d".into())
    );
    assert_eq!(f.niri().layout.active_output(), Some(&two));
    assert_eq!(asked(&mut f, &a).last(), Some(&(896, 640)));
    answer(&mut f, &a);
    f.press(&[SUPER, O]);
    assert_eq!(f.niri().layout.active_output(), Some(&one));

    // Its Flares come here when it is pulled out.
    f.niri().remove_output(&two);
    f.niri_state().refresh_and_flush_clients();
    let flares = f.niri_state().field().flares;
    let things: Vec<_> = flares.iter().flat_map(|flare| &flare.things).collect();
    assert_eq!(things.len(), 1);
}

/// What stands on the screen, for whoever wants to look: tests with "egl" in the name need a
/// graphics driver, as those of niri do.
#[test]
fn egl_the_picture_is_right() {
    let mut f = set_up();
    f.niri_state().backend.headless().add_renderer().unwrap();
    let colors = [[0x40, 0x60, 0x80], [0x80, 0x40, 0x40], [0x40, 0x80, 0x50]];
    let wins = ["a", "b", "c"].map(|title| open(&mut f, title));
    settle(&mut f, &wins.each_ref());
    for (win, color) in wins.iter().zip(colors) {
        window(&mut f, win).attach_color(color.map(|x: u32| x * 0x01010101), u32::MAX);
        window(&mut f, win).commit();
        f.double_roundtrip(win.client);
    }

    let look = |f: &mut Fixture, name: &str| {
        f.niri().queue_redraw_all();
        f.state.server.dispatch();
        let picture = f.niri_state().backend.headless().picture.clone();
        assert_eq!(picture.len(), 1920 * 1080 * 4);
        if let Some(dir) = std::env::var_os("FIELD_PICTURES") {
            let rows = picture.chunks_exact(4).flat_map(|px| &px[..3]);
            let mut ppm = b"P6 1920 1080 255\n".to_vec();
            ppm.extend(rows);
            std::fs::write(std::path::Path::new(&dir).join(name), ppm).unwrap();
        }
        move |x: usize, y: usize| {
            let at = (y * 1920 + x) * 4;
            [picture[at], picture[at + 1], picture[at + 2]]
        }
    };

    // The middle as it is, what rests 12% darker, a gold corner at the one with the keys, a gold
    // line on the two that were not used yet.
    let at = look(&mut f, "one.ppm");
    assert_eq!(at(960, 540), [0x40, 0x60, 0x80]);
    let rests = centre(&mut f, &wins[1]);
    let [r, g, b] = at(rests.0 as usize, rests.1 as usize);
    assert!(
        (112..=113).contains(&r) && g == 56 && b == 56,
        "{r} {g} {b}"
    );
    let gold = [216, 181, 106];
    let rect = thing(&mut f, &wins[0]).rect;
    assert_eq!(at(rect.x as usize - 7, rect.y as usize - 7), gold);
    let rect = thing(&mut f, &wins[1]).rect;
    let top = rect.y.round() as usize;
    // Above it, over its whole width.
    for x in [rect.x + 3., rect.x + rect.width - 3.] {
        assert_eq!(at(x as usize, top - 4), gold);
    }

    // One that was given its home is known.
    let ws = f.niri().layout.active_workspace_mut().unwrap();
    let there = ws.windows().find(|mapped| title(mapped) == "c").unwrap();
    let there = there.window.clone();
    let home = ws.field().things().find(|x| *x.id == there).unwrap().home;
    ws.field_mut().set_home(&there, home);
    let at = look(&mut f, "home.ppm");
    for (win, is_new) in [(&wins[1], true), (&wins[2], false)] {
        let rect = thing(&mut f, win).rect;
        let line = at(rect.x as usize + 3, rect.y.round() as usize - 4);
        assert_eq!(line == gold, is_new, "{}", win.title);
    }

    f.press(&[SUPER, ONE + 1]);
    wait(&mut f, 60);
    let _ = look(&mut f, "swap.ppm");
    settle(&mut f, &[]);
    let at = look(&mut f, "two.ppm");
    assert_eq!(at(960, 540), [0x80, 0x40, 0x40]);

    f.press(&[SUPER, ENTER]);
    for win in &wins {
        if !asked(&mut f, win).is_empty() {
            let window = window(&mut f, win);
            let (w, h) = window.configures_received.last().unwrap().1.size;
            window.set_size(w as u16, h as u16);
            window.ack_last_and_commit();
            f.double_roundtrip(win.client);
        }
    }
    settle(&mut f, &[]);
    let _ = look(&mut f, "pair.ppm");
    word(&mut f, What::Further);
    settle(&mut f, &[]);
    let _ = look(&mut f, "far.ppm");
}
