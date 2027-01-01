//! Where the parts of the field meet: small pictures, the three distances, and Astrid's hand.

use std::iter::zip;

use niri_ipc::field::Rect;

use super::drawn::paint::text;
use super::drawn::*;
use super::far::*;
use super::hand::*;
use super::promises::close;
use super::*;

fn middle_of(rect: Rect) -> (f64, f64) {
    (rect.x + rect.width / 2., rect.y + rect.height / 2.)
}

/// The person rests, and she asks for a window.
fn hold_after_a_pause(f: &mut Fixture, win: &Win) -> bool {
    f.niri_state().pause();
    hold(f, win)
}

/// Two Flares with these windows, and the person is in the second one.
fn two_flares(f: &mut Fixture) -> [Win; 4] {
    let [a, b] = ["a", "b"].map(|title| open(f, title));
    word(f, What::NewFlare);
    let [c, d] = ["c", "d"].map(|title| open(f, title));
    let wins = [a, b, c, d];
    settle(f, &wins.each_ref());
    wins
}

/// The thing in the hand and where it is drawn.
fn in_hand(f: &mut Fixture, win: &Win) -> Option<Rect> {
    let mut flares = f.niri().layout.workspaces();
    flares.find_map(|(_, _, ws)| {
        let mapped = ws.windows().find(|mapped| title(mapped) == win.title)?;
        let rect = ws.field().in_hand(&mapped.window)?.1.rect;
        Some(Rect {
            x: rect.loc.x,
            y: rect.loc.y,
            width: rect.size.w,
            height: rect.size.h,
        })
    })
}

/// She asks for a window while the person looks at all Flares or at the world.
#[test]
fn a_hold_from_afar_goes_to_her_window() {
    for steps in 1..=2 {
        let mut f = set_up();
        let wins = two_flares(&mut f);
        for _ in 0..steps {
            word(&mut f, What::Further);
        }
        settle(&mut f, &[]);
        // One that rests in the other Flare.
        assert!(hold_after_a_pause(&mut f, &wins[1]), "{steps}");
        assert_eq!((present(&mut f), distance(&mut f)), (0, 0));
        assert_eq!(
            (middle(&mut f), keys(&mut f)),
            (vec!["b".into()], "b".into())
        );
        // The key that takes the window back does nothing else.
        settle(&mut f, &[]);
        f.press(&[ESCAPE]);
        assert_eq!(
            (held(&mut f), present(&mut f), distance(&mut f)),
            (None, 0, 0)
        );
        f.press(&[SUPER, GRAVE]);
        assert_eq!(present(&mut f), 1);
    }
}

/// What the person has thrown away does not come back because she wants to work in it.
#[test]
fn she_does_not_bring_back_a_deleted_flare() {
    let mut f = set_up();
    let wins = two_flares(&mut f);
    assert!(hold_after_a_pause(&mut f, &wins[2]));
    // Not a key: somebody told the Line to do it.
    word(&mut f, What::DeleteFlare);
    assert_eq!(held(&mut f), None);
    let is_deleted = |f: &mut Fixture| flare_of(f, &wins[2]).deleted;
    assert!(is_deleted(&mut f));
    for win in &wins[2..] {
        assert!(!hold_after_a_pause(&mut f, win));
        assert!(is_deleted(&mut f));
    }
    assert_eq!(present(&mut f), 0);
    word(&mut f, What::UndeleteFlare);
    assert!(hold_after_a_pause(&mut f, &wins[2]));
}

/// Fingers that lie still on the glass hold the picture between two distances.
#[test]
fn she_does_not_take_the_view_out_of_the_fingers() {
    let mut f = set_up();
    let wins = two_flares(&mut f);
    f.pinch_to(3, 0.7);
    assert!(!hold_after_a_pause(&mut f, &wins[0]));
    assert_eq!(present(&mut f), 1);
    f.lift(false);
    settle(&mut f, &[]);
    assert!(hold_after_a_pause(&mut f, &wins[0]));
}

