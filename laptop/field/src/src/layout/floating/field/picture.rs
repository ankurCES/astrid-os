//! The kept picture of a window that is drawn small.
//!
//! The chip looks at 2x2 pixels for each one that it draws. In a window that is drawn below half
//! its size it would skip some, and small text would flicker and lose its thin lines. So there is
//! a first step to exactly half, below a quarter a second one, and so on. All are kept: only what
//! changes in the window is drawn again, and the chip never reads the full picture just because
//! something moves.
//!
//! What one sees through glass is not in it. It changes with every step that the window makes, and
//! all pictures would be drawn again in each frame of a zoom. It is drawn below the picture.

use std::cell::{Cell, RefCell};
use std::iter::{successors, zip};

use smithay::backend::allocator::Fourcc;
use smithay::backend::renderer::damage::OutputDamageTracker;
use smithay::backend::renderer::element::{Element as _, Kind, RenderElement};
use smithay::backend::renderer::gles::{GlesRenderer, GlesTexture};
use smithay::backend::renderer::{Bind as _, Color32F, ContextId, Renderer as _};
use smithay::utils::{Logical, Physical, Point, Rectangle, Size, Transform};

use super::{small, Look};
use crate::layout::field::Place;
use crate::layout::floating::FloatingSpace;
use crate::layout::monitor::Monitor;
use crate::layout::tile::Tile;
use crate::layout::{Layout, LayoutElement};
use crate::render_helpers::create_texture;
use crate::render_helpers::offscreen::OffscreenData;
use crate::render_helpers::primary_gpu_texture::PrimaryGpuTextureRenderElement;
use crate::render_helpers::texture::{TextureBuffer, TextureRenderElement};
use crate::render_helpers::xray::XrayPos;
use crate::render_helpers::RenderCtx;

/// Down to a 32nd. What is drawn still smaller is on the way to the world, and gets dark there.
const STEPS: usize = 5;

#[derive(Debug, Default)]
pub struct Picture {
    /// Half the size, a quarter, and so on.
    steps: RefCell<Vec<Step>>,
    /// Whether it was not its turn yet to get a new step, or to be drawn again.
    is_late: Cell<bool>,
    /// Whether it was seen in the last frame, so that it is not older than that.
    is_fresh: Cell<bool>,
}

#[derive(Debug)]
struct Step {
    size: Size<i32, Physical>,
    scale: f64,
    /// After the computer slept another renderer may draw.
    renderer: ContextId<GlesTexture>,
    tracker: OutputDamageTracker,
    /// A new one with a new id whenever something in it changed, so the thing is drawn again as a
    /// whole. It is small, and a part would leave crumbs where the edges are not whole pixels.
    buffer: TextureBuffer<GlesTexture>,
}

impl Picture {
    /// The window as it is drawn at `rect` in its Flare, which has the size of the `screen`. `None`
    /// if it shall be drawn directly.
    ///
    /// Memory for a new step takes the system a quarter of a millisecond, so only one thing gets
    /// some in each frame of a Flare: it takes `may_make`. All its steps come at once, as each
    /// costs a quarter of the one before. What comes into sight again takes turns as well, and
    /// shows its old picture until then: from afar a whole row comes at once, and each program in
    /// it may have drawn since.
    pub fn render(
        &self,
        mut ctx: RenderCtx<GlesRenderer>,
        tile: &Tile<impl LayoutElement>,
        xray_pos: XrayPos,
        Place { rect, zoom }: Place,
        screen: Size<f64, Logical>,
        may_make: &Cell<bool>,
    ) -> Option<PrimaryGpuTextureRenderElement> {
        self.is_late.set(false);
        let scale = tile.scale();
        // From afar all of it is smaller, and a part of the Flare may be out of sight.
        let zoom = zoom * xray_pos.zoom;
        let seen = Rectangle::new(xray_pos.pos_in_backdrop, rect.size).upscale(xray_pos.zoom);
        let is_seen = seen.overlaps(Rectangle::from_size(screen));
        let window = tile.window();
        let is_hidden = ctx.target.should_block_out(window.rules().block_out_from);
        let was_fresh = self.is_fresh.replace(is_seen);
        if zoom >= 0.5 || !is_seen || is_hidden || tile.resize_animation().is_some() {
            return None;
        }
        // The first two steps have to come out even, for that the last lines may go.
        let size: Size<i32, _> = tile.tile_size().to_physical_precise_round(scale);
        let size: Size<i32, Physical> = Size::from((size.w / 4 * 4, size.h / 4 * 4));
        if size.is_empty() {
            return None;
        }
        // The last one is less than twice as large as what is seen.
        let count = (-zoom.log2() - 1.).ceil() as usize;
        let half = |size: &Size<i32, _>| Size::from(((size.w + 1) / 2, (size.h + 1) / 2));
        let sizes = successors(Some(half(&size)), |size| Some(half(size)));
        let sizes: Vec<Size<i32, Physical>> = sizes.take(count.clamp(1, STEPS)).collect();

        let mut steps = self.steps.borrow_mut();
        let id = ctx.renderer.context_id();
        let fits = |(step, size): &(&Step, &Size<_, _>)| step.fits(**size, scale, &id);
        let mut ready = zip(&*steps, &sizes).take_while(fits).count();
        let is_ready = ready == sizes.len();
        let is_waiting = !(was_fresh && is_ready) && !may_make.take();
        if is_waiting {
            self.is_late.set(true);
            if let Some(old) = steps[..ready].last().filter(|_| !was_fresh) {
                self.is_fresh.set(false);
                return Some(old.at(rect));
            }
        } else if !is_ready {
            steps.truncate(ready);
            for size in &sizes[ready..] {
                steps.push(Step::new(ctx.renderer, *size, scale)?);
            }
            ready = sizes.len();
        }

        let (half, smaller) = steps[..ready].split_first_mut()?;
        let to_half = Place {
            rect: Rectangle::default(),
            zoom: 0.5,
        };
        let cut = Some(size.to_f64().to_logical(scale));
        let mut elements = Vec::new();
        let behind = XrayPos::new(seen.loc, zoom);
        if !tile.is_fading() {
            ctx.xray = None;
        }
        tile.render(ctx.r(), Point::default(), behind, false, &mut |elem| {
            elements.extend(small::<GlesRenderer>(elem.into(), to_half, cut, scale));
        });
        window.set_offscreen_data(Some(half.draw(ctx.renderer, &elements)?));
        let mut last = &*half;
        for step in smaller {
            let all = Rectangle::from_size(step.size.to_f64().to_logical(scale));
            window.set_offscreen_data(Some(step.draw(ctx.renderer, &[last.at(all)])?));
            last = step;
        }
        Some(last.at(rect))
    }
}

