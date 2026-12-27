// What the Cardputer works out from what its radios hear. No hardware in here, so test.sh can check all of it on a computer.
// The formats are the phone's own (vela-rs/vela-gfx/src/drive.rs, sound.rs, memory.rs, radio.rs): the deck reads both without knowing which one wrote a file.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <string>
#include <vector>
using std::string; using std::vector; typedef uint8_t u8; typedef uint64_t u64;

// ---- words
/// Text as it came off the air: whole UTF-8 letters stay, everything else goes.
inline string clean(const u8 *b, size_t n, size_t most = 32) {
  string o; for (size_t i = 0; i < n && o.size() < most;) {
    int k = b[i] < 0x80 ? 1 : b[i] >= 0xC2 && b[i] < 0xE0 ? 2 : (b[i] & 0xF0) == 0xE0 ? 3 : b[i] >= 0xF0 && b[i] < 0xF5 ? 4 : 0; bool ok = k && i + k <= n; for (int j = 1; ok && j < k; j++) ok = (b[i + j] & 0xC0) == 0x80;
    if (!ok) { i++; continue; } if (k > 1 || (b[i] >= 32 && b[i] < 127)) o.append((const char *)b + i, k); i += k; }
  size_t a = o.find_first_not_of(' '); return a == string::npos ? "" : o.substr(a, o.find_last_not_of(' ') - a + 1);
}
inline string clean(const string &s, size_t most = 32) { return clean((const u8 *)s.data(), s.size(), most); }
inline string cell(const string &s) { if (s.find_first_of(",\"") == string::npos) return s; string o = "\""; for (char c : s) { if (c == '"') o += '"'; o += c; } return o + "\""; } // for a table
inline string quote(const string &s) { string o = "\""; for (char c : s) { if (c == '"' || c == '\\') o += '\\'; o += (u8)c < 32 ? ' ' : c; } return o + "\""; } // for JSON
inline string say(const char *f, ...) { char b[320]; va_list a; va_start(a, f); int n = vsnprintf(b, sizeof b, f, a); va_end(a); return string(b, std::min<size_t>(n < 0 ? 0 : n, sizeof b - 1)); }
inline string address(u64 a) { return say("%02x:%02x:%02x:%02x:%02x:%02x", (int)(a >> 40 & 255), (int)(a >> 32 & 255), (int)(a >> 24 & 255), (int)(a >> 16 & 255), (int)(a >> 8 & 255), (int)(a & 255)); }
inline string many(int n, const char *one, const char *more) { return say("%d %s", n, n == 1 ? one : more); }

// ---- time, always UTC inside
inline uint32_t epoch(int y, int m, int d, int H, int M, int S) { y -= m <= 2; int e = y / 400, o = y - e * 400, k = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1; return (uint32_t)((int64_t)(e * 146097 + o * 365 + o / 4 - o / 100 + k - 719468) * 86400 + H * 3600 + M * 60 + S); }
inline string stamp(uint32_t t, const char *f) { time_t v = t; struct tm x; gmtime_r(&v, &x); char b[40]; return string(b, strftime(b, sizeof b, f, &x)); }
const uint32_t REAL = 1750000000; // a clock that shows less was never set

// ---- Wi-Fi
struct Net { u64 mac; string name; int8_t dbm; u8 chan, auth; uint32_t seen; };
/// `auth` is the number the chip gives: open, WEP, WPA, WPA2, WPA and WPA2, company sign-in, WPA3, WPA2 and WPA3.
inline const char *security(u8 a) { static const char *n[] = {"Open", "WEP", "WPA", "WPA2", "WPA2", "Enterprise", "WPA3", "WPA3"}; return a < 8 ? n[a] : "WPA2"; }
inline const char *authmode(u8 a) { static const char *n[] = {"[ESS]", "[WEP][ESS]", "[WPA-PSK-TKIP][ESS]", "[WPA2-PSK-CCMP][ESS]", "[WPA2-PSK-CCMP][ESS]", "[WPA2-EAP-CCMP][ESS]", "[WPA3-SAE-CCMP][ESS]", "[WPA3-SAE-CCMP][ESS]"}; return n[a < 8 ? a : 3]; }
/// Networks whose owner asked not to be mapped, and hotspots people carry around.
inline bool leave_out(const string &s) {
  string l; for (char c : s) l += tolower((u8)c); auto ends = [&](const char *e) { size_t n = strlen(e); return l.size() >= n && l.compare(l.size() - n, n, e) == 0; };
  if (ends("_nomap") || l.find("_optout") != string::npos) return true; for (const char *w : {"iphone", "ipad", "androidap", "direct-", "galaxy ", "'s galaxy", "’s galaxy", "pixel ", "mifi", "jetpack"}) if (l.find(w) != string::npos) return true; return false;
}
/// Tools that give themselves away by their address.
inline const char *odd(u64 m) { int a = m >> 40; return m == 0xdeadbeefdeadULL ? "Pwnagotchi nearby" : (a == 0 || a == 2) && (m >> 24 & 0xffff) == 0x1337 ? "Wi-Fi Pineapple nearby" : ""; }

