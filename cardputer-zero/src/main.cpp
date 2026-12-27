// Astrid on the CardputerZero: the small screen's menu, and everything that listens behind it. With a big screen on HDMI it also starts Astrid Deck there (deck/app.py) and becomes its remote.
// It listens: Wi-Fi and Bluetooth are scanned passively, the infrared lamp and the speaker stay off. The LoRa radio sends only what its owner writes on the mesh, and what a node owes the others then (mesh.h). It joins the one Wi-Fi network its owner chooses. Bluetooth addresses are never written down.
#include <lgfx/v1/platforms/common.hpp>
#include <lgfx/v1/LGFX_Sprite.hpp>
#include <lgfx/v1/lgfx_fonts.hpp>
#include <ifaddrs.h>
#include <map>
#include "hw.h"
#include "mesh.h"
#include "icons.h"
#define VERSION "1.0"
#ifdef UCONSOLE // the same program on ClockworkPi's uConsole (uconsole/build.sh): no small screen, camera or LoRa there; a mobile module instead, and a Deck that is always on
#define NAME "uConsole"
#define KIND "uconsole"
#define SKY_PORT "/dev/astrid-gnss"
const bool DESK = true;
#else
#define NAME "CardputerZero"
#define KIND "cardputer-zero"
#define SKY_PORT "/dev/serial0"
const bool DESK = false;
#endif
typedef std::lock_guard<std::recursive_mutex> Lock; std::recursive_mutex all; // one lock for everything below: the listeners hold it for a moment, the screen while it draws
const bool DEMO = getenv("ASTRID_DEMO"); const string HERE = getenv("ASTRID_HOME") ? getenv("ASTRID_HOME") : "/astrid", OWN = HERE + "/own", RUN = getenv("ASTRID_RUN") ? getenv("ASTRID_RUN") : "/run/astrid";

// ---- what it knows
enum Page { MENU, DECK, DRIVING, NEAR, CAMERA, AIR, NOISE, SKY, KEPT, NETWORK, SETTINGS, MESH };
struct Item { Page page; const char *icon, *name; }; const Item ITEMS[] = {{DECK, I_COMPUTER, "Big screen"}, {DRIVING, I_DIRECTIONS_CAR, "Drive"}, {NEAR, I_RADAR, "Nearby"}, {MESH, I_HUB, "Mesh"}, {CAMERA, I_PHOTO_CAMERA, "Camera"}, {AIR, I_SENSORS, "Airwaves"}, {NOISE, I_GRAPHIC_EQ, "Sound"}, {SKY, I_SATELLITE_ALT, "Sky"}, {KEPT, I_FOLDER, "Collected"}, {NETWORK, I_WIFI, "Network"}, {SETTINGS, I_TUNE, "Settings"}};
struct { double lat, lon; float acc; uint32_t at = 0; } guess; /* where the networks around say it is, when no satellites are heard: deck/place.py. Never used for a drive */ Gps gps; Seen seen; Meter meter; Stay stay; vector<Net> nets; vector<Dev> devs; vector<Node> nodes; Mesh mesh; uint32_t talk = 0; vector<uint32_t> offers; std::map<string, string> kept;
Page page = MENU; int chosen = 0, at_ = 0, top_ = 0, tab = 0, battery = -1, light = 255; bool charging = false, dirty = true, quit_ = false; uint32_t touched = 0, started = 0, asked = 0, bannered = 0; string alert, banner, id;
bool on_drive = false, on_sound = false; string drive_file; uint32_t drive_from = 0; double miles = 0; Fix last_fix; vector<std::pair<float, float>> trail; int trail_skip = 1;
float level = 0, loudest = 0; vector<float> levels; uint32_t packets = 0, sent = 0; bool lora_ok = false, cap = false; u64 all_room = 0, room = 0; float tilt[3] = {0, 0, 1};
std::atomic<uint32_t> cook_at{90000}; // when what is new is next worked out for the big screen; never while one is connected (astrid-cook.service)
string joined, address_; int joined_dbm = 0; vector<string> known; string joining, sync_said; uint32_t synced = 0; std::atomic<bool> syncing{false}, shooting{false}; bool hdmi = false; Camera cam; uint32_t film_from = 0; string film;
struct Shot { string file; bool video; long bytes; uint32_t t; }; vector<Shot> shots; int shot_at = 0; string shot_file; vector<u8> shot_jpg; uint32_t shot_until = 0; int drives = 0, places = 0;
string typing, typed, typing_note; size_t typing_most = 63; std::function<void(const string &)> on_typed; bool secret = false; bool open_ = false; int sure = -1; uint32_t sure_at = 0; std::map<string, string> deck; vector<string> to_deck; // what the deck last said of itself, and what it is to be told
uint32_t now_() { return time(nullptr); } bool dated() { return now_() > REAL; } bool with_deck() { return asked && ms() - asked < 9000; } bool lit() { return light > 0; }
void wake() { touched = ms(); dirty = true; } void tell(const string &s) { Lock l(all); banner = s; bannered = ms(); dirty = true; }
string local(uint32_t t, const char *f) { time_t v = t; struct tm x; localtime_r(&v, &x); char b[60]; return string(b, strftime(b, sizeof b, f, &x)); }
void set(const string &k, const string &v) { Lock l(all); if (kept[k] == v) return; kept[k] = v; string o; for (auto &e : kept) o += e.first + " " + e.second + "\n"; string p = HERE + "/settings"; if (spit(p + ".new", o)) rename((p + ".new").c_str(), p.c_str()); }
int number(const char *k, int d) { Lock l(all); auto o = kept.find(k); return o == kept.end() ? d : atoi(o->second.c_str()); }

