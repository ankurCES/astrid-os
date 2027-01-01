//! What the field adds to a screen and its Flares: the three distances, deleting a Flare, and what
//! concerns more than one Flare.
//!
//! From near the Flares stand in one row, from afar in a grid. niri's progress of the overview goes
//! from 0, here, to 1, far, and each Flare is on the straight line between its two places. From
//! there our own number goes on to the world, 0 to 1.

use std::iter::zip;
use std::time::Duration;

use niri_config::CornerRadius;
use smithay::backend::renderer::element::utils::{
    Relocate, RelocateRenderElement, RescaleRenderElement,
};
use smithay::backend::renderer::element::{Id, Kind};
use smithay::backend::renderer::Color32F;
use smithay::output::Output;
use smithay::utils::{Logical, Point, Rectangle, Size};

use super::{Monitor, MonitorInnerRenderElement, MonitorRenderElement, WorkspaceSwitch};
use crate::animation::{Animation, Curve};
use crate::layout::field::{between, row, Far, Place};
use crate::layout::floating::field::drag::{Hand, Spot};
use crate::layout::floating::field::grow;
use crate::layout::floating::field::ring::{Ring, Style};
use crate::layout::tile::TileRenderElement;
use crate::layout::workspace::{Workspace, WorkspaceId};
use crate::layout::{
    ActivateWindow, Layout, LayoutElement, OverviewProgress, OVERVIEW_GESTURE_MOVEMENT,
};
use crate::render_helpers::renderer::NiriRenderer;
use crate::render_helpers::solid_color::SolidColorRenderElement;
use crate::render_helpers::RenderCtx;
use crate::utils::output_size;

type Rect = Rectangle<f64, Logical>;

/// How far one pulls beyond the last distance to get to the next one, as a part of a whole way.
const PULL: f64 = 0.25;

/// The gold line around the present Flare: thickness, distance. The line around a place where a
/// thing can be dropped is as thick.
const MARK: (f64, f64) = (2., 6.);

/// The plus in the empty Flare: length and thickness, as parts of the height of the Flare.
const PLUS: (f64, f64) = (0.12, 0.006);

/// The radius of the corners of a Flare from afar.
const ROUND: f32 = 14.;

/// How much darker a Flare gets that is about to be deleted.
const SHADE: f64 = 0.6;

/// The distance at which one sees the Flares of this screen, and what is on the way.
#[derive(Debug)]
pub struct State<I> {
    /// Whether one looks at the world. Counts only while niri's overview is open.
    is_world: bool,
    world: Option<Animation>,
    /// The Flares of the grid, as they stood there at the last refresh.
    grid: Vec<WorkspaceId>,
    /// They move, because one has come or gone.
    moves: Option<Moves>,
    deleted: Vec<Deleted>,
    /// The button that deletes this Flare is held.
    closing: Option<(WorkspaceId, Animation)>,
    /// Something is carried by hand, on this screen or another one.
    is_carrying: bool,
    /// Where the windows of this screen were seen at the last refresh.
    seen: Vec<Seen<I>>,
    /// Everything we draw is a part of it.
    id: Id,
    /// The gold line around the present Flare.
    present: Ring,
}

#[derive(Debug)]
struct Moves {
    from: Vec<(WorkspaceId, Rect)>,
    /// How wide each of them was.
    width: f64,
    anim: Animation,
}

/// A Flare that is out of sight and can still be brought back.
#[derive(Debug)]
struct Deleted {
    flare: WorkspaceId,
    /// Its place before.
    idx: usize,
    when: Duration,
}

#[derive(Debug)]
struct Seen<I> {
    window: I,
    /// `None` while it is in the hand.
    flare: Option<WorkspaceId>,
    /// Counted from the corner of all screens.
    rect: Rect,
}

/// Where a thing in the hand would go.
enum Drop<I> {
    /// Another place in its Flare.
    Spot(Spot<I>),
    /// Another Flare.
    Flare(Output, usize),
}

impl<I> Default for State<I> {
    fn default() -> Self {
        Self {
            is_world: false,
            world: None,
            grid: vec![],
            moves: None,
            deleted: vec![],
            closing: None,
            is_carrying: false,
            seen: vec![],
            id: Id::new(),
            present: Ring::default(),
        }
    }
}

impl<I> State<I> {
    /// How far it is on the way to the world.
    fn world(&self) -> f64 {
        let there = f64::from(u8::from(self.is_world));
        let world = self.world.as_ref();
        world.map_or(there, Animation::value).clamp(0., 1.)
    }

    fn is_moving(&self) -> bool {
        let is_shading = |(_, anim): &(_, Animation)| !anim.is_done();
        self.world.is_some()
            || self.moves.is_some()
            || self.closing.as_ref().is_some_and(is_shading)
    }
}