/// Escape puts back what is in the hand, and nothing else happens when the button is let go.
#[test]
fn escape_puts_back_what_is_carried() {
    let mut f = set_up();
    let wins = two_flares(&mut f);
    word(&mut f, What::Further);
    let before = state(&mut f);
    let from = middle_of(before.flares[1].rect);
    let to = middle_of(before.flares[0].rect);
    f.point_at(from.0, from.1);
    f.button(BUTTON_LEFT, true);
    f.point_at(from.0 - 100., from.1);
    f.point_at(to.0, to.1);
    assert!(in_hand(&mut f, &wins[2]).is_some());
    // And up again: since niri 26.12 the press of a key that is down already is dropped.
    f.press(&[ESCAPE]);
    assert!(in_hand(&mut f, &wins[2]).is_none());
    f.point_at(to.0 + 20., to.1);
    f.button(BUTTON_LEFT, false);
    assert_eq!(state(&mut f), before);

    // With empty hands it goes back to the Flare.
    f.press(&[ESCAPE]);
    assert_eq!((present(&mut f), distance(&mut f)), (1, 0));
}

/// A second of Escape stops her while the hands are full, too.
#[test]
fn escape_stops_her_whatever_the_hands_do() {
    let start: [fn(&mut Fixture); 3] = [
        |f| {
            word(f, What::Further);
            settle(f, &[]);
            let rect = f.niri_state().field().flares[1].rect;
            let (x, y) = middle_of(rect);
            f.point_at(x, y);
            f.button(BUTTON_LEFT, true);
            f.point_at(x - 100., y);
        },
        |f| {
            f.key(SUPER, true);
            f.point_at(960., 500.);
            f.button(BUTTON_LEFT, true);
            f.point_at(860., 500.);
        },
        |f| f.pinch_to(3, 0.7),
    ];
    for (i, start) in start.into_iter().enumerate() {
        let mut f = set_up_with("true", "false");
        let wins = two_flares(&mut f);
        start(&mut f);
        f.key(ESCAPE, true);
        wait(&mut f, 1050);
        assert!(is_stopped(&mut f), "{i}");
        f.key(ESCAPE, false);
        f.key(SUPER, false);
        f.button(BUTTON_LEFT, false);
        f.lift(false);
        settle(&mut f, &wins.each_ref());
        assert!(!hold_after_a_pause(&mut f, &wins[0]), "{i}");
        assert!(in_hand(&mut f, &wins[2]).is_none(), "{i}");
    }
}

/// Escape goes back to the Flare although the fingers still lie there, and it stays so when the
/// touchpad takes the pinch back.
#[test]
fn escape_wins_over_a_pinch() {
    for is_cancelled in [false, true] {
        let mut f = set_up();
        two_flares(&mut f);
        word(&mut f, What::Further);
        settle(&mut f, &[]);
        f.pinch_to(3, 1.2);
        f.press(&[ESCAPE]);
        assert_eq!(distance(&mut f), 0);
        f.lift(is_cancelled);
        assert_eq!(distance(&mut f), 0, "{is_cancelled}");
        settle(&mut f, &[]);
        assert_eq!((present(&mut f), distance(&mut f)), (1, 0));
    }
}

/// The picture follows the fingers and waits for them. That is not a picture that came too late.
#[test]
fn the_meter_does_not_blame_the_fingers() {
    let mut f = set_up();
    two_flares(&mut f);
    let shown = |f: &mut Fixture, refreshes: &[u32]| {
        for refreshes in refreshes {
            f.niri_state().refresh_and_flush_clients();
            f.niri().field.pace.shown(*refreshes);
        }
        f.niri().field.pace.moving()
    };
    f.niri().field.pace.meter();
    f.pinch_to(3, 0.7);
    assert_eq!(shown(&mut f, &[1, 9, 9]), (0, 0));
    // Now the engine moves it alone.
    f.lift(false);
    assert_eq!(shown(&mut f, &[9, 1, 3]), (2, 2));
}

