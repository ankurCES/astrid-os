//! What each thing around the phone is, and how it looks: one icon, one colour and one glow for each kind, the same on the map, in lists and in memory.
use crate::{gfx::*, radio::{Dev, MESH, TOOL}, ui::{Ui, St, MX}};
use std::{collections::HashMap, sync::OnceLock};
/// icon, what several are called, colour. Kinds that belong together share a colour; the strong red is only for hacking tools.
const LOOKS: [(&str, &str, u32); 26] = [(TOOL, "Hacking tools", 0xFF5560), ("sell", "Trackers", 0xFFB454), ("videocam", "Cameras", 0xFF9C8A), ("visibility", "Camera glasses", 0xFF9C8A), ("toys", "Drones", 0xFF9C8A), ("hub", "Mesh radios", 0x62E08C), ("memory", "ESP32 and boards", 0x62E08C),
    ("smartphone", "Phones, tablets", 0x79D5F3), ("watch", "Watches", 0x79D5F3), ("computer", "Computers", 0xA9ABFF), ("keyboard", "Keyboards, mice", 0xA9ABFF), ("sports_esports", "Game consoles", 0xA9ABFF), ("tv", "TVs and screens", 0xF48FCB), ("speaker", "Speakers", 0xBE90FA), ("headphones", "Headphones", 0xBE90FA), ("lightbulb", "Lights", 0xF6E37E),
    ("thermostat", "Climate sensors", 0x5FD3C9), ("sensors", "Sensors", 0x5FD3C9), ("power", "Smart home", 0xB7D870), ("lock", "Smart locks", 0xB7D870), ("kitchen", "Appliances", 0xB7D870), ("directions_car", "Cars", 0xD5DCE8), ("print", "Printers", 0xD5DCE8), ("wifi", "Wi-Fi networks", 0x82A9F2), ("router", "Wi-Fi networks", 0x82A9F2), ("cell_tower", "Mobile towers", 0x9FB0CC)];
