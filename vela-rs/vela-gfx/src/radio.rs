//! What the phone's radios can hear: Bluetooth (low energy and classic), NFC tags, the mobile network, and devices on your own Wi-Fi.
//! It listens and asks the standard discovery questions every phone asks. It never connects to anything it finds.
use crate::{sys::*, ui::{with_you, St}};
use std::collections::HashMap;
use std::fs::File;
use std::io::{Read, Write};
use std::os::fd::{AsRawFd, FromRawFd};
use std::sync::{atomic::{AtomicBool, Ordering::SeqCst}, mpsc::Sender};
use std::time::{Duration, Instant};

#[derive(Clone, Debug, PartialEq, Default)]
pub struct Dev { pub facts: crate::facts::Facts, pub kind: &'static str, pub id: String, pub name: String, pub what: String, pub icon: &'static str, pub dbm: i32 }
extern "C" { fn socket(d: i32, t: i32, p: i32) -> i32; fn bind(fd: i32, a: *const u8, l: u32) -> i32; fn setsockopt(fd: i32, l: i32, o: i32, v: *const u8, n: u32) -> i32; fn ioctl(fd: i32, r: i32, ...) -> i32; fn sendto(fd: i32, b: *const u8, n: usize, f: i32, a: *const u8, l: u32) -> isize; fn recvfrom(fd: i32, b: *mut u8, n: usize, f: i32, a: *mut u8, l: *mut u32) -> isize; fn getsockname(fd: i32, a: *mut u8, l: *mut u32) -> i32; }
fn open(d: i32, t: i32, p: i32, addr: &[u8], wait_ms: i64) -> Option<File> {
    let fd = unsafe { socket(d, t | 0x80000, p) }; if fd < 0 { return None; } let f = unsafe { File::from_raw_fd(fd) };
    let tv = [(wait_ms / 1000).to_le_bytes(), (wait_ms % 1000 * 1000).to_le_bytes()].concat(); unsafe { setsockopt(fd, 1, 20, tv.as_ptr(), 16); }
    if !addr.is_empty() && unsafe { bind(fd, addr.as_ptr(), addr.len() as u32) } < 0 { return None; } Some(f)
}
pub fn u16le(b: &[u8], i: usize) -> u16 { b.get(i..i + 2).map(|v| u16::from_le_bytes([v[0], v[1]])).unwrap_or(0) }
pub fn u32le(b: &[u8], i: usize) -> u32 { b.get(i..i + 4).map(|v| u32::from_le_bytes([v[0], v[1], v[2], v[3]])).unwrap_or(0) }
fn clean(b: &[u8]) -> String { String::from_utf8_lossy(b).chars().filter(|c| !c.is_control() && *c != '\u{fffd}').take(40).collect::<String>().trim().to_string() }

/// Set while the mesh link is being made: two things cannot search at once.
pub static HOLD: AtomicBool = AtomicBool::new(false); pub const MESH: &str = "Meshtastic radio";

