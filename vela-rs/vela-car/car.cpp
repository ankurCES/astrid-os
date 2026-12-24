// vela-car: puts Astrid's own screens on a car's head unit, over the protocol Android Auto uses. Written from public descriptions of that protocol; nothing in it comes from Google.
// The picture is drawn by vela-gfx (car.rs), which starts this program and is at the other end of its standard input: "next" asks for a picture of 800 by 480, and what the car says goes back as lines.
// usage: vela-car usb          the phone's USB port offers itself as an accessory, and turns into one when a car asks
//        vela-car tcp <port>   for a test head unit; listens on this machine only
//        vela-car speed        how long making a picture ready takes, without a car
// ponytail: no sound, microphone or phone calls go to the car; its own radio keeps playing. Add the audio channels when Astrid has something to say on the road.
#include <arpa/inet.h>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <csignal>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <deque>
#include <fcntl.h>
#include <map>
#include <mutex>
#include <netinet/tcp.h>
#include <poll.h>
#include <string>
#include <sys/socket.h>
#include <sys/stat.h>
#include <thread>
#include <unistd.h>
#include <vector>
#ifdef __linux__
#include <linux/usb/functionfs.h>
#include <sys/mount.h>
#endif
#include "codec_api.h"
using std::string; using u8 = unsigned char; typedef std::lock_guard<std::mutex> Lock;
const int W = 800, H = 480;
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
static void note(const char* f, ...) { va_list a; va_start(a, f); fprintf(stderr, "[vela-car] "); vfprintf(stderr, f, a); fputc('\n', stderr); va_end(a); }

// ---- OpenSSL, the system's own library: only the calls used here, so that its headers are not needed to build
extern "C" {
typedef struct ssl_st SSL; typedef struct ssl_ctx_st SSL_CTX; typedef struct bio_st BIO; typedef struct x509_st X509; typedef struct evp_pkey_st EVP_PKEY; typedef struct X509_name_st X509_NAME; struct x509_store_ctx_st;
const void* TLS_server_method(); SSL_CTX* SSL_CTX_new(const void*); long SSL_CTX_ctrl(SSL_CTX*, int, long, void*); int SSL_CTX_set_cipher_list(SSL_CTX*, const char*); void SSL_CTX_set_verify(SSL_CTX*, int, int (*)(int, x509_store_ctx_st*)); int SSL_CTX_use_certificate_chain_file(SSL_CTX*, const char*); int SSL_CTX_use_PrivateKey_file(SSL_CTX*, const char*, int); int SSL_CTX_check_private_key(const SSL_CTX*);
SSL* SSL_new(SSL_CTX*); void SSL_free(SSL*); void SSL_set_bio(SSL*, BIO*, BIO*); void SSL_set_accept_state(SSL*); int SSL_do_handshake(SSL*); int SSL_read(SSL*, void*, int); int SSL_write(SSL*, const void*, int); int SSL_get_error(const SSL*, int); int SSL_set_session_id_context(SSL*, const u8*, unsigned);
BIO* BIO_new(const void*); const void* BIO_s_mem(); int BIO_read(BIO*, void*, int); int BIO_write(BIO*, const void*, int); unsigned long ERR_get_error(); void ERR_error_string_n(unsigned long, char*, size_t);
EVP_PKEY* EVP_PKEY_Q_keygen(void*, const char*, const char*, ...); void EVP_PKEY_free(EVP_PKEY*); X509* X509_new(); void X509_free(X509*); int X509_set_version(X509*, long); void* X509_get_serialNumber(X509*); int ASN1_INTEGER_set(void*, long); void* X509_getm_notBefore(const X509*); void* X509_getm_notAfter(const X509*); int ASN1_TIME_set_string(void*, const char*); int X509_set_pubkey(X509*, EVP_PKEY*); X509_NAME* X509_get_subject_name(const X509*); int X509_NAME_add_entry_by_txt(X509_NAME*, const char*, int, const u8*, int, int, int); int X509_set_issuer_name(X509*, const X509_NAME*); const void* EVP_sha256(); int X509_sign(X509*, EVP_PKEY*, const void*);
int PEM_write_PrivateKey(FILE*, const EVP_PKEY*, const void*, const u8*, int, void*, void*); int PEM_write_X509(FILE*, const X509*);
}
static string whose() { const char* d = getenv("VELA_CAR_KEYS"); return d ? d : "/var/vela/car"; }
/// The phone's certificate is its own, made here the first time and never sent anywhere but to the car. Cars that insist on one signed by Google refuse it.
static SSL_CTX* identity() {
    string d = whose(), c = d + "/cert.pem", k = d + "/key.pem"; mkdir(d.c_str(), 0700);
    if (access(c.c_str(), R_OK) || access(k.c_str(), R_OK)) {
        EVP_PKEY* key = EVP_PKEY_Q_keygen(nullptr, nullptr, "RSA", (size_t)2048); X509* x = X509_new(); if (!key || !x) return nullptr;
        X509_set_version(x, 2); ASN1_INTEGER_set(X509_get_serialNumber(x), 1 + time(nullptr) % 1000000000); ASN1_TIME_set_string(X509_getm_notBefore(x), "20140101000000Z"); ASN1_TIME_set_string(X509_getm_notAfter(x), "20491231235959Z"); // wide: a car's clock is often wrong
        X509_set_pubkey(x, key); X509_NAME* n = X509_get_subject_name(x); X509_NAME_add_entry_by_txt(n, "CN", 0x1001, (const u8*)"Astrid", -1, -1, 0); X509_set_issuer_name(x, n); X509_sign(x, key, EVP_sha256());
        umask(077); FILE* f = fopen(k.c_str(), "w"); FILE* g = fopen(c.c_str(), "w"); bool ok = f && g && PEM_write_PrivateKey(f, key, nullptr, nullptr, 0, nullptr, nullptr) && PEM_write_X509(g, x); if (f) fclose(f); if (g) fclose(g); X509_free(x); EVP_PKEY_free(key); if (!ok) { unlink(c.c_str()); return nullptr; }
    }
    SSL_CTX* s = SSL_CTX_new(TLS_server_method()); if (!s) return nullptr;
    SSL_CTX_ctrl(s, 123, 0x0303, nullptr); SSL_CTX_ctrl(s, 124, 0x0303, nullptr); SSL_CTX_set_cipher_list(s, "DEFAULT:@SECLEVEL=0"); // TLS 1.2 exactly; head units are old
    SSL_CTX_set_verify(s, 1, [](int, x509_store_ctx_st*) { return 1; }); // asked for as cars expect, but any is taken: which car may be used is for the person to say, on the phone
    return SSL_CTX_use_certificate_chain_file(s, c.c_str()) == 1 && SSL_CTX_use_PrivateKey_file(s, k.c_str(), 1) == 1 && SSL_CTX_check_private_key(s) == 1 ? s : nullptr;
}

