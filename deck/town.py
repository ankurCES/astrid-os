"""Buildings with their heights around the ways travelled, from Overture Maps (OpenStreetMap first, other open outlines where it has none; ODbL). Read in squares of about two kilometres out of one large archive on the web and kept here. The server sees which squares are read, nothing else."""
import bisect, gzip, math, re, struct, urllib.request, zlib
from pathlib import Path
import numpy as np

STORE, Z = 'https://overturemaps-extras-us-west-2.s3.us-west-2.amazonaws.com/', 14
CREDIT = '\u00a9 OpenStreetMap contributors, Overture Maps Foundation'
LOW = dict(shed=2.6, garage=3, garages=3, carport=2.6, house=5.5, detached=5.5, residential=6, apartments=10, office=12, hotel=16, hospital=16, warehouse=9, retail=6.5, commercial=8, church=10, school=7)  # metres, where no height is known

def square(la, lo): n = 2 ** Z; return np.floor((np.asarray(lo) + 180) / 360 * n).astype(int), np.floor((1 - np.arcsinh(np.tan(np.radians(la))) / math.pi) / 2 * n).astype(int)
def corner(x, y): n = 2 ** Z; return np.degrees(np.arctan(np.sinh(math.pi * (1 - 2 * np.asarray(y, float) / n)))), np.asarray(x, float) / n * 360 - 180

# --- the archive (PMTiles 3)
def vint(b, i):
    r = s = 0
    while True:
        c = b[i]; i += 1; r |= (c & 127) << s; s += 7
        if c < 128: return r, i
def directory(b):
    n, i = vint(b, 0); at, run, size, off = [], [], [], []; last = 0
    for _ in range(n): v, i = vint(b, i); last += v; at.append(last)
    for k in (run, size):
        for _ in range(n): v, i = vint(b, i); k.append(v)
    for k in range(n): v, i = vint(b, i); off.append(off[-1] + size[k - 1] if v == 0 and k else v - 1)
    return at, run, size, off
def number(z, x, y):
    """The place of a square along the archive's curve."""
    out, s = (4 ** z - 1) // 3, 2 ** (z - 1)
    while s:
        rx, ry = int(x & s > 0), int(y & s > 0); out += s * s * ((3 * rx) ^ ry)
        if not ry:
            if rx: x, y = s - 1 - (x & (s - 1)), s - 1 - (y & (s - 1))
            x, y = y, x
        s //= 2
    return out

class Archive:
    def __init__(self):
        new = max(re.findall(r'<Prefix>(tiles/\d[^<]*/)</Prefix>', self.load(STORE + '?list-type=2&prefix=tiles/&delimiter=/').decode())); self.url = STORE + new + 'buildings.pmtiles'; h = self.get(0, 127)
        if h[:8] != b'PMTiles\x03' or h[97] != 2 or h[101] < Z: raise ValueError('The archive of buildings has changed.')
        self.q = struct.unpack('<11Q', h[8:96]); self.known = {}
    def load(self, url, **h): return urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=30).read()
    def get(self, a, n): b = self.load(self.url, Range=f'bytes={a}-{a + n - 1}'); assert len(b) == n; return b
    def tile(self, x, y):
        t, (a, n) = number(Z, x, y), self.q[:2]
        for _ in range(4):
            c = self.known.get(a) or self.known.setdefault(a, directory(gzip.decompress(self.get(a, n)))); k = bisect.bisect_right(c[0], t) - 1
            if k < 0: return b''
            if c[1][k]: return self.get(self.q[6] + c[3][k], c[2][k]) if t < c[0][k] + c[1][k] else b''
            a, n = self.q[4] + c[3][k], c[2][k]
        return b''

# --- one square (Mapbox vector tile)
def fields(b):
    i = 0
    while i < len(b):
        k, i = vint(b, i); w = k & 7
        if w == 0: v, i = vint(b, i)
        else: n, i = vint(b, i) if w == 2 else ({5: 4, 1: 8}[w], i); v = b[i:i + n]; i += n
        yield k >> 3, v
def ints(b):
    i, out = 0, []
    while i < len(b): v, i = vint(b, i); out.append(v)
    return out
def rings(g):
    x = y = i = 0; out = []
    while i < len(g):
        c, n = g[i] & 7, g[i] >> 3; i += 1
        if c == 1: out.append([])
        if c == 7: continue
        for _ in range(n): x += (g[i] >> 1) ^ -(g[i] & 1); y += (g[i + 1] >> 1) ^ -(g[i + 1] & 1); i += 2; out[-1].append((x, y))
    return out
