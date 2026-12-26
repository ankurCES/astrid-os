//! Mobile data. The modem and the main processor share a piece of hardware, the IPA, that moves the packets; the kernel shows it as
//! `rmnet_ipa0`, and `rmnet0` on top of it is the connection itself. Wi-Fi stays first: its route costs less, and the kernel skips it while
//! Wi-Fi is down. What the owner chose is in /var/vela/cell, what is happening in /run/cell.
use crate::{esim, qmi::*};
use std::{collections::BTreeMap, fs, net::Ipv4Addr, process::Command, thread::sleep, time::{Duration, Instant}};
const NET: &str = "/sys/class/net"; const IPA: &str = "/sys/bus/platform/devices/1e40000.ipa";
extern "C" { fn socket(d: i32, t: i32, p: i32) -> i32; fn send(fd: i32, b: *const u8, n: usize, f: i32) -> isize; fn recv(fd: i32, b: *mut u8, n: usize, f: i32) -> isize; fn close(fd: i32) -> i32; }
type Map = BTreeMap<String, String>;
fn read(p: &str) -> String { fs::read_to_string(p).unwrap_or_default().trim().to_string() }
fn there(p: &str) -> bool { fs::metadata(p).is_ok() }
pub fn keys(t: &str) -> Map { t.lines().filter_map(|l| l.split_once('=')).map(|(k, v)| (k.trim().into(), v.trim().into())).collect() }
pub fn wish() -> Map { keys(&read("/var/vela/cell")) }
/// Written beside and moved into place, so that nobody ever reads half of it.
fn put(p: &str, t: &str) { let n = format!("{}.new", p); if fs::write(&n, t).is_ok() { let _ = fs::rename(&n, p); } }
pub fn choose(change: &[(&str, &str)]) { let mut m = wish(); if change.iter().any(|(k, v)| ["sim", "name"].contains(k) && m.get(*k).is_some_and(|o| o != v)) { m.remove("apn"); } /* it belonged to the other SIM */ for (k, v) in change { m.insert(k.to_string(), v.to_string()); } put("/var/vela/cell", &m.iter().map(|(k, v)| format!("{}={}\n", k, v)).collect::<String>()); }
pub fn tell(m: &[(&str, String)]) { put("/run/cell", &m.iter().map(|(k, v)| format!("{}={}\n", k, v)).collect::<String>()); }
fn ip(a: &str) -> bool { Command::new("/bin/busybox").arg("ip").args(a.split(' ')).stderr(std::process::Stdio::null()).status().is_ok_and(|s| s.success()) }

