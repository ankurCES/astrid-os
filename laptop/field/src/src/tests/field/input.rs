//! A keyboard, a mouse and a touchpad for tests, modelled on niri's virtual pointer. For the
//! engine these events are real ones: a person made them.

use std::path::PathBuf;

use smithay::backend::input::*;
use smithay::output::Output;
use smithay::utils::{Logical, Point};

use crate::input::backend_ext::NiriInputDevice;
use crate::niri::State;
use crate::tests::fixture::Fixture;

/// The numbers of the keys and buttons in Linux.
pub const ESCAPE: u32 = 1;
pub const ONE: u32 = 2;
pub const TAB: u32 = 15;
pub const W: u32 = 17;
pub const R: u32 = 19;
pub const O: u32 = 24;
pub const ENTER: u32 = 28;
pub const CTRL: u32 = 29;
pub const A: u32 = 30;
pub const F: u32 = 33;
pub const GRAVE: u32 = 41;
pub const SHIFT: u32 = 42;
pub const Z: u32 = 44;
pub const N: u32 = 49;
pub const SPACE: u32 = 57;
pub const F2: u32 = 60;
pub const UP: u32 = 103;
pub const PAGE_UP: u32 = 104;
pub const LEFT: u32 = 105;
pub const RIGHT: u32 = 106;
pub const DOWN: u32 = 108;
pub const PAGE_DOWN: u32 = 109;
pub const DELETE: u32 = 111;
pub const SUPER: u32 = 125;
pub const BUTTON_LEFT: u32 = 0x110;
pub const BUTTON_RIGHT: u32 = 0x111;
pub const BUTTON_MIDDLE: u32 = 0x112;

/// Whose hand it is: `REAL` is that of the person. The other one is a program, or somebody who works
/// from outside.
pub struct Whose<const REAL: bool>;

