// Run by test.sh. All names, addresses and places in here are made up.
#undef NDEBUG
#include "core.h"
#include <cassert>
static string nmea(string s) { u8 x = 0; for (char c : s) x ^= c; return "$" + s + say("*%02X", x) + "\r\n"; }
static bool feed(Gps &g, string s, uint32_t ms) { bool y = false; for (char c : s) y |= g.hear(c, ms); return y; }
static Dev bt(vector<u8> v, u64 mac = 0x112233445566) { Dev d{}; d.mac = mac; advert(v.data(), v.size(), d); return d; }
int main() {
  // words and time
  assert(clean("  caf\xc3\xa9 \xff\x01" "bar ") == "caf\xc3\xa9 bar" && clean(string("\xe2\x80", 2)) == "" && clean(string(50, 'x')).size() == 32); assert(cell("a,\"b\"") == "\"a,\"\"b\"\"\"" && cell("plain") == "plain" && quote("a\"\\\n") == "\"a\\\"\\\\ \"");
  assert(epoch(1970, 1, 1, 0, 0, 0) == 0 && epoch(2024, 2, 29, 12, 0, 1) == 1709208001 && epoch(2026, 12, 26, 23, 59, 59) == 1798329599 && stamp(1798329599, "%Y-%m-%d %H:%M:%S") == "2026-12-26 23:59:59");
  // Wi-Fi
  assert(leave_out("Bean House_nomap") && leave_out("x_OPTOUT_y") && leave_out("Kim\xe2\x80\x99s Galaxy S30") && leave_out("DIRECT-ab-TV") && !leave_out("Bean House") && !leave_out("")); assert(*odd(0x001337aabbcc) && *odd(0xdeadbeefdead) && !*odd(0x101337aabbcc) && !*odd(0x112233445566));
  Fix f; f.lat = 39.5; f.lon = -98.25; f.alt = 1610.4; f.acc = 6.4; Net n{0x0a1b2c3d4e5f, "Bean, House", -61, 11, 3, 0}; assert(row(n, 1709208001, f) == "0a:1b:2c:3d:4e:5f,\"Bean, House\",[WPA2-PSK-CCMP][ESS],2024-02-29 12:00:01,11,-61,39.500000,-98.250000,1610,6,WIFI\n");
  static Seen s; assert(s.take(1, -80) && !s.take(1, -76) && s.take(1, -74) && !s.take(1, -80) && s.count == 1); for (u64 i = 2; i < 3000; i++) assert(s.take(i * 7919, -70)); int again = 0; for (u64 i = 2; i < 3000; i++) again += s.take(i * 7919, -70); assert(again < 60 && s.count >= 2999);
  // satellites
  Gps g; assert(feed(g, nmea("GNRMC,120001.00,A,3930.0000,N,09815.0000,W,10.0,45.0,290224,,,A"), 1000)); assert(g.fix && fabs(g.now.lat - 39.5) < 1e-9 && fabs(g.now.lon + 98.25) < 1e-9 && fabs(g.now.mph - 11.5078) < .01 && g.utc == 1709208001 && !g.good(1000));
  assert(feed(g, nmea("GNGGA,120001.00,3930.0000,N,09815.0000,W,1,09,1.2,1610.4,M,-20.0,M,,"), 1000) && g.used == 9 && g.good(12999) && !g.good(13000)); assert(!feed(g, "$GNRMC,120001.00,A,0000.0000,N,09815.0000,W,10.0,45.0,290224,,,A*00\r\n", 1000) && g.now.lat == 39.5);
  assert(feed(g, nmea("GPGSV,1,1,03,10,63,137,17,07,,,,05,12,300,"), 2000) && g.sky.size() == 2 && g.sky[0].up == 63 && g.sky[0].dir == 137 && g.sky[0].snr == 17 && g.sky[1].snr == 0); feed(g, nmea("GPGSV,1,1,01,10,63,137,31,8"), 2100); assert(g.sky.size() == 2 && g.sky[0].snr == 31); feed(g, nmea("BDGSV,1,1,01,22,40,010,28"), 9000); assert(g.sky.size() == 1 && g.sky[0].sys == 'C');
  assert(feed(g, nmea("GNRMC,,V,,,,,,,,,,N"), 9000) && !g.fix && g.now.lat == 39.5); for (string bad : {"$", "$*", "$GP*00", "*00", "$GNRMC*21"}) feed(g, bad + "\n", 1); feed(g, nmea("GNRMC,1,A,3,N,4,W"), 1); feed(g, nmea("GPGSV,1"), 1); feed(g, nmea("GNRMC,1,A,3,N,4,W,,,2"), 1); assert(fabs(metres(39.5, -98.25, 39.51, -98.25) - 1112) < 1);
  // Bluetooth, the same examples as in the phone's test
  assert(!strcmp(bt({3, 3, 0x82, 0x30, 8, 9, 'F', 'l', 'i', 'p', 'p', 'e', 'r'}).what, "Flipper Zero") && bt({}, 0x0cfa22000001).mark == TOOL && bt({5, 9, 'F', 'l', 'i', 'p'}).mark == PLAIN); assert(!strcmp(bt({6, 0xff, 0x4c, 0, 0x12, 0x19, 0x10}).what, "AirTag away from its owner") && !strcmp(bt({5, 0xff, 0x4c, 0, 0x12, 2}).what, "Apple device, findable"));
  assert(bt({4, 0xff, 6, 0, 3}).offer && bt({6, 9, 'H', 'C', '-', '0', '5'}).mark == NOTE && !strcmp(bt({3, 0x19, 0xc1, 0}).what, "Watch") && !strcmp(bt({3, 2, 0x5a, 0xfd}).what, "SmartTag tracker")); for (vector<u8> bad : {vector<u8>{}, {0}, {5}, {200, 9, 'x'}, {1, 0xff}, {2, 0xff, 1}, {2, 0x16, 1}, {3, 7, 1, 2}}) assert(!*bt(bad).what);
  // the mesh
  u8 p[18] = {255, 255, 255, 255, 0x78, 0x56, 0x34, 0x12, 9, 0, 0, 0, 0x65, 8}; Packet q; assert(header(p, 18, q) && q.from == 0x12345678 && q.id == 9 && q.hops == -1); p[12] = 0x62; assert(header(p, 18, q) && q.hops == 1 && !header(p, 15, q));
  u8 m[] = {8, 4, 18, 16, 10, 3, '!', '1', '2', 18, 9, 'B', 'e', 'a', 'n', ' ', 'N', 'o', 'd', 'e'}; assert(called(m, sizeof m) == "Bean Node"); m[1] = 1; assert(called(m, sizeof m) == ""); m[1] = 4; for (size_t i = 0; i < sizeof m; i++) assert(called(m, i) != "Bean Node"); for (int i = 0; i < 256; i++) { u8 z[8] = {8, 4, 18, (u8)i, (u8)(i * 7), (u8)(i * 13), (u8)i, 255}; called(z, 8); }
  // sound: the table in IEC 61672 says -19.1 dB at 100 Hz, 0 at 1 kHz, +1.0 at 4 kHz
  Meter w; auto db = [&](double hz) { return 20 * log10(w.gain(hz)); }; assert(fabs(db(100) + 19.1) < .4 && fabs(db(1000)) < .01 && fabs(db(250) + 8.6) < .3 && fabs(db(4000) - 1) < 1.2); vector<int16_t> tone(16000); for (int i = 0; i < 16000; i++) tone[i] = 3276.8 * sin(2 * M_PI * 1000 * i / 16000); w.hear(tone.data(), 16000); assert(fabs(decibels(w.hear(tone.data(), 16000), 0) + 23.01) < .1);
  Stay y; string o; f.acc = 6; for (int i = 0; i < 30; i++) o += y.hear(50, 60, &f, 1709208001 + i); assert(o == "1709208030,39.500000,-98.250000,50.0,60.0,30,Other\n"); y.hear(40, 41, &f, 1709208031); y.hear(40, 41, &f, 1709208032); f.lat += .001; assert(y.hear(70, 71, &f, 1709208033) == "1709208032,39.500000,-98.250000,40.0,41.0,2,Other\n" && y.hear(70, 71, nullptr, 1709208034) == "");
  puts("core: all good");
}
