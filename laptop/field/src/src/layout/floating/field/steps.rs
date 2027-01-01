//! What a person can do in a Flare. Each step only changes the state, [`FloatingSpace::arrange`]
//! moves the windows.

use std::time::Duration;

use niri_ipc::field::{Home, Side, What};
use smithay::utils::{Logical, Point};

use super::State;
use crate::animation::{Animation, Curve};
use crate::layout::field::{along, numbered};
use crate::layout::floating::FloatingSpace;
use crate::layout::LayoutElement;

/// How far one key moves a dialog.
const PUSH: f64 = 48.;

impl<I: PartialEq + Clone> State<I> {
    /// The things, the last used first.
    fn order(&self) -> Vec<I> {
        let mut order = vec![];
        for thing in self.used.iter().map(|id| self.thing(id)) {
            if !order.contains(&thing) {
                order.push(thing);
            }
        }
        order
    }

    /// The window that gets the keyboard when its thing is called: itself or one of its dialogs,
    /// whichever was used last.
    pub(super) fn front(&self, thing: &I) -> I {
        let mut used = self.used.iter();
        used.find(|id| self.thing(id) == *thing)
            .unwrap_or(thing)
            .clone()
    }
}

impl<W: LayoutElement> FloatingSpace<W> {
    /// The window that a word calls: `tab`, an arrow or a number.
    pub fn called_by(&mut self, what: What) -> Option<W::Id> {
        let near = self.near()?;
        let field = self.field.as_mut()?;
        let keys = field.keys.clone()?;

        let thing = match what {
            What::Tab | What::TabBack => {
                let walk = field.walk.take().unwrap_or_else(|| field.order());
                let at = walk.iter().position(|id| *id == keys)?;
                let step = if what == What::Tab { 1 } else { walk.len() - 1 };
                let next = walk[(at + step) % walk.len()].clone();
                field.walk = Some(walk);
                next
            }
            _ => {
                let from = field.home(&keys)?;
                let lens = field.lens();
                let taken: Vec<Home> = field.middle.iter().flat_map(|id| field.home(id)).collect();
                let column = lens[from.side as usize];
                let home = match what {
                    What::Left => near.across(from, Side::Left, lens, &taken)?,
                    What::Right => near.across(from, Side::Right, lens, &taken)?,
                    What::Up => along(from, false, column, &taken)?,
                    What::Down => along(from, true, column, &taken)?,
                    _ => numbered(what.number()?)?,
                };
                field.at(home)?.clone()
            }
        };
        Some(field.front(&thing))
    }

    /// Super went up or a letter was typed: now the thing in the middle counts as used. Returns
    /// whether there was a walk.
    pub fn end_walk(&mut self) -> bool {
        let field = self.field.as_mut();
        field.is_some_and(|field| field.walk.take().is_some())
    }

    /// `to-left` and the other ones: the dialog with the keyboard moves a little, or the thing
    /// with the keyboard exchanges its home.
    pub fn move_to_side(&mut self, what: What) {
        let (Some(near), Some(active)) = (self.near(), self.active_window_id.clone()) else {
            return;
        };
        let Some(field) = &self.field else {
            return;
        };

        let look = field.look(&active).filter(|look| look.parent.is_some());
        if let Some(offset) = look.and_then(|look| look.offset) {
            let (x, y) = match what {
                What::ToLeft => (-PUSH, 0.),
                What::ToRight => (PUSH, 0.),
                What::ToUp => (0., -PUSH),
                _ => (0., PUSH),
            };
            self.set_dialog_offset(&active, offset + Point::from((x, y)));
            return;
        }

        let Some((keys, from)) = field
            .keys
            .as_ref()
            .and_then(|id| Some((id, field.home(id)?)))
        else {
            return;
        };
        let lens = field.lens();
        let column = lens[from.side as usize];
        let to = match what {
            What::ToLeft if from.side == Side::Right => near.across(from, Side::Left, lens, &[]),
            What::ToRight if from.side == Side::Left => near.across(from, Side::Right, lens, &[]),
            What::ToUp => along(from, false, column, &[]),
            What::ToDown => along(from, true, column, &[]),
            _ => None,
        };
        if let Some(to) = to {
            self.set_home(&keys.clone(), to);
        }
    }

