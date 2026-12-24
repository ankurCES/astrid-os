"""Cameras: Blink at home, or any video address or file. Each picture is looked at on this Mac by Cactus Mirage, the model the phone uses too.
Pictures, number plates and sign-in stay in one folder here that only you can open. They are never backed up or sent anywhere, and go after 30 days. Faces are not recognised."""
import asyncio, ctypes, glob, importlib.util, json, os, queue, re, sqlite3, threading, time
from collections import defaultdict
from datetime import datetime, timezone

from PyQt6.QtCore import QObject, QUrl, Qt, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QImage
from PyQt6.QtMultimedia import QMediaPlayer, QVideoSink

import link

HOME, KEEP = link.HOME / 'cameras', 30
KINDS = {'Person': 'person man woman boy girl child kid people pedestrian cyclist', 'Car': 'car suv sedan taxi vehicle jeep hatchback convertible', 'Truck': 'truck pickup lorry trailer', 'Van': 'van minivan', 'Bus': 'bus', 'Motorcycle': 'motorcycle scooter moped', 'Bicycle': 'bicycle bike', 'Dog': 'dog puppy', 'Cat': 'cat kitten', 'Package': 'package parcel carton'}
KINDS = {w: k for k, ws in KINDS.items() for w in ws.split()}; WHEELS = {'Car', 'Truck', 'Van', 'Bus', 'Motorcycle'}
ALIKE = str.maketrans('OQDILBSZG', '000118526')  # letters and digits that a camera mixes up


def kind(name): return next((KINDS[w] for w in reversed(re.findall(r'[a-z]+', name.lower())) if w in KINDS), None)
def over(a, b):
    """How much two boxes (x0, y0, x1, y1) share, from 0 to 1."""
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1]); s = max(w, 0) * max(h, 0); return s / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - s + 1e-9)
def plate(s):
    """The text as a number plate, or nothing when it cannot be one."""
    p = re.sub(r'[^A-Z0-9]', '', s.upper()); return p if 5 <= len(p) <= 8 and re.search(r'\d', p) and not re.fullmatch(r'(19|20)\d\d\w*|\d{1,2}[AP]M\w*', p) else None
def agreed(reads):
    """One plate out of several uncertain readings: letter by letter, each reading counting as much as the model was sure. Nothing until two pictures were read: a wrong plate is worse than none."""
    by = defaultdict(list)
    for p, s in reads: by[len(p)].append((p, s))
    if not by: return ''
    q = max(by.values(), key=lambda v: sum(s for _, s in v))
    if len(q) < 2: return ''
    out = ''
    for col in range(len(q[0][0])):
        v = defaultdict(float)
        for p, s in q: v[p[col]] += s
        out += max(v, key=v.get)
    return out


class Mirage:
    """The engine called directly: no package, and so none of its usage reports."""
    def __init__(self):
        lib = glob.glob(os.path.expanduser('~/.cache/cactus/engine/*/*/libcactus.*')); w = glob.glob(os.path.expanduser('~/.cache/huggingface/hub/models--Cactus-Compute--mirage/snapshots/*/mirage.cact'))
        if not lib or not w: raise RuntimeError('The detection model is not on this Mac')
        self.l = l = ctypes.CDLL(sorted(lib)[-1]); C, I, N = ctypes.c_char_p, ctypes.c_int, ctypes.c_size_t; l.cactus_last_error.restype = C; l.cactus_load.argtypes = [C, N]; l.cactus_describe.argtypes = [C, I, I, C, C, C, C, N]; b = open(sorted(w)[-1], 'rb').read(); self.buf = ctypes.create_string_buffer(1 << 20)
        if l.cactus_load(b, len(b)) < 0: raise RuntimeError('The detection model could not be opened')
    def look(self, im, text=False, only_text=False):
        """What is in a picture: ([(name, box, sure)], [(text, box, sure)]) with boxes from 0 to 1."""
        im = im.convertToFormat(QImage.Format.Format_RGB888); w, h, k = im.width(), im.height(), im.bytesPerLine(); p = im.constBits(); p.setsize(im.sizeInBytes()); b = bytes(p); b = b if k == w * 3 else b''.join(b[y * k:y * k + w * 3] for y in range(h))
        o = dict(sections=(['objects'] if not only_text else []) + (['text'] if text or only_text else []), fields=['bbox', 'score'], max_objects=20, max_text_lines=12, conf=.4, text_conf=.35)
        if self.l.cactus_describe(b, w, h, json.dumps(o).encode(), None, None, self.buf, len(self.buf)) < 0: raise RuntimeError(self.l.cactus_last_error().decode('utf-8', 'replace'))
        r = json.loads(self.buf.value.decode('utf-8', 'replace')); f = lambda q, n: [(str(x[n]), [v / 1000 for v in x['bbox']], x.get('score', .5)) for x in r.get(q) or [] if x.get('bbox') and x.get(n)]; return f('objects', 'name'), f('text', 'string')


