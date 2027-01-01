//! The field's geometry: numbers in, rectangles out. Nothing here knows a window or a clock.
//!
//! The rules are section 2 of `laptop/field/DESIGN.md`. Everything is in logical pixels. Places in
//! a Flare are counted from its upper left corner and lie on whole pixels of the screen.
//!
//! [`Near`] is a Flare at distance 0, [`Far`] is the grid of all Flares. A thing with dialogs is
//! treated like this: stand the window in the middle ([`Near::stand`]), put its dialogs around it
//! ([`Near::dialog`]), merge all of them into one box, give the size of that box to
//! [`Near::rest`], and ask [`Place::part`] where the window and each dialog are drawn.

use niri_config::field::Field;
use niri_ipc::field::{Home, Side};
use smithay::utils::{Logical, Point, Rectangle, Size};

use crate::utils::{center_preferring_top_left_in_area, round_logical_in_physical};

/// The strip of the Line at the lower edge: 36 high, 22 below it.
const LINE: f64 = 58.;

/// How much of a dialog stays inside the screen.
const DIALOG_REST: f64 = 48.;

/// Distance from one Flare to the next, as a part of the screen's width and height.
const FLARE_STEP: (f64, f64) = (1.12, 1.22);

/// Room for the name below the last row of Flares, as a part of the screen's height.
const FLARE_NAME: f64 = 0.16;

/// Zoom at which the grid of Flares has given way to the world.
const WORLD_ZOOM: f64 = 0.03;

/// Rounds down to a multiple of 8. Such a size and its half are whole pixels at every quarter
/// step of the screen's scale.
fn floor8(v: f64) -> f64 {
    (v / 8.).floor() * 8.
}

/// The zoom at which `size` fits into `room`, never above 1.
fn fit(room: Size<f64, Logical>, size: Size<f64, Logical>) -> f64 {
    f64::min(room.w / size.w, room.h / size.h).min(1.)
}

/// What a thing in the middle stands in.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Slot {
    /// Alone, with the columns beside it.
    Single,
    /// One of two, the left or the right one.
    Pair(Side),
    /// The whole width. The columns are moved out of the screen by [`Near::aside`].
    Wide,
    /// The whole screen.
    Fullscreen,
}

/// Where something is drawn, and its drawn size divided by its own size.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Place {
    pub rect: Rectangle<f64, Logical>,
    pub zoom: f64,
}

impl Place {
    /// Where a part is drawn, if this is the place of `whole`. Both stand as in the middle; the
    /// part is the window itself or one of its dialogs.
    pub fn part(
        &self,
        whole: Rectangle<f64, Logical>,
        part: Rectangle<f64, Logical>,
    ) -> Rectangle<f64, Logical> {
        Rectangle::new(
            self.rect.loc + (part.loc - whole.loc).upscale(self.zoom),
            part.size.upscale(self.zoom),
        )
    }
}

/// A Flare at distance 0. Everything comes from the size of the screen.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Near {
    /// Size of the screen.
    pub size: Size<f64, Logical>,
    scale: f64,
    /// Distance to the edge of the screen, and gap beside the middle.
    pub edge: f64,
    /// Smallest gap between things at rest.
    pub gap: f64,
    /// Upper edge of the middle and of the columns on a whole pixel: `edge`, or more for the shell.
    top: f64,
    /// Size of the middle. The columns are as high.
    pub middle: Size<f64, Logical>,
    /// Width of each of the two in a pair.
    pub half: f64,
    /// Width of a column, and its width while two are in the middle.
    column: f64,
    column_beside_pair: f64,
}

impl Near {
    pub fn new(size: Size<f64, Logical>, scale: f64, settings: &Field) -> Self {
        let Size { w, h, .. } = size;

        let edge = (w / 80.).round().clamp(16., 28.);
        let top = round_logical_in_physical(scale, edge.max(settings.top));

        // Whatever the settings say, the columns keep some room: nothing may get lost.
        let least = f64::min(960., w - 4. * edge - 320.);
        let most = f64::min(1440., w - 4. * edge - 96.).max(least);
        // The lower limits below are for screens far too small for a field. Nothing fits there,
        // but no size may become negative.
        let middle = floor8((settings.middle * w).clamp(least, most)).max(8.);
        let height = floor8(h - top - LINE).max(8.);

        let column = f64::min((w - middle) / 2. - 2. * edge, settings.column).max(1.);
        let column_beside_pair =
            ((w - 5. * edge - 1520.) / 2.).clamp(f64::min(160., column), column);
        let half = floor8((w - 5. * edge - 2. * column_beside_pair) / 2.).max(8.);

        Self {
            size,
            scale,
            edge,
            gap: (0.6 * edge).round(),
            top,
            middle: Size::from((middle, height)),
            half,
            column,
            column_beside_pair,
        }
    }

