//! The screen lock: a passcode, a pattern, or a cube whose answer is another one every time. The passcode is always there as well: it opens
//! the phone after a restart and after five wrong tries, and nothing here changes without it.
//!
//! The cube has 27 digits in three layers. Like a sudoku, each of its nine slices (three layers, three rows, three columns) holds 1 to 9 once.
//! What its owner knows is 4 to 6 places in order and a number to add; past 9 it starts again at 1. Someone who sees only the digits typed has
//! nothing for next time. Someone who films cube and digits gets in within five tries in 11 of 100 cases (4 places; 8 with 5, 4 with 6), after two films in about 8 of 10:
//! no lock of this kind can do better, because every answer tells something about the secret.
use crate::{gfx::*, sys::*, ui::*};
use std::{fs::{self, OpenOptions}, io::{Read, Write}, os::unix::fs::OpenOptionsExt, path::Path, time::{Duration, Instant}};
#[allow(dead_code)] #[path = "../../vela-agent/src/crypt.rs"] mod crypt;

const TURNS: u32 = if cfg!(test) { 20 } else { 20_000 }; // about a tenth of a second on the phone. ponytail: slows down guessing from a stolen file, but 4 digits stay 4 digits; tie the vault's key to the passcode if that has to hold
pub type Cube = [u8; 27]; // layer * 9 + row * 3 + column, digits 1 to 9

// ---- what is kept. Passcode and pattern only as slow hashes; the cube has to be known to be checked, so it lies in the encrypted vault
fn place(n: &str) -> String { if cfg!(test) { return format!("{}/astrid-lock-{}/{}", std::env::temp_dir().display(), std::process::id(), n); } match n { "cube" => "/var/vault/Lock/cube", "lock" => "/var/vela/lock", _ => "/run/locked" }.into() }
fn write(n: &str, text: &str) -> bool {
    let p = place(n); let new = format!("{}.new", p); if let Some(d) = Path::new(&p).parent() { let _ = fs::create_dir_all(d); } let _ = fs::remove_file(&new);
    OpenOptions::new().write(true).create_new(true).mode(0o600).open(&new).and_then(|mut f| { f.write_all(text.as_bytes())?; f.sync_all() }).is_ok() && fs::rename(&new, &p).is_ok()
}
fn get(k: &str) -> String { read(&place("lock")).lines().find_map(|l| l.strip_prefix(k)?.strip_prefix('=').map(|v| v.to_string())).unwrap_or_default() }
fn put(k: &str, v: &str) -> bool { let mut t: String = read(&place("lock")).lines().filter(|l| l.split('=').next() != Some(k)).map(|l| format!("{}\n", l)).collect(); t += &format!("{}={}\n", k, v); write("lock", &t) }
fn dice(n: usize) -> Vec<u8> { let mut b = vec![0; n]; fs::File::open("/dev/urandom").and_then(|mut f| f.read_exact(&mut b)).expect("no random numbers"); b }
fn hex(b: &[u8]) -> String { b.iter().map(|x| format!("{:02x}", x)).collect() }
/// PBKDF2 with HMAC-SHA256, one block.
fn slow(code: &str, salt: &[u8], turns: u32) -> [u8; 32] {
    let pad = |x: u8| { let mut k = vec![x; 64]; for (a, b) in k.iter_mut().zip(code.bytes()) { *a ^= b; } k }; let (i, o) = (pad(0x36), pad(0x5c)); let mac = |m: &[u8]| crypt::sha256(&[&o[..], &crypt::sha256(&[&i[..], m].concat())].concat());
    let mut u = mac(&[salt, &[0, 0, 0, 1]].concat()); let mut t = u; for _ in 1..turns { u = mac(&u); for (a, b) in t.iter_mut().zip(u) { *a ^= b; } } t
}
fn set_code(which: &str, code: &str) -> bool { let salt = hex(&dice(16)); put(which, &format!("{}:{}:{}", TURNS, salt, hex(&slow(code, salt.as_bytes(), TURNS)))) }
fn right(which: &str, code: &str) -> bool { let v = get(which); let p: Vec<&str> = v.split(':').collect(); p.len() == 3 && p[2].len() == 64 && code.len() <= 64 && p[0].parse().map_or(false, |n| hex(&slow(code, p[1].as_bytes(), n)) == p[2]) }
/// The lock in use: "" for none. Anything unclear counts as locked with the passcode.
pub fn kind() -> &'static str { if read(&place("lock")).is_empty() { return ""; } match get("kind").as_str() { "pattern" if !get("pattern").is_empty() => "pattern", "cube" if secret().is_some() => "cube", _ => "pin" } }
fn secret() -> Option<(Vec<usize>, u8)> { let t = read(&place("cube")); let (a, b) = t.trim().split_once('+')?; let v: Vec<usize> = a.split(',').map(|x| x.parse().ok().filter(|n| *n < 27)).collect::<Option<_>>()?; let n = b.parse().ok()?; ((4..=6).contains(&v.len()) && (1..=8).contains(&n)).then_some((v, n)) }
fn mark(on: bool) { if on { let _ = fs::write(place("locked"), ""); if !cfg!(test) { std::thread::spawn(|| run("fuser", &["-k", "/dev/ttyGS0"])); } } else { let _ = fs::remove_file(place("locked")); } } // the mark first, see os/rootfs/init
fn pause(wrong: u32) -> u64 { if wrong == 0 || wrong % 5 != 0 { 0 } else { (30u64 << (wrong / 5 - 1).min(7)).min(3600) } }

