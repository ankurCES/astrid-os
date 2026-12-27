// The mesh: Meshtastic's LongFast channel and messages to single nodes. How its packets are built was learned from its public documentation and source; none of its code is used.
// Nothing is sent until its owner writes the first message (`active`). After that it introduces itself every three hours and confirms what is written to it, as every node does. It passes nothing on for others.
#pragma once
#include <openssl/evp.h>
#include <openssl/rand.h>
#include <array>
#include <deque>
#include <functional>
#include <map>
typedef std::array<u8, 32> Key; const uint32_t EVERYONE = 0xffffffff; const u8 LONGFAST = 8; // the channel's mark in a packet: its name and key folded into one byte
enum { P_TEXT = 1, P_PLACE = 3, P_WHO = 4, P_ANSWER = 5 }; enum State : u8 { WAITS, SENT, PASSED, GOT, LOST, NOKEY }; const int HOPS = 3, TRIES = 3; const size_t LETTERS = 200;

// ---- ciphers, all from OpenSSL
inline Key public_of(const Key &k) { Key o{}; size_t n = 32; if (EVP_PKEY *p = EVP_PKEY_new_raw_private_key(EVP_PKEY_X25519, 0, k.data(), 32)) { EVP_PKEY_get_raw_public_key(p, o.data(), &n); EVP_PKEY_free(p); } return o; }
/// The key that only these two nodes can work out. False for a public key that is none.
inline bool between(const Key &mine, const Key &theirs, Key &o) {
  EVP_PKEY *a = EVP_PKEY_new_raw_private_key(EVP_PKEY_X25519, 0, mine.data(), 32), *b = EVP_PKEY_new_raw_public_key(EVP_PKEY_X25519, 0, theirs.data(), 32); EVP_PKEY_CTX *c = a ? EVP_PKEY_CTX_new(a, 0) : 0; Key s; size_t n = 32; unsigned m = 32;
  bool ok = b && c && EVP_PKEY_derive_init(c) > 0 && EVP_PKEY_derive_set_peer(c, b) > 0 && EVP_PKEY_derive(c, s.data(), &n) > 0 && EVP_Digest(s.data(), 32, o.data(), &m, EVP_sha256(), 0); EVP_PKEY_CTX_free(c); EVP_PKEY_free(a); EVP_PKEY_free(b); return ok;
}
inline std::array<u8, 16> nonce(uint32_t from, uint32_t id, uint32_t extra = 0) { std::array<u8, 16> o{}; memcpy(&o[0], &id, 4); memcpy(&o[4], &extra, 4); memcpy(&o[8], &from, 4); return o; }
/// The public channel, there and back. Its key is printed in Meshtastic's own source: everyone can read what is said there.
inline string channel(const u8 *b, size_t n, uint32_t from, uint32_t id) { static const u8 KEY[16] = {0xd4, 0xf1, 0xbb, 0x3a, 0x20, 0x29, 0x07, 0x59, 0xf0, 0xbc, 0xff, 0xab, 0xcf, 0x4e, 0x69, 0x01}; string o(n, 0); int l = 0; EVP_CIPHER_CTX *c = EVP_CIPHER_CTX_new(); EVP_EncryptInit_ex(c, EVP_aes_128_ctr(), 0, KEY, nonce(from, id).data()); EVP_EncryptUpdate(c, (u8 *)&o[0], &l, b, n); EVP_CIPHER_CTX_free(c); return o; }
/// For one node only: sealed, so that nobody else can read or change it. Behind the text stand 8 bytes of seal and 4 that make each packet different.
inline string seal(const string &s, const Key &k, uint32_t from, uint32_t id, uint32_t extra) { string o(s.size() + 12, 0); int l = 0; EVP_CIPHER_CTX *c = EVP_CIPHER_CTX_new(); bool ok = EVP_EncryptInit_ex(c, EVP_aes_256_ccm(), 0, 0, 0) && EVP_CIPHER_CTX_ctrl(c, EVP_CTRL_CCM_SET_IVLEN, 13, 0) > 0 && EVP_CIPHER_CTX_ctrl(c, EVP_CTRL_CCM_SET_TAG, 8, 0) > 0 && EVP_EncryptInit_ex(c, 0, 0, k.data(), nonce(from, id, extra).data()) && EVP_EncryptUpdate(c, (u8 *)&o[0], &l, (const u8 *)s.data(), s.size()) && EVP_CIPHER_CTX_ctrl(c, EVP_CTRL_CCM_GET_TAG, 8, &o[s.size()]) > 0; EVP_CIPHER_CTX_free(c); memcpy(&o[s.size() + 8], &extra, 4); return ok ? o : ""; }
inline bool unseal(const u8 *b, size_t n, const Key &k, uint32_t from, uint32_t id, string &o) { if (n <= 12) return false; n -= 12; u8 tag[8]; uint32_t extra; memcpy(tag, b + n, 8); memcpy(&extra, b + n + 8, 4); o.assign(n, 0); int l = 0; EVP_CIPHER_CTX *c = EVP_CIPHER_CTX_new(); bool ok = EVP_DecryptInit_ex(c, EVP_aes_256_ccm(), 0, 0, 0) && EVP_CIPHER_CTX_ctrl(c, EVP_CTRL_CCM_SET_IVLEN, 13, 0) > 0 && EVP_CIPHER_CTX_ctrl(c, EVP_CTRL_CCM_SET_TAG, 8, tag) > 0 && EVP_DecryptInit_ex(c, 0, 0, k.data(), nonce(from, id, extra).data()) && EVP_DecryptUpdate(c, (u8 *)&o[0], &l, b, n) > 0; EVP_CIPHER_CTX_free(c); return ok; }

