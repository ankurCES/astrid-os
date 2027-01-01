//! The gold frame around the thing in which Astrid works.

use smithay::backend::renderer::element::Id;
use smithay::backend::renderer::Color32F;
use smithay::utils::{Logical, Point, Rectangle, Size};

use super::{frame, ids, GOLD};
use crate::animation::Animation;
use crate::layout::floating::FloatingSpace;
use crate::layout::LayoutElement;

const WIDTH: f64 = 2.;

#[derive(Debug)]
pub struct Frame<I> {
    /// The thing it stands around, and how it fades while Escape is held.
    around: Option<(I, Option<Animation>)>,
    lines: [Id; 4],
}

impl<I> Default for Frame<I> {
    fn default() -> Self {
        Self {
            around: None,
            lines: ids(),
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

    /// The lines of the frame, if it is here.
    pub(super) fn hand_lines(
        &self,
    ) -> impl Iterator<Item = (&Id, Rectangle<f64, Logical>, Color32F)> {
        let lines = self.field.as_ref().and_then(|field| {
            let (id, fade) = field.hand.around.as_ref()?;
            let screen = Rectangle::from_size(self.view_size);
            let rect = if field.full.as_ref() == Some(id) {
                screen
            } else {
                self.drawn(id)?.rect
            };
            // Around it, and inside of the edge if it goes as far as the screen.
            let loc = rect.loc - Point::from((WIDTH, WIDTH));
            let size = rect.size + Size::from((2. * WIDTH, 2. * WIDTH));
            let rect = Rectangle::new(loc, size).intersection(screen)?;
            let fade = fade.as_ref().map_or(1., Animation::value);
            let lines = field.hand.lines.iter().zip(frame(rect, WIDTH));
            Some(lines.map(move |(id, line)| (id, line, GOLD * fade as f32)))
        });
        lines.into_iter().flatten()
    }
}
