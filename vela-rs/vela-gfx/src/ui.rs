// Every screen, drawn from `St`. Whatever draws a control also registers its tap area, so the two cannot drift apart.
use crate::{card::{self, Card}, gfx::*, radio::Dev, scene::tidy, sys::*, world::{World, J}};
use std::{collections::HashMap, rc::Rc};
pub const MX: i32 = 56; pub const CW: i32 = 968; // side margin and content width
pub const TOP: i32 = 104; pub const NAV: i32 = 2072;     // scrolling content lives between the status bar and the bottom bar
pub struct Hit { x: i32, y: i32, w: i32, h: i32, act: String }
pub struct Ui { at: (String, u64), k: f32, pub tone: u32, pub busy: bool, pub cv: Canvas, pub hits: Vec<Hit>, pub press: String, pub t: u64, pub anim: bool, pub scroll: i32, pub max_scroll: i32, pub since_node: u64, pub spots: Vec<(i32, i32, String)>, photos: HashMap<String, Option<Rc<Image>>>, loads: u32, pub streets: crate::streets::Streets, pub land: crate::sound::Land, pub lane: (String, f64) }
#[derive(Clone, Default, PartialEq)]
pub struct Turn { pub stage: String, pub heard: String, pub reply: String, pub progress: f32 }
#[derive(Clone, Default)]
pub struct Kb { pub target: String, pub title: String, pub text: String, pub shift: bool, pub layer: u8 }
#[derive(Clone, Default)]
pub struct Confirm { pub title: String, pub detail: String, pub button: String, pub act: String }
#[derive(Default)]
pub struct St {
    pub nav: Vec<String>, pub web: crate::web::Web, pub portal: String, pub sys: Status, pub cell: crate::cell::Cell, pub nets: Vec<Net>, pub scanning: bool, pub cards: Vec<Card>, pub turn: Turn, pub busy: bool, pub kb: Option<Kb>, pub confirm: Option<Confirm>,
    pub pending: Vec<(String, String)>, pub node: String, pub toast: String, pub models: Vec<String>, pub voices: Vec<(String, String)>, pub voice: String, pub desk: Vec<(String, String)>,
    pub lock: crate::lock::Lock, pub power_menu: Option<i32>, pub vol: i32, pub bright: f32, pub show_vol: bool, pub joining: String, pub video: String, pub flash: bool,
    pub devs: Vec<Dev>, pub first: HashMap<String, u64>, pub air: Vec<Vec<Ap>>, pub world: World, pub words: crate::words::Words, pub event: Option<usize>, pub home: (String, bool), pub home_at: Option<(f32, f32)>, pub mesh: crate::mesh::Mesh, pub sx: crate::simplex::Simplex, pub sms: crate::sms::Sms, pub mail: Option<(String, String, String)>, pub memory: crate::memory::Memory, pub moment: Option<usize>, pub page: J, pub orb: (f32, f32), pub usb: String, pub info: crate::detail::Info, pub trace: Vec<i32>, pub extra: (String, crate::facts::Facts), pub past_t: Vec<u64>, pub spots: Vec<crate::facts::Spot>, pub sound: crate::sound::Sound, pub area: crate::streets::Area, pub car: crate::car::Car, pub backup: crate::backup::Backup, pub drive: crate::drive::Drive, pub past: crate::drive::Drive, pub drives: Vec<(String, String)>, pub spam: usize, pub cuts: usize, pub lon: f32, pub lat: f32, // the globe faces (lon, lat)
}
impl St { pub fn screen(&self) -> &str { self.nav.last().map(|s| s.as_str()).unwrap_or("home") } }
fn icon_for_net(d: i32) -> u32 { if d >= -55 { 3 } else if d >= -70 { 2 } else { 1 } }

impl Ui {
    pub fn new() -> Ui { Ui { at: (String::new(), 0), k: 1.0, tone: 0, busy: false, cv: Canvas::new(), hits: vec![], press: String::new(), t: 0, anim: false, scroll: 0, max_scroll: 0, since_node: 9999, spots: vec![], photos: HashMap::new(), loads: 0, streets: Default::default(), land: Default::default(), lane: Default::default() } }
    /// Registers a tap area; true while a finger is on it.
    pub fn hit(&mut self, x: i32, y: i32, w: i32, h: i32, act: &str) -> bool {
        if act.is_empty() { return false; } let (y0, y1) = (y.max(self.cv.y0), (y + h).min(self.cv.y1)); if y1 > y0 { self.hits.push(Hit { x, y: y0, w, h: y1 - y0, act: act.to_string() }); } self.press == act
    }
    /// Inside a scene the nearest thing wins; elsewhere the topmost control under the finger.
    pub fn find(&self, x: i32, y: i32) -> Option<String> { let h = self.over(x, y)?; if h != "pick" && h != "globe" && h != "orb" { return Some(h); } let near = self.spots.iter().map(|s| ((s.0 - x).pow(2) + (s.1 - y).pow(2), &s.2)).min(); Some(match near { Some((d, id)) if d < 110 * 110 => id.clone(), _ if h != "pick" => h, _ => "node:".into() }) }
    pub fn over(&self, x: i32, y: i32) -> Option<String> { self.hits.iter().rev().find(|h| x >= h.x && x < h.x + h.w && y >= h.y && y < h.y + h.h).map(|h| h.act.clone()) }
    pub fn slider_at(&self, act: &str, x: i32) -> f32 { self.hits.iter().find(|h| h.act == act).map(|h| ((x - h.x - 100) as f32 / (h.w - 120) as f32).clamp(0.0, 1.0)).unwrap_or(0.0) }
    /// Wrapped text starting at the top edge `y`; returns the bottom.
    pub fn para(&mut self, x: i32, y: i32, w: i32, fo: &Font, s: &str, c: u32) -> i32 { let lh = fo.size * 13 / 10; let mut b = y; for l in fo.wrap(s, w) { self.cv.text(x, b + fo.size, fo, &l, c); b += lh; } b }
    /// 136 tall to the finger and 104 to the eye. The main action is light; everything else is a rim.
    pub fn button(&mut self, x: i32, y: i32, w: i32, label: &str, act: &str, fill: u32) {
        let p = self.hit(x, y, w, 136, act); let (rim, bg, fg) = if p { (MIST, MIST, VOID) } else { match fill { SLAB => (EDGE, GLASS, PAPER), BREACH => (BREACH, 0x1C0E10, BREACH), _ => (PAPER, PAPER, VOID) } };
        self.cv.hexa(x, y + 16, w, 104, rim, bg); let l = f().bold.fit(label, w - 40); self.cv.text_c(x + w / 2, y + 81, &f().bold, &l, fg);
    }
    pub fn row(&mut self, y: i32, icon: &str, title: &str, sub: &str, trail: &str, act: &str) -> i32 {
        let ix = if icon.is_empty() { 0 } else { 84 }; let chev = if act.is_empty() || act.starts_with("toggle") { 0 } else { 36 }; let trail = f().small.fit(trail, CW / 2); let tw = f().small.width(&trail); let sub_l = if sub.is_empty() { vec![] } else { f().small.wrap(sub, CW - ix - chev - 24 - if act.starts_with("toggle") { 110 } else if tw > 0 { tw + 24 } else { 0 }) };
        let title_l = f().body.wrap(title, CW - ix - chev - 24 - if tw > 0 { tw + 24 } else { 0 });
        let h = (title_l.len() as i32 * 48 + sub_l.len() as i32 * 38 + 44).max(120); let p = self.hit(0, y, W as i32, h, act); if p { self.pane(y + 4, h - 8, PAPER, true); } else { self.cv.rect(MX + ix, y + h - 1, CW - ix, 1, LINE); self.cv.rect(MX + CW - 2, y + h - 8, 2, 8, EDGE); }
        let tone = std::mem::take(&mut self.tone); if tone != 0 { self.tag(MX + 24, y + h / 2, 32, icon, tone); } else if !icon.is_empty() { self.cv.icon(MX + 24, y + h / 2, false, icon, STEEL); }
        let mut b = y + (h - title_l.len() as i32 * 48 - sub_l.len() as i32 * 38) / 2; for l in &title_l { self.cv.text(MX + ix, b + 37, &f().body, l, PAPER); b += 48; } for l in &sub_l { self.cv.text(MX + ix, b + 29, &f().small, l, FOG); b += 38; }
        if chev > 0 { self.cv.icon(MX + CW - 12, y + h / 2, false, "chevron_right", 0x55555C); }
        self.cv.text_r(MX + CW - chev, y + h / 2 + 11, &f().small, &trail, if trail == "Off" { FOG } else { MIST }); y + h
    }
    pub fn toggle(&mut self, y: i32, icon: &str, title: &str, sub: &str, on: bool, act: &str) -> i32 {
        let e = self.row(y, icon, title, sub, "", &format!("toggle:{}", act)); let (cx, cy) = (MX + CW - 88, (y + e) / 2 - 25);
        self.cv.hexa(cx, cy, 88, 50, if on { PAPER } else { EDGE }, if on { PAPER } else { GLASS }); self.cv.gem(if on { cx + 62 } else { cx + 26 }, cy + 25, 14, if on { VOID } else { FOG }); e
    }
    fn slider(&mut self, y: i32, icon: &str, v: f32, act: &str) -> i32 {
        let p = self.hit(MX, y, CW, 120, act); self.cv.icon(MX + 24, y + 60, false, icon, STEEL); let (x, w) = (MX + 100, CW - 120); let k = (w as f32 * v) as i32;
        for i in 0..=50 { let (at, t) = (w * i / 50, if i % 10 == 0 { 26 } else { 14 }); self.cv.rect(x + at - 1, y + 60 - t / 2, 2, t, if at <= k { PAPER } else { EDGE }); } self.cv.gem(x + k, y + 60, if p { 30 } else { 22 }, VOID); self.cv.gem(x + k, y + 60, if p { 24 } else { 16 }, PAPER); y + 120
    }
    pub fn heading(&mut self, s: &str, y: i32) -> i32 { let e = self.cv.text(MX, y + 76, &f().small, s, FOG); self.rule(e + 20, y + 67, EDGE); y + 96 }
    /// The line that leads from a title to the edge and turns down at 45 degrees. It runs out once, when the page opens.
    fn rule(&mut self, x: i32, y: i32, c: u32) { let e = MX + CW - 14; let to = x + ((e - x) as f32 * self.k) as i32; if e - x < 40 { return; } self.cv.rect(x, y, to - x, 2, c); if to >= e { self.cv.line(e, y, e + 14, y + 14, 1.8, c); } }
    /// A pane across the page, held by four corners in the colour of its matter.
    pub fn pane(&mut self, y: i32, h: i32, c: u32, p: bool) { self.cv.rect(MX - 16, y, CW + 32, h, if p { 0x1B1C21 } else { GLASS }); self.cv.lock(MX - 16, y, CW + 32, h, 26, c); }
    /// Rows below `y` become the front pane of the display, with cut corners.
    fn front(&mut self, y: i32, c: u32) { let (w, n) = (W as i32, 48); self.cv.plate(0, y, w, H as i32 - y + n, n, GLASS); self.cv.rect(n, y, w - 2 * n, 2, c); self.cv.line(0, y + n, n, y, 1.8, c); self.cv.line(w - n, y, w, y + n, 1.8, c); }
    fn empty(&mut self, icon: &str, s: &str, y: i32) -> i32 { self.cv.icon(MX + 28, y + 70, true, icon, STEEL); self.para(MX, y + 120, CW - 160, &f().body, s, FOG) }
    pub fn bubble(&mut self, y: i32, me: bool, s: &str) -> i32 { // what you said sits in a bubble; Astrid's answer is plain text on the page
        if !me { return self.para(MX, y + 8, CW, &f().body, s, MIST) + 28; } let lines = f().body.wrap(s, 700); let tw = lines.iter().map(|l| f().body.width(l)).max().unwrap_or(0) + 64; let h = lines.len() as i32 * 49 + 40; let x = MX + CW - tw;
        self.cv.plate(x, y, tw, h, 18, 0x1B1C21); for (i, l) in lines.iter().enumerate() { self.cv.text(x + 32, y + 57 + i as i32 * 49, &f().body, l, PAPER); } y + h + 16
    }
    /// Signature line: leaves at 45 degrees, then runs straight; `k` 0..1 draws it part way.
    pub fn tether(&mut self, a: (i32, i32), b: (i32, i32), k: f32, t: f32, c: u32) -> (i32, i32) {
        let (dx, dy) = (b.0 - a.0, b.1 - a.1); let d = dx.abs().min(dy.abs()); let m = (a.0 + d * dx.signum(), a.1 + d * dy.signum());
        let (l1, l2) = (d as f32 * 1.414, (dx.abs().max(dy.abs()) - d) as f32); let go = (l1 + l2) * k.clamp(0.0, 1.0); let at = |p: (i32, i32), q: (i32, i32), r: f32| (p.0 + ((q.0 - p.0) as f32 * r) as i32, p.1 + ((q.1 - p.1) as f32 * r) as i32);
        if go <= l1 { let e = at(a, m, go / l1.max(1.0)); if t > 0.0 { self.cv.line(a.0, a.1, e.0, e.1, t, c); } e } else { let e = at(m, b, (go - l1) / l2.max(1.0)); if t > 0.0 { self.cv.line(a.0, a.1, m.0, m.1, t, c); self.cv.line(m.0, m.1, e.0, e.1, t, c); } e }
    }
    pub fn photo(&mut self, path: &str, min: usize) -> Option<Rc<Image>> {
        let key = format!("{}:{}", min, path); if let Some(p) = self.photos.get(&key) { return p.clone(); }
        if self.loads == 0 { self.anim = true; return None; } self.loads -= 1; // a few per frame, so opening the grid does not stall
        if self.photos.len() > 80 { self.photos.clear(); } let p = Image::bmp(path, min).map(Rc::new); self.photos.insert(key, p.clone()); p
    }
    fn wifi_icon(&mut self, x: i32, y: i32, bars: u32, c: u32) { for i in 0..3 { let h = 8 + i as i32 * 7; self.cv.round(x + i as i32 * 10, y - h, 6, h, 2, if (i as u32) < bars { c } else { 0x3C3C42 }); } }