// ---- what is in a packet: numbered fields (protobuf)
inline void number_(string &o, uint32_t v) { for (; v > 127; v >>= 7) o += (char)(v | 128); o += (char)v; } inline void add(string &o, int id, uint32_t v) { number_(o, id << 3); number_(o, v); } inline void add(string &o, int id, const string &s) { number_(o, id << 3 | 2); number_(o, s.size()); o += s; } inline void add4(string &o, int id, uint32_t v) { number_(o, id << 3 | 5); o.append((const char *)&v, 4); }
/// Hands over each field: its number, its value, or where its bytes are. False when this is no such message.
inline bool fields(const u8 *b, size_t n, const std::function<void(int, uint32_t, const u8 *, size_t)> &f) {
  const u8 *e = b + n; auto var = [&](uint32_t &v) { v = 0; for (int s = 0; b < e && s < 70; s += 7) { u8 c = *b++; if (s < 32) v |= (uint32_t)(c & 127) << s; if (c < 128) return true; } return false; };
  while (b < e) { uint32_t k, v = 0; if (!var(k) || !(k >> 3)) return false; switch (k & 7) { case 0: if (!var(v)) return false; f(k >> 3, v, b, 0); break; case 1: if (e - b < 8) return false; b += 8; break; case 2: if (!var(v) || v > (size_t)(e - b)) return false; f(k >> 3, v, b, v); b += v; break; case 5: if (e - b < 4) return false; f(k >> 3, le32(b), b, 4); b += 4; break; default: return false; } } return true;
}
struct Said { uint32_t port = 0, about = 0; bool answer = false; string what; }; // `about`: the packet this one answers; `answer`: whether it asks for one
inline string wrap(const Said &s) { string o; add(o, 1, s.port); add(o, 2, s.what); if (s.answer) add(o, 3, 1u); if (s.about) add4(o, 6, s.about); add(o, 9, 0u); return o; } // 9: please do not carry this to the internet
inline bool unwrap(const string &p, Said &s) { return fields((const u8 *)p.data(), p.size(), [&](int id, uint32_t v, const u8 *b, size_t n) { if (id == 1) s.port = v; else if (id == 2) s.what.assign((const char *)b, n); else if (id == 3) s.answer = v; else if (id == 6) s.about = v; else if (id == 9 && v & 2) s.answer = true; }) && s.port; }

