//! What the hands do in the field: the words of `field "..."`, holding Super, and who gets the
//! keyboard when a window opens.

use std::collections::HashSet;
use std::time::{Duration, Instant};

use calloop::timer::{TimeoutAction, Timer};
use calloop::RegistrationToken;
use niri_config::Action;
use niri_ipc::field::{To, What};
use niri_ipc::Event;
use smithay::backend::input::{InputEvent, Keycode};
use smithay::desktop::Window;
use smithay::input::keyboard::{Keysym, ModifiersState};
use smithay::input::pointer::{CursorIcon, CursorImageStatus, Focus, GrabStartData};
use smithay::reexports::wayland_protocols::xdg::shell::server::xdg_toplevel;
use smithay::reexports::wayland_server::protocol::wl_surface::WlSurface;
use smithay::reexports::wayland_server::Resource as _;
use smithay::utils::SERIAL_COUNTER;
use smithay::wayland::shell::xdg::ToplevelSurface;
use smithay::wayland::xdg_activation::XdgActivationTokenData;

use super::backend_ext::{NiriInputBackend as InputBackend, NiriInputDevice as _};
use super::move_grab::MoveGrab;
use super::AnyStartData;
use crate::handlers::{UrgentOnlyMarker, XDG_ACTIVATION_TOKEN_TIMEOUT};
use crate::layout::workspace::WorkspaceId;
use crate::layout::{ActivateWindow, LayoutElement as _};
use crate::niri::{KeyboardFocus, State};
use crate::utils::{get_credentials_for_surface, with_toplevel_role};
use crate::window::Mapped;

mod far;
mod guest;
mod hand;
mod press;

/// How long Super is held before names and numbers are shown.
const NAMES_AFTER: Duration = Duration::from_millis(350);

/// How long a button is held to close something. A tap with two fingers is a right click, so a
/// pinch that is too short must not close a program.
const CLOSE_AFTER: Duration = Duration::from_millis(500);

/// A movement of two fingers is over when nothing came for so long.
const SCROLL_PAUSE: Duration = Duration::from_millis(250);

/// A window that opens so soon after a click or a shortcut in a program was asked for there.
const ASKED_FOR: Duration = Duration::from_secs(1);

/// How much of its window a dialog gets that was taken for a thing at first.
const DIALOG: f64 = 0.8;

/// These keys, whatever the layout says.
const SPACE: u32 = 65;
const LEFT_SUPER: u32 = 133;
const RIGHT_SUPER: u32 = 134;

#[derive(Default)]
pub struct Input {
    /// Whether the present event comes from the hand of a person. Between events nothing does.
    is_real: bool,
    /// Whether Super is down, whether a person pressed it, and long enough to show names and
    /// numbers.
    is_super_down: bool,
    is_super_real: bool,
    pub names: bool,
    names_timer: Option<RegistrationToken>,
    /// Super+Space is held, on this keyboard: the person speaks to Astrid.
    talk: Option<(Keycode, String)>,
    /// Whether they did since Super went down.
    has_talked: bool,
    /// When somebody last typed into a program, and the window of the last click or shortcut if
    /// nothing was typed since.
    typed: Option<Instant>,
    used: Option<(Window, Instant)>,
    close: Option<Close>,
    scrolled: Option<Instant>,
    /// Where one was before one went away.
    came_from: Option<WorkspaceId>,
    /// Whether three fingers move sideways.
    is_swipe_sideways: bool,
    far: far::Input,
    hand: hand::Hand,
    guests: guest::Guests,
}

impl Input {
    /// Nobody is heard behind the lock.
    pub fn end_talk(&mut self) {
        self.talk = None;
    }

    /// The key can no longer say that it went up. Another keyboard, or a headset, may go.
    pub(super) fn keyboard_gone(&mut self, device: &str) {
        self.talk.take_if(|(_, on)| on == device);
    }

    /// Whether a person presses a key now, with a Super of their own. Only that opens the ear: not
    /// a program, nor somebody from outside, nor one of their keys with one of the person.
    fn may_speak(&self) -> bool {
        self.is_real && self.is_super_real
    }

    fn is_talk_key(&self, key: Keycode) -> bool {
        self.talk.as_ref().is_some_and(|(talk, _)| *talk == key)
    }

