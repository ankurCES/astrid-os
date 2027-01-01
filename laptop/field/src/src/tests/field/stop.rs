//! What ends when Escape is held: the visit of whoever is in from outside, and the casts. Other
//! pictures end in `shared.rs`. And whose key opens the ear.

use std::fs::{self, File};
use std::path::PathBuf;
use std::process::Command;

use super::hand::{ask_for_lock, is_stopped, lock, say, scene_with, scratch, set_up_with, Her};
use super::promises::listen;
use super::*;

#[cfg(feature = "xdp-gnome-screencast")]
pub(in crate::tests) mod cast;

/// The folder in which root looks for files.
pub(super) struct Out(PathBuf);

impl Out {
    pub(super) fn new(f: &mut Fixture) -> Self {
        let dir = scratch("out");
        fs::create_dir(&dir).unwrap();
        f.niri().field.out = Some(dir.clone());
        Self(dir)
    }

    /// How many files there are. Nothing may stand in them.
    pub(super) fn files(&self) -> usize {
        let files = fs::read_dir(&self.0).unwrap().map(|x| x.unwrap());
        files
            .inspect(|x| assert_eq!(x.metadata().unwrap().len(), 0))
            .count()
    }

    /// Holds Escape for a second, and looks when everybody is put out.
    pub(super) fn hold_escape(&self, f: &mut Fixture) {
        f.key(ESCAPE, true);
        wait(f, 900);
        assert_eq!(self.files(), 0);
        wait(f, 150);
        assert_eq!(self.files(), 1);
        f.key(ESCAPE, false);
    }
}

