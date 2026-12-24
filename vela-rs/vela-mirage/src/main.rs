// vela-mirage: Cactus Mirage 22MB vision model via libcactus.so (musl aarch64).
use std::ffi::CString;
use std::os::raw::c_char;

extern "C" {
    fn cactus_load(data: *const u8, len: u64) -> i32;
    fn cactus_models() -> i32;
    fn cactus_last_error() -> *const c_char;
    fn cactus_set_threads(n: i32);
    fn cactus_describe(rgb: *const u8, w: i32, h: i32, options: *const c_char, language: *const c_char, keywords: *const c_char, out: *mut u8, out_len: i32) -> i32;
}
fn last_err() -> String { unsafe { let p = cactus_last_error(); if p.is_null() { "unknown".into() } else { std::ffi::CStr::from_ptr(p).to_string_lossy().to_string() } } }
fn read_bmp_rgb(path: &str) -> Result<(Vec<u8>, i32, i32), String> {
    let d = std::fs::read(path).map_err(|e| e.to_string())?;
    if d.len() < 54 || &d[..2] != b"BM" { return Err("not a bmp".into()); }
    let off = u32::from_le_bytes([d[10], d[11], d[12], d[13]]) as usize;
    let w = i32::from_le_bytes([d[18], d[19], d[20], d[21]]);
    let h = i32::from_le_bytes([d[22], d[23], d[24], d[25]]);
    let bpp = u16::from_le_bytes([d[28], d[29]]);
    if bpp != 24 || w <= 0 || h == 0 { return Err(format!("unsupported bmp {}x{} bpp{}", w, h, bpp)); }
    let flip = h > 0; let hh = h.abs(); let row = (w as usize * 3 + 3) & !3;
    let mut rgb = vec![0u8; (w * hh * 3) as usize];
    for y in 0..hh { let sy = if flip { hh - 1 - y } else { y }; let src = off + sy as usize * row; let dst = y as usize * w as usize * 3;
        for x in 0..w as usize { let i = src + x * 3; if i + 2 >= d.len() { continue; } rgb[dst + x * 3] = d[i + 2]; rgb[dst + x * 3 + 1] = d[i + 1]; rgb[dst + x * 3 + 2] = d[i]; } }
    Ok((rgb, w, hh))
}
/// vela-mirage serve <weights> <options> [threads]: keeps the model loaded. Each picture arrives on stdin as width and height (u32 each) then RGB bytes; one JSON line goes back.
fn serve(weights: &str, opts: &str, threads: i32) -> Result<(), String> {
    use std::io::{Read, Write};
    let data = std::fs::read(weights).map_err(|e| e.to_string())?; unsafe { cactus_set_threads(threads); if cactus_load(data.as_ptr(), data.len() as u64) < 0 { return Err(last_err()); } }
    let (o, l, k) = (CString::new(opts).map_err(|e| e.to_string())?, CString::new("en").unwrap(), CString::new("").unwrap()); let mut out = vec![0u8; 256 * 1024]; let (mut i, mut w) = (std::io::stdin().lock(), std::io::stdout().lock());
    loop {
        let mut h = [0u8; 8]; if i.read_exact(&mut h).is_err() { return Ok(()); } let n = |b: usize| u32::from_le_bytes([h[b], h[b + 1], h[b + 2], h[b + 3]]); let (a, b) = (n(0), n(4)); if a == 0 || b == 0 || a > 4096 || b > 4096 { return Err("bad size".into()); }
        let mut rgb = vec![0u8; (a * b * 3) as usize]; if i.read_exact(&mut rgb).is_err() { return Ok(()); } let t = std::time::Instant::now();
        let rc = unsafe { cactus_describe(rgb.as_ptr(), a as i32, b as i32, o.as_ptr(), l.as_ptr(), k.as_ptr(), out.as_mut_ptr(), out.len() as i32) };
        let txt = if rc < 0 { "{\"objects\":[]}".into() } else { String::from_utf8_lossy(&out[..out.iter().position(|&b| b == 0).unwrap_or(out.len())]).replace('\n', " ") };
        writeln!(w, "{{\"ok\":{},\"infer_ms\":{},\"result\":{}}}", rc >= 0, t.elapsed().as_millis(), txt).and_then(|_| w.flush()).map_err(|e| e.to_string())?;
    }
}
fn main() {
    eprintln!("[mirage] start");
    let args: Vec<String> = std::env::args().collect();
    if args.get(1).map(|a| a == "serve").unwrap_or(false) { let a = |i: usize, d: &str| args.get(i).cloned().unwrap_or_else(|| d.into()); if let Err(e) = serve(&a(2, "/var/vela/models/mirage.cact"), &a(3, "{}"), a(4, "4").parse().unwrap_or(4)) { eprintln!("mirage: {}", e); std::process::exit(1); } return; }
    let img = args.get(1).cloned().unwrap_or_default();
    let weights = args.get(2).cloned().unwrap_or_else(|| "/var/vela/models/mirage.cact".into());
    let opts = args.get(3).cloned().unwrap_or_else(|| "{}".into());
    if img.is_empty() { println!("{{\"ok\":false,\"error\":\"usage: vela-mirage image.bmp [mirage.cact] [options-json]\"}}"); std::process::exit(2); }
    let (rgb, w, h) = match read_bmp_rgb(&img) { Ok(x) => x, Err(e) => { println!("{{\"ok\":false,\"error\":\"{}\"}}", e.replace('"', "'")); std::process::exit(1); } };
    let wdata = match std::fs::read(&weights) { Ok(x) => x, Err(e) => { println!("{{\"ok\":false,\"error\":\"weights: {}\"}}", e); std::process::exit(1); } };
    eprintln!("[mirage] files read rgb {}x{} weights {}", w, h, wdata.len());
    let t0 = std::time::Instant::now();
    unsafe { cactus_set_threads(8); }
    let rc = unsafe { cactus_load(wdata.as_ptr(), wdata.len() as u64) };
    if rc < 0 { println!("{{\"ok\":false,\"error\":\"load: {}\"}}", last_err().replace('"', "'")); std::process::exit(1); }
    eprintln!("[mirage] loaded rc={}", rc);
    let models = unsafe { cactus_models() };
    let t_load = t0.elapsed().as_millis();
    let c_opts = CString::new(opts.clone()).unwrap(); let c_lang = CString::new("en").unwrap(); let c_kw = CString::new("").unwrap();
    let mut out = vec![0u8; 4 * 1024 * 1024];
    let t1 = std::time::Instant::now();
    let rc = unsafe { cactus_describe(rgb.as_ptr(), w, h, c_opts.as_ptr(), c_lang.as_ptr(), c_kw.as_ptr(), out.as_mut_ptr(), out.len() as i32) };
    let infer_ms = t1.elapsed().as_millis();
    if rc < 0 { println!("{{\"ok\":false,\"error\":\"describe: {}\",\"load_ms\":{}}}", last_err().replace('"', "'"), t_load); std::process::exit(1); }
    let end = out.iter().position(|&b| b == 0).unwrap_or(out.len());
    let txt = String::from_utf8_lossy(&out[..end]).to_string();
    println!("{{\"ok\":true,\"models\":{},\"load_ms\":{},\"infer_ms\":{},\"result\":{}}}", models, t_load, infer_ms, txt);
}
