#!/usr/bin/python3 -I
"""Between Firefox and the desktop: $XDG_RUNTIME_DIR/astrid/web.sock, one JSON object a line. Firefox starts it with our extension, and it ends with Firefox.

What it lets through to a page as a press or as writing has to come while Astrid holds that very window, so that the person sees whose hand it is. The engine knows that, and
whatever the person does ends the hold. A guard: any program that runs as this person can speak here, but none of them gets around the frame."""
import itertools, json, os, secrets, select, socket, struct, subprocess, sys, threading, time

PATH = f'{os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"}/astrid/web.sock'
WORDS = {'tabs': {}, 'open': {'url': str}, 'show': {'n': int}, 'look': {'tab?': int}, 'where': {'stamp': str}, 'click': {'n': int, 'stamp': str}, 'type': {'n': int, 'words': str, 'stamp': str}, 'at': {'x': int, 'y': int, 'scale': float}, 'keys': {'letter': str}, 'listen': {}}
SILENT, TAKEN, FIRST = 'Firefox does not answer', 'The person took over, or a question to them came up. Nothing was done', 'Astrid does not hold that window now. Nothing was done'

class No(Exception): """It is not going to happen, and why, for a person."""

def understood(line):
    def pairs(p):
        if len(dict(p)) != len(p): raise ValueError('a key twice')
        return dict(p)
    try: m = json.loads(line.decode(), object_pairs_hook=pairs); keys = WORDS[m['do']]
    except (ValueError, RecursionError, KeyError, TypeError): raise No('Not understood') from None
    if any(k not in keys and k + '?' not in keys for k in m if k != 'do') or any(type(m.get(k.rstrip('?'))) is not t and not (k.endswith('?') and k[:-1] not in m) for k, t in keys.items()): raise No('Not understood')
    return m

class Fox:
    """The extension, over Firefox's native messaging: a length of four bytes, then JSON."""
    def __init__(f): f.lock, f.ids, f.open, f.listen = threading.Lock(), itertools.count(1), {}, set()
    def send(f, m):
        b = json.dumps(m).encode()
        if len(b) > 1 << 20: raise No('That is too long')        # Firefox takes no more at once
        with f.lock: sys.stdout.buffer.write(struct.pack('@I', len(b)) + b); sys.stdout.buffer.flush()
    def ask(f, seconds=30, **m):
        i = next(f.ids); f.open[i] = box = [threading.Event(), None]; f.send({'id': i, **m})
        try:
            if not box[0].wait(seconds): raise No(SILENT)
        finally: del f.open[i]
        if 'error' in box[1]: raise No(box[1]['error'])
        return box[1]
    def heard(f):
        """Until Firefox ends."""
        i = sys.stdin.buffer
        while len(n := i.read(4)) == 4:
            m = json.loads(i.read(struct.unpack('@I', n)[0])); id = m.pop('id', None); box = f.open.get(id)
            if box: box[1] = m; box[0].set()
            elif id is None:        # and an answer that comes too late is for nobody
                for s in list(f.listen):
                    try: s.sendall(json.dumps(m).encode() + b'\n')
                    except OSError: f.listen.discard(s)
fox = Fox()

def ask(what): s = socket.socket(socket.AF_UNIX); s.settimeout(3); s.connect(os.environ.get('NIRI_SOCKET', '')); s.sendall(json.dumps(what).encode() + b'\n'); return s
marks = threading.Lock()
def window(n):
    """The engine's number of the window with this tab. Two can have the same title, and a page chooses its own, so for a moment ours has one that nobody can guess."""
    mark = secrets.token_hex(8) + ' '
    with marks:
        try:
            fox.ask(do='mark', n=n, words=mark); end = time.monotonic() + 2
            while time.monotonic() < end:
                with ask('Windows') as s: l = json.loads(s.makefile(encoding='utf-8').readline())['Ok']['Windows']
                if w := next((w for w in l if (w['title'] or '').startswith(mark)), None): return w['id']
                time.sleep(.02)
        finally: fox.ask(do='mark', n=n, words='')
    raise No('That window is not on the screen')
def tab(m):
    """A stamp names the tab first."""
    try: return int(m['stamp'].split('.')[0])
    except ValueError: raise No('Not understood') from None