/// Several icons mean the same thing; this is the one we draw.
pub fn face(icon: &'static str) -> &'static str { match icon { "phone_iphone" | "phone_android" => "smartphone", "cast" => "tv", "home" => "power", i => i } }
pub fn plural(icon: &str) -> &'static str { LOOKS.iter().find(|l| l.0 == icon).map_or("Others", |l| l.1) }
pub fn known(icon: &str) -> bool { LOOKS.iter().any(|l| l.0 == icon) }
pub fn tint(icon: &str) -> u32 { match icon { "phone_iphone" | "phone_android" => 0x79D5F3, "cast" => 0xF48FCB, "flight" => 0xF2F2F3, i => LOOKS.iter().find(|l| l.0 == i).map(|l| l.2).unwrap_or(0x77808F) } }

/// Beginnings of names, or words anywhere in them after a star, in the order they are tried.
const NAMES: [(&str, &str, &str); 19] = [
    ("flipper ", "Flipper Zero", TOOL), ("*marauder|pwnagotchi|chameleonultra|chameleonlite|proxmark|hackrf|brucenet|*wifi pineapple|pineapple_|evil-m5", "Hacking tool", TOOL), ("meshtastic", MESH, "hub"),
    ("govee_h5|ihoment_h5|gvh5|sensorpush|tp357|tp359|thermopro|atc_|lywsd|inkbird|aranet|airthings|ruuvi|qingping|*thermometer", "Climate sensor", "thermostat"), ("govee_h71|roomba|irobot|roborock|dreame|*vacuum|*oven|*fridge|*washer|*dryer|*dishwasher|oral-b|*toothbrush|*coffee maker|traeger|*air purifier", "Appliance", "kitchen"),
    ("govee_h|ihoment_h|minger_|ledne|triones|elk-ble|melk-|qhm-|hue |lifx|nanoleaf|wiz_|*bulb|*lamp|*light strip|*lightstrip|elgato key|wled", "Light", "lightbulb"),
    ("wyze cam|wyzecam|ring-|ring cam|ring door|reolink|arlo|blink-|ezviz|tapo_c|*camera|*ipcam|ipc-|gopro|insta360|eufy cam|*doorbell|nest cam|ilce-", "Camera", "videocam"),
    ("[lg] webos|[tv]|*bravia|roku|*vizio|*hisense|*tcl|firetv|fire tv|*fire tv|apple tv|*appletv|* tv|*-tv|chromecast", "TV", "tv"), ("jbl|bose|sonos|echo-|echo |*soundbar|marshall|homepod|srs-|*speaker|tribit|soundcore|ht-", "Speaker", "speaker"),
    ("wh-|wf-|le_wh-|le_wf-|linkbuds|*buds|*airpods|*headphone|*headset|beats|jabra|shokz|openrun", "Headphones", "headphones"), ("*watch|fitbit|versa|forerunner|fenix|venu|whoop|amazfit|mi band|mi smart band|garmin", "Watch", "watch"), ("*iphone|*ipad|*galaxy s|*galaxy a|*galaxy z|sm-|pixel |oneplus|moto g|redmi", "Phone", "smartphone"),
    ("*macbook|*imac|*mac mini|*laptop|desktop-|laptop-|*surface pro|thinkpad|*-pc|workstation", "Computer", "computer"), ("xbox|dualsense|dualshock|pro controller|joy-con|*wireless controller|nintendo|steam", "Game controller", "sports_esports"), ("*keyboard|*mouse|mx keys|mx master|keychron", "Keyboard or mouse", "keyboard"),
    ("hp-|hp laser|hp office|hp envy|hp smart|epson|brother |*printer|*laserjet|*officejet|*deskjet", "Printer", "print"), ("tesla|my bmw|bmw |*obd|veepeak|*uconnect|fordpass|*carplay", "Car", "directions_car"), ("august|schlage|kwikset|nuki|* lock|*smart lock", "Smart lock", "lock"),
    ("esp32|esp_|esp-|esp8266|nimble|m5stack|m5stick|m5atom|cardputer|heltec|lilygo|ttgo|t-beam|t-deck|xiao|arduino|tasmota|esphome|micropython", "ESP32 or hobby board", "memory") ];
const HOME: &str = "shelly|*smart plug|*outlet|kasa|tapo|tp-link_|meross|sonoff|tuya|smartthings|switchbot|eve |*thermostat|ecobee|homebridge";
fn like(n: &str, all: &str) -> bool { all.split('|').any(|p| match p.strip_prefix('*') { Some(p) => n.contains(p), None => n.starts_with(p) }) }
/// The maker of a radio, from the first half of its hardware address (IEEE registry): only makers whose things are nearly always of one kind.
fn maker(addr: &str) -> Option<(&'static str, &'static str)> {
    static M: OnceLock<HashMap<&str, (&str, &str)>> = OnceLock::new(); let m = M.get_or_init(|| include_str!("makers.txt").lines().filter_map(|l| { let mut p = l.split('|'); Some((p.next()?, p.next()?, p.next()?)) }).flat_map(|(i, w, a)| a.split(' ').map(move |a| (a, (w, i)))).collect());
    let h: String = addr.chars().filter(|c| c.is_ascii_hexdigit()).take(9).collect::<String>().to_lowercase(); (6..=9).rev().find_map(|n| m.get(h.get(..n)?).copied())
}
/// What something is, from what it calls itself, or else from who made it. A made-up address (they end in r) says nothing about the maker.
pub fn guess(name: &str, addr: &str) -> Option<(&'static str, &'static str)> {
    let n = name.trim().to_lowercase(); let car = n.len() == 18 && n.starts_with('s') && n.ends_with('c') && n[1..17].bytes().all(|b| b.is_ascii_hexdigit()); // how a Tesla introduces itself
    if n.is_empty() { None } else if car { Some(("Tesla car", "directions_car")) } else { NAMES.iter().find(|k| like(&n, k.0)).map(|k| (k.1, k.2)).or(if like(&n, HOME) { Some(("Smart home device", "power")) } else { None }) }.or_else(|| if addr.ends_with('r') || addr.contains('.') { None } else { maker(addr) })
}
/// Fills in what the radio itself did not say. Trackers, tools and mesh radios have said enough.
pub fn settle(d: &mut Dev, addr: &str) { if d.kind != "cell" && d.kind != "nfc" && ![TOOL, "sell", "hub", "visibility"].contains(&d.icon) { let known = guess(&d.name, "r").or_else(|| if d.what.is_empty() { guess("", addr) } else { None }); if let Some((w, i)) = known { d.what = w.into(); d.icon = i; } } d.icon = face(d.icon); }
impl Ui {
    /// The mark of one thing: its icon, lit. As in Astrid's own mark, a ring is for people and a hexagon for machines.
    pub fn tag(&mut self, x: i32, y: i32, r: i32, icon: &str, c: u32) { self.cv.glow(x, y, r * 2, c, if icon == TOOL { 0.9 } else { 0.5 }); let (rim, fill) = (mix(VOID, c, 190), mix(VOID, c, 44)); if ["person", "group", "home"].contains(&icon) { self.cv.disc(x, y, r, fill); self.cv.arc(x, y, r, 2, 1.0, rim); } else { self.cv.hex(x, y, r * 9 / 8, rim, fill); } if r > 24 { self.cv.icon(x, y, false, icon, c); } else { self.cv.icon_xs(x, y, icon, mix(c, PAPER, 60)); } }
    /// The kinds in range with their marks, which also explains the map.
    pub fn legend(&mut self, st: &St, y: i32) -> i32 {
        let mut n: Vec<(&'static str, u32, &'static str, usize)> = vec![]; for (i, many, c) in LOOKS { let k = match i { "wifi" => st.nets.len(), _ => st.devs.iter().filter(|d| d.icon == i).count() }; if k > 0 { n.push((many, c, i, k)); } } let odd = st.devs.iter().filter(|d| !known(d.icon)).count(); if odd > 0 { n.push(("Unknown", tint(""), "bluetooth", odd)); } if !st.world.planes.is_empty() { n.push(("Aircraft", tint("flight"), "flight", st.world.planes.len())); }
        for (i, (many, c, icon, k)) in n.iter().enumerate() { let (x, y) = (MX + (i as i32 % 2) * 492, y + i as i32 / 2 * 78); if *icon != "wifi" && *icon != "flight" { if self.hit(x - 12, y, 470, 74, &format!("go:info:kind:{}:{}", icon, many)) { self.cv.lock(x - 12, y, 470, 74, 18, PAPER); } } self.tag(x + 24, y + 36, 21, icon, *c); self.cv.text(x + 64, y + 46, &f().small, many, MIST); self.cv.text_r(x + 440, y + 46, &f().small, &k.to_string(), FOG); } y + (n.len() as i32 + 1) / 2 * 78 + 10
    }
}
#[test]
fn knows_what_things_are() {
    let g = |n: &str, a: &str| guess(n, a).map(|g| g.1).unwrap_or(""); for (n, i) in [("Govee_H6020_5250", "lightbulb"), ("ihoment_H6004_FF41", "lightbulb"), ("GVH5075_1234", "thermostat"), ("[LG] webOS TV OLED65", "tv"), ("Living room TV", "tv"), ("Flipper Bobo", TOOL), ("ESP32Marauder", TOOL), ("JBL Flip 5", "speaker"), ("Sam\u{2019}s Mac Mini", "computer"), ("ESP_A1B2C3", "memory"), ("Reolink E1", "videocam"), ("S0123456789abcdefC", "directions_car"), ("Harbor House", ""), ("Oven", "kitchen"), ("Stephanie", "")] { assert_eq!(g(n, "r"), i, "{}", n); }
    assert_eq!(g("", "00:4b:12:aa:bb:cc"), "memory"); assert_eq!(g("", "ec:71:db:aa:bb:cc"), "videocam"); assert_eq!(g("", "00:4b:12:aa:bb:ccr"), "", "a made-up address has no maker"); assert_eq!(g("Kitchen lamp", "00:4b:12:aa:bb:cc"), "lightbulb", "what it says goes before who made its chip");
    let mut d = Dev { kind: "bt", id: "a".into(), name: "Flipper Jo".into(), what: "Flipper Zero".into(), icon: TOOL, dbm: -50, ..Dev::default() }; settle(&mut d, "00:4b:12:aa:bb:cc"); assert_eq!(d.icon, TOOL); d.icon = "phone_iphone"; d.name.clear(); d.what = "Apple device".into(); settle(&mut d, "00:4b:12:aa:bb:cc"); assert_eq!((d.icon, d.what.as_str()), ("smartphone", "Apple device")); // what it said itself stays
}
