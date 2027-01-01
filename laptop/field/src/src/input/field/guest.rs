//! The hand of a guest: somebody who works here from another device of the person.
//!
//! It is neither a real hand nor Astrid's. What it does comes only from the door, over a socket to
//! which this engine goes itself, and it never becomes an event of niri: no shortcut, no question,
//! no sign that somebody sits here. The person always wins, in the same event. What cannot be done
//! now is thrown away and never comes later.
//!
//! Behind the lock the keyboard and the pointer stay with the lock. The program that was left open
//! hears its guest straight from here.

use std::collections::{BTreeMap, VecDeque};
use std::io::{ErrorKind, Read as _, Write as _};
use std::os::unix::net::UnixStream;
use std::path::PathBuf;
use std::time::{Duration, Instant};

use calloop::generic::Generic;
use calloop::timer::{TimeoutAction, Timer};
use calloop::{Interest, Mode, PostAction, RegistrationToken};
use niri_ipc::field::{Guest as Named, GuestState, What};
use serde::Deserialize;
use serde_json::{json, Map, Value};
use smithay::backend::input::{Axis, AxisSource, ButtonState, InputEvent, InputTime, KeyState};
use smithay::desktop::{PopupKind, PopupManager, Window, WindowSurfaceType};
use smithay::input::keyboard::repeat::KeyRepeat;
use smithay::input::keyboard::{xkb, Keycode};
use smithay::input::pointer::{AxisFrame, ButtonEvent, MotionEvent, PointerTarget};
use smithay::output::Output;
use smithay::reexports::rustix::net::{
    connect, socket_with, AddressFamily, SocketAddrUnix, SocketFlags, SocketType,
};
use smithay::reexports::wayland_server::protocol::wl_keyboard::{self, WlKeyboard};
use smithay::reexports::wayland_server::protocol::wl_pointer::WlPointer;
use smithay::reexports::wayland_server::protocol::wl_surface::WlSurface;
use smithay::reexports::wayland_server::Resource as _;
use smithay::utils::{Logical, Point, Scale, Size, SERIAL_COUNTER};

use super::hand::{LOST, PAUSE};
use crate::field::left::which;
use crate::input::backend_ext::NiriInputBackend as InputBackend;
use crate::layout::{HitType, LayoutElement as _};
use crate::niri::{KeyboardFocus, PointContents, PointerVisibility, State};
use crate::render_helpers::RenderTarget;
use crate::utils::{get_monotonic_time, with_toplevel_role};
use crate::window::Mapped;

/// What was said longer ago is not done any more.
const OLD: u64 = 500;
/// Whatever is down goes up when the guest was not heard for so long.
const SILENCE: Duration = Duration::from_secs(1);
/// So often somebody looks whether everything still holds.
const LOOK: Duration = Duration::from_millis(250);
/// So many letters are typed at once, and the next ones after a pause.
const LETTERS: usize = 20;
const LETTERS_PAUSE: Duration = Duration::from_millis(10);
/// The longest line of the door, and how many may wait behind a long text.
const LINE: usize = 8 * 1024;
const LINES: usize = 1000;
const KEYS: usize = 8;

/// These keys, by their numbers in Linux.
const BACKSPACE: u32 = 14;
const TAB: u32 = 15;
const ENTER: u32 = 28;
const SUPER: u32 = 125;

/// The bits of these, the same in every layout.
const SHIFT: u32 = 1;
const CTRL_ALT: u32 = 1 << 2 | 1 << 3;
const NUM: u32 = 1 << 4;
/// Shift and the two that choose further letters: AltGr and its like.
const LEVELS: u32 = SHIFT | 1 << 5 | 1 << 7;

#[derive(Default)]
pub(super) struct Guests {
    door: Option<Door>,
    here: Option<Guest>,
    /// When the person did anything last. Unlike with Astrid, speaking to her counts too.
    pub(super) person: Option<Instant>,
    look: Option<(RegistrationToken, Instant)>,
    letters: Option<Letters>,
    refused: Option<Instant>,
    /// Where a test listens instead of the door. Never the real place.
    #[cfg(test)]
    pub(super) path: Option<PathBuf>,
    /// The screen that they see all of when there are no real pictures.
    #[cfg(test)]
    pub(super) seen: Option<Output>,
}

struct Door {
    stream: UnixStream,
    token: RegistrationToken,
    text: Vec<u8>,
    /// Escape was held. Nobody comes in through this one any more.
    is_shut: bool,
}

struct Guest {
    /// The time in the line that brought them. Every answer names it.
    t: u64,
    device: String,
    name: String,
    /// The only window for them, or else all of this screen.
    window: Option<u64>,
    screen: Option<Output>,
    /// Whether they are behind the lock.
    is_left: bool,
    /// What the door was told last.
    said: Option<Says>,
    /// Whether their window has been brought in.
    has_begun: bool,
    /// The last line that counts.
    heard: Instant,
    /// What waits for the last letter of a text.
    waiting: VecDeque<Word>,
    typed: (Instant, usize),
    /// The keys that are down, each with the surface that heard it.
    keys: Vec<(u32, Option<WlSurface>)>,
    buttons: Vec<u32>,
    /// Where they point: a part of the picture.
    at: Option<(f64, f64)>,
    /// Who knows of their Shift and the like, and what was said of it last.
    told: Option<(WlSurface, [u32; 4])>,
    /// Programs that do not repeat a held key themselves wait for this.
    repeat: KeyRepeat<State>,
    /// Behind the lock: who has the keys, over what the pointer is, and which menus are open.
    focus: Option<WlSurface>,
    over: Option<(WlSurface, Point<f64, Logical>)>,
    menus: Vec<(WlSurface, PopupKind)>,
}