#[derive(Clone, Debug, Hash, Eq, PartialEq)]
pub struct Tool<const REAL: bool>(&'static str);

/// One event of any kind. Only what belongs to its kind means something.
#[derive(Clone, Copy)]
pub struct Hand {
    code: u32,
    is_down: bool,
    at: Point<f64, Logical>,
    source: AxisSource,
    fingers: u32,
    scale: f64,
    is_cancelled: bool,
}

impl<const REAL: bool> Device for Tool<REAL> {
    fn id(&self) -> String {
        String::from(self.0)
    }
    fn name(&self) -> String {
        String::from("test")
    }
    fn has_capability(&self, _: DeviceCapability) -> bool {
        true
    }
    fn usb_id(&self) -> Option<(u32, u32)> {
        None
    }
    fn syspath(&self) -> Option<PathBuf> {
        None
    }
}

impl<const REAL: bool> NiriInputDevice for Tool<REAL> {
    const IS_REAL: bool = REAL;

    fn output(&self, _: &State) -> Option<Output> {
        None
    }
}

impl<const REAL: bool> Event<Whose<REAL>> for Hand {
    fn time(&self) -> InputTime {
        InputTime::now()
    }
    fn device(&self) -> Tool<REAL> {
        Tool("test")
    }
}

impl<const REAL: bool> KeyboardKeyEvent<Whose<REAL>> for Hand {
    fn key_code(&self) -> Keycode {
        Keycode::new(self.code + 8)
    }
    fn state(&self) -> KeyState {
        if self.is_down {
            KeyState::Pressed
        } else {
            KeyState::Released
        }
    }
    fn count(&self) -> u32 {
        1
    }
}

impl<const REAL: bool> PointerButtonEvent<Whose<REAL>> for Hand {
    fn button_code(&self) -> u32 {
        self.code
    }
    fn state(&self) -> ButtonState {
        if self.is_down {
            ButtonState::Pressed
        } else {
            ButtonState::Released
        }
    }
}

impl<const REAL: bool> PointerMotionAbsoluteEvent<Whose<REAL>> for Hand {}
impl<const REAL: bool> AbsolutePositionEvent<Whose<REAL>> for Hand {
    fn x(&self) -> f64 {
        self.at.x
    }
    fn y(&self) -> f64 {
        self.at.y
    }
    fn x_transformed(&self, _: i32) -> f64 {
        self.at.x
    }
    fn y_transformed(&self, _: i32) -> f64 {
        self.at.y
    }
}

impl<const REAL: bool> PointerAxisEvent<Whose<REAL>> for Hand {
    fn amount(&self, axis: Axis) -> Option<f64> {
        Some(match axis {
            Axis::Horizontal => self.at.x,
            Axis::Vertical => self.at.y,
        })
    }
    fn amount_v120(&self, axis: Axis) -> Option<f64> {
        let steps = PointerAxisEvent::<Whose<REAL>>::amount(self, axis)? / 15. * 120.;
        (self.source == AxisSource::Wheel).then_some(steps)
    }
    fn source(&self) -> AxisSource {
        self.source
    }
    fn relative_direction(&self, _: Axis) -> AxisRelativeDirection {
        AxisRelativeDirection::Identical
    }
}

impl<const REAL: bool> GestureBeginEvent<Whose<REAL>> for Hand {
    fn fingers(&self) -> u32 {
        self.fingers
    }
}
impl<const REAL: bool> GestureSwipeBeginEvent<Whose<REAL>> for Hand {}
impl<const REAL: bool> GestureSwipeUpdateEvent<Whose<REAL>> for Hand {
    fn delta_x(&self) -> f64 {
        self.at.x
    }
    fn delta_y(&self) -> f64 {
        self.at.y
    }
}
impl<const REAL: bool> GestureEndEvent<Whose<REAL>> for Hand {
    fn cancelled(&self) -> bool {
        self.is_cancelled
    }
}
impl<const REAL: bool> GestureSwipeEndEvent<Whose<REAL>> for Hand {}
impl<const REAL: bool> GesturePinchBeginEvent<Whose<REAL>> for Hand {}
impl<const REAL: bool> GesturePinchUpdateEvent<Whose<REAL>> for Hand {
    fn delta_x(&self) -> f64 {
        0.
    }
    fn delta_y(&self) -> f64 {
        0.
    }
    fn scale(&self) -> f64 {
        self.scale
    }
    fn rotation(&self) -> f64 {
        0.
    }
}
impl<const REAL: bool> GesturePinchEndEvent<Whose<REAL>> for Hand {}

impl<const REAL: bool> InputBackend for Whose<REAL> {
    type Device = Tool<REAL>;
    type KeyboardKeyEvent = Hand;
    type PointerAxisEvent = Hand;
    type PointerButtonEvent = Hand;
    type PointerMotionEvent = UnusedEvent;
    type PointerMotionAbsoluteEvent = Hand;
    type GestureSwipeBeginEvent = Hand;
    type GestureSwipeUpdateEvent = Hand;
    type GestureSwipeEndEvent = Hand;
    type GesturePinchBeginEvent = Hand;
    type GesturePinchUpdateEvent = Hand;
    type GesturePinchEndEvent = Hand;
    type GestureHoldBeginEvent = UnusedEvent;
    type GestureHoldEndEvent = UnusedEvent;
    type TouchDownEvent = UnusedEvent;
    type TouchUpEvent = UnusedEvent;
    type TouchMotionEvent = UnusedEvent;
    type TouchCancelEvent = UnusedEvent;
    type TouchFrameEvent = UnusedEvent;
    type TabletToolAxisEvent = UnusedEvent;
    type TabletToolProximityEvent = UnusedEvent;
    type TabletToolTipEvent = UnusedEvent;
    type TabletToolButtonEvent = UnusedEvent;
    type TabletPadButtonEvent = UnusedEvent;
    type TabletPadRingEvent = UnusedEvent;
    type TabletPadStripEvent = UnusedEvent;
    type SwitchToggleEvent = UnusedEvent;
    type SpecialEvent = UnusedEvent;
}

const NOTHING: Hand = Hand {
    code: 0,
    is_down: false,
    at: Point::new(0., 0.),
    source: AxisSource::Wheel,
    fingers: 0,
    scale: 1.,
    is_cancelled: false,
};

/// Each of these is one event, without a refresh after it.
impl Fixture {
    fn hand(&mut self, event: InputEvent<Whose<true>>) {
        self.niri_state().process_input_event(event);
    }

    pub fn unplug(&mut self, device: &'static str) {
        let device = Tool(device);
        self.hand(InputEvent::DeviceRemoved { device });
    }

    pub fn key(&mut self, code: u32, is_down: bool) {
        let event = Hand {
            code,
            is_down,
            ..NOTHING
        };
        self.hand(InputEvent::Keyboard { event });
    }

    /// The same key, and no person has pressed it.
    pub fn others_key(&mut self, code: u32, is_down: bool) {
        let event = Hand {
            code,
            is_down,
            ..NOTHING
        };
        let event = InputEvent::<Whose<false>>::Keyboard { event };
        self.niri_state().process_input_event(event);
    }

    /// Presses these keys one after the other and lets them go again.
    pub fn press(&mut self, codes: &[u32]) {
        for code in codes {
            self.key(*code, true);
        }
        for code in codes.iter().rev() {
            self.key(*code, false);
        }
        self.niri_state().refresh_and_flush_clients();
    }

    pub fn point_at(&mut self, x: f64, y: f64) {
        let at = Point::from((x, y));
        let event = Hand { at, ..NOTHING };
        self.hand(InputEvent::PointerMotionAbsolute { event });
        self.niri_state().refresh_and_flush_clients();
    }

    pub fn button(&mut self, code: u32, is_down: bool) {
        let event = Hand {
            code,
            is_down,
            ..NOTHING
        };
        self.hand(InputEvent::PointerButton { event });
        self.niri_state().refresh_and_flush_clients();
    }

    pub fn scroll(&mut self, source: AxisSource, x: f64, y: f64) {
        let at = Point::from((x, y));
        let event = Hand {
            at,
            source,
            ..NOTHING
        };
        self.hand(InputEvent::PointerAxis { event });
        self.niri_state().refresh_and_flush_clients();
    }

    pub fn swipe(&mut self, fingers: u32, x: f64, y: f64) {
        let at = Point::from((x, y));
        let event = Hand {
            at,
            fingers,
            ..NOTHING
        };
        self.hand(InputEvent::GestureSwipeBegin { event });
        for _ in 0..10 {
            self.hand(InputEvent::GestureSwipeUpdate { event });
        }
        self.hand(InputEvent::GestureSwipeEnd { event });
        self.niri_state().refresh_and_flush_clients();
    }

    /// Fingers come together or go apart until their distance is `scale` times that of the
    /// beginning.
    pub fn pinch(&mut self, fingers: u32, scale: f64, is_cancelled: bool) {
        self.pinch_to(fingers, scale);
        self.lift(is_cancelled);
    }

    /// The fingers of a pinch leave the glass.
    pub fn lift(&mut self, is_cancelled: bool) {
        let event = Hand {
            is_cancelled,
            ..NOTHING
        };
        self.hand(InputEvent::GesturePinchEnd { event });
        self.niri_state().refresh_and_flush_clients();
    }

    /// The same, and the fingers stay on the glass.
    pub fn pinch_to(&mut self, fingers: u32, scale: f64) {
        let event = Hand { fingers, ..NOTHING };
        self.hand(InputEvent::GesturePinchBegin { event });
        for step in 1..=10 {
            let scale = scale.powf(f64::from(step) / 10.);
            std::thread::sleep(std::time::Duration::from_millis(10));
            let event = Hand { scale, ..NOTHING };
            self.hand(InputEvent::GesturePinchUpdate { event });
        }
        self.niri_state().refresh_and_flush_clients();
    }
}
