//! Texts on the mobile network: the pages. `vela-cell` receives and sends them. Nothing of them goes to Astrid, into Memory or into the backup.
#[path = "../../vela-cell/src/texts.rs"] pub mod texts;
use crate::{gfx::*, sys::*, ui::*}; use std::{collections::HashMap, fs}; use texts::{key, load, number, shown, who, Text, DIR};
const SEEN: &str = "/var/vault/Texts/read";
/// all: everybody and what was said, the latest first. seen: until when each was read. going: what is on its way now, to whom and what.
#[derive(Clone, Default, PartialEq, Debug)] pub struct Sms { pub all: Vec<(String, Vec<Text>)>, pub seen: HashMap<String, u64>, pub going: Vec<(String, String)> }
impl Sms {
    pub fn load() -> Sms { Sms { all: load(DIR), seen: read(SEEN).lines().filter_map(|l| l.split_once(' ')).filter_map(|(k, t)| Some((who(k)?, t.parse().ok()?))).collect(), going: vec![] } }
    pub fn fresh(&self, w: &str) -> usize { let t = self.seen.get(w).copied().unwrap_or(0); self.all.iter().find(|x| x.0 == w).map_or(0, |x| x.1.iter().filter(|m| m.state == 0 && m.t > t).count()) }
    pub fn count(&self) -> usize { self.all.iter().map(|x| self.fresh(&x.0)).sum() }
    /// Everything from this one counts as read. False when it already did.
    pub fn mark(&mut self, w: &str) -> bool { if self.fresh(w) == 0 { return false; } let t = self.all.iter().find(|x| x.0 == w).and_then(|x| x.1.last()).map_or(0, |m| m.t); self.seen.insert(w.into(), t); let _ = fs::write(SEEN, self.seen.iter().map(|(w, t)| format!("{} {}\n", key(w), t)).collect::<String>()); true }
    pub fn forget(&mut self, w: &str) { let _ = fs::remove_file(format!("{}/{}", DIR, key(w))); self.all.retain(|x| x.0 != w); }
    /// What has come since `old`, unread: who and the words.
    pub fn news(&self, old: &Sms) -> Option<(&str, &str)> { self.all.iter().filter(|x| self.fresh(&x.0) > 0).find_map(|(w, v)| { let m = v.iter().rev().find(|m| m.state == 0)?; (!old.all.iter().any(|o| o.0 == *w && o.1.contains(m))).then_some((w.as_str(), m.text.as_str())) }) }
}
/// The first web address in a text, and the name of its site. That name is what the page shows, whatever the text says.
fn link(t: &str) -> Option<(&str, &str)> { let u = t.split_whitespace().find_map(|w| w.find("https://").or(w.find("http://")).map(|i| w[i..].trim_end_matches(|c: char| ".,;:!?)>\"'".contains(c))))?; let h = u.split_once("://")?.1.split(['/', '?', '#', '\\']).next()?; let h = h.rsplit('@').next()?; (h.contains('.') && u.is_ascii()).then_some((u, h)) }
impl Ui {
    /// The texts' part of the page Messages.
    pub fn sms(&mut self, st: &St, y: i32) -> i32 {
        let s = &st.sms; let on = st.cell.on; if !on && s.all.is_empty() { return y; } let mut y = self.heading("Texts", y); y = self.row(y, "add", "New text", if on { "" } else { "Turn on mobile data first" }, "", if on { "smsnew" } else { "go:mobile" });
        for (w, v) in &s.all { let Some(m) = v.last() else { continue }; let n = s.fresh(w); if n > 0 { self.tone = SIGNAL; } let l = format!("{}{}", if m.state == 0 { "" } else { "You: " }, m.text.replace('\n', " ")); y = self.row(y, "chat_bubble_outline", &f().body.seen(&shown(w)), &f().small.fit(&f().small.seen(&l), 640), &if n > 0 { format!("{} new", n) } else { when_short(m.t) }, &format!("go:sms:{}", key(w))); } y + 20
    }
    pub fn smstalk(&mut self, st: &St, k: &str) {
        let s = &st.sms; let w = who(k).unwrap_or_default(); let mut y = self.page(&f().h1.seen(&shown(&w))); let answers = number(&w).is_some();
        if w == "911" { y = self.note(y, "warning", "Never tested here", "Use another phone in an emergency if you can.") + 10; }
        if answers { self.button(MX, y, CW, "Write a text", &format!("smswrite:{}", k), SIGNAL); y += 150; } else { y = self.para(MX, y, CW, &f().small, "This sender has no number, so you cannot answer.", FOG) + 24; }
        for (_, t) in s.going.iter().filter(|g| g.0 == w) { self.anim = true; y = self.bubble(y, true, &f().body.seen(t)) - 6; self.cv.text_r(MX + CW, y + 20, &f().small, "sending", 0x6B6B74); y += 56; }
        let v = s.all.iter().find(|x| x.0 == w).map(|x| &x.1[..]).unwrap_or(&[]);
        for m in v.iter().rev().take(100) { let when = when_short(m.t); if m.state > 0 { y = self.bubble(y, true, &f().body.seen(&m.text)) - 6; self.cv.text_r(MX + CW, y + 20, &f().small, &format!("{}, {}", if m.state == 1 { "sent" } else { "not sent" }, when), if m.state == 1 { 0x6B6B74 } else { BREACH }); y += 56; }
            else { self.cv.text(MX, y + 28, &f().small, &when, FOG); y = self.bubble(y + 38, false, &f().body.seen(&m.text)); if let Some((u, h)) = link(&m.text) { y = self.row(y - 10, "public", &format!("Open {}", h), "Only if you know who sent this", "", &format!("webopen:{}", u)) + 20; } } }
        if v.is_empty() && s.going.iter().all(|g| g.0 != w) { y = self.para(MX, y + 10, CW, &f().body, "No texts yet.", FOG) + 10; } else { y = self.row(y + 30, "delete", "Delete this conversation", "", "", &format!("smsdel:{}", k)); }
        y = self.para(MX, y + 24, CW, &f().small, "Your mobile operator can read texts. This phone keeps them encrypted, and they are never backed up. Astrid does not read them.", FOG); self.end(y + 20)
    }
}
#[test]
fn texts_are_counted_and_links_are_named() {
    let m = |t, state, s: &str| Text { t, state, text: s.into() }; let mut s = Sms { all: vec![("800".into(), vec![m(5, 0, "a"), m(6, 1, "b"), m(9, 0, "c")])], ..Sms::default() }; assert_eq!((s.count(), s.news(&Sms::default())), (2, Some(("800", "c")))); assert_eq!(s.news(&s.clone()), None); s.seen.insert("800".into(), 9); assert_eq!((s.count(), s.news(&Sms::default())), (0, None));
    assert_eq!(link("Go to https://a.example.com/x?y=1. Now"), Some(("https://a.example.com/x?y=1", "a.example.com"))); assert_eq!(link("(http://bank.com@evil.example/login)").map(|l| l.1), Some("evil.example")); assert_eq!(link("https://good.com\\@evil.example").map(|l| l.1), Some("good.com")); for t in ["no link", "https://", "tello.com/account", "https://xn\u{e4}.com/"] { assert_eq!(link(t), None, "{}", t); }
}
