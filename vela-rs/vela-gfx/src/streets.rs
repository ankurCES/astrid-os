//! Streets: OpenStreetMap's roads, water and parks as lines, a square of about 5 km at a time. A square is fetched once, when the phone first gets there, and kept for good,
//! so the map grows as the phone travels and works without a network where it has been. OpenStreetMap's server learns which square was asked for, nothing else.
//! Squares the phone has been to are in `streets` and part of the backup. Squares kept ahead of time, for the area around it, are in `area`, which is not: anyone can fetch those again.
use crate::{gfx::*, sys::*, ui::*};
use std::{collections::{BTreeMap, HashMap, HashSet}, fs, rc::Rc, sync::{atomic::{AtomicBool, Ordering::SeqCst}, OnceLock}, time::{Duration, Instant}};
const STEP: f64 = 0.05; const BLOCK: i32 = 10; // a square, and how many squares each way share one file for the view from far away
fn root() -> &'static str { static R: OnceLock<String> = OnceLock::new(); R.get_or_init(|| if cfg!(test) { std::env::var("VELA_MAPS").unwrap_or_else(|_| std::env::temp_dir().join("vela-maps-test").to_string_lossy().into_owned()) } else { "/var/vault/maps".into() }) }
pub type Sq = (i32, i32);
pub fn square(p: (f64, f64)) -> Sq { ((p.0 / STEP).floor() as i32, (p.1 / STEP).floor() as i32) }
/// Position on the whole map, 0 to 1 each way, and back.
pub fn merc(la: f64, lo: f64) -> (f64, f64) { let r = la.clamp(-85.0, 85.0).to_radians(); ((lo + 180.0) / 360.0, (1.0 - (r.tan() + 1.0 / r.cos()).ln() / std::f64::consts::PI) / 2.0) }
pub fn unmerc(m: (f64, f64)) -> (f64, f64) { ((std::f64::consts::PI * (1.0 - 2.0 * m.1)).sinh().atan().to_degrees(), m.0 * 360.0 - 180.0) }
/// kind: 0 motorway, 1 main road, 2 through road, 3 street, 4 railway, 5 stream, 6 water, 7 green, 8 the name of a place, 9 the name of a city or town
pub struct Way { pub kind: u8, pub name: String, pub pts: Vec<(f64, f64)> }
/// Whether a square is among those the phone has been to.
pub fn have(s: Sq) -> bool { exists(&file(s, false)) }
fn file(s: Sq, ahead: bool) -> String { format!("{}/{}/{}_{}.map", root(), if ahead { "area" } else { "streets" }, s.0, s.1) }
#[cfg(test)] pub fn whole(s: Sq) -> Option<Vec<Way>> { load(s) }
fn load(s: Sq) -> Option<Vec<Way>> { [false, true].iter().find_map(|a| unpack(&fs::read(file(s, *a)).ok()?, s)) }

