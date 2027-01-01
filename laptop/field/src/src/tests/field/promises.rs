//! The promises of `laptop/field/DESIGN.md`, section 8, package 1, with whole programs. Written
//! from the text of the design, by somebody else than the engine.

use std::ffi::OsStr;
use std::io::{ErrorKind, Read as _, Write as _};
use std::os::unix::net::UnixStream;
use std::time::Instant;

use smithay::reexports::wayland_protocols::xdg::shell::client::xdg_toplevel::ResizeEdge;
use smithay::reexports::wayland_protocols_wlr::layer_shell::v1::client::zwlr_layer_shell_v1::Layer;
use smithay::reexports::wayland_protocols_wlr::layer_shell::v1::client::zwlr_layer_surface_v1::{
    Anchor, KeyboardInteractivity,
};
use smithay::utils::{Logical, Rectangle, Size};

use super::program::{Ears, Heard};
use super::*;
use crate::ipc::server::IpcServer;
use crate::layout::field::Place;
use crate::layout::LayoutElement;
use crate::niri::{KeyboardFocus, RedrawState};
use crate::tests::client::LayerConfigureProps;
use crate::utils::get_credentials_for_surface;

mod faults;

/// Edge of the screen, which is also how far the second dialog is shifted, and the width of each
/// of a pair, on the screen of these tests: `clamp(round(1920/80), 16, 28)` and the table.
const EDGE: f64 = 24.;
const HALF: (i32, i32) = (736, 992);
const FULL: (i32, i32) = (1920, 1080);

pub(super) fn listener(f: &mut Fixture, title: &'static str) -> (Win, Ears) {
    let client = f.add_client();
    let ears = Ears::new(f, client);
    let win = open_with(f, client, title, None, |_| ());
    ears.heard();
    (win, ears)
}

pub(super) fn dialog(f: &mut Fixture, of: &Win, title: &'static str) -> Win {
    let parent = window(f, of).xdg_toplevel.clone();
    let size = Some((400, 200));
    open_with(f, of.client, title, size, |w| w.set_parent(Some(&parent)))
}

pub(super) fn close(f: &mut Fixture, win: &Win) {
    window(f, win).attach_null();
    window(f, win).commit();
    f.double_roundtrip(win.client);
}

fn with_mapped<T>(f: &mut Fixture, win: &Win, get: impl FnOnce(&mut Mapped) -> T) -> T {
    let windows = f.niri().layout.workspaces_mut();
    let mut windows = windows.flat_map(|ws| ws.windows_mut());
    get(windows.find(|mapped| title(mapped) == win.title).unwrap())
}

/// The size that a program really has.
fn own(f: &mut Fixture, win: &Win) -> (i32, i32) {
    let size = with_mapped(f, win, |mapped| mapped.size());
    (size.w, size.h)
}

/// The sizes a program was asked for that are not the one it has. It has not answered them yet:
/// that is what `settle` is for.
fn new_sizes(f: &mut Fixture, win: &Win) -> Vec<(i32, i32)> {
    f.double_roundtrip(win.client);
    let own = own(f, win);
    let window = window(f, win);
    let news = window.configures_received[window.configures_looked_at..].iter();
    let sizes = news.map(|(_, asked)| asked.size);
    sizes.filter(|size| *size != own).collect()
}

/// What a program heard until now does not matter.
fn hush(f: &mut Fixture, win: &Win, ears: &Ears) {
    f.double_roundtrip(win.client);
    ears.heard();
}

/// Where a window is drawn at this moment, a dialog as well.
fn drawn(f: &mut Fixture, win: &Win) -> Place {
    let id = with_mapped(f, win, |mapped| mapped.window.clone());
    let layout = &f.niri().layout;
    let mut flares = layout.workspaces().map(|(_, _, ws)| ws);
    let ws = flares.find(|ws| ws.has_window(&id)).unwrap();
    ws.field().drawn(&id).unwrap()
}

fn middle_of(rect: Rectangle<f64, Logical>) -> (f64, f64) {
    let centre = rect.loc + rect.size.downscale(2.).to_point();
    (centre.x, centre.y)
}

/// How far a dialog is from its window, middle to middle.
fn offset(f: &mut Fixture, dialog: &Win, of: &Win) -> (f64, f64) {
    let (a, b) = (drawn(f, dialog).rect, drawn(f, of).rect);
    let ((ax, ay), (bx, by)) = (middle_of(a), middle_of(b));
    (ax - bx, ay - by)
}

fn click(f: &mut Fixture, (x, y): (f64, f64)) {
    f.point_at(x, y);
    f.button(BUTTON_LEFT, true);
    f.button(BUTTON_LEFT, false);
}

/// Which window is at a point, and whether it would get real input there.
fn under(f: &mut Fixture, (x, y): (f64, f64)) -> Option<(String, bool)> {
    f.point_at(x, y);
    let has_input = f.niri().pointer_contents.surface.is_some();
    let layout = &f.niri().layout;
    let output = layout.active_output().unwrap().clone();
    let (mapped, _) = layout.window_under(&output, (x, y).into())?;
    Some((title(mapped), has_input))
}

fn homes(f: &mut Fixture) -> Vec<(u64, String)> {
    let flares = f.niri_state().field().flares;
    let things = flares.into_iter().flat_map(|flare| flare.things);
    things.map(|x| (x.id, x.home.to_string())).collect()
}

fn is_fullscreen(f: &mut Fixture, win: &Win) -> bool {
    with_mapped(f, win, |mapped| mapped.sizing_mode().is_fullscreen())
}

fn last_states(f: &mut Fixture, win: &Win) -> Vec<xdg_toplevel::State> {
    let last = window(f, win).configures_received.last();
    last.unwrap().1.states.clone()
}

// No program is resized by a swap.

/// Every way to swap, one after the other, with programs that all have a will of their own.
#[test]
fn a_swap_sends_nobody_a_new_size() {
    let mut f = set_up();
    let a = open(&mut f, "a");

    // A terminal that takes whole cells, one with a fixed size, one that needs more than the
    // middle, and one that does what it wants.
    let client = f.add_client();
    let cells = open_with(&mut f, client, "cells", Some((1177, 980)), |_| ());
    let client = f.add_client();
    let fixed = open_with(&mut f, client, "fixed", Some((700, 500)), |w| {
        w.xdg_toplevel.set_min_size(700, 500);
        w.xdg_toplevel.set_max_size(700, 500);
    });
    let client = f.add_client();
    let large = open_with(&mut f, client, "large", None, |w| {
        w.xdg_toplevel.set_min_size(1300, 500);
    });
    let client = f.add_client();
    let deaf = open_with(&mut f, client, "deaf", Some((900, 700)), |_| ());
    let wins = [&a, &cells, &fixed, &large, &deaf];

    // Each one was in the middle once.
    for number in 0..5 {
        f.press(&[SUPER, ONE + number]);
        f.niri_complete_animations();
        f.niri_state().refresh_and_flush_clients();
        wait(&mut f, 260);
    }
    // The large one gets the whole width: W-2e.
    assert_eq!(own(&mut f, &large), (1872, 992));
    // Everybody has heard the last word.
    for win in wins {
        asked(&mut f, win);
    }

    // "Each size sent equals the program's own": not the one that we wanted once.
    let check = |f: &mut Fixture, way: &str, is_now: &str| {
        assert_eq!(middle(f), [is_now], "{way}");
        for _ in 0..2 {
            for win in wins {
                let new = new_sizes(f, win);
                assert!(new.is_empty(), "{way}: {} was asked for {new:?}", win.title);
            }
            // Again when everything has arrived.
            f.niri_complete_animations();
            f.niri_state().refresh_and_flush_clients();
            wait(f, 260);
        }
    };
    for (number, win) in wins.iter().enumerate() {
        f.press(&[SUPER, ONE + number as u32]);
        check(&mut f, "number", win.title);
    }
    f.press(&[SUPER, TAB]);
    check(&mut f, "tab", "large");
    f.press(&[SUPER, ONE]);
    check(&mut f, "number", "a");
    f.press(&[SUPER, DOWN]);
    check(&mut f, "arrow", "fixed");
    let at = centre(&mut f, &cells);
    click(&mut f, at);
    check(&mut f, "click", "cells");
    let id = thing(&mut f, &a).id;
    let action = niri_ipc::Action::FocusWindow { id };
    f.niri_state()
        .do_action(action.into(), false, InputTime::now());
    f.niri_state().refresh_and_flush_clients();
    check(&mut f, "FocusWindow", "a");
}

#[test]
fn a_pair_and_its_end_ask_only_the_two() {
    let mut f = set_up();
    let wins = ["a", "b", "c", "d"].map(|title| open(&mut f, title));
    let [a, b, c, d] = &wins;
    f.press(&[SUPER, ONE + 1]);
    f.press(&[SUPER, ONE]);
    settle(&mut f, &wins.each_ref());

    f.press(&[SUPER, ENTER]);
    let new = wins.each_ref().map(|win| new_sizes(&mut f, win));
    assert_eq!(new, [vec![HALF], vec![HALF], vec![], vec![]]);
    settle(&mut f, &wins.each_ref());
    settle(&mut f, &wins.each_ref());

    // Undo: the one with the keys gets the middle back, and the one that goes home nothing.
    f.press(&[SUPER, ENTER]);
    assert_eq!(middle(&mut f), ["a"]);
    let new = wins.each_ref().map(|win| new_sizes(&mut f, win));
    assert_eq!(new, [vec![MIDDLE], vec![], vec![], vec![]]);
    settle(&mut f, &wins.each_ref());
    assert_eq!([a, b, c, d].map(|win| own(&mut f, win)), {
        [MIDDLE, HALF, MIDDLE, MIDDLE]
    });

    // It gets its size when it comes in the next time.
    f.press(&[SUPER, ONE + 1]);
    assert_eq!(new_sizes(&mut f, b), [MIDDLE]);
}