    // ---- frame around every screen
    fn status_bar(&mut self, st: &St) {
        self.cv.y0 = 0; self.cv.y1 = H as i32; if st.screen() != "home" { self.cv.rect(0, 0, W as i32, TOP, VOID); } let p = self.hit(0, 0, W as i32, TOP, "go:settings"); let c = if p { SIGNAL } else { MIST };
        let mut x = MX; if st.screen() != "home" { x = self.cv.text(x, 64, &f().small, &clock(), PAPER) + 24; }
        if st.sys.ssid.is_empty() && st.cell.used { self.wifi_icon(x, 63, st.cell.bars, c); x = self.cv.text(x + 40, 64, &f().small, &f().small.fit(st.cell.title(), 300), FOG); } else if st.sys.ssid.is_empty() { x = self.cv.text(x, 64, &f().small, "Offline", FOG); } else { self.wifi_icon(x, 63, icon_for_net(st.sys.dbm), c); x = self.cv.text(x + 40, 64, &f().small, &f().small.fit(st.on(), 300), FOG); }
        x += 34; for (on, i) in [(st.sys.tail, "vpn_key"), (st.sys.fix, "satellite_alt"), (st.mesh.link == "on", "hub"), (st.sx.link == "on", "chat_bubble_outline")] { if on { self.cv.icon_xs(x, 54, i, STEEL); x += 44; } } // the other lines that are up
        let low = st.sys.batt <= 15 && !st.sys.charging; let bc = if low { BREACH } else { c }; let r = W as i32 - MX; for i in 0..5 { self.cv.rect(r - 48 + i * 10, 43, 6, 20, if st.sys.batt > i * 20 { bc } else { 0x3C3C42 }); }
        let b = st.sys.batt.to_string(); let w = f().small.width(&b); self.cv.text(r - 62 - w, 64, &f().small, &b, bc); if st.sys.charging { self.cv.icon(r - 84 - w, 54, false, "bolt", FOG); } if crate::sound::OPEN.load(std::sync::atomic::Ordering::SeqCst) { self.hit(r - 200 - w, 0, 130, TOP, if st.words.on { "go:words" } else { "go:sound" }); self.cv.icon(r - 134 - w, 54, false, "mic", SIGNAL); } // the microphone is on: always said, and one tap from being stopped
    }
    fn bottom_bar(&mut self) {
        self.cv.y0 = 0; self.cv.y1 = H as i32; self.cv.rect(0, NAV, W as i32, H as i32 - NAV, VOID);
        for (x, i, a) in [(0, "arrow_back", "back"), (840, "home", "home")] { let p = self.hit(x, NAV, 240, H as i32 - NAV, a); self.cv.icon(x + 120, NAV + 70, false, i, if p { PAPER } else { FOG }); }
        for (a, b, c) in [(0, 262, 330), (W as i32, 818, 750)] { self.cv.rect(a.min(b), NAV, (a - b).abs(), 2, EDGE); self.cv.line(b, NAV, c, NAV + 70, 1.8, EDGE); } self.ask_pill(330, NAV + 16, 420, false);
    }
    /// The way to Astrid: her mark, on every screen.
    fn ask_pill(&mut self, x: i32, y: i32, w: i32, wide: bool) {
        let p = self.hit(x, y - 12, w, 136, "talk"); self.cv.hexa(x, y, w, 108, if p { PAPER } else { EDGE }, if p { 0x1B1C21 } else { GLASS }); let spark = if self.busy { self.anim = true; Some(self.t as f32 / 2400.0) } else { None }; self.cv.mark(x + 78, y + 54, 84, spark);
        self.cv.text(x + 138, y + 67, &f().body, if self.busy { "Working" } else { "Ask Astrid" }, if self.busy { FOG } else { PAPER }); if wide { let q = self.hit(x + w - 240, y - 12, 120, 136, "type"); self.cv.icon(x + w - 170, y + 54, false, "keyboard", if q { PAPER } else { FOG }); self.cv.icon(x + w - 70, y + 54, false, "mic", MIST); }
    }
    pub fn page(&mut self, title: &str) -> i32 { self.cv.y0 = TOP; self.cv.y1 = NAV; let y = TOP + 24 - self.scroll + ((1.0 - self.k) * 36.0) as i32; let mut b = y + 72; let mut e = MX; for l in f().h1.wrap(title, CW) { e = self.cv.text(MX, b, &f().h1, &l, PAPER); b += 74; } self.cv.rect(0, b - 96, ((MX - 20) as f32 * self.k) as i32, 2, EDGE); self.rule(e + 28, b - 96, EDGE); b - 38 }
    pub fn end(&mut self, y: i32) { self.max_scroll = (y + self.scroll - NAV + 40).max(0); if self.max_scroll > 0 { let w = W as i32; for i in 0..=(NAV - TOP) / 24 { let t = TOP + i * 24 - self.scroll % 120; let t = if t < TOP { t + (NAV - TOP) / 120 * 120 } else { t }; let l = if (t + self.scroll - TOP) % 120 == 0 { 16 } else { 8 }; self.cv.rect(w - l, t, l, 2, 0x34363E); } let at = TOP + 30 + (NAV - TOP - 60) * self.scroll / self.max_scroll; self.cv.gem(w - 14, at, 16, VOID); self.cv.gem(w - 14, at, 11, PAPER); } } // a tape that runs with the page, and where you are on it

    pub fn draw(&mut self, st: &St) {
        self.hits.clear(); self.spots.clear(); self.busy = st.busy; self.anim = st.busy || !(st.turn.stage.is_empty() || st.turn.stage == "done"); self.max_scroll = 0; self.loads = 2; self.cv.y0 = 0; self.cv.y1 = H as i32; self.cv.buf.fill(VOID);
        if st.lock.up() { self.lock_screen(st); self.loudness(st); return; }
        if !st.video.is_empty() { self.video(st); return; }
        let s = st.screen().to_string(); if self.at.0 != s { self.at = (s.clone(), self.t); } self.k = 1.0 - (1.0 - (self.t.saturating_sub(self.at.1) as f32 / 260.0).min(1.0)).powi(2); if self.k < 1.0 { self.anim = true; } let (name, a) = s.split_once(':').unwrap_or((&s, ""));
        match name { "home" => self.home(st), "camera" => self.camera(st), "scan" => self.scan(a), _ => {
            match name {
                "cards" => self.cards(st), "card" => self.card(st, a.parse().unwrap_or(0)), "settings" => self.settings(st), "web" => self.web_page(st), "webpick" => self.web_list(st), "lock" => self.lock_page(), "maps" => self.maps(st), "car" => self.car_page(st), "near" => self.nearby(st), "world" => self.globe_page(st), "signals" => self.signals(st), "memory" => self.memory(st), "moment" => self.moment(st, a.parse().unwrap_or(usize::MAX)), "things" => self.things(st, a), "usb" => self.usb(st), "homenet" => self.homenet(st), "mesh" => self.mesh(st), "mchan" => self.mchan(st, a), "mdm" => self.mdm(st, a.parse().unwrap_or(0)), "mnew" => self.mnew(st), "minvite" => self.minvite(st, a), "sx" => self.sx(st, a), "sms" => self.smstalk(st, a), "sxcode" => self.sxcode(st, a), "info" => self.info(st, a), "sound" => self.sound(st), "words" => self.words(st), "backup" => self.backup(st), "drive" => self.drive(st, ""), "drove" => self.drive(st, a), "air" => self.air(st), "sea" => self.sea(st), "wifi" => self.wifi(st), "mobile" => self.mobile(st), "chat" => self.chat(), "chats" => self.chats(st), "photos" => self.photo_grid(), "photo" => self.photo_view(a), "files" => self.files(a), "text" => self.text_file(a),
                "model" => { let mut y = self.page("Model"); if st.models.is_empty() { y = self.para(MX, y, CW, &f().body, "Loading the list", FOG); } for m in &st.models { y = self.row(y, "memory", m, "", if *m == st.sys.model { "In use" } else { "" }, &format!("model:{}", m)); } self.end(y) }
                "voices" => { let mut y = self.page("Voice"); if st.voices.is_empty() { y = self.para(MX, y, CW, &f().body, "Loading the list", FOG); } for (id, d) in &st.voices { let (n, s) = d.split_once(" - ").unwrap_or((d, "")); y = self.row(y, "record_voice_over", n, s, if id.ends_with(&st.voice) && !st.voice.is_empty() { "In use" } else { "" }, &format!("voice:{}", id)); } self.end(y) }
                "zone" => { let mut y = self.page("Time zone"); let tz = setting("tz"); for (n, r) in ZONES { y = self.row(y, "schedule", n, "", if r == tz { "In use" } else { "" }, &format!("zone:{}", r)); } self.end(y) }
                "power" => { let y = self.page("Power"); let y = self.power_rows(y, -1); self.end(y) }
                _ => { let y = self.page("Not found"); self.end(y) }
            }
            self.status_bar(st); self.bottom_bar();
        } }
        if name == "home" { self.status_bar(st); }
        if let Some(sel) = st.power_menu { self.hits.clear(); self.cv.buf.fill(VOID); self.cv.text(MX, 300, &f().h1, "Power", PAPER); self.para(MX, 330, CW, &f().body, "Volume keys move, the power key selects.", FOG); self.power_rows(440, sel); return; }
        if !st.turn.stage.is_empty() && st.kb.is_none() { self.turn(st); }
        if let Some(k) = &st.kb { self.keyboard(k); }
        if let Some((id, p)) = st.pending.first() { self.sheet("Approve this request?", p, FLARE, "Approve", &format!("approve:{}", id), "Deny", &format!("deny:{}", id)); }
        else if let Some(c) = &st.confirm { self.sheet(&c.title, &c.detail, if c.act.starts_with("sxlinkyes") || c.act.starts_with("meshlinkyes") || c.act == "webyes" { SIGNAL } else { BREACH }, &c.button, &c.act, "Cancel", "cancel"); }
        if self.loudness(st) {}
        else if !st.toast.is_empty() { let l = f().body.wrap(&st.toast, CW - 80); let h = l.len() as i32 * 49 + 48; self.pane(112, h, MIST, false); for (i, l) in l.iter().enumerate() { self.cv.text(MX + 40, 112 + 61 + i as i32 * 49, &f().body, l, PAPER); } }
        if st.flash { self.cv.buf.fill(PAPER); }
    }
    /// The volume, for a moment after its keys were pressed.
    fn loudness(&mut self, st: &St) -> bool { if st.show_vol { self.pane(112, 136, MIST, false); let v = st.vol; self.slider(120, if v == 0 { "volume_off" } else { "volume_up" }, v as f32 / 10.0, "slide:volume"); } st.show_vol }
    pub fn busy_line(&mut self, y: i32) { let p = (self.t % 1600) as i32; self.cv.rect(0, y, W as i32, 2, LINE); let x = p * 1380 / 1600 - 300; for i in 0..30 { self.cv.rect(x + i * 10, y, 10, 2, mix(LINE, SIGNAL, (i * 8) as u32)); } }

