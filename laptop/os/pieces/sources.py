"""What a piece can read: one function s_NAME for each source of table.txt. It gets the arguments and gives {field: value}, in the units of the table.

Nothing here guesses. What cannot be read is a No with the reason in the person's words, for the whole look or, as {"silent": why}, for one field.
The functions run beside each other in threads, and only when somebody sees what they read: keeper.py decides that."""
import csv, functools, glob, io, json, os, re, socket, stat, struct, subprocess, tempfile, threading, time, unicodedata, urllib.parse

PROC, SYS, SERIAL = '/proc', '/sys', '/dev'
PLACES, WEATHER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'places.txt'), 'https://api.weather.gov'
APPS = [os.environ.get('XDG_DATA_HOME') or os.path.expanduser('~/.local/share'), *(os.environ.get('XDG_DATA_DIRS') or '/usr/local/share:/usr/share').split(':')]
MOST = 2000        # rows of one look. `count` and `size` are of all there are
HERE = 'Astrid OS'

class No(Exception):
    """There is no reading, and why."""
class Over(No):
    """And there never will be one."""
class Again(Exception):
    """A rate needs two looks. The second one can come in LEAST seconds."""
LEAST = .4

def why(words): return {'silent': words}
def read(path, most=1 << 20):
    with open(path, errors='replace') as f: return f.read(most)
def peek(path):
    try: return read(path).strip()
    except OSError: return ''
def run(*cmd, wait=5, give=None, most=0):
    """What a program prints, or a No. It gets no keyboard."""
    if most:        # into files that end there, or a script that never stops printing would take all memory
        with tempfile.TemporaryFile() as o, tempfile.TemporaryFile() as e:
            try: r = subprocess.run(cmd, input=give.encode(), stdout=o, stderr=e, timeout=wait, restore_signals=False)        # Python ignores SIGXFSZ, and so shall it: an error, no core dump
            except subprocess.TimeoutExpired: raise No(f'No answer in {wait} seconds') from None
            o.seek(0); e.seek(0); out, bad = o.read(most).decode(errors='replace'), e.read(most).decode(errors='replace')
        if r.returncode: raise No((bad.strip().splitlines() or ['No answer'])[-1][:200])
        return out
    try: r = subprocess.run(cmd, input=give, stdin=None if give is not None else subprocess.DEVNULL, capture_output=True, text=True, errors='replace', timeout=wait, env=os.environ | {'LC_ALL': 'C.UTF-8'})
    except FileNotFoundError: raise No('Not on this computer') from None
    except subprocess.TimeoutExpired: raise No(f'No answer in {wait} seconds') from None
    if r.returncode: raise No((r.stderr.strip().splitlines() or ['No answer'])[-1][:200])
    return r.stdout

def cut(l, most):
    """The first rows, and how many more there were: a sum of a part must not look like the sum of all."""
    return {'rows': l[:most]} | ({'more': len(l) - most} if len(l) > most else {})

PAST, lock = {}, threading.Lock()
def since(what, *now):
    """The earlier count to compare this one with, (seconds, ...). None younger than LEAST, which would only be noise, and none older than 20 s: that would be the rate of a time nobody asked about."""
    t = time.monotonic()
    with lock:
        l = PAST.setdefault(what, []); old = next((s for s in reversed(l) if LEAST * .7 <= t - s[0] <= 20), None)
        if not l or t - l[-1][0] >= LEAST * .7: l.append((t, *now)); del l[:-3]
    if not old: raise Again
    return (t - old[0], *old[1:])

def home(): return os.path.realpath(os.path.expanduser('~'))
def inside(path, kind='file'):
    """A file or folder of the person, by its real path: below the home folder, no name with a dot in front, and no link that leads out."""
    p, top = os.path.expanduser(path), home(); real = os.path.realpath(p); name = os.path.basename(p) or p
    if not p.startswith('/') or real != top and not real.startswith(top + '/'): raise No(f'{name} is not in your own folder')
    if '/.' in real[len(top):] or '/.' in p.removeprefix(os.path.expanduser('~')): raise No('Hidden files stay hidden')
    try: mode = os.stat(real).st_mode
    except OSError: raise No(f'There is no {name}') from None
    if not (stat.S_ISREG if kind == 'file' else stat.S_ISDIR)(mode): raise No(f'{name} is not a {kind}')
    return real


# ---- this computer

@functools.lru_cache(64)
def zone(name):
    import zoneinfo
    want = name.strip().lower().replace(' ', '_'); l = [z for z in zoneinfo.available_timezones() if want in (z.lower(), z.lower().rsplit('/', 1)[-1])]
    if not l: raise No(f'There is no time zone called {name}')
    return zoneinfo.ZoneInfo(min(l, key=lambda z: (z.count('/') != 1, z)))
def s_time(a):
    now = time.time()
    if not a.get('zone'): return {'now': now}
    import datetime
    there = datetime.datetime.fromtimestamp(now, zone(a['zone']))        # every time is shown as this computer's clock would, so that of another place is moved by the difference
    return {'now': now + (there.utcoffset() - there.astimezone().utcoffset()).total_seconds()}

def s_battery(a):
    l = [b for b in sorted(glob.glob(SYS + '/class/power_supply/*')) if peek(b + '/type') == 'Battery' and peek(b + '/scope') != 'Device']        # a mouse has one too
    if not l: raise No('This computer has no battery')
    left = full = watts = 0; states = {peek(b + '/status') for b in l}
    for b in l:
        def n(f): return abs(float(peek(f'{b}/{f}') or 0)) / 1e6
        volts = n('voltage_now'); energy = os.path.exists(b + '/energy_full')
        left += n('energy_now') if energy else n('charge_now') * volts; full += n('energy_full') if energy else n('charge_full') * volts; watts += n('power_now') or n('current_now') * volts
    level = float(peek(l[0] + '/capacity') or 0) if len(l) == 1 else 100 * left / full if full else None
    if level is None or not any(states): raise No('The battery does not answer')
    state = 'on battery' if 'Discharging' in states else 'charging' if 'Charging' in states else 'full' if states == {'Full'} else 'plugged in'
    minutes = {'on battery': left, 'charging': full - left}.get(state)
    return {'level': level, 'state': state, 'watts': watts, 'left': why('It is plugged in') if minutes is None else minutes / watts * 60 if watts and full else why('Not known yet')}