// ---- keeping it, on the same card as the system
void measure() { struct statvfs s; if (!statvfs(OWN.c_str(), &s)) { Lock l(all); all_room = (u64)s.f_blocks * s.f_frsize; room = (u64)s.f_bavail * s.f_frsize; } }
bool append(const string &path, const char *head, const string &rows) {
  if (rows.empty()) return true; if (room < 60000000) { static uint32_t said = 0; if (!said || ms() - said > 60000) { said = ms(); tell("Storage is full. Copy it out and make space"); } return false; }
  int f = open((OWN + "/" + path).c_str(), O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0640); bool ok = f >= 0; string o = ok && !lseek(f, 0, SEEK_END) ? head + rows : rows; ok = ok && write(f, o.data(), o.size()) == (ssize_t)o.size(); if (f >= 0) { fdatasync(f); close(f); } if (!ok) tell("Not saved. Check the card"); return ok;
}
void remember(const char *kind, const string &title, const string &said) {
  if (!dated()) return; string o; { Lock l(all); uint32_t t = now_(); o = say("{\"t\":%u,\"kind\":\"%s\",\"title\":", t, kind) + quote(title); if (said.size()) o += ",\"said\":" + quote(said); if (gps.at && ms() - gps.at < (guess.at && ms() - guess.at < 600000 ? 120000u : 3600000u)) o += say(",\"at\":[%.5f,%.5f]", gps.now.lat, gps.now.lon); else if (guess.at && ms() - guess.at < 600000) o += say(",\"at\":[%.5f,%.5f],\"within\":%.0f", guess.lat, guess.lon, guess.acc); if (battery >= 0) o += say(",\"battery\":%d", battery);
    auto list = [&](const char *k, const vector<string> &v) { if (v.empty()) return; o += string(",\"") + k + "\":["; for (size_t i = 0; i < v.size(); i++) { if (i) o += ','; o += v[i]; } o += ']'; }; vector<string> v;
    for (auto &n : nets) if (n.name.size() && !leave_out(n.name) && v.size() < 48) v.push_back("{\"name\":" + quote(n.name) + say(",\"security\":\"%s\",\"channel\":%d,\"mhz\":%d,\"dbm\":%d}", security(n.auth), n.chan, n.chan == 14 ? 2484 : 2407 + 5 * n.chan, n.dbm)); list("networks", v); v.clear();
    for (auto &d : devs) if (d.name.size() && !leave_out(d.name) && v.size() < 40) v.push_back("{\"name\":" + quote(d.name) + (*d.what ? ",\"what\":" + quote(d.what) : "") + say(",\"dbm\":%d}", d.dbm)); list("devices", v); v.clear();
    std::map<string, int> kinds; for (auto &d : devs) if (d.name.empty()) kinds[*d.what ? d.what : "Unknown"]++; if (kinds.size()) { o += ",\"unnamed\":{"; bool first = true; for (auto &k : kinds) { o += (first ? "" : ",") + quote(k.first) + say(":%d", k.second); first = false; } o += '}'; }
    for (auto &n : nodes) if (ms() - n.seen < 1800000) v.push_back("{\"name\":" + quote(n.name) + (n.hops >= 0 ? say(",\"hops\":%d", n.hops) : "") + say(",\"snr\":%.1f,\"dbm\":%d}", n.snr, n.dbm)); list("mesh", v); v.clear();
    for (auto &s : gps.sky) v.push_back(say("{\"name\":\"%c%d\",\"what\":\"%s\",\"up\":%d,\"dir\":%d,\"snr\":%d}", s.sys, s.id, s.sys == 'G' ? "GPS" : s.sys == 'R' ? "GLONASS" : s.sys == 'E' ? "Galileo" : s.sys == 'J' ? "QZSS" : "BeiDou", s.up, s.dir, s.snr)); list("satellites", v); }
  append("Memory/" + stamp(now_(), "%Y-%m-%d") + ".jsonl", "", o + "}\n");
}
void count_kept() { vector<Shot> v; for (auto &n : names(OWN + "/Pictures")) { size_t d = n.find('-'); bool mp4 = n.size() > 4 && !n.compare(n.size() - 4, 4, ".mp4"); if (d != string::npos && (mp4 || (n.size() > 4 && !n.compare(n.size() - 4, 4, ".jpg")))) v.push_back({n, mp4, size_of(OWN + "/Pictures/" + n), (uint32_t)atoll(n.c_str() + d + 1)}); }
  std::sort(v.begin(), v.end(), [](const Shot &a, const Shot &b) { return a.t > b.t; }); string s = slurp(OWN + "/Sound/sound-map.csv", 50 << 20); int p = std::count(s.begin(), s.end(), '\n'); int d = names(OWN + "/Drives").size(); Lock l(all); shots = v; places = std::max(0, p - 1); drives = d; dirty = true; }

