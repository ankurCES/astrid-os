//! Streets: OpenStreetMap's roads, water and parks as lines, a square of about 5 km at a time. A square is fetched once, when the phone first gets there, and kept for good,
//! so the map grows as the phone travels and works without a network where it has been. OpenStreetMap's server learns which square was asked for, nothing else.
use crate::{gfx::*, sys::*, ui::*};
use std::{collections::HashMap, rc::Rc, time::Instant};
pub const DIR: &str = "/var/vault/maps/streets"; const STEP: f64 = 0.05;
pub type Sq = (i32, i32);
pub fn square(p: (f64, f64)) -> Sq { ((p.0 / STEP).floor() as i32, (p.1 / STEP).floor() as i32) }
/// Position on the whole map, 0 to 1 each way, and back.
pub fn merc(la: f64, lo: f64) -> (f64, f64) { let r = la.clamp(-85.0, 85.0).to_radians(); ((lo + 180.0) / 360.0, (1.0 - (r.tan() + 1.0 / r.cos()).ln() / std::f64::consts::PI) / 2.0) }
pub fn unmerc(m: (f64, f64)) -> (f64, f64) { ((std::f64::consts::PI * (1.0 - 2.0 * m.1)).sinh().atan().to_degrees(), m.0 * 360.0 - 180.0) }
/// kind: 0 motorway, 1 main road, 2 through road, 3 street, 4 railway, 5 stream, 6 water, 7 green, 8 the name of a place
pub struct Way { pub kind: u8, pub name: String, pub pts: Vec<(f64, f64)> }
pub fn have(s: Sq) -> bool { exists(&file(s)) }
fn file(s: Sq) -> String { format!("{}/{}_{}.map", DIR, s.0, s.1) }

