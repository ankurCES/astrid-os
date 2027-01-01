//! Faults that were found while the field was used and attacked, so that they do not come back.

use super::*;

fn wins<'a>(a: &'a Win, b: &'a Win) -> [&'a Win; 2] {
    [a, b]
}

/// Two things side by side, the first one with the keys. Everything has answered.
fn pair(f: &mut Fixture, a: &Win, b: &Win) {
    settle(f, &wins(a, b));
    f.press(&[SUPER, ENTER]);
    settle(f, &wins(a, b));
    settle(f, &wins(a, b));
    assert_eq!(keys(f), a.title);
}

fn go_fullscreen(f: &mut Fixture, win: &Win) {
    window(f, win).set_fullscreen(None);
    settle(f, &[win]);
    settle(f, &[win]);
    assert!(is_fullscreen(f, win));
}

/// The file dialog of GTK gives its parent back some moments before it disappears.
#[test]
fn a_dialog_stays_one_until_it_is_gone() {
    for is_full in [false, true] {
        let mut f = set_up();
        let a = open(&mut f, "a");
        let b = open(&mut f, "b");
        settle(&mut f, &wins(&a, &b));
        if is_full {
            go_fullscreen(&mut f, &a);
        }
        let d = dialog(&mut f, &a, "d");
        // Away and back, so that b was used just before.
        f.press(&[SUPER, TAB]);
        f.press(&[SUPER, TAB]);
        settle(&mut f, &wins(&a, &b));
        settle(&mut f, &wins(&a, &b));
        let homes_before = homes(&mut f);

        window(&mut f, &d).set_parent(None);
        window(&mut f, &d).commit();
        f.double_roundtrip(d.client);
        assert_eq!((middle(&mut f), keys(&mut f)), {
            (vec!["a".into()], "d".into())
        });
        assert_eq!(homes(&mut f), homes_before);
        assert_eq!(is_fullscreen(&mut f, &a), is_full);

        close(&mut f, &d);
        assert_eq!((middle(&mut f), keys(&mut f)), {
            (vec!["a".into()], "a".into())
        });
        assert_eq!(is_fullscreen(&mut f, &a), is_full);
        assert_eq!(new_sizes(&mut f, &a), []);
    }
}

/// It also names its window only after it was asked for its first size.
#[test]
fn a_dialog_that_names_its_window_late_does_not_hide_it() {
    let mut f = set_up();
    let a = open(&mut f, "a");
    settle(&mut f, &[&a]);
    let parent = window(&mut f, &a).xdg_toplevel.clone();
    let d = f.client(a.client).create_window();
    let surface = d.surface.clone();
    d.set_title("d");
    d.commit();
    f.double_roundtrip(a.client);
    let d = Win {
        client: a.client,
        surface,
        title: "d",
    };
    assert_eq!(asked(&mut f, &d), [MIDDLE]);
    window(&mut f, &d).set_parent(Some(&parent));
    f.double_roundtrip(d.client);
    // 80% of its window.
    assert_eq!(asked(&mut f, &d), [(947, 794)]);
    answer(&mut f, &d);
    settle(&mut f, &[&a]);
    assert_eq!((keys(&mut f), new_sizes(&mut f, &d)), ("d".into(), vec![]));
}

/// It opens and closes before anybody sees it.
#[test]
fn a_dialog_that_is_gone_at_once_does_not_end_fullscreen() {
    let mut f = set_up();
    let a = open(&mut f, "a");
    let b = open(&mut f, "b");
    settle(&mut f, &wins(&a, &b));
    go_fullscreen(&mut f, &a);
    let parent = window(&mut f, &a).xdg_toplevel.clone();
    let d = f.client(a.client).create_window();
    let surface = d.surface.clone();
    d.set_title("d");
    d.set_parent(Some(&parent));
    d.commit();
    f.double_roundtrip(a.client);
    let d = f.client(a.client).window(&surface);
    d.attach_new_buffer();
    d.set_size(300, 200);
    d.ack_last_and_commit();
    d.attach_null();
    d.commit();
    f.double_roundtrip(a.client);
    assert_eq!((middle(&mut f), keys(&mut f)), {
        (vec!["a".into()], "a".into())
    });
    assert!(is_fullscreen(&mut f, &a));
}

