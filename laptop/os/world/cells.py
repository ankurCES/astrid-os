"""The table: world.db, made new from the folders (cut.py) whenever they say something else, in a process of its own (`cells.py HOME TOWNS`) whose memory is gone again afterwards. It may be deleted at any time.
Every line has the machine it came from, and nothing joins two machines but `lead`, two of them on one drive. Positions are metres from a fixed middle, x to the east and y to the south."""
import base64, bisect, collections, contextlib, json, math, os, resource, sqlite3, struct, sys, time, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cut

TOWNS = '/usr/share/astrid/pieces/places.txt'
FIRST = {'middle': None, 'next': 1, 'places': {}, 'columns': {}}        # places: {NUMBER:[LAT,LON]}, columns: {NUMBER:[LEVEL,A,B]}
R, NEAR, PAUSE, DRIVE = 44, cut.NEAR, 900, 805        # metres from the middle of a column to its corner on the lowest ground, times 5 for each further one; the same place; seconds without moving that end a drive; half a mile
WIDTH = {0: 20, 1: 16, 2: 11, 3: 6, 4: 6, 5: 40, 6: 40}        # of the kinds in the phone's maps: motorway, main road, through road, street, railway, stream, water. 7 is green, 8 the name of a place, 9 of a town
NAMES = {'phone': 'Phone', 'zero': 'Zero', 'uconsole': 'uConsole', 'laptop': 'This computer', 'cardputer': 'Cardputer'}
TABLES = '''
CREATE TABLE facts(machine TEXT, t INT, day TEXT, k TEXT, x REAL, y REAL, v REAL, n INT, key INT, cell INT, what TEXT);
CREATE TABLE cells(id INTEGER PRIMARY KEY, level INT, a INT, b INT, x REAL, y REAL, n INT, nets INT, t INT, UNIQUE(level, a, b));
CREATE TABLE days(cell INT, day TEXT, t INT);
CREATE TABLE ways(id INTEGER PRIMARY KEY, machine TEXT, miles REAL, begin INT, end INT, day TEXT, line TEXT, lead INT);
CREATE TABLE visits(place INT, machine TEXT, begin INT, end INT);
CREATE TABLE things(id TEXT PRIMARY KEY, kind TEXT, x REAL, y REAL, good REAL, t INT, battery INT, name TEXT, note TEXT, words TEXT, name_ TEXT, note_ TEXT, words_ TEXT);
CREATE TABLE streets(sq INT, y REAL, ax REAL, ay REAL, bx REAL, by REAL, kind INT, name TEXT);
CREATE TABLE names(kind INT, name TEXT, x REAL, y REAL, size REAL);
CREATE TABLE heard(machine TEXT, day TEXT, kind TEXT, town TEXT, place INTEGER, n INTEGER, level REAL, battery INTEGER);
CREATE TABLE said(name TEXT PRIMARY KEY, value TEXT);'''        # things: with _ what a model gets, without a street and without a position
KIND = zlib.crc32(TABLES.encode()) >> 1        # a table that an older cells.py made is not read


# ---- the ground: hexagons with a corner to the east, and pictures that carry numbers

def cell(x, y, level):
    r = R * 5 ** level; q = x / (1.5 * r); s = y / (math.sqrt(3) * r) - q / 2; a, b, c = round(q), round(s), round(-q - s); da, db, dc = abs(a - q), abs(b - s), abs(c + q + s)
    return (-b - c, b) if da > db and da > dc else (a, -a - c) if db > dc else (a, b)
