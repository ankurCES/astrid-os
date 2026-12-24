// openui-lang: the small UI language Astrid answers with. Parser first, then the cards it draws.
use crate::{gfx::*, ui::*};
pub const SEP: char = '\u{1f}'; // between action steps; cannot be typed into a card's text
#[derive(Clone, Debug, PartialEq)]
pub enum OVal { Named(String, Box<OVal>), S(String), N(f64), B(bool), Null, Arr(Vec<OVal>), Obj(Vec<(String, OVal)>), Ref(String), Call(String, Vec<OVal>) }
struct OP { cs: Vec<char>, i: usize }
impl OP {
    fn ws(&mut self) { while self.i < self.cs.len() && self.cs[self.i].is_whitespace() { self.i += 1; } }
    fn peek(&self) -> char { self.cs.get(self.i).copied().unwrap_or('\0') }
    fn string(&mut self) -> String { self.i += 1; let mut out = String::new(); while self.i < self.cs.len() { let c = self.cs[self.i]; self.i += 1; if c == '"' { break; } if c == '\\' { if self.i < self.cs.len() { let e = self.cs[self.i]; self.i += 1; match e { 'n' => out.push('\n'), 't' => out.push('\t'), '"' => out.push('"'), '\\' => out.push('\\'), o => out.push(o) } } } else { out.push(c); } } out }
    fn ident(&mut self) -> String { let mut s = String::new(); while self.i < self.cs.len() { let c = self.cs[self.i]; if c.is_alphanumeric() || c == '_' || c == '-' || c == '@' { s.push(c); self.i += 1; } else { break; } } s }
    fn val(&mut self) -> OVal {
        self.ws(); let c = self.peek();
        match c {
            '"' => OVal::S(self.string()),
            '[' => { self.i += 1; let mut v = Vec::new(); loop { self.ws(); if self.peek() == ']' { self.i += 1; break; } if self.i >= self.cs.len() { break; } let x = self.val(); v.push(x); self.ws(); if self.peek() == ',' { self.i += 1; } else if self.peek() == ']' { self.i += 1; break; } else if self.i >= self.cs.len() { break; } else { self.i += 1; } } OVal::Arr(v) }
            '{' => { self.i += 1; let mut o = Vec::new(); loop { self.ws(); if self.peek() == '}' { self.i += 1; break; } if self.i >= self.cs.len() { break; }
                let key = if self.peek() == '"' { self.string() } else { self.ident() };
                self.ws(); if self.peek() == ':' { self.i += 1; }
                let v = self.val(); o.push((key, v)); self.ws(); if self.peek() == ',' { self.i += 1; } else if self.peek() == '}' { self.i += 1; break; } else if self.i >= self.cs.len() { break; } else { self.i += 1; } } OVal::Obj(o) }
            '-' | '0'..='9' => { let mut s = String::new(); while self.i < self.cs.len() && (self.cs[self.i].is_ascii_digit() || self.cs[self.i] == '.' || self.cs[self.i] == '-') { s.push(self.cs[self.i]); self.i += 1; } OVal::N(s.parse().unwrap_or(0.0)) }
            '@' | 'a'..='z' | 'A'..='Z' | '_' => {
                let id = self.ident();
                self.ws();
                if self.peek() == '(' { self.i += 1; let mut args = Vec::new(); loop { self.ws(); if self.peek() == ')' { self.i += 1; break; } if self.i >= self.cs.len() { break; }
                        let a = self.val(); args.push(a); self.ws(); if self.peek() == ',' { self.i += 1; } else if self.peek() == ')' { self.i += 1; break; } else if self.i >= self.cs.len() { break; } else { self.i += 1; } } OVal::Call(id, args) }
                else if self.peek() == ':' { self.i += 1; OVal::Named(id, Box::new(self.val())) }
                else { match id.as_str() { "true" => OVal::B(true), "false" => OVal::B(false), "null" => OVal::Null, _ => OVal::Ref(id) } }
            }
            _ => { self.i += 1; OVal::Null }
        }
    }
}
pub fn oui_parse(src: &str) -> Vec<(String, OVal)> {
    let mut p = OP { cs: src.chars().collect(), i: 0 };
    let mut out = Vec::new();
    loop {
        p.ws(); if p.i >= p.cs.len() { break; }
        let start = p.i;
        let name = p.ident();
        if name.is_empty() { p.i += 1; continue; }
        p.ws(); if p.peek() == '=' { p.i += 1; let v = p.val(); out.push((name, v)); }
        else { if p.i == start { p.i += 1; } while p.i < p.cs.len() && p.cs[p.i] != '\n' { p.i += 1; } }
        while p.i < p.cs.len() && p.cs[p.i] != '\n' { p.i += 1; }
    }
    out
}
pub fn oui_resolve(v: &OVal, env: &Vec<(String, OVal)>, depth: u8) -> OVal {
    if depth > 24 { return OVal::Null; }
    match v {
        OVal::Ref(n) => { for (k, val) in env.iter() { if k == n { return oui_resolve(val, env, depth + 1); } } OVal::Null }
        OVal::Arr(a) => OVal::Arr(a.iter().map(|x| oui_resolve(x, env, depth + 1)).collect()),
        OVal::Obj(o) => OVal::Obj(o.iter().map(|(k, x)| (k.clone(), oui_resolve(x, env, depth + 1))).collect()),
        OVal::Call(n, a) => OVal::Call(n.clone(), a.iter().map(|x| oui_resolve(x, env, depth + 1)).collect()),
        OVal::Named(k, x) => OVal::Named(k.clone(), Box::new(oui_resolve(x, env, depth + 1))),
        x => x.clone(),
    }
}
pub fn oui_s(v: &OVal) -> String { match v { OVal::S(s) => s.clone(), OVal::N(n) => { if n.fract() == 0.0 { format!("{}", *n as i64) } else { format!("{}", n) } }, OVal::B(b) => b.to_string(), _ => String::new() } }
pub fn oui_action_val(v: &OVal) -> String {
    // Action([@ToAssistant("..."), @Device("a","b")]) -> encoded string
    let items = match v { OVal::Arr(a) => a.clone(), OVal::Call(n, a) if n == "Action" => match a.get(0) { Some(OVal::Arr(arr)) => arr.clone(), Some(x) => vec![x.clone()], _ => vec![] }, x => vec![x.clone()] };
    let mut out = String::new();
    for it in items {
        if let OVal::Call(n, a) = it {
            let step = match n.as_str() {
                "@ToAssistant" => format!("T:{}", a.first().map(oui_s).unwrap_or_default()),
                "@Device" => format!("D:{}|{}", a.first().map(oui_s).unwrap_or_default(), a.get(1).map(oui_s).unwrap_or_default()),
                "@Ui" => format!("U:{}", a.first().map(oui_s).unwrap_or_default()),
                "@OpenUrl" => format!("T:Open {}", a.first().map(oui_s).unwrap_or_default()),
                _ => format!("U:{}", n),
            };
            if out.is_empty() { out = step.replace(SEP, " "); } else { out.push(SEP); out.push_str(&step.replace(SEP, " ")); }
        }
    }
    out
}