// ---- the cube
/// A new cube, every possible one as likely as any other: each digit gets one place in each layer, in three different rows and columns.
fn deal() -> Cube {
    let mut pool = vec![]; let mut die = |n: u16| loop { let b = pool.pop().unwrap_or_else(|| { pool = dice(4096); pool.pop().unwrap() }) as u16; if b < 256 / n * n { return (b % n) as usize; } };
    let mut d: Vec<u8> = (1..=9).collect(); for i in (1..9).rev() { d.swap(i, die(i as u16 + 1)); }
    loop {
        let mut c = [0; 27]; for i in 0..9 { let (r, k, s, t) = (i / 3, i % 3, 1 + die(2), 1 + die(2)); c[i] = d[i]; c[9 + (r + s) % 3 * 3 + (k + t) % 3] = d[i]; c[18 + (r + 3 - s) % 3 * 3 + (k + 3 - t) % 3] = d[i]; }
        if !c.contains(&0) { return c; }
    }
}
fn answer(c: &Cube, places: &[usize], add: u8) -> String { places.iter().map(|p| ((c[*p] + add - 1) % 9 + 1).to_string()).collect() }

// ---- the lock itself, and setting it up
#[derive(Default)]
pub struct Lock {
    pub on: bool, pub way: &'static str, // locked, and what opens it now
    pub step: &'static str, // setting up: "old" the passcode first, "new", "again", "draw", "redraw", "places", "number", "try"
    pub typed: String, pub note: String, pub cube: Vec<u8>, pub picks: Vec<usize>, pub add: u8, pub hint: bool, pub finger: Option<(i32, i32)>, only: bool, first: String, want: String, wait: Option<Instant>, // only: nothing but the passcode, after a restart and after five wrong tries
}
impl Lock {
    pub fn up(&self) -> bool { self.on || !self.step.is_empty() }
    pub fn dots(&self) -> bool { self.up() && (self.step.ends_with("draw") || self.step.is_empty() && self.way == "pattern") }
    fn cubed(&self) -> Option<Cube> { self.cube[..].try_into().ok() }
    fn clear(&mut self) { self.typed.clear(); self.note.clear(); self.hint = false; self.finger = None; self.cube = deal().to_vec(); }
    /// When the UI starts. A passcode kept as text by an older version is taken over and its text removed.
    pub fn start() -> Lock {
        let old = setting("pin"); if !old.is_empty() && (kind() != "" || set_code("pin", &old)) { set_setting("pin", ""); }
        let mut l = Lock::default(); if kind() != "" { l.only = true; l.close(); let n = get("wrong").parse().unwrap_or(0); l.hold(n); } else { mark(false); } l
    }
    /// The screen went off, or came on again: a new cube either way.
    pub fn close(&mut self) { self.step = ""; self.picks.clear(); let k = kind(); if k.is_empty() { return; } if !self.on { self.on = true; mark(true); } self.way = if self.only { "pin" } else { k }; if self.waits() == 0 { self.clear(); } self.typed.clear(); }
    fn waits(&self) -> u64 { self.wait.map_or(0, |t| t.saturating_duration_since(Instant::now()).as_secs()) }
    fn hold(&mut self, wrong: u32) { let s = pause(wrong); if s > 0 { self.wait = Some(Instant::now() + Duration::from_secs(s)); self.only = true; self.way = "pin"; self.note = format!("Too many tries. Wait {}", if s < 60 { "30 seconds".into() } else if s < 120 { "a minute".to_string() } else { format!("{} minutes", s / 60) }); } }
    /// A key, a dot or a button. Returns what to tell the user, if anything.
    pub fn press(&mut self, k: &str) -> &'static str {
        if self.waits() > 0 && (self.on || self.step == "old") && k != "cancel" { return ""; } if !self.hint { self.note.clear(); } let (k, v) = k.split_once(':').unwrap_or((k, "")); let n = v.parse::<usize>().unwrap_or(99);
        match k {
            "del" => { self.typed.pop(); } "pass" => { self.way = "pin"; self.clear(); } "way" if !self.only => { self.way = kind(); self.clear(); } "cancel" if !self.on => { self.step = ""; self.clear(); }
            "set" if !self.on => { self.clear(); self.want = v.into(); self.step = if kind().is_empty() { "new" } else { "old" }; }
            "pick" if self.step == "places" && n < 27 => if self.picks.last() == Some(&n) { self.picks.pop(); } else if self.picks.contains(&n) { self.note = "That place is taken. Choose another one".into(); } else if self.picks.len() < 6 { self.picks.push(n); }
            "next" if self.step == "places" && self.picks.len() >= 4 => self.step = "number",
            "add" if self.step == "number" && (1..=8).contains(&n) => { self.add = n as u8; self.clear(); self.step = "try"; }
            "ok" => { let t = std::mem::take(&mut self.typed); if !t.is_empty() { return self.done(t); } }
            d if d.len() == 1 && self.typed.len() < 12 => self.typed.push_str(d), _ => {}
        } ""
    }
    /// The finger on the dots; `down` is false when it leaves.
    pub fn draw(&mut self, x: i32, y: i32, down: bool) -> &'static str {
        if self.waits() > 0 { return ""; } if self.finger.is_none() { self.typed.clear(); self.note.clear(); } let (a, b) = self.finger.unwrap_or((x, y)); let n = ((x - a).abs().max((y - b).abs()) / 20).max(1);
        for i in 1..=n { let (p, q) = (a + (x - a) * i / n, b + (y - b) * i / n); if let Some(d) = (0..9).find(|d| { let (u, v) = dot(*d); (u - p).pow(2) + (v - q).pow(2) < 95 * 95 }) { self.touch(d); } }
        self.finger = Some((x, y)); if down { return ""; } self.finger = None; let t = std::mem::take(&mut self.typed); if t.len() < 2 { "" } else { self.done(t) }
    }
    fn touch(&mut self, d: i32) { // a dot that is jumped over counts too
        let has = |t: &str, d: i32| t.contains(&(d + 1).to_string()); if has(&self.typed, d) { return; }
        if let Some(l) = self.typed.chars().last().and_then(|c| c.to_digit(10)).map(|c| c as i32 - 1) { let (r, c) = (l / 3 + d / 3, l % 3 + d % 3); if r % 2 == 0 && c % 2 == 0 && !has(&self.typed, r / 2 * 3 + c / 2) { self.typed += &(r / 2 * 3 + c / 2 + 1).to_string(); } }
        self.typed += &(d + 1).to_string();
    }
    fn done(&mut self, t: String) -> &'static str {
        let bad = "Could not save it";
        match self.step {
            "new" | "draw" => if t.len() < 4 { self.note = format!("Use at least 4 {}", if self.step == "new" { "digits" } else { "dots" }); } else { self.first = t; self.step = if self.step == "new" { "again" } else { "redraw" }; },
            "again" | "redraw" => { let pin = self.step == "again"; if t != std::mem::take(&mut self.first) { self.step = if pin { "new" } else { "draw" }; self.note = "They did not match. Start again".into(); } else if !set_code(if pin { "pin" } else { "pattern" }, &t) { self.step = ""; return bad; } else if !pin { return self.choose("pattern"); } else if self.want == "new" { self.step = ""; return "Passcode changed"; } else { return self.go_on(); } }
            "try" => { let Some(c) = self.cubed() else { return bad }; let good = answer(&c, &self.picks, self.add) == t; if good && self.hint { self.clear(); self.note = "Right. Once more, without help".into(); } else if good { let s = format!("{}+{}\n", self.picks.iter().map(|p| p.to_string()).collect::<Vec<_>>().join(","), self.add); self.picks.clear(); if !write("cube", &s) { self.step = ""; return bad; } return self.choose("cube"); }
                else { self.hint = true; let see: String = self.picks.iter().map(|p| c[*p].to_string()).collect(); self.note = format!("Your places show {}. Plus {} makes {}", spaced(&see), self.add, spaced(&answer(&c, &self.picks, self.add))); } }
            _ => { // the lock, or the passcode before a change
                let way = if self.on { self.way } else { "pin" }; let good = match way { "cube" => secret().zip(self.cubed()).map_or(false, |((p, n), c)| answer(&c, &p, n) == t), w => right(w, &t) };
                if good { if get("wrong") != "" && get("wrong") != "0" { put("wrong", "0"); } self.wait = None; self.only = false; self.clear(); if self.on { self.on = false; mark(false); } else { return self.go_on(); } }
                else { let n = get("wrong").parse::<u32>().unwrap_or(0) + 1; put("wrong", &n.to_string()); self.clear(); self.note = match way { "pin" => "Wrong passcode", "pattern" => "Wrong pattern", _ => "Not right. Here is a new cube" }.into(); self.hold(n); }
            }
        } ""
    }
    fn choose(&mut self, k: &str) -> &'static str { self.step = ""; if !put("kind", k) { return "Could not save it"; } match k { "pattern" => "Pattern is on", "cube" => "Cube is on", _ => "Passcode is on" } }
    /// The passcode was right, or has just been made: on to what was asked for.
    fn go_on(&mut self) -> &'static str { self.clear(); match self.want.as_str() { "off" => { self.step = ""; for n in ["lock", "cube"] { let _ = fs::remove_file(place(n)); } if kind().is_empty() { "The screen lock is off" } else { "Could not turn it off" } } "new" => { self.step = "new"; "" } "pattern" => { self.step = "draw"; "" } "cube" => { self.picks.clear(); self.step = "places"; "" } _ => self.choose("pin") } }
}
#[cfg(test)] pub fn sample() -> Vec<u8> { deal().to_vec() }
fn spaced(s: &str) -> String { s.chars().map(|c| c.to_string()).collect::<Vec<_>>().join("  ") }