#[derive(Clone, Copy, PartialEq, Debug)]
enum Says {
    Works,
    Waits(&'static str),
    No,
}

/// One line of the door, without its time.
#[derive(Deserialize)]
#[serde(rename_all = "kebab-case")]
enum Word {
    Guest(Option<Who>),
    Key(u32, bool),
    Text(String),
    At(f64, f64),
    Button(usize, bool),
    /// How far the page shall go, as a part of the picture.
    Wheel(f64, f64),
    Held(bool),
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Who {
    device: String,
    name: String,
    #[serde(deserialize_with = "which")]
    window: Option<u64>,
}

/// What the present layout can type, and the state of a keyboard that only the guest has.
struct Letters {
    keymap: xkb::Keymap,
    layout: u32,
    /// The key of each letter, and what has to be down with it.
    all: BTreeMap<char, (u32, u32)>,
    state: xkb::State,
}

/// What is where the guest points.
struct Spot {
    location: Point<f64, Logical>,
    /// How large what the picture shows is.
    shown: Size<f64, Logical>,
    under: PointContents,
    /// Why nothing may be pressed there.
    refused: Option<&'static str>,
}

/// As what a program has to hear a way so that its page goes by it, and how many times as far it
/// goes. What is under the finger shall stay there.
fn pace(app_id: &str, scale: f64) -> (AxisSource, f64) {
    match app_id {
        // By fingers alone it goes a way. With everything else it counts lines of its own letters.
        "firefox" => (AxisSource::Finger, 4.),
        // Three lines for the height of one, in points of the screen.
        "foot" => (AxisSource::Continuous, 3. / scale),
        // GTK 4, which most of the others are.
        _ => (AxisSource::Continuous, 2.5),
    }
}

impl Word {
    /// Whether it is what a door may say. The kinds are right already.
    fn is_good(&self) -> bool {
        match self {
            Word::Text(text) => (1..=500).contains(&text.chars().count()),
            Word::At(x, y) => [x, y].iter().all(|x| (0. ..=1.).contains(*x)),
            Word::Wheel(x, y) => [x, y].iter().all(|x| (-1. ..=1.).contains(*x)),
            Word::Button(button, _) => (1..=3).contains(button),
            Word::Held(is_held) => *is_held,
            Word::Guest(_) | Word::Key(..) => true,
        }
    }
}

impl Guest {
    fn works(&self) -> bool {
        self.said == Some(Says::Works)
    }

    /// Whether the pointer is theirs. With all of the screen they can also leave a private window.
    fn may_point(&self) -> bool {
        self.works() || self.window.is_none() && self.said == Some(Says::Waits("private"))
    }

    fn is_down(&self, key: u32) -> bool {
        self.keys.iter().any(|(down, _)| *down == key)
    }
}

impl Letters {
    fn new(keymap: xkb::Keymap, layout: u32) -> Self {
        let mut all = BTreeMap::new();
        for key in keymap.min_keycode().raw()..=keymap.max_keycode().raw() {
            let code = key.saturating_sub(8);
            // The numbers beside them have keys of their own.
            if !is_key(code) || (71..=83).contains(&code) || matches!(code, 96 | 98) {
                continue;
            }
            let key = Keycode::new(key);
            for level in 0..keymap.num_levels_for_key(key, layout) {
                let &[sym] = keymap.key_get_syms_by_level(key, layout, level) else {
                    continue;
                };
                let letter = char::from_u32(xkb::keysym_to_utf32(sym));
                let Some(letter) = letter.filter(|x| !x.is_control()) else {
                    continue;
                };
                let mut masks = [0; 16];
                let count = keymap.key_get_mods_for_level(key, layout, level, &mut masks);
                // Never one with Caps Lock.
                let mask = masks[..count].iter().find(|mask| *mask & !LEVELS == 0);
                if let Some(mask) = mask {
                    all.entry(letter).or_insert((code, *mask));
                }
            }
        }
        Self {
            state: xkb::State::new(&keymap),
            keymap,
            layout,
            all,
        }
    }

    /// What is down. The numbers beside are numbers, Caps Lock is off, and no key of theirs changes
    /// the layout.
    fn mods(&self) -> [u32; 4] {
        [
            self.state.serialize_mods(xkb::STATE_MODS_DEPRESSED),
            self.state.serialize_mods(xkb::STATE_MODS_LATCHED),
            NUM,
            self.layout,
        ]
    }

    /// The key of a letter, with its Shift and with the guest's own Ctrl and Alt.
    fn find(&self, letter: char) -> Option<(u32, [u32; 4])> {
        let (key, mask) = match letter {
            '\u{8}' => (BACKSPACE, 0),
            '\n' => (ENTER, 0),
            '\t' => (TAB, 0),
            _ => *self.all.get(&letter)?,
        };
        let held = self.state.serialize_mods(xkb::STATE_MODS_DEPRESSED) & CTRL_ALT;
        Some((key, [held | mask, 0, NUM, self.layout]))
    }
}

/// The keys that somebody may press from outside: none for power, sound or the text console, and
/// none that locks.
fn is_key(code: u32) -> bool {
    matches!(code, 1..=57 | 59..=68 | 71..=83 | 86..=88 | 96..=98 | 100 | 102..=111 | SUPER | 127)
}

/// Whether others never see this window in a picture.
fn is_private(mapped: &Mapped) -> bool {
    RenderTarget::Screencast.should_block_out(mapped.rules().block_out_from)
}

/// The door.
impl State {
    #[cfg(test)]
    pub fn call_door_at(&mut self, path: PathBuf) {
        self.niri.field.input.guests.path = Some(path);
        self.call_door();
    }

    /// They see all of the first screen.
    #[cfg(test)]
    pub fn look_at_all(&mut self) {
        let screen = self.niri.global_space.outputs().next().cloned();
        self.niri.field.input.guests.seen = screen;
    }

    /// Any program may say this. It only makes the engine call at the one place where root lets
    /// nobody but the door listen, and it waits for nothing there.
    pub(in crate::input) fn call_door(&mut self) {
        let guests = &mut self.niri.field.input.guests;
        if guests.door.is_some() {
            return;
        }
        #[cfg(not(test))]
        let path = PathBuf::from("/run/astrid/door/hand.sock");
        #[cfg(test)]
        let Some(path) = guests.path.clone() else {
            return;
        };
        let stream = || -> std::io::Result<UnixStream> {
            let flags = SocketFlags::NONBLOCK | SocketFlags::CLOEXEC;
            let socket = socket_with(AddressFamily::UNIX, SocketType::STREAM, flags, None)?;
            connect(&socket, &SocketAddrUnix::new(&path)?)?;
            Ok(socket.into())
        };
        let source = stream().and_then(|stream| Ok((stream.try_clone()?, stream)));
        let (stream, source) = match source {
            Ok(both) => both,
            Err(err) => return debug!("the door does not answer: {err}"),
        };
        let source = Generic::new(source, Interest::READ, Mode::Level);
        let token = self.niri.event_loop.insert_source(source, |_, _, state| {
            if state.hear_door().is_none() {
                state.close_door();
            }
            Ok(PostAction::Continue)
        });
        let Ok(token) = token else {
            return;
        };
        self.niri.field.input.guests.letters = None;
        self.niri.field.input.guests.door = Some(Door {
            stream,
            token,
            text: vec![],
            is_shut: false,
        });
        // It is told first what can be typed here.
        self.refresh_letters();
    }

