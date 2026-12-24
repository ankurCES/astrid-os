//! Follows small distinctive patches from one preview picture to the next, and moves the named boxes with them.
//! Naming takes about a second, so a new box is placed by where its points were when the picture was taken and where they are now.
use crate::{PH, PW};
const R: i32 = 4; const REACH: i32 = 13; const CELL: usize = 27; // patch half size, how far a point may move between pictures, spacing of points
#[derive(Clone, Debug)] pub struct Pt { pub id: u32, pub x: f32, pub y: f32 }
#[derive(Clone, Debug, PartialEq)] pub struct Seen { pub name: String, pub score: f32, pub b: [f32; 4] }
#[derive(Default)] pub struct Tracker { last: Vec<u8>, pub points: Vec<Pt>, pub boxes: Vec<(Seen, u32)>, next: u32, n: u32 } // boxes carry the picture number they were last confirmed at

fn diff(a: &[u8], b: &[u8], ax: i32, ay: i32, bx: i32, by: i32, stop: u32) -> u32 { let mut s = 0; for dy in -R..=R { let (i, j) = (((ay + dy) * PW as i32 + ax - R) as usize, ((by + dy) * PW as i32 + bx - R) as usize); s += a[i..i + 9].iter().zip(&b[j..j + 9]).map(|(p, q)| p.abs_diff(*q) as u32).sum::<u32>(); if s > stop { break; } } s }
fn inside(x: i32, y: i32, m: i32) -> bool { x >= m && y >= m && x < PW as i32 - m && y < PH as i32 - m }
/// How a set of points moved: from one centre to another, and how much they spread. Middle values, so a few lost points do not matter.
fn motion(p: &[((f32, f32), (f32, f32))]) -> Option<((f32, f32), (f32, f32), f32)> {
    if p.is_empty() { return None; } let mid = |f: &dyn Fn(&((f32, f32), (f32, f32))) -> f32| { let mut v: Vec<f32> = p.iter().map(f).collect(); v.sort_by(|a, b| a.total_cmp(b)); v[v.len() / 2] };
    let (a, d) = ((mid(&|p| p.0 .0), mid(&|p| p.0 .1)), (mid(&|p| p.1 .0 - p.0 .0), mid(&|p| p.1 .1 - p.0 .1))); let b = (a.0 + d.0, a.1 + d.1);
    let mut k: Vec<f32> = p.iter().filter_map(|p| { let r = (p.0 .0 - a.0).hypot(p.0 .1 - a.1); (r > 8.0).then(|| (p.1 .0 - b.0).hypot(p.1 .1 - b.1) / r) }).collect(); k.sort_by(|a, b| a.total_cmp(b)); Some((a, b, if k.len() < 4 { 1.0 } else { k[k.len() / 2].clamp(0.6, 1.6) }))
}
fn carry(b: [f32; 4], m: ((f32, f32), (f32, f32), f32)) -> [f32; 4] { let ((ax, ay), (bx, by), k) = m; [bx + (b[0] - ax) * k, by + (b[1] - ay) * k, b[2] * k, b[3] * k] }
fn within(b: &[f32; 4], x: f32, y: f32) -> bool { x >= b[0] && y >= b[1] && x <= b[0] + b[2] && y <= b[1] + b[3] }
fn overlap(a: &[f32; 4], b: &[f32; 4]) -> f32 { let w = (a[0] + a[2]).min(b[0] + b[2]) - a[0].max(b[0]); let h = (a[1] + a[3]).min(b[1] + b[3]) - a[1].max(b[1]); if w <= 0.0 || h <= 0.0 { 0.0 } else { w * h / (a[2] * a[3] + b[2] * b[3] - w * h) } }