def area(p): x, y = p[:, 0], p[:, 1]; return float(np.dot(x, np.roll(y, -1)) - np.dot(np.roll(x, -1), y)) / 2
def inside(p):
    """The part of an outline within its own square: the squares overlap a little, and a house on the seam would stand there twice."""
    for k in (0, 1):
        for keep, edge in ((lambda v: v >= 0, 0.0), (lambda v: v <= 1, 1.0)):
            out = []
            for a, b in zip(p, np.roll(p, -1, 0)):
                if keep(a[k]): out.append(a)
                if keep(a[k]) != keep(b[k]): c = a + (b - a) * (edge - a[k]) / (b[k] - a[k]); c[k] = edge; out.append(c)
            p = np.array(out)
            if len(p) < 3: return p
    return p
def ears(p):
    """Cuts an outline (turning left) into triangles."""
    p = [tuple(q) for q in p.tolist()]; left, out = list(range(len(p))), []; turn = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]); k = tries = 0
    while len(left) > 3 and tries <= len(left):
        i, j, l = left[k - 1], left[k], left[(k + 1) % len(left)]; a, b, c = p[i], p[j], p[l]
        if turn(a, b, c) > 0 and not any(turn(a, b, p[m]) >= 0 and turn(b, c, p[m]) >= 0 and turn(c, a, p[m]) >= 0 for m in left if p[m] not in (a, b, c)): out.append((i, j, l)); del left[k]; tries = 0
        elif turn(a, b, c) == 0: del left[k]; tries = 0
        else: k += 1; tries += 1
        k %= len(left)
    return out + ([tuple(left)] if len(left) == 3 else [])
def read(b):
    """The buildings of a square: points (0 to 1 across it), where each outline starts, the triangles of its roof, and its lower and upper height."""
    b = gzip.decompress(b) if b[:2] == b'\x1f\x8b' else b; found = {}
    for f, l in fields(b):
        if f != 3: continue
        l = list(fields(l)); name = next(v for k, v in l if k == 1).decode(); keys = [v.decode() for k, v in l if k == 3]; size = next((v for k, v in l if k == 5), 4096); vals = []
        for k, v in l:
            if k == 4: vals += [w.decode() if q == 1 else struct.unpack('<f', w)[0] if q == 2 else struct.unpack('<d', w)[0] if q == 3 else (w >> 1) ^ -(w & 1) if q == 6 else w for q, w in fields(v)]
        for k, v in l:
            if k == 2: g = dict((q, w) for q, w in fields(v)); t = ints(g.get(2, b'')); found.setdefault(name, []).append(({keys[a]: vals[c] for a, c in zip(t[::2], t[1::2])}, rings(ints(g.get(4, b''))), size))
    parts = {d.get('building_id') for d, *_ in found.get('building_part', [])}; pts, start, tri, low, high, who = [], [0], [], [], [], []
    for d, rs, size in [q for q in found.get('building', []) if q[0].get('id') not in parts] + found.get('building_part', []):
        if d.get('is_underground'): continue
        h = d.get('height') or (d.get('num_floors') or 0) * 3.2 or LOW.get(d.get('class'), 5.5); lo = min(d.get('min_height') or 0, h - .5)
        for r in rs:
            p = np.array(r, float); a = area(p) if len(p) > 2 else 0
            if a <= 0: continue  # ponytail: courtyards (turning the other way) get a roof; cut them out if it ever shows
            p = inside(p / size)
            if len(p) < 3: continue
            n = start[-1]; tri += [(n + i, n + j, n + k) for i, j, k in ears(p)]; pts.append(p); start.append(n + len(p)); low.append(lo); high.append(h); who.append(zlib.crc32(str(d.get('id')).encode()))
    return dict(pts=np.concatenate(pts).astype(np.float32) if pts else np.zeros((0, 2), np.float32), start=np.array(start, np.int32), tri=np.array(tri, np.int32).reshape(-1, 3), low=np.array(low, np.float32), high=np.array(high, np.float32), who=np.array(who, np.int64))

# --- what is kept
def needed(la, lo):
    """The squares a way runs through, and the ones next to it where it comes within half a kilometre."""
    d = .0045; k = d / np.cos(np.radians(la)); return sorted({(int(a), int(b)) for i in (-1, 0, 1) for j in (-1, 0, 1) for a, b in zip(*square(la + i * d, lo + j * k))})
def fetch(home, want, said=lambda i, n: None):
    """Gets the squares that are not here yet. True when there are new ones."""
    home = Path(home); want = [q for q in want if not (home / f'{q[0]}-{q[1]}.npz').exists()]
    if not want: return False
    home.mkdir(parents=True, exist_ok=True); home.chmod(0o700); a = Archive()
    for i, (x, y) in enumerate(want):
        said(i, len(want)); f = home / f'{x}-{y}.npz'; t = f.with_suffix('.part'); b = a.tile(x, y)
        with open(t, 'wb') as o: np.savez_compressed(o, **read(b))
        t.replace(f)
    return True
