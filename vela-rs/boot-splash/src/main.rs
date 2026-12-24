//! The boot animation, "first light". A gold spark splits in two: one light draws the ring (the person), the other the
//! hexagon (the machine). They meet in the gold core, a thread drops to the ground and the grid of the Home map wakes around it.
//! The mark then glides to where Home shows it, over the same grid, so the phone's shell takes over without a cut.
//! Runs in the initramfs, long before the shell. SIGTERM means "finish and hand over"; until then the light keeps circling.
#[allow(dead_code)] #[path = "../../vela-gfx/src/gfx.rs"] mod gfx;
use gfx::*;
use std::{f32::consts::TAU, fs, io::{Read, Write}, os::unix::fs::FileExt, sync::atomic::{AtomicBool, Ordering::SeqCst}, time::{Duration, Instant}};

static LEAVE: AtomicBool = AtomicBool::new(false);
extern "C" { fn signal(n: i32, f: extern "C" fn(i32)) -> usize; }
extern "C" fn leave(_: i32) { LEAVE.store(true, SeqCst); }

const Y0: i32 = 372; const Y1: i32 = 1400; // the rows that ever change
const MAIN: f32 = 2.0; const GLIDE: f32 = 0.45; // seconds: the story, and the way to Home
const BIG: (f32, f32, f32) = (530.0, 640.0, 520.0); const HOME: (f32, f32, f32) = (458.0, 526.0, 150.0); // centre and size of the mark, here and on Home (scene.rs `block`). Its core is 2% left of the centre: here right above you, at 520
const HEX: [(f32, f32); 7] = [(50.0, 50.0), (61.0, 30.9), (83.0, 30.9), (94.0, 50.0), (83.0, 69.1), (61.0, 69.1), (50.0, 50.0)]; // as in gfx.rs `mark`

fn part(t: f32, from: f32, to: f32) -> f32 { ((t - from) / (to - from)).clamp(0.0, 1.0) }
fn ease(x: f32) -> f32 { x * x * (3.0 - 2.0 * x) }
/// Where a point of the ground is on the screen, and how deep. The same camera as Home's map (scene.rs `Cam`, rows 430 to 1370).
fn ground(x: f32, z: f32) -> (f32, f32, f32) { let (rx, rz) = (x * 0.8776 - z * 0.4794, x * 0.4794 + z * 0.8776); let k = 940.0 * 1.02 / (rz + 7.0).max(0.6); (520.0 + rx * k, 370.0 + 4.3 * k, rz) }

/// The mark while it is being drawn: `p` is how far the two lights have come (1 = back at the core), the line cools from gold behind them. `core` is the size of the gem.
fn trace(cv: &mut Canvas, cx: i32, cy: i32, size: i32, p: f32, core: f32) {
    let k = 100.0 / size as f32; let w = if size < 110 { 5.0 } else { 3.5 }; let cov = |d: f32| (d / k + 0.5).clamp(0.0, 1.0);
    for py in -(size * 3 / 10)..=size * 3 / 10 { for px in -size / 2..=size / 2 {
        let (x, y) = (px as f32 * k + 52.0, py as f32 * k + 50.0); let (ix, iy) = (cx + px, cy + py);
        let ring = cov(w - ((x - 30.0).hypot(y - 50.0) - 20.0).abs());
        let (off, at) = (0..6).map(|i| { let (a, b) = (HEX[i], HEX[i + 1]); let (dx, dy) = (b.0 - a.0, b.1 - a.1); let t = (((x - a.0) * dx + (y - a.1) * dy) / (dx * dx + dy * dy)).clamp(0.0, 1.0); ((x - a.0 - dx * t).hypot(y - a.1 - dy * t), (i as f32 + t) / 6.0) }).fold((f32::MAX, 0.0), |m, v| if v.0 < m.0 { v } else { m });
        let hex = cov(w - off); let gem = cov((core - (x - 50.0).abs() - (y - 50.0).abs()) * 0.7);
        let mut stroke = |a: f32, at: f32, lo: u32, hi: u32, t: f32| { let a = a * part(p, at, at + 0.012); if a > 0.0 { let hot = (-(p - at) * 4.5).exp(); cv.blend(ix, iy, mix(mix(lo, hi, (t.clamp(0.0, 1.0) * 256.0) as u32), SIGNAL, (hot * 256.0) as u32), (a * 256.0) as u32); } };
        if hex > 0.0 { stroke(hex, at, 0x5F6779, STEEL, (x - 52.0 + 68.0 - y) / 76.0); }
        if ring > 0.0 { stroke(ring, (50.0 - y).atan2(x - 30.0).rem_euclid(TAU) / TAU, 0xB9C0CE, 0xEEF0F4, (x - 12.0 + 68.0 - y) / 72.0); }
        if gem > 0.0 { cv.blend(ix, iy, SIGNAL, (gem * 256.0) as u32); }
    } }
    if p > 0.0 && p < 1.0 { // the two lights themselves
        let a = p * TAU; let i = ((p * 6.0) as usize).min(5); let f = p * 6.0 - i as f32; let h = (HEX[i].0 + (HEX[i + 1].0 - HEX[i].0) * f, HEX[i].1 + (HEX[i + 1].1 - HEX[i].1) * f);
        for (x, y) in [(30.0 + 20.0 * a.cos(), 50.0 - 20.0 * a.sin()), h] { let (x, y) = (cx + ((x - 52.0) / k) as i32, cy + ((y - 50.0) / k) as i32); cv.glow(x, y, 74, SIGNAL, 0.55); cv.glow(x, y, 20, 0xFFF4DC, 1.0); }
    }
}