impl Step {
    fn new(renderer: &mut GlesRenderer, size: Size<i32, Physical>, scale: f64) -> Option<Self> {
        let texture = create_texture(renderer, size, Fourcc::Abgr8888)
            .map_err(|err| warn!("error making a small picture: {err:?}"))
            .ok()?;
        Some(Self {
            size,
            scale,
            renderer: renderer.context_id(),
            tracker: OutputDamageTracker::new(size, scale, Transform::Normal),
            buffer: buffer(renderer, texture, scale),
        })
    }

    fn fits(
        &self,
        size: Size<i32, Physical>,
        scale: f64,
        renderer: &ContextId<GlesTexture>,
    ) -> bool {
        self.size == size && self.scale == scale && self.renderer == *renderer
    }

    /// Draws what is new. The data says to niri which windows are seen in it.
    fn draw(
        &mut self,
        renderer: &mut GlesRenderer,
        elements: &[impl RenderElement<GlesRenderer>],
    ) -> Option<OffscreenData> {
        let mut texture = self.buffer.texture().clone();
        let mut draw = || {
            let mut target = renderer.bind(&mut texture)?;
            let clear = Color32F::TRANSPARENT;
            let tracker = &mut self.tracker;
            let res = tracker.render_output(renderer, &mut target, 1, elements, clear)?;
            anyhow::Ok((res.damage.is_some(), res.states))
        };
        let (is_new, states) = draw()
            .map_err(|err| warn!("error drawing a small picture: {err:?}"))
            .ok()?;
        if is_new {
            self.buffer = buffer(renderer, texture, self.scale);
        }
        let id = self.at(Rectangle::default()).id().clone();
        Some(OffscreenData { id, states })
    }

    fn at(&self, rect: Rectangle<f64, Logical>) -> PrimaryGpuTextureRenderElement {
        PrimaryGpuTextureRenderElement(TextureRenderElement::from_texture_buffer(
            self.buffer.clone(),
            rect.loc,
            1.,
            None,
            Some(rect.size),
            Kind::Unspecified,
        ))
    }
}

fn buffer(renderer: &GlesRenderer, texture: GlesTexture, scale: f64) -> TextureBuffer<GlesTexture> {
    TextureBuffer::from_texture(renderer, texture, scale, Transform::Normal, vec![])
}

impl<W: LayoutElement> Layout<W> {
    /// Frees the pictures of everything that is out of sight. True if some that are seen have to
    /// be made yet, in the next frames.
    pub fn tend_pictures(&mut self) -> bool {
        let seen = self
            .monitors()
            .flat_map(Monitor::workspaces_with_render_geo);
        let seen: Vec<_> = seen.map(|(ws, _)| ws.id()).collect();
        // What moves may come into sight in the next frame.
        let is_moving = self.is_field_moving();
        let mut is_late = false;
        for ws in self.workspaces_mut() {
            let is_seen = seen.contains(&ws.id());
            is_late |= ws.field_mut().tend_pictures(is_seen, is_moving);
        }
        is_late
    }
}

impl<W: LayoutElement> FloatingSpace<W> {
    #[cfg(test)]
    pub fn picture(&self, id: &W::Id) -> Option<smithay::backend::renderer::element::Id> {
        let look = self.field.as_ref()?.look(id)?;
        let steps = look.picture.steps.borrow();
        Some(steps.first()?.at(Rectangle::default()).id().clone())
    }

    fn tend_pictures(&mut self, is_seen: bool, is_moving: bool) -> bool {
        let Some(field) = &self.field else {
            return false;
        };
        let is_drawn = |look: &Look<W::Id>| {
            let is_in = look.goal.is_some_and(|goal| !look.is_out(&goal));
            (is_seen || is_moving) && is_in && !field.is_unseen(&look.id)
                || self.in_hand(&look.id).is_some()
        };
        let drawn: Vec<_> = field.looks.iter().map(is_drawn).collect();
        let Some(field) = &mut self.field else {
            return false;
        };
        let mut is_late = false;
        for (look, is_drawn) in field.looks.iter_mut().zip(drawn) {
            if !is_drawn {
                look.picture = Picture::default();
            }
            // A Flare can leave the screen between two frames, and then nobody renders it.
            if !is_seen {
                look.picture.is_fresh.set(false);
            }
            is_late |= look.picture.is_late.take();
        }
        is_late
    }
}
