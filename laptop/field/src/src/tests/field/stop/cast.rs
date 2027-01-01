//! Casts as real programs have them, through a bus and a PipeWire of their own.

use std::cell::RefCell;
use std::collections::HashMap;
use std::io::Cursor;
use std::os::fd::OwnedFd;
use std::path::Path;
use std::process::{Child, Stdio};
use std::rc::Rc;
use std::sync::atomic::{AtomicBool, AtomicU32, Ordering};
use std::sync::mpsc::{channel, Receiver};
use std::sync::Arc;
use std::thread;
use std::time::Instant;

use pipewire::context::ContextRc;
use pipewire::core::CoreRc;
use pipewire::link::Link;
use pipewire::loop_::Timeout;
use pipewire::main_loop::MainLoopRc;
use pipewire::properties::{properties, PropertiesBox};
use pipewire::spa::buffer::{Data, DataType};
use pipewire::spa::param::format::{FormatProperties, MediaSubtype, MediaType};
use pipewire::spa::param::video::{VideoFormat, VideoInfoRaw};
use pipewire::spa::param::ParamType;
use pipewire::spa::pod::serialize::PodSerializer;
use pipewire::spa::pod::{self, Object, Pod, Property, PropertyFlags};
use pipewire::spa::sys::SPA_PARAM_BUFFERS_dataType;
use pipewire::spa::utils::{Direction, Fraction, Rectangle, SpaTypes};
use pipewire::stream::{StreamFlags, StreamListener, StreamRc, StreamState};
use pipewire::sys::pw_buffer;
use smithay::backend::allocator::gbm::GbmDevice;
use smithay::backend::egl::EGLDevice;
use smithay::utils::DeviceFd;
use zbus::blocking::{Connection, Proxy};
use zbus::zvariant::{OwnedObjectPath, Value};

use super::*;
use crate::dbus::mutter_screen_cast::PORTAL;
use crate::dbus::DBusServers;

/// What a program sees.
#[derive(Default)]
pub struct Seen {
    pub size: (u32, u32),
    /// The last picture, in blue, green, red, alpha.
    pub picture: Vec<u8>,
    pub is_streaming: bool,
    /// Whether it keeps every picture that comes, and those that it keeps.
    pub is_greedy: bool,
    kept: Vec<*mut pw_buffer>,
}

/// A program that somebody shares a window or the screen with.
pub struct Viewer {
    pub seen: Rc<RefCell<Seen>>,
    /// Whether it was told that the sharing has ended.
    pub is_closed: Arc<AtomicBool>,
    bus: Connection,
    session: Proxy<'static>,
    source: Receiver<u32>,
    link: Option<Link>,
    _listener: StreamListener<VideoInfoRaw>,
    stream: StreamRc,
    core: CoreRc,
    _context: ContextRc,
    main_loop: MainLoopRc,
}

impl Viewer {
    /// Asks for the window with this id, or else for the first screen.
    pub fn new(window: Option<u64>) -> Self {
        Self::of(Connection::session().unwrap(), window)
    }

    /// Of a program that is on the bus already.
    fn of(bus: Connection, window: Option<u64>) -> Self {
        Self::prepare(bus, window).start()
    }