/// One moment: `t` seconds into the story, `out` from 0 (still here) to 1 (arrived on Home).
fn frame(cv: &mut Canvas, t: f32, out: f32) {
    cv.y0 = Y0; cv.y1 = Y1; cv.rect(0, Y0, W as i32, Y1 - Y0, VOID);
    let go = ease(out); let at = |a: f32, b: f32| a + (b - a) * go; let (cx, cy, size) = (at(BIG.0, HOME.0) as i32, at(BIG.1, HOME.1) as i32, at(BIG.2, HOME.2) as i32);
    // the ground wakes from where the thread lands; its resting look is exactly the grid Home draws
    const LAND: f32 = 1.3; let wave = (t - LAND) * 13.0; let again = if t > MAIN + 0.4 { ((t - MAIN - 0.4) % 1.8) * 9.0 } else { -9.0 };
    if wave > 0.0 { for i in -9..=9 { for j in -5..9 { let (a, b) = (i as f32, j as f32); for (p, q) in [((a, b), (a, b + 1.0)), ((b, a), (b + 1.0, a))] {
        let (g, h) = (ground(p.0, p.1), ground(q.0, q.1)); let v = (1.0 - (g.2 / 9.0).max(-g.2 / 5.5)).clamp(0.0, 1.0); if v <= 0.03 || g.2.min(h.2) <= -5.8 { continue; }
        let far = ((p.0 + q.0) / 2.0).hypot((p.1 + q.1) / 2.0); if far > wave { continue; }
        let lit = ((-((far - wave) / 1.3).powi(2)).exp() * 0.95).max((-((far - again) / 0.9).powi(2)).exp() * 0.4) * v.sqrt() * (1.0 - go); let c = (44.0 * v) as u32; let c = c << 16 | (c + c / 24) << 8 | (c + c / 11);
        if g.0.max(h.0) > -40.0 && g.0.min(h.0) < W as f32 + 40.0 { cv.line(g.0 as i32, g.1 as i32, h.0 as i32, h.1 as i32, 1.0, mix(c, SIGNAL, (lit * 256.0) as u32)); }
    } } } }
    // the thread from the mark to you, let go on the way to Home
    let (fx, fy, _) = ground(0.0, 0.0); let fall = ease(part(t, 1.08, LAND)); let top = cy + size * 24 / 100; let end = top + ((fy as i32 - top) as f32 * fall) as i32;
    if fall > 0.0 && out < 0.5 { let dim = 1.0 - out * 2.0; for y in top..end { let k = (y - top) as f32 / (fy as i32 - top).max(1) as f32; cv.blend(fx as i32, y, SIGNAL, ((0.15 + 0.55 * k) * dim * 256.0) as u32); } cv.glow(fx as i32, end, 30, SIGNAL, 0.8 * dim); }
    // the mark
    let p = ease(part(t, 0.22, 1.02)) + (t - 1.02).max(0.0) * 1.6; let meet = part(t, 0.98, 1.22); let born = part(t, 0.0, 0.22);
    let core = cx - size / 50; let spark = born * (1.0 - part(t, 0.22, 0.5)); cv.glow(core, cy, 70, SIGNAL, 0.7 * spark); cv.glow(core, cy, 18, 0xFFF4DC, spark); let flash = meet * (0.08 + 0.34 * (1.0 - ease(part(t, 1.1, 1.6)))); cv.glow(core, cy, size / 2, SIGNAL, flash * (1.0 - go)); // half the size: any wider and the light is cut off at row Y0
    if t > MAIN + 0.3 && out == 0.0 { cv.mark(cx, cy, size, Some(((t - MAIN - 0.3) / 2.4).fract())); } else { trace(cv, cx, cy, size, p, 2.6 * born + 6.4 * ease(meet)); }
}