// ---- the drive, and what was heard
void drive(bool on) {
  string s; { Lock l(all); if (on == on_drive) return; on_drive = on; set("drive", on ? "1" : "0"); wake(); if (on) { seen.clear(); miles = 0; trail.clear(); trail_skip = 1; drive_file.clear(); drive_from = ms(); last_fix = Fix(); return tell(gps.good(ms()) ? "Driving" : "Starts once satellites are found"); } if (!seen.count) return; s = many(seen.count, "network", "networks") + say(" in %.1f miles", miles); }
  remember("drive", "Wardriving", s); tell("Saved: " + s); count_kept(); cook_at = ms() + 5000;
}
void sound_map(bool on) { string r; int n; { Lock l(all); on_sound = on; set("sound", on ? "1" : "0"); if (!on) r = stay.close(); n = stay.places; if (!on) stay.places = 0; } if (!on) { append("Sound/sound-map.csv", SOUND, r); if (n) remember("sound", "Sound map", many(n, "place", "places")); } tell(on ? "Sound map on. Only loudness is kept" : "Sound map off"); }
string drive_head() { return string(DRIVE).replace(string(DRIVE).find("Cardputer-Adv"), 13, NAME); }
void networks(const vector<Net> &got) {
  string rows, file; { Lock l(all); uint32_t t = ms(); bool here = on_drive && gps.good(t) && dated();
    for (Net x : got) { auto o = std::find_if(nets.begin(), nets.end(), [&](const Net &a) { return a.mac == x.mac; }); if (o == nets.end()) nets.push_back(x); else { if (x.name.empty()) x.name = o->name; *o = x; } if (here && t - x.seen < 4000 && !leave_out(x.name) && seen.take(x.mac, x.dbm)) rows += row(x, now_(), gps.now); }
    nets.erase(std::remove_if(nets.begin(), nets.end(), [&](const Net &a) { return t - a.seen > (DESK ? 150000 : 45000) && (int32_t)(t - a.seen) > 0; }), nets.end()); std::sort(nets.begin(), nets.end(), [](const Net &a, const Net &b) { return a.dbm > b.dbm; }); if (nets.size() > 300) nets.resize(300); if (page == NEAR || page == DRIVING || page == NETWORK || page == MENU) dirty = true;
    if (rows.size()) { if (drive_file.empty()) drive_file = "Drives/drive-" + stamp(now_(), "%Y-%m-%d-%H-%M-%S") + ".csv"; file = drive_file; } }
  if (rows.size()) append(file, drive_head().c_str(), rows);
}
void announced(u64 mac, int dbm, const u8 *ad, size_t n) {
  Lock l(all); uint32_t t = ms(); auto o = std::find_if(devs.begin(), devs.end(), [&](const Dev &a) { return a.mac == mac; }); bool fresh = o == devs.end(); if (fresh) { if (devs.size() >= 300) devs.erase(std::min_element(devs.begin(), devs.end(), [](const Dev &a, const Dev &b) { return a.seen < b.seen; })); devs.push_back({mac, "", "", 0, false, (int8_t)dbm, t, t}); o = devs.end() - 1; }
  const char *was = o->what; u8 mark = o->mark; advert(ad, n, *o); if (!*o->what) { o->what = was; o->mark = mark; } o->dbm = dbm; o->seen = t; if (fresh && o->offer) offers.push_back(t);
}
void tidy() { Lock l(all); uint32_t t = ms(); devs.erase(std::remove_if(devs.begin(), devs.end(), [&](const Dev &a) { return t - a.seen > 60000; }), devs.end()); std::sort(devs.begin(), devs.end(), [](const Dev &a, const Dev &b) { return a.dbm > b.dbm; }); offers.erase(std::remove_if(offers.begin(), offers.end(), [&](uint32_t a) { return t - a > 60000; }), offers.end()); if (page == NEAR || page == MENU) dirty = true; }
/// Something worth a look. Each is a sign, not proof.
void watch() {
  string a; bool fresh = false; { Lock l(all); uint32_t t = ms(); for (auto &n : nets) if (*odd(n.mac)) a = odd(n.mac); if (offers.size() >= 25 && t - started > 75000 && !(gps.good(t) && gps.now.mph > 3)) a = "Bluetooth pop-up spam";
    for (auto &d : devs) { if (strstr(d.what, " away from ") && d.dbm > -80 && d.seen - d.first > 600000) a = string(d.what).substr(0, strcspn(d.what, " ")) + say(" near you for %d minutes", (int)((d.seen - d.first) / 60000)); if (d.mark == TOOL) a = string(d.what) + " nearby"; }
    static std::map<string, uint32_t> said; string key = a.substr(0, a.find(" near you")); if (a.size() && alert.empty() && (!said.count(key) || t - said[key] > 21600000)) { said[key] = t; fresh = true; } if (alert != a) dirty = true; alert = a; }
  if (fresh) { remember("threat", a, "Heard by the " NAME ". A sign, not proof."); tell(a); wake(); }
}