// ---- protocol buffers, as much as is needed
struct Field { int n; uint64_t v; string s; };
static bool number(const string& b, size_t& i, uint64_t& v) { v = 0; for (int s = 0; i < b.size() && s < 64; s += 7) { u8 c = b[i++]; v |= (uint64_t)(c & 127) << s; if (c < 128) return true; } return false; }
static std::vector<Field> fields(const string& b) {
    std::vector<Field> o; size_t i = 0; uint64_t k, l; while (i < b.size() && number(b, i, k)) { Field f{(int)(k >> 3), 0, ""}; switch (k & 7) { case 0: if (!number(b, i, f.v)) return o; break; case 2: if (!number(b, i, l) || l > b.size() - i) return o; f.s = b.substr(i, l); i += l; break; case 1: case 5: { size_t n = (k & 7) == 1 ? 8 : 4; if (b.size() - i < n) return o; i += n; break; } default: return o; } o.push_back(f); } return o;
}
static uint64_t num(const string& b, int n, uint64_t d = 0) { for (auto& f : fields(b)) if (f.n == n) d = f.v; return d; }
static string text(const string& b, int n) { string t; for (auto& f : fields(b)) if (f.n == n) t = f.s; return t; }
static std::vector<int> list(const string& b, int n) { std::vector<int> o; for (auto& f : fields(b)) if (f.n == n) { if (f.s.empty()) o.push_back((int)f.v); size_t i = 0; uint64_t v; while (i < f.s.size() && number(f.s, i, v)) o.push_back((int)v); } return o; }
static void put(string& o, uint64_t v) { while (v > 127) { o += (char)(v | 128); v >>= 7; } o += (char)v; }
static string with(int n, uint64_t v) { string o; put(o, n << 3); put(o, v); return o; }
static string with(int n, const string& s) { string o; put(o, n << 3 | 2); put(o, s.size()); return o + s; }
static string big(uint64_t v, int n) { string o; while (n--) o += (char)(v >> 8 * n); return o; }

// ---- the other end: vela-gfx
static std::mutex saying; static std::atomic<bool> over{false}; static void leave();
static void say(const char* f, ...) { char b[300]; va_list a; va_start(a, f); int n = vsnprintf(b, sizeof b - 1, f, a); va_end(a); n = std::min(n, (int)sizeof b - 2); for (int i = 0; i < n; i++) if ((u8)b[i] < 32) b[i] = ' '; b[n] = '\n'; Lock l(saying); if (send(0, b, n + 1, 0) < 0 && errno != ENOTSOCK) over = true; }

