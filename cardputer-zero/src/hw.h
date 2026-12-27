// What the CardputerZero is made of, seen from Linux: screen, keys, pins, radios, sensors and other programs. Only what listens: nothing in here sends.
#pragma once
#include <arpa/inet.h>
#include <atomic>
#include <chrono>
#include <csignal>
#include <dirent.h>
#include <fcntl.h>
#include <functional>
#include <linux/fb.h>
#include <linux/i2c-dev.h>
#include <linux/i2c.h>
#include <linux/input.h>
#include <linux/rtc.h>
#include <linux/spi/spidev.h>
#include <mutex>
#include <poll.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/time.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <termios.h>
#include <thread>
#include <unistd.h>
#include <RadioLib.h>
#include "../../cardputer/src/core.h"

inline uint32_t ms() { static auto t = std::chrono::steady_clock::now(); return std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - t).count() + 1; }
inline void rest(int n) { std::this_thread::sleep_for(std::chrono::milliseconds(n)); }

// ---- files and programs
inline string slurp(const string &p, size_t most = 1 << 20) { string o; int f = open(p.c_str(), O_RDONLY | O_CLOEXEC); if (f < 0) return o; char b[4096]; ssize_t n; while (o.size() < most && (n = read(f, b, sizeof b)) > 0) o.append(b, n); close(f); return o; }
inline string word(const string &p) { string s = slurp(p, 4096); while (s.size() && isspace((u8)s.back())) s.pop_back(); return s; }
inline bool spit(const string &p, const string &s) { int f = open(p.c_str(), O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600); if (f < 0) return false; bool ok = write(f, s.data(), s.size()) == (ssize_t)s.size(); close(f); return ok; }
inline vector<string> names(const string &d) { vector<string> v; if (DIR *x = opendir(d.c_str())) { while (dirent *e = readdir(x)) if (e->d_name[0] != '.') v.push_back(e->d_name); closedir(x); } std::sort(v.begin(), v.end()); return v; }
inline long size_of(const string &p) { struct stat s; return stat(p.c_str(), &s) ? -1 : s.st_size; }
/// Starts a program without a shell in between, so that no network's name can become a command. `out` gets what it prints.
inline pid_t start(const vector<string> &a, int *out = nullptr, int *in = nullptr) {
  int o[2] = {-1, -1}, i[2] = {-1, -1}; if (out && pipe2(o, O_CLOEXEC)) return -1; if (in && pipe2(i, O_CLOEXEC)) return -1; vector<char *> v; for (auto &s : a) v.push_back((char *)s.c_str()); v.push_back(nullptr); pid_t p = fork();
  if (!p) { sigset_t none; sigemptyset(&none); sigprocmask(SIG_SETMASK, &none, nullptr); signal(SIGPIPE, SIG_DFL); int z = open("/dev/null", O_RDWR); dup2(in ? i[0] : z, 0); dup2(out ? o[1] : z, 1); execvp(v[0], v.data()); _exit(127); }
  if (out) { close(o[1]); *out = o[0]; } if (in) { close(i[0]); *in = i[1]; } return p;
}
/// Runs a program to its end and gives back what it printed; it is stopped after `secs`.
inline string run(const vector<string> &a, int secs = 15, int *code = nullptr, const string &say_ = "") {
  int f, w; pid_t p = start(a, &f, say_.size() ? &w : nullptr); string o; if (p < 0) { if (code) *code = -1; return o; } if (say_.size()) { (void)!write(w, say_.data(), say_.size()); close(w); } uint32_t end = ms() + secs * 1000; char b[4096];
  while (ms() < end) { pollfd q{f, POLLIN, 0}; int r = poll(&q, 1, end - ms()); if (r <= 0) break; ssize_t n = read(f, b, sizeof b); if (n <= 0) break; if (o.size() < 1 << 20) o.append(b, n); }
  close(f); int s = 0; for (int k = 0; k < 20; k++) { if (waitpid(p, &s, WNOHANG) == p) { p = 0; break; } if (ms() >= end) kill(p, k < 10 ? SIGTERM : SIGKILL); rest(k ? 50 : 5); } if (p) { kill(p, SIGKILL); waitpid(p, &s, 0); } if (code) *code = WIFEXITED(s) ? WEXITSTATUS(s) : -1; return o;
}
/// Ends a program the friendly way, so that it can finish its file.
inline void finish(pid_t &p, int secs = 6) { if (p <= 0) return; kill(p, SIGINT); int s; for (int k = 0; k < secs * 20; k++) { if (waitpid(p, &s, WNOHANG) == p) { p = 0; return; } rest(50); } kill(p, SIGKILL); waitpid(p, &s, 0); p = 0; }

