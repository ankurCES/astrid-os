// VELA T1 voice pipeline: mixer setup -> arecord -> energy VAD -> downsample -> whisper STT -> ai-runtimed ask -> TTS speak
use std::io::{BufRead, BufReader, Read, Write};
use std::os::unix::net::UnixStream;
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};
use std::sync::{Arc, Mutex};
use std::sync::atomic::{AtomicBool, Ordering};

const SOCK: &str = "/run/ai-runtimed.sock";
const WHISPER_BIN: &str = "/usr/bin/whisper-mini";
const WHISPER_MODEL: &str = "/models/ggml-tiny.en-q5_1.bin";
fn fs_metadata(p: &str) -> Option<std::fs::Metadata> { std::fs::metadata(p).ok() }

fn amix(name: &str, val: &str) {
    // run through the shell with the same quoting used in manual tests; some control
    // names were not being applied when passed as a raw argv element
    let c = format!("amixer -D hw:1 cset name='{}' {} >/dev/null 2>&1", name, val);
    let _ = Command::new("/bin/sh").args(["-c", &c]).status();
}

fn setup_mixer() {
    // capture: rt5514 DMIC array -> Primary TDM0 -> MultiMedia1 capture
    for (n, v) in [
        ("Sto1 ADC MIXL DMIC Switch", "on"), ("Sto1 ADC MIXR DMIC Switch", "on"),
        ("Stereo1 DMIC Mux", "DMIC1"),
        // NOTE: FE routes are exclusive; capture uses MultiMedia1 -> PRIMARY_TDM_TX_0, playback uses MultiMedia2
        ("MultiMedia1 Mixer PRIMARY_TDM_TX_0", "on"),
        ("ADC1 Capture Volume", "45"), ("ADC2 Capture Volume", "45"),
    ] { amix(n, v); }
    // playback: MultiMedia1 -> Secondary TDM0 -> CS35L36 speaker amps
    for (n, v) in [
        ("INT0_MI2S_RX Audio Mixer MultiMedia2", "0"),
        ("SEC_TDM_RX_0 Audio Mixer MultiMedia2", "on"),
        ("Top Analog PCM Volume", "17"), ("Bottom Analog PCM Volume", "17"),
        ("Top Amp Gain Zero-Cross Switch", "on"), ("Bottom Amp Gain Zero-Cross Switch", "on"),
        ("Top PDM LDM Enter Ramp Switch", "on"), ("Bottom PDM LDM Enter Ramp Switch", "on"),
        ("Top PDM LDM Exit Ramp Switch", "on"), ("Bottom PDM LDM Exit Ramp Switch", "on"),
        ("Top LDM Select Switch", "on"), ("Bottom LDM Select Switch", "on"),
        ("Top Channel Mux", "RX1"), ("Bottom Channel Mux", "RX2"),
        ("Top Digital PCM Volume", "850"), ("Bottom Digital PCM Volume", "850"),
        ("Top AMP Enable Switch", "on"), ("Bottom AMP Enable Switch", "on"),
    ] { amix(n, v); }
}

fn wav_write(path: &str, pcm: &[i16], rate: u32) -> std::io::Result<()> {
    let data_len = (pcm.len() * 2) as u32;
    let mut out = Vec::with_capacity(44 + data_len as usize);
    out.extend_from_slice(b"RIFF"); out.extend_from_slice(&(36 + data_len).to_le_bytes());
    out.extend_from_slice(b"WAVEfmt "); out.extend_from_slice(&16u32.to_le_bytes());
    out.extend_from_slice(&1u16.to_le_bytes()); out.extend_from_slice(&1u16.to_le_bytes());
    out.extend_from_slice(&rate.to_le_bytes()); out.extend_from_slice(&(rate * 2).to_le_bytes());
    out.extend_from_slice(&2u16.to_le_bytes()); out.extend_from_slice(&16u16.to_le_bytes());
    out.extend_from_slice(b"data"); out.extend_from_slice(&data_len.to_le_bytes());
    for s in pcm { out.extend_from_slice(&s.to_le_bytes()); }
    std::fs::write(path, out)
}

