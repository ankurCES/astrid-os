//! What programs see of the screen: everything they share is black behind the lock, and holding
//! Escape ends all of it. And whether they may hear the keys.

#[cfg(feature = "xdp-gnome-screencast")]
use std::collections::HashSet;
use std::path::Path;
use std::time::Instant;

use smithay::backend::renderer::element::Kind;
#[cfg(feature = "xdp-gnome-screencast")]
use smithay::backend::renderer::gles::GlesRenderer;
use smithay::output::Output;
use smithay::reexports::rustix::fs::{mknodat, FileType, Mode, CWD};
use smithay::reexports::wayland_server::Client;
use smithay::utils::Scale;

use super::Memory;
use crate::layout::LayoutElementRenderElement;
#[cfg(feature = "xdp-gnome-screencast")]
use crate::niri::CastTarget;
use crate::niri::{ClientState, LockState, Niri};
use crate::render_helpers::renderer::NiriRenderer;
use crate::render_helpers::solid_color::{SolidColorBuffer, SolidColorRenderElement};
use crate::render_helpers::{RenderCtx, RenderTarget};
#[cfg(feature = "xdp-gnome-screencast")]
use crate::screencasting::{Cast, PwToNiri};
use crate::window::mapped::WindowCastRenderElements;
use crate::window::Mapped;

/// Larger than any screen.
pub(super) struct Black(SolidColorBuffer);

impl Default for Black {
    fn default() -> Self {
        Self(SolidColorBuffer::new((65536., 65536.), [0., 0., 0., 1.]))
    }
}

impl Memory {
    /// All that others see in a picture of a locked screen: neither what is behind the lock nor
    /// what is typed at it.
    pub fn black(&self) -> SolidColorRenderElement {
        SolidColorRenderElement::from_buffer(&self.black.0, (0., 0.), 1., Kind::Unspecified)
    }

    /// Root puts out whoever is in from outside as soon as there is a file here. One that is only a
    /// name needs no program, no thread and no open file: there may be none left.
    pub fn tell_root(&self) {
        #[cfg(not(test))]
        let out = Path::new("/run/astrid/out");
        #[cfg(test)]
        let Some(out): Option<&Path> = self.out.as_deref() else {
            return;
        };
        let file = out.join(format!("{:016x}", fastrand::u64(..)));
        if let Err(err) = mknodat(CWD, file, FileType::RegularFile, Mode::RUSR, 0) {
            warn!("nobody was put out: {err}");
        }
    }
}

impl Niri {
    /// Not locked, and not about to be: the lock may still wait for its pictures.
    pub fn is_open(&self) -> bool {
        matches!(self.lock_state, LockState::Unlocked)
    }

    /// Whether nobody but the lock may hear what is typed.
    pub fn is_lock_alone(&self) -> bool {
        !self.is_open() && self.config.borrow().layout.field.is_some()
    }

    /// Whether the keys are for the lock. In niri that begins when it is drawn, up to a second
    /// after it was asked for, and the window hears what is typed until then.
    pub fn has_lock_the_keys(&self) -> bool {
        self.is_locked() || self.is_lock_alone()
    }

    /// Whether a picture may show what it is asked for. Every one that leaves the engine asks here.
    /// The one exception is a cast that may show what was left open.
    pub fn may_show(&self, target: RenderTarget) -> bool {
        target == RenderTarget::Output || self.is_open()
    }

    /// A window in a picture for others, or for the one for whom it was left open.
    pub fn render_shared<R: NiriRenderer>(
        &self,
        mapped: &Mapped,
        ctx: RenderCtx<R>,
        scale: Scale<f64>,
        is_left: bool,
        push: &mut dyn FnMut(WindowCastRenderElements<R>),
    ) {
        if is_left || self.may_show(ctx.target) {
            mapped.render_for_screen_cast(ctx, scale, push);
        } else {
            push(LayoutElementRenderElement::from(self.field.black()).into());
        }
    }

    /// Whether this program may have pictures of what is on the screen. One that had some before
    /// Escape was held has to connect anew: many ask again as soon as they are told that it is
    /// over.
    pub fn may_look(&self, client: Option<&Client>) -> bool {
        let Some(client) = client.and_then(|client| client.get_data::<ClientState>()) else {
            return false;
        };
        self.field.ended < Some(*client.looks_since.get_or_init(Instant::now))
    }

