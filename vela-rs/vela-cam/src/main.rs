// vela-cam: capture raw IMX363/IMX355 10-bit Bayer via v4l2, convert to ASCII preview + BMP.
use std::fs;
use std::process::Command;
use std::time::{SystemTime, UNIX_EPOCH};
const CH: &[u8] = b" .:-=+*#%@";

fn capture(which: &str) -> Result<(String, Vec<u8>, usize, usize, usize), String> {
    let (script, w, h) = if which == "front" {
        (r#"media-ctl -d /dev/media0 -l '"msm_csiphy1":1 -> "msm_csid1":0 [1]'; media-ctl -d /dev/media0 -l '"msm_csid1":1 -> "msm_vfe1_rdi0":0 [1]'; F='[fmt:SRGGB10_1X10/3280x2464]'; for e in '"imx355 4-001a":0' '"msm_csiphy1":0' '"msm_csiphy1":1' '"msm_csid1":0' '"msm_csid1":1' '"msm_vfe1_rdi0":0'; do media-ctl -d /dev/media0 -V "$e $F" >/dev/null 2>&1; done; timeout 20 v4l2-ctl -d /dev/video4 --set-fmt-video=width=3280,height=2464,pixelformat=pRAA --stream-mmap --stream-count=1 --stream-to=/run/cam.raw >/dev/null 2>&1; ls -l /run/cam.raw"#, 3280usize, 2464usize)
    } else {
        (r#"media-ctl -d /dev/media0 -l '"msm_csiphy0":1 -> "msm_csid0":0 [1]'; media-ctl -d /dev/media0 -l '"msm_csid0":1 -> "msm_vfe0_rdi0":0 [1]'; F='[fmt:SBGGR10_1X10/4032x3024]'; for e in '"imx363 3-001a":0' '"msm_csiphy0":0' '"msm_csiphy0":1' '"msm_csid0":0' '"msm_csid0":1' '"msm_vfe0_rdi0":0'; do media-ctl -d /dev/media0 -V "$e $F" >/dev/null 2>&1; done; timeout 20 v4l2-ctl -d /dev/video0 --set-fmt-video=width=4032,height=3024,pixelformat=pBAA --stream-mmap --stream-count=1 --stream-to=/run/cam.raw >/dev/null 2>&1; ls -l /run/cam.raw"#, 4032usize, 3024usize)
    };
    let out = Command::new("/bin/sh").args(["-c", script]).output().map_err(|e| e.to_string())?;
    if !out.status.success() { return Err(format!("capture failed: {}", String::from_utf8_lossy(&out.stderr))); }
    let data = fs::read("/run/cam.raw").map_err(|e| format!("read raw: {}", e))?;
    let _ = fs::remove_file("/run/cam.raw");
    let stride = data.len() / h; Ok((which.to_string(), data, w, h, stride))
}
fn unpack_row(row: &[u8], w: usize) -> Vec<u16> {
    // MIPI 10-bit packed: 4 pixels per 5 bytes
    let mut out = Vec::with_capacity(w);
    let mut i = 0usize;
    while out.len() < w && i + 4 < row.len() {
        let b0 = row[i] as u16; let b1 = row[i + 1] as u16; let b2 = row[i + 2] as u16; let b3 = row[i + 3] as u16; let b4 = row[i + 4] as u16;
        out.push(b0 | ((b1 & 0x03) << 8));
        out.push((b1 >> 2) | ((b2 & 0x0F) << 6));
        out.push((b2 >> 4) | ((b3 & 0x3F) << 4));
        out.push((b3 >> 6) | (b4 << 2));
        i += 5;
    }
    out
}
fn main() {
    let args: Vec<String> = std::env::args().collect();
    let which = args.get(1).map(|s| s.as_str()).unwrap_or("rear");
    let (_w, data, sw, sh, stride) = match capture(which) { Ok(x) => x, Err(e) => { println!("{{\"ok\":false,\"error\":\"{}\"}}", e.replace('"', "'")); std::process::exit(1); } };
    // sample stats & area-average downsample helper
    let sample = |sx: usize, sy: usize| -> f32 {
        // local 4x4 average around source px (Bayer raw -> luminance-ish)
        let mut sum = 0f32; let mut n = 0f32;
        for dy in 0..2 { for dx in 0..2 { let yy = (sy + dy).min(sh - 1); let xx = (sx + dx).min(sw - 1);
            let b = yy * stride + xx * 5 / 4; // approx byte offset for pixel
            if b + 1 < data.len() { let v = ((data[b] as u16) | (((data[b + 1] as u16) & 0x03) << 8)) as f32; sum += v; n += 1.0; } } }
        if n > 0.0 { sum / n } else { 0.0 }
    };
    // percentiles from coarse sample
    let mut vals: Vec<f32> = Vec::new();
    let mut y = 0usize; while y < sh { let mut x = 0usize; while x < sw { vals.push(sample(x, y)); x += sw / 64; } y += sh / 48; }
    vals.sort_by(|a, b| a.partial_cmp(b).unwrap());
    let lo = vals.get(vals.len() / 20).copied().unwrap_or(0.0);
    let hi = vals.get(vals.len() * 19 / 20).copied().unwrap_or(1023.0);
    let norm = |v: f32| -> f32 { ((v - lo) / (hi - lo).max(1.0)).clamp(0.0, 1.0).powf(0.85) };
    let ts = SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0);
    let _ = fs::create_dir_all("/var/vela/img"); let _ = fs::create_dir_all("/var/vela/Pictures");
    // ASCII 66 cols
    let cols = 66usize; let rows = ((sh as f32 / sw as f32) * cols as f32 * 0.5).round().max(8.0) as usize;
    let mut art = String::new();
    for r in 0..rows {
        let y0 = r * sh / rows; let y1 = ((r + 1) * sh / rows).max(y0 + 1);
        for c in 0..cols {
            let x0 = c * sw / cols; let x1 = ((c + 1) * sw / cols).max(x0 + 1);
            let mut sum = 0f32; let mut n = 0f32;
            let mut yy = y0; while yy < y1 { let mut xx = x0; while xx < x1 { sum += norm(sample(xx, yy)); n += 1.0; xx += 3.max((x1 - x0) / 6); } yy += 3.max((y1 - y0) / 6); }
            let v = if n > 0.0 { sum / n } else { 0.0 };
            art.push(CH[((v * (CH.len() - 1) as f32).round() as usize).min(CH.len() - 1)] as char);
        }
        while art.ends_with(' ') { art.pop(); }
        art.push('\n');
    }
    let apath = format!("/var/vela/img/cam-{}.txt", ts);
    let _ = fs::write(&apath, &art);
    // color photo: quad demosaic (half-res) -> AWB -> downscale 960x720 -> BMP
    let half_w = sw / 2; let half_h = sh / 2;
    let mut rgb = vec![0u8; half_w * half_h * 3];
    // bayer order: rear SBGGR -> row0: B G, row1: G R ; front SRGGB -> row0: R G, row1: G B
    let front = which == "front";
    let mut sums = [0f64; 3]; let mut cnt = 0f64;
    let mut tmp_rows: Vec<Vec<u16>> = Vec::new();
    let mut last_y = usize::MAX;
    for hy in 0..half_h {
        let y0 = hy * 2; let y1 = y0 + 1;
        if y0 >= sh - 1 { break; }
        // unpack two rows via sampling function? need full rows; unpack using direct packed bytes
        let get_row = |row: usize, buf: &[u8]| -> Vec<u16> { let start = row * stride; let end = (start + (sw * 5 / 4)).min(buf.len()); unpack_row(&buf[start..end], sw) };
        let r0 = get_row(y0, &data); let r1 = get_row(y1, &data);
        for hx in 0..half_w {
            let x0 = hx * 2; let x1 = x0 + 1;
            if x1 >= sw { break; }
            let (g00, g01, g10, g11) = (r0[x0], r0[x1], r1[x0], r1[x1]);
            let (rr, gg, bb) = if !front { (g11, (g01 + g10) / 2, g00) } else { (g00, (g01 + g10) / 2, g11) };
            let n = |v: u16| -> f32 { norm(v as f32) };
            let (rf, gf, bf) = (n(rr), n(gg), n(bb));
            sums[0] += rf as f64; sums[1] += gf as f64; sums[2] += bf as f64; cnt += 1.0;
            let i = (hy * half_w + hx) * 3;
            rgb[i] = (rf * 255.0) as u8; rgb[i + 1] = (gf * 255.0) as u8; rgb[i + 2] = (bf * 255.0) as u8;
        }
        let _ = (&mut tmp_rows, &mut last_y);
    }
    // AWB + gamma-ish lift
    let avg = [sums[0] / cnt.max(1.0), sums[1] / cnt.max(1.0), sums[2] / cnt.max(1.0)];
    let gavg = avg[1].max(0.05);
    let gr = (gavg / avg[0].max(0.05)).clamp(0.5, 2.5) as f32; let gb = (gavg / avg[2].max(0.05)).clamp(0.5, 2.5) as f32;
    for i in (0..rgb.len()).step_by(3) {
        let r = ((rgb[i] as f32 / 255.0 * gr).clamp(0.0, 1.0).powf(0.9) * 255.0) as u8;
        let g = ((rgb[i + 1] as f32 / 255.0).clamp(0.0, 1.0).powf(0.9) * 255.0) as u8;
        let b = ((rgb[i + 2] as f32 / 255.0 * gb).clamp(0.0, 1.0).powf(0.9) * 255.0) as u8;
        rgb[i] = r; rgb[i + 1] = g; rgb[i + 2] = b;
    }
    // downscale to 960x720 BMP
    let (pw, ph) = (960usize, 720usize);
    let prow = (pw * 3 + 3) & !3; let psize = 54 + prow * ph;
    let mut pb = Vec::with_capacity(psize);
    pb.extend_from_slice(b"BM"); pb.extend_from_slice(&(psize as u32).to_le_bytes()); pb.extend_from_slice(&[0, 0, 0, 0]);
    pb.extend_from_slice(&54u32.to_le_bytes()); pb.extend_from_slice(&40u32.to_le_bytes());
    pb.extend_from_slice(&(pw as i32).to_le_bytes()); pb.extend_from_slice(&(ph as i32).to_le_bytes());
    pb.extend_from_slice(&1u16.to_le_bytes()); pb.extend_from_slice(&24u16.to_le_bytes()); pb.extend_from_slice(&[0; 24]);
    for oy in (0..ph).rev() {
        let sy0 = oy * half_h / ph; let sy1 = ((oy + 1) * half_h / ph).max(sy0 + 1).min(half_h);
        let mut line = Vec::with_capacity(prow);
        for ox in 0..pw {
            let sx0 = ox * half_w / pw; let sx1 = ((ox + 1) * half_w / pw).max(sx0 + 1).min(half_w);
            let (mut sr, mut sg, mut sb, mut n) = (0u32, 0u32, 0u32, 0u32);
            let stepy = ((sy1 - sy0) / 4).max(1); let stepx = ((sx1 - sx0) / 4).max(1);
            let mut y = sy0; while y < sy1 { let mut x = sx0; while x < sx1 { let i = (y * half_w + x) * 3; sr += rgb[i] as u32; sg += rgb[i + 1] as u32; sb += rgb[i + 2] as u32; n += 1; x += stepx; } y += stepy; }
            let n = n.max(1);
            line.push((sb / n) as u8); line.push((sg / n) as u8); line.push((sr / n) as u8); // BGR for BMP
        }
        while line.len() % 4 != 0 { line.push(0); }
        pb.extend_from_slice(&line);
    }
    let ppath = format!("/var/vela/Pictures/photo-{}.bmp", ts);
    let _ = fs::write(&ppath, &pb);

    // BMP 320x240 grayscale->RGB
    let (bw, bh) = (320usize, 240usize);
    let row_bytes = (bw * 3 + 3) & !3; let size = 54 + row_bytes * bh;
    let mut bmp = Vec::with_capacity(size);
    bmp.extend_from_slice(b"BM"); bmp.extend_from_slice(&(size as u32).to_le_bytes()); bmp.extend_from_slice(&[0, 0, 0, 0]);
    bmp.extend_from_slice(&54u32.to_le_bytes()); bmp.extend_from_slice(&40u32.to_le_bytes());
    bmp.extend_from_slice(&(bw as i32).to_le_bytes()); bmp.extend_from_slice(&(bh as i32).to_le_bytes());
    bmp.extend_from_slice(&1u16.to_le_bytes()); bmp.extend_from_slice(&24u16.to_le_bytes()); bmp.extend_from_slice(&[0; 24]);
    for yy in (0..bh).rev() {
        let mut line = Vec::with_capacity(row_bytes);
        for xx in 0..bw {
            let sx = xx * sw / bw; let sy = yy * sh / bh;
            let v = (norm(sample(sx, sy)) * 255.0) as u8;
            line.push(v); line.push(v); line.push(v);
        }
        while line.len() % 4 != 0 { line.push(0); }
        bmp.extend_from_slice(&line);
    }
    let _ = &bmp;
    println!("{{\"ok\":true,\"camera\":\"{}\",\"ascii\":\"{}\",\"bmp\":\"{}\",\"photo\":\"{}\",\"size\":\"{}x{}\"}}", which, apath, ppath, ppath, sw, sh);
}