    fn round(&self, loc: Point<f64, Logical>) -> Point<f64, Logical> {
        Point::from((
            round_logical_in_physical(self.scale, loc.x),
            round_logical_in_physical(self.scale, loc.y),
        ))
    }

    /// The rectangle of a slot. Its size is the one to ask a program for.
    pub fn slot(&self, slot: Slot) -> Rectangle<f64, Logical> {
        let Size { w, .. } = self.size;
        let (x, width) = match slot {
            Slot::Single => ((w - self.middle.w) / 2., self.middle.w),
            Slot::Pair(Side::Left) => ((w - self.edge) / 2. - self.half, self.half),
            Slot::Pair(Side::Right) => ((w + self.edge) / 2., self.half),
            Slot::Wide => {
                let width = floor8(w - 2. * self.edge).max(8.);
                ((w - width) / 2., width)
            }
            Slot::Fullscreen => return Rectangle::from_size(self.size),
        };
        Rectangle::new(
            self.round(Point::from((x, self.top))),
            Size::from((width, self.middle.h)),
        )
    }

    /// The size for a thing that is read while it rests: small, but in the shape of the middle. So
    /// it fills its home before and after, and only its text gets larger there.
    pub fn read_size(&self, settings: &Field) -> Size<f64, Logical> {
        let Size { w, h, .. } = self.middle;
        let least = settings.read_size;
        let (least_w, least_h) = (f64::from(least.width), f64::from(least.height));
        self.middle.upscale(f64::max(least_w / w, least_h / h))
    }

    /// Whether a program of this width, or with this smallest width, gets [`Slot::Wide`] when it
    /// is alone in the middle.
    pub fn needs_wide(&self, width: f64) -> bool {
        width > self.middle.w
    }

    /// The place in the middle of a window that really has this size, without its dialogs.
    ///
    /// A smaller one stands in the centre. One that is too large is drawn smaller in a pair (a
    /// shared window keeps its size there); otherwise nothing is scaled in the middle, and it
    /// sticks out to the right and below.
    pub fn stand(&self, slot: Slot, size: Size<f64, Logical>) -> Place {
        let area = self.slot(slot);
        let zoom = match slot {
            Slot::Pair(_) => fit(area.size, size),
            _ => 1.,
        };
        let size = size.upscale(zoom);
        let loc = self.round(center_preferring_top_left_in_area(area, size));
        Place {
            rect: Rectangle::new(loc, size),
            zoom,
        }
    }

    /// The room of a home, in a column with `count` homes. The homes of things in the middle
    /// count too. `pair` says whether two are in the middle.
    ///
    /// Homes go from the outer edge inwards and from top to bottom. They depend on `count` alone:
    /// whatever another thing does, a home stays where it is.
    pub fn cell(&self, home: Home, count: usize, pair: bool) -> Rectangle<f64, Logical> {
        let (column, middle) = if pair {
            (self.column_beside_pair, 2. * self.half + self.edge)
        } else {
            (self.column, self.middle.w)
        };
        let count = count.max(home.index.saturating_add(1));

        // The number of homes side by side is the one that draws them largest.
        let try_across = |across: usize| {
            let (cols, rows) = (across as f64, count.div_ceil(across) as f64);
            // The gap gives way before hundreds of things leave no room for themselves.
            let gap_x = self.gap.min(column / (2. * cols));
            let gap_y = self.gap.min(self.middle.h / (2. * rows));
            let size = Size::from((
                (column - (cols - 1.) * gap_x) / cols,
                (self.middle.h - (rows - 1.) * gap_y) / rows,
            ));
            (fit(size, self.middle), across, size, gap_x, gap_y)
        };
        let (_, across, size, gap_x, gap_y) = [2, 3]
            .map(try_across)
            .into_iter()
            .fold(try_across(1), |a, b| if b.0 > a.0 { b } else { a });

        let outer = (self.size.w - middle) / 2. - self.edge - column;
        let x = outer + (home.index % across) as f64 * (size.w + gap_x);
        let x = match home.side {
            Side::Left => x,
            Side::Right => self.size.w - x - size.w,
        };
        let y = self.top + (home.index / across) as f64 * (size.h + gap_y);
        Rectangle::new(Point::from((x, y)), size)
    }