    /// Asks for all of it, but does not begin yet.
    fn prepare(bus: Connection, window: Option<u64>) -> Self {
        // The way of xdg-desktop-portal-gnome.
        let proxy = |path: &str, name: &str| {
            let name = format!("org.gnome.Mutter.ScreenCast{name}");
            let to = "org.gnome.Mutter.ScreenCast";
            Proxy::new_owned(bus.clone(), to, path.to_owned(), name).unwrap()
        };
        let nothing = HashMap::<&str, Value>::new();
        let root = proxy("/org/gnome/Mutter/ScreenCast", "");
        let session: OwnedObjectPath = root.call("CreateSession", &(&nothing,)).unwrap();
        let session = proxy(&session, ".Session");
        let stream: OwnedObjectPath = match window {
            Some(id) => {
                let which = HashMap::from([("window-id", Value::U64(id))]);
                session.call("RecordWindow", &(which,)).unwrap()
            }
            None => {
                let screen = ("headless-1", &nothing);
                session.call("RecordMonitor", &screen).unwrap()
            }
        };
        let stream = proxy(&stream, ".Stream");
        let mut added = stream.receive_signal("PipeWireStreamAdded").unwrap();
        let mut closed = session.receive_signal("Closed").unwrap();
        let (tx, source) = channel();
        thread::spawn(move || {
            // Nothing comes once the program is gone.
            let id = added.next().map(|x| x.body().deserialize().unwrap());
            id.map(|id| tx.send(id))
        });
        let is_closed = Arc::new(AtomicBool::new(false));
        let is_closed_ = is_closed.clone();
        thread::spawn(move || {
            let is_closed = closed.next().is_some();
            is_closed_.store(is_closed, Ordering::SeqCst);
        });

        pipewire::init();
        let main_loop = MainLoopRc::new(None).unwrap();
        let context = ContextRc::new(&main_loop, None).unwrap();
        let core = context.connect_rc(None).unwrap();
        let stream = StreamRc::new(core.clone(), "viewer", PropertiesBox::new()).unwrap();
        let seen = Rc::new(RefCell::new(Seen::default()));
        let (seen_, seen__) = (seen.clone(), seen.clone());
        let listener = stream
            .add_local_listener_with_user_data(VideoInfoRaw::new())
            .state_changed(move |_, _, _, new| {
                seen_.borrow_mut().is_streaming = new == StreamState::Streaming;
            })
            .param_changed(|stream, format, id, param| {
                let Some(param) = param.filter(|_| id == ParamType::Format.as_raw()) else {
                    return;
                };
                format.parse(param).unwrap();
                let buffers = Object {
                    type_: SpaTypes::ObjectParamBuffers.as_raw(),
                    id: ParamType::Buffers.as_raw(),
                    properties: vec![Property::new(
                        SPA_PARAM_BUFFERS_dataType,
                        pod::Value::Int(1 << DataType::DmaBuf.as_raw()),
                    )],
                };
                let buffers = bytes(buffers);
                let mut params = [Pod::from_bytes(&buffers).unwrap()];
                stream.update_params(&mut params).unwrap();
            })
            .process(move |stream, format| {
                let mut seen = seen__.borrow_mut();
                while seen.is_greedy {
                    match unsafe { stream.dequeue_raw_buffer() } {
                        buffer if buffer.is_null() => return,
                        buffer => seen.kept.push(buffer),
                    }
                }
                while let Some(mut buffer) = stream.dequeue_buffer() {
                    let size = (format.size().width, format.size().height);
                    seen.size = size;
                    seen.picture = read(&buffer.datas_mut()[0], size);
                }
            })
            .register()
            .unwrap();

        let format = pod::object!(
            SpaTypes::ObjectParamFormat,
            ParamType::EnumFormat,
            pod::property!(FormatProperties::MediaType, Id, MediaType::Video),
            pod::property!(FormatProperties::MediaSubtype, Id, MediaSubtype::Raw),
            pod::property!(
                FormatProperties::VideoFormat,
                Choice,
                Enum,
                Id,
                VideoFormat::BGRA,
                VideoFormat::BGRA
            ),
            // Rows of pixels, so that they can be read without the chip.
            Property {
                key: FormatProperties::VideoModifier.as_raw(),
                flags: PropertyFlags::MANDATORY,
                value: pod::Value::Long(0),
            },
            pod::property!(
                FormatProperties::VideoSize,
                Choice,
                Range,
                Rectangle,
                Rectangle {
                    width: 640,
                    height: 480
                },
                Rectangle {
                    width: 1,
                    height: 1
                },
                Rectangle {
                    width: 8192,
                    height: 8192
                }
            ),
            pod::property!(
                FormatProperties::VideoFramerate,
                Choice,
                Range,
                Fraction,
                Fraction { num: 0, denom: 1 },
                Fraction { num: 0, denom: 1 },
                Fraction { num: 240, denom: 1 }
            ),
        );
        let format = bytes(format);
        let mut params = [Pod::from_bytes(&format).unwrap()];
        let flags = StreamFlags::empty();
        stream
            .connect(Direction::Input, None, flags, &mut params)
            .unwrap();
        Self {
            seen,
            is_closed,
            bus,
            session,
            source,
            link: None,
            _listener: listener,
            stream,
            core,
            _context: context,
            main_loop,
        }
    }

