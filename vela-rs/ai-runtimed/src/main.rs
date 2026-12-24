// VELA Phase 2 — ai-runtimed: T0 router + resident T2 local LLM (llama-served) + stubs
use std::io::{BufRead, BufReader, Write};
use std::os::unix::net::{UnixListener, UnixStream};
use std::process::{Child, ChildStdin, ChildStdout, Command, Stdio};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Mutex;
use std::collections::HashMap;
use std::time::{SystemTime, UNIX_EPOCH};
mod crypt;
use crypt::{sha256, chacha20};
const VAULT: &str = "/etc/vela/vault.bin";

const SOCK: &str = "/run/ai-runtimed.sock";
const MODEL: &str = "/models/qwen0.5b-q4km.gguf";
const T2_BIN: &str = "/usr/bin/llama-served";

struct T2 { _child: Child, stdin: ChildStdin, out: BufReader<ChildStdout> }
static T2: Mutex<Option<T2>> = Mutex::new(None);
static PENDING: Mutex<Option<HashMap<String, String>>> = Mutex::new(None);
static NEXT_ID: AtomicUsize = AtomicUsize::new(1);
// Requests run in parallel. Cloud turns and speech each stay one at a time because they share
// fixed files (/run/*_req.json, tts.wav). Two locks, not one: a turn may call `tts|` itself.
static CLOUD: Mutex<()> = Mutex::new(());
static SPEECH: Mutex<()> = Mutex::new(());

fn log(msg: &str) { eprintln!("[ai-runtimed] {}", msg); }

fn spawn_t2() -> Result<T2, String> {
    log("spawning resident T2 (llama-served)");
    let mut child = Command::new(T2_BIN)
        .args(["-m", MODEL, "-t", "8", "-c", "1024"])
        .stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null())
        .spawn().map_err(|e| format!("spawn: {}", e))?;
    let stdin = child.stdin.take().ok_or("no stdin")?;
    let mut out = BufReader::new(child.stdout.take().ok_or("no stdout")?);
    let mut ready = String::new();
    out.read_line(&mut ready).map_err(|e| format!("read ready: {}", e))?;
    if !ready.starts_with("READY") { return Err(format!("bad ready: {}", ready)); }
    Ok(T2 { _child: child, stdin, out })
}

fn t2_ask(prompt: &str, n_predict: usize) -> Result<String, String> {
    let mut g = T2.lock().map_err(|_| "lock".to_string())?;
    for attempt in 0..2 {
        if g.is_none() { *g = Some(spawn_t2()?); }
        let t2 = g.as_mut().unwrap();
        let clean: String = prompt.chars().map(|c| if c == '\n' || c == '\r' || c == '\t' { ' ' } else { c }).collect();
        if writeln!(t2.stdin, "ASK\t{}\t{}", n_predict, clean).is_err() || t2.stdin.flush().is_err() {
            *g = None; if attempt == 1 { return Err("t2 write failed".into()); } continue;
        }
        let mut line = String::new();
        match t2.out.read_line(&mut line) {
            Ok(0) | Err(_) => { *g = None; if attempt == 1 { return Err("t2 died".into()); } continue; }
            Ok(_) => {
                let parts: Vec<&str> = line.trim_end().splitn(3, '\t').collect();
                if parts.len() >= 3 && parts[0] == "OK" {
                    return Ok(parts[2].replace("\\n", "\n"));
                }
                return Err(format!("t2 error: {}", line.trim()));
            }
        }
    }
    Err("t2 failed".into())
}

fn json_escape(s: &str) -> String {
    let mut o = String::new();
    for c in s.chars() {
        match c {
            '"' => o.push_str("\\\""), '\\' => o.push_str("\\\\"),
            '\n' => o.push_str("\\n"), '\t' => o.push_str("\\t"),
            c if (c as u32) < 0x20 => {}, c => o.push(c),
        }
    }
    o
}

// T0 reflex router (rules) -> (intent, target, tier, privacy)
fn route(text: &str) -> String {
    let t = text.to_lowercase();
    let has = |k: &str| t.contains(k);
    let (intent, target, tier, privacy) = if has("timer") && has("set") { ("set_timer", "system.timer", "T0", "local") }
    else if has("wifi") || has("wi-fi") || has("bluetooth") { ("toggle_radio", "system.connectivity", "T0", "local") }
    else if has("alarm") { ("set_alarm", "system.timer", "T0", "local") }
    else if has("call") && (has("mom") || has("dad") || has("number") || has("dial")) { ("place_call", "system.telephony", "T0", "local") }
    else if has("message") || has("text ") || has("sms") { ("compose_message", "system.telephony", "T0", "local") }
    else if has("volume") || has("brightness") { ("adjust_level", "system.settings", "T0", "local") }
    else if has("battery") || t.starts_with("what time") || has("time is it") || has("the time") { ("status_query", "system.status", "T0", "local") }
    else if has("password") || has("bank") || has("secret") || has("private") { ("private_query", "cloud.reasoning", "T3", "sensitive") }
    else if t.len() > 48 || has("why") || has("explain") || has("summar") || has("write") { ("reasoning", "cloud.reasoning", "T3", "text") }
    else if has("offline") { ("offline_chat", "local.llm", "T2", "local") }
    else if has("who") || has("what is") || has("how many") || has("define") { ("short_answer", "cloud.reasoning", "T3", "text") }
    else { ("chat", "cloud.reasoning", "T3", "text") };
    format!("{{\"intent\":\"{}\",\"target\":\"{}\",\"tier\":\"{}\",\"privacy\":\"{}\"}}", intent, target, tier, privacy)
}