// ---- the small screen: 320 x 170, 16 bits, through the kernel's framebuffer
struct Panel { u8 *at = nullptr; int pitch = 0; int fd = -1;
  bool find() { for (const char *p : {"/dev/fb_lcd", "/dev/fb0", "/dev/fb1"}) { int f = open(p, O_RDWR | O_CLOEXEC); if (f < 0) continue; fb_var_screeninfo v{}; fb_fix_screeninfo x{}; if (ioctl(f, FBIOGET_VSCREENINFO, &v) || ioctl(f, FBIOGET_FSCREENINFO, &x) || v.xres != 320 || v.yres != 170 || v.bits_per_pixel != 16) { close(f); continue; }
      ioctl(f, FBIOBLANK, 0); v.activate = FB_ACTIVATE_NOW | FB_ACTIVATE_FORCE; ioctl(f, FBIOPUT_VSCREENINFO, &v); // the text console is off, so nobody else switches the panel on
      void *m = mmap(nullptr, x.line_length * 170, PROT_READ | PROT_WRITE, MAP_SHARED, f, 0); if (m == MAP_FAILED) { close(f); continue; } at = (u8 *)m; pitch = x.line_length; fd = f; return true; } return false; }
  void show(const uint16_t *px) { if (!at) return; for (int y = 0; y < 170; y++) { uint16_t *o = (uint16_t *)(at + y * pitch); const uint16_t *i = px + y * 320; for (int x = 0; x < 320; x++) o[x] = __builtin_bswap16(i[x]); } } };
inline void backlight(int percent) { static int was = -1; if (percent != was && spit("/sys/class/backlight/backlight/brightness", say("%d", percent))) was = percent; }

// ---- the keys. The driver gives symbols codes of their own (its keymap file, tca8418_keypad_m5stack_keymap.map)
struct Keys { int fd = -1; bool shift = false, ctrl = false; uint32_t looked = 0;
  static int symbol(int c) { static const struct { u8 c; char s; } S[] = {{26, '!'}, {27, '@'}, {39, '#'}, {40, '$'}, {41, '%'}, {43, '^'}, {51, '&'}, {52, '*'}, {53, '('}, {94, ')'}, {55, '~'}, {69, '`'}, {70, '_'}, {71, '-'}, {72, '+'}, {73, '='}, {74, '['}, {75, ']'}, {76, '{'}, {77, '}'}, {79, ';'}, {80, ':'}, {81, '\''}, {82, '"'}, {83, '<'}, {85, '>'}, {86, '\\'}, {89, '|'}, {90, ','}, {91, '.'}, {92, '/'}, {93, '?'}, {57, ' '}}; for (auto &s : S) if (s.c == c) return s.s; return 0; }
  static int letter(int c, bool up) { static const char *R[] = {"1234567890", "qwertyuiop", "asdfghjkl", "zxcvbnm"}; static const int A[] = {2, 16, 30, 44}; for (int i = 0; i < 4; i++) if (c >= A[i] && c < A[i] + (int)strlen(R[i])) { char k = R[i][c - A[i]]; return up ? toupper(k) : k; } return 0; }
  /// Calls `f(code, character or 0, 1 pressed / 2 held / 0 let go)`.
  void take(int wait, const std::function<void(int, int, int)> &f) {
    if (fd < 0) { if (ms() - looked > 1000) { looked = ms(); fd = open("/dev/input/by-path/platform-3f804000.i2c-event", O_RDONLY | O_NONBLOCK | O_CLOEXEC); if (fd >= 0) ioctl(fd, EVIOCGRAB, 1); } if (fd < 0) { rest(wait); return; } } // ours alone: the big screen gets keys only through us
    pollfd p{fd, POLLIN, 0}; if (poll(&p, 1, wait) <= 0) return; input_event e; ssize_t n; while ((n = read(fd, &e, sizeof e)) == sizeof e) { if (e.type != EV_KEY) continue; if (e.code == KEY_LEFTSHIFT) { shift = e.value; } if (e.code == KEY_LEFTCTRL) { ctrl = e.value; } int c = symbol(e.code); f(e.code, c ? c : letter(e.code, shift), e.value); } if (n < 0 && errno != EAGAIN) { close(fd); fd = -1; } } };