    // ---- home
    fn home(&mut self, st: &St) {
        let (sy0, sy1) = (430, 1370); self.hit(0, 470, W as i32, 880, "pick"); let other = st.node.is_empty() && (st.drive.on || st.mail.is_some() || st.sx.chats.iter().any(|c| c.state == "ask")); let target = self.block(st, sy0, sy1, 2).filter(|_| !other); self.glasses(st, sy0 + 26, sy1 - 4, target.is_none());
        let e = self.cv.text(MX - 8, 286, &f().clock, &clock(), PAPER); self.cv.text(e + 14, 286, &f().body, ampm(), FOG);
        let unset = setting("tz").is_empty(); if unset { self.hit(MX, 300, 700, 80, "go:zone"); } self.cv.text(MX, 346, &f().body, &if unset { "UTC. Tap to set your time zone".to_string() } else { date() }, if unset { SIGNAL } else { MIST });
        let p = self.hit(660, TOP, 420, 270, "go:near"); let v = counts(st); let x = MX + CW - v.iter().map(|c| f().small.width(c.1)).max().unwrap_or(0); if v.is_empty() { self.cv.text_r(MX + CW, 346, &f().small, "Listening for signals", FOG); } for (i, (n, s)) in v.iter().rev().enumerate() { let b = 346 - i as i32 * 45; self.cv.text_r(x - 18, b, &f().body, &n.to_string(), PAPER); self.cv.text(x, b - 1, &f().small, s, if p { PAPER } else { FOG }); } // what is around you, in figures
        // what is selected, or what most deserves the space
        let py = 1384; let shake = st.world.events.iter().find(|e| e.sev > 0.79 && e.at + 21600 > epoch());
        if !st.node.is_empty() {
            if let Some(t) = target { let k = (self.since_node as f32 / 200.0).min(1.0); if k < 1.0 { self.anim = true; } self.lock_on(t, k, PAPER); self.lead(t, py, k, MIST); }
            let (icon, title, detail, label, act) = self.profile(st); let more = page_of(st, &st.node); let p = self.hit(0, py, W as i32, 140, &if more.is_empty() { String::new() } else { format!("go:info:{}", more) }); self.pane(py, 140, PAPER, p); self.cv.icon(MX + 34, py + 70, false, icon, if st.node == "Astrid" { SIGNAL } else if icon == "home" || st.node == "me" { PAPER } else { crate::kinds::tint(icon) }); let bw = if label.is_empty() { 0 } else { (f().bold.width(label) + 72).max(170) };
            self.cv.text(MX + 88, py + 64, &f().bold, &f().bold.fit(&title, CW - 110 - bw), PAPER); self.cv.text(MX + 88, py + 106, &f().small, &f().small.fit(&detail, CW - 110 - bw), FOG); if bw > 0 { self.button(MX + CW - bw - 8, py + 2, bw, label, &act, SIGNAL); }
        } else if !st.door().is_empty() { self.alert(py, "wifi", &format!("Sign in to {}", st.door()), "This network wants to show you a page first", "signin"); }
        else if st.drive.on { let d = &st.drive; self.alert(py, "explore", if d.fix.is_some() { "Wardriving" } else { "Wardriving, waiting for the satellites" }, &d.line(), "go:drive"); }
        else if let Some((t, s, a)) = &st.mail { self.alert(py, if a.starts_with("go:s") { "chat_bubble_outline" } else { "hub" }, t, s, a); }
        else if let Some(c) = st.sx.chats.iter().find(|c| c.state == "ask") { self.alert(py, "person_add", &c.name, "Would like to connect with you", &format!("go:sx:{}", c.key)); } // stays until it is answered
        else if let Some(d) = crate::radio::threats(st).first() { if let Some(t) = target { let c = crate::kinds::tint(d.icon); self.lock_on(t, self.k, c); self.lead(t, py, self.k, c); } self.alert(py, d.icon, &d.title, &d.short, "go:signals"); }
        else if let Some(a) = st.world.alerts.first() { self.alert(py, "warning", &a.0, "National Weather Service, for where you are", "go:world"); }
        else if let Some(e) = shake { self.alert(py, e.icon, &e.title, &e.detail, "go:world"); }
        else if let Some(c) = st.cards.first() { let p = self.hit(0, py, W as i32, 140, "go:card:0"); self.pane(py, 140, EDGE, p); self.cv.text(MX + 10, py + 62, &f().body, &f().body.fit(&c.title, CW - 80), PAPER); self.cv.text(MX + 10, py + 104, &f().small, &f().small.fit(if c.sub.is_empty() { "Latest card" } else { &c.sub }, CW - 80), FOG); self.cv.icon(MX + CW - 12, py + 70, false, "chevron_right", 0x55555C); }
        else { self.para(MX, py + 24, CW, &f().small, "Ask for the weather, the news or a photo. Answers appear here.", FOG); }
        for (i, (n, icon, a)) in [("Camera", "photo_camera", "go:camera"), ("Browser", "explore", "web"), ("Nearby", "radar", "go:near"), ("World", "public", "go:world"), ("Signals", "cell_tower", "go:signals"), ("Sound", "graphic_eq", "go:sound"), ("Mesh", "hub", "go:mesh"), ("Messages", "chat_bubble_outline", "go:sx"), ("Memory", "blur_on", "go:memory"), ("Chat", "forum", "go:chat"), ("Cards", "dashboard", "go:cards"), ("Photos", "photo_library", "go:photos"), ("Wi-Fi", "wifi", "go:wifi"), ("Settings", "tune", "go:settings")].iter().enumerate() {
            let (x, y) = (15 + (i as i32 % 7) * 150, 1552 + (i as i32 / 7) * 200); if self.hit(x, y, 150, 196, a) { self.cv.lock(x + 2, y + 2, 146, 184, 26, PAPER); } self.cv.hex(x + 75, y + 72, 64, 0x34363E, GLASS); self.cv.icon(x + 75, y + 72, true, icon, PAPER); if *a == "go:sx" { let n = st.sx.chats.iter().map(|c| c.new.max((c.state == "ask" || c.state == "invited") as u64)).sum::<u64>() + st.sms.count() as u64; if n > 0 { self.cv.gem(x + 122, y + 32, 32, VOID); self.cv.gem(x + 122, y + 32, 27, SIGNAL); self.cv.text_c(x + 122, y + 42, &f().small, &n.min(9).to_string(), VOID); } } self.cv.text_c(x + 75, y + 164, &f().small, n, FOG);
        }
        self.ask_pill(MX - 16, 2010, CW + 32, true);
    }
    /// What lies on the glass in front of the city: its corners, and the two links everything else hangs on.
    fn glasses(&mut self, st: &St, y0: i32, y1: i32, all: bool) {
        let d = ((1.0 - self.k) * 60.0) as i32; self.cv.lock(MX - 16 - d, y0 - d, CW + 32 + 2 * d, y1 - y0 + 2 * d, 44, EDGE); if !all { return; } let s = &st.sys; let n = s.sky.iter().filter(|k| k.snr > 0).count();
        self.cv.text(MX + 6, y1 - 22, &f().small, &if n == 0 { "No satellites".to_string() } else { format!("{} satellites{}", n, if s.fix { ", fix" } else { "" }) }, FOG);
        let mhz = st.nets.iter().find(|n| n.ssid == s.ssid).map_or(0, |n| n.mhz); self.cv.text_r(MX + CW - 6, y1 - 22, &f().small, &if s.ssid.is_empty() && st.cell.used { format!("{} dBm, mobile", st.cell.dbm) } else if s.ssid.is_empty() { "No network".to_string() } else { format!("{} dBm{}", s.dbm, match mhz { 0 => "", m if m > 5900 => ", 6 GHz", m if m > 4900 => ", 5 GHz", _ => ", 2.4 GHz" }) }, FOG);
    }
    /// The corners close in on what was picked.
    fn lock_on(&mut self, t: (i32, i32), k: f32, c: u32) { let r = 42 + ((1.0 - k) * 60.0) as i32; self.cv.lock(t.0 - r, t.1 - r, 2 * r, 2 * r, 22, c); }
    /// The line from it down to the pane that tells about it.
    fn lead(&mut self, t: (i32, i32), y: i32, k: f32, c: u32) { let s = if t.0 > 540 { 1 } else { -1 }; self.tether((t.0 + 42 * s, t.1), (540 + s * (CW / 2 - 40), y), k, 1.6, c); }
    fn profile(&self, st: &St) -> (&'static str, String, String, &'static str, String) {
        let s = &st.sys; match st.node.as_str() {
            "me" => ("smartphone", "This phone".into(), format!("{}{}{}", if s.charging { "Charging, " } else { "" }, up(s.uptime_h), if s.ip.is_empty() { String::new() } else { format!(", {}", s.ip) }), "Settings", "go:settings".into()),
            "Astrid" => ("hub", "Astrid".into(), if s.ssid.is_empty() && !st.cell.used { "Offline. Simple questions still work on the phone.".into() } else { format!("Answers with {}", if s.model.is_empty() { "the default model" } else { &s.model }) }, "Model", "go:model".into()),
            "Workstation" => ("computer", "Workstation".into(), if s.tail { "Connected over Tailscale".into() } else { "Not connected".into() }, "Chats", "go:chats".into()),
            n if n.starts_with("dev:") => match st.devs.iter().find(|d| d.id == n[4..]) { Some(d) => { let t = tidy(d); let kind = match d.kind { "bt" => "Bluetooth", "lan" => "On your network", "cell" => "Mobile network", _ => "Touched with NFC" }; (d.icon, if t.is_empty() { "Unnamed device".into() } else { t.clone() }, [kind.to_string(), if d.what == t || d.what.is_empty() { String::new() } else { d.what.clone() }, if d.kind == "lan" { d.id.clone() } else { format!("{} signal", strength(d.dbm).split(' ').next().unwrap_or("")) }].iter().filter(|s| !s.is_empty()).cloned().collect::<Vec<_>>().join(", "), "", String::new()) } None => ("bluetooth", "Out of range".into(), "It has not been heard for a minute".into(), "", String::new()) },
            n if n.starts_with("air:") => match st.world.planes.iter().find(|p| p.call == n[4..]) { Some(p) => ("flight", format!("Flight {}", p.call), format!("{}, {} ft, {} mph, {:.0} miles {}", if p.kind.is_empty() { "Aircraft" } else { &p.kind }, p.feet, p.knots * 115 / 100, p.km / 1.609, compass(p.bearing)), "", String::new()), None => ("flight", "Out of range".into(), String::new(), "", String::new()) },
            n if n == st.home.0 && !st.at_home() && !st.nets.iter().any(|x| st.is_home(x)) => ("home", "Home".into(), format!("{}, out of range{}", n, st.world.here.zip(st.home_at).map(|(a, b)| (crate::world::apart(a, b) / 1.609, a, b)).filter(|d| d.0 >= 1.0).map(|(d, a, b)| format!(", about {:.0} miles {}", d, compass(crate::meshui::turn(a, b).rem_euclid(std::f32::consts::TAU)))).unwrap_or_default()), "Change", "go:homenet".into()),
            n => match st.nets.iter().find(|x| x.ssid == n) {
                Some(x) => { let on = n == s.ssid; let home = st.is_home(x); (if home { "home" } else { x.icon }, if home { "Home".into() } else { n.to_string() }, format!("{}{}, {}, {}", if home { format!("{}, ", n) } else { String::new() }, strength(x.dbm), if x.mhz > 5900 { "6 GHz" } else if x.mhz > 4900 { "5 GHz" } else { "2.4 GHz" }, if x.sec == "Open" { "no password" } else { x.sec }), if on { "Wi-Fi" } else if st.joining == n { "Joining" } else { "Join" }, if on { "go:wifi".into() } else { format!("join:{}", n) }) }
                None => (if st.at_home() { "home" } else { "wifi" }, st.on().to_string(), if st.at_home() { format!("{}, connected", n) } else { "Connected".into() }, "Wi-Fi", "go:wifi".into()),
            } }
    }