/// Without a real call the engine forgets at its next refresh that a window is shared, so this
/// goes without one.
#[test]
fn a_shared_window_is_not_resized_in_a_pair() {
    for (is_shared, size) in [(true, MIDDLE), (false, HALF)] {
        let mut f = set_up();
        let a = open(&mut f, "a");
        let b = open(&mut f, "b");
        f.press(&[SUPER, ONE + 1]);
        f.press(&[SUPER, ONE]);
        settle(&mut f, &[&a, &b]);
        with_mapped(&mut f, &b, |b| b.set_is_window_cast_target(is_shared));
        f.niri_state().refresh_field();

        for (key, is_down) in [(SUPER, true), (ENTER, true), (ENTER, false), (SUPER, false)] {
            f.key(key, is_down);
        }
        f.niri().layout.refresh(true);
        assert_eq!(middle(&mut f), ["a", "b"]);
        let asked = [&a, &b].map(|win| {
            let size = with_mapped(&mut f, win, |mapped| mapped.requested_size()).unwrap();
            (size.w, size.h)
        });
        assert_eq!(asked, [HALF, size]);

        // It is drawn smaller, inside its half.
        f.niri_complete_animations();
        let (a, b) = (drawn(&mut f, &a).rect, drawn(&mut f, &b));
        assert!(b.zoom < 1. && b.rect.size.w <= f64::from(HALF.0) + 0.5);
        assert!(b.rect.loc.x >= a.loc.x + a.size.w + EDGE - 1.);
        assert!(b.rect.loc.x + b.rect.size.w <= 1920. - EDGE);
    }
}

#[test]
fn a_program_that_never_answers_does_not_stop_the_other_one() {
    let mut f = set_up();
    let a = open(&mut f, "a");
    let b = open(&mut f, "b");
    f.press(&[SUPER, ONE + 1]);
    f.press(&[SUPER, ONE]);
    settle(&mut f, &[&a, &b]);

    // The pair is there at once, while neither has answered; then only a does.
    f.press(&[SUPER, ENTER]);
    wait(&mut f, 700);
    let half = |f: &mut Fixture, win| drawn(f, win).rect.size.w;
    assert!((half(&mut f, &a) - 736.).abs() < 1., "{}", half(&mut f, &a));
    settle(&mut f, &[&a]);
    wait(&mut f, 700);
    let (left, right) = (drawn(&mut f, &a), drawn(&mut f, &b));
    assert_eq!((left.zoom, left.rect.size.w), (1., 736.));
    assert!(right.zoom < 1. && right.rect.size.w <= 736.5);
    assert_eq!(own(&mut f, &b), MIDDLE);

    // It can still be sent home.
    f.press(&[SUPER, ENTER]);
    settle(&mut f, &[&a]);
    wait(&mut f, 700);
    assert_eq!(middle(&mut f), ["a"]);
    let place = drawn(&mut f, &b).rect;
    assert!(place.size.w <= 321. && place.loc.x > 1500., "{place:?}");
}

// The right one comes after closing.

#[test]
fn a_letter_right_after_the_closing_reaches_the_next_one() {
    let mut f = set_up();
    let (a, a_hears) = listener(&mut f, "a");
    let (b, b_hears) = listener(&mut f, "b");
    f.press(&[SUPER, ONE + 1]);
    let (_c, c_hears) = listener(&mut f, "c");
    f.press(&[A]);
    f.double_roundtrip(b.client);
    assert_eq!(b_hears.typed(), [A]);
    hush(&mut f, &a, &a_hears);

    // The engine reads the closing. Then comes one refresh, and right after it a key.
    window(&mut f, &b).attach_null();
    window(&mut f, &b).commit();
    f.client(b.client).connection.flush().unwrap();
    let server = &mut f.state.server;
    let no_time = Some(Duration::ZERO);
    server
        .event_loop
        .dispatch(no_time, &mut server.state)
        .unwrap();
    f.niri_state().refresh_and_flush_clients();
    f.key(A, true);
    f.key(A, false);
    f.niri_state().refresh_and_flush_clients();
    for win in [&a, &b] {
        f.double_roundtrip(win.client);
    }
    assert_eq!(a_hears.typed(), [A]);
    assert_eq!((b_hears.typed(), c_hears.typed()), (vec![], vec![]));
    assert_eq!((middle(&mut f), keys(&mut f)), {
        (vec!["a".into()], "a".into())
    });
}

/// A in the middle, Tab three times to D, close D: A.
#[test]
fn closing_in_the_middle_of_a_walk() {
    let mut f = set_up();
    let wins = ["d", "c", "b", "a"].map(|title| open(&mut f, title));
    for number in 0..4 {
        f.press(&[SUPER, ONE + number]);
    }
    assert_eq!(keys(&mut f), "a");
    f.key(SUPER, true);
    for title in ["b", "c", "d"] {
        f.press(&[TAB]);
        assert_eq!(keys(&mut f), title);
    }
    close(&mut f, &wins[0]);
    assert_eq!(keys(&mut f), "a");
    f.key(SUPER, false);
    f.niri_state().refresh_and_flush_clients();
    assert_eq!(keys(&mut f), "a");

    // In a pair the partner stays, whichever of the two is closed.
    for (closes, stays) in [("a", "b"), ("b", "a")] {
        let mut f = set_up();
        let wins = ["a", "b", "c"].map(|title| open(&mut f, title));
        for number in [2, 1, 0] {
            f.press(&[SUPER, ONE + number]);
        }
        f.press(&[SUPER, ENTER]);
        assert_eq!(middle(&mut f), ["a", "b"]);
        if closes == "b" {
            f.press(&[SUPER, TAB]);
            assert_eq!(keys(&mut f), "b");
        }
        let win = wins.iter().find(|win| win.title == closes).unwrap();
        close(&mut f, win);
        assert_eq!((middle(&mut f), keys(&mut f)), {
            (vec![stays.into()], stays.into())
        });
        // It has the middle for itself now.
        let win = wins.iter().find(|win| win.title == stays).unwrap();
        assert_eq!(asked(&mut f, win).last(), Some(&MIDDLE));
    }
}

/// What rests is closed: nothing in the middle changes.
#[test]
fn closing_something_at_rest_changes_nothing_in_the_middle() {
    let mut f = set_up();
    let (a, a_hears) = listener(&mut f, "a");
    let b = open(&mut f, "b");
    let c = open(&mut f, "c");
    settle(&mut f, &[&a, &b, &c]);
    hush(&mut f, &a, &a_hears);
    let before = thing(&mut f, &a);
    close(&mut f, &b);
    settle(&mut f, &[&c]);
    assert_eq!(new_sizes(&mut f, &a), []);
    assert_eq!(a_hears.heard(), []);
    assert_eq!(thing(&mut f, &a), before);
}

// Tab walks on.

#[test]
fn tab_waits_for_super_and_a_letter_ends_the_walk() {
    let mut f = set_up();
    let (c, c_hears) = listener(&mut f, "c");
    let (b, b_hears) = listener(&mut f, "b");
    let (a, a_hears) = listener(&mut f, "a");
    for number in 0..3 {
        f.press(&[SUPER, ONE + number]);
    }
    // Used last: a, before it b, before it c. One second later the walk goes on.
    f.key(SUPER, true);
    f.press(&[TAB]);
    assert_eq!(keys(&mut f), "b");
    wait(&mut f, 1000);
    f.press(&[TAB]);
    assert_eq!(keys(&mut f), "c");
    // The other way.
    f.press(&[SHIFT, TAB]);
    assert_eq!(keys(&mut f), "b");
    for (win, ears) in [(&a, &a_hears), (&b, &b_hears), (&c, &c_hears)] {
        hush(&mut f, win, ears);
    }

    // A letter, with Super still down: now b counts as used, and a was used before it.
    f.press(&[A]);
    f.double_roundtrip(b.client);
    assert_eq!(b_hears.typed(), [A]);
    f.press(&[TAB]);
    assert_eq!(keys(&mut f), "a");
    f.key(SUPER, false);
}

/// "In this Flare only."
#[test]
fn tab_stays_in_its_flare() {
    let mut f = set_up();
    open(&mut f, "a");
    open(&mut f, "b");
    f.press(&[SUPER, N]);
    open(&mut f, "c");
    assert_eq!(keys(&mut f), "c");
    f.press(&[SUPER, TAB]);
    assert_eq!(keys(&mut f), "c");
    let d = open(&mut f, "d");
    settle(&mut f, &[&d]);
    f.press(&[SUPER, TAB]);
    assert_eq!(keys(&mut f), "d");
    f.press(&[SUPER, TAB]);
    assert_eq!(keys(&mut f), "c");
}

// Who gets the keys: the six rules, one test for each.

fn app(name: &str) -> impl Fn(&Window) + '_ {
    move |window| window.xdg_toplevel.set_app_id(name.into())
}

/// Whether the window came into the middle with the keys. If not, nothing may have changed.
fn came_in(f: &mut Fixture, win: &Win, before: &str) -> bool {
    let (middle, keys) = (middle(f), keys(f));
    if keys == win.title {
        assert_eq!(middle, [win.title]);
        return true;
    }
    assert_eq!((middle, keys.as_str()), (vec![before.into()], before));
    false
}

#[test]
fn rule_1_the_window_rule_says_no() {
    let mut f = set_up();
    let p = f.add_client();
    let a = open_with(&mut f, p, "a", None, app("p"));
    // Even in the same program right after a click, and with a token of a start.
    let at = centre(&mut f, &a);
    click(&mut f, at);
    let pip = open_with(&mut f, p, "Picture-in-Picture", None, app("p"));
    assert!(!came_in(&mut f, &pip, "a"));
    open_with_token(&mut f, "Picture in picture", |_| ());
    assert_eq!((middle(&mut f), keys(&mut f)), {
        (vec!["a".into()], "a".into())
    });
}