def sensors(): return {peek(h + '/name'): h for h in sorted(glob.glob(SYS + '/class/hwmon/*'), reverse=True)}
MODES = {'power-saver': 'save power', 'low-power': 'save power', 'quiet': 'save power', 'cool': 'save power', 'balanced': 'balanced', 'balanced-performance': 'performance', 'performance': 'performance'}
@functools.lru_cache(1)
def mode(_):
    """Asked four times a minute: the laptop's own controller takes 13 ms to say it."""
    m = peek(SYS + '/firmware/acpi/platform_profile')
    if not m:
        try: m = run('busctl', 'get-property', 'net.hadess.PowerProfiles', '/net/hadess/PowerProfiles', 'net.hadess.PowerProfiles', 'ActiveProfile').split('"')[1]
        except (No, IndexError): pass
    return MODES.get(m) or why('This computer has no power modes')
def s_cpu(a):
    n = [int(x) for x in read(PROC + '/stat').split('\n', 1)[0].split()[1:9]]; _, all, idle = since('cpu', sum(n), n[3] + n[4])
    if sum(n) <= all: raise Again
    s = sensors(); heat = next((v for k in ('coretemp', 'k10temp', 'zenpower', 'cpu_thermal') if k in s and (v := peek(s[k] + '/temp1_input'))), '') or next((peek(z + '/temp') for z in glob.glob(SYS + '/class/thermal/thermal_zone*') if peek(z + '/type') == 'x86_pkg_temp'), '')
    fans = [int(v) for h in s.values() for f in glob.glob(h + '/fan*_input') if (v := peek(f)).isdigit()]
    return {'use': max(0, 100 * (1 - (n[3] + n[4] - idle) / (sum(n) - all))), 'temperature': int(heat) / 1000 * 1.8 + 32 if heat else why('This computer does not tell its temperature'),
            'fan': max(fans) if fans else why('This computer does not tell its fan'), 'mode': mode(time.monotonic() // 15)}

def s_memory(a):
    m = dict(re.findall(r'(\w+): +(\d+) kB', read(PROC + '/meminfo'))); all, free = int(m['MemTotal']) * 1024, int(m['MemAvailable']) * 1024
    return {'used': all - free, 'free': free, 'total': all}

def s_graphics(a):
    chip = next(iter(glob.glob(SYS + '/bus/pci/drivers/nvidia/0000:*')), '')
    if not chip:
        c = next((os.path.dirname(p) for p in glob.glob(SYS + '/class/drm/card*/device/gpu_busy_percent')), ''); quiet = why('This chip does not tell')
        return {'state': 'awake', 'user': quiet, 'use': int(peek(c + '/gpu_busy_percent') or 0) if c else quiet, 'memory': int(peek(c + '/mem_info_vram_used') or 0) if c else quiet}
    if peek(chip + '/power/runtime_status') != 'active': q = why('It is asleep'); return {'state': 'asleep', 'user': '', 'use': q, 'memory': q}
    users = set()
    for f in glob.iglob(PROC + '/[0-9]*/fd/*'):
        try:
            if re.fullmatch(r'/dev/nvidia\d+', os.readlink(f)): users.add(f.split('/')[-3])
        except OSError: pass
    if not users: q = why('No program of yours uses it'); return {'state': 'awake', 'user': '', 'use': q, 'memory': q}        # asking it now would keep it from falling asleep
    use, memory = run('nvidia-smi', '--query-gpu=utilization.gpu,memory.used', '--format=csv,noheader,nounits').split('\n')[0].split(',')
    return {'state': 'awake', 'user': ', '.join(sorted({titles(time.monotonic() // 600).get(c, c) for p in users if (c := peek(f'{PROC}/{p}/comm'))})), 'use': float(use), 'memory': int(memory) << 20}

def s_disk(a):
    d = os.statvfs(inside(a['folder'], 'folder') if a.get('folder') else '/'); u = d.f_frsize
    return {'used': (d.f_blocks - d.f_bfree) * u, 'free': d.f_bavail * u, 'total': d.f_blocks * u}


# ---- programs and traffic

def routes(): return [l.split() for l in peek(PROC + '/net/route').splitlines()[1:]]
def device():
    """The network device in use: the one of the best way out."""
    l = [(int(r[6]), r[0]) for r in routes() if r[1] == '00000000' and int(r[3], 16) & 1] or [(int(r[5], 16), r[9]) for r in map(str.split, peek(PROC + '/net/ipv6_route').splitlines()) if r[0] == '0' * 32 and r[1] == '00' and r[9] != 'lo']
    if l: return min(l)[1]
    off = any(peek(r + '/type') == 'wlan' and '1' in (peek(r + '/soft'), peek(r + '/hard')) for r in glob.glob(SYS + '/class/rfkill/*')); raise No('Wi-Fi is off' if off else 'Not connected to a network')
def counts(dev):
    for l in read(PROC + '/net/dev').splitlines()[2:]:
        name, _, n = l.partition(':')
        if name.strip() == dev: n = n.split(); return int(n[0]), int(n[8])
    raise No(f'There is no network device called {dev}')
def rate(dev):
    now = counts(dev); t, *old = since(('net', dev), *now)
    if now[0] < old[0] or now[1] < old[1]: raise Again        # it began to count anew
    return [(n - o) * 8 / t for n, o in zip(now, old)]
def s_net(a): down, up = rate(a.get('device') or device()); return {'down': down, 'up': up}

def processes():
    """{pid: (name, parent, ticks, start, pages)} without the kernel's own."""
    out = {}
    for p in os.listdir(PROC):
        if p.isdigit():
            try:
                with open(f'{PROC}/{p}/stat', 'rb') as f: s = f.read()
            except OSError: continue
            a, b = s.index(b'('), s.rindex(b')'); f = s[b + 2:].split()
            if not int(f[6]) & 0x200000: out[int(p)] = s[a + 1:b].decode(errors='replace'), int(f[1]), int(f[11]) + int(f[12]), int(f[19]), int(f[21])
    return out
def groups(l):
    """{pid: the pid it belongs to}: a browser is one program, though it runs as twenty. What a program started of itself is a part of it. And {pid: file}."""
    exe = {}
    for p in l:
        try: exe[p] = os.readlink(f'{PROC}/{p}/exe').removesuffix(' (deleted)')
        except OSError: pass
    def top(p):
        while (q := l[p][1]) in l and p in exe and exe.get(q) == exe[p]: p = q
        return p
    return {p: top(p) for p in l}, exe
@functools.lru_cache(1)
def titles(_):
    """{what runs it: its name in the Line}, from the entries of the programs."""
    out = {}
    for f in (f for d in APPS for f in sorted(glob.glob(d + '/applications/*.desktop'))):
        t = dict(re.findall(r'^(Name|Exec|NoDisplay)=(.*)$', peek(f).partition('\n[')[0], re.M)); run = os.path.basename((t.get('Exec') or ' ').split()[0].strip('"') if t.get('Exec') else '')
        if t.get('Name') and t.get('NoDisplay') != 'true' and not re.match(r'(env|(ba)?sh|flatpak|python.*|gapplication|)$', run): out.setdefault(run, t['Name'])
    return out
def called(p, l, exe):
    n = l[p][0]; f = os.path.basename(exe.get(p, '')); n = f if len(n) == 15 and f.startswith(n) else n        # the kernel cuts a name after 15 letters
    t = titles(time.monotonic() // 600); return t.get(f) or t.get(n) or n
DESK = {}
def desk(l, of):
    """Which of them are the desktop itself: the engine, the Line, Astrid and what they need to run. Each is asked once."""
    new = {(p, l[p][3]) for p in of.values()}
    for k in DESK.keys() - new: del DESK[k]
    for k in new - DESK.keys(): DESK[k] = bool(re.search(r'/session\.slice/|/astrid[^/]*\.(service|scope)', peek(f'{PROC}/{k[0]}/cgroup')))
    return {p for p, _ in new if DESK[p, l[p][3]]}
def worked(l):
    """What each program had of the whole processor since the last count, in percent."""
    n = sum(map(int, read(PROC + '/stat').split('\n', 1)[0].split()[1:9])); ticks = {(p, q[3]): q[2] for p, q in l.items()}; _, all, old = since('programs', n, ticks)
    if n <= all: raise Again
    return {p: 100 * max(0, t - old.get((p, s), 0)) / (n - all) for (p, s), t in ticks.items()}
def sockets():
    """{connection: (pid, received, sent)} of the person's own programs to other computers."""
    out = {}
    for l in run('ss', '-tinpeHO').splitlines():
        who, key, sent, got = (re.search(p, l) for p in (r' users:\(\(.*?,pid=(\d+)', r' sk:(\w+)', r' bytes_sent:(\d+)', r' bytes_received:(\d+)')); f = l.split()
        if who and key and not re.match(r'\[?(127\.|::1\]|::ffff:127\.)', f[4]) and f[3].rpartition(':')[0] != f[4].rpartition(':')[0]: out[key[1]] = int(who[1]), int(got[1]) if got else 0, int(sent[1]) if sent else 0
    return out
def s_programs(a):
    l = processes(); of, exe = groups(l); net = a['by'] == 'net'; rows = {}; late = None
    if net:        # both counts are begun before one of them may say Again
        dev = device(); conns = sockets(); told = []
        for f in (lambda: told.append(rate(dev)), lambda: told.append(since('sockets', conns))):
            try: f()
            except Again as e: late = e
    use = worked(l); own = desk(l, of); of = {p: 0 if q in own else q for p, q in of.items()}        # the desktop's parts are one row: nobody knows them by their names
    if late: raise late
    for p, (_, _, _, start, pages) in l.items():
        r = rows.setdefault(of[p], {'name': called(of[p], l, exe) if of[p] else 'Astrid', 'use': 0, 'memory': 0, 'down': 0 if net else None, 'up': 0 if net else None, 'process': f'{of[p] or p}-{l[of[p] or p][3]}', 'parts': []}); r['use'] += use.get(p, 0); r['memory'] += pages; r['parts'].append(p)
    rest = why('Only known when sorted by net')
    if net:
        (down, up), (t, old) = told
        for k, (p, *n) in conns.items():
            r = rows.get(of.get(p)); o = old.get(k, (p, 0, 0))
            if r: r['down'] += max(0, n[0] - o[1]) * 8 / t; r['up'] += max(0, n[1] - o[2]) * 8 / t
        rest = max(0, down + up - sum(r['down'] + r['up'] for r in rows.values()))
    page = os.sysconf('SC_PAGE_SIZE'); by = {'cpu': lambda r: r['use'], 'memory': lambda r: r['memory'], 'net': lambda r: r['down'] + r['up']}[a['by']]; top = max(1, min(int(a.get('top') or 10), 200))
    for r in rows.values():        # what the parts of a program share counts once
        if len(r['parts']) > 1: s = [int((peek(f'{PROC}/{p}/statm').split() + ['0'] * 3)[2]) for p in r['parts']]; r['memory'] -= sum(s) - max(s)
        r['memory'] *= page; del r['parts']
    l = sorted((r for r in rows.values() if by(r) > 0), key=by, reverse=True); return cut(l, top) | {'rest': rest}

def s_job(a):
    l = processes(); of, exe = groups(l); want = a['program'].strip().lower(); mine = [p for p in l if want in (called(p, l, exe).lower(), l[p][0].lower(), os.path.basename(exe.get(p, '')).lower())]
    if not mine: q = why('It is not running'); return {'running': False, 'since': q, 'use': q}
    born = int(re.search(r'btime (\d+)', read(PROC + '/stat'))[1]); start = min(l[p][3] for p in mine)
    try: use = sum(v for p, v in worked(l).items() if of[p] in {of[m] for m in mine})
    except Again: use = why('Reading')
    return {'running': True, 'since': born + start / os.sysconf('SC_CLK_TCK'), 'use': use}


# ---- what the desktop's own programs know

def s_wifi(a):
    if (hw := run('nmcli', '-t', '-f', 'WIFI-HW,WIFI', 'general').strip()) != 'enabled:enabled': raise No('This computer has no Wi-Fi' if 'missing' in hw else 'Wi-Fi is off')
    for l in run('nmcli', '-t', '-f', 'IN-USE,SIGNAL,SSID', 'device', 'wifi', 'list', '--rescan', 'no').splitlines():
        on, signal, name = l.split(':', 2)
        if on == '*': return {'name': re.sub(r'\\(.)', r'\1', name), 'signal': int(signal), 'ok': True}
    q = why('Not connected to Wi-Fi'); return {'name': q, 'signal': q, 'ok': False}

def s_bluetooth(a):
    try: d = json.loads(run('busctl', '--auto-start=no', '--json=short', '--system', 'call', 'org.bluez', '/', 'org.freedesktop.DBus.ObjectManager', 'GetManagedObjects'))['data'][0].values()
    except (No, ValueError, LookupError): d = []
    get = lambda o, i, k: o.get('org.bluez.' + i, {}).get(k, {}).get('data')
    on = [get(o, 'Adapter1', 'Powered') for o in d if 'org.bluez.Adapter1' in o]
    if not any(on): raise No('Bluetooth is off' if on else 'This computer has no Bluetooth, or it is turned off')
    rows = [{'name': get(o, 'Device1', 'Alias'), 'ok': bool(get(o, 'Device1', 'Connected')), 'battery': get(o, 'Battery1', 'Percentage')} for o in d if get(o, 'Device1', 'Paired')]
    return {'rows': sorted(rows, key=lambda r: (not r['ok'], str(r['name']).lower())), 'count': len(rows)}

def s_sound(a):
    try: m = re.match(r'Volume: ([\d.]+)( \[MUTED\])?', run('wpctl', 'get-volume', '@DEFAULT_AUDIO_SINK@'))
    except No: m = None
    if not m: raise No('Nothing to play sound on')
    return {'volume': round(float(m[1]) * 100), 'muted': bool(m[2])}

def s_media(a):
    try: title, artist, state, at, long = run('playerctl', '-s', 'metadata', '--format', '{{title}}\x1f{{artist}}\x1f{{status}}\x1f{{position}}\x1f{{mpris:length}}').rstrip('\n').split('\x1f')
    except (No, ValueError): raise No('Nothing is playing') from None
    n = lambda v: float(v) / 6e7 if re.fullmatch(r'[\d.]+', v) else why('The player does not tell'); return {'title': title, 'artist': artist, 'state': state.lower(), 'position': n(at), 'length': n(long)}

UNIT = r'[A-Za-z0-9][A-Za-z0-9@_.:\\-]{0,127}'
def service(name, *what):
    """(['--user'] or [], {property: value}) of a service, the person's own first."""
    if not re.fullmatch(UNIT, name): raise No(f'There is no service called {name[:40]}')
    for who in ['--user'], []:
        d = dict(l.split('=', 1) for l in run('systemctl', *who, 'show', '--timestamp=unix', *(x for w in ('LoadState', 'Id', *what) for x in ('-p', w)), '--', name).splitlines() if '=' in l)
        if d.get('LoadState') not in (None, 'not-found'): return who, d
    raise No(f'There is no service called {name}')
def s_service(a):
    d = service(a['name'], 'ActiveState', 'SubState', 'StateChangeTimestamp')[1]; t = d.get('StateChangeTimestamp', '').lstrip('@')
    state = {'active': 'running' if d.get('SubState') == 'running' else 'on', 'failed': 'failed', 'activating': 'starting', 'deactivating': 'stopping', 'reloading': 'running'}.get(d.get('ActiveState'), 'stopped')
    return {'state': state, 'since': int(t) if t.isdigit() else why('Not since this start')}
def s_log(a):
    who, d = service(a['service']); n = max(1, min(int(a.get('lines') or 20), 200)); rows = []
    for l in run('journalctl', *who, '-u', d['Id'], '-n', str(n), '-o', 'json', '--output-fields=MESSAGE', '--no-pager').splitlines():
        m = json.loads(l); w = m.get('MESSAGE'); rows.append({'when': int(m['__REALTIME_TIMESTAMP']) / 1e6, 'words': (bytes(w).decode(errors='replace') if type(w) is list else w or '')[:2000]})
    if not rows: raise No('It wrote nothing yet')
    return {'rows': rows, 'text': '\n'.join(r['words'] for r in rows)}


# ---- files

KINDS = {'picture': 'jpg jpeg png gif webp heic heif avif tif tiff bmp svg', 'video': 'mp4 mov mkv webm avi m4v mpg mpeg', 'sound': 'mp3 flac ogg opus wav m4a aac wma', 'text': 'txt md csv tsv json log rtf odt doc docx pdf', 'unfinished': 'part crdownload'}
KINDS = {k: set(v.split()) for k, v in KINDS.items()}
@functools.lru_cache(4096)
def taken(path, size, changed):
    """When a picture was taken, by the clock of the camera, which wrote it into the picture (EXIF). None if it did not."""
    try:
        with open(path, 'rb') as f: b = f.read(1 << 20); f.seek(max(f.tell(), os.fstat(f.fileno()).st_size - (1 << 17))); b += f.read()        # HEIC may keep it behind the picture
        b = b[re.search(rb'(Exif|\0\0)\0\0(?=II\*\0|MM\0\*)', b).end():]; e = {b'II': '<', b'MM': '>'}[b[:2]]
        def tags(at): n, = struct.unpack_from(e + 'H', b, at); return {t: v for t, _, _, v in struct.iter_unpack(e + 'HHII', b[at + 2:at + 2 + 12 * n])}
        at = tags(tags(struct.unpack_from(e + 'I', b, 4)[0])[0x8769])[0x9003]; return time.mktime(time.strptime(b[at:at + 19].decode(), '%Y:%m:%d %H:%M:%S'))
    except (OSError, ValueError, KeyError, AttributeError, struct.error, OverflowError): return None
def s_files(a):
    d = inside(a['in'], 'folder'); kind = KINDS.get(a.get('kind')); got = []
    for f in os.scandir(d):
        ext = f.name.rpartition('.')[2].lower()
        if f.name[0] == '.' or kind and ext not in kind: continue
        try:
            if f.is_symlink(): inside(f.path)
            s = f.stat()
        except (No, OSError): continue
        if stat.S_ISREG(s.st_mode): got.append((f.name, s.st_size, s.st_mtime, os.path.realpath(f.path), ext))
    got.sort(key={'large': lambda f: -f[1], 'name': lambda f: f[0].lower()}.get(a.get('sort'), lambda f: -f[2])); top = max(1, min(int(a.get('top') or MOST), MOST))
    def whole(n, p):
        """What a download will be called: Firefox writes "film.x7Kd02aB.iso.part" beside an empty "film.iso"."""
        n = n.rpartition('.')[0]; short = re.sub(r'\.[\w-]{8}(?=(\.[^.]*)?$)', '', n); return short if os.path.exists(os.path.dirname(p) + '/' + short) else n
    rows = [{'name': whole(n, p) if e in KINDS['unfinished'] else n, 'size': z, 'changed': t, 'taken': taken(p, z, t) if e in KINDS['picture'] else None, 'file': p} for n, z, t, p, e in got[:top]]
    return {'rows': rows, **({'more': len(got) - MOST} if top == MOST < len(got) else {}), 'count': len(got), 'size': sum(f[1] for f in got), 'first': rows[0]['file'] if rows else why('Nothing there yet')}

def text(path, most):
    """The whole text of a file, or why not. A part of it would look like all of it."""
    with open(path, 'rb') as f: b = f.read(most + 1)
    if len(b) > most: raise No('Too long to show here')
    if b'\0' in b: raise No('It is not a text')
    return b.decode('utf-8-sig', 'replace')
def s_file(a):
    p = inside(a['file']); s = os.stat(p); out = {'changed': s.st_mtime, 'size': s.st_size}
    try: t = text(p, 1 << 20); return out | {'text': t, 'lines': len(t.splitlines())}
    except No as e: return out | {'text': why(str(e)), 'lines': why(str(e))}

def cell(v):
    """What stands in a table that we do not know: text or a number. 00123 stays a text, it is a ZIP code."""
    if type(v) in (int, float, bool) or v is None: return v
    t = str(v).strip(); return float(t.replace(',', '')) if re.fullmatch(r'-?(0|[1-9]\d{0,2}(,\d{3})+|[1-9]\d{0,14})(\.\d+)?', t) else t[:2000]
def listed(l): c = cut([r for r in l if type(r) is not list], MOST); return c | {'rows': [{str(k)[:80]: cell(v) for k, v in r.items() if type(v) not in (dict, list)} if type(r) is dict else {'value': cell(r)} for r in c['rows']], 'count': len(l)}
def understood(t):
    def odd(_): raise ValueError
    try: return json.loads(t, parse_constant=odd)
    except (ValueError, RecursionError): raise No('The answer cannot be read') from None
def s_table(a):
    p = inside(a['file']); t = text(p, 8 << 20)
    if p.lower().endswith('.json'):
        o = understood(t); o = o if type(o) is list else next((v for v in o.values() if type(v) is list), None) if type(o) is dict else None
        if o is None: raise No('There is no table in it')
        return listed(o)
    if not p.lower().endswith(('.csv', '.tsv', '.txt')): raise No('Only tables saved as CSV or JSON can be read')
    first = t.split('\n', 1)[0]; mark = max('\t;,', key=first.count); names, *rows = csv.reader(io.StringIO(t), delimiter=mark) if t.strip() else [[]]
    return listed([dict(zip(names, r)) for r in rows if any(r)])


def shut(cmd, reads=()):
    """The same command shut in: no network, nothing of the home folder but what it may read, and nothing that it could change."""
    return ['bwrap', '--unshare-all', '--die-with-parent', '--new-session', '--clearenv', '--setenv', 'PATH', '/usr/bin', '--setenv', 'HOME', '/tmp', '--setenv', 'LC_ALL', 'C.UTF-8', '--ro-bind', '/usr', '/usr', '--symlink', 'usr/lib', '/lib', '--symlink', 'usr/lib64', '/lib64',
            '--symlink', 'usr/bin', '/bin', '--ro-bind-try', '/etc/localtime', '/etc/localtime', '--ro-bind-try', '/etc/fonts', '/etc/fonts', '--proc', '/proc', '--dev', '/dev', '--size', str(64 << 20), '--tmpfs', '/tmp', *(x for r in reads for x in ('--ro-bind', r, r)), '--remount-ro', '/dev', '--remount-ro', '/', '--chdir', '/tmp', '--', *cmd]
def s_git(a):
    d = top = inside(a['folder'], 'folder')
    while not os.path.isdir(top + '/.git'):
        if top == home(): raise No('This folder has no history')
        top = os.path.dirname(top)
    # shut in, as a folder from elsewhere can name programs that git would start
    out = run(*shut(['sh', '-c', 'cd "$1" && git --no-optional-locks status --porcelain=v2 --branch && { git log -1 --format="# last %ct" 2>/dev/null || :; }', 'sh', d], [top])); ab = re.search(r'# branch\.ab \+(\d+)', out); last = re.search(r'# last (\d+)', out)
    return {'branch': re.search(r'# branch\.head (.*)', out)[1], 'changed': sum(1 for l in out.splitlines() if l[:1] != '#'), 'ahead': int(ab[1]) if ab else why('There is no other copy to compare with'), 'last': int(last[1]) if last else why('Nothing is saved in it yet')}

FIRST = re.compile(r'# *(python3|sh)\b(?: +reads: *(.*))?')
def script(text):
    """What runs it, and what its first line says that it reads."""
    m = FIRST.fullmatch(text.strip().split('\n', 1)[0].strip())
    if not m: raise No('Its first line has to say what it is, such as: # python3 reads: ~/Music')
    def one(p):
        try: return inside(p)
        except No: pass
        if inside(p, 'folder') == home(): raise No('It has to say which folder')        # hidden files, keys among them, would come with it
        return inside(p, 'folder')
    l = [p.strip() for p in (m[2] or '').split(',') if p.strip()]
    if len(l) > 8: raise No('It wants to read more than eight folders')
    return m[1], list(dict.fromkeys(map(one, l)))
def hidden(top):
    """An empty one in the place of each hidden file and folder: a folder of projects holds keys too."""
    out, n = [], 0
    for at, folders, files in os.walk(top):
        n += len(folders) + len(files)
        for f in (f for f in folders + files if f[0] == '.' and not os.path.islink(f'{at}/{f}')): out += ['--tmpfs', f'{at}/{f}'] if f in folders else ['--ro-bind', '/dev/null', f'{at}/{f}']
        folders[:] = [f for f in folders if f[0] != '.']
        if n > 50000 or len(out) > 600: raise No(f'{os.path.basename(top)} holds too much. It has to say a smaller folder')
    return out
def s_own(a):
    """A script of the piece's own. The keeper gives its text, and has the yes for exactly this text."""
    by, reads = script(a['script']); cmd = shut(['prlimit', f'--data={64 << 20}', '--nproc=32', '--cpu=5', f'--fsize={1 << 20}', '--', by, *(['-I', '-'] if by == 'python3' else ['-s'])], reads); i = cmd.index('--remount-ro')
    out = run(*cmd[:i], *(x for r in reads for x in hidden(r)), *cmd[i:], give=a['script'], most=1 << 20); o = understood(out[:1 << 20])
    return offered(o.get('rows', o.get('value')) if type(o) is dict else o)

def offered(v):
    """A value that we do not know, as the fields value, words and rows."""
    q = why('It is not a list')
    if type(v) is list: q = why('It is a list'); l = listed(v); del l['count']; return {'value': q, 'words': q, **l}
    if type(v) in (dict, type(None)): raise No('Nothing to show there' if v is None else 'There is more than one value there: ' + ', '.join(list(v)[:6]))
    n = cell(v); return {'value': n if type(n) in (int, float) else why('It is not a number'), 'words': str(v)[:20000], 'rows': q}


# ---- the network

def networks():
    """The networks this computer is a part of. Things at home have addresses there that look like any other, with IPv6 also from the outside."""
    import ipaddress
    n = lambda h: ipaddress.ip_address(bytes.fromhex(h)[::-1]); out = [ipaddress.ip_network(f'{n(r[1])}/{n(r[7])}', strict=False) for r in routes() if r[2] == '00000000' and r[7] != '00000000']
    return out + [ipaddress.ip_network((int(l[:32], 16), 56), strict=False) for l in peek(PROC + '/net/if_inet6').splitlines()]        # what a provider gives to one home
def public(ip):
    """Whether an address is out on the internet: not this computer, the network at home or the tailnet, however it is written."""
    import ipaddress
    i = ipaddress.ip_address(ip)
    if i.version == 6:
        inner = i.ipv4_mapped or i.sixtofour or i.teredo and i.teredo[1] or (ipaddress.ip_address(int(i) & 0xffffffff) if int(i) >> 32 in (0x64ff9b << 64, 0) else None)        # one inside the other
        if inner and int(i) > 1: return public(str(inner))
        if i.is_site_local: return False       # an old kind for the network at home, which Python takes for a public one
    return i.is_global and not i.is_multicast and not any(i.version == n.version and i in n for n in networks())
HOST = r'(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,61}[a-z0-9]'
def site(text):
    """The name of a web site, from what a person types."""
    h = re.sub(r'^https?://', '', text.strip().lower()).split('/')[0].rstrip('.')
    if not re.fullmatch(HOST, h): raise No(f'{text.strip()[:40]} is not the name of a web site')
    return h
def dial(ip, wait): return socket.create_connection((ip, 443), wait)
@functools.lru_cache(1)
def trust(): import ssl; return ssl.create_default_context()

def https(host, path='/', most=0, wait=10):
    """(code, headers, text) from a public web site. Its address is looked up once and judged, and exactly that one is connected to: a second look-up could say something else."""
    import http.client, ssl
    if not re.fullmatch(HOST, host): raise No(f'{host[:60]} is not the name of a web site')
    try: ips = [a[4][0] for a in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)]
    except (OSError, UnicodeError): raise No(f'{host} was not found') from None
    if not ips or not all(public(ip.split('%')[0]) for ip in ips): raise No(f'{host} is not out on the internet but on this computer or in your own network')
    s = None; late = threading.Timer(wait, lambda: s and s.shutdown(socket.SHUT_RDWR)); late.daemon = True; late.start(); end = time.monotonic() + wait        # also for one that sends a letter each second
    try:
        for ip in ips[:3]:
            try: s = dial(ip, 3); break
            except OSError: pass
        if not s: raise No(f'{host} does not answer')
        c = http.client.HTTPSConnection(host); s.settimeout(wait); c.sock = s = trust().wrap_socket(s, server_hostname=host)
        c.request('GET', path, headers={'User-Agent': HERE, 'Accept': 'application/json, */*;q=0.5', 'Accept-Encoding': 'identity', 'Connection': 'close'}); r = c.getresponse(); b = r.read(most + 1) if most else b''
        if time.monotonic() > end: raise TimeoutError
        if len(b) > most: raise No('The answer is too long')
        return r.status, r.headers, b.decode(errors='replace')
    except ssl.SSLCertVerificationError: raise No(f'{host} could not prove that it is {host}') from None
    except (OSError, http.client.HTTPException): raise No(f'{host} does not answer') from None
    finally:
        late.cancel()
        if s: s.close()

ADDRESS = re.compile(r'https://([^/?#{}]+)((?:[/?#](?:[^\s"<>\\^`{}|]|\{\w+\})*)?)')
def address(text, typed={}):
    """(host, the rest) of an address written in a piece. What was typed goes into the braces, which stand only after the host."""
    m = ADDRESS.fullmatch(text)
    if not m or not re.fullmatch(HOST, m[1].lower()): raise No('Only addresses that begin with https:// and the name of a site')
    def fill(b):
        if type(typed.get(b[1])) not in (str, int, float): raise No(f'{b[1]} is still empty')
        return urllib.parse.quote(str(typed[b[1]]), safe='')
    rest = re.sub(r'\{(\w+)\}', fill, m[2]).partition('#')[0]; rest = urllib.parse.quote(rest if rest[:1] == '/' else '/' + rest, safe="%/?:@!$&'()*+,;=~-._[]")
    if len(rest) > 4000: raise No('The address is too long')
    return m[1].lower(), rest
def fetched(host, path):
    """The text at an address. It may send on, but only within the same site."""
    for _ in range(4):
        code, head, body = https(host, path, 1 << 20)
        if code not in (301, 302, 303, 307, 308): break
        to = urllib.parse.urlsplit(urllib.parse.urljoin(f'https://{host}{path}', head.get('Location', '')))
        if to.scheme != 'https' or to.netloc.lower() != host: raise No(f'{host} sends on to {(to.hostname or "another place")[:60]}, which this piece did not name')
        path = address(urllib.parse.urlunsplit(to).replace('{', '%7B').replace('}', '%7D'))[1]
    if code != 200: raise No(f'{host} answers with an error ({code})')
    return body
def picked(o, path):
    for k, i in re.findall(r'([^.\[\]]+)|\[(\d+)\]', path):
        try: o = o[int(i)] if i and type(o) is list else o[k] if type(o) is dict else o['']
        except (LookupError, TypeError): raise No(f'The answer has no {path[:60]}') from None
    return o
def s_web(a): return offered(picked(understood(fetched(*address(a['address'], a.get('typed') or {}))), a['pick']))

def s_reach(a):
    if a['host'] == 'router':
        dev = device(); gate = next((r[2] for r in routes() if r[1] == '00000000' and r[0] == dev), None)
        if not gate: raise No('This network has no router with a known address')
        try: ms = float(re.search(r'time=([\d.]+)', run('ping', '-n', '-c1', '-W2', socket.inet_ntoa(bytes.fromhex(gate)[::-1])))[1])
        except (No, TypeError): return {'ok': False, 'time': why('No answer'), 'words': 'No answer'}
        return {'ok': True, 'time': ms, 'words': 'Answers'}
    if a['host'] == 'internet':        # what NetworkManager found out anyway
        try: n, on = (l.split()[1] for l in run('busctl', '--auto-start=no', 'get-property', 'org.freedesktop.NetworkManager', '/org/freedesktop/NetworkManager', 'org.freedesktop.NetworkManager', 'Connectivity', 'ConnectivityCheckEnabled').splitlines())
        except (No, ValueError): n, on = '0', 'false'
        words = {'1': 'Not connected', '2': 'This network wants you to sign in first', '3': 'Connected, but not to the internet', '4': 'Connected'}.get(n)
        if on != 'true' or not words: raise No('Nobody has looked yet')
        return {'ok': n == '4', 'time': why('Not measured'), 'words': words}
    host = site(a['host']); device(); t = time.monotonic()
    try: code = https(host)[0]
    except No as e: return {'ok': False, 'time': why('No answer'), 'words': str(e)}
    return {'ok': code < 500, 'time': (time.monotonic() - t) * 1000, 'words': 'Answers' if code < 500 else f'Answers with an error ({code})'}

STATES = dict(p.split('=') for p in 'AL=Alabama AK=Alaska AZ=Arizona AR=Arkansas CA=California CO=Colorado CT=Connecticut DE=Delaware DC=District_of_Columbia FL=Florida GA=Georgia HI=Hawaii ID=Idaho IL=Illinois IN=Indiana IA=Iowa KS=Kansas KY=Kentucky LA=Louisiana ME=Maine MD=Maryland MA=Massachusetts MI=Michigan MN=Minnesota MS=Mississippi MO=Missouri MT=Montana NE=Nebraska NV=Nevada NH=New_Hampshire NJ=New_Jersey NM=New_Mexico NY=New_York NC=North_Carolina ND=North_Dakota OH=Ohio OK=Oklahoma OR=Oregon PA=Pennsylvania PR=Puerto_Rico RI=Rhode_Island SC=South_Carolina SD=South_Dakota TN=Tennessee TX=Texas UT=Utah VT=Vermont VA=Virginia WA=Washington WV=West_Virginia WI=Wisconsin WY=Wyoming'.replace('_', '\xa0').split(' '))
STATES = {k: v.replace('\xa0', ' ') for k, v in STATES.items()}
def plainly(t): return re.sub(r'[^a-z0-9]+', ' ', re.sub("[\\u0300-\\u036f'.]", '', unicodedata.normalize('NFD', t.lower()))).strip()
@functools.lru_cache(64)
def town(text):
    """(name, state, latitude, longitude) of a US town. One that is far larger than all others of its name is meant without its state, otherwise the person is asked."""
    t = plainly(text); ways = [(t[:-len(w) - 1], s) for s, n in STATES.items() for w in (s.lower(), n.lower()) if t.endswith(' ' + w)] + [(t, None)]; got = {w: [] for w in ways}
    try: f = open(PLACES)
    except OSError: raise No('The list of towns is missing') from None
    with f:
        for l in f:
            names, state, *at, size = l.rstrip('\n').split('|')
            for n, s in ways:
                if s in (None, state) and n in names.split('/')[1:]: got[n, s].append((float(size), names.split('/')[0], state, *map(float, at)))
    hits = list({h[2]: h for h in sorted(next(filter(None, got.values()), []))}.values())[::-1]        # the largest of each state, the largest first
    if not hits: raise No(f'No town called {text.strip()[:40]} in the United States')
    if len(hits) > 1 and hits[0][0] < 4 * hits[1][0]: raise No(f'Which {hits[0][1]}? ' + ', '.join(dict.fromkeys(STATES.get(h[2], h[2]) for h in hits[:6])) + (', or another state' if len(hits) > 6 else ''))
    return hits[0][1:]
def at_time(v, now):
    """A time as a piece writes it, or already worked out: "17:00" is the next one."""
    if type(v) in (int, float): return v
    for f in '%Y-%m-%d %H:%M', '%Y-%m-%d':
        try: return time.mktime(time.strptime(v, f))
        except (ValueError, OverflowError): pass
    m = re.fullmatch(r'(\d\d?):(\d\d)', v); l = time.localtime(now)
    if not m or int(m[1]) > 23 or int(m[2]) > 59: raise No(f'{v[:30]} is not a time')
    t = time.mktime((*l[:3], int(m[1]), int(m[2]), 0, 0, 0, -1)); return t if t > now else time.mktime((*l[:2], l[2] + 1, int(m[1]), int(m[2]), 0, 0, 0, -1))
GRID = {}
def s_weather(a):
    import datetime
    now = time.time(); _, _, lat, lon = town(a['place']); at = at_time(a['at'], now) if a.get('at') else now; host = WEATHER.removeprefix('https://')
    if (lat, lon) not in GRID: GRID[lat, lon] = address(understood(fetched(host, f'/points/{lat:g},{lon:g}'))['properties']['forecastHourly'])
    if GRID[lat, lon][0] != host: raise No('weather.gov gave an answer that nobody expected')
    rows, best = [], None
    try:
        for p in understood(fetched(*GRID[lat, lon]))['properties']['periods']:
            start, end = (datetime.datetime.fromisoformat(p[k]).timestamp() for k in ('startTime', 'endTime')); rain = (p.get('probabilityOfPrecipitation') or {}).get('value'); wind = re.findall(r'\d+', p.get('windSpeed') or '')
            r = {'when': start, 'temperature': p['temperature'] if p['temperatureUnit'] == 'F' else p['temperature'] * 1.8 + 32, 'rain': rain, 'wind': max(map(int, wind)) if wind else None, 'words': p['shortForecast']}
            if start <= at < end: best = r
            if end > now and len(rows) < 24: rows.append(r)
    except (KeyError, TypeError, ValueError): raise No('weather.gov gave an answer that cannot be read') from None
    if not best: raise No('The forecast does not reach that far')
    return {k: why('The forecast does not say') if v is None else v for k, v in best.items() if k != 'when'} | {'rows': rows}

def sheets(name):
    """What the clerk of the sheets has for others, as Astrid would get it: of a mail with a code only that it is there."""
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(20); s.connect(os.environ.get('XDG_RUNTIME_DIR', '') + '/astrid/sheets.sock'); s.sendall(json.dumps({'do': 'source', 'name': name}).encode() + b'\n'); r = json.loads(s.makefile('rb').readline(1 << 22))
        if 'error' not in r: return r, [x for x in r['rows'] if type(x) is dict]
    except (OSError, ValueError, LookupError, TypeError): raise No('Mail does not answer right now') from None
    raise No(str(r['error'])[:200])
def s_mail(a):
    """Letters from people, and what is worth a look. The rest can wait, so nothing counts it."""
    r, l = sheets('mail'); on(r); l = [{'who': x.get('who'), 'subject': x.get('subject') or 'It may hold a code, so only Mail shows it', 'when': x.get('when'), 'waits': x.get('pile') == 'answer', 'new': x.get('new') is True} for x in l if x.get('pile') in ('answer', 'people', 'look')]
    l.sort(key=lambda x: not x['waits']); n = a.get('top'); return cut(l, int(n) if n else MOST) | {'count': len(l), 'waits': sum(x['waits'] for x in l)}
def on(r):
    if not r.get('accounts', True): raise No('No mail is connected')
def s_dates(a):
    """From the invitations in the mail. `next` is the one that begins next, not one that goes on already."""
    r, l = sheets('dates'); on(r); l = [{'title': x.get('title'), 'place': x.get('where'), 'when': x.get('when'), 'ends': x.get('ends')} for x in l]; now = time.time()
    x = next((x for x in l if type(x['when']) in (int, float) and x['when'] > now), None); q = why('No date is to come'); return {'rows': l, 'next': x['title'] if x else q, 'minutes': (x['when'] - now) / 60 if x else q}

# The world. A piece may end up in front of a model with all that it says, so all is asked "for a piece": no streets, no names, and points good to a kilometre
WORLD, USES, WORLDS = os.environ.get('ASTRID_WORLD_SOCK') or '/run/astrid/world.sock', '/usr/lib/astrid/uses', ('devices', 'here', 'heard')        # the variable is for tests
def world(do, **m):
    try:
        with socket.socket(socket.AF_UNIX) as s: s.settimeout(18); s.connect(WORLD); s.sendall(json.dumps({'do': do, **m}).encode() + b'\n'); r = json.loads(s.makefile('rb').readline(1 << 22))
    except (OSError, ValueError): raise No('The world does not answer right now') from None
    if 'error' in r: raise No(str(r['error'])[:200])
    return r
def point(q): return [*(round(v / 1000) * 1000 for v in q['at']), q['id']] if q.get('at') else None        # rounded here as well, whoever answers
def s_devices(a): l = [q for q in world('open', **{'for': 'piece'})['spots'] if q['kind'] == 'device']; return {'rows': [{'name': q['name'], 'place': q['note'], 'at': point(q), 'when': q['when'], 'battery': q['battery']} for q in l], 'count': len(l)}
def s_here(a):
    q = next((q for q in world('open', **{'for': 'piece'})['spots'] if q['id'] == 'device/laptop' and q.get('at') and q['when']), None)
    if not q: raise No('This laptop does not know yet where it is. It listens when it connects to a network')
    return {'place': q['note'], 'at': point(q), 'within': 3281, 'by': time.strftime('the networks heard %b %-d, %-I:%M %p', time.localtime(q['when']))}
def s_heard(a):
    """The newest first, what is loud by how loud, networks by how many. The store finds 200 things at most."""
    if a['what'] == 'networks':
        at = {q['id']: q for q in world('open', **{'for': 'piece'})['spots']}; day = time.strftime('%F', time.localtime(a.get('since') or 0)); r = world('ask', sql=f"SELECT place, max(n), max(day) FROM heard WHERE kind='net' AND place IS NOT NULL AND day>='{day}' GROUP BY place ORDER BY 2 DESC")['rows']
        l = [{'name': q['name'], 'note': f'{n} network{"s" * (n != 1)} in one day', 'at': point(q), 'when': q['when']} for p, n, _ in r if (q := at.get(f'place/{p}'))]; full = False
    else:
        r = world('find', words=a['what'].removesuffix('s'), **{'for': 'piece'})['spots']; full = len(r) >= 200; l = [{'name': q['name'], 'note': q['note'], 'at': point(q), 'when': q['when']} for q in r if q['kind'] == a['what'].removesuffix('s') or a['what'] == 'loud']; l = [q for q in l if (q['when'] or 0) >= (a.get('since') or 0)]
        if a['what'] != 'loud': l.sort(key=lambda q: -(q['when'] or 0))
    return cut(l, int(a.get('top') or MOST)) | {'count': why('There are more than 200') if full else len(l)}

def camera(name=''):
    """(file, name) of the first camera here with `name` in its name. A camera has a second device for its data, whose index is not 0."""
    l = sorted(glob.glob(SYS + '/class/video4linux/video*'), key=lambda d: int(re.sub(r'\D', '', os.path.basename(d)) or 0)); l = [('/dev/' + os.path.basename(d), peek(d + '/name')[:60] or 'the camera') for d in l if peek(d + '/index') == '0']
    if not l: raise No('There is no camera here')
    if hit := next((c for c in l if name.casefold() in c[1].casefold()), None): return hit
    raise No(f'No camera here is called {name[:40]}. There are: {", ".join(dict.fromkeys(n for _, n in l))}')
def s_camera(a):
    """Not in table.txt: the part Camera asks for it. Who is in from outside may see a window, and must not see the room. `last` comes from the keeper, as for serial."""
    try: r = json.loads(a['last']); guests, blind = r['guests'], {'page', 'shell', 'program'} & set(r['missing'])
    except (KeyError, ValueError, TypeError): blind = True
    if blind: raise No('The camera rests until it is known who is in this computer')
    if guests: raise No(f'The camera rests while {str(guests[0]["name"])[:40] or "somebody"} is here')
    return {'device': camera(a.get('device') or '')[0]}

def s_serial(a):
    """The last line that a device sent. `last` comes from the keeper, which listens (see WATCH)."""
    if not os.path.exists(port(a['device'])): raise No(f'{a["device"][:40]} is not plugged in')
    if not a.get('last'): raise No('It has sent nothing yet')
    n = re.findall(r'-?\d+(?:\.\d+)?', a['last']); return {'value': float(n[-1]) if n else why('There is no number in it'), 'words': a['last']}
def port(name):
    if not re.fullmatch(r'tty(USB|ACM)\d{1,3}', name := name.removeprefix('/dev/')): raise No('A device is called ttyUSB0 or ttyACM0')
    return f'{SERIAL}/{name}'


# Programs that say when something changed, for the sources of the pace "change": each line they print brings a look. What they do not tell is seen every 10 s
WATCH = {'sound': lambda a: ['pactl', 'subscribe'], 'media': lambda a: ['playerctl', '-F', 'metadata', '--format', '{{status}} {{title}}'], 'wifi': lambda a: ['nmcli', 'monitor'], 'bluetooth': lambda a: ['gdbus', 'monitor', '--system', '--dest', 'org.bluez'],
         'serial': lambda a: ['sh', '-c', 'stty -F "$1" "$2" raw -echo && exec cat "$1"', 'sh', port(a['device']), str(int(a['speed']))], 'camera': lambda a: [USES]}
TELLS = {'sound': r' on (sink|server) '}        # only these lines count: asking for the volume is an event there too
FOLDER = {'files': lambda a: inside(a['in'], 'folder'), 'file': lambda a: os.path.dirname(inside(a['file'])), 'table': lambda a: os.path.dirname(inside(a['file'])),
          **{s: lambda a: WORLD.removesuffix('.sock') for s in WORLDS}}        # what inotify watches

ALL = {k[2:]: f for k, f in globals().items() if k.startswith('s_')}
