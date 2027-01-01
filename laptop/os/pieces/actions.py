"""What a button can do: one function a_NAME for each action of table.txt that takes a while. The quick ones, which only change the piece itself, are in keeper.py.

It gets `p`, where the piece and what the keeper knows about it stands, and the arguments, whose kinds the keeper has checked. It gives what to say after the piece's name, or "".
Nothing here writes over a file, and p.made() notes each new one, so that Undo can put it into the trash. What does not work is a No, in the person's words."""
import csv, glob, itertools, json, os, re, shutil, signal, socket, subprocess, tempfile, time, urllib.parse
from sources import No, Over, home, inside, mode, peek, processes, PROC, run, service, shut, taken

BIN, ROOT = '/usr/lib/astrid', '/run/astrid/root.sock'
UNSEEN = re.compile('[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u202a-\u202e\u2060-\u206f\u3164\ufeff\uffa0\ufff0-\ufffb\U000e0000-\U000e0fff\ud800-\udfff]')        # as in shell/hits.js: marks that nobody sees, or that turn a line around
def flat(t): return ' '.join(re.sub(r'[\s\x00-\x1f\x7f-\x9f\u2800]+', ' ', UNSEEN.sub('', str(t))).split())
def short(path): return path.removeprefix(home() + '/')
def some(n, what): return f'{n:,} {what}' + 's' * (n != 1)


# ---- the desktop

def niri(what):
    s = socket.socket(socket.AF_UNIX); s.settimeout(2)
    try:
        with s: s.connect(os.environ.get('NIRI_SOCKET', '')); s.sendall(json.dumps(what).encode() + b'\n'); r = json.loads(s.makefile(encoding='utf-8').readline())
    except (OSError, ValueError): raise No('The desktop does not answer') from None
    return r.get('Ok')
def spawn(*cmd):
    """Through niri a program gets a place of its own and stays when the keeper ends."""
    niri({'Action': {'Spawn': {'command': list(cmd)}}}); return ''
def held():
    """Whether Astrid holds a window now, so that a press may be hers. Any touch of a real hand ends that before the press arrives. A niri without our field knows no hold, and one that nobody can ask counts as one."""
    s = socket.socket(socket.AF_UNIX); s.settimeout(1); seen = False
    with s:
        try:
            s.connect(os.environ.get('NIRI_SOCKET', '')); s.sendall(b'"EventStream"\n')
            for l in s.makefile(encoding='utf-8'):
                e = json.loads(l); seen = True; s.settimeout(.3)
                if 'FieldChanged' in e: return e['FieldChanged']['held'] is not None
        except (OSError, ValueError, LookupError, TypeError): pass
    return not seen

def a_web_open(p, link): return spawn('firefox', link)
def a_file_open(p, file):
    if file.endswith('.desktop'): raise No(f'{os.path.basename(file)} is a program, not a document')
    return spawn('gio', 'open', file)
def a_program_open(p, name):
    want = name.strip().lower()
    for d in os.path.expanduser('~/.local/share/applications'), '/var/lib/flatpak/exports/share/applications', '/usr/share/applications':
        for f in sorted(glob.glob(d + '/*.desktop')):
            t = peek(f).split('\n[Desktop Action')[0]; n = re.search(r'(?m)^Name=(.*)$', t)
            if n and want in (n[1].strip().lower(), os.path.basename(f)[:-8].lower()) and not re.search(r'(?m)^(NoDisplay|Hidden)=true', t): return spawn('gio', 'launch', f)
    raise No(f'There is no program called {name[:40]}')

def a_world_show(p, at): return spawn(BIN + '/line', 'world', at[2])
def a_media_play(p): run('playerctl', 'play-pause'); return ''
def a_media_next(p): run('playerctl', 'next'); return ''
def a_media_back(p): run('playerctl', 'previous'); return ''
def a_sound_volume(p, to): run('wpctl', 'set-volume', '@DEFAULT_AUDIO_SINK@', f'{max(0, min(to, 100)) / 100:.2f}'); return ''
def a_screen_light(p, to): run(BIN + '/light', f'{max(1, min(round(to), 100))}%'); return ''
def a_power_mode(p, to):
    m = {'save power': 'power-saver', 'balanced': 'balanced', 'performance': 'performance'}.get(to)
    if not m: raise No('There are three: save power, balanced and performance')
    run('powerprofilesctl', 'set', m); mode.cache_clear(); return ''

def unit(pid): return peek(f'{PROC}/{pid}/cgroup').rpartition('::')[2]
def a_program_end(p, process):
    pid, start = map(int, process.split('-')); name = p.names.get(process, 'It')
    try: fd = os.pidfd_open(pid)
    except OSError: raise No(f'{name} has ended already') from None
    try:
        if (processes().get(pid) or [0] * 4)[3] != start: raise No(f'{name} has ended already')        # looked at after its handle is ours, so it is no other with the same number
        if os.stat(f'{PROC}/{pid}').st_uid != os.getuid(): raise No(f'{name} belongs to the system')
        if re.search(r'/session\.slice/|/init\.scope$|/astrid[^/]*\.(service|scope)', unit(pid)): raise No(f'The desktop needs {name}')
        try: windows = [w['id'] for w in niri('Windows')['Windows'] if w.get('pid') == pid]
        except (No, LookupError, TypeError): windows = []
        for i in windows: niri({'Action': {'CloseWindow': {'id': i}}})        # so that it can ask about what is not saved
        if not windows: signal.pidfd_send_signal(fd, signal.SIGTERM)
    finally: os.close(fd)
    return f'asked {name} to close'
