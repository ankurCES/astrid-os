"""The cut: what stays of what the devices heard. All three ways in go through it (fetch.py the repository, cable.py the USB cable, hear.py this laptop's own list), and it is a list of what is
kept: a kind of line or a field that does not stand here is dropped. The raw text is only in memory. So no name and no address of anybody else is ever on the disk, and nobody can ask for one.

The folder belongs to a user of its own (0700), and every file in it is written anew beside the old one and then renamed:
  from/DEVICE/{Drives,Memory,Sound,Photos}/NAME.jsonl    {"t","k":"net|loud|photo|drive|place|moment","at":[LAT,LON]|null,"within"?,"home"?,"v"?,"n"?,"is"?}
                              v: dBm, dB or battery. n: an address as a number, which nobody can turn back without `secret`. is: what a camera saw. within: a guess from networks, good to so many metres
  from/DEVICE/maps/streets/*.map as they come            from/DEVICE/left    {FILE:[lines with a time that cannot be, lines of whoever does not want to be on a map]}
  forgotten   what may never come back                   yours     {WAY.NAME:{"device","name","way","yes":true|false|null,"told"}}, whom the person was asked about
  news        what the Line has not said yet             places    the numbers of places and columns, and the middle of the picture (cells.py)
  same        {DEVICE:MACHINE}                           repo, fetched, public, taken, key/     of fetch.py; taken also of cable.py
  table/      world.db (cells.py)                        came      a pipe: whoever writes there wakes the store"""
import contextlib, copy, datetime, fcntl, glob, hashlib, json, math, os, re, secrets, sys, threading, time

HOME, RUN = '/home/.astrid-world', '/run/astrid/world'
REAL, NEAR = 1577836800, 200        # a clock from before 2020 was never set; metres that are still the same place
KINDS = {'drive': 'drive', 'place': 'place', 'photo': 'moment', 'sound': 'moment', 'signal': 'moment'}        # of Memory. All others hold what people said or wrote
WANTED = re.compile(r'(Drives|Memory|Sound|Photos)/([^/\0-\x1f]{1,200})\.(?:csv|jsonl)|(maps/streets/-?\d{1,5}_-?\d{1,5}\.map)', re.ASCII)
SHY = re.compile('_nomap$|_optout', re.I)
UNSEEN = re.compile('[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u202a-\u202e\u2060-\u206f\u3164\ufeff\uffa0\ufff0-\ufffb\U000e0000-\U000e0fff\ud800-\udfff]')        # as in shell/hits.js
def flat(t, most=60): return ' '.join(re.sub(r'[\s\x00-\x1f\x7f-\x9f\u2800]+', ' ', UNSEEN.sub('', str(t))).split())[:most].strip()

def fault(e):
    """Kind and line of a mistake. Never its words, as those can hold a position, and the journal is for everybody in wheel."""
    l = []; t = e.__traceback__
    while t: l.append(f'{os.path.basename(t.tb_frame.f_code.co_filename)}:{t.tb_lineno}'); t = t.tb_next
    print(f'A mistake in the world: {type(e).__name__} at {" > ".join(l[-6:])}', file=sys.stderr, flush=True)
def begin(): os.umask(0o077); sys.excepthook = lambda k, e, t: fault(e); sys.unraisablehook = threading.excepthook = lambda x: fault(x.exc_value)


# ---- the folder

lock = threading.RLock(); held = 0
@contextlib.contextmanager
def alone():
    """One at a time over all programs, so that nothing is written down again while somebody forgets it."""
    global held
    with lock, open(f'{HOME}/lock', 'a') if not held else contextlib.nullcontext() as f:
        held or fcntl.flock(f, fcntl.LOCK_EX); held += 1
        try: yield
        finally: held -= 1
def read(name, empty):
    """What stands in a file, `empty` without one. A damaged one stops everything: without its list the forgotten would come back."""
    try:
        with open(f'{HOME}/{name}', encoding='utf-8') as f: return json.load(f)
    except FileNotFoundError: return copy.deepcopy(empty)
def write(name, v):
    p = f'{HOME}/{name}'; os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + '.new', 'wb') as f: f.write(v if isinstance(v, bytes) else json.dumps(v).encode()); f.flush(); os.fsync(f.fileno())
    os.replace(p + '.new', p)
@contextlib.contextmanager
def changing(name, empty):
    with alone(): v = read(name, empty); yield v; write(name, v)
def lines(path):
    try:
        with open(f'{HOME}/{path}', encoding='utf-8') as f: return f.read().split('\n')[:-1]
    except FileNotFoundError: return []
