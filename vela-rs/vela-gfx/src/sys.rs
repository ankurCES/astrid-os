// What the phone knows about itself: files the daemons keep, sysfs, Wi-Fi, clock, settings.
use std::{fs, io::{BufRead, BufReader, Write}, os::unix::net::UnixStream, path::PathBuf, process::{Command, Stdio}, time::SystemTime};
pub fn read(p: &str) -> String { fs::read_to_string(p).map(|s| s.trim().to_string()).unwrap_or_default() }
/// The encrypted storage opens a while after this program starts. Whatever is read from it at the start has to wait for it, or it stays empty until the next restart.
pub fn vault() -> bool { read("/proc/mounts").contains(" /var/vault ") }
pub fn vault_wait() { for _ in 0..600 { if vault() { return; } std::thread::sleep(std::time::Duration::from_secs(1)); } }
pub fn exists(p: &str) -> bool { fs::metadata(p).is_ok() }
pub fn epoch() -> u64 { SystemTime::now().duration_since(SystemTime::UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0) }
pub fn age_ms(p: &str) -> u64 { fs::metadata(p).and_then(|m| m.modified()).ok().map(|m| SystemTime::now().duration_since(m).map(|d| d.as_millis() as u64).unwrap_or(0)).unwrap_or(u64::MAX) }
/// Runs a program and returns its output. Arguments go straight to it, no shell in between.
pub fn run(cmd: &str, args: &[&str]) -> String { Command::new(cmd).args(args).stdin(Stdio::null()).stderr(Stdio::null()).output().map(|o| String::from_utf8_lossy(&o.stdout).to_string()).unwrap_or_default() }
pub fn daemon(line: &str) -> String {
    let Ok(mut s) = UnixStream::connect("/run/ai-runtimed.sock") else { return String::new() }; let _ = writeln!(s, "{}", line.replace('\n', " ")); let mut r = String::new(); let _ = BufReader::new(s).read_line(&mut r); r
}
/// Value of a string field in flat JSON.
pub fn jstr(s: &str, key: &str) -> String {
    let Some(i) = s.find(&format!("\"{}\":\"", key)) else { return String::new() }; let mut out = String::new(); let mut it = s[i + key.len() + 4..].chars();
    while let Some(c) = it.next() { match c { '"' => break, '\\' => match it.next() { Some('n') => out.push('\n'), Some('t') => out.push(' '), Some('u') => { let h: String = it.by_ref().take(4).collect(); if let Some(c) = u32::from_str_radix(&h, 16).ok().and_then(char::from_u32) { out.push(c); } } Some(o) => out.push(o), None => break }, c => out.push(c) } }
    out
}

// ---- settings
pub fn setting(k: &str) -> String { read("/var/vela/settings").lines().find_map(|l| l.strip_prefix(k)?.strip_prefix('=').map(|v| v.trim().to_string())).unwrap_or_default() }
pub fn set_setting(k: &str, v: &str) {
    let mut t: Vec<String> = read("/var/vela/settings").lines().filter(|l| l.split('=').next() != Some(k)).map(|l| l.to_string()).collect(); t.push(format!("{}={}", k, v));
    if fs::write("/var/vela/settings.new", t.join("\n") + "\n").is_ok() { let _ = fs::rename("/var/vela/settings.new", "/var/vela/settings"); }
}
fn backlight() -> Option<(PathBuf, i32)> { fs::read_dir("/sys/class/backlight").ok()?.flatten().find_map(|e| Some((e.path().join("brightness"), read(e.path().join("max_brightness").to_str()?).parse().ok()?))) }
pub fn brightness() -> f32 { backlight().map(|(p, m)| read(p.to_str().unwrap_or("")).parse::<f32>().unwrap_or(0.0) / m as f32).unwrap_or(0.5) }
pub fn set_brightness(v: f32) { if let Some((p, m)) = backlight() { let _ = fs::write(p, ((v.clamp(0.0, 1.0) * m as f32) as i32).to_string()); } }
pub fn volume() -> i32 { read("/run/vela-vol").parse().unwrap_or(9) }
pub fn set_volume(v: i32) {
    let v = v.clamp(0, 10); if v == volume() && exists("/run/vela-vol") { return; } let _ = fs::write("/run/vela-vol", v.to_string());
    std::thread::spawn(move || for n in ["Bottom", "Top"] { run("amixer", &["-c", "1", "cset", &format!("name={} Digital PCM Volume", n), &(v * 91).to_string()]); });
}