    /// Reads what has come. `None` when it is gone, or says something that no door says.
    fn hear_door(&mut self) -> Option<()> {
        let mut some = [0; LINE];
        // The rest comes right after this, so nobody else has to wait for it.
        for _ in 0..8 {
            let door = self.niri.field.input.guests.door.as_mut()?;
            match door.stream.read(&mut some) {
                Ok(0) => return None,
                Ok(count) => door.text.extend_from_slice(&some[..count]),
                Err(err) if err.kind() == ErrorKind::WouldBlock => return Some(()),
                Err(err) if err.kind() == ErrorKind::Interrupted => continue,
                Err(_) => return None,
            }
            while let Some(end) = door_text(self)?.iter().position(|x| *x == b'\n') {
                let mut line: Vec<u8> = door_text(self)?.drain(..=end).collect();
                line.pop();
                if line.len() > LINE {
                    return None;
                }
                self.hear_line(&line)?;
            }
            if door_text(self)?.len() > LINE {
                return None;
            }
        }
        Some(())
    }

    fn hear_line(&mut self, line: &[u8]) -> Option<()> {
        let mut line: Map<String, Value> = serde_json::from_slice(line).ok()?;
        let t = line.remove("t")?.as_u64()?;
        let word: Word = serde_json::from_value(Value::Object(line)).ok()?;
        if !word.is_good() {
            return None;
        }
        // Whoever comes or goes counts at any time. After a pause of this engine somebody would
        // stay here for ever.
        if let Word::Guest(who) = word {
            self.new_guest(t, who);
            return Some(());
        }
        let now = get_monotonic_time().as_millis() as u64;
        if now.checked_sub(t).is_none_or(|age| age > OLD) {
            return Some(());
        }
        if let Some(guest) = &mut self.niri.field.input.guests.here {
            guest.heard = Instant::now();
            if guest.waiting.len() < LINES {
                guest.waiting.push_back(word);
            }
            self.refresh_guest(true);
        }
        Some(())
    }

    fn close_door(&mut self) {
        self.end_guest();
        if let Some(door) = self.niri.field.input.guests.door.take() {
            self.niri.event_loop.remove(door.token);
        }
    }

    fn tell_door(&mut self, line: Value) {
        let Some(door) = &mut self.niri.field.input.guests.door else {
            return;
        };
        let line = format!("{line}\n");
        // One that hangs does not read. Nobody waits for it.
        let res = door.stream.write(line.as_bytes());
        if res.ok() != Some(line.len()) {
            self.close_door();
        }
    }

    /// At most one a second.
    fn refuse(&mut self, why: &'static str) {
        let guests = &mut self.niri.field.input.guests;
        let last = guests.refused;
        if last.is_some_and(|last| last.elapsed() < SILENCE) {
            return;
        }
        guests.refused = Some(Instant::now());
        if let Some(t) = guests.here.as_ref().map(|guest| guest.t) {
            self.tell_door(json!({ "refused": why, "t": t }));
        }
    }

    /// Tells the door which letters there are, whenever that has changed.
    fn refresh_letters(&mut self) {
        if self.niri.field.input.guests.door.is_none() {
            return;
        }
        // What a program brings along to type is not the layout of this laptop.
        if self.has_guest() || self.niri.field.input.guests.letters.is_none() {
            self.restore_configured_keymap();
        } else if self.niri.virtual_keyboard_keymap.is_some() {
            return;
        }
        let keyboard = self.niri.seat.get_keyboard().unwrap();
        let (keymap, layout) = keyboard.with_xkb_state(self, |context| {
            let xkb = context.xkb().lock().unwrap();
            // SAFETY: it stays on this thread, where the keyboard is as well.
            (unsafe { xkb.keymap() }.clone(), xkb.active_layout().0)
        });
        let letters = &self.niri.field.input.guests.letters;
        let is_same = |known: &Letters| {
            known.keymap.get_raw_ptr() == keymap.get_raw_ptr() && known.layout == layout
        };
        if letters.as_ref().is_some_and(is_same) {
            return;
        }
        // What is down was a key of the old layout.
        self.lift_guest();
        let new = Letters::new(keymap, layout);
        let all: String = new.all.keys().take(4000).collect();
        self.niri.field.input.guests.letters = Some(new);
        self.tell_door(json!({ "letters": all }));
    }
}

fn door_text(state: &mut State) -> Option<&mut Vec<u8>> {
    let door = state.niri.field.input.guests.door.as_mut();
    door.map(|door| &mut door.text)
}

/// Who is here, and whether they may do anything.
impl State {
    fn guest(&mut self) -> Option<&mut Guest> {
        self.niri.field.input.guests.here.as_mut()
    }

    pub(super) fn has_guest(&self) -> bool {
        self.niri.field.input.guests.here.is_some()
    }

    fn new_guest(&mut self, t: u64, who: Option<Who>) {
        // Another one takes the place of whoever was there.
        self.end_guest();
        let Some(Who {
            device,
            name,
            window,
        }) = who
        else {
            return;
        };
        #[cfg(feature = "xdp-gnome-screencast")]
        let screen = self.niri.eyes_screen().filter(|_| window.is_none());
        #[cfg(not(feature = "xdp-gnome-screencast"))]
        let screen = None;
        #[cfg(test)]
        let screen = screen.or(self.niri.field.input.guests.seen.clone());
        self.niri.field.input.guests.here = Some(Guest {
            t,
            device,
            name,
            window,
            screen,
            is_left: !self.niri.is_open(),
            said: None,
            has_begun: false,
            heard: Instant::now(),
            waiting: VecDeque::new(),
            typed: (Instant::now(), 0),
            keys: vec![],
            buttons: vec![],
            at: None,
            told: None,
            repeat: KeyRepeat::new(self.niri.event_loop.clone()),
            focus: None,
            over: None,
            menus: vec![],
        });
        self.refresh_guest(true);
        if self.has_guest() {
            // There is one window with the keys, and it is not hers now.
            self.let_go();
        }
    }

