//! Astrid's hand: the one window in which she may click and type, with a gold frame around it.
//!
//! The person always wins. Whatever a real device says ends her hold in the same event, and without
//! a hold her pointer and her keys are refused. Nothing here waits for a program, so it also works
//! while the shell or Astrid's core hangs.

use std::collections::HashSet;
use std::os::unix::process::CommandExt as _;
use std::process::{Command, Stdio};
use std::thread;
use std::time::{Duration, Instant};

use calloop::ping::make_ping;
use calloop::timer::{TimeoutAction, Timer};
use calloop::RegistrationToken;
use niri_ipc::field::What;
use smithay::backend::input::{
    ButtonState, Event as _, InputEvent, InputTime, KeyState, KeyboardKeyEvent as _, Keycode,
    PointerButtonEvent as _,
};
use smithay::desktop::Window;
use smithay::input::keyboard::Keysym;
use smithay::input::pointer::ButtonEvent;
use smithay::reexports::wayland_protocols_misc::zwp_input_method_v2::server::zwp_input_method_v2::ZwpInputMethodV2;
use smithay::reexports::wayland_server::protocol::wl_keyboard;
use smithay::reexports::wayland_server::protocol::wl_surface::WlSurface;
use smithay::reexports::wayland_server::{Client, Resource as _};
use smithay::utils::SERIAL_COUNTER;
use smithay::wayland::virtual_keyboard::{
    VirtualKeyboardBackend, VirtualKeyboardDevice, VirtualKeyboardKeyEvent,
    VirtualKeyboardSpecialEvent,
};
use smithay::wayland::virtual_pointer::{VirtualPointerBackend, VirtualPointerButtonEvent};

use crate::animation::{Animation, Curve};
use crate::input::backend_ext::NiriInputBackend as InputBackend;
use crate::niri::{KeyboardFocus, State};
use crate::utils::signals::unblock_all;
use crate::utils::spawning::restore_nofile_rlimit;

/// She gets a window only when the person has done nothing for so long.
pub(super) const PAUSE: Duration = Duration::from_secs(2);

/// A key, a button or a finger that seems to be down for so long is not: a computer that sleeps or
/// changes to a text console swallows the moment when it is let go.
pub(super) const LOST: Duration = Duration::from_secs(60);

/// Her hold ends when nothing came from her for so long. Nobody can hold for ever, and the frame
/// does not stay when she is done.
const LEASE: Duration = Duration::from_secs(10);

/// The key at the upper left, whatever the layout says. The frame starts to fade after the first
/// time, and she is stopped after the second one.
const ESCAPE: u32 = 9;
const FADE_AFTER: Duration = Duration::from_millis(300);
const FADE: Duration = Duration::from_millis(700);

#[derive(Default)]
pub(super) struct Hand {
    held: Option<Held>,
    /// The person has stopped her: every hold is refused.
    stopped: bool,
    /// Tells when everything of hers outside has ended.
    halted: Option<RegistrationToken>,
    /// When the person did something last, and the real buttons that are down.
    touched: Option<Instant>,
    pub(super) buttons: HashSet<u32>,
    /// Whether the present event has ended a hold.
    has_ended: bool,
    /// What she holds down in a program.
    her_buttons: HashSet<u32>,
    her_keys: Vec<(WlSurface, u32)>,
    /// The button that she lets go to drop what she carries.
    drop: Option<VirtualPointerButtonEvent>,
    escape: Option<Escape>,
}

struct Held {
    /// The window she asked for, and the thing it belongs to. Its dialogs are hers too.
    window: Window,
    thing: Window,
    last: Instant,
    lease: RegistrationToken,
}

/// Escape is held.
struct Escape {
    timer: RegistrationToken,
    /// What the frame is around meanwhile.
    thing: Option<Window>,
    fade: Option<Animation>,
}

impl State {
    pub(super) fn do_hand(&mut self, what: What, id: Option<u64>) {
        match what {
            What::Hold => self.hold(id),
            What::LetGo => self.let_go(),
            _ => self.stop(),
        }
    }