class Track: pass
class Watch:
    """Follows what one camera sees, so that a car driving by is one event and a parked one is none."""
    def __init__(self): self.live, self.still = [], []
    def feed(self, t, seen):
        """`seen`: [(kind, box, sure)]. Gives (the track of each, tracks that ended)."""
        out, free = [], list(self.live)
        for k, b, s in sorted(seen, key=lambda q: -q[2]):
            g = 'wheels' if k in WHEELS else k; m = max((q for q in free if q.group == g), key=lambda q: over(q.box, b), default=None)
            if m is None or over(m.box, b) < .2 and (abs(m.box[0] + m.box[2] - b[0] - b[2]) + abs(m.box[1] + m.box[3] - b[1] - b[3])) / 2 > .22:
                m = Track(); m.group, m.first, m.start, m.n, m.votes, m.reads, m.id, m.best = g, t, b, 0, defaultdict(float), [], None, 0; m.parked = any(q[0] == g and over(q[1], b) > .55 for q in self.still); self.live.append(m)
            else: free.remove(m)
            m.box, m.last, m.n = b, t, m.n + 1; m.votes[k] += s; m.kind = max(m.votes, key=m.votes.get); m.sure = s
            m.moved = abs(b[0] + b[2] - m.start[0] - m.start[2]) + abs(b[1] + b[3] - m.start[1] - m.start[3]) > .12
            if m.moved: m.parked = False
            out.append(m)
        gone = [q for q in self.live if t - q.last > 4]; self.live = [q for q in self.live if t - q.last <= 4]
        for q in gone + [q for q in self.live if t - q.first > 8]:
            if not q.moved: self.still = [s for s in self.still if over(s[1], q.box) < .5][-40:] + [(q.group, q.box)]
        return out, gone
    def rest(self):
        """The end of a clip: whatever stood still is known from now on."""
        self.feed(1e12, []); self.live = []


class Store:
    def __init__(self, home=HOME):
        home.mkdir(parents=True, exist_ok=True); os.chmod(home, 0o700); [f.unlink() for f in home.glob('clip-*.mp4')]; self.home, self.lock = home, threading.Lock(); self.db = sqlite3.connect(home / 'events.db', check_same_thread=False)
        self.db.executescript('create table if not exists event(id integer primary key, t real, camera text, kind text, plate text default "", picture text default ""); create table if not exists known(plate text primary key, name text); create index if not exists at on event(t);'); self.tidy()
    def do(self, q, *a):
        with self.lock, self.db: return self.db.execute(q, a).fetchall()
    def tidy(self):
        old = time.time() - KEEP * 86400
        for p, in self.do('select picture from event where t<? and picture<>""', old): (self.home / p).unlink(missing_ok=True)
        self.do('delete from event where t<?', old)
    def add(self, t, camera, k):
        with self.lock, self.db: return self.db.execute('insert into event(t,camera,kind) values(?,?,?)', (t, camera, k)).lastrowid
    def picture(self, n, im): f = f'{n}.jpg'; im.save(str(self.home / f), 'JPG', 82); self.do('update event set picture=? where id=?', f, n)
    def name(self, p): return next((n for q, n in self.do('select plate,name from known') if q.translate(ALIKE) == p.translate(ALIKE)), '') if p else ''
    def rows(self, most=100000):
        k = {q.translate(ALIKE): n for q, n in self.do('select plate,name from known')}; return [dict(id=i, t=t, camera=c, kind=kd, plate=p, known=k.get(p.translate(ALIKE), '') if p else '', picture=str(self.home / f) if f else '') for i, t, c, kd, p, f in self.do('select id,t,camera,kind,plate,picture from event order by t desc limit ?', most)]


