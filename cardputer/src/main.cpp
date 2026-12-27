// Astrid on a Cardputer-Adv with the Cap LoRa-1262: it maps Wi-Fi as you travel, hears Bluetooth, the mesh and the airwaves, finds its place by satellite, measures how loud it is, and hands it all to Astrid Deck over USB.
// It only listens. Wi-Fi and Bluetooth scan passively, the LoRa radio never leaves receive, the infrared lamp and the speaker stay off, and it joins no network. Bluetooth addresses are never written down.
#include <LittleFS.h>
#include <M5Cardputer.h>
#include <NimBLEDevice.h>
#include <Preferences.h>
#include <RadioLib.h>
#include <SD.h>
#include <USB.h>
#include <USBCDC.h>
#include <WiFi.h>
#include <esp_rom_crc.h>
#include <esp_wifi.h>
#include <mbedtls/aes.h>
#include <sys/time.h>
#include <utility/PI4IOE5V6408_Class.hpp>
#include "core.h"
#define VERSION "1.0"

// ---- what it knows
enum Page { HOME, DRIVING, WIFI, TOOTH, MESH, AIR, SKY, NOISE, SELF, PAGES }; const char *const NAMES[] = {"Astrid", "Drive", "Wi-Fi", "Bluetooth", "Mesh", "Airwaves", "Sky", "Sound", "This device"};
Preferences kept; USBCDC deck; Gps gps; Seen seen; Meter meter; Stay stay; vector<Net> nets; vector<Dev> devs; vector<Node> nodes; vector<uint32_t> offers;
int page = HOME, top_ = 0, battery = -1, light = 255, zone = 0; uint32_t touched = 0, asked = 0, started = 0; string alert, banner; uint32_t bannered = 0; char id[5];
bool on_drive = false, on_sound = false; string drive_file; uint32_t drive_from = 0; double miles = 0; Fix last_fix; vector<std::pair<float, float>> trail; int trail_skip = 1;
float level = 0, loudest = 0, offset = 0, ax = 0, ay = 0, az = 1, shake = 0; vector<float> levels;
bool lora_ok = false, cap = false, card = false; uint32_t packets = 0;
uint32_t now_() { return time(nullptr); } bool dated() { return now_() > REAL; } bool with_deck() { return asked && millis() - asked < 9000; }
void wake() { touched = millis(); }
void tell(const string &s) { banner = s; bannered = millis(); }

// ---- keeping it: on the microSD card when there is one, otherwise inside
fs::FS *disk = &LittleFS; string base; u64 all_room = 0, room = 0;
void measure() { if (card) { all_room = SD.totalBytes(); room = all_room - SD.usedBytes(); } else { all_room = LittleFS.totalBytes(); room = all_room - LittleFS.usedBytes(); } }
bool append(const string &path, const char *head, const string &rows) {
  if (rows.empty()) return true; if (room < 60000) { static uint32_t said = 0; if (!said || millis() - said > 60000) { said = millis(); tell("Storage is full. Connect the deck"); } return false; }
  File f = disk->open((base + "/" + path).c_str(), FILE_APPEND, true); bool ok = (bool)f; if (ok && !f.size() && *head) ok = f.print(head) > 0; if (ok) ok = f.write((const u8 *)rows.data(), rows.size()) == rows.size(); if (f) f.close();
  if (ok) room -= std::min<u64>(room, rows.size()); else tell("Not saved. Check the microSD card"); return ok;
}
void remember(const char *kind, const string &title, const string &said) {
  if (!dated() || ESP.getMaxAllocHeap() < 14000) return; uint32_t t = now_(); string o; o.reserve(7000); o = say("{\"t\":%u,\"kind\":\"%s\",\"title\":", (unsigned)t, kind) + quote(title); if (said.size()) o += ",\"said\":" + quote(said); if (gps.at && millis() - gps.at < 3600000) o += say(",\"at\":[%.5f,%.5f]", gps.now.lat, gps.now.lon); if (battery >= 0) o += say(",\"battery\":%d", battery);
  auto list = [&](const char *k, const vector<string> &v) { if (v.empty()) return; o += string(",\"") + k + "\":["; for (size_t i = 0; i < v.size(); i++) { if (i) o += ','; o += v[i]; } o += ']'; }; vector<string> v;
  for (auto &n : nets) if (n.name.size() && !leave_out(n.name) && v.size() < 32) v.push_back("{\"name\":" + quote(n.name) + say(",\"security\":\"%s\",\"channel\":%d,\"mhz\":%d,\"dbm\":%d}", security(n.auth), n.chan, n.chan == 14 ? 2484 : 2407 + 5 * n.chan, n.dbm)); list("networks", v); v.clear();
  for (auto &d : devs) if (d.name.size() && !leave_out(d.name) && v.size() < 24) v.push_back("{\"name\":" + quote(d.name) + (*d.what ? ",\"what\":" + quote(d.what) : "") + say(",\"dbm\":%d}", d.dbm)); list("devices", v); v.clear();
  vector<std::pair<const char *, int>> kinds; for (auto &d : devs) if (d.name.empty()) { const char *w = *d.what ? d.what : "Unknown"; auto k = std::find_if(kinds.begin(), kinds.end(), [&](auto &a) { return !strcmp(a.first, w); }); if (k == kinds.end()) kinds.push_back({w, 1}); else k->second++; } if (kinds.size()) { o += ",\"unnamed\":{"; for (size_t i = 0; i < kinds.size(); i++) o += (i ? "," : "") + quote(kinds[i].first) + say(":%d", kinds[i].second); o += '}'; }
  for (auto &n : nodes) if (millis() - n.seen < 1800000) v.push_back("{\"name\":" + quote(n.name) + (n.hops >= 0 ? say(",\"hops\":%d", n.hops) : "") + say(",\"snr\":%.1f,\"dbm\":%d}", n.snr, n.dbm)); list("mesh", v); v.clear();
  for (auto &s : gps.sky) v.push_back(say("{\"name\":\"%c%d\",\"what\":\"%s\",\"up\":%d,\"dir\":%d,\"snr\":%d}", s.sys, s.id, s.sys == 'G' ? "GPS" : s.sys == 'R' ? "GLONASS" : s.sys == 'E' ? "Galileo" : s.sys == 'J' ? "QZSS" : "BeiDou", s.up, s.dir, s.snr)); list("satellites", v);
  append("Memory/" + stamp(t, "%Y-%m-%d") + ".jsonl", "", o + "}\n");
}

