//! What an engineer is called for at night: odd screens and windows, screens that are pulled out in
//! the middle of something, and an engine that never comes to rest.

use smithay::reexports::wayland_protocols::ext::session_lock::v1::client::ext_session_lock_manager_v1::ExtSessionLockManagerV1;
use smithay::reexports::wayland_protocols::ext::session_lock::v1::client::ext_session_lock_v1::ExtSessionLockV1;
use wayland_client::protocol::wl_registry::WlRegistry;
use wayland_client::{Connection, Dispatch, Proxy, QueueHandle};

use super::*;
use crate::niri::LockState;
use crate::tests::client::State;
use crate::tests::field::drawn::paint::{text, Painter};
use crate::tests::field::drawn::{check_elements, frame, pixels, stage};
use crate::tests::field::far::flares;
use crate::tests::field::hand::{hold, scene, Her};
use crate::tests::field::program::Heard;

/// What the lock says does not matter here.
struct Deaf;

impl<P: Proxy> Dispatch<P, Deaf> for State {
    fn event(_: &mut Self, _: &P, _: P::Event, _: &Deaf, _: &Connection, _: &QueueHandle<Self>) {}
}

/// Somebody comes back to a Flare whose pictures have to be made again, one for each frame, and only
/// the first frame is drawn.
fn come_back(f: &mut Fixture) {
    word(f, What::NewFlare);
    settle(f, &[]);
    // Not by a key: on the way to the lock it does nothing any more.
    let action = niri_config::Action::FocusWorkspaceUp(false);
    f.niri_state().do_action(action, false, InputTime::now());
    settle(f, &[]);
    // This backend does not ask for the next frame of a movement by itself.
    f.niri().queue_redraw_all();
    f.niri_state().refresh_and_flush_clients();
    assert!(f.niri().layout.tend_pictures());
}

/// A program asks for the lock, and does not draw anything.
pub(super) fn begin_lock(f: &mut Fixture) -> (ClientId, ExtSessionLockV1) {
    let id = f.add_client();
    let client = f.client(id);
    let mut globals = client.state.globals.iter();
    let wanted = ExtSessionLockManagerV1::interface().name;
    let name = globals.find(|x| x.interface == wanted).unwrap().name;
    let registry: WlRegistry = client.display.get_registry(&client.qh, Deaf);
    let manager: ExtSessionLockManagerV1 = registry.bind(name, 1, &client.qh, Deaf);
    let lock = manager.lock(&client.qh, Deaf);
    f.double_roundtrip(id);
    (id, lock)
}

/// Locks the screen while pictures are still being made.
fn lock(f: &mut Fixture) {
    // It lives as long as its program, and that as long as the test.
    begin_lock(f);
    // The engine waits a second for the pictures of the lock.
    while matches!(f.niri().lock_state, LockState::WaitingForSurfaces { .. }) {
        come_back(f);
        // Its clock.
        f.state.server.dispatch();
    }
}

fn screenshot(f: &mut Fixture) {
    let action = niri_config::Action::Screenshot(false, true, None);
    f.niri_state().do_action(action, false, InputTime::now());
}

/// How often the screen is drawn while nobody does anything.
pub(super) fn frames(f: &mut Fixture, ms: u64) -> u32 {
    let output = f.niri_output(1);
    let count = |f: &mut Fixture| f.niri().output_state[&output].frame_callback_sequence;
    let before = count(f);
    let end = std::time::Instant::now() + Duration::from_millis(ms);
    while std::time::Instant::now() < end {
        f.state.server.dispatch();
        std::thread::sleep(Duration::from_millis(1));
    }
    count(f).wrapping_sub(before)
}

/// Six things with pictures of their own, seen from near.
fn six(f: &mut Fixture) -> Vec<Win> {
    let wins = ["a", "b", "c", "d", "e", "f"].map(|title| open(f, title));
    settle(f, &wins.each_ref());
    for (i, win) in wins.iter().enumerate() {
        let (w, h) = pixels(f, win);
        let mut painter = Painter::new(f, win);
        painter.add(f, (w, h), &text((w, h), 13., i * 9));
        painter.show(f, (0, 0, w, h));
        f.double_roundtrip(win.client);
    }
    settle(f, &wins.each_ref());
    wins.into()
}