impl<W: LayoutElement> Monitor<W> {
    /// Whether the Flares stand where [`Self::far_flares`] says, not in niri's column.
    pub(super) fn is_far(&self) -> bool {
        self.options.layout.field.is_some()
    }

    pub(super) fn is_far_moving(&self) -> bool {
        let is_hand_moving = |ws: &Workspace<W>| ws.field().hand().is_some_and(Hand::is_moving);
        self.far.is_moving() || self.workspaces.iter().any(is_hand_moving)
    }

    pub(super) fn advance_far(&mut self) {
        let far = &mut self.far;
        far.world = far.world.take().filter(|anim| !anim.is_done());
        far.moves = far.moves.take().filter(|moves| !moves.anim.is_done());
        for ws in &mut self.workspaces {
            ws.field_mut().advance_hand();
        }
    }

    /// From 0, near, to 1, far.
    fn far_progress(&self) -> f64 {
        self.overview_progress.as_ref().map_or(0., |p| p.value())
    }

    pub fn far_zoom(&self) -> Option<f64> {
        self.is_far().then(|| {
            let far = self.grid_rects(&self.shown())[0].size.w / self.view_size.w;
            // Fingers can pull a little further than that, but nothing may turn inside out.
            f64::max(1. + (far - 1.) * self.far_progress(), far / 2.)
        })
    }

    /// The present Flare, a fraction while the row moves.
    pub(super) fn far_idx(&self) -> f64 {
        let switch = self.workspace_switch.as_ref();
        switch.map_or(
            self.active_workspace_idx as f64,
            WorkspaceSwitch::current_idx,
        )
    }

    /// From afar nothing moves when a Flare is chosen. So its number counts at once, and the way
    /// in is straight. Returns `false` if the row can be seen.
    pub(super) fn choose_from_afar(&mut self) -> bool {
        let is_there = self.is_far() && self.far_progress() == 1.;
        if is_there {
            self.workspace_switch = None;
            self.clean_up_workspaces();
        }
        is_there
    }

    /// The Flares of the grid, which are all but the deleted ones.
    fn shown(&self) -> Vec<WorkspaceId> {
        let ids = self.workspaces.iter().map(Workspace::id);
        ids.filter(|id| !self.is_deleted(*id)).collect()
    }

    pub fn is_deleted(&self, flare: WorkspaceId) -> bool {
        self.far.deleted.iter().any(|gone| gone.flare == flare)
    }

    /// Where these Flares stand at the far end of the way.
    fn grid_rects(&self, flares: &[WorkspaceId]) -> Vec<Rect> {
        let far = self.grid(flares.len());
        let world = self.far.world();
        let rects = (0..flares.len()).map(|slot| far.flare(slot, world));
        let Some(Moves { from, width, anim }) = &self.far.moves else {
            return rects.collect();
        };
        let moved = |(flare, to): (&WorkspaceId, Rect)| {
            let known = from.iter().find(|(id, _)| id == flare);
            let from = known.map(|(_, rect)| *rect).unwrap_or_else(|| {
                // A new one stands there already, but all have the same size.
                let size = to.size.upscale(width / to.size.w);
                let corner = (to.size - size).to_point().downscale(2.);
                Rectangle::new(to.loc + corner, size)
            });
            between(from, to, anim.value())
        };
        zip(flares, rects).map(moved).collect()
    }

    pub(super) fn far_flares(&self) -> Option<Vec<Rect>> {
        let size = self.view_size.upscale(self.far_zoom()?);
        let scale = self.scale.fractional_scale();
        let round = |corner: Point<f64, Logical>| -> Point<f64, Logical> {
            corner.to_physical_precise_round(scale).to_logical(scale)
        };
        let shown = self.shown();
        let grid = self.grid_rects(&shown);
        let (from, progress) = (self.far_idx(), self.far_progress());

        let place = |(idx, ws): (usize, &Workspace<W>)| {
            let near = row(self.view_size, idx as f64 - from);
            let loc = match shown.iter().position(|id| *id == ws.id()) {
                Some(slot) => between(near, grid[slot], progress).loc,
                // Out of sight.
                None => Point::from((-2. * self.view_size.w, 0.)),
            };
            // No corner is farther than half a pixel from its way.
            Rectangle::from_extremities(round(loc), round(loc + size.to_point()))
        };
        Some(self.workspaces.iter().enumerate().map(place).collect())
    }

    /// The last one is always empty: the place for a new Flare.
    pub fn empty_flare_idx(&self) -> usize {
        self.workspaces.len() - 1
    }

