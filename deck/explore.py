"""The Explore screen: everything collected as one space of points. A lens under the hand spreads them, and what comes near grows from a point to a name to all that is known.
Four arrangements flow into each other: by kind, by likeness of names, by place, by time. The points themselves are moved by the graphics chip (qml/dots.vert), with the same sums as `bend` here."""
import json, math, struct, subprocess, sys, threading, time
from collections import Counter

import numpy as np
from PyQt6.QtCore import QObject, QUrl, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtQuick import QQuickItem

import brain, link, nebula, touch
from mind import dressed

ONE = {'wifi': 'Wi-Fi network', 'cell': 'Mobile tower', 'device': 'Bluetooth device', 'sound': 'Sound', 'moment': 'Moment', 'photo': 'Photo', 'words': 'Words', 'camera': 'Camera event'}
WAYS = [('kinds', 'Kinds'), ('alike', 'Alike'), ('places', 'Places'), ('time', 'Time')]
WIDE = 1.6  # every arrangement fits into 1.6 by 1
GOLD = math.pi * (3 - 5 ** .5)
MORPH, POOL = 1.6, 44  # seconds from one arrangement to the next; names that can be on the screen at once


# --- the arrangements: where each thing is, whether it is there at all, and what is written: (text, x, y, radius, how many)
def spiral(n): k = np.arange(n); r = np.sqrt(k + .5); return np.stack([r * np.cos(k * GOLD), r * np.sin(k * GOLD)], -1)
def fit(p, *more):
    """Into the frame, middle to middle."""
    lo, hi = np.percentile(p, [0, 100], axis=0); s = min(WIDE / max(hi[0] - lo[0], 1e-9), 1 / max(hi[1] - lo[1], 1e-9)); mid = (lo + hi) / 2; return ((np.asarray(q, float).reshape(-1, 2) - mid) * s for q in (p, *more)), s
def kinds(b):
    """A disc for each kind. Inside it rings of one colour, and names in the order of the alphabet around the ring."""
    xy, discs = np.zeros((len(b.rows), 2)), []; big = math.sqrt(len(b.rows)) / 92; name = lambda k, x, y, r: (x - 2.3 * len(brain.KIND[k]) * big - 9 * big, y - r - 11 * big, x + 2.3 * len(brain.KIND[k]) * big + 9 * big, y - r)  # the room its title takes
    def clear(k, x, y, r, d): cut = lambda q, x, y, r: math.hypot(x - min(max(x, q[0]), q[2]), y - min(max(y, q[1]), q[3])) < r; a, c = name(k, x, y, r), name(d[0], *d[2:]); return math.hypot(x - d[2], y - d[3]) > d[4] + r - .01 and not cut(a, *d[2:]) and not cut(c, x, y, r) and (a[0] > c[2] or a[2] < c[0] or a[1] > c[3] or a[3] < c[1])
    for k, n in Counter(b.kind.tolist()).most_common():
        i = np.flatnonzero(b.kind == k); rows = b.rows; often = Counter(rows[j]['tint'] for j in i); p = spiral(n)
        if len(often) > 12: xy[i[np.argsort(-np.nan_to_num(b.val['loud'][i]), kind='stable')]] = p  # sounds: the loudest in the middle
        else:
            i, a = sorted(i, key=lambda j: -often[rows[j]['tint']]), 0; turn = np.arctan2(p[:, 0], -p[:, 1])
            for c, m in often.most_common(): ring = np.array(sorted(i[a:a + m], key=lambda j: (rows[j]['name'] == 'No name', rows[j]['name'].lower()))); xy[ring] = p[a + np.argsort(turn[a:a + m])]; a += m
        r = math.sqrt(n) + 5; spots = [(0.0, 0.0)] if not discs else [(x + (q + r + g) * math.cos(v), y + (q + r + g) * math.sin(v)) for _, _, x, y, q in discs for g in (0, 12 * big, 30 * big) for v in np.linspace(0, 2 * math.pi, 73)]
        x, y = min((s for s in spots if all(clear(k, *s, r, d) for d in discs)), key=lambda s: math.hypot(s[0] / 2.2, s[1])); discs.append((k, n, x, y, r)); xy[b.kind == k] += x, y
    (xy, at), s = fit(np.concatenate([xy, [(x + a * r, y + c * (r + 4)) for *_, x, y, r in discs for a, c in ((1, 0), (-1, 0), (0, 1), (0, -1))]]), [(x, y) for *_, x, y, _ in discs])
    return xy[:len(b.rows)], np.ones(len(b.rows), bool), [dict(text=brain.KIND[k], n=n, x=x, y=y - (r - 3) * s, cy=y, r=r * s) for (k, n, _, _, r), (x, y) in zip(discs, at)]