    /// The window that she holds, and whether she is stopped.
    pub fn hand(&self) -> (Option<u64>, bool) {
        let hand = &self.niri.field.input.hand;
        let held = hand.held.as_ref().and_then(|held| {
            let mut windows = self.niri.layout.windows();
            windows.find(|(_, mapped)| mapped.window == held.window)
        });
        (held.map(|(_, mapped)| mapped.id().get()), hand.stopped)
    }

    pub(super) fn has_hand(&self) -> bool {
        self.niri.config.borrow().layout.field.is_some()
    }

    pub(super) fn thing_of(&self, window: &Window) -> Option<Window> {
        let mut flares = self.niri.layout.workspaces().map(|(_, _, ws)| ws);
        let ws = flares.find(|ws| ws.has_window(window))?;
        Some(ws.field().thing(window))
    }

    fn is_hers(&self, window: &Window) -> bool {
        let held = self.niri.field.input.hand.held.as_ref();
        held.is_some_and(|held| self.thing_of(window).as_ref() == Some(&held.thing))
    }

    /// Something came from her, so the hold goes on.
    fn renew(&mut self) {
        if let Some(held) = &mut self.niri.field.input.hand.held {
            held.last = Instant::now();
        }
    }

    /// As if the person had done nothing for as long as she has to wait.
    #[cfg(test)]
    pub fn pause(&mut self) {
        let long_ago = Instant::now().checked_sub(PAUSE);
        self.niri.field.input.hand.touched = long_ago;
        self.niri.field.input.guests.person = long_ago;
    }

    /// What the person has thrown away stays out of sight.
    pub(super) fn is_thrown_away(&self, window: &Window) -> bool {
        let mut flares = self.niri.layout.workspaces();
        flares.any(|(mon, _, ws)| {
            mon.is_some_and(|mon| mon.is_deleted(ws.id())) && ws.has_window(window)
        })
    }

    /// Brings a window into the middle and gives it to her, unless the person is busy.
    fn hold(&mut self, id: Option<u64>) {
        let Some(window) = self.field_window(id) else {
            return;
        };
        let Some(thing) = self.thing_of(&window) else {
            return;
        };
        // Somebody works here from outside, who is the person too.
        if self.is_thrown_away(&window) || self.has_guest() {
            return;
        }
        // Somebody who writes in the Line or takes a picture of the screen may think for a while.
        let focus = &self.niri.keyboard_focus;
        if !matches!(
            focus,
            KeyboardFocus::Layout { .. } | KeyboardFocus::Overview
        ) {
            return;
        }
        let keyboard = self.niri.seat.get_keyboard().unwrap();
        let hand = &self.niri.field.input.hand;
        let is_down = !hand.buttons.is_empty()
            || !keyboard.pressed_keys().is_empty()
            || self.niri.layout.is_in_fingers();
        let pause = if is_down { LOST } else { PAUSE };
        if hand.stopped || hand.touched.is_some_and(|last| last.elapsed() < pause) {
            return;
        }

        let lease = match self.niri.field.input.hand.held.take() {
            Some(held) => {
                if held.thing != thing {
                    self.lift();
                }
                held.lease
            }
            None => {
                let timer = Timer::from_duration(LEASE);
                let lease = self.niri.event_loop.insert_source(timer, |_, _, state| {
                    let held = state.niri.field.input.hand.held.as_ref();
                    let left = held.map(|held| LEASE.saturating_sub(held.last.elapsed()));
                    if let Some(left) = left.filter(|left| !left.is_zero()) {
                        return TimeoutAction::ToDuration(left);
                    }
                    state.let_go();
                    TimeoutAction::Drop
                });
                // Without an end there is no hold.
                let Ok(lease) = lease else {
                    return;
                };
                lease
            }
        };
        self.niri.field.input.hand.held = Some(Held {
            window: window.clone(),
            thing,
            last: Instant::now(),
            lease,
        });
        self.niri.layout.close_overview();
        // If her window has the keys, or a dialog of it, they stay there.
        let keys = self.niri.layout.focus().map(|x| x.window.clone());
        if !keys.is_some_and(|keys| self.is_hers(&keys)) {
            self.focus_window(&window);
        }
    }

