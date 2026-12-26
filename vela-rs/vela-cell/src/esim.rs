//! The eSIM chip. `lpac` (AGPL, a program of its own) knows the eSIM protocol and asks for two things over its input and output: commands to the
//! chip, which go through the modem here, and web requests, which busybox makes with the server's certificate checked.
use crate::qmi::*;
use std::{fs, io::{BufRead, BufReader, Write}, process::{Command, Stdio}, time::Duration};
const LPAC: &str = "/usr/bin/lpac";
fn hex(b: &[u8]) -> String { b.iter().map(|x| format!("{:02X}", x)).collect() }
fn unhex(s: &str) -> Vec<u8> { (0..s.len() / 2).filter_map(|i| u8::from_str_radix(s.get(i * 2..i * 2 + 2)?, 16).ok()).collect() }
/// The text behind a name in a line of JSON. Good for what lpac writes and nothing else: names once, no nesting that matters.
pub fn text(j: &str, name: &str) -> Option<String> { let i = j.find(&format!("\"{}\":\"", name))? + name.len() + 4; let mut o = String::new(); let mut c = j[i..].chars(); loop { match c.next()? { '"' => return Some(o), '\\' => match c.next()? { 'n' => o.push(' '), 'u' => { let v: String = c.by_ref().take(4).collect(); o.push(char::from_u32(u32::from_str_radix(&v, 16).ok()?).unwrap_or('?')); } x => o.push(x) }, x => o.push(x) } } }