    /// The place of a thing at rest, and the outline of its home while it is in the middle (the
    /// only thing of a Flare has no outline).
    ///
    /// `size` is the size it really has, or the box around it and its dialogs. For the other
    /// arguments see [`Near::cell`].
    pub fn rest(&self, home: Home, count: usize, pair: bool, size: Size<f64, Logical>) -> Place {
        let cell = self.cell(home, count, pair);
        let zoom = fit(cell.size, size);
        let size = size.upscale(zoom);

        // To the outer edge.
        let x = match home.side {
            Side::Left => cell.loc.x,
            Side::Right => cell.loc.x + cell.size.w - size.w,
        };
        let y = cell.loc.y + (cell.size.h - size.h) / 2.;
        Place {
            rect: Rectangle::new(self.round(Point::from((x, y))), size),
            zoom,
        }
    }

    /// How far a column goes sideways to be out of the screen, for [`Slot::Wide`].
    pub fn aside(&self, side: Side) -> f64 {
        let inner = (self.size.w - self.middle.w) / 2. - self.edge;
        match side {
            Side::Left => -inner,
            Side::Right => inner,
        }
    }

    /// The place of a dialog whose window stands at `window` in the middle.
    ///
    /// `offset` goes from the middle of the window to the middle of the dialog. A dialog starts
    /// with [`Near::dialog_offset`]. Dragged too far it stays at the edge; keep the offset of the
    /// result then, not the one that was asked for.
    pub fn dialog(
        &self,
        window: Rectangle<f64, Logical>,
        size: Size<f64, Logical>,
        offset: Point<f64, Logical>,
    ) -> Rectangle<f64, Logical> {
        let loc = window.loc + (window.size.to_point() - size.to_point()).downscale(2.) + offset;
        let keep = |loc: f64, len: f64, screen: f64| {
            let rest = DIALOG_REST.min(len).min(screen);
            loc.max(rest - len).min(screen - rest)
        };
        let loc = Point::from((
            keep(loc.x, size.w, self.size.w),
            keep(loc.y, size.h, self.size.h),
        ));
        Rectangle::new(self.round(loc), size)
    }

    /// Where a dialog opens if its window already has `open` others.
    pub fn dialog_offset(&self, open: usize) -> Point<f64, Logical> {
        let shift = self.edge * open as f64;
        Point::from((shift, shift))
    }

    /// Super+Left and Right: the home at the same height in the column `side`, seen from the
    /// home `from` of the thing in the middle. `lens` are the lengths of the left and the right
    /// column.
    ///
    /// Homes in `taken` belong to things in the middle. If it is one of them, it is the next free
    /// one below, or else above.
    pub fn across(&self, from: Home, side: Side, lens: [usize; 2], taken: &[Home]) -> Option<Home> {
        let len = |side| lens[side as usize];
        let height = |home: Home| {
            let cell = self.cell(home, len(home.side), false);
            cell.loc.y + cell.size.h / 2.
        };
        let homes = (0..len(side)).map(|index| Home { side, index });

        let away = |home: &Home| (height(*home) - height(from)).abs();
        let level = if side == from.side {
            from.index
        } else {
            homes
                .clone()
                .min_by(|a, b| away(a).total_cmp(&away(b)))?
                .index
        };

        let mut free = homes.filter(|home| !taken.contains(home));
        let above = free.clone().take_while(|home| home.index < level).last();
        free.find(|home| home.index >= level).or(above)
    }
}

/// Super+Up and Down: the next free home above or below in the same column, which has `len`
/// homes. For `taken` see [`Near::across`].
pub fn along(from: Home, down: bool, len: usize, taken: &[Home]) -> Option<Home> {
    let side = from.side;
    let free = |index: &usize| {
        !taken.contains(&Home {
            side,
            index: *index,
        })
    };
    let index = if down {
        (from.index.saturating_add(1)..len).find(free)
    } else {
        (0..from.index.min(len)).rev().find(free)
    }?;
    Some(Home { side, index })
}

/// The home of a new thing: the end of the shorter column.
pub fn next_home(left: usize, right: usize) -> Home {
    if left <= right {
        Home {
            side: Side::Left,
            index: left,
        }
    } else {
        Home {
            side: Side::Right,
            index: right,
        }
    }
}

