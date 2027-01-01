//! The three distances, without programs: where the Flares stand, and that they do not jump.

use super::*;
use crate::layout::workspace::WorkspaceId;

/// Things in as many Flares, one in each.
fn flares(scale: f64, count: usize) -> Layout<TestWindow> {
    let mut layout = check_ops_with_options(field_options(), [scaled(scale)]);
    for id in 0..count {
        step(&mut layout, [Op::FocusWorkspace(id), window(id + 1)]);
    }
    rest(&mut layout);
    layout
}

/// Where each Flare that can be seen is drawn now, by the number of its workspace.
fn drawn(layout: &Layout<TestWindow>) -> Vec<(WorkspaceId, Rect)> {
    let mon = layout.active_monitor_ref().unwrap();
    let flares = mon.flares_to_draw();
    let mut flares: Vec<_> = flares.iter().map(|(ws, rect)| (ws.id(), *rect)).collect();
    flares.sort_by_key(|(id, _)| id.get());
    flares
}

fn wait(layout: &mut Layout<TestWindow>, msec_delta: i32) {
    step(layout, [Op::AdvanceAnimations { msec_delta }]);
}

fn go(layout: &mut Layout<TestWindow>, distance: u8) {
    layout.go_to_distance(distance);
    step(layout, [Op::Refresh { is_active: true }]);
}

/// How far the farthest side of one is from that of the other.
fn off(a: Rect, b: Rect) -> f64 {
    let ends = |rect: Rect| [rect.loc, rect.loc + rect.size.to_point()];
    let ways = zip(ends(a), ends(b)).map(|(a, b)| a - b);
    ways.map(|way| way.x.abs().max(way.y.abs()))
        .fold(0., f64::max)
}

/// How far a point is from the line between two others.
fn off_line(point: Point<f64, Logical>, from: Point<f64, Logical>, to: Point<f64, Logical>) -> f64 {
    let (way, to_point) = (to - from, point - from);
    let long = way.x.hypot(way.y);
    if long < 1e-6 {
        return to_point.x.hypot(to_point.y);
    }
    (way.x * to_point.y - way.y * to_point.x).abs() / long
}

/// "From far into any Flare each corner stays on its line within 1 px."
#[test]
fn the_way_in_is_straight() {
    for (scale, count) in [(1., 2), (1.5, 5), (0.5, 12)] {
        let mut layout = flares(scale, count);
        for target in 0..=count {
            go(&mut layout, 1);
            wait(&mut layout, 2000);
            let before = drawn(&layout);
            assert_eq!(before.len(), count + 1, "all are seen");
            step(&mut layout, [Op::FocusWorkspace(target)]);
            assert_eq!(drawn(&layout), before, "choosing one moves nothing");

            let id = flare(&layout).id();
            let screen = Rect::from_size(flare(&layout).view_size());
            let from = layout.active_monitor_ref().unwrap().flare_rect(target);
            go(&mut layout, 0);
            let mut width = from.size.w;
            for _ in 0..60 {
                wait(&mut layout, 16);
                let now = drawn(&layout);
                let mut now = now.iter().find(|(x, _)| *x == id).unwrap().1;
                // The things in it are drawn with this size, not with the rounded one.
                let zoom = layout.active_monitor_ref().unwrap().overview_zoom();
                now.size = screen.size.upscale(zoom);
                let corners = |rect: Rect| {
                    let Size { w, h, .. } = rect.size;
                    let corners = [(0., 0.), (w, 0.), (0., h), (w, h)];
                    corners.map(|corner| rect.loc + Point::from(corner))
                };
                for (now, (from, to)) in zip(corners(now), zip(corners(from), corners(screen))) {
                    let off = off_line(now, from, to) * scale;
                    assert!(off <= 1., "{count} Flares, into {target}: {off} px");
                }
                assert!(now.size.w >= width - 1e-6, "never back");
                width = now.size.w;
            }
            wait(&mut layout, 2000);
            assert_eq!(drawn(&layout), [(id, screen)]);
        }
    }
}