fn t0_exec(intent: &str, text: &str) -> String {
    let low = text.to_lowercase();
    match intent {
        "status_query" => {
            if low.contains("time") && !low.contains("battery") {
                let out = Command::new("/bin/sh").args(["-c", "date +%H:%M"]).output().map(|o| String::from_utf8_lossy(&o.stdout).trim().to_string()).unwrap_or_default();
                return if out.is_empty() { "I can't read the clock right now.".into() } else { format!("It's {}.", out) };
            }
            let cap = std::fs::read_to_string("/sys/class/power_supply/qcom-battery/capacity").unwrap_or_default();
            let up = std::fs::read_to_string("/sys/class/net/wlan0/operstate").unwrap_or_default();
            let ssid = Command::new("/bin/sh").args(["-c", "/usr/sbin/iw dev wlan0 link 2>/dev/null | sed -n 's/^[[:space:]]*SSID: //p'"]).output().map(|o| String::from_utf8_lossy(&o.stdout).trim().to_string()).unwrap_or_default();
            format!("Battery is {} percent. Wi-Fi is {} on {}.", cap.trim(), if up.trim() == "up" { "connected" } else { "not connected" }, if ssid.is_empty() { "no network" } else { &ssid })
        }
        "adjust_level" => {
            let up = low.contains("up") || low.contains("increase") || low.contains("raise") || low.contains("louder") || low.contains("brighter") || low.contains("higher");
            let down = low.contains("down") || low.contains("decrease") || low.contains("lower") || low.contains("quieter") || low.contains("dimmer") || low.contains("reduce");
            let num: Option<i32> = low.split_whitespace().find_map(|w| w.trim_matches(|c: char| !c.is_ascii_digit()).parse::<i32>().ok());
            if low.contains("bright") {
                let d = std::fs::read_dir("/sys/class/backlight").ok().and_then(|mut r| r.next()).and_then(|e| e.ok()).map(|e| e.path());
                if let Some(d) = d {
                    let cur: i32 = std::fs::read_to_string(d.join("brightness")).unwrap_or_default().trim().parse().unwrap_or(0);
                    let max: i32 = std::fs::read_to_string(d.join("max_brightness")).unwrap_or_default().trim().parse().unwrap_or(1023);
                    let step = max / 10;
                    let nv = if let Some(n) = num { n.clamp(1, max) } else if up { cur + step } else if down { cur - step } else { cur };
                    let nv = nv.clamp(1, max); let _ = std::fs::write(d.join("brightness"), nv.to_string());
                    return format!("Brightness set to {}.", nv * 100 / max.max(1));
                }
                return "No backlight found.".into();
            }
            if low.contains("volume") || low.contains("sound") {
                let cur: i32 = std::fs::read_to_string("/run/vela-vol").unwrap_or_default().trim().parse().unwrap_or(9);
                let nv = if let Some(n) = num { n.clamp(0, 10) } else if up { cur + 1 } else if down { cur - 1 } else { cur };
                let nv = nv.clamp(0, 10); let _ = std::fs::write("/run/vela-vol", nv.to_string());
                let raw = nv * 91;
                let _ = Command::new("/bin/sh").args(["-c", &format!("amixer -c 1 cset name='Bottom Digital PCM Volume' {} >/dev/null 2>&1; amixer -c 1 cset name='Top Digital PCM Volume' {} >/dev/null 2>&1", raw, raw)]).status();
                return format!("Volume set to {} out of 10.", nv);
            }
            "Tell me if you want volume or brightness changed.".into()
        }
        "take_photo" => { let out = Command::new("/usr/bin/vela-agent").args(["run", &format!("Take a camera photo with the camera tool and describe what you see: {}", text)]).stderr(Stdio::null()).output(); match out { Ok(o) => { let t = String::from_utf8_lossy(&o.stdout).to_string(); let i = t.find("\"reply\":\"").map(|x| x + 9).unwrap_or(0); let r = &t[i..]; let e = r.find('"').unwrap_or(0); r[..e].replace("\\n", " ") } Err(_) => "Camera failed to start.".into() } }
        _ => format!("I heard you, but '{}' isn't handled on-device yet. Try asking in a full sentence.", intent),
    }
}

