//! The field: its geometry, section 2 of `laptop/field/DESIGN.md`.

use std::iter::zip;

use niri_config::animations::{Kind, SpringParams};
use niri_config::field::Field;
use niri_ipc::field::{Home, Side, What};

use super::*;
use crate::layout::field::*;
use crate::layout::floating::field::Thing;
use crate::utils::{ensure_min_max_size, output_size};

mod far;

type Rect = Rectangle<f64, Logical>;

const LINE: f64 = 58.;

fn near(w: f64, h: f64, scale: f64) -> Near {
    let size = Size::from((w / scale, h / scale));
    Near::new(size, scale, &Field::default())
}

/// Width, height and scale of the screens. The first eight are those of the table in the design.
const SCREENS: [(f64, f64, f64); 12] = [
    (2560., 1600., 1.5),
    (2560., 1600., 1.25),
    (2560., 1600., 2.),
    (2880., 1800., 2.),
    (2256., 1504., 1.5),
    (1920., 1080., 1.),
    (3840., 2160., 1.5),
    (1366., 768., 1.),
    (1080., 1920., 1.),
    (3440., 1440., 1.),
    (1920., 1080., 1.25),
    (2560., 1600., 1.75),
];

fn left(index: usize) -> Home {
    let side = Side::Left;
    Home { side, index }
}

fn right(index: usize) -> Home {
    let side = Side::Right;
    Home { side, index }
}

/// Lengths of the columns after opening `count` things.
fn columns(count: usize) -> [usize; 2] {
    let mut lens = [0, 0];
    for _ in 0..count {
        lens[next_home(lens[0], lens[1]).side as usize] += 1;
    }
    lens
}

fn homes(lens: [usize; 2]) -> impl Iterator<Item = Home> {
    (0..lens[0]).map(left).chain((0..lens[1]).map(right))
}

#[test]
fn table_of_the_design() {
    // Logical size; middle; at rest with 2 to 6, 8, 10, 12, 15 things; half; at rest beside a
    // pair with 8.
    #[rustfmt::skip]
    let table = [
        ((1707, 1067), (1056, 984), [(283, 264), (253, 236), (200, 186), (164, 153), (135, 126)], 640, (160, 149)),
        ((2048, 1280), (1264, 1192), [(340, 320), (303, 286), (239, 225), (196, 185), (162, 152)], 760, (199, 187)),
        ((1280, 800), (896, 720), [(160, 128), (160, 128), (160, 128), (138, 111), (101, 81)], 440, (160, 128)),
        ((1440, 900), (960, 824), [(204, 175), (204, 175), (181, 156), (149, 128), (108, 93)], 512, (160, 137)),
        ((1504, 1003), (960, 920), [(234, 224), (231, 221), (182, 175), (150, 144), (111, 106)], 544, (160, 153)),
        ((1920, 1080), (1184, 992), [(320, 268), (283, 237), (223, 187), (183, 153), (153, 128)], 736, (160, 134)),
        ((2560, 1440), (1440, 1352), [(420, 394), (346, 325), (273, 256), (224, 211), (201, 189)], 784, (346, 325)),
        ((1366, 768), (960, 688), [(169, 121), (169, 121), (169, 121), (148, 106), (107, 77)], 480, (160, 114)),
    ];

    let mut wrong = vec![];
    for ((w, h, scale), (logical, middle, rest, half, beside)) in SCREENS.into_iter().zip(table) {
        // The table was made from whole logical sizes. The real ones, such as 1706.67, give the
        // same middle.
        let real = near(w, h, scale);
        assert_eq!(real.size.to_i32_round::<i32>(), Size::from(logical));
        let near = Near::new(Size::from(logical).to_f64(), scale, &Field::default());
        assert_eq!((real.middle, real.half), (near.middle, near.half));

        // The table leaves out what is behind the point. The fuller column is the left one.
        let drawn = |things: usize, pair| {
            let place = near.rest(left(0), columns(things)[0], pair, near.middle);
            let Size { w, h, .. } = place.rect.size;
            ((w + 1e-6) as i32, (h + 1e-6) as i32)
        };

        let mut check = |what: &str, ours: (i32, i32), theirs: (i32, i32)| {
            if ours != theirs {
                wrong.push(format!("{logical:?} {what}: {ours:?}, table {theirs:?}"));
            }
        };
        check("middle", near.middle.to_i32_round::<i32>().into(), middle);
        check("half", (near.half as i32, 0), (half, 0));
        for things in 2..=6 {
            check("2 to 6", drawn(things, false), rest[0]);
        }
        for (things, rest) in [8, 10, 12, 15].into_iter().zip(&rest[1..]) {
            check(&things.to_string(), drawn(things, false), *rest);
        }
        check("beside", drawn(8, true), beside);
    }
    assert!(wrong.is_empty(), "{wrong:#?}");
}

/// Random numbers, the same ones in each run.
struct Dice(u64);

impl Dice {
    fn below(&mut self, end: usize) -> usize {
        // xorshift64
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        (self.0 >> 16) as usize % end
    }

    fn size(&mut self, near: &Near) -> Size<f64, Logical> {
        match self.below(6) {
            0 | 1 => near.middle,
            2 => near.slot(Slot::Pair(Side::Left)).size,
            3 => near.slot(Slot::Wide).size,
            4 => Size::from((500., 370.)),
            _ => {
                let mut len = || (20 + self.below(2500)) as f64;
                Size::from((len(), len()))
            }
        }
    }
}

/// How far two rectangles are from each other; negative if they overlap.
fn distance(a: Rect, b: Rect) -> f64 {
    let x = f64::max(a.loc.x - b.loc.x - b.size.w, b.loc.x - a.loc.x - a.size.w);
    let y = f64::max(a.loc.y - b.loc.y - b.size.h, b.loc.y - a.loc.y - a.size.h);
    f64::max(x, y)
}

/// Whether `a` is in `b`, or at most `slack` outside.
fn inside(a: Rect, b: Rect, slack: f64) -> bool {
    a.loc.x >= b.loc.x - slack
        && a.loc.y >= b.loc.y - slack
        && a.loc.x + a.size.w <= b.loc.x + b.size.w + slack
        && a.loc.y + a.size.h <= b.loc.y + b.size.h + slack
}

#[test]
fn random_layouts_never_overlap() {
    let mut dice = Dice(26_04);
    let mut layouts = 0;

    for (w, h, scale) in SCREENS {
        let near = near(w, h, scale);
        // Places are rounded to whole pixels, so they can be half a pixel off.
        let half_px = 0.5 / scale + 1e-6;
        let room = Rect::from_size(Size::from((near.size.w, near.size.h - LINE)));

        for (count, pair) in (1..=40).flat_map(|n| [(n, false), (n, true)]) {
            if pair && count == 1 {
                continue;
            }
            for _ in 0..20 {
                layouts += 1;
                let lens = columns(count);
                let homes: Vec<Home> = homes(lens).collect();
                let first = dice.below(count);
                let second = pair.then(|| (first + 1 + dice.below(count - 1)) % count);

                let mut drawn: Vec<(Rect, bool)> = vec![];
                for (i, home) in homes.iter().enumerate() {
                    let size = dice.size(&near);

                    let slot = match second {
                        Some(second) => {
                            let side = pair_side(homes[first], None, homes[second]);
                            Slot::Pair(if i == first { side } else { side.other() })
                        }
                        None => Slot::Single,
                    };
                    if i == first || Some(i) == second {
                        // Alone, a program takes the size it is asked for or a smaller one.
                        let area = near.slot(slot);
                        let place = near.stand(
                            slot,
                            if pair {
                                size
                            } else {
                                size.to_i32_round::<i32>()
                                    .to_f64()
                                    .clamp((1., 1.), area.size)
                            },
                        );
                        assert!(inside(place.rect, area, half_px), "{place:?} {area:?}");
                        assert!(inside(area, room, 1e-6), "{area:?} {room:?}");
                        drawn.push((place.rect, true));
                        continue;
                    }

                    // A fifth of the things have dialogs.
                    let window = near.stand(Slot::Single, size).rect;
                    let dialogs = if dice.below(5) == 0 {
                        1 + dice.below(3)
                    } else {
                        0
                    };
                    let mut parts = vec![window];
                    for n in 0..dialogs {
                        let size = dice.size(&near);
                        parts.push(near.dialog(window, size, near.dialog_offset(n)));
                    }
                    let whole = parts.iter().fold(window, |a, b| a.merge(*b));

                    let len = lens[home.side as usize];
                    let place = near.rest(*home, len, pair, whole.size);
                    assert!(place.zoom > 0. && place.zoom <= 1.);
                    assert!(inside(place.rect, near.cell(*home, len, pair), half_px));
                    assert!(inside(place.rect, room, half_px));
                    for part in parts {
                        assert!(inside(place.part(whole, part), place.rect, 1e-6));
                    }
                    drawn.push((place.rect, false));
                }

                for (i, (a, a_middle)) in drawn.iter().enumerate() {
                    for (b, b_middle) in &drawn[i + 1..] {
                        let gap = if *a_middle || *b_middle {
                            near.edge
                        } else {
                            near.gap
                        };
                        assert!(
                            distance(*a, *b) >= gap - 2. * half_px,
                            "{a:?} and {b:?} on {w}x{h}, {count} things, pair: {pair}"
                        );
                    }
                }
            }
        }
    }

    assert_eq!(layouts, 18_960);
}

#[test]
fn middle_is_on_whole_pixels() {
    let whole = |v: f64| (v - v.round()).abs() < 1e-6;
    for (w, h, _) in SCREENS {
        for scale in [1., 1.25, 1.5, 1.75, 2.] {
            let near = near(w, h, scale);
            for slot in [
                Slot::Single,
                Slot::Pair(Side::Left),
                Slot::Pair(Side::Right),
                Slot::Wide,
            ] {
                let Rect { loc, size } = near.slot(slot);
                let px = [loc.x, loc.y, size.w, size.h].map(|v| v * scale);
                assert!(
                    px.into_iter().all(whole),
                    "{w}x{h} at {scale}: {slot:?} {px:?}"
                );
                assert!(whole(px[2] / 2.) && whole(px[3] / 2.));
                assert_eq!(near.stand(slot, size).zoom, 1.);
                assert_eq!(near.stand(slot, size).rect, near.slot(slot));
            }

            // A window smaller than its slot, such as a terminal, is not blurred either.
            let Rect { loc, .. } = near.stand(Slot::Single, Size::from((701., 503.))).rect;
            assert!(whole(loc.x * scale) && whole(loc.y * scale));
        }
    }
}

#[test]
fn other_sizes_in_the_middle() {
    let near = near(1920., 1080., 1.);
    let place = |slot, w: f64, h: f64| near.stand(slot, Size::from((w, h)));
    let rect = |x: f64, y: f64, w: f64, h: f64| Rect::new((x, y).into(), (w, h).into());

    // The middle is 1184x992 at 368,24.
    let small = place(Slot::Single, 400., 300.);
    assert_eq!((small.rect, small.zoom), (rect(760., 370., 400., 300.), 1.));

    // Alone it is never scaled. Too large, it sticks out, but its corner stays in reach.
    assert!(!near.needs_wide(1184.) && near.needs_wide(1185.));
    let large = place(Slot::Wide, 2000., 1000.);
    assert_eq!((large.rect.loc, large.zoom), ((24., 24.).into(), 1.));

    // A shared window keeps its size in a pair.
    let shared = place(Slot::Pair(Side::Right), 1184., 992.);
    assert_eq!(shared.zoom, 736. / 1184.);
    assert!(inside(shared.rect, near.slot(Slot::Pair(Side::Right)), 0.5));

    let full = near.slot(Slot::Fullscreen);
    assert_eq!(full, Rect::from_size(near.size));
}