/// The step to the world and back begins where the Flares are, also in the middle of the way.
#[test]
fn the_step_to_the_world_does_not_jump() {
    let mut layout = flares(1., 5);
    let still = |layout: &mut Layout<TestWindow>, distance| {
        let before = drawn(layout);
        go(layout, distance);
        for ((_, before), (_, now)) in zip(before, drawn(layout)) {
            assert!(off(before, now) <= 1., "{before:?} and {now:?}");
        }
    };
    go(&mut layout, 1);
    wait(&mut layout, 2000);
    let far = drawn(&layout);
    for (distance, ms) in [(2, 60), (1, 60), (2, 2000), (1, 60), (2, 60), (1, 2000)] {
        still(&mut layout, distance);
        wait(&mut layout, ms);
        if (distance, ms) == (2, 2000) {
            let zoom = layout.active_monitor_ref().unwrap().overview_zoom();
            assert!((zoom - 0.03).abs() < 1e-6);
        } else if ms == 60 {
            assert!(layout.is_field_moving());
        }
    }
    assert_eq!(drawn(&layout), far);
}

/// "One spring moves all from the old places to the new ones": nothing jumps when a Flare comes or
/// goes, not even in the middle of another movement.
#[test]
fn a_flare_comes_and_goes_without_a_jump() {
    let mut layout = flares(1., 5);
    go(&mut layout, 1);
    wait(&mut layout, 2000);
    let ids = |layout: &_| drawn(layout).iter().map(|(id, _)| *id).collect::<Vec<_>>();
    let all = ids(&layout);

    let still = |before: &[(WorkspaceId, Rect)], layout: &_| {
        for (id, rect) in drawn(layout) {
            if let Some((_, before)) = before.iter().find(|(x, _)| *x == id) {
                assert!(off(*before, rect) <= 1., "{before:?} and {rect:?}");
            }
        }
    };
    let before = drawn(&layout);
    layout.delete_flare(all[1]).unwrap();
    step(&mut layout, [Op::Refresh { is_active: true }]);
    still(&before, &layout);
    assert!(!ids(&layout).contains(&all[1]));
    wait(&mut layout, 60);

    // While they move, one more goes, the first one comes back, and a new one comes.
    let before = drawn(&layout);
    layout.delete_flare(all[3]).unwrap();
    step(&mut layout, [Op::Refresh { is_active: true }]);
    still(&before, &layout);
    wait(&mut layout, 60);
    let before = drawn(&layout);
    layout.undelete_flare(all[1], false);
    step(&mut layout, [Op::Refresh { is_active: true }]);
    still(&before, &layout);
    wait(&mut layout, 60);
    let before = drawn(&layout);
    step(&mut layout, [Op::FocusWorkspace(4)]);
    let there = flare(&layout).id();
    step(&mut layout, [window(9)]);
    still(&before, &layout);
    assert_eq!(flare(&layout).id(), there);
    wait(&mut layout, 2000);
    check_far(&mut layout, true);

    layout.undelete_flare(all[3], false);
    step(&mut layout, [Op::Refresh { is_active: true }]);
    wait(&mut layout, 2000);
    assert_eq!(ids(&layout)[..6], all[..]);
    check_far(&mut layout, true);
}

/// A window that is taken along stands still, and its new Flare comes in around it.
#[test]
fn what_is_taken_along_stands_still() {
    let mut layout = flares(1., 2);
    step(&mut layout, [window(3)]);
    rest(&mut layout);
    let seen = |layout: &Layout<TestWindow>| {
        let ws = flare(layout);
        let at = drawn(layout).iter().find(|(id, _)| *id == ws.id())?.1;
        let mut rect = ws.field().drawn(&3)?.rect;
        rect.loc += at.loc;
        Some(rect)
    };
    let before = seen(&layout).unwrap();
    step(&mut layout, [Op::MoveWindowToWorkspaceUp(true)]);
    assert_eq!(middle(&layout), [3]);
    for _ in 0..60 {
        let now = seen(&layout).unwrap();
        assert!(off(before, now) <= 1.5, "{before:?} and {now:?}");
        wait(&mut layout, 16);
    }
}