/// The keys go to the dialog of a thing, not below it: when its partner closes, and when somebody
/// clicks on it at rest.
#[test]
fn a_dialog_that_was_used_last_gets_the_keys() {
    let mut f = set_up();
    let a = open(&mut f, "a");
    let b = open(&mut f, "b");
    f.press(&[SUPER, ONE + 1]);
    dialog(&mut f, &b, "of b");
    f.press(&[SUPER, ONE]);
    settle(&mut f, &wins(&a, &b));
    wait(&mut f, 260);
    let rect = thing(&mut f, &b).rect;
    click(&mut f, (rect.x + 5., rect.y + 5.));
    assert_eq!(keys(&mut f), "of b");

    f.press(&[SUPER, ONE]);
    pair(&mut f, &a, &b);
    close(&mut f, &a);
    assert_eq!((middle(&mut f), keys(&mut f)), {
        (vec!["b".into()], "of b".into())
    });
}

/// A program moves a thing to the next Flare, and the person stays here.
#[test]
fn a_dialog_that_is_taken_away_keeps_no_keys() {
    let mut f = set_up();
    let a = open(&mut f, "a");
    let b = open(&mut f, "b");
    f.press(&[SUPER, ONE + 1]);
    dialog(&mut f, &b, "of b");
    settle(&mut f, &wins(&a, &b));
    assert_eq!(keys(&mut f), "of b");
    let action = niri_config::Action::MoveWindowToWorkspaceDown(false);
    f.niri_state().do_action(action, false, InputTime::now());
    f.niri_state().refresh_and_flush_clients();
    assert_eq!((middle(&mut f), keys(&mut f)), {
        (vec!["a".into()], "a".into())
    });
}

/// A game that can only be 800x600 keeps the size of the screen when it goes away.
#[test]
fn a_swap_leaves_a_fixed_fullscreen_window_alone() {
    let mut f = set_up();
    let b = open(&mut f, "b");
    let client = f.add_client();
    let g = open_with(&mut f, client, "g", Some((800, 600)), |w| {
        w.xdg_toplevel.set_min_size(800, 600);
        w.xdg_toplevel.set_max_size(800, 600);
    });
    f.press(&[SUPER, ONE + 1]);
    go_fullscreen(&mut f, &g);
    f.press(&[SUPER, ONE]);
    settle(&mut f, &[&b]);
    assert_eq!(new_sizes(&mut f, &g), []);
}

/// The partner that it had before does not count.
#[test]
fn after_fullscreen_comes_the_one_used_before() {
    let mut f = set_up();
    let all = ["a", "b", "c"].map(|title| open(&mut f, title));
    let [a, _, c] = &all;
    f.press(&[SUPER, ONE + 1]);
    f.press(&[SUPER, ONE]);
    let id = Some(thing(&mut f, c).id);
    let action = niri_config::Action::Field(What::Pair, id, None);
    f.niri_state().do_action(action, false, InputTime::now());
    f.niri_state().refresh_and_flush_clients();
    assert_eq!(middle(&mut f), ["a", "c"]);
    settle(&mut f, &all.each_ref());
    go_fullscreen(&mut f, a);
    close(&mut f, a);
    assert_eq!((middle(&mut f), keys(&mut f)), {
        (vec!["b".into()], "b".into())
    });
}

#[test]
fn a_lone_fullscreen_window_has_no_partner() {
    let mut f = set_up();
    let a = open(&mut f, "a");
    settle(&mut f, &[&a]);
    go_fullscreen(&mut f, &a);
    f.press(&[SUPER, ENTER]);
    settle(&mut f, &[&a]);
    assert!(is_fullscreen(&mut f, &a));
}

/// Until the program has answered, the others stay: a small window on black looks broken.
#[test]
fn the_others_stay_until_fullscreen_is_there() {
    let mut f = set_up();
    let a = open(&mut f, "a");
    let b = open(&mut f, "b");
    settle(&mut f, &wins(&a, &b));
    let is_seen = |f: &mut Fixture| {
        let id = with_mapped(f, &b, |mapped| mapped.window.clone());
        let ws = f.niri().layout.active_workspace().unwrap();
        ws.field().is_seen(&id)
    };
    f.press(&[SUPER, SHIFT, F]);
    assert!(is_seen(&mut f));
    settle(&mut f, &wins(&a, &b));
    assert!(!is_seen(&mut f));
    // It rests at the size of the screen, so it never stands alone when it comes back.
    f.press(&[SUPER, ONE + 1]);
    settle(&mut f, &wins(&a, &b));
    f.press(&[SUPER, ONE]);
    f.niri_complete_animations();
    f.niri_state().refresh_and_flush_clients();
    assert!(!is_seen(&mut f));
}

