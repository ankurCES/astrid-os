// VELA Phase 3 MVP — AI shell on the console framebuffer (fbcon via /dev/tty0) + touch input.
// Draws status header, conversation log and a full-screen approval overlay for sensitive
// cloud actions; taps: approval overlay LEFT=approve RIGHT=deny; elsewhere bottom-right = push-to-talk.
use std::fs::{self, File};
use std::io::{BufRead, BufReader, Read, Write};
use std::os::unix::fs::OpenOptionsExt;
use std::os::unix::net::UnixStream;
use std::time::{Duration, Instant};

const SOCK: &str = "/run/ai-runtimed.sock";
const O_NONBLOCK: i32 = 0x800; // O_NONBLOCK on Linux (aarch64 & x86_64)

fn daemon(line: &str) -> String {
    let mut s = match UnixStream::connect(SOCK) { Ok(s) => s, Err(_) => return String::new() };
    let _ = writeln!(s, "{}", line);
    let mut resp = String::new();
    let _ = BufReader::new(s).read_line(&mut resp);
    resp.trim().to_string()
}

fn parse_str(line: &str, key: &str) -> String {
    let pat = format!("\"{}\":\"", key);
    if let Some(i) = line.find(&pat) {
        let rest = &line[i + pat.len()..];
        let mut o = String::new(); let mut it = rest.chars();
        while let Some(c) = it.next() {
            if c == '"' { break; }
            if c == '\\' { match it.next() { Some('n') => o.push(' '), Some('t') => o.push(' '), Some('"') => o.push('"'), Some('\\') => o.push('\\'), Some(x) => o.push(x), None => break } } else { o.push(c); }
        }
        return o;
    }
    String::new()
}

struct Pending { id: String, prompt: String }
fn pending() -> Vec<Pending> {
    let r = daemon("pending");
    let mut out = Vec::new();
    let mut rest = r.as_str();
    while let Some(i) = rest.find("\"id\":\"") {
        rest = &rest[i + 6..];
        let id_end = match rest.find('"') { Some(e) => e, None => break };
        let id = rest[..id_end].to_string();
        rest = &rest[id_end + 1..];
        let p = parse_str(rest, "prompt");
        out.push(Pending { id, prompt: p });
    }
    out
}

fn draw(out: &mut File, pending_list: &[Pending], scroll: usize, msg: &str) {
    let mut screen = String::new();
    screen.push_str("\x1b[2J\x1b[H"); // clear + home
    let now = fs::read_to_string("/proc/uptime").unwrap_or_default();
    let up = now.split_whitespace().next().unwrap_or("?").to_string();
    let wlan = fs::read_to_string("/sys/class/net/wlan0/operstate").unwrap_or_default();
    screen.push_str("\x1b[1;36m  VELA\x1b[0m  AI phone  \x1b[2m(Phase 3 shell)\x1b[0m\r\n");
    screen.push_str(&format!("  wifi:{}  uptime:{}s  mem:{}MB\r\n", wlan.trim(), up.split('.').next().unwrap_or("?"), mem_avail_mb()));
    screen.push_str("  \x1b[2m────────────────────────────────────────────\x1b[0m\r\n\r\n");
    if let Some(p) = pending_list.first() {
        screen.push_str("\x1b[1;33m  ⚠  APPROVAL REQUIRED — send to cloud?\x1b[0m\r\n\r\n");
        for chunk in wrap(&p.prompt, 42) { screen.push_str(&format!("    {}\r\n", chunk)); }
        screen.push_str("\r\n  \x1b[1;32m[TAP LEFT HALF = APPROVE]\x1b[0m\r\n  \x1b[1;31m[TAP RIGHT HALF = DENY]\x1b[0m\r\n");
    } else {
        let log = fs::read_to_string("/run/vela-convo.log").unwrap_or_default();
        let lines: Vec<&str> = log.lines().collect();
        let max_lines = 26;
        let end = lines.len().saturating_sub(scroll);
        let start = end.saturating_sub(max_lines);
        for l in &lines[start..end] {
            for chunk in wrap(l, 78) {
                if chunk.starts_with("YOU:") { screen.push_str(&format!("\x1b[1;36m  {}\x1b[0m\r\n", chunk)); }
                else if chunk.starts_with("VELA") { screen.push_str(&format!("\x1b[0;37m  {}\x1b[0m\r\n", chunk)); }
                else { screen.push_str(&format!("  {}\r\n", chunk)); }
            }
        }
        if !msg.is_empty() { screen.push_str(&format!("\r\n  \x1b[2m{}\x1b[0m\r\n", msg)); }
        screen.push_str("\r\n  \x1b[2m────────────────────────────────────────────\x1b[0m\r\n");
        screen.push_str("  \x1b[1mTap bottom-right to talk\x1b[0m   \x1b[2m(Volume-Up also works)\x1b[0m\r\n");
    }
    let _ = out.write_all(screen.as_bytes());
    let _ = out.flush();
}

