//! Package 2: what really stands on the screen, and how often programs may draw.

use std::time::Instant;

use smithay::backend::renderer::gles::ffi;
use smithay::utils::{Logical, Point};

use super::*;
use crate::tests::field::drawn::paint::{text, tooltip, Painter};
use crate::tests::field::drawn::{check_picture, drawn, frame, pixels, stage};
use crate::utils::get_monotonic_time;

const NAMES: [&str; 10] = ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j"];

/// Every program does what it was asked for, and everything stands still.
fn calm(f: &mut Fixture, wins: &[Win]) {
    let wins: Vec<_> = wins.iter().collect();
    settle(f, &wins);
    settle(f, &wins);
}

/// Pixels without any order, blue, green, red, alpha.
fn noise(chance: &mut Chance, (w, h): (i32, i32)) -> Vec<u8> {
    let pixels = (0..w * h).flat_map(|_| {
        let [b, g, r, ..] = chance.below(usize::MAX).to_le_bytes();
        [b, g, r, 255]
    });
    pixels.collect()
}

/// "Middle exactly 1.0: a striped picture arrives byte for byte." Here with noise, on the screens of
/// the table in section 2, after each way into the middle.
#[test]
fn egl_the_middle_arrives_byte_for_byte() {
    let mut chance = Chance(1);
    for (size, scale) in [
        ((2560, 1600), 1.),
        ((2560, 1600), 1.25),
        ((2560, 1600), 1.5),
        ((2560, 1600), 1.75),
        ((2560, 1600), 2.),
        ((1366, 768), 1.),
    ] {
        let mut f = stage(size, scale, "");
        let wins = ["a", "b", "c"].map(|title| open(&mut f, title));
        calm(&mut f, &wins);
        let (w, h) = pixels(&mut f, &wins[1]);
        let page = noise(&mut chance, (w, h));
        let mut painter = Painter::new(&mut f, &wins[1]);
        painter.add(&mut f, (w, h), &page);
        painter.show(&mut f, (0, 0, w, h));
        f.double_roundtrip(wins[1].client);
        frame(&mut f);

        let ways: [(&str, fn(&mut Fixture)); 4] = [
            ("its number", |f| word(f, What::Home2)),
            ("back from afar", |f| {
                word(f, What::Further);
                wait(f, 130);
                frame(f);
                word(f, What::Back);
            }),
            ("back from the world", |f| {
                word(f, What::Further);
                word(f, What::Further);
                wait(f, 60);
                word(f, What::Closer);
                word(f, What::Closer);
            }),
            ("a caught glide", |f| {
                word(f, What::Home1);
                wait(f, 70);
                frame(f);
                word(f, What::Home2);
            }),
        ];
        for (what, way) in ways {
            way(&mut f);
            // By itself, as on a real screen, and not in one step.
            wait(&mut f, 900);
            let picture = frame(&mut f);
            let at = drawn(&mut f, &wins[1]).rect.loc.upscale(scale);
            assert_eq!((at.x.fract(), at.y.fract()), (0., 0.), "{what} at {scale}");
            let (left, top) = (at.x as usize, at.y as usize);
            let wrong = page.chunks_exact(4).enumerate().filter(|(i, px)| {
                let (x, y) = (i % w as usize, i / w as usize);
                picture.at(left + x, top + y) != [px[2], px[1], px[0]]
            });
            assert_eq!(wrong.count(), 0, "{what} at {scale}");
        }
    }
}

const COLORS: [[u8; 3]; 7] = [
    [255, 0, 0],
    [0, 255, 0],
    [0, 0, 255],
    [255, 255, 0],
    [255, 0, 255],
    [0, 255, 255],
    [255, 255, 255],
];
const GROUND: [u8; 3] = [7, 7, 9];

/// The window with this colour. At rest it is 12% darker. Gold, lines and what is mixed at an edge
/// belong to nobody.
fn whose(px: [u8; 3]) -> Option<&'static str> {
    let is_pure = px.iter().all(|x| *x <= 3 || *x >= 220);
    let rgb = px.map(|x| if x >= 220 { 255 } else { 0 });
    let color = COLORS.iter().position(|color| *color == rgb);
    color.filter(|_| is_pure).map(|i| NAMES[i])
}