// ---- pins, straight at the chip's registers: the kernel keeps pin 22 for a card reader that is not there
struct Pins { volatile uint32_t *r = nullptr; bool open_() { int f = open("/dev/gpiomem", O_RDWR | O_SYNC | O_CLOEXEC); if (f < 0) return false; void *m = mmap(nullptr, 4096, PROT_READ | PROT_WRITE, MAP_SHARED, f, 0); close(f); if (m == MAP_FAILED) return false; r = (volatile uint32_t *)m; return true; }
  void mode(int p, bool out) { if (r) r[p / 10] = (r[p / 10] & ~(7u << p % 10 * 3)) | (uint32_t)out << p % 10 * 3; } void put(int p, bool v) { if (r) r[v ? 7 : 10] = 1u << p; } bool get(int p) const { return r && r[13] >> p & 1; } };
inline Pins pins;
/// Reads or writes one register on the board's own bus.
inline int i2c(int dev, int reg, int val = -1) { int f = open("/dev/i2c-1", O_RDWR | O_CLOEXEC); if (f < 0) return -1; i2c_smbus_data d{}; d.byte = val; i2c_smbus_ioctl_data a{(u8)(val < 0 ? I2C_SMBUS_READ : I2C_SMBUS_WRITE), (u8)reg, I2C_SMBUS_BYTE_DATA, &d}; int e = ioctl(f, I2C_SLAVE_FORCE, dev) || ioctl(f, I2C_SMBUS, &a); close(f); return e ? -1 : val < 0 ? d.byte : 0; }
/// Gives the cap its power and connects its antenna. True when a Cap LoRa-1262 answers.
inline bool cap_on() {
  pins.mode(22, false); pins.mode(23, false); pins.put(26, true); pins.mode(26, true); spit("/sys/class/leds/ext_usb_gpio_fun/brightness", "0"); spit("/sys/class/leds/ext_5v_out/brightness", "1"); rest(150); int v[3]; const int R[] = {5, 3, 7}; // output, direction, high impedance
  for (int i = 0; i < 3; i++) if ((v[i] = i2c(0x43, R[i])) < 0) return false; return !i2c(0x43, 5, v[0] | 1) && !i2c(0x43, 7, v[2] & ~1) && !i2c(0x43, 3, v[1] | 1);
}
/// What RadioLib needs to know about this computer. The kernel moves the select pin itself.
struct Hal : RadioLibHal { int fd = -1; Hal() : RadioLibHal(0, 1, 0, 1, 1, 2) {}
  int16_t init() override { return spiBegin(); } int16_t term() override { return spiEnd(); }
  void pinMode(uint32_t p, uint32_t m) override { if (p != RADIOLIB_NC) pins.mode(p, m); } void digitalWrite(uint32_t p, uint32_t v) override { if (p != RADIOLIB_NC) pins.put(p, v); } uint32_t digitalRead(uint32_t p) override { return p != RADIOLIB_NC && pins.get(p); }
  void attachInterrupt(uint32_t, void (*)(void), uint32_t) override {} void detachInterrupt(uint32_t) override {} void delay(RadioLibTime_t t) override { rest(t); } void delayMicroseconds(RadioLibTime_t t) override { std::this_thread::sleep_for(std::chrono::microseconds(t)); } RadioLibTime_t millis() override { return ms(); } RadioLibTime_t micros() override { return (RadioLibTime_t)ms() * 1000; } long pulseIn(uint32_t, uint32_t, RadioLibTime_t) override { return 0; }
  int16_t spiBegin() override { if (fd < 0) fd = open("/dev/spidev0.1", O_RDWR | O_CLOEXEC); u8 m = 0; uint32_t hz = 2000000; return fd < 0 || ioctl(fd, SPI_IOC_WR_MODE, &m) || ioctl(fd, SPI_IOC_WR_MAX_SPEED_HZ, &hz) ? -1 : 0; } void spiBeginTransaction() override {} void spiEndTransaction() override {} int16_t spiEnd() override { if (fd >= 0) close(fd); fd = -1; return 0; }
  int16_t spiTransfer(uint8_t *o, size_t n, uint8_t *i) override { spi_ioc_transfer t{}; t.tx_buf = (uintptr_t)o; t.rx_buf = (uintptr_t)i; t.len = n; t.speed_hz = 2000000; t.bits_per_word = 8; return ioctl(fd, SPI_IOC_MESSAGE(1), &t) < 0 ? -1 : 0; } };