#[test]
fn rule_2_an_empty_flare_takes_it() {
    let mut f = set_up();
    let a = open(&mut f, "a");
    assert_eq!((middle(&mut f), keys(&mut f)), {
        (vec!["a".into()], "a".into())
    });
    // Also when somebody has just typed elsewhere.
    f.press(&[A]);
    f.press(&[SUPER, N]);
    let b = open(&mut f, "b");
    assert!(came_in(&mut f, &b, ""));
    f.press(&[SUPER, PAGE_UP]);
    assert_eq!(keys(&mut f), a.title);
}

#[test]
fn rule_3_a_dialog_gets_them_if_its_window_has_them() {
    let mut f = set_up();
    let (a, a_hears) = listener(&mut f, "a");
    let b = open(&mut f, "b");
    settle(&mut f, &[&a, &b]);

    // Its window rests: the dialog is there, above it, and rests as well.
    let of_b = dialog(&mut f, &b, "of b");
    assert!(!came_in(&mut f, &of_b, "a"));
    settle(&mut f, &[]);
    let (small, its_window) = (drawn(&mut f, &of_b), drawn(&mut f, &b));
    assert!(small.zoom < 0.5);
    assert!(its_window.rect.contains(middle_of(small.rect)));

    // Its window has the keys. It gets them, long after the last key or click.
    wait(&mut f, 1100);
    hush(&mut f, &a, &a_hears);
    let of_a = dialog(&mut f, &a, "of a");
    assert_eq!((middle(&mut f), keys(&mut f)), {
        (vec!["a".into()], "of a".into())
    });
    // And back, as soon as it is closed.
    close(&mut f, &of_a);
    assert_eq!(keys(&mut f), "a");
}

#[test]
fn rule_4_a_token_counts_until_somebody_types() {
    for (typed, title) in [(false, "b"), (true, "a")] {
        let mut f = set_up();
        let (a, a_hears) = listener(&mut f, "a");
        open_with_token(&mut f, "b", |f| {
            if typed {
                f.press(&[A]);
            }
        });
        assert_eq!((middle(&mut f), keys(&mut f)), {
            (vec![title.into()], title.into())
        });
        f.press(&[A]);
        f.double_roundtrip(a.client);
        assert_eq!(a_hears.typed(), if typed { vec![A, A] } else { vec![] });
    }

    // A key with Super is typed into no program.
    let mut f = set_up();
    open(&mut f, "a");
    open(&mut f, "b");
    open_with_token(&mut f, "c", |f| f.press(&[SUPER, ONE + 1]));
    assert_eq!(keys(&mut f), "c");
}

#[test]
fn rule_5_the_same_program_within_a_second() {
    // Which keys, or else a click, how long ago, and whether the program is the same one. Who only
    // types has asked for nothing.
    for (pressed, ms, is_same, comes) in [
        (&[CTRL, N][..], 0, true, true),
        (&[], 0, true, true),
        (&[CTRL, N], 700, true, true),
        (&[CTRL, N], 1100, true, false),
        (&[], 1100, true, false),
        (&[A], 0, true, false),
        (&[ENTER], 0, true, false),
        (&[SHIFT, A], 0, true, false),
        (&[CTRL, N], 0, false, false),
        (&[], 0, false, false),
    ] {
        let mut f = set_up();
        let p = f.add_client();
        let a = open_with(&mut f, p, "a", None, app("p"));
        wait(&mut f, 300);
        if pressed.is_empty() {
            let at = centre(&mut f, &a);
            click(&mut f, at);
        } else {
            f.press(pressed);
        }
        wait(&mut f, ms);
        let (client, name) = if is_same {
            (p, "p")
        } else {
            (f.add_client(), "q")
        };
        let b = open_with(&mut f, client, "b", None, app(name));
        let case = (pressed, ms, is_same);
        assert_eq!(came_in(&mut f, &b, "a"), comes, "{case:?}");
        // "In place of the old one", not beside it.
        assert_eq!(middle(&mut f).len(), 1);
    }

    // Somebody goes on typing after the shortcut.
    let mut f = set_up();
    let a = open(&mut f, "a");
    f.press(&[CTRL, N]);
    f.press(&[A]);
    let b = open_with(&mut f, a.client, "b", None, |_| ());
    assert!(!came_in(&mut f, &b, "a"));

    // The same program rests, and somebody uses another one.
    let mut f = set_up();
    let p = f.add_client();
    open_with(&mut f, p, "a", None, app("p"));
    open(&mut f, "b");
    f.press(&[SUPER, ONE + 1]);
    f.press(&[CTRL, N]);
    let c = open_with(&mut f, p, "c", None, app("p"));
    assert!(!came_in(&mut f, &c, "b"));
}

/// A window from a helper that asks for a password: another program, no parent.
/// One has just used it, but the program rests by now.
#[test]
fn rule_5_counts_only_for_the_middle() {
    let mut f = set_up();
    let a = open(&mut f, "a");
    open(&mut f, "b");
    f.press(&[CTRL, N]);
    f.press(&[SUPER, ONE + 1]);
    open_with(&mut f, a.client, "a2", None, |_| ());
    assert_eq!((middle(&mut f), keys(&mut f)), {
        (vec!["b".into()], "b".into())
    });
}

#[test]
fn rule_6_everything_else_rests() {
    let mut f = set_up();
    let (a, a_hears) = listener(&mut f, "a");
    f.press(&[A]);
    let (password, hears) = listener(&mut f, "password");
    assert!(!came_in(&mut f, &password, "a"));
    let rest = thing(&mut f, &password);
    assert_eq!((rest.home.to_string(), rest.number), {
        ("right:1".into(), Some(2))
    });
    assert!(rest.zoom < 0.5);
    f.press(&[A]);
    for win in [&a, &password] {
        f.double_roundtrip(win.client);
    }
    assert_eq!((a_hears.typed(), hears.typed()), (vec![A, A], vec![]));
}

/// Somebody types all the time, and programs open windows in every way they know.
#[test]
fn whoever_types_loses_no_letter_to_a_new_window() {
    let mut f = set_up();
    let (a, a_hears) = listener(&mut f, "a");
    let b = open(&mut f, "b");
    let mut others = vec![];
    let mut typed = 0;
    let mut type_one = |f: &mut Fixture| {
        f.press(&[A]);
        typed += 1;
        typed
    };

    for (i, title) in ["1", "2", "3", "4", "5", "6"].into_iter().enumerate() {
        type_one(&mut f);
        let token = (i == 1).then(|| {
            let state = &mut f.niri().activation_state;
            let (token, data) = state.create_external_token(None);
            (token.clone(), data.clone())
        });

        let client = if i == 5 { b.client } else { f.add_client() };
        let ears = Ears::new(&mut f, client);
        type_one(&mut f);
        let parent = window(&mut f, &b).xdg_toplevel.clone();
        let win = f.client(client).create_window();
        let surface = win.surface.clone();
        win.set_title(title);
        match i {
            2 => win.set_fullscreen(None),
            3 => win.set_maximized(),
            4 => win.xdg_toplevel.set_app_id("polkit".into()),
            5 => win.set_parent(Some(&parent)),
            _ => (),
        }
        win.commit();
        f.double_roundtrip(client);
        type_one(&mut f);
        if let Some((token, data)) = token {
            let unmapped = f.niri().unmapped_windows.keys().next().unwrap().clone();
            f.niri_state().request_activation(token, data, unmapped);
        }
        let win = Win {
            client,
            surface,
            title,
        };
        answer_with(&mut f, &win, (i == 5).then_some((400, 200)));
        type_one(&mut f);
        f.niri_complete_animations();
        f.niri_state().refresh_and_flush_clients();
        type_one(&mut f);
        f.double_roundtrip(client);
        others.push((client, title, ears));
    }
    let typed = type_one(&mut f);

    f.double_roundtrip(a.client);
    assert_eq!(a_hears.typed().len(), typed);
    for (client, title, ears) in others {
        f.double_roundtrip(client);
        assert_eq!(ears.heard(), [], "window {title}");
    }
}

/// "A window that calls for itself later follows rule 4 or is only marked."
#[test]
fn a_window_that_calls_later() {
    for typed in [false, true] {
        let mut f = set_up();
        let a = open(&mut f, "a");
        let b = open(&mut f, "b");
        settle(&mut f, &[&a, &b]);
        let state = &mut f.niri().activation_state;
        let (token, data) = state.create_external_token(None);
        let (token, data) = (token.clone(), data.clone());
        if typed {
            f.press(&[A]);
        }
        let surface = with_mapped(&mut f, &b, |mapped| mapped.toplevel().wl_surface().clone());
        f.niri_state().request_activation(token, data, surface);
        f.niri_state().refresh_and_flush_clients();
        assert_eq!(came_in(&mut f, &b, "a"), !typed);
        assert_eq!(with_mapped(&mut f, &b, |b| b.is_urgent()), typed);
    }
}

/// A press beside the open Line closes it. The next one at the same place is for what is there.
#[test]
fn the_press_after_the_one_that_closed_the_line_counts() {
    let mut f = set_up();
    let (a, a_hears) = listener(&mut f, "a");
    settle(&mut f, &[&a]);
    let client = f.add_client();
    let line = f.client(client).create_layer(None, Layer::Overlay, "line");
    let surface = line.surface.clone();
    line.set_configure_props(LayerConfigureProps {
        size: Some((600, 400)),
        ..Default::default()
    });
    line.commit();
    f.roundtrip(client);
    let line = f.client(client).layer(&surface);
    line.attach_new_buffer();
    line.set_size(600, 400);
    line.ack_last_and_commit();
    f.double_roundtrip(client);

    f.point_at(960., 540.);
    hush(&mut f, &a, &a_hears);
    f.button(BUTTON_LEFT, true);
    f.client(client).layer(&surface).attach_null();
    f.client(client).layer(&surface).commit();
    f.double_roundtrip(client);
    f.button(BUTTON_LEFT, false);
    f.double_roundtrip(a.client);
    let heard = a_hears.heard();
    assert!(matches!(heard[..], [Heard::MouseOn(..)]), "{heard:?}");
    f.button(BUTTON_LEFT, true);
    f.double_roundtrip(a.client);
    assert_eq!(a_hears.heard(), [Heard::Button(BUTTON_LEFT, true)]);
}

