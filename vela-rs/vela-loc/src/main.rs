// vela-loc: GNSS via QMI LOC over QRTR (Pixel 3a modem). Writes /run/vela-location.json
use std::fs::OpenOptions;
use std::io::Write;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

#[repr(C)] #[derive(Copy, Clone)] struct SockQrtr { family: u16, _pad: u16, node: u32, port: u32 }
#[repr(C)] struct Timeval { sec: i64, usec: i64 }
extern "C" {
    fn socket(domain: i32, ty: i32, proto: i32) -> i32;
    fn bind(fd: i32, addr: *const SockQrtr, len: u32) -> i32;
    fn getsockname(fd: i32, addr: *mut SockQrtr, len: *mut u32) -> i32;
    fn setsockopt(fd: i32, level: i32, opt: i32, val: *const Timeval, len: u32) -> i32;
    fn sendto(fd: i32, buf: *const u8, len: usize, flags: i32, addr: *const SockQrtr, alen: u32) -> isize;
    fn recvfrom(fd: i32, buf: *mut u8, len: usize, flags: i32, addr: *mut SockQrtr, alen: *mut u32) -> isize;
}

const AF_QIPCRTR: i32 = 42;
const QRTR_PORT_CTRL: u32 = 0xFFFFFFFE;

fn log(m: &str) {
    if let Ok(mut f) = OpenOptions::new().create(true).append(true).open("/run/vela-loc.log") { let _ = writeln!(f, "{}", m); }
}
fn now_ms() -> u64 { SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_millis() as u64).unwrap_or(0) }

fn lookup_loc(fd: i32, local_node: u32) -> Option<(u32, u32)> {
    let mut pkt = [0u8; 20];
    pkt[0..4].copy_from_slice(&10u32.to_le_bytes());      // QRTR_TYPE_NEW_LOOKUP
    pkt[4..8].copy_from_slice(&16u32.to_le_bytes());      // service LOC = 0x10
    let to = SockQrtr { family: AF_QIPCRTR as u16, _pad: 0, node: local_node, port: QRTR_PORT_CTRL };
    let r = unsafe { sendto(fd, pkt.as_ptr(), 20, 0, &to, 12) };
    if r < 0 { log("lookup send failed"); return None; }
    let mut buf = [0u8; 512];
    for _ in 0..8 {
        let mut from = SockQrtr { family: 0, _pad: 0, node: 0, port: 0 };
        let mut fl = 12u32;
        let n = unsafe { recvfrom(fd, buf.as_mut_ptr(), 512, 0, &mut from, &mut fl) };
        if n < 20 { continue; }
        let cmd = u32::from_le_bytes([buf[0], buf[1], buf[2], buf[3]]);
        let svc = u32::from_le_bytes([buf[4], buf[5], buf[6], buf[7]]);
        let node = u32::from_le_bytes([buf[12], buf[13], buf[14], buf[15]]);
        let port = u32::from_le_bytes([buf[16], buf[17], buf[18], buf[19]]);
        if cmd == 4 && svc == 16 { log(&format!("LOC service found node {} port {}", node, port)); return Some((node, port)); }
    }
    None
}

fn qmi(msg: u16, txn: u16, tlvs: &[u8]) -> Vec<u8> {
    let mut v = Vec::with_capacity(7 + tlvs.len());
    v.push(0x00); // request
    v.extend_from_slice(&txn.to_le_bytes());
    v.extend_from_slice(&msg.to_le_bytes());
    v.extend_from_slice(&(tlvs.len() as u16).to_le_bytes());
    v.extend_from_slice(tlvs);
    v
}
fn tlv(ty: u8, val: &[u8]) -> Vec<u8> { let mut v = vec![ty, (val.len() & 0xff) as u8, (val.len() >> 8) as u8]; v.extend_from_slice(val); v }
fn tlv_u32(ty: u8, x: u32) -> Vec<u8> { tlv(ty, &x.to_le_bytes()) }
fn tlv_u8(ty: u8, x: u8) -> Vec<u8> { tlv(ty, &[x]) }
fn tlv_u64(ty: u8, x: u64) -> Vec<u8> { tlv(ty, &x.to_le_bytes()) }

fn send_qmi(fd: i32, dst: SockQrtr, msg: u16, txn: u16, tlvs: &[u8]) -> bool {
    let p = qmi(msg, txn, tlvs);
    let r = unsafe { sendto(fd, p.as_ptr(), p.len(), 0, &dst, 12) };
    if r < 0 { log(&format!("send msg {:#x} failed", msg)); return false; }
    log(&format!("sent qmi {:#x} txn {} len {}", msg, txn, p.len()));
    true
}

