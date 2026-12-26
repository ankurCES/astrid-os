//! Texts over the modem. It keeps what arrives; from there each text goes into the encrypted storage, and only then is the modem's copy deleted.
//! While that storage is shut, texts stay in the modem. /run/texts changes whenever there is something new to show.
use crate::{qmi::*, texts::*};
use std::{fs, thread::sleep, time::{Duration, SystemTime, UNIX_EPOCH}};
/// For every kind of text, both networks: keep it in the modem's memory and say so. As it starts, the modem hands texts to whoever listens and keeps nothing.
const ROUTES: [u8; 26] = [6, 0, 0, 0, 1, 1, 0, 1, 1, 1, 0, 2, 0, 1, 0, 3, 1, 1, 0, 4, 1, 1, 0, 5, 1, 1];
type Place = (u8, u32);
pub fn now() -> u64 { SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_secs()) }
fn vault() -> bool { fs::read_to_string("/proc/mounts").unwrap_or_default().contains(" /var/vault ") }
fn keep_it(who: &str, x: &Text) -> std::io::Result<()> { keep(DIR, who, x)?; let _ = fs::write("/run/texts", format!("{:?}", SystemTime::now())); Ok(()) }

/// All pieces the modem has, in its memory and on the SIM. None when it does not answer.
fn pieces(q: &mut Qmi) -> Option<Vec<(Place, Part)>> {
    let mut o = vec![]; for store in [1u8, 0] { let r = match q.ask(0x31, &[tlv(1, &[store]), tlv(0x11, &[1])].concat(), 5) { Ok(r) => r, Err((0xffff, _)) => return None, Err(_) => continue }; let l = r.get(&1).cloned().unwrap_or_default();
        for e in l.get(4..).unwrap_or(&[]).chunks_exact(5).filter(|e| e[4] < 2) { let at = u32le(e, 0); let Ok(m) = q.ask(0x22, &[tlv(1, &[&[store][..], &at.to_le_bytes()].concat()), tlv(0x10, &[1])].concat(), 5) else { continue }; let Some(m) = m.get(&1).filter(|m| m.get(1) == Some(&6)) else { continue }; if let Some(p) = m.get(4..4 + u16le(m, 2) as usize).and_then(read) { o.push(((store, at), p)); } } } Some(o)
}
fn gather(q: &mut Qmi) -> Option<()> {
    let v = pieces(q)?; if !vault() { return Some(()); }
    for (who, x, places) in join(&v, now()) { if let Err(e) = keep_it(&who, &x) { println!("a text could not be kept: {}", e); continue; } for (store, at) in places { if let Err(e) = q.ask(0x24, &[tlv(1, &[store]), tlv(0x10, &at.to_le_bytes()), tlv(0x12, &[1])].concat(), 5) { println!("the modem kept its copy of a text ({})", e.0); } } } Some(())
}
fn session() -> Option<()> {
    let mut q = Qmi::open(5).ok()?; let mut ear = Qmi::open(5).ok()?; // one to ask, one to listen, so that no sign is missed while asking
    q.ask(0x32, &[tlv(1, &ROUTES), tlv(0x10, &[1])].concat(), 5).ok()?; ear.ask(1, &tlv(0x10, &[1]), 5).ok()?; ear.patience(60); loop { gather(&mut q)?; ear.hear(); }
}
pub fn listen() -> ! { loop { session(); sleep(Duration::from_secs(5)); } }

/// Sends, and keeps what was sent, also when it failed. The words come from stdin, where no list of programs shows them.
pub fn send(to: &str, text: &str) -> Result<(), String> {
    let to = number(to).ok_or("That is not a phone number")?; let text = text.trim(); if text.is_empty() { return Err("There is nothing to send".into()); } let v = write(&to, text, now() as u8); if v.len() > 10 { return Err("That is too long for a text".into()); }
    let go = || -> Result<(), String> { let mut q = Qmi::open(5).map_err(|_| "The modem is not ready")?; for p in &v { let mut b = vec![6]; b.extend((p.len() as u16).to_le_bytes()); b.extend(p); q.ask(0x20, &tlv(1, &b), 60).map_err(|(e, r)| match e { 0xffff => "The network did not answer. The text may have been sent all the same".into(), 52 | 53 => "There is no mobile network right now".into(), _ => format!("The network did not take it ({}{})", e, r.get(&0x10).map_or(String::new(), |c| format!(", {}", u16le(c, 0)))) })?; } Ok(()) };
    let r = go(); let _ = keep_it(&to, &Text { t: now(), state: if r.is_ok() { 1 } else { 2 }, text: text.into() }); r
}
