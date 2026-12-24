"""Turns OpenStreetMap files (.osm.pbf, one per state or country, free from download.geofabrik.de) into the phone's offline map, and copies it over.
usage: deck/.venv/bin/python deck/region.py colorado-latest.osm.pbf [another.osm.pbf ...] [--phone]
Beside each file belongs its border, colorado.poly, from the same page. Without --phone the squares are only written to build/maps/area.
A square is 0.05 degrees each way, in the format of vela-rs/vela-gfx/src/streets.rs. Without files it checks itself. More: docs/MAPS.md"""
import io, os, re, struct, subprocess, sys, tarfile, time, zlib
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path
import numpy as np
STEP, SPAN = .05, .15; OUT = Path(__file__).resolve().parent.parent / 'build/maps/area'
ROADS = dict(motorway=0, trunk=1, primary=1, secondary=2, tertiary=2, residential=3, unclassified=3, living_street=3) | {k + '_link': 2 for k in ('motorway', 'trunk', 'primary', 'secondary', 'tertiary')}
KINDS = {'highway': ROADS, 'railway': dict(rail=4), 'waterway': dict(river=5, canal=5, stream=5), 'natural': dict(water=6, wood=7), 'leisure': dict(park=7, golf_course=7, nature_reserve=7), 'landuse': dict(forest=7, cemetery=7)}
PLACES = dict(city=9, town=9, village=8, suburb=8, neighbourhood=8, hamlet=8)

def fields(b):
    """The parts of one protocol-buffer message: number and value, a varint as int, the rest as bytes."""
    i, n = 0, len(b)
    def num():
        nonlocal i; v = s = 0
        while True:
            c = b[i]; i += 1; v |= (c & 127) << s; s += 7
            if c < 128: return v
    while i < n:
        k = num(); w = k & 7
        if w == 0: yield k >> 3, num()
        elif w == 2: l = num(); yield k >> 3, b[i:i + l]; i += l
        else: l = {1: 8, 5: 4}[w]; yield k >> 3, b[i:i + l]; i += l
def nums(b, sign=False):
    """A packed list of varints, all at once."""
    a = np.frombuffer(b, np.uint8)
    if not len(a): return np.zeros(0, np.int64)
    end = np.flatnonzero(a < 128); start = np.concatenate([[0], end[:-1] + 1]); at = np.arange(end[-1] + 1) - np.repeat(start, end - start + 1)
    v = np.add.reduceat((a[:end[-1] + 1] & 127).astype(np.uint64) << (7 * at).astype(np.uint64), start)
    return (v >> np.uint64(1)).astype(np.int64) ^ -(v & np.uint64(1)).astype(np.int64) if sign else v.astype(np.int64)

def blobs(path):
    with open(path, 'rb') as f:
        while h := f.read(4):
            d = dict(fields(f.read(struct.unpack('>I', h)[0])))
            if d[1] == b'OSMData': yield path, f.tell(), d[3]
            f.seek(d[3], 1)
def opened(at):
    with open(at[0], 'rb') as f: f.seek(at[1]); d = dict(fields(f.read(at[2])))
    b = zlib.decompress(d[3]) if 3 in d else d[1]; words, groups, grain, la, lo = [], [], 100, 0, 0
    for k, v in fields(b):
        if k == 1: words = [x for _, x in fields(v)]
        elif k == 2: groups.append(v)
        elif k == 17: grain = v
        elif k in (19, 20): v = v - (1 << 64) if v >> 63 else v; la, lo = (v, lo) if k == 19 else (la, v)
    return words, groups, grain, la, lo
def ways(at):
    """The ways worth drawing: kind, name, and the numbers of their points."""
    words, groups, *_ = opened(at); key = {i: KINDS[w.decode()] for i, w in enumerate(words) if w.decode('utf-8', 'replace') in KINDS}; name = words.index(b'name') if b'name' in words else -1; out = []
    for g in groups:
        for k, w in fields(g):
            if k != 3: continue
            d = dict(fields(w)); kind = title = None
            if 2 not in d or 8 not in d: continue
            for a, v in zip(nums(d[2]).tolist(), nums(d[3]).tolist()):
                if a in key: k2 = key[a].get(words[v].decode('utf-8', 'replace')); kind = k2 if kind is None or k2 is not None and k2 < kind else kind
                elif a == name: title = words[v]
            if kind is not None: out.append((kind, clean(title), np.cumsum(nums(d[8], True))))
    return out