    /// Her hold ends, whatever she is doing.
    pub(super) fn let_go(&mut self) {
        let Some(held) = self.niri.field.input.hand.held.take() else {
            return;
        };
        self.niri.event_loop.remove(held.lease);
        self.lift();
        let field = self.niri.config.borrow().layout.field.clone();
        if let Some(field) = field {
            self.spawner.spawn(vec![field.let_go], None);
        }
        self.niri.queue_redraw_all();
    }

    /// Lets go of what she holds down. The program would wait for that for ever.
    fn lift(&mut self) {
        self.lift_buttons();
        self.lift_keys();
    }

    fn lift_buttons(&mut self) {
        let buttons = std::mem::take(&mut self.niri.field.input.hand.her_buttons);
        self.release_buttons(buttons.into_iter().collect());
    }

    /// What is dragged to another window is not dropped there.
    pub(super) fn release_buttons(&mut self, buttons: Vec<u32>) {
        if !buttons.is_empty() {
            let pointer = self.niri.seat.get_pointer().unwrap();
            let time = InputTime::now();
            if pointer.with_grab(|_, grab| Self::grab_can_be_cancelled_with_esc(grab)) == Some(true)
            {
                pointer.unset_grab(self, SERIAL_COUNTER.next_serial(), time);
            }
            for button in buttons {
                let event = ButtonEvent {
                    button,
                    state: ButtonState::Released,
                    serial: SERIAL_COUNTER.next_serial(),
                    time,
                };
                pointer.button(self, &event);
            }
            pointer.frame(self);
        }
    }

    fn lift_keys(&mut self) {
        let keyboard = self.niri.seat.get_keyboard().unwrap();
        let time = InputTime::now().millis();
        let focus = keyboard.current_focus();
        for (surface, key) in std::mem::take(&mut self.niri.field.input.hand.her_keys) {
            // A program without the keyboard has let go of all keys by itself.
            let client = surface.client().filter(|_| focus == Some(surface));
            for keyboard in client.iter().flat_map(|x| keyboard.client_keyboards(x)) {
                let serial = SERIAL_COUNTER.next_serial().into();
                keyboard.key(serial, time, key, wl_keyboard::KeyState::Released);
            }
        }
        self.restore_configured_keymap();
        // Her Ctrl is gone too, or the next click of the person would be one with Ctrl.
        keyboard.advertise_modifier_state(self);
    }

    /// Escape was held for a second: nobody works here from outside, nobody sees anything any more,
    /// also behind the lock, root puts out whoever is in, and she stops. In this order, and without
    /// waiting for anything.
    fn everybody_out(&mut self) {
        self.shut_out();
        self.niri.end_shared();
        self.niri.field.tell_root();
        self.stop();
    }

    /// Ends her hold and refuses every new one until everything of hers outside has ended as well.
    fn stop(&mut self) {
        self.let_go();
        let field = self.niri.config.borrow().layout.field.clone();
        // At the sign-in there is no Astrid.
        let Some(field) = field else {
            return;
        };
        self.niri.field.input.hand.stopped = true;
        // Only the last stop counts.
        if let Some(last) = self.niri.field.input.hand.halted.take() {
            self.niri.event_loop.remove(last);
        }
        self.niri.queue_redraw_all();

        // No word over the socket can do this, because it could come from her: she may work again
        // only when this very process has ended well.
        let halted = make_ping().and_then(|(halted, source)| {
            let ended = |(), _: &mut (), state: &mut State| {
                state.niri.field.input.hand.stopped = false;
            };
            let source = self.niri.event_loop.insert_source(source, ended);
            let source = source.map_err(|err| err.error)?;
            self.niri.field.input.hand.halted = Some(source);
            Ok(halted)
        });
        let halted = match halted {
            Ok(halted) => halted,
            Err(err) => {
                warn!("Astrid stays stopped: {err:?}");
                return;
            }
        };
        let mut halt = Command::new(&field.halt);
        halt.stdin(Stdio::null()).env_remove("NOTIFY_SOCKET");
        unsafe {
            halt.pre_exec(|| {
                restore_nofile_rlimit();
                unblock_all()
            });
        }
        let res = thread::Builder::new()
            .name("Halt".to_owned())
            .spawn(move || match halt.status() {
                Ok(status) if status.success() => halted.ping(),
                res => warn!("Astrid stays stopped, {} says {res:?}", field.halt),
            });
        if let Err(err) = res {
            warn!("Astrid stays stopped: {err:?}");
        }
    }