/// A pixel of the 1920x1200 screen and those beside it. While things move, an edge can be half a
/// pixel beside the one that is meant.
fn around(x: usize, y: usize) -> impl Iterator<Item = (usize, usize)> {
    (0..9).map(move |i| {
        (
            (x + i % 3).clamp(1, 1920) - 1,
            (y + i / 3).clamp(1, 1200) - 1,
        )
    })
}

/// Each window gets one colour.
fn colour(f: &mut Fixture, wins: &[Win]) {
    for (win, [r, g, b]) in wins.iter().zip(COLORS) {
        let mut painter = Painter::new(f, win);
        painter.add(f, (8, 8), &[b, g, r, 255].repeat(64));
        painter.show(f, (0, 0, 8, 8));
        f.double_roundtrip(win.client);
    }
}

/// A thing that flies over another one covers it, for a click too.
#[test]
fn egl_no_click_goes_through_a_thing() {
    let mut f = stage((1920, 1200), 1.5, "");
    let wins = ["a", "b", "c", "d", "e"].map(|title| open(&mut f, title));
    calm(&mut f, &wins);
    colour(&mut f, &wins);
    let mut wrong = vec![];
    for what in [
        What::Home1,
        What::Home2,
        What::Home3,
        What::Home4,
        What::Home1,
    ] {
        word(&mut f, what);
        for _ in 0..12 {
            wait(&mut f, 10);
            let picture = frame(&mut f);
            for (x, y) in (0..96).flat_map(|x| (0..60).map(move |y| (x * 20 + 10, y * 20 + 10))) {
                let point = Point::from((x as f64 + 0.5, y as f64 + 0.5)).downscale(1.5);
                let named = f.niri().window_under(point).map(title);
                if let Some((seen, named)) = whose(picture.at(x, y)).zip(named) {
                    let is_edge = around(x, y).any(|(x, y)| whose(picture.at(x, y)) != Some(seen));
                    if seen != named && !is_edge {
                        wrong.push((what, x, y, seen, named));
                    }
                }
            }
        }
        // Nobody answers, because an answer has no colour.
        settle(&mut f, &[]);
    }
    assert!(
        wrong.is_empty(),
        "{} {:?}",
        wrong.len(),
        &wrong[..wrong.len().min(6)]
    );
}

/// "200 random points at random moments; the colour is the window the engine names." Also from
/// afar. For the first 250 ms after a swap the two hear nothing, but nobody else may answer for
/// them.
#[test]
fn egl_the_colour_is_the_window_that_is_named() {
    let (mut hits, mut quiet, mut edges, mut wrong) = (0, 0, 0, vec![]);
    for seed in seeds(3, 30) {
        let mut chance = Chance(seed);
        let mut f = stage((1920, 1200), 1.5, "");
        let mut wins = vec![];
        for (i, title) in NAMES[..7].iter().enumerate() {
            if i == 4 {
                word(&mut f, What::NewFlare);
            }
            wins.push(open(&mut f, title));
        }
        calm(&mut f, &wins);
        colour(&mut f, &wins);
        word(&mut f, What::Home1);
        for _ in 0..24 {
            let words = [
                What::Home1,
                What::Home2,
                What::Home3,
                What::Home4,
                What::Tab,
                What::Pair,
                What::Wide,
                What::ToDown,
                What::ToRight,
                What::Further,
                What::Closer,
            ];
            let what = words[chance.below(words.len())];
            if chance.below(6) == 0 {
                f.press(&[SUPER, [PAGE_UP, PAGE_DOWN][chance.below(2)]]);
            }
            word(&mut f, what);
            let since = Instant::now();
            for _ in 0..3 {
                wait(&mut f, chance.below(200) as u64);
                let is_young = since.elapsed() < Duration::from_millis(330);
                let picture = frame(&mut f);
                // In the world the ground covers all of them.
                let is_world = f.niri_state().field().distance == 2;
                for _ in 0..40 {
                    let (x, y) = (chance.below(1920), chance.below(1200));
                    let point = Point::from((x as f64 + 0.5, y as f64 + 0.5)).downscale(1.5);
                    let named = f.niri().window_under(point).map(title);
                    let px = picture.at(x, y);
                    let note = (seed, what, x, y, px, named.clone(), since.elapsed());
                    // What slides out for "wide" flies over the gap beside its Flare.
                    let output = f.niri_output(1);
                    let mon = f.niri().layout.monitor_for_output(&output).unwrap();
                    let is_deaf = is_young || mon.workspace_under(point).is_none();
                    let mut around = around(x, y).map(|(x, y)| whose(picture.at(x, y)));
                    let is_edge = around.any(|seen| seen == named.as_deref());
                    match (whose(px), named) {
                        (Some(seen), Some(named)) if seen == named => hits += 1,
                        (Some(_), None) if is_deaf => quiet += 1,
                        (_, Some(_)) if is_edge => edges += 1,
                        (Some(_), _) => wrong.push(note),
                        (None, Some(_)) if px == GROUND && !is_world => wrong.push(note),
                        _ => (),
                    }
                }
            }
        }
    }
    println!(
        "{hits} hits, {quiet} that hear nothing yet, {edges} at an edge, {} wrong",
        wrong.len()
    );
    assert!(hits > 200);
    assert!(
        wrong.is_empty(),
        "{} {:#?}",
        wrong.len(),
        &wrong[..wrong.len().min(6)]
    );
}