// ---- the listeners, each on its own thread
uint32_t rests(); bool calm(); // on the uConsole the chip is also used to connect to devices, and to play sound: this listener lets go of it then, or holds back
void ear_wifi() { // a scan takes four seconds in which the network is five times slower: on the uConsole, which is worked with, there is one a minute unless somebody looks or drives
  uint32_t at = 0; while (!quit_) { int code; string t = run({"iw", "dev", "wlan0", "scan", "passive"}, 12, &code); if (!code) networks(heard(t, ms())); bool fast; { Lock l(all); fast = on_drive || page == NEAR || page == NETWORK || page == DECK; }
    if (ms() - at > 4000) { at = ms(); string k = run({"iw", "dev", "wlan0", "link"}, 4), n, ip; int d = 0; size_t i = k.find("SSID: "); if (i != string::npos) n = clean(k.substr(i + 6, k.find('\n', i) - i - 6)); if ((i = k.find("signal: ")) != string::npos) d = atoi(k.c_str() + i + 8);
      ifaddrs *f = 0; if (!getifaddrs(&f)) { for (auto *a = f; a; a = a->ifa_next) if (a->ifa_addr && a->ifa_addr->sa_family == AF_INET && !strcmp(a->ifa_name, "wlan0")) { char b[32]; ip = inet_ntop(AF_INET, &((sockaddr_in *)a->ifa_addr)->sin_addr, b, sizeof b); } freeifaddrs(f); } Lock l(all); if (n != joined || ip != address_) dirty = true; joined = n; address_ = ip; joined_dbm = d; }
    for (int w = code ? 1500 : calm() ? (on_drive ? 8000 : 90000) : fast ? 200 : DESK ? 60000 : 9000; w > 0 && !quit_; w -= 200) { rest(200); Lock l(all); if (!code && !calm() && (on_drive || page == NEAR || page == NETWORK)) break; } }
}
void ear_blue() { Blue b; uint32_t at = 0, up = 0; bool soft = false; while (!quit_) { if (b.s >= 0 && soft != calm()) { up = 0; close(b.s); b.s = -1; } if (rests()) { if (b.s >= 0) { b.order(0x200c, {0, 0}); close(b.s); b.s = -1; } rest(500); continue; } if (b.s < 0 && !b.open_(soft = calm())) { rest(3000); continue; } if (!up) up = ms(); b.hear(announced); if (ms() - at > 2000) { at = ms(); tidy(); } if (ms() - up > (DESK ? 60000 : 600000)) { up = 0; close(b.s); b.s = -1; } } } // a new start now and then: the chip loses the scan when its driver restarts
void ear_sky() {
  int f = -1; uint32_t set_ = 0, last = 0, heard_ = 0; static int skip = 0; while (!quit_) { if (f < 0) { f = serial(SKY_PORT, B115200); heard_ = ms(); if (f < 0) { rest(3000); continue; } } pollfd p{f, POLLIN, 0}; char b[512]; ssize_t n = poll(&p, 1, 1000) > 0 ? read(f, b, sizeof b) : 0; if (n < 0 || ms() - heard_ > 20000) { close(f); f = -1; continue; } if (!n) continue; heard_ = ms();
    bool clock = false; { Lock l(all); bool news = false; for (int i = 0; i < n; i++) news |= gps.hear(b[i], ms()); if (!news) continue; if (page == SKY || page == DRIVING || page == MENU) dirty = true;
      if (gps.fix && gps.utc > REAL && ms() - set_ > 60000 && abs((int64_t)gps.utc - now_()) > 2) { timeval t{(time_t)gps.utc, 0}; clock = !settimeofday(&t, 0); set_ = ms(); }
      if (on_drive && gps.good(ms()) && ms() - last > 1000) { last = ms(); Fix &x = gps.now; bool go = true; if (last_fix.acc < 900) { double m = metres(last_fix.lat, last_fix.lon, x.lat, x.lon); if ((go = m >= std::max(8.f, x.acc))) miles += m / 1609.344; } if (go) { last_fix = x; if (!(++skip % trail_skip)) { trail.push_back({x.lat, x.lon}); if (trail.size() > 400) { for (size_t i = 0; i < 200; i++) trail[i] = trail[i * 2]; trail.resize(200); trail_skip *= 2; } } } } }
    if (clock) clock_keep(); }
}
// LoRa: the mesh, or the whole band from 902 to 928 MHz
const int BINS = 104, DEEP = 78; int8_t band_now[BINS]; u8 fall[DEEP][BINS]; int fall_at = 0; float quiet = 0; // the middle of the band: what is only noise here
void mesh_keep() { string a, b; { Lock l(all); if (!mesh.changed) return; mesh.changed = false; a = mesh.keep_notes(); b = mesh.keep_peers(); } bool ok = true; for (auto &f : {std::make_pair("notes", &a), std::make_pair("nodes", &b)}) { string p = HERE + "/mesh/" + f.first; ok &= spit(p + ".new", *f.second) && !rename((p + ".new").c_str(), p.c_str()); } if (!ok) tell("Messages not saved. Check the card"); }
void ear_lora() {
  static Hal hal; static Module chip(&hal, RADIOLIB_NC, 23, 26, 22); static SX1262 lora(&chip); if (!pins.open_()) return; for (;;) { cap = cap_on(); hal.fd < 0 ? hal.spiBegin() : 0; lora.tcxoVoltage = RadioLibTCXOVoltage_t::Voltage3V0; lora.useRegulatorLDO = true; ConfigLoRa_t c; c.frequency = MESH_HZ; c.bandwidth = 250000; c.spreadingFactor = 11; c.codingRate = 5; c.syncWord = 0x2b; c.preambleLength = 16; c.power = 22; if (lora.begin(c) == RADIOLIB_ERR_NONE) break; if (quit_) return; rest(15000); }
  lora.setStandbyXOSC(true); lora.setCurrentLimit(140); /* what full power needs */ lora.setRxBoostedGainMode(true); lora.startReceive(); lora_ok = true; auto tune = [&](uint32_t hz) { lora.standby(); lora.setFrequency(hz, true); lora.startReceive(); }; bool wide = false;
  // waits until nobody else is speaking, for four seconds at most
  auto send = [&](const string &f) { for (int i = 0; i < 10; i++) { lora.startChannelScan(); uint32_t t = ms(); while (!pins.get(23) && ms() - t < 200) rest(1); if (lora.getChannelScanResult() != RADIOLIB_LORA_DETECTED) break; lora.startReceive(); rest(200 + Mesh::dice() % 400); } uint32_t t = ms(); int e = lora.transmit((const u8 *)f.data(), f.size()); lora.startReceive(); Lock l(all); mesh.air += ms() - t; dirty = true; if (e == RADIOLIB_ERR_NONE) sent++; else tell(say("The LoRa radio did not send (%d)", e)); };
  while (!quit_) { bool want; string f; { Lock l(all); want = page == AIR && lit(); uint32_t was = mesh.announced; f = mesh.next(ms(), now_()); if (mesh.announced != was) set("announced", say("%u", mesh.announced)); if (mesh.active && !number("mesh", 0)) set("mesh", "1"); }
    if (f.size()) { if (wide) { wide = false; tune(MESH_HZ); } send(f); continue; } mesh_keep();
    if (want) { if (!wide) { wide = true; memset(band_now, -128, sizeof band_now); } int8_t v[BINS]; for (int i = 0; i < BINS; i++) { tune(902125000 + i * 250000); rest(1); v[i] = std::max(-127.f, std::min(0.f, lora.getRSSI(false))); } Lock l(all); memcpy(band_now, v, BINS); std::nth_element(v, v + BINS / 2, v + BINS); quiet = quiet ? quiet * .9f + v[BINS / 2] * .1f : v[BINS / 2]; fall_at = (fall_at + 1) % DEEP; for (int k = 0; k < BINS; k++) fall[fall_at][k] = std::max(0.f, std::min(255.f, (band_now[k] - quiet - 1.5f) * 9 + 26)); dirty = true; continue; }
    if (wide) { wide = false; tune(MESH_HZ); } if (!pins.get(23)) { rest(20); continue; }
    u8 b[256]; size_t n = lora.getPacketLength(); int e = lora.readData(b, std::min(n, sizeof b)); float r = lora.getRSSI(), snr = lora.getSNR(); lora.startReceive(); Packet p; if (e != RADIOLIB_ERR_NONE || !header(b, n, p)) continue;
    Lock l(all); packets++; if (mesh.hear(b, n, ms(), now_())) { auto &m = mesh.notes.back(); if (page != MESH || !open_ || talk != Mesh::with(m, mesh.me)) tell(mesh.name(m.from) + ": " + m.text); if (m.to != EVERYONE) wake(); } dirty = true; if (p.from == mesh.me) continue;
    auto o = std::find_if(nodes.begin(), nodes.end(), [&](const Node &a) { return a.num == p.from; }); if (o == nodes.end()) { if (nodes.size() >= 100) nodes.pop_back(); nodes.push_back({p.from, "", 0, 0, -1, 0}); o = nodes.end() - 1; } o->dbm = r; o->snr = snr; o->hops = p.hops; o->seen = ms(); o->name = mesh.name(p.from); std::sort(nodes.begin(), nodes.end(), [](const Node &a, const Node &b) { return a.seen > b.seen; }); }
}
// the microphone: a level every second, and nothing else. The sound itself is overwritten by the next sixteenth of a second. Only the camera's own video keeps sound, and only while you film
string mic() { for (auto &n : names("/proc/asound")) if (!n.compare(0, 4, "card") && word("/proc/asound/" + n + "/id").find("ES8389") != string::npos) return "plug:dsnoop:" + n.substr(4); return ""; } // shared: read directly, rpicam-vid loses more than half of the sound
void ear_noise() {
  while (!quit_) { auto want = [] { Lock l(all); return (on_sound || (page == NOISE && lit())) && !cam.film; }; if (!want()) { rest(200); continue; } string m = mic(); int f; if (m.empty()) { rest(2000); continue; } pid_t p = start({"arecord", "-q", "-D", m, "-f", "S16_LE", "-r", "16000", "-c", "1", "-t", "raw"}, &f); int16_t b[1000]; size_t have = 0; double sum = 0, peak = 0, half = 0; int n = 0, first = 0;
    while (want()) { ssize_t r = read(f, (char *)b + have, sizeof b - have); if (r <= 0) break; if ((have += r) < sizeof b) continue; have = 0; double e = meter.hear(b, 1000); if (++first < 16) continue; sum += e; if (++n % 2) half = e; else peak = std::max(peak, (half + e) / 2); if (n < 16) continue; string rows; { Lock l(all); float off = number("db", 108); level = decibels(sum / 16, off); loudest = decibels(peak, off); levels.push_back(level); if (levels.size() > 156) levels.erase(levels.begin()); if (on_sound && dated()) rows = stay.hear(level, loudest, gps.good(ms()) ? &gps.now : nullptr, now_()); if (page == NOISE || page == MENU) dirty = true; } append("Sound/sound-map.csv", SOUND, rows); sum = peak = 0; n = 0; }
    memset(b, 0, sizeof b); close(f); finish(p, 1); if (want()) rest(2000); }
}