// ---- Wi-Fi and Bluetooth, taking turns on the one antenna they share. Neither sends anything
struct Raw { u64 mac; int8_t dbm; u8 n; u8 ad[62]; }; QueueHandle_t heard; NimBLEScan *blue;
struct Ear : NimBLEScanCallbacks { void onResult(const NimBLEAdvertisedDevice *d) override { Raw r{(u64)d->getAddress(), (int8_t)d->getRSSI(), 0, {}}; auto &p = d->getPayload(); r.n = std::min(p.size(), sizeof r.ad); memcpy(r.ad, p.data(), r.n); xQueueSend(heard, &r, 0); } } ear;
void drive(bool on) {
  if (on == on_drive) return; on_drive = on; kept.putBool("drive", on); if (on) { seen.clear(); miles = 0; trail.clear(); trail_skip = 1; drive_file.clear(); drive_from = millis(); last_fix = Fix(); tell(gps.good(millis()) ? "Driving" : "Starts once satellites are found"); return; }
  if (seen.count) { string s = many(seen.count, "network", "networks") + say(" in %.1f miles", miles); remember("drive", "Wardriving", s); tell("Saved: " + s); }
}
void networks(int n) {
  uint32_t ms = millis(); string rows; bool here = on_drive && gps.good(ms) && dated();
  for (int i = 0; i < n; i++) {
    const u8 *b = WiFi.BSSID(i); if (!b) continue; u64 m = 0; for (int k = 0; k < 6; k++) m = m << 8 | b[k]; String s = WiFi.SSID(i); Net x{m, clean((const u8 *)s.c_str(), s.length()), (int8_t)WiFi.RSSI(i), (u8)WiFi.channel(i), (u8)WiFi.encryptionType(i), ms};
#ifdef REHEARSE
    static const char *const FAKE[] = {"Harbor House 12", "Fern Lane 4", "Old Bakery", "Lantern Street", "The Workshop", "Clock Street 9", "Museum Guest", "Saffron 36", "Velvet Room", "", "North Quay", "Rooftop 21"}; x.name = FAKE[m * 2654435761u % 12];
#endif
    auto o = std::find_if(nets.begin(), nets.end(), [&](const Net &a) { return a.mac == m; }); if (o == nets.end()) nets.push_back(x); else { if (x.name.empty()) x.name = o->name; *o = x; }
    if (here && !leave_out(x.name) && seen.take(m, x.dbm)) rows += row(x, now_(), gps.now); }
  WiFi.scanDelete(); nets.erase(std::remove_if(nets.begin(), nets.end(), [&](const Net &a) { return ms - a.seen > 45000; }), nets.end()); std::sort(nets.begin(), nets.end(), [](const Net &a, const Net &b) { return a.dbm > b.dbm; }); if (nets.size() > 160) nets.resize(160);
  if (rows.size()) { if (drive_file.empty()) drive_file = "Drives/drive-" + stamp(now_(), "%Y-%m-%d-%H-%M-%S") + ".csv"; append(drive_file, DRIVE, rows); }
}
void listen() {
  static bool blue_on = false; static int turns = 0; static uint32_t wait = 0; Raw r; uint32_t ms = millis();
  while (xQueueReceive(heard, &r, 0)) { auto o = std::find_if(devs.begin(), devs.end(), [&](const Dev &a) { return a.mac == r.mac; }); bool fresh = o == devs.end(); if (fresh) { if (devs.size() >= 160) devs.erase(std::min_element(devs.begin(), devs.end(), [](const Dev &a, const Dev &b) { return a.seen < b.seen; })); devs.push_back({r.mac, "", "", 0, false, r.dbm, ms, ms}); o = devs.end() - 1; }
#ifdef REHEARSE
    r.n = 0;
#endif
    const char *was = o->what; u8 mark = o->mark; advert(r.ad, r.n, *o); if (!*o->what) { o->what = was; o->mark = mark; } o->dbm = r.dbm; o->seen = ms;
#ifdef REHEARSE
    static const struct { const char *n, *w; } FAKE[] = {{"Kitchen Speaker", "Speaker"}, {"", "Headphones"}, {"Bean Watch", "Watch"}, {"", "Climate sensor"}, {"", "Phone"}, {"Tablet", ""}, {"", "Keyboard or mouse"}, {"", "Beacon"}, {"", "Tile tracker"}, {"", ""}}; o->name = FAKE[r.mac % 10].n; o->what = FAKE[r.mac % 10].w; o->mark = 0;
#endif
    if (fresh && o->offer) offers.push_back(ms); }
  if (blue_on) { if (blue->isScanning()) return; blue_on = false; devs.erase(std::remove_if(devs.begin(), devs.end(), [&](const Dev &a) { return ms - a.seen > 60000; }), devs.end()); std::sort(devs.begin(), devs.end(), [](const Dev &a, const Dev &b) { return a.dbm > b.dbm; }); offers.erase(std::remove_if(offers.begin(), offers.end(), [&](uint32_t t) { return ms - t > 60000; }), offers.end()); }
  if (ms < wait) return; int n = WiFi.scanComplete(); if (n == WIFI_SCAN_RUNNING) return;
  if (n >= 0) { networks(n); if (++turns % (on_drive ? 3 : 2) == 0) { blue_on = blue->start(2200, false, true); return; } } if (WiFi.scanNetworks(true, true, true, 115) == WIFI_SCAN_FAILED) wait = ms + 1000; // passive: 115 ms on each channel, a little longer than the usual time between two beacons
}
/// Something worth a look. Each is a sign, not proof.
void watch() {
  string a; uint32_t ms = millis(); for (auto &n : nets) if (*odd(n.mac)) a = odd(n.mac); if (offers.size() >= 25 && ms - started > 75000 && !(gps.good(ms) && gps.now.mph > 3)) a = "Bluetooth pop-up spam";
  for (auto &d : devs) { if (strstr(d.what, " away from ") && d.dbm > -80 && d.seen - d.first > 600000) a = string(d.what).substr(0, strcspn(d.what, " ")) + say(" near you for %d minutes", (int)((d.seen - d.first) / 60000)); if (d.mark == TOOL) a = string(d.what) + " nearby"; }
  static vector<std::pair<string, uint32_t>> said; string key = a.substr(0, a.find(" near you")); if (a.size() && alert.empty()) { auto o = std::find_if(said.begin(), said.end(), [&](auto &s) { return s.first == key; }); if (o == said.end() || ms - o->second > 21600000) { if (o != said.end()) said.erase(o); said.push_back({key, ms}); remember("threat", a, "Heard by the Cardputer. A sign, not proof."); tell(a); wake(); } } alert = a;
}

