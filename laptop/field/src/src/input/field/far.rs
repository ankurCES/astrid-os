//! Going away and coming closer, and what the hands do with Flares.

use std::collections::HashSet;
use std::time::Duration;

use calloop::timer::{TimeoutAction, Timer};
use calloop::RegistrationToken;
use niri_config::{Action, Bind, BoundAction, Key, Modifiers, Trigger, WorkspaceReference};
use niri_ipc::field::What;
use smithay::backend::input::MouseButton;
use smithay::input::keyboard::{Keysym, ModifiersState};
use smithay::output::Output;

use super::CLOSE_AFTER;
use crate::input::modifiers_from_state;
use crate::layout::workspace::WorkspaceId;
use crate::niri::State;

/// How long a deleted Flare can be brought back.
const UNDELETE_WITHIN: Duration = Duration::from_secs(10);

/// How long its programs have to close then. One that is still there asks something.
const CLOSE_WITHIN: Duration = Duration::from_secs(5);

/// What the hands do from afar.
#[derive(Default)]
pub struct Input {
    pinch: Option<Pinch>,
    delete: Option<Delete>,
}

struct Pinch {
    /// The distance where it began, and the one to which it has stepped.
    from: u8,
    to: Option<u8>,
    scale: f64,
}

/// A button is held to delete a Flare.
struct Delete {
    buttons: HashSet<u32>,
    timer: RegistrationToken,
}

impl State {
    /// `new-flare`, `delete-flare` and `undelete-flare`.
    pub(super) fn do_far(&mut self, what: What, id: Option<u64>) {
        let layout = &mut self.niri.layout;
        let named = id.and_then(|id| {
            let mut flares = layout.workspaces().map(|(_, _, ws)| ws.id());
            flares.find(|flare| flare.get() == id)
        });
        if id.is_some() && named.is_none() {
            return;
        }
        match what {
            What::NewFlare => {
                let mon = layout.active_monitor_ref();
                let Some(idx) = mon.map(|mon| mon.empty_flare_idx()) else {
                    return;
                };
                if layout.is_overview_open() {
                    layout.toggle_overview_to_workspace(idx);
                } else {
                    layout.switch_workspace(idx, true);
                }
            }
            What::DeleteFlare => {
                let present = layout.active_workspace().map(|ws| ws.id());
                if let Some(flare) = named.or(present) {
                    self.delete_flare(flare);
                }
            }
            _ => {
                if let Some(flare) = named.or_else(|| layout.last_deleted()) {
                    layout.undelete_flare(flare, true);
                }
            }
        }
    }

    /// It goes out of sight at once, and its programs are asked to close some time later.
    fn delete_flare(&mut self, flare: WorkspaceId) {
        let Some(when) = self.niri.layout.delete_flare(flare) else {
            return;
        };
        let mut is_asked = false;
        let timer = Timer::from_duration(UNDELETE_WITHIN);
        let res = self
            .niri
            .event_loop
            .insert_source(timer, move |_, _, state| {
                let layout = &mut state.niri.layout;
                if !layout.is_deleted_since(flare, when) {
                    return TimeoutAction::Drop;
                }
                if !is_asked {
                    is_asked = true;
                    let mut flares = layout.workspaces();
                    if let Some((_, _, ws)) = flares.find(|(_, _, ws)| ws.id() == flare) {
                        ws.windows().for_each(|win| win.toplevel().send_close());
                    }
                    return TimeoutAction::ToDuration(CLOSE_WITHIN);
                }
                layout.end_deletion(flare);
                state.niri.queue_redraw_all();
                TimeoutAction::Drop
            });
        // Without the timer it would be hidden for ever.
        if res.is_err() {
            self.niri.layout.undelete_flare(flare, false);
        }
    }

    pub(super) fn change_distance(&mut self, further: bool) {
        let layout = &mut self.niri.layout;
        let now = layout.distance();
        layout.go_to_distance(if further {
            u8::min(now + 1, 2)
        } else {
            now.saturating_sub(1)
        });
    }

    /// Back to the Flare from which one went away.
    pub(super) fn go_back(&mut self) {
        let layout = &mut self.niri.layout;
        if !layout.is_overview_open() {
            return;
        }
        let came_from = self.niri.field.input.came_from;
        let there = layout.workspaces().find_map(|(mon, idx, ws)| {
            let mon = mon.filter(|mon| !mon.is_deleted(ws.id()))?;
            (Some(ws.id()) == came_from).then(|| (mon.output().clone(), idx))
        });
        if let Some((output, idx)) = there {
            layout.focus_output(&output);
            layout.toggle_overview_to_workspace(idx);
        } else {
            layout.close_overview();
        }
    }