// ---- where
struct Sat { char sys; u8 id; int8_t up; int16_t dir; int8_t snr; uint32_t seen; };
struct Fix { double lat = 0, lon = 0; float alt = 0, acc = 999, mph = 0, course = 0; };
/// Reads the satellite receiver's sentences.
struct Gps {
  Fix now; bool fix = false; uint32_t utc = 0, at = 0; int used = 0; uint32_t lines = 0; vector<Sat> sky; string line; // utc: the receiver's clock; at: when (in our own milliseconds) the last position came
  bool hear(char c, uint32_t ms) { if (c == '\n' || c == '\r') { bool y = line.size() > 6 && take(line, ms); line.clear(); return y; } if (c == '$') line.clear(); if (line.size() < 100) line += c; return false; }
  bool take(const string &l, uint32_t ms) {
    size_t s = l.rfind('*'); if (l[0] != '$' || s == string::npos || s + 3 > l.size()) return false; u8 x = 0; for (size_t i = 1; i < s; i++) x ^= l[i]; if (strtoul(l.substr(s + 1, 2).c_str(), 0, 16) != x) return false; lines++;
    vector<string> f; for (size_t i = 1, j; i <= s; i = j + 1) { j = std::min(l.find(',', i), s); f.push_back(l.substr(i, j - i)); } if (f[0].size() != 5) return false;
    auto num = [&](size_t i) { return i < f.size() ? atof(f[i].c_str()) : 0.0; }; auto deg = [&](size_t i, char low) { double v = num(i); int d = (int)(v / 100); double r = d + (v - d * 100) / 60; return f[i + 1].size() && f[i + 1][0] == low ? -r : r; }; string k = f[0].substr(2);
    if (k == "RMC" && f.size() > 9) {
      fix = f[2] == "A" && f[3].size() && f[5].size(); if (f[9].size() == 6 && f[1].size() >= 6 && fix) { auto two = [](const string &s, int i) { return (s[i] - '0') * 10 + s[i + 1] - '0'; }; utc = epoch(2000 + two(f[9], 4), two(f[9], 2), two(f[9], 0), two(f[1], 0), two(f[1], 2), two(f[1], 4)); }
      if (fix) { now.lat = deg(3, 'S'); now.lon = deg(5, 'W'); now.mph = num(7) * 1.15078; if (f[8].size()) now.course = num(8); at = ms; } return true; }
    if (k == "GGA" && f.size() > 9) { used = (int)num(7); if (num(6) > 0) { now.alt = num(9); now.acc = num(8) * 5; } return true; } // five metres for each step of dilution: what such receivers reach under open sky
    if (k == "GSV" && f.size() >= 4) {
      char sys = f[0][1] == 'P' ? 'G' : f[0][1] == 'L' ? 'R' : f[0][1] == 'A' ? 'E' : f[0][1] == 'Q' ? 'J' : 'C';
      for (size_t i = 4; i + 3 < f.size(); i += 4) { if (f[i].empty() || f[i + 1].empty() || f[i + 2].empty()) continue; Sat n{sys, (u8)num(i), (int8_t)num(i + 1), (int16_t)num(i + 2), (int8_t)num(i + 3), ms}; auto o = std::find_if(sky.begin(), sky.end(), [&](const Sat &a) { return a.sys == n.sys && a.id == n.id; }); if (o == sky.end()) sky.push_back(n); else { if (ms - o->seen < 700) n.snr = std::max(n.snr, o->snr); *o = n; } }
      sky.erase(std::remove_if(sky.begin(), sky.end(), [&](const Sat &a) { return ms - a.seen > 6000; }), sky.end()); return true; }
    return false;
  }
  /// The same rule as on the phone: good to 80 metres and no older than 12 seconds.
  bool good(uint32_t ms) const { return at && ms - at < 12000 && now.acc < 80; }
};
inline double metres(double a, double b, double c, double d) { double y = (c - a) * 111195, x = (d - b) * 111195 * cos((a + c) * M_PI / 360); return sqrt(x * x + y * y); }