// ---- what the `ip` on the phone cannot do, said to the kernel directly
fn attr(t: u16, v: &[u8]) -> Vec<u8> { let mut o = ((v.len() + 4) as u16).to_le_bytes().to_vec(); o.extend(t.to_le_bytes()); o.extend(v); while o.len() % 4 > 0 { o.push(0); } o }
/// The kernel's error number, 0 when it did it.
fn kernel(kind: u16, flags: u16, body: &[u8]) -> i32 {
    let fd = unsafe { socket(16, 3, 0) }; if fd < 0 { return -1; } let mut m = ((body.len() + 16) as u32).to_le_bytes().to_vec(); m.extend(kind.to_le_bytes()); m.extend((flags | 5).to_le_bytes()); m.extend([1, 0, 0, 0, 0, 0, 0, 0]); m.extend(body);
    let mut b = [0u8; 4096]; let n = unsafe { if send(fd, m.as_ptr(), m.len(), 0) < 0 { -1 } else { recv(fd, b.as_mut_ptr(), b.len(), 0) } }; unsafe { close(fd) }; if n < 20 { -1 } else { -(u32le(&b, 16) as i32) }
}
/// `rmnet0`: packets of channel 1, several in one piece and with their checksums done by the hardware (MAPv4).
pub fn link_message(under: u32) -> Vec<u8> { let flags = 1u32 | 4 | 8; let mut f = flags.to_le_bytes().to_vec(); f.extend(flags.to_le_bytes()); let data = [attr(1, &1u16.to_le_bytes()), attr(2, &f)].concat(); [vec![0; 16], attr(5, &under.to_le_bytes()), attr(3, b"rmnet0\0"), attr(18, &[attr(1, b"rmnet\0"), attr(2, &data)].concat())].concat() }
/// Nothing on the mobile network may knock on the phone's own doors (SSH, the desktop's link). Answers come back to ports from 32768 up, so what
/// is sent to a lower one is dropped. This has to stand before the kernel's own first rule, which is moved back by one place.
pub fn door_message(proto: u8, on: &str) -> Vec<u8> { let mut n = on.as_bytes().to_vec(); n.push(0); [vec![2, 0, 0, 0, 0, 0, 0, 6, 0, 0, 0, 0], attr(3, &n), attr(6, &0u32.to_le_bytes()), attr(22, &[proto]), attr(24, &[1, 0, 0xff, 0x7f])].concat() }
pub fn doors(on: &str) -> bool { if there("/run/cell-doors") { return true; } if !ip("rule add pref 1 table local") || !ip("rule del pref 0 table local") { return false; } let ok = [6, 17].iter().all(|p| kernel(32, 0x600, &door_message(*p, on)) == 0); if ok { let _ = fs::write("/run/cell-doors", ""); } ok }

