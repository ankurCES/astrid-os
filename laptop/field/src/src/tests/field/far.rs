//! The three distances: each way there and back, the grid, Flares that come and go, and things
//! that are carried by hand.

use std::sync::atomic::{AtomicU32, Ordering};
use std::sync::Arc;

use niri_config::{Action, WorkspaceReference};
use niri_ipc::field::{Field, Flare, Rect};
use smithay::reexports::wayland_protocols::wp::pointer_gestures::zv1::client::zwp_pointer_gesture_pinch_v1::{
    self, ZwpPointerGesturePinchV1,
};
use smithay::reexports::wayland_protocols::wp::pointer_gestures::zv1::client::zwp_pointer_gestures_v1::ZwpPointerGesturesV1;
use smithay::reexports::wayland_protocols_wlr::layer_shell::v1::client::zwlr_layer_shell_v1::Layer;
use wayland_client::{Connection, Dispatch, QueueHandle};

use super::hand::bind;
use super::program::Ears;
use super::*;
use crate::tests::client::{LayerConfigureProps, State};

/// A screen of this size and scale, and as many Flares with so many things in each.
pub(super) fn flares(size: (u16, u16), scale: f64, things: &[usize]) -> (Fixture, Vec<Vec<Win>>) {
    let screen = format!("output \"headless-1\" {{ scale {scale}; }}\n");
    let mut f = Fixture::with_config(Config::parse_mem(&(screen + CONFIG)).unwrap());
    f.add_output(1, size);
    let client = f.add_client();
    let mut titles = ('a'..='z').chain('A'..='Z');
    let mut wins = vec![];
    for count in things {
        word(&mut f, What::NewFlare);
        let titles = titles.by_ref().take(*count);
        // Titles live as long as the test.
        let titles = titles.map(|title| &*String::from(title).leak());
        wins.push(
            titles
                .map(|title| open_with(&mut f, client, title, None, |_| ()))
                .collect(),
        );
        settle(&mut f, &[]);
    }
    (f, wins)
}

/// Gives each program a colour, so that one sees who is who.
fn paint(f: &mut Fixture, wins: &[Vec<Win>]) {
    for (n, win) in wins.iter().flatten().enumerate() {
        let part = |step: usize| 0x38 + (n * step % 6) as u32 * 0x12;
        let color = [part(1), part(3), part(5)].map(|x| x * 0x01010101);
        window(f, win).attach_color(color, u32::MAX);
        window(f, win).commit();
        f.double_roundtrip(win.client);
    }
}

/// Draws the screen, and writes the picture if somebody wants to look at it.
fn look(f: &mut Fixture, name: &str) -> impl Fn(f64, f64) -> [u8; 3] {
    f.niri().queue_redraw_all();
    f.state.server.dispatch();
    let picture = f.niri_state().backend.headless().picture.clone();
    let output = f.niri_output(1);
    let size = output.current_mode().unwrap().size;
    let (w, h) = (size.w as usize, size.h as usize);
    assert_eq!(picture.len(), w * h * 4);
    if let Some(dir) = std::env::var_os("FIELD_PICTURES") {
        let rows = picture.chunks_exact(4).flat_map(|px| &px[..3]);
        let mut ppm = format!("P6 {w} {h} 255\n").into_bytes();
        ppm.extend(rows);
        std::fs::write(std::path::Path::new(&dir).join(name), ppm).unwrap();
    }
    let scale = output.current_scale().fractional_scale();
    move |x, y| {
        let at = ((y * scale) as usize * w + (x * scale) as usize) * 4;
        [picture[at], picture[at + 1], picture[at + 2]]
    }
}

const GOLD: [u8; 3] = [216, 181, 106];
/// The colour of the plus, and of the line around a place where a thing would go.
const SOFT: [u8; 3] = [155, 154, 163];

#[test]
fn egl_all_flares_are_seen_from_afar() {
    for (size, scale) in [((2560, 1600), 1.5), ((1920, 1080), 1.)] {
        for count in [2, 5, 12] {
            let things: Vec<usize> = (0..count).map(|n| [3, 1, 6, 2, 5][n % 5]).collect();
            let (mut f, wins) = flares(size, scale, &things);
            f.niri_state().backend.headless().add_renderer().unwrap();
            paint(&mut f, &wins);
            f.press(&[SUPER, PAGE_UP]);
            settle(&mut f, &[]);
            let name = |what: &str| format!("{}-{count}-{what}.ppm", size.0);
            word(&mut f, What::Further);
            wait(&mut f, 60);
            let _ = look(&mut f, &name("out"));
            settle(&mut f, &[]);

            // Gold around the present one only, and a plus in the empty one.
            let at = look(&mut f, &name("far"));
            for (idx, flare) in f.niri_state().field().flares.iter().enumerate() {
                let Rect {
                    x,
                    y,
                    width,
                    height,
                } = flare.rect;
                let is_marked = at(x + width / 2., y - 7.) == GOLD;
                assert_eq!(is_marked, idx == count - 2);
                // Its lines can be one pixel thin, and where that is depends on the rounding.
                let (x, y) = (x + width / 2., y + height / 2.);
                let is_empty = [-1., 0., 1.]
                    .iter()
                    .any(|d| at(x + d / scale, y + d / scale) == SOFT);
                assert_eq!(is_empty, idx == count);
            }

            f.press(&[LEFT]);
            f.press(&[ENTER]);
            wait(&mut f, 60);
            let _ = look(&mut f, &name("in"));
            settle(&mut f, &[]);
            word(&mut f, What::Further);
            settle(&mut f, &[]);
            word(&mut f, What::Further);
            wait(&mut f, 60);
            let _ = look(&mut f, &name("sink"));
            settle(&mut f, &[]);
            let at = look(&mut f, &name("world"));
            assert_eq!(at(size.0 as f64 / scale / 2., 300.), [7, 7, 9]);
        }
    }
}