    /// Whether the keys of this guest get anywhere now.
    fn may_work(&self, guest: &Guest) -> Says {
        let niri = &self.niri;
        let is_shut = niri.field.input.guests.door.as_ref();
        let is_shut = is_shut.is_none_or(|door| door.is_shut);
        if is_shut || !self.has_hand() || guest.is_left == niri.is_open() {
            return Says::No;
        }
        let is_left = |left: crate::field::left::Open| {
            left.work && left.id == guest.device && left.holds(guest.window)
        };
        if guest.is_left && !niri.left().is_some_and(is_left) {
            return Says::No;
        }
        let window = self.field_window(guest.window);
        let window = window.filter(|_| guest.window.is_some());
        let is_there = match (&window, &guest.screen) {
            (Some(window), _) => !self.is_thrown_away(window),
            (None, Some(screen)) => niri.global_space.output_geometry(screen).is_some(),
            (None, None) => false,
        };
        if !is_there {
            return Says::No;
        }

        let keyboard = niri.seat.get_keyboard().unwrap();
        let is_down = !niri.field.input.hand.buttons.is_empty()
            || !keyboard.pressed_keys().is_empty()
            || niri.layout.is_in_fingers();
        let pause = if is_down { LOST } else { PAUSE };
        let person = niri.field.input.guests.person;
        if person.is_some_and(|last| last.elapsed() < pause) {
            return Says::Waits("busy");
        }
        let focus = match self.desktop_focus() {
            KeyboardFocus::Layout { surface } => surface,
            // From afar nobody has them. A click calls a window.
            KeyboardFocus::Overview => None,
            _ => return Says::Waits("question"),
        };
        let focus = focus.and_then(|x| niri.layout.find_window_and_output(&x));
        let focus = focus.map(|(mapped, _)| mapped);
        if window.is_some() && window.as_ref() != focus.map(|mapped| &mapped.window) {
            return Says::Waits("other");
        }
        if focus.is_some_and(is_private) {
            return Says::Waits("private");
        }
        Says::Works
    }

    /// Runs with each line of the door, with each event of the person, after each refresh and by
    /// the clock. Only a line and the clock may bring a window in.
    pub(super) fn refresh_guest(&mut self, may_begin: bool) {
        self.refresh_letters();
        loop {
            let Some(says) = self.say(may_begin) else {
                break;
            };
            let guest = self.guest().unwrap();
            let Some(word) = guest.waiting.pop_front() else {
                break;
            };
            match word {
                Word::Text(text) => {
                    if let Some(rest) = self.type_text(text) {
                        // Whoever stopped them while they typed has stopped the rest as well.
                        if let Some(guest) = self.guest().filter(|guest| guest.works()) {
                            guest.waiting.push_front(Word::Text(rest));
                        }
                        break;
                    }
                }
                Word::Key(key, is_down) => self.press_key(key, is_down),
                Word::At(x, y) => self.point(says, (x, y)),
                Word::Button(button, is_down) => {
                    self.press_button([0x110, 0x112, 0x111][button - 1], is_down);
                }
                Word::Wheel(x, y) => self.turn_wheel(x, y),
                Word::Held(_) | Word::Guest(_) => (),
            }
        }
        self.look_again();
    }

    /// Tells the door how it stands, and lets go of everything unless they may go on. `None` when
    /// nobody is here.
    fn say(&mut self, may_begin: bool) -> Option<Says> {
        let guest = self.niri.field.input.guests.here.as_ref()?;
        let mut says = self.may_work(guest);
        // Their window comes in once nobody else is busy. After that it is their own click that
        // brings it back.
        if says == Says::Waits("other") && !guest.has_begun {
            says = guest.said.unwrap_or(Says::Waits("busy"));
            if may_begin {
                says = self.bring_in();
                self.guest()?.has_begun = true;
            }
        }
        // Whoever gets the keyboard hears first what the person holds down.
        let focus = self.niri.keyboard_focus.surface().cloned();
        let guest = self.guest()?;
        guest
            .told
            .take_if(|(surface, _)| !guest.is_left && focus.as_ref() != Some(surface));
        guest.has_begun |= says == Says::Works;
        let last = guest.said.replace(says);
        if last != Some(says) {
            if last.is_some() && says != Says::Works {
                self.stop_guest();
            }
            let t = self.guest()?.t;
            self.tell_door(match says {
                Says::Works => json!({ "state": "works", "t": t }),
                Says::Waits(why) => json!({ "state": "waits", "why": why, "t": t }),
                Says::No => json!({ "state": "no", "t": t }),
            });
            self.niri.queue_redraw_all();
        }
        if says == Says::No {
            self.end_guest();
            return None;
        }
        self.focus_left();
        self.guest().map(|_| says)
    }

    /// Calls the window of the guest into the middle, with the keys, as Astrid's hold does.
    fn bring_in(&mut self) -> Says {
        let id = self.guest().and_then(|guest| guest.window);
        if let Some(window) = self.field_window(id).filter(|_| id.is_some()) {
            self.niri.layout.close_overview();
            self.focus_window(&window);
            self.niri.layout.arrange();
            self.update_keyboard_focus();
        }
        let guest = self.niri.field.input.guests.here.as_ref();
        guest.map_or(Says::No, |guest| self.may_work(guest))
    }