// ---- the camera
void shoot() {
  if (shooting.exchange(true)) return; std::thread([] { cam.busy = true; cam.away(); uint32_t t = now_(); string n = say("photo-%u.jpg", t), p = OWN + "/Pictures/" + n; int code; run({"rpicam-still", "-n", "-v", "0", "-t", "900", "-q", "90", "-o", p + ".new"}, 25, &code); long z = size_of(p + ".new"); bool ok = !code && z > 10000 && !rename((p + ".new").c_str(), p.c_str()); if (!ok) unlink((p + ".new").c_str());
    if (ok) { string at = ",,"; { Lock l(all); if (gps.at && ms() - gps.at < 300000) at = say("%.6f,%.6f,%.0f", gps.now.lat, gps.now.lon, gps.now.acc); } append("Photos/photos.csv", "time,file,kind,camera,latitude,longitude,accuracy,width,height,bytes,seen\n", say("%u,%s,photo,rear,%s,3280,2464,%ld,\n", t, n.c_str(), at.c_str(), z)); string j = slurp(p, 20 << 20); { Lock l(all); shot_jpg.assign(j.begin(), j.end()); shot_file = n; shot_until = ms() + 2500; } count_kept(); }
    tell(ok ? "Photo saved" : "The camera did not answer. Try again"); cam.busy = false; shooting = false; }).detach();
}
void roll(bool on) { // filming: picture and sound, started and ended by hand
  if (shooting.exchange(true)) return; std::thread([on] { cam.busy = true; if (on) { cam.away(); uint32_t t = now_(); film = say("video-%u.mp4", t); vector<string> a = {"rpicam-vid", "-n", "-v", "0", "-t", "0", "--width", "1280", "--height", "720", "--framerate", "30", "--codec", "libav", "--libav-format", "mp4", "--bitrate", "5000000", "-o", OWN + "/Pictures/" + film}; { Lock l(all); cam.film = -1; } rest(400); string m = mic(); if (m.size()) for (const char *x : {"--libav-audio", "--audio-source", "alsa", "--audio-device", "", "--audio-samplerate", "48000", "--audio-channels", "1", "--audio-bitrate", "96000"}) a.push_back(*x ? x : m); film_from = 0; cam.film = start(a); if (m.empty()) tell("Filming without sound: no microphone found"); }
    else { pid_t p = cam.film; uint32_t secs = film_from ? (ms() - film_from) / 1000 : 0; finish(p, 12); long z = size_of(OWN + "/Pictures/" + film); cam.film = 0; if (z > 20000) { string at = ",,"; { Lock l(all); if (gps.at && ms() - gps.at < 300000) at = say("%.6f,%.6f,%.0f", gps.now.lat, gps.now.lon, gps.now.acc); } append("Photos/photos.csv", "time,file,kind,camera,latitude,longitude,accuracy,width,height,bytes,seen\n", film.substr(6, film.size() - 10) + "," + film + ",video,rear," + at + say(",1280,720,%ld,\n", z)); tell(say("Video saved, %u:%02u", secs / 60, secs % 60)); } else { unlink((OWN + "/Pictures/" + film).c_str()); tell(film_from ? "Nothing was filmed. Is the camera connected?" : "Stopped before the camera was ready"); } count_kept(); } cam.busy = false; shooting = false; wake(); }).detach();
}

// ---- its own network, and the copy of what it collected
void nm_known() { vector<string> v; string t = run({"nmcli", "-t", "-e", "no", "-f", "TYPE,NAME", "connection", "show"}, 8); for (size_t i = 0, j; i < t.size(); i = j + 1) { j = std::min(t.find('\n', i), t.size()); string l = t.substr(i, j - i); if (!l.compare(0, 16, "802-11-wireless:")) v.push_back(l.substr(16)); } Lock l(all); known = v; dirty = true; }
/// What NetworkManager needs to join one network. The name goes in as numbers and the password escaped, so that nothing in either can add a line of its own.
string profile(const string &name, const string &pass, bool wpa3) { string s; for (u8 c : name) s += say("%d;", c); string p; for (char c : pass) { if (c == '\\') p += '\\'; p += c == '\n' || c == '\r' ? ' ' : c; } if (p.size() && p[0] == ' ') p = "\\s" + p.substr(1); return "[connection]\nid=" + clean(name) + "\ntype=wifi\n\n[wifi]\nssid=" + s + "\nmode=infrastructure\n\n" + (pass.size() ? string("[wifi-security]\nkey-mgmt=") + (wpa3 ? "sae" : "wpa-psk") + "\npsk=" + p + "\n\n" : "") + "[ipv4]\nmethod=auto\n\n[ipv6]\nmethod=auto\naddr-gen-mode=stable-privacy\n"; }
void join(const Net &n, const string &pass) {
  { Lock l(all); if (joining.size()) return; joining = n.name; dirty = true; } std::thread([n, pass] { bool had; { Lock l(all); had = std::count(known.begin(), known.end(), n.name); } string file = say("/etc/NetworkManager/system-connections/astrid-%08x.nmconnection", (unsigned)std::hash<string>{}(n.name)); int code = 0; if (!had) { spit(file, profile(n.name, pass, n.auth == 6)); run({"nmcli", "connection", "load", file}, 10, &code); }
    if (!code) run({"nmcli", "--wait", "30", "connection", "up", "id", n.name}, 40, &code); if (code && !had) { run({"nmcli", "connection", "delete", "id", n.name}, 10); unlink(file.c_str()); } tell(!code ? "Connected to " + n.name : had ? "Could not connect to " + n.name : "Could not connect. Check the password"); { Lock l(all); joining.clear(); if (!code) joined = n.name; } nm_known(); }).detach();
}
void sync(bool asked_) { if (syncing.exchange(true)) return; dirty = true; std::thread([asked_] { string o = run({getenv("ASTRID_SYNC") ? getenv("ASTRID_SYNC") : "/opt/astrid/sync.sh"}, 280); while (o.size() && isspace((u8)o.back())) o.pop_back(); string s = o.substr(0, o.find(' ')); { Lock l(all); if (s == "ok") { clock_keep(); /* GitHub answered, so the network has set the clock */ synced = now_(); set("synced", say("%u", synced)); sync_said = "Up to date"; } else sync_said = s == "off" ? "Not set up" : s == "public" ? "Stopped: anyone can read that repository" : s == "offline" ? "GitHub could not be reached" : "It failed. It tries again later"; if (asked_) tell(sync_said); syncing = false; dirty = true; } }).detach(); }