// ---- the drive's file (WiGLE 1.4)
const char *const DRIVE = "WigleWifi-1.4,appRelease=Astrid,model=Cardputer-Adv,release=1,device=cardputer,display=,board=stamp-s3a,brand=M5Stack\nMAC,SSID,AuthMode,FirstSeen,Channel,RSSI,CurrentLatitude,CurrentLongitude,AltitudeMeters,AccuracyMeters,Type\n";
inline string row(const Net &n, uint32_t t, const Fix &f) { return address(n.mac) + "," + cell(n.name) + "," + authmode(n.auth) + "," + stamp(t, "%Y-%m-%d %H:%M:%S") + say(",%d,%d,%.6f,%.6f,%.0f,%.0f,WIFI\n", n.chan, n.dbm, f.lat, f.lon, f.alt, f.acc); }
/// Which networks this drive has written, and how loud. Written again only when 6 dB louder.
// ponytail: 4096 places. In a very full town an old one gives way and may be written twice; the deck keeps the louder line anyway
struct Seen { // in each place the last 24 bits of the address, mixed, and how loud: enough to tell them apart, and half the memory
  uint32_t at[4096] = {}; int count = 0; void clear() { memset(at, 0, sizeof at); count = 0; }
  bool take(u64 mac, int dbm) { u64 h = mac * 0x9E3779B97F4A7C15ULL; uint32_t who = std::max<uint32_t>(h >> 20 & 0xffffff, 1), v = who << 8 | (u8)(int8_t)dbm; for (int i = 0; i < 8; i++) { uint32_t &o = at[((h >> 52) + i) & 4095]; if (o >> 8 == who) { if (dbm < (int8_t)(o & 255) + 6) return false; o = v; return true; } if (!o) { o = v; count++; return true; } } at[h >> 52] = v; count++; return true; }
};