#[test]
fn wide_moves_the_columns_out() {
    for (w, h, scale) in SCREENS {
        let near = near(w, h, scale);
        let screen = Rect::from_size(near.size);
        assert!(inside(near.slot(Slot::Wide), screen, 0.));

        for home in homes([8, 8]) {
            let mut rect = near.rest(home, 8, false, near.middle).rect;
            rect.loc.x += near.aside(home.side);
            assert!(distance(rect, screen) >= -0.5 / scale - 1e-6, "{rect:?}");
        }
    }
}

#[test]
fn homes_and_numbers() {
    let mut lens = [0, 0];
    for count in 1..=12 {
        let home = next_home(lens[0], lens[1]);
        lens[home.side as usize] += 1;
        // The first thing goes left. The number is the order of opening, up to nine.
        assert_eq!(number(home), (count <= 9).then_some(count));
        assert_eq!(numbered(count), (count <= 9).then_some(home));
    }
    assert_eq!(numbered(0), None);
    assert_eq!(number(left(usize::MAX)), None);
    // After closing some, a new one fills the shorter column.
    assert_eq!(next_home(4, 1), right(1));

    // The rooms of a column are in the order of the numbers: from the outer edge inwards, then
    // down. Both columns are mirrored.
    let near = near(1920., 1080., 1.);
    let room = |home| near.cell(home, 8, false);
    assert!(room(left(0)).loc.x < room(left(1)).loc.x);
    assert_eq!(room(left(0)).loc.y, room(left(1)).loc.y);
    assert!(room(left(1)).loc.y < room(left(2)).loc.y);
    for index in 0..8 {
        let (l, r) = (room(left(index)), room(right(index)));
        assert_eq!(l.loc.y, r.loc.y);
        assert!((l.loc.x + r.loc.x + r.size.w - 1920.).abs() < 1e-6);
    }
}

#[test]
fn sides_of_a_pair() {
    let (l, r) = (Side::Left, Side::Right);
    // Each on the side of its home.
    assert_eq!(pair_side(left(0), None, right(0)), l);
    assert_eq!(pair_side(right(3), None, left(0)), r);
    assert_eq!(pair_side(left(0), Some(r), right(0)), l);
    // Both from one column: the first keeps its side.
    assert_eq!(pair_side(right(0), None, right(1)), r);
    assert_eq!(pair_side(left(1), Some(r), left(0)), r);
}

#[test]
fn arrows() {
    let near = near(1920., 1080., 1.);
    let mid = [left(1)];
    let across = |side, lens| near.across(mid[0], side, lens, &mid);

    // The same height in the other column.
    assert_eq!(across(Side::Right, [3, 3]), Some(right(1)));
    assert_eq!(across(Side::Right, [3, 1]), Some(right(0)));
    assert_eq!(across(Side::Right, [3, 0]), None);
    // In its own column the next one below, or else above.
    assert_eq!(across(Side::Left, [3, 3]), Some(left(2)));
    assert_eq!(across(Side::Left, [2, 3]), Some(left(0)));
    // The partner of a pair is passed over as well.
    let pair = [left(1), right(1)];
    assert_eq!(
        near.across(pair[0], Side::Right, [3, 3], &pair),
        Some(right(2))
    );
    assert_eq!(near.across(left(0), Side::Left, [1, 1], &[left(0)]), None);

    assert_eq!(along(left(1), true, 3, &mid), Some(left(2)));
    assert_eq!(along(left(1), false, 3, &mid), Some(left(0)));
    assert_eq!(along(left(0), true, 3, &[left(0), left(1)]), Some(left(2)));
    assert_eq!(along(left(2), true, 3, &[left(2)]), None);
    assert_eq!(along(left(0), false, 3, &[left(0)]), None);
}

#[test]
fn dialogs() {
    let near = near(1920., 1080., 1.);
    let window = near.slot(Slot::Single);
    let size = Size::from((400., 300.));
    let open = |offset| near.dialog(window, size, offset);

    let first = open(near.dialog_offset(0));
    assert_eq!(first.loc, (760., 370.).into());
    let second = open(near.dialog_offset(1));
    assert_eq!(second.loc - first.loc, (24., 24.).into());

    // Wherever it is pushed, 48 of it stay inside.
    let screen = Rect::from_size(near.size);
    for (x, y) in [(-1e9, 0.), (1e9, 0.), (0., -1e9), (0., 1e9), (1e9, 1e9)] {
        let seen = open(Point::from((x, y))).intersection(screen).unwrap();
        assert!(seen.size.w >= 48. && seen.size.h >= 48., "{seen:?}");
    }
}

#[test]
fn all_flares() {
    let predator = near(2560., 1600., 1.5).size;
    for (flares, zoom) in [(2, 0.43), (4, 0.37), (6, 0.28), (9, 0.24), (12, 0.21)] {
        assert_eq!(
            (Far::new(predator, flares, 0.).zoom * 100.).round() / 100.,
            zoom
        );
    }

    for (w, h, scale) in SCREENS {
        let size = near(w, h, scale).size;
        let room = Rect::from_size(Size::from((size.w, size.h - LINE)));
        for flares in 1..=40 {
            let far = Far::new(size, flares, 0.);
            let rects: Vec<Rect> = (0..flares).map(|i| far.flare(i, 0.)).collect();
            for (i, a) in rects.iter().enumerate() {
                // Its name below it is inside as well.
                let mut named = *a;
                named.size.h += 0.16 * a.size.h;
                assert!(inside(named, room, 1e-6), "{flares} on {w}x{h}: {named:?}");
                for b in &rects[i + 1..] {
                    assert!(distance(*a, *b) > 0.);
                }
                // The next one is to the right, or the first of the next row.
                if let Some(next) = rects.get(i + 1) {
                    if (i + 1) % far.columns == 0 {
                        assert!(next.loc.x == rects[0].loc.x && next.loc.y > a.loc.y);
                    } else {
                        assert!(next.loc.x > a.loc.x && next.loc.y == a.loc.y);
                    }
                }
            }
        }
    }

    // From near all stand in one row; the way between both is straight.
    let far = Far::new(predator, 4, 0.).flare(3, 0.);
    let near = row(predator, 2.);
    assert_eq!(near.loc, (2.24 * predator.w, 0.).into());
    assert_eq!(between(near, far, 0.), near);
    let half = between(near, far, 0.5);
    assert!((half.loc.x * 2. - near.loc.x - far.loc.x).abs() < 1e-6);
    assert!((half.size.w * 2. - near.size.w - far.size.w).abs() < 1e-6);

    // The world: tiny, in the middle of the screen.
    let grid = Far::new(predator, 4, 0.);
    let (a, b) = (grid.flare(0, 1.), grid.flare(1, 1.));
    assert!((a.size.w / predator.w - 0.03).abs() < 1e-9);
    assert!((a.loc.x + b.loc.x + b.size.w - predator.w).abs() < 1e-6);
}

#[test]
fn strange_numbers_break_nothing() {
    let wild = Field {
        middle: 1.,
        column: 65535.,
        ..Field::default()
    };
    for settings in [Field::default(), wild] {
        for (w, h) in [
            (1, 1),
            (72, 128),
            (128, 72),
            (640, 480),
            (1920, 1080),
            (16384, 16384),
        ] {
            let near = Near::new(Size::from((w, h)).to_f64(), 1., &settings);
            let ok = |rect: Rect| {
                let Rect { loc, size } = rect;
                assert!(loc.x.is_finite() && loc.y.is_finite(), "{rect:?}");
                assert!(size.w > 0. && size.h > 0., "{w}x{h}: {rect:?}");
            };
            for slot in [Slot::Single, Slot::Pair(Side::Left), Slot::Wide] {
                ok(near.slot(slot));
            }
            for (home, count) in [(left(0), 0), (right(9), 3), (right(699), 700)] {
                for pair in [false, true] {
                    ok(near.cell(home, count, pair));
                    ok(near.rest(home, count, pair, Size::from((1., 5000.))).rect);
                }
            }
            ok(near.dialog(
                near.slot(Slot::Single),
                Size::from((9., 9.)),
                (1e9, -1e9).into(),
            ));
            ok(Far::new(near.size, 0, 0.).flare(0, 0.));
        }

        // Hundreds of things: small, but each in a room of its own.
        let near = Near::new(Size::from((1920., 1080.)), 1., &settings);
        for index in 0..699 {
            let (a, b) = (left(index), left(index + 1));
            let (a, b) = (near.cell(a, 700, false), near.cell(b, 700, false));
            assert!(distance(a, b) > 0. && inside(a, Rect::from_size(near.size), 1e-6));
        }
    }
}

// From here on: the windows in it. The screen of these tests is 1280x720.

fn field_options() -> Options {
    let mut options = Options::default();
    options.layout.field = Some(Field::default());
    options.animations.window_movement.0.kind = Kind::Spring(SpringParams {
        damping_ratio: 1.,
        stiffness: 400,
        epsilon: 0.00005,
    });
    options
}

fn screen() -> Near {
    near(1280., 720., 1.)
}

/// A layout with a screen and these windows, opened one after the other. Each one has the size it
/// was asked for, and stands still.
fn open(ids: impl IntoIterator<Item = usize>) -> Layout<TestWindow> {
    let mut layout = check_ops_with_options(field_options(), [Op::AddOutput(1)]);
    for id in ids {
        step(&mut layout, [window(id)]);
    }
    rest(&mut layout);
    layout
}

/// The same screen. With 0.5 it is large enough for the columns to become smaller beside a pair.
fn scaled(scale: f64) -> Op {
    let id = 1;
    let layout_config = None;
    Op::AddScaledOutput {
        id,
        scale,
        layout_config,
    }
}

fn window(id: usize) -> Op {
    let mut params = TestWindowParams::new(id);
    params.bbox = Rect::from_size(screen().middle).to_i32_round();
    Op::AddWindow { params }
}

fn dialog(id: usize, parent: usize) -> Op {
    let mut params = TestWindowParams::new(id);
    params.parent_id = Some(parent);
    params.is_floating = true;
    params.bbox = Rectangle::from_size(Size::from((400, 200)));
    Op::AddWindow { params }
}

/// Does this, as the engine does: after each step comes a refresh.
fn step(layout: &mut Layout<TestWindow>, ops: impl IntoIterator<Item = Op>) {
    for op in ops {
        op.apply(layout);
        layout.refresh(true);
        layout.verify_invariants();
        check(layout);
    }
}

/// The programs answer, and everything comes to a stop.
fn rest(layout: &mut Layout<TestWindow>) {
    for _ in 0..3 {
        let windows = layout.windows().map(|(_, win)| *win.id());
        let ops: Vec<Op> = windows.map(Op::Communicate).collect();
        step(layout, ops);
        step(layout, [Op::AdvanceAnimations { msec_delta: 2000 }]);
    }
}

fn call(layout: &mut Layout<TestWindow>, what: What) {
    layout.active_workspace_mut().unwrap().call(what);
    step(layout, [Op::Refresh { is_active: true }]);
}

fn flare(layout: &Layout<TestWindow>) -> &Workspace<TestWindow> {
    layout.active_workspace().unwrap()
}

fn active(layout: &Layout<TestWindow>) -> usize {
    *flare(layout).active_window().unwrap().id()
}

fn middle(layout: &Layout<TestWindow>) -> Vec<usize> {
    flare(layout).field().middle()
}

/// Where each thing stands, sorted by id.
fn places(layout: &Layout<TestWindow>) -> Vec<(usize, Home, Rect)> {
    let things = flare(layout).things();
    let mut places: Vec<_> = things.map(|x| (*x.id, x.home, x.place.rect)).collect();
    places.sort_by_key(|(id, ..)| *id);
    places
}

