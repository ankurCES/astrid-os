//! Questions to the modem, over the kernel's QRTR sockets.
use std::{collections::BTreeMap, fs::File, io, os::fd::{AsRawFd, FromRawFd}, time::{Duration, Instant}};
#[repr(C)] #[derive(Copy, Clone, Default)] struct Addr { family: u16, _pad: u16, node: u32, port: u32 }
#[repr(C)] struct Timeval { sec: i64, usec: i64 }
extern "C" { fn socket(d: i32, t: i32, p: i32) -> i32; fn getsockname(fd: i32, a: *mut Addr, l: *mut u32) -> i32; fn setsockopt(fd: i32, l: i32, o: i32, v: *const Timeval, n: u32) -> i32; fn sendto(fd: i32, b: *const u8, n: usize, f: i32, a: *const Addr, l: u32) -> isize; fn recvfrom(fd: i32, b: *mut u8, n: usize, f: i32, a: *mut Addr, l: *mut u32) -> isize; }
pub type Tlvs = BTreeMap<u8, Vec<u8>>;
pub struct Qmi { s: File, to: Addr, tx: u16 }
/// One value of a question: its number, its length, its bytes.
pub fn tlv(t: u8, v: &[u8]) -> Vec<u8> { let mut o = vec![t]; o.extend((v.len() as u16).to_le_bytes()); o.extend(v); o }
pub fn u16le(b: &[u8], i: usize) -> u16 { b.get(i..i + 2).map_or(0, |v| u16::from_le_bytes([v[0], v[1]])) }
pub fn u32le(b: &[u8], i: usize) -> u32 { b.get(i..i + 4).map_or(0, |v| u32::from_le_bytes([v[0], v[1], v[2], v[3]])) }
pub fn parse(r: &[u8]) -> Tlvs { let mut o = Tlvs::new(); let mut i = 7; while i + 3 <= r.len() { let l = u16le(r, i + 1) as usize; if let Some(v) = r.get(i + 3..i + 3 + l) { o.insert(r[i], v.to_vec()); } i += 3 + l; } o }
impl Qmi {
    pub fn open(service: u32) -> io::Result<Qmi> {
        let bad = || io::Error::new(io::ErrorKind::NotFound, format!("the modem has no service {}", service));
        let fd = unsafe { socket(42, 2, 0) }; if fd < 0 { return Err(io::Error::last_os_error()); } let s = unsafe { File::from_raw_fd(fd) }; let tv = Timeval { sec: 1, usec: 0 }; unsafe { setsockopt(fd, 1, 20, &tv, 16) };
        let mut me = Addr::default(); let mut l = 12u32; unsafe { getsockname(fd, &mut me, &mut l) }; let ctl = Addr { port: 0xffff_fffe, ..me }; let mut q = [0u8; 20]; q[0] = 10; q[4..8].copy_from_slice(&service.to_le_bytes());
        if unsafe { sendto(fd, q.as_ptr(), 20, 0, &ctl, 12) } < 0 { return Err(io::Error::last_os_error()); }
        for _ in 0..12 { let mut b = [0u8; 64]; let n = unsafe { recvfrom(fd, b.as_mut_ptr(), 64, 0, std::ptr::null_mut(), std::ptr::null_mut()) }; if n < 20 { break; } if u32le(&b, 0) == 4 { if u32le(&b, 4) != service { break; } return Ok(Qmi { s, to: Addr { family: 42, _pad: 0, node: u32le(&b, 12), port: u32le(&b, 16) }, tx: 0 }); } }
        Err(bad())
    }
    /// The next message, a sign the modem gives by itself included: (kind, number, values). Kind 2 is an answer, 4 a sign.
    pub fn hear(&self) -> Option<(u8, u16, u16, Tlvs)> { let mut b = vec![0u8; 16384]; let mut a = Addr::default(); let mut l = 12u32; let n = unsafe { recvfrom(self.s.as_raw_fd(), b.as_mut_ptr(), b.len(), 0, &mut a, &mut l) }; if n < 7 || a.port != self.to.port { return None; } let r = &b[..n as usize]; Some((r[0], u16le(r, 1), u16le(r, 3), parse(r))) }
    /// How long `hear` waits.
    pub fn patience(&self, sec: i64) { let tv = Timeval { sec, usec: 0 }; unsafe { setsockopt(self.s.as_raw_fd(), 1, 20, &tv, 16) }; }
    pub fn say(&mut self, msg: u16, body: &[u8]) -> bool { self.tx += 1; let mut m = vec![0]; m.extend(self.tx.to_le_bytes()); m.extend(msg.to_le_bytes()); m.extend((body.len() as u16).to_le_bytes()); m.extend(body); unsafe { sendto(self.s.as_raw_fd(), m.as_ptr(), m.len(), 0, &self.to, 12) >= 0 } }
    /// Asks and waits. An error is the modem's own number (value 2 of every answer), 0xffff for silence.
    pub fn ask(&mut self, msg: u16, body: &[u8], secs: u64) -> Result<Tlvs, (u16, Tlvs)> {
        if !self.say(msg, body) { return Err((0xffff, Tlvs::new())); } let t = Instant::now();
        while t.elapsed() < Duration::from_secs(secs) { let Some((k, tx, m, v)) = self.hear() else { continue }; if k != 2 || tx != self.tx || m != msg { continue; } let r = v.get(&2).cloned().unwrap_or_default(); return if u16le(&r, 0) == 0 { Ok(v) } else { Err((u16le(&r, 2), v)) }; }
        Err((0xffff, Tlvs::new()))
    }
}
