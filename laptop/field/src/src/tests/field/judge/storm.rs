//! Everything at once: screens that come and go, settings that change, programs that die, dialogs
//! in rings, fullscreen, lock, and the hands of the person on all devices meanwhile.

use smithay::output::{Output, Scale};
use smithay::reexports::wayland_protocols::ext::session_lock::v1::client::ext_session_lock_v1::ExtSessionLockV1;

use super::night::begin_lock;
use super::*;
use crate::niri::LockState;
use crate::tests::field::drawn::check_elements;
use crate::tests::field::hand::{held, Her};

const NAMES: [&str; 24] = [
    "a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q", "r", "s",
    "t", "u", "v", "w", "x",
];
const KEYS: [u32; 24] = [
    ESCAPE,
    ONE,
    ONE + 1,
    ONE + 2,
    ONE + 8,
    TAB,
    R,
    O,
    ENTER,
    CTRL,
    A,
    F,
    GRAVE,
    SHIFT,
    Z,
    N,
    UP,
    PAGE_UP,
    LEFT,
    RIGHT,
    DOWN,
    PAGE_DOWN,
    DELETE,
    SUPER,
];
const SIZES: [(u16, u16); 5] = [
    (1920, 1080),
    (1280, 1024),
    (2560, 1600),
    (800, 1280),
    (320, 200),
];

/// The program takes the size it was asked for, or its own if it may choose.
fn reply(f: &mut Fixture, win: &Win) {
    if let Some((w, h)) = asked(f, win).last() {
        let size = (*w > 0 && *h > 0).then_some((*w as u16, *h as u16));
        answer_with(f, win, Some(size.unwrap_or((640, 480))));
    }
}

struct Storm {
    f: Fixture,
    chance: Chance,
    wins: Vec<Win>,
    names: std::slice::Iter<'static, &'static str>,
    down: Vec<u32>,
    screens: [bool; 2],
    lock: Option<(ClientId, ExtSessionLockV1)>,
    has_field: bool,
    her: Her,
}

impl Storm {
    fn some(&mut self) -> Option<Win> {
        let which = self.chance.below(self.wins.len().max(1));
        self.wins.get(which).cloned()
    }

    fn output(&mut self, which: usize) -> Output {
        let name = format!("headless-{}", which + 1);
        let mut outputs = self.f.niri().global_space.outputs();
        outputs
            .find(|output| output.name() == name)
            .unwrap()
            .clone()
    }

    fn screen(&mut self, which: usize, on: bool) {
        if std::mem::replace(&mut self.screens[which], on) == on {
            return;
        }
        let n = which as u8 + 1;
        if on {
            let size = SIZES[self.chance.below(SIZES.len())];
            self.f.add_output(n, size);
        } else {
            let output = self.output(which);
            self.f.niri().remove_output(&output);
        }
    }

    fn settings(&mut self, which: usize) {
        self.has_field = which > 0;
        // niri's own overview waits until two scrolling fingers have left the glass.
        self.f.scroll(AxisSource::Finger, 0., 0.);
        let field = r#"field { let-go "true"; halt "true"; };"#;
        let text = match which {
            // In tests nothing ends a transaction of niri after its 300 ms.
            0 => {
                CONFIG[..CONFIG.find("binds {").unwrap()].replace(field, "")
                    + "debug { disable-transactions; }"
            }
            1 => CONFIG.replace("field {", "field { middle 0.45; column 260; rest-rate 20;"),
            2 => CONFIG.replace("field {", "field { read-at-rest \"p\"; read-size 200 150;"),
            _ => CONFIG.to_owned(),
        };
        let config = Config::parse_mem(&text).unwrap();
        self.f.niri_state().reload_config(Ok(config));
    }

