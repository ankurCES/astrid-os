//! Pictures of the screen and of windows for other programs: what is in them, and how often what
//! is shown there may draw.

use std::fs::File;
use std::os::fd::{AsFd as _, FromRawFd as _, OwnedFd};
use std::os::unix::fs::FileExt as _;
use std::sync::{Arc, Mutex};

use smithay::reexports::wayland_protocols::ext::foreign_toplevel_list::v1::client::{
    ext_foreign_toplevel_handle_v1::{self, ExtForeignToplevelHandleV1},
    ext_foreign_toplevel_list_v1::{self, ExtForeignToplevelListV1},
};
use smithay::reexports::wayland_protocols::ext::image_capture_source::v1::client::ext_foreign_toplevel_image_capture_source_manager_v1::ExtForeignToplevelImageCaptureSourceManagerV1;
use smithay::reexports::wayland_protocols::ext::image_capture_source::v1::client::ext_output_image_capture_source_manager_v1::ExtOutputImageCaptureSourceManagerV1;
use smithay::reexports::wayland_protocols::ext::image_copy_capture::v1::client::ext_image_copy_capture_frame_v1::{
    self, ExtImageCopyCaptureFrameV1,
};
use smithay::reexports::wayland_protocols::ext::image_copy_capture::v1::client::ext_image_copy_capture_manager_v1::{
    ExtImageCopyCaptureManagerV1, Options,
};
use smithay::reexports::wayland_protocols::ext::image_copy_capture::v1::client::ext_image_copy_capture_session_v1::{
    self, ExtImageCopyCaptureSessionV1,
};
use smithay::reexports::wayland_protocols_wlr::screencopy::v1::client::zwlr_screencopy_frame_v1::{
    self, ZwlrScreencopyFrameV1,
};
use smithay::reexports::wayland_protocols_wlr::screencopy::v1::client::zwlr_screencopy_manager_v1::ZwlrScreencopyManagerV1;
use wayland_client::protocol::wl_buffer::WlBuffer;
use wayland_client::protocol::wl_seat::WlSeat;
use wayland_client::protocol::wl_shm::{Format, WlShm};
use wayland_client::{event_created_child, Connection, Dispatch, Proxy as _, QueueHandle};

use super::drawn::{color, frame, painters, play, ready_frame, stage};
use super::hand::{ask_for_lock, bind, lock, say, scratch, Quiet};
use super::promises::listen;
use super::*;
use crate::tests::client::State;

/// What a program that takes pictures was told.
#[derive(Default)]
struct Told {
    size: (u32, u32),
    /// How many pictures are done.
    done: usize,
    has_failed: bool,
    /// The engine has ended the whole session.
    is_over: bool,
    windows: Vec<ExtForeignToplevelHandleV1>,
    title: String,
}
type Note = Arc<Mutex<Told>>;

impl Dispatch<ExtForeignToplevelListV1, Note> for State {
    fn event(
        _: &mut Self,
        _: &ExtForeignToplevelListV1,
        event: ext_foreign_toplevel_list_v1::Event,
        note: &Note,
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
        if let ext_foreign_toplevel_list_v1::Event::Toplevel { toplevel } = event {
            note.lock().unwrap().windows.push(toplevel);
        }
    }
    event_created_child!(State, ExtForeignToplevelListV1, [
        ext_foreign_toplevel_list_v1::EVT_TOPLEVEL_OPCODE => (ExtForeignToplevelHandleV1, Note::default()),
    ]);
}

impl Dispatch<ExtForeignToplevelHandleV1, Note> for State {
    fn event(
        _: &mut Self,
        _: &ExtForeignToplevelHandleV1,
        event: ext_foreign_toplevel_handle_v1::Event,
        note: &Note,
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
        if let ext_foreign_toplevel_handle_v1::Event::Title { title } = event {
            note.lock().unwrap().title = title;
        }
    }
}

