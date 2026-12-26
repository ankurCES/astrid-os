//! Reads the pictures the browser's engine sends. They are plain (baseline) JPEGs, the only kind it makes.
use std::sync::{mpsc, Mutex};
const ZIG: [u8; 64] = [0, 1, 8, 16, 9, 2, 3, 10, 17, 24, 32, 25, 18, 11, 4, 5, 12, 19, 26, 33, 40, 48, 41, 34, 27, 20, 13, 6, 7, 14, 21, 28, 35, 42, 49, 56, 57, 50, 43, 36, 29, 22, 15, 23, 30, 37, 44, 51, 58, 59, 52, 45, 38, 31, 39, 46, 53, 60, 61, 54, 47, 55, 62, 63];
/// A code book. `fast` answers codes of up to 10 bits at once: length << 8 | symbol.
struct Book { fast: [u16; 1024], last: [i32; 17], off: [i32; 17], val: Vec<u8> }
impl Book {
    fn new(n: &[u8], val: &[u8]) -> Option<Book> {
        let mut h = Book { fast: [0; 1024], last: [-1; 17], off: [0; 17], val: val.to_vec() }; let (mut code, mut k) = (0i32, 0i32);
        for l in 1..=16usize { h.off[l] = k - code; for _ in 0..n[l - 1] { if l <= 10 { let c = (code as usize) << (10 - l); h.fast.get_mut(c..c + (1 << (10 - l)))?.fill((l as u16) << 8 | val[k as usize] as u16); } code += 1; k += 1; } if n[l - 1] > 0 { h.last[l] = code - 1; } code <<= 1; }
        Some(h)
    }
}
struct Bits<'a> { d: &'a [u8], i: usize, v: u64, n: u32 }
impl Bits<'_> {
    fn fill(&mut self) { while self.n <= 56 { let b = match self.d.get(self.i) { Some(0xFF) if self.d.get(self.i + 1) == Some(&0) => { self.i += 2; 0xFF } Some(0xFF) | None => 0, Some(b) => { self.i += 1; *b } }; self.v = self.v << 8 | b as u64; self.n += 8; } }
    fn peek(&self, k: u32) -> u32 { (self.v >> (self.n - k)) as u32 & ((1 << k) - 1) }
    fn symbol(&mut self, h: &Book) -> Option<u8> {
        if self.n < 32 { self.fill(); } let f = h.fast[self.peek(10) as usize]; if f != 0 { self.n -= f as u32 >> 8; return Some(f as u8); }
        let c = self.peek(16) as i32; for l in 11..=16 { let c = c >> (16 - l); if c <= h.last[l] { self.n -= l as u32; return h.val.get((c + h.off[l]) as usize).copied(); } } None
    }
    fn value(&mut self, s: u32) -> i32 { if s == 0 { return 0; } let r = self.peek(s) as i32; self.n -= s; if r < 1 << (s - 1) { r - (1 << s) + 1 } else { r } }
}
/// One direction of the inverse cosine transform, eight lanes side by side.
fn pass(m: &mut [[i32; 8]; 8], round: i32, shift: i32) {
    const fn f(x: f64) -> i32 { (x * 4096.0 + if x < 0.0 { -0.5 } else { 0.5 }) as i32 }
    const K: [i32; 12] = [f(0.5411961), f(-1.847759065), f(0.765366865), f(1.175875602), f(0.298631336), f(2.053119869), f(3.072711026), f(1.501321110), f(-0.899976223), f(-2.562915447), f(-1.961570560), f(-0.390180644)];
    for c in 0..8 {
        let s = [m[0][c], m[1][c], m[2][c], m[3][c], m[4][c], m[5][c], m[6][c], m[7][c]]; let p = (s[2] + s[6]) * K[0]; let (e2, e3) = (p + s[6] * K[1], p + s[2] * K[2]); let (e0, e1) = ((s[0] + s[4]) * 4096 + round, (s[0] - s[4]) * 4096 + round); let x = [e0 + e3, e1 + e2, e1 - e2, e0 - e3];
        let (a, b, d, e) = (s[7], s[5], s[3], s[1]); let (p3, p4) = (a + d, b + e); let p5 = (p3 + p4) * K[3]; let (p1, p2, p3, p4) = (p5 + (a + e) * K[8], p5 + (b + d) * K[9], p3 * K[10], p4 * K[11]); let t = [e * K[7] + p1 + p4, d * K[6] + p2 + p3, b * K[5] + p2 + p4, a * K[4] + p1 + p3];
        for i in 0..4 { m[i][c] = (x[i] + t[i]) >> shift; m[7 - i][c] = (x[i] - t[i]) >> shift; }
    }
}
fn turn(m: &[[i32; 8]; 8]) -> [[i32; 8]; 8] { std::array::from_fn(|r| std::array::from_fn(|c| m[c][r])) }
fn block(q: &[i16], flat: bool, out: &mut [u8], stride: usize) {
    if flat { let v = (((q[0] as i32 + 4) >> 3) + 128).clamp(0, 255) as u8; for r in 0..8 { out[r * stride..r * stride + 8].fill(v); } return; }
    let mut m: [[i32; 8]; 8] = std::array::from_fn(|r| std::array::from_fn(|c| q[r * 8 + c] as i32)); pass(&mut m, 512, 10); let mut m = turn(&m); pass(&mut m, 65536 + (128 << 17), 17); let m = turn(&m);
    for r in 0..8 { for c in 0..8 { out[r * stride + c] = m[r][c].clamp(0, 255) as u8; } }
}
/// Draws a picture into `out`, rows of `stride`, at most `room` of them, and tells its size. The bits are read here, the rest is spread over the processors.
pub fn draw(d: &[u8], out: &mut [u32], stride: usize, room: usize) -> Option<(usize, usize)> {
    let (mut q, mut books) = ([[1i32; 64]; 4], [None, None, None, None, None, None, None, None]); let (mut w, mut h, mut every) = (0, 0, 0); let mut parts: Vec<[usize; 6]> = vec![]; // id, across, down, table, dc, ac
    let mut i = 2; if d.get(..2)? != [0xFF, 0xD8] { return None; }
    loop {
        while *d.get(i)? != 0xFF { i += 1; } while *d.get(i)? == 0xFF { i += 1; } let k = d[i]; i += 1; let n = (*d.get(i)? as usize) << 8 | *d.get(i + 1)? as usize; let s = d.get(i + 2..i + n)?; i += n;
        match k {
            0xDB => { let mut s = s; while s.len() >= 65 { if s[0] > 3 { return None; } for z in 0..64 { q[s[0] as usize][ZIG[z] as usize] = s[1 + z] as i32; } s = &s[65..]; } }
            0xC4 => { let mut s = s; while s.len() >= 17 { let n: usize = s[1..17].iter().map(|b| *b as usize).sum(); let at = (s[0] >> 4) as usize * 4 + (s[0] & 15) as usize; *books.get_mut(at)? = Some(Book::new(&s[1..17], s.get(17..17 + n)?)?); s = &s[17 + n..]; } }
            0xC0 | 0xC1 => { if s.len() < 6 || s[0] != 8 { return None; } h = (s[1] as usize) << 8 | s[2] as usize; w = (s[3] as usize) << 8 | s[4] as usize; parts = s[6..].chunks_exact(3).take(s[5] as usize).map(|c| [c[0] as usize, (c[1] >> 4) as usize, (c[1] & 15) as usize, c[2] as usize & 3, 0, 0]).collect(); }
            0xC2..=0xCF => return None, 0xDD => every = (s[0] as usize) << 8 | *s.get(1)? as usize,
            0xDA => { for c in s.get(1..)?.chunks_exact(2).take(s[0] as usize) { let p = parts.iter_mut().find(|p| p[0] == c[0] as usize)?; p[4] = (c[1] >> 4) as usize; p[5] = 4 + (c[1] & 15) as usize; } break; } _ => {}
        }
    }
    if w == 0 || h == 0 || w > stride || h > room || out.len() < stride * h || !matches!(parts.len(), 1 | 3) || parts.iter().any(|p| p[4] > 3 || p[5] > 7 || books[p[4]].is_none() || books[p[5]].is_none()) { return None; }
    if parts.len() == 1 { parts[0][1] = 1; parts[0][2] = 1; } let (ax, ay) = (parts[0][1], parts[0][2]); if !matches!((ax, ay), (1 | 2, 1 | 2)) || parts[1..].iter().any(|p| (p[1], p[2]) != (1, 1)) { return None; }
    let (across, each) = (w.div_ceil(8 * ax), ax * ay + parts.len() - 1); let (send, jobs) = mpsc::sync_channel::<(Vec<i16>, Vec<bool>, &mut [u32])>(6); let jobs = Mutex::new(jobs);
    std::thread::scope(|t| {
        for _ in 0..3 { t.spawn(|| { let (yw, cw) = (across * 8 * ax, across * 8); let (mut ys, mut cs) = (vec![0u8; yw * 8 * ay], [vec![128u8; cw * 8], vec![128u8; cw * 8]]); let mut wide = [vec![128u8; yw], vec![128u8; yw]];
            loop { let Ok((co, flat, rows)) = jobs.lock().unwrap().recv() else { return };
                for (b, q) in co.chunks_exact(64).enumerate() { let (m, k) = (b / each, b % each); if k < ax * ay { block(q, flat[b], &mut ys[k / ax * 8 * yw + (m * ax + k % ax) * 8..], yw); } else { block(q, flat[b], &mut cs[k - ax * ay][m * 8..], cw); } }
                for (r, row) in rows.chunks_mut(stride).enumerate() {
                    for (to, from) in wide.iter_mut().zip(&cs) { let from = &from[r / ay * cw..][..cw]; if ax == 1 { to.copy_from_slice(from); } else { for (p, v) in to.chunks_exact_mut(2).zip(from) { p.fill(*v); } } }
                    for (((o, y), b), r) in row[..w].iter_mut().zip(&ys[r * yw..]).zip(&wide[0]).zip(&wide[1]) { let (y, b, r) = (*y as i32, *b as i32 - 128, *r as i32 - 128); let v = |x: i32| x.clamp(0, 255) as u32; *o = v(y + ((91881 * r + 32768) >> 16)) << 16 | v(y - ((22554 * b + 46802 * r + 32768) >> 16)) << 8 | v(y + ((116130 * b + 32768) >> 16)); }
                } } }); }
        let mut b = Bits { d, i, v: 0, n: 0 }; let mut dc = [0i32; 3]; let mut done = 0;
        for rows in out[..stride * h].chunks_mut(stride * 8 * ay) {
            let (mut co, mut flat) = (vec![0i16; across * each * 64], vec![true; across * each]);
            for m in 0..across {
                if every > 0 && done > 0 && done % every == 0 { (b.v, b.n) = (0, 0); while !(*d.get(b.i)? == 0xFF && matches!(*d.get(b.i + 1)?, 0xD0..=0xD7)) { b.i += 1; } b.i += 2; dc = [0; 3]; } done += 1;
                for k in 0..each { let c = (k + 1).saturating_sub(ax * ay); let p = &parts[c]; let (q, at) = (&q[p[3]], (m * each + k) * 64); let co = &mut co[at..at + 64];
                    let s = b.symbol(books[p[4]].as_ref()?)? as u32; if s > 15 { return None; } dc[c] += b.value(s); co[0] = (dc[c] * q[0]) as i16; let ac = books[p[5]].as_ref()?; let mut z = 1;
                    while z < 64 { let s = b.symbol(ac)?; let (skip, s) = ((s >> 4) as usize, s as u32 & 15); if s == 0 { if skip < 15 { break; } z += 16; continue; } z += skip; if z > 63 { return None; } let n = ZIG[z] as usize; co[n] = (b.value(s) * q[n]) as i16; flat[m * each + k] = false; z += 1; } }
            }
            send.send((co, flat, rows)).ok()?;
        }
        drop(send); Some((w, h))
    })
}
pub fn unbase(s: &[u8]) -> Vec<u8> {
    const T: [u8; 256] = { let a = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"; let mut t = [0u8; 256]; let mut i = 0; while i < 64 { t[a[i] as usize] = i as u8; i += 1; } t };
    let pad = s.iter().rev().take(2).filter(|c| **c == b'=').count(); let mut o = Vec::with_capacity(s.len() / 4 * 3); for c in s.chunks_exact(4) { let v = c.iter().fold(0u32, |v, c| v << 6 | T[*c as usize] as u32); o.extend(&v.to_be_bytes()[1..]); } o.truncate(o.len().saturating_sub(pad)); o
}
#[test]
fn pictures_come_out_as_they_went_in() {
    assert_eq!(unbase(b"QXN0cmlk"), b"Astrid"); assert_eq!(unbase(b"QXN0cmk="), b"Astri");
    // testpage.jpg is a picture as the engine makes them; testpage.rgb is the same, decoded by another program, every 97th pixel
    let (d, want) = (include_bytes!("../testpage.jpg"), include_bytes!("../testpage.rgb")); let mut out = vec![0u32; 1080 * 700]; let t = std::time::Instant::now(); let (w, h) = draw(d, &mut out, 1080, 700).unwrap(); println!("{} x {} in {:?}", w, h, t.elapsed());
    let mut off = 0u64; for (i, p) in want.chunks_exact(3).enumerate() { let at = i * 97; let v = out[at / w * 1080 + at % w].to_be_bytes(); off += (0..3).map(|k| (v[k + 1] as i32 - p[k] as i32).unsigned_abs() as u64).sum::<u64>(); }
    assert!(off / want.len() as u64 <= 1, "mean difference {}", off as f32 / want.len() as f32);
    for n in [0, 1, 2, 30, 200, 700, d.len() / 2] { let _ = draw(&d[..n], &mut out, 1080, 700); } let mut bad = d.to_vec(); for i in (3..bad.len()).step_by(41) { bad[i] ^= 0x5A; } let _ = draw(&bad, &mut out, 1080, 700); assert!(draw(d, &mut out, 1080, 100).is_none()); // broken ones are refused, never fatal
}