// ---- Bluetooth, below BlueZ (which stays off): the chip only listens for announcements and never asks anyone for more
struct Blue { int s = -1; struct Addr { unsigned short family, dev, channel; }; struct Filter { uint32_t type, event[2]; uint16_t opcode; };
  void order(int op, std::initializer_list<u8> d) { u8 b[40] = {1, (u8)op, (u8)(op >> 8), (u8)d.size()}; std::copy(d.begin(), d.end(), b + 4); (void)!write(s, b, 4 + d.size()); rest(30); }
  /// `gentle`: 20 of every 320 thousandths of a second instead of half of the time, so that a headset on the same radio gets its sound evenly.
  bool open_(bool gentle = false) { s = socket(AF_BLUETOOTH, SOCK_RAW | SOCK_CLOEXEC, 1); if (s < 0) return false; ioctl(s, _IOW('H', 201, int), 0); Addr a{AF_BLUETOOTH, 0, 0}; Filter f{1u << 4, {0, 1u << (0x3e - 32)}, 0}; if (bind(s, (sockaddr *)&a, sizeof a) || setsockopt(s, 0, 2, &f, sizeof f)) { close(s); s = -1; return false; }
    order(0x200c, {0, 0}); order(0x200b, {0 /* passive */, (u8)(gentle ? 0 : 0x40), (u8)(gentle ? 2 : 1), (u8)(gentle ? 0x20 : 0xa0), 0, 0, 0}); order(0x200c, {1, 0}); return true; }
  /// One round of what was heard: address, strength, the announcement.
  void hear(const std::function<void(u64, int, const u8 *, size_t)> &f) { pollfd p{s, POLLIN, 0}; if (poll(&p, 1, 500) <= 0) return; u8 b[260]; ssize_t n = read(s, b, sizeof b); if (n < 0) { close(s); s = -1; return; } if (n < 5 || b[0] != 4 || b[1] != 0x3e || b[3] != 2) return;
    size_t i = 5; for (int k = 0; k < b[4] && i + 9 <= (size_t)n; k++) { u64 m = 0; for (int j = 5; j >= 0; j--) m = m << 8 | b[i + 2 + j]; size_t l = b[i + 8]; if (i + 10 + l > (size_t)n) break; f(m, (int8_t)b[i + 9 + l], b + i + 9, l); i += 10 + l; } } };

// ---- Wi-Fi: `iw` listens on each channel without calling out
/// Reads what `iw dev wlan0 scan` prints.
inline vector<Net> heard(const string &t, uint32_t now) {
  vector<Net> v; bool rsn = false, wpa = false, psk = false, sae = false, eap = false, priv = false; char in = 0; auto end = [&] { if (v.empty()) return; v.back().auth = eap ? 5 : sae ? psk ? 7 : 6 : rsn ? 3 : wpa ? 2 : priv ? 1 : 0; rsn = wpa = psk = sae = eap = priv = false; in = 0; };
  for (size_t i = 0, j; i < t.size(); i = j + 1) { j = std::min(t.find('\n', i), t.size()); string l = t.substr(i, j - i); if (!l.compare(0, 4, "BSS ") && l.size() > 21) { end(); u64 m = 0; for (int k = 0; k < 6; k++) m = m << 8 | strtoul(l.substr(4 + k * 3, 2).c_str(), 0, 16); v.push_back({m, "", -100, 0, 0, now}); continue; } if (v.empty()) continue; Net &n = v.back(); size_t a = l.find_first_not_of('\t'); if (a == string::npos) continue; int deep = a; l = l.substr(a); if (deep == 1) in = 0;
    if (!l.compare(0, 6, "freq: ")) { int f = atoi(l.c_str() + 6); n.chan = f == 2484 ? 14 : f < 3000 ? (f - 2407) / 5 : (f - 5000) / 5; } else if (!l.compare(0, 11, "last seen: ") && l.find("ms ago") != string::npos) n.seen = now - std::min<uint32_t>(now, atoi(l.c_str() + 11)); else if (!l.compare(0, 8, "signal: ")) n.dbm = std::max(-127.0, atof(l.c_str() + 8)); else if (!l.compare(0, 12, "capability: ")) priv = l.find("Privacy") != string::npos; else if (deep == 1 && !l.compare(0, 4, "RSN:")) { rsn = true; in = 'R'; } else if (deep == 1 && !l.compare(0, 4, "WPA:")) { wpa = true; in = 'W'; }
    else if (deep == 1 && !l.compare(0, 6, "SSID: ")) { string r, s = l.substr(6); for (size_t k = 0; k < s.size(); k++) if (s[k] == '\\' && k + 3 < s.size() && s[k + 1] == 'x') { r += (char)strtoul(s.substr(k + 2, 2).c_str(), 0, 16); k += 3; } else if (s[k] == '\\' && k + 1 < s.size() && s[k + 1] == '\\') { r += '\\'; k++; } else r += s[k]; n.name = clean(r); }
    if (in == 'R' && l.find("Authentication suites:") != string::npos) { psk = l.find("PSK") != string::npos; sae = l.find("SAE") != string::npos; eap = l.find("802.1X") != string::npos || l.find("EAP") != string::npos; } }
  end(); return v;
}

