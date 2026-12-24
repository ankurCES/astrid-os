// Canvas, fonts and shapes. Software rendering into a 1080x2220 RGB buffer.
use std::sync::OnceLock;
pub const W: usize = 1080; pub const H: usize = 2220;
pub const VOID: u32 = 0; pub const SLAB: u32 = 0x161618; pub const LINE: u32 = 0x2A2A2E; pub const FOG: u32 = 0x8E8E96; pub const MIST: u32 = 0xC4C4C8; pub const PAPER: u32 = 0xF2F2F3; // Astrid's own greys, on true black for this screen
pub const STEEL: u32 = 0x99A1B3; // the hexagon of the mark: machines, data, work in progress
pub const SIGNAL: u32 = 0xD8B56A; // the gold core of the mark: Astrid, and what needs you. Nothing else is gold
pub const GLASS: u32 = 0x0C0D10; pub const EDGE: u32 = 0x4C4F59; // panes of the display, and their rims
pub const FLARE: u32 = 0xF0A23A; pub const BREACH: u32 = 0xF0686C;

struct Glyph { ch: u32, adv: i16, ox: i16, oy: i16, w: i16, h: i16, off: usize }
pub struct Font { pub size: i32, glyphs: Vec<Glyph> }
pub struct Fonts { pub clock: Font, pub h1: Font, pub h2: Font, pub body: Font, pub bold: Font, pub small: Font, pub mono: Font, pub icon: Font, pub icon_s: Font, pub icon_xs: Font, data: &'static [u8], names: Vec<(&'static str, char)> }
pub fn f() -> &'static Fonts {
    static F: OnceLock<Fonts> = OnceLock::new();
    F.get_or_init(|| {
        let b: &'static [u8] = include_bytes!("fonts/ui.bin");
        let mut i = 0; let mut u16_ = || { i += 2; u16::from_le_bytes([b[i - 2], b[i - 1]]) };
        let n = u16_(); let mut fonts = Vec::new();
        for _ in 0..n {
            let size = u16_() as i32; let count = u16_();
            let glyphs = (0..count).map(|_| {
                let ch = u16_() as u32 | (u16_() as u32) << 16;
                let (adv, ox, oy, w, h) = (u16_() as i16, u16_() as i16, u16_() as i16, u16_() as i16, u16_() as i16);
                Glyph { ch, adv, ox, oy, w, h, off: u16_() as usize | (u16_() as usize) << 16 }
            }).collect();
            fonts.push(Font { size, glyphs });
        }
        let mut it = fonts.into_iter(); let mut nx = || it.next().unwrap();
        let names = include_str!("fonts/icons.txt").lines().filter_map(|l| l.split_once(' ')).filter_map(|(n, h)| Some((n, char::from_u32(u32::from_str_radix(h, 16).ok()?)?))).collect();
        Fonts { clock: nx(), h1: nx(), h2: nx(), body: nx(), bold: nx(), small: nx(), mono: nx(), icon: nx(), icon_s: nx(), icon_xs: nx(), data: &b[i..], names }
    })
}
impl Font {
    fn glyph(&self, c: char) -> Option<&Glyph> {
        let c = match c { '\u{a0}' | '\u{202f}' | '\u{2009}' => ' ', '\u{2011}' => '-', '\u{2032}' => '\'', '\u{2033}' => '"', '●' => '•', c => c } as u32;
        self.glyphs.binary_search_by_key(&c, |g| g.ch).ok().map(|i| &self.glyphs[i])
    }
    // characters the fonts lack (emoji mostly) take no space and draw nothing
    /// The same text with a grey block for every run of letters this font cannot draw, so that nothing goes missing unseen.
    pub fn seen(&self, s: &str) -> String { let mut o = String::new(); for c in s.chars() { if c == '\n' || self.glyph(c).is_some() { o.push(c); } else if !o.ends_with('▒') && !matches!(c as u32, 0x200b..=0x200f | 0xfe00..=0xfe0f | 0x300..=0x36f | 0x1f3fb..=0x1f3ff) { o.push('▒'); } } o }
    pub fn width(&self, s: &str) -> i32 { s.chars().filter_map(|c| self.glyph(c)).map(|g| g.adv as i32).sum() }
    pub fn fit(&self, s: &str, maxw: i32) -> String {
        if self.width(s) <= maxw { return s.to_string(); }
        let mut out = String::new(); let mut w = self.width("…");
        for c in s.chars() { w += self.glyph(c).map(|g| g.adv as i32).unwrap_or(0); if w > maxw { break; } out.push(c); }
        out.trim_end().to_string() + "…"
    }
    pub fn wrap(&self, s: &str, maxw: i32) -> Vec<String> {
        let mut lines = Vec::new();
        for para in s.split('\n') {
            let mut cur = String::new();
            for word in para.split_whitespace() {
                let mut word = word.to_string();
                if !cur.is_empty() && self.width(&cur) + self.width(" ") + self.width(&word) > maxw { lines.push(std::mem::take(&mut cur)); }
                while self.width(&word) > maxw { // a URL or path longer than the line
                    let mut n = word.chars().count(); while n > 1 && self.width(&word.chars().take(n).collect::<String>()) > maxw { n -= 1; }
                    lines.push(word.chars().take(n).collect()); word = word.chars().skip(n).collect();
                }
                if !cur.is_empty() { cur.push(' '); } cur.push_str(&word);
            }
            lines.push(cur);
        }
        lines
    }
}