/// "Small pictures leave no crumbs, also with an open tooltip." Programs draw, open, close and show
/// tooltips, at every distance. The comparison comes once at the end, because whoever draws all of
/// it takes the kept pictures away.
#[test]
fn egl_no_crumbs_whatever_happened() {
    for seed in seeds(5, 60) {
        let mut chance = Chance(seed * 1000);
        let scale = [1., 1.25, 1.5, 1.75][chance.below(4)];
        let mut f = stage((1600, 1000), scale, "");
        let mut names = NAMES.iter();
        let mut painters: Vec<Painter> = vec![];
        let new = |f: &mut Fixture, chance: &mut Chance, title: &'static str| {
            let win = open(f, title);
            let mut painter = Painter::new(f, &win);
            let (w, h) = pixels(f, &win);
            for page in 0..2 {
                let first = chance.below(50) + page;
                painter.add(
                    f,
                    (w, h),
                    &text((w, h), 9. + chance.below(14) as f64, first),
                );
            }
            painter.show(f, (0, 0, w, h));
            f.double_roundtrip(win.client);
            window(f, &win).recent_configures().for_each(drop);
            painter
        };
        for i in 0..4 {
            if i == 2 {
                word(&mut f, What::NewFlare);
            }
            let title = names.next().unwrap();
            painters.push(new(&mut f, &mut chance, title));
        }
        let mut done = vec![];
        for _ in 0..25 {
            let deed = chance.below(12);
            done.push(deed);
            let which = chance.below(painters.len());
            match deed {
                0 => {
                    if let Some(title) = names.next() {
                        painters.push(new(&mut f, &mut chance, title));
                    }
                }
                1 if painters.len() > 2 => {
                    let painter = painters.swap_remove(which);
                    gone(&mut f, &painter.win);
                }
                2 => {
                    tooltip(&mut f, &painters[which].win.clone());
                }
                3 => {
                    // The size that it was asked for last. To say yes twice is an error.
                    let win = painters[which].win.clone();
                    let window = window(&mut f, &win);
                    let asked = window.recent_configures().last().map(|asked| asked.size);
                    if let Some((w, h)) = asked {
                        window.set_size(w as u16, h as u16);
                        window.ack_last_and_commit();
                        f.double_roundtrip(win.client);
                    }
                }
                4..=6 => painters[which].show(&mut f, (0, 0, i32::MAX, i32::MAX)),
                _ => {
                    let words = [
                        What::Home1,
                        What::Home2,
                        What::Home3,
                        What::Tab,
                        What::Pair,
                        What::Wide,
                        What::Further,
                        What::Closer,
                        What::DeleteFlare,
                        What::UndeleteFlare,
                    ];
                    word(&mut f, words[chance.below(words.len())]);
                }
            }
            for _ in 0..1 + chance.below(3) {
                wait(&mut f, chance.below(70) as u64);
                frame(&mut f);
            }
        }
        // A closing window has lost its picture for whoever comes later.
        wait(&mut f, 400);
        println!("seed {seed} at {scale}: {done:?}");
        check_picture(&mut f, "judge");
    }
}