// ---- LoRa: the mesh, or the whole band from 902 to 928 MHz. Receive only
SX1262 lora = new Module(5, 4, 3, 6); volatile bool arrived = false; void IRAM_ATTR on_packet() { arrived = true; }
const int BINS = 104, DEEP = 58; int8_t band_now[BINS]; u8 fall[DEEP][BINS]; int fall_at = 0, bin = -1; float quiet = 0; /* the middle of the band: what is only noise here */ const uint32_t MESH_AT = MESH_HZ;
void tune(uint32_t hz) { lora.standby(); lora.setFrequency(hz, true); lora.startReceive(); }
void radio() {
  if (!lora_ok) return;
  if (page == AIR && light) { if (bin < 0) { bin = 0; memset(band_now, -128, sizeof band_now); }
    for (int i = 0; i < 26; i++) { tune(902125000 + bin * 250000); delayMicroseconds(900); float r = lora.getRSSI(false); band_now[bin] = std::max(-127.f, std::min(0.f, r)); if (++bin == BINS) { bin = 0; fall_at = (fall_at + 1) % DEEP; int8_t v[BINS]; memcpy(v, band_now, BINS); std::nth_element(v, v + BINS / 2, v + BINS); quiet = quiet ? quiet * .9f + v[BINS / 2] * .1f : v[BINS / 2]; for (int k = 0; k < BINS; k++) fall[fall_at][k] = std::max(0.f, std::min(255.f, (band_now[k] - quiet - 1.5f) * 9 + 26)); } } arrived = false; return; }
  if (bin >= 0) { bin = -1; tune(MESH_AT); } if (!arrived) return; arrived = false;
  u8 b[256]; size_t n = lora.getPacketLength(); int e = lora.readData(b, std::min(n, sizeof b)); float r = lora.getRSSI(), snr = lora.getSNR(); lora.startReceive(); Packet p; if (e != RADIOLIB_ERR_NONE || !header(b, n, p)) return; packets++;
  auto o = std::find_if(nodes.begin(), nodes.end(), [&](const Node &a) { return a.num == p.from; }); if (o == nodes.end()) { if (nodes.size() >= 60) nodes.pop_back(); nodes.push_back({p.from, say("Node %04x", (unsigned)(p.from & 0xffff)), 0, 0, -1, 0}); o = nodes.end() - 1; } o->dbm = r; o->snr = snr; o->hops = p.hops; o->seen = millis();
  // the key everyone's radio has for the public channel; it is printed in Meshtastic's own source. Only a sender's name is read with it
  static const u8 KEY[16] = {0xd4, 0xf1, 0xbb, 0x3a, 0x20, 0x29, 0x07, 0x59, 0xf0, 0xbc, 0xff, 0xab, 0xcf, 0x4e, 0x69, 0x01}; u8 nonce[16] = {}, block[16], out[240]; size_t off = 0, len = n - 16; memcpy(nonce, b + 8, 4); memcpy(nonce + 8, b + 4, 4);
  mbedtls_aes_context a; mbedtls_aes_init(&a); mbedtls_aes_setkey_enc(&a, KEY, 128); mbedtls_aes_crypt_ctr(&a, len, &off, nonce, block, b + 16, out); mbedtls_aes_free(&a); string s = called(out, len); if (s.size()) o->name = s;
  std::sort(nodes.begin(), nodes.end(), [](const Node &a, const Node &b) { return a.seen > b.seen; });
}

// ---- the satellite receiver, once a second
void place() {
  bool news = false; while (Serial1.available()) { char x = Serial1.read();
#ifndef REHEARSE
    news |= gps.hear(x, millis());
#endif
  }
#ifdef REHEARSE
  static uint32_t lines = 0; news = gps.lines != lines; lines = gps.lines;
#endif
  if (!news) return; static uint32_t set = 0, last = 0;
  if (gps.fix && gps.utc > REAL && (!set || millis() - set > 60000)) { timeval t{(time_t)gps.utc, 0}; settimeofday(&t, 0); set = millis(); }
  if (!on_drive || !gps.good(millis()) || millis() - last < 1000) return; last = millis(); Fix &f = gps.now; if (last_fix.acc < 900) { double m = metres(last_fix.lat, last_fix.lon, f.lat, f.lon); if (m < std::max(8.f, f.acc)) return; miles += m / 1609.344; } last_fix = f; static int skip = 0; if (++skip % trail_skip) return;
  trail.push_back({f.lat, f.lon}); if (trail.size() > 200) { for (size_t i = 0; i < 100; i++) trail[i] = trail[i * 2]; trail.resize(100); trail_skip *= 2; }
}

// ---- the microphone: a level every second, and nothing else. By the data sheets (-38 dB for 94, full scale 1 volt, input gain 24) full scale is 108 dB of sound. Not checked against a meter yet; [ and ] on the Sound page correct it.
// The sound itself is overwritten by the next eighth of a second
void sound() {
  static int16_t pcm[3][1000]; static uint32_t q = 0, n = 0; static double sum = 0, peak = 0, half = 0; static bool open = false; bool want = on_sound || (page == NOISE && light);
  if (want != open) { open = want; q = n = 0; sum = peak = 0; if (want) { M5.Mic.begin(); m5::In_I2C.writeRegister8(0x18, 0x14, 0x18, 400000); } else { while (M5.Mic.isRecording()) delay(1); M5.Mic.end(); memset(pcm, 0, sizeof pcm); } } if (!open || M5.Mic.isRecording() == 2) return;
  if (q >= 2) { double e = meter.hear(pcm[(q - 2) % 3], 1000); if (q > 20) { sum += e; if (++n % 2) half = e; else peak = std::max(peak, (half + e) / 2); } } M5.Mic.record(pcm[q % 3], 1000, 16000); q++; if (n < 16) return; // the first second holds the click of switching on
  level = decibels(sum / 16, 0) + offset; loudest = decibels(peak, 0) + offset; sum = peak = 0; n = 0; levels.push_back(level); if (levels.size() > 116) levels.erase(levels.begin());
  if (on_sound && dated()) append("Sound/sound-map.csv", SOUND, stay.hear(level, loudest, gps.good(millis()) ? &gps.now : nullptr, now_()));
}
void sound_map(bool on) { on_sound = on; kept.putBool("sound", on); if (!on) { append("Sound/sound-map.csv", SOUND, stay.close()); if (stay.places) remember("sound", "Sound map", many(stay.places, "place", "places")); stay.places = 0; } tell(on ? "Sound map on. Only loudness is kept" : "Sound map off"); }

