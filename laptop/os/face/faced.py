#!/usr/bin/python3 -I
"""Opens the lock for the face of the person this laptop belongs to. astrid-face.socket starts it, as a user of its own, and it ends when nobody asked for a minute.

It looks with the infrared camera that is built in, and with nothing else. That camera lights the room itself, in every second picture. Only the difference of two pictures in a row is looked at:
what our own light makes visible. A screen shines by itself, so it is the same in both and nothing is left of it. The color camera is never opened.

While it looks, the lock screen may watch (watch): it gets the face as 128 x 152 points of light, drawn as tiles (door/Head.qml), and never how alike somebody is. Any program of the person could ask for that too, as it could use the color camera.
It shows somebody only while a look goes on, and then the island says "Face unlock".

What opens the lock is always the password too. The face opens it only if all of this is so, or the password is asked for:
- the password was typed since the start of the computer, at most 12 hours ago, and Escape was not held since then
- no device waits to be let in, since that hangs on the password (root/rootd.py)
- fewer than 5 looks in a row ended with a face that is not known
It is never asked at the sign-in, for the disk, by sudo or for Super+Y: those belong to the password and to real keys.

A new face counts only after Super+Y, and after the screen was locked and opened with the password (root/rootd.py, face). To forget it needs nothing.
Of the person, rows of numbers are kept and never a picture, in a folder that only this service can read. It lies below /home: a face that was forgotten does not come back with an older state of the system.

Of a face that was not known, the picture and the time are kept there too, the last 100 (tried). That is how the person learns who tried, and it may be the person in bad light. They come out only after Super+Y, and go only after the password (root/rootd.py, tries).

What it does not protect:
- Whoever looks very much like the person, such as a twin, and somebody who holds the laptop in front of the person while they look at it.
- A very good print or mask made for infrared light. The checks in `seen` make that hard, not impossible. Whoever has to fear that leaves this off.
- The word "yes" goes to the lock screen, which is a program of the person. Programs of the person can already do everything the person can, except what needs Super+Y."""
import base64, contextlib, ctypes as C, fcntl, glob, json, os, pwd, re, select, signal, socket, struct, subprocess, sys, time, zlib

STORE, RUN, MODELS = '/home/.astrid-face', '/run/astrid-face', '/usr/share/astrid/face'
WAITS, HELD = '/run/astrid-root/waits', '/run/astrid-out.held'        # somebody waits for the password (root/rootd.py); touched at each held Escape (root/out)
LONG, NOES, IDLE = 12 * 3600, 5, 60        # seconds since the password; faces not known in a row; seconds
LOOK, LEARN, WAIT = 5, 40, 400        # seconds at most: to look, to learn, and for a new face to count (root/rootd.py waits 300)
W, H = 640, 360
SAME, KIN = .72, .45        # how alike two rows of numbers must be (1: the same picture) to open, and to belong to one person while learning
LIGHT, FAR = 12, 30         # the least that our light makes of a face (of 255), and the least distance between the eyes, in points
# Measured with the camera of the first laptop and one person: looking at the screen .83 to .94, also with other glasses and in the dark, turned away .47 to .85. Our light makes 94 to 154 of a face.
# The eyes are 33 to 48 points apart for one who sits as usual or leans back. A photo on a phone: no face in any of 56 looks. The camera sends empty pictures for its first 1 to 2 seconds, so a look takes 2 to 3.
# Not measured yet: a printed photo, and another person. Paper throws our light back, so a print is the weaker side.
GOOD, WRONG = 3, 8          # so many pairs in a row open it; so many good looks at another face are a no
PASSWORD = 'Type your password'
TRIES = 100                 # faces that were not known, kept for each person. The oldest goes first

def text(path):
    try:
        with open(path) as f: return f.read().strip()
    except OSError: return ''
def put(path, o, mode):
    with open(path + '.new', 'w') as f: os.fchmod(f.fileno(), mode); json.dump(o, f); f.flush(); os.fsync(f.fileno())
    os.rename(path + '.new', path)
def read(path):
    try:
        with open(path) as f: return json.load(f)
    except (OSError, ValueError): return {}
def held():
    try: return os.stat(HELD).st_mtime_ns
    except OSError: return 0