    fn start(self) -> Self {
        self.session.call::<_, _, ()>("Start", &()).unwrap();
        self
    }

    /// Gives all pictures back that it kept, unseen.
    fn give_back(&mut self) {
        let mut seen = self.seen.borrow_mut();
        seen.is_greedy = false;
        for buffer in seen.kept.drain(..) {
            unsafe { self.stream.queue_raw_buffer(buffer) };
        }
    }

    /// Does whatever there is to do, also what is else done by the program that manages PipeWire.
    pub fn turn(&mut self) {
        self.main_loop
            .loop_()
            .iterate(Timeout::Finite(Duration::ZERO));
        let me = self.stream.node_id();
        if self.link.is_none() && me != u32::MAX {
            if let Ok(source) = self.source.try_recv() {
                let ends = properties! {
                    "link.output.node" => source.to_string(),
                    "link.input.node" => me.to_string(),
                };
                self.link = Some(self.core.create_object("link-factory", &ends).unwrap());
            }
        }
    }
}

fn bytes(object: Object) -> Vec<u8> {
    let value = pod::Value::Object(object);
    let (cursor, _) = PodSerializer::serialize(Cursor::new(Vec::new()), &value).unwrap();
    cursor.into_inner()
}

fn read(data: &Data, (w, h): (u32, u32)) -> Vec<u8> {
    #[repr(C)]
    struct Sync(u64);
    const SYNC: libc::c_ulong = 0x4008_6200;
    let (offset, stride) = (data.chunk().offset(), data.chunk().stride() as usize);
    let len = offset as usize + stride * h as usize;
    let (fd, shared) = (data.fd(), libc::MAP_SHARED);
    let mut rows = Vec::new();
    unsafe {
        let map = libc::mmap(std::ptr::null_mut(), len, libc::PROT_READ, shared, fd, 0);
        assert_ne!(map, libc::MAP_FAILED);
        // Begins to read, waits for the chip, and ends it.
        libc::ioctl(fd, SYNC, &Sync(1));
        let all = std::slice::from_raw_parts(map as *const u8, len);
        for row in all[offset as usize..].chunks(stride) {
            rows.extend_from_slice(&row[..w as usize * 4]);
        }
        libc::ioctl(fd, SYNC, &Sync(1 | 4));
        libc::munmap(map, len);
    }
    rows
}

/// A program that ends with the test.
pub struct Helper(Child);

impl Helper {
    /// Its settings come last in `args`. It is there as soon as `ready` is.
    fn new(name: &str, args: &[&str], text: &str, ready: PathBuf) -> Self {
        let config = ready.with_extension("conf");
        fs::write(&config, text).unwrap();
        let mut program = Command::new(name);
        let program = program.args(args).arg(config).stdin(Stdio::null());
        let program = Self(program.spawn().unwrap());
        let end = Instant::now() + Duration::from_secs(10);
        while !ready.exists() {
            assert!(Instant::now() < end, "{name} does not start");
            thread::sleep(Duration::from_millis(10));
        }
        program
    }

    /// It hangs, or goes on.
    fn hang(&self, does_hang: bool) {
        let signal = if does_hang {
            libc::SIGSTOP
        } else {
            libc::SIGCONT
        };
        unsafe { libc::kill(self.0.id() as i32, signal) };
    }
}

impl Drop for Helper {
    fn drop(&mut self) {
        let _ = self.0.kill();
        let _ = self.0.wait();
    }
}