// Programs cannot move or resize the field.

#[test]
fn a_pulled_header_bar_or_edge_moves_nothing() {
    let mut f = set_up();
    let (a, a_hears) = listener(&mut f, "a");
    let b = open(&mut f, "b");
    settle(&mut f, &[&a, &b]);
    let before = f.niri_state().field();

    for edge in [None, Some(ResizeEdge::BottomRight), Some(ResizeEdge::Left)] {
        hush(&mut f, &a, &a_hears);
        f.point_at(960., 40.);
        f.button(BUTTON_LEFT, true);
        f.double_roundtrip(a.client);
        assert!(a_hears.heard().contains(&Heard::Button(BUTTON_LEFT, true)));

        // What a program does when somebody pulls at it.
        let toplevel = window(&mut f, &a).xdg_toplevel.clone();
        match edge {
            None => toplevel._move(&a_hears.seat(), a_hears.serial()),
            Some(edge) => toplevel.resize(&a_hears.seat(), a_hears.serial(), edge),
        }
        f.double_roundtrip(a.client);
        for step in 1..=20 {
            f.point_at(960. + 15. * f64::from(step), 40. + 10. * f64::from(step));
        }
        wait(&mut f, 50);
        assert_eq!(f.niri_state().field(), before, "{edge:?}");
        assert_eq!(new_sizes(&mut f, &a), []);

        // "A tab strip or header bar stays what it is": the program goes on to hear the mouse.
        f.button(BUTTON_LEFT, false);
        f.double_roundtrip(a.client);
        let heard = a_hears.heard();
        assert!(heard.contains(&Heard::Mouse(960. + 300. - 368., 40. + 200. - 24.)));
        assert_eq!(heard.last(), Some(&Heard::Button(BUTTON_LEFT, false)));
        settle(&mut f, &[&a, &b]);
        assert_eq!(f.niri_state().field(), before, "{edge:?}");
        assert_eq!((middle(&mut f), keys(&mut f)), {
            (vec!["a".into()], "a".into())
        });
    }
}

/// The other ways of a program to be somewhere else or larger.
#[test]
fn programs_ask_in_vain() {
    let mut f = set_up();
    let p = f.add_client();
    let a = open_with(&mut f, p, "a", None, |_| ());
    let second = open_with(&mut f, p, "second", None, |_| ());
    let b = open(&mut f, "b");
    let wins = [&a, &second, &b];
    settle(&mut f, &wins);
    let before = f.niri_state().field();
    let check = |f: &mut Fixture, what: &str| {
        for win in wins {
            assert_eq!(new_sizes(f, win), [], "{what}: {}", win.title);
        }
        settle(f, &wins);
        assert_eq!(f.niri_state().field(), before, "{what}");
        assert_eq!((middle(f), keys(f)), (vec!["a".into()], "a".into()));
    };

    for win in [&a, &b] {
        // The place of its picture jumps, as when a header bar is taken away.
        window(&mut f, win).surface.offset(-200, 150);
        window(&mut f, win).commit();
        f.double_roundtrip(win.client);
        check(&mut f, "offset");
        // Maximized, long after it opened, and not any more.
        window(&mut f, win).set_maximized();
        f.double_roundtrip(win.client);
        assert!(!last_states(&mut f, win).contains(&xdg_toplevel::State::Maximized));
        check(&mut f, "maximized");
        window(&mut f, win).unset_maximized();
        f.double_roundtrip(win.client);
        check(&mut f, "not maximized");
        // Other limits for its size, which it keeps already.
        window(&mut f, win).xdg_toplevel.set_min_size(300, 200);
        window(&mut f, win).commit();
        f.double_roundtrip(win.client);
        check(&mut f, "limits");
    }

    // The second window names the first one as its parent, late. It has no home any more, and
    // the homes above it hold: a left:1, second right:1, b left:2.
    let parent = window(&mut f, &a).xdg_toplevel.clone();
    window(&mut f, &second).set_parent(Some(&parent));
    f.double_roundtrip(p);
    settle(&mut f, &wins);
    let id = |f: &mut Fixture, win| thing(f, win).id;
    let (a_id, b_id) = (id(&mut f, &a), id(&mut f, &b));
    assert_eq!(
        homes(&mut f),
        [(a_id, "left:1".into()), (b_id, "left:2".into())]
    );
    assert_eq!(middle(&mut f), ["a"]);
}

/// Screen sharing, a script or an old habit: niri's own words for sizes and places.
#[test]
fn words_for_sizes_and_places_do_nothing() {
    let mut f = set_up();
    let a = open(&mut f, "a");
    let b = open(&mut f, "b");
    settle(&mut f, &[&a, &b]);
    let before = f.niri_state().field();
    use niri_ipc::{Action, PositionChange, SizeChange};
    for win in [&a, &b] {
        let id = Some(thing(&mut f, win).id);
        let (x, y) = (PositionChange::SetFixed(3.), PositionChange::SetFixed(3.));
        for action in [
            Action::SetWindowWidth {
                id,
                change: SizeChange::SetProportion(50.),
            },
            Action::SetWindowHeight {
                id,
                change: SizeChange::AdjustFixed(-100),
            },
            Action::ResetWindowHeight { id },
            Action::SwitchPresetWindowWidth { id },
            Action::SwitchPresetWindowHeight { id },
            Action::SetColumnWidth {
                change: SizeChange::SetProportion(30.),
            },
            Action::ExpandColumnToAvailableWidth {},
            Action::MaximizeColumn {},
            Action::MaximizeWindowToEdges { id },
            Action::SetWindowMaximizedToEdges { id },
            Action::UnsetWindowMaximizedToEdges { id },
            Action::ToggleWindowFloating { id },
            Action::MoveWindowToTiling { id },
            Action::MoveFloatingWindow { id, x, y },
            Action::CenterWindow { id },
            Action::MoveColumnRight { focus: true },
            Action::MoveWindowDown { focus: true },
            Action::MoveColumnRight { focus: false },
            Action::MoveWindowDown { focus: false },
            Action::SwapWindowRight { focus: false },
            Action::ConsumeOrExpelWindowLeft { id },
            Action::ToggleColumnTabbedDisplay {},
            Action::FocusTiling {},
        ] {
            let name = format!("{action:?}");
            f.niri_state()
                .do_action(action.into(), false, InputTime::now());
            f.niri_state().refresh_and_flush_clients();
            for win in [&a, &b] {
                assert_eq!(new_sizes(&mut f, win), [], "{name}");
            }
            settle(&mut f, &[&a, &b]);
            assert_eq!(f.niri_state().field(), before, "{name}");
            assert_eq!(keys(&mut f), "a", "{name}");
        }
    }
}

// Dialogs.

#[test]
fn a_dialog_that_was_pushed_aside_stays_there() {
    let mut f = set_up();
    let (a, a_hears) = listener(&mut f, "a");
    let b = open(&mut f, "b");
    let first = dialog(&mut f, &a, "first");
    let second = dialog(&mut f, &a, "second");
    settle(&mut f, &[&a, &b]);

    // Centred on its window, the second one shifted by e.
    let near = |(x, y): (f64, f64), (to_x, to_y): (f64, f64)| {
        assert!(
            (x - to_x).abs() <= 0.5 && (y - to_y).abs() <= 0.5,
            "{x} {y}"
        );
    };
    near(offset(&mut f, &first, &a), (0., 0.));
    near(offset(&mut f, &second, &a), (EDGE, EDGE));

    // By its header: the program asks, and here it is allowed to.
    let (x, y) = middle_of(drawn(&mut f, &second).rect);
    f.point_at(x, y);
    f.button(BUTTON_LEFT, true);
    f.double_roundtrip(a.client);
    let toplevel = window(&mut f, &second).xdg_toplevel.clone();
    toplevel._move(&a_hears.seat(), a_hears.serial());
    f.double_roundtrip(a.client);
    for step in 1..=10 {
        f.point_at(x + 20. * f64::from(step), y - 7. * f64::from(step));
    }
    // It is under the hand while it is pulled.
    near(middle_of(drawn(&mut f, &second).rect), (x + 200., y - 70.));
    f.button(BUTTON_LEFT, false);
    settle(&mut f, &[&a, &b]);
    near(offset(&mut f, &second, &a), (EDGE + 200., EDGE - 70.));

    // With Super, anywhere on it.
    let (x, y) = middle_of(drawn(&mut f, &first).rect);
    f.key(SUPER, true);
    f.point_at(x - 150., y);
    f.button(BUTTON_LEFT, true);
    for step in 1..=10 {
        f.point_at(x - 150. - 30. * f64::from(step), y + 25. * f64::from(step));
    }
    f.button(BUTTON_LEFT, false);
    f.key(SUPER, false);
    settle(&mut f, &[&a, &b]);
    near(offset(&mut f, &first, &a), (-300., 250.));

    // Away: all of it is in the cell of the home, 320 wide at the most, and keeps its order.
    f.press(&[SUPER, ONE + 1]);
    settle(&mut f, &[&a, &b]);
    let cell = Rectangle::new((24., 24.).into(), Size::from((320.5, 992.5)));
    for win in [&a, &first, &second] {
        let rect = drawn(&mut f, win).rect;
        assert!(cell.contains_rect(rect), "{} {rect:?}", win.title);
    }

    // Back again: where it was.
    f.press(&[SUPER, ONE]);
    settle(&mut f, &[&a, &b]);
    near(offset(&mut f, &first, &a), (-300., 250.));
    near(offset(&mut f, &second, &a), (EDGE + 200., EDGE - 70.));
}