    fn deed(&mut self) -> String {
        let what = self.chance.below(34);
        let f = &mut self.f;
        match what {
            0..=2 if self.wins.len() < 9 => {
                let Some(name) = self.names.next() else {
                    return String::new();
                };
                let same = self.chance.below(3) == 0;
                let sizes = [
                    Some((640, 480)),
                    Some((1056, 984)),
                    Some((1, 1)),
                    Some((300, 900)),
                    Some((3000, 2000)),
                ];
                let size = sizes[self.chance.below(sizes.len())];
                let client = match self.wins.last().filter(|_| same) {
                    Some(win) => win.client,
                    None => f.add_client(),
                };
                let win = open_with(f, client, name, size, |window| {
                    window.xdg_toplevel.set_app_id("p".into());
                });
                // It has answered this already.
                asked(f, &win);
                self.wins.push(win);
                return format!("open {name} {size:?} same {same}");
            }
            3 => {
                if let Some(win) = self.some() {
                    gone(&mut self.f, &win);
                    self.wins.retain(|x| x.title != win.title);
                    return format!("close {}", win.title);
                }
            }
            4 => {
                if let Some(win) = self.some() {
                    self.f.state.clients.retain(|x| x.id != win.client);
                    self.wins.retain(|x| x.client != win.client);
                    for _ in 0..200 {
                        wait(&mut self.f, 5);
                        if self.f.niri().layout.windows().count() == self.wins.len() {
                            break;
                        }
                    }
                    return format!("die {}", win.title);
                }
            }
            5 | 6 => {
                // A dialog of another window, or none.
                let (Some(a), Some(b)) = (self.some(), self.some()) else {
                    return String::new();
                };
                // Smithay refuses a ring, so the older one is the parent.
                if a.client == b.client && a.title > b.title {
                    let parent = window(&mut self.f, &b).xdg_toplevel.clone();
                    window(&mut self.f, &a).set_parent(Some(&parent));
                    self.f.double_roundtrip(a.client);
                    return format!("{} is a dialog of {}", a.title, b.title);
                }
                window(&mut self.f, &a).set_parent(None);
                self.f.double_roundtrip(a.client);
                return format!("{} is no dialog", a.title);
            }
            7 | 8 => {
                if let Some(win) = self.some() {
                    let is_on = self.chance.below(2) == 0;
                    let window = window(&mut self.f, &win);
                    match is_on {
                        true => window.set_fullscreen(None),
                        false => window.unset_fullscreen(),
                    }
                    self.f.double_roundtrip(win.client);
                    return format!("{} fullscreen {is_on}", win.title);
                }
            }
            9..=11 => {
                if let Some(win) = self.some() {
                    reply(&mut self.f, &win);
                    return format!("{} answers", win.title);
                }
            }
            12 | 13 => {
                let words = "?".parse::<What>().unwrap_err().to_string();
                let words: Vec<_> = words.split('`').skip(3).step_by(2).collect();
                let word = words[self.chance.below(words.len())];
                super::word(f, word.parse().unwrap());
                return word.to_owned();
            }
            14 => {
                if let Some(win) = self.some() {
                    let mut windows = self.f.niri().layout.windows();
                    let id = windows.find(|(_, x)| title(x) == win.title);
                    let id = id.map(|(_, x)| x.id().get());
                    drop(windows);
                    let words = [What::Hold, What::Pair, What::Read, What::Wide, What::Home];
                    let what = words[self.chance.below(5)];
                    let to = ["right:1", "left:9", "1e308,-1e308", "-20,3000000000"];
                    let to = to[self.chance.below(4)].parse().ok();
                    self.f.niri_state().pause();
                    let action = niri_config::Action::Field(what, id, to);
                    self.f
                        .niri_state()
                        .do_action(action, false, InputTime::now());
                    return format!("{what:?} {} {to:?}", win.title);
                }
            }
            15 | 16 => {
                let key = KEYS[self.chance.below(KEYS.len())];
                self.press(&[SUPER, key]);
                return format!("Super+{key}");
            }
            17 => {
                let key = KEYS[self.chance.below(KEYS.len())];
                self.press(&[SUPER, SHIFT, key]);
                return format!("Super+Shift+{key}");
            }
            18 | 19 => {
                let buttons = [BUTTON_LEFT, BUTTON_LEFT, BUTTON_RIGHT, BUTTON_MIDDLE];
                let all: Vec<u32> = KEYS.iter().chain(&buttons).copied().collect();
                let code = all[self.chance.below(all.len())];
                self.toggle(code);
                return format!("{code} is down: {}", self.down.contains(&code));
            }
            20 => {
                // Mostly somebody takes a thing.
                let flares = f.niri_state().field().flares;
                let mut things = flares.iter().flat_map(|flare| &flare.things);
                let which = self.chance.below(9);
                let at = things.nth(which).map(|thing| thing.rect);
                if !self.down.contains(&SUPER) && self.chance.below(4) > 0 {
                    self.toggle(SUPER);
                }
                if let Some(rect) = at {
                    let (x, y) = (rect.x + rect.width / 2., rect.y + rect.height / 2.);
                    self.f.point_at(x, y);
                }
                self.toggle(BUTTON_LEFT);
                self.f.point_at(self.chance.below(900) as f64, 300.);
                return format!("left {}", self.down.contains(&BUTTON_LEFT));
            }
            21..=23 => {
                let (x, y) = (
                    self.chance.below(3000) as f64,
                    self.chance.below(1700) as f64,
                );
                f.point_at(x, y);
                return format!("point {x} {y}");
            }
            24 => {
                let y = [15., -15.][self.chance.below(2)];
                let source = [AxisSource::Wheel, AxisSource::Finger][self.chance.below(2)];
                f.scroll(source, y, y / 2.);
                return "scroll".into();
            }
            25 => {
                let scale = [0.2, 0.7, 1.5, 4.][self.chance.below(4)];
                f.pinch_to(3, scale);
                return format!("pinch {scale}");
            }
            26 => {
                f.lift(self.chance.below(2) == 0);
                return "lift".into();
            }
            27 => {
                let to = [30., -30.][self.chance.below(2)];
                f.swipe(3, to, 1.);
                // No finger is that fast, so the row would swing far out of its place.
                settle(f, &[]);
                return format!("swipe {to}");
            }
            28 | 29 => {
                let which = self.chance.below(2);
                let on = !self.screens[which];
                self.screen(which, on);
                return format!("screen {which} {on}");
            }
            30 => {
                let which = self.chance.below(2);
                if self.screens[which] {
                    let output = self.output(which);
                    let scale = [0.75, 1., 1.5, 1.75, 3.][self.chance.below(5)];
                    let scale = Some(Scale::Fractional(scale));
                    output.change_current_state(None, None, scale, None);
                    self.f.niri().output_resized(&output);
                    return format!("scale of {which} {scale:?}");
                }
            }
            31 => {
                let which = self.chance.below(5);
                self.settings(which);
                return format!("settings {which}");
            }
            32 => match &self.lock {
                Some(_) => {
                    self.unlock();
                    return "unlock".into();
                }
                None if self.chance.below(3) == 0 => {
                    self.lock = Some(begin_lock(f));
                    return "lock".into();
                }
                None => (),
            },
            // Without the field nobody looks after what she holds down.
            33 if self.has_field => {
                f.niri_state().pause();
                word(f, What::Hold);
                self.her.point_at(f, (960., 400.));
                self.her.button(f, true);
                self.her.key(f, A, true);
                return "her".into();
            }
            _ => (),
        }
        wait(&mut self.f, self.chance.below(120) as u64);
        String::from("wait")
    }

