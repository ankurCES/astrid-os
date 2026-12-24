//! Reads one QR code from a grey picture, at any turn, of every size and level of error correction.
//! What a code says comes from strangers: it is handed back as text and nothing here acts on it.
//! Left out: mirrored codes, Kanji, and texts spread over several codes.
type P = (f32, f32);
struct Pic<'a> { g: &'a [u8], w: usize, h: usize, sum: Vec<u32> }
impl Pic<'_> {
    /// How bright it is around a place. Dark and light are judged against this, so a shadow across the code does not matter.
    fn around(&self, x: usize, y: usize, r: usize) -> f32 { let (x0, y0, x1, y1) = (x.saturating_sub(r), y.saturating_sub(r), (x + r + 1).min(self.w), (y + r + 1).min(self.h)); let s = |x: usize, y: usize| self.sum[y * (self.w + 1) + x]; (s(x1, y1) + s(x0, y0) - s(x1, y0) - s(x0, y1)) as f32 / ((x1 - x0) * (y1 - y0)) as f32 }
    fn at(&self, (x, y): P) -> f32 { let (x, y) = ((x - 0.5).clamp(0.0, self.w as f32 - 1.001), (y - 0.5).clamp(0.0, self.h as f32 - 1.001)); let (i, j) = (x as usize, y as usize); let (a, b) = (x - i as f32, y - j as f32); let p = |i: usize, j: usize| self.g[j * self.w + i] as f32; (p(i, j) * (1.0 - a) + p(i + 1, j) * a) * (1.0 - b) + (p(i, j + 1) * (1.0 - a) + p(i + 1, j + 1) * a) * b }
}
fn far(a: P, b: P) -> f32 { (a.0 - b.0).hypot(a.1 - b.1) }