/// "At least 48 of it stays inside the screen", with the mouse, with keys and over IPC.
#[test]
fn a_dialog_cannot_be_lost() {
    let mut f = set_up();
    let a = open(&mut f, "a");
    let d = dialog(&mut f, &a, "d");
    settle(&mut f, &[&a]);
    let screen = Rectangle::from_size(Size::from((1920., 1080.)));
    let check = |f: &mut Fixture| {
        settle(f, &[]);
        let seen = drawn(f, &d).rect.intersection(screen).unwrap().size;
        assert!(seen.w >= 48. && seen.h >= 48., "{seen:?}");
        seen
    };

    // One key is 48.
    let before = offset(&mut f, &d, &a);
    f.press(&[SUPER, SHIFT, RIGHT]);
    f.press(&[SUPER, SHIFT, DOWN]);
    settle(&mut f, &[]);
    let after = offset(&mut f, &d, &a);
    assert_eq!((after.0 - before.0, after.1 - before.1), (48., 48.));
    for _ in 0..40 {
        f.press(&[SUPER, SHIFT, RIGHT]);
    }
    assert_eq!(check(&mut f).w, 48.);
    // Nothing is stored beyond the edge: one key brings it back by one step.
    f.press(&[SUPER, SHIFT, LEFT]);
    assert_eq!(check(&mut f).w, 96.);

    let (x, y) = middle_of(drawn(&mut f, &d).rect.intersection(screen).unwrap());
    f.key(SUPER, true);
    f.point_at(x, y);
    f.button(BUTTON_LEFT, true);
    for step in 1..=20 {
        let part = f64::from(step) / 20.;
        f.point_at(x + (1919. - x) * part, y + (1079. - y) * part);
    }
    f.button(BUTTON_LEFT, false);
    f.key(SUPER, false);
    check(&mut f);

    for (x, y) in [(-5000., -5000.), (5000., 5000.), (0., 0.)] {
        let what = What::Home;
        let to = Some(niri_ipc::field::To::Offset { x, y });
        let action = niri_config::Action::Field(what, None, to);
        f.niri_state().do_action(action, false, InputTime::now());
        f.niri_state().refresh_and_flush_clients();
        check(&mut f);
    }
    let (x, y) = offset(&mut f, &d, &a);
    assert!(x.abs() <= 0.5 && y.abs() <= 0.5);
}

// Fullscreen.

#[test]
fn a_dialog_above_fullscreen_changes_nothing_else() {
    let mut f = set_up();
    let (a, a_hears) = listener(&mut f, "a");
    let b = open(&mut f, "b");
    settle(&mut f, &[&a, &b]);
    let home_of_b = centre(&mut f, &b);
    f.press(&[SUPER, SHIFT, F]);
    settle(&mut f, &[&a, &b]);
    settle(&mut f, &[&a, &b]);
    assert!(is_fullscreen(&mut f, &a));
    assert_eq!(own(&mut f, &a), FULL);
    hush(&mut f, &a, &a_hears);

    let d = dialog(&mut f, &a, "d");
    settle(&mut f, &[&b]);
    assert!(is_fullscreen(&mut f, &a));
    assert_eq!((middle(&mut f), keys(&mut f)), {
        (vec!["a".into()], "d".into())
    });
    // Only the two are there: where b lives, one hits a.
    assert_eq!(under(&mut f, home_of_b), Some(("a".into(), true)));
    assert_eq!(under(&mut f, (960., 540.)), Some(("d".into(), true)));
    click(&mut f, home_of_b);
    assert_eq!((middle(&mut f), keys(&mut f)), {
        (vec!["a".into()], "a".into())
    });
    assert!(is_fullscreen(&mut f, &a));
    click(&mut f, (960., 540.));
    assert_eq!(keys(&mut f), "d");

    close(&mut f, &d);
    assert_eq!((middle(&mut f), keys(&mut f)), {
        (vec!["a".into()], "a".into())
    });
    assert!(is_fullscreen(&mut f, &a));
    assert_eq!(new_sizes(&mut f, &a), []);
    let states = window(&mut f, &a).configures_received.iter().skip(3);
    let state = xdg_toplevel::State::Fullscreen;
    assert!(states.last().unwrap().1.states.contains(&state));
    hush(&mut f, &a, &a_hears);
    f.press(&[A]);
    f.double_roundtrip(a.client);
    assert_eq!(a_hears.typed(), [A]);
}

#[test]
fn fullscreen_away_and_back_is_not_noticed_by_the_program() {
    let mut f = set_up();
    let a = open(&mut f, "a");
    let b = open(&mut f, "b");
    let c = open(&mut f, "c");
    let wins = [&a, &b, &c];
    settle(&mut f, &wins);
    window(&mut f, &a).set_fullscreen(None);
    settle(&mut f, &wins);
    settle(&mut f, &wins);
    assert!(is_fullscreen(&mut f, &a));
    let heard = window(&mut f, &a).configures_received.len();

    let homes_before = homes(&mut f);
    for way in [ONE + 1, TAB, ONE + 2, TAB] {
        f.press(&[SUPER, way]);
        assert_eq!(new_sizes(&mut f, &a), []);
        wait(&mut f, 700);
        settle(&mut f, &wins);
    }
    assert_eq!(keys(&mut f), "a");
    settle(&mut f, &wins);
    assert!(is_fullscreen(&mut f, &a));
    assert_eq!(homes(&mut f), homes_before);

    // Everything it heard meanwhile: the same size, and always "fullscreen".
    for (_, told) in &window(&mut f, &a).configures_received[heard..] {
        assert_eq!(told.size, FULL);
        assert!(told.states.contains(&xdg_toplevel::State::Fullscreen));
    }

    // At rest it is a thing like any other: in its cell, one click brings it.
    f.press(&[SUPER, ONE + 1]);
    settle(&mut f, &wins);
    let rect = drawn(&mut f, &a).rect;
    assert!(rect.size.w <= 320.5 && rect.loc.x == 24., "{rect:?}");
    wait(&mut f, 260);
    let at = centre(&mut f, &a);
    click(&mut f, at);
    assert_eq!(keys(&mut f), "a");
}

/// Two share the middle, and the one without the keys goes fullscreen by itself, as a player
/// does when its next film begins. Who works in the other one goes on, and sees what he does.
#[test]
fn a_partner_that_goes_fullscreen_covers_nobody() {
    let mut f = set_up();
    let wins = ["a", "b", "c"].map(|title| open(&mut f, title));
    f.press(&[SUPER, ONE + 1]);
    f.press(&[SUPER, ONE]);
    f.press(&[SUPER, ENTER]);
    settle(&mut f, &wins.each_ref());
    settle(&mut f, &wins.each_ref());
    assert_eq!((middle(&mut f), keys(&mut f)), {
        (vec!["a".into(), "b".into()], "a".into())
    });

    window(&mut f, &wins[1]).set_fullscreen(None);
    settle(&mut f, &wins.each_ref());
    settle(&mut f, &wins.each_ref());
    assert_eq!(keys(&mut f), "a");
    let rects = wins
        .each_ref()
        .map(|win| (win.title, drawn(&mut f, win).rect));
    for (i, (a, a_rect)) in rects.iter().enumerate() {
        for (b, b_rect) in &rects[i + 1..] {
            assert!(
                !a_rect.overlaps(*b_rect),
                "{a} {a_rect:?} and {b} {b_rect:?}"
            );
        }
    }
}

/// The program leaves fullscreen by itself while it rests.
#[test]
fn fullscreen_ends_at_rest() {
    let mut f = set_up();
    let a = open(&mut f, "a");
    let b = open(&mut f, "b");
    settle(&mut f, &[&a, &b]);
    f.press(&[SUPER, SHIFT, F]);
    settle(&mut f, &[&a, &b]);
    settle(&mut f, &[&a, &b]);
    f.press(&[SUPER, ONE + 1]);
    settle(&mut f, &[&a, &b]);

    window(&mut f, &a).unset_fullscreen();
    f.double_roundtrip(a.client);
    settle(&mut f, &[&a, &b]);
    assert_eq!((middle(&mut f), keys(&mut f)), {
        (vec!["b".into()], "b".into())
    });
    let state = xdg_toplevel::State::Fullscreen;
    assert!(!last_states(&mut f, &a).contains(&state));
    f.press(&[SUPER, ONE]);
    settle(&mut f, &[&a, &b]);
    settle(&mut f, &[&a, &b]);
    assert!(!is_fullscreen(&mut f, &a));
    assert_eq!(own(&mut f, &a), MIDDLE);
}

// A tap closes nothing.

#[test]
fn only_a_held_button_closes_and_only_what_is_under_it() {
    let mut f = set_up();
    let a = open(&mut f, "a");
    let b = open(&mut f, "b");
    settle(&mut f, &[&a, &b]);
    let closed = |f: &mut Fixture| {
        [&a, &b].map(|win| {
            f.double_roundtrip(win.client);
            window(f, win).close_requested
        })
    };

    let (x, y) = centre(&mut f, &b);
    f.key(SUPER, true);
    f.point_at(x, y);
    for ms in [100, 0, 400] {
        f.button(BUTTON_RIGHT, true);
        wait(&mut f, ms);
        f.button(BUTTON_RIGHT, false);
        wait(&mut f, 600);
        assert_eq!(closed(&mut f), [false, false], "{ms} ms");
    }
    f.button(BUTTON_RIGHT, true);
    wait(&mut f, 600);
    assert_eq!(closed(&mut f), [false, true]);
    f.button(BUTTON_RIGHT, false);
    f.key(SUPER, false);
    // Nobody was called by it.
    assert_eq!((middle(&mut f), keys(&mut f)), {
        (vec!["a".into()], "a".into())
    });

    // Without Super it is the program's.
    f.point_at(960., 540.);
    f.button(BUTTON_RIGHT, true);
    wait(&mut f, 700);
    f.button(BUTTON_RIGHT, false);
    assert!(!closed(&mut f)[0]);
}