/// The text of the thing in the hand is drawn as well as at rest, and nothing goes on drawing for
/// it.
#[test]
fn egl_the_hand_is_as_sharp_as_the_rest() {
    let mut f = stage((1920, 1200), 1.5, "");
    let wins = ["a", "b", "c", "d"].map(|title| open(&mut f, title));
    settle(&mut f, &wins.each_ref());
    let size = pixels(&mut f, &wins[0]);
    let page = text(size, 21., 3);
    for win in &wins {
        let mut painter = paint::Painter::new(&mut f, win);
        painter.add(&mut f, size, &page);
        painter.show(&mut f, (0, 0, size.0, size.1));
        f.double_roundtrip(win.client);
    }
    // One comes back from another Flare, and takes it before all small pictures are made again.
    word(&mut f, What::NewFlare);
    settle(&mut f, &[]);
    f.press(&[SUPER, PAGE_UP]);
    settle(&mut f, &[]);
    frame(&mut f);
    assert!(f.niri().layout.tend_pictures());
    let from = centre(&mut f, &wins[3]);
    f.key(SUPER, true);
    f.point_at(from.0, from.1);
    f.button(BUTTON_LEFT, true);
    f.point_at(from.0 - 60., from.1 + 40.);
    settle(&mut f, &[]);
    let picture = ready_frame(&mut f);
    picture.save("in-hand.ppm");
    let rect = in_hand(&mut f, &wins[3]).unwrap();
    let off = error(&picture, &page, size, rect, 1.);
    println!(
        "in the hand at {:.3}: {off:.2}",
        rect.width * 1.5 / f64::from(size.0)
    );
    assert!(!f.niri().layout.tend_pictures(), "it draws for ever");
    assert!(off < 10., "{off}");

    // The hand goes to the empty Flare. What it carries is still seen, and so its picture stays.
    f.press(&[PAGE_DOWN]);
    settle(&mut f, &[]);
    ready_frame(&mut f);
    f.niri().layout.tend_pictures();
    assert!(in_hand(&mut f, &wins[3]).is_some());
    let mut windows = f.niri().layout.workspaces().flat_map(|(_, _, ws)| {
        let windows = ws.windows();
        windows.map(move |x| (title(x), ws.field().picture(&x.window).is_some()))
    });
    assert!(windows.all(|(title, keeps)| keeps == (title == "d")));
}

/// A Flare that comes into sight again shows its old pictures first, and only one is drawn again for
/// each frame, or a whole column would make the zoom stumble.
#[test]
fn egl_what_comes_back_takes_turns() {
    let mut f = stage((960, 600), 1., "");
    let mut wins = Vec::from(["a", "b", "c", "d", "e", "f"].map(|title| open(&mut f, title)));
    word(&mut f, What::NewFlare);
    wins.push(open(&mut f, "g"));
    let mut painters = painters(&mut f, &wins.iter().collect::<Vec<_>>());
    word(&mut f, What::Further);
    settle(&mut f, &[]);
    ready_frame(&mut f);
    let pictures = |f: &mut Fixture| {
        let flares = f.niri().layout.workspaces();
        let (_, _, ws) = flares.into_iter().next().unwrap();
        let of = |mapped: &Mapped| ws.field().picture(&mapped.window);
        ws.windows().map(of).collect::<Vec<_>>()
    };
    let is_seen = |f: &mut Fixture| {
        let mon = f.niri().layout.active_monitor_ref().unwrap();
        mon.workspaces_with_render_geo()
            .any(|(ws, _)| ws.windows().count() > 1)
    };

    word(&mut f, What::Closer);
    while is_seen(&mut f) {
        frame(&mut f);
        f.niri().layout.tend_pictures();
    }
    let old = pictures(&mut f);
    assert!(old.iter().all(Option::is_some) && f.niri().layout.is_field_moving());
    for painter in &mut painters {
        painter.show(&mut f, (0, 0, 8, 8));
        f.double_roundtrip(painter.win.client);
    }
    word(&mut f, What::Further);
    let mut before = old.clone();
    while f.niri().layout.is_field_moving() || f.niri().layout.tend_pictures() {
        frame(&mut f);
        let now = pictures(&mut f);
        let drawn = zip(&before, &now).filter(|(a, b)| a != b).count();
        assert!(drawn < 3, "{drawn} at once");
        before = now;
    }
    assert!(zip(&old, &before).all(|(a, b)| a != b), "forgotten");
    check_picture(&mut f, "back");
}

