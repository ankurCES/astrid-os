"""Every device of Astrid's that is not the phone, over its USB cable. They all speak the same few plain lines (docs/DEVICES.md), so a new kind needs nothing here.
A device calls its port ASTRID and something of its own, and only such ports are opened: nothing else on this Mac is touched."""
import glob, json, os, re, select, sys, termios, threading, time, zlib

import link

PORTS = ('/dev/cu.usbmodemASTRID*', '/dev/serial/by-id/*ASTRID*')
FOLDERS = ('Drives/', 'Memory/', 'Sound/', 'Words/', 'Photos/')
SHOT = re.compile(r'Pictures/((?:photo|video)-\d{9,11}\.(?:jpg|mp4))')  # what a camera in a device made. It comes over this cable only, never through GitHub


def ports(): return [] if os.environ.get('DECK_NO_USB') else sorted(p for g in PORTS for p in glob.glob(g))


class Wire:
    """One device's serial line."""
    def __init__(self, port):
        self.fd, self.left = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK), b''
        try: a = termios.tcgetattr(self.fd); a[0] = a[1] = a[3] = 0; a[2] |= termios.CLOCAL | termios.CREAD; termios.tcsetattr(self.fd, termios.TCSANOW, a); termios.tcflush(self.fd, termios.TCIOFLUSH)
        except termios.error as e: self.close(); raise OSError(str(e))
    def close(self): os.close(self.fd)
    def more(self, end):
        if not select.select([self.fd], [], [], max(end - time.time(), 0))[0]: raise TimeoutError('no answer')
        b = os.read(self.fd, 65536)
        if not b: raise OSError('gone')
        self.left += b
    def line(self, wait=4):
        end = time.time() + wait
        while b'\n' not in self.left:
            if len(self.left) > 20000: raise OSError('not one of ours')
            self.more(end)
        l, self.left = self.left.split(b'\n', 1); return l.decode('utf-8', 'replace').strip()
    def take(self, n, wait=20):
        end = time.time() + wait
        while len(self.left) < n: self.more(end)
        b, self.left = self.left[:n], self.left[n:]; return b
    def ask(self, text): self.left = b''; os.write(self.fd, text.encode() + b'\n'); return self.line()

    def state(self):
        """What it is and what it sees now, or None when this is no device of Astrid's."""
        try: s = json.loads(self.ask('astrid?'))
        except ValueError: return None
        return s if isinstance(s, dict) and s.get('astrid') == 1 and re.fullmatch(r'[\w-]{1,20}', str(s.get('id', ''))) else None
    def files(self):
        l, out = self.ask('list'), {}
        while l != 'end':
            m = re.fullmatch(r'file (\d+) (.+)', l)
            if m and (link.wanted(m[2]) and m[2].startswith(FOLDERS) or SHOT.fullmatch(m[2])): out[m[2]] = int(m[1])
            l = self.line()
        return out
    def get(self, name, at):
        """One piece of a file, from `at` on: 64 KB at most, empty at its end."""
        m = re.fullmatch(r'data (\d{1,6})', self.ask(f'get {at} {name}'))
        if not m: raise OSError('no such file')
        b = self.take(int(m[1])); s = self.line()
        if s != f'sum {zlib.crc32(b):08x}': raise OSError('damaged on the way')
        return b