// ---- one car, from its first message to the last
struct Screen { int index = -1, w = 0, h = 0, left = 0, top = 0, inw = 0, inh = 0; double fps = 30; }; // the car's picture, and the part of it that is Astrid's
struct Car {
    int in, out; bool usb; SSL* ssl; BIO *from, *to; std::mutex writing, sealing; std::condition_variable more; std::deque<string> line; std::thread sender; bool sealed = false; std::atomic<bool> alive{true}, shown{false}; std::atomic<int> room{0}, session{0}; /* its number is never used again, not even for the next car: the encoder starts afresh when it changes */ Screen s; std::vector<Screen> could; int video = -1, touch = -1, sensor = -1, tw = 0, th = 0; std::vector<int> senses, keys; std::map<int, string> parts; string why = "The car went away"; bool met = false; double asked = 0;
    Car(int i, int o, bool u, SSL_CTX* c) : in(i), out(o), usb(u) { ssl = SSL_new(c); from = BIO_new(BIO_s_mem()); to = BIO_new(BIO_s_mem()); SSL_set_bio(ssl, from, to); SSL_set_accept_state(ssl); SSL_set_session_id_context(ssl, (const u8*)"astrid", 6); sender = std::thread([this] { drain(); }); }
    ~Car() { end("Stopped"); more.notify_all(); sender.join(); SSL_free(ssl); }
    bool end(const string& w) { if (alive.exchange(false)) why = w; return false; }
    /// Sending has its own thread: on a cable a write lasts until the car reads, and a car that is itself writing at that moment would wait for ever.
    void drain() { while (true) { string b; { std::unique_lock<std::mutex> l(writing); more.wait_for(l, std::chrono::milliseconds(200), [&] { return !line.empty() || !alive; }); if (line.empty()) { if (!alive) return; continue; } b.swap(line.front()); line.pop_front(); } if (!wire(b)) return; } }
    bool wire(const string& b) {
        size_t n = 0; while (n < b.size()) { ssize_t k = write(out, b.data() + n, b.size() - n); if (k < 0 && errno == EINTR) continue; if (k <= 0) return end("The car went away"); n += k; }
        if (usb && b.size() % 512 == 0) (void)!write(out, "", 0); return true; // the end of a transfer has to be shorter than a packet
    }
    string pending() { string o; char b[4096]; int n; while ((n = BIO_read(to, b, sizeof b)) > 0) o.append(b, n); return o; }
    /// One message, cut into frames that each fit a USB transfer of 16 KB: some cars count on that.
    bool tell(int ch, int id, const string& body, bool control = false, bool plain = false) {
        string m = big(id, 2) + body; const size_t most = 16000; Lock l(writing); for (size_t i = 0; i < m.size(); i += most) {
            bool first = i == 0, last = i + most >= m.size(); string p = m.substr(i, most); if (!plain) { Lock k(sealing); if (SSL_write(ssl, p.data(), p.size()) <= 0) return end("The connection to the car broke"); p = pending(); }
            string f; f += (char)ch; f += (char)(first | last << 1 | (control ? 4 : 0) | (plain ? 0 : 8)); f += big(p.size(), 2); if (first && !last) f += big(m.size(), 4); line.push_back(f + p); } more.notify_one(); return alive;
    }
    void open(int ch) { tell(ch, 7, with(1, 0) + with(2, ch), true); }
    void show(bool on) { if (on && s.index >= 0 && !shown) { static int count = 0; session = ++count; tell(video, 0x8001, with(1, session) + with(2, s.index)); shown = true; say("shown 1"); } else if (!on && shown) { shown = false; tell(video, 0x8002, ""); say("shown 0"); } }
    void services(const string& b) {
        string name, id; for (auto& f : fields(b)) { if (f.n >= 2 && f.n <= 5) id += f.s + "|"; if (f.n == 14 && !f.s.empty()) name = f.s; if (f.n == 17) id += f.s; } string t = text(b, 17); auto pick = [&](int a, int c) { string x = text(t, a); return x.empty() ? text(b, c) : x; }; string make = pick(1, 2), model = pick(2, 3); if (name.empty()) name = make.empty() || model.find(make) == 0 ? model : make + " " + model; if (name.empty()) name = "Car";
        for (auto& f : fields(b)) if (f.n == 1) { int ch = num(f.s, 1); string m = text(f.s, 3), i = text(f.s, 4), n = text(f.s, 2);
            if (!i.empty() && touch < 0 && num(i, 5) == 0) { touch = ch; string ts = text(i, 2); tw = num(ts, 1); th = num(ts, 2); for (int k : list(i, 1)) for (int w : {3, 4, 19, 20, 21, 22, 23, 65536}) if (k == w) keys.push_back(k); }
            if (!n.empty() && sensor < 0) { sensor = ch; for (auto& g : fields(n)) if (g.n == 1) { int k = num(g.s, 1); if (k == 10 || k == 13) senses.push_back(k); } }
            if (!m.empty() && video < 0 && num(m, 7) == 0) { int at = 0; for (auto& g : fields(m)) if (g.n == 4) { static const int size[8][2] = {{0, 0}, {800, 480}, {1280, 720}, {1920, 1080}, {2560, 1440}, {3840, 2160}, {720, 1280}, {1080, 1920}}; int r = num(g.s, 1), c = num(g.s, 10, 3); Screen q; q.index = at++; if (c != 3 || r < 1 || r > 7 || r == 4 || r == 5) continue; q.w = size[r][0]; q.h = size[r][1]; q.fps = num(g.s, 2) == 2 ? 60 : 30;
                    int vw = q.w - std::min<int>(num(g.s, 3), q.w / 2), vh = q.h - std::min<int>(num(g.s, 4), q.h / 2); double k = std::min(vw / (double)W, vh / (double)H); q.inw = (int)(W * k) & ~1; q.inh = (int)(H * k) & ~1; q.left = (q.w - q.inw) / 2 & ~1; q.top = (q.h - q.inh) / 2 & ~1; could.push_back(q); } if (!could.empty()) video = ch; } }
        uint32_t h = 2166136261u; for (u8 c : id + name) h = (h ^ c) * 16777619u; say("car %08x %.60s", h, name.c_str()); note("the car offers %zu picture sizes, touch %dx%d", could.size(), tw, th); if (video < 0) { end("This car offers no picture size that works here"); return; } if (sensor >= 0) open(sensor); if (touch >= 0) open(touch); open(video);
    }
    void control(int id, const string& b) {
        switch (id) {
            case 1: tell(0, 2, b.substr(0, 4) + big(0, 2), false, true); say("meet"); break; // the version: the car's own is fine
            case 3: { string o; { Lock l(sealing); BIO_write(from, b.data(), b.size()); int r = SSL_do_handshake(ssl); int e = r == 1 ? 0 : SSL_get_error(ssl, r); o = pending(); if (e && e != 2) { char t[160]; ERR_error_string_n(ERR_get_error(), t, sizeof t); note("handshake: %s", t); end("The car and the phone could not agree on encryption"); } } if (!o.empty()) tell(0, 3, o, false, true); break; }
            case 4: { int st = (int)num(b, 1); if (st) { say("refused %d", st); note("the car refused the phone, status %d", st); end(st == -3 || st == -2 ? "This car only accepts phones with a certificate from Google" : "The car refused the phone"); break; } sealed = true; tell(0, 5, with(4, "Astrid") + with(5, "Astrid")); break; }
            case 6: if (!met) { met = true; services(b); } break;
            case 0xb: tell(0, 0xc, with(1, num(b, 1))); break;
            case 0xf: tell(0, 0x10, ""); end("The car ended it"); break;
            case 0x10: end("Stopped"); break; }
    }
    void hear(int ch, bool ctl, int id, const string& b) {
        if (ch == 0) return control(id, b);
        if (ctl) { if (id == 8) { if ((int)num(b, 1)) { note("channel %d refused", ch); if (ch == video) end("The car keeps its screen to itself"); return; } if (ch == video) tell(ch, 0x8000, with(1, 3)); else if (ch == touch) { string k; for (int c : keys) put(k, c); tell(ch, 0x8002, with(1, k)); } else if (ch == sensor) for (int k : senses) tell(ch, 0x8001, with(1, k) + with(2, 0)); } return; }
        if (ch == video) switch (id) {
            case 0x8003: { room = std::max<int>(1, num(b, 2, 1)); if (num(b, 1) != 2) break; auto want = list(b, 3); auto good = [&](const Screen& q) { if (want.empty()) return true; for (int w : want) if (w == q.index) return true; return false; }; for (auto& q : could) if (good(q) && (s.index < 0 || (q.w == W && s.w != W))) s = q; if (s.index < 0) { s = could[0]; } note("picture %dx%d, %d ahead", s.w, s.h, room.load()); asked = now(); break; }
            case 0x8004: { int n = list(b, 3).size(); room += n ? n : std::max<int>(1, num(b, 2, 1)); break; }
            case 0x8008: asked = 0; show(num(b, 1, 1) == 1 || num(b, 1) == 3); break; }
        if (ch == touch && id == 0x8001) for (auto& f : fields(b)) {
            if (f.n == 3) { auto p = text(f.s, 1); for (auto& g : fields(f.s)) if (g.n == 1) { p = g.s; break; } int a = num(f.s, 3); if (a > 2 || s.w == 0) continue; double x = num(p, 1) * (tw ? s.w / (double)tw : 1), y = num(p, 2) * (th ? s.h / (double)th : 1); say("touch %d %d %d", a, (int)((x - s.left) * W / s.inw), (int)((y - s.top) * H / s.inh)); }
            if (f.n == 4) for (auto& g : fields(f.s)) if (g.n == 1 && num(g.s, 2)) say("key %d", (int)num(g.s, 1));
            if (f.n == 6) for (auto& g : fields(f.s)) if (g.n == 1) say("turn %d", (int)num(g.s, 2)); }
        if (ch == sensor && id == 0x8003) for (auto& f : fields(b)) { if (f.n == 13) say("driving %d", (int)num(f.s, 1)); if (f.n == 10) say("night %d", (int)num(f.s, 1)); }
    }
    /// Reads until the car is gone.
    void run() {
        string b; std::vector<char> r(16384); while (alive) {
            while (b.size() >= 4) { int ch = (u8)b[0], fl = (u8)b[1]; size_t n = (u8)b[2] << 8 | (u8)b[3], head = (fl & 3) == 1 ? 8 : 4; if (b.size() < head + n) break; string p = b.substr(head, n); b.erase(0, head + n);
                if (fl & 8) { Lock l(sealing); BIO_write(from, p.data(), p.size()); p.clear(); char t[4096]; int k; while ((k = SSL_read(ssl, t, sizeof t)) > 0) p.append(t, k); } else if (sealed && !(ch == 0 && p.size() > 2 && p[1] == 6 && !met)) continue; // some cars send their list of services in the clear; nothing else is taken unsealed once it is on
                string& m = parts[ch]; if (fl & 1) m.clear(); m += p; if (m.size() > 4 << 20) { end("The car sent something that makes no sense"); break; } if (fl & 2) { string w; w.swap(m); if (w.size() >= 2) hear(ch, fl & 4, (u8)w[0] << 8 | (u8)w[1], w.substr(2)); } if (!alive) break; }
            if (!alive) break; if (!usb) { pollfd q{in, POLLIN, 0}; if (poll(&q, 1, 500) == 0) { late(); continue; } } ssize_t k = read(in, r.data(), r.size()); if (k < 0 && (errno == EINTR || errno == EAGAIN)) continue; if (k <= 0) { end("The car went away"); break; } b.append(r.data(), k); late(); }
        shown = false;
    }
    void late() { if (asked && now() - asked > 1) { asked = 0; tell(video, 0x8007, with(2, 1) + with(3, 0)); } } // the car has not said that Astrid may use the screen: ask
};
static std::mutex which; static Car* car = nullptr; // the one that is connected