/// Somebody has it in the settings, but here hovering must not move anything.
#[test]
fn focus_follows_no_mouse_to_a_thing_at_rest() {
    let config = CONFIG.replacen("input {", "input { focus-follows-mouse;", 1);
    let mut f = Fixture::with_config(Config::parse_mem(&config).unwrap());
    f.add_output(1, (1920, 1080));
    let a = open(&mut f, "a");
    let b = open(&mut f, "b");
    settle(&mut f, &wins(&a, &b));
    f.point_at(960., 500.);
    let (x, y) = centre(&mut f, &b);
    f.point_at(x, y);
    f.point_at(x + 1., y);
    assert_eq!(keys(&mut f), "a");
    // Between the two of a pair it does what it says.
    pair(&mut f, &a, &b);
    let (x, y) = centre(&mut f, &b);
    f.point_at(x, y);
    assert_eq!((middle(&mut f).len(), keys(&mut f)), (2, "b".into()));
}

/// A program that cannot be as narrow as half is drawn smaller. Somebody selects text in it.
#[test]
fn a_drag_in_a_window_that_is_drawn_smaller() {
    let mut f = set_up();
    let client = f.add_client();
    let ears = Ears::new(&mut f, client);
    let a = open_with(&mut f, client, "a", None, |w| {
        w.xdg_toplevel.set_min_size(1100, 1);
    });
    let b = open(&mut f, "b");
    pair(&mut f, &a, &b);
    wait(&mut f, 260);
    let Place { rect, zoom } = drawn(&mut f, &a);
    assert!(zoom < 0.8, "{zoom}");

    let (x, y) = (rect.loc.x, rect.loc.y);
    f.point_at(x + 50., y + 100.);
    f.button(BUTTON_LEFT, true);
    hush(&mut f, &a, &ears);
    // Also outside of it, as every program can count on.
    for (dx, dy) in [(650., 100.), (650., 700.), (-20., 300.), (900., 300.)] {
        f.point_at(x + dx, y + dy);
        f.double_roundtrip(client);
        let heard = ears.heard();
        let [Heard::Mouse(sx, sy)] = heard[..] else {
            panic!("{heard:?}");
        };
        assert!((sx - dx / zoom).abs() < 1. && (sy - dy / zoom).abs() < 1.);
    }
    f.button(BUTTON_LEFT, false);
    f.double_roundtrip(client);
    assert!(ears.heard().contains(&Heard::Button(BUTTON_LEFT, false)));
    assert!(!f.niri().seat.get_pointer().unwrap().is_grabbed());
}

/// `--id` means this window, and a rule that lets a window float does not make its first size right.
#[test]
fn wide_and_the_first_size_mean_the_right_window() {
    let rule = "window-rule { match title=\"b\"; open-floating true; }";
    let config = Config::parse_mem(&format!("{CONFIG}\n{rule}")).unwrap();
    let mut f = Fixture::with_config(config);
    f.add_output(1, (1920, 1080));
    let a = open(&mut f, "a");
    let client = f.add_client();
    let b = open_with(&mut f, client, "b", Some((300, 200)), |_| ());
    settle(&mut f, &[&a]);
    f.press(&[SUPER, ONE + 1]);
    settle(&mut f, &[&b]);
    assert_eq!(own(&mut f, &b), MIDDLE);

    let id = Some(thing(&mut f, &a).id);
    let action = niri_config::Action::Field(What::Wide, id, None);
    f.niri_state().do_action(action, false, InputTime::now());
    f.niri_state().refresh_and_flush_clients();
    assert_eq!(middle(&mut f), ["a"]);
    assert_eq!(new_sizes(&mut f, &b), []);
    assert!(f.niri_state().field().flares[0].wide);
}

/// Those who watch a terminal see no jump when it goes home.
#[test]
fn a_shared_terminal_is_not_read_at_rest() {
    let mut f = set_up();
    let client = f.add_client();
    let t = open_with(&mut f, client, "t", None, app("foot"));
    let b = open(&mut f, "b");
    settle(&mut f, &wins(&t, &b));
    let id = with_mapped(&mut f, &t, |t| {
        t.set_is_window_cast_target(true);
        t.window.clone()
    });
    f.press(&[SUPER, ONE + 1]);
    f.niri_complete_animations();
    let end = Instant::now() + Duration::from_millis(600);
    while Instant::now() < end {
        // The engine forgets it at each refresh, because nobody really watches.
        let ws = f.niri().layout.active_workspace_mut().unwrap();
        ws.field_mut().set_read(&id, true);
        ws.field_mut().set_shared(&id, true);
        ws.arrange();
        assert_eq!(ws.field().field_wake(), None);
        f.niri().advance_animations();
        std::thread::sleep(Duration::from_millis(20));
    }
    let size = with_mapped(&mut f, &t, |t| t.requested_size()).unwrap();
    assert_eq!((size.w, size.h), MIDDLE);
}