/// "At rest: no spring running and no program drawing: no frame", also behind the lock.
#[test]
fn egl_nothing_is_drawn_for_ever() {
    type Hide = fn(&mut Fixture, &[Win]);
    let hide: [(&str, Hide); 7] = [
        ("nothing", |_, _| ()),
        ("lock", |f, _| lock(f)),
        ("fullscreen without a way", |f, wins| {
            // One of them has the size of the screen and rests.
            window(f, &wins[1]).set_fullscreen(None);
            word(f, What::Home2);
            settle(f, &wins.iter().collect::<Vec<_>>());
            // The ones above it get their pictures first.
            for what in [What::Home3, What::Home4, What::Home1] {
                word(f, what);
                settle(f, &wins.iter().collect::<Vec<_>>());
            }
            come_back(f);
            // Called again, with the animations off.
            word(f, What::Home2);
            settle(f, &[]);
        }),
        ("world", |f, _| {
            word(f, What::Further);
            word(f, What::Further);
        }),
        ("empty Flare", |f, _| word(f, What::NewFlare)),
        ("screenshot", |f, _| screenshot(f)),
        ("screenshot of the way", |f, _| {
            come_back(f);
            screenshot(f);
        }),
    ];
    let mut wrong = vec![];
    for (name, hide) in hide {
        let mut f = stage((1920, 1200), 1.5, "");
        let wins = six(&mut f);
        hide(&mut f, &wins);
        // Everything has had time enough to come to rest.
        wait(&mut f, 1500);
        let count = frames(&mut f, 500);
        assert_eq!(f.niri().is_locked(), name == "lock");
        assert_eq!(
            f.niri().screenshot_ui.is_open(),
            name.starts_with("screenshot")
        );
        let is_late = f.niri().layout.tend_pictures();
        println!("{name}: {count} frames in half a second, late pictures: {is_late}");
        if count > 5 {
            wrong.push(name);
        }
    }
    assert!(wrong.is_empty(), "{wrong:?} for ever");
}

/// The world is dark, so no button does anything to a thing that is there.
#[test]
fn nobody_closes_what_is_not_seen() {
    let mut f = set_up();
    let (a, b) = (open(&mut f, "a"), open(&mut f, "b"));
    settle(&mut f, &[&a, &b]);
    word(&mut f, What::Further);
    word(&mut f, What::Further);
    settle(&mut f, &[]);
    let layout = &f.niri().layout;
    let zoom = layout.overview_zoom();
    let field = f.niri_state().field();
    let (flare, middle) = (&field.flares[0], field.flares[0].middle.clone());
    let rests = flare
        .things
        .iter()
        .find(|thing| !middle.contains(&thing.id));
    let (rect, at) = (flare.rect, rests.unwrap().rect);
    let to = |loc: f64, len: f64, corner: f64| corner + (loc + len / 2.) * zoom;
    f.point_at(to(at.x, at.width, rect.x), to(at.y, at.height, rect.y));
    f.key(SUPER, true);
    f.button(BUTTON_MIDDLE, true);
    f.button(BUTTON_MIDDLE, false);
    f.niri_state().refresh_and_flush_clients();
    let is_paired = f.niri_state().field().flares[0].middle != middle;
    f.button(BUTTON_RIGHT, true);
    wait(&mut f, 700);
    f.button(BUTTON_RIGHT, false);
    f.key(SUPER, false);
    let closed = [&a, &b].map(|win| shall_close(&mut f, win));
    assert_eq!((is_paired, closed), (false, [false; 2]));
}

/// Each word, near and from afar, one after the other.
fn all_words(f: &mut Fixture) {
    let words = "?".parse::<What>().unwrap_err().to_string();
    let words: Vec<_> = words.split('`').skip(3).step_by(2).collect();
    for distance in 0..=2 {
        f.niri().layout.go_to_distance(distance);
        for word in &words {
            let what: What = word.parse().unwrap();
            if what != What::Stop {
                super::word(f, what);
            }
            f.niri().layout.check();
        }
    }
    word(f, What::UndeleteFlare);
}