impl Drop for Out {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

/// An engine without the field, such as the one of the sign-in.
fn stock(more: &str) -> Fixture {
    let config = format!("layout {{ background-color \"#070709\"; }}\n{more}");
    let mut f = Fixture::with_config(Config::parse_mem(&config).unwrap());
    f.add_output(1, (1920, 1080));
    f
}

/// Runs this one test again in a process of its own, because it does something to all of it. Says
/// whether this is that process already.
pub(super) fn is_alone(name: &str, prepare: impl FnOnce(&mut Command)) -> bool {
    if std::env::var_os("FIELD_ALONE").is_some() {
        return true;
    }
    let mut again = Command::new(std::env::current_exe().unwrap());
    again.args(["--exact", "--nocapture", name]);
    prepare(again.env("FIELD_ALONE", "1"));
    assert!(again.status().unwrap().success());
    false
}

#[test]
fn escape_for_a_second_puts_everybody_out() {
    let places: [fn(&mut Fixture, &Win); 5] = [
        |_, _| (),
        |f, _| drop(lock(f)),
        |f, a| {
            window(f, a).set_fullscreen(None);
            settle(f, &[a]);
        },
        |f, _| word(f, What::Further),
        |f, _| {
            word(f, What::Further);
            word(f, What::Further);
        },
    ];
    for go in places {
        // Also when that what stops Astrid does not work.
        let (mut f, [a, ..], ..) = scene_with(set_up_with("true", "/no/such/program"));
        let out = Out::new(&mut f);
        go(&mut f, &a);
        out.hold_escape(&mut f);
        assert!(is_stopped(&mut f));
        // Each second counts anew, and it needs no yes of the last one.
        f.key(ESCAPE, true);
        wait(&mut f, 1050);
        assert_eq!(out.files(), 2);
    }

    // At the sign-in there is no field and no Astrid.
    let mut f = stock("");
    let out = Out::new(&mut f);
    out.hold_escape(&mut f);
    assert!(!is_stopped(&mut f));
}

#[test]
fn only_a_person_puts_everybody_out() {
    for mut f in [set_up(), stock("")] {
        let out = Out::new(&mut f);
        // Super+Escape stops only what Astrid is answering, however long it is held.
        say(&mut f, What::Stop, None);
        f.key(SUPER, true);
        f.key(ESCAPE, true);
        wait(&mut f, 1100);
        f.key(ESCAPE, false);
        f.key(SUPER, false);
        // Escape of somebody who works from outside, and of a program.
        f.others_key(ESCAPE, true);
        let her = Her::new(&mut f);
        her.key(&mut f, ESCAPE, true);
        wait(&mut f, 1100);
        assert_eq!(out.files(), 0);
        // Nor does the Super of somebody else keep the person from it.
        f.others_key(ESCAPE, false);
        f.others_key(SUPER, true);
        her.key(&mut f, SUPER, true);
        her.keyboard.modifiers(64, 0, 0, 0);
        out.hold_escape(&mut f);
    }
}

/// No program, no thread and no open file more: a shell from outside can bring it to that.
#[test]
fn escape_works_when_nothing_can_be_started() {
    let name = "tests::field::stop::escape_works_when_nothing_can_be_started";
    if !is_alone(name, |_| ()) {
        return;
    }
    let (mut f, ..) = scene_with(set_up_with("true", "true"));
    let out = Out::new(&mut f);
    f.key(ESCAPE, true);
    wait(&mut f, 900);
    assert_eq!(out.files(), 0);
    let limits = [libc::RLIMIT_NPROC, libc::RLIMIT_NOFILE].map(|what| {
        let mut limit = unsafe { std::mem::zeroed() };
        assert_eq!(unsafe { libc::getrlimit(what, &mut limit) }, 0);
        let none = libc::rlimit {
            rlim_cur: 0,
            ..limit
        };
        assert_eq!(unsafe { libc::setrlimit(what, &none) }, 0);
        (what, limit)
    });
    assert!(File::open("/").is_err());
    assert!(Command::new("true").status().is_err());
    wait(&mut f, 150);
    for (what, limit) in limits {
        assert_eq!(unsafe { libc::setrlimit(what, &limit) }, 0);
    }
    assert_eq!(out.files(), 1);
    assert!(is_stopped(&mut f));
}

/// Whose key it is: `true` for the person.
fn key(f: &mut Fixture, is_real: bool, code: u32, is_down: bool) {
    if is_real {
        f.key(code, is_down);
    } else {
        f.others_key(code, is_down);
    }
}

const WHOSE: [(bool, bool); 4] = [(true, true), (true, false), (false, true), (false, false)];

#[test]
fn only_a_real_key_opens_the_ear() {
    // With the field nobody else has any keys yet. Without it they all arrive.
    for mut f in [set_up(), stock("")] {
        for (whose_super, whose_space) in WHOSE {
            key(&mut f, whose_super, SUPER, true);
            key(&mut f, whose_space, SPACE, true);
            let talks = f.niri_state().is_talk_held();
            assert_eq!(talks, whose_super && whose_space);
            key(&mut f, whose_space, SPACE, false);
            key(&mut f, whose_super, SUPER, false);
            assert!(!f.niri_state().is_talk_held());
        }

        // The keyboard of a program, alone and with a Space of the person.
        let her = Her::new(&mut f);
        her.key(&mut f, SUPER, true);
        her.keyboard.modifiers(64, 0, 0, 0);
        her.key(&mut f, SPACE, true);
        f.key(SPACE, true);
        assert!(!f.niri_state().is_talk_held());
    }
}

#[test]
fn only_a_real_key_begins_hands_free() {
    let bind = "binds { Mod+Shift+Space { field \"free\"; }; }";
    for (mut f, name) in [(set_up(), "field-free"), (stock(bind), "stock-free")] {
        let mut hear = listen(&mut f, name);
        assert_eq!(hear(&mut f, "HandsFree", 50), 0);
        for (whose_super, whose_space) in WHOSE {
            key(&mut f, whose_super, SUPER, true);
            key(&mut f, whose_super, SHIFT, true);
            key(&mut f, whose_space, SPACE, true);
            key(&mut f, whose_space, SPACE, false);
            key(&mut f, whose_super, SHIFT, false);
            // From a program, while a person holds the keys.
            word(&mut f, What::Free);
            key(&mut f, whose_super, SUPER, false);
            let is_heard = usize::from(whose_super && whose_space);
            assert_eq!(hear(&mut f, "HandsFree", 50), is_heard);
        }
        let her = Her::new(&mut f);
        her.keyboard.modifiers(65, 0, 0, 0);
        her.key(&mut f, SPACE, true);
        f.key(SPACE, true);
        f.key(SPACE, false);
        assert_eq!(hear(&mut f, "HandsFree", 50), 0);
        // Nobody is heard behind the lock, nor while it waits for its pictures.
        let _lock = ask_for_lock(&mut f);
        f.press(&[SUPER, SHIFT, SPACE]);
        wait(&mut f, 1200);
        assert!(f.niri().is_locked());
        f.press(&[SUPER, SHIFT, SPACE]);
        assert_eq!(hear(&mut f, "HandsFree", 50), 0);
    }
}