fn num(v: &OVal) -> f64 { match v { OVal::N(n) => *n, OVal::S(s) => s.trim_end_matches('%').parse().unwrap_or(0.0), _ => 0.0 } }
/// Argument by name if the program named it, otherwise by position.
fn arg<'a>(a: &'a [OVal], i: usize, name: &str) -> &'a OVal {
    a.iter().find_map(|v| match v { OVal::Named(k, v) if k == name => Some(&**v), _ => None }).or_else(|| a.get(i).filter(|v| !matches!(v, OVal::Named(..)))).unwrap_or(&OVal::Null)
}
fn txt(a: &[OVal], i: usize, name: &str) -> String { oui_s(arg(a, i, name)) }
fn list(v: &OVal) -> &[OVal] { match v { OVal::Arr(a) => a, _ => &[] } }
fn field<'a>(v: &'a OVal, k: &str) -> &'a OVal { match v { OVal::Obj(o) => o.iter().find(|(n, _)| n == k).map(|(_, v)| v).unwrap_or(&OVal::Null), _ => &OVal::Null } }
fn action(v: &OVal) -> String { if matches!(v, OVal::Null) { String::new() } else { oui_action_val(v) } }

pub struct Card { pub src: String, pub root: OVal, pub title: String, pub sub: String }
impl Card {
    pub fn parse(src: &str) -> Option<Card> {
        let env = oui_parse(src); let root = oui_resolve(&env.iter().find(|(k, _)| k == "root")?.1, &env, 0);
        let kids = match &root { OVal::Call(_, a) => list(arg(a, 0, "children")), _ => return None };
        let head = kids.iter().find_map(|k| match k { OVal::Call(n, a) if n == "CardHeader" => Some((txt(a, 0, "title"), txt(a, 1, "subtitle"))), _ => None });
        let (title, sub) = head.map(|(t, s)| (t, commas(&s))).unwrap_or_else(|| ("Untitled".into(), String::new()));
        Some(Card { src: src.to_string(), title, sub, root })
    }
}
fn icon_name(n: &str) -> &str {
    match n { "battery-full" | "battery" => "battery_full", "sun" | "clear" => "wb_sunny", "brightness" => "brightness_6", "volume" | "speaker" => "volume_up", "hard-drive" | "files" | "file" => "folder", "power" => "power_settings_new",
        "camera" => "photo_camera", "message-circle" | "chat" | "sessions" => "forum", "map-pin" | "navigation" | "location" => "place", "zap" => "bolt", "globe" | "web" | "news" => "public", "clock" | "timer" => "schedule", "calendar" => "calendar_today",
        "user" | "users" => "person", "check-circle" => "check", "x" => "close", "alert-triangle" => "warning", "music" => "music_note", "snow" | "snowflake" => "ac_unit", "rain" | "cloud-rain" | "drizzle" => "umbrella", "wind" => "air",
        "thermometer" => "thermostat", "cpu" => "memory", "monitor" | "laptop" => "computer", "phone" => "smartphone", "coffee" => "local_cafe", "newspaper" | "book" => "article", "lock" => "lock", "eye" => "visibility", "bell" => "notifications", n => n }
}

