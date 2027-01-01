//! How often a program may draw, and how well we keep up.
//!
//! A program draws when it gets a frame signal. The one in the middle gets one for every frame of
//! the screen. The others get fewer, or eleven of them would make eleven new pictures for each
//! frame of a swap.

use std::collections::{BTreeMap, HashMap, HashSet};
use std::time::{Duration, Instant};

use calloop::timer::{TimeoutAction, Timer};
use calloop::RegistrationToken;
use smithay::desktop::utils::surface_primary_scanout_output;
use smithay::reexports::wayland_server::Resource as _;
use smithay::wayland::compositor::SurfaceAttributes;

use crate::niri::State;
use crate::utils::get_monotonic_time;
use crate::window::mapped::MappedId;
use crate::window::Mapped;

/// How many signals all resting programs together get in a second, or the pictures of a screen would
/// not get done in time: three for each one at 240 Hz, and only one while something moves.
const MOST: f64 = 720.;
const MOST_MOVING: f64 = 240.;

/// How finely the meter tells times apart.
const STEP: Duration = Duration::from_micros(50);

#[derive(Debug, Default)]
pub struct Pace {
    /// The windows that get fewer signals.
    slow: HashMap<MappedId, Beat>,
    /// How many windows ever became slow.
    count: u32,
    /// The last frame of the screen after which some of them got their signal, and how many did. It
    /// ends by itself if no other frame follows.
    turn: Option<(u32, usize, Duration)>,
    /// When the first program that waits gets the signal we held back.
    owed: Option<Duration>,
    /// Wakes us then.
    timer: Option<(Duration, RegistrationToken)>,
    is_moving: bool,
    meter: Meter,
}

#[derive(Debug, Clone, Copy)]
struct Beat {
    next: Duration,
    interval: Duration,
    /// The frame of the screen after which it got its last signal.
    last: Option<u32>,
    /// Whether we hold back its signal.
    is_held: bool,
}

#[derive(Debug, Default)]
struct Meter {
    since: Option<Instant>,
    began: Option<Instant>,
    is_moving: bool,
    /// Whether something moved already when the last frame was shown.
    was_moving: bool,
    drawn: u32,
    direct: u32,
    shown: u32,
    moving: u32,
    lost: u32,
    held: u32,
    /// How often a picture took so many steps of the processor's time.
    times: BTreeMap<u32, u32>,
}

impl Pace {
    /// Whether a window gets its frame signal now. `frame` counts the frames of the screen, one of
    /// them takes `length`.
    pub fn is_due(
        &mut self,
        mapped: &Mapped,
        frame: u32,
        length: Option<Duration>,
        now: Duration,
    ) -> bool {
        let Some(mut beat) = self.slow.get(&mapped.id()).copied() else {
            return true;
        };
        // Those that have waited longest come first.
        let most = if self.is_moving { MOST_MOVING } else { MOST };
        let most = length.map_or(1., |length| (length.as_secs_f64() * most).round().max(1.));
        let is_same = |(last, _, end): &(u32, usize, Duration)| *last == frame && now < *end;
        let sent = self.turn.filter(is_same).map_or(0, |(_, sent, _)| sent);
        let is_before = |x: &&Beat| x.is_held && x.next < beat.next;
        let before = self.slow.values().filter(is_before).count();
        let has_turn = sent + before < most as usize;
        // If niri has nothing to send, or will not send it, nothing is held back.
        let is_done = beat.last == Some(frame) || !is_waiting(mapped);
        if is_done {
            beat.is_held = false;
        } else if now >= beat.next && has_turn {
            // It keeps the beat, however late this signal is.
            let beats = (now - beat.next).as_nanos() / beat.interval.as_nanos() + 1;
            beat.next += beat.interval * beats.try_into().unwrap_or(u32::MAX);
            beat.last = Some(frame);
            beat.is_held = false;
            self.turn = Some((frame, sent + 1, now + beat.interval));
        } else {
            let when = if now < beat.next {
                beat.next
            } else {
                now + beat.interval
            };
            self.owed = Some(self.owed.map_or(when, |owed| owed.min(when)));
            self.meter.held += u32::from(!beat.is_held);
            beat.is_held = true;
        }
        self.slow.insert(mapped.id(), beat);
        !beat.is_held
    }

    /// Whether nothing will wake the engine for a signal.
    #[cfg(test)]
    pub fn is_idle(&self) -> bool {
        self.timer.is_none()
    }

    /// How many got their signal after the last frame that brought any.
    #[cfg(test)]
    pub fn sent(&self) -> usize {
        self.turn.map_or(0, |(_, sent, _)| sent)
    }

    /// How many pictures were shown while something moved, and how many were lost there.
    #[cfg(test)]
    pub fn moving(&self) -> (u32, u32) {
        (self.meter.moving, self.meter.lost)
    }

    /// The engine begins to draw a frame.
    pub fn begin(&mut self) {
        let now = Instant::now();
        self.meter.began = Some(now);
        self.meter.since.get_or_insert(now);
    }

    /// A frame was drawn; `is_direct` if a program's own picture went to the screen as it is.
    pub fn drawn(&mut self, is_direct: bool) {
        let meter = &mut self.meter;
        meter.drawn += 1;
        meter.direct += u32::from(is_direct);
        if let Some(began) = meter.began.take() {
            let steps = began.elapsed().as_nanos() / STEP.as_nanos();
            *meter.times.entry(steps as u32).or_default() += 1;
        }
    }