/// Gives this engine what casts need: the bus, and the chip on which it draws. `false` without one.
pub fn begin(f: &mut Fixture) -> bool {
    let state = f.niri_state();
    state.backend.headless().add_renderer().unwrap();
    let node = state.backend.with_primary_renderer(|renderer| {
        let device = EGLDevice::device_for_display(renderer.egl_context().display());
        let node = device.unwrap().try_get_render_node().ok().flatten();
        node.and_then(|node| node.dev_path())
    });
    let Some(node) = node.flatten() else {
        return false;
    };
    let chip = File::options().read(true).write(true).open(node).unwrap();
    let chip = DeviceFd::from(OwnedFd::from(chip));
    state.backend.headless().gbm = Some(GbmDevice::new(chip).unwrap());
    DBusServers::start(state, false);
    true
}

const BUS: &str = r#"<busconfig><type>session</type><listen>unix:path=DIR/bus</listen>
<policy context="default"><allow send_destination="*" eavesdrop="true"/><allow eavesdrop="true"/><allow own="*"/></policy></busconfig>"#;
const PIPEWIRE: &str = "
context.properties = { core.daemon = true, core.name = pipewire-0 }
context.spa-libs = { support.* = support/libspa-support }
context.modules = [
    { name = libpipewire-module-protocol-native }
    { name = libpipewire-module-client-node }
    { name = libpipewire-module-access }
    { name = libpipewire-module-link-factory }
]
";

/// A bus of its own for this one test. `None` when there is nothing to try here: the test runs
/// again in a process of its own, or this computer has no bus.
pub fn own_bus(name: &str) -> Option<Helper> {
    // Everything of the computer on which this runs stays out of it: its bus, its sound.
    // A short name, or it is too long for a socket.
    let dir = std::env::temp_dir().join(format!("field-{:016x}", fastrand::u64(..)));
    let dir = Out(dir);
    let is_alone = is_alone(&format!("tests::field::{name}"), |again| {
        fs::create_dir(&dir.0).unwrap();
        let bus = format!("unix:path={}/bus", dir.0.display());
        for place in ["XDG_RUNTIME_DIR", "PIPEWIRE_RUNTIME_DIR", "XDG_CONFIG_HOME"] {
            again.env(place, &dir.0);
        }
        again.env_remove("PIPEWIRE_REMOTE");
        again.env("DBUS_SESSION_BUS_ADDRESS", bus);
        again.env("DBUS_SYSTEM_BUS_ADDRESS", "unix:path=/no/such/bus");
    });
    if !is_alone {
        return None;
    }
    if !is_here("dbus-daemon") {
        return None;
    }
    let dir = own_dir();
    let bus = BUS.replace("DIR", dir.to_str().unwrap());
    let args = ["--nofork", "--nopidfile", "--config-file"];
    Some(Helper::new("dbus-daemon", &args, &bus, dir.join("bus")))
}

fn own_dir() -> PathBuf {
    std::env::var_os("XDG_RUNTIME_DIR").unwrap().into()
}

fn is_here(name: &str) -> bool {
    let is_here = Path::new("/usr/bin").join(name).exists();
    if !is_here {
        println!("NOT TRIED: there is no {name} here");
    }
    is_here
}

/// An engine that is on this bus, also though it is no session.
pub fn on_the_bus() -> Fixture {
    let more = "debug { dbus-interfaces-in-non-session-instances; }\nbinds {";
    let config = CONFIG.replace("binds {", more);
    let mut f = Fixture::with_config(Config::parse_mem(&config).unwrap());
    f.add_output(1, (1920, 1080));
    f
}

pub(in crate::tests::field) type IsSo<'a> = &'a dyn Fn(&Seen, bool) -> bool;

/// Whether this is so for all of them at the latest after so many milliseconds.
pub(in crate::tests::field) fn until(
    f: &mut Fixture,
    viewers: &mut [Viewer],
    ms: u64,
    is_so: IsSo,
) -> bool {
    let end = Instant::now() + Duration::from_millis(ms);
    loop {
        f.state.server.dispatch();
        viewers.iter_mut().for_each(Viewer::turn);
        let mut all = viewers.iter();
        let is_so = all.all(|x| is_so(&x.seen.borrow(), x.is_closed.load(Ordering::SeqCst)));
        if is_so || Instant::now() > end {
            return is_so;
        }
        thread::sleep(Duration::from_millis(1));
    }
}