// ---- pictures
/// Asks for the faster clock while a picture is made; without it the processor idles along and each takes twice as long.
static void hurry() {
#ifdef __linux__
    uint32_t a[14] = {56, 0, 0x39, 0, 0, 0, 0, 0, 0, 0, 0, 0, 640, 1024}; syscall(274, 0, a, 0);
#endif
}
struct Film {
    ISVCEncoder* e = nullptr; int w = 0, h = 0; std::vector<u8> yuv, rgb; std::vector<int> xs, xf; ~Film() { shut(); } void shut() { if (e) { e->Uninitialize(); WelsDestroySVCEncoder(e); e = nullptr; } }
    bool begin(const Screen& s) {
        shut(); if (WelsCreateSVCEncoder(&e) || !e) return false; w = s.w; h = s.h; SEncParamExt p; e->GetDefaultParams(&p); p.iUsageType = CAMERA_VIDEO_REAL_TIME; /* a third of the time of the setting for screens; more threads do not help. Measured on the phone: 9 ms a picture */ p.iPicWidth = w; p.iPicHeight = h; p.fMaxFrameRate = 30; p.iTargetBitrate = w > 800 ? 8000000 : 4000000; p.iMaxBitrate = UNSPECIFIED_BIT_RATE; p.iRCMode = RC_OFF_MODE; /* the same fine quality throughout: a cable has room, and specks show on black */ p.iSpatialLayerNum = p.iTemporalLayerNum = 1; p.bEnableFrameSkip = false; p.uiIntraPeriod = 0; p.iEntropyCodingModeFlag = 0; p.iComplexityMode = LOW_COMPLEXITY; p.eSpsPpsIdStrategy = CONSTANT_ID; p.iMultipleThreadIdc = 1; p.bEnableAdaptiveQuant = false; p.bEnableBackgroundDetection = false; p.bEnableSceneChangeDetect = false;
        auto& l = p.sSpatialLayers[0]; l.iVideoWidth = w; l.iVideoHeight = h; l.fFrameRate = 30; l.iSpatialBitrate = p.iTargetBitrate; l.iMaxSpatialBitrate = UNSPECIFIED_BIT_RATE; l.uiProfileIdc = PRO_BASELINE; l.iDLayerQp = 22; l.sSliceArgument.uiSliceMode = SM_SINGLE_SLICE; int quiet = WELS_LOG_QUIET; e->SetOption(ENCODER_OPTION_TRACE_LEVEL, &quiet); if (e->InitializeExt(&p)) return false; int f = videoFormatI420; e->SetOption(ENCODER_OPTION_DATAFORMAT, &f);
        yuv.assign(w * h * 3 / 2, 128); std::fill(yuv.begin(), yuv.begin() + w * h, 16); return true;
    }
    /// Blue, green, red, nothing: to brightness and two colours, made larger if the car's picture is.
    void lay(const u8* p, const Screen& s) {
        if (s.inw != W || s.inh != H) { rgb.resize(s.inw * s.inh * 4); if ((int)xs.size() != s.inw) { xs.resize(s.inw); xf.resize(s.inw); for (int x = 0; x < s.inw; x++) { double v = std::max(0.0, (x + .5) * W / s.inw - .5); xs[x] = std::min((int)v, W - 2) * 4; xf[x] = std::min(256, (int)((v - xs[x] / 4) * 256)); } }
            for (int y = 0; y < s.inh; y++) { double v = std::max(0.0, (y + .5) * H / s.inh - .5); int a = std::min((int)v, H - 2), f = std::min(256, (int)((v - a) * 256)); const u8 *r = p + a * W * 4, *q = r + W * 4; u8* o = &rgb[y * s.inw * 4]; for (int x = 0; x < s.inw; x++, o += 4) { int i = xs[x], g = xf[x]; for (int c = 0; c < 3; c++) { int t = r[i + c] * (256 - g) + r[i + 4 + c] * g, u = q[i + c] * (256 - g) + q[i + 4 + c] * g; o[c] = (t * (256 - f) + u * f) >> 16; } } } p = rgb.data(); }
        u8 *Y = &yuv[s.top * w + s.left], *U = &yuv[w * h + s.top / 2 * (w / 2) + s.left / 2], *V = U + w * h / 4; const int n = s.inw * 4;
        for (int y = 0; y < s.inh; y++, Y += w, p += n) for (int x = 0; x < s.inw; x++) Y[x] = (66 * p[x * 4 + 2] + 129 * p[x * 4 + 1] + 25 * p[x * 4] + 4224) >> 8;
        p -= (size_t)n * s.inh; for (int y = 0; y < s.inh / 2; y++, U += w / 2, V += w / 2, p += n * 2) for (int x = 0; x < s.inw / 2; x++) { const u8 *a = p + x * 8, *b = a + n; int B = a[0] + a[4] + b[0] + b[4], G = a[1] + a[5] + b[1] + b[5], R = a[2] + a[6] + b[2] + b[6]; U[x] = (112 * B - 74 * G - 38 * R + 131584) >> 10; V[x] = (112 * R - 94 * G - 18 * B + 131584) >> 10; }
    }
    /// The picture as the car wants it: first how to read it, on its own, then the picture.
    bool make(double t, string& how, string& pic) {
        SSourcePicture q{}; q.iColorFormat = videoFormatI420; q.iPicWidth = w; q.iPicHeight = h; q.iStride[0] = w; q.iStride[1] = q.iStride[2] = w / 2; q.pData[0] = yuv.data(); q.pData[1] = q.pData[0] + w * h; q.pData[2] = q.pData[1] + w * h / 4; q.uiTimeStamp = (long long)(t * 1000); SFrameBSInfo o{}; if (e->EncodeFrame(&q, &o)) return false;
        for (int i = 0; i < o.iLayerNum; i++) { auto& l = o.sLayerInfo[i]; const u8* b = l.pBsBuf; for (int k = 0; k < l.iNalCount; k++) { int n = l.pNalLengthInByte[k]; int kind = b[b[2] == 1 ? 3 : 4] & 31; (kind == 7 || kind == 8 ? how : pic).append((const char*)b, n); b += n; } } return true;
    }
};
static bool take(std::vector<u8>& p) { size_t n = 0; while (n < p.size()) { ssize_t k = recv(0, p.data() + n, p.size() - n, 0); if (k < 0 && errno == EINTR) continue; if (k <= 0) return false; n += k; } return true; }
/// Asks for a picture, waits until there is one, and sends it, for as long as this program runs.
static void pictures() {
    std::vector<u8> p(W * H * 4); Film film; hurry(); int in = 0; bool asked = false; double t0 = 0, busy = 0; int n = 0;
    while (!over) {
        bool go = false; Screen s; int se = 0; { Lock l(which); if (car && car->shown && car->room > 0) { go = true; s = car->s; se = car->session; } } if (go && !asked) { say("next"); asked = true; }
        pollfd q{0, POLLIN, 0}; int r = poll(&q, 1, go ? 100 : 20); if (r > 0) { if (!take(p)) break; asked = false; if (!go) { in = 0; continue; } } else continue;
        double a = now(); if (se != in) { if (!film.begin(s)) { note("the encoder does not start"); break; } in = se; t0 = a; } film.lay(p.data(), s); string how, pic; if (!film.make(a - t0, how, pic) || pic.empty()) continue; busy += now() - a; if (++n % 300 == 0) { note("300 pictures, %.1f ms each", busy / .3 / 1000); busy = 0; }
        Lock l(which); if (!car || !car->shown || car->session != se) continue; if (!how.empty()) car->tell(car->video, 1, how); car->room--; car->tell(car->video, 0, big((uint64_t)(a * 1e6), 8) + pic);
    }
    over = true; leave();
}