def now(): return time.clock_gettime(time.CLOCK_BOOTTIME)        # goes on while it sleeps, and nobody can set it


# ---- the camera

HELLO = bytes.fromhex('dc953f0f32264e4c92c9a04782f43bc8')        # the controls that Microsoft names for cameras that open a lock
def unit(raw, interface):
    """The number of the part that switches the light, from what the camera says of itself."""
    i, at = 0, None
    while i + 2 <= len(raw) and raw[i] >= 2:
        d = raw[i:i + raw[i]]; i += raw[i]
        if d[1] == 4: at = d[2]
        elif at == interface and d[1] == 0x24 and d[2] == 6 and d[4:20] == HELLO and d[23 + d[21]] & 1 << 5: return d[3]

class Eye:
    """The infrared camera of this laptop. One on a cable does not count, whatever it says it is: the computer's own firmware knows which are built in."""
    def __init__(self, root=''):
        for v in sorted(glob.glob(root + '/sys/class/video4linux/video*')):
            part = os.path.realpath(v + '/device'); usb = os.path.dirname(part)
            if text(v + '/index') != '0' or text(usb + '/removable') != 'fixed': continue
            try:
                with open(usb + '/descriptors', 'rb') as f: self.unit = unit(f.read(), int(text(part + '/bInterfaceNumber'), 16))
            except (OSError, ValueError): continue
            if self.unit: self.node = f'{root}/dev/{os.path.basename(v)}'; return
        raise OSError('There is no infrared camera')
    def ask(self, what, data):
        b = C.create_string_buffer(bytes(data), len(data)); fcntl.ioctl(self.fd, 0xc0107521, struct.pack('BBBxHxxQ', self.unit, 6, what, len(data), C.addressof(b))); return bytearray(b.raw)
    def light(self):
        """Our light in every second picture. Without it nothing is looked at."""
        size = struct.unpack('<H', self.ask(0x85, bytes(2)))[0]; can, is_ = self.ask(0x83, bytes(size)), self.ask(0x81, bytes(size))
        at = next((1 + 8 * i for i in range(can[0]) if 9 + 8 * i <= size and can[2 + 8 * i] & 2), None)
        if at is None: raise OSError('The camera cannot light every second picture')
        at = next(1 + 8 * i for i in range(is_[0]) if is_[1 + 8 * i] == can[at])
        if is_[at + 1] != 2: is_[at + 1:at + 8] = bytes([2, 0, 0, 0, 0, 0, 0]); self.ask(1, is_)
    def __enter__(self):
        self.fd = os.open(self.node, os.O_RDWR | os.O_CLOEXEC | os.O_NONBLOCK); self.p = None
        try: self.light(); self.p = subprocess.Popen(['/usr/bin/v4l2-ctl', '-d', self.node, f'--set-fmt-video=width={W},height={H},pixelformat=GREY', '--stream-mmap=3', '--stream-to=-'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
        except BaseException: self.__exit__(); raise
        return self
    def __exit__(self, *_):
        if self.p: self.p.kill(); self.p.stdout.close(); self.p.wait()
        os.close(self.fd)
    def frames(self, seconds, gone=lambda: False):
        """Pictures, until the time is over, nobody waits for the answer any more or the camera stops."""
        end, got = time.monotonic() + seconds, b''
        while (left := end - time.monotonic()) > 0 and not gone():
            if not select.select([self.p.stdout], [], [], min(left, .2))[0]: continue
            if not (more := os.read(self.p.stdout.fileno(), W * H - len(got))): raise OSError('The camera stopped')
            got += more
            if len(got) == W * H: yield np.frombuffer(got, np.uint8).reshape(H, W).astype(np.float32); got = b''


# ---- the two networks. ONNX Runtime is used through its own C interface: its package for Python would bring ten others along

class Net:
    def __init__(self, path, outs):
        lib = C.CDLL('libonnxruntime.so.1'); lib.OrtGetApiBase.restype = C.POINTER(C.c_void_p * 2)
        self.table = (C.c_void_p * 100).from_address(C.CFUNCTYPE(C.c_void_p, C.c_uint32)(lib.OrtGetApiBase().contents[0])(1)); self.env, o, self.s, self.cpu = (C.c_void_p() for _ in range(4))
        self.call(3, 3, b'face', C.byref(self.env)); self.call(10, C.byref(o)); self.call(24, o, 1); self.call(7, self.env, path.encode(), o, C.byref(self.s)); self.call(69, 0, 0, C.byref(self.cpu))
        who = C.c_void_p(); self.call(78, C.byref(who)); name = C.c_char_p(); self.call(36, self.s, C.c_size_t(0), who, C.byref(name)); self.takes, self.outs = name.value, outs
    def call(self, n, *a):        # the places in the table never change: new ones come at its end
        bad = C.CFUNCTYPE(C.c_void_p, *[C.c_void_p if not isinstance(x, (int, C.c_size_t)) else type(x) if isinstance(x, C.c_size_t) else C.c_int for x in a])(self.table[n])(*a)
        if bad: raise OSError(C.CFUNCTYPE(C.c_char_p, C.c_void_p)(self.table[2])(bad).decode(errors='replace')[:300])
    def __call__(self, x):
        x = np.ascontiguousarray(x, np.float32); t = C.c_void_p(); shape = (C.c_int64 * x.ndim)(*x.shape); n = len(self.outs); out = (C.c_void_p * n)(); data, count = C.c_void_p(), C.c_size_t()
        self.call(49, self.cpu, C.c_void_p(x.ctypes.data), C.c_size_t(x.nbytes), shape, C.c_size_t(x.ndim), 1, C.byref(t))
        self.call(9, self.s, None, (C.c_char_p * 1)(self.takes), C.byref(t), C.c_size_t(1), (C.c_char_p * n)(*self.outs), C.c_size_t(n), out); got = []
        for v in out:
            info = C.c_void_p(); self.call(65, C.c_void_p(v), C.byref(info)); self.call(64, info, C.byref(count)); self.call(51, C.c_void_p(v), C.byref(data)); got.append(np.ctypeslib.as_array(C.cast(data, C.POINTER(C.c_float)), (count.value,)).copy())
            C.CFUNCTYPE(None, C.c_void_p)(self.table[99])(info); C.CFUNCTYPE(None, C.c_void_p)(self.table[96])(v)
        C.CFUNCTYPE(None, C.c_void_p)(self.table[96])(t); return got

PLACES = [(38.2946, 51.6963), (73.5318, 51.5014), (56.0252, 71.7366), (41.5493, 92.3655), (70.7299, 92.2041)]        # where eyes, nose and corners of the mouth stand in the 112x112 points that the second network has learned from
class Sight:
    """Where a face is (YuNet), and the 128 numbers that stand for whose it is (SFace)."""
    def __init__(self): self.finds = Net(MODELS + '/face_detection_yunet_2023mar.onnx', [f'{k}_{s}'.encode() for k in ('cls', 'obj', 'bbox', 'kps') for s in (8, 16, 32)]); self.knows = Net(MODELS + '/face_recognition_sface_2021dec.onnx', [b'fc1'])
    def faces(self, p):
        """All faces, the largest first: (x, y, width, height), five points."""
        x = np.zeros((1, 3, 640, 640), np.float32); x[0, :, :H, :W] = p; o = self.finds(x); l = []
        for i, s in enumerate((8, 16, 32)):
            n = 640 // s; score = np.sqrt(np.clip(o[i], 0, 1) * np.clip(o[3 + i], 0, 1)); at = np.flatnonzero(score > .8); c = np.stack([at % n, at // n], 1); b, k = o[6 + i].reshape(-1, 4)[at], o[9 + i].reshape(-1, 5, 2)[at]
            size = np.exp(b[:, 2:]) * s; l += [*zip(score[at], np.hstack([(c + b[:, :2]) * s - size / 2, size]), (k + c[:, None]) * s)]
        kept = []
        for _, b, k in sorted(l, key=lambda f: -f[0]):
            if all(np.abs(b[:2] + b[2:] / 2 - a[:2] - a[2:] / 2).max() > max(a[2], b[2]) / 2 for a, _ in kept): kept.append((b, k))
        return sorted(kept, key=lambda f: -f[0][2] * f[0][3])
    def numbers(self, p, points):
        v = self.knows(np.broadcast_to(straight(p, points), (1, 3, 112, 112)))[0]; return v / np.linalg.norm(v)

def straight(p, points, n=112):
    """The face turned, moved and sized so that its five points come as near as they can to where they belong."""
    a, b = np.asarray(points, float), np.asarray(PLACES) * n / 112; ma, mb = a.mean(0), b.mean(0); u, s, vt = np.linalg.svd((b - mb).T @ (a - ma)); d = np.array([1, np.sign(np.linalg.det(u @ vt))]); r = u * d @ vt
    size = (s * d).sum() / ((a - ma) ** 2).sum(); y, x = np.mgrid[:n, :n]; q = (np.stack([x, y], -1) - mb) @ r / size + ma; h, w = p.shape
    x, y = np.clip(q[..., 0], 0, w - 1.001), np.clip(q[..., 1], 0, h - 1.001); i, j = x.astype(int), y.astype(int); x, y = x - i, y - j
    return p[j, i] * (1 - x) * (1 - y) + p[j, i + 1] * x * (1 - y) + p[j + 1, i] * (1 - x) * y + p[j + 1, i + 1] * x * y


# ---- what is to be seen

def seen(sight, a, b, show=lambda p, k: None):
    """What two pictures in a row show: (numbers, turn, tilt) of a face that our light falls on and that looks this way, or what is wrong, in words for the person ("" where there is nothing to say). show gets each picture with a face in it."""
    lit, dark = (a, b) if a.mean() > b.mean() else (b, a); only = np.clip(lit - dark, 0, 255); top = np.percentile(only, 99)
    if top < LIGHT: return ''        # our light meets nothing. A screen ends here
    p = np.clip(only * (230 / max(top, 40)), 0, 255); l = sight.faces(p)
    if not l: return ''
    box, k = l[0]; eyes = k[1] - k[0]; wide = float(np.hypot(*eyes)); show(p, k)
    if wide < FAR: return 'Come a little closer'
    if len(l) > 1 and l[1][0][2] > .7 * box[2]: return 'There are two faces'
    x, y, w, h = (int(v) for v in box); skin = only[max(0, y):y + h, max(0, x):x + w]
    if not skin.size or np.median(skin) < LIGHT: return 'Come a little closer'
    if (lit[max(0, y):y + h, max(0, x):x + w] > 250).mean() > .2: return 'Move back a little'
    along, down = eyes / wide, np.array([-eyes[1], eyes[0]]) / wide; nose = k[2] - (k[0] + k[1]) / 2; mouth = (k[3] + k[4]) / 2 - (k[0] + k[1]) / 2
    turn, tilt = float(nose @ along) / wide, float(nose @ down) / max(1., float(mouth @ down))        # 0 and about .55: straight ahead
    if abs(turn) > .35 or not .3 < tilt < .8: return 'Look at the screen'
    return sight.numbers(p, k), turn, tilt

def pairs(frames):
    """Two pictures in a row, each picture once: one with our light and one without."""
    it = iter(frames); next(it, None)        # the first one may be half dark
    for a in it:
        if (b := next(it, None)) is None: return
        yield a, b

TILES = 128, 152
def png(l, thick=True):
    """Points of light as a picture: white, as thick as the light is strong. Or plain: gray."""
    raw = b''.join(b'\0' + r.tobytes() for r in (np.stack([np.full_like(l, 255), l], 2) if thick else l)); part = lambda k, d: struct.pack('>I', len(d)) + k + d + struct.pack('>I', zlib.crc32(k + d))
    return b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>IIBBBBB', l.shape[1], l.shape[0], 8, 4 if thick else 0, 0, 0, 0)) + part(b'IDAT', zlib.compress(raw, 1)) + part(b'IEND', b'')
def small(p, k, was):
    """What the lock screen draws of a picture: (coarse points of light around the face, where eyes, nose and mouth are in them). was: the place it was cut out at before, so that it does not tremble."""
    a, b = k[0], k[1]; wide = max(20., float(np.hypot(*(b - a)))); here = np.array([(a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + .48 * wide, wide]); here = here if was is None or np.abs(here - was).max() > wide else was * .6 + here * .4
    (w, h), (x, y, e) = TILES, here; s = 4 * e / w; i, j = (np.arange(w * 2) + .5) / 2 - w / 2, (np.arange(h * 2) + .5) / 2 - h / 2; u, v = np.floor(x + i * s).astype(int), np.floor(y + j * s).astype(int)
    l = p[np.clip(v, 0, p.shape[0] - 1)][:, np.clip(u, 0, p.shape[1] - 1)] * ((v >= 0) & (v < p.shape[0]))[:, None] * ((u >= 0) & (u < p.shape[1])); l = l.reshape(h, 2, w, 2).mean((1, 3))
    # what makes a face this one is small: eyes, brows, beard, glasses, lines. So that stands out more than the light around it
    n = 6; c = np.pad(l, ((n + 1, n), (n + 1, n)), 'edge').cumsum(0).cumsum(1); q = 2 * n + 1; soft = (c[q:, q:] - c[:-q, q:] - c[q:, :-q] + c[:-q, :-q]) / q ** 2; l = np.clip(soft * .82 + (l - soft) * 2.1, 0, 255).astype(np.uint8)
    at = [round(float(n), 4) for q in (k[0], k[1], k[2], (k[3] + k[4]) / 2) for n in ((q[0] - x) / s / w + .5, (q[1] - y) / s / h + .5)]; return l, at, here

def alike(v, views): return float(np.sort(np.asarray(views) @ v)[-3:].mean())        # with the three nearest of what it has learned

def looks(sight, frames, views, show=lambda p, k: None):
    """'yes', 'no': somebody else, or '': nobody that could be told from others; and the last thing to say."""
    good = wrong = 0; say = ''; last = None
    for a, b in pairs(frames):
        s = seen(sight, a, b, show)
        if type(s) is str: good, say = 0, s or say; continue
        if last is not None and np.array_equal(last, s[0]): good = 0; continue        # no camera makes the same picture twice
        last = s[0]
        if alike(s[0], views) >= SAME: good, wrong = good + 1, 0
        else: good, wrong = 0, wrong + 1
        if good == GOOD: return 'yes', ''
        if wrong == WRONG: return 'no', ''
    return '', say

STEPS = [('Look at the screen', lambda t, d: abs(t) < .12), ('Turn your head a little to one side', lambda t, d: abs(t) > .14), ('And a little to the other', None), ('Now lift your chin a little', lambda t, d: True), ('Look at the screen once more', lambda t, d: abs(t) < .12)]
def learns(sight, frames, say):
    """Ten views of one face, or raises what is wrong."""
    views, n, had, side, told = [], 0, 0, 0, None
    def tell(w):
        nonlocal told
        if w and w != told: told = w; say(w)
    tell(STEPS[0][0])
    for a, b in pairs(frames):
        s = seen(sight, a, b)
        if type(s) is str: tell(s); continue
        v, turn, tilt = s; words, fits = STEPS[n]; tell(words)
        if not (turn * side < 0 and abs(turn) > .14 if fits is None else fits(turn, tilt)): continue
        if views and alike(v, views) < KIN: continue
        views.append(v); had += 1; side = turn if n == 1 else side
        if had == 2:
            n, had = n + 1, 0
            if n == len(STEPS): return views
            tell(STEPS[n][0])
    raise Wrong('The camera did not see your face well enough, so nothing was learned')


# ---- who asks, and the rules

class Wrong(Exception): pass

class Keeper:
    def __init__(self): self.sight = self.new = self.eyes = None; self.state = read(RUN + '/state.json')
    def face(self, uid): return read(f'{STORE}/{uid}.json').get('views')
    def saves(self):
        put(RUN + '/state.json', self.state, 0o600); put(RUN + '/ready', {f[:-5]: 1 for f in os.listdir(STORE) if re.fullmatch(r'\d+\.json', f)}, 0o644)        # who has a face here. Nobody: the lock screen does not ask
        put(RUN + '/tries', {u: {'all': len(l), 'new': sum(t > read(f'{STORE}/tries/{u}.json').get('seen', 0) for t in l), 'at': l[-1] // 1000} for u in self.triers() if (l := self.tries_of(u))}, 0o644)        # how many were not known, and when the last one was. Their faces only root can ask for
    def typed(self, uid): self.state[str(uid)] = {'at': now(), 'noes': 0, 'held': held()}; self.saves()
    def may(self, uid):
        """Why the password is needed now, or None."""
        s = self.state.get(str(uid))
        if not s or not 0 <= now() - s['at'] < LONG or s['held'] != held() or os.path.exists(WAITS): return PASSWORD
        if s['noes'] >= NOES: return 'That was not you five times. ' + PASSWORD
    def opens(self, c, seconds, f):
        """f(sight, pictures) while the camera runs. The file says so: bin/uses reads it, since nobody else can see who uses the camera."""
        global np
        try:
            with Eye() as eye:
                with open(RUN + '/looks', 'w'): pass
                import numpy as np        # the camera needs longer for its first picture
                self.sight = self.sight or Sight(); return f(self.sight, eye.frames(seconds, lambda: gone(c)))
        finally:
            with contextlib.suppress(OSError): os.remove(RUN + '/looks')
    def look(self, c, uid):
        if not (views := self.face(uid)): return {'face': 'no', 'why': ''}
        if why := self.may(uid): return {'face': 'no', 'why': why}
        last = None; show = self.shows(uid)
        def sees(p, k): nonlocal last; last = p, k; show(p, k)
        found, say = self.opens(c, LOOK, lambda sight, frames: looks(sight, frames, views, sees)); s = self.state[str(uid)]
        if found: self.tells(uid, {'is': found})        # in which color it ends. What opens the lock is the answer below
        if found == 'no': s['noes'] += 1; self.tried(uid, *last); self.saves()
        if found == 'yes': s['noes'] = 0; self.saves()
        print(f'uid={uid} look: {found or "nobody"}', file=sys.stderr, flush=True)
        return {'face': 'yes'} if found == 'yes' else {'face': 'no', 'why': self.may(uid) or 'Not sure that this is you. ' + PASSWORD if found == 'no' else say}
    def triers(self): return [u for u in (os.listdir(STORE + '/tries') if os.path.isdir(STORE + '/tries') else []) if u.isdigit()]
    def tries_of(self, uid): d = f'{STORE}/tries/{uid}'; return sorted(int(f[:-4]) for f in os.listdir(d) if re.fullmatch(r'\d+\.png', f)) if os.path.isdir(d) else []
    def tried(self, uid, p, k):
        """A face that was not known: as the camera saw it, and when. The only pictures that are kept here. No program of the person can read or change them, and root empties this only after the password (root/rootd.py)."""
        d = f'{STORE}/tries/{uid}'; x, y = (k[0] + k[1]) / 2; e = max(20., float(np.hypot(*(k[1] - k[0])))); l = p[max(0, int(y - 2.2 * e)):int(y + 3 * e), max(0, int(x - 2.1 * e)):int(x + 2.1 * e)].astype(np.uint8)
        try:
            os.makedirs(d, 0o700, exist_ok=True); at = max([int(time.time() * 1000), *(t + 1 for t in self.tries_of(uid)[-1:])])        # also when somebody set the clock back
            with open(f'{d}/{at}.new', 'wb') as f: os.fchmod(f.fileno(), 0o600); f.write(png(l, False)); f.flush(); os.fsync(f.fileno())
            os.rename(f'{d}/{at}.new', f'{d}/{at}.png')
            for t in self.tries_of(uid)[:-TRIES]: os.remove(f'{d}/{t}.png')
        except OSError as e: print(f'not written down: {e}', file=sys.stderr, flush=True)        # a full disk must not open or shut anything
    def tries(self, c, uid):
        l = self.tries_of(uid)
        for t in l[::-1]:
            with open(f'{STORE}/tries/{uid}/{t}.png', 'rb') as f: send(c, {'try': {'at': t // 1000, 'pic': 'data:image/png;base64,' + base64.b64encode(f.read()).decode()}})
        if l: put(f'{STORE}/tries/{uid}.json', {'seen': l[-1]}, 0o600)
        self.saves(); return {'ok': True}
    def empty(self, c, uid):
        for t in self.tries_of(uid): os.remove(f'{STORE}/tries/{uid}/{t}.png')
        self.saves(); return {'ok': True}
    def watch(self, c, uid):
        """The lock screen wants to see the next looks for this person. There is one that sees: the newest."""
        if self.eyes: self.eyes[0].close()
        self.eyes = c.dup(), uid; self.eyes[0].setblocking(False); return {'watch': True}
    def tells(self, uid, o):
        if not self.eyes or self.eyes[1] != uid: return
        o = json.dumps(o).encode() + b'\n'
        try: whole = self.eyes[0].send(o) == len(o)
        except OSError: whole = False
        if not whole: self.eyes[0].close(); self.eyes = None        # it does not read, or is gone
    def shows(self, uid):
        place = None
        def show(p, k):
            nonlocal place
            if not self.eyes or self.eyes[1] != uid: return
            l, at, place = small(p, k, place); self.tells(uid, {'pic': 'data:image/png;base64,' + base64.b64encode(png(l)).decode(), 'at': at})
        return show
    def learn(self, c, uid): self.new = None; v = self.opens(c, LEARN, lambda sight, frames: learns(sight, frames, lambda w: send(c, {'say': w}))); self.new = uid, [[round(float(x), 5) for x in r] for r in v], now(); return {'ok': True}
    def keep(self, c, uid):
        """The face that was just learned counts from now on, beside what is known already: with and without glasses."""
        if not self.new or self.new[0] != uid or now() - self.new[2] > WAIT: raise Wrong('There is no new face')
        put(f'{STORE}/{uid}.json', {'made': int(time.time()), 'views': self.new[1] + (self.face(uid) or [])[:20]}, 0o600); self.new = None; self.typed(uid); return {'ok': True}
    def forget(self, c, uid):
        self.new = None
        with contextlib.suppress(FileNotFoundError): os.remove(f'{STORE}/{uid}.json')
        self.saves(); return {'ok': True}
    def answer(self, c):
        c.settimeout(2); peer = struct.unpack('=iII', c.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[1]; raw = b''
        while not raw.endswith(b'\n') and len(raw) < 200 and (more := c.recv(200)): raw += more
        try: m = json.loads(raw); do, uid = m['do'], m.get('uid', peer)
        except (ValueError, KeyError, TypeError, AttributeError): return
        if type(do) is not str or type(uid) is not int or uid < 1000 or peer and (uid != peer or do not in ('look', 'typed', 'watch')): return send(c, {'error': 'Not for you'})
        if do == 'typed': return self.typed(uid)
        if do not in ('look', 'watch', 'learn', 'keep', 'forget', 'tries', 'empty'): return send(c, {'error': 'Not understood'})
        try: send(c, getattr(self, do)(c, uid))
        except Wrong as e: send(c, {'error': str(e)})
        except (OSError, subprocess.SubprocessError) as e: print(f'{do}: {e}', file=sys.stderr, flush=True); send(c, {'face': 'no', 'why': ''} if do == 'look' else {'error': 'The infrared camera does not work right now'})

def send(c, o):
    with contextlib.suppress(OSError): c.sendall(json.dumps(o).encode() + b'\n')
def gone(c):
    """Whoever asked does not wait any more: the password was typed meanwhile. One that only has nothing more to say still waits."""
    p = select.poll(); p.register(c, 0); return any(e & (select.POLLHUP | select.POLLERR) for _, e in p.poll(0))

def main():
    if os.environ.get('LISTEN_FDS') != '1' or os.environ.get('LISTEN_PID') != str(os.getpid()): sys.exit('astrid-face.socket starts this')
    with contextlib.suppress(OSError), open('/proc/self/comm', 'w') as f: f.write('Face unlock')
    with contextlib.suppress(OSError): os.remove(RUN + '/looks')
    serve(Keeper(), socket.socket(fileno=3))

def serve(k, s):
    s.settimeout(IDLE)
    while True:        # one after the other: there is one camera
        try: c, _ = s.accept()
        except TimeoutError:
            if k.new and now() - k.new[2] < WAIT: continue        # somebody is just typing the password for a new face
            return
        with c, contextlib.suppress(OSError): k.answer(c)

if __name__ == '__main__': main()