// ---- the big screen
/// One line to Astrid Deck and what it answers: how it is, as words with a tab between them.
string whisper(const string &l) { int s = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0); sockaddr_un a{}; a.sun_family = AF_UNIX; snprintf(a.sun_path, sizeof a.sun_path, "%s-deck/ask", RUN.c_str()); timeval t{1, 500000}; setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &t, sizeof t); setsockopt(s, SOL_SOCKET, SO_SNDTIMEO, &t, sizeof t); string o; if (!connect(s, (sockaddr *)&a, sizeof a)) { string m = l + "\n"; (void)!send(s, m.data(), m.size(), MSG_NOSIGNAL); char b[2048]; ssize_t n; while (o.find('\n') == string::npos && o.size() < 8000 && (n = recv(s, b, sizeof b, 0)) > 0) o.append(b, n); } close(s); return o.substr(0, o.find('\n')); }
void deck_say(const string &s) { Lock l(all); if (s.compare(0, 7, "search ") == 0 && to_deck.size() && !to_deck.back().compare(0, 7, "search ")) to_deck.back() = s; else if (to_deck.size() < 40) to_deck.push_back(s); }
void remote() { uint32_t at = 0; while (!quit_) { string m; { Lock l(all); if (!hdmi) { deck.clear(); to_deck.clear(); } else if (to_deck.size()) { m = to_deck.front(); to_deck.erase(to_deck.begin()); } } if (!hdmi || (m.empty() && ms() - at < 700)) { rest(hdmi ? 25 : 300); continue; } at = ms(); string o = whisper(m.empty() ? "?" : m); std::map<string, string> d; for (size_t i = 0, j; i < o.size(); i = j + 1) { j = std::min(o.find('\t', i), o.size()); string w = o.substr(i, j - i); size_t e = w.find('='); if (e != string::npos) d[w.substr(0, e)] = w.substr(e + 1); } Lock l(all); if (d != deck) { deck = d; if (page == DECK || page == MENU) dirty = true; } } }
string clock_(); void deck_run(bool on) { if (!on) cook_at = ms() + 15000; std::thread([on] { run({"systemctl", on ? "start" : "stop", "--no-block", "astrid-deck.service"}, 20); }).detach(); }

void draw(); void pressed(int code, int x, int v); bool ours(const string &p); uint32_t crc(uint32_t c, const u8 *b, size_t n);
#include "screen.h"