    /// Runs before every event, and says whether it may do anything.
    pub(super) fn is_hand_allowed<I: InputBackend>(&mut self, event: &InputEvent<I>) -> bool {
        self.niri.field.input.hand.has_ended = false;
        // Without the field as well: at the sign-in Escape puts everybody out too.
        if self.niri.field.input.is_real {
            // The key that stops somebody who types is for nobody. At the lock it is the first
            // letter of the password.
            let had_keys = self.makes_way(event) && self.niri.is_open();
            self.touched(event);
            self.niri.field.input.hand.has_ended |= had_keys;
            return true;
        }
        if !self.has_hand() {
            return true;
        }

        let is_allowed = match event {
            InputEvent::PointerMotion { .. } | InputEvent::PointerMotionAbsolute { .. } => {
                self.niri.field.input.hand.held.is_some()
            }
            InputEvent::PointerButton { event } => {
                let button = event.button_code();
                if event.state() == ButtonState::Released {
                    return self.niri.field.input.hand.her_buttons.remove(&button);
                }
                let may_press = self.is_pointer_hers();
                if may_press {
                    self.niri.field.input.hand.her_buttons.insert(button);
                }
                may_press
            }
            InputEvent::PointerAxis { .. } => self.is_pointer_hers(),
            _ => false,
        };
        if is_allowed {
            self.renew();
        }
        is_allowed
    }

    /// Whether the pointer is on her window. It may not press anywhere else: a question to the
    /// person, for example, is only for the person.
    fn is_pointer_hers(&self) -> bool {
        let pointer = self.niri.seat.get_pointer().unwrap();
        let under = self.niri.contents_under(pointer.current_location());
        under
            .window
            .is_some_and(|(window, _)| self.is_hers(&window))
    }

    /// A real device says something.
    fn touched<I: InputBackend>(&mut self, event: &InputEvent<I>) {
        if let InputEvent::Keyboard { event } = event {
            let is_down = event.state() == KeyState::Pressed;
            if self.niri.field.input.is_talk(event.key_code(), is_down) {
                return;
            }
        }
        let hand = &mut self.niri.field.input.hand;
        match event {
            InputEvent::DeviceAdded { .. }
            | InputEvent::DeviceRemoved { .. }
            | InputEvent::SwitchToggle { .. }
            | InputEvent::Special(_) => return,
            InputEvent::PointerButton { event } => {
                let button = event.button_code();
                match event.state() {
                    ButtonState::Pressed => hand.buttons.insert(button),
                    ButtonState::Released => hand.buttons.remove(&button),
                };
            }
            _ => (),
        }
        hand.touched = Some(Instant::now());
        let thing = hand.held.as_ref().map(|held| held.thing.clone());
        hand.has_ended = thing.is_some();
        self.let_go();

        if let InputEvent::Keyboard { event } = event {
            if event.key_code().raw() == ESCAPE {
                self.end_escape();
                // Super+Escape only stops Astrid, however long it is held. Whose Super it is
                // counts, or a guest could take this key from the person. With a button down, Super
                // is there to drag.
                let input = &self.niri.field.input;
                let is_free = input.hand.buttons.is_empty();
                let is_word = input.is_super_down && input.is_super_real && is_free;
                if event.state() == KeyState::Pressed && !is_word {
                    self.begin_escape(thing);
                }
            }
        }
    }