    /// Whether this key only says that the person speaks to Astrid, or did just now. That is no
    /// work of theirs which she has to wait for.
    fn is_talk(&self, key: Keycode, is_down: bool) -> bool {
        match key.raw() {
            SPACE if is_down => self.is_super_down,
            LEFT_SUPER | RIGHT_SUPER if !is_down => self.has_talked,
            _ => !is_down && self.is_talk_key(key),
        }
    }
}

/// A button is held to close this window.
struct Close {
    window: Window,
    buttons: HashSet<u32>,
    timer: RegistrationToken,
}

impl State {
    /// Whether the active Flare is a field.
    fn is_field(&self) -> bool {
        let ws = self.niri.layout.active_workspace();
        ws.is_some_and(|ws| ws.is_field())
    }

    /// Runs before every event. Returns `false` if nothing shall come of it.
    pub(super) fn begin_field_input<I: InputBackend>(&mut self, event: &InputEvent<I>) -> bool {
        self.niri.field.input.is_real = I::NiriDevice::IS_REAL;
        self.is_hand_allowed(event)
    }

    /// Runs after every event. A word over the socket is not real, whatever came before it.
    pub(super) fn end_field_input(&mut self) {
        self.niri.field.input.is_real = false;
    }

    /// Whether only a key may do this, and no word over the socket: it could come from Astrid, and
    /// takes the touchpad or the whole desktop out of the person's hands.
    pub fn is_only_for_keys(&self, action: &Action) -> bool {
        let is_field = self.niri.config.borrow().layout.field.is_some();
        is_field && matches!(action, Action::ToggleTouchpad | Action::ChangeVt(_))
    }

    /// The window with this id, or else the one with the keyboard.
    pub fn field_window(&self, id: Option<u64>) -> Option<Window> {
        let layout = &self.niri.layout;
        let mapped = match id {
            Some(id) => layout
                .windows()
                .map(|(_, m)| m)
                .find(|m| m.id().get() == id),
            None => layout.focus(),
        };
        mapped.map(|mapped| mapped.window.clone())
    }

    pub(super) fn do_field(&mut self, what: What, id: Option<u64>, to: Option<To>) {
        if what == What::Free {
            return self.hands_free();
        }
        if !self.is_field() {
            return;
        }
        // Several keys can come before one refresh, and each one counts on what the last one did.
        self.niri.layout.arrange();
        let window = || self.field_window(id);
        // The world is dark.
        let is_seen = self.niri.layout.distance() < 2;
        let under = || {
            Some(
                self.niri
                    .window_under_cursor()
                    .filter(|_| is_seen)?
                    .window
                    .clone(),
            )
        };
        match what {
            What::ToLeft | What::ToRight | What::ToUp | What::ToDown => {
                if let Some(ws) = self.niri.layout.active_workspace_mut() {
                    ws.field_mut().move_to_side(what);
                }
            }
            What::Pair | What::Wide => {
                let window = id.and_then(|_| window());
                let layout = &mut self.niri.layout;
                let ws = match &window {
                    Some(window) => layout.flare_of(window),
                    // This window is gone, so there is nothing to do.
                    None if id.is_some() => None,
                    None => layout.active_workspace_mut(),
                };
                match ws {
                    Some(ws) if what == What::Pair => ws.pair(window.as_ref()),
                    Some(ws) => {
                        // A thing that is wide stands in the middle, so it is called first.
                        if let Some(window) = &window {
                            ws.activate_window(window);
                            ws.arrange();
                        }
                        ws.toggle_wide();
                    }
                    None => return,
                }
            }
            What::PairHere => {
                if let Some(window) = under() {
                    if let Some(ws) = self.niri.layout.flare_of(&window) {
                        ws.pair_here(&window);
                    }
                }
            }
            What::Home => {
                let Some((window, to)) = window().zip(to) else {
                    return;
                };
                if let Some(ws) = self.niri.layout.flare_of(&window) {
                    match to {
                        To::Home(home) => ws.field_mut().set_home(&window, home),
                        To::Offset { x, y } => {
                            ws.field_mut().set_dialog_offset(&window, (x, y).into());
                        }
                    }
                }
            }
            What::HoldClose => self.begin_close(),
            What::Read => self.toggle_read(id),
            What::ScrollFurther | What::ScrollCloser => {
                let last = self.niri.field.input.scrolled.replace(Instant::now());
                if last.is_none_or(|last| last.elapsed() > SCROLL_PAUSE) {
                    self.change_distance(what == What::ScrollFurther);
                }
            }
            What::Further | What::Closer => self.change_distance(what == What::Further),
            What::Back => self.go_back(),
            What::NewFlare | What::DeleteFlare | What::UndeleteFlare => self.do_far(what, id),
            What::Hold | What::LetGo | What::Stop => self.do_hand(what, id),
            What::Meter => self.niri.field.pace.meter(),
            What::Guest => (),
            // Tab, the arrows and the numbers.
            _ => {
                let is_super_down =
                    self.niri.field.input.is_super_down || self.is_guests_super_down();
                let Some(ws) = self.niri.layout.active_workspace_mut() else {
                    return;
                };
                if ws.call(what) {
                    self.niri.layer_shell_on_demand_focus = None;
                }
                // From a program one word is the whole step.
                if !is_super_down {
                    self.end_walk();
                }
            }
        }
        self.niri.queue_redraw_all();
    }