/// The slots: (a card is there, in use, it is an eSIM chip).
pub fn slots(u: &mut Qmi) -> Vec<(bool, bool, bool)> {
    let Ok(r) = u.ask(0x47, &[], 5) else { return vec![] }; let mut v = vec![]; let (Some(a), b) = (r.get(&0x10), r.get(&0x11)) else { return v }; let (mut i, mut k) = (1, 1);
    for _ in 0..a.first().copied().unwrap_or(0) { let there = u32le(a, i) == 2; let used = u32le(a, i + 4) == 1; i += 10 + a.get(i + 9).copied().unwrap_or(0) as usize;
        let e = b.map_or(false, |b| { let n = b.get(k + 5).copied().unwrap_or(0) as usize; let e = b.get(k + 6 + n) == Some(&1); k += 7 + n; e }); v.push((there, used, e)); } v
}
/// Puts the tray (1) or the eSIM chip (2) into use. Only one can be; the modem goes back to the tray with every start.
pub fn slot(want: u32) -> Result<(), String> {
    let mut u = Qmi::open(11).map_err(|e| e.to_string())?; let s = slots(&mut u); let Some(x) = s.get(want as usize - 1) else { return Err("there is no such slot".into()) }; if x.1 { return Ok(()); } if !x.0 { return Err("there is no card in it".into()); }
    let mut b = tlv(1, &[1]); b.extend(tlv(2, &want.to_le_bytes())); if let Err(e) = u.ask(0x46, &b, 10) { return Err(format!("the modem refused to change slots ({})", e.0)); }
    for _ in 0..20 { std::thread::sleep(Duration::from_millis(500)); if slots(&mut u).get(want as usize - 1).is_some_and(|x| x.1) { std::thread::sleep(Duration::from_secs(2)); return Ok(()); } } Err("the slot did not come up".into())
}
/// The first 8 digits of the IMEI: which model this phone is. eSIM servers choose by it. The rest, which phone it is, stays here.
fn model() -> Option<String> { let r = Qmi::open(2).ok()?.ask(0x25, &[], 5).ok()?; let t = String::from_utf8(r.get(&0x11)?.get(..8)?.to_vec()).ok()?; t.bytes().all(|b| b.is_ascii_digit()).then_some(t) }
/// The numbers of the messages the chip keeps for eSIM servers.
fn news() -> Vec<String> { lpac(&["notification", "list"], |_| {}).unwrap_or_default().split("\"seqNumber\":").skip(1).map(|s| s.chars().take_while(|c| c.is_ascii_digit()).collect()).collect() }
/// Runs lpac and hands on what it asks for. `told` gets every line that is news. The answer is the last one: Ok(its line) or Err(what went wrong).
pub fn lpac(args: &[&str], mut told: impl FnMut(&str)) -> Result<String, String> {
    let mut u = Qmi::open(11).map_err(|e| e.to_string())?; let mut open: Vec<u8> = vec![]; let mut net = String::new();
    let mut c = Command::new(std::env::var("LPAC").unwrap_or(LPAC.into())).args(args).env("LPAC_APDU", "stdio").env("LPAC_HTTP", "stdio").env("TAC", model().unwrap_or_default()).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null()).spawn().map_err(|e| format!("lpac: {}", e))?;
    let mut to = c.stdin.take().unwrap(); let mut last = Err("lpac said nothing".to_string());
    for l in BufReader::new(c.stdout.take().unwrap()).lines() { let Ok(l) = l else { break };
        let ans = if l.starts_with("{\"type\":\"apdu\"") {
            let p = unhex(&text(&l, "param").unwrap_or_default()); let done = |ecode: i32, d: &[u8]| Some(format!("{{\"type\":\"apdu\",\"payload\":{{\"ecode\":{},\"data\":\"{}\"}}}}", ecode, hex(d)));
            match text(&l, "func").as_deref() {
                Some("logic_channel_open") => { let mut b = tlv(1, &[1]); let mut a = vec![p.len() as u8]; a.extend(&p); b.extend(tlv(0x10, &a)); match u.ask(0x42, &b, 10) { Ok(r) => { let ch = r.get(&0x10).and_then(|v| v.first().copied()).unwrap_or(0); open.push(ch); done(ch as i32, &[]) } Err(e) => { told(&format!("the chip opened no channel: {} {:?}", e.0, e.1)); done(-1, &[]) } } }
                Some("logic_channel_close") => { close(&mut u, p.first().copied().unwrap_or(0)); open.retain(|c| Some(c) != p.first()); done(0, &[]) }
                Some("transmit") => { let mut b = tlv(1, &[1]); let mut a = (p.len() as u16).to_le_bytes().to_vec(); a.extend(&p); b.extend(tlv(2, &a)); b.extend(tlv(0x10, &[open.last().copied().unwrap_or(0)])); match apdu(&mut u, &b) { Some(d) => done(0, &d), None => done(-1, &[]) } }
                _ => done(0, &[]) }
        } else if l.starts_with("{\"type\":\"http\"") { let (code, body) = fetch(&l, &mut net); Some(format!("{{\"type\":\"http\",\"payload\":{{\"rcode\":{},\"rx\":\"{}\"}}}}", code, hex(&body))) } else { None };
        match ans { Some(a) => if writeln!(to, "{}", a).and_then(|_| to.flush()).is_err() { break; }, None => { told(&l); if l.starts_with("{\"type\":\"lpa\"") { last = if l.contains("\"code\":0") { Ok(l) } else { let what = text(&l, "message").unwrap_or_default(); let more = text(&l, "data").unwrap_or_default(); Err(if net.is_empty() { format!("{} {}", what, more).trim().to_string() } else { net.clone() }) }; } } } }
    for ch in open { close(&mut u, ch); } let _ = c.wait(); last
}
/// The eSIMs on the chip: (number, name, in use). The factory's own test profile is not one.
/// Their names are left for the screen, which must not wake the chip to show them.
pub fn profiles() -> Result<Vec<(String, String, bool)>, String> { let v = list(&lpac(&["profile", "list"], |_| {})?); let _ = fs::write("/var/vela/esims", v.iter().map(|p| format!("{} {}\n", p.2 as u8, p.1)).collect::<String>()); Ok(v) }
fn list(l: &str) -> Vec<(String, String, bool)> { l.split("{\"iccid\":").skip(1).filter_map(|p| { let p = format!("\"iccid\":{}", p); if text(&p, "profileClass").as_deref() == Some("test") { return None; } let n = ["profileNickname", "serviceProviderName", "profileName"].iter().filter_map(|k| text(&p, k)).find(|n| !n.trim().is_empty()).unwrap_or("eSIM".into()); Some((text(&p, "iccid")?, n.replace(['\n', '='], " "), text(&p, "profileState").as_deref() == Some("enabled"))) }).collect() }
/// Loads the eSIM whose code the screen left in /run/esim-code (second line: the confirmation code, if the provider gave one), and puts it into use.
/// What is going on is in /run/esim. The code works once, so everything that can fail is tried before it is shown to the server.
pub fn add() -> Result<String, String> {
    let step = |t: &str| { let _ = fs::write("/run/esim", format!("step={}\n", t)); }; let c = fs::read_to_string("/run/esim-code").unwrap_or_default(); let _ = fs::remove_file("/run/esim-code"); let (code, more) = c.split_once('\n').unwrap_or((&c, "")); let (code, more) = (code.trim(), more.trim());
    let Some(server) = server(code) else { return Err("That is not an eSIM code".into()) }; step("Waking the eSIM chip"); slot(2)?; let had = profiles().map_err(|_| "The eSIM chip does not answer")?; let old = news(); let _ = fs::remove_file("/run/esim.log");
    step("Checking the eSIM server"); std::env::set_var("REHEARSE", "1"); let r = lpac(&["profile", "download", "-s", server, "-m", "X"], |_| {}); std::env::remove_var("REHEARSE"); match r { Err(e) if e.starts_with("rehearsal over") => {} Err(e) => return Err(format!("{}. Your code was not used.", first_up(&e))), Ok(_) => {} }
    let mut a = vec!["profile", "download", "-a", code]; if !more.is_empty() { a.extend(["-c", more]); }
    lpac(&a, |l| { if let Ok(mut f) = fs::OpenOptions::new().create(true).append(true).open("/run/esim.log") { let _ = writeln!(f, "{} {}", text(l, "message").unwrap_or_default(), if l.contains("\"data\":{") { String::new() } else { text(l, "data").unwrap_or_default() }); } match text(l, "message").as_deref() { Some("es10b_authenticate_server") => step("Showing your code"), Some("es10b_prepare_download") => step("Downloading"), Some("es10b_load_bound_profile_package") => step("Writing it into the chip"), _ => {} } }).map_err(|e| if e.contains("install_failed_due_to_pe") { "This phone's eSIM chip cannot install this eSIM: it uses something the chip does not know. Ask the provider for one that suits older phones".into() } else if e.contains("already_exists") { "This eSIM is on the phone already. Choose it below".into() } else { first_up(e.trim_start_matches("es9p_authenticate_client ").trim_start_matches("es9p_get_bound_profile_package ")) })?;
    step("Switching it on"); let now = profiles()?; let new = now.iter().find(|p| !had.iter().any(|h| h.0 == p.0)).ok_or("The chip does not list the new eSIM")?.clone(); switch(&new.0, &new.1)?; let _ = profiles();
    // tells the server that it arrived. The report of an earlier failure is not sent: it would end an order that has just worked.
    let fresh = news(); let mut a = vec!["notification", "process", "-r"]; a.extend(fresh.iter().filter(|n| !old.contains(n)).map(|n| n.as_str())); let _ = lpac(&a, |_| {}); let _ = fs::write("/run/esim", format!("done={}\n", new.1)); Ok(new.1)
}
/// Changes to the eSIM with this number in the list, counted from 1.
pub fn take(n: usize) -> Result<String, String> {
    let _ = fs::write("/run/esim", "step=Waking the eSIM chip\n"); slot(2)?; let v = profiles().map_err(|_| "The eSIM chip does not answer")?; let p = v.get(n.wrapping_sub(1)).ok_or("That eSIM is not on this phone")?;
    let _ = fs::write("/run/esim", format!("step=Changing to {}\n", p.1)); switch(&p.0, &p.1)?; let _ = profiles(); let _ = fs::remove_file("/run/esim"); Ok(p.1.clone())
}
/// Puts one of the eSIMs into use, and mobile data on.
pub fn switch(id: &str, name: &str) -> Result<(), String> {
    slot(2)?; if !profiles()?.iter().any(|p| p.0 == id && p.2) { lpac(&["profile", "enable", id, "1"], |_| {})?; }
    if let Ok(mut u) = Qmi::open(11) { let _ = u.ask(0x30, &tlv(1, &[1]), 10); std::thread::sleep(Duration::from_secs(1)); let _ = u.ask(0x31, &tlv(1, &[1]), 10); } std::thread::sleep(Duration::from_secs(3)); // off and on again: the modem reads the new card
    crate::data::choose(&[("on", "1"), ("sim", "2"), ("name", name)]); Ok(())
}
fn first_up(s: &str) -> String { let mut c = s.chars(); c.next().map_or(String::new(), |f| f.to_uppercase().collect::<String>() + c.as_str()) }
/// The server's address out of an activation code: LPA:1$server$code. None for anything else.
pub fn server(t: &str) -> Option<&str> { let mut p = t.strip_prefix("LPA:1$").or_else(|| t.strip_prefix("lpa:1$"))?.split('$'); let (h, m) = (p.next()?, p.next()?); let ok = |s: &str, more: &str| s.chars().all(|c| c.is_ascii_alphanumeric() || more.contains(c)); (h.contains('.') && h.len() < 200 && !h.starts_with(['-', '.']) && ok(h, "-.") && ok(m, "-") && p.all(|x| ok(x, "."))).then_some(h) }
fn close(u: &mut Qmi, ch: u8) { let mut b = tlv(1, &[1]); b.extend(tlv(0x11, &[ch])); let _ = u.ask(0x3f, &b, 5); }
/// One command to the chip. Long answers come in pieces, as signs of their own (0x33): token, whole length, place, piece.
fn apdu(u: &mut Qmi, b: &[u8]) -> Option<Vec<u8>> {
    let r = u.ask(0x3b, b, 60).ok()?; if let Some(v) = r.get(&0x10) { let n = u16le(v, 0) as usize; return v.get(2..2 + n).map(|v| v.to_vec()); }
    let v = r.get(&0x11)?; let (all, token) = (u16le(v, 0) as usize, u32le(v, 2)); let mut o = vec![0; all]; let mut got = 0;
    for _ in 0..200 { if got >= all { return Some(o); } if let Some((4, _, 0x33, s)) = u.hear() { let Some(p) = s.get(&1) else { continue }; if u32le(p, 0) != token { continue; } let (at, n) = (u16le(p, 6) as usize, u16le(p, 8) as usize); if let (Some(to), Some(from)) = (o.get_mut(at..at + n), p.get(10..10 + n)) { to.copy_from_slice(from); got += n; } } } None
}
/// The eSIM world has a root certificate of its own; some servers use the web's.
fn fetch(l: &str, net: &mut String) -> (u16, Vec<u8>) {
    let (url, body) = (text(l, "url").unwrap_or_default(), unhex(&text(l, "tx").unwrap_or_default())); if !net.is_empty() { return (500, vec![]); } if !url.starts_with("https://") { *net = "the eSIM server's address is not a safe one".into(); return (500, vec![]); }
    if std::env::var("REHEARSE").is_ok() && !url.ends_with("/initiateAuthentication") { *net = "rehearsal over: the server and the chip know each other".into(); return (500, vec![]); } // up to here nothing tells the server which chip this is
    let mut ca = fs::read("/etc/ssl/certs/ca-certificates.crt").unwrap_or_default(); ca.push(b'\n'); ca.extend(include_bytes!("../gsma-ci.crt")); let _ = fs::write("/run/esim-ca.pem", ca); if fs::write("/run/esim-body", &body).is_err() { return (500, vec![]); }
    let heads = l.find("\"headers\":[").map(|i| l[i + 11..].split(']').next().unwrap_or("").split("\",\"").map(|h| h.trim_matches('"').to_string()).collect::<Vec<_>>()).unwrap_or_default();
    let mut c = Command::new("/bin/busybox"); c.args(["wget", "-T", "40", "-O", "-"]).env("SSL_CERT_FILE", "/run/esim-ca.pem"); for h in heads.iter().filter(|h| !h.is_empty()) { c.args(["--header", h]); } c.args(["--post-file", "/run/esim-body", &url]);
    let o = c.output(); let _ = fs::remove_file("/run/esim-body"); let Ok(o) = o else { return (500, vec![]) }; if o.status.success() { return (if o.stdout.is_empty() { 204 } else { 200 }, o.stdout); }
    let e = String::from_utf8_lossy(&o.stderr).to_string(); *net = if e.contains("verif") || e.contains("certificate") { "the eSIM server could not prove who it is" } else if e.contains("bad address") || e.contains("onnect") || e.contains("timed out") { "the eSIM server cannot be reached" } else { "the eSIM server refused" }.into(); (500, vec![])
}
#[test]
fn reads_what_lpac_writes() {
    let l = r#"{"type":"lpa","payload":{"code":0,"message":"success","data":[{"iccid":"890","isdpAid":"a0","profileState":"disabled","profileNickname":"Anritsu","serviceProviderName":"Anritsu","profileName":"T","profileClass":"test"},{"iccid":"891","isdpAid":"a1","profileState":"enabled","profileNickname":null,"serviceProviderName":"Nomad","profileName":"N","icon":null,"profileClass":"operational"}]}}"#; assert_eq!(list(l), [("891".to_string(), "Nomad".to_string(), true)]);
    assert_eq!((server("LPA:1$smdp.example.com$AB-12"), server("LPA:1$smdp.example.com$AB-12$1.3.6$1"), server("LPA:1$a.b$x y"), server("LPA:1$a.b/c$x"), server("https://a.b"), server("LPA:1$-s.b$x")), (Some("smdp.example.com"), Some("smdp.example.com"), None, None, None, None));
    let l = r#"{"type":"http","payload":{"url":"https://a.b/c","tx":"7B7D","headers":["User-Agent: x","Content-Type: application/json"]}}"#; assert_eq!((text(l, "url").unwrap().as_str(), unhex(&text(l, "tx").unwrap()).as_slice()), ("https://a.b/c", &b"{}"[..]));
    assert_eq!(text(r#"{"a":"q\"\u00e9\\x","b":null}"#, "a").unwrap(), "q\"é\\x"); assert_eq!(text(r#"{"b":null}"#, "b"), None); assert_eq!(hex(&unhex("00ffA5")), "00FFA5");
}