pub fn read(g: &[u8], w: usize, h: usize) -> Option<String> {
    if w < 21 || h < 21 || g.len() < w * h { return None; }
    let mut sum = vec![0u32; (w + 1) * (h + 1)]; for y in 0..h { let mut row = 0; for x in 0..w { row += g[y * w + x] as u32; sum[(y + 1) * (w + 1) + x + 1] = sum[y * (w + 1) + x + 1] + row; } } let p = Pic { g, w, h, sum };
    let ink: Vec<bool> = (0..w * h).map(|i| (g[i] as f32) < p.around(i % w, i / w, w / 8) * 0.96 - 1.0).collect(); let dots = corners(&ink, w, h);
    // three corners make a code when they form a right angle with two equal sides
    let mut sets: Vec<(f32, [P; 3])> = vec![]; for i in 0..dots.len() { for j in 0..i { for k in 0..j { let d = [dots[i], dots[j], dots[k]]; let s = d.map(|d| d.1); let (lo, hi) = (s[0].min(s[1]).min(s[2]), s[0].max(s[1]).max(s[2])); if hi > lo * 1.7 { continue; }
        let t = (0..3).max_by(|a, b| { let o = |t: usize| far(d[(t + 1) % 3].0, d[(t + 2) % 3].0); o(*a).total_cmp(&o(*b)) }).unwrap(); let (a, mut b, mut c) = (d[t].0, d[(t + 1) % 3].0, d[(t + 2) % 3].0); if (b.0 - a.0) * (c.1 - a.1) < (b.1 - a.1) * (c.0 - a.0) { (b, c) = (c, b); }
        let (u, v, x) = (far(a, b), far(a, c), far(b, c)); if u.min(v) < lo * 1.2 { continue; } let bad = (u / v).ln().abs() + (x * x / (u * u + v * v)).ln().abs() + (hi / lo).ln() * 0.5; if bad < 0.9 { sets.push((bad, [a, b, c])); } } } }
    sets.sort_by(|a, b| a.0.total_cmp(&b.0)); sets.iter().take(24).find_map(|s| code(&p, &ink, s.1))
}
/// The middles of the three big squares: dark, light, dark, light, dark as 1:1:3:1:1 along any line through them. With how wide each looks.
fn corners(ink: &[bool], w: usize, h: usize) -> Vec<(P, f32)> {
    let fits = |r: &[usize; 5]| { let t: usize = r.iter().sum(); let m = t as f32 / 7.0; t >= 10 && (r[2] as f32 - 3.0 * m).abs() < 1.5 * m && [0, 1, 3, 4].iter().all(|i| (r[*i] as f32 - m).abs() < 0.75 * m + 0.5) };
    // the same five runs, measured outwards from a point; `n` pixels to the edge on each side
    let cross = |i: usize, step: usize, back: usize, ahead: usize| -> Option<(f32, f32)> { let mut r = [0usize; 5]; let (mut a, mut b) = (0, 0); for (k, want) in [(2, true), (1, false), (0, true)] { while a <= back && ink[i - a * step] == want { r[k] += 1; a += 1; } } let (left, mid) = (a, r[2]); for (k, want) in [(2, true), (3, false), (4, true)] { while b < ahead && ink[i + (b + 1) * step] == want { r[k] += 1; b += 1; } } fits(&r).then(|| ((r[2] as f32) / 2.0 - mid as f32 + 1.0, (left + b) as f32)) };
    let mut out: Vec<(P, f32, u32)> = vec![];
    for y in (0..h).step_by(2) { let row = &ink[y * w..(y + 1) * w]; let mut r = [0usize; 5]; for x in 0..=w { if x < w && (x == 0 || row[x] == row[x - 1]) { r[4] += 1; continue; }
        if row[x - 1] && fits(&r) { let cx = x - r[4] - r[3] - r[2] / 2 - 1; if let Some((dy, tall)) = cross(y * w + cx, w, y, h - 1 - y) { let cy = y as f32 + dy; let j = (cy as usize).min(h - 1); if let Some((dx, wide)) = cross(j * w + cx, 1, cx, w - 1 - cx) { if tall < wide * 1.6 && wide < tall * 1.6 { let (c, s) = ((cx as f32 + dx, cy), (tall + wide) / 2.0);
            match out.iter_mut().find(|o| far(o.0, c) < s * 0.35 && o.1 < s * 1.5 && s < o.1 * 1.5) { Some(o) => { let n = o.2 as f32; o.0 = ((o.0 .0 * n + c.0) / (n + 1.0), (o.0 .1 * n + c.1) / (n + 1.0)); o.1 = (o.1 * n + s) / (n + 1.0); o.2 += 1; } None => out.push((c, s, 1)) } } } } }
        r.rotate_left(1); r[4] = 1; } }
    out.sort_by_key(|o| std::cmp::Reverse(o.2)); out.into_iter().take(14).map(|o| (o.0, o.1)).collect()
}
fn code(p: &Pic, ink: &[bool], [a, b, c]: [P; 3]) -> Option<String> {
    // how long one module is, measured across the squares along the sides of the code
    let reach = |from: P, to: P| { let d = far(from, to); let (dx, dy) = ((to.0 - from.0) / d, (to.1 - from.1) / d); let (mut turns, mut was, mut t) = (0, true, 0.0f32); while t < d { let (x, y) = (from.0 + dx * t, from.1 + dy * t); if x < 0.0 || y < 0.0 || x >= p.w as f32 || y >= p.h as f32 { break; } let now = ink[y as usize * p.w + x as usize]; if now != was { turns += 1; was = now; if turns == 3 { return t; } } t += 0.25; } f32::NAN };
    let side = |a: P, b: P| { let back = |a: P, b: P| (2.0 * a.0 - b.0, 2.0 * a.1 - b.1); let v: Vec<f32> = [(a, b), (a, back(a, b)), (b, a), (b, back(b, a))].iter().map(|(f, t)| reach(*f, *t)).filter(|v| v.is_finite()).collect(); far(a, b) * 3.5 * v.len() as f32 / v.iter().sum::<f32>() };
    let n = (side(a, b) + side(a, c)) / 2.0 + 7.0; if !n.is_finite() || !(17.0..190.0).contains(&n) { return None; } let v = ((n - 17.0) / 4.0).round() as i32; let near = if n > 17.0 + 4.0 * v as f32 { 1 } else { -1 };
    [v, v + near, v - near].into_iter().filter(|v| (1..=40).contains(v)).find_map(|v| sized(p, v as usize, a, b, c))
}
fn sized(p: &Pic, v: usize, a: P, b: P, c: P) -> Option<String> {
    let n = 17 + 4 * v; let k = n as f32 - 7.0; let (ux, uy) = (((b.0 - a.0) / k, (b.1 - a.1) / k), ((c.0 - a.0) / k, (c.1 - a.1) / k)); let flat = |x: f32, y: f32| (a.0 + ux.0 * (x - 3.5) + uy.0 * (y - 3.5), a.1 + ux.1 * (x - 3.5) + uy.1 * (y - 3.5));
    // the small square near the fourth corner says how the picture leans
    let mut last = (k + 3.5, flat(k + 3.5, k + 3.5)); if v > 1 { let q = flat(k + 0.5, k + 0.5); let like = |q: P| { let (mut s, mut d, mut all, mut sq) = (0.0, 0.0, 0.0, 0.0); for i in -2i32..=2 { for j in -2i32..=2 { let g = p.at((q.0 + ux.0 * j as f32 + uy.0 * i as f32, q.1 + ux.1 * j as f32 + uy.1 * i as f32)); all += g; sq += g * g; if i.abs().max(j.abs()) == 1 { s += g; } else { d += g; } } } (s / 8.0 - d / 17.0) / (sq / 25.0 - (all / 25.0) * (all / 25.0)).max(4.0).sqrt() };
        let mut best = (0.0, q); for (r, step) in [((4.0 + n as f32 / 10.0).min(16.0), 0.5), (0.5, 0.125)] { let (q, m) = (best.1, (r / step) as i32); for i in -m..=m { for j in -m..=m { let (x, y) = (j as f32 * step, i as f32 * step); let t = (q.0 + ux.0 * x + uy.0 * y, q.1 + ux.1 * x + uy.1 * y); let s = like(t); if s > best.0 { best = (s, t); } } } } if best.0 > 1.3 { last = (k + 0.5, best.1); } } // 2.1 is a perfect one
    let e = k + 3.5; let m = lean([((3.5, 3.5), a), ((e, 3.5), b), ((3.5, e), c), ((last.0, last.0), last.1)])?; let to = |x: f32, y: f32| { let w = m[6] * x + m[7] * y + 1.0; ((m[0] * x + m[1] * y + m[2]) / w, (m[3] * x + m[4] * y + m[5]) / w) };
    let r = (far(a, b) / k * 4.0).max(3.0) as usize; let mut g = vec![0.0f32; n * n]; for y in 0..n { for x in 0..n { let (cx, cy) = (x as f32 + 0.5, y as f32 + 0.5); let q = to(cx, cy); if !(q.0 >= 0.0 && q.1 >= 0.0 && q.0 < p.w as f32 && q.1 < p.h as f32) { return None; } g[y * n + x] = (p.at(q) * 2.0 + p.at(to(cx - 0.2, cy)) + p.at(to(cx + 0.2, cy)) + p.at(to(cx, cy - 0.2)) + p.at(to(cx, cy + 0.2))) / 6.0 - p.around(q.0 as usize, q.1 as usize, r); } }
    // out of focus, a module takes on some of its neighbours; the second try takes that off again
    [0.0f32, 1.2].iter().find_map(|k| { let bit = |y: usize, x: usize| { let v = g[y * n + x]; let mut s = 0.0; for (i, j) in [(y.wrapping_sub(1), x), (y + 1, x), (y, x.wrapping_sub(1)), (y, x + 1)] { s += if i < n && j < n { g[i * n + j] } else { 30.0 }; } v + k * (v - s / 4.0) < 0.0 }; words(v, &bit) })
}
/// The way from places in the code to places in the picture, from four known pairs.
fn lean(q: [(P, P); 4]) -> Option<[f32; 8]> {
    let mut m = [[0.0f64; 9]; 8]; for (i, ((x, y), (u, v))) in q.iter().enumerate() { let (x, y, u, v) = (*x as f64, *y as f64, *u as f64, *v as f64); m[i * 2] = [x, y, 1.0, 0.0, 0.0, 0.0, -x * u, -y * u, u]; m[i * 2 + 1] = [0.0, 0.0, 0.0, x, y, 1.0, -x * v, -y * v, v]; }
    for i in 0..8 { let b = (i..8).max_by(|a, b| m[*a][i].abs().total_cmp(&m[*b][i].abs()))?; m.swap(i, b); if m[i][i].abs() < 1e-9 { return None; } for r in 0..8 { if r != i { let f = m[r][i] / m[i][i]; for c in i..9 { m[r][c] -= f * m[i][c]; } } } } Some(std::array::from_fn(|i| (m[i][8] / m[i][i]) as f32))
}