fn handle(req: &str, conns: &AtomicUsize) -> String {
    let req = req.trim();
    if req == "ping" { return "{\"ok\":true,\"service\":\"ai-runtimed\",\"tiers\":[\"T0\",\"T1\",\"T2\",\"T3\"]}".into(); }
    if req == "status" {
        let ep = SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0);
        let t2 = T2.lock().map(|g| g.is_some()).unwrap_or(false);
        let pend = PENDING.lock().map(|g| g.as_ref().map(|m| m.len()).unwrap_or(0)).unwrap_or(0);
        return format!("{{\"ok\":true,\"epoch\":{},\"connections\":{},\"t2_resident\":{},\"pending_approvals\":{},\"cloud\":\"configured\"}}", ep, conns.load(Ordering::Relaxed), t2, pend);
    }
    if let Some(rest) = req.strip_prefix("route|") { return route(rest); }
    if let Some(rest) = req.strip_prefix("ask|") {
        let r = route(rest);
        if r.contains("\"tier\":\"T3\"") {
            if r.contains("\"privacy\":\"sensitive\"") {
                let id = format!("ap{}", NEXT_ID.fetch_add(1, Ordering::Relaxed));
                let mut g = PENDING.lock().unwrap();
                let map = g.get_or_insert_with(HashMap::new);
                map.insert(id.clone(), rest.to_string());
                return format!("{{\"route\":{},\"reply\":null,\"needs_approval\":true,\"approval_id\":\"{}\",\"data_class\":\"sensitive\"}}", r, id);
            }
            let _turn = CLOUD.lock();
            let res = if astrid_session_mode() { astrid_run(rest).or_else(|_| agent_run(rest)).or_else(|_| t3_ask(rest)) } else { agent_run(rest).or_else(|_| t3_ask(rest)) };
            match res {
                Ok(txt) => return format!("{{\"route\":{},\"reply\":\"{}\",\"executor\":\"T3:astrid\",\"data_class\":\"text\"}}", r, json_escape(&txt)),
                Err(e) => return format!("{{\"route\":{},\"reply\":null,\"error\":\"{}\"}}", r, json_escape(&e)),
            }
        }
        if r.contains("\"tier\":\"T2\"") {
            match t2_ask(rest, 80) {
                Ok(txt) => return format!("{{\"route\":{},\"reply\":\"{}\",\"executor\":\"T2:qwen2.5-0.5b-q4\"}}", r, json_escape(&txt)),
                Err(e) => return format!("{{\"route\":{},\"reply\":null,\"error\":\"{}\"}}", r, json_escape(&e)),
            }
        }
        let intent = { let a = r.find("\"intent\":\"").map(|i| &r[i + 10..]); a.and_then(|x| x.find('"').map(|j| x[..j].to_string())).unwrap_or_default() };
        let txt = t0_exec(&intent, rest);
        return format!("{{\"route\":{},\"reply\":\"{}\",\"executor\":\"T0:device\"}}", r, json_escape(&txt));
    }
    if req == "t2-unload" {
        if let Ok(mut g) = T2.lock() { if let Some(mut t) = g.take() { let _ = t._child.kill(); let _ = t._child.wait(); return "{\"ok\":true,\"t2\":false}".into(); } }
        return "{\"ok\":true,\"t2\":false,\"note\":\"was not loaded\"}".into();
    }
    if req == "t2-reload" || req == "t2-load" {
        if let Ok(mut g) = T2.lock() { if g.is_none() { return match spawn_t2() { Ok(t) => { *g = Some(t); "{\"ok\":true,\"t2\":true}".to_string() }, Err(e) => format!("{{\"ok\":false,\"error\":\"{}\"}}", json_escape(&e)) }; } }
        return "{\"ok\":true,\"t2\":true}".into();
    }
    if req == "voices" || req.trim_end_matches('|') == "voices" {
        let c = cloud_conf(); let cur = match &c { Some(cc) => current_voice(cc), None => ("minimax".into(), "English_Kind-heartedGirl".into()) };
        let list: Vec<String> = VOICES.iter().map(|(p, id, desc)| format!("{{\"provider\":\"{}\",\"id\":\"{}\",\"desc\":\"{}\"}}", p, id, desc)).collect();
        return format!("{{\"provider\":\"{}\",\"voice\":\"{}\",\"voices\":[{}]}}", cur.0, cur.1, list.join(","));
    }
    if let Some(rest) = req.strip_prefix("set-voice|") {
        let r = rest.trim(); let (p, id) = match r.split_once(':') { Some((a, b)) => (a.trim().to_lowercase(), b.trim().to_string()), None => (String::new(), r.to_string()) };
        let hit = if p.is_empty() { VOICES.iter().find(|(_, vid, _)| *vid == id) } else { VOICES.iter().find(|(pp, vid, _)| *pp == p && *vid == id) };
        return match hit { Some((pp, vid, desc)) => { let _ = std::fs::write("/run/vela-voice.json", format!("{{\"provider\":\"{}\",\"voice\":\"{}\"}}", pp, vid)); let _ = std::fs::create_dir_all("/var/vela"); let _ = std::fs::write("/var/vela/voice.json", format!("{{\"provider\":\"{}\",\"voice\":\"{}\"}}", pp, vid)); format!("{{\"ok\":true,\"provider\":\"{}\",\"voice\":\"{}\",\"desc\":\"{}\"}}", pp, vid, desc) }, None => format!("{{\"ok\":false,\"error\":\"unknown voice '{}'; use voices to list\"}}", rest.trim()) };
    }
    if req == "models" {
        let c = match cloud_conf() { Some(c) => c, None => return "{\"error\":\"cloud not configured\"}".into() };
        let cur = ACTIVE_MODEL.lock().ok().and_then(|g| g.clone()).unwrap_or(c.model.clone());
        let list: Vec<String> = c.models.iter().map(|m| format!("\"{}\"", json_escape(m))).collect();
        return format!("{{\"current\":\"{}\",\"models\":[{}]}}", json_escape(&cur), list.join(","));
    }
    if let Some(rest) = req.strip_prefix("set-model|") {
        let want = rest.trim().to_string();
        if let Some(c) = cloud_conf() {
            if c.models.iter().any(|m| m == &want) {
                if let Ok(mut g) = ACTIVE_MODEL.lock() { *g = Some(want.clone()); }
                let _ = std::fs::write("/run/vela-active-model", &want);
                let _ = std::fs::create_dir_all("/var/vela");
                let _ = std::fs::write("/var/vela/active-model", &want);
                return format!("{{\"ok\":true,\"current\":\"{}\"}}", json_escape(&want));
            }
        }
        return "{\"ok\":false,\"error\":\"unknown model\"}".into();
    }
    if req == "pending" {
        let g = PENDING.lock().unwrap();
        let mut items = Vec::new();
        if let Some(m) = g.as_ref() {
            for (k, v) in m.iter() { items.push(format!("{{\"id\":\"{}\",\"prompt\":\"{}\"}}", k, json_escape(v))); }
        }
        return format!("{{\"pending\":[{}]}}", items.join(","));
    }
    if let Some(rest) = req.strip_prefix("approve|") {
        let prompt = { let mut g = PENDING.lock().unwrap(); g.as_mut().and_then(|m| m.remove(rest.trim())) };
        let _turn = CLOUD.lock();
        return match prompt {
            Some(p) => match agent_run(&p).or_else(|_| t3_ask(&p)) {
                Ok(txt) => format!("{{\"ok\":true,\"approved\":true,\"reply\":\"{}\"}}", json_escape(&txt)),
                Err(e) => format!("{{\"ok\":false,\"error\":\"{}\"}}", json_escape(&e)),
            },
            None => "{\"ok\":false,\"error\":\"unknown approval id\"}".into(),
        };
    }
    if let Some(rest) = req.strip_prefix("deny|") {
        let hit = { let mut g = PENDING.lock().unwrap(); g.as_mut().and_then(|m| m.remove(rest.trim())).is_some() };
        return format!("{{\"ok\":{},\"denied\":true}}", hit);
    }
    if let Some(rest) = req.strip_prefix("tts-gen|") {
        let (path, text) = match rest.split_once('|') { Some((pth, t)) => (pth, t), None => ("/run/tts_gen.wav", rest) };
        let _speech = SPEECH.lock();
        return match tts_synth(text) { Ok((wav, who)) => { let _ = std::fs::write(path, &wav); format!("{{\"ok\":true,\"path\":\"{}\",\"bytes\":{},\"voice\":\"{}\"}}", json_escape(path), wav.len(), json_escape(&who)) }, Err(e) => format!("{{\"ok\":false,\"error\":\"{}\"}}", json_escape(&e)) };
    }
    if let Some(rest) = req.strip_prefix("tts|") {
        let _speech = SPEECH.lock();
        return match tts_speak(rest) { Ok(j) => j, Err(e) => format!("{{\"ok\":false,\"error\":\"{}\"}}", json_escape(&e)) };
    }
    "{\"error\":\"unknown command\",\"usage\":[\"ping\",\"status\",\"route|<text>\",\"ask|<text>\",\"tts|<text>\"]}".into()
}