    /// Where a Flare stands on the screen once nothing moves.
    pub fn flare_rect(&self, idx: usize) -> Rect {
        if !self.overview_open {
            let steps = idx as f64 - self.active_workspace_idx as f64;
            return row(self.view_size, steps);
        }
        let shown = self.shown();
        let slot = shown.iter().position(|id| *id == self.workspaces[idx].id());
        let far = self.grid(shown.len());
        let world = f64::from(u8::from(self.far.is_world));
        far.flare(slot.unwrap_or(shown.len() - 1), world)
    }

    /// The Flare at so many steps to the right and below in the grid. With `is_ring` the first one
    /// comes after the last.
    pub fn flare_beside(&self, right: isize, down: isize, is_ring: bool) -> Option<WorkspaceId> {
        let shown = self.shown();
        let present = self.workspaces[self.active_workspace_idx].id();
        let at = shown.iter().position(|id| *id == present)?;
        let columns = self.grid(shown.len()).columns;
        let to = if is_ring {
            (at + shown.len()).checked_add_signed(right)? % shown.len()
        } else if down == 0 {
            at.checked_add_signed(right)?
        } else {
            let last = shown.len() - 1;
            let row = (at / columns).checked_add_signed(down)?;
            // The last row can be shorter.
            let is_row = row <= last / columns;
            is_row.then(|| (row * columns + at % columns).min(last))?
        };
        shown.get(to).copied()
    }

    /// The Flares from the top one down. The present one comes first, even before one sees it: a
    /// window that was taken along stands above the things of the Flare that goes.
    pub(in crate::layout) fn flares_to_draw(&self) -> Vec<(&Workspace<W>, Rect)> {
        let flares = self.workspaces_with_render_geo();
        if !self.is_far() {
            return flares.collect();
        }
        let present = &self.workspaces[self.active_workspace_idx];
        let others = flares.filter(|(ws, _)| ws.id() != present.id());
        let place = self.workspaces_render_geo().nth(self.active_workspace_idx);
        let first = place.map(|rect| (present, rect));
        first.into_iter().chain(others).collect()
    }

    /// niri draws all Flares in four passes, because its windows can be on the way between them.
    /// Here they never are, and each Flare is drawn whole, for it hides what is below it.
    pub(super) fn passes(&self) -> Vec<(u8, Vec<(&Workspace<W>, Rect)>)> {
        if self.is_far() {
            let flares = self.flares_to_draw().into_iter();
            return flares
                .flat_map(|flare| [(1, vec![flare]), (3, vec![flare])])
                .collect();
        }
        let all = |pass| self.workspaces_with_render_geo_cull(matches!(pass, 1 | 3));
        (0..4).map(|pass| (pass, all(pass).collect())).collect()
    }

    fn distance_spring(&self, from: f64, to: f64) -> Animation {
        let config = self.options.animations.overview_open_close.0;
        Animation::new(self.clock.clone(), from, to, 0., config)
    }

    fn set_world(&mut self, is_world: bool) {
        if self.is_far() && self.far.is_world != is_world {
            let (from, to) = (self.far.world(), f64::from(u8::from(is_world)));
            self.far.world = Some(self.distance_spring(from, to));
            self.far.is_world = is_world;
        }
    }

    /// Sees which Flares have come and gone. From afar all others move to their new places.
    fn refresh_grid(&mut self) {
        // Who walks to a deleted Flare brings it back.
        let present = self.workspaces[self.active_workspace_idx].id();
        let is_here = |flare| self.workspaces.iter().any(|ws| ws.id() == flare);
        let deleted = &mut self.far.deleted;
        deleted.retain(|gone| gone.flare != present && is_here(gone.flare));

        let shown = self.shown();
        if self.far.grid == shown {
            return;
        }
        let old = std::mem::replace(&mut self.far.grid, shown);
        let rects = self.grid_rects(&old);
        let width = rects.first().map(|rect| rect.size.w);
        let width = width.filter(|_| self.overview_progress.is_some());
        self.far.moves = width.map(|width| Moves {
            from: zip(old, rects).collect(),
            width,
            anim: self.distance_spring(0., 1.),
        });
    }

    /// Gives a Flare another number, but none behind the empty one, nor before the one that
    /// somebody may have wished above the first.
    fn move_flare(&mut self, flare: WorkspaceId, idx: usize) {
        let Some(from) = self.idx_of_ws(flare) else {
            return;
        };
        let present = self.workspaces[self.active_workspace_idx].id();
        let ws = self.workspaces.remove(from);
        let first = usize::from(self.options.layout.empty_workspace_above_first);
        let idx = idx.max(first).min(self.workspaces.len() - 1);
        self.workspaces.insert(idx, ws);
        self.active_workspace_idx = self.idx_of_ws(present).unwrap_or(idx);
        self.workspace_switch = None;
        self.clean_up_workspaces();
    }