    fn unlock(&mut self) {
        let Some((client, lock)) = self.lock.take() else {
            return;
        };
        // The engine waits a second for a picture. Before that there is nothing to open.
        for _ in 0..100 {
            if matches!(self.f.niri().lock_state, LockState::Locked(_)) {
                break;
            }
            wait(&mut self.f, 20);
        }
        let state = &self.f.niri().lock_state;
        assert!(matches!(state, LockState::Locked(_)), "{state:?}");
        wait(&mut self.f, 20);
        lock.unlock_and_destroy();
        self.f.double_roundtrip(client);
    }

    /// No key goes down twice.
    fn press(&mut self, codes: &[u32]) {
        for code in codes {
            if self.down.contains(code) {
                self.toggle(*code);
            }
        }
        let mut codes = codes.to_vec();
        codes.dedup();
        self.f.press(&codes);
    }

    fn toggle(&mut self, code: u32) {
        let is_down = !self.down.contains(&code);
        self.down.retain(|x| *x != code);
        if is_down {
            self.down.push(code);
        }
        if code >= BUTTON_LEFT {
            self.f.button(code, is_down);
        } else {
            self.f.key(code, is_down);
        }
    }

    fn check(&mut self) {
        let f = &mut self.f;
        f.niri_state().refresh_and_flush_clients();
        f.niri().layout.check();
        let mut there: Vec<_> = f.niri().layout.windows().map(|(_, x)| title(x)).collect();
        there.sort();
        let mut all: Vec<_> = self.wins.iter().map(|win| win.title.to_owned()).collect();
        all.sort();
        assert_eq!(there, all);
        for flare in f.niri_state().field().flares {
            for rect in flare.things.iter().map(|x| x.rect).chain([flare.rect]) {
                let all = [rect.x, rect.y, rect.width, rect.height];
                assert!(all.iter().all(|x| x.is_finite()), "{rect:?}");
            }
        }
        if held(f).is_some() {
            assert!(!f.niri().is_locked());
        }
        if self.screens == [true, false] {
            check_elements(f);
        }
    }
}