/// Screens of any size and scale, from a sliver to a wall.
#[test]
fn odd_screens() {
    for size in [
        (1, 1),
        (3, 2),
        (40, 30),
        (320, 200),
        (16_000, 90),
        (70, 9000),
        (16_384, 16_384),
    ] {
        for scale in [0.1, 0.5, 1., 1.05, 3.3, 10.] {
            println!("{size:?} at {scale}");
            let (mut f, wins) = flares(size, scale, &[1, 3]);
            let wins: Vec<_> = wins.iter().flatten().collect();
            for win in &wins {
                // Answered already.
                asked(&mut f, win);
            }
            all_words(&mut f);
            settle(&mut f, &wins);
            for (x, y) in [(0., 0.), (0.5, 0.5), (9000., 9000.)] {
                f.point_at(x, y);
                f.key(SUPER, true);
                f.button(BUTTON_LEFT, true);
                f.point_at(x + 30., y + 30.);
                f.button(BUTTON_LEFT, false);
                f.key(SUPER, false);
            }
            assert_eq!(f.niri().layout.windows().count(), 4);
        }
    }
}

/// Programs of any size, with dialogs, drawn at all distances and carried around.
#[test]
fn egl_odd_windows() {
    for scale in [1., 1.25, 2.] {
        for size in [(1, 1), (2, 1), (1, 3000), (9000, 1), (3, 3), (60_000, 40)] {
            println!("{size:?} at {scale}");
            let mut f = stage((1280, 800), scale, "");
            let wins: Vec<_> = ["a", "b", "c", "d"]
                .iter()
                .enumerate()
                .map(|(i, title)| {
                    let client = f.add_client();
                    open_with(&mut f, client, title, (i > 0).then_some(size), |_| ())
                })
                .collect();
            let parent = window(&mut f, &wins[1]).xdg_toplevel.clone();
            open_with(&mut f, wins[1].client, "dialog", Some(size), |window| {
                window.set_parent(Some(&parent));
            });
            for what in [
                What::Pair,
                What::Home2,
                What::Wide,
                What::Home3,
                What::Read,
                What::Tab,
                What::Further,
                What::Further,
                What::Back,
                What::ToRight,
                What::Home2,
            ] {
                word(&mut f, what);
                for _ in 0..3 {
                    check_elements(&mut f);
                    frame(&mut f);
                    wait(&mut f, 5);
                }
            }
            for win in &wins {
                let (x, y) = centre(&mut f, win);
                f.key(SUPER, true);
                f.point_at(x, y);
                f.button(BUTTON_LEFT, true);
                for i in 0..4 {
                    f.point_at(x + 20. * f64::from(i), y + 9.);
                    check_elements(&mut f);
                    frame(&mut f);
                }
                f.button(BUTTON_LEFT, false);
                f.key(SUPER, false);
            }
            f.niri().layout.check();
            assert_eq!(f.niri().layout.windows().count(), 5);
        }
    }
}

/// What a broken touchpad could say.
#[test]
fn odd_fingers() {
    let (mut f, _) = flares((1920, 1080), 1., &[2, 1]);
    let odd = [
        0.,
        -1.,
        f64::NAN,
        f64::INFINITY,
        f64::NEG_INFINITY,
        1e300,
        1e-300,
        1.,
    ];
    for (i, scale) in odd.into_iter().enumerate() {
        println!("scale {scale}");
        for fingers in [2, 3] {
            f.pinch_to(fingers, scale);
            if i % 2 == 0 {
                // The next one begins without an end.
                f.lift(i % 4 == 0);
            }
            f.niri_state().refresh_and_flush_clients();
            f.niri().advance_animations();
            f.niri().layout.check();
            for flare in f.niri_state().field().flares {
                let rect = flare.rect;
                let all = [rect.x, rect.y, rect.width, rect.height];
                assert!(all.iter().all(|x| x.is_finite()), "{scale} {all:?}");
            }
        }
    }
    f.lift(false);
    f.lift(true);
    wait(&mut f, 800);
    let zoom = f.niri().layout.overview_zoom();
    assert!(zoom.is_finite() && zoom > 0., "{zoom}");
    // And it still does what it is told.
    word(&mut f, What::Further);
    f.niri().layout.go_to_distance(0);
    f.niri_complete_animations();
    assert_eq!(f.niri().layout.overview_zoom(), 1.);
    assert!(!f.niri().layout.is_field_moving());
}