M5Canvas c(&M5Cardputer.Display); void press(char x);
// ---- the cable: a few plain words, the same for every device that is not the phone. See docs/DEVICES.md
void walk(const char *dir, const std::function<void(const string &, size_t)> &f) { File d = disk->open((base + "/" + dir).c_str()); if (!d || !d.isDirectory()) return; for (File x = d.openNextFile(); x; x = d.openNextFile()) if (!x.isDirectory() && x.name()[0] != '.') f(string(dir) + "/" + x.name(), x.size()); }
string state() {
  uint32_t ms = millis(); string s = say("{\"astrid\":1,\"kind\":\"cardputer\",\"name\":\"Cardputer\",\"id\":\"%s\",\"version\":\"" VERSION "\",\"battery\":%d,\"fix\":%s,\"satellites\":%d,\"networks\":%d,\"bluetooth\":%d,\"mesh\":%d", id, battery, gps.good(ms) ? "true" : "false", (int)gps.sky.size(), (int)nets.size(), (int)devs.size(), (int)nodes.size());
  if (gps.good(ms)) s += say(",\"at\":[%.6f,%.6f]", gps.now.lat, gps.now.lon); if (on_drive) s += say(",\"driving\":%d,\"miles\":%.2f", seen.count, miles); if (levels.size() && (on_sound || page == NOISE)) s += say(",\"db\":%.0f", level); if (alert.size()) s += ",\"alert\":" + quote(alert); return s + say(",\"free\":%llu,\"card\":%s}\n", room, card ? "true" : "false");
}
bool ours(const string &p) { return (!p.compare(0, 7, "Drives/") || !p.compare(0, 7, "Memory/") || !p.compare(0, 6, "Sound/")) && p.find("..") == string::npos; }
void order(const string &l) {
  asked = millis(); unsigned a = 0; int b = 0, k = 0; auto put = [](const string &s) { deck.write((const u8 *)s.data(), s.size()); };
  if (l == "astrid?") put(state());
  else if (sscanf(l.c_str(), "clock %u %d", &a, &b) == 2) { if (a > REAL && !gps.good(millis())) { timeval t{(time_t)a, 0}; settimeofday(&t, 0); } if (abs(b) <= 14 * 3600 && b != zone) { zone = b; kept.putInt("zone", b); } put("ok\n"); }
  else if (l == "list") { for (const char *d : {"Drives", "Memory", "Sound"}) walk(d, [&](const string &p, size_t n) { put(say("file %u ", (unsigned)n) + p + "\n"); }); put("end\n"); }
  else if (sscanf(l.c_str(), "get %u %n", &a, &k) == 1 && k && ours(l.substr(k))) { File f = disk->open((base + "/" + l.substr(k)).c_str()); size_t n = f && f.size() > a && f.seek(a) ? std::min<size_t>(f.size() - a, 65536) : 0; put(say("data %u\n", (unsigned)n)); static u8 b[4096]; uint32_t c = 0; while (n) { size_t r = f.read(b, std::min(n, sizeof b)); if (!r) break; c = esp_rom_crc32_le(c, b, r); deck.write(b, r); n -= r; } put(say("sum %08x\n", (unsigned)c)); }
  else if (sscanf(l.c_str(), "got %u %n", &a, &k) == 1 && k && ours(l.substr(k))) { // the deck has all of this file. It is only taken away when space runs low, and never the one being written
    string p = l.substr(k); File f = disk->open((base + "/" + p).c_str()); bool same = f && f.size() == a; if (f) f.close(); if (same && room < all_room / 4 && p != drive_file && disk->remove((base + "/" + p).c_str())) { measure(); put("gone\n"); } else put("kept\n"); }
  else if (l == "health") put(say("screen %d x %d, memory %u free, %u at worst, cap %d, lora %d, packets %u, satellite lines %u, biggest piece %u, up %u s\n", (int)M5Cardputer.Display.width(), (int)M5Cardputer.Display.height(), (unsigned)ESP.getFreeHeap(), (unsigned)ESP.getMinFreeHeap(), cap, lora_ok, (unsigned)packets, (unsigned)gps.lines, (unsigned)ESP.getMaxAllocHeap(), (unsigned)(millis() / 1000)));
  else if (l == "picture") { put(say("data %u\n", 240 * 135 * 2)); deck.write((const u8 *)c.getBuffer(), 240 * 135 * 2); put("\n"); } // what the screen shows
  else if (l.size() == 5 && !l.compare(0, 4, "key ")) press(l[4] == '!' ? '\n' : l[4]);
  else put("what?\n");
}
void cable() { static string l; while (deck.available()) { char c = deck.read();
#ifdef REHEARSE
    if (l[0] == '$' || (l.empty() && c == '$')) { gps.hear(c, millis()); if (c == '\n') { l.clear(); continue; } }
    if (c == '\n' && l == "wipe") { LittleFS.format(); ESP.restart(); }
    if (c == '\n' && l == "mesh") { nodes = {{1, "Harbor relay", -96, 6, 0, millis()}, {2, "Hilltop", -108, -2, 2, millis() - 240000}, {3, "Node 8f21", -112, -7, 3, millis() - 900000}}; l.clear(); continue; }
#endif
    if (c == '\n') { order(l); l.clear(); } else if (c != '\r' && l.size() < 200) l += c; } }