def middle(a, b, level): r = R * 5 ** level; return 1.5 * r * a, math.sqrt(3) * r * (b + a / 2)
def two(v): return max(0, min(65535, round(v) + 32768))
def png(things, wide):
    """Nine bytes for each thing, three points of colour, `wide` things a line."""
    w = wide * 9; raw = b''.join(things); part = lambda k, d: struct.pack('>I', len(d)) + k + d + struct.pack('>I', zlib.crc32(k + d)); rows = [b'\0' + raw[i:i + w].ljust(w, b'\0') for i in range(0, max(1, len(raw)), w)]
    return base64.b64encode(b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>IIBBBBB', wide * 3, len(rows), 8, 2, 0, 0, 0)) + part(b'IDAT', zlib.compress(b''.join(rows))) + part(b'IEND', b'')).decode()


# ---- the folders

def stamp():
    """Says something else as soon as the folders do."""
    l = [os.path.abspath(__file__), TOWNS, *(f'{cut.HOME}/{n}' for n in ('forgotten', 'yours', 'same')), *(os.path.join(p, n) for p, _, l in os.walk(cut.HOME + '/from') for n in sorted(l))]; out = [str(time.tzname)]
    for p in l:
        with contextlib.suppress(OSError): s = os.stat(p); out.append((p, s.st_size, s.st_mtime_ns))
    return str(zlib.crc32(json.dumps(out).encode())) + f'/{len(out)}'
def load(device, rules):
    """The lines of one device, file by file, so that never all of them are in memory."""
    for d, p in cut.holds():
        if d == device: yield [m for m in map(cut.known, cut.lines(p)) if m and not (rules and cut.gone(m, d, rules))]
days_ = {}
def day(t):
    q = t // 900
    if q not in days_: days_[q] = time.strftime('%Y-%m-%d', time.localtime(t))
    return days_[q]
def dated(d): t = time.strptime(d, '%Y-%m-%d'); return f'{d} {time.strftime("%A %B", t)} {t.tm_mday}'
def thin(l):
    """Points of a way (t, x, y): only where it moved, and none that no car could have reached."""
    out = []
    for t, x, y in l:
        if out:
            far, secs = math.hypot(x - out[-1][1], y - out[-1][2]), t - out[-1][0]
            if far < 30 and secs < 60 or far > 70 * max(secs, 1) and far > 300 and secs < PAUSE: continue
        out.append((t, x, y))
    return out
def apart(p):
    """Cuts the points of one machine into stays, a quarter of an hour in one place, and the ways between: [(from, to)] of each."""
    stays, ways, i, a = [], [], 0, 0
    def end(b): b > a and ways.append((a, b))
    while i < len(p):
        j = i
        while j + 1 < len(p) and p[j + 1][0] - p[j][0] < 16 * PAUSE and math.dist(p[j + 1][1:], p[i][1:]) < .75 * NEAR: j += 1
        if p[j][0] - p[i][0] >= PAUSE: end(i); stays.append((i, j)); i = a = j; continue
        if i + 1 < len(p) and p[i + 1][0] - p[i][0] >= PAUSE: end(i); a = i + 1        # nobody knows what was in between
        i += 1
    end(len(p) - 1); return stays, ways
def mean(l): w = sum(q[2] for q in l); return tuple(sum(q[i] * q[2] for q in l) / w for i in (0, 1))        # of (x, y, weight)
def far(m, whole=False): return f'{max(1, round(m))} mile' + 's' * (m >= 1.5) if whole else f'{m:.0f} miles' if m >= 10 else f'{m:.1f} miles'        # whole for a model: with tenths, three addresses that she knows lead to the door
def length(l): return sum(math.dist(a[1:], b[1:]) for a, b in zip(l, l[1:]))
def when(l, t):
    """Where the way was at this time, if it says so for half an hour around."""
    i = bisect.bisect_left(l, (t,)); a, b = l[max(0, i - 1)], l[min(i, len(l) - 1)]
    if min(abs(t - a[0]), abs(t - b[0])) > 1800: return None
    k = max(0, min(1, (t - a[0]) / max(1, b[0] - a[0]))); return a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k


# ---- what is near

def square(x, y): return round(x / NEAR) * 1000003 + round(y / NEAR)
def around(x, y): return [square(x + i * NEAR, y + j * NEAR) for i in (-1, 0, 1) for j in (-1, 0, 1)]
def street(db, x, y, most=150):
    best = most, ''
    for ax, ay, bx, by, name in db.execute(f"SELECT ax, ay, bx, by, name FROM streets WHERE sq IN ({','.join('?' * 9)}) AND kind < 4 AND name != ''", around(x, y)):
        k = max(0, min(1, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / max(1e-9, (bx - ax) ** 2 + (by - ay) ** 2))); best = min(best, (math.hypot(ax + (bx - ax) * k - x, ay + (by - ay) * k - y), name))
    return best[1]
def town(db, x, y):
    """The town one is in or near to, a large one from further away."""
    r = db.execute('SELECT name FROM names WHERE kind=10 AND abs(x-?1)<60000 AND abs(y-?2)<60000 ORDER BY sqrt((x-?1)*(x-?1)+(y-?2)*(y-?2)) - size LIMIT 1', (x, y)).fetchone(); return r[0] if r else ''
class Near:
    """What a place is called."""
    def __init__(s, db, home, places): s.db, s.own, s.places, s.towns = db, home, places, {}; s.grid = collections.defaultdict(list); [s.grid[q].append((n, p)) for n, p in places.items() for q in around(*p)]
    def home(s, x, y): return bool(s.own) and math.dist((x, y), s.own) < NEAR
    def place(s, x, y): return next((n for n, p in s.grid.get(square(x, y), ()) if math.dist(p, (x, y)) < NEAR), None)
    def town(s, x, y):
        k = round(x / 2000), round(y / 2000)
        if k not in s.towns: s.towns[k] = town(s.db, x, y)
        return s.towns[k]
    def both(s, x, y, own=False):
        """For the person, and for a model, which never gets a street."""
        t = s.town(x, y); t = f'near {t}' if t else 'somewhere without a name'; n = s.place(x, y); return 'at home' if s.home(x, y) and not own else street(s.db, x, y) or t, f'place {n}, {t}' if n else t
def streets(top, flat, heard):
    """The phone's maps: pieces of at most 200 m, only beside a column, and the names of places."""
    pieces, names = {}, {}
    for d in sorted(os.listdir(top)) if os.path.isdir(top) else ():
        for f in sorted(os.listdir(f'{top}/{d}/maps/streets')) if os.path.isdir(f'{top}/{d}/maps/streets') else ():
            m = cut.WANTED.fullmatch(f'maps/streets/{f}')
            if not m: continue
            with open(f'{top}/{d}/maps/streets/{f}', 'rb') as h: b = h.read()
            la0, lo0 = ((int(v) - 1) * .05 for v in f[:-4].split('_')); i = 5; k = .15 / 65535
            while i + 4 <= len(b):
                kind, n = b[i], b[i + 1]; name = b[i + 2:i + 2 + n]; i += 4 + n
                if i > len(b): break
                n = b[i - 2] | b[i - 1] << 8; q = struct.unpack_from(f'<{2 * min(n, (len(b) - i) // 4)}H', b, i); i += n * 4
                if not q or kind == 7 or kind > 9: continue
                p = [flat(la0 + la * k, lo0 + lo * k) for la, lo in zip(q[::2], q[1::2])]; name = cut.flat(name.decode('utf-8', 'replace'))
                if kind > 7: name and names.setdefault((kind, name, round(p[0][0] / 500), round(p[0][1] / 500)), (kind, name, *p[0], 0)); continue
                for (ax, ay), (bx, by) in zip(p, p[1:]):
                    n = math.ceil(math.hypot(bx - ax, by - ay) / NEAR) if abs(bx - ax) + abs(by - ay) < 30000 else 0
                    for j in range(n):
                        l = ax + (bx - ax) * j / n, ay + (by - ay) * j / n, ax + (bx - ax) * (j + 1) / n, ay + (by - ay) * (j + 1) / n; s = square((l[0] + l[2]) / 2, (l[1] + l[3]) / 2)
                        if s in heard: pieces[(*(round(v, 1) for v in l), kind, name)] = s
    return [(s, (q[1] + q[3]) / 2, *q) for q, s in pieces.items()], list(names.values())


# ---- the table

def make():
    os.nice(10); resource.setrlimit(resource.RLIMIT_FSIZE, (resource.getrlimit(resource.RLIMIT_FSIZE)[1],) * 2); T = f'{cut.HOME}/table'; os.makedirs(T, exist_ok=True); new = f'{T}/new.db'; [os.path.exists(new + e) and os.unlink(new + e) for e in ('', '-journal')]
    with cut.alone(): table(sqlite3.connect(new, isolation_level=None))
    os.replace(new, f'{T}/world.db')
def table(db):
    db.executescript(f'PRAGMA user_version={KIND}; PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA temp_store=MEMORY; BEGIN;' + TABLES); mark = stamp(); rules = cut.read('forgotten', []); asked = cut.read('yours', {}); same = cut.read('same', {}); fix = cut.read('places', FIRST); was = json.dumps(fix)
    every = sorted(os.listdir(cut.HOME + '/from'), key=lambda d: (d != 'phone', d)) if os.path.isdir(cut.HOME + '/from') else []; LA = LO = K = 0; ways, last, marks, now, low = {}, {}, [], [], {}
    def flat(la, lo):
        """Metres from the middle. The first point of all is the middle for ever, whatever comes, as the picture remembers what it showed."""
        nonlocal LA, LO, K
        if not K: fix['middle'] = fix['middle'] or [la, lo]; LA, LO = fix['middle']; K = 111195 * math.cos(math.radians(LA))
        return (lo - LO) * K, (LA - la) * 111195
    def line(d, m, p, c):
        """One line for the table, and what it says about its device and its column."""
        t, k, v, n = m['t'], m['k'], m.get('v'), m.get('n'); x, y = p or (None, None); da = day(t); key = n if k == 'net' else square(x / 50 * NEAR, y / 50 * NEAR) if k == 'loud' and p else t; q = last.setdefault(d, [0, None, 12, None, 0])
        if p and d != 'laptop' and t >= q[0]: q[:3] = t, p, m.get('within') or 12
        if v is not None and k in ('moment', 'place', 'drive') and t >= q[4]: q[3:] = v, t
        if c:
            q = low.get(c) or low.setdefault(c, [set(), 0, {}])
            if t > q[1]: q[1] = t
            if t > q[2].get(da, 0): q[2][da] = t
            if k in ('net', 'loud', 'photo'): q[0].add(key if k == 'net' else (k, key))
        return d, t, da, k, x, y, v, n, key, c and square_(c), m.get('is')
    def lines(d):
        way, later = {}, []
        for l in load(d, rules):
            late, seen = {}, {}
            for m in l:
                if not m['at']: later.append(m); continue
                at = tuple(m['at']); q = seen.get(at)
                if not q: p = flat(*at); q = seen[at] = p, cell(*p, 0)
                if m.get('home') and 'within' not in m: marks.append((m['t'], *q[0]))
                # The phone keeps for each network the time it first heard it, but the place where it was loudest, which came later. The last of these times is the nearest to when it was there
                if m['k'] == 'net': late[q[0]] = max(m['t'], late.get(q[0], 0))
                elif 'within' not in m: way[m['t'], *q[0]] = 0
                yield line(d, m, *q)
            way.update({(t, *p): 0 for p, t in late.items()})
        ways[d] = thin(sorted(way))
        if d == 'laptop': now.extend(later)
        for m in later: p = when(ways[d], m['t']) if ways[d] and d != 'laptop' else None; yield line(d, m, p, p and cell(*p, 0))
    square_ = lambda c: c[0] * 100000007 + c[1]        # a column as one number
    for d in every: db.executemany('INSERT INTO facts VALUES(?,?,?,?,?,?,?,?,?,?,?)', lines(d))
    every = [d for d in every if d in last]; db.execute('CREATE INDEX facts_x ON facts(x)'); db.execute('CREATE INDEX facts_t ON facts(t)')
    # ---- home: where on most days of the last two months the devices said that they were in their own network
    home, by = None, collections.defaultdict(set)
    if marks:
        newest = max(marks)[0]; marks = [m for m in marks if m[0] > newest - 60 * 86400]; [by[square(x, y)].add(day(t)) for t, x, y in marks]; best = max(by, key=lambda s: len(by[s]))
        one = next(m[1:] for m in marks if square(*m[1:]) == best); home = mean([(*m[1:], 1) for m in marks if math.dist(m[1:], one) < NEAR])
    # ---- columns
    where = {c: middle(*c, 0) for c in low}; heard = {s for p in where.values() for s in around(*p)}
    id = 0
    for level in range(5):
        up = {}
        for c, (l, t, da) in low.items() if level else ():
            q = up.setdefault(cell(*middle(*c, level - 1), level), [set(), 0, {}]); q[0] |= l; q[1] = max(q[1], t)
            for a, b in da.items(): q[2][a] = max(b, q[2].get(a, 0))
        low = up or low
        db.executemany('INSERT INTO cells VALUES(?,?,?,?,?,?,?,?,?)', [(id + i, level, *c, *middle(*c, level), len(q[0]), sum(type(k) is int for k in q[0]), q[1]) for i, (c, q) in enumerate(low.items())]); db.executemany('INSERT INTO days VALUES(?,?,?)', [(id + i, a, b) for i, q in enumerate(low.values()) for a, b in q[2].items()]); id += len(low)
    fix['columns'] = {n: c for n, c in fix['columns'].items() if db.execute('SELECT 1 FROM cells WHERE level=? AND a=? AND b=?', c).fetchone()}        # nothing stays of a place that was forgotten
    db.execute('CREATE INDEX days_c ON days(cell)'); db.execute('CREATE INDEX days_d ON days(day)')
    # ---- streets and towns
    pieces, names = streets(cut.HOME + '/from', flat, heard); db.executemany('INSERT INTO streets VALUES(?,?,?,?,?,?,?,?)', pieces); db.execute('CREATE INDEX streets_s ON streets(sq)'); db.execute('CREATE INDEX streets_y ON streets(y)')
    wide = {(round(x / 60000) + i, round(y / 60000) + j) for x, y in where.values() for i in (-1, 0, 1) for j in (-1, 0, 1)}
    with contextlib.suppress(OSError), open(TOWNS, encoding='utf-8') as f:
        for l in f if wide else (): n, _, la, lo, size = l.split('|'); x, y = flat(float(la), float(lo)); (round(x / 60000), round(y / 60000)) in wide and names.append((10, n.partition('/')[0], x, y, math.sqrt(float(size) * 2.59e6 / math.pi)))
    db.executemany('INSERT INTO names VALUES(?,?,?,?,?)', names)
    # ---- where somebody stayed, and the ways between
    visits, drives = [], []
    for d, l in ways.items():
        if d == 'laptop' or not l: continue
        stays, trips = apart(l)
        for i, j in stays:
            x, y = mean([(*q[1:], min(PAUSE, max(1, r[0] - q[0]))) for q, r in zip(l[i:j], l[i + 1:j + 1])])        # where most of the time went, and not the last steps to it
            if home and math.dist((x, y), home) < NEAR: continue
            for n, (la, lo) in fix['places'].items():
                if math.dist(flat(la, lo), (x, y)) < NEAR: break
            else: n = str(fix['next']); fix['next'] += 1; fix['places'][n] = [LA - y / 111195, LO + x / K]        # a number stays with its place, as it is written down in addresses
            visits.append((int(n), d, l[i][0], l[j][0]))
        for i, j in trips:
            w = l[i:j + 1]; m = length(w)
            if m >= DRIVE: drives.append((w[0][0], d, m, w))
    fix['places'] = {n: q for n, q in fix['places'].items() if any(v[0] == int(n) for v in visits)}; places = {int(n): flat(*q) for n, q in fix['places'].items()}; db.executemany('INSERT INTO visits VALUES(?,?,?,?)', visits); used, trips = set(), []
    for begin, d, m, w in sorted(drives):
        id = begin - cut.REAL        # seconds since 2020
        while id in used: id += 1
        used.add(id); lead = id
        for o in trips:        # two devices in one car: at the same time in the same places
            a, b = max(begin, o[1]), min(w[-1][0], o[2])
            if o[3] != d and o[0] == o[4] and b - a > .6 * min(w[-1][0] - begin, o[2] - o[1]) and all(math.dist(when(w, t), when(o[5], t)) < 2 * NEAR for t in (a + (b - a) * i / 5 for i in range(1, 5)) if when(w, t) and when(o[5], t)): lead = o[0]; break
        trips.append((id, begin, w[-1][0], d, lead, w, m))
    db.executemany('INSERT INTO ways VALUES(?,?,?,?,?,?,?,?)', [(i, d, round(m / 1609.344, 1), a, b, day(a), json.dumps([[round(x), round(y), t] for t, x, y in w[::math.ceil(len(w) / 400)] + w[-1:]], separators=(',', ':')), lead) for i, a, b, d, lead, w, m in trips])
    # ---- the laptop, from the networks around it that others have met before
    if now: last['laptop'] = here(now, db)
    # ---- names
    called = {q['device']: q['name'] for q in asked.values() if q['yes'] and q['name'] != q['device']}; call = {d: cut.flat(same.get(d) or called.get(d) or NAMES.get(d) or NAMES.get(d.partition('-')[0]) or d) for d in every}; twice = collections.Counter(call.values()); call = {d: f'{n} {d.partition("-")[2]}'.strip() if twice[n] > 1 else n for d, n in call.items()}
    near = Near(db, home, places); both = near.both
    out = []; put = lambda id, kind, p, good, t, battery, name, note, name_, note_, more='': out.append((id, kind, *(p or (None, None)), good if p else None, t or None, battery, name, note, f'{kind} {name} {note} {more}'.lower(), name_, note_, f'{kind} {name_} {note_} {more}'.lower()))
    for d in sorted(set(every) | {'laptop'}): t, p, good, battery, _ = last.get(d, (0, None, 0, None, 0)); n = both(*p) if p else ('No place yet',) * 2; put(f'device/{d}', 'device', p, good, t, battery, call.get(d, NAMES['laptop']), n[0], call.get(d, NAMES['laptop']), n[1], 'laptop' if d == 'laptop' else '')
    for n, p in places.items(): v = [q for q in visits if q[0] == n]; l = sorted({day(q[2]) for q in v}); m = f'{len(l)} visit' + 's' * (len(l) != 1); a, b = both(*p, True); put(f'place/{n}', 'place', p, 40, max(q[3] for q in v), None, a[:1].upper() + a[1:], m, b, m, ' '.join(map(dated, l)))
    for i, a, b, d, lead, w, m in trips:
        if lead == i: n = both(*w[-1][1:]); o = m / 1609.344; m = ' and '.join([call[d], *(call[q[3]] for q in trips if q[4] == i and q[0] != i)]) + ', '; put(f'drive/{i}', 'drive', w[-1][1:], 12, b, None, m + far(o), n[0], m + far(o, True), n[1], 'drives ' + dated(day(a)))
    shots = set()
    for d, t, da, x, y, what in db.execute("SELECT machine, t, day, x, y, what FROM facts WHERE k='photo' ORDER BY t").fetchall():
        id = t - cut.REAL
        while id in shots: id += 1
        shots.add(id); m = [q if q == 'video' else ('an ' if q[0] in 'aeiou' else 'a ') + q for q in what.split(', ') if q]; n = both(x, y) if x is not None else ('No place',) * 2; m = ', '.join(m).capitalize() or 'A photo'; put(f'photo/{id}', 'photo', None if x is None else (x, y), 12, t, None, m, f'{call[d]}, {n[0]}', m, f'{call[d]}, {n[1]}', f'photos picture pictures {dated(da)}')
    db.executemany('INSERT INTO things VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)', out)
    # ---- what a model may ask in its own words
    db.execute('CREATE TEMP TABLE of(cell INTEGER PRIMARY KEY, town TEXT, place INT)'); db.executemany('INSERT INTO of VALUES(?,?,?)', [(square_(c), near.town(*p), near.place(*p)) for c, p in where.items()])
    db.execute("INSERT INTO heard SELECT machine, day, CASE WHEN k IN ('net', 'loud', 'photo') THEN k ELSE 'moment' END kind, town, place, count(DISTINCT key), max(CASE k WHEN 'loud' THEN round(v) END), round(avg(CASE WHEN k NOT IN ('net', 'loud', 'photo') THEN v END)) FROM facts LEFT JOIN of USING(cell) GROUP BY 1, 2, 3, 4, 5")
    db.executemany('INSERT INTO said VALUES(?,?)', [('stamp', mark), ('home', json.dumps(home)), ('call', json.dumps(call)), ('middle', json.dumps(fix['middle']))]); db.execute('COMMIT'); db.close()
    if json.dumps(fix) != was: cut.write('places', fix)
def here(l, db):
    """Where the laptop is: at least two of the networks around it have to be known from one place. A network that was met further apart than 400 m travels itself."""
    last = max(m['t'] for m in l); now = {m['n']: m['v'] for m in l if m['t'] == last}; met = collections.defaultdict(list)
    for n, x, y, v in db.execute(f"SELECT n, x, y, v FROM facts WHERE n IN ({','.join(map(str, now))}) AND x IS NOT NULL"): met[n].append((x, y, 10 ** (max(-110, v or -90) / 20)))
    l = [(*mean(m), 10 ** (now[n] / 25)) for n, m in met.items() if max(math.dist(mean(m), q[:2]) for q in m) < 2 * NEAR]; l = max(([q for q in l if math.dist(p[:2], q[:2]) < 250] for p in l), key=len, default=[])
    return [last, mean(l) if len(l) > 1 else None, 60, None, 0]

if __name__ == '__main__': cut.begin(); cut.HOME, TOWNS = sys.argv[1:]; make()