// Energy VAD over 10 ms frames of 48 kHz stereo s16; returns (start_frame, end_frame)
fn vad(raw: &[u8]) -> Option<(usize, usize)> {
    let n_samples = raw.len() / 4; // stereo 16-bit
    let frame = 480; // 10 ms at 48k
    let n_frames = n_samples / frame;
    let mut rms = Vec::with_capacity(n_frames);
    for f in 0..n_frames {
        let mut acc: i64 = 0;
        for i in 0..frame {
            let off = (f * frame + i) * 4;
            let l = i16::from_le_bytes([raw[off], raw[off + 1]]) as i64;
            let r = i16::from_le_bytes([raw[off + 2], raw[off + 3]]) as i64;
            let m = (l + r) / 2;
            acc += m * m;
        }
        rms.push(((acc / frame as i64) as f64).sqrt() as i64);
    }
    let peak = rms.iter().cloned().max().unwrap_or(0);
    if peak < 500 { return None; }
    // fixed threshold well above the ambient floor (~tens); speech is hundreds..thousands
    let thr = 500i64;
    let first = rms.iter().position(|&v| v > thr)?;
    let last = rms.iter().rposition(|&v| v > thr)?;
    let s = first.saturating_sub(25);
    let mut e = (last + 30).min(n_frames.saturating_sub(1));
    if e - s < 150 { e = (s + 150).min(n_frames.saturating_sub(1)); }
    Some((s, e))
}

fn downsample_trim(raw: &[u8], s_frame: usize, e_frame: usize) -> Vec<i16> {
    let frame = 480usize;
    let start = s_frame * frame;
    let end = ((e_frame + 1) * frame).min(raw.len() / 4);
    let mut out = Vec::with_capacity((end - start) / 3 + 1);
    let mut i = start;
    while i + 2 < end {
        let mut acc: i32 = 0;
        for k in 0..3 {
            let off = (i + k) * 4;
            let l = i16::from_le_bytes([raw[off], raw[off + 1]]) as i32;
            let r = i16::from_le_bytes([raw[off + 2], raw[off + 3]]) as i32;
            acc += (l + r) / 2;
        }
        out.push((acc / 3).clamp(-32768, 32767) as i16);
        i += 3;
    }
    out
}

fn daemon_req(line: &str) -> Result<String, String> {
    let mut s = UnixStream::connect(SOCK).map_err(|e| format!("connect: {}", e))?;
    writeln!(s, "{}", line).map_err(|e| e.to_string())?;
    let mut resp = String::new();
    BufReader::new(s).read_line(&mut resp).map_err(|e| e.to_string())?;
    Ok(resp.trim().to_string())
}

fn json_unescape(s: &str) -> String {
    let mut o = String::new(); let mut it = s.chars();
    while let Some(c) = it.next() {
        if c == '\\' { match it.next() { Some('n') => o.push('\n'), Some('t') => o.push('\t'), Some('"') => o.push('"'), Some('\\') => o.push('\\'), Some(x) => o.push(x), None => break } } else { o.push(c); }
    }
    o
}
fn json_field(line: &str, key: &str) -> Option<String> {
    let pat = format!("\"{}\":\"", key);
    let i = line.find(&pat)?; let rest = &line[i + pat.len()..];
    let mut out = String::new(); let mut chars = rest.chars();
    while let Some(c) = chars.next() {
        if c == '"' { return Some(json_unescape(&out)); }
        if c == '\\' { out.push('\\'); if let Some(n) = chars.next() { out.push(n); } } else { out.push(c); }
    }
    None
}
fn json_escape(s: &str) -> String {
    let mut o = String::new();
    for c in s.chars() { match c { '"' => o.push_str("\\\""), '\\' => o.push_str("\\\\"), '\n' => o.push_str("\\n"), '\t' => o.push_str("\\t"), c if (c as u32) < 0x20 => {}, c => o.push(c) } }
    o
}