impl Tracker {
    pub fn step(&mut self, g: Vec<u8>) {
        self.n += 1; let old = std::mem::replace(&mut self.last, g); let g = &self.last; let mut moved = vec![]; let mut guess = (0, 0); // most of the motion is the hand, so start from how the last point moved
        if !old.is_empty() { self.points = std::mem::take(&mut self.points).into_iter().filter_map(|p| {
            let (x, y) = (p.x.round() as i32, p.y.round() as i32); let mut best = (u32::MAX, 0, 0);
            for (dx, dy) in std::iter::once(guess).chain((-REACH..=REACH).flat_map(|dy| (-REACH..=REACH).map(move |dx| (dx, dy)))) { if inside(x + dx, y + dy, R + 1) { let s = diff(&old, g, x, y, x + dx, y + dy, best.0); if s < best.0 { best = (s, dx, dy); } } }
            if best.0 > 81 * 16 || !inside(x + best.1, y + best.2, R + 2) { return None; } guess = (best.1, best.2);
            // between whole pixels: the bottom of the curve through the neighbours
            let at = |dx: i32, dy: i32| diff(&old, g, x, y, x + best.1 + dx, y + best.2 + dy, u32::MAX) as f32; let sub = |l: f32, r: f32| { let d = l + r - 2.0 * best.0 as f32; if d > 1.0 { ((l - r) / (2.0 * d)).clamp(-0.5, 0.5) } else { 0.0 } };
            let q = Pt { id: p.id, x: (x + best.1) as f32 + sub(at(-1, 0), at(1, 0)), y: (y + best.2) as f32 + sub(at(0, -1), at(0, 1)) }; moved.push(((p.x, p.y), (q.x, q.y))); Some(q) }).collect(); }
        for (s, _) in &mut self.boxes { let m: Vec<_> = moved.iter().filter(|m| within(&s.b, m.0 .0, m.0 .1)).copied().collect(); if let Some(m) = motion(if m.len() >= 2 { &m } else { &moved }) { s.b = carry(s.b, m); } }
        let n = self.n; self.boxes.retain(|(s, at)| n - at < 24 && s.b[0] + s.b[2] * 0.6 > 0.0 && s.b[1] + s.b[3] * 0.6 > 0.0 && s.b[0] + s.b[2] * 0.4 < PW as f32 && s.b[1] + s.b[3] * 0.4 < PH as f32 && s.b[2] > 6.0 && s.b[3] > 6.0);
        // one point to a cell; an empty cell gets its most distinctive spot: one that looks different from every neighbour
        let mut full = vec![false; (PW / CELL + 1) * (PH / CELL + 1)]; self.points.retain(|p| { let c = &mut full[p.y as usize / CELL * (PW / CELL + 1) + p.x as usize / CELL]; !std::mem::replace(c, true) });
        let turn = n as usize % 3; for cy in 0..PH / CELL { for cx in 0..PW / CELL { if (cx + cy) % 3 != turn || full[cy * (PW / CELL + 1) + cx] { continue; } let mut best = (81 * 7, 0, 0);
            for y in (cy * CELL..(cy + 1) * CELL).step_by(3) { for x in (cx * CELL..(cx + 1) * CELL).step_by(3) { let (x, y) = (x as i32, y as i32); if !inside(x, y, R + 6) { continue; } let s = [(3, 0), (0, 3), (3, 3), (3, -3)].iter().map(|d| diff(g, g, x, y, x + d.0, y + d.1, u32::MAX)).min().unwrap(); if s > best.0 { best = (s, x, y); } } }
            if best.1 > 0 { self.next += 1; self.points.push(Pt { id: self.next, x: best.1 as f32, y: best.2 as f32 }); } } }
    }
    /// New names, for the picture taken when the points stood at `then`.
    pub fn found(&mut self, seen: Vec<Seen>, then: &[Pt]) {
        let pairs: Vec<_> = then.iter().filter_map(|t| self.points.iter().find(|p| p.id == t.id).map(|p| ((t.x, t.y), (p.x, p.y)))).collect(); let n = self.n;
        for mut s in seen { let own: Vec<_> = pairs.iter().filter(|p| within(&s.b, p.0 .0, p.0 .1)).copied().collect(); if let Some(m) = motion(if own.len() >= 3 { &own } else { &pairs }) { s.b = carry(s.b, m); }
            match self.boxes.iter_mut().find(|o| overlap(&o.0.b, &s.b) > 0.35) { Some(o) => { for k in 0..4 { s.b[k] = o.0.b[k] + (s.b[k] - o.0.b[k]) * 0.6; } *o = (s, n); } None => self.boxes.push((s, n)) } } // eased, so a box does not hop when it is confirmed
    }
    /// Lines for the screen, in thousandths of the picture: name|score|x|y|w|h for boxes, then .|x|y for points.
    pub fn show(&self) -> String {
        let (kx, ky) = (1000.0 / PW as f32, 1000.0 / PH as f32); let mut o = String::new(); let mut b: Vec<_> = self.boxes.iter().collect(); b.sort_by_key(|b| std::cmp::Reverse(b.1));
        for (s, _) in b { o.push_str(&format!("{}|{:.2}|{:.0}|{:.0}|{:.0}|{:.0}\n", s.name.replace(['|', '\n'], " "), s.score, s.b[0] * kx, s.b[1] * ky, s.b[2] * kx, s.b[3] * ky)); }
        for p in &self.points { o.push_str(&format!(".|{:.0}|{:.0}\n", p.x * kx, p.y * ky)); } o
    }
}
#[test]
fn boxes_stay_on_things_that_move() {
    // a textured square slides over a textured wall; it is named from a picture that is ten pictures old
    let tex = |x: i32, y: i32, s: i32| { let h = ((x / 5) * 7919 + (y / 5) * 104729 + s).wrapping_mul(2654435761u32 as i32); ((h >> 13) & 127) as u8 + 60 }; let at = |t: i32| (60 + t * 4, 100 + t * 3);
    let scene = |t: i32| -> Vec<u8> { let (sx, sy) = at(t); (0..PH as i32).flat_map(|y| (0..PW as i32).map(move |x| (x, y))).map(|(x, y)| if x >= sx && y >= sy && x < sx + 80 && y < sy + 80 { tex(x - sx, y - sy, 99) } else { tex(x, y, 5) }).collect() };
    let mut t = Tracker::default(); for i in 0..6 { t.step(scene(i)); } let then = t.points.clone(); assert!(then.len() > 60); let named = vec![Seen { name: "box".into(), score: 0.9, b: [at(5).0 as f32, at(5).1 as f32, 80.0, 80.0] }];
    for i in 6..16 { t.step(scene(i)); } t.found(named, &then); for i in 16..26 { t.step(scene(i)); } let b = t.boxes[0].0.b; assert!((b[0] - at(25).0 as f32).abs() < 6.0 && (b[1] - at(25).1 as f32).abs() < 6.0 && (b[2] - 80.0).abs() < 8.0, "{:?} should be at {:?}", b, at(25));
    t.step(vec![0; PW * PH]); t.step(vec![255; PW * PH]); for _ in 0..30 { t.step(vec![9; PW * PH]); } assert!(t.boxes.is_empty() && t.show().is_empty());
}
