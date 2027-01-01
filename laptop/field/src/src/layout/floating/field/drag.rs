//! Moving by hand. The window never leaves its Flare, so nothing else moves with it. A dialog stays
//! where it is put; a thing is drawn in the hand and has its home meanwhile.

use std::cell::Cell;

use niri_ipc::field::{Home, Side};
use smithay::backend::renderer::element::utils::RescaleRenderElement;
use smithay::output::Output;
use smithay::utils::{Logical, Physical, Point, Rectangle, Size};

use super::ring::Ring;
use super::Glide;
use crate::animation::Animation;
use crate::layout::field::Place;
use crate::layout::floating::FloatingSpace;
use crate::layout::tile::TileRenderElement;
use crate::layout::LayoutElement;
use crate::render_helpers::renderer::NiriRenderer;
use crate::render_helpers::xray::XrayPos;
use crate::render_helpers::RenderCtx;

type Rect = Rectangle<f64, Logical>;

#[derive(Debug)]
pub struct Drag<I> {
    pub window: I,
    /// Where the hand has moved a dialog, which can be out of the screen.
    offset: Option<Point<f64, Logical>>,
    hand: Option<Hand<I>>,
}

/// A thing in the hand. It is drawn above all Flares, on the screen of the pointer.
#[derive(Debug)]
pub struct Hand<I> {
    pub thing: I,
    pub output: Output,
    pub pos: Point<f64, Logical>,
    /// The point where it is held, as parts of its width and height.
    hold: Point<f64, Logical>,
    /// Its size when it was taken. It gets as small as at rest, or it would hide where it can go.
    size: Size<f64, Logical>,
    width: f64,
    shrinks: Option<Animation>,
    /// Around itself, and around the place where it can go.
    pub(in crate::layout) rings: [Ring; 2],
}

impl<I> Hand<I> {
    /// Where the thing is drawn on the screen.
    pub fn rect(&self) -> Rect {
        let width = self.shrinks.as_ref().map_or(self.width, Animation::value);
        let size = self.size.upscale(width / self.size.w);
        let hold = Point::from((self.hold.x * size.w, self.hold.y * size.h));
        Rectangle::new(self.pos - hold, size)
    }

    pub fn is_moving(&self) -> bool {
        self.shrinks.is_some()
    }
}

/// Where a thing can be dropped in its own Flare.
pub enum Spot<I> {
    Home(Home),
    /// On another thing in the middle.
    Middle(I),
}

impl<W: LayoutElement> FloatingSpace<W> {
    /// Whether its program may start to move it: only a dialog in the middle.
    pub fn can_drag(&self, id: &W::Id) -> bool {
        self.dialog_to_drag(id).is_some()
    }

    fn dialog_to_drag(&self, id: &W::Id) -> Option<Point<f64, Logical>> {
        let look = self.field.as_ref()?.look(id)?;
        let rests = look.goal?.rest;
        look.offset.filter(|_| look.parent.is_some() && !rests)
    }

    /// From near a dialog is moved, everything else is taken in the hand. `pos` is on `output`,
    /// and `flare` is where this Flare stands on its screen.
    pub fn drag_begin(
        &mut self,
        id: &W::Id,
        is_near: bool,
        output: &Output,
        pos: Point<f64, Logical>,
        flare: Place,
    ) {
        let offset = self.dialog_to_drag(id).filter(|_| is_near);
        let hand = match offset {
            Some(_) => None,
            None => self.take(id, is_near, output, pos, flare),
        };
        if let Some(field) = &mut self.field {
            let window = id.clone();
            field.drag = Some(Drag {
                window,
                offset,
                hand,
            });
        }
    }