impl Dispatch<ExtImageCopyCaptureSessionV1, Note> for State {
    fn event(
        _: &mut Self,
        _: &ExtImageCopyCaptureSessionV1,
        event: ext_image_copy_capture_session_v1::Event,
        note: &Note,
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
        match event {
            ext_image_copy_capture_session_v1::Event::BufferSize { width, height } => {
                note.lock().unwrap().size = (width, height);
            }
            ext_image_copy_capture_session_v1::Event::Stopped => {
                note.lock().unwrap().is_over = true;
            }
            _ => (),
        }
    }
}

impl Dispatch<ExtImageCopyCaptureFrameV1, Note> for State {
    fn event(
        _: &mut Self,
        _: &ExtImageCopyCaptureFrameV1,
        event: ext_image_copy_capture_frame_v1::Event,
        note: &Note,
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
        let mut told = note.lock().unwrap();
        match event {
            ext_image_copy_capture_frame_v1::Event::Ready => told.done += 1,
            ext_image_copy_capture_frame_v1::Event::Failed { .. } => told.has_failed = true,
            _ => (),
        }
    }
}

impl Dispatch<ZwlrScreencopyFrameV1, Note> for State {
    fn event(
        _: &mut Self,
        _: &ZwlrScreencopyFrameV1,
        event: zwlr_screencopy_frame_v1::Event,
        note: &Note,
        _: &Connection,
        _: &QueueHandle<Self>,
    ) {
        let mut told = note.lock().unwrap();
        match event {
            zwlr_screencopy_frame_v1::Event::Buffer { width, height, .. } => {
                told.size = (width, height);
            }
            zwlr_screencopy_frame_v1::Event::Ready { .. } => told.done += 1,
            zwlr_screencopy_frame_v1::Event::Failed => told.has_failed = true,
            _ => (),
        }
    }
}

/// What it looks at.
#[derive(Clone, Copy, Debug, PartialEq)]
enum Way {
    /// The screen, as `grim` does with an older engine.
    Wlr,
    Screen,
    /// The window with this title.
    Window(&'static str),
    /// Only the pointer, and where it is.
    Pointer,
}

/// A program that takes pictures.
struct Camera {
    client: ClientId,
    way: Way,
    note: Note,
    wlr: Option<ZwlrScreencopyManagerV1>,
    session: Option<ExtImageCopyCaptureSessionV1>,
    page: Option<(File, WlBuffer)>,
    frame: Option<ExtImageCopyCaptureFrameV1>,
    asked: usize,
}

impl Camera {
    fn new(f: &mut Fixture, way: Way) -> Self {
        let client = f.add_client();
        Self::of(f, client, way)
    }

    /// Of a program that is connected already.
    fn of(f: &mut Fixture, client: ClientId, way: Way) -> Self {
        let note = Note::default();
        let qh = f.client(client).qh.clone();
        let source = match way {
            Way::Wlr => None,
            Way::Screen | Way::Pointer => {
                let sources: ExtOutputImageCaptureSourceManagerV1 = bind(f, client);
                let output = f
                    .client(client)
                    .state
                    .outputs
                    .keys()
                    .next()
                    .unwrap()
                    .clone();
                Some(sources.create_source(&output, &qh, Quiet))
            }
            Way::Window(title) => {
                let program = f.client(client);
                let list = ExtForeignToplevelListV1::interface().name;
                let mut globals = program.state.globals.iter();
                let global = globals.find(|x| x.interface == list).unwrap().name;
                let registry = program.display.get_registry(&qh, Quiet);
                let _: ExtForeignToplevelListV1 = registry.bind(global, 1, &qh, note.clone());
                let sources: ExtForeignToplevelImageCaptureSourceManagerV1 = bind(f, client);
                f.double_roundtrip(client);
                let windows = note.lock().unwrap().windows.clone();
                let is_it = |window: &&ExtForeignToplevelHandleV1| {
                    window.data::<Note>().unwrap().lock().unwrap().title == title
                };
                let window = windows.iter().find(is_it).unwrap().clone();
                Some(sources.create_source(&window, &qh, Quiet))
            }
        };
        let session = source.map(|source| {
            let sessions: ExtImageCopyCaptureManagerV1 = bind(f, client);
            if way == Way::Pointer {
                let seat: WlSeat = bind(f, client);
                let pointer = seat.get_pointer(&qh, Quiet);
                let session = sessions.create_pointer_cursor_session(&source, &pointer, &qh, Quiet);
                return session.get_capture_session(&qh, note.clone());
            }
            sessions.create_session(&source, Options::empty(), &qh, note.clone())
        });
        let wlr = (way == Way::Wlr).then(|| bind(f, client));
        f.double_roundtrip(client);
        Self {
            client,
            way,
            note,
            wlr,
            session,
            page: None,
            frame: None,
            asked: 0,
        }
    }

