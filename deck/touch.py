"""Hands on the wall as touch. A finger that rests takes hold: stay to press, move to drag, rest again to let go.
With light in the room the hand itself is seen as well: closing it takes hold at once, opening lets go, and two closed hands zoom."""
import math

import numpy as np

WRIST, THUMB, INDEX, TIPS, KNUCKLES = 0, 4, 8, (8, 12, 16, 20), (5, 9, 13, 17)
STILL, HOLD = .014, .6  # how far (in widths of the picture) still counts as still, and how many seconds a finger has to rest


class Smooth:
    """Steady when the hand is slow, quick when it is fast (the one-euro filter)."""
    def __init__(self, slow=1.4, quick=9.0): self.slow, self.quick, self.x, self.v, self.t = slow, quick, None, 0, 0
    def __call__(self, t, x):
        if self.x is None: self.x, self.t = np.array(x, float), t; return self.x
        d = max(t - self.t, 1e-3); k = lambda f: 1 / (1 + 1 / (2 * math.pi * f * d)); v = (x - self.x) / d; self.v = self.v + k(1.0) * (v - self.v); self.x = self.x + k(self.slow + self.quick * float(np.hypot(*self.v))) * (x - self.x); self.t = t; return self.x


def shape(p):
    """(pinching, fist, pointing) from the 21 points of a hand; none of them when too little of it is seen."""
    n = lambda a, b: float(np.hypot(*(p[a, :2] - p[b, :2]))); size = max(n(WRIST, 9), n(5, 17) * 1.3, 1e-6); sure = p[:, 2]; far = [n(t, WRIST) / size for t, k in zip(TIPS, KNUCKLES) if sure[t] > .25]
    pinch = n(THUMB, INDEX) / size if min(sure[THUMB], sure[INDEX]) > .25 else None; fist = float(np.mean(far)) if len(far) >= 3 else None; point = sure[INDEX] > .3 and n(INDEX, WRIST) / size > 1.45 and len(far) > 1 and np.mean([f for f in far[1:]]) < 1.35; return pinch, None if point else fist, bool(point)


class Hand:
    def __init__(self, t, at): self.smooth, self.palm, self.old, self.closed, self.count, self.anchor, self.t, self.state, self.rest, self.since, self.spent = Smooth(), at, [], False, 0, None, t, 'open', None, t, False