    fn end_walk(&mut self) {
        for ws in self.niri.layout.workspaces_mut() {
            if ws.field_mut().end_walk() {
                ws.arrange();
            }
        }
    }

    /// Runs with each key, before anything else gets it.
    pub(super) fn field_key(&mut self, is_super_down: bool) {
        let input = &mut self.niri.field.input;
        if input.is_super_down == is_super_down {
            return;
        }
        input.is_super_down = is_super_down;
        input.is_super_real = input.is_real;
        input.names = false;
        input.has_talked = false;
        if let Some(timer) = input.names_timer.take() {
            self.niri.event_loop.remove(timer);
        }

        if !is_super_down {
            self.end_walk();
        } else if self.niri.is_open() {
            let timer = Timer::from_duration(NAMES_AFTER);
            let timer = self.niri.event_loop.insert_source(timer, |_, _, state| {
                state.niri.field.input.names = true;
                state.niri.field.input.names_timer = None;
                TimeoutAction::Drop
            });
            self.niri.field.input.names_timer = timer.ok();
        }
    }

    /// Runs with each key, before the shortcuts. Whatever Super does meanwhile, they speak until
    /// the key goes up.
    pub(super) fn talk_key(&mut self, key: Keycode, device: String, is_talk: bool) {
        // Also while the lock still waits for its pictures.
        let is_open = self.niri.is_open();
        let input = &mut self.niri.field.input;
        if is_talk && is_open && input.may_speak() {
            input.talk = Some((key, device));
            input.has_talked = true;
        } else if input.is_talk_key(key) {
            input.talk = None;
        }
    }

    /// Super+Shift+Space: the shell may open the ear, or close it. It hears so from here alone, and
    /// not from a program that the key starts: everybody can start that one.
    fn hands_free(&self) {
        let server = self.niri.ipc_server.as_ref();
        if self.niri.field.input.may_speak() && self.niri.is_open() {
            server.inspect(|server| server.send_event(Event::HandsFree {}));
        }
    }

    pub fn is_talk_held(&self) -> bool {
        self.niri.field.input.talk.is_some()
    }

    /// Escape was pressed. Returns whether it put back what the hand carries. Nothing else comes of
    /// it then.
    pub(super) fn put_back(&mut self, key: Keycode) -> bool {
        let has_put = self.niri.layout.put_back();
        if has_put {
            self.niri.suppressed_keys.insert(key);
            self.niri.queue_redraw_all();
        }
        has_put
    }

    /// A key was pressed that is for the program.
    pub(super) fn field_typed(&mut self, key: Keysym, mods: ModifiersState) {
        let is_program = matches!(self.niri.keyboard_focus, KeyboardFocus::Layout { .. });
        if !is_program || key.is_modifier_key() {
            return;
        }
        // Ctrl+N asks for a window. A letter does not, and the next one must not land in a window
        // that comes meanwhile.
        let is_shortcut = mods.ctrl || mods.alt || mods.logo;
        let window = self.field_window(None).filter(|_| is_shortcut);
        self.niri.field.input.typed = Some(Instant::now());
        self.niri.field.input.used = window.map(|window| (window, Instant::now()));
        self.end_walk();
    }

