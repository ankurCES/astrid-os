//! Autofocus for the rear camera, and the sensor's own controls.
//! The kernel here has no driver for the lens, so its chip (LC898219XI, address 0x72 on the sensor's bus) is spoken to directly. Registers and power
//! switch are the ones of the sdm670-mainline driver and device tree. It has power only while the sensor has, so it is woken anew with every start.
use std::{collections::VecDeque, fs::File, os::fd::AsRawFd, time::Duration};
extern "C" { fn ioctl(fd: i32, r: i32, ...) -> i32; fn close(fd: i32) -> i32; }
#[repr(C)] struct Msg { addr: u16, flags: u16, len: u16, buf: *mut u8 }
#[repr(C)] struct Msgs { msgs: *mut Msg, n: u32 }
#[repr(C)] struct Line { at: [u32; 64], flags: u32, on: [u8; 64], label: [u8; 32], lines: u32, fd: i32 }
pub struct Lens { bus: File, power: i32 }
impl Lens {
    /// The sensor must be running. None when there is no lens that answers: the picture then stays as it was.
    pub fn new() -> Option<Lens> {
        let chip = std::fs::read_dir("/sys/bus/gpio/devices").ok()?.flatten().find(|e| std::fs::canonicalize(e.path()).map(|p| p.to_string_lossy().contains("pmic@2:")).unwrap_or(false))?.file_name().to_string_lossy().to_string();
        let gpio = File::options().read(true).write(true).open(format!("/dev/{}", chip)).ok()?; let mut q = Line { at: [0; 64], flags: 2, on: [0; 64], label: [0; 32], lines: 1, fd: -1 }; q.at[0] = 1; q.on[0] = 1; q.label[..4].copy_from_slice(b"lens"); // the second pin of the PM660L
        if unsafe { ioctl(gpio.as_raw_fd(), 0xC16CB403u32 as i32, &mut q) } < 0 { return None; }
        let l = Lens { bus: File::options().read(true).write(true).open("/dev/i2c-3").ok()?, power: q.fd }; let wait = |ms| std::thread::sleep(Duration::from_millis(ms));
        wait(10); if l.read(0xF0)? != 0xA5 { return None; } l.write(&[0xE0, 1]); wait(8); (0..10).find(|_| { wait(1); l.read(0xB3).is_some_and(|v| v & 0xE0 == 0) })?; l.write(&[0x8C, 0xE9]); Some(l)
    }
    fn talk(&self, m: &mut [Msg]) -> bool { let mut x = Msgs { msgs: m.as_mut_ptr(), n: m.len() as u32 }; unsafe { ioctl(self.bus.as_raw_fd(), 0x0707, &mut x) >= 0 } }
    fn read(&self, reg: u8) -> Option<u8> { let (mut w, mut r) = ([reg], [0u8]); self.talk(&mut [Msg { addr: 0x72, flags: 0, len: 1, buf: w.as_mut_ptr() }, Msg { addr: 0x72, flags: 1, len: 1, buf: r.as_mut_ptr() }]).then_some(r[0]) }
    fn write(&self, b: &[u8]) -> bool { let mut b = b.to_vec(); self.talk(&mut [Msg { addr: 0x72, flags: 0, len: b.len() as u16, buf: b.as_mut_ptr() }]) }
    /// -128 to 128 is the whole way the lens can go, a little more at either end. The chip takes 12 bits with a sign, the high byte first; measured on
    /// the phone. (The public driver sends the two bytes the other way round, and then the lens jumps to and fro.)
    pub fn to(&self, at: i32) { let v = (at.clamp(-128, 128) * 6) as u16 & 0xFFF; self.write(&[0x84, (v >> 8) as u8, v as u8]); }
}
/// Without this the lens would keep its power. ponytail: a killed program leaves it on until the camera is used again.
impl Drop for Lens { fn drop(&mut self) { let mut off = [0u8; 64]; unsafe { ioctl(self.power, 0xC040B409u32 as i32, &mut off); close(self.power); } } }