// ---- the screen. True black, steel for machines, and gold only for Astrid and what needs you
const uint32_t LINE = 0x2A2A2Eu, FOG = 0x8E8E96u, MIST = 0xC4C4C8u, PAPER = 0xF2F2F3u, STEEL = 0x99A1B3u, SIGNAL = 0xD8B56Au, BREACH = 0xF0686Cu, GOOD = 0x62E08Cu, C_WIFI = 0x82A9F2u, C_BLUE = 0xF6E37Eu, C_MESH = 0x5FD08Au, C_SKY = 0x5FD3C9u;
lgfx::VLWfont small_, text_, head_, big_;
#define ASSET(n) extern const u8 n##_vlw[] asm("_binary_assets_" #n "_vlw_start");
ASSET(small) ASSET(text) ASSET(head) ASSET(big)
void font(lgfx::VLWfont &f, const u8 *d) { static lgfx::PointerWrapper w[4]; static int i = 0; w[i].set(d); f.loadFont(&w[i++]); }
int put(const lgfx::IFont &f, int x, int y, uint32_t col, const string &s, textdatum_t d = textdatum_t::top_left) { c.setFont(&f); c.setTextDatum(d); c.setTextColor(col); return c.drawString(s.c_str(), x, y); }
const auto RIGHT = textdatum_t::top_right, MID = textdatum_t::top_center;
string fit(const lgfx::IFont &f, string s, int w) { c.setFont(&f); if (c.textWidth(s.c_str()) <= w) return s; while (s.size() && c.textWidth((s + "…").c_str()) > w) { do s.pop_back(); while (s.size() && ((u8)s.back() & 0xC0) == 0x80); if (s.size() && (u8)s.back() >= 0xC0) s.pop_back(); } return s + "…"; }
uint32_t mix(uint32_t a, uint32_t b, float t) { t = std::max(0.f, std::min(1.f, t)); auto f = [&](int s) { int x = a >> s & 255, y = b >> s & 255; return (uint32_t)(x + (y - x) * t) << s; }; return f(16) | f(8) | f(0); }
/// Astrid's mark, as on the phone: a ring for the person, a hexagon for the machine, and the gold core where they meet. `t` carries the light round both.
void mark(int cx, int cy, int size, float t) {
  static const float H[7][2] = {{50, 50}, {61, 30.9}, {83, 30.9}, {94, 50}, {83, 69.1}, {61, 69.1}, {50, 50}}; float k = 100.f / size, w = 5, lx = -99, ly = -99; if (t >= 0) { t = fmodf(t, 1) * 2; if (t < 1) { lx = 30 + 20 * cosf(t * 2 * PI); ly = 50 - 20 * sinf(t * 2 * PI); } else { t = (t - 1) * 6; int i = std::min(5, (int)t); lx = H[i][0] + (H[i + 1][0] - H[i][0]) * (t - i); ly = H[i][1] + (H[i + 1][1] - H[i][1]) * (t - i); } }
  for (int py = -size * 3 / 10; py <= size * 3 / 10; py++) for (int px = -size / 2; px <= size / 2; px++) { float x = px * k + 52, y = py * k + 50; auto cov = [&](float d) { return std::max(0.f, std::min(1.f, d / k + .5f)); };
    float ring = cov(w - fabsf(hypotf(x - 30, y - 50) - 20)), hex = 0, d = 99; if (x > 44) { for (int i = 0; i < 6; i++) { float dx = H[i + 1][0] - H[i][0], dy = H[i + 1][1] - H[i][1], u = std::max(0.f, std::min(1.f, ((x - H[i][0]) * dx + (y - H[i][1]) * dy) / (dx * dx + dy * dy))); d = std::min(d, hypotf(x - H[i][0] - dx * u, y - H[i][1] - dy * u)); } hex = cov(w - d); } float gem = cov((11.5f - fabsf(x - 50) - fabsf(y - 50)) * .7f); if (ring + hex + gem <= 0) continue;
    float warm = expf(-((x - lx) * (x - lx) + (y - ly) * (y - ly)) / 90); uint32_t o = 0; if (hex > 0) o = mix(o, mix(mix(0x5F6779, STEEL, (x - 52 + 68 - y) / 76), SIGNAL, warm), hex); if (ring > 0) o = mix(o, mix(mix(0xB9C0CE, 0xEEF0F4, (x - 12 + 68 - y) / 72), SIGNAL, warm), ring); if (gem > 0) o = mix(o, SIGNAL, gem); c.drawPixel(cx + px, cy + py, o); }
}
string clock_() { string s = dated() ? stamp(now_() + zone, "%I:%M %p") : ""; return s[0] == '0' ? s.substr(1) : s; }
void bars(int x, int y, int dbm, uint32_t col) { int n = dbm > -55 ? 4 : dbm > -67 ? 3 : dbm > -78 ? 2 : 1; for (int i = 0; i < 4; i++) c.fillRect(x + i * 4, y + 9 - i * 3, 3, 2 + i * 3, i < n ? col : LINE); }
void line(int i, const string &name, const string &more, int dbm, uint32_t col, uint32_t ink = PAPER) { int y = 21 + i * 19; bars(6, y + 1, dbm, col); c.setFont(&small_); int w = c.textWidth(more.c_str()); put(small_, 234, y + 1, FOG, more, RIGHT); put(text_, 28, y - 1, ink, fit(text_, name, 200 - w)); }
void empty(const char *a, const char *b = "") { put(text_, 120, 54, PAPER, a, MID); put(small_, 120, 76, FOG, b, MID); }
string ago(uint32_t t) { uint32_t s = (millis() - t) / 1000; return s < 60 ? "now" : s < 3600 ? say("%u min", (unsigned)(s / 60)) : say("%u h", (unsigned)(s / 3600)); }
string size_(u64 n) { return n > 1000000000ULL ? say("%.1f GB", n / 1e9) : say("%.1f MB", n / 1e6); }
uint32_t hue(float db) { static const struct { float v; uint32_t c; } R[] = {{0, 0x123B66}, {.2, 0x2A6FB0}, {.38, 0x5B62D0}, {.52, 0x9A4FC0}, {.64, 0xE0508C}, {.76, 0xFF6A42}, {.88, 0xFFA640}, {1, 0xFFF0C4}}; float v = std::max(0.f, std::min(1.f, (db - 32) / 53)); for (int i = 0; i < 7; i++) if (v <= R[i + 1].v) return mix(R[i].c, R[i + 1].c, (v - R[i].v) / (R[i + 1].v - R[i].v)); return R[7].c; }
int rows_() { return page == WIFI ? nets.size() : page == TOOTH ? devs.size() : page == MESH ? nodes.size() : 0; }