/// A thing in the hand, the place where it would go, and what goes and comes.
#[test]
fn egl_the_hand_and_the_shade_are_seen() {
    let (mut f, wins) = flares((1920, 1080), 1., &[4, 1, 6, 2, 5]);
    f.niri_state().backend.headless().add_renderer().unwrap();
    paint(&mut f, &wins);

    // Super+drag of the first thing at rest onto the one below it, and to the middle.
    let last = &wins[4];
    let (from, to) = (centre(&mut f, &last[1]), centre(&mut f, &last[3]));
    f.key(SUPER, true);
    f.point_at(from.0, from.1);
    f.button(BUTTON_LEFT, true);
    f.point_at(from.0 - 60., from.1 + 100.);
    // It covers the place, and one still sees the line around that.
    f.point_at(to.0, to.1);
    settle(&mut f, &[]);
    let at = look(&mut f, "hand-home.ppm");
    let place = thing(&mut f, &last[3]).rect;
    assert_eq!(at(place.x + place.width - 1., place.y + 60.), SOFT);
    f.point_at(900., 500.);
    let at = look(&mut f, "hand-middle.ppm");
    assert_eq!(at(369., 500.), SOFT);
    f.button(BUTTON_LEFT, false);
    f.key(SUPER, false);
    wait(&mut f, 60);
    let _ = look(&mut f, "hand-dropped.ppm");
    settle(&mut f, &[]);

    // It is taken along: it stands still, and the Flare changes below it.
    f.press(&[SUPER, SHIFT, PAGE_UP]);
    wait(&mut f, 60);
    let _ = look(&mut f, "along.ppm");
    settle(&mut f, &[]);

    // From afar onto another Flare.
    word(&mut f, What::Further);
    settle(&mut f, &[]);
    let flares = f.niri_state().field().flares;
    let middle_of = |rect: Rect| (rect.x + rect.width / 2., rect.y + rect.height / 2.);
    let above = |rect: Rect| (rect.x + rect.width / 2., rect.y - 7.);
    let (x, y) = above(flares[3].rect);
    assert_eq!(look(&mut f, "hand-far-before.ppm")(x, y), GOLD);
    let (from, to) = (middle_of(flares[2].rect), middle_of(flares[1].rect));
    f.point_at(from.0, from.1);
    f.button(BUTTON_LEFT, true);
    f.point_at(from.0 - 100., from.1);
    f.point_at(to.0 + 100., to.1 + 30.);
    settle(&mut f, &[]);
    let at = look(&mut f, "hand-far.ppm");
    assert_eq!(at(flares[1].rect.x + 1., flares[1].rect.y + 9.), SOFT);
    // Only one frame at a time says something, and gold comes back when the hand is empty.
    assert_ne!(at(x, y), GOLD);
    f.button(BUTTON_LEFT, false);
    wait(&mut f, 60);
    let _ = look(&mut f, "hand-far-dropped.ppm");
    settle(&mut f, &[]);
    let at = look(&mut f, "hand-far-empty.ppm");
    let present = f.niri_state().field().flares[1].rect;
    let (x, y) = above(present);
    assert_eq!(at(x, y), GOLD);

    // The button that deletes a Flare is held, and then the others close the gap.
    let rect = f.niri_state().field().flares[0].rect;
    f.point_at(rect.x + 3., rect.y + 3.);
    f.key(SUPER, true);
    f.button(BUTTON_RIGHT, true);
    wait(&mut f, 400);
    let _ = look(&mut f, "shade.ppm");
    wait(&mut f, 160);
    let _ = look(&mut f, "gone.ppm");
    f.button(BUTTON_RIGHT, false);
    f.key(SUPER, false);
    assert!(f
        .niri_state()
        .field()
        .flares
        .iter()
        .any(|flare| flare.deleted));
}