/// The promises about Flares that hold after every step. `rests` says that nothing moves.
pub(super) fn check_far(layout: &mut Layout<TestWindow>, rests: bool) {
    let distance = layout.distance();
    let present = layout.active_output().cloned();
    let outputs: Vec<_> = layout.monitors().map(|mon| mon.output().clone()).collect();
    for output in &outputs {
        layout.focus_output(output);
        assert_eq!(layout.distance(), distance, "the same on all screens");
        let mon = layout.active_monitor_ref().unwrap();
        assert!(mon.overview_zoom() > 0., "inside out");

        // The present one can be seen, and the last one is empty.
        let present = mon.active_workspace_ref().id();
        assert!(!mon.is_deleted(present));
        let last = mon.workspaces.last().unwrap();
        assert!(!last.has_windows_or_name() && !mon.is_deleted(last.id()));

        // No two stand on one place, and each is where it is said to be.
        let shown = mon.workspaces.iter().enumerate();
        let shown = shown.filter(|(_, ws)| !mon.is_deleted(ws.id()));
        let shown: Vec<_> = shown
            .map(|(idx, ws)| (ws.id(), mon.flare_rect(idx)))
            .collect();
        for (i, (_, a)) in shown.iter().enumerate() {
            for (_, b) in &shown[i + 1..] {
                assert!(super::distance(*a, *b) > 0., "{a:?} and {b:?}");
            }
        }
        for (id, rect) in drawn(layout).iter().filter(|_| rests) {
            let (_, place) = shown.iter().find(|(x, _)| x == id).unwrap();
            // Its corners are whole pixels.
            let px = 1. / output.current_scale().fractional_scale();
            assert!(off(*rect, *place) <= 0.51 * px, "{rect:?} and {place:?}");
        }
        if rests {
            assert!(!layout.is_field_moving());
        }
    }
    if let Some(output) = present {
        layout.focus_output(&output);
    }
}

proptest! {
    /// Flares, screens, distances and hands in any order.
    #[test]
    fn flares_hold_together(steps in prop::collection::vec((0..18u8, 0..6usize), 1..50)) {
        let mut layout = check_ops_with_options(field_options(), [Op::AddOutput(1)]);
        let mut next = 1;
        for (what, n) in steps {
            let id = n + 1;
            let flares = layout.workspaces().map(|(_, _, ws)| ws.id());
            let named = flares.collect::<Vec<_>>().get(n).copied();
            let window = 1 + n % next;
            let has_window = layout.has_window(&window);
            let output_idx = 1 + n % 2;
            let (px, py) = (n as f64 * 250., n as f64 * 130.);
            let (dx, dy) = (40., 40.);
            let op = match what {
                0 | 1 => {
                    next += 1;
                    super::window(next - 1)
                }
                2 if has_window => Op::CloseWindow(window),
                3 | 4 => Op::FocusWorkspace(n),
                5 => Op::MoveWindowToWorkspace {
                    window_id: None,
                    workspace_idx: n,
                },
                6 => Op::AddOutput(2),
                7 => Op::RemoveOutput(1 + n % 2),
                8 => Op::FocusOutput(1 + n % 2),
                9 => Op::OverviewGestureBegin,
                10 => Op::OverviewGestureEnd,
                11 if has_window => Op::InteractiveMoveBegin { window, output_idx, px, py },
                12 if has_window => {
                    Op::InteractiveMoveUpdate { window, dx, dy, output_idx, px, py }
                }
                13 if has_window => Op::InteractiveMoveEnd { window },
                14 => Op::AdvanceAnimations { msec_delta: 40 },
                _ => {
                    match (what, named) {
                        (15, Some(flare)) => drop(layout.delete_flare(flare)),
                        (16, Some(flare)) => layout.undelete_flare(flare, n % 2 == 0),
                        (17, Some(flare)) if layout.last_deleted() == Some(flare) => {
                            layout.end_deletion(flare);
                        }
                        (2, _) => {
                            layout.pinch(id as f64 / 3. - 1., Duration::ZERO);
                        }
                        _ => layout.go_to_distance((n % 3) as u8),
                    }
                    Op::Refresh { is_active: true }
                }
            };
            step(&mut layout, [op]);
            if layout.monitors().next().is_some() {
                check_far(&mut layout, false);
            }
        }
        for window in 1..next {
            if layout.has_window(&window) {
                step(&mut layout, [Op::InteractiveMoveEnd { window }]);
            }
        }
        step(&mut layout, [Op::OverviewGestureEnd]);
        rest(&mut layout);
        if layout.monitors().next().is_some() {
            check_far(&mut layout, true);
        }
    }
}