/// The promises that hold after every step: nothing is lost, nothing covers another.
fn check(layout: &Layout<TestWindow>) {
    for (monitor, _, ws) in layout.workspaces() {
        if monitor.is_none() || !ws.is_field() {
            continue;
        }
        let field = ws.field();
        let things: Vec<_> = ws.things().collect();

        // Each window belongs to a thing with a home, and each thing has only one.
        for win in ws.windows() {
            let thing = field.thing(win.id());
            let homes = things.iter().filter(|x| *x.id == thing).count();
            assert_eq!(homes, 1, "homes of {} (thing {thing})", win.id());
        }
        let is_window = |id: &usize| ws.windows().any(|win| win.id() == id);
        assert!(things.iter().all(|x| is_window(x.id)));

        // One or two are in the middle, among them the one with the keyboard.
        let middle = field.middle();
        let most = usize::min(things.len(), 2);
        assert!(
            (usize::from(most > 0)..=most).contains(&middle.len()),
            "{middle:?}"
        );
        if let Some(win) = ws.active_window() {
            assert!(middle.contains(&field.thing(win.id())), "{middle:?}");
        }

        // The scrolling space only has the fullscreen window, and only while it is used.
        for tile in ws.scrolling().tiles() {
            assert!(tile.window().pending_sizing_mode().is_fullscreen());
            assert!(middle.contains(tile.window().id()));
        }

        let near = Near::new(
            ws.view_size(),
            ws.scale().fractional_scale(),
            &Field::default(),
        );
        let screen = Rect::from_size(near.size);
        for (i, a) in things.iter().enumerate() {
            let rests = |x: &Thing<usize>| !middle.contains(x.id);
            if rests(a) && !field.is_wide() {
                assert!(inside(a.place.rect, screen, 0.01), "{:?}", a.place);
            }
            for b in &things[i + 1..] {
                // A program that does not obey may stick out of the middle, but at rest never, and it
                // never covers its partner.
                let obeys = |x: &Thing<usize>| rests(x) || x.place.rect.size.w <= near.middle.w;
                if (obeys(a) && obeys(b)) || rests(a) == rests(b) {
                    let gap = distance(a.place.rect, b.place.rect);
                    assert!(
                        gap > 0.,
                        "{} {:?} and {} {:?}",
                        a.id,
                        a.place,
                        b.id,
                        b.place
                    );
                }
            }
        }
    }
}

#[test]
fn a_new_window_gets_a_home_and_the_middle() {
    let layout = open(1..=4);
    let homes: Vec<_> = places(&layout).iter().map(|(_, home, _)| *home).collect();
    assert_eq!(homes, [left(0), right(0), left(1), right(1)]);
    assert_eq!(middle(&layout), [4]);
    assert_eq!(places(&layout)[3].2, screen().slot(Slot::Single));
}

#[test]
fn a_swap_moves_exactly_two_things() {
    let mut layout = open(1..=5);
    let before = places(&layout);
    call(&mut layout, What::Home1);
    assert_eq!(middle(&layout), [1]);
    let after = places(&layout);
    let moved = zip(&before, &after).filter(|(a, b)| a != b);
    let moved: Vec<_> = moved.map(|(a, _)| a.0).collect();
    assert_eq!(moved, [1, 5]);
    assert!(zip(&before, &after).all(|(a, b)| a.1 == b.1));

    // Nobody was asked for another size.
    rest(&mut layout);
    let size = screen().middle.to_i32_round();
    assert!(layout.windows().all(|(_, win)| win.size() == size));
}

#[test]
fn numbers_hold() {
    let homes = |layout: &_| places(layout).into_iter().map(|(_, home, _)| home);
    let mut layout = open(1..=4);
    let before: Vec<_> = homes(&layout).collect();
    step(&mut layout, [window(5), window(6)]);
    assert!(homes(&layout).take(4).eq(before));

    // Closing one changes only those below it.
    step(&mut layout, [Op::CloseWindow(3)]);
    let after: Vec<_> = homes(&layout).collect();
    assert_eq!(after, [left(0), right(0), right(1), left(1), right(2)]);

    // Two exchange their homes; below the last one a thing gets the end of the column.
    call(&mut layout, What::Home1);
    let ws = layout.active_workspace_mut().unwrap();
    ws.field_mut().move_to_side(What::ToRight);
    step(&mut layout, [Op::Refresh { is_active: true }]);
    let after: Vec<_> = homes(&layout).collect();
    assert_eq!(after, [right(0), left(0), right(1), left(1), right(2)]);
    assert_eq!(middle(&layout), [1]);
}

#[test]
fn the_one_used_before_comes_after_a_closing() {
    // Tab three times to the first one, and close it before Super goes up.
    let mut layout = open(1..=4);
    for thing in [3, 2, 1] {
        call(&mut layout, What::Tab);
        assert_eq!(active(&layout), thing);
    }
    step(&mut layout, [Op::CloseWindow(1)]);
    assert_eq!((active(&layout), middle(&layout)), (4, vec![4]));

    // In a pair the partner stays.
    pair(&mut layout, None);
    assert_eq!((active(&layout), middle(&layout)), (4, vec![3, 4]));
    call(&mut layout, What::Tab);
    layout
        .active_workspace_mut()
        .unwrap()
        .field_mut()
        .end_walk();
    step(&mut layout, [Op::CloseWindow(3)]);
    assert_eq!((active(&layout), middle(&layout)), (4, vec![4]));
}

fn pair(layout: &mut Layout<TestWindow>, with: Option<usize>) {
    layout.active_workspace_mut().unwrap().pair(with.as_ref());
    step(layout, [Op::Refresh { is_active: true }]);
}

fn size_of(layout: &Layout<TestWindow>, id: usize) -> Size<i32, Logical> {
    let mut windows = layout.windows().map(|(_, win)| win);
    windows.find(|win| *win.id() == id).unwrap().size()
}

#[test]
fn a_third_one_replaces_the_partner_without_the_keys() {
    let mut layout = open(1..=5);
    let alone = screen().middle.to_i32_round();
    let half = screen().slot(Slot::Pair(Side::Left)).size.to_i32_round();

    // 5 lives on the left, 4 on the right.
    pair(&mut layout, None);
    assert_eq!((active(&layout), middle(&layout)), (5, vec![5, 4]));
    rest(&mut layout);
    let sizes = [1, 2, 3, 4, 5].map(|id| size_of(&layout, id));
    assert_eq!(sizes, [alone, alone, alone, half, half]);

    // The keys go to 2, on the right as well, so 5 stays and 4 goes home.
    call(&mut layout, What::Home2);
    assert_eq!((active(&layout), middle(&layout)), (2, vec![5, 2]));
    pair(&mut layout, None);
    assert_eq!((active(&layout), middle(&layout)), (2, vec![2]));

    // Wide: the columns are out of the screen.
    rest(&mut layout);
    layout.active_workspace_mut().unwrap().toggle_wide();
    rest(&mut layout);
    assert_eq!(
        size_of(&layout, 2),
        screen().slot(Slot::Wide).size.to_i32_round()
    );
    let screen = Rect::from_size(screen().size);
    let others = places(&layout).into_iter().filter(|(id, ..)| *id != 2);
    assert!(others.into_iter().all(|(.., rect)| !rect.overlaps(screen)));
    layout.active_workspace_mut().unwrap().toggle_wide();
    rest(&mut layout);
    assert_eq!(size_of(&layout, 2), alone);
}

#[test]
fn a_shared_window_keeps_its_size_in_a_pair() {
    let mut layout = open(1..=2);
    let ws = layout.active_workspace_mut().unwrap();
    ws.field_mut().set_shared(&2, true);
    pair(&mut layout, None);
    rest(&mut layout);
    assert_eq!(size_of(&layout, 2), screen().middle.to_i32_round());
    let place = flare(&layout).field().drawn(&2).unwrap();
    assert!(inside(
        place.rect,
        screen().slot(Slot::Pair(Side::Right)),
        0.01
    ));

    // When nobody sees it any more, it gets the size of its place.
    let ws = layout.active_workspace_mut().unwrap();
    ws.field_mut().set_shared(&2, false);
    rest(&mut layout);
    assert_eq!(size_of(&layout, 2), size_of(&layout, 1));
}

#[test]
fn three_quick_tabs_keep_the_speed() {
    let mut layout = open(1..=4);
    let mut ways = vec![];
    for ms in 0..1500 {
        if [0, 70, 140].contains(&ms) {
            call(&mut layout, What::Tab);
        }
        step(&mut layout, [Op::AdvanceAnimations { msec_delta: 1 }]);
        ways.push([1, 2, 3, 4].map(|id| {
            let rect = flare(&layout).field().drawn(&id).unwrap().rect;
            [
                rect.loc.x + rect.size.w / 2.,
                rect.loc.y + rect.size.h / 2.,
                rect.size.w,
            ]
        }));
    }
    // A spring of this stiffness changes the speed by 400 times the way, here 800 px at most:
    // 0.32 px per ms in each ms. It stops less than half a px from its end. A lost speed would be
    // a step of several px.
    for three in ways.windows(3) {
        for (i, coord) in (0..4).flat_map(|i| (0..3).map(move |coord| (i, coord))) {
            let [a, b, c] = [0, 1, 2].map(|ms| three[ms][i][coord]);
            assert!(
                (c - 2. * b + a).abs() < 0.5,
                "window {}: {a} {b} {c}",
                i + 1
            );
        }
    }
    let rests = flare(&layout).field().drawn(&4).unwrap();
    assert!(rests.zoom < 0.5 && !flare(&layout).field().is_field_moving());
}

#[test]
fn the_middle_is_exact_at_every_scale() {
    for scale in [0.5, 1., 1.25, 1.5, 1.75, 2.] {
        let mut layout = check_ops_with_options(field_options(), [scaled(scale)]);
        step(&mut layout, [window(1), window(2), window(3)]);
        rest(&mut layout);
        for what in [What::Home1, What::Home2] {
            call(&mut layout, what);
            rest(&mut layout);
            pair(&mut layout, None);
            rest(&mut layout);
            for id in middle(&layout) {
                let Place { rect, zoom } = flare(&layout).field().drawn(&id).unwrap();
                assert_eq!(zoom, 1.);
                for v in [rect.loc.x, rect.loc.y, rect.size.w, rect.size.h] {
                    let px = v * scale;
                    assert!((px - px.round()).abs() < 1e-6, "{v} at {scale}");
                }
            }
            pair(&mut layout, None);
        }
    }
}

#[test]
fn sizes_of_programs_with_a_will() {
    // One that needs more room gets the whole width, and only that one.
    let mut layout = open([1]);
    let mut params = TestWindowParams::new(2);
    params.min_max_size = (Size::from((1000, 100)), Size::default());
    step(&mut layout, [Op::AddWindow { params }]);
    rest(&mut layout);
    assert!(flare(&layout).field().is_wide());
    call(&mut layout, What::Home1);
    rest(&mut layout);
    assert!(!flare(&layout).field().is_wide());

    // One with a fixed size stands in the middle of the middle.
    let mut params = TestWindowParams::new(3);
    params.min_max_size = (Size::from((300, 200)), Size::from((300, 200)));
    step(&mut layout, [Op::AddWindow { params }]);
    rest(&mut layout);
    let centre = |rect: Rect| rect.loc + rect.size.downscale(2.).to_point();
    let place = flare(&layout).field().drawn(&3).unwrap();
    let away = centre(place.rect) - centre(screen().slot(Slot::Single));
    assert_eq!(place.rect.size, Size::from((300., 200.)));
    assert!(away.x.abs() <= 0.5 && away.y.abs() <= 0.5);

    // A terminal takes whole cells: a little smaller than asked. Nobody asks again.
    let size = screen().middle.to_i32_round() - Size::from((7, 13));
    let mut layout = open([1, 2]);
    step(
        &mut layout,
        [Op::SetForcedSize {
            id: 2,
            size: Some(size),
        }],
    );
    rest(&mut layout);
    let asked = |layout: &Layout<TestWindow>| {
        let mut windows = layout.windows();
        windows
            .find(|(_, win)| *win.id() == 2)
            .unwrap()
            .1
            .requested_size()
    };
    let before = asked(&layout);
    for what in [What::Home1, What::Home2, What::Home1] {
        call(&mut layout, what);
        rest(&mut layout);
    }
    assert_eq!((asked(&layout), size_of(&layout, 2)), (before, size));
}