class Touch:
    def __init__(self, dwell=True): self.hands, self.zoom, self.dwell = [], None, dwell  # dwell: a pointing finger that rests presses
    def feed(self, t, seen):
        """seen: hands as arrays (21, 3) in places of the picture, height in the same unit as width. Gives (what to draw: [(x, y, closed, held 0..1)], what to do: [(what, x, y)])."""
        do, free = [], list(self.hands)
        for p in seen:
            bare = len(p) < 21  # only a fingertip
            if not bare and (p[:, 2] > .25).sum() < 8: continue
            palm = p[0, :2] if bare else p[[0, 5, 9, 17], :2].mean(0); h = min(free, key=lambda q: np.hypot(*(q.palm - palm)), default=None)
            if h is None or np.hypot(*(h.palm - palm)) > .3:
                if len(self.hands) > 1: continue
                h = Hand(t, palm); self.hands.append(h)
            else: free.remove(h)
            self.rested(h, t, palm, do) if bare else self.one(h, t, p, palm, do)
        for h in [h for h in self.hands if t - h.t > .4]:  # gone: let go, without pressing anything
            if h.state == 'drag': do.append(('up', *h.at))
            self.hands.remove(h)
        both = [h for h in self.hands if h.closed]
        if len(both) == 2:
            d = max(float(np.hypot(*(both[0].at - both[1].at))), .02)
            for h in both:
                if h.state == 'drag': do.append(('up', *h.at))
                h.state = 'zoom'
            if self.zoom: do.append(('zoom', math.log(d / self.zoom), 0))
            self.zoom = d
        else: self.zoom = None
        return [(float(h.at[0]), float(h.at[1]), h.closed, h.held) for h in self.hands if hasattr(h, 'at')], do
    def rested(self, h, t, tip, do):
        """Only the fingertip is known: resting takes hold, resting again or going away lets go."""
        h.palm, h.t, h.held, h.at = tip, t, 0.0, h.smooth(t, tip); gone = float(np.hypot(*(h.at - h.rest))) if h.rest is not None else 9
        if h.state == 'held':
            if gone > STILL * 1.5: h.state = 'drag'; h.rest, h.since = h.at.copy(), t
            elif t - h.since > .45: do.append(('up', *h.rest)); h.state, h.closed, h.spent = 'open', False, True
            return
        if gone > STILL * (2.5 if h.spent else 1.3): h.rest, h.since, h.spent = h.at.copy(), t, False
        rests = min((t - h.since) / HOLD, 1)
        if h.state == 'drag':
            do.append(('move', *h.at))
            if rests >= 1: do.append(('up', *h.at)); h.state, h.closed, h.spent = 'open', False, True
        elif not h.spent:
            h.held = rests
            if rests >= 1: do.append(('down', *h.rest)); h.state, h.closed, h.since = 'held', True, t
    def one(self, h, t, p, palm, do):
        h.palm, h.t, h.held = palm, t, 0.0; pinch, fist, point = shape(p); shut = pinch is not None and pinch < (.5 if h.closed else .3) or fist is not None and fist < (1.35 if h.closed else 1.1)
        h.count = h.count + 1 if shut != h.closed else 0; tip = p[INDEX, :2] if p[INDEX, 2] > .25 else palm + (p[5, :2] - p[0, :2]) * .9
        if h.count >= 2:
            h.closed, h.count = shut, 0
            if shut: k = [q for q in h.old if q[0] <= t - .12] or h.old or [(t, tip, palm)]; h.anchor = (k[-1][1], k[-1][2]); h.start, h.state, h.spent, h.smooth = k[-1][1], 'held', True, Smooth()  # where the finger was before the hand began to close
            else:
                if h.state == 'held': do += [('down', *h.start), ('up', *h.start)]
                elif h.state == 'drag': do.append(('up', *h.at))
                h.state, h.anchor, h.smooth, h.rest = 'open', None, Smooth(), None
        h.at = h.smooth(t, h.anchor[0] + palm - h.anchor[1] if h.anchor is not None else tip); h.old = [q for q in h.old if q[0] > t - .3] + [(t, h.at.copy(), palm)]
        if h.state == 'held' and np.hypot(*(h.at - h.start)) > STILL: do.append(('down', *h.start)); h.state = 'drag'
        if h.state == 'drag': do.append(('move', *h.at))
        if h.state != 'open' or not point or not self.dwell: h.rest = None; return
        if h.rest is None or np.hypot(*(h.at - h.rest)) > STILL * (2.5 if h.spent else 1): h.rest, h.since, h.spent = h.at.copy(), t, False
        elif not h.spent:
            h.held = min((t - h.since) / HOLD, 1)
            if h.held >= 1: do += [('down', *h.rest), ('up', *h.rest)]; h.spent = True