/// An engine that gives casts to real programs, with a red window in the middle.
pub(in crate::tests::field) struct Stage {
    pub(in crate::tests::field) f: Fixture,
    pub(in crate::tests::field) a: Win,
    pub(in crate::tests::field) id: u64,
    bus: Helper,
    pipewire: Helper,
}

impl Stage {
    /// `None` also without PipeWire, or without a chip that draws.
    fn new(name: &str) -> Option<Self> {
        Self::of(&format!("stop::cast::{name}"))
    }

    /// For a test in another file, with its whole name.
    pub(in crate::tests::field) fn of(name: &str) -> Option<Self> {
        let bus = own_bus(name)?;
        if !is_here("pipewire") {
            return None;
        }
        let ready = own_dir().join("pipewire-0");
        let pipewire = Helper::new("pipewire", &["-c"], PIPEWIRE, ready);
        let mut f = on_the_bus();
        if !begin(&mut f) {
            println!("NOT TRIED: no chip draws here");
            return None;
        }
        let a = open(&mut f, "a");
        settle(&mut f, &[&a]);
        let id = f.niri().layout.windows().next().unwrap().1.id().get();
        let mut stage = Self {
            f,
            a,
            id,
            bus,
            pipewire,
        };
        stage.paint([u32::MAX, 0, 0]);
        Some(stage)
    }

    pub(in crate::tests::field) fn paint(&mut self, rgb: [u32; 3]) {
        window(&mut self.f, &self.a).attach_color(rgb, u32::MAX);
        window(&mut self.f, &self.a).commit();
        self.f.double_roundtrip(self.a.client);
    }
}

/// The color in the middle. Everything is opaque, also in a picture that could be otherwise.
pub(in crate::tests::field) fn middle_of(seen: &Seen) -> Option<[u8; 4]> {
    let (w, h) = (seen.size.0 as usize, seen.size.1 as usize);
    let middle = seen.picture.chunks_exact(4).nth(h / 2 * w + w / 2);
    middle.map(|x| x.try_into().unwrap())
}

pub(in crate::tests::field) fn is_red(seen: &Seen, _: bool) -> bool {
    middle_of(seen) == Some([0, 0, 255, 255])
}

pub(in crate::tests::field) fn is_black(seen: &Seen, _: bool) -> bool {
    let mut all = seen.picture.chunks(4);
    !seen.picture.is_empty() && all.all(|x| x[..3] == [0; 3])
}

/// A window that stands still draws nothing by itself. Whoever begins to look, or looks again after
/// a pause, gets it nevertheless.
#[test]
fn egl_a_still_window_comes_at_once() {
    let Some(mut stage) = Stage::new("egl_a_still_window_comes_at_once") else {
        return;
    };
    let mut lost = [0; 3];
    for _ in 0..20 {
        for (what, window) in [Some(stage.id), None].into_iter().enumerate() {
            let v = &mut [Viewer::new(window)];
            lost[what] += u32::from(!until(&mut stage.f, v, 600, &is_red));
            v[0].stream.set_active(false).unwrap();
            until(&mut stage.f, v, 100, &|seen, _| !seen.is_streaming);
            v[0].seen.borrow_mut().picture.clear();
            v[0].stream.set_active(true).unwrap();
            lost[2] += u32::from(!until(&mut stage.f, v, 600, &is_red));
        }
    }
    println!("lost, of 20 windows, of 20 screens, and after 40 pauses: {lost:?}");
    assert_eq!(lost, [0; 3]);
}