fn serve() {
    let _ = std::fs::remove_file(SOCK);
    let listener = match UnixListener::bind(SOCK) { Ok(l) => l, Err(e) => { log(&format!("bind {}: {}", SOCK, e)); std::process::exit(1); } };
    if let Some(c) = cloud_conf() { let persisted = std::fs::read_to_string("/var/vela/active-model").unwrap_or_default().trim().to_string();
        let m = if !persisted.is_empty() && c.models.iter().any(|x| x == &persisted) { persisted } else { c.model.clone() };
        if let Ok(mut g) = ACTIVE_MODEL.lock() { *g = Some(m.clone()); }
        let _ = std::fs::write("/run/vela-active-model", &m);
        log(&format!("active model: {}", m));
    }
    log(&format!("listening on {}", SOCK));
    static CONNS: AtomicUsize = AtomicUsize::new(0);
    let conns: &'static AtomicUsize = &CONNS;
    for stream in listener.incoming() {
        match stream {
            // one thread per request: a slow `ask` must never hold up `pending` or `models`
            Ok(mut s) => { std::thread::spawn(move || {
                conns.fetch_add(1, Ordering::Relaxed);
                let mut line = String::new();
                if BufReader::new(match s.try_clone() { Ok(c) => c, Err(_) => return }).read_line(&mut line).is_ok() {
                    let resp = handle(&line, conns);
                    let _ = writeln!(s, "{}", resp);
                }
            }); }
            Err(e) => log(&format!("accept: {}", e)),
        }
    }
}