/// The number of a home: 1 3 5 7 9 from top to bottom on the left, 2 4 6 8 on the right.
pub fn number(home: Home) -> Option<u8> {
    let first = match home.side {
        Side::Left => 1,
        Side::Right => 2,
    };
    (home.index < 5)
        .then(|| first + 2 * home.index as u8)
        .filter(|number| *number <= 9)
}

/// The home with this number, 1 to 9. Whether a thing lives there is another question.
pub fn numbered(number: u8) -> Option<Home> {
    let index = usize::from(number.checked_sub(1)?);
    let side = if index % 2 == 0 {
        Side::Left
    } else {
        Side::Right
    };
    (number <= 9).then_some(Home {
        side,
        index: index / 2,
    })
}

/// The side in a pair of the one that was in the middle first; the second stands on the other.
///
/// Each stands on the side of its home. If both homes are on one side, the first keeps the side
/// where it stands in a pair now, or else that of its home.
pub fn pair_side(first: Home, stands: Option<Side>, second: Home) -> Side {
    if first.side == second.side {
        stands.unwrap_or(first.side)
    } else {
        first.side
    }
}

/// All Flares from afar: a grid in reading order. The empty place for a new Flare is the last.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Far {
    size: Size<f64, Logical>,
    /// Flares in one row.
    pub columns: usize,
    /// The zoom at distance 1.
    pub zoom: f64,
    /// Corner of the first Flare.
    loc: Point<f64, Logical>,
}

impl Far {
    /// The grid for a screen with this many Flares, the empty one included, and with room above it
    /// for the shell.
    pub fn new(size: Size<f64, Logical>, flares: usize, top: f64) -> Self {
        let flares = flares.max(1);
        // Width and height of the grid at zoom 1, in screens.
        let extent = |columns: usize| {
            let steps = |count: usize, step: f64| (count - 1) as f64 * step + 1.;
            let w = steps(columns, FLARE_STEP.0);
            let h = steps(flares.div_ceil(columns), FLARE_STEP.1) + FLARE_NAME;
            (w, h)
        };
        let zoom = |columns| {
            let (w, h) = extent(columns);
            f64::min(0.92 / w, 0.88 / h)
        };
        let columns = (2..=flares).fold(1, |a, b| if zoom(b) > zoom(a) { b } else { a });

        let zoom = zoom(columns);
        let (w, h) = extent(columns);
        // Centred between the islands and the Line.
        let loc = Point::from((
            size.w * (1. - w * zoom) / 2.,
            (size.h * (1. - h * zoom) + top - LINE) / 2.,
        ));
        Self {
            size,
            columns,
            zoom,
            loc,
        }
    }

    /// The rectangle of a Flare. `world` goes from 0, all Flares, to 1, the world: the whole grid
    /// shrinks towards the middle of the screen.
    pub fn flare(&self, index: usize, world: f64) -> Rectangle<f64, Logical> {
        let col = (index % self.columns) as f64;
        let row = (index / self.columns) as f64;
        let step = Point::from((
            col * FLARE_STEP.0 * self.size.w,
            row * FLARE_STEP.1 * self.size.h,
        ));
        let loc = self.loc + step.upscale(self.zoom);

        let shrink = 1. + (WORLD_ZOOM / self.zoom - 1.) * world;
        let centre = self.size.to_point().downscale(2.);
        Rectangle::new(
            centre + (loc - centre).upscale(shrink),
            self.size.upscale(self.zoom * shrink),
        )
    }
}

/// The rectangle of a Flare from near, where all stand in one row. `steps` is its index minus the
/// index of the present one, a fraction while the row moves.
pub fn row(size: Size<f64, Logical>, steps: f64) -> Rectangle<f64, Logical> {
    Rectangle::new(Point::from((steps * FLARE_STEP.0 * size.w, 0.)), size)
}

/// The rectangle on the straight way from `near` at `p` = 0 to `far` at `p` = 1.
pub fn between(
    near: Rectangle<f64, Logical>,
    far: Rectangle<f64, Logical>,
    p: f64,
) -> Rectangle<f64, Logical> {
    let size = near.size.to_point() + (far.size.to_point() - near.size.to_point()).upscale(p);
    Rectangle::new(near.loc + (far.loc - near.loc).upscale(p), size.to_size())
}