def load(home, want):
    """All buildings of these squares as latitude, longitude and heights: (la, lo, start, tri, low, high, who). Two pieces of one house, cut by a seam, have the same `who`."""
    la, lo, start, tri, low, high, who, n = [], [], [np.zeros(1, int)], [], [], [], [], 0
    for x, y in want:
        f = Path(home) / f'{x}-{y}.npz'
        if not f.exists(): continue
        try: q = np.load(f); p = q['pts']; who.append(q['who']); a, b = corner(x + p[:, 0].astype(float), y + p[:, 1].astype(float))
        except Exception: f.unlink(missing_ok=True); continue  # damaged: fetched anew the next time
        la.append(a); lo.append(b); start.append(q['start'][1:].astype(int) + n); tri.append(q['tri'] + n); low.append(q['low']); high.append(q['high']); n += len(p)
    j = lambda v, e: np.concatenate(v) if v else e
    return j(la, np.zeros(0)), j(lo, np.zeros(0)), np.concatenate(start), j(tri, np.zeros((0, 3), int)), j(low, np.zeros(0)), j(high, np.zeros(0)), j(who, np.zeros(0, int))


def demo():
    import tempfile
    def v(n):
        o = b''
        while n > 127: o += bytes([n & 127 | 128]); n >>= 7
        return o + bytes([n])
    s = lambda f, b: v(f << 3 | 2) + v(len(b)) + b; z = lambda n: v(n << 1 if n >= 0 else -n * 2 - 1); shape = lambda p: v(9) + z(p[0][0]) + z(p[0][1]) + v((len(p) - 1) << 3 | 2) + b''.join(z(b[0] - a[0]) + z(b[1] - a[1]) for a, b in zip(p, p[1:])) + v(15)
    L = [(0, 0), (200, 0), (200, 100), (100, 100), (100, 200), (0, 200)]; layer = lambda n, *f: s(3, s(1, n) + b''.join(f) + s(3, b'height') + s(3, b'id') + s(3, b'building_id') + s(4, v(3 << 3 | 1) + struct.pack('<d', 20.0)) + s(4, s(1, b'a')) + s(4, s(1, b'b')) + v(5 << 3) + v(4096)); one = lambda t, p: s(2, s(2, bytes(t)) + s(4, shape(p)))
    q = read(gzip.compress(layer(b'building', one([0, 0, 1, 1], L), one([1, 2], [(300, 0), (400, 0), (400, 100), (300, 100)])) + layer(b'building_part', one([2, 2, 0, 0], L[:1] + [(50, 0), (50, 50), (0, 50)]))))
    assert q['high'].tolist() == [20, 20] and q['low'].tolist() == [0, 0] and q['start'].tolist() == [0, 6, 10], q  # the second building gives way to its part
    a = inside(np.array([(.5, .5), (1.5, .5), (1.5, .7), (.5, .7)])); assert abs(area(a) - .1) < 1e-9 and a.max() == 1 and len(inside(np.array([(2., 2), (3, 2), (3, 3)]))) == 0; p = np.array(L, float); t = ears(p); assert len(t) == 4 and sum(abs(area(p[list(k)])) for k in t) == area(p) == 30000; star = np.array([(math.cos(a) * r, math.sin(a) * r) for a, r in zip(np.arange(40) * math.pi / 20, [9, 4] * 20)]); assert abs(sum(area(star[list(k)]) for k in ears(star)) - area(star)) < 1e-6
    assert number(1, 1, 0) == 4 and number(2, 0, 0) == 5 and number(3, 7, 0) == 84 and sorted(number(3, x, y) for x in range(8) for y in range(8)) == list(range(21, 85)); x, y = square(41.75, -88.15); a, b = corner(x + .5, y + .5); assert square(a, b) == (x, y) and abs(a - 41.75) < .02 and len(needed(np.array([41.75]), np.array([-88.15]))) <= 4
    d = Path(tempfile.mkdtemp()); np.savez(d / f'{x}-{y}.npz', **q); (d / f'{x + 1}-{y}.npz').write_bytes(b'broken'); r = load(d, [(int(x), int(y)), (int(x) + 1, int(y))]); assert len(r[0]) == 10 and r[2].tolist() == [0, 6, 10] and not (d / f'{x + 1}-{y}.npz').exists() and not fetch(d, [(int(x), int(y))]); print('town ok')
if __name__ == '__main__': demo()