    fn alert(&mut self, y: i32, icon: &str, title: &str, sub: &str, act: &str) { let p = self.hit(0, y, W as i32, 140, act); let c = if icon == crate::radio::TOOL { crate::kinds::tint(icon) } else { SIGNAL }; self.pane(y, 140, c, p); self.cv.icon(MX + 34, y + 70, false, icon, c); self.cv.text(MX + 88, y + 64, &f().bold, &f().bold.fit(title, CW - 110), PAPER); self.cv.text(MX + 88, y + 106, &f().small, &f().small.fit(sub, CW - 110), FOG); }

    // ---- everything in range, and everything beyond it
    fn nearby(&mut self, st: &St) {
        let y = self.page("Nearby"); self.hit(0, y, W as i32, 900, "pick"); let t = self.block(st, y, y + 900, 40); if let Some(t) = t { self.lock_on(t, 1.0, PAPER); } let mut y = y + 910;
        y = self.legend(st, y + 6); y = self.para(MX, y, CW, &f().small, "Height and distance show signal strength. The radios cannot tell direction, so only aircraft are placed where they really are.", FOG) + 10;
        for (i, (l, a)) in [("Signals", "go:signals"), ("Wardrive", "go:drive"), ("Street map", "map")].iter().enumerate() { self.button(MX + i as i32 * 328, y, 312, l, a, SLAB); } y += 150;
        for (kind, head) in [("nfc", "Touched"), ("lan", "On your network"), ("bt", "Bluetooth"), ("cell", "Mobile network")] {
            let v: Vec<&Dev> = st.devs.iter().filter(|d| d.kind == kind).collect(); if v.is_empty() { continue; } y = self.heading(head, y); let mut rest: Vec<(String, &str, usize)> = vec![];
            for d in v { let n = tidy(d); if d.name.is_empty() && kind == "bt" { let w = if n.is_empty() { "Unnamed device".to_string() } else { n }; if let Some(r) = rest.iter_mut().find(|r| r.0 == w) { r.2 += 1; } else { rest.push((w, d.icon, 1)); } } else { self.tone = crate::kinds::tint(d.icon); y = self.row(y, d.icon, &n, if d.what == n { "" } else { &d.what }, strength(d.dbm).split(' ').next().unwrap_or(""), &format!("go:info:dev:{}", d.id)); } }
            for (n, icon, k) in rest { self.tone = crate::kinds::tint(icon); y = self.row(y, icon, &n, "", &if k > 1 { format!("{} of them", k) } else { String::new() }, &format!("go:info:group:{}", n)); }
            if kind == "lan" || (kind == "bt" && !st.devs.iter().any(|d| d.kind == "lan")) { y = self.nets(st, y); } }
        if !st.world.planes.is_empty() { y = self.heading("Overhead", y); for p in &st.world.planes { self.tone = crate::kinds::tint("flight"); y = self.row(y, "flight", &format!("Flight {}", p.call), &format!("{}, {} ft, {} mph", if p.kind.is_empty() { "Aircraft" } else { &p.kind }, p.feet, p.knots * 115 / 100), &format!("{:.0} miles {}", p.km / 1.609, compass(p.bearing)), &format!("go:info:air:{}", p.call)); } } self.end(y)
    }
    /// The Wi-Fi networks in range, each opening its own page.
    fn nets(&mut self, st: &St, y: i32) -> i32 {
        if st.nets.is_empty() { return y; } let mut y = self.heading("Wi-Fi", y); for n in st.nets.iter().take(40) { let home = st.is_home(n); self.tone = if home { PAPER } else { crate::kinds::tint(n.icon) }; y = self.row(y, if home { "home" } else { n.icon }, if home { "Home" } else { &n.ssid }, &format!("{}{}", if home { format!("{}, ", n.ssid) } else { String::new() }, if n.sec == "Open" { "no password" } else { n.sec }), if n.ssid == st.sys.ssid { "Connected" } else { strength(n.dbm).split(' ').next().unwrap_or("") }, &format!("go:info:net:{}", n.ssid)); } y
    }
    // ---- what is on the air. It only reports what radios broadcast to everyone: nothing here connects, records or transmits to anyone.
    fn signals(&mut self, st: &St) {
        let y = self.page("Signals"); let none = vec![]; let now = st.air.first().unwrap_or(&none); if st.scanning && now.is_empty() { self.anim = true; self.busy_line(TOP); }
        let mut y = self.para(MX, y, CW, &f().body, "This phone only listens, to what is broadcast to everyone nearby. It never joins, jams or reads anyone's traffic. What it hears is kept in Memory.", FOG) + 10;
        y = self.row(y, "explore", "Wardriving", &if st.drive.on { st.drive.line() } else { "Map the networks and towers you pass".into() }, if st.drive.on { "On" } else { "" }, "go:drive");
        y = self.row(y, "graphic_eq", "Sound map", &if st.sound.places.is_empty() { "Map how loud the world is".into() } else { st.sound.line() }, if st.sound.on { "On" } else { "" }, "go:sound"); y = self.row(y, "forum", "Words", &st.words.line(), if st.words.on { "On" } else { "" }, "go:words");
        // worth knowing first
        y = self.heading("Worth knowing", y); let mut quiet = true;
        for t in crate::radio::threats(st) { quiet = false; y = self.note(y, t.icon, &t.title, &t.text); }
        if let Some(n) = st.nets.iter().find(|n| n.ssid == st.sys.ssid && matches!(n.sec, "Open" | "WEP" | "WPA")) { quiet = false; y = self.note(y, "warning", "Your Wi-Fi is poorly protected", &format!("It uses {}. Switch the router to WPA2 or WPA3.", if n.sec == "Open" { "no password" } else { n.sec })); }
        if quiet { y = self.row(y, "check", "Nothing suspicious", "No trackers staying with you, hacking tools, pop-up spam or lookalike networks", "", ""); }
        // the Wi-Fi bands as a skyline, with the last few minutes flowing down beneath
        y = self.heading("Airwaves", y); const BANDS: [(&str, &[(i32, i32)], &[i32]); 2] = [("2.4 GHz", &[(2400, 2484)], &[1, 6, 11]), ("5 GHz", &[(5170, 5330), (5490, 5730), (5735, 5895)], &[36, 52, 100, 116, 132, 149, 165])];
        for (name, parts, marks) in BANDS {
            let span: i32 = parts.iter().map(|p| p.1 - p.0).sum(); let at = |mhz: i32| { let mut o = 0; for p in parts { if mhz < p.0 { return None; } if mhz <= p.1 { return Some(MX + (o + mhz - p.0) * CW / span); } o += p.1 - p.0; } None }; let base = y + 330;
            let v: Vec<&Ap> = now.iter().filter(|a| at(a.mhz).is_some()).collect(); let top = v.iter().filter_map(|a| a.busy.map(|b| (b, *a))).max_by(|a, b| a.0.total_cmp(&b.0));
            self.cv.text(MX, y + 40, &f().body, name, PAPER); let say = if v.is_empty() { "Quiet".to_string() } else { format!("{} access points{}", v.len(), top.map(|(b, a)| format!(", busiest channel {} at {:.0}%", channel(a.mhz), b * 100.0)).unwrap_or_default()) }; let w = f().small.width(&say); self.cv.text(MX + CW - w, y + 40, &f().small, &say, FOG);
            for d in [-40, -60, -80] { let r = base - (d + 95) * 250 / 65; self.cv.rect(MX, r, CW, 1, 0x1C2226); }
            let mut v = v; v.sort_by_key(|a| a.own); // yours in front
            for a in &v { let h = ((a.dbm + 95).clamp(3, 65) * 250 / 65) as f32; let b = base as f32; let half = (a.width * CW / span / 2) as f32; let Some(x) = at(a.mid).or(at(a.mhz)) else { continue }; let x = x as f32; let s = half * 0.12; let q = [(x - half, b), (x - half + s, b - h), (x + half - s, b - h), (x + half, b)]; let c = if a.own { PAPER } else { mix(LINE, PAPER, ((a.dbm + 95).clamp(0, 60) * 2) as u32) };
                self.cv.poly(&q, mix(VOID, c, 90), mix(VOID, c, 20)); for i in 0..3 { self.cv.line(q[i].0 as i32, q[i].1 as i32, q[i + 1].0 as i32, q[i + 1].1 as i32, if a.own { 2.6 } else { 1.4 }, c); } }
            self.cv.rect(MX, base, CW, 2, FOG); for m in marks { if let Some(x) = at(if *m < 15 { 2407 + m * 5 } else { 5000 + m * 5 }) { self.cv.rect(x, base, 2, 12, FOG); self.cv.text_c(x, base + 44, &f().small, &m.to_string(), FOG); } }
            const COLS: i32 = 164; for (r, scan) in st.air.iter().take(14).enumerate() { let mut heat = [(0f32, 0f32); COLS as usize]; for a in scan { let (Some(l), Some(h)) = (at((a.mid - a.width / 2).max(parts[0].0)).or(at(a.mhz)), at(a.mid + a.width / 2 - 1).or(at(a.mhz))) else { continue }; let p = ((a.dbm + 95) as f32 / 60.0).clamp(0.06, 1.0); for k in (l - MX) * COLS / CW..=((h - MX) * COLS / CW).min(COLS - 1) { if k >= 0 { let h = &mut heat[k as usize]; h.0 = h.0.max(p); if p > 0.25 { h.1 = h.1.max(a.busy.unwrap_or(0.0)); } } } }
                for (k, v) in heat.iter().enumerate() { let c = mix(0x0A0C0E, mix(PAPER, SIGNAL, ((v.1 - 0.2).clamp(0.0, 0.4) * 640.0) as u32), (v.0 * v.0 * 256.0) as u32); self.cv.rect(MX + k as i32 * CW / COLS, base + 62 + r as i32 * 12, CW / COLS, 10, c); } }
            y = base + 62 + 14 * 12 + 44;
        }
        y = self.para(MX, y - 14, CW, &f().small, "Peaks are networks heard now; yours is the bright one. Below, newest first, the last few minutes: brighter is louder, gold is busy. The access points report how busy they are.", FOG);
        if let Some(a) = now.iter().find(|a| a.own) { y = self.row(y + 10, "wifi", &format!("You are on channel {}", channel(a.mhz)), &format!("{}{} MHz wide", if a.joined > 0 { format!("{} devices share it, ", a.joined) } else { String::new() }, a.width), &a.busy.map(|b| format!("{:.0}% busy", b * 100.0)).unwrap_or_default(), &format!("go:info:net:{}", st.sys.ssid)); }
        // the sky, with every satellite where it really is
        y = self.heading("Satellites", y); let s = &st.sys.sky; if s.is_empty() { y = self.para(MX, y, CW, &f().body, "None heard yet. Move near a window or outside.", FOG); } else {
            let (cx, cy, r) = (540, y + 330, 300); for k in 1..4 { self.cv.arc(cx, cy, r * k / 3, 2, 1.0, LINE); } self.cv.line(cx - r, cy, cx + r, cy, 1.0, LINE); self.cv.line(cx, cy - r, cx, cy + r, 1.0, LINE); for (t, dx, dy) in [("North", 0, -r - 14), ("East", r + 50, 10), ("South", 0, r + 36), ("West", -r - 54, 10)] { self.cv.text_c(cx + dx, cy + dy, &f().small, t, FOG); }
            for k in s { let d = r as f32 * (90 - k.up) as f32 / 90.0; let a = (k.dir as f32).to_radians(); let (x, y) = (cx + (d * a.sin()) as i32, cy - (d * a.cos()) as i32); let c = if k.snr >= 25 { PAPER } else if k.snr > 0 { STEEL } else { 0x55555C }; self.cv.disc(x, y, 5 + k.snr / 8, c); self.cv.text(x + 18, y + 10, &f().small, &format!("{}{}", k.sys, k.id), PAPER); } y += 700;
            let n = |c: char| s.iter().filter(|k| k.sys == c).count(); let l: Vec<String> = [('G', "GPS"), ('R', "GLONASS"), ('E', "Galileo"), ('C', "BeiDou"), ('J', "QZSS")].iter().filter(|k| n(k.0) > 0).map(|k| format!("{} {}", n(k.0), k.1)).collect(); y = self.para(MX, y, CW, &f().body, &format!("{}. {} loud enough to use. The centre is straight up.", l.join(", "), s.iter().filter(|k| k.snr >= 25).count()), FOG); }
        y = self.heading("Mobile network", y); let mut any = false; for d in st.devs.iter().filter(|d| d.kind == "cell") { any = true; self.tone = crate::kinds::tint("cell_tower"); y = self.row(y, "cell_tower", &tidy(d), &d.what, strength(d.dbm).split(' ').next().unwrap_or(""), &format!("go:info:dev:{}", d.id)); } if !any { y = self.para(MX, y, CW, &f().body, "No tower heard yet.", FOG); }
        self.end(y + 20)
    }
    pub fn note(&mut self, y: i32, icon: &str, title: &str, text: &str) -> i32 { let l = f().small.wrap(text, CW - 110); let tl = f().bold.wrap(title, CW - 110); let h = 56 + tl.len() as i32 * 48 + l.len() as i32 * 38; let c = if icon == crate::radio::TOOL { crate::kinds::tint(icon) } else { SIGNAL }; self.pane(y, h, c, false); self.cv.icon(MX + 34, y + 54, false, icon, c); let mut b = y + 64; for t in &tl { self.cv.text(MX + 88, b, &f().bold, t, PAPER); b += 48; } for t in &l { self.cv.text(MX + 88, b - 4, &f().small, t, FOG); b += 38; } y + h + 14 }
    fn globe_page(&mut self, st: &St) {
        let w = &st.world; let y = self.page("World"); let ago = |t: u64| { let m = epoch().saturating_sub(t) / 60; if m < 1 { "just now".to_string() } else if m < 60 { format!("{} min ago", m) } else if m < 2880 { format!("{} h ago", m / 60) } else { format!("{} days ago", m / 1440) } };
        let line = if w.at == 0 { "Connecting to the feeds".to_string() } else { format!("{} events, updated {}. {}", w.events.len(), ago(w.at), match w.kp { Some(k) if k >= 5.0 => "Geomagnetic storm in progress.", Some(k) if k >= 4.0 => "Space weather is unsettled.", Some(_) => "Space weather is quiet.", None => "" }) }; if w.at == 0 { self.anim = true; self.busy_line(TOP); }
        let y = self.para(MX, y, CW, &f().body, line.trim(), FOG) + 40; let (cy, r) = (y + 450, 440); self.hit(0, y - 20, W as i32, 940, "globe"); let t = self.globe(st, 540, cy, r); let mut y = y + 930;
        if let Some(e) = st.event.and_then(|i| w.events.get(i)) { let tl = f().bold.wrap(&e.title, CW - 110); let l = f().small.wrap(&format!("{}{}. {}", e.detail, if e.at > 0 { format!(", {}", ago(e.at)) } else { String::new() }, e.source), CW - 110); let h = tl.len() as i32 * 48 + l.len() as i32 * 38 + 200; if let Some(t) = t { self.tether((t.0, t.1 + 12), (if t.0 > 540 { MX + CW - 40 } else { MX + 40 }, y), 1.0, 1.6, MIST); }
            self.pane(y, h, MIST, false); self.cv.icon(MX + 34, y + 54, false, e.icon, STEEL); let mut b = y + 64; for l in &tl { self.cv.text(MX + 88, b, &f().bold, l, PAPER); b += 48; } for l in &l { self.cv.text(MX + 88, b - 4, &f().small, l, FOG); b += 38; } self.button(MX + 8, y + h - 148, CW - 16, "Ask Astrid about this", "askevent", SIGNAL); y += h + 16; }
        else { self.button(MX, y, CW, "Brief me", "brief", SIGNAL); y += 160; }
        if !w.far.is_empty() || !w.planes.is_empty() { y = self.row(y, "flight", "Aircraft", &format!("{} near you, {} military in the air worldwide", w.planes.len(), w.far.len()), "", "go:air"); } if !w.ships.is_empty() || !w.buoys.is_empty() { y = self.row(y, "directions_boat", "Sea", &format!("{} ships under way in the Baltic, {} ocean buoys worldwide", w.ships.len(), w.buoys.len()), "", "go:sea"); }
        for (i, a) in w.alerts.iter().enumerate() { y = self.row(y, "warning", &a.0, &a.1, "", &format!("go:info:alert:{}", i)); } if !w.events.is_empty() { y = self.heading("Happening now", y); }
        for (i, e) in crate::world::top(w, 6) { y = self.row(y, e.icon, &e.title, &e.detail, &if e.at > 0 { ago(e.at).replace(" ago", "") } else { String::new() }, &format!("event:{}", i)); }
        if !w.heads.is_empty() { y = self.heading("Headlines", y); } for (h, s) in &w.heads { let i = w.events.iter().position(|e| e.title == *h); y = self.row(y, "newspaper", h, s, "", &i.map(|i| format!("event:{}", i)).unwrap_or_default()); }
        y = self.para(MX, y + 20, CW, &f().small, "Sources: USGS, NASA EONET, IODA, NOAA, adsb.lol, Fintraffic digitraffic.fi (CC BY 4.0), BBC News, Al Jazeera. They are told where you are to within 10 km, and only if location is on.", FOG); self.end(y + 20)
    }