    fn page(&mut self, f: &mut Fixture) -> WlBuffer {
        let (w, h) = self.note.lock().unwrap().size;
        let size = w * h * 4;
        let fd = unsafe { OwnedFd::from_raw_fd(libc::memfd_create(c"page".as_ptr(), 0)) };
        let file = File::from(fd);
        file.set_len(size.into()).unwrap();
        let shm: WlShm = bind(f, self.client);
        let qh = f.client(self.client).qh.clone();
        let pool = shm.create_pool(file.as_fd(), size as i32, &qh, Quiet);
        let (w, h) = (w as i32, h as i32);
        let format = match self.way {
            Way::Pointer => Format::Argb8888,
            _ => Format::Xrgb8888,
        };
        let page = pool.create_buffer(0, w, h, w * 4, format, &qh, Quiet);
        self.page = Some((file, page.clone()));
        page
    }

    /// Asks for the next picture. It comes when something has changed, and with the older way at
    /// once.
    fn ask(&mut self, f: &mut Fixture) {
        let qh = f.client(self.client).qh.clone();
        self.asked += 1;
        if let Some(session) = self.session.clone() {
            let page = self.page(f);
            if let Some(last) = self.frame.take() {
                last.destroy();
            }
            let frame = session.create_frame(&qh, self.note.clone());
            frame.attach_buffer(&page);
            frame.capture();
            self.frame = Some(frame);
        } else {
            let output = f.client(self.client).state.outputs.keys().next();
            let output = output.unwrap().clone();
            let camera = self.wlr.as_ref().unwrap();
            let frame = camera.capture_output(0, &output, &qh, self.note.clone());
            f.double_roundtrip(self.client);
            let page = self.page(f);
            frame.copy(&page);
        }
        f.double_roundtrip(self.client);
    }

    fn has_it(&self) -> bool {
        let told = self.note.lock().unwrap();
        assert!(!told.has_failed, "{:?}", self.way);
        told.done == self.asked
    }