    fn take(
        &self,
        id: &W::Id,
        is_near: bool,
        output: &Output,
        pos: Point<f64, Logical>,
        flare: Place,
    ) -> Option<Hand<W::Id>> {
        let (field, near) = (self.field.as_ref()?, self.near()?);
        let thing = field.thing(id);
        // Beside a fullscreen thing there is no place to see.
        if is_near && field.full.as_ref() == Some(&thing) {
            return None;
        }
        let home = field.home(&thing)?;
        let place = self.drawn(&thing);
        let rect = place.map_or(Rectangle::from_size(near.size), |place| place.rect);
        let loc = flare.rect.loc + rect.loc.upscale(flare.zoom);
        let size = rect.size.upscale(flare.zoom);
        let part = |pos: f64, size: f64| (pos / size).clamp(0., 1.);
        let hold = pos - loc;

        let count = field.lens()[home.side as usize];
        let rest = near.rest(home, count, field.middle.len() == 2, near.middle);
        let width = size.w.min(rest.rect.size.w);
        let config = self.options.animations.window_movement.0;
        Some(Hand {
            thing,
            output: output.clone(),
            pos,
            hold: Point::from((part(hold.x, size.w), part(hold.y, size.h))),
            size,
            width,
            shrinks: Some(Animation::new(
                self.clock.clone(),
                size.w,
                width,
                0.,
                config,
            )),
            rings: Default::default(),
        })
    }

    pub fn drag_update(
        &mut self,
        id: &W::Id,
        delta: Point<f64, Logical>,
        output: &Output,
        pos: Point<f64, Logical>,
    ) -> bool {
        let Some(field) = &mut self.field else {
            return false;
        };
        let Some(drag) = field.drag.as_mut().filter(|drag| drag.window == *id) else {
            return false;
        };
        if let Some(hand) = &mut drag.hand {
            hand.output = output.clone();
            hand.pos = pos;
        }
        if let Some(offset) = &mut drag.offset {
            *offset += delta;
            let offset = *offset;
            if let Some(look) = field.look_mut(id) {
                look.offset = Some(offset);
            }
        }
        true
    }

    pub fn drag_end(&mut self, id: &W::Id) {
        let drag = self.field.as_mut().and_then(|field| field.drag.take());
        if let Some(offset) = drag.and_then(|drag| drag.offset) {
            self.set_dialog_offset(id, offset);
        }
    }

    pub fn advance_hand(&mut self) {
        let drag = self.field.as_mut().and_then(|field| field.drag.as_mut());
        if let Some(hand) = drag.and_then(|drag| drag.hand.as_mut()) {
            hand.shrinks = hand.shrinks.take().filter(|anim| !anim.is_done());
        }
    }

    pub fn hand(&self) -> Option<&Hand<W::Id>> {
        let field = self.field.as_ref()?;
        let hand = field.drag.as_ref()?.hand.as_ref()?;
        // It may have closed meanwhile, or gone to another Flare.
        field.look(&hand.thing)?;
        Some(hand)
    }

    /// Where a window is drawn if its thing is in the hand, and on which screen.
    pub fn in_hand(&self, id: &W::Id) -> Option<(&Output, Place)> {
        let hand = self.hand()?;
        if self.thing(id) != hand.thing {
            return None;
        }
        let there = hand.rect();
        // The dialogs stand around it as before.
        let place = match self.drawn(id).zip(self.drawn(&hand.thing)) {
            Some((place, thing)) => {
                let zoom = there.size.w / thing.rect.size.w;
                let loc = there.loc + (place.rect.loc - thing.rect.loc).upscale(zoom);
                Place {
                    rect: Rectangle::new(loc, place.rect.size.upscale(zoom)),
                    zoom: place.zoom * zoom,
                }
            }
            None => Place {
                rect: there,
                zoom: 1.,
            },
        };
        Some((&hand.output, place))
    }

    /// Draws the thing in the hand and its dialogs, from the top one down, on a screen of this size.
    pub fn render_in_hand<R: NiriRenderer>(
        &self,
        mut ctx: RenderCtx<R>,
        screen: Size<f64, Logical>,
        scale: f64,
        push: &mut dyn FnMut(RescaleRenderElement<TileRenderElement<R>>),
    ) {
        let may_make = Cell::new(true);
        for tile in &self.tiles {
            let id = tile.window().id();
            let look = self.field.as_ref().and_then(|field| field.look(id));
            let Some((look, (_, place))) = look.zip(self.in_hand(id)) else {
                continue;
            };
            let Place { rect, zoom } = place;
            let pos = XrayPos::new(rect.loc, 1.);
            let picture = &look.picture;
            if let Some(elem) = picture.render(ctx.as_gles(), tile, pos, place, screen, &may_make) {
                let mut push = |elem| {
                    let elem = RescaleRenderElement::from_element(elem, Point::default(), 1.);
                    push(elem);
                };
                push(TileRenderElement::from(elem));
                if !tile.is_fading() {
                    tile.render_behind_glass(ctx.r(), rect.loc, zoom, pos, &mut push);
                }
                continue;
            }
            let corner: Point<i32, Physical> = rect.loc.to_physical_precise_round(scale);
            let loc = corner.to_f64().to_logical(scale);
            tile.render(ctx.r(), loc, XrayPos::new(loc, zoom), false, &mut |elem| {
                push(RescaleRenderElement::from_element(elem, corner, zoom));
            });
        }
    }

