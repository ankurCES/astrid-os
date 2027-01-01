"""Things for the wallpaper as clouds of points: a seed goes in, and no two are the same. What shell/shaders/living.vert reads are 15 bytes for each point.
A thing is {"name", "parts": [[SHAPE, COLOR, [x, y, z], [wide, high, deep], [turn x, y, z in degrees], {more}], …], "moves": [{…}]}, as in the engine gen-ascii-game (MIT): that is also how Astrid writes one. No code in it, only numbers, and every one is checked.
SHAPES: box ball cyl cone dome, ring (a hoop that lies flat: wide across, high thick), plate (an outline with a depth), face (a flat piece between corners), lathe (a profile turned round), tube (along a path)
more: "outline" [[x, y], …], "corners" [[x, y, z], …], "profile" [[r, y], …], "path" [[x, y, z], …] and "r" [first, last], "to" another color, "move" 1-4, "phase" 1-255, "loose" 0-1, "leaf" true, "much" how many points it gets
"front": degrees, if it is to be seen from there and only turn a little to both sides. Without it, it turns round and round
moves: {"at": [x, y, z], "axis": [x, y, z], "speed"} with "swing" in degrees, "push" as a length, or neither: then it goes round and round"""
import colorsys, json, math, random, re, struct, sys, zlib
from math import cos, pi, sin, sqrt, tau
SOLID, LEAF, PETAL = 0, 1, 2
WIDE, MOST = 400, 52000        # points in one row of the picture, as in living.vert, and in one thing

def add(a, b, k=1): return (a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k)
def unit(a): l = sqrt(a[0] ** 2 + a[1] ** 2 + a[2] ** 2) or 1; return (a[0] / l, a[1] / l, a[2] / l)
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def ball(R): z, w = R.uniform(-1, 1), R.uniform(0, tau); s = sqrt(1 - z * z); return (s * cos(w), z, s * sin(w))
def color(c): return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))
def mix(a, b, k): return tuple(x + (y - x) * k for x, y in zip(a, b))
def sides(d): u = unit(cross(d, (.3, .1, 1) if abs(d[1]) > .5 else (0, 1, 0))); return u, cross(d, u)

class Cloud:
    def __init__(s, R): s.R, s.all, s.moves, s.sway, s.loose, s.front = R, [], [], 0, 0, None        # front: from where it is seen, in radians. None: it turns round and round
    def put(s, p, n, c, kind=SOLID, move=0, phase=0, loose=0): s.all.append((p, n, c, kind + 4 * move, loose * 255, phase))
    def rod(s, a, b, ra, rb, c, many, c2=None, **kw):
        d = unit(add(b, a, -1)); u, v = sides(d)
        for _ in range(many):
            t, w = s.R.random(), s.R.uniform(0, tau); n = add(tuple(x * cos(w) for x in u), v, sin(w)); s.put(add(tuple(x + (y - x) * t for x, y in zip(a, b)), n, ra + (rb - ra) * t), n, mix(c, c2 or c, s.R.random()), **kw)
    def puff(s, at, r, c, c2, many, flat=.72, kind=LEAF, mid=None, **kw):
        for _ in range(many):
            n = ball(s.R); k = r * (1 - .28 * s.R.random() ** 2) * (1 + .10 * sin(n[0] * 9 + at[0] * 50) * sin(n[1] * 8 + at[1] * 50)); p = (at[0] + n[0] * k, at[1] + n[1] * k * flat, at[2] + n[2] * k)
            s.put(p, unit(add(n, unit(add(p, mid, -1)), .55)) if mid else n, mix(c, c2, s.R.random()), kind, **kw)