    fn delete_flare(&mut self, flare: WorkspaceId) -> Option<Duration> {
        let idx = self.idx_of_ws(flare)?;
        let is_empty = !self.workspaces[idx].has_windows_or_name();
        if is_empty || self.is_deleted(flare) {
            return None;
        }
        let is_present = idx == self.active_workspace_idx;
        let empty = self.workspaces[self.empty_flare_idx()].id();
        let shown = self.shown();
        let slot = shown.iter().position(|id| *id == flare)?;
        let mut others = shown[slot..].iter().chain(shown[..slot].iter().rev());
        let next = others.find(|id| **id != flare && **id != empty);
        let next = *next.unwrap_or(&empty);

        self.move_flare(flare, usize::MAX);
        if let Some(next) = self.idx_of_ws(next).filter(|_| is_present) {
            self.activate_workspace(next);
        }
        let when = self.clock.now_unadjusted();
        self.far.deleted.push(Deleted { flare, idx, when });
        Some(when)
    }

    /// Where this many Flares stand from afar.
    fn grid(&self, flares: usize) -> Far {
        let top = self.options.layout.field.as_ref().map_or(0., |x| x.top);
        Far::new(self.view_size, flares, top)
    }

    /// Gold around the present Flare. The world is dark.
    pub(super) fn render_far<R: NiriRenderer>(
        &self,
        renderer: &mut R,
        push: &mut dyn FnMut(MonitorRenderElement<R>),
    ) {
        let progress = self.far_progress().clamp(0., 1.);
        let Some(flares) = self.far_flares().filter(|_| progress > 0.) else {
            return;
        };
        let world = self.far.world();
        if world > 0. {
            let backdrop = Color32F::from(self.options.overview.backdrop_color);
            push(self.mark(0, Rectangle::from_size(self.view_size), backdrop, world));
        }

        // Now only the place counts where it would go.
        if self.far.is_carrying {
            return;
        }
        let empty = self.empty_flare_idx();
        let at = |idx: f64| {
            // The deleted one has no place, and the empty one comes after it.
            let idx = (idx as usize).min(empty);
            let is_shown = !self.is_deleted(self.workspaces[idx].id());
            flares[if is_shown { idx } else { empty }]
        };
        let idx = self.far_idx().max(0.);
        let present = between(at(idx.floor()), at(idx.ceil()), idx.fract());
        let Some(colors) = &self.options.layout.field else {
            return;
        };
        let style = Style {
            width: MARK.0,
            round: CornerRadius::from(ROUND + (MARK.0 + MARK.1) as f32),
            color: colors.gold,
            alpha: progress,
        };
        let scale = self.scale.fractional_scale();
        let rect = grow(present, MARK.0 + MARK.1);
        let push = &mut |elem| push(still(MonitorInnerRenderElement::from(elem)));
        self.far.present.render(renderer, rect, style, scale, push);
    }

    /// What is above the things of this Flare from afar: a line around it, and a plus if it is the
    /// empty one.
    pub(super) fn render_marks<R: NiriRenderer>(
        &self,
        renderer: &mut R,
        ws: &Workspace<W>,
        rect: Rect,
        push: &mut dyn FnMut(MonitorRenderElement<R>),
    ) {
        let progress = self.far_progress().clamp(0., 1.);
        if !self.is_far() || progress == 0. {
            return;
        }
        let Some(colors) = &self.options.layout.field else {
            return;
        };
        // Flares are counted from 1, so the first numbers are free for the marks above all.
        let first = ws.id().get() as usize * 8;
        let scale = self.scale.fractional_scale();
        let px = 1. / scale;
        if let Some(rim) = ws.field().rim() {
            // The one around a thing is darker, but here nothing else says where a Flare with dark
            // things ends.
            let style = Style {
                width: px,
                round: ROUND.into(),
                color: colors.rim,
                alpha: progress,
            };
            let push = &mut |elem| push(still(MonitorInnerRenderElement::from(elem)));
            rim.render(renderer, grow(rect, px), style, scale, push);
        }
        let closing = self.far.closing.as_ref();
        if let Some((_, closing)) = closing.filter(|(flare, _)| *flare == ws.id()) {
            let shade = SHADE * closing.value();
            push(self.mark(first + 4, rect, colors.shade.into(), shade));
        }
        if ws.id() == self.workspaces[self.empty_flare_idx()].id() {
            let long = PLUS.0 * rect.size.h;
            let thick = (PLUS.1 * rect.size.h).max(px);
            let centre = rect.loc + rect.size.to_point().downscale(2.);
            for (n, size) in [(5, (long, thick)), (6, (thick, long))] {
                let size = Size::from(size);
                let bar = Rectangle::new(centre - size.to_point().downscale(2.), size);
                push(self.mark(first + n, bar, colors.soft.into(), progress));
            }
        }
    }