    /// What is at this point for the thing in the hand, and where that is drawn.
    pub fn spot_at(&self, pos: Point<f64, Logical>) -> Option<(Spot<W::Id>, Rect)> {
        let (field, near, hand) = (self.field.as_ref()?, self.near()?, self.hand()?);
        let goal = |id| field.look(id)?.goal;

        for id in field.middle.iter().filter(|id| **id != hand.thing) {
            let place = goal(id)?.place.rect;
            if place.contains(pos) {
                return Some((Spot::Middle(id.clone()), place));
            }
        }
        if field.is_wide || field.full.is_some() {
            return None;
        }
        let homes = [Side::Left, Side::Right].into_iter().flat_map(|side| {
            let column = field.columns[side as usize].iter().enumerate();
            column.map(move |(index, id)| (Home { side, index }, id))
        });
        let is_there = |home: &Home| {
            let count = field.lens()[home.side as usize];
            near.cell(*home, count, field.middle.len() == 2)
                .contains(pos)
        };
        let mut homes = homes.filter(|(_, id)| **id != hand.thing);
        let (home, id) = homes.find(|(home, _)| is_there(home))?;
        let goal = goal(id)?;
        Some((Spot::Home(home), goal.home.unwrap_or(goal.place.rect)))
    }

    /// The thing exchanges its home with the one that lives there. If one of the two is in the
    /// middle, the other one comes in, but not if it was put into the empty home of the middle.
    /// Returns the window that comes in.
    pub fn drop_on(&mut self, thing: &W::Id, spot: Spot<W::Id>) -> Option<W::Id> {
        let field = self.field.as_ref()?;
        let (other, to, is_on_middle) = match spot {
            Spot::Home(home) => (field.at(home)?.clone(), home, false),
            Spot::Middle(id) => (id.clone(), field.home(&id)?, true),
        };
        self.set_home(thing, to);

        let field = self.field.as_mut()?;
        let is_there = |id| field.middle.contains(id);
        let (comes, goes) = match (is_there(thing), is_there(&other)) {
            (true, false) => (&other, thing),
            (false, true) if is_on_middle => (thing, &other),
            (true, true) if is_on_middle => {
                field.side = field.side.other();
                return None;
            }
            _ => return None,
        };
        let slot = field.middle.iter().position(|id| id == goes)?;
        field.middle[slot] = comes.clone();
        Some(field.front(comes))
    }

    /// The window that gets the keyboard when this thing is called.
    pub fn front(&self, thing: &W::Id) -> W::Id {
        let field = self.field.as_ref();
        field.map_or_else(|| thing.clone(), |field| field.front(thing))
    }

    /// Lets a window glide to its place from another one.
    pub fn glide_from(&mut self, id: &W::Id, from: Rect, config: niri_config::Animation) {
        let clock = self.clock.clone();
        let look = self.field.as_mut().and_then(|field| field.look_mut(id));
        let Some((look, goal)) = look.and_then(|look| {
            let goal = look.goal?;
            Some((look, goal))
        }) else {
            return;
        };
        let to = goal.values();
        let centre = from.loc + from.size.to_point().downscale(2.);
        let from = [centre.x, centre.y, from.size.w, to[3]];
        let spring = |i: usize| Animation::new(clock.clone(), from[i], to[i], 0., config);
        look.glide = Some(Glide([0, 1, 2, 3].map(spring)));
        look.new = false;
    }
}