/// "Closing at rest: no pixel outside its cell changes." With a tooltip that sticks out of it.
#[test]
fn egl_a_closing_changes_only_its_cell() {
    for scale in [1., 1.25, 1.5] {
        let mut f = stage((1920, 1200), scale, "");
        let wins = ["a", "b", "c"].map(|title| open(&mut f, title));
        calm(&mut f, &wins);
        for (i, win) in wins.iter().enumerate() {
            let (w, h) = pixels(&mut f, win);
            let mut painter = Painter::new(&mut f, win);
            painter.add(&mut f, (w, h), &text((w, h), 17., i * 30));
            painter.show(&mut f, (0, 0, w, h));
            f.double_roundtrip(win.client);
        }
        tooltip(&mut f, &wins[1]);
        // It is not new any more, so there is no gold line above it.
        word(&mut f, What::Home2);
        word(&mut f, What::Home1);
        calm(&mut f, &wins);
        for _ in 0..12 {
            wait(&mut f, 5);
            frame(&mut f);
        }
        let before = frame(&mut f);
        let cell = drawn(&mut f, &wins[1]).rect;
        gone(&mut f, &wins[1]);
        let mut most = 0;
        for _ in 0..40 {
            wait(&mut f, 8);
            let changed = frame(&mut f).differs(&before, 0);
            most = most.max(changed.len());
            let outside = changed.iter().filter(|(x, y)| {
                let point: Point<f64, Logical> =
                    Point::from((*x as f64 + 0.5, *y as f64 + 0.5)).downscale(scale);
                // Its edge can lie between two pixels.
                let px = 1. / scale;
                let (left, top) = (cell.loc.x - px, cell.loc.y - px);
                let (right, low) = (cell.loc.x + cell.size.w + px, cell.loc.y + cell.size.h + px);
                !(left..=right).contains(&point.x) || !(top..=low).contains(&point.y)
            });
            let outside: Vec<_> = outside.take(5).collect();
            assert!(outside.is_empty(), "{outside:?} at {scale}, {cell:?}");
        }
        assert!(most > 1000, "it was there before");
    }
}

/// The programs draw as soon as they may, for this long. How many signals each of them got, the
/// longest time that one waited, and how often the engine turned.
fn draw_all(
    f: &mut Fixture,
    painters: &mut [&mut Painter],
    ms: u64,
) -> (Vec<(f64, Duration)>, f64) {
    let begin = Instant::now();
    let mut turns = 0;
    while begin.elapsed() < Duration::from_millis(ms) {
        f.state.server.dispatch();
        for painter in &mut *painters {
            f.client(painter.win.client).dispatch();
            if painter.may_draw() {
                painter.show(f, (0, 0, i32::MAX, i32::MAX));
            }
        }
        turns += 1;
        std::thread::sleep(Duration::from_millis(2));
    }
    let end = Instant::now();
    let each = painters.iter().map(|painter| {
        let mut last = begin;
        let mut longest = Duration::ZERO;
        let mut count = 0.;
        for signal in painter.signals().into_iter().filter(|x| *x > begin) {
            longest = longest.max(signal - last);
            last = signal;
            count += 1.;
        }
        longest = longest.max(end - last);
        (count / (end - begin).as_secs_f64(), longest)
    });
    let each: Vec<_> = each.collect();
    (each, f64::from(turns) / (end - begin).as_secs_f64())
}

fn simple_painters(f: &mut Fixture, wins: &[Win]) -> Vec<Painter> {
    calm(f, wins);
    let painters = wins.iter().map(|win| {
        let mut painter = Painter::new(f, win);
        for color in [80, 170] {
            painter.add(f, (8, 8), &[color; 256]);
        }
        painter.show(f, (0, 0, 8, 8));
        f.double_roundtrip(win.client);
        painter
    });
    painters.collect()
}