/// The server's answer, made small: each way's kind, name and points, the points as steps of about 25 cm within the square and its neighbours.
pub fn pack(t: &str, s: Sq) -> Vec<u8> {
    let mut o = b"AMAP1".to_vec(); let (la0, lo0) = ((s.0 - 1) as f64 * STEP, (s.1 - 1) as f64 * STEP); let q = |v: f64, z: f64| ((v - z) / (3.0 * STEP) * 65535.0).round();
    for e in t.split("\"type\": \"").skip(1) { if !e.starts_with("way\"") && !e.starts_with("node\"") { continue; } let tag = |k: &str| e.split_once(&format!("\"{}\": \"", k)).and_then(|x| x.1.split('"').next()).unwrap_or(""); let road = tag("highway");
        let kind = if e.starts_with("node") { match tag("place") { "" => continue, "city" | "town" => 9u8, _ => 8 } } else if !road.is_empty() { match road { "motorway" => 0, "trunk" | "primary" => 1, "secondary" | "tertiary" => 2, r if r.ends_with("_link") => 2, _ => 3 } } else if !tag("railway").is_empty() { 4 } else if !tag("waterway").is_empty() { 5 } else if tag("natural") == "water" { 6 } else { 7 };
        let name: String = tag("name").chars().filter(|c| !c.is_control() && *c != '\\').take(40).collect(); let area = kind == 6 || kind == 7; let mut runs: Vec<Vec<(u16, u16)>> = vec![vec![]];
        for p in e.split("\"lat\": ").skip(1) { let n = |t: &str| t.split(|c: char| !(c.is_ascii_digit() || c == '.' || c == '-')).next().and_then(|v| v.parse::<f64>().ok()); let (Some(la), Some(lo)) = (n(p), p.split_once("\"lon\": ").and_then(|x| n(x.1))) else { continue }; let (a, b) = (q(la, la0), q(lo, lo0)); let inside = |v: f64| (0.0..=65535.0).contains(&v); if area || inside(a) && inside(b) { runs.last_mut().unwrap().push((a as u16, b as u16)); } else if !runs.last().unwrap().is_empty() { runs.push(vec![]); } }
        for r in runs.iter().filter(|r| r.len() > (kind < 8) as usize && r.len() < 65536) { o.push(kind); o.push(name.len() as u8); o.extend(name.as_bytes()); o.extend((r.len() as u16).to_le_bytes()); for p in r { o.extend(p.0.to_le_bytes()); o.extend(p.1.to_le_bytes()); } } }
    o
}
pub fn unpack(d: &[u8], s: Sq) -> Option<Vec<Way>> { ways(d.strip_prefix(b"AMAP1")?, s, STEP) }
fn ways(mut d: &[u8], s: Sq, step: f64) -> Option<Vec<Way>> {
    let (la0, lo0) = ((s.0 - 1) as f64 * step, (s.1 - 1) as f64 * step); let mut v = vec![]; fn cut<'a>(d: &mut &'a [u8], n: usize) -> Option<&'a [u8]> { let (a, b) = (d.get(..n)?, d.get(n..)?); *d = b; Some(a) }
    while !d.is_empty() { let h = cut(&mut d, 2)?; let (kind, n) = (h[0], h[1] as usize); let name = String::from_utf8_lossy(cut(&mut d, n)?).into_owned(); let n = cut(&mut d, 2)?; let n = u16::from_le_bytes([n[0], n[1]]) as usize; let pts = cut(&mut d, n * 4)?.chunks_exact(4).map(|b| { let f = |a: u8, b: u8, z: f64| z + u16::from_le_bytes([a, b]) as f64 / 65535.0 * 3.0 * step; merc(f(b[0], b[1], la0), f(b[2], b[3], lo0)) }).collect(); v.push(Way { kind, name, pts }); } Some(v)
}
/// Fetches one square and keeps it. One at a time: the server is run by volunteers. A square that was kept ahead of time and has now been reached moves to the others.
pub fn fetch(s: Sq, ahead: bool) -> bool {
    static ONE: std::sync::Mutex<()> = std::sync::Mutex::new(()); let _one = ONE.lock(); let to = file(s, ahead); let _ = fs::create_dir_all(format!("{}/{}", root(), if ahead { "area" } else { "streets" })); if have(s) || exists(&file(s, true)) && (ahead || fs::rename(file(s, true), &to).is_ok()) { return true; } let b = format!("({:.2},{:.2},{:.2},{:.2});", s.0 as f64 * STEP, s.1 as f64 * STEP, (s.0 + 1) as f64 * STEP, (s.1 + 1) as f64 * STEP);
    let q: String = ["way[highway~\"^(motorway|trunk|primary|secondary|tertiary|residential|unclassified|living_street)(_link)?$\"]", "way[railway=rail]", "way[waterway~\"^(river|canal|stream)$\"]", "way[natural~\"^(water|wood)$\"]", "way[leisure~\"^(park|golf_course|nature_reserve)$\"]", "way[landuse~\"^(forest|cemetery)$\"]", "node[place~\"^(city|town|village|suburb|neighbourhood|hamlet)$\"]"].iter().map(|w| format!("{}{}", w, b)).collect();
    let q: String = format!("[out:json][timeout:40];({});out tags geom qt;", q).bytes().map(|c| if c.is_ascii_alphanumeric() { (c as char).to_string() } else { format!("%{:02X}", c) }).collect(); let tmp = "/run/streets.json"; run("/bin/busybox", &["wget", "-q", "-T", "45", "-O", tmp, "--header", "user-agent: AstridOS/1.0 (phone map)", "--header", "accept-encoding: gzip", "--post-data", &format!("data={}", q), "https://overpass-api.de/api/interpreter"]);
    let mut t = std::fs::read(tmp).unwrap_or_default(); if t.starts_with(&[0x1f, 0x8b]) { t = std::process::Command::new("/bin/busybox").args(["gzip", "-dc", tmp]).output().map(|o| o.stdout).unwrap_or_default(); } let _ = std::fs::remove_file(tmp); let t = String::from_utf8_lossy(&t); if !t.contains("\"elements\"") || t.contains("\"remark\": \"runtime error") || !t.trim_end().ends_with('}') { return false; } // busy, or cut short: asked again later
    store(&to, &pack(&t, s))
}
/// Written beside and then renamed, so a file is whole or not there.
fn store(to: &str, d: &[u8]) -> bool { let new = format!("{}.new", to); fs::write(&new, d).is_ok() && fs::rename(&new, to).is_ok() }
fn named(n: &str, end: &str) -> Option<Sq> { let (a, b) = n.strip_suffix(end)?.split_once('_')?; Some((a.parse().ok()?, b.parse().ok()?)) }
fn listed(dir: &str, end: &'static str) -> Vec<(Sq, u64)> { fs::read_dir(format!("{}/{}", root(), dir)).into_iter().flatten().flatten().filter_map(|e| Some((named(&e.file_name().to_string_lossy(), end)?, e.metadata().map_or(0, |m| m.len())))).collect() }

fn held() -> Vec<(Sq, u64)> { let mut v = listed("streets", ".map"); v.extend(listed("area", ".map")); v }
#[cfg(test)] pub fn settle() { survey(&held().iter().map(|h| h.0).collect()); }

// The view from far away: the motorways, main and through roads, large lakes and towns of a hundred squares in one small file. Without it, a map of a whole region would mean opening a thousand squares.
fn block(s: Sq) -> Sq { (s.0.div_euclid(BLOCK), s.1.div_euclid(BLOCK)) }
fn wide(b: Sq) -> String { format!("{}/far/{}_{}.far", root(), b.0, b.1) }
fn far(b: Sq, squares: &[Sq]) -> Vec<u8> {
    let step = STEP * BLOCK as f64; let (la0, lo0) = ((b.0 - 1) as f64 * step, (b.1 - 1) as f64 * step); let mut o = b"AFAR1".to_vec(); o.extend((squares.len() as u16).to_le_bytes());
    for s in squares { for w in load(*s).unwrap_or_default() { let p: Vec<(f64, f64)> = w.pts.iter().map(|p| unmerc(*p)).collect(); let mine = |i: usize| p.get(i).map_or(false, |p| square(*p) == *s); let mut runs: Vec<Vec<(f64, f64)>> = vec![vec![]];
        match w.kind { 9 => runs[0] = p.clone(), 6 => { let b = p.iter().fold((90f64, 180f64, -90f64, -180f64), |b, p| (b.0.min(p.0), b.1.min(p.1), b.2.max(p.0), b.3.max(p.1))); if (b.2 - b.0).max(b.3 - b.1) > 0.008 { runs[0] = p.clone(); } }
            0..=2 => for i in 0..p.len() { if mine(i) || mine(i + 1) || i > 0 && mine(i - 1) { runs.last_mut().unwrap().push(p[i]); } else if !runs.last().unwrap().is_empty() { runs.push(vec![]); } }, _ => {} } // each square brings its own piece of a road, and one point beyond it so the pieces meet
        for r in runs { let mut q: Vec<(f64, f64)> = vec![]; for (i, p) in r.iter().enumerate() { if i + 1 == r.len() || q.last().map_or(true, |l| (l.0 - p.0).hypot(l.1 - p.1) > 0.0005) { q.push(*p); } } if q.len() <= (w.kind < 8) as usize || q.len() > 65535 { continue; } // a point every 50 metres is enough
            o.push(w.kind); o.push(w.name.len() as u8); o.extend(w.name.as_bytes()); o.extend((q.len() as u16).to_le_bytes()); for p in q { for (v, z) in [(p.0, la0), (p.1, lo0)] { o.extend((((v - z) / (3.0 * step) * 65535.0).round().clamp(0.0, 65535.0) as u16).to_le_bytes()); } } } } } o
}
fn read_far(b: Sq) -> Option<Vec<Way>> { ways(fs::read(wide(b)).ok()?.strip_prefix(b"AFAR1")?.get(2..)?, b, STEP * BLOCK as f64) }
/// Brings the far view up to date with the squares that are here. A block is made anew when it no longer counts as many squares as there are. True if any was.
fn survey(all: &HashSet<Sq>) -> bool {
    let mut by: BTreeMap<Sq, Vec<Sq>> = BTreeMap::new(); for s in all { by.entry(block(*s)).or_default().push(*s); } let _ = fs::create_dir_all(format!("{}/far", root())); let mut new = false;
    for (b, _) in listed("far", ".far") { if !by.contains_key(&b) { let _ = fs::remove_file(wide(b)); new = true; } }
    for (b, v) in by { let mut h = [0u8; 7]; let same = fs::File::open(wide(b)).and_then(|mut f| std::io::Read::read_exact(&mut f, &mut h)).is_ok() && h.starts_with(b"AFAR1") && u16::from_le_bytes([h[5], h[6]]) as usize == v.len(); if !same { new |= store(&wide(b), &far(b, &v)); } } new
}

/// The area kept ahead of time: how much of it is here, and what it is waiting for.
#[derive(Clone, Default, PartialEq)] pub struct Area { pub miles: u32, pub at: Option<(f64, f64)>, pub have: usize, pub all: usize, pub files: usize, pub bytes: u64, pub note: String }
pub enum Told { Area(Area), Square(Sq) }
/// There is a network, and power to use it.
pub static GO: AtomicBool = AtomicBool::new(false);
/// The squares within so many miles, the nearest first.
fn around(at: Sq, miles: u32) -> Vec<Sq> { let la = (at.0 as f64 + 0.5) * STEP; let (y, x) = (miles as f64 / 69.0 / STEP, miles as f64 / 69.0 / STEP / la.to_radians().cos().max(0.05)); let mut v: Vec<(f64, Sq)> = (-(y as i32)..=y as i32).flat_map(|j| (-(x as i32)..=x as i32).map(move |i| ((j as f64 / y.max(1e-9)).hypot(i as f64 / x.max(1e-9)), (at.0 + j, at.1 + i)))).filter(|v| v.0 <= 1.0).collect(); v.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1))); if miles == 0 { vec![] } else { v.into_iter().map(|v| v.1).collect() } }
/// Keeps the area around the phone complete, a square at a time, for as long as it runs. The middle is remembered, so it carries on indoors and after a restart.
pub fn keep(tell: impl Fn(Told) -> bool + Send + 'static) {
    std::thread::spawn(move || { vault_wait(); let (mut old, mut fails, mut rest, mut fresh) = (Area { miles: u32::MAX, ..Area::default() }, 0u32, Instant::now(), 0); let mid = format!("{}/area.at", root()); let mut seen = None;
        loop {
            let miles = setting("map_miles").parse::<u32>().unwrap_or(0).min(60); let was = named(&read(&mid), ""); let at = crate::drive::fixed(3_600_000).filter(|f| f.acc < 2000.0).map(|f| square((f.lat, f.lon))).or(was); if let Some(a) = at.filter(|a| Some(*a) != was && miles > 0) { let _ = fs::write(&mid, format!("{}_{}", a.0, a.1)); }
            let stamp = ["streets", "area"].map(|d| fs::metadata(format!("{}/{}", root(), d)).and_then(|m| m.modified()).ok()); let mut stop = true;
            let now = Some((stamp, miles, at, GO.load(SeqCst))); if seen != now || GO.load(SeqCst) && old.have < old.all { seen = now; let held = held(); let all: HashSet<Sq> = held.iter().map(|h| h.0).collect(); let want = at.map_or(vec![], |a| around(a, miles)); let next = want.iter().find(|s| !all.contains(s)).copied(); stop = next.is_none();
                if (fresh >= 25 || fresh > 0 && stop || fresh == 0 && old.files != all.len()) && survey(&all) && !tell(Told::Square((i32::MAX, 0))) { return; } if fresh >= 25 || stop { fresh = 0; }
                let mut new = Area { miles, at: at.map(|a| ((a.0 as f64 + 0.5) * STEP, (a.1 as f64 + 0.5) * STEP)), have: want.iter().filter(|s| all.contains(s)).count(), all: want.len(), files: all.len(), bytes: held.iter().map(|h| h.1).sum(), note: String::new() };
                new.note = if miles == 0 || stop && at.is_some() { "" } else if at.is_none() { "Waiting for the satellites to say where this is" } else if !GO.load(SeqCst) { "Waiting for Wi-Fi, and for more than 30 percent battery or a charger" } else if fails > 0 { "The map server is busy. Trying again shortly" } else { "" }.into(); if new != old { old = new.clone(); if !tell(Told::Area(new)) { return; } }
                if let Some(s) = next.filter(|_| GO.load(SeqCst) && Instant::now() >= rest) { if fetch(s, true) { fails = 0; fresh += 1; if !tell(Told::Square(s)) { return; } } else { fails += 1; rest = Instant::now() + Duration::from_secs((5u64 << fails.min(8)).min(1200)); } std::thread::sleep(Duration::from_secs(1)); continue; } }
            std::thread::sleep(Duration::from_secs(if stop { 5 } else { 3 })); } });
}
/// Takes the area off the phone again. What the phone has been to stays.
pub fn forget() { let _ = fs::remove_dir_all(format!("{}/area", root())); }

