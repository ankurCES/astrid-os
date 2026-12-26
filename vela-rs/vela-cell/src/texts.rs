//! Text messages: the network's own way of writing them (3GPP 23.040), and how they are kept: one file for each number in /var/vault/Texts,
//! one line for each text. `vela-cell` receives and sends, `vela-gfx` shows; both use this file.
#![allow(dead_code)]
use std::{collections::BTreeMap, fs, io::{self, Write}, os::unix::fs::{DirBuilderExt, OpenOptionsExt}};
pub const DIR: &str = "/var/vault/Texts";
pub const PICTURE: &str = "A picture or a group message. Astrid cannot open these yet."; const WORDLESS: &str = "A message without words. Astrid cannot show it.";
/// state: 0 theirs, 1 sent, 2 not sent
#[derive(Clone, PartialEq, Debug, Default)] pub struct Text { pub t: u64, pub state: u8, pub text: String }
/// A piece of a text as it came. set: which text it belongs to, how many pieces that has, which one this is. port: 0 for words.
#[derive(Clone, PartialEq, Debug)] pub struct Part { pub who: String, pub t: u64, pub text: String, pub set: (u16, u8, u8), pub port: Option<u16> }

/// A number as it is kept, so that what is typed and what the network says are the same. None for what is no number.
/// ponytail: ten digits are taken for a North American number. Take the country from the SIM when that is wrong somewhere.
pub fn number(s: &str) -> Option<String> {
    let s: String = s.chars().filter(|c| !" -().\u{a0}".contains(*c)).collect(); let (plus, d) = s.strip_prefix('+').map_or((false, s.as_str()), |d| (true, d)); if !(3..=15).contains(&d.len()) || !d.bytes().all(|c| c.is_ascii_digit()) { return None; }
    Some(if plus { s } else if d.len() == 10 && d.as_bytes()[0] > b'1' { format!("+1{}", d) } else if d.len() == 11 && d.starts_with('1') { format!("+{}", d) } else { d.into() })
}
pub fn shown(who: &str) -> String { match who.strip_prefix("+1") { Some(d) if d.len() == 10 => format!("({}) {}-{}", &d[..3], &d[3..6], &d[6..]), _ => who.into() } }

// ---- the letters
const GSM: &str = "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞ\u{1b}ÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà";
const MORE: [(u8, char); 9] = [(20, '^'), (40, '{'), (41, '}'), (47, '\\'), (60, '['), (61, '~'), (62, ']'), (64, '|'), (101, '€')];
fn letters(v: &[u8]) -> String { let g: Vec<char> = GSM.chars().collect(); let mut o = String::new(); let mut i = v.iter(); while let Some(c) = i.next() { o.push(if *c == 27 { i.next().and_then(|n| MORE.iter().find(|m| m.0 == *n)).map_or(' ', |m| m.1) } else { g[*c as usize & 127] }); } o }
fn code(c: char) -> Option<Vec<u8>> { if c == '\u{1b}' { return None; } GSM.chars().position(|g| g == c).map(|i| vec![i as u8]).or_else(|| MORE.iter().find(|m| m.1 == c).map(|m| vec![27, m.0])) }
/// Letters of 7 bits, packed without gaps: those from `from` up to `n`.
fn unpack(b: &[u8], from: usize, n: usize) -> Vec<u8> { (from..n.min(b.len() * 8 / 7)).map(|i| { let (at, by) = (i * 7 / 8, i * 7 % 8); ((b[at] as u16 | (b.get(at + 1).copied().unwrap_or(0) as u16) << 8) >> by) as u8 & 127 }).collect() }
fn pack(head: &[u8], v: &[u8]) -> (u8, Vec<u8>) { let skip = (head.len() * 8).div_ceil(7); let mut o = head.to_vec(); o.resize(((skip + v.len()) * 7).div_ceil(8), 0); for (i, c) in v.iter().enumerate() { let (at, by) = ((skip + i) * 7 / 8, (skip + i) * 7 % 8); let w = (*c as u16) << by; o[at] |= w as u8; if w > 255 { o[at + 1] |= (w >> 8) as u8; } } ((skip + v.len()) as u8, o) }
fn swap(b: &[u8]) -> String { b.iter().flat_map(|x| [x & 15, x >> 4]).filter(|d| *d < 10).map(|d| (b'0' + d) as char).collect() }
/// The network's time stamp, in seconds since 1970. 0 when it is nonsense.
fn stamp(b: &[u8]) -> u64 {
    let v: Vec<i64> = b.iter().map(|x| (x & 15) as i64 * 10 + (x >> 4) as i64).collect(); if v.len() < 7 || !(1..=12).contains(&v[1]) || !(1..=31).contains(&v[2]) || v[3] > 23 || v[4] > 59 { return 0; }
    let (y, m) = (2000 + v[0] - (v[1] <= 2) as i64, (v[1] + 9) % 12); let days = y * 365 + y / 4 - y / 100 + y / 400 + (153 * m + 2) / 5 + v[2] - 1 - 719468; let zone = ((b[6] & 7) as i64 * 10 + (b[6] >> 4) as i64) * 900 * if b[6] & 8 > 0 { -1 } else { 1 }; (days * 86400 + v[3] * 3600 + v[4] * 60 + v[5] - zone).max(0) as u64
}

