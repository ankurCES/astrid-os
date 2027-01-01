//! What the field adds to the floating space: the home of each window, where it stands, its
//! springs, and what it was asked for. Also how all of this is drawn and hit.
//!
//! The rules are in `laptop/field/DESIGN.md`. Three words: a "thing" is a window without a parent
//! in this Flare, or a fullscreen one; everything else is a "dialog" and belongs to a thing. The
//! things in the "middle" are used, the others are "at rest".

use std::cell::Cell;
use std::time::Duration;

use niri_config::CornerRadius;
use niri_ipc::field::{Home, Side};
use smithay::backend::renderer::element::utils::{
    CropRenderElement, Relocate, RelocateRenderElement, RescaleRenderElement,
};
use smithay::backend::renderer::element::{Id, Kind};
use smithay::backend::renderer::gles::GlesRenderer;
use smithay::backend::renderer::Color32F;
use smithay::utils::{Logical, Point, Rectangle, Scale, Size};

use self::ring::{Ring, Style};
use super::{FloatingSpace, FloatingSpaceRenderElement};
use crate::animation::{Animation, Clock};
use crate::layout::closing_window::{ClosingWindow, ClosingWindowRenderElement};
use crate::layout::field::{next_home, pair_side, Near, Place, Slot};
use crate::layout::focus_ring::FocusRingRenderElement;
use crate::layout::tile::{Tile, TileRenderElement};
use crate::layout::{HitType, LayoutElement};
use crate::niri_render_elements;
use crate::render_helpers::primary_gpu_texture::PrimaryGpuTextureRenderElement;
use crate::render_helpers::renderer::NiriRenderer;
use crate::render_helpers::solid_color::SolidColorRenderElement;
use crate::render_helpers::xray::XrayPos;
use crate::render_helpers::RenderCtx;
use crate::utils::ensure_min_max_size;
use crate::utils::transaction::TransactionBlocker;

pub mod drag;
mod hand;
mod picture;
pub(in crate::layout) mod ring;
mod steps;

/// After a swap a click on the two things does nothing for so long, or a double click on a thing at
/// rest would press a button in it. By then they have gone 96% of their way.
const DEAF: Duration = Duration::from_millis(250);

/// How long a thing rests before it gets the size for reading.
const READ_AFTER: Duration = Duration::from_millis(400);

/// Lines of things that are seen smaller than this are left out.
const LINES_FROM: f64 = 0.25;

/// How much darker things at rest are, and one that is about to be closed.
const SHADE: f64 = 0.12;
const SHADE_CLOSING: f64 = 0.6;

/// How thick the line is around the thing with the keyboard, if another one is beside it.
const KEYS: f64 = 2.;
/// The line above a new thing at rest, and one that calls: thickness, distance.
const NEW: (f64, f64) = (2., 3.);

/// The field in one Flare. Windows are known by their ids, because the order of the tiles changes.
#[derive(Debug)]
pub struct State<I> {
    /// The things of the left and of the right column, from top to bottom.
    columns: [Vec<I>; 2],
    /// The one or two things in the middle. The first one was there first.
    middle: Vec<I>,
    /// Where the first one stands if there are two.
    side: Side,
    /// The thing with the keyboard, or with the dialog that has it.
    keys: Option<I>,
    /// All windows, the last used first.
    used: Vec<I>,
    /// The things in the order in which Tab walks through them, while Super is down.
    walk: Option<Vec<I>>,
    /// The thing that is really fullscreen. It is not in the floating space.
    full: Option<I>,
    /// Whether it has the size of the screen already.
    is_full_there: bool,
    /// Whether the keyboard goes back to it, because its dialog was closed.
    back_to_full: bool,
    /// Whether the middle has the whole width.
    is_wide: bool,
    drag: Option<drag::Drag<I>>,
    looks: Vec<Look<I>>,
    closing: Vec<Closing>,
    keys_ring: Ring,
    /// The line around this Flare from afar.
    rim: Ring,
    hand: hand::Frame<I>,
}

impl<I> Default for State<I> {
    fn default() -> Self {
        Self {
            columns: [vec![], vec![]],
            middle: vec![],
            side: Side::Left,
            keys: None,
            used: vec![],
            walk: None,
            full: None,
            is_full_there: false,
            back_to_full: false,
            is_wide: false,
            drag: None,
            looks: vec![],
            closing: vec![],
            keys_ring: Ring::default(),
            rim: Ring::default(),
            hand: hand::Frame::default(),
        }
    }
}

/// One window, a dialog as well.
#[derive(Debug)]
struct Look<I> {
    id: I,
    /// The window it is a dialog of.
    parent: Option<I>,
    /// From the middle of that window to its own middle, both at full size.
    offset: Option<Point<f64, Logical>>,
    /// Where it stands when nothing moves. `None` until it was placed.
    goal: Option<Goal>,
    /// The size for which `goal` was made.
    size: Size<f64, Logical>,
    glide: Option<Glide>,
    /// When it came into the middle or left it, and when it stood still last.
    swapped: Option<Duration>,
    still: Duration,
    /// The last size it was asked for. `None` if we do not know.
    asked: Option<Size<i32, Logical>>,
    wide: bool,
    read: bool,
    /// Somebody else sees it, over a call for example.
    shared: bool,
    /// It opened at rest and was not used yet.
    new: bool,
    /// It gets darker while the button that closes it is held.
    closing: Option<Animation>,
    shade: Ring,
    line: Ring,
    outline: Ring,
    mark: Id,
    picture: picture::Picture,
}