// It comes to rest.

/// Random numbers, the same ones for each seed.
struct Dice(u64);

impl Dice {
    fn below(&mut self, end: usize) -> usize {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        (self.0 >> 16) as usize % end
    }
}

/// How often the engine wakes up in this time, although nobody does anything.
fn wakes(f: &mut Fixture, time: Duration) -> usize {
    let end = Instant::now() + time;
    let mut count = 0;
    loop {
        let rest = end.saturating_duration_since(Instant::now());
        if rest.is_zero() {
            return count;
        }
        let server = &mut f.state.server;
        server
            .event_loop
            .dispatch(Some(rest), &mut server.state)
            .unwrap();
        server.state.refresh_and_flush_clients();
        count += usize::from(Instant::now() < end);
    }
}

/// `FIELD_SEEDS=100..140` tries others. Each one takes about four seconds and many open files, so
/// only three run at the same time.
#[test]
fn it_settles_after_anything() {
    let seeds = std::env::var("FIELD_SEEDS").ok();
    let seeds = seeds.as_deref().unwrap_or("1..7").split_once("..").unwrap();
    let seeds = seeds.0.parse::<u64>().unwrap()..seeds.1.parse().unwrap();
    let threads = [0, 1, 2].map(|i| {
        let seeds = seeds.clone().skip(i).step_by(3);
        std::thread::spawn(move || {
            let run = |seed: &u64| std::panic::catch_unwind(|| settles_after(*seed)).is_err();
            seeds.filter(run).collect::<Vec<u64>>()
        })
    });
    let failed = threads.map(|thread| thread.join().unwrap()).concat();
    assert!(failed.is_empty(), "with the seeds {failed:?}, see above");
}

fn settles_after(seed: u64) {
    const TITLES: [&str; 7] = ["0", "1", "2", "3", "4", "5", "6"];
    let mut dice = Dice(seed.wrapping_mul(0x9E37_79B9_7F4A_7C15));
    let mut f = set_up();
    let mut wins: Vec<Win> = vec![];
    let mut done = vec![];
    for title in &TITLES[..3] {
        wins.push(open(&mut f, title));
    }

    for _ in 0..40 {
        let what = dice.below(28);
        let some = dice.below(wins.len());
        let win = wins[some].clone();
        let point = (dice.below(1920) as f64, dice.below(1080) as f64);
        done.push((what, some, point));
        match what {
            0 => f.press(&[SUPER, TAB]),
            1 => {
                f.key(SUPER, true);
                f.press(&[TAB]);
                f.press(&[TAB]);
                f.key(SUPER, false);
            }
            2 => f.press(&[SUPER, ONE + dice.below(4) as u32]),
            3 => f.press(&[SUPER, [LEFT, RIGHT, UP, DOWN][dice.below(4)]]),
            4 => f.press(&[SUPER, SHIFT, [LEFT, RIGHT, UP, DOWN][dice.below(4)]]),
            5 => f.press(&[SUPER, ENTER]),
            6 => f.press(&[SUPER, F]),
            7 => f.press(&[SUPER, SHIFT, F]),
            8 => window(&mut f, &win).set_fullscreen(None),
            9 => window(&mut f, &win).unset_fullscreen(),
            10 => f.press(&[SUPER, Z]),
            11 => f.press(&[[ENTER, ESCAPE, UP, DOWN][dice.below(4)]]),
            12 => click(&mut f, point),
            13 => {
                f.key(SUPER, true);
                f.point_at(point.0, point.1);
                let button = [BUTTON_MIDDLE, BUTTON_RIGHT][dice.below(2)];
                f.button(button, true);
                f.button(button, false);
                f.key(SUPER, false);
            }
            14 => {
                f.point_at(point.0, point.1);
                f.key(SUPER, true);
                f.button(BUTTON_LEFT, true);
                f.point_at(960., 540.);
                f.point_at(700., 300.);
                f.button(BUTTON_LEFT, false);
                f.key(SUPER, false);
            }
            15 | 16 => {
                let free = TITLES.iter().find(|t| wins.iter().all(|w| w.title != **t));
                if let Some(title) = free {
                    wins.push(match dice.below(3) {
                        0 => dialog(&mut f, &win, title),
                        1 => {
                            let client = f.add_client();
                            open_with(&mut f, client, title, None, app("foot"))
                        }
                        _ => open(&mut f, title),
                    });
                }
            }
            17 if wins.len() > 1 => {
                close(&mut f, &win);
                wins.remove(some);
            }
            18 => f.press(&[SUPER, [N, PAGE_UP, PAGE_DOWN, GRAVE][dice.below(4)]]),
            19 => f.press(&[SUPER, SHIFT, [PAGE_UP, PAGE_DOWN][dice.below(2)]]),
            20 => f.press(&[SUPER, R]),
            21 => {
                f.scroll(AxisSource::Finger, 0., 15.);
                // A touchpad says when the fingers are gone.
                f.scroll(AxisSource::Finger, 0., 0.);
            }
            22 => f.swipe(3, 40., 0.),
            23 => word(
                &mut f,
                [What::DeleteFlare, What::UndeleteFlare][dice.below(2)],
            ),
            24 => f.pinch(3, [0.6, 1.6][dice.below(2)], dice.below(2) == 0),
            25 | 26 => {
                f.niri_state().pause();
                let id = f
                    .niri()
                    .layout
                    .windows()
                    .nth(some)
                    .map(|(_, x)| x.id().get());
                let action = niri_config::Action::Field(What::Hold, id, None);
                f.niri_state().do_action(action, false, InputTime::now());
            }
            _ => wait(&mut f, dice.below(200) as u64),
        }
        f.double_roundtrip(win.client);
        // Most programs do what they are asked for, but not always at once.
        for win in wins.clone() {
            if dice.below(3) > 0 && !asked(&mut f, &win).is_empty() {
                answer(&mut f, &win);
            }
        }
    }

    // Without this her hold ends some seconds later.
    word(&mut f, What::LetGo);
    // And niri tells a window after three seconds that nobody sees it.
    let end = Instant::now() + Duration::from_secs(4);
    while Instant::now() < end {
        wait(&mut f, 20);
        for win in &wins {
            if !asked(&mut f, win).is_empty() {
                answer(&mut f, win);
            }
        }
    }

    // No spring, no frame.
    let before = f.niri_state().field();
    let output = f.niri_output(1);
    let niri = f.niri();
    niri.advance_animations();
    assert!(
        !niri.layout.are_animations_ongoing(Some(&output)),
        "{done:?}"
    );
    assert!(!before.moving, "{done:?}");
    let redraw = &niri.output_state[&output].redraw_state;
    assert!(matches!(redraw, RedrawState::Idle), "{redraw:?} {done:?}");

    // No timer: only niri's own one, which runs once a second.
    let wakes = wakes(&mut f, Duration::from_millis(1500));
    assert!(wakes <= 2, "it woke up {wakes} times, {done:?}");
    assert_eq!(f.niri_state().field(), before);
    let redraw = &f.niri().output_state[&output].redraw_state;
    assert!(matches!(redraw, RedrawState::Idle), "{redraw:?} {done:?}");

    // And nothing was lost: each window is in one Flare, each thing has one home.
    let windows = f.niri().layout.windows().count();
    assert_eq!(windows, wins.len(), "{done:?}");
    let mut ids: Vec<u64> = homes(&mut f).into_iter().map(|(id, _)| id).collect();
    let count = ids.len();
    ids.sort_unstable();
    ids.dedup();
    assert_eq!(ids.len(), count, "{done:?}");
}

// Double click does not press a button.

#[test]
fn a_double_click_on_a_thing_at_rest_does_not_reach_the_program() {
    let mut f = set_up();
    let (a, a_hears) = listener(&mut f, "a");
    let (b, b_hears) = listener(&mut f, "b");
    settle(&mut f, &[&a, &b]);

    // At rest it hears nothing: no pointer, no wheel, no click.
    let (x, y) = centre(&mut f, &b);
    f.point_at(x, y);
    f.scroll(AxisSource::Wheel, 0., 15.);
    f.double_roundtrip(b.client);
    assert_eq!(b_hears.heard(), []);
    let pointer = |f: &mut Fixture| f.niri().seat.get_pointer().unwrap().current_location();
    f.button(BUTTON_LEFT, true);
    f.button(BUTTON_LEFT, false);
    let start = Instant::now();
    assert_eq!(keys(&mut f), "b");
    // "We never move the pointer."
    assert_eq!((pointer(&mut f).x, pointer(&mut f).y), (x, y));

    // The second press of the double click, on it, on the one that leaves, wherever.
    while start.elapsed() < Duration::from_millis(200) {
        for win in [&a, &b] {
            let at = middle_of(drawn(&mut f, win).rect);
            click(&mut f, at);
        }
        click(&mut f, (x, y));
        wait(&mut f, 10);
    }
    let is_early = start.elapsed() < Duration::from_millis(245);
    assert!(is_early, "this machine is too slow for the test");
    for win in [&a, &b] {
        f.double_roundtrip(win.client);
    }
    let is_mouse = |heard: &Heard| matches!(heard, Heard::Button(..));
    for ears in [&a_hears, &b_hears] {
        let heard = ears.heard();
        assert!(!heard.iter().any(is_mouse), "{heard:?}");
    }
    // Nor did it call anybody back.
    assert_eq!((middle(&mut f), keys(&mut f)), {
        (vec!["b".into()], "b".into())
    });
}

