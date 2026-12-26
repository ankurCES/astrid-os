//! The phone's mobile side: `run` keeps mobile data as the owner wants it, `add` loads an eSIM, `use` changes to one that is there, `text` sends a text message. The rest is for looking.
mod data;
mod esim;
mod qmi;
mod sms;
mod texts;
use qmi::*;
fn main() {
    let a: Vec<String> = std::env::args().skip(1).collect(); let a: Vec<&str> = a.iter().map(|s| s.as_str()).collect(); let say = |r: Result<String, String>| match r { Ok(l) => println!("{}", l), Err(e) => { eprintln!("{}", e); std::process::exit(1); } };
    match a[..] {
        ["run"] => { std::thread::spawn(|| sms::listen()); data::run() }
        ["text", to] => { let mut t = String::new(); let _ = std::io::Read::read_to_string(&mut std::io::stdin(), &mut t); say(sms::send(to, &t).map(|_| "sent".into())) }
        ["add"] | ["use", _] => { let _ = std::fs::write("/run/cell-busy", ""); std::thread::sleep(std::time::Duration::from_secs(3)); let r = if a[0] == "add" { esim::add() } else { esim::take(a[1].parse().unwrap_or(0)) }; if let Err(e) = &r { let _ = std::fs::write("/run/esim", format!("error={}\n", e)); } let _ = std::fs::remove_file("/run/cell-busy"); say(r) }
        ["set", kv] => if let Some((k, v)) = kv.split_once('=') { if ["on", "sim", "apn"].contains(&k) && !v.contains('\n') { data::choose(&[(k, v)]); } },
        ["esims"] => say(esim::profiles().map(|v| v.iter().map(|p| format!("{} {}", p.1, if p.2 { "in use" } else { "off" })).collect::<Vec<_>>().join("\n"))),
        ["link"] => println!("{:?}", data::link()),
        ["slots"] => if let Ok(mut u) = Qmi::open(11) { for (i, s) in esim::slots(&mut u).iter().enumerate() { println!("slot {}: card {}, in use {}, eSIM chip {}", i + 1, s.0, s.1, s.2); } },
        ["slot", n] => say(esim::slot(n.parse().unwrap_or(1)).map(|_| "done".into())),
        ["lpac", ref more @ ..] => say(esim::lpac(more, |l| eprintln!("{}", l))),
        ["raw", svc, msg, ref t @ ..] => { let n = |s: &str| u32::from_str_radix(s, 16).unwrap_or(0); let mut b = vec![]; for x in t { let (k, v) = x.split_once('=').unwrap_or((x, "")); b.extend(tlv(n(k) as u8, &(0..v.len() / 2).map(|i| n(&v[i * 2..i * 2 + 2]) as u8).collect::<Vec<_>>())); } match Qmi::open(n(svc)) { Ok(mut q) => match q.ask(n(msg) as u16, &b, std::env::var("WAIT").ok().and_then(|w| w.parse().ok()).unwrap_or(10)) { Ok(r) => println!("ok {:02x?}", r), Err(e) => println!("error {} {:02x?}", e.0, e.1) }, Err(e) => println!("{}", e) } }
        _ => status(),
    }
}
fn status() {
    if let Ok(mut d) = Qmi::open(2) { println!("modem mode {:?} (0 is online)", d.ask(0x2d, &[], 3).ok().and_then(|r| r.get(&1).and_then(|v| v.first().copied()))); }
    match Qmi::open(3) { Ok(mut n) => match n.ask(0x24, &[], 4) { Ok(r) => { let s = r.get(&1).cloned().unwrap_or_default(); println!("registration {:?} (1 registered, 2 searching, 3 refused), data attached {:?} (1 yes), radios {:?} (8 is LTE)", s.first(), s.get(2), s.get(5..)); println!("roaming {:?} (0 yes, 1 no)", r.get(&0x10)); if let Some(p) = r.get(&0x12) { println!("network {} {} {}", u16le(p, 0), u16le(p, 2), String::from_utf8_lossy(p.get(5..).unwrap_or(&[]))); } println!("other values {:?}", r.keys().collect::<Vec<_>>()); } Err(e) => println!("no answer {}", e.0) }, Err(e) => println!("{}", e) }
    if let Ok(mut u) = Qmi::open(11) { if let Ok(r) = u.ask(0x2f, &[], 4) { println!("card status: {} bytes", r.get(&0x10).map_or(0, |v| v.len())); if let Some(c) = r.get(&0x10) { println!("card state {:?} (1 present)", c.get(9)); } } } // the slots by index first
    if let Ok(mut w) = Qmi::open(1) { if let Ok(r) = w.ask(0x2a, &tlv(0x10, &[0]), 4) { for v in r.get(&1).into_iter() { let mut i = 1; for _ in 0..v.first().copied().unwrap_or(0) { let (k, l) = (v[i + 1], v[i + 2] as usize); let name = String::from_utf8_lossy(&v[i + 3..i + 3 + l]).to_string(); let p = w.ask(0x2b, &tlv(1, &[0, k]), 4).ok(); println!("profile {} '{}' apn '{}' type {:?}", k, name, p.as_ref().and_then(|p| p.get(&0x14)).map_or("".into(), |a| String::from_utf8_lossy(a).to_string()), p.as_ref().and_then(|p| p.get(&0x11))); i += 3 + l; } } } }
    for (n, s) in [("data format (26)", 26), ("data port (47)", 47), ("SIM file (11)", 11)] { println!("{} {}", n, Qmi::open(s).map_or("missing", |_| "there")); }
}