def alike(b):
    """The map of likenesses, with those it left out next to the one on it most like them."""
    every, near = getattr(b, 'near', ([], [])); m = b.map; xy, there = np.zeros((len(b.rows), 2)), np.zeros(len(b.rows), bool)
    if not m: return xy, there, []
    p = np.stack([m['x'], m['y']], -1); turn = Counter()
    for j, n in zip(every, near): k = turn[n]; turn[n] += 1; xy[j] = p[n] + .0024 * math.sqrt(k) * np.array([math.cos(k * GOLD), math.sin(k * GOLD) * WIDE]); there[j] = True
    (at, g), _ = fit(xy[there] * (WIDE, 1), [(q['x'] * WIDE, q['y']) for q in m['groups']]); xy[there] = at
    return xy, there, [dict(text=q['name'], n=q['n'], x=x, y=y, cy=y, r=.05) for q, (x, y) in zip(m['groups'], g)]
def places(b):
    """The map, north up; the few things far away lie outside the first view. Also gives what turns metres into it, for the streets below."""
    w = b.w; p = np.array([(w.things[r['i']][3], w.things[r['i']][5]) if r['i'] >= 0 else (r['x'], r['z']) for r in b.rows], float); had = Counter()
    for j, k in enumerate(map(tuple, np.round(p))): n = had[k]; had[k] += 1; p[j] += 2.2 * math.sqrt(n) * np.array([math.cos(n * GOLD), math.sin(n * GOLD)])  # not one upon the other
    names = [(n, 1 << 20, x, z) for n, x, z in getattr(w, 'places', [])]
    if getattr(w, 'named', None): b.street(0, 0); d, i = b.tree.query(p); who = b.who[i]; names += [(w.named[k][0], int(m), *np.median(p[(who == k) & (d < 80)], 0)) for k, m in Counter(who[d < 80].tolist()).most_common(160)]
    one = {}; [one.setdefault(n[0], n) for n in names]; names = list(one.values()); lo, hi = np.percentile(p, [5, 95], axis=0); wide = np.maximum(hi - lo, 50) * .15; lo, hi = lo - wide, hi + wide; s = min(WIDE / (hi[0] - lo[0]), 1 / (hi[1] - lo[1])); mid = (lo + hi) / 2
    return (p - mid) * s, np.ones(len(p), bool), [dict(text=n, n=0 if c == 1 << 20 else c, x=(x - mid[0]) * s, y=(z - mid[1]) * s, cy=(z - mid[1]) * s, r=.02) for n, c, x, z in names], (*mid, s)