pub struct Canvas { pub buf: Vec<u32>, pub y0: i32, pub y1: i32 } // drawing is clipped to rows y0..y1
pub fn mix(p: u32, c: u32, a: u32) -> u32 { // a: 0..=256
    let b = 256 - a;
    let rb = ((p & 0xFF00FF) * b + (c & 0xFF00FF) * a) >> 8 & 0xFF00FF; let g = ((p & 0xFF00) * b + (c & 0xFF00) * a) >> 8 & 0xFF00; rb | g
}
/// The processor speeds up at once when this thread has work, instead of after it has been late a few times. Threads started from here do not inherit it.
pub fn hurry() { #[cfg(target_os = "linux")] { extern "C" { fn syscall(n: i64, ...) -> i64; } let a: [u32; 14] = [56, 0, 0x39, 0, 0, 0, 0, 0, 0, 0, 0, 0, 640, 1024]; unsafe { syscall(274, 0i64, a.as_ptr(), 0i64); } } }
/// Does one job after another, on four cores at once, until `job` says there is none left.
pub fn spread(job: impl Fn() -> bool + Sync) { std::thread::scope(|t| { for _ in 0..3 { t.spawn(|| { hurry(); while job() {} }); } while job() {} }); }
impl Canvas {
    pub fn new() -> Canvas { Canvas { buf: vec![0; W * H], y0: 0, y1: H as i32 } }
    #[inline] pub fn blend(&mut self, x: i32, y: i32, c: u32, a: u32) { if x >= 0 && x < W as i32 && y >= self.y0 && y < self.y1 { let i = y as usize * W + x as usize; self.buf[i] = mix(self.buf[i], c, a.min(256)); } }
    pub fn rect(&mut self, x: i32, y: i32, w: i32, h: i32, c: u32) {
        let (x0, x1) = (x.clamp(0, W as i32) as usize, (x + w).clamp(0, W as i32) as usize); if x1 <= x0 { return; }
        for yy in y.max(self.y0)..(y + h).min(self.y1) { self.buf[yy as usize * W + x0..yy as usize * W + x1].fill(c); }
    }
    pub fn shade(&mut self, x: i32, y: i32, w: i32, h: i32, a: u32) { for r in y..y + h { for c in x..x + w { self.blend(c, r, VOID, a); } } }
    pub fn dim(&mut self, y0: i32, y1: i32, a: u32) { for p in &mut self.buf[y0.max(0) as usize * W..y1.min(H as i32) as usize * W] { *p = mix(*p, VOID, a); } }
    /// Rows between two slanting edges, smooth at both.
    fn between(&mut self, y: i32, h: i32, c: u32, e: impl Fn(f32) -> (f32, f32)) { for i in 0..h { let (l, r) = e(i as f32 + 0.5); let (a, b) = (l.ceil() as i32, r.floor() as i32); self.rect(a, y + i, b - a, 1, c); self.blend(a - 1, y + i, c, ((a as f32 - l) * 256.0) as u32); self.blend(b, y + i, c, ((r - b as f32) * 256.0) as u32); } }
    /// The hexagon of the mark, as wide as it has to be: everything you press, and every machine.
    pub fn hexa(&mut self, x: i32, y: i32, w: i32, h: i32, rim: u32, fill: u32) { for (d, c) in [(0, rim), (2, fill)] { let (hh, x, w) = ((h - 2 * d) as f32, x as f32 + d as f32 * 1.15, w as f32 - d as f32 * 2.3); if d == 0 || rim != fill { self.between(y + d, h - 2 * d, c, |t| { let s = (t * 2.0 / hh - 1.0).abs() * hh * 0.2887; (x + s, x + w - s) }); } } }
    pub fn hex(&mut self, cx: i32, cy: i32, r: i32, rim: u32, fill: u32) { let h = r * 173 / 100; self.hexa(cx - r, cy - h / 2, 2 * r, h, rim, fill); }
    /// The core of the mark: whatever points at something.
    pub fn gem(&mut self, cx: i32, cy: i32, r: i32, c: u32) { self.between(cy - r, 2 * r, c, |t| { let s = r as f32 - (t - r as f32).abs(); (cx as f32 - s, cx as f32 + s) }); }
    /// A pane with its corners cut off.
    pub fn plate(&mut self, x: i32, y: i32, w: i32, h: i32, cut: i32, c: u32) { self.between(y, h, c, |t| { let s = (cut as f32 - t).max(t - (h - cut) as f32).max(0.0); (x as f32 + s, (x + w) as f32 - s) }); }
    /// Four corners round what the system has its eye on.
    pub fn lock(&mut self, x: i32, y: i32, w: i32, h: i32, l: i32, c: u32) { for (a, b) in [(y, y), (y + h - 3, y + h - l)] { for (p, q) in [(x, x), (x + w - l, x + w - 3)] { self.rect(p, a, l, 3, c); self.rect(q, b, 3, l, c); } } }
    /// A filled box with round corners.
    pub fn round(&mut self, x: i32, y: i32, w: i32, h: i32, r: i32, c: u32) {
        let r = r.min(w / 2).min(h / 2); self.rect(x, y + r, w, h - 2 * r, c);
        for i in 0..r { let d = r as f32 - i as f32 - 0.5; let e = r as f32 - ((r * r) as f32 - d * d).max(0.0).sqrt(); let k = e as i32; let a = ((1.0 - e.fract()) * 256.0) as u32; for yy in [y + i, y + h - 1 - i] { self.rect(x + k + 1, yy, w - 2 * k - 2, 1, c); self.blend(x + k, yy, c, a); self.blend(x + w - 1 - k, yy, c, a); } }
    }
    /// A soft light: bright in the middle, gone at `r`. Large ones are drawn by several cores.
    pub fn glow(&mut self, cx: i32, cy: i32, r: i32, c: u32, k: f32) {
        let r = r.max(1); let q = 1.0 / (r * r) as f32; let (y0, y1) = ((cy - r).max(self.y0).max(0), (cy + r + 1).min(self.y1).min(H as i32)); if y0 >= y1 || k <= 0.0 { return; } let edge = (1.0 - 1.0 / (k * 256.0).sqrt()).max(0.0) * (r * r) as f32; // past this it adds nothing
        let row = |y: usize, line: &mut [u32]| { let dy = y as i32 - cy; let w = edge - (dy * dy) as f32; if w <= 0.0 { return; } let w = w.sqrt() as i32; let (a, b) = ((cx - w).max(0), (cx + w + 1).min(W as i32)); if a >= b { return; } let (x0, y2) = ((a - cx) as f32, (dy * dy) as f32);
            for (i, p) in line[a as usize..b as usize].iter_mut().enumerate() { let dx = x0 + i as i32 as f32; let d = 1.0 - (dx * dx + y2) * q; *p = mix(*p, c, ((d * d * k * 256.0) as i32 as u32).min(256)); } };
        let part = &mut self.buf[y0 as usize * W..y1 as usize * W]; if r < 140 { for (i, l) in part.chunks_exact_mut(W).enumerate() { row(y0 as usize + i, l); } return; }
        let jobs = std::sync::Mutex::new(part.chunks_mut(W * 24).enumerate()); spread(|| { let j = jobs.lock().unwrap().next(); j.map(|(n, l)| for (i, l) in l.chunks_exact_mut(W).enumerate() { row(y0 as usize + n * 24 + i, l); }).is_some() });
    }
    /// Astrid's mark: a ring for the person, a hexagon for the machine, and the gold core where they meet. While she works, `spark` (0 to 1) carries the light round both.
    pub fn mark(&mut self, cx: i32, cy: i32, size: i32, spark: Option<f32>) {
        let k = 100.0 / size as f32; let (w, core) = if size < 110 { (5.0, 11.5) } else { (3.5, 9.0) }; const HEX: [(f32, f32); 7] = [(50.0, 50.0), (61.0, 30.9), (83.0, 30.9), (94.0, 50.0), (83.0, 69.1), (61.0, 69.1), (50.0, 50.0)];
        let lit = spark.map(|t| { let t = t.rem_euclid(1.0) * 2.0; if t < 1.0 { let a = t * std::f32::consts::TAU; (30.0 + 20.0 * a.cos(), 50.0 - 20.0 * a.sin()) } else { let t = (t - 1.0) * 6.0; let i = (t as usize).min(5); let f = t - i as f32; (HEX[i].0 + (HEX[i + 1].0 - HEX[i].0) * f, HEX[i].1 + (HEX[i + 1].1 - HEX[i].1) * f) } });
        static KEPT: std::sync::Mutex<Vec<(i32, Vec<(i16, i16, u32, u16)>)>> = std::sync::Mutex::new(vec![]); let mut kept = KEPT.lock().unwrap(); // at rest it is the same every time
        if spark.is_none() { if let Some((_, v)) = kept.iter().find(|k| k.0 == size) { for &(x, y, c, a) in v { self.blend(cx + x as i32, cy + y as i32, c, a as u32); } return; } } let mut v = vec![]; let mut dot = |u: &mut Canvas, x: i32, y: i32, c: u32, a: u32| { u.blend(cx + x, cy + y, c, a); if a > 0 { v.push((x as i16, y as i16, c, a as u16)); } };
        for py in -(size * 3 / 10)..=size * 3 / 10 { for px in -size / 2..=size / 2 { let (x, y) = (px as f32 * k + 52.0, py as f32 * k + 50.0); let cov = |d: f32| (d / k + 0.5).clamp(0.0, 1.0);
            let ring = cov(w - ((x - 30.0).hypot(y - 50.0) - 20.0).abs()); let hex = cov(w - (0..6).map(|i| { let (a, b) = (HEX[i], HEX[i + 1]); let (dx, dy) = (b.0 - a.0, b.1 - a.1); let t = (((x - a.0) * dx + (y - a.1) * dy) / (dx * dx + dy * dy)).clamp(0.0, 1.0); (x - a.0 - dx * t).hypot(y - a.1 - dy * t) }).fold(f32::MAX, f32::min)); let gem = cov((core - (x - 50.0).abs() - (y - 50.0).abs()) * 0.7);
            let warm = lit.map_or(0.0, |l| (-((x - l.0).powi(2) + (y - l.1).powi(2)) / 90.0).exp()); let tone = |a: u32, b: u32, t: f32| mix(mix(a, b, (t.clamp(0.0, 1.0) * 256.0) as u32), SIGNAL, (warm * 256.0) as u32); 
            if hex > 0.0 { dot(self, px, py, tone(0x5F6779, STEEL, (x - 52.0 + 68.0 - y) / 76.0), (hex * 256.0) as u32); } if ring > 0.0 { dot(self, px, py, tone(0xB9C0CE, 0xEEF0F4, (x - 12.0 + 68.0 - y) / 72.0), (ring * 256.0) as u32); } if gem > 0.0 { dot(self, px, py, SIGNAL, (gem * 256.0) as u32); } } }
        if spark.is_none() { kept.push((size, v)); }
    }
    /// A convex shape, shaded from its top row to its bottom row.
    pub fn poly(&mut self, p: &[(f32, f32)], top: u32, bot: u32) {
        let (lo, hi) = p.iter().fold((f32::MAX, f32::MIN), |a, q| (a.0.min(q.1), a.1.max(q.1))); let span = (hi - lo).max(1.0);
        for y in (lo.ceil().max(self.y0 as f32) as i32)..=(hi.floor().min(self.y1 as f32 - 1.0) as i32) { let yf = y as f32; let (mut a, mut b) = (f32::MAX, f32::MIN);
            for i in 0..p.len() { let (q, r) = (p[i], p[(i + 1) % p.len()]); if (q.1 <= yf) != (r.1 <= yf) { let x = q.0 + (yf - q.1) * (r.0 - q.0) / (r.1 - q.1); a = a.min(x); b = b.max(x); } }
            if b > a { let x = a.round() as i32; self.rect(x, y, (b.round() as i32 - x).max(1), 1, mix(top, bot, ((yf - lo) / span * 256.0) as u32)); } }
    }
    /// Any closed shape in one colour.
    pub fn area(&mut self, p: &[(i32, i32)], c: u32) { let (lo, hi) = p.iter().fold((i32::MAX, i32::MIN), |a, q| (a.0.min(q.1), a.1.max(q.1))); let mut xs = vec![]; for y in lo.max(self.y0)..hi.min(self.y1) { xs.clear(); for i in 0..p.len() { let (a, b) = (p[i], p[(i + 1) % p.len()]); if (a.1 <= y) != (b.1 <= y) { xs.push(a.0 + ((y - a.1) as i64 * (b.0 - a.0) as i64 / (b.1 - a.1) as i64) as i32); } } xs.sort_unstable(); for q in xs.chunks_exact(2) { self.rect(q[0], y, q[1] - q[0], 1, c); } } }
    pub fn line(&mut self, xa: i32, ya: i32, xb: i32, yb: i32, t: f32, c: u32) {
        let (dx, dy) = ((xb - xa) as f32, (yb - ya) as f32); let steep = dy.abs() > dx.abs();
        let (a0, b0, a1, da, db) = if steep { (ya, xa, yb, dy, dx) } else { (xa, ya, xb, dx, dy) };
        if da == 0.0 { return; }
        let k = db / da; let cosv = 1.0 / (1.0 + k * k).sqrt(); let half = t / 2.0; let r = (half / cosv + 1.0).ceil() as i32;
        for a in a0.min(a1)..=a0.max(a1) {
            let m = b0 as f32 + (a - a0) as f32 * k;
            for b in m.round() as i32 - r..=m.round() as i32 + r {
                let cov = (half + 0.5 - (b as f32 - m).abs() * cosv).clamp(0.0, 1.0);
                if cov > 0.0 { let (x, y) = if steep { (b, a) } else { (a, b) }; self.blend(x, y, c, (cov * 256.0) as u32); }
            }
        }
    }
    pub fn disc(&mut self, cx: i32, cy: i32, r: i32, c: u32) { if r < 8 { return self.arc(cx, cy, r, r + 1, 1.0, c); } let k = r - 2; for dy in -k..=k { let w = ((k * k - dy * dy) as f32).sqrt() as i32; self.rect(cx - w, cy + dy, 2 * w + 1, 1, c); } self.arc(cx, cy, r, 5, 1.0, c); }
    /// Ring of thickness `t`, drawn clockwise from the top for `part` of the circle.
    pub fn arc(&mut self, cx: i32, cy: i32, r: i32, t: i32, part: f32, c: u32) {
        let (o, i) = (r + 1, (r - t - 1).max(0)); // only the ring itself is looked at, not the empty middle
        for dy in (-o).max(self.y0 - cy)..=o.min(self.y1 - 1 - cy) { let w = ((o * o - dy * dy) as f32).sqrt().ceil() as i32; let h = if dy.abs() < i { ((i * i - dy * dy) as f32).sqrt() as i32 } else { 0 }; for dx in (-w..=-h).chain(h.max(1)..=w) {
            let d = ((dx * dx + dy * dy) as f32).sqrt(); let cov = (r as f32 + 0.5 - d).min(d - (r - t) as f32 + 0.5).clamp(0.0, 1.0);
            if cov > 0.0 && (part >= 1.0 || ((dx as f32).atan2(-dy as f32) / std::f32::consts::TAU).rem_euclid(1.0) <= part) { self.blend(cx + dx, cy + dy, c, (cov * 256.0) as u32); }
        } }
    }
    pub fn text(&mut self, x: i32, base: i32, font: &Font, s: &str, c: u32) -> i32 {
        let data = f().data; let mut pen = x;
        for g in s.chars().filter_map(|ch| font.glyph(ch)) {
            let (gx, gy) = (pen + g.ox as i32, base + g.oy as i32); pen += g.adv as i32;
            if gy >= self.y1 || gy + g.h as i32 <= self.y0 { continue; }
            for yy in 0..g.h as usize { for xx in 0..g.w as usize {
                let i = yy * g.w as usize + xx; let v = data[g.off + i / 2] >> (i % 2 * 4) & 15;
                if v > 0 { self.blend(gx + xx as i32, gy + yy as i32, c, v as u32 * 256 / 15); }
            } }
        }
        pen
    }
    pub fn text_c(&mut self, cx: i32, base: i32, font: &Font, s: &str, c: u32) { self.text(cx - font.width(s) / 2, base, font, s, c); }
    pub fn text_r(&mut self, rx: i32, base: i32, font: &Font, s: &str, c: u32) { self.text(rx - font.width(s), base, font, s, c); }
    /// Icon centred on (cx, cy); unknown names draw a dot.
    pub fn icon(&mut self, cx: i32, cy: i32, big: bool, name: &str, c: u32) { self.icon_at(cx, cy, if big { &f().icon } else { &f().icon_s }, name, c) }
    pub fn icon_xs(&mut self, cx: i32, cy: i32, name: &str, c: u32) { self.icon_at(cx, cy, &f().icon_xs, name, c) }
    fn icon_at(&mut self, cx: i32, cy: i32, fo: &Font, name: &str, c: u32) {
        let ch = f().names.iter().find(|n| n.0 == name).or_else(|| f().names.iter().find(|n| n.0 == "circle")).map(|n| n.1).unwrap_or(' ');
        self.text(cx - fo.size / 2, cy + fo.size / 2, fo, &ch.to_string(), c);
    }
    /// Smoothly scales an RGB image to fill the box, cropping what does not fit (`cover`) or leaving bars.
    /// Rows y0 to y1 as black and white grain: six greys, the steps between them broken up in a fixed 8 by 8 pattern.
    pub fn grain(&mut self, y0: i32, y1: i32) {
        const B: [u8; 64] = [0, 32, 8, 40, 2, 34, 10, 42, 48, 16, 56, 24, 50, 18, 58, 26, 12, 44, 4, 36, 14, 46, 6, 38, 60, 28, 52, 20, 62, 30, 54, 22, 3, 35, 11, 43, 1, 33, 9, 41, 51, 19, 59, 27, 49, 17, 57, 25, 15, 47, 7, 39, 13, 45, 5, 37, 63, 31, 55, 23, 61, 29, 53, 21];
        let tone: Vec<u32> = (0..6u32).map(|i| { let v = i * 49; v << 16 | v << 8 | (v + v / 24).min(255) }).collect();
        for y in y0.max(0) as usize..(y1 as usize).min(H) { let row = &B[y / 3 % 8 * 8..][..8]; for (x, p) in self.buf[y * W..][..W].iter_mut().enumerate() { let l = ((*p >> 16 & 255) * 77 + (*p >> 8 & 255) * 150 + (*p & 255) * 29) >> 8; *p = tone[((l * 5 * 64 / 256 + row[x / 3 % 8] as u32) / 64).min(5) as usize]; } }
    }
    pub fn image(&mut self, img: &Image, x: i32, y: i32, w: i32, h: i32, cover: bool) {
        let (iw, ih) = (img.w as f32, img.h as f32); let s = if cover { (w as f32 / iw).max(h as f32 / ih) } else { (w as f32 / iw).min(h as f32 / ih) };
        let (dw, dh) = (((iw * s) as i32).min(w), ((ih * s) as i32).min(h)); let (ox, oy) = (x + (w - dw) / 2, y + (h - dh) / 2);
        let (cx, cy) = ((iw - dw as f32 / s) / 2.0, (ih - dh as f32 / s) / 2.0);
        let xs: Vec<(usize, u32)> = (0..dw).map(|d| { let v = (cx + d as f32 / s).clamp(0.0, iw - 1.01).max(0.0); (v as usize, (v.fract() * 256.0) as u32) }).collect();
        for d in 0..dh {
            let yy = oy + d; if yy < self.y0 || yy >= self.y1 { continue; }
            let v = (cy + d as f32 / s).clamp(0.0, ih - 1.01).max(0.0); let (r0, fy) = (v as usize * img.w, (v.fract() * 256.0) as u32); let r1 = if v as usize + 1 < img.h { r0 + img.w } else { r0 };
            for (d, &(sx, fx)) in xs.iter().enumerate() {
                let n = if sx + 1 < img.w { sx + 1 } else { sx }; let xx = ox + d as i32; if xx < 0 || xx >= W as i32 { continue; }
                self.buf[yy as usize * W + xx as usize] = mix(mix(img.px[r0 + sx], img.px[r0 + n], fx), mix(img.px[r1 + sx], img.px[r1 + n], fx), fy);
            }
        }
    }
}
pub struct Image { pub w: usize, pub h: usize, pub px: Vec<u32> }
impl Image {
    pub fn rgb(w: usize, h: usize, d: &[u8]) -> Option<Image> { if d.len() < w * h * 3 { return None; } Some(Image { w, h, px: d.chunks_exact(3).take(w * h).map(|p| (p[0] as u32) << 16 | (p[1] as u32) << 8 | p[2] as u32).collect() }) }
    /// 24-bit BMP, shrunk by whole steps so its shorter side stays at or above `min`.
    pub fn bmp(path: &str, min: usize) -> Option<Image> {
        let d = std::fs::read(path).ok()?; if d.len() < 54 || &d[..2] != b"BM" || d[28] != 24 { return None; }
        let int = |i: usize| i32::from_le_bytes([d[i], d[i + 1], d[i + 2], d[i + 3]]);
        let (off, w, hs) = (int(10) as usize, int(18), int(22)); if w <= 0 || hs == 0 || w > 20000 || hs.unsigned_abs() > 20000 { return None; }
        let (w, h) = (w as usize, hs.unsigned_abs() as usize); let row = (w * 3 + 3) & !3; if d.len() < off.checked_add(row * h)? { return None; }
        let k = (w.min(h) / min.max(1)).max(1); let (nw, nh) = (w / k, h / k); let mut px = Vec::with_capacity(nw * nh);
        for y in 0..nh { let sy = if hs > 0 { h - 1 - y * k } else { y * k }; for x in 0..nw { let i = off + sy * row + x * k * 3; px.push((d[i + 2] as u32) << 16 | (d[i + 1] as u32) << 8 | d[i] as u32); } }
        Some(Image { w: nw, h: nh, px })
    }
}