// ---- how it looks
fn dot(i: i32) -> (i32, i32) { (540 + (i % 3 - 1) * 290, 1180 + (i / 3 - 1) * 290) }
impl Ui {
    pub fn lock_screen(&mut self, st: &St) {
        let l = &st.lock; let e = self.cv.text(MX - 8, 286, &f().clock, &clock(), PAPER); self.cv.text(e + 14, 286, &f().body, ampm(), FOG); self.cv.text(MX, 346, &f().body, &date(), MIST); if l.on { self.cv.mark(W as i32 - MX - 80, 240, 160, None); self.cv.text_r(MX + CW, 346, &f().small, "No emergency calls", FOG); }
        let what = if l.on { l.way } else { match l.step { "draw" | "redraw" => "pattern", "places" | "number" | "try" => "cube", _ => "pin" } };
        let ask = match l.step { "new" => "Choose a passcode, 4 digits or more", "again" => "Enter it once more", "old" => "Enter your passcode first", "draw" => "Draw a line through 4 dots or more", "redraw" => "Draw it once more", "places" => "", "number" => "", "try" => "Try it: type your digits", _ => match what { "pattern" => "Draw your pattern", "cube" => "", _ => "Enter your passcode" } };
        let (text, tone) = if l.note.is_empty() { (ask, MIST) } else { (&l.note[..], if l.hint || l.note.starts_with("Right") { PAPER } else { BREACH }) };
        match (what, l.step) {
            (_, "places") => {
                let y = self.para(MX, 400, CW, &f().body, if l.note.is_empty() { "Touch 4 to 6 places in an order you will remember. Their digits change every time, the places stay." } else { &l.note }, if l.note.is_empty() { MIST } else { BREACH }); self.cube(l, y + 40, 1830, true); let n = l.picks.len();
                self.cv.text_c(540, 1896, &f().small, &match n { 0 => "None yet".into(), 6 => "6 places".to_string(), n => format!("{} place{}", n, if n == 1 { "" } else { "s" }) }, FOG); if n >= 4 { self.button(MX, 1922, CW, "Next", "lock:next", PAPER); }
            }
            (_, "number") => { self.para(MX, 420, CW, &f().body, "Now a number to add. You type each digit you see plus this number. Past 9 it starts again at 1: with 3, an 8 becomes 2.", MIST); for i in 1..=8 { let (x, y) = (540 + (if i > 6 { (i - 7) * 2 - 1 } else { ((i - 1) % 3 - 1) * 2 }) * 145, 900 + (i - 1) / 3 * 270); self.big(x, y, 112, &i.to_string(), &format!("lock:add:{}", i)); } }
            ("cube", _) => { self.cube(l, 400, 1220, l.hint); self.cv.text_c(540, 1276, &f().body, text, tone); self.typed(l, if text.is_empty() { 1276 } else { 1318 }, 4); self.keys(l, 1424, 184, 84, false); }
            ("pattern", _) => {
                self.cv.text_c(540, 780, &f().body, text, tone); self.hit(0, 860, W as i32, 640 + 240, "dots"); let at: Vec<(i32, i32)> = l.typed.bytes().map(|b| dot(b as i32 - 49)).collect();
                for w in at.windows(2) { self.cv.line(w[0].0, w[0].1, w[1].0, w[1].1, 6.0, PAPER); } if let (Some(a), Some(b)) = (at.last(), l.finger) { self.cv.line(a.0, a.1, b.0, b.1, 6.0, MIST); }
                for i in 0..9 { let (x, y) = dot(i); let on = at.contains(&(x, y)); self.cv.hex(x, y, if on { 58 } else { 44 }, if on { PAPER } else { EDGE }, GLASS); self.cv.gem(x, y, 14, if on { PAPER } else { FOG }); }
            }
            _ => { self.cv.text_c(540, 780, &f().body, text, tone); self.typed(l, 870, 4); self.keys(l, 1090, 236, 112, true); }
        }
        if !l.on { self.button(MX, 2070, CW, "Cancel", "lock:cancel", SLAB); } else if l.way != "pin" { self.button(MX, 2070, CW, "Use the passcode", "lock:pass", SLAB); } else if !l.only && ["cube", "pattern"].contains(&kind()) { self.button(MX, 2070, CW, if kind() == "cube" { "Use the cube" } else { "Use the pattern" }, "lock:way", SLAB); }
    }
    fn typed(&mut self, l: &Lock, y: i32, least: usize) { let n = l.typed.len().max(least) as i32; for i in 0..n { let x = 540 - (n - 1) * 30 + i * 60; self.cv.gem(x, y, 16, if (i as usize) < l.typed.len() { PAPER } else { EDGE }); if i as usize >= l.typed.len() { self.cv.gem(x, y, 13, VOID); } } }
    fn big(&mut self, x: i32, y: i32, r: i32, s: &str, act: &str) { let p = self.hit(x - 145, y - r, 290, 2 * r, act); self.cv.hex(x, y, r, if p { PAPER } else { EDGE }, if p { PAPER } else { GLASS }); self.cv.text_c(x, y + 22, &f().h1, s, if p { VOID } else { PAPER }); }
    fn keys(&mut self, l: &Lock, y0: i32, step: i32, r: i32, zero: bool) {
        for i in 0..12 { let (x, y) = (540 + (i % 3 - 1) * 290, y0 + i / 3 * step); let (k, icon) = match i { 9 => ("del".to_string(), "backspace"), 10 if zero => ("0".into(), ""), 10 => continue, 11 => ("ok".into(), if l.on { "lock_open" } else { "check" }), i => ((i + 1).to_string(), "") }; let act = format!("lock:{}", k);
            if icon.is_empty() { self.big(x, y, r, &k, &act); continue; } let p = self.hit(x - 145, y - step / 2, 290, step, &act); if p { self.cv.hex(x, y, r, PAPER, PAPER); } self.cv.icon(x, y, false, icon, if p { VOID } else if i == 9 { FOG } else { PAPER }); }
    }
    /// Three floating layers seen from the front and above. `show` marks the chosen places; the lock never does.
    fn cube(&mut self, l: &Lock, y0: i32, y1: i32, show: bool) {
        let Some(c) = l.cubed() else { return }; let step = (y1 - y0) as f32 / 3.0; let (h, deep) = (step * 0.76, step * 0.09);
        let at = |z: i32, u: f32, v: f32| { let t = v / 3.0; let t = t * (0.86 + 0.14 * t); (540.0 + (u / 1.5 - 1.0) * (318.0 + 122.0 * t), y0 as f32 + z as f32 * step + t * h) }; let i = |p: (f32, f32)| (p.0 as i32, p.1 as i32);
        for (u, v) in [(0.0, 0.0), (3.0, 0.0), (0.0, 3.0), (3.0, 3.0)] { let (a, b) = (i(at(0, u, v)), i(at(2, u, v))); self.cv.line(a.0, a.1, b.0, b.1, 1.6, LINE); } // the edges that hold it together
        for z in 0..3 {
            let (a, b, q, d) = (at(z, 0.0, 0.0), at(z, 3.0, 0.0), at(z, 3.0, 3.0), at(z, 0.0, 3.0)); self.cv.poly(&[d, q, (q.0, q.1 + deep), (d.0, d.1 + deep)], 0x30323A, 0x15161A); self.cv.poly(&[a, b, q, d], 0x0A0B0D, 0x1B1D22);
            for r in 0..3 { for k in 0..3 { let n = (z * 9 + r * 3 + k) as usize; let (u, v) = (k as f32, r as f32); let p = [at(z, u + 0.03, v + 0.05), at(z, u + 0.97, v + 0.05), at(z, u + 0.97, v + 0.95), at(z, u + 0.03, v + 0.95)]; let nth = l.picks.iter().position(|x| *x == n).filter(|_| show);
                let press = l.step == "places" && { let (a, b) = (i(p[3]), i(p[1])); self.hit(a.0, i(p[0]).1, b.0 - a.0, a.1 - i(p[0]).1, &format!("lock:pick:{}", n)) }; if nth.is_some() || press { self.cv.poly(&p, PAPER, MIST); }
                let m = i(at(z, u + 0.5, v + 0.5)); let fo = if step > 380.0 { &f().h1 } else { &f().h2 }; self.cv.text_c(m.0, m.1 + fo.size * 36 / 100, fo, &c[n].to_string(), if nth.is_some() || press { VOID } else { PAPER }); if let Some(k) = nth { let e = i(at(z, u + 0.88, v + 0.42)); self.cv.text_c(e.0, e.1, &f().small, &(k + 1).to_string(), 0x55555C); } } }
            for j in 0..=3 { let (a, b) = (i(at(z, j as f32, 0.0)), i(at(z, j as f32, 3.0))); self.cv.line(a.0, a.1, b.0, b.1, 1.6, EDGE); let (a, b) = (i(at(z, 0.0, j as f32)), i(at(z, 3.0, j as f32))); self.cv.line(a.0, a.1, b.0, b.1, 1.6, EDGE); }
        }
    }
    pub fn lock_page(&mut self) {
        let k = kind(); let y = self.page("Screen lock"); let mut y = self.para(MX, y, CW, &f().body, "What opens the phone when the screen wakes.", MIST) + 20;
        for (w, icon, n, s) in [("", "lock_open", "None", "Whoever holds the phone can use it"), ("pin", "lock", "Passcode", "4 digits or more"), ("pattern", "trending_up", "Pattern", "A line through dots. Finger marks on the glass can give it away"), ("cube", "dashboard", "Cube", "Digits that change every time. Only you know which places count, and what to add")] { let on = k == w; y = self.row(y, icon, n, s, if on { "In use" } else { "" }, &if on && w != "cube" && w != "pattern" { String::new() } else { format!("lock:set:{}", if w.is_empty() { "off" } else { w }) }); }
        if !k.is_empty() { y = self.heading("Backup", y); y = self.row(y, "lock", "Change the passcode", "Asked after a restart, after five wrong tries, and before any change here", "", "lock:set:new"); }
        let y = self.note(y + 30, "usb", "While the phone is locked", "The USB console is closed and Astrid does not listen to the power key. This phone cannot make emergency calls."); self.end(y + 30)
    }
}