struct ActiveGuard;
impl Drop for ActiveGuard { fn drop(&mut self) { let _ = std::fs::remove_file("/run/voice.active"); let _ = std::fs::remove_file("/run/vela-stage"); let _ = std::fs::remove_file("/run/vela-live.json"); let _ = std::fs::remove_file("/run/vela-tts.start"); let _ = std::fs::remove_file("/run/vela-tts.duration"); let _ = std::fs::remove_file("/run/vela-tts.pid"); for i in 0..8 { let _ = std::fs::remove_file(format!("/run/tts_seg_{}.wav", i)); } } }
fn split_sentences(text: &str, max_len: usize) -> Vec<String> {
    let mut out: Vec<String> = Vec::new(); let mut cur = String::new();
    for part in text.split_inclusive(|c| c == '.' || c == '!' || c == '?' || c == ';' || c == '\n') {
        let p = part.trim(); if p.is_empty() { continue; }
        if !cur.is_empty() && cur.chars().count() + p.chars().count() > max_len { out.push(cur.trim().to_string()); cur.clear(); }
        if !cur.is_empty() { cur.push(' '); } cur.push_str(p);
        if cur.chars().count() >= max_len { out.push(cur.trim().to_string()); cur.clear(); }
    }
    if !cur.trim().is_empty() { out.push(cur.trim().to_string()); }
    if out.is_empty() { out.push(text.to_string()); }
    out
}
fn tts_synth_to(path: &str, text: &str) -> Option<f32> {
    let r = daemon_req(&format!("tts-gen|{}|{}", path, text)).ok()?;
    if !r.contains("\"ok\":true") { return None; }
    let bytes: usize = json_field(&r, "bytes").and_then(|b| b.parse().ok()).unwrap_or(0);
    if bytes < 500 { return None; }
    Some((bytes as f32 / 32000.0).max(0.3))
}