/// From afar the middle of no Flare is better than what rests, and nobody waits. What was deleted
/// draws only once a second, until it comes back.
#[test]
fn egl_pace_of_all_flares() {
    let mut f = stage((640, 400), 1., "");
    let wins = two_flares(&mut f);
    let mut painters = painters(&mut f, &wins.each_ref());
    fn is_unseen(rate: &Rate) -> bool {
        rate.second < 2.5
    }
    let mut check = |f: &mut Fixture, is_right: fn(&[Rate]) -> bool| {
        settle(f, &[]);
        let rates = play(f, &mut painters, 1500, None);
        assert!(is_right(&rates), "{rates:?}");
    };
    // c is in the middle, d rests, and the others are in the Flare that nobody sees.
    check(&mut f, |rates| {
        rates[..2].iter().all(is_unseen) && rates[2].is_full() && rates[3].is_paced()
    });
    word(&mut f, What::Further);
    check(&mut f, |rates| rates.iter().all(Rate::is_paced));
    // The hand does not stop a film.
    let (x, y) = middle_of(seen_now(&mut f, &wins[0]));
    f.point_at(x, y);
    f.button(BUTTON_LEFT, true);
    f.point_at(x + 60., y + 90.);
    assert!(in_hand(&mut f, &wins[0]).is_some());
    check(&mut f, |rates| rates.iter().all(Rate::is_paced));
    f.press(&[ESCAPE]);
    f.button(BUTTON_LEFT, false);
    word(&mut f, What::DeleteFlare);
    check(&mut f, |rates| {
        rates[..2].iter().all(Rate::is_paced) && rates[2..].iter().all(is_unseen)
    });
    word(&mut f, What::UndeleteFlare);
    check(&mut f, |rates| rates.iter().all(Rate::is_paced));
    // The world hides all of them.
    word(&mut f, What::Further);
    check(&mut f, |rates| rates.iter().all(is_unseen));
}

/// Where a thing is drawn at this moment, on the screen.
fn seen_now(f: &mut Fixture, win: &Win) -> Rect {
    let place = drawn(f, win).rect;
    let mon = f.niri().layout.active_monitor_ref().unwrap();
    let mut flares = mon.workspaces_with_render_geo();
    let is_here = |mapped: &Mapped| title(mapped) == win.title;
    let (_, flare) = flares.find(|(ws, _)| ws.windows().any(is_here)).unwrap();
    let zoom = mon.overview_zoom();
    Rect {
        x: flare.loc.x + place.loc.x * zoom,
        y: flare.loc.y + place.loc.y * zoom,
        width: place.size.w * zoom,
        height: place.size.h * zoom,
    }
}

/// How many sides of a thing have this colour, so many pixels outside of its edge or, below zero,
/// inside. At scale 1.5.
fn sides(f: &mut Fixture, picture: &Picture, win: &Win, color: [u8; 3], px: &[f64]) -> usize {
    let Rect {
        x,
        y,
        width,
        height,
    } = seen_now(f, win);
    let (cx, cy) = (x + width / 2., y + height / 2.);
    let is_there = |(side_x, side_y): &(f64, f64)| {
        px.iter().any(|px| {
            let x = cx * 1.5 + side_x * (width * 0.75 + px);
            let y = cy * 1.5 + side_y * (height * 0.75 + px);
            let px = picture.at(x as usize, y as usize);
            px.iter().zip(color).all(|(a, b)| a.abs_diff(b) < 25)
        })
    };
    let sides = [(-1., 0.), (1., 0.), (0., -1.), (0., 1.)];
    sides.iter().filter(|side| is_there(side)).count()
}

const GOLD: [u8; 3] = [216, 181, 106];
/// A line is one pixel wide from afar, and where that is depends on the rounding.
const EDGE: [f64; 3] = [0., 1., 2.];