class Camera(QObject):
    """One picture on the wall: what plays in it and what was found in it."""
    def __init__(self, eyes, name, address=''):
        super().__init__(eyes); self.eyes, self.name, self.address, self.out, self.boxes, self.state, self.live, self.still, self.t0, self.last, self.busy = eyes, name, address, None, [], '', False, '', None, 0.0, False; self.watch = Watch(); self.file = self.pic = None
        self.player = QMediaPlayer(self); self.sink = QVideoSink(self); self.player.setVideoSink(self.sink); self.sink.videoFrameChanged.connect(self.frame); self.player.mediaStatusChanged.connect(self.status); self.player.errorOccurred.connect(lambda e, s: self.end('The video could not be opened'))
    def play(self, url, live=True, t0=None, file=None):
        self.live, self.t0, self.file, self.state = live, t0, file, 'Live' if live else 'Looking at the last clip'; self.watch.live = []; self.player.setSource(QUrl(url) if '://' in url else QUrl.fromLocalFile(url)); self.player.play(); self.eyes.changed.emit()
    def end(self, why=''):
        self.player.stop(); self.player.setSource(QUrl()); self.live, self.boxes, self.state = False, [], why; self.watch.rest()
        if self.file: self.file.unlink(missing_ok=True); self.file = None
        self.eyes.changed.emit()
    def status(self, s):
        if s == QMediaPlayer.MediaStatus.EndOfMedia: self.end()
    def frame(self, f):
        if self.out is not None:
            try: self.out.setVideoFrame(f)
            except RuntimeError: self.out = None  # its screen was closed
        n = time.monotonic()
        if self.busy or n - self.last < .15 or not f.isValid(): return
        im = f.toImage()
        if im.isNull(): return
        self.busy, self.last, self.pic = True, n, im; self.eyes.jobs.put((self, self.t0 + self.player.position() / 1000 if self.t0 else time.time(), im.copy()))