pub fn link() -> Result<(), String> {
    if !there(&format!("{}/driver", IPA)) { return Err("the data hardware is not ready. Restart the phone".into()); } // it is attached by init, before the modem starts
    let t = Instant::now(); while !there(&format!("{}/rmnet_ipa0", NET)) { if t.elapsed().as_secs() > 20 { return Err("the modem's data hardware does not come up".into()); } sleep(Duration::from_millis(500)); }
    let (rx, tx) = (read(&format!("{}/modem/rx_endpoint_id", IPA)).parse::<u32>().unwrap_or(0), read(&format!("{}/modem/tx_endpoint_id", IPA)).parse::<u32>().unwrap_or(0)); let four = |v: &[u32]| v.iter().flat_map(|x| x.to_le_bytes()).collect::<Vec<u8>>();
    let mut port = vec![1]; port.extend(four(&[4, 1, tx, rx])); /* seen from the modem: it receives where this side sends. The wrong way round, everything connects and every packet comes back */ let mut d = Qmi::open(47).map_err(|e| e.to_string())?; if let Err(e) = d.ask(0x20, &tlv(0x11, &port), 5) { if e.0 != 26 { return Err(format!("the modem opened no data port ({})", e.0)); } } // 26: it is open already
    let mut w = Qmi::open(26).map_err(|e| e.to_string())?; let b = [(0x11, vec![2]), (0x12, vec![8]), (0x13, vec![8]), (0x15, vec![32]), (0x16, vec![32768]), (0x17, vec![4, 1])].iter().flat_map(|(t, v)| tlv(*t, &four(v))).collect::<Vec<u8>>();
    let r = w.ask(0x20, &b, 5).map_err(|e| format!("the modem refused the data format ({})", e.0))?; if r.get(&0x12).map(|v| u32le(v, 0)) != Some(8) { return Err("the modem wants another data format".into()); }
    if !there(&format!("{}/rmnet0", NET)) { let under = read(&format!("{}/rmnet_ipa0/ifindex", NET)).parse().unwrap_or(0); let e = kernel(16, 0x600, &link_message(under)); if e != 0 { return Err(format!("the kernel made no connection ({})", e)); } }
    let _ = fs::write("/proc/sys/net/ipv6/conf/rmnet0/disable_ipv6", "1"); // ponytail: IPv4 only; a second session with family 6 when an operator gives nothing else
    if !doors("rmnet0") { return Err("the phone's own doors could not be closed to the mobile network".into()); }
    if ip("link set rmnet_ipa0 up") && ip("link set rmnet0 up") { Ok(()) } else { Err("the connection cannot be switched on".into()) }
}
/// What the network says about this SIM: (1 registered, 2 looking, 3 refused; the network's name; roaming).
fn registered(n: &mut Qmi) -> Option<(u8, String, bool)> { let r = n.ask(0x24, &[], 5).ok()?; let s = r.get(&1)?; let name = r.get(&0x12).and_then(|p| { let l = *p.get(4)? as usize; Some(spell(p.get(5..5 + l)?)) }).unwrap_or_default(); Some((*s.first()?, name, r.get(&0x10).is_some_and(|v| v.first() == Some(&0)))) }
/// A network's name. Some come as plain letters, some as the 7 bit letters of a text message, packed without gaps.
fn spell(b: &[u8]) -> String {
    let t: Vec<u8> = if b.iter().all(|c| (32..127).contains(c)) { b.to_vec() } else { (0..b.len() * 8 / 7).map(|i| { let (at, by) = (i * 7 / 8, i * 7 % 8); ((b[at] as u16 | (b.get(at + 1).copied().unwrap_or(0) as u16) << 8) >> by) as u8 & 127 }).filter(|c| (32..127).contains(c)).collect() };
    String::from_utf8_lossy(&t).trim().to_string()
}
/// Whether a network has turned this SIM away. The modem then says "searching" all the same. Its LTE report: 16 a refusal is there, 17 for what, 18 why.
fn turned_away(lte: &[u8]) -> bool { lte.get(16) == Some(&1) && lte.get(18).is_some_and(|c| *c != 0) }
fn strength(n: &mut Qmi) -> i32 { n.ask(0x4f, &[], 4).ok().and_then(|r| r.get(&0x14).map(|v| u16le(v, 2) as i16 as i32)).unwrap_or(0) }
pub fn bars(rsrp: i32) -> u32 { match rsrp { 0 => 0, x if x > -95 => 3, x if x > -108 => 2, _ => 1 } }
/// Why the SIM in use cannot work, if so.
fn sim(esim: bool) -> Option<&'static str> { let r = Qmi::open(11).ok()?.ask(0x2f, &[], 5).ok()?; let c = r.get(&0x10)?; let none = if esim { "noesim" } else { "nosim" }; if c.get(9) != Some(&1) || c.get(14) == Some(&0) { return Some(none); } match c.get(16) { Some(2) => Some("pin"), Some(3) => Some("puk"), _ => None } }
/// Whether Wi-Fi has a way out, from the kernel's list: device, where to (all zeros is anywhere).
fn routed(t: &str) -> bool { t.lines().any(|l| { let mut w = l.split_whitespace(); w.next() == Some("wlan0") && w.next() == Some("00000000") }) }
fn wifi() -> bool { read(&format!("{}/wlan0/operstate", NET)) == "up" && routed(&read("/proc/net/route")) }