/// The gold frame stands around her window on the whole way in from afar, however small that is
/// drawn, and in a pair around one of the two.
#[test]
fn egl_the_frame_goes_along() {
    let mut f = stage((1920, 1200), 1.5, "");
    let wins = two_flares(&mut f);
    let colors = [[200, 0, 0], [0, 0, 200], [0, 120, 0], [90, 90, 90]];
    for (win, rgb) in wins.iter().zip(colors) {
        color(&mut f, win, rgb);
    }
    word(&mut f, What::Further);
    settle(&mut f, &[]);
    let picture = ready_frame(&mut f);
    picture.save("lines.ppm");
    // Each middle has its thin edge as from near. What rests there is too small for one.
    let edges = [0, 1, 2, 3].map(|i| sides(&mut f, &picture, &wins[i], [38, 38, 47], &EDGE));
    assert_eq!(edges, [4, 0, 4, 0]);
    assert!(hold_after_a_pause(&mut f, &wins[1]));
    let mut zooms = vec![];
    for i in 0..12 {
        // The first look comes early: on a busy computer it comes late enough by itself.
        wait(&mut f, if i == 0 { 5 } else { 25 });
        let picture = frame(&mut f);
        zooms.push(seen_now(&mut f, &wins[1]).width / f64::from(1264));
        let is_gold = sides(&mut f, &picture, &wins[1], GOLD, &EDGE);
        let is_drawn = sides(&mut f, &picture, &wins[1], colors[1], &[-6.]);
        assert_eq!((is_gold, is_drawn), (4, 4), "{zooms:?}");
    }
    // It was drawn from the kept picture at first, and then directly.
    assert!(zooms[0] < 0.5 && zooms[11] > 0.5, "{zooms:?}");

    // Beside another one. The frame is only for hers.
    word(&mut f, What::Pair);
    for is_there in [false, true] {
        if is_there {
            settle(&mut f, &wins.each_ref());
        }
        for (win, rgb) in wins.iter().zip(colors).take(2) {
            color(&mut f, win, rgb);
        }
        let picture = ready_frame(&mut f);
        picture.save(&format!("frame-pair-{is_there}.ppm"));
        let gold = [0, 1].map(|i| sides(&mut f, &picture, &wins[i], GOLD, &EDGE));
        assert_eq!(gold, [0, 4]);
    }
    assert!(held(&mut f).is_some());
}