// ---- the ways to a car
static void drive(int in, int out, bool usb, SSL_CTX* c) { Car k(in, out, usb, c); { Lock l(which); car = &k; } k.run(); { Lock l(which); car = nullptr; } say("gone %s", k.why.c_str()); note("%s", k.why.c_str()); }
static int tcp(int port, SSL_CTX* c) {
    int l = socket(AF_INET, SOCK_STREAM, 0), one = 1; setsockopt(l, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one); sockaddr_in a{}; a.sin_family = AF_INET; a.sin_port = htons(port); a.sin_addr.s_addr = htonl(INADDR_LOOPBACK); if (bind(l, (sockaddr*)&a, sizeof a) || listen(l, 1)) { perror("vela-car"); return 1; }
    say("wait"); while (!over) { int f = accept(l, nullptr, nullptr); if (f < 0) continue; setsockopt(f, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one); drive(f, f, false, c); close(f); if (!over) say("wait"); } return 0;
}
#ifdef __linux__
#define G "/sys/kernel/config/usb_gadget/vela/"
static const char* DEV = "/dev/usb-ffs/car"; static std::mutex port; static bool turned = false, plugged = false; static int ep0 = -1;
static bool set(const char* f, const string& v) { int d = open(f, O_WRONLY | O_TRUNC); if (d < 0) return false; bool ok = write(d, v.data(), v.size()) == (ssize_t)v.size(); close(d); return ok; }
static string udc() { string n; if (FILE* p = popen("ls /sys/class/udc", "r")) { char b[80] = ""; if (fgets(b, sizeof b, p)) n = b; pclose(p); } while (!n.empty() && n.back() == '\n') n.pop_back(); return n; }
/// What the phone is on its USB port: 0 as always, 1 as always and ready for a car, 2 only an accessory. The cable is let go of for a moment, as if it was pulled.
static bool become(int what) {
    Lock l(port); static const string u = udc(); set(G "UDC", "\n"); for (const char* f : {"acm.usb1", "acm.usb0", "ncm.usb0", "ffs.car"}) unlink((string(G "configs/c.1/") + f).c_str());
    set(G "idProduct", what == 2 ? "0x2d00" : "0x4ee3"); bool ok = true; auto add = [&](string f) { ok &= !symlink((G "functions/" + f).c_str(), (G "configs/c.1/" + f).c_str()); }; if (what < 2) { add("acm.usb1"); add("acm.usb0"); add("ncm.usb0"); } if (what > 0) add("ffs.car");
    turned = what == 2; usleep(200000); ok &= set(G "UDC", u); note("the port is %s%s", what == 2 ? "an accessory" : what ? "ready for a car" : "as it was", ok ? "" : ", with an error"); return ok;
}
#pragma pack(push, 1)
struct Sides { usb_interface_descriptor i; usb_endpoint_descriptor_no_audio in, out; };
struct Shape { usb_functionfs_descs_head_v2 h; __le32 fs, hs; Sides f, s; };
struct Words { usb_functionfs_strings_head h; __le16 lang; char t[27]; };
#pragma pack(pop)
static bool shape() {
    auto sides = [](int most) { Sides s{}; s.i = {sizeof s.i, USB_DT_INTERFACE, 0, 0, 2, 0xFF, 0xFF, 0, 1}; s.in = {sizeof s.in, USB_DT_ENDPOINT, 1 | USB_DIR_IN, USB_ENDPOINT_XFER_BULK, (__le16)most, 0}; s.out = {sizeof s.out, USB_DT_ENDPOINT, 2 | USB_DIR_OUT, USB_ENDPOINT_XFER_BULK, (__le16)most, 0}; return s; };
    Shape d{}; d.h.magic = FUNCTIONFS_DESCRIPTORS_MAGIC_V2; d.h.length = sizeof d; d.h.flags = FUNCTIONFS_HAS_FS_DESC | FUNCTIONFS_HAS_HS_DESC | FUNCTIONFS_ALL_CTRL_RECIP; d.fs = d.hs = 3; d.f = sides(64); d.s = sides(512); if (write(ep0, &d, sizeof d) != sizeof d) return false;
    Words w{}; w.h.magic = FUNCTIONFS_STRINGS_MAGIC; w.h.length = sizeof w; w.h.str_count = w.h.lang_count = 1; w.lang = 0x409; memcpy(w.t, "Android Accessory Interface", 27); static_assert(sizeof("Android Accessory Interface") == 28, ""); string b((char*)&w, sizeof w); b += '\0'; ((usb_functionfs_strings_head*)b.data())->length = b.size(); return write(ep0, b.data(), b.size()) == (ssize_t)b.size();
}
static void leave() { static std::once_flag once; std::call_once(once, [] { if (ep0 >= 0) { become(0); close(ep0); umount2(DEV, MNT_DETACH); rmdir(G "functions/ffs.car"); } _exit(0); }); }
/// The car asks which kind of accessory port this is (51), says who it is (52) and asks for the change (53). Then the phone comes back as an accessory and the talk begins.
static int usb(SSL_CTX* c) {
    mkdir("/dev/usb-ffs", 0755); mkdir(DEV, 0755); umount2(DEV, MNT_DETACH); unlink(G "configs/c.1/ffs.car"); mkdir(G "functions/ffs.car", 0755); if (mount("car", DEV, "functionfs", 0, nullptr)) { perror("vela-car: functionfs"); return 1; } string d = DEV; ep0 = open((d + "/ep0").c_str(), O_RDWR | O_CLOEXEC); if (ep0 < 0 || !shape()) { perror("vela-car: ep0"); leave(); } if (!become(1)) { say("gone The USB port cannot be used"); leave(); }
    say("wait"); string maker; std::thread talk; std::atomic<bool> talking{false}; double turned_at = 0; bool back = false;
    while (!over) {
        if (turned && ((back && !talking) || (!plugged && now() - turned_at > 12))) { back = false; if (talk.joinable()) talk.join(); become(1); say("wait"); }
        pollfd q{ep0, POLLIN, 0}; if (poll(&q, 1, 300) <= 0) continue; usb_functionfs_event e[4]; ssize_t n = read(ep0, e, sizeof e); if (n < 0) { if (errno == EINTR || errno == EAGAIN) continue; note("ep0: %s", strerror(errno)); usleep(200000); continue; }
        for (int i = 0; i < n / (ssize_t)sizeof e[0]; i++) switch (e[i].type) {
            case FUNCTIONFS_ENABLE: plugged = true; if (turned && !talking) { if (talk.joinable()) talk.join(); talking = true; talk = std::thread([&, c] { string d = DEV; int out = open((d + "/ep1").c_str(), O_RDWR), in = open((d + "/ep2").c_str(), O_RDWR); if (in >= 0 && out >= 0) drive(in, out, true, c); close(in); close(out); back = true; talking = false; }); } break;
            case FUNCTIONFS_DISABLE: case FUNCTIONFS_UNBIND: if (plugged && turned && now() - turned_at > 1) { back = true; Lock l(which); if (car) car->end("The cable was pulled"); } plugged = false; break;
            case FUNCTIONFS_SETUP: { auto& s = e[i].u.setup; bool toward = s.bRequestType & USB_DIR_IN; char b[256] = {}; if ((s.bRequestType & USB_TYPE_MASK) == USB_TYPE_VENDOR && s.bRequest == 51 && toward) { __le16 v = 2; (void)!write(ep0, &v, std::min<size_t>(2, s.wLength)); }
                else if ((s.bRequestType & USB_TYPE_MASK) == USB_TYPE_VENDOR && s.bRequest == 52 && !toward) { ssize_t k = read(ep0, b, std::min<size_t>(sizeof b - 1, s.wLength)); if (k > 0 && s.wIndex == 0) maker = b; if (k > 0) note("the car says %d: %s", s.wIndex, b); }
                else if ((s.bRequestType & USB_TYPE_MASK) == USB_TYPE_VENDOR && s.bRequest == 53 && !toward) { (void)!read(ep0, b, 0); if (maker == "Android") { usleep(50000); turned_at = now(); plugged = back = false; become(2); } else note("an accessory that is not a car: %s", maker.c_str()); }
                else if (toward) (void)!read(ep0, b, 0); else (void)!write(ep0, b, 0); } } // the wrong way round is how to say no
    }
    leave(); return 0;
}
#else
static void leave() { _exit(0); }
static int usb(SSL_CTX*) { fprintf(stderr, "only on the phone\n"); return 1; }
#endif
static int speed() { hurry(); for (int i : {1, 2}) { Screen s; s.w = i == 1 ? 800 : 1280; s.h = i == 1 ? 480 : 720; s.inw = i == 1 ? 800 : 1200; s.inh = i == 1 ? 480 : 720; s.left = (s.w - s.inw) / 2; Film f; if (!f.begin(s)) return 1; std::vector<u8> p(W * H * 4); size_t bytes = 0; double lay = 0, enc = 0; const int N = 150;
        for (int n = 0; n < N; n++) { for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) { int g = ((x + n * 3) % 97 < 3 || (y * 2 + x + n * 2) % 151 < 4) ? 120 : 10; u8* q = &p[(y * W + x) * 4]; q[0] = g + 14; q[1] = g + 4; q[2] = g; } double a = now(); f.lay(p.data(), s); double b = now(); string h, k; if (!f.make(n / 30., h, k)) return 1; enc += now() - b; lay += b - a; bytes += k.size(); }
        printf("%dx%d: %.1f ms to turn the colours, %.1f ms to encode, %.0f KB a picture\n", s.w, s.h, lay / N * 1000, enc / N * 1000, bytes / 1024. / N); } return 0; }
int main(int n, char** a) {
    signal(SIGPIPE, SIG_IGN); for (int s : {SIGTERM, SIGINT, SIGHUP}) signal(s, [](int) { over = true; }); string how = n > 1 ? a[1] : ""; if (how == "speed") return speed(); SSL_CTX* c = identity(); if (!c) { say("gone The phone's certificate could not be made"); note("no certificate"); return 1; }
    std::thread(pictures).detach(); if (how == "usb") return usb(c); if (how == "tcp" && n > 2) return tcp(atoi(a[2]), c); fprintf(stderr, "usage: vela-car usb | tcp <port> | speed\n"); return 2;
}
