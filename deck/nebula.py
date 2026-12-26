"""The Nebula projector as the wall of this app. The picture goes to a small app of ours on it (screen/) through the debugging link its owner allowed, and is bent there to fit the wall.
Fitting: the projector shows striped patterns, a camera watches, and from them every spot of the wall gets its place in the picture. With a camera where you sit that makes any wall look flat from there: corners, curtains, a slanted ceiling.
The projector's own camera sits beside the lens, so to it every wall looks straight: it can find obstacles and even out colours, but not the shape."""
import json, os, queue, shutil, socket, struct, subprocess, threading, time
from pathlib import Path

import numpy as np
from PyQt6.QtCore import QBuffer, QObject, QSize, QTimer, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QImage
from PyQt6.QtMultimedia import QMediaDevices
from PyQt6.QtQuick import QQuickImageProvider

import link, touch

W, H, FINE, COLS, ROWS = 1920, 1080, 8, 97, 55; HERE = Path(__file__).parent; FILE, APK = link.HOME / 'nebula.json', HERE / 'screen/astrid-screen.apk'
tool = lambda n, *more: shutil.which(n, path=str(HERE / 'bin')) or shutil.which(n) or next((str(p) for p in map(Path, more) if p.exists()), None)
ADB, FFMPEG = tool('adb', Path.home() / 'Library/Android/sdk/platform-tools/adb', '/opt/homebrew/bin/adb'), tool('ffmpeg', '/opt/homebrew/bin/ffmpeg', '/usr/local/bin/ffmpeg')
BITS = [(a, b) for a, n in ((1, W // FINE), (2, H // FINE)) for b in range(n.bit_length() - (n & (n - 1) == 0))]; SHOTS = [(a, b, i) for a, b in BITS for i in (0, 1)]


# --- fitting
def decode(shots):
    """From the pictures of all patterns, each with its opposite: where on the projector's picture each camera pixel looks, and how much light comes back from there. shots: float arrays (h, w, 3), 0 to 1, in the order of SHOTS."""
    lin = lambda a: np.clip(a, 0, 1) ** 2.2; codes = {1: 0, 2: 0}; light = 0; sure = None
    for n, (a, b) in enumerate(BITS):
        p, q = lin(shots[2 * n]), lin(shots[2 * n + 1]); d = (p - q).mean(2); codes[a] = codes[a] | ((d > 0).astype(int) << b)
        if b >= 3: light = np.maximum(light, np.abs(p - q)); m = np.abs(d); sure = m if sure is None else np.minimum(sure, m)  # wide stripes: how bright, and is it lit at all
    top = np.percentile(light.mean(2), 98); ok = (light.mean(2) > .06 * top) & (sure > .012 * top) & (top > .002)
    def gray(c):
        for s in (4, 2, 1): c = c ^ (c >> s)
        return c
    u, v = (gray(codes[a]) * FINE + FINE / 2 for a in (1, 2)); ok &= (u < W) & (v < H); return u.astype(float), v.astype(float), light, ok

def cells(u, v, ok, *more):
    """Everything averaged over the net's cells on the projector's picture: this also takes out noise."""
    i = np.rint(v[ok] / H * (ROWS - 1)).astype(int) * COLS + np.rint(u[ok] / W * (COLS - 1)).astype(int); n = np.bincount(i, minlength=COLS * ROWS).astype(float); return n, [np.bincount(i, m[ok], COLS * ROWS) / np.maximum(n, 1) for m in (u, v) + more]

def largest(good, shape=16 / 9, need=.995):
    """The largest upright rectangle of that shape with (nearly) only good places in it: (x, y, w, h)."""
    s = np.pad(good.astype(float).cumsum(0).cumsum(1), ((1, 0), (1, 0))); h, w = good.shape
    for k in np.arange(1, .2, -.015):
        b = int(min(w, h * shape) * k); a = int(b / shape)
        if a < 4: break
        f = (s[a:, b:] - s[:-a, b:] - s[a:, :-b] + s[:-a, :-b]) / (a * b); best = f.max()
        if best >= need:
            y, x = np.nonzero(f >= best - 1e-9); c = np.hypot(x + b / 2 - w / 2, y + a / 2 - h / 2).argmin(); return int(x[c]), int(y[c]), b, a  # among equals the one in the middle
    return None

def fit(shots, own=False):
    """The net for the projector: (ROWS, COLS, 5) with the place in the picture and the strength of red, green and blue at each knot; and what was found, to show."""
    from scipy.interpolate import LinearNDInterpolator, NearestNDInterpolator, RBFInterpolator
    from scipy.ndimage import binary_closing, gaussian_filter, median_filter
    u, v, light, ok = decode(shots); h, w = ok.shape
    if ok.mean() < .02: raise ValueError('The camera does not see the projection. Point it at the wall, with the whole picture in view.')
    y, x = np.mgrid[:h, :w].astype(float); turn = tuple(slice(None, None, -1 if np.corrcoef(a[ok], b[ok])[0, 1] < 0 else 1) for a, b in ((y, v), (x, u))); u, v, light, ok = (a[turn] for a in (u, v, light, ok))  # cameras hang upside down, as the one in the Nebula does, or mirror
    ok = median_filter(ok, 5); su, sv = median_filter(u, 5), median_filter(v, 5); ok &= (abs(u - su) < 60) & (abs(v - sv) < 60)  # single wrong readings
    n, (cu, cv, cx, cy, r, g, b) = cells(u, v, ok, x, y, *light.transpose(2, 0, 1)); has = n >= max(3, np.median(n[n > 0]) * .15); at = np.c_[cu, cv][has]
    if has.sum() < 200: raise ValueError('Too little of the picture was seen. Move the camera back until all of it is in view.')
    gv, gu = np.mgrid[:ROWS, :COLS]; gu, gv = gu * W / (COLS - 1), gv * H / (ROWS - 1)
    def spread(z, on=False):  # `on`: goes on in the same direction where nothing was seen, instead of staying the same
        z = z[has]; o = LinearNDInterpolator(at, z)(gu, gv); m = np.isnan(o)
        if m.any(): o[m] = RBFInterpolator(at / W, z, neighbors=30)(np.c_[gu[m], gv[m]] / W) if on else NearestNDInterpolator(at, z)(gu[m], gv[m])
        return o
    lum = (r + g + b) / 3; floor = .22 * np.median(lum[has])
    if own:  # free of obstacles in the projector's own picture; straight already
        good = (has & (lum > floor)).reshape(ROWS, COLS); good = binary_closing(np.pad(good, 2, mode='edge'), np.ones((3, 3)))[2:-2, 2:-2]; R = largest(np.kron(good, np.ones((4, 4), bool)), 16 / 9 * (COLS * H) / (ROWS * W), .9995)
        if not R: raise ValueError('No free place on the wall is large enough.')
        k = [R[0] / COLS / 4, R[1] / ROWS / 4, R[2] / COLS / 4, R[3] / ROWS / 4]; uv = np.dstack([(gu / W - k[0]) / k[2], (gv / H - k[1]) / k[3]]); qx, qy = spread(cx), spread(cy); i = (uv >= 0).all(2) & (uv <= 1).all(2); R = [qx[i].min(), qy[i].min(), np.ptp(qx[i]), np.ptp(qy[i])]
    else:  # upright and flat as seen from the camera
        good = binary_closing(np.pad(ok & (light.mean(2) > floor), 6, mode='edge'), np.ones((7, 7)))[6:-6, 6:-6]; R = largest(good)
        if not R: raise ValueError('No free place on the wall is large enough.')
        s = lambda z: spread(z, True); qx, qy = s(cx), s(cy); far = (qx < 0) | (qy < 0); uv = np.dstack([(qx + .5 - R[0]) / R[2], (qy + .5 - R[1]) / R[3]]); uv[far] = -9
    inside = (uv >= -.02).all(2) & (uv <= 1.02).all(2); gain = []
    for z in (r, g, b):
        z = np.maximum(gaussian_filter(spread(z), 1), 1e-6)
        if own: z = z / gaussian_filter(z, 9, mode='nearest')  # the lens beside it darkens towards the edge by itself: only spots and patterns count
        gain.append(np.percentile(z[inside], 12) / z)
    gain = np.clip(np.dstack(gain), .4, 1) ** (1 / 2.2); i = np.flatnonzero(ok)[::37]; mx, my = np.meshgrid(np.arange(w)[turn[1]], np.arange(h)[turn[0]]); see = plane(np.c_[mx.ravel()[i] / w, my.ravel()[i] / h], np.c_[u.ravel()[i] / W, v.ravel()[i] / H])
    return np.dstack([uv, gain]).astype('<f4'), dict(see=see, turned=turn[0].step == turn[1].step == -1, R=[float(q) for q in R], part=float(inside.mean()), light=light, uv=(u, v, ok))

def plane(a, b):
    """The 3 x 3 matrix that takes places a to places b, for a flat wall; a few wrong ones do not matter."""
    ok = np.ones(len(a), bool)
    for _ in range(4):
        x, y, u, v, o, z = *a[ok].T, *b[ok].T, np.ones(ok.sum()), np.zeros(ok.sum()); m = np.linalg.eigh((lambda A: A.T @ A)(np.r_[np.c_[x, y, o, z, z, z, -u * x, -u * y, -u], np.c_[z, z, z, x, y, o, -v * x, -v * y, -v]]))[1][:, 0].reshape(3, 3); e = np.hypot(*(through(m, a) - b).T); ok = e < max(3 * np.median(e), 1e-4)
    return m
def through(m, a): p = np.c_[a, np.ones(len(a))] @ m.T; return p[:, :2] / p[:, 2:]

PLAIN = np.dstack([*np.meshgrid(np.linspace(0, 1, COLS), np.linspace(0, 1, ROWS)), *[np.ones((ROWS, COLS))] * 3]).astype('<f4')

def seen(im):
    """A QImage as numbers from 0 to 1, no wider than needed."""
    im = im.convertToFormat(QImage.Format.Format_RGB888); im = im.scaledToWidth(1280) if im.width() > 1280 else im; p = im.constBits(); p.setsize(im.sizeInBytes()); return np.frombuffer(bytes(p), np.uint8).reshape(im.height(), im.bytesPerLine())[:, :im.width() * 3].reshape(im.height(), im.width(), 3).astype(np.float32) / 255
def seen_small(jpeg):
    """The brightness of a camera picture at half its size."""
    im = QImage.fromData(jpeg).convertToFormat(QImage.Format.Format_RGB888); p = im.constBits(); p.setsize(im.sizeInBytes()); return np.frombuffer(bytes(p), np.uint8).reshape(im.height(), im.bytesPerLine())[:, :im.width() * 3].reshape(im.height(), im.width(), 3)[::2, ::2].astype(np.float32).sum(2)
def drawing(f):
    """What the camera saw, with the place of the picture in it."""
    a = f['light']; a = (np.clip(a / np.percentile(a, 99), 0, 1) ** (1 / 2.2) * 200).astype(np.uint8); a[~f['uv'][2]] //= 3; x, y, w, h = (int(q) for q in f['R']); H_, W_ = a.shape[:2]; t = max(W_ // 400, 1); x1, y1 = min(x + w, W_ - 1), min(y + h, H_ - 1); x, y = max(x, 0), max(y, 0); c = (216, 181, 106)
    for s in (np.s_[y:y + t, x:x1], np.s_[y1 - t:y1, x:x1], np.s_[y:y1, x:x + t], np.s_[y:y1, x1 - t:x1]): a[s] = c
    return QImage(a.tobytes(), W_, H_, W_ * 3, QImage.Format.Format_RGB888).copy()


def hands_tool():
    """The hand reader, built from hands.swift the first time."""
    t = HERE / 'hands'
    if not link.PACKED and (not t.exists() or t.stat().st_mtime < (HERE / 'hands.swift').stat().st_mtime): subprocess.run(['xcrun', 'swiftc', '-O', str(HERE / 'hands.swift'), '-o', str(t)], check=False, capture_output=True)
    if not t.exists(): raise RuntimeError('The hand reader could not be built. It needs Xcode on this Mac.')
    return t

class Watcher:
    """A camera of this Mac, or an iPhone lent to it, seen through ffmpeg: macOS asks its owner first."""
    def __init__(self, name):
        self.p = subprocess.Popen([FFMPEG, '-v', 'error', '-f', 'avfoundation', '-framerate', '30', '-video_size', '1280x720', '-i', name + ':none', '-an', '-vf', 'scale=960:-2', '-f', 'image2pipe', '-c:v', 'ppm', '-'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL); self.n, self.last, self.got = 0, None, threading.Condition(); threading.Thread(target=self.read, daemon=True).start()
    def read(self):
        f = self.p.stdout
        while f.readline().strip() == b'P6':
            w, h = map(int, f.readline().split()); f.readline(); b = f.read(w * h * 3)
            if len(b) < w * h * 3: break
            with self.got: self.last = (w, h, b); self.n += 1; self.got.notify_all()
        with self.got: self.n = 1 << 40; self.last = None; self.got.notify_all()
    def next(self):
        with self.got: k = self.n + 4; self.got.wait_for(lambda: self.n >= k, 12); v = self.last if self.n >= k else None  # the ones on their way may still show the pattern before
        if v is None: raise RuntimeError('This camera gives no picture. Allow it for your terminal app in System Settings, Privacy & Security, Camera.')
        return np.frombuffer(v[2], np.uint8).reshape(v[1], v[0], 3).astype(np.float32) / 255
    def end(self): self.p.kill(); self.p.wait()


class Provider(QQuickImageProvider):
    def __init__(self, neb): super().__init__(QQuickImageProvider.ImageType.Image); self.neb = neb
    def requestImage(self, i, size): return self.neb.image, self.neb.image.size()


class Nebula(QObject):
    changed, moved, heard = pyqtSignal(), pyqtSignal(), pyqtSignal(str, object)
    KEYS = {'19': 'up', '20': 'down', '21': 'left', '22': 'right', '23': 'ok', '66': 'ok', '85': 'ok', '82': 'menu'}

    def __init__(self, home=link.HOME):
        super().__init__(); self.enc, self.on, self.over = None, threading.Event(), threading.Event(); self.file = home / FILE.name; self.d = json.loads(self.file.read_text()) if self.file.exists() else {}; self.state, self.text, self.name, self.sock, self.item, self.fps, self.even, self.net, self.cam, self.busy = 'off', '', self.d.get('name', ''), None, None, 0, True, None, '', ''; self.lock, self.box, self.frames, self.waiting, self.keep = threading.Lock(), {}, queue.Queue(1), {k: threading.Event() for k in 'AJ'}, []
        self.views, self.touching, self.see, self.turned, self.fingers, self.act, self.seen_fps = queue.Queue(), False, None, False, [], lambda *a: None, 0; self.watcher, self.lent, self.back = None, False, threading.Event(); self.heard.connect(self.hear); self.clock = QTimer(self); self.clock.setInterval(33); self.clock.timeout.connect(self.tick); self.sent, self.since = 0, time.time(); self.key = self.want = lambda k: None; self.facing = False; self.image = QImage(); self.stamp = 0

    # --- the link
    def adb(self, *a, wait=25):
        try: return subprocess.run([ADB, *(['-s', self.d['address']] if a[0] not in ('connect', 'devices') else []), *a], capture_output=True, text=True, timeout=wait).stdout.strip()
        except (OSError, subprocess.TimeoutExpired): return ''
    def stay(self):
        """While the deck is open, a quiet line to the projector we know: its home screen then offers the deck."""
        nap = 0
        while not self.over.wait(nap):
            nap = 15
            if self.sock or self.state in ('on', 'connecting') or not self.d.get('app') or not ADB: continue
            self.adb('connect', self.d['address'], wait=12)
            if self.adb('get-state', wait=8) != 'device': nap = 40; continue
            try: s, port = self.call(1)
            except (OSError, ValueError): continue
            if s and not self.sock and self.state in ('off', 'trouble'): self.sock, self.port = s, port; self.tell('line', None); self.read(s); nap = 1
            elif s: s.close()
    def call(self, tries):
        port = int(self.adb('forward', 'tcp:0', 'localabstract:astrid'))
        for i in range(tries):  # it needs a moment to start
            s = socket.create_connection(('127.0.0.1', port), 5); s.settimeout(5); s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            try: ok = s.recv(5) == b'R\0\0\0\0'
            except OSError: ok = False
            if ok: s.settimeout(None); return s, port
            s.close(); i + 1 < tries and time.sleep(.25)
        self.adb('forward', '--remove', f'tcp:{port}'); return None, 0
    @pyqtSlot(str)
    def begin(self, address=''):
        if self.state != 'off' and self.state != 'trouble': return
        address = address.strip() or self.d.get('address', '')
        if not address: return self.hear('trouble', 'Type the address of the projector first.')
        self.d['address'] = address if ':' in address else address + ':5555'; self.state, self.text = 'connecting', 'Calling the projector'; self.changed.emit(); threading.Thread(target=self.connect, daemon=True).start()
    def connect(self):
        try:
            if not ADB or not FFMPEG: raise RuntimeError('This needs adb and ffmpeg on this Mac.')
            r = self.adb('connect', self.d['address'], wait=12)
            if self.adb('get-state', wait=8) != 'device': raise RuntimeError('The projector does not answer. Is it on, and wireless debugging allowed for this Mac?')
            self.name = self.d['name'] = self.adb('shell', 'settings get global device_name') or 'Projector'; self.file.write_text(json.dumps(self.d))
            v = self.adb('shell', 'dumpsys package astrid.screen | grep -m1 lastUpdateTime'); mark = str(int(APK.stat().st_mtime))
            if not v or self.d.get('app') != mark:
                self.heard.emit('text', 'Putting Astrid on the projector'); s, self.sock = self.sock, None; s and s.close(); r = self.adb('install', '-r', str(APK), wait=90)
                if 'Success' not in r: raise RuntimeError('Astrid could not be installed on the projector.')
                self.d['app'] = mark; self.file.write_text(json.dumps(self.d))
            self.adb('shell', 'input keyevent KEYCODE_WAKEUP; am start -n astrid.screen/.Main'); s = self.sock
            try: s and self.send('O'); s and self.on.wait(3)
            except RuntimeError: pass
            if s and self.on.is_set(): return
            if s: self.sock = None; s.close()
            s, port = self.call(40)
            if not s: raise RuntimeError('Astrid did not start on the projector.')
            self.sock, self.port = s, port; self.send('O'); self.read(s)
        except Exception as e: self.on.is_set() or self.tell('trouble', str(e) if isinstance(e, RuntimeError) else f'The projector could not be reached ({type(e).__name__}).')
    def read(self, s):
        f = s.makefile('rb')
        try:
            while True:
                k = f.read(1).decode(); n, = struct.unpack('>I', f.read(4)); d = f.read(n)
                if k in 'AJ': self.box[k] = d; self.waiting[k].set()
                elif k == 'I': self.on.set(); self.heard.emit(k, d)
                elif k == 'H': self.views.queue.clear(); self.views.put(d)
                elif k == 'E' and d.startswith(b'camera back'): self.lent = d != b'camera back 0'; self.back.set(); self.offers = d.decode()
                else: self.heard.emit(k, d)
        except (OSError, struct.error, ValueError): pass
        if self.sock is s: self.tell('gone', None)
    def send(self, k, d=b''):
        s = self.sock
        if s is None: raise RuntimeError('The projector is not connected.')
        try:
            with self.lock: s.sendall(k.encode() + struct.pack('>I', len(d)) + d)
        except OSError: raise RuntimeError('The projector went away.')
    def hear(self, k, v):
        if k == 'I' and self.state == 'connecting':
            self.state, self.text = 'on', ''; self.enc = subprocess.Popen([FFMPEG, '-v', 'error', '-fflags', 'nobuffer', '-probesize', '32', '-analyzeduration', '0', '-f', 'rawvideo', '-pixel_format', 'rgba', '-video_size', f'{W}x{H}', '-framerate', '30', '-i', 'pipe:0', '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=nv12', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-c:v', 'h264_videotoolbox', '-realtime', '1', '-allow_sw', '1', '-b:v', '16M', '-g', '60', '-bf', '0', '-bsf:v', 'dump_extra=freq=keyframe,h264_metadata=aud=insert', '-flush_packets', '1', '-f', 'h264', 'pipe:1'], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            threading.Thread(target=self.push, args=(self.enc,), daemon=True).start(); threading.Thread(target=self.pull, args=(self.enc,), daemon=True).start(); self.bend(); self.sent, self.since = 0, time.time(); self.clock.start()
        elif k == 'trouble': self.state, self.text = 'trouble', v
        elif k == 'gone': self.close(); self.state, self.text, self.busy = 'off', '', ''
        elif k == 'W': v and self.want(v.decode()); self.begin()  # someone chose the deck on the projector, or one thing in it
        elif k == 'Y': self.facing = v == b'\1'  # its home screen is what is on the wall
        elif k == 'line': pass
        elif k == 'text': self.text = v
        elif k == 'K': self.key(self.KEYS.get(v.decode(), ''))
        elif k == 'E':
            v = v.decode()
            if v == 'camera ready': self.waiting.setdefault('C', threading.Event()).set()
            elif not v.startswith('camera offers'): self.text = v; self.said = v
            else: self.offers = v
        elif k == 'fitted': self.busy = ''; self.net, self.image, self.text = v; self.stamp += 1; self.bend()
        elif k == 'unfit': self.busy = ''; self.text = v; self.bend()
        elif k == 'step': self.busy = v
        elif k == 'hands': self.fingers = [dict(x=x, y=y * W / H, closed=c, held=h) for x, y, c, h in v[0]]; [self.act(a, x, y * W / H) for a, x, y in v[1]]; self.moved.emit(); return
        self.changed.emit()
    def close(self):
        self.touching = False; self.clock.stop(); self.on.clear(); s, self.sock = self.sock, None
        if self.enc: self.enc.stdin.close(); self.enc.kill(); self.enc.wait(); self.enc = None
        if s: t = threading.Thread(target=self.leave, args=(s, self.port)); t.start()  # not a daemon: the camera has to be back before this app is gone
    def leave(self, s, port):
        if self.lent:
            try: s.sendall(b'C' + struct.pack('>IB', 1, 0)); self.back.wait(4)
            except OSError: time.sleep(3)
        try: s.shutdown(socket.SHUT_RDWR)  # its home screen is back
        except OSError: pass
        s.close(); self.adb('forward', '--remove', f'tcp:{port}')
    @pyqtSlot()
    def end(self): self.close(); self.state, self.text, self.busy = 'off', '', ''; self.changed.emit()

    # --- the projector's own home screen: ours or Google's; nothing is ever removed
    OLD = 'com.google.android.apps.tv.launcherx', 'com.google.android.tungsten.setupwraith'
    @pyqtSlot(bool)
    def home(self, ours):  # Android drops Wi-Fi networks that a switched off app had added; the setup helper had once
        def go():
            self.adb('connect', self.d.get('address', ''), wait=12); on = 'astrid.screen' in self.adb('shell', 'pm list packages astrid.screen')
            if not on or self.adb('get-state', wait=8) != 'device': return self.tell('text', 'Show the deck on the projector once first.')
            for p in self.OLD: self.adb('shell', f'pm disable-user --user 0 {p}' if ours else f'pm enable {p}')
            off = self.adb('shell', 'pm list packages -d'); self.d['home'] = all(p in off for p in self.OLD); self.file.write_text(json.dumps(self.d)); self.adb('shell', 'input keyevent KEYCODE_WAKEUP; input keyevent KEYCODE_HOME'); self.tell('text', 'The home button now opens Astrid.' if self.d['home'] else "The home button now opens Google's home.")
        threading.Thread(target=go, daemon=True).start()

    # --- the picture: taken from the window, packed by the Mac's video hardware, sent
    @pyqtSlot(QObject)
    def show(self, item): self.item = item
    def tick(self):
        if self.item is None or len(self.keep) > 1 or self.busy: return
        r = self.item.grabToImage(QSize(W, H))
        if r is None: return
        self.keep.append(r); r.ready.connect(lambda: self.got(r))
    def got(self, r):
        im = r.image(); self.keep.remove(r)
        if self.sock is None or im.isNull(): return
        p = im.constBits(); p.setsize(im.sizeInBytes()); b = bytes(p)
        try: self.frames.get_nowait()
        except queue.Empty: pass
        self.frames.put(b)
    def push(self, enc):
        try:
            while self.sock:
                try: enc.stdin.write(self.frames.get(timeout=1)); enc.stdin.flush()
                except queue.Empty: pass
        except (OSError, ValueError): pass
    def pull(self, enc):
        buf, mark = b'', b'\0\0\0\1\x09'
        try:
            while True:
                d = os.read(enc.stdout.fileno(), 1 << 20)
                if not d: return
                buf += d
                while (i := buf.find(mark, 5)) > 0:
                    self.send('V', buf[:i]); buf = buf[i:]; self.sent += 1; n = time.time()
                    if n - self.since > 2: self.fps, self.sent, self.since = round(self.sent / (n - self.since)), 0, n
        except (OSError, RuntimeError): pass

    # --- hands on the wall
    @pyqtSlot(bool)
    def hands(self, on):
        if on and self.state == 'on' and not self.touching and not self.busy: self.touching = True; self.see is None and self.measure('own', True); threading.Thread(target=self.follow, daemon=True).start()
        elif not on: self.touching = False
        self.changed.emit()
    def follow(self):
        """Camera pictures in, places of the hands and what they do out."""
        p = None
        try:
            p = subprocess.Popen([str(hands_tool())] + ['turned'], stdin=subprocess.PIPE, stdout=subprocess.PIPE); b = QBuffer(); b.open(QBuffer.OpenModeFlag.WriteOnly); im = QImage(64, 64, QImage.Format.Format_RGB888); im.fill(0); im.save(b, 'JPG'); first = bytes(b.data()); p.stdin.write(struct.pack('>I4f', len(first), 0, 0, 0, 0)[:4] + struct.pack('<4f', 0, 0, 1, 1) + first); p.stdin.flush()  # gets it going meanwhile; the very first time that takes half a minute
            while self.busy and self.touching: time.sleep(.1)
            if self.see is None or not self.touching: return
            self.borrow(); p.stdout.readline(); T, O, lit, learnt = touch.Touch(), touch.Outline(), 0.0, 0; q = through(np.linalg.inv(self.see), np.array([[0, 0], [1, 0], [0, 1], [1, 1.]])); lo, hi = np.clip(q.min(0) - .06, 0, 1), np.clip(q.max(0) + .06, 0, 1); w, h = self.eye; x0, y0, x1, y1 = (int(k) // 2 * 2 for k in (lo[0] * w, lo[1] * h, hi[0] * w, hi[1] * h)); lo, size = np.array([x0 / w, y0 / h]), np.array([(x1 - x0) / w, (y1 - y0) / h]); part = struct.pack('<4f', 0, 0, 1, 1); self.send('L', bytes([self.LIGHT])); self.send('S', struct.pack('>4h', x0, y0, x1, y1)); n, since = 0, time.time()
            while self.touching and self.sock:
                try: d = self.views.get(timeout=1)
                except queue.Empty: continue
                t = time.time(); p.stdin.write(struct.pack('>I', len(d)) + part + d); p.stdin.flush(); r, bodies = json.loads(p.stdout.readline() or '[[],[]]'); put = lambda h: self.onto(np.array(h, float) * [*size, 1] + [*lo, 0]); seen = [put(h) for h in r if sum(q[2] > .25 for q in h) > 13]; was = lit > .5
                if bodies: lit += .05 * (bool(seen) - lit)  # are the hands themselves seen, most of the time?
                if not lit > .5:
                    seen = []
                    if bodies or t - learnt > .5:
                        a = seen_small(d); k = a.shape[::-1]
                        if bodies: seen = [q for q in (put([(x / k[0], y / k[1], 1)]) for x, y, _ in O.tips(a, [[(x * k[0], y * k[1], c) for x, y, c in b] for b in bodies])) if -.01 < q[0, 0] < 1.01 and -.01 < q[0, 1] * W / H < 1.01]
                        else: O.learn(a); learnt = t
                if was != (lit > .5): [self.tell('hands', ([], [('up', *h.at)])) for h in T.hands if h.state == 'drag']; T = touch.Touch()
                self.raw = (d, [r, bodies]); n += 1; self.seen_fps = n / (time.time() - since) if n < 60 else self.seen_fps
                if n == 60: n, since = 0, time.time()
                self.heard.emit('hands', T.feed(t, seen))
        except (RuntimeError, OSError, ValueError) as e: self.tell('text', str(e) if isinstance(e, RuntimeError) else 'Watching for hands stopped.')
        finally:
            self.touching = False
            if p: p.kill(); p.wait()
            try: self.send('S', b'\0'); self.send('L', b'\0'); self.send('C', b'\0')
            except RuntimeError: pass
            self.tell('hands', ([], []))
    LIGHT = 40  # of 255: a hand in front of black would be dark, so black shines a little meanwhile
    def onto(self, h):
        """From the camera's picture through the projector's to ours; height in the same unit as width."""
        p = through(self.see, h[:, :2]); n = PLAIN if self.net is None else self.net; x, y = np.clip(p[:, 0], 0, 1) * (COLS - 1), np.clip(p[:, 1], 0, 1) * (ROWS - 1); i, j = np.minimum(x.astype(int), COLS - 2), np.minimum(y.astype(int), ROWS - 2); a, b = (x - i)[:, None], (y - j)[:, None]; p = np.clip(p, -.5, 1.5); out = np.c_[p[:, 0] - np.clip(p[:, 0], 0, 1), p[:, 1] - np.clip(p[:, 1], 0, 1)]; uv = out + (n[j, i, :2] * (1 - a) + n[j, i + 1, :2] * a) * (1 - b) + (n[j + 1, i, :2] * (1 - a) + n[j + 1, i + 1, :2] * a) * b; return np.c_[uv[:, 0], uv[:, 1] * H / W, h[:, 2]]
    def borrow(self):
        c = self.waiting.setdefault('C', threading.Event()); c.clear(); self.back.clear(); self.said, self.lent = '', True; self.send('C', b'\1')
        if not c.wait(60): raise RuntimeError(self.said or 'The projector\'s camera did not answer.')
    def tell(self, *a):
        try: self.heard.emit(*a)
        except RuntimeError: pass  # the window is closed already

    # --- measuring the wall
    def bend(self):
        n = PLAIN if self.net is None else self.net.copy()
        if self.net is not None and not self.even: n[..., 2:] = 1
        try: self.send('P'); self.send('M', struct.pack('<hh', COLS, ROWS) + n.tobytes())
        except RuntimeError: pass
    @pyqtSlot(bool)
    def smooth(self, on): self.even = on; self.bend(); self.changed.emit()
    @pyqtSlot()
    def straight(self): self.net, self.text, self.image = None, '', QImage(); self.stamp += 1; self.bend(); self.changed.emit()
    @pyqtSlot(str)
    def measure(self, cam, keep=False):
        """cam: 'own' or the name of a camera on this Mac."""
        if self.state != 'on' or self.busy: return
        self.busy, self.cam = 'Getting the camera ready', cam; self.changed.emit(); threading.Thread(target=self.watch, args=(cam, keep), daemon=True).start()
    def wait(self, k, sec): return self.waiting[k].wait(sec)
    def take(self, cam):
        """One picture taken from now on."""
        if cam != 'own': return self.watcher.next()
        self.waiting['J'].clear(); self.send('G')
        if not self.wait('J', 4): raise RuntimeError('The projector\'s camera sends no pictures.')
        d = self.box['J']; kind, w, h = struct.unpack('>BHH', d[:5]); d = d[5:]
        if kind == 7: im = QImage.fromData(d); return None if im.isNull() else seen(im)
        a = np.frombuffer(d[:w * h * 2], np.uint8).reshape(h, w, 2).astype(np.float32); return np.repeat(a[..., :1], 3, 2) / 255  # raw pictures: brightness is enough
    def watch(self, cam, keep):
        try:
            if cam == 'own':
                self.borrow()
            else: self.watcher = Watcher(cam)
            shots = []; self.send('P', bytes((0, 1, 0))); time.sleep(2)  # white for a moment, so the camera gets used to the light
            for n, p in enumerate(SHOTS):
                self.heard.emit('step', f'Measuring the wall, {round(100 * n / len(SHOTS))}%'); self.waiting['A'].clear(); self.send('P', bytes(p))
                if not self.wait('A', 3): raise RuntimeError('The projector did not show the pattern.')
                time.sleep(.12); a = self.take(cam)
                if a is None: raise RuntimeError('The camera sends no pictures.')
                shots.append(a)
            self.heard.emit('step', 'Working out the shape'); net, f = fit(shots, cam == 'own'); self.last = shots
            if cam == 'own': self.see, self.turned, self.eye = f['see'], f['turned'], (shots[0].shape[1], shots[0].shape[0])
            if keep and self.net is not None: return self.tell('unfit', '')  # only to know where the camera looks; the fit stays
            self.heard.emit('fitted', (net, drawing(f), 'Fitted around what is in the way.' if cam == 'own' else 'Fitted for the place where the camera is.'))
        except (RuntimeError, ValueError) as e: self.tell('unfit', str(e))
        except Exception as e: self.tell('unfit', f'Measuring did not work ({type(e).__name__}).')
        finally:
            if self.watcher: self.watcher.end(); self.watcher = None
            try: cam == 'own' and not self.touching and self.send('C', b'\0')
            except RuntimeError: pass

    pointers = pyqtProperty('QVariantList', lambda s: s.fingers, notify=moved)
    cameras = pyqtProperty('QVariantList', lambda s: [d.description() for d in QMediaDevices.videoInputs() if 'virtual' not in d.description().lower()], notify=changed)
    status = pyqtProperty('QVariantMap', lambda s: dict(state=s.state, text=s.text, name=s.name, ready=bool(s.sock), home=s.d.get('home', False), address=s.d.get('address', ''), busy=s.busy, fitted=s.net is not None, even=s.even, fps=s.fps, stamp=s.stamp, hands=s.touching), notify=changed)


def pretend(own=False, seed=1):
    """A camera's view of a bulging, two-coloured wall with a lamp in front of it: the pictures it would take, and where each of its pixels looks."""
    r = np.random.default_rng(seed); h, w = 540, 960; y, x = np.mgrid[:h, :w].astype(float); X, Y = x / w * 2 - 1, y / h * 2 - 1
    if own: u, v = (X * 1.08 + 1) * W / 2, (Y * 1.08 + 1) * H / 2
    else: k = 1 + .13 * X + .05 * Y; u = ((X * 1.25 + .1 * Y) / k + .05 * np.sin(3 * X) + 1) * W / 2; v = ((Y * 1.3 - .07 * X) / k + .09 * np.exp(-((X - .3) / .3) ** 2) + 1) * H / 2
    back = np.dstack([np.where(X > 0, .8, .5), np.full_like(X, .7), np.where(X > 0, .45, .7)]); lamp = np.hypot((X + .72) * 1.6, Y - .55) < .2; back[lamp] = .02; lit = (u >= 0) & (u < W) & (v >= 0) & (v < H); out = []
    for a, b, i in SHOTS:
        z = (np.clip(u if a == 1 else v, 0, None).astype(int)) // FINE; s = ((z ^ z >> 1) >> b & 1) ^ i; s = np.where(lit, s, 0).astype(float); s = (s + np.roll(s, 1, 0) + np.roll(s, 1, 1) + np.roll(s, -1, 0) + np.roll(s, -1, 1)) / 5; out.append(np.clip((back * (.75 * s + .06)[..., None]) ** (1 / 2.2) + r.normal(0, .012, (h, w, 3)), 0, 1).astype(np.float32))
    return out, u, v, lit, lamp, back

def demo():
    from scipy.ndimage import map_coordinates
    shots, u, v, lit, lamp, back = pretend(); t = time.time(); net, f = fit(shots); t = time.time() - t; x, y, w, h = f['R']; yy, xx = np.mgrid[int(y) + 8:int(y + h) - 8:7, int(x) + 8:int(x + w) - 8:7]; at = lambda a: a[yy, xx]
    back_ = lambda k: map_coordinates(net[..., k], [at(v) / H * (ROWS - 1), at(u) / W * (COLS - 1)], order=1); ex, ey = back_(0) - (xx + .5 - x) / w, back_(1) - (yy + .5 - y) / h; e = np.hypot(ex * w, ey * h) / w
    assert np.percentile(e, 95) < .006, np.percentile(e, 95); assert not lamp[int(y):int(y + h), int(x):int(x + w)].mean() > .02 and w > 400, f['R']
    g = np.dstack([back_(k) for k in (2, 3, 4)]) ** 2.2 * at(back); before, after = at(back)[..., 0], g[..., 0]; assert after.std() / after.mean() < .5 * before.std() / before.mean()
    turned, _ = fit([s[::-1, ::-1] for s in shots]); assert np.allclose(turned, net, atol=.01) and _['turned']; shots, u, v, lit, lamp, back = pretend(True); net, f = fit(shots, True); m = (net[..., :2] >= 0).all(2) & (net[..., :2] <= 1).all(2); gv, gu = np.mgrid[:ROWS, :COLS]; hit = np.hypot((gu / (COLS - 1) * 2 - 1 + .72 * 1.08) * 1.6, gv / (ROWS - 1) * 2 - 1 - .55 * 1.08) < .2; p = through(f['see'], np.array([[.5, .5], [.2, .7]])); assert np.allclose(p, [[u[270, 480] / W, v[270, 480] / H], [u[378, 192] / W, v[378, 192] / H]], atol=.004), p; assert hit.any() and (m & hit).sum() <= .1 * hit.sum() and m.mean() > .4; assert abs(net[27, 60, 0] - net[27, 50, 0] - (net[27, 50, 0] - net[27, 40, 0])) < 1e-4
    try: fit([np.zeros((90, 160, 3), np.float32)] * len(SHOTS)); assert False
    except ValueError: pass
    print(f'nebula ok, {np.percentile(e, 95) * 100:.2f}% off at most places, {t:.1f} s')


if __name__ == '__main__': demo()