// ---- the clock with its own battery, always UTC
inline void clock_keep() { int f = open("/dev/rtc0", O_RDWR | O_CLOEXEC); if (f < 0) return; time_t t = time(nullptr); struct tm x; gmtime_r(&t, &x); rtc_time r{x.tm_sec, x.tm_min, x.tm_hour, x.tm_mday, x.tm_mon, x.tm_year, 0, 0, 0}; ioctl(f, RTC_SET_TIME, &r); close(f); }
inline void clock_read() { long t = atol(word("/sys/class/rtc/rtc0/since_epoch").c_str()); if (t > (long)REAL && t > time(nullptr) + 2) { timeval v{t, 0}; settimeofday(&v, 0); } }

// ---- lines from a serial port
inline int serial(const char *p, speed_t s) { int f = open(p, O_RDWR | O_NOCTTY | O_NONBLOCK | O_CLOEXEC); if (f < 0) return f; termios t; if (tcgetattr(f, &t)) { close(f); return -1; } cfmakeraw(&t); t.c_cflag |= CLOCAL | CREAD; cfsetspeed(&t, s); tcsetattr(f, TCSANOW, &t); return f; }

// ---- movement: up to three numbers of one sensor
struct Sense { string at; float k = 0; bool find(const char *what) { for (auto &d : names("/sys/bus/iio/devices")) { string p = "/sys/bus/iio/devices/" + d + "/in_" + what; if (size_of(p + "_x_raw") >= 0) { at = p; string s = word(p + "_scale"); if (s.empty()) s = word(p + "_x_scale"); k = s.empty() ? 1 : atof(s.c_str()); return true; } } return false; } bool read_(float *v) { if (at.empty()) return false; int i = 0; for (const char *a : {"_x_raw", "_y_raw", "_z_raw"}) { string s = word(at + a); if (s.empty()) return false; v[i++] = atof(s.c_str()) * k; } return true; } };

// ---- the camera, through the maker's own programs
const int VW = 320, VH = 180;
struct Camera { pid_t live = 0, film = 0; int pipe_ = -1; std::mutex m; vector<uint16_t> pic; uint32_t at = 0, since = 0; std::thread t; string file; std::atomic<bool> busy{false}; std::mutex door;
  static uint16_t rgb(int y, int u, int v) { y = (y - 16) * 298 + 128; u -= 128; v -= 128; auto k = [](int x) { return x < 0 ? 0 : x > 65535 ? 255 : x >> 8; }; int r = k(y + 409 * v), g = k(y - 100 * u - 208 * v), b = k(y + 516 * u); return __builtin_bswap16((r & 0xf8) << 8 | (g & 0xfc) << 3 | b >> 3); }
  bool look() { std::lock_guard<std::mutex> one(door); if (live || film || busy) return false; live = start({"rpicam-vid", "-n", "-v", "0", "-t", "0", "--mode", "1640:1232", "--width", "320", "--height", "180", "--framerate", "20", "--codec", "yuv420", "--flush", "-o", "-"}, &pipe_); if (live <= 0) { live = 0; return false; }
    if (t.joinable()) t.join(); t = std::thread([this, f = pipe_] { vector<u8> b(VW * VH * 3 / 2); size_t have = 0; vector<uint16_t> o(VW * VH); for (;;) { ssize_t n = read(f, b.data() + have, b.size() - have); if (n <= 0) break; have += n; if (have < b.size()) continue; have = 0; const u8 *U = &b[VW * VH], *V = U + VW * VH / 4; for (int y = 0; y < VH; y++) for (int x = 0; x < VW; x++) { int c = y / 2 * (VW / 2) + x / 2; o[y * VW + x] = rgb(b[y * VW + x], U[c], V[c]); } std::lock_guard<std::mutex> g(m); pic = o; at = ms(); } close(f); }); return true; }
  void away() { finish(live, 3); if (t.joinable()) t.join(); std::lock_guard<std::mutex> g(m); at = 0; }
  bool gone() { int s; if (live && waitpid(live, &s, WNOHANG) == live) { live = 0; return true; } if (film && waitpid(film, &s, WNOHANG) == film) { film = 0; return true; } return false; } };
