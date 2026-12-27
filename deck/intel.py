"""Works out where and when everything was, from times and positions alone, and shapes it into one world of metres: x east, y up, z south.
No model and no guessing beyond what is written here; the same data always gives the same world."""
import csv, glob, json, math, os, struct, zlib
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import town

R = 6371000.0; SMALL = bool(os.environ.get('DECK_SMALL'))  # on the CardputerZero, for its 512 MB of memory: only what the flat map needs (flat.py)
RAMP = [(0, 0x123B66), (.2, 0x2A6FB0), (.38, 0x5B62D0), (.52, 0x9A4FC0), (.64, 0xE0508C), (.76, 0xFF6A42), (.88, 0xFFA640), (1, 0xFFF0C4)]  # as on the phone
SAFE = {'Open': 0xFFB454, 'WEP': 0xF0686C, 'WPA': 0xF0686C, 'WPA2': 0x82A9F2, 'WPA3': 0x5FD3C9, 'Enterprise': 0xA9ABFF}
SOUNDS = {'Quiet': 0x5C6B8A, 'Traffic': 0xFF8A4C, 'Construction': 0xF6D743, 'Wind': 0xBFEDEA, 'Water': 0x3FA9FF, 'People': 0xFF7DB4, 'Nature': 0x6FDD8B, 'Music': 0xB48CFF, 'Trains': 0xC98F6B, 'Aircraft': 0xE8ECF5, 'Sirens': 0xFF5560, 'Machines': 0x8F96B8}
MOMENTS = {'talk': 0xD8B56A, 'place': 0xF2F2F3, 'photo': 0xF2F2F3, 'drive': 0x99A1B3, 'sound': 0xE0508C, 'mesh': 0x5FD08A, 'world': 0x8FB4DC, 'threat': 0xF0686C}
KINDS = [('light bulb', 0xF6E37E), ('tv screen projector', 0xF48FCB), ('sonos speaker headphone buds', 0xBE90FA), ('esp32 board meshtastic mesh', 0x62E08C), ('phone tablet watch', 0x79D5F3), ('computer keyboard mouse game controller', 0xA9ABFF), ('tesla car printer', 0xD5DCE8), ('camera drone glasses', 0xFF9C8A), ('tracker beacon tag tile airtag', 0xFFB454), ('flipper hacking', 0xFF5560), ('climate sensor thermometer', 0x5FD3C9), ('vacuum appliance plug lock switch', 0xB7D870)]
ALWAYS, NEVER = -1e9, 1e12
REAL = 1577836800  # 2020: a clock that shows less was never set
PLOT = 4  # metres: the room a network takes up on a roof


def rgb(c, a=1.0): return np.array([(c >> 16 & 255) / 255, (c >> 8 & 255) / 255, (c & 255) / 255, a], np.float32)
def loud(db): return np.clip((np.asarray(db, np.float32) - 32) / 53, 0, 1)
def hue(v):
    v = np.asarray(v, np.float32); at = [r[0] for r in RAMP]; c = np.array([rgb(r[1])[:3] for r in RAMP]); return np.stack([np.interp(v, at, c[:, k]) for k in range(3)] + [np.ones_like(v)], -1).astype(np.float32)
def seed(s, n=1): return [(zlib.crc32(f'{s}/{i}'.encode()) & 0xFFFFFF) / 0x1000000 for i in range(n)]  # the same for the same name, every time
def reach(dbm): return min(max(10 ** ((-38 - dbm) / 30), 14.0), 78.0)  # metres, from how much weaker it is than right beside it
def kind_tint(what):
    w = what.lower(); return next((c for names, c in KINDS if any(n in w for n in names.split())), 0x77808F)
def rows(pattern, data):
    for f in sorted(glob.glob(str(data / pattern))):
        with open(f, encoding='utf-8', errors='replace', newline='') as h: yield from csv.reader(h)
def num(s, d=float('nan')):
    try: v = float(s); return v if math.isfinite(v) else d
    except (TypeError, ValueError): return d
def security(a): return 'WPA3' if 'SAE' in a or 'WPA3' in a else 'Enterprise' if 'EAP' in a or 'ENTERPRISE' in a else 'WPA2' if 'WPA2' in a or 'RSN-PSK' in a else 'WPA' if 'WPA' in a else 'WEP' if 'WEP' in a else 'Open'


class Mesh:
    """Triangles waiting to be drawn. A corner is x y z, r g b a, (when it appears, the height it grows from), (place across its face, up its face)."""
    def __init__(self): self.v, self.i, self.n = [], [], 0
    def add(self, pos, col, t, base, uv, idx):
        n = len(pos); v = np.empty((n, 11), np.float32); v[:, :3] = pos; v[:, 3:7] = col; v[:, 7] = t; v[:, 8] = base; v[:, 9:] = uv; self.v.append(v); self.i.append(np.asarray(idx, np.uint32).ravel() + np.uint32(self.n)); self.n += n
    def many(self, shape, uv, idx, at, size, col, t, base):
        """The same shape at many places. shape: (k,3), at and size: (n,3), col: (n,4), t and base: (n,)"""
        n, k = len(at), len(shape)
        if not n or SMALL: return  # the flat map draws them itself, from `things`
        self.add((at[:, None] + shape[None] * size[:, None]).reshape(-1, 3), np.repeat(col, k, 0), np.repeat(t, k), np.repeat(base, k), np.tile(uv, (n, 1)), (np.asarray(idx).ravel()[None] + np.arange(n)[:, None] * k).ravel())
    def ribbon(self, p, half, col, t, y=0.0):
        """A flat strip along points (n,2)."""
        p = np.asarray(p, np.float32); d = np.gradient(p, axis=0) if len(p) > 1 else np.zeros_like(p); ln = np.hypot(d[:, 0], d[:, 1]) + 1e-6; s = np.stack([-d[:, 1] / ln, d[:, 0] / ln], -1) * half
        n = len(p); pos = np.zeros((2 * n, 3), np.float32); pos[0::2, 0], pos[0::2, 2] = (p - s).T; pos[1::2, 0], pos[1::2, 2] = (p + s).T; pos[:, 1] = np.repeat(np.broadcast_to(y, n), 2); far = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
        a = np.arange(n - 1)[:, None] * 2; self.add(pos, np.repeat(np.broadcast_to(col, (n, 4)), 2, 0), np.repeat(np.broadcast_to(t, n), 2), pos[:, 1], np.stack([np.tile([0, 1], n), np.repeat(far, 2)], -1), a + [0, 1, 2, 1, 3, 2])
    def done(self): return (b''.join(self.v), b''.join(self.i), self.n) if self.n else (b'', b'', 0)  # joined in one step: on the CardputerZero there is no room for a copy of a copy