class Eyes(QObject):
    changed, seen, noted, blinked = pyqtSignal(), pyqtSignal(object, object), pyqtSignal(), pyqtSignal(str, object)

    def __init__(self, home=HOME):
        super().__init__(); self.store = Store(home); self.jobs, self.trouble, self.step, self.word, self.cams, self.list_ = queue.Queue(), '', '', '', {}, None; self.seen.connect(self.show); self.noted.connect(self.note); self.blinked.connect(self.heard); self.worker = threading.Thread(target=self.work, daemon=True); self.worker.start()
        self.file = home / 'cameras.json'
        for n, a in (json.loads(self.file.read_text()) if self.file.exists() else {}).items(): self.cams[n] = Camera(self, n, a)
        self.blink = Blink(home, self.blinked.emit)
        if self.blink.saved(): self.blink.go('sign', None, None)

    over = False
    def close(self):
        self.over = True; self.jobs.put(None); self.worker.join(2)
        for c in self.cams.values(): c.out = None; c.player.stop(); c.file and c.file.unlink(missing_ok=True)

    # --- looking, on its own thread
    def work(self):
        eye = None
        while True:
            job = self.jobs.get()
            if job is None: return
            cam, t, im = job
            try: eye = eye or Mirage(); self.look(eye, cam, t, im)
            except Exception as e:
                if self.over: return
                self.trouble = str(e); self.seen.emit(cam, [])  # one bad picture must not end the watching
    def look(self, eye, cam, t, im):
        big = im; im = im.scaledToWidth(1280, Qt.TransformationMode.SmoothTransformation) if im.width() > 1280 else im; objects, _ = eye.look(im); tracks, gone = cam.watch.feed(t, [(kind(n), b, s) for n, b, s in objects if kind(n)]); new = False
        for q in tracks:
            if q.group == 'wheels' and q.box[2] - q.box[0] > .1 and len(q.reads) < 12:  # the plate, from the full picture and not the small one
                bw, bh = q.box[2] - q.box[0], q.box[3] - q.box[1]; x, y = max(q.box[0] - bw * .1, 0) * big.width(), max(q.box[1] - bh * .05, 0) * big.height(); w, h = min(q.box[2] + bw * .1, 1) * big.width() - x, min(q.box[3] + bh * .15, 1) * big.height() - y; c = big.copy(int(x), int(y), int(w), int(h)); k = min(1280 / max(c.width(), 1), 3); _, text = eye.look(c.scaledToWidth(int(c.width() * k), Qt.TransformationMode.SmoothTransformation), only_text=True); q.reads += [max(r, key=lambda z: z[1]) for r in [[(plate(s), sure) for s, b, sure in text if plate(s) and b[0] > .012 and b[2] < .988 and b[2] - b[0] < .6 and 1.4 < (b[2] - b[0]) * w / max((b[3] - b[1]) * h, 1) < 8]] if r]  # one reading from each picture
            if q.n < 2 or q.parked: continue
            if q.id is None: q.id = self.store.add(q.first, cam.name, q.kind); new = True
            size = (q.box[2] - q.box[0]) * (q.box[3] - q.box[1]) * q.sure
            if size > q.best * 1.25: q.best = size; self.store.picture(q.id, im); new = True
            p = agreed(q.reads); q.said = getattr(q, 'said', '')
            if (p, q.kind) != (q.said, getattr(q, 'was', '')): self.store.do('update event set plate=?, kind=? where id=?', p, q.kind, q.id); q.said, q.was = p, q.kind; new = True
        self.trouble = ''; self.seen.emit(cam, [dict(x=q.box[0], y=q.box[1], w=q.box[2] - q.box[0], h=q.box[3] - q.box[1], text=q.kind + (', ' + (self.store.name(getattr(q, 'said', '')) or q.said) if getattr(q, 'said', '') else ''), parked=q.parked) for q in tracks])
        if new: self.noted.emit()
    def show(self, cam, boxes): cam.busy = False; cam.boxes = boxes if cam.player.isPlaying() else []; self.changed.emit()
    def note(self): self.list_ = None; self.changed.emit()

    # --- Blink's side
    def heard(self, what, v):
        if what == 'step': self.step, self.word = v
        elif what == 'cameras':
            for n, pic in v.items(): c = self.cams.setdefault(n, None) or Camera(self, n); self.cams[n] = c; c.still = pic
        elif what == 'clip': n, t, f = v; c = self.cams.get(n); c.play(str(f), False, t, f) if c and not c.live else f.unlink(missing_ok=True)
        elif what == 'live': self.cams[v[0]].play(v[1])
        elif what == 'over': c = self.cams.get(v[0]); c and (c.live or c.state == 'Calling the camera') and c.end(v[1])
        self.changed.emit()
    @pyqtSlot(str, str)
    def signIn(self, user, word): self.blink.go('sign', user.strip(), word)
    @pyqtSlot(str)
    def code(self, c): self.blink.go('code', c.strip())
    @pyqtSlot()
    def signOut(self):
        self.blink.go('forget')
        for n in [n for n, c in self.cams.items() if not c.address]: self.cams.pop(n).end()
        self.changed.emit()

    # --- the hands
    @pyqtSlot(str, str)
    def add(self, name, address):
        name, address = name.strip() or 'Camera', os.path.expanduser(address.strip())
        if address: self.cams[name] = Camera(self, name, address); self.keep(); self.watch(name)
    def keep(self): self.file.write_text(json.dumps({n: c.address for n, c in self.cams.items() if c.address})); os.chmod(self.file, 0o600)
    @pyqtSlot(str)
    def remove(self, name): c = self.cams.pop(name, None); c and c.end(); self.keep(); self.changed.emit()
    @pyqtSlot(str)
    def watch(self, name):
        c = self.cams[name]
        if c.player.isPlaying() and c.live: c.end(); c.address or self.blink.go('stop', name)
        elif c.address: c.play(c.address)
        else: c.state = 'Calling the camera'; self.changed.emit(); self.blink.go('live', name)
    @pyqtSlot(str, QObject)
    def onto(self, name, sink):
        if name in self.cams: self.cams[name].out = sink
    @pyqtSlot(str, str)
    def call(self, p, name): self.store.do('insert or replace into known values(?,?)', p, name.strip()) if name.strip() else self.store.do('delete from known where plate=?', p); self.note()
    @pyqtSlot(int)
    def forget(self, n):
        for r in self.store.do('select picture from event where id=?', n): r[0] and (self.store.home / r[0]).unlink(missing_ok=True)
        self.store.do('delete from event where id=?', n); self.note()
    def events(self): return [(r['t'], r['kind'], r['camera'], ', '.join(filter(None, (r['known'], 'plate ' + r['plate'] if r['plate'] else ''))), r['id'], QUrl.fromLocalFile(r['picture']).toString() if r['picture'] else '') for r in self.store.rows()]
    def rows_(self):
        if self.list_ is None: self.list_ = [dict(r, title=(r['known'] or r['kind']) + (', ' + r['plate'] if r['plate'] else ''), when=time.strftime('%b %-d, %-I:%M %p', time.localtime(r['t'])), picture=QUrl.fromLocalFile(r['picture']).toString() if r['picture'] else '') for r in self.store.rows(200)]
        return self.list_
    cameras = pyqtProperty('QVariantList', lambda s: [dict(name=n, blink=not c.address) for n, c in s.cams.items() if c], notify=changed)
    now = pyqtProperty('QVariantMap', lambda s: {n: dict(boxes=c.boxes, state=c.state, live=c.live, playing=c.player.isPlaying(), still=QUrl.fromLocalFile(c.still).toString() if c.still else '') for n, c in s.cams.items() if c}, notify=changed)
    list = pyqtProperty('QVariantList', rows_, notify=changed)
    status = pyqtProperty('QVariantMap', lambda s: dict(step=s.step, text=s.word, trouble=s.trouble, able=s.blink.able), notify=changed)


