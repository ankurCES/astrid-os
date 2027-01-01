//! The field, as the rest of the system sees it: what it remembers outside of the layout, and the
//! events that it sends to the shell.

use std::collections::HashMap;
use std::fs;
use std::os::unix::ffi::OsStrExt as _;
#[cfg(test)]
use std::path::PathBuf;
use std::time::{Duration, Instant};

use calloop::timer::{TimeoutAction, Timer};
use niri_ipc::field::{Field, Flare, Rect, Thing};
use niri_ipc::state::EventStreamStatePart as _;
use niri_ipc::Event;
use smithay::utils::{Logical, Rectangle};
use wayland_backend::server::Credentials;

use crate::input::field::Input;
use crate::layout::field::number;
use crate::layout::workspace::Workspace;
use crate::niri::State;
use crate::utils::with_toplevel_role;
use crate::window::Mapped;

pub mod left;
pub mod pace;
mod shared;

/// What the field remembers outside of the layout.
#[derive(Default)]
pub struct Memory {
    pub input: Input,
    pub pace: pace::Pace,
    /// The programs for which somebody chose whether they are read while they rest.
    pub read: HashMap<String, bool>,
    /// Whether a timer runs that will wake us for a thing that has rested long enough.
    is_wake_set: bool,
    /// Which programs have taken a picture of the screen in the last second.
    taken: Vec<(i32, Instant)>,
    black: shared::Black,
    /// When Escape was last held, which ends all pictures.
    ended: Option<Instant>,
    pub left: left::Left,
    /// Where a test looks for what is told to root. Never the real place: it would end the work of
    /// whoever runs the test from outside.
    #[cfg(test)]
    pub out: Option<PathBuf>,
}

impl State {
    /// Runs after each refresh of the layout, before we wait for the next thing to happen.
    pub fn refresh_field(&mut self) {
        self.refresh_field_input();
        self.refresh_field_windows();
        self.refresh_pace();
        #[cfg(feature = "xdp-gnome-screencast")]
        self.refresh_shared();
        self.wake_field();
        self.send_field();
    }

    /// Tells the layout what only we know about the windows.
    fn refresh_field_windows(&mut self) {
        for ws in self.niri.layout.workspaces_mut().filter(|ws| ws.is_field()) {
            let known = ws.windows().map(|mapped| {
                let read = is_read(&self.niri.field.read, ws, mapped);
                (mapped.window.clone(), read, mapped.is_window_cast_target())
            });
            let known: Vec<_> = known.collect();
            for (id, read, shared) in known {
                ws.field_mut().set_read(&id, read);
                ws.field_mut().set_shared(&id, shared);
            }
        }
    }

    /// Super+R: whether the windows of this program are read while they rest.
    pub fn toggle_read(&mut self, mapped_id: Option<u64>) {
        let window = self.field_window(mapped_id);
        let mut workspaces = self.niri.layout.workspaces();
        let known = workspaces.find_map(|(_, _, ws)| {
            let mapped = ws
                .windows()
                .find(|mapped| Some(&mapped.window) == window.as_ref())?;
            let read = is_read(&self.niri.field.read, ws, mapped);
            Some((app_id(mapped)?, !read))
        });
        self.niri.field.read.extend(known);
    }

    fn wake_field(&mut self) {
        if self.niri.field.is_wake_set {
            return;
        }
        let workspaces = self.niri.layout.workspaces();
        let Some(after) = workspaces
            .filter_map(|(_, _, ws)| ws.field().field_wake())
            .min()
        else {
            return;
        };
        // Everything that happens is followed by a refresh, and that is all we want.
        let timer = Timer::from_duration(after.max(Duration::from_millis(1)));
        let res = self.niri.event_loop.insert_source(timer, |_, _, state| {
            state.niri.field.is_wake_set = false;
            TimeoutAction::Drop
        });
        self.niri.field.is_wake_set = res.is_ok();
    }

    /// The present state. All places are final ones.
    pub fn field(&self) -> Field {
        let layout = &self.niri.layout;
        let flares = layout.workspaces().filter(|(_, _, ws)| ws.is_field());
        let flares = flares.filter_map(|(mon, idx, ws)| {
            let mon = mon?;
            let deleted = mon.is_deleted(ws.id());
            Some(Flare {
                deleted,
                ..flare(ws, mon.flare_rect(idx))
            })
        });
        let (held, stopped) = self.hand();
        Field {
            distance: layout.distance(),
            held,
            stopped,
            moving: layout.is_field_moving(),
            names: self.niri.field.input.names,
            talk: self.is_talk_held(),
            guest: self.named_guest(),
            flares: flares.collect(),
        }
    }