def when(b):
    """A lane for each kind, time from left to right; hours with much in them get more room, those without anything next to none."""
    slot = (b.t // 600).astype(int); u, at, many = np.unique(slot, return_inverse=True, return_counts=True); at = at.ravel(); room = .3 + np.sqrt(many / many.max()); col = np.concatenate([[0], np.cumsum(room + .3 * np.minimum(np.diff(u, append=u[-1] + 1) - 1, 2))]); x = (col[at] + (b.t / 600) % 1 * room[at]) / col[-1]; col = col[:-1] / col[-1]; order = [k for k in brain.KIND if (b.kind == k).any()]; s = .02
    while True:  # as large as they fit
        bins = max(int(WIDE / s), 1); c = np.minimum((x * bins).astype(int), bins - 1); high, stack = {}, np.zeros(len(x), int)
        for k in order:
            i = np.flatnonzero(b.kind == k); i = i[np.lexsort((b.t[i], c[i]))]; first = np.concatenate([[True], np.diff(c[i]) > 0]); start = np.maximum.accumulate(np.where(first, np.arange(len(i)), 0)); stack[i] = np.arange(len(i)) - start; high[k] = stack[i].max() + 1
        if s * sum(h + 7 for h in high.values()) <= 1 or s < .0004: break
        s *= .93
    xy = np.zeros((len(x), 2)); xy[:, 0] = (c + .5) * s - WIDE / 2; y, words = -s * sum(h + 7 for h in high.values()) / 2, []
    for k in order: y += s * (high[k] + 7) / 2; i = b.kind == k; xy[i, 1] = y + ((stack[i] + 1) // 2) * np.where(stack[i] % 2, 1, -1) * s; words.append(dict(text=brain.KIND[k], n=int(i.sum()), x=-WIDE / 2, y=y, cy=y, r=.1, stick='x')); y += s * (high[k] + 7) / 2
    last = day = ''
    for q, v in zip(u, col):
        t = time.localtime(q * 600); h, d = time.strftime('%-I %p', t), time.strftime('%A, %b %-d', t)
        if h != last: words.append(dict(text=h if d == day else f'{d}, {h}', n=0, x=v * WIDE - WIDE / 2, y=.5, cy=0, r=.05, stick='y'))
        last, day = h, d
    return xy, np.ones(len(x), bool), words
def bend(p, at, r, m):
    """The lens: around `at`, within r, things are spread by up to 1 + m."""
    d = p - at; t = np.hypot(d[..., 0], d[..., 1]) / r; return at + d * np.where(t < 1, (m + 1) / (m * t + 1), 1)[..., None]
def spacing(p):
    """How far apart neighbours are, in general: from the eighth nearest of each, so that a few that touch do not count."""
    from scipy.spatial import cKDTree
    return float(np.median(cKDTree(p).query(p, 9)[0][:, 8])) / 1.6 if len(p) > 9 else .05


class Explore(QObject):
    frame, changed, laid, showed, moved, heard, turned = pyqtSignal(), pyqtSignal(), pyqtSignal('QVariantList', 'QVariantList', 'QVariantList'), pyqtSignal(), pyqtSignal(), pyqtSignal(object), pyqtSignal()

    def __init__(self, deck, mind, dots, roads):
        super().__init__(); self.changed.connect(lambda: setattr(self, 'fresh', True)); self.deck, self.dots, self.roads, self.b, self.paper, self.drawn = deck, dots, roads, None, {}, None; self.way, self.names, self.tour, self.mix = 'kinds', True, False, 1.0; self.at, self.want, self.z, self.to_z, self.hold = np.zeros(2), np.zeros(2), 0.0, 0.0, None
        self.size, self.u, self.p, self.v, self.lens, self.power = np.array([1440., 900]), 1.0, None, 0.0, np.array([720., 450]), 0.0; self.focus, self.pin_, self.kin, self.shown, self.fresh, self.next, self.t = -1, -1, [], {}, True, 0.0, 0.0
        mind.made.connect(lambda b: self.take(b)); mind.studied.connect(lambda b: self.learn(b)); self.act = lambda *a: None
        self.air, self.proc, self.points, self.grip, self.skin, self.text, self.asked = None, None, [], None, [], '', 0.0; self.heard.connect(self.hear)

    # --- what is there
    def take(self, b):
        same = self.b is not None and len(self.b.rows) == len(b.rows); self.b, self.sets = b, {}; self.pin_ = self.pin_ if same else -1; self.shown = {}; self.said = [r['name'][:27].rstrip() + '\u2026' if len(r['name']) > 28 else r['name'] for r in b.rows]
        if not len(b.rows): return self.changed.emit()
        self.sets['kinds'] = kinds(b); *a, self.scale = places(b); self.sets['places'] = tuple(a); self.sets['time'] = when(b); self.gaps = {k: spacing(v[0]) for k, v in self.sets.items()}; self.edge = {k: np.abs(v[0]).max(0) for k, v in self.sets.items()}; self.ways(); self.way = self.way if self.way in self.sets else 'kinds'; self.seed = np.random.default_rng(1).random(len(b.rows)).astype(np.float32)
        self.xy, self.there, self.words = self.sets[self.way]; self.old = self.xy, self.there; self.mix = 1.0; self.pour(); self.changed.emit()
    def learn(self, b):
        if b is self.b and b.map: self.sets['alike'] = alike(b); self.gaps['alike'] = spacing(self.sets['alike'][0][self.sets['alike'][1]]); self.edge['alike'] = np.array([WIDE, 1]) / 2; self.changed.emit()
    def ways(self): self.roads and self.roads.fill(self.b.w.meshes['streets'])
    @pyqtSlot(QQuickItem, str)
    def hang(self, sheet, name): self.paper[name] = sheet; self.drawn = None; self.fresh = True  # on the CardputerZero: what flat.py draws on
    def pour(self):
        """Four corners for each point, with where it was, where it goes, and its colour."""
        self.drawn, self.fresh = None, True; n = len(self.xy); tint = np.array([r['tint'] for r in self.b.rows])
        if not self.dots: import flat; self.ink = flat.ink(tint); return
        v = np.zeros((n, 4, 11), np.float32); v[:, :, :2] = self.xy[:, None]; v[:, :, 2] = np.arange(4); v[:, :, 3:7] = np.stack([(tint >> 16 & 255) / 255, (tint >> 8 & 255) / 255, (tint & 255) / 255, np.ones(n)], -1)[:, None]; v[:, :, 7:9] = self.old[0][:, None]; v[:, :, 9] = (self.old[1] + 2 * self.there)[:, None]; v[:, :, 10] = self.seed[:, None]
        self.dots.fill((v.tobytes(), (np.arange(n, dtype=np.uint32)[:, None] * 4 + np.array([0, 1, 2, 2, 1, 3], np.uint32)).tobytes(), n * 6))
    @pyqtSlot()
    def again(self):
        """The screen was opened anew: the graphics chip needs its points once more."""
        if self.ready: self.ways(); self.pour()
        self.shown = {}
    @pyqtSlot(str)
    def arrange(self, way):
        if not self.b or way not in self.sets or way == self.way: return
        self.old = (self.where(np.arange(len(self.xy))), self.there); self.way = way; self.xy, self.there, self.words = self.sets[way]; self.mix = 0.0; self.shown = {}; self.pour(); self.hold = None
        if self.pin_ >= 0 and self.there[self.pin_]: self.fly(self.xy[self.pin_], max(self.reading() - 1.2, 0))  # the same thing, elsewhere
        else: self.pin(-1); self.fly((0, 0), 0)
        self.changed.emit()
    def where(self, i):
        """Where things are right now, on the way from one arrangement to the next (as in dots.vert)."""
        a, b = self.old[0][i], self.xy[i]
        if self.mix >= 1: return b
        k = np.clip(self.mix * 1.35 - self.seed[i] * .35, 0, 1); k = (k * k * (3 - 2 * k))[:, None]; d = b - a; return a + d * k + np.stack([-d[:, 1], d[:, 0]], -1) * (np.sin(k * math.pi) * .16)

    # --- moving about
    foot = property(lambda s: (166 if s.proc else 84) * s.u)  # what the buttons at the bottom take
    base = property(lambda s: min(s.size[0] / WIDE, s.size[1]) * .84)
    deep = property(lambda s: math.log(min(max(110 * s.u / (s.gaps[s.way] * s.base), 8), 4000)))
    def reading(self): return min(max(math.log(46 * self.u / (self.gaps[self.way] * self.base)), 0), self.deep)
    def screen(self, p): return self.size / 2 + (np.asarray(p, float) - self.at) * self.base * math.exp(self.z)
    def fly(self, to, z): self.hold = None; self.want = np.array(to, float); self.to_z = min(max(z, 0), self.deep)
    @pyqtSlot(float)
    @pyqtSlot(float, float, float)
    def pull(self, d, x=-1.0, y=-1.0):
        """Comes closer (d > 0) or goes away; what is at x, y stays there."""
        if not self.b or not self.sets: return
        if x < 0: x, y = self.p if self.p is not None else np.array([self.grip[0] + self.grip[2], self.grip[1] + self.grip[3]]) / 2 * self.size if self.grip else self.size / 2
        p = np.array([x, y]); self.to_z = min(max(self.to_z + d, 0), self.deep); self.hold = self.at + (p - self.size / 2) / (self.base * math.exp(self.z)), p; self.tour = False
    @pyqtSlot(float, float)
    def drag(self, dx, dy): self.want = (self.want if self.hold is None else self.at) - np.array([dx, dy]) / (self.base * math.exp(self.z)); self.hold = None; self.tour = False
    @pyqtSlot(float, float)
    def tap(self, x, y):
        """A click or a short pinch: opens what the lens has picked out, goes where a name leads, or closes."""
        if not self.b or self.mix < 1: return
        self.tour = False; h = np.array([x, y]); m = 6 * self.u; inside = lambda r: r[0] - m <= x <= r[2] + m and r[1] - m <= y <= r[3] + m
        for i, r in self.rects.items():
            if inside(r): w = self.words[i]; self.pin(-1); z = math.log(.36 * min(self.size) / (w['r'] * self.base)) if w['r'] > .06 else self.reading(); self.fly((w['x'] if not w.get('stick') else self.at[0], w['cy']) if w.get('stick') != 'y' else (w['x'], self.at[1]), z); return
        for j, s in self.shown.items():
            if inside(s['rect']): break
        else: j = self.focus
        if j < 0 or j == self.pin_: self.pin(-1); return
        self.pin(j); self.fly(self.xy[j], max(self.to_z, self.reading()))
    @pyqtSlot(int)
    def pin(self, j):
        self.pin_ = j; self.kin = [r['j'] for r in self.b.like(j, 14)['rows'] if self.there[r['j']]][:6] if j >= 0 else []; self.fresh = True; self.lay(); self.showed.emit(); self.frame.emit()
    def lay(self):
        """Where the open card goes: beside its point, wherever there is room."""
        if self.pin_ >= 0: W, H = self.size; u = self.u; x, y = self.screen(self.xy[self.pin_]); self.card = x - 384 * u if x > W * .6 else x + 24 * u, min(max(y - 60 * u, 90 * u), H - self.foot - 336 * u)
    @pyqtSlot()
    def home(self): self.pin(-1); self.fly((0, 0), 0)
    @pyqtSlot(str)
    def flip(self, k):
        setattr(self, k, not getattr(self, k)); self.next = 0; self.fresh = True; self.shown = {}; self.pin(-1); self.changed.emit()
    @pyqtSlot(int, result='QVariantMap')
    def about(self, j):
        """All that is known about a thing."""
        if j < 0 or not self.b: return {}
        r = dressed(self.b.row(j))
        if r['kind'] == 'photo': r['picture'] = next((QUrl.fromLocalFile(str(p['path'])).toString() for p in self.b.w.pictures if p['path'] and abs(p['t'] + self.b.w.t0 - r['t']) < 1), '')
        return dict(r, what=ONE[r['kind']]) if self.names else dict(r, what=ONE[r['kind']], name=ONE[r['kind']], detail='', where='', picture='')

    # --- one picture
    @pyqtSlot(float, float, float, bool, float, float, float)
    def step(self, dt, x, y, inside, w, h, u):
        if not self.b or not self.sets: return
        dt = min(dt, .1); self.t += dt; size = np.array([max(w, 1.), max(h, 1.)]); still = not self.fresh and self.mix >= 1 and (size == self.size).all() and u == self.u; self.size, self.u = size, u; was = self.at.copy(), self.z, self.lens.copy(), self.power
        if self.tour and self.t > self.next:  # nobody steers: from one thing to another
            i = np.flatnonzero(self.there); j = int(np.random.choice(i)) if len(i) else -1; self.next = self.t + 7; j >= 0 and self.fly(self.xy[j], np.random.uniform(.35, .9) * self.reading())
        c = getattr(self, 'card', (0, 0)); inside = inside and not (self.pin_ >= 0 and 0 < x - c[0] < 360 * u and 0 < y - c[1] < 250 * u)  # over the open card there is no lens
        if self.tour: inside, (x, y) = True, size / 2
        if self.mix < 1: self.mix = min(self.mix + dt / MORPH, 1)
        k = 1 - math.exp(-dt * (2.2 if self.tour or self.mix < 1 else 9)); self.z += (self.to_z - self.z) * k
        if self.hold is None: self.at += (self.want - self.at) * k
        else: self.at = self.hold[0] - (self.hold[1] - size / 2) / (self.base * math.exp(self.z)); self.want = self.at.copy()
        edge = self.edge[self.way]; self.at = np.clip(self.at, -edge, edge); self.want = np.clip(self.want, -edge, edge)
        p = np.array([x, y]); inside = inside and self.mix >= 1; self.v += ((float(np.hypot(*(p - self.p))) / max(dt, .001) if self.p is not None and inside else 0) - self.v) * min(dt * 10, 1); self.p = p if inside else None
        if inside: self.lens = p.copy() if self.power < .05 else self.lens + (p - self.lens) * (1 - math.exp(-dt * 26))
        self.power += ((2.6 / (1 + math.exp(self.z) / 14) if inside else 0) - self.power) * (1 - math.exp(-dt * 7))
        still = still and max(np.abs(self.at - was[0]).max() * self.base * math.exp(self.z), abs(self.z - was[1]) * 400, np.abs(self.lens - was[2]).max(), abs(self.power - was[3]) * 60) < .15 and all(abs(s['s'] - s['to']) + abs(s['a'] - s['on']) < .02 for s in self.shown.values())
        if still: return
        self.fresh = False; self.place(dt)
        if self.paper: import flat; flat.cloud(self)
        self.frame.emit()
    def place(self, dt):
        """Which names are written, how large, and where, so that none lies on another."""
        W, H = self.size; u, R = self.u, self.reach; S = self.screen(self.xy); titles, taken, self.rects = [], [], {}; near = np.zeros(len(S), bool); deep = math.exp(self.z)
        hit = lambda r: any(r[0] < q[2] and r[2] > q[0] and r[1] < q[3] and r[3] > q[1] for q in taken)
        if self.pin_ >= 0: self.lay(); taken.append((self.card[0], self.card[1], self.card[0] + 360 * u, self.card[1] + 330 * u))
        for i, q in enumerate(self.words):
            x, y = self.screen((q['x'], q['y'])) if q.get('stick') or self.power < .05 else bend(self.screen((q['x'], q['y'])), self.lens, R, self.power); f = (min(15 + math.sqrt(q['n']) * .22, 30) if q['r'] > .05 else 13 if q['n'] else 15) * u; long = (len(q['text']) * .54 + (len(f'{q["n"]:,}') * .5 + .6 if q['r'] > .05 and q['n'] else 0)) * f; a = 1.0
            if q.get('stick') == 'x': x = 30 * u + long / 2
            elif q.get('stick') == 'y': y = H - self.foot - 20 * u; f = 13 * u; long = len(q['text']) * .54 * f; x += long / 2
            else: y -= f * .9 if q['r'] > .05 else 0; a = min(max(2.2 - q['r'] * self.base * deep / (.45 * H), 0), 1) if q['r'] > .05 else 1.0
            r = (x - long / 2 - 5 * u, y - f * .7, x + long / 2 + 5 * u, y + f * .7)
            if a < .02 or not (-long < x < W + long and 70 * u < y < H - self.foot) or hit(r): continue
            taken.append(r); self.rects[i] = r; titles.append([i, x, y, a * min(max(self.mix * 4 - 3, 0), 1), f])
        out, lines = {}, []
        if self.mix >= 1:
            on = self.there & (S[:, 0] > -40) & (S[:, 0] < W + 40) & (S[:, 1] > -40) & (S[:, 1] < H + 40); d = np.hypot(*(S - self.lens).T); lens = self.power > .3; roomy = self.gaps[self.way] * self.base * deep > 30 * u; i = np.flatnonzero(on & (d < (max(W, H) if roomy else R if lens else 0)))
            if len(i) > 90: i = i[np.argpartition(d[i], 90)[:90]]
            near = i[np.argsort(d[i] - np.array([26 * u if j in self.shown else 0 for j in i]))] if len(i) else i; B = bend(S, self.lens, R, self.power) if lens else S
            f = int(near[np.argmin(d[near])]) if len(near) and lens and d[near].min() < R * .6 else -1
            if f >= 0 and self.focus >= 0 and self.focus != f and on[self.focus] and d[self.focus] < d[f] * 1.3 + 3 * u: f = self.focus  # it does not jump between two that are equally close
            self.focus = f; calm = math.exp(-(self.v / (1100 * u)) ** 2)
            first = ([self.pin_] if self.pin_ >= 0 else []) + self.kin + ([f] if f >= 0 and f != self.pin_ and f not in self.kin else [])
            for j in first + [int(j) for j in near if j not in first]:
                x, y = B[j]; kin = j in self.kin
                if j == self.pin_: lines0 = x, y; continue
                if kin and self.pin_ >= 0:
                    o = np.array(lines0); e = np.array([x, y]) - o; lo, hi = np.array([40, 90]) * u - o, np.array([W - 40 * u, H - self.foot - 50 * u]) - o; k = min([1.0] + [q for c in (0, 1) for q in ((hi[c] if e[c] > 0 else lo[c]) / e[c] if abs(e[c]) > 1e-6 else 1,) if q > 0]); x, y = o + e * k
                t = min(float(d[j]) / R, 1) if lens else 1; s = .74 if kin else calm if j == f else .16 + .5 * (1 - t) ** 1.4; full = j == f and s > .7
                name = self.said[j] if self.names else ONE[self.b.kind[j]]
                if name == 'No name' and j != f: continue
                px = (12 + 5 * min(s, 1)) * u; long = max(len(name) * .56 * px, (min(len(self.b.rows[j]['detail']), 44) * 6.7 * u if s > .55 and self.names else 0), 190 * u if full else 0) + 26 * u; low = px * (.8 if s < .55 else 2.1) + (24 * u if full else 0); left = x + long > W - 12 * u; box = lambda left, v: (x - long if left else x, y + v - px * .8, x if left else x + long, y + v + low)
                if kin or j == f:  # these are always written: on the other side, or a little higher or lower, where there is room
                    left, v = next(((a, v * 46 * u) for v in ((0, 1, -1, 2, -2, 3, -3) if kin else (0,)) for a in (left, not left) if box(a, v * 46 * u)[0] > 0 and box(a, 0)[2] < W and 80 * u < y + v * 46 * u < H - self.foot - 30 * u and not hit(box(a, v * 46 * u))), (left, 0)); y += v; r = box(left, 0)
                    if not kin and self.pin_ >= 0 and r[0] < taken[0][2] and r[2] > taken[0][0] and r[1] < taken[0][3] and r[3] > taken[0][1]: continue  # it would lie under the open card
                else: r = box(left, 0)
                if j != f and not kin and hit(r) or len(out) >= POOL - 14: continue
                taken.append(r); out[j] = dict(x=x, y=y, to=float(s), on=1.0 if kin or j == f else .95 - .35 * t if lens else .8, left=left, rect=r)
                if kin and self.pin_ >= 0: lines.append([lines0[0], lines0[1], x, y])
        used = {s['slot'] for s in self.shown.values()}; free = [k for k in range(POOL) if k not in used]
        for j, q in out.items():
            s = self.shown.get(j)
            if s is None:
                if not free: continue
                s = self.shown[j] = dict(slot=free.pop(0), s=0.0, a=0.0)
            s.update(q)
        rows, k = [], 1 - math.exp(-dt * 14)
        for j, s in list(self.shown.items()):
            if j not in out: s.update(to=0.0, on=0.0); s['x'], s['y'] = (bend(S[j], self.lens, R, self.power) if self.mix >= 1 and self.power > .3 else S[j]).tolist()
            s['s'] += (s['to'] - s['s']) * k; s['a'] += (s['on'] - s['a']) * k
            if j not in out and s['a'] < .03: s['a'] = 0.0; del self.shown[j]
            rows.append([s['slot'], int(j) if s['a'] else -1, float(s['x']), float(s['y']), float(s['s']), float(s['a']), bool(s['left']), bool(j == self.focus)])
        self.laid.emit(rows, [[i, *map(float, q)] for i, *q in titles], [list(map(float, q)) for q in lines])

    # --- hands in front of a camera of this Mac
    @pyqtSlot(bool)
    def hands(self, on):
        if on and not self.proc: self.text = 'Starting the camera'; self.proc = True; threading.Thread(target=self.watch, daemon=True).start()
        elif not on: self.stop()
        self.turned.emit()
    def stop(self):
        p, self.proc = self.proc, None; self.points, self.grip, self.skin, self.text = [], None, [], ''
        if p and p is not True:  # it lets go of the camera when nobody listens any more
            try: p.stdin.close()
            except OSError: pass
        self.moved.emit()
    @staticmethod
    def cameras():
        try: a = json.loads(subprocess.run([str(nebula.hands_tool()), 'cameras'], capture_output=True, timeout=20).stdout)
        except (ValueError, OSError, subprocess.SubprocessError): return []
        return sorted(a, key=lambda n: 'virtual' in n.lower())
    def watch(self):
        me = None
        try:
            all_ = self.cameras(); name = link.settings().get('webcam'); name = name if name in all_ else next((n for n in all_ if 'macbook' in n.lower() or 'facetime' in n.lower()), all_[0] if all_ else None)
            if not name: raise RuntimeError('This Mac has no camera.')
            if self.proc is not True: return
            me = self.proc = subprocess.Popen([str(nebula.hands_tool()), 'webcam', name], stdin=subprocess.PIPE, stdout=subprocess.PIPE); self.all, self.name = all_, name; said = ''
            for l in me.stdout:
                v = json.loads(l)
                if isinstance(v, str): said = v; continue
                if self.proc is not me: return
                self.heard.emit((time.time(), *v))
            if self.proc is me: raise RuntimeError(said or 'The camera stopped.')
        except (RuntimeError, OSError, ValueError) as e:
            if self.proc in (me, True): self.heard.emit(str(e))
        finally:
            if me: me.stdin.close() if not me.stdin.closed else None; me.wait()
    GAIN = 1.4  # the middle of the picture is the whole screen, so that its corners are within reach
    def hear(self, v):
        if isinstance(v, str): self.stop(); self.text = v; self.turned.emit(); return
        if not self.proc: return
        t, tall, seen = v; g = self.GAIN; H = [np.array(h, float) * [1, tall, 1] for h in seen]
        for h in H: h[:, 0] = .5 + (.5 - h[:, 0]) * g; h[:, 1] = (.5 + (h[:, 1] / tall - .5) * g) * tall  # as in a mirror
        self.air = self.air or touch.Air(); at, do, grip = self.air.feed(t, H); self.points = [dict(x=x, y=y / tall, closed=c, held=0.0) for x, y, c, _ in at]; self.grip = [grip[0], grip[1] / tall, grip[2], grip[3] / tall] if grip else None; self.skin = [[[float(q[0]), float(q[1] / tall)] if q[2] > .25 else [] for q in h] for h in H]
        if at and not at[0][2]: self.act('hover', at[0][0], at[0][1] / tall)
        for what, x, y in do: self.act('caliper' if what == 'zoom' else what, x, y / tall)
        if at: self.asked = t
        text = self.name if not H and t - self.asked > 2 else ''; self.moved.emit()
        if text != self.text: self.text = text; self.turned.emit()
    @pyqtSlot()
    def another(self):
        """The next camera of this Mac."""
        a = getattr(self, 'all', [])
        if len(a) > 1: link.settings(webcam=a[(a.index(self.name) + 1) % len(a)]); self.stop(); self.hands(True)

    # --- what qml reads
    ready = pyqtProperty(bool, lambda s: s.b is not None and bool(getattr(s, 'sets', None)), notify=changed)
    count = pyqtProperty(int, lambda s: int(s.there.sum()) if s.ready else 0, notify=changed)
    status = pyqtProperty('QVariantMap', lambda s: dict(way=s.way, names=s.names, tour=s.tour, ways=[dict(key=k, name=n) for k, n in WAYS if s.ready and k in s.sets]), notify=changed)
    titles = pyqtProperty('QVariantList', lambda s: [dict(text=q['text'], n=q['n'], big=q['r'] > .05, shade='stick' in q) for q in s.words] if s.ready else [], notify=changed)
    view = pyqtProperty('QVariantList', lambda s: [float(s.at[0]), float(s.at[1]), float(s.base * math.exp(s.z)), float(s.mix), float(s.lens[0]), float(s.lens[1]), float(s.reach), float(s.power)], notify=frame)
    reach = property(lambda s: 210 * s.u)
    dot = pyqtProperty(float, lambda s: min(max(s.gaps[s.way] * s.base * math.exp(s.z) * .34, 1.7), 9 * s.u) if s.ready else 1.0, notify=frame)
    ground = pyqtProperty('QVariantList', lambda s: [float(v) for v in getattr(s, 'scale', (0, 0, 1))], notify=changed)
    streets = pyqtProperty(float, lambda s: (s.mix if s.way == 'places' else 0.0), notify=frame)
    zoom = pyqtProperty(float, lambda s: math.exp(s.z), notify=frame)
    pinned = pyqtProperty(int, lambda s: s.pin_, notify=showed)
    spot = pyqtProperty('QVariantList', lambda s: list(map(float, getattr(s, 'card', (0, 0)))), notify=frame)
    watching = pyqtProperty('QVariantMap', lambda s: dict(on=bool(s.proc), text=s.text), notify=turned)
    pointers = pyqtProperty('QVariantList', lambda s: s.points, notify=moved)
    caliper = pyqtProperty('QVariantList', lambda s: s.grip or [], notify=moved)
    skeleton = pyqtProperty('QVariantList', lambda s: s.skin, notify=moved)


def demo():
    from types import SimpleNamespace as N
    n = 700; g = np.random.default_rng(3); kind = np.array(['wifi'] * 500 + ['device'] * 120 + ['sound'] * 60 + ['cell'] * 20); t = 1.8e9 + np.sort(g.random(n)) * 7200; t[350:] += 86400
    rows = [dict(i=-1, kind=k, name=f'{"Cafe" if i % 3 else "Net"} {i}', detail='', x=float(g.normal(0, 900)), z=float(g.normal(0, 400)), t=t[i], tint=(0x82A9F2, 0xF6E37E)[i % 5 == 0] if k != 'sound' else i) for i, k in enumerate(kind)]
    b = N(rows=rows, kind=kind, t=t, val=dict(loud=np.where(kind == 'sound', np.arange(n), np.nan)), map=dict(x=g.random(50).tolist(), y=g.random(50).tolist(), groups=[dict(name='Cafe', n=30, x=.5, y=.5)]), near=(list(range(620)), g.integers(0, 50, 620)), w=N(things=[], places=[('Home', 0.0, 0.0)], named=[]))
    for f in (kinds, alike, lambda b: places(b)[:3], when):
        xy, there, words = f(b); p = xy[there]; assert (np.abs(np.percentile(p, [5, 95], axis=0)) <= (WIDE / 2 + 1e-6, .5 + 1e-6)).all() and len(words) and spacing(p) > 1e-4, (np.abs(p).max(0), spacing(p))
        assert len(np.unique(np.round(p, 6), axis=0)) == len(p)  # nothing hides behind another
    xy, _, w = kinds(b); c = {q['text']: (q['x'], q['cy'], q['r']) for q in w}; x, y, r = c['Mobile towers']; assert (np.hypot(xy[kind == 'cell', 0] - x, xy[kind == 'cell', 1] - y) < r).all() and not (np.hypot(xy[kind != 'cell', 0] - x, xy[kind != 'cell', 1] - y) < r).any()
    at = np.array([100., 100]); q = bend(np.array([[100., 100], [110, 100], [299, 100], [301, 100], [500, 7]]), at, 200, 2.0); assert (q[0] == at).all() and 125 < q[1, 0] < 130 and 299 < q[2, 0] < 300 and (q[3:] == [[301, 100], [500, 7]]).all()
    print('explore ok')


if __name__ == '__main__': demo()
