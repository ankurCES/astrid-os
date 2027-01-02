"""Programs: finding one to install in Arch's list and in Flathub's, removing one wherever it came from, AppImages, and the open tabs of Firefox.

Nothing here installs or removes a package. A row says what there is, the Line proposes it to rootd (arch:NAME, flathub:ID, remove:NAME, update:), and the person holds Super+Y.
Which names have a dot in them that way (remove:org.mozilla.firefox) are Flatpaks, the others are packages."""
import errno, glob, json, os, re, shutil, socket, stat, threading, time
from concurrent.futures import ThreadPoolExecutor
import actions
from actions import flat
from sources import No, run

LIST = (os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache')) + '/astrid/flathub'; COLUMNS = 'application,name,description,download-size'; DAY = 86400
ID, PACKAGE = r'[A-Za-z][\w-]*(\.[\w-]+){2,}', r'[A-Za-z0-9@_+][A-Za-z0-9@._+-]{0,127}'        # as rootd wants them
WEB = f'{os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"}/astrid/web.sock'
FUSE, KEEP = '/usr/lib/libfuse.so.2', 'It can do everything you can, and nobody has checked it'

def TAKES(at): return 3 if re.search(r'(?i)^/.*\.appimage$', at) else 2 if re.match('(tab|arch|flathub|remove|update):', at) else 0
def near(t): return re.sub(r'[\W_]+', '', t.lower())


# ---- what a Flatpak may use, in words

FOLDERS, WHOLE, SETTINGS = 'Desktop Documents Downloads Music Pictures Videos'.split(), {'host', 'home', '~', '', '/home'}, {'xdg-config', 'xdg-data', '~/.config', '~/.local', '~/.local/share'}
def uses(metadata):
    """[words], the worst first, from what Flathub says about a program. Something that gives it everything else is said as that."""
    groups = {m[1]: dict(l.split('=', 1) for l in m[2].splitlines() if '=' in l) for m in re.finditer(r'(?ms)^\[([^\]\n]+)\]\n(.*?)(?=^\[|\Z)', metadata)}
    c = {k: {re.sub('^if:([^:]*).*', r'\1', x) for x in v.split(';') if x and x[0] != '!'} for k, v in groups.get('Context', {}).items()}; out = []
    talks = {k for g in ('Session Bus Policy', 'System Bus Policy') for k, v in groups.get(g, {}).items() if v in ('talk', 'own')}; sockets, devices = c.get('sockets', set()), c.get('devices', set())
    def say(when, words): when and words not in out and out.append(words)
    places = {(x := p.split(':'))[0].rstrip('/'): x[-1] != 'ro' for p in c.get('filesystems', ())}; pipe = 'xdg-run/pipewire-0' in places
    say('session-bus' in sockets or 'system-bus' in sockets or talks & {'org.freedesktop.Flatpak', 'org.freedesktop.systemd1', 'org.freedesktop.impl.portal.PermissionStore', 'org.freedesktop.*', '*'} or any(w and 'flatpak' in p for p, w in places.items()), 'Everything you can do')        # the ways out of its box, as root/rootd.py has them
    whole = WHOLE & places.keys()        # whether it may change them
    say(any(places[p] for p in whole), 'All your files'); say(whole and not any(places[p] for p in whole), 'All your files, but it cannot change them'); say(any(places[p] for p in SETTINGS & places.keys()), 'The settings of your other programs')
    say(talks & {'org.freedesktop.secrets', 'org.gnome.keyring', 'org.kde.kwalletd5', 'org.kde.kwalletd6'}, 'Your saved passwords'); say('ssh-auth' in sockets, 'Your keys for servers'); say('gpg-agent' in sockets, 'Your keys for signing')
    if not whole:
        own = [d for d in FOLDERS if any(p.split('/')[0] == 'xdg-' + d.lower().replace('downloads', 'download') for p in places)]
        say(own, 'Your ' + ' and '.join(filter(None, (', '.join(own[:-1]), *own[-1:])))); say(any(p[0] in '/~' for p in places.keys() - SETTINGS), 'Some other folders')
    say('all' in devices, 'Camera and all devices'); say(pipe and 'all' not in devices, 'Camera'); say('pulseaudio' in sockets or pipe, 'Sound and microphone'); say('network' in c.get('shared', ()), 'The network'); say('x11' in sockets, 'What you type in some other programs')
    say('usb' in devices, 'USB devices'); say('input' in devices, 'Game controllers'); say('cups' in sockets, 'Printers')
    return out
known = {}        # until the list is fetched anew. The question that rootd asks reads it again
def can(id):
    """The words for one that is not here yet, or None. Only its description is fetched for that. With --cached flatpak says nothing at all and calls it a success: an empty answer is no answer."""
    if id not in known:
        try: t = run('flatpak', 'remote-info', '--system', '--show-metadata', 'flathub', id, wait=1)
        except No: t = ''
        if '[Application]' not in t: return None
        known[id] = uses(t)
    return known[id]
def note(id):
    l = can(id)
    if l is None: return 'What it can use is not known before it is here'
    if 'Everything you can do' in l: return 'It can do everything you can'
    return 'It can use ' + (', '.join(w[0].lower() + w[1:] for w in l[:3]) + (' and more' if len(l) > 3 else '') if l else 'nothing of yours')


# ---- the two lists

def size(n): return f'{n / 1e9:.1f} GB' if n >= 1e9 else f'{max(1, round(n / 1e6))} MB'
def online():
    """Whether there is a way out at all. Whether somebody answers there shows when it is tried."""
    try:
        with open('/proc/net/route') as f: four = any(l.split()[1:2] == ['00000000'] for l in f)
        with open('/proc/net/ipv6_route') as f: return four or any(l.startswith('0' * 32 + ' 00') and not l.rstrip().endswith(' lo') for l in f)
    except OSError: return True
def arch(words):
    """[(name, about, is here)] of Arch's own list, which is there without a network."""
    like = [f'^{near(words)}$'] if len(near(words)) < 2 else ['[-_]?'.join(map(re.escape, re.sub('[-_]', '', w) or w)) for w in words.split()]        # 7zip is called 7-zip by many, and R is not every name with an r
    try: t = run('pacman', '--color=never', '-Ss', '--', *like)
    except No: return []        # it says the same for nothing found
    return [(m[2], flat(m[4]), bool(m[3])) for m in re.finditer(rf'(?m)^(core|extra|multilib)/({PACKAGE}) \S+(?: \([^)\n]*\))?( \[installed[^\]\n]*\])?\n    (.*)$', t)]
asking = threading.Lock()
def listed():
    """[(id, name, about, size)] as Flathub had it the last time, or None."""
    try:
        with open(LIST, encoding='utf-8', errors='replace') as f: return [p for l in f if len(p := l.rstrip('\n').split('\t')) == 4 and re.fullmatch(ID, p[0], re.ASCII)]
    except OSError: return None
def fetch(first):
    """The list, with what people call the programs in it: 12 MB, which flatpak keeps and checks. The very first time also without that before it, as it is there sooner."""
    for names in (False, True)[not first:]:
        try: names and run('flatpak', 'update', '--system', '--appstream', '--noninteractive', 'flathub', wait=120)
        except No: pass
        try: t = run('flatpak', 'remote-ls', '--system', '--app', '--columns=' + COLUMNS, 'flathub', wait=60)
        except No: return
        if t: known.clear(); os.makedirs(os.path.dirname(LIST), exist_ok=True); f = open(LIST + '.new', 'w', encoding='utf-8'); f.write(t); f.close(); os.replace(LIST + '.new', LIST)
tried, fetching = -DAY, threading.Thread()
def flathub():
    """The same. When it is older than a day it is fetched anew beside this answer. The first one is waited for, but not longer than the Line waits for us. Only when somebody asks, and what they ask for is looked for here."""
    global tried, fetching
    with asking:        # letters come quickly, and one asking is enough
        try: old = time.time() - os.stat(LIST).st_mtime > DAY
        except OSError: old = None
        if old is not False and not fetching.is_alive() and time.monotonic() - tried > (600 if old else 30): tried = time.monotonic(); fetching = threading.Thread(target=fetch, args=(old is None,), daemon=True); fetching.start()
    end = time.monotonic() + 1
    while (l := listed()) is None and fetching.is_alive() and time.monotonic() < end: time.sleep(.03)
    return l
PARTS = re.compile(r'^(lib|python-|perl-|ruby-|haskell-|ttf-|otf-|lua\d*-)|-(docs?|devel|debug|data|common|i18n.*|l10n.*|lang.*|headers)$')
def fits(q, name, about, id=''):
    """How well it is what was typed, or 0."""
    n, last, words = near(name), near(id.rpartition('.')[2]), re.split(r'[\W_]+', name.lower())
    s = 9 if q in (n, last) else 7 if q in (near(w) for w in words) else 6 if n.startswith(q) or last.startswith(q) else 4 if q in n or q in last or q in near(id) else 2 if q in near(about) else 0
    return s and s - 3 * bool(PARTS.search(name)) - min(.9, len(name) / 60)
def found(words, more=lambda l: None, exact=False):
    """Rows for what was typed. exact: nobody said "install", so only what has just that name, or nearly."""
    q = near(words); least = 5.5 if exact else .1
    if not q: return []
    best = lambda l, n: [p for p in l if p[0] > 3 or l[0][0] <= 3][:n]        # one that only speaks of it is for when nothing is called that
    a = best(sorted(((s, *p) for p in arch(words) if (s := fits(q, p[0], p[1])) >= least), key=lambda p: -p[0]), 1 if exact else 3)
    if len(q) < 2 and not a: return [{'key': 'none', 'name': 'Type a longer name'}]
    sure = a and a[0][0] > 3
    people = {near(p[1]): flat(p[1]) for p in listed() or ()}        # Arch has no names for people, Flathub has
    def row(p):
        _, n, _, here = p; name = people.get(near(n), n)
        if here: return {'key': 'arch:' + n, 'name': f'{name} is here already', 'note': 'From Arch'}
        try: s = sum(int(x) for x in run('pacman', '-Sp', '--print-format', '%s', '--', n).split() if x.isdigit())        # with what it brings along
        except No: s = 0
        return {'key': 'arch:' + n, 'name': 'Install ' + name, 'note': 'Arch, checked, updated with the system' + (f', {size(s)}' if s else ''), 'at': 'arch:' + n}
    if not online(): return [] if exact else [row(p) for p in a if p[3]] or [{'key': 'none', 'name': 'Not connected. Nothing can be installed now'}]
    with ThreadPoolExecutor(3) as pool: first = list(pool.map(row, a))
    sure and not exact and more(first)        # the other list can take a moment, and may be only on its way
    l = flathub() if len(q) > 1 else []; f = best(sorted(((s, *p) for p in l or [] if (s := fits(q, p[1], p[2], p[0])) >= least), key=lambda p: -p[0]), 1 if exact else 2)
    if sure: f = [p for p in f if p[0] > 3]
    elif f and f[0][0] > 3: first = []
    mine = {os.path.basename(e)[:-8] for e in glob.glob('/var/lib/flatpak/exports/share/applications/*.desktop')}
    with ThreadPoolExecutor(2) as pool: can_use = list(pool.map(lambda p: '' if p[1] in mine else note(p[1]), f))
    out = [{'key': 'flathub:' + id, 'name': f'Install {flat(n)}', 'note': f'Flathub, {flat(s)}. {u}', 'at': 'flathub:' + id} if u else {'key': 'flathub:' + id, 'name': f'{flat(n)} is here already', 'note': 'From Flathub'} for (_, id, n, _, s), u in zip(f, can_use)]
    if exact: return [] if any('at' not in r for r in first + out) else first + out        # who has it means that one
    if l is None and fetching.is_alive(): out = [{'key': 'none', 'name': 'Asking Flathub', 'note': 'Its list comes for the first time. Look again in a moment'}]
    if not a and not out: return [{'key': 'none', 'name': f"Neither Arch nor Flathub has '{flat(words)}'" if l is not None else f"Arch has no '{flat(words)}', and Flathub does not answer"}]
    return out if sure else first + out        # the good ones of Arch are there already


# ---- what is here, and where it came from

def places(): return [os.path.expanduser('~/.local/share/applications'), os.path.expanduser('~/.local/share/flatpak/exports/share/applications'), '/var/lib/flatpak/exports/share/applications', '/usr/local/share/applications', '/usr/share/applications']
def entries():
    """{file: (id, name)}. Of two with the same id only the first counts, as everywhere."""
    out, seen = {}, set()
    for d in places():
        for f in sorted(glob.glob(d + '/*.desktop')):
            i = os.path.basename(f)[:-8]
            if i in seen: continue
            seen.add(i)
            try: t = open(f, encoding='utf-8', errors='replace').read(1 << 16).split('\n[Desktop Action')[0]
            except OSError: continue
            needs = re.search(r'(?m)^TryExec=(.*)$', t)        # ours for Firefox stays when Firefox goes
            if (n := re.search(r'(?m)^Name=(.*)$', t)) and not re.search(r'(?m)^(NoDisplay|Hidden)=true', t) and (not needs or shutil.which(needs[1].strip())): out[f] = i, flat(n[1])
    return out
def origin(f, id, name):
    """The row that removes it."""
    odd = {'key': 'none:' + id, 'name': f'{name} came another way', 'note': 'Nothing here can remove it'}
    if f.startswith('/var/lib/flatpak/') and re.fullmatch(ID, id, re.ASCII): return {'key': 'remove:' + id, 'name': f'Remove {name}', 'note': 'From Flathub. What it saved in your home stays', 'at': 'remove:' + id}
    if os.path.basename(f).startswith('appimage-') and kept(f): return {'key': 'remove:' + f, 'name': f'Remove {name}', 'note': 'An AppImage. It goes into the trash', 'at': 'remove:' + f, 'word': 'remove'}
    if f.startswith('/usr/local/share/') and os.path.exists(g := '/usr/share/applications/' + os.path.basename(f)): f = g        # ours stands in front of that of the package
    if not f.startswith('/usr/'): return odd
    try: p = run('pacman', '-Qoq', '--', f).split()
    except No: return odd
    return {'key': 'remove:' + p[0], 'name': f'Remove {name}', 'note': f'From Arch{"" if near(p[0]) == near(name) else ", " + p[0]}', 'at': 'remove:' + p[0]} if len(p) == 1 and re.fullmatch(PACKAGE, p[0], re.ASCII) else odd
def gone(words):
    """Rows for "remove X". X is a name, or the id of a program's row in the Line."""
    q, l = near(words), entries()
    if not q: return []
    same = [(9, f) for f, v in l.items() if v[0] == words] or sorted(((s, f) for f, v in l.items() if (s := fits(q, v[1], '', v[0])) > 3), reverse=True); rows = list({r['key']: r for r in (origin(f, *l[f]) for _, f in same[:4])}.values())
    if not rows and re.fullmatch(PACKAGE, words.strip(), re.ASCII):        # a program for the terminal has no entry
        try: run('pacman', '-Qq', '--', words.strip()); rows = [{'key': 'remove:' + words.strip(), 'name': f'Remove {words.strip()}', 'note': 'From Arch', 'at': 'remove:' + words.strip()}]
        except No: pass
    return rows or [{'key': 'none', 'name': f"Nothing here is called '{flat(words)}'"}]


# ---- AppImages: one file, kept in ~/Applications, with a row in the Line

def title(path):
    """krita-5.2.11-x86_64.AppImage is called krita."""
    n = re.sub(r'(?i)\.appimage$', '', flat(os.path.basename(path))) or 'Program'; return re.split(r'(?i)[-_. (]+(?:v?\d[\w.]*|x86[-_]?64|amd64|linux\d*|latest|stable|nightly|release)(?![^\W_])', n)[0] or n
def kept(entry):
    """The file that an entry of ours starts, or None."""
    try: m = re.search(r'(?m)^X-Astrid-AppImage=(.*)$', open(entry, encoding='utf-8').read(1 << 16)); return m and json.loads(m[1])
    except (OSError, ValueError): return None
def looked(path):
    """Its first part, if it is an AppImage for this computer. It is not started for that, and nothing in it is unpacked."""
    try:
        with open(path, 'rb', opener=lambda p, how: os.open(p, how | os.O_NONBLOCK)) as f:        # a pipe with such a name would be waited for forever
            s = os.fstat(f.fileno()); b = f.read(1 << 20) if stat.S_ISREG(s.st_mode) else b''; n = lambda at, many: int.from_bytes(b[at:at + many], 'little'); end = n(40, 8) + n(58, 2) * n(60, 2)
            f.seek(min(end, s.st_size)); inside = f.read(48)        # what it carries stands behind the table that ends its own part, and says how long it is
    except OSError: raise No(f'{flat(os.path.basename(path))} cannot be read') from None
    if b[:4] != b'\x7fELF' or b[8:10] != b'AI' or b[10] not in (1, 2): raise No('This is no AppImage, whatever its name says')
    if b[18:20] != b'\x3e\x00': raise No('This program is for another kind of computer')
    if end < 64 or s.st_size < end + (int.from_bytes(inside[40:], 'little') if inside[:4] == b'hsqs' else 48): raise No('This file is not whole. Load it again')
    return b
def keep(path):
    file = re.sub(r'[^\w .+()-]', '-', flat(os.path.basename(path))); name = title(file)        # an entry with $, % or a quotation mark in its command is read in different ways
    b = looked(path); fuse = b'libfuse.so.2' in b and not os.path.exists(FUSE)
    apps = os.path.expanduser('~/Applications'); entry = f'{places()[0]}/appimage-{near(name) or "program"}.desktop'
    if os.path.exists(entry): raise No(f'Another {name} is here already. First: remove {name}')
    def go():
        os.makedirs(apps, exist_ok=True); os.makedirs(os.path.dirname(entry), exist_ok=True); inside = os.path.realpath(path) == os.path.realpath(f'{apps}/{file}'); mode = os.stat(path).st_mode
        try: to = path if inside else actions.place(path, apps, file); note = ''
        except OSError as e:
            if e.errno != errno.EXDEV: raise
            with open(path, 'rb') as i: to = actions.fresh(apps, file, lambda o: shutil.copyfileobj(i, o, 1 << 20)); note = '. The file on the other disk stays'
        os.chmod(to, 0o755)
        with open(entry, 'x', encoding='utf-8') as f: f.write(f'[Desktop Entry]\nType=Application\nName={name}\nExec="{to}" %U\nTerminal=false\nX-Astrid-AppImage={json.dumps(to)}\n')
        return {'says': f'{name} is a program now{note}' + ('. It needs fuse2 too, once. Type "install fuse2"' if fuse else ''), 'undo': {'to': to, 'from': '' if inside or note else path, 'copy': bool(note), 'mode': mode & 0o777, 'entry': entry, 'name': name}}
    return {'ask': {'words': f'Keep {name} as a program? {KEEP}', 'lines': [flat(path)], 'then': go}}
def drop(entry):
    file = kept(entry); name = next((v[1] for f, v in entries().items() if f == entry), '')
    if not file or os.path.dirname(entry) != places()[0]: raise No('Nothing here put that there')
    def go():
        gone = actions.trash(*filter(os.path.exists, (file, entry))); return {'says': f'{name} is in the trash. What it saved in your home stays', 'undo': {'gone': gone, 'name': name}}
    return {'ask': {'words': f'Remove {name}?', 'lines': [flat(file)], 'then': go}}


# ---- what the clerk asks for

def web(**m):
    """A word to Firefox (../web/host.py), or None if it does not run."""
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(.8)
        try: s.connect(WEB); s.sendall(json.dumps(m).encode() + b'\n'); r = json.loads(s.makefile(encoding='utf-8').readline())
        except (OSError, ValueError): return None
    return r if type(r) is dict else None
def names():
    """The open tabs. The one in front is first, then the others as they were used."""
    return [{'key': f'tab:{t["n"]}', 'name': flat(t['title']) or flat(t['host']), 'note': flat(t['host']), 'others': ['tab'], 'at': f'tab:{t["n"]}'} for t in (web(do='tabs') or {}).get('tabs', [])]
CALLED = {'vscode': 'visual studio code', 'vs code': 'visual studio code', 'c++': 'gcc', 'g++': 'gcc', **dict.fromkeys(('word', 'excel', 'powerpoint', 'office', 'microsoft office'), 'libreoffice')}        # what people say, where neither list has it
def rows(words, front, more):
    m = re.match(r'(?i)\s*(install|remove|uninstall|updates?|upgrade)\b\s*(.*)$', flat(words)); do, x = (m[1].lower(), re.sub(r'(?i)^the\s+|\s+please$', '', m[2])) if m else ('', flat(words))
    if do in ('update', 'updates', 'upgrade'): return [{'key': 'update:', 'name': 'Update everything', 'note': 'The system, this desktop, and what came from Flathub', 'at': 'update:'}] if x.lower() in ('', 'everything', 'all', 'programs', 'system') else []
    if do in ('remove', 'uninstall'): return gone(x)
    if do == 'install': return found(CALLED.get(x.lower().strip(), x), more)
    return found(x, exact=True) if len(near(x)) > 2 and len(x.split()) < 4 and re.fullmatch(r'[\w .+-]+', x) else []
def show(at, more):
    if at.startswith('tab:'):
        r = web(do='show', n=int(at[4:])) if at[4:].isdigit() else {'error': 'That tab is not open any more'}
        if not r or 'error' in r: raise No((r or {}).get('error', 'Firefox does not answer. Start it again to bring its tabs into the Line'))
        return {'run': ['true']}        # Firefox and the engine did it already
    if not at.startswith('/'): raise No('Only the Line can ask for that. In a terminal: os-sys')
    looked(at); return {'road': [['Applications', os.path.expanduser('~/Applications')], [title(at), at]], 'says': f'Keep {title(at)} as a program?', 'rows': [{'id': 'keep', 'kind': 'word', 'text': 'Keep it', 'note': KEEP}]}
def word(at, name, ids, text, who):
    if (name == 'keep' or name == 'open' and list(ids) == ['keep']) and at.startswith('/'): return keep(at)
    if name == 'remove' and at.startswith('remove:/'): return drop(at[7:])
    raise No('That does nothing here')
def back(undo):
    if 'gone' in undo: actions.untrash(undo['gone']); return {'says': f'{undo["name"]} is back'}
    actions.trash(undo['entry'])
    if undo['from']: os.chmod(undo['to'], undo['mode']); actions.place(undo['to'], *os.path.split(undo['from']))
    elif undo['copy']: actions.trash(undo['to'])
    return {'says': f'{undo["name"]} is a file again'}
