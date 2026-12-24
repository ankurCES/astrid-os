//! Tells the bootloader that this start worked. It gives a slot 7 tries, takes one away at every start, and gives up on the slot
//! at none, unless the slot carries the "good" mark: bit 54 of the attributes of its boot partition, in the partition table.
//! Android set the same bit on this phone. `init` runs `vela-gfx good` once the screen has been alive for a minute.
//! Flashing clears the mark, so a bad new image still only gets its few tries.
use std::{fs::{File, OpenOptions}, io::{Seek, SeekFrom}, os::unix::fs::FileExt};
const S: u64 = 512;
fn crc(b: &[u8]) -> u32 { !b.iter().fold(!0u32, |c, x| (0..8).fold(c ^ *x as u32, |c, _| if c & 1 == 1 { c >> 1 ^ 0xedb8_8320 } else { c >> 1 })) }
fn n4(b: &[u8], i: usize) -> u32 { u32::from_le_bytes(b[i..i + 4].try_into().unwrap()) }
fn n8(b: &[u8], i: usize) -> u64 { u64::from_le_bytes(b[i..i + 8].try_into().unwrap()) }
/// A header is one sector: its own checksum at 16 (counted as zero while summing 92 bytes), that of the entries at 88.
fn seal(h: &mut [u8], entries: u32) { h[88..92].copy_from_slice(&entries.to_le_bytes()); h[16..20].fill(0); let c = crc(&h[..92]); h[16..20].copy_from_slice(&c.to_le_bytes()); }
fn sealed(h: &[u8]) -> bool { let mut c = h.to_vec(); seal(&mut c, n4(h, 88)); h[..8] == *b"EFI PART" && n4(h, 12) == 92 && c == h }

/// What to write, in order: the backup copy first, then the primary, so that one of them is whole at every moment.
/// Nothing if the mark is there already. Refuses anything that does not look exactly as this bootloader leaves it.
fn plan(d: &File, size: u64, slot: &str) -> Result<Vec<(u64, Vec<u8>)>, String> {
    let get = |at: u64, n: usize| { let mut b = vec![0; n]; d.read_exact_at(&mut b, at * S).map(|_| b).map_err(|e| e.to_string()) }; let end = size / S - 1;
    let (mut a, mut b) = (get(1, 512)?, get(end, 512)?); if !sealed(&a) || !sealed(&b) { return Err("a header is damaged".into()); }
    let (n, len) = (n4(&a, 80) as usize, n4(&a, 84) as usize); if (n8(&a, 24), n8(&a, 32), n8(&a, 72), n8(&b, 24), n8(&b, 32)) != (1, end, 2, end, 1) || len != 128 || !(1..=128).contains(&n) || a[80..92] != b[80..92] { return Err("the table is laid out differently".into()); }
    let sectors = (n * len).div_ceil(512); let back = end - sectors as u64; // the backup's header claims sector 2 as well; the bootloader really keeps it here
    let mut e = get(2, sectors * 512)?; if crc(&e[..n * len]) != n4(&a, 88) || get(back, sectors * 512)?[..n * len] != e[..n * len] { return Err("the two tables do not agree".into()); }
    let name: Vec<u8> = format!("boot{}\0", slot).encode_utf16().flat_map(|c| c.to_le_bytes()).collect(); let hit: Vec<usize> = (0..n).filter(|i| e[i * len + 56..].starts_with(&name)).collect(); let [i] = hit[..] else { return Err(format!("{} partitions called boot{}", hit.len(), slot)) };
    let at = i * len + 54; let f = e[at]; if f & 0x40 != 0 { return Ok(vec![]); } if f & 0x84 != 4 { return Err(format!("slot flags are {:02x}, not active", f)); } // byte 6 of the attributes: priority 2 bits, active, tries 3 bits, good, dead
    e[at] = f | 0x40; let c = crc(&e[..n * len]); seal(&mut a, c); seal(&mut b, c); let k = at / 512; let s = e[k * 512..(k + 1) * 512].to_vec();
    Ok(vec![(back + k as u64, s.clone()), (end, b), (2 + k as u64, s), (1, a)])
}
pub fn good(disk: &str, slot: &str) -> Result<&'static str, String> {
    if !["_a", "_b"].contains(&slot) { return Err("no slot name".into()); }
    let mut d = OpenOptions::new().read(true).write(true).open(disk).map_err(|e| e.to_string())?; let size = d.seek(SeekFrom::End(0)).map_err(|e| e.to_string())?; let todo = plan(&d, size, slot)?; if todo.is_empty() { return Ok("already marked good"); }
    for (at, b) in todo { d.write_all_at(&b, at * S).and_then(|_| d.sync_all()).map_err(|e| format!("sector {}: {}", at, e))?; }
    if plan(&d, size, slot)?.is_empty() { Ok("marked good") } else { Err("the mark did not stay".into()) }
}

