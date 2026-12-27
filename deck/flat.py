"""The map of the CardputerZero: flat and in colours, seen straight from above. Its graphics chip gets plain triangles and no 3D at all; on a computer the same world stands in 3D (qml/Scene.qml)."""
import ctypes, math, time

import numpy as np
from PyQt6.QtCore import pyqtSlot
from PyQt6.QtQuick import QQuickItem, QSGGeometry, QSGGeometryNode, QSGNode, QSGVertexColorMaterial

CORNER = np.dtype([('at', '<f4', 2), ('tint', 'u1', 4)])  # just what QSGGeometry.ColoredPoint2D is
# streets, water and parks by kind, as the phone stores them: half as wide as this in metres, never thinner than this in pixels, colour
LOOK = [(9, 1.5, 0x8E99B3), (6.5, 1.1, 0x6C7790), (4.5, .8, 0x566076), (3, .5, 0x3F485A), (1.2, .4, 0x453B55), (2.2, .6, 0x1D5B86), (2.0, .6, 0x2472A6), (1.4, .5, 0x1F6240)]
GEM, SQUARE = np.array([(0, -1), (1, 0), (0, 1), (0, -1), (0, 1), (-1, 0)], np.float32), np.array([(-1, -1), (1, -1), (1, 1), (-1, -1), (1, 1), (-1, 1)], np.float32)
ROUND = np.array([p for k in range(6) for p in ((0, 0), (math.sin(k * math.pi / 3), math.cos(k * math.pi / 3)), (math.sin((k + 1) * math.pi / 3), math.cos((k + 1) * math.pi / 3)))], np.float32)
SIZE = dict(wifi=5, device=3.4, moment=4.6, cell=8, photo=5)  # pixels from the middle to the edge


def ink(c, a=1.0):
    """0xRRGGBB as the chip wants it, already dimmed by how clear it is."""
    c = np.atleast_1d(np.asarray(c, np.int64)); return (np.stack([c >> 16 & 255, c >> 8 & 255, c & 255, np.full(c.shape, 255)], -1) * np.broadcast_to(a, c.shape)[:, None]).astype(np.uint8)
def stamp(shape, at, size, tint):
    """The same shape at many places."""
    v = np.empty((len(at), len(shape)), CORNER); v['at'] = np.asarray(at, np.float32)[:, None] + shape * np.broadcast_to(np.asarray(size, np.float32), len(at))[:, None, None]; v['tint'] = tint[:, None]; return v.ravel()
def strip(p, side, go, half, tint):
    """Bands from each point in `go` to the one after it. half and tint: one for each of `go`."""
    h = np.broadcast_to(half, len(go))[:, None].astype(np.float32); a, b, s, t = p[go], p[go + 1], side[go] * h, side[go + 1] * h; v = np.empty((len(go), 6), CORNER); v['at'] = np.stack([a - s, a + s, b - t, a + s, b + t, b - t], 1); v['tint'] = tint[:, None]; return v.ravel()
def sides(p):
    d = np.gradient(p, axis=0) if len(p) > 1 else np.zeros_like(p); return (np.stack([-d[:, 1], d[:, 0]], -1) / (np.hypot(d[:, 0], d[:, 1])[:, None] + 1e-6)).astype(np.float32)


