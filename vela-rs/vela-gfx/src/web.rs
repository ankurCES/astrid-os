//! The browser. A Chromium without a window does the work: vela-web starts it, shut away from the phone, and it is steered from here in
//! the DevTools language over its two lines. It sends pictures of the page and gets touches and letters back.
//! Also here: does the Wi-Fi want a sign-in page before it lets anyone out? That page opens in an engine of its own that keeps nothing.
use crate::{gfx::*, jpeg, memory::quote, sys::*, ui::*, world::J};
use std::{collections::HashMap, fs, io::{BufRead, BufReader, Read, Write}, net::{TcpStream, ToSocketAddrs}, process::{Command, Stdio}, sync::{atomic::{AtomicUsize, Ordering::SeqCst}, mpsc, Arc, Mutex}, thread, time::{Duration, Instant}};
pub const TOP_Y: i32 = TOP + 112; pub const KEYS: i32 = 1384; const K: f32 = 2.7; const RECENT: &str = "/var/vault/web-recent";
/// Goes up when there is something new to draw.
pub static NEWS: AtomicUsize = AtomicUsize::new(0);
static PIC: Mutex<(Vec<u32>, usize, usize)> = Mutex::new((vec![], 0, 0));

/// What the screen shows of the page.
#[derive(Clone, Default, PartialEq, Debug)] pub struct View { pub url: String, pub title: String, pub load: bool, pub back: bool, pub trust: bool, pub field: String, pub ask: Option<(String, String)>, pub pick: Vec<String>, pub note: String, pub err: String, pub gone: bool }
pub enum Do { Go(String), Back, Reload, Touch(&'static str, Vec<(i32, i32)>), Text(String), Key(&'static str), Blur, Tall(i32), Show(bool), Answer(bool, String), Pick(usize), Trust, Quit, Said(J), Pic(String, u64, bool), Dead }
#[derive(Default)] pub struct Web { pub to: Option<mpsc::Sender<Do>>, pub private: bool, pub view: View, pub now: Arc<Mutex<View>>, pub recent: Vec<(String, String)>, pub at: String, pub lost: String, pub left: Option<Instant>, pub shown: bool, pub done: bool }
impl Web {
    pub fn send(&self, d: Do) { if let Some(t) = &self.to { let _ = t.send(d); } }
    /// Starts the engine if it is not running. A sign-in never shares one with ordinary browsing.
    pub fn open(&mut self, private: bool) {
        self.left = None; self.done = false; if self.to.is_some() && self.private == private && !self.view.gone { return; } self.quit(); self.private = private; self.recent = recent(); let (t, r) = mpsc::channel(); self.to = Some(t.clone()); let now = self.now.clone(); thread::spawn(move || run_engine(private, t, r, now));
    }
    pub fn quit(&mut self) { self.send(Do::Quit); self.to = None; self.shown = false; self.now = Default::default(); self.view = View::default(); *PIC.lock().unwrap() = (vec![], 0, 0); }
    pub fn host(&self) -> String { host(&self.view.url) }
}
pub fn host(url: &str) -> String { url.split_once("://").map_or(url, |u| u.1).split(['/', '?', '#']).next().unwrap_or("").rsplit('@').next().unwrap_or("").trim_start_matches("www.").to_string() }
/// What was typed: an address, or else something to look for.
pub fn meant(s: &str) -> String {
    let s = s.trim(); if s.starts_with("http://") || s.starts_with("https://") { return s.into(); } let h = s.split(['/', '?', '#']).next().unwrap_or(""); let name = h.split(':').next().unwrap_or("");
    let address = !s.contains(char::is_whitespace) && name.split('.').count() > 1 && name.split('.').all(|p| !p.is_empty()) && name.chars().all(|c| c.is_alphanumeric() || "-.".contains(c)) && h.split(':').nth(1).map_or(true, |p| p.parse::<u16>().is_ok()); let number = name.split('.').count() == 4 && name.split('.').all(|p| p.parse::<u8>().is_ok());
    if number { return format!("http://{}", s); } if address && !name.rsplit('.').next().unwrap_or("").starts_with(|c: char| c.is_ascii_digit()) { return format!("https://{}", s); }
    format!("https://duckduckgo.com/?q={}", s.bytes().map(|b| if b.is_ascii_alphanumeric() { (b as char).to_string() } else { format!("%{:02X}", b) }).collect::<String>())
}
fn recent() -> Vec<(String, String)> { read(RECENT).lines().filter_map(|l| l.split_once('\t')).map(|(a, b)| (a.to_string(), b.to_string())).collect() }
/// Puts a page at the top of the list of recent ones, one per site.
/// A page without a title of its own: the engine puts the address there.
fn plain(url: &str, title: &str) -> bool { title.is_empty() || title.starts_with("http") || url.contains(title) && title.contains(['.', '/']) }
pub fn remember(v: &mut Vec<(String, String)>, url: &str, title: &str) { let h = host(url); if h.is_empty() || !url.starts_with("http") { return; } v.retain(|r| host(&r.0) != h); v.insert(0, (url.into(), title.replace(['\t', '\n'], " "))); v.truncate(12); if vault() { let _ = fs::write(RECENT, v.iter().map(|r| format!("{}\t{}\n", r.0, r.1)).collect::<String>()); } }
pub fn forget() { let _ = fs::remove_file(RECENT); let _ = fs::remove_dir_all("/var/vault/Web"); }