// ---- the cable: the same plain words as every device that is not the phone. See docs/DEVICES.md
string state() {
  Lock l(all); uint32_t t = ms(); string s = "{\"astrid\":1,\"kind\":\"" KIND "\",\"name\":\"" NAME "\",\"id\":" + quote(id) + say(",\"version\":\"" VERSION "\",\"battery\":%d,\"fix\":%s,\"satellites\":%d,\"networks\":%d,\"bluetooth\":%d,\"mesh\":%d", battery, gps.good(t) ? "true" : "false", (int)gps.sky.size(), (int)nets.size(), (int)devs.size(), (int)nodes.size());
  if (gps.good(t)) s += say(",\"at\":[%.6f,%.6f]", gps.now.lat, gps.now.lon); if (on_drive) s += say(",\"driving\":%d,\"miles\":%.2f", seen.count, miles); if (levels.size() && (on_sound || page == NOISE)) s += say(",\"db\":%.0f", level); if (alert.size()) s += ",\"alert\":" + quote(alert); return s + say(",\"free\":%llu,\"card\":true}\n", (unsigned long long)room);
}
#ifdef UCONSOLE
#include "../../uconsole/src/desk.h"
uint32_t rests() { return hushed && (int32_t)(hushed - ms()) > 0; } bool calm() { return calmed && (int32_t)(calmed - ms()) > 0; }
#else
uint32_t rests() { return 0; } bool calm() { return false; } const char *desk_check() { return nullptr; } string desk(const string &, unsigned) { return ""; } void ear_cell() {} uint32_t looked_at = 0;
#endif
bool ours(const string &p) { if (!p.compare(0, 15, "Pictures/photo-") || !p.compare(0, 15, "Pictures/video-")) return p.size() == 29 && p.find('/', 9) == string::npos && strspn(p.c_str() + 15, "0123456789") == 10 && (p.substr(25) == ".jpg" || p.substr(25) == ".mp4") && !(cam.film && p.substr(9) == film); return (!p.compare(0, 7, "Drives/") || !p.compare(0, 7, "Memory/") || !p.compare(0, 6, "Sound/") || p == "Photos/photos.csv") && p.find("..") == string::npos; }
uint32_t crc(uint32_t c, const u8 *b, size_t n) { c = ~c; while (n--) { c ^= *b++; for (int k = 0; k < 8; k++) c = c >> 1 ^ (c & 1 ? 0xEDB88320u : 0); } return ~c; }
string order(const string &l, bool cable, unsigned uid = 0) {
  if (DESK) { string o = desk(l, uid); if (o.size()) return o; if (uid && l != "health" && l != "astrid?") return "what?\n"; }
  unsigned a = 0; int b = 0, k = 0; if (cable) asked = ms(); if (l == "astrid?") return state();
  if (sscanf(l.c_str(), "clock %u %d", &a, &b) == 2) { if (a > REAL && !dated()) { timeval t{(time_t)a, 0}; if (!settimeofday(&t, 0)) clock_keep(); } return "ok\n"; }
  if (l == "list") { string o; for (const char *d : {"Drives", "Memory", "Sound", "Photos", "Pictures"}) for (auto &n : names(OWN + "/" + d)) if (ours(string(d) + "/" + n)) o += say("file %ld ", size_of(OWN + "/" + d + "/" + n)) + d + "/" + n + "\n"; return o + "end\n"; }
  if (sscanf(l.c_str(), "get %u %n", &a, &k) == 1 && k && ours(l.substr(k))) { string d(65536, 0); int f = open((OWN + "/" + l.substr(k)).c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW); ssize_t n = f < 0 ? 0 : std::max<ssize_t>(0, pread(f, &d[0], d.size(), a)); if (f >= 0) close(f); d.resize(n); return say("data %d\n", (int)n) + d + say("sum %08x\n", crc(0, (const u8 *)d.data(), n)); }
  if (!l.compare(0, 4, "got ")) return "kept\n"; // there is room for years: only its owner deletes here
  if (!cable) { // for tests and pictures, only from this device's own root shell: astrid key down
    if (!l.compare(0, 4, "key ")) { static const std::map<string, int> N = {{"up", KEY_UP}, {"down", KEY_DOWN}, {"left", KEY_LEFT}, {"right", KEY_RIGHT}, {"enter", KEY_ENTER}, {"back", KEY_ESC}, {"space", KEY_SPACE}, {"delete", KEY_BACKSPACE}}; string x = l.substr(4); auto o = N.find(x); if (o != N.end()) pressed(o->second, x == "space" ? ' ' : 0, 1); else for (char q : x) pressed(0, q, 1); return "ok\n"; }
    if (l == "picture") { Lock g(all); size_t n = 0; draw(); void *p = c.createPng(&n, 0, 0, 320, 170); string o((char *)p, n); free(p); return o; }
    if (l == "health") { Lock g(all); return say("up %u s, cap %d, lora %d, packets %u, understood %u, sent %u, satellite lines %u, networks %d, bluetooth %d, sound %s, tilt %.2f %.2f %.2f, battery %d, light %d, hdmi %d\n", ms() / 1000, cap, lora_ok, packets, mesh.understood, sent, gps.lines, (int)nets.size(), (int)devs.size(), mic().c_str(), tilt[0], tilt[1], tilt[2], battery, light, hdmi); } }
  return "what?\n";
}
void put(int f, const string &s) { size_t i = 0; while (i < s.size()) { pollfd p{f, POLLOUT, 0}; if (poll(&p, 1, 3000) <= 0) return; ssize_t n = write(f, s.data() + i, s.size() - i); if (n < 0 && errno != EAGAIN) return; if (n > 0) i += n; } }
void cable() { string l; while (!quit_) { int f = serial("/dev/ttyGS0", B115200); if (f < 0) { rest(3000); continue; } for (;;) { pollfd p{f, POLLIN, 0}; char b[256]; if (poll(&p, 1, 2000) <= 0) { if (quit_) break; continue; } ssize_t n = read(f, b, sizeof b); if (n < 0 && errno == EAGAIN) continue; if (n <= 0) break; for (int i = 0; i < n; i++) if (b[i] == '\n') { put(f, order(l, true)); l.clear(); } else if (b[i] != '\r' && l.size() < 200) l += b[i]; } close(f); rest(1000); } }
void shell() { string p = RUN + "/ask"; unlink(p.c_str()); int s = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0); sockaddr_un a{}; a.sun_family = AF_UNIX; snprintf(a.sun_path, sizeof a.sun_path, "%s", p.c_str()); umask(DESK ? 0117 : 0177); if (bind(s, (sockaddr *)&a, sizeof a) || listen(s, 4)) return; umask(0027); while (!quit_) { int f = accept4(s, 0, 0, SOCK_CLOEXEC); if (f < 0) continue; char b[256]; ssize_t n = read(f, b, sizeof b); ucred u{}; socklen_t z = sizeof u; if (n > 0 && !getsockopt(f, SOL_SOCKET, SO_PEERCRED, &u, &z)) { string l(b, n); l = l.substr(0, l.find('\n')); put(f, order(l, false, u.uid)); } close(f); } }

// ---- once a second: battery, screen, time
void care() {
  Sense move; move.find("accel"); string bat; for (auto &n : names("/sys/class/power_supply")) if (n.find(DESK ? "axp20x-battery" : "bq27220") != string::npos) bat = "/sys/class/power_supply/" + n + "/"; uint32_t noted = 0, tried = ms(), low = 0; int beat = 0; bool was = false; nm_known(); count_kept(); synced = number("synced", 0);
  while (!quit_) { beat++; if (bat.size() && beat % 5 == 1) { string c = word(bat + "capacity"), s = word(bat + "status"), v = word(bat + "voltage_now"); Lock l(all); int b = c.size() ? atoi(c.c_str()) : -1; bool ch = s == "Charging" || s == "Full"; if (b != battery || ch != charging) dirty = true; battery = b; charging = ch; if (b >= 0 && b <= 3 && !ch && v.size() && atol(v.c_str()) < 3400000) low++; else low = 0; }
    if (low == 1) { tell("Battery empty. Switching off soon"); wake(); } if (low >= 4) { if (cam.film > 0) roll(false); drive(false); rest(4000); run({"systemctl", "poweroff"}, 10); }
    if (DESK) { Lock l(all); if (page == NEAR && ms() - looked_at > 8000) page = MENU; } // nobody looks any more: it listens at its quiet pace again
    bool on = false; if (!DESK) for (auto &n : names("/sys/class/drm")) if (n.find("HDMI-A") != string::npos) on |= word("/sys/class/drm/" + n + "/status") == "connected"; if (on != was) { was = on; { Lock l(all); hdmi = on; if (on && page == MENU) chosen = 0; else if (!on && page == DECK) page = MENU; if (!on) chosen = std::max(0, chosen - 1); else if (page != MENU) chosen++; } if (number("deck", 1) || !on) deck_run(on); tell(on ? "Big screen found. Starting Astrid Deck" : "Big screen gone"); wake(); }
    if (beat % 2 == 0) watch(); if (beat % 30 == 1) measure(); float v[3]; if (move.read_(v)) { Lock l(all); memcpy(tilt, v, sizeof v); }
    if (!DESK && !hdmi && dated() && cam.film <= 0 && page != CAMERA && (charging || battery > 15) && ms() > cook_at) { cook_at = ms() + 1800000u; run({"systemctl", "start", "--no-block", "astrid-cook.service"}, 20); }
    bool online; { Lock l(all); online = joined.size() && address_.size(); if (cam.live && !cam.busy && (page != CAMERA || !lit())) std::thread([] { cam.away(); }).detach(); } if (page == CAMERA && lit() && !cam.live && !cam.film && !cam.busy && !shooting && shot_until < ms()) cam.look(); if (cam.film > 0 && !cam.busy && cam.gone()) { tell(film_from ? "Filming stopped by itself. The card may be full" : "Nothing was filmed. Is the camera connected?"); film_from = 0; count_kept(); }
    if (online && number("autosync", 1) && dated() && !syncing && ms() - tried > (synced && now_() - synced < 900 ? 900000u : 120000u)) { tried = ms(); sync(false); }
    bool moving; { Lock l(all); moving = on_drive && gps.good(ms()) && gps.now.mph > 1.5; } if (ms() - started > 45000 && dated() && (!noted || ms() - noted > (moving ? 180000u : 900000u)) && nets.size() + devs.size()) { noted = ms(); remember("signal", many(nets.size(), "network", "networks") + ", " + say("%d Bluetooth", (int)devs.size()), "Heard by the " NAME); }
    static string min; string m = clock_(); if (m != min) { min = m; dirty = true; } rest(1000); }
}