# ---- the shapes. Each gives how large it is, and how to take a point and the side it faces
def frustum(a, b, h):        # a cone without its tip: half widths at the foot and at the top
    side, low, up = pi * (a + b) * sqrt(h * h + (a - b) ** 2), pi * a * a, pi * b * b
    def take(R):
        x = R.random() * (side + low + up); w = R.uniform(0, tau)
        if x < side: t = R.random() if abs(a - b) < 1e-6 else (a - sqrt(a * a - R.random() * (a * a - b * b))) / (a - b); r = a + (b - a) * t; return (cos(w) * r, h * (t - .5), sin(w) * r), unit((cos(w) * h, a - b, sin(w) * h))
        top = x >= side + low; r = (b if top else a) * sqrt(R.random()); return (cos(w) * r, h / 2 if top else -h / 2, sin(w) * r), (0, 1 if top else -1, 0)
    return side + low + up, take
def box(x, y, z):
    f = [(y * z, 0), (x * z, 1), (x * y, 2)]
    def take(R):
        k = R.choices((0, 1, 2), [q[0] + 1e-9 for q in f])[0]; p = [R.uniform(-.5, .5) * q for q in (x, y, z)]; s = R.choice((-1, 1)); p[k] = s * (x, y, z)[k] / 2; return tuple(p), tuple(s if i == k else 0 for i in range(3))
    return 2 * (x * y + y * z + x * z), take
def round_(x, y, z, half=False):
    def take(R): n = ball(R); n = (n[0], abs(n[1]), n[2]) if half else n; return (n[0] * x / 2, n[1] * y * (1 if half else .5), n[2] * z / 2), unit((n[0] / max(x, .001), n[1] / max(y, .001), n[2] / max(z, .001)))
    return pi * ((x * y + y * z + x * z) / 3) * (.7 if half else 1), take
def ring(x, y, z):
    def take(R): a, w = R.uniform(0, tau), R.uniform(0, tau); n = (cos(a) * cos(w), sin(w), sin(a) * cos(w)); return (cos(a) * (x - y) / 2 + n[0] * y / 2, n[1] * y / 2, sin(a) * (z - y) / 2 + n[2] * y / 2), n
    return pi * (x + z) / 2 * pi * y, take
def triangles(outline):        # an outline without holes, cut ear by ear
    p = list(outline); turn = 1 if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1])) > 0 else -1; out = []; side = lambda a, b, c: ((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) * turn
    while len(p) > 2:
        for i in range(len(p)):
            a, b, c = p[i - 1], p[i], p[(i + 1) % len(p)]
            if side(a, b, c) >= 0 and not any(side(a, b, q) > 0 and side(b, c, q) > 0 and side(c, a, q) > 0 for q in p if q not in (a, b, c)): out.append((a, b, c)); p.pop(i); break
        else: break
    return out
def plate(x, y, z, outline):
    pts = [(a * x, b * y) for a, b in outline]; tri = triangles(pts); size = [abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) / 2 + 1e-9 for a, b, c in tri]; edge = [(a, b, math.dist(a, b) * z + 1e-9) for a, b in zip(pts, pts[1:] + pts[:1])]; flat, rim = 2 * sum(size), sum(e[2] for e in edge)
    def take(R):
        if R.random() * (flat + rim) < flat and tri:
            a, b, c = R.choices(tri, size)[0]; u, v = R.random(), R.random(); u, v = (1 - u, 1 - v) if u + v > 1 else (u, v); s = R.choice((-1, 1)); return (a[0] + (b[0] - a[0]) * u + (c[0] - a[0]) * v, a[1] + (b[1] - a[1]) * u + (c[1] - a[1]) * v, s * z / 2), (0, 0, s)
        a, b, _ = R.choices(edge, [e[2] for e in edge])[0]; t = R.random(); return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, R.uniform(-.5, .5) * z), unit((b[1] - a[1], a[0] - b[0], 0))
    return flat + rim, take
def face(corners):
    a = corners[0]; tri = [(a, b, c) for b, c in zip(corners[1:], corners[2:])]; n = [cross(add(b, a, -1), add(c, a, -1)) for a, b, c in tri]; size = [sqrt(sum(x * x for x in q)) / 2 + 1e-9 for q in n]
    def take(R): i = R.choices(range(len(tri)), size)[0]; a, b, c = tri[i]; u, v = R.random(), R.random(); u, v = (1 - u, 1 - v) if u + v > 1 else (u, v); return add(add(a, add(b, a, -1), u), add(c, a, -1), v), unit(n[i])
    return sum(size), take