class Sheets:
    """What does not change: the streets, and the ground coloured by how loud it was. Made once from the shapes of intel.World (cook.py)."""
    def __init__(self, m):
        v, i = np.frombuffer(m['streets'][0], np.float32).reshape(-1, 11), np.frombuffer(m['streets'][1], np.uint32); a, b = v[0::2][:, [0, 2]], v[1::2][:, [0, 2]]; s = b - a
        self.p, self.side, self.kind, self.go = (a + b) / 2, s / (np.hypot(s[:, 0], s[:, 1])[:, None] + 1e-6), np.clip(np.round(8 - (v[0::2, 1] - .05) / .02), 0, 7).astype(np.uint8), (i[0::6] // 2).astype(np.int32)
        v = np.frombuffer(m['sound'][0], np.float32).reshape(-1, 11); tint = lambda a: (np.concatenate([a[:, :3], np.ones((len(a), 1))], 1) * a[:, 3:] * 255 * .26).astype(np.uint8); self.near = v[:, [0, 2]].copy(), tint(v[:, 3:7]), v[:, 7].astype(np.float64)
        q, k = np.unique(np.round(self.near[0] / 48).astype(np.int64), axis=0, return_inverse=True); k = k.ravel(); n = np.bincount(k, minlength=len(q)); t = np.full(len(q), 1e12); np.minimum.at(t, k, self.near[2])  # the same for the whole map, in larger squares
        self.far = (q * 48).astype(np.float32), tint(np.stack([np.bincount(k, v[:, c], len(q)) / np.maximum(n, 1) for c in (3, 4, 5, 6)], -1).reshape(-1, 4)), t


class Paint(QQuickItem):
    """A sheet with coloured triangles on it. The chip counts to 65,535 corners; what is more goes on another sheet on top."""
    MOST = 65532
    def __init__(self, parent=None): super().__init__(parent); self.setFlag(QQuickItem.Flag.ItemHasContents); self.v, self.fresh, self.more = np.empty(0, CORNER), True, None
    def fill(self, *v):
        v = np.ascontiguousarray(np.concatenate(v) if len(v) != 1 else v[0]); self.v, self.fresh = v[:self.MOST], True; self.update()
        if len(v) > self.MOST and not self.more: self.more = Paint(self)
        if self.more: self.more.fill(v[self.MOST:])
    def updatePaintNode(self, node, _):
        if node is None:
            node, g, m = self.keep = QSGGeometryNode(), QSGGeometry(QSGGeometry.defaultAttributes_ColoredPoint2D(), 0), QSGVertexColorMaterial()  # whoever hangs up the sheet keeps it, and with it these, until the next one
            g.setDrawingMode(4); node.setGeometry(g); node.setMaterial(m); self.fresh = True  # 4: triangles
        if self.fresh:
            g = self.keep[1]; g.allocate(len(self.v)); self.fresh = False
            if len(self.v): ctypes.memmove(int(g.vertexData()), self.v.ctypes.data, self.v.nbytes)
            node.markDirty(QSGNode.DirtyStateBit.DirtyGeometry)
        return node


def cloud(x):
    """The Explore screen (explore.py): its points, drawn again while they change places and when coming closer would make them too large."""
    K, morph = x.base * math.exp(x.z), x.mix < 1
    if not morph and x.drawn and .85 < x.drawn / K < 1.18: return
    x.drawn = None if morph else K; n = np.arange(len(x.xy)); on = x.old[1] + (x.there.astype(float) - x.old[1]) * x.mix if morph else x.there; i = np.flatnonzero(on > .02); x.paper['dots'].fill(stamp(GEM, x.where(n)[i], x.dot / K, (x.ink[i] * np.asarray(on, float)[i, None]).astype(np.uint8)))
    if x.way == 'places' and not morph and 'roads' in x.paper: sh = x.b.w.sheets; look = np.array(LOOK)[sh.kind[sh.go]]; x.paper['roads'].fill(strip(sh.p, sh.side, sh.go, np.maximum(look[:, 0], look[:, 1] / (K * x.scale[2])), ink(look[:, 2], .8)))


def flat(Deck):
    """The Deck of app.py, looking straight down. `eye` is the middle of the picture and, as its height, how many metres fit from top to bottom."""
    class Flat(Deck):
        def __init__(self, *a): self.paper, self.old, self.trail = {}, {}, None; super().__init__(*a)
        @pyqtSlot(QQuickItem, str)
        def hang(self, sheet, name): self.paper[name] = sheet; self.old = {}
        def take(self, w):
            if not w.empty: p = w.path[:, 1:3].astype(np.float32); ends = np.array([b for _, b in w.trip_at]); trip = np.searchsorted(ends, w.path[:, 0] - 1); self.trail = p, sides(p), np.flatnonzero(trip[:-1] == trip[1:]), w.path[:, 3]
            self.tints, self.old = np.array([q[7] for q in w.things], np.int64), {}; self.rest, self.box = .4, (w.path[:, 1:3].min(0), w.path[:, 1:3].max(0)); super().take(w); self.all_sights = [dict(q, kind='photo') for q in self.pictures if q['placed']] + [dict(q, kind='words', words=q['words'][:3]) for q in self.clouds]
        def place(self):
            w = self.world; x, z, self.t, *_ = w.pose(self.s); self.here_ = x, 0.0, z; a, b = w.pose(max(self.s - 70, 0)), w.pose(min(self.s + 110, w.length)); self.want = math.atan2(b[3] - a[3], -(b[4] - a[4])); self.heading = self.want if self.heading is None else self.heading
            if self.mode == 'above': lo, hi = self.box; (x, z), (a, b) = (lo + hi) / 2, hi - lo; self.goal = np.array([x, max(b, a * self.size[1] / self.size[0], 500) * 1.4 * self.high / 74, z]), np.array([0, .5, 0])
            elif self.mode == 'walk': self.goal = np.array([x, self.high * 4.9, z]), np.array([self.heading + self.yaw, .6, 0])
            else: self.goal = self.eye_.copy(), np.array([0, .5, 0])
        def move(self, dt):
            on = lambda k: k in self.keys
            if self.mode == 'fly': self.eye_[[0, 2]] += np.array([on('d') - on('a'), on('s') - on('w')]) * dt * self.eye_[1] * (2.4 if on('shift') else .6); self.eye_[1] = self.tall(self.eye_[1] * math.exp((on('e') - on('q')) * dt * 1.2))
            self.place(); near = lambda d: (d + math.pi) % (2 * math.pi) - math.pi; self.heading += near(self.want - self.heading) * (1 - math.exp(-dt * 1.1 * max(self.speed, 1))); k = 1 - math.exp(-dt * 3.2)
            g, l = self.goal; self.eye_[[0, 2]] += (g[[0, 2]] - self.eye_[[0, 2]]) * k; self.eye_[1] *= math.exp(math.log(g[1] / max(self.eye_[1], 1)) * k); self.look_ += [near(l[0] - self.look_[0]) * k, (l[1] - self.look_[1]) * k, 0]
        def tall(self, m): return min(max(m, 40), 60000)
        def seen(self, p): q = np.asarray(p, float).reshape(-1, 3); x, z, k, c, s = q[:, 0] - self.eye_[0], q[:, 2] - self.eye_[2], self.size[1] / max(self.eye_[1], 1), math.cos(self.look_[0]), math.sin(self.look_[0]); return self.size[0] / 2 + (x * c + z * s) * k, self.size[1] * self.look_[1] + (z * c - x * s) * k, np.full(len(q), 50.0)
        @pyqtSlot(str)
        def go(self, mode): self.yaw = self.pitch = 0.0; self.high, self.mode = 74.0, mode; self.told.emit()
        @pyqtSlot(float, float)
        def drag(self, dx, dy):
            if self.mode != 'fly': self.go('fly')  # whoever moves the map by hand does not want it to run away
            k, c, s = self.eye_[1] / self.size[1], math.cos(self.look_[0]), math.sin(self.look_[0]); self.eye_[[0, 2]] -= np.array([dx * c - dy * s, dx * s + dy * c]) * k
        @pyqtSlot(float)
        def zoom(self, d):
            if self.mode == 'fly': self.eye_[1] = self.tall(self.eye_[1] * math.exp(-d * .0012))
            else: super().zoom(d)

        def report(self):
            """Also which pictures and words are to be seen, so that the others cost nothing."""
            super().report(); (x, tall, z), now = self.eye_, 1e12 if self.all else self.t; far = tall * self.size[0] / self.size[1]; see = [q for q in getattr(self, 'all_sights', []) if tall < 1100 and self.on[q['kind']] and q['t'] <= now and abs(q['x'] - x) < far and abs(q['z'] - z) < far]
            if see != self.sights_: self.sights_ = see; self.named.emit()
        def around(self):
            """Draws what the picture shows and a little more, and again only when that is no longer enough; one sheet at a time, so that no picture takes long."""
            w, P = self.world, self.paper
            if len(P) < 3 or not hasattr(w, 'sheets'): return
            (x, tall, z), (W, H), sh = self.eye_, self.size, w.sheets; px = tall / H; c = np.array([x, z]); r = math.hypot(W, H) / 2 * px; now = w.end + 1 if self.all else self.t; whole = px > 2.2; inside = lambda p: (np.abs(p - c) < r * 1.35).all(1)
            def due(name, on=None, at=0, every=0, k=1.25):  # the picture left it, something was switched, or time went on
                o, clock = self.old.get(name), time.monotonic()
                if o and np.hypot(*(o[0] - c)) < r * .3 and 1 / k < o[1] / tall < k and o[2] == on and (o[3] == at or clock - o[4] < every): return False
                self.old[name] = c, tall, on, at, clock; return True
            if due('streets', whole, k=2 if whole else 1.25):
                go = sh.go[inside(sh.p[sh.go])]; k = sh.kind[go]; look = np.array(LOOK)
                if whole: go = go[k != 4]; k = k[k != 4]  # no footpaths from so far
                o = np.argsort(-k.astype(np.int8), kind='stable'); go, k = go[o], k[o]; P['streets'].fill(strip(sh.p, sh.side, go, np.maximum(look[k, 0], look[k, 1] * px), ink(look[k, 2])))
            elif due('ground', self.on['sound'], now, 2 if whole else .7):
                at, col, t = sh.far if whole else sh.near; on = inside(at) & (t <= now) if self.on['sound'] else np.zeros(len(at), bool); P['ground'].fill(stamp(SQUARE, at[on], 24 if whole else 4, col[on]))
            elif due('finds', tuple(self.on.values()), now, 1.2 if whole else .35): P['finds'].fill(*self.finds(c, px, now, whole, inside))
        def finds(self, c, px, now, whole, inside):
            w = self.world; p, side, go, t = self.trail; go = go[inside(p[go])]; go = go[::4] if whole else go; been = t[go] <= now; gold = np.where(been[:, None], ink(0xD8B56A), ink(0x5A5140, .7)); out = [stamp(SQUARE, p[go], 1.3 * px, gold) if whole else strip(p, side, go, 1.5 * px, gold)]  # the way: gold where you have been
            for kind in ('device', 'wifi', 'cell', 'photo') if whole else ('device', 'wifi', 'moment', 'cell'):
                if not self.on[kind] or kind not in self.is_: continue
                i = np.flatnonzero(self.is_[kind] & (w.when <= now)); at = w.xyz[i][:, [0, 2]]; k = inside(at); i, at = i[k], at[k]
                if whole and kind in ('wifi', 'device'):  # many fall together: one mark for each small square, larger the more there are
                    g, m = 7 * px, 420; q = np.floor((at - c) / g).astype(np.int64) + m // 2; key = np.clip(q[:, 0], 0, m - 1) * m + np.clip(q[:, 1], 0, m - 1); n = np.bincount(key, minlength=m * m); last = np.zeros(m * m, np.int64); last[key] = i; key = np.flatnonzero(n)
                    out.append(stamp(SQUARE, (np.stack([key // m, key % m], -1) - m // 2 + (.3 if kind == 'wifi' else .75)) * g + c, np.minimum(.9 + .55 * np.sqrt(n[key]), 3.2) * px, ink(self.tints[last[key]], .85))); continue
                new = 1 + 1.3 * np.exp(-(now - w.when[i]) / min(self.pace_ * .8, 90)) if not self.all else 1; out.append(stamp(dict(device=ROUND, moment=ROUND).get(kind, GEM), at, SIZE[kind] * (.6 if whole else 1) * px * new, ink(self.tints[i])))
                if kind in ('moment', 'cell'): out.append(stamp(GEM if kind == 'cell' else ROUND, at, SIZE[kind] * (.33 if whole else .55) * px, ink(np.full(len(at), 0x07090D))))  # hollow
            return out
    return Flat


if __name__ == '__main__':  # DECK_SMALL is not needed: only the counting is checked here, on made-up shapes
    import sys
    from PyQt6.QtCore import QObject
    from PyQt6.QtGui import QGuiApplication
    app = QGuiApplication([*sys.argv, '-platform', 'offscreen']); near = lambda a, b: np.allclose(np.asarray(a, float), b, atol=.01)
    assert CORNER.itemsize == 12 and ink(0xFF8000, .5).tolist() == [[127, 64, 0, 127]]
    p = np.array([(0, 0), (10, 0), (10, 10)], np.float32); v = strip(p, sides(p), np.array([0]), 2, ink(0xFFFFFF)); assert len(v) == 6 and near(sorted(set(v['at'][:2, 0])), [0]) and near(np.abs(v['at'][:2, 1]), 2)
    street = np.zeros((4, 11), np.float32); street[:, 0], street[:, 2], street[:, 1] = (0, 0, 50, 50), (-3, 3, -3, 3), .05 + .02 * 6  # kind 2, 50 m eastwards
    noise = np.zeros((2, 11), np.float32); noise[:, 0], noise[:, 3:7], noise[:, 7] = (0, 8), 1, (5, 9)
    s = Sheets(dict(streets=(street.tobytes(), np.array([0, 1, 2, 1, 3, 2], np.uint32).tobytes(), 4), sound=(noise.tobytes(), b'', 2))); assert near(s.p, [(0, 0), (50, 0)]) and s.kind.tolist() == [2, 2] and s.go.tolist() == [0] and near(np.abs(s.side), [(0, 1), (0, 1)]) and len(s.far[0]) == 1 and s.far[2][0] == 5
    q = Paint(); q.fill(np.zeros(Paint.MOST + 9, CORNER)); assert len(q.v) == Paint.MOST and len(q.more.v) == 9; q.fill(np.zeros(3, CORNER)); assert len(q.v) == 3 and len(q.more.v) == 0
    d = flat(QObject)(); d.size, d.eye_, d.look_, d.mode = (1000, 500), np.array([10., 100, 20]), np.array([0, .5, 0]), 'fly'; at = lambda x, z: [float(k[0]) for k in d.seen((x, 0, z))[:2]]
    assert near(at(10, 20), (500, 250)) and near(at(20, 20), (550, 250)) and near(at(10, 10), (500, 200)); d.look_[0] = math.pi / 2; assert near(at(20, 20), (500, 200))  # going east, east is up
    d.look_[0] = .7; a = at(33, 4); d.drag(40, -25); assert near(at(33, 4), (a[0] + 40, a[1] - 25))  # what lies under the finger stays under it
    print('flat ok')