/// After it all hands go off, the lock opens and there is a screen again. Then nothing is stuck,
/// nothing is lost and nothing is drawn.
#[test]
fn egl_whatever_comes() {
    for seed in seeds(4, 60) {
        let mut f = set_up();
        f.niri_state().backend.headless().add_renderer().unwrap();
        crate::utils::spawning::store_and_increase_nofile_rlimit();
        let her = Her::new(&mut f);
        let mut storm = Storm {
            f,
            chance: Chance(seed),
            wins: vec![],
            names: NAMES.iter(),
            down: vec![],
            screens: [true, false],
            lock: None,
            has_field: true,
            her,
        };
        for step in 0..160 {
            let deed = storm.deed();
            println!("{seed}.{step}: {deed}");
            storm.check();
        }

        println!("{seed}: quiet");
        while let Some(code) = storm.down.last().copied() {
            storm.toggle(code);
        }
        assert!(in_a_hand(&mut storm.f).is_empty(), "no button is down");
        storm.f.lift(false);
        storm.unlock();
        storm.settings(3);
        storm.screen(1, false);
        storm.screen(0, true);
        wait(&mut storm.f, 30);
        storm.check();
        let f = &mut storm.f;
        word(f, What::Back);
        word(f, What::LetGo);
        for _ in 0..3 {
            settle(f, &[]);
            for win in &storm.wins {
                reply(f, win);
            }
        }
        wait(f, 900);
        assert!(!f.niri().is_locked());
        assert_eq!(f.niri_state().field().distance, 0);
        assert!(!f.niri().layout.is_field_moving(), "it still moves");
        assert!(!f.niri().layout.tend_pictures(), "a picture is late");
        let count = super::night::frames(f, 300);
        assert!(count < 5, "{count} frames");
        let pointer = f.niri().seat.get_pointer().unwrap();
        assert!(!pointer.is_grabbed(), "the pointer is stuck");
        let keyboard = f.niri().seat.get_keyboard().unwrap();
        assert!(keyboard.pressed_keys().is_empty() && !keyboard.is_grabbed());
        // And one can still work.
        f.press(&[SUPER, Z]);
        assert_eq!(f.niri_state().field().distance, 1);
        f.press(&[ESCAPE]);
        assert_eq!(f.niri_state().field().distance, 0);
        storm.check();
    }
}

/// Without the field a window is moved by niri. Its screen is pulled out meanwhile, and it draws.
#[test]
fn a_screen_goes_while_niri_moves_a_window() {
    let mut f = set_up();
    f.add_output(2, (1280, 1024));
    let field = r#"field { let-go "true"; halt "true"; };"#;
    let config = Config::parse_mem(&CONFIG[..CONFIG.find("binds {").unwrap()].replace(field, ""));
    let config = config.unwrap();
    f.niri_state().reload_config(Ok(config));
    let win = open(&mut f, "a");
    f.point_at(300., 400.);
    f.key(SUPER, true);
    f.button(BUTTON_LEFT, true);
    f.point_at(600., 500.);
    let output = f.niri_output(1);
    f.niri().remove_output(&output);
    answer(&mut f, &win);
    assert_eq!(f.niri().layout.windows().count(), 1);
}