// ---- Bluetooth
enum { PLAIN, NOTE, TOOL }; // what is worth a look: nothing, something to know, something made for breaking into other things
struct Dev { u64 mac; string name; const char *what; u8 mark; bool offer; int8_t dbm; uint32_t first, seen; };
/// Name and kind from an advertisement: a list of [length, type, bytes].
inline void advert(const u8 *d, size_t n, Dev &v) {
  v.what = ""; v.mark = PLAIN; auto set = [&](const char *w, u8 m = PLAIN) { if (!*v.what || m > v.mark) { v.what = w; v.mark = m; } }; auto le = [&](const u8 *b) { return b[0] | b[1] << 8; };
  for (size_t i = 0; i + 1 < n && d[i]; i += d[i] + 1) { size_t k = d[i] - 1; const u8 *b = d + i + 2; if (i + 1 + d[i] > n) break;
    switch (d[i + 1]) {
      case 8: case 9: { string s = clean(b, k, 40); if (!s.compare(0, 8, "Flipper ")) set("Flipper Zero", TOOL); for (const char *w : {"HC-05", "HC-06", "HC-03", "HC-08", "linvor", "BT04-A", "RNBT-"}) if (!s.compare(0, strlen(w), w)) set("Bluetooth serial module", NOTE); if (s.size() > v.name.size()) v.name = s; break; }
      case 0xff: if (k >= 2) { int c = le(b), t = k > 2 ? b[2] : 0; if (c == 0x4c) { if (t == 0x12) { int s = k > 4 && b[3] == 0x19 ? b[4] >> 4 & 3 : 0; set(s == 1 ? "AirTag away from its owner" : s == 2 ? "Find My tag away from its owner" : s == 3 ? "AirPods away from their owner" : "Apple device, findable"); } else set(t == 7 ? "AirPods or Beats" : t == 9 ? "Apple TV or AirPlay" : t == 2 ? "iBeacon" : t == 6 ? "HomeKit accessory" : "Apple device"); }
        else if (c == 6) set(t == 3 ? "Windows pairing offer" : "Windows PC"); else if (c == 0xd53) set("Smart glasses with a camera", NOTE); else if (c == 0x1ab || c == 0x58e) set("Meta device, may be camera glasses"); else { static const struct { int c; const char *w; } M[] = {{0x75, "Samsung device"}, {0xe0, "Google device"}, {0x9e, "Bose audio"}, {0x12d, "Sony device"}, {0x87, "Garmin device"}, {0x2e5, "Smart home device"}, {0x171, "Amazon device"}}; for (auto &m : M) if (m.c == c) set(m.w); } } break;
      case 6: case 7: { static const u8 MESH[] = {0xfd, 0xea, 0x73, 0xe2, 0xca, 0x5d, 0xa8, 0x9f, 0x1f, 0x46, 0xa8, 0x15, 0x18, 0xb2, 0xa1, 0x6b}; for (size_t j = 0; j + 16 <= k; j += 16) if (!memcmp(b + j, MESH, 16)) v.what = "Meshtastic radio"; break; }
      case 2: case 3: case 0x16: for (size_t j = 0; j + 2 <= (d[i + 1] == 0x16 ? std::min<size_t>(k, 2) : k); j += 2) { int u = le(b + j); if (u >= 0x3080 && u <= 0x3083) set("Flipper Zero", TOOL); static const struct { int u; const char *w; } S[] = {{0xfeed, "Tile tracker"}, {0xfd84, "Tile tracker"}, {0xfd5a, "SmartTag tracker"}, {0xfcb2, "Tracker away from its owner"}, {0xfeaa, "Beacon"}, {0xfe2c, "Fast Pair accessory"}, {0x180d, "Heart rate sensor"}, {0x1812, "Keyboard or mouse"}, {0xfef3, "Android device"}, {0xfe9f, "Android device"}, {0xfe07, "Sonos speaker"}, {0xfffa, "Drone"}, {0x181a, "Climate sensor"}, {0xfeb8, "Smart home device"}, {0xfe61, "Smart home device"}, {0xfff6, "Smart home device"}, {0xfeb9, "LG TV"}}; for (auto &s : S) if (s.u == u) set(s.w); } break;
      case 0x19: if (k >= 2) { static const struct { int c; const char *w; } A[] = {{1, "Phone"}, {2, "Computer"}, {3, "Watch"}, {5, "Display"}, {13, "Heart rate sensor"}, {15, "Keyboard or mouse"}, {37, "Headphones"}}; for (auto &a : A) if (a.c == le(b) >> 6) set(a.w); } } }
  if (v.mac >> 24 == 0x0cfa22) set("Flipper Zero", TOOL); v.offer = false; for (const char *w : {"AirPods or Beats", "Fast Pair accessory", "Windows pairing offer", "Apple device"}) v.offer |= !strcmp(v.what, w);
}

// ---- the mesh (Meshtastic), listening only
struct Packet { uint32_t from, id; int hops; }; struct Node { uint32_t num; string name; int8_t dbm; float snr; int hops; uint32_t seen; };
inline uint32_t le32(const u8 *b) { return b[0] | b[1] << 8 | b[2] << 16 | (uint32_t)b[3] << 24; }
/// The part of every packet that is in the clear: who sent it and how many radios passed it on.
inline bool header(const u8 *b, size_t n, Packet &p) { if (n < 16) return false; p.from = le32(b + 4); p.id = le32(b + 8); int left = b[12] & 7, start = b[12] >> 5; p.hops = start >= left && start ? start - left : -1; return p.from != 0 && p.from != 0xffffffff; }
/// The name in a "this is me" message on the public channel, empty for everything else. Nothing else is read out of any message.
inline string called(const u8 *b, size_t n) {
  auto field = [](const u8 *&b, const u8 *e, int &id, const u8 *&at, uint32_t &len) { auto var = [&](uint32_t &v) { v = 0; for (int s = 0; b < e && s < 35; s += 7) { u8 c = *b++; v |= (uint32_t)(c & 127) << s; if (c < 128) return true; } return false; }; uint32_t k; if (!var(k)) return false; id = k >> 3; at = b; switch (k & 7) { case 0: return var(len); case 2: if (!var(len) || len > (size_t)(e - b)) return false; at = b; b += len; return true; case 5: b += 4; return b <= e; case 1: b += 8; return b <= e; } return false; };
  const u8 *e = b + n, *at, *in = 0; uint32_t len, il = 0, port = 0; int id; while (b < e && field(b, e, id, at, len)) { if (id == 1) port = len; if (id == 2) { in = at; il = len; } } if (port != 4 || !in) return "";
  e = in + il; string name; while (in < e && field(in, e, id, at, len)) if (id == 2) name = clean(at, len, 36); return name;
}