class Blink(threading.Thread):
    """Your Blink account, through the free library blinkpy. The password is used once and never written down; what stays is a key that only works for this app."""
    def __init__(self, home, tell): super().__init__(daemon=True); self.home, self.tell, self.key = home, tell, home / 'blink.json'; self.able = importlib.util.find_spec('blinkpy') is not None; self.loop = asyncio.new_event_loop(); self.b, self.had, self.streams = None, {}, {}; self.able and self.start()
    def saved(self): return self.able and self.key.exists()
    def run(self): asyncio.set_event_loop(self.loop); self.loop.run_forever()
    def go(self, what, *a): self.able and asyncio.run_coroutine_threadsafe(self.safe(what, *a), self.loop)
    async def safe(self, what, *a):
        try: await getattr(self, 'on_' + what)(*a)
        except Exception as e: self.tell('step', (self.step, f'Blink did not answer as expected ({type(e).__name__})')); what == 'live' and self.tell('over', (a[0], 'Live view is not available on this camera right now'))
    step = ''
    def at(self, step, text): self.step = step; self.tell('step', (step, text))
    async def on_sign(self, user, word):
        from aiohttp import ClientSession
        from blinkpy.auth import Auth, BlinkTwoFARequiredError
        from blinkpy.blinkpy import Blink as Api
        self.at('wait', 'Signing in to Blink'); data = json.loads(self.key.read_text()) if self.key.exists() else {}
        if user: data = dict(data, username=user, password=word)
        if self.b: await self.b.auth.session.close()
        s = ClientSession(); self.b = Api(refresh_rate=60, session=s); self.b.auth = Auth(data, no_prompt=True, session=s, callback=self.keep)
        try: ok = await self.b.start()
        except BlinkTwoFARequiredError: return self.at('code', 'Blink sent you a code. Type it here.')
        await self.begun() if ok else self.at('', 'Blink did not accept that. Please try again.' if user else 'Your saved sign-in did not work just now. Check the internet and press Sign in, or enter your account again.')
    async def on_code(self, c):
        if await self.b.send_2fa_code(c): await self.begun()
        else: self.at('code', 'Blink did not accept that code. Type it again, or start over for a new one.')
    def keep(self):
        self.b.auth.data.pop('password', None); d = {k: v for k, v in self.b.auth.login_attributes.items() if k != 'password'}; f = os.open(self.key, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(f, 'w') as h: json.dump(d, h)
    async def begun(self): self.keep(); self.at('in', 'Connected to Blink'); self.had = {n: {q['clip'] for q in c.recent_clips} for n, c in self.b.cameras.items()}; asyncio.ensure_future(self.follow(self.b))
    async def on_forget(self): b, self.b = self.b, None; self.key.unlink(missing_ok=True); [f.unlink() for f in self.home.glob('still-*.jpg')]; b and await b.auth.session.close(); self.at('', '')
    async def follow(self, b):
        """Once a minute, no more often than Blink likes: new pictures, and the clip of every movement."""
        while self.b is b:
            try:
                await b.refresh(); pics = {}
                for n, c in b.cameras.items():
                    f = self.home / f'still-{re.sub(chr(92) + "W", "_", n)}.jpg'; c.image_from_cache and f.write_bytes(c.image_from_cache); pics[n] = str(f) if f.exists() else ''
                self.tell('cameras', pics)
                for n, c in b.cameras.items():
                    for q in c.recent_clips:
                        if q['clip'] in self.had.setdefault(n, set()): continue
                        r = await c.get_video_clip(q['clip'])  # one that is not ready yet (they can come from the USB stick at home) is asked for again next minute
                        if r is not None and r.status == 200: self.had[n].add(q['clip']); f = self.home / f'clip-{time.time_ns()}.mp4'; f.write_bytes(await r.read()); at = datetime.fromisoformat(q['time'].replace('Z', '+00:00')); self.tell('clip', (n, (at if at.tzinfo else at.replace(tzinfo=timezone.utc)).timestamp(), f))
            except Exception as e: self.tell('step', ('in', f'Blink is not answering ({type(e).__name__}); trying again in a minute'))
            await asyncio.sleep(60)
    async def on_live(self, n): s = await self.b.cameras[n].init_livestream(); await s.start(); self.streams[n] = s; asyncio.ensure_future(self.feed(n, s)); self.tell('live', (n, s.url))
    async def feed(self, n, s):
        try: await s.feed()
        finally: self.streams.pop(n, None); self.tell('over', (n, 'Blink ended the live view'))
    async def on_stop(self, n): s = self.streams.pop(n, None); s and s.stop()


def demo():
    import tempfile
    from pathlib import Path
    assert kind('red pickup truck') == 'Truck' and kind('delivery man') == 'Person' and kind('sky') is None; assert plate('abc 1234') == 'ABC1234' and not plate('STOP') and not plate('2026-12-23') and not plate('12345678901')
    assert agreed([('ABC1234', .6), ('A8C1234', .4), ('ABC1Z34', .5)]) == 'ABC1234' and agreed([('ABC1234', .9)]) == '' and agreed([('ABC1234', .9), ('KLM482', .9)]) == '' and agreed([]) == ''
    w = Watch(); box = lambda x: [x, .4, x + .2, .6]
    for k in range(16): t, _ = w.feed(k * .5, [('Car', box(.1 + k * .05), .6), ('Truck', box(.7), .6)] if k < 6 else [('Truck', box(.7), .6)])
    assert not t[0].moved and len(w.live) == 1 and not t[0].parked; w.rest(); t, _ = w.feed(100, [('Car', box(.705), .5)]); assert t[0].parked; t, _ = w.feed(101, [('Car', box(.6), .5)]); t, _ = w.feed(102, [('Car', box(.45), .5)]); assert t[0].moved and not t[0].parked  # parked stays quiet, driving off does not
    d = Path(tempfile.mkdtemp()); s = Store(d); n = s.add(time.time(), 'Door', 'Car'); s.do('update event set plate="ABC1234" where id=?', n); s.do('insert into known values("ABCI234","My car")'); assert s.rows()[0]['known'] == 'My car'; im = QImage(8, 8, QImage.Format.Format_RGB888); im.fill(0); o = s.add(time.time() - 40 * 86400, 'Door', 'Dog'); s.picture(o, im); assert (d / f'{o}.jpg').exists(); s.tidy(); assert len(s.rows()) == 1 and not (d / f'{o}.jpg').exists(); assert oct(os.stat(d).st_mode)[-3:] == '700'; pretend(Path(tempfile.mkdtemp())); print('eyes ok')


def pretend(d):
    """Sign-in, code, pictures, a clip and live view against a Blink that is made up."""
    import sys, types
    class Two(Exception): pass
    class Cam:
        recent_clips, image_from_cache = [], b'jpg'
        async def get_video_clip(self, u): return types.SimpleNamespace(status=200, read=lambda: asyncio.sleep(0, b'mp4'))
        async def init_livestream(self): return types.SimpleNamespace(start=lambda: asyncio.sleep(0), feed=lambda: asyncio.sleep(.05), stop=lambda: None, url='tcp://127.0.0.1:1')
    class Auth:
        def __init__(self, data, **k): self.data, self.session = data, k['session']
        login_attributes = property(lambda s: dict(s.data, token='T', refresh_token='R'))
    class Api:
        def __init__(self, **k): self.cameras = {'Front door': Cam()}
        async def start(self):
            if self.auth.data.get('refresh_token'): return True
            raise Two
        async def send_2fa_code(self, c): return c == '123456'
        async def refresh(self): Cam.recent_clips = [dict(time='2026-12-23T18:00:00+00:00', clip='u')]
    old = {k: sys.modules.get(k) for k in ('blinkpy.auth', 'blinkpy.blinkpy')}; sys.modules['blinkpy.auth'] = types.SimpleNamespace(Auth=Auth, BlinkTwoFARequiredError=Two); sys.modules['blinkpy.blinkpy'] = types.SimpleNamespace(Blink=Api); got = queue.Queue(); b = Blink(d, lambda *a: got.put(a))
    def until(f):
        end = time.time() + 5
        while time.time() < end:
            a = got.get(timeout=5)
            if f(*a): return a
    try:
        b.go('sign', 'me@example.com', 'SECRET'); until(lambda w, v: w == 'step' and v[0] == 'code'); b.go('code', '000000'); until(lambda w, v: w == 'step' and 'did not accept' in v[1]); b.go('code', '123456'); until(lambda w, v: w == 'cameras' and 'Front door' in v); c = until(lambda w, v: w == 'clip'); assert c[1][1] == 1798048800 and c[1][2].read_bytes() == b'mp4'
        assert 'SECRET' not in b.key.read_text() and json.loads(b.key.read_text())['refresh_token'] == 'R' and oct(os.stat(b.key).st_mode)[-3:] == '600'; b.go('live', 'Front door'); until(lambda w, v: w == 'live'); until(lambda w, v: w == 'over'); c2 = Blink(d, lambda *a: got.put(a)); assert c2.saved(); c2.go('sign', None, None); until(lambda w, v: w == 'step' and v[0] == 'in'); c2.go('forget'); until(lambda w, v: w == 'step' and v[0] == ''); assert not b.key.exists()
    finally: [sys.modules.__setitem__(k, v) if v else sys.modules.pop(k, None) for k, v in old.items()]


if __name__ == '__main__': demo()
