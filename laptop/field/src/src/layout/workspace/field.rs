//! What the field adds to a workspace, which is a Flare here.
//!
//! All windows are in the floating space. Only the thing that is fullscreen and used now is in
//! the scrolling space, because niri does the rest for it there: it stands above the top layer
//! and can go to the screen directly.

use niri_config::field::Field;
use niri_config::utils::MergeWith as _;
use niri_ipc::field::What;
use smithay::utils::{Logical, Size};

use super::{FloatingActive, Workspace};
use crate::layout::field::{Near, Slot};
use crate::layout::floating::field::Thing;
use crate::layout::floating::FloatingSpace;
use crate::layout::LayoutElement;
use crate::utils::transaction::Transaction;
use crate::window::ResolvedWindowRules;

impl<W: LayoutElement> Workspace<W> {
    pub fn is_field(&self) -> bool {
        self.field_settings().is_some()
    }

    pub fn field_settings(&self) -> Option<&Field> {
        self.options.layout.field.as_ref()
    }

    pub fn field(&self) -> &FloatingSpace<W> {
        &self.floating
    }

    pub fn field_mut(&mut self) -> &mut FloatingSpace<W> {
        &mut self.floating
    }

    /// Gives each window its place and its size, before niri tells them the news.
    pub fn arrange(&mut self) {
        if self.is_field() {
            self.make_fullscreen();
            self.bring_back();
        }

        let full = self.scrolling.active_window();
        let active = if self.floating_is_active.get() {
            self.floating.active_window().map(|win| win.id().clone())
        } else {
            full.map(|win| win.id().clone())
        };
        self.floating.arrange(active.as_ref(), full);
    }

    /// Something fullscreen was called and has arrived: now it is really fullscreen again.
    fn make_fullscreen(&mut self) {
        let Some(id) = self.floating.arrived_fullscreen() else {
            return;
        };
        self.set_fullscreen(&id, true);
        for tile in self.scrolling.tiles_mut() {
            tile.stop_move_animations();
        }
    }

    /// Takes everything out of the scrolling space that is not fullscreen or not used now.
    fn bring_back(&mut self) {
        let stays = self.scrolling.active_window().filter(|win| {
            win.pending_sizing_mode().is_fullscreen()
                && (!self.floating_is_active.get() || self.floating.is_active_child_of(win))
        });
        let stays = stays.map(|win| win.id().clone());
        let ids = self
            .scrolling
            .tiles()
            .map(|tile| tile.window().id().clone());
        let strays: Vec<W::Id> = ids.filter(|id| Some(id) != stays.as_ref()).collect();

        for id in strays {
            let was_active = !self.floating_is_active.get()
                && self.scrolling.active_window().map(LayoutElement::id) == Some(&id);
            let mut tile = self.scrolling.remove_tile(&id, Transaction::new()).tile;
            let size = if tile.window().pending_sizing_mode().is_fullscreen() {
                // It rests, but it does not notice: same state, same size.
                tile.window_mut().request_windowed_fullscreen(true);
                self.view_size.to_i32_round()
            } else {
                tile.window().size()
            };
            tile.floating_window_size = Some(size);
            self.floating.add_tile(tile, was_active);
            self.floating.forget_size(&id);
            if was_active || self.scrolling.is_empty() {
                self.floating_is_active = FloatingActive::Yes;
            }
        }
    }

    /// The size for a window that is about to open: it stands alone in the middle, so it does not
    /// change when it is called for the first time.
    pub(super) fn first_size(
        &self,
        rules: &ResolvedWindowRules,
        min_size: Size<i32, Logical>,
    ) -> Option<Size<i32, Logical>> {
        let settings = self.field_settings()?;
        let near = Near::new(self.view_size, self.scale.fractional_scale(), settings);
        let border = self.options.layout.border.merged_with(&rules.border);
        let border = if border.off { 0. } else { border.width * 2. };
        let slot = if near.needs_wide(f64::from(min_size.w) + border) {
            Slot::Wide
        } else {
            Slot::Single
        };
        let size = near.slot(slot).size - Size::from((border, border));
        Some(size.to_i32_round())
    }

    /// After a window has left the scrolling space, the one used before it gets the keyboard; after
    /// a dialog of the fullscreen one, that one.
    pub(super) fn field_after_removing(&mut self, from_floating: bool) {
        if !from_floating {
            self.floating.activate_after_full();
        } else if !self.scrolling.is_empty() && self.floating.is_back_to_full() {
            self.floating_is_active = FloatingActive::No;
        }
    }

    /// `tab`, an arrow or a number. Returns whether it called something.
    pub fn call(&mut self, what: What) -> bool {
        let id = self.floating.called_by(what);
        id.is_some_and(|id| self.activate_window(&id))
    }

    /// A second thing beside the one with the keyboard, see [`FloatingSpace::pair`].
    pub fn pair(&mut self, with: Option<&W::Id>) {
        if self.things().count() < 2 {
            return;
        }
        self.leave_fullscreen();
        self.floating.pair(with);
    }

    /// The same with the mouse. If this thing stands there alone, it gets the whole width.
    pub fn pair_here(&mut self, id: &W::Id) {
        if self.floating.middle() == [self.floating.thing(id)] {
            self.toggle_wide();
        } else {
            self.pair(Some(id));
        }
    }

    pub fn toggle_wide(&mut self) {
        self.leave_fullscreen();
        self.floating.toggle_wide();
    }

    /// Two that share the screen, or one with the width of the screen, are not fullscreen.
    fn leave_fullscreen(&mut self) {
        if let Some(id) = self.scrolling.active_window().map(|win| win.id().clone()) {
            self.set_fullscreen(&id, false);
        }
    }

    /// The things from top to bottom, the left column first.
    pub fn things(&self) -> impl Iterator<Item = Thing<'_, W::Id>> {
        self.floating.things()
    }
}
