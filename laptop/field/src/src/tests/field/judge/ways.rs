//! Package 3: every way of the table in section 1, the straight way in, and Flares that hold
//! together.

use smithay::output::Output;
use smithay::utils::{Logical, Point, Rectangle};

use super::*;
use crate::layout::monitor::Monitor;
use crate::layout::workspace::Workspace;
use crate::layout::Layout;
use crate::tests::field::far::{flares, with_super};

/// All that a person could tell apart, without the numbers of the windows, which are never the
/// same twice.
fn seen(f: &mut Fixture) -> String {
    settle(f, &[]);
    let titles: Vec<_> = f.niri().layout.windows().collect();
    let titles = titles.iter().map(|(_, x)| (x.id().get(), title(x)));
    let titles: std::collections::HashMap<_, _> = titles.collect();
    let field = f.niri_state().field();
    let present = f.niri().layout.active_workspace().unwrap().id().get();
    let focus = f.niri().layout.focus().map(title);
    let mut text = format!("distance {} keys {focus:?}", field.distance);
    for flare in field.flares {
        let middle: Vec<_> = flare.middle.iter().map(|id| &titles[id]).collect();
        text += &format!(
            "\n{}{} {:?} middle {middle:?}{}:",
            if flare.workspace == present { "*" } else { " " },
            if flare.deleted { "deleted" } else { "" },
            [flare.rect.x, flare.rect.y].map(f64::round),
            if flare.wide { " wide" } else { "" },
        );
        for thing in flare.things {
            text += &format!(" {}@{} {}", titles[&thing.id], thing.home, thing.read);
        }
    }
    text
}

fn click(f: &mut Fixture, (x, y): (f64, f64)) {
    f.point_at(x, y);
    f.button(BUTTON_LEFT, true);
    f.button(BUTTON_LEFT, false);
}

fn carry(f: &mut Fixture, from: (f64, f64), to: (f64, f64)) {
    f.point_at(from.0, from.1);
    f.button(BUTTON_LEFT, true);
    for part in [0.2, 0.6, 1.] {
        let x = from.0 + (to.0 - from.0) * part;
        let y = from.1 + (to.1 - from.1) * part;
        f.point_at(x, y);
    }
    f.button(BUTTON_LEFT, false);
}

/// Two fingers for a while, as a touchpad reports them. It is one movement.
fn fingers(f: &mut Fixture, y: f64) {
    with_super(f, |f| {
        for _ in 0..40 {
            f.scroll(AxisSource::Finger, 0., y);
            std::thread::sleep(Duration::from_millis(10));
        }
    });
}

/// Middle of the Flare at this place, on the screen.
fn flare_at(f: &mut Fixture, idx: usize) -> (f64, f64) {
    settle(f, &[]);
    let rect = f.niri_state().field().flares[idx].rect;
    (rect.x + rect.width / 2., rect.y + rect.height / 2.)
}

/// On its ground, where no thing is.
fn ground_at(f: &mut Fixture, idx: usize) -> (f64, f64) {
    settle(f, &[]);
    let rect = f.niri_state().field().flares[idx].rect;
    (rect.x + 3., rect.y + 3.)
}

fn action(f: &mut Fixture, action: niri_config::Action) {
    f.niri_state().do_action(action, false, InputTime::now());
    f.niri_state().refresh_and_flush_clients();
}

fn find(f: &mut Fixture, title: &str) -> (f64, f64) {
    let mut windows = f.niri().layout.windows();
    let (_, mapped) = windows.find(|(_, x)| super::title(x) == title).unwrap();
    let id = mapped.id().get();
    drop(windows);
    let flares = f.niri_state().field().flares;
    let mut things = flares.iter().flat_map(|flare| &flare.things);
    let rect = things.find(|thing| thing.id == id).unwrap().rect;
    (rect.x + rect.width / 2., rect.y + rect.height / 2.)
}

