//! Starts the browser's engine (Chromium without a window) shut away from the rest of the phone. `vela-web [private]`
//! It sees its own small file system, one folder for its memory, and the network. It runs as a user of its own that
//! cannot open a connection to the phone itself: the chat service there answers without a password, and a web page
//! must never get to it. The engine is steered over this program's stdin and stdout, see vela-gfx/src/web.rs.
use std::{ffi::CString, fs, io, os::unix::process::CommandExt, process::{exit, Command, Stdio}, ptr::null, time::Duration};
const IMAGE: &str = "/var/vela/web.sqsh"; const ROOT: &str = "/run/web"; const DATA: &str = "/var/vault/Web"; const USER: u32 = 1500;
extern "C" { fn unshare(f: i32) -> i32; fn mount(s: *const i8, t: *const i8, k: *const i8, f: u64, d: *const i8) -> i32; fn setns(f: i32, k: i32) -> i32; fn fchdir(f: i32) -> i32; fn chroot(p: *const i8) -> i32; fn umount2(t: *const i8, f: i32) -> i32; fn setgroups(n: usize, g: *const u32) -> i32; fn setgid(g: u32) -> i32; fn setuid(u: u32) -> i32; fn prctl(o: i32, ...) -> i32; fn dup2(a: i32, b: i32) -> i32; fn chdir(p: *const i8) -> i32; fn socket(d: i32, t: i32, p: i32) -> i32; fn send(f: i32, b: *const u8, n: usize, g: i32) -> isize; fn recv(f: i32, b: *mut u8, n: usize, g: i32) -> isize; fn close(f: i32) -> i32; fn connect(f: i32, a: *const u8, n: u32) -> i32; }
fn ok(r: i32) -> io::Result<()> { if r < 0 { Err(io::Error::last_os_error()) } else { Ok(()) } }
fn mnt(from: &str, to: &str, kind: &str, flags: u64, data: &str) -> io::Result<()> { let c = |s: &str| CString::new(s).unwrap(); let (a, b, k, d) = (c(from), c(to), c(kind), c(data)); ok(unsafe { mount(a.as_ptr() as _, b.as_ptr() as _, k.as_ptr() as _, flags, d.as_ptr() as _) }).map_err(|e| io::Error::new(e.kind(), format!("{}: {}", to, e))) }