// ---- in and out
/// One piece as the modem hands it over. Every length in it was written by a stranger.
pub fn read(p: &[u8]) -> Option<Part> {
    let mut i = 1 + *p.first()? as usize; let first = *p.get(i)?; if first & 3 != 0 { return None; } let n = *p.get(i + 1)? as usize; let kind = *p.get(i + 2)?; i += 3; let a = p.get(i..i + n.div_ceil(2))?; i += a.len();
    let who = if kind & 0x70 == 0x50 { letters(&unpack(a, 0, n * 4 / 7)).trim().to_string() } else { let mut d = swap(a); d.truncate(n); if kind & 0x70 == 0x10 { d.insert(0, '+'); } number(&d).unwrap_or(d) }; if who.is_empty() { return None; }
    let dcs = *p.get(i + 1)?; let t = stamp(p.get(i + 2..i + 9)?); let len = *p.get(i + 9)? as usize; let b = p.get(i + 10..)?; let (mut set, mut port, mut h) = ((0, 1, 1), None, 0);
    if first & 0x40 != 0 { h = 1 + *b.first()? as usize; let mut q = 1; while q + 2 <= h { let l = *b.get(q + 1)? as usize; let v = b.get(q + 2..q + 2 + l)?; match (b[q], l) { (0, 3) => set = (v[0] as u16, v[1], v[2]), (8, 4) => set = ((v[0] as u16) << 8 | v[1] as u16, v[2], v[3]), (5, 4) => port = Some((v[0] as u16) << 8 | v[1] as u16), (4, 2) => port = Some(v[0] as u16), _ => {} } q += 2 + l; } }
    if set.1 == 0 || set.2 == 0 || set.2 > set.1 { set = (0, 1, 1); }
    let text = match match dcs >> 4 { 0..=7 => dcs >> 2 & 3, 14 => 2, 15 => dcs >> 2 & 1, _ => 0 } { 2 => String::from_utf16_lossy(&b.get(h..len.min(b.len()))?.chunks_exact(2).map(|c| (c[0] as u16) << 8 | c[1] as u16).collect::<Vec<_>>()), 1 => { port = port.or(Some(0)); b.get(h..len.min(b.len()))?.iter().map(|c| *c as char).collect() } _ => letters(&unpack(b, (h * 8).div_ceil(7), len)) }; Some(Part { who, t, text, set, port })
}
/// Pieces become texts. Each comes with the places of its pieces, so that they can be deleted. One that still lacks a piece after an hour is given as it is.
pub fn join<K: Clone>(parts: &[(K, Part)], now: u64) -> Vec<(String, Text, Vec<K>)> {
    let mut sets: BTreeMap<(String, u16, u8, u64), Vec<&(K, Part)>> = BTreeMap::new(); for x in parts { let (id, all, _) = x.1.set; sets.entry((x.1.who.clone(), id, all, if all == 1 { x.1.t << 20 | sets.len() as u64 } else { 0 })).or_default().push(x); } let mut o = vec![];
    for ((who, _, all, _), v) in sets { let mut have: BTreeMap<u8, &Part> = BTreeMap::new(); for (_, p) in &v { have.entry(p.set.2).or_insert(p); } let t = have.values().map(|p| p.t).min().unwrap_or(0); if have.len() < all as usize && now < t + 3600 { continue; }
        let words: String = (1..=all).map(|i| have.get(&i).map_or(" … ", |p| &p.text)).collect(); let (who, text) = match v[0].1.port { Some(2948) => (sender(&words).unwrap_or(who), PICTURE.into()), Some(_) => (who, WORDLESS.into()), None => (who, words) }; o.push((who, Text { t: if t == 0 { now } else { t }, state: 0, text }, v.iter().map(|x| x.0.clone()).collect())); }
    o.sort_by_key(|x| x.1.t); o
}
/// Who sent a picture: the note about it comes from the network, and names them inside.
fn sender(raw: &str) -> Option<String> { let i = raw.find("/TYPE=PLMN")?; let mut d: String = raw[..i].chars().rev().take_while(|c| c.is_ascii_digit() || *c == '+').collect::<Vec<_>>().into_iter().rev().collect(); if let Some(p) = d.rfind('+') { d = d[p..].into(); } number(&d) }
/// A text as the modem wants it: one piece, or several of 153 letters (67 when it has letters the network's own alphabet lacks).
pub fn write(to: &str, text: &str, id: u8) -> Vec<Vec<u8>> {
    let plain: Option<Vec<Vec<u8>>> = text.chars().map(code).collect(); let wide = plain.is_none(); let units = plain.unwrap_or_else(|| text.chars().map(|c| c.encode_utf16(&mut [0; 2]).iter().flat_map(|u| u.to_be_bytes()).collect()).collect()); let (one, many) = if wide { (140, 134) } else { (160, 153) };
    let mut cut: Vec<Vec<u8>> = vec![vec![]]; let most = if units.iter().map(|u| u.len()).sum::<usize>() <= one { one } else { many }; for u in units { if cut.last().unwrap().len() + u.len() > most { cut.push(vec![]); } cut.last_mut().unwrap().extend(u); }
    let (sign, d) = to.strip_prefix('+').map_or((0x81, to), |d| (0x91, d)); let n = cut.len() as u8; let d: Vec<u8> = d.bytes().map(|c| c - b'0').collect(); let addr: Vec<u8> = d.chunks(2).map(|c| c[0] | c.get(1).unwrap_or(&15) << 4).collect();
    cut.iter().enumerate().map(|(i, v)| { let head = if n > 1 { vec![5, 0, 3, id, n, i as u8 + 1] } else { vec![] }; let (len, body) = if wide { ((head.len() + v.len()) as u8, [head.clone(), v.clone()].concat()) } else { pack(&head, v) }; let mut o = vec![0, if n > 1 { 0x51 } else { 0x11 }, 0, d.len() as u8, sign]; o.extend(&addr); o.extend([0, if wide { 8 } else { 0 }, 0xa7, len]); o.extend(body); o }).collect()
}