    fn air(&mut self, st: &St) {
        let w = &st.world; let mut y = self.page("Aircraft"); if !w.planes.is_empty() { y = self.heading("Near you", y); } for p in &w.planes { y = self.row(y, "flight", &p.call, &format!("{}, {} ft, {} mph", if p.kind.is_empty() { "Aircraft" } else { &p.kind }, p.feet, p.knots * 115 / 100), &format!("{:.0} miles {}", p.km / 1.609, compass(p.bearing)), &format!("go:info:air:{}", p.call)); }
        y = self.heading("Military, worldwide", y); for f in &w.far { let d = w.here.map(|h| crate::world::apart(h, (f.lat, f.lon)) / 1.609); y = self.row(y, "flight", &f.call, &format!("{}, {} ft", if f.kind.is_empty() { "Aircraft" } else { &f.kind }, f.feet), &d.map(|d| format!("{:.0} miles", d)).unwrap_or_default(), &format!("go:info:air:{}", f.call)); }
        y = self.para(MX, y + 24, CW, &f().small, "From volunteers' receivers, shared by adsb.lol. Aircraft that switch their transponder off do not appear.", FOG); self.end(y + 20)
    }
    fn sea(&mut self, st: &St) {
        let w = &st.world; let mut y = self.page("Sea"); let tell = |b: &crate::world::Buoy| [b.wave.map(|v| format!("Waves {:.0} ft", v * 3.281)), b.wind.map(|v| format!("wind {:.0} mph", v * 2.237)), b.water.map(|v| format!("water {:.0}°F", v * 1.8 + 32.0))].into_iter().flatten().collect::<Vec<_>>().join(", "); let mut b: Vec<_> = w.buoys.iter().filter(|b| !tell(b).is_empty()).collect();
        b.sort_by(|a, b| a.km.total_cmp(&b.km)); if w.here.is_some() && !b.is_empty() { y = self.heading("Nearest buoys", y); for b in b.iter().take(3) { y = self.row(y, "waves", &format!("Buoy {}", b.id), &tell(b), &format!("{:.0} miles", b.km / 1.609), &format!("go:info:buoy:{}", b.id)); } }
        b.sort_by(|a, b| b.wave.unwrap_or(0.0).total_cmp(&a.wave.unwrap_or(0.0))); y = self.heading("Highest waves", y); for b in b.iter().take(6) { y = self.row(y, "waves", &format!("Buoy {}", b.id), &tell(b), &format!("{:.0}°, {:.0}°", b.lat, b.lon), &format!("go:info:buoy:{}", b.id)); }
        if !w.ships.is_empty() { y = self.heading("Under way in the Baltic", y); } for s in w.ships.iter().take(120) { y = self.row(y, "directions_boat", &s.name, s.kind, &format!("{:.0} knots", s.knots), &format!("go:info:ship:{}", s.name)); }
        y = self.para(MX, y + 24, CW, &f().small, "Live ship positions cover the Baltic Sea only: that is where they are published openly. Source: Fintraffic digitraffic.fi, CC BY 4.0. Buoys: NOAA, worldwide.", FOG); self.end(y + 20)
    }