    /// The colors in the picture that came, each once.
    fn colors(&mut self, f: &mut Fixture) -> Vec<[u8; 3]> {
        for _ in 0..50 {
            if self.has_it() {
                break;
            }
            wait(f, 20);
            f.double_roundtrip(self.client);
        }
        assert!(self.has_it(), "{:?}", self.way);
        let (file, _) = self.page.as_ref().unwrap();
        let mut data = vec![0; file.metadata().unwrap().len() as usize];
        file.read_exact_at(&mut data, 0).unwrap();
        let mut colors: Vec<_> = data
            .chunks_exact(4)
            .map(|px| [px[2], px[1], px[0]])
            .collect();
        colors.sort_unstable();
        colors.dedup();
        colors
    }
}

const RED: [u8; 3] = [255, 0, 0];
const BLACK: [u8; 3] = [0, 0, 0];

/// Behind the lock every picture for others is black, by each way to get one. The black one comes
/// by itself to whoever films, and what the person sees is still the lock.
#[test]
fn egl_behind_the_lock_every_picture_is_black() {
    let mut f = stage((1920, 1080), 1., "");
    let a = open(&mut f, "a");
    settle(&mut f, &[&a]);
    color(&mut f, &a, RED);
    f.point_at(960., 540.);
    let ways = [Way::Wlr, Way::Screen, Way::Window("a")];
    let mut cameras = ways.map(|way| Camera::new(&mut f, way));
    for camera in &mut cameras {
        camera.ask(&mut f);
        let colors = camera.colors(&mut f);
        assert!(colors.contains(&RED), "{:?} {colors:?}", camera.way);
    }
    // The next ones: nothing changes, so they wait.
    for camera in &mut cameras[1..] {
        camera.ask(&mut f);
    }
    wait(&mut f, 100);
    assert!(cameras[1..].iter().all(|camera| !camera.has_it()));

    // From the moment when the lock is asked for, although the screen still shows everything.
    let lock = ask_for_lock(&mut f);
    for way in ways {
        let mut camera = Camera::new(&mut f, way);
        camera.ask(&mut f);
        assert_eq!(camera.colors(&mut f), [BLACK], "{way:?}");
    }
    assert!(!f.niri().is_locked());
    wait(&mut f, 1200);
    assert!(f.niri().is_locked());
    for camera in &mut cameras {
        if camera.way == Way::Wlr {
            camera.ask(&mut f);
        }
        assert_eq!(camera.colors(&mut f), [BLACK], "{:?}", camera.way);
    }
    let seen = frame(&mut f);
    assert!(![RED, BLACK].contains(&seen.at(960, 540)));
    // Whoever comes only now gets nothing else.
    for way in ways {
        let mut camera = Camera::new(&mut f, way);
        camera.ask(&mut f);
        assert_eq!(camera.colors(&mut f), [BLACK], "{way:?}");
    }

    for camera in &mut cameras[1..] {
        camera.ask(&mut f);
    }
    lock.unlock_and_destroy();
    for client in &f.state.clients {
        client.connection.flush().unwrap();
    }
    wait(&mut f, 50);
    for camera in &mut cameras {
        if camera.way == Way::Wlr {
            camera.ask(&mut f);
        }
        assert!(camera.colors(&mut f).contains(&RED), "{:?}", camera.way);
    }
}

/// Escape for a second ends every picture for others, by each way to get one: the one that somebody
/// waits for, and all that are asked for later. Many programs begin anew by themselves when they are
/// told of the end, so whoever has looked before gets nothing until it connects anew.
#[test]
fn egl_nobody_takes_pictures_after_escape() {
    let ways = [Way::Wlr, Way::Screen, Way::Window("a"), Way::Pointer];
    for way in ways {
        let mut f = stage((1920, 1080), 1., "");
        let a = open(&mut f, "a");
        settle(&mut f, &[&a]);
        color(&mut f, &a, RED);
        f.point_at(960., 540.);
        let mut camera = Camera::new(&mut f, way);
        camera.ask(&mut f);
        assert!(!camera.colors(&mut f).is_empty());
        if way != Way::Wlr {
            camera.ask(&mut f);
        }
        // Another one looks only now and then, and not at that moment. A third has never looked.
        let mut rare = Camera::new(&mut f, way);
        rare.ask(&mut f);
        assert!(!rare.colors(&mut f).is_empty());
        rare.session.iter().for_each(|session| session.destroy());
        rare.wlr.iter().for_each(|wlr| wlr.destroy());
        let idle = f.add_client();
        let told = |f: &mut Fixture, camera: &Camera| {
            f.double_roundtrip(camera.client);
            let told = camera.note.lock().unwrap();
            (told.has_failed, told.is_over)
        };
        f.key(ESCAPE, true);
        wait(&mut f, 900);
        assert_eq!(told(&mut f, &camera), (false, false), "{way:?}");
        wait(&mut f, 150);
        f.key(ESCAPE, false);
        assert_eq!(told(&mut f, &camera).1, way != Way::Wlr, "{way:?}");
        camera.ask(&mut f);
        wait(&mut f, 50);
        assert!(told(&mut f, &camera).0, "{way:?}");
        for client in [camera.client, rare.client] {
            let mut again = Camera::of(&mut f, client, way);
            if way == Way::Wlr {
                again.ask(&mut f);
                assert!(told(&mut f, &again).0);
            } else {
                assert!(told(&mut f, &again).1, "{way:?}");
            }
        }
        assert!(f.niri().image_copy_sessions.is_empty());
        assert!(f.niri().image_copy_cursor_sessions.is_empty());

        for client in [idle, f.add_client()] {
            let mut camera = Camera::of(&mut f, client, way);
            camera.ask(&mut f);
            assert!(!camera.colors(&mut f).is_empty(), "{way:?}");
        }
    }
}

/// The older way can also wait until something changes. In an empty Flare nothing does.
#[test]
fn egl_nobody_waits_for_a_picture_after_escape() {
    let mut f = stage((1920, 1080), 1., "");
    let mut camera = Camera::new(&mut f, Way::Wlr);
    let client = camera.client;
    let name = ZwlrScreencopyManagerV1::interface().name;
    let mut globals = f.client(client).state.globals.iter();
    let global = globals.find(|x| x.interface == name).unwrap().name;
    let qh = f.client(client).qh.clone();
    let registry = f.client(client).display.get_registry(&qh, Quiet);
    let wlr: ZwlrScreencopyManagerV1 = registry.bind(global, 2, &qh, Quiet);
    camera.wlr = Some(wlr.clone());
    let output = f.client(client).state.outputs.keys().next();
    let output = output.unwrap().clone();
    camera.ask(&mut f);
    assert!(!camera.colors(&mut f).is_empty());
    let mut wait_for_change = |f: &mut Fixture, note: &Note| {
        let frame = wlr.capture_output(0, &output, &qh, note.clone());
        f.double_roundtrip(client);
        camera.note = note.clone();
        frame.copy_with_damage(&camera.page(f));
        f.double_roundtrip(client);
    };
    let [next, late] = [(); 2].map(|()| Note::default());
    let has_failed = |note: &Note| note.lock().unwrap().has_failed;
    say(&mut f, What::Stop, None);
    wait_for_change(&mut f, &next);
    f.key(ESCAPE, true);
    wait(&mut f, 900);
    f.double_roundtrip(client);
    assert!(next.lock().unwrap().done == 0 && !has_failed(&next));
    wait(&mut f, 150);
    f.double_roundtrip(client);
    assert!(has_failed(&next));
    wait_for_change(&mut f, &late);
    assert!(has_failed(&late));
}

/// A key or a word also puts a single window into a file. Once the lock is asked for there is none.
#[test]
fn egl_no_window_is_saved_on_the_way_to_the_lock() {
    let mut f = stage((1920, 1080), 1., "");
    let a = open(&mut f, "a");
    settle(&mut f, &[&a]);
    color(&mut f, &a, RED);
    let mut hear = listen(&mut f, "field-saved");
    // Or the first one may be done before anybody hears it.
    hear(&mut f, "", 50);
    let id = f.niri().layout.windows().next().unwrap().1.id().get();
    let mut save = |f: &mut Fixture| {
        let files = ["active", "by-id"].map(scratch);
        let [active, by_id] = files
            .each_ref()
            .map(|file| Some(file.to_str().unwrap().to_owned()));
        let by_id = niri_config::Action::ScreenshotWindowById {
            id,
            write_to_disk: true,
            show_pointer: true,
            send_notification: false,
            path: by_id,
        };
        let active = niri_config::Action::ScreenshotWindow(true, true, false, active);
        for action in [active, by_id] {
            f.niri_state().do_action(action, false, InputTime::now());
        }
        let count = hear(f, "ScreenshotCaptured", 600);
        (count, files.map(|file| std::fs::remove_file(file).is_ok()))
    };
    assert_eq!(save(&mut f), (2, [true; 2]));
    let _lock = ask_for_lock(&mut f);
    assert_eq!(save(&mut f), (0, [false; 2]));
    assert!(!f.niri().is_locked());
}

/// Nor does the whole screen leave the engine then in a file, or a color of it: neither for a program
/// that asks over the bus, nor through a key or a word, also if somebody was choosing already.
#[test]
fn egl_no_screen_is_saved_on_the_way_to_the_lock() {
    use niri_config::Action::{ConfirmScreenshot, Screenshot, ScreenshotScreen};

    use crate::dbus::gnome_shell_screenshot::{NiriToScreenshot, ScreenshotToNiri};
    let mut f = stage((1920, 1080), 1., "");
    let a = open(&mut f, "a");
    settle(&mut f, &[&a]);
    color(&mut f, &a, RED);
    f.point_at(960., 540.);
    let file = scratch("screen");
    let path = Some(file.to_str().unwrap().to_owned());
    f.niri().config.borrow_mut().screenshot_path.0 = path.clone();
    let act = |f: &mut Fixture, action| f.niri_state().do_action(action, false, InputTime::now());
    let choose = |f: &mut Fixture| act(f, Screenshot(false, false, path.clone()));
    let pick = |f: &mut Fixture| {
        let (tx, rx) = async_channel::bounded(1);
        f.niri_state().handle_pick_color(tx);
        rx
    };
    // Whether there is anything of the window in what was saved or picked.
    let has_red = |f: &mut Fixture| {
        for _ in 0..20 {
            if !file.exists() {
                wait(f, 10);
            }
        }
        wait(f, 20);
        let Ok(picture) = File::open(&file) else {
            return false;
        };
        std::fs::remove_file(&file).unwrap();
        let picture = png::Decoder::new(std::io::BufReader::new(picture));
        let mut picture = picture.read_info().unwrap();
        let mut data = vec![0; picture.output_buffer_size().unwrap()];
        picture.next_frame(&mut data).unwrap();
        data.chunks_exact(4).any(|px| px[..3] == RED)
    };
    let finish = |f: &mut Fixture| {
        let write_to_disk = true;
        act(f, ConfirmScreenshot { write_to_disk });
        has_red(f)
    };
    let press = |f: &mut Fixture, rx: async_channel::Receiver<Option<niri_ipc::PickedColor>>| {
        f.button(272, true);
        f.button(272, false);
        rx.try_recv().ok().flatten().is_some()
    };
    let all = |f: &mut Fixture| {
        let (tx, rx) = async_channel::unbounded();
        let ask = ScreenshotToNiri::TakeScreenshot {
            include_cursor: false,
        };
        f.niri_state().on_screen_shot_msg(&tx, ask);
        let NiriToScreenshot::ScreenshotResult(saved) = rx.recv_blocking().unwrap();
        assert!(saved.is_some());
        let bus = has_red(f);
        act(f, ScreenshotScreen(true, true, false, path.clone()));
        let word = has_red(f);
        choose(f);
        let chosen = finish(f);
        let rx = pick(f);
        [bus, word, chosen, press(f, rx)]
    };
    assert_eq!(all(&mut f), [true; 4]);

    choose(&mut f);
    let rx = pick(&mut f);
    let _lock = ask_for_lock(&mut f);
    let chosen = finish(&mut f);
    let picked = press(&mut f, rx);
    let on_the_way = all(&mut f);
    assert!(!f.niri().is_locked());
    wait(&mut f, 1000);
    assert!(f.niri().is_locked());
    let seen = ([chosen, picked], on_the_way, all(&mut f));
    assert_eq!(seen, ([false; 2], [false; 4], [false; 4]));
}

/// Whoever watches a window is told where the pointer is on it, but not once the lock is asked for.
#[test]
fn nobody_sees_the_pointer_on_the_way_to_the_lock() {
    let mut f = set_up();
    let a = open(&mut f, "a");
    settle(&mut f, &[&a]);
    f.point_at(960., 540.);
    let is_seen = |f: &mut Fixture| {
        let niri = f.niri();
        let (_, mapped) = niri.layout.windows().next().unwrap();
        niri.pointer_pos_for_window_cast(mapped).is_some()
    };
    assert!(is_seen(&mut f));
    let _lock = ask_for_lock(&mut f);
    assert!(!is_seen(&mut f));
}

/// The shell hears of the first picture already, whichever way it was taken.
#[test]
fn egl_nobody_takes_a_picture_unseen() {
    let ways = [Way::Wlr, Way::Screen, Way::Window("a")];
    for (n, way) in ways.into_iter().enumerate() {
        let mut f = stage((1920, 1080), 1., "");
        let a = open(&mut f, "a");
        settle(&mut f, &[&a]);
        let mut hear = listen(&mut f, &format!("field-taken-{n}"));
        let mut camera = Camera::new(&mut f, way);
        assert_eq!(hear(&mut f, "ScreenTaken", 50), 0, "{way:?}");
        camera.ask(&mut f);
        assert_eq!(hear(&mut f, "ScreenTaken", 50), 1, "{way:?}");
    }
}

/// A window that is shown only to somebody outside draws as often as the one in the middle: in
/// another Flare, at rest, and behind the lock. The others there do not.
#[test]
fn egl_what_is_shown_outside_is_not_slow() {
    for place in ["at rest", "in another Flare", "behind the lock"] {
        let mut f = stage((1920, 1080), 1., "");
        let wins = ["a", "b"].map(|title| open(&mut f, title));
        let mut painters = painters(&mut f, &wins.each_ref());
        assert_eq!(middle(&mut f), ["a"]);
        // The same way as a video call does it: a picture, and at once the next one.
        let mut camera = Camera::new(&mut f, Way::Window("b"));
        for _ in 0..2 {
            camera.ask(&mut f);
            painters[1].show(&mut f, (0, 0, 8, 8));
            wait(&mut f, 50);
        }
        match place {
            "in another Flare" => word(&mut f, What::NewFlare),
            "behind the lock" => drop(lock(&mut f)),
            _ => (),
        }
        settle(&mut f, &[]);
        // Longer than niri waits before it tells a window that nobody sees it.
        let rates = play(&mut f, &mut painters, 3500, None);
        println!("{place} {rates:?}");
        assert!(rates[1].is_full(), "{place} {rates:?}");
        assert!(rates[1].second > 100., "{place} {rates:?}");
        let is_seen = place == "at rest";
        assert_eq!(rates[0].is_full(), is_seen, "{place} {rates:?}");
        let sleeps = |f: &mut Fixture, win: &Win| {
            let asked = window(f, win).configures_received.last().unwrap();
            asked.1.states.contains(&xdg_toplevel::State::Suspended)
        };
        assert!(!sleeps(&mut f, &wins[1]), "{place}");
        assert_eq!(sleeps(&mut f, &wins[0]), !is_seen, "{place}");
    }
}

/// What rests in the present Flare is seen, and is never told otherwise. In another one it is.
#[test]
fn egl_what_rests_is_seen() {
    let mut f = stage((1920, 1080), 1., "");
    let wins = ["a", "b", "c"].map(|title| open(&mut f, title));
    let mut painters = painters(&mut f, &wins.each_ref());
    let sleeps = |f: &mut Fixture| {
        wins.each_ref().map(|win| {
            let asked = window(f, win).configures_received.last().unwrap();
            asked.1.states.contains(&xdg_toplevel::State::Suspended)
        })
    };
    play(&mut f, &mut painters, 3500, None);
    assert_eq!(sleeps(&mut f), [false; 3]);
    word(&mut f, What::NewFlare);
    play(&mut f, &mut painters, 3500, None);
    assert_eq!(sleeps(&mut f), [true; 3]);
    // From afar all of them are seen again.
    word(&mut f, What::Further);
    settle(&mut f, &[]);
    ready_frame(&mut f);
    play(&mut f, &mut painters, 100, None);
    assert_eq!(sleeps(&mut f), [false; 3]);
}
