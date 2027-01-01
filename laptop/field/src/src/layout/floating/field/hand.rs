//! The gold frame around the thing in which Astrid works.

use smithay::utils::{Logical, Rectangle};

use super::ring::{Ring, Style};
use super::{grow, round};
use crate::animation::Animation;
use crate::layout::floating::FloatingSpace;
use crate::layout::LayoutElement;

const WIDTH: f64 = 2.;

#[derive(Debug)]
pub struct Frame<I> {
    /// The thing it stands around, and how it fades while Escape is held.
    around: Option<(I, Option<Animation>)>,
    pub(super) ring: Ring,
}

impl<I> Default for Frame<I> {
    fn default() -> Self {
        Self {
            around: None,
            ring: Ring::default(),
        }
    }
}

impl<I> Frame<I> {
    pub fn is_fading(&self) -> bool {
        let fade = self.around.as_ref().and_then(|(_, fade)| fade.as_ref());
        fade.is_some_and(|fade| !fade.is_done())
    }
}

impl<W: LayoutElement> FloatingSpace<W> {
    pub fn set_hand(&mut self, around: Option<(W::Id, Option<Animation>)>) {
        if let Some(field) = &mut self.field {
            field.hand.around = around;
        }
    }

    /// The frame, if it is here.
    pub(super) fn hand_frame(&self) -> Option<(Rectangle<f64, Logical>, Style)> {
        let field = self.field.as_ref()?;
        let (id, fade) = field.hand.around.as_ref()?;
        let screen = Rectangle::from_size(self.view_size);
        let (rect, round) = if field.full.as_ref() == Some(id) {
            (screen, Default::default())
        } else {
            let tile = self.tiles.iter().find(|tile| tile.window().id() == id)?;
            let place = self.drawn(id)?;
            (place.rect, round(tile, place.zoom).expanded_by(WIDTH as f32))
        };
        let style = Style {
            width: WIDTH,
            round,
            color: self.options.layout.field.as_ref()?.gold,
            alpha: fade.as_ref().map_or(1., Animation::value),
        };
        // Around it, and inside of the edge if it goes as far as the screen.
        Some((grow(rect, WIDTH).intersection(screen)?, style))
    }
}