    /// While Flares cross on their ways, each one hides what is below it.
    pub(super) fn render_ground<R: NiriRenderer>(
        &self,
        ws: &Workspace<W>,
        rect: Rect,
        push: &mut dyn FnMut(MonitorRenderElement<R>),
    ) {
        if self.is_far() && self.far_progress() > 0. {
            let color = ws.render_background().color();
            push(self.mark(ws.id().get() as usize * 8 + 7, rect, color, 1.));
        }
    }

    fn mark<R: NiriRenderer>(
        &self,
        part: usize,
        rect: Rect,
        color: Color32F,
        alpha: f64,
    ) -> MonitorRenderElement<R> {
        let elem = solid(self.far.id.namespaced(part), rect, color * alpha as f32);
        still(MonitorInnerRenderElement::from(elem))
    }
}

/// It is where it is, whatever the Flares do.
fn still<R: NiriRenderer>(elem: MonitorInnerRenderElement<R>) -> MonitorRenderElement<R> {
    let elem = RescaleRenderElement::from_element(elem, Point::default(), 1.);
    RelocateRenderElement::from_element(elem, Point::default(), Relocate::Relative)
}

fn solid(id: Id, rect: Rect, color: Color32F) -> SolidColorRenderElement {
    // If only the shade changes, the counter is what makes the renderer draw it again.
    let commit = ((color.a() * 65535.) as usize).into();
    SolidColorRenderElement::new(id, rect, commit, color, Kind::Unspecified)
}

/// Where a place of a Flare is on the screen.
fn on_screen(rect: Rect, flare: Place) -> Rect {
    let loc = flare.rect.loc + rect.loc.upscale(flare.zoom);
    Rectangle::new(loc, rect.size.upscale(flare.zoom))
}

impl<W: LayoutElement> Layout<W> {
    pub fn flare_of(&mut self, id: &W::Id) -> Option<&mut Workspace<W>> {
        self.workspaces_mut().find(|ws| ws.has_window(id))
    }

    /// Gives each window its place, as the next refresh will do.
    pub fn arrange(&mut self) {
        self.keep_together();
        for ws in self.workspaces_mut() {
            ws.arrange();
        }
    }

    /// A thing and its dialogs stay together. niri moves one window to another Flare, and here
    /// the others come after it.
    pub fn keep_together(&mut self) {
        let mut left = vec![];
        for (_, _, ws) in self.workspaces() {
            let field = ws.field();
            for gone in field.known().filter(|id| !ws.has_window(id)) {
                let thing = field.thing(gone);
                let same = |id: &&W::Id| ws.has_window(id) && field.thing(id) == thing;
                left.extend(
                    field
                        .known()
                        .filter(same)
                        .map(|id| (gone.clone(), id.clone())),
                );
            }
        }
        for (gone, id) in left {
            let mut flares = self.workspaces();
            let there = flares.find(|(_, _, ws)| ws.has_window(&gone));
            let there = there.and_then(|(mon, idx, _)| Some((mon?.output().clone(), idx)));
            drop(flares);
            // If it is nowhere, it was closed.
            if let Some((output, idx)) = there {
                self.move_to_output(Some(&id), &output, Some(idx), ActivateWindow::No);
            }
        }

        self.set_world(self.distance() == 2);
        let is_carrying = self.hand().is_some();
        for mon in self.monitors_mut().filter(|mon| mon.is_far()) {
            mon.refresh_grid();
            mon.far.is_carrying = is_carrying;
        }
        self.arrive();
    }