/// A routing rule for the browser's user, ahead of all others (busybox cannot write one with a user in it).
/// `what`: 8 refuses `to` and all that shares its first `bits`; 2 skips the table with the phone's own addresses, on to place 2; 3 is that place, and does nothing.
/// `kind`: only for this protocol (6 TCP, 17 UDP), and for UDP all doors but the last: name lookup knocks there to see whether there is a network at all.
fn rule(family: u8, what: u8, to: &[u8], bits: u8, kind: u8) -> Vec<u8> {
    let mut m = vec![0u8; 16]; m.extend([family, bits, 0, 0, 0, 0, 0, what, 0, 0, 0, 0]);
    let mut put = |k: u16, v: &[u8]| { m.extend((4 + v.len() as u16).to_ne_bytes()); m.extend(k.to_ne_bytes()); m.extend(v); while m.len() % 4 > 0 { m.push(0); } };
    put(6, &(if what == 3 { 2u32 } else { 0 }).to_ne_bytes()); let mut who = USER.to_ne_bytes().to_vec(); who.extend(USER.to_ne_bytes()); put(20, &who); if what == 2 { put(4, &2u32.to_ne_bytes()); } if !to.is_empty() { put(1, to); } if kind > 0 { put(22, &[kind]); } if kind == 17 { let mut d = 1u16.to_ne_bytes().to_vec(); d.extend(65534u16.to_ne_bytes()); put(24, &d); }
    let n = m.len() as u32; m[..4].copy_from_slice(&n.to_ne_bytes()); m[4..6].copy_from_slice(&32u16.to_ne_bytes()); m[6..8].copy_from_slice(&0x605u16.to_ne_bytes()); m // a new rule, answer, only if it is not there yet
}
/// The table with the phone's own addresses is asked first of all from the factory, so nothing could go before it. It is set down in place 1, and then taken out of place 0.
fn local(family: u8, add: bool) -> Vec<u8> {
    let mut m = vec![0u8; 16]; m.extend([family, 0, 0, 0, 255, 0, 0, 1, 0, 0, 0, 0]); m.extend(8u16.to_ne_bytes()); m.extend(6u16.to_ne_bytes()); m.extend((add as u32).to_ne_bytes()); m.extend(8u16.to_ne_bytes()); m.extend(15u16.to_ne_bytes()); m.extend(255u32.to_ne_bytes());
    let n = m.len() as u32; m[..4].copy_from_slice(&n.to_ne_bytes()); m[4..6].copy_from_slice(&if add { 32u16 } else { 33 }.to_ne_bytes()); m[6..8].copy_from_slice(&if add { 0x605u16 } else { 5 }.to_ne_bytes()); m
}
/// Tried as the browser's user right before it starts: a door on the phone itself must not open.
fn walled() -> bool {
    let mut four = [0u8; 16]; four[..8].copy_from_slice(&[2, 0, 0, 9, 127, 0, 0, 1]); let mut six = [0u8; 28]; six[0] = 10; six[3] = 9; six[23] = 1;
    [(2, &four[..]), (10, &six[..])].iter().all(|(k, a)| unsafe { let f = socket(*k, 2 | 0o2000000, 0); let r = if f < 0 { -1 } else { connect(f, a.as_ptr(), a.len() as u32) }; close(f); r < 0 })
}
fn keep_out() -> io::Result<()> {
    let mut six = [0u8; 16]; six[15] = 1; let f = unsafe { socket(16, 3 | 0o2000000, 0) }; ok(f)?;
    let tell = |m: &[u8]| { let mut b = [0u8; 256]; let n = unsafe { send(f, m.as_ptr(), m.len(), 0); recv(f, b.as_mut_ptr(), 256, 0) }; if n < 20 { 5 } else { -i32::from_ne_bytes(b[16..20].try_into().unwrap()) } }; let sure = |e: i32, fine: i32| if e == 0 || e == fine { Ok(()) } else { Err(io::Error::from_raw_os_error(e)) };
    for k in [2, 10] { sure(tell(&local(k, true)), 17)?; sure(tell(&local(k, false)), 2)?; let here: &[u8] = if k == 2 { &[127, 0, 0, 0] } else { &six }; let bits = if k == 2 { 8 } else { 128 };
        for mut m in [rule(k, 3, &[], 0, 0), rule(k, 8, here, bits, 6), rule(k, 8, here, bits, 17), rule(k, 2, &[], 0, 0)] { let new = m.clone(); m[4] = 33; m[6..8].copy_from_slice(&5u16.to_ne_bytes()); while tell(&m) == 0 {} sure(tell(&new), 17)?; } } // among equals the order of arrival counts, so each is taken out first
    unsafe { close(f); } Ok(())
}
fn names(private: bool) { let s = fs::read(if private { "/run/resolv.wifi" } else { "/run/resolv.conf" }).or_else(|_| fs::read("/run/resolv.conf")).unwrap_or_default(); if fs::read("/run/web-net/resolv.conf").ok().as_ref() != Some(&s) { let _ = fs::write("/run/web-net/resolv.conf", s); } }
fn start(private: bool) -> io::Result<i32> {
    keep_out()?; for d in [ROOT, "/run/web-net"] { fs::create_dir_all(d)?; } names(private);
    // a page that eats memory ends itself, not the phone
    let _ = fs::write("/sys/fs/cgroup/cgroup.subtree_control", "+memory"); let g = "/sys/fs/cgroup/web"; let _ = fs::create_dir(g); let _ = fs::write(format!("{}/memory.max", g), "1400M"); if let Err(e) = fs::write(format!("{}/cgroup.procs", g), "0") { eprintln!("no memory limit: {}", e); } let _ = fs::write("/proc/self/oom_score_adj", "600");
    ok(unsafe { unshare(0x20000 | 0x800_0000 | 0x400_0000) })?; mnt("none", "/", "", 0x44000, "")?; // own mounts, shared memory and name
    if !Command::new("mount").args(["-t", "squashfs", "-o", "loop,ro,nosuid,nodev", IMAGE, ROOT]).stdin(Stdio::null()).stdout(Stdio::null()).status()?.success() { return Err(io::Error::other("the engine's file cannot be opened")); }
    let at = |p: &str| format!("{}/{}", ROOT, p); let mem = |p: &str, o: &str| mnt("tmpfs", &at(p), "tmpfs", 6, o); mem("tmp", "mode=1777,size=300m")?; mem("run", "mode=755,size=1m")?; mnt("tmpfs", &at("dev"), "tmpfs", 2, "mode=755,size=1m")?;
    for d in ["null", "zero", "full", "random", "urandom"] { fs::write(at(&format!("dev/{}", d)), "")?; mnt(&format!("/dev/{}", d), &at(&format!("dev/{}", d)), "", 0x1000, "")?; } fs::create_dir(at("dev/shm"))?; mem("dev/shm", "mode=1777,size=512m")?;
    fs::create_dir(at("run/net"))?; mnt("/run/web-net", &at("run/net"), "", 0x1000, "")?;
    let kept = !private && fs::read_to_string("/proc/mounts")?.lines().any(|l| l.split(' ').nth(1) == Some("/var/vault")); // without the encrypted store nothing is kept
    if kept { fs::create_dir_all(DATA)?; std::os::unix::fs::chown(DATA, Some(USER), Some(USER))?; fs::set_permissions(DATA, std::os::unix::fs::PermissionsExt::from_mode(0o700))?; let _ = fs::remove_file(format!("{}/SingletonLock", DATA)); mnt(DATA, &at("data"), "", 0x1000, "")?; mnt("none", &at("data"), "", 0x1000 | 0x20 | 14, "")?; } else { mem("data", "mode=700,uid=1500,gid=1500,size=200m")?; }
    let _hold = (fs::File::open("/dev/null")?, fs::File::open("/dev/null")?); // the engine's two lines are numbers 3 and 4: nothing else may be there
    let mut c = Command::new("/usr/lib/chromium/chromium-headless-shell"); c.args(["--headless", "--remote-debugging-pipe", "--user-data-dir=/data", "--disable-gpu", "--mute-audio", "--hide-scrollbars", "--no-first-run", "--disable-breakpad", "--disable-crash-reporter", "--disable-background-networking", "--disable-component-update", "--disable-sync", "--force-webrtc-ip-handling-policy=default_public_interface_only", "--force-dark-mode", "--force-device-scale-factor=2.0", "--window-size=400,726"]).args(std::env::args().skip(1).filter(|a| a.starts_with("--"))).arg("about:blank");
    c.env_clear().env("HOME", "/data").env("PATH", "/usr/bin").env("LANG", "C.UTF-8").env("TZ", std::env::var("TZ").unwrap_or_default());
    use std::os::fd::AsRawFd; let errors = fs::File::create("/run/web-net/err")?; let err = errors.as_raw_fd();
    unsafe { c.pre_exec(move || { mnt("proc", "/run/web/proc", "proc", 14, "")?; let own = fs::File::open("/run/web/proc/self/ns/mnt")?; let root = fs::File::open(ROOT)?;
        // The phone itself runs in a chroot from its early start, and in one nobody may build a sandbox. Joining our own mounts again leads out of it, and then the engine's files take the place of everything
        ok(setns(own.as_raw_fd(), 0x20000))?; ok(fchdir(root.as_raw_fd()))?; mnt(".", "/", "", 0x2000, "")?; let _ = umount2(c"/newroot".as_ptr() as _, 2); ok(chroot(c".".as_ptr() as _))?; ok(chdir(c"/".as_ptr() as _))?; // from here on the phone's own files are gone
        ok(setgroups(0, null()))?; ok(setgid(USER))?; ok(setuid(USER))?; if !walled() { return Err(io::Error::from_raw_os_error(1)); } ok(prctl(38, 1u64, 0u64, 0u64, 0u64))?; ok(prctl(1, 9u64))?; ok(dup2(0, 3))?; ok(dup2(1, 4))?; ok(dup2(fs::File::open("/dev/null")?.as_raw_fd(), 0))?; ok(dup2(err, 1))?; ok(dup2(err, 2)) }); }
    ok(unsafe { unshare(0x2000_0000) })?; // own processes, only now: the first one started after this must stay
    let mut p = c.spawn()?; loop { if let Some(s) = p.try_wait()? { return Ok(s.code().unwrap_or(1)); } std::thread::sleep(Duration::from_millis(500)); names(private); }
}
fn main() { match start(std::env::args().any(|a| a == "private")) { Ok(c) => exit(c), Err(e) => { eprintln!("vela-web: {}", e); exit(3) } } }
#[test]
fn rules_are_as_the_kernel_wants_them() { let r = rule(2, 8, &[127, 0, 0, 0], 8, 17); assert_eq!((r.len(), r[0], r[16], r[17], r[23]), (72, 72, 2, 8, 8)); assert_eq!((rule(10, 2, &[], 0, 0)[23], rule(10, 3, &[], 0, 0)[32]), (2, 2)); }