fn ask(text: &str) {
    match UnixStream::connect(SOCK) {
        Ok(mut s) => {
            let _ = writeln!(s, "ask|{}", text);
            let mut resp = String::new();
            let _ = BufReader::new(s).read_line(&mut resp);
            println!("{}", resp.trim());
        }
        Err(e) => { eprintln!("ai-runtimed not running ({}): {}", SOCK, e); std::process::exit(1); }
    }
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    match args.get(1).map(|s| s.as_str()) {
        Some("daemon") | None => serve(),
        Some("ask") => ask(&args[2..].join(" ")),
        Some("route") => println!("{}", route(&args[2..].join(" "))),
        Some("vault-seal") => {
            let inp = args.get(2).cloned().unwrap_or_default();
            let outp = args.get(3).cloned().unwrap_or_default();
            match std::fs::read(&inp).ok().and_then(|p| vault_seal(&p)) {
                Some(blob) => { std::fs::write(&outp, blob).unwrap(); println!("sealed {} bytes -> {}", std::fs::metadata(&outp).map(|m| m.len()).unwrap_or(0), outp); }
                None => { eprintln!("vault-seal failed"); std::process::exit(1); }
            }
        }
        Some("vault-open") => {
            let inp = args.get(2).cloned().unwrap_or_default();
            match std::fs::read(&inp).ok().and_then(|b| vault_open(&b)) {
                Some(t) => println!("{}", t),
                None => { eprintln!("vault-open failed"); std::process::exit(1); }
            }
        }
        Some("t2-unload") | Some("t2-reload") => { if let Ok(mut s) = UnixStream::connect(SOCK) { let _ = writeln!(s, "{}", args[1]); let mut r = String::new(); let _ = BufReader::new(s).read_line(&mut r); println!("{}", r.trim()); } }
        Some("voices") | Some("set-voice") => { let line = if args[1] == "voices" { "voices".to_string() } else { format!("set-voice|{}", args[2..].join(" ")) }; if let Ok(mut s) = UnixStream::connect(SOCK) { let _ = writeln!(s, "{}", line); let mut r = String::new(); let _ = BufReader::new(s).read_line(&mut r); println!("{}", r.trim()); } }
        Some("approve") | Some("deny") | Some("tts") | Some("pending") | Some("models") | Some("set-model") => {
            if args.len() == 2 && args[1] == "models" { if let Ok(mut s) = UnixStream::connect(SOCK) { let _ = writeln!(s, "models"); let mut r = String::new(); let _ = BufReader::new(s).read_line(&mut r); println!("{}", r.trim()); } return; }
            if args.len() == 2 && args[1] == "pending" { if let Ok(mut s) = UnixStream::connect(SOCK) { let _ = writeln!(s, "pending"); let mut r = String::new(); let _ = BufReader::new(s).read_line(&mut r); println!("{}", r.trim()); } return; }
            let line = format!("{}|{}", args[1], args[2..].join(" "));
            if let Ok(mut s) = UnixStream::connect(SOCK) {
                let _ = writeln!(s, "{}", line);
                let mut resp = String::new();
                let _ = BufReader::new(s).read_line(&mut resp);
                println!("{}", resp.trim());
            }
        }
        Some("ping") | Some("status") => {
            if let Ok(mut s) = UnixStream::connect(SOCK) {
                let _ = writeln!(s, "{}", args[1]);
                let mut resp = String::new();
                let _ = BufReader::new(s).read_line(&mut resp);
                println!("{}", resp.trim());
            }
        }
        _ => { eprintln!("usage: ai-runtimed [daemon|ask <text>|route <text>|ping|status]"); std::process::exit(2); }
    }
}

struct Cloud { endpoint: String, model: String, api_key: String, tts_endpoint: String, tts_model: String, tts_voice: String, models: Vec<String>, tts_provider: String, eleven_key: String, eleven_voice: String, eleven_model: String }
const VOICES: [(&str, &str, &str); 10] = [
    ("minimax", "English_Kind-heartedGirl", "Kind Hearted Girl - young, soft, American"),
    ("minimax", "English_CalmWoman", "Calm Woman - soft American"),
    ("minimax", "English_ConfidentWoman", "Confident Woman"),
    ("minimax", "English_Graceful_Lady", "Graceful Lady"),
    ("elevenlabs", "nf4MCGNSdM0hxM95ZBQR", "Sarah Eve - inviting & friendly, young American"),
    ("elevenlabs", "cgSgspJ2msm6clMCkdW9", "Jessica - playful, bright, warm, young American"),
    ("elevenlabs", "FGY2WhTYpPnrIDTdsKH5", "Laura - enthusiastic, quirky, young American"),
    ("elevenlabs", "EXAVITQu4vr4xnSDxMaL", "Sarah - mature, reassuring, young American"),
    ("elevenlabs", "hpp4J3VqNfWAUOO0d1Us", "Bella - professional, bright, warm"),
    ("elevenlabs", "XrExE9yKIg1WjnnlVkGX", "Matilda - knowledgeable, professional"),
];
fn json_field_simple(t: &str, k: &str) -> String { let pat = format!("\"{}\":\"", k); if let Some(i) = t.find(&pat) { let r = &t[i + pat.len()..]; if let Some(e) = r.find('"') { return r[..e].to_string(); } } String::new() }
fn current_voice(c: &Cloud) -> (String, String) {
    for path in ["/run/vela-voice.json", "/var/vela/voice.json"] { if let Ok(t) = std::fs::read_to_string(path) { let p = json_field_simple(&t, "provider"); let v = json_field_simple(&t, "voice"); if !p.is_empty() && !v.is_empty() { return (p, v); } } }
    let p = if c.tts_provider.is_empty() { "minimax".to_string() } else { c.tts_provider.clone() };
    let v = if p == "elevenlabs" { if c.eleven_voice.is_empty() { "nf4MCGNSdM0hxM95ZBQR".to_string() } else { c.eleven_voice.clone() } } else if c.tts_voice.is_empty() { "English_Kind-heartedGirl".to_string() } else { c.tts_voice.clone() };
    (p, v)
}
static ACTIVE_MODEL: Mutex<Option<String>> = Mutex::new(None);

