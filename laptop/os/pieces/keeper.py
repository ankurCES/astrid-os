#!/usr/bin/python3 -s
"""The keeper of the pieces: the small tools that grow beside the person's work. It keeps their files, reads what they show, does what their buttons say and rings their timers.

astrid-pieces.socket starts it when somebody asks for a piece, and it ends a minute after nothing needs it any more. Everybody speaks JSON lines with it:
  the shell    draws what Astrid writes, asks the person, says what was done
  the view     draws the cards, says which of them are seen and what the person pressed
  the command `piece`, for Astrid and for the person in a terminal
It decides by the unit a program runs in what that program may ask for. It trusts nothing the view says about a press beyond that: names, kinds, processes and files are judged here.

One thread does everything but wait. What takes a while (reading, copying, the network) runs in threads of its own, which hand their result back to it."""
import base64, collections, contextlib, ctypes, errno, hashlib, heapq, itertools, json, math, os, queue, re, selectors, signal, socket, struct, subprocess, sys, threading, time, traceback, unicodedata
import actions, sources
from actions import flat
from sources import Again, No, Over, address, inside, peek, run

HERE = os.path.dirname(os.path.abspath(__file__)); UID = os.getuid(); H = os.path.expanduser('~')
RUN = os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{UID}'); PIECES, DATA, FLARES = H + '/Pieces', H + '/Pieces/.data', H + '/Flares'
STATE = (os.environ.get('XDG_STATE_HOME') or H + '/.local/state') + '/astrid/pieces'
SESSION = f'/user.slice/user-{UID}.slice/user@{UID}.service/session.slice/'; UNITS = {SESSION + 'astrid-shell.service': 'shell', SESSION + 'astrid-pieces-view.service': 'view'}
VIEW, BOX, LINE = 'astrid-pieces-view.service', '/usr/lib/astrid/box', '/usr/lib/astrid/line'
END, ASK, HANG, CAREFUL, REST, SLOW, WATCH, SELDOM = 60, 120, 5, 60, 5, 15, 60, 900        # seconds: without a need, for an answer, for the view, after its fall, between two looks at rest, the same on battery, for alerts, for the world, whose store would never end
LONG, PAGE = 32000, 512 << 10
WHO = {w: who for who, words in {('shell',): 'listen mode warm draw reading yes no', ('view',): 'draws drawn here checked seen chose gives start keep where', ('shell', 'view'): 'act undo',
                                 ('shell', 'astrid', 'other'): 'list text check open back grow throw camera', ('shell', 'other'): 'rename add place'}.items() for w in words.split()}


# ---- the table: which parts, sources and actions there are. It stands only in table.txt

def table():
    part, P, S, A = '', {}, {}, {}; args = lambda t: {n.rstrip('?[]'): (n.endswith('?'), k) for n, _, k in (a.strip().partition(': ') for a in t.split(',') if a.strip())}
    with open(HERE + '/table.txt', encoding='utf-8') as f:
        for l in f:
            if l[0] == '#': part = l[2:].strip()
            elif part == 'parts': P |= {n: list(args(a)) for n, a in re.findall(r'([A-Z]\w+)\(([^)]*)\)', l)}
            elif part == 'sources': n, a, fields, pace, kind = re.match(r'(\w+)\(([^)]*)\) +(.*?) {2,}(\d+ )?(change|s|min)\b', l).groups(); S[n] = args(a), int(pace or 0) * (60 if kind == 'min' else 1), set(re.findall(r'(\w+):time', fields))
            elif part == 'actions': c = re.match(r'(\w*) +', l)[1] or c; A |= {n: (c, args(a)) for n, a in re.findall(r'([a-z]+(?:\.[a-z]+)?)\(([^)]*)\)', l)}
    return P, S, A
PARTS, SOURCES, ACTIONS = table(); SOURCES['camera'] = {'device': (True, 'text')}, 0, set()        # what the part Camera asks for. No text can name it, so it is not in the table
TIMES = set().union({'when'}, *(s[2] for s in SOURCES.values()))


# ---- the text of a piece, as far as the keeper has to know it. What a line means is known only to language.js, in the view

def head(text): return re.split(r'(?m)^--- [A-Za-z_]\w*[ \t]*$', text, maxsplit=1)[0]
def sections(text): l = re.split(r'(?m)^--- ([A-Za-z_]\w*)[ \t]*\n?', text); return dict(zip(l[1::2], l[2::2]))
ROOT = re.compile(r'^[ \t]*root\s*=\s*(\w+)\(\s*(["“](?:[^"“”\\\n]|\\.)*["”])', re.M)
def plain(t): return re.sub(r'\\(u[0-9a-fA-F]{4}|.)', lambda m: {'n': '\n', 't': '\t'}.get(m[1]) or (chr(int(m[1][1:], 16)) if len(m[1]) == 5 else m[1]), t)
def title(text): m = ROOT.search(head(text)); return clean(plain(m[2][1:-1])) if m else ''
def titled(text, name): m = ROOT.search(head(text)); return text if not m or title(text) == name else text[:m.start(2)] + json.dumps(name, ensure_ascii=False) + text[m.end(2):]
def clean(t): return unicodedata.normalize('NFC', flat(t)).replace('/', '-').lstrip('. ')[:60].strip()
def alike(name): return ''.join(c for c in unicodedata.normalize('NFKD', flat(name).casefold()) if not unicodedata.combining(c))
def written(text): return {plain(m[1:-1]) for m in re.findall(r'"(?:[^"\\\n]|\\.)*+"?|\'(?:[^\'\\\n]|\\.)*+\'?|[“”„](?:[^“”"\\\n]|\\.)*+[“”"]?', head(text))}        # a quote without an end takes its whole line, or many of them would take minutes
def part(text, name):
    """What a statement is, and where its arguments begin. A part that stands within another line has a name that language.js gave it."""
    m = re.search(rf'(?m)^[ \t]*{name}\s*=\s*([A-Z]\w+)\(', head(text)) if re.fullmatch(r'\w{1,64}', name) else None; return (m[1], m.end()) if m else ('', 0)
def has(text, name, *kinds): k = part(text, name)[0]; return k in kinds if k else '_' in name and any(re.search(rf'\b{x}\(', head(text)) for x in kinds)
def places(t, i):
    """From and to of each argument of a call, from the letter after its bracket on."""
    out, deep, a = [], 0, i
    while i < len(t):
        c = t[i]
        if c in '"\'“”„':
            i += 1
            while i < len(t) and t[i] not in {'"': '"', "'": "'"}.get(c, '“”"'): i += 1 + (t[i] == '\\')
        elif c in '([{': deep += 1
        elif c in ')]}':
            if not deep: return out + [(a, i)]
            deep -= 1
        elif c == ',' and not deep: out.append((a, i)); a = i + 1
        i += 1
    return []
def number(text, name, at):
    """An argument that is written as a number, or None."""
    k, i = part(text, name); l = places(text, i) if k else []; m = re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*', text[slice(*l[at])]) if len(l) > at else None; return float(m[1]) if m else None
def label(text, name): k, i = part(text, name); l = places(text, i) if k else []; m = re.fullmatch(r'\s*["“](.*)["”]\s*', text[slice(*l[0])]) if l else None; return flat(plain(m[1])) if m else ''
def columns(text, name): k, i = part(text, name); return dict(re.findall(r'"?(\w+)"?\s*:\s*["“](text|number|money|time)["”]', text[i:places(text, i)[0][1]])) if k == 'Keep' and places(text, i) else {}
def present(text, values):
    """The text with what was typed in place of what it began with. A start that is read stays: the part follows its source."""
    for name, v in values.items():
        k, i = part(text, name)
        if k not in ('Field', 'Choice', 'Slider', 'List') or v is None: continue
        if k == 'List': v = [flat(x['words']) for x in v if not x.get('done')]
        at, l = PARTS[k].index('start'), places(text, i)
        if not l or len(l) > at and not re.fullmatch(r'\s*(-?[\d.]+|null|["“\'].*["”\']|\[.*\])\s*', text[slice(*l[at])], re.S): continue
        a, b = l[at] if len(l) > at else (l[-1][1],) * 2; text = text[:a] + (', ' + 'null, ' * (at - len(l)) if len(l) <= at else ' ') + json.dumps(v, ensure_ascii=False) + text[b:]
    return text