// ---- Bluetooth, straight to the controller through a raw HCI socket
fn hci(s: &mut File, op: u16, p: &[u8]) { let mut m = vec![1, op as u8, (op >> 8) as u8, p.len() as u8]; m.extend(p); let _ = s.write_all(&m); }
/// The adapter's number: 0, until its driver had to be started again.
pub fn adapter() -> u16 { std::fs::read_dir("/sys/class/bluetooth").into_iter().flatten().flatten().filter_map(|e| e.file_name().to_string_lossy().strip_prefix("hci")?.parse().ok()).min().unwrap_or(0) }
static HUNG: AtomicBool = AtomicBool::new(false); static REVIVED: std::sync::atomic::AtomicU32 = std::sync::atomic::AtomicU32::new(0);
/// The mesh link found no adapter that is on.
pub fn hung() { HUNG.store(true, SeqCst); }
/// The Bluetooth half of the chip can stop answering for good (field test, 2026-12-23). Loading its driver again brings it back, sometimes under a new number.
fn revive() { let n = REVIVED.fetch_add(1, SeqCst); if n > 4 && n % 16 != 0 { return; } eprintln!("[radio] Bluetooth does not answer, starting it again"); for (f, s) in [("unbind", 2), ("bind", 4)] { let _ = std::fs::write(format!("/sys/bus/serial/drivers/hci_uart_qca/{}", f), "serial0-0"); std::thread::sleep(Duration::from_secs(s)); } }
/// Name and kind from the advertising data, most of which is a list of [length, type, bytes].
pub fn advert(d: &[u8]) -> (String, String, &'static str) {
    let (mut name, mut what, mut icon) = (String::new(), String::new(), "bluetooth"); let mut i = 0;
    let mut set = |w: &str, ic: &'static str| { if what.is_empty() || ic == TOOL || w == MESH { what = w.into(); icon = ic; } };
    while let Some(&n) = d.get(i) { let n = n as usize; if n == 0 { break; } let Some(b) = d.get(i + 1..i + 1 + n) else { break }; i += 1 + n; let v = &b[1..];
        match b[0] { 8 | 9 => { let s = clean(v); if s.starts_with("Flipper ") { set("Flipper Zero", TOOL); } else if ["HC-05", "HC-06", "HC-03", "HC-08", "linvor", "BT04-A", "RNBT-"].iter().any(|n| s.starts_with(n)) { set("Bluetooth serial module", "memory"); } if s.len() > name.len() { name = s; } }
            0xff => match (u16le(v, 0), v.get(2).copied().unwrap_or(0)) {
                (0x4c, 0x12) => match (v.get(3) == Some(&0x19), v.get(4).copied().unwrap_or(0) >> 4 & 3) { (true, 1) => set("AirTag away from its owner", "sell"), (true, 2) => set("Find My tag away from its owner", "sell"), (true, 3) => set("AirPods away from their owner", "headphones"), _ => set("Apple device, findable", "phone_iphone") }, (0x4c, 7) => set("AirPods or Beats", "headphones"), (0x4c, 9) => set("Apple TV or AirPlay", "tv"), (0x4c, 2) => set("iBeacon", "sensors"), (0x4c, 6) => set("HomeKit accessory", "power"), (0x4c, _) => set("Apple device", "phone_iphone"),
                (6, 3) => set("Windows pairing offer", "computer"), (6, _) => set("Windows PC", "computer"), (0xd53, _) => set("Smart glasses with a camera", "visibility"), (0x1ab | 0x58e, _) => set("Meta device, may be camera glasses", "visibility"), (0x75, _) => set("Samsung device", "phone_android"), (0xe0, _) => set("Google device", "phone_android"), (0x9e, _) => set("Bose audio", "headphones"), (0x12d, _) => set("Sony device", "headphones"), (0x87, _) => set("Garmin device", "watch"), (0x2e5, _) => set("Smart home device", "power"), (0x171, _) => set("Amazon device", "speaker"), _ => {} },
            6 | 7 if v.chunks_exact(16).any(|u| u == [0xfd, 0xea, 0x73, 0xe2, 0xca, 0x5d, 0xa8, 0x9f, 0x1f, 0x46, 0xa8, 0x15, 0x18, 0xb2, 0xa1, 0x6b]) => set(MESH, "hub"),
            2 | 3 | 0x16 => for k in 0..(if b[0] == 0x16 { 1 } else { v.len() / 2 }) { match u16le(v, k * 2) { 0x3080..=0x3083 => set("Flipper Zero", TOOL), 0xfeed | 0xfd84 => set("Tile tracker", "sell"), 0xfd5a => set("SmartTag tracker", "sell"), 0xfcb2 => set("Tracker away from its owner", "sell"), 0xfeaa => set("Beacon", "sensors"), 0xfe2c => set("Fast Pair accessory", "headphones"), 0x180d => set("Heart rate sensor", "watch"), 0x1812 => set("Keyboard or mouse", "keyboard"), 0xfef3 | 0xfe9f => set("Android device", "phone_android"), 0xfe07 => set("Sonos speaker", "speaker"), 0xfffa => set("Drone", "toys"), 0x181a => set("Climate sensor", "sensors"), 0xfeb8 | 0xfe61 | 0xfff6 => set("Smart home device", "power"), 0xfeb9 => set("LG TV", "tv"), _ => {} } },
            0x19 => match u16le(v, 0) >> 6 { 1 => set("Phone", "smartphone"), 2 => set("Computer", "computer"), 3 => set("Watch", "watch"), 5 => set("Display", "tv"), 13 => set("Heart rate sensor", "watch"), 15 => set("Keyboard or mouse", "keyboard"), 37 => set("Headphones", "headphones"), _ => {} }, _ => {} } }
    (name, what, icon)
}
/// The icon of something made for breaking into other things. It also marks the device wherever it is listed.
pub const TOOL: &str = "bug_report";
/// Something worth a look. `loud` ones also show on the home screen. Every one of these is a sign, not proof, and the text says so.
#[derive(Clone, Debug, PartialEq)] pub struct Threat { pub icon: &'static str, pub title: String, pub short: String, pub text: String, pub loud: bool }
pub const POPUPS: [&str; 4] = ["AirPods or Beats", "Fast Pair accessory", "Windows pairing offer", "Apple device"];
pub fn threats(st: &St) -> Vec<Threat> {
    let mut v = vec![]; let mut add = |loud, icon, title: String, short: String, text: String| v.push(Threat { icon, title, short, text, loud });
    for d in st.devs.iter().filter(|d| d.icon == TOOL) { add(true, TOOL, format!("{} nearby", d.what), format!("{} signal", strength(d.dbm).split(' ').next().unwrap_or("")), format!("{}Tools like this can copy door cards, imitate remotes or networks, and send fake pairing pop-ups. Most are harmless hobby tools. Keep cards covered and turn down pairing requests you did not start.", if d.name.is_empty() { String::new() } else { format!("It calls itself {}. ", d.name) })); }
    if st.spam > 0 { add(true, TOOL, "Bluetooth pop-up spam".into(), format!("{} fake pairing offers in a minute", st.spam), "Far more pairing offers than real devices would make. Someone may be running a spam tool. It cannot harm this phone; turn down any pairing pop-ups on your other devices. A very crowded place can also look like this.".into()); }
    for n in st.nets.iter().filter(|n| !n.odd.is_empty()) { add(true, TOOL, n.odd.into(), n.ssid.clone(), format!("Seen as \"{}\". Do not join it, and do not enter passwords on networks you do not know while it is near.", n.ssid)); }
    if st.cuts >= 4 { add(true, "wifi", "Your Wi-Fi keeps being cut off".into(), format!("{} times in ten minutes", st.cuts), format!("{} times in ten minutes the access point sent this phone away. The router may be restarting, or someone may be sending false disconnect messages.", st.cuts)); }
    for (d, m) in with_you(st) { add(true, "sell", d.what.clone(), format!("Near you for {} minutes", m), format!("Near you for {}. If it is not yours and it stays with you when you move, look through your bags and car.", if m < 120 { format!("{} minutes", m) } else { format!("{} hours", m / 60) })); }
    for n in st.nets.iter().filter(|n| n.ssid == st.home.0 && !st.is_home(n)) { add(true, "warning", "Something is using your home's name".into(), format!("An open network called \"{}\"", n.ssid), format!("An open network calls itself \"{}\". Yours has a password. Do not join it, and do not type your password there.", n.ssid)); }
    for n in st.nets.iter().filter(|n| n.twin) { add(n.ssid == st.sys.ssid, "warning", format!("Two kinds of \"{}\"", n.ssid), "One has a password and one does not".into(), "One has a password and one does not. The open one may be someone pretending. Join only the one with the password.".into()); }
    for w in ["Bluetooth serial module", "Smart glasses with a camera"] { if let Some(d) = st.devs.iter().find(|d| d.what == w) { add(false, d.icon, w.into(), String::new(), if d.icon == "memory" { "A common hobby part, also found in card skimmers. If you are at a fuel pump or cash machine, pay inside or by tapping instead.".into() } else { "Someone nearby may be wearing glasses that can take pictures.".into() }); } } v
}
/// Tells `tx` each time an access point sends this phone away, or a forged message tries to.
pub fn cuts(tx: impl Fn() + Send + 'static) { std::thread::spawn(move || loop { if let Ok(mut p) = std::process::Command::new("/usr/sbin/iw").arg("event").stdout(std::process::Stdio::piped()).stderr(std::process::Stdio::null()).spawn() { if let Some(o) = p.stdout.take() { for l in std::io::BufRead::lines(std::io::BufReader::new(o)).map_while(Result::ok) { if l.contains("disconnected (by AP)") || l.contains("unprotected deauth") { tx(); } } } let _ = p.wait(); } std::thread::sleep(Duration::from_secs(20)); }); }
fn class(c: u32) -> (&'static str, &'static str) { match c >> 8 & 31 { 1 => ("Computer", "computer"), 2 => ("Phone", "smartphone"), 3 => ("Network point", "router"), 4 => match c >> 2 & 63 { 15 | 9 | 11 | 12 => ("TV or display", "tv"), 5 | 7 => ("Speaker", "speaker"), _ => ("Headphones or speaker", "headphones") }, 5 => ("Keyboard or mouse", "keyboard"), 6 => ("Printer or camera", "print"), 7 => ("Watch", "watch"), _ => ("Bluetooth device", "bluetooth") } }
/// One event from the controller, as the devices it reports.
pub fn heard(m: &[u8]) -> Vec<Dev> {
    let mut out = vec![]; let addr = |b: &[u8]| b.iter().rev().map(|x| format!("{:02x}", x)).collect::<Vec<_>>().join(":");
    let mut add = |a: &[u8], made_up: bool, dbm: i8, ad: &[u8], cls: Option<u32>| { let (name, mut what, mut icon) = advert(ad); if let (Some(c), true) = (cls, what.is_empty()) { let k = class(c); what = k.0.into(); icon = k.1; } let id = addr(a) + if made_up { "r" } else { "" }; if id.starts_with("0c:fa:22") { what = "Flipper Zero".into(); icon = TOOL; } let mut facts = crate::facts::told(ad); crate::facts::addressed(&mut facts, &id); out.push(Dev { facts, kind: "bt", id, name, what, icon, dbm: if dbm == 127 { -100 } else { dbm as i32 } }); };
    match (m.get(1), m.get(3)) {
        (Some(0x3e), Some(0x0d)) => { let mut i = 5; for _ in 0..m.get(4).copied().unwrap_or(0).min(16) { let Some(n) = m.get(i + 23) else { break }; let e = i + 24 + *n as usize; let (Some(a), Some(ad), Some(r)) = (m.get(i + 3..i + 9), m.get(i + 24..e), m.get(i + 13)) else { break }; add(a, m[i + 2] & 1 == 1, *r as i8, ad, None); i = e; } }
        (Some(0x2f), Some(1)) => if let (Some(a), Some(r)) = (m.get(4..10), m.get(17)) { add(a, false, *r as i8, m.get(18..).unwrap_or(&[]), Some(u32le(&[&m[12..15], &[0]].concat(), 0))); },
        (Some(0x22), Some(1)) => if let (Some(a), Some(r)) = (m.get(4..10), m.get(17)) { add(a, false, *r as i8, &[], Some(u32le(&[&m[12..15], &[0]].concat(), 0))); }, _ => {}
    }
    out
}
/// The one device whose page is open: every word from it is passed on, so its page can show the signal as you walk. Empty: listen as usual.
static SEEK: std::sync::Mutex<String> = std::sync::Mutex::new(String::new());
pub fn seek(id: &str) { let mut s = SEEK.lock().unwrap(); if *s != id { *s = id.into(); } }
fn bluetooth(tx: &Sender<Dev>, awake: &AtomicBool) -> Option<()> {
    let dev = adapter(); let [d0, d1] = dev.to_le_bytes(); let Some(mut s) = open(31, 3, 1, &[31, 0, d0, d1, 0, 0], 400) else { revive(); return None }; let up = |s: &File| unsafe { ioctl(s.as_raw_fd(), 0x4004_48c9, dev as i32) } == 0 || std::io::Error::last_os_error().raw_os_error() == Some(114); // on, or on already
    // the kernel's own Bluetooth manager. A command is answered by event 1 or 2 that repeats its number
    let mut c = open(31, 3, 1, &[31, 0, 0xff, 0xff, 3, 0], 3000)?; let mut ask = |op: u8, v: &[u8]| { let mut m = vec![op, 0, d0, d1, v.len() as u8, 0]; m.extend(v); let _ = c.write_all(&m); let (t, mut b) = (Instant::now(), [0u8; 600]); while t.elapsed().as_secs() < 8 { match c.read(&mut b) { Ok(n) if n > 8 && (b[0] == 1 || b[0] == 2) && b[6] == op => return b[8] == 0, _ => {} } } false };
    if !up(&s) {
        // nothing on this phone tells Linux the Bluetooth address, and without one it will not start: give it one made from the Wi-Fi address
        let mut a: Vec<u8> = std::fs::read_to_string("/sys/class/net/wlan0/address").ok()?.trim().split(':').rev().filter_map(|x| u8::from_str_radix(x, 16).ok()).collect(); if a.len() != 6 { return None; } a[5] |= 2; a[0] ^= 1;
        ask(0x39, &a);
        let t = Instant::now(); while !up(&s) { if t.elapsed().as_secs() > 12 { revive(); return None; } std::thread::sleep(Duration::from_millis(500)); }
    }
    // switched on any other way, the kernel leaves its pairing service out and no protected link can ever be made: off and on again, through the manager
    ask(5, &[0]); if !ask(5, &[1]) { eprintln!("[radio] Bluetooth would not switch on again"); let t = Instant::now(); while !up(&s) { if t.elapsed().as_secs() > 12 { revive(); return None; } std::thread::sleep(Duration::from_millis(500)); } }
    let mut f = [0u8; 16]; f[0] = 1 << 4; f[4..12].fill(0xff); unsafe { setsockopt(s.as_raw_fd(), 0, 2, f.as_ptr(), 16) }; // events only, all of them
    let mut me = [0u8; 6]; File::open("/dev/urandom").ok()?.read_exact(&mut me).ok()?; me[5] |= 0xc0; // ask under a made-up address, not the phone's own
    let mut round = 0; let mut silent = 0; HUNG.store(false, SeqCst);
    loop {
        while !awake.load(SeqCst) || HOLD.load(SeqCst) { if HUNG.load(SeqCst) && !HOLD.load(SeqCst) { break; } std::thread::sleep(Duration::from_millis(500)); }
        if HUNG.swap(false, SeqCst) || silent > 1 { revive(); return None; }
        let who = SEEK.lock().unwrap().clone(); let same = || *SEEK.lock().unwrap() == who; let mut once = std::collections::HashSet::new();
        hci(&mut s, 0x0c6d, &[1, 0]); hci(&mut s, 0x2001, &[0xff, 0xff, 0xff, 0, 0, 0, 0, 0]); hci(&mut s, 0x2005, &me); hci(&mut s, 0x2041, &[1, 0, 1, 1, 0xa0, 0, 0x30, 0]); hci(&mut s, 0x2042, &[1, who.is_empty() as u8, 0, 0, 0, 0]); if round % 4 == 0 { hci(&mut s, 0x0401, &[0x33, 0x8b, 0x9e, 5, 0]); } round += 1; // low energy (this chip only takes the extended commands): each device once a round, listening 30% of the time, the antenna is shared with Wi-Fi. Classic: a 6 s sweep each minute
        let t = Instant::now(); let mut b = [0u8; 300]; let mut told = false;
        while t.elapsed().as_secs() < 9 && awake.load(SeqCst) && !HOLD.load(SeqCst) && same() { if let Ok(n) = s.read(&mut b) { told |= n > 0; for d in heard(&b[..n]) { if who.is_empty() || d.id == who || once.insert((d.id.clone(), d.facts.len())) { tx.send(d).ok()?; } } } }
        if told { silent = 0; REVIVED.store(0, SeqCst); } else if t.elapsed().as_secs() >= 9 { silent += 1; } // it answers every order it gets, so nothing at all for two rounds means it is hung
        hci(&mut s, 0x2042, &[0; 6]); if who.is_empty() { for _ in 0..20 { if !same() { break; } std::thread::sleep(Duration::from_millis(250)); } }
    }
}

// ---- NFC through the kernel's netlink family
fn attrs(b: &[u8]) -> HashMap<u16, &[u8]> { let mut m = HashMap::new(); let mut i = 0; while i + 4 <= b.len() { let n = u16le(b, i) as usize; if n < 4 || i + n > b.len() { break; } m.insert(u16le(b, i + 2) & 0x3fff, &b[i + 4..i + n]); i += (n + 3) & !3; } m }
fn genl(s: &mut File, fam: u16, flags: u16, cmd: u8, at: &[(u16, &[u8])]) -> Vec<Vec<u8>> {
    let mut p = vec![cmd, 1, 0, 0]; for (t, v) in at { p.extend(((v.len() + 4) as u16).to_le_bytes()); p.extend(t.to_le_bytes()); p.extend(*v); p.resize((p.len() + 3) & !3, 0); }
    let mut m = ((p.len() + 16) as u32).to_le_bytes().to_vec(); m.extend(fam.to_le_bytes()); m.extend((1 | flags).to_le_bytes()); m.extend([0; 8]); m.extend(p); let _ = s.write_all(&m); let mut b = vec![0u8; 8192]; let n = s.read(&mut b).unwrap_or(0); messages(&b[..n])
}
fn messages(b: &[u8]) -> Vec<Vec<u8>> { let mut v = vec![]; let mut i = 0; while i + 16 <= b.len() { let n = u32le(b, i) as usize; if n < 16 || i + n > b.len() { break; } v.push(b[i..i + n].to_vec()); i += (n + 3) & !3; } v }
fn nfc(tx: &Sender<Dev>, awake: &AtomicBool) -> Option<()> {
    let mut s = open(16, 3, 16, &[16, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0], 1500)?; let info = genl(&mut s, 16, 0, 3, &[(2, b"nfc\0")]).into_iter().find(|m| u16le(m, 4) == 16)?; let a = attrs(info.get(20..)?); let fam = u16le(a.get(&1)?, 0);
    let grp = a.get(&7).map(|g| attrs(g).values().filter_map(|x| attrs(x).get(&2).map(|v| u32le(v, 0))).next().unwrap_or(0))?; unsafe { setsockopt(s.as_raw_fd(), 270, 1, grp.to_le_bytes().as_ptr(), 4) };
    let dev = 0u32.to_le_bytes(); let mut on = false;
    loop {
        if !awake.load(SeqCst) { if on { genl(&mut s, fam, 4, 7, &[(1, &dev)]); genl(&mut s, fam, 4, 3, &[(1, &dev)]); on = false; } std::thread::sleep(Duration::from_millis(500)); continue; }
        if !on { genl(&mut s, fam, 4, 2, &[(1, &dev)]); genl(&mut s, fam, 4, 6, &[(1, &dev), (13, &0xdeu32.to_le_bytes())]); on = true; }
        let mut b = [0u8; 4096]; let n = s.read(&mut b).unwrap_or(0);
        if messages(&b[..n]).iter().any(|m| u16le(m, 4) == fam && m.get(16) == Some(&9)) {
            for m in genl(&mut s, fam, 0x300, 8, &[(1, &dev)]) { let a = attrs(m.get(20..).unwrap_or(&[])); let Some(id) = a.get(&7).or(a.get(&27)) else { continue }; let sak = a.get(&6).and_then(|v| v.first()).copied().unwrap_or(0);
                let what = if a.contains_key(&27) { "NFC tag, long range" } else if sak & 0x20 != 0 { "Bank card, pass or phone" } else if sak & 8 != 0 { "Transit or door card" } else { "NFC tag" }; tx.send(Dev { kind: "nfc", id: id.iter().map(|x| format!("{:02x}", x)).collect(), name: String::new(), what: what.into(), icon: "nfc", dbm: -30, facts: vec![("Tag number", id.iter().map(|x| format!("{:02X}", x)).collect::<Vec<_>>().join(" ")), ("Kind", if sak & 0x20 != 0 { "Smart card (ISO 14443-4)" } else if sak & 8 != 0 { "MIFARE Classic family" } else if a.contains_key(&27) { "ISO 15693" } else { "NTAG or Ultralight family" }.into())] }).ok()?; }
            std::thread::sleep(Duration::from_millis(1500)); on = false; genl(&mut s, fam, 4, 3, &[(1, &dev)]);
        }
    }
}

// ---- the mobile network, asked through the modem's QMI services
struct Qmi { s: File, to: [u8; 12], tx: u16 }
impl Qmi {
    fn open(service: u32) -> Option<Qmi> {
        let s = open(42, 2, 0, &[], 2500)?; let mut me = [0u8; 12]; let mut l = 12u32; unsafe { getsockname(s.as_raw_fd(), me.as_mut_ptr(), &mut l) };
        let mut ctl = me; ctl[8..12].copy_from_slice(&0xffff_fffeu32.to_le_bytes()); let mut q = [0u8; 20]; q[0] = 10; q[4..8].copy_from_slice(&service.to_le_bytes()); if unsafe { sendto(s.as_raw_fd(), q.as_ptr(), 20, 0, ctl.as_ptr(), 12) } < 0 { return None; }
        let mut to = [0u8; 12]; to[0] = 42; let mut found = false; for _ in 0..12 { let mut b = [0u8; 64]; if unsafe { recvfrom(s.as_raw_fd(), b.as_mut_ptr(), 64, 0, std::ptr::null_mut(), std::ptr::null_mut()) } < 20 { break; } if u32le(&b, 0) == 4 { if u32le(&b, 4) != service { break; } to[4..12].copy_from_slice(&b[12..20]); found = true; break; } } if !found { return None; } Some(Qmi { s, to, tx: 0 })
    }
    fn ask(&mut self, msg: u16, tlv: &[u8], secs: u64) -> Option<HashMap<u8, Vec<u8>>> {
        self.tx += 1; let mut m = vec![0]; m.extend(self.tx.to_le_bytes()); m.extend(msg.to_le_bytes()); m.extend((tlv.len() as u16).to_le_bytes()); m.extend(tlv); if unsafe { sendto(self.s.as_raw_fd(), m.as_ptr(), m.len(), 0, self.to.as_ptr(), 12) } < 0 { return None; }
        let t = Instant::now(); let mut b = vec![0u8; 8192];
        while t.elapsed().as_secs() < secs { let n = unsafe { recvfrom(self.s.as_raw_fd(), b.as_mut_ptr(), 8192, 0, std::ptr::null_mut(), std::ptr::null_mut()) }; if n < 7 { continue; } let r = &b[..n as usize]; if r[0] != 2 || u16le(r, 1) != self.tx { continue; }
            let mut o = HashMap::new(); let mut i = 7; while i + 3 <= r.len() { let l = u16le(r, i + 1) as usize; if let Some(v) = r.get(i + 3..i + 3 + l) { o.insert(r[i], v.to_vec()); } i += 3 + l; } return Some(o); }
        None
    }
}
pub fn cells(o: &HashMap<u8, Vec<u8>>) -> Vec<Dev> {
    let mut v = vec![]; let i16le = |b: &[u8], i: usize| u16le(b, i) as i16 as i32;
    if let Some(b) = o.get(&0x13) { let n = b.get(18).copied().unwrap_or(0) as usize; let (tac, cid, ch, serving) = (u16le(b, 4), u32le(b, 6), u16le(b, 10), u16le(b, 12)); for k in 0..n.min(8) { let at = 19 + k * 10; if at + 10 > b.len() { break; } let pci = u16le(b, at); let own = pci == serving; let mut facts = crate::facts::cell(ch as usize, pci as usize, i16le(b, at + 2) / 10); if own { let p = crate::facts::plmn(&b[1..]); facts.insert(0, ("Network", crate::facts::operator(&p))); facts.extend([("Tower", (cid >> 8).to_string()), ("Sector", (cid & 255).to_string()), ("Area", tac.to_string()), ("Network code", p), ("In use", "This phone listens to it".into())]); } v.push(Dev { facts, kind: "cell", id: format!("lte{}-{}", ch, pci), name: if own { format!("Cell {}", cid >> 8) } else { String::new() }, what: if own { format!("LTE tower, area {}, channel {}", tac, ch) } else { format!("LTE tower, channel {}", ch) }, icon: "cell_tower", dbm: i16le(b, at + 4) / 10 }); } }
    v
}
fn cellular(tx: &Sender<Dev>, awake: &AtomicBool) -> Option<()> {
    if let Some(mut dms) = Qmi::open(2) { if dms.ask(0x2d, &[], 3).and_then(|r| r.get(&1).and_then(|m| m.first().copied())) != Some(0) { dms.ask(0x2e, &[1, 1, 0, 0], 10); } } // the modem starts switched off: bring it online
    let mut nas = Qmi::open(3)?;
    loop { while !awake.load(SeqCst) { std::thread::sleep(Duration::from_millis(500)); } if let Some(r) = nas.ask(0x43, &[], 4) { for d in cells(&r) { tx.send(d).ok()?; } } std::thread::sleep(Duration::from_secs(15)); }
}

// ---- devices on the network you have joined, by the names they announce (mDNS)
pub fn dns_name(b: &[u8], mut i: usize) -> (Vec<String>, usize) { let (mut v, mut end, mut hops) = (vec![], 0, 0); while let Some(&n) = b.get(i) { if n & 0xc0 == 0xc0 { if end == 0 { end = i + 2; } i = ((n as usize & 63) << 8) | b.get(i + 1).copied().unwrap_or(0) as usize; hops += 1; if hops > 8 { break; } } else { i += 1; if n == 0 { break; } if let Some(s) = b.get(i..i + n as usize) { v.push(String::from_utf8_lossy(s).to_string()); } i += n as usize; } } (v, if end == 0 { i } else { end }) }
const SERVICES: [(&str, &str, &str); 14] = [("_googlecast", "Cast device", "cast"), ("_airplay", "AirPlay device", "tv"), ("_raop", "AirPlay speaker", "speaker"), ("_ipp", "Printer", "print"), ("_printer", "Printer", "print"), ("_hap", "Smart home device", "power"), ("_spotify-connect", "Speaker", "speaker"), ("_sonos", "Sonos speaker", "speaker"), ("_companion-link", "Apple device", "computer"), ("_smb", "Computer", "computer"), ("_ssh", "Computer", "computer"), ("_workstation", "Computer", "computer"), ("_amzn-wplay", "Amazon device", "tv"), ("_matter", "Smart home device", "power")];
pub fn lan_device(b: &[u8], ip: &str) -> Option<Dev> {
    let (mut name, mut kind) = (String::new(), None); let (mut facts, mut offers): (crate::facts::Facts, Vec<&str>) = (vec![("Address", ip.into())], vec![]); let count = |i: usize| u16::from_be_bytes([b.get(i).copied().unwrap_or(0), b.get(i + 1).copied().unwrap_or(0)]) as usize; let mut i = 12; for _ in 0..count(4) { i = dns_name(b, i).1 + 4; }
    for _ in 0..(count(6) + count(8) + count(10)).min(60) { let (_, e) = dns_name(b, i); let Some(h) = b.get(e..e + 10) else { break }; let (t, n) = (h[1], u16::from_be_bytes([h[8], h[9]]) as usize); let Some(d) = b.get(e + 10..e + 10 + n) else { break };
        if t == 12 { let (l, _) = dns_name(b, e + 10); if let (Some(first), Some(s)) = (l.first(), l.iter().find_map(|x| SERVICES.iter().position(|s| *x == format!("{}._tcp", s.0) || x == s.0))) { if !offers.contains(&SERVICES[s].1) { offers.push(SERVICES[s].1); } if kind.map_or(true, |k| s < k) { kind = Some(s); if !first.starts_with('_') { name = clean(first.rsplit('@').next().unwrap_or(first).as_bytes()); } } } }
        if t == 16 { let mut j = 0; while let Some(&n) = d.get(j) { let n = n as usize; if let Some(v) = d.get(j + 1..j + 1 + n).and_then(|s| s.strip_prefix(b"fn=")) { name = clean(v); } for (k, label) in [("md=", "Model"), ("model=", "Model"), ("am=", "Model"), ("ty=", "Model"), ("manufacturer=", "Made by"), ("osxvers=", "macOS version"), ("srcvers=", "Software"), ("rs=", "Doing now"), ("note=", "Place")] { if let Some(v) = d.get(j + 1..j + 1 + n).and_then(|s| s.strip_prefix(k.as_bytes())) { let v = clean(v); if !v.is_empty() && !facts.iter().any(|f| f.0 == label) { facts.push((label, v)); } } } j += 1 + n; } }
        i = e + 10 + n; }
    let k = SERVICES[kind?]; facts.push(("Offers", offers.join(", "))); Some(Dev { facts, kind: "lan", id: ip.into(), name, what: k.1.into(), icon: k.2, dbm: -55 })
}
fn lan(tx: &Sender<Dev>, awake: &AtomicBool) -> Option<()> {
    loop {
        while !awake.load(SeqCst) { std::thread::sleep(Duration::from_millis(500)); }
        if let Ok(s) = std::net::UdpSocket::bind("0.0.0.0:0") { let _ = s.set_read_timeout(Some(Duration::from_millis(400)));
            for (name, _, _) in SERVICES { let mut q = vec![0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0]; for l in [name, "_tcp", "local"] { q.push(l.len() as u8); q.extend(l.as_bytes()); } q.extend([0, 0, 12, 0x80, 1]); let _ = s.send_to(&q, "224.0.0.251:5353"); }
            let t = Instant::now(); let mut b = [0u8; 4096]; while t.elapsed().as_secs() < 4 { if let Ok((n, a)) = s.recv_from(&mut b) { if let Some(mut d) = lan_device(&b[..n], &a.ip().to_string()) { let arp = std::fs::read_to_string("/proc/net/arp").unwrap_or_default(); if let Some(mac) = arp.lines().map(|l| l.split_whitespace().collect::<Vec<_>>()).find(|w| w.first() == Some(&d.id.as_str())).and_then(|w| w.get(3).map(|m| m.to_string())) { let v = crate::facts::vendor(&mac); if !v.is_empty() { d.facts.push(("Radio by", v.into())); } d.facts.push(("Hardware address", if mac.as_bytes().get(1).map_or(false, |c| b"26aeAE".contains(c)) { "Private, made up for this network".into() } else { mac.to_uppercase() })); if d.what == "Smart home device" { d.what.clear(); } crate::kinds::settle(&mut d, &mac); if d.what.is_empty() { d.what = "Smart home device".into(); } } // the maker says more than "smart home"
                tx.send(d).ok()?; } } } }
        for _ in 0..80 { std::thread::sleep(Duration::from_millis(500)); if !awake.load(SeqCst) { break; } }
    }
}
/// Start listening while `listen` is set. NFC powers a field, so it runs only while the screen is on.
pub fn start(tx: Sender<Dev>, awake: &'static AtomicBool, listen: &'static AtomicBool) {
    for (f, awake) in [(bluetooth as fn(&Sender<Dev>, &AtomicBool) -> Option<()>, listen), (nfc, awake), (cellular, listen), (lan, listen)] { let tx = tx.clone(); std::thread::spawn(move || loop { f(&tx, awake); if tx.send(Dev { kind: "", id: String::new(), name: String::new(), what: String::new(), icon: "", dbm: 0, facts: vec![] }).is_err() { return; } std::thread::sleep(Duration::from_secs(20)); }); }
}
/// `vela-gfx radios`: print what is heard for half a minute.
pub fn probe() {
    static ON: AtomicBool = AtomicBool::new(true); let (tx, rx) = std::sync::mpsc::channel(); start(tx, &ON, &ON); let t = Instant::now(); let mut m: HashMap<String, Dev> = HashMap::new();
    while t.elapsed().as_secs() < 25 { if let Ok(d) = rx.recv_timeout(Duration::from_millis(500)) { if d.kind.is_empty() { println!("a radio stopped at {:?}", t.elapsed()); continue; } let e = m.entry(format!("{}{}", d.kind, d.id)).or_insert_with(|| d.clone()); if !d.name.is_empty() { e.name = d.name.clone(); } if !d.what.is_empty() { e.what = d.what.clone(); } e.dbm = d.dbm; } }
    let mut v: Vec<_> = m.into_values().collect(); v.sort_by_key(|d| (d.kind, -d.dbm)); for d in v { println!("{:5} {:4} {:30} {}", d.kind, d.dbm, d.name, d.what); }
    println!("operating mode {:?}", Qmi::open(2).and_then(|mut q| q.ask(0x2d, &[], 3))); if let Some(mut n) = Qmi::open(3) { println!("serving {:?}\nsignal {:?}", n.ask(0x24, &[], 4), n.ask(0x4f, &[], 4)); } else { println!("no network service from the modem"); }
}

#[test]
fn spots_tools_and_not_neighbours() {
    let flip = advert(&[3, 3, 0x82, 0x30, 8, 9, b'F', b'l', b'i', b'p', b'p', b'e', b'r']); assert_eq!((flip.1.as_str(), flip.2), ("Flipper Zero", TOOL)); assert_ne!(advert(&[5, 9, b'F', b'l', b'i', b'p']).2, TOOL);
    let nets = |t: &str| crate::sys::parse_scan(t).into_iter().map(|n| (n.ssid, n.odd)).filter(|n| !n.1.is_empty()).count(); let b = |a: &str, s: &str| format!("BSS {}(on wlan0)\n\tsignal: -50.00 dBm\n\tSSID: {}\n", a, s);
    assert_eq!(nets(&(b("00:13:37:aa:bb:cc", "Free Wifi") + &b("de:ad:be:ef:de:ad", "x"))), 2); assert_eq!(nets(&(b("aa:bb:cc:00:00:01", "Home") + &b("aa:bb:cc:00:00:02", "Guest"))), 0); assert_eq!(nets(&["Hotel", "Airport", "Cafe"].map(|s| b("aa:bb:cc:00:00:01", s)).concat()), 3);
    let mut st = St::default(); assert!(threats(&st).is_empty()); st.cuts = 4; st.spam = 30; st.nets = crate::sys::parse_scan(&b("00:13:37:aa:bb:cc", "Free Wifi")); assert_eq!(threats(&st).iter().filter(|t| t.loud).count(), 3);
}
#[test]
fn reads_what_the_radios_send() {
    let ad = [2, 1, 6, 5, 9, b'L', b'a', b'm', b'p', 3, 0xff, 0x4c, 0]; let (n, w, _) = advert(&ad); assert_eq!((n.as_str(), w.as_str()), ("Lamp", "Apple device"));
    assert_eq!(advert(&[6, 0xff, 0x4c, 0, 0x12, 0x19, 0x10]).1, "AirTag away from its owner"); assert_eq!(advert(&[5, 0xff, 0x4c, 0, 0x12, 2]).1, "Apple device, findable");
    let mut m = vec![4, 0x3e, 0, 0x0d, 1, 0x13, 0, 1, 1, 2, 3, 4, 5, 6, 1, 0, 0xff, 0x7f, 0xcc, 0, 0, 0, 0, 0, 0, 0, 0, 0, ad.len() as u8]; m.extend(ad); let v = heard(&m); assert_eq!((v.len(), v[0].dbm, v[0].id.as_str(), v[0].name.as_str()), (1, -52, "06:05:04:03:02:01r", "Lamp"));
    // everything here comes from strangers' devices: any bytes at all must be survivable
    let mut r = 1u32; for k in 0..6_000usize { let mut b: Vec<u8> = (0..k % 90).map(|_| { r ^= r << 13; r ^= r >> 17; r ^= r << 5; r as u8 }).collect(); if b.len() > 5 { b[1] = [0x3e, 0x2f, 0x22][k % 3]; b[3] = [0x0d, 1][(k % 3 > 0) as usize]; } heard(&b); advert(&b); lan_device(&b, "x"); attrs(&b); messages(&b); cells(&HashMap::from([(0x13u8, b)])); }
}