// ---- where they are kept
/// A number or a name as a file's name, and back.
pub fn key(who: &str) -> String { who.bytes().map(|b| format!("{:02x}", b)).collect() }
pub fn who(key: &str) -> Option<String> { if key.is_empty() || key.len() % 2 > 0 || !key.is_ascii() { return None; } String::from_utf8((0..key.len() / 2).map(|i| u8::from_str_radix(&key[i * 2..i * 2 + 2], 16).ok()).collect::<Option<_>>()?).ok() }
fn line(x: &Text) -> String { let s: String = x.text.chars().map(|c| if c != '\n' && c.is_control() { ' ' } else { c }).collect(); format!("{}\t{}\t{}\n", x.t, x.state, s.trim_end().replace('\\', "\\\\").replace('\n', "\\n")) }
fn parse(l: &str) -> Option<Text> { let mut v = l.splitn(3, '\t'); let (t, state) = (v.next()?.parse().ok()?, v.next()?.parse().ok()?); let mut text = String::new(); let mut c = v.next()?.chars(); while let Some(x) = c.next() { text.push(if x == '\\' { if c.next() == Some('n') { '\n' } else { '\\' } } else { x }); } Some(Text { t, state, text }) }
/// Written through to the storage before this returns, because the modem's own copy is deleted then. One that is there already is not written twice.
pub fn keep(dir: &str, who: &str, x: &Text) -> io::Result<()> {
    let p = format!("{}/{}", dir, key(who)); fs::DirBuilder::new().recursive(true).mode(0o700).create(dir)?; let old = fs::read_to_string(&p).unwrap_or_default(); let l = line(x); if old.lines().any(|o| o == l.trim_end_matches('\n')) || x.text == PICTURE && old.lines().last().and_then(parse).is_some_and(|o| o.text == PICTURE) { return Ok(()); } // the note about a picture is sent again and again
    let mut f = fs::OpenOptions::new().append(true).create(true).mode(0o600).open(&p)?; if !old.is_empty() && !old.ends_with('\n') { f.write_all(b"\n")?; } f.write_all(l.as_bytes())?; f.sync_all()?; fs::File::open(dir)?.sync_all()
}
/// Everybody and what was said, the latest first.
pub fn load(dir: &str) -> Vec<(String, Vec<Text>)> { let mut o: Vec<(String, Vec<Text>)> = fs::read_dir(dir).into_iter().flatten().flatten().filter_map(|e| Some((who(e.file_name().to_str()?)?, fs::read(e.path()).ok()?))).map(|(w, t)| { let mut v: Vec<Text> = String::from_utf8_lossy(&t).lines().filter_map(parse).collect(); v.sort_by_key(|x| x.t); (w, v) }).filter(|x| !x.1.is_empty()).collect(); o.sort_by_key(|x| std::cmp::Reverse(x.1.last().map(|t| t.t))); o }