fn parse_tlvs(buf: &[u8]) -> Vec<(u8, Vec<u8>)> {
    let mut out = Vec::new();
    let mut i = 0usize;
    while i + 3 <= buf.len() {
        let ty = buf[i]; let len = u16::from_le_bytes([buf[i + 1], buf[i + 2]]) as usize;
        if i + 3 + len > buf.len() { break; }
        out.push((ty, buf[i + 3..i + 3 + len].to_vec()));
        i += 3 + len;
    }
    out
}

fn write_location(lat: f64, lon: f64, alt: f64, acc: f64, speed: f64, heading: f64, sats: usize, fix_count: u32, ts_ms: u64) {
    let js = format!("{{\"lat\":{:.7},\"lon\":{:.7},\"alt\":{:.1},\"acc\":{:.1},\"speed\":{:.2},\"heading\":{:.1},\"sats\":{},\"fix_count\":{},\"ts_ms\":{},\"updated_ms\":{}}}",
        lat, lon, alt, acc, speed, heading, sats, fix_count, ts_ms, now_ms());
    let _ = std::fs::write("/run/vela-location.tmp", &js);
    let _ = std::fs::rename("/run/vela-location.tmp", "/run/vela-location.json");
    log(&format!("fix {}", js));
}

fn main() {
    let fd = unsafe { socket(AF_QIPCRTR, 2, 0) };
    if fd < 0 { log("socket failed"); std::process::exit(1); }
    let tv = Timeval { sec: 2, usec: 0 };
    unsafe { setsockopt(fd, 1, 20, &tv, std::mem::size_of::<Timeval>() as u32); } // SO_RCVTIMEO
    let me = SockQrtr { family: AF_QIPCRTR as u16, _pad: 0, node: 0, port: 0 };
    let br = unsafe { bind(fd, &me, 12) }; if br < 0 { log(&format!("bind failed errno {}", std::io::Error::last_os_error())); }
    let mut local = SockQrtr { family: 0, _pad: 0, node: 0, port: 0 };
    let mut l = 12u32;
    unsafe { getsockname(fd, &mut local, &mut l); }
    log(&format!("qrtr socket node {} port {}", local.node, local.port));
    if local.node == 0 { local.node = 1; }

    let _ = std::fs::write("/run/vela-location.json", "{\"status\":\"searching\"}");

    let (mut node, mut port, mut txn) = (0u32, 0u32, 1u16);
    let mut found = false;
    while !found {
        match lookup_loc(fd, local.node) { Some((n, p)) => { node = n; port = p; found = true; }, None => { std::thread::sleep(Duration::from_secs(2)); log("no LOC service yet"); } }
    }
    let dst = SockQrtr { family: AF_QIPCRTR as u16, _pad: 0, node, port };

    // 1) Set Operation Mode: STANDALONE (4), fallback DEFAULT (1)
    send_qmi(fd, dst, 0x004A, txn, &tlv_u32(0x01, 4)); txn += 1;
    // 2) Register events: position report (bit0) | satellites in view (bit1) | engine state (bit7) | fix session state (bit8)
    let mask: u64 = (1 << 0) | (1 << 1) | (1 << 7) | (1 << 8);
    send_qmi(fd, dst, 0x0021, txn, &tlv_u64(0x01, mask)); txn += 1;
    // 3) Inject UTC time (external input)
    let t = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_millis() as u64;
    let mut t_tlvs = tlv_u64(0x01, t);
    t_tlvs.extend(tlv_u32(0x02, 10_000));
    t_tlvs.extend(tlv_u32(0x10, 3));
    send_qmi(fd, dst, 0x0038, txn, &t_tlvs); txn += 1;
    // 4) Start: session id 1, periodic fixes, intermediate reports, min interval 2000 ms
    let mut st = tlv_u8(0x01, 1);
    st.extend(tlv_u32(0x10, 1));
    st.extend(tlv_u32(0x12, 1));
    st.extend(tlv_u32(0x13, 2000));
    send_qmi(fd, dst, 0x0022, txn, &st); txn += 1;

    let mut last_inject = now_ms();
    let mut buf = [0u8; 2048];
    let mut state_on_sent = false;
    loop {
        let mut from = SockQrtr { family: 0, _pad: 0, node: 0, port: 0 };
        let mut fl = 12u32;
        let n = unsafe { recvfrom(fd, buf.as_mut_ptr(), 2048, 0, &mut from, &mut fl) };
        if n < 0 {
            if now_ms() - last_inject > 60_000 { last_inject = now_ms(); let mut tt = tlv_u64(0x01, now_ms()); tt.extend(tlv_u32(0x02, 10_000)); tt.extend(tlv_u32(0x10, 3)); send_qmi(fd, dst, 0x0038, txn, &tt); txn += 1; }
            continue;
        }
        let n = n as usize;
        if n < 7 { continue; }
        let flags = buf[0];
        let msg = u16::from_le_bytes([buf[3], buf[4]]);
        let tlen = u16::from_le_bytes([buf[5], buf[6]]) as usize;
        let end = (7 + tlen).min(n);
        let tvs = parse_tlvs(&buf[7..end]);
        if flags & 0x04 != 0 && msg == 0x0024 {
            let mut lat = None; let mut lon = None; let mut alt = 0f64; let mut acc = 0f64; let mut speed = 0f64; let mut heading = 0f64; let mut sats = 0usize; let mut fc = 0u32; let mut ts = now_ms(); let mut st_v = 0u32;
            for (ty, v) in &tvs {
                match ty {
                    0x01 if v.len() >= 4 => st_v = u32::from_le_bytes([v[0], v[1], v[2], v[3]]),
                    0x10 if v.len() >= 8 => lat = Some(f64::from_le_bytes(v[..8].try_into().unwrap())),
                    0x11 if v.len() >= 8 => lon = Some(f64::from_le_bytes(v[..8].try_into().unwrap())),
                    0x12 if v.len() >= 4 => acc = f32::from_le_bytes(v[..4].try_into().unwrap()) as f64,
                    0x18 if v.len() >= 4 => speed = f32::from_le_bytes(v[..4].try_into().unwrap()) as f64,
                    0x1A if v.len() >= 4 => alt = f32::from_le_bytes(v[..4].try_into().unwrap()) as f64,
                    0x1B if v.len() >= 4 && alt == 0.0 => alt = f32::from_le_bytes(v[..4].try_into().unwrap()) as f64,
                    0x20 if v.len() >= 4 => heading = f32::from_le_bytes(v[..4].try_into().unwrap()) as f64,
                    0x25 if v.len() >= 8 => ts = u64::from_le_bytes(v[..8].try_into().unwrap()),
                    0x2B if v.len() >= 4 => fc = u32::from_le_bytes([v[0], v[1], v[2], v[3]]),
                    0x2C => sats = v.len() / 2,
                    _ => {}
                }
            }
            log(&format!("POSITION_REPORT status {} tlvs {} lat {:?} lon {:?}", st_v, tvs.len(), lat, lon));
            if st_v == 0 { if let (Some(la), Some(lo)) = (lat, lon) { write_location(la, lo, alt, acc, speed, heading, sats, fc, ts); } }
        } else if flags & 0x04 != 0 && msg == 0x0025 {
            // satellites in view: 28 bytes each
            if let Some((_, v)) = tvs.iter().find(|(ty, v)| *ty == 0x10 && !v.is_empty()) {
                let mut s = String::new();
                for c in v[1..].chunks_exact(28) {
                    let f = |i: usize| f32::from_le_bytes(c[i..i + 4].try_into().unwrap());
                    let sys = match u32::from_le_bytes(c[4..8].try_into().unwrap()) { 1 => 'G', 2 => 'E', 3 => 'S', 4 => 'C', 5 => 'R', 6 => 'J', _ => 'X' };
                    if f(16) > 0.0 { s.push_str(&format!("{} {} {:.0} {:.0} {:.0}\n", sys, u16::from_le_bytes([c[8], c[9]]), f(16), f(20), f(24))); }
                }
                let _ = std::fs::write("/run/vela-sky.new", s); let _ = std::fs::rename("/run/vela-sky.new", "/run/vela-sky.txt");
            }
        } else if flags & 0x04 != 0 && msg == 0x0028 {
            // Inject Time Request indication -> reply with current UTC
            let mut tt = tlv_u64(0x01, now_ms());
            tt.extend(tlv_u32(0x02, 10_000)); tt.extend(tlv_u32(0x10, 3));
            send_qmi(fd, dst, 0x0038, txn, &tt); txn += 1;
        } else if flags & 0x04 != 0 && msg == 0x002B {
            log("ENGINE_STATE indication");
            if !state_on_sent { state_on_sent = true; }
        } else {
            let status = tvs.iter().find(|(ty, _)| *ty == 0x02).map(|(_, v)| if v.len() >= 4 { u16::from_le_bytes([v[0], v[1]]) } else { 0 }).unwrap_or(0);
            log(&format!("resp flags {:#x} msg {:#x} tlvs {} result {}", flags, msg, tvs.len(), status));
            if flags & 0x02 != 0 && msg == 0x004A && status != 0 {
                // Set Operation Mode failed -> try DEFAULT(1)
                send_qmi(fd, dst, 0x004A, txn, &tlv_u32(0x01, 1)); txn += 1;
            }
        }
    }
}