int main(int argc, char **argv) {
  if (argc > 1 && !strcmp(argv[1], "check")) return check(); if (argc > 1 && !strcmp(argv[1], "pictures")) return pictures(argc > 2 ? argv[2] : ".");
  if (argc > 1) { string l; for (int i = 1; i < argc; i++) l += string(i > 1 ? " " : "") + argv[i]; int s = socket(AF_UNIX, SOCK_STREAM, 0); sockaddr_un a{}; a.sun_family = AF_UNIX; snprintf(a.sun_path, sizeof a.sun_path, "%s/ask", RUN.c_str()); if (connect(s, (sockaddr *)&a, sizeof a)) { fprintf(stderr, "Astrid is not running, or this needs sudo\n"); return 1; } l += "\n"; (void)!write(s, l.data(), l.size()); char b[4096]; ssize_t n; while ((n = read(s, b, sizeof b)) > 0) (void)!write(1, b, n); return 0; }
  signal(SIGPIPE, SIG_IGN); sigset_t stop; sigemptyset(&stop); sigaddset(&stop, SIGTERM); sigaddset(&stop, SIGINT); pthread_sigmask(SIG_BLOCK, &stop, nullptr); umask(0027); started = ms(); wake();
  for (const char *d : {"", "/own", "/own/Drives", "/own/Memory", "/own/Sound", "/own/Photos", "/own/Pictures", "/mesh"}) mkdir((HERE + d).c_str(), 0750); mkdir(RUN.c_str(), 0700); { string t = slurp(HERE + "/settings"); for (size_t i = 0, j; i < t.size(); i = j + 1) { j = std::min(t.find('\n', i), t.size()); size_t s = t.find(' ', i); if (s < j) kept[t.substr(i, s - i)] = t.substr(s + 1, j - s - 1); } }
  id = word("/sys/class/net/wlan0/address"); id = id.size() == 17 ? id.substr(12, 2) + id.substr(15, 2) : "0000"; for (char &x : id) x = toupper(x); mesh.born(HERE + "/mesh/key"); mesh.recall(slurp(HERE + "/mesh/notes"), slurp(HERE + "/mesh/nodes")); mesh.active = number("mesh", 0); mesh.announced = number("announced", 0); mesh.name_ = kept["meshname"]; on_drive = false; bool again = number("drive", 0); kept["drive"] = "0"; on_sound = number("sound", 0);
  if (!DEMO) clock_read(); look_up(); c.fillScreen(0u); mark(160, 82, 130, -1); Panel lcd; vector<uint16_t> last(320 * 170, 1); if (DEMO) made_up(); measure(); vector<std::thread> t; if (!DEMO) for (auto f : {ear_wifi, ear_blue, ear_sky, DESK ? ear_cell : ear_lora, care}) t.emplace_back(f); if (!DEMO && !DESK) t.emplace_back(ear_noise); if (!DESK) for (auto f : {remote, cable}) t.emplace_back(f); t.emplace_back(shell); if (again) drive(true);
  if (DESK) { while (sigwaitinfo(&stop, nullptr) < 0); quit_ = true; for (int i = 0; i < 20; i++) rest(50); _exit(0); } // the screen is the Deck's
  Keys keys; uint32_t drawn = 0, found = 0; timespec none{};
  while (!quit_) { if (sigtimedwait(&stop, nullptr, &none) > 0) { quit_ = true; break; } keys.take(25, pressed); if (!lcd.at && ms() - found > 500) { found = ms(); if (lcd.find()) dirty = true; } dim();
    if (cam.film > 0 && !film_from && size_of(OWN + "/Pictures/" + film) > 0) film_from = ms(); // the camera needs a few seconds before it films; only what is filmed counts
    bool alive = (page == MENU && lit()) || (page == CAMERA && (cam.at || cam.film || shot_until > ms())) || (page == SETTINGS && open_) || shooting || syncing || joining.size() || (bannered && ms() - bannered < 6300); if (!lit() || ms() - drawn < (dirty ? 33u : 50u) || !(dirty || alive)) continue; drawn = ms(); dirty = false;
    { Lock l(all); draw(); } const uint16_t *b = (const uint16_t *)c.getBuffer(); if (memcmp(b, last.data(), last.size() * 2)) { memcpy(last.data(), b, last.size() * 2); lcd.show(b); } }
  if (cam.film > 0) roll(false); { string r; { Lock l(all); r = stay.close(); } append("Sound/sound-map.csv", SOUND, r); } for (int i = 0; i < 100 && (cam.film || shooting); i++) rest(100); cam.away(); mesh_keep(); { Lock l(all); c.fillScreen(0u); mark(160, 82, 130, -1); lcd.show((const uint16_t *)c.getBuffer()); } _exit(0);
}