    /// A window that has come to another Flare, or was let go by the hand, glides to its place
    /// from where it was seen last.
    fn arrive(&mut self) {
        let mut seen = vec![];
        for mon in self.monitors_mut() {
            seen.append(&mut mon.far.seen);
        }
        for mon in self.monitors_mut().filter(|mon| mon.is_far()) {
            let corner = mon.output.current_location().to_f64();
            let (along, back) = (
                mon.options.animations.workspace_switch.0,
                mon.options.animations.window_movement.0,
            );
            let zoom = mon.overview_zoom();
            let places: Vec<_> = mon.workspaces_render_geo().collect();
            for (ws, rect) in zip(&mut mon.workspaces, places) {
                let flare = ws.id();
                let ids: Vec<W::Id> = ws.windows().map(|win| win.id().clone()).collect();
                for window in ids {
                    let last = seen.iter().find(|seen| seen.window == window);
                    let last = last.filter(|seen| seen.flare != Some(flare));
                    if let Some(last) = last.filter(|_| ws.field().in_hand(&window).is_none()) {
                        ws.arrange();
                        let loc = (last.rect.loc - corner - rect.loc).downscale(zoom);
                        let from = Rectangle::new(loc, last.rect.size.downscale(zoom));
                        // With the spring of the row a window that is taken along stands still.
                        let config = if last.flare.is_some() { along } else { back };
                        ws.field_mut().glide_from(&window, from, config);
                    }

                    let field = ws.field();
                    let hand = field.in_hand(&window);
                    let (flare, mut rect) = match &hand {
                        Some((_, place)) => (None, place.rect),
                        None => {
                            let place = field.drawn(&window).map(|place| place.rect);
                            // A fullscreen window is the whole Flare.
                            let place = place.unwrap_or(Rectangle::from_size(mon.view_size));
                            (Some(flare), on_screen(place, Place { rect, zoom }))
                        }
                    };
                    let output = hand.map_or(&mon.output, |(output, _)| output);
                    rect.loc += output.current_location().to_f64();
                    mon.far.seen.push(Seen {
                        window,
                        flare,
                        rect,
                    });
                }
            }
        }
    }

    /// 0 is a Flare, 1 all Flares, 2 the world.
    pub fn distance(&self) -> u8 {
        let is_world = |mon: &Monitor<W>| mon.far.is_world;
        match self.overview_open {
            false => 0,
            true => 1 + u8::from(self.active_monitor_ref().is_some_and(is_world)),
        }
    }

    pub fn go_to_distance(&mut self, distance: u8) {
        if distance == 0 {
            self.close_overview();
        } else {
            self.open_overview();
        }
        self.set_world(distance == 2);
    }

    /// The distance is the same on all screens.
    fn set_world(&mut self, is_world: bool) {
        for mon in self.monitors_mut() {
            mon.set_world(is_world);
        }
    }

    /// Two fingers on the glass come together or go apart. `further` is a part of the whole way.
    /// Returns whether this was the step to the world or back.
    pub fn pinch(&mut self, further: f64, time: Duration) -> bool {
        self.overview_gesture_update(further * OVERVIEW_GESTURE_MOVEMENT, time);
        self.pull(false)
    }

    /// niri's own checks, for the tests of the whole engine.
    #[cfg(test)]
    pub fn check(&self) {
        self.verify_invariants();
    }

    /// Whether fingers hold the Flares between two places. They stand still as long as the fingers.
    pub fn is_in_fingers(&self) -> bool {
        let is_held = |mon: &Monitor<W>| {
            let switch = mon.workspace_switch.as_ref();
            matches!(switch, Some(WorkspaceSwitch::Gesture(_)))
        };
        let distance = &self.overview_progress;
        matches!(distance, Some(OverviewProgress::Gesture(_))) || self.monitors().any(is_held)
    }

    /// Where on its screen this point of a window is drawn, counted from the corner of its surface.
    pub fn point_of(&self, id: &W::Id, point: Point<f64, Logical>) -> Option<Point<f64, Logical>> {
        self.monitors().find_map(|mon| {
            let mut flares = mon.workspaces_with_render_geo();
            let (ws, geo) = flares.find(|(ws, _)| ws.has_window(id))?;
            let mut tiles = ws.tiles_with_render_positions();
            let (tile, loc, _) = tiles.find(|(tile, ..)| tile.window().id() == id)?;
            let place = ws.field().drawn(id);
            let (loc, zoom) = place.map_or((loc, 1.), |place| (place.rect.loc, place.zoom));
            Some(geo.loc + loc + (point + tile.buf_loc()).upscale(zoom))
        })
    }

    /// The fingers move the grid, but the step to the world and back only happens. One movement is
    /// one step, so then it is over. `is_let_go` says that the fingers have left the glass.
    pub fn pull(&mut self, is_let_go: bool) -> bool {
        let Some(OverviewProgress::Gesture(gesture)) = &self.overview_progress else {
            return false;
        };
        let is_field = self.active_monitor_ref().is_some_and(Monitor::is_far);
        if !is_field || gesture.start < 0.5 {
            return false;
        }
        let way = if is_let_go {
            gesture.tracker.projected_end_pos()
        } else {
            gesture.tracker.pos()
        };
        let way = way / OVERVIEW_GESTURE_MOVEMENT;
        let was_world = self.distance() == 2;
        let is_world = if was_world { way > -PULL } else { way > PULL };
        if is_world == was_world && !(is_world && is_let_go) {
            return false;
        }

        self.overview_open = true;
        self.overview_progress = Some(OverviewProgress::Animation(Animation::new(
            self.clock.clone(),
            gesture.value,
            1.,
            0.,
            self.options.animations.overview_open_close.0,
        )));
        self.set_monitors_overview_state();
        self.set_world(is_world);
        true
    }