/// A window that closes. It stands in the corner and is drawn at its place.
#[derive(Debug)]
struct Closing {
    window: ClosingWindow,
    place: Place,
    cut: Option<Size<f64, Logical>>,
}

#[derive(Debug, Clone, Copy, PartialEq)]
struct Goal {
    place: Place,
    /// Where its home is drawn, if it is a thing in the middle.
    home: Option<Rectangle<f64, Logical>>,
    /// How far it is moved out of the screen, because the middle is wide.
    aside: f64,
    rest: bool,
}

/// Centre, drawn width, and how much it is at rest.
#[derive(Debug)]
struct Glide([Animation; 4]);

impl Goal {
    fn values(&self) -> [f64; 4] {
        let Rectangle { loc, size } = self.place.rect;
        let x = loc.x + self.aside + size.w / 2.;
        let y = loc.y + size.h / 2.;
        [x, y, size.w, f64::from(u8::from(self.rest))]
    }
}

impl<I> Look<I> {
    fn new(id: I, asked: Option<Size<i32, Logical>>) -> Self {
        Self {
            id,
            parent: None,
            offset: None,
            goal: None,
            size: Size::default(),
            glide: None,
            swapped: None,
            still: Duration::ZERO,
            asked,
            wide: false,
            read: false,
            shared: false,
            new: false,
            closing: None,
            shade: Ring::default(),
            line: Ring::default(),
            outline: Ring::default(),
            mark: Id::new(),
            picture: Default::default(),
        }
    }

    /// Gives it a place. It glides there with the speed it has, unless it only has another size by
    /// its own will, or `at_once` is set.
    fn go(&mut self, goal: Goal, tile: &Tile<impl LayoutElement>, at_once: bool, clock: &Clock) {
        let size = tile.tile_size();
        let other_size = std::mem::replace(&mut self.size, size) != size;
        let Some(old) = self.goal.replace(goal) else {
            self.still = clock.now();
            self.new = goal.rest;
            return;
        };
        if old.rest != goal.rest {
            self.swapped = Some(clock.now());
        }
        if old.values() == goal.values() {
            return;
        }

        let by_itself = other_size && tile.resize_animation().is_none() && old.rest == goal.rest;
        if at_once || (by_itself && self.glide.is_none()) {
            self.glide = None;
            return;
        }

        let now = clock.now();
        let (from, speed) = match &self.glide {
            Some(Glide(springs)) => {
                // The clock may run slower than time. Animation::new() takes a speed in real time.
                const MOMENT: Duration = Duration::from_micros(100);
                let rate = clock.rate().max(0.001);
                let speed = springs.each_ref().map(|spring| {
                    let way = spring.value_at(now + MOMENT) - spring.value_at(now);
                    way / MOMENT.as_secs_f64() * rate
                });
                (springs.each_ref().map(Animation::value), speed)
            }
            None => (old.values(), [0.; 4]),
        };
        let to = goal.values();
        let config = tile.options().animations.window_movement.0;
        self.glide =
            Some(Glide([0, 1, 2, 3].map(|i| {
                Animation::new(clock.clone(), from[i], to[i], speed[i], config)
            })));
    }

    /// Where it is drawn at this moment. `size` is the size of the tile at this moment.
    fn drawn(&self, goal: &Goal, size: Size<f64, Logical>) -> Place {
        if self.glide.is_none() && size == self.size {
            let mut place = goal.place;
            place.rect.loc.x += goal.aside;
            return place;
        }

        let [x, y, w, _] = match &self.glide {
            Some(Glide(springs)) => springs.each_ref().map(Animation::value),
            None => goal.values(),
        };
        // A spring can go a little too far.
        let zoom = f64::max(w, 1.) / size.w;
        let size = size.upscale(zoom);
        let loc = Point::from((x - size.w / 2., y - size.h / 2.));
        Place {
            rect: Rectangle::new(loc, size),
            zoom,
        }
    }

    /// Whether nothing of it is to be seen: it is moved aside.
    fn is_out(&self, goal: &Goal) -> bool {
        goal.aside != 0. && self.glide.is_none()
    }
}

impl<I: PartialEq + Clone> State<I> {
    fn look(&self, id: &I) -> Option<&Look<I>> {
        self.looks.iter().find(|look| look.id == *id)
    }

    fn look_mut(&mut self, id: &I) -> Option<&mut Look<I>> {
        self.looks.iter_mut().find(|look| look.id == *id)
    }

    fn home(&self, id: &I) -> Option<Home> {
        [Side::Left, Side::Right].into_iter().find_map(|side| {
            let index = self.columns[side as usize].iter().position(|x| x == id)?;
            Some(Home { side, index })
        })
    }

    fn at(&self, home: Home) -> Option<&I> {
        self.columns[home.side as usize].get(home.index)
    }

    fn lens(&self) -> [usize; 2] {
        [self.columns[0].len(), self.columns[1].len()]
    }

    /// Where a thing in the middle stands if there are two.
    fn side_of(&self, id: &I) -> Side {
        if self.middle.first() == Some(id) {
            self.side
        } else {
            self.side.other()
        }
    }