/// The screen goes in the middle of a deed, all of them for a while, and comes back.
#[test]
fn no_screen_in_the_middle_of_a_deed() {
    let deeds: [(&str, fn(&mut Fixture)); 7] = [
        ("pinch", |f| f.pinch_to(3, 0.7)),
        ("glide", |f| {
            word(f, What::Tab);
            wait(f, 40);
        }),
        ("carry", |f| {
            f.key(SUPER, true);
            f.point_at(960., 500.);
            f.button(BUTTON_LEFT, true);
            f.point_at(700., 520.);
        }),
        ("carry from afar", |f| {
            word(f, What::Further);
            settle(f, &[]);
            let rect = f.niri_state().field().flares[0].rect;
            f.point_at(rect.x + rect.width / 2., rect.y + rect.height / 2.);
            f.button(BUTTON_LEFT, true);
            f.point_at(rect.x + rect.width / 2. + 70., rect.y + rect.height / 2.);
        }),
        ("delete", |f| word(f, What::DeleteFlare)),
        ("held button", |f| {
            f.key(SUPER, true);
            f.point_at(960., 500.);
            f.button(BUTTON_RIGHT, true);
        }),
        ("fullscreen", |f| {
            f.press(&[SUPER, SHIFT, F]);
        }),
    ];
    for (name, deed) in deeds {
        for second in [false, true] {
            let (mut f, wins) = flares((1920, 1080), 1., &[2, 3]);
            if second {
                f.add_output(2, (1280, 1024));
                f.niri_focus_output(1);
            }
            let wins: Vec<_> = wins.iter().flatten().collect();
            settle(&mut f, &wins);
            wait(&mut f, 260);
            deed(&mut f);
            for output in (1..=1 + u8::from(second)).rev() {
                let output = f.niri_output(output);
                f.niri().remove_output(&output);
                f.niri_state().refresh_and_flush_clients();
            }
            f.point_at(3., 3.);
            f.button(BUTTON_LEFT, false);
            f.button(BUTTON_RIGHT, false);
            f.key(SUPER, false);
            f.lift(false);
            all_words(&mut f);
            wait(&mut f, 50);
            f.add_output(1, (1920, 1080));
            if second {
                f.add_output(2, (1280, 1024));
            }
            f.niri_state().refresh_and_flush_clients();
            word(&mut f, What::Back);
            settle(&mut f, &wins);
            assert_eq!(f.niri().layout.windows().count(), 5, "{name}");
            f.niri().layout.check();
            // Nothing is in a hand any more, and nothing waits.
            assert!(in_a_hand(&mut f).is_empty(), "{name}");
            wait(&mut f, 600);
            assert!(!f.niri().layout.is_field_moving(), "{name}");
            for win in &wins {
                assert!(!shall_close(&mut f, win), "{name}: {}", win.title);
            }
            f.press(&[SUPER, Z]);
            assert_eq!(f.niri_state().field().distance, 1, "{name}");
        }
    }
}

/// A deleted Flare whose screen is pulled out: its time of 10 s must not end in lost windows, nor
/// in a Flare that is hidden for ever.
#[test]
fn a_deleted_flare_loses_its_screen() {
    for all_at_once in [false, true] {
        let (mut f, wins) = flares((1920, 1080), 1., &[2, 1]);
        f.add_output(2, (1280, 1024));
        f.niri_focus_output(1);
        let wins: Vec<_> = wins.iter().flatten().collect();
        word(&mut f, What::DeleteFlare);
        if all_at_once {
            let output = f.niri_output(2);
            f.niri().remove_output(&output);
        }
        let output = f.niri_output(1);
        f.niri().remove_output(&output);
        f.niri_state().refresh_and_flush_clients();
        wait(&mut f, 300);
        f.add_output(1, (1920, 1080));
        wait(&mut f, 50);
        for win in &wins {
            assert!(!shall_close(&mut f, win));
        }
        let hidden = |f: &mut Fixture| f.niri_state().field().flares.iter().any(|x| x.deleted);
        let was_hidden = hidden(&mut f);
        wait(&mut f, 11_000);
        assert_eq!(f.niri().layout.windows().count(), 3);
        let mut closed = vec![];
        for win in &wins {
            if shall_close(&mut f, win) {
                closed.push(win.title);
            }
        }
        println!("all at once {all_at_once}: hidden {was_hidden}, asked to close {closed:?}");
        // Either it ends as said, or somebody sees it again, and then nobody closes it.
        assert_eq!(closed, if was_hidden { vec!["c"] } else { vec![] });
        assert!(was_hidden || !hidden(&mut f));
    }
}