def strip(many, at):        # a row of places, each with its width: a profile that is turned, or a path
    size = [max(1e-9, many(i)) for i in range(len(at) - 1)]; return sum(size), size
def lathe(x, y, z, profile):
    p = [(r, h * y) for r, h in profile]; all, size = strip(lambda i: pi * (p[i][0] + p[i + 1][0]) * (x + z) / 2 * math.dist(p[i], p[i + 1]), p)
    def take(R): i = R.choices(range(len(size)), size)[0]; t, w = R.random(), R.uniform(0, tau); (r, h), (q, k) = p[i], p[i + 1]; r, h, n = r + (q - r) * t, h + (k - h) * t, (k - h, r - q); return (cos(w) * r * x, h, sin(w) * r * z), unit((cos(w) * n[0], n[1], sin(w) * n[0]))
    return all, take
def tube(path, r):
    k = len(path) - 1; wide = lambda i: r[0] + (r[-1] - r[0]) * i / k; all, size = strip(lambda i: tau * wide(i + .5) * math.dist(path[i], path[i + 1]), path)
    def take(R): i = R.choices(range(k), size)[0]; t, w = R.random(), R.uniform(0, tau); d = unit(add(path[i + 1], path[i], -1)); u, v = sides(d); n = add(tuple(q * cos(w) for q in u), v, sin(w)); return add(tuple(a + (b - a) * t for a, b in zip(path[i], path[i + 1])), n, wide(i + t)), n
    return all, take
SHAPES = {'box': lambda s, m: box(*s), 'ball': lambda s, m: round_(*s), 'dome': lambda s, m: round_(*s, half=True), 'cyl': lambda s, m: frustum(s[0] / 2, s[0] / 2, s[1]), 'cone': lambda s, m: frustum(s[0] / 2, .001, s[1]), 'ring': lambda s, m: ring(*s),
          'plate': lambda s, m: plate(*s, m['outline']), 'face': lambda s, m: face(m['corners']), 'lathe': lambda s, m: lathe(*s, m['profile']), 'tube': lambda s, m: tube(m['path'], m.get('r', [.02]))}
def turned(p, t):
    x, y, z = p
    for a, w in enumerate(t):
        if w: c, s = cos(w * pi / 180), sin(w * pi / 180); x, y, z = (x, y * c - z * s, y * s + z * c) if a == 0 else (x * c + z * s, y, z * c - x * s) if a == 1 else (x * c - y * s, x * s + y * c, z)
    return x, y, z
def build(c, parts, many=46000):
    """The parts as points, more of them where there is more to see"""
    made = []
    for q in parts: shape, col, at, size, turn, more = list(q) + [(0, 0, 0), (1, 1, 1), (0, 0, 0), {}][len(q) - 2:]; area, take = SHAPES[shape](size, more); made.append((area * more.get('much', 1), take, color(col), color(more.get('to', col)), at, turn, more))
    all = sum(m[0] for m in made)
    for area, take, a, b, at, turn, more in made:
        for _ in range(max(24, int(many * area / all))): p, n = take(c.R); c.put(add(turned(p, turn), at), turned(n, turn), mix(a, b, c.R.random()), LEAF if more.get('leaf') else SOLID, more.get('move', 0), more.get('phase', 0), more.get('loose', 0))
    return c
def move(at, axis, speed, swing=0, push=0): return {'at': at, 'axis': axis, 'speed': speed, 'swing': swing, 'push': push}