#[test]
fn nobody_else_moves_or_resizes_the_field() {
    let mut layout = open(1..=3);
    let before = places(&layout);
    let sizes = |layout: &Layout<TestWindow>| [1, 2, 3].map(|id| size_of(layout, id));
    let sizes_before = sizes(&layout);
    let (x, y) = (PositionChange::SetFixed(5.), PositionChange::SetFixed(5.));
    // There is nothing where it is dropped.
    let (px, py, output_idx) = (2., 2., 1);
    for id in [Some(1), Some(3), None] {
        let window = id.unwrap_or(3);
        let edges = ResizeEdge::LEFT;
        let (dx, dy, animate) = (200., 200., false);
        let change = SizeChange::SetFixed(200);
        step(
            &mut layout,
            [
                Op::SetWindowWidth { id, change },
                Op::SetWindowHeight { id, change },
                Op::MaximizeWindowToEdges { id },
                Op::MaximizeColumn,
                Op::MoveColumnLeft { focus: true },
                Op::MoveWindowUp(true),
                Op::CenterWindow { id },
                Op::MoveFloatingWindow { id, x, y, animate },
                Op::ToggleWindowFloating { id },
                Op::FocusTiling,
                Op::InteractiveResizeBegin { window, edges },
                Op::InteractiveResizeUpdate { window, dx, dy },
                Op::InteractiveResizeEnd { window },
                Op::InteractiveMoveBegin {
                    window,
                    output_idx,
                    px,
                    py,
                },
                Op::InteractiveMoveUpdate {
                    window,
                    dx,
                    dy,
                    output_idx,
                    px,
                    py,
                },
                Op::InteractiveMoveEnd { window },
            ],
        );
        rest(&mut layout);
        assert_eq!(places(&layout), before);
        assert_eq!(sizes(&layout), sizes_before);
    }
    assert_eq!(middle(&layout), [3]);
}

#[test]
fn dialogs_stay_with_their_window() {
    let mut layout = open(1..=2);
    let rect = |layout: &_, id| flare(layout).field().drawn(&id).unwrap().rect;
    let centre = |rect: Rect| rect.loc + rect.size.downscale(2.).to_point();
    step(&mut layout, [dialog(3, 2), dialog(4, 2)]);
    rest(&mut layout);
    let from = |layout: &_, id| centre(rect(layout, id)) - centre(rect(layout, 2));
    assert_eq!(places(&layout).len(), 2);
    assert!(from(&layout, 3).x.abs() <= 0.5);
    let second = from(&layout, 4);
    assert!(second.x > 10. && second.y > 10.);

    // Dragged aside, away and back: it is still there, and the window did not move with it.
    let (window, output_idx) = (4, 1);
    let at = centre(rect(&layout, 4));
    let (px, py) = (at.x, at.y);
    let (dx, dy) = (100., -50.);
    step(
        &mut layout,
        [
            Op::InteractiveMoveBegin {
                window,
                output_idx,
                px,
                py,
            },
            Op::InteractiveMoveUpdate {
                window,
                dx,
                dy,
                output_idx,
                px,
                py,
            },
            Op::InteractiveMoveEnd { window },
        ],
    );
    let aside = from(&layout, 4);
    assert!((aside - second - Point::from((dx, dy))).x.abs() <= 1.);
    assert_eq!(rect(&layout, 2), screen().slot(Slot::Single));

    // At rest all of them are inside its cell.
    call(&mut layout, What::Home1);
    rest(&mut layout);
    let cell = screen().cell(right(0), 1, false);
    assert!([2, 3, 4]
        .into_iter()
        .all(|id| inside(rect(&layout, id), cell, 0.01)));
    call(&mut layout, What::Home2);
    rest(&mut layout);
    assert_eq!(from(&layout, 4), aside);
    assert_eq!(active(&layout), 4);

    // Keys push it, but never out of the screen.
    for _ in 0..40 {
        let ws = layout.active_workspace_mut().unwrap();
        ws.field_mut().move_to_side(What::ToRight);
        step(&mut layout, [Op::Refresh { is_active: true }]);
    }
    rest(&mut layout);
    assert_eq!(rect(&layout, 4).loc.x, screen().size.w - 48.);

    // Another Flare: whoever goes, the others come after it.
    for goes in [2, 3] {
        step(
            &mut layout,
            [Op::FocusWindow(goes), Op::MoveWindowToWorkspaceDown(true)],
        );
        assert_eq!((active(&layout), middle(&layout)), (goes, vec![2]));
        assert_eq!(flare(&layout).windows().count(), 3);
        rest(&mut layout);
    }

    // A window that names its parent late has no home any more.
    step(&mut layout, [self::window(5)]);
    let new_parent_id = Some(2);
    step(
        &mut layout,
        [Op::SetParent {
            id: 5,
            new_parent_id,
        }],
    );
    assert_eq!((places(&layout).len(), middle(&layout)), (1, vec![2]));
}

#[test]
fn fullscreen_rests_and_comes_back() {
    let mut layout = open(1..=2);
    step(&mut layout, [Op::FullscreenWindow(2)]);
    rest(&mut layout);
    let all = screen().size.to_i32_round();
    let state = |layout: &Layout<TestWindow>| {
        let mut windows = layout.windows().map(|(_, win)| win);
        let win = windows.find(|win| *win.id() == 2).unwrap();
        (
            win.sizing_mode().is_fullscreen(),
            win.is_windowed_fullscreen(),
            win.size(),
        )
    };
    assert_eq!(state(&layout), (true, false, all));

    call(&mut layout, What::Tab);
    rest(&mut layout);
    assert_eq!(middle(&layout), [1]);
    assert_eq!(state(&layout), (false, true, all));
    let place = flare(&layout).field().drawn(&2).unwrap();
    assert!(inside(place.rect, screen().cell(right(0), 1, false), 0.01));

    call(&mut layout, What::Tab);
    assert_eq!((active(&layout), middle(&layout)), (2, vec![2]));
    rest(&mut layout);
    assert_eq!(state(&layout), (true, false, all));

    // Two that share the screen are not fullscreen.
    pair(&mut layout, None);
    rest(&mut layout);
    let half = screen().slot(Slot::Pair(Side::Left)).size.to_i32_round();
    assert_eq!(state(&layout), (false, false, half));
    assert_eq!(size_of(&layout, 1), half);
}

proptest! {
    #![proptest_config(slow())]

    #[test]
    fn random_operations_in_the_field(large: bool, ops: Vec<Op>) {
        let scale = if large { 0.5 } else { 1. };
        let mut layout = check_ops_with_options(field_options(), [scaled(scale)]);
        step(&mut layout, ops);
    }
}

// From here on: the promises of the design, sections 2 and 8, written from its text and not from
// the engine, by somebody else.

/// The formulas of section 2, written down once more.
struct Paper {
    size: Size<f64, Logical>,
    /// Edge, gap at rest, width and height of the middle, column, column beside a pair, half.
    e: f64,
    g: f64,
    f: f64,
    a: f64,
    c: f64,
    c2: f64,
    p: f64,
}

impl Paper {
    fn new(size: Size<f64, Logical>) -> Self {
        let (w, h) = (size.w, size.h);
        let floor8 = |v: f64| (v / 8.).floor() * 8.;
        let e = (w / 80.).round().clamp(16., 28.);
        let f = floor8((0.62 * w).clamp(f64::min(960., w - 4. * e - 320.), 1440.));
        let c = f64::min((w - f) / 2. - 2. * e, 420.);
        let c2 = ((w - 5. * e - 1520.) / 2.).clamp(f64::min(160., c), c);
        Self {
            size,
            e,
            g: (0.6 * e).round(),
            f,
            a: floor8(h - e - LINE),
            c,
            c2,
            p: floor8((w - 5. * e - 2. * c2) / 2.),
        }
    }

    /// The room of the home `home` in a column with `m` homes.
    fn cell(&self, home: Home, m: usize, pair: bool) -> Rect {
        let Self { e, g, f, a, .. } = *self;
        let (c, middle) = if pair {
            (self.c2, 2. * self.p + e)
        } else {
            (self.c, f)
        };
        let mut best = (0., 0, 0., 0.);
        for k in 1..=3 {
            let r = m.div_ceil(k) as f64;
            let cols = k as f64;
            let cw = (c - (cols - 1.) * g) / cols;
            let ch = (a - (r - 1.) * g) / r;
            let s = f64::min(cw / f, ch / a);
            if s > best.0 {
                best = (s, k, cw, ch);
            }
        }
        let (_, k, cw, ch) = best;
        let col = (home.index % k) as f64;
        let row = (home.index / k) as f64;
        // From the edge of the middle outwards: e, then the column.
        let outer = (self.size.w - middle) / 2. - e - c + col * (cw + g);
        let x = match home.side {
            Side::Left => outer,
            Side::Right => self.size.w - outer - cw,
        };
        Rect::new((x, e + row * (ch + g)).into(), (cw, ch).into())
    }

    /// Where a thing of this size is drawn at rest: `s = min(1, cw/w, ch/h)`, at the outer edge.
    fn rest(&self, home: Home, m: usize, pair: bool, size: Size<f64, Logical>) -> Rect {
        let cell = self.cell(home, m, pair);
        let s = f64::min(cell.size.w / size.w, cell.size.h / size.h).min(1.);
        let size = size.upscale(s);
        let x = match home.side {
            Side::Left => cell.loc.x,
            Side::Right => cell.loc.x + cell.size.w - size.w,
        };
        Rect::new((x, cell.loc.y + (cell.size.h - size.h) / 2.).into(), size)
    }

    fn single(&self) -> Rect {
        Rect::new(
            ((self.size.w - self.f) / 2., self.e).into(),
            (self.f, self.a).into(),
        )
    }

    fn half(&self, side: Side) -> Rect {
        let x = match side {
            Side::Left => (self.size.w - self.e) / 2. - self.p,
            Side::Right => (self.size.w + self.e) / 2.,
        };
        Rect::new((x, self.e).into(), (self.p, self.a).into())
    }
}

fn is_near(a: Rect, b: Rect, slack: f64) -> bool {
    inside(a, b, slack) && inside(b, a, slack)
}

/// A layout with one screen of this size.
fn layout_on(w: f64, h: f64, scale: f64) -> Layout<TestWindow> {
    let mut layout = Layout::with_options(Clock::with_time(Duration::ZERO), field_options());
    let output = Output::new(
        String::from("output1"),
        PhysicalProperties {
            size: Size::default(),
            subpixel: Subpixel::Unknown,
            make: String::new(),
            model: String::new(),
            serial_number: String::new(),
        },
    );
    let size = Size::from((w as i32, h as i32));
    let refresh = 60000;
    let scale = Some(smithay::output::Scale::Fractional(scale));
    output.change_current_state(Some(Mode { size, refresh }), None, scale, None);
    output.user_data().insert_if_missing(|| OutputName {
        connector: String::from("output1"),
        make: None,
        model: None,
        serial: None,
    });
    layout.add_output(output, None);
    layout
}

/// Opens a window that nobody called: it goes home.
fn open_behind(layout: &mut Layout<TestWindow>, params: TestWindowParams) {
    if layout.has_window(&params.id) {
        return;
    }
    layout.add_window(
        TestWindow::new(params),
        AddWindowTarget::Auto,
        None,
        None,
        false,
        false,
        ActivateWindow::No,
    );
}