/// The server's answer, made small: each way's kind, name and points, the points as steps of about 25 cm within the square and its neighbours.
pub fn pack(t: &str, s: Sq) -> Vec<u8> {
    let mut o = b"AMAP1".to_vec(); let (la0, lo0) = ((s.0 - 1) as f64 * STEP, (s.1 - 1) as f64 * STEP); let q = |v: f64, z: f64| ((v - z) / (3.0 * STEP) * 65535.0).round();
    for e in t.split("\"type\": \"").skip(1) { if !e.starts_with("way\"") && !e.starts_with("node\"") { continue; } let tag = |k: &str| e.split_once(&format!("\"{}\": \"", k)).and_then(|x| x.1.split('"').next()).unwrap_or(""); let road = tag("highway");
        let kind = if e.starts_with("node") { if tag("place").is_empty() { continue; } 8u8 } else if !road.is_empty() { match road { "motorway" => 0, "trunk" | "primary" => 1, "secondary" | "tertiary" => 2, r if r.ends_with("_link") => 2, _ => 3 } } else if !tag("railway").is_empty() { 4 } else if !tag("waterway").is_empty() { 5 } else if tag("natural") == "water" { 6 } else { 7 };
        let name: String = tag("name").chars().filter(|c| !c.is_control() && *c != '\\').take(40).collect(); let area = kind == 6 || kind == 7; let mut runs: Vec<Vec<(u16, u16)>> = vec![vec![]];
        for p in e.split("\"lat\": ").skip(1) { let n = |t: &str| t.split(|c: char| !(c.is_ascii_digit() || c == '.' || c == '-')).next().and_then(|v| v.parse::<f64>().ok()); let (Some(la), Some(lo)) = (n(p), p.split_once("\"lon\": ").and_then(|x| n(x.1))) else { continue }; let (a, b) = (q(la, la0), q(lo, lo0)); let inside = |v: f64| (0.0..=65535.0).contains(&v); if area || inside(a) && inside(b) { runs.last_mut().unwrap().push((a as u16, b as u16)); } else if !runs.last().unwrap().is_empty() { runs.push(vec![]); } }
        for r in runs.iter().filter(|r| r.len() > (kind != 8) as usize && r.len() < 65536) { o.push(kind); o.push(name.len() as u8); o.extend(name.as_bytes()); o.extend((r.len() as u16).to_le_bytes()); for p in r { o.extend(p.0.to_le_bytes()); o.extend(p.1.to_le_bytes()); } } }
    o
}
pub fn unpack(d: &[u8], s: Sq) -> Option<Vec<Way>> {
    let mut d = d.strip_prefix(b"AMAP1")?; let (la0, lo0) = ((s.0 - 1) as f64 * STEP, (s.1 - 1) as f64 * STEP); let mut v = vec![]; fn cut<'a>(d: &mut &'a [u8], n: usize) -> Option<&'a [u8]> { let (a, b) = (d.get(..n)?, d.get(n..)?); *d = b; Some(a) }
    while !d.is_empty() { let h = cut(&mut d, 2)?; let (kind, n) = (h[0], h[1] as usize); let name = String::from_utf8_lossy(cut(&mut d, n)?).into_owned(); let n = cut(&mut d, 2)?; let n = u16::from_le_bytes([n[0], n[1]]) as usize; let pts = cut(&mut d, n * 4)?.chunks_exact(4).map(|b| { let f = |a: u8, b: u8, z: f64| z + u16::from_le_bytes([a, b]) as f64 / 65535.0 * 3.0 * STEP; merc(f(b[0], b[1], la0), f(b[2], b[3], lo0)) }).collect(); v.push(Way { kind, name, pts }); } Some(v)
}
/// Fetches one square and keeps it. One at a time: the server is run by volunteers.
pub fn fetch(s: Sq) -> bool {
    static ONE: std::sync::Mutex<()> = std::sync::Mutex::new(()); let _one = ONE.lock(); if exists(&file(s)) { return true; } let b = format!("({:.2},{:.2},{:.2},{:.2});", s.0 as f64 * STEP, s.1 as f64 * STEP, (s.0 + 1) as f64 * STEP, (s.1 + 1) as f64 * STEP);
    let q: String = ["way[highway~\"^(motorway|trunk|primary|secondary|tertiary|residential|unclassified|living_street)(_link)?$\"]", "way[railway=rail]", "way[waterway~\"^(river|canal|stream)$\"]", "way[natural~\"^(water|wood)$\"]", "way[leisure~\"^(park|golf_course|nature_reserve)$\"]", "way[landuse~\"^(forest|cemetery)$\"]", "node[place~\"^(city|town|village|suburb|neighbourhood|hamlet)$\"]"].iter().map(|w| format!("{}{}", w, b)).collect();
    let q: String = format!("[out:json][timeout:40];({});out tags geom qt;", q).bytes().map(|c| if c.is_ascii_alphanumeric() { (c as char).to_string() } else { format!("%{:02X}", c) }).collect(); let tmp = "/run/streets.json"; run("/bin/busybox", &["wget", "-q", "-T", "45", "-O", tmp, "--header", "user-agent: AstridOS/1.0 (phone map)", "--header", "accept-encoding: gzip", "--post-data", &format!("data={}", q), "https://overpass-api.de/api/interpreter"]);
    let mut t = std::fs::read(tmp).unwrap_or_default(); if t.starts_with(&[0x1f, 0x8b]) { t = std::process::Command::new("/bin/busybox").args(["gzip", "-dc", tmp]).output().map(|o| o.stdout).unwrap_or_default(); } let _ = std::fs::remove_file(tmp); let t = String::from_utf8_lossy(&t); if !t.contains("\"elements\"") || t.contains("\"remark\": \"runtime error") || !t.trim_end().ends_with('}') { return false; } // busy, or cut short: asked again later
    let (_, new) = (std::fs::create_dir_all(DIR), format!("{}.new", file(s))); std::fs::write(&new, pack(&t, s)).is_ok() && std::fs::rename(&new, file(s)).is_ok()
}
/// How many squares are on the phone, and how many bytes they take.
pub fn kept() -> (usize, u64) { std::fs::read_dir(DIR).into_iter().flatten().flatten().filter(|e| e.path().extension().map_or(false, |x| x == "map")).fold((0, 0), |a, e| (a.0 + 1, a.1 + e.metadata().map(|m| m.len()).unwrap_or(0))) }