def checked(o):
    """What somebody wrote, as a thing, or ValueError with what is wrong in plain words. Nothing but these words and numbers gets through"""
    def no(x): raise ValueError(x)
    def num(x, a, b, what): return float(x) if type(x) in (int, float) and a <= x <= b else no(f'{what}: a number from {a:g} to {b:g}')
    def nums(x, n, a, b, what): return tuple(num(v, a, b, what) for v in x) if type(x) is list and len(x) == n else no(f'{what}: {n} numbers')
    def rows(x, n, least, what): return [nums(v, n, -4, 4, what) for v in x] if type(x) is list and least <= len(x) <= 64 else no(f'{what}: {least} to 64 rows of {n} numbers')
    def col(x):        # what is too dark for the ground of the night is lifted, in its own tone
        if type(x) is not str or not re.fullmatch(r'#[0-9a-fA-F]{6}', x): no('a color is written as #rrggbb')
        c = color(x); m = max(c); return x if m >= 165 else '#565c68' if m < 24 else '#%02x%02x%02x' % tuple(round(v * 165 / m) for v in c)
    if type(o) is not dict or not o.keys() <= {'name', 'parts', 'moves', 'front'}: no('name, parts, moves and front, nothing else')
    name, parts, moves = o.get('name'), o.get('parts'), o.get('moves', [])
    if type(name) is not str or not re.fullmatch(r"[^\W_][\w '-]{0,39}", name): no('name: one to 40 letters, figures and spaces')
    if type(parts) is not list or not 1 <= len(parts) <= 300: no('parts: 1 to 300')
    if type(moves) is not list or len(moves) > 4: no('moves: four at most')
    out, want = [], {'plate': ('outline', 2, 3), 'face': ('corners', 3, 3), 'lathe': ('profile', 2, 2), 'tube': ('path', 3, 2)}
    for i, q in enumerate(parts):
        here = f'part {i + 1}'
        if type(q) is not list or not 2 <= len(q) <= 6 or q[0] not in SHAPES: no(f'{here}: [shape, color, place, size, turn, more], and the shapes are ' + ' '.join(SHAPES))
        shape, more, m = q[0], q[5] if len(q) > 5 else {}, {}; type(more) is dict or no(here + ': the sixth is an object'); need = want.get(shape); known = {'to', 'move', 'phase', 'loose', 'leaf', 'much'} | ({need[0]} if need else set()) | ({'r'} if shape == 'tube' else set())
        if not more.keys() <= known: no(f'{here}: a {shape} knows {", ".join(sorted(known))}')
        if need: m[need[0]] = rows(more.get(need[0]), need[1], need[2], f'{here}, {need[0]}')
        if 'r' in more: m['r'] = nums(more['r'], 2, 0, 2, here + ', r')
        if 'to' in more: m['to'] = col(more['to'])
        for k, a, b in ('loose', 0, 1), ('much', .1, 20), ('phase', 1, 255): k in more and m.update({k: num(more[k], a, b, f'{here}, {k}')})
        if 'move' in more: m['move'] = int(num(more['move'], 1, len(moves), here + ', move')) if moves else no(here + ': it moves, and there are no moves')
        out.append([shape, col(q[1]), nums(q[2] if len(q) > 2 else [0, 0, 0], 3, -4, 4, here + ', place'), nums(q[3] if len(q) > 3 else [1, 1, 1], 3, 0, 8, here + ', size'), nums(q[4] if len(q) > 4 else [0, 0, 0], 3, -360, 360, here + ', turn'), m | ({'leaf': True} if more.get('leaf') is True else {})])
    went = [move(nums(m.get('at', [0, 0, 0]), 3, -4, 4, 'move, at'), unit(nums(m.get('axis'), 3, -1, 1, 'move, axis')), num(m.get('speed', 1), -3, 3, 'move, speed'), num(m.get('swing', 0), 0, 180, 'move, swing'), num(m.get('push', 0), 0, 1, 'move, push')) if type(m) is dict and m.keys() <= {'at', 'axis', 'speed', 'swing', 'push'} else no('a move has at, axis, speed, and swing or push') for m in moves]
    return {'name': name, 'parts': out, 'moves': went, 'front': None if o.get('front') is None else num(o['front'], -360, 360, 'front') * pi / 180}
def made(R, o): c = build(Cloud(R), o['parts']); c.moves, c.front = o['moves'], o['front']; c.sway = .03 if any(p[5].get('leaf') for p in o['parts']) else 0; c.loose = 1 if any(p[5].get('loose') for p in o['parts']) else 0; return c