/// After 250 ms the program gets its own point, although its window still glides.
#[test]
fn during_the_glide_the_program_hears_the_right_point() {
    let mut f = set_up();
    let (a, _) = listener(&mut f, "a");
    let (b, b_hears) = listener(&mut f, "b");
    settle(&mut f, &[&a, &b]);
    f.press(&[SUPER, ONE + 1]);
    let start = Instant::now();
    wait(&mut f, 251);

    let mut points = 0;
    while start.elapsed() < Duration::from_millis(480) {
        for (x, y) in [(700., 200.), (960., 540.), (1200., 900.)] {
            // Time goes on, so the window is somewhere between these two places.
            hush(&mut f, &b, &b_hears);
            let places = [false, true].map(|is_after| {
                if is_after {
                    f.point_at(x, y);
                }
                drawn(&mut f, &b)
            });
            f.double_roundtrip(b.client);
            let last = b_hears.heard().into_iter().rev().find_map(|heard| {
                let (Heard::MouseOn(_, x, y) | Heard::Mouse(x, y)) = heard else {
                    return None;
                };
                Some((x, y))
            });
            let last = last.expect("the program hears the mouse");
            let point = |place: Place, x: f64, y: f64| {
                let Place { rect, zoom } = place;
                ((x - rect.loc.x) / zoom, (y - rect.loc.y) / zoom)
            };
            let [one, two] = places.map(|place| point(place, x, y));
            let is_right = |v: f64, a: f64, b: f64| v >= a.min(b) - 0.5 && v <= a.max(b) + 0.5;
            assert!(
                is_right(last.0, one.0, two.0) && is_right(last.1, one.1, two.1),
                "{last:?} is not between {one:?} and {two:?}"
            );
            points += usize::from(places[1].zoom != 1.);
        }
    }
    assert!(points > 5, "it did not glide any more");
}

// More that the design says about package 1.

/// "From the first frame of a swap keys belong to the coming thing."
#[test]
fn keys_belong_to_the_coming_thing_at_once() {
    let mut f = set_up();
    let (a, a_hears) = listener(&mut f, "a");
    let (b, b_hears) = listener(&mut f, "b");
    f.press(&[A]);
    f.press(&[SUPER, ONE + 1]);
    f.press(&[W]);
    f.press(&[SUPER, TAB]);
    f.press(&[R]);
    for win in [&a, &b] {
        f.double_roundtrip(win.client);
    }
    // Super itself is a key like others for a program.
    let letters = |ears: &Ears| -> Vec<u32> {
        let keys = ears.typed().into_iter();
        keys.filter(|key| *key != SUPER).collect()
    };
    assert_eq!((letters(&a_hears), letters(&b_hears)), {
        (vec![A, R], vec![W])
    });
}

/// "A swap closes menus that hold the keyboard." In the middle they work.
#[test]
fn a_menu_opens_in_the_middle_and_a_swap_closes_it() {
    let mut f = set_up();
    let (a, a_hears) = listener(&mut f, "a");
    let b = open(&mut f, "b");
    settle(&mut f, &[&a, &b]);
    let corner = drawn(&mut f, &a).rect.loc;
    click(&mut f, (corner.x + 10., corner.y + 10.));
    f.double_roundtrip(a.client);
    let menu = a_hears.open_menu(&mut f, a.client, &a.surface);
    f.point_at(corner.x + 100., corner.y + 100.);
    f.double_roundtrip(a.client);
    let heard = a_hears.heard();
    let is_in_menu =
        |heard: &Heard| matches!(heard, Heard::MouseOn(surface, ..) if *surface == menu.surface);
    assert!(heard.iter().any(is_in_menu), "{heard:?}");

    f.press(&[SUPER, ONE + 1]);
    f.double_roundtrip(a.client);
    assert!(a_hears.heard().contains(&Heard::MenuGone));
    assert_eq!(keys(&mut f), "b");
}

/// Another size of the screen: "new middle size at once for the middle; resting things when they
/// next come in. Homes stay."
#[test]
fn a_new_screen_size_asks_only_the_middle() {
    let mut f = set_up();
    let wins = ["a", "b", "c"].map(|title| open(&mut f, title));
    settle(&mut f, &wins.each_ref());
    let before = homes(&mut f);

    let output = f.niri_output(1);
    let mode = smithay::output::Mode {
        size: Size::from((2560, 1440)),
        refresh: 60_000,
    };
    output.change_current_state(Some(mode), None, None, None);
    f.niri().output_resized(&output);
    f.niri_state().refresh_and_flush_clients();
    // W = 2560: F = floor8(min(0.62 W, 1440)), A = floor8(1440-28-58).
    let new = wins.each_ref().map(|win| new_sizes(&mut f, win));
    assert_eq!(new, [vec![(1440, 1352)], vec![], vec![]]);
    settle(&mut f, &wins.each_ref());
    assert_eq!(homes(&mut f), before);

    f.press(&[SUPER, ONE + 1]);
    assert_eq!(new_sizes(&mut f, &wins[1]), [(1440, 1352)]);
}

/// "Remembered per program. On from the start for terminals and our own pieces, off for all other
/// programs", and nothing happens before it has come to rest for 400 ms.
#[test]
fn only_terminals_are_read_at_rest() {
    let mut f = set_up();
    let mut wins = vec![];
    for (title, name) in [("t", "foot"), ("p", "astrid-piece"), ("b", "firefox")] {
        let client = f.add_client();
        wins.push(open_with(&mut f, client, title, None, app(name)));
    }
    let d = open(&mut f, "d");
    f.press(&[SUPER, ONE + 3]);
    let all = [&wins[0], &wins[1], &wins[2], &d];
    settle(&mut f, &all);
    wait(&mut f, 600);
    let sizes = [0, 1, 2].map(|i| new_sizes(&mut f, &wins[i]));
    assert_eq!(sizes, [vec![READ], vec![READ], vec![]]);
    settle(&mut f, &all);
    // min(1, 320/500, 268/419)
    let zoom = drawn(&mut f, &wins[0]).zoom;
    assert!((0.63..=0.65).contains(&zoom), "{zoom}");

    // In the middle it has the size of the middle again, asked for at the swap.
    f.press(&[SUPER, ONE]);
    assert_eq!(new_sizes(&mut f, &wins[0]), [MIDDLE]);
    settle(&mut f, &all);
    // A short visit elsewhere: no new size before it has rested.
    f.press(&[SUPER, TAB]);
    wait(&mut f, 300);
    f.press(&[SUPER, TAB]);
    settle(&mut f, &[]);
    assert_eq!(new_sizes(&mut f, &wins[0]), []);

    // Super+R in firefox: on, also for its next window.
    f.press(&[SUPER, ONE + 2]);
    f.press(&[SUPER, R]);
    settle(&mut f, &all);
    f.press(&[SUPER, ONE + 3]);
    settle(&mut f, &all);
    wait(&mut f, 600);
    assert_eq!(new_sizes(&mut f, &wins[2]), [READ]);
    let client = f.add_client();
    let next = open_with(&mut f, client, "next", None, app("firefox"));
    settle(&mut f, &[]);
    assert!(thing(&mut f, &next).read);
}

/// The event for the shell: never during a movement, `names` while Super is held.
#[test]
fn the_shell_hears_only_final_places() {
    let mut f = set_up();
    let wins = ["a", "b", "c"].map(|title| open(&mut f, title));
    settle(&mut f, &wins.each_ref());
    let mut events = vec![told(&mut f)];
    let mut watch = |f: &mut Fixture, ms: u64| {
        let end = Instant::now() + Duration::from_millis(ms);
        while Instant::now() < end {
            wait(f, 4);
            let event = told(f);
            if events.last() != Some(&event) {
                events.push(event);
            }
        }
    };

    // Two more swaps in the middle of the first one, then rest.
    f.press(&[SUPER, ONE + 1]);
    watch(&mut f, 80);
    f.press(&[SUPER, ONE + 2]);
    watch(&mut f, 80);
    f.press(&[SUPER, ONE]);
    watch(&mut f, 1000);
    f.key(SUPER, true);
    watch(&mut f, 500);
    f.key(SUPER, false);
    watch(&mut f, 100);

    let seen: Vec<_> = events
        .iter()
        .map(|event| (event.moving, event.names, event.flares[0].middle.clone()))
        .collect();
    let [a, b, c] = wins.each_ref().map(|win| vec![thing(&mut f, win).id]);
    assert_eq!(
        seen,
        [
            (false, false, a.clone()),
            (true, false, b),
            (true, false, c),
            (true, false, a.clone()),
            (false, false, a.clone()),
            (false, true, a.clone()),
            (false, false, a),
        ]
    );
    // Back where it began, all places are the same.
    assert_eq!(
        events.first().unwrap().flares,
        events.last().unwrap().flares
    );
}

/// Nothing else is drawn over a fullscreen window and its dialog. The colours tell.
#[test]
fn egl_fullscreen_shows_nothing_else() {
    let mut f = set_up();
    f.niri_state().backend.headless().add_renderer().unwrap();
    let a = open(&mut f, "a");
    let b = open(&mut f, "b");
    settle(&mut f, &[&a, &b]);
    window(&mut f, &a).set_fullscreen(None);
    settle(&mut f, &[&a, &b]);
    settle(&mut f, &[&a, &b]);
    let d = dialog(&mut f, &a, "d");
    let colors = [(&a, [0x30, 0x50, 0x70]), (&b, [0xF0; 3]), (&d, [0x70; 3])];
    for (win, color) in colors {
        window(&mut f, win).attach_color(color.map(|x: u32| x * 0x01010101), u32::MAX);
        window(&mut f, win).commit();
        f.double_roundtrip(win.client);
    }
    settle(&mut f, &[]);
    f.niri().queue_redraw_all();
    f.state.server.dispatch();
    let picture = f.niri_state().backend.headless().picture.clone();
    assert_eq!(picture.len(), 1920 * 1080 * 4);

    // The dialog and the lines around it may be there, everything else is the one window.
    let place = drawn(&mut f, &d).rect;
    let (mut others, mut in_dialog) = (0, 0);
    for (i, px) in picture.chunks_exact(4).enumerate() {
        let (x, y) = ((i % 1920) as f64, (i / 1920) as f64);
        let away = |v: f64, from: f64, len: f64| v < from - 12. || v > from + len + 12.;
        let is_outside = away(x, place.loc.x, place.size.w) || away(y, place.loc.y, place.size.h);
        if is_outside {
            others += usize::from(px[..3] != [0x30, 0x50, 0x70]);
        } else {
            in_dialog += usize::from(px[..3] == [0x70; 3]);
        }
    }
    assert_eq!(others, 0);
    assert!(in_dialog > 390 * 190, "{in_dialog}");
}

