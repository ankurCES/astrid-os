"""Astrid Deck: the window. Moves the camera along the way you went, and tells the picture (qml/) what is where."""
import argparse, math, os, sys, threading, time, traceback
from pathlib import Path
import numpy as np
from PyQt6.QtCore import QEvent, QMetaObject, QObject, QPoint, QPointF, QTimer, QUrl, Qt, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QFont, QFontDatabase, QGuiApplication, QImage, QMouseEvent, QVector3D, QWheelEvent
from PyQt6.QtQml import QQmlApplicationEngine, qmlRegisterType
from PyQt6.QtQuick import QQuickWindow  # noqa: F401  so that the window is known as one
import band, explore, eyes, gear, intel, lens, link, live, mind, nebula, town, wigle

DESK = bool(os.environ.get('DECK_STATION'))  # on the uConsole: the whole screen, with a bar of sections and a chat with the assistant (station.py)
SMALL = bool(os.environ.get('DECK_SMALL'))  # on the CardputerZero itself: its small graphics chip and 512 MB of memory have room for a flat map, not for a 3D world
if SMALL: import flat; QQuick3DGeometry = object
else: from PyQt6.QtQuick3D import QQuick3D, QQuick3DGeometry
HERE = Path(__file__).parent
LAYERS = [('town', 'Buildings with signals', 0x8C94A8), ('wifi', 'Wi-Fi networks', 0x82A9F2), ('cell', 'Mobile towers', 0x9FB0CC), ('device', 'Bluetooth devices', 0xF6E37E), ('sound', 'Sound', 0xE0508C), ('moment', 'Moments', 0xF2F2F3), ('photo', 'Photos', 0xF2F2F3), ('words', 'Words', 0xFF7DB4), ('sky', 'Satellites and aircraft', 0xC9D3E6)]
tint = lambda c: f'#{c:06x}'
A = SMALL or QQuick3DGeometry.Attribute


class Geo(QQuick3DGeometry):
    def fill(self, mesh):
        v, i, n = mesh; self.clear()
        if n:
            p = np.frombuffer(v, np.float32).reshape(-1, 11)[:, :3]; self.setStride(44); self.setVertexData(v); self.setIndexData(i); self.setPrimitiveType(QQuick3DGeometry.PrimitiveType.Triangles); self.setBounds(QVector3D(*map(float, p.min(0))), QVector3D(*map(float, p.max(0))))
            for what, at in ((A.Semantic.PositionSemantic, 0), (A.Semantic.ColorSemantic, 12), (A.Semantic.TexCoord0Semantic, 28), (A.Semantic.TexCoord1Semantic, 36)): self.addAttribute(what, at, A.ComponentType.F32Type)
            self.addAttribute(A.Semantic.IndexSemantic, 0, A.ComponentType.U32Type)
        self.update()