    /// The thing a window belongs to: itself, or for a dialog the window it was opened from.
    fn thing(&self, id: &I) -> I {
        let mut id = id;
        // Programs make the parents, so this ends even if they form a ring.
        for _ in 0..self.looks.len() {
            match self.look(id).and_then(|look| look.parent.as_ref()) {
                Some(parent) => id = parent,
                None => break,
            }
        }
        id.clone()
    }

    /// Whether a window is hidden, because another one is fullscreen.
    fn is_covered(&self, id: &I) -> bool {
        self.full
            .as_ref()
            .is_some_and(|full| self.thing(id) != *full)
    }

    /// Whether it is also not drawn any more.
    fn is_unseen(&self, id: &I) -> bool {
        self.is_full_there && self.is_covered(id)
    }

    /// How far a dialog is from its window. The second one opens beside the first.
    fn dialog_offset(&mut self, id: &I, near: &Near) -> Point<f64, Logical> {
        let look = self.look(id);
        if let Some(offset) = look.and_then(|look| look.offset) {
            return offset;
        }
        let parent = look.and_then(|look| look.parent.as_ref());
        let others = self.looks.iter().filter(|x| x.parent.as_ref() == parent);
        let is_free = |offset: &Point<_, _>| others.clone().all(|x| x.offset != Some(*offset));
        let mut offsets = (0..self.looks.len()).map(|open| near.dialog_offset(open));
        let offset = offsets.find(is_free).unwrap_or_default();
        if let Some(look) = self.look_mut(id) {
            look.offset = Some(offset);
        }
        offset
    }

    /// Puts a second thing beside `first`. Each stands on the side of its home if it can.
    fn pair(&mut self, first: I, second: I) {
        let stands =
            (self.middle.len() == 2 && self.middle.contains(&first)).then(|| self.side_of(&first));
        if let (Some(a), Some(b)) = (self.home(&first), self.home(&second)) {
            self.side = pair_side(a, stands, b);
        }
        self.middle = vec![first, second];
    }
}

/// A window with a home, as others see it. The place is the final one.
pub struct Thing<'a, I> {
    pub id: &'a I,
    pub home: Home,
    pub place: Place,
    pub read: bool,
}