fn main() {
    unsafe { signal(15, leave) };
    let start = Instant::now(); let past = |s: f32| start.elapsed().as_secs_f32() > s;
    let fb = loop { match fs::OpenOptions::new().write(true).open("/dev/fb0") { Ok(f) => break f, Err(_) if past(5.0) || LEAVE.load(SeqCst) => return, Err(_) => std::thread::sleep(Duration::from_millis(20)) } };
    // opened now, because the initramfs moves /sys away while this runs
    let num = |p: &str| fs::read_to_string(p).ok().and_then(|s| s.trim().parse::<usize>().ok()); let stride = num("/sys/class/graphics/fb0/stride").unwrap_or(4352);
    let open = |p: &str| fs::OpenOptions::new().write(true).open(p).ok(); let (blank, log) = (open("/sys/class/graphics/fb0/blank"), open("/dev/kmsg"));
    let light = fs::read_dir("/sys/class/backlight").ok().and_then(|d| d.flatten().next()).map(|e| e.path()); let most = light.as_ref().and_then(|p| num(p.join("max_brightness").to_str()?)).unwrap_or(1023); let was = light.as_ref().and_then(|p| num(p.join("brightness").to_str()?)); let light = light.and_then(|p| open(p.join("brightness").to_str()?));
    if let Some(mut f) = open("/sys/class/vtconsole/vtcon1/bind") { let _ = f.write_all(b"0"); } // the text console lets go of the screen
    let mut cv = Canvas::new(); let show = |cv: &Canvas, y0: usize, y1: usize| { let mut b = vec![0u8; stride * (y1 - y0)]; for y in y0..y1 { let o = (y - y0) * stride; for (x, p) in cv.buf[y * W..(y + 1) * W].iter().enumerate() { b[o + x * 4..o + x * 4 + 4].copy_from_slice(&p.to_le_bytes()); } } let _ = fb.write_all_at(&b, (y0 * stride) as u64); };
    show(&cv, 0, H); let wake = || { if let Some(f) = &blank { let _ = f.write_at(b"0", 0); } if was.map_or(false, |b| b == 0) { if let Some(f) = &light { let _ = f.write_at((most / 2).to_string().as_bytes(), 0); } } }; wake(); // the panel takes a brightness only once it is on
    let up = || { let mut s = String::new(); let _ = fs::File::open("/proc/uptime").map(|mut f| f.read_to_string(&mut s)); s.split(' ').next().unwrap_or("?").to_string() };
    let (t0, from, mut n, mut woken, mut gone) = (Instant::now(), up(), 0, false, None::<f32>);
    loop {
        let t = t0.elapsed().as_secs_f32(); if !woken && t > 0.4 { woken = true; wake(); }
        if gone.is_none() && (t > 30.0 || LEAVE.load(SeqCst)) && t >= MAIN { gone = Some(t); }
        let out = gone.map_or(0.0, |g| ((t - g) / GLIDE).min(1.0)); frame(&mut cv, t, out); show(&cv, Y0 as usize, Y1 as usize); n += 1;
        if out >= 1.0 { break; } std::thread::sleep(Duration::from_millis(33).saturating_sub(Duration::from_secs_f32(t0.elapsed().as_secs_f32() - t)));
    }
    if let Some(mut f) = log { let _ = f.write_all(format!("boot-splash: from {} s, {} frames in {:.2} s, light was {:?} of {}\n", from, n, t0.elapsed().as_secs_f32(), was, most).as_bytes()); }
}

#[cfg(test)]
mod tests {
    use super::*;
    /// Once drawn, it must be the logo itself, pixel for pixel: standing still and in the place where Home takes over.
    #[test] fn ends_as_the_logo() {
        let mut a = Canvas::new(); let mut b = Canvas::new(); trace(&mut a, 520, 640, 520, 4.0, 9.0); b.mark(520, 640, 520, None); assert!(a.buf == b.buf);
        let g = ground(3.0, 7.5); assert_eq!((g.0 as i32, (g.1 as i32 - 150).max(430 + 96)), (HOME.0 as i32, HOME.1 as i32)); // scene.rs `astrid`
        frame(&mut a, 9.0, 1.0); assert!(a.buf[526 * W + 458 - 3] == SIGNAL && a.buf[(BIG.1 as usize - 150) * W + 700] == 0);
    }
    /// Draws the story to $SPLASH_OUT, to look at.
    #[test] fn pictures() {
        let Ok(dir) = std::env::var("SPLASH_OUT") else { return }; let mut cv = Canvas::new(); let t0 = Instant::now(); let all = [(0.12, 0.0), (0.45, 0.0), (0.7, 0.0), (0.95, 0.0), (1.08, 0.0), (1.28, 0.0), (1.5, 0.0), (1.8, 0.0), (3.1, 0.0), (2.1, 0.35), (2.1, 0.7), (2.1, 1.0)];
        for (i, (t, out)) in all.iter().enumerate() { frame(&mut cv, *t, *out); let mut o = format!("P6 {} {} 255\n", W, H).into_bytes(); for p in &cv.buf { o.extend(&p.to_be_bytes()[1..]); } fs::write(format!("{}/f{:02}.ppm", dir, i), o).unwrap(); } eprintln!("{:?} a frame", t0.elapsed() / all.len() as u32);
    }
}
