//! What a box may not do, however much of it was taken over: a piece of Astrid OS that brings its
//! own page. Each of these is also tried by a program like any other, which may.

use smithay::reexports::wayland_protocols::wp::idle_inhibit::zv1::client::zwp_idle_inhibit_manager_v1::ZwpIdleInhibitManagerV1;
use smithay::reexports::wayland_protocols::wp::idle_inhibit::zv1::client::zwp_idle_inhibitor_v1::ZwpIdleInhibitorV1;
use smithay::reexports::wayland_protocols::wp::keyboard_shortcuts_inhibit::zv1::client::zwp_keyboard_shortcuts_inhibit_manager_v1::ZwpKeyboardShortcutsInhibitManagerV1;
use smithay::reexports::wayland_protocols::wp::pointer_constraints::zv1::client::zwp_confined_pointer_v1::ZwpConfinedPointerV1;
use smithay::reexports::wayland_protocols::wp::pointer_constraints::zv1::client::zwp_locked_pointer_v1::ZwpLockedPointerV1;
use smithay::reexports::wayland_protocols::wp::pointer_constraints::zv1::client::zwp_pointer_constraints_v1::{Lifetime, ZwpPointerConstraintsV1};
use smithay::reexports::wayland_protocols::wp::pointer_warp::v1::client::wp_pointer_warp_v1::WpPointerWarpV1;
use smithay::wayland::pointer_constraints::with_pointer_constraint;
use wayland_client::protocol::wl_registry::{self, WlRegistry};
use wayland_client::{delegate_noop, Connection, Dispatch, Proxy, QueueHandle};

use super::program::Ears;
use super::*;
use crate::niri::BOX;
use crate::tests::client::State;

struct Found;
impl Dispatch<WlRegistry, Found> for State {
    fn event(
        _: &mut Self,
        _: &WlRegistry,
        _: wl_registry::Event,
        _: &Found,
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
    }
}
delegate_noop!(State: ignore ZwpIdleInhibitManagerV1);
delegate_noop!(State: ignore ZwpIdleInhibitorV1);
delegate_noop!(State: ignore ZwpPointerConstraintsV1);
delegate_noop!(State: ignore ZwpLockedPointerV1);
delegate_noop!(State: ignore ZwpConfinedPointerV1);
delegate_noop!(State: ignore WpPointerWarpV1);

fn names(f: &mut Fixture, client: ClientId) -> Vec<String> {
    let globals = f.client(client).state.globals.iter();
    globals.map(|global| global.interface.clone()).collect()
}

fn bind<T: Proxy + 'static>(f: &mut Fixture, client: ClientId) -> T
where
    State: Dispatch<T, ()>,
{
    let client = f.client(client);
    let registry = client.display.get_registry(&client.qh, Found);
    let mut globals = client.state.globals.iter();
    let found = globals.find(|global| global.interface == T::interface().name);
    registry.bind(found.unwrap().name, 1, &client.qh, ())
}

/// Everything at once: the whole screen, the light, the keys and the pointer, to keep it and to
/// move it. Says what it got.
fn grasps(sandbox: Option<&str>) -> [bool; 5] {
    let mut f = set_up();
    let client = f.add_client_in(sandbox);
    let win = open_with(&mut f, client, "Drawing", None, |_| ());
    f.niri_complete_animations();
    let ears = Ears::new(&mut f, client);
    let qh = f.client(client).qh.clone();

    let light: ZwpIdleInhibitManagerV1 = bind(&mut f, client);
    light.create_inhibitor(&win.surface, &qh, ());
    let keys: ZwpKeyboardShortcutsInhibitManagerV1 = bind(&mut f, client);
    keys.inhibit_shortcuts(&win.surface, &ears.seat(), &qh, ());
    f.point_at(960., 540.);
    f.double_roundtrip(client);
    let warp: WpPointerWarpV1 = bind(&mut f, client);
    warp.warp_pointer(&win.surface, &ears.mouse(), 3., 3., ears.entered());
    f.double_roundtrip(client);
    let seat = f.niri().seat.clone();
    let at = seat.get_pointer().unwrap().current_location();
    let warped = at != (960., 540.).into();
    let pointer: ZwpPointerConstraintsV1 = bind(&mut f, client);
    let mouse = ears.seat().get_pointer(&qh, ears.clone());
    pointer.lock_pointer(&win.surface, &mouse, None, Lifetime::Persistent, &qh, ());
    f.double_roundtrip(client);
    f.point_at(961., 541.);

    let pointer = f.niri().seat.get_pointer().unwrap();
    let under = pointer.current_focus().unwrap();
    let locked = with_pointer_constraint(&under, &pointer, |c| c.unwrap().is_active());
    let light = !f.niri().idle_inhibiting_surfaces.is_empty();
    let shortcuts = &f.niri().keyboard_shortcuts_inhibiting_surfaces;
    let keys = !shortcuts.is_empty();

    window(&mut f, &win).set_fullscreen(None);
    f.double_roundtrip(client);
    let asked = window(&mut f, &win).configures_received.last().unwrap();
    let whole = asked.1.states.contains(&xdg_toplevel::State::Fullscreen);
    [whole, light, keys, locked, warped]
}

#[test]
fn a_box_gets_neither_the_screen_nor_the_light_nor_the_keys_nor_the_pointer() {
    assert_eq!(grasps(None), [true; 5]);
    assert_eq!(grasps(Some("org.flatpak")), [true; 5]);
    assert_eq!(grasps(Some(BOX)), [false; 5]);
}

#[test]
fn a_box_can_not_begin_on_the_whole_screen() {
    for (sandbox, may) in [(None, true), (Some(BOX), false)] {
        let mut f = set_up();
        let client = f.add_client_in(sandbox);
        let win = open_with(&mut f, client, "Drawing", None, |w| w.set_fullscreen(None));
        let asked = window(&mut f, &win).configures_received.last().unwrap();
        let whole = asked.1.states.contains(&xdg_toplevel::State::Fullscreen);
        assert_eq!(whole, may);
    }
}

#[test]
fn a_box_sees_no_clipboard() {
    let mut f = set_up();
    let copying = [
        "wl_data_device_manager",
        "zwp_primary_selection_device_manager_v1",
    ];
    for (sandbox, may) in [
        (None, true),
        (Some("org.flatpak"), true),
        (Some(BOX), false),
    ] {
        let client = f.add_client_in(sandbox);
        let names = names(&mut f, client);
        for name in copying {
            assert_eq!(names.iter().any(|n| n == name), may, "{sandbox:?} {name}");
        }
        // What only programs outside of any sandbox may use.
        let may = sandbox.is_none();
        let doors = [
            "zwlr_layer_shell_v1",
            "ext_data_control_manager_v1",
            "zwlr_screencopy_manager_v1",
            "ext_image_copy_capture_manager_v1",
            "ext_output_image_capture_source_manager_v1",
            "ext_foreign_toplevel_image_capture_source_manager_v1",
            "zwp_virtual_keyboard_manager_v1",
            "zwlr_virtual_pointer_manager_v1",
            "zwp_input_method_manager_v2",
            "ext_session_lock_manager_v1",
        ];
        for door in doors {
            assert_eq!(names.iter().any(|n| n == door), may, "{sandbox:?} {door}");
        }
        // Nobody may take keys for itself wherever the person is.
        assert!(!names.iter().any(|n| n == "xx_hotkey_manager_v1"));
    }
    let mut f = Fixture::new();
    let client = f.add_client();
    assert!(names(&mut f, client)
        .iter()
        .any(|n| n == "xx_hotkey_manager_v1"));
}