    fn send_field(&mut self) {
        let Some(server) = &self.niri.ipc_server else {
            return;
        };
        let field = self.field();
        let mut state = server.event_stream_state.borrow_mut();
        let state = &mut state.field;
        let is_known = match &state.field {
            Some(last) => *last == field,
            // Without the field nobody has to hear of it.
            None => field.flares.is_empty(),
        };
        if !is_known {
            let event = Event::FieldChanged(field);
            state.apply(event.clone());
            server.send_event(event);
        }
    }

    /// A program takes a picture of the screen. At most one event a second for each.
    pub fn screen_taken(&mut self, by: Option<Credentials>) {
        let Some((server, who)) = self.niri.ipc_server.as_ref().zip(by) else {
            return;
        };
        let taken = &mut self.niri.field.taken;
        taken.retain(|(_, when)| when.elapsed() < Duration::from_secs(1));
        if taken.iter().all(|(pid, _)| *pid != who.pid) {
            taken.push((who.pid, Instant::now()));
            server.send_event(Event::ScreenTaken { pid: who.pid });
        }
    }
}

pub fn app_id(mapped: &Mapped) -> Option<String> {
    with_toplevel_role(mapped.toplevel(), |role| role.app_id.clone())
}

fn is_read(chosen: &HashMap<String, bool>, ws: &Workspace<Mapped>, mapped: &Mapped) -> bool {
    let Some((settings, app_id)) = ws.field_settings().zip(app_id(mapped)) else {
        return false;
    };
    let chosen = chosen.get(&app_id).copied();
    chosen.unwrap_or_else(|| settings.read_at_rest.0.is_match(&app_id))
}

fn flare(ws: &Workspace<Mapped>, place: Rectangle<f64, Logical>) -> Flare {
    let field = ws.field();
    let id = |id: &smithay::desktop::Window| {
        let mut windows = ws.windows();
        windows
            .find(|mapped| mapped.window == *id)
            .map(|mapped| mapped.id().get())
    };
    let things = ws.things().filter_map(|thing| {
        Some(Thing {
            id: id(thing.id)?,
            home: thing.home,
            number: number(thing.home),
            rect: rect(thing.place.rect),
            zoom: thing.place.zoom,
            read: thing.read,
        })
    });
    Flare {
        workspace: ws.id().get(),
        rect: rect(place),
        deleted: false,
        middle: field.middle().iter().filter_map(id).collect(),
        wide: field.is_wide(),
        things: things.collect(),
    }
}

fn rect(rect: Rectangle<f64, Logical>) -> Rect {
    Rect {
        x: rect.loc.x,
        y: rect.loc.y,
        width: rect.size.w,
        height: rect.size.h,
    }
}

/// Whether the file of a running program (`/proc/self/exe`) is gone, because an update put another
/// one in its place. Linux says so in the name.
pub fn is_replaced(exe: &str) -> bool {
    fs::read_link(exe).is_ok_and(|path| path.as_os_str().as_bytes().ends_with(b" (deleted)"))
}

#[cfg(test)]
mod tests {
    use std::process::Command;

    use xshell::{cmd, Shell};

    use super::*;

    #[test]
    fn an_update_is_noticed() {
        let sh = Shell::new().unwrap();
        let dir = sh.create_temp_dir().unwrap();
        sh.change_dir(dir.path());
        cmd!(sh, "cp /usr/bin/sleep .").run().unwrap();
        let mut program = Command::new(dir.path().join("sleep"))
            .arg("60")
            .spawn()
            .unwrap();
        let exe = format!("/proc/{}/exe", program.id());
        let before = is_replaced(&exe);
        // The way pacman does it.
        cmd!(sh, "cp sleep new").run().unwrap();
        cmd!(sh, "mv new sleep").run().unwrap();
        let after = is_replaced(&exe);
        program.kill().unwrap();
        program.wait().unwrap();
        assert_eq!((before, after), (false, true));
        assert!(!is_replaced("/proc/self/exe"));
    }
}