/// From nothing to connected, and then until something ends it. Ok when the owner changed something, Err with what went wrong.
fn session(want: &Map) -> Result<(), String> {
    let get = |k: &str| want.get(k).cloned().unwrap_or_default(); let esim = get("sim") == "2"; let still = || wish() == *want && !there("/run/cell-busy");
    tell(&[("state", "starting".into())]); esim::slot(if esim { 2 } else { 1 })?;
    let mut d = Qmi::open(2).map_err(|e| e.to_string())?; if d.ask(0x2d, &[], 5).ok().and_then(|r| r.get(&1).and_then(|m| m.first().copied())) != Some(0) { let _ = d.ask(0x2e, &tlv(1, &[0]), 10); sleep(Duration::from_secs(3)); }
    let mut n = Qmi::open(3).map_err(|e| e.to_string())?;
    let mut name; let (mut no, mut round, mut next, mut pause) = (false, 0, 0, 24); loop { let r = registered(&mut n).ok_or("the modem does not answer")?; name = r.1; if r.0 == 1 { break; }
        // A network that said no is not asked again until the radio was off. A plan may have been bought since: now, after 2 minutes, 4, 8 and so on.
        if round == next { let _ = d.ask(0x2e, &tlv(1, &[1]), 10); sleep(Duration::from_secs(2)); let _ = d.ask(0x2e, &tlv(1, &[0]), 10); next += pause; pause = (pause * 2).min(384); }
        round += 1; no |= r.0 == 3 || n.ask(0x4d, &[], 5).is_ok_and(|r| r.get(&0x19).is_some_and(|v| turned_away(v)));
        let s = sim(esim).unwrap_or(if no { "refused" } else { "searching" }); tell(&[("state", s.into()), ("net", name.clone())]); for _ in 0..5 { sleep(Duration::from_secs(1)); if !still() { return Ok(()); } } }
    link()?; tell(&[("state", "connecting".into()), ("net", name.clone())]);
    let mut w = Qmi::open(1).map_err(|e| e.to_string())?; let mut b = tlv(0x10, &[4, 0, 0, 0, 1, 0, 0, 0]); b.extend(tlv(0x11, &[1])); b.extend(tlv(0x13, &[1, 0, 0, 0])); w.ask(0xa2, &b, 5).map_err(|e| format!("the modem gave no data channel ({})", e.0))?; let _ = w.ask(0x4d, &tlv(1, &[4]), 5);
    let mut b = tlv(0x19, &[4]); if !get("apn").is_empty() { b.extend(tlv(0x14, get("apn").as_bytes())); }
    let handle = match w.ask(0x20, &b, 60) { Ok(r) => r.get(&1).cloned().unwrap_or_default(), Err((e, v)) => { let why = v.get(&0x11).map(|x| (u16le(x, 0), u16le(x, 2))); return Err(match why { Some((6, 27)) => "the network does not know this APN".into(), Some((6, 29 | 33)) => "the plan does not allow data".into(), Some((k, r)) => format!("the network refused data ({}, {})", k, r), None => format!("the network refused data ({})", e) }); } };
    let end = |w: &mut Qmi| { let _ = w.ask(0x21, &tlv(1, &handle), 10); ip("route del default dev rmnet0"); ip("addr flush dev rmnet0"); ip("link set rmnet0 down"); };
    let r = w.ask(0x2d, &tlv(0x10, &0xa310u32.to_le_bytes()), 5).map_err(|e| format!("the modem gave no address ({})", e.0))?; let four = |t: u8| r.get(&t).filter(|v| v.len() >= 4).map(|v| Ipv4Addr::from(u32le(v, 0))); let Some(me) = four(0x1e) else { end(&mut w); return Err("the network gave no IPv4 address".into()) };
    ip("addr flush dev rmnet0"); ip(&format!("link set rmnet0 mtu {}", r.get(&0x29).map_or(1420, |v| u32le(v, 0)).clamp(1280, 1500)));
    for f in ["all", "wlan0"] { let _ = fs::write(format!("/proc/sys/net/ipv4/conf/{}/ignore_routes_with_linkdown", f), "1"); }
    if !ip(&format!("addr add {}/32 dev rmnet0", me)) || !ip("route replace default dev rmnet0 metric 900") { end(&mut w); return Err("the phone could not use its address".into()); }
    let names: String = [four(0x15), four(0x16)].into_iter().flatten().filter(|a| !a.is_unspecified()).map(|a| format!("nameserver {}\n", a)).collect(); let names = if names.is_empty() { "nameserver 1.1.1.1\nnameserver 9.9.9.9\n".into() } else { names };
    let _ = fs::write("/run/resolv.mobile", &names);
    let (mut mine, mut asked, mut set) = (None, 0, false);
    let out = loop {
        if !still() { break Ok(()); }
        let on_wifi = wifi(); if mine != Some(!on_wifi) { mine = Some(!on_wifi); if on_wifi { let _ = fs::remove_file("/run/metered"); if let Ok(t) = fs::read("/run/resolv.wifi") { let _ = fs::write("/run/resolv.conf", t); } } else { let _ = fs::write("/run/metered", ""); let _ = fs::write("/run/resolv.conf", &names); if !set { set = true; let _ = Command::new("/bin/busybox").args(["ntpd", "-q", "-n", "-p", "162.159.200.123"]).stdout(std::process::Stdio::null()).stderr(std::process::Stdio::null()).spawn(); } } }
        if asked % 4 == 0 { match w.ask(0x22, &[], 5) { Ok(r) if r.get(&1).and_then(|v| v.first()) == Some(&2) => {} Ok(_) => break Err("the network ended the connection".into()), Err(_) => break Err("the modem does not answer".into()) } let Some(r) = registered(&mut n) else { break Err("the modem does not answer".into()) }; name = r.1; let roams = r.2;
            let s = strength(&mut n); let bytes = |k: &str| read(&format!("{}/rmnet0/statistics/{}_bytes", NET, k)); tell(&[("state", "on".into()), ("net", name.clone()), ("dbm", s.to_string()), ("bars", bars(s).to_string()), ("roaming", (roams as u8).to_string()), ("used", (!on_wifi as u8).to_string()), ("down", bytes("rx")), ("up", bytes("tx"))]); }
        asked += 1; sleep(Duration::from_secs(2));
    };
    end(&mut w); let _ = fs::remove_file("/run/metered"); if let Ok(t) = fs::read("/run/resolv.wifi") { let _ = fs::write("/run/resolv.conf", t); } out
}
pub fn run() -> ! {
    let mut wait = 5; loop { let want = wish(); if want.get("on").map(|s| s.as_str()) != Some("1") || there("/run/cell-busy") { if !there("/run/cell-busy") { tell(&[("state", "off".into())]); } sleep(Duration::from_secs(2)); wait = 5; continue; }
        let t = Instant::now(); match session(&want) { Ok(()) => wait = 5, Err(e) => { println!("{} s: {}", read("/proc/uptime").split('.').next().unwrap_or(""), e); tell(&[("state", "trouble".into()), ("why", e)]); if t.elapsed().as_secs() > 120 { wait = 5; } for _ in 0..wait { sleep(Duration::from_secs(1)); if wish() != want { break; } } wait = (wait * 2).min(120); } } }
}
#[test]
fn says_it_the_way_the_kernel_reads_it() {
    let m = link_message(9); assert_eq!((m.len() % 4, &m[16..24]), (0, &[8, 0, 5, 0, 9, 0, 0, 0][..])); assert!(m.windows(12).any(|w| w == [12, 0, 2, 0, 13, 0, 0, 0, 13, 0, 0, 0]) && m.windows(8).any(|w| w == [6, 0, 1, 0, 1, 0, 0, 0]));
    let d = door_message(6, "rmnet0"); assert_eq!((d[7], &d[d.len() - 8..]), (6, &[8, 0, 24, 0, 1, 0, 0xff, 0x7f][..])); let said: Vec<u8> = b"\x01\0\x01\x03\x01\0\x01\0\0\xff\xff\x01\x16\xf7\x15\x03\x01\x03\x0f\x01310260".to_vec(); let mut fine = said.clone(); fine[16] = 0; assert_eq!((spell(&[0x41, 0xaa, 0x89, 0x0a]).as_str(), spell(b"T-Mobile ").as_str()), ("AT&T", "T-Mobile")); assert!(turned_away(&said) && !turned_away(&fine) && !turned_away(&[])); assert_eq!((bars(-80), bars(-100), bars(-120), bars(0)), (3, 2, 1, 0)); assert!(routed("Iface Destination Gateway\nwlan0 00000000 0100000A\n") && !routed("rmnet0 00000000 00000000\nwlan0 0000000A 0\n")); assert_eq!(keys("on=1\napn = a.b\n")["apn"], "a.b");
}
