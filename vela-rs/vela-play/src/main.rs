// vela-play: YouTube/URL ASCII video player. Streams URL through ffmpeg -> ASCII frames + audio to aplay.
use std::fs;
use std::io::Read;
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

const COLS: usize = 72; const ROWS: usize = 30;
const CH: &[u8] = b" .:-=+*#%@";

fn log(m: &str) { let _ = std::fs::OpenOptions::new().create(true).append(true).open("/run/vela-play.log").map(|mut f| { use std::io::Write; let _ = writeln!(f, "{}", m); }); }

fn main() {
    let _ = fs::remove_file("/run/vela-play-stop");
    let cfg = fs::read_to_string("/run/vela-play.json").unwrap_or_default();
    let url = field(&cfg, "url"); let title = field(&cfg, "title");
    if url.is_empty() { eprintln!("vela-play: no url"); std::process::exit(1); }
    log(&format!("play title='{}' url={}...", title, url.chars().take(60).collect::<String>()));
    let _ = fs::write("/run/vela-play-active", format!("{}", title));
    let _ = fs::write("/run/vela-frame.txt", "");
    let _ = fs::write("/run/vela-play-status", "downloading");
    let media = "/run/vela-media.tmp";
    let src_path = if url.starts_with('/') { url.clone() } else {
        let dl = Command::new("/bin/busybox").args(["wget", "-q", "-T", "120", "-O", media, &url]).status();
        match dl { Ok(st) if st.success() => media.to_string(), _ => { log("download failed"); cleanup(); return; } }
    };
    let _ = fs::write("/run/vela-play-status", "playing");
    // audio pipeline (from local media file)
    let audio_cmd = format!("/usr/bin/ffmpeg -loglevel quiet -i '{}' -vn -f s16le -ar 16000 -ac 1 pipe:1 | /usr/bin/aplay -q -D hw:1,1", src_path);
    let _audio = Command::new("/bin/sh").args(["-c", &audio_cmd]).stdout(Stdio::null()).stderr(Stdio::null()).spawn();
    // video pipeline: 12 fps raw gray frames (72x30) from local media file
    let vf = format!("fps={},scale={}:{},format=gray", 12, COLS, ROWS);
    let video_cmd = format!("/usr/bin/ffmpeg -loglevel quiet -i '{}' -an -vf '{}' -f rawvideo pipe:1", src_path, vf);
    let mut child = match Command::new("/bin/sh").args(["-c", &video_cmd]).stdout(Stdio::piped()).stderr(Stdio::null()).spawn() { Ok(c) => c, Err(e) => { log(&format!("spawn: {}", e)); cleanup(); return; } };
    let mut out = child.stdout.take().unwrap();
    let mut frame = vec![0u8; COLS * ROWS];
    let mut nframes: u64 = 0; let mut last_write = Instant::now() - Duration::from_secs(5);
    let mut last_audio_restart = Instant::now();
    loop {
        if fs::metadata("/run/vela-play-stop").is_ok() { log("stop requested"); break; }
        match out.read_exact(&mut frame) {
            Ok(()) => {
                nframes += 1;
                // pace to ~12fps (sleep the remainder instead of dropping frames)
                let el = last_write.elapsed();
                if nframes > 1 && el < Duration::from_millis(72) { std::thread::sleep(Duration::from_millis(72) - el); }
                let mut s = String::with_capacity((COLS + 1) * ROWS + 64);
                for r in 0..ROWS {
                    for c in 0..COLS {
                        let v = frame[r * COLS + c] as usize * (CH.len() - 1) / 255;
                        s.push(CH[v] as char);
                    }
                    s.push('\n');
                }
                let tmp = "/run/vela-frame.tmp";
                if fs::write(tmp, s.as_bytes()).is_ok() { let _ = fs::rename(tmp, "/run/vela-frame.txt"); }
                last_write = Instant::now();
                let _ = last_audio_restart;
            }
            Err(_) => { log(&format!("stream ended after {} frames", nframes)); break; }
        }
    }
    let _ = child.kill(); let _ = child.wait();
    let _ = Command::new("/bin/sh").args(["-c", "killall ffmpeg wget aplay 2>/dev/null"]).status();
    cleanup();
    log("done");
}
fn cleanup() { let _ = fs::remove_file("/run/vela-frame.txt"); let _ = fs::remove_file("/run/vela-media.tmp"); let _ = fs::remove_file("/run/vela-play-status"); let _ = fs::remove_file("/run/vela-play-active"); let _ = fs::remove_file("/run/vela-play.json"); let _ = fs::remove_file("/run/vela-play-stop"); }
fn field(obj: &str, key: &str) -> String {
    let pat = format!("\"{}\":\"", key);
    if let Some(i) = obj.find(&pat) { let rest = &obj[i + pat.len()..]; let mut out = String::new(); let mut esc = false; for c in rest.chars() { if esc { match c { 'n' => out.push('\n'), 't' => out.push('\t'), '"' => out.push('"'), '\\' => out.push('\\'), o => out.push(o) } esc = false; } else if c == '\\' { esc = true; } else if c == '"' { break; } else { out.push(c); } } out } else { String::new() }
}