fn device_serial() -> String {
    if let Ok(s) = std::env::var("VELA_SERIAL") { if !s.is_empty() { return s; } }
    if let Ok(c) = std::fs::read_to_string("/proc/cmdline") {
        for tok in c.split_whitespace() { if let Some(v) = tok.strip_prefix("androidboot.serialno=") { return v.to_string(); } }
    }
    std::fs::read_to_string("/proc/device-tree/model").unwrap_or_default().trim_end_matches('\0').to_string()
}

fn vault_key() -> [u8; 32] {
    let mut m = b"vela-vault-v1:".to_vec();
    m.extend_from_slice(device_serial().as_bytes());
    sha256(&m)
}

fn vault_seal(plain: &[u8]) -> Option<Vec<u8>> {
    let mut nonce = [0u8; 12];
    let mut f = std::fs::File::open("/dev/urandom").ok()?;
    std::io::Read::read_exact(&mut f, &mut nonce).ok()?;
    let mut payload = sha256(plain).to_vec();
    payload.extend_from_slice(plain);
    chacha20(&vault_key(), &nonce, 1, &mut payload);
    let mut out = b"VELA1".to_vec();
    out.extend_from_slice(&nonce);
    out.extend_from_slice(&payload);
    Some(out)
}

fn vault_open(blob: &[u8]) -> Option<String> {
    if blob.len() < 5 + 12 + 32 || &blob[..5] != b"VELA1" { return None; }
    let mut nonce = [0u8; 12]; nonce.copy_from_slice(&blob[5..17]);
    let mut payload = blob[17..].to_vec();
    chacha20(&vault_key(), &nonce, 1, &mut payload);
    let want = sha256(&payload[32..]);
    if want[..] != payload[..32] { return None; }
    String::from_utf8(payload[32..].to_vec()).ok()
}

fn parse_conf(txt: &str) -> Cloud {
    let (mut ep, mut model, mut key) = (String::new(), String::new(), String::new());
    let (mut tts_ep, mut tts_model, mut tts_voice) = (String::new(), String::new(), String::new());
    let (mut tts_provider, mut eleven_key, mut eleven_voice, mut eleven_model) = (String::new(), String::new(), String::new(), String::new());
    let mut models: Vec<String> = Vec::new();
    for l in txt.lines() {
        let l = l.trim();
        if l.starts_with('#') || l.is_empty() { continue; }
        if let Some((k, v)) = l.split_once('=') {
            match k.trim() { "endpoint" => ep = v.trim().into(), "model" => model = v.trim().into(), "api_key" => key = v.trim().into(),
                "tts_endpoint" => tts_ep = v.trim().into(), "tts_model" => tts_model = v.trim().into(), "tts_voice" => tts_voice = v.trim().into(),
                "models" => models = v.split(',').map(|x| x.trim().to_string()).filter(|x| !x.is_empty()).collect(),
                "tts_provider" => tts_provider = v.trim().into(), "eleven_key" => eleven_key = v.trim().into(), "eleven_voice" => eleven_voice = v.trim().into(), "eleven_model" => eleven_model = v.trim().into(), _ => {} }
        }
    }
    if tts_ep.is_empty() { tts_ep = "https://api.minimax.io/v1/t2a_v2".into(); }
    if eleven_model.is_empty() { eleven_model = "eleven_flash_v2_5".into(); }
    if eleven_voice.is_empty() { eleven_voice = "nf4MCGNSdM0hxM95ZBQR".into(); }
    if tts_provider.is_empty() { tts_provider = "minimax".into(); }
    if tts_voice.is_empty() { tts_voice = "English_Kind-heartedGirl".into(); }
    if tts_model.is_empty() { tts_model = "speech-02-hd".into(); }
    if tts_voice.is_empty() { tts_voice = "English_Graceful_Lady".into(); }
    if models.is_empty() { models = vec![model.clone(), "MiniMax-M4".into(), "MiniMax-M3".into(), "MiniMax-M2.7".into(), "DeepSeek-Flash".into()]; if !models.contains(&model) { models.insert(0, model.clone()); } }
    Cloud { endpoint: ep, model, api_key: key, tts_endpoint: tts_ep, tts_model, tts_voice, models, tts_provider, eleven_key, eleven_voice, eleven_model }
}

fn cloud_conf() -> Option<Cloud> {
    let txt = if let Ok(blob) = std::fs::read(VAULT) { vault_open(&blob)? } else { std::fs::read_to_string("/etc/vela/cloud.conf").ok()? };
    let c = parse_conf(&txt);
    if c.endpoint.is_empty() || c.model.is_empty() || c.api_key.is_empty() { None } else { Some(c) }
}

fn hex_decode(s: &str) -> Option<Vec<u8>> {
    let b = s.as_bytes();
    if b.len() % 2 != 0 { return None; }
    let mut out = Vec::with_capacity(b.len() / 2);
    let hv = |c: u8| -> Option<u8> { match c { b'0'..=b'9' => Some(c - b'0'), b'a'..=b'f' => Some(c - b'a' + 10), b'A'..=b'F' => Some(c - b'A' + 10), _ => None } };
    for i in (0..b.len()).step_by(2) { out.push((hv(b[i])? << 4) | hv(b[i + 1])?); }
    Some(out)
}