    /// Puts a Flare out of sight. Its programs do not notice. Returns when it was, `None` if there
    /// is nothing to delete.
    pub fn delete_flare(&mut self, flare: WorkspaceId) -> Option<Duration> {
        let mut monitors = self.monitors_mut();
        monitors.find_map(|mon| mon.delete_flare(flare))
    }

    /// Whether it is still out of sight since then.
    pub fn is_deleted_since(&self, flare: WorkspaceId, when: Duration) -> bool {
        let mut deleted = self.monitors().flat_map(|mon| &mon.far.deleted);
        deleted.any(|gone| gone.flare == flare && gone.when == when)
    }

    /// The Flare that was deleted last.
    pub fn last_deleted(&self) -> Option<WorkspaceId> {
        let deleted = self.monitors().flat_map(|mon| &mon.far.deleted);
        Some(deleted.max_by_key(|gone| gone.when)?.flare)
    }

    /// Puts a deleted Flare back to its place. `is_wanted` also makes it the present one.
    pub fn undelete_flare(&mut self, flare: WorkspaceId, is_wanted: bool) {
        let mut monitors = self.monitors_mut();
        let Some(mon) = monitors.find(|mon| mon.is_deleted(flare)) else {
            return;
        };
        let is_it = |gone: &Deleted| gone.flare == flare;
        if let Some(gone) = mon.far.deleted.iter().position(is_it) {
            let gone = mon.far.deleted.remove(gone);
            mon.move_flare(flare, gone.idx);
        }
        let idx = mon.idx_of_ws(flare).filter(|_| is_wanted);
        let output = mon.output.clone();
        drop(monitors);
        if let Some(idx) = idx {
            self.focus_output(&output);
            self.switch_workspace(idx, true);
        }
    }

    /// The windows of a deleted Flare were asked to close. If one did not, somebody has to look at
    /// it, so the Flare comes back. The view does not change.
    pub fn end_deletion(&mut self, flare: WorkspaceId) {
        let mut flares = self.workspaces();
        let has_windows = flares.any(|(_, _, ws)| ws.id() == flare && ws.has_windows());
        drop(flares);
        self.undelete_flare(flare, false);
        if !has_windows {
            for mon in self.monitors_mut() {
                mon.unname_workspace(flare);
            }
        }
    }

    /// A Flare gets darker while the button that deletes it is held.
    pub fn set_flare_closing(&mut self, flare: Option<WorkspaceId>, after: Duration) {
        let ms = after.as_millis() as u64;
        for mon in self.monitors_mut() {
            let clock = mon.clock.clone();
            let shade = Animation::ease(clock, 0., 1., 0., ms, Curve::EaseOutQuad);
            mon.far.closing = flare.map(|flare| (flare, shade));
        }
    }

    /// Whether something of the field moves, or will soon by itself.
    pub fn is_field_moving(&self) -> bool {
        let switches = |mon: &Monitor<W>| match &mon.workspace_switch {
            Some(WorkspaceSwitch::Animation(_) | WorkspaceSwitch::Gesture(_)) => true,
            None => mon.is_far_moving(),
        };
        matches!(
            self.overview_progress,
            Some(OverviewProgress::Animation(_) | OverviewProgress::Gesture(_))
        ) || self.monitors().any(switches)
            || self
                .workspaces()
                .any(|(_, _, ws)| ws.field().is_field_moving())
    }

    /// A window is about to be moved by hand. `None` if the field is off there and niri shall do
    /// it, which takes the window out of its Flare and would lose its home.
    pub(in crate::layout) fn field_drag_begin(
        &mut self,
        id: &W::Id,
        output: &Output,
        pos: Point<f64, Logical>,
    ) -> Option<bool> {
        let is_near = self.overview_progress.is_none();
        for mon in self.monitors_mut() {
            let zoom = mon.overview_zoom();
            let places: Vec<_> = mon.workspaces_render_geo().collect();
            let mut flares = zip(&mut mon.workspaces, places);
            if let Some((ws, rect)) = flares.find(|(ws, _)| ws.has_window(id)) {
                let flare = Place { rect, zoom };
                let field = ws.is_field().then(|| ws.field_mut())?;
                field.drag_begin(id, is_near, output, pos, flare);
                // This always begins. If it did not, niri would take the press for a click and
                // call the thing in the end.
                return Some(true);
            }
        }
        None
    }