/// Her program is killed while it holds a button down. It is let go at once.
#[test]
fn her_mouse_dies_with_a_button_down() {
    let (mut f, [a, ..], ears, _) = scene();
    let before = f.state.clients.len();
    let her = Her::new(&mut f);
    assert!(hold(&mut f, &a));
    let at = centre(&mut f, &a);
    her.point_at(&mut f, at);
    her.button(&mut f, true);
    f.state.clients.truncate(before);
    drop(her);
    wait(&mut f, 200);
    f.double_roundtrip(a.client);
    let heard = ears.heard();
    let is_up = heard.contains(&Heard::Button(BUTTON_LEFT, false));
    let pointer = f.niri().seat.get_pointer().unwrap();
    assert!(is_up && !pointer.is_grabbed());
}

/// Fingers, keys and words move the row of Flares, each before the last one has come to its end.
#[test]
fn the_row_in_motion() {
    let deeds: [(&str, fn(&mut Fixture)); 7] = [
        ("fingers left", |f| f.swipe(3, -30., 0.)),
        ("fingers right", |f| f.swipe(3, 30., 0.)),
        ("came from", |f| f.press(&[SUPER, GRAVE])),
        ("next", |f| f.press(&[SUPER, PAGE_DOWN])),
        ("before", |f| f.press(&[SUPER, PAGE_UP])),
        ("far", |f| f.press(&[SUPER, Z])),
        ("take along", |f| f.press(&[SUPER, SHIFT, PAGE_DOWN])),
    ];
    for things in [&[1][..], &[1, 2]] {
        for number in 0..7_usize.pow(3) {
            let (mut f, _) = flares((1920, 1080), 1., things);
            let mut done = vec![];
            for step in 0..3 {
                let (name, deed) = deeds[number / 7_usize.pow(step) % 7];
                done.push(name);
                // No finger is as fast as these are, so the row may swing far out of its place. That
                // is why it is looked at only in the end.
                deed(&mut f);
            }
            // An empty Flare goes when the row stands still, and then the grid moves once more.
            settle(&mut f, &[]);
            settle(&mut f, &[]);
            f.niri().layout.check();
            assert!(!f.niri().layout.is_field_moving(), "{things:?} {done:?}");
        }
    }
}

/// "Nothing gets lost": a program of a deleted Flare that asks something first, and so does not
/// close, is seen again after a while.
#[test]
fn who_does_not_close_is_seen_again() {
    let (mut f, wins) = flares((1920, 1080), 1., &[1, 1]);
    word(&mut f, What::Further);
    settle(&mut f, &[]);
    let deleted = |f: &mut Fixture| {
        let flares = f.niri_state().field().flares;
        flares.iter().filter(|flare| flare.deleted).count()
    };
    word(&mut f, What::DeleteFlare);
    assert_eq!(deleted(&mut f), 1);
    wait(&mut f, 9_000);
    let asked = |f: &mut Fixture| {
        let wins = wins.iter().flatten();
        wins.filter(|win| shall_close(f, win)).count()
    };
    assert_eq!((asked(&mut f), deleted(&mut f)), (0, 1));
    wait(&mut f, 2_000);
    assert_eq!((asked(&mut f), deleted(&mut f)), (1, 1));
    wait(&mut f, 5_000);
    assert_eq!(deleted(&mut f), 0);
    assert_eq!(f.niri().layout.windows().count(), 2);
}