// ---- clock
#[repr(C)] #[derive(Default)] struct Tm { sec: i32, min: i32, hour: i32, mday: i32, mon: i32, year: i32, wday: i32, yday: i32, isdst: i32, _off: i64, _zone: usize }
extern "C" { fn localtime_r(t: *const i64, tm: *mut Tm) -> *mut Tm; }
fn local(t: u64) -> Tm { let mut tm = Tm::default(); unsafe { localtime_r(&(t as i64), &mut tm) }; tm }
pub fn clock() -> String { let t = local(epoch()); format!("{}:{:02}", (t.hour + 11) % 12 + 1, t.min) }
pub fn ampm() -> &'static str { if local(epoch()).hour < 12 { "AM" } else { "PM" } }
const DAYS: [&str; 7] = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
pub const MONTHS: [&str; 12] = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
pub fn date() -> String { let t = local(epoch()); format!("{}, {} {}", DAYS[t.wday as usize % 7], MONTHS[t.mon as usize % 12], t.mday) }
pub fn when(ts: u64) -> String { let t = local(ts); format!("{} {}, {}:{:02} {}", MONTHS[t.mon as usize % 12], t.mday, (t.hour + 11) % 12 + 1, t.min, if t.hour < 12 { "AM" } else { "PM" }) }
pub fn day(ts: u64) -> String { let t = local(ts); format!("{} {}", MONTHS[t.mon as usize % 12], t.mday) }
/// The time if it was today, otherwise the day.
pub fn when_short(ts: u64) -> String { let t = local(ts); if iso(ts) == iso(epoch()) { format!("{}:{:02} {}", (t.hour + 11) % 12 + 1, t.min, if t.hour < 12 { "AM" } else { "PM" }) } else { format!("{} {}", &MONTHS[t.mon as usize % 12][..3], t.mday) } }
pub fn iso(ts: u64) -> String { let t = local(ts); format!("{}-{:02}-{:02}", t.year + 1900, t.mon + 1, t.mday) }
/// Rules, not a zone database: the system image has none. Update a line here if a country changes its clocks.
pub const ZONES: [(&str, &str); 20] = [("Honolulu", "HST10"), ("Anchorage", "AKST9AKDT,M3.2.0,M11.1.0"), ("Los Angeles", "PST8PDT,M3.2.0,M11.1.0"), ("Phoenix", "MST7"), ("Denver", "MST7MDT,M3.2.0,M11.1.0"), ("Chicago", "CST6CDT,M3.2.0,M11.1.0"), ("New York", "EST5EDT,M3.2.0,M11.1.0"), ("São Paulo", "<-03>3"), ("UTC", "UTC0"), ("London", "GMT0BST,M3.5.0/1,M10.5.0"), ("Berlin, Paris", "CET-1CEST,M3.5.0,M10.5.0/3"), ("Athens", "EET-2EEST,M3.5.0/3,M10.5.0/4"), ("Nairobi", "EAT-3"), ("Dubai", "<+04>-4"), ("Delhi, Mumbai", "IST-5:30"), ("Bangkok", "<+07>-7"), ("Singapore", "<+08>-8"), ("Shanghai", "CST-8"), ("Tokyo", "JST-9"), ("Sydney", "AEST-10AEDT,M10.1.0,M4.1.0/3")];
pub fn zone_name() -> String { let tz = setting("tz"); ZONES.iter().find(|z| z.1 == tz).map(|z| z.0.to_string()).unwrap_or(tz) }