    /// Looks again in time, also while only a picture of what was left open goes out.
    fn look_again(&mut self) {
        let person = self.niri.field.input.guests.person;
        #[cfg(feature = "xdp-gnome-screencast")]
        let has_eye = self.niri.has_eye_behind_the_lock();
        #[cfg(not(feature = "xdp-gnome-screencast"))]
        let has_eye = false;
        let is_silent = |guest: &mut Guest| guest.heard.elapsed() >= SILENCE;
        if self.guest().is_some_and(is_silent) {
            self.lift_guest();
        }
        let after = match self.guest() {
            Some(guest) => {
                let silence = SILENCE.saturating_sub(guest.heard.elapsed());
                let busy = person.map_or(LOOK, |last| PAUSE.saturating_sub(last.elapsed()));
                let letters = if guest.waiting.is_empty() {
                    LOOK
                } else {
                    LETTERS_PAUSE
                };
                let soon = [silence, busy, letters].into_iter();
                soon.filter(|after| !after.is_zero()).fold(LOOK, Ord::min)
            }
            None if has_eye => LOOK,
            None => return,
        };
        let next = Instant::now() + after.max(Duration::from_millis(1));
        let look = &mut self.niri.field.input.guests.look;
        if look.as_ref().is_some_and(|(_, when)| *when <= next) {
            return;
        }
        if let Some((token, _)) = look.take() {
            self.niri.event_loop.remove(token);
        }
        let timer = Timer::from_deadline(next);
        let timer = self.niri.event_loop.insert_source(timer, |_, _, state| {
            state.niri.field.input.guests.look = None;
            state.refresh_guest(true);
            TimeoutAction::Drop
        });
        self.niri.field.input.guests.look = timer.ok().map(|token| (token, next));
    }

    /// A real device says something. Returns whether that took the keys from a guest.
    pub(super) fn makes_way<I: InputBackend>(&mut self, event: &InputEvent<I>) -> bool {
        if matches!(
            event,
            InputEvent::DeviceAdded { .. }
                | InputEvent::DeviceRemoved { .. }
                | InputEvent::SwitchToggle { .. }
                | InputEvent::Special(_)
        ) {
            return false;
        }
        self.niri.field.input.guests.person = Some(Instant::now());
        let had_keys = self.guest().is_some_and(|guest| guest.works());
        self.refresh_guest(false);
        had_keys
    }

    /// Nobody may be here now, whatever the file or the door says: the screen locks or opens, or
    /// Escape was held.
    pub fn guest_out(&mut self) {
        if let Some(guest) = self.guest() {
            let t = guest.t;
            self.end_guest();
            self.tell_door(json!({ "state": "no", "t": t }));
        }
    }

    /// The same, and no other one comes in through this door.
    pub(super) fn shut_out(&mut self) {
        if let Some(door) = &mut self.niri.field.input.guests.door {
            door.is_shut = true;
        }
        self.guest_out();
    }

    fn end_guest(&mut self) {
        self.stop_guest();
        if self.niri.field.input.guests.here.take().is_some() {
            self.niri.queue_redraw_all();
        }
    }

    /// Lets go of everything, and what has waited does not come any more.
    fn stop_guest(&mut self) {
        self.lift_guest();
        self.take_left(None);
        let Some(guest) = self.guest() else {
            return;
        };
        guest.waiting.clear();
        if guest.at.take().is_some() && !guest.is_left {
            // Now the pointer is over what one sees there.
            self.update_pointer_contents();
        }
    }

    /// Lets go of what they hold down.
    fn lift_guest(&mut self) {
        let Some(guest) = self.guest() else {
            return;
        };
        let (keys, buttons) = (
            std::mem::take(&mut guest.keys),
            std::mem::take(&mut guest.buttons),
        );
        let (told, is_left) = (guest.told.take(), guest.is_left);
        guest.repeat.stop();
        for (key, surface) in &keys {
            self.send_key(surface.as_ref(), *key, wl_keyboard::KeyState::Released);
        }
        if is_left {
            for button in buttons {
                self.send_button(button, ButtonState::Released);
            }
        } else {
            self.release_buttons(buttons);
        }
        if let Some(letters) = &mut self.niri.field.input.guests.letters {
            letters.state = xkb::State::new(&letters.keymap);
        }
        match told {
            // The program gets back what is really down.
            Some(_) if !is_left => {
                let keyboard = self.niri.seat.get_keyboard().unwrap();
                keyboard.advertise_modifier_state(self);
            }
            Some((surface, [.., layout])) => self.send_mods(&surface, [0, 0, 0, layout]),
            None => (),
        }
        if keys.iter().any(|(key, _)| *key == SUPER) {
            self.end_walk();
        }
    }

    /// The thing with the keys of the guest. Its frame stays there while they wait.
    pub(super) fn guest_thing(&self) -> Option<Window> {
        let guest = self.niri.field.input.guests.here.as_ref()?;
        let window = match guest.window {
            Some(id) => self.field_window(Some(id))?,
            None => {
                let KeyboardFocus::Layout { surface } = self.desktop_focus() else {
                    return None;
                };
                let layout = &self.niri.layout;
                layout.find_window_and_output(&surface?)?.0.window.clone()
            }
        };
        self.thing_of(&window)
    }

    /// What the shell is told of them.
    pub fn named_guest(&self) -> Option<Named> {
        let guest = self.niri.field.input.guests.here.as_ref()?;
        let thing = self.guest_thing();
        let mut windows = self.niri.layout.windows().map(|(_, mapped)| mapped);
        let mapped = windows.find(|mapped| Some(&mapped.window) == thing.as_ref());
        let mapped = mapped.filter(|mapped| !is_private(mapped));
        Some(Named {
            window: mapped.map(|mapped| mapped.id().get()),
            name: guest.name.clone(),
            state: if guest.works() {
                GuestState::Works
            } else {
                GuestState::Waits
            },
        })
    }
}

/// The keyboard.
impl State {
    /// Who hears their keys: whoever would have the keyboard, were it not for a lock.
    fn guest_focus(&self) -> Option<WlSurface> {
        let guest = self.niri.field.input.guests.here.as_ref()?;
        match self.desktop_focus() {
            KeyboardFocus::Layout { surface } if guest.works() => surface,
            _ => None,
        }
    }

    pub(super) fn is_guests_super_down(&self) -> bool {
        let guest = self.niri.field.input.guests.here.as_ref();
        guest.is_some_and(|guest| guest.is_down(SUPER))
    }