def sync(wire, who, say=lambda *_: None):
    """Fetches what is new since last time; files only ever grow. True when that changed anything here. `gear` in settings.json remembers how much of each file is already here."""
    had = link.settings().get('gear', {}).get(who, {}); there = wire.files(); shots = {n: there.pop(n) for n in list(there) if SHOT.fullmatch(n)}; new = False; now = {n: s for n, s in had.items() if n in there}
    todo = [(n, size, had.get(n, 0) if had.get(n, 0) <= size and (link.DATA / n).exists() else 0) for n, size in there.items()]
    for n, size, at in todo:
        got = b''
        while at + len(got) < size:
            say(f'Copying {n.split("/")[-1]}'); b = wire.get(n, at + len(got))
            if not b: break
            got += b
        end = at + len(got)
        if got: new = link.keep(n, got) or new; now[n] = end
        if wire.ask(f'got {end} {n}') == 'gone': now.pop(n, None)  # it was short of space and let go of what is safe here
        if now != had: had = dict(now); link.settings(gear={**link.settings().get('gear', {}), who: had})
    for n, size in sorted(shots.items(), reverse=True):  # the newest first
        p = link.PHOTOS / SHOT.fullmatch(n)[1]; part = p.with_name(p.name + '.part'); at = part.stat().st_size if part.exists() else 0
        if p.exists() or not size: continue
        with part.open('ab') as f:
            while at < size:
                say(f'Copying {p.name}, {at * 100 // size}%'); b = wire.get(n, at)
                if not b: break
                f.write(b); at += len(b)
        if at == size: part.replace(p); new = True
        elif at > size: part.unlink()  # another file than the one begun
    return new


def words(s):
    """One line on what a device is doing."""
    n = lambda k, one, more: [f'{s[k]} {one if s[k] == 1 else more}'] if isinstance(s.get(k), int) and s[k] else []
    if s.get('alert'): return str(s['alert'])
    if isinstance(s.get('driving'), int): return ('Driving, ' if s.get('fix') else 'Waiting for satellites, ') + f"{s['driving']} found" + (f", {s['miles']:.1f} miles" if isinstance(s.get('miles'), (int, float)) else '')
    return ', '.join(n('networks', 'network', 'networks') + n('bluetooth', 'Bluetooth device', 'Bluetooth devices') + n('mesh', 'mesh node', 'mesh nodes') + n('satellites', 'satellite', 'satellites')) or 'Listening'


class Gear(threading.Thread):
    """Watches for devices. `told(list)` hears who is there and what they see, `fresh()` that there is something new to show."""
    def __init__(self, told, fresh): super().__init__(daemon=True); self.told, self.fresh, self.on, self.last = told, fresh, {}, None
    def run(self):
        while True:
            try: self.look()
            except Exception as e: print(f'Devices: {type(e).__name__} {e}', file=sys.stderr)  # one odd device must not end the watch
            time.sleep(2)
    def look(self):
        here = ports()
        for p in [p for p in self.on if p not in here]: self.on.pop(p)['wire'].close()
        for p in here:
            d = self.on.get(p)
            try:
                if d is None: d = self.on[p] = dict(wire=Wire(p), at=0, state=None, note='', odd=0)
                if d['odd'] > 3: continue  # calls itself Astrid but does not speak like it
                s = d['wire'].state()
                if s is None: d['odd'] += 1; continue
                d['state'], d['odd'] = s, 0
                if time.time() > d['at'] + 60:
                    d['wire'].ask(f'clock {int(time.time())} {time.localtime().tm_gmtoff}'); self.say()
                    def note(t): d['note'] = t; self.say()
                    new = sync(d['wire'], f"{s.get('kind', 'device')}-{s['id']}", note); d['at'], d['note'] = time.time(), ''
                    if new: self.fresh()
            except (OSError, TimeoutError, KeyError) as e:
                if d: d['wire'].close(); self.on.pop(p, None)  # unplugged, or busy: a new start next time
        self.say()
    def say(self):
        now = [dict(name=str(d['state'].get('name', 'Device'))[:24], battery=d['state'].get('battery', -1) if isinstance(d['state'].get('battery'), int) else -1, text=(d['note'] or words(d['state']))[:80], alert=bool(d['state'].get('alert')), busy=bool(d['note'])) for d in self.on.values() if d['state']]
        if now != self.last: self.last = now; self.told(now)


if __name__ == '__main__' and sys.argv[1:] == ['now']:  # what is plugged in, right now
    for p in ports(): w = Wire(p); s = w.state(); print(s and s['name'], s and words(s)); w.close()