    /// A frame was shown, so many refreshes of the screen after the last one.
    pub fn shown(&mut self, refreshes: u32) {
        let meter = &mut self.meter;
        meter.shown += 1;
        if meter.was_moving {
            meter.moving += 1;
            meter.lost += refreshes.saturating_sub(1);
        }
        meter.was_moving = meter.is_moving;
    }

    /// Writes the numbers since the last time into the log and begins again.
    pub fn meter(&mut self) {
        info!("field meter: {}", self.meter.text());
        self.meter = Meter {
            since: Some(Instant::now()),
            is_moving: self.meter.is_moving,
            ..Default::default()
        };
    }
}

impl Meter {
    fn text(&self) -> String {
        let seconds = self.since.map_or(0, |since| since.elapsed().as_secs());
        // The time that this part of the pictures stayed below.
        let ms = |part: f64| {
            let mut left = (f64::from(self.drawn) * part) as u32;
            let mut times = self.times.iter();
            let last = times.find(|(_, count)| {
                left = left.saturating_sub(**count);
                left == 0
            });
            last.map_or(0., |(steps, _)| {
                (*steps + 1) as f64 * STEP.as_secs_f64() * 1000.
            })
        };
        format!(
            "{seconds} s, {} pictures drawn, {} of them direct, {} shown, {} while something \
             moved, {} lost there, processor half below {:.2} ms, 99% below {:.2} ms, worst below \
             {:.2} ms, {} signals held back",
            self.drawn,
            self.direct,
            self.shown,
            self.moving,
            self.lost,
            ms(0.5),
            ms(0.99),
            ms(1.),
            self.held,
        )
    }
}

/// Whether it is seen and asked for a signal.
fn is_waiting(mapped: &Mapped) -> bool {
    let mut is_waiting = false;
    mapped.window.with_surfaces(|surface, states| {
        is_waiting |= surface_primary_scanout_output(surface, states).is_some() && {
            let mut state = states.cached_state.get::<SurfaceAttributes>();
            !state.current().frame_callbacks.is_empty()
        };
    });
    is_waiting
}

impl State {
    /// Runs after each refresh of the layout: which windows are slow, and the timer for the signals
    /// that were held back. Without it a program could wait for a frame that never comes.
    pub fn refresh_pace(&mut self) {
        if self.niri.layout.tend_pictures() {
            self.niri.queue_redraw_all();
        }

        let layout = &self.niri.layout;
        let client = |mapped: &Mapped| Some(mapped.toplevel().wl_surface().client()?.id());
        // A program may wait in one of its windows for the signal of another one, so it is as fast
        // as its fastest window.
        let mut fast = HashSet::new();
        if !layout.is_overview_open() {
            for ws in layout.monitors().map(|mon| mon.active_workspace_ref()) {
                let in_middle = |mapped: &&Mapped| !ws.field().is_at_rest(&mapped.window);
                fast.extend(ws.windows().filter(in_middle).filter_map(client));
            }
        }

        let pace = &mut self.niri.field.pace;
        let now = get_monotonic_time();
        let old = std::mem::take(&mut pace.slow);
        for (_, _, ws) in layout.workspaces() {
            let Some(settings) = ws.field_settings() else {
                continue;
            };
            for mapped in ws.windows() {
                let is_fast = client(mapped).is_none_or(|client| fast.contains(&client));
                if is_fast || mapped.is_window_cast_target() {
                    continue;
                }
                let interval = Duration::from_secs_f64(1. / settings.rest_rate);
                let beat = old.get(&mapped.id()).copied().unwrap_or_else(|| {
                    // Not all of them in the same frame.
                    pace.count = pace.count.wrapping_add(1);
                    Beat {
                        next: now + interval * (pace.count % 4) / 4,
                        interval,
                        last: None,
                        is_held: false,
                    }
                });
                let beat = Beat { interval, ..beat };
                pace.slow.insert(mapped.id(), beat);
            }
        }
        pace.is_moving = layout.is_field_moving();
        // A picture that waits for the fingers does not come too late.
        pace.meter.is_moving = pace.is_moving && !layout.is_in_fingers();
        pace.meter.was_moving &= pace.meter.is_moving;

        let is_late = |(when, _): &(Duration, _)| pace.owed.is_some_and(|owed| owed < *when);
        if let Some((_, token)) = pace.timer.take_if(|timer| is_late(timer)) {
            self.niri.event_loop.remove(token);
        }
        let Some(owed) = pace.owed.filter(|_| pace.timer.is_none()) else {
            return;
        };
        let timer = Timer::from_duration(owed.saturating_sub(now));
        let res = self.niri.event_loop.insert_source(timer, |_, _, state| {
            let niri = &mut state.niri;
            niri.field.pace.timer = None;
            niri.field.pace.owed = None;
            let monitors_active = niri.monitors_active && state.backend.is_active();
            let outputs: Vec<_> = niri.output_state.keys().cloned().collect();
            for output in outputs {
                niri.send_frame_callbacks(&output, monitors_active);
            }
            TimeoutAction::Drop
        });
        self.niri.field.pace.timer = res.ok().map(|token| (owed, token));
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_meter_counts_right() {
        let mut pace = Pace::default();
        pace.meter.drawn = 100;
        pace.meter.times = [(9, 98), (19, 1), (99, 1)].into();
        // What is lost before something moves is not our fault.
        pace.shown(9);
        pace.meter.is_moving = true;
        for refreshes in [7, 1, 3] {
            pace.shown(refreshes);
        }
        let text = pace.meter.text();
        let end = "0 of them direct, 4 shown, 2 while something moved, 2 lost there, processor \
                   half below 0.50 ms, 99% below 1.00 ms, worst below 5.00 ms, 0 signals held back";
        assert!(text.ends_with(end), "{text}");
    }
}