    fn press_key(&mut self, key: u32, is_down: bool) {
        let keyboard = self.niri.seat.get_keyboard().unwrap();
        let Some(guest) = self.guest() else {
            return;
        };
        if !is_down {
            let Some(place) = guest.keys.iter().position(|(down, _)| *down == key) else {
                return;
            };
            let (_, surface) = guest.keys.remove(place);
            let (code, time) = (Keycode::new(key + 8), InputTime::now());
            let released = KeyState::Released;
            guest
                .repeat
                .key_event(&keyboard, code, released, time, |_, _, _| ());
            if key == SUPER {
                self.end_walk();
            }
            if surface.is_some() {
                self.send_key(surface.as_ref(), key, wl_keyboard::KeyState::Released);
                self.move_key(key, xkb::KeyDirection::Up);
            }
            return;
        }
        if !is_key(key) || guest.is_down(key) || guest.keys.len() >= KEYS || !guest.may_point() {
            return;
        }
        // No program hears of their Super, nor of what is pressed with it.
        if key == SUPER || guest.is_down(SUPER) {
            guest.keys.push((key, None));
            return self.walk(key);
        }
        let Some(surface) = self.guest_focus() else {
            return;
        };
        // What the program knows of Shift may still be the person's.
        let letters = self.niri.field.input.guests.letters.as_ref();
        if let Some(mods) = letters.map(Letters::mods) {
            self.tell_mods(&surface, mods);
        }
        self.send_key(Some(&surface), key, wl_keyboard::KeyState::Pressed);
        self.move_key(key, xkb::KeyDirection::Down);
        self.niri.field.input.typed = Some(Instant::now());
        let Some(guest) = self.guest() else {
            return;
        };
        guest.keys.push((key, Some(surface.clone())));
        let (code, time) = (Keycode::new(key + 8), InputTime::now());
        guest
            .repeat
            .key_event(&keyboard, code, KeyState::Pressed, time, {
                move |state, _, _| {
                    let is_down = state.guest().is_some_and(|guest| guest.is_down(key));
                    if is_down && state.guest_focus().as_ref() == Some(&surface) {
                        state.send_key(Some(&surface), key, wl_keyboard::KeyState::Repeated);
                    }
                }
            });
    }

    /// With all of the screen, Super and Tab or a number call another window. Nothing else does
    /// anything with Super.
    fn walk(&mut self, key: u32) {
        const HOMES: [What; 9] = [
            What::Home1,
            What::Home2,
            What::Home3,
            What::Home4,
            What::Home5,
            What::Home6,
            What::Home7,
            What::Home8,
            What::Home9,
        ];
        let what = match key {
            TAB => What::Tab,
            2..=10 => HOMES[key as usize - 2],
            _ => return,
        };
        if self.guest().is_some_and(|guest| guest.window.is_none()) {
            self.do_field(what, None, None);
            self.niri.layout.arrange();
            self.update_keyboard_focus();
        }
    }

    /// Their Shift goes down or up.
    fn move_key(&mut self, key: u32, direction: xkb::KeyDirection) {
        let Some(letters) = &mut self.niri.field.input.guests.letters else {
            return;
        };
        letters.state.update_key(Keycode::new(key + 8), direction);
        let mods = letters.mods();
        if let Some(surface) = self.guest_focus() {
            self.tell_mods(&surface, mods);
        }
    }

    /// Types as much as may be typed at once. Returns the rest.
    fn type_text(&mut self, text: String) -> Option<String> {
        if !self.guest()?.may_point() {
            return None;
        }
        let mut rest = text.chars();
        while !rest.as_str().is_empty() {
            let guest = self.guest()?;
            if guest.typed.0.elapsed() >= LETTERS_PAUSE {
                guest.typed = (Instant::now(), 0);
            }
            if guest.typed.1 == LETTERS {
                return Some(rest.collect());
            }
            guest.typed.1 += 1;
            let letter = rest.next()?;
            if guest.is_down(SUPER) {
                match letter {
                    '1'..='9' => self.walk(letter as u32 - '1' as u32 + 2),
                    '\t' => self.walk(TAB),
                    _ => (),
                }
                continue;
            }
            // Before each one: the last letter may have been one too many.
            let letters = self.niri.field.input.guests.letters.as_ref();
            let found = letters.and_then(|letters| Some((letters.find(letter)?, letters.mods())));
            let (Some(((key, mods), after)), Some(surface)) = (found, self.guest_focus()) else {
                continue;
            };
            self.tell_mods(&surface, mods);
            self.send_key(Some(&surface), key, wl_keyboard::KeyState::Pressed);
            self.send_key(Some(&surface), key, wl_keyboard::KeyState::Released);
            self.tell_mods(&surface, after);
            self.niri.field.input.typed = Some(Instant::now());
        }
        None
    }

    fn keyboards_of(&self, surface: &WlSurface) -> Vec<WlKeyboard> {
        let keyboard = self.niri.seat.get_keyboard().unwrap();
        let client = surface.client();
        let all = client.iter().flat_map(|x| keyboard.client_keyboards(x));
        all.collect()
    }

    /// Straight to the program, if it still has the keys. One that has lost them has let go by
    /// itself.
    fn send_key(&mut self, surface: Option<&WlSurface>, key: u32, state: wl_keyboard::KeyState) {
        let Some(surface) = surface.filter(|x| self.has_guests_keys(x)) else {
            return;
        };
        let is_repeated = state == wl_keyboard::KeyState::Repeated;
        let time = InputTime::now().millis();
        for keyboard in self.keyboards_of(surface) {
            if !is_repeated || keyboard.version() >= 10 {
                keyboard.key(SERIAL_COUNTER.next_serial().into(), time, key, state);
            }
        }
    }

    fn has_guests_keys(&self, surface: &WlSurface) -> bool {
        let guest = self.niri.field.input.guests.here.as_ref();
        if guest.is_some_and(|guest| guest.is_left) {
            return guest.and_then(|guest| guest.focus.as_ref()) == Some(surface);
        }
        self.niri.keyboard_focus.surface() == Some(surface)
    }

    fn tell_mods(&mut self, surface: &WlSurface, mods: [u32; 4]) {
        let new = Some((surface.clone(), mods));
        let Some(guest) = self.guest().filter(|guest| guest.told != new) else {
            return;
        };
        guest.told = new;
        self.send_mods(surface, mods);
    }