void home() {
  const int X = 70, Y = 72; for (int r : {24, 40, 56}) c.drawCircle(X, Y, r, r == 56 ? LINE : 0x1C1C20u); uint32_t ms = millis(); float turn = ms % 6000 / 6000.f * 2 * PI;
  for (int i = 0; i < 14; i++) c.drawLine(X + 24 * cosf(turn - i * .03f), Y + 24 * sinf(turn - i * .03f), X + 56 * cosf(turn - i * .03f), Y + 56 * sinf(turn - i * .03f), mix(0x2C3038, 0, i / 14.f));
  auto dot = [&](u64 key, int dbm, uint32_t seen_, uint32_t col, float s) { uint32_t h = (uint32_t)((key * 0x9E3779B97F4A7C15ULL) >> 32); float a = h % 6283 / 1000.f, r = 26 + 29 * std::max(0.f, std::min(1.f, (-dbm - 38) / 58.f)), dim = std::min(1.f, (ms - seen_) / 45000.f); float lit = fmodf(turn - a + 4 * PI, 2 * PI) / (2 * PI); c.fillSmoothCircle(X + r * cosf(a), Y + r * sinf(a), s, mix(mix(col, PAPER, lit < .06f ? .6f : 0), 0, .15f + dim * .7f)); };
  for (auto &n : nets) dot(n.mac, n.dbm, n.seen, C_WIFI, 1.5); for (auto &d : devs) dot(d.mac, d.dbm, d.seen, d.mark == TOOL ? BREACH : C_BLUE, d.mark == TOOL ? 3 : 1.5); for (auto &n : nodes) if (ms - n.seen < 1800000) dot(n.num, n.dbm, ms, C_MESH, 2); mark(X, Y, 40, ms % 2600 / 2600.f);
  struct { int n; const char *a, *b; uint32_t col; } R[] = {{(int)nets.size(), "network", "networks", C_WIFI}, {(int)devs.size(), "Bluetooth", "Bluetooth", C_BLUE}, {(int)nodes.size(), "mesh", "mesh", C_MESH}, {(int)gps.sky.size(), "satellite", "satellites", C_SKY}};
  for (int i = 0; i < 4; i++) { int y = 22 + i * 23; put(head_, 168, y, R[i].n ? PAPER : FOG, say("%d", R[i].n), RIGHT); put(small_, 174, y + 8, R[i].n ? R[i].col : FOG, R[i].n == 1 ? R[i].a : R[i].b); }
  put(small_, 234, 119, alert.size() ? BREACH : on_drive ? SIGNAL : FOG, alert.size() ? alert : on_drive ? say("Driving, %d found", seen.count) : "Enter starts a drive", RIGHT);
}
void driving() {
  bool ok = gps.good(millis()); if (!on_drive) { empty("Map Wi-Fi as you travel", "Enter starts. It joins no network"); put(small_, 120, 100, ok ? GOOD : FOG, ok ? "Satellites found" : gps.sky.size() ? many(gps.sky.size(), "satellite", "satellites") + " in view, no place yet" : gps.lines ? "No satellites yet. Go near a window" : "No satellite receiver found", MID); return; }
  put(big_, 6, 18, PAPER, say("%d", seen.count)); put(small_, 8, 66, FOG, seen.count == 1 ? "network found" : "networks found"); int s = (millis() - drive_from) / 1000;
  put(text_, 8, 86, PAPER, say("%.1f mi", miles)); put(text_, 68, 86, PAPER, ok ? say("%.0f mph", gps.now.mph < 1.5 ? 0 : gps.now.mph) : "–"); put(small_, 8, 108, ok ? FOG : SIGNAL, ok ? (s < 3600 ? say("%d min", s / 60) : say("%d h %d min", s / 3600, s / 60 % 60)) + say(", within %.0f ft", gps.now.acc * 3.28) : "Waiting for satellites");
  c.drawRoundRect(136, 20, 100, 94, 6, LINE); if (trail.size() > 1) { float a = 99, b = -99, d = 999, e = -999; for (auto &p : trail) { a = std::min(a, p.first); b = std::max(b, p.first); d = std::min(d, p.second); e = std::max(e, p.second); } float kx = cosf(a * PI / 180), z = std::max({b - a, (e - d) * kx, .0015f}); auto at = [&](std::pair<float, float> p) { return std::pair<int, int>{186 + (p.second - (d + e) / 2) * kx / z * 80, 67 - (p.first - (a + b) / 2) / z * 76}; };
    auto o = at(trail[0]); for (size_t i = 1; i < trail.size(); i++) { auto q = at(trail[i]); c.drawLine(o.first, o.second, q.first, q.second, mix(0x3A3E48, STEEL, i / (float)trail.size())); o = q; } c.fillSmoothCircle(o.first, o.second, 3, PAPER); } else put(small_, 186, 60, FOG, "Your way", MID);
  put(small_, 234, 119, FOG, "Enter stops", RIGHT);
}
void air() {
  if (!lora_ok) return empty("No LoRa radio found", "Switch off, then add the Cap LoRa-1262"); int best = 0; for (int i = 0; i < BINS; i++) if (band_now[i] > band_now[best]) best = i;
  for (int i = 0; i < BINS; i++) { int h = std::max(0, std::min(34, (int)((band_now[i] - quiet + 4) * 34 / 40))); c.fillRect(16 + i * 2, 54 - h, 2, h, mix(0x3A4356, C_MESH, h / 26.f)); }
  static uint16_t ramp[256]; if (!ramp[255]) for (int i = 0; i < 256; i++) ramp[i] = c.color888(0, 0, 0) | c.color24to16(hue(28 + i * 57 / 255.f) & (i < 24 ? 0 : 0xFFFFFF)); for (int y = 0; y < DEEP; y++) { u8 *r = fall[(fall_at - y + DEEP) % DEEP]; for (int i = 0; i < BINS; i++) if (r[i] >= 24) c.fillRect(16 + i * 2, 57 + y, 2, 1, ramp[r[i]]); }
  for (int m : {902, 915, 928}) put(small_, m == 902 ? 16 : m == 915 ? 120 : 224, 119, FOG, say("%d", m), m == 902 ? textdatum_t::top_left : m == 915 ? MID : RIGHT); put(small_, 234, 17, MIST, say("%.2f MHz  %d dBm", 902.125 + best * .25, band_now[best]), RIGHT);
}
void sky() {
  const int X = 66, Y = 74; for (int r : {18, 36, 54}) c.drawCircle(X, Y, r, r == 54 ? LINE : 0x1C1C20u); c.drawLine(X - 54, Y, X + 54, Y, 0x1C1C20u); c.drawLine(X, Y - 54, X, Y + 54, 0x1C1C20u); put(small_, X, 15, FOG, "N", MID);
  for (auto &s : gps.sky) { float a = s.dir * PI / 180, r = 54 * (90 - s.up) / 90.f; uint32_t col = s.sys == 'G' ? C_SKY : s.sys == 'R' ? C_BLUE : s.sys == 'E' ? C_WIFI : 0xE58AA6u; if (s.snr) c.fillSmoothCircle(X + r * sinf(a), Y - r * cosf(a), 2 + s.snr / 22.f, mix(col, 0, s.snr > 24 ? 0 : .35f)); else c.drawCircle(X + r * sinf(a), Y - r * cosf(a), 2, LINE + 0x202020); }
  bool ok = gps.good(millis()); int x = 136; put(head_, x, 20, ok ? PAPER : FOG, ok ? say("%d used", gps.used) : gps.sky.size() ? "Searching" : "Listening"); put(small_, x, 46, FOG, gps.sky.size() ? say("of %d in view", (int)gps.sky.size()) : gps.lines ? "Go outside" : "No receiver");
  if (ok) { put(small_, x, 66, MIST, say("Within %.0f feet", gps.now.acc * 3.28)); put(small_, x, 82, MIST, say("%.0f feet up", gps.now.alt * 3.28084)); put(small_, x, 98, MIST, say("%.0f mph", gps.now.mph < 1.5 ? 0 : gps.now.mph)); }
}
void noise() {
  if (levels.empty()) return empty("Listening", "Only the loudness is measured"); int w = put(big_, 8, 18, PAPER, say("%.0f", level)); put(text_, 14 + w, 46, FOG, "dB"); put(small_, 234, 24, on_sound ? SIGNAL : FOG, on_sound ? gps.good(millis()) ? "Mapping" : "Waiting for satellites" : "Enter maps it", RIGHT); put(small_, 234, 42, FOG, say("Loudest %.0f", loudest), RIGHT); put(small_, 8, 68, MIST, like(level));
  for (size_t i = 0; i < levels.size(); i++) { int h = std::max(1, std::min(42, (int)((levels[i] - 22) * 42 / 68))); c.fillRect(234 - (levels.size() - i) * 2, 131 - h, 1, h, hue(levels[i])); }
}
void self() {
  const int X = 52, Y = 74; c.drawCircle(X, Y, 42, LINE); c.drawCircle(X, Y, 14, 0x1C1C20u); float bx = std::max(-1.f, std::min(1.f, ax)), by = std::max(-1.f, std::min(1.f, ay)); bool flat = fabsf(ax) < .03 && fabsf(ay) < .03; c.fillSmoothCircle(X + bx * 36, Y - by * 36, 5, flat ? GOOD : PAPER); put(small_, X, 119, FOG, flat ? "Level" : say("%.0f degrees", atan2f(hypotf(ax, ay), fabsf(az)) * 180 / PI), MID);
  struct { const char *a; string b; } R[] = {{"Battery", battery < 0 ? "–" : say("%d%%", battery)}, {card ? "Card, free" : "Inside, free", size_(room)}, {"LoRa", lora_ok ? many(packets, "packet", "packets") : "Not found"}, {"Deck", with_deck() ? "Connected" : "Plug in USB"}, {"Version", string(VERSION " ") + id}}; for (int i = 0; i < 5; i++) { put(small_, 112, 24 + i * 19, FOG, R[i].a); put(small_, 234, 24 + i * 19, PAPER, R[i].b, RIGHT); }
}
void draw() {
  c.fillScreen(0u); if (page != HOME) put(small_, 6, 2, PAPER, NAMES[page]); else put(small_, 6, 2, PAPER, clock_().empty() ? "Astrid" : clock_()); for (int i = 0; i < PAGES; i++) c.fillRect(80 + i * 6, 8, 3, 2, i == page ? PAPER : LINE); int x = 234; if (battery >= 0) x -= put(small_, x, 2, battery < 15 ? BREACH : MIST, say("%d%%", battery), RIGHT) + 8; if (with_deck()) x -= put(small_, x, 2, GOOD, "Deck", RIGHT) + 8;
  if (gps.good(millis())) { c.fillSmoothCircle(x - 3, 9, 2, C_SKY); x -= 12; } if (on_drive && page != HOME && page != DRIVING) c.fillSmoothCircle(x - 3, 9, 2, SIGNAL);
  top_ = std::max(0, std::min(top_, rows_() - 6));
  switch (page) { case HOME: home(); break; case DRIVING: driving(); break; case AIR: air(); break; case SKY: sky(); break; case NOISE: noise(); break; case SELF: self(); break;
    case WIFI: if (nets.empty()) empty("Listening", "2.4 GHz networks appear here"); for (int i = 0; i < 6 && top_ + i < (int)nets.size(); i++) { auto &n = nets[top_ + i]; line(i, n.name.size() ? n.name : "Hidden name", say("%s  %d", security(n.auth), n.chan), n.dbm, C_WIFI, *odd(n.mac) ? BREACH : n.name.size() ? PAPER : FOG); } break;
    case TOOTH: if (devs.empty()) empty("Listening", "Bluetooth devices appear here"); for (int i = 0; i < 6 && top_ + i < (int)devs.size(); i++) { auto &d = devs[top_ + i]; bool n = d.name.size(); line(i, n ? d.name : *d.what ? d.what : "Unknown", n && *d.what ? fit(small_, d.what, 90) : say("%d dBm", d.dbm), d.dbm, C_BLUE, d.mark == TOOL ? BREACH : n || *d.what ? PAPER : FOG); } break;
    case MESH: if (!lora_ok) empty("No LoRa radio found", "Switch off, then add the Cap LoRa-1262"); else if (nodes.empty()) empty("Listening for the mesh", say("LongFast at %.3f MHz", MESH_AT / 1e6).c_str()); for (int i = 0; i < 6 && top_ + i < (int)nodes.size(); i++) { auto &n = nodes[top_ + i]; line(i, n.name, (n.hops > 0 ? many(n.hops, "hop", "hops") + "  " : "") + ago(n.seen), n.dbm + 40, C_MESH); } break; }
  if (int n = rows_(); n > 6) { int h = std::max(8, 112 * 6 / n); c.fillRect(238, 20 + (112 - h) * top_ / (n - 6), 2, h, 0x4C4F59u); }
  if (bannered && millis() - bannered < 6000) { c.fillRect(0, 113, 240, 22, 0x161618u); c.drawFastHLine(0, 113, 240, banner == alert ? BREACH : 0x4C4F59u); put(small_, 120, 118, banner == alert ? BREACH : PAPER, fit(small_, banner, 230), MID); } c.pushSprite(0, 0);
}