impl<W: LayoutElement> FloatingSpace<W> {
    /// Gives each window its place. Only what differs from before does something, so this runs
    /// before each refresh.
    ///
    /// `active` is the window with the keyboard, `full` the fullscreen window if it is the thing
    /// that is used now.
    pub fn arrange(&mut self, active: Option<&W::Id>, full: Option<&W>) {
        let options = self.options.clone();
        let Some(settings) = &options.layout.field else {
            self.field = None;
            return;
        };
        let near = Near::new(self.view_size, self.scale, settings);
        let now = self.clock.now();
        let is_new = self.field.is_none();
        let parents = self.parents(full);
        let mut field = self.field.take().unwrap_or_default();

        // Everything below counts through the tiles from top to bottom, then the fullscreen
        // window.
        let count = self.tiles.len();
        let windows = self.tiles.iter().map(Tile::window).chain(full);
        let ids: Vec<W::Id> = windows.map(|win| win.id().clone()).collect();
        let thing_of = |mut i: usize| {
            while let Some(parent) = parents[i] {
                i = parent;
            }
            i
        };
        let things: Vec<usize> = (0..ids.len()).filter(|i| parents[*i].is_none()).collect();

        // 1. Forget what is gone. New things get a home, the oldest one first.
        let is_thing = |id: &W::Id| things.iter().any(|i| ids[*i] == *id);
        let rests_fullscreen = |id: &W::Id| {
            let is_full = |win: &W| win.id() == id && win.is_pending_windowed_fullscreen();
            self.tiles.iter().map(Tile::window).any(is_full)
        };
        for list in field.columns.iter_mut().chain([&mut field.middle]) {
            list.retain(is_thing);
        }
        for list in [&mut field.used].into_iter().chain(&mut field.walk) {
            list.retain(|id| ids.contains(id));
        }
        field.looks.retain(|look| ids.contains(&look.id));
        field.keys = field.keys.take().filter(is_thing);
        field.full = full.map(|win| win.id().clone());
        // Until its picture has the size of the screen the others stay, or it would stand on black.
        field.is_full_there = full.is_some_and(|win| {
            let (size, screen) = (win.size().to_f64(), near.size);
            win.sizing_mode().is_fullscreen() || (size.w >= screen.w && size.h >= screen.h)
        });
        field.back_to_full = false;
        for i in things.iter().rev() {
            if field.home(&ids[*i]).is_none() {
                let [left, right] = field.lens();
                let home = next_home(left, right);
                field.columns[home.side as usize].push(ids[*i].clone());
            }
        }
        for (i, id) in ids.iter().enumerate().rev() {
            if field.look(id).is_none() {
                // A window that was just opened was already asked for the size of the middle, unless
                // a rule makes it float.
                let is_open = !is_new && parents[i].is_none();
                let opened = |tile: &&Tile<W>| {
                    let floats = tile.window().rules().open_floating == Some(true);
                    is_open && !floats && tile.floating_window_size.is_none()
                };
                let tile = self.tiles.get(i).filter(opened);
                let asked =
                    tile.map(|tile| size_for(tile, near.slot(first_slot(tile, &near)).size));
                field.looks.push(Look::new(id.clone(), asked));

                // Not used yet, so it comes last. A dialog stands for its window from now on.
                let used = &field.used;
                let same = |id| ids.iter().position(|x| x == id).map(thing_of) == Some(thing_of(i));
                let at = used.iter().position(same).unwrap_or(used.len());
                field.used.insert(at, id.clone());
            }
            if let Some(look) = field.look_mut(id) {
                look.parent = parents[i].map(|parent| ids[parent].clone());
            }
        }

        // 2. The thing with the keyboard is in the middle.
        let active = active.and_then(|active| ids.iter().position(|id| id == active));
        if let Some(active) = active {
            let thing = thing_of(active);
            let keys = ids[thing].clone();
            if thing == count || rests_fullscreen(&keys) {
                field.middle = vec![keys.clone()];
            } else if !field.middle.contains(&keys) {
                // A third one replaces the partner, the one without the keys.
                let stays = field.keys.take().filter(|id| field.middle.contains(id));
                match stays.filter(|_| field.middle.len() == 2) {
                    Some(stays) => field.pair(stays, keys.clone()),
                    None => field.middle = vec![keys.clone()],
                }
            }

            if field
                .walk
                .as_ref()
                .is_some_and(|walk| !walk.contains(&keys))
            {
                field.walk = None;
            }
            if field.walk.is_none() {
                field.used.retain(|id| *id != ids[active]);
                field.used.insert(0, ids[active].clone());
            }
            // A partner that goes fullscreen by itself would cover the one with the keys.
            let stays = |id: &W::Id| *id == keys || !rests_fullscreen(id);
            field.middle.retain(stays);
            field.keys = Some(keys);
        }

        // 3. Sizes. A window is asked only if it is another size than the last time.
        let lens = field.lens();
        let pair = field.middle.len() == 2;
        let mut slots = vec![None; ids.len()];
        for i in &things {
            let (i, id) = (*i, &ids[*i]);
            let Some(tile) = self.tiles.get_mut(i) else {
                slots[i] = Some(Slot::Fullscreen);
                continue;
            };
            let in_middle = field.middle.contains(id);
            let side = field.side_of(id);
            let Some(look) = field.look_mut(id) else {
                continue;
            };

            let win = tile.window();
            let is_full = win.is_pending_windowed_fullscreen();
            let slot = in_middle.then_some(if is_full {
                Slot::Fullscreen
            } else if pair {
                Slot::Pair(side)
            } else if look.wide {
                Slot::Wide
            } else {
                first_slot(tile, &near)
            });
            slots[i] = slot;

            let rested = look.goal.is_some_and(|goal| goal.rest)
                && look.glide.is_none()
                && now >= look.still + READ_AFTER;
            // One that others see must not jump, neither in a pair nor at rest.
            let size = match slot {
                // niri does not look at the limits of a fullscreen window either.
                _ if is_full => Some(near.size.to_i32_round()),
                None | Some(Slot::Pair(_)) if look.shared => None,
                Some(slot) => Some(size_for(tile, near.slot(slot).size)),
                None => (look.read && rested).then(|| size_for(tile, near.read_size(settings))),
            };
            if let Some(size) = size {
                if look.asked != Some(size) {
                    look.asked = Some(size);
                    tile.window_mut().request_size_once(size, true);
                }
            }
        }

        // 4. Places: first as if each thing stood in the middle with its dialogs around it.
        let size_of = |i: usize| self.tiles.get(i).map_or(near.size, Tile::tile_size);
        let mut stands: Vec<Place> = vec![near.stand(Slot::Fullscreen, near.size); ids.len()];
        let mut boxes = vec![Rectangle::default(); ids.len()];
        for (i, id) in ids.iter().enumerate().rev() {
            let size = size_of(i);
            stands[i] = match parents[i] {
                None => near.stand(slots[i].unwrap_or(Slot::Single), size),
                Some(parent) => {
                    let offset = field.dialog_offset(id, &near);
                    Place {
                        rect: near.dialog(stands[parent].rect, size, offset),
                        zoom: 1.,
                    }
                }
            };
            let thing = thing_of(i);
            boxes[thing] = if thing == i {
                stands[i].rect
            } else {
                boxes[thing].merge(stands[i].rect)
            };
        }

        let is_wide = slots.contains(&Some(Slot::Wide));
        field.is_wide = is_wide;
        for (i, id) in ids.iter().enumerate() {
            let thing = thing_of(i);
            let Some(home) = field.home(&ids[thing]) else {
                continue;
            };
            let len = lens[home.side as usize];
            let aside = if is_wide { near.aside(home.side) } else { 0. };
            let goal = if slots[thing].is_some() {
                let outline = thing == i && things.len() > 1 && !is_wide;
                Goal {
                    place: stands[i],
                    home: outline.then(|| near.rest(home, len, pair, near.middle).rect),
                    aside: 0.,
                    rest: false,
                }
            } else {
                let whole = near.rest(home, len, pair, boxes[thing].size);
                Goal {
                    place: Place {
                        rect: whole.part(boxes[thing], stands[i].rect),
                        zoom: whole.zoom,
                    },
                    home: None,
                    aside,
                    rest: true,
                }
            };

            // One that is only just coming up does not fly across the screen to the home it is given.
            let at_once = field.drag.as_ref().is_some_and(|drag| drag.window == *id)
                || self.tiles.get(i).is_some_and(Tile::is_opening);
            let is_active = active == Some(i);
            let Some(look) = field.look_mut(id) else {
                continue;
            };
            match self.tiles.get_mut(i) {
                Some(tile) => {
                    // niri lets windows glide in its own way when they change their space.
                    tile.stop_move_animations();
                    look.go(goal, tile, at_once, &self.clock);
                    // The final place, so the shell gets one event for a glide.
                    self.data[i].set_logical_pos(goal.place.rect.loc);
                }
                None => {
                    // It is drawn by the scrolling space. From here it starts when it comes back.
                    look.goal = Some(goal);
                    look.size = near.size;
                    look.glide = None;
                    look.asked = None;
                }
            }
            look.new &= !is_active;
        }

        self.field = Some(field);
    }