def glow(c):
    """The light behind the glass (Glow.qml): the two colors there is most of, and between them always a cool one and a warm one, or a green thing would have a green desktop"""
    bins = {}
    for q in c.all[::7]:
        h, s, v = colorsys.rgb_to_hsv(*(max(0, min(1, x / 255)) for x in q[2])); b = bins.setdefault(round(h * 9) % 9, [0, 0, 0, 0]); k = .05 + s * v
        for i, x in enumerate((*q[2], 1)): b[i] += x * k
    two = [tuple(x / b[3] for x in b[:3]) for b in sorted(bins.values(), key=lambda b: -b[3])[:2]]; tone = lambda t: '#%02x%02x%02x' % tuple(max(0, min(255, round(x))) for x in t)
    return [tone(two[0]), '#3d5a6c', tone(two[-1]), '#7a5a2c']
def points(c):
    """The picture with the numbers, and what has to be known about it. The thing stands on 0, its top comes to 1, and its middle stands above 0"""
    still = [q[0] for q in c.all if q[3] % 4 != PETAL]; low, top = min(p[1] for p in still), max(p[1] for p in still); mx, mz = ((max(p[i] for p in still) + min(p[i] for p in still)) / 2 if c.sway == 0 else 0 for i in (0, 2)); far = max(math.hypot(p[0] - mx, p[2] - mz) for p in still)
    k = 1 / max(top - low, far * 1.15, 1e-3); up = (1 - (top - low) * k) / 2; c.R.shuffle(c.all); raw = bytearray(); at = lambda p: ((p[0] - mx) * k, (p[1] - low) * k + up, (p[2] - mz) * k)
    for p, n, q, kind, loose, phase in c.all[:MOST]: raw += struct.pack('>3H', *(max(0, min(65535, int((x + 2) * 16384))) for x in at(p))) + bytes(max(0, min(255, int(x))) for x in (*q, *((v + 1) * 127.5 for v in n), kind, loose, phase))
    w = WIDE * 15; rows = [b'\0' + raw[i:i + w].ljust(w, b'\0') for i in range(0, len(raw), w)]; part = lambda k, d: struct.pack('>I', len(d)) + k + d + struct.pack('>I', zlib.crc32(k + d))
    return b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>IIBBBBB', WIDE * 5, len(rows), 8, 2, 0, 0, 0)) + part(b'IDAT', zlib.compress(b''.join(rows), 1)) + part(b'IEND', b''), {'count': len(raw) // 15, 'sway': c.sway, 'loose': c.loose, 'front': c.front, 'glow': glow(c),
        'moves': [[[*at(m['at']), -m['push'] * k if m['push'] else m['swing'] * pi / 180], [*m['axis'], m['speed']]] for m in c.moves]}

def drawn(c, wide=78, turn=None):
    """The thing in plain letters, from its front, for who cannot see the screen: Astrid looks at her own work with it"""
    high = wide * 11 // 24; rows = [[(9, ' ')] * wide for _ in range(high)]; w = (c.front or .4) if turn is None else turn; still = [q for q in c.all if q[3] % 4 != PETAL]; low, top = min(q[0][1] for q in still), max(q[0][1] for q in still); far = max(math.hypot(q[0][0], q[0][2]) for q in still); k = 1 / max(top - low, far * 1.15, 1e-3)
    for p, n, q, *_ in still:
        x, y, z = turned(p, (0, w * 180 / pi, 0)); a, _, b = turned(n, (0, w * 180 / pi, 0)); i, j = int(wide / 2 + x * k * high * 2), int((1 - (y - low) * k) * (high - 1)); l = max(0, -.5 * a + .68 * n[1] + .62 * b) * (.3 + .7 * sum(q) / 765)
        if 0 <= i < wide and 0 <= j < high and -z < rows[j][i][0]: rows[j][i] = (-z, '.:-=+*#%@'[min(8, int(l * 11))])
    return '\n'.join(''.join(x for _, x in r).rstrip() for r in rows)