// ---- the node this device is
struct Peer { string name; Key key{}; bool keyed = false; uint32_t seen = 0, told = 0; float lat = 0, lon = 0; bool placed = false; }; struct Note { uint32_t t, from, to, id; State state; string text; bool fresh = false; int tries = 0; uint32_t due = 0; };
struct Mesh {
  uint32_t me = 0, announced = 0, last = 0, understood = 0, confirmed = 0, confirmed_at = 0; double air = 0; Key key{}; string name_; bool active = false, changed = false; std::map<uint32_t, Peer> peers; vector<Note> notes; std::deque<string> out;
  static uint32_t soon(uint32_t t) { return t ? t : 1; } // 0 means never
  static uint32_t dice() { uint32_t v; do if (RAND_bytes((u8 *)&v, 4) != 1) abort(); while (v < 16 || v == EVERYONE); return v; }
  /// The number and key it keeps for good, made up by chance: neither says anything about the device.
  bool born(const string &file) { string s = slurp(file); if (s.size() == 36) { memcpy(&me, s.data(), 4); memcpy(key.data(), s.data() + 4, 32); return true; } if (RAND_bytes(key.data(), 32) != 1) return false; me = dice(); s.assign((const char *)&me, 4); s.append((const char *)key.data(), 32); return spit(file, s); }
  string own() const { return name_.size() ? name_ : say("Astrid %04X", me & 0xffff); } string name(uint32_t n) const { auto o = peers.find(n); return n == me ? "You" : n == EVERYONE ? "LongFast" : o != peers.end() && o->second.name.size() ? o->second.name : say("Node %04x", n & 0xffff); }
  int fresh() const { return std::count_if(notes.begin(), notes.end(), [](const Note &m) { return m.fresh; }); } static uint32_t with(const Note &m, uint32_t me) { return m.to == EVERYONE || m.from == me ? m.to : m.from; }

  // what it sends
  string packet(uint32_t to, uint32_t id, bool ack, u8 mark, const string &body) const { string o(16, 0); memcpy(&o[0], &to, 4); memcpy(&o[4], &me, 4); memcpy(&o[8], &id, 4); o[12] = HOPS | ack << 3 | HOPS << 5; o[13] = mark; o[15] = me & 255; return o + body; }
  string open_(uint32_t to, uint32_t id, bool ack, const Said &s) const { string w = wrap(s); return packet(to, id, ack, LONGFAST, channel((const u8 *)w.data(), w.size(), me, id)); }
  string who(uint32_t to, bool answer, uint32_t about = 0) const { string u; Key k = public_of(key); add(u, 1, say("!%08x", me)); add(u, 2, own()); add(u, 3, say("%04X", me & 0xffff)); add(u, 5, 255u); add(u, 7, 1u); add(u, 8, string((const char *)k.data(), 32)); add(u, 9, 0u); return open_(to, dice(), false, {P_WHO, about, answer, u}); } // 7: a node that passes nothing on; 9: it can be written to
  void write(uint32_t to, const string &text, uint32_t t, uint32_t now) { notes.push_back({t, me, to, dice(), WAITS, text, false, 0, soon(now)}); if (notes.size() > 500) notes.erase(notes.begin()); changed = active = true; }
  /// The next packet that is due, or nothing. Never more than a tenth of the time on air, the strictest rule in Europe; writing by hand stays far below it.
  string next(uint32_t now, uint32_t t) {
    air = std::max(0., air - (now - last) * .1); last = now; if (!active || air > 60000) return ""; if (out.size()) { string o = out.front(); out.pop_front(); return o; } if (t - announced > 10800) { announced = t; for (auto &m : notes) if (m.due) m.due = soon(now + 3000); return who(EVERYONE, false); } // the others repeat it first
    for (auto &m : notes) { if (m.from != me || !m.due || (int32_t)(now - m.due) < 0) continue; bool all = m.to == EVERYONE; Peer *p = all ? nullptr : &peers[m.to]; changed = true; if (m.tries >= TRIES) { m.due = 0; if (!all) m.state = p->keyed ? LOST : NOKEY; continue; } uint32_t later = now + 10000 + dice() % 4000;
      if (p && (!p->keyed || !p->told)) { p->told = soon(now); if (!p->keyed) m.tries++; m.due = soon(p->keyed ? now + 3000 : later); return who(m.to, !p->keyed); } // they need this node's key, and it theirs
      m.tries++; m.due = soon(later); m.state = std::max(m.state, SENT); if (all) return open_(EVERYONE, m.id, true, {P_TEXT, 0, false, m.text}); Key k; string s; if (between(key, p->key, k)) s = seal(wrap({P_TEXT, 0, false, m.text}), k, me, m.id, dice()); if (s.empty()) { m.due = 0; m.state = LOST; continue; } return packet(m.to, m.id, true, 0, s); }
    return "";
  }