// ---- the engine
/// Runs inside every page, out of its sight: tells when a text field is in use, and takes over lists, whose menu a windowless engine cannot show.
const WATCH: &str = r#"(()=>{const say=o=>astrid(JSON.stringify(o)),T=/^(button|submit|reset|checkbox|radio|file|image|range|color|hidden)$/;
const ed=e=>e&&!e.readOnly&&!e.disabled&&(e.isContentEditable||e.tagName=='TEXTAREA'||e.tagName=='INPUT'&&!T.test(e.type)),of=e=>e.composedPath()[0];
const cur=()=>{let a=document.activeElement;while(a&&a.shadowRoot&&a.shadowRoot.activeElement)a=a.shadowRoot.activeElement;return a};
let last=-9e9;for(const k of['touchstart','touchend','keydown'])addEventListener(k,()=>{last=performance.now()},true);
const on=t=>{if(ed(t)&&performance.now()-last<1500)say({field:/^(tel|number)$/.test(t.type)||/^(numeric|decimal|tel)$/.test(t.inputMode)?'number':t.type=='password'?'password':'text'})};
addEventListener('focusin',e=>on(of(e)),true);addEventListener('focusout',()=>setTimeout(()=>{if(!ed(cur()))say({field:''})},90),true);
addEventListener('resize',()=>{const a=cur();if(ed(a))setTimeout(()=>a.scrollIntoView({block:'center'}),60)});
const list=e=>{const t=of(e);if(!t||t.tagName!='SELECT'||t.disabled||t.multiple)return;e.preventDefault();e.stopImmediatePropagation();if(e.type=='click'){globalThis.astridList=t;say({pick:[...t.options].slice(0,400).map(o=>o.label||o.text)})}};
for(const k of['mousedown','pointerdown','mouseup','click'])addEventListener(k,list,true);
addEventListener('click',e=>{if(ed(of(e)))on(of(e))},true)})()"#;
#[derive(Default)] struct Page { s: String, target: String, frame: String, url: String, title: String, load: bool, wait: bool, before: Option<u64>, err: String, retry: bool, trust: String }
struct Engine { line: Box<dyn Write + Send>, n: u64, agent: String, pages: Vec<Page>, want: HashMap<u64, (&'static str, String)>, late: Option<(Instant, String)>, tall: i32, show: bool, first: String, field: String, ask: Option<(String, String, String)>, pick: Option<(String, u64, Vec<String>)>, note: String, now: Arc<Mutex<View>> }
impl Engine {
    fn new(line: Box<dyn Write + Send>, now: Arc<Mutex<View>>) -> Engine { Engine { line, n: 0, agent: String::new(), pages: vec![], want: HashMap::new(), late: None, tall: NAV - TOP_Y, show: true, first: String::new(), field: String::new(), ask: None, pick: None, note: String::new(), now } }
    fn say(&mut self, s: &str, method: &str, params: &str) -> u64 { self.n += 1; let on = if s.is_empty() { String::new() } else { format!(",\"sessionId\":{}", quote(s)) }; let _ = self.line.write_all(format!("{{\"id\":{},\"method\":\"{}\",\"params\":{{{}}}{}}}\0", self.n, method, params, on).as_bytes()); self.n }
    fn ask(&mut self, what: &'static str, s: &str, method: &str, params: &str) { let n = self.say(s, method, params); self.want.insert(n, (what, s.into())); }
    fn top(&mut self, method: &str, params: &str) { if let Some(s) = self.pages.last().map(|p| p.s.clone()) { self.say(&s, method, params); } }
    fn page(&mut self, s: &str) -> Option<&mut Page> { self.pages.iter_mut().find(|p| p.s == s) }
    fn size(&mut self) { let p = format!("\"width\":400,\"height\":{},\"deviceScaleFactor\":0,\"mobile\":true", (self.tall as f32 / K) as i32); self.top("Emulation.setDeviceMetricsOverride", &p); }
    fn film(&mut self) { self.late = None; if self.show { self.top("Page.startScreencast", "\"format\":\"jpeg\",\"quality\":80,\"maxWidth\":1080,\"maxHeight\":2220"); } else { self.top("Page.stopScreencast", ""); } }
    fn go(&mut self, url: &str) { let Some(p) = self.pages.last_mut() else { self.first = url.into(); return }; p.err.clear(); p.load = true; p.wait = true; p.url = url.into(); let s = p.s.clone(); self.ask("nav", &s, "Page.navigate", &format!("\"url\":{}", quote(url))); }
    fn watch(&mut self, s: &str) { self.say(s, "Runtime.enable", ""); /* without it the line back is missing on every page after the first */ self.say(s, "Runtime.addBinding", "\"name\":\"astrid\",\"executionContextName\":\"astrid\""); self.say(s, "Page.addScriptToEvaluateOnNewDocument", &format!("\"source\":{},\"worldName\":\"astrid\",\"runImmediately\":true", quote(WATCH))); }
    /// A new page, tab or frame. Each is held still until it is set up.
    fn came(&mut self, m: &J) {
        let (s, kind) = (m.get("sessionId").text(), m.get("targetInfo").get("type").text()); let t = m.get("targetInfo").get("targetId").text();
        if kind == "page" { if let Some(p) = self.pages.last().map(|p| p.s.clone()) { self.say(&p, "Page.stopScreencast", ""); }
            self.pages.push(Page { s: s.clone(), target: t.clone(), frame: t, ..Page::default() }); self.field.clear(); self.pick = None; self.say(&s, "Page.enable", ""); let a = self.agent.clone(); self.say(&s, "Emulation.setUserAgentOverride", &a); self.size(); self.say(&s, "Emulation.setTouchEmulationEnabled", "\"enabled\":true,\"maxTouchPoints\":5"); self.say(&s, "Emulation.setEmulatedMedia", "\"features\":[{\"name\":\"prefers-color-scheme\",\"value\":\"dark\"}]");
            self.say(&s, "Security.enable", ""); self.say(&s, "Security.setOverrideCertificateErrors", "\"override\":true"); }
        if kind == "page" || kind == "iframe" { self.watch(&s); self.say(&s, "Target.setAutoAttach", "\"autoAttach\":true,\"waitForDebuggerOnStart\":true,\"flatten\":true"); }
        self.say(&s, "Runtime.runIfWaitingForDebugger", ""); if kind == "page" { self.film(); let u = std::mem::take(&mut self.first); if !u.is_empty() { self.go(&u); } }
    }
    fn said(&mut self, m: J) {
        let (p, s) = (m.get("params"), m.get("sessionId").text()); let method = m.get("method").text();
        if let Some((what, s)) = m.whole("id").and_then(|i| self.want.remove(&i)) { let r = m.get("result"); match what {
            "ver" => { let v = r.get("product").text().split_once('/').map_or(String::new(), |v| v.1.to_string()); let n = v.split('.').next().unwrap_or("").to_string(); self.agent = format!("\"userAgent\":\"Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{n}.0.0.0 Mobile Safari/537.36\",\"userAgentMetadata\":{{\"brands\":[{{\"brand\":\"Chromium\",\"version\":\"{n}\"}},{{\"brand\":\"Not_A Brand\",\"version\":\"24\"}}],\"fullVersion\":\"{v}\",\"platform\":\"Linux\",\"platformVersion\":\"\",\"architecture\":\"\",\"model\":\"\",\"mobile\":true}}"); self.say("", "Target.setAutoAttach", "\"autoAttach\":true,\"waitForDebuggerOnStart\":true,\"flatten\":true"); }
            "nav" => { let e = r.get("errorText").text(); if let Some(p) = self.page(&s) { p.retry = false; if !e.is_empty() && e != "net::ERR_ABORTED" { p.err = e; p.load = false; p.title.clear(); } } }
            "past" => if let Some(p) = self.page(&s) { let (i, l) = (r.whole("currentIndex").unwrap_or(0) as usize, r.get("entries").list()); if let Some(e) = l.get(i) { let (t, u) = (e.get("title").text(), e.get("url").text()); if p.err.is_empty() { p.title = if plain(&u, &t) { String::new() } else { t }; if !p.load { p.url = u; } } /* right after its start the engine may not tell where a page led; its history always knows */ } p.before = if p.err.contains("ERR_CERT") { Some(i) } else { i.checked_sub(1) }.and_then(|i| l.get(i)).filter(|e| e.get("url").text() != "about:blank").and_then(|e| e.whole("id")); }, _ => {} } return; }
        match method.as_str() {
            "Target.attachedToTarget" => self.came(p),
            "Target.detachedFromTarget" => { let s = p.get("sessionId").text(); let top = self.pages.last().map_or(false, |p| p.s == s); self.pages.retain(|p| p.s != s); if top { self.field.clear(); self.pick = None; self.ask = None; if self.pages.is_empty() { self.say("", "Target.createTarget", "\"url\":\"about:blank\""); } else { self.size(); self.film(); } } }
            "Page.frameNavigated" => { let f = p.get("frame"); if f.get("parentId").text().is_empty() { let bad = f.get("unreachableUrl").text(); let mut again = false; self.field.clear(); self.pick = None; if let Some(p) = self.page(&s) { p.wait = false; p.frame = f.get("id").text(); p.url = if bad.is_empty() { f.get("url").text() } else { bad.clone() }; if bad.is_empty() { p.err.clear(); p.title.clear(); if host(&p.url) != p.trust { p.trust.clear(); } } else if p.err.is_empty() && !p.retry { p.retry = true; again = true; } } if again { self.ask("nav", &s, "Page.navigate", &format!("\"url\":{}", quote(&bad))); } self.ask("past", &s, "Page.getNavigationHistory", ""); } } // a followed link does not say why it failed; asking for the page again does
            "Page.frameStartedNavigating" => { let i = p.get("frameId").text(); let new = p.get("navigationType").text() != "sameDocument"; if let Some(p) = self.page(&s) { if p.frame == i && new { p.wait = true; } } }
            "Page.navigatedWithinDocument" => { let (i, u) = (p.get("frameId").text(), p.get("url").text()); if let Some(p) = self.page(&s) { if p.frame == i { p.url = u; self.ask("past", &s, "Page.getNavigationHistory", ""); } } }
            "Page.frameStartedLoading" | "Page.frameStoppedLoading" => { let i = p.get("frameId").text(); let on = method == "Page.frameStartedLoading"; if let Some(p) = self.page(&s) { if p.frame == i { p.load = on; if !on { self.ask("past", &s, "Page.getNavigationHistory", ""); } } } }
            "Page.javascriptDialogOpening" => { let k = p.get("type").text(); if k == "beforeunload" { self.say(&s, "Page.handleJavaScriptDialog", "\"accept\":true"); } else { self.ask = Some((s, k, p.get("message").raw())); } } "Page.javascriptDialogClosed" => self.ask = None,
            "Security.certificateError" => { let (id, u) = (p.whole("eventId").unwrap_or(0), p.get("requestURL").text()); let why = p.get("errorType").text(); let ok = self.page(&s).map_or(false, |p| { let ok = !p.trust.is_empty() && p.trust == host(&u); if !ok && p.wait { p.err = format!("net::{}", why); p.url = u.clone(); p.load = false; p.title.clear(); } ok }); self.say(&s, "Security.handleCertificateError", &format!("\"eventId\":{},\"action\":\"{}\"", id, if ok { "continue" } else { "cancel" })); }
            "Runtime.bindingCalled" => { let c = p.whole("executionContextId").unwrap_or(0); let o = J::parse(&p.get("payload").raw()); let l: Vec<String> = o.get("pick").list().iter().map(|t| t.text()).collect(); if !l.is_empty() { self.pick = Some((s, c, l)); } else { self.field = o.get("field").text(); } }
            "Browser.downloadWillBegin" => self.note = "This browser does not save files yet".into(), "Inspector.targetCrashed" => if let Some(p) = self.page(&s) { p.err = "crashed".into(); p.load = false; }, _ => {}
        }
    }
    fn tell(&mut self) {
        let p = self.pages.last(); let v = View { url: p.map_or(self.first.clone(), |p| p.url.clone()).replace("about:blank", ""), title: p.map_or(String::new(), |p| p.title.clone()), load: p.map_or(true, |p| p.load), back: self.pages.len() > 1 || p.map_or(false, |p| p.before.is_some()), trust: p.map_or(false, |p| !p.trust.is_empty()), field: self.field.clone(), ask: self.ask.as_ref().map(|a| (a.1.clone(), a.2.clone())), pick: self.pick.as_ref().map_or(vec![], |p| p.2.clone()), note: self.note.clone(), err: p.map_or(String::new(), |p| p.err.clone()), gone: false };
        let mut n = self.now.lock().unwrap(); if *n != v { *n = v; NEWS.fetch_add(1, SeqCst); }
    }
    /// True until it is time to end.
    fn does(&mut self, d: Do) -> bool {
        match d {
            Do::Said(m) => self.said(m), Do::Quit | Do::Dead => return false, Do::Go(u) => self.go(&u), Do::Show(on) => { self.show = on; self.film(); } Do::Tall(h) => if h != self.tall { self.tall = h; self.size(); }
            Do::Pic(s, n, same) => { let a = format!("{}\t{}", s, n); if same { self.late = Some((Instant::now() + Duration::from_millis(200), a)); } else { self.ack(&a); } }
            Do::Back => { let Some(p) = self.pages.last_mut() else { return true }; p.err.clear(); if let Some(i) = p.before.take() { self.top("Page.navigateToHistoryEntry", &format!("\"entryId\":{}", i)); } else if self.pages.len() > 1 { let t = self.pages.last().unwrap().target.clone(); self.say("", "Target.closeTarget", &format!("\"targetId\":{}", quote(&t))); } }
            Do::Reload => { let Some(p) = self.pages.last_mut() else { return true }; if p.load { p.load = false; self.top("Page.stopLoading", ""); } else if !p.err.is_empty() { let u = p.url.clone(); self.go(&u); } else { self.top("Page.reload", ""); } }
            Do::Touch(k, v) => { if let Some((_, a)) = self.late.take() { self.ack(&a); } let v: Vec<String> = v.iter().enumerate().map(|(i, p)| format!("{{\"x\":{:.1},\"y\":{:.1},\"id\":{}}}", p.0 as f32 / K, (p.1 - TOP_Y) as f32 / K, i)).collect(); self.top("Input.dispatchTouchEvent", &format!("\"type\":\"{}\",\"touchPoints\":[{}]", k, v.join(","))); }
            Do::Text(t) => self.top("Input.insertText", &format!("\"text\":{}", quote(&t))), Do::Key(k) => { let (n, t) = if k == "Enter" { (13, ",\"text\":\"\\r\"") } else { (8, "") }; for e in ["keyDown", "keyUp"] { self.top("Input.dispatchKeyEvent", &format!("\"type\":\"{}\",\"key\":\"{}\",\"code\":\"{}\",\"windowsVirtualKeyCode\":{}{}", e, k, k, n, if e == "keyDown" { t } else { "" })); } }
            Do::Blur => { self.field.clear(); self.top("Runtime.evaluate", "\"expression\":\"(()=>{let a=document.activeElement;while(a&&a.shadowRoot&&a.shadowRoot.activeElement)a=a.shadowRoot.activeElement;a&&a.blur()})()\""); }
            Do::Answer(yes, t) => if let Some((s, _, _)) = self.ask.take() { self.say(&s, "Page.handleJavaScriptDialog", &format!("\"accept\":{},\"promptText\":{}", yes, quote(&t))); },
            Do::Pick(i) => if let Some((s, c, _)) = self.pick.take() { if i != usize::MAX { self.say(&s, "Runtime.evaluate", &format!("\"contextId\":{},\"expression\":\"(t=>{{t.selectedIndex={};for(const k of['input','change'])t.dispatchEvent(new Event(k,{{bubbles:true}}))}})(astridList)\"", c, i)); } },
            Do::Trust => { let Some(p) = self.pages.last_mut() else { return true }; p.trust = host(&p.url); let u = p.url.clone(); self.go(&u); }
        } true
    }
    fn ack(&mut self, a: &str) { if let Some((s, n)) = a.split_once('\t') { self.say(s, "Page.screencastFrameAck", &format!("\"sessionId\":{}", n)); } }
}
fn run_engine(private: bool, me: mpsc::Sender<Do>, todo: mpsc::Receiver<Do>, now: Arc<Mutex<View>>) {
    let log = fs::OpenOptions::new().create(true).append(true).open("/run/vela-gfx.log").map(Stdio::from).unwrap_or_else(|_| Stdio::null());
    let gone = |now: &Arc<Mutex<View>>| { *now.lock().unwrap() = View { gone: true, ..View::default() }; NEWS.fetch_add(1, SeqCst); }; let Ok(mut c) = Command::new("/usr/bin/vela-web").args(private.then_some("private")).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(log).spawn() else { return gone(&now) };
    let (line, out) = (c.stdin.take().unwrap(), c.stdout.take().unwrap()); { let now = now.clone(); thread::spawn(move || listen(out, me, now)); }
    let mut e = Engine::new(Box::new(line), now.clone());
    e.say("", "Browser.setDownloadBehavior", "\"behavior\":\"deny\",\"eventsEnabled\":true"); e.ask("ver", "", "Browser.getVersion", ""); let mut quit = false;
    loop {
        let wait = e.late.as_ref().map_or(Duration::from_secs(5), |l| l.0.saturating_duration_since(Instant::now())); match todo.recv_timeout(wait) { Ok(d) => { quit = matches!(d, Do::Quit); if !e.does(d) { break; } e.tell(); e.note.clear(); } Err(mpsc::RecvTimeoutError::Timeout) => {} Err(_) => { quit = true; break; } }
        if e.late.as_ref().map_or(false, |l| l.0 <= Instant::now()) { let a = e.late.take().unwrap().1; e.ack(&a); }
    }
    e.say("", "Browser.close", ""); let end = Instant::now() + Duration::from_secs(3); while Instant::now() < end && matches!(c.try_wait(), Ok(None)) { thread::sleep(Duration::from_millis(50)); } let _ = c.kill(); let _ = c.wait(); if !quit { gone(&now); }
}
/// Reads what the engine says. Pictures are by far the most of it, so they are unpacked right here.
fn listen(out: impl Read, me: mpsc::Sender<Do>, now: Arc<Mutex<View>>) {
    let mut r = BufReader::with_capacity(1 << 20, out); let (mut b, mut old, mut px) = (vec![], vec![], vec![0u32; W * H]); let mut big = vec![0u32; W * H];
    loop {
        b.clear(); if !matches!(r.read_until(0, &mut b), Ok(n) if n > 0) { let _ = me.send(Do::Dead); return; } b.pop();
        let head = &b[..b.len().min(200)]; let d = if !head.windows(20).any(|w| w == b"Page.screencastFrame") { None } else { find(&b, b"\"data\":\"").and_then(|i| Some((i + 8, i + 8 + b[i + 8..].iter().position(|c| *c == b'"')?))) };
        let Some((i, j)) = d else { if me.send(Do::Said(J::parse(&String::from_utf8_lossy(&b)))).is_err() { return; } continue };
        let same = b[i..j] == old[..]; if !same { old.clear(); old.extend_from_slice(&b[i..j]); } b.drain(i..j); let m = J::parse(&String::from_utf8_lossy(&b));
        if me.send(Do::Pic(m.get("sessionId").text(), m.get("params").whole("sessionId").unwrap_or(0), same)).is_err() { return; } if same { continue; } // confirmed first: the engine makes the next one while this one is unpacked
        let Some((mut w, mut h)) = jpeg::draw(&jpeg::unbase(&old), &mut px, W, H) else { continue }; if w < W { h = stretch(&px, w, h, &mut big); w = W; std::mem::swap(&mut px, &mut big); }
        if Arc::strong_count(&now) > 1 { let mut p = PIC.lock().unwrap(); if p.0.len() != W * H { p.0 = vec![0; W * H]; } std::mem::swap(&mut p.0, &mut px); (p.1, p.2) = (w, h); drop(p); NEWS.fetch_add(1, SeqCst); }
    }
}
/// Stretches a picture to the full width of the screen, each row and column blended from its two neighbours. Tells the new height.
fn stretch(from: &[u32], w: usize, h: usize, to: &mut [u32]) -> usize {
    let tall = (h * W / w).min(to.len() / W); let place = |i: usize, n: usize| { let p = ((i * 2 + 1) * w * 128 / W).saturating_sub(128); let a = (p >> 8).min(n - 1); (a, (a + 1).min(n - 1), (p & 255) as u32) }; let cols: Vec<_> = (0..W).map(|x| place(x, w)).collect();
    let mix = |a: u32, b: u32, k: u32| { let two = |a: u32, b: u32| ((a * (256 - k) + b * k) >> 8) & 0xFF00FF; two(a & 0xFF00FF, b & 0xFF00FF) | two(a >> 8 & 0xFF, b >> 8 & 0xFF) << 8 }; let band = tall.div_ceil(4).max(1);
    thread::scope(|t| for (n, part) in to[..tall * W].chunks_mut(band * W).enumerate() { let (cols, place, mix) = (&cols, &place, &mix); t.spawn(move || { let mut line = vec![0u32; w]; for (r, out) in part.chunks_mut(W).enumerate() { let (a, b, k) = place(n * band + r, h); let (a, b) = (&from[a * W..a * W + w], &from[b * W..b * W + w]); for ((l, a), b) in line.iter_mut().zip(a).zip(b) { *l = mix(*a, *b, k); } for (o, (a, b, k)) in out.iter_mut().zip(cols) { *o = mix(line[*a], line[*b], *k); } } }); }); tall
}
fn find(b: &[u8], what: &[u8]) -> Option<usize> { b.windows(what.len()).position(|w| w == what) }

// ---- does this network want a sign-in?
#[derive(Clone, Copy, PartialEq, Debug)] pub enum Out { Yes, SignIn, No }
/// The two pages are there for exactly this question. Whoever answers with anything else stands in between.
const ASKED: [(&str, &str, &str); 2] = [("detectportal.firefox.com", "/success.txt?ipv4", "success"), ("captive.apple.com", "/hotspot-detect.html", "Success")];
pub const DOOR: &str = "http://detectportal.firefox.com/success.txt";
fn answer(r: &str, right: &str) -> Out { let Some((head, body)) = r.split_once("\r\n\r\n") else { return Out::No }; let n: u32 = head.split(' ').nth(1).and_then(|n| n.parse().ok()).unwrap_or(0); match n { 200 if body.contains(right) && body.len() < 400 => Out::Yes, 200 | 300..=399 | 401 | 407 | 511 => Out::SignIn, _ => Out::No } }
fn fetch(host: &str, path: &str) -> Option<String> {
    let t = Duration::from_secs(5); let a = (host, 80).to_socket_addrs().ok()?.find(|a| a.is_ipv4())?; let mut s = TcpStream::connect_timeout(&a, t).ok()?; let _ = s.set_read_timeout(Some(t)); let _ = s.set_write_timeout(Some(t));
    s.write_all(format!("GET {} HTTP/1.0\r\nHost: {}\r\nUser-Agent: Mozilla/5.0\r\nConnection: close\r\n\r\n", path, host).as_bytes()).ok()?; let mut b = vec![]; let _ = s.take(20_000).read_to_end(&mut b); Some(String::from_utf8_lossy(&b).into_owned())
}
pub fn out() -> Out { let ask = |i: usize| { let (h, p, r) = ASKED[i]; fetch(h, p).map_or(Out::No, |t| answer(&t, r)) }; match ask(0) { Out::No => ask(1), a => a } }
/// The network we are on, and whether it was joined just now.
pub fn on(name: &str, fresh: bool) { let mut n = NET.lock().unwrap(); if n.0 != name || fresh { *n = (name.into(), n.1 + 1); } }
static NET: Mutex<(String, u32)> = Mutex::new((String::new(), 0));
/// Asks when a network was joined, and then only as long as it wants a sign-in, or now and then on one that did: they send you back to the door after a while.
pub fn watch(awake: &'static std::sync::atomic::AtomicBool, tell: impl Fn(String, Out) -> bool + Send + 'static) {
    thread::spawn(move || { let (mut was, mut next, mut doored, mut tries) = (0, Instant::now(), false, 0); loop { thread::sleep(Duration::from_secs(1)); let (n, k) = NET.lock().unwrap().clone(); if n.is_empty() || !awake.load(SeqCst) { continue; } if k != was { (was, doored, tries) = (k, false, 0); } else if next > Instant::now() { continue; }
        let o = out(); if NET.lock().unwrap().1 != k { continue; } tries += 1; doored |= o == Out::SignIn; next = Instant::now() + Duration::from_secs(match o { Out::SignIn => 6, Out::No if tries < 10 => 3, Out::No => 60, Out::Yes if doored => 300, Out::Yes => 86400 }); if !tell(n, o) { return; } } });
}

// ---- the screen
impl Ui {
    pub fn web_page(&mut self, st: &St) {
        let (w, v) = (&st.web, &st.web.view); if v.url.is_empty() && !w.private { return self.web_start(st); }
        self.cv.y0 = TOP; self.cv.y1 = NAV; let end = if st.kb.as_ref().map_or(false, |k| k.target == "webpage") { KEYS } else { NAV };
        if !v.err.is_empty() || v.gone { self.web_error(st); } else { let p = PIC.lock().unwrap(); if p.1 > 0 { let n = p.2.min((end - TOP_Y) as usize); let at = TOP_Y as usize * W; for r in 0..n { self.cv.buf[at + r * W..at + r * W + p.1].copy_from_slice(&p.0[r * W..r * W + p.1]); } } else { self.anim = true; self.para(MX, 900, CW, &f().body, "Opening the page", FOG); } drop(p); self.hit(0, TOP_Y, W as i32, end - TOP_Y, "webpage"); }
        self.cv.rect(0, TOP, W as i32, TOP_Y - TOP, VOID); let h = w.host(); let safe = v.url.starts_with("https://") && !v.trust && v.err.is_empty();
        if w.private { let ok = w.done; self.cv.icon(MX + 20, TOP + 56, false, if ok { "check" } else { "wifi" }, if ok { SIGNAL } else { MIST }); self.cv.text(MX + 62, TOP + 50, &f().bold, &f().bold.fit(&if ok { "You are online".to_string() } else { format!("Sign in to {}", w.at) }, 560), PAPER); self.cv.text(MX + 62, TOP + 90, &f().small, &f().small.fit(&format!("{}{}", h, if v.url.starts_with("http://") { ", not encrypted" } else { "" }), 560), FOG); }
        else { let p = self.hit(0, TOP, 700, 112, "weburl"); self.cv.icon(MX + 20, TOP + 56, false, if safe { "lock" } else { "lock_open" }, if safe { FOG } else { SIGNAL }); let t = if v.title.is_empty() { &h } else { &v.title }; self.cv.text(MX + 62, TOP + 50, &f().bold, &f().bold.fit(t, 600), if p { SIGNAL } else { PAPER }); self.cv.text(MX + 62, TOP + 90, &f().small, &f().small.fit(&if safe || !v.err.is_empty() || v.gone { h.clone() } else { format!("{}, not {}", h, if v.trust { "verified" } else { "encrypted" }) }, 600), FOG); }
        if w.private && w.done { self.button(W as i32 - MX - 250, TOP - 12, 250, "Done", "webclose", SIGNAL); } else { for (x, i, a) in [(820, if v.load { "stop" } else { "refresh" }, "webreload"), (960, "close", "webclose")] { let p = self.hit(x - 70, TOP, 140, 112, a); self.cv.icon(x, TOP + 56, false, i, if p { PAPER } else { MIST }); } }
        if v.load && v.err.is_empty() && !v.gone { self.busy_line(TOP_Y - 2); self.anim = true; } else { self.cv.rect(0, TOP_Y - 2, W as i32, 2, EDGE); } self.max_scroll = 0;
    }
    fn web_error(&mut self, st: &St) {
        let v = &st.web.view; let h = st.web.host(); let cert = v.err.contains("ERR_CERT") || v.err.contains("ERR_SSL"); self.cv.icon(MX + 28, 420, true, if cert { "gpp_maybe" } else { "cloud_off" }, STEEL);
        let (t, d) = if v.gone { ("The browser stopped", "It ended by itself. Your phone is fine; open the page again.".to_string()) } else if cert { ("This site cannot prove who it is", format!("Someone may be pretending to be {}. Do not type a password there. A router or a sign-in page may simply have no certificate.", h)) } else { match v.err.as_str() { "crashed" => ("The page stopped working", "It may have needed more memory than this phone has.".into()), e if e.contains("INTERNET_DISCONNECTED") || e.contains("ADDRESS_UNREACHABLE") => ("No connection", "The phone is not online, or this address is not allowed.".into()), e if e.contains("NAME_NOT_RESOLVED") => ("This address does not exist", format!("Nothing is registered as {}. Check the spelling.", h)), e if e.contains("TIMED_OUT") => ("No answer", format!("{} did not answer in time.", h)), e => ("The page did not open", format!("{} refused or broke the connection. ({})", h, e.trim_start_matches("net::"))) } };
        let y = self.para(MX, 500, CW, &f().h2, t, PAPER); let y = self.para(MX, y + 16, CW, &f().body, &d, FOG) + 40; self.button(MX, y, 476, "Try again", if v.gone { "webagain" } else { "webreload" }, SIGNAL); if cert { self.button(MX + 492, y, 476, "Open anyway", "webtrust", SLAB); } else if !v.gone && v.url.starts_with("https://") && ["REFUSED", "CLOSED", "RESET", "EMPTY", "TIMED_OUT"].iter().any(|e| v.err.contains(e)) { self.button(MX + 492, y, 476, "Without encryption", &format!("webopen:http://{}", &v.url[8..]), SLAB); }
    }
    fn web_start(&mut self, st: &St) {
        let mut y = self.page("Browser"); let p = self.hit(MX, y, CW, 136, "weburl"); self.cv.hexa(MX, y + 16, CW, 104, if p { PAPER } else { MIST }, GLASS); self.cv.icon(MX + 70, y + 68, false, "search", FOG); self.cv.text(MX + 116, y + 81, &f().body, "Search or type an address", FOG); y += 170;
        if !exists("/var/vela/web.sqsh") { y = self.para(MX, y, CW, &f().body, "The browser's engine is not on this phone yet. The install script puts it there.", SIGNAL) + 30; }
        if let Some(n) = Some(&st.portal).filter(|n| !n.is_empty() && !st.door().is_empty()) { y = self.row(y, "wifi", &format!("Sign in to {}", n), "This network opens the internet after its own page", "", "signin"); }
        if !st.web.recent.is_empty() { y = self.heading("Recent", y); for (u, t) in &st.web.recent { let h = host(u); y = self.row(y, "public", &if plain(u, t) { h.clone() } else { f().body.fit(t, 820) }, &h, "", &format!("webopen:{}", u)); } self.button(MX, y + 30, CW, "Delete what the browser remembers", "webforget", SLAB); y += 190; } self.end(y)
    }
    /// The entries of a list on the page.
    pub fn web_list(&mut self, st: &St) { let mut y = self.page("Choose"); for (i, o) in st.web.view.pick.iter().enumerate() { y = self.row(y, "", if o.is_empty() { "No choice" } else { o }, "", "", &format!("webpick:{}", i)); } self.end(y) }
}

#[test]
fn what_was_typed_becomes_an_address_or_a_search() {
    for (a, b) in [("example.com", "https://example.com"), ("192.168.1.1", "http://192.168.1.1"), ("192.168.1.1:8080/x", "http://192.168.1.1:8080/x"), ("http://a.b/c", "http://a.b/c"), ("weather in rome", "https://duckduckgo.com/?q=weather%20in%20rome"), ("3.14", "https://duckduckgo.com/?q=3%2E14"), ("what is example.com", "https://duckduckgo.com/?q=what%20is%20example%2Ecom"), ("hello.", "https://duckduckgo.com/?q=hello%2E"), ("a.de/ü?q=1", "https://a.de/ü?q=1")] { assert_eq!(meant(a), b, "{}", a); }
    assert_eq!((host("https://www.example.com:443/a?b"), host("https://bank.com@evil.org/"), host("about:blank")), ("example.com:443".into(), "evil.org".into(), "about:blank".into()));
    let mut v = vec![]; for i in 0..20 { remember(&mut v, &format!("https://s{}.org/x", i), "t"); } remember(&mut v, "https://s19.org/y", "new\ttitle"); assert!(plain("https://a.org/b?c", "a.org/b?c") && !plain("https://news.org/", "news")); assert_eq!((v.len(), v[0].1.as_str(), v[1].0.as_str()), (12, "new title", "https://s18.org/x"));
}
#[test]
fn a_network_that_answers_for_others_wants_a_sign_in() {
    let ok = "HTTP/1.1 200 OK\r\nA: b\r\n\r\nsuccess\n"; assert_eq!(answer(ok, "success"), Out::Yes); assert_eq!(answer("HTTP/1.1 302 Found\r\nLocation: http://10.0.0.1/login\r\n\r\n", "success"), Out::SignIn); assert_eq!(answer("HTTP/1.0 200 OK\r\n\r\n<html>Welcome to Cafe</html>", "success"), Out::SignIn);
    assert_eq!(answer("HTTP/1.1 503 Busy\r\n\r\n", "success"), Out::No); assert_eq!(answer("", "success"), Out::No); assert_eq!(answer(&format!("HTTP/1.1 200 OK\r\n\r\n{}success", "x".repeat(900)), "success"), Out::SignIn);
}
#[test]
fn the_engine_is_followed() {
    #[derive(Clone, Default)] struct Tape(Arc<Mutex<Vec<u8>>>); impl Write for Tape { fn write(&mut self, b: &[u8]) -> std::io::Result<usize> { self.0.lock().unwrap().extend(b); Ok(b.len()) } fn flush(&mut self) -> std::io::Result<()> { Ok(()) } }
    let (tape, now) = (Tape::default(), Arc::new(Mutex::new(View::default()))); let mut e = Engine::new(Box::new(tape.clone()), now.clone()); let said = || String::from_utf8(std::mem::take(&mut *tape.0.lock().unwrap())).unwrap(); let id = |s: &str, m: &str| s.split('\0').rfind(|l| l.contains(m)).and_then(|l| J::parse(l).whole("id")).unwrap();
    e.does(Do::Go("http://a.test/success.txt".into())); e.does(Do::Said(J::parse(r#"{"method":"Target.attachedToTarget","params":{"sessionId":"S","targetInfo":{"targetId":"T","type":"page"}}}"#))); let s = said(); assert!(s.contains("Page.navigate") && s.contains("startScreencast")); for l in s.split('\0').filter(|l| !l.is_empty()) { assert!(!J::parse(l).get("method").text().is_empty(), "{}", l); }
    let tell = |e: &mut Engine, m: &str| { e.does(Do::Said(J::parse(m))); e.tell(); now.lock().unwrap().clone() };
    let v = tell(&mut e, r#"{"method":"Page.frameNavigated","params":{"frame":{"id":"T","loaderId":"L","url":"http://login.cafe.test/?from=a.test","domainAndRegistry":"cafe.test","securityOriginDetails":{"isLocalhost":false},"gatedAPIFeatures":[]},"type":"Navigation"},"sessionId":"S"}"#); assert_eq!(v.url, "http://login.cafe.test/?from=a.test");
    let n = id(&said(), "getNavigationHistory"); let v = tell(&mut e, &format!(r#"{{"id":{},"result":{{"currentIndex":1,"entries":[{{"id":7,"url":"http://x.test","title":"X"}},{{"id":9,"url":"u","title":"Cafe"}}]}},"sessionId":"S"}}"#, n)); assert_eq!((v.title.as_str(), v.back), ("Cafe", true)); tell(&mut e, r#"{"method":"Page.frameStoppedLoading","params":{"frameId":"T"},"sessionId":"S"}"#); let n = id(&said(), "getNavigationHistory"); assert_eq!(tell(&mut e, &format!(r#"{{"id":{},"result":{{"currentIndex":0,"entries":[{{"id":7,"url":"http://led.here/","title":"Cafe"}}]}},"sessionId":"S"}}"#, n)).url, "http://led.here/");
    let v = tell(&mut e, r#"{"method":"Runtime.bindingCalled","params":{"name":"astrid","payload":"{\"field\":\"password\"}","executionContextId":4},"sessionId":"S"}"#); assert_eq!(v.field, "password"); let v = tell(&mut e, r#"{"method":"Runtime.bindingCalled","params":{"name":"astrid","payload":"{\"pick\":[\"One\",\"\"]}","executionContextId":4},"sessionId":"S"}"#); assert_eq!(v.pick, ["One", ""]); e.does(Do::Pick(1)); assert!(said().contains("selectedIndex=1"));
    let v = tell(&mut e, r#"{"method":"Target.attachedToTarget","params":{"sessionId":"P","targetInfo":{"targetId":"Q","type":"page"}}}"#); assert!(v.back && v.url.is_empty()); let v = tell(&mut e, r#"{"method":"Target.detachedFromTarget","params":{"sessionId":"P","targetId":"Q"}}"#); assert_eq!(v.title, "Cafe"); e.pages[0].url = "https://login.cafe.test/".into();
    said(); e.does(Do::Go("https://shop.test/".into())); let s = said(); tell(&mut e, r#"{"method":"Security.certificateError","params":{"eventId":2,"errorType":"ERR_CERT_AUTHORITY_INVALID","requestURL":"https://shop.test/"},"sessionId":"S"}"#); let v = tell(&mut e, &format!(r#"{{"id":{},"result":{{"errorText":"net::ERR_ABORTED"}},"sessionId":"S"}}"#, id(&s, "Page.navigate"))); assert!(v.err.contains("CERT")); tell(&mut e, r#"{"method":"Page.frameStoppedLoading","params":{"frameId":"T"},"sessionId":"S"}"#); let n = id(&said(), "getNavigationHistory"); assert_eq!(tell(&mut e, &format!(r#"{{"id":{},"result":{{"currentIndex":0,"entries":[{{"id":7,"url":"about:blank","title":"about:blank"}}]}},"sessionId":"S"}}"#, n)).url, "https://shop.test/"); // a page that failed keeps its own address
    e.pages[0].url = "https://login.cafe.test/".into(); e.pages[0].err.clear(); e.pages[0].wait = false; said(); tell(&mut e, r#"{"method":"Security.certificateError","params":{"eventId":3,"errorType":"x","requestURL":"https://login.cafe.test/"},"sessionId":"S"}"#); assert!(said().contains("\"cancel\"")); e.does(Do::Trust); tell(&mut e, r#"{"method":"Security.certificateError","params":{"eventId":4,"errorType":"x","requestURL":"https://login.cafe.test/"},"sessionId":"S"}"#); assert!(said().contains("\"continue\"")); e.pages[0].err.clear(); e.pages[0].wait = false; tell(&mut e, r#"{"method":"Security.certificateError","params":{"eventId":5,"errorType":"x","requestURL":"https://bank.test/"},"sessionId":"S"}"#); assert!(said().contains("\"cancel\"") && e.pages[0].err.is_empty()); /* a frame inside the page does not take the page away */ // trust is for one site, not for the network
}
#[test]
fn a_small_picture_fills_the_width() { let mut a = vec![0u32; W * 20]; for r in 0..20 { for c in 0..W / 2 { a[r * W + c] = if c < W / 4 { 0x102030 } else { 0xF0E0D0 }; } } let mut b = vec![0u32; W * 60]; assert_eq!(stretch(&a, W / 2, 20, &mut b), 40); assert!((0..40).all(|r| b[r * W] == 0x102030 && b[r * W + W - 1] == 0xF0E0D0 && b[r * W + W / 2 - 3] == 0x102030 && b[r * W + W / 2 + 3] == 0xF0E0D0)); }
