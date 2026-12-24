//! The two pictures the phone is built around, both drawn from live data.
//! The block: a city where every tower is a Wi-Fi network, every pin a Bluetooth device, every small cube something on your own network.
//! The globe: land as dots, events as spikes.
use crate::{gfx::*, kinds::tint, radio::{threats, Dev, TOOL}, sys::*, ui::*, world::*};
use std::{f32::consts::TAU, sync::OnceLock};

struct Cam { hor: f32, cx: f32, s: f32 } // horizon row, centre column, scale
const YAW_S: f32 = 0.4794; const YAW_C: f32 = 0.8776; const HIGH: f32 = 4.3; const BACK: f32 = 7.0; // turned 29 degrees, looking down from 4.3 units up and 7 back
impl Cam {
    fn at(&self, x: f32, y: f32, z: f32) -> (f32, f32) { let (rx, rz) = (x * YAW_C - z * YAW_S, x * YAW_S + z * YAW_C); let k = self.s / (rz + BACK).max(0.6); (self.cx + rx * k, self.hor + (HIGH - y) * k) }
    fn depth(x: f32, z: f32) -> f32 { x * YAW_S + z * YAW_C }
}
fn hash(s: &str) -> u32 { s.bytes().fold(2166136261u32, |h, b| (h ^ b as u32).wrapping_mul(16777619)) }
fn grey(v: f32) -> u32 { let v = v.clamp(0.0, 255.0) as u32; v << 16 | (v + v / 24).min(255) << 8 | (v + v / 11).min(255) }
fn ip(p: (f32, f32)) -> (i32, i32) { (p.0 as i32, p.1 as i32) }
/// 0 at the edge of hearing, 1 right beside you. In steps, so towers do not twitch with every reading.
fn near(dbm: i32) -> f32 { ((dbm + 95).clamp(0, 60) / 6) as f32 / 10.0 }