#[test]
fn opens_only_for_its_owner() {
    assert_eq!(hex(&slow("password", b"salt", 1)), "120fb6cffcf8b32c43e7225256c4f837a86548c92ccc35480805987cb70be17b"); assert_eq!(hex(&slow("password", b"salt", 4096)), "c5e478d59288c841aa530db6845c4c8d962893a001ce4e11a4963873aa98134a");
    // every slice holds 1 to 9 once, no two cubes in a row are the same, and every digit turns up at every place
    let mut seen = [[0u32; 10]; 27]; let mut last = [0; 27]; for _ in 0..1500 { let c = deal(); assert!(c != last); last = c; for (i, d) in c.iter().enumerate() { seen[i][*d as usize] += 1; } for s in 0..9 { let mut v: Vec<u8> = (0..27).filter(|i| [i / 9, i / 3 % 3, i % 3][s / 3] == s % 3).map(|i| c[i]).collect(); v.sort(); assert_eq!(v, [1, 2, 3, 4, 5, 6, 7, 8, 9]); } }
    for p in seen { for d in &p[1..] { assert!((100..240).contains(d), "a digit is too often or too rarely in one place: {}", d); } }
    let mut c = [1u8; 27]; for (p, d) in [(0, 4), (4, 9), (26, 1), (20, 7)] { c[p] = d; } assert_eq!(answer(&c, &[0, 4, 26, 20], 2), "6239");
    assert_eq!([0, 1, 4, 5, 6, 10, 15, 40, 400].map(pause), [0, 0, 0, 30, 0, 60, 120, 3600, 3600]);

    let _ = fs::remove_dir_all(Path::new(&place("lock")).parent().unwrap()); let there = |n: &str| Path::new(&place(n)).exists(); let say = |l: &mut Lock, s: &str| { let mut t = ""; for k in s.split(' ') { t = l.press(k); } t }; let line = |l: &mut Lock, d: &[i32]| { let mut t = ""; for (i, n) in d.iter().enumerate() { let (x, y) = dot(*n); t = l.draw(x, y, i + 1 < d.len()); } t };
    let mut l = Lock::start(); assert!(!l.up() && kind() == ""); l.close(); assert!(!l.on && !there("locked"));
    // the first lock is always a passcode, whatever was asked for
    say(&mut l, "set:cube"); assert_eq!(l.step, "new"); say(&mut l, "1 2 ok"); assert!(l.step == "new" && !l.note.is_empty()); say(&mut l, "1 2 3 4 ok 1 2 3 5 ok"); assert_eq!(l.step, "new"); say(&mut l, "2 4 6 0 ok 2 4 6 0 ok"); assert!(l.step == "places" && kind() == "pin");
    assert!(!read(&place("lock")).contains("2460")); { use std::os::unix::fs::PermissionsExt; assert_eq!(fs::metadata(place("lock")).unwrap().permissions().mode() & 0o777, 0o600); }
    say(&mut l, "pick:3 pick:14 pick:14 pick:20 next"); assert_eq!(l.step, "places"); say(&mut l, "pick:3 pick:8 pick:26 pick:99 next"); assert!(l.step == "number" && l.picks == [3, 20, 8, 26]); say(&mut l, "add:9"); assert_eq!(l.step, "number"); say(&mut l, "add:2");
    let give = |l: &mut Lock, p: &[usize], n: u8| { let a = answer(&l.cubed().unwrap(), p, n); let mut t = ""; for c in a.chars() { l.press(&c.to_string()); } if !a.is_empty() { t = l.press("ok"); } t };
    give(&mut l, &[3, 20, 8, 25], 2); assert!(l.hint && l.step == "try"); assert_eq!(give(&mut l, &[3, 20, 8, 26], 2), ""); assert!(!l.hint && l.step == "try"); assert_eq!(give(&mut l, &[3, 20, 8, 26], 2), "Cube is on"); assert!(kind() == "cube" && !l.up());
    // locked: the cube is new every time, the right answer opens it, and yesterday's does not
    l.close(); assert!(l.on && l.way == "cube" && there("locked")); let old = answer(&l.cubed().unwrap(), &[3, 20, 8, 26], 2); let was = l.cube.clone(); l.close(); assert!(l.cube != was); while answer(&l.cubed().unwrap(), &[3, 20, 8, 26], 2) == old { l.close(); }
    for c in old.chars() { l.press(&c.to_string()); } l.press("ok"); assert!(l.on && get("wrong") == "1"); assert!(give(&mut l, &[3, 20, 8, 26], 2) == "" && !l.on && !there("locked") && get("wrong") == "0");
    // nothing can be changed from the lock screen
    l.close(); for k in ["set:off", "set:new", "cancel", "add:1", "pick:1", "next"] { l.press(k); assert!(l.on && l.step == "" && kind() == "cube", "{}", k); }
    // the passcode can be used instead, and there is a way back
    say(&mut l, "pass"); assert_eq!(l.way, "pin"); say(&mut l, "way"); assert_eq!(l.way, "cube"); say(&mut l, "pass 2 4 6 0 ok"); assert!(!l.on); l.close(); assert_eq!(l.way, "cube");
    // five wrong tries: the passcode, a wait, and a restart does not help
    for _ in 0..5 { assert!(l.way == "cube"); say(&mut l, "1 ok"); } assert!(l.way == "pin" && l.waits() > 25); say(&mut l, "2 4 6 0 ok"); assert!(l.on); let mut l = Lock::start(); assert!(l.on && l.way == "pin" && l.waits() > 25 && !l.note.is_empty()); l.close(); assert!(!l.note.is_empty()); l.wait = None; say(&mut l, "way"); l.close(); assert_eq!(l.way, "pin"); say(&mut l, "2 4 6 1 ok"); assert!(l.on && get("wrong") == "6"); say(&mut l, "2 4 6 0 ok"); assert!(!l.on && get("wrong") == "0");
    // a pattern, with the dot that is jumped over; changing anything asks for the passcode
    say(&mut l, "set:pattern"); assert_eq!(l.step, "old"); say(&mut l, "2 4 6 0 ok"); assert!(l.step == "draw" && l.dots()); line(&mut l, &[0, 2]); assert_eq!(l.step, "draw"); line(&mut l, &[0, 2, 8, 4]); assert_eq!(l.step, "redraw"); assert_eq!(line(&mut l, &[0, 1, 2, 5, 8, 4]), "Pattern is on"); assert!(!read(&place("lock")).contains("123695"));
    l.close(); assert!(l.dots()); line(&mut l, &[0, 3, 6, 7]); assert!(l.on); line(&mut l, &[0, 2, 8, 4]); assert!(!l.on);
    // a cube that cannot be read, or a file that makes no sense, asks for the passcode and never opens by itself
    put("kind", "cube"); fs::write(place("cube"), "3,99,8,26+2").unwrap(); assert_eq!(kind(), "pin"); say(&mut l, "set:off 9 9 9 9 ok"); assert!(l.step == "old" && kind() == "pin"); assert_eq!(say(&mut l, "2 4 6 0 ok"), "The screen lock is off"); assert!(kind() == "" && !there("lock") && !there("cube"));
    fs::write(place("lock"), "?").unwrap(); let mut l = Lock::start(); assert!(l.on); say(&mut l, "0 ok"); assert!(l.on); let _ = fs::remove_dir_all(Path::new(&place("lock")).parent().unwrap());
}
