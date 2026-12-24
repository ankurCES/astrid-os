//! Tells what makes a noise: Google's sound model YAMNet (Apache 2.0), run here on the phone. One second of sound goes in, a kind comes out, and the sound is gone.
use std::sync::OnceLock;
/// Kinds a place can have: name, icon, colour, and the model's words for it (first number to last, as in ear.txt).
pub const KINDS: [(&str, &str, u32, &[(usize, usize)]); 13] = [
    ("Quiet", "bedtime", 0x5C6B8A, &[(494, 494)]), ("Traffic", "directions_car", 0xFF8A4C, &[(294, 315), (320, 321), (337, 338), (342, 347)]), ("Construction", "construction", 0xF6D743, &[(412, 419)]), ("Wind", "air", 0xBFEDEA, &[(277, 279)]), ("Water", "water_drop", 0x3FA9FF, &[(280, 291), (438, 450)]),
    ("People", "groups", 0xFF7DB4, &[(0, 23), (33, 48), (56, 66)]), ("Nature", "forest", 0x6FDD8B, &[(67, 131)]), ("Music", "music_note", 0xB48CFF, &[(24, 32), (132, 276)]), ("Trains", "train", 0xC98F6B, &[(322, 328)]), ("Aircraft", "flight", 0xE8ECF5, &[(329, 334)]),
    ("Sirens", "notifications", 0xFF5560, &[(316, 319), (382, 382), (390, 394)]), ("Machines", "settings", 0x8F96B8, &[(339, 341), (362, 371), (398, 410), (482, 482), (490, 490), (510, 510)]), ("Other", "graphic_eq", 0x8A8A94, &[])];
struct Layer { each: bool, i: usize, o: usize, k: usize, stride: usize, zo: i32, zi: i32, mul: Vec<f32>, add: Vec<i32>, w: Vec<i8> }
struct Model { window: Vec<f32>, bank: Vec<f32>, first: (f32, i32), last: (f32, i32), layers: Vec<Layer> }
fn model() -> &'static Model { static M: OnceLock<Model> = OnceLock::new(); M.get_or_init(|| {
    let d = include_bytes!("../ear.bin"); let mut p = 0; let mut w = |n: usize| { p += 4 * n; d[p - 4 * n..p].chunks_exact(4).map(|b| [b[0], b[1], b[2], b[3]]).collect::<Vec<_>>() }; let fl = |v: Vec<[u8; 4]>| v.into_iter().map(f32::from_le_bytes).collect::<Vec<f32>>(); let int = |v: Vec<[u8; 4]>| v.into_iter().map(i32::from_le_bytes).collect::<Vec<i32>>();
    let window = fl(w(400)); let bank = fl(w(64 * 257 + 64)); let first = (fl(w(1))[0], int(w(1))[0]); let last = (fl(w(1))[0], int(w(1))[0]); let n = int(w(1))[0];
    let layers = (0..n).map(|_| { let h = int(w(7)); let (each, i, o, k) = (h[0] == 2, h[1] as usize, h[2] as usize, h[3] as usize); let mul = fl(w(o)); let mut add = int(w(o)); let len = if each { k * k * o } else { k * k * i * o }; let wt: Vec<i8> = w(len / 4).concat().into_iter().map(|b| b as i8).collect(); // the input's zero point goes into what is added
        for c in 0..o { let s: i32 = if each { wt.iter().skip(c).step_by(o).map(|v| *v as i32).sum() } else { wt[c * k * k * i..(c + 1) * k * k * i].iter().map(|v| *v as i32).sum() }; add[c] -= h[6] * s; } Layer { each, i, o, k, stride: h[4] as usize, zo: h[5], zi: h[6], mul, add, w: wt } }).collect(); Model { window, bank, first, last, layers } }) }