class Outline:
    """The fingertip of an outstretched arm, for someone who is only a dark shape in front of the wall. The arm comes from the body detector, its end from the shape."""
    def __init__(self): self.empty, self.wall = [], None
    def learn(self, a):
        """The wall with nobody in front of it: what is always there, whatever the picture shows."""
        self.empty = (self.empty + [a])[-24:]; self.wall = np.percentile(np.stack(self.empty), 15, axis=0) if len(self.empty) % 6 == 0 else self.wall
    def tips(self, a, bodies):
        """a: brightness (h, w); bodies: [[elbow, wrist, elbow, wrist]] with (x, y, sure) in pixels. Gives fingertips [(x, y)]."""
        from scipy.ndimage import label  # here, so that a deck without hands does not load it
        out = []; h, w = a.shape; dark = a < (.5 * self.wall if self.wall is not None else .45 * np.median(a))
        for b in bodies:
            for e, r in ((b[0], b[1]), (b[2], b[3])):
                if min(e[2], r[2]) < .25: continue
                e, r = np.array(e[:2], float), np.array(r[:2], float); d = r - e; long = float(np.hypot(*d))
                if long < .06 * w: continue
                d /= long; m = long * 1.1; x0, x1, y0, y1 = int(max(r[0] - m, 0)), int(min(r[0] + m, w)), int(max(r[1] - m, 0)), int(min(r[1] + m, h))
                if x1 - x0 < 4 or y1 - y0 < 4: continue
                y, x = np.mgrid[y0:y1, x0:x1]; q = np.dstack([x, y]) - r; on, off = q @ d, np.abs(q @ np.array([-d[1], d[0]])); near = dark[y0:y1, x0:x1] & (on > -.35 * long) & (off < .3 * long + .45 * np.maximum(on, 0)) & (np.hypot(q[..., 0], q[..., 1]) < m); part, n = label(near)
                if not n: continue
                k = part[(np.hypot(q[..., 0], q[..., 1]) < .3 * long) & near]
                if not len(k): continue
                near = part == np.bincount(k).argmax(); far = np.where(near, np.hypot(x - e[0], y - e[1]), 0); top = far > far.max() - 3; tip = float(x[top].mean()), float(y[top].mean()); out += [(*tip, long)] if all(np.hypot(q[0] - tip[0], q[1] - tip[1]) > .06 * w for q in out) else []  # one arm is sometimes seen as two
        return out


class Air:
    """Two hands in front of a webcam. The first one points, and closes to press or to hold and drag. The second one is a caliper: thumb and index finger apart come closer, together go away."""
    def __init__(self): self.touch, self.second = Touch(dwell=False), None
    def feed(self, t, seen):
        """The same as Touch, and where the caliper is: (x, y of thumb, x, y of index finger), or None."""
        seen = [p for p in seen if (p[:, 2] > .25).sum() >= 13][:2]; palm = lambda p: p[[0, 5, 9, 17], :2].mean(0); s = self.second = self.second if self.second and t - self.second['t'] < .4 else None; one = self.touch.hands[0] if self.touch.hands else None; two = None
        far = lambda q, p: float(np.hypot(*(q - palm(p))))
        if len(seen) == 2: a, b = seen; swap = far(one.palm, b) < far(one.palm, a) if one else far(s['palm'], a) < far(s['palm'], b) if s else palm(b)[0] > palm(a)[0]; p, two = (b, a) if swap else (a, b)
        elif seen and s and (not one or far(s['palm'], seen[0]) < far(one.palm, seen[0])): p, two = None, seen[0]
        else: p = seen[0] if seen else None
        at, do = self.touch.feed(t, [] if p is None else [p])
        if two is not None:
            if s is None: s = self.second = dict(n=0, smooth=Smooth(2.0, 4.0), last=None)
            s.update(t=t, palm=palm(two), n=s['n'] + 1); w = shape(two)[0]
            if w is not None:
                w = float(s['smooth'](t, [w, 0])[0])
                if s['last'] is None or s['n'] < 5: s['last'] = w  # what it shows when it comes changes nothing yet
                elif abs(w - s['last']) > .025: do.append(('zoom', w - s['last'], 0)); s['last'] = w
        return at, do, (*two[THUMB, :2], *two[INDEX, :2]) if two is not None else None


def made(x, y, how='open', s=.05):
    """A drawn hand, fingers up, with its index fingertip at x, y when open."""
    p = np.ones((21, 3)); p[0, :2] = 0, 1.75
    for f, (k, dx) in enumerate(zip(KNUCKLES, (-.0, .28, .52, .74))):
        long = how == 'open' or how == 'pinch' or how == 'point' and f == 0
        for j in range(4): p[k + j, :2] = dx, (.8 - j * .27) if long else (.8 + (0, -.1, .15, .3)[j])
    for j in range(4): p[1 + j, :2] = -.2 - .12 * j, 1.4 - .2 * j
    if how == 'pinch': p[THUMB, :2] = p[INDEX, :2] + (.05, .05)
    p[:, :2] = p[:, :2] * s + (x, y); return p