  // what it hears. True when someone wrote: to everyone on LongFast, or to this node. Messages between others are not kept
  bool hear(const u8 *b, size_t n, uint32_t now, uint32_t t) {
    Packet h; if (!header(b, n, h)) return false; uint32_t to = le32(b); bool mine = to == me; if (h.from == me) { for (auto &m : notes) if (m.from == me && m.id == h.id && m.state < PASSED) { m.state = PASSED; if (m.to == EVERYONE) m.due = 0; changed = true; } return false; }
    auto greet = [&](Peer &p, bool answer, uint32_t about) { if (!active || (p.told && now - p.told < 30000)) return; p.told = soon(now); out.push_back(who(h.from, answer, about)); };
    auto o = peers.find(h.from); Key k; string plain; Said s; bool sealed = mine && b[13] == 0 && o != peers.end() && o->second.keyed && between(key, o->second.key, k) && unseal(b + 16, n - 16, k, h.from, h.id, plain); if (mine && b[13] == 0 && !sealed) { greet(peers[h.from], true, 0); return false; } if (!sealed) { if (b[13] != LONGFAST) return false; plain = channel(b + 16, n - 16, h.from, h.id); } if (!unwrap(plain, s)) return false; understood++;
    Peer &p = peers[h.from]; p.seen = t; const u8 *w = (const u8 *)s.what.data(); size_t l = s.what.size(); if (mine && b[12] & 8 && s.port != P_ANSWER && active && (sealed || s.port != P_TEXT) && !(confirmed == h.id && now - confirmed_at < 4000)) { confirmed = h.id; confirmed_at = now; /* once, though it may come by several ways */ string e; add(e, 3, 0u); out.push_back(open_(h.from, dice(), false, {P_ANSWER, h.id, false, e})); }
    if (s.port == P_WHO) { string called; Key theirs{}; bool has = false; if (!fields(w, l, [&](int id, uint32_t, const u8 *a, size_t z) { if (id == 2) called = clean(a, z, 36); if (id == 8 && z == 32) { memcpy(theirs.data(), a, 32); has = true; } })) return false; if (p.keyed && (!has || theirs != p.key)) return false; // the first key counts: nobody can take over a name later
      if (called.size() && called != p.name) { p.name = called; changed = true; } if (has && !p.keyed) { p.key = theirs; p.keyed = changed = true; for (auto &m : notes) if (m.to == h.from && m.from == me && m.due) { m.due = soon(now); m.tries = 0; } } if (mine && s.answer) greet(p, false, h.id); }
    else if (s.port == P_PLACE) { int32_t la = 0, lo = 0; fields(w, l, [&](int id, uint32_t v, const u8 *, size_t z) { if (z == 4) { if (id == 1) la = v; if (id == 2) lo = v; } }); if ((la || lo) && abs(la / 10000000) <= 90 && abs(lo / 10000000) <= 180) { p.lat = la / 1e7; p.lon = lo / 1e7; p.placed = true; } }
    else if (s.port == P_ANSWER && mine) { uint32_t wrong = 0; bool is = false; if (!fields(w, l, [&](int id, uint32_t v, const u8 *, size_t) { if (id == 3) { wrong = v; is = true; } }) || !is) return false; for (auto &m : notes) if (m.from == me && m.to == h.from && m.id == s.about && m.state != GOT) { changed = true; if (!wrong) { m.state = GOT; m.due = 0; } else if (wrong == 35 || wrong == 39) { p.told = 0; if (m.due) m.due = soon(now); } else { m.state = LOST; m.due = 0; } } } // 35, 39: it does not have this node's key yet
    else if (s.port == P_TEXT && ((to == EVERYONE && b[13] == LONGFAST) || mine)) { if (mine && !sealed) { greet(p, true, 0); return false; } /* not sealed: anyone could have written it under that name */ for (auto &m : notes) if (m.from == h.from && m.id == h.id) return false; for (char &x : s.what) if (x == '\n' || x == '\t') x = ' '; string c = clean((const u8 *)s.what.data(), l, 240); if (c.empty()) return false; notes.push_back({t, h.from, to, h.id, GOT, c, true}); if (notes.size() > 500) notes.erase(notes.begin()); return changed = true; }
    return false;
  }