elif __name__ == '__main__':  # self-check with a made-up device on a pretend cable
    import pty, tempfile, tty
    from pathlib import Path
    home = Path(tempfile.mkdtemp()); link.HOME, link.DATA = home, home / 'data'; link.DATA.mkdir()
    disk = {'Drives/drive-a.csv': b'head\nrow one\n', 'Sound/sound-map.csv': b's\n' * 1 + b''.join(b'%d,1\n' % i for i in range(20000)), 'Memory/2026-12-26.jsonl': b'{"t":1}\n'}; asked, full, hurt = [], [False], [0]
    def device(fd):
        b = b''
        while True:
            try: b += os.read(fd, 4096)
            except OSError: return
            while b'\n' in b:
                l, b = b.split(b'\n', 1); l = l.decode(); asked.append(l); q = l.split(' ', 2)
                if l == 'astrid?': o = b'{"astrid":1,"kind":"test","name":"Bean","id":"01","battery":80,"networks":1,"mesh":2}\n'
                elif l == 'list': o = b''.join(b'file %d %s\n' % (len(v), k.encode()) for k, v in disk.items()) + b'file 9 ../evil.csv\nfile 9 Mesh/keys\nend\n'
                elif q[0] == 'get': v = disk[q[2]][int(q[1]):][:65536]; c = zlib.crc32(v) ^ hurt[0]; o = b'data %d\n' % len(v) + v + b'sum %08x\n' % c
                elif q[0] == 'got' and full[0] and len(disk.get(q[2], b'')) == int(q[1]): del disk[q[2]]; o = b'gone\n'
                else: o = b'kept\n'
                while o: o = o[os.write(fd, o[:900]):]
    a, z = pty.openpty(); tty.setraw(a); tty.setraw(z); threading.Thread(target=device, args=(a,), daemon=True).start(); w = Wire(os.ttyname(z)); s = w.state(); assert s['id'] == '01' and words(s) == '1 network, 2 mesh nodes'
    read = lambda n: (link.DATA / n).read_bytes(); before = dict(disk); assert sync(w, 'test-01') and all(read(n) == v for n, v in before.items()) and not (home / 'evil.csv').exists() and not sync(w, 'test-01')
    asked.clear(); disk['Drives/drive-a.csv'] += b'row two\n'; assert sync(w, 'test-01') and [q for q in asked if q.startswith('get')] == ['get 13 Drives/drive-a.csv'] and read('Drives/drive-a.csv') == b'head\nrow one\nrow two\n'  # only what is new travels
    link.keep('Memory/2026-12-26.jsonl', b'{"t":2}\n'); disk['Memory/2026-12-26.jsonl'] += b'{"t":3}\n'; sync(w, 'test-01'); assert read('Memory/2026-12-26.jsonl') == b'{"t":1}\n{"t":2}\n{"t":3}\n'  # the phone writes the same day's file
    full[0] = True; assert not sync(w, 'test-01') and not disk; full[0] = False; disk['Drives/drive-a.csv'] = b'head\nrow three and more\n'; assert sync(w, 'test-01') and read('Drives/drive-a.csv') == b'head\nrow one\nrow two\nrow three and more\n'  # begun again after it was let go
    link.PHOTOS = home / 'photos'; link.PHOTOS.mkdir(); disk['Pictures/photo-1798300000.jpg'] = pic = os.urandom(150000); (link.PHOTOS / 'photo-1798300000.jpg.part').write_bytes(pic[:70000]); asked.clear(); assert sync(w, 'test-01') and (link.PHOTOS / 'photo-1798300000.jpg').read_bytes() == pic and [q.split()[1] for q in asked if q.startswith('get') and 'photo' in q] == ['70000', '135536'] and not sync(w, 'test-01')  # goes on where it was cut off
    disk['Drives/drive-b.csv'] = b'x\n'; hurt[0] = 1
    try: sync(w, 'test-01'); raise SystemExit('a damaged file was taken')
    except OSError: assert not (link.DATA / 'Drives/drive-b.csv').exists()
    hurt[0] = 0; seen, fresh = [], []; ports = lambda: [os.ttyname(z)]; g = Gear(seen.append, lambda: fresh.append(1)); g.look(); assert fresh and seen[-1] == [dict(name='Bean', battery=80, text='1 network, 2 mesh nodes', alert=False, busy=False)]; ports = lambda: []; g.look(); assert seen[-1] == [] and not g.on
    print('gear: all good')
