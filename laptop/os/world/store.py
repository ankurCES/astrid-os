"""The world of Astrid OS: answers where the person's own devices were and what they heard (out/world/DESIGN.md, 4.1). astrid-world.socket starts it at the first question, and it ends when nobody has the world open.

It has no network and sees no key. Whoever is not the picture, a sheet or the shell gets answers without a position and without a street, and nobody gets a name of somebody else, as none is on the disk (cut.py)."""
import collections, contextlib, json, math, os, re, resource, select, socket, sqlite3, struct, subprocess, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cells, cut
from cut import fault, flat

PROC, MOST, QUIET, LONG, DAY = '/proc', 1 << 20, 60, 15, 86400        # bytes in a line; seconds until it ends when nobody needs it, and for a question of `ask`
LOUD = 80        # dB
class No(Exception): """Words for the person."""
def apart(f, *a): threading.Thread(target=f, args=a, daemon=True).start()

def clock(t): return time.strftime('%-I:%M %p', time.localtime(t))
def ago(t): return round((time.mktime(time.localtime()[:3] + (12, 0, 0, 0, 0, -1)) - time.mktime(time.localtime(t)[:3] + (12, 0, 0, 0, 0, -1))) / DAY)        # whole days, also when the clocks change
def spoken(t): n = ago(t); return f'{clock(t)} today' if n <= 0 else time.strftime('%A, ' if n < 7 else '%b %-d, ', time.localtime(t)) + clock(t)
def date(d): t = noon(d); n = ago(t); return 'Today' if n == 0 else time.strftime('%A' if 0 < n < 7 else '%b %-d' if n < 300 else '%b %-d, %Y', time.localtime(t))
def noon(d, hour=12): return time.mktime(time.strptime(f'{d} {hour}', '%Y-%m-%d %H'))
def day(t): return time.strftime('%Y-%m-%d', time.localtime(t))
def many(n, one): return f'{n:,} {one}' + 's' * (n != 1)
def both(l): return ' and '.join(filter(None, (', '.join(l[:-1]), *l[-1:])))


# ---- what is asked for: exact fields, exact kinds. Everything else ends here

def number(v): return type(v) in (int, float) and abs(v) < 1e8
def text(most, pattern='.*'): return lambda v: type(v) is str and len(v) <= most and re.fullmatch(pattern, v, re.ASCII | re.DOTALL) is not None
def is_day(v):
    try: return text(10, r'20\d\d-\d\d-\d\d')(v) and bool(noon(v))
    except (ValueError, OverflowError): return False
FIELDS = {'level': lambda v: type(v) is int and 0 <= v <= 4, 'box': lambda v: type(v) is list and len(v) == 4 and all(map(number, v)) and v[0] < v[2] and v[1] < v[3], 'at': lambda v: type(v) is list and len(v) == 2 and all(map(number, v)), 'day': is_day, 'words': text(200), 'for': text(5, 'model|piece'), 'id': text(80, r'[\w./-]+'), 'yes': lambda v: type(v) is bool,
          'all': lambda v: v is True, 'place': lambda v: type(v) is int and 0 < v < 1 << 53, 'repo': text(200, r'\w[\w.-]{0,98}/\w[\w.-]{0,98}'), 'sql': text(20000), 'machine': text(200, r'.*\S.*')}
EXACT = 'view', 'sheets', 'shell'
WORDS = {w: (who, set(must.split()), set(may.split())) for who, l in {(): (('open', '', 'for'), ('find', 'words', 'for'), ('about', '', 'id level at for'), ('ask', 'sql', '')), EXACT: (('ground', 'level box', 'day words'), ('ways', '', 'day')), ('shell',): (('listen', '', ''),),
         ('sheets',): (('connect', 'repo', ''), ('same', 'id machine', ''), ('yours', 'id yes', ''), ('forget', '', 'day place id all'))}.items() for w, must, may in l}

def understood(line, who):
    def pairs(p):
        if len(dict(p)) != len(p): raise ValueError('a key twice')
        return dict(p)
    try: m = json.loads(line.decode(), object_pairs_hook=pairs)
    except (ValueError, RecursionError): raise No('Not understood') from None
    do = m.pop('do', None) if type(m) is dict else None
    if type(do) is not str or do not in WORDS: raise No('Not understood')
    whose, must, may = WORDS[do]
    if not must <= set(m) <= must | may or not all(FIELDS[k](v) for k, v in m.items()): raise No('Not understood')
    if whose and who not in whose: raise No('Not for you')
    return do, m