impl Ui {
    fn seg(&mut self, a: (f32, f32), b: (f32, f32), t: f32, c: u32) { let (a, b) = (ip(a), ip(b)); if a.0.max(b.0) < -40 || a.0.min(b.0) > W as i32 + 40 { return; } self.cv.line(a.0, a.1, b.0, b.1, t, c); }
    /// A box standing on the ground: two lit faces, a roof, floors as fine lines.
    fn tower(&mut self, k: &Cam, x: f32, z: f32, r: f32, h: f32, lit: f32, edge: u32) -> (i32, i32) {
        let p = |a: f32, y: f32, b: f32| k.at(x + a * r, y, z + b * r); let (l, m, n) = ((-1.0, -1.0), (1.0, -1.0), (-1.0, 1.0));
        // from this side only the two near faces show
        for (a, b, s) in [(l, m, 1.0), (l, n, 0.55)] { let q = [p(a.0, h, a.1), p(b.0, h, b.1), p(b.0, 0.0, b.1), p(a.0, 0.0, a.1)]; self.cv.poly(&q, grey(lit * s), grey(lit * s * 0.16 + 9.0));
            let floors = (h / 0.16) as i32; for i in 1..floors { let y = h * i as f32 / floors as f32; self.seg(p(a.0, y, a.1), p(b.0, y, b.1), 1.0, grey(lit * s * (0.25 + 0.5 * i as f32 / floors as f32))); } }
        let roof = [p(-1.0, h, -1.0), p(1.0, h, -1.0), p(1.0, h, 1.0), p(-1.0, h, 1.0)]; self.cv.poly(&roof, grey(lit * 1.15), grey(lit * 0.8)); for i in 0..4 { self.seg(roof[i], roof[(i + 1) % 4], 1.4, edge); }
        for c in [l, m, n] { self.seg(p(c.0, h, c.1), p(c.0, 0.0, c.1), 1.4, edge); } ip(k.at(x, h, z))
    }
    fn label(&mut self, taken: &mut Vec<(i32, i32, i32)>, x: i32, y: i32, s: &str, c: u32, must: bool) {
        let s = f().small.fit(s, 300); let w = f().small.width(&s); let g = if must { 56 } else { 26 }; let x = if x + g + w > W as i32 - 12 { x - g - w } else { x + g }; let hit = |t: &Vec<(i32, i32, i32)>, y: i32| t.iter().any(|t| (y - t.1).abs() < 38 && x < t.0 + t.2 + 10 && t.0 < x + w + 10);
        if s.is_empty() || x < 6 || y < self.cv.y0 + 30 || (hit(taken, y) && !must) { return; } taken.push((x, y, w)); self.cv.shade(x - 8, y - 28, w + 16, 40, if must { 200 } else { 96 }); self.cv.text(x, y, &f().small, &s, c);
    }
    /// Draws the block between rows y0 and y1. Fills `spots` so a tap can find what it landed on; returns where the selected thing is.
    pub fn block(&mut self, st: &St, y0: i32, y1: i32, most: usize) -> Option<(i32, i32)> {
        let old = (self.cv.y0, self.cv.y1); self.cv.y0 = old.0.max(y0); self.cv.y1 = old.1.min(y1); if self.cv.y0 >= self.cv.y1 { (self.cv.y0, self.cv.y1) = old; return None; }
        // `aim`: what was picked, or else what the warning on the home screen is about
        let k = Cam { hor: y0 as f32 - 60.0, cx: 520.0, s: (y1 - y0) as f32 * 1.02 }; let on = !st.sys.ssid.is_empty(); let mut sel = None; let aim = if !st.node.is_empty() { st.node.clone() } else if st.screen() == "home" { threats(st).first().and_then(|t| st.devs.iter().find(|d| t.title.starts_with(&d.what) && !d.what.is_empty() && d.icon == t.icon)).map(|d| format!("dev:{}", d.id)).unwrap_or_default() } else { String::new() }; let mut taken = vec![];
        for i in -9..=9 { for j in -5..9 { let fade = |a: f32, b: f32| { let d = Cam::depth(a, b); (1.0 - (d / 9.0).max(-d / 5.5)).clamp(0.0, 1.0) }; let (a, b) = (i as f32, j as f32); for (p, q) in [((a, b), (a, b + 1.0)), ((b, a), (b + 1.0, a))] { let v = fade(p.0, p.1); if v > 0.03 && Cam::depth(p.0, p.1).min(Cam::depth(q.0, q.1)) > -5.8 { self.seg(k.at(p.0, 0.0, p.1), k.at(q.0, 0.0, q.1), 1.0, grey(44.0 * v)); } } } }
        // how loud a thing is decides how far away it stands: two rings to read that by
        for (r, s, at, up) in [(2.4f32, "-65 dBm", 1.15, -16), (3.4, "-80 dBm", 0.45, 8)] { let q = |a: f32| { let (a, b) = (r * a.cos(), -r * a.sin()); k.at(a * YAW_C + b * YAW_S, 0.0, b * YAW_C - a * YAW_S) }; for i in (0..180).step_by(2) { let a = i as f32 * TAU / 180.0; self.seg(q(a), q(a + TAU / 180.0), 1.4, 0x3E4048); } let p = ip(q(at)); self.cv.text_r(p.0 - 14, p.1 + up, &f().small, s, 0x6B6E78); }
        // streets: the way out, from you to your router and on to Astrid
        const HUB: (f32, f32) = (1.5, 0.5); let road = |u: &mut Ui, a: (f32, f32), b: (f32, f32), w: f32, c: u32| { let (dx, dz) = if a.0 == b.0 { (w, 0.0) } else { (0.0, w) }; let q = [(a.0 - dx, a.1 - dz), (a.0 + dx, a.1 + dz), (b.0 + dx, b.1 + dz), (b.0 - dx, b.1 - dz)].map(|p| k.at(p.0, 0.0, p.1)); u.cv.poly(&q, c, c); };
        let way = [(0.0, 0.0), (1.0, 0.0), (1.0, 3.0), (3.0, 3.0), (3.0, 7.5)]; let sky = k.at(3.0, 0.0, 7.5); let astrid = (sky.0 as i32, (y0 + 96).max(sky.1 as i32 - 150));
        if on { const WAY: u32 = 0x7A6A45; for w in way.windows(2) { road(self, w[0], w[1], 0.02, WAY); } road(self, (1.0, 0.5), (1.2, 0.5), 0.02, WAY); if st.sys.tail { for w in [(1.0, 1.0), (4.0, 1.0)].windows(2) { road(self, w[0], w[1], 0.012, 0x4B515E); } } self.seg(sky, (astrid.0 as f32, astrid.1 as f32 + 40.0), 1.6, WAY);
            if st.busy { let len: f32 = way.windows(2).map(|w| (w[1].0 - w[0].0).abs() + (w[1].1 - w[0].1).abs()).sum(); for i in 0..4 { let mut d = ((self.t + i * 350) % 1400) as f32 / 1400.0 * len; for w in way.windows(2) { let l = (w[1].0 - w[0].0).abs() + (w[1].1 - w[0].1).abs(); if d <= l { let r = d / l; let p = k.at(w[0].0 + (w[1].0 - w[0].0) * r, 0.05, w[0].1 + (w[1].1 - w[0].1) * r); self.cv.glow(p.0 as i32, p.1 as i32, 26, SIGNAL, 0.8); self.cv.disc(p.0 as i32, p.1 as i32, 5, SIGNAL); break; } d -= l; } } } }
        // everything that stands on the ground, far things first
        enum T<'a> { Net(&'a Net, bool), Pin(&'a Dev), Cube(&'a Dev), Mast(&'a Dev), Me, Desk, Plane(&'a Plane) }
        let mut all: Vec<(f32, f32, T)> = vec![(0.0, 0.0, T::Me)]; if on { all.push((4.0, 1.0, T::Desk)); }
        let mut used = vec![(1, 0), (0, 0), (-1, -1), (0, -1), (-1, 0), (1, 1)]; let ghost = Net { ssid: st.home.0.clone(), dbm: if st.at_home() { st.sys.dbm } else { -127 }, ..Net::default() }; // home stands here even when it is far away
        let mut nets: Vec<&Net> = st.nets.iter().filter(|n| n.ssid != st.sys.ssid).collect(); if !ghost.ssid.is_empty() && !st.at_home() && !nets.iter().any(|n| st.is_home(n)) { nets.push(&ghost); } nets.sort_by_key(|n| !st.is_home(n)); nets.truncate(14); nets.sort_by_key(|n| hash(&n.ssid));
        if on { let own = st.nets.iter().find(|n| n.ssid == st.sys.ssid).or(if st.at_home() { Some(&ghost) } else { None }); if let Some(n) = own { all.push((HUB.0, HUB.1, T::Net(n, true))); } }
        for n in nets { let h = hash(&n.ssid); let r = 1.2 + 2.6 * (1.0 - near(n.dbm)); let a = (h % 360) as f32 * TAU / 360.0; let want = ((r * a.sin()).floor() as i32, (r * a.cos()).floor() as i32);
            let cell = (0..81).map(|i| (want.0 + i % 9 - 4, want.1 + i / 9 - 4)).filter(|c| !used.contains(c) && (-4..4).contains(&c.0) && (-2..5).contains(&c.1) && Cam::depth(c.0 as f32, c.1 as f32) > -2.2).min_by_key(|c| (c.0 - want.0).pow(2) + (c.1 - want.1).pow(2)); if let Some(c) = cell { used.push(c); all.push((c.0 as f32 + 0.5, c.1 as f32 + 0.5, T::Net(n, false))); } }
        let mut cubes = 0; for d in &st.devs { let h = hash(&d.id); match d.kind {
            "bt" => { let r = 0.55 + 3.6 * (1.0 - near(d.dbm)); let a = (h % 720) as f32 * TAU / 720.0; let (x, z) = (r * a.sin(), r * a.cos()); if Cam::depth(x, z) > -3.6 { all.push((x, z, T::Pin(d))); } }
            "lan" if cubes < 9 => { all.push((1.25 + (cubes % 3) as f32 * 0.42, 1.2 + (cubes / 3) as f32 * 0.42, T::Cube(d))); cubes += 1; } "cell" => all.push((-1.6 - (h % 3) as f32 * 0.7, 4.2 + (h / 7 % 3) as f32 * 0.8, T::Mast(d))), _ => {} } }
        for p in &st.world.planes { let r = (p.km / 74.0).min(1.0) * 5.0; all.push((r * p.bearing.sin(), r * p.bearing.cos(), T::Plane(p))); }
        all.sort_by(|a, b| Cam::depth(b.0, b.1).total_cmp(&Cam::depth(a.0, a.1))); let mut names: Vec<(u8, i32, i32, String, u32)> = vec![]; let mut marker = None; let mut tags: Vec<(i32, i32, i32, &str, u32)> = vec![]; let mut tall = vec![];
        for (x, z, t) in &all { let (x, z) = (*x, *z); let foot = ip(k.at(x, 0.0, z)); if Cam::depth(x, z) < -6.0 { continue; } let mut raise = 0; // room for the home marker under its name
            let (id, top, rank, name, tint) = match t {
                T::Net(n, own) => { let v = near(n.dbm); let picked = st.node == n.ssid; let far = 1.0 - (Cam::depth(x, z) / 11.0).max(0.0); let top = self.tower(&k, x, z, if *own { 0.3 } else { 0.22 + 0.1 * (hash(&n.ssid) >> 9 & 3) as f32 / 3.0 }, 0.35 + 1.75 * v, if *own { 235.0 } else { (70.0 + 90.0 * v) * far }, if picked || *own { PAPER } else { grey((120.0 + 80.0 * v) * far) }); let home = st.is_home(n); let mut top = top; if home { top.1 -= 58; marker = Some(top); raise = 26; } else { tags.push((n.dbm, top.0, top.1 - 24, n.icon, tint(n.icon))); raise = 26; } tall.push((top.0, top.1 - raise)); (n.ssid.clone(), top, if *own || home { 1 } else { 3 }, if home { "Home".into() } else { n.ssid.clone() }, if *own || home { PAPER } else { FOG }) }
                T::Pin(d) => { let mut d2 = (*d).clone(); d2.name = tidy(d); let d = if d.name.is_empty() { *d } else { &d2 }; let v = near(d.dbm); let id = format!("dev:{}", d.id); let c = tint(d.icon); let loud = d.icon == "sell" || d.icon == TOOL; let top = ip(k.at(x, 0.25 + 0.5 * v, z)); self.cv.line(foot.0, foot.1, top.0, top.1, 1.0, mix(VOID, c, if d.name.is_empty() { 50 } else { 100 })); tags.push((d.dbm + if loud { 500 } else if d.name.is_empty() { -60 } else { 0 } - if d.icon == "bluetooth" { 90 } else { 0 }, top.0, top.1, d.icon, c)); (id, top, if d.name.is_empty() { 9 } else { 4 }, d.name.clone(), if loud { c } else { FOG }) }
                T::Cube(d) => { let id = format!("dev:{}", d.id); let top = self.tower(&k, x, z, 0.09, 0.16, 120.0, if st.node == id { PAPER } else { tint(d.icon) }); let top = (top.0, top.1 - 22); tags.push((-40, top.0, top.1, d.icon, tint(d.icon))); (id, top, 5, tidy(d), FOG) }
                T::Mast(d) => { let id = format!("dev:{}", d.id); let (h, c) = (1.9, if st.node == id { PAPER } else { FOG }); let top = ip(k.at(x, h, z)); for s in [-0.16f32, 0.16] { self.seg(k.at(x + s, 0.0, z), k.at(x, h, z), 1.4, c); } for i in 1..5 { let y = h * i as f32 / 5.0; let s = 0.16 * (1.0 - y / h); self.seg(k.at(x - s, y, z), k.at(x + s, y, z), 1.0, 0x55555C); } for r in [12, 22] { self.cv.arc(top.0, top.1, r + 14, 1, 1.0, 0x55555C); } tags.push((-30, top.0, top.1, "cell_tower", tint("cell_tower"))); (id, top, 2, tidy(d), FOG) }
                T::Desk => { let c = if st.sys.tail { STEEL } else { LINE }; let top = self.tower(&k, x, z, 0.2, 0.3, if st.sys.tail { 150.0 } else { 40.0 }, if st.node == "Workstation" { PAPER } else { c }); ("Workstation".into(), top, 2, "Workstation".into(), if st.sys.tail { STEEL } else { FOG }) }
                T::Plane(p) => { let id = format!("air:{}", p.call); let mut top = ip(k.at(x, 1.6 + p.feet as f32 / 30000.0, z)); top.1 = top.1.max(y0 + 40); let c = PAPER; self.cv.line(foot.0, foot.1, top.0, top.1, 1.0, 0x222226); let a = p.track.to_radians() - 0.5; let v = |r: f32, o: f32| (top.0 as f32 + r * (a + o).sin(), top.1 as f32 - r * (a + o).cos() * 0.6); self.cv.poly(&[v(15.0, 0.0), v(10.0, 2.5), v(10.0, -2.5)], c, c); (id, top, 6, p.call.clone(), FOG) }
                T::Me => { let r = 40; let ring = |u: &mut Ui, part: f32, c: u32| for i in 0..(48.0 * part) as i32 { let q = |i: i32| { let a = i as f32 * TAU / 48.0; k.at(0.42 * a.sin(), 0.0, 0.42 * a.cos()) }; u.seg(q(i), q(i + 1), 2.0, c); }; ring(self, 1.0, LINE); ring(self, st.sys.batt as f32 / 100.0, if st.sys.batt <= 15 { BREACH } else { PAPER }); self.cv.line(foot.0, foot.1, foot.0, foot.1 - r, 1.4, MIST); self.cv.glow(foot.0, foot.1 - r, 46, PAPER, 0.5); tags.push((900, foot.0, foot.1 - r, "smartphone", PAPER)); ("me".into(), (foot.0, foot.1 - r), 0, String::new(), PAPER) }
            };
            if aim == id { sel = Some(top); } if top.1 > self.cv.y0 { self.spots.push((top.0, (top.1 + foot.1.min(top.1 + 120)) / 2, format!("node:{}", id))); } names.push((if st.node == id { 0 } else { rank }, top.0, top.1 - raise, name, if st.node == id { PAPER } else { tint }));
        }
        let picked = st.node == "Astrid"; self.cv.glow(astrid.0, astrid.1, 130, SIGNAL, if on { 0.16 } else { 0.0 }); self.cv.mark(astrid.0, astrid.1, 150, if st.busy { Some(self.t as f32 / 2400.0) } else { None }); if picked { sel = Some(astrid); } self.spots.push((astrid.0, astrid.1, "node:Astrid".into())); taken.push((astrid.0 - 90, astrid.1, 180)); taken.push((astrid.0 - 90, astrid.1 - 36, 180)); taken.push((astrid.0 - 90, astrid.1 + 36, 180));
        // marks, the most important first; where they would cover each other the lesser one stays a coloured light
        tags.sort_by_key(|t| -t.0); let mut placed: Vec<(i32, i32)> = marker.into_iter().collect(); let mut left = most.max(8) * 2 + 8; for (_, x, y, icon, c) in tags { if left > 0 && !placed.iter().any(|p| (p.0 - x).abs() < 40 && (p.1 - y).abs() < 40) { left -= 1; placed.push((x, y)); if icon != "bluetooth" { taken.push((x - 14, y + 10, 24)); } self.tag(x, y, 18, icon, c); } else { self.cv.glow(x, y, 16, c, 0.5); self.cv.disc(x, y, 4, c); } }
        if let Some((x, y)) = marker { self.cv.line(x, y, x, y + 58, 1.6, PAPER); self.cv.glow(x, y, 58, PAPER, 0.3); self.cv.disc(x, y, 28, PAPER); self.cv.icon(x, y, false, "home", VOID); taken.push((x - 34, y + 8, 68)); taken.push((x - 34, y + 34, 68)); }
        names.sort_by_key(|n| n.0); let (mut pins, mut nets) = (0, 0); for (rank, x, y, s, c) in names { let (x, y) = if tall.contains(&(x, y)) { ((x - f().small.width(&f().small.fit(&s, 300)) / 2).max(8) - if rank == 0 { 56 } else { 26 }, y - if rank == 0 { 76 } else { 34 }) } else { (x, y) }; if rank == 4 { pins += 1; } if rank == 3 { nets += 1; } if rank < 9 && (rank != 4 || pins <= most) && (rank != 3 || nets <= most + 2) && (rank != 5 || most > 9) { self.label(&mut taken, x, y + 8, &s, c, rank == 0); } }
        (self.cv.y0, self.cv.y1) = old; sel
    }

    /// The globe, turned so that (lon, lat) faces you.
    pub fn globe(&mut self, st: &St, cx: i32, cy: i32, r: i32) -> Option<(i32, i32)> {
        let rf = r as f32; let (sl, cl) = st.lon.to_radians().sin_cos(); let (sp, cp) = st.lat.to_radians().sin_cos();
        let turn = |v: (f32, f32, f32)| { let (x, z) = (v.0 * cl - v.2 * sl, v.0 * sl + v.2 * cl); (x, v.1 * cp - z * sp, v.1 * sp + z * cp) }; let put = |v: (f32, f32, f32), out: f32| (cx as f32 + v.0 * rf * out, cy as f32 - v.1 * rf * out);
        self.cv.glow(cx, cy, r * 6 / 5, 0x20242C, 0.9); self.cv.disc(cx, cy, r, 0x060607); self.cv.arc(cx, cy, r + 1, 1, 1.0, 0x3C3C42);
        for g in 0..12 { let mut last: Option<(f32, f32)> = None; for i in 0..=60 { let v = turn(if g < 6 { ball(i as f32 * 6.0, g as f32 * 30.0 - 75.0) } else { ball((g - 6) as f32 * 30.0 + if i > 30 { 180.0 } else { 0.0 }, if i > 30 { 90.0 - (i - 30) as f32 * 6.0 } else { i as f32 * 6.0 - 90.0 }) }); let p = put(v, 1.0); if v.2 > 0.0 { if let Some(l) = last { self.seg(l, p, 1.0, 0x17171A); } last = Some(p); } else { last = None; } } }
        let e = earth(); for v in &e.land { let v = turn(*v); if v.2 > 0.0 { let p = put(v, 1.0); let c = grey(46.0 + 90.0 * v.2); self.cv.rect(p.0 as i32 - 1, p.1 as i32 - 1, 2, 2, c); } }
        for l in &e.coast { let mut last: Option<(f32, f32)> = None; for v in l { let v = turn(*v); if v.2 > 0.0 { let p = put(v, 1.0); if let Some(q) = last { self.seg(q, p, 1.0, grey(70.0 + 90.0 * v.2)); } last = Some(p); } else { last = None; } } }
        for (at, c, s) in st.world.ships.iter().map(|s| ((s.lon, s.lat), 0x6FA8DC, 2)).chain(st.world.far.iter().map(|f| ((f.lon, f.lat), PAPER, 3))) { let v = turn(ball(at.0, at.1)); if v.2 > 0.0 { let p = put(v, 1.0); self.cv.disc(p.0 as i32, p.1 as i32, s, c); } }
        let mut sel = None; for (i, ev) in st.world.events.iter().enumerate().rev() { let v = turn(ball(ev.lon, ev.lat)); let picked = st.event == Some(i); let c = if picked { PAPER } else if ev.sev > 0.55 { SIGNAL } else { STEEL }; let far = 1.02 + 0.05 + ev.sev * 0.24; if v.2 < 0.0 { continue; }
            let (a, b) = (put(v, 1.0), put(v, far)); self.seg(a, b, if picked { 2.4 } else { 1.4 }, c); self.cv.glow(a.0 as i32, a.1 as i32, 14 + (ev.sev * 22.0) as i32, c, 0.55); self.cv.disc(a.0 as i32, a.1 as i32, if picked { 6 } else { 3 }, c); if picked { self.cv.lock(a.0 as i32 - 32, a.1 as i32 - 32, 64, 64, 18, c); } self.spots.push((a.0 as i32, a.1 as i32, format!("event:{}", i))); if picked { sel = Some(ip(a)); } }
        if let Some((la, lo)) = st.world.here { let v = turn(ball(lo, la)); if v.2 > 0.0 { let p = ip(put(v, 1.0)); self.cv.glow(p.0, p.1, 30, PAPER, 0.6); self.cv.disc(p.0, p.1, 5, PAPER); self.cv.arc(p.0, p.1, 15, 2, 1.0, PAPER); } }
        if let Some((la, lo)) = st.world.iss { let v = turn(ball(lo, la)); let p = put(v, 1.07); if v.2 > 0.0 || (p.0 - cx as f32).hypot(p.1 - cy as f32) > rf { self.cv.disc(p.0 as i32, p.1 as i32, 4, STEEL); self.cv.text(p.0 as i32 + 14, p.1 as i32 + 10, &f().small, "ISS", STEEL); } }
        sel
    }
}
/// A readable name for something on your network: some announce a serial number instead of one.
pub fn tidy(d: &Dev) -> String { let digits = d.name.chars().filter(|c| c.is_ascii_hexdigit()).count(); if d.name.is_empty() || (d.name.len() > 14 && digits * 10 > d.name.len() * 8) { d.what.clone() } else { d.name.split_whitespace().filter(|w| !(w.len() > 11 && w.chars().all(|c| c.is_ascii_hexdigit()))).collect::<Vec<_>>().join(" ") } }
fn ball(lon: f32, lat: f32) -> (f32, f32, f32) { let ((so, co), (sa, ca)) = (lon.to_radians().sin_cos(), lat.to_radians().sin_cos()); (ca * so, sa, ca * co) }
struct Earth { land: Vec<(f32, f32, f32)>, coast: Vec<Vec<(f32, f32, f32)>> }
fn earth() -> &'static Earth {
    static E: OnceLock<Earth> = OnceLock::new(); E.get_or_init(|| { let b: &[u8] = include_bytes!("world.bin"); let mut land = vec![]; let i16_ = |i: usize| i16::from_le_bytes([b[i], b[i + 1]]);
        for r in 0..150usize { let lat = 90.0 - (r as f32 + 0.5) * 1.2; let step = (1.0 / lat.to_radians().cos().max(0.05)).round().max(1.0) as usize; for c in (0..300).step_by(step) { let k = r * 300 + c; if b[k / 8] >> (k % 8) & 1 == 1 { land.push(ball(-180.0 + (c as f32 + 0.5) * 1.2, lat)); } } } // fewer near the poles, so dots stay evenly spread
        let mut coast = vec![]; let mut i = 5625; while i + 2 <= b.len() { let n = i16_(i) as usize; i += 2; coast.push((0..n).map(|k| ball(i16_(i + k * 4) as f32 / 90.0, i16_(i + k * 4 + 2) as f32 / 90.0)).collect()); i += n * 4; } Earth { land, coast } })
}