/// While a program holds all pictures that there are, none can be drawn. It gets the last one once
/// there is room, and the black one of the lock too.
#[test]
fn egl_the_last_picture_comes_when_there_is_room() {
    let Some(mut stage) = Stage::new("egl_the_last_picture_comes_when_there_is_room") else {
        return;
    };
    let id = stage.id;
    let v = &mut [Viewer::new(Some(id)), Viewer::new(None)];
    assert!(until(&mut stage.f, v, 5000, &is_red));
    let fill = |stage: &mut Stage, v: &mut [Viewer]| {
        v.iter().for_each(|x| x.seen.borrow_mut().is_greedy = true);
        for _ in 0..20 {
            for rgb in [[u32::MAX, 0, 0], [0, 0, u32::MAX]] {
                stage.paint(rgb);
                until(&mut stage.f, v, 20, &|_, _| false);
            }
        }
        v.iter()
            .for_each(|x| assert!(!x.seen.borrow().kept.is_empty()));
    };
    let is_blue = |seen: &Seen, _| middle_of(seen) == Some([255, 0, 0, 255]);
    fill(&mut stage, v);
    v.iter_mut().for_each(Viewer::give_back);
    assert!(until(&mut stage.f, v, 500, &is_blue));

    fill(&mut stage, v);
    let _lock = ask_for_lock(&mut stage.f);
    wait(&mut stage.f, 1500);
    v.iter_mut().for_each(Viewer::give_back);
    assert!(until(&mut stage.f, v, 500, &is_black));
}

/// A program that was killed ends nothing by itself. Its cast goes when it leaves the bus, although
/// PipeWire has not noticed yet, and nobody else's does.
#[test]
fn egl_a_cast_goes_with_the_program_that_asked() {
    let Some(mut stage) = Stage::new("egl_a_cast_goes_with_the_program_that_asked") else {
        return;
    };
    let v = &mut [Viewer::new(Some(stage.id)), Viewer::new(None)];
    assert!(until(&mut stage.f, v, 5000, &is_red));
    let gone = v[0].bus.clone();
    // Whoever only gives a name back stays.
    gone.request_name("x.viewer").unwrap();
    gone.release_name("x.viewer").unwrap();
    until(&mut stage.f, v, 300, &|_, _| false);
    assert_eq!(stage.f.niri().casting.casts.len(), 2);

    gone.close().unwrap();
    until(&mut stage.f, v, 300, &|_, _| false);
    let casts = &stage.f.niri().casting.casts;
    assert_eq!(casts.iter().map(|x| x.window()).collect::<Vec<_>>(), [None]);
    assert!(!v[0].seen.borrow().is_streaming);
    let is_on = |seen: &Seen, is_closed| seen.is_streaming && !is_closed;
    assert!(until(&mut stage.f, &mut v[1..], 0, &is_on));
}

/// Many programs ask again as soon as they are told that a cast is over. Whoever has asked before
/// Escape was held gets none until it is on the bus anew. The portal does: it asks for all others.
#[test]
fn egl_nobody_casts_again_after_escape() {
    let Some(mut stage) = Stage::new("egl_nobody_casts_again_after_escape") else {
        return;
    };
    let _out = Out::new(&mut stage.f);
    let id = Some(stage.id);
    let [idle, portal] = [(); 2].map(|()| Connection::session().unwrap());
    portal.request_name(PORTAL).unwrap();
    // One looks at the window and one at the screen, one looked only before, and one is the portal.
    let mut v = vec![Viewer::new(id), Viewer::new(None), Viewer::new(id)];
    v.push(Viewer::of(portal, None));
    assert!(until(&mut stage.f, &mut v, 5000, &is_red));
    let is_off = |seen: &Seen, is_closed| !seen.is_streaming && is_closed;
    v[2].session.call::<_, _, ()>("Stop", &()).unwrap();
    assert!(until(&mut stage.f, &mut v[2..3], 1000, &is_off));
    // And one has prepared all of it, and begins only later.
    let late = Viewer::prepare(Connection::session().unwrap(), id);

    stage.f.key(ESCAPE, true);
    wait(&mut stage.f, 1050);
    stage.f.key(ESCAPE, false);
    assert!(until(&mut stage.f, &mut v, 1000, &is_off));
    let buses: Vec<_> = v.iter().map(|x| x.bus.clone()).collect();
    let mut again = vec![late.start()];
    for window in [id, None] {
        for bus in &buses[..3] {
            again.push(Viewer::of(bus.clone(), window));
        }
    }
    let is_over = until(&mut stage.f, &mut again, 1000, &is_off);
    let pictures = again.iter().map(|x| !x.seen.borrow().picture.is_empty());
    assert_eq!(pictures.collect::<Vec<_>>(), [false; 7]);
    assert!(is_over);
    assert!(stage.f.niri().casting.casts.is_empty());

    let mut others = vec![Viewer::of(buses[3].clone(), id), Viewer::of(idle, id)];
    others.push(Viewer::new(id));
    assert!(until(&mut stage.f, &mut others, 1000, &is_red));
}