def a_service_restart(p, name):
    who, d = service(name, 'Slice')
    if not who: raise No('That service belongs to the system')
    if d.get('Slice') == 'session.slice' or re.match(r'(astrid|niri|dbus|xdg-|app-niri)', d['Id']): raise No('The desktop needs it')
    run('systemctl', '--user', 'restart', '--', d['Id'], wait=60); return f'restarted {name}'

def propose(action, **args):
    """To the root helper. Its question is Super+Y, held for a second: nothing here can answer it."""
    s = socket.socket(socket.AF_UNIX); s.settimeout(1800)
    with s:
        try:
            s.connect(ROOT); s.sendall(json.dumps({'do': 'propose', 'action': action, 'args': args}).encode() + b'\n')
            for l in s.makefile(encoding='utf-8'):
                m = json.loads(l)
                if 'error' in m: raise No(m['error'])
                if m.get('state') in ('refused', 'expired'): raise No('Nothing was changed')
                if m.get('done') and m['code']: raise No(m['note'])
                if m.get('done'): return 'is done: ' + m['note']
        except (OSError, ValueError, LookupError): pass
    raise No('The helper for changes to the system does not answer')
def a_system_install(p, names): return propose('install', names=names)
def a_system_remove(p, names): return propose('remove', names=names)
def a_system_update(p): return propose('update')
def a_system_service(p, name, verb): return propose('service', name=name, verb=verb)


# ---- files: only new ones, and into the trash

def clean(name): return re.sub(r'/', '-', flat(name)).lstrip('. ')[:60].strip() or 'Without a name'
def place(new, folder, name):
    """Gives a finished file its name, or "name 2" if there is one: a link fails when the name is taken, also by somebody who was quicker."""
    stem, ext = os.path.splitext(name)
    for n in itertools.count(1):
        to = f'{folder}/{stem}{f" {n}" if n > 1 else ""}{ext}'
        try: os.link(new, to); os.unlink(new); return to
        except FileExistsError: pass
def fresh(folder, name, fill):
    """A new file in a folder, whole or not at all."""
    fd, new = tempfile.mkstemp(prefix='.', suffix='.part', dir=folder)
    try:
        with open(fd, 'wb') as f: fill(f); f.flush(); os.fsync(fd)
        os.chmod(new, 0o644); return place(new, folder, name)
    except BaseException: os.unlink(new); raise
def folder(name): d = f'{home()}/{name}'; os.makedirs(d, exist_ok=True); return inside(d, 'folder')
def each(p, files, one):
    """Does it for each file, four at a time, and goes on after one that does not work. (how many, what to say of the others)"""
    from concurrent.futures import ThreadPoolExecutor
    def do(f):
        try: p.made(one(f)); return None
        except No as e: return str(e)
        except OSError as e: return 'The disk is full' if e.errno == 28 else f'{os.path.basename(f)} could not be read or written'
    with ThreadPoolExecutor(4) as pool: bad = list(filter(None, pool.map(do, files)))
    if len(bad) == len(files): raise No(bad[0] if bad else 'There are no files')
    return len(files) - len(bad), f'. {some(len(bad), "file")} did not work: {bad[0]}' if bad else ''

def a_file_copy(p, files, to):
    def one(f):
        def fill(o):
            with open(f, 'rb') as i: shutil.copyfileobj(i, o, 1 << 20)
        n = fresh(to, os.path.basename(f), fill); shutil.copystat(f, n); return n
    n, bad = each(p, files, one); return f'copied {some(n, "file")} to {short(to)}{bad}'
def a_file_trash(p, file): p.trashed(trash(file)); return f'moved {os.path.basename(file)} to the trash'