class Hold:
    """Which window Astrid holds, as the engine says it."""
    def __init__(h): h.s, h.buf, h.id = ask('EventStream'), b'', None
    def look(h, seconds=0):
        """For so long, or until it changes."""
        end, was = time.monotonic() + seconds, h.id
        while select.select([h.s], [], [], max(0, end - time.monotonic()))[0]:
            b = h.s.recv(65536)
            if not b: return None
            *l, h.buf = (h.buf + b).split(b'\n')
            for e in map(json.loads, l): h.id = e['FieldChanged']['held'] if 'FieldChanged' in e else h.id
            if h.id != was: break
        return h.id
hand = threading.Lock()        # she has one
def press(m):
    with hand:
        i = window(tab(m)); h = Hold()
        with h.s:
            if h.look(.5) != i: raise No(FIRST)
            fox.ask(do='aim', n=m['n'], stamp=m['stamp'])
            if h.look(.35) != i: raise No(TAKEN)        # long enough to see where, and to stop it
            return fox.ask(**m)

def stay(done):
    """The engine gives the keys to a new window of the program that somebody just typed in (field/DESIGN.md, rule 5). This one is hers, so whoever had them gets them back at once."""
    try:
        with ask('EventStream') as s:
            s.settimeout(20); old = was = None
            for e in map(json.loads, s.makefile(encoding='utf-8')):
                if done.is_set(): return
                if old is None and 'WindowsChanged' in e: l = e['WindowsChanged']['windows']; old = {w['id'] for w in l}; was = next((w['id'] for w in l if w['is_focused']), None)
                w = e.get('WindowOpenedOrChanged', {}).get('window', {}); i = w['id'] if w.get('is_focused') else e.get('WindowFocusChanged', {}).get('id')
                if old and was and i and i not in old: ask({'Action': {'FocusWindow': {'id': was}}}).close()        # Firefox may call for it once more
    except OSError: pass
def fresh(m):
    """A new window for her, best while the person pauses for a second. Whoever does not is not waited for longer than 10."""
    with ask('Windows') as s: l = json.loads(s.makefile(encoding='utf-8').readline())['Ok']['Windows']
    if any(w['is_focused'] and (w['app_id'] or '').lower().endswith('firefox') for w in l):
        p = subprocess.Popen(['swayidle', '-C', '/dev/null', 'timeout', '1', 'echo'], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL); select.select([p.stdout], [], [], 10); p.kill(); p.communicate()
    done = threading.Event(); threading.Thread(target=stay, args=(done,), daemon=True).start()
    try: return fox.ask(**m, fresh=True)
    finally: done.set()

def answer(m):
    if m['do'] in ('click', 'type'): return press(m)
    if m['do'] == 'where': return {'window': window(tab(m))}
    r = fox.ask(**m)
    if 'fresh' in r: return fresh(m)
    if m['do'] == 'show': ask({'Action': {'FocusWindow': {'id': window(m['n'])}}}).close(); return {'ok': True}        # Firefox may not bring its own windows to the front
    return r

def client(s):
    with s, s.makefile('rb') as f:
        try:
            while line := f.readline((4 << 20) + 1):
                try:
                    if len(line) > 4 << 20: raise No('That is too long')
                    m = understood(line)
                    if m['do'] == 'listen': fox.listen.add(s); continue
                    r = answer(m)
                except No as e: r = {'error': str(e)}
                except (OSError, ValueError, LookupError, TypeError): r = {'error': 'The desktop does not answer'}
                s.sendall(json.dumps(r, ensure_ascii=False).encode('utf-8', 'replace') + b'\n')
                if len(line) > 4 << 20: return
        except OSError: pass
        finally: fox.listen.discard(s)

def serve():
    os.makedirs(os.path.dirname(PATH), 0o700, exist_ok=True)
    while True:        # a second Firefox, with other settings, waits until the first one has ended
        with socket.socket(socket.AF_UNIX) as s:
            try: s.connect(PATH); s.recv(1)
            except OSError: break
    s = socket.socket(socket.AF_UNIX); new = f'{PATH}.{os.getpid()}'; s.bind(new); os.chmod(new, 0o600); s.listen(16); os.rename(new, PATH)
    while True: threading.Thread(target=client, args=(s.accept()[0],), daemon=True).start()

if __name__ == '__main__':
    threading.Thread(target=serve, daemon=True).start()
    try: fox.heard()
    except (ValueError, OSError): pass
    os._exit(0)        # the socket file stays, and answers nobody