    pub fn advance_field(&mut self) {
        let Some(field) = &mut self.field else {
            return;
        };
        for look in &mut field.looks {
            let is_done = |Glide(springs): &Glide| springs.iter().all(Animation::is_done);
            if look.glide.as_ref().is_some_and(is_done) {
                look.glide = None;
                look.still = self.clock.now();
            }
        }
        field.closing.retain_mut(|Closing { window, .. }| {
            window.advance_animations();
            window.are_animations_ongoing()
        });
    }

    /// Whether something of the field moves, closing windows as well.
    pub fn is_field_moving(&self) -> bool {
        self.field.as_ref().is_some_and(|field| {
            let is_moving = |look: &Look<_>| {
                let closing = look.closing.as_ref();
                look.glide.is_some() || closing.is_some_and(|anim| !anim.is_done())
            };
            !field.closing.is_empty() || field.hand.is_fading() || field.looks.iter().any(is_moving)
        })
    }

    /// How long until a thing at rest gets the size for reading. Nothing else happens then, so
    /// somebody has to wake us.
    pub fn field_wake(&self) -> Option<Duration> {
        let settings = self.options.layout.field.as_ref()?;
        let field = self.field.as_ref()?;
        let size = self.near()?.read_size(settings);
        let due = |tile: &Tile<W>| {
            let look = field.look(tile.window().id())?;
            let rests = look.goal.is_some_and(|goal| goal.rest) && look.glide.is_none();
            let waits = look.read
                && !look.shared
                && look.parent.is_none()
                && !tile.window().is_pending_windowed_fullscreen()
                && look.asked != Some(size_for(tile, size));
            (rests && waits).then(|| (look.still + READ_AFTER).saturating_sub(self.clock.now()))
        };
        self.tiles.iter().filter_map(due).min()
    }

    /// The thing in the middle, if it was fullscreen, rested, and has arrived there again.
    pub fn arrived_fullscreen(&self) -> Option<W::Id> {
        let field = self.field.as_ref()?;
        let [id] = &field.middle[..] else {
            return None;
        };
        let look = field.look(id).filter(|look| look.glide.is_none())?;
        let is_there = look.goal.is_some_and(|goal| !goal.rest);
        let win = self
            .tiles
            .iter()
            .map(Tile::window)
            .find(|win| win.id() == id)?;
        (is_there && win.is_pending_windowed_fullscreen()).then(|| id.clone())
    }

    /// For each window from top to bottom, and then for the fullscreen one, the window it is a
    /// dialog of. A parent always comes after its dialogs.
    fn parents(&self, full: Option<&W>) -> Vec<Option<usize>> {
        let windows = || self.tiles.iter().map(Tile::window).chain(full);
        let parent = |(i, win): (usize, &W)| {
            if i == self.tiles.len() || win.is_pending_windowed_fullscreen() {
                return None;
            }
            let below = || windows().enumerate().skip(i + 1);
            // Some programs take the parent away just before they close a dialog. It stays a
            // dialog of that window, or it would be a thing of its own for a moment.
            let before = || {
                let look = self.field.as_ref()?.look(win.id())?;
                below().find(|(_, win)| Some(win.id()) == look.parent.as_ref())
            };
            let parent = below().find(|(_, parent)| win.is_child_of(parent));
            parent.or_else(before).map(|(i, _)| i)
        };
        windows().enumerate().map(parent).collect()
    }

    /// Whether the active window is a dialog of `win`, or a dialog of its dialogs.
    pub fn is_active_child_of(&self, win: &W) -> bool {
        let parents = self.parents(Some(win));
        let active = self.active_window_id.as_ref();
        let mut at = active.and_then(|id| self.idx_of(id));
        while let Some(parent) = at.and_then(|i| parents[i]) {
            at = Some(parent);
        }
        at == Some(self.tiles.len())
    }

    /// The fullscreen window is gone. The active one here can be its former partner, which was not
    /// always used just before.
    pub fn activate_after_full(&mut self) {
        let full = self.field.as_ref().and_then(|field| field.full.clone());
        if let Some(full) = full.filter(|_| !self.tiles.is_empty()) {
            self.active_window_id = Some(self.next_active(&full));
        }
    }

    /// We do not know any more what this window was asked for, so it is asked again.
    pub fn forget_size(&mut self, id: &W::Id) {
        if let Some(look) = self.field.as_mut().and_then(|field| field.look_mut(id)) {
            look.asked = None;
        }
    }