/// The table of section 6.4: every frame for the middle, 60 at rest and from afar, none for what is
/// not drawn. "The trap": also when nothing else changes on the screen.
#[test]
fn egl_the_table_of_the_signals() {
    let mut f = stage((640, 400), 1., "");
    let mut wins: Vec<_> = NAMES[..4].iter().map(|x| open(&mut f, x)).collect();
    word(&mut f, What::NewFlare);
    wins.push(open(&mut f, "away"));
    f.press(&[SUPER, PAGE_UP]);
    let mut painters = simple_painters(&mut f, &wins);
    let is_rest = |(rate, longest): &(f64, Duration), turns: f64| {
        // A busy computer makes everything slower, but nobody may be faster than 60.
        let least = f64::min(40., turns * 0.25);
        (least..=62.).contains(rate) && *longest < Duration::from_millis(400)
    };
    let is_unseen = |(rate, _): &(f64, Duration)| *rate < 0.5;

    let mut all: Vec<_> = painters.iter_mut().collect();
    let (rates, turns) = draw_all(&mut f, &mut all, 3000);
    println!("near {rates:?} of {turns}");
    assert!(rates[0].0 > 0.8 * turns, "{rates:?} {turns}");
    assert!(rates[1..4].iter().all(|x| is_rest(x, turns)), "{rates:?}");
    assert!(is_unseen(&rates[4]), "{rates:?}");

    // The middle is silent, and the others are still not forgotten.
    let mut resting: Vec<_> = painters[1..4].iter_mut().collect();
    let (rates, turns) = draw_all(&mut f, &mut resting, 2000);
    println!("nothing else {rates:?} of {turns}");
    assert!(rates.iter().all(|x| is_rest(x, turns)), "{rates:?}");

    // Slid out by a wide middle.
    word(&mut f, What::Wide);
    calm(&mut f, &wins);
    let mut all: Vec<_> = painters.iter_mut().collect();
    let (rates, turns) = draw_all(&mut f, &mut all, 3000);
    println!("wide {rates:?} of {turns}");
    assert!(rates[0].0 > 0.8 * turns, "{rates:?} {turns}");
    assert!(rates[1..].iter().all(is_unseen), "{rates:?}");
    word(&mut f, What::Wide);
    calm(&mut f, &wins);

    // Under a fullscreen window.
    window(&mut f, &wins[0]).set_fullscreen(None);
    calm(&mut f, &wins);
    let mut all: Vec<_> = painters.iter_mut().collect();
    let (rates, turns) = draw_all(&mut f, &mut all, 3000);
    println!("fullscreen {rates:?} of {turns}");
    assert!(rates[0].0 > 0.8 * turns, "{rates:?} {turns}");
    assert!(rates[1..].iter().all(is_unseen), "{rates:?}");
    window(&mut f, &wins[0]).unset_fullscreen();
    calm(&mut f, &wins);

    // From afar all of them are seen, and none is the middle.
    word(&mut f, What::Further);
    calm(&mut f, &wins);
    let mut all: Vec<_> = painters.iter_mut().collect();
    let (rates, turns) = draw_all(&mut f, &mut all, 3000);
    println!("far {rates:?} of {turns}");
    assert!(rates.iter().all(|x| is_rest(x, turns)), "{rates:?}");

    // When nobody draws, nothing wakes the engine.
    wait(&mut f, 300);
    assert!(f.niri().field.pace.is_idle());
}

/// "Same client: every frame", for all windows of the program in the middle.
#[test]
fn egl_a_program_is_as_fast_as_its_fastest_window() {
    let mut f = stage((640, 400), 1., "");
    let a = open(&mut f, "a");
    let b = open_with(&mut f, a.client, "b", None, |_| ());
    let c = open_with(&mut f, a.client, "c", None, |_| ());
    let wins = [a, b, c, open(&mut f, "d")];
    let mut painters = simple_painters(&mut f, &wins);
    let mut all: Vec<_> = painters.iter_mut().collect();
    let (rates, turns) = draw_all(&mut f, &mut all, 1500);
    println!("{rates:?} of {turns}");
    assert!(rates[..3].iter().all(|x| x.0 > 0.8 * turns), "{rates:?}");
    assert!(rates[3].0 <= 62., "{rates:?}");
    // The other one comes in, and now it is the other way round.
    word(&mut f, What::Home4);
    calm(&mut f, &wins);
    let mut all: Vec<_> = painters.iter_mut().collect();
    let (rates, turns) = draw_all(&mut f, &mut all, 1500);
    assert!(rates[..3].iter().all(|x| x.0 <= 62.), "{rates:?}");
    assert!(rates[3].0 > 0.8 * turns, "{rates:?}");
}

/// How many pictures there are on the chip for the engine.
fn textures(f: &mut Fixture) -> usize {
    let backend = f.niri_state().backend.headless();
    let count = backend.with_primary_renderer(|renderer| {
        renderer.with_context(|gl| unsafe {
            gl.Finish();
            (1..20_000)
                .filter(|name| gl.IsTexture(*name) == ffi::TRUE)
                .count()
        })
    });
    count.unwrap().unwrap()
}