// ---- from modules to text, as ISO/IEC 18004 sets it out. Rows: L, M, Q, H; one number for each size
const EC: [[u8; 40]; 4] = [[7, 10, 15, 20, 26, 18, 20, 24, 30, 18, 20, 24, 26, 30, 22, 24, 28, 30, 28, 28, 28, 28, 30, 30, 26, 28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30], [10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26, 26, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28], [13, 22, 18, 26, 18, 24, 18, 22, 20, 24, 28, 26, 24, 20, 30, 24, 28, 28, 26, 30, 28, 30, 30, 30, 30, 28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30], [17, 28, 22, 16, 22, 28, 26, 26, 24, 28, 24, 28, 22, 24, 24, 30, 28, 28, 26, 28, 30, 24, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30]];
const BLOCKS: [[u8; 40]; 4] = [[1, 1, 1, 1, 1, 2, 2, 2, 2, 4, 4, 4, 4, 4, 6, 6, 6, 6, 7, 8, 8, 9, 9, 10, 12, 12, 12, 13, 14, 15, 16, 17, 18, 19, 19, 20, 21, 22, 24, 25], [1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16, 17, 17, 18, 20, 21, 23, 25, 26, 28, 29, 31, 33, 35, 37, 38, 40, 43, 45, 47, 49], [1, 1, 2, 2, 4, 4, 6, 6, 8, 8, 8, 10, 12, 16, 12, 17, 16, 18, 21, 20, 23, 23, 25, 27, 29, 34, 34, 35, 38, 40, 43, 45, 48, 51, 53, 56, 59, 62, 65, 68], [1, 1, 2, 4, 4, 4, 5, 6, 8, 8, 11, 11, 16, 16, 18, 16, 19, 21, 25, 25, 25, 34, 30, 32, 35, 37, 40, 42, 45, 48, 51, 54, 57, 60, 63, 66, 70, 74, 77, 81]];
fn words(v: usize, bit: &dyn Fn(usize, usize) -> bool) -> Option<String> {
    let n = 17 + 4 * v; let (mut f1, mut f2) = (0u32, 0u32); for i in 0..15 { let (y, x) = match i { 0..=5 => (i, 8), 6 => (7, 8), 7 => (8, 8), 8 => (8, 7), _ => (8, 14 - i) }; f1 |= (bit(y, x) as u32) << i; let (y, x) = if i < 8 { (8, n - 1 - i) } else { (n - 15 + i, 8) }; f2 |= (bit(y, x) as u32) << i; }
    let (off, f) = (0..32u32).map(|d| { let mut r = d << 10; for i in (10..15).rev() { if r >> i & 1 == 1 { r ^= 0x537 << (i - 10); } } let c = (d << 10 | r) ^ 0x5412; ((c ^ f1).count_ones().min((c ^ f2).count_ones()), d) }).min()?; if off > 3 { return None; } let (level, mask) = ([1, 0, 3, 2][f as usize >> 3], f & 7);
    let marks: Vec<usize> = if v == 1 { vec![] } else { let k = v / 7 + 2; let step = if v == 32 { 26 } else { (v * 4 + k * 2 + 1) / (k * 2 - 2) * 2 }; std::iter::once(6).chain((0..k - 1).rev().map(|i| n - 7 - i * step)).collect() }; let end = n - 7;
    let fixed = |y: usize, x: usize| y == 6 || x == 6 || (y < 9 && (x < 9 || x >= n - 8)) || (y >= n - 8 && x < 9) || (v > 6 && (y < 6 && x >= n - 11 || x < 6 && y >= n - 11)) || marks.iter().any(|&my| y.abs_diff(my) < 3 && marks.iter().any(|&mx| x.abs_diff(mx) < 3 && !(my == 6 && (mx == 6 || mx == end) || my == end && mx == 6)));
    let mut all = vec![]; let (mut acc, mut k) = (0u8, 0); let mut x = n as i32 - 1; let mut up = true; while x > 0 { if x == 6 { x -= 1; } for i in 0..n { let y = if up { n - 1 - i } else { i }; for c in [x as usize, x as usize - 1] { if fixed(y, c) { continue; } let flip = match mask { 0 => (y + c) % 2 == 0, 1 => y % 2 == 0, 2 => c % 3 == 0, 3 => (y + c) % 3 == 0, 4 => (y / 2 + c / 3) % 2 == 0, 5 => y * c % 2 + y * c % 3 == 0, 6 => (y * c % 2 + y * c % 3) % 2 == 0, _ => ((y + c) % 2 + y * c % 3) % 2 == 0 }; acc = acc << 1 | (bit(y, c) ^ flip) as u8; k += 1; if k % 8 == 0 { all.push(acc); } } } up = !up; x -= 2; }
    let (nb, ec) = (BLOCKS[level][v - 1] as usize, EC[level][v - 1] as usize); let (short, long) = (all.len() / nb - ec, all.len() % nb); let mut b: Vec<Vec<u8>> = vec![vec![]; nb]; let mut it = all.into_iter(); for i in 0..=short { for j in 0..nb { if i < short || j >= nb - long { b[j].push(it.next()?); } } } for _ in 0..ec { for b in &mut b { b.push(it.next()?); } }
    let mut d = vec![]; for mut b in b { if !mend(&mut b, ec) { return None; } d.extend(&b[..b.len() - ec]); } text(v, &d)
}
/// Reed-Solomon: puts right up to half as many wrong bytes as there are spare ones. False when there are more.
fn mend(b: &mut [u8], ec: usize) -> bool {
    let (mut exp, mut log) = ([0u8; 512], [0usize; 256]); let mut x = 1u16; for i in 0..255 { exp[i] = x as u8; exp[i + 255] = x as u8; log[x as usize] = i; x <<= 1; if x > 255 { x ^= 0x11d; } } let mul = |a: u8, b: u8| if a == 0 || b == 0 { 0 } else { exp[log[a as usize] + log[b as usize]] }; let inv = |a: u8| exp[255 - log[a as usize]];
    let signs = |b: &[u8]| -> Vec<u8> { (0..ec).map(|i| b.iter().fold(0, |s, v| mul(s, exp[i]) ^ v)).collect() }; let s = signs(b); if s.iter().all(|v| *v == 0) { return true; }
    // Berlekamp-Massey: the shortest rule that explains the signs. Its roots are the places that are wrong
    let (mut c, mut o) = (vec![1u8], vec![1u8]); let (mut l, mut m, mut was) = (0usize, 1usize, 1u8); for i in 0..ec { let d = (0..=l.min(c.len() - 1)).fold(0, |d, j| d ^ mul(c[j], s[i - j])); if d == 0 { m += 1; continue; } let t = c.clone(); let k = mul(d, inv(was)); if c.len() < o.len() + m { c.resize(o.len() + m, 0); } for (j, v) in o.iter().enumerate() { c[j + m] ^= mul(k, *v); } if 2 * l <= i { l = i + 1 - l; o = t; was = d; m = 1; } else { m += 1; } }
    if l * 2 > ec { return false; } let om: Vec<u8> = (0..ec).map(|i| (0..=i.min(c.len() - 1)).fold(0, |v, j| v ^ mul(c[j], s[i - j]))).collect(); let of = |p: &[u8], x: u8| p.iter().rev().fold(0, |v, c| mul(v, x) ^ c); let n = b.len();
    for i in 0..n { let x = exp[(255 - (n - 1 - i) % 255) % 255]; if of(&c, x) != 0 { continue; } let slope = c.iter().enumerate().skip(1).step_by(2).fold(0, |v, (j, k)| v ^ mul(*k, exp[log[x as usize] * (j - 1) % 255])); if slope == 0 { return false; } b[i] ^= mul(mul(of(&om, x), inv(slope)), inv(x)); }
    signs(b).iter().all(|v| *v == 0)
}
fn text(v: usize, d: &[u8]) -> Option<String> {
    let mut at = 0; let mut take = |n: usize| -> Option<usize> { if at + n > d.len() * 8 { return None; } let r = (at..at + n).fold(0, |a, i| a << 1 | (d[i / 8] >> (7 - i % 8) & 1) as usize); at += n; Some(r) }; let size = (v > 9) as usize + (v > 26) as usize; let mut o: Vec<u8> = vec![];
    while let Some(mode) = take(4) { match mode { 0 => break,
        1 => { let mut n = take([10, 12, 14][size])?; while n > 0 { let k = n.min(3); let x = take([0, 4, 7, 10][k])?; o.extend(format!("{:0k$}", x).bytes()); n -= k; } }
        2 => { let abc = b"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:"; let n = take([9, 11, 13][size])?; for _ in 0..n / 2 { let x = take(11)?; o.extend([*abc.get(x / 45)?, abc[x % 45]]); } if n % 2 == 1 { o.push(*abc.get(take(6)?)?); } }
        4 => for _ in 0..take([8, 16, 16][size])? { o.push(take(8)? as u8); }, 7 => { let a = take(8)?; if a >= 0xc0 { take(16)?; } else if a >= 0x80 { take(8)?; } } _ => return None } }
    String::from_utf8(o).ok().filter(|s| !s.is_empty())
}