#[test]
fn egl_what_is_shared_is_black_behind_the_lock_and_ends_with_escape() {
    let name = "egl_what_is_shared_is_black_behind_the_lock_and_ends_with_escape";
    let Some(mut stage) = Stage::new(name) else {
        return;
    };
    let out = Out::new(&mut stage.f);
    let id = stage.id;

    let mut viewers = vec![Viewer::new(Some(id)), Viewer::new(None)];
    let v = &mut viewers;
    assert!(until(&mut stage.f, v, 5000, &is_red));

    // Asked for, and its own pictures are not there yet: black already.
    let locked = ask_for_lock(&mut stage.f);
    let client = stage.f.state.clients.last().unwrap().id;
    assert!(until(&mut stage.f, v, 200, &is_black));
    // Whatever happens in the window meanwhile, as long as it takes, and for who comes only now.
    v.push(Viewer::new(Some(id)));
    assert!(until(&mut stage.f, v, 1000, &is_black));
    for _ in 0..20 {
        stage.paint([u32::MAX, 0, 0]);
        until(&mut stage.f, v, 60, &|_, _| false);
        assert!(until(&mut stage.f, v, 0, &is_black));
    }
    assert!(stage.f.niri().is_locked());
    locked.unlock_and_destroy();
    stage.f.double_roundtrip(client);
    assert!(until(&mut stage.f, v, 500, &is_red));

    // The word that stops only her ends nothing.
    say(&mut stage.f, What::Stop, None);
    let is_on = |seen: &Seen, is_closed| seen.is_streaming && !is_closed;
    until(&mut stage.f, v, 200, &|_, _| false);
    assert!(until(&mut stage.f, v, 0, &is_on));

    // Neither the bus nor PipeWire answers any more, and the bus does not even take a letter: the
    // engine waits for none of them.
    for helper in [&stage.bus, &stage.pipewire] {
        helper.hang(true);
    }
    let casts = stage
        .f
        .niri()
        .dbus
        .as_ref()
        .unwrap()
        .conn_screen_cast
        .clone();
    let sent = Arc::new(AtomicU32::new(0));
    let sent_ = sent.clone();
    thread::spawn(move || {
        let (long, nobody) = ("x".repeat(100_000), None::<&str>);
        while sent_.fetch_add(1, Ordering::SeqCst) < 100 {
            let casts = casts.as_ref().unwrap();
            casts.emit_signal(nobody, "/x", "x.x", "X", &long).unwrap();
        }
    });
    until(&mut stage.f, v, 200, &|_, _| false);
    let letters = sent.load(Ordering::SeqCst);
    assert!(letters < 100, "{letters}");
    stage.f.key(ESCAPE, true);
    let begin = Instant::now();
    let mut longest = Duration::ZERO;
    while !stage.f.niri().casting.casts.is_empty() && begin.elapsed() < Duration::from_secs(3) {
        let last = Instant::now();
        stage.f.state.server.dispatch();
        longest = longest.max(last.elapsed());
        thread::sleep(Duration::from_millis(1));
    }
    let took = begin.elapsed();
    println!("ended after {took:?}, the longest step took {longest:?}");
    assert!((1000..1300).contains(&took.as_millis()));
    assert_eq!(out.files(), 1);
    assert!(longest < Duration::from_millis(100));
    for helper in [&stage.bus, &stage.pipewire] {
        helper.hang(false);
    }
    let is_off = |seen: &Seen, is_closed| !seen.is_streaming && is_closed;
    assert!(until(&mut stage.f, v, 2000, &is_off));

    // Who asks anew gets something. The person has to allow it in between.
    assert!(until(
        &mut stage.f,
        &mut [Viewer::new(Some(id))],
        1000,
        &is_red
    ));
}