type Way = (&'static str, fn(&mut Fixture));

pub(super) fn state(f: &mut Fixture) -> Field {
    settle(f, &[]);
    f.niri_state().field()
}

pub(super) fn distance(f: &mut Fixture) -> u8 {
    f.niri_state().field().distance
}

/// The number of the present Flare on the screen in use.
pub(super) fn present(f: &mut Fixture) -> usize {
    let mon = f.niri().layout.active_monitor_ref().unwrap();
    mon.active_workspace_idx()
}

/// Sends a word as `niri msg action field` does.
fn ipc(f: &mut Fixture, what: What) {
    let (id, to) = (None, None);
    let action = niri_ipc::Action::Field { what, id, to };
    f.niri_state()
        .do_action(action.into(), false, InputTime::now());
    f.niri_state().refresh_and_flush_clients();
}

pub(super) fn with_super(f: &mut Fixture, what: impl FnOnce(&mut Fixture)) {
    f.key(SUPER, true);
    what(f);
    f.key(SUPER, false);
    f.niri_state().refresh_and_flush_clients();
}

/// Presses and lets go at the middle of this place.
fn click_on(f: &mut Fixture, rect: Rect) {
    f.point_at(rect.x + rect.width / 2., rect.y + rect.height / 2.);
    f.button(BUTTON_LEFT, true);
    f.button(BUTTON_LEFT, false);
}

/// Takes what is at one point, and lets it go at another.
fn drag(f: &mut Fixture, from: (f64, f64), to: (f64, f64)) {
    f.point_at(from.0, from.1);
    f.button(BUTTON_LEFT, true);
    for part in [0.1, 0.5, 1.] {
        let way = |a: f64, b: f64| a + (b - a) * part;
        f.point_at(way(from.0, to.0), way(from.1, to.1));
    }
    f.button(BUTTON_LEFT, false);
}

fn homes(f: &mut Fixture, wins: &[Win]) -> Vec<String> {
    let homes = wins.iter().map(|win| thing(f, win).home.to_string());
    homes.collect()
}

/// The Flare in which this window is.
pub(super) fn flare_of(f: &mut Fixture, win: &Win) -> Flare {
    let id = thing(f, win).id;
    let flares = f.niri_state().field().flares;
    let is_there = |flare: &Flare| flare.things.iter().any(|thing| thing.id == id);
    flares.into_iter().find(is_there).unwrap()
}

/// "Every way leads to the same state": further twice, and closer twice.
#[test]
fn every_way_leads_to_the_same_state() {
    let further: &[Way] = &[
        ("word", |f| ipc(f, What::Further)),
        ("key", |f| f.press(&[SUPER, Z])),
        ("wheel", |f| {
            with_super(f, |f| f.scroll(AxisSource::Wheel, 0., 15.));
        }),
        ("two fingers", |f| {
            with_super(f, |f| {
                (0..8).for_each(|_| f.scroll(AxisSource::Finger, 0., 15.));
            });
        }),
        ("pinch with three", |f| f.pinch(3, 0.45, false)),
        ("pinch with two", |f| {
            with_super(f, |f| f.pinch(2, 0.45, false))
        }),
        ("three fingers", |f| f.swipe(3, 0., -30.)),
        ("four fingers", |f| f.swipe(4, 0., -30.)),
    ];
    let closer: &[Way] = &[
        ("word", |f| ipc(f, What::Closer)),
        ("Enter", |f| f.press(&[ENTER])),
        ("click", |f| {
            // In the world any place will do.
            let flare = f.niri_state().field().flares.remove(1);
            click_on(f, flare.rect);
        }),
        ("wheel", |f| {
            with_super(f, |f| f.scroll(AxisSource::Wheel, 0., -15.));
        }),
        ("two fingers", |f| {
            with_super(f, |f| {
                (0..8).for_each(|_| f.scroll(AxisSource::Finger, 0., -15.));
            });
        }),
        ("pinch with three", |f| f.pinch(3, 2.2, false)),
        ("pinch with two", |f| f.pinch(2, 2.2, false)),
        ("three fingers", |f| f.swipe(3, 0., 30.)),
        ("four fingers", |f| f.swipe(4, 0., 30.)),
    ];

    let (mut f, _) = flares((1920, 1080), 1., &[2, 3, 1]);
    f.press(&[SUPER, PAGE_UP]);
    let mut known = vec![state(&mut f)];
    for (what, further) in further {
        for step in 0..2 {
            wait(&mut f, 260);
            further(&mut f);
            let now = state(&mut f);
            assert_eq!(now.distance, step + 1, "further: {what}");
            match known.get(usize::from(step) + 1) {
                Some(known) => assert_eq!(now, *known, "further: {what}"),
                None => known.push(now),
            }
        }
        f.niri().layout.go_to_distance(0);
        assert_eq!(state(&mut f), known[0]);
    }
    for (what, closer) in closer {
        f.niri().layout.go_to_distance(2);
        assert_eq!(state(&mut f), known[2]);
        for step in [1, 0] {
            wait(&mut f, 260);
            closer(&mut f);
            assert_eq!(state(&mut f), known[step], "closer: {what}");
        }
    }

    // There is nothing behind the world, and nothing closer than a Flare.
    f.niri().layout.go_to_distance(2);
    for further in [What::Further, What::ScrollFurther] {
        word(&mut f, further);
        f.swipe(3, 0., -30.);
        f.pinch(3, 0.45, false);
        assert_eq!(state(&mut f), known[2]);
    }
    word(&mut f, What::Back);
    word(&mut f, What::Closer);
    f.pinch(3, 2.2, false);
    f.swipe(3, 0., 30.);
    assert_eq!(state(&mut f), known[0]);
}

/// "A cancelled pinch goes back", and so does a short one. The picture follows the fingers.
#[test]
fn a_cancelled_pinch_goes_back() {
    let (mut f, _) = flares((1920, 1080), 1., &[2, 3]);
    for start in 0..=2 {
        f.niri().layout.go_to_distance(start);
        let before = state(&mut f);
        for (scale, is_cancelled) in [(0.3, true), (3., true), (0.95, false), (1.05, false)] {
            wait(&mut f, 260);
            f.pinch(3, scale, is_cancelled);
            assert_eq!(state(&mut f), before, "{scale} from {start}");
        }
    }

    f.niri().layout.go_to_distance(0);
    settle(&mut f, &[]);
    let zoom = |f: &mut Fixture| {
        let mon = f.niri().layout.active_monitor_ref().unwrap();
        mon.overview_zoom()
    };
    f.pinch_to(3, 0.5_f64.sqrt());
    let half = zoom(&mut f);
    f.niri().layout.overview_gesture_end();
    f.niri().layout.go_to_distance(1);
    settle(&mut f, &[]);
    let far = zoom(&mut f);
    assert!((half - (1. + far) / 2.).abs() < 0.01, "{half} and {far}");

    // A pinch with two fingers belongs to the program.
    word(&mut f, What::Closer);
    f.pinch(2, 0.3, false);
    assert_eq!(distance(&mut f), 0);
}

/// Hears how many fingers came together on its surface.
impl Dispatch<ZwpPointerGesturePinchV1, Arc<AtomicU32>> for State {
    fn event(
        _: &mut Self,
        _: &ZwpPointerGesturePinchV1,
        event: zwp_pointer_gesture_pinch_v1::Event,
        heard: &Arc<AtomicU32>,
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
        if let zwp_pointer_gesture_pinch_v1::Event::Begin { fingers, .. } = event {
            heard.store(fingers, Ordering::SeqCst);
        }
    }
}

/// In the world two fingers belong to a surface of the shell that is under them and takes them,
/// such as a map. Next to it, with three, with Super, and on the way there they change the
/// distance.
#[test]
fn in_the_world_two_fingers_are_for_the_map() {
    let mut f = set_up();
    let a = open(&mut f, "a");
    settle(&mut f, &[&a]);
    let client = f.add_client();
    let ears = Ears::new(&mut f, client);
    let gestures: ZwpPointerGesturesV1 = bind(&mut f, client);
    let qh = f.client(client).qh.clone();
    let heard = Arc::new(AtomicU32::new(0));
    gestures.get_pinch_gesture(&ears.mouse(), &qh, heard.clone());
    let map = f.client(client).create_layer(None, Layer::Top, "map");
    let surface = map.surface.clone();
    map.set_configure_props(LayerConfigureProps {
        size: Some((600, 400)),
        ..Default::default()
    });
    map.commit();
    f.roundtrip(client);
    let map = f.client(client).layer(&surface);
    map.attach_new_buffer();
    map.set_size(600, 400);
    map.ack_last_and_commit();
    f.double_roundtrip(client);

    let (on, beside) = ((960., 540.), (100., 100.));
    let cases: [(u8, (f64, f64), u32, bool, bool); 6] = [
        (2, on, 2, false, true),
        (2, on, 3, false, false),
        (2, on, 2, true, false),
        (2, beside, 2, false, false),
        (1, on, 2, false, false),
        (0, on, 2, false, true),
    ];
    for (from, (x, y), fingers, is_super, is_for_map) in cases {
        while distance(&mut f) != from {
            let is_further = distance(&mut f) < from;
            word(
                &mut f,
                if is_further {
                    What::Further
                } else {
                    What::Closer
                },
            );
            settle(&mut f, &[]);
        }
        f.point_at(x, y);
        heard.store(0, Ordering::SeqCst);
        let pinch = |f: &mut Fixture| f.pinch(fingers, if from == 0 { 0.4 } else { 2.4 }, false);
        if is_super {
            with_super(&mut f, pinch);
        } else {
            pinch(&mut f);
        }
        settle(&mut f, &[]);
        f.double_roundtrip(client);
        let case = (from, x, fingers, is_super);
        assert_eq!(distance(&mut f) == from, is_for_map, "{case:?}");
        let hears = if is_for_map { fingers } else { 0 };
        assert_eq!(heard.load(Ordering::SeqCst), hears, "{case:?}");
    }
}

/// Arrows, Tab and the pointer choose in the grid, and Shift takes the thing along.
#[test]
fn one_chooses_from_afar() {
    let (mut f, wins) = flares((1920, 1080), 1., &[1, 1, 2, 1]);
    // Five places in rows of three.
    word(&mut f, What::Further);
    settle(&mut f, &[]);
    assert_eq!(present(&mut f), 3);
    for (key, to) in [
        (RIGHT, 4),
        (RIGHT, 4),
        (UP, 1),
        (UP, 1),
        (LEFT, 0),
        (LEFT, 0),
        (DOWN, 3),
        // Before the first one of a row comes the last one of the row above.
        (LEFT, 2),
        // The last row is shorter.
        (DOWN, 4),
        (DOWN, 4),
        (TAB, 0),
        (TAB, 1),
    ] {
        f.press(&[key]);
        assert_eq!(present(&mut f), to);
    }
    f.press(&[SHIFT, TAB]);
    f.press(&[SHIFT, TAB]);
    assert_eq!(present(&mut f), 4);

    // The second thing of the third Flare goes to the one before, and we with it.
    for key in [TAB, RIGHT, RIGHT] {
        f.press(&[key]);
    }
    assert_eq!(middle(&mut f), [wins[2][0].title]);
    f.press(&[SHIFT, LEFT]);
    assert_eq!((present(&mut f), distance(&mut f)), (1, 1));
    assert_eq!(middle(&mut f), [wins[2][0].title]);
    let flares = f.niri_state().field().flares;
    assert_eq!(flare_of(&mut f, &wins[2][0]), flares[1]);

    // Escape goes back to where one came from, and a click goes in.
    f.press(&[ESCAPE]);
    assert_eq!((present(&mut f), distance(&mut f)), (3, 0));
    word(&mut f, What::Further);
    settle(&mut f, &[]);
    let flares = f.niri_state().field().flares;
    click_on(&mut f, flares[1].rect);
    assert_eq!((present(&mut f), distance(&mut f)), (1, 0));
    assert_eq!(keys(&mut f), wins[2][0].title);

    // A click on the empty place is a new Flare.
    word(&mut f, What::Further);
    settle(&mut f, &[]);
    click_on(&mut f, flares[4].rect);
    assert_eq!((present(&mut f), distance(&mut f)), (4, 0));
    let new = open(&mut f, "new");
    let flares = f.niri_state().field().flares;
    assert_eq!((flares.len(), keys(&mut f)), (6, "new".into()));
    assert_eq!(flares[4], flare_of(&mut f, &new));

    // So is Super+N, from here and from afar.
    for is_far in [false, true] {
        f.press(&[SUPER, PAGE_UP]);
        settle(&mut f, &[]);
        if is_far {
            word(&mut f, What::Further);
            settle(&mut f, &[]);
        }
        f.press(&[SUPER, N]);
        assert_eq!((present(&mut f), distance(&mut f)), (5, 0));
        settle(&mut f, &[]);
    }
}

/// From afar F2 alone does what Super+F2 does everywhere: the shell asks for the name of a Flare.
#[test]
fn f2_needs_no_super_from_afar() {
    // A word whose work one can see stands in for the shell.
    let config = CONFIG.replace("binds {", r#"binds { Mod+F2 { field "new-flare"; }"#);
    let mut f = Fixture::with_config(Config::parse_mem(&config).unwrap());
    f.add_output(1, (1920, 1080));
    open(&mut f, "a");
    f.press(&[F2]);
    assert_eq!((present(&mut f), distance(&mut f)), (0, 0));

    word(&mut f, What::Further);
    settle(&mut f, &[]);
    f.press(&[SHIFT, F2]);
    assert_eq!((present(&mut f), distance(&mut f)), (0, 1));
    f.press(&[F2]);
    assert_eq!((present(&mut f), distance(&mut f)), (1, 0));
}

/// "Delete, bring back: same process ids." The Flare goes at once, its programs do not notice.
#[test]
fn a_deleted_flare_comes_back_complete() {
    let (mut f, wins) = flares((1920, 1080), 1., &[2, 3, 1]);
    f.press(&[SUPER, PAGE_UP]);
    let before = state(&mut f);
    let deleted = |f: &mut Fixture| {
        let flares = f.niri_state().field().flares;
        let deleted = flares.iter().filter(|flare| flare.deleted);
        deleted.map(|flare| flare.workspace).collect::<Vec<_>>()
    };
    let id = before.flares[1].workspace;

    // From near only the word deletes, from afar the key too. The next Flare is the present one.
    let ways: &[Way] = &[
        ("word", |f| ipc(f, What::DeleteFlare)),
        ("key", |f| {
            word(f, What::Further);
            f.press(&[DELETE]);
        }),
        ("button", |f| {
            word(f, What::Further);
            settle(f, &[]);
            let rect = f.niri_state().field().flares[1].rect;
            // Above its first thing is its ground.
            f.point_at(rect.x + 3., rect.y + 3.);
            with_super(f, |f| {
                f.button(BUTTON_RIGHT, true);
                wait(f, 560);
                f.button(BUTTON_RIGHT, false);
            });
        }),
    ];
    for (what, delete) in ways {
        delete(&mut f);
        assert_eq!(deleted(&mut f), [id], "{what}");
        settle(&mut f, &[]);
        let mon = f.niri().layout.active_monitor_ref().unwrap();
        assert!(mon
            .workspaces_with_render_geo()
            .all(|(ws, _)| ws.id().get() != id));
        assert_eq!(middle(&mut f), [wins[2][0].title], "{what}");
        for win in &wins[1] {
            assert!(!window(&mut f, win).close_requested, "{what}");
        }

        f.press(&[SUPER, SHIFT, N]);
        f.niri().layout.go_to_distance(0);
        assert_eq!(state(&mut f), before, "{what}");
        for win in &wins[1] {
            let asked = asked(&mut f, win);
            assert!(asked.iter().all(|size| *size == MIDDLE), "{what}");
        }
    }

    // Let go too early, or on a thing: nothing is deleted.
    word(&mut f, What::Further);
    settle(&mut f, &[]);
    let rect = f.niri_state().field().flares[1].rect;
    f.point_at(rect.x + 3., rect.y + 3.);
    with_super(&mut f, |f| {
        f.button(BUTTON_RIGHT, true);
        wait(f, 200);
        f.button(BUTTON_RIGHT, false);
        wait(f, 400);
    });
    assert!(deleted(&mut f).is_empty());

    // Whoever walks there has it back.
    f.press(&[DELETE]);
    assert_eq!(deleted(&mut f), [id]);
    let idx = f.niri_state().field().flares.len() - 2;
    f.niri().layout.switch_workspace(idx, true);
    f.niri_state().refresh_and_flush_clients();
    assert!(deleted(&mut f).is_empty());

    // The empty one cannot be deleted.
    f.press(&[SUPER, N]);
    word(&mut f, What::DeleteFlare);
    assert!(deleted(&mut f).is_empty());
}

/// "After 10 s windows asked to close and name removed; if a program asks about unsaved work, the
/// Flare comes back into the grid, the view does not jump."
#[test]
fn after_ten_seconds_the_programs_have_to_close() {
    let (mut f, wins) = flares((1920, 1080), 1., &[1, 1, 1]);
    let flares = f.niri_state().field().flares;
    for flare in [0, 1] {
        let reference = WorkspaceReference::Id(flares[flare].workspace);
        let name = format!("Flare {flare}");
        let action = Action::SetWorkspaceNameByRef { name, reference };
        f.niri_state().do_action(action, false, InputTime::now());
        let (what, id) = (What::DeleteFlare, Some(flares[flare].workspace));
        let action = Action::Field(what, id, None);
        f.niri_state().do_action(action, false, InputTime::now());
    }
    let is_asked = |f: &mut Fixture, win: &Win| {
        f.double_roundtrip(win.client);
        window(f, win).close_requested
    };
    let (one, two, here) = (&wins[0][0], &wins[1][0], &wins[2][0]);
    wait(&mut f, 9_000);
    assert!(!is_asked(&mut f, one) && !is_asked(&mut f, two));
    wait(&mut f, 1_200);
    assert!(is_asked(&mut f, one) && is_asked(&mut f, two));
    assert!(!is_asked(&mut f, here));

    // The first program obeys, the second one asks something and stays.
    window(&mut f, one).attach_null();
    window(&mut f, one).commit();
    f.double_roundtrip(one.client);
    wait(&mut f, 5_200);
    let now = state(&mut f);
    let left: Vec<_> = now.flares.iter().map(|flare| flare.workspace).collect();
    let [one, two, three, empty] = [0, 1, 2, 3].map(|n| flares[n].workspace);
    assert!(!left.contains(&one));
    assert_eq!(left, [two, three, empty]);
    assert!(now.flares.iter().all(|flare| !flare.deleted));
    assert_eq!(keys(&mut f), here.title);
}

/// "Super+drag onto it" exchanges two homes; if one of them is the middle, the other one comes in.
/// "Elsewhere it glides back."
#[test]
fn super_and_a_drag_exchange_two_homes() {
    let (mut f, wins) = flares((1920, 1080), 1., &[5]);
    let wins = &wins[0];
    let [a, b, c, d, _] = [0, 1, 2, 3, 4].map(|n| &wins[n]);
    assert_eq!(
        homes(&mut f, wins),
        ["left:1", "right:1", "left:2", "right:2", "left:3"]
    );
    f.press(&[SUPER, ONE]);
    settle(&mut f, &wins.iter().collect::<Vec<_>>());
    let start = state(&mut f);

    // Without Super, and to a place where nothing is, nothing happens.
    let (b_at, c_at) = (centre(&mut f, b), centre(&mut f, c));
    with_super(&mut f, |f| drag(f, b_at, (1912., 1070.)));
    assert_eq!(state(&mut f), start);
    // Eight pixels are not yet a drag, but with Super a click calls nobody either.
    with_super(&mut f, |f| drag(f, b_at, (b_at.0 + 5., b_at.1)));
    assert_eq!(homes(&mut f, wins)[1], "right:1");
    f.press(&[SUPER, ONE]);
    settle(&mut f, &[]);
    // Something that was just called does not hear a second click.
    wait(&mut f, 450);

    // Two at rest.
    with_super(&mut f, |f| drag(f, b_at, c_at));
    assert_eq!(
        homes(&mut f, wins),
        ["left:1", "left:2", "right:1", "right:2", "left:3"]
    );
    assert_eq!(middle(&mut f), ["a"]);
    settle(&mut f, &[]);

    wait(&mut f, 450);
    // One at rest onto the middle: it comes in.
    let (d_at, a_at) = (centre(&mut f, d), centre(&mut f, a));
    with_super(&mut f, |f| drag(f, d_at, a_at));
    assert_eq!(
        homes(&mut f, wins),
        ["right:2", "left:2", "right:1", "left:1", "left:3"]
    );
    assert_eq!(
        (middle(&mut f), keys(&mut f)),
        (vec!["d".into()], "d".into())
    );
    settle(&mut f, &[]);

    wait(&mut f, 450);
    // The middle onto one at rest: the other one comes in.
    let (d_at, a_at) = (centre(&mut f, d), centre(&mut f, a));
    with_super(&mut f, |f| drag(f, d_at, a_at));
    assert_eq!(
        homes(&mut f, wins),
        ["left:1", "left:2", "right:1", "right:2", "left:3"]
    );
    assert_eq!(
        (middle(&mut f), keys(&mut f)),
        (vec!["a".into()], "a".into())
    );

    // Nobody was asked for another size.
    for win in wins {
        assert!(asked(&mut f, win).iter().all(|size| *size == MIDDLE));
    }
}

/// From afar a thing is dropped on another Flare, near or far on another screen.
#[test]
fn a_thing_is_dropped_on_a_flare_and_on_a_screen() {
    let (mut f, wins) = flares((1920, 1080), 1., &[2, 1]);
    f.add_output(2, (1280, 720));
    word(&mut f, What::Further);
    settle(&mut f, &[]);
    let at = |f: &mut Fixture, win: &Win| {
        let (flare, thing) = (flare_of(f, win).rect, thing(f, win).rect);
        let zoom = flare.width / 1920.;
        let centre = |at: f64, size: f64| (at + size / 2.) * zoom;
        let x = flare.x + centre(thing.x, thing.width);
        (x, flare.y + centre(thing.y, thing.height))
    };
    let middle_of = |rect: Rect| (rect.x + rect.width / 2., rect.y + rect.height / 2.);

    // Onto the second Flare, where it comes into the middle.
    let a = &wins[0][0];
    let flares = f.niri_state().field().flares;
    let from = at(&mut f, a);
    drag(&mut f, from, middle_of(flares[1].rect));
    assert_eq!(flare_of(&mut f, a).workspace, flares[1].workspace);
    assert_eq!((present(&mut f), distance(&mut f)), (1, 1));
    assert_eq!(middle(&mut f), [a.title]);
    settle(&mut f, &[]);

    // Onto the empty place: a new Flare.
    let from = at(&mut f, a);
    drag(&mut f, from, middle_of(flares[2].rect));
    assert_eq!(flare_of(&mut f, a).workspace, flares[2].workspace);
    let now = state(&mut f).flares;
    assert_eq!(now.len(), flares.len() + 1);

    // Onto the ground beside the grid: back.
    let from = at(&mut f, a);
    let before = state(&mut f);
    drag(&mut f, from, (960., 1075.));
    assert_eq!(state(&mut f), before);

    // Onto the other screen, from afar and from near.
    let two = f.niri_output(2);
    let from = at(&mut f, a);
    let there = f.niri_state().field().flares.last().unwrap().rect;
    let to = middle_of(there);
    drag(&mut f, from, (1920. + to.0, to.1));
    assert_eq!(f.niri().layout.active_output(), Some(&two));
    assert_eq!(asked(&mut f, a).last(), Some(&(896, 640)));
    f.press(&[ESCAPE]);
    settle(&mut f, &[]);
    let b = &wins[0][1];
    let one = f.niri_output(1);
    f.niri().layout.focus_output(&one);
    f.niri().layout.switch_workspace(0, true);
    f.niri_state().refresh_and_flush_clients();
    settle(&mut f, &[]);
    let from = centre(&mut f, b);
    with_super(&mut f, |f| drag(f, from, (1920. + 640., 300.)));
    assert_eq!(flare_of(&mut f, b), flare_of(&mut f, a));
    assert_eq!(
        (middle(&mut f), keys(&mut f)),
        (vec![b.title.into()], b.title.into())
    );
}

/// "Screen pulled out and in with far open: no two on one place." Also in the middle of the zoom,
/// and with a thing in the hand.
#[test]
fn a_screen_is_pulled_out_from_afar() {
    let (mut f, _) = flares((1920, 1080), 1., &[2, 1]);
    f.add_output(2, (1280, 720));
    let two = f.niri_output(2);
    f.niri().layout.focus_output(&two);
    f.niri_state().refresh_and_flush_clients();
    let c = open(&mut f, "x");
    f.press(&[SUPER, PAGE_DOWN]);
    let d = open(&mut f, "y");
    settle(&mut f, &[&c, &d]);

    let check = |f: &mut Fixture, screens: usize| {
        let count = f.niri_state().field().flares.len();
        let mut seen = 0;
        for mon in f.niri().layout.monitors() {
            let shown = (0..mon.empty_flare_idx() + 1).map(|idx| mon.flare_rect(idx));
            let shown: Vec<_> = shown.collect();
            seen += shown.len();
            for (i, a) in shown.iter().enumerate() {
                assert!(shown[i + 1..].iter().all(|b| !a.overlaps(*b)));
            }
        }
        assert_eq!((seen, f.niri().layout.monitors().count()), (count, screens));
        let things = f.niri_state().field().flares;
        assert_eq!(things.iter().flat_map(|flare| &flare.things).count(), 5);
    };
    for (msec, hand) in [
        (0, false),
        (60, false),
        (60, true),
        (600, false),
        (600, true),
    ] {
        let two = f.niri_output(2);
        word(&mut f, What::Further);
        wait(&mut f, msec);
        if hand {
            let (x, y) = (1920. + 640., 200.);
            f.point_at(x, y);
            f.button(BUTTON_LEFT, true);
            f.point_at(x + 40., y + 40.);
        }
        f.niri().remove_output(&two);
        f.niri_state().refresh_and_flush_clients();
        check(&mut f, 1);
        assert_eq!(distance(&mut f), 1);
        wait(&mut f, 60);
        if hand {
            f.button(BUTTON_LEFT, false);
            check(&mut f, 1);
        }
        f.add_output(2, (1280, 720));
        f.niri_state().refresh_and_flush_clients();
        check(&mut f, 2);
        settle(&mut f, &[&c, &d]);
        check(&mut f, 2);
        f.niri().layout.go_to_distance(0);
        settle(&mut f, &[&c, &d]);
    }
}

/// "Name the last Flare of the other screen: an empty one is still there."
#[test]
fn a_name_makes_a_flare_of_the_empty_place() {
    let mut f = set_up();
    f.add_output(2, (1280, 720));
    let two = f.niri_output(2);
    let id = |f: &mut Fixture| {
        let mon = f.niri().layout.monitor_for_output(&two).unwrap();
        mon.active_workspace_ref().id().get()
    };
    let id = id(&mut f);
    let count = f.niri_state().field().flares.len();
    let (name, reference) = ("music".into(), WorkspaceReference::Id(id));
    let action = Action::SetWorkspaceNameByRef { name, reference };
    f.niri_state().do_action(action, false, InputTime::now());
    f.niri_state().refresh_and_flush_clients();
    let flares = f.niri_state().field().flares;
    assert_eq!(flares.len(), count + 1);
    let two = f.niri_output(2);
    let mon = f.niri().layout.monitor_for_output(&two).unwrap();
    assert_eq!(mon.empty_flare_idx(), 1);
    assert_eq!(mon.active_workspace_ref().id().get(), id);
}

/// Each action has a key and a word. A new one without a line here does not compile.
#[test]
fn each_action_has_a_key_and_a_word() {
    use What::*;
    let way = |what: What| match what {
        Tab => "Mod+Tab",
        TabBack => "Mod+Shift+Tab",
        Left => "Mod+Left",
        Right => "Mod+Right",
        Up => "Mod+Up",
        Down => "Mod+Down",
        ToLeft => "Mod+Shift+Left",
        ToRight => "Mod+Shift+Right",
        ToUp => "Mod+Shift+Up",
        ToDown => "Mod+Shift+Down",
        Home1 => "Mod+1",
        Home2 => "Mod+2",
        Home3 => "Mod+3",
        Home4 => "Mod+4",
        Home5 => "Mod+5",
        Home6 => "Mod+6",
        Home7 => "Mod+7",
        Home8 => "Mod+8",
        Home9 => "Mod+9",
        Pair => "Mod+Return",
        PairHere => "Mod+MouseMiddle",
        Wide => "Mod+F",
        HoldClose => "Mod+MouseRight",
        Read => "Mod+R",
        Further => "Mod+Z",
        NewFlare => "Mod+N",
        UndeleteFlare => "Mod+Shift+N",
        ScrollFurther => "Mod+TouchpadScrollDown",
        ScrollCloser => "Mod+TouchpadScrollUp",
        // From afar only, without a line in the settings: Enter, Escape, Delete.
        Closer | Back | DeleteFlare => "",
        // Super+Shift+arrows with a place, for programs.
        Home => "",
        // Astrid's own words, and any key or Escape for one second ends them.
        Hold | LetGo | Stop => "",
        Free => "Mod+Shift+Space",
        // For whoever measures.
        Meter => "",
        // It only calls the door.
        Guest => "",
    };
    // The answer to a wrong word names all of them.
    let words = "?".parse::<What>().unwrap_err().to_string();
    let words: Vec<_> = words.split('`').skip(3).step_by(2).collect();
    assert_eq!(words.len(), Guest as usize + 1, "{words:?}");
    for word in words {
        let key = way(word.parse().unwrap());
        let is_bound = |line: &str| {
            let mut parts = line.split_whitespace();
            parts.next() == Some(key) && line.ends_with(&format!("field \"{word}\"; }}"))
        };
        assert!(key.is_empty() || CONFIG.lines().any(is_bound), "{word}");
        // As it comes over the socket.
        let action = format!(r#"{{"Field":{{"what":"{word}","id":null,"to":null}}}}"#);
        serde_json::from_str::<niri_ipc::Action>(&action).unwrap();
    }
}