    /// Returns `false` if this is not our movement.
    pub(in crate::layout) fn field_drag_update(
        &mut self,
        id: &W::Id,
        delta: Point<f64, Logical>,
        output: &Output,
        pos: Point<f64, Logical>,
    ) -> bool {
        self.flare_of(id)
            .is_some_and(|ws| ws.field_mut().drag_update(id, delta, output, pos))
    }

    pub(in crate::layout) fn field_drag_end(&mut self, id: &W::Id) {
        let thing = self.hand().map(|(_, hand)| hand.thing.clone());
        let drop = self.drop_at().map(|(drop, _)| drop);
        // From where it is now it glides to its place.
        self.arrive();
        for ws in self.workspaces_mut() {
            ws.field_mut().drag_end(id);
        }
        let Some((thing, drop)) = thing.zip(drop) else {
            return;
        };
        let Some(ws) = self.flare_of(&thing) else {
            return;
        };
        match drop {
            Drop::Spot(spot) => {
                if let Some(id) = ws.field_mut().drop_on(&thing, spot) {
                    self.activate_window(&id);
                }
            }
            Drop::Flare(output, idx) => {
                // Its dialogs come after it.
                let front = ws.field().front(&thing);
                self.move_to_output(Some(&front), &output, Some(idx), ActivateWindow::Yes);
            }
        }
    }

    /// The thing in the hand glides back to its home. Returns `false` if the hand is empty.
    pub fn put_back(&mut self) -> bool {
        let Some(thing) = self.hand().map(|(_, hand)| hand.thing.clone()) else {
            return false;
        };
        self.arrive();
        for ws in self.workspaces_mut() {
            ws.field_mut().drag_end(&thing);
        }
        true
    }

    /// The thing that is moved by hand, and its Flare.
    fn hand(&self) -> Option<(&Workspace<W>, &Hand<W::Id>)> {
        let mut flares = self.workspaces();
        flares.find_map(|(_, _, ws)| Some((ws, ws.field().hand()?)))
    }

    /// Where the thing in the hand would go now, and where that is on the screen of the hand.
    fn drop_at(&self) -> Option<(Drop<W::Id>, Rect)> {
        let (home, hand) = self.hand()?;
        let mon = self.monitor_for_output(&hand.output)?;
        let (ws, rect) = mon.workspace_under(hand.pos)?;
        if ws.id() != home.id() {
            let idx = mon.idx_of_ws(ws.id())?;
            return Some((Drop::Flare(hand.output.clone(), idx), rect));
        }
        let zoom = mon.overview_zoom();
        let (spot, place) = ws.field().spot_at((hand.pos - rect.loc).downscale(zoom))?;
        Some((Drop::Spot(spot), on_screen(place, Place { rect, zoom })))
    }

    /// Draws the thing in the hand, and a line around the place where it would go.
    pub(in crate::layout) fn render_hand<R: NiriRenderer>(
        &self,
        mut ctx: RenderCtx<R>,
        output: &Output,
        push: &mut dyn FnMut(RescaleRenderElement<TileRenderElement<R>>),
    ) {
        let hand = self.hand().filter(|(_, hand)| hand.output == *output);
        let Some((ws, hand)) = hand else {
            return;
        };
        let scale = output.current_scale().fractional_scale();
        let Some(colors) = ws.field_settings() else {
            return;
        };
        let round = |width| ws.field().round_at(&hand.thing, width);
        let ring = |renderer: &mut R, n: usize, rect, style, push: &mut dyn FnMut(_)| {
            hand.rings[n].render(renderer, rect, style, scale, &mut |elem| {
                let elem = TileRenderElement::from(elem);
                push(RescaleRenderElement::from_element(elem, Point::default(), 1.))
            });
        };
        // Above the thing, which often covers this place. Not in gold: a gold line around the
        // middle says that Astrid works there.
        if let Some((drop, rect)) = self.drop_at() {
            let style = Style {
                width: MARK.0,
                round: match drop {
                    Drop::Spot(_) => round(rect.size.w),
                    Drop::Flare(..) => ROUND.into(),
                },
                color: colors.soft,
                alpha: 1.,
            };
            ring(ctx.renderer, 1, rect, style, push);
        }
        let screen = output_size(output);
        ws.field().render_in_hand(ctx.r(), screen, scale, push);
        // A fullscreen thing stays in its Flare, and only its frame is in the hand.
        let rect = hand.rect();
        let style = Style {
            width: 1. / scale,
            round: round(rect.size.w),
            color: colors.line,
            alpha: 1.,
        };
        ring(ctx.renderer, 0, rect, style, push);
    }
}
