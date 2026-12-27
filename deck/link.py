"""Gets what the phone has collected: over its USB cable when it is plugged in, otherwise from the private GitHub repository.
It only ever reads from both. Everything lands in one folder on this Mac that only you can open."""
import glob, io, json, os, re, select, subprocess, sys, tarfile, termios, threading, time
from pathlib import Path

HOME = Path(os.environ.get('DECK_HOME') or Path.home() / 'Library/Application Support/Astrid Deck')
FROM = [Path(p) for p in os.environ.get('DECK_FROM', '').split(':') if p]  # on a device that collects by itself (the CardputerZero): its own folder, and the one with what the others have collected
DATA, PHOTOS, CLONE, KNOWN = HOME / 'data', FROM[0] / 'Pictures' if FROM else HOME / 'photos', HOME / 'github', HOME / 'known_hosts'
WHAT = ('Drives', 'Memory', 'Sound', 'Photos', 'Words', 'maps/streets', 'Captures', 'Flares'); APART = ('Captures/', 'Flares/')  # apart: pages of their own (lens.py), nothing on the map changes with them
PACKED = getattr(sys, 'frozen', False)  # running as Astrid Deck.app, see build-app.sh: the tools are inside it, and nothing is built or kept there
AREA = HOME / 'area' if PACKED else Path(__file__).resolve().parent.parent / 'build/maps/area'  # where region.py puts a state or country
if PACKED: os.environ.setdefault('SSL_CERT_FILE', '/etc/ssl/cert.pem')  # the Python inside would look for its certificates where it was installed when the app was built
PORT = 'Pixel 3a bring-up'  # what the phone calls its network port


def wanted(name):
    """True for the files this app reads, and nothing that could land outside its folder."""
    return name.startswith(tuple(w + '/' for w in WHAT)) and '..' not in name and re.fullmatch(r'[\w./ -]+\.(csv|jsonl|map|json)', name) is not None


def join(old, new, name):
    """Lines the phone has dropped stay; lines that are new are added. Streets and summaries are simply replaced."""
    if name.endswith(('.map', '.json')) or not old: return new
    return b'\n'.join(dict.fromkeys(old.splitlines() + new.splitlines())) + b'\n'


LOCK = threading.RLock()  # the phone and other devices (gear.py) are read at the same time, and may bring lines for the same file


def keep(name, new):
    """Stores one file and says whether that changed anything."""
    with LOCK:
        p = DATA / name; old = p.read_bytes() if p.exists() else b''; both = join(old, new, name)
        if both == old: return False
        p.parent.mkdir(parents=True, exist_ok=True); t = p.with_name(p.name + '.new'); t.write_bytes(both); t.replace(p); return not name.startswith(APART)


def run(*cmd, **kw): return subprocess.run(cmd, capture_output=True, timeout=kw.pop('timeout', 60), **kw)


def plugged(): return bool(glob.glob('/dev/cu.usbmodemVELA*')) and not os.environ.get('DECK_NO_USB')  # ponytail: macOS names; on Linux look in /dev/serial/by-id


def address():
    """The phone's own address on the cable. It needs no setup on either side."""
    m = re.search(re.escape(PORT) + r'\nDevice: (\w+)', run('networksetup', '-listallhardwareports').stdout.decode())
    if not m: return None
    mine = re.findall(r'inet6 (fe80::[0-9a-f:]+)', run('ifconfig', m[1]).stdout.decode())
    seen = re.findall(r'from (fe80::[0-9a-f:]+)%', run('ping6', '-c', '2', '-i', '0.2', 'ff02::1%' + m[1]).stdout.decode())
    return next((f'{a}%{m[1]}' for a in seen if a not in mine), None)


def identity():
    """Asks the phone for its SSH identity over the cable's serial line, so that only the device on this cable is believed. It is a new one after every restart."""
    for port in sorted(glob.glob('/dev/cu.usbmodemVELA*'), reverse=True):
        try: fd = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        except OSError: continue
        try:
            a = termios.tcgetattr(fd); a[0] = a[1] = a[3] = 0; a[2] |= termios.CLOCAL | termios.CREAD; termios.tcsetattr(fd, termios.TCSANOW, a); termios.tcflush(fd, termios.TCIOFLUSH)
            os.write(fd, b'\ndropbearkey -y -f /run/ssh/hostkey | grep -E "^(ssh|ecdsa)"\n'); got, end = b'', time.time() + 4
            while time.time() < end:
                if select.select([fd], [], [], 0.3)[0]: got += os.read(fd, 4096)
                m = re.search(rb'^((?:ssh|ecdsa)-[\w-]+ [A-Za-z0-9+/=]{40,})[ \r\n]', got, re.M)
                if m: KNOWN.write_bytes(b'astrid-phone ' + m[1] + b'\n'); return True
        except OSError: pass
        finally: os.close(fd)
    return False