def kept(who): return 'piece' if who == 'pieces' else 'model'        # what everybody else gets, whatever they ask for
def caller(sock):
    """By the unit a program runs in. A program of the person can move itself into one of these, and this service cannot ask their systemd: so it is a guard and no wall."""
    pid, uid, _ = struct.unpack('3i', sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    try: u = open(f'{PROC}/{pid}/cgroup').read(9999).rpartition('::')[2].strip()
    except OSError: return ''
    m = re.fullmatch(rf'/user\.slice/user-{uid}\.slice/user@{uid}\.service/(?:[\w.@\\-]+\.slice/)*astrid-(sheets|shell|world-view|pieces)\.service', u, re.ASCII); return m[1].removeprefix('world-') if m else ''


class World:
    def __init__(s): s.lock, s.making, s.asking = threading.RLock(), threading.RLock(), threading.Lock(); s.db = s.no = None; s.mark = ''; s.clients, s.ears, s.busy = set(), {}, set(); s.bell, s.ring = os.pipe(); [os.set_blocking(p, False) for p in (s.bell, s.ring)]

    # ---- the table

    def take(s):
        """Reads the table that is there. None, or one that an older version made: then there is none."""
        with s.lock:
            if s.db: s.db.close()
            s.db = None
            try:
                db = sqlite3.connect(f'file:{cut.HOME}/table/world.db?mode=ro&immutable=1', uri=True, check_same_thread=False, isolation_level=None); db.row_factory = sqlite3.Row
                if db.execute('PRAGMA user_version').fetchone()[0] != cells.KIND: return db.close()
                said = dict(db.execute('SELECT * FROM said')); s.mark, s.home, s.call = said['stamp'], json.loads(said['home']), json.loads(said['call'])
            except sqlite3.Error: return
            s.db = db; s.near = cells.Near(db, s.home, {int(q['id'][6:]): (q['x'], q['y']) for q in s.all("SELECT * FROM things WHERE kind='place'")})
    def renew(s):
        """Makes a new table when the folders say something else, in a process whose memory is gone afterwards. The old one answers meanwhile. Whether there is a new one."""
        with s.making:
            time.tzset(); mark = cells.stamp()
            if s.db and s.mark == mark: return False
            if not s.db: s.take()
            if not s.db or s.mark != mark:
                subprocess.run([sys.executable, '-I', cells.__file__, cut.HOME, cells.TOWNS], stdin=subprocess.DEVNULL, timeout=120, check=True); s.take()
            if not s.db: raise No('The world cannot be read')
            return True
    def came(s):
        """Something was written into the folders: a new table, and whoever has the world open sees it."""
        try:
            if s.renew(): cut.touch('new'); s.no = None
            if (no := cut.read('fetched', {}).get('says', '-')) != s.no: s.no = no; s.tell('open')
            s.news()
        except Exception as e: isinstance(e, No) or fault(e)
        finally: s.busy.discard('came'); os.write(s.ring, b'.')
    def all(s, q, *a):
        with s.lock: return s.db.execute(q, a).fetchall()
    def one(s, q, *a): return next(iter(s.all(q, *a)), None)

    # ---- who speaks with it

    def serve(s, server):
        pipe = f'{cut.HOME}/came'; os.path.exists(pipe) or os.mkfifo(pipe, 0o600); came = os.open(pipe, os.O_RDWR | os.O_NONBLOCK); server.setblocking(False); s.take(); s.wake()
        while True:
            r, _, _ = select.select([server, came, s.bell], [], [], None if s.busy or s.clients - {c for c, (do, _) in s.ears.items() if do == 'listen'} else QUIET)        # whoever only listens does not keep it: a file beside the socket wakes them again (cut.tell)
            if not r: return
            if s.bell in r: os.read(s.bell, 999)
            if came in r: os.read(came, 999); s.wake()
            if server in r:
                try: c, _ = server.accept()
                except OSError: continue
                c.setblocking(True); s.clients.add(c); apart(s.client, c)
    def wake(s): s.busy.add('came'); apart(s.came)
    def client(s, c):
        try:
            c.setsockopt(socket.SOL_SOCKET, socket.SO_SNDTIMEO, struct.pack('ll', 20, 0)); who = caller(c); f = c.makefile('rb')        # who does not listen is let go
            if len(s.clients) > 64: return s.send(c, {'error': 'Too many at once'})
            while l := f.readline(MOST + 1):
                if len(l) > MOST or l[-1:] != b'\n': return s.send(c, {'error': 'That is too long'})
                try:
                    do, m = understood(l, who); s.db or s.renew()
                    if do in ('open', 'listen'):
                        c.setsockopt(socket.SOL_SOCKET, socket.SO_SNDTIMEO, struct.pack('ll', 2, 0))        # the others wait behind one that does not listen
                        how = m.get('for', '') if who in EXACT else kept(who)
                        with s.lock:
                            s.ears[c] = do, how
                            if do == 'open': s.send(c, s.do_open(how))
                        if do == 'listen': s.wake()
                        elif who in EXACT: cut.touch('ask')        # the ways in look whether there is something new
                        os.write(s.ring, b'.'); f.read(1); return        # from here on it only listens
                    s.send(c, s.answer(do, m, who))
                except No as e: s.send(c, {'error': str(e)})
                except OSError: raise
                except Exception as e: fault(e); s.send(c, {'error': 'The world made a mistake, and nothing was done'})
        except OSError: pass
        finally: s.ears.pop(c, None); c.close(); s.clients.discard(c); os.write(s.ring, b'.')
    def answer(s, do, m, who):
        how = m.pop('for', ''); how = how if who in EXACT else kept(who)
        return getattr(s, 'do_' + do)(**({'how': how} if do in ('find', 'about') else {}), **m)
    def send(s, c, m):
        l = json.dumps(m, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8', 'replace') + b'\n'
        if len(l) > MOST: raise No('That is too much at once')
        c.sendall(l)
    def tell(s, to, *what):
        for c, (do, how) in list(s.ears.items()):
            if do != to: continue
            try:
                with s.lock: s.send(c, *what or (s.do_open(how),))
            except OSError:
                with contextlib.suppress(OSError): c.shutdown(socket.SHUT_RDWR)

    # ---- things

    def spot(s, q, how=''):
        """One thing as it is handed out. For a model it has no place, for a piece one that is good to a kilometre."""
        _ = '_' * bool(how); m = {k: q[k] for k in ('id', 'kind')} | dict(name=q['name' + _], note=q['note' + _], at=None if q['x'] is None else [round(q['x']), round(q['y'])], good=q['good'], when=q['t'], battery=q['battery'])
        if how == 'model': del m['at'], m['good']
        elif how and m['at']: m.update(at=[round(v / 1000) * 1000 for v in m['at']], good=1000)
        return m
    def column(s, id=None, cs=()):
        """Columns as things: that of a number, or `cs`, which get a number that stays. A number says nothing about where it is, as addresses are written down."""
        if id: cs = [c] if (c := cut.read('places', cells.FIRST)['columns'].get(id)) else []
        elif cs:
            fix = cut.read('places', cells.FIRST); have = {tuple(c): n for n, c in fix['columns'].items()}
            if any(c not in have for c in cs):
                with cut.changing('places', cells.FIRST) as fix:
                    have = {tuple(c): n for n, c in fix['columns'].items()}
                    for c in cs:
                        if c not in have: have[c] = str(fix['next']); fix['columns'][have[c]] = c; fix['next'] += 1
        for c in cs:
            q = s.one('SELECT * FROM cells WHERE level=? AND a=? AND b=?', *c)
            if q: a, b = s.near.both(q['x'], q['y']); n = many(q['nets'], 'network'); yield dict(q, id=f'column/{id or have[c]}', cell=q['id'], kind='place', name=a[:1].upper() + a[1:], name_=b, note=n, note_=n, good=cells.R * 5 ** q['level'], battery=None)
    def thing(s, id):
        q = next(s.column(id[7:]), None) if id.startswith('column/') else s.one('SELECT * FROM things WHERE id=?', id)
        if not q: raise No('That is not here any more')
        return q
    def row(s, q, how='', end=None): _ = '_' * bool(how); return dict(id=q['id'], kind='row', text=q['name' + _], note=q['note' + _], end=(spoken(q['t']) if q['t'] else '') if end is None else end, to='world:' + q['id'])

    # ---- the picture

    def says(s, l, how):
        """The sentence: where the things are, counted here and by no model."""
        if (no := (q := cut.read('fetched', {})).get('says')): return no        # such as that anybody can read the repository
        l = [q for q in l if q['kind'] == 'device' and q['t'] and q['x'] is not None]; mine = [q for q in l if q['id'] != 'device/laptop']; out = [q for q in l if not s.near.home(q['x'], q['y'])]; name = lambda q: 'this computer' if q['id'] == 'device/laptop' else f'the {q["name"]}'
        if not mine: return 'Nothing is connected yet' if not (repo := cut.read('repo', '')) else 'Connected. What your devices write comes in by itself' if q else f'Looking for {repo}'
        if not s.home or len(out) > 2: new = max(mine, key=lambda q: q['t']); return f'{many(len(mine), "device")}, the newest is {new["name"]}, {spoken(new["t"])}'
        if not out: return 'Everything is at home'
        q = out[0]; n = q['note_' if how else 'note']; return f'Everything is at home but {both([name(q) for q in out])}' + (f'. It was last heard {date(day(q["t"])).replace("Today", "today")} {n if n.startswith("near ") else "at " + n}' if len(out) == 1 else '')
    def do_open(s, how=''):
        with s.lock:
            l = s.all("SELECT * FROM things WHERE kind='device'") + s.all("SELECT * FROM things WHERE kind='place' ORDER BY t DESC LIMIT 1500"); at = [(q['x'], q['y']) for q in l if q['kind'] == 'device' and q['x'] is not None] or [s.home or (0, 0)]
            hours = [0] * 336; first = noon(day(time.time()), 0)
            for t, n in s.all('SELECT t / 900 * 900, count(*) FROM facts WHERE t > ? AND machine != \'laptop\' GROUP BY 1', first - 14 * DAY):
                i = (13 - ago(t)) * 24 + time.localtime(t).tm_hour
                if 0 <= i < 336: hours[i] += n
            x, y = s.home or at[0]; name = s.one('SELECT name FROM names WHERE kind=8 AND abs(x-?1)<1500 AND abs(y-?2)<1500 ORDER BY abs(x-?1)+abs(y-?2) LIMIT 1', x, y) if not how else None
            return dict(place=name[0] if name else s.near.town(x, y) or 'World', says=s.says(l, how), home=None if how or not s.home else list(map(round, s.home)), spots=[s.spot(q, how) for q in l], hours=hours, box=None if how else [round(f(q[i] for q in at) + a) for f, i, a in ((min, 0, -900), (min, 1, -900), (max, 0, 900), (max, 1, 900))])
    def do_ground(s, level, box, day='', words=''):
        x0, y0, x1, y1 = box; mid = [round((x0 + x1) / 2), round((y0 + y1) / 2)]; now = time.time(); start = noon(day, 0) if day else 0; two = lambda v, i: cells.two((v - mid[i]) / k); B = 'x BETWEEN ? AND ? AND y BETWEEN ? AND ?'; inside = x0, x1, y0, y1
        with s.lock:
            while level < 4 and (max(x1 - x0, y1 - y0) / 5 ** level > 64000 or s.one(f'SELECT count(*) FROM cells WHERE level=? AND {B}', level, *inside)[0] > 3200): level += 1
            k = 5 ** level; fits = {cells.cell(*p, level) for p in s.fitting(words)[1]} if words.strip() else None; lit = dict(map(tuple, s.all('SELECT cell, t FROM days WHERE day=?', day))) if day else {}; out = []
            for q in s.all(f'SELECT * FROM cells WHERE level=? AND {B} ORDER BY y, x LIMIT 3200', level, *inside):
                t = lit.get(q['id']); on = (q['a'], q['b']) in fits and (not day or t is not None) if fits is not None else t is not None if day else None
                out.append(struct.pack('>HHBBBxx', two(q['x'], 0), two(q['y'], 1), max(8, min(255, round(26 * math.sqrt(q['n'])))), round(255 * (.05 + .3 * max(0, 1 - (now - q['t']) / (14 * DAY)) ** 2 if on is None else .35 if on else .02)), 1 + max(0, min(254, int((t - start) / DAY * 254))) if t else 0))
            l = sorted(s.all('SELECT ay, ax, bx, by, kind FROM streets WHERE y BETWEEN ? AND ? AND (ax+bx)/2 BETWEEN ? AND ? AND (kind != 3 OR ?) ORDER BY kind LIMIT 8000', y0, y1, x0, x1, level < 2), key=lambda q: q[0]) if level < 3 else []
            ways = [struct.pack('>HHHHB', two(q['ax'], 0), two(q['ay'], 1), two(q['bx'], 0), two(q['by'], 1), cells.WIDTH[q['kind']]) for q in l]
            names = s.all(f"SELECT name, (ax+bx)/2 x, y, min(((ax+bx)/2-?)*((ax+bx)/2-?)+(y-?)*(y-?)) FROM streets WHERE {B.replace('x', '(ax+bx)/2', 1)} AND kind < 4 AND name != '' GROUP BY name ORDER BY 4 LIMIT 40", mid[0], mid[0], mid[1], mid[1], *inside) if level < 2 else s.all(f'SELECT name, x, y FROM names WHERE kind > 8 AND {B} GROUP BY name ORDER BY max(size) DESC LIMIT 40', *inside)
        return dict(level=level, cells=cells.png(out, 80), n=len(out), streets=cells.png(ways, 300), m=len(ways), names=[[q[0], round(q[1]), round(q[2])] for q in names], mid=mid)
    def do_ways(s, day=''):
        """The newest first. Without a day they are many, so there is room for 40,000 points in the line."""
        l = [(s.call[q['machine']], q['miles'], json.loads(q['line'])) for q in s.all(f'SELECT * FROM ways {"WHERE day=?" if day else ""} ORDER BY begin DESC LIMIT 1000', *[day] * bool(day))]; k = math.ceil(sum(len(q[2]) for q in l) / 40000); return dict(ways=[dict(machine=n, miles=m, line=w[:-1:k] + w[-1:]) for n, m, w in l])

    # ---- words

    def fitting(s, words, how=''):
        """What fits: the things, and all points of it for the ground. Every word has to stand in it. With them the columns of a street, and what is counted when the word is loud."""
        w = [{'today': day(time.time()), 'yesterday': day(noon(day(time.time())) - DAY)}.get(q, q) for q in flat(words, 200).lower().split()]
        if not w: return [], [], ''
        if w[0] in ('loud', 'louder', 'noise', 'noisy'):
            at = [tuple(q) for q in s.all("SELECT x, y FROM facts WHERE k='loud' AND v>=? AND x IS NOT NULL", LOUD)]; cs = collections.Counter(cells.cell(*p, 1) for p in at); return list(s.column(cs=[(1, *c) for c, _ in cs.most_common(200)])), at, f'{many(len(cs), "place")} louder than {LOUD} dB'
        l = s.all(f'SELECT * FROM things WHERE {" AND ".join(["instr(words" + "_" * bool(how) + ", ?)"] * len(w))} ORDER BY kind=\'device\' DESC, t DESC', *w); at = [(q['x'], q['y']) for q in l if q['x'] is not None]; cs = {}
        for q in s.all(f'SELECT name, (ax+bx)/2 x, y FROM streets WHERE kind < 4 AND {" AND ".join(["instr(lower(name), ?)"] * len(w))} LIMIT 20000', *w) if not how else (): at.append((q['x'], q['y'])); cs.setdefault(q['name'], []).append(cells.cell(q['x'], q['y'], 0))
        have = {q['name'] for q in l}; new = [c for n, p in cs.items() if n not in have for c in [next(((0, *c) for c in p if s.one('SELECT 1 FROM cells WHERE level=0 AND a=? AND b=?', *c)), None)] if c][:10]; l = l[:200] + list(s.column(cs=new))        # a street where nobody stayed is one of its columns
        return l, at, f'{many(len(l), "thing")} fit{"s" * (len(l) == 1)} \'{flat(words)}\''
    def do_find(s, words, how=''):
        with s.lock: l, _, says = s.fitting(words, how); return dict(says=says if l else f"Nothing here fits '{flat(words)}'. Esc shows all again", spots=[s.spot(q, how) for q in l], rows=[s.row(q, how) for q in l[:40]])

    # ---- one thing

    def do_about(s, id='', level=None, at=None, how=''):
        if bool(id) == (at is not None) or (at is None) != (level is None): raise No('Not understood')
        with s.lock:
            if at is not None:
                if how: raise No('Only the picture asks by a place')
                c = level, *cells.cell(*at, level)
                if not (q := next(s.column(cs=[c]), None)): raise No('Nothing was heard here')
                id = q['id']
            kind, _, n = id.partition('/'); road = [['World', 'world:']]; line = lambda i, text, note='', end='', to=None: dict(id=i, kind='row', text=text, note=note, end=end) | ({'to': to} if to else {})
            if kind == 'day' and is_day(n): road += [[date(n), 'world:' + id]]; says, rows = s.a_day(n, how, line)
            else: q = s.thing(id); road += [['Devices', 'world:devices']] if kind == 'device' else [[date(day(q['t'])), 'world:day/' + day(q['t'])]]; road.append([q['name_' if how else 'name'], 'world:' + id]); says, rows = getattr(s, 'a_' + kind)(q, n, how, line)
            return dict(id=id, road=road, says=says, rows=rows[:40], more=max(0, len(rows) - 40))
    def heard(s, a, b, x=None, y=None, wide=120):
        """How many networks were heard between two times, at a place or anywhere, and how many of them never before."""
        near = f' AND x BETWEEN {x - wide} AND {x + wide} AND y BETWEEN {y - wide} AND {y + wide}' if x is not None else ''; l = [q[0] for q in s.all(f"SELECT DISTINCT n FROM facts WHERE k='net' AND t BETWEEN ? AND ?{near}", a, b)]; old = {q[0] for q in s.all("SELECT DISTINCT n FROM facts WHERE k='net' AND t < ?", a)}; return len(l), sum(n not in old for n in l)
    def a_day(s, d, how, line):
        ways = s.all('SELECT * FROM ways WHERE day=? AND id=lead', d); a, b = noon(d, 0), noon(day(noon(d) + DAY), 0) - 1; get = lambda q, *v: [s.row(r, how, clock(r['t'])) for r in s.all(f'SELECT * FROM things WHERE {q}', *v)]
        drives = [r for w in ways for r in get('id=?', f'drive/{w["id"]}')]; places = get("kind='place' AND id IN (SELECT 'place/' || place FROM visits WHERE begin<=? AND end>=?)", b, a); photos = get("kind='photo' AND t BETWEEN ? AND ? ORDER BY t", a, b); nets = s.all("SELECT machine, count(DISTINCT n) FROM facts WHERE day=? GROUP BY machine", d)
        if not nets: raise No(f'{date(d)}: nothing was heard')
        miles = sum(w['miles'] for w in ways); l = [('one drive of ' if len(ways) == 1 else many(len(ways), 'drive') + ', ') + cells.far(miles, how)] * bool(ways) + [many(len(places), 'place')] * bool(places) + [many(len(photos), 'photo')] * bool(photos)
        k = s.heard(a, b)[0]; l += [] if l and k else [many(k, 'network') if k else 'nothing heard' if l else 'no drives, no networks']        # the device may have said that it was there
        return f'{date(d)}: {", ".join(l)}', drives + places + photos + [line(f'device/{m}', s.call[m], many(n, 'network') if n else 'No networks', '', f'world:device/{m}') for m, n in nets]
    def a_device(s, q, n, how, line):
        note = q['note_' if how else 'note']; at = '' if q['x'] is None else f' {note if note.startswith(("at ", "near ")) else "at " + note}'; left = [sum(v[i] for v in cut.read(f'from/{n}/left', {}).values()) for i in (0, 1)] if n in s.call else [0, 0]
        says = f'Last heard {spoken(q["t"])}{at}' if q['t'] else 'Nothing was heard from it yet'; says += f'. {many(left[0], "line")} left out, as its clock was wrong' if left[0] else ''; says += f'. {many(left[1], "network")} left out, as {"its owner does" if left[1] == 1 else "their owners do"} not want to be on a map' if left[1] else ''
        return says, [line('day/' + d, date(d), many(k, 'network') if k else '', clock(t) if n != 'laptop' else '', 'world:day/' + d) for d, k, t in s.all('SELECT day, count(DISTINCT n), max(t) FROM facts WHERE machine=? GROUP BY day ORDER BY day DESC', n)]
    def a_place(s, q, n, how, line):
        v = s.all('SELECT * FROM visits WHERE place=? ORDER BY begin DESC', int(n)); a, b = v[0]['begin'], v[0]['end']; near = q['x'] - 120, q['x'] + 120, q['y'] - 120, q['y'] + 120; B = 'x BETWEEN ? AND ? AND y BETWEEN ? AND ?'; days = sorted({day(r['begin']) for r in v}, reverse=True); month = sum(d[:7] == days[0][:7] for d in days); nets, new = s.heard(a, b, q['x'], q['y'])
        level = lambda d: s.one(f"SELECT 10 * log10(avg(pow(10, v / 10))) FROM facts WHERE k='loud' AND day=? AND {B}", d, *near)[0]; loud = level(days[0]); was = next(((d, l) for d in days[1:] if (l := level(d))), None)
        shots = s.all(f"SELECT * FROM things WHERE kind='photo' AND t BETWEEN ? AND ? AND {B} ORDER BY t", a, b, *near); _ = '_' * bool(how)
        than = '' if not was or loud is None else f'. {"Quieter than" if loud < was[1] - 3 else "Louder than" if loud > was[1] + 3 else "As loud as"} on {date(was[0])}'
        return f'You were here for {round((b - a) / 60)} minutes, {clock(a)} to {clock(b)}' + (f', on {month} days this month' if month > 1 and days[0][:7] == day(time.time())[:7] else ''), [line(r['id'], r['name' + _], '' if i else 'The picture is on the device that took it' if len(shots) == 1 else 'The pictures are on the device that took them', clock(r['t']), 'world:' + r['id']) for i, r in enumerate(shots)] + [line('loud', 'How loud', f'{loud or 0:.0f} dB{than}')] * (loud is not None) + [line('networks', 'Networks', f'{nets:,}' + f', of them {new:,} new' * bool(new))] * bool(nets) + [line('by', 'Heard by', both(sorted({s.call[r['machine']] for r in v if r['end'] >= a})))] + [line('day/' + d, 'Also here' if d != days[0] else 'That day', date(d), '', 'world:day/' + d) for d in days] + [line('forget', 'Forget this place')] * (not how)
    def a_drive(s, q, n, how, line):
        l = s.all('SELECT * FROM ways WHERE lead=? ORDER BY id', int(n)); a, b = l[0]['begin'], l[0]['end']; nets, new = s.heard(a, b); _ = '_' * bool(how)
        return f'{cells.far(l[0]["miles"], how)}, {clock(a)} to {clock(b)}, heard by {both([s.call[r["machine"]] for r in l])}', [line(r['id'], r['name' + _], r['note' + _], clock(r['t']), 'world:' + r['id']) for r in s.all("SELECT * FROM things WHERE kind='photo' AND t BETWEEN ? AND ? ORDER BY t", a, b)] + [line('networks', 'Networks', f'{nets:,}' + f', of them {new:,} new' * bool(new))] * bool(nets) + [line('day/' + l[0]['day'], 'That day', date(l[0]['day']), '', 'world:day/' + l[0]['day'])]
    def a_photo(s, q, n, how, line): return f'{q["name"]}, {spoken(q["t"])}. The picture is on the device that took it', [line('day/' + day(q['t']), 'That day', date(day(q['t'])), '', 'world:day/' + day(q['t']))]
    def a_column(s, q, n, how, line): return f'{many(q["nets"], "network")} here, last on {date(day(q["t"]))}'.replace('on Today', 'heard today'), [line('day/' + r['day'], date(r['day']), '', clock(r['t']), 'world:day/' + r['day']) for r in s.all('SELECT * FROM days WHERE cell=? ORDER BY day DESC', q['cell'])]
    def do_ask(s, sql):
        """In a database of its own, in which nothing but this one table is: what is not there, no question can reach."""
        with s.asking, contextlib.closing(sqlite3.connect(':memory:')) as db:
            db.execute('CREATE TABLE heard(machine TEXT, day TEXT, kind TEXT, town TEXT, place INTEGER, n INTEGER, level REAL, battery INTEGER)'); db.executemany('INSERT INTO heard VALUES(?,?,?,?,?,?,?,?)', [(s.call[q['machine']], *q[1:]) for q in s.all('SELECT * FROM heard')])
            db.set_authorizer(lambda what, a, *_: sqlite3.SQLITE_OK if what in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE) else sqlite3.SQLITE_DENY); db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 100000); end = time.monotonic() + LONG; db.set_progress_handler(lambda: time.monotonic() > end, 20000)
            try: c = db.execute(sql); r = c.fetchmany(501)
            except (sqlite3.Error, sqlite3.Warning, MemoryError) as e: raise No(f'That is no question the world can answer: {flat(e, 200)}') from None
            if not c.description: raise No('Not understood')
            return dict(columns=[flat(d[0]) for d in c.description], rows=[[None if type(v) is bytes or type(v) is float and not math.isfinite(v) else v for v in q] for q in r[:500]], more=len(r) > 500)

    # ---- only the sheets

    def do_connect(s, repo):
        """fetch.py makes the key, in a folder that this service does not see, and leaves the public half."""
        with contextlib.suppress(FileNotFoundError), cut.alone(): cut.write('repo', repo); os.unlink(f'{cut.HOME}/fetched')
        cut.touch('ask'); end = time.monotonic() + 15
        while time.monotonic() < end:
            if (q := cut.read('public', {})).get('repo') == repo: return dict(key=q['key'])
            time.sleep(.1)
        raise No('The key did not come. Try again in a moment')
    def do_same(s, id, machine):
        if id not in s.call: raise No('That is not here any more')
        with cut.changing('same', {}) as l: l[id] = flat(machine)
        s.wake(); return dict(says=f'{flat(machine)} and {s.call[id]} are one')
    def do_yours(s, id, yes):
        with cut.changing('yours', {}) as l:
            if id not in l: raise No('That is not here any more')
            l[id]['yes'] = yes; name = l[id]['name']
        with contextlib.suppress(FileNotFoundError): os.unlink(f'{cut.HOME}/fetched')
        cut.touch('ask'); return dict(says=f'{name} is yours. What it brings is here in a moment' if yes else f'Nothing is read from {name}')
    def do_forget(s, **k):
        """Gone when the answer is: from the folders and from the table. A list keeps it from coming back."""
        if len(k) != 1: raise No('Not understood')
        (what, v), = k.items(); now = int(time.time())
        with s.making, s.lock:
            s.renew()        # also what came just now
            if what == 'day': rule = {'from': int(noon(v, 0)), 'to': int(noon(day(noon(v) + DAY), 0)) - 1}
            elif what == 'all': rule = {'from': 0, 'to': now}
            elif what == 'id':
                if v not in s.call: raise No('That is not here any more')
                rule = {'from': 0, 'to': now, 'device': v}
            else:
                p = cut.read('places', cells.FIRST)['places'].get(str(v))
                if not p or not s.one('SELECT 1 FROM visits WHERE place=?', v): raise No('That is not here any more')
                rule = {'place': p, 'spans': [[q['begin'], q['end']] for q in s.all('SELECT * FROM visits WHERE place=?', v)]}
            ahead = [dict(device=d, times=dict.fromkeys(json.loads(l), 1)) for d, l in s.all("SELECT machine, json_group_array(DISTINCT '' || t) FROM facts WHERE t > ? GROUP BY 1", now) if rule.get('from') == 0 and rule.get('device', d) == d]        # a clock can run ahead: just these seconds, as what is heard until then is honest
            s.db.close(); s.db = None; os.unlink(f'{cut.HOME}/table/world.db'); [cut.forget(r) for r in [*ahead, rule]]; s.renew()        # the table first: whatever happens in between, nobody reads the old one
        s.tell('open'); return dict(says='It is gone from this laptop. What brought it still has it')

    # ---- the shell

    def news(s):
        """Each thing is said once, to whoever listens. If nobody does, it waits."""
        if not any(do == 'listen' for do, _ in list(s.ears.values())): return
        with cut.changing('news', []) as l: new = list(l); l.clear()
        asked = cut.read('yours', {})
        for m in new:
            if 'is_it_yours' in m:
                q = asked.get(id := m['is_it_yours'])
                if q and q['yes'] is None: s.tell('listen', dict(is_it_yours=dict(id=id, name=q['name'], way=q['way'])))
            else:
                of = m['machine'], m['since'], m['until']; l = s.all('SELECT miles, day FROM ways WHERE machine=? AND end BETWEEN ? AND ? ORDER BY begin', *of)
                s.tell('listen', dict(new=dict(machine=of[0], miles=round(sum(q['miles'] for q in l), 1), photos=s.one("SELECT count(*) FROM facts WHERE machine=? AND k='photo' AND t BETWEEN ? AND ?", *of)[0], day=l[-1]['day'] if l else day(of[2]))))


def main():
    if os.environ.get('LISTEN_FDS') != '1' or os.environ.get('LISTEN_PID') != str(os.getpid()): sys.exit('astrid-world.socket starts this')
    cut.begin()
    resource.setrlimit(resource.RLIMIT_FSIZE, (64 << 20, resource.getrlimit(resource.RLIMIT_FSIZE)[1]))        # what a question of `ask` may put aside while it sorts. cells.py lifts it for the table
    World().serve(socket.socket(fileno=3))
if __name__ == '__main__': main()