/// What is out of sight costs no memory, and what is gone leaves none behind: windows that come and
/// go, Flares that are deleted, glides that are cut off.
#[test]
fn egl_no_picture_is_left_behind() {
    let mut f = stage((1920, 1200), 1.5, "");
    let wins: Vec<_> = NAMES[..5].iter().map(|x| open(&mut f, x)).collect();
    let _painters = simple_painters(&mut f, &wins);
    let rest = |f: &mut Fixture| {
        for _ in 0..40 {
            wait(f, 4);
            frame(f);
        }
        f.niri_state().refresh_and_flush_clients();
        frame(f);
        textures(f)
    };
    calm(&mut f, &wins);
    let mut counts = vec![rest(&mut f)];
    for round in 0..7 {
        word(&mut f, What::NewFlare);
        let win = open(&mut f, "x");
        let win2 = open(&mut f, "y");
        let _p = simple_painters(&mut f, &[win.clone(), win2.clone()]);
        word(&mut f, What::Further);
        for _ in 0..12 {
            wait(&mut f, 12);
            frame(&mut f);
        }
        word(&mut f, What::DeleteFlare);
        for _ in 0..6 {
            wait(&mut f, 12);
            frame(&mut f);
        }
        if round % 2 == 0 {
            word(&mut f, What::UndeleteFlare);
            wait(&mut f, 30);
            frame(&mut f);
        }
        gone(&mut f, &win);
        gone(&mut f, &win2);
        word(&mut f, What::Back);
        f.press(&[SUPER, PAGE_UP]);
        f.press(&[SUPER, PAGE_UP]);
        word(&mut f, What::Home1);
        calm(&mut f, &wins);
        // The programs end.
        let is_theirs = |client: &ClientId| [win.client, win2.client].contains(client);
        f.state.clients.retain(|client| !is_theirs(&client.id));
        counts.push(rest(&mut f));
    }
    println!("{counts:?} pictures");
    // The first rounds make what is made only once, such as the plus in the empty Flare.
    assert!(counts[7] <= counts[2] + 1, "{counts:?}");
}

/// "Only one is drawn again for each frame, or a whole column would make the zoom stumble", also if
/// two late frames were enough for the Flare to go out of sight and to come back.
#[test]
fn egl_a_late_frame_is_not_followed_by_a_later_one() {
    let mut f = stage((960, 600), 1., "");
    let wins = ["a", "b", "c", "d", "e", "f"].map(|title| open(&mut f, title));
    word(&mut f, What::NewFlare);
    open(&mut f, "g");
    calm(&mut f, &wins);
    word(&mut f, What::Further);
    settle(&mut f, &[]);
    for _ in 0..20 {
        frame(&mut f);
        f.niri().layout.tend_pictures();
    }
    let pictures = |f: &mut Fixture| {
        let flares = f.niri().layout.workspaces();
        let mapped = flares.flat_map(|(_, _, ws)| ws.windows().map(move |x| (ws, x)));
        let all = mapped.map(|(ws, x)| ws.field().picture(&x.window));
        all.collect::<Vec<_>>()
    };
    assert!(pictures(&mut f).iter().filter(|x| x.is_some()).count() >= 6);

    word(&mut f, What::Closer);
    loop {
        std::thread::sleep(Duration::from_millis(5));
        f.niri().clock.set_unadjusted(get_monotonic_time());
        let mon = f.niri().layout.active_monitor_ref().unwrap();
        if mon.workspaces_with_render_geo().count() == 1 {
            break;
        }
    }
    frame(&mut f);
    f.niri().layout.tend_pictures();
    assert!(f.niri().layout.is_field_moving());
    colour(&mut f, &wins);
    word(&mut f, What::Further);
    std::thread::sleep(Duration::from_millis(250));
    let mut before = pictures(&mut f);
    let mut most = 0;
    while f.niri().layout.is_field_moving() || f.niri().layout.tend_pictures() {
        frame(&mut f);
        let now = pictures(&mut f);
        most = most.max(before.iter().zip(&now).filter(|(a, b)| a != b).count());
        before = now;
    }
    // One has its turn. The one in the middle was just seen in full, so it cannot go back to an old
    // picture.
    assert!(most <= 2, "{most} at once");
}