pub fn draw(ui: &mut Ui, v: &OVal, y: i32) -> i32 { node(ui, v, y) }
fn node(ui: &mut Ui, v: &OVal, mut y: i32) -> i32 {
    let (name, a) = match v { OVal::Call(n, a) => (n.as_str(), a.as_slice()), OVal::Arr(a) => { for x in a { y = node(ui, x, y); } return y; } OVal::Named(_, v) => return node(ui, v, y), _ => return y };
    let (x, w) = (MX, CW);
    match name {
        "Card" => node(ui, arg(a, 0, "children"), y),
        "CardHeader" => { // the page already shows the title
            let s = commas(&txt(a, 1, "subtitle")); if s.is_empty() { y } else { ui.para(x, y, w, &f().body, &s, FOG) + 24 } }
        "TextContent" => { let s = txt(a, 1, "style"); let (fo, c) = if s.contains("large") || s.contains("heavy") { (&f().h2, PAPER) } else if s.contains("small") { (&f().small, FOG) } else { (&f().body, PAPER) }; ui.para(x, y, w, fo, &txt(a, 0, "text"), c) + 28 }
        "TextCallout" => {
            let v = txt(a, 0, "variant"); let (c, i) = if v.starts_with("warn") { (FLARE, "warning") } else if v == "danger" || v == "error" { (BREACH, "error") } else if v == "success" { (STEEL, "check") } else { (STEEL, "info") };
            let y0 = y + 14; ui.cv.icon(x + 26, y0 + 28, false, i, c);
            let mut e = ui.para(x + 80, y0, w - 80, &f().bold, &txt(a, 1, "title"), PAPER); let d = txt(a, 2, "description"); if !d.is_empty() { e = ui.para(x + 80, e + 4, w - 80, &f().body, &d, FOG); }
            ui.cv.rect(x + 25, y0 + 66, 2, (e - y0 - 66).max(0), c); e + 40
        }
        "HeroStat" => {
            let (val, lab, sub) = (txt(a, 0, "value"), sentence(&txt(a, 1, "label")), commas(&txt(a, 2, "sublabel"))); let b = y + 60;
            let val = f().h1.fit(&val, w); let e = ui.cv.text(x, b, &f().h1, &val, PAPER);
            if !lab.is_empty() && e + 30 + f().h2.width(&lab) <= x + w { ui.cv.text(e + 30, b, &f().h2, &lab, PAPER); y = b + 24; } else { y = ui.para(x, b + 20, w, &f().bold, &lab, PAPER); }
            if sub.is_empty() { y + 28 } else { ui.para(x, y, w, &f().body, &sub, FOG) + 32 }
        }
        "StatTiles" => {
            let items = list(arg(a, 0, "items"));
            for (i, it) in items.iter().enumerate() {
                let (cx, cw) = (x + (i as i32 % 2) * (w / 2 + 12), w / 2 - 12); let d = oui_s(field(it, "delta"));
                ui.cv.rect(cx, y, cw, 1, LINE); ui.cv.text(cx, y + 48, &f().small, &f().small.fit(&oui_s(field(it, "label")), cw), FOG);
                let e = ui.cv.text(cx, y + 116, &f().h2, &f().h2.fit(&oui_s(field(it, "value")), cw), PAPER);
                if !d.is_empty() { ui.cv.text(e + 20, y + 112, &f().small, &d, if d.starts_with('-') { BREACH } else { 0x5FD08A }); }
                if i % 2 == 1 || i + 1 == items.len() { y += 148; }
            }
            y + 16
        }
        "ListBlock" => { y = heading(ui, &txt(a, 1, "header"), y); for it in list(arg(a, 0, "items")) { y = node(ui, it, y); } y + 24 }
        "ListItem" => {
            let lead = match arg(a, 2, "leading") { OVal::S(s) => s.clone(), o => oui_s(field(o, "src")) };
            ui.row(y, if lead.is_empty() { "" } else { icon_name(&lead) }, &txt(a, 0, "title"), &txt(a, 1, "subtitle"), &txt(a, 3, "trailing"), &action(arg(a, 4, "action")))
        }
        "Toggle" => { let s = if matches!(arg(a, 1, "on"), OVal::B(true)) { "On" } else { "Off" }; ui.row(y, icon_name(&txt(a, 2, "icon")), &txt(a, 0, "title"), &txt(a, 3, "subtitle"), s, "") }
        "KVList" => {
            y = heading(ui, &txt(a, 1, "header"), y);
            for r in list(arg(a, 0, "items")) {
                let (l, v) = (oui_s(field(r, "label")), oui_s(field(r, "value"))); let lw = f().body.width(&l);
                ui.cv.rect(x, y, w, 1, LINE);
                if lw + 40 + f().bold.width(&v) <= w { ui.cv.text(x, y + 60, &f().body, &l, FOG); ui.cv.text_r(x + w, y + 60, &f().bold, &v, PAPER); y += 88; }
                else { let e = ui.para(x, y + 16, w, &f().body, &l, FOG); y = ui.para(x, e, w, &f().bold, &v, PAPER) + 18; }
            }
            y + 24
        }
        "Bubbles" => { for m in list(arg(a, 0, "messages")) { y = ui.bubble(y, matches!(field(m, "me"), OVal::B(true)), &oui_s(field(m, "text"))); } y + 12 }
        "Chips" => {
            let mut cx = x;
            for l in list(arg(a, 0, "labels")) { let s = f().small.fit(&oui_s(l), w - 56); let cw = f().small.width(&s) + 56; if cx + cw > x + w { cx = x; y += 84; } ui.cv.hexa(cx, y, cw, 64, EDGE, GLASS); ui.cv.text(cx + 28, y + 42, &f().small, &s, PAPER); cx += cw + 16; }
            y + 100
        }
        "Buttons" => {
            let mut cx = x; let col = txt(a, 1, "direction") == "column";
            for b in list(arg(a, 0, "buttons")) { if let OVal::Call(_, ba) = b {
                let v = txt(ba, 2, "variant"); let lab = txt(ba, 0, "label"); let bw = if col { w } else { (f().bold.width(&lab) + 96).clamp(200, w) };
                if cx > x && (col || cx + bw > x + w) { cx = x; y += 132; }
                ui.button(cx, y, bw, &lab, &action(arg(ba, 1, "action")), if v == "secondary" || v == "tertiary" { SLAB } else { SIGNAL }); cx += bw + 16;
            } }
            y + 172
        }
        "Button" => node(ui, &OVal::Call("Buttons".into(), vec![OVal::Arr(vec![v.clone()])]), y),
        "ImageBlock" => {
            let (src, cap) = (txt(a, 0, "src"), txt(a, 1, "caption")); let h = picture(ui, &src, x, y, w);
            if h > 0 { ui.hit(x, y, w, h, &format!("D:magnify|{}", src)); y += h + 12; }
            if cap.is_empty() { y + 20 } else { ui.para(x, y, w, &f().small, &cap.replace(" (tap to enlarge)", ""), FOG) + 28 }
        }
        "ProgressBar" => {
            let p = num(arg(a, 0, "value")).clamp(0.0, 1.0); let l = txt(a, 1, "label"); ui.cv.text(x, y + 40, &f().body, &l, PAPER); ui.cv.text_r(x + w, y + 40, &f().bold, &format!("{}%", (p * 100.0).round() as i32), PAPER);
            ui.cv.rect(x, y + 60, w, 6, LINE); ui.cv.rect(x, y + 60, (w as f64 * p) as i32, 6, PAPER); y + 100
        }
        "BarChart" | "HorizontalBarChart" | "LineChart" | "AreaChart" => {
            let labels: Vec<String> = list(arg(a, 0, "labels")).iter().map(oui_s).collect();
            let vals: Vec<f64> = match list(arg(a, 1, "series")).first() { Some(OVal::Call(_, s)) => list(arg(s, 1, "values")).iter().map(num).collect(), Some(OVal::Arr(v)) => v.iter().map(num).collect(), Some(OVal::N(_)) => list(arg(a, 1, "series")).iter().map(num).collect(), _ => vec![] };
            if vals.is_empty() { return y; }
            let (hi, lo) = (vals.iter().cloned().fold(f64::MIN, f64::max), vals.iter().cloned().fold(0.0, f64::min)); let span = (hi - lo).max(1e-9);
            if name.contains("Bar") {
                for (i, v) in vals.iter().enumerate() {
                    ui.cv.text(x, y + 42, &f().small, &f().small.fit(labels.get(i).map(|s| s.as_str()).unwrap_or(""), 230), FOG);
                    let bw = ((v.max(0.0) / hi.max(1e-9)) * (w - 420) as f64) as i32; ui.cv.rect(x + 250, y + 16, bw.max(4), 24, STEEL); ui.cv.text(x + 270 + bw.max(4), y + 44, &f().small, &short(*v), PAPER); y += 64;
                }
                y + 24
            } else {
                let h = 300; let n = vals.len().max(2) as i32 - 1; let p = |i: usize| (x + 10 + i as i32 * (w - 20) / n, y + 50 + ((hi - vals[i]) / span * h as f64) as i32);
                ui.cv.rect(x, y + 50 + h, w, 2, LINE);
                for i in 1..vals.len() { let (a, b) = (p(i - 1), p(i)); ui.cv.line(a.0, a.1, b.0, b.1, 3.0, STEEL); }
                for i in 0..vals.len() { let q = p(i); ui.cv.disc(q.0, q.1, 5, PAPER); }
                let top = vals.iter().position(|v| *v == hi).unwrap_or(0); let q = p(top); ui.cv.text_c(q.0.clamp(x + 60, x + w - 60), q.1 - 24, &f().small, &short(hi), PAPER);
                let step = (labels.len() / 5).max(1); for (i, l) in labels.iter().enumerate().take(vals.len()).filter(|(i, _)| i % step == 0) { let l = f().small.fit(l, 180); let lw = f().small.width(&l); let lx = (p(i).0 - lw / 2).clamp(x, x + w - lw); ui.cv.text(lx, y + 96 + h, &f().small, &l, FOG); }
                y + h + 140
            }
        }
        "PhotoGrid" => { for im in list(arg(a, 0, "photos")).iter().take(6) { y = node(ui, &OVal::Call("ImageBlock".into(), vec![field(im, "src").clone(), field(im, "alt").clone()]), y); } y }
        "Tabs" => match list(arg(a, 0, "tabs")).first() { Some(OVal::Call(_, t)) => node(ui, arg(t, 1, "content"), y), _ => y },
        "Form" => { for fld in list(arg(a, 2, "fields")) { if let OVal::Call(_, c) = fld { y = ui.para(x, y, w, &f().body, &txt(c, 0, "label"), FOG) + 8; } } node(ui, arg(a, 1, "buttons"), y) }
        "MapView" => ui.row(y, "place", &txt(a, 0, "place"), "", "", ""),
        "Divider" => { let l = txt(a, 0, "label"); if l.is_empty() { ui.cv.rect(x, y + 16, w, 2, LINE); y + 44 } else { heading(ui, &sentence(&l), y) } }
        "Spinner" => { ui.anim = true; let p = (ui.t / 12 % 100) as i32; ui.cv.rect(x, y + 60, w, 6, LINE); ui.cv.rect(x + (w - 200) * p / 100, y + 60, 200, 6, SIGNAL); ui.cv.text(x, y + 40, &f().body, &txt(a, 0, "label"), FOG); y + 96 }
        _ => y,
    }
}
/// Older cards join facts with bars and dots.
fn commas(s: &str) -> String { s.split(|c| c == '|' || c == '·').map(|p| p.trim()).filter(|p| !p.is_empty()).collect::<Vec<_>>().join(", ") }
fn short(v: f64) -> String { if v.fract().abs() < 0.05 { format!("{:.0}", v) } else { format!("{:.1}", v) } }
/// Headings written in capitals read better in sentence case here.
fn sentence(s: &str) -> String { if s.chars().any(|c| c.is_lowercase()) || s.chars().count() < 5 { return s.to_string(); } let l = s.to_lowercase(); l.chars().next().map(|c| c.to_uppercase().to_string()).unwrap_or_default() + &l.chars().skip(1).collect::<String>() }
fn heading(ui: &mut Ui, s: &str, y: i32) -> i32 { if s.is_empty() { y } else { ui.cv.text(MX, y + 62, &f().h2, &f().h2.fit(&sentence(s), CW), PAPER); y + 88 } }