    /// A button was pressed. Returns whether it is ours: Super+drag must not call a thing, but a
    /// click without a movement does so in the end.
    pub(super) fn field_press(&mut self, button: u32, is_super_down: bool) -> bool {
        let Some(mapped) = self.niri.window_under_cursor() else {
            return false;
        };
        let window = mapped.window.clone();
        if self.niri.field.input.is_real {
            self.niri.field.input.used = Some((window.clone(), Instant::now()));
        }

        let pointer = self.niri.seat.get_pointer().unwrap();
        let is_left = button == 0x110;
        if !is_left
            || !is_super_down
            || pointer.is_grabbed()
            || self.niri.layout.is_overview_open()
            || !self
                .niri
                .layout
                .flare_of(&window)
                .is_some_and(|ws| ws.is_field())
        {
            return false;
        }
        let start_data = AnyStartData::Pointer(GrabStartData {
            focus: None,
            button,
            location: pointer.current_location(),
        });
        let icon = CursorIcon::Grabbing;
        if let Some(grab) = MoveGrab::new(self, start_data, window, false, Some(icon)) {
            pointer.set_grab(self, grab, SERIAL_COUNTER.next_serial(), Focus::Clear);
            let image = CursorImageStatus::Named(icon);
            self.niri.cursor_manager.set_cursor_image(image);
            self.niri.queue_redraw_all();
        }
        true
    }

    /// Whether a program may start to move this window with the mouse. A thing stays in its home,
    /// and the program keeps the button.
    pub fn may_move(&mut self, window: &Window) -> bool {
        let ws = self.niri.layout.flare_of(window);
        ws.is_none_or(|ws| !ws.is_field() || ws.field().can_drag(window))
    }

    fn begin_close(&mut self) {
        self.end_close();
        if self.niri.layout.distance() == 2 {
            return;
        }
        let buttons = self.niri.suppressed_buttons.clone();
        if buttons.is_empty() {
            return;
        }
        let Some(mapped) = self.niri.window_under_cursor() else {
            return self.begin_delete(buttons);
        };
        let window = mapped.window.clone();

        let timer = Timer::from_duration(CLOSE_AFTER);
        let timer = self.niri.event_loop.insert_source(timer, |_, _, state| {
            if state.is_close_held() {
                let close = state.niri.field.input.close.as_ref();
                let window = close.map(|close| &close.window);
                let mut windows = state.niri.layout.windows();
                if let Some((_, mapped)) = windows.find(|(_, m)| Some(&m.window) == window) {
                    mapped.toplevel().send_close();
                }
            }
            state.end_close();
            TimeoutAction::Drop
        });
        let Ok(timer) = timer else {
            return;
        };
        self.set_closing(&window, Some(CLOSE_AFTER));
        self.niri.field.input.close = Some(Close {
            window,
            buttons,
            timer,
        });
    }

    /// The buttons leave the list when they are let go.
    fn is_close_held(&self) -> bool {
        let close = self.niri.field.input.close.as_ref();
        close.is_some_and(|close| close.buttons.is_subset(&self.niri.suppressed_buttons))
    }

    fn end_close(&mut self) {
        if let Some(close) = self.niri.field.input.close.take() {
            self.niri.event_loop.remove(close.timer);
            self.set_closing(&close.window, None);
        }
    }

    fn set_closing(&mut self, window: &Window, after: Option<Duration>) {
        if let Some(ws) = self.niri.layout.flare_of(window) {
            ws.field_mut().set_closing(window, after);
            self.niri.queue_redraw_all();
        }
    }

    /// Runs after each refresh.
    pub(crate) fn refresh_field_input(&mut self) {
        self.refresh_guest(false);
        self.refresh_hand();
        if self.niri.field.input.close.is_some() && !self.is_close_held() {
            self.end_close();
        }
        self.refresh_far_input();
        let layout = &self.niri.layout;
        if !layout.is_overview_open() {
            self.niri.field.input.came_from = layout.active_workspace().map(|ws| ws.id());
        }
    }