/// Pictures between moving the lens and seeing it: those already on their way.
pub const LAG: usize = 5;
const STEP: usize = 24;
/// Less detail than this is a bare wall or darkness. After looking in vain it waits longer before each new try.
const FAINT: f32 = 0.0005;
/// Where to put the lens. Knows nothing of the hardware: a sharpness goes in for every picture, and out comes where to move, if anywhere.
#[derive(Default)] pub struct Focus { at: i32, home: i32, fresh: bool, moved: VecDeque<(i32, bool)>, plan: VecDeque<i32>, want: usize, seen: Vec<(i32, f32)>, fine: bool, hold: u32, good: f32, odd: u32, last: f32, dull: u32, relit: u32 }
impl Focus {
    /// Looks for the best place in the whole range, then closely around it. Asked for by a finger, or by step().
    pub fn seek(&mut self) { self.go((-120..=120).step_by(STEP).collect(), false); }
    fn go(&mut self, plan: VecDeque<i32>, fine: bool) { self.want = plan.len(); self.plan = plan; self.fine = fine; self.seen.clear(); self.fresh = false; for m in &mut self.moved { m.1 = false; } }
    fn rest(&mut self, at: i32) -> Option<i32> { self.at = at; self.want = 0; self.hold = LAG as u32 + 3; self.odd = 0; Some(at) }
    /// Something else came into view: a place chosen by finger no longer means anything.
    pub fn changed(&self) -> bool { self.odd >= 7 }
    /// The exposure was changed. In the same scene that alone alters the numbers a little; only `other` can then tell that something new is in view.
    pub fn relit(&mut self) { if self.odd == 0 { self.relit = LAG as u32 + 4; } }
    pub fn seeking(&self) -> bool { self.want > 0 }
    pub fn busy(&self) -> bool { self.want > 0 || self.hold > 0 }
    /// `other`: the picture as a whole no longer looks like the one it was focused on. `steady`: the light is right.
    pub fn step(&mut self, sharp: f32, other: bool, steady: bool) -> Option<i32> {
        self.moved.push_back((self.at, self.fresh)); self.fresh = false; let was = if self.moved.len() > LAG { self.moved.pop_front() } else { None };
        if self.want > 0 {
            if let Some((p, true)) = was { self.seen.push((p, sharp)); }
            if let Some(p) = self.plan.pop_front() { self.at = p; self.fresh = true; return Some(p); }
            if self.seen.len() < self.want { return None; }
            if cfg!(not(test)) { let l = format!("{} {}\n", if self.fine { "fine" } else { "whole" }, self.seen.iter().map(|(p, s)| format!("{}={:.4}", p, s)).collect::<Vec<_>>().join(" ")); let _ = File::options().create(true).append(self.fine).write(true).truncate(!self.fine).open("/run/vela-view-focus.log").and_then(|mut f| std::io::Write::write_all(&mut f, l.as_bytes())); }
            let b = (0..self.want).max_by(|a, b| self.seen[*a].1.total_cmp(&self.seen[*b].1)).unwrap_or(0); let (p, s) = self.seen[b];
            // much the same everywhere: a bare wall, or darkness. Back to where it was sharp before
            if !self.fine { let mut all: Vec<f32> = self.seen.iter().map(|v| v.1).collect(); all.sort_by(|a, b| a.total_cmp(b)); if s < FAINT || s < all[all.len() / 2] * 1.6 { self.dull += 1; return self.rest(self.home); } self.dull = 0; }
            if !self.fine { let v = (-16..=16).step_by(8).map(|d| (p + d).clamp(-128, 128)).collect(); self.go(v, true); return None; }
            // the top of a curve through the best place and its neighbours
            let near = |i: Option<usize>| i.and_then(|i| self.seen.get(i)).map_or(s, |v| v.1); let (l, r) = (near(b.checked_sub(1)), near(Some(b + 1))); let bend = l - 2.0 * s + r; self.home = (p as f32 + if bend < 0.0 { 4.0 * (l - r) / bend } else { 0.0 }).round().clamp(-128.0, 128.0) as i32;
            return self.rest(self.home);
        }
        if self.hold > 0 { self.hold -= 1; self.good = sharp; self.last = sharp; return None; }
        if self.relit > 0 { self.relit -= 1; self.good = sharp; }
        // something else is in view when the sharpness has clearly changed; it must have calmed down before looking again
        let than = |b: f32| (sharp + FAINT) / (b + FAINT); let (calm, near) = ((0.8..1.25).contains(&than(self.last)), (0.55..1.9).contains(&than(self.good))); self.last = sharp;
        if !other && near { self.odd = 0; self.good += (sharp - self.good) * 0.02; } else { self.odd += 1; if self.odd >= 8 << self.dull.min(5) && calm && steady { self.seek(); } } None
    }
}

