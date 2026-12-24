// Astrid input daemon: long-press Power = push-to-talk; Power+VolumeUp = power menu (vol keys navigate, power confirms); Volume keys = volume.
use std::fs;
use std::io::Read;
use std::os::unix::fs::OpenOptionsExt;
use std::process::Command;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{mpsc, Arc, Mutex};
use std::time::{Duration, Instant};

const KEY_VOLUMEDOWN: u16 = 114;
const KEY_VOLUMEUP: u16 = 115;
const KEY_POWER: u16 = 116;
const PM_ITEMS: i32 = 7;

fn find_keyboards() -> Vec<String> {
    let mut out = Vec::new();
    if let Ok(rd) = fs::read_dir("/sys/class/input") {
        for e in rd.flatten() {
            let name = e.file_name().to_string_lossy().to_string();
            if !name.starts_with("event") { continue; }
            if let Ok(devname) = fs::read_to_string(e.path().join("device/name")) {
                if devname.contains("gpio-keys") || devname.contains("pm8941_pwrkey") || devname.contains("qcom") || devname.contains("keys") {
                    out.push(format!("/dev/input/{}", name));
                }
            }
        }
    }
    out
}
fn menu_open() -> bool { fs::metadata("/run/vela-power-menu").is_ok() }
fn pm_sel() -> i32 { fs::read_to_string("/run/vela-pm-sel").unwrap_or_default().trim().parse().unwrap_or(0) }
fn pm_set(v: i32) { let _ = fs::write("/run/vela-pm-sel", v.clamp(0, PM_ITEMS - 1).to_string()); }
fn open_menu() {
    let _ = fs::write("/run/vela-power-menu", "1");
    pm_set(0);
    eprintln!("[vela-ptt] power menu opened");
}
fn vol_step(delta: i32) {
    let cur: i32 = fs::read_to_string("/run/vela-vol").unwrap_or_default().trim().parse().unwrap_or(9);
    let nv = (cur + delta).clamp(0, 10);
    let _ = fs::write("/run/vela-vol", nv.to_string());
    let raw = nv * 91;
    // never block the key loop on amixer
    std::thread::spawn(move || {
        let _ = Command::new("/bin/sh").args(["-c", &format!("amixer -c 1 cset name='Bottom Digital PCM Volume' {} >/dev/null 2>&1; amixer -c 1 cset name='Top Digital PCM Volume' {} >/dev/null 2>&1", raw, raw)]).status();
    });
    eprintln!("[vela-ptt] volume -> {}/10", nv);
}

fn main() {
    let _ = fs::write("/run/vela-ptt.pid", format!("{}\n", std::process::id()));
    eprintln!("[vela-ptt] started: long-press Power = talk, Power+VolUp = power menu, Vol keys = volume");
    let (tx, rx) = mpsc::channel::<(u16, i32)>();
    loop {
        let devs = find_keyboards();
        if devs.is_empty() { std::thread::sleep(Duration::from_secs(2)); continue; }
        for path in devs {
            let tx2 = tx.clone();
            let p = path.clone();
            std::thread::spawn(move || loop {
                match fs::OpenOptions::new().read(true).custom_flags(0x800).open(&p) {
                    Ok(mut f) => {
                        let mut buf = [0u8; 24];
                        loop {
                            match f.read(&mut buf) {
                                Ok(24) => {
                                    let etype = u16::from_le_bytes([buf[16], buf[17]]);
                                    let code = u16::from_le_bytes([buf[18], buf[19]]);
                                    let value = i32::from_le_bytes([buf[20], buf[21], buf[22], buf[23]]);
                                    if etype == 1 { let _ = tx2.send((code, value)); }
                                }
                                _ => std::thread::sleep(Duration::from_millis(15)),
                            }
                        }
                    }
                    Err(_) => std::thread::sleep(Duration::from_millis(500)),
                }
            });
        }
        break;
    }
    let busy = Arc::new(AtomicBool::new(false)); let mut hold: Option<(i32, Instant)> = None; let mut beat = 0; // a volume key kept down goes on stepping
    let st = Arc::new(Mutex::new((None::<Instant>, false, false, false, false))); // power_down, fired, combo, volup_held, voldown_held
    loop {
        // wait up to 20 ms for an event, then check the long-press timer
        match rx.recv_timeout(Duration::from_millis(20)) {
            Ok((code, value)) => {
                let mut g = st.lock().unwrap();
                match (code, value) {
                    (KEY_POWER, 1) => {
                        if menu_open() {
                            let _ = fs::write("/run/vela-power-action", pm_sel().to_string());
                            let _ = fs::remove_file("/run/vela-power-menu");
                            g.0 = None; g.1 = true; g.2 = true;
                        } else if g.3 {
                            open_menu(); g.2 = true; g.1 = true; g.0 = None;
                        } else {
                            g.0 = Some(Instant::now()); g.1 = false; g.2 = false;
                        }
                    }
                    (KEY_POWER, 0) => {
                        let short = g.0.map(|t0| t0.elapsed() < Duration::from_millis(700)).unwrap_or(false) && !g.1 && !g.2 && !menu_open();
                        g.0 = None;
                        if short { let _ = fs::write("/run/vela-power-cmd", "toggle-screen"); }
                    }
                    (KEY_VOLUMEUP, 1) => {
                        g.3 = true;
                        if menu_open() { pm_set(pm_sel() - 1); }
                        else if g.0.is_some() && !g.2 { open_menu(); g.2 = true; g.1 = true; g.0 = None; }
                        else if g.0.is_none() { vol_step(1); hold = Some((1, Instant::now() + Duration::from_millis(450))); }
                    }
                    (KEY_VOLUMEUP, 0) => { g.3 = false; hold = None; }
                    (KEY_VOLUMEDOWN, 1) => {
                        g.4 = true;
                        if menu_open() { pm_set(pm_sel() + 1); } else if g.0.is_none() { vol_step(-1); hold = Some((-1, Instant::now() + Duration::from_millis(450))); }
                    }
                    (KEY_VOLUMEDOWN, 0) => { g.4 = false; hold = None; }
                    _ => {}
                }
            }
            Err(mpsc::RecvTimeoutError::Timeout) => {}
            Err(_) => { std::thread::sleep(Duration::from_millis(100)); }
        }
        if let Some((d, t)) = hold { if menu_open() { hold = None; } else if Instant::now() >= t { vol_step(d); hold = Some((d, Instant::now() + Duration::from_millis(110))); } }
        let now = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0); if now != beat { beat = now; let _ = fs::write("/run/vela-ptt.hb", now.to_string()); }
        {
            let mut g = st.lock().unwrap();
            if let Some(t0) = g.0 {
                if !g.1 && !g.2 && !menu_open() && t0.elapsed() >= Duration::from_millis(700) {
                    g.1 = true;
                    // Astrid acts as root, so she does not listen to someone who cannot open the phone
                    if fs::metadata("/run/locked").is_err() && !busy.swap(true, Ordering::SeqCst) {
                        let busy2 = busy.clone();
                        std::thread::spawn(move || {
                            let t = Instant::now();
                            eprintln!("[vela-ptt] long-press Power -> voice turn");
                            if let Ok(o) = Command::new("/usr/bin/vela-voice").args(["turn", "12"]).output() { let _ = fs::write("/run/ptt-last.json", &o.stdout); }
                            eprintln!("[vela-ptt] turn finished in {:.1}s", t.elapsed().as_secs_f32());
                            busy2.store(false, Ordering::SeqCst);
                        });
                    }
                }
            }
        }
    }
}