def known(line):
    """What a line of a file says. None if it is damaged: then it is left out."""
    try: m = json.loads(line)
    except ValueError: return None
    return m if type(m) is dict and {'t', 'k', 'at'} <= set(m) else None
def holds():
    """Each file with lines: (device, path)."""
    for d in sorted(os.listdir(f'{HOME}/from')) if os.path.isdir(f'{HOME}/from') else ():
        for k in 'Drives', 'Memory', 'Sound', 'Photos':
            p = f'from/{d}/{k}'; yield from ((d, f'{p}/{n}') for n in sorted(os.listdir(f'{HOME}/{p}')) if n.endswith('.jsonl')) if os.path.isdir(f'{HOME}/{p}') else ()
def touch(name):
    """Wakes a unit or the shell. Everybody can see these files, so there is never anything in them."""
    with contextlib.suppress(OSError): open(f'{RUN}/{name}', 'a').close(); os.utime(f'{RUN}/{name}')
def ring():
    """Wakes the store. If it does not run it looks for itself when it starts."""
    with contextlib.suppress(OSError):
        f = os.open(f'{HOME}/came', os.O_WRONLY | os.O_NONBLOCK)
        try: os.write(f, b'.')
        finally: os.close(f)
def tell(**new):
    """For the Line, which hears it once (`listen` in store.py)."""
    with changing('news', []) as l: new in l or l.append(new)
    touch('new'); ring()
def yours(id, device, name, every):
    """True or False as the person said, None as long as they did not: then they are asked, and again after so many seconds."""
    with changing('yours', {}) as l:
        q = l.setdefault(id, dict(device=device, name=flat(name) or device, way=id.partition('.')[0], yes=None, told=0)); ask = q['yes'] is None and abs(time.time() - q['told']) >= every
        if ask: q['told'] = time.time()
    if ask: tell(is_it_yours=id)
    return q['yes']


# ---- one line

secret = '', b''
def number(address):
    """An address as a number with a secret of this folder: the same one is the same again, and that is all one can say."""
    global secret
    if secret[0] != HOME:
        with alone():
            if not os.path.exists(f'{HOME}/secret'): write('secret', secrets.token_bytes(32))
            with open(f'{HOME}/secret', 'rb') as f: secret = HOME, f.read()
    return int.from_bytes(hashlib.blake2b(address.strip().lower().encode('utf-8', 'replace'), key=secret[1], digest_size=6).digest())
def plain(name):
    """A file of a device as it may be written down: as a number. Its name can hold anybody's words, and says when a drive was even after that was forgotten. A map keeps its name, which is its square."""
    return name if name[:5] == 'maps/' else str(number(name))
def point(la, lo):
    try: la, lo = round(float(la), 5), round(float(lo), 5)
    except (ValueError, TypeError, OverflowError): return None
    return [la, lo] if abs(la) <= 90 and abs(lo) <= 180 and (la or lo) else None        # nothing at all is not a place in the sea
def whole(v, most, least=0):
    try: v = round(float(v))
    except (ValueError, TypeError, OverflowError): return None
    return v if least <= v <= most else None
def cut(folder, l):
    """What is kept of one line; None: nothing; 'shy': whose network it is does not want it."""
    if folder == 'Memory':
        m = json.loads(l); k = KINDS.get(m['kind'])
        return k and dict(t=int(m['t']), k=k, at=point(*m['at']) if m.get('at') else None, within=whole(m.get('within'), 50000, 1), home=1 if m.get('home') else None, v=whole(m.get('battery'), 100))
    c = l.split(',')
    if folder == 'Drives':        # WiGLE: address, name, seven fields, position, height, accuracy, type. Only the name can have commas
        if len(c) < 11: return None
        if SHY.search(','.join(c[1:-9]).strip('" ')): return 'shy'
        q = dict(t=int(datetime.datetime.fromisoformat(c[-8]).replace(tzinfo=datetime.timezone.utc).timestamp()), k='net', at=point(c[-5], c[-4]), v=whole(c[-6], 0, -150), n=number(c[0]))
        return q if c[-1].strip() == 'WIFI' else dict(q, k='moment', v=None, n=None)        # of a mobile tower only that the device was here
    if folder == 'Sound': return dict(t=int(float(c[0])), k='loud', at=point(c[1], c[2]), v=round(float(c[3]), 1)) if c[3:] and 0 < float(c[3]) < 200 else None
    seen = re.findall(r'(?:^|;)([a-z][a-z ]{0,29}) [01]\.\d+(?=;|$)', l.split(',', 10)[10].strip())        # "bridge 0.81;boat 0.74"
    return dict(t=int(c[0]), k='photo', at=point(c[4], c[5]), **{'is': ', '.join(['video'] * (c[2] == 'video') + list(dict.fromkeys(seen))[:8])})