/// Lines of exposure, gain and lines of pause for this much light (lines times gain). Up to 1/18 s and half the gain first, then up to `long` times
/// that exposure, and only then the rest of the gain: a longer look is cleaner than more gain, but blurs in the hand.
pub fn shares(light: f32, limit: f32, long: f32, height: f32) -> (i32, f32, i32) {
    let lines = if light <= limit * 8.0 { light.min(limit) } else { (light / 8.0).min(limit * long) }; let gain = (light / lines).clamp(1.0, 16.0); (lines as i32, gain, (lines.max(limit) + 10.0 - height) as i32)
}
/// Sets exposure, gain and pause on the sensor. The pause limits the exposure, so it is widened before and narrowed after.
pub fn expose(sensor: &File, front: bool, (lines, gain, pause): (i32, f32, i32), before: &mut i32) {
    let set = |id: u32, v: i32| { let mut c = [id as i32, v]; unsafe { ioctl(sensor.as_raw_fd(), 0xC008561Cu32 as i32, &mut c) } }; let full = if front { 1024.0 } else { 512.0 };
    if pause > *before { set(0x009E0901, pause); } set(0x00980911, lines); set(0x009E0903, (full - full / gain) as i32); if pause < *before { set(0x009E0901, pause); } *before = pause;
}

#[test]
fn finds_the_sharp_place() {
    // a scene that is sharpest at one place, seen a few pictures late and with some noise
    let mut f = Focus::default(); let mut late: VecDeque<i32> = [0; LAG].into(); let mut at = 0; let mut n = 0u32; f.seek();
    let mut run = |f: &mut Focus, top: f32, base: f32, pictures: usize, mut other: bool| -> (i32, usize, usize) { let (mut moves, mut quiet) = (0, 0); for i in 0..pictures { late.push_back(at); let p = late.pop_front().unwrap(); n = n.wrapping_mul(1103515245).wrapping_add(12345); let noise = 1.0 + ((n >> 16) % 100) as f32 / 2500.0; if let Some(to) = f.step(base * (0.05 + 1.0 / (1.0 + ((p as f32 - top) / 14.0).powi(2))) * noise, other, true) { at = to; moves += 1; quiet = i; } other &= !f.busy(); } (at, moves, quiet) };
    for (top, base) in [(37.0, 1.0), (-90.0, 0.2), (-90.0, 0.21), (120.0, 3.0)] { let (at, moves, quiet) = run(&mut f, top, base, 90, true); assert!((at as f32 - top).abs() <= 4.0, "{} instead of {}", at, top); assert!(quiet < 45 && moves <= 17, "still moving after {} pictures, {} moves", quiet, moves); }
    assert_eq!(run(&mut f, 120.0, 3.0, 300, false).1, 0, "it must not hunt when nothing changes"); f.relit(); assert_eq!(run(&mut f, 120.0, 9.0, 60, false).1, 0, "nor when only the light does"); assert!(run(&mut f, 60.0, 9.0, 90, false).1 > 0, "but it must when it is no longer sharp"); let (at, moves, _) = run(&mut f, 9000.0, 1.0, 90, true); assert!((at - 60).abs() <= 4 && moves <= 18, "a bare wall: back to where it was, not to {}", at);
}
#[test]
fn light_is_shared_out() {
    for front in [(2605.0, 2464.0), (3126.0, 3024.0)] { let (limit, h) = front; let mut last = 0.0; for i in 0..400 { let light = 8.0 * 1.03f32.powi(i); if light > limit * 32.0 { break; } let (l, g, p) = shares(light, limit, 2.0, h);
        assert!(l as f32 <= h + p as f32 - 10.0 && p >= (limit + 10.0 - h) as i32 && (1.0..=16.0).contains(&g), "{} {} {}", l, g, p); let got = l as f32 * g; assert!(got >= last * 0.98 && (got / light - 1.0).abs() < 0.13, "{} gives {}", light, got); last = got; } }
    assert_eq!(shares(3126.0, 3126.0, 2.0, 3024.0), (3126, 1.0, 112)); assert_eq!(shares(3126.0 * 32.0, 3126.0, 2.0, 3024.0).0, 6252); // what the sensor's driver starts with, and the darkest night
}