/// Draws a picture file and returns its height: a photo, a street map, or text art.
pub fn picture(ui: &mut Ui, path: &str, x: i32, y: i32, w: i32) -> i32 {
    if path.ends_with(".bmp") {
        let Some(im) = ui.photo(path, 600) else { return 0 }; let h = (w as usize * im.h / im.w.max(1)).min(1500) as i32; ui.cv.image(&im, x, y, w, h, false); return h;
    }
    let t = std::fs::read_to_string(path).unwrap_or_default();
    if path.contains("/maps/") { return street_map(ui, &t, x, y, w); }
    let lines: Vec<&str> = t.lines().filter(|l| !l.trim().is_empty()).collect(); let cw = f().mono.width("M"); let cols = lines.iter().map(|l| l.chars().count()).max().unwrap_or(0) as i32;
    for (i, l) in lines.iter().enumerate() { ui.cv.text(x + ((w - cols * cw) / 2).max(0), y + 28 + i as i32 * 30, &f().mono, &l.chars().take((w / cw) as usize).collect::<String>(), PAPER); }
    lines.len() as i32 * 30
}
/// The agent's map is a grid of road, water and place characters; join the road cells into lines.
fn street_map(ui: &mut Ui, t: &str, x: i32, y: i32, w: i32) -> i32 {
    let g: Vec<Vec<char>> = t.lines().filter(|l| l.chars().all(|c| " -|/\\+~.@#ocfehpg".contains(c))).map(|l| l.chars().collect()).collect();
    let cols = g.iter().map(|l| l.len()).max().unwrap_or(0).max(60) as i32; let (cw, ch) = (w / cols, w / cols * 9 / 5);
    let at = |r: i32, c: i32| -> char { if r < 0 || c < 0 { ' ' } else { g.get(r as usize).and_then(|l| l.get(c as usize)).copied().unwrap_or(' ') } };
    let road = |c: char| "-|/\\+#".contains(c);
    let mid = |r: i32, c: i32| (x + c * cw + cw / 2, y + r * ch + ch / 2);
    for r in 0..g.len() as i32 { for c in 0..cols {
        let k = at(r, c); let (px, py) = mid(r, c);
        if k == '~' { ui.cv.rect(px - cw / 2, py - 1, cw - 3, 3, 0x1D5A80); }
        if !road(k) { continue; }
        for (dr, dc) in [(0, 1), (1, 0), (1, 1), (1, -1)] { if road(at(r + dr, c + dc)) && (dr == 0 || dc == 0 || (!road(at(r, c + dc)) && !road(at(r + dr, c)))) { let q = mid(r + dr, c + dc); ui.cv.line(px, py, q.0, q.1, 4.0, 0x7C8B99); } }
    } }
    for r in 0..g.len() as i32 { for c in 0..cols { let (px, py) = mid(r, c);
        let i = match at(r, c) { 'c' => "local_cafe", 'f' => "restaurant", 'p' => "park", 'h' => "local_pharmacy", 'g' => "fitness_center", 'e' => "computer", 'o' => { ui.cv.disc(px, py, 8, FOG); continue } '@' => { ui.cv.disc(px, py, 14, PAPER); ui.cv.arc(px, py, 30, 3, 1.0, PAPER); continue } _ => continue };
        ui.cv.disc(px, py, 30, VOID); ui.cv.icon(px, py, false, i, MIST);
    } }
    g.len() as i32 * ch
}
#[test]
fn named_arguments_and_steps() {
    let c = Card::parse("root = Card([h, l])\nh = CardHeader(\"Weather\", \"Now\")\nl = ListItem(\"Tue\", \"Rain\", trailing: \"55\", action: Action([@ToAssistant(\"a;D:poweroff|\"), @Device(\"volume\",\"up\")]))").unwrap();
    assert_eq!((c.title.as_str(), c.sub.as_str()), ("Weather", "Now"));
    let OVal::Call(_, a) = &c.root else { panic!() }; let OVal::Call(_, li) = &list(&a[0])[1] else { panic!() };
    assert_eq!(txt(li, 3, "trailing"), "55"); assert_eq!(txt(li, 2, "leading"), "");
    assert_eq!(action(arg(li, 4, "action")).split(SEP).collect::<Vec<_>>(), ["T:a;D:poweroff|", "D:volume|up"]); // text cannot smuggle in a step
}