def clean(n): return ''.join(c for c in (n or b'').decode('utf-8', 'replace') if c.isprintable() and c not in '"\\')[:40].encode()
def points(at):
    """Where the wanted points are, and the names of places."""
    words, groups, grain, la0, lo0 = opened(at); ids, las, los, names = [], [], [], []; place = words.index(b'place') if b'place' in words else -1; name = words.index(b'name') if b'name' in words else -1
    for g in groups:
        for k, d in fields(g):
            if k != 2: continue
            d = dict(fields(d)); i = np.cumsum(nums(d[1], True)); la = (la0 + grain * np.cumsum(nums(d[8], True))) * 1e-9; lo = (lo0 + grain * np.cumsum(nums(d[9], True))) * 1e-9; j = np.searchsorted(NEED, i); j[j == len(NEED)] = 0; m = NEED[j] == i if len(NEED) else np.zeros(len(i), bool); ids.append(i[m]); las.append(la[m]); los.append(lo[m])
            if place >= 0 and 10 in d:
                kv = nums(d[10]).tolist(); p = 0  # keys and values in turn, a zero after each node
                if place not in kv: continue
                n = 0; tags = {}
                while p < len(kv):
                    if kv[p] == 0:
                        if place in tags and name in tags and (q := PLACES.get(words[tags[place]].decode('utf-8', 'replace'))): names.append((q, clean(words[tags[name]]), la[n], lo[n]))
                        n += 1; tags = {}; p += 1
                    else: tags[kv[p]] = kv[p + 1]; p += 2
    c = lambda v: np.concatenate(v) if v else np.zeros(0)
    return c(ids).astype(np.int64), c(las), c(los), names
def need(n): global NEED; NEED = n

def lay(squares, kind, name, la, lo):
    """Puts one line, outline or name into every square it passes: the points as steps of 25 cm within the square and its neighbours."""
    head = bytes([kind, len(name)]) + name
    for y, x in set(zip(np.floor(la / STEP).astype(int).tolist(), np.floor(lo / STEP).astype(int).tolist())):
        a = np.round((la - (y - 1) * STEP) / SPAN * 65535); b = np.round((lo - (x - 1) * STEP) / SPAN * 65535); inside = (a >= 0) & (a <= 65535) & (b >= 0) & (b <= 65535); q = np.stack([a, b], -1)
        if kind in (6, 7) or inside.all(): runs = [np.clip(q, 0, 65535)]
        else: cut = np.flatnonzero(np.diff(inside.astype(int))) + 1; runs = [r for r, i in zip(np.split(q, cut), np.split(inside, cut)) if i[0]]
        for r in runs:
            if kind >= 8 or 1 < len(r) < 65536: squares[y, x] += [head, struct.pack('<H', len(r)), r.astype('<u2').tobytes()]
def make(paths):
    t = time.time(); all = [b for p in paths for b in blobs(p)]; squares = defaultdict(list)
    with Pool() as pool: w = [x for part in pool.imap(ways, all, 4) for x in part]
    if not w: return squares
    print(f'{len(w):,} roads, rivers and parks', flush=True); n = np.unique(np.concatenate([x[2] for x in w]))
    with Pool(initializer=need, initargs=(n,)) as pool: got = list(pool.imap(points, all, 4))
    ids = np.concatenate([g[0] for g in got]); o = np.argsort(ids, kind='stable'); ids = ids[o]; la = np.concatenate([g[1] for g in got])[o]; lo = np.concatenate([g[2] for g in got])[o]
    for kind, name, refs in w:
        j = np.searchsorted(ids, refs); j[j == len(ids)] = 0; j = j[ids[j] == refs]  # points beyond the edge of the file are not in it
        if len(j) > 1: lay(squares, kind, name, la[j], lo[j])
    for g in got:
        for kind, name, a, o in g[3]: lay(squares, kind, name, np.array([a]), np.array([o]))
    print(f'{len(squares):,} squares in {time.time() - t:.0f} s', flush=True); return squares
def border(path):
    """Where a file ends: colorado.poly for colorado-latest.osm.pbf. Lines around the region, and around holes in it."""
    p = Path(path); p = p.with_name(re.sub(r'(-latest|-\d{6})?\.osm\.pbf$', '', p.name) + '.poly')
    if not p.is_file(): sys.exit(f'{p.name} is missing. It says where {Path(path).name} ends, and is linked on the same page. Put it in {p.parent.resolve()}')
    return lines(p.read_text())
def lines(text):
    rings = []
    for l in text.splitlines()[1:]:
        w = l.split()
        if len(w) == 2: rings[-1].append((float(w[1]), float(w[0])))
        elif w and w[0] != 'END': rings.append([])
    return rings