  // the card: messages, and the names and keys of nodes. This folder is never synced and never leaves over the cable
  string keep_notes() const { string o; for (auto &m : notes) o += say("%u\t%08x\t%08x\t%08x\t%d\t%d\t", m.t, m.from, m.to, m.id, m.state, m.fresh) + m.text + "\n"; return o; }
  string keep_peers() { while (peers.size() > 500) { auto old = peers.begin(); for (auto i = peers.begin(); i != peers.end(); i++) if (i->second.seen < old->second.seen) old = i; peers.erase(old); } string o; for (auto &p : peers) { if (p.second.name.empty() && !p.second.keyed) continue; o += say("%08x\t%u\t", p.first, p.second.seen); if (p.second.keyed) for (u8 x : p.second.key) o += say("%02x", x); o += "\t" + p.second.name + "\n"; } return o; }
  void recall(const string &a, const string &b) {
    auto rows = [](const string &s, const std::function<void(const string &)> &f) { for (size_t i = 0, j; i < s.size(); i = j + 1) { j = std::min(s.find('\n', i), s.size()); f(s.substr(i, j - i)); } };
    rows(a, [&](const string &l) { Note m{}; int st, fr, k = 0; if (sscanf(l.c_str(), "%u\t%x\t%x\t%x\t%d\t%d\t%n", &m.t, &m.from, &m.to, &m.id, &st, &fr, &k) < 6 || !k || st < 0 || st > NOKEY) return; m.state = (State)st; m.fresh = fr; m.text = l.substr(k); if (m.from == me && m.state < GOT && (m.state == WAITS || m.to != EVERYONE)) m.state = LOST; notes.push_back(m); });
    rows(b, [&](const string &l) { uint32_t n, s; int k = 0; if (sscanf(l.c_str(), "%x\t%u\t%n", &n, &s, &k) < 2 || !k) return; Peer p; p.seen = s; size_t e = l.find('\t', k); if (e == string::npos) return; if (e - k == 64) { for (int i = 0; i < 32; i++) p.key[i] = strtoul(l.substr(k + i * 2, 2).c_str(), 0, 16); p.keyed = true; } p.name = l.substr(e + 1); peers[n] = p; });
  }
  void forget(uint32_t n) { notes.erase(std::remove_if(notes.begin(), notes.end(), [&](const Note &m) { return with(m, me) == n; }), notes.end()); if (n != EVERYONE) peers.erase(n); changed = true; }
};
/// Two nodes that only hear each other, without a radio.
inline const char *mesh_check() {
  #define NO(x) if (!(x)) return #x
  Mesh a, b; a.key.fill(7); b.key.fill(9); a.me = 0x1111abcd; b.me = 0x2222ef01; uint32_t now = 1000, t = 1800000000; auto pass = [&](Mesh &x, Mesh &y, int n = 1) { bool any = false; for (int i = 0; i < n; i++) { string f = x.next(now, t); any |= f.size() && y.hear((const u8 *)f.data(), f.size(), now, t); } return any; };
  { u8 x = 0; string zero(16, 0), k = channel((const u8 *)zero.data(), 16, 1, 2); for (char q : string("LongFast")) x ^= q; for (u8 q : {0xd4, 0xf1, 0xbb, 0x3a, 0x20, 0x29, 0x07, 0x59, 0xf0, 0xbc, 0xff, 0xab, 0xcf, 0x4e, 0x69, 0x01}) x ^= q; NO(x == LONGFAST && k != zero); }
  NO(a.next(now, t).empty() && b.next(now, t).empty()); b.active = true; b.announced = t; a.write(EVERYONE, "Good morning, caf\xc3\xa9", t, now); string f = a.next(now, t); NO(f.size() > 90 && (u8)f[13] == LONGFAST && (u8)f[12] == (3 | 3 << 5)); NO(!b.hear((const u8 *)f.data(), f.size(), now, t) && b.name(a.me) == "Astrid ABCD" && b.peers[a.me].keyed && b.peers[a.me].key == public_of(a.key));
  NO(a.next(now, t).empty()); f = a.next(now += 3000, t); NO(b.hear((const u8 *)f.data(), f.size(), now, t) && b.notes.back().text == "Good morning, caf\xc3\xa9" && b.notes.back().fresh && b.fresh() == 1); NO(!b.hear((const u8 *)f.data(), f.size(), now, t) && b.notes.size() == 1); f[12] = f[12] & ~7 | 2; a.hear((const u8 *)f.data(), f.size(), now, t); NO(a.notes[0].state == PASSED && !a.notes[0].due && a.next(now += 60000, t).empty());
  a.write(b.me, "Only for you", t, now); NO(!pass(a, b) && b.out.size() == 1); /* asks for the key first */ NO(!pass(b, a) && a.peers[b.me].keyed); f = a.next(now, t); NO(f.size() && !f[13] && f.find("Only") == string::npos); Mesh c; c.me = 5; c.peers[a.me] = b.peers[a.me]; c.active = true; c.announced = t; NO(!c.hear((const u8 *)f.data(), f.size(), now, t) && c.notes.empty() && c.next(now, t).empty());
  string bad = f; bad[20] ^= 1; NO(!b.hear((const u8 *)bad.data(), bad.size(), now, t)); b.out.clear(); NO(b.hear((const u8 *)f.data(), f.size(), now, t) && b.notes.back().to == b.me && b.notes.back().text == "Only for you"); NO(!b.hear((const u8 *)f.data(), f.size(), now + 900, t) && b.out.size() == 1 && b.notes.size() == 2); NO(!pass(b, a) && a.notes[1].state == GOT && !a.notes[1].due);
  a.write(b.me, "Lost", t, now); for (int i = 0; i < 9; i++) { a.next(now, t); now += 15000; } NO(a.notes[2].state == LOST && a.next(now, t).empty()); a.write(77, "Nobody", t, now); for (int i = 0; i < 9; i++) { a.next(now, t); now += 15000; } NO(a.notes[3].state == NOKEY); Said s{P_TEXT, 0, false, "Not sealed"}; f = a.open_(b.me, 99, true, s); NO(!b.hear((const u8 *)f.data(), f.size(), now, t) && b.notes.size() == 2);
  Mesh d; d.me = a.me; d.recall(a.keep_notes(), a.keep_peers()); NO(d.notes.size() == 4 && d.notes[0].text == a.notes[0].text && d.notes[1].state == GOT && d.peers[b.me].key == public_of(b.key)); d.forget(b.me); NO(d.notes.size() == 2 && !d.peers.count(b.me)); f = a.who(EVERYONE, false); for (size_t i = 0; i <= f.size(); i++) b.hear((const u8 *)f.data(), i, now, t); u8 junk[255]; for (int i = 0; i < 20000; i++) { RAND_bytes(junk, 255); memcpy(junk + (i & 4), &b.me, 4); junk[13] = i & 1 ? 8 : 0; b.hear(junk, 16 + i % 239, now, t); } a.air = 61000; a.last = now; a.write(EVERYONE, "x", t, now); NO(a.next(now, t).empty() && a.next(now + 20000, t).size()); NO(wrap({P_TEXT, 0, false, string(LETTERS, 'x')}).size() + 16 + 12 < 255); return nullptr;
  #undef NO
}