    /// Gives a thing this home. The one that lives there gets the old one; below the last home it
    /// gets the end of the column.
    pub fn set_home(&mut self, id: &W::Id, to: Home) {
        let Some(field) = &mut self.field else {
            return;
        };
        let thing = field.thing(id);
        let Some(from) = field.home(&thing) else {
            return;
        };
        // Somebody knows it already who gives it a home.
        if let Some(look) = field.look_mut(&thing) {
            look.new = false;
        }
        match field.at(to).cloned() {
            Some(other) => {
                field.columns[from.side as usize][from.index] = other;
                field.columns[to.side as usize][to.index] = thing;
            }
            None => {
                field.columns[from.side as usize].remove(from.index);
                field.columns[to.side as usize].push(thing);
            }
        }
    }

    /// Moves a dialog, seen from the middle of its window. Some of it stays inside the screen.
    pub fn set_dialog_offset(&mut self, id: &W::Id, mut offset: Point<f64, Logical>) {
        let Some(near) = self.near() else {
            return;
        };
        let Some(field) = &mut self.field else {
            return;
        };
        let parent = field.look(id).and_then(|look| look.parent.as_ref());
        let window = parent.and_then(|id| field.look(id)?.goal);
        let Some(look) = field.look_mut(id).filter(|look| look.parent.is_some()) else {
            return;
        };
        if let Some(window) = window.filter(|goal| !goal.rest) {
            let window = window.place.rect;
            let rect = near.dialog(window, look.size, offset);
            let centre = |loc: Point<f64, _>, size: Point<f64, _>| loc + size.downscale(2.);
            offset =
                centre(rect.loc, rect.size.to_point()) - centre(window.loc, window.size.to_point());
        }
        look.offset = Some(offset);
    }

    /// Puts a second thing beside the one with the keyboard: `with`, or else the one used before.
    /// If it stands there already, it goes home.
    pub fn pair(&mut self, with: Option<&W::Id>) {
        let Some(field) = &mut self.field else {
            return;
        };
        let Some(keys) = field.keys.clone() else {
            return;
        };
        let with = with.map(|id| field.thing(id));
        let is_there = with.as_ref().is_none_or(|id| field.middle.contains(id));
        if field.middle.len() == 2 && is_there {
            field.middle = vec![keys];
            return;
        }

        let before = || field.order().into_iter().find(|id| *id != keys);
        let Some(second) = with.filter(|id| *id != keys).or_else(before) else {
            return;
        };
        field.pair(keys.clone(), second.clone());
        // Two that share the screen are not fullscreen.
        for tile in &mut self.tiles {
            if [&keys, &second].contains(&tile.window().id()) {
                tile.window_mut().request_windowed_fullscreen(false);
            }
        }
    }

    /// Gives the thing with the keyboard the whole width, or takes it away.
    pub fn toggle_wide(&mut self) {
        let Some(field) = &mut self.field else {
            return;
        };
        let Some(keys) = field.keys.clone() else {
            return;
        };
        let was_pair = field.middle.len() == 2;
        field.middle = vec![keys.clone()];
        if let Some(look) = field.look_mut(&keys) {
            look.wide = was_pair || !look.wide;
        }
        if let Some(idx) = self.idx_of(&keys) {
            let win = self.tiles[idx].window_mut();
            win.request_windowed_fullscreen(false);
        }
    }

    /// Whether a window gets the size for reading while it rests.
    pub fn set_read(&mut self, id: &W::Id, read: bool) {
        if let Some(look) = self.field.as_mut().and_then(|field| field.look_mut(id)) {
            look.read = read;
        }
    }

    /// Whether others see this window, so that its size must not jump.
    pub fn set_shared(&mut self, id: &W::Id, shared: bool) {
        if let Some(look) = self.field.as_mut().and_then(|field| field.look_mut(id)) {
            look.shared = shared;
        }
    }

    /// The button that closes a window is held, or was let go. The window gets darker meanwhile.
    pub fn set_closing(&mut self, id: &W::Id, after: Option<Duration>) {
        let clock = self.clock.clone();
        if let Some(look) = self.field.as_mut().and_then(|field| field.look_mut(id)) {
            let ms = after.map(|after| after.as_millis() as u64);
            look.closing = ms.map(|ms| Animation::ease(clock, 0., 1., 0., ms, Curve::EaseOutQuad));
        }
    }
}