fn tts_play_wav(path: &str) {
    let quiet = |c: &mut Command| { let _ = c.stdout(Stdio::null()).stderr(Stdio::null()).status(); };
    quiet(Command::new("/usr/bin/vela-voice").arg("setup-mixer"));
    // setup-mixer resets the level, so put back what the user chose
    if let Some(v) = std::fs::read_to_string("/run/vela-vol").ok().and_then(|v| v.trim().parse::<i32>().ok()) {
        for n in ["Bottom", "Top"] { quiet(Command::new("amixer").args(["-c", "1", "cset", &format!("name={} Digital PCM Volume", n), &(v.clamp(0, 10) * 91).to_string()])); }
    }
    if let Ok(mut c) = Command::new("/usr/bin/aplay").args(["-q", "-D", "hw:1,1", path]).stdout(Stdio::null()).stderr(Stdio::null()).spawn() { std::thread::spawn(move || c.wait()); } // wait for it, or each reply leaves a dead process behind
}
fn tts_speak_eleven(c: &Cloud, voice: &str, text: &str) -> Result<Vec<u8>, String> {
    if c.eleven_key.is_empty() { return Err("no eleven key".into()); }
    let body = format!("{{\"text\":\"{}\",\"model_id\":\"{}\",\"voice_settings\":{{\"stability\":0.5,\"similarity_boost\":0.75,\"style\":0.25,\"use_speaker_boost\":true}}}}", json_escape(text), json_escape(&c.eleven_model));
    std::fs::write("/run/tts_req.json", &body).map_err(|e| e.to_string())?;
    let url = format!("https://api.elevenlabs.io/v1/text-to-speech/{}?output_format=pcm_16000", voice);
    let out = Command::new("/bin/busybox").args(["wget", "-q", "-T", "40", "-O", "/run/tts.pcm", "--header", "content-type: application/json", "--header", &format!("xi-api-key: {}", c.eleven_key), "--post-file", "/run/tts_req.json", &url]).stderr(Stdio::null()).output().map_err(|e| format!("wget: {}", e))?;
    if !out.status.success() { return Err("eleven tts failed".into()); }
    let pcm = std::fs::read("/run/tts.pcm").map_err(|e| e.to_string())?;
    let _ = std::fs::remove_file("/run/tts.pcm");
    if pcm.len() < 2000 { return Err("eleven tts empty/small response".into()); }
    let mut wav = Vec::with_capacity(44 + pcm.len());
    let data_len = pcm.len() as u32; let riff = 36 + data_len;
    wav.extend_from_slice(b"RIFF"); wav.extend_from_slice(&riff.to_le_bytes()); wav.extend_from_slice(b"WAVEfmt ");
    wav.extend_from_slice(&16u32.to_le_bytes()); wav.extend_from_slice(&1u16.to_le_bytes()); wav.extend_from_slice(&1u16.to_le_bytes());
    wav.extend_from_slice(&16000u32.to_le_bytes()); wav.extend_from_slice(&32000u32.to_le_bytes()); wav.extend_from_slice(&2u16.to_le_bytes()); wav.extend_from_slice(&16u16.to_le_bytes());
    wav.extend_from_slice(b"data"); wav.extend_from_slice(&data_len.to_le_bytes()); wav.extend_from_slice(&pcm);
    Ok(wav)
}
fn tts_synth(text: &str) -> Result<(Vec<u8>, String), String> {
    let c = cloud_conf().ok_or_else(|| "cloud not configured".to_string())?;
    let (provider, voice) = current_voice(&c);
    if provider == "elevenlabs" {
        match tts_speak_eleven(&c, &voice, text) {
            Ok(wav) => return Ok((wav, format!("elevenlabs:{}", voice))),
            Err(e) => { log(&format!("eleven tts failed ({}), falling back to minimax", e)); }
        }
    }
    let v = if provider == "minimax" { &voice } else { &c.tts_voice };
    let body = format!("{{\"model\":\"{}\",\"text\":\"{}\",\"stream\":false,\"voice_setting\":{{\"voice_id\":\"{}\",\"speed\":1,\"vol\":1,\"pitch\":0}},\"audio_setting\":{{\"sample_rate\":16000,\"bitrate\":128000,\"format\":\"wav\",\"channel\":1}}}}", json_escape(&c.tts_model), json_escape(text), json_escape(v));
    std::fs::write("/run/tts_req.json", body).map_err(|e| format!("write req: {}", e))?;
    let out = Command::new("/bin/busybox").args(["wget", "-q", "-T", "40", "-O", "-",
        "--header", "content-type: application/json",
        "--header", &format!("Authorization: Bearer {}", c.api_key),
        "--post-file", "/run/tts_req.json", &c.tts_endpoint]).stderr(Stdio::null()).output().map_err(|e| format!("wget: {}", e))?;
    if !out.status.success() { return Err("tts request failed".into()); }
    let body = String::from_utf8_lossy(&out.stdout);
    let i = body.find("\"audio\":\"").ok_or_else(|| "no audio in tts response".to_string())?;
    let rest = &body[i + 9..];
    let j = rest.find('"').ok_or_else(|| "bad audio field".to_string())?;
    let wav = hex_decode(&rest[..j]).ok_or_else(|| "bad hex".to_string())?;
    Ok((wav, format!("minimax:{}", v)))
}
fn tts_speak(text: &str) -> Result<String, String> {
    let (wav, who) = tts_synth(text)?;
    std::fs::write("/run/tts.wav", &wav).map_err(|e| format!("write wav: {}", e))?;
    tts_play_wav("/run/tts.wav");
    Ok(format!("{{\"ok\":true,\"bytes\":{},\"played\":true,\"voice\":\"{}\"}}", wav.len(), json_escape(&who)))
}