// ---- keys: the arrows change page and scroll, Enter starts and stops, 1 to 9 jump
void act() { switch (page) { case HOME: case DRIVING: drive(!on_drive); if (on_drive) page = DRIVING; break; case NOISE: sound_map(!on_sound); break; default: break; } }
void press(char x) { auto go = [](int p) { page = (p + PAGES) % PAGES; top_ = 0; }; if (x == '\n') act(); else if (x == '/') go(page + 1); else if (x == ',') go(page - 1); else if (x == '.') top_ += 3; else if (x == ';') top_ -= 3; else if (x == '`') go(HOME); else if (x >= '1' && x <= '9') go(x - '1'); else if (page == NOISE && (x == '[' || x == ']')) { offset += x == ']' ? 1 : -1; kept.putFloat("db", offset); tell(say("Shows %.0f dB for full scale", offset)); } }
void keys() {
  M5Cardputer.update(); auto &k = M5Cardputer.Keyboard; if (!k.isChange() || !k.isPressed()) return; bool dark = !light; wake(); if (dark) return; auto s = k.keysState(); if (s.enter) press('\n'); if (s.tab) press('/'); for (char x : s.word) press(x);
}
void dim() { uint32_t s = (millis() - touched) / 1000; int l = with_deck() ? s > 120 ? 40 : 160 : s > 150 ? 0 : s > 45 ? 25 : 160; if (l != light) { light = l; M5Cardputer.Display.setBrightness(l); if (!l) M5Cardputer.Display.sleep(); else M5Cardputer.Display.wakeup(); } }