/// "A microphone, camera or screen in use always shows, and no program can hide that": the shell's
/// mark is in front, whoever came first, and the click on it is its own.
#[test]
fn egl_nothing_covers_the_mark() {
    for names in [["astrid-mark", "other"], ["other", "astrid-mark"]] {
        let mut f = set_up();
        f.niri_state().backend.headless().add_renderer().unwrap();
        let client = f.add_client();
        for name in names {
            let grey = if name == "other" { 0xF0 } else { 0x30 } * 0x01010101;
            let layer = f.client(client).create_layer(None, Layer::Overlay, name);
            let surface = layer.surface.clone();
            layer.set_configure_props(LayerConfigureProps {
                anchor: Some(Anchor::Bottom),
                size: Some((600, 40)),
                ..Default::default()
            });
            layer.commit();
            f.roundtrip(client);
            let layer = f.client(client).layer(&surface);
            let buffer =
                layer
                    .spbm
                    .create_u32_rgba_buffer(grey, grey, grey, u32::MAX, &layer.qh, ());
            surface.attach(Some(&buffer), 0, 0);
            surface.damage(0, 0, i32::MAX, i32::MAX);
            layer.set_size(600, 40);
            layer.ack_last_and_commit();
            f.double_roundtrip(client);
        }
        f.niri().queue_redraw_all();
        f.state.server.dispatch();
        let seen = f.niri_state().backend.headless().picture[(1060 * 1920 + 960) * 4];
        let hit = f.niri().contents_under((960., 1060.).into()).layer.unwrap();
        assert_eq!((seen, hit.namespace()), (0x30, "astrid-mark"));
    }
}

/// "400 ms after it came to rest": nothing else happens then, so the engine has to wake up by
/// itself.
#[test]
fn it_wakes_up_to_make_a_terminal_readable() {
    let mut f = set_up();
    let client = f.add_client();
    let term = open_with(&mut f, client, "t", None, app("foot"));
    let b = open(&mut f, "b");
    f.press(&[SUPER, ONE]);
    settle(&mut f, &[&term, &b]);
    f.press(&[SUPER, ONE + 1]);
    f.niri_complete_animations();
    f.niri_state().refresh_and_flush_clients();

    let start = Instant::now();
    let after = loop {
        let server = &mut f.state.server;
        let rest = Duration::from_millis(900).saturating_sub(start.elapsed());
        assert!(!rest.is_zero(), "nobody woke up");
        server
            .event_loop
            .dispatch(Some(rest), &mut server.state)
            .unwrap();
        if start.elapsed() < Duration::from_millis(900) {
            server.state.refresh_and_flush_clients();
        }
        let asked = with_mapped(&mut f, &term, |mapped| mapped.requested_size());
        if asked == Some(READ.into()) {
            break start.elapsed();
        }
    };
    let is_right = (380..500).contains(&after.as_millis());
    assert!(is_right, "after {after:?}");
}

/// "Over IPC one `tab` is a whole step": the next one goes back.
#[test]
fn a_tab_from_a_program_is_a_whole_step() {
    let mut f = set_up();
    let wins = ["a", "b", "c"].map(|title| open(&mut f, title));
    settle(&mut f, &wins.each_ref());
    for number in [1, 2] {
        f.press(&[SUPER, ONE + number]);
    }
    for title in ["b", "c", "b"] {
        word(&mut f, What::Tab);
        assert_eq!(middle(&mut f), [title]);
    }
}

/// The keyboard is in a panel, as in the Line. "From the first frame of a swap keys belong to the
/// coming thing."
#[test]
fn a_swap_takes_the_keys_from_a_panel() {
    let mut f = set_up();
    let wins = ["a", "b"].map(|title| open(&mut f, title));
    settle(&mut f, &wins.each_ref());

    let client = f.add_client();
    let layer = f.client(client).create_layer(None, Layer::Top, "");
    let surface = layer.surface.clone();
    layer.set_configure_props(LayerConfigureProps {
        anchor: Some(Anchor::Bottom),
        size: Some((600, 40)),
        kb_interactivity: Some(KeyboardInteractivity::OnDemand),
        ..Default::default()
    });
    layer.commit();
    f.roundtrip(client);
    let layer = f.client(client).layer(&surface);
    layer.attach_new_buffer();
    layer.set_size(600, 40);
    layer.ack_last_and_commit();
    f.double_roundtrip(client);

    click(&mut f, (960., 1060.));
    let focus = |f: &mut Fixture| f.niri().keyboard_focus.clone();
    assert!(matches!(focus(&mut f), KeyboardFocus::LayerShell { .. }));
    f.press(&[SUPER, ONE]);
    assert!(matches!(focus(&mut f), KeyboardFocus::Layout { .. }));
    assert_eq!((middle(&mut f), keys(&mut f)), {
        (vec!["a".into()], "a".into())
    });
}

/// The same as a person sees it: a dialog that is fullscreen, called while its window is, too.
#[test]
fn a_fullscreen_dialog_is_seen_when_it_is_called() {
    let mut f = set_up();
    let a = open(&mut f, "a");
    let d = dialog(&mut f, &a, "d");
    let wins = [&a, &d];
    for win in [&d, &a] {
        if win.title == "a" {
            f.press(&[SUPER, ONE]);
            settle(&mut f, &wins);
        }
        window(&mut f, win).set_fullscreen(None);
        settle(&mut f, &wins);
        settle(&mut f, &wins);
        assert!(is_fullscreen(&mut f, win), "{}", win.title);
    }
    assert_eq!(keys(&mut f), "a");

    f.press(&[SUPER, TAB]);
    assert_eq!((middle(&mut f), keys(&mut f)), {
        (vec!["d".into()], "d".into())
    });
    // Nearly there, and there: the pointer finds what one sees.
    let seen = [300, 400].map(|ms| {
        wait(&mut f, ms);
        under(&mut f, (960., 540.)).unwrap().0
    });
    assert_eq!(seen, ["d", "d"]);
}

/// Hands can be faster than the engine.
#[test]
fn two_tabs_before_one_refresh() {
    let mut f = set_up();
    let wins = ["a", "b", "c"].map(|title| open(&mut f, title));
    for number in [1, 2] {
        f.press(&[SUPER, ONE + number]);
    }
    settle(&mut f, &wins.each_ref());
    // Used last: c, b, a.
    f.key(SUPER, true);
    for _ in 0..2 {
        f.key(TAB, true);
        f.key(TAB, false);
    }
    f.key(SUPER, false);
    f.niri_state().refresh_and_flush_clients();
    assert_eq!((middle(&mut f), keys(&mut f)), {
        (vec!["a".into()], "a".into())
    });
}

/// The socket that every program may talk to.
pub(super) fn socket(f: &mut Fixture, name: &str) -> UnixStream {
    let event_loop = f.niri().event_loop.clone();
    let server = IpcServer::start(&event_loop, Some(OsStr::new(name))).unwrap();
    let stream = UnixStream::connect(server.socket_path.as_ref().unwrap()).unwrap();
    f.niri().ipc_server = Some(server);
    // niri says this once at its start, and counts on it.
    f.niri_state().ipc_keyboard_layouts_changed();
    stream.set_nonblocking(true).unwrap();
    stream
}

/// The socket of the shell. Says how many events with this word came in so many ms.
pub(super) fn listen(f: &mut Fixture, name: &str) -> impl FnMut(&mut Fixture, &str, u64) -> usize {
    let mut stream = socket(f, name);
    stream.write_all(b"\"EventStream\"\n").unwrap();
    move |f, word, ms| {
        wait(f, ms);
        let mut text = vec![];
        let end = stream.read_to_end(&mut text).unwrap_err();
        assert_eq!(end.kind(), ErrorKind::WouldBlock);
        let text = String::from_utf8(text).unwrap();
        text.lines().filter(|line| line.contains(word)).count()
    }
}

/// What the shell gets on its socket: first the present state, then each change once.
#[test]
fn the_shell_gets_each_change_once() {
    let mut f = set_up();
    let wins = ["a", "b"].map(|title| open(&mut f, title));
    settle(&mut f, &wins.each_ref());

    let mut hear = listen(&mut f, "field-test");
    assert_eq!(hear(&mut f, "FieldChanged", 100), 1);
    assert_eq!(hear(&mut f, "FieldChanged", 300), 0);
    // The new places, and the end of the movement.
    f.press(&[SUPER, ONE + 1]);
    assert_eq!(hear(&mut f, "FieldChanged", 300), 1);
    assert_eq!(hear(&mut f, "FieldChanged", 700), 1);
    assert_eq!(hear(&mut f, "FieldChanged", 300), 0);

    // Somebody takes pictures of the screen: "at most once a second".
    let who = with_mapped(&mut f, &wins[0], |mapped| {
        get_credentials_for_surface(mapped.toplevel().wl_surface())
    });
    for _ in 0..5 {
        f.niri_state().screen_taken(who);
    }
    assert_eq!(hear(&mut f, "ScreenTaken", 1100), 1);
    f.niri_state().screen_taken(who);
    assert_eq!(hear(&mut f, "ScreenTaken", 100), 1);
}
