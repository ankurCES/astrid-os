// vela-camview: live raw camera stream -> rotated color preview cells + periodic Mirage overlay + photo capture.
use std::fs;
mod code;
mod focus;
mod track;
use std::io::{BufRead, BufReader, Read, Write};
use std::process::{Child, ChildStdout, Command, Stdio};
use std::sync::{Arc, Mutex, atomic::{AtomicBool, Ordering::SeqCst}, mpsc::{channel, sync_channel, Receiver, SyncSender}};
use std::time::{Duration, SystemTime, UNIX_EPOCH};
const PW: usize = 270; const PH: usize = 360; const GW: usize = 756; const GH: usize = 1008; // what is shown, and what is searched for codes
fn main() {
    let _ = fs::remove_file("/run/vela-view.raw"); let _ = fs::remove_file("/run/vela-view-overlay.txt"); let _ = fs::remove_file("/run/vela-view-cmd"); let _ = fs::remove_file("/run/vela-view-code");
    let scan = std::env::args().nth(1).as_deref() == Some("scan"); // look for a code instead of naming things, always with the rear camera
    let cam = fs::read_to_string("/run/vela-view-cam").unwrap_or_default(); let front = cam.trim() == "front" && !scan;
    let (W, H, FRAME, STRIDE, DEV, PIXFMT, setup): (usize, usize, usize, usize, &str, &str, &str) = if front {
        (3280, 2464, 10131968, 4112, "/dev/video4", "pRAA", r#"media-ctl -d /dev/media0 -l '"msm_csiphy1":1 -> "msm_csid1":0 [1]' >/dev/null 2>&1; media-ctl -d /dev/media0 -l '"msm_csid1":1 -> "msm_vfe1_rdi0":0 [1]' >/dev/null 2>&1; F='[fmt:SRGGB10_1X10/3280x2464]'; for e in '"imx355 4-001a":0' '"msm_csiphy1":0' '"msm_csiphy1":1' '"msm_csid1":0' '"msm_csid1":1' '"msm_vfe1_rdi0":0'; do media-ctl -d /dev/media0 -V "$e $F" >/dev/null 2>&1; done"#)
    } else {
        (4032, 3024, 15240960, 5040, "/dev/video0", "pBAA", r#"media-ctl -d /dev/media0 -l '"msm_csiphy0":1 -> "msm_csid0":0 [1]' >/dev/null 2>&1; media-ctl -d /dev/media0 -l '"msm_csid0":1 -> "msm_vfe0_rdi0":0 [1]' >/dev/null 2>&1; F='[fmt:SBGGR10_1X10/4032x3024]'; for e in '"imx363 3-001a":0' '"msm_csiphy0":0' '"msm_csiphy0":1' '"msm_csid0":0' '"msm_csid0":1' '"msm_vfe0_rdi0":0'; do media-ctl -d /dev/media0 -V "$e $F" >/dev/null 2>&1; done"#)
    };
    rouse(); let _ = Command::new("/bin/sh").args(["-c", setup]).status();
    let fmtarg = format!("--set-fmt-video=width={},height={},pixelformat={}", W, H, PIXFMT);
    let sensor = subdev(if front { "imx355" } else { "imx363" });
    // The front sensor's driver speaks to it the moment it has power, before it is awake, and fails. So wake it first; opening the camera switches on the clock it needs.
    let wake = |on: &str| { let n = fs::read_to_string(format!("/sys/class/video4linux/{}/name", sensor.trim_start_matches("/dev/"))).unwrap_or_default(); let _ = fs::write(format!("/sys/bus/i2c/devices/{}/power/control", n.trim().rsplit(' ').next().unwrap_or("")), on); };
    let hold = fs::File::open(DEV); if front { wake("on"); std::thread::sleep(Duration::from_millis(30)); }
    let (mut child, mut out, mut seen) = stream(DEV, &fmtarg); let mut tries = 0;
    let mut frame = vec![0u8; FRAME];
    let mut count: u32 = 0; let (ask, answers) = if scan { reader() } else { mirage() }; let mut tr = track::Tracker::default(); let mut asked = false; let mut snap: Option<Vec<track::Pt>> = None;
    let (mut lo, mut hi) = (0.0f32, 900.0f32); let mut gain = [1.0f32; 3]; const BLACK: f32 = 64.0; // sensor black level
    let limit = if front { 2605.0 } else { 3126.0 }; let long = if scan { 1.0 } else { 2.0 }; let most = limit * 16.0 * long; let mut light = limit / 2.0; let mut pause = 0; let knobs = fs::OpenOptions::new().read(true).write(true).open(&sensor).ok();
    let set = |light: f32, quick: bool, pause: &mut i32| { let v = focus::shares(light, limit, if quick { 1.0 } else { long }, H as f32); if let Some(k) = &knobs { focus::expose(k, front, v, pause); } v }; let mut now = set(light, false, &mut pause); let mut quick = false;
    // first the light, then the lens: a search waits until the exposure is `steady`, but no longer than picture `due`
    // `then`: the light in the picture it was last focused on; `other`: that has changed
    // `spot`: what matters, in the picture as it is shown (0 to 1); the middle until a finger says otherwise. `bright`: the owner's correction, in half stops
    let mut lens: Option<focus::Lens> = None; let mut af = focus::Focus::default(); let mut then: Vec<f32> = vec![]; let (mut other, mut steady) = (false, false); let mut due = Some(40u32); let (mut spot, mut bright, mut told) = ((0.5f32, 0.5f32), 0i32, String::new());
    loop {
        if fs::metadata("/run/vela-view-stop").is_ok() { break; }
        if out.read_exact(&mut frame).is_err() { if count > 0 || tries > 1 { break; } tries += 1; let _ = child.lock().map(|mut c| c.wait()); (child, out, seen) = stream(DEV, &fmtarg); continue; } // a start that failed earlier leaves the camera stuck; stopping and starting again clears it
        count += 1; seen.store(true, SeqCst);
        // average colour of a cell of the sensor, n by n Bayer quads spread over it: more quads, less noise
        let area = |x0: usize, y0: usize, step: usize, n: usize| -> [f32; 3] {
            let mut q = [0u32; 4]; // top 8 bits of each packed 10-bit value: 4 pixels sit in 5 bytes, high bytes first
            for a in 0..n { let y = (y0 + a * step / n).min(H - 2) & !1; for b in 0..n { let x = (x0 + b * step / n).min(W - 2) & !1; let (o, k) = (y * STRIDE + x / 4 * 5, x % 4);
                q[0] += frame[o + k] as u32; q[1] += frame[o + k + 1] as u32; q[2] += frame[o + STRIDE + k] as u32; q[3] += frame[o + STRIDE + k + 1] as u32; } }
            let k = 4.0 / (n * n) as f32; let v = |i: usize| q[i] as f32 * k - BLACK; let g = (v(1) + v(2)) * 0.5;
            if front { [v(0), g, v(3)] } else { [v(3), g, v(0)] } // RGGB front, BGGR rear
        };
        if count % 4 == 1 {
            let mut vals: Vec<f32> = Vec::new(); let mut sum = [1.0f32; 3]; let mut clipped = 0; let (mut all, mut weight) = (0.0f32, 0.0f32); let on = sensor_at(spot, front);
            for i in 0..36 { for j in 0..48 { let c = area(j * W / 48, i * H / 36, 24, 4); let l = (c[0] + c[1] + c[2]) / 3.0; let w = if (j as f32 / 48.0 - on.0).abs() < 0.15 && (i as f32 / 36.0 - on.1).abs() < 0.2 { 6.0 } else { 1.0 }; all += l * w; weight += w; vals.push(l); if c[1] > 900.0 { clipped += 1; } for k in 0..3 { sum[k] += c[k].max(0.0); } } }
            let mean = all / weight / 2f32.powf(bright as f32 / 2.0); // mostly what matters
            // exposure: aim for a mid-grey average, less when a tenth of the picture is burnt out
            let n = pattern(&vals); if af.busy() || then.is_empty() { then = n; other = false; } else { other = apart(&n, &then) > 0.5; } // measured: 0.34 at most when only the light is changed, 0.86 for another view
            vals.sort_by(|a, b| a.total_cmp(b)); let (l, h) = (vals[vals.len() / 50], vals[vals.len() * 49 / 50]);
            let want = if scan { next_exposure(light, glow(h, clipped * 50 > vals.len()), false, most) } else { next_exposure(light, mean, clipped * 10 > vals.len() && bright <= 0, most) };
            steady = want == light; if !steady && !af.seeking() { light = want; now = set(light, false, &mut pause); af.relit(); } // not during a search, or the two confuse each other
            // white balance (grey world) and contrast, eased so the picture does not jump
            let ease = if count == 1 { 1.0 } else { 0.35 };
            for (k, g) in [(0, sum[1] / sum[0]), (2, sum[1] / sum[2])] { gain[k] += (g.clamp(0.5, 3.0) - gain[k]) * ease; }
            lo += (l - lo) * ease; hi += (h.max(l + 90.0) - hi) * ease; // never stretch a dark frame into pure noise
        }
        // the lens: woken with the first picture, sent looking once the light is about right, and then only when something else is in view
        if !front { if count == 1 { lens = focus::Lens::new(); if lens.is_none() { eprintln!("camview: the lens does not answer, focus stays where it is"); } } if count > 5 && due.is_some_and(|d| steady || count > d) { due = None; af.seek(); } if let (Some(l), None) = (&lens, due) { if let Some(to) = af.step(sharpness(&frame, STRIDE, W, H, sensor_at(spot, front)), other, steady) { l.to(to); } if quick != af.seeking() { quick = !quick; now = set(light, quick, &mut pause); } if !af.busy() && spot != (0.5, 0.5) && af.changed() { spot = (0.5, 0.5); } } }
        if af.seeking() && count % 3 != 0 { continue; } // the search is quicker when not every picture is drawn
        let tone = |c: [f32; 3]| -> [u8; 3] { [0, 1, 2].map(|k| (((c[k] * gain[k] - lo) / (hi - lo).max(1.0)).clamp(0.0, 1.0).powf(0.7) * 255.0) as u8) };
        // both sensors lie on their side, with the top of the picture at their left edge. The front one is shown as in a mirror, but photographs as others see you
        let upright = |x: usize, y: usize, w: usize, h: usize, n: usize, mirror: bool| area(y * W / h, if mirror { x } else { w - 1 - x } * H / w, W / h, n);
        let mut prev = vec![0u8; PW * PH * 3];
        std::thread::scope(|t| for (n, part) in prev.chunks_mut(PW * 3 * PH / 4).enumerate() { let (tone, upright) = (&tone, &upright); t.spawn(move || for (i, p) in part.chunks_exact_mut(3).enumerate() { p.copy_from_slice(&tone(upright(i % PW, i / PW + n * PH / 4, PW, PH, 4, front))); }); });
        let _ = fs::write("/run/vela-view.tmp", &prev); let _ = fs::rename("/run/vela-view.tmp", "/run/vela-view.raw");
        let line = if front { 12.75e-6 } else { 17.36e-6 }; let info = format!("ISO {}|1/{}|{}|{:.3} {:.3}|{}", ((now.1 * 50.0) / 10.0).round() as i32 * 10, (1.0 / (now.0.max(1) as f32 * line)).round(), bright, spot.0, spot.1, if lens.is_none() { "fixed" } else if af.seeking() || due.is_some() { "seek" } else { "ok" }); if info != told { let _ = fs::write("/run/vela-view-info", &info); told = info; }
        // commands: shoot / stop / focus X Y / bright +1
        if let Ok(cmd) = fs::read_to_string("/run/vela-view-cmd") {
            let _ = fs::remove_file("/run/vela-view-cmd");
            if cmd.trim() == "stop" { break; }
            let w: Vec<&str> = cmd.split_whitespace().collect(); let n = |i: usize| w.get(i).and_then(|v| v.parse::<f32>().ok()).unwrap_or(0.0);
            if w.first() == Some(&"focus") { spot = (n(1).clamp(0.08, 0.92), n(2).clamp(0.08, 0.92)); steady = false; due = Some(count + 14); } if w.first() == Some(&"bright") { bright = (bright + n(1) as i32).clamp(-4, 4); }
            if cmd.trim() == "shoot" {
                let ts = SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0);
                let photo = bmp(960, 1280, |x, y| tone(upright(x, y, 960, 1280, 2, false)));
                let p = format!("/var/vela/Pictures/photo-{}.bmp", ts); let ok = fs::write(&p, &photo).is_ok();
                let _ = fs::write("/run/vela-view-toast", if ok { format!("photo saved {}", p) } else { "failed".into() });
            }
        }
        if scan {
            while let Ok(txt) = answers.try_recv() { asked = false; if !txt.is_empty() { let _ = fs::write("/run/vela-view-code.tmp", &txt); let _ = fs::rename("/run/vela-view-code.tmp", "/run/vela-view-code"); } }
            if !asked { // by turns the whole picture, and its middle in full detail for a small or distant code
                let (x0, y0, step, n) = if count % 2 == 0 { (0, 0, W / GH, 2) } else { (W / 4, H / 4, W / GH / 2, 1) }; let mut g = vec![0u8; GW * GH];
                std::thread::scope(|t| for (k, part) in g.chunks_mut(GW * GH / 4).enumerate() { let area = &area; t.spawn(move || for (i, p) in part.iter_mut().enumerate() { let c = area(x0 + (i / GW + k * GH / 4) * step, y0 + (GW - 1 - i % GW) * step, step, n); *p = (((c[0] + c[1] + c[2]) / 2880.0).clamp(0.0, 1.0).sqrt() * 255.0) as u8; }); });
                asked = ask.try_send(g).is_ok();
            }
            continue;
        }
        // follow what is in view on every picture; Mirage names it about once a second, from its own process
        let grey: Vec<u8> = prev.chunks_exact(3).map(|c| ((c[0] as u32 * 3 + c[1] as u32 * 6 + c[2] as u32) / 10) as u8).collect(); let grey = calm(&grey); tr.step(grey);
        while let Ok(txt) = answers.try_recv() { asked = false; if let (Some(then), true) = (snap.take(), txt.contains("\"ok\":true")) { tr.found(objects(&txt), &then); } }
        if count > 2 && !asked { let mut m = Vec::with_capacity(8 + 240 * 320 * 3); m.extend(240u32.to_le_bytes()); m.extend(320u32.to_le_bytes()); for y in 0..320 { for x in 0..240 { m.extend(tone(upright(x, y, 240, 320, 3, front))); } } asked = ask.try_send(m).is_ok(); if asked { snap = Some(tr.points.clone()); } }
        let _ = fs::write("/run/vela-view-overlay.tmp", tr.show()); let _ = fs::rename("/run/vela-view-overlay.tmp", "/run/vela-view-overlay.txt");
    }
    if let Ok(mut c) = child.lock() { let _ = c.kill(); let _ = c.wait(); } drop(hold); if front { wake("auto"); } // or it would stay on
    let _ = fs::remove_file("/run/vela-view.raw"); let _ = fs::remove_file("/run/vela-view-overlay.txt"); let _ = fs::remove_file("/run/vela-view-toast"); let _ = fs::remove_file("/run/vela-view-cmd"); let _ = fs::remove_file("/run/vela-view-code"); let _ = fs::remove_file("/run/vela-view-info");
}
/// How the light is spread over the picture, on a scale on which a longer exposure changes nothing: each cell against the middle one.
fn pattern(cells: &[f32]) -> Vec<f32> { let l: Vec<f32> = cells.iter().map(|v| (v.max(0.0) + 8.0).ln()).collect(); let mut s = l.clone(); s.sort_by(|a, b| a.total_cmp(b)); l.iter().map(|v| v - s[s.len() / 2]).collect() }
fn apart(a: &[f32], b: &[f32]) -> f32 { a.iter().zip(b).map(|(a, b)| (a - b).abs()).sum::<f32>() / a.len().max(1) as f32 }
/// A place in the shown picture, on the sensor, which lies on its side. The front picture is shown as in a mirror.
fn sensor_at((x, y): (f32, f32), front: bool) -> (f32, f32) { (y, if front { x } else { 1.0 - x }) }
/// How much detail there is around a place, whatever the light: differences between neighbouring pairs of green pixels, against the brightness.
/// Each is multiplied by the same one two rows down: real detail is in both, while noise differs and cancels out. Otherwise the dark looks sharp.
fn sharpness(f: &[u8], stride: usize, w: usize, h: usize, at: (f32, f32)) -> f32 {
    let (bw, bh) = (w / 6, h / 5); let x0 = ((at.0 * w as f32) as usize).saturating_sub(bw / 2).min(w - bw - 8) / 4 * 5; let y0 = ((at.1 * h as f32) as usize).saturating_sub(bh / 2).min(h - bh - 2) & !1; let (mut d, mut s, mut n) = (0i64, 0u64, 0u64);
    for y in (y0..y0 + bh).step_by(4) { let row = |y: usize| &f[y * stride + x0..y * stride + x0 + bw / 4 * 5 + 5]; let (r, q) = (row(y), row(y + 2)); for i in 0..bw / 4 { let g = |r: &[u8], k: usize| r[k * 5 + 1] as i64 + r[k * 5 + 3] as i64; let (a, b) = (g(r, i), g(r, i + 1)); d += (a - b) * (g(q, i) - g(q, i + 1)); s += (a.max(33) - 32) as u64; n += 1; } }
    let mean = (s as f32 / n as f32).max(1.0); d.max(0) as f32 / n as f32 / (mean * mean)
}
/// While the phone starts, a sensor can misread its own name, and its driver then gives up until the next restart (field test, 2026-12-23).
/// The camera waits for all its sensors, so without one of them neither side gives a picture. Asking again is enough.
fn rouse() { for (name, at) in [("imx363", "3-001a"), ("imx355", "4-001a")] { for _ in 0..5 { if fs::metadata(format!("/sys/bus/i2c/devices/{}/driver", at)).is_ok() { break; } let _ = fs::write(format!("/sys/bus/i2c/drivers/{}/bind", name), at); std::thread::sleep(Duration::from_millis(300)); } } }
/// Starts the camera. If no picture has come after 3 seconds it is stopped, so the reader is not left waiting for ever.
fn stream(dev: &str, fmt: &str) -> (Arc<Mutex<Child>>, ChildStdout, Arc<AtomicBool>) {
    let mut c = match Command::new("/usr/bin/v4l2-ctl").args(["-d", dev, fmt, "--stream-mmap", "--stream-to=-"]).stdout(Stdio::piped()).stderr(Stdio::null()).spawn() { Ok(c) => c, Err(_) => { eprintln!("camview: spawn failed"); std::process::exit(1); } };
    let out = c.stdout.take().unwrap(); let (c, seen) = (Arc::new(Mutex::new(c)), Arc::new(AtomicBool::new(false))); let (k, s) = (c.clone(), seen.clone()); std::thread::spawn(move || { std::thread::sleep(Duration::from_secs(3)); if !s.load(SeqCst) { if let Ok(mut c) = k.lock() { let _ = c.kill(); } } }); (c, out, seen)
}
/// Looks for a code in its own thread, so the picture stays smooth. An empty answer means there was none.
fn reader() -> (SyncSender<Vec<u8>>, Receiver<String>) { let (ask, jobs) = sync_channel::<Vec<u8>>(1); let (tx, answers) = channel(); std::thread::spawn(move || for g in jobs { if tx.send(code::read(&g, GW, GH).unwrap_or_default()).is_err() { return; } }); (ask, answers) }
/// Mirage in its own process with the model kept loaded: pictures go in, one line comes back for each. Started again if it dies; it ends when this program does.
fn mirage() -> (SyncSender<Vec<u8>>, Receiver<String>) {
    let (ask, jobs) = sync_channel::<Vec<u8>>(1); let (tx, answers) = channel();
    std::thread::spawn(move || for _ in 0..5 {
        // two threads, for the two fast cores: more is slower on this phone
        let Ok(mut c) = Command::new("/usr/bin/vela-mirage").args(["serve", "/var/vela/models/mirage.cact", r#"{"sections":["objects"],"fields":["bbox","score"],"max_objects":4}"#, "2"]).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null()).spawn() else { return };
        let (mut i, mut o) = (c.stdin.take().unwrap(), BufReader::new(c.stdout.take().unwrap()));
        loop { let Ok(job) = jobs.recv() else { return }; let mut l = String::new(); let ok = i.write_all(&job).and_then(|_| i.flush()).is_ok() && matches!(o.read_line(&mut l), Ok(n) if n > 0); if tx.send(l).is_err() { return; } if !ok { break; } }
        let _ = c.kill(); let _ = c.wait(); std::thread::sleep(Duration::from_secs(2));
    });
    (ask, answers)
}
/// A light blur, so sensor noise is not mistaken for detail.
fn calm(g: &[u8]) -> Vec<u8> { let mut o = g.to_vec(); for y in 1..PH - 1 { for x in 1..PW - 1 { let i = y * PW + x; let s = |k: usize| g[k] as u32; o[i] = ((s(i) * 4 + s(i - 1) + s(i + 1) + s(i - PW) + s(i + PW)) / 8) as u8; } } o }
/// The control device of a sensor, found by name because the numbers change between boots.
fn subdev(name: &str) -> String { fs::read_dir("/sys/class/video4linux").into_iter().flatten().flatten().find(|e| fs::read_to_string(e.path().join("name")).map(|n| n.starts_with(name)).unwrap_or(false)).map(|e| format!("/dev/{}", e.file_name().to_string_lossy())).unwrap_or_default() }
/// Light gathered = exposure lines times gain, `most` at the most. focus::shares says how it is made up.
fn next_exposure(now: f32, mean: f32, burnt: bool, most: f32) -> f32 {
    let target = if burnt { 130.0 } else { 220.0 }; let step = (target / mean.max(4.0)).clamp(0.4, 3.0);
    if (0.85..1.18).contains(&step) { now } else { (now * step.powf(0.8)).clamp(8.0, most) }
}
/// A code often glows on a screen in a dark room, so while scanning the brightest parts are measured, not the average: they should come out light, but not burnt.
fn glow(brightest: f32, burnt: bool) -> f32 { if burnt { 600.0 } else { brightest * 0.31 } }
#[test]
fn another_light_is_not_another_view() {
    let view = |k: f32, seed: f32| -> Vec<f32> { (0..1728).map(|i| ((60.0 + 55.0 * (i as f32 * seed).sin()) * k).min(959.0)).collect() }; let a = pattern(&view(1.0, 0.7));
    assert!(apart(&pattern(&view(2.0, 0.7)), &a) < 0.2 && apart(&pattern(&view(9.0, 0.7)), &a) < 0.35 && apart(&pattern(&view(1.0, 0.31)), &a) > 0.5);
}
#[test]
fn noise_is_not_detail() {
    // a dim picture of stripes, sharp and blurred, and nothing but noise: only real detail may count
    let (w, h, stride) = (480usize, 400usize, 600usize); let mut n = 7u32; let mut shot = |f: &dyn Fn(usize) -> f32| -> f32 { let v: Vec<u8> = (0..stride * h).map(|i| { n = n.wrapping_mul(1103515245).wrapping_add(12345); let x = i % stride; (24.0 + f(x / 5 * 4 + x % 5) + ((n >> 16) % 13) as f32 - 6.0) as u8 }).collect(); sharpness(&v, stride, w, h, (0.5, 0.5)) };
    let stripes = |soft: f32| move |x: usize| ((x as f32 / 5.0).sin() / soft).clamp(-1.0, 1.0) * 14.0; let (none, sharp, soft) = (shot(&|_| 0.0), shot(&stripes(0.2)), shot(&|x| (x as f32 / 40.0).sin() * 14.0)); assert!(sharp > 10.0 * none.max(0.003) && sharp > 4.0 * soft, "noise {} sharp {} soft {}", none, sharp, soft);
}
fn bmp(w: usize, h: usize, at: impl Fn(usize, usize) -> [u8; 3]) -> Vec<u8> {
    let row = (w * 3 + 3) & !3; let size = 54 + row * h; let mut b = Vec::with_capacity(size);
    b.extend_from_slice(b"BM"); b.extend_from_slice(&(size as u32).to_le_bytes()); b.extend_from_slice(&[0; 4]); b.extend_from_slice(&54u32.to_le_bytes()); b.extend_from_slice(&40u32.to_le_bytes());
    b.extend_from_slice(&(w as i32).to_le_bytes()); b.extend_from_slice(&(h as i32).to_le_bytes()); b.extend_from_slice(&1u16.to_le_bytes()); b.extend_from_slice(&24u16.to_le_bytes()); b.extend_from_slice(&[0; 24]);
    for y in (0..h).rev() { for x in 0..w { let [r, g, bl] = at(x, y); b.extend_from_slice(&[bl, g, r]); } b.resize(b.len() + row - w * 3, 0); } b
}
/// The named boxes in an answer, in preview pixels. The model gives [x, y, width, height] in thousandths.
fn objects(txt: &str) -> Vec<track::Seen> {
    let Some(i) = txt.find("\"objects\":[") else { return vec![] };
    txt[i..].split("\"name\":\"").skip(1).filter_map(|o| { let name = o.split('"').next()?.trim().to_string(); let after = |k: &str| o.split(k).nth(1);
        let b: Vec<f32> = after("\"bbox\":[")?.split(']').next()?.split(',').filter_map(|v| v.trim().parse().ok()).collect(); let score = after("\"score\":").and_then(|v| v.split(|c: char| !c.is_ascii_digit() && c != '.').next()?.parse().ok()).unwrap_or(0.0);
        let (kx, ky) = (PW as f32 / 1000.0, PH as f32 / 1000.0); (b.len() == 4 && b.iter().all(|v| v.is_finite()) && b[2] > 0.0 && b[3] > 0.0 && !name.is_empty()).then(|| track::Seen { name, score, b: [b[0] * kx, b[1] * ky, b[2] * kx, b[3] * ky] }) }).take(4).collect()
}
#[test]
fn exposure_settles() {
    // a scene whose brightness follows the light gathered: from far too dark and far too bright it must settle, not swing
    for (start, k) in [(1563.0f32, 0.02f32), (1563.0, 2.0), (50000.0, 0.3)] { let mut l = start; for _ in 0..40 { l = next_exposure(l, (l * k).min(959.0), l * k > 959.0, 50016.0); } let m = l * k; assert!((150.0..300.0).contains(&m), "{} settles at {}", k, m); assert_eq!(l, next_exposure(l, m, false, 50016.0)); }
    // a glowing code in a dark room starts far too bright, and one on dim paper too dark: both must be readable within eight looks, and stay so
    for (start, k) in [(1563.0f32, 5.0f32), (50000.0, 0.3), (1563.0, 0.05)] { let mut l = start; for i in 0..40 { let h = (l * k).min(959.0); if i >= 8 { assert!((580.0..880.0).contains(&h), "{} is at {} after {} looks", k, h, i); } l = next_exposure(l, glow(h, h > 900.0), false, 50016.0); } }
    let b = bmp(3, 2, |x, y| [x as u8, y as u8, 9]); assert_eq!((b.len(), b[54], b[55], b[56]), (54 + 24, 9, 1, 0));
}