// ---- sound: only ever a level
/// The ear's own weighting of pitch (IEC 61672 A), as three filters, 0 dB at 1 kHz.
struct Meter {
  static constexpr double RATE = 16000; float f[3][5], z[3][2] = {};
  Meter() { const double T = 2 * M_PI; auto bi = [&](float *o, double b2, double b0, double a1, double a0) { double k = 2 * RATE, n = k * k + a1 * k + a0; double v[5] = {(b2 * k * k + b0) / n, (2 * b0 - 2 * b2 * k * k) / n, (b2 * k * k + b0) / n, (2 * a0 - 2 * k * k) / n, (k * k - a1 * k + a0) / n}; for (int i = 0; i < 5; i++) o[i] = v[i]; };
    double a = T * 20.598997, b = T * 107.65265, c = T * 737.86223, d = T * 12194.217; bi(f[0], 1, 0, 2 * a, a * a); bi(f[1], 1, 0, b + c, b * c); bi(f[2], 0, d * d, 2 * d, d * d); double g = gain(1000); for (int i = 0; i < 3; i++) f[0][i] /= g; }
  double gain(double hz) const { double g = 1, w = 2 * M_PI * hz / RATE; for (auto &s : f) g *= hypot(s[0] + s[1] * cos(w) + s[2] * cos(2 * w), s[1] * sin(w) + s[2] * sin(2 * w)) / hypot(1 + s[3] * cos(w) + s[4] * cos(2 * w), s[3] * sin(w) + s[4] * sin(2 * w)); return g; }
  /// Energy of these samples, full scale being 1.
  double hear(const int16_t *b, size_t n) { double all = 0; for (size_t i = 0; i < n; i++) { float v = b[i] / 32768.0f; for (int k = 0; k < 3; k++) { float o = f[k][0] * v + z[k][0]; z[k][0] = f[k][1] * v - f[k][3] * o + z[k][1]; z[k][1] = f[k][2] * v - f[k][4] * o; v = o; } all += v * v; } return n ? all / n : 0; }
};
inline float decibels(double e, float offset) { return 10 * log10(std::max(e, 1e-12)) + offset; }
inline const char *like(float db) { return db < 32 ? "Very quiet, like a library at night" : db < 42 ? "Quiet, like a bedroom or a park" : db < 52 ? "Calm, like a quiet street" : db < 62 ? "Like a conversation" : db < 72 ? "Busy, like a main road" : db < 82 ? "Loud, like heavy traffic" : "Very loud. Hours of this harm hearing"; }
const char *const SOUND = "time,latitude,longitude,decibels,loudest,seconds,sound\n";
/// One stay in one spot of about 20 metres. Gives a line for the file when it ends, and now and then when it is long.
struct Stay {
  int la = 0, lo = 0, longs = 0, places = 0; uint32_t secs = 0, last = 0; double e = 0, lat = 0, lon = 0; float loud = 0; bool in = false;
  string close() { if (!in || secs < 2) { in = false; return ""; } in = false; places++; return say("%u,%.6f,%.6f,%.1f,%.1f,%u,Other\n", (unsigned)last, lat, lon, 10 * log10(e / secs), loud, (unsigned)secs); } // "Other": this device measures, it does not tell sounds apart
  string hear(float db, float top, const Fix *f, uint32_t t) {
    if (!f || f->acc >= 45) return close(); int a = floor(f->lat * 5000), o = floor(f->lon * 4000); string out; if (!in || a != la || o != lo) { out = close(); longs = 0; } if (!in) { in = true; secs = 0; e = 0; loud = 0; la = a; lo = o; }
    e += pow(10, db / 10); loud = std::max(loud, top); secs++; last = t; lat = f->lat; lon = f->lon; if (secs >= (longs < 5 ? 30u : 600u)) { longs++; out += close(); places--; } return out; }
};