void setup() {
  auto cfg = M5.config(); cfg.internal_spk = false; M5Cardputer.begin(cfg, true); M5Cardputer.Display.setBrightness(160); c.setColorDepth(16); c.createSprite(240, 135); font(small_, small_vlw); font(text_, text_vlw); font(head_, head_vlw); font(big_, big_vlw); c.fillScreen(0u); mark(120, 66, 110, -1); c.pushSprite(0, 0);
  u8 m[6]; esp_efuse_mac_get_default(m); snprintf(id, sizeof id, "%02X%02X", m[4], m[5]); static string serial = string("ASTRID") + id; USB.manufacturerName("Astrid"); USB.productName("Astrid Cardputer"); USB.serialNumber(serial.c_str()); deck.setRxBufferSize(1024); deck.begin(); USB.begin();
  kept.begin("astrid"); zone = kept.getInt("zone", 0); offset = kept.getFloat("db", 108); on_sound = kept.getBool("sound", false); auto mc = M5.Mic.config(); mc.magnification = 2; /* the library halves it */ mc.noise_filter_level = 0; mc.over_sampling = 1; M5.Mic.config(mc);
  static m5::PI4IOE5V6408_Class wing(0x43, 400000, &m5::In_I2C); cap = wing.begin(); if (cap) { wing.setDirection(0, true); wing.setHighImpedance(0, false); wing.digitalWrite(0, true); } // the antenna's switch
  for (int p : {5, 12}) { pinMode(p, OUTPUT); digitalWrite(p, HIGH); } SPI.begin(40, 39, 14, -1); card = SD.begin(12, SPI, 20000000); if (card) { disk = &SD; base = "/Astrid"; SD.mkdir("/Astrid"); } else LittleFS.begin(true); for (const char *d : {"Drives", "Memory", "Sound"}) disk->mkdir((base + "/" + d).c_str()); measure();
  Serial1.setRxBufferSize(2048); Serial1.begin(115200, SERIAL_8N1, 15, 13);
  lora.tcxoVoltage = RadioLibTCXOVoltage_t::Voltage3V0; lora.useRegulatorLDO = true; ConfigLoRa_t lc; lc.frequency = MESH_AT; lc.bandwidth = 250000; lc.spreadingFactor = 11; lc.codingRate = 5; lc.syncWord = 0x2b; lc.preambleLength = 16; lora_ok = lora.begin(lc) == RADIOLIB_ERR_NONE; if (lora_ok) { lora.setStandbyXOSC(true); lora.setRxBoostedGainMode(true); lora.setDio1Action(on_packet); lora.startReceive(); }
  heard = xQueueCreate(48, sizeof(Raw)); WiFi.persistent(false); WiFi.setAutoReconnect(false); WiFi.mode(WIFI_STA); wifi_country_t w{"01", 1, 13, 20, WIFI_COUNTRY_POLICY_MANUAL}; esp_wifi_set_country(&w); NimBLEDevice::init(""); blue = NimBLEDevice::getScan(); blue->setScanCallbacks(&ear, true); blue->setActiveScan(false); blue->setMaxResults(0); blue->setInterval(100); blue->setWindow(99);
  started = millis(); wake(); if (kept.getBool("drive", false)) drive(true);
}
void loop() {
  static uint32_t drawn = 0, looked = 0, noted = 0; keys(); cable(); place(); radio(); sound(); listen(); dim(); uint32_t ms = millis();
  if (ms - looked > 2000) { looked = ms; battery = M5.Power.getBatteryLevel(); watch(); }
  if (ms - started > 45000 && dated() && (!noted || ms - noted > (on_drive && gps.good(ms) && gps.now.mph > 1.5 ? 180000u : 900000u)) && nets.size() + devs.size()) { noted = ms; remember("signal", many(nets.size(), "network", "networks") + ", " + say("%d Bluetooth", (int)devs.size()), "Heard by the Cardputer"); }
  if (light && ms - drawn > 66) { drawn = ms; if (page == SELF && M5.Imu.update()) M5.Imu.getAccel(&ax, &ay, &az); draw(); } delay(2);
}