def prism(sides=6):
    a = np.arange(sides) * 2 * math.pi / sides; v, uv, i = [], [], []
    for k in range(sides):
        b, c = a[k], a[(k + 1) % sides]; n = len(v); v += [(math.cos(b), 0, math.sin(b)), (math.cos(c), 0, math.sin(c)), (math.cos(b), 1, math.sin(b)), (math.cos(c), 1, math.sin(c))]; uv += [(0, 0), (1, 0), (0, 1), (1, 1)]; i += [n, n + 2, n + 1, n + 1, n + 2, n + 3]
    n = len(v); v.append((0, 1, 0)); uv.append((.5, 2)); v += [(math.cos(b), 1, math.sin(b)) for b in a]; uv += [(0, 2)] * sides
    for k in range(sides): i += [n, n + 1 + (k + 1) % sides, n + 1 + k]
    return np.array(v, np.float32), np.array(uv, np.float32), np.array(i)
GEM = np.array([(0, 1, 0), (0, -1, 0), (1, 0, 0), (0, 0, 1), (-1, 0, 0), (0, 0, -1)], np.float32), np.array([(.5, 1), (.5, 0), (0, .5), (1, .5), (0, .5), (1, .5)], np.float32), np.array([0, 3, 2, 0, 4, 3, 0, 5, 4, 0, 2, 5, 1, 2, 3, 1, 3, 4, 1, 4, 5, 1, 5, 2])


SKY = {'GPS': 0x8FB8FF, 'GLONASS': 0xFF9E80, 'Galileo': 0x7FE3C4, 'BeiDou': 0xF6E37E, 'QZSS': 0xC9A6FF}; ENOUGH = 25  # signal from which a satellite is of use, as on the phone
def dome(up, az, r=620):
    """Where a direction in the sky is drawn: compass direction as it was, heights squeezed so that the whole sky fits into view."""
    a = np.radians(az); q = r * (1 - .5 * np.asarray(up) / 90); return q * np.sin(a), 24 + 165 * np.sin(np.radians(up)), -q * np.cos(a)
def roof(x, z, r=620): return 24 + 165 * np.sin(np.radians(np.clip((1 - np.hypot(x, z) / r) * 180, 0, 90)))  # how high the sky is drawn over a place, the way dome() does it
def hull(p):
    """The outline around points (x, y)."""
    p = sorted(set(p)); return p if len(p) < 3 else chain(p)[:-1] + chain(p[::-1])[:-1]