    /// The same for a cast over the bus, by when its program first asked for one there. The portal
    /// asks for all others and may go on, because it has no such time: it asks the person first.
    #[cfg(feature = "xdp-gnome-screencast")]
    pub fn may_cast(&self, since: Option<Instant>) -> bool {
        since.is_none() || self.field.ended < since
    }

    /// No program sees anything any more before it asks anew.
    pub fn end_shared(&mut self) {
        self.field.ended = Some(Instant::now());
        #[cfg(feature = "xdp-gnome-screencast")]
        {
            let casts = self.casting.casts.iter().map(|cast| cast.session_id);
            let pending = self.casting.pending_dynamic_casts.iter();
            let pending = pending.map(|cast| cast.session_id);
            for id in casts.chain(pending).collect::<HashSet<_>>() {
                self.stop_cast(id);
            }
        }
        self.screencopy_state.end_all();
        // Dropping them tells their programs that they are over.
        self.image_copy_sessions.clear();
        self.image_copy_cursor_sessions.clear();
    }
}

/// Casts for those who look from outside. Only the unit that sends pictures to them, the eye, may
/// ever show anything behind the lock.
#[cfg(feature = "xdp-gnome-screencast")]
impl Niri {
    /// Whether this cast may show what is behind the lock now.
    pub fn is_left_to(&self, cast: &Cast) -> bool {
        cast.is_eyes && self.left().is_some_and(|left| left.holds(cast.window()))
    }

    /// Unlocking ends what ran behind the lock, whatever the file still says.
    pub fn end_left(&mut self) {
        let casts = self.casting.casts.iter().filter(|cast| cast.is_left);
        for id in casts.map(|cast| cast.session_id).collect::<Vec<_>>() {
            self.stop_cast(id);
        }
    }

    pub fn has_eye_behind_the_lock(&self) -> bool {
        !self.is_open() && self.casting.casts.iter().any(|cast| cast.is_eyes)
    }

    /// The screen that they see all of.
    pub fn eyes_screen(&self) -> Option<Output> {
        let casts = self.casting.casts.iter().filter(|cast| cast.is_eyes);
        casts.rev().find_map(|cast| match &cast.target {
            CastTarget::Output { output, .. } => output.upgrade(),
            _ => None,
        })
    }

    /// Whether they see all of this screen now.
    pub fn is_watched(&self, output: &Output) -> bool {
        let output = output.downgrade();
        let mut casts = self.casting.casts.iter();
        casts.any(|cast| {
            let is_seen = cast.is_eyes && cast.is_active() && cast.target.matches_output(&output);
            is_seen && (self.is_open() || self.is_left_to(cast))
        })
    }

    pub fn watched_outputs(&self) -> Vec<Output> {
        let outputs = self.global_space.outputs();
        outputs
            .filter(|output| self.is_watched(output))
            .cloned()
            .collect()
    }
}

#[cfg(not(feature = "xdp-gnome-screencast"))]
impl Niri {
    pub fn is_watched(&self, _output: &Output) -> bool {
        false
    }

    pub fn watched_outputs(&self) -> Vec<Output> {
        vec![]
    }
}

#[cfg(feature = "xdp-gnome-screencast")]
impl crate::niri::State {
    /// Runs after each refresh. Behind the lock nothing else is drawn for those who share.
    pub(super) fn refresh_shared(&mut self) {
        let mut casts = std::mem::take(&mut self.niri.casting.casts);
        for cast in &mut casts {
            let is_left = self.niri.is_left_to(cast);
            if is_left || self.niri.may_show(RenderTarget::Screencast) {
                // Nothing may move there, so nobody else would draw it.
                if is_left && cast.is_black {
                    let stream_id = cast.stream_id;
                    let _ = self
                        .niri
                        .casting
                        .pw_to_niri
                        .send(PwToNiri::Redraw { stream_id });
                }
                cast.is_left |= is_left;
                cast.is_black = false;
            } else if cast.is_ready() && !cast.is_black {
                let clear = |renderer: &mut GlesRenderer| cast.dequeue_buffer_and_clear(renderer);
                cast.is_black = self.backend.with_primary_renderer(clear).is_some();
            }
        }
        self.niri.casting.casts = casts;
    }
}