fn id_of(f: &mut Fixture, title: &str) -> u64 {
    let mut windows = f.niri().layout.windows();
    let (_, mapped) = windows.find(|(_, x)| super::title(x) == title).unwrap();
    mapped.id().get()
}

/// The same press with a held button, half a second long.
fn hold_right(f: &mut Fixture, at: (f64, f64)) {
    f.point_at(at.0, at.1);
    with_super(f, |f| {
        f.button(BUTTON_RIGHT, true);
        wait(f, 620);
        f.button(BUTTON_RIGHT, false);
    });
}

type Do = fn(&mut Fixture);
/// What the table calls it, what was done before, and each way.
type Line = (&'static str, Do, &'static [(&'static str, Do)]);

/// Flares: a b c d | e f | g h | empty. One stands in the third, was in the first before.
const TABLE: &[Line] = &[
    (
        "bring a thing into the middle",
        |f| f.press(&[SUPER, PAGE_UP]),
        &[
            ("key", |f| f.press(&[SUPER, ONE + 1])),
            ("click", |f| {
                let at = find(f, "f");
                click(f, at);
            }),
            ("socket", |f| {
                let id = id_of(f, "f");
                socket(f, &format!(r#"{{"FocusWindow":{{"id":{id}}}}}"#));
            }),
        ],
    ),
    (
        "the one used before",
        |_| (),
        &[
            ("key", |f| f.press(&[SUPER, TAB])),
            ("click", |f| {
                let at = find(f, "h");
                click(f, at);
            }),
            ("socket", |f| socket(f, r#"{"Field":{"what":"tab"}}"#)),
        ],
    ),
    (
        "to the right column",
        |_| (),
        &[
            ("key", |f| f.press(&[SUPER, RIGHT])),
            ("socket", |f| socket(f, r#"{"Field":{"what":"right"}}"#)),
        ],
    ),
    (
        "second thing beside",
        |_| (),
        &[
            ("key", |f| f.press(&[SUPER, ENTER])),
            ("middle button", |f| {
                let at = find(f, "h");
                f.point_at(at.0, at.1);
                with_super(f, |f| {
                    f.button(BUTTON_MIDDLE, true);
                    f.button(BUTTON_MIDDLE, false);
                });
            }),
            ("socket", |f| socket(f, r#"{"Field":{"what":"pair"}}"#)),
            ("socket, with its id", |f| {
                let id = id_of(f, "h");
                socket(f, &format!(r#"{{"Field":{{"what":"pair","id":{id}}}}}"#));
            }),
        ],
    ),
    (
        "the partner goes home",
        |f| f.press(&[SUPER, ENTER]),
        &[
            ("key", |f| f.press(&[SUPER, ENTER])),
            ("middle button", |f| {
                let at = find(f, "h");
                f.point_at(at.0, at.1);
                with_super(f, |f| {
                    f.button(BUTTON_MIDDLE, true);
                    f.button(BUTTON_MIDDLE, false);
                });
            }),
            ("socket", |f| socket(f, r#"{"Field":{"what":"pair"}}"#)),
        ],
    ),
    (
        "whole width",
        |_| (),
        &[
            ("key", |f| f.press(&[SUPER, F])),
            ("middle button", |f| {
                f.point_at(960., 500.);
                with_super(f, |f| {
                    f.button(BUTTON_MIDDLE, true);
                    f.button(BUTTON_MIDDLE, false);
                });
            }),
            ("socket", |f| socket(f, r#"{"Field":{"what":"wide"}}"#)),
        ],
    ),
    (
        "exchange two homes",
        |_| (),
        &[
            ("key", |f| f.press(&[SUPER, SHIFT, RIGHT])),
            ("socket", |f| {
                socket(f, r#"{"Field":{"what":"home","to":"right:1"}}"#);
            }),
            ("socket, the other one", |f| {
                let id = id_of(f, "h");
                let text = format!(r#"{{"Field":{{"what":"home","id":{id},"to":"left:1"}}}}"#);
                socket(f, &text);
            }),
        ],
    ),
    (
        "read it while it rests",
        |_| (),
        &[
            ("key", |f| {
                // It is said of the one that has the keys, which then goes to rest.
                f.press(&[SUPER, TAB]);
                f.press(&[SUPER, R]);
                f.press(&[SUPER, TAB]);
                wait(f, 500);
            }),
            ("socket", |f| {
                let id = id_of(f, "h");
                socket(f, &format!(r#"{{"Field":{{"what":"read","id":{id}}}}}"#));
                wait(f, 500);
            }),
        ],
    ),
    (
        "further away",
        |_| (),
        &[
            ("key", |f| f.press(&[SUPER, Z])),
            ("wheel", |f| {
                with_super(f, |f| f.scroll(AxisSource::Wheel, 0., 15.));
            }),
            ("two fingers", |f| fingers(f, 3.)),
            ("pinch", |f| f.pinch(3, 0.5, false)),
            ("pinch with five", |f| f.pinch(5, 0.4, false)),
            ("pinch with Super", |f| {
                with_super(f, |f| f.pinch(2, 0.5, false));
            }),
            ("three fingers", |f| f.swipe(3, 0., -30.)),
            ("four fingers", |f| f.swipe(4, 0., -30.)),
            ("socket", |f| socket(f, r#"{"Field":{"what":"further"}}"#)),
        ],
    ),
    (
        "on to the world",
        |f| f.press(&[SUPER, Z]),
        &[
            ("key", |f| f.press(&[SUPER, Z])),
            ("wheel", |f| {
                wait(f, 210);
                with_super(f, |f| f.scroll(AxisSource::Wheel, 0., 15.));
            }),
            ("two fingers", |f| fingers(f, 3.)),
            ("pinch", |f| f.pinch(2, 0.5, false)),
            ("three fingers", |f| f.swipe(3, 0., -30.)),
            ("socket", |f| socket(f, r#"{"Field":{"what":"further"}}"#)),
        ],
    ),
    (
        "closer from the world",
        |f| {
            f.press(&[SUPER, Z]);
            f.press(&[SUPER, Z]);
        },
        &[
            ("key", |f| f.press(&[ENTER])),
            ("wheel", |f| {
                with_super(f, |f| f.scroll(AxisSource::Wheel, 0., -15.));
            }),
            ("click", |f| click(f, (300., 900.))),
            ("two fingers", |f| fingers(f, -3.)),
            ("pinch", |f| f.pinch(2, 2., false)),
            ("three fingers", |f| f.swipe(3, 0., 30.)),
            ("socket", |f| socket(f, r#"{"Field":{"what":"closer"}}"#)),
        ],
    ),
    (
        "closer from afar",
        |f| f.press(&[SUPER, Z]),
        &[
            ("key", |f| f.press(&[ENTER])),
            ("wheel", |f| {
                with_super(f, |f| f.scroll(AxisSource::Wheel, 0., -15.));
            }),
            ("click", |f| {
                let at = flare_at(f, 2);
                click(f, at);
            }),
            ("two fingers", |f| fingers(f, -3.)),
            ("pinch", |f| f.pinch(2, 2., false)),
            ("three fingers", |f| f.swipe(3, 0., 30.)),
            ("socket", |f| socket(f, r#"{"Field":{"what":"closer"}}"#)),
        ],
    ),
    (
        "back where you were",
        |f| {
            f.press(&[SUPER, Z]);
            f.press(&[LEFT]);
        },
        &[
            ("key", |f| f.press(&[ESCAPE])),
            ("click", |f| {
                let at = flare_at(f, 2);
                click(f, at);
            }),
            ("socket", |f| socket(f, r#"{"Field":{"what":"back"}}"#)),
        ],
    ),
    (
        "the Flare before",
        |_| (),
        &[
            ("key", |f| f.press(&[SUPER, PAGE_UP])),
            ("three fingers", |f| f.swipe(3, -40., 0.)),
            ("socket", |f| {
                socket(f, r#"{"FocusWorkspace":{"reference":{"Index":2}}}"#);
            }),
            ("from afar", |f| {
                f.press(&[SUPER, Z]);
                let at = flare_at(f, 1);
                click(f, at);
            }),
            ("from afar with keys", |f| {
                f.press(&[SUPER, Z]);
                let (there, here) = (flare_at(f, 1), flare_at(f, 2));
                // The one before in the same row, or the last one of the row above.
                assert!(there.1 < here.1 || there.0 < here.0);
                f.press(&[LEFT]);
                f.press(&[ENTER]);
            }),
        ],
    ),
    (
        "the Flare you came from",
        |f| {
            socket(f, r#"{"FocusWorkspace":{"reference":{"Index":1}}}"#);
            socket(f, r#"{"FocusWorkspace":{"reference":{"Index":3}}}"#);
        },
        &[
            ("key", |f| f.press(&[SUPER, GRAVE])),
            ("socket", |f| socket(f, r#"{"FocusWorkspacePrevious":{}}"#)),
            ("from afar", |f| {
                f.press(&[SUPER, Z]);
                let at = flare_at(f, 0);
                click(f, at);
            }),
        ],
    ),
    (
        "take the thing along, from afar",
        |f| f.press(&[SUPER, Z]),
        &[
            ("arrow", |f| f.press(&[SHIFT, LEFT])),
            ("key", |f| f.press(&[SUPER, SHIFT, PAGE_UP])),
            ("socket", |f| {
                let text = r#"{"MoveWindowToWorkspace":{"window_id":null,"reference":{"Index":2},"focus":true}}"#;
                socket(f, text);
            }),
        ],
    ),
    (
        "a new Flare",
        |_| (),
        &[
            ("key", |f| f.press(&[SUPER, N])),
            ("click", |f| {
                f.press(&[SUPER, Z]);
                let at = flare_at(f, 3);
                click(f, at);
            }),
            ("socket", |f| socket(f, r#"{"Field":{"what":"new-flare"}}"#)),
        ],
    ),
    (
        "delete a Flare",
        |f| f.press(&[SUPER, Z]),
        &[
            ("key", |f| f.press(&[DELETE])),
            ("right button", |f| {
                let at = ground_at(f, 2);
                hold_right(f, at);
            }),
            ("socket", |f| {
                socket(f, r#"{"Field":{"what":"delete-flare"}}"#);
            }),
            ("socket, with its id", |f| {
                let id = f.niri_state().field().flares[2].workspace;
                let text = format!(r#"{{"Field":{{"what":"delete-flare","id":{id}}}}}"#);
                socket(f, &text);
            }),
        ],
    ),
    (
        "bring it back",
        |f| {
            f.press(&[SUPER, Z]);
            f.press(&[DELETE]);
        },
        &[
            ("key", |f| f.press(&[SUPER, SHIFT, N])),
            ("socket", |f| {
                socket(f, r#"{"Field":{"what":"undelete-flare"}}"#);
            }),
        ],
    ),
];

/// "Every way leads to the same state: key, wheel, two fingers with Super (one step per movement),
/// pinch, click, IPC for each action."
#[test]
fn each_line_of_the_table() {
    let mut wrong = vec![];
    for (what, before, ways) in TABLE {
        let mut should: Option<(&str, String)> = None;
        for (way, go) in *ways {
            let (mut f, wins) = flares((1920, 1080), 1., &[4, 2, 2]);
            // What is said about reading is kept for each program, by its name.
            for win in wins.iter().flatten() {
                let toplevel = &window(&mut f, win).xdg_toplevel;
                toplevel.set_app_id(format!("app-{}", win.title));
                f.double_roundtrip(win.client);
            }
            // g in the middle, h was used before it.
            for title in ["h", "g"] {
                let id = id_of(&mut f, title);
                action(&mut f, niri_config::Action::FocusWindow(id));
            }
            before(&mut f);
            settle(&mut f, &wins.iter().flatten().collect::<Vec<_>>());
            // The first 250 ms after a swap a thing does not hear clicks.
            wait(&mut f, 270);
            let start = seen(&mut f);
            go(&mut f);
            let now = seen(&mut f);
            f.niri().layout.check();
            if now == start {
                wrong.push(format!("{what}, {way}: nothing happened\n{now}"));
            }
            match &should {
                None => should = Some((way, now)),
                Some((other, should)) if *should != now => {
                    wrong.push(format!("{what}\n{other}: {should}\n{way}: {now}"));
                }
                Some(_) => (),
            }
        }
    }
    assert!(wrong.is_empty(), "{}", wrong.join("\n\n"));
}

/// "One step per movement", and one movement ends with 250 ms without a tick.
#[test]
fn two_fingers_go_one_step_each_time() {
    let (mut f, _) = flares((1920, 1080), 1., &[2, 1]);
    let distance = |f: &mut Fixture| f.niri_state().field().distance;
    for (y, there) in [(3., 1), (3., 2), (-3., 1), (-3., 0)] {
        fingers(&mut f, y);
        assert_eq!(distance(&mut f), there);
        wait(&mut f, 260);
    }
    // A short stop inside of a movement is not its end.
    fingers(&mut f, 3.);
    wait(&mut f, 120);
    fingers(&mut f, 3.);
    assert_eq!(distance(&mut f), 1);
}

/// "A cancelled pinch goes back", from each distance, whatever the fingers did before.
#[test]
fn a_pinch_that_is_taken_back() {
    let (mut f, _) = flares((1920, 1080), 1., &[3, 2, 1]);
    for start in 0..=2 {
        f.niri().layout.go_to_distance(start);
        let before = seen(&mut f);
        for scales in [
            &[0.3][..],
            &[4.],
            &[0.4, 1.1],
            &[2.5, 0.2, 5.],
            &[0.7, 0.01],
        ] {
            for (i, scale) in scales.iter().enumerate() {
                f.pinch_to(3, *scale);
                if i + 1 < scales.len() {
                    f.lift(true);
                    assert_eq!(seen(&mut f), before, "{scales:?} from {start}");
                }
            }
            f.lift(true);
            assert_eq!(seen(&mut f), before, "{scales:?} from {start}");
        }
    }
}

/// "List of actions, each with a key and an IPC word; one missing fails the build." The match has
/// no "everything else". The key is looked up as the engine itself does it.
#[test]
fn each_word_has_a_key() {
    use niri_config::{Action, BoundAction};
    let config = Config::parse_mem(CONFIG).unwrap();
    let is_bound = |what: What| {
        let mut binds = config.binds.0.iter();
        binds.any(|bind| matches!(bind.action, BoundAction::Press(Action::Field(x, None, None)) if x == what))
    };
    let words = "?".parse::<What>().unwrap_err().to_string();
    let words = words.split('`').skip(3).step_by(2);
    let mut count = 0;
    for word in words {
        count += 1;
        let what: What = word.parse().unwrap();
        let needs_key = match what {
            What::Tab | What::TabBack => true,
            What::Left | What::Right | What::Up | What::Down => true,
            What::ToLeft | What::ToRight | What::ToUp | What::ToDown => true,
            What::Home1 | What::Home2 | What::Home3 | What::Home4 | What::Home5 => true,
            What::Home6 | What::Home7 | What::Home8 | What::Home9 => true,
            What::Pair | What::PairHere | What::Wide | What::HoldClose | What::Read => true,
            What::Further | What::Closer | What::ScrollFurther | What::ScrollCloser => true,
            What::NewFlare | What::UndeleteFlare => true,
            // Escape and Delete, and only from afar.
            What::Back | What::DeleteFlare => false,
            // With a place that only a program can name.
            What::Home => false,
            // Hers.
            What::Hold | What::LetGo | What::Stop => false,
            What::Free => true,
            What::Meter | What::Guest => false,
        };
        assert_eq!(is_bound(what), needs_key, "{word}");
        let text = format!(r#"{{"Field":{{"what":"{word}"}}}}"#);
        serde_json::from_str::<niri_ipc::Action>(&text).unwrap();
    }
    assert!(count > 30, "{count}");
}

/// The Flares of a screen.
fn on<'a>(
    layout: &'a Layout<Mapped>,
    output: &'a Output,
) -> impl Iterator<Item = &'a Workspace<Mapped>> {
    let is_here = move |mon: &Monitor<Mapped>| mon.output() == output;
    let flares = layout.workspaces();
    let flares = flares.filter(move |(mon, ..)| mon.is_some_and(is_here));
    flares.map(|(_, _, ws)| ws)
}

/// The four corners of each Flare on the screen at this moment, and at the end of its way.
fn corners(f: &mut Fixture) -> [Vec<[Point<f64, Logical>; 4]>; 2] {
    let output = f.niri().layout.active_output().unwrap().clone();
    let count = on(&f.niri().layout, &output).count();
    let mon = f.niri().layout.active_monitor_ref().unwrap();
    let corners = |rect: Rectangle<f64, Logical>| {
        let (w, h) = (rect.size.w, rect.size.h);
        [(0., 0.), (w, 0.), (0., h), (w, h)].map(|x| rect.loc + Point::from(x))
    };
    let now = mon.workspaces_render_geo().take(count).map(corners);
    let end = (0..count).map(|idx| corners(mon.flare_rect(idx)));
    [now.collect(), end.collect()]
}

/// How far a point is from the line between two others.
fn off(point: Point<f64, Logical>, a: Point<f64, Logical>, b: Point<f64, Logical>) -> f64 {
    let (way, rest) = (b - a, point - a);
    let long = way.x.hypot(way.y);
    if long < 1. {
        return rest.x.hypot(rest.y);
    }
    (way.x * rest.y - way.y * rest.x).abs() / long
}

/// "The way in is straight: from far into any Flare each corner stays on its line within 1 px",
/// with keys, a click and the fingers.
#[test]
fn from_afar_into_each_flare() {
    let mut most = [vec![], vec![]];
    for (size, scale) in [
        ((2560, 1600), 1.5),
        ((1920, 1080), 1.),
        ((1080, 1920), 1.25),
    ] {
        for count in [1, 3, 11] {
            let (mut f, _) = flares(size, scale, &vec![1; count]);
            for idx in [0, count - 1, count] {
                for way in 0..4 {
                    f.niri().layout.go_to_distance(1);
                    let at = flare_at(&mut f, idx);
                    let [_, far] = corners(&mut f);
                    if way > 0 {
                        // One walks there first, and does not wait for anything.
                        let text = format!(
                            r#"{{"FocusWorkspace":{{"reference":{{"Index":{}}}}}}}"#,
                            idx + 1
                        );
                        socket(&mut f, &text);
                    }
                    match way {
                        0 => click(&mut f, at),
                        1 => f.press(&[ENTER]),
                        2 => f.pinch_to(3, 1.6),
                        _ => word(&mut f, What::Closer),
                    }
                    let mut now = vec![];
                    for step in 0..16 {
                        f.niri().advance_animations();
                        now.push(corners(&mut f)[0].clone());
                        if way == 2 && step == 8 {
                            f.lift(false);
                        }
                        wait(&mut f, 8);
                    }
                    f.niri_complete_animations();
                    let [there, near] = corners(&mut f);
                    let here = there[idx][0];
                    assert_eq!((here.x, here.y), (0., 0.), "{idx} of {count}, way {way}");
                    let mut last = f64::MAX;
                    for now in now {
                        for (i, now) in now.iter().enumerate() {
                            for corner in 0..4 {
                                let off = off(now[corner], far[i][corner], near[i][corner]);
                                let px = off * scale;
                                most[usize::from(i == idx)].push(px);
                                assert!(px <= 1., "{px} px, {i} of {count} to {idx}, way {way}");
                            }
                        }
                        // And never back again.
                        let rest = now[idx][3] - near[idx][3];
                        let rest = rest.x.hypot(rest.y);
                        assert!(
                            rest <= last + 0.6,
                            "{last} {rest}, {idx} of {count}, way {way}"
                        );
                        last = rest;
                    }
                }
            }
        }
    }
    let most = most.map(|px| px.into_iter().fold(0., f64::max));
    println!("{most:?} px from the line, the others and the one");
}

/// No two Flares of a screen lie on one place, and none is lost.
fn apart(f: &mut Fixture, note: &str) {
    f.niri().layout.check();
    settle(f, &[]);
    let layout = &f.niri().layout;
    for mon in layout.monitors() {
        let here: Vec<_> = on(layout, mon.output()).collect();
        let count = here.len();
        let deleted = |idx: usize| mon.is_deleted(here[idx].id());
        let rects: Vec<_> = mon.workspaces_render_geo().take(count).collect();
        for a in 0..count {
            for b in 0..a {
                if !deleted(a) && !deleted(b) {
                    assert!(!rects[a].overlaps(rects[b]), "{a} {b} {rects:?} {note}");
                }
            }
        }
        let last = here.last().unwrap();
        assert!(!last.has_windows() && last.name().is_none(), "{note}");
    }
}

fn all_titles(f: &mut Fixture) -> Vec<String> {
    let mut all: Vec<_> = f.niri().layout.windows().map(|(_, x)| title(x)).collect();
    all.sort();
    all
}

/// "Screen pulled out and in with far open: no two on one place."
#[test]
fn a_screen_goes_and_comes_from_afar() {
    for distance in 0..=2 {
        for which in 1..=2 {
            let (mut f, _) = flares((1920, 1080), 1., &[2, 1, 3]);
            f.add_output(2, (1280, 1024));
            f.niri_focus_output(2);
            for title in ["X", "Y"] {
                word(&mut f, What::NewFlare);
                open(&mut f, title);
            }
            f.niri().layout.go_to_distance(distance);
            apart(&mut f, "before");
            let (before, titles) = (seen(&mut f), all_titles(&mut f));
            let output = f.niri_output(which);
            f.niri().remove_output(&output);
            f.niri_state().refresh_and_flush_clients();
            wait(&mut f, 60);
            apart(&mut f, "out");
            assert_eq!(all_titles(&mut f), titles);
            let now = f.niri_state().field();
            assert_eq!(
                now.distance, distance,
                "one distance for all, screen {which}"
            );
            // In again.
            let size = if which == 1 {
                (1920, 1080)
            } else {
                (1280, 1024)
            };
            f.add_output(which, size);
            wait(&mut f, 60);
            apart(&mut f, "in");
            assert_eq!(all_titles(&mut f), titles);
            assert_eq!(f.niri_state().field().distance, distance);
            // Each has its own again, in whatever order the screens are.
            let mut lines = [before, seen(&mut f)].map(|text| {
                let lines = text.lines().skip(1).filter(|line| line.contains('@'));
                let lines = lines.map(|line| line.trim_start_matches(['*', ' ']).to_owned());
                lines.collect::<Vec<_>>()
            });
            lines.iter_mut().for_each(|lines| lines.sort());
            assert_eq!(lines[0], lines[1], "screen {which} at {distance}");
        }
    }
}

/// "Delete, bring back: same process ids." Here the same windows, in the same homes, still open and
/// never asked to close.
#[test]
fn what_was_deleted_is_the_same_as_before() {
    let (mut f, wins) = flares((1920, 1080), 1., &[2, 4, 1]);
    socket(&mut f, r#"{"FocusWorkspace":{"reference":{"Index":2}}}"#);
    word(&mut f, What::Pair);
    word(&mut f, What::Further);
    settle(&mut f, &wins.iter().flatten().collect::<Vec<_>>());
    let ids = |f: &mut Fixture| {
        let windows = f.niri().layout.windows();
        let mut ids: Vec<_> = windows.map(|(_, x)| (title(x), x.id().get())).collect();
        ids.sort();
        ids
    };
    let (before, numbers) = (seen(&mut f), ids(&mut f));
    word(&mut f, What::DeleteFlare);
    assert_ne!(seen(&mut f), before);
    apart(&mut f, "deleted");
    wait(&mut f, 500);
    f.press(&[SUPER, SHIFT, N]);
    assert_eq!(ids(&mut f), numbers);
    let lines = |text: String| {
        let lines = text.lines().skip(1).map(|line| line[1..].to_owned());
        lines.collect::<Vec<_>>()
    };
    assert_eq!(lines(seen(&mut f)), lines(before));
    wait(&mut f, 10_500);
    assert_eq!(ids(&mut f), numbers);
    for win in wins.iter().flatten() {
        assert!(!shall_close(&mut f, win), "{}", win.title);
    }
}

/// "Name the last Flare of the other screen: an empty one is still there."
#[test]
fn a_name_for_the_last_one_of_the_other_screen() {
    let (mut f, _) = flares((1920, 1080), 1., &[2, 1]);
    f.add_output(2, (1280, 1024));
    for (active, other) in [(1, 2), (2, 1)] {
        f.niri_focus_output(active);
        let output = f.niri_output(other);
        let ids = |f: &mut Fixture| {
            let ids = on(&f.niri().layout, &output).map(|ws| ws.id().get());
            ids.collect::<Vec<_>>()
        };
        let before = ids(&mut f);
        let id = before.last().unwrap();
        let text =
            format!(r#"{{"SetWorkspaceName":{{"name":"n{other}","workspace":{{"Id":{id}}}}}}}"#);
        socket(&mut f, &text);
        apart(&mut f, "named");
        let after = ids(&mut f);
        assert_eq!(after[..before.len()], before);
        assert_eq!(after.len(), before.len() + 1);
    }
}

/// Far drag, "drag it over": onto a Flare, onto the empty place, and to nowhere.
#[test]
fn a_thing_is_carried_over_from_afar() {
    let (mut f, wins) = flares((1920, 1080), 1., &[3, 2]);
    word(&mut f, What::Further);
    settle(&mut f, &wins.iter().flatten().collect::<Vec<_>>());
    let titles = all_titles(&mut f);
    let who = |f: &mut Fixture, idx: usize| {
        let output = f.niri_output(1);
        let flare = on(&f.niri().layout, &output).nth(idx).unwrap();
        let mut titles: Vec<_> = flare.windows().map(title).collect();
        titles.sort();
        titles
    };
    let before = seen(&mut f);
    // Beside the grid there is nothing.
    let from = flare_at(&mut f, 1);
    carry(&mut f, from, (from.0, 1075.));
    assert_eq!(seen(&mut f), before);
    let to = flare_at(&mut f, 0);
    carry(&mut f, from, to);
    apart(&mut f, "over");
    assert_eq!((who(&mut f, 0).len(), who(&mut f, 1).len()), (4, 1));
    let from = flare_at(&mut f, 0);
    let to = flare_at(&mut f, 2);
    carry(&mut f, from, to);
    apart(&mut f, "to the empty one");
    assert_eq!((who(&mut f, 0).len(), who(&mut f, 2).len()), (3, 1));
    assert_eq!(all_titles(&mut f), titles);
}