// ---- status
#[derive(Clone, Default, PartialEq)]
pub struct Net { pub ssid: String, pub raw: Vec<u8>, pub dbm: i32, pub mhz: i32, pub sec: &'static str, pub twin: bool, pub odd: &'static str, pub icon: &'static str } // twin: the same name is on air both with and without a password
/// One access point as the airwaves show it: where it sits, how loud, and how busy it says its channel is. No name, no address.
#[derive(Clone, Default, PartialEq, Debug)] pub struct Ap { pub mid: i32, pub mhz: i32, pub width: i32, pub dbm: i32, pub busy: Option<f32>, pub joined: i32, pub own: bool }
/// A satellite: which system, how high and in which direction (degrees), how loud.
#[derive(Clone, Default, PartialEq, Debug)] pub struct Sat { pub sys: char, pub id: i32, pub up: i32, pub dir: i32, pub snr: i32 }
pub fn sky(t: &str) -> Vec<Sat> { t.lines().filter_map(|l| { let mut w = l.split(' '); let sys = w.next()?.chars().next()?; let mut n = || w.next()?.parse::<f32>().ok().filter(|v| v.is_finite()).map(|v| v as i32); let s = Sat { sys, id: n()?, up: n()?, dir: n()?, snr: n()? }; ((0..=90).contains(&s.up) && (0..=360).contains(&s.dir)).then_some(s) }).take(60).collect() }
#[derive(Clone, Default, PartialEq)]
pub struct Status { pub batt: i32, pub charging: bool, pub ssid: String, pub dbm: i32, pub ip: String, pub tail: bool, pub uptime_h: u64, pub free_gb: f32, pub model: String, pub fix: bool, pub sky: Vec<Sat> }
pub fn status(old: &Status) -> Status {
    let link = run("/usr/sbin/iw", &["dev", "wlan0", "link"]); let get = |k: &str| link.lines().find_map(|l| l.trim().strip_prefix(k)).unwrap_or("").trim().to_string();
    let ssid = String::from_utf8_lossy(&unescape(&get("SSID: "))).to_string(); let dbm = get("signal: ").split(' ').next().and_then(|v| v.parse().ok()).unwrap_or(-100);
    Status { batt: read("/sys/class/power_supply/qcom-battery/capacity").parse().unwrap_or(0), charging: read("/sys/class/power_supply/qcom-battery/status") == "Charging", ssid,
        dbm: if (dbm - old.dbm as i32).abs() < 4 { old.dbm } else { dbm }, // a steady phone should not redraw for noise
        ip: run("ip", &["-4", "-o", "addr", "show", "wlan0"]).split_whitespace().skip_while(|w| *w != "inet").nth(1).unwrap_or("").split('/').next().unwrap_or("").to_string(),
        tail: run("ip", &["-4", "-o", "addr", "show", "tailscale0"]).contains("inet"), uptime_h: read("/proc/uptime").split('.').next().and_then(|v| v.parse::<u64>().ok()).unwrap_or(0) / 3600,
        free_gb: run("df", &["-k", "/var/vela"]).lines().last().and_then(|l| l.split_whitespace().nth(3)?.parse::<f32>().ok()).unwrap_or(0.0) / 1048576.0,
        sky: if age_ms("/run/vela-sky.txt") < 60_000 { sky(&read("/run/vela-sky.txt")) } else { vec![] }, model: read("/run/vela-active-model"), fix: crate::drive::fix().is_some() }
}

// ---- Wi-Fi
fn unescape(s: &str) -> Vec<u8> { // iw prints unusual bytes as \x0a
    let b = s.as_bytes(); let mut out = Vec::new(); let mut i = 0;
    while i < b.len() { if b[i] == b'\\' && b.get(i + 1) == Some(&b'x') { if let Some(v) = s.get(i + 2..i + 4).and_then(|h| u8::from_str_radix(h, 16).ok()) { out.push(v); i += 4; continue; } } if b[i] == b'\\' && b.get(i + 1) == Some(&b'\\') { i += 1; } out.push(b[i]); i += 1; }
    out
}
/// Networks in `iw scan` output, strongest first, one entry per name.
pub fn parse_scan(t: &str) -> Vec<Net> {
    let mut all: Vec<Net> = Vec::new(); let mut at: Vec<String> = Vec::new();
    for l in t.lines() {
        if let Some(a) = l.strip_prefix("BSS ") { let a = a.split(|c| c == '(' || c == ' ').next().unwrap_or("").to_lowercase(); all.push(Net { dbm: -100, sec: "Open", odd: if a.get(3..8) == Some("13:37") && (a.starts_with("00") || a.starts_with("02")) { "Wi-Fi Pineapple nearby" } else if a == "de:ad:be:ef:de:ad" { "Pwnagotchi nearby" } else { "" }, icon: crate::kinds::guess("", &a).map(|g| g.1).filter(|i| ["memory", "videocam", "toys"].contains(i)).unwrap_or("wifi"), ..Net::default() }); at.push(a); continue; }
        let Some(n) = all.last_mut() else { continue }; let s = l.trim();
        if let Some(v) = s.strip_prefix("signal: ") { n.dbm = v.split(' ').next().and_then(|v| v.parse::<f32>().ok()).unwrap_or(-100.0) as i32; }
        else if let Some(v) = s.strip_prefix("freq: ") { n.mhz = v.parse::<f32>().unwrap_or(0.0) as i32; }
        else if let Some(v) = l.strip_prefix("\tSSID: ") { n.raw = unescape(v); n.ssid = String::from_utf8_lossy(&n.raw).chars().filter(|c| !c.is_control()).collect(); }
        else if s.starts_with("capability:") && s.contains("Privacy") && n.sec == "Open" { n.sec = "WEP"; }
        else if s.starts_with("WPA:") && n.sec != "WPA2" { n.sec = "WPA"; } else if s.starts_with("RSN:") { n.sec = "WPA2"; }
        else if n.sec == "WPA2" && s.starts_with("* Authentication suites:") { let v = &s[24..]; n.sec = if v.contains("802.1X") { "Enterprise" } else if v.contains("SAE") && !v.contains("PSK") { "WPA3" } else { "WPA2" }; }
    }
    let open: Vec<_> = all.iter().filter(|n| n.sec == "Open").map(|n| n.raw.clone()).collect(); let shut: Vec<_> = all.iter().filter(|n| n.sec != "Open").map(|n| n.raw.clone()).collect(); for n in &mut all { n.twin = open.contains(&n.raw) && shut.contains(&n.raw); }
    for i in 0..all.len() { if all[i].odd.is_empty() { let mut names: Vec<&Vec<u8>> = (0..all.len()).filter(|k| at[*k] == at[i] && !all[*k].ssid.is_empty()).map(|k| &all[k].raw).collect(); names.sort(); names.dedup(); if names.len() >= 3 { all[i].odd = "One access point using many names"; } else if all[i].ssid == "pwned" || all[i].ssid.starts_with("Pineapple_") || all[i].ssid.starts_with("MarauderOTA") { all[i].odd = "Wi-Fi hacking tool nearby"; } } }
    for n in &mut all { if let Some((_, i)) = crate::kinds::guess(&n.ssid, "r").filter(|g| ["memory", "videocam", "print", "lightbulb"].contains(&g.1)) { n.icon = i; } if !n.odd.is_empty() { n.icon = crate::radio::TOOL; } }
    all.retain(|n| !n.ssid.trim().is_empty()); all.sort_by(|a, b| b.dbm.cmp(&a.dbm)); let mut seen = Vec::new(); all.retain(|n| if seen.contains(&n.raw) { false } else { seen.push(n.raw.clone()); true }); all
}
pub fn parse_air(t: &str) -> Vec<Ap> {
    let mut all: Vec<Ap> = vec![];
    for l in t.lines() { if l.starts_with("BSS ") { all.push(Ap { dbm: -100, width: 20, own: l.contains("associated"), ..Ap::default() }); continue; } let Some(a) = all.last_mut() else { continue }; let s = l.trim(); let n = |v: &str| v.split(|c: char| !c.is_ascii_digit() && c != '-').next().and_then(|v| v.parse::<i32>().ok()).unwrap_or(0);
        if let Some(v) = s.strip_prefix("freq: ") { a.mhz = n(v); a.mid = a.mhz; } else if let Some(v) = s.strip_prefix("signal: ") { a.dbm = n(v); } else if let Some(v) = s.strip_prefix("* channel utilisation: ") { a.busy = Some(n(v) as f32 / 255.0); } else if let Some(v) = s.strip_prefix("* station count: ") { a.joined = n(v); }
        else if let Some(v) = s.strip_prefix("* secondary channel offset: ") { if a.width == 20 && v != "no secondary" { a.width = 40; a.mid = a.mhz + if v == "above" { 10 } else { -10 }; } } else if s.starts_with("* channel width: 1 ") { a.width = 80; } else if let Some(v) = s.strip_prefix("* center freq segment 1: ") { if a.width == 80 && n(v) > 0 { a.mid = 5000 + n(v) * 5; } } }
    all.retain(|a| a.mhz > 2400 && a.dbm > -100); all.sort_by(|a, b| b.dbm.cmp(&a.dbm)); all
}
pub fn channel(mhz: i32) -> i32 { if mhz == 2484 { 14 } else if mhz < 2500 { (mhz - 2407) / 5 } else { (mhz - 5000) / 5 } }
/// While the phone looks for a known network by itself, a second search is refused. That is not "no networks": what the other search heard is taken instead.
pub fn scan() -> (Vec<Net>, Vec<Ap>, Vec<crate::facts::Spot>) { let iw = |a: &[&str]| run("/usr/sbin/iw", &[&["dev", "wlan0", "scan"], a].concat()); let mut t = iw(&[]); if !t.contains("BSS ") { std::thread::sleep(std::time::Duration::from_secs(3)); t = iw(&["dump"]); } (parse_scan(&t), parse_air(&t), crate::facts::spots(&t)) }
pub fn strength(dbm: i32) -> &'static str { if dbm >= -55 { "Strong signal" } else if dbm >= -70 { "Good signal" } else if dbm >= -82 { "Weak signal" } else { "Very weak signal" } }
fn wpa(args: &[&str]) -> String { let mut a = vec!["-p", "/run/wpa", "-i", "wlan0"]; a.extend(args); run("/sbin/wpa_cli", &a).trim().to_string() }
/// Joins a network through the running supplicant, so the known ones stay. Goes back to them if it fails.
pub fn join(n: &Net, pw: &str) -> Result<(), String> {
    let (ssid, sleep) = (n.raw.iter().map(|b| format!("{:02x}", b)).collect::<String>(), |ms| std::thread::sleep(std::time::Duration::from_millis(ms)));
    let known = wpa(&["list_networks"]).lines().find(|l| l.split('\t').nth(1).map(|s| unescape(s) == n.raw).unwrap_or(false)).and_then(|l| l.split('\t').next().map(|s| s.to_string()));
    let fresh = known.is_none() || !pw.is_empty(); let id = match known { Some(id) if !fresh => id, _ => wpa(&["add_network"]) };
    if id.is_empty() || id == "FAIL" { return Err("Wi-Fi is not running yet. Try again in a moment.".into()); }
    if fresh {
        wpa(&["set_network", &id, "ssid", &ssid]);
        if n.sec == "Open" { wpa(&["set_network", &id, "key_mgmt", "NONE"]); }
        else {
            if !(8..=63).contains(&pw.len()) || !pw.bytes().all(|b| (32..127).contains(&b)) { wpa(&["remove_network", &id]); return Err("A Wi-Fi password has 8 to 63 characters.".into()); }
            if n.sec == "WPA3" { wpa(&["set_network", &id, "key_mgmt", "SAE"]); wpa(&["set_network", &id, "ieee80211w", "2"]); }
            wpa(&["set_network", &id, "psk", &format!("\"{}\"", pw)]);
        }
    }
    wpa(&["select_network", &id]);
    let ok = (0..30).any(|_| { sleep(500); let s = wpa(&["status"]); s.lines().any(|l| l == "wpa_state=COMPLETED") && s.lines().any(|l| l == format!("id={}", id)) });
    if !ok && fresh { wpa(&["remove_network", &id]); }
    wpa(&["enable_network", "all"]); // select_network switched the others off
    if !ok { wpa(&["reassociate"]); return Err(format!("Could not join {}. Check the password and try again.", n.ssid)); }
    wpa(&["save_config"]); run("udhcpc", &["-i", "wlan0", "-n", "-q", "-t", "5", "-T", "2", "-s", "/usr/share/udhcpc/vela.script"]); Ok(())
}
#[test]
fn scan_pairs_each_name_with_its_own_signal() {
    let n = parse_scan("BSS aa(on wlan0)\n\tfreq: 2437.0\n\tcapability: ESS (0x1)\n\tsignal: -70.00 dBm\n\tSSID: Cafe\nBSS bb(on wlan0) -- associated\n\tfreq: 5260.0\n\tcapability: ESS Privacy (0x11)\n\tsignal: -46.00 dBm\n\tSSID: Home\\x20\n\tRSN:\t * Version: 1\n\t\t * Authentication suites: PSK SAE\nBSS cc(on wlan0)\n\tsignal: -80.00 dBm\n\tSSID: Cafe\nBSS dd(on wlan0)\n\tsignal: -30.00 dBm\n\tSSID: \n");
    assert_eq!(n.iter().map(|n| (n.ssid.as_str(), n.dbm, n.sec)).collect::<Vec<_>>(), [("Home ", -46, "WPA2"), ("Cafe", -70, "Open")]);
    let t = "BSS a(on wlan0) -- associated\n\tfreq: 5260.0\n\tsignal: -46.00 dBm\n\tSSID: Hub\n\tRSN: x\n\tBSS Load:\n\t\t * station count: 11\n\t\t * channel utilisation: 51/255\n\tVHT operation:\n\t\t * channel width: 1 (80 MHz)\n\t\t * center freq segment 1: 58\nBSS b(on wlan0)\n\tfreq: 2437.0\n\tsignal: -70.00 dBm\n\tSSID: Hub\n";
    let a = parse_air(t); assert_eq!((a.len(), a[0].mid, a[0].width, a[0].joined, a[0].own, channel(a[1].mhz)), (2, 5290, 80, 11, true, 6)); assert!((a[0].busy.unwrap() - 0.2).abs() < 0.001); assert!(parse_scan(t)[0].twin); assert_eq!(sky("G 12 45.2 200 33\nbad\nR 3 nan 1 1\nE 1 95 0 1").len(), 1);
    assert_eq!(unescape("a\\x0ab\\\\"), b"a\nb\\");
}