    /// If this ended a hold, the frame stays until Escape is let go or has done its work.
    fn begin_escape(&mut self, thing: Option<Window>) {
        let timer = Timer::from_duration(FADE_AFTER);
        let timer = self.niri.event_loop.insert_source(timer, |_, _, state| {
            let clock = state.niri.clock.clone();
            let layout = &state.niri.layout;
            let keys = layout.focus().and_then(|x| state.thing_of(&x.window));
            let Some(escape) = &mut state.niri.field.input.hand.escape else {
                return TimeoutAction::Drop;
            };
            if escape.fade.is_some() {
                state.end_escape();
                state.everybody_out();
                return TimeoutAction::Drop;
            }
            // Also without a hold one shall see that this key does something.
            escape.thing = escape.thing.take().or(keys);
            let ms = FADE.as_millis() as u64;
            escape.fade = Some(Animation::ease(clock, 1., 0., 0., ms, Curve::Linear));
            state.niri.queue_redraw_all();
            TimeoutAction::ToDuration(FADE)
        });
        match timer {
            Ok(timer) => {
                let fade = None;
                self.niri.field.input.hand.escape = Some(Escape { timer, thing, fade });
            }
            // Better at once than not at all.
            Err(_) => self.everybody_out(),
        }
    }

    fn end_escape(&mut self) {
        if let Some(escape) = self.niri.field.input.hand.escape.take() {
            self.niri.event_loop.remove(escape.timer);
            self.niri.queue_redraw_all();
        }
    }

    /// The key that ended a hold is not for her window, and one with Super is not for the lock:
    /// niri hands on a shortcut that does nothing there, as a letter of the password. A key that
    /// only changes others gets through, or the next letter would come without its Shift.
    pub(in crate::input) fn is_key_swallowed(
        &mut self,
        key: Keycode,
        sym: Keysym,
        pressed: bool,
    ) -> bool {
        let input = &self.niri.field.input;
        let is_for_nobody = self.niri.is_lock_alone() && input.is_super_down;
        let is_swallowed =
            (input.hand.has_ended || is_for_nobody) && pressed && !sym.is_modifier_key();
        if is_swallowed {
            self.niri.suppressed_keys.insert(key);
        }
        is_swallowed
    }

    /// Runs after each refresh: she keeps a window only as long as it has the keys and one can see
    /// it.
    pub(super) fn refresh_hand(&mut self) {
        if let Some(held) = &self.niri.field.input.hand.held {
            let thing = self.thing_of(&held.window);
            if let Some(held) = &mut self.niri.field.input.hand.held {
                match thing {
                    Some(thing) => held.thing = thing,
                    // A dialog has closed. She still has its window.
                    None => held.window = held.thing.clone(),
                }
            }
            // From afar, while a question is open or the screen is locked it has no keys either.
            let is_window = matches!(self.niri.keyboard_focus, KeyboardFocus::Layout { .. });
            let focus = self.niri.layout.focus().filter(|_| is_window);
            if !focus.is_some_and(|x| self.is_hers(&x.window)) {
                self.let_go();
            }
        }

        let guest = self.guest_thing();
        let hand = &self.niri.field.input.hand;
        let frame = match (&hand.held, &hand.escape) {
            (Some(held), _) => Some((held.thing.clone(), None)),
            (None, Some(escape)) if guest.is_none() || escape.fade.is_some() => {
                escape.thing.clone().map(|x| (x, escape.fade.clone()))
            }
            _ => guest.map(|thing| (thing, None)),
        };
        for ws in self.niri.layout.workspaces_mut() {
            ws.field_mut().set_hand(frame.clone());
        }
    }

    /// The keyboard of a program. For niri it is one like any other. Here nothing of it comes where
    /// the keys of the person come: not to the shortcuts, not to what is known to be down, and it
    /// ends no hold. What it may do goes straight to the program that has the keys. Returns what is
    /// left for niri.
    pub fn her_keyboard(
        &mut self,
        event: InputEvent<VirtualKeyboardBackend>,
    ) -> Option<InputEvent<VirtualKeyboardBackend>> {
        let device = match &event {
            _ if !self.has_hand() => return Some(event),
            InputEvent::Keyboard { event } => event.device(),
            InputEvent::Special(VirtualKeyboardSpecialEvent::Modifiers { device, .. }) => {
                device.clone()
            }
            InputEvent::DeviceRemoved { .. } => {
                // The program that typed is gone, perhaps in the middle of a letter.
                self.lift_keys();
                return Some(event);
            }
            _ => return Some(event),
        };
        if !self.may_type(&event, &device) {
            return None;
        }
        self.activate_virtual_keyboard_keymap(&device);
        let keyboard = self.niri.seat.get_keyboard().unwrap();
        let client = keyboard.current_focus()?.client()?;
        for keyboard in keyboard.client_keyboards(&client) {
            let serial = SERIAL_COUNTER.next_serial().into();
            match &event {
                InputEvent::Keyboard { event } => {
                    let (time, key) = (event.time().millis(), number(event));
                    keyboard.key(serial, time, key, event.state().into());
                }
                InputEvent::Special(VirtualKeyboardSpecialEvent::Modifiers {
                    mods_depressed: down,
                    mods_latched: latched,
                    mods_locked: locked,
                    group,
                    ..
                }) => keyboard.modifiers(serial, *down, *latched, *locked, *group),
                _ => (),
            }
        }
        None
    }