    /// The window that gets the keyboard when the active one is gone.
    ///
    /// This cannot wait for [`Self::arrange`]: niri sets the keyboard before it refreshes the
    /// layout, and a key would go to the wrong program.
    pub fn next_active(&mut self, gone: &W::Id) -> W::Id {
        let topmost = self.tiles[0].window().id().clone();
        let Some(field) = &mut self.field else {
            return topmost;
        };
        // A dialog gives the keyboard back to its window. What opened and closed at once was never
        // seen, so nothing changes.
        let look = field.look(gone);
        let is_dialog_of_full = look.is_none_or(|look| look.parent == field.full);
        let parent = look.and_then(|look| look.parent.clone());
        field.back_to_full = field.full.is_some() && is_dialog_of_full;

        // The partner itself, or its dialog.
        let was_there = field.middle.contains(gone);
        let is_there = |id: &&W::Id| was_there && field.middle.contains(&field.thing(id));
        let partner = field.used.iter().filter(is_there);
        let next = parent.iter().chain(partner).chain(&field.used);
        let is_here = |id: &&W::Id| {
            // A dialog of the closing window will go with it.
            field.thing(id) != *gone && self.tiles.iter().any(|tile| tile.window().id() == *id)
        };
        next.filter(|id| *id != gone)
            .find(is_here)
            .cloned()
            .unwrap_or(topmost)
    }

    /// Whether the closed window was a dialog of the fullscreen one, which gets the keyboard back.
    pub fn is_back_to_full(&self) -> bool {
        self.field.as_ref().is_some_and(|field| field.back_to_full)
    }

    /// The thing a window belongs to.
    pub fn thing(&self, id: &W::Id) -> W::Id {
        match &self.field {
            Some(field) => field.thing(id),
            None => id.clone(),
        }
    }

    /// All windows that were here the last time, the fullscreen one as well.
    pub fn known(&self) -> impl Iterator<Item = &W::Id> {
        let looks = self.field.iter().flat_map(|field| &field.looks);
        looks.map(|look| &look.id)
    }

