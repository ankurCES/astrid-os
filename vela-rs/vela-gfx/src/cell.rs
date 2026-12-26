//! Mobile data and eSIM: the page for it. The work is done by `vela-cell`, which tells what it does in /run/cell and /run/esim.
use crate::{gfx::*, sys::*, ui::*};
use std::collections::HashMap;
#[derive(Clone, Default, PartialEq)]
pub struct Cell { pub on: bool, pub esim: bool, pub name: String, pub apn: String, pub state: String, pub why: String, pub net: String, pub dbm: i32, pub bars: u32, pub roaming: bool, pub used: bool, pub bytes: u64, pub step: String, pub end: String, pub esims: Vec<(bool, String)> }
impl Cell {
    pub fn parse(wish: &str, now: &str, esim: &str) -> Cell {
        let keys = |t: &str| -> HashMap<String, String> { t.lines().filter_map(|l| l.split_once('=')).map(|(k, v)| (k.into(), v.trim().into())).collect() }; let (mut w, mut n, mut e) = (keys(wish), keys(now), keys(esim)); let num = |n: &HashMap<String, String>, k: &str| n.get(k).and_then(|v| v.parse::<i64>().ok()).unwrap_or(0);
        let on = w.get("on").is_some_and(|v| v == "1"); let end = e.remove("done").map(|n| format!("{} is on this phone now.", n)).or(e.remove("error").map(|e| format!("{}{}", e, if e.ends_with('.') { "" } else { "." }))).unwrap_or_default();
        Cell { on, esim: w.get("sim").is_some_and(|v| v == "2"), dbm: num(&n, "dbm") as i32 / 4 * 4, bars: num(&n, "bars").clamp(0, 3) as u32, roaming: num(&n, "roaming") == 1, used: on && num(&n, "used") == 1, bytes: (num(&n, "down") + num(&n, "up")).max(0) as u64 / 100_000 * 100_000, name: w.remove("name").unwrap_or_default(), apn: w.remove("apn").unwrap_or_default(), state: if on { n.remove("state").unwrap_or_default() } else { "off".into() }, why: n.remove("why").unwrap_or_default(), net: n.remove("net").unwrap_or_default(), step: e.remove("step").unwrap_or_default(), end, esims: vec![] }
    }
    pub fn load() -> Cell { Cell { esims: esims(&read("/var/vela/esims")), ..Cell::parse(&read("/var/vela/cell"), &read("/run/cell"), &read("/run/esim")) } }
    /// The plan's name, or the network's.
    pub fn title(&self) -> &str { if self.esim && !self.name.is_empty() { &self.name } else if !self.net.is_empty() { &self.net } else { "Mobile data" } }
    pub fn line(&self) -> String {
        match self.state.as_str() {
            "off" => "Off".into(), "" | "starting" => "Waking the modem".into(), "searching" => "Looking for a network".into(), "connecting" => "Connecting".into(), "refused" => "The network does not accept this SIM. It may not be activated".into(), "nosim" => "There is no SIM card in the tray".into(), "noesim" => "There is no eSIM on this phone yet".into(), "pin" => "The SIM wants its PIN. Turn the PIN off in another phone first".into(), "puk" => "The SIM is blocked and wants its PUK".into(),
            "on" => if self.used { "In use".into() } else { "Ready. Wi-Fi is in use".into() }, _ => format!("Trying again: {}", if self.why.is_empty() { "it did not connect" } else { &self.why }) }
    }
}
/// The eSIMs on the chip, as `vela-cell` left them: in use, name.
fn esims(t: &str) -> Vec<(bool, String)> { t.lines().filter_map(|l| l.split_once(' ')).map(|(on, n)| (on == "1", n.to_string())).collect() }
/// The server that an eSIM code names, for the question before it is loaded. The code itself is never shown.
pub fn coded(t: &str) -> Option<String> { let r = t.strip_prefix("LPA:1$").or_else(|| t.strip_prefix("lpa:1$"))?; let v: Vec<&str> = r.split('$').collect(); (v.len() >= 2 && v.len() <= 5 && v[0].contains('.') && v[0].len() < 200 && v.iter().all(|p| p.chars().all(|c| c.is_ascii_alphanumeric() || c == '.' || c == '-'))).then(|| v[0].to_lowercase()) }
pub fn question(host: &str, code: &str) -> Confirm { Confirm { title: "Add this eSIM?".into(), detail: format!("It comes from {}.\n\nMost codes work only once. Stay on Wi-Fi and leave the phone on until it is done, about a minute.", host), button: "Add".into(), act: format!("esimyes:{}", code) } }
impl Ui {
    pub fn mobile(&mut self, st: &St) {
        let c = &st.cell; let mut y = self.page("Mobile data");
        if !c.step.is_empty() { self.anim = true; y = self.para(MX, y, CW, &f().body, &format!("{}. Leave the phone on.", c.step), SIGNAL) + 24; } else if !c.end.is_empty() { y = self.para(MX, y, CW, &f().body, &c.end, PAPER) + 24; }
        y = self.toggle(y, "cell_tower", "Mobile data", &c.line(), c.on, "mobile");
        if c.state == "on" { let mb = c.bytes as f32 / 1e6; self.row_info(&mut y, &c.net, &format!("{} dBm{}", c.dbm, if c.roaming { ", roaming" } else { "" }), &if mb < 1000.0 { format!("{:.1} MB used", mb) } else { format!("{:.2} GB used", mb / 1000.0) }); }
        y = self.row(y, "memory", "SIM", if c.esim { "The eSIM inside the phone" } else { "The card in the tray" }, if c.esim { if c.name.is_empty() { "eSIM" } else { &c.name } } else { "Tray" }, "toggle:mobilesim");
        if c.esim && c.esims.len() > 1 { for (i, (on, n)) in c.esims.iter().enumerate() { y = self.row(y, if *on { "check" } else { "memory" }, n, if *on { "In use" } else { "On this phone. Tap to change to it" }, "", &if *on || !c.step.is_empty() { String::new() } else { format!("esimuse:{}", i + 1) }); } }
        y = self.row(y, "center_focus_strong", "Add an eSIM", "Point the camera at the code from your provider", "", "go:scan:esim");
        y = self.row(y, "tune", "Access point (APN)", "Only if your provider names one", if c.apn.is_empty() { "Automatic" } else { &c.apn }, "apn");
        y = self.para(MX, y + 40, CW, &f().small, "Wi-Fi is used whenever it is there. Backups and map squares wait for Wi-Fi. Texts are in Messages. The phone cannot make calls, emergency calls included.", FOG); self.end(y + 30)
    }
    fn row_info(&mut self, y: &mut i32, a: &str, b: &str, c: &str) { *y = self.row(*y, "sensors", if a.is_empty() { "Network" } else { a }, b, c, ""); }
}
#[test]
fn tells_what_the_modem_said() {
    let c = Cell::parse("on=1\nsim=2\nname=Nomad\n", "state=on\nnet=T-Mobile\ndbm=-97\nbars=2\nroaming=1\nused=1\ndown=5200000\nup=130000\n", ""); assert_eq!((c.title(), c.line().as_str(), c.bars, c.dbm, c.bytes), ("Nomad", "In use", 2, -96, 5_300_000)); assert!(!Cell::parse("on=0\n", "state=on\nused=1\n", "").used);
    assert_eq!(esims("1 A plan\n0 Tello\n"), [(true, "A plan".into()), (false, "Tello".into())]); assert_eq!(Cell::parse("", "", "error=The server says no\n").end, "The server says no."); assert_eq!(coded("LPA:1$smdp.Example.com$AB-12").as_deref(), Some("smdp.example.com")); for t in ["https://a.b", "LPA:1$a.b", "LPA:1$a.b/c$x", "LPA:1$a.b$x\ny", "WIFI:S:x;;", "tel:911"] { assert_eq!(coded(t), None, "{}", t); }
}
