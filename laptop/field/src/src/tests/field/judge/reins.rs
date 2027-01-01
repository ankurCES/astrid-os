//! Package 4: her hold ends with the first thing that the person does, and Escape stops her.

use super::*;
use crate::tests::field::hand::{held, hold, is_stopped, say, scene, scene_with, set_up_with, Her};
use crate::tests::field::program::{Ears, Heard};

/// Keys, buttons and the wheel, as the program in the window hears them.
fn deeds(f: &mut Fixture, win: &Win, ears: &Ears) -> Vec<Heard> {
    f.double_roundtrip(win.client);
    let heard = ears.heard().into_iter();
    let is_deed = |x: &Heard| matches!(x, Heard::Key(..) | Heard::Button(..) | Heard::Wheel);
    heard.filter(is_deed).collect()
}

/// She works: a click and a letter arrive in her window.
fn works(f: &mut Fixture, win: &Win, ears: &Ears, her: &Her) {
    deeds(f, win, ears);
    let at = centre(f, win);
    her.point_at(f, at);
    her.button(f, true);
    her.button(f, false);
    her.scroll(f);
    her.key(f, A, true);
    her.key(f, A, false);
    let all = [
        Heard::Button(BUTTON_LEFT, true),
        Heard::Button(BUTTON_LEFT, false),
        Heard::Wheel,
        Heard::Key(A, true),
        Heard::Key(A, false),
    ];
    assert_eq!(deeds(f, win, ears), all);
}

/// "One real movement; her own." The same movement ends it if a hand made it, and does not if she
/// did, however often. In the same event: her pointer is refused at once.
#[test]
fn whose_movement_it_is() {
    let (mut f, [a, ..], ears, her) = scene();
    assert!(hold(&mut f, &a));
    for _ in 0..5 {
        works(&mut f, &a, &ears, &her);
        assert!(held(&mut f).is_some());
    }
    // The smallest one there is, and in the same place where hers was.
    let at = centre(&mut f, &a);
    f.point_at(at.0.floor() + 0.1, at.1.floor());
    assert_eq!(held(&mut f), None);
    let pointer = f.niri().seat.get_pointer().unwrap();
    let place = pointer.current_location();
    her.point_at(&mut f, (500., 500.));
    her.button(&mut f, true);
    her.key(&mut f, A, true);
    assert_eq!(deeds(&mut f, &a, &ears), []);
    assert_eq!(pointer.current_location(), place);
    // Things stay where they are.
    assert_eq!(middle(&mut f), ["a"]);
}

/// "A hold refused 1 s after a real key", and given after 2 s. Refused, it changes nothing.
#[test]
fn not_under_the_hands() {
    let (mut f, [a, b, _], ..) = scene();
    f.press(&[A]);
    for (ms, may) in [(0, false), (1000, false), (900, false), (200, true)] {
        wait(&mut f, ms);
        assert_eq!(hold(&mut f, &b), may, "after another {ms} ms");
        let middle = middle(&mut f);
        assert_eq!(middle, [if may { "b" } else { "a" }]);
    }
    // One that she already has does not make her faster than the person.
    f.press(&[A]);
    wait(&mut f, 1000);
    assert!(!hold(&mut f, &a) && !hold(&mut f, &b));
}

/// "The ending key is not delivered": not its press, not its end, not what repeats. The next one is.
#[test]
fn the_letter_that_takes_it_back() {
    for keys in [&[A][..], &[ENTER], &[W, R], &[ESCAPE]] {
        let (mut f, [a, ..], ears, _) = scene();
        assert!(hold(&mut f, &a));
        for key in keys {
            f.key(*key, true);
        }
        wait(&mut f, 100);
        assert_eq!(held(&mut f), None);
        for key in keys {
            f.key(*key, false);
        }
        // Only the first one ended the hold.
        let rest = keys[1..].iter();
        let rest: Vec<_> = rest
            .clone()
            .map(|key| Heard::Key(*key, true))
            .chain(rest.map(|key| Heard::Key(*key, false)))
            .collect();
        assert_eq!(deeds(&mut f, &a, &ears), rest, "{keys:?}");
        f.press(&[keys[0]]);
        let once = [Heard::Key(keys[0], true), Heard::Key(keys[0], false)];
        assert_eq!(deeds(&mut f, &a, &ears), once, "{keys:?}");
    }
}