/// Without looking at each step: opens these windows, lets them answer, and waits.
fn quickly(layout: &mut Layout<TestWindow>, ops: impl IntoIterator<Item = Op>) {
    for op in ops {
        op.apply(layout);
    }
    let ids: Vec<usize> = layout.windows().map(|(_, win)| *win.id()).collect();
    for _ in 0..2 {
        layout.refresh(true);
        for id in &ids {
            Op::Communicate(*id).apply(layout);
        }
        layout.refresh(true);
        Op::AdvanceAnimations { msec_delta: 2000 }.apply(layout);
    }
    layout.refresh(true);
    layout.verify_invariants();
}

/// "Never overlapping, nothing lost", with real windows in the engine: twelve screens, up to forty
/// things, random sizes, a fifth with dialogs, once alone in the middle and once as a pair.
#[test]
fn the_engine_follows_the_paper() {
    let mut dice = Dice(8_2026);
    for (w, h, scale) in SCREENS {
        for count in [1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 14, 20, 31, 40] {
            let mut layout = layout_on(w, h, scale);
            let size = flare(&layout).view_size();
            let (paper, near) = (Paper::new(size), near(w, h, scale));
            let mut ops = vec![];
            let mut dialogs = vec![];
            for id in 1..=count {
                let mut params = TestWindowParams::new(id);
                params.bbox = Rect::from_size(near.middle).to_i32_round();
                ops.push(Op::AddWindow { params });
                // Half of the programs do what they want.
                if dice.below(2) == 0 {
                    let size = Some(dice.size(&near).to_i32_round());
                    ops.push(Op::SetForcedSize { id, size });
                }
                if dice.below(5) == 0 {
                    for n in 0..=dice.below(3) {
                        let mut params = TestWindowParams::new(id * 100 + n);
                        params.parent_id = Some(id);
                        params.bbox = Rect::from_size(dice.size(&near)).to_i32_round();
                        dialogs.push((params.id, id));
                        ops.push(Op::AddWindow { params });
                    }
                }
            }
            quickly(&mut layout, ops);
            let first = 1 + dice.below(count);
            quickly(&mut layout, [Op::FocusWindow(first)]);

            for is_pair in [false, true] {
                if is_pair {
                    layout.active_workspace_mut().unwrap().pair(None);
                    quickly(&mut layout, []);
                }
                let is_pair = is_pair && count > 1;
                let what = format!("{count} on {w}x{h} at {scale}, pair: {is_pair}");
                let ws = flare(&layout);
                let field = ws.field();
                let middle = field.middle();
                assert_eq!(middle.len(), 1 + usize::from(is_pair), "{what}");
                assert!(middle.contains(&first), "{what}");

                // Nothing is lost: everybody has a home, and the homes are those of the order in
                // which they were opened.
                let things: Vec<_> = ws.things().collect();
                assert_eq!(things.len(), count, "{what}");
                for thing in &things {
                    let home = things_home(*thing.id);
                    assert_eq!(thing.home, home, "{what}");
                }

                // One px, because places are rounded to whole ones.
                let px = 1. / scale + 1e-6;
                let len = columns(count);
                for thing in &things {
                    let of_it = |(dialog, of): &(usize, usize)| (of == thing.id).then_some(*dialog);
                    let ids = [*thing.id].into_iter();
                    let ids: Vec<_> = ids.chain(dialogs.iter().filter_map(of_it)).collect();
                    let rects = ids.iter().map(|id| field.drawn(id).unwrap());
                    let rects: Vec<Place> = rects.collect();
                    if middle.contains(thing.id) {
                        // Alone it may stick out of the middle, but it is never drawn smaller; in
                        // a pair it is always inside its half.
                        if is_pair {
                            let halves = [Side::Left, Side::Right].map(|side| paper.half(side));
                            let at = middle.iter().position(|id| id == thing.id).unwrap();
                            assert!(inside(rects[0].rect, halves[at], px), "{what} {rects:?}");
                        } else {
                            assert_eq!(rects[0].zoom, 1., "{what}");
                        }
                        continue;
                    }

                    let len = len[thing.home.side as usize];
                    let cell = paper.cell(thing.home, len, is_pair);
                    for place in &rects {
                        let ok = inside(place.rect, cell, px) && place.zoom <= 1.;
                        assert!(ok || field.is_wide(), "{what} {place:?} {cell:?}");
                    }
                    if ids.len() == 1 && !field.is_wide() {
                        let size = size_of(&layout, *thing.id).to_f64();
                        // A tile is as large as whole px, too.
                        let rest = paper.rest(thing.home, len, is_pair, size);
                        let ok = is_near(rects[0].rect, rest, 2. * px);
                        assert!(ok, "{what} {rects:?} {rest:?}");
                    }
                }
            }
        }
    }
}

/// The home of the thing that was opened as number `id`: left counts 1 3 5, right 2 4 6.
fn things_home(id: usize) -> Home {
    let index = (id - 1) / 2;
    if id % 2 == 1 {
        left(index)
    } else {
        right(index)
    }
}

/// "Exactly two targets change", whichever way it is done, and all homes hold.
#[test]
fn every_way_to_swap_moves_only_two() {
    for count in 2..=11 {
        let mut layout = open(1..=count);
        let mut dice = Dice(count as u64 * 77);
        for _ in 0..30 {
            let before = places(&layout);
            let old = active(&layout);
            let words = [What::Left, What::Right, What::Up, What::Down, What::Tab];
            match dice.below(8) {
                0 => step(&mut layout, [Op::FocusWindow(1 + dice.below(count))]),
                1 => call(&mut layout, What::Home2),
                2 => call(&mut layout, What::TabBack),
                n => call(&mut layout, words[n - 3]),
            }
            layout
                .active_workspace_mut()
                .unwrap()
                .field_mut()
                .end_walk();
            step(&mut layout, [Op::Refresh { is_active: true }]);
            rest(&mut layout);

            let after = places(&layout);
            let moved = zip(&before, &after).filter(|(a, b)| a != b);
            let moved: Vec<usize> = moved.map(|(a, _)| a.0).collect();
            let new = active(&layout);
            let mut two = vec![old, new];
            two.sort_unstable();
            assert_eq!(moved, if old == new { vec![] } else { two });
            assert!(zip(&before, &after).all(|(a, b)| a.1 == b.1));
            assert_eq!(middle(&layout), [new]);
        }
        let size = screen().middle.to_i32_round();
        assert!(layout.windows().all(|(_, win)| win.size() == size));
    }
}

/// "Opening a thing never changes a number, closing one only those below it."
#[test]
fn numbers_hold_whatever_opens_and_closes() {
    let mut dice = Dice(4711);
    let mut layout = open([]);
    let homes = |layout: &_| -> Vec<(usize, Home)> {
        let places = places(layout).into_iter();
        places.map(|(id, home, _)| (id, home)).collect()
    };
    for id in 1..=200 {
        let before = homes(&layout);
        let lens = [Side::Left, Side::Right]
            .map(|side| before.iter().filter(|(_, home)| home.side == side).count());
        if before.len() < 3 || (before.len() < 12 && dice.below(2) == 0) {
            step(&mut layout, [window(id)]);
            let after = homes(&layout);
            assert_eq!(after[..before.len()], before);
            // The end of the shorter column, equal: left.
            let place = if lens[0] <= lens[1] {
                left(lens[0])
            } else {
                right(lens[1])
            };
            assert_eq!(after.last(), Some(&(id, place)));
        } else {
            let (gone, from) = before[dice.below(before.len())];
            step(&mut layout, [Op::CloseWindow(gone)]);
            for (id, home) in homes(&layout) {
                let (_, old) = before.iter().find(|(x, _)| *x == id).unwrap();
                let is_below = old.side == from.side && old.index > from.index;
                let mut new = *old;
                new.index -= usize::from(is_below);
                assert_eq!(home, new);
            }
        }
    }
}

/// "A used, B used, C opens by itself, close B: A."
#[test]
fn what_was_never_used_does_not_come_in() {
    let mut layout = open([1, 2]);
    let mut params = TestWindowParams::new(3);
    params.bbox = Rect::from_size(screen().middle).to_i32_round();
    open_behind(&mut layout, params);
    step(&mut layout, [Op::Refresh { is_active: true }]);
    assert_eq!((active(&layout), middle(&layout)), (2, vec![2]));
    step(&mut layout, [Op::CloseWindow(2)]);
    assert_eq!((active(&layout), middle(&layout)), (1, vec![1]));
    step(&mut layout, [Op::CloseWindow(1)]);
    assert_eq!((active(&layout), middle(&layout)), (3, vec![3]));
}

/// "A in the middle, Tab three times to D, close D: A." Also when Tab goes the other way.
#[test]
fn a_walk_that_ends_with_a_closing() {
    for (what, walk) in [(What::Tab, [3, 2, 1]), (What::TabBack, [1, 2, 3])] {
        let mut layout = open(1..=4);
        for thing in walk {
            call(&mut layout, what);
            assert_eq!(active(&layout), thing);
        }
        step(&mut layout, [Op::CloseWindow(walk[2])]);
        assert_eq!((active(&layout), middle(&layout)), (4, vec![4]));
    }
}

/// The three springs of a thing, solved once more in small steps: critically damped, stiffness
/// 400, and a new target keeps the present speed. Three Tabs within 200 ms.
#[test]
fn the_glide_is_the_one_of_the_design() {
    let mut layout = open(1..=4);
    let values = |layout: &Layout<TestWindow>, id: usize| {
        let place = flare(layout).field().drawn(&id).unwrap();
        let Rect { loc, size } = place.rect;
        [loc.x + size.w / 2., loc.y + size.h / 2., size.w]
    };
    let mut state = [1, 2, 3, 4].map(|id| values(&layout, id).map(|x| (x, 0.)));
    let targets = |layout: &Layout<TestWindow>| {
        let places = places(layout).into_iter().map(|(_, _, rect)| {
            let Rect { loc, size } = rect;
            [loc.x + size.w / 2., loc.y + size.h / 2., size.w]
        });
        places.collect::<Vec<_>>()
    };

    for ms in 0..900 {
        if [0, 70, 140].contains(&ms) {
            call(&mut layout, What::Tab);
        }
        let targets = targets(&layout);
        for (thing, target) in state.iter_mut().zip(&targets) {
            for ((x, v), target) in thing.iter_mut().zip(target) {
                const STEP: f64 = 1e-5;
                for _ in 0..100 {
                    let a = -400. * (*x - target) - 2. * 20. * *v;
                    *v += a * STEP;
                    *x += *v * STEP;
                }
            }
        }
        step(&mut layout, [Op::AdvanceAnimations { msec_delta: 1 }]);
        for id in 1..=4 {
            let engine = values(&layout, id);
            let paper = state[id - 1].map(|(x, _)| x);
            let away = zip(engine, paper).map(|(a, b)| (a - b).abs());
            let away = away.fold(0., f64::max);
            assert!(
                away < 1.,
                "window {id} after {ms} ms: {engine:?}, paper {paper:?}"
            );
        }
    }
    // Three walks back from 4: it is 1 now, and nothing moves.
    assert_eq!(middle(&layout), [1]);
    assert!(!layout.are_animations_ongoing(None));
}