fn mem_avail_mb() -> String {
    if let Ok(t) = fs::read_to_string("/proc/meminfo") {
        for l in t.lines() { if l.starts_with("MemAvailable:") { let kb: u64 = l.split_whitespace().nth(1).and_then(|x| x.parse().ok()).unwrap_or(0); return format!("{}", kb / 1024); } }
    }
    "?".into()
}
fn wrap(s: &str, w: usize) -> Vec<String> {
    let mut out = Vec::new(); let mut cur = String::new();
    for word in s.split_whitespace() {
        if cur.chars().count() + word.chars().count() + 1 > w { if !cur.is_empty() { out.push(cur.clone()); cur.clear(); } }
        if !cur.is_empty() { cur.push(' '); }
        for (i, ch) in word.chars().enumerate() { if i > 0 && (cur.chars().count()) % w == 0 && cur.chars().count() >= w - 1 { out.push(cur.clone()); cur.clear(); } cur.push(ch); }
    }
    if !cur.is_empty() { out.push(cur); }
    if out.is_empty() { out.push(String::new()); }
    out
}

fn find_touch() -> Option<String> {
    let rd = fs::read_dir("/sys/class/input").ok()?;
    for e in rd.flatten() {
        let name = e.file_name().to_string_lossy().to_string();
        if !name.starts_with("event") { continue; }
        let mut p = e.path().join("device");
        let mut real = p.clone();
        if let Ok(r) = fs::canonicalize(&p) { real = r; }
        // device may be one level up
        for cand in [&p, &real] {
            if let Ok(n) = fs::read_to_string(cand.join("name")) {
                if n.contains("Synaptics") { return Some(format!("/dev/input/{}", name)); }
            }
        }
        p = fs::canonicalize(e.path().join("device")).unwrap_or(p);
        if let Ok(n) = fs::read_to_string(p.join("name")) { if n.contains("Synaptics") { return Some(format!("/dev/input/{}", name)); } }
    }
    None
}

fn spawn_voice() {
    let _ = std::process::Command::new("/usr/bin/vela-voice").args(["turn", "10"])
        .stdout(std::process::Stdio::null()).stderr(std::process::Stdio::null()).spawn();
}

fn keep_awake() {
    // DRM fbdev starts blanked and fbcon can blank the console: force unblank + bind fbcon
    let _ = fs::write("/sys/class/graphics/fb0/blank", "0");
    if let Ok(cur) = fs::read_to_string("/sys/class/vtconsole/vtcon1/bind") { if cur.trim() != "1" { let _ = fs::write("/sys/class/vtconsole/vtcon1/bind", "1"); } }
}

fn main() {
    let mut out = match fs::OpenOptions::new().write(true).open("/dev/tty0") { Ok(f) => f, Err(e) => { eprintln!("vela-shell: /dev/tty0: {}", e); std::process::exit(1); } };
    let mut touch: Option<File> = None;
    let mut tx: i32 = 0; let mut ty: i32 = 0; let mut down = false; let mut last_draw = Instant::now() - Duration::from_secs(5);
    let mut msg = String::from("listening for taps...");
    let mut scroll: usize = 0;
    let mut busy = false;
    loop {
        keep_awake();
        if touch.is_none() {
            if let Some(path) = find_touch() {
                if let Ok(f) = fs::OpenOptions::new().read(true).custom_flags(O_NONBLOCK).open(&path) { touch = Some(f); msg = format!("touch: {}", path); }
            }
        }
        if let Some(f) = touch.as_mut() {
            let mut b = [0u8; 24];
            loop {
                match f.read(&mut b) {
                    Ok(24) => {
                        let etype = u16::from_le_bytes([b[16], b[17]]);
                        let code = u16::from_le_bytes([b[18], b[19]]);
                        let value = i32::from_le_bytes([b[20], b[21], b[22], b[23]]);
                        if etype == 3 {
                            match code { 53 | 0 => tx = value, 54 | 1 => ty = value, _ => {} }
                        } else if etype == 1 && code == 330 { // BTN_TOUCH
                            if value == 1 { down = true; } else if down {
                                down = false;
                                // release = tap at (tx, ty) in 1080x2220
                                eprintln!("[vela-shell] tap at ({},{})", tx, ty);
                                let pl = pending();
                                if !pl.is_empty() {
                                    let approved = tx < 540;
                                    let id = pl[0].id.clone();
                                    let r = daemon(&format!("{}{}", if approved { "approve|" } else { "deny|" }, id));
                                    if approved {
                                        let reply = parse_str(&r, "reply");
                                        if !reply.is_empty() {
                                            if let Ok(mut lf) = fs::OpenOptions::new().create(true).append(true).open("/run/vela-convo.log") {
                                                let _ = writeln!(lf, "YOU[sensitive]: approved\nVELA: {}", reply);
                                            }
                                            let _ = daemon(&format!("tts|{}", reply.chars().take(260).collect::<String>()));
                                        }
                                    }
                                    msg = if approved { "approved".into() } else { "denied".into() };
                                } else if tx > 540 && ty > 1850 {
                                    if !busy {
                                        busy = true;
                                        spawn_voice();
                                        msg = "listening... speak now".into();
                                    }
                                } else if ty < 400 {
                                    scroll = scroll.saturating_sub(5);
                                } else {
                                    scroll = (scroll + 5).min(200);
                                }
                            }
                        }
                    }
                    _ => break,
                }
            }
        }
        let pl = pending();
        if last_draw.elapsed() > Duration::from_millis(600) { draw(&mut out, &pl, scroll, &msg); last_draw = Instant::now(); busy = false; }
        std::thread::sleep(Duration::from_millis(60));
    }
}