    /// The columns from top to bottom, the left one first.
    pub fn things(&self) -> impl Iterator<Item = Thing<'_, W::Id>> {
        self.field.iter().flat_map(|field| {
            [Side::Left, Side::Right].into_iter().flat_map(move |side| {
                let column = field.columns[side as usize].iter().enumerate();
                column.filter_map(move |(index, id)| {
                    let look = field.look(id)?;
                    let mut place = look.goal?.place;
                    place.rect.loc.x += look.goal?.aside;
                    Some(Thing {
                        id,
                        home: Home { side, index },
                        place,
                        read: look.read,
                    })
                })
            })
        })
    }

    /// The things in the middle, from left to right.
    pub fn middle(&self) -> Vec<W::Id> {
        let Some(field) = &self.field else {
            return vec![];
        };
        let mut middle = field.middle.clone();
        middle.sort_by_key(|id| field.side_of(id) as u8);
        middle
    }

    /// Whether the thing of this window is not in the middle.
    pub fn is_at_rest(&self, id: &W::Id) -> bool {
        let field = self.field.as_ref();
        field.is_some_and(|field| !field.middle.contains(&field.thing(id)))
    }

    pub fn is_wide(&self) -> bool {
        self.field.as_ref().is_some_and(|field| field.is_wide)
    }

    /// What is at this point. Only what stands in the middle gets input.
    pub fn field_window_under(&self, pos: Point<f64, Logical>) -> Option<(&W, HitType)> {
        let field = self.field.as_ref()?;
        let hit = self.tiles.iter().find_map(|tile| {
            let look = field.look(tile.window().id())?;
            let goal = look.goal.filter(|goal| !look.is_out(goal))?;
            if field.is_covered(&look.id) {
                return None;
            }

            let Place { rect, zoom } = look.drawn(&goal, tile.animated_tile_size());
            let now = self.clock.now();
            let is_deaf = look.swapped.is_some_and(|swapped| now < swapped + DEAF);
            if goal.rest {
                let is_tab_indicator = false;
                let hit = HitType::Activate { is_tab_indicator };
                if !rect.contains(pos) {
                    return None;
                }
                // It covers what it flies over.
                if is_deaf {
                    return Some(None);
                }
                // The same window as its number calls: its dialog, if that was used last.
                let front = field.front(&field.thing(&look.id));
                let mut windows = self.tiles.iter().map(Tile::window);
                return Some(Some((windows.find(|win| *win.id() == front)?, hit)));
            }

            // The engine subtracts the place of the window from the pointer, so this place makes
            // the program see its own point even while it is drawn smaller.
            let point = (pos - rect.loc).downscale(zoom);
            let (win, hit) = HitType::hit_tile(tile, pos - point, pos)?;
            Some(Some((win, if is_deaf { hit.to_activate() } else { hit })))
        });
        hit.flatten()
    }

    /// Starts niri's close animation where the window is drawn.
    pub fn start_field_close(
        &mut self,
        renderer: &mut GlesRenderer,
        id: &W::Id,
        blocker: TransactionBlocker,
    ) {
        let Some(field) = &self.field else {
            return;
        };
        let Some(tile) = self.tiles.iter_mut().find(|tile| tile.window().id() == id) else {
            return;
        };
        let snapshot = tile.take_unmap_snapshot();
        let look = field.look(id).filter(|_| !field.is_unseen(id));
        let Some((look, goal)) = look.and_then(|look| Some((look, look.goal?))) else {
            return;
        };
        let (Some(snapshot), false) = (snapshot, look.is_out(&goal)) else {
            return;
        };

        // niri makes it as if the window stood in the corner, and we move and shrink it.
        let size = tile.animated_tile_size();
        let place = look.drawn(&goal, size);
        let cut = goal.rest.then_some(size);
        let old = self.closing_windows.len();
        self.start_close_animation_for_tile(renderer, snapshot, size, Point::default(), blocker);
        let closing = self.closing_windows.drain(old..);
        if let Some(field) = &mut self.field {
            let closing = closing.map(|window| Closing { window, place, cut });
            field.closing.extend(closing);
        }
    }

    /// Draws everything, from the top to the bottom. Returns `false` if the field is off.
    pub fn render_field<R: NiriRenderer>(
        &self,
        ctx: &mut RenderCtx<R>,
        xray_pos: XrayPos,
        view_rect: Rectangle<f64, Logical>,
        has_keys: bool,
        push: &mut dyn FnMut(FloatingSpaceRenderElement<R>),
    ) -> bool {
        let (Some(field), Some(colors)) = (&self.field, &self.options.layout.field) else {
            return false;
        };
        let scale = self.scale;
        let px = 1. / scale;
        let style = |width, round, color| Style {
            width,
            round,
            color,
            alpha: 1.,
        };
        let ring = |ctx: &mut RenderCtx<R>, ring: &Ring, rect, style, push: Push<R>| {
            ring.render(ctx.renderer, rect, style, scale, &mut |elem| {
                push(FieldRenderElement::from(elem).into())
            });
        };

        // Nothing can hide where she works.
        if let Some((rect, style)) = self.hand_frame() {
            ring(ctx, &field.hand.ring, rect, style, push);
        }
        for Closing { window, place, cut } in field.closing.iter().rev() {
            let elem = window.render(ctx.as_gles(), view_rect, Scale::from(scale));
            if let Some(elem) = elem.and_then(|elem| small(elem.into(), *place, *cut, scale)) {
                push(elem.into());
            }
        }

        let may_make = Cell::new(true);
        for tile in &self.tiles {
            let id = tile.window().id();
            let look = field.look(id).filter(|_| !field.is_unseen(id));
            let Some((look, goal)) = look.and_then(|look| Some((look, look.goal?))) else {
                continue;
            };
            let is_secret = (ctx.target).should_hide(tile.window().rules().block_out_from);
            if look.is_out(&goal) || is_secret {
                continue;
            }
            // The hand draws it. Its place stays marked.
            if self.in_hand(id).is_some() {
                let style = style(px, round(tile, goal.place.zoom), colors.line);
                ring(ctx, &look.line, goal.place.rect, style, push);
                continue;
            }
            let size = tile.animated_tile_size();
            let place = look.drawn(&goal, size);
            let Place { rect, zoom } = place;

            let round = round(tile, zoom);

            // Alone in the middle it is clear where the keys go.
            let is_pair = field.middle.len() > 1 && field.full.is_none();
            if has_keys && is_pair && field.keys.as_ref() == Some(id) {
                let style = style(KEYS, round.expanded_by(KEYS as f32), colors.soft);
                ring(ctx, &field.keys_ring, grow(rect, KEYS), style, push);
            }
            if look.new || tile.window().is_urgent() {
                let (width, away) = NEW;
                let round = f64::from(round.top_left);
                let loc = rect.loc + Point::from((round, -away - width));
                let line = Rectangle::new(loc, Size::from((rect.size.w - 2. * round, width)));
                push(solid(&look.mark, line, colors.gold.into()).into());
            }
            // From afar the lines are as thin as from near.
            let px = px / xray_pos.zoom;
            if zoom * xray_pos.zoom >= LINES_FROM {
                // Nothing covers what is in the middle, not even its outermost pixels.
                let by = if goal.rest { 0. } else { px };
                let style = style(px, round.expanded_by(by as f32), colors.line);
                ring(ctx, &look.line, grow(rect, by), style, push);
            }

            let rest = match &look.glide {
                Some(Glide([.., rest])) => rest.value().clamp(0., 1.),
                None => f64::from(u8::from(goal.rest)),
            };
            let closing = look.closing.as_ref().map_or(0., Animation::value);
            let shade = SHADE * rest + (SHADE_CLOSING - SHADE * rest) * closing;
            if shade > 0. {
                let style = style(0., round, colors.shade * shade as f32);
                ring(ctx, &look.shade, rect, style, push);
            }

            let pos = xray_pos.offset(rect.loc);
            let picture = &look.picture;
            let elem = picture.render(ctx.as_gles(), tile, pos, place, self.view_size, &may_make);
            if let Some(elem) = elem {
                push(FieldRenderElement::from(elem).into());
                if !tile.is_fading() {
                    let push = &mut |elem: TileRenderElement<R>| push(elem.into());
                    tile.render_behind_glass(ctx.r(), rect.loc, zoom, pos, push);
                }
                continue;
            }

            if zoom == 1. && !goal.rest {
                let loc = rect.loc.to_physical_precise_round(scale).to_logical(scale);
                let xray_pos = xray_pos.offset(loc);
                tile.render(ctx.r(), loc, xray_pos, false, &mut |elem| push(elem.into()));
                continue;
            }
            // In the middle its menus may be larger than itself.
            let cut = (goal.rest || look.glide.is_some()).then_some(size);
            // Small things are glass over as small a piece of what is behind them.
            let behind = XrayPos::new(pos.pos_in_backdrop.upscale(pos.zoom), pos.zoom * zoom);
            tile.render(ctx.r(), Point::default(), behind, false, &mut |elem| {
                if let Some(elem) = small(elem.into(), place, cut, scale) {
                    push(elem.into());
                }
            });
        }

        // The empty homes.
        for look in field.looks.iter().filter(|_| !field.is_full_there) {
            let Some(home) = look.goal.and_then(|goal| goal.home) else {
                continue;
            };
            let px = px / xray_pos.zoom;
            let style = style(px, self.round_at(&look.id, home.size.w), colors.line);
            ring(ctx, &look.outline, home, style, push);
        }
        true
    }

    /// Whether it is not hidden behind a fullscreen window.
    #[cfg(test)]
    pub fn is_seen(&self, id: &W::Id) -> bool {
        let field = self.field.as_ref();
        field.is_some_and(|field| !field.is_unseen(id))
    }

    /// The radius of the corners of a window that is drawn so wide.
    pub(in crate::layout) fn round_at(&self, id: &W::Id, width: f64) -> CornerRadius {
        let tile = self.tiles.iter().find(|tile| tile.window().id() == id);
        tile.map_or_else(Default::default, |tile| {
            round(tile, width / tile.tile_size().w)
        })
    }

    /// The line around this Flare from afar.
    pub(in crate::layout) fn rim(&self) -> Option<&Ring> {
        self.field.as_ref().map(|field| &field.rim)
    }

    /// Where a window is drawn at this moment.
    pub fn drawn(&self, id: &W::Id) -> Option<Place> {
        let look = self.field.as_ref()?.look(id)?;
        let tile = self.tiles.iter().find(|tile| tile.window().id() == id)?;
        Some(look.drawn(&look.goal?, tile.animated_tile_size()))
    }

    fn near(&self) -> Option<Near> {
        let settings = self.options.layout.field.as_ref()?;
        Some(Near::new(self.view_size, self.scale, settings))
    }
}