    fn send_mods(&self, surface: &WlSurface, [down, latched, locked, layout]: [u32; 4]) {
        for keyboard in self.keyboards_of(surface) {
            let serial = SERIAL_COUNTER.next_serial().into();
            keyboard.modifiers(serial, down, latched, locked, layout);
        }
    }
}

/// The pointer. On an open screen it is the one that everybody sees, so menus and dragging work as
/// always.
impl State {
    /// `location` is where the pointer stands, if it shall not go anywhere.
    fn guest_spot(&self, location: Option<Point<f64, Logical>>) -> Option<Spot> {
        let niri = &self.niri;
        let guest = niri.field.input.guests.here.as_ref()?;
        // The last row is still on the screen.
        let (x, y) = guest.at.map(|(x, y)| (x.min(0.9999), y.min(0.9999)))?;
        let mut refused = None;
        let (location, shown, under) = if let Some(id) = guest.window {
            let mut windows = niri.layout.windows();
            let (mon, mapped) = windows.find(|(_, mapped)| mapped.id().get() == id)?;
            let output = mon?.output();
            // What the picture of this window shows.
            let scale = Scale::from(output.current_scale().fractional_scale());
            let shown = mapped.capture_bbox(scale).to_f64().to_logical(scale);
            let point = shown.loc + Point::from((x * shown.size.w, y * shown.size.h));
            let corner = niri.global_space.output_geometry(output)?.loc.to_f64();
            let drawn = niri.layout.point_of(&mapped.window, point);
            let pointer = niri.seat.get_pointer().unwrap();
            let location = location
                .or(drawn.map(|drawn| corner + drawn))
                .unwrap_or_else(|| pointer.current_location());
            let surface = mapped.window.surface_under(point, WindowSurfaceType::ALL);
            let surface = surface.filter(|_| !is_private(mapped));
            let win_pos = location - corner - point;
            let under = PointContents {
                output: Some(output.clone()),
                surface: surface.map(|(surface, at)| (surface, location - point + at.to_f64())),
                window: Some((mapped.window.clone(), HitType::Input { win_pos })),
                ..PointContents::default()
            };
            refused = is_private(mapped).then_some("private");
            (location, shown.size, under)
        } else {
            let screen = niri.global_space.output_geometry(guest.screen.as_ref()?)?;
            let screen = screen.to_f64();
            let point = Point::from((x * screen.size.w, y * screen.size.h));
            let location = location.unwrap_or(screen.loc + point);
            let mut under = niri.contents_at(location, false);
            let window = under.window.as_ref().map(|(window, _)| window);
            let mut windows = niri.layout.windows().map(|(_, mapped)| mapped);
            if under.layer.is_some() {
                refused = Some("question");
            } else if windows.any(|x| Some(&x.window) == window && is_private(x)) {
                refused = Some("private");
            }
            if refused.is_some() {
                under.surface = None;
                under.layer = None;
            }
            (location, screen.size, under)
        };
        Some(Spot {
            location,
            shown,
            under,
            refused,
        })
    }

    /// What the pointer of the screen is over. While a guest has it, that is nothing they may not
    /// touch.
    pub fn pointer_under(&self, location: Point<f64, Logical>) -> PointContents {
        let guest = self.niri.field.input.guests.here.as_ref();
        let is_theirs = guest.is_some_and(|guest| !guest.is_left && guest.may_point());
        let spot = self.guest_spot(Some(location)).filter(|_| is_theirs);
        spot.map_or_else(|| self.niri.contents_under(location), |spot| spot.under)
    }

    fn point(&mut self, says: Says, at: (f64, f64)) {
        let Some(guest) = self.guest() else {
            return;
        };
        if guest.may_point() {
            guest.at = Some(at);
            self.move_pointer();
        } else if says == Says::Waits("other") {
            // For the click that brings their window back.
            guest.at = Some(at);
        }
    }

    fn move_pointer(&mut self) {
        // Over the Line or a question the pointer does not even move, or something would light up.
        let spot = self.guest_spot(None);
        let Some(spot) = spot.filter(|spot| spot.refused != Some("question")) else {
            return;
        };
        if self.guest().is_some_and(|guest| guest.is_left) {
            self.hover(&spot);
        } else {
            self.niri.pointer_visibility = PointerVisibility::Visible;
            self.niri.tablet_cursor_location = None;
            self.move_cursor(spot.location);
            self.niri.queue_redraw_all();
        }
    }

    fn press_button(&mut self, button: u32, is_down: bool) {
        let Some(guest) = self.guest() else {
            return;
        };
        let place = guest.buttons.iter().position(|down| *down == button);
        if let Some(place) = place.filter(|_| !is_down) {
            guest.buttons.remove(place);
            return self.send_button(button, ButtonState::Released);
        }
        if !is_down || place.is_some() {
            return;
        }
        if guest.said == Some(Says::Waits("other")) {
            // The picture shows their window alone, so that is where they click.
            self.bring_in();
            self.say(false);
            self.move_pointer();
        }
        let Some(guest) = self.guest().filter(|guest| guest.may_point()) else {
            return;
        };
        let is_everywhere = guest.window.is_none();
        let Some(spot) = self.guest_spot(None) else {
            return;
        };
        if let Some(why) = spot.refused {
            return self.refuse(why);
        }
        if is_everywhere {
            if let Some((window, _)) = &spot.under.window {
                self.niri.layout.close_overview();
                self.niri.layout.activate_window(window);
                self.niri.layout.arrange();
                self.niri.queue_redraw_all();
            }
            self.update_keyboard_focus();
            self.focus_left();
        }
        self.look_under(&spot);
        if let Some(guest) = self.guest() {
            guest.buttons.push(button);
        }
        self.send_button(button, ButtonState::Pressed);
    }

    fn turn_wheel(&mut self, x: f64, y: f64) {
        if !self.guest().is_some_and(|guest| guest.may_point()) {
            return;
        }
        let Some(spot) = self.guest_spot(None) else {
            return;
        };
        if let Some(why) = spot.refused {
            return self.refuse(why);
        }
        self.look_under(&spot);
        let windows = self.niri.layout.windows();
        let window = spot.under.window.as_ref().map(|(window, _)| window);
        let mapped = { windows }.find(|(_, mapped)| Some(&mapped.window) == window);
        let app_id = mapped.and_then(|(_, mapped)| {
            with_toplevel_role(mapped.toplevel(), |role| role.app_id.clone())
        });
        let scale = spot.under.output.as_ref();
        let scale = scale.map_or(1., |output| output.current_scale().fractional_scale());
        let (source, pace) = pace(app_id.as_deref().unwrap_or_default(), scale);
        let frame = || AxisFrame::new(InputTime::now()).source(source);
        self.send_wheel(
            frame()
                .value(Axis::Horizontal, x * spot.shown.w / pace)
                .value(Axis::Vertical, y * spot.shown.h / pace),
        );
        if source == AxisSource::Finger {
            // Each way ends at once, so that the page does not run on.
            self.send_wheel(frame().stop(Axis::Horizontal).stop(Axis::Vertical));
        }
    }