    /// What a key does from afar, under the first of its names that does anything.
    pub(in crate::input) fn far_bind(
        &self,
        modified: Option<Keysym>,
        raw: &[Keysym],
        mods: ModifiersState,
    ) -> Option<Bind> {
        if !self.niri.keyboard_focus.is_overview() {
            return None;
        }
        let mut keys = modified.into_iter().chain(raw.iter().copied());
        keys.find_map(|key| self.far_bind_of(key, mods))
    }

    fn far_bind_of(&self, raw: Keysym, mods: ModifiersState) -> Option<Bind> {
        let mon = self.niri.layout.active_monitor_ref()?;
        let modifiers = modifiers_from_state(mods);
        let is_shift = modifiers == Modifiers::SHIFT;
        if !self.is_field() || !(modifiers.is_empty() || is_shift) {
            return None;
        }
        let beside = match raw {
            Keysym::Left => mon.flare_beside(-1, 0, false),
            Keysym::Right => mon.flare_beside(1, 0, false),
            Keysym::Up => mon.flare_beside(0, -1, false),
            Keysym::Down => mon.flare_beside(0, 1, false),
            Keysym::Tab => mon.flare_beside(if is_shift { -1 } else { 1 }, 0, true),
            Keysym::Escape | Keysym::Return | Keysym::KP_Enter | Keysym::Delete if !is_shift => {
                None
            }
            // The shell asks for the name. From afar no program has the keys, so Super can be left out.
            Keysym::F2 if !is_shift => {
                let mut key = Key {
                    trigger: Trigger::Keysym(raw),
                    modifiers: Modifiers::COMPOSITOR,
                };
                let config = self.niri.config.borrow();
                let mut bind = config.binds.0.iter().find(|bind| bind.key == key)?.clone();
                key.modifiers = modifiers;
                bind.key = key;
                return Some(bind);
            }
            _ => return None,
        };
        // At the edge of the grid it is the present one, so nothing happens.
        let beside = beside.unwrap_or(mon.active_workspace_ref().id());
        let beside = WorkspaceReference::Id(beside.get());
        let action = match raw {
            Keysym::Escape => Action::Field(What::Back, None, None),
            // In the world there is no Flare to choose.
            _ if self.niri.layout.distance() == 2 => Action::Field(What::Closer, None, None),
            Keysym::Return | Keysym::KP_Enter => Action::Field(What::Closer, None, None),
            Keysym::Delete => Action::Field(What::DeleteFlare, None, None),
            _ if is_shift && raw != Keysym::Tab => Action::MoveWindowToWorkspace(beside, true),
            _ => Action::FocusWorkspace(beside, false),
        };
        Some(Bind {
            key: Key {
                trigger: Trigger::Keysym(raw),
                modifiers,
            },
            action: BoundAction::Press(action),
            repeat: false,
            pass_through: None,
            cooldown: None,
            allow_when_locked: false,
            allow_inhibiting: false,
            hotkey_overlay_title: None,
        })
    }

    /// Whether the pointer reaches the Flares, and nothing of the shell is in between.
    fn is_ground_free(&self) -> bool {
        let niri = &self.niri;
        let is_covered = niri.is_locked()
            || niri.screenshot_ui.is_open()
            || niri.exit_confirm_dialog.is_open()
            || niri.pointer_contents.layer.is_some();
        self.is_field() && !is_covered
    }

    /// A button from afar. Any one comes closer from the world. With the right one niri would
    /// scroll inside of a Flare.
    pub(in crate::input) fn far_press(&mut self, button: Option<MouseButton>) -> bool {
        if !self.is_ground_free() {
            return false;
        }
        let is_world = self.niri.layout.distance() == 2;
        if is_world {
            self.change_distance(false);
            self.niri.queue_redraw_all();
        }
        is_world || button == Some(MouseButton::Right)
    }

    /// Wheel and two fingers from afar. They walk through the Flares; sideways niri would scroll
    /// inside of one, and push a fullscreen window out of it.
    pub(in crate::input) fn far_scroll(&mut self, sideways: f64, down: f64) -> bool {
        let is_world = self.niri.layout.distance() == 2;
        self.niri.layout.is_overview_open()
            && self.is_ground_free()
            && (sideways.abs() > down.abs() || is_world && !self.niri.field.input.is_super_down)
    }