#[derive(Default)] pub struct Streets { have: HashMap<Sq, Option<Rc<Vec<Way>>>>, pub want: Vec<Sq>, asked: HashMap<Sq, Instant>, flat: Option<((i64, i64, u64, usize), Rc<Image>)> }
impl Streets {
    /// The squares that are here for a piece of the map. Missing ones are asked for: all of a small piece, of a large one only where `at` has been.
    pub fn near(&mut self, lo: (f64, f64), hi: (f64, f64), at: &[(f64, f64)]) -> Vec<Rc<Vec<Way>>> {
        let (a, b) = (square(unmerc((lo.0, hi.1))), square(unmerc((hi.0, lo.1)))); let mut v: Vec<Sq> = if (b.0 - a.0 + 1) as i64 * (b.1 - a.1 + 1) as i64 <= 12 { (a.0..=b.0).flat_map(|y| (a.1..=b.1).map(move |x| (y, x))).collect() } else { at.iter().map(|p| square(*p)).filter(|s| (a.0..=b.0).contains(&s.0) && (a.1..=b.1).contains(&s.1)).collect() }; v.sort(); v.dedup(); v.truncate(150); if self.have.len() > 200 { self.have.clear(); }
        v.into_iter().filter_map(|s| { if self.have.get(&s).map_or(true, |h| h.is_none()) && self.asked.get(&s).map_or(true, |a| a.elapsed().as_secs() > 45) { let w = std::fs::read(file(s)).ok().and_then(|d| unpack(&d, s)).map(Rc::new); if w.is_none() { self.asked.insert(s, Instant::now()); self.want.push(s); } self.have.insert(s, w); } self.have.get(&s).cloned().flatten() }).collect()
    }
    #[cfg(test)] pub fn put(&mut self, s: Sq, w: Vec<Way>) { self.have.insert(s, Some(Rc::new(w))); }
    pub fn came(&mut self, s: Sq) { self.asked.remove(&s); self.have.remove(&s); }
}
/// A map view: how to get from a place to a point on the screen.
#[derive(Clone, Copy)] pub struct View { pub x0: f64, pub y0: f64, pub k: f64 }
impl View { pub fn of(&self, m: (f64, f64)) -> (i32, i32) { ((m.0 * self.k - self.x0) as i32, (m.1 * self.k - self.y0) as i32) } pub fn at(&self, p: (f64, f64)) -> (i32, i32) { self.of(merc(p.0, p.1)) } pub fn metres(&self, la: f64) -> f64 { 40_075_016.7 * la.to_radians().cos() / self.k } }
/// Draws the squares, thin and dark, so that what is laid over them is what shines. `m`: metres to a pixel.
pub fn paint(cv: &mut Canvas, sq: &[Rc<Vec<Way>>], v: &View, m: f64) {
    // kind, metres wide, thinnest and thickest in pixels, colour, and the scale beyond which it is left out
    const LOOK: [(u8, f64, f32, f32, u32, f64); 8] = [(7, 0.0, 0.0, 0.0, 0x0B120E, 60.0), (6, 0.0, 0.0, 0.0, 0x0C1D2E, 400.0), (5, 6.0, 1.0, 5.0, 0x12304A, 40.0), (4, 5.0, 1.0, 2.0, 0x3A3440, 60.0), (3, 7.0, 1.0, 8.0, 0x24262D, 16.0), (2, 11.0, 1.2, 12.0, 0x353842, 50.0), (1, 16.0, 1.6, 16.0, 0x4A4E5C, 150.0), (0, 24.0, 2.2, 20.0, 0x666C80, 5000.0)];
    let (y0, y1) = (cv.y0, cv.y1); for (kind, wide, lo, hi, c, most) in LOOK { if m > most { continue; } let t = ((wide / m) as f32).clamp(lo, hi.max(lo)); for w in sq.iter().flat_map(|s| s.iter()).filter(|w| w.kind == kind) { let p: Vec<(i32, i32)> = w.pts.iter().map(|p| v.of(*p)).collect();
        if kind == 6 || kind == 7 { cv.area(&p, c); continue; } let mut from = p[0]; for (i, q) in p.iter().enumerate().skip(1) { if (q.0 - from.0).abs() + (q.1 - from.1).abs() < 3 && i + 1 < p.len() { continue; } let (a, b) = (from, *q); from = *q; if a.0.max(b.0) < 0 || a.0.min(b.0) >= W as i32 || a.1.max(b.1) < y0 || a.1.min(b.1) >= y1 || (a.0 - b.0).abs().max((a.1 - b.1).abs()) > 6000 { continue; } cv.line(a.0, a.1, b.0, b.1, t, c); } } }
}
/// The road or street nearest to a place, if one is close.
pub fn road(sq: &[Rc<Vec<Way>>], p: (f64, f64)) -> String { let m = merc(p.0, p.1); let mut best = (1e-6f64, ""); for w in sq.iter().flat_map(|s| s.iter()).filter(|w| w.kind < 4 && !w.name.is_empty()) { for s in w.pts.windows(2) { let (dx, dy) = (s[1].0 - s[0].0, s[1].1 - s[0].1); let t = (((m.0 - s[0].0) * dx + (m.1 - s[0].1) * dy) / (dx * dx + dy * dy).max(1e-30)).clamp(0.0, 1.0); let d = (m.0 - s[0].0 - dx * t).hypot(m.1 - s[0].1 - dy * t); if d < best.0 { best = (d, &w.name); } } } best.1.to_string() }
/// Names of places, the larger first, as positions on the whole map.
pub fn places(sq: &[Rc<Vec<Way>>]) -> Vec<((f64, f64), String)> { let mut v: Vec<((f64, f64), String)> = sq.iter().flat_map(|s| s.iter()).filter(|w| w.kind == 8 && !w.name.is_empty() && !w.pts.is_empty()).map(|w| (w.pts[0], w.name.clone())).collect(); v.sort_by(|a, b| a.1.cmp(&b.1)); v.dedup_by(|a, b| a.1 == b.1); v }
impl Ui {
    /// Draws the streets around `all` in the space given, as close as shows every point.
    pub fn street(&mut self, all: &[(f64, f64)], y: i32, h: i32) -> Option<View> {
        let m: Vec<_> = all.iter().map(|p| merc(p.0, p.1)).collect(); let first = *m.first()?; let b = m.iter().fold((first.0, first.1, first.0, first.1), |b, p| (b.0.min(p.0), b.1.min(p.1), b.2.max(p.0), b.3.max(p.1))); let (w, hf) = (W as f64, h as f64);
        let k = ((w - 180.0) / (b.2 - b.0).max(1e-9)).min((hf - 180.0) / (b.3 - b.1).max(1e-9)).min(3.0e7); let k = 2f64.powf((k.log2() * 2.0).floor() / 2.0); let snap = |v: f64| (v / 64.0).round() * 64.0; let (x0, z0) = (snap((b.0 + b.2) / 2.0 * k - w / 2.0), snap((b.1 + b.3) / 2.0 * k - hf / 2.0)); // moves in steps, so it is not drawn anew for every point
        let sq = self.streets.near((x0 / k, z0 / k), ((x0 + w) / k, (z0 + hf) / k), all); let key = (x0 as i64, z0 as i64, k.to_bits(), sq.len()); let v = View { x0, y0: z0, k }; let metres = v.metres(all[0].0);
        if self.streets.flat.as_ref().map_or(true, |f| f.0 != key) { let mut c = Canvas::new(); c.y1 = h.min(H as i32); paint(&mut c, &sq, &v, metres); let mut used: Vec<(i32, i32)> = vec![]; for (p, n) in places(&sq) { let p = v.of(p); let w = f().small.width(&n) / 2; if metres < 40.0 && p.0 > w + 10 && p.0 < W as i32 - w - 10 && p.1 > 40 && p.1 < h - 60 && !used.iter().any(|u| (u.0 - p.0).abs() < 260 && (u.1 - p.1).abs() < 60) { used.push(p); c.text_c(p.0, p.1, &f().small, &n, 0x6B6E7A); } } c.buf.truncate(W * h as usize); self.streets.flat = Some((key, Rc::new(Image { w: W, h: h as usize, px: c.buf }))); }
        let i = self.streets.flat.as_ref().unwrap().1.clone(); for r in 0..h { let to = y + r; if to >= self.cv.y0 && to < self.cv.y1 { self.cv.buf[to as usize * W..][..W].copy_from_slice(&i.px[r as usize * W..][..W]); } } Some(View { x0, y0: z0 - y as f64, k })
    }
}
#[test]
fn a_square_keeps_its_streets() {
    let t = include_str!("../teststreets.json"); let s = (1029, -1); let d = pack(t, s); let w = unpack(&d, s).expect("opens"); let n = |k: u8| w.iter().filter(|w| w.kind == k).count(); println!("{} bytes from {}: {:?}", d.len(), t.len(), (0..9).map(n).collect::<Vec<_>>()); assert!(n(1) > 0 && n(3) > 3 && n(8) > 0 && n(7) + n(6) > 0);
    let p = (51.4779, -0.0015); let m = unmerc(merc(p.0, p.1)); assert!((m.0 - p.0).abs() < 1e-9 && (m.1 - p.1).abs() < 1e-9); assert_eq!(square(p), s); let (at, name) = w.iter().find(|w| w.kind == 1).map(|w| (unmerc(w.pts[1]), w.name.clone())).unwrap(); assert_eq!(road(&[Rc::new(w)], at), name); for k in 0..d.len().min(3000) { unpack(&d[..k], s); } let mut e = d.clone(); for i in (5..e.len()).step_by(7) { e[i] ^= 0x5A; } unpack(&e, s); pack("{\"type\": \"way\", \"tags\": {\"highway\": \"x", s); pack("\"type\": \"way\"\"lat\": 9e999, \"lon\": --", s);
}