def covered(squares, borders):
    """Those the files cover to the last corner. The phone keeps a square for good, so one that a file cuts through would stay half empty; left out, the phone fetches it by itself.
    Files may complete each other. ponytail: 8 x 8 points a square, so a corner cut by less than 700 m can slip through"""
    k = sorted(squares); y, x = np.array(k, float).reshape(-1, 2).T[:, :, None] * STEP; g = np.linspace(.001, .999, 8) * STEP; la = (y + np.repeat(g, 8)).ravel(); lo = (x + np.tile(g, 8)).ravel(); ok = np.zeros(len(la), bool)
    for rings in borders:
        i = np.zeros(len(la), bool)
        for r in rings:
            for (a, b), (c, d) in zip(r, r[1:] + r[:1]):
                if a != c: i ^= ((a > la) != (c > la)) & (lo < (d - b) * (la - a) / (c - a) + b)
        ok |= i
    return {q: squares[q] for q, o in zip(k, ok.reshape(-1, 64).all(1)) if o}
def check():
    a = lines('a\n1\n 9.5 47.0\n 9.72 47.0\n 9.72 47.2\n 9.5 47.2\n 9.5 47.0\nEND\n!2\n 9.61 47.11\n 9.64 47.11\n 9.64 47.14\nEND\nEND\n'); b = lines('b\n1\n 9.72 47.0\n 9.8 47.0\n 9.8 47.2\n 9.72 47.2\nEND\nEND\n')
    s = {(y, x): 0 for y in range(939, 945) for x in range(189, 197)}; one = {(y, x) for y in range(940, 944) for x in range(190, 194)} - {(942, 192)}
    assert set(covered(s, [a])) == one, 'cut by the border or by a hole'; assert set(covered(s, [a, b])) == one | {(y, x) for y in range(940, 944) for x in (194, 195)}, 'two files that meet'; assert covered({}, [a]) == {}
    assert nums(bytes([1, 0xac, 2, 3]), True).tolist() == [-1, 150, -2]
def send(squares, to='/var/vault/maps/area'):
    """Copies what the phone does not have yet, in small helpings: its USB port sometimes stops for some seconds under load. Run it again to carry on."""
    import link
    at = link.address()
    if not at or not link.KNOWN.exists() and not link.identity(): sys.exit('The phone does not answer. Connect it by USB, unlock it and try again.')
    for wait in (0, 2, 5, 10, 20, 30):
        time.sleep(wait); r = link.ssh(at, f'grep -q " /var/vault " /proc/mounts && mkdir -p {to} && ls {to}'); there = set(r.stdout.decode().split()); left = [k for k in sorted(squares) if f'{k[0]}_{k[1]}.map' not in there]
        if r.returncode: continue
        if not left: return print(f'All {len(squares):,} squares are on the phone')
        for n in range(0, len(left), 60):
            b = io.BytesIO()
            with tarfile.open(fileobj=b, mode='w') as t:
                for k in left[n:n + 60]: d = b'AMAP1' + b''.join(squares[k]); i = tarfile.TarInfo(f'{k[0]}_{k[1]}.map'); i.size = len(d); i.mtime = int(time.time()); t.addfile(i, io.BytesIO(d))
            try: ok = link.ssh(at, f'cat > /run/region.tar && cd {to} && tar xf /run/region.tar; e=$?; rm -f /run/region.tar; exit $e', input=b.getvalue(), timeout=120).returncode == 0
            except subprocess.TimeoutExpired: ok = False
            if not ok: break
            print(f'{min(n + 60, len(left)):,} of {len(left):,} copied', end='\r', flush=True)
    sys.exit('The copy was cut off. Run the same command again: it carries on where it stopped.')
if __name__ == '__main__':
    files = [a for a in sys.argv[1:] if a != '--phone']
    if not files: check(); sys.exit(__doc__)
    if gone := [f for f in files if not os.path.isfile(f)]: sys.exit('Not found: ' + ', '.join(gone))
    b = [border(f) for f in files]; all = make(files); s = covered(all, b); print(f'{len(all) - len(s):,} at the edge are not whole and left out. The phone fetches those by itself'); OUT.mkdir(parents=True, exist_ok=True)
    for (y, x), v in s.items(): (OUT / f'{y}_{x}.map').write_bytes(b'AMAP1' + b''.join(v))
    print(f'{sum(len(b) for v in s.values() for b in v) / 1e6:.1f} MB in {OUT}')
    if '--phone' in sys.argv: send(s)