#[test]
fn texts_there_and_back() {
    let hex = |s: &str| (0..s.len() / 2).map(|i| u8::from_str_radix(&s[i * 2..i * 2 + 2], 16).unwrap()).collect::<Vec<u8>>();
    // a well known example: "hellohello" to a number
    assert_eq!(write("+46708251358", "hellohello", 0), [hex("0011000B916407281553F80000A70AE8329BFD4697D9EC37")]); assert_eq!(write("800", "BALANCE", 0), [hex("001100038108F00000A707C22033E81C1601")]);
    let p = read(&hex("07911326040000F0040B911346610089F60000208062917314080CC8F71D14969741F977FD07")).unwrap(); assert_eq!((p.who.as_str(), p.text.as_str(), p.t, p.port), ("+31641600986", "How are you?", 1_030_390_661, None));
    let p = read(&hex("0004038108F000006221521275502B02C834")).unwrap(); assert_eq!((p.who.as_str(), p.text.as_str()), ("800", "Hi")); assert_eq!(p.t, 1_798_264_625);
    // what is written long comes back whole, whatever the order; a missing piece is waited for, but not for ever
    let back = |to: &str, text: &str| -> Vec<((), Part)> { write(to, text, 7).iter().map(|o| { let n = 2 + (o[3] as usize).div_ceil(2); let mut d = vec![0, 4 | o[1] & 0x40]; d.extend(&o[3..3 + n]); d.extend(&o[3 + n..5 + n]); d.extend([0x62, 0x21, 0x62, 0x21, 0, 0, 0]); d.extend(&o[6 + n..]); ((), read(&d).unwrap()) }).collect() };
    for (text, n) in [("a".repeat(160), 1), ("a".repeat(161), 2), ("{[€]}\\ ~^|\n@£".repeat(12), 2), ("€".repeat(77), 1), ("€".repeat(81), 2), ("Привет 👋 ".repeat(8), 2), ("ü`".repeat(35), 1), ("👋".repeat(36), 2)] { let mut v = back("+15551234567", &text); assert_eq!(v.len(), n, "{}", text); v.reverse(); let j = join(&v, 0); assert_eq!((j.len(), j[0].0.as_str(), &j[0].1.text), (1, "+15551234567", &text)); }
    let mut v = back("800", &"b".repeat(400)); v.remove(1); let t = v[0].1.t; assert!(join(&v, t + 60).is_empty()); assert_eq!(join(&v, t + 3600)[0].1.text, format!("{} … {}", "b".repeat(153), "b".repeat(94)));
    // two short ones of the same second stay two; a picture's note names its sender; nonsense is not read, and does not end the program
    let v = [back("800", "one"), back("800", "two")].concat(); assert_eq!(join(&v, 0).len(), 2); let v = [((), Part { who: "3".into(), t: 9, text: "\u{8c}\u{89}\u{18}\u{80}+15557654321/TYPE=PLMN\0".into(), set: (0, 1, 1), port: Some(2948) })]; assert_eq!(join(&v, 9)[0].0, "+15557654321");
    let whole = hex("07911326040000F0440B911346610089F60000208062917314080C050003010201F977FD07"); for i in 0..whole.len() { let _ = read(&whole[..i]); for b in [0, 7, 0x7f, 0xff] { let mut w = whole.clone(); w[i] = b; let _ = read(&w); } }
    for (a, b) in [("(555) 123-4567", Some("+15551234567")), ("1 555 123 4567", Some("+15551234567")), ("+44 20 7946 0000", Some("+442079460000")), ("800", Some("800")), ("12", None), ("call me", None), ("", None), ("+", None)] { assert_eq!(number(a).as_deref(), b, "{}", a); } assert_eq!(shown("+15551234567"), "(555) 123-4567");
    // kept, once each, and read again
    let d = std::env::temp_dir().join(format!("astrid-texts-{}", std::process::id())); let d = d.to_str().unwrap(); let x = |t, state, s: &str| Text { t, state, text: s.into() }; for (w, m) in [("800", x(5, 0, "Hi\nC:\\new\\n")), ("800", x(5, 0, "Hi\nC:\\new\\n")), ("A/b: c", x(9, 0, "name")), ("800", x(7, 1, "BALANCE")), ("800", x(8, 0, PICTURE)), ("800", x(9, 0, PICTURE))] { keep(d, w, &m).unwrap(); } fs::write(format!("{}/read", d), "x").unwrap();
    let l = load(d); assert_eq!(l.iter().map(|x| (x.0.as_str(), x.1.len())).collect::<Vec<_>>(), [("A/b: c", 1), ("800", 3)]); assert_eq!(l[1].1[0], x(5, 0, "Hi\nC:\\new\\n")); fs::remove_dir_all(d).unwrap();
}