    fn send_wheel(&mut self, frame: AxisFrame) {
        if self.guest().is_some_and(|guest| guest.is_left) {
            self.with_left(|surface, seat, state| {
                PointerTarget::axis(surface, seat, state, frame);
            });
        } else {
            let pointer = self.niri.seat.get_pointer().unwrap();
            pointer.axis(self, frame);
            pointer.frame(self);
        }
    }

    /// Something may have opened there since they pointed at it.
    fn look_under(&mut self, spot: &Spot) {
        let surface = |over: &Option<(WlSurface, _)>| over.as_ref().map(|over| over.0.clone());
        match self.guest() {
            Some(guest) if guest.is_left => {
                if surface(&guest.over) != surface(&spot.under.surface) {
                    self.hover(spot);
                }
            }
            _ => _ = self.update_pointer_contents(),
        }
    }

    fn send_button(&mut self, button: u32, state: ButtonState) {
        let event = ButtonEvent {
            button,
            state,
            serial: SERIAL_COUNTER.next_serial(),
            time: InputTime::now(),
        };
        if self.guest().is_some_and(|guest| guest.is_left) {
            self.with_left(|surface, seat, state| {
                PointerTarget::button(surface, seat, state, &event);
            });
        } else {
            let pointer = self.niri.seat.get_pointer().unwrap();
            pointer.button(self, &event);
            pointer.frame(self);
        }
    }
}

/// Behind the lock.
impl State {
    /// The program under the pointer of the guest hears something. It is not the pointer of the
    /// seat: that one stays with the lock.
    fn with_left(
        &mut self,
        send: impl FnOnce(&WlSurface, &smithay::input::Seat<State>, &mut State),
    ) {
        let over = self.guest().and_then(|guest| guest.over.clone());
        if let Some((surface, _)) = over {
            let seat = self.niri.seat.clone();
            send(&surface, &seat, self);
            PointerTarget::frame(&surface, &seat, self);
        }
    }

    fn pointers_of(&self, surface: &WlSurface) -> Vec<WlPointer> {
        let pointer = self.niri.seat.get_pointer().unwrap();
        let client = surface.client();
        let all = client.iter().flat_map(|x| pointer.client_pointers(x));
        all.collect()
    }

    fn hover(&mut self, spot: &Spot) {
        let Some(guest) = self.guest() else {
            return;
        };
        let last = guest.over.clone();
        // What is dragged out of a surface still belongs to it.
        let over = match &last {
            Some(last) if !guest.buttons.is_empty() => Some(last.clone()),
            _ => spot.under.surface.clone(),
        };
        guest.over.clone_from(&over);
        let was_over = last.as_ref().map(|(surface, _)| surface);
        let is_over = over.as_ref().map(|(surface, _)| surface);
        if was_over != is_over {
            self.leave(was_over);
        }
        let Some((surface, corner)) = &over else {
            return;
        };
        let point = spot.location - *corner;
        if was_over == is_over {
            let event = MotionEvent {
                location: point,
                serial: SERIAL_COUNTER.next_serial(),
                time: InputTime::now(),
            };
            return self.with_left(|surface, seat, state| {
                PointerTarget::motion(surface, seat, state, &event);
            });
        }
        for pointer in self.pointers_of(surface) {
            let serial = SERIAL_COUNTER.next_serial().into();
            pointer.enter(serial, surface, point.x, point.y);
            if pointer.version() >= 5 {
                pointer.frame();
            }
        }
    }

    fn leave(&self, surface: Option<&WlSurface>) {
        let Some(surface) = surface else {
            return;
        };
        for pointer in self.pointers_of(surface) {
            pointer.leave(SERIAL_COUNTER.next_serial().into(), surface);
            if pointer.version() >= 5 {
                pointer.frame();
            }
        }
    }

    /// The window with the guest's keys believes that it has the keyboard.
    fn focus_left(&mut self) {
        if self.guest().is_some_and(|guest| guest.is_left) {
            let focus = self.guest_focus();
            self.take_left(focus);
        }
    }

    /// Whoever loses the keys loses the menus too, as always.
    fn take_left(&mut self, to: Option<WlSurface>) {
        let Some(guest) = self.guest().filter(|guest| guest.focus != to) else {
            return;
        };
        let last = std::mem::replace(&mut guest.focus, to.clone());
        guest.told = None;
        let menus = std::mem::take(&mut guest.menus);
        let over = guest.over.take_if(|_| to.is_none());
        for (root, menu) in menus {
            let _ = PopupManager::dismiss_popup(&root, &menu);
        }
        self.leave(over.as_ref().map(|(surface, _)| surface));
        if let Some(surface) = last {
            for keyboard in self.keyboards_of(&surface) {
                keyboard.leave(SERIAL_COUNTER.next_serial().into(), &surface);
            }
        }
        let letters = self.niri.field.input.guests.letters.as_ref();
        let mods = letters.map(Letters::mods);
        if let Some((surface, mods)) = to.zip(mods) {
            for keyboard in self.keyboards_of(&surface) {
                keyboard.enter(SERIAL_COUNTER.next_serial().into(), &surface, vec![]);
            }
            self.tell_mods(&surface, mods);
        }
    }

    /// A window behind the lock opens a menu. It stays open if the guest works there. It asks for
    /// the keys, and never gets them: they are the lock's.
    pub fn keeps_menu(&mut self, root: &WlSurface, menu: &PopupKind) -> bool {
        let guest = self.guest();
        let guest = guest.filter(|guest| guest.focus.as_ref() == Some(root));
        guest
            .map(|guest| guest.menus.push((root.clone(), menu.clone())))
            .is_some()
    }
}