fn extract_text_blocks(resp: &str) -> Option<String> {
    // Anthropic Messages response: {"content":[{"text":"...","type":"text"}, ...]}
    let mut out = String::new();
    let mut rest = resp;
    while let Some(i) = rest.find("\"text\":\"") {
        rest = &rest[i + 8..];
        let mut chunk = String::new();
        let mut chars = rest.chars();
        let mut consumed = 0usize;
        let mut ended = false;
        while let Some(c) = chars.next() {
            consumed += c.len_utf8();
            match c {
                '"' => { ended = true; break; }
                '\\' => {
                    if let Some(n) = chars.next() { consumed += n.len_utf8();
                        match n { 'n' => chunk.push('\n'), 't' => chunk.push('\t'), 'r' => chunk.push('\r'), '"' => chunk.push('"'), '\\' => chunk.push('\\'), '/' => chunk.push('/'), 'u' => { for _ in 0..4 { if chars.next().is_some() { consumed += 1; } } chunk.push('?'); }, o => chunk.push(o) }
                    }
                }
                c => chunk.push(c),
            }
        }
        if ended { if !out.is_empty() { out.push('\n'); } out.push_str(&chunk); rest = &rest[consumed..]; } else { break; }
    }
    if out.is_empty() { None } else { Some(out) }
}


fn astrid_session_mode() -> bool {
    let s = std::fs::read_to_string("/run/astrid-session").unwrap_or_default().trim().to_string();
    !s.is_empty() && s != "local"
}
fn astrid_run(prompt: &str) -> Result<String, String> {
    let out = Command::new("/usr/bin/vela-agent").args(["astrid", prompt]).stderr(Stdio::null()).output().map_err(|e| format!("astrid: {}", e))?;
    if !out.status.success() { return Err("astrid bridge failed".into()); }
    let s = String::from_utf8_lossy(&out.stdout);
    let i = s.find("\"reply\":\"").ok_or("no reply")?; let rest = &s[i + 9..];
    let mut r = String::new(); let mut esc = false;
    for c in rest.chars() { if esc { match c { 'n' => r.push('\n'), 't' => r.push('\t'), '"' => r.push('"'), '\\' => r.push('\\'), o => r.push(o) } esc = false; } else if c == '\\' { esc = true; } else if c == '"' { break; } else { r.push(c); } }
    Ok(r)
}

fn agent_run(prompt: &str) -> Result<String, String> {
    let out = Command::new("/usr/bin/vela-agent").args(["run", prompt]).stderr(Stdio::null()).output().map_err(|e| format!("agent: {}", e))?;
    if !out.status.success() { return Err("agent failed".into()); }
    let s = String::from_utf8_lossy(&out.stdout);
    let i = s.find("\"reply\":\"").ok_or("no reply from agent")?; let rest = &s[i + 9..];
    let mut r = String::new(); let mut esc = false;
    for c in rest.chars() { if esc { match c { 'n' => r.push('\n'), 't' => r.push('\t'), '"' => r.push('"'), '\\' => r.push('\\'), o => r.push(o) } esc = false; } else if c == '\\' { esc = true; } else if c == '"' { break; } else { r.push(c); } }
    Ok(r)
}

fn t3_ask(prompt: &str) -> Result<String, String> {
    let c = cloud_conf().ok_or_else(|| "cloud not configured (/etc/vela/cloud.conf)".to_string())?;
    let (ep, key) = (c.endpoint, c.api_key);
    let model = ACTIVE_MODEL.lock().ok().and_then(|g| g.clone()).unwrap_or(c.model.clone());
    let body = format!("{{\"model\":\"{}\",\"max_tokens\":256,\"system\":\"You are Astrid, a concise on-phone assistant living on this phone. Reply briefly.\",\"messages\":[{{\"role\":\"user\",\"content\":\"{}\"}}]}}", json_escape(&model), json_escape(prompt));
    std::fs::write("/run/cloud_req.json", body).map_err(|e| format!("write req: {}", e))?;
    let out = Command::new("/bin/busybox").args(["wget", "-q", "-T", "40", "-O", "-",
        "--header", "content-type: application/json",
        "--header", "anthropic-version: 2023-06-01",
        "--header", &format!("x-api-key: {}", key),
        "--post-file", "/run/cloud_req.json", &ep])
        .stderr(Stdio::null()).output().map_err(|e| format!("wget: {}", e))?;
    if !out.status.success() { return Err("cloud request failed".into()); }
    let body = String::from_utf8_lossy(&out.stdout);
    if let Some(i) = body.find("\"type\":\"error\"") { let _ = i; return Err(format!("cloud error: {}", body.chars().take(160).collect::<String>())); }
    extract_text_blocks(&body).ok_or_else(|| "no text block in cloud response".to_string())
}