    // ---- cards
    fn cards(&mut self, st: &St) {
        let mut y = self.page("Cards"); if st.cards.is_empty() { y = self.empty("dashboard", "No cards yet. Ask Astrid for the weather, the news or a place, and the answer is kept here.", y); }
        for (i, c) in st.cards.iter().enumerate() { y = self.row(y, "dashboard", &c.title, &c.sub, "", &format!("go:card:{}", i)); }
        if st.cards.len() > 1 { self.button(MX, y + 30, CW, "Delete all cards", "ask:clearcards", SLAB); y += 190; } self.end(y)
    }
    fn card(&mut self, st: &St, i: usize) {
        let Some(c) = st.cards.get(i) else { let y = self.page("Card deleted"); return self.end(y) }; let y = self.page(&c.title); let y = card::draw(self, &c.root, y) + 10;
        self.button(MX, y, 300, "Delete", "delcard", SLAB); self.cv.text_r(MX + CW, y + 84, &f().small, &format!("{} of {}, swipe for more", i + 1, st.cards.len()), FOG); self.end(y + 160)
    }

    // ---- settings
    fn settings(&mut self, st: &St) {
        let y = self.page("Settings"); let y = self.slider(y, "brightness_6", st.bright, "slide:brightness"); let y = self.slider(y, if st.vol == 0 { "volume_off" } else { "volume_up" }, st.vol as f32 / 10.0, "slide:volume") + 20;
        let y = self.row(y, "wifi", "Wi-Fi", "", if st.sys.ssid.is_empty() { "Off" } else { st.on() }, "go:wifi"); let y = self.row(y, "cell_tower", "Mobile data", &if st.cell.on && st.cell.state != "on" { st.cell.line() } else { String::new() }, if st.cell.on { st.cell.title() } else { "Off" }, "go:mobile"); let y = self.row(y, "home", "Home network", "Always marked on your map", if st.home.0.is_empty() { "Not set" } else { &st.home.0 }, "go:homenet"); let y = self.toggle(y, "vpn_key", "Tailscale", if st.sys.tail { "Reachable from your workstation" } else { "Not connected" }, st.sys.tail, "tailscale");
        let y = self.heading("Astrid", y); let y = self.row(y, "memory", "Model", "", &st.sys.model, "go:model"); let y = self.row(y, "record_voice_over", "Voice", "", "", "go:voices"); let y = self.row(y, "forum", "Conversations", "", "", "go:chats");
        let y = self.toggle(y, "terminal", "Run commands", "Astrid may change anything on the phone", setting("allow_shell") != "0", "allow_shell"); let y = self.toggle(y, "photo_camera", "Use the camera", "", setting("allow_camera") != "0", "allow_camera"); let y = self.toggle(y, "place", "Use your location", if st.sys.fix { "GPS has a fix" } else { "GPS is searching" }, setting("allow_location") != "0", "allow_location");
        let y = self.toggle(y, "blur_on", "Keep a memory", if st.backup.auto() { "Places, signals and talks, on this phone and in your backup" } else { "Places, signals and talks, on this phone only" }, setting("allow_memory") != "0", "allow_memory"); let y = self.heading("Screen and lock", y); let t = setting("timeout"); let y = self.row(y, "bedtime", "Screen turns off after", "", match t.as_str() { "0" => "Never", "60" => "1 minute", "300" => "5 minutes", _ => "2 minutes" }, "toggle:timeout");
        let y = self.row(y, "lock", "Screen lock", "What opens the phone", match crate::lock::kind() { "pin" => "Passcode", "pattern" => "Pattern", "cube" => "Cube", _ => "Off" }, "go:lock"); let y = self.row(y, "schedule", "Time zone", "", &if setting("tz").is_empty() { "UTC".into() } else { zone_name() }, "go:zone"); let y = self.toggle(y, "tune", "Glitch when waking", "", setting("glitch") != "0", "glitch");
        let y = self.heading("Phone", y); let y = self.row(y, "screenshot", "Take a screenshot", "", "", "shot"); let y = self.row(y, "power_settings_new", "Power", "Restart, turn off, sleep", "", "go:power");
        let y = self.row(y, "cloud", "Backup", if st.backup.repo.is_empty() { "Not set up" } else { &st.backup.repo }, if st.backup.auto() { "On" } else { "Off" }, "go:backup"); let y = self.row(y, "explore", "Offline map", "Streets that work without a network", &if st.area.miles == 0 { "Off".to_string() } else { format!("{} miles", st.area.miles) }, "go:maps"); let y = self.row(y, "directions_car", "Car screen", "Astrid on your car's own display", if setting("car") == "1" { "On" } else { "Off" }, "go:car"); let y = self.row(y, "folder", "Files", "Everything stored on this phone", "", "go:files:/var/vela"); let s = &st.sys; let y = self.row(y, "info", "About", &format!("Astrid OS on Pixel 3a. {:.1} GB free, {}{}", s.free_gb, up(s.uptime_h), if s.ip.is_empty() { String::new() } else { format!(", address {}", s.ip) }), "", ""); self.end(y)
    }
    fn power_rows(&mut self, mut y: i32, sel: i32) -> i32 { // order is fixed: the volume/power key menu in vela-ptt picks by number
        for (i, (n, icon)) in [("Restart", "restart_alt"), ("Turn off", "power_settings_new"), ("Reload the screen", "refresh"), ("Take a screenshot", "screenshot"), ("Cancel", "close"), ("Screen off", "lock"), ("Sleep", "bedtime")].iter().enumerate() { let y0 = y; y = self.row(y, icon, n, "", "", &format!("power:{}", i)); if i as i32 == sel { self.cv.lock(MX - 16, y0 + 4, CW + 32, y - y0 - 8, 26, PAPER); } } y
    }
    fn wifi(&mut self, st: &St) {
        let mut y = self.page("Wi-Fi"); if !st.door().is_empty() { y = self.para(MX, y, CW, &f().body, &format!("{} lets you online after its own page.", st.door()), FOG) + 10; self.button(MX, y, CW, "Sign in", "signin", SIGNAL); y += 160; } if !st.joining.is_empty() { self.anim = true; y = self.para(MX, y, CW, &f().body, &format!("Joining {}", st.joining), SIGNAL) + 24; } if st.nets.is_empty() { y = self.para(MX, y, CW, &f().body, if st.scanning { "Looking for networks" } else { "No networks found." }, FOG) + 30; }
        let home = st.nets.iter().any(|n| st.is_home(n)); if !home && !st.home.0.is_empty() { y = self.row(y, "home", "Home", &format!("{}, {}", st.home.0, if st.at_home() { "connected" } else { "out of range" }), "", "go:homenet"); }
        let mut nets: Vec<&Net> = st.nets.iter().collect(); nets.sort_by_key(|n| !st.is_home(n)); for n in nets { let on = n.ssid == st.sys.ssid; let h = st.is_home(n); self.tone = if h { PAPER } else { crate::kinds::tint(n.icon) }; y = self.row(y, if h { "home" } else { n.icon }, if h { "Home" } else { &n.ssid }, &format!("{}{}, {}", if h { format!("{}, ", n.ssid) } else { String::new() }, strength(n.dbm), if n.sec == "Open" { "no password" } else { n.sec }), if on { "Connected" } else { "" }, &if on { String::new() } else { format!("join:{}", n.ssid) }); }
        self.button(MX, y + 30, 476, if st.scanning { "Searching" } else { "Search again" }, "scan", SLAB); self.button(MX + 492, y + 30, 476, "Home network", "go:homenet", SLAB); self.end(y + 190)
    }
    fn homenet(&mut self, st: &St) {
        let y = self.page("Home network"); let mut y = self.para(MX, y, CW, &f().body, "Your home always stands on the map with a marker, also when you are away. It is called Home everywhere on this phone.", FOG) + 20;
        if !st.home.0.is_empty() { y = self.row(y, "home", &st.home.0, if st.at_home() { "You are here" } else if st.nets.iter().any(|n| st.is_home(n)) { "In range" } else { "Out of range" }, "Home", ""); y = self.row(y, "close", "No home network", "Removes the marker", "", "sethome:"); y = self.heading("Choose another", y + 10); } else { y = self.heading("In range now", y); }
        let mut v: Vec<&Net> = st.nets.iter().filter(|n| !st.is_home(n)).collect(); v.sort_by_key(|n| n.ssid != st.sys.ssid); for n in v { y = self.row(y, "wifi", &n.ssid, &format!("{}, {}", strength(n.dbm), if n.sec == "Open" { "no password" } else { n.sec }), if n.ssid == st.sys.ssid { "Connected" } else { "" }, &format!("sethome:{}", n.ssid)); } self.end(y + 20)
    }

    // ---- conversations
    fn chat(&mut self) {
        let mut y = self.page("Chat"); let m = messages(); if m.is_empty() { y = self.empty("forum", "Nothing said yet. Tap Ask Astrid and speak, or type a message.", y) + 30; }
        for (i, (l, a)) in [("Type", "type"), ("Other chats", "go:chats")].iter().enumerate() { self.button(MX + i as i32 * 492, y, 476, l, a, SLAB); } y += 160;
        for (q, a) in m.iter().rev() { y = self.bubble(y, true, asked(q)); y = self.bubble(y, false, if a.is_empty() || a == "(no answer)" { "No answer" } else { a }) + 20; } self.end(y) // newest first: no scrolling to reach it
    }
    fn chats(&mut self, st: &St) {
        let mut y = self.page("Conversations"); let cur = read("/run/vela-session-current"); let via = read("/run/astrid-session"); let local = via.is_empty() || via == "local"; self.button(MX, y, CW, "New conversation", "newchat", SIGNAL); y = self.heading("On this phone", y + 150);
        for (id, t) in pairs("/run/vela-sessions/index").iter().rev() { y = self.row(y, "forum", t, "", if local && *id == cur { "In use" } else { "" }, &format!("chat:{}", id)); }
        y = self.heading("On your workstation", y); if st.desk.is_empty() { y = self.para(MX, y, CW, &f().body, if st.sys.tail { "No chats found on the workstation." } else { "Connect Tailscale to see them." }, FOG); }
        for (id, t) in &st.desk { y = self.row(y, "computer", t, "", if *id == via { "In use" } else { "" }, &format!("desk:{}", id)); } self.end(y)
    }

