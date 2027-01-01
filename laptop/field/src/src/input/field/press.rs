//! While a button is held, the pointer stays with the window of the press. Smithay's own grab keeps
//! the place that this window had then and counts in points of the screen. In a window that is drawn
//! smaller, or moves to its place, a selection would run away from the pointer.

use smithay::desktop::Window;
use smithay::input::pointer::{
    AxisFrame, ButtonEvent, Focus, GestureHoldBeginEvent, GestureHoldEndEvent,
    GesturePinchBeginEvent, GesturePinchEndEvent, GesturePinchUpdateEvent, GestureSwipeBeginEvent,
    GestureSwipeEndEvent, GestureSwipeUpdateEvent, GrabStartData as PointerGrabStartData,
    MotionEvent, PointerGrab, PointerInnerHandle, RelativeMotionEvent,
};
use smithay::input::SeatHandler;
use smithay::utils::{Logical, Point, Serial};

use crate::layout::field::Place;
use crate::niri::{Niri, State};

struct PressGrab {
    start_data: PointerGrabStartData<State>,
    window: Window,
    /// Where the surface of the press begins in the window.
    surface: Point<f64, Logical>,
}

impl State {
    /// Runs after a button went to a program. Takes the place of the grab that Smithay made for it
    /// if the window is not drawn as large as it is.
    pub(in crate::input) fn hold_press(&mut self, serial: Serial) {
        let pointer = self.niri.seat.get_pointer().unwrap();
        if !pointer.has_grab(serial) {
            return;
        }
        let window = self.niri.pointer_contents.window.as_ref();
        let Some((start_data, (window, _))) = pointer.grab_start_data().zip(window) else {
            return;
        };
        let place = place(&self.niri, window).filter(|place| place.zoom != 1.);
        let Some((place, (_, loc))) = place.zip(start_data.focus.as_ref()) else {
            return;
        };
        let surface = inside(place, start_data.location) - (start_data.location - *loc);
        let grab = PressGrab {
            window: window.clone(),
            surface,
            start_data,
        };
        pointer.set_grab(self, grab, serial, Focus::Keep);
    }
}

/// Where a window is drawn, seen from the corner of all screens.
fn place(niri: &Niri, window: &Window) -> Option<Place> {
    niri.layout.monitors().find_map(|mon| {
        let mut flares = mon.workspaces_with_render_geo();
        let (mut place, geo) =
            flares.find_map(|(ws, geo)| Some((ws.field().drawn(window)?, geo)))?;
        let screen = niri.global_space.output_geometry(mon.output())?;
        place.rect.loc += geo.loc + screen.loc.to_f64();
        Some(place)
    })
}

/// The point of the window that is seen at `pos`.
fn inside(place: Place, pos: Point<f64, Logical>) -> Point<f64, Logical> {
    (pos - place.rect.loc).downscale(place.zoom)
}

impl PointerGrab<State> for PressGrab {
    fn motion(
        &mut self,
        data: &mut State,
        handle: &mut PointerInnerHandle<'_, State>,
        _focus: Option<(<State as SeatHandler>::PointerFocus, Point<f64, Logical>)>,
        event: &MotionEvent,
    ) {
        let mut focus = self.start_data.focus.clone();
        if let Some(((_, loc), place)) = focus.as_mut().zip(place(&data.niri, &self.window)) {
            *loc = event.location - (inside(place, event.location) - self.surface);
        }
        handle.motion(data, focus, event);
    }

    fn relative_motion(
        &mut self,
        data: &mut State,
        handle: &mut PointerInnerHandle<'_, State>,
        _focus: Option<(<State as SeatHandler>::PointerFocus, Point<f64, Logical>)>,
        event: &RelativeMotionEvent,
    ) {
        handle.relative_motion(data, self.start_data.focus.clone(), event);
    }

    fn button(
        &mut self,
        data: &mut State,
        handle: &mut PointerInnerHandle<'_, State>,
        event: &ButtonEvent,
    ) {
        handle.button(data, event);

        if handle.current_pressed().is_empty() {
            // No more buttons are pressed, release the grab.
            handle.unset_grab(self, data, event.serial, event.time, false);
        }
    }

    fn axis(
        &mut self,
        data: &mut State,
        handle: &mut PointerInnerHandle<'_, State>,
        details: AxisFrame,
    ) {
        handle.axis(data, details);
    }

    fn frame(&mut self, data: &mut State, handle: &mut PointerInnerHandle<'_, State>) {
        handle.frame(data);
    }

    fn gesture_swipe_begin(
        &mut self,
        data: &mut State,
        handle: &mut PointerInnerHandle<'_, State>,
        event: &GestureSwipeBeginEvent,
    ) {
        handle.gesture_swipe_begin(data, event);
    }

    fn gesture_swipe_update(
        &mut self,
        data: &mut State,
        handle: &mut PointerInnerHandle<'_, State>,
        event: &GestureSwipeUpdateEvent,
    ) {
        handle.gesture_swipe_update(data, event);
    }

    fn gesture_swipe_end(
        &mut self,
        data: &mut State,
        handle: &mut PointerInnerHandle<'_, State>,
        event: &GestureSwipeEndEvent,
    ) {
        handle.gesture_swipe_end(data, event);
    }

    fn gesture_pinch_begin(
        &mut self,
        data: &mut State,
        handle: &mut PointerInnerHandle<'_, State>,
        event: &GesturePinchBeginEvent,
    ) {
        handle.gesture_pinch_begin(data, event);
    }

    fn gesture_pinch_update(
        &mut self,
        data: &mut State,
        handle: &mut PointerInnerHandle<'_, State>,
        event: &GesturePinchUpdateEvent,
    ) {
        handle.gesture_pinch_update(data, event);
    }

    fn gesture_pinch_end(
        &mut self,
        data: &mut State,
        handle: &mut PointerInnerHandle<'_, State>,
        event: &GesturePinchEndEvent,
    ) {
        handle.gesture_pinch_end(data, event);
    }

    fn gesture_hold_begin(
        &mut self,
        data: &mut State,
        handle: &mut PointerInnerHandle<'_, State>,
        event: &GestureHoldBeginEvent,
    ) {
        handle.gesture_hold_begin(data, event);
    }

    fn gesture_hold_end(
        &mut self,
        data: &mut State,
        handle: &mut PointerInnerHandle<'_, State>,
        event: &GestureHoldEndEvent,
    ) {
        handle.gesture_hold_end(data, event);
    }

    fn start_data(&self) -> &PointerGrabStartData<State> {
        &self.start_data
    }

    fn unset(&mut self, _data: &mut State) {}
}