niri_render_elements! {
    FieldRenderElement<R> => {
        Small = RelocateRenderElement<RescaleRenderElement<CropRenderElement<SmallRenderElement<R>>>>,
        Solid = SolidColorRenderElement,
        Ring = FocusRingRenderElement,
        Picture = PrimaryGpuTextureRenderElement,
    }
}

type Push<'a, R> = &'a mut dyn FnMut(FloatingSpaceRenderElement<R>);

niri_render_elements! {
    SmallRenderElement<R> => {
        Tile = TileRenderElement<R>,
        Closing = ClosingWindowRenderElement,
    }
}

/// Moves and shrinks what was drawn in the corner. What is outside of `cut` is left out.
fn small<R: NiriRenderer>(
    elem: SmallRenderElement<R>,
    place: Place,
    cut: Option<Size<f64, Logical>>,
    scale: f64,
) -> Option<FieldRenderElement<R>> {
    let room = match cut {
        Some(size) => Rectangle::from_size(size.to_physical_precise_round(scale)),
        None => Rectangle::new(
            Point::from((-i32::MAX / 2, -i32::MAX / 2)),
            Size::from((i32::MAX, i32::MAX)),
        ),
    };
    let elem = CropRenderElement::from_element(elem, scale, room)?;
    let elem = RescaleRenderElement::from_element(elem, Point::from((0, 0)), place.zoom);
    let loc = place.rect.loc.to_physical_precise_round(scale);
    let elem = RelocateRenderElement::from_element(elem, loc, Relocate::Relative);
    Some(elem.into())
}

fn solid<R: NiriRenderer>(
    id: &Id,
    rect: Rectangle<f64, Logical>,
    color: Color32F,
) -> FieldRenderElement<R> {
    // If only the shade changes, the counter is what makes the renderer draw it again.
    let commit = ((color.a() * 65535.) as usize).into();
    SolidColorRenderElement::new(id.clone(), rect, commit, color, Kind::Unspecified).into()
}

/// The radius of its corners when it is drawn so much smaller.
fn round(tile: &Tile<impl LayoutElement>, zoom: f64) -> CornerRadius {
    tile.window().geometry_corner_radius().scaled_by(zoom as f32)
}

pub(in crate::layout) fn grow(rect: Rectangle<f64, Logical>, by: f64) -> Rectangle<f64, Logical> {
    let loc = rect.loc - Point::from((by, by));
    Rectangle::new(loc, rect.size + Size::from((2. * by, 2. * by)))
}

/// What to ask a program for, so that its tile gets this size.
fn size_for(tile: &Tile<impl LayoutElement>, size: Size<f64, Logical>) -> Size<i32, Logical> {
    let win = tile.window();
    let (min, max) = (win.min_size(), win.max_size());
    let w = tile.window_width_for_tile_width(size.w).round() as i32;
    let h = tile.window_height_for_tile_height(size.h).round() as i32;
    Size::from((
        ensure_min_max_size(w.max(1), min.w, max.w),
        ensure_min_max_size(h.max(1), min.h, max.h),
    ))
}

/// Where a window stands that opens alone in the middle.
fn first_slot(tile: &Tile<impl LayoutElement>, near: &Near) -> Slot {
    let least = f64::from(tile.window().min_size().w);
    if near.needs_wide(tile.tile_width_for_window_width(least)) {
        Slot::Wide
    } else {
        Slot::Single
    }
}