#[derive(Default)] pub struct Streets { have: HashMap<Sq, Option<Rc<Vec<Way>>>>, far: HashMap<Sq, Option<Rc<Vec<Way>>>>, pub want: Vec<Sq>, asked: HashMap<Sq, Instant>, flat: Option<((i64, i64, u64, usize), Rc<Image>)> }
impl Streets {
    /// The squares that are here for a piece of the map. Missing ones are asked for: all of a small piece, of a large one only where `at` has been, over the view from far away.
    pub fn near(&mut self, lo: (f64, f64), hi: (f64, f64), at: &[(f64, f64)]) -> Vec<Rc<Vec<Way>>> {
        let (a, b) = (square(unmerc((lo.0, hi.1))), square(unmerc((hi.0, lo.1)))); let n = (b.0 - a.0 + 1) as i64 * (b.1 - a.1 + 1) as i64; let mut v: Vec<Sq> = if n <= 12 { (a.0..=b.0).flat_map(|y| (a.1..=b.1).map(move |x| (y, x))).collect() } else { at.iter().map(|p| square(*p)).filter(|s| (a.0..=b.0).contains(&s.0) && (a.1..=b.1).contains(&s.1)).collect() }; v.sort(); v.dedup(); v.truncate(150); if self.have.len() > 200 { self.have.clear(); }
        if n > 200 && !self.far(a, b).is_empty() { v.clear(); } let far = if n > 12 { self.far(a, b) } else { vec![] };
        far.into_iter().chain(v.into_iter().filter_map(|s| { if self.have.get(&s).map_or(true, |h| h.is_none()) && self.asked.get(&s).map_or(true, |a| a.elapsed().as_secs() > 45) { let w = load(s).map(Rc::new); if w.is_none() { self.asked.insert(s, Instant::now()); self.want.push(s); } self.have.insert(s, w); } self.have.get(&s).cloned().flatten() })).collect()
    }
    fn far(&mut self, a: Sq, b: Sq) -> Vec<Rc<Vec<Way>>> {
        let (a, b) = (block(a), block(b)); if self.far.is_empty() { self.far = listed("far", ".far").into_iter().map(|f| (f.0, None)).collect(); }
        let mut v: Vec<Sq> = self.far.keys().filter(|s| (a.0..=b.0).contains(&s.0) && (a.1..=b.1).contains(&s.1)).copied().collect(); v.sort(); v.into_iter().map(|s| { let w = self.far.get_mut(&s).unwrap(); if w.is_none() { *w = Some(Rc::new(read_far(s).unwrap_or_default())); } w.clone().unwrap() }).collect()
    }
    #[cfg(test)] pub fn put(&mut self, s: Sq, w: Vec<Way>) { self.have.insert(s, Some(Rc::new(w))); }
    /// A square is here now. The one that does not exist stands for the far view, which was made anew.
    pub fn came(&mut self, s: Sq) { self.asked.remove(&s); self.have.remove(&s); if s.0 == i32::MAX { self.far.clear(); } }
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
/// Names of places, the larger first, as positions on the whole map. `m`: metres to a pixel; from far away only cities and towns.
pub fn places(sq: &[Rc<Vec<Way>>], m: f64) -> Vec<((f64, f64), String)> { let mut v: Vec<(bool, &str, (f64, f64))> = sq.iter().flat_map(|s| s.iter()).filter(|w| (w.kind == 9 || w.kind == 8 && m < 40.0) && !w.name.is_empty() && !w.pts.is_empty()).map(|w| (w.kind == 8, &w.name[..], w.pts[0])).collect(); v.sort_by(|a, b| (a.0, a.1).cmp(&(b.0, b.1))); v.dedup_by(|a, b| a.1 == b.1); v.into_iter().map(|p| (p.2, p.1.to_string())).collect() }
pub fn weight(sq: &[Rc<Vec<Way>>]) -> usize { sq.iter().map(|w| w.len() + 1).sum() }
impl Ui {
    /// Draws the streets around `all` in the space given, as close as shows every point.
    pub fn street(&mut self, all: &[(f64, f64)], y: i32, h: i32) -> Option<View> {
        let m: Vec<_> = all.iter().map(|p| merc(p.0, p.1)).collect(); let first = *m.first()?; let b = m.iter().fold((first.0, first.1, first.0, first.1), |b, p| (b.0.min(p.0), b.1.min(p.1), b.2.max(p.0), b.3.max(p.1))); let (w, hf) = (W as f64, h as f64);
        let k = ((w - 180.0) / (b.2 - b.0).max(1e-9)).min((hf - 180.0) / (b.3 - b.1).max(1e-9)).min(3.0e7); let k = 2f64.powf((k.log2() * 2.0).floor() / 2.0); let snap = |v: f64| (v / 64.0).round() * 64.0; let (x0, z0) = (snap((b.0 + b.2) / 2.0 * k - w / 2.0), snap((b.1 + b.3) / 2.0 * k - hf / 2.0)); // moves in steps, so it is not drawn anew for every point
        let sq = self.streets.near((x0 / k, z0 / k), ((x0 + w) / k, (z0 + hf) / k), all); let key = (x0 as i64, z0 as i64, k.to_bits(), weight(&sq)); let v = View { x0, y0: z0, k }; let metres = v.metres(all[0].0);
        if self.streets.flat.as_ref().map_or(true, |f| f.0 != key) { let mut c = Canvas::new(); c.y1 = h.min(H as i32); paint(&mut c, &sq, &v, metres); let mut used: Vec<(i32, i32)> = vec![]; for (p, n) in places(&sq, metres) { let p = v.of(p); let w = f().small.width(&n) / 2; if p.0 > w + 10 && p.0 < W as i32 - w - 10 && p.1 > 40 && p.1 < h - 60 && !used.iter().any(|u| (u.0 - p.0).abs() < 260 && (u.1 - p.1).abs() < 60) { used.push(p); c.text_c(p.0, p.1, &f().small, &n, 0x6B6E7A); } } c.buf.truncate(W * h as usize); self.streets.flat = Some((key, Rc::new(Image { w: W, h: h as usize, px: c.buf }))); }
        let i = self.streets.flat.as_ref().unwrap().1.clone(); for r in 0..h { let to = y + r; if to >= self.cv.y0 && to < self.cv.y1 { self.cv.buf[to as usize * W..][..W].copy_from_slice(&i.px[r as usize * W..][..W]); } } Some(View { x0, y0: z0 - y as f64, k })
    }
    /// What is on the phone, how far around it the map is kept, and the choice of how far.
    pub fn maps(&mut self, st: &St) {
        let a = &st.area; let mut y = self.page("Offline map"); let old = (self.cv.y0, self.cv.y1);
        if let Some(at) = a.at { let mi = if a.miles == 0 { 5.0 } else { a.miles as f64 } * 1.04 / 69.0; let (dx, h) = (mi / at.0.to_radians().cos().max(0.05), 900); let edge = [(at.0 + mi, at.1), (at.0 - mi, at.1), (at.0, at.1 + dx), (at.0, at.1 - dx)]; if let Some(v) = self.street(&edge, y, h) { self.cv.y0 = old.0.max(y); self.cv.y1 = old.1.min(y + h); let p = v.at(at);
            if a.miles > 0 { self.cv.arc(p.0, p.1, (v.at(edge[2]).0 - p.0) * 100 / 104, 3, a.have as f32 / a.all.max(1) as f32, SIGNAL); } self.cv.glow(p.0, p.1, 50, PAPER, 0.6); self.cv.disc(p.0, p.1, 8, PAPER); self.cv.shade(0, y + h - 44, W as i32, 44, 120); self.cv.text_r(MX + CW, y + h - 14, &f().small, "\u{a9} OpenStreetMap contributors", FOG); (self.cv.y0, self.cv.y1) = old; y += h + 24; } }
        y = self.para(MX, y, CW, &f().body, "Keep every street around the phone, ready for when there is no network. The area moves with you.", FOG) + 24;
        for (i, (l, n)) in [("Off", 0), ("15 miles", 15), ("30 miles", 30), ("60 miles", 60)].iter().enumerate() { self.chip(MX + i as i32 * 246, y, 230, l, &format!("mapmiles:{}", n), a.miles == *n); } y += 116;
        if a.miles > 0 && a.all > 0 { let left = a.all - a.have; y = self.row(y, "explore", &if left == 0 { format!("All {} squares are here", a.all) } else { format!("{} of {} squares", a.have, a.all) }, &if !a.note.is_empty() { a.note.clone() } else if left == 0 { "Everything around here works without a network".into() } else { format!("Fetching, one square of 3 by 3 miles at a time. About {} MB more", (left * 85 + 999) / 1000) }, &format!("{}%", a.have * 100 / a.all), ""); } else if !a.note.is_empty() { y = self.note(y, "satellite_alt", "Not started yet", &a.note) + 20; }
        y = self.row(y, "folder", "On this phone", &format!("{} square{}, {:.1} MB. Places you have been to are kept for good", a.files, if a.files == 1 { "" } else { "s" }, a.bytes as f64 / 1e6), "", ""); y = self.row(y, "usb", "Whole states and countries", "A computer can turn a free OpenStreetMap file into thousands of squares and copy them here. The guide is in docs/MAPS.md", "", "");
        if a.files > 0 { y = self.row(y, "delete", "Delete the area", "Places you have been to stay", "", "mapdel"); } y = self.para(MX, y + 24, CW, &f().small, "Squares come from OpenStreetMap's public server, slowly, because volunteers run it. It learns which area you keep. The area is not part of your backup.", FOG); self.end(y + 20)
    }
}
#[test]
fn a_region_is_kept_and_seen_from_far() {
    // seven squares east of Greenwich with one motorway through them, a town, a pond and a lake: the far view has one unbroken road, the town and the lake, and nothing else
    if std::env::var("VELA_MAPS").is_ok() { return; } // somebody's real maps
    let _ = fs::remove_dir_all(root()); for d in ["streets", "area"] { fs::create_dir_all(format!("{}/{}", root(), d)).unwrap(); } let way = |tags: &str, p: &[(f64, f64)]| format!("{{\"type\": \"way\", \"geometry\": [{}], \"tags\": {{{}}}}}", p.iter().map(|p| format!("{{\"lat\": {}, \"lon\": {}}}", p.0, p.1)).collect::<Vec<_>>().join(", "), tags); let road: Vec<(f64, f64)> = (0..800).map(|i| (51.4771, 0.001 + i as f64 * 0.0004)).collect();
    for x in 0..7 { let near: Vec<(f64, f64)> = road.iter().filter(|p| (p.1 / STEP - x as f64 - 0.5).abs() < 1.4).copied().collect(); let t = [way("\"highway\": \"motorway\", \"name\": \"M1\"", &near), way("\"highway\": \"residential\"", &near[..9]), way("\"natural\": \"water\"", &[(51.46, x as f64 * 0.05 + 0.01), (51.461, x as f64 * 0.05 + 0.011), (51.46, x as f64 * 0.05 + 0.012)]), if x == 2 { way("\"natural\": \"water\"", &[(51.455, 0.11), (51.465, 0.12), (51.455, 0.13)]) + "{\"type\": \"node\", \"lat\": 51.47, \"lon\": 0.12, \"tags\": {\"place\": \"town\", \"name\": \"Mill\"}}" } else { String::new() }].join(","); assert!(store(&file((1029, x), x != 3), &pack(&t, (1029, x)))); }
    let all: HashSet<Sq> = held().iter().map(|s| s.0).collect(); assert_eq!(all.len(), 7); assert!(survey(&all) && !survey(&all)); let w = read_far((102, 0)).unwrap(); let n = |k: u8| w.iter().filter(|w| w.kind == k).count(); assert_eq!((n(0), n(3), n(6), n(9), w.len()), (7, 0, 1, 1, 9)); let mut x: Vec<(f64, f64)> = w.iter().filter(|w| w.kind == 0).map(|w| (w.pts[0].0, w.pts.last().unwrap().0)).collect(); x.sort_by(|a, b| a.0.total_cmp(&b.0)); assert!(x.windows(2).all(|x| x[1].0 <= x[0].1 + 1e-7), "{:?}", x);
    let mut s = Streets::default(); let (lo, hi) = (merc(51.6, -0.2), merc(51.3, 0.6)); let v = s.near(lo, hi, &[(51.47, 0.17)]); assert_eq!((v.len(), v[1].iter().filter(|w| w.kind == 3).count(), s.want.len()), (2, 1, 0)); assert_eq!(places(&v, 60.0), [(merc(51.47, 0.12), "Mill".to_string())].map(|p| (places(&v, 60.0)[0].0, p.1)));
    assert!(!have((1029, 5)) && fetch((1029, 5), false) && have((1029, 5)) && !exists(&file((1029, 5), true)), "reached: it moves to the places the phone has been to"); forget(); assert!(have((1029, 5)) && have((1029, 3)) && listed("area", ".map").is_empty()); let left: HashSet<Sq> = listed("streets", ".map").into_iter().map(|s| s.0).collect(); assert!(survey(&left)); assert_eq!(read_far((102, 0)).unwrap().iter().filter(|w| w.kind == 0).count(), 2);
    let v = around((1029, 0), 30); assert_eq!(v[0], (1029, 0)); assert!((280..420).contains(&v.len()), "{}", v.len()); assert!(v.contains(&(1037, 0)) && !v.contains(&(1038, 0)) && v.contains(&(1029, 13)) && !v.contains(&(1029, 14))); assert!(around((1029, 0), 0).is_empty() && around((1799, 0), 60).len() < 30_000); assert_eq!((block((-1, -10)), block((-11, 9))), ((-1, -1), (-2, 0)));
}
#[test]
fn a_square_keeps_its_streets() {
    let t = include_str!("../teststreets.json"); let s = (1029, -1); let d = pack(t, s); let w = unpack(&d, s).expect("opens"); let n = |k: u8| w.iter().filter(|w| w.kind == k).count(); println!("{} bytes from {}: {:?}", d.len(), t.len(), (0..9).map(n).collect::<Vec<_>>()); assert!(n(1) > 0 && n(3) > 3 && n(8) > 0 && n(7) + n(6) > 0);
    let p = (51.4779, -0.0015); let m = unmerc(merc(p.0, p.1)); assert!((m.0 - p.0).abs() < 1e-9 && (m.1 - p.1).abs() < 1e-9); assert_eq!(square(p), s); let (at, name) = w.iter().find(|w| w.kind == 1).map(|w| (unmerc(w.pts[1]), w.name.clone())).unwrap(); assert_eq!(road(&[Rc::new(w)], at), name); for k in 0..d.len().min(3000) { unpack(&d[..k], s); } let mut e = d.clone(); for i in (5..e.len()).step_by(7) { e[i] ^= 0x5A; } unpack(&e, s); pack("{\"type\": \"way\", \"tags\": {\"highway\": \"x", s); pack("\"type\": \"way\"\"lat\": 9e999, \"lon\": --", s);
}
/// Asks the real server for one square and holds it against the one deck/region.py made from the file of the whole country, in VELA_MAPS. Needs busybox, so it runs on the phone.
#[test] #[ignore]
fn the_server_and_the_file_agree() {
    let s = (942, 191); let count = |w: Vec<Way>| -> Vec<usize> { (0..10).map(|k| w.iter().filter(|w| w.kind == k).map(|w| w.pts.len()).sum()).collect() }; let a = count(load(s).expect("region.py made it")); fs::rename(file(s, true), format!("{}.old", file(s, true))).unwrap(); assert!((0..5).any(|i| { std::thread::sleep(Duration::from_secs(i * 4)); fetch(s, true) }), "the server did not answer"); let b = count(load(s).unwrap()); println!("points of each kind\nfile   {:?}\nserver {:?}", a, b); let (x, y): (usize, usize) = (a[..4].iter().sum(), b[..4].iter().sum()); assert!(x.abs_diff(y) * 50 < y, "roads: {} and {}", x, y);
}