def gone(q, device, rules):
    """Whether the person had this forgotten."""
    for r in rules:
        if r.get('device', device) != device: continue
        if 'place' in r and (apart(q['at'], r['place']) <= NEAR + (q.get('within') or 0) if q['at'] else any(a <= q['t'] <= b for a, b in r['spans'])): return True
        if 'to' in r and r['from'] <= q['t'] <= r['to'] or str(q['t']) in r.get('times', ()): return True
    return False
def apart(a, b): return math.hypot((a[0] - b[0]) * 111195, (a[1] - b[1]) * 111195 * math.cos(math.radians(a[0])))


# ---- files

def put(device, path, new, rules):
    """Writes lines of a device, without the forgotten."""
    l = [x for x in new if (m := known(x)) and not gone(m, device, rules)]
    if l == lines(path): return        # the same again: the shell and the sheets that watch these folders are not woken, or they would wake us
    if l: write(path, ('\n'.join(l) + '\n').encode())
    elif os.path.exists(f'{HOME}/{path}'): os.unlink(f'{HOME}/{path}')
def keep(device, name, raw, more=False):
    """Cuts a file of a device and puts what is left to what is there already, each line once. Gives back the lines that are new. more: this is only what came since the last time."""
    m = WANTED.fullmatch(name)
    if not re.fullmatch(r'[\w-]{1,40}', device, re.ASCII): raise ValueError('not the name of a device')
    if not m: return []
    if m[3]:
        if raw[:5] == b'AMAP1': write(f'from/{device}/{name}', raw)
        return []
    out, left, late = {}, [0, 0], time.time() + 86400
    for l in raw.decode('utf-8', 'replace').split('\n'):
        try: q = cut(m[1], l.rstrip('\r'))
        except (ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError, RecursionError): continue        # one odd line, never the whole file
        if q == 'shy': left[1] += 1
        elif q and not REAL <= q['t'] <= late: left[0] += 1
        elif q: out[json.dumps({k: v for k, v in q.items() if v is not None or k == 'at'}, separators=(',', ':'))] = 0
    stem = plain(m[2]); path = f'from/{device}/{m[1]}/{stem}.jsonl'
    with alone():
        rules = read('forgotten', []); old = dict.fromkeys(lines(path)); new = [q for x in out if x not in old and not gone(q := json.loads(x), device, rules)]
        if new: put(device, path, {**old, **out}, rules)
        if any(left) or os.path.exists(f'{HOME}/from/{device}/left'):
            with changing(f'from/{device}/left', {}) as all_: all_[f'{m[1]}/{stem}'] = [a + b * more for a, b in zip(left, all_.get(f'{m[1]}/{stem}', left))]
    return new
def square(at): return f'{math.floor(at[0] / .05)}_{math.floor(at[1] / .05)}'        # as the maps are called
def forget(rule):
    """Deletes what the rule says, and every later cut obeys it. {"from","to","device"?}, {"times":{T:1},"device"}, or {"place":[LAT,LON],"spans":[[from,to]]}: the spans for what has a time and no place. The streets around go too, if nothing else was heard there."""
    with alone():
        with changing('forgotten', []) as l: l.append(rule)
        near = set()
        for d, p in list(holds()):
            l = lines(p); q = [x for x in l if (m := known(x)) and not gone(m, d, [rule])]; near |= {square(m['at']) for m in map(json.loads, q) if m['at']}
            if len(q) < len(l): put(d, p, q, [])
        with changing('taken', {}) as t: t['squares'] = sorted(near); t['repository'] = {b: {n: v for n, v in l.items() if not n.startswith('maps/') or n[13:-4] in near} for b, l in t.get('repository', {}).items()}
        for m in glob.glob(f'{HOME}/from/*/maps/streets/*.map'): os.path.basename(m)[:-4] in near or os.unlink(m)
        if rule.get('from') == 0:
            for p in glob.glob(f'{HOME}/from/{rule.get("device", "*")}/left'): os.unlink(p)
            if 'device' in rule: return
            write('news', [])
            with contextlib.suppress(FileNotFoundError): os.unlink(f'{HOME}/places')