fn turn(secs: u32) -> i32 {
    let duplex = std::env::var("VELA_DUPLEX").is_ok();
    let _ = std::fs::write("/run/voice.active", format!("{}\n", std::process::id()));
    let _ = std::fs::write("/run/vela-stage", "recording");
    if Command::new("killall").args(["-q", "arecord"]).status().map(|s| s.success()).unwrap_or(false) { std::thread::sleep(Duration::from_millis(80)); } // the sound map gives the microphone up
    if fs_metadata("/run/mixer.ready").is_none() { setup_mixer(); }
    // streaming VAD: record from arecord stdout, start at speech, stop after 1.2 s of silence
    let mut child = match Command::new("/usr/bin/arecord")
        .args(["-D", "hw:1,0", "-f", "S16_LE", "-r", "48000", "-c", "2", "-t", "raw", "-q", "-"])
        .stdout(Stdio::piped()).stderr(Stdio::null()).spawn() { Ok(c) => c, Err(_) => { eprintln!("vela-voice: arecord spawn failed"); return 1; } };
    let mut out_pipe = child.stdout.take().unwrap();
    let frame_bytes = 480 * 4; // 10 ms stereo s16 @48k
    let mut fbuf = vec![0u8; frame_bytes];
    let mut pre: std::collections::VecDeque<Vec<u8>> = std::collections::VecDeque::new();
    let mut raw: Vec<u8> = Vec::new();
    let mut started = false; let mut quiet_frames = 0usize; let mut speech_frames = 0usize;
    // live partial transcription worker (shows transcript while still recording)
    let p_stop = Arc::new(AtomicBool::new(false)); let p_latest: Arc<Mutex<Option<Vec<i16>>>> = Arc::new(Mutex::new(None));
    let ws = p_stop.clone(); let wl = p_latest.clone();
    let partial_thread = std::thread::spawn(move || {
        loop {
            if true { break; }
            std::thread::sleep(Duration::from_millis(900));
            if ws.load(Ordering::Relaxed) { break; }
            let snap = { wl.lock().unwrap().clone() };
            if let Some(pcm) = snap { if pcm.len() >= 3200 {
                if wav_write("/run/part.wav", &pcm, 16000).is_ok() {
                    if let Ok(o) = Command::new(WHISPER_BIN).args(["-m", WHISPER_MODEL, "-f", "/run/part.wav", "-t", "4"]).stdin(Stdio::null()).stderr(Stdio::null()).output() {
                        if o.status.success() && !ws.load(Ordering::Relaxed) {
                            let pt = String::from_utf8_lossy(&o.stdout).trim().to_string();
                            if !pt.is_empty() && fs_metadata("/run/voice.active").is_some() {
                                let _ = std::fs::write("/run/vela-live.json", format!("{{\"transcript\":\"{}\",\"reply\":\"\"}}", json_escape(&pt)));
                            }
                        }
                    }
                }
            } }
        }
    });
    p_stop.store(true, Ordering::Relaxed);
    let t_start = Instant::now();
    let mut frames_seen = 0usize;
    loop {
        if t_start.elapsed().as_secs() as u32 >= secs { break; }
        let mut got = 0usize;
        while got < frame_bytes {
            match out_pipe.read(&mut fbuf[got..]) { Ok(0) => break, Ok(n) => got += n, Err(_) => break }
        }
        if got < frame_bytes { break; }
        let mut acc: i64 = 0;
        for i in 0..480 {
            let l = i16::from_le_bytes([fbuf[i*4], fbuf[i*4+1]]) as i64;
            let r = i16::from_le_bytes([fbuf[i*4+2], fbuf[i*4+3]]) as i64;
            let m = (l + r) / 2; acc += m * m;
        }
        let rms = ((acc / 480) as f64).sqrt() as i64;
        if !started {
            pre.push_back(fbuf.clone());
            if pre.len() > 20 { pre.pop_front(); }
            if rms > 400 {
                started = true;
                for f in pre.drain(..) { raw.extend_from_slice(&f); }
                speech_frames = 1; quiet_frames = 0;
                let _ = std::fs::write("/run/vela-stage", "recording");
            }
        } else {
            raw.extend_from_slice(&fbuf);
            if rms > 300 { speech_frames += 1; quiet_frames = 0; } else { quiet_frames += 1; }
            frames_seen += 1;
            if frames_seen % 18 == 0 {
                let pf = raw.len() / frame_bytes;
                if pf > 30 { if let Some((ps, pe)) = vad(&raw) { let pcm = downsample_trim(&raw, ps, pe); if pcm.len() >= 3200 { *p_latest.lock().unwrap() = Some(pcm); } } }
            }
            if quiet_frames >= 120 && speech_frames >= 40 { break; } // 1.2 s silence after >=0.4 s speech
        }
    }
    let _ = child.kill(); let _ = child.wait();
    p_stop.store(true, Ordering::Relaxed); let _ = partial_thread.join();
    let _ = std::fs::remove_file("/run/part.wav");
    if raw.is_empty() || !started { let _ = std::fs::remove_file("/run/voice.active"); let _ = std::fs::remove_file("/run/vela-stage"); println!("{{\"ok\":false,\"error\":\"no_speech\"}}"); return 0; }
    let sf = 2usize; // frames were already VAD-trimmed (prebuffer 0.2s); trim nothing more
    let ef = raw.len() / frame_bytes - 1;
    let (sf, ef) = match vad(&raw) { Some(v) => v, None => { println!("{{\"ok\":false,\"error\":\"no_speech\"}}"); return 0; } };
    let _ = std::fs::write("/run/vela-stage", "transcribing");
    let pcm = downsample_trim(&raw, sf, ef);
    if pcm.len() < 1600 { println!("{{\"ok\":false,\"error\":\"too_short\"}}"); return 0; }
    if let Err(e) = wav_write("/run/utt.wav", &pcm, 16000) { eprintln!("vela-voice: wav: {}", e); return 1; }
    let t0 = Instant::now();
    let wh = Command::new(WHISPER_BIN).args(["-m", WHISPER_MODEL, "-f", "/run/utt.wav", "-t", "8"])
        .stdin(Stdio::null()).stderr(Stdio::null()).output();
    let stt_s = t0.elapsed().as_secs_f32();
    let transcript = match wh { Ok(o) if o.status.success() => String::from_utf8_lossy(&o.stdout).trim().to_string(), _ => { println!("{{\"ok\":false,\"error\":\"stt_failed\"}}"); return 1; } };
    if transcript.is_empty() { println!("{{\"ok\":false,\"error\":\"no_transcript\"}}"); return 0; }
    let _ = std::fs::write("/run/vela-stage", "thinking");
    let _ = std::fs::write("/run/vela-live.json", format!("{{\"transcript\":\"{}\",\"reply\":\"\"}}", json_escape(&transcript)));
    let t1 = Instant::now();
    let resp = match daemon_req(&format!("ask|{}", transcript)) { Ok(r) => r, Err(e) => { println!("{{\"ok\":false,\"error\":\"{}\"}}", json_escape(&e)); return 1; } };
    let ask_s = t1.elapsed().as_secs_f32();
    let reply = json_field(&resp, "reply");
    if let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open("/run/vela-convo.log") {
        use std::io::Write;
        let _ = writeln!(f, "YOU: {}\nVELA [{}]: {}", transcript, json_field(&resp, "executor").unwrap_or_else(|| "?".into()), reply.clone().unwrap_or_default().replace('\n', " "));
    }
    let _ = std::fs::write("/run/vela-live.json", format!("{{\"transcript\":\"{}\",\"reply\":\"{}\",\"tier\":\"{}\"}}", json_escape(&transcript), json_escape(reply.as_deref().unwrap_or("")), json_field(&resp, "executor").unwrap_or_else(|| "none".into())));
    let _ = std::fs::write("/run/vela-stage", "speaking");
    let t2 = Instant::now();
    let tts = if let Some(r) = &reply {
        let clean = trim_for_tts(r, 260);
        if clean.is_empty() { "{\"ok\":false}".to_string() } else { daemon_req(&format!("tts|{}", clean)).unwrap_or_else(|e| format!("{{\"ok\":false,\"error\":\"{}\"}}", json_escape(&e))) }
    } else { "{\"ok\":false}".into() };
    let tts_s = t2.elapsed().as_secs_f32();
    println!("{{\"ok\":true,\"transcript\":\"{}\",\"stt_s\":{:.2},\"ask_s\":{:.2},\"reply\":\"{}\",\"tts\":{},\"answer_tier\":\"{}\"}}",
        json_escape(&transcript), stt_s, ask_s, json_escape(reply.as_deref().unwrap_or("")), tts, json_field(&resp, "executor").unwrap_or_else(|| "none".into()));
    let _ = std::fs::write("/run/vela-last.json", format!("{{\"transcript\":\"{}\",\"reply\":\"{}\",\"tier\":\"{}\"}}", json_escape(&transcript), json_escape(reply.as_deref().unwrap_or("")), json_field(&resp, "executor").unwrap_or_else(|| "none".into())));
    0
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    match args.get(1).map(|s| s.as_str()) {
        Some("setup-mixer") => setup_mixer(),
        Some("turn") => { let secs: u32 = args.get(2).and_then(|s| s.parse().ok()).unwrap_or(6); let _g = ActiveGuard; let code = turn(secs); drop(_g); std::process::exit(code); }
        Some("duplex") => { println!("{{\"ok\":false,\"error\":\"duplex disabled - use push-to-talk\"}}"); }
        Some("say") => { let t = args[2..].join(" "); println!("{}", daemon_req(&format!("tts|{}", t)).unwrap_or_default()); }
        _ => { eprintln!("usage: vela-voice [setup-mixer | turn [seconds] | say <text>]"); std::process::exit(2); }
    }
}

// Trim long replies to a spoken-length answer: strip markdown, keep whole sentences up to max_chars.
fn trim_for_tts(text: &str, max_chars: usize) -> String {
    let cleaned: String = text.chars().map(|c| match c { '*' => ' ', '#' => ' ', '`' => ' ', '\n' | '\r' | '\t' => ' ', c => c }).collect();
    let cleaned = cleaned.split_whitespace().collect::<Vec<_>>().join(" ");
    if cleaned.chars().count() <= max_chars { return cleaned; }
    let mut out = String::new();
    for sent in cleaned.split_inclusive(|c| c == '.' || c == '!' || c == '?') {
        if out.chars().count() + sent.chars().count() > max_chars { break; }
        out.push_str(sent);
    }
    if out.is_empty() {
        // first sentence too long: cut on a word boundary
        let mut cut = String::new();
        for w in cleaned.split(' ') { if cut.chars().count() + w.chars().count() + 1 > max_chars { break; } if !cut.is_empty() { cut.push(' '); } cut.push_str(w); }
        out = cut;
    }
    out.trim().to_string()
}