def demo():
    def play(frames): T, out = Touch(), []; [out.extend(T.feed(i / 30, f)[1]) for i, f in enumerate(frames)]; return out, T
    for how in ('pinch', 'fist'):
        o, _ = play([[made(.5, .3)]] * 10 + [[made(.5, .3, how)]] * 6 + [[made(.5, .3)]] * 6); assert [q[0] for q in o] == ['down', 'up'] and abs(o[0][1] - .5) < .01 and abs(o[0][2] - .3) < .01, (how, o)
        o, _ = play([[made(.3, .3)]] * 10 + [[made(.3 + .01 * i, .3, how)] for i in range(25)] + [[made(.54, .3)]] * 6); k = [q[0] for q in o]; assert k[0] == 'down' and k[-1] == 'up' and set(k[1:-1]) == {'move'} and abs(o[-1][1] - .54) < .04 and abs(o[0][1] - .3) < .02, o
    o, _ = play([[made(.2 + .01 * i, .3)] for i in range(40)]); assert not o  # an open hand passing by does nothing
    o, _ = play([[made(.5, .3, 'point')]] * 80); assert [q[0] for q in o] == ['down', 'up']  # once, not again and again
    o, _ = play([[made(.4 - .003 * i, .3, 'fist'), made(.6 + .003 * i, .3, 'fist')] for i in range(30)]); assert {q[0] for q in o if q[0] != 'zoom'} <= {'down', 'move', 'up'} and sum(q[1] for q in o if q[0] == 'zoom') > .3 and [q[0] for q in o].count('down') == [q[0] for q in o].count('up')
    dot = lambda x, y: np.array([[x, y, 1.]]); o, _ = play([[dot(.2 + .02 * i, .3)] for i in range(10)] + [[dot(.4, .3)]] * 90); assert [q[0] for q in o] == ['down', 'up'] and abs(o[0][1] - .4) < .02, o  # stay: one press
    o, _ = play([[dot(.4, .3)]] * 21 + [[dot(.4 + .01 * i, .3)] for i in range(30)] + [[dot(.69, .3)]] * 40); k = [q[0] for q in o]; assert k[0] == 'down' and k[-1] == 'up' and 'move' in k and k.count('down') == 1 and abs(o[-1][1] - .69) < .03, o  # move on: a drag
    a = np.full((200, 360), 60.); O = Outline(); [O.learn(a) for _ in range(6)]; a = a.copy(); a[60:200, :90] = 3; a[95:105, 90:200] = 3; tip, = O.tips(a, [[(90, 100, .8), (160, 100, .8), (0, 0, 0), (0, 0, 0)]]); assert abs(tip[0] - 198) < 4 and abs(tip[1] - 100) < 4, tip
    o, T = play([[made(.3, .3)]] * 9 + [[made(.3 + .01 * i, .3, 'fist')] for i in range(20)] + [[]] * 20); assert o[-1][0] == 'up' and not T.hands
    def air(frames): A, out = Air(), []; [out.append(A.feed(i / 30, f)) for i, f in enumerate(frames)]; return out, [q for f in out for q in f[1]]
    def wide(x, k): p = made(x, .3); p[THUMB, :2] = p[INDEX, :2] + (-.05 * k, .02); return p
    f, o = air([[made(.7, .3, 'point')]] * 80); assert not o and f[-1][2] is None  # pointing only points
    f, o = air([[made(.7, .3)]] * 8 + [[made(.7, .3), wide(.3, .2 + .03 * i)] for i in range(40)]); assert {q[0] for q in o} == {'zoom'} and sum(q[1] for q in o) > .4 and abs(f[-1][0][0][0] - .7) < .02 and f[-1][2][0] < .4, o
    f, o = air([[wide(.3, .3), made(.7, .3)]] * 8 + [[wide(.3, .3), made(.7, .3, 'pinch')]] * 6 + [[wide(.3, .3), made(.7, .3)]] * 6 + [[wide(.3, .3 + .02 * i)] for i in range(30)]); assert [q[0] for q in o if q[0] != 'zoom'] == ['down', 'up'] and [q[0] for q in o].index('zoom') > 1 and not f[-1][0], o  # the caliper stays one when the other hand goes
    print('touch ok')


if __name__ == '__main__': demo()