/// Splits 512 numbers into how strong each pitch is, 257 of them.
fn pitches(x: &[f32; 512]) -> [f32; 257] {
    static T: OnceLock<Vec<(f32, f32)>> = OnceLock::new(); let t = T.get_or_init(|| (0..256).map(|k| { let a = -std::f32::consts::TAU * k as f32 / 512.0; (a.cos(), a.sin()) }).collect()); let (mut re, mut im) = ([0f32; 512], [0f32; 512]); for i in 0..512usize { re[i.reverse_bits() >> (usize::BITS - 9)] = x[i]; }
    let mut n = 1; while n < 512 { for s in (0..512).step_by(2 * n) { for k in 0..n { let (c, d) = t[k * 256 / n]; let (a, b) = (s + k, s + k + n); let (r, i) = (re[b] * c - im[b] * d, re[b] * d + im[b] * c); re[b] = re[a] - r; im[b] = im[a] - i; re[a] += r; im[a] += i; } } n *= 2; } let mut o = [0f32; 257]; for k in 0..257 { o[k] = (re[k] * re[k] + im[k] * im[k]).sqrt(); } o
}
/// Sum of products: sixteen at a time, nearly all of the model's work.
#[cfg(target_arch = "aarch64")] fn dot(a: &[i8], b: &[i8]) -> i32 { use std::arch::aarch64::*; let n = a.len().min(b.len()) / 16 * 16; let mut t = unsafe { let mut s = vdupq_n_s32(0); let mut i = 0; while i < n { let (x, y) = (vld1q_s8(a.as_ptr().add(i)), vld1q_s8(b.as_ptr().add(i))); s = vpadalq_s16(s, vmull_s8(vget_low_s8(x), vget_low_s8(y))); s = vpadalq_s16(s, vmull_high_s8(x, y)); i += 16; } vaddvq_s32(s) }; for (x, y) in a[n..].iter().zip(&b[n..]) { t += *x as i32 * *y as i32; } t }
#[cfg(not(target_arch = "aarch64"))] fn dot(a: &[i8], b: &[i8]) -> i32 { a.iter().zip(b).map(|(x, y)| *x as i32 * *y as i32).sum() }
/// The model's 521 scores for 15600 samples at 16 kHz, each -1 to 1.
pub fn scores(s: &[f32]) -> Vec<f32> {
    if s.len() < 15600 { return vec![0.0; 521]; } let m = model(); let (mut h, mut w) = (96usize, 64usize); let mut x: Vec<i8> = Vec::with_capacity(h * w);
    for f in 0..96 { let mut b = [0f32; 512]; for i in 0..400 { b[i] = s[f * 160 + i] * m.window[i]; } let p = pitches(&b); for c in 0..64 { let v: f32 = m.bank[c * 257..(c + 1) * 257].iter().zip(&p).map(|(a, b)| a * b).sum::<f32>() + m.bank[64 * 257 + c]; x.push((v.max(1e-9).ln() / m.first.0 + m.first.1 as f32).round().clamp(-128.0, 127.0) as i8); } }
    for l in &m.layers {
        if l.k == 1 && l.stride == 1 && h * w > 1 && l.o == 521 { let n = (h * w) as i32; x = (0..l.i).map(|c| (x.iter().skip(c).step_by(l.i).map(|v| *v as i32).sum::<i32>() as f32 / n as f32).round() as i8).collect(); h = 1; w = 1; } // the average over the whole second
        let (oh, ow) = (h.div_ceil(l.stride), w.div_ceil(l.stride)); let pad = |n: usize, o: usize| (((o - 1) * l.stride + l.k).saturating_sub(n) / 2) as i32; let (py, px) = (pad(h, oh), pad(w, ow)); let mut out = vec![0i8; oh * ow * l.o]; let mut acc = vec![0i32; l.o]; let blank = vec![l.zi as i8; l.i.max(l.o)];
        for y in 0..oh { for z in 0..ow { acc.copy_from_slice(&l.add);
            for ky in 0..l.k { for kx in 0..l.k { let (sy, sx) = ((y * l.stride + ky) as i32 - py, (z * l.stride + kx) as i32 - px); let from = if sy < 0 || sx < 0 || sy >= h as i32 || sx >= w as i32 { &blank[..l.i] } else { let p = (sy as usize * w + sx as usize) * l.i; &x[p..p + l.i] }; let at = ky * l.k + kx;
                if l.each { for ((a, v), k) in acc.iter_mut().zip(from).zip(&l.w[at * l.o..(at + 1) * l.o]) { *a += (*v as i16 * *k as i16) as i32; } } else { for (c, a) in acc.iter_mut().enumerate() { let q = (c * l.k * l.k + at) * l.i; *a += dot(from, &l.w[q..q + l.i]); } } } }
            for ((o, a), m) in out[(y * ow + z) * l.o..].iter_mut().zip(&acc).zip(&l.mul) { *o = ((*a as f32 * m).round() as i32 + l.zo).clamp(-128, 127) as i8; } } } x = out; h = oh; w = ow; }
    x.iter().map(|v| 1.0 / (1.0 + (-(*v as i32 - m.last.1) as f32 * m.last.0).exp())).collect()
}
/// The kind of sound, as a place in KINDS. Each kind is as likely as its likeliest word.
pub fn kind(p: &[f32]) -> usize { let mut best = (KINDS.len() - 1, 0.12); for (i, k) in KINDS.iter().enumerate() { let s = k.3.iter().flat_map(|r| p.get(r.0..=r.1).unwrap_or(&[])).cloned().fold(0.0, f32::max); if s > best.1 { best = (i, s); } } if best.0 == 1 && p.get(507..510).into_iter().chain(p.get(514..516)).flatten().any(|n| *n > best.1) { KINDS.len() - 1 } else { best.0 } } // a plain hiss also looks a little like a vehicle
#[test]
fn hears_the_difference() {
    let t = |f: &mut dyn FnMut(usize) -> f32| { let v: Vec<f32> = (0..15600).map(|i| f(i)).collect(); scores(&v) }; let top = |p: &[f32]| { let mut v: Vec<usize> = (0..521).collect(); v.sort_by(|a, b| p[*b].total_cmp(&p[*a])); let n: Vec<&str> = include_str!("../ear.txt").lines().collect(); v[..5].iter().map(|i| format!("{} {:.2}", n[*i], p[*i])).collect::<Vec<_>>() };
    let p = t(&mut |_| 0.0); println!("nothing: {:?}", top(&p)); assert_eq!(KINDS[kind(&p)].0, "Quiet"); let p = t(&mut |i| (i as f32 * 0.3927).sin() * 0.3); println!("tone: {:?}", top(&p)); assert!(top(&p).iter().any(|s| s.starts_with("Sine wave"))); let mut r = 1u32; let p = t(&mut |_| { r ^= r << 13; r ^= r >> 17; r ^= r << 5; (r as f32 / u32::MAX as f32 - 0.5) * 0.4 }); println!("noise: {:?}", top(&p)); assert!(top(&p).iter().any(|s| s.contains("oise") || s.contains("Static") || s.contains("Spray")));
    for f in std::env::var("VELA_SOUNDS").unwrap_or_default().split_whitespace() { let d = std::fs::read(f).unwrap(); let s: Vec<f32> = d[44..].chunks_exact(2).map(|b| i16::from_le_bytes([b[0], b[1]]) as f32 / 32768.0).collect(); let mut n = [0; KINDS.len()]; let mut m = vec![0f32; 521]; let t0 = std::time::Instant::now(); let mut k = 0; for c in s.chunks_exact(15600).take(12) { let p = scores(c); n[kind(&p)] += 1; k += 1; for (a, b) in m.iter_mut().zip(p) { *a += b / 12.0; } } println!("{}: {:?} {:?} {:.1} ms each", f.rsplit('/').next().unwrap(), KINDS.iter().zip(n).filter(|x| x.1 > 0).map(|x| (x.0 .0, x.1)).collect::<Vec<_>>(), top(&m), t0.elapsed().as_secs_f32() * 1000.0 / k as f32); }
}