def chain(q):
    h = []
    for c in q:
        while len(h) > 1 and (h[-1][0] - h[-2][0]) * (c[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (c[0] - h[-2][0]) <= 0: h.pop()
        h.append(c)
    return h
def craft(m, p, size, col, beat):
    """A satellite that looks at you: body, two wings of solar cells, a dish, and the waves it sends (none when it is too weak). The first number of the place across a face says which part it is."""
    p = np.array(p, float); f = -p / np.linalg.norm(p); r = np.cross(f, [0, 1, 0]); r /= np.linalg.norm(r); u = np.cross(r, f); base = np.stack([r, u, f]) * size
    def part(v, uv, idx): v = np.asarray(v, float) @ base + p; m.add(v, np.tile(col, (len(v), 1)), ALWAYS, v[:, 1], np.asarray(uv, np.float32), idx)
    two = [0, 1, 2, 2, 1, 3]
    for s in (-1, 1): part([(s * x, y * .8, y * .6) for x in (.27, 1) for y in (-.24, .24)], [(2 + a * .99, b) for a in (0, 1) for b in (0, 1)], two)
    part([(x, y, 0) for x in (-.27, .27) for y in (-.025, .025)], [(3.5, 0)] * 4, two)
    b = np.array([(x, y, z) for x in (-.13, .13) for y in (-.17, .17) for z in (-.2, .16)]); part(b, [(3.5, 0)] * 8, [0, 1, 2, 2, 1, 3, 4, 6, 5, 5, 6, 7, 0, 4, 1, 1, 4, 5, 2, 3, 6, 6, 3, 7, 0, 2, 4, 4, 2, 6, 1, 5, 3, 3, 5, 7])
    g = np.linspace(0, 2 * math.pi, 17); part([(0, 0, .18)] + [(.17 * math.cos(a), .17 * math.sin(a), .32) for a in g], [(4.5, 0)] + [(4.5, 1)] * 17, [i for k in range(16) for i in (0, k + 1, k + 2)])
    g = np.linspace(0, 2 * math.pi, 41)
    for k in range(3 if beat is not None else 0): part([(q * math.cos(a), q * math.sin(a), .5 + .5 * k) for a in g for q in (.62 + .34 * k, .66 + .34 * k)], [(5.1 + .3 * k, beat)] * 82, [i for j in range(40) for i in (2 * j, 2 * j + 1, 2 * j + 2, 2 * j + 2, 2 * j + 1, 2 * j + 3)])

def lay(words, said={}, most=34):
    """A word cloud: the most said in the middle and largest, each further one on a spiral at the first free spot. Returns (word, theme, count, x, y, size), 1 unit = 1 metre."""
    out, top = [], max((n for n, _ in words.values()), default=1)
    for w, (n, theme) in sorted(words.items(), key=lambda e: (-e[1][0], e[0]))[:most]:
        size = 2.6 + 4.6 * math.sqrt(n / top); bw, bh = size * .56 * max(len(said.get(w, w)), len(w) * 2.2 / size) + 1.6, size * 1.12 + 3 * (w in said); a = seed(w)[0] * 6.28
        for k in range(900):
            r = .32 * k ** .92; x, y = math.cos(a + k * .35) * r * 1.5, math.sin(a + k * .35) * r * .7
            if all(abs(x - q[3]) * 2 >= bw + q[6] or abs(y - q[4]) * 2 >= bh + q[7] for q in out): break
        out.append((w, theme, n, x, y, size, bw, bh))
    return [q[:6] for q in out]

class World:
    """All of it, in arrays. `things` are what can be found, named and touched: (layer, name, detail, x, y, z, t, colour)."""
    guest = False  # True for a survey from a file: nothing of yours belongs in it
    def __init__(self, data, photos=None, houses=None):  # houses: the folder with buildings, when they are wanted
        self.data, self.photo_dir = Path(data), Path(photos) if photos else None; self.things, self.meshes, self.stats = [], {}, {}
        nets, cells, fixes = {}, {}, []
        for c in rows('Drives/drive-*.csv', self.data):
            if len(c) != 11: continue
            la, lo, dbm = num(c[6]), num(c[7]), num(c[5])
            try: t = datetime.fromisoformat(c[3]).replace(tzinfo=timezone.utc).timestamp()
            except ValueError: continue
            if not (abs(la) <= 85 and abs(lo) <= 180 and dbm == dbm): continue
            fixes.append((t, la, lo)); into = nets if c[10] == 'WIFI' else cells; o = into.get(c[0])
            if o is None: into[c[0]] = [c[1], c[2], t, dbm, la, lo, int(num(c[4], 0))]
            elif dbm > o[3]: into[c[0]] = [c[1] or o[0], c[2], min(t, o[2]), dbm, la, lo, int(num(c[4], 0))]
            else: o[2] = min(o[2], t)
        sound = {}
        for c in rows('Sound/sound-map.csv', self.data):
            if len(c) < 7: continue
            v = [num(x) for x in c[:6]]
            if any(x != x for x in v): continue
            k = (c[1], c[2]); fixes.append((v[0], v[1], v[2]))
            if k not in sound or v[5] >= sound[k][5]: sound[k] = v + [c[6]]
        sound = sorted(sound.values())
        def moments():  # one after the other, never all at once in memory
            for f in sorted(glob.glob(str(self.data / 'Memory/*.jsonl'))):
                for l in open(f, encoding='utf-8', errors='replace'):
                    try: m = json.loads(l)
                    except ValueError: continue
                    if isinstance(m, dict) and isinstance(m.get('t'), (int, float)): yield m
        fixes += [(m['t'], *m['at']) for m in moments() if isinstance(m.get('at'), list) and len(m['at']) == 2 and 'within' not in m]  # `within`: a guess from networks, too rough for a way
        pics = self.shots()
        for c in pics:
            if num(c[4]) == num(c[4]): fixes.append((num(c[0]), num(c[4]), num(c[5])))
        self.empty = len(fixes) < 2
        good, lost = [q[0] for q in fixes if q[0] > REAL], [q[0] for q in fixes if q[0] <= REAL]; self.shift = min(good) - 60 - max(lost) if good and lost else 0.0  # the phone did not know the time yet: that was before everything else
        fixes = [(self.real(t), *p) for t, *p in fixes]
        for q in (*nets.values(), *cells.values()): q[2] = self.real(q[2])
        for q in sound: q[0] = self.real(q[0])
        fixes = np.array(sorted(set(fixes)) if fixes else [(0, 0, 0), (1, 0, 0)], np.float64); self.t0 = float(fixes[0, 0]); self.la0, self.lo0 = float(np.median(fixes[:, 1])), float(np.median(fixes[:, 2])); self.k = math.cos(math.radians(self.la0))
        self.ft = fixes[:, 0] - self.t0; self.fx, self.fz = self.flat(fixes[:, 1], fixes[:, 2]); self.trips()
        self.houses(houses); self.streets(); self.noise(sound); self.plots(); self.towers(nets, cells); self.rise(); self.memory(moments()); self.words(); self.photos(); self.pin(); self.track(); self.index()

    def real(self, t): return t if t > REAL else t + self.shift
    def flat(self, la, lo): return np.radians(np.asarray(lo) - self.lo0) * R * self.k, -np.radians(np.asarray(la) - self.la0) * R
    def where(self, t):
        """Where the phone was at this moment (seconds since the start), or None when nothing near that time says."""
        i = int(np.clip(np.searchsorted(self.ft, t), 1, len(self.ft) - 1)); a, b = self.ft[i - 1], self.ft[i]
        if min(abs(t - a), abs(t - b)) > 1800: return None
        k = float(np.clip((t - a) / max(b - a, 1e-6), 0, 1)); return self.fx[i - 1] + (self.fx[i] - self.fx[i - 1]) * k, self.fz[i - 1] + (self.fz[i] - self.fz[i - 1]) * k

    def trips(self):
        """The way travelled as one line of evenly spaced points: standing still takes no length, and a jump starts a new trip."""
        px, pz, pt, trip, n = [], [], [], [], 0
        for t, x, z in zip(self.ft, self.fx, self.fz):
            if px:
                d = math.hypot(x - px[-1], z - pz[-1])
                if d < 9: continue
                if d / max(t - pt[-1], 1) > 70: continue  # faster than any car: a bad position
                if d > 400 and t - pt[-1] > 240 or t - pt[-1] > 3 * 3600: n += 1
            px.append(x); pz.append(z); pt.append(t); trip.append(n)
        px, pz, pt, trip = map(np.array, (px, pz, pt, trip)); out = []; self.trip_at = []; s0 = 0.0
        for k in range(n + 1):
            m = trip == k; x, z, t = px[m], pz[m], pt[m]
            if len(x) < 2: continue
            s = np.concatenate([[0], np.cumsum(np.hypot(np.diff(x), np.diff(z)))])
            if s[-1] < 60: continue
            g = np.arange(0, s[-1], 6.0); soft = lambda v, w: np.convolve(np.pad(np.interp(g, s, v), w, 'edge'), np.hanning(2 * w + 1) / np.hanning(2 * w + 1).sum(), 'valid')
            out.append(np.stack([g + s0, soft(x, 3), soft(z, 3), np.interp(g, s, t), soft(x, 16), soft(z, 16), np.full(len(g), len(self.trip_at))], -1)); self.trip_at.append((s0, s0 + g[-1])); s0 += g[-1] + 6
        self.path = np.concatenate(out) if out else np.array([[0, float(self.fx[0]), float(self.fz[0]), 0, float(self.fx[0]), float(self.fz[0]), 0], [6, float(self.fx[0]), float(self.fz[0]) - 6, 1, float(self.fx[0]), float(self.fz[0]) - 6, 0]])
        if not out: self.trip_at = [(0, 6)]
        self.length = float(self.path[-1, 0]); self.end = float(max(self.ft[-1], self.path[-1, 3]))

    def streets(self):
        m, self.named, self.places = Mesh(), [], []; x0, x1, z0, z1 = self.fx.min() - 1500, self.fx.max() + 1500, self.fz.min() - 1500, self.fz.max() + 1500
        look = {0: (9, 0x3A3E49), 1: (6.5, 0x363A44), 2: (4.5, 0x2A2D35), 3: (2.6, 0x1D2026), 4: (1.6, 0x2B2632), 5: (2.2, 0x123049), 6: (2.0, 0x17405F), 7: (1.4, 0x16301F)}
        block = lambda x, z: set(zip(np.round(x / 500).astype(int).tolist(), np.round(z / 500).astype(int).tolist())); near = {(a + i, b + j) for a, b in block(self.path[:, 1], self.path[:, 2]) for i in (-1, 0, 1) for j in (-1, 0, 1)} if SMALL else ()
        for f in glob.glob(str(self.data / 'maps/streets/*.map')):
            b = open(f, 'rb').read(); a = Path(f).stem.split('_'); i = 5
            if b[:5] != b'AMAP1': continue
            la0, lo0 = (int(a[0]) - 1) * .05, (int(a[1]) - 1) * .05
            while i + 2 <= len(b):
                kind, ln = b[i], b[i + 1]; name = b[i + 2:i + 2 + ln].decode('utf-8', 'replace'); i += 2 + ln
                if i + 2 > len(b): break
                n, = struct.unpack_from('<H', b, i); i += 2; q = np.frombuffer(b, '<u2', min(n * 2, (len(b) - i) // 2), i).reshape(-1, 2) if n else np.zeros((0, 2)); i += n * 4; x, z = self.flat(la0 + q[:, 0] / 65535 * .15, lo0 + q[:, 1] / 65535 * .15)
                if not len(x): continue
                if kind in (8, 9): self.places.append((name, float(x[0]), float(z[0]))); continue
                if len(x) < 2 or x.max() < x0 or x.min() > x1 or z.max() < z0 or z.min() > z1 or SMALL and not block(x, z) & near: continue
                w, c = look.get(kind, look[3]); m.ribbon(np.stack([x, z], -1), w, rgb(c), ALWAYS, .05 + .02 * (8 - kind))
                if name and kind < 4:
                    s = np.concatenate([[0], np.cumsum(np.hypot(np.diff(x), np.diff(z)))]); g = np.arange(0, s[-1] + 20, 20.0); self.named.append((name, np.stack([np.interp(g, s, x), np.interp(g, s, z)], -1)))
        self.meshes['streets'] = m.done()
        if self.named:
            p = np.concatenate([n[1] for n in self.named]); who = np.repeat(np.arange(len(self.named)), [len(n[1]) for n in self.named]); self.street_at = []
            for k in range(0, len(self.path), 10):  # which street this is, every 60 metres
                d = np.hypot(p[:, 0] - self.path[k, 1], p[:, 1] - self.path[k, 2]); j = int(d.argmin()); self.street_at.append(self.named[who[j]][0] if d[j] < 60 else '')
        else: self.street_at = [''] * (len(self.path) // 10 + 1)

    # --- buildings: they stand from the start, and light up when the first signal from them was caught
    def houses(self, home):
        self.home = None; self.meshes['town'] = (b'', b'', 0); self.squares = [] if self.empty else town.needed(self.la0 - np.degrees(self.path[::5, 2] / R), self.lo0 + np.degrees(self.path[::5, 1] / R / self.k))
        if home is None or self.empty: return
        la, lo, start, tri, low, high, who = town.load(home, self.squares)
        if len(high): x, z = self.flat(la, lo); n = np.diff(start); at = np.stack([np.add.reduceat(x, start[:-1]) / n, np.add.reduceat(z, start[:-1]) / n], -1); self.home = dict(x=x, z=z, start=start, tri=tri, low=low, high=high, at=at, foot=np.zeros(len(high)), t=np.full(len(high), NEVER), tints=[[] for _ in high], who=who)
    def plots(self):
        """Where on their roofs something can stand: squares of 4 metres, for the buildings close to the way."""
        h = self.home
        if h is None: return
        from scipy.spatial import cKDTree
        h['foot'] = np.array([self.height(*p) for p in h['at']]); near = np.flatnonzero(cKDTree(self.path[:, 1:3]).query(h['at'], distance_upper_bound=160)[0] < 160); cells, whose = [], []
        for b in near:
            s, e = h['start'][b], h['start'][b + 1]; px, pz = h['x'][s:e], h['z'][s:e]; gx, gz = np.meshgrid(np.arange(round(px.min() / PLOT), round(px.max() / PLOT) + 1), np.arange(round(pz.min() / PLOT), round(pz.max() / PLOT) + 1)); gx, gz = gx.ravel(), gz.ravel(); qx, qz = np.roll(px, -1), np.roll(pz, -1); c = (pz > gz[:, None] * PLOT) != (qz > gz[:, None] * PLOT)
            ok = (c & (gx[:, None] * PLOT < (qx - px) * (gz[:, None] * PLOT - pz) / np.where(qz == pz, 1e-9, qz - pz) + px)).sum(1) % 2 == 1
            if not ok.any(): gx, gz, ok = np.array([round(h['at'][b, 0] / PLOT)]), np.array([round(h['at'][b, 1] / PLOT)]), np.array([True])
            cells += list(zip(gx[ok].tolist(), gz[ok].tolist())); whose += [int(b)] * int(ok.sum())
        if cells: h['cells'], h['whose'], h['tree'] = cells, whose, cKDTree(np.array(cells) * float(PLOT))
    def rise(self):
        h = self.home
        if h is None: return
        one = defaultdict(list)
        for i in np.flatnonzero(h['t'] < 1e11): one[int(h['who'][i])].append(int(i))
        one = {w: (min(h['t'][k]), sum((h['tints'][i] for i in k), [])) for w, k in one.items()}
        for i in np.flatnonzero(np.isin(h['who'], list(one))): h['t'][i], h['tints'][i] = one[int(h['who'][i])]  # a house cut by a seam lights up as a whole
        m, x, z, s = Mesh(), h['x'], h['z'], h['start']; n = len(x); b = np.repeat(np.arange(len(h['high'])), np.diff(s)); j = np.arange(1, n + 1); j[s[1:] - 1] = s[:-1]; y0, y1 = h['foot'] * (h['low'] > 0) + h['low'], h['foot'] + h['high']
        col = np.stack([np.append(rgb(max(set(c), key=c.count))[:3], min(.35 + .13 * len(c), 1)) if c else np.array([.60, .63, .70, 0]) for c in h['tints']]).astype(np.float32); t = h['t']
        wall = np.stack([np.stack([x, y0[b], z], -1), np.stack([x[j], y0[b], z[j]], -1), np.stack([x, y1[b], z], -1), np.stack([x[j], y1[b], z[j]], -1)], 1).reshape(-1, 3); w = np.repeat(b, 4); m.add(wall, col[w], t[w], 0, np.tile([(0, 0), (1, 0), (0, 1), (1, 1)], (n, 1)), np.arange(n)[:, None] * 4 + [0, 2, 1, 1, 2, 3])
        m.add(np.stack([x, y1[b], z], -1), col[b], t[b], 0, np.tile([(0, 2)], (n, 1)), h['tri']); self.meshes['town'] = m.done()

    def side(self, t):
        """Which way the path runs at this time, so that signals can stand beside the street instead of on it."""
        i = int(np.clip(np.searchsorted(self.path[:, 3], t), 1, len(self.path) - 1)); dx, dz = self.path[i, 4] - self.path[i - 1, 4], self.path[i, 5] - self.path[i - 1, 5]; n = math.hypot(dx, dz) or 1; return dx / n, dz / n

    def towers(self, nets, cells):
        used, at, size, col, t = set(), [], [], [], []; mix = defaultdict(int); o = self.home; g7, wide, tall = (PLOT, 1.35, .5) if o else (7, 3.1, 1); roofs = set(o['cells']) if o and 'tree' in o else ()  # slim between buildings, on their own as big as houses
        for mac, (name, auth, t1, dbm, la, lo, ch) in sorted(nets.items()):
            x, z = self.flat(la, lo); a, b, c = seed(mac, 3); t1 -= self.t0; dx, dz = self.side(t1); r = reach(dbm); out = (1 if a < .5 else -1) * max(r * (.55 + .45 * b), 13); along = (c - .5) * r * 1.3
            gx, gz = round((x - dz * out + dx * along) / g7), round((z + dx * out + dz * along) / g7)  # a city has blocks: one tower to a square
            for k in range(200):
                q = (gx + (k % 9 - 4) * (k > 0), gz + (k // 9 % 9 - 4) * (k > 0))
                if q not in used and q not in roofs: break
            v = float(np.clip((dbm + 95) / 60, .04, 1)); s = security(auth); h = (7 + 46 * v ** 1.3) * tall; mix[s] += 1; y = 0.0
            if roofs:  # on the roof it most likely belongs to, when there is one within 30 metres
                for d, k in zip(*o['tree'].query((x - dz * out + dx * along, z + dx * out + dz * along), 180, distance_upper_bound=30)):
                    if d < 31 and o['cells'][k] not in used: q = o['cells'][k]; b = o['whose'][k]; y = float(o['foot'][b] + o['high'][b]); o['t'][b] = min(o['t'][b], t1); o['tints'][b].append(SAFE[s]); break
            used.add(q); at.append((q[0] * g7, y, q[1] * g7)); size.append((wide, h, wide)); col.append(rgb(SAFE[s])); t.append(t1); g = 'Wi-Fi ' + ('2.4 GHz' if ch <= 14 else '5 GHz' if ch < 190 else '6 GHz'); self.things.append(('wifi', name, f'{g}, {s}, channel {ch}, {dbm:.0f} dBm', q[0] * g7, y + h, q[1] * g7, t1, SAFE[s]))
        m = Mesh(); v, uv, i = prism(6)
        if at: m.many(v, uv, i, *map(lambda a: np.array(a, np.float32), (at, size, col, t)), np.array(at, np.float32)[:, 1])
        self.meshes['wifi'] = m.done(); self.stats['security'] = dict(mix); m = Mesh(); near = defaultdict(int)
        for cid, (name, _, t1, dbm, la, lo, ch) in sorted(cells.items()):
            x, z = map(float, self.flat(la, lo)); t1 -= self.t0; k = (round(x / 60), round(z / 60)); n = near[k]; near[k] += 1; a = seed(cid)[0] * 2 * math.pi; x, z = x + math.cos(a) * (24 + 14 * n), z + math.sin(a) * (24 + 14 * n); h = 95 + 60 * float(np.clip((dbm + 120) / 60, 0, 1)); c = rgb(0x9FB0CC)
            for r, y, hh in ((.7, 0, h), (6, h * .72, .8), (4.4, h * .85, .8), (3, h * .97, .8)): m.many(v, uv, i, np.array([(x, y, z)], np.float32), np.array([(r, hh, r)], np.float32), c[None], np.array([t1], np.float32), np.array([0], np.float32))
            self.things.append(('cell', name or 'Mobile tower', f'Mobile tower {cid.split("_")[-1]}, {dbm:.0f} dBm where it was loudest', x, h, z, t1, 0x9FB0CC))
        self.meshes['cell'] = m.done()

    def noise(self, sound):
        """The landscape: every stay spreads over 24 metres around it, loud over quiet; where nothing was heard there is no land."""
        self.sound = np.array([(s[0] - self.t0, s[3], s[4]) for s in sound], np.float32).reshape(-1, 3); self.sound_kind = [s[6] for s in sound]; m = Mesh(); G = 8.0 if SMALL else 4.0
        if sound:
            x, z = self.flat([s[1] for s in sound], [s[2] for s in sound]); db, t = self.sound[:, 1], self.sound[:, 0]; x0, z0 = x.min() - 90, z.min() - 90; W, H = int((x.max() - x0 + 90) / G) + 1, int((z.max() - z0 + 90) / G) + 1
            n, d, tm = np.zeros((H, W), np.float32), np.zeros((H, W), np.float32), np.full((H, W), 1e9, np.float32); r = round(56 / G); o = np.arange(-r, r + 1)
            for i in np.argsort(db):
                cx, cz = (x[i] - x0) / G, (z[i] - z0) / G; ix, iz = int(cx), int(cz); xs, zs = np.clip(ix + o, 0, W - 1), np.clip(iz + o, 0, H - 1); w = np.exp(-(((xs - cx) * G) ** 2 + (((zs - cz) * G) ** 2)[:, None]) / (2 * 20.0 ** 2)); q = np.ix_(zs, xs); n[q] += w * db[i]; d[q] += w; tm[q] = np.minimum(tm[q], np.where(w > .06, t[i], 1e9))
            lv = loud(np.where(d > 1e-4, n / np.maximum(d, 1e-4), 0)); edge = np.clip((d - .07) / .55, 0, 1); hgt = (1.0 + (34 if self.home is None else 9) * np.clip((lv - .12) / .88, 0, 1) ** 1.7) * edge * edge * (3 - 2 * edge)
            for _ in range(5): p = np.pad(hgt, 1, 'edge'); hgt = (p[1:-1, 1:-1] * 4 + p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]) / 8
            use = d > .07; quad = use[:-1, :-1] & use[1:, :-1] & use[:-1, 1:] & use[1:, 1:]; keep = np.zeros((H, W), bool); keep[:-1, :-1] |= quad; keep[1:, :-1] |= quad; keep[:-1, 1:] |= quad; keep[1:, 1:] |= quad; num_ = np.full((H, W), -1); num_[keep] = np.arange(keep.sum()); jz, jx = np.nonzero(keep)
            col = hue(lv[keep]); col[:, 3] = np.clip((d[keep] - .07) / .35, 0, 1); a = num_[:-1, :-1][quad]; b = num_[:-1, 1:][quad]; c = num_[1:, :-1][quad]; e = num_[1:, 1:][quad]
            m.add(np.stack([x0 + jx * G, hgt[keep] + .4, z0 + jz * G], -1), col, np.minimum(tm[keep], self.end), .4, np.stack([jx, jz], -1), np.stack([a, c, b, b, c, e], -1)); self.land = (hgt.astype(np.float32), x0, z0, G)
            v = loud(db); y = np.array([self.height(a, b) for a, b in zip(x, z)], np.float32); bar = Mesh(); pv, puv, pi = prism(4); c = hue(v); c[:, 3] = .8  # and each stay as a bar of light, as tall as it was loud
            bar.many(pv, puv, pi, np.stack([x, y, z], -1).astype(np.float32), np.stack([np.full(len(x), .32), 3 + 46 * v ** 2.2, np.full(len(x), .32)], -1), c, t, y); self.meshes['bars'] = bar.done()
            for s, xx, zz in zip(sound, x, z): self.things.append(('sound', s[6], f'{s[3]:.0f} dB on average, {s[4]:.0f} at the loudest', float(xx), float(self.height(xx, zz)), float(zz), s[0] - self.t0, SOUNDS.get(s[6], 0x8A8A94)))
        self.meshes['sound'] = m.done(); self.meshes.setdefault('bars', (b'', b'', 0))

    def height(self, x, z):
        if not hasattr(self, 'land'): return 0.0
        h, x0, z0, g = self.land; i, j = int((z - z0) / g), int((x - x0) / g); return float(h[i, j]) if 0 <= i < h.shape[0] and 0 <= j < h.shape[1] else 0.0

    def memory(self, moments):
        m, dv = Mesh(), {}; v, uv, i = GEM; self.moments = []; pv, puv, pi = prism(4); count = defaultdict(int)
        for q in moments:
            t = self.real(q['t']) - self.t0; at = q.get('at'); p = tuple(map(float, self.flat(*at))) if isinstance(at, list) and len(at) == 2 else self.where(t)
            if p is None: continue
            k = (round(p[0] / 25), round(p[1] / 25)); n = count[k]; count[k] += 1; a = n * 2.39996; r = 3.2 * math.sqrt(n); x, z, y = p[0] + r * math.cos(a), p[1] + r * math.sin(a), 62 + (n % 5) * 5; kind = q.get('kind', ''); c = MOMENTS.get(kind, 0x99A1B3); s = 2.6 if kind in ('signal', '') else 4.2
            one = lambda *a: [np.array([b], np.float32) for b in a]
            m.many(v, uv, i, *one((x, y, z), (s, s * 1.35, s), rgb(c), t, y)); m.many(pv, puv, pi, *one((x, 0, z), (.16, y - s, .16), rgb(c, .4), t, 0.0))
            seen = sum(len(q.get(w) or []) for w in ('networks', 'devices', 'home', 'towers', 'mesh')); self.things.append(('moment', q.get('title') or 'A look around', q.get('said') or f'{seen} signals at once', x, y, z, t, c))
            self.moments.append(dict(t=t, x=p[0], z=p[1], home=len(q.get('home') or []), nets=[(n.get('name', ''), n.get('security', ''), n.get('mhz', 0), n.get('channel', 0), n.get('dbm', 0)) for n in q.get('networks') or []], sky=[(s.get('name', ''), s.get('what', ''), s.get('up', 0), s.get('dir', 0), s.get('snr', 0)) for s in q.get('satellites') or []], air=[(a.get('name', ''), a.get('what', ''), a.get('feet', 0), a.get('km', 0), a.get('dir')) for a in q.get('aircraft') or []]))
            for d in (q.get('devices') or []) + [dict(x, mesh=1) for x in q.get('mesh') or [] if x.get('dbm')]:
                nm = d.get('name') or d.get('what') or ''; key = (nm, k); dbm = num(d.get('dbm'), -90)
                if key not in dv: dv[key] = [d, dbm, t, p]
                elif dbm > dv[key][1]: dv[key] = [d, dbm, min(t, dv[key][2]), p]
        self.meshes['moment'] = m.done(); m = Mesh(); at, size, col, tt = [], [], [], []
        for (nm, k), (d, dbm, t, p) in sorted(dv.items(), key=lambda e: e[0]):
            a, b = seed(nm + str(k), 2); r = min(reach(dbm), 60); x, z, y = p[0] + r * math.cos(a * 6.2832), p[1] + r * math.sin(a * 6.2832), 5 + 24 * b; w = d.get('what') or ('Mesh radio' if d.get('mesh') else ''); c = 0x62E08C if d.get('mesh') else kind_tint(w + ' ' + nm); s = .9 + 1.3 * float(np.clip((dbm + 95) / 55, 0, 1)); at.append((x, y, z)); size.append((s, s, s)); col.append(rgb(c)); tt.append(t); self.things.append(('device', nm, f'{w or "Bluetooth device"}, {dbm:.0f} dBm', x, y, z, t, c))
        if at: at, size, col, tt = (np.array(q, np.float32) for q in (at, size, col, tt)); m.many(v, uv, i, at, size, col, tt, at[:, 1]); foot = at.copy(); foot[:, 1] = 0; thin = np.stack([np.full(len(at), .07), at[:, 1] - 1, np.full(len(at), .07)], -1); dim = col.copy(); dim[:, 3] = .22; m.many(pv, puv, pi, foot, thin, dim, tt, np.zeros(len(at), np.float32))
        self.meshes['device'] = m.done()

    def sky(self, i):
        """Satellites and aircraft of one moment, in the directions they stood, around whoever looks."""
        m, out = Mesh(), []; q = self.moments[i]; v, uv, idx = GEM; one = lambda *a: [np.array([b], np.float32) for b in a]
        for up, a in ((0, .30), (30, .12), (60, .10)):  # the sky's own grid: the horizon, a third and two thirds of the way up
            gx, gy, gz = dome(up, np.linspace(0, 360, 97)); m.ribbon(np.stack([gx, gz], -1), .7, rgb(0x99A1B3, a), ALWAYS, float(gy) - 22 * (up == 0))
            m.v[-1][:, 9] = 6.5  # part 6: plain lines
        for n, what, up, az, snr in sorted(q['sky'], key=lambda s: -s[4]):
            p = tuple(map(float, dome(up, az))); ok = snr >= ENOUGH; c = rgb(SKY.get(what, 0xC9D3E6), min(.55 + snr / 90, 1) if ok else .3); beat = seed(n)[0]
            craft(m, p, 17 + (min(snr, 45) - 20) / 5 if ok else 12, c, beat if ok else None); out.append(('sat', f'{what} {n[1:]}', f'{up}\u00b0 up, signal {snr}' + ('' if ok else ', too weak to use'), *p)); far = np.linspace(0, 1, 24)
            m.ribbon(np.stack([far * p[0], far * p[2]], -1), .5 if ok else .3, c * [1, 1, 1, 1 if ok else .25], ALWAYS, 4 + far * (p[1] - 4)); m.v[-1][:, 10] += beat * 260; m.v[-1][:, 9] = m.v[-1][:, 9] if ok else 6.5  # a line from you to it: pulses run down it when it is of use
        o = np.array(hull([(p[3], p[5]) for p, s in zip(out, sorted(q['sky'], key=lambda s: -s[4])) if s[4] >= ENOUGH]))
        if len(o) > 2:  # the part of the sky that is covered: between the satellites of use, outlined and faintly filled
            far = np.linspace(0, 1, 13)[:-1, None]; o = np.concatenate([a + (b - a) * far for a, b in zip(o, np.roll(o, -1, 0))] + [o[:1]]); m.ribbon(o, 2.2, rgb(0x9DB9E6, .45), ALWAYS, roof(*o.T)); m.v[-1][:, 9] = 6.5
            k, s = len(o), np.linspace(0, 1, 9); mid = o[:-1].mean(0); g = (mid + (o[None] - mid) * s[:, None, None]).reshape(-1, 2); i = (np.arange(8)[:, None] * k + np.arange(k - 1)).ravel()[:, None]
            m.add(np.stack([g[:, 0], roof(*g.T), g[:, 1]], -1), np.tile(rgb(0x9DB9E6, .16), (len(g), 1)), ALWAYS, 0, np.stack([np.full(len(g), 7.5), np.repeat(s, k)], -1), i + [0, 1, k, 1, k + 1, k])
        a = np.linspace(0, 2 * math.pi, 49)
        if any(s[4] >= ENOUGH for s in q['sky']): m.add(np.concatenate([[(0, 1.5, 0)], np.stack([34 * np.sin(a), np.full(49, 1.5), 34 * np.cos(a)], -1)]), np.tile(rgb(0xC9A65C), (50, 1)), ALWAYS, 1.5, np.array([(8.5, 0)] + [(8.5, 1)] * 49), np.arange(48)[:, None] + [0, 1, 2] * np.array([0, 1, 1]) + np.arange(48)[:, None] * [-1, 0, 0])  # where the signals arrive
        for n, what, feet, km, az in q['air']:
            if az is None or not km: continue
            a = math.radians(num(az, 0)); r = min(km * 1000, 1500); p = (r * math.sin(a), 180 + feet / 90, -r * math.cos(a)); m.many(v, uv, idx, *one(p, (9, 2.2, 9), rgb(0xF2F2F3), ALWAYS, p[1])); m.v[-1][:, 9] = 3.5; out.append(('air', n or 'Aircraft', f'{feet:,} feet, {km:.0f} km away', *p))
        return m.done(), out

    def words(self):
        """What was talked about where: single everyday words and how often, never sentences. Rows: time, latitude, longitude, language, kind (word, place), text, theme, count."""
        self.clouds = {}
        for c in rows('Words/words-*.csv', self.data):
            if len(c) < 8 or num(c[0]) != num(c[0]) or num(c[1]) != num(c[1]): continue
            t, n = self.real(num(c[0])) - self.t0, int(num(c[7], 1)); x, z = map(float, self.flat(num(c[1]), num(c[2]))); g = self.clouds.setdefault((round(x / 60), round(z / 60)), dict(t=t, x=x, z=z, words={}, place=None, langs={}, said={})); g['t'] = min(g['t'], t)
            if c[4] == 'place': g['place'] = (c[5] if c[6] == 'confirmed' else 'Probably: ' + c[5].lower(), n) if not g['place'] or n >= g['place'][1] else g['place']  # confirmed: a network nearby fits what was announced
            else: w = g['words'].setdefault(c[5], [0, c[6]]); w[0] = max(w[0], n); g['langs'][c[3]] = g['langs'].get(c[3], 0) + 1; o = c[8].strip() if len(c) > 8 else ''; g['said'].update({c[5]: o} if o and o != c[5] else {})  # as it was said, in another language
        self.clouds = sorted(self.clouds.values(), key=lambda g: g['t'])
        for g in self.clouds: g['laid'] = lay(g['words'], g['said'])
        for g in self.clouds: self.things.append(('words', g['place'][0] if g['place'] else ', '.join(sorted(g['words'], key=lambda w: -g['words'][w][0])[:3]), f'{len(g["words"])} words heard here', g['x'], 40.0, g['z'], g['t'], 0xFF7DB4))

    def shots(self): return sorted(c for c in rows('Photos/photos.csv', self.data) if len(c) >= 10 and num(c[0]) == num(c[0]))
    def photos(self):
        """Which pictures there are and where they stand. The CardputerZero asks again for each new one, long before it lays out the world anew."""
        out, had = [], set()
        for c in self.shots():
            t = self.real(num(c[0])) - self.t0
            if c[1] in had: continue
            had.add(c[1]); la, lo = num(c[4]), num(c[5]); p = tuple(map(float, self.flat(la, lo))) if la == la and lo == lo else self.where(t); f = next((f for n in (Path(c[1]).stem + '.png', Path(c[1]).name) if (f := self.photo_dir / n).exists()), None) if self.photo_dir and c[2] != 'video' else None
            out.append(dict(file=c[1], path=str(f) if f else '', t=t, kind=c[2], camera=c[3], w=num(c[7], 3), h=num(c[8], 4), seen=c[10] if len(c) > 10 else '', x=p[0] if p else None, z=p[1] if p else None))
        near = defaultdict(int)
        for p in out:
            if p['x'] is None: continue
            k = (round(p['x'] / 40), round(p['z'] / 40)); n = near[k]; near[k] += 1; dx, dz = self.side(p['t']); p['x'] += -dz * 17 + dx * 15 * n; p['z'] += dx * 17 + dz * 15 * n
        self.pictures = out
    def pin(self):
        for p in self.pictures:
            if p['x'] is not None and p['kind'] != 'screen': self.things.append(('photo', 'Video' if p['kind'] == 'video' else 'Photo', p['seen'].replace(';', ', ') or ('' if p['kind'] == 'video' or p['file'].endswith('.jpg') else 'Nothing was recognised'), p['x'], 22.0, p['z'], p['t'], 0xF2F2F3))

    def track(self):
        m = Mesh()
        for a, b in self.trip_at:
            q = self.path[(self.path[:, 0] >= a - 1) & (self.path[:, 0] <= b + 1)]
            if len(q) > 1: m.ribbon(q[:, 1:3], .8, rgb(0xC9A65C), q[:, 3], np.array([self.height(x, z) for x, z in q[:, 1:3]]) + 1.6)
        self.meshes['track'] = m.done(); n = 420; g = np.linspace(0, self.length, n); t = np.interp(g, self.path[:, 0], self.path[:, 3]); self.line = dict(db=np.zeros(n), new=np.zeros(n))
        if len(self.sound): i = np.clip(np.searchsorted(self.sound[:, 0], t), 0, len(self.sound) - 1); self.line['db'] = np.where(np.abs(self.sound[i, 0] - t) < 240, self.sound[i, 1], 0)
        w = np.sort([q[6] for q in self.things if q[0] in ('wifi', 'cell', 'device')]); self.line['new'] = np.diff(np.searchsorted(w, t), prepend=0).astype(float); self.line['t'] = t

    def index(self):
        self.way = self.path[:, 0].copy()
        self.xyz = np.array([q[3:6] for q in self.things], np.float32).reshape(-1, 3); self.when = np.array([q[6] for q in self.things], np.float64); self.layer = np.array([q[0] for q in self.things]); self.sorted = {k: np.sort(self.when[self.layer == k]) for k in set(self.layer)}
        h = self.home; t = h['t'][np.unique(h['who'], return_index=True)[1]] if h else np.zeros(0); self.sorted['town'] = np.sort(t[t < 1e11])
    def count(self, layer, t): return int(np.searchsorted(self.sorted.get(layer, np.zeros(0)), t, 'right'))
    def pose(self, s):
        """Position on the path after `s` metres: exact x z, the time then, and the calm x z a camera should follow."""
        p = self.path; i = min(max(int(np.searchsorted(self.way, s)), 1), len(p) - 1); a, b = p[i - 1], p[i]; f = min(max((s - a[0]) / ((b[0] - a[0]) or 1), 0), 1); return (a[1:6] + (b[1:6] - a[1:6]) * f).tolist()


def demo():
    """A made-up trip of 600 metres with known answers."""
    import tempfile
    d = Path(tempfile.mkdtemp()); [(d / n).mkdir() for n in ('Drives', 'Sound', 'Memory', 'Photos', 'Words')]; la = lambda m: 39.7 + m / 111195
    r = ['WigleWifi-1.4,x', 'MAC,SSID,...'] + [f'aa:{i},Net {i},[WPA2-PSK-CCMP][ESS],2026-12-23 10:{i // 6:02}:{i % 6 * 10:02},6,-{50 + i % 40},{la(i * 10):.6f},-98.1,200,5,WIFI' for i in range(60)]
    r += ['aa:3,Net 3,[ESS],2026-12-23 10:09:00,6,-40,%.6f,-98.1,200,5,WIFI' % la(540), 'bad,row', '1_2_3,Carrier,LTE,2026-12-23 10:05:00,5,-90,%.6f,-98.1,200,5,LTE' % la(300)]; (d / 'Drives/drive-a.csv').write_text('\n'.join(r)); t0 = datetime(2026, 12, 23, 10, tzinfo=timezone.utc).timestamp()
    (d / 'Sound/sound-map.csv').write_text('time,latitude,longitude,decibels,loudest,seconds,sound\n' + '\n'.join(f'{t0 + i * 20},{la(i * 20):.6f},-98.1,{50 + i},{60 + i},3,Traffic' for i in range(29)) + f'\n{t0},{la(0):.6f},-98.1,55,70,9,People')
    (d / 'Memory/x.jsonl').write_text(json.dumps(dict(t=t0 + 300, kind='place', title='Here', at=[la(300), -98.1], devices=[dict(name='Lamp', what='Light', dbm=-60)], satellites=[dict(name='G3', what='GPS', up=90, dir=0, snr=30)], aircraft=[dict(name='X1', feet=9000, km=5, dir=90)])) + '\nnot json\n')
    (d / 'Photos/photos.csv').write_text(f'time,file,kind,camera,latitude,longitude,accuracy,width,height,bytes,seen\n{t0 + 100:.0f},photo-1.bmp,photo,rear,,,,3,4,9,cup 0.5\n'); (d / 'Words/words-x.csv').write_text(f'{t0 + 60:.0f},{la(60):.6f},-98.1,es,word,coffee,food,4,caf\u00e9\n{t0 + 60:.0f},{la(60):.6f},-98.1,es,place,Caf\u00e9,,2\n')
    w = World(d); assert w.stats['security'] == {'WPA2': 59, 'Open': 1}, w.stats; assert abs(w.length - 590) < 12, w.length
    x, z = w.where(300); assert abs(x) < 1 and abs(z + 300 - w.fz[0] * 0 - (w.flat(la(0), -98.1)[1])) < 6, (x, z)  # north is -z
    n = next(q for q in w.things if q[1] == 'Net 3'); assert n[6] == 30 and abs(n[5] - w.flat(la(540), -98.1)[1]) < 90 and 12 < math.hypot(n[3], n[5] - w.flat(la(540), -98.1)[1]) < 110, n  # found early, stands where it was loudest, beside the street
    assert len({(q[3], q[5]) for q in w.things if q[0] == 'wifi'}) == 60 and w.count('wifi', 100) == 11 and w.count('cell', 1e9) == 1 and w.count('device', 299) == 0
    assert len(w.sound) == 29 and w.sound_kind[0] == 'People' and w.height(*w.where(560)) > w.height(*w.where(60)) > 3; p = w.pictures[0]; assert abs(p['z'] - w.where(100)[1]) < 1 and abs(p['x']) > 10
    m, names = w.sky(0); assert m[2] and [q[0] for q in names] == ['sat', 'air'] and names[1][3] > 1000; assert w.clouds[0]['words'] == {'coffee': [4, 'food']} and w.clouds[0]['said'] == {'coffee': 'caf\u00e9'} and w.clouds[0]['place'] == ('Probably: caf\u00e9', 2); assert World(tempfile.mkdtemp()).empty; l = lay({f'word{i}': [i + 1, ''] for i in range(30)}); assert l[0][0] == 'word29' and len(l) == 30 and all(abs(a[3] - b[3]) > 3 or abs(a[4] - b[4]) > 2.5 for i, a in enumerate(l) for b in l[:i])
    # the same trip with two houses: one beside the way, one far from it
    x, y = map(int, town.square(la(300), -98.1)); a, b = town.corner(x, y); c, e = town.corner(x + 1, y + 1); h = d / 'town'; h.mkdir(); at = lambda m, off: ((-98.1 + off / 83020 - b) / (e - b), (a - la(m)) / (a - c)); box = lambda m, off: [at(m - 14, off - 9), at(m - 14, off + 9), at(m + 14, off + 9), at(m + 14, off - 9)]
    np.savez(h / f'{x}-{y}.npz', pts=np.array(box(300, 30) + box(300, 700), np.float32), start=np.array([0, 4, 8]), tri=np.array([[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7]]), low=np.zeros(2, np.float32), high=np.array([8, 5], np.float32), who=np.array([1, 2])); q = World(d, houses=h); g = q.home
    assert (x, y) in q.squares and q.meshes['town'][2] == 40 and g['t'][0] < 1e4 and g['t'][1] == NEVER and len(g['tints'][0]) > 2 and abs(g['at'][0, 0] - 30) < 1; v = np.frombuffer(q.meshes['wifi'][0], np.float32).reshape(-1, 11); assert np.isclose(v[:, 8], g['foot'][0] + 8).sum() == len(g['tints'][0]) * (len(v) // 60)  # they grow from its roof
    for k, (v, i, n) in [*w.meshes.items(), *q.meshes.items()]: assert len(v) == n * 44 and (not n or np.frombuffer(i, np.uint32).max() < n and np.isfinite(np.frombuffer(v, np.float32)).all()), k
    (d / 'Drives/drive-b.csv').write_text('\n'.join([r[0], 'cc:1,Early,[ESS],1970-01-04 05:44:00,6,-40,%.6f,-98.1,200,5,WIFI' % la(10)])); q = World(d); assert REAL < q.t0 < w.t0 and (np.diff(q.ft) >= 0).all() and min(q.things, key=lambda k: k[2] if isinstance(k[2], float) else 1e18) is not None and q.t0 + q.ft[-1] == w.t0 + w.ft[-1], (q.t0, w.t0)  # a clock that was never set
    print('intel ok')


if __name__ == '__main__':
    import time, link
    demo(); t = time.time(); w = World(link.DATA, link.PHOTOS, link.HOME / 'town'); print(round(time.time() - t, 2), 's;', {k: m[2] for k, m in w.meshes.items()}, 'corners;', {k: len(v) for k, v in w.sorted.items()}, 'km', round(w.length / 1000, 1), 'trips', len(w.trip_at), 'pictures placed', sum(p['x'] is not None for p in w.pictures), 'of', len(w.pictures), 'streets named', sum(map(bool, w.street_at)), 'of', len(w.street_at))
