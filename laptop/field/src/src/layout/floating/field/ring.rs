//! A line with round corners around a thing, a home or a Flare, and a fill of the same form.

use std::cell::RefCell;

use niri_config::{Color, CornerRadius};
use smithay::utils::{Logical, Point, Rectangle, Size};

use crate::layout::focus_ring::{FocusRing, FocusRingRenderElement};
use crate::render_helpers::renderer::NiriRenderer;

/// It keeps its eight parts from picture to picture, so only what changes is drawn again.
#[derive(Debug)]
pub(in crate::layout) struct Ring(RefCell<FocusRing>);

/// How it looks: thickness, radius of the corners at the outer edge, color, and how much is seen
/// of it. With a thickness of 0 it is filled.
#[derive(Debug, Clone, Copy)]
pub(in crate::layout) struct Style {
    pub width: f64,
    pub round: CornerRadius,
    pub color: Color,
    pub alpha: f64,
}

impl Default for Ring {
    fn default() -> Self {
        let mut ring = FocusRing::new(Default::default());
        // Half a pixel more in the corners ends in the middle of a pixel: whether that one is drawn
        // then depends on the part of the screen that is drawn with it.
        ring.set_thicken_corners(false);
        Self(RefCell::new(ring))
    }
}

impl Ring {
    /// Draws it along the inside of a rectangle.
    pub fn render(
        &self,
        renderer: &mut impl NiriRenderer,
        rect: Rectangle<f64, Logical>,
        style: Style,
        scale: f64,
        push: &mut dyn FnMut(FocusRingRenderElement),
    ) {
        let Style {
            width,
            round,
            color,
            alpha,
        } = style;
        // Whole pixels, or there are gaps between the parts while it moves.
        let rect = rect.to_physical_precise_round::<_, i32>(scale);
        let Rectangle { loc, size } = rect.to_f64().to_logical(scale);
        let inner = size - Size::from((2. * width, 2. * width));
        if inner.w <= 0. || inner.h <= 0. {
            return;
        }
        let mut ring = self.0.borrow_mut();
        let mut config = *ring.config();
        config.width = width;
        config.active_color = color;
        ring.update_config(config);
        ring.update_render_elements(
            inner,
            true,
            width > 0.,
            false,
            Rectangle::default(),
            round,
            scale,
            alpha as f32,
        );
        ring.render(renderer, loc + Point::from((width, width)), push);
    }
}