/// Whatever comes together on the screen: drawn only where it changed, it is what somebody sees who
/// draws all of it.
#[test]
fn egl_nothing_is_forgotten_on_the_screen() {
    let mut f = stage((1920, 1200), 1.5, "");
    let [a, b, c] = ["a", "b", "c"].map(|title| open(&mut f, title));
    word(&mut f, What::NewFlare);
    let wins = [a, b, c, open(&mut f, "d"), open(&mut f, "e")];
    settle(&mut f, &wins.each_ref());
    let (w, h) = pixels(&mut f, &wins[0]);
    let mut painters = vec![];
    for (i, win) in wins.iter().enumerate() {
        let mut painter = paint::Painter::new(&mut f, win);
        for page in 0..2 {
            painter.add(&mut f, (w, h), &text((w, h), 21., i * 9 + page));
        }
        painter.show(&mut f, (0, 0, w, h));
        painters.push(painter);
    }

    type Step = (&'static str, fn(&mut Fixture, &[Win; 5]));
    let steps: [Step; 14] = [
        ("hold", |f, wins| assert!(hold_after_a_pause(f, &wins[4]))),
        ("far", |f, _| word(f, What::Further)),
        ("take", |f, wins| {
            let (x, y) = middle_of(seen_now(f, &wins[0]));
            f.point_at(x, y);
            f.button(BUTTON_LEFT, true);
            f.point_at(x + 60., y + 90.);
            assert!(in_hand(f, &wins[0]).is_some());
        }),
        ("carry", |f, wins| {
            let (x, y) = middle_of(seen_now(f, &wins[3]));
            f.point_at(x, y);
        }),
        ("put back", |f, _| f.press(&[ESCAPE])),
        ("take again", |f, wins| {
            f.button(BUTTON_LEFT, false);
            let (x, y) = middle_of(seen_now(f, &wins[1]));
            f.point_at(x, y);
            f.button(BUTTON_LEFT, true);
            f.point_at(x + 300., y + 200.);
        }),
        ("drop", |f, wins| {
            let (x, y) = middle_of(seen_now(f, &wins[4]));
            f.point_at(x, y);
            f.button(BUTTON_LEFT, false);
        }),
        ("hold from afar", |f, wins| {
            assert!(hold_after_a_pause(f, &wins[2]))
        }),
        ("Escape", |f, _| {
            f.key(ESCAPE, true);
            // The frame fades.
            wait(f, 380);
            frame(f);
            wait(f, 60);
            check_picture(f, "fade");
        }),
        ("far again", |f, _| {
            f.key(ESCAPE, false);
            word(f, What::Further);
        }),
        ("delete", |f, _| word(f, What::DeleteFlare)),
        ("bring back", |f, _| word(f, What::UndeleteFlare)),
        ("world", |f, _| word(f, What::Further)),
        ("in", |f, _| word(f, What::Back)),
    ];
    for (i, (what, step)) in steps.into_iter().enumerate() {
        step(&mut f, &wins);
        for turn in 0..10 {
            painters[(i + turn) % 5].show(&mut f, (0, 0, w, h));
            wait(&mut f, 40);
            frame(&mut f);
            if turn % 5 == 4 {
                check_picture(&mut f, &format!("{what}-{turn}"));
            }
        }
    }
}

/// What is true at every moment, whatever the person, the programs and Astrid do.
fn check(f: &mut Fixture, wins: &[Win]) {
    f.niri().layout.check();
    let field = f.niri_state().field();
    let mut ids: Vec<_> = f
        .niri()
        .layout
        .windows()
        .map(|(_, x)| x.id().get())
        .collect();
    let mut things: Vec<_> = field
        .flares
        .iter()
        .flat_map(|flare| &flare.things)
        .map(|thing| thing.id)
        .collect();
    ids.sort();
    things.sort();
    assert_eq!((things.len(), things), (wins.len(), ids));
    let shown: Vec<_> = field.flares.iter().filter(|x| !x.deleted).collect();
    for (i, a) in shown.iter().enumerate() {
        for b in &shown[i + 1..] {
            let is_beside = a.rect.x + a.rect.width <= b.rect.x + 1.
                || b.rect.x + b.rect.width <= a.rect.x + 1.;
            let is_below = a.rect.y + a.rect.height <= b.rect.y + 1.
                || b.rect.y + b.rect.height <= a.rect.y + 1.;
            assert!(is_beside || is_below, "{a:?} and {b:?}");
        }
    }

    let Some(held) = field.held else {
        return;
    };
    // What she holds is in front of the person, and she has the keys there.
    assert!(!field.stopped && field.distance == 0);
    assert!(!f.niri().layout.is_in_fingers());
    let flare = shown.iter().find(|x| x.things.iter().any(|x| x.id == held));
    assert!(flare.is_some_and(|flare| flare.middle.contains(&held)));
    let has_keys = f.niri().layout.focus().map(|x| x.id().get());
    assert_eq!(has_keys, Some(held));
}

/// Hands on all devices, words, programs that come and go, and Astrid, in any order.
fn play_around(seed: u64) {
    const KEYS: [&[u32]; 24] = [
        &[ESCAPE],
        &[ENTER],
        &[TAB],
        &[LEFT],
        &[RIGHT],
        &[DELETE],
        &[SHIFT, RIGHT],
        &[SUPER, TAB],
        &[SUPER, ONE],
        &[SUPER, ONE + 2],
        &[SUPER, LEFT],
        &[SUPER, SHIFT, DOWN],
        &[SUPER, ENTER],
        &[SUPER, F],
        &[SUPER, SHIFT, F],
        &[SUPER, Z],
        &[SUPER, Z],
        &[SUPER, N],
        &[SUPER, SHIFT, N],
        &[SUPER, GRAVE],
        &[SUPER, PAGE_UP],
        &[SUPER, SHIFT, PAGE_DOWN],
        &[SUPER, R],
        &[SUPER, W],
    ];
    const WORDS: [What; 9] = [
        What::Further,
        What::Closer,
        What::Back,
        What::Tab,
        What::Pair,
        What::NewFlare,
        What::DeleteFlare,
        What::UndeleteFlare,
        What::LetGo,
    ];
    let mut f = stage((1280, 800), 1., "");
    let her = Her::new(&mut f);
    let mut dice = Dice(seed * 0x9e37_79b9 + 1);
    let mut wins: Vec<Win> = vec![];
    let mut titles = TITLES.iter();
    for step in 1..=250 {
        let what = dice.roll(20);
        match what {
            0 | 1 if wins.len() < 8 => {
                if let Some(title) = titles.next() {
                    let win = open(&mut f, title);
                    let mut rgb = || 60 + dice.roll(196) as u8;
                    let rgb = [rgb(), rgb(), rgb()];
                    color(&mut f, &win, rgb);
                    wins.push(win);
                }
            }
            2 if !wins.is_empty() => {
                let win = wins.swap_remove(dice.roll(wins.len()));
                close(&mut f, &win);
            }
            3..=6 => f.press(KEYS[dice.roll(KEYS.len())]),
            7 | 8 => f.point_at(dice.roll(1280) as f64, dice.roll(800) as f64),
            9 => f.button(BUTTON_LEFT, dice.roll(2) == 0),
            10 => f.key(SUPER, dice.roll(2) == 0),
            11 => {
                let scale = [0.6, 0.8, 1.3, 1.6][dice.roll(4)];
                f.pinch_to(3, scale);
            }
            12 => {
                f.lift(dice.roll(3) == 0);
            }
            13 | 14 => word(&mut f, WORDS[dice.roll(WORDS.len())]),
            15 | 16 if !wins.is_empty() => {
                if dice.roll(2) == 0 {
                    f.key(SUPER, false);
                    f.button(BUTTON_LEFT, false);
                }
                let win = &wins[dice.roll(wins.len())];
                let is_in_fingers = f.niri().layout.is_in_fingers();
                let is_free = !is_in_fingers && !flare_of(&mut f, win).deleted;
                let is_held = hold_after_a_pause(&mut f, win);
                assert!(is_free || !is_held);
            }
            17 => {
                her.point_at(&mut f, (dice.roll(1920) as f64, dice.roll(1080) as f64));
                her.button(&mut f, true);
                her.button(&mut f, false);
                her.key(&mut f, A, true);
                her.key(&mut f, A, false);
            }
            18 => {
                let wins: Vec<_> = wins.iter().collect();
                settle(&mut f, &wins);
            }
            _ => wait(&mut f, dice.roll(150) as u64),
        }
        f.niri_state().refresh_and_flush_clients();
        // A real hand always wins.
        if (3..=12).contains(&what) {
            assert_eq!(held(&mut f), None);
        }
        check(&mut f, &wins);
        check_elements(&mut f);
        frame(&mut f);
        f.niri().layout.tend_pictures();
        if step % 50 == 0 {
            // The other one cannot draw the last picture of what has closed.
            wait(&mut f, 500);
            check_picture(&mut f, "around");
        }
    }

    // Everybody takes the hands off, and then it is quiet.
    f.lift(false);
    f.key(SUPER, false);
    f.button(BUTTON_LEFT, false);
    word(&mut f, What::LetGo);
    let all: Vec<_> = wins.iter().collect();
    settle(&mut f, &all);
    settle(&mut f, &all);
    check(&mut f, &wins);
    check_picture(&mut f, "at-the-end");
    assert!(!f.niri().layout.tend_pictures() && !f.niri().layout.is_field_moving());
}

#[test]
fn egl_random_hands_and_words() {
    // niri's own switch for long tests.
    let is_long = std::env::var_os("RUN_SLOW_TESTS").is_some();
    let first = std::env::var("FIELD_SEED").map_or(1, |seed| seed.parse().unwrap());
    for seed in first..first + if is_long { 40 } else { 3 } {
        println!("seed {seed}");
        play_around(seed);
    }
}