    /// Who gets the keyboard when this window opens. `None` if niri decides, without the field.
    ///
    /// In an empty Flare it is always the new window. Everywhere else it must have been asked for:
    /// what somebody types never lands in a window that comes by itself.
    pub fn who_gets_keys(
        &self,
        toplevel: &ToplevelSurface,
        workspace: Option<WorkspaceId>,
        token: Option<&XdgActivationTokenData>,
    ) -> Option<ActivateWindow> {
        let layout = &self.niri.layout;
        let mut flares = layout.workspaces().map(|(_, _, ws)| ws);
        let parent = toplevel.parent();
        let parent = parent.and_then(|parent| layout.find_window_and_output(&parent));
        if let Some((parent, _)) = parent {
            // The keys only if its window has them.
            let ws = flares.find(|ws| ws.has_window(&parent.window))?;
            return ws.is_field().then_some(ActivateWindow::Smart);
        }

        let ws = match workspace {
            Some(id) => flares.find(|ws| ws.id() == id),
            None => layout.active_workspace(),
        };
        let ws = ws.filter(|ws| ws.is_field())?;

        let is_asked_for = || {
            let (window, when) = self.niri.field.input.used.as_ref()?;
            let mapped = ws.windows().find(|mapped| mapped.window == *window)?;
            let is_there = ws.field().middle().contains(&ws.field().thing(window));
            Some(is_there && when.elapsed() < ASKED_FOR && is_same_program(toplevel, mapped))
        };
        // Without a key or a click behind it a token only says that something is there. Qt asks for
        // one for every window that it opens.
        let token = token.filter(|token| token.user_data.get::<UrgentOnlyMarker>().is_none());
        let token = token.or_else(|| self.x11_token(toplevel));
        let has_token = token.is_some_and(|token| self.may_take_keys(token));
        Some(if has_token || is_asked_for() == Some(true) {
            ActivateWindow::Yes
        } else {
            ActivateWindow::No
        })
    }

    /// xwayland-satellite does not hand on the token of a program that was started here. So the
    /// first window of X11 after a start belongs to that start, if nobody else used its token.
    fn x11_token(&self, toplevel: &ToplevelSurface) -> Option<&XdgActivationTokenData> {
        let who = get_credentials_for_surface(toplevel.wl_surface())?;
        let tokens = self.niri.activation_state.tokens().map(|(_, token)| token);
        // The tokens of programs know their program.
        let ours = tokens.filter(|token| token.client_id.is_none());
        let last = ours.max_by_key(|token| token.timestamp)?;
        let is_fresh = last.timestamp.elapsed() < XDG_ACTIVATION_TOKEN_TIMEOUT;
        (is_fresh && is_x11(who.pid)).then_some(last)
    }

    /// A program named the parent of a window after it was asked for the size of the middle, as
    /// the file dialog of GTK does. A dialog that large would hide its window. GTK keeps the first
    /// size if it may choose now, so it gets one.
    pub(crate) fn late_dialog(&mut self, toplevel: &ToplevelSurface, parent: &WlSurface) {
        let unmapped = self.niri.unmapped_windows.get(toplevel.wl_surface());
        if unmapped.is_none_or(|unmapped| unmapped.needs_initial_configure()) {
            return;
        }
        let Some((mapped, _)) = self.niri.layout.find_window_and_output(parent) else {
            return;
        };
        let (window, room) = (mapped.window.clone(), mapped.size().to_f64());
        let ws = self.niri.layout.flare_of(&window);
        if !ws.is_some_and(|ws| ws.is_field()) {
            return;
        }
        toplevel.with_pending_state(|state| {
            if !state.states.contains(xdg_toplevel::State::Fullscreen) {
                state.size = Some(room.upscale(DIALOG).to_i32_round());
            }
        });
        toplevel.send_configure();
    }

    /// Whether nothing was typed into a program since the token was made. Without the field niri
    /// decides alone.
    pub fn may_take_keys(&self, token: &XdgActivationTokenData) -> bool {
        let typed = self.niri.field.input.typed;
        !self.is_field() || typed.is_none_or(|typed| typed < token.timestamp)
    }
}

/// All X11 programs are one client for us, so for them only the app id counts.
fn is_same_program(toplevel: &ToplevelSurface, mapped: &Mapped) -> bool {
    let app_id = with_toplevel_role(toplevel, |role| role.app_id.clone());
    if app_id.is_some() && app_id == crate::field::app_id(mapped) {
        return true;
    }
    let client = toplevel.wl_surface().client();
    client.is_some()
        && client == mapped.toplevel().wl_surface().client()
        && !mapped.credentials().is_some_and(|who| is_x11(who.pid))
}

fn is_x11(pid: i32) -> bool {
    let name = std::fs::read_to_string(format!("/proc/{pid}/comm"));
    // The kernel cuts the name after 15 letters.
    name.is_ok_and(|name| name.starts_with("xwayland-satell"))
}