    // ---- photos and files
    fn photo_grid(&mut self) {
        let y = self.page("Photos"); let p = photos(); if p.is_empty() { let y = self.empty("photo_library", "No photos yet. Open the camera to take one.", y); return self.end(y) } let s = 320;
        for (i, p) in p.iter().enumerate() { let (cx, cy) = (MX + (i as i32 % 3) * (s + 12), y + (i as i32 / 3) * (s + 12)); if cy > NAV || cy + s < TOP { continue; } let pr = self.hit(cx, cy, s, s, &format!("go:photo:{}", p)); self.cv.rect(cx, cy, s, s, SLAB); if let Some(im) = self.photo(p, 320) { self.cv.image(&im, cx, cy, s, s, true); } if pr { self.cv.lock(cx, cy, s, s, 60, PAPER); } }
        self.end(y + (p.len() as i32 + 2) / 3 * (s + 12))
    }
    fn photo_view(&mut self, p: &str) {
        self.cv.y0 = TOP; self.cv.y1 = NAV; let pic = p.starts_with("/var/v"); let name = p.rsplit('/').next().unwrap_or(""); let bmp = p.ends_with(".bmp");
        if bmp { match self.photo(p, 1080) { Some(im) => self.cv.image(&im, 0, TOP + 10, W as i32, 1690, false), None if !exists(p) => { self.cv.text(MX, 400, &f().body, "This photo was deleted.", FOG); } None => {} } } else { let y = TOP + 40 - self.scroll; let h = card::picture(self, p, 0, y, W as i32); return self.end(y + h); }
        let ts = name.chars().filter(|c| c.is_ascii_digit()).collect::<String>().parse().unwrap_or(0); self.cv.text(MX, NAV - 74, &f().small, &if ts > 0 { when(ts) } else { name.to_string() }, FOG);
        if pic { self.button(MX + CW - 230, NAV - 156, 230, "Delete", &format!("ask:rm:{}", p), SLAB); self.button(MX + CW - 230 - 270, NAV - 156, 250, "Describe", &format!("look:{}", p), SIGNAL); }
    }
    fn files(&mut self, d: &str) {
        let mut y = self.page(if d == "/var/vela" { "Files" } else { d.rsplit('/').next().unwrap_or(d) }); let mut v: Vec<(bool, String, u64)> = std::fs::read_dir(d).map(|r| r.flatten().filter_map(|e| { let m = std::fs::metadata(e.path()).ok()?; Some((!m.is_dir(), e.file_name().to_string_lossy().to_string(), m.len())) }).filter(|e| !e.1.starts_with('.') && e.1 != "lost+found").collect()).unwrap_or_default();
        v.sort(); if v.is_empty() { y = self.empty("folder", "This folder is empty.", y); }
        for (file, n, size) in v.iter().take(300) { let p = format!("{}/{}", d, n); let open = if !file { format!("go:files:{}", p) } else if n.ends_with(".bmp") { format!("go:photo:{}", p) } else if ["txt", "md", "log", "json", "bin", "csv"].iter().any(|x| n.ends_with(x)) && *size < 400_000 || !n.contains('.') { format!("go:text:{}", p) } else { String::new() };
            y = self.row(y, if *file { "insert_drive_file" } else { "folder" }, n, "", &if *file { human(*size) } else { String::new() }, &open); } self.end(y)
    }
    fn text_file(&mut self, p: &str) { let y = self.page(p.rsplit('/').next().unwrap_or(p)); let t = std::fs::read(p).map(|b| String::from_utf8_lossy(&b[..b.len().min(40_000)]).to_string()).unwrap_or_default(); let y = self.para(MX, y, CW, &f().mono, if t.trim().is_empty() { "This file is empty." } else { &t }, PAPER); self.end(y) }

    // ---- camera: objects it recognises get the same frame and tether as the map
    fn camera(&mut self, _st: &St) {
        let (x0, y0, w, h) = (0, 120, 1080, 1440);
        if self.view() { let mut taken: Vec<(i32, i32, i32)> = vec![]; let over = read("/run/vela-view-overlay.txt"); let boxes = in_view(&over, w, h); let pts = points(&over, w, h); (self.cv.y0, self.cv.y1) = (y0, y0 + h); let of = |p: &(i32, i32)| boxes.iter().position(|b| p.0 >= b.1 && p.1 >= b.2 && p.0 <= b.1 + b.3 && p.1 <= b.2 + b.4);
            // the points it is really following; on something it has named, joined up
            for (i, p) in pts.iter().enumerate() { let b = of(p); if b.is_some() { let near = pts.iter().enumerate().filter(|(j, q)| *j != i && of(q) == b).min_by_key(|(_, q)| (q.0 - p.0).pow(2) + (q.1 - p.1).pow(2)); if let Some((_, q)) = near { self.cv.line(p.0 + x0, p.1 + y0, q.0 + x0, q.1 + y0, 1.4, SIGNAL); } self.cv.disc(p.0 + x0, p.1 + y0, 4, SIGNAL); } else { self.cv.disc(p.0 + x0, p.1 + y0, 2, PAPER); } }
            (self.cv.y0, self.cv.y1) = (0, H as i32); for (name, bx, by, bw, bh) in boxes {
            let (bx, by) = (bx + x0, by + y0); self.cv.lock(bx, by, bw, bh, 40.min(bw / 3).min(bh / 3), PAPER);
            let s = f().small.fit(&name, 380); let lw = f().small.width(&s) + 40; let lx = (bx + 16).min(w - lw - 8); let mut ly = by + 16; while taken.iter().any(|t| lx < t.0 + t.2 && t.0 < lx + lw && (ly - t.1).abs() < 62) { ly += 62; } taken.push((lx, ly, lw));
            self.cv.plate(lx, ly, lw, 54, 14, VOID); self.cv.text(lx + 20, ly + 37, &f().small, &s, PAPER);
        } }
        // light and focus: a finger on the picture chooses what matters; below it what the sensor does, and darker or brighter than it would choose
        let info = read("/run/vela-view-info"); let v: Vec<&str> = info.split('|').collect(); if let [iso, time, ev, spot, lens] = v[..] {
            self.hit(x0, y0, w, h, "aim"); let at: Vec<f32> = spot.split(' ').filter_map(|n| n.parse().ok()).collect(); if let [x, y] = at[..] { if lens == "seek" || spot != "0.500 0.500" { let (x, y) = ((x * w as f32) as i32 + x0, (y * h as f32) as i32 + y0); self.cv.lock(x - 80, y - 80, 160, 160, 34, if lens == "seek" { MIST } else { PAPER }); } }
            self.cv.text(MX, 1640, &f().mono, &format!("{}  {} s", iso, time), FOG); let ev = ev.parse::<i32>().unwrap_or(0) as f32 / 2.0; self.cv.text_c(890, 1642, &f().small, &if ev == 0.0 { "Light".to_string() } else { format!("{:+.1}", ev) }, if ev == 0.0 { FOG } else { PAPER });
            for (x, s, a) in [(700, "-", "bright:-1"), (960, "+", "bright:1")] { let p = self.hit(x, 1570, 120, 120, a); self.cv.text_c(x + 60, 1652, &f().h1, s, if p { MIST } else { PAPER }); } }
        let p = self.hit(420, 1690, 240, 240, "shutter"); self.cv.disc(540, 1810, if p { 70 } else { 78 }, PAPER); self.cv.arc(540, 1810, 96, 3, 1.0, PAPER);
        let mono = setting("viewfinder") != "0"; for (x, y, i, a, on) in [(110, 1710, "photo_library", "go:photos", false), (770, 1710, "cameraswitch", "flip", false), (770, 1960, "invert_colors", "toggle:viewfinder", mono), (110, 1960, "close", "back", false)] { let p = self.hit(x, y, 200, 200, a); self.cv.hex(x + 100, y + 100, 70, if p { PAPER } else { EDGE }, GLASS); self.cv.icon(x + 100, y + 100, false, i, if on { SIGNAL } else { PAPER }); }
    }
    /// What the camera sees, or that it is starting.
    fn view(&mut self) -> bool {
        let (x0, y0, w, h) = (0, 120, 1080, 1440); let raw = std::fs::read("/run/vela-view.raw").unwrap_or_default(); let k = ((raw.len() / 36) as f64).sqrt() as usize; // 3:4 picture, 3 bytes a pixel
        match Image::rgb(k * 3, k * 4, &raw) { Some(im) if k > 0 => { self.cv.image(&im, x0, y0, w, h, true); if setting("viewfinder") != "0" { self.cv.grain(y0, y0 + h); } } _ => if exists("/run/vela-view-over") && age_ms("/run/vela-view-over") > 1500 { self.cv.text_c(540, 780, &f().body, "The camera did not start", PAPER); let a = format!("go:{}", self.at.0); self.button(270, 830, 540, "Try again", &a, SLAB); } else { self.cv.text_c(540, 800, &f().body, "Starting the camera", FOG); } } k > 0
    }
    /// The camera, looking for a code. `what`: "sx" for SimpleX, "mesh" for a Meshtastic channel.
    fn scan(&mut self, what: &str) {
        self.view(); self.cv.lock(150, 450, 780, 780, 110, PAPER); self.cv.text(MX, 1660, &f().h1, if what == "esim" { "Scan the eSIM code" } else if what == "sx" { "Scan a SimpleX code" } else { "Scan a channel code" }, PAPER);
        self.para(MX, 1690, CW, &f().body, "Hold the phone still, with the whole code in the frame. You are asked before anything happens.", FOG); self.button(MX, 2030, CW, "Close", "back", SLAB);
    }
    fn video(&mut self, st: &St) { self.anim = true; let l: Vec<&str> = st.video.lines().collect(); let cw = f().mono.width("M"); let cols = l.iter().map(|l| l.chars().count()).max().unwrap_or(0) as i32; self.cv.text(MX, 220, &f().h1, &f().h1.fit(&read("/run/vela-play-active"), CW), PAPER);
        for (i, l) in l.iter().enumerate() { self.cv.text(((W as i32 - cols * cw) / 2).max(0), 360 + i as i32 * 30, &f().mono, l, PAPER); } self.button(MX, 2030, CW, "Stop", "stopvideo", SLAB); }