def ssh(at, cmd, **kw):
    return run('ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=5', '-o', 'ServerAliveInterval=3', '-o', 'ServerAliveCountMax=2', '-o', 'StrictHostKeyChecking=yes', '-o', 'HostKeyAlias=astrid-phone', '-o', f'UserKnownHostsFile="{KNOWN}"', '-o', 'GlobalKnownHostsFile=/dev/null', 'root@' + at, cmd, **kw)


def unpack(blob):
    try:
        with tarfile.open(fileobj=io.BytesIO(blob)) as t:
            for m in t:
                if m.isfile() and m.size < 200_000_000: yield m.name, t.extractfile(m).read()
    except tarfile.TarError: pass  # cut off on the way: what came before it is whole


def from_phone(say=lambda *_: None):
    """Everything over the cable. Returns (worked, something is new)."""
    at = address()
    if not at: return False, False
    if not KNOWN.exists() or ssh(at, 'true').returncode:
        if not identity() or ssh(at, 'true').returncode: return False, False
    say('Reading the phone'); r = ssh(at, 'cd /var/vault && tar cf - $(ls -d ' + ' '.join(WHAT) + ' 2>/dev/null)')
    if r.returncode: return False, False
    new = [keep(n, b) for n, b in unpack(r.stdout) if wanted(n)]
    repo = ssh(at, 'cat /var/vault/Backup/repo /etc/vela/backup-repo 2>/dev/null | head -1').stdout.decode().strip()
    if re.fullmatch(r'[\w.-]+/[\w.-]+', repo): settings(repo=repo)
    here = {p.stem for p in PHOTOS.glob('*.png')}; there = [n for n in ssh(at, 'cd /var/vault/Pictures && ls').stdout.decode().split('\n') if re.fullmatch(r'\w+-\d+\.bmp', n) and n[:-4] not in here]
    from PyQt6.QtGui import QImage
    for _ in range(len(there) // 4 + 8):  # the phone's USB port sometimes stops for some seconds under load, so in small helpings, and again what did not arrive
        if not there or not plugged(): break
        say(f'Copying photos, {len(there)} to go')
        for n, b in unpack(ssh(at, 'cd /var/vault/Pictures && tar cf - ' + ' '.join(there[:4])).stdout):
            if n in there: there.remove(n); new.append(QImage.fromData(b).save(str(PHOTOS / (n[:-4] + '.png'))))
    return True, any(new)


def from_github(say=lambda *_: None):
    repo = settings().get('repo')
    if not repo: return False, False
    say('Asking GitHub'); env = dict(os.environ, GIT_TERMINAL_PROMPT='0')
    if (CLONE / '.git').exists(): r = run('git', '-C', str(CLONE), 'pull', '-q', '--ff-only', env=env, timeout=120)
    else: r = run('git', 'clone', '-q', f'https://github.com/{repo}.git', str(CLONE), env=env, timeout=300)
    if r.returncode: return False, False
    new = [keep(n, p.read_bytes()) for p in CLONE.rglob('*') if p.is_file() and not p.is_symlink() and wanted(n := p.relative_to(CLONE).as_posix())]
    for ref in run('git', '-C', str(CLONE), 'for-each-ref', '--format=%(refname)', 'refs/remotes/origin').stdout.decode().split():  # other devices have branches of their own; the phone's is the one checked out above
        if ref.rsplit('/', 1)[1] not in ('HEAD', 'main'): new += [keep(n, b) for n, b in unpack(run('git', '-C', str(CLONE), 'archive', ref).stdout) if wanted(n)]
    return True, any(new)


SEEN = {}
def from_here():
    """What this device and, through its own sync, the others have collected. Only files that changed since last time are read."""
    new = []
    for top in [FROM[0], *(d for f in FROM[1:] if f.is_dir() for d in sorted(f.iterdir()) if d.is_dir())]:
        for p in (p for w in WHAT for p in (top / w).glob('*')):
            if wanted(n := p.relative_to(top).as_posix()) and p.is_file() and not p.is_symlink() and SEEN.get(p) != (at := (p.stat().st_size, p.stat().st_mtime_ns)): new.append(keep(n, p.read_bytes())); SEEN[p] = at
    return any(new)


def settings(**new):
    with LOCK:
        p = HOME / 'settings.json'
        try: s = json.loads(p.read_text())
        except (OSError, ValueError): s = {}
        if new and {**s, **new} != s: s.update(new); p.write_text(json.dumps(s, indent=1))
        return s


class Link(threading.Thread):
    """Watches for the phone. `told(way, text)` hears what is going on, `fresh()` that there is something new to show."""
    def __init__(self, told, fresh):
        super().__init__(daemon=True); self.told, self.fresh, self.poke = told, fresh, threading.Event()
        for d in (HOME, DATA) if FROM else (HOME, DATA, PHOTOS): d.mkdir(parents=True, exist_ok=True); d.chmod(0o700)

    def run(self):
        while FROM:  # nothing to fetch: it is all on this card
            try: new = from_here(); self.told('git', time.strftime('Up to date at %-I:%M %p')); new and self.fresh()
            except OSError as e: self.told('off', f'Not updated: {type(e).__name__}')
            p = FROM[0] / 'Photos/photos.csv'; at = lambda: p.exists() and p.stat().st_mtime_ns; was, end = at(), time.time() + 900
            while time.time() < end and at() == was and not self.poke.wait(4): pass  # a new picture is there at once, the rest every quarter of an hour
            self.poke.clear()
        was, usb_at, git_at = None, 0, 0
        while True:
            now, usb, asked = time.time(), plugged(), self.poke.is_set(); self.poke.clear()
            try:
                if usb and (was is not True or asked or now > usb_at + 60):
                    ok, new = from_phone(lambda s: self.told('usb', s)); usb_at = time.time()
                    if ok: self.told('usb', 'On USB, up to date'); git_at = usb_at
                    else: self.told('usb', 'On USB. If the phone is locked, unlock it once'); usb_at -= 50; usb = None
                    if new: self.fresh()
                elif not usb and (was is not False or asked or now > git_at + 600):
                    ok, new = from_github(lambda s: self.told('git', s)); git_at = time.time()
                    self.told('git', time.strftime('From GitHub at %-I:%M %p') if ok else 'GitHub could not be reached' if settings().get('repo') else 'Plug the phone in once, so this app learns where its backup is')
                    if new: self.fresh()
            except (OSError, subprocess.SubprocessError, tarfile.TarError) as e: self.told('off', f'Not updated: {type(e).__name__}'); usb_at = git_at = time.time() - 40
            was = usb; self.poke.wait(3)


if __name__ == '__main__' and sys.argv[1:]:  # one command on the phone, over the cable: python3 deck/link.py 'uptime'
    HOME.mkdir(parents=True, exist_ok=True); at = address()
    if not at or not identity(): sys.exit('The phone does not answer. Connect it by USB, unlock it, and quit the desktop app if it is copying.')
    r = ssh(at, ' '.join(sys.argv[1:])); sys.stdout.buffer.write(r.stdout); sys.stderr.buffer.write(r.stderr); sys.exit(r.returncode)
if __name__ == '__main__':  # self-check, then one real pass
    assert wanted('Drives/drive-2026.csv') and wanted('maps/streets/830_-1763.map') and not any(map(wanted, ('../x.csv', 'Drives/../../x.csv', 'Mesh/keys', 'Drives/x.sh', '/etc/x.csv')))
    assert join(b'h\na\nb\n', b'h\nb\nc\n', 'x.csv') == b'h\na\nb\nc\n' and join(b'old', b'new', 'x.map') == b'new' and join(b'', b'h\n', 'x.csv') == b'h\n'
    import tempfile
    top = Path(tempfile.mkdtemp()); old = DATA; DATA = top / 'data'; FROM = [top / 'own', top / 'others']  # a device that reads its own card
    for n, b in (('own/Drives/a.csv', b'h\n1\n'), ('own/Pictures/p.csv', b'x'), ('others/main/Drives/a.csv', b'h\n2\n'), ('others/main/maps/streets/1_2.map', b'm')): (top / n).parent.mkdir(parents=True, exist_ok=True); (top / n).write_bytes(b)
    assert from_here() and not from_here() and (DATA / 'Drives/a.csv').read_bytes() == b'h\n1\n2\n' and (DATA / 'maps/streets/1_2.map').exists() and not (DATA / 'Pictures').exists(); (top / 'own/Drives/a.csv').write_bytes(b'h\n1\n3\n'); assert from_here() and b'3' in (DATA / 'Drives/a.csv').read_bytes(); DATA, FROM = old, []
    Link(print, print); t = time.time(); print('usb', plugged(), from_phone(print), round(time.time() - t, 1), 's'); t = time.time(); print('github', from_github(print), round(time.time() - t, 1), 's')