#[cfg(test)]
mod tests {
    use super::*;
    /// A small disk with this phone's habits: 72 entries, the backup right before the last sector, both headers naming sector 2.
    fn disk(name: &str, flags: u8) -> (String, File, u64) {
        let p = std::env::temp_dir().join(format!("vela-slot-{}-{}", std::process::id(), name)).to_string_lossy().to_string(); let end = 199u64; let f = OpenOptions::new().read(true).write(true).create(true).truncate(true).open(&p).unwrap(); f.set_len(200 * S).unwrap();
        let mut e = vec![7u8; 72 * 128]; for i in 0..72 { let n = match i { 12 => "boot_a".into(), 13 => "boot_b".into(), i => format!("part{}", i) }; e[i * 128 + 48..i * 128 + 128].fill(0); for (k, c) in n.encode_utf16().enumerate() { e[i * 128 + 56 + k * 2..i * 128 + 58 + k * 2].copy_from_slice(&c.to_le_bytes()); } } e[13 * 128 + 54] = flags; e[12 * 128 + 54] = 0x1a;
        for (my, alt) in [(1u64, end), (end, 1)] { let mut h = vec![0u8; 512]; h[..8].copy_from_slice(b"EFI PART"); h[12] = 92; h[24..32].copy_from_slice(&my.to_le_bytes()); h[32..40].copy_from_slice(&alt.to_le_bytes()); h[72] = 2; h[80] = 72; h[84] = 128; seal(&mut h, crc(&e)); f.write_all_at(&h, my * S).unwrap(); }
        f.write_all_at(&e, 2 * S).unwrap(); f.write_all_at(&e, (end - 18) * S).unwrap(); (p, f, 200 * S)
    }
    fn whole(f: &File, head: u64, at: u64) -> bool { let (mut h, mut e) = (vec![0; 512], vec![0; 72 * 128]); f.read_exact_at(&mut h, head * S).unwrap(); f.read_exact_at(&mut e, at * S).unwrap(); sealed(&h) && crc(&e) == n4(&h, 88) }
    #[test] fn marks_one_bit_and_never_leaves_both_copies_broken() {
        assert_eq!(crc(b"123456789"), 0xcbf4_3926); let (p, f, size) = disk("a", 0x37); let old = std::fs::read(&p).unwrap();
        for (at, b) in plan(&f, size, "_b").unwrap() { for half in [256, 512] { f.write_all_at(&b[..half], at * S).unwrap(); assert!(whole(&f, 1, 2) || whole(&f, 199, 181), "the power went at sector {}", at); } } assert!(whole(&f, 1, 2) && whole(&f, 199, 181));
        let new = std::fs::read(&p).unwrap(); let diff: Vec<usize> = (0..new.len()).filter(|i| new[*i] != old[*i]).filter(|i| ![512, 199 * 512].iter().any(|h| (h + 16..h + 20).contains(i) || (h + 88..h + 92).contains(i))).collect(); let at = 13 * 128 + 54; assert_eq!(diff, [1024 + at, 181 * 512 + at]); assert_eq!(new[1024 + at], 0x77);
        assert_eq!(good(&p, "_b"), Ok("already marked good")); assert_eq!(std::fs::read(&p).unwrap(), new); let _ = std::fs::remove_file(p);
    }
    #[test] fn touches_nothing_it_does_not_know() {
        let same = |p: &str, slot: &str| { let old = std::fs::read(p).unwrap(); let r = good(p, slot); assert!(r.is_err(), "{:?}", r); assert_eq!(std::fs::read(p).unwrap(), old); };
        let (p, f, _) = disk("b", 0x37); for s in ["", "_c"] { same(&p, s); } same(&p, "_a"); // not the running slot
        for at in [520u64, 1024 + 60, 199 * S + 30, 181 * S + 700] { let mut o = [0u8]; f.read_exact_at(&mut o, at).unwrap(); f.write_all_at(&[o[0] ^ 1], at).unwrap(); same(&p, "_b"); f.write_all_at(&o, at).unwrap(); } // one wrong bit anywhere
        f.set_len(201 * S).unwrap(); same(&p, "_b"); f.set_len(200 * S).unwrap(); assert_eq!(good(&p, "_b"), Ok("marked good")); let (q, _, _) = disk("c", 0xb7); same(&q, "_b"); for p in [p, q] { let _ = std::fs::remove_file(p); } // given up on by the bootloader
    }
    /// The phone's own table: VELA_DISK is a copy of its disk, holes and all.
    #[test] fn on_a_copy_of_the_phone() { if let Ok(p) = std::env::var("VELA_DISK") { assert_eq!(good(&p, "_b"), Ok("marked good")); assert_eq!(good(&p, "_b"), Ok("already marked good")); } }
}