    // ---- overlays
    fn turn(&mut self, st: &St) {
        self.hits.clear(); let top = 1230; self.cv.dim(0, H as i32, 150); self.front(top, SIGNAL); let t = &st.turn;
        let name = match t.stage.as_str() { "recording" => "Listening", "transcribing" => "Reading what you said", "speaking" => "Speaking", "done" => "Astrid", _ => "Working on it" };
        let quiet = t.stage == "speaking" || t.stage == "done"; self.cv.mark(MX + 88, top + 110, 176, if quiet { None } else { Some(self.t as f32 / 2400.0) }); self.cv.text(MX + 206, top + 126, &f().h2, name, if t.stage == "recording" { PAPER } else { MIST });
        let mut y = top + 210; if !t.heard.is_empty() { for l in f().body.wrap(&t.heard, CW).iter().take(3) { self.cv.text(MX, y + 38, &f().body, l, FOG); y += 49; } y += 26; } else if t.stage == "recording" { self.para(MX, y, CW, &f().body, "Speak now. It stops by itself when you do.", FOG); }
        if !t.reply.is_empty() { let l = f().body.wrap(&t.reply, CW); let room = ((2010 - y) / 52).max(1) as usize; let total = t.reply.chars().count().max(1); let said = (t.progress * total as f32) as usize; let mut n = 0; let mut cur = l.len(); for (i, x) in l.iter().enumerate() { n += x.chars().count() + 1; if n > said { cur = i; break; } } // follow the voice
            let from = cur.saturating_sub(room / 2).min(l.len().saturating_sub(room)); for (i, x) in l.iter().enumerate().skip(from).take(room) { self.cv.text(MX, y + 40, &f().body, x, if i <= cur { PAPER } else { 0x6B6B74 }); y += 52; } }
        self.button(MX, 2046, CW, if t.stage == "done" { "Close" } else { "Stop" }, "stop", SLAB);
    }
    fn sheet(&mut self, title: &str, detail: &str, c: u32, yes: &str, ya: &str, no: &str, na: &str) {
        self.hits.clear(); let l = f().body.wrap(detail, CW); let l = &l[..l.len().min(22)]; let tl = f().h1.wrap(title, CW); let h = 110 + tl.len() as i32 * 74 + l.len() as i32 * 49 + 230; let y = H as i32 - h; self.cv.dim(0, H as i32, 170); self.front(y, if c == BREACH { BREACH } else { MIST }); let mut b = y + 118;
        for t in &tl { self.cv.text(MX, b, &f().h1, t, PAPER); b += 74; } b -= 34; for t in l { self.cv.text(MX, b + 38, &f().body, t, FOG); b += 49; }
        self.button(MX, H as i32 - 176, 472, no, na, SLAB); self.button(MX + 496, H as i32 - 176, 472, yes, ya, if c == BREACH { BREACH } else { SIGNAL });
    }
    fn keyboard(&mut self, k: &Kb) {
        let live = k.target == "webpage"; if live { self.hit(0, 1384, W as i32, H as i32, "kb:NONE"); } else { self.hits.clear(); self.cv.dim(0, H as i32, 150); } let top = 1400; self.front(top - 16, EDGE); self.cv.text(MX, top + 48, &f().small, &k.title, FOG); let p = self.hit(W as i32 - 160, top, 160, 100, "kb:CLOSE"); self.cv.icon(W as i32 - 76, top + 44, false, "close", if p { PAPER } else { FOG });
        let mut s = k.text.clone(); while f().body.width(&s) > CW - 20 { s = s.chars().skip(1).collect(); } let e = self.cv.text(MX, top + 118, &f().body, &s, PAPER); if !live { self.cv.rect(e + 4, top + 84, 3, 44, SIGNAL); }
        let rows: [&str; 3] = match k.layer { 0 => ["qwertyuiop", "asdfghjkl", "zxcvbnm"], 1 => ["1234567890", "@#$_&-+()/", "*\"':;!?"], _ => ["~`|^={}[]\\", "%<>€£¥§°•…", "“”‘’–¿¡"] };
        for (r, keys) in rows.iter().enumerate() { let n = keys.chars().count() as i32; let y = top + 158 + r as i32 * 160; let x0 = (W as i32 - n * 106) / 2; for (i, ch) in keys.chars().enumerate() { let c = if k.shift && k.layer == 0 { ch.to_uppercase().next().unwrap() } else { ch }; self.key(x0 + i as i32 * 106 + 5, y, 96, &c.to_string(), "", &format!("kb:{}", c), 0x1E1E21); } }
        let y = top + 158 + 320; if k.layer == 0 { self.key(6, y, 152, "", "keyboard_arrow_up", "kb:SHIFT", if k.shift { MIST } else { VOID }); } else { self.key(6, y, 152, if k.layer == 1 { "=\\<" } else { "123" }, "", "kb:MORE", VOID); } self.key(922, y, 152, "", "backspace", "kb:BKSP", VOID);
        let y = y + 160; self.key(6, y, 176, if k.layer == 0 { "123" } else { "abc" }, "", "kb:LAYER", VOID); self.key(193, y, 96, ",", "", "kb:,", 0x1E1E21); self.key(299, y, 472, " ", "", "kb: ", 0x1E1E21); self.key(781, y, 96, ".", "", "kb:.", 0x1E1E21); self.key(887, y, 187, "", if k.target == "ask" || k.target.starts_with("smsto") { "send" } else { "check" }, "kb:SEND", PAPER);
    }
    fn key(&mut self, x: i32, y: i32, w: i32, s: &str, icon: &str, act: &str, bg: u32) { let p = self.hit(x - 5, y - 6, w + 10, 160, act); let bg = if p { PAPER } else { bg }; let fg = if bg == PAPER || bg == MIST { VOID } else { PAPER }; self.cv.plate(x, y, w, 140, 16, bg); if icon.is_empty() { self.cv.text_c(x + w / 2, y + 84, if s.chars().count() > 1 { &f().small } else { &f().h2 }, s, fg); } else { self.cv.icon(x + w / 2, y + 70, false, icon, fg); } }
}
/// Trackers without their owner that have stayed close for ten minutes or more, and for how long.
pub fn with_you(st: &St) -> Vec<(&Dev, u64)> { let now = epoch(); st.devs.iter().filter(|d| d.kind == "bt" && d.what.contains(" away from ") && d.dbm > -80).filter_map(|d| { let m = now.saturating_sub(*st.first.get(&d.id)?) / 60; (m >= 10).then_some((d, m)) }).collect() }
/// One line on what the radios hear.
impl St {
    /// The network you chose as home. The same name without its password is someone else.
    pub fn is_home(&self, n: &Net) -> bool { !self.home.0.is_empty() && n.ssid == self.home.0 && (self.home.1 || n.sec != "Open") }
    /// The network we are on, if it wants a sign-in.
    pub fn door(&self) -> &str { if self.portal == self.sys.ssid { &self.portal } else { "" } }
    pub fn at_home(&self) -> bool { !self.home.0.is_empty() && self.sys.ssid == self.home.0 }
    pub fn on(&self) -> &str { if self.at_home() { "Home" } else { &self.sys.ssid } }
}
/// The same in figures, for the corner of the home screen.
fn counts(st: &St) -> Vec<(usize, &'static str)> { let n = |k: &str| st.devs.iter().filter(|d| d.kind == k).count(); vec![(st.nets.len(), "networks"), (n("bt"), "Bluetooth"), (n("lan"), if st.home.0.is_empty() || st.at_home() { "at home" } else { "on Wi-Fi" }), (n("cell"), "towers"), (st.world.planes.len(), "aircraft")].into_iter().filter(|c| c.0 > 0).map(|c| (c.0, if c == (1, "networks") { "network" } else if c == (1, "towers") { "tower" } else { c.1 })).collect() }
pub fn around(st: &St) -> String { let n = |k: &str| st.devs.iter().filter(|d| d.kind == k).count(); let mut v = vec![]; let mut add = |c: usize, one: &str, many: &str| if c > 0 { v.push(format!("{} {}", c, if c == 1 { one } else { many })); }; add(st.nets.len(), "network", "networks"); add(n("bt"), "Bluetooth device", "Bluetooth devices"); if st.home.0.is_empty() || st.at_home() { add(n("lan"), "device at home", "devices at home"); } else { add(n("lan"), "device on this Wi-Fi", "devices on this Wi-Fi"); } add(n("cell"), "mobile tower", "mobile towers"); add(st.world.planes.len(), "aircraft", "aircraft"); if v.is_empty() { "Listening for signals".into() } else { v.join(", ") } }
/// The page with details for something picked in the picture, if it has one.
pub fn page_of(st: &St, node: &str) -> String { if node.is_empty() || ["me", "Astrid", "Workstation"].contains(&node) { String::new() } else if node.starts_with("dev:") || node.starts_with("air:") { node.into() } else if st.nets.iter().any(|n| n.ssid == node) { format!("net:{}", node) } else { String::new() } }
pub fn compass(r: f32) -> &'static str { ["north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest"][((r.to_degrees() + 22.5).rem_euclid(360.0) / 45.0) as usize % 8] }
fn up(h: u64) -> String { if h == 0 { "up under an hour".into() } else if h < 48 { format!("up {} h", h) } else { format!("up {} days", h / 24) } }
pub fn human(n: u64) -> String { if n < 1024 { format!("{} B", n) } else if n < 1 << 20 { format!("{} KB", n >> 10) } else if n < 1 << 30 { format!("{} MB", n >> 20) } else { format!("{:.1} GB", n as f64 / (1u64 << 30) as f64) } }
pub fn photos() -> Vec<String> { let mut v: Vec<(u64, String)> = std::fs::read_dir("/var/vela/Pictures").map(|r| r.flatten().map(|e| e.file_name().to_string_lossy().to_string()).filter(|n| n.ends_with(".bmp")).map(|n| (n.chars().filter(|c| c.is_ascii_digit()).collect::<String>().parse().unwrap_or(0), n)).collect()).unwrap_or_default(); v.sort(); v.into_iter().rev().map(|(_, n)| format!("/var/vela/Pictures/{}", n)).collect() }
pub fn pairs(p: &str) -> Vec<(String, String)> { let v: Vec<_> = read(p).lines().filter_map(|l| l.split_once('|')).map(|(a, b)| (a.to_string(), b.to_string())).collect(); if v.is_empty() && p.ends_with("index") { vec![("default".into(), "Main".into())] } else { v } }
/// Objects the camera sees as (name, x, y, w, h) inside the picture: at most three, no repeats, none that is just the whole picture.
/// The points being followed: lines of .|x|y in thousandths.
pub fn points(t: &str, w: i32, h: i32) -> Vec<(i32, i32)> { t.lines().filter_map(|l| { let mut v = l.strip_prefix(".|")?.split('|').map(|v| v.parse::<i32>().ok().filter(|v| (0..=1000).contains(v))); Some((v.next()?? * w / 1000, v.next()?? * h / 1000)) }).take(200).collect() }
pub fn in_view(t: &str, w: i32, h: i32) -> Vec<(String, i32, i32, i32, i32)> {
    let mut out: Vec<(String, i32, i32, i32, i32)> = vec![];
    for l in t.lines() { let v: Vec<&str> = l.split('|').collect(); if v.len() < 6 || out.len() == 3 || out.iter().any(|o| o.0 == v[0]) { continue; }
        let g = |i: usize| v[i].parse::<i32>().unwrap_or(0); let (x, y) = (g(2).clamp(0, 940), g(3).clamp(0, 940)); let (r, b) = ((g(2) + g(4)).clamp(x + 60, 1000), (g(3) + g(5)).clamp(y + 60, 1000));
        if (r - x) * (b - y) > 850_000 { continue; } out.push((v[0].to_string(), x * w / 1000, y * h / 1000, (r - x) * w / 1000, (b - y) * h / 1000)); }
    out
}
/// What the person tapped or said, without the instructions a card button wraps round it.
pub fn asked(q: &str) -> &str { let q = q.strip_prefix("Generate an openui-lang screen for: ").unwrap_or(q); q.split(". Call device action=").next().unwrap_or(q) }
/// The last exchanges: the saved conversation, then anything only the voice log has (answers made on the phone itself).
fn messages() -> Vec<(String, String)> {
    let cur = read("/run/vela-session-current"); let mut v: Vec<(String, String)> = read(&format!("/run/vela-sessions/{}.md", if cur.is_empty() || cur.contains('/') { "default" } else { &cur })).lines().filter_map(|l| l.strip_prefix("- User: ")?.split_once(" | Astrid: ")).map(|(a, b)| (a.to_string(), b.to_string())).collect();
    if cur.is_empty() || cur == "default" { let log = read("/run/vela-convo.log"); let mut q = String::new(); for l in log.lines() { if let Some(t) = l.strip_prefix("YOU: ") { q = t.to_string(); } else if let Some((_, a)) = l.strip_prefix("VELA").and_then(|r| r.split_once(": ")) { if !v.iter().any(|m| m.0 == q) { v.push((std::mem::take(&mut q), a.to_string())); } } } }
    let n = v.len().saturating_sub(40); v.split_off(n)
}