def span(minutes):
    s = round(minutes * 60); l = [f'{n} {w}{"s" * (n != 1)}' for n, w in ((s // 3600, 'hour'), (s // 60 % 60, 'minute'), (s % 60, 'second')) if n]; return (' '.join(l) or 'The time') + (' are' if len(l) > 1 or l and l[0][-1] == 's' else ' is')
def often(s): return 'whenever it changes' if not s else 'every second' if s == 1 else f'every {s:g} seconds' if s < 60 else 'every minute' if s < 120 else f'every {s / 60:.0f} minutes' if s < 3600 else 'every hour' if s < 7200 else f'every {s / 3600:.0f} hours'
def clock(t): return time.strftime('%-I:%M %p' if time.time() - t < 72000 else '%b %-d, %-I:%M %p', time.localtime(t))
def same(o): return json.dumps(o, sort_keys=True, ensure_ascii=False)
def again(now, old, after):
    """What was typed, as it was before a change, with what came since. Without `after`, from an older note, all as it was."""
    if after is None: return old
    out = dict(now)
    for n in {*old, *after}:
        a, b = old.get(n), after.get(n)
        if same(a) == same(b): continue
        if type(b) is list and type(now.get(n)) is list: out[n] = (a or []) + [r for r in now[n] if r not in b]
        elif same(now.get(n)) == same(b): out[n] = a
        if out.get(n) is None: out.pop(n, None)
    return out
def sha(t): return hashlib.sha256(t.encode('utf-8', 'replace')).hexdigest()        # half a sign, as JSON can bring one, has no bytes
def scalar(v, most=2000): return type(v) is str and len(v) <= most or type(v) is bool or type(v) in (int, float) and math.isfinite(v)
def lacks(e): return 'The disk is full' if e.errno in (errno.ENOSPC, errno.EDQUOT) else 'It did not work'
def of(d, name, other):
    """What a list of ours holds under a name, if it is of the kind that it has to be: these are files, and anybody can write into them."""
    v = d.get(name) if type(d) is dict else None; return v if type(v) is type(other) or type(v) is float and type(other) is int else other
def load(path, other):
    try:
        with open(path, encoding='utf-8') as f: o = json.load(f)
        return o if type(o) is type(other) else other
    except (OSError, ValueError, RecursionError): return other
def store(path, text, new=False):
    """The whole file or none of it, also when the power goes. new: it must not be there yet."""
    t = '/.'.join(os.path.split(path)) + '.new'; fd = os.open(t, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with open(fd, 'wb') as f: f.write((text if type(text) is str else json.dumps(text, ensure_ascii=False, separators=(',', ':'))).encode('utf-8', 'replace')); f.flush(); os.fsync(fd)
    move(t, path) if new else os.replace(t, path)
libc = ctypes.CDLL(None, use_errno=True)
def move(a, b):
    """Gives a file another name, only if nobody has that name: one step, with nothing between looking and doing."""
    if libc.renameat2(-100, os.fsencode(a), -100, os.fsencode(b), 1): e = ctypes.get_errno(); raise OSError(e, os.strerror(e), b)


class Piece:
    """One of them. n is its number: what was typed, its yeses and its timers hang on that, never on the name."""
    KEPT = {'why': '', 'at': 0, 'gone': False, 'here': False, 'sha': '', 'mt': 0, 'bad': '', 'turn': '', 'own': ''}        # in index.json, beside n and name. here: made on this computer. bad: the text that the view could not draw. mt: when its file was written last. own: the marks of the programs that Astrid wrote into it
    def __init__(p, n, name, **k):
        p.n, p.name = n, name; p.__dict__ |= p.KEPT | k; p.text = None; p.values, p.chosen, p.said, p.born, p.kept = {}, [], [], time.time(), ''; p.old = p.again = None; p.wait, p.auto, p.gives, p.foot, p.light, p.glass, p.wrote = '', False, {}, '', False, False, 0        # of a box: the one that is still leaving, and whether another one follows it; what stands in its place while none is there, and whether it comes when it is called; what the view gave it last; when she wrote its page
        p.names_had, p.over = set(), []; p.open = p.there = p.typed = p.shut = False; p.how, p.reads, p.alerts, p.draft = 'away', [], [], None; p.given, p.names, p.mute, p.nos, p.faults, p.box, p.cut, p.told, p.loud, p.shows = {}, {}, {}, set(), [], None, False, 0, [], ''
    @property
    def path(p): return f'{PIECES}/{p.name}.piece'
    @property
    def data(p): return f'{DATA}/{p.n}.json'
    @property
    def boxed(p): m = ROOT.search(head(p.text or '')); return bool(m and m[1] == 'Box')
    def load(p):
        if p.text is None:
            d = load(p.data, {}); p.values, p.kept, p.born = of(d, 'values', {}), of(d, 'kept', ''), of(d, 'born', 0) or p.at; p.chosen, p.said = ([x for x in of(d, w, []) if type(x) is str] for w in ('chosen', 'said'))
            try: p.text = of(d, 'text', '') if p.gone else sources.text(p.path, PAGE * 2)
            except (OSError, No): p.text = of(d, 'text', '')
        return p
    @property
    def page(p): return sections(p.text or '').get('page', '')
    def timer(p, n): t = of(p.values, n, {}); return t if type(t.get('minutes')) in (int, float) else {}


class Conn:
    def __init__(c, k, s):
        c.k, c.s, c.buf, c.out = k, s, b'', b''; s.setblocking(False); c.pid = struct.unpack('3i', s.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[0]; c.who = who(c.pid); k.sel.register(s, 1, c.ready)
    def send(c, m):
        if c.s: c.out += json.dumps(m, ensure_ascii=False).encode('utf-8', 'replace') + b'\n'; c.flush()
    def flush(c):
        try: c.out = c.out[c.s.send(c.out):]
        except BlockingIOError: pass
        except OSError: return c.close()
        if len(c.out) > 32 << 20: return c.close()        # it does not listen
        c.k.sel.modify(c.s, 3 if c.out else 1, c.ready)
    def ready(c, what):
        if what & 2: c.flush()
        if not what & 1 or not c.s: return
        try: b = c.s.recv(1 << 18)
        except BlockingIOError: return
        except OSError: b = b''
        if not b: return c.close()
        *l, c.buf = (c.buf + b).split(b'\n')
        for x in l: c.k.heard(c, x)
        if len(c.buf) > 4 << 20: c.close()
    def close(c):
        if c.s: c.k.sel.unregister(c.s); c.s.close(); c.s = None; c.k.gone(c)
def who(pid):
    """What the unit of a program says it is. Astrid's own programs run in hers."""
    u = peek(f'/proc/{pid}/cgroup').rpartition('::')[2]
    if u not in UNITS: return 'astrid' if '/astrid.service' in u else 'other'
    try: return UNITS[u] if run('systemctl', '--user', 'show', '-P', 'MainPID', u.rpartition('/')[2]).strip() == str(pid) else 'other'        # any program of this person can move itself into a unit, but only one is what the unit started
    except No: return 'other'


def stamp(path): s = os.stat(path); return [s.st_ino, s.st_size, s.st_mtime_ns]        # whether it is still the very file, and as it was made
class Doing:
    """What an action may know of its piece, and where it notes what it did, for Undo."""
    def __init__(d, p, picture=b''): d.name, d.names, d.picture, d.times, d.files, d.gone, d.value = p.name, dict(p.names), picture, TIMES | {c for m in re.findall(r'(?m)^[ \t]*(\w+)\s*=\s*Keep\(', head(p.text)) for c, k in columns(p.text, m).items() if k == 'time'}, [], [], lambda n, other=None: p.values.get(n, other)
    def made(d, path): d.files.append([path, *stamp(path)])
    def trashed(d, l): d.gone += l


GIT = ['git', '-C', PIECES, '-c', 'core.hooksPath=/dev/null', '-c', 'gc.autoDetach=false', '-c', 'commit.gpgSign=false', '-c', 'core.fsync=committed', '-c', 'user.name=Pieces', '-c', 'user.email=pieces@localhost', '--literal-pathspecs']
tired = 0
def git(*a):
    """The history of ~/Pieces, 4 ms for each word to it. What it says, or nothing: where git fails, only the history does."""
    global tired
    if time.monotonic() < tired: return None
    try: r = subprocess.run([*GIT, *a], env=os.environ | {'GIT_CONFIG_GLOBAL': '/dev/null', 'GIT_CONFIG_SYSTEM': '/dev/null'}, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors='replace', timeout=2)
    except (OSError, subprocess.TimeoutExpired): tired = time.monotonic() + 60; return None        # there is none, or it hangs: that says nothing of the history. Timers and buttons wait for this thread, so it is left alone for a minute
    return '' if r.returncode else r.stdout


class Look:
    """One thing that is read, for all pieces that want to see it."""
    def __init__(l, source, args): l.source, l.args, l.users, l.pace, l.due, l.last, l.res, l.busy, l.child, l.wd = source, args, [], 0, 0, 0, None, False, None, None


class Keeper:
    def __init__(k, server):
        k.sel, k.heap, k.count, k.results, k.busy, k.end, k.stop = selectors.DefaultSelector(), [], itertools.count(1), collections.deque(), 0, None, False
        r, k.pipe = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC); k.sel.register(r, 1, lambda _: k.take(r)); server.setblocking(False); k.sel.register(server, 1, lambda _: k.guard(lambda: Conn(k, server.accept()[0])))
        k.ears, k.mode, k.asks, k.running, k.checks = [], 'ask', {}, {}, {}
        k.view, k.todo, k.waits, k.late, k.probe, k.probed, k.careful, k.falls, k.numbers, k.begun, k.fault = None, collections.deque(), None, None, None, 0, 0, [], itertools.count(1), -9, None        # waits: (the piece, the word that the view answers with)
        k.looks, k.next, k.again = {}, None, None
        k.allowed, k.place, k.undos, k.later, k.base = {n: a for n, a in load(STATE + '/allowed.json', {}).items() if type(a) is dict and all(type(l) is list for l in a.values())}, of(load(STATE + '/place.json', {}), 'place', ''), None, {}, None        # later: lists that could not be written yet. base: what the clock said when the computer started
        k.ino = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC); k.sel.register(k.ino, 1, k.changed); k.home = None; k.soon = None
        k.clock = os.timerfd_create(time.CLOCK_REALTIME, flags=os.TFD_NONBLOCK | os.TFD_CLOEXEC); k.sel.register(k.clock, 1, k.rang); k.awake = None
        k.unsaved, k.pause, k.full = set(), None, False
        k.pieces = {x['n']: Piece(x['n'], x['name'], here=x.get('from') == 'here', **{f: of(x, f, v) for f, v in Piece.KEPT.items() if f != 'here'}) for x in of(load(STATE + '/index.json', {}), 'pieces', []) if type(x) is dict and type(x.get('n')) is int and type(x.get('name')) is str}
        for f in os.listdir(DATA) if os.path.isdir(DATA) else []:        # without the list, what a piece keeps says which there are. Where one came from nobody knows then
            if f[:-5].isdigit() and f.endswith('.json') and (n := int(f[:-5])) not in k.pieces: d = load(f'{DATA}/{f}', {}); k.pieces[n] = Piece(n, clean(of(d, 'title', '')) or 'Without a name', why=str((of(d, 'said', []) or [''])[-1]), at=of(d, 'at', 0), gone=of(d, 'gone', False))
        a = load(STATE + '/armed.json', {}); mine = lambda w, other: [(int(n), l) for n, l in of(a, w, {}).items() if n.isdigit() and int(n) in k.pieces and type(l) is type(other)]; k.timers = {(n, t): u for n, l in mine('timers', {}) for t, u in l.items() if type(u) in (int, float)}
        for n, l in mine('alerts', []): k.pieces[n].alerts = [x for x in l if type(x) is dict and {'words', 'source', 'args', 'field', 'is', 'than', 'was'} <= set(x)]
        k.guard(k.reconcile); k.off = True; k.guard(k.rang, None); k.off = False; k.plan()

    # ---- the loop: what is due, what somebody sends, what a thread brings back

    def at(k, t, f, *a): e = [time.monotonic() + t, next(k.count), f, a]; heapq.heappush(k.heap, e); return e
    def cancel(k, e):
        if e: e[2] = None
    def post(k, f): k.results.append(f); os.write(k.pipe, b'.')
    def take(k, r):
        os.read(r, 4096)
        while k.results: k.guard(k.results.popleft())
    def job(k, f, then, *a):
        """Runs f in a thread, then gives what came out of it to `then`: a value, or the reason why there is none."""
        k.busy += 1
        def go():
            try: r = f(*a)
            except (No, Again) as e: r = e
            except Exception as e: traceback.print_exc(); r = No(lacks(e) if isinstance(e, OSError) else 'It did not work')
            def end(): k.busy -= 1; then(r)
            k.post(end)
        threading.Thread(target=go, daemon=True).start()
    def guard(k, f, *a):
        try: return f(*a)
        except Exception: traceback.print_exc()        # one odd message must not stop a timer
    def needed(k): return bool(k.view or k.timers or k.asks or k.busy or k.unsaved or k.later or k.running or any(p.alerts and not p.gone or p.box or p.old for p in k.pieces.values()))
    def loop(k):
        while not k.stop:
            now = time.monotonic()
            while k.heap and k.heap[0][0] <= now:
                _, _, f, a = heapq.heappop(k.heap)
                if f: k.guard(f, *a)
            k.end = None if k.needed() else k.end or now + END
            if k.end and k.end <= now: break
            for x, what in k.sel.select(max(0, min([e[0] for e in k.heap[:1]] + [k.end or 1e18]) - time.monotonic()) if k.heap or k.end else None): k.guard(x.data, what)
        for l in k.looks.values(): k.deaf(l)
        if k.awake: k.awake.stdin.close()
        for p in list(k.pieces.values()):
            if p.box: k.guard(p.box.end)
        stop = time.monotonic() + 1        # each has a word to say about its state
        while any(p.old for p in k.pieces.values()) and time.monotonic() < stop:
            for x, what in k.sel.select(.1): k.guard(x.data, what)
        k.view = None
        for p in list(k.unsaved): k.guard(k.put, p)
        for name, (what, _) in list(k.later.items()): k.hold(name, what)
        k.guard(k.index)

    def heard(k, c, line):
        if not line.strip(): return
        try:
            try: m = json.loads(line)
            except (ValueError, RecursionError): raise No('Not understood') from None
            do = m.get('do') if type(m) is dict else None
            if type(do) is not str or do not in WHO: raise No('Not understood')
            if c.who not in WHO[do]: raise No('Only the person can do that')
            if c.who == 'astrid' and do in ('grow', 'throw', 'back') and k.planning(): raise No('Not in the mode Plan')
            for f in 'name', 'to', 'at', 'id', 'text', 'turn', 'file', 'on', 'why':
                if m.get(f) is not None and (type(m[f]) is not str or len(m[f]) > PAGE + LONG): raise No('Not understood')
            r = getattr(k, 'do_' + do)(c, m)
            if r is not None: c.send(r)
        except No as e: c.send({'error': str(e)})
        except Exception as e: traceback.print_exc(); c.send({'error': lacks(e) if isinstance(e, OSError) else 'It did not work'})
    def gone(k, c):
        if c in k.ears:
            k.ears.remove(c)
            if not k.ears: k.mode = 'ask'; k.plan()
        if c is k.view: k.fell()

    # ---- the pieces and their files

    def named(k, name, gone=False):
        l = sorted((p for p in k.pieces.values() if p.gone == gone), key=lambda p: -p.at); p = next((p for p in l if p.name == name), None) or next((p for p in l if alike(p.name) == alike(name or '')), None)
        if not p: raise No(f'There is no piece called {flat(name or "")[:60]}')
        return p.load()
    def free(k, name, but=None):
        """The name, or "Timer 2" when one looks the same."""
        name = clean(name) or 'Without a name'; there = {alike(p.name) for p in k.pieces.values() if not p.gone and p is not but}
        for i in itertools.count(1):
            n = name if i == 1 else f'{name[:56]} {i}'
            if alike(n) not in there and (but and n == but.name or not os.path.lexists(f'{PIECES}/{n}.piece')): return n
    def born(k, name, here, why=''):
        n = max(k.pieces, default=0) + 1; p = k.pieces[n] = Piece(n, k.free(name), here=here, why=why, at=time.time()); p.said = [why] if why else []; p.text = ''; return p
    def armed(k, p): t = [u for (n, _), u in k.timers.items() if n == p.n]; return ('timer', int(min(t))) if t else ('alert', 0) if p.alerts and not p.gone else ('', 0)
    def entries(k):
        for p in sorted(k.pieces.values(), key=lambda p: -p.at): a, u = k.armed(p); yield {'n': p.n, 'name': p.name, 'why': p.why, 'at': int(p.at), 'gone': p.gone, 'armed': a, 'until': u, 'from': 'here' if p.here else 'elsewhere', 'sha': p.sha, 'mt': p.mt, 'bad': p.bad, 'turn': p.turn, 'own': p.own}
    def hold(k, name, what):
        """Writes a list of its own. What does not fit on a full disk stays in the memory until there is room: no button and no timer stops for it."""
        try: os.makedirs(STATE, 0o700, exist_ok=True); store(f'{STATE}/{name}.json', what()); k.later.pop(name, None)
        except OSError as e: k.later[name] = what, e; k.pause = k.pause or k.at(30, k.quiet)
    def index(k):
        t, a = {}, {str(p.n): p.alerts for p in k.pieces.values() if p.alerts and not p.gone}
        for (n, name), u in k.timers.items(): t.setdefault(str(n), {})[name] = u
        if t or a or os.path.exists(STATE + '/armed.json'): k.hold('armed', lambda: {'timers': t, 'alerts': a})        # before the list: a timer that the list shows does ring
        l = list(k.entries()); k.hold('index', lambda: {'armed': any(x['armed'] for x in l) or bool(k.view and k.view.s), 'pieces': l})        # a card on the screen may have to ask or say something, so the shell listens then too

    def put(k, p):
        """Writes one piece as it is now: first the list, so that a file without an entry is always one from elsewhere."""
        os.makedirs(DATA, exist_ok=True); k.watch()
        if not p.gone and p.text:
            new = sha(p.text)
            try: s = os.lstat(p.path); there = s.st_mtime_ns == p.mt or sources.text(p.path, PAGE * 2)
            except (OSError, No): there = None
            if type(there) is str and sha(there) not in (p.sha, new): k.note(p, {'what': 'text', 'text': there, 'values': p.values, 'chosen': p.chosen})        # somebody saved it by hand a moment ago: that is kept for Undo
            old = p.sha; p.sha = new
        k.index()
        if 'index' in k.later: raise k.later['index'][1]
        store(p.data, {'title': p.name, 'values': p.values, 'chosen': p.chosen, 'said': p.said[-50:], 'born': int(p.born), 'at': int(p.at), 'gone': p.gone} | ({'kept': p.kept} if p.kept else {}) | ({'text': p.text} if p.gone or p.text and there is None else {}))        # until its file stands
        if p.gone:
            try: os.unlink(p.path)
            except OSError: pass
        elif p.text and (there is None or old != new): store(p.path, p.text, new=there is None); p.mt = os.stat(p.path).st_mtime_ns; k.index()
        k.unsaved.discard(p); k.full = False
    def save(k, p, words=None):
        """The files, and with words also the history: one commit, only of this piece."""
        try: k.put(p)
        except OSError as e:        # a full disk: it stays in the memory, is tried again, and is said once. Nothing that rings or draws stops for it
            k.unsaved.add(p); k.pause = k.pause or k.at(30, k.quiet)
            if not k.full: k.full = True; k.speak(p, 'can not be saved, ' + ('the disk is full' if e.errno in (errno.ENOSPC, errno.EDQUOT) else 'its folder can not be written'))
            return
        if not words: return
        if not os.path.isdir(PIECES + '/.git'): git('init', '-q', '-b', 'main')
        for l in 'index.lock', 'HEAD.lock', 'refs/heads/main.lock':        # left by a git that the power ended
            try:
                if abs(time.time() - os.stat(f'{PIECES}/.git/{l}').st_mtime) > 60: os.unlink(f'{PIECES}/.git/{l}')
            except OSError: pass
        for f in *(f'{n}.piece' for n in {p.name, *p.names_had}), f'.data/{p.n}.json': git('add', '-A', '--', f)
        done = git('commit', '-m', flat(words)[:200])
        if done is None: return
        if done == '' and '' in (git('rev-parse', '--verify', 'HEAD^{commit}'), git('status', '--porcelain=v2', '--branch')):        # broken for good: a new one, and the old one stays beside it
            try: os.rename(PIECES + '/.git', f'{PIECES}/.git broken {time.time():.2f}')
            except FileNotFoundError: pass
            except OSError: return
            git('init', '-q', '-b', 'main'); git('add', '-A', '--', '.data', *(f for f in os.listdir(PIECES) if f.endswith('.piece') and f[0] != '.')); git('commit', '-m', flat(words)[:200])
        p.names_had.clear(); p.typed = False; p.told = time.time()
    def before(k, p):
        """What was typed until now goes into the history before something changes it."""
        if p.typed: k.save(p, 'What was typed')
    def typed(k, p):
        """After two seconds it is on the disk, after an hour in the history."""
        p.typed = True; k.unsaved.add(p); k.pause = k.pause or k.at(2, k.quiet)
    def quiet(k):
        k.pause = None; l = list(k.unsaved)
        for name, (what, _) in list(k.later.items()): k.hold(name, what)
        for p in l: k.save(p, 'What was typed' if p.typed and time.time() - p.told > 3600 else None)

    def note(k, p, what):
        """For Undo, also after a restart."""
        l = k.noted(p); l.append(what); del l[:-20]
        while len(s := json.dumps(k.undos, ensure_ascii=False)) > 4 << 20 and any(k.undos.values()): max(k.undos.values(), key=lambda l: len(json.dumps(l))).pop(0)
        k.hold('undo', lambda: s)
    def noted(k, p):
        if k.undos is None: k.undos = {n: [u for u in l if type(u) is dict and 'what' in u] for n, l in load(STATE + '/undo.json', {}).items() if type(l) is list}
        return k.undos.setdefault(str(p.n), [])
    def was(k, p): return {'what': 'text', 'text': p.text, 'values': json.loads(json.dumps(p.values)), 'chosen': list(p.chosen)}
    def become(k, p, text, words):
        """Another text for a piece. A changed title gives its file another name."""
        t = title(text)
        if t and t != p.name: k.called(p, k.free(t, p))
        p.text = titled(text, p.name); p.at = time.time(); p.mute = {}
        for t in [t for t in k.timers if t[0] == p.n and not has(p.text, t[1], 'Timer')]: del k.timers[t]; k.arm()
        k.save(p, words)
    def called(k, p, name):
        if name == p.name: return
        was = p.name
        try: move(p.path, f'{PIECES}/{name}.piece')
        except FileNotFoundError: pass
        p.name = name; p.names_had.add(was); p.box and p.box.say({'name': name})
        k.send(m := {'renamed': {'name': was, 'to': name}}, p); k.tell(m)

    def watch(k):
        if os.path.isdir(PIECES): k.home = libc.inotify_add_watch(k.ino, os.fsencode(PIECES), 0x3c8)        # written and closed, moved, made, deleted
    def changed(k, _):
        b, at = os.read(k.ino, 1 << 16), 0
        while at < len(b):
            wd, mask, _, n = struct.unpack_from('iIII', b, at); at += 16 + n
            if wd == k.home and (not n or b[at - n:at].rstrip(b'\0').endswith(b'.piece')): k.cancel(k.soon); k.soon = k.at(.3, k.reconcile)
            for l in list(k.looks.values()):
                if l.wd == wd: k.poke(l)
    def reconcile(k):
        """What happened to the files by hand: changed, renamed, thrown away, put there."""
        k.soon = None; k.watch()
        if not os.path.isdir(PIECES): return
        there = {f.name[:-6]: f.stat(follow_symlinks=False) for f in os.scandir(PIECES) if f.name.endswith('.piece') and f.name[0] != '.' and f.is_file(follow_symlinks=False)}; mine = {p.name: p for p in k.pieces.values() if not p.gone}
        lost = {n: p for n, p in mine.items() if n not in there}
        for name in there:
            p = mine.get(name)
            if p and there[name].st_mtime_ns == p.mt: continue
            try: text = sources.text(f'{PIECES}/{name}.piece', PAGE * 2).replace('\r\n', '\n'); mark = sha(text)
            except (OSError, No): continue
            if not p:
                p = next((p for p in lost.values() if p.sha == mark), None); same = next((g for g in k.pieces.values() if g.gone and g.sha == mark and g.mt == there[name].st_mtime_ns), None)
                if p: p.load(); del lost[p.name]; k.send(m := {'renamed': {'name': p.name, 'to': name}}, p); k.tell(m); p.names_had.add(p.name); p.name = name; text = titled(text, clean(name))        # the same content under another name
                elif same: p = same.load(); p.gone, p.name = False, name        # the very file of one that was thrown away: it came back, or the power went before it was gone
                else: p = k.born('', next((g.here for g in k.pieces.values() if g.gone and g.sha == mark), False)); p.name = name; text = titled(text, clean(name)) if alike(title(text)) in {alike(q.name) for q in k.pieces.values() if q is not p and not q.gone} else text        # a copy that got a name of its own keeps it
                if clean(name) != name or alike(name) in {alike(q.name) for q in k.pieces.values() if q is not p and not q.gone}: k.called(p, k.free(name, p))
            elif p.sha == mark: p.mt = there[name].st_mtime_ns; continue
            elif p.text is not None: k.note(p, k.was(p) | {'after': p.values}); k.forget(p)
            p.load(); p.mt = there[name].st_mtime_ns; p.sha = mark; k.become(p, text, 'Changed by hand'); k.fresh(p)
        for p in lost.values():
            p.load(); p.text = p.text or git('show', f'HEAD:./{p.name}.piece')
            if p.text: k.leave(p, 'Thrown away by hand')
            else: del k.pieces[p.n]; k.forget(p)        # it never got as far as the disk
    def forget(k, p):
        """Its yeses. They were for what the person saw then, and any program can write into this folder."""
        if k.allowed.pop(str(p.n), None): k.hold('allowed', lambda: k.allowed)
    def leave(k, p, words):
        """Thrown away: it keeps its number and what was typed, and loses its yeses, its timers and its name."""
        for t in [t for t in k.timers if t[0] == p.n]: del k.timers[t]; p.values[t[1]] = p.timer(t[1]) | {'until': 0, 'left': 0}
        p.gone, p.open, p.how, p.reads, p.alerts, p.draft = True, False, 'away', [], [], None; p.at = time.time()
        k.forget(p)
        for i in [i for i, a in k.asks.items() if a['p'] is p]: k.close(i, 'no')
        if p.box: p.box.end()
        k.send({'hide': p.name}, p); k.save(p, words); k.arm(); k.plan()

    # ---- words for the shell

    def tell(k, m):
        for c in list(k.ears): c.send(m)
        return bool(k.ears)
    def speak(k, p, words, undo=None):
        """A sentence for the person. Where the shell does not listen yet, the Line can still say it."""
        if not k.tell({'told': {'piece': p.name, 'words': words, 'undo': undo}} if undo is not None else {'says': {'piece': p.name, 'words': words}}):
            n = p.name.replace('"', "'"); k.job(lambda: run(LINE, 'say', flat(f'Piece "{n[:23] + "…" if len(n) > 24 else n}" {"" if undo is not None else "says: "}{words}')[:400]), lambda r: None)
    def state(k, p, state): k.tell({'piece': {'name': p.name, 'turn': p.turn, 'state': state, 'faults': p.faults if state in ('faulty', 'unfinished') else []}})
    def do_listen(k, c, m):
        k.ears.append(c); k.plan()
        for a in k.asks.values(): c.send({'ask': a['m']})
    def planning(k): return (k.mode if k.ears else json.loads(run(LINE, 'state')).get('mode')) == 'plan'        # while the shell does not listen, only the Line knows
    def do_mode(k, c, m): k.mode = m.get('is') if m.get('is') in ('ask', 'auto', 'plan', 'yolo') else 'ask'; k.plan()
    def do_warm(k, c, m):
        k.start()
        for s, a in ('cpu', {}), ('programs', {'by': 'net'}): k.job(sources.ALL[s], lambda r: None, a)
    def do_reading(k, c, m):
        s, a = m.get('source'), m.get('args') or {}
        if s in ('web', 'own', 'serial', 'weather', 'camera', *sources.WORLDS): raise No('Only a piece can read that')
        if type(s) is not str or s not in SOURCES: raise No('Not on this device')
        a = k.fit(None, SOURCES[s][0], a)
        def look():
            try: return sources.ALL[s](a)
            except Again: time.sleep(sources.LEAST); return sources.ALL[s](a)
        k.job(look, lambda r: c.send({'reading': {'silent': str(r) or 'Reading'} if isinstance(r, Exception) else {'v': r, 'at': time.time()}}))

    def do_list(k, c, m): return {'ok': True, 'pieces': list(k.entries())}
    def do_text(k, c, m): p = k.named(m.get('name')); return {'ok': True, 'name': p.name, 'text': present(p.text, p.values), 'values': p.values}
    def do_camera(k, c, m): return {'ok': True, 'on': next((p.name for l in k.looks.values() if l.source == 'camera' and 'v' in (l.res or {}) for p, *_ in l.users if p.how == 'middle'), '')}        # for desk: Astrid takes no picture of the screen while one shows the room
    def do_check(k, c, m):
        p = k.named(m.get('name')); i = f'check {next(k.numbers)}'; q = {'check': {'id': i, 'text': p.text}}; k.checks[i] = c, k.at(HANG, k.do_checked, c, {'id': i}), q; k.start(); k.send(q)
    def do_checked(k, c, m):
        a, e, _ = k.checks.pop(m.get('id'), (None, None, None)); k.cancel(e)
        if a: a.send({'ok': True, 'faults': m['faults']} if type(m.get('faults')) is list else {'error': 'The view does not answer'})
    def do_open(k, c, m):
        p = k.named(m.get('name'))
        if p.bad and p.bad == p.sha: raise No(f'"{p.name}" could not be drawn. Change its text first')
        k.show(p, c.who != 'astrid'); return {'ok': True, 'name': p.name}
    def show(k, p, middle):
        p.at = time.time(); p.open, p.mute, p.wait = True, {}, ''; p.nos = set() if middle else p.nos; k.index(); k.start(); k.fresh(p, middle)
    def do_place(k, c, m):
        """Beside the work, as it was when the person signed out. A box is not started for that: its place says how."""
        p = k.named(m.get('name'))
        if p.boxed and not p.box: p.at = time.time(); p.open = True; k.waits_for(p, 'Enter starts it'); k.index(); k.start(); k.fresh(p); return {'ok': True, 'name': p.name}
        k.show(p, False); return {'ok': True, 'name': p.name}
    def do_throw(k, c, m): p = k.named(m.get('name')); k.before(p); k.note(p, {'what': 'throw', 'open': p.open}); k.leave(p, f'Thrown away: {p.name}'); k.speak(p, 'is thrown away', True); return {'ok': True, 'name': p.name}
    def do_back(k, c, m): p = k.named(m.get('name'), gone=True); k.back(p); return {'ok': True, 'name': p.name}
    def back(k, p):
        if not p.text: raise No(f'The text of {p.name} is not there any more')
        k.tell({'undone': {'name': p.name}}); p.name = k.free(p.name); p.gone, p.mt, p.sha, p.at = False, 0, '', time.time(); p.text = titled(p.text, p.name); k.save(p, f'Brought back: {p.name}')
    def do_rename(k, c, m):
        p = k.named(m.get('name')); to = clean(m.get('to') or '')
        if not to: raise No('Say the new name too')
        if not ROOT.search(head(p.text)): raise No('Its first line has no name')
        k.before(p); k.note(p, k.was(p) | {'after': p.values}); k.become(p, titled(p.text, to), f'Renamed: {p.name} to {to}'); k.fresh(p); return {'ok': True, 'name': p.name}
    def do_add(k, c, m):
        try: text = sources.text(os.path.realpath(m.get('file') or ''), PAGE * 2).replace('\r\n', '\n')
        except OSError: raise No('There is no such file') from None
        if not title(text): raise No('This is not a piece')
        p = k.born(title(text), False); p.text = titled(text, p.name); k.save(p, f'Added: {p.name}'); return {'ok': True, 'name': p.name}

    def do_undo(k, c, m):
        p = next((p for p in sorted(k.pieces.values(), key=lambda p: -p.at) if p.name == m.get('name')), None) or k.named(m.get('name')); p.load()
        l = k.noted(p)
        def done(words, how='undone'): k.did(p, '', how, words); how == 'undone' and k.tell({'undone': {'name': p.name}}); c.who == 'shell' and c.send({'ok': True, 'words': words} if how == 'undone' else {'error': words})
        while l and l[-1]['what'] == 'throw' and not p.gone: l.pop()        # brought back in another way
        if not l: return done('There is nothing to take back', 'refused')
        u = l.pop(); k.hold('undo', lambda: k.undos)
        if u['what'] == 'throw': k.back(p); u.get('open') and k.show(p, False); return done(f'{p.name} is back')
        if u['what'] == 'text':
            k.before(p); running = {t: p.values.get(t) for n, t in k.timers if n == p.n}; p.values, p.chosen = again(p.values, u['values'], u.get('after')) | running, u['chosen']; k.become(p, u['text'], 'Taken back'); k.fresh(p); return done('Put back as it was')
        def gone():
            if u['what'] == 'trashed': n = actions.untrash(u['gone']); return f'{os.path.basename(u["gone"][0][0])} is back' if n == 1 else f'{n} files are back'
            there = [(f, m) for f, *m in u['files'] if os.path.exists(f)]; mine = [f for f, m in there if stamp(f)[:len(m)] == m]        # only what is still as it was made: a table that the person went on with is theirs
            if not mine: raise Over('You have changed it since. It stays' if there else 'It is not there any more')
            actions.trash(*mine); return (f'{os.path.basename(mine[0])} is in the trash' if len(mine) == 1 else f'The {len(mine)} copies are in the trash') + (', and what you changed stays' if len(mine) < len(there) else '')
        k.job(gone, lambda r: isinstance(r, Exception) and not isinstance(r, Over) and k.note(p, u) or done(str(r), 'refused' if isinstance(r, Exception) else 'undone'))

    # ---- what Astrid writes, on its way to the view

    def do_draw(k, c, m):
        kind, text, turn, still = m.get('kind'), m.get('text'), m.get('turn'), m.get('open') is True
        if kind not in ('piece', 'change') or not text or not turn: return
        if len(head(text)) > LONG: text = head(text)[:LONG].rpartition('\n')[0] + '\n'
        p = next((p for p in k.pieces.values() if p.turn == turn and not p.gone), None); why = flat(m.get('why') or '')[:500]
        if kind == 'change':
            if not p:
                p = k.named(m.get('on')); k.before(p); p.turn = turn
                if why: p.said.append(why)
            if p.bad and p.bad == p.sha: return k.state(p, 'undrawable')
            p.open = True; p.there or k.fresh(p)
        else:
            if not p:
                if not title(text): return
                p = k.born(title(text), True, why); p.turn = turn
            text = titled('# piece 1\n' + re.sub(r'\A\s*# piece \d+[^\n]*\n', '', text), p.name); p.text = text
        if not still: p.wrote = time.monotonic(); p.own = ' '.join([*p.own.split(), *(sha(t.strip()) for n, t in sections(text).items() if n != 'page')][-20:])
        p.open = True; p.faults = []; p.cut = m.get('cut') is True; p.draft = {'draw': {'name': p.name, 'kind': kind, 'text': text, 'open': still, 'cut': p.cut}}
        k.state(p, 'growing'); k.start(); k.send(p.draft, p)
        if kind == 'piece' and p.boxed: k.box(p); p.box and p.box.write(p.page, not still)        # it starts at the first line, and the page grows in it
        if kind == 'piece' and not still: k.save(p, why or f'Made: {p.name}')
        elif kind == 'piece' and p not in k.unsaved: k.unsaved.add(p); k.at(1, lambda: p in k.unsaved and k.save(p)) if p.mt else k.save(p)        # from its first line on, then once a second
    def do_keep(k, c, m):
        """The view has put a text together and checked it, or found a mistake in one that was saved by hand."""
        p = k.named(m.get('name')); f = m.get('faults'); p.faults = f[:20] if type(f) is list else []; p.faults = p.faults or not (p.over and p.over[0]['draw']['kind'] == 'change') and p.box and p.box.wrong or []; text = m.get('text')        # after a change the box still has the page before
        if type(text) is not str or not p.over: return k.state(p, 'faulty' if p.faults else 'ready')
        draft = p.over.pop(0); p.draft = None if p.draft is draft else p.draft
        if len(head(text)) > LONG or len(text) > LONG + PAGE: return
        change = draft['draw']['kind'] == 'change'
        w = k.was(p)
        if change and type(m.get('values')) is dict:        # what the view left out gave way to another start, written by her
            for n in [n for n in p.values if n not in m['values'] and has(text, n, 'Field', 'Choice', 'Slider')]: del p.values[n]; p.chosen = [x for x in p.chosen if x != n]
        for n, v in (m.get('values') if type(m.get('values')) is dict else {}).items():
            old = p.values.get(n)
            if type(old) is dict and 'minutes' in old:        # a timer whose minutes were changed keeps the time that is gone
                if type(v) is dict and bool(old.get('until')) == bool(v.get('until')) and all(scalar(v.get(x, 0)) for x in ('minutes', 'until', 'left')): p.values[n] = old | {x: v.get(x, 0) for x in ('minutes', 'until', 'left')}; k.timers.update({(p.n, n): v['until']} if v.get('until') else {})
            elif not has(text, n, 'Keep') and re.fullmatch(r'\w{1,64}', n) and len(json.dumps(v)) < 1 << 20:
                if n in p.chosen and v != old: p.chosen.remove(n)        # another start, written by her, is no choice of the person
                p.values[n] = v; v is None and p.values.pop(n)
        if change: k.note(p, w | {'after': k.was(p)['values']})
        if change or text.strip() != p.text.strip(): k.become(p, text, p.said[-1] if change and p.said else f'Put right: {p.name}')
        k.state(p, 'unfinished' if p.cut else 'faulty' if p.faults else 'ready'); k.arm()
        if change or p.box: k.fresh(p)

    # ---- the view. It gets one thing after the other, so that it is known at which one it fell

    def start(k):
        if not k.view and time.monotonic() - k.begun > 1: k.begun = time.monotonic(); k.job(lambda: run('systemctl', '--user', 'start', '--no-block', VIEW), lambda r: None)
    def send(k, m, p=None):
        what, = m; key = m[what].get('key') if what == 'read' else None
        if not k.view: return
        for x in [x for x in k.todo if x[1] is p and what in x[0] and (key is None or x[0]['read']['key'] == key) and what in ('show', 'draw', 'read') and not (what == 'draw' and (m['draw']['kind'] != x[0]['draw']['kind'] or not x[0]['draw']['open']))]: k.todo.remove(x)        # the newer one says it all
        k.todo.append((m, p)); k.pump()
    def pump(k):
        while k.view and k.todo and not k.waits:
            m, p = k.todo.popleft(); what, = m; k.view.send(m)
            if what == 'draw' and not m['draw']['open']: p.over.append(m)
            if what in ('show', 'draw'): p.there = True; k.waits = p, 'drawn'; k.late = k.at(HANG, k.hung)
            elif what == 'read' and time.monotonic() < k.careful: k.view.send({'there': next(k.numbers)}); k.waits = p, 'here'; k.late = k.at(HANG, k.hung)
            elif what == 'read' and not k.probe and time.monotonic() - k.probed >= 5: k.view.send({'there': next(k.numbers)}); k.probe = k.at(HANG, k.hung)
    def answered(k, word):
        if k.waits and k.waits[1] == word: k.waits = None; k.cancel(k.late); k.pump()
    def do_drawn(k, c, m): k.answered('drawn')
    def do_here(k, c, m): k.cancel(k.probe); k.probe = None; k.probed = time.monotonic(); k.answered('here')
    def do_draws(k, c, m):
        old, k.view = k.view, c
        if old and old is not c: old.close()
        k.todo.clear(); k.cancel(k.late); k.cancel(k.probe); k.waits = k.probe = None; k.index()
        for p in sorted((p for p in k.pieces.values() if p.open), key=lambda p: p.at):        # in the order they came, as each finds the next free place
            if not p.draft or p.draft['draw']['kind'] == 'change': k.fresh(p)
            if p.draft: k.send(p.draft, p)
        for _, _, q in k.checks.values(): k.send(q)
    def fresh(k, p, middle=False):
        if not p.open: return
        k.send({'show': {'name': p.name, 'text': p.text, 'values': p.values, 'middle': middle}}, p)
        if not p.boxed: return p.box and p.box.end()
        k.boxes(p) if p.box or p.wait else k.box(p, middle or p.how == 'middle'); p.box and p.box.write(p.page, True)
    def hung(k): k.job(lambda: run('systemctl', '--user', 'kill', '-s', 'KILL', VIEW), lambda r: None); k.view and k.view.close()
    def fell(k):
        """The view is gone. It gets everything again. The piece at which it falls twice stays away until its text changes."""
        p, k.view, k.waits = k.waits and k.waits[0], None, None; k.cancel(k.late); k.cancel(k.probe); k.probe = None; k.todo.clear(); now = time.monotonic()
        for q in k.pieces.values(): q.there, q.how, q.mute, q.over = False, 'away', {}, []
        k.plan(); k.index()
        if not any(q.open for q in k.pieces.values()): return
        k.fault, had = p, k.fault
        if p and p is had and now < k.careful: p.bad, p.open, p.draft = p.sha or sha(p.text), False, None; k.index(); k.state(p, 'undrawable')
        k.careful = now + CAREFUL; k.falls = [t for t in k.falls if now - t < 60] + [now]; k.begun = -9; k.at(min(30, .1 * 2 ** (len(k.falls) - 1)), k.start)

    def did(k, p, at, how, words=''): k.send({'did': {'name': p.name, 'at': at, 'how': how, 'words': words}}, p)
    def do_gives(k, c, m):
        p = k.named(m.get('name'))
        if type(m.get('values')) is dict: p.gives = m['values']
        if type(m.get('foot')) is str: p.foot = m['foot'][:300]
        if type(m.get('light')) is bool: p.light = m['light']
        if type(m.get('glass')) is bool: p.glass = m['glass']
        if p.box: p.box.given(); type(m.get('back')) is dict and p.box.say({'back': m['back']})

    # ---- reading. What nobody sees is not read, and what two see is read once

    def fit(k, p, kinds, args, typed=None):
        """Arguments of exactly the kinds that the table names. A text of the piece's own that must be written out in it is looked up there."""
        if type(args) is not dict or set(args) - set(kinds): raise No('Not on this device')
        out = {}
        for n, (may, kind) in kinds.items():
            v = args.get(n)
            if v is None and may: continue
            one = kind.split('|')
            ok = v in one if len(one) > 1 else type(v) in (int, float) and math.isfinite(v) if kind == 'number' else scalar(v) and type(v) is not bool if kind == 'time' else scalar(v, 1 << 20) if kind == 'any' else type(v) is dict and len(v) <= 64 and all(scalar(x) or x is None or type(x) is dict for x in v.values()) if kind in ('row', 'object') \
                else type(v) is list and 0 < len(v) <= sources.MOST if kind == 'files' else type(v) is list and 0 < len(v) <= 100000 and all(type(x) is dict and all(scalar(y) or y is None for y in x.values()) for x in v) if kind == 'rows' else type(v) is list and all(type(x) is str for x in v) if kind == 'list' else type(v) is list and len(v) == 3 and all(type(x) in (int, float) for x in v[:2]) and type(v[2]) is str and re.fullmatch(r'(device|place|drive|photo|column)/[\w.-]{1,80}', v[2], re.A) if kind == 'point' else type(v) is str and 0 < len(v) <= 4000
            if not ok or kind == 'row' and not v: raise No('Something for it is still empty' if v in (None, '', []) else 'That does not fit')
            if kind in ('address', 'link', 'written') and v not in written(p.text): raise No('It has to be written in the piece')
            if kind in ('address', 'link'): address(v, typed or {})
            if kind in ('Timer', 'List', 'Keep') and not has(p.text, v, kind): raise No('That does not fit')
            if kind == 'process' and v not in p.given: raise No('This program did not come from here')
            out[n] = v
        return out

    def do_seen(k, c, m):
        p = next((p for p in k.pieces.values() if p.name == m.get('name') and not p.gone), None)
        if not p or p.shut and not p.open: return        # its window was just closed, and the view had not heard of it
        p.load(); reads = m.get('reads'); back = p.how == 'away'; p.how = m.get('how') if m.get('how') in ('middle', 'rest') and reads is not None else 'away'
        if type(reads) is not list: p.open, p.reads, p.there = False, [], False
        else: p.open = p.there = True; p.reads = [r for r in reads[:100] if type(r) is dict and type(r.get('key')) is str]
        if type(m.get('alerts')) is list:
            old = {same({x: v for x, v in a.items() if x != 'was'}): a.get('was', False) for a in p.alerts}; new = [{x: a.get(x) for x in ('words', 'source', 'args', 'field', 'is', 'than')} for a in m['alerts'][:20] if type(a) is dict and scalar(a.get('words'), 500) and scalar(a.get('than'))]; new = [a | {'was': old.get(same(a), False)} for a in new]
            if new != p.alerts: p.alerts = new; k.index()
        if back: p.mute = {}; p.nos = {x for x in p.nos if x[0] != 'late'}
        if p.box: p.box.seen(p.how) if p.open else p.box.end()
        elif p.open and p.boxed and not p.old and (p.how == 'middle' and p.auto or not p.wait and m.get('waits') is not True): k.box(p, p.how == 'middle')        # called, or another keeper had it
        k.plan(back and p)

    def plan(k, back=None):
        """Which looks are wanted now, how often, and by whom."""
        want, slow = {}, None
        for p in k.pieces.values():
            reads = [r for r in p.reads if p.how != 'away' or r.get('source') == 'camera']        # a camera is told to rest also where nobody sees it, or its last word would count when it comes back
            if p.gone or not (reads or p.alerts): continue
            for r, alert in [(r, False) for r in reads] + [(a, True) for a in p.alerts]:
                s, typed, key = r.get('source'), r.get('typed') if type(r.get('typed')) is dict else {}, r.get('key')
                try:
                    if type(s) is not str or s not in SOURCES: raise No('Not on this device')
                    p.load(); every = SOURCES[s][1] or (SELDOM if s in sources.WORLDS else 0); a = k.fit(p, SOURCES[s][0], r.get('args') or {}, typed); pace = max(every, r['every'] if type(r.get('every')) in (int, float) and 0 < r['every'] < 1e7 else 0); why, a = k.gate(p, s, a, typed, pace, alert)
                    if why: raise No(why)
                except No as e:
                    if not alert and p.mute.get(key) != str(e): p.mute[key] = str(e); k.send({'read': {'key': key, 'silent': str(e), 'at': time.time()}}, p)
                    continue
                slow = (SLOW if peek_battery() else REST) if slow is None and p.how == 'rest' else slow; p.mute.pop(key, None)
                want.setdefault(same([s, {x: v for x, v in a.items() if x != 'last'}]), (s, a, []))[2].append((p, None if alert else key, max(pace or 10, WATCH) if alert else max(pace or 10, slow if p.how == 'rest' else 0), r))
        for i in [i for i in k.looks if i not in want]: k.deaf(k.looks.pop(i))
        now = time.monotonic()
        for i, (s, a, users) in want.items():
            l = k.looks.get(i) or k.looks.setdefault(i, Look(s, a)); known = {(p.n, key) for p, key, *_ in l.users}; l.users = users; l.pace = min(u[2] for u in users)
            if l.res and now - l.last < l.pace:
                for p, key, *_ in users:
                    if key is not None and ((p.n, key) not in known or p is back): k.give(l, p, key)
            if l.last: l.due = min(l.due, max(now, l.last + l.pace))
            k.listen(l)
        k.cancel(k.again); k.again = k.at(60, k.plan) if slow else None        # the plug may be in or out by then
        k.tick()
    def tick(k):
        k.cancel(k.next); k.next = None; now = time.monotonic()
        for l in list(k.looks.values()):
            if l.due <= now + .02 and not l.busy: l.busy = True; k.job(sources.ALL[l.source], lambda r, l=l: k.looked(l, r), l.args)
        due = [l.due for l in k.looks.values() if not l.busy]
        if due: k.next = k.at(max(.02, min(due) - now), k.tick)
    def looked(k, l, r):
        l.busy = False; now = time.monotonic()
        if isinstance(r, Again): l.due = now + sources.LEAST; return k.tick()
        l.res = {'silent': str(r)} if isinstance(r, No) else {'v': r}; l.res['at'] = time.time(); l.last = now; pace = min(l.pace, 60) if isinstance(r, No) and l.source not in sources.WORLDS else l.pace; l.due = math.ceil(now + pace - .5) if pace >= 1 else now + pace        # all on the same tick, so that the laptop wakes once for all
        if l not in k.looks.values(): return
        k.listen(l)
        for p, key, _, r in l.users:
            if key is not None: k.give(l, p, key)
            else: k.alert(p, r, l.res)
        k.tick()
    def give(k, l, p, key):
        """A reading for a piece. From now on it may name the programs and files in it."""
        v = l.res.get('v') or {}
        if l.source == 'programs':
            for r in v.get('rows', []): p.given[r['process']] = True; p.names[r['process']] = flat(r['name'])[:40]
        if l.source == 'files':
            mine = l.args['in'] in [p.values.get(c) for c in p.chosen]; top = os.path.realpath(os.path.expanduser(l.args['in'])) + '/'        # the folder was the person's choice, not Astrid's. What a link in it leads to was not
            for f in [r['file'] for r in v.get('rows', [])]: p.given[f] = mine and f.startswith(top)
        while len(p.given) > 20000: f = next(iter(p.given)); del p.given[f]; p.names.pop(f, None)
        k.send({'read': {'key': key, **l.res}}, p)
    def alert(k, p, a, res):
        v = (res.get('v') or {}).get(a['field']); than = a['than']
        if type(v) is dict or v is None or a['is'] != 'equal' and not (type(v) in (int, float) and type(than) in (int, float)): return        # what is not known is no reason to speak
        now = {'below': lambda: v < than, 'above': lambda: v > than, 'equal': lambda: v == than}.get(a['is'], lambda: False)()
        if now != a['was']: a['was'] = now; k.index(); now and k.warn(p, a['words'])
    def warn(k, p, words):
        """Three sentences in an hour, then one that it is quiet now: a value that goes up and down around a limit would talk all day."""
        p.loud = [t for t in p.loud if time.time() - t < 3600]
        if len(p.loud) < 4: p.loud.append(time.time()); k.speak(p, words) if len(p.loud) < 4 else k.speak(p, 'said a lot and is quiet for an hour now', False)

    def listen(k, l):
        """Where the system tells that something changed, nobody has to look."""
        if l.source in sources.WATCH and not l.child:
            try: l.child = subprocess.Popen(sources.WATCH[l.source](l.args), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            except (OSError, No): return
            os.set_blocking(l.child.stdout.fileno(), False); l.tail = b''; k.sel.register(l.child.stdout, 1, lambda _: k.says(l))
        if l.source in sources.FOLDER:        # each time: the folder may be another one of the same name by now
            try: l.wd = libc.inotify_add_watch(k.ino, os.fsencode(sources.FOLDER[l.source](l.args)), 0x3c8)
            except No: pass
    def says(k, l):
        b = os.read(l.child.stdout.fileno(), 1 << 16)
        if not b:
            k.deaf(l)
            if l.args.pop('last', None): k.poke(l)        # whoever listened is gone, and what it said last counts no more
            return
        *lines, l.tail = (l.tail + b)[-(1 << 16):].split(b'\n'); lines = [x.decode(errors='replace').strip() for x in lines if re.search(sources.TELLS.get(l.source, '').encode(), x)]
        if lines and l.source in ('serial', 'camera'): l.args['last'] = flat(lines[-1])[:2000]
        if lines: k.poke(l)
    def poke(k, l): l.due = min(l.due, max(time.monotonic() + .1, l.last + .5)); k.tick()
    def deaf(k, l):
        if l.child: k.sel.unregister(l.child.stdout); l.child.stdout.close(); l.child.terminate(); threading.Thread(target=l.child.wait, daemon=True).start(); l.child = None
        if l.wd is not None and l.wd not in [k.home] + [x.wd for x in k.looks.values() if x is not l]: libc.inotify_rm_watch(k.ino, l.wd)
        l.wd = None

    def gate(k, p, s, a, typed, pace, alert=False):
        """(why it may not be read yet, the arguments as the source wants them). Where only the person's yes is missing, it asks."""
        def asks(what, words, lines=(), free=False, never=False):
            name = what[1] if what[0] != 'own' else 'the program in it'
            if any(what[1] in k.allowed.get(str(p.n), {}).get(w, []) for w in {what[0], 'sent' if what[0] == 'web' else what[0]}) or free: return ''
            if never: return 'Not in the mode Plan'
            if what in p.nos: return f'You said no to {name}'
            if ('late', what) not in p.nos and not any(q['p'] is p and not q['m']['pressed'] for q in k.asks.values()):
                k.ask(p, words, lambda x: k.allow(p, *what), lambda how: p.nos.add(what if how == 'no' else ('late', what)), lines)
            return f'Waits for your yes: {name}'
        if s == 'web':
            host = address(a['address'], typed)[0]; sent = any(has(p.text, n, 'Field') for n in re.findall(r'\{(\w+)\}', a['address'])); what = 'sent' if sent else 'web', host        # what the person types goes out only with a yes that says so
            why = asks(what, (f'wants to send what you type to {host}, and read the answer {often(pace)}' if sent else f'wants to read {host} {often(pace)}'), free=k.mode == 'yolo' and p.here, never=k.mode == 'plan')
            if not why and k.mode == 'yolo' and p.here and ('told', what) not in p.nos: p.nos.add(('told', what)); k.speak(p, f'sends what you type to {host}' if sent else f'reads {host} {often(pace)}', False)
            return why, a | {'typed': {n: v for n, v in typed.items() if scalar(v, 500)}, 'of': p.n}
        if s == 'camera':
            if p.how != 'middle': return 'The camera rests', a
            name = sources.camera(a.get('device') or '')[1]; return asks(('camera', name), f'wants to show what {name} sees. Only while it stands in the middle, and nothing is kept'), a
        if s == 'serial': dev = os.path.basename(sources.port(a['device'])); return asks(('serial', dev), f'wants to listen to the device {dev}'), a | {'of': p.n}
        if s == 'own':
            t = sections(p.text).get(a['name'])
            if t is None or a['name'] == 'page': raise No(f'There is no program called {a["name"][:40]} in it')
            mark = sha(t.strip()); reads = [f'It may read {actions.short(r)}' for r in sources.script(t)[1]] or ['It can read none of your files']; l = t.strip().splitlines(); most = 11 - len(reads); left = len(l) - most
            more = [f'and {actions.some(left, "more line")}. Open its source to see them'] if left > 0 else ['Some lines are longer. Open its source to see all'] if any(len(x) > 120 for x in l) else []
            return asks(('own', mark), 'wants to run a program of its own, without network' + (f', {often(pace)}' if pace else ''), reads + [x[:119] + '…' if len(x) > 120 else x for x in l[:most]] + more, p.here and mark in p.own.split() and k.mode in ('auto', 'yolo'), k.mode == 'plan'), {'name': a['name'], 'script': t}
        if s == 'weather' and not a.get('place'):
            if not k.place: k.where(p); return 'Waits for your town', a
            return '', a | {'place': k.place}
        return '', a
    def allow(k, p, kind, what): l = k.allowed.setdefault(str(p.n), {}).setdefault(kind, []); what in l or l.append(what); k.hold('allowed', lambda: k.allowed); k.plan()
    def do_where(k, c, m):
        """The person wants to say it now, though a question for it was refused or missed."""
        p = k.named(m.get('name')); p.nos -= {('late', 'place'), ('no', 'place')}; k.where(p, pressed=True)
    def where(k, p, words='Your place, for the weather? weather.gov will know it', again=False, pressed=False):
        q = next((q for q in k.asks.values() if q['m']['needs']), None)
        if q or not again and {('late', 'place'), ('no', 'place')} & p.nos: return q and pressed and k.tell({'ask': q['m'] | {'pressed': True}})
        def known(r, text):
            if isinstance(r, Exception): return k.where(p, str(r), True, pressed)
            k.place = ', '.join(r[:2]); k.hold('place', lambda: {'place': k.place}); k.plan()
        k.ask(p, words, lambda x: k.job(sources.town, lambda r: known(r, x), x or ''), lambda how: p.nos.add((how, 'place')), pressed=pressed, needs='place')

    # ---- questions. They stand in the Line, in our words, and only the shell can answer them

    def ask(k, p, words, yes, no, lines=(), always=None, pressed=False, needs=None, of=None):
        i = f'{next(k.numbers)}-{os.urandom(4).hex()}'; m = {'id': i, 'piece': p.name, 'words': words, 'lines': list(lines), 'hard': False, 'always': bool(always), 'pressed': pressed, 'needs': needs, 'until': int(time.time() + ASK)}
        k.asks[i] = {'p': p, 'm': m, 'yes': yes, 'no': no, 'always': always, 'of': of, 'end': k.at(ASK, k.close, i, 'late')}; k.tell({'ask': m})
    def close(k, i, how, text=None, always=False):
        a = k.asks.pop(i, None)
        if not a: return
        k.cancel(a['end']); k.tell({'asked': {'id': i, 'how': how}})
        if how != 'yes': a['no'](how); k.plan(); return
        if always and a['always']: k.allow(a['p'], 'do', a['always'])
        a['yes'](text)
    def do_yes(k, c, m): k.close(m.get('id'), 'yes', m.get('text'), m.get('always') is True)
    def do_no(k, c, m): k.close(m.get('id'), 'no')

    # ---- doing

    def do_act(k, c, m):
        p, at, a, typed = k.named(m.get('name')), m.get('at') or '', m.get('action'), m.get('typed') if type(m.get('typed')) is dict else {}
        p.shows = m['shows'][:8000] if type(m.get('shows')) is str else ''; k.press(p, at, a, m.get('args') or {}, typed, c.who)
    def press(k, p, at, *a):
        try: k.act(p, at, *a)
        except (No, OSError) as e: k.did(p, at, 'refused', lacks(e) if isinstance(e, OSError) else str(e))
    def act(k, p, at, a, raw, typed, who, yes=False):
        if type(a) is not str or a not in ACTIONS: raise No('There is no such button')
        kind, kinds = ACTIONS[a]; own = {'timer.start': 'Timer', 'timer.stop': 'Timer', 'web.open': 'Link', 'table.save': 'Hours', 'world.show': 'Map'}.get(a)
        if not re.search(rf'\bDo\(\s*["“]{re.escape(a)}["”]' + (rf'|\b{own}\(' if own else ''), head(p.text)): raise No('There is no such button in this piece')        # whoever draws it: only what stands in its text
        args = k.fit(p, kinds, raw, typed); mine = True
        if a in ('service.restart',) or a.startswith('system.'):
            words = written(p.text) | {v for v in p.values.values() if type(v) is str}
            if any(x not in words for v in args.values() for x in (v if type(v) is list else [v])): raise No('Only names that are written in the piece')
        for n, (_, w) in kinds.items():
            if w not in ('file', 'files', 'folder') or n not in args: continue
            l = [x.get('file') if type(x) is dict else x for x in (args[n] if w == 'files' else [args[n]])]; chosen = [p.values.get(c) for c in p.chosen]
            if not all(type(x) is str for x in l): raise No('That does not fit')
            for x in l:
                if x not in chosen: mine = mine and p.given.get(x) is True
                if x not in chosen and x not in p.given and not (x in written(p.text) and (w == 'folder' or kind == 'free')): raise No(f'{os.path.basename(x)} did not come from here')
            l = [inside(x, 'folder' if w == 'folder' else 'file') for x in dict.fromkeys(l)]; args[n] = l if w == 'files' else l[0]
        if a == 'web.open': args = {'link': 'https://' + ''.join(address(args['link'], typed))}
        canon = same([a, args]); how = verdict(kind, a, k.mode, p.here, p.boxed, mine, kind != 'free' and actions.held())
        if how == 'no': raise No('Not in the mode Plan' if k.mode == 'plan' else 'A page cannot write to Astrid' if a == 'ask' else 'Not while Astrid works in a window')
        if how == 'ask' and not yes and not (p.here and canon in k.allowed.get(str(p.n), {}).get('do', [])):
            if any(q['p'] is p and q['of'] == canon for q in k.asks.values()): return
            words, lines = actions.QUESTIONS[a](Doing(p), args); k.did(p, at, 'waits', 'The Line asks you')
            k.ask(p, words, lambda _: k.press(p, at, a, raw, typed, who, True), lambda h: k.did(p, at, 'refused', 'Nobody answered' if h == 'late' else ''), lines, canon if p.here and a != 'program.end' else None, True, of=canon); return
        if a in MINE: return MINE[a](k, p, at, args, typed, who)
        if a == 'picture.save' and p.box:
            for n, words in p.box.odd.items():
                if p.box.came[n] < 1: raise No(words)
        job = p.n, at
        if job in k.running:        # a hand on a slider: the last one counts
            if 'to' in args and kind == 'free': k.running[job] = raw
            return
        k.running[job] = None; d = Doing(p, getattr(p.box, 'picture', b'')); kind != 'free' and k.did(p, at, 'waits', '')
        def done(r):
            more = k.running.pop(job); bad = isinstance(r, Exception)
            if d.files: k.note(p, {'what': 'made', 'files': d.files})
            if d.gone: k.note(p, {'what': 'trashed', 'gone': d.gone})
            k.did(p, at, 'refused' if bad else 'done', str(r))
            if kind != 'free' and not bad: k.speak(p, r, bool(d.files or d.gone))
            if a == 'picture.save' and not bad and p.box: p.box.say({'loose': False})
            if more: k.press(p, at, a, more, typed, who)
        k.job(lambda: actions.ALL[a](d, **args), done)

    def do_chose(k, c, m):
        p, at, v = k.named(m.get('name')), m.get('at') or '', m.get('value'); f, i = part(p.text, at); l = places(p.text, i) if f == 'Field' else []; kind = p.text[slice(*l[1])].strip()[1:-1] if len(l) > 1 else ''
        row = lambda x: type(x) is dict and scalar(x.get('words')) and type(x.get('done', False)) is bool; span = lambda x: type(x) is list and len(x) == 2 and all(type(t) in (int, float) for t in x)
        if v is not None and not (has(p.text, at, 'Field', 'Choice', 'Slider') and scalar(v, 32000) or has(p.text, at, 'List') and type(v) is list and len(v) <= 5000 and all(map(row, v)) or has(p.text, at, 'Hours') and type(v) is dict and type(v.get('since', 0)) in (int, float) and type(v.get('spans')) is list and all(map(span, v['spans']))): raise No('That does not fit')
        if kind in ('file', 'folder'): p.chosen = [x for x in p.chosen if x != at] + [at] * (v is not None and m.get('held') is not True and not actions.held())        # a window that Astrid held when the dialog opened: she may have chosen
        if v is None: p.values.pop(at, None)
        else: p.values[at] = v
        k.typed(p)
        if kind in ('place', 'site') and v: k.job(sources.town if kind == 'place' else sources.site, lambda r: isinstance(r, No) and k.did(p, at, 'refused', str(r)), v)

    # What changes only the piece itself is done at once
    def m_open(k, p, at, a, *_): k.do_open(Who('view'), {'name': a['name']})
    def m_copy(k, p, at, a, *_): k.did(p, at, *(('done', 'Copied') if k.tell({'copy': str(a['value'])}) else ('refused', 'The Line does not listen')))
    def m_ask(k, p, at, a, *_):
        k.did(p, at, *(('done', '') if k.tell({'line': {'words': a['words'], 'data': p.shows or None}}) else ('refused', 'The Line does not listen')))
    def m_start(k, p, at, a, typed, who):
        n = a['timer']; t = p.timer(n); go = who == 'view' and t.get('left')
        if who == 'view' and t.get('until'): return
        minutes = t['minutes'] if go else typed.get(n) if type(typed.get(n)) in (int, float) else number(p.text, n, 1)
        if not minutes or not 0 < minutes <= 60 * 24 * 366: raise No('Type how many minutes')
        until = time.time() + (t['left'] if go else minutes * 60); p.values[n] = {'minutes': minutes, 'until': until, 'left': 0, 'rang': 0}; k.timers[p.n, n] = until; k.ticks(p)
    def m_stop(k, p, at, a, *_):
        n = a['timer']; t = p.timer(n); until = k.timers.pop((p.n, n), 0)
        if t: p.values[n] = {'minutes': t['minutes'], 'until': 0, 'left': max(1, until - time.time()) if until else 0, 'rang': 0}; k.ticks(p)
    def m_add(k, p, at, a, *_): l = p.values.get(a['list']); p.values[a['list']] = (l if type(l) is list else began(p.text, a['list'])) + [{'words': flat(a['words']), 'done': False}]; k.typed(p); k.fresh(p)
    def m_keep(k, p, at, a, *_):
        cols, row = columns(p.text, a['keep']), {n: v for n, v in a['row'].items() if n != 'when'}
        if set(row) - set(cols) or any(type(v) not in (int, float) if cols[n] in ('number', 'money') else not scalar(v) for n, v in row.items()): raise No('That does not fit into the table')
        p.values.setdefault(a['keep'], []).append({'when': time.time(), **row}); k.typed(p); k.fresh(p)
    def takes(k, p, at, f, words):
        """Empties something of the piece's own. What was there goes into the history first."""
        k.before(p); w = k.was(p); f(); k.note(p, w | {'after': k.was(p)['values']}); k.save(p, words); k.fresh(p); k.did(p, at, 'done', words); k.speak(p, words, True)
    def m_clear(k, p, at, a, *_): k.takes(p, at, lambda: p.values.update({a['list']: []}), 'emptied a list')
    def m_remove(k, p, at, a, *_):
        l = p.values.get(a['keep']) or []; i = next((i for i, r in enumerate(l) if same(r) == same(a['row'])), None)
        if i is None: raise No('This row is not there any more')
        k.takes(p, at, lambda: p.values.update({a['keep']: l[:i] + l[i + 1:]}), 'removed a row')

    # ---- timers. They ring when the piece is closed, and say it when the laptop slept

    def ticks(k, p): p.at = time.time(); p.typed = True; k.arm(); k.save(p); k.fresh(p)
    def arm(k):
        k.base = (k.base or base()) if k.timers else None
        os.timerfd_settime(k.clock, flags=os.TFD_TIMER_ABSTIME | os.TFD_TIMER_CANCEL_ON_SET, initial=max(1, min(k.timers.values(), default=0)) if k.timers else 0)
        if k.timers and not k.awake:        # or idle-sleep would put a laptop on battery to sleep before it rings
            try: k.awake = subprocess.Popen(['systemd-inhibit', '--what=idle', '--mode=block-weak', '--who=Astrid OS', '--why=A timer runs', 'cat'], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError: pass
        elif k.awake and not k.timers: k.awake.stdin.close(); threading.Thread(target=k.awake.wait, daemon=True).start(); k.awake = None
    def rang(k, _):
        try: os.read(k.clock, 8)
        except OSError: pass        # nothing yet, or somebody set the clock
        now = time.time(); by = base() - k.base if k.base else 0; k.base = k.base and k.base + by
        if abs(by) > 1:        # then twelve minutes stay twelve minutes
            for n, t in k.timers: p = k.pieces[n].load(); k.timers[n, t] += by; p.values[t] = p.timer(t) | {'until': k.timers[n, t]}; k.unsaved.add(p); k.fresh(p)
            k.index(); k.pause = k.pause or k.at(2, k.quiet)
        for (n, t), until in [x for x in k.timers.items() if x[1] <= now]:
            del k.timers[n, t]; p = k.pieces[n].load(); v = p.timer(t) or {'minutes': 0}; p.values[t] = v | {'until': 0, 'left': 0, 'rang': until}; m, name = v['minutes'], label(p.text, t); name = f'{name}: ' if name and not alike(p.name).startswith(alike(name)) else ''
            if now - until < 60: k.job(ring, lambda r: None)
            k.speak(p, f'{name}Rang at {clock(until)} while the laptop {"was off" if k.off else "slept"}' if now - until > 60 else f'{name}{span(m)} over'); k.ticks(p)
        k.arm()

    # ---- boxes: pieces with a page. /usr/lib/astrid/box draws one and has the walls, the keeper only speaks with it

    def box(k, p, called=False):
        """Starts it. Three at once: for a fourth the one goes that nobody has seen for longest, and it comes back when it is called. One whose page does not keep what was done in it stays."""
        if p.box: return
        if p.old: p.again = called; return
        run = [q for q in k.pieces.values() if q.box]; go = sorted((q for q in run if not q.box.loose), key=lambda q: ({'away': 0, 'rest': 1}.get(q.box.how, 2), q.box.since))[:max(0, len(run) - 2)]
        if len(run) - len(go) > 2: return k.waits_for(p, 'Three boxes hold what you did in them. Close one, then press Enter here')
        for q in go: q.box.end(); k.waits_for(q, 'It made room for another box. It goes on when you open it', True)
        p.wait, p.auto = '', False; p.box = Box(k, p, called); k.boxes(p)
    def waits_for(k, p, words, auto=False): p.wait, p.auto = words, auto; k.boxes(p)
    def boxes(k, p): k.send({'box': {'name': p.name, 'is': p.wait, 'wrong': p.box.wrong if p.box else []}}, p)        # is: what stands in its place, or nothing when it has a window of its own
    def do_start(k, c, m): p = k.named(m.get('name')); p.boxed and k.box(p, p.how == 'middle')

    # Phase 4 decides what a Flare's folder is. Until then this is one function with nothing else built on it
    def do_grow(k, c, m):
        import html
        p = k.named(m.get('name')); folder = f'{FLARES}/{p.name}'; page = sections(p.text).get('page') if p.boxed else None; name, body = ('index.html', page) if page else ('tool.piece', present(p.text, p.values))
        seen = re.sub(r'(?s)<(style|script)\b.*?</\1>|<[^>]*>', '\n', page) if page else p.name; first = next(filter(None, map(flat, html.unescape(seen).split('\n'))), '')
        files = {'README.md': f'# {p.name}\n\nBegan as a piece of Astrid OS.\n', 'TASKS.md': f'# Tasks\n\n- [ ] Make {p.name} a program of its own\n', name: body, '.gitignore': '.astrid/\n',
                 'test.py': f'"""Opens it and looks for its first text: python3 test.py"""\nimport html, pathlib\ntext = html.unescape(pathlib.Path(__file__).with_name({name!r}).read_text())\nassert {first!r} in " ".join(text.split()), "The first text is missing"\nprint("Good")\n',
                 '.astrid/piece.json': json.dumps({'name': p.name, 'said': p.said, 'values': p.values, 'kept': p.kept}, indent=1, ensure_ascii=False)}        # what the person said and typed never gets into a repository
        try: os.makedirs(FLARES, exist_ok=True); os.mkdir(folder)
        except FileExistsError: raise No(f'There is a Flare called {p.name} already') from None
        def write():
            os.mkdir(folder + '/.astrid')
            for f, t in files.items(): store(f'{folder}/{f}', t, new=True)
            def its(*a): run(*GIT[:2], folder, *GIT[3:], *a, wait=20)
            its('init', '-q', '-b', 'main'); os.symlink(H + '/Astrid/AGENTS.md', folder + '/AGENTS.md')
            with open(folder + '/.git/info/exclude', 'a') as f: f.write('/AGENTS.md\n')
            its('add', '-A'); its('commit', '-q', '-m', f'Began as the piece {p.name}')
        def done(r):
            if isinstance(r, Exception): return c.send({'error': str(r)})
            k.tell({'grown': {'name': p.name, 'folder': folder}}); c.send({'ok': True, 'name': p.name, 'folder': folder})
        k.job(write, done)

MINE = {'piece.open': Keeper.m_open, 'copy': Keeper.m_copy, 'ask': Keeper.m_ask, 'timer.start': Keeper.m_start, 'timer.stop': Keeper.m_stop, 'list.add': Keeper.m_add, 'keep.add': Keeper.m_keep, 'list.clear': Keeper.m_clear, 'keep.remove': Keeper.m_remove}
Who = collections.namedtuple('Who', 'who')
def began(text, name):
    k, i = part(text, name); l = places(text, i); t = text[slice(*l[1])] if len(l) > 1 else ''; return [{'words': flat(plain(w)), 'done': False} for w in re.findall(r'["“]((?:[^"“”\\\n]|\\.)*)["”]', t)]
def peek_battery():
    try: return sources.s_battery({})['state'] == 'on battery'
    except (No, OSError, ValueError): return False
def verdict(kind, action, mode, here, box, mine, held):
    """The table of the design: "do", "ask" or "no". mine: its files came from what the person chose. held: Astrid holds a window, so this press may be hers."""
    out = box or not here
    if kind == 'free': return 'no' if action == 'ask' and box else 'ask' if action == 'web.open' and out else 'do'
    if held or mode == 'plan': return 'no'
    if kind == 'held': return 'do'        # its question is Super+Y
    if kind == 'told': return 'ask' if mode not in ('auto', 'yolo') or not mine or out and action != 'picture.save' else 'do'
    return 'do' if mode == 'yolo' and not out else 'ask'

def base(): return time.time() - time.clock_gettime(time.CLOCK_BOOTTIME)
def ring():
    """A soft bell, three times, made here: no file of anybody else."""
    import array, wave
    path, rate = RUN + '/astrid/bell.wav', 22050
    if not os.path.exists(path):
        one = [sum(a * math.exp(-t / rate * d) * math.sin(2 * math.pi * f * t / rate) for f, a, d in ((659.3, .5, 2.2), (1318.5, .22, 3.5), (1977.8, .1, 5))) * min(1, t / 60) for t in range(rate * 2)]
        with wave.open(path + '.new', 'wb') as w: w.setparams((1, 2, rate, 0, 'NONE', '')); w.writeframes(array.array('h', [int(v * 24000) for v in one] * 3).tobytes())
        os.replace(path + '.new', path)
    run('pw-play', path, wait=20)


def picture(path):
    try:
        with open(inside(path), 'rb') as f: d = f.read((20 << 20) + 1)
    except OSError: raise No('It cannot be read') from None
    if len(d) > 20 << 20: raise No('The picture is too large')
    return base64.b64encode(d).decode()
APPS = f'/sys/fs/cgroup/user.slice/user-{UID}.slice/user@{UID}.service/app.slice'
def killed(g): n = re.search(r'(?m)^oom_kill (\d+)', peek(g + '/memory.events')); return int(n[1]) if n else -1        # how often the kernel ended something there for want of memory. -1: the group is not there any more
class Box:
    """One page in its own process. It says only which button was pressed; what that does stands in the piece, and the view and this file judge it like any other press."""
    MOST = 1 << 30        # bytes of the graphics chip. The scope of the box counts only its other memory
    def __init__(b, k, p, called):
        b.k, b.p, b.buf, b.picture, b.parts, b.sent, b.over, b.gave, b.foot, b.light, b.glass, b.wrong, b.loose, b.odd, b.came = k, p, bytearray(), b'', bytearray(), None, False, {}, '', False, False, [], False, {}, collections.Counter(); b.how, b.since, b.cold, b.freezes, b.slows, b.closed, b.ends = '', time.monotonic(), False, None, None, False, None; b.short = killed(APPS)
        b.c = subprocess.Popen([BOX, p.name, *['called'] * called], stdin=subprocess.PIPE, stdout=subprocess.PIPE); k.sel.register(b.c.stdout, 1, b.ready); b.q = queue.SimpleQueue(); threading.Thread(target=b.tell, daemon=True).start()        # from this thread, as bwrap ends with the one that started it
        if p.kept: b.say({'keep': p.kept})
        b.given(); b.write(p.page, not (p.draft and p.draft['draw']['kind'] == 'piece' and p.draft['draw']['open'])); b.looks = k.at(5, b.look)
    def say(b, m): b.q.put(m)
    def tell(b):
        """In a thread, as a page that hangs, and a box that is frozen, do not listen."""
        with contextlib.suppress(OSError), b.c.stdin:
            for m in iter(b.q.get, None): b.c.stdin.write(json.dumps(m).encode() + b'\n'); b.c.stdin.flush()
    def write(b, page, over):
        """The page as far as it is written. One that goes on where the last one stopped only grows, another one takes its place."""
        if b.over and page.strip() == b.sent.strip(): return
        if b.over or not page.startswith(b.sent or ''): b.over or b.say({'end': True}); b.sent = None; b.wrong = []; b.k.boxes(b.p)
        if b.sent is None or page != b.sent: b.say({'page': page[len(b.sent or ''):]}); b.fast()
        b.sent, b.over = page, over; over and b.say({'end': True})
    def given(b):
        new = {n: v for n, v in list(b.p.gives.items())[:64] if n not in b.gave or b.gave[n] != v}; b.gave = dict(b.p.gives); plain = {}
        for n, x in new.items():
            f = x.get('file') if type(x) is dict else None
            if f is None: plain[n] = x if scalar(x) else None
            elif f in b.p.given or f in [b.p.values.get(c) for c in b.p.chosen] or f in written(b.p.text): b.k.job(lambda f=f: picture(f), lambda r, n=n: b.lacks(n, str(r)) if isinstance(r, No) else (b.odd.pop(n, None), b.came.update([n]), b.say({'file': {'name': n, 'data': r}}), b.given()))
        if plain: b.say({'values': plain})
        foot = b.p.foot or next(iter(b.odd.values()), '')
        if foot != b.foot: b.foot = foot; b.say({'foot': foot})
        if b.p.light != b.light: b.light = b.p.light; b.say({'light': b.light})
        if b.p.glass != b.glass: b.glass = b.p.glass; b.say({'glass': b.glass})
    def lacks(b, n, words): b.odd[n] = words.replace('The', 'The newer', 1) if b.came[n] > 0 else words; b.given()        # a picture did not come into the page. With none before it, what is saved would be empty

    # Out of sight it stands still: first its state is fetched, then the kernel stops all of it at once, and its last picture stays
    def fence(b): g = peek(f'/proc/{b.c.pid}/cgroup').rpartition('::')[2]; return '/sys/fs/cgroup' + g if '-box-' in g else ''        # its own, or as long as there is none, nothing: this would stop the keeper
    def limit(b, what, to):
        try:
            with open(b.fence() + '/' + what, 'w') as f: f.write(to)
            return True
        except OSError: return False
    def freeze(b, still): b.cold = b.limit('cgroup.freeze', str(int(still))) and still
    def fast(b):
        """All that it may have, and 3 seconds later, if it stands beside the work, a thirtieth of a core: a page that moves all the time takes a quarter. What counts there still counts."""
        b.limit('cpu.max', '1000000 1000000'); b.k.cancel(b.slows); b.slows = b.k.at(3, lambda: b.how == 'rest' and b.limit('cpu.max', '3000 100000'))
    def seen(b, how):
        if how == b.how or how == 'away' and not b.how and time.monotonic() - b.since < 5: return        # its window is not there yet
        b.how, b.since = how, time.monotonic(); b.k.cancel(b.freezes); b.freezes = None
        if b.cold: b.freeze(False); b.look()
        b.fast(); b.say({'how': how})
        if how == 'away': b.say({'keep': True}); b.freezes = b.k.at(1, b.freeze, True)
    def look(b):
        """What it has of the graphics chip, every 5 seconds."""
        b.k.cancel(b.looks)
        if b.p.box is not b or b.cold: return
        b.short = killed(APPS)        # where all programs are counted together: systemd may clear its own group away before this file has read there why it ended
        if not b.how: b.seen(b.p.how)        # nobody has seen it since it began
        all, g = {}, b.fence()
        for p in peek(g + '/cgroup.procs').split() if g else []:
            try: l = os.listdir(f'/proc/{p}/fdinfo')
            except OSError: continue
            for f in l:
                t = peek(f'/proc/{p}/fdinfo/{f}'); i = re.search(r'drm-client-id:\s*(\d+)', t)
                if i: all[i[1]] = sum(int(n) << {'': 0, 'KiB': 10, 'MiB': 20}[u] for n, u in re.findall(r'drm-resident-\S+:\s*(\d+) ?(\w*)', t))
        if sum(all.values()) > b.MOST: b.end(); return b.k.waits_for(b.p, 'It used too much graphics memory. Enter starts it again')
        b.looks = b.k.at(5, b.look)

    def ready(b, _):
        d = os.read(b.c.stdout.fileno(), 1 << 20)
        if not d: return b.gone()
        at = len(b.buf); b.buf += d
        while (i := b.buf.find(b'\n', at)) >= 0:
            x = bytes(b.buf[:i]); del b.buf[:i + 1]; at = 0
            try: m = json.loads(x); (what, v), = m.items()
            except (ValueError, AttributeError, RecursionError): continue
            b.k.guard(b.heard, what, v)
        if len(b.buf) > 64 << 20: b.c.kill()
    def heard(b, what, v):
        p, k, front = b.p, b.k, b.p.box is b and b.p.how == 'middle'        # what a person does in it, they do in the middle
        if what == 'kept' and type(v) is str and len(v) <= 64 << 10 and (p.box is b or p.old is b): v != p.kept and (setattr(p, 'kept', v), k.typed(p))
        elif what == 'did' and type(v) is str: b.picture, b.parts = b.parts, bytearray(); front and k.send({'pressed': {'name': p.name, 'does': v[:64]}}, p)
        elif what == 'picture' and type(v) is str and len(b.parts) < 256 << 20: b.parts += base64.b64decode(v)        # the canvas as it was at the press that follows
        elif what == 'loose' and type(v) is str: b.loose = v != ''
        elif what in ('odd', 'large') and type(v) is str and v in b.gave: b.came[v] -= 1; b.lacks(v, 'The picture is too large' if what == 'large' else 'The picture can not be shown')
        elif what == 'text' and type(v) is str and front: k.tell({'copy': v[:1 << 20]})
        elif what == 'state' and v in ('back', 'edit') and front: k.send({v: p.name}, p)
        elif what == 'state' and v == 'closed': b.closed = True
        elif what == 'error' and type(v) is list and len(v) == 2 and type(v[0]) is int and type(v[1]) is str and len(b.wrong) < 5 and p.box is b:
            b.wrong.append(['page', flat(v[1])[:300], v[0] + head(p.text).count('\n') + 1]); k.boxes(p)
            if time.monotonic() - p.wrote < 10 and not p.draft: p.faults = b.wrong; k.state(p, 'faulty')        # just written: whoever wrote it gets one try
    def end(b):
        """It leaves with its state. A frozen one gave that before, so it need not wake up."""
        if b.p.box is not b: return
        b.p.box, b.p.old = None, b; b.k.cancel(b.freezes); b.k.cancel(b.looks); b.k.cancel(b.slows); b.limit('cpu.max', '1000000 1000000'); b.c.kill() if b.cold else b.say({'quit': True}); b.ends = b.k.at(2, b.c.kill); b.k.plan()
    def gone(b):
        k, p = b.k, b.p; n = killed(b.fence()); much = n > 0 or n < 0 and killed(APPS) > b.short; k.sel.unregister(b.c.stdout); b.c.stdout.close(); [k.cancel(t) for t in (b.ends, b.freezes, b.looks, b.slows)]; b.say(None); b.c.kill(); threading.Thread(target=b.c.wait, daemon=True).start()
        if p.old is b:
            p.old = None
            if p.again is not None: called, p.again = p.again, None; p.open and p.boxed and k.box(p, called)
        elif p.box is b:
            p.box = None
            if b.closed: p.shut, p.open, p.how, p.reads = True, False, 'away', []; k.send({'hide': p.name}, p); k.plan()
            else: k.waits_for(p, 'It used too much memory. Enter starts it again' if much else 'It stopped. Enter starts it again')


def begin(server):
    try: return Keeper(server)
    except Exception: traceback.print_exc()        # its own lists are odd: without them it starts from what lies in ~/Pieces
    for f in 'index', 'armed', 'undo', 'allowed':
        try: os.replace(f'{STATE}/{f}.json', f'{STATE}/{f}.json.odd')
        except OSError: pass
    return Keeper(server)
def main():
    here, known = set(MINE) | set(actions.ALL), set(sources.ALL)
    if here != set(ACTIONS) or known != set(SOURCES): sys.exit(f'table.txt and the functions name other things: {sorted(here ^ set(ACTIONS) | known ^ set(SOURCES))}')
    if os.environ.get('LISTEN_PID') != str(os.getpid()): sys.exit('astrid-pieces.socket starts this')
    os.umask(0o077); os.environ.pop('LISTEN_PID'); k = begin(socket.socket(fileno=3)); signal.signal(signal.SIGTERM, lambda *_: (setattr(k, 'stop', True), os.write(k.pipe, b'.'))); k.loop()
if __name__ == '__main__': main()