/// A program that comes back after signing in opens at the end of a column, and is given its home a
/// moment later. It comes up there and does not fly across the screen; the other one glides.
#[test]
fn what_is_only_coming_up_does_not_fly_to_its_home() {
    let mut layout = open(1..=4);
    let (_, home, place) = places(&layout)[1];
    let Op::AddWindow { params } = window(5) else {
        unreachable!()
    };
    open_behind(&mut layout, params);
    layout.start_open_animation_for_window(&5);
    step(&mut layout, [Op::AdvanceAnimations { msec_delta: 10 }]);
    let drawn = |layout: &Layout<TestWindow>, id| flare(layout).field().drawn(&id).unwrap().rect;
    assert!(!is_near(drawn(&layout, 5), place, 50.));

    let ws = layout.active_workspace_mut().unwrap();
    ws.field_mut().set_home(&5, home);
    step(&mut layout, [Op::AdvanceAnimations { msec_delta: 10 }]);
    let there = places(&layout);
    assert_eq!(there[4].1, home);
    assert!(is_near(drawn(&layout, 5), there[4].2, 0.01));
    assert!(!is_near(drawn(&layout, 2), there[1].2, 50.));
}

/// "Half way after 84 ms, 90% after 195 ms, done after 495 ms" and a bit: -ln(0.00005) / 20 s.
#[test]
fn the_times_of_a_glide() {
    let mut layout = open(1..=2);
    let width = |layout: &Layout<TestWindow>| {
        let place = flare(layout).field().drawn(&1).unwrap();
        place.rect.size.w
    };
    let from = width(&layout);
    call(&mut layout, What::Home1);
    let to = screen().middle.w;
    for ms in 1..=496 {
        step(&mut layout, [Op::AdvanceAnimations { msec_delta: 1 }]);
        let part = (width(&layout) - from) / (to - from);
        match ms {
            84 => assert!((part - 0.5).abs() < 0.01, "{part}"),
            195 => assert!((part - 0.9).abs() < 0.01, "{part}"),
            496 => assert!(
                !layout.are_animations_ongoing(None),
                "{part}, {} to go",
                to - width(&layout)
            ),
            _ => (),
        }
    }
    assert_eq!(width(&layout), to);
}

/// "Middle exactly 1.0": zoom 1 and whole px after settling, alone, wide and as a pair, also for
/// programs that are smaller than their place.
#[test]
fn whatever_is_in_the_middle_is_sharp() {
    for (w, h, scale) in SCREENS {
        for scale in [scale, 1., 1.25, 1.5, 1.75, 2.] {
            let mut layout = layout_on(w, h, scale);
            quickly(&mut layout, [window(1), window(2), window(3)]);
            let size = Some(Size::from((101, 77)));
            quickly(&mut layout, [Op::SetForcedSize { id: 3, size }]);
            for id in [1, 2, 3] {
                quickly(&mut layout, [Op::FocusWindow(id)]);
                for form in ["alone", "pair", "alone again", "wide", "not wide"] {
                    let ws = layout.active_workspace_mut().unwrap();
                    match form {
                        "alone" => (),
                        "pair" | "alone again" => ws.pair(None),
                        _ => ws.toggle_wide(),
                    }
                    quickly(&mut layout, []);
                    for id in middle(&layout) {
                        let place = flare(&layout).field().drawn(&id).unwrap();
                        let what = format!("{form} {id}: {place:?} on {w}x{h} at {scale}");
                        assert_eq!(place.zoom, 1., "{what}");
                        // An odd size of a program is its own choice; its corner is ours.
                        let Rect { loc, size } = place.rect;
                        let sizes = if id == 3 { [0., 0.] } else { [size.w, size.h] };
                        for v in [loc.x, loc.y].into_iter().chain(sizes) {
                            let px = v * scale;
                            assert!((px - px.round()).abs() < 1e-6, "{what}");
                        }
                    }
                }
            }
        }
    }
}

/// "A new thing asks nobody but itself": what the others are asked for never changes, and a pair
/// asks exactly two.
#[test]
fn only_a_pair_asks_and_only_two() {
    let mut layout = open(1..=6);
    let asked = |layout: &Layout<TestWindow>| -> Vec<(usize, Option<Size<i32, Logical>>)> {
        let mut asked: Vec<_> = layout
            .windows()
            .map(|(_, win)| (*win.id(), win.requested_size()))
            .collect();
        asked.sort_by_key(|(id, _)| *id);
        asked
    };
    let changed = |layout: &Layout<TestWindow>, before: &[(usize, Option<_>)]| -> Vec<usize> {
        let pairs = zip(asked(layout), before).filter(|(a, b)| a != *b);
        pairs.map(|(a, _)| a.0).collect()
    };
    let before = asked(&layout);
    step(&mut layout, [window(7)]);
    rest(&mut layout);
    assert_eq!(changed(&layout, &before), Vec::<usize>::new());

    call(&mut layout, What::Home3);
    rest(&mut layout);
    let before = asked(&layout);
    pair(&mut layout, None);
    assert_eq!(changed(&layout, &before), [3, 7]);
    rest(&mut layout);
    assert_eq!(changed(&layout, &before), [3, 7]);

    // A third one comes in for the partner. Only the new one is asked.
    let before = asked(&layout);
    call(&mut layout, What::Home2);
    rest(&mut layout);
    assert_eq!(changed(&layout, &before), [2]);
}

/// "In a pair the partner stays and gets the keys", even if others were used after it.
#[test]
fn the_partner_stays_although_it_was_never_used() {
    let mut layout = open(1..=3);
    let mut params = TestWindowParams::new(4);
    params.bbox = Rect::from_size(screen().middle).to_i32_round();
    open_behind(&mut layout, params);
    step(&mut layout, [Op::Refresh { is_active: true }]);
    pair(&mut layout, Some(4));
    assert_eq!((active(&layout), middle(&layout)), (3, vec![3, 4]));
    step(&mut layout, [Op::CloseWindow(3)]);
    assert_eq!((active(&layout), middle(&layout)), (4, vec![4]));
}

/// A dialog closes: its window goes on, even if another one was used after it.
#[test]
fn after_a_dialog_comes_its_window() {
    let mut layout = open(1..=2);
    step(&mut layout, [dialog(10, 2)]);
    for id in [1, 10] {
        call(&mut layout, What::Tab);
        layout
            .active_workspace_mut()
            .unwrap()
            .field_mut()
            .end_walk();
        step(&mut layout, [Op::Refresh { is_active: true }]);
        assert_eq!(active(&layout), id);
    }
    step(&mut layout, [Op::CloseWindow(10)]);
    assert_eq!((active(&layout), middle(&layout)), (2, vec![2]));
}

/// Super+F gives the whole width: to one of a pair, to one that is fullscreen, and to one that is
/// on its way to be fullscreen again.
#[test]
fn wide_from_everywhere() {
    let wide = |layout: &mut Layout<TestWindow>| {
        layout.active_workspace_mut().unwrap().toggle_wide();
        step(layout, [Op::Refresh { is_active: true }]);
    };
    let check_wide = |layout: &mut Layout<TestWindow>| {
        rest(layout);
        assert_eq!((active(layout), middle(layout)), (2, vec![2]));
        assert!(flare(layout).field().is_wide());
        let size = screen().slot(Slot::Wide).size.to_i32_round();
        assert_eq!(size_of(layout, 2), size);
        let mut windows = flare(layout).windows();
        let win = windows.find(|win| *win.id() == 2).unwrap();
        assert!(!win.is_windowed_fullscreen() && !win.sizing_mode().is_fullscreen());
    };

    let mut layout = open(1..=2);
    wide(&mut layout);
    check_wide(&mut layout);
    pair(&mut layout, None);
    rest(&mut layout);
    assert_eq!(middle(&layout).len(), 2);
    wide(&mut layout);
    check_wide(&mut layout);

    let mut layout = open(1..=2);
    step(&mut layout, [Op::FullscreenWindow(2)]);
    rest(&mut layout);
    wide(&mut layout);
    check_wide(&mut layout);

    let mut layout = open(1..=2);
    step(&mut layout, [Op::FullscreenWindow(2)]);
    rest(&mut layout);
    call(&mut layout, What::Tab);
    rest(&mut layout);
    call(&mut layout, What::Tab);
    step(&mut layout, [Op::AdvanceAnimations { msec_delta: 50 }]);
    wide(&mut layout);
    check_wide(&mut layout);
}

/// Something fullscreen that rests comes beside the one with the keys: each gets a half.
#[test]
fn a_fullscreen_one_joins_a_pair() {
    let mut layout = open(1..=2);
    step(&mut layout, [Op::FullscreenWindow(2)]);
    rest(&mut layout);
    call(&mut layout, What::Tab);
    rest(&mut layout);
    pair(&mut layout, None);
    rest(&mut layout);
    assert_eq!((active(&layout), middle(&layout)), (1, vec![1, 2]));
    let half = screen().slot(Slot::Pair(Side::Left)).size.to_i32_round();
    assert_eq!([1, 2].map(|id| size_of(&layout, id)), [half, half]);
}

/// A window and its dialog are both fullscreen, as a presentation and its slides. Whoever has the
/// keys is to be seen: nothing else may cover it.
#[test]
fn a_fullscreen_dialog_is_not_covered_by_its_window() {
    let mut layout = open([1]);
    step(&mut layout, [dialog(10, 1), Op::FullscreenWindow(10)]);
    rest(&mut layout);
    step(&mut layout, [Op::FocusWindow(1), Op::FullscreenWindow(1)]);
    rest(&mut layout);
    for id in [10, 1, 10] {
        Op::FocusWindow(id).apply(&mut layout);
        layout.refresh(true);
        assert_eq!((active(&layout), middle(&layout)), (id, vec![id]));
        let tiles = flare(&layout).scrolling().tiles();
        let above: Vec<usize> = tiles.map(|tile| *tile.window().id()).collect();
        assert!(above.iter().all(|x| *x == id), "{above:?} covers {id}");
        rest(&mut layout);
    }
}

/// Two share the middle, and the one without the keys goes fullscreen: still nobody covers
/// another one.
#[test]
fn a_partner_that_goes_fullscreen_covers_nobody() {
    let mut layout = open(1..=3);
    pair(&mut layout, None);
    rest(&mut layout);
    assert_eq!((active(&layout), middle(&layout)), (3, vec![3, 2]));
    layout.set_fullscreen(&2, true);
    layout.refresh(true);
    for id in [1, 2, 3] {
        Op::Communicate(id).apply(&mut layout);
    }
    layout.refresh(true);
    Op::AdvanceAnimations { msec_delta: 2000 }.apply(&mut layout);
    layout.refresh(true);
    assert_eq!(active(&layout), 3);
    let places = places(&layout);
    for (i, (a, _, a_rect)) in places.iter().enumerate() {
        for (b, _, b_rect) in &places[i + 1..] {
            let gap = distance(*a_rect, *b_rect);
            assert!(gap > 0., "{a} {a_rect:?} and {b} {b_rect:?}");
        }
    }
}

/// A size is on its way to a program when somebody presses niri's old key for floating. It may
/// not get lost.
#[test]
fn a_size_on_its_way_is_not_forgotten() {
    let half = screen().slot(Slot::Pair(Side::Left)).size.to_i32_round();
    let mut lost = vec![];
    for was_fullscreen in [false, true] {
        let mut layout = open(1..=2);
        if was_fullscreen {
            step(&mut layout, [Op::FullscreenWindow(2)]);
            rest(&mut layout);
        }
        call(&mut layout, What::Tab);
        rest(&mut layout);
        pair(&mut layout, None);
        step(&mut layout, [Op::ToggleWindowFloating { id: Some(2) }]);
        rest(&mut layout);
        let sizes = [1, 2].map(|id| size_of(&layout, id));
        if sizes != [half, half] {
            lost.push((was_fullscreen, sizes));
        }
    }
    assert_eq!(lost, [], "instead of {half:?}");
}

/// Super+Up and Down go to the next home, and nowhere from the end of the column.
#[test]
fn up_and_down_go_one_step() {
    let mut layout = open(1..=8);
    step(&mut layout, [Op::FocusWindow(7)]);
    for (what, id) in [
        (What::Up, 5),
        (What::Up, 3),
        (What::Down, 5),
        (What::Down, 7),
        (What::Down, 7),
    ] {
        call(&mut layout, what);
        assert_eq!((active(&layout), middle(&layout)), (id, vec![id]));
    }
}