    /// Three fingers have moved far enough. Sideways they change the Flare, else the distance.
    pub(in crate::input) fn far_swipe_begin(&mut self, output: &Output, sideways: bool) -> bool {
        self.niri.field.input.is_swipe_sideways = false;
        if !self.is_field() {
            return false;
        }
        let is_locked = self.niri.is_locked();
        let layout = &mut self.niri.layout;
        if is_locked {
            // Nobody sees it.
        } else if !sideways {
            layout.overview_gesture_begin();
            self.niri.queue_redraw_all();
        } else if layout.distance() < 2 {
            layout.workspace_switch_gesture_begin(output, true);
            self.niri.field.input.is_swipe_sideways = true;
        }
        true
    }

    /// How far three fingers have moved the Flares.
    pub(in crate::input) fn far_swipe(&mut self, sideways: f64, down: f64) -> f64 {
        self.niri.layout.pull(false);
        if self.niri.field.input.is_swipe_sideways {
            sideways
        } else {
            down
        }
    }

    /// From near a pinch with two fingers belongs to the program, and in the world to a surface of
    /// the shell that lies under the pointer and takes it.
    pub(in crate::input) fn far_pinch_begin(&mut self, fingers: u32) -> bool {
        let layout = &self.niri.layout;
        let is_super_down = self.niri.field.input.is_super_down;
        let is_far = match layout.distance() {
            2 => self.niri.pointer_contents.layer.is_none(),
            _ => layout.is_overview_open(),
        };
        let is_ours = fingers > 2 || is_super_down || is_far;
        if !is_ours || !self.is_field() || self.niri.is_locked() {
            return false;
        }
        let layout = &mut self.niri.layout;
        let from = layout.distance();
        layout.overview_gesture_begin();
        self.niri.field.input.far.pinch = Some(Pinch {
            from,
            to: None,
            scale: 1.,
        });
        true
    }

    /// Half the distance between the fingers is the whole way.
    pub(in crate::input) fn far_pinch_update(&mut self, scale: f64) -> bool {
        let Some(pinch) = &mut self.niri.field.input.far.pinch else {
            return false;
        };
        let scale = if scale.is_finite() {
            scale.max(0.01)
        } else {
            pinch.scale
        };
        let further = (std::mem::replace(&mut pinch.scale, scale) / scale).log2();
        let now = self.niri.clock.now_unadjusted();
        if self.niri.layout.pinch(further, now) {
            pinch.to = Some(self.niri.layout.distance());
        }
        self.niri.queue_redraw_all();
        true
    }

    pub(in crate::input) fn far_pinch_end(&mut self, is_cancelled: bool) -> bool {
        let Some(pinch) = self.niri.field.input.far.pinch.take() else {
            return false;
        };
        let layout = &mut self.niri.layout;
        // If a key has chosen another distance meanwhile, that counts.
        let is_there = pinch.to == Some(layout.distance());
        if (layout.overview_gesture_end() || is_there) && is_cancelled {
            layout.go_to_distance(pinch.from);
        }
        self.niri.queue_redraw_all();
        true
    }

    /// The button that closes a window went down where there is none: on the ground of a Flare.
    pub(super) fn begin_delete(&mut self, buttons: HashSet<u32>) {
        self.end_delete();
        let under = self.niri.workspace_under_cursor(false);
        let Some(flare) = under.map(|(_, ws)| ws.id()) else {
            return;
        };
        if self.niri.layout.distance() != 1 {
            return;
        }
        let timer = Timer::from_duration(CLOSE_AFTER);
        let timer = self
            .niri
            .event_loop
            .insert_source(timer, move |_, _, state| {
                if state.is_delete_held() {
                    state.delete_flare(flare);
                }
                state.end_delete();
                TimeoutAction::Drop
            });
        let Ok(timer) = timer else {
            return;
        };
        self.niri.layout.set_flare_closing(Some(flare), CLOSE_AFTER);
        self.niri.field.input.far.delete = Some(Delete { buttons, timer });
        self.niri.queue_redraw_all();
    }

    fn is_delete_held(&self) -> bool {
        let delete = self.niri.field.input.far.delete.as_ref();
        delete.is_some_and(|delete| delete.buttons.is_subset(&self.niri.suppressed_buttons))
    }

    fn end_delete(&mut self) {
        if let Some(delete) = self.niri.field.input.far.delete.take() {
            self.niri.event_loop.remove(delete.timer);
            self.niri.layout.set_flare_closing(None, CLOSE_AFTER);
            self.niri.queue_redraw_all();
        }
    }

    /// Runs after each refresh.
    pub(super) fn refresh_far_input(&mut self) {
        if !self.is_delete_held() {
            self.end_delete();
        }
    }
}