class Deck(QObject):
    frame, told, changed, made, news, read = pyqtSignal(), pyqtSignal(), pyqtSignal(), pyqtSignal(object), pyqtSignal(str, str), pyqtSignal(object); there = pyqtSignal(list); counted, named, nearby = pyqtSignal(), pyqtSignal(), pyqtSignal()  # numbers, names and what is close by each change at their own pace: writing them anew takes the CardputerZero long

    def __init__(self, start=0.0, online=True, files=()):
        super().__init__(); self.geo = {} if SMALL else {k: Geo() for k in ('streets', 'town', 'wifi', 'cell', 'sound', 'bars', 'moment', 'device', 'track', 'sky')}; self.world = None
        self.s, self.playing, self.speed, self.mode, self.all, self.hidden, self.projector = start, True, 1.0, 'walk', False, False, False
        self.eye_, self.look_, self.yaw, self.pitch, self.high, self.heading, self.keys = np.array([0, 90, 200.0]), np.zeros(3), 0.0, 0.0, 74.0, None, set(); self.size = (1440, 900); self.fly_yaw, self.fly_pitch = 0.0, -0.3
        self.near_, self.sights_, self.rest = {}, [], .14; self.t, self.pace_, self.hud_, self.labels_, self.chosen_, self.way, self.state, self.on, self.sky_i, self.sky_names, self.beat = 0.0, 40.0, {}, [], {}, '', 'Starting' if online else 'Offline', {k: True for k, *_ in LAYERS}, -1, [], 0.0
        self.on['town'] = link.settings().get('buildings', False); self.online = online; self.made.connect(self.take); self.news.connect(self.heard); self.read.connect(self.unfold); self.survey, self.note = None, ''; self.open(files) if files else self.build(); self.link = link.Link(self.news.emit, lambda: self.survey or self.build()); self.gear_, self.watch = [], gear.Gear(self.there.emit, lambda: self.survey or self.build()); self.there.connect(self.met)
        if online: self.link.start(); self.watch.start()

    # --- data
    def build(self): threading.Thread(target=self.make, daemon=True).start()
    def make(self):
        homes, s = link.HOME / 'town', self.survey
        if SMALL and not s:
            import cook; old = self.world; w = cook.world(old)
            if not w and old: old.photos(); self.changed.emit()  # nothing laid out anew; there may be new pictures
            return w and self.made.emit(w)
        def new(): w = intel.World(s.data if s else link.DATA, None if s else link.PHOTOS, homes if self.on['town'] else None); w.guest = bool(s); return w
        w = new(); self.made.emit(w)
        if not self.on['town'] or not self.online: return
        try: self.on['town'] and town.fetch(homes, w.squares) and self.made.emit(new())  # somewhere new: its buildings are fetched once and kept
        except Exception as e: print(f'No new buildings: {type(e).__name__} {e}', file=sys.stderr)  # without internet the rest works all the same; the next sync tries again
    def heard(self, way, text): self.way, self.state = way, text; self.told.emit()
    def met(self, there): self.gear_ = there; self.told.emit()
    @pyqtSlot(list)
    def open(self, files):
        """WiGLE files, from the button, dropped on the window or named at the start. They are shown instead of your own data, never together with it."""
        files = [f for f in (f.toLocalFile() if isinstance(f, QUrl) else str(f) for f in files) if f]
        if files: self.say('Reading the survey'); threading.Thread(target=lambda: self.read.emit(wigle.Survey(files)), daemon=True).start()
    def unfold(self, s):
        if s.ok: self.survey = s; self.clear(); self.build()
        elif self.world is None: self.build()
        self.say(s.text if not s.ok else s.left and 'Left out: ' + s.left)
    @pyqtSlot()
    def shut(self): self.survey = None; self.say(''); self.clear(); self.build()
    def say(self, text): self.note = text; self.told.emit(); text and QTimer.singleShot(12000, lambda: self.note == text and self.say(''))
    def clear(self): self.world, self.s, self.hud_, self.labels_, self.chosen_ = None, 0.0, {}, [], {}; [g.fill((b'', b'', 0)) for g in self.geo.values()]; [s.emit() for s in (self.changed, self.told, self.counted, self.named)]
    def take(self, w):
        if w.data != (self.survey.data if self.survey else link.DATA): return  # read before something else was opened
        fly = self.mode == 'fly' and self.world is None; self.mode = 'walk' if fly else self.mode; f = self.s / self.world.length if self.world else self.s; self.world = w; self.s = (f if f <= 1 else 0) * w.length; self.heading = None; self.chosen_ = {}; self.sky_i = -1
        for k, m in w.meshes.items(): self.geo[k].fill(m)
        self.place(); self.eye_[:] = self.goal[0]; self.look_[:] = self.goal[1]
        if fly: self.go('fly')
        self.is_ = {k: w.layer == k for k in set(w.layer)}; self.changed.emit(); self.told.emit(); self.report()

    # --- movement
    def place(self):
        """Where the camera should be, from the place on the way and what was done with the mouse."""
        w = self.world; x, z, t, cx, cz = w.pose(self.s); self.here_ = (x, w.height(x, z) + 2.2, z); self.t = t; a, b = w.pose(max(self.s - 70, 0)), w.pose(min(self.s + 110, w.length)); h = math.atan2(b[3] - a[3], -(b[4] - a[4]))
        if self.heading is None: self.heading = h
        self.want = h
        if self.mode == 'above':
            c = np.array([(w.path[:, 1].min() + w.path[:, 1].max()) / 2, 0, (w.path[:, 2].min() + w.path[:, 2].max()) / 2]); far = max(np.ptp(w.path[:, 1]), np.ptp(w.path[:, 2]), 500) * .8 * self.high / 74; e = 1.0 + self.pitch * .6; y = self.yaw; self.goal = c + np.array([-math.sin(y) * math.cos(e), math.sin(e), math.cos(y) * math.cos(e)]) * far, c
        elif self.mode == 'walk':
            y = self.heading + self.yaw; back = self.high * 2.3; tilt = 1 + self.pitch; self.goal = np.array([cx - math.sin(y) * back, w.height(cx, cz) * .5 + max(self.high * tilt, 6), cz + math.cos(y) * back]), np.array([cx + math.sin(y) * back * .45, 8.0, cz - math.cos(y) * back * .45])
        else: self.goal = self.eye_.copy(), self.eye_ + 100 * np.array([math.sin(self.fly_yaw) * math.cos(self.fly_pitch), math.sin(self.fly_pitch), -math.cos(self.fly_yaw) * math.cos(self.fly_pitch)])

    @pyqtSlot(float)
    def tick(self, dt):
        w = self.world
        if w is None or w.empty: return
        dt = min(dt, .1); was = self.t; step = 42 * self.speed * dt * self.high ** .5 / 8.6
        if self.playing and self.mode != 'fly' or self.playing and self.projector:
            self.s += step
            if self.s >= w.length: self.s = 0.0 if self.projector else w.length; self.playing = self.projector; self.told.emit()
        self.move(dt)
        if self.playing and dt > 0: self.pace_ += (max(abs(self.t - was) / dt, 4) - self.pace_) * min(dt * 2, 1)
        self.around(); self.frame.emit(); self.beat += dt
        if self.beat > self.rest: self.beat = 0; self.report()
    def around(self): pass  # the flat map draws only what is near
    def move(self, dt):
        w = self.world
        if self.mode == 'fly':
            v = np.zeros(3); f, r = np.array([math.sin(self.fly_yaw), 0, -math.cos(self.fly_yaw)]), np.array([math.cos(self.fly_yaw), 0, math.sin(self.fly_yaw)])
            for k, d in (('w', f), ('s', -f), ('d', r), ('a', -r), ('e', np.array([0, 1, 0])), ('q', np.array([0, -1, 0]))): v += d * (k in self.keys)
            self.eye_ += v * dt * (60 + abs(self.eye_[1]) * 1.4) * (4 if 'shift' in self.keys else 1); self.eye_[1] = max(self.eye_[1], w.height(self.eye_[0], self.eye_[2]) + 8)  # level flight, never under the ground
        self.place(); d = (self.want - self.heading + math.pi) % (2 * math.pi) - math.pi; self.heading += d * (1 - math.exp(-dt * 1.1 * max(self.speed, 1)))
        if self.mode == 'above' and self.playing: self.yaw += dt * .03
        k = 1 - math.exp(-dt * (30 if self.mode == 'fly' else 3.2)); self.eye_ += (self.goal[0] - self.eye_) * k; self.look_ += (self.goal[1] - self.look_) * k

    # --- what is written on the screen
    @pyqtSlot(float, float)
    def sized(self, w, h): self.size = (max(w, 1), max(h, 1))
    def seen(self, p):
        """Where points of the world are on the screen: x, y, and how far in front."""
        f = self.look_ - self.eye_; f = f / np.linalg.norm(f); r = np.cross(f, [0, 1, 0]); r /= np.linalg.norm(r) + 1e-9; u = np.cross(r, f); q = np.asarray(p, float).reshape(-1, 3) - self.eye_; z = q @ f; k = self.size[1] / 2 / math.tan(math.radians(27)) / np.maximum(z, 1); return self.size[0] / 2 + (q @ r) * k, self.size[1] / 2 - (q @ u) * k, z
    def name(self, i):
        q = self.world.things[i]
        if not self.hidden: return q[1] or 'No name'
        return q[2].split(',')[0] if q[0] in ('wifi', 'cell', 'device', 'photo') else 'Moment' if q[0] == 'moment' else q[1]
    def report(self):
        w = self.world
        if w is None or w.empty: return
        now = w.end + 1 if self.all else self.t; x, y, z = self.here_; at = time.localtime(w.t0 + self.t); h = dict(date=time.strftime('%A, %B %-d', at), clock=time.strftime('%-I:%M', at), half=time.strftime('%p', at), street='' if self.hidden else w.street_at[min(int(np.searchsorted(w.path[:, 0], self.s)) // 10, len(w.street_at) - 1)])
        h['counts'] = {k: w.count(k, now) for k, *_ in LAYERS}; h['totals'] = {k: w.count(k, 1e12) for k, *_ in LAYERS}; h['db'] = 0
        if len(w.sound):
            i = int(np.clip(np.searchsorted(w.sound[:, 0], self.t), 0, len(w.sound) - 1))
            if abs(w.sound[i, 0] - self.t) < 300: h.update(db=round(float(w.sound[i, 1])), peak=round(float(w.sound[i, 2])), sound=w.sound_kind[i], tint=tint(int(sum(int(c * 255) << s for c, s in zip(intel.hue(intel.loud(w.sound[i, 1]))[:3], (16, 8, 0))))))
        d = np.hypot(w.xyz[:, 0] - x, w.xyz[:, 2] - z); ok = w.when <= now; near = ok & (d < 420)
        for k, m in self.is_.items():
            if k in ('sound', 'photo', 'words') or not self.on.get(k, True): near &= ~m
        late = np.flatnonzero(near); score = d[late] - sum(np.where(self.is_[k][late], n, 0) for k, n in (('cell', 260), ('moment', 60)) if k in self.is_) - w.xyz[late, 1] * 2.2 - 90 * np.exp(-(now - w.when[late]) / (self.pace_ * 2)); order = late[np.argsort(score)][:140]; out, used, unit = [], [], max(self.size[1] / 720, 1.35) if self.projector else 1; px, py, pz = self.seen(w.xyz[order] + [0, 3, 0]) if len(order) else ([], [], [])
        words = [(cx, cy, 34 * self.size[1] / 1.02 / cz) for cx, cy, cz in zip(*self.seen([(g['x'], 52, g['z']) for g in w.clouds if g['t'] <= now])) if 5 < cz < 700] if self.on['words'] and w.clouds else []  # a cloud of words keeps its air free
        for i, sx, sy, sz in zip(order, px, py, pz):  # not two of the same name, nor two on top of each other
            nm = self.name(int(i)); q = w.things[i]
            if (not q[1] and not self.hidden) or sz < 5 or not (0 < sx < self.size[0] and 0 < sy < self.size[1]) or any(abs(sx - c[0]) < c[2] and abs(sy - c[1]) < c[2] * .8 for c in words) or any(u[0] == nm or abs(u[2] - sy) < 21 * unit and u[1] - 8.2 * unit * len(nm) - 30 < sx < u[1] + 8.2 * unit * len(u[0]) + 30 for u in used): continue
            nm = nm if len(nm) < 27 else nm[:25].rstrip(' ,') + '\u2026'; used.append((nm, sx, sy)); out.append(dict(x=float(q[3]), y=float(q[4]) + 3, z=float(q[5]), text=nm, tint=tint(q[7]), kind=q[0]))
            if len(out) >= (9 if self.projector else 13): break
        k = min(range(len(w.moments)), key=lambda i: abs(w.moments[i]['t'] - self.t), default=-1)
        if k >= 0 and k != self.sky_i: self.sky_i = k; m, self.sky_names = w.sky(k); SMALL or self.geo['sky'].fill(m)
        if self.on['sky'] and k >= 0: out += [] if SMALL else [dict(x=float(q[3] + x), y=float(q[4]) + self.here_[1] - 3, z=float(q[5] + z), text='Aircraft' if self.hidden and q[0] == 'air' else q[1], tint=tint(intel.SKY.get(q[1].split(' ')[0], 0xC9D3E6)), kind='sky') for q in [q for q in self.sky_names if q[0] == 'air' or 'weak' not in q[2]][:28]] + [dict(x=x + 620 * a, y=self.here_[1] + 3, z=z - 620 * b, text=n, tint=tint(0xC9D3E6), kind='sky') for n, a, b in (('North', 0, 1), ('East', 1, 0), ('South', 0, -1), ('West', -1, 0))]; h['sky'] = [sum(q[0] == c for q in self.sky_names) for c in ('sat', 'air')]; good = [s[1] for s in w.moments[k]['sky'] if s[4] >= intel.ENOUGH]; n = dict(use=len(good), sky=h['sky'][0], systems=[dict(tint=tint(c), n=good.count(n), name=n) for n, c in intel.SKY.items() if n in good])
        else: n = {}
        b, a = np.searchsorted(w.sorted.get('wifi', np.zeros(0)), [self.t, self.t - 180], 'right'); h['fresh'] = int(b - a); r = ok & (d < 90) & self.is_.get('wifi', False); mix = {}
        for i in np.flatnonzero(r): c = w.things[i][7]; mix[c] = mix.get(c, 0) + 1
        n['mix'] = [dict(tint=tint(c), n=mix[c], name=n) for n, c in intel.SAFE.items() if c in mix and n != 'WEP']; n['around'] = int(r.sum()); self.hud_ = h; self.counted.emit(); same = lambda l: [(q['text'], round(q['x']), round(q['z'])) for q in l]
        if n != self.near_: self.near_ = n; self.nearby.emit()
        if same(out) != same(self.labels_): self.labels_ = out; self.named.emit()

    # --- the hands
    @pyqtSlot(float)
    def seek(self, f): self.s = min(max(f, 0), 1) * self.world.length; self.heading = None if self.mode != 'walk' else self.heading; self.report()
    @pyqtSlot()
    def play(self):
        if self.world and self.s >= self.world.length: self.s = 0.0
        self.playing = not self.playing; self.told.emit()
    @pyqtSlot(str)
    def go(self, mode):
        if mode == 'fly': d = self.look_ - self.eye_; self.fly_yaw, self.fly_pitch = math.atan2(d[0], -d[2]), math.atan2(d[1], math.hypot(d[0], d[2]))
        else: self.yaw = self.pitch = 0.0
        self.high = 74.0; self.mode = mode; self.told.emit()
    @pyqtSlot(float)
    def fast(self, by): self.speed = min(max(self.speed * by, .25), 8); self.told.emit()
    @pyqtSlot(str)
    def toggle(self, k):
        if k in self.on:
            self.on[k] = not self.on[k]
            if k == 'town': link.settings(buildings=self.on[k]); self.build()  # networks stand on roofs only while there are some; off also means nothing is fetched
        else: setattr(self, k, not getattr(self, k))
        self.chosen_ = {}; self.told.emit(); self.report()
    @pyqtSlot(bool)
    def project(self, on):
        self.projector = on; self.hidden = on
        if on: self.go('walk'); self.playing = True; self.chosen_ = {}
        self.told.emit(); self.report()
    @pyqtSlot(float, float)
    def drag(self, dx, dy):
        if self.mode == 'fly': self.fly_yaw += dx * .003; self.fly_pitch = min(max(self.fly_pitch - dy * .003, -1.5), 1.5)
        else: self.yaw += dx * .005; self.pitch = min(max(self.pitch + dy * .004, -.9), 1.6 if self.mode == 'walk' else .9)
    @pyqtSlot(float)
    def zoom(self, d): self.high = min(max(self.high * math.exp(-d * .0012), 9), 420 if self.mode == 'walk' else 120)
    @pyqtSlot(str, bool)
    def hold(self, k, down): (self.keys.add if down else self.keys.discard)(k)
    @pyqtSlot(QVector3D, QVector3D)
    def pick(self, a, b):
        """What the mouse points at: the thing closest to the line of sight."""
        w = self.world; o, d = np.array([a.x(), a.y(), a.z()]), np.array([b.x() - a.x(), b.y() - a.y(), b.z() - a.z()]); d /= np.linalg.norm(d) + 1e-9; best = (.014, -1); ok = np.flatnonzero((w.when <= (1e12 if self.all else self.t)) & np.array([self.on.get(k, True) for k in w.layer]) & (w.layer != 'sound'))
        for f in (1.0, .7, .4, .12):
            p = w.xyz[ok] * [1, f, 1] - o; along = p @ d; off = np.linalg.norm(p - along[:, None] * d, axis=1) / np.maximum(along, 1); off[along < 1] = 9
            if len(off) and off.min() < best[0]: best = (float(off.min()), int(ok[off.argmin()]))
        self.choose(best[1])
    @pyqtSlot(int)
    def choose(self, i):
        if i < 0: self.chosen_ = {}
        else: q = self.world.things[i]; self.chosen_ = dict(i=i, name=self.name(i), detail='' if self.hidden else q[2], when=time.strftime('%A %-I:%M %p', time.localtime(self.world.t0 + q[6])), tint=tint(q[7]), x=float(q[3]), y=float(q[4]), z=float(q[5]))
        self.told.emit()
    @pyqtSlot(int)
    def visit(self, i):
        """Goes to the moment and place where this was found."""
        w = self.world; q = w.things[i]; self.s = float(w.path[np.abs(w.path[:, 3] - q[6]).argmin(), 0]) + 25; self.playing = False; self.go('walk'); self.on[q[0]] = True; self.heading = None; self.choose(i); self.report()
    @pyqtSlot(float, float, float)
    def spot(self, x, z, t):
        """Goes to a place by itself, at the time it was passed."""
        w = self.world; p = w.path; self.s = float(p[(np.hypot(p[:, 1] - x, p[:, 2] - z) + np.abs(p[:, 3] - (t - w.t0)) / 60).argmin(), 0]) + 25; self.playing = False; self.go('walk'); self.heading = None; self.choose(-1); self.report()
    def remote(self, k):
        """The projector's own remote: left and right through time, up for the view from above, down back to the street."""
        if k in ('left', 'right'): self.seek(min(max(self.s / self.world.length + (.01 if k == 'right' else -.01), 0), 1)) if self.world else None
        elif k in ('up', 'down'): self.go('above' if k == 'up' else 'walk')
        elif k == 'ok': self.play()
        elif k == 'menu': self.toggle('hidden')
    @pyqtSlot()
    def sync(self): self.link.poke.set()

    # --- what qml reads
    vec = lambda p: QVector3D(*map(float, p))
    eye = pyqtProperty(QVector3D, lambda s: Deck.vec(s.eye_), notify=frame)
    def turn_(self): d = self.look_ - self.eye_; return QVector3D(math.degrees(math.atan2(d[1], math.hypot(d[0], d[2]))), -math.degrees(math.atan2(d[0], -d[2])), 0)
    turn = pyqtProperty(QVector3D, turn_, notify=frame)
    here = pyqtProperty(QVector3D, lambda s: Deck.vec(getattr(s, 'here_', (0, 0, 0))), notify=frame)
    spin, mid = pyqtProperty(float, lambda s: math.degrees(s.look_[0]), notify=frame), pyqtProperty(float, lambda s: float(s.look_[1]), notify=frame)  # for the flat map: how far it is turned, and how far down you are on it
    course = pyqtProperty(float, lambda s: math.degrees(s.heading or 0), notify=frame)
    now = pyqtProperty(float, lambda s: 1e9 if s.all else s.t, notify=frame)
    pace = pyqtProperty(float, lambda s: s.pace_, notify=frame)
    range = pyqtProperty(float, lambda s: 26000.0 if s.mode == 'above' else 1500 + max(s.eye_[1], 0) * 9, notify=frame)
    at = pyqtProperty(float, lambda s: s.s / s.world.length if s.world else 0.0, notify=frame)
    hud = pyqtProperty('QVariantMap', lambda s: s.hud_, notify=counted); near = pyqtProperty('QVariantMap', lambda s: s.near_, notify=nearby); sights = pyqtProperty('QVariantList', lambda s: s.sights_, notify=named)
    labels = pyqtProperty('QVariantList', lambda s: s.labels_, notify=named)
    chosen = pyqtProperty('QVariantMap', lambda s: s.chosen_, notify=told)
    status = pyqtProperty('QVariantMap', lambda s: dict(way='file' if s.survey else s.way, text=s.note or (s.survey.text if s.survey else s.state), survey=bool(s.survey), playing=s.playing, speed=s.speed, mode=s.mode, all=s.all, hidden=s.hidden, projector=s.projector, on=s.on), notify=told)
    layers = pyqtProperty('QVariantList', lambda s: [dict(key=k, name=n, tint=tint(c)) for k, n, c in LAYERS], constant=True)
    credit = pyqtProperty(str, lambda s: town.CREDIT, constant=True)
    gear = pyqtProperty('QVariantList', lambda s: s.gear_, notify=told)  # devices on USB besides the phone
    empty = pyqtProperty(bool, lambda s: s.world is None or s.world.empty, notify=changed)
    loading = pyqtProperty(bool, lambda s: s.world is None, notify=changed)
    def line_(self):
        w = self.world
        if w is None: return {}
        c = intel.hue(intel.loud(w.line['db'])); top = np.percentile(w.line['new'][w.line['new'] > 0], 97) if (w.line['new'] > 0).any() else 1; ticks, last = [], ''
        for f, t in zip(np.linspace(0, 1, len(w.line['t'])), w.line['t']):
            q = time.strftime('%-I %p' if w.end < 2 * 86400 else '%b %-d', time.localtime(w.t0 + t))
            if q != last and (not ticks or f - ticks[-1]['f'] > .05): ticks.append(dict(f=float(f), text=q))
            last = q
        return dict(db=intel.loud(w.line['db']).tolist(), tint=[tint(int(a * 255) << 16 | int(b * 255) << 8 | int(d * 255)) for a, b, d, _ in c], new=np.clip(w.line['new'] / top, 0, 1).tolist(), ticks=ticks[1:], cuts=[a / w.length for a, _ in w.trip_at[1:]])
    line = pyqtProperty('QVariantMap', line_, notify=changed)
    pictures = pyqtProperty('QVariantList', lambda s: [dict(p, url=QUrl.fromLocalFile(p['path']).toString() if p['path'] else '', when=time.strftime('%b %-d, %-I:%M %p', time.localtime(s.world.t0 + p['t'])), placed=p['x'] is not None, x=p['x'] or 0.0, z=p['z'] or 0.0) for p in s.world.pictures if p['kind'] != 'screen'] if s.world else [], notify=changed)
    clouds = pyqtProperty('QVariantList', lambda s: [dict(x=g['x'], z=g['z'], t=g['t'], place=g['place'][0] if g['place'] else '', words=[dict(text=g['said'].get(w, w), also=w if w in g['said'] else '', theme=h, n=n, x=x, y=y, size=round(z * 10)) for w, h, n, x, y, z in g['laid']], low=min((q[4] for q in g['laid']), default=0)) for g in s.world.clouds] if s.world else [], notify=changed)


def picture(win, path, done=lambda: None):
    """Saves what the window shows, with the next picture it draws. Not grabWindow(): that waits for flat.py, which in turn waits for whoever called."""
    g = win.contentItem().grabToImage(); g.ready.connect(lambda: (g.image().convertToFormat(QImage.Format.Format_RGB32).save(str(path)), done()))


def finger(win, deck, roam, what, x, y, n=0):
    """What a hand does, on the wall, in front of the webcam or with the band, as if it were the mouse. `n`: how far the wheel turns."""
    if what in ('zoom', 'caliper'): far = what == 'caliper'; return roam.pull(x * roam.deep / 1.05 if far else x) if win.property('page') == 'explore' and roam.ready else deck.zoom(x * (3000 if far else 900))  # the caliper goes from all the way out to all the way in with one spread of the fingers
    s = win.property('stagePlace'); p = QPointF(s.x() + min(max(x, 0), 1) * s.width(), s.y() + min(max(y, 0), 1) * s.height()); T, B = QEvent.Type, Qt.MouseButton
    if what == 'wheel': return QGuiApplication.sendEvent(win, QWheelEvent(p, win.mapToGlobal(p), QPoint(), QPoint(0, round(n)), B.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False))
    kind, one, all_ = {'hover': (T.MouseMove, B.NoButton, B.NoButton), 'down': (T.MouseButtonPress, B.LeftButton, B.LeftButton), 'move': (T.MouseMove, B.NoButton, B.LeftButton), 'up': (T.MouseButtonRelease, B.LeftButton, B.NoButton)}[what]
    QGuiApplication.sendEvent(win, QMouseEvent(kind, p, p, win.mapToGlobal(p), one, all_, Qt.KeyboardModifier.NoModifier))


def main():
    if '--mcp' in sys.argv[1:]: import mcp; return mcp.serve()  # an agent asks; no window
    p = argparse.ArgumentParser(); p.add_argument('files', nargs='*', help='WiGLE files (.csv, .csv.gz) to look at instead of your own data'); p.add_argument('--projector', action='store_true', help='start in projector mode'); p.add_argument('--offline', action='store_true', help='show what is here, fetch nothing'); p.add_argument('--at', type=float, default=0.0); p.add_argument('--mode', default='walk'); p.add_argument('--shot', help='save a picture of the window after some seconds and quit'); p.add_argument('--after', type=float, default=6); p.add_argument('--size', default='1440x900'); p.add_argument('--do', default='', help='for tests: python run on `deck` before the picture'); a = p.parse_args()
    os.environ.setdefault('QSG_RHI_BACKEND', 'metal' if sys.platform == 'darwin' else ''); app = QGuiApplication(sys.argv[:1]); app.setApplicationName('Astrid Deck'); QGuiApplication.instance().setApplicationDisplayName('Astrid Deck'); app.setDesktopFileName('astrid-deck')
    from PyQt6.QtGui import QSurfaceFormat
    if SMALL: f = QSurfaceFormat(); f.setRenderableType(QSurfaceFormat.RenderableType.OpenGLES); f.setVersion(2, 0); QSurfaceFormat.setDefaultFormat(f)  # all that the CardputerZero's graphics can do
    else: QSurfaceFormat.setDefaultFormat(QQuick3D.idealSurfaceFormat(4))
    for f in ('SchibstedGrotesk.ttf', 'JetBrainsMono-Regular.ttf'): QFontDatabase.addApplicationFont(str(HERE / 'fonts' / f))
    if not a.shot: sys.excepthook = traceback.print_exception  # one small mistake is written to the terminal; without this Qt would end the whole app
    app.setFont(QFont('Schibsted Grotesk')); deck = (flat.flat(Deck) if SMALL else Deck)(a.at, not a.offline, a.files); deck.mode = a.mode; e = QQmlApplicationEngine(); c = e.rootContext(); c.setContextProperty('deck', deck); m = mind.Mind(deck); c.setContextProperty('mind', m); y = eyes.Eyes(); c.setContextProperty('eyes', y); n = lens.Lens(deck); c.setContextProperty('lens', n); m.events = y.events; y.noted.connect(m.stale); app.aboutToQuit.connect(y.close); z = nebula.Nebula(); c.setContextProperty('neb', z); e.addImageProvider('wall', nebula.Provider(z)); z.key = deck.remote; app.aboutToQuit.connect(z.over.set); app.aboutToQuit.connect(z.close); a.shot or SMALL or threading.Thread(target=z.stay, daemon=True).start(); W, H = map(int, a.size.split('x')); c.setContextProperty('startSize', [W, H]); c.setContextProperty('testing', bool(a.shot)); c.setContextProperty('small', SMALL)
    x = explore.Explore(deck, m, *([None] * 2 if SMALL else [Geo(), Geo()])); c.setContextProperty('explore', x); app.aboutToQuit.connect(x.stop); b = band.Band(z, None, None, None, None); c.setContextProperty('band', b); app.aboutToQuit.connect(lambda: b.use(False))
    for k, g in dict(deck.geo, dots=x.dots, roads=x.roads).items(): SMALL or c.setContextProperty('geo_' + k, g)
    if SMALL: qmlRegisterType(flat.Paint, 'Flat', 1, 0, 'Paint')
    e.load(QUrl.fromLocalFile(str(HERE / 'qml/Main.qml')))
    if not e.rootObjects(): return 1
    wall = e.rootObjects()[0]; z.act = x.act = lambda *a: finger(wall, deck, x, *a); z.want = lambda p: p in ('world', 'search', 'patterns', 'cameras', 'explore') and wall.setProperty('page', p); b.act, b.page, b.turn, b.back = x.act, lambda: wall.property('page'), lambda p: wall.setProperty('page', p), lambda: QMetaObject.invokeMethod(wall, 'back'); told = live.Live(z, deck, m, y, wall.property('view'), LAYERS)
    # one thing steers the deck at a time: what was switched on last. The band may stay the TV's remote meanwhile
    ours = lambda: b.server and b.target == 'deck'; x.turned.connect(lambda: x.proc and (ours() and b.use(False), z.touching and z.hands(False))); z.changed.connect(lambda: z.touching and (ours() and b.use(False), x.proc and x.hands(False))); b.changed.connect(lambda: ours() and (x.proc and x.hands(False), z.touching and z.hands(False)))
    if a.projector: e.rootObjects()[0].setProperty('projecting', True)
    if SMALL:  # what was needed only for a moment, such as for making shaders, goes back to the device; and a stop from outside is a proper end, so that the finished shaders are kept for the next start
        import ctypes, signal; signal.signal(signal.SIGTERM, lambda *_: app.quit()); tidy = QTimer(); tidy.timeout.connect(lambda: ctypes.CDLL(None).malloc_trim(0)); tidy.start(10000)
    if os.environ.get('DECK_ASK'): import remote; steer = remote.Remote(os.environ['DECK_ASK'], wall, deck, m, x, LAYERS, x.act, picture)
    desk = None
    if DESK: import station; steer.desk = desk = station.Station(deck, m, wall, steer, n); c.setContextProperty('station', desk); wall.setProperty('desk', True)
    if a.shot:
        win = e.rootObjects()[0]; k = [0]; win.frameSwapped.connect(lambda: k.__setitem__(0, k[0] + 1)); t0 = [0, 0]
        QTimer.singleShot(int(a.after * 500), lambda: (exec(a.do, dict(deck=deck, win=win, mind=m, eyes=y, neb=z, roam=x, band=b, desk=desk, lens=n)), t0.__setitem__(slice(None), [time.time(), k[0]])))
        QTimer.singleShot(int(a.after * 1000), lambda: (print(f'{(k[0] - t0[1]) / (time.time() - t0[0]):.0f} pictures a second'), picture(win, a.shot, app.quit) if SMALL else (win.grabWindow().save(a.shot), app.quit())))
    code = app.exec()
    if SMALL: sys.stdout.flush(); os._exit(code)  # everything is put away by now; taking the window apart piece by piece would wait for flat.py forever
    return code


if __name__ == '__main__': sys.exit(main())