/// Between two refreshes the field still takes a window for fullscreen that is not any more.
#[test]
fn nobody_goes_back_to_a_window_that_left_fullscreen() {
    let next = Op::AddWindowNextTo {
        params: TestWindowParams::new(2),
        next_to_id: 1,
    };
    let ops = [
        scaled(1.),
        window(1),
        Op::FullscreenWindow(1),
        Op::Refresh { is_active: true },
        Op::ToggleWindowFloating { id: None },
        next,
        Op::CloseWindow(2),
    ];
    let layout = check_ops_with_options(field_options(), ops);
    assert_eq!(active(&layout), 1);
}

/// What a person, a program or a shell can do: niri's operations and the words of the field.
#[derive(Debug, Clone, Arbitrary)]
enum Deed {
    #[proptest(weight = 8)]
    Niri(Op),
    #[proptest(weight = 3)]
    OpenBehind(TestWindowParams),
    #[proptest(weight = 6)]
    Call(#[proptest(strategy = "arbitrary_word()")] What),
    #[proptest(weight = 3)]
    LetSuperGo,
    #[proptest(weight = 3)]
    Close(#[proptest(strategy = "1..=5usize")] usize),
    #[proptest(weight = 3)]
    Pair(#[proptest(strategy = "prop::option::of(1..=5usize)")] Option<usize>),
    PairHere(#[proptest(strategy = "1..=5usize")] usize),
    #[proptest(weight = 2)]
    Wide,
    #[proptest(weight = 2)]
    Aside(#[proptest(strategy = "arbitrary_aside()")] What),
    Home {
        #[proptest(strategy = "1..=5usize")]
        id: usize,
        is_left: bool,
        #[proptest(strategy = "0..=6usize")]
        index: usize,
    },
    Offset {
        #[proptest(strategy = "1..=5usize")]
        id: usize,
        #[proptest(strategy = "-3000f64..3000f64")]
        x: f64,
        #[proptest(strategy = "-3000f64..3000f64")]
        y: f64,
    },
    Read(#[proptest(strategy = "1..=5usize")] usize, bool),
    Shared(#[proptest(strategy = "1..=5usize")] usize, bool),
    #[proptest(weight = 3)]
    Distance(#[proptest(strategy = "0..=2u8")] u8),
    /// Two fingers, until they leave the glass.
    #[proptest(weight = 2)]
    Pinch(
        #[proptest(strategy = "-1f64..1f64")] f64,
        #[proptest(strategy = "1..50u64")] u64,
    ),
    Lift,
    #[proptest(weight = 2)]
    Flare(#[proptest(strategy = "0..5usize")] usize),
    #[proptest(weight = 2)]
    Delete(#[proptest(strategy = "0..5usize")] usize),
    Undelete(bool),
    EndDeletion,
    /// The hand takes a thing, and moves it to a place that is a part of the screen.
    #[proptest(weight = 2)]
    Take(#[proptest(strategy = "1..=5usize")] usize),
    #[proptest(weight = 3)]
    Carry(
        #[proptest(strategy = "0f64..1f64")] f64,
        #[proptest(strategy = "0f64..1f64")] f64,
    ),
    #[proptest(weight = 2)]
    Drop,
    PutBack,
    /// Astrid asks for a window.
    #[proptest(weight = 2)]
    Hold(#[proptest(strategy = "1..=5usize")] usize),
    /// All programs answer, and everything comes to a stop.
    #[proptest(weight = 2)]
    Rest,
}

fn arbitrary_word() -> impl Strategy<Value = What> {
    prop_oneof![
        4 => Just(What::Tab),
        1 => Just(What::TabBack),
        1 => Just(What::Left),
        1 => Just(What::Right),
        1 => Just(What::Up),
        1 => Just(What::Down),
        1 => Just(What::Home1),
        1 => Just(What::Home2),
        1 => Just(What::Home3),
    ]
}

fn arbitrary_aside() -> impl Strategy<Value = What> {
    prop_oneof![
        Just(What::ToLeft),
        Just(What::ToRight),
        Just(What::ToUp),
        Just(What::ToDown),
    ]
}

/// What a Flare looks like to a person.
#[derive(Debug, Clone)]
struct Seen {
    /// The columns from top to bottom.
    columns: [Vec<usize>; 2],
    middle: Vec<usize>,
    active: Option<usize>,
    windows: Vec<SeenWindow>,
}

#[derive(Debug, Clone)]
struct SeenWindow {
    id: usize,
    thing: usize,
    /// The size it was asked for last, and the size it has.
    asked: Option<Size<i32, Logical>>,
    own: Size<i32, Logical>,
    /// It is as large as the screen, wherever it rests.
    is_full: bool,
    /// It names a parent, which can be gone.
    is_dialog: bool,
}

/// What a Flare is expected to remember: the windows that had the keyboard, the last one first.
type Used = Vec<usize>;

fn see(ws: &Workspace<TestWindow>) -> Seen {
    let mut columns = [vec![], vec![]];
    for thing in ws.things() {
        // From top to bottom, without a hole.
        let column: &mut Vec<usize> = &mut columns[thing.home.side as usize];
        assert_eq!(thing.home.index, column.len());
        column.push(*thing.id);
    }
    let windows = ws.windows().map(|win| {
        // Some of these programs break the limits that they name themselves.
        let (size, min, max) = (win.size(), win.min_size(), win.max_size());
        SeenWindow {
            id: *win.id(),
            thing: ws.field().thing(win.id()),
            asked: win.requested_size(),
            own: Size::from((
                ensure_min_max_size(size.w, min.w, max.w),
                ensure_min_max_size(size.h, min.h, max.h),
            )),
            is_full: win.is_pending_windowed_fullscreen(),
            is_dialog: win.0.parent_id.get().is_some(),
        }
    });
    Seen {
        columns,
        middle: ws.field().middle(),
        active: ws.active_window().map(|win| *win.id()),
        windows: windows.collect(),
    }
}

/// The promises that hold at every moment, in every Flare.
fn promises(ws: &Workspace<TestWindow>) {
    let seen = see(ws);
    let field = ws.field();
    let homes: Vec<usize> = seen.columns.concat();
    // Each window has exactly one home, its own or that of the thing it belongs to.
    for SeenWindow { id, thing, .. } in &seen.windows {
        let count = homes.iter().filter(|home| *home == thing).count();
        assert_eq!(count, 1, "homes of {id}, thing {thing}: {seen:?}");
    }
    for id in &homes {
        assert!(seen.windows.iter().any(|win| win.id == *id), "{seen:?}");
    }

    // One or two in the middle, with the active one among them.
    let count = seen.middle.len();
    assert!(count <= 2 && (count > 0) == !homes.is_empty(), "{seen:?}");
    assert!(seen.middle.iter().all(|id| homes.contains(id)), "{seen:?}");
    if let Some(active) = seen.active {
        assert!(seen.middle.contains(&field.thing(&active)), "{seen:?}");
    }
    assert_eq!(seen.active.is_some(), !homes.is_empty(), "{seen:?}");

    // Everything at rest is in its own cell of the paper, so nothing overlaps, nothing is outside
    // of the screen and nothing in the strip of the Line.
    let paper = Paper::new(ws.view_size());
    let px = 1. / ws.scale().fractional_scale() + 1e-6;
    let screen = Rect::from_size(ws.view_size());
    for thing in ws.things() {
        let rect = thing.place.rect;
        let mut windows = ws.windows();
        let win = windows.find(|win| win.id() == thing.id).unwrap();
        // Its slot is the whole screen, whatever its size still is.
        let is_full = win.is_pending_windowed_fullscreen();
        if seen.middle.contains(thing.id) {
            if let Some(side) = seen.middle.iter().position(|id| id == thing.id) {
                if count == 2 {
                    let half = paper.half([Side::Left, Side::Right][side]);
                    assert!(inside(rect, half, px), "{} {rect:?} {half:?}", thing.id);
                } else if !field.is_wide() && !is_full {
                    let single = paper.single();
                    let size = rect.size;
                    let fits = size.w <= single.size.w && size.h <= single.size.h;
                    assert!(!fits || inside(rect, single, px), "{} {rect:?}", thing.id);
                }
            }
            continue;
        }
        let len = seen.columns[thing.home.side as usize].len();
        let cell = paper.cell(thing.home, len, count == 2);
        if field.is_wide() {
            assert!(distance(rect, screen) >= -px, "{} {rect:?}", thing.id);
        } else {
            assert!(inside(rect, cell, px), "{} {rect:?} {cell:?}", thing.id);
        }
        assert!(thing.place.zoom > 0. && thing.place.zoom <= 1.);
    }
}

/// What one deed may change in a Flare, and what not.
fn compare(before: &Seen, after: &Seen, deed: &Deed, used: &Used, asks_at_rest: bool) {
    // Homes: who goes leaves no hole, who comes stands at the end. Only an exchange does more.
    let exchanges = matches!(
        deed,
        Deed::Aside(_) | Deed::Home { .. } | Deed::Drop | Deed::Niri(Op::InteractiveMoveEnd { .. })
    );
    if !exchanges {
        for (old, new) in zip(&before.columns, &after.columns) {
            let stays: Vec<_> = old.iter().filter(|id| new.contains(id)).collect();
            let first: Vec<_> = new.iter().take(stays.len()).collect();
            assert_eq!(first, stays, "{deed:?}: {before:?} -> {after:?}");
        }
    }

    // Nobody who rests before and after is asked for another size.
    let rests = |seen: &Seen, win: &SeenWindow| !seen.middle.contains(&win.thing);
    let may_not = |win: &&SeenWindow| rests(after, win) && !win.is_full;
    for win in after.windows.iter().filter(may_not) {
        let old = before.windows.iter().find(|old| old.id == win.id);
        if let Some(old) = old.filter(|old| rests(before, old) && !asks_at_rest) {
            let is_new = win.asked != old.asked && win.asked != Some(win.own);
            assert!(!is_new, "{deed:?}: {old:?} -> {win:?}");
        }
    }

    // The right one comes after a closing.
    let (Deed::Close(gone), Some(active)) = (deed, before.active) else {
        return;
    };
    let thing_of = |id: &usize| before.windows.iter().find(|x| x.id == *id).map(|x| x.thing);
    let has_dialogs = before.windows.iter().filter(|x| x.thing == *gone).count() > 1;
    let (Some(thing), Some(now)) = (thing_of(gone), after.active.as_ref().and_then(thing_of))
    else {
        return;
    };
    if *gone != active {
        // Somebody else was closed. The keys stay where they are.
        assert!(
            after.active == before.active || has_dialogs,
            "{deed:?}: {before:?} -> {after:?}"
        );
    } else if thing != *gone {
        assert_eq!(now, thing, "a dialog of it: {before:?} -> {after:?}");
    } else if !has_dialogs {
        let partner = before.middle.iter().find(|id| *id != gone).copied();
        // Not clear is only what a dialog is worth whose window was closed before.
        let is_clear = !before
            .windows
            .iter()
            .any(|x| x.is_dialog && x.thing == x.id);
        let last = used.iter().find(|id| *id != gone).and_then(thing_of);
        if let Some(expected) = partner.or(last.filter(|_| is_clear)) {
            assert_eq!(
                now, expected,
                "{deed:?}, used {used:?}: {before:?} -> {after:?}"
            );
        }
    }
}

/// The field stays on, and without borders: the system has none, and niri's random ones are wider
/// than any screen.
fn sensible(mut op: Op) -> Op {
    match &mut op {
        Op::UpdateConfig { layout_config } => {
            layout_config.field = Some(Default::default());
            layout_config.border = None;
        }
        Op::AddScaledOutput { layout_config, .. }
        | Op::UpdateOutputLayoutConfig { layout_config, .. }
        | Op::AddNamedWorkspace { layout_config, .. }
        | Op::UpdateWorkspaceLayoutConfig { layout_config, .. } => {
            if let Some(config) = layout_config {
                config.border = None;
            }
        }
        Op::AddWindow { params }
        | Op::AddWindowNextTo { params, .. }
        | Op::AddWindowToNamedWorkspace { params, .. } => sensible_window(params),
        _ => (),
    }
    op
}

/// It opens within the limits that it names itself.
fn sensible_window(params: &mut TestWindowParams) {
    params.rules = None;
    let (min, max) = params.min_max_size;
    let size = &mut params.bbox.size;
    size.w = ensure_min_max_size(size.w, min.w, max.w);
    size.h = ensure_min_max_size(size.h, min.h, max.h);
}

fn do_deeds(scale: f64, deeds: Vec<Deed>) {
    let mut layout = check_ops_with_options(field_options(), [scaled(scale)]);
    let mut used: HashMap<WorkspaceId, Used> = HashMap::new();
    let mut is_walking = false;
    let mut time = Duration::ZERO;
    let mut reads: Vec<usize> = vec![];
    // Shared ones and those that do what they want: no promise about the size they are asked for.
    let mut willful: Vec<usize> = vec![];

    let finish = [Deed::Drop, Deed::Lift, Deed::LetSuperGo, Deed::Rest];
    for deed in deeds.into_iter().chain(finish) {
        // A person who lets nothing but Tab follow on Tab. A closing can come in between.
        let goes_on = matches!(
            deed,
            Deed::Call(What::Tab | What::TabBack) | Deed::Close(_) | Deed::Rest
        );
        if is_walking && !goes_on {
            for ws in layout.workspaces_mut() {
                ws.field_mut().end_walk();
            }
            layout.refresh(true);
            is_walking = false;
        }
        for (_, _, ws) in layout.workspaces() {
            let list = used.entry(ws.id()).or_default();
            list.retain(|id| ws.has_window(id));
            if let Some(active) = ws.active_window().filter(|_| !is_walking) {
                list.retain(|id| id != active.id());
                list.insert(0, *active.id());
            }
        }

        let before: HashMap<WorkspaceId, Seen> = layout
            .workspaces()
            .map(|(_, _, ws)| (ws.id(), see(ws)))
            .collect();
        let carried = layout.workspaces().find_map(|(_, _, ws)| {
            let hand = ws.field().hand()?;
            Some((hand.thing, hand.output.clone(), hand.pos))
        });
        let last_deleted = layout.last_deleted();
        let mut held = None;
        let ws = layout.active_workspace_mut();
        match deed.clone() {
            Deed::Niri(op) => {
                if let Op::SetForcedSize { id, .. } = op {
                    willful.push(id);
                }
                sensible(op).apply(&mut layout)
            }
            Deed::OpenBehind(mut params) => {
                sensible_window(&mut params);
                params.parent_id = params.parent_id.filter(|id| *id < params.id);
                if layout
                    .windows()
                    .all(|(_, win)| win.0.parent_id.get() != Some(params.id))
                {
                    open_behind(&mut layout, params);
                }
            }
            Deed::Call(what) => {
                is_walking = matches!(what, What::Tab | What::TabBack);
                if let Some(ws) = ws {
                    ws.call(what);
                }
            }
            Deed::LetSuperGo => (),
            Deed::Close(id) => Op::CloseWindow(id).apply(&mut layout),
            Deed::Pair(with) => {
                let ws = match &with {
                    Some(id) => layout.flare_of(id),
                    None => ws,
                };
                if let Some(ws) = ws {
                    ws.pair(with.as_ref());
                }
            }
            Deed::PairHere(id) => {
                if let Some(ws) = layout.flare_of(&id) {
                    ws.pair_here(&id);
                }
            }
            Deed::Wide => {
                if let Some(ws) = ws {
                    ws.toggle_wide();
                }
            }
            Deed::Aside(what) => {
                if let Some(ws) = ws {
                    ws.field_mut().move_to_side(what);
                }
            }
            Deed::Home { id, is_left, index } => {
                let home = if is_left { left(index) } else { right(index) };
                if let Some(ws) = layout.flare_of(&id) {
                    ws.field_mut().set_home(&id, home);
                }
            }
            Deed::Offset { id, x, y } => {
                if let Some(ws) = layout.flare_of(&id) {
                    ws.field_mut().set_dialog_offset(&id, (x, y).into());
                }
            }
            Deed::Read(id, read) => {
                if let Some(ws) = layout.flare_of(&id) {
                    ws.field_mut().set_read(&id, read);
                    reads.push(id);
                }
            }
            Deed::Shared(id, shared) => {
                if let Some(ws) = layout.flare_of(&id) {
                    ws.field_mut().set_shared(&id, shared);
                    willful.push(id);
                }
            }
            Deed::Distance(distance) => layout.go_to_distance(distance),
            Deed::Pinch(further, ms) => {
                time += Duration::from_millis(ms);
                if !layout.is_in_fingers() {
                    layout.overview_gesture_begin();
                }
                layout.pinch(further, time);
            }
            Deed::Lift => {
                layout.overview_gesture_end();
            }
            Deed::Flare(n) => layout.switch_workspace(n, true),
            Deed::Delete(n) => {
                let flare = layout.workspaces().map(|(_, _, ws)| ws.id()).nth(n);
                if let Some(flare) = flare {
                    layout.delete_flare(flare);
                }
            }
            Deed::Undelete(is_wanted) => {
                if let Some(flare) = last_deleted {
                    layout.undelete_flare(flare, is_wanted);
                }
            }
            Deed::EndDeletion => {
                if let Some(flare) = last_deleted {
                    layout.end_deletion(flare);
                }
            }
            Deed::Take(id) => {
                let output = layout.active_output().cloned();
                if let Some(output) = output.filter(|_| carried.is_none()) {
                    if layout.has_window(&id) {
                        let pos = Point::from((300., 300.));
                        layout.interactive_move_begin(id, &output, pos);
                        layout.interactive_move_update(&id, (99., 9.).into(), output, pos);
                    }
                }
            }
            Deed::Carry(x, y) => {
                if let Some((id, output, last)) = carried {
                    let size = output_size(&output);
                    let pos = Point::from((x * size.w, y * size.h));
                    layout.interactive_move_update(&id, pos - last, output, pos);
                }
            }
            Deed::Drop => {
                if let Some((id, ..)) = carried {
                    layout.interactive_move_end(&id);
                }
            }
            Deed::PutBack => {
                layout.put_back();
            }
            Deed::Hold(id) => {
                let is_seen = layout.workspaces().any(|(mon, _, ws)| {
                    ws.has_window(&id) && mon.is_some_and(|mon| !mon.is_deleted(ws.id()))
                });
                if is_seen && !layout.is_in_fingers() {
                    layout.close_overview();
                    layout.activate_window(&id);
                    held = Some(id);
                }
            }
            Deed::Rest => {
                let ids: Vec<usize> = layout.windows().map(|(_, win)| *win.id()).collect();
                // A drag that rests on a Flare opens it, but only after a while.
                for _ in 0..6 {
                    for id in &ids {
                        Op::Communicate(*id).apply(&mut layout);
                    }
                    layout.refresh(true);
                    Op::AdvanceAnimations { msec_delta: 2000 }.apply(&mut layout);
                    layout.refresh(true);
                }
            }
        }
        layout.verify_invariants();
        layout.refresh(true);
        layout.verify_invariants();

        // These may ask something at rest: reading, fullscreen, other limits, another screen.
        let asks_at_rest = !reads.is_empty()
            || matches!(
                &deed,
                Deed::Niri(
                    Op::UpdateConfig { .. }
                        | Op::UpdateOutputLayoutConfig { .. }
                        | Op::UpdateWorkspaceLayoutConfig { .. }
                        | Op::FullscreenWindow(_)
                        | Op::SetFullscreenWindow { .. }
                        | Op::ToggleWindowedFullscreen(_)
                )
            );
        for (monitor, _, ws) in layout.workspaces() {
            if monitor.is_none() {
                continue;
            }
            promises(ws);
            if let Some(before) = before.get(&ws.id()) {
                let used = used.get(&ws.id()).cloned().unwrap_or_default();
                compare(before, &see(ws), &deed, &used, asks_at_rest);
            }
        }
        if let Some(id) = held {
            let field = layout.active_workspace().unwrap().field();
            assert!(field.middle().contains(&field.thing(&id)));
            assert_eq!(layout.distance(), 0);
        }
        let rests = matches!(deed, Deed::Rest);
        if rests {
            settled(&layout, &willful);
        }
        if layout.monitors().next().is_some() {
            let is_held = layout.is_in_fingers();
            far::check_far(&mut layout, rests && !is_held);
        }
    }
}

/// Nothing moves, nobody waits for a wake-up, the middle is sharp, and what stands there was asked
/// for the size of its place.
fn settled(layout: &Layout<TestWindow>, willful: &[usize]) {
    for (monitor, _, ws) in layout.workspaces() {
        if monitor.is_none() {
            continue;
        }
        let field = ws.field();
        assert!(!field.is_field_moving() && !field.are_animations_ongoing());
        assert_eq!(field.field_wake(), None);
        let scale = ws.scale().fractional_scale();
        let middle = field.middle();
        for win in ws.windows() {
            let Some(place) = field.drawn(win.id()) else {
                assert!(win.pending_sizing_mode().is_fullscreen());
                continue;
            };
            let is_there = middle.contains(&field.thing(win.id()));
            if middle.contains(win.id()) && !willful.contains(win.id()) {
                let paper = Paper::new(ws.view_size());
                let size = if win.is_pending_windowed_fullscreen() {
                    paper.size
                } else if middle.len() == 2 {
                    paper.half(Side::Left).size
                } else if field.is_wide() {
                    let w = ((paper.size.w - 2. * paper.e) / 8.).floor() * 8.;
                    Size::from((w, paper.a))
                } else {
                    paper.single().size
                };
                let (size, min, max) = (size.to_i32_round(), win.min_size(), win.max_size());
                let size = Size::from((
                    ensure_min_max_size(size.w, min.w, max.w),
                    ensure_min_max_size(size.h, min.h, max.h),
                ));
                // One that opened with a size of its own may keep it.
                let asked = win.requested_size().unwrap_or(size);
                let is_first = asked == win.0.initial_bbox.size;
                assert!(asked == size || is_first, "{} {asked:?} {size:?}", win.id());
            }
            if is_there && middle.len() == 1 {
                assert_eq!(place.zoom, 1., "{}", win.id());
                let loc = [place.rect.loc.x, place.rect.loc.y].map(|v| v * scale);
                let is_whole = |v: f64| (v - v.round()).abs() < 1e-4;
                assert!(loc.into_iter().all(is_whole), "{} {place:?}", win.id());
            }
            if !is_there && !field.is_wide() {
                let home = ws.things().find(|x| *x.id == field.thing(win.id()));
                let home = home.unwrap().home;
                let len = ws.things().filter(|x| x.home.side == home.side).count();
                let cell = Paper::new(ws.view_size()).cell(home, len, middle.len() == 2);
                let px = 1. / scale + 1e-4;
                assert!(inside(place.rect, cell, px), "{} {place:?}", win.id());
            }
        }
    }
}

proptest! {
    #![proptest_config(ProptestConfig {
        // niri's own random tests only run when asked. This one always runs a little.
        cases: u32::max(slow().cases, 200),
        max_shrink_iters: 20_000,
        ..ProptestConfig::default()
    })]

    /// niri's operations mixed with the words of the field, and after every step all promises.
    #[test]
    fn random_deeds_break_no_promise(large: bool, deeds: Vec<Deed>) {
        do_deeds(if large { 0.5 } else { 1. }, deeds);
    }
}