SMALL = '''x=$1; case $1 in *.[hH][eE][iI][cCfF]) heif-dec -q 95 -- "$1" /tmp/a.jpg >&2 && x=/tmp/a.jpg;; esac
exec ffmpeg -v error -nostdin -i "$x" -frames:v 1 -filter_complex "scale='if(gte(iw,ih),min(iw,$2),-2)':'if(gte(iw,ih),-2,min(ih,$2))',format=rgba,split[a][b];[a]drawbox=c=white@1:t=fill:replace=1[w];[w][b]overlay=format=auto" -map_metadata -1 -q:v 3 -f mjpeg pipe:1'''
def a_pictures_copy(p, files, side, name):
    """Smaller JPEG copies, the right way up, with a white ground where nothing is, and without what the camera noted, as that can be the place."""
    if not str(side).isdigit() or not 16 <= int(side) <= 20000: raise No('The longest side is a number, such as 1600')
    to = folder(f'Pictures/{p.name}')
    def one(f):
        s = os.stat(f); title = time.strftime('%Y-%m-%d %H.%M', time.localtime(taken(f, s.st_size, s.st_mtime) or s.st_mtime)) if name == 'date' else os.path.splitext(os.path.basename(f))[0]
        try: r = subprocess.run(['nice', *shut(['sh', '-c', SMALL, 'sh', f, str(int(side))], [f])], stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
        except subprocess.TimeoutExpired: r = None
        if not r or r.returncode or r.stdout[:2] != b'\xff\xd8': raise No(f'{os.path.basename(f)} cannot be read as a picture')
        return fresh(to, title + '.jpg', lambda o: o.write(r.stdout))
    n, bad = each(p, files, one); return f'made {n} small {"copy" if n == 1 else "copies"} in {short(to)}{bad}'
def a_picture_save(p, name):
    if p.picture[:8] != b'\x89PNG\r\n\x1a\n': raise No('There is no picture to save')
    n = fresh(folder('Pictures'), clean(name) + '.png', lambda o: o.write(p.picture)); p.made(n); return f'saved {short(n)}'
def a_table_save(p, rows, name):
    names = list(dict.fromkeys(k for r in rows for k in r if k not in ('process', 'file')))
    if not names: raise No('The table is empty')
    def words(k, v):
        if k in p.times and type(v) in (int, float): return time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(v))
        return "'" + v if type(v) is str and v[:1] in tuple('=+-@\t\r') else '' if v is None else v        # or a spreadsheet would work it out as a formula
    def fill(o): import io; t = io.StringIO(); w = csv.writer(t); w.writerow([words('', n) for n in names]); w.writerows([words(k, r.get(k)) for k in names] for r in rows); o.write(t.getvalue().encode('utf-8', 'replace'))
    n = fresh(folder('Documents'), clean(name) + '.csv', fill); p.made(n); return f'saved {short(n)}'


# ---- the trash, and back

def bins(path):
    """The trash of the home folder, and that of the disk a file is on."""
    top = path
    while not os.path.ismount(top): top = os.path.dirname(top)
    yield os.path.join(os.environ.get('XDG_DATA_HOME') or os.path.expanduser('~/.local/share'), 'Trash'), '/'
    for t in f'.Trash-{os.getuid()}', f'.Trash/{os.getuid()}': yield os.path.join(top, t), top
def trash(*files):
    """Into the trash. Gives where each is there now, [path, file, note], the note last: without it nobody can bring it back."""
    run('gio', 'trash', '--', *files, wait=60); out = []
    for path in files:
        l = [(os.stat(i).st_mtime, i) for b, top in bins(path) for i in glob.glob(glob.escape(b) + '/info/*.trashinfo') if os.path.join(top, urllib.parse.unquote((re.search(r'(?m)^Path=(.*)$', peek(i)) or ['', ''])[1])) == path]
        if l: i = max(l)[1]; out.append([path, f'{os.path.dirname(os.path.dirname(i))}/files/{os.path.basename(i)[:-10]}', i])
    return out
def untrash(gone):
    """Back to where they were. If something new is there now, beside it."""
    n = 0
    for path, file, note in gone:
        try: os.makedirs(os.path.dirname(path), exist_ok=True); place(file, *os.path.split(path)); n += 1; os.unlink(note)
        except OSError: pass
    if not n: raise No('It could not be put back') if any(os.path.exists(g[1]) for g in gone) else Over('It is not in the trash any more')
    return n


# ---- the question, in our words with the real arguments, never the button's: (what the piece wants, what exactly)
def names(files): return [short(f) for f in files[:11]] + ([f'and {len(files) - 11:,} more'] if len(files) > 11 else [])
QUESTIONS = {
    'web.open': lambda p, a: ('wants to open a page', [a['link']]),
    'program.end': lambda p, a: (f'wants to close {p.names.get(a["process"], "a program")}', []),
    'service.restart': lambda p, a: (f'wants to restart the service {a["name"]}', []),
    'file.copy': lambda p, a: (f'wants to copy {some(len(a["files"]), "file")} to {short(a["to"])}', names(a['files'])),
    'file.trash': lambda p, a: (f'wants to move {os.path.basename(a["file"])} to the trash', [short(a['file'])]),
    'pictures.copy': lambda p, a: (f'wants to write {len(a["files"])} small {"copy" if len(a["files"]) == 1 else "copies"} into Pictures/{p.name}', names(a['files'])),
    'picture.save': lambda p, a: (f'wants to save a picture as Pictures/{clean(a["name"])}.png', []),
    'table.save': lambda p, a: (f'wants to save a table as Documents/{clean(a["name"])}.csv', [some(len(a['rows']), 'row')]),
    'list.clear': lambda p, a: ('wants to empty a list', [flat(r.get('words')) for r in p.value(a['list'], [])[:12]]),
    'keep.remove': lambda p, a: ('wants to remove a row', [', '.join(flat(v) for k, v in a['row'].items() if k != 'when')])}

ALL = {re.sub('_', '.', k[2:]): f for k, f in globals().items() if k.startswith('a_')}