    /// Whether a virtual keyboard may do this. An input method has one too: it hands on what the
    /// person types. Behind the lock it hears nothing, so there it has nothing to hand on.
    fn may_type(
        &mut self,
        event: &InputEvent<VirtualKeyboardBackend>,
        device: &VirtualKeyboardDevice,
    ) -> bool {
        let client = device.client();
        let is_method = client.is_some_and(|client| self.is_input_method(&client));
        let is_method = is_method && self.niri.is_open();
        let window = match &self.niri.keyboard_focus {
            KeyboardFocus::Layout { surface } => surface.as_ref(),
            _ => None,
        };
        let window = window.and_then(|x| self.niri.layout.find_window_and_output(x));
        let is_hers = window.is_some_and(|(mapped, _)| self.is_hers(&mapped.window));
        if let InputEvent::Keyboard { event } = event {
            let key = number(event);
            let focus = self.niri.seat.get_keyboard().unwrap().current_focus();
            let down = focus.map(|focus| (focus, key));
            let keys = &mut self.niri.field.input.hand.her_keys;
            if event.state() == KeyState::Released {
                let is_down = down.is_some_and(|down| keys.contains(&down));
                keys.retain(|(_, down)| *down != key);
                return is_down || is_method;
            }
            keys.extend(down.filter(|_| is_hers || is_method));
        }
        if is_hers && !is_method {
            self.renew();
        }
        is_hers || is_method
    }

    /// The pointer of a program. When one is gone, Smithay first lets go of its buttons and then
    /// says so. What it carried must not be dropped then, so a drop waits for what comes next.
    pub fn her_pointer(&mut self, event: InputEvent<VirtualPointerBackend>) {
        let last = self.niri.field.input.hand.drop.take();
        match (&event, last) {
            (InputEvent::DeviceRemoved { device }, Some(last)) if last.device() == *device => {
                self.lift_buttons();
            }
            (_, Some(event)) => self
                .process_input_event::<VirtualPointerBackend>(InputEvent::PointerButton { event }),
            _ => (),
        }
        let pointer = self.niri.seat.get_pointer().unwrap();
        let carries = || pointer.with_grab(|_, grab| Self::is_dnd_grab(grab.as_any()));
        match event {
            InputEvent::PointerButton { event }
                if event.state() == ButtonState::Released
                    && self.has_hand()
                    && carries() == Some(true) =>
            {
                self.niri.field.input.hand.drop = Some(event);
                self.niri.event_loop.insert_idle(|state| {
                    if let Some(event) = state.niri.field.input.hand.drop.take() {
                        state.process_input_event::<VirtualPointerBackend>(
                            InputEvent::PointerButton { event },
                        );
                    }
                });
            }
            event => self.process_input_event(event),
        }
    }

    fn is_input_method(&self, client: &Client) -> bool {
        let mut is_one = false;
        let objects = self.niri.display_handle.backend_handle();
        let _ = objects.with_all_objects_for(client.id(), |object| {
            is_one |= object.interface().name == ZwpInputMethodV2::interface().name;
        });
        is_one
    }
}

/// The number of a key in Linux.
fn number(event: &VirtualKeyboardKeyEvent) -> u32 {
    event.key_code().raw() - 8
}