/// "Escape 0.9 s nothing, 1.0 s stop", in each place where a person can be, with and without a
/// hold. Then she is refused until the program outside has done its work.
#[test]
fn escape_counts_everywhere() {
    let places: [(&str, fn(&mut Fixture, &Win)); 5] = [
        ("near", |_, _| ()),
        ("afar", |f, _| word(f, What::Further)),
        ("world", |f, _| {
            word(f, What::Further);
            word(f, What::Further);
        }),
        ("fullscreen", |f, a| {
            window(f, a).set_fullscreen(None);
            settle(f, &[a]);
        }),
        ("another Flare", |f, _| word(f, What::NewFlare)),
    ];
    for (name, go) in places {
        // The program outside fails, so she stays stopped.
        let (mut f, [a, b, c], ..) = scene_with(set_up_with("true", "false"));
        go(&mut f, &a);
        settle(&mut f, &[&a, &b, &c]);
        // Too short.
        f.key(ESCAPE, true);
        wait(&mut f, 900);
        assert!(!is_stopped(&mut f), "{name}");
        f.key(ESCAPE, false);
        wait(&mut f, 200);
        assert!(!is_stopped(&mut f), "{name}");
        // Twice a half is not a whole.
        for _ in 0..2 {
            f.key(ESCAPE, true);
            wait(&mut f, 600);
            f.key(ESCAPE, false);
            wait(&mut f, 20);
        }
        assert!(!is_stopped(&mut f), "{name}");
        f.key(ESCAPE, true);
        wait(&mut f, 1040);
        assert!(is_stopped(&mut f), "{name}");
        f.key(ESCAPE, false);
        f.niri_state().pause();
        assert!(!hold(&mut f, &a), "{name}");
    }
}

/// Her keys that are held when the hold goes over to another window, or its window goes: nothing
/// stays down in any program.
#[test]
fn nothing_of_hers_stays_down() {
    let ends: [(&str, fn(&mut Fixture, &[Win; 3])); 7] = [
        ("another window", |f, [_, b, _]| {
            assert!(hold(f, b));
        }),
        ("she lets go", |f, _| say(f, What::LetGo, None)),
        ("stop", |f, _| say(f, What::Stop, None)),
        ("the person", |f, _| f.point_at(3., 3.)),
        ("another Flare", |f, _| word(f, What::NewFlare)),
        ("deleted", |f, _| word(f, What::DeleteFlare)),
        ("settings", |f, _| {
            let config = Config::parse_mem(CONFIG).unwrap();
            f.niri_state().reload_config(Ok(config));
            say(f, What::LetGo, None);
        }),
    ];
    for (name, end) in ends {
        let (mut f, wins, ears, her) = scene();
        let a = &wins[0];
        assert!(hold(&mut f, a));
        let at = centre(&mut f, a);
        her.point_at(&mut f, at);
        her.button(&mut f, true);
        her.key(&mut f, SHIFT, true);
        her.key(&mut f, A, true);
        deeds(&mut f, a, &ears);
        end(&mut f, &wins);
        f.niri_state().refresh_and_flush_clients();
        let after = deeds(&mut f, a, &ears);
        let has_left = |f: &mut Fixture| keys_or_none(f).as_deref() != Some("a");
        for up in [Heard::Key(A, false), Heard::Key(SHIFT, false)] {
            // Who loses the keyboard forgets what was down.
            assert!(after.contains(&up) || has_left(&mut f), "{name} {after:?}");
        }
        assert!(
            after.contains(&Heard::Button(BUTTON_LEFT, false)),
            "{name} {after:?}"
        );
        let keyboard = f.niri().seat.get_keyboard().unwrap();
        assert!(keyboard.pressed_keys().is_empty(), "{name}");
        assert!(!keyboard.modifier_state().shift, "{name}");
        let pointer = f.niri().seat.get_pointer().unwrap();
        assert!(!pointer.is_grabbed(), "{name}");
        // What the person types next is a small letter.
        f.niri_state().pause();
        f.press(&[SUPER, PAGE_UP]);
        word(&mut f, What::UndeleteFlare);
        f.press(&[A]);
        assert!(!keyboard.modifier_state().shift, "{name}");
    }
}

fn keys_or_none(f: &mut Fixture) -> Option<String> {
    let focus = f.niri().seat.get_keyboard().unwrap().current_focus()?;
    let (mapped, _) = f.niri().layout.find_window_and_output(&focus)?;
    Some(title(mapped))
}
