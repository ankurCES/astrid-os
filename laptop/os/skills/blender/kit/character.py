"""character: designs, builds and rigs characters in Blender 5.3, in seconds, from words and numbers.

    import sys; sys.path.insert(0, "/usr/share/astrid/skills/blender/kit"); import character
    mia = character.person("Mia", age=7, head="round", hair="bob", top="hoodie")

Everything becomes normal Blender data: one armature object and a few meshes and hair curves under it.
Units are metres, the character stands on z=0 and looks along -Y. .L is the character's own left, +X.
"""
import contextlib
import functools
import json
import math
import re
import zlib

import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

TAU = 2 * math.pi


# ------------------------------------------------------------------ small mathematics

def _v(*a):
    return np.array(a[0] if len(a) == 1 else a, dtype=float)


def _unit(v):
    v = np.asarray(v, float)
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.maximum(n, 1e-12)


def _dot(a, b):
    """Row by row. numpy's sum over three columns takes ten times as long."""
    return np.einsum("ij,ij->i", a, b)


def smooth(x, a=0.0, b=1.0):
    """0 below a, 1 above b, soft between. a may be larger than b."""
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def smin(a, b, k):
    if k <= 0:
        return np.minimum(a, b)
    h = np.maximum(k - np.abs(a - b), 0) / k
    return np.minimum(a, b) - h * h * k * 0.25


def _rot(r):
    if r is None:
        return None
    r = np.asarray(r, float)
    if r.shape == (3, 3):
        return r
    return np.array(Euler(r.tolist()).to_matrix())


def _basis(y, z):
    """Rotation whose columns are x, y, z: y kept, z as near as possible."""
    y = _unit(y)
    x = _unit(np.cross(y, z))
    return np.stack([x, y, np.cross(x, y)], 1)


class _Noise:
    """Smooth value noise in numpy, the same on every run for the same seed."""

    def __init__(self, seed=0):
        self.t = np.random.default_rng(seed).random((32, 32, 32)) * 2 - 1

    def __call__(self, P, octaves=1):
        P = np.asarray(P, float)
        out, amp = np.zeros(len(P)), 1.0
        for _ in range(octaves):
            i = np.floor(P).astype(int)
            f = P - i
            f = f * f * f * (f * (f * 6 - 15) + 10)
            i &= 31
            j = (i + 1) & 31
            x0, y0, z0, x1, y1, z1 = *i.T, *j.T
            fx, fy, fz = f.T
            t = self.t
            a = t[x0, y0, z0] * (1 - fx) + t[x1, y0, z0] * fx
            b = t[x0, y1, z0] * (1 - fx) + t[x1, y1, z0] * fx
            c = t[x0, y0, z1] * (1 - fx) + t[x1, y0, z1] * fx
            d = t[x0, y1, z1] * (1 - fx) + t[x1, y1, z1] * fx
            out += amp * ((a * (1 - fy) + b * fy) * (1 - fz) + (c * (1 - fy) + d * fy) * fz)
            P, amp = P * 2.03 + 7.1, amp * 0.5
        return out


# ------------------------------------------------------------------ shapes: signed distances

class Shape:
    """A distance function with a box around it. Negative inside."""

    def __init__(self, fn, lo, hi):
        self.fn, self.lo, self.hi = fn, np.asarray(lo, float), np.asarray(hi, float)

    def __call__(self, P):
        return self.fn(P)


def ball(c, r, rot=None):
    """Ball or ellipsoid: r a number or three radii."""
    c = _v(c)
    r = np.ones(3) * np.asarray(r, float)
    R = _rot(rot)
    m = float(r.max())

    def fn(P):
        q = P - c
        if R is not None:
            q = q @ R
        u = q / r
        v = u / r
        a, b = np.sqrt(_dot(u, u)), np.sqrt(_dot(v, v))
        return a * (a - 1) / np.maximum(b, 1e-9)
    ext = np.full(3, m) if R is not None else r
    return Shape(fn, c - ext, c + ext)


def limb(a, b, ra, rb, flat=1.0, side=(0, 1, 0)):
    """Rounded cone from a to b. flat < 1 makes it thinner along side."""
    a, b = _v(a), _v(b)
    ba = b - a
    L = float(np.linalg.norm(ba))
    u = ba / max(L, 1e-9)
    s = _unit(np.asarray(side, float) - u * np.dot(side, u))
    rr = ra - rb
    il = math.sqrt(max(L * L - rr * rr, 1e-12))

    def fn(P):
        q = P - a
        y = q @ u
        w = q - y[:, None] * u
        if flat != 1.0:
            w = w + ((1 / flat - 1) * (w @ s))[:, None] * s
        x = np.sqrt(_dot(w, w))
        k = y * il - x * rr  # which part: an end ball or the cone between
        d = (x * il + y * rr) / L - ra
        lowend, highend = k < 0, k > il * L
        d = np.where(lowend, np.sqrt(x * x + y * y) - ra, d)
        d = np.where(highend, np.sqrt(x * x + (y - L) ** 2) - rb, d)
        return d * (flat if flat < 1 else 1.0)
    m = max(ra, rb) * max(1.0, flat)
    return Shape(fn, np.minimum(a, b) - m, np.maximum(a, b) + m)


def block(c, half, r=0.0, rot=None):
    """Box with round edges."""
    c, half = _v(c), np.asarray(half, float)
    R = _rot(rot)

    def fn(P):
        q = P - c
        if R is not None:
            q = q @ R
        q = np.abs(q) - half + r
        o = np.maximum(q, 0)
        return np.sqrt(_dot(o, o)) + np.minimum(q.max(1), 0) - r
    ext = np.full(3, float(np.linalg.norm(half))) if R is not None else half
    return Shape(fn, c - ext, c + ext)


class Blob(Shape):
    """Shapes melted into each other in order. sym: built for x >= 0 and mirrored."""

    def __init__(self, sym=False, soft=0.0):
        """soft: how round the middle is where both halves meet, in metres."""
        self.ops, self.sym, self.soft = [], sym, soft
        self.lo, self.hi = np.full(3, 1e9), np.full(3, -1e9)

    def add(self, s, k=0.0):
        self.ops.append((1, s, k))
        # a soft union stands out over both shapes by up to a quarter of its softness
        self.lo, self.hi = np.minimum(self.lo, s.lo) - k / 4, np.maximum(self.hi, s.hi) + k / 4
        if self.sym:
            self.lo[0] = min(self.lo[0], -self.hi[0])
            self.hi[0] = max(self.hi[0], -self.lo[0])
        return self

    def cut(self, s, k=0.0):
        self.ops.append((-1, s, k))
        return self

    def __call__(self, P):
        if self.sym:
            P = P.copy()
            P[:, 0] = np.sqrt(P[:, 0] ** 2 + self.soft ** 2) if self.soft else np.abs(P[:, 0])
        d = np.full(len(P), 1e3)
        for sign, s, k in self.ops:
            lo, hi = s.lo, s.hi
            q = np.maximum(np.maximum(lo - P, P - hi), 0)
            far = np.sqrt(_dot(q, q))
            near = far < (d + k if sign > 0 else k - d + 1e-9)
            n = int(near.sum())
            if not n:
                continue
            i = slice(None) if n > 0.6 * len(P) else np.nonzero(near)[0]
            e = s(P[i])
            d[i] = smin(d[i], e, k) if sign > 0 else -smin(-d[i], e, k)
        return d


UNIT = [1.0]   # the figure in work, measured in people of 1.3 m: the small steps below follow it, for a mouse and for a giant


def gradient(f, P):
    """Direction and strength of a distance function, by four samples."""
    e = 8e-4 * UNIT[0]
    s = np.array([[1, -1, -1], [-1, -1, 1], [-1, 1, -1], [1, 1, 1]], float)
    n = len(P)
    d = f((P[None] + e * s[:, None]).reshape(-1, 3)).reshape(4, n)
    return (s.T @ d).T / (4 * e)


def project(f, P, steps=4, level=0.0):
    """Moves points onto the surface f = level."""
    P = P.copy()
    for _ in range(steps):
        g = gradient(f, P)
        d = f(P) - level
        P -= np.clip(d / np.maximum(_dot(g, g), 0.15), -0.05 * UNIT[0], 0.05 * UNIT[0])[:, None] * g
    return P


def trace(f, O, D, far=None, steps=70):
    """First hit of rays from O along D (sphere tracing). Returns distances."""
    far = far or 3.0 * UNIT[0]
    t = np.zeros(len(O))
    for _ in range(steps):
        t = np.minimum(t + 0.85 * f(O + t[:, None] * D), far)
    return t


# ------------------------------------------------------------------ meshes

class Geo:
    """A growing mesh: points V, quads Q, triangles T, one material number per face, named point data."""

    def __init__(self, V=None, Q=None, T=None, mat=0):
        self.V = np.zeros((0, 3)) if V is None else np.asarray(V, float)
        self.Q = np.zeros((0, 4), int) if Q is None else np.asarray(Q, int).reshape(-1, 4)
        self.T = np.zeros((0, 3), int) if T is None else np.asarray(T, int).reshape(-1, 3)
        self.mq, self.mt = np.full(len(self.Q), mat), np.full(len(self.T), mat)
        self.data = {}

    def set(self, key, value):
        a = np.asarray(value, float)
        if a.ndim == 0 or (a.ndim == 1 and len(a) != len(self.V)):
            a = np.repeat(a[None], len(self.V), 0)
        self.data[key] = a
        return self

    def join(self, o):
        n, m = len(self.V), len(o.V)
        for k in set(self.data) | set(o.data):
            a, b = self.data.get(k), o.data.get(k)
            if a is None:
                a = np.zeros((n,) + b.shape[1:])
            if b is None:
                b = np.zeros((m,) + a.shape[1:])
            self.data[k] = np.concatenate([a, b])
        self.V = np.concatenate([self.V, o.V])
        self.Q, self.T = np.concatenate([self.Q, o.Q + n]), np.concatenate([self.T, o.T + n])
        self.mq, self.mt = np.concatenate([self.mq, o.mq]), np.concatenate([self.mt, o.mt])
        return n

    def drop_faces(self, sel):
        self.Q, self.mq = self.Q[~sel], self.mq[~sel]

    def compact(self):
        used = np.zeros(len(self.V), bool)
        used[self.Q.ravel()] = True
        used[self.T.ravel()] = True
        new = np.cumsum(used) - 1
        self.V, self.Q, self.T = self.V[used], new[self.Q], new[self.T]
        self.data = {k: a[used] for k, a in self.data.items()}
        return new, used

    def edges(self):
        e = [self.Q[:, [0, 1]], self.Q[:, [1, 2]], self.Q[:, [2, 3]], self.Q[:, [3, 0]],
             self.T[:, [0, 1]], self.T[:, [1, 2]], self.T[:, [2, 0]]]
        return np.unique(np.sort(np.concatenate(e), 1), axis=0)

    def normals(self):
        V, N = self.V, np.zeros_like(self.V)
        if len(self.Q):
            n = np.cross(V[self.Q[:, 2]] - V[self.Q[:, 0]], V[self.Q[:, 3]] - V[self.Q[:, 1]])
            for i in range(4):
                np.add.at(N, self.Q[:, i], n)
        if len(self.T):
            n = np.cross(V[self.T[:, 1]] - V[self.T[:, 0]], V[self.T[:, 2]] - V[self.T[:, 0]])
            for i in range(3):
                np.add.at(N, self.T[:, i], n)
        return _unit(N)


class Spread:
    """Averages point values over their neighbours."""

    def __init__(self, n, E):
        self.n, self.a, self.b = n, np.concatenate([E[:, 0], E[:, 1]]), np.concatenate([E[:, 1], E[:, 0]])
        self.deg = np.maximum(np.bincount(self.a, minlength=n), 1)

    def __call__(self, X):
        if X.ndim == 1:
            return np.bincount(self.a, X[self.b], self.n) / self.deg
        return np.stack([np.bincount(self.a, X[self.b, i], self.n) for i in range(X.shape[1])], 1) / self.deg[:, None]


def relax(g, f, steps=8, fixed=None, level=0.0):
    """Evens out the quads along the surface without losing the shape."""
    s = Spread(len(g.V), g.edges())
    for i in range(steps):
        N = _unit(gradient(f, g.V))
        d = s(g.V) - g.V
        d -= _dot(d, N)[:, None] * N
        if fixed is not None:
            d[fixed] = 0
        P = g.V + 0.6 * d
        free = slice(None) if fixed is None else ~fixed
        g.V[free] = project(f, P[free], 1, level)


def _axis(lo, hi, step, fine=(), middle=False):
    """Grid lines from lo to hi. fine: (from, to, step). middle: a cell centre lies on 0."""
    def st(x):
        s = step
        for a, b, q in fine:
            if a <= x <= b:
                s = min(s, q)
            else:
                s = min(s, q + 0.35 * max(a - x, x - b))
        return s
    if middle:
        out = [st(0) / 2]
        while out[-1] < hi:
            out.append(out[-1] + st(out[-1]))
        a = np.array(out)
        return np.concatenate([-a[::-1], a])
    out = [lo]
    while out[-1] < hi:
        out.append(out[-1] + st(out[-1]))
    return np.array(out)


def surface(f, step, fine=((), (), ()), sym=True, pad=None):
    """The surface of a distance function as an even net of quads."""
    pad = pad or 2.5 * step
    ax = [_axis(f.lo[i] - pad, f.hi[i] + pad, step, fine[i], middle=(i == 0 and sym)) for i in range(3)]
    n = [len(a) for a in ax]
    # rough pass on every 4th line, then only points near the surface
    ci = [np.unique(np.append(np.arange(0, m, 4), m - 1)) for m in n]
    C = np.stack(np.meshgrid(*[a[i] for a, i in zip(ax, ci)], indexing="ij"), -1)
    dc = f(C.reshape(-1, 3)).reshape(C.shape[:3])
    big = max(np.diff(a).max() for a in ax) * 4 * 1.75
    near = np.abs(dc) < big
    cell = np.zeros([len(i) - 1 for i in ci], bool)
    mn = np.full(cell.shape, 1e9)
    for a in (0, 1):
        for b in (0, 1):
            for c in (0, 1):
                s = near[a:near.shape[0] - 1 + a, b:near.shape[1] - 1 + b, c:near.shape[2] - 1 + c]
                cell |= s
                mn = np.minimum(mn, dc[a:near.shape[0] - 1 + a, b:near.shape[1] - 1 + b, c:near.shape[2] - 1 + c])
    where = [np.minimum(np.searchsorted(i, np.arange(m), side="right") - 1, len(i) - 2) for i, m in zip(ci, n)]
    full = cell[np.ix_(*where)]
    D = np.where(mn[np.ix_(*where)] < 0, -1.0, 1.0)
    I = np.stack(np.nonzero(full), 1)
    P = np.stack([ax[k][I[:, k]] for k in range(3)], 1)
    D[I[:, 0], I[:, 1], I[:, 2]] = f(P)
    ins = D < 0
    shape = (n[0] - 1, n[1] - 1, n[2] - 1)
    cnt, acc = np.zeros(shape), np.zeros(shape + (3,))
    quads = []
    idx = np.full(shape, -1)
    edges = []
    for a in range(3):
        b, c = (a + 1) % 3, (a + 2) % 3
        lo = [slice(None)] * 3
        hi = [slice(None)] * 3
        lo[a], hi[a] = slice(0, -1), slice(1, None)
        E = np.stack(np.nonzero(ins[tuple(lo)] != ins[tuple(hi)]), 1)
        if not len(E):
            continue
        E2 = E.copy()
        E2[:, a] += 1
        d0, d1 = D[tuple(E.T)], D[tuple(E2.T)]
        t = d0 / (d0 - d1)
        p = np.stack([ax[k][E[:, k]] for k in range(3)], 1)
        p[:, a] += t * (ax[a][E2[:, a]] - p[:, a])
        for db in (0, 1):
            for dc_ in (0, 1):
                j = E.copy()
                j[:, b] -= db
                j[:, c] -= dc_
                ok = (j >= 0).all(1) & (j < np.array(shape)).all(1)
                k = tuple(j[ok].T)
                np.add.at(cnt, k, 1)
                np.add.at(acc, k, p[ok])
        edges.append((a, b, c, E, d0 < 0))
    act = cnt > 0
    idx[act] = np.arange(int(act.sum()))
    V = acc[act] / cnt[act][:, None]
    for a, b, c, E, inside in edges:
        ok = (E[:, b] > 0) & (E[:, c] > 0) & (E[:, b] < shape[b]) & (E[:, c] < shape[c])
        E, inside = E[ok], inside[ok]
        def at(db, dc_):
            j = E.copy()
            j[:, b] -= db
            j[:, c] -= dc_
            return idx[tuple(j.T)]
        q = np.stack([at(1, 1), at(0, 1), at(0, 0), at(1, 0)], 1)
        q[~inside] = q[~inside][:, ::-1]
        quads.append(q)
    g = Geo(V, np.concatenate(quads))
    part_sheets(g)
    g.V = project(f, g.V, 3)
    return g


def part_sheets(g):
    """Where two sheets of the net touch in one edge, the points there are doubled: every edge then has two faces."""
    n, Q = len(g.V), g.Q.copy()
    e = np.concatenate([np.sort(Q[:, [i, (i + 1) % 4]], 1) for i in range(4)])
    u, c = np.unique(e[:, 0] * n + e[:, 1], return_counts=True)
    heavy = set(u[c > 2].tolist())
    if not heavy:
        return
    new = []
    for v in sorted({x for k in heavy for x in divmod(k, n)}):
        F = np.nonzero((g.Q == v).any(1))[0]
        by = {}
        for i in F:
            j = int(np.nonzero(g.Q[i] == v)[0][0])
            for w in (int(g.Q[i][(j + 1) % 4]), int(g.Q[i][(j + 3) % 4])):
                by.setdefault(w, []).append(int(i))
        boss = {int(i): int(i) for i in F}

        def top(x):
            while boss[x] != x:
                x = boss[x]
            return x
        for w, l in by.items():
            if min(v, w) * n + max(v, w) not in heavy:
                for x in l[1:]:
                    boss[top(x)] = top(l[0])
        for fan in sorted({top(x) for x in boss})[1:]:
            for i in F:
                if top(int(i)) == fan:
                    Q[i][g.Q[i] == v] = n + len(new)
            new.append(g.V[v])
    if new:
        g.V, g.Q = np.concatenate([g.V, np.array(new)]), Q


# ------------------------------------------------------------------ loops: openings with rings around them

def open_loop(g, inside):
    """Takes out the faces whose points are all inside, returns the clean edge loop left behind."""
    Q = g.Q
    sel = inside[Q].sum(1) >= 3
    if not sel.any():
        raise ValueError("opening smaller than the mesh: use a smaller step")
    ids = np.nonzero(sel)[0]   # one opening: a second patch, on a muzzle beside the eye, would stay a hole
    part = np.arange(len(g.V))
    while True:
        low = part.copy()
        np.minimum.at(low, Q[ids].ravel(), np.repeat(part[Q[ids]].min(1), 4))
        if (low == part).all():
            break
        part = low
    who, cnt = np.unique(part[Q[ids, 0]], return_counts=True)
    sel[ids[part[Q[ids, 0]] != who[cnt.argmax()]]] = False
    for _ in range(40):
        # a loop vertex must have exactly two open edges
        S = Q[sel]
        a = np.concatenate([S[:, i] for i in range(4)])
        b = np.concatenate([S[:, (i + 1) % 4] for i in range(4)])
        key, rev = a * len(g.V) + b, b * len(g.V) + a
        bd = ~np.isin(key, rev)
        a, b = a[bd], b[bd]
        u, c = np.unique(a, return_counts=True)
        bad = u[c > 1]
        # also fill notches: faces with three selected neighbours
        full = np.zeros(len(g.V), bool)
        full[S.ravel()] = True
        notch = ~sel & (full[Q].sum(1) == 4)
        if not len(bad) and not notch.any():
            break
        sel = sel | notch | np.isin(Q, bad).any(1)
    nxt = dict(zip(a.tolist(), b.tolist()))
    loops, left = [], set(nxt)
    while left:
        s = left.pop()
        l, p = [s], nxt[s]
        while p in left:
            l.append(p)
            left.discard(p)
            p = nxt[p]
        if p == s:
            loops.append(l)
    loops.sort(key=len)
    g.drop_faces(sel)
    return np.array(loops[-1])


def add_rings(g, loop, rings, mat, close=False, tags=None):
    """Joins rings of points (each as long as the loop) to the loop, from outside to inside."""
    n, base = len(loop), len(g.V)
    P = np.concatenate(rings)
    ids = [loop] + [base + i * n + np.arange(n) for i in range(len(rings))]
    q = [np.stack([a, np.roll(a, -1), np.roll(b, -1), b], 1) for a, b in zip(ids, ids[1:])]
    o = Geo(P)
    if tags:
        for k, v in tags.items():
            o.data[k] = np.asarray(v, float)
    g.join(o)
    g.Q = np.concatenate([g.Q, *q])
    g.mq = np.concatenate([g.mq, np.repeat(np.broadcast_to(mat, len(rings)), n)])
    if close:
        c = len(g.V)
        g.join(Geo(rings[-1].mean(0)[None]))
        for k in g.data:
            g.data[k][c] = g.data[k][c - 1]
        l = ids[-1]
        g.T = np.concatenate([g.T, np.stack([l, np.roll(l, -1), np.full(n, c)], 1)])
        g.mt = np.concatenate([g.mt, np.full(n, np.broadcast_to(mat, len(rings))[-1])])
    return ids[1:]


def tube(path, radius, sides=12, flat=1.0, up=(0, 0, 1), cap=True, mat=0):
    """A tube along points. radius: number or one per point; flat: thickness against width, across up."""
    path = np.asarray(path, float)
    n = len(path)
    r = np.broadcast_to(np.asarray(radius, float), n)
    T = _unit(np.gradient(path, axis=0))
    up = np.broadcast_to(np.asarray(up, float), (n, 3))
    X = _unit(np.cross(T, up))
    Y = np.cross(X, T)
    a = np.arange(sides) / sides * TAU
    ring = np.cos(a)[None, :, None] * X[:, None] + flat * np.sin(a)[None, :, None] * Y[:, None]
    V = (path[:, None] + r[:, None, None] * ring).reshape(-1, 3)
    i = np.arange(n - 1)[:, None] * sides
    k = np.arange(sides)[None]
    q = np.stack([i + k, i + (k + 1) % sides, i + sides + (k + 1) % sides, i + sides + k], -1).reshape(-1, 4)
    g = Geo(V, q, mat=mat)
    if cap:
        g.join(Geo(path[[0, -1]]))
        s, e = n * sides, n * sides + 1
        k = np.arange(sides)
        l = (n - 1) * sides
        g.T = np.concatenate([np.stack([(k + 1) % sides, k, np.full(sides, s)], 1),
                              np.stack([l + k, l + (k + 1) % sides, np.full(sides, e)], 1)])
        g.mt = np.full(len(g.T), mat)
    g.data["along"] = np.concatenate([np.repeat(np.linspace(0, 1, n), sides), [0, 1]] if cap
                                     else [np.repeat(np.linspace(0, 1, n), sides)])
    return g


def lathe(profile, sides=32, axis="z", mat=0, tip=False):
    """Turns (radius, height) pairs around an axis. tip: the end is closed by one point on the axis."""
    p = np.asarray(profile, float)
    a = np.arange(sides) / sides * TAU
    n = len(p)
    V = np.stack([p[:, :1] * np.cos(a), p[:, :1] * np.sin(a), np.repeat(p[:, 1:], sides, 1)], -1).reshape(-1, 3)
    i = np.arange(n - 1)[:, None] * sides
    k = np.arange(sides)[None]
    q = np.stack([i + k, i + (k + 1) % sides, i + sides + (k + 1) % sides, i + sides + k], -1).reshape(-1, 4)
    t = None
    if tip:
        V, k = np.concatenate([V, [[0, 0, p[-1, 1]]]]), np.arange(sides)
        t = np.stack([(n - 1) * sides + k, (n - 1) * sides + (k + 1) % sides, np.full(sides, n * sides)], 1)
    if axis == "-y":
        V = np.stack([V[:, 0], -V[:, 2], V[:, 1]], 1)
    return Geo(V, q, t, mat=mat)


# ------------------------------------------------------------------ the face: eyes, lids, lips, teeth, tongue, brows

class Eye:
    """One eyeball in the head, with the lines of its lids in degrees (a outward from the middle of the opening, e up)."""

    def __init__(self, c, r, side, turn=0.0, A=50, U=32, L=30, tilt=3, almond=0.5, lid=0.10, pitch=0.0, shift=6.0):
        self.c, self.r, self.side, self.lid = _v(c), r, side, lid
        self.A, self.U, self.L, self.tilt, self.almond = A, U, L, tilt, almond
        self.shift = shift
        t, p = math.radians(turn), math.radians(pitch)
        f = _v(math.sin(t) * side * math.cos(p), -math.cos(t) * math.cos(p), math.sin(p))
        x = _v(math.cos(t) * side, math.sin(t), 0)
        self.R = np.stack([x, -f, np.cross(f, x) * -side], 1)
        if self.R[2, 2] < 0:
            self.R[:, 2] *= -1
        self.f = f

    def polar(self, P):
        q = (P - self.c) @ self.R
        rho = np.linalg.norm(q, axis=1)
        return (np.degrees(np.arctan2(q[:, 0], -q[:, 1])) - self.shift,
                np.degrees(np.arcsin(np.clip(q[:, 2] / np.maximum(rho, 1e-9), -1, 1))), rho)

    def point(self, a, e, rho):
        a, e = np.radians(np.asarray(a) + self.shift), np.radians(e)
        q = np.stack([np.sin(a) * np.cos(e), -np.cos(a) * np.cos(e), np.sin(e)], -1) * np.asarray(rho)[..., None]
        return self.c + q @ self.R.T

    def lids(self, a, open_=1.0):
        """Heights of the upper and the lower lid line at a."""
        u = np.clip(np.asarray(a) / self.A, -1, 1)
        up = u + 0.16 * (1 - u * u)
        lo = u - 0.14 * (1 - u * u)
        q = 0.5 + 0.35 * self.almond
        c = self.tilt * u
        return (c + open_ * self.U * np.maximum(1 - up * up, 0) ** q,
                c - open_ * self.L * np.maximum(1 - lo * lo, 0) ** q)

    def shut(self, a):
        """Where the lids meet."""
        u, l = self.lids(a)
        return 0.26 * u + 0.74 * l


def _even(theta, keep=0.35):
    """Angles around a loop, made more even, same direction."""
    n = len(theta)
    t = np.unwrap(theta)
    way = np.sign(t[-1] - t[0]) or 1.0
    k = np.arange(n)
    line = way * TAU * k / n
    off = t - line
    off0 = np.angle(np.mean(np.exp(1j * off)))
    d = np.angle(np.exp(1j * (off - off0)))
    for _ in range(4):
        d = 0.5 * d + 0.25 * (np.roll(d, 1) + np.roll(d, -1))
    return line + off0 + keep * d


def lid_loops(g, f, eye, M):
    """Opens the skin over the eye and builds lids with an edge, a crease and a hidden inner side."""
    a, e, rho = eye.polar(g.V)
    mid = 0.5 * (eye.U - eye.L)
    ra, re = eye.A + 15, 0.5 * (eye.U + eye.L) + 23
    N = _unit(gradient(f, g.V))
    q = np.hypot(a / ra, (e - mid) / re)
    inside = (q < 1) & (rho < eye.r * 1.9) & (N @ eye.f > -0.2) & (g.V[:, 0] * eye.side > 0.10 * eye.r)
    loop = open_loop(g, inside)
    P = g.V[loop]
    ba, be, br = eye.polar(P)
    th = _even(np.arctan2((be - mid) / re, ba / ra))
    n = len(loop)
    wide = eye.r * (1 + eye.lid)

    def rim(scale=1.0):
        x = np.cos(th)
        aa = eye.A * x * scale
        u, l = eye.lids(eye.A * x)
        ee = np.where(np.sin(th) >= 0, u, l)
        m = 0.5 * (u + l)
        return aa, m + (ee - m) * scale
    ra0, re0 = rim()
    upper = np.sin(th)
    rings, w = [], []
    for s in (0.84, 0.68, 0.53, 0.40, 0.29, 0.19, 0.10, 0.03):
        aa, ee = ra0 + s * (ba - ra0), re0 + s * (be - re0)
        start = eye.point(aa, ee, wide + (br - wide) * smooth(s, 0.3, 1.0))
        rings.append(project(f, start, 5))
        w.append(np.full(n, s))
    for sc, rr in ((1.0, 1 + eye.lid * 0.93), (0.985, 1 + eye.lid * 0.55), (0.99, 1.018), (1.10, 1.014), (1.32, 1.02), (1.6, 1.0)):
        aa, ee = rim(sc)
        rings.append(eye.point(aa, ee, np.full(n, eye.r * rr)))
        w.append(np.full(n, 0.0 if sc <= 1 else 1 - sc))
    k = len(rings)
    tag = 1.0 if eye.side > 0 else -1.0
    ids = add_rings(g, loop, rings, [M["skin"]] * 8 + [M["rim"]] * 3 + [M["rim"]] * 3,
                    tags={"lid": np.concatenate(w), "lidside": np.full(n * k, tag), "lidup": np.tile(upper, k),
                          "lida": np.tile(np.cos(th), k)})
    return dict(loop=loop, rim=ids[8], edge=ids[10], theta=th)


class Mouth:
    """Lips on a curved face: (u, z) around an upright axis inside the head. u = -1..1 from corner to corner."""

    def __init__(self, f, H, z, half, axis=0.0, squeeze=1.0, smile=0.12, upper=0.05, lower=0.065, thick=0.022, bow=0.25, skew=0.0):
        self.f, self.H, self.z, self.axis, self.sq, self.skew = f, H, z, axis, squeeze, skew
        # the angle whose surface point lies half the mouth's width to the side
        p = np.radians(np.linspace(1, 150, 220))
        x = self.at(p, np.full(220, z))[:, 0]
        i = np.argmax(x > half) if (x > half).any() else int(np.argmax(x))
        self.phi, self.half = p[i], half
        self.smile, self.up, self.lo, self.thick, self.bow = smile, upper * H, lower * H, thick * H, bow
        self.room, self.deep = 0.14 * H, 6.6 * self.thick   # how high and how deep the hollow behind the lips may be

    def ray(self, p):
        d = np.stack([np.sin(p) * self.sq, -np.cos(p), np.zeros_like(p)], 1)
        return _unit(d)

    def at(self, p, z, off=0.0):
        D = self.ray(p)
        A = np.stack([np.zeros_like(z), np.full_like(z, self.axis), z], 1)
        O = A + D * 1.6 * self.H * 1.6
        t = trace(self.f, O, -D, far=2.56 * self.H, steps=60)
        return O - t[:, None] * D + (np.zeros_like(z) + off)[:, None] * D

    def line(self, u):
        """Height of the closed lips at u."""
        u = np.clip(u, -1.25, 1.25)
        return self.z + self.half * (self.smile * (np.abs(u) ** 2.2 - 0.35) + self.skew * u)

    def where(self, P):
        p = np.arctan2(P[:, 0] / self.sq, -(P[:, 1] - self.axis))
        return p / self.phi, P[:, 2]


def lip_loops(g, m, M):
    """Opens the closed skin at the mouth: lips, their inner side and a mouth to look into."""
    u, z = m.where(g.V)
    H = m.H
    ru, rz = 1.0 + 0.055 * H / m.half * 1.6, (m.up + m.lo) * 0.5 + 0.075 * H
    mid = m.line(u) + 0.5 * (m.up - m.lo)
    inside = (np.hypot(u / ru, (z - mid) / rz) < 1) & (np.abs(g.V[:, 2] - m.z) < 0.3 * H) & (g.V[:, 1] < m.axis + 0.2 * H)
    inside &= (np.abs(m.f(g.V)) < 0.012 * H) & (np.abs(g.V[:, 0]) < 1.25 * m.half + 0.06 * H)
    i = np.where(inside)[0]   # only what one sees from the front, not the throat behind it at the same height
    inside[i] = np.linalg.norm(g.V[i] - m.at(u[i] * m.phi, z[i]), axis=1) < .05 * H
    loop = open_loop(g, inside)
    bu, bz = m.where(g.V[loop])
    th = _even(np.arctan2((bz - m.line(bu) - 0.5 * (m.up - m.lo)) / rz, bu / ru))
    n = len(loop)
    c, s = np.cos(th), np.sin(th)
    up = s >= 0
    arch = np.abs(s) ** 0.75
    bow = 1 - m.bow * np.exp(-(c / 0.16) ** 2) + 0.35 * m.bow * np.exp(-((np.abs(c) - 0.33) / 0.2) ** 2)
    h = np.where(up, m.up * bow, m.lo * (1 - 0.25 * c * c)) * arch * (1 - .45 * c ** 4)   # both lips run out thin
    sgn = np.where(up, 1.0, -1.0)
    rings, depth, t_ = [], [], []

    def ring(t, off, wide=1.0, eps=0.0):
        uu = c * wide
        zz = m.line(uu) + sgn * (h * t + eps * arch)
        rings.append(m.at(uu * m.phi, zz, off))
        t_.append(np.full(n, t))
        depth.append(np.full(n, off))
    k = m.thick
    bz_ = bz - m.line(bu)
    for s_ in (0.75, 0.5, 0.27, 0.1):
        uu = c * 1.07 + s_ * (bu - c * 1.07)
        zz = m.line(uu) + sgn * h * 1.18 + s_ * (bz_ - sgn * h * 1.18)
        rings.append(m.at(uu * m.phi, zz, 0.0))
        t_.append(np.full(n, 1.18 + s_))
        depth.append(np.zeros(n))
    full = 0.35 + 0.65 * arch
    ring(1.0, 0.10 * k * full, 1.045)
    ring(0.72, 0.62 * k * full, 1.03)
    ring(0.40, 0.95 * k * full, 1.015)
    ring(0.14, 0.72 * k * full, 1.005)
    ring(0.0, 0.18 * k * full, 1.0, 0.0011 * H)
    ring(0.10, -0.75 * k, 1.0)
    nl = len(rings)
    b = m.half
    hu, hd = min(0.55 * b, 0.72 * m.room), min(0.80 * b, 1.07 * m.room)
    for dep, wide, q in ((0.9, 1.0, 0.45), (1.6, 0.98, 0.85), (3.4, 0.9, 1.0), (5.4, 0.72, 0.9), (6.6, 0.4, 0.5)):
        uu = c * wide
        zz = m.line(uu * 0.6) + np.where(up, hu, -hd) * q * arch
        P = m.at(uu * m.phi, zz, -dep * m.deep / 6.6)
        for _ in range(3):   # in a thin muzzle the hollow would come out on the other side
            P = P - (np.maximum(m.f(P) + min(.5 * dep * k, .030 * H), 0) / np.maximum(np.linalg.norm(gradient(m.f, P), axis=1), .3) ** 2)[:, None] * gradient(m.f, P)
        rings.append(P)
        t_.append(np.full(n, -dep))
        depth.append(np.full(n, -dep * m.deep / 6.6))
    r = len(rings)
    mats = [M["skin"]] * 4 + [M["lip"]] * 6 + [M["inner"]] * (r - nl)
    ids = add_rings(g, loop, rings, mats, close=True,
                    tags={"lipt": np.concatenate(t_), "lips": np.tile(s, r), "lipu": np.tile(c, r),
                          "cave": np.repeat((np.arange(r) >= nl).astype(float), n),
                          "lip": np.repeat(((np.arange(r) >= 4) & (np.arange(r) < nl)).astype(float), n)})
    return dict(loop=loop, contact=ids[8], theta=th)


def teeth(m, M, n=8, size=1.0, gap=0.35, lower=True, sharp=0.0):
    """Two rows that follow the lips, and a tongue."""
    out = Geo()
    b, k = m.half, m.thick
    for row in ((1, -1) if lower else (1,)):
        per = 12
        cnt = n if row > 0 else n + 1
        u = np.linspace(-0.80, 0.80, cnt * per + 1) * (1.0 if row > 0 else 0.92)
        cell = np.abs(((np.linspace(0, cnt, len(u))) % 1) - 0.5) * 2  # 0 middle of a tooth, 1 between two
        big = size * (1 - 0.30 * np.abs(u) ** 2) * (0.30 if row > 0 else 0.25) * min(b, m.room)
        notch = 1 - gap * cell ** 10 - sharp * cell ** 1.5
        zt = m.line(u * 0.55) + (0.02 * b if row > 0 else -0.10 * b)
        mid = zt + row * big * (0.5 if row > 0 else 0.62)
        half = 0.5 * big * notch
        if row > 0:
            mid = zt + big * 0.80 - half * 0.9
        off = -k * (1.35 if row > 0 else 1.75)
        path = m.at(u * m.phi, mid, off)
        D = m.ray(u * m.phi)
        t = tube(path, half, 14, flat=0.33 * (0.5 * big.mean() / max(half.mean(), 1e-9)), up=D, mat=M["teeth"])
        a = len(t.V)
        # squarer than an ellipse
        c = np.concatenate([np.repeat(path, 14, 0), path[[0, -1]]])
        q = t.V - c
        q[:, 2] *= 1 + 0.18 * (1 - np.abs(q[:, 2]) / np.maximum(np.abs(q).sum(1), 1e-9))
        t.V = c + q
        t.set("teeth", np.full(a, float(row)))
        out.join(t)
    # tongue: from the back to just behind the lower teeth
    y0 = m.at(np.zeros(1), np.array([m.z]), -k * 2.0)[0]
    s = np.linspace(0, 1, 15)
    L = min(1.25 * b, 5.0 * k + 0.5 * b, m.deep * 1.1)
    path = np.stack([np.zeros(15), y0[1] + (1 - s) * L, m.line(0) - 0.40 * min(b, m.room) + 0.10 * min(b, m.room) * np.sin(s * np.pi * 0.8)], 1)
    r = 0.52 * min(b, 1.14 * m.room) * np.sqrt(np.clip(1 - ((s - 0.35) / 0.66) ** 2, 0.02, 1)) ** 0.8
    t = tube(path, r, 18, flat=0.34, up=(0, 0, 1), mat=M["tongue"])
    dx = t.V[:, 0]
    t.V[:, 2] -= 0.10 * b * np.exp(-(dx / (0.16 * b)) ** 2) * (t.V[:, 2] > np.append(np.repeat(path[:, 2], 18), [9, 9]))
    t.set("tongue", 0.02 + 0.98 * t.data["along"])
    out.join(t)
    out.data.pop("along", None)
    return out


HEADS = {  # half widths in head heights: skull, cheeks, jaw corner, chin; how far the chin comes forward
    "round": (0.42, 0.425, 0.33, 0.13, 0.00), "oval": (0.40, 0.37, 0.27, 0.105, 0.01),
    "square": (0.39, 0.375, 0.345, 0.20, 0.03), "pear": (0.345, 0.42, 0.41, 0.17, 0.00),
    "heart": (0.43, 0.385, 0.235, 0.075, 0.01), "long": (0.335, 0.315, 0.255, 0.115, 0.04),
}


def person_head(s, c, H):
    """The head of a person: distance function, eyes, mouth. s: a dict of numbers in head heights."""
    top, cheek, jaw, chin, out = [x * (1 if i == 4 else s["head_wide"]) for i, x in enumerate(HEADS[s["head"]])]
    jaw, chin, grown = jaw * s["jaw"], chin * s["chin"], float(smooth(s["age"], 7, 20))
    c = _v(c)
    low = {"button": .050, "snub": .036, "bulb": .108, "long": .090, "hook": .108, "broad": .054}[s["nose"]] * s["nose_size"]
    near = .080 - (s["nose_z"] - low - s["mouth_z"])   # the lips need room under the nose
    if near > 0:
        s["nose_z"], s["mouth_z"] = s["nose_z"] + .72 * near, s["mouth_z"] - .28 * near

    def p(x, y, z):
        return c + H * _v(x, y, z)
    b = Blob(sym=True, soft=0.022 * H)
    b.add(ball(p(0, 0.05, 0.13), H * _v(top, 0.44, 0.37)))
    b.add(ball(p(0, -0.03, -0.13), H * _v(cheek * 0.96, 0.35, 0.33)), 0.20 * H)
    b.add(ball(p(jaw * 0.60, -0.02, -0.29), H * _v(jaw * 0.42, 0.19, 0.13)), 0.18 * H)
    b.add(ball(p(0, -0.245 - out - .035 * (s["chin"] - 1), -0.395 - .12 * (s["chin"] - 1)), H * _v(chin, 0.105, 0.085)), 0.115 * H)
    ck = s["cheeks"]
    # the apple of a child's cheek hangs low beside the mouth, a grown one sits high on the bone
    b.add(ball(p(cheek * (.62 + .10 * grown), -.262 + .030 * grown, -.225 + .075 * grown), H * (.112 - .020 * grown) * ck), 0.13 * H)
    b.add(ball(p(0, -.300, s["mouth_z"] + .015), H * _v(.125, .085, .095)), .12 * H)   # the teeth stand behind the lips
    if s["gaunt"] > 0:
        b.cut(ball(p(cheek * 0.92, -0.26, -0.27), H * 0.10 * s["gaunt"]), 0.17 * H)
    r = s["eye"] * H
    ex, ez = s["eye_x"] * H, c[2] + s["eye_z"] * H
    y = trace(b, _v(ex, c[1] - H, ez)[None], _v(0, 1, 0)[None])[0] + c[1] - H
    if s["socket"] > 0:  # hollows give the brow something to sit on
        b.cut(ball((ex * 1.02, y - (1.05 - 0.5 * s["socket"]) * r, ez + 0.05 * r), r * _v(1.05, 1, 0.95)), 0.75 * r)
    if s["brow_bone"] > 0:
        w = s["brow_bone"]
        b.add(limb((ex * 0.25, y - 0.005 * H, ez + 1.05 * r), (ex * 1.4, y + 0.07 * H, ez + 1.0 * r),
                   0.05 * H * w, 0.035 * H * w), 0.15 * H)
    eye = _v(ex, y + r * (1 - s["eye_out"]), ez)
    k = dict(turn=s["eye_turn"], A=s["lid_wide"], U=s["lid_up"], L=s["lid_low"], tilt=s["eye_tilt"], almond=s["almond"],
             lid=s["lid"], shift=3.0)
    eyes = [Eye(eye * _v(sd, 1, 1), r, sd, **k) for sd in (1, -1)]
    bare = Blob(sym=True, soft=b.soft)   # the lips are drawn on the face behind the nose
    bare.ops, bare.lo, bare.hi = list(b.ops), b.lo.copy(), b.hi.copy()
    # the nose
    zn = c[2] + s["nose_z"] * H
    yn = trace(b, _v(0, c[1] - H, zn)[None], _v(0, 1, 0)[None])[0] + c[1] - H
    n, kind = s["nose_size"], s["nose"]
    zb = ez - 0.1 * r
    yb = trace(b, _v(0, c[1] - H, zb)[None], _v(0, 1, 0)[None])[0] + c[1] - H
    q = lambda y_, z_: _v(0, yn - y_ * H * n, zn + z_ * H * n)
    if kind == "button":
        tip, rt = q(0.040, 0.0), 0.056
        b.add(limb((0, yb + 0.022 * H, zb), tip + _v(0, .020 * H, .02 * H), 0.030 * H, 0.040 * H * n), 0.07 * H)
        b.add(ball(tip, H * n * _v(0.058, 0.052, 0.050)), 0.035 * H)
        wing = 0.040
    elif kind == "snub":
        tip, rt = q(0.068, 0.018), 0.05
        b.add(limb((0, yb + 0.014 * H, zb), tip, 0.030 * H, 0.040 * H * n), 0.06 * H)
        b.add(ball(tip, H * n * _v(0.054, 0.05, 0.047)), 0.03 * H)
        wing = 0.040
    elif kind == "bulb":
        tip, rt = q(0.070, -0.01), 0.080
        b.add(limb((0, yb + 0.005 * H, zb), tip + _v(0, 0.02 * H, 0.03 * H), 0.04 * H, 0.055 * H * n), 0.08 * H)
        b.add(ball(tip, H * n * _v(0.084, 0.080, 0.076)), 0.035 * H)
        wing = 0.046
    elif kind == "long":
        tip, rt = q(0.15, -0.03), 0.052
        b.add(limb((0, yb, zb + 0.02 * H), tip, 0.034 * H, 0.046 * H * n), 0.05 * H)
        b.add(ball(tip, H * n * _v(0.056, 0.060, 0.054)), 0.025 * H)
        wing = 0.046
    elif kind == "hook":
        tip, rt = q(0.12, -0.055), 0.05
        mid = _v(0, 0.5 * (yb + tip[1]) - 0.055 * H * n, 0.55 * zb + 0.45 * tip[2])
        b.add(limb((0, yb, zb + 0.02 * H), mid, 0.034 * H, 0.042 * H * n), 0.05 * H)
        b.add(limb(mid, tip, 0.042 * H * n, 0.044 * H * n), 0.025 * H)
        wing = 0.046
    else:  # broad
        tip, rt = q(0.055, 0.0), 0.065
        b.add(limb((0, yb + 0.012 * H, zb), tip, 0.040 * H, 0.050 * H * n), 0.06 * H)
        b.add(ball(tip, H * n * _v(0.068, 0.052, 0.050)), 0.035 * H)
        wing = 0.054
    w = _v(rt * 0.90 * H * n, 0.026 * H * n, -0.014 * H * n)
    b.add(ball(tip + w, H * n * wing * _v(0.90, 1.10, 0.82)), 0.013 * H)
    if s["nostrils"]:
        b.cut(ball(tip + _v(0.58 * rt * H * n, 0.008 * H * n, -(rt * 0.80) * H * n), H * n * _v(0.019, 0.030, 0.019)), 0.012 * H)
    # ears
    e = s["ears"]
    if e > 0:
        xe = float(np.interp(-0.03, [-0.4, 0.2], [cheek, top])) * 0.985
        E = _basis((0, 0.22, 1), (0, 1, 0))
        E = _rot((0, 0, -math.radians(28 + 14 * (e - 1)))) @ E
        o = p(xe + 0.028 * e, 0.075, -0.06)
        b.add(ball(o, H * e * _v(0.040, 0.128, 0.086), E), 0.035 * H)
        d = E @ _v(1, 0, 0)
        b.cut(ball(o + H * e * (0.046 * d + E @ _v(0, 0.018, -0.006)), H * e * _v(0.036, 0.078, 0.050), E), 0.018 * H)
        b.add(ball(o + H * e * (0.006 * d + E @ _v(0, -0.02, -0.058)), H * e * 0.022), 0.02 * H)
        b.add(limb(o + H * e * (.022 * d + E @ _v(0, -.035, .020)), o + H * e * (.022 * d + E @ _v(0, .058, .022)), .012 * H * e, .010 * H * e), .012 * H)   # the inner fold
    skull = b
    f = Blob(sym=True).add(b)
    f.add(ball(eye, r * (1 + s["lid"])), 0.85 * r)
    m = Mouth(bare, H, c[2] + s["mouth_z"] * H, s["mouth"] * H, axis=c[1], smile=s["mouth_smile"],
              upper=s["lip_up"], lower=s["lip_low"], thick=s["lip_thick"], skew=.35 * s["crooked"])
    return dict(skull=skull, f=f, eyes=eyes, mouth=m, nose=tip, nose_r=rt * n * H, c=c, H=H,
                hair_line=s["hair_line"], ear=p(cheek, 0.07, -0.06))


def eyeball(eye, M, iris=0.5, bulge=0.16, detail=48):
    """Sclera, a sunk iris and a clear cornea. The uv map tells the shader where on the iris it is."""
    t = math.asin(min(iris, 0.95))
    n = detail
    r = eye.r
    ang = np.concatenate([[math.pi], np.linspace(math.pi * 0.96, t * 1.12, 16), [t * 1.03, t]])
    slim = lambda x: r * (1 - .12 * smooth(x, 1.30, 1.60))   # behind the lids it is smaller, or it comes through where the face falls away
    prof = [(math.sin(x) * slim(x), math.cos(x) * slim(x)) for x in ang]
    d = math.cos(t) * r
    prof += [(math.sin(t) * r * k, d - 0.17 * r * (1 - k ** 2) ** 0.8 - 0.012 * r) for k in np.linspace(0.985, 0.02, 11)]
    g = lathe(prof, n, "-y", M["eye"], tip=True)
    # the cornea: a clear cap that stands out a little
    cap = [(math.sin(t) * r * k * 1.06, d * 0.995 + bulge * r * (1 - k ** 2) ** 0.75) for k in np.linspace(1, 0.02, 14)]
    h = lathe(cap, n, "-y", M["cornea"], tip=True)
    g.join(h)
    R = eye.R.copy()
    q = g.V.copy()
    g.set("uv", np.stack([q[:, 0] * eye.side, q[:, 2]], 1) / (math.sin(t) * r))
    g.V = eye.c + q @ R.T
    if np.linalg.det(R) < 0:
        g.Q, g.T = g.Q[:, ::-1], g.T[:, ::-1]
    return g


def face_relax(g, f, eyes, steps=14):
    """Evens out the skin around the new openings, then folds the crease of the upper lids."""
    lid, side = g.data.get("lid"), g.data.get("lidside")
    fixed = np.ones(len(g.V), bool)
    for e in eyes:
        fixed &= np.linalg.norm(g.V - e.c, axis=1) > 2.6 * e.r
    fixed = ~fixed
    hold = np.zeros(len(g.V), bool)
    hold |= (np.abs(side) > 0) & (lid < 0.15)
    hold |= g.data["cave"] + g.data["lip"] > 0
    relax(g, f, steps, fixed=hold | ~fixed)
    N = _unit(gradient(f, g.V))
    for e in eyes:
        m = side * e.side > 0
        d = np.exp(-((lid - 0.36) / 0.085) ** 2) * smooth(g.data["lidup"], 0.05, 0.6) * 0.075 * e.r
        d -= np.exp(-((lid - 0.16) / 0.10) ** 2) * smooth(g.data["lidup"], 0.0, 0.5) * 0.035 * e.r
        g.V[m & (lid > 0.05)] -= (d[:, None] * N)[m & (lid > 0.05)]


def features(g, f, h, s):
    """What gives a face its history: corners of the mouth, the groove under the lip, the chin, and with age folds, bags and lines."""
    V, D, H, m, w = g.V, g.data, h["H"], h["mouth"], s["wrinkles"]
    q, (u, z) = (V - h["c"]) / H, m.where(V)
    x, au, v, grown = np.abs(q[:, 0]), np.abs(u), (z - m.line(u)) / H, float(np.interp(s["age"], [6, 18], [.45, 1]))
    hump = lambda a, r: np.exp(-(a / r) ** 2)
    on = (D["cave"] == 0) & (D["lip"] == 0) & (q[:, 1] < .12) & (np.abs(f(V)) < .012 * H)
    d = -.014 * hump(au - 1.17, .12) * hump(v - .006, .022)
    d -= .014 * hump(u, .62) * hump(v + m.lo / H + .026, .017)
    d += .018 * (.4 + .6 * grown) * hump(u, .50) * hump(v + m.lo / H + .095, .042)
    lane = smooth(v, m.up / H - .004, m.up / H + .030) * smooth(q[:, 2], (h["nose"][2] - h["c"][2]) / H - .02, (h["nose"][2] - h["c"][2]) / H - .06)
    d += (.0035 * hump(x - .026, .012) - .0055 * hump(x, .015)) * lane
    k = .22 * max(0.0, grown - .45) / .55 + w
    if k > .05:   # the fold from the nose past the corner of the mouth
        zm, b = (m.z - h["c"][2]) / H, m.half / H
        P = np.array([[h["nose_r"] / H * 1.05, (h["nose"][2] - h["c"][2]) / H + .015], [b * 1.12 + .012, zm + .070], [b * 1.32 + .012, zm + .005], [b * 1.34 + .010, zm - .050]])
        best, side, t_ = np.full(len(V), 9.0), np.zeros(len(V)), np.zeros(len(V))
        for i in range(3):
            a, e = P[i], P[i + 1] - P[i]
            t = np.clip(((x - a[0]) * e[0] + (q[:, 2] - a[1]) * e[1]) / (e @ e), 0, 1)
            dx, dz = x - a[0] - t * e[0], q[:, 2] - a[1] - t * e[1]
            r = np.hypot(dx, dz)
            side, t_ = np.where(r < best, np.sign(dx * -e[1] + dz * e[0]), side), np.where(r < best, (i + t) / 3, t_)
            best = np.minimum(r, best)
        thin = np.sin(np.pi * np.clip(t_ * .86 + .12, 0, 1)) ** .7
        d -= .011 * k * hump(best, .015) * thin
        d += .009 * k * hump(best - .036, .026) * thin * (side > 0)
    if w > 0:
        no = _Noise(int(s["seed"]) + 3)
        for e in h["eyes"]:
            a, el, rho = e.polar(V)
            below, r = e.lids(a)[1] - el, e.r / H * smooth(rho, 2.2 * e.r, 1.6 * e.r)
            mid = smooth(a, -44, -24) * smooth(a, 48, 26) * smooth(x - h["nose_r"] / H, .0, .07)
            d += r * w * (.055 * hump(below - 10, 6) - .060 * hump(below - 22, 5)) * mid
            ax, ay = a - e.A - 2, el - e.tilt
            rr, an = np.hypot(ax, ay), np.degrees(np.arctan2(ay, ax))
            for a0 in (-34, -4, 26):
                d -= r * w * .045 * hump(np.radians(an - a0) * rr, 3.4) * smooth(rr, 6, 13) * smooth(rr, 36, 20)
        z0 = s["eye_z"] + 1.30 * s["eye"] + s["brow_height"] + .062
        for i in range(4):
            zi = z0 + .046 * i + .010 * np.cos(q[:, 0] * 15) + .008 * no(q * _v(6, 0, 0) + 3.3 * i)
            d -= .013 * w * hump(q[:, 2] - zi, .013) * smooth(x, .27, .13) * (.75 + .25 * no(q * _v(5, 0, 0) + 9 * i))
        d += .016 * w * hump(x - .235, .07) * hump(q[:, 2] + .37, .06)
    d *= np.where(D["lidside"] != 0, smooth(D["lid"], .22, .60), 1.0) * on
    g.V = V + (d * H)[:, None] * _unit(gradient(f, V))


class Brow:
    """The line of one brow over the skin."""

    def __init__(self, f, eye, H, height=0.0, length=1.0, angle=0.0, arch=0.35):
        r = eye.r
        self.side, self.H = eye.side, H
        s = np.linspace(0, 1, 15)
        cx, cz = abs(eye.c[0]), eye.c[2]
        x = cx + r * length * (-0.70 + 1.62 * s)
        z = cz + r * (1.12 + eye.lid) + height * H
        z = z + r * arch * np.sin(np.pi * np.clip(s * 0.85 + 0.08, 0, 1)) - r * 0.10 * s - np.tan(math.radians(angle)) * (x - cx)
        O = np.stack([x * eye.side, np.full(15, eye.c[1] - 3 * H), z], 1)
        t = trace(f, O, np.broadcast_to(_v(0, 1, 0), O.shape), far=4 * H)
        for _ in range(14):   # a brow that misses the head comes down until it finds it
            off = np.abs(f(O + t[:, None] * _v(0, 1, 0))) > .01 * H
            if not off.any():
                break
            O[off] += np.stack([-.03 * H * eye.side + 0 * s[off], 0 * s[off], 0 * s[off] - .02 * H], 1)
            t[off] = trace(f, O[off], np.broadcast_to(_v(0, 1, 0), O[off].shape), far=4 * H)
        x = O[:, 0] * eye.side
        self.path = O + t[:, None] * _v(0, 1, 0)
        self.n = _unit(gradient(f, self.path))
        self.s = s

    def near(self, P):
        """Place along the brow (0 inner, 1 outer) and height over it."""
        x = P[:, 0] * self.side
        a = self.path[:, 0] * self.side
        return np.clip((x - a[0]) / (a[-1] - a[0]), -0.4, 1.4), P[:, 2] - np.interp(x, a, self.path[:, 2])


def brow_mesh(b, thick, M, mat="brow", bushy=0.0, seed=1):
    r = thick * b.H * (1.05 - 0.75 * b.s ** 1.7) * smooth(b.s, -0.10, 0.16)
    s = np.linspace(0, 1, 40)
    path = np.stack([np.interp(s, b.s, b.path[:, i]) for i in range(3)], 1)
    n = _unit(np.stack([np.interp(s, b.s, b.n[:, i]) for i in range(3)], 1))
    r = np.interp(s, b.s, r)
    g = tube(path + n * r[:, None] * 0.12, r, 14, flat=0.46, up=n, mat=M[mat])
    if bushy:
        k = _Noise(seed)
        g.V += (k(g.V * _v(1, 1, .35) * 9 / b.H, 2) * bushy * 0.5 * thick * b.H)[:, None] * g.normals()
    g.set("brow", 0.02 + 0.98 * g.data.pop("along")).set("browside", float(b.side))
    return g


def brow_hairs(b, thick, M, seed=1, n=170):
    """The brow as single hairs: upright at the nose, then swept outwards and into each other."""
    rng = np.random.default_rng(seed)
    s = rng.random(n) ** .9
    at = lambda A, s: np.stack([np.interp(s, b.s, A[:, i]) for i in range(3)], 1)
    P, N, T = at(b.path, s), _unit(at(b.n, s)), _unit(at(np.gradient(b.path, axis=0), s))
    X = np.cross(N, T) * -b.side   # up, across the brow
    X = X * np.where(X[:, 2:] < 0, -1, 1)
    r = thick * b.H * (1.05 - .70 * s ** 1.7) * smooth(s, -.16, .20)
    v = rng.uniform(-1, 1, n)
    a = np.radians(np.interp(s, [0, .25, .6, 1], [52, 30, 10, -6]) - 34 * v + rng.normal(0, 6, n))
    D = np.cos(a)[:, None] * T + np.sin(a)[:, None] * X
    L = thick * b.H * (1.10 + .4 * rng.random(n)) * (1.0 - .2 * s) * (1 - .35 * np.maximum(v, 0))
    t = np.array([0, .4, .75, 1.0])
    C = (P + (v * r * .85)[:, None] * X - .3 * L[:, None] * D)[:, None] + (L[:, None] * t)[..., None] * D[:, None] + ((r * .30 + .004 * b.H)[:, None] * np.sin(.35 + t * 2.3) - .001 * b.H)[..., None] * N[:, None]
    U = np.cross(D, N)
    w = thick * b.H * .062 * np.array([.8, 1, .7, .12])[None, :, None] * (.8 + .5 * rng.random((n, 1, 1)))
    V = np.stack([C + w * (math.cos(k) * U[:, None] + math.sin(k) * N[:, None]) for k in (0, TAU / 3, 2 * TAU / 3)], 2).reshape(-1, 3)
    o = (np.arange(n) * 12)[:, None, None]
    j, k = np.meshgrid(np.arange(3), np.arange(3), indexing="ij")
    q = np.stack([j * 3 + k, j * 3 + (k + 1) % 3, j * 3 + 3 + (k + 1) % 3, j * 3 + 3 + k], -1).reshape(1, 9, 4)
    g = Geo(V, (o + q).reshape(-1, 4), (o + np.array([[[2, 1, 0], [9, 10, 11]]])).reshape(-1, 3), mat=M["brow"])
    return g.set("brow", np.repeat(.02 + .98 * s, 12)).set("browside", float(b.side))


def lash_mesh(eye, M, length=0.13, count=3, thick=0.042):
    """A dark line on the upper lid, with a few long lashes towards the outside."""
    out = Geo()
    a = np.linspace(-0.97, 0.985, 34) * eye.A
    e = eye.lids(a)[0]
    s = np.linspace(0, 1, 34)
    rad = eye.r * thick * (0.30 + 0.85 * smooth(s, 0, 0.75)) * smooth(s, 1.04, 0.86)
    path = eye.point(a + 2.5 * smooth(s, .8, 1), e + 0.6 + 1.2 * smooth(s, .8, 1), np.full(34, eye.r * (1 + eye.lid * 1.05)))
    out.join(tube(path, rad, 8, flat=0.8, up=_unit(path - eye.c), mat=M["lash"]))
    for i in range(count):
        k = 0.66 + 0.31 * i / max(count - 1, 1)
        a0 = (2 * k - 1) * eye.A * 0.97
        e0 = float(eye.lids(np.array([a0]))[0][0])
        L = length * (0.55 + 0.6 * k)
        t = np.linspace(0, 1, 8)
        p = eye.point(a0 + 95 * t * (k - 0.35) * L, e0 + 1 + (10 * t + 60 * t * t) * L,
                      eye.r * (1 + eye.lid * 0.95 + L * (1.5 * t - 0.35 * t * t)))
        out.join(tube(p, eye.r * thick * 1.25 * (1 - 0.95 * t ** 1.3), 7, up=_unit(p - eye.c), mat=M["lash"]))
    out.data.pop("along", None)
    u = np.clip(eye.polar(out.V)[0] / eye.A, -1, 1)
    return out.set("lash", 1.0).set("lidup", 1.0).set("lida", u).set("lidside", float(eye.side))


SOUNDS = {  # jaw in degrees, the rest in head heights or as a factor of the mouth's width
    "AA": dict(jaw=22, up=.014, low=.004, wide=1.0),
    "EE": dict(jaw=5.5, up=.022, low=.021, wide=1.30, corner=.010),
    "IH": dict(jaw=8, up=.013, low=.010, wide=1.10),
    "OH": dict(jaw=13, up=.012, low=-.002, wide=.70, out=.026, pw=.45),
    "OO": dict(jaw=5.5, up=.007, low=.002, wide=.46, out=.050, pw=.45),
    "MBP": dict(jaw=-.6, press=.42, wide=.98, out=-.004),
    "FV": dict(jaw=2.0, up=.017, low=-.016, wide=1.02, lowout=-.014),
    "TH": dict(jaw=7, up=.010, low=.004, wide=1.04, tongue=(.75, .50)),
    "L": dict(jaw=11, up=.013, low=.004, wide=1.02, tongue=(.05, 1.0)),
    "SS": dict(jaw=1.8, up=.022, low=.022, wide=1.20),
    "smile": dict(wide=1.36, corner=.088, cheek=1.15, up=.004, low=.003, press=.95),
    "frown": dict(wide=1.02, corner=-.072, up=-.002, low=-.005, chin=1.0, lowout=.005),
    "mouth_wide": dict(wide=1.32, press=.85), "mouth_narrow": dict(wide=.55, out=.020, press=1.05),
    "sneer": dict(up=.044, corner=.012, wide=1.03, nose=1.0, pw=.35),
    "cheek_puff": dict(puff=1.0, press=.72, wide=.93, jaw=0.5),
    "jaw_side": dict(shift=.030),
}


def face_keys(g, f, eyes, mouth, brows, H, pivot, chin_z, nose, nose_r, loose=1.0, jaws=1.0, snout=False, furry=False):
    """All expressions as new point places: {name: V}. Each one moves lids over the ball and lips over the skull."""
    V, D = g.V, g.data
    zero = np.zeros(len(V))
    tag = lambda k: D.get(k, zero)
    keys = {}
    solid = tag("teeth") + tag("tongue") + tag("eye") + tag("cave") != 0
    d0 = f(V)
    face = ~solid & (np.abs(d0) < 0.06 * H)
    cy = pivot[1]
    # ---------------- lids
    for eye in eyes:
        s = ".L" if eye.side > 0 else ".R"
        a, e, rho = eye.polar(V)
        mine = tag("lidside") * eye.side > 0
        i = np.nonzero(mine)[0]
        ai, ei, ri, m = a[i], e[i], rho[i], mine[i]
        ring_a = tag("lida")[i] * eye.A
        u, l = eye.lids(ring_a)
        up = tag("lidup")[i] >= 0
        t = tag("lid")[i]
        edge = t <= 0
        lw = np.where(edge, 1.0, np.clip(1 - t, 0, 1) ** 1.5)

        def lid_to(du, dl):
            e2 = ei + np.where(up, du, dl) * lw
            P = eye.point(ai, e2, ri)
            q = ~edge & (np.abs(e2 - ei) > 0.05)
            if q.any():
                P[q] = project(f, P[q], 3, d0[i][q])
            P[np.abs(e2 - ei) <= 0.05] = V[i][np.abs(e2 - ei) <= 0.05]
            return P
        sh = eye.shut(ring_a)
        dome = np.clip(1 - (ring_a / eye.A) ** 2, 0, 1)
        shut = lid_to(sh - u + 0.4, sh - l - 0.4)
        K = V.copy()
        K[i] = shut
        keys["blink" + s] = K
        half = lid_to(0.5 * (sh - u), 0.5 * (sh - l))
        K = V.copy()
        K[i] += half - 0.5 * (V[i] + shut)
        keys["blink_arc" + s] = K
        # squint: the lower lid does the work, and the cheek pushes it
        K = V.copy()
        K[i] = lid_to(0.15 * (sh - u), 0.92 * (sh - l) * (.75 + .25 * dome))
        c = eye.c + eye.f * eye.r + _v(eye.side * 0.12 * eye.r, 0, -1.75 * eye.r)
        w = np.exp(-(((V - c) / (eye.r * _v(1.15, 1.6, 0.95))) ** 2).sum(1)) * face
        w *= np.where(mine, smooth(tag("lid"), 0.15, 1.0), 1.0)
        j = np.nonzero(w > 0.01)[0]
        K[j] = project(f, K[j] + w[j, None] * _v(0, 0, 0.017 * H), 2, d0[j] + 0.005 * H * w[j])
        keys["squint" + s] = K
        c = np.nonzero(np.abs(K - V).max(1) + np.abs(keys["blink" + s] - V).max(1) > 1e-6)[0]
        F = V.copy()   # squint and blink together must still just close
        both = keys["blink" + s] + np.where((mine & (tag("lid") <= 0.35))[:, None], 0, 0.6 * (K - V))
        F[c] += (both - (K + keys["blink" + s] - V))[c]
        keys["fix_squint_blink" + s] = F
        K = V.copy()
        K[i] = lid_to(10.0 * dome, -5.0 * dome)
        keys["lid_wide" + s] = K
        K = V.copy()
        K[i] = lid_to(0.42 * (sh - u), -0.22 * (u - l) * 0.5)
        keys["look_down" + s] = K
        K = V.copy()
        K[i] = lid_to(10.0 * dome, 0.10 * (sh - l))
        keys["look_up" + s] = K
    # ---------------- brows
    for b, eye in zip(brows, eyes):
        s = ".L" if b.side > 0 else ".R"
        t, dz = b.near(V)
        on = tag("browside") * b.side > 0
        t = np.where(on, tag("brow"), t)
        a, e, rho = eye.polar(V)
        lidfree = smooth(e - eye.lids(a)[0], 9, 24)
        w = np.exp(-np.where(dz > 0, dz / (0.105 * H), dz / (0.060 * H)) ** 2) * lidfree
        w *= smooth(V[:, 0] * b.side, -0.065 * H, 0.065 * H) * smooth(t, 1.4, 1.0) * face
        w = np.where(on, 1.0, w)
        j = np.nonzero(w > 0.01)[0]
        T = np.clip(t[j], 0, 1)
        side = float(b.side)

        def move(dx, dz_, out=0.0):
            K = V.copy()
            dx = dx * np.where(on[j], 1, .4)   # skin that slides as far as the brow folds over itself between the eyes
            K[j] = project(f, V[j] + w[j, None] * (np.stack([dx * side * H, 0 * T, dz_ * H], 1) + (.07 if loose >= 1 else 0) * H * nb), 4, d0[j] + out * H * w[j])   # it comes down from outside: from inside, the forehead tears it in two. Not with animals (loose < 1): there it comes down on the nose and pulls it into a spike
            return K
        L, nb = loose, _unit(gradient(f, V[j]))
        keys["brow_up" + s] = move(0 * T, L * (0.080 + 0.028 * np.sin(np.pi * T)))
        keys["brow_down" + s] = move(-0.060 * (1 - T) * L, -L * (0.155 * (1 - T) ** 0.9 - 0.030 * T), 0.018 * (1 - T))
        keys["brow_sad" + s] = move(-0.026 * (1 - T), L * (0.118 * (1 - T) ** 1.2 - 0.066 * T), 0.008 * (1 - T))
    # ---------------- mouth
    m = mouth
    u, z = m.where(V)
    b = m.half
    low_ = tag("lips") < 0
    ring = np.abs(tag("lips")) + tag("lip") + tag("cave") > 0
    ln = m.line(u)
    v = z - ln
    au = np.abs(u)
    t = tag("lipt")
    cave = tag("cave") > 0
    skin = face & ~cave & (tag("brow") == 0) & (tag("lash") == 0) & (au < 5)
    vs = np.where(ring, np.where(low_, np.minimum(v, 0), np.maximum(v, 0)), v)
    islow = np.where(ring, low_, v < 0).astype(float)
    soft = smooth(-v, -0.08 * H, 0.08 * H)
    apple = float(np.clip(.52 * (min(e_.c[2] - .85 * e_.r for e_ in eyes) - m.z), .045 * H, .105 * H))   # the cheek has its place between mouth and eye, a big eye leaves less of it
    dome = 0.5 * np.maximum(1 - np.minimum(au, 1) ** 2, 0) ** 0.42
    lower = np.where(ring, np.where(low_, 0.5 + dome, 0.5 - dome), soft)
    tied = np.where(tag("lidside") != 0, smooth(tag("lid"), 0.30, 1.0), 1.0)  # lids stay out of the mouth's way
    tied = tied * np.where(skin, smooth(V[:, 1], cy + 0.10 * H, cy - 0.06 * H), 1.0)   # and the mouth ends at the hinge of the jaw
    if snout:   # on a long muzzle it ends softly behind the corners, or the cheeks and their fur fly about
        c = m.at(np.array([m.phi]), np.array([m.line(1.0)]))[0]
        away = np.linalg.norm(V - np.where(V[:, :1] >= 0, 1, -1) * c * _v(1, 0, 0) - c * _v(0, 1, 1), axis=1)
        tied = tied * np.where(skin & (au > .8), np.maximum(smooth(away, 0.26 * H, 0.03 * H), 1 - smooth(au, .8, 1.0)), 1.0)
    jw = lower * smooth(z, chin_z - 0.20 * H, chin_z + 0.02 * H) * smooth(V[:, 1], cy + 0.10 * H, cy - 0.16 * H) * skin
    jw = np.where(cave, np.where(low_, 0.5 + dome, 0.5 - dome), jw) * tied
    jw = np.where(tag("teeth") < 0, 1.0, np.where(tag("tongue") > 0, 0.95, jw))
    jw[tag("teeth") > 0] = 0
    near = smooth(au, 3.2, 1.6)
    ray = m.ray(u * m.phi)
    tan = np.stack([-ray[:, 1], ray[:, 0], np.zeros(len(V))], 1)
    side = np.where(V[:, 0] >= 0, 1.0, -1.0)
    R = np.hypot(V[:, 0], V[:, 1] - m.axis)
    fd = np.where(cave, np.exp(np.minimum(t, 0) / 1.8), 1.0) * (tag("teeth") == 0) * (tag("tongue") == 0)
    actv = (skin & (near > 0) & (tied > 0)) | cave

    def turn(P, deg, w):
        q = P - pivot
        c, s_ = np.cos(np.radians(deg) * w), np.sin(np.radians(deg) * w)
        y, zz = q[:, 1], q[:, 2]
        return pivot + np.stack([q[:, 0], y * c - zz * s_, y * s_ + zz * c], 1)

    def say(jaw=0, up=0, low=0, wide=1, corner=0, out=0, lowout=0, press=1, pw=.62, cheek=0, chin=0, nose_=0,
            puff=0, tongue=None, shift=0, **kw):
        nose_ = kw.get("nose", nose_)
        if corner < -.03:   # sad must also win against a mouth that smiles at rest
            corner = corner - .75 * max(m.smile, 0) * b / H
        if snout:
            wide = 1 + .55 * (wide - 1)
        if furry and (corner > .03 or cheek):   # more pushes the skin of the cheek over its own fur
            wide, corner, cheek = 1 + .7 * (wide - 1), .90 * corner, .10 * cheek
        elif furry and corner < 0:   # a beast smiles at rest: the frown has further to go
            corner *= 1.5
        elif corner > .05:
            corner *= float(np.clip(apple / (.075 * H), .72, 1))
        P = V.copy()
        arch = np.maximum(1 - np.minimum(au, 1) ** 2, 0) ** pw
        gu = 1 - smooth(vs, m.up, max(0.13 * H, m.up * 2.2))
        gl = 1 - smooth(-vs, m.lo, max(0.15 * H, m.lo * 2.2))
        dz = np.where(islow > 0.5, -low * arch * gl, up * arch * gu) * H
        gc = np.exp(-(v / np.where(v > 0, min(0.13 * H, 1.30 * apple), 0.13 * H)) ** 2)   # under a big eye there is no room to push the skin up: it would fold
        ex = 2.5 if corner > .05 else 1.9   # a smile is a bowl that turns up at the ends, not a V
        cu = au ** ex / (1 + au ** (5 * ex)) ** 0.2 * smooth(au, 2.7, 0.9)
        dz += corner * H * cu * gc * np.clip(b / (.135 * H), .85, 1.7)   # a wide mouth needs a deeper bow
        du = (wide - 1) * np.minimum(au, 1) * np.where(au > 1, smooth(au, 2.6, 1.0), 1.0) * np.exp(-(v / (0.16 * H)) ** 2)
        if snout:   # along a muzzle the way to the corner is long: pull by the mouth's width, not by that way
            du = du * np.minimum(1, .8 * b / np.maximum(m.phi * R, 1e-6))
            dz = dz * np.where(skin & (au > 1), .35 + .65 * smooth(au, 1.35, 1.0), 1.0)
        lipz = ring & ~cave & (t <= 1.19)
        dz += np.where(lipz, (press - 1) * vs, 0)
        lift = d0 * np.where(lipz, press, 1.0)
        gp = np.exp(-(v / (0.075 * H)) ** 2) * smooth(au, 1.7, 0.4)
        push = (out + np.where(islow > 0.5, lowout, 0)) * H * gp
        bulge = np.zeros(len(V))
        if cheek:  # the apple of the cheek rises, a fold runs from the nose past the corner
            free, ball_v = smooth(v, 2.3 * apple, 1.1 * apple), 1.45 * apple - .046 * H
            bulge += cheek * 0.024 * H * float(np.clip(apple / (.085 * H), .55, 1)) * np.exp(-((au - 1.80) / 0.60) ** 2 - ((v - ball_v) / (.080 * H)) ** 2) * free
            dz += cheek * 0.19 * apple * np.exp(-((au - 1.80) / 0.65) ** 2 - ((v - ball_v) / (.090 * H)) ** 2) * free
            bulge -= cheek * 0.008 * H * np.exp(-((au - 1.13) / 0.10) ** 2 - ((v - corner * H * .9) / (0.022 * H)) ** 2)   # the corner sinks in
            fold = 1.30 - 0.55 * np.clip(v / (0.12 * H), 0, 1)
            bulge -= cheek * 0.010 * H * np.exp(-((au - fold) / 0.13) ** 2) * smooth(v, -0.03 * H, 0.03 * H) * smooth(v, 0.13 * H, 0.06 * H)
        if chin:
            bulge += chin * 0.016 * H * np.exp(-(au / 0.75) ** 2 - ((v + 0.085 * H) / (0.045 * H)) ** 2)
            bulge -= chin * 0.007 * H * np.exp(-(au / 0.8) ** 2 - ((v + 0.045 * H) / (0.018 * H)) ** 2) * (1 - lipz)
        if puff:
            bulge += puff * 0.055 * H * np.exp(-((au - 1.45) / 0.70) ** 2 - ((v - 0.01 * H) / (0.115 * H)) ** 2)
            bulge += puff * 0.014 * H * np.exp(-(au / 0.9) ** 2 - ((np.abs(v) - 0.055 * H) / (0.035 * H)) ** 2)
        if nose_:
            q = np.abs(V[:, 0]) - 0.9 * nose_r
            w = np.exp(-(q / (0.05 * H)) ** 2 - ((V[:, 2] - nose[2]) / (0.05 * H)) ** 2) * face * (V[:, 1] < nose[1] + .12 * H)
            dz += nose_ * 0.026 * H * w
            bulge += nose_ * .013 * H * np.exp(-((np.abs(V[:, 0]) - 1.75 * nose_r) / (.035 * H)) ** 2 - ((V[:, 2] - nose[2] - .010 * H) / (.040 * H)) ** 2) * (V[:, 1] < nose[1] + .16 * H)   # the fold beside the nose
        dz, du, bulge, push = dz * tied, du * tied, bulge * tied, push * tied
        i = np.nonzero(actv & (np.abs(dz) + np.abs(du) * b + np.abs(push) + np.abs(bulge) + np.abs(lift - d0) > 1e-6))[0]
        q = i[~cave[i]]
        X = V[q] + (du[q] * side[q] * m.phi * R[q])[:, None] * tan[q]
        X[:, 2] += dz[q]
        X = project(f, X, 3, (lift + bulge)[q])
        P[q] = X + push[q, None] * ray[q]
        q = i[cave[i]]
        P[q] += (fd * du * side * m.phi * R)[q, None] * tan[q] + (fd * push)[q, None] * ray[q]
        P[q, 2] += (fd * dz)[q]
        if tongue:
            fw, tu = tongue
            s_ = tag("tongue")
            k = s_ > 0
            P[k] += (fw * 2.9 * m.thick * smooth(s_, 0.15, 0.9))[k, None] * _v(0, -1, 0)
            P[k, 2] += (tu * 0.42 * b * smooth(s_, 0.35, 1.0))[k]
        if jaw:
            P = np.where((jw > 0)[:, None], turn(P, jaw * jaws, jw), P)
        if shift:
            P[:, 0] += shift * H * jw + shift * H * 0.6 * np.exp(-(v / (0.05 * H)) ** 2) * (au < 1.6) * skin * (1 - jw)
        return P
    for name, k in SOUNDS.items():
        keys[name] = say(**k)
    # a wide open mouth pulls the lower lip out of a smile: together they become a laugh, not a scream
    laugh = say(jaw=21, up=.004, low=.006, wide=1.36, corner=.108, cheek=1.35, press=.9, pw=.55)
    laugh[tag("teeth") > 0, 2] -= .013 * H   # and shows its teeth
    keys["fix_smile_AA"] = V + (laugh - (keys["smile"] + keys["AA"] - V))
    return keys


# ------------------------------------------------------------------ colors and materials

COLORS = {"red": "#B8302A", "brick": "#9A4A36", "orange": "#DB7430", "mustard": "#D9A02B", "yellow": "#E9B52C", "cream": "#EFE3C8", "beige": "#CDB791", "brown": "#6B4630",
          "olive": "#75783F", "green": "#4F8A48", "moss": "#5E6B3A", "mint": "#9CCDB0", "teal": "#1E7F7D", "turquoise": "#3DB3AE", "sky": "#86B9D9", "blue": "#35629A", "navy": "#23314F",
          "violet": "#74539C", "purple": "#74539C", "lilac": "#B29BCB", "pink": "#DD89A4", "rose": "#C4667A", "wine": "#6E2436", "white": "#EFEAE0", "silver": "#B9BABC", "grey": "#85868A",
          "gray": "#85868A", "charcoal": "#3A3D42", "black": "#1B1A1C", "gold": "#CFA044"}


def rgb(c, names=None):
    """'#E8B08F' or a color word to linear numbers; three numbers stay what they are."""
    if isinstance(c, str):
        w = {**COLORS, **(names or {})}
        x = w.get(c.lower(), c).lstrip("#")
        x = "".join(2 * k for k in x) if len(x) == 3 else x
        if not re.fullmatch("[0-9a-fA-F]{6}", x):
            raise ValueError("color: %r. Write '#RRGGBB' or one of: %s" % (c, ", ".join(w)))
        return np.array([x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in (int(x[i:i + 2], 16) / 255 for i in (0, 2, 4))])
    return _v(c)[:3]


SKINS = {  # as much light as skin gives back. Lighter looks right in this table and like chalk in every lamp
         "porcelain": "#DAAE95", "fair": "#D09D7C", "peach": "#C58F6A", "olive": "#AD815B", "tan": "#9D6E4C", "brown": "#80573E", "deep": "#684432", "ebony": "#52362A"}
HAIRS = {"black": "#17120F", "dark": "#2E1D15", "brown": "#5A3622", "chestnut": "#7A3E22", "ginger": "#C4551E",
         "blond": "#D9A95B", "straw": "#EBCB88", "grey": "#9A9692", "white": "#E9E4DC", "blue": "#2A5DA8",
         "pink": "#E0709A", "teal": "#1E8C8A", "red": "#A8201F", "green": "#4B8B3B"}
IRISES = {"brown": "#5A2F14", "hazel": "#7A5522", "green": "#437A3A", "blue": "#2E6CA3", "grey": "#647A88",
          "amber": "#B87818", "violet": "#7A50B0", "black": "#2A1A12", "ice": "#8FC7E8", "gold": "#F0B428"}


class _Nodes:
    """Short way to write shaders: n("ShaderNodeX", input=value or another node's output) -> output."""

    def __init__(self, name):
        self.mat = bpy.data.materials.new(name)
        self.t = self.mat.node_tree
        self.t.nodes.clear()
        self.x = 0

    def __call__(self, kind, _out=0, _set=None, **ins):
        k = self.t.nodes.new("ShaderNode" + kind)
        self.x += 40
        k.location = (self.x, -(self.x * 7 % 600))
        for a, b in (_set or {}).items():
            setattr(k, a, b)
        for a, b in ins.items():
            s = k.inputs[int(a[1:])] if a[0] == "_" else k.inputs[a.replace("_", " ")]
            if isinstance(b, bpy.types.NodeSocket):
                self.t.links.new(b, s)
            elif b is not None:
                if s.type == "RGBA" and len(b) == 3:
                    b = (*b, 1)
                s.default_value = b if not isinstance(b, np.ndarray) else b.tolist()
        return k.outputs[_out]

    def attr(self, name, vec=False):
        return self("Attribute", 1 if vec else (0 if vec is None else 2), {"attribute_name": name})

    def color(self, name="Col"):
        return self("Attribute", 0, {"attribute_name": name})

    def m(self, op, a, b=0.0, c=0.0, clamp=False):
        return self("Math", 0, {"operation": op, "use_clamp": clamp}, _0=a, _1=b, _2=c)

    def ramp(self, x, a, b, lo=0.0, hi=1.0):
        return self("MapRange", 0, {"interpolation_type": "SMOOTHSTEP"}, _0=x, _1=a, _2=b, _3=lo, _4=hi)

    def mix(self, f, a, b, how="MIX"):
        a, b = [(*x, 1) if not isinstance(x, bpy.types.NodeSocket) and len(x) == 3 else x for x in (a, b)]
        return self("Mix", 2, {"data_type": "RGBA", "blend_type": how, "clamp_factor": True}, _0=f, _6=a, _7=b)

    def noise(self, vec, scale, detail=2.0, rough=0.5, distort=0.0, color=False):
        return self("TexNoise", 1 if color else 0, None, Vector=vec, Scale=scale, Detail=detail, Roughness=rough, Distortion=distort)

    def bump(self, h, strength, dist=0.001, normal=None):
        k = dict(Strength=strength, Distance=dist, Height=h)
        if normal is not None:
            k["Normal"] = normal
        return self("Bump", 0, None, **k)

    def done(self, shader, target="ALL"):
        o = self.t.nodes.new("ShaderNodeOutputMaterial")
        o.target = target
        o.location = (self.x + 300, 0)
        self.t.links.new(shader, o.inputs[0])
        return self.mat

    def principled(self, **k):
        return self("BsdfPrincipled", 0, None, **k)


def _rest(n):
    return n("Attribute", 1, {"attribute_name": "rest"})


def skin_material(name, size=1.0, style="film", rough=0.50, pores=0.35, freckles=0.0, sss=None):
    """Skin from the painted attribute Col. size: head height in metres. style: film, clay, felt, rubber."""
    n = _Nodes(name)
    p = _rest(n)
    col = n.color()
    k = 1 / size
    if style == "clay":
        prints = n("TexWave", 1, {"wave_type": "RINGS"}, Vector=p, Scale=22 * k, Distortion=5.0, Detail=1.0, Detail_Scale=0.6)
        spots = n.ramp(n.noise(p, 6 * k, 2), 0.52, 0.62)
        h = n.m("ADD", n.m("MULTIPLY", n.m("MULTIPLY", prints, spots), 0.25), n.m("MULTIPLY", n.noise(p, 9 * k, 3), 1.6))
        b = n.bump(h, 0.42, 0.012 * size)
        c = n.mix(n.ramp(n.noise(p, 4 * k, 3), 0.35, 0.7), col, n.mix(1.0, col, (0.86, 0.84, 0.84), "MULTIPLY"))
        return n.done(n.principled(Base_Color=c, Roughness=0.52, Normal=b, Subsurface_Weight=0.35, Subsurface_Scale=0.02 * size,
                                   Subsurface_Radius=(1, .6, .5), Specular_IOR_Level=0.35))
    if style == "felt":
        f = n.noise(p, 120 * k, 4, 0.8)
        b = n.bump(n.m("ADD", f, n.m("MULTIPLY", n.noise(p, 14 * k, 2), 1.5)), 0.6, 0.006 * size)
        c = n.mix(n.ramp(f, 0.3, 0.7), n.mix(1.0, col, (0.72, 0.70, 0.70), "MULTIPLY"), col)
        return n.done(n.principled(Base_Color=c, Roughness=0.95, Normal=b, Sheen_Weight=0.7, Sheen_Roughness=0.4,
                                   Specular_IOR_Level=0.1, Subsurface_Weight=0.2, Subsurface_Scale=0.02 * size))
    # nobody has one color: red patches, small ones that are deeper between them
    c = n.mix(n.ramp(n.noise(p, 5 * k, 3, 0.55), 0.42, 0.75, 0, 0.45), col, n.mix(1.0, col, (1.0, 0.78, 0.70), "MULTIPLY"))
    c = n.mix(n.ramp(n.noise(p, 17 * k, 3, 0.6), 0.48, 0.72, 0, 0.30), c, n.mix(1.0, c, (.94, .84, .78), "MULTIPLY"))
    if freckles:
        f = n("TexVoronoi", 0, {"feature": "F1"}, Vector=p, Scale=42 * k, Randomness=1.0)
        dots = n.m("MULTIPLY", n.ramp(f, 0.27, 0.12), n.ramp(n.noise(p, 20 * k, 1), 0.42, 0.56))
        c = n.mix(n.m("MULTIPLY", n.m("MULTIPLY", dots, n.attr("freckle")), freckles), c,
                  n.mix(1.0, col, (0.62, 0.36, 0.24), "MULTIPLY"))
    b = n.bump(n.m("ADD", n.noise(p, 95 * k, 2, 0.6), n.m("MULTIPLY", n.noise(p, 24 * k, 2), 0.6)), pores, 0.0016 * size)
    r = n.m("ADD", rough - 0.07, n.m("MULTIPLY", n.noise(p, 11 * k, 2), 0.14))
    r = n("Mix", 0, None, _0=n.attr("wet"), _2=r, _3=0.16)   # a wet nose, lips
    m = n.done(n.principled(Base_Color=c, Roughness=r, Normal=b, Subsurface_Weight=1.0 if sss is None else sss,
                            Subsurface_Radius=n("Mix", 1, {"data_type": "VECTOR"}, _0=n.ramp(n.attr("sss"), 0.25, 1.0), _4=(.60, .52, .46), _5=(1.0, 0.46, 0.30)),   # more red than this, and what is lost in the hollow of the mouth leaves green lips
                            Subsurface_Scale=n.m("MULTIPLY", n.attr("sss"), 0.016 * size),
                            Specular_IOR_Level=n.m("ADD", .45, n.m("MULTIPLY", n.m("MINIMUM", n.attr("wet"), 0), .45)), Coat_Weight=0.06, Coat_Roughness=0.30,   # wet -1: inside the mouth nothing shines
                            Sheen_Weight=0.10, Sheen_Roughness=0.35, Sheen_Tint=(1, .80, .70)))
    m.use_sss_translucency = m.use_thickness_from_shadow = True   # EEVEE: ears against the light
    return m


def _dial(n, arm, prop, default):
    """A number the person can change and animate on the armature: arm["pupil"]."""
    v = n("Value", 0)
    v.default_value = default
    if arm is not None:
        d = v.driver_add("default_value").driver
        d.type = "AVERAGE"
        q = d.variables.new()
        q.type = "SINGLE_PROP"
        q.targets[0].id = arm
        q.targets[0].data_path = '["%s"]' % prop
    return v


def eye_material(name, iris, arm=None, ring=None, white="#DDD3CB", slit=0.0, glow=0.06):
    """The ball with its iris. slit: 0 round pupil, 1 upright cat's slit, -1 lying goat's slit."""
    n = _Nodes(name)
    iris = rgb(iris, IRISES)
    ring = rgb(ring, IRISES) if ring is not None else np.clip(iris * _v(1.5, 1.25, 0.7) + 0.05, 0, 1)
    uv = n("Attribute", 1, {"attribute_name": "iris"})
    s = n("SeparateXYZ", 0, None, Vector=uv)
    x, y = s, s.node.outputs[1]
    r = n.m("SQRT", n.m("ADD", n.m("MULTIPLY", x, x), n.m("MULTIPLY", y, y)))
    pup = _dial(n, arm, "pupil", 0.44)
    if slit:
        a, b = (1.9, 0.62) if slit > 0 else (0.62, 1.9)
        pr = n.m("SQRT", n.m("ADD", n.m("POWER", n.m("ABSOLUTE", n.m("MULTIPLY", x, a)), 1.6), n.m("POWER", n.m("ABSOLUTE", n.m("MULTIPLY", y, b)), 1.6)))
    else:
        pr = r
    ang = n.m("ARCTAN2", y, x)
    v = n("CombineXYZ", 0, None, X=n.m("COSINE", ang), Y=n.m("SINE", ang), Z=n.m("MULTIPLY", r, 0.35))
    fib = n.noise(v, 7.0, 4, 0.7)
    fine = n.noise(v, 19.0, 2, 0.6)
    c = n.mix(n.ramp(n.m("ADD", r, n.m("MULTIPLY", n.m("SUBTRACT", fib, 0.5), 0.5)), 0.42, 0.78), ring, iris)
    c = n.mix(n.ramp(fine, 0.35, 0.72, 0, 0.6), c, n.mix(1.0, c, (0.45, 0.42, 0.42), "MULTIPLY"))
    # light falls through the cornea and collects on the far side: the lower half is brighter
    c = n.mix(1.0, c, n("CombineColor", 0, None, Red=n.ramp(y, 0.75, -0.7, 0.42, 1.40), Green=n.ramp(y, 0.75, -0.7, 0.42, 1.40),
                        Blue=n.ramp(y, 0.75, -0.7, 0.42, 1.40)), "MULTIPLY")
    c.node.clamp_result = False
    c = n.mix(n.ramp(r, 0.74, 0.99), c, tuple(iris * 0.10))
    c = n.mix(n.ramp(pr, n.m("ADD", pup, 0.045), n.m("SUBTRACT", pup, 0.03)), c, (0.004, 0.004, 0.005))
    w = rgb(white)
    p = _rest(n)
    wc = n.mix(n.ramp(r, 1.35, 2.4), w, w * _v(0.92, 0.70, 0.64))
    isw = n.ramp(r, 0.985, 1.05)
    col = n.mix(n.ramp(y, 1.0, .40, .62, 0), n.mix(isw, c, wc), (.05, .035, .04))   # the shadow of the upper lid
    glowc = n.mix(isw, c, (0, 0, 0))
    sh = n.principled(Base_Color=col, Roughness=n.mix(isw, (.55, .55, .55), (.12, .12, .12)), Specular_IOR_Level=n.m("MULTIPLY", isw, 0.4),
                      Subsurface_Weight=n.m("MULTIPLY", isw, 0.25), Subsurface_Scale=0.003, Emission_Color=glowc, Emission_Strength=glow)
    return n.done(sh)


def cornea_material(name, arm=None):
    """Clear and wet, with a small light that never goes out: arm["catchlight"] is its strength."""
    n = _Nodes(name)
    fr = n("Fresnel", 0, None, IOR=1.42)
    wet = n("BsdfAnisotropic", 0, None, Color=(1, 1, 1), Roughness=0.02)
    clear = n("BsdfTransparent", 0, None, Color=(1, 1, 1))
    sh = n("MixShader", 0, None, _0=n.m("MULTIPLY", fr, 1.0, clamp=True), _1=clear, _2=wet)
    nrm = n("VectorTransform", 0, {"vector_type": "NORMAL", "convert_from": "WORLD", "convert_to": "CAMERA"},
            Vector=n("NewGeometry", 1))

    def spot(x, y, a, b):
        d = n("VectorMath", 1, {"operation": "DOT_PRODUCT"}, _0=nrm, _1=_unit(_v(x, y, -1.0)))
        return n.ramp(d, math.cos(math.radians(b)), math.cos(math.radians(a)))
    k = n.m("ADD", spot(-0.29, 0.25, 1.0, 5.0), n.m("MULTIPLY", spot(0.26, -0.30, 1.5, 6.5), 0.30))
    lp = n("LightPath", 0)
    e = n("Emission", 0, None, Color=(1, 1, 1), Strength=n.m("MULTIPLY", n.m("MULTIPLY", k, lp), n.m("MULTIPLY", _dial(n, arm, "catchlight", 1.0), 2.2)))
    m = n.done(n("AddShader", 0, None, _0=sh, _1=e))
    m.surface_render_method = "BLENDED"
    m.use_transparent_shadow = True
    return m


def plain_material(name, color, rough=0.5, metal=0.0, sss=0.0, coat=0.0, sheen=0.0, size=1.0, attr=False, bump=0.0, scale=40, spec=0.5):
    n = _Nodes(name)
    c = n.color() if attr else tuple(rgb(color))
    k = dict(Base_Color=c, Roughness=rough, Metallic=metal, Subsurface_Weight=sss, Subsurface_Scale=0.02 * size,
             Coat_Weight=coat, Coat_Roughness=0.1, Sheen_Weight=sheen, Specular_IOR_Level=spec)
    if bump:
        k["Normal"] = n.bump(n.noise(_rest(n), scale / size, 3, 0.6), bump, 0.004 * size)
    return n.done(n.principled(**k))


def hair_material(name, color, var=0.25, gloss=0.35, mesh=False, size=1.0):
    """Hair: a real hair shader for Cycles, a quick one for EEVEE."""
    n = _Nodes(name)
    c = rgb(color, HAIRS)
    if mesh:
        p = _rest(n)
        s = n.noise(n("Mapping", 0, None, Vector=p, Scale=(1, 1, 0.25)), 260 / size, 3, 0.7)
        col = n.mix(s, tuple(c * 0.7), tuple(np.clip(c * 1.25, 0, 1)))
        return n.done(n.principled(Base_Color=col, Roughness=0.75, Normal=n.bump(s, 0.35, 0.002 * size), Specular_IOR_Level=0.2))
    ran = n("HairInfo", 5)
    along = n("HairInfo", 1)
    col = n.color("Col")
    col = n.mix(1.0, col, n("CombineColor", 0, None, Red=n.ramp(along, 0, 0.8, 0.55, 1.08), Green=n.ramp(along, 0, 0.8, 0.52, 1.08),
                            Blue=n.ramp(along, 0, 0.8, 0.50, 1.08)), "MULTIPLY")
    v = n.ramp(ran, 0, 1, 1 - var, 1 + var)
    col = n("HueSaturation", 0, None, Hue=0.5, Saturation=1.0, Value=v, Fac=1.0, Color=col)
    hs = n("BsdfHairPrincipled", 0, {"model": "CHIANG", "parametrization": "COLOR"}, Color=col, Roughness=gloss, Radial_Roughness=0.45,
           Coat=0.05, IOR=1.5)
    n.done(hs, "CYCLES")
    col = n("Gamma", 0, None, Color=col, Gamma=.80)   # light does not go from hair to hair here: dark hair would be much darker than in Cycles
    col = n.mix(1.0, col, n("CombineColor", 0, None, **{k: n.ramp(along, 0, .45, .62, 1.0) for k in ("Red", "Green", "Blue")}), "MULTIPLY")   # nor does one hair darken the next: near the skin it has to be painted
    return n.done(n.principled(Base_Color=col, Roughness=0.46, Specular_IOR_Level=0.15, Specular_Tint=n.mix(.6, (1, 1, 1), col)), "EEVEE")


# ------------------------------------------------------------------ from numbers to Blender objects

def _link(ob, coll):
    (coll or bpy.context.scene.collection).objects.link(ob)
    ob["astrid_kit"] = True   # made here: only what carries this mark is ever replaced or removed
    return ob


def mesh_object(name, g, mats, coll=None, sub=(1, 1)):
    """Geo -> mesh object with materials, colors and rest places."""
    me = bpy.data.meshes.new(name)
    nq, nt = len(g.Q), len(g.T)
    me.vertices.add(len(g.V))
    me.vertices.foreach_set("co", g.V.astype(np.float32).ravel())
    me.loops.add(4 * nq + 3 * nt)
    me.loops.foreach_set("vertex_index", np.concatenate([g.Q.ravel(), g.T.ravel()]).astype(np.int32))
    me.polygons.add(nq + nt)
    me.polygons.foreach_set("loop_start", np.concatenate([np.arange(nq) * 4, 4 * nq + np.arange(nt) * 3]).astype(np.int32))
    for m in mats:
        me.materials.append(m)
    me.polygons.foreach_set("material_index", np.concatenate([g.mq, g.mt]).astype(np.int32))
    me.update(calc_edges=True)
    me.validate()
    me.shade_smooth()
    for key, kind in (("Col", "FLOAT_COLOR"), ("rest", "FLOAT_VECTOR"), ("iris", "FLOAT_VECTOR"), ("freckle", "FLOAT"), ("sss", "FLOAT"), ("wet", "FLOAT"),
                      ("line", "FLOAT")):
        a = g.V if key == "rest" else g.data.get({"iris": "uv"}.get(key, key))
        if a is None:
            continue
        at = me.attributes.new(key, kind, "POINT")
        if kind == "FLOAT_COLOR":
            at.data.foreach_set("color", np.concatenate([a, np.ones((len(a), 1))], 1).astype(np.float32).ravel())
        elif kind == "FLOAT_VECTOR":
            a = a if a.shape[1] == 3 else np.concatenate([a, np.zeros((len(a), 1))], 1)
            at.data.foreach_set("vector", a.astype(np.float32).ravel())
        else:
            at.data.foreach_set("value", a.astype(np.float32))
    ob = _link(bpy.data.objects.new(name, me), coll)
    if sub:
        s = ob.modifiers.new("Smooth", "SUBSURF")
        s.levels, s.render_levels = sub
        s.uv_smooth = "NONE"
    return ob


def _drive(target, path, expr, **vars_):
    """A driver without Python's slow path where it can be avoided. vars_: name=(object, data path)."""
    d = target.driver_add(path).driver
    d.type = "SCRIPTED"
    for k, (ob, p) in vars_.items():
        v = d.variables.new()
        v.name = k
        v.type = "SINGLE_PROP"
        v.targets[0].id_type = "KEY" if isinstance(ob, bpy.types.Key) else "OBJECT"
        v.targets[0].id = ob
        v.targets[0].data_path = p
    d.expression = expr
    return d


def add_keys(ob, keys):
    """Shape keys from {name: places}, and the correctives that follow by themselves."""
    ob.shape_key_add(name="Basis", from_mix=False)
    sk = ob.data.shape_keys
    for name, P in keys.items():
        k = ob.shape_key_add(name=name, from_mix=False)
        k.data.foreach_set("co", np.asarray(P, np.float32).ravel())
        k.slider_min, k.slider_max = -0.5, 1.5
        k.value = 0
    at = lambda n: (sk, 'key_blocks["%s"].value' % n)
    B = sk.key_blocks
    for s in (".L", ".R"):
        if "blink_arc" + s in B:
            _drive(B["blink_arc" + s], "value", "4*b*(1-b) if 0<b<1 else 0", b=at("blink" + s))
            _drive(B["fix_squint_blink" + s], "value", "max(0,min(1,a))*max(0,min(1,b))", a=at("squint" + s), b=at("blink" + s))
    if "fix_smile_AA" in B:
        _drive(B["fix_smile_AA"], "value", "max(0,min(1,a))*max(0,min(1,b))", a=at("smile"), b=at("AA"))
    return sk


# ------------------------------------------------------------------ skeleton and weights

class Bones:
    """Named bones with places, and chains that know which part of the body belongs to them."""

    def __init__(self, T):
        self.T, self.b, self.chains, self.roles = T, {}, [], {}

    def add(self, name, a, b, up, parent=None, deform=True, both=False, connect=False):
        """up: the way the bone's end swings when its x rotation grows. both: also mirrored as .R."""
        a, b, up = _v(a), _v(b), _v(up)
        if both:
            m = _v(-1, 1, 1)
            two = lambda p, s: p + s if p and p.endswith(("arm", "hand", "leg", "foot", "toe", "shoulder", "thigh", "shin")) or (p or "").startswith(("f_", "ear", "wing", "thumb", "mch", "ik", "lookat")) else p
            self.b[name + ".L"] = dict(a=a, b=b, up=up, parent=two(parent, ".L"), deform=deform, connect=connect)
            self.b[name + ".R"] = dict(a=a * m, b=b * m, up=up * m, parent=two(parent, ".R"), deform=deform, connect=connect)
        else:
            self.b[name] = dict(a=a, b=b, up=up, parent=parent, deform=deform, connect=connect)

    def chain(self, kind, names, field, tau, radius=None, both=False, curve=False):
        """names: bones from root to tip. field: the shape they carry. radius: soft zone at each joint. curve: a bent chain, a tail or a back."""
        if both:
            m = _v(-1, 1, 1)
            # the other side is always further away than it looks: legs do not pull at each other
            self.chain(kind, [n + ".L" for n in names], lambda P, f=field: f(P) + 3 * np.maximum(-P[:, 0], 0), tau, radius, curve=curve)
            self.chain(kind, [n + ".R" for n in names], lambda P, f=field: f(P * m) + 3 * np.maximum(P[:, 0], 0), tau, radius, curve=curve)
        else:
            self.chains.append(dict(kind=kind, names=names, field=field, tau=tau, radius=radius, curve=curve))

    def weights(self, P, tau=1.0, only=None, smooth_net=None, rounds=5):
        """(points, bones) and the bone names: near a joint two bones share a point softly."""
        use = [c for c in self.chains if only is None or c["kind"] in only]
        D = np.stack([c["field"](P) for c in use], 1)
        ta = np.array([c["tau"] for c in use]) * tau
        m = np.exp(-np.clip((D - D.min(1, keepdims=True)) / ta, 0, 40))
        m /= m.sum(1, keepdims=True)
        names = [n for n in self.b if self.b[n]["deform"]]
        ix = {n: i for i, n in enumerate(names)}
        W = np.zeros((len(P), len(names)))
        for k, c in enumerate(use):
            left = m[:, k].copy()
            nm = c["names"]
            if c["curve"]:   # how far along the line of the bones, not on which side of a plane
                J = np.array([self.b[n]["a"] for n in nm] + [self.b[nm[-1]]["b"]])
                D = np.diff(J, axis=0)
                L = np.linalg.norm(D, axis=1)
                S = np.append(0, np.cumsum(L))
                t = np.stack([np.clip((P - J[i]) @ D[i] / L[i] ** 2, 0, 1) for i in range(len(nm))], 1)
                d = np.stack([((P - J[i] - t[:, i:i + 1] * D[i]) ** 2).sum(1) for i in range(len(nm))], 1)
                h = np.exp(-(np.sqrt(d) - np.sqrt(d.min(1, keepdims=True))) / (.12 * L.mean()))
                s = (h * (S[:-1] + t * L)).sum(1) / h.sum(1)
                for j in range(len(nm) - 1, 0, -1):
                    rr = min(c["radius"][j - 1] if c["radius"] else .03 * self.T, .5 * L[j - 1], .5 * L[j])
                    w = smooth(s, S[j] - rr, S[j] + rr)
                    W[:, ix[nm[j]]] += left * w
                    left = left * (1 - w)
                W[:, ix[nm[0]]] += left
                continue
            for j in range(len(nm) - 1, 0, -1):   # from the tip inwards
                A, B = self.b[nm[j - 1]], self.b[nm[j]]
                J = B["a"]
                n = _unit(_unit(A["b"] - A["a"]) + _unit(B["b"] - B["a"]))
                rr = c["radius"][j - 1] if c["radius"] else 0.03 * self.T
                w = smooth((P - J) @ n, -rr, rr)
                # behind a joint the tip must not grab points of a far bend
                w *= smooth(np.linalg.norm(P - J, axis=1), 6 * np.linalg.norm(B["b"] - B["a"]) + 4 * rr, 3 * np.linalg.norm(B["b"] - B["a"]) + 2 * rr)
                W[:, ix[nm[j]]] += left * w
                left = left * (1 - w)
            W[:, ix[nm[0]]] += left
        if smooth_net is not None:
            for _ in range(rounds):
                W = 0.5 * W + 0.5 * smooth_net(W)
        W[W < 0.004] = 0
        return W / np.maximum(W.sum(1, keepdims=True), 1e-9), names


def put_weights(ob, W, names):
    for i, n in enumerate(names):
        w = W[:, i]
        k = np.nonzero(w > 0)[0]
        if not len(k):
            continue
        vg = ob.vertex_groups.new(name=n)
        q = np.round(w[k], 3)
        for val in np.unique(q):
            vg.add(k[q == val].tolist(), float(val), "REPLACE")


@contextlib.contextmanager
def _editing(ob):
    """Edit mode for one armature. Selection, active object and mode of the person are the same afterwards."""
    vl, home = bpy.context.view_layer, bpy.context.scene.collection
    act, sel, lent = vl.objects.active, [o for o in vl.objects if o.select_get()], ob.name not in vl.objects
    mode = act.mode if act else "OBJECT"
    if mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    if lent:   # its collection is switched off in this view layer
        home.objects.link(ob)
    seen = ob.hide_viewport, ob.hide_get(), ob.hide_select
    ob.hide_viewport = ob.hide_select = False
    ob.hide_set(False)
    vl.update()
    for o in sel:
        o.select_set(False)
    vl.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        yield ob.data.edit_bones
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
        ob.select_set(False)
        ob.hide_set(seen[1])
        ob.hide_viewport, ob.hide_select = seen[0], seen[2]
        if lent:
            home.objects.unlink(ob)
        for o in sel:
            o.select_set(True)
        vl.objects.active = act
        if mode != "OBJECT":
            bpy.ops.object.mode_set(mode=mode)


def make_rig(name, B, coll, limbs, fingers=None, eyes=None):
    """Armature from Bones. limbs: (upper, lower, end, ik control, pole) names without side."""
    ar = bpy.data.armatures.new(name)
    ob = _link(bpy.data.objects.new(name, ar), coll)
    with _editing(ob) as eb:
        for n, b in B.b.items():
            e = eb.new(n)
            e.head, e.tail = b["a"].tolist(), b["b"].tolist()
            e.align_roll(Vector(b["up"].tolist()))
            e.use_deform = b["deform"]
        for n, b in B.b.items():
            if b["parent"]:
                eb[n].parent = eb[b["parent"]]
                eb[n].use_connect = b["connect"]
    pb = ob.pose.bones
    for p in pb:
        p.rotation_mode = "XYZ"
    main, helper = ar.collections.new("Controls"), ar.collections.new("Bones")
    helper.is_visible = True
    for upper, lower, end, ctl, pole in limbs:
        for s in (".L", ".R"):
            up, lo, ha = pb[upper + s], pb[lower + s], pb[end + s]
            c = lo.constraints.new("IK")
            c.target, c.subtarget = ob, ("mch_" + end + s)
            c.pole_target, c.pole_subtarget = ob, pole + s
            c.chain_count, c.use_stretch = 2, True
            up.ik_stretch = lo.ik_stretch = 0.02
            c.pole_angle = _pole_angle(up.bone, lo.bone, Vector(B.b[pole + s]["a"].tolist()))
            ha.bone.inherit_scale = "NONE"
            for kind in ("COPY_ROTATION", "COPY_SCALE"):
                k = ha.constraints.new(kind)
                k.target, k.subtarget = ob, "mch_" + end + s
    for _ in range(3):   # the rest pose must be the pose it was built in, to a hundredth of a degree
        bpy.context.view_layer.update()
        for upper, lower, end, ctl, pole in limbs:
            for s in (".L", ".R"):
                a, m = pb[upper + s].bone.matrix_local.to_3x3(), pb[upper + s].matrix.to_3x3()
                c = next(c for c in pb[lower + s].constraints if c.type == "IK")
                x = m.col[0].normalized()
                c.pole_angle -= math.atan2(x.dot(-a.col[2].normalized()), x.dot(a.col[0].normalized())) * 1.0
    if fingers:
        for bone, ctl, amount, axis in fingers:
            c = pb[bone].constraints.new("TRANSFORM")
            c.target, c.subtarget = ob, ctl
            c.target_space = c.owner_space = "LOCAL"
            c.map_from = c.map_to = "ROTATION"
            c.use_motion_extrapolate = True
            c.from_min_x_rot, c.from_max_x_rot = 0, 1.0
            c.map_to_x_from = c.map_to_y_from = c.map_to_z_from = "X"
            c.to_min_x_rot, c.to_max_x_rot = 0, amount
            if axis:
                c.to_max_z_rot = axis
            c.mix_mode_rot = "ADD"
    for s, side in (eyes or ()):
        c = pb["eye" + s].constraints.new("DAMPED_TRACK")
        c.target, c.subtarget, c.track_axis = ob, "lookat" + s, "TRACK_Y"
        c = pb["eye" + s].constraints.new("LIMIT_ROTATION")
        c.use_limit_x = c.use_limit_z = True
        c.min_x, c.max_x = math.radians(-30), math.radians(26)
        inn, outw = math.radians(34), math.radians(42)
        c.min_z, c.max_z = (-inn, outw) if side > 0 else (-outw, inn)
        c.owner_space = "LOCAL"
    ob["astrid_roles"] = json.dumps(B.roles)
    ctl = set(B.roles.values())
    for b in ar.bones:
        (main if b.name in ctl else helper).assign(b)
    helper.is_visible = False
    ob.show_in_front = True
    return ob


def _pole_angle(up, lo, pole):
    """The angle that keeps the rest pose exactly as it was built."""
    head, tail = up.head_local, lo.tail_local
    ax = (tail - head).normalized()
    p = pole - head
    p = (p - ax * p.dot(ax)).normalized()
    x = up.matrix_local.to_3x3().col[0]
    y = up.matrix_local.to_3x3().col[1]
    # Blender turns the bone's own x axis, projected off the chain's direction, onto the pole
    q = Vector(x - ax * x.dot(ax)).normalized() if abs(y.dot(ax)) < 0.99999 else x
    a = q.angle(p)
    return -a if q.cross(p).dot(ax) > 0 else a


def control_shapes(ob, size):
    """Simple wire shapes, so that a person can grab the controls."""
    def wire(kind):
        n = "astrid_shape_" + kind
        if n in bpy.data.objects:
            return bpy.data.objects[n]
        a = np.linspace(0, TAU, 25)[:-1]
        ring = [(math.cos(t), math.sin(t), 0) for t in a]
        e = [(i, (i + 1) % 24) for i in range(24)]
        if kind == "ball":
            v = ring + [(x, 0, y) for x, y, _ in ring] + [(0, x, y) for x, y, _ in ring]
            e = [(i + k * 24, j + k * 24) for k in range(3) for i, j in e]
        elif kind == "ring":
            v = [(x, 0, y) for x, y, _ in ring]
        else:
            v = ring
        me = bpy.data.meshes.new(n)
        me.from_pydata(v, e, [])
        return bpy.data.objects.new(n, me)
    r = json.loads(ob["astrid_roles"])
    for role, bone in r.items():
        p = ob.pose.bones.get(bone)
        if p is None:
            continue
        base = role.split(".")[0]
        kind, k = {"root": ("flat", .30), "hips": ("ring", .20), "spine": ("ring", .15), "chest": ("ring", .17), "neck": ("ring", .08),
                   "head": ("ring", .20), "hand": ("ball", .055), "foot": ("ball", .06), "elbow": ("ball", .018), "knee": ("ball", .018),
                   "eyes": ("ring", .035), "fingers": ("ball", .022)}.get(base, ("ring", .05))
        p.custom_shape = wire(kind)
        p.use_custom_shape_bone_size = False
        p.custom_shape_scale_xyz = (k * size,) * 3
        if base in ("head", "chest", "hips", "spine", "neck"):
            p.custom_shape_translation = (0, p.bone.length * (0.9 if base == "head" else 0.4), 0)


# ------------------------------------------------------------------ bodies of people

def hand_shape(n=4, fat=1.0, length=1.0):
    """A left hand, one unit long: wrist at 0, fingers along +Y, palm to +Z, thumb to -X. Shape and finger bones."""
    rf = (0.060 if n == 4 else 0.078) * fat
    gap = 0.112 if n == 4 else 0.155
    b = Blob()
    b.add(limb((0, -0.30, 0), (0, 0.06, 0), 0.125 * fat, 0.130 * fat, 0.82, (0, 0, 1)))
    F, bones = Blob(), {}
    long = {4: (0.92, 1.0, 0.95, 0.78), 3: (0.95, 1.0, 0.86), 5: (0.9, 1, .97, .9, .74)}[n]
    for i in range(n):
        o = i - (n - 1) / 2
        k = _v(o * gap, 0.475 - 0.018 * o * o - (0.02 if i == n - 1 else 0), 0)
        b.add(limb((o * gap * 0.55, 0.05, 0), k, 0.105 * fat, 0.088 * fat, 0.80, (0, 0, 1)), 0.075)
        th, c, p, f = math.radians(6.5 * o), .10 + .05 * i, k - _v(0, 0.03, 0), Blob()   # a hand at rest is a little closed, most at the small finger
        b.add(ball(k + _v(0, -.02, -.052 * fat), rf * _v(.95, 1.15, .80)), .035)   # knuckles
        pts = [p]
        for j, L in enumerate((0.215, 0.145, 0.105)):
            d = _v(math.sin(th) * math.cos(c), math.cos(th) * math.cos(c), math.sin(c))
            q = p + d * L * long[i] * length
            r0, r1 = rf * (1.02 - 0.07 * j), rf * (0.97 - 0.07 * j)
            f.add(limb(p, q, r0, r1), 0.02)
            z = _basis(d, (0, 0, 1))[:, 2]
            if j:
                f.add(ball(p - z * .22 * rf, r0 * .90), .015)
            bones["f_%d_%d" % (i + 1, j + 1)] = (p, q, z)
            p, c = q, c + 0.22 + .02 * i
            pts.append(p)
        F.add(f)
    b.add(F, 0.045)
    b.add(limb((-0.06, 0.10, 0.035), (-0.155, 0.27, 0.055), 0.100 * fat, 0.075 * fat), 0.08)
    b.add(ball((0.13, 0.20, 0.035), _v(0.075, 0.14, 0.065) * fat), 0.07)
    p, f = _v(-0.115, 0.17, 0.045), Blob()
    for j, (d, L) in enumerate((((-0.66, 0.68, 0.30), 0.20), ((-0.40, 0.88, 0.26), 0.145), ((-0.22, 0.95, 0.20), 0.10))):
        d = _unit(_v(d))
        q = p + d * L * length
        f.add(limb(p, q, rf * (1.18 - 0.08 * j), rf * (1.10 - 0.10 * j)), 0.02)
        bones["thumb_%d" % (j + 1)] = (p, q, _basis(d, (0.75, 0.1, 0.65))[:, 2])
        p = q
    b.add(f, 0.055)
    return b, bones


def nails(bones, n, fat):
    """One nail on every last finger bone, sunk into the skin at its edges."""
    out, rf = Geo(), (.060 if n == 4 else .078) * fat
    u, v = [x.ravel() for x in np.meshgrid(np.linspace(-1, 1, 7), np.linspace(-1, 1, 7), indexing="ij")]
    q = (np.arange(6)[:, None] * 7 + np.arange(6)).ravel()
    for name, (a, b, up) in bones.items():
        if name[-1] != "3":
            continue
        d, r = _unit(b - a), rf * (.92 if name[0] == "t" else .83)
        edge = np.maximum(np.abs(u), np.abs(v))
        w = u * (1 - .10 * v * v) * 0.95
        R = r * (1.07 - .16 * smooth(edge, .70, 1) - .05 * smooth(v, .3, 1))
        out.join(Geo(b + (v * .62 - .02)[:, None] * r * d + R[:, None] * (np.sin(w)[:, None] * np.cross(d, up) - np.cos(w)[:, None] * up), np.stack([q, q + 7, q + 8, q + 1], 1)))
    return out


AGE = [2, 5, 8, 13, 18, 30, 55, 75, 90]
BY_AGE = dict(height=[.88, 1.05, 1.24, 1.52, 1.72, 1.76, 1.74, 1.66, 1.58], heads=[2.9, 3.2, 3.7, 4.7, 5.4, 5.6, 5.4, 5.0, 4.7],
              eye=[.172, .170, .162, .150, .143, .138, .130, .120, .112], eye_z=[-.075, -.055, -.040, -.015, 0, .01, .01, .01, .01],
              eye_x=[.198, .197, .192, .180, .172, .168, .165, .162, .160], iris=[.60, .59, .57, .53, .50, .49, .48, .47, .46],
              lid_up=[35, 34.5, 33, 30, 27, 25.5, 24, 21, 18.5], lid_low=[34, 34, 33, 31, 29, 27, 25, 23, 21],
              cheeks=[1.25, 1.2, 1.1, 1.0, .95, .9, .9, .85, .8], socket=[.25, .28, .32, .38, .45, .52, .60, .78, .95],
              ears=[.95, .98, 1, 1, .98, 1, 1.06, 1.18, 1.28], nose_size=[.72, .80, .86, .86, .84, .86, .98, 1.14, 1.25],
              neck=[.06, .09, .12, .17, .21, .21, .19, .16, .13], leg=[.34, .36, .395, .44, .47, .475, .47, .455, .44],
              shoulder=[.108, .108, .108, .112, .118, .122, .122, .115, .108], limb=[1.35, 1.2, 1.02, .92, .95, 1, 1.02, .92, .85],
              hands=[1.10, 1.10, 1.08, 1.06, 1.04, 1.04, 1.06, 1.10, 1.12], stoop=[0, 0, 0, .1, 0, 0, .1, .55, 1.0],
              gaunt=[0, 0, 0, 0, 0, .05, .2, .45, .75], brow_bone=[.12, .12, .14, .2, .3, .4, .5, .62, .72])
BUILDS = {  # factors for: girth of the trunk, belly, shoulders, limbs, hips
    "thin": (.78, 0, .92, .74, .86), "average": (1, .10, 1, 1, 1), "stocky": (1.24, .30, 1.10, 1.24, 1.12),
    "round": (1.36, 1.0, 1.02, 1.16, 1.30), "strong": (1.18, 0, 1.38, 1.38, .98), "pear": (.98, .35, .88, 1.04, 1.40),
    "barrel": (1.38, .62, 1.24, 1.12, .98), "slim": (.88, 0, .97, .86, .95),
}


def person_body(s, T, H):
    """Trunk, left arm and left leg as shapes, and every joint."""
    girth, belly, sh, lim, hip = [a * b for a, b in zip(BUILDS[s["build"]], (s["girth"], 1, s["shoulders"], s["limbs"], s["hips"]))]
    belly = belly * s["belly"]
    fem = s["bust"]
    J = {}
    st = s["stoop"]
    chin = T - H
    zs = chin - s["neck"] * H * 0.9 - 0.012 * T
    zc = T * s["leg"]
    tor = zs - zc
    ya = -0.075 * T * st * 0.6
    J["hip"] = _v(0, 0.0, zc + 0.10 * tor)
    J["spine"] = _v(0, 0.012 * T * st, zc + 0.36 * tor)
    J["chest"] = _v(0, 0.030 * T * st, zc + 0.62 * tor)
    J["neck"] = _v(0, 0.012 * T + ya * 0.35, zs + 0.012 * T)
    J["head"] = _v(0, 0.010 * T + ya, chin + 0.10 * H)
    J["headc"] = _v(0, -0.004 * T + ya * 1.25, T - 0.5 * H)
    sw = s["shoulder"] * T * sh
    J["clav"] = _v(0.022 * T, 0.012 * T + ya * 0.2, zs - 0.012 * T)
    J["shoulder"] = _v(sw, 0.012 * T + ya * 0.15, zs - (0.006 + 0.0285 * lim * s["limb"]) * T)
    La = s["arms"] * 0.325 * T
    al = math.radians(47)
    d1 = _unit(_v(math.cos(al), 0.055, -math.sin(al)))
    d2 = _unit(_v(math.cos(al), -0.075, -math.sin(al)))
    J["elbow"] = J["shoulder"] + d1 * La * 0.51
    J["wrist"] = J["elbow"] + d2 * La * 0.49
    J["arm_dir"] = d2
    hx = 0.052 * T * hip * max(0.9, girth ** 0.5)
    J["thigh"] = _v(hx, 0.0, zc + 0.075 * tor + 0.01 * T)
    za = 0.052 * T
    J["ankle"] = _v(hx * 1.04, 0.016 * T, za)
    k = 0.5 * (J["thigh"] + J["ankle"])
    J["knee"] = _v(k[0] * 1.02, -0.012 * T, k[2] + 0.004 * T)
    fl = 0.150 * T * s["feet"]
    J["ball"] = _v(hx * 1.16, 0.016 * T - 0.52 * fl, 0.018 * T)
    J["toe"] = _v(hx * 1.22, 0.016 * T - 0.74 * fl, 0.016 * T)
    J["heel"] = _v(hx * 1.02, 0.016 * T + 0.20 * fl, 0.02 * T)
    J["foot_len"] = fl
    t = Blob(sym=True, soft=0.012 * T)
    g = girth
    zh = J["hip"][2]
    hw = (hx + 0.040 * T * hip) * (0.9 + 0.1 * g)
    t.add(ball((0, 0.006 * T, zh), (hw, 0.066 * T * (0.5 + 0.5 * hip) * g ** 0.6, max(0.075 * T, 0.25 * tor))))
    ww = 0.068 * T * g * (1 - 0.10 * fem)
    t.add(ball((0, 0.004 * T, zc + 0.42 * tor), (ww, ww * 0.80, 0.30 * tor)), 0.08 * T)
    cw = (0.062 * g + 0.018 * sh) * T
    t.add(ball((0, 0.012 * T + 0.02 * T * st, zc + 0.74 * tor), (cw, cw * 0.76, 0.30 * tor)), 0.08 * T)
    t.add(limb((0, 0.010 * T + ya * 0.2, zs - 0.038 * T), J["shoulder"] * _v(0.80, 1, 1), 0.038 * T * g ** 0.4, 0.030 * T * sh ** 0.5 * lim ** 0.3), 0.045 * T)
    if belly > 0:
        t.add(ball((0, -0.052 * T * belly * g, zc + 0.34 * tor), T * g * _v(0.073, 0.066, 0.080) * (0.75 + 0.35 * belly)), 0.09 * T)
    if fem > 0:
        t.add(ball((0.030 * T, -0.045 * T * g, zc + 0.70 * tor), 0.034 * T * fem ** 0.5), 0.05 * T)
    if s["build"] == "strong":
        t.add(ball((0.034 * T, -0.040 * T, zc + 0.78 * tor), T * _v(0.045, 0.028, 0.034)), 0.035 * T)
    rn = 0.030 * T * (0.7 + 0.3 * g) * s["neck_wide"] * (1.0 if s["age"] > 12 else 0.98)
    t.add(limb(J["neck"] - _v(0, 0, 0.03 * T), J["head"] + _v(0, 0.02 * H, 0.05 * H), rn * 1.18, rn), 0.035 * T)
    A = Blob()
    la = lim * T * s["limb"]
    A.add(limb(J["shoulder"], J["shoulder"] + (J["elbow"] - J["shoulder"]) * 0.5, 0.0285 * la, 0.0265 * la))
    A.add(limb(J["shoulder"], J["elbow"], 0.0270 * la, 0.0215 * la), 0.02 * T)
    A.add(limb(J["elbow"], J["wrist"], 0.0225 * la, 0.0155 * la), 0.015 * T)
    A.add(limb(J["elbow"], J["elbow"] + (J["wrist"] - J["elbow"]) * 0.55, 0.020 * la, 0.0205 * la), 0.02 * T)
    L = Blob()
    ll = (0.35 + 0.65 * lim) * T * (0.4 + 0.6 * s["limb"])
    L.add(limb(J["thigh"], J["knee"], 0.047 * ll * (0.55 + 0.45 * hip), 0.0295 * ll))
    L.add(limb(J["knee"], J["ankle"], 0.0285 * ll, 0.0185 * ll), 0.02 * T)
    L.add(limb(J["knee"] + _v(0, 0.012 * T, -0.03 * T), J["knee"] + (J["ankle"] - J["knee"]) * 0.55 + _v(0, 0.010 * T, 0), 0.022 * ll, 0.021 * ll), 0.03 * T)
    F = foot_shape(J, T, s["feet"], bare=s["shoes"] == "bare")
    L.add(F, 0.03 * T)
    J.update(zs=zs, zc=zc, tor=tor, rn=rn, la=la, ll=ll, girth=g, belly=belly)
    return t, A, L, J


def foot_shape(J, T, size=1.0, bare=True, fat=1.0):
    f, w = Blob(), T * size * fat
    a, b, t, h = J["ankle"], J["ball"], J["toe"], J["heel"]
    f.add(ball(h + _v(0, -0.004 * T, 0.006 * T), w * _v(0.021, 0.024, 0.023)))
    f.add(limb(h + _v(0, 0, 0.01 * T), b + _v(0, 0, 0.004 * T), 0.021 * w, 0.0215 * w, 0.85, (0, 0, 1)), 0.03 * T)
    f.add(limb(a + _v(0, -0.004 * T, -0.012 * T), b + _v(0, 0.012 * T, 0.002 * T), 0.021 * w, 0.019 * w), 0.03 * T)
    f.add(limb(b + _v(-0.012 * w, 0, 0), b + _v(0.012 * w, 0.004 * T, -0.002 * T), 0.018 * w, 0.016 * w), 0.02 * T)
    if bare:
        for i in range(5):
            u = i / 4
            p = b + _v((-0.021 + 0.043 * u) * w, (-0.040 + 0.022 * u * u) * w, -0.004 * T)
            r = (0.0118 - 0.0050 * u ** 0.7) * w
            f.add(limb(p + _v(0, 0.022 * w, 0.002 * T), p, r * 0.95, r), 0.007 * T)
    else:
        f.add(ball(b + _v(0.001 * w, -0.020 * w, 0.0015 * T), w * _v(0.0285, 0.030, 0.0215)), 0.02 * T)
    return f


def person_bones(J, T, H, hand_len, hand_bones, eyes):
    B = Bones(T)
    B.add("root", (0, 0, 0), (0, 0.16 * T, 0), (0, 0, 1), deform=False)
    fwd = (0, -1, 0)
    B.add("hips", J["hip"], J["spine"], fwd, "root")
    B.add("spine", J["spine"], J["chest"], fwd, "hips")
    B.add("chest", J["chest"], J["neck"], fwd, "spine")
    B.add("neck", J["neck"], J["head"], fwd, "chest")
    top = J["headc"] + _v(0, 0.02 * H, 0.45 * H)
    B.add("head", J["head"], top, fwd, "neck")
    B.add("shoulder", J["clav"], J["shoulder"], fwd, "chest", both=True)
    B.add("upper_arm", J["shoulder"], J["elbow"], fwd, "shoulder", both=True, connect=True)
    B.add("forearm", J["elbow"], J["wrist"], fwd, "upper_arm", both=True, connect=True)
    d = J["arm_dir"]
    palm = _basis(d, (-1, 0, -1))[:, 2]
    R = _basis(d, palm)
    hand = lambda p: J["wrist"] + R @ (np.asarray(p, float) * hand_len)
    B.add("hand", J["wrist"], hand((0, 0.42, 0)), palm, "forearm", both=True)
    B.add("thigh", J["thigh"], J["knee"], (0, 1, 0), "hips", both=True)
    B.add("shin", J["knee"], J["ankle"], (0, 1, 0), "thigh", both=True, connect=True)
    B.add("foot", J["ankle"], J["ball"], (0, 0, 1), "shin", both=True)
    B.add("toe", J["ball"], J["toe"] + _v(0, -0.01 * T, 0), (0, 0, 1), "foot", both=True, connect=True)
    b = 0.05 * T
    B.add("ik_hand", J["wrist"], J["wrist"] + _v(0, b, 0), (0, 0, 1), "root", False, both=True)
    B.add("mch_hand", J["wrist"], hand((0, 0.42, 0)), palm, "ik_hand", False, both=True)
    e = J["elbow"]
    out = e - 0.5 * (J["shoulder"] + J["wrist"])
    p = e + _unit(out) * 0.24 * T
    B.add("ik_elbow", p, p + _v(0, b * 0.6, 0), (0, 0, 1), "root", False, both=True)
    B.add("ik_foot", J["ankle"], J["ankle"] + _v(0, b, 0), (0, 0, 1), "root", False, both=True)
    B.add("mch_foot", J["ankle"], J["ball"], (0, 0, 1), "ik_foot", False, both=True)
    out = J["knee"] - 0.5 * (J["thigh"] + J["ankle"])
    p = J["knee"] + _unit(out * _v(0.3, 1, 1)) * 0.28 * T
    B.add("ik_knee", p, p + _v(0, b * 0.6, 0), (0, 0, 1), "root", False, both=True)
    ctl = hand((0, 0.52, -0.16))
    B.add("ctl_fingers", ctl, hand((0, 0.80, -0.16)), palm, "hand", False, both=True)
    fingers = []
    for n, (a, c, up) in hand_bones.items():
        i, j = n.rsplit("_", 1)
        par = "hand" if j == "1" else "%s_%d" % (i, int(j) - 1)
        B.add(n, hand(a), hand(c), R @ up, par, both=True)
        th = n.startswith("thumb")
        amount = {"1": 1.05, "2": 1.18, "3": 0.72}[j] if not th else {"1": 0.42, "2": 0.55, "3": 0.80}[j]
        for sd in (".L", ".R"):
            fingers.append((n + sd, "ctl_fingers" + sd, amount, 0))
    B.fingers = fingers
    add_gaze(B, eyes, H, "head")
    r = dict(root="root", hips="hips", spine="spine", chest="chest", neck="neck", head="head", eyes="ctl_eyes")
    for sd in (".L", ".R"):
        r.update({"shoulder" + sd: "shoulder" + sd, "hand" + sd: "ik_hand" + sd, "elbow" + sd: "ik_elbow" + sd,
                  "foot" + sd: "ik_foot" + sd, "knee" + sd: "ik_knee" + sd, "toe" + sd: "toe" + sd, "fingers" + sd: "ctl_fingers" + sd})
    B.roles = r
    return B, R


def add_gaze(B, eyes, H, parent):
    c = 0.5 * (eyes[0].c + eyes[1].c)
    far = 2.6 * H
    B.add("ctl_eyes", c + _v(0, -far, 0), c + _v(0, -far + 0.3 * H, 0), (0, 0, 1), parent, False)
    for e in eyes:
        s = ".L" if e.side > 0 else ".R"
        B.add("eye" + s, e.c, e.c + e.f * e.r * 1.5, (0, 0, 1), parent)
        q = c + _v(e.side * abs(e.c[0]) * 0.55, -far, 0) + (e.f - _v(0, -1, 0)) * far
        B.add("lookat" + s, q, q + _v(0, 0.15 * H, 0), (0, 0, 1), "ctl_eyes", False)


# ------------------------------------------------------------------ clothes

def open_edges(g, least=8):
    """Edge loops where the mesh ends, each as an ordered list of points."""
    F = g.Q
    a = np.concatenate([F[:, i] for i in range(4)])
    b = np.concatenate([F[:, (i + 1) % 4] for i in range(4)])
    n = len(g.V)
    bd = ~np.isin(a * n + b, b * n + a)
    nxt = {}
    for x, y in zip(a[bd].tolist(), b[bd].tolist()):
        nxt.setdefault(x, y)
    loops, left = [], set(nxt)
    while left:
        s = min(left)
        l, p = [], s
        while p in left:
            left.discard(p)
            l.append(p)
            p = nxt.get(p, -1)
        if len(l) >= least:
            loops.append(np.array(l))
    return loops


def islands(g, least=0.15):
    """Keeps the big pieces."""
    E = g.edges()
    lab = np.arange(len(g.V))
    for _ in range(400):
        m = np.minimum(lab[E[:, 0]], lab[E[:, 1]])
        new = lab.copy()
        np.minimum.at(new, E[:, 0], m)
        np.minimum.at(new, E[:, 1], m)
        new = new[new]
        if (new == lab).all():
            break
        lab = new
    f = lab[g.Q[:, 0]]
    u, c = np.unique(f, return_counts=True)
    g.drop_faces(~np.isin(f, u[c > least * c.max()]))


class Cut:
    """Everything beyond a plane is open. where: only points for which this is true."""

    def __init__(self, p, n, where=None):
        self.p, self.n, self.where = _v(p), _unit(_v(n)), where

    def __call__(self, P):
        d = (P - self.p) @ self.n
        return d if self.where is None else np.where(self.where(P), d, -1.0)

    def snap(self, P, f):
        return P - ((P - self.p) @ self.n)[:, None] * self.n


class Hole(Cut):
    """An opening the shape of something that comes out of it: an arm, a neck."""

    def __init__(self, shape, room, p, n):
        super().__init__(p, n)
        self.shape, self.room = shape, room

    def __call__(self, P):
        return self.room - self.shape(P)

    def snap(self, P, f):
        for _ in range(4):
            P = project(f, project(self.shape, P, 1, self.room), 1)
        return P


def cloth(f, cuts, step, sym=True, rounds=8, fine=((), (), ())):
    """The shell of a shape, open where the cuts say, with clean edges."""
    g = surface(f, step, fine, sym)
    out = np.zeros(len(g.Q), bool)
    for c in cuts:
        sel = (c(g.V) > 0)[g.Q].any(1)
        if isinstance(c, Hole) and sel.any():   # one neck, one opening: a bent neck may touch the cloth a second time
            i, lab = np.nonzero(sel)[0], np.arange(len(g.V))
            while True:
                old = lab.copy()
                np.minimum.at(lab, g.Q[i], lab[g.Q[i]].min(1)[:, None])
                if (old == lab).all():
                    break
            k, many = np.unique(lab[g.Q[i, 0]], return_counts=True)
            sel[i[lab[g.Q[i, 0]] != k[many.argmax()]]] = False
        out |= sel
    g.drop_faces(out)
    islands(g)
    g.compact()
    # faces that hang on one corner at the edge make a jagged hem
    for _ in range(3):
        bd = np.concatenate(open_edges(g) or [np.zeros(0, int)])
        on = np.zeros(len(g.V), bool)
        on[bd] = True
        k = on[g.Q].sum(1) >= 4
        if not k.any():
            break
        g.drop_faces(k)
    g.compact()
    bd = np.concatenate(open_edges(g))
    val = np.stack([c(g.V[bd]) for c in cuts], 1)
    w = np.argmax(val, 1)
    for i, c in enumerate(cuts):
        k = bd[w == i]
        if len(k):
            g.V[k] = c.snap(g.V[k], f)
    fixed = np.zeros(len(g.V), bool)
    fixed[bd] = True
    for l in open_edges(g):
        for _ in range(4):
            g.V[l] = 0.5 * g.V[l] + 0.25 * (g.V[np.roll(l, 1)] + g.V[np.roll(l, -1)])
    relax(g, f, rounds, fixed)
    return g


def folds(g, bones, amp, size, seed=0, still=None):
    """Creases: across a limb and more at its joints, or along a body that hangs. size: from one to the next. bones: (a, b, radius, how much at a, middle, b, across 1 or along 0)."""
    k, V, N = _Noise(seed), g.V, g.normals()
    best, H = np.full(len(V), 1e9), np.zeros(len(V))
    for a, b, r, m0, m1, m2, over in bones:
        a, b = _v(a), _v(b)
        L = np.linalg.norm(b - a)
        d = (b - a) / L
        s = (V - a) @ d
        q = V - a - np.outer(s, d)
        dist = np.linalg.norm(q, axis=1) / r + 3 * np.maximum(np.maximum(-s, s - L), 0) / r
        X = _basis(d, (0.1, 1, 0.2))
        an = np.arctan2(q @ X[:, 0], q @ X[:, 2])
        t = np.clip(s / L, 0, 1)
        turn = 1.15 + 1.5 * (1 - over)
        P = np.stack([s / size * (.25 + .75 * over) + .9 * np.cos(an + 7 * r + s / size * .35), turn * np.cos(an), turn * np.sin(an)], 1)
        n = k(P + 11.3 * m0 + 5 * r) + 0.45 * k(P * 1.9 + 3)
        ridge = (1 - np.abs(n) * 2.4).clip(-.3, 1)   # it rises over the skin and never dives into it
        m = np.where(t < 0.5, m0 + (m1 - m0) * smooth(t, 0, 0.45), m1 + (m2 - m1) * smooth(t, 0.55, 1))
        near = dist < best
        best = np.where(near, dist, best)
        H = np.where(near, ridge * m, H)
    s = Spread(len(V), g.edges())
    H = 0.5 * H + 0.5 * s(H)
    if still is not None:
        H *= still
    g.V = V + (amp * H)[:, None] * N
    return g


def band(loop, along, out, width, thick, ribs=0, mat=0, roll=0.0):
    """A cuff, hem or collar along a closed loop of points: a flat ring with round edges."""
    loop = np.asarray(loop, float)
    n = len(loop)
    m = max(n, ribs * 6 if ribs else n)
    s = np.arange(m) / m * n
    i = s.astype(int) % n
    f = (s - np.floor(s))[:, None]
    lerp = lambda A: A[i] * (1 - f) + A[(i + 1) % n] * f
    P = lerp(loop)
    A, O = _unit(lerp(np.broadcast_to(along, loop.shape))), _unit(lerp(np.broadcast_to(out, loop.shape)))
    prof = [(0, -0.6), (0, 0.35), (0.12, 0.9), (0.35, 1.0), (0.65, 1.0), (0.88, 0.9), (1, 0.4), (1, -0.5), (0.8, -0.8), (0.4, -0.8)]
    r = 1 + (0.30 * np.cos(np.arange(m) / m * TAU * ribs) if ribs else 0)
    V = np.concatenate([P + A * (width * x) + O * (np.ones(m) * (thick * y * (r if y > 0 else 1) + roll * width * x * x))[:, None]
                        for x, y in prof])
    k = np.arange(m)
    q = []
    for j in range(len(prof)):
        a, b = j * m, ((j + 1) % len(prof)) * m
        q.append(np.stack([a + k, a + (k + 1) % m, b + (k + 1) % m, b + k], 1))
    g = Geo(V, np.concatenate(q), mat=mat)
    c = V.reshape(len(prof), m, 3)
    nrm = np.cross(c[3, 1] - c[3, 0], c[4, 0] - c[3, 0])
    if np.dot(nrm, O[0]) < 0:
        g.Q = g.Q[:, ::-1]
    return g


def cloth_material(name, color, kind="cotton", second=None, pattern=None, size=1.0, stripes=0.05):
    """cotton, knit, denim, wool, leather, rain, felt. pattern: stripes, dots, check. size: height of the wearer."""
    n = _Nodes(name)
    p = _rest(n)
    c = tuple(rgb(color))
    c2 = tuple(rgb(second)) if second is not None else tuple(np.clip(rgb(color) * 0.5, 0, 1))
    if pattern == "stripes":
        s = n.m("FRACT", n.m("DIVIDE", n.attr("line"), stripes))
        c = n.mix(n.m("SUBTRACT", n.ramp(s, 0.0, 0.03), n.ramp(s, 0.45, 0.48)), c, c2)
    elif pattern == "dots":
        d = n("TexVoronoi", 0, {"feature": "F1"}, Vector=p, Scale=1 / stripes, Randomness=0.15)
        c = n.mix(n.ramp(d, 0.30, 0.26), c, c2)
    elif pattern == "check":
        x = n("SeparateXYZ", 0, None, Vector=p)
        a = n.ramp(n.m("PINGPONG", n.m("DIVIDE", x, stripes), 0.5), 0.22, 0.28)
        b = n.ramp(n.m("PINGPONG", n.m("DIVIDE", n.attr("line"), stripes), 0.5), 0.22, 0.28)
        c = n.mix(n.m("MULTIPLY", n.m("ADD", a, b), 0.5), c, c2)
    big = n.noise(p, 6 / size, 3)
    c = n.mix(n.ramp(big, 0.3, 0.75, 0, 0.22), c, n.mix(1.0, c, (0.62, 0.62, 0.66), "MULTIPLY"))
    k = dict(Roughness=0.86, Sheen_Weight=0.25, Sheen_Roughness=0.4, Specular_IOR_Level=0.2)
    f = 1 / size
    if kind == "wool":   # a thick felted weave
        h = n.m("ADD", n.noise(p, 330 * f, 3, .7), n.m("MULTIPLY", n.noise(p, 60 * f, 3), 1.2))
        k.update(Normal=n.bump(h, .55, .0030 * size), Sheen_Weight=.7, Sheen_Roughness=.5, Roughness=.95)
        c = n.mix(n.ramp(n.noise(p, 420 * f, 2), .35, .7), n.mix(1.0, c, (.66, .66, .70), "MULTIPLY"), c)
    elif kind == "knit":
        x = n("SeparateXYZ", 0, None, Vector=p)
        g = 180 * f
        y = n.m("ADD", n.m("MULTIPLY", x.node.outputs[1], 0.8), x)
        u = n.m("ABSOLUTE", n.m("SINE", n.m("MULTIPLY", y, g * math.pi)))
        v = n.m("ABSOLUTE", n.m("SINE", n.m("ADD", n.m("MULTIPLY", x.node.outputs[2], g * math.pi * 1.25), n.m("MULTIPLY", u, 1.5))))
        h = n.m("ADD", n.m("MULTIPLY", n.m("POWER", u, 0.6), n.m("POWER", v, 0.8)), n.m("MULTIPLY", n.noise(p, 300 * f, 2), 0.35))
        k.update(Normal=n.bump(h, 0.7, 0.0026 * size), Sheen_Weight=0.55, Roughness=0.95)
        c = n.mix(n.ramp(h, 0.2, 0.9), n.mix(1.0, c, (0.42, 0.42, 0.45), "MULTIPLY"), c)
    elif kind == "denim":
        w = n("TexWave", 1, {"wave_type": "BANDS", "bands_direction": "DIAGONAL"}, Vector=p, Scale=170 * f, Distortion=0.5, Detail=1.0)
        s = n.noise(n("Mapping", 0, None, Vector=p, Scale=(1, 1, 0.10)), 420 * f, 2)
        c = n.mix(n.ramp(s, 0.35, 0.7, 0, 0.30), c, n.mix(0.35, c, (0.62, 0.70, 0.80)))
        k.update(Normal=n.bump(n.m("ADD", w, n.m("MULTIPLY", s, 0.6)), 0.35, 0.0012 * size))
    elif kind == "leather":
        v = n("TexVoronoi", 0, {"feature": "SMOOTH_F1"}, Vector=p, Scale=130 * f)
        k = dict(Roughness=n.ramp(big, 0.2, 0.8, 0.38, 0.6), Specular_IOR_Level=0.45, Normal=n.bump(v, 0.25, 0.0018 * size))
    elif kind == "rain":
        k = dict(Roughness=0.28, Coat_Weight=0.35, Coat_Roughness=0.12, Specular_IOR_Level=0.5,
                 Normal=n.bump(n.noise(p, 28 * f, 3), 0.25, 0.003 * size), Subsurface_Weight=0.15, Subsurface_Scale=0.01 * size)
    elif kind == "felt":
        k.update(Normal=n.bump(n.noise(p, 260 * f, 4, 0.8), 0.6, 0.003 * size), Sheen_Weight=0.8)
    else:
        a = n.noise(n("Mapping", 0, None, Vector=p, Scale=(1, 1, 0.1)), 420 * f, 1)
        b = n.noise(n("Mapping", 0, None, Vector=p, Scale=(0.1, 0.1, 1)), 420 * f, 1)
        k.update(Normal=n.bump(n.m("ADD", a, b), 0.35, 0.0011 * size))
    return n.done(n.principled(Base_Color=c, **k))


# ------------------------------------------------------------------ hair and fur

def zip_loops(g, A, B, axis, center):
    """Joins two open edges with different numbers of points by a strip of triangles."""
    X = _basis(axis, (0.3, 0.5, 0.8))
    ang = lambda l: np.unwrap(np.arctan2((g.V[l] - center) @ X[:, 0], (g.V[l] - center) @ X[:, 2]))
    A = A[::-1]   # now both run the same way round
    a, b = ang(A), ang(B)
    way = np.sign(b[-1] - b[0])
    if np.sign(a[-1] - a[0]) != way:
        raise ValueError("edges run the wrong way")
    a, b = a * way, b * way
    s = int(np.argmin(np.abs(np.angle(np.exp(1j * (a - b[0]))))))
    A, a = np.roll(A, -s), np.roll(a, -s)
    a = np.where(np.arange(len(a)) >= len(a) - s, a + TAU, a)
    a = a - a[0] + np.angle(np.exp(1j * (a[0] - b[0])))
    b = b - b[0]
    a, b = np.append(a, a[0] + TAU), np.append(b, b[0] + TAU)
    A, B = np.append(A, A[0]), np.append(B, B[0])
    i = j = 0
    t = []
    while i < len(A) - 1 or j < len(B) - 1:
        if j == len(B) - 1 or (i < len(A) - 1 and a[i + 1] <= b[j + 1]):
            t.append((A[i], A[i + 1], B[j]))
            i += 1
        else:
            t.append((B[j + 1], B[j], A[i]))
            j += 1
    g.T = np.concatenate([g.T, np.array(t)])
    g.mt = np.concatenate([g.mt, np.zeros(len(t), int)])


def scatter(g, n, rng, density=None, faces=None):
    """Random places on the quads: points, normals, face number and place in the face."""
    Q = g.Q if faces is None else g.Q[faces]
    V = g.V
    area = 0.5 * np.linalg.norm(np.cross(V[Q[:, 2]] - V[Q[:, 0]], V[Q[:, 3]] - V[Q[:, 1]]), axis=1)
    if density is not None:
        area = area * density[Q].mean(1)
    p = area / area.sum()
    f = rng.choice(len(Q), n, p=p)
    a, b = rng.random(n), rng.random(n)
    w = np.stack([(1 - a) * (1 - b), a * (1 - b), a * b, (1 - a) * b], 1)
    P = (V[Q[f]] * w[..., None]).sum(1)
    N = _unit((g.normals()[Q[f]] * w[..., None]).sum(1))
    return P, N, (np.arange(len(g.Q)) if faces is None else np.nonzero(faces)[0] if faces.dtype == bool else faces)[f], np.stack([a, b], 1), w, Q[f]


def add_face_uv(ob, g):
    """Every quad gets its own small square, so that a hair finds its place on the moving skin."""
    n = len(g.Q)
    k = int(math.ceil(math.sqrt(max(n, 1)))) + 1
    i = np.arange(n)
    o = np.stack([i % k, i // k], 1)
    c = np.array([[0, 0], [1, 0], [1, 1], [0, 1]]) * 0.9 + 0.05
    uv = ((o[:, None] + c[None]) / k).reshape(-1, 2)
    uv = np.concatenate([uv, np.full((3 * len(g.T), 2), 0.9999)])
    l = ob.data.uv_layers.new(name="fur")
    l.data.foreach_set("uv", uv.astype(np.float32).ravel())
    return lambda f, ab: (np.stack([f % k, f // k], 1) + ab * 0.9 + 0.05) / k


def _follow_group():
    n = "astrid_hair_follows"
    if n in bpy.data.node_groups:
        return bpy.data.node_groups[n]
    t = bpy.data.node_groups.new(n, "GeometryNodeTree")
    t.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    t.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    a, b, c = t.nodes.new("NodeGroupInput"), t.nodes.new("GeometryNodeDeformCurvesOnSurface"), t.nodes.new("NodeGroupOutput")
    t.links.new(a.outputs[0], b.inputs[0])
    t.links.new(b.outputs[0], c.inputs[0])
    return t


def hair_object(name, S, radius, color, mat, coll, surface_ob=None, uv=None, taper=0.35):
    """S: (strands, points, 3). color: one per strand. With surface_ob every hair follows the skin under it."""
    m, k = S.shape[:2]
    cu = bpy.data.hair_curves.new(name)
    cu.add_curves([k] * m)
    cu.position_data.foreach_set("vector", S.astype(np.float32).ravel())
    t = np.linspace(0, 1, k)
    prof = (1 - (1 - taper) * t ** 2.5)
    prof[[0, -1]] *= 0.3, 0.5   # thin where it leaves the skin: thick roots look like a wig
    r = cu.attributes.get("radius") or cu.attributes.new("radius", "FLOAT", "POINT")
    r.data.foreach_set("value", (np.broadcast_to(np.asarray(radius, float).reshape(-1, 1), (m, 1)) * prof[None]).astype(np.float32).ravel())
    c = cu.attributes.new("Col", "FLOAT_COLOR", "CURVE")
    c.data.foreach_set("color", np.concatenate([np.broadcast_to(color, (m, 3)), np.ones((m, 1))], 1).astype(np.float32).ravel())
    cu.materials.append(mat)
    ob = _link(bpy.data.objects.new(name, cu), coll)
    if surface_ob is not None:
        cu.surface, cu.surface_uv_map = surface_ob, "fur"
        a = cu.attributes.new("surface_uv_coordinate", "FLOAT2", "CURVE")
        a.data.foreach_set("vector", uv.astype(np.float32).ravel())
        surface_ob.add_rest_position_attribute = True
        md = ob.modifiers.new("Follow the skin", "NODES")
        md.node_group = _follow_group()
    return ob


def _resample(S, k):
    """Even points along every strand."""
    d = np.linalg.norm(np.diff(S, axis=1), axis=2)
    s = np.concatenate([np.zeros((len(S), 1)), np.cumsum(d, 1)], 1)
    L = np.maximum(s[:, -1:], 1e-9)
    s = s / L
    out = np.empty((len(S), k, 3))
    rows = np.arange(len(S))
    for j, t in enumerate(np.linspace(0, 1, k)):
        i = np.clip((s < t).sum(1) - 1, 0, S.shape[1] - 2)
        a, b = s[rows, i], s[rows, i + 1]
        w = np.where(b - a > 1e-9, (t - a) / np.maximum(b - a, 1e-9), 1.0).clip(0, 1)[:, None]
        out[:, j] = S[rows, i] * (1 - w) + S[rows, i + 1] * w
    return out


def clump(S, rng, guides, amount=0.7, spread=0.2, start=0.15):
    """Strands gather to locks towards their tips."""
    m, k = S.shape[:2]
    gi = rng.choice(m, min(guides, m), replace=False)
    R = S[:, 0]
    near = np.empty(m, int)
    for i in range(0, m, 4096):
        near[i:i + 4096] = ((R[i:i + 4096, None] - R[gi][None]) ** 2).sum(2).argmin(1)
    G = S[gi][near]
    t = np.linspace(0, 1, k)
    c = (amount * smooth(t, start, 1.0) + (1 - amount) * 0.85 * t ** 5)[None, :, None]   # every lock ends in a point
    off = (R - G[:, 0])[:, None] * spread
    S = S * (1 - c) + (G + off) * c
    d = np.linalg.norm(off[:, 0], axis=1)   # the outer hairs of a lock are shorter, or it ends like a broom
    x = t[None] * (1 - .42 * rng.random((m, 1)) ** .6 * np.clip(d / (2.2 * d.mean() + 1e-12), .15, 1)[:, None]) * (k - 1)
    i = np.minimum(x.astype(int), k - 2)
    w, r = (x - i)[..., None], np.arange(m)[:, None]
    return S[r, i] * (1 - w) + S[r, i + 1] * w, near


HAIR = {  # vol: height over the skull, clump, curl: (radius, turns), count
    "bob": dict(vol=.075, clump=.58, curl=0, count=21000, to=-.40, locks=260),
    "long": dict(vol=.075, clump=.56, curl=0, count=23000, to=-.72, locks=240),
    "short": dict(vol=.055, clump=.52, curl=0, count=24000, length=.24, locks=520),
    "messy": dict(vol=.085, clump=.74, curl=0, count=24000, length=.30, locks=260, wild=.34),
    "curly": dict(vol=.10, clump=.80, curl=(.042, 2.6), count=15000, length=.50, locks=230, wild=.3),
    "afro": dict(vol=.0, clump=.35, curl=(.012, 7), count=30000, length=.26, locks=700, out=1.0),
    "slick": dict(vol=.045, clump=.50, curl=0, count=20000, length=.55, locks=240),
    "sides": dict(vol=.040, clump=.80, curl=(.010, 1.2), count=6500, length=.17, locks=70, wild=.5),
    "bun": dict(vol=.046, clump=.45, curl=0, count=20000, locks=170, tie=(0, .30, .46)),
    "ponytail": dict(vol=.044, clump=.45, curl=0, count=19000, locks=170, tie=(0, .47, .24)),
    "pigtails": dict(vol=.044, clump=.45, curl=0, count=20000, locks=170, tie=(.43, .16, .04)),
    "mohawk": dict(vol=.0, clump=.75, curl=0, count=9000, length=.34, locks=60, wild=.2),
}


def scalp_mask(P, h, style, line=None):
    """1 where hair grows on the head."""
    q = (P - h["c"]) / h["H"]
    az = np.degrees(np.arctan2(np.abs(q[:, 0]), -q[:, 1]))
    hl = (h["hair_line"] if line is None else line) + (.05 if HAIR.get(style, {}).get("tie") else 0)
    z = np.interp(az, [0, 25, 48, 66, 84, 100, 125, 180], [hl, hl - .005, hl - .05, .06, -.10, -.04, -.20, -.33])
    z = z + .016 * _Noise(3)(q * _v(13, 13, 5))   # no hairline is drawn with a ruler
    m = smooth(q[:, 2] - z, -0.022, 0.026)
    if style == "sides":
        m *= smooth(q[:, 2] - np.interp(az, [0, 70, 110, 180], [-1, .10, .20, .16]), .04, -.02) * smooth(az, 62, 76)
    if style == "mohawk":
        m *= smooth(np.abs(q[:, 0]), .085, .06)
    return m


def grow_hair(h, g, style, rng, amount=1.0, length=1.0, part=0.35, fringe=True, wild=None, field=None):
    """Strands for a head: (S, near lock), and ties for bun and tails."""
    k = dict(HAIR[style])
    H, c = h["H"], h["c"]
    f = field or h["skull"]
    m = scalp_mask(g.V, h, style) * (g.data["lidside"] == 0) * (g.data["cave"] == 0) * (np.abs(h["skull"](g.V)) < 0.02 * H)
    n = int(k["count"] * amount)
    P, N, *_ = scatter(g, n, rng, m)
    P = P - N * 0.004 * H
    q = (P - c) / H
    az = np.degrees(np.arctan2(np.abs(q[:, 0]), -q[:, 1]))
    wild = k.get("wild", .12) if wild is None else wild
    no = _Noise(int(rng.integers(1e6)))
    steps = 26
    S = np.empty((n, steps, 3))
    S[:, 0] = P
    side = np.where(q[:, 0] > part * 0.30, 1.0, -1.0)
    front = (az < 62) & (q[:, 2] > h["hair_line"] - 0.06) & (q[:, 1] < -0.02)
    tie = k.get("tie")
    vol = k["vol"] * H * (0.65 + 0.35 * rng.random(n)) * (1 + .45 * no(q * 10 + 3))   # it lies in waves, some locks higher than others
    top = smooth(q[:, 2], 0.10, 0.42)
    down = _v(0, 0, -1)
    if tie is not None:
        K = c + H * _v(tie)
        K = np.stack([np.where(q[:, 0] >= part * 0.05, 1, -1) * K[0], np.full(n, K[1]), np.full(n, K[2])], 1) if tie[0] else np.broadcast_to(K, (n, 3))
        sk = project(f, K, 6, 0.02 * H)
        total = np.linalg.norm(P - sk, axis=1) * 1.45 + 0.02 * H
    elif "to" in k:
        zt = c[2] + H * (k["to"] * length + 0.035 * no(q * 5) + 0.03 * (np.abs(q[:, 0]) - 0.2))
        total = np.full(n, 1.25 * H + (0.4 * H if style == "long" else 0))
    else:
        total = k["length"] * H * length * (0.72 + 0.56 * rng.random(n) ** 0.7)
        if style in ("short", "messy", "slick"):
            total *= 0.42 + 0.58 * smooth(q[:, 2], -0.05, 0.30)
    lockdir = np.stack([no(q * 4.3 + 9), no(q * 4.3 + 31), no(q * 4.3 + 57)], 1)
    done = np.zeros(n, bool)
    p, d = P.copy(), N.copy()
    step = total / (steps - 1)
    for i in range(1, steps):
        t = i / (steps - 1)
        qq = (p - c) / H
        gN = _unit(gradient(f, p))
        if style == "afro":
            want = N + 0.25 * lockdir
        elif style == "mohawk":
            want = N * _v(0.3, 1, 1) + _v(0, 0.35 * t, 0.9) + 0.3 * lockdir
        elif tie is not None:
            want = _unit(sk - p) + 0.05 * lockdir
        elif style in ("short", "messy", "sides", "curly"):
            crown = _v(0.05, 0.16, 0.46)
            away = _unit((q - crown) * _v(1, 1, 0.55))
            fw = np.stack([0.55 * side * smooth(np.abs(q[:, 0]), 0, .2), np.full(n, -0.85), np.full(n, 0.10)], 1)
            want = away * (1 - 0.55 * top[:, None]) + fw * top[:, None] * 0.9
            want += down * (0.35 + 0.8 * t) * (1 - 0.75 * top)[:, None]
            if style in ("short", "messy"):   # the front stands up and falls to one side
                up = smooth(-q[:, 1], 0.12, 0.34) * top
                want += up[:, None] * (_v(0.55, 0.10, 1.25) * (1 - t) + _v(0.9, -0.2, -0.5) * t)
            want += lockdir * wild * 1.5
        elif style == "slick":
            want = np.stack([0.25 * side * (1 - top), np.full(n, 1.0), np.full(n, 0.15) - 0.8 * smooth(qq[:, 1], 0.1, 0.4)], 1) + lockdir * wild
        else:   # bob, long: from the parting down, and a fringe over the forehead
            want = np.stack([side * (1.0 - 0.75 * smooth(np.abs(qq[:, 0]), 0.10, 0.36)), 0.30 * smooth(q[:, 1], -0.25, 0.1) + 0.05,
                             -0.25 - 1.4 * smooth(np.abs(qq[:, 0]), 0.05, 0.34)], 1)
            back = smooth(q[:, 1], 0.05, 0.28)
            over = smooth(-qq[:, 1], .02, .16) * smooth(h["hair_line"] - .02 - qq[:, 2], 0, .10) * smooth(.46 - np.abs(qq[:, 0]), 0, .10)   # in front of the face: aside
            want = want * (1 - back[:, None]) + back[:, None] * _v(0, 0.35, -1.0)
            if fringe:
                b = front[:, None]
                want = np.where(b, np.stack([0.45 * side * smooth(np.abs(q[:, 0]), 0, .3) + 0.30, np.full(n, -0.55), np.full(n, -0.8)], 1), want)
            low = smooth(qq[:, 2], -0.20, -0.40) * (1 - over)
            want += (low * 0.75)[:, None] * np.stack([-np.sign(qq[:, 0]) * smooth(np.abs(qq[:, 0]), 0, .2), -np.sign(qq[:, 1]) * 0.35 * back, 0 * low], 1)
            want += lockdir * wild
            if not fringe:
                want[:, 0] += 2.6 * over * side
        want = _unit(want)
        if style not in ("afro", "mohawk"):   # hair lies on the skull, it does not go into it
            dist = f(p)
            lay = vol * (smooth(t, 0, 0.30) if tie is None else np.sin(np.pi * min(t * 1.15, 1)) * 0.9 + 0.12)
            near = smooth(dist, 3.0 * k["vol"] * H + 0.02 * H, 0.0)[:, None]
            inn = (want * gN).sum(1, keepdims=True)
            want = _unit(want - np.minimum(inn, 0) * gN * near)
        d = _unit(d * 0.55 + want * 0.62)
        new = p + d * step[:, None]
        if style not in ("afro", "mohawk"):
            dist = f(new)
            gap = lay - dist
            new += np.clip(gap, 0, 0.03 * H)[:, None] * gN
        if "to" in k:
            stop = np.where(front & fringe, qq[:, 2] < h["fringe_z"] + 0.02 * no(q * 9 + 4), p[:, 2] < zt)
            done |= stop
        if tie is not None:
            done |= np.linalg.norm(p - sk, axis=1) < 0.045 * H
        new[done] = p[done] + (new[done] - p[done]) * 1e-4
        S[:, i] = p = new
    if "to" in k and tie is None:   # no strand hangs over the eyes or the mouth
        e = (S - c) / H
        ok = ~((np.abs(e[..., 0]) < .30) & (e[..., 1] < -.15) & (e[..., 2] < h["hair_line"] - (.13 if not fringe else .30)) & (e[..., 2] > -.55)).any(1)
        S, n, front, side = S[ok], int(ok.sum()), front[ok], side[ok]
    S = _resample(S, 15)
    if tie is None and "to" not in k and style != "sides":   # hair that falls forward ends over the brows: they act
        e = (S - c) / H
        hit = (np.abs(e[..., 0]) < .34) & (e[..., 1] < -.15) & (e[..., 2] < h["brow_top"] + .022) & (e[..., 2] > -.3)
        S = S[:, :1] + (S - S[:, :1]) * np.where(hit.any(1), np.maximum(hit.argmax(1) - 1, 3) / 14, 1.0)[:, None, None]
    loose, near = S.copy(), np.zeros(n, int)
    group = (side > 0) + 2 * (front & fringe) if "to" in k else near   # a lock never joins hair from both sides of the parting, or fringe and side
    for j in np.unique(group):
        w = np.nonzero(group == j)[0]
        S[w], near_ = clump(S[w], rng, max(6, int(k["locks"] * len(w) / n)), k["clump"], 0.24)
        near[w] = near_ + 1000 * j
    t = np.linspace(0, 1, 15)
    if k["curl"]:
        r, turns = k["curl"]
        ph = no(near[:, None] * _v(3.1, 7.7, 1.3)) * 9
        T = _unit(np.gradient(S, axis=1))
        U = _unit(np.cross(T, _v(0.3, 0.2, 1)))
        W = np.cross(T, U)
        S = _resample(S, 28) if turns > 2 else S
        if turns > 2:
            T = _unit(np.gradient(S, axis=1))
            U = _unit(np.cross(T, _v(0.3, 0.2, 1)))
            W = np.cross(T, U)
            t = np.linspace(0, 1, 28)
        a = ph[:, None] + TAU * turns * t[None] * (0.8 + 0.4 * rng.random(n))[:, None]
        S = S + (r * H * smooth(t, 0.05, 0.5))[None, :, None] * (np.cos(a)[..., None] * U + np.sin(a)[..., None] * W)
    frizz = 0.006 * H * smooth(t, 0.2, 1.0)
    S = S + frizz[None, :, None] * rng.normal(size=(n, 1, 3))
    fine = np.ones(n)
    if style not in ("afro", "curly", "sides", "mohawk"):   # single hairs that go their own way, and a thin soft edge at the forehead
        a, lock = rng.random(n) < .010, near
        b = (scalp_mask(P[ok] if "to" in k and tie is None else P, h, style) < .8) & (rng.random(n) < .5)
        for sel, lo, hi, up in ((a, .55, .95, .030 if tie is not None or "to" in k else .015), (b, .16, .42, .020)):
            x = loose[sel]
            m_, z = len(x), len(t) - 1
            q_ = t[None] * (lo + (hi - lo) * rng.random((m_, 1))) * z
            i = np.minimum(q_.astype(int), z - 1)
            w, r = (q_ - i)[..., None], np.arange(m_)[:, None]
            x = x[r, i] * (1 - w) + x[r, i + 1] * w
            x = x + (t ** 1.4)[None, :, None] * H * up * rng.random((m_, 1, 1)) * (_unit(x - c) + .7 * rng.normal(size=(m_, 1, 3)))
            S, near, fine = np.concatenate([S, x]), np.concatenate([near, lock[sel]]), np.concatenate([fine, np.full(m_, .5)])
    e = (S - c) / H   # nothing hangs before the eyes and the mouth
    wide = max(.33, (h["eyes"][0].c[0] + .95 * h["eyes"][0].r) / H)
    ok = ~((np.abs(e[..., 0]) < wide - .12 * (e[..., 2] < -.1)) & (e[..., 1] < -.17) & (e[..., 2] < h["eye_top"]) & (e[..., 2] > -.55)).any(1)
    S, near, fine = S[ok], near[ok], fine[ok]
    ties = [] if tie is None else [project(f, (c + H * _v(tie) * _v(sd, 1, 1))[None], 6, 0.03 * H)[0] for sd in ((1, -1) if tie[0] else (1,))]
    return S, near, ties, fine


# ------------------------------------------------------------------ putting a person together

PALETTES = [  # top, bottom, shoes, accent
    ("#E3A72F", "#2F4A6B", "#B8432B", "#F4E7CF"), ("#5E7F4E", "#6B4A32", "#3A2A20", "#E0A23B"),
    ("#B23A5B", "#3B3650", "#E7D9C4", "#F0A35E"), ("#2F7F86", "#C9B48C", "#7A4A32", "#E76F51"),
    ("#6A5D9C", "#2C3550", "#C86A4A", "#F2C078"), ("#C4623F", "#46556B", "#2E2622", "#EAD7B7"),
    ("#8FB8A8", "#4B3A46", "#D9653B", "#F6E3B4"), ("#D8D0BE", "#7A3B32", "#2B2B33", "#3E7C8C"),
    ("#3E5C88", "#A9793F", "#E8E0D0", "#D2452F"), ("#D97B8F", "#50607A", "#F1E9DA", "#6FA39B")]

WORN = dict(top=("none", "tee", "tank", "shirt", "sweater", "hoodie", "vest", "coat", "raincoat", "dress"), bottom=("none", "trousers", "jeans", "shorts", "skirt"), shoes=("bare", "sneakers", "boots"),
            glasses=("none", "round", "square", "gold"), beard=("none", "stubble", "mustache", "goatee", "beard"), hat=("none", "beanie", "cap"), style=("film", "clay", "felt"),
            nose=("button", "snub", "broad", "long", "hook", "bulb"))

MOODS = {  # the face at rest: what is written into the design
    "cheerful": dict(mouth_smile=.10, lid_up=1, brow_arch=.12, brow_height=.010, lid_low=-2),
    "grumpy": dict(mouth_smile=-.26, lid_up=-6, brow_angle=-13, brow_height=-.022, brow_arch=-.15, lid_low=-3),
    "gentle": dict(mouth_smile=.05, lid_up=-3, brow_angle=6, brow_arch=.05),
    "worried": dict(mouth_smile=-.10, brow_angle=15, brow_height=.012, lid_up=3, brow_arch=-.1),
    "proud": dict(mouth_smile=.04, lid_up=-7, brow_height=.016, brow_arch=.15),
    "tired": dict(mouth_smile=-.05, lid_up=-10, brow_angle=8, brow_height=.004), "sly": dict(mouth_smile=.10, lid_up=-9, brow_angle=-7, lid_low=-6),
    "neutral": {}}


def _own(arm):
    """The collection of a character and everything of it that was made here. A copy the person made of it is another character."""
    obs = [arm] + [o for o in arm.children_recursive if o.get("astrid_kit")]
    return next((c for o in obs for c in o.users_collection if c.get("astrid_kit")), None), obs


def _data_of(obs):
    """Meshes, armatures, materials, node groups of these objects."""
    data = {o.data for o in obs if o.data}
    return [*data, *{m.node_group for o in obs for m in o.modifiers if m.type == "NODES" and m.node_group}, *{m for d in data for m in getattr(d, "materials", ()) if m}]


def _carry(old, new):
    """Animation goes from one owner to another: action, tracks, strips."""
    a = old.animation_data
    if not a or not (a.action or a.nla_tracks):
        return
    b = new.animation_data or new.animation_data_create()
    for t in a.nla_tracks:
        q = b.nla_tracks.new()
        q.name = t.name
        for x in t.strips:
            if x.type != "CLIP" or not x.action:
                continue
            y = q.strips.new(x.name, int(x.frame_start), x.action)
            y.action_slot = x.action_slot
            for k in ("action_frame_start", "action_frame_end", "scale", "repeat", "frame_start", "frame_end", "use_auto_blend", "blend_in", "blend_out", "blend_type", "extrapolation",
                      "use_reverse", "mute", "use_animated_influence"):
                setattr(y, k, getattr(x, k))
            if not x.use_animated_influence:
                y.influence = x.influence
        q.mute, q.lock = t.mute, t.lock
    if a.action:
        b.action = a.action
        b.action_slot = a.action_slot
    b.use_nla = a.use_nla


class _Kit:
    """What belongs to one character while it is built. A character of the same name gives its place, pose, acting and things to the new one."""

    now = None

    def __init__(self, name, coll=None):
        old = bpy.data.objects.get(name)
        if old is not None and not (old.get("astrid_kit") and old.type == "ARMATURE"):
            raise ValueError("%r is the name of something else in this file. Give the character another name" % name)
        self.name, self.old, self.renamed = name, old, []
        above = [coll] if coll else []
        if old:
            c, obs = _own(old)
            above = above or [x for x in [q.collection for q in bpy.data.scenes] + list(bpy.data.collections) if c and c.name in x.children]
            for x in [*obs, *_data_of(obs), *([c] if c else [])]:
                if x.name.startswith(name):
                    self.renamed.append((x, x.name))
                    x.name = "~" + x.name
        self.mats = {m.name for m in bpy.data.materials}
        self.coll = bpy.data.collections.new(name)
        self.coll["astrid_kit"] = True
        for x in above or [bpy.context.scene.collection]:
            x.children.link(self.coll)
        _Kit.now = self

    def undo(self):
        """The build failed: nothing of it stays, and the old character is as it was."""
        obs = [o for o in self.coll.objects if o.get("astrid_kit")]
        for a in obs:
            _give_back(a)
        _clear(self.coll, obs)
        bpy.data.batch_remove([m for m in bpy.data.materials if m.name not in self.mats and not m.users])
        for x, n in self.renamed:
            x.name = n
        if self.old and self.old.get("astrid_home"):   # it has given its thing back already
            remove(self.old)

    def done(self, new):
        old = self.old
        if not old:
            return
        home, was = (x.get("astrid_home") for x in (new, old))   # where a thing stood when it got its face
        M = new.matrix_basis.copy()
        for k in ("parent", "parent_type", "parent_bone", "matrix_parent_inverse", "rotation_mode", "location", "rotation_euler", "rotation_quaternion", "scale", "hide_render", "hide_viewport"):
            setattr(new, k, getattr(old, k))
        if home and was:
            f = lambda q: Matrix([q[i:i + 4] for i in (0, 4, 8, 12)])
            new.matrix_basis = old.matrix_basis @ f(was).inverted() @ f(home)
        elif home:
            new.matrix_basis = M
        for k in old.keys():
            if k not in new.keys():
                v = old[k]
                new[k] = v.to_dict() if hasattr(v, "to_dict") else v
        for c in old.constraints:
            new.constraints.copy(c)
        for p in old.pose.bones:
            q = new.pose.bones.get(p.name)
            if q:
                q.location, q.rotation_euler, q.scale = p.location, p.rotation_euler, p.scale
        _carry(old, new)
        by = {n: x for x, n in self.renamed if isinstance(x, bpy.types.Object)}
        f, g = (x and x.data.shape_keys for x in (by.get(old.get("astrid_faces")), bpy.data.objects.get(new.get("astrid_faces", ""))))
        if f and g:
            _carry(f, g)
            for k in f.key_blocks[1:]:
                if k.name in g.key_blocks and not k.name.startswith(("fix_", "blink_arc", "look_")):
                    g.key_blocks[k.name].value = k.value
        c, obs = _own(old)
        if c:   # what the person put to it moves along
            [self.coll.objects.link(o) for o in c.objects if o not in obs and o.name not in self.coll.objects]
            [self.coll.children.link(x) for x in c.children]
        for x, n in self.renamed:   # parents, targets of constraints and cameras point to the new one
            y = bpy.data.objects.get(n)
            if isinstance(x, bpy.types.Object) and y:
                x.user_remap(y)
        vl = bpy.context.view_layer
        if vl.objects.active == old and new.name in vl.objects:   # it was selected: the new one is
            if old.mode != "OBJECT":
                bpy.ops.object.mode_set(mode="OBJECT")
            vl.objects.active = new
            new.select_set(True)
        _clear(c, obs)
        vl.update()


def _build(make):
    """A build that fails leaves nothing behind."""
    @functools.wraps(make)
    def run(*a, **k):
        _Kit.now, UNIT[0] = None, 1.0
        try:
            arm = make(*a, **k)
            _Kit.now.done(arm)
        except BaseException:
            if _Kit.now:
                _Kit.now.undo()
            raise
        finally:
            _Kit.now, UNIT[0] = None, 1.0
        return arm
    return run


def _clear(coll, obs):
    data = _data_of(obs)
    for o in obs:
        bpy.data.objects.remove(o)
    if coll:
        bpy.data.collections.remove(coll)
    for d in data:   # or every new build leaves a whole character in memory; what others use stays
        if d.users == 0:
            bpy.data.batch_remove([d])


def _lend(o, arm, names):
    """Notes how a thing of the person was before it got a face, so that it can be given back."""
    was = dict(type=o.parent_type, bone=o.parent_bone, inverse=[list(r) for r in o.matrix_parent_inverse], basis=[list(r) for r in o.matrix_basis], renamed=[])
    for g in [g for g in o.vertex_groups if g.name in names]:   # groups of the person that are called like a bone
        n = g.name
        g.name = n + " before"
        was["renamed"].append([n, g.name])
        for m in o.modifiers:
            if getattr(m, "vertex_group", None) == n:
                m.vertex_group = g.name
    o["astrid_lent"], o["astrid_lent_to"] = json.dumps(was), arm
    if o.parent:
        o["astrid_lent_parent"] = o.parent


def _give_back(arm):
    """Things that got a face stand again where they stood, as they were."""
    for o in [o for o in bpy.data.objects if o.get("astrid_lent") and o.get("astrid_lent_to") == arm]:
        was = json.loads(o["astrid_lent"])
        for m in [m for m in o.modifiers if m.type == "ARMATURE" and m.object == arm]:
            o.modifiers.remove(m)
        for g in [g for g in o.vertex_groups if g.name in arm.data.bones]:
            o.vertex_groups.remove(g)
        for n, g in was["renamed"]:
            if g in o.vertex_groups:
                o.vertex_groups[g].name = n
                for m in o.modifiers:
                    if getattr(m, "vertex_group", None) == g:
                        m.vertex_group = n
        o.parent = o.get("astrid_lent_parent")
        if o.parent:
            o.parent_type, o.parent_bone = was["type"], was["bone"]
        o.matrix_parent_inverse, o.matrix_basis = Matrix(was["inverse"]), Matrix(was["basis"])
        for c in [c for c in o.users_collection if c.get("astrid_kit") and len(o.users_collection) > 1]:
            c.objects.unlink(o)
        for k in ("astrid_lent", "astrid_lent_to", "astrid_lent_parent"):
            if k in o:
                del o[k]
    bpy.context.view_layer.update()


def remove(who):
    """Takes a character away. Things of the person that hang on it or got a face from it stay in the file, where they are."""
    arm = bpy.data.objects.get(who) if isinstance(who, str) else who
    if arm is None:
        return
    if not (arm.get("astrid_kit") and arm.type == "ARMATURE"):
        raise ValueError("%r was not made by this kit, so it is not removed" % arm.name)
    _give_back(arm)
    c, obs = _own(arm)
    for o in arm.children_recursive:
        if o not in obs and o.parent in obs:
            at = o.matrix_world.copy()
            o.parent = None
            o.matrix_world = at
    if c and (c.children or any(o not in obs for o in c.objects)):   # the person keeps something in it: then it is theirs
        del c["astrid_kit"]
        c = None
    _clear(c, obs)


def _seed(name, seed):
    """Two names are two people, and the same name is always the same one."""
    return zlib.crc32(name.encode()) % 100000 if seed is None else int(seed)


def _defaults(s, seed):
    """Fills in what the description leaves open: by age first, then a little by chance."""
    s = dict(s)
    for k in ("top", "bottom", "shoes", "hat", "glasses", "beard", "hair"):   # None and False mean: without
        if k in s and (s[k] is None or s[k] is False):
            s[k] = "bare" if k == "shoes" else "none"
        elif s.get(k) is True:
            s[k] = {"glasses": "round", "beard": "beard", "hat": "beanie"}.get(k) or s.pop(k)
    if isinstance(s.get("colors"), str):
        s["colors"] = (s["colors"],)
    rng = np.random.default_rng(seed)
    age = s.get("age", 30)
    d = {k: float(np.interp(age, AGE, v)) for k, v in BY_AGE.items()}
    pick = lambda *a: a[int(rng.integers(len(a)))]
    wob = lambda x, by: x * float(1 + by * rng.uniform(-1, 1))
    for k, by in dict(eye=.09, eye_x=.05, ears=.18, nose_size=.14, cheeks=.14, iris=.05, heads=.05, height=.04).items():
        d[k] = wob(d[k], by)
    face = np.random.default_rng(seed + 501)   # a second die: what is thrown with the first one stays as it is
    near, vary = lambda x, by: float(x + by * face.uniform(-1, 1)), lambda x, by: float(x * (1 + by * face.uniform(-1, 1)))
    d["lid_up"], d["lid_low"] = vary(d["lid_up"], .10), vary(d["lid_low"], .10)
    kid = float(smooth(age, 16, 9))   # round young faces need larger differences, or they are all siblings
    for k, by in dict(eye=.12, eye_x=.06, cheeks=.22, nose_size=.18, ears=.15).items():
        d[k] = vary(d[k], by * kid)
    d["eye_z"] = near(d["eye_z"], .010 + .014 * kid)
    d["lid_up"] -= 6.0 * kid
    d["lid_low"] -= 2.5 * kid
    d["nose_size"] *= 1 - .22 * kid
    old = age > 58
    d.update(age=age, head=pick("round", "oval", "heart", "square", "pear", "long") if age > 11 else pick("round", "square", "oval", "heart", "pear"),
             nose=pick("button", "snub", "broad") if age < 13 else pick("snub", "broad", "long", "hook", "bulb") if age < 58 else pick("bulb", "long", "hook", "broad"),
             build="average" if age < 13 else pick(*BUILDS), skin=pick(*SKINS), mood=pick("cheerful", "gentle", "neutral"),
             head_wide=vary(wob(1.0, .05), .05 * kid), jaw=vary(1.0, .09 + .06 * kid), chin=vary(1.0, .20), eye_out=.20, eye_turn=4, lid_wide=near(52, 3), eye_tilt=float(rng.uniform(-4, 9)) + 1.5, almond=float(rng.uniform(.10, .50)) + .25 * (age > 13), lid=.052, crooked=float(rng.choice([-1, 1]) * rng.uniform(.04, .10)),
             nose_z=near(-.165 + .02 * (age > 13), .014), nostrils=True, mouth=vary(.125 + .02 * (age > 13), .17 + .06 * kid) * (1 - .15 * kid), mouth_z=near(-.285 + .01 * (age > 13), .012), mouth_smile=near(.08, .05),
             lip_up=vary(.024 - .005 * (age < 13), .28), lip_low=vary(.038 - .004 * (age < 13), .24), lip_thick=vary(.023, .15), hair_line=near(float(np.interp(age, [3, 12, 30, 80], [.318, .298, .268, .275])), .018), girth=1.0, shoulders=1.0, limbs=1.0, hips=1.0, belly=1.0, bust=0.0, arms=1.0,
             feet=1.12 if age < 13 else 1.05, neck_wide=1.0, fingers=4, finger_fat=1.12 if age < 13 else 1.0, brow_thick=vary(.027, .24) * (1 + .25 * kid), brow_height=near(.004 + .003 * kid, .010),
             brow_angle=near(4 * kid, 4), brow_arch=near(.34 - .06 * kid, .18), brow_long=vary(1.0, .10), bushy=.15 if not old else .5, lashes=0, freckles=0.0, blush=float(np.interp(age, [8, 20, 60], [.75, .50, .55])), wrinkles=float(np.interp(age, [35, 60, 85], [0, .5, 1])),
             style="film", pupil=.44, catchlight=1.0, teeth=8, tooth_gap=.35, tooth_size=1.0, part=float(rng.choice([-1, 1])) * .5, fringe=bool(rng.random() < .6),
             hair_length=1.0, hair_amount=1.0, wild=None, beard="none", glasses="none", hat="none", scarf=False, pattern=None, layers=None,
             palette=int(rng.integers(len(PALETTES))), quality=1.0, seed=seed, skirt=0.0, species=None, slit=0.0, sharp=0.0, legs=2, wings=False, ears_=None, tail=None,
             eyes=pick("brown", "hazel", "green", "blue", "grey", "amber"))
    skin = s.get("skin", d["skin"])
    if skin in ("brown", "deep", "ebony"):
        d["eyes"] = pick("brown", "brown", "hazel")
    d["hair_color"] = pick("grey", "white") if old else pick("black", "dark", "black") if skin in ("deep", "ebony") else pick("black", "dark", "brown") if skin in ("brown", "tan") else pick("dark", "brown", "chestnut", "ginger", "blond")
    d["hair"] = pick("sides", "slick", "short", "bun") if old else pick("bob", "short", "messy", "curly", "pigtails", "ponytail")
    d["top"] = pick("sweater", "shirt", "vest") if old else pick("hoodie", "tee", "sweater", "shirt")
    d["bottom"] = "shorts" if age < 9 and rng.random() < .5 else "trousers"
    d["shoes"] = pick("boots", "sneakers")
    if s.get("species"):
        if s["species"] not in SPECIES:
            raise ValueError("species: %r. There are: %s" % (s["species"], ", ".join(SPECIES)))
        four = s.get("legs") == 4
        for k, by in dict(eye=.08, eye_x=.04).items():
            d[k] = float({"eye": .150, "eye_x": .195}[k] * (1 + by * rng.uniform(-1, 1)))
        d.update(age=9, heads=1.86 if four else 2.5, height=.62 if four else 1.0, eye_z=.045, eye_turn=11, lid_up=32, lid_low=35, lid=.075, crooked=0.0, iris=.62, almond=.45, eye_tilt=6, ears=1.0,
                 build="average", hair="none", top="none", bottom="none", shoes="bare", feet=1.45, hands=1.15, fingers=3, finger_fat=1.25, cheeks=1.0, jaw=1.0, chin=1.0, brow_arch=.35, brow_long=1.0, mouth=.20, mouth_smile=.16, eye_out=.40,
                 teeth=8, tooth_size=.55, tooth_gap=.5, sharp=.35, wrinkles=0, gaunt=0, nostrils=True, leg=.29, limb=1.25, neck=-.05, neck_wide=1.35, stoop=0, blush=0, brow_height=.004, brow_thick=.022, lip_thick=.012,
                 slit=0.0, mood="cheerful", pupil=.46, shoulder=.105, brow_angle=4)
        d.update(BEAST)
        d.update(SPECIES[s["species"]])
        d["quad"] = {**BEAST["quad"], **d["quad"], **s.get("quad", {})}
        d["species"], d["legs"] = s["species"], 2
        if four:   # small animals on four legs live from a big head
            d["heads"] = 1.86 + .3 * max(d["heads"] - 2.35, 0)
        d["hair_color"] = _shift(s.get("coat", d["coat"]), .40)   # the brows: the coat again, darker, or they look glued on
    bad = set(s) - set(d) - {"colors", "name"}
    if bad:
        raise ValueError("unknown: %s. There are: %s" % (", ".join(sorted(bad)), ", ".join(sorted(d))))
    mood = s.get("mood", d["mood"])
    if mood not in MOODS:
        raise ValueError("mood: %r. There are: %s" % (mood, ", ".join(MOODS)))
    for k, v in MOODS[mood].items():
        if k not in s:
            d[k] += v
    d.update(s)
    for key, table in WORN.items():
        if d[key] not in table:
            raise ValueError("%s: %r. There are: %s" % (key, d[key], ", ".join(map(str, table))))
    for key, table in dict(head=HEADS, build=BUILDS, skin=SKINS, hair={**HAIR, "none": 0}, mood=MOODS).items():
        if d[key] not in table and not (key == "skin" and (d[key] in COLORS or str(d[key]).startswith("#"))):
            raise ValueError("%s: %r. There are: %s" % (key, d[key], ", ".join(table)))
    d["colors"] = [d.get("colors", ())[i] if i < len(d.get("colors", ())) and d["colors"][i] else x for i, x in enumerate(PALETTES[d["palette"] % len(PALETTES)])]
    return d


def _paint(P, base, spots):
    """Color per point from soft spots: (center, radii, color, strength), both sides at once when x is not 0."""
    col = np.repeat(rgb(base)[None], len(P), 0)
    for c, r, k, a in spots:
        c, r = _v(c), np.ones(3) * np.asarray(r, float)
        Q = P.copy()
        if c[0] > 0:
            Q[:, 0] = np.abs(Q[:, 0])
        w = (a * np.exp(-(((Q - c) / r) ** 2).sum(1)))[:, None]
        k = rgb(k) if isinstance(k, str) else np.asarray(k)
        col = col * (1 - w) + w * k
    return col


def _blush(base):
    """A redder tone of the same skin. On dark skin blood shows as depth, not as red."""
    b = rgb(base)
    k = float(np.interp(b @ _v(.21, .72, .07), [.04, .45], [.45, 1]))
    return np.clip(b * (1 + k * _v(.02, -.46, -.50)) + k * _v(.05, 0, .004), 0, 1)


def _shift(c, light=1.0, warm=0.0):
    c = rgb(c) if isinstance(c, str) else np.asarray(c, float)
    return np.clip(c * light * _v(1 + warm, 1, 1 - warm), 0, 1)


@_build
def person(name="Person", seed=None, coll=None, **say):
    """A finished person. Every number and word in _defaults can be given; what is left out follows from age and seed.

    age, height, heads (height in heads), head, nose, build, skin, eyes, hair, hair_color, mood, top, bottom, shoes, hat, glasses, beard,
    colors=(top, bottom, shoes, accent), style="film"|"clay"|"felt". Returns the armature."""
    seed = _seed(name, seed)
    s = _defaults(say, seed)
    for k in ("eyes", "hair_color", "skin", "coat", "under", "marks"):   # a wrong word is said before anything is built
        rgb(s[k], dict(eyes=IRISES, hair_color=HAIRS, skin=SKINS).get(k)) if s.get(k) is not None else None
    [rgb(c) for c in s["colors"]]
    rng = np.random.default_rng(seed + 77)
    K = _Kit(name, coll)
    T = s["height"]
    UNIT[0] = T / 1.3
    H = T / s["heads"]
    beast, four, wings = bool(s["species"]), s["legs"] == 4, s["wings"]
    trunk, A, L, J = (quad_body if four else person_body)(s, T, H)
    h = (beast_head if beast else person_head)(s, J["headc"], H)
    if wings:   # a bird is an egg on two feet
        A = wing_shape(J, T, s["limb"])
        zm_ = J["zc"] + .46 * J["tor"]
        egg = Blob(sym=True, soft=.012 * T).add(ball((0, -.004 * T, zm_), T * _v(.158, .150, 0) + _v(0, 0, .66 * J["tor"]))).add(ball((0, -.020 * T, zm_ - .20 * J["tor"]), T * _v(.150, .150, 0) + _v(0, 0, .48 * J["tor"])), .06 * T)
        egg.add(limb(J["neck"] - _v(0, 0, .05 * T), J["head"] + _v(0, 0, .06 * H), .10 * T, .11 * T), .06 * T)
        trunk = egg
    h["brow_top"] = s["eye_z"] + s["eye"] * (1.15 + .8 * s["brow_arch"]) + s["brow_height"] + s["brow_thick"]
    h["fringe_z"], h["eye_top"] = min(h["brow_top"] + .035, s["hair_line"] - .04), s["eye_z"] + s["eye"] * 1.02
    f = Blob(sym=True).add(trunk).add(A, 0.040 * T).add(L, 0.030 * T)
    tail = None
    if s["tail"]:
        tl, tr, tk = s["tail"]
        base = J["hip"] + (_v(0, s["quad"]["waist"] * T * .95, s["quad"]["waist"] * T * .35) if four else _v(0, .060 * T * J["girth"] ** .6, -.030 * T))
        base[1] += trace(lambda P: -trunk(P), base[None] - _v(0, .05 * T, 0), _v(0, 1, 0)[None])[0] - .065 * T
        TP, TR = tail_path(tk, base, tl, tr, T)
        J["tail_root"], tail = TP[0], Blob()
        for i in range(8):
            tail.add(limb(TP[i], TP[i + 1], TR[i], TR[i + 1]), .35 * tr * T if i else 0)
        if tk != "fan":
            f.add(tail, 0.022 * T)
    f.add(h["f"], (0.030 if not four else .06) * T)
    M = {k: i for i, k in enumerate(("skin", "inner", "teeth", "tongue", "eye", "cornea", "brow", "lash"))}
    M.update(rim=0, lip=0)
    q = s["quality"]
    sh = H / ((38 if four else 46 + 12 * min(1.0, 1.5 * s["wrinkles"])) * q)   # folds need a finer net
    xh = 0.50 * H
    fx, fy, fz = [(-xh, xh, sh)], [(J["headc"][1] - 0.6 * H, J["headc"][1] + (.1 if beast else .2) * H, sh * 1.1)], [(T - 1.02 * H, T + 0.02 * H, sh), (0, 0.07 * T, T / 190)]
    if beast:   # the marks of the brows, the line under the nose
        z = J["headc"][2] + (s["eye_z"] + 1.05 * s["eye"]) * H
        fz.append((z, z + .16 * H, sh * .62)), fx.append((-.03 * H, .03 * H, sh * .5))
    else:   # wings of the nose, lips and chin
        fx.append((-.13 * H, .13 * H, sh * .62)), fz.append((h["mouth"].z - .07 * H, h["nose"][2] + .06 * H, sh * .62))
    if not (four or wings):   # thin arms need a net that is finer than they are
        ar = [float(-A((J["elbow"] + (J["wrist"] - J["elbow"]) * k)[None])[0]) for k in (.5, .95)]
        fs = max(min(ar) / 2.6, T / 260)
        if fs < T / (115 * q):
            a_, b_ = np.minimum(J["elbow"], J["wrist"]) - .03 * T, np.maximum(J["elbow"], J["wrist"]) + .03 * T
            fx.append((a_[0], b_[0], fs)), fy.append((a_[1], b_[1], fs)), fz.append((a_[2], b_[2], fs * 1.3))
    g = surface(f, T / ((92 if four else 115) * q), (fx, fy, fz))
    pawed = four or wings
    relax(g, f, 5)
    # hands come from their own finer net
    hl = 0.108 * T * s["hands"]
    HS, hbones = hand_shape(s["fingers"], s["finger_fat"], 1.0)
    if pawed:
        hbones = {}
    else:
        hg = surface(HS, 0.0215 / q, sym=False)
        relax(hg, HS, 6)
        hg.drop_faces((hg.V[:, 1] < 0.02)[hg.Q].any(1))
        hg.compact()
    B, R = quad_bones(J, T, H, h["eyes"]) if four else person_bones(J, T, H, hl, hbones, h["eyes"])
    d = J["arm_dir"]
    mir = _v(-1, 1, 1)
    for sd in () if pawed else (1, -1):
        m = _v(sd, 1, 1)
        near = lambda l, V: abs((V[l].mean(0) - J["wrist"] * m) @ (d * m)) < 0.03 * T and np.linalg.norm(V[l].mean(0) - J["wrist"] * m) < 0.05 * T
        there = (np.linalg.norm(g.V - J["wrist"] * m, axis=1) < 0.09 * T)[g.Q].all(1)
        best = (0, None)
        for back in (.012, .015, .018, .021, .024, .009, .027):   # the arm must end in one clean ring, not in a pinched one
            over = ((g.V * m - J["wrist"]) @ d > -back * T) & (g.V[:, 0] * sd > J["elbow"][0])
            rings = [l for l in open_edges(Geo(g.V, g.Q[there & ~over[g.Q].any(1)])) if near(l, g.V)]
            good = max(map(len, rings), default=0) / max(1, len(rings))
            if good > best[0]:
                best = (good, over)
            if len(rings) == 1:
                break
        g.drop_faces(best[1][g.Q].any(1))
        Q = hg.Q if sd > 0 else hg.Q[:, ::-1]
        o = Geo((J["wrist"] + (hg.V * hl) @ R.T) * m, Q)
        nl = nails(hbones, s["fingers"], s["finger_fat"])
        nl = Geo((J["wrist"] + (nl.V * hl) @ R.T) * m, nl.Q if sd > 0 else nl.Q[:, ::-1]).set("nail", 1.0)
        o.join(nl)
        o.data["hand"] = np.full(len(o.V), float(sd))
        g.join(o)
        ends = sorted(sorted([l for l in open_edges(g) if near(l, g.V)], key=len)[-2:], key=lambda l: (g.V[l].mean(0) * m) @ d)
        zip_loops(g, ends[0], ends[-1], d * m, J["wrist"] * m)
    g.compact()
    hand_w = lambda P, i=np.linalg.inv(R): HS(((P * _v(1, 1, 1) - J["wrist"]) @ R) / hl) * hl
    f2 = Blob(sym=True).add(f).add(Shape(hand_w, J["wrist"] - 1.4 * hl, J["wrist"] + 1.4 * hl), 0.012 * T)
    if not pawed:
        wr = np.minimum(np.linalg.norm(g.V - J["wrist"], axis=1), np.linalg.norm(g.V - J["wrist"] * mir, axis=1))
        relax(g, f2, 10, fixed=wr > 0.05 * T)
    # the openings of the face
    for e in h["eyes"]:
        lid_loops(g, f, e, M)
    lip_loops(g, h["mouth"], M)
    face_relax(g, f, h["eyes"])
    for e in h["eyes"]:   # the skin lies over the eye also where the face falls away beside it
        d = g.V - e.c
        n = np.linalg.norm(d, axis=1)
        on = (n < 1.045 * e.r) & (d @ e.f > 0) & ((g.data["lidside"] == 0) | (g.data["lid"] > .02)) & (g.data["cave"] == 0)
        g.V[on] = e.c + d[on] / n[on, None] * 1.045 * e.r
    if not beast:
        features(g, f, h, s)
    for l in open_edges(g, 3):   # pinholes at the tips of thin ears and beside the eyes
        if len(l) < 14:
            t = np.stack([np.full(len(l) - 2, l[0]), l[2:], l[1:-1]], 1)
            g.T, g.mt = np.concatenate([g.T, t]), np.concatenate([g.mt, np.zeros(len(t), int)])
    ncol = len(g.V)
    m = h["mouth"]
    if s["tooth_size"] > 0:
        o = teeth(m, M, s["teeth"], s["tooth_size"], s["tooth_gap"], sharp=s["sharp"])
        if beast:   # a thin jaw: teeth and tongue stay under its skin
            o.V -= np.maximum(m.f(o.V) + .024 * H, 0)[:, None] * gradient(m.f, o.V)
        g.join(o)
    else:   # a beak has a tongue but no teeth
        o = teeth(m, M, 2, .5)
        o.drop_faces((o.data["teeth"] != 0)[o.Q].any(1))
        o.T, o.mt = o.T[(o.data["teeth"][o.T] == 0).all(1)], o.mt[(o.data["teeth"][o.T] == 0).all(1)]
        o.compact()
        g.join(o)
    for e in h["eyes"]:
        o = eyeball(e, M, s["iris"], detail=32)
        g.join(o.set("eye", 1.0).set("eyeside", float(e.side)))
    brows = [Brow(f, e, H, s["brow_height"] + .10 * s["crooked"] * e.side, s["brow_long"], s["brow_angle"], s["brow_arch"] * (1 + 1.5 * s["crooked"] * e.side)) for e in h["eyes"]]
    h["brows"] = brows
    for b in brows if not beast else ():
        hairy = s["style"] == "film"
        g.join(brow_mesh(b, s["brow_thick"] * (.45 if hairy else 1), M, bushy=s["bushy"], seed=seed))
        if hairy:
            g.join(brow_hairs(b, s["brow_thick"], M, seed, int(330 * (1 + s["bushy"]))))
    for e in h["eyes"]:
        g.join(lash_mesh(e, M, count=int(s["lashes"]), thick=(.050 if s["lashes"] else .042) if not beast else .034))
    # ---- clothes first decide which skin nobody will ever see
    B.chain("trunk", ["hips", "spine", "chest", "neck"], trunk, 0.012 * T, [0.040 * T, 0.045 * T, 0.028 * T] if not four else [.09 * T, .09 * T, .06 * T], curve=four)
    B.chain("head", ["head"], h["f"] if not beast else h["skull"], (0.010 if not four else .018) * T)
    if tail is not None:
        cnt = 2 if tl < .2 else 5
        cut_ = np.linspace(0, 8, cnt + 1)
        pt = [np.array([np.interp(x, np.arange(9), TP[:, i]) for i in range(3)]) for x in cut_]
        nt_ = ["tail%d" % (i + 1) for i in range(cnt)]
        for i, n in enumerate(nt_):
            B.add(n, pt[i], pt[i + 1], (0, 0, 1) if tk != "up" else (0, 1, 0), nt_[i - 1] if i else "hips", connect=i > 0)
            B.roles["tail.%d" % (i + 1)] = n
        B.chain("tail", nt_, tail, .010 * T, [.045 * T] * (cnt - 1), curve=True)
    if beast and h["ears"]:
        l = h["ears"]["line"]
        ne = ["ear%d" % (i + 1) for i in range(len(l) - 1)]
        for i, n in enumerate(ne):
            B.add(n, l[i], l[i + 1], h["ears"]["fwd"], "head" if i == 0 else ne[i - 1], both=True)
        B.chain("ear", ne, h["ears"]["f"], .012 * H, [.07 * H] * (len(ne) - 1), both=True, curve=True)
        B.roles.update({"ear.L": "ear1.L", "ear.R": "ear1.R"})
    if wings:
        B.roles.update({"wing.L": "shoulder.L", "wing.R": "shoulder.R"})
        for sd in ".L", ".R":
            B.roles.pop("fingers" + sd)
            del B.b["ctl_fingers" + sd]
    B.chain("arm", ["shoulder", "upper_arm", "forearm", "hand"], A, 0.012 * T, [0.022 * T, 0.021 * T, 0.014 * T], both=True)
    B.chain("leg", ["thigh", "shin", "foot", "toe"], L, 0.016 * T, [0.030 * T, 0.022 * T, 0.013 * T], both=True)
    inv = np.linalg.inv(R)
    local = lambda P: ((P - J["wrist"]) @ inv.T) / hl
    palm = Blob().add(limb((0, -0.3, 0), (0, 0.06, 0), .125, .13)).add(limb((0, .05, 0), (0, .42, 0), .20, .20, .4, (0, 0, 1)), .05)
    B.chain("hand", ["forearm", "hand"], lambda P: palm(local(P)) * hl, 0.035 * hl, [0.12 * hl], both=True)
    if pawed:
        B.chains = [c_ for c_ in B.chains if c_["kind"] != "hand"]
    for n in sorted({b.rsplit("_", 1)[0] for b in hbones}):
        F = Blob()
        for j in "123":
            a, c, _ = hbones[n + "_" + j]
            F.add(limb(a, c, 0.05, 0.05))
        B.chain("finger", [n + "_1", n + "_2", n + "_3"], lambda P, F=F: F(local(P)) * hl, 0.022 * hl, [0.055 * hl, 0.05 * hl], both=True)
    wearing = Wardrobe(K, s, T, H, J, B, trunk, A, L, h, seed)
    wearing.dress()
    hide = wearing.hidden(g.V)
    hide[ncol:] = False
    hide &= g.data["cave"] + np.abs(g.data["lidside"]) == 0
    # ---- weights
    E = g.edges()
    net = Spread(len(g.V), E)
    for k in ("hand", "brow"):
        g.data.setdefault(k, np.zeros(len(g.V)))
    onhand = g.data["hand"] != 0
    W, names = B.weights(g.V, only={"trunk", "head", "arm", "leg", "tail", "ear"})
    if onhand.any():
        W[onhand] = B.weights(g.V[onhand], only={"hand", "finger"})[0]
    ix = {n: i for i, n in enumerate(names)}
    for _ in range(5):
        W = 0.5 * W + 0.5 * net(W)
    facepart = np.zeros(len(g.V), bool)
    facepart[ncol:] = True
    facepart |= (g.data["cave"] > 0) | (g.data["lip"] > 0) | (g.data["lidside"] != 0)
    W[facepart] = 0
    W[facepart, ix["head"]] = 1
    for sd, n in ((1, "eye.L"), (-1, "eye.R")):
        k = g.data["eyeside"] == sd
        W[k] = 0
        W[k, ix[n]] = 1
    if beast and h["ears"]:   # a big ear reaches the nose by distance alone, and would pull it along: it gets only its own side of the head
        for sd, e_ in ((1, ".L"), (-1, ".R")):
            own = smooth(g.V[:, 0] * sd / h["ears"]["line"][0][0], .35, .70)
            for n in ne:
                lost = W[:, ix[n + e_]] * (1 - own)
                W[:, ix[n + e_]] -= lost
                W[:, ix["head"]] += lost
    # ---- expressions, only where the face is
    lo = h["c"][2] - 0.80 * H
    fi = np.nonzero((g.V[:, 2] > lo) & (np.abs(g.V[:, 0]) < 0.75 * H) & (g.data["hand"] == 0) & (W[:, ix["head"]] + W[:, ix["eye.L"]] + W[:, ix["eye.R"]] > .05))[0]
    sub = Geo(g.V[fi])
    sub.data = {k: v[fi] for k, v in g.data.items()}
    piv = h["c"] + H * _v(0, 0.03, -0.18)
    fk = face_keys(sub, f, h["eyes"], m, brows, H, piv, h["c"][2] - 0.49 * H, h["nose"], h["nose_r"], loose=.8 if beast else 1.0, jaws=float(np.interp(s["muzzle"][0], [.10, .30], [1, .62])) * (.75 if h["beak"] else 1) if beast else 1.0, snout=beast and not h["beak"] and s["muzzle"][0] > .14, furry=beast and not h["beak"])
    keys = {}
    much = smooth(W[fi, ix["head"]] + W[fi, ix["eye.L"]] + W[fi, ix["eye.R"]], .38, .92)[:, None]   # the face ends where the neck begins
    for k, P in fk.items():
        X = g.V.copy()
        X[fi] += (P - X[fi]) * much
        keys[k] = X
    if beast and h["ears"]:   # the ears say it too: outwards and back in degrees. Part of the keys, so whoever moves the face moves them
        l = h["ears"]["line"]
        for k, (a, b) in dict(brow_sad=(32, 14), brow_down=(18, 44), brow_up=(-9, -14), squint=(6, 8), smile=(12, 6), frown=(12, 10), sneer=(8, 22)).items():
            for sd in (1, -1):
                key = k if k in keys else k + (".L" if sd > 0 else ".R")
                w = sum(W[:, ix[n + (".L" if sd > 0 else ".R")]] for n in ne)
                i = np.nonzero(w > .01)[0]
                o = l[0] * _v(sd, 1, 1)
                x = g.V[i] - o
                for deg, ax in ((a, _v(0, 1, 0)), (b, _v(-1, 0, 0))):
                    t = math.radians(deg) * (sd if ax[1] else 1)
                    x = x * math.cos(t) + np.cross(ax, x) * math.sin(t) + np.outer(x @ ax, ax) * (1 - math.cos(t))
                keys[key][i] += w[i, None] * (x + o - g.V[i])
    # ---- color
    c, blush = h["c"], _blush(SKINS.get(s["skin"], s["skin"]))
    skin = SKINS.get(s["skin"], s["skin"])
    hz = lambda *p: tuple(c + H * _v(p))
    b = s["blush"]
    e0 = h["eyes"][0]
    base = rgb(skin)
    spots = [(hz(0, -.35, .22), H * _v(.30, .3, .16), base * _v(1.04, 1.0, .88), .40), (hz(0, -.1, -.46), H * _v(.42, .4, .13), base * _v(.90, .84, .82), .55),   # the forehead golden, the jaw deeper
             (hz(.25, -.30, e0.c[2] / H - c[2] / H - 1.0 * s["eye"] - .035), H * _v(.12, .2, .085), blush, b), (tuple(h["nose"]), H * _v(.075, .10, .06), blush, b * .80),
             (tuple(h["ear"]), H * _v(.10, .2, .16), blush, .85), (hz(0, -.3, -.42), H * .09, blush, b * .45),
             (tuple(e0.c + _v(0, -e0.r, 0)), e0.r * _v(1.5, 1.6, 1.3), _shift(blush, .92), .14 + .30 * s["wrinkles"]),
             (tuple(J["elbow"] + _v(0, .02 * T, 0)), .03 * T, blush, .4), (tuple(J["knee"] + _v(0, -.03 * T, 0)), .035 * T, blush, .45)]
    for n, (a, z, _) in hbones.items():
        if n.endswith("3"):
            spots.append((tuple(J["wrist"] + R @ (_v(z) * hl)), .07 * hl, blush, .45))
        elif n.endswith("1"):
            spots.append((tuple(J["wrist"] + R @ (_v(a) * hl + _v(0, 0.03, -0.07) * hl)), .065 * hl, blush, .40))
    col = _paint(g.V, skin, spots)
    lip = (g.data["lip"] * np.clip(1.2 - np.abs(g.data["lipt"] - 0.42) * 1.2, 0, 1))[:, None]
    lip *= float(np.interp(s["age"], [4, 14, 40, 80], [.80, .85, .85, .60]))
    k = float(np.interp(base @ _v(.21, .72, .07), [.06, .45], [0, 1]))   # dark lips are plum, light ones rose
    col = col * (1 - lip) + lip * np.clip(base * (_v(.78, .58, .66) * (1 - k) + _v(.96, .46, .50) * k) + _v(.012, 0, .004), 0, 1)
    nl = g.data.get("nail", np.zeros(len(g.V)))
    col = np.where(nl[:, None] > 0, np.clip(.86 * base + .06 + .06 * blush, 0, 1), col)
    if not beast:
        g.data["wet"] = .5 * nl + np.where(g.data["cave"] > 0, -1, .55 * lip[:, 0] * (1 - np.clip(np.abs(g.data["lipt"]), 0, 1) ** 6)) + .45 * ((g.data["lidside"] != 0) & (g.data["lid"] < .05) & (g.data["lidup"] < 0))
    rim = ((g.data["lidside"] != 0) & (g.data["lid"] < .05) & (g.data["lash"] == 0)).astype(float)[:, None]
    over = smooth(g.data["lidup"], -.05, .30)[:, None]   # the edge of the upper lid belongs to the lashes, the lower one is skin that is a little wet
    col = col * (1 - rim) + rim * (over * (.12 * col + _v(.012, .006, .004)) + (1 - over) * (.52 * col + .44 * blush))
    hair_c = rgb(s["hair_color"], HAIRS)
    if s["hair"] != "none" and not beast:
        hm = scalp_mask(g.V, h, s["hair"]) * (np.abs(h["skull"](g.V)) < 0.03 * H)
        col = col * (1 - .75 * hm[:, None]) + .75 * hm[:, None] * hair_c * .8
    if beast:
        if tail is not None:
            tt = np.concatenate([np.linspace(TP[i], TP[i + 1], 6)[:5] for i in range(8)] + [TP[8:]])
            wt = sum(W[:, ix[n]] for n in nt_)
            g.data["tail"] = np.where(wt > .5, ((g.V[:, None] - tt[None]) ** 2).sum(2).argmin(1) / (len(tt) - 1), 0) if len(g.V) < 80000 else np.zeros(len(g.V))
        col = coat(g, s, J, h, W, names, T, H)
    g.data["Col"] = col
    qh = (g.V - c) / H
    g.data["freckle"] = np.exp(-((qh[:, 2] + .13) / .085) ** 2 - (qh[:, 0] / .30) ** 2)
    thin = np.where(g.data["lidside"] != 0, .30 + .7 * smooth(g.data["lid"], .1, 1), 1.0)
    thin = np.minimum(thin, np.where(g.data["lipt"] != 0, .35 + .65 * smooth(g.data["lipt"], 1.0, 2.0), 1.0))
    # near the openings light must not leak into the hollow behind the skin: it comes back green
    q = (g.V - _v(0, m.axis, m.z)) / H
    thin = np.minimum(thin, 1 - .75 * np.exp(-(q[:, 0] / .24) ** 2 - ((q[:, 2] + (0 if beast else .03)) / (.13 if beast else .18)) ** 2) * (q[:, 1] < 0.1))
    for e in h["eyes"]:
        thin = np.minimum(thin, 1 - .7 * np.exp(-(((g.V - e.c) / (1.8 * e.r)) ** 2).sum(1)))
    g.data["sss"] = thin * (.55 if beast else 1) * np.where(g.data["hand"] != 0, .5, 1) * (nl == 0)   # a nail is an open sheet, light would get lost under it
    # ---- leave out what the clothes cover
    dead = hide
    g.drop_faces(dead[g.Q].all(1))
    td = dead[g.T].all(1) if len(g.T) else np.zeros(0, bool)
    g.T, g.mt = g.T[~td], g.mt[~td]
    _, used = g.compact()
    W, keys = W[used], {k: v[used] for k, v in keys.items()}
    # ---- Blender
    arm = make_rig(name, B, K.coll, [("upper_arm", "forearm", "hand", "ik_hand", "ik_elbow"), ("thigh", "shin", "foot", "ik_foot", "ik_knee")],
                   B.fingers, [(".L", 1), (".R", -1)])
    arm["astrid_head"], arm["astrid_head_z"] = float(H), float(h["c"][2])
    arm["pupil"], arm["catchlight"] = float(s["pupil"]), float(s["catchlight"])
    st = s["style"]
    brow_c = np.clip(hair_c * .75, 0, 1)
    if not beast:   # brows that have the brightness of the skin are not seen, and half of the acting is gone
        light = lambda c_: float(np.dot(c_, (.21, .72, .07)))
        have = light(brow_c) / light(rgb(skin))
        if .42 < have < 1.7:
            brow_c = brow_c * .42 / have
    mats = [skin_material(name + " skin", H, st, freckles=s["freckles"], pores=.35 + .5 * s["wrinkles"]),
            plain_material(name + " mouth", "#571518", .35, sss=.2, size=H), plain_material(name + " teeth", "#F1E8D8", .22, sss=.25, size=H, coat=.4),
            plain_material(name + " tongue", "#C9595A", .38, sss=.5, size=H, bump=.25), eye_material(name + " eye", s["eyes"], arm, slit=s["slit"]),
            cornea_material(name + " cornea", arm), hair_material(name + " brow", tuple(brow_c), mesh=True, size=H), plain_material(name + " lash", "#1A100D", .5)]
    ob = mesh_object(name + ".body", g, mats, K.coll, (1, 1))
    put_weights(ob, W, names)
    add_keys(ob, keys)
    _attach(ob, arm)
    arm["astrid_faces"], arm["astrid_height"] = ob.name, float(T)
    n = R[:, 2]
    if not pawed:
        arm["astrid_palm.L"], arm["astrid_palm.R"] = n.tolist(), (n * mir).tolist()
    _lids_follow(ob, arm)
    if beast:
        if s["fur"] > 0 and not s["naked"]:
            cover = (wearing.hidden(g.V, 0.004, .012)).astype(float) if wearing.cover else None
            pelt(K, ob, g, s, J, h, W, names, B, rng, T, H, cover, (lambda P: wearing.hidden(P, -.003, .06)) if wearing.cover else None)
        if wings:
            fm = plain_material(name + " feather", s["coat"], .55, sheen=.4, attr=True, size=T)
            wearing.objects.append(feathers(K, s, J, T, lambda P: B.weights(P, only={"arm"}), fm))
        if s["horns"]:
            horns(wearing, h, s["horns"], H)
    # ---- hair
    if s["hair"] != "none":
        wearing.hair(g, h, rng, hair_c)
    if s["beard"] != "none":
        beard(K, ob, g, h, s["beard"], hair_c, rng)
    wearing.finish(arm)
    _attach_all(K, arm)
    control_shapes(arm, T)
    arm["astrid_design"] = json.dumps({k: v for k, v in s.items() if isinstance(v, (int, float, str, bool, list, type(None)))})
    bpy.context.view_layer.update()
    return arm


def _attach(ob, arm, first=True):
    ob.parent = arm
    m = ob.modifiers.new("Bones", "ARMATURE")
    m.object = arm
    m.use_deform_preserve_volume = True
    if first:
        ob.modifiers.move(len(ob.modifiers) - 1, 0)
    return ob


def _attach_all(K, arm):
    for o in K.coll.objects:
        if o != arm and o.parent is None:
            o.parent = arm


def to_bone(ob, arm, bone):
    """Hangs an object on a bone without moving it."""
    ob.parent, ob.parent_type, ob.parent_bone = arm, "BONE", bone
    b = arm.data.bones[bone]
    ob.matrix_parent_inverse = (b.matrix_local @ Matrix.Translation((0, b.length, 0))).inverted()


def _lids_follow(ob, arm):
    """The upper lid rides on the eye: looking down lowers it, looking up lifts it."""
    B = ob.data.shape_keys.key_blocks
    for s in (".L", ".R"):
        for key, expr in (("look_down", "max(0,min(1,-p/0.50))*max(0,1-2*b)"), ("look_up", "max(0,min(1,p/0.45))*max(0,1-2*b)")):
            if key + s not in B:
                continue
            d = _drive(B[key + s], "value", expr, b=(ob.data.shape_keys, 'key_blocks["blink%s"].value' % s))
            v = d.variables.new()
            v.name, v.type = "p", "TRANSFORMS"
            t = v.targets[0]
            t.id, t.bone_target, t.transform_type, t.transform_space = arm, "eye" + s, "ROT_X", "LOCAL_SPACE"
            t.rotation_mode = "XYZ"


# ------------------------------------------------------------------ animals and creatures

# skull and cheek: half width, depth, height in head heights. muzzle: length, half width, half height, height on the face, how far it drops.
# ears: kind, length, half width, place out, place up, lean outwards in degrees. tail: length and half thickness in body heights, kind.
BEAST = dict(skull=(.42, .40, .37), cheek=(.22, .24, .22), muzzle=(.20, .13, .11, -.17, .03), snout=(.056, .046, .042), beak=False, ears_=("point", .36, .15, .27, .33, 18),
             horns=0.0, tail=(.45, .05, "sweep"), fur=.075, fluff=1.0, coat="#B9794A", under="#F1E4D0", mask=None, socks=None, inner="#D99C8C", nose_color="#1C1413",
             pattern=None, marks="#3A2A20", tip=None, toes=3, legs=2, wings=False, naked=False, lip="#3A211D",
             quad=dict(leg=.47, long=.62, chest=.150, waist=.120, limb=.036, paw=.046, neck=.085))
SPECIES = {
    "fox": dict(snout=(.056, .048, .043), coat="#D8672A", under="#F6EBDD", socks="#33211B", tip="#F6EBDD", muzzle=(.25, .130, .100, -.19, .045), skull=(.41, .39, .34), cheek=(.23, .22, .17), eyes="amber",
                ears_=("point", .44, .18, .27, .27, 16), tail=(.62, .088, "sweep"), fluff=1.0, mood="sly", quad=dict(leg=.47, long=.62, chest=.142, waist=.112, limb=.031, paw=.043, neck=.092)),
    "cat": dict(coat="#8D8A88", under="#F3EEE7", mouth=.165, muzzle=(.10, .135, .085, -.17, .01), snout=(.046, .034, .030), nose_color="#C97F7B", skull=(.44, .39, .35), cheek=(.23, .21, .17),
                ears_=("point", .37, .18, .28, .29, 14), eyes="green", pattern="stripes", tail=(.70, .036, "up"), pupil=.40, fur=.055, quad=dict(leg=.46, long=.66, chest=.118, waist=.105, limb=.031, paw=.043, neck=.090)),
    "dog": dict(coat="#C99457", under="#F5E8D2", muzzle=(.24, .155, .125, -.18, .03), snout=(.075, .055, .052), ears_=("flop", .42, .15, .34, .27, 20), eyes="brown", tail=(.40, .040, "up"),
                quad=dict(leg=.48, long=.62, chest=.150, waist=.118, limb=.038, paw=.054, neck=.108)),
    "wolf": dict(coat="#6F7680", under="#E4E2DD", marks="#3E434B", muzzle=(.30, .125, .105, -.18, .04), snout=(.058, .046, .042), ears_=("point", .36, .14, .26, .30, 12), eyes="gold", tail=(.55, .075, "low"), fluff=1.6, fur=.09, mood="grumpy",
                 quad=dict(leg=.52, long=.60, chest=.150, waist=.112, limb=.034, paw=.050, neck=.095)),
    "bear": dict(coat="#7A4A2C", under="#C89B6E", muzzle=(.17, .15, .12, -.18, .02), snout=(.072, .05, .046), ears_=("round", .15, .15, .33, .30, 30), eyes="brown", tail=(.07, .045, "stub"), fur=.085, build="round", heads=2.9,
                 quad=dict(leg=.42, long=.66, chest=.205, waist=.200, limb=.060, paw=.070, neck=.125)),
    "rabbit": dict(coat="#D9C7B2", under="#FBF5EC", muzzle=(.07, .115, .085, -.19, .0), snout=(.030, .024, .021), nose_color="#D98C88", ears_=("long", 1.0, .125, .19, .33, 9), eyes="brown", tail=(.07, .055, "stub"), fur=.07, eye_turn=16, teeth=2, tooth_size=1.5,
                   quad=dict(leg=.34, long=.60, chest=.150, waist=.165, limb=.036, paw=.052, neck=.080)),
    "mouse": dict(coat="#A59C95", under="#EFE6DC", muzzle=(.24, .085, .070, -.18, .04), snout=(.036, .032, .030), nose_color="#D98984", ears_=("round", .30, .29, .38, .32, 22), eyes="black", tail=(.80, .012, "thin"), fur=.035, heads=2.6,
                  quad=dict(leg=.30, long=.70, chest=.150, waist=.160, limb=.026, paw=.036, neck=.080)),
    "panda": dict(coat="#F4F0E8", under="#F4F0E8", mask="#211C1C", socks="#211C1C", marks="#211C1C", muzzle=(.15, .15, .11, -.19, .01), snout=(.060, .042, .038), ears_=("round", .15, .15, .34, .31, 30), eyes="brown", tail=(.06, .045, "stub"), fur=.08, build="round", heads=2.8, inner="#2B2525",
                  quad=dict(leg=.42, long=.64, chest=.200, waist=.200, limb=.062, paw=.070, neck=.125)),
    "owl": dict(inner="#8A6242", brow_angle=5, brow_height=-.05, brow_long=.85, coat="#8A6242", under="#EAD9BC", beak=True, wings=True, muzzle=(.12, .085, .075, -.11, .05), snout=None, ears_=("point", .20, .09, .30, .36, 34), eyes="gold", tail=(.12, .05, "fan"), pattern="flecks", eye=.215, eye_x=.205, eye_z=.02, iris=.66, heads=2.3, build="round",
                nose_color="#D99A2B", fur=.09, leg=.20, shoulder=.118, tooth_size=0, mouth=.085, mouth_z=-.155, limb=1.0, neck=-.16),
    "chick": dict(coat="#F3C63B", under="#F9E08A", beak=True, wings=True, muzzle=(.11, .095, .060, -.12, .02), snout=None, ears_=None, eyes="black", tail=(.09, .045, "fan"), heads=2.0, build="round", nose_color="#E8812B", fur=.075, leg=.22, tooth_size=0, neck=-.16,
                  mouth=.10, mouth_z=-.125, limb=.75, height=.5),
    "penguin": dict(coat="#23262E", under="#F6F3EC", beak=True, wings=True, muzzle=(.15, .080, .050, -.10, .02), snout=None, ears_=None, eyes="brown", tail=(.09, .05, "fan"), heads=2.7, build="round", nose_color="#E39A35", fur=.03, leg=.16, tooth_size=0, neck=-.12,
                    mouth=.09, mouth_z=-.105, limb=.75, marks="#F6F3EC", pattern="face", height=.7),
    "monster": dict(coat="#3F8F93", under="#A9DCC5", muzzle=(.05, .19, .13, -.20, .0), snout=(.095, .060, .055), nose_color="#2C5F73", ears_=("flop", .34, .10, .40, .16, 30), horns=.26, eyes="gold", tail=(.40, .050, "thin"), fur=.16, heads=2.35, build="pear", mouth=.21, brow_thick=.036,
                    tooth_size=1.15, tooth_gap=.9, teeth=6, pattern="spots", marks="#256B78", lip="#2C5F73", eye=.17),
    "dragon": dict(coat="#5E9E4A", under="#E9D98E", muzzle=(.30, .150, .115, -.17, .03), snout=None, naked=True, ears_=("point", .28, .11, .40, .12, 62), horns=.24, eyes="gold", tail=(.80, .062, "taper"), slit=.7, pattern="spots", marks="#3F7A3A", fur=0.0, lip="#4C7F3C", inner="#E9B27E",
                   tooth_size=.9, sharp=.8, teeth=10, quad=dict(leg=.46, long=.66, chest=.150, waist=.140, limb=.042, paw=.052, neck=.080)),
}


def beast_head(s, c, H):
    """Head of an animal: like person_head, with a muzzle or beak and ears that have bones."""
    c = _v(c)
    p = lambda x, y, z: c + H * _v(x, y, z)
    b = Blob(sym=True, soft=.02 * H)
    w, d, h = s["skull"]
    b.add(ball(p(0, .04, .10), H * _v(w, d, h) * _v(s["head_wide"], 1, 1)))
    cw, cd, ch = s["cheek"]
    b.add(ball(p(cw * .92, -.09, -.13), H * _v(cw, cd, ch) * s["cheeks"] ** .5), .16 * H)
    ml, mw, mh, mz, drop = s["muzzle"]
    yf = .04 - d * .93
    skull = Blob(sym=True, soft=b.soft)
    skull.ops, skull.lo, skull.hi = list(b.ops), b.lo.copy(), b.hi.copy()
    beak = s["beak"]
    root, tip = p(0, yf + .10, mz + .02), p(0, yf - ml, mz - drop)
    if beak:
        b.add(limb(root, tip, H * mw * 1.15, H * mw * .30, mh / mw, (0, 0, 1)), .030 * H)
        b.add(limb(root - _v(0, 0, .03 * H), tip + H * _v(0, .035, -.022), H * mw * .95, H * mw * .30, .6, (0, 0, 1)), .020 * H)
    else:
        b.add(limb(root, tip, H * mw * 1.22, H * mw, min(mh / mw, .99), (0, 0, 1)), .12 * H)
        b.add(limb(root - _v(0, 0, .05 * H), tip + H * _v(0, .05, -mh * .55), H * mw * 1.0, H * mw * .62, .75, (0, 0, 1)), .05 * H)
        b.add(ball(tip + H * _v(mw * .52, .035, -.012), H * mh * _v(.62, .70, .62)), .05 * H)   # the pads the whiskers sit in
    r = s["eye"] * H
    ex, ez = s["eye_x"] * H, c[2] + s["eye_z"] * H
    front = lambda x, z, f: trace(f, _v(x, c[1] - 1.5 * H, z)[None], _v(0, 1, 0)[None])[0] + c[1] - 1.5 * H
    y = front(ex, ez, b)
    b.cut(ball((ex * 1.02, y - .80 * r, ez + .05 * r), r * _v(1.05, 1, .95)), .7 * r)
    if not beak:   # the bone the brows ride on
        b.add(limb((ex * .35, y - .012 * H, ez + 1.10 * r), (ex * 1.35, y + .05 * H, ez + 1.12 * r), .030 * H, .016 * H), .11 * H)
    eye = _v(ex, y + r * (1 - s["eye_out"]), ez)
    k = dict(turn=s["eye_turn"], A=s["lid_wide"], U=s["lid_up"], L=s["lid_low"], tilt=s["eye_tilt"], almond=s["almond"], lid=s["lid"])
    eyes = [Eye(eye * _v(sd, 1, 1), r, sd, **k) for sd in (1, -1)]
    bare = Blob(sym=True, soft=b.soft)
    bare.ops, bare.lo, bare.hi = list(b.ops), b.lo.copy(), b.hi.copy()
    zm = c[2] + (s["mouth_z"] if beak else mz - drop - mh * .30) * H
    if s["snout"]:
        nw, nd, nh = s["snout"]
        zn = tip[2] + (mh * .62) * H
        nose = _v(0, front(0, zn, b) + nd * .05 * H, zn)
        b.add(ball(nose, H * _v(nw, nd, nh)), .010 * H)
        b.add(ball(nose - H * _v(0, -.006, nh * .75), H * _v(nw * .45, nd * .7, nh * .7)), .02 * H)
        b.cut(ball(nose + H * _v(nw * .52, -nd * .72, -nh * .10), H * nw * _v(.25, .40, .22)), .010 * H)
        nr = nw * H
    else:
        nose, nr = tip + _v(0, 0, mh * .5 * H), mw * .5 * H
        b.cut(ball(p(mw * .42, yf - ml * .55, mz + mh * .72), H * mw * .13), .012 * H)
    f = Blob(sym=True).add(b)
    f.add(ball(eye, r * (1 + s["lid"])), .42 * r)
    # ears: a shape, a hollow and the line their bones follow
    ears = None
    if s["ears_"]:
        kind, L, ew, ox, oz, lean = s["ears_"]
        L, ew, a = L * s["ears"], ew * s["ears"], math.radians(lean)
        up = _v(math.sin(a), .10, math.cos(a))
        o = project(skull, p(ox, .06, oz)[None], 6)[0] - up * .06 * H
        fwd = _unit(_v(.38, -1, .05))
        fwd = _unit(fwd - up * (fwd @ up))
        E, line = Blob(), None
        if kind == "point":
            q = o + up * L * H
            E.add(limb(o, q, H * ew, H * .022, .42, fwd))
            hol = limb(o + up * .05 * H + fwd * .066 * H * ew / .15, q + fwd * .010 * H, H * ew * .78, H * .010, .56, fwd)
            line = [o, q]
        elif kind == "round":
            q = o + up * L * H * .9
            E.add(ball(q, H * _v(ew, ew * .36, L * 1.05), _basis(up, fwd)[:, [0, 2, 1]]))
            hol = ball(q + fwd * ew * .30 * H, H * _v(ew * .72, ew * .30, L * .76), _basis(up, fwd)[:, [0, 2, 1]])
            line = [o, q + up * L * H]
        elif kind == "long":
            m, q = o + up * L * H * .5 + fwd * .02 * H, o + (up - .06 * fwd) * L * H
            E.add(limb(o, m, H * ew * .62, H * ew, .42, fwd)).add(limb(m, q, H * ew, H * ew * .42, .42, fwd), .05 * H)
            hol = Blob().add(limb(o + up * .10 * H + fwd * .06 * H, m + fwd * .035 * H, H * ew * .30, H * ew * .66, .5, fwd)).add(limb(m + fwd * .035 * H, q - up * .06 * H + fwd * .028 * H, H * ew * .66, H * ew * .22, .5, fwd), .04 * H)
            line = [o, m, q]
        else:   # flop: out, over and down
            m = o + H * _v(.17, .00, .035)
            q = m + H * _v(.06, -.035, -L)
            E.add(limb(o - H * _v(.03, 0, .02), m, H * ew * .62, H * ew * .72, .34, _v(.35, -.1, 1))).add(limb(m, (m + q) / 2, H * ew * .74, H * ew * 1.05, .28, (1, -.25, .2)), .05 * H)
            E.add(limb((m + q) / 2, q, H * ew * 1.05, H * ew * .66, .26, (1, -.25, .1)), .05 * H)
            hol, line = None, [o, m, q]
        ears = dict(f=E, hol=hol, line=line, fwd=fwd)
        cut = Blob(sym=True).add(E)
        if hol is not None:
            cut.cut(hol, .014 * H)
        f.add(cut, .045 * H)
    half = min(s["mouth"], 1.0 * mw + .035) * H if not beak else min(s["mouth"], .92 * mw) * H
    m = Mouth(bare, H, zm, half, axis=tip[1] + max(mw * 1.05, ml * .75) * H, smile=s["mouth_smile"] * (1.35 if not beak else .6), upper=.007, lower=.011, thick=.010, bow=.5)
    if not beak:
        # below the lips there must be a chin: go up until the muzzle still stands there
        y = lambda z: front(0, z, bare)
        for _ in range(24):
            if y(m.z + m.half * m.smile * -.35 - .046 * H) - y(m.z) < .055 * H:
                break
            m.z += .005 * H
        # on a thin muzzle the corners stay in front of the step to the cheek, or the lips part there
        u = np.linspace(0, 1.15, 110)
        R = np.array([m.at(u * m.phi, m.line(u) + d * H) for d in (-.02, 0, .02)])
        step = (np.linalg.norm(np.diff(R, axis=1), axis=2) > .018 * H).any(0)
        if step.any():
            i = int(step.argmax() / 1.20)
            m.phi, m.half = m.phi * u[i], float(R[1, i, 0])
    m.room, m.deep = min(.62 * mh, .10) * H, min(.62 * mw, .10) * H
    return dict(skull=skull, f=f, eyes=eyes, mouth=m, nose=nose, nose_r=nr, c=c, H=H, hair_line=s["hair_line"], ear=p(w, .07, -.02), ears=ears, tip=tip, beak=beak)


def quad_body(s, T, H):
    """A body on four legs. Its front legs are the arms: the same bones, the same names."""
    q = s["quad"]
    J, long = {}, q["long"] * T
    zb = q["leg"] * T            # where the legs begin
    ch, wa, li, pw = [q[k] * T for k in ("chest", "waist", "limb", "paw")]
    yh, yc = .46 * long, -.40 * long
    J["hip"] = _v(0, yh, zb + wa * .75)
    J["spine"] = _v(0, yh - .36 * long, zb + wa * .80)
    J["chest"] = _v(0, yh - .62 * long, zb + ch * .72)
    J["neck"] = _v(0, yc - .02 * T, zb + ch * 1.05)
    J["headc"] = _v(0, yc - .20 * T - .06 * H, T - .5 * H)
    J["head"] = J["headc"] + H * _v(0, .16, -.26)
    J["clav"], J["shoulder"] = _v(ch * .30, yc + .05 * T, zb + ch * 1.15), _v(ch * .72, yc - .01 * T, zb + ch * .10)
    J["elbow"] = _v(ch * .78, yc + .065 * T, zb * .56)
    J["wrist"] = _v(ch * .74, yc + .015 * T, min(zb * .20, .155 * T))
    J["paw"] = _v(ch * .76, yc - .055 * T, .022 * T)
    J["arm_dir"] = _unit(J["paw"] - J["wrist"])
    J["thigh"] = _v(wa * .62, yh + .01 * T, zb + wa * .25)
    J["knee"] = _v(wa * .84, yh - .075 * T, zb * .56)
    J["ankle"] = _v(wa * .74, yh + .085 * T, zb * .285)
    J["ball"] = _v(wa * .76, yh + .010 * T, .024 * T)
    J["toe"] = _v(wa * .78, yh - .050 * T, .020 * T)
    t = Blob(sym=True, soft=.012 * T)
    t.add(ball(J["hip"] + _v(0, -.02 * T, -.05 * wa), _v(wa * .92, wa * 1.10, wa * .98)))
    t.add(ball((0, .06 * long, zb + wa * .62), _v(wa * .86, .34 * long, wa * .84)), .10 * T)
    t.add(ball((0, yc + .10 * T, zb + ch * .52), _v(ch * .86, ch * 1.12, ch * 1.02)), .10 * T)
    nk = q["neck"] * T
    t.add(limb(J["neck"] + _v(0, .05 * T, -.03 * T), J["head"] + _v(0, .02 * H, .06 * H), nk * 1.35, nk), .07 * T)
    A = Blob()
    A.add(ball(J["shoulder"] + _v(-.10 * ch, .02 * T, .03 * T), _v(li * 1.35, li * 1.9, ch * .62)))
    A.add(limb(J["shoulder"], J["elbow"], li * 1.45, li * 1.05), .04 * T)
    A.add(limb(J["elbow"], J["wrist"], li * 1.02, li * .82), .02 * T)
    L = Blob()
    L.add(ball(J["thigh"] + _v(.03 * wa, -.02 * T, -.04 * T), _v(li * 1.5, wa * .74, wa * .82)))
    L.add(limb(J["thigh"] + _v(0, -.01 * T, 0), J["knee"], wa * .52, li * 1.30, .75, (1, 0, 0)), .05 * T)
    L.add(limb(J["knee"], J["ankle"], li * 1.25, li * .74), .03 * T)
    for B_, a, o, toe in ((A, J["wrist"], J["paw"], None), (L, J["ankle"], J["ball"], 1)):
        c = o + _v(0, .012 * T, 0)
        B_.add(limb(a, c + _v(0, 0, .012 * T), li * .80, pw * .62), .02 * T)
        B_.add(ball(c + _v(0, -.012 * T, .006 * T), pw * _v(.98, 1.15, .62)), .02 * T)
        for x in (-1, 0, 1):
            B_.add(ball(c + pw * _v(.56 * x, -.92 + .16 * abs(x), -.10), pw * _v(.38, .52, .42)), .008 * T)
    J.update(zs=J["neck"][2], zc=zb, tor=T * .4, rn=nk, la=T, ll=T, girth=1, belly=0, foot_len=.1 * T)
    return t, A, L, J


def quad_bones(J, T, H, eyes):
    B = Bones(T)
    B.add("root", (0, 0, 0), (0, .16 * T, 0), (0, 0, 1), deform=False)
    dn = (0, 0, -1)
    B.add("hips", J["hip"], J["spine"], dn, "root")
    B.add("spine", J["spine"], J["chest"], dn, "hips")
    B.add("chest", J["chest"], J["neck"], dn, "spine")
    B.add("neck", J["neck"], J["head"], (0, -1, 0), "chest")
    B.add("head", J["head"], J["headc"] + H * _v(0, .02, .45), (0, -1, 0), "neck")
    B.add("shoulder", J["clav"], J["shoulder"], (0, -1, 0), "chest", both=True)
    B.add("upper_arm", J["shoulder"], J["elbow"], (0, -1, 0), "shoulder", both=True, connect=True)
    B.add("forearm", J["elbow"], J["wrist"], (0, -1, 0), "upper_arm", both=True, connect=True)
    B.add("hand", J["wrist"], J["paw"], (0, 0, 1), "forearm", both=True)
    B.add("thigh", J["thigh"], J["knee"], (0, 1, 0), "hips", both=True)
    B.add("shin", J["knee"], J["ankle"], (0, 1, 0), "thigh", both=True, connect=True)
    B.add("foot", J["ankle"], J["ball"], (0, 0, 1), "shin", both=True)
    B.add("toe", J["ball"], J["toe"], (0, 0, 1), "foot", both=True, connect=True)
    k = .05 * T
    for ik, mch, a, b in (("ik_hand", "mch_hand", J["wrist"], J["paw"]), ("ik_foot", "mch_foot", J["ankle"], J["ball"])):
        B.add(ik, a, a + _v(0, k, 0), (0, 0, 1), "root", False, both=True)
        B.add(mch, a, b, (0, 0, 1), ik, False, both=True)
    for n, a, m, b in (("ik_elbow", "shoulder", "elbow", "wrist"), ("ik_knee", "thigh", "knee", "ankle")):
        out = J[m] - .5 * (J[a] + J[b])
        q = J[m] + _unit(out * _v(.2, 1, .2)) * .26 * T
        B.add(n, q, q + _v(0, k * .6, 0), (0, 0, 1), "root", False, both=True)
    B.fingers = []
    add_gaze(B, eyes, H, "head")
    r = dict(root="root", hips="hips", spine="spine", chest="chest", neck="neck", head="head", eyes="ctl_eyes")
    for sd in (".L", ".R"):
        r.update({"shoulder" + sd: "shoulder" + sd, "hand" + sd: "ik_hand" + sd, "elbow" + sd: "ik_elbow" + sd, "foot" + sd: "ik_foot" + sd, "knee" + sd: "ik_knee" + sd, "toe" + sd: "toe" + sd})
    B.roles = r
    return B, _basis(J["arm_dir"], (0, 0, -1))


def wing_shape(J, T, la):
    """An arm that is a wing: flat, with a round end. The feathers come later."""
    A, a, b, c = Blob(), J["shoulder"], J["elbow"], J["wrist"]
    d = J["arm_dir"]
    e = c + d * .085 * T
    n = _unit(np.cross(d, (0, 1, 0)))
    r = .046 * T * la
    A.add(limb(a, b, r * .92, r * 1.05, .42, n)).add(limb(b, c, r * 1.05, r * .92, .36, n), .03 * T).add(limb(c, e, r * .92, r * .46, .30, n), .03 * T)
    J["wing_tip"], J["wing_n"] = e, n
    return A


def tail_path(kind, base, L, r, T):
    """Points and radii of a tail that leaves at base."""
    s = np.linspace(0, 1, 9)
    if kind == "sweep":
        y, z, rr = .80 * s + .10 * np.sin(s * 3), -.55 * np.sin(s * math.pi * .62) + .50 * s ** 2.2, np.interp(s, [0, .15, .6, .9, 1], [.34, .5, 1, .62, .12])
    elif kind == "up":
        y, z, rr = .52 * np.sin(s * 1.9), .85 * s ** 1.3 + .08 * np.sin(s * 5), np.interp(s, [0, .9, 1], [.95, .72, .45])
    elif kind == "low":
        y, z, rr = .42 * np.sin(s * 1.7), -.85 * s ** 1.1, np.interp(s, [0, .5, 1], [.42, 1, .14])
    elif kind == "taper":
        y, z, rr = .92 * s, -.45 * np.sin(s * 1.9) + .25 * s ** 3, np.interp(s, [0, .5, 1], [1.0, .50, .08])
    elif kind == "thin":
        y, z, rr = .85 * s, -.48 * np.sin(s * 2.2) + .30 * s ** 2, np.interp(s, [0, 1], [1.15, .55])
    else:   # stub, fan
        y, z, rr = .8 * s, (.35 if kind == "stub" else -.55) * s, np.interp(s, [0, .5, 1], [.8, 1, .75])
    P = base + L * T * np.stack([np.zeros(9), y, z], 1)
    if kind in ("sweep", "low", "taper", "thin"):   # never through the floor
        P[:, 2] = np.maximum(P[:, 2], r * T * rr + .012 * T)
    return P, r * T * rr


def coat(g, s, J, h, W, names, T, H):
    """Colors of an animal: coat, belly, muzzle, socks, mask, ears, tail tip and pattern. Also where the fur is short."""
    V, N, D = g.V, g.normals(), g.data
    ix = {n: i for i, n in enumerate(names)}
    part = lambda *k: sum(W[:, ix[n]] for n in names if n.split(".")[0].rstrip("0123456789") in k) if len(V) else 0
    base = rgb(s["coat"])
    col = np.repeat(base[None], len(V), 0)

    def lay(m, c):
        nonlocal col
        m = np.clip(m, 0, 1)[:, None]
        col = col * (1 - m) + m * (rgb(c) if isinstance(c, str) else c)
    q = (V - h["c"]) / H
    four = s["legs"] == 4
    trunk, head = part("hips", "spine", "chest", "neck"), part("head", "eye")
    no = _Noise(int(s["seed"]) + 5)
    wob = no(V * 9 / T, 2)
    lay(.30 * smooth(wob, -.2, .7), base * .72)
    pat, mk = s["pattern"], rgb(s["marks"])
    if pat == "stripes":
        along = V[:, 1] if four else V[:, 2]
        st = np.sin(along * 62 / T + 1.6 * no(V * 5 / T) + 2.2 * np.abs(V[:, 0]) / T * 6)
        up = smooth(N[:, 2], -.1, .5) if four else smooth(N[:, 1], -.35, .3)
        lay(smooth(st, .25, .6) * (trunk * up + part("upper_arm", "forearm", "thigh", "shin", "tail") * .9) * .85, mk)
        for x in (0, .10, -.10):   # the lines on the forehead
            lay(head * np.exp(-((q[:, 0] - x) / .022) ** 2) * smooth(q[:, 2], .20, .28) * smooth(q[:, 1], .12, -.05) * .85, mk)
        lay(head * smooth(np.sin(q[:, 2] * 34 + 6 * np.abs(q[:, 0])), .35, .7) * smooth(np.abs(q[:, 0]), .30, .38) * smooth(q[:, 1], .25, .05) * .8, mk)
    elif pat == "spots":
        k = no(V * (15 / T), 1) + .4 * no(V * 31 / T)
        lay(smooth(k, .32, .44) * (1 - .55 * head) * smooth(N[:, 1] if not four else N[:, 2], -.5, 0), mk)
    elif pat == "patches":
        lay(smooth(no(V * 5.5 / T, 1), .10, .16), mk)
    elif pat == "flecks":
        k = np.sin(V[:, 2] * 95 / T + 3 * no(V * 12 / T)) * np.cos(np.arctan2(V[:, 0], V[:, 1]) * 17 + 4 * no(V * 7 / T))
        lay(smooth(k, .25, .6) * .8 * (1 - head * .6), mk)
    under = trunk * (smooth(-N[:, 2], .10, .65) if four else smooth(-N[:, 1], .25, .70) * smooth(np.abs(V[:, 0]), .095 * T, .065 * T))
    if four:
        under = np.maximum(under, trunk * smooth(-N[:, 1], .2, .7) * smooth(V[:, 1], J["chest"][1], J["neck"][1]) * .95)
    lay(under, s["under"])
    ey, er = s["eye_z"], s["eye"]
    if not s["beak"]:
        edge = .13 * smooth(np.abs(q[:, 0]), .22, .50) * (s["muzzle"][0] > .2)   # on a fox the white runs down at the sides
        face = head * smooth(q[:, 2] + edge, ey - er * .55 + .02, ey - er * 1.05 - .02) * smooth(q[:, 1], .12, -.06)
        face = np.maximum(face, head * smooth(q[:, 2], ey - .02, ey - .10) * np.exp(-(np.abs(q[:, 0]) / (s["muzzle"][1] * 1.0)) ** 4) * smooth(q[:, 1], -.30, -.42))
        if s["muzzle"][0] > .2:   # on a long nose the coat runs down to its tip, the white stays at the sides
            face *= 1 - np.exp(-(q[:, 0] / (.62 * s["muzzle"][1])) ** 4) * smooth(q[:, 2] - (h["tip"][2] - h["c"][2]) / H, s["muzzle"][2] * .25, s["muzzle"][2] * .75)
        lay(face, s["under"])
    elif pat == "flecks" or pat == "face":   # the face disc of an owl, the cheeks of a penguin
        for e in h["eyes"]:
            r = np.linalg.norm((V - e.c)[:, [0, 2]], axis=1) / e.r
            lay(head * smooth(r, 1.95, 1.65) * smooth(q[:, 1], 0, -.15), s["under"])
    if s["mask"]:
        for e in h["eyes"]:
            d = (V - e.c - _v(e.side * .25 * e.r, 0, -.30 * e.r)) @ _rot((0, math.radians(28 * e.side), 0))
            lay(head * smooth(np.hypot(d[:, 0] / 1.45, d[:, 2] / 1.80) / e.r, 1.08, .92) * smooth(q[:, 1], 0, -.1), s["mask"])
        lay(part("ear"), s["mask"])
    if s["socks"]:
        if s["mask"]:   # a panda: whole legs and a band over the shoulders
            lay(part("upper_arm", "forearm", "hand", "thigh", "shin", "foot", "toe", "shoulder") * 1.3, s["socks"])
        else:
            hi = J["elbow"][2] if four else J["knee"][2]
            lay(part("forearm", "hand", "shin", "foot", "toe", "f_", "thumb_", "f") * (smooth(V[:, 2], hi * .95, hi * .55) if four else smooth(part("hand", "foot", "toe"), .1, .6)), s["socks"])
    fing = D["hand"] != 0 if "hand" in D else np.zeros(len(V), bool)
    if s["socks"] and not four:
        lay(fing.astype(float), s["socks"])
    if h["ears"]:
        e = h["ears"]
        P = V * np.where(V[:, :1] >= 0, _v(1, 1, 1), _v(-1, 1, 1))
        isear = part("ear")
        inn = np.zeros(len(V))
        if e["hol"] is not None:
            inn = smooth(np.abs(e["hol"](P)), .022 * H, .006 * H) * smooth(e["f"](P), .02 * H, 0) * isear
        o, z = e["line"][0], _unit(e["line"][-1] - e["line"][0])
        if s["socks"] and not s["mask"]:
            lay(isear * smooth((P - o) @ z, .55 * s["ears_"][1] * H, .85 * s["ears_"][1] * H) * (1 - inn), s["socks"])
        up = (P - o) @ z / (s["ears_"][1] * s["ears"] * H)
        lay(inn, rgb(s["inner"]) * (.30 + .70 * smooth(up, .15, .75))[:, None])   # dark where it goes into the head
        D["inner"], D["tuft"] = inn, inn * smooth(up, .62, .08) * (s["ears_"][0] in ("point", "long"))
    if s["tip"] and "tail" in D:
        lay(smooth(D["tail"], .66 + .05 * 0, .74), s["tip"])
    for b in h["brows"]:   # brows are fur of another color on the ridge over the eye
        t, dz = b.near(V)
        m = smooth(np.abs(dz) / (s["brow_thick"] * 1.35 * H * (1.05 - .62 * np.clip(t, 0, 1) ** 1.4)), 1.25, .75) * smooth(t, -.12, .02) * smooth(t, 1.10, .90)
        m *= head * (V[:, 0] * b.side > 0) * (q[:, 1] < -.05) * (np.abs(D["lidside"]) * (D["lid"] < .3) == 0)
        lay(m, rgb(s["hair_color"], HAIRS))
        D["mark"] = np.maximum(D.get("mark", 0), m)
    # bare parts: nose, lips, lids, soles, beak
    bare = np.zeros(len(V))
    if s["snout"]:
        n = _v(*s["snout"]) * H
        m = smooth(np.linalg.norm((V - h["nose"]) / (n * _v(1.0, 1.05, 1.02)), axis=1), 1.22, 1.06)
        lay(m, s["nose_color"])
        bare, D["wet"] = np.maximum(bare, m), m
    if s["beak"]:
        m = head * smooth(h["skull"](V), .006 * H, .020 * H) * (q[:, 1] < -.2) * (np.abs(D["lidside"]) == 0) * (np.abs(q[:, 0]) < s["muzzle"][1] * 1.35) * (q[:, 2] < ey - .0) * smooth(np.linalg.norm(V - h["eyes"][0].c, axis=1), h["eyes"][0].r * 1.14, h["eyes"][0].r * 1.2) * smooth(np.linalg.norm(V - h["eyes"][1].c, axis=1), h["eyes"][1].r * 1.14, h["eyes"][1].r * 1.2)
        lay(m, s["nose_color"])
        feet = part("foot", "toe") * smooth(V[:, 2], J["ankle"][2] * 1.5, J["ankle"][2] * 1.2)
        lay(feet, s["nose_color"])
        bare, D["wet"] = np.maximum(np.maximum(bare, m), feet), m * .4
    lip = np.clip(D["lip"] * (np.abs(D["lipt"]) < 1.1), 0, 1)
    if not s["beak"]:
        lay(lip * .9, s["lip"])
        if s["snout"]:   # the line from the nose down to the mouth
            m = head * np.exp(-(q[:, 0] / .013) ** 2) * (V[:, 2] < h["nose"][2]) * (V[:, 2] > h["mouth"].line(0) - .004 * H) * (q[:, 1] < -.3)
            lay(m, s["lip"])
            bare = np.maximum(bare, m)
    rim = ((D["lidside"] != 0) & (D["lid"] < .10)).astype(float)
    lay(rim * .92, _v(.030, .018, .015) if not s["naked"] else base * .4)
    D["bare"] = np.clip(np.maximum.reduce([bare, lip, rim, D["cave"], (D["lidside"] != 0) * smooth(D["lid"], .34, .16)]), 0, 1)
    lay(D["eye"], (1, 1, 1))
    return col


def _cells(S, size, rng, amount=.6):
    """Strands of one small patch lean together: fast, for a hundred thousand of them."""
    R = S[:, 0]
    no = _Noise(int(rng.integers(1e6)))
    k = np.floor((R + size * .8 * np.stack([no(R / size * .7 + i * 7.3) for i in range(3)], 1)) / size).astype(np.int64)
    k -= k.min(0)
    key = (k[:, 0] * 4001 + k[:, 1]) * 4001 + k[:, 2]
    _, first, inv = np.unique(key, return_index=True, return_inverse=True)
    G = S[first][inv]
    c = (amount * smooth(np.linspace(0, 1, S.shape[1]), .1, 1))[None, :, None]
    return S * (1 - c) + (G + (R - G[:, 0])[:, None] * .30) * c, inv


def pelt(K, ob, g, s, J, h, W, names, B, rng, T, H, cover=None, under=None):
    """Fur or down over the whole animal, every hair tied to the skin under it."""
    V, D = g.V, g.data
    ix = {n: i for i, n in enumerate(names)}
    four = s["legs"] == 4
    F = np.zeros((len(names), 3))
    for n, i in ix.items():
        b = B.b[n]
        d = _unit(b["b"] - b["a"])
        F[i] = d
        if n in ("hips", "spine", "chest", "neck"):
            F[i] = (0, 1, -.35) if four else (0, .12, -1)
        if n == "neck" and four:
            F[i] = (0, .65, -.8)
        if n == "head" or n.startswith("eye"):
            F[i] = 0
    flow = W @ F
    head = W[:, ix["head"]]
    q = (V - h["c"]) / H
    out = V - (h["tip"] + _v(0, .02 * H, .02 * H))
    dn = np.linalg.norm(out, axis=1) / H
    flow += head[:, None] * (_unit(out) + _v(0, .15, -.18))
    # how long
    f = s["fur"] * H
    az = np.degrees(np.arctan2(np.abs(q[:, 0]), -q[:, 1]))
    fl = s["fluff"]
    Lh = .30 + .70 * smooth(dn, .18, .75)
    Lh += 1.25 * fl * np.exp(-((az - 82) / 26) ** 2 - ((q[:, 2] + .17) / .13) ** 2)
    part = lambda *k: sum(W[:, ix[n]] for n in names if n.split(".")[0].rstrip("0123456789") in k)
    tail, ear = part("tail"), part("ear")
    L = head * Lh + (1 - head) * 1.0
    legs = part("forearm", "hand", "shin", "foot", "toe")
    L *= 1 - .52 * np.clip(legs, 0, 1)
    L *= 1 + (.9 * fl * tail if s["tail"][2] in ("sweep", "low") else -.45 * tail * (s["tail"][2] == "thin"))
    L = L * (1 - .55 * ear)
    if s["wings"]:
        L = L * (1 - .62 * np.clip(part("upper_arm", "forearm", "hand"), 0, 1))
    N = g.normals()
    chest = np.exp(-(np.linalg.norm((V - (J["neck"] + _v(0, -.05 * T, -.05 * T))) / (T * _v(.10, .10, .13)), axis=1)) ** 2)
    L *= 1 + .9 * fl * chest * (1 - head)
    if "inner" in D:
        L *= 1 - .55 * D["inner"] + 1.9 * D["tuft"]
    L *= 1 + .5 * D["mark"]
    if "hand" in D:
        L *= np.where(D["hand"] != 0, .30, 1)
    no = _Noise(int(s["seed"]) + 9)
    L = f * L * (1 + .22 * no(V * 26 / T))
    ok = (1 - smooth(D["bare"], .1, .6)) * (D["eye"] == 0) * (D["cave"] == 0) * (D["teeth"] == 0) * (D["tongue"] == 0) * (D["lash"] == 0)
    for e in h["eyes"]:   # short around the eyes and combed away from them, or they drown
        x = V - e.c
        n = np.linalg.norm(x, axis=1)
        L *= .30 + .70 * smooth(n, 1.15 * e.r, 2.1 * e.r)
        flow += (head * 1.6 * smooth(n, 1.9 * e.r, 1.2 * e.r))[:, None] * x / n[:, None]
    for b in h["brows"]:   # the brow sweeps up and outwards
        flow += (D["mark"] * (V[:, 0] * b.side > 0))[:, None] * _v(1.5 * b.side, 0, .9)
    lp = np.exp(-(np.abs((V[:, 2] - h["mouth"].z) / (.06 * H))) ** 2) * (q[:, 1] < -.2) * head
    L *= 1 - .45 * lp
    sole = smooth(-N[:, 2], .75, .95) * (V[:, 2] < .012 * T)
    ok = ok * (1 - sole)
    if cover is not None:
        ok = ok * (1 - cover)
    n = int(np.clip(70000 * s["hair_amount"] * (1.25 if not four else 1), 5000, 400000))
    P, Nn, face, ab, w, Q = scatter(g, n, rng, ok * (.6 + .8 * head + .3 * tail) * (1 + 1.0 * np.clip(.045 * H / np.maximum(L, .02 * H), 0, 2)))
    get = lambda A: (A[Q] * (w if A.ndim == 1 else w[..., None])).sum(1)
    good = get(ok) > .55
    P, Nn, face, ab, w, Q = P[good], Nn[good], face[good], ab[good], w[good], Q[good]
    n = len(P)
    Dr = _unit(get(flow) + .20 * np.stack([no(P * 11 / T + i * 5.1) for i in range(3)], 1) + 1e-6)
    ln = get(L) * (.62 + .60 * rng.random(n))
    S = strands(P, Nn, Dr, ln, 6, .36, .78)
    if under is not None:   # a hair that would run into the clothes ends at their edge, or it comes out again further down
        hit = under(S.reshape(-1, 3)).reshape(n, 6)
        k = np.where(hit.any(1), np.maximum(hit.argmax(1) - 1, .4) / 5, 1.0)
        S = S[:, :1] + (S - S[:, :1]) * k[:, None, None]
    S, cell = _cells(S, max(.030 * H, .22 * f), rng, .62)
    tone = 1 + .20 * no(cell[:, None] * _v(1.7, 3.1, 5.3)) + .10 * rng.normal(size=n)
    col = get(D["Col"])
    if "tuft" in D:
        tf = (get(D["tuft"]) > rng.random(n))[:, None] * .9
        col = col * (1 - tf) + tf * rgb(s["under"])
    col = np.clip(col * tone[:, None], 0, 1)
    mat = hair_material(K.name + " fur", s["coat"], .16, .42)
    uv, rad = add_face_uv(ob, g), np.full(n, .0030 * H)
    if s["species"] in ("cat", "fox", "mouse", "rabbit"):   # whiskers: a few hairs beside the nose grow long
        for sd in (1, -1):
            for i in range(7):
                p = h["tip"] + H * _v(sd * s["muzzle"][1] * (.80 + .12 * (i % 2)), .03 + .022 * (i % 4), .004 - .024 * (i // 3))
                k = int(np.linalg.norm(P - p, axis=1).argmin())
                d, t = _unit(_v(sd, -.12 + .10 * (i % 4), .20 - .17 * (i // 3))), np.linspace(0, 1, 6)[:, None]
                S[k] = P[k] + H * (.30 + .05 * (i % 3)) * (d * t + _v(0, .12, -.16) * t * t)
                col[k], rad[k] = (.85, .82, .78), .0032 * H
    return hair_object(K.name + ".fur", S, rad, col, mat, K.coll, ob, uv(face, ab), .22)


def feathers(K, s, J, T, W_of, mat):
    """Long feathers along the wings and the tail: thin curved blades, each on its bone."""
    out, rows, names = Geo(), [], None
    c0 = rgb(s["coat"])

    def blade(a, d, n, L, wd, c):
        d = _unit(d)
        n = _unit(n - d * (n @ d))
        x = np.cross(d, n)
        t = np.linspace(0, 1, 9)
        wv = wd * np.sin(np.pi * np.clip(t * .88 + .07, 0, 1)) ** .55 * (1 - .15 * t)
        mid = a + np.outer(t * L, d) - np.outer(.12 * L * t ** 2, n)
        V = np.concatenate([mid - x * wv[:, None], mid + n * (.10 * wd * (1 - t))[:, None], mid + x * wv[:, None]])
        i = np.arange(8)
        g = Geo(V, np.concatenate([np.stack([i, i + 9, i + 10, i + 1], 1), np.stack([i + 9, i + 18, i + 19, i + 10], 1)]))
        g.data["Col"] = np.tile(np.clip(c[None] * (1.12 - .5 * t[:, None] ** 2), 0, 1), (3, 1))
        return g
    a, b, c, e, nrm = J["shoulder"], J["elbow"], J["wrist"], J["wing_tip"], J["wing_n"]
    P = np.array([a, b, c, e])
    m_ = _v(-1, 1, 1)
    for row, (cnt, L, wd, back, lift) in enumerate(((14, .200, .026, 0, .004), (13, .125, .024, .010, .014), (11, .070, .020, .012, .022))):
        for i in range(cnt):
            u = (i + .5) / cnt
            k = u * 3
            j = min(int(k), 2)
            p = P[j] * (1 - k + j) + P[j + 1] * (k - j)
            d = _unit(P[j + 1] - P[j]) * (.35 + 1.0 * u ** 2) + _v(0, .95, -.35) * (1.05 - .75 * u ** 2)
            g = blade(p + nrm * (lift + .0012 * (i % 2)) * T + _unit(d) * back * T, d, nrm, L * T * (.75 + .5 * u) * s["limb"] ** .5, wd * T, c0 * (.62, .85, 1.1)[row])
            for sd in (_v(1, 1, 1), m_):
                q = Geo(g.V * sd, g.Q if sd[0] > 0 else g.Q[:, ::-1])
                q.data["Col"] = g.data["Col"]
                w, names = W_of(np.repeat((p * sd)[None], len(q.V), 0))
                rows.append(w)
                out.join(q)
    if s["tail"][2] == "fan" and "tail_root" in J:
        for i in range(7):
            x = (i - 3) / 3
            g = blade(J["tail_root"] + _v(.022 * x * T, 0, .004 * T * (1 - abs(x))), _v(.42 * x, .75, -.62), _v(.15 * x, .6, .8), .16 * T, .022 * T, c0 * (.7 + .1 * (i % 2)))
            w = np.zeros((len(g.V), len(names)))
            w[:, names.index("tail1")] = 1
            rows.append(w)
            out.join(g)
    ob = mesh_object(K.name + ".feathers", out, [mat], K.coll, (1, 1))
    put_weights(ob, np.concatenate(rows), names)
    return ob


def animal(name="Animal", species="fox", seed=None, coll=None, **say):
    """An animal on four legs (fox cat dog wolf bear rabbit mouse panda dragon). coat, under (belly color), height, mood, pattern, hat, glasses ... as for person()."""
    return person(name, seed, coll, species=species, legs=4, **say)


def creature(name="Creature", species="monster", seed=None, coll=None, **say):
    """An animal or a monster that stands on two legs and has hands or wings. It can wear what people wear: top="vest", shoes="boots"."""
    return person(name, seed, coll, species=species, legs=2, **say)


def horns(w, h, L, H):
    """Two horns that curve outwards, with rings."""
    m = w.mat(plain_material(w.K.name + " horn", "#E8D7B4", .42, coat=.25, bump=.2, size=H))
    o = project(h["skull"], (h["c"] + H * _v(.21, .02, .42))[None], 6)[0]
    t = np.linspace(0, 1, 22)
    P = o + H * L * np.stack([.75 * np.sin(t * 1.9) * t ** .4, .10 * t, -.12 + 1.25 * t ** 1.25], 1)
    r = H * L * .30 * (1 - .93 * t ** 1.25) * (1 + .055 * np.cos(t * 62) * (t < .8))
    for sd in (1, -1):
        w.part(tube(P * _v(sd, 1, 1), r, 14, mat=m), bone="head")


# ------------------------------------------------------------------ hair that hangs, beards

def _edges_to_hair(ob, mat):
    """Hair curves read from the bent edges of another object: only a real hair object is drawn as hair."""
    t = bpy.data.node_groups.new("hair from " + ob.name, "GeometryNodeTree")
    t.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    t.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    a, b, r, k, c, w = [t.nodes.new(x) for x in ("GeometryNodeObjectInfo", "GeometryNodeMeshToCurve", "GeometryNodeSetCurveRadius",
                                                 "GeometryNodeSetMaterial", "NodeGroupOutput", "GeometryNodeInputNamedAttribute")]
    a.transform_space = "RELATIVE"
    a.inputs["Object"].default_value = ob
    w.data_type = "FLOAT"
    w.inputs["Name"].default_value = "width"
    t.links.new(a.outputs["Geometry"], b.inputs[0])
    t.links.new(b.outputs[0], r.inputs[0])
    t.links.new(w.outputs[0], r.inputs["Radius"])
    t.links.new(r.outputs[0], k.inputs[0])
    k.inputs["Material"].default_value = mat
    t.links.new(k.outputs[0], c.inputs[0])
    return t


def hanging_hair(name, S, radius, color, mat, coll, W, names, taper=0.35):
    """Strands that bend with bones: edges with weights, turned into hair after the armature. W per point of S."""
    m, k = S.shape[:2]
    me = bpy.data.meshes.new(name)
    me.vertices.add(m * k)
    me.vertices.foreach_set("co", S.astype(np.float32).ravel())
    i = (np.arange(m)[:, None] * k + np.arange(k - 1)[None]).ravel()
    me.edges.add(len(i))
    me.edges.foreach_set("vertices", np.stack([i, i + 1], 1).astype(np.int32).ravel())
    t = np.linspace(0, 1, k)
    w = me.attributes.new("width", "FLOAT", "POINT")
    w.data.foreach_set("value", (np.broadcast_to(np.asarray(radius, float).reshape(-1, 1), (m, 1)) * (1 - (1 - taper) * t ** 2.5)).astype(np.float32).ravel())
    c = me.attributes.new("Col", "FLOAT_COLOR", "POINT")
    c.data.foreach_set("color", np.concatenate([np.repeat(np.broadcast_to(color, (m, 3)), k, 0), np.ones((m * k, 1))], 1).astype(np.float32).ravel())
    me.materials.append(mat)
    me.update()
    ob = _link(bpy.data.objects.new(name, me), coll)
    put_weights(ob, W, names)
    ob.hide_render = True
    ob.display_type = "WIRE"
    cu = bpy.data.hair_curves.new(name + " hair")
    cu.materials.append(mat)
    hair = _link(bpy.data.objects.new(name + " hair", cu), coll)
    hair.modifiers.new("Hair", "NODES").node_group = _edges_to_hair(ob, mat)
    hair.hide_select = True
    hair.parent = ob
    return ob


def beard(K, ob, g, h, kind, color, rng):
    """beard, goatee, mustache, stubble: hair that rides on the talking face."""
    H, c, m = h["H"], h["c"], h["mouth"]
    q = (g.V - c) / H
    u, z = m.where(g.V)
    v = (z - m.line(u)) / H
    au = np.abs(u)
    skin = (g.data["cave"] == 0) & (g.data["eye"] == 0) & (g.data["brow"] == 0) & (g.data["lash"] == 0) & (g.data["teeth"] == 0) & (g.data["tongue"] == 0)
    lips = (g.data["lip"] > 0) | ((g.data["lipt"] != 0) & (g.data["lipt"] < 1.25))
    nz = (h["nose"][2] - m.z) / H
    must = smooth(v, 0.018, 0.030) * smooth(v, nz * 1.0, nz * 0.72) * smooth(au, 1.65, 1.35) * (q[:, 1] < -0.1)
    az = np.degrees(np.arctan2(np.abs(q[:, 0]), -q[:, 1]))
    line = np.interp(az, [0, 30, 48, 75, 88], [-.035, -.035, .02, .10, .28])
    full = smooth(v - line, 0.0, -0.03) * smooth(az, 100, 90) * smooth(q[:, 2], -.62, -.52)
    chin = smooth(au, 1.25, 0.95) * smooth(v, -.030, -.05) * (q[:, 1] < -.05) * smooth(q[:, 2], -.62, -.52)
    mask = {"mustache": must, "beard": np.maximum(full, must), "goatee": np.maximum(chin, must), "stubble": np.maximum(full, must)}[kind]
    mask = mask * skin * ~lips
    n = {"mustache": 2600, "beard": 12000, "goatee": 5000, "stubble": 6000}[kind]
    P, N, face, ab, w, Q = scatter(g, n, rng, mask)
    to_uv = add_face_uv(ob, g)
    q = (P - c) / H
    onlip = (must[Q] * w).sum(1) > 0.5
    L = {"mustache": .13, "beard": .20, "goatee": .17, "stubble": .012}[kind] * H * (0.75 + 0.5 * rng.random(n))
    L = np.where(onlip, np.where(kind == "stubble", .010, .115) * H * (0.8 + 0.4 * rng.random(n)), L)
    if kind == "beard":
        L *= 0.35 + 0.65 * smooth(q[:, 2], -.12, -.38)
    sd = np.sign(q[:, 0])[:, None]
    D = np.where(onlip[:, None], sd * _v(1, 0, 0) * (0.45 + 2.2 * np.abs(q[:, :1])) + _v(0, -.25, -.55), sd * _v(.05, 0, 0) + _v(0, -.10, -1.0))
    S = strands(P, N, _unit(D), L, 9, 0.55 if kind != "stubble" else 1.0, 0.75)
    if kind != "stubble":
        S, _ = clump(S, rng, 150 if kind != "mustache" else 46, 0.78, 0.25, 0.1)
    col = np.clip(color * (0.8 + 0.4 * rng.random((n, 1))), 0, 1)
    mat = hair_material(K.name + " beard", color, .2)
    hair_object(K.name + ".beard", S, (0.0030 if kind != "stubble" else .0016) * H, col, mat, K.coll, ob, to_uv(face, ab), 0.4)


def strands(P, N, D, L, k=7, lift=0.5, bend=0.8):
    """Short hair: leaves the skin along N, then lies down along D."""
    t = np.linspace(0, 1, k)
    D = _unit(D - (D * N).sum(1, keepdims=True) * N * 0.6)
    a = _unit(N * lift + D * (1 - lift) + 1e-6)
    S = np.empty((len(P), k, 3))
    S[:, 0] = P - N * 0.02 * np.reshape(L, (-1, 1))
    dt = np.reshape(L, (-1, 1)) / (k - 1)
    for i in range(1, k):
        w = bend * smooth(t[i], 0, 0.9)
        S[:, i] = S[:, i - 1] + dt * _unit(a * (1 - w) + D * w + N * 0.10 * (1 - w))
    return S


# ------------------------------------------------------------------ the wardrobe

TOPS = {  # ease (room between skin and cloth) in body heights, sleeve 0..1, hem in trunk lengths above the crotch
    "tee": dict(ease=.0065, sleeve=.40, hem=.02, kind="cotton", amp=.0038), "shirt": dict(ease=.0075, sleeve=1, hem=.00, kind="cotton", amp=.0046, collar=1, buttons=5),
    "sweater": dict(ease=.0120, sleeve=1, hem=.10, kind="knit", amp=.0062, ribs=1), "hoodie": dict(ease=.0130, sleeve=1, hem=.08, kind="cotton", amp=.0066, ribs=1, hood=1),
    "coat": dict(ease=.0165, sleeve=1, hem=-.62, kind="wool", amp=.0055, collar=1.7, buttons=4), "raincoat": dict(ease=.0170, sleeve=1, hem=-.50, kind="rain", amp=.0075, hood=1, collar=1.35, buttons=4, flare=.045),
    "vest": dict(ease=.0135, sleeve=0, hem=.10, kind="knit", amp=.0045, ribs=1), "dress": dict(ease=.0070, sleeve=.30, hem=-.72, kind="cotton", amp=.0040, flare=.055),
    "tank": dict(ease=.0055, sleeve=0, hem=.02, kind="cotton", amp=.0032)}


class Wardrobe:
    def __init__(w, K, s, T, H, J, B, trunk, A, L, h, seed):
        w.K, w.s, w.T, w.H, w.J, w.B, w.trunk, w.A, w.L, w.h, w.seed = K, s, T, H, J, B, trunk, A, L, h, seed
        w.cover, w.objects, w.trim, w.mats = [], [], [], []
        w.rigid, w.tails, w.cap, w.base = [], [], None, 0

    # ---- helpers
    def swell(w, shape, e):
        return Shape(lambda P: shape(P) - e, shape.lo - e, shape.hi + e)

    def mat(w, m):
        w.mats.append(m)
        return len(w.mats) - 1

    def part(w, g, kinds=None, bone=None):
        """A closed little piece (button, sole, cuff): weights from the body, or stiff on one bone."""
        g.data = {}
        if bone is None and w.hidden(g.V, 0.012, 0.016, w.base).mean() > 0.6:
            return
        w.trim.append((g, kinds, bone))

    def skin(w, P, kinds, tau=1.0, net=None, rounds=4):
        return w.B.weights(P, tau, only=kinds, smooth_net=net, rounds=rounds)

    def shell(w, name, f, cuts, mat, thick, amp=0, bones=(), kinds=("trunk", "arm", "leg"), step=None, hide=0.3, bands=(), line=None, still=None, skirt=None, shape=None, sub=(1, 1)):
        T = w.T
        g = cloth(f, cuts, step or T / 135)
        g.data = {}
        if shape:
            g.V = shape(g.V)
        if amp:
            folds(g, bones, amp * T, .050 * T, w.seed, still(g.V) if still else None)
        N, first = g.normals(), len(w.trim)
        for l in open_edges(g):
            mid = g.V[l].mean(0)
            if np.linalg.norm(np.diff(g.V[l], axis=0), axis=1).sum() < 0.09 * T:
                continue
            i = min(range(len(cuts)), key=lambda i: abs((mid - cuts[i].p) @ cuts[i].n) + 0.3 * np.linalg.norm(mid - cuts[i].p))
            if i < len(bands) and bands[i]:
                b = dict(bands[i])
                back = b.pop("back", 0.0) * T
                P, A = g.V[l], np.broadcast_to(cuts[i].n, (len(l), 3))
                if b.pop("lay", False):   # flat on the cloth around the opening
                    tn = _unit(np.roll(P, -1, 0) - np.roll(P, 1, 0))
                    A = _unit(np.cross(tn, N[l]))
                    A = A if cuts[i](P - A * .01 * T).mean() < cuts[i](P + A * .01 * T).mean() else -A
                P = P - A * back
                w.part(band(P, A, N[l], b["width"] * T, b["thick"] * T, b.get("ribs", 0), b.get("mat", mat), b.get("roll", 0)), kinds)
        g.data = {"line": line(g.V) if line else g.V[:, 2]}
        dead = w.hidden(g.V, 0.022)
        if dead.any():
            g.drop_faces(dead[g.Q].all(1))
            g.compact()
        net = Spread(len(g.V), g.edges())
        W, names = w.skin(g.V, kinds, 1.0, net)
        if skirt is not None:   # below the hips cloth belongs a little to both legs
            W2, _ = w.skin(g.V, kinds, 7.0, net, 10)
            k = smooth(g.V[:, 2], skirt + 0.02 * T, skirt - 0.06 * T)[:, None]
            W = W * (1 - k) + W2 * k
        w.now = g.V, W, names
        w.ride(first)
        ob = mesh_object(w.K.name + "." + name, g, [w.mats[mat]], w.K.coll, sub)
        put_weights(ob, W, names)
        so = ob.modifiers.new("Thickness", "SOLIDIFY")
        so.thickness, so.offset, so.use_rim = thick * T, -1, True
        ob.modifiers.move(len(ob.modifiers) - 1, 0)
        w.objects.append(ob)
        w.cover.append((f, cuts, hide))
        return g

    def ride(w, first):
        """Hems, cuffs, buttons and strings from the first on move exactly with the cloth they sit on, a button as one stiff piece."""
        V, W, names = w.now
        for i in range(first, len(w.trim)):
            q = w.trim[i][0]
            near = np.concatenate([((p[:, None] - V[None]) ** 2).sum(2).argmin(1) for p in np.array_split(q.V, max(1, len(q.V) // 256))])
            X = W[near]
            if np.ptp(q.V, axis=0).max() < .03 * w.T:
                X = np.broadcast_to(X.mean(0), X.shape)
            w.trim[i] = (q, {n: X[:, j] for j, n in enumerate(names)}, None)

    def hidden(w, P, margin=0.022, near=0.0035, layers=None):
        """Points that lie under a layer that was put on before."""
        out = np.zeros(len(P), bool)
        for f, cuts, e in w.cover[:layers]:
            c = np.max([k(P) for k in cuts], 0) if cuts else np.full(len(P), -1.0)
            out |= (f(P) < (near - 0.0045 * e) * w.T) & (c < -margin * w.T)
        return out

    # ---- clothes
    def dress(w):
        s, T = w.s, w.T
        top, bottom, shoe, accent = s["colors"][:4]
        # from the outside in: what an outer layer hides is left out of the inner one
        if s["top"] == "vest":
            w.top("vest", top, accent, 1)
            w.top("shirt", accent, top, 0)
        elif s["top"] != "none":
            w.top(s["top"], top, accent, 0)
        if s["shoes"] == "boots":
            w.shoes(s["shoes"], shoe)
        if s["bottom"] != "none" and s["top"] != "dress":
            w.bottoms(s["bottom"], bottom, accent)
        if s["shoes"] not in ("bare", "boots"):
            w.shoes(s["shoes"], shoe)
        if s["glasses"] != "none":
            w.glasses(s["glasses"])
        if s["scarf"]:
            w.scarf(accent if s["scarf"] is True else s["scarf"])
        if s["hat"] != "none":
            w.hat(s["hat"], accent, top)
        if s["hair"] in ("pigtails", "ponytail", "long"):
            w.tail_bones(s["hair"])

    def top(w, kind, color, second, layer):
        w.base = len(w.cover)
        s, T, J = w.s, w.T, w.J
        k = TOPS[kind]
        if kind not in TOPS:
            raise ValueError("top: %r. There are: %s" % (kind, ", ".join(TOPS)))
        e = k["ease"] * T * (1 + 0.2 * layer)
        f = Blob(sym=True).add(w.swell(w.trunk, e))
        if s["bottom"] != "none" and k["hem"] >= 0:
            f.add(w.swell(w.trousers()[0], 0.0085 * T + 0.3 * e), 0.02 * T)
        la, a, b, c = J["la"], J["shoulder"], J["elbow"], J["wrist"]
        sl = k["sleeve"]
        r = (0.0290 * la + 1.3 * e, 0.0230 * la + 1.35 * e, 0.0165 * la + (1.15 if k.get("ribs") else 1.7) * e)
        if sl > 0:
            f.add(limb(a, b, r[0], r[1]), 0.035 * T)
            f.add(limb(b, c, r[1], r[2]), 0.012 * T)
        zh = J["zc"] + k["hem"] * (J["tor"] if k["hem"] > 0 else 0.42 * T)
        flare = k.get("flare", 0.022) * T
        long = k["hem"] < 0
        if long:
            zt = J["zc"] + 0.36 * J["tor"]
            ra = 0.078 * T * J["girth"] * w.s["hips"] + e
            f.add(limb((0, 0.004 * T, zt), (0, 0.004 * T, zh - 0.06 * T), ra, ra + flare + 0.35 * (zt - zh) * 0.32, 0.82, (0, 1, 0)), 0.06 * T)
        wx = J["wrist"][0]
        mir = _v(-1, 1, 1)
        up = J["head"] + _v(0, 0.02 * w.H, 0.05 * w.H)
        throat = Blob(sym=True).add(limb(J["neck"] - _v(0, 0, 0.034 * T), up, J["rn"] * 1.20, J["rn"] * 1.12)).add(limb(up, up + _v(0, 0, .3 * w.H), J["rn"] * 1.12, J["rn"] * 1.3))
        if kind in ("tee", "tank", "dress"):
            throat.add(ball((0, J["neck"][1] - .030 * T, J["zs"] + .004 * T), .026 * T), .02 * T)
        if kind == "vest":
            throat.add(limb((0, -.10 * T, J["zs"] - 0.115 * T), (0, -.10 * T, J["zs"]), .001 * T, .034 * T, 5.0, (0, 1, 0)), .012 * T)
        cuts = [Hole(throat, e + .0135 * T, (0, J["neck"][1], J["zs"]), (0, -.3, 1))]   # less, and the cloth climbs up the neck
        cuts.append(Cut((0, 0, zh), (0, 0, -1), lambda P: (np.abs(P[:, 0]) < (0.62 if long else 0.70) * wx + 0.04 * T * long) & (P[:, 2] < J["zc"] + 0.3 * J["tor"])))
        if sl > 0:
            q = c - J["arm_dir"] * 0.020 * T if sl >= 1 else a + (b - a) * (sl / 0.52)
            d = J["arm_dir"] if sl >= 0.6 else _unit(b - a)
            for m in (_v(1, 1, 1), mir):
                near = lambda P, a=a * m, b=b * m, c=(c + J["arm_dir"] * .05 * T) * m: np.minimum(limb(a, b, 1e-4, 1e-4)(P), limb(b, c, 1e-4, 1e-4)(P)) < 2.0 * r[0]
                cuts.append(Cut(q * m, d * m, near))
        else:
            d = _unit(b - a)
            R = Blob().add(limb(J["shoulder"] + _v(.010 * T, 0, 0), b, 0.0300 * la, 0.027 * la))
            for m in (_v(1, 1, 1), mir):
                cuts.append(Hole(Shape(lambda P, m=m: R(P * m), R.lo, R.hi), 0.008 * T, J["shoulder"] * m, d * m))
        pat = s["pattern"] if layer or kind != "vest" else None
        m0 = w.mat(cloth_material("%s %s" % (w.K.name, kind), color, k["kind"], second, pat, T, 0.045 * T))
        dark = _shift(color, 0.82)
        m1 = w.mat(cloth_material("%s %s edge" % (w.K.name, kind), dark, k["kind"] if k["kind"] != "knit" else "cotton", size=T))
        bones = [(_v(0, 0, J["zs"]), _v(0, 0, J["zc"] + .2 * J["tor"]), .085 * T, .15, .80, .55, .35) if long else (_v(0, 0, J["zs"]), _v(0, 0, zh), .085 * T, .15, .75, 1.1, .6)]
        if sl >= 1:
            bones = [(a * m, b * m, r[0], .25, .50, 1.0, .8) for m in (1, mir)] + [(b * m, c * m, r[1], 1.0, .60, 1.1, 1) for m in (1, mir)] + bones
        elif sl > 0:
            bones = [(a * m, b * m, r[0], .4, .7, .6, .5) for m in (1, mir)] + bones
        rib = dict(width=.030, thick=.0052, ribs=26, mat=m1, back=.002)
        thin = dict(width=.0085, thick=.0026, mat=m1 if kind in ("tee", "tank", "dress") else m0, back=.004)
        if k.get("ribs"):
            bands = [dict(width=.020, thick=.0060, ribs=40, mat=m1, back=.002, roll=-.10), dict(rib, ribs=62, width=.034)] + [rib, rib] * (sl > 0) + [dict(rib, width=.014, ribs=34, back=.010, lay=True)] * 2 * (sl == 0)
            if kind == "vest":
                bands[0] = dict(rib, width=.016, ribs=60, back=.012, lay=True)
        else:
            bands = [dict(thin, lay=True, back=.006), thin, thin, thin]
        if kind in ("coat", "raincoat"):   # the cuff is turned up, the hem is heavy
            bands = [None, dict(thin, width=.012, thick=.0036, back=.008)] + [dict(width=.030, thick=.0046, mat=m0, back=.030, roll=.10)] * 2
        if k.get("collar"):
            bands[0] = None
        ph = np.random.default_rng(w.seed + 11).uniform(0, TAU, 3)
        def shape(P):
            """Cloth that hangs from the hips falls into folds, each one of another width, and it is taken in a little at the waist."""
            t = smooth(P[:, 2], J["zc"] + 0.30 * J["tor"], zh) ** 1.3
            an = np.arctan2(P[:, 0], -P[:, 1])
            on = np.abs(P[:, 0]) < (0.62 * wx + 0.04 * T)
            q = np.cos(9 * an + .6 * np.sin(2 * an)) if kind == "dress" else .55 * np.cos(4 * an + ph[0] + .7 * np.sin(an)) + .42 * np.cos(7 * an + ph[1]) + .22 * np.cos(11 * an + ph[2])
            q = (q - .35 * q * q) * (1 - .8 * np.exp(-(P[:, 0] / (.05 * T)) ** 2) * (P[:, 1] < 0) * (kind != "dress"))
            m = 1 + ((.10 if kind == "dress" else .105) * q * t - .055 * np.exp(-((P[:, 2] - J["zc"] - .42 * J["tor"]) / (.05 * T)) ** 2)) * on
            return P * np.stack([m, m, np.ones(len(P))], 1)
        line = lambda P: P[:, 2]
        g = w.shell(kind, f, cuts, m0, .0032 if k["kind"] != "cotton" else .0024, k["amp"], bones, kinds=("trunk", "arm", "leg") if long else ("trunk", "arm"),
                    bands=bands, line=line, skirt=J["zc"] + 0.10 * J["tor"] if long else None, shape=shape if long else None)
        fall = shape if long else lambda P: P
        f0 = lambda x, z: fall(_v(x, -0.5 * T + trace(f, _v(x, -0.5 * T, z)[None], _v(0, 1, 0)[None])[0], z)[None])[0]
        if k.get("collar"):
            w.collar(g, cuts[0], m0 if kind == "coat" else m0, k["collar"])
        if k.get("hood"):
            w.hood(m0, e)
        first = len(w.trim)
        if k.get("buttons"):
            mb = w.mat(plain_material(w.K.name + " button", "#EDE3CF" if kind == "shirt" else "#4A2E1C", .35, coat=.3))
            n = k["buttons"]
            for z in np.linspace(J["zs"] - 0.045 * T, max(zh + 0.05 * T, J["zc"] - 0.05 * T), n):
                for x in ((0,) if kind != "coat" else (-.028 * T, .028 * T)):
                    p = f0(x, z)
                    w.button(p, _unit(gradient(f, p[None]))[0], (0.0062 if kind == "shirt" else 0.011) * T, mb)
            # the strip where the front closes
            x = 0 if kind != "coat" else .046 * T
            wide = (.011 if kind == "shirt" else .021 if kind == "raincoat" else .006) * T
            w.patch(f, fall, lambda u, v: (x + wide * u, zh + .010 * T + (J["zs"] - .008 * T - zh - .010 * T) * v), 7, 40, (.0012 if kind == "shirt" else .0030) * T, m0, ("trunk", "leg") if long else ("trunk",))
        if long and kind != "dress":   # pockets with a lid
            zp = J["zc"] + (.02 if kind == "coat" else .06) * J["tor"]
            for sx in (1, -1):
                x, pw = sx * .060 * T * J["girth"] ** .7, .025 * T
                w.patch(f, fall, lambda u, v: (x + pw * u, zp - .064 * T * (1 - v) + .006 * T * u * u * (v < .5)), 11, 11, .0016 * T, m0, ("trunk", "leg"))
                w.patch(f, fall, lambda u, v: (x + 1.10 * pw * u, zp - .022 * T * (1 - v) * (1 - .25 * u * u) + .004 * T), 11, 7, .0050 * T, m0, ("trunk", "leg"))
        if kind == "hoodie":   # the pocket in front
            z0, z1 = J["zc"] + 0.17 * J["tor"], J["zc"] + 0.48 * J["tor"]
            w.patch(f, fall, lambda u, v: (.052 * T * J["girth"] * u * (1 - .36 * v ** 1.5), z0 + (z1 - z0) * v), 15, 9, .0050 * T, m0, ("trunk",))
            ms = w.mat(cloth_material(w.K.name + " string", "#EFE7D6", size=T))
            for sx in (1, -1):
                z = np.linspace(J["zs"] - 0.006 * T, J["zs"] - 0.085 * T, 12)
                pth = np.array([f0(sx * (0.018 + 0.006 * i / 11) * T, a) for i, a in enumerate(z)])
                pth += _unit(gradient(f, pth)) * 0.004 * T
                w.part(tube(pth, 0.0030 * T, 7, mat=ms), ("trunk",))
        w.ride(first)

    def patch(w, f, fall, at, nu, nv, lift, mat, kinds):
        """A piece of cloth sewn on the front of the shape f. at(u, v) -> x, z with u from -1 to 1 and v from 0 to 1."""
        u, v = np.meshgrid(np.linspace(-1, 1, nu), np.linspace(0, 1, nv), indexing="ij")
        X, Z = at(u, v)
        O = np.stack([(X + 0 * u).ravel(), np.full(u.size, -.5 * w.T), (Z + 0 * u).ravel()], 1)
        P = O + trace(f, O, np.broadcast_to(_v(0, 1, 0), O.shape))[:, None] * _v(0, 1, 0)
        N = _unit(gradient(f, P))
        i = np.arange(nu * nv).reshape(nu, nv)
        rim = np.concatenate([i[:, 0], i[-1, 1:], i[-2::-1, -1], i[0, -2:0:-1]])
        up = np.full(len(P), lift + .0030 * w.T)
        up[rim] = .55 * lift + .0022 * w.T
        P, m = fall(P), len(P)
        q = np.stack([i[:-1, :-1], i[1:, :-1], i[1:, 1:], i[:-1, 1:]], -1).reshape(-1, 4)
        g = Geo(np.concatenate([P + N * up[:, None], P - N * .003 * w.T]), np.concatenate([q, q[:, ::-1] + m, np.stack([rim, np.roll(rim, -1), np.roll(rim, -1) + m, rim + m], 1)[:, ::-1]]), mat=mat)
        w.part(g, kinds)

    def button(w, p, n, r, mat):
        g = lathe([(r * .02, .55 * r), (.55 * r, .5 * r), (.62 * r, .62 * r), (.92 * r, .60 * r), (r, .3 * r), (.9 * r, -.1 * r)], 18, mat=mat)
        R = _basis(_unit(np.cross(n, (1, 0, 0))), n)
        g.V = p + g.V @ R.T
        w.part(g, ("trunk", "leg") if p[2] < w.J["zc"] + .1 * w.J["tor"] else ("trunk",))

    def collar(w, g, cut, mat, size):
        """Two points that fold over: a ring that stands up and falls outward, open in front."""
        T, J = w.T, w.J
        l = min(open_edges(g), key=lambda l: np.linalg.norm(g.V[l].mean(0) - cut.p))
        P = g.V[l]
        c = P.mean(0)
        a0 = np.arctan2(P[:, 0] - c[0], -(P[:, 1] - c[1]))
        rr = np.linalg.norm((P - c)[:, :2], axis=1)
        an = np.linspace(0.14, TAU - 0.14, 45)
        R = np.interp(an, np.sort(a0 % TAU), rr[np.argsort(a0 % TAU)], period=None)
        z = np.interp(an, np.sort(a0 % TAU), P[np.argsort(a0 % TAU), 2])
        point = np.exp(-((np.minimum(an, TAU - an) - 0.14) / 0.55) ** 2)
        rows = []
        h = 0.020 * T * size
        for r_, dz, tip in ((0.97, -0.10, 0), (0.95, 0.42, 0), (1.00, 0.72, 0), (1.10, 0.78, 0), (1.22, 0.52, 0), (1.34, 0.05, .5), (1.42, -0.32, 1.0)):
            rad = R * r_ + 0.12 * h * (r_ > 1)
            rows.append(np.stack([c[0] + np.sin(an) * rad, c[1] - np.cos(an) * rad * (1 + 0.10 * tip * point), z + h * dz - h * 0.95 * tip * point], 1))
        V = np.concatenate(rows)
        n = len(an)
        i = (np.arange(len(rows) - 1)[:, None] * n + np.arange(n - 1)[None]).ravel()
        q = np.stack([i, i + 1, i + n + 1, i + n], 1)
        gg = Geo(V, q, mat=mat)
        N = gg.normals()
        th = 0.0024 * T * size ** 0.5
        A, m = V + N * th, len(V)
        side = np.concatenate([np.arange(n), np.arange(2 * n - 1, m, n), np.arange(m - 2, m - n - 1, -1), np.arange(m - 2 * n, 0, -n)])
        g2 = Geo(np.concatenate([A, V - N * th]), np.concatenate([q, q[:, ::-1] + m, np.stack([side, np.roll(side, -1), np.roll(side, -1) + m, side + m], 1)[:, ::-1]]), mat=mat)
        w.part(g2, ("trunk",))

    def hood(w, mat, e):
        """A hood that lies on the back."""
        T, J = w.T, w.J
        an = np.linspace(-2.2, 2.2, 34)
        back = smooth(np.abs(an), 2.2, 0.4)
        x = np.sin(an) * (0.050 * T * w.s["shoulders"] ** 0.3 + e)
        y = J["neck"][1] + np.cos(an) * (0.050 * T + e) + 0.006 * T
        z = J["zs"] + 0.012 * T - 0.004 * T * back + 0.012 * T * np.cos(an)
        r = 0.006 * T + 0.029 * T * back
        g = tube(np.stack([x, y, z], 1), r, 18, flat=0.80, up=(0, 0, 1), mat=mat)
        q = g.V - np.concatenate([np.repeat(np.stack([x, y, z], 1), 18, 0), np.stack([x, y, z], 1)[[0, -1]]])
        k = _Noise(w.seed + 5)
        g.V += _unit(q) * (0.006 * T * k(g.V * 22 / T, 2))[:, None]
        g.V[:, 2] -= 0.030 * T * smooth(g.V[:, 1], J["neck"][1] + 0.05 * T, J["neck"][1] + 0.095 * T)
        w.part(g, ("trunk",))

    def trousers(w):
        T, J = w.T, w.J
        e, ll = 0.0070 * T, J["ll"]
        r = (0.049 * ll + e, 0.0315 * ll + 1.35 * e, 0.0235 * ll + 1.35 * e)
        f = Blob(sym=True).add(w.swell(w.trunk, e))
        f.add(limb(J["thigh"], J["knee"], r[0], r[1]), 0.035 * T)
        f.add(limb(J["knee"], J["ankle"], r[1], r[2]), 0.012 * T)
        return f, r

    def bottoms(w, kind, color, accent):
        w.base = len(w.cover)
        s, T, J = w.s, w.T, w.J
        e = 0.0075 * T
        if kind == "skirt":
            zt, zh = J["zc"] + 0.40 * J["tor"], J["knee"][2] + 0.02 * T
            f = Blob(sym=True).add(w.swell(w.trunk, e))
            ra = 0.074 * T * J["girth"] * s["hips"] + e
            f.add(limb((0, 0.004 * T, zt - 0.02 * T), (0, 0.004 * T, zh - 0.07 * T), ra, ra + 0.075 * T, 0.84, (0, 1, 0)), 0.05 * T)
            cuts = [Cut((0, 0, zt), (0, 0, 1)), Cut((0, 0, zh), (0, 0, -1))]
            m = w.mat(cloth_material(w.K.name + " skirt", color, "cotton", accent, s["pattern"], T, .045 * T))
            def shape(P):
                t = smooth(P[:, 2], zt, zh)
                an = np.arctan2(P[:, 0], -P[:, 1])
                q = np.cos(an * 11) * t
                return P * np.stack([1 + .075 * q, 1 + .075 * q, np.ones(len(P))], 1)
            w.shell("skirt", f, cuts, m, .0024, 0, (), bands=[dict(width=.02, thick=.003, mat=m, back=.02), dict(width=.008, thick=.002, mat=m, back=.004)],
                    kinds=("trunk", "leg"), skirt=J["zc"] + .12 * J["tor"], shape=shape)
            return
        f, r = w.trousers()
        a, b, c = J["thigh"], J["knee"], J["ankle"]
        zt = J["zc"] + 0.40 * J["tor"]
        cuts = [Cut((0, 0, zt), (0, 0, 1))]
        mir = _v(-1, 1, 1)
        end = b + (a - b) * 0.16 if kind == "shorts" else c + _v(0, 0, 0.008 * T)
        d = _unit(b - a) if kind == "shorts" else _unit(c - b)
        for m in (_v(1, 1, 1), mir):
            cuts.append(Cut(end * m, d * m, lambda P, x=m[0]: (P[:, 0] * x > 0) & (P[:, 2] < J["zc"] + .02 * T)))
        mk = "denim" if s["bottom"] == "jeans" or kind == "shorts" else "cotton"
        m = w.mat(cloth_material(w.K.name + " trousers", color, mk, size=T))
        bones = [(a * q, b * q, r[0], .3, .40, 1.0, .8) for q in (1, mir)]
        if kind != "shorts":
            bones += [(b * q, c * q, r[1], 1.0, .40, 1.3, 1) for q in (1, mir)]
        hem = dict(width=.016 if kind == "shorts" else .013, thick=.0034, mat=m, back=.012)
        w.shell("trousers", f, cuts, m, .0024, .0050, bones, bands=[dict(width=.020, thick=.003, mat=m, back=.016), hem, hem], kinds=("trunk", "leg"))

    def shoes(w, kind, color):
        w.base = len(w.cover)
        T, J, s = w.T, w.J, w.s
        F = foot_shape(J, T, s["feet"], bare=False)
        up = Blob(sym=True).add(w.swell(F, 0.0032 * T))
        a = J["ankle"]
        hi = {"boots": 0.105, "sneakers": 0.022, "shoes": 0.010}.get(kind, 0.022) * T
        ax = _unit(J["knee"] - a)
        rt = 0.0245 * T * s["feet"] ** .5 * (0.75 + 0.25 * J["ll"] / T) + (0.008 * T if kind == "boots" else 0)
        if kind == "boots" and s["bottom"] not in ("none", "shorts", "skirt") and s["top"] != "dress":
            rt = max(rt, w.trousers()[1][2] + 0.0055 * T)   # trousers go into the boots
        up.add(limb(a - _v(0, 0, 0.01 * T), a + ax * (hi + 0.03 * T), rt, rt * (1.12 if kind == "boots" else 1.0)), 0.02 * T)
        n = _unit(ax + (_v(0, 0.20, 0) if kind != "boots" else 0))
        cuts = [Cut((a + ax * hi) * m, n * m) for m in (_v(1, 1, 1), _v(-1, 1, 1))]
        for c, sd in zip(cuts, (1, -1)):
            c.where = lambda P, x=sd: P[:, 0] * x > 0
        leather = kind != "sneakers"
        m0 = w.mat(cloth_material(w.K.name + " shoe", color, "leather" if leather else "cotton", size=T * .6))
        m1 = w.mat(plain_material(w.K.name + " sole", "#F2EBDD" if not leather else "#2A2320", .55, bump=.1, size=T))
        m2 = w.mat(cloth_material(w.K.name + " lining", _shift(color, 1.25), "felt" if kind == "boots" else "cotton", size=T))
        w.shell("shoes", up, cuts, m0, .0028, .0016 if kind == "boots" else 0, [(J["ankle"] * q, J["knee"] * q, rt, .9, .3, 0, 1) for q in (1, _v(-1, 1, 1))],
                kinds=("leg",), step=T / 210, bands=[dict(width=.010, thick=.0048, mat=m2, back=.007)] * 2)
        zs = 0.0125 * T if kind != "boots" else 0.015 * T
        sole = Blob(sym=True).add(w.swell(F, 0.0068 * T))
        big = 1.0 * T
        sole.cut(block((0, 0, zs + big), (big, big, big)), 0.004 * T)
        sole.cut(block((0, 0, -big), (big, big, big)), 0.003 * T)
        sole.lo[2], sole.hi[2] = 0, zs + 0.004 * T
        g = surface(sole, T / 200)
        relax(g, sole, 3)
        g.mq[:] = m1
        w.part(g, ("leg",))
        if kind == "sneakers":
            ml = w.mat(cloth_material(w.K.name + " laces", "#F5EFE2", size=T))
            for i in range(4):
                p = J["ankle"] + (J["ball"] - J["ankle"]) * (0.34 + 0.15 * i)
                x = np.linspace(-1, 1, 11) * (0.0135 + 0.001 * i) * T * s["feet"]
                O = np.stack([p[0] + x, p[1] - 0.003 * T * np.sign((i % 2) - .5) * x / x[-1], np.full(11, 0.062 * T)], 1)
                P = O - trace(up, O, np.broadcast_to(_v(0, 0, -1), O.shape))[:, None] * _v(0, 0, 1)
                for sd in (1, -1):
                    w.part(tube((P + _v(0, 0, 0.0014 * T)) * _v(sd, 1, 1), 0.0026 * T, 7, flat=.7, mat=ml), ("leg",))

    def glasses(w, kind):
        h, H = w.h, w.H
        m = w.mat(plain_material(w.K.name + " frame", "#2B1A12" if kind != "gold" else "#C99A3E", .25 if kind != "gold" else .2, 1.0 if kind == "gold" else 0, coat=.5))
        gl = _Nodes(w.K.name + " lens")
        fr = gl("Fresnel", 0, None, IOR=1.35)
        mat = gl.done(gl("MixShader", 0, None, _0=fr, _1=gl("BsdfTransparent", 0, None, Color=(.97, .98, .98)), _2=gl("BsdfAnisotropic", 0, None, Roughness=.03)))
        mat.surface_render_method = "BLENDED"
        ml = w.mat(mat)
        e = h["eyes"][0]
        R = e.r * (1.34 if kind != "square" else 1.30)
        R = min(R, abs(e.c[0]) * 0.93)
        y = e.c[1] - e.r * 1.30
        c = _v(abs(e.c[0]) * 1.03, y, e.c[2] - 0.06 * e.r)
        a = np.linspace(0, TAU, 49)[:-1]
        p = 5.0 if kind == "square" else 2.0
        rr = R / (np.abs(np.cos(a)) ** p + np.abs(np.sin(a) * (1.12 if kind == "square" else 1)) ** p) ** (1 / p)
        bend = lambda P: P + np.stack([0 * P[:, 0], 0.9 * P[:, 0] ** 2 / H, 0 * P[:, 0]], 1)
        t = (0.012 if kind == "gold" else 0.024) * H * .8
        for sd in (1, -1):
            ring = bend(np.stack([sd * (c[0] + rr * np.cos(a)), np.full(48, c[1]), c[2] + rr * np.sin(a)], 1))
            q = np.concatenate([ring, ring[:3]])
            g = tube(q, t, 10, up=(0, -1, 0), cap=False, mat=m)
            w.part(g, bone="head")
            L = Geo(np.concatenate([ring, ring.mean(0)[None] + _v(0, -.012 * H, 0)]), T=np.stack([np.arange(48), (np.arange(48) + 1) % 48, np.full(48, 48)], 1)[:, ::sd], mat=ml)
            w.part(L, bone="head")
            s0 = bend(_v(sd * (c[0] + R * .96), c[1], c[2] + .25 * R)[None])[0]
            ear = h["ear"] * _v(sd, 1, 1) + _v(sd * .035 * H, .02 * H, .095 * H)
            pth = np.array([s0, s0 + (ear - s0) * .5 + _v(sd * .012 * H, 0, 0), ear, ear + _v(-sd * .01 * H, .06 * H, -.05 * H)])
            u = np.linspace(0, 3, 14)
            w.part(tube(np.stack([np.interp(u, range(4), pth[:, i]) for i in range(3)], 1), t * .8, 8, mat=m), bone="head")
        x = np.linspace(-1, 1, 9)
        gap = c[0] - R * .97
        pth = bend(np.stack([x * gap, np.full(9, c[1] - .006 * H), c[2] + .22 * R + .05 * R * (1 - x * x) * 2], 1))
        w.part(tube(pth, t * .9, 8, mat=m), bone="head")

    def scarf(w, color):
        w.base = len(w.cover)
        T, J, H = w.T, w.J, w.H
        m = w.mat(cloth_material(w.K.name + " scarf", color, "knit", size=T))
        k = _Noise(w.seed + 9)
        a = np.linspace(-0.5, 2 * TAU - 0.9, 90)
        r = J["rn"] * 1.2 + 0.020 * T
        z = J["zs"] + 0.014 * T + 0.011 * T * a / TAU
        y0 = J["neck"][1] - 0.004 * T
        path = np.stack([np.sin(a) * r * 1.12, y0 - np.cos(a) * r * 1.05 + .006 * T, z - 0.012 * T * np.cos(a)], 1)
        path += np.stack([k(path * 30 / T), k(path * 30 / T + 5), k(path * 30 / T + 9)], 1) * 0.004 * T
        g = tube(path, 0.0195 * T, 14, flat=.72, up=_unit(path - _v(0, y0, 0) * _v(1, 1, 0) - np.stack([0 * a, 0 * a, path[:, 2]], 1)), mat=m)
        g.V += g.normals() * (k(g.V * 60 / T, 2) * 0.0035 * T)[:, None]
        w.part(g, ("trunk",))
        f = lambda P: np.min([w.trunk(P)] + [c[0](P) for c in w.cover], 0)   # the end hangs on whatever is outermost
        z = np.linspace(J["zs"] + 0.01 * T, J["zs"] - 0.21 * T, 26)
        x = 0.030 * T + 0.012 * T * np.linspace(0, 1, 26)
        O = np.stack([x, np.full(26, -0.5 * T), z], 1)
        P = O + trace(f, O, np.broadcast_to(_v(0, 1, 0), O.shape))[:, None] * _v(0, 1, 0)
        N = _unit(gradient(f, P))
        g = tube(P + N * 0.010 * T, 0.024 * T * (0.72 + 0.28 * smooth(np.linspace(0, 1, 26), 0, .5)), 14, flat=.26, up=N, mat=m)
        g.V += g.normals() * (k(g.V * 50 / T, 2) * 0.003 * T)[:, None]
        w.part(g, ("trunk",))

    def hat(w, kind, color, second):
        h, H, c, T = w.h, w.H, w.h["c"], w.T
        F, Bk = c + H * _v(0, -.44, max(.235, w.s["eye_z"] + 1.62 * w.s["eye"] + w.s["brow_height"] + .025)), c + H * _v(0, .46, -.06 if kind == "beanie" else .04)
        d = _unit(Bk - F)
        n = _unit(np.cross(d, (1, 0, 0)))
        n = n if n[2] < 0 else -n
        e = (0.052 if kind == "beanie" else 0.045) * H
        head = Blob(sym=True).add(ball(c + H * _v(0, .05, .13), H * _v(HEADS[w.s["head"]][0] * w.s["head_wide"], .44, .37)))
        f = Blob(sym=True).add(w.swell(head, e))
        cut = Cut(F, n)
        w.cap = (F, n, 0.022 * H)
        if kind == "beanie":
            f.add(ball(c + H * _v(0, .10, .44), H * _v(.22, .24, .17)), .16 * H)
            m = w.mat(cloth_material(w.K.name + " beanie", color, "knit", size=T))
            w.shell("hat", f, [cut], m, .004, .0030, [(F, c + H * _v(0, .1, .6), .4 * H, .2, .5, .8, .5)], kinds=("head",), step=H / 34,
                    bands=[dict(width=.135 * H / T, thick=.020 * H / T, ribs=64, mat=m, way=-1, back=-.01 * H / T)], hide=1)
            w.pom = c + H * _v(0, .11, .665)
        else:
            m = w.mat(cloth_material(w.K.name + " cap", color, "cotton", size=T))
            m2 = w.mat(cloth_material(w.K.name + " cap 2", second, "cotton", size=T))
            w.shell("hat", f, [cut], m, .003, 0, (), kinds=("head",), step=H / 34, bands=[dict(width=.03 * H / T, thick=.006 * H / T, mat=m, back=.02 * H / T)], hide=1)
            u, v = np.meshgrid(np.linspace(-1, 1, 25), np.linspace(0, 1, 9), indexing="ij")
            an = u * 1.02
            rx = HEADS[w.s["head"]][0] * w.s["head_wide"] * H + e
            X = np.sin(an) * (rx + v * .10 * H)
            Y = c[1] + .05 * H - np.cos(an) * (.455 * H + e * .8 + v * .36 * H * np.cos(an * .75))
            Z = F[2] + (Y - F[1]) * d[2] / d[1] * .55 + .01 * H - .10 * H * (np.abs(u) ** 2.2) * (.3 + .7 * v) - .03 * H * v
            P = np.stack([X.ravel(), Y.ravel(), Z.ravel()], 1)
            i = (np.arange(24)[:, None] * 9 + np.arange(8)[None]).ravel()
            q = np.stack([i, i + 9, i + 10, i + 1], 1)
            th, mm = _v(0, 0, .010 * H), len(P)
            rimi = np.concatenate([np.arange(0, mm, 9), np.arange(mm - 8, mm), np.arange(mm - 10, 0, -9), np.arange(7, 0, -1)])
            g = Geo(np.concatenate([P + th, P - th]), np.concatenate([q, q[:, ::-1] + mm, np.stack([rimi, np.roll(rimi, -1), np.roll(rimi, -1) + mm, rimi + mm], 1)[:, ::-1]]), mat=m2)
            if g.normals()[4 + 9 * 12][2] < 0:
                g.Q = g.Q[:, ::-1]
            w.part(g, bone="head")
            w.button(c + H * _v(0, .07, .505) + _v(0, 0, e), _v(0, .05, 1), .035 * H, m2)
            w.trim[-1] = (w.trim[-1][0], None, "head")

    # ---- hair
    def tail_bones(w, style):
        """Bones that swing: two or one tails, or a ring of locks under long hair."""
        h, H, B = w.h, w.H, w.B
        c, f = h["c"], h["skull"]
        L = 0.62 * H * w.s["hair_length"]
        if style == "long":
            for i, a in enumerate((60, 105, 180, 255, 300)):
                t = math.radians(a)
                p = c + H * _v(math.sin(t) * .43, -math.cos(t) * .40 + .04, -.26)
                q = p + _v(math.sin(t) * .03 * H, .02 * H, -.24 * H)
                w.tails.append(["hair%d.1" % (i + 1), "hair%d.2" % (i + 1)])
                B.add("hair%d.1" % (i + 1), p, q, (0, 1, 0), "head")
                B.add("hair%d.2" % (i + 1), q, q + _v(0, 0, -.24 * H), (0, 1, 0), "hair%d.1" % (i + 1))
            return
        tie = _v(HAIR[style]["tie"])
        w.ties = []
        for sd in ((1, -1) if tie[0] else (1,)):
            K = project(f, (c + H * tie * _v(sd, 1, 1))[None], 6, 0.045 * H)[0]
            o = _unit(gradient(f, K[None]))[0]
            t = np.linspace(0, 1, 24)[:, None]
            P = K + o * H * 0.20 * np.sin(np.minimum(t * 2.2, math.pi / 2)) + _v(0, 0, -1) * L * (t ** 1.45) + _v(0, 0, .055 * H) * np.sin(t * math.pi * .9)
            w.ties.append((K, o, P))
            names = []
            s = ".L" if sd > 0 and tie[0] else ".R" if tie[0] else ""
            for i in range(3):
                a, b = P[[0, 7, 15, 23][i]], P[[0, 7, 15, 23][i + 1]]
                n = "hairtail%d%s" % (i + 1, s)
                B.add(n, a, b, (0, 1, 0), "head" if i == 0 else names[-1])
                names.append(n)
            w.tails.append(names)

    def hair(w, g, h, rng, color):
        s, H, K = w.s, w.H, w.K
        st = s["hair"]
        field = h["skull"]
        if w.cap is not None:   # under a hat hair lies flat
            p, n, e = w.cap
            sk = h["skull"]
        S, near, ties, fine = grow_hair(h, g, st, rng, s["hair_amount"], s["hair_length"], s["part"], s["fringe"] and w.cap is None, s["wild"], field)
        if w.cap is not None:
            room = 0.006 * H + 0.75 * np.maximum((S - p) @ n - .02 * H, 0)
            G = _unit(gradient(sk, S.reshape(-1, 3))).reshape(S.shape)
            D = sk(S.reshape(-1, 3)).reshape(S.shape[:2])
            S -= G * np.maximum(D - room, 0)[..., None]
            e = (S - h["c"]) / H   # no tuft sticks to the forehead under the band
            S, near, fine = (a[~(((S - p) @ n > 0) & (np.abs(e[..., 0]) < .37) & (e[..., 1] < -.12)).any(1)] for a in (S, near, fine))
        N = _Noise(int(rng.integers(1e6)))
        tone = 1 + 0.24 * N(near[:, None] * _v(1.7, 3.1, 5.3)) + 0.12 * rng.normal(size=len(S)) + .45 * (rng.random(len(S)) < .06)
        col = np.clip(color * tone[:, None], 0, 1)
        if s["hair_color"] == "grey":
            col = np.where(rng.random((len(S), 1)) < .35, color * .35, col)
        mat = hair_material(K.name + " hair", color)
        rad = 0.0037 * H * s["hair_amount"] ** -.3
        fine = fine * rad
        w.hair_mat, w.hair_col = mat, color
        if st == "long":
            P = S.reshape(-1, 3)
            z = P[:, 2]
            q = (P - h["c"]) / H
            az = np.degrees(np.arctan2(q[:, 0], -q[:, 1])) % 360
            C = np.array([60, 105, 180, 255, 300.0])
            dd = np.abs((az[:, None] - C[None] + 180) % 360 - 180)
            m = np.exp(-(dd / 26) ** 2) + 1e-9
            m /= m.sum(1, keepdims=True)
            a, b = smooth(q[:, 2], -.20, -.36), smooth(q[:, 2], -.42, -.58)
            names = ["head"] + [n for t in w.tails for n in t]
            W = np.zeros((len(P), len(names)))
            W[:, 0] = 1 - a
            for i in range(5):
                W[:, 1 + 2 * i], W[:, 2 + 2 * i] = a * (1 - b) * m[:, i], a * b * m[:, i]
            w.objects.append(hanging_hair(K.name + ".hair", S, fine, col, mat, K.coll, W, names))
            return
        w.rigid.append(hair_object(K.name + ".hair", S, fine, col, mat, K.coll))
        if st == "bun":
            K0 = project(h["skull"], (h["c"] + H * _v(HAIR["bun"]["tie"]))[None], 6, .09 * H)[0]
            n = 5200
            u, v = rng.random(n), rng.random(n)
            t = np.linspace(0, 1, 15)[None]
            a = (u[:, None] + t * 0.55) * TAU + 6 * v[:, None]
            r = (0.150 + 0.012 * N(np.stack([v * 9, u * 0, u * 0], 1)))[:, None] * H
            ph = np.arccos(np.clip(1 - 1.85 * v, -1, 1))[:, None] + 0.35 * (t - .5)
            up = _unit(gradient(h["skull"], K0[None]))[0]
            R = _basis(_unit(np.cross(up, (1, 0, 0))), up)
            C = np.stack([np.sin(ph) * np.cos(a), np.sin(ph) * np.sin(a), np.cos(ph) * .86 * np.ones_like(a)], -1) * r[..., None]
            S2 = K0 + C @ R.T
            c2 = np.clip(color * (1 + .22 * rng.normal(size=(n, 1)) * .6), 0, 1)
            w.rigid.append(hair_object(K.name + ".bun", S2, rad, c2, mat, K.coll, taper=.9))
        for (T0, o, P), names in zip(getattr(w, "ties", []), w.tails):
            n = 5200
            k = 20
            t = np.linspace(0, 1, k)
            path = np.stack([np.interp(t, np.linspace(0, 1, len(P)), P[:, i]) for i in range(3)], 1)
            Tn = _unit(np.gradient(path, axis=0))
            X = _unit(np.cross(Tn, _v(0.2, 1, 0.1)))
            Y = np.cross(X, Tn)
            r = H * np.interp(t, [0, .06, .30, .70, 1], [.030, .055, .125, .095, .012])
            u, a = np.sqrt(rng.random(n)), rng.random(n) * TAU
            lk = N(np.stack([np.cos(a) * 3, np.sin(a) * 3, u * 2], 1))
            a2 = a[:, None] + 1.1 * t[None]
            R = (u[:, None] * r[None]) * (1 + .22 * lk[:, None] * t[None])
            S2 = path[None] + R[..., None] * (np.cos(a2)[..., None] * X[None] + np.sin(a2)[..., None] * Y[None])
            S2[:, :, 2] -= (0.05 * H * t[None] ** 2 * (lk[:, None]))
            S2, nn = clump(S2, rng, 60, .50, .40, .3)
            wisp = rng.random(n) < .02
            S2[wisp] += (t ** 1.5)[None, :, None] * .055 * H * rng.normal(size=(int(wisp.sum()), 1, 3)) * _v(1, 1, .3)
            W = np.zeros((n * k, 3))
            tt = np.tile(t, n)
            W[:, 1] = smooth(tt, .20, .45) * (1 - smooth(tt, .52, .80))
            W[:, 2] = smooth(tt, .52, .80)
            W[:, 0] = 1 - W[:, 1] - W[:, 2]
            tn = 1 + .18 * N(nn[:, None] * _v(2.7, 1.1, 4.3)) + .10 * rng.normal(size=n)
            w.objects.append(hanging_hair("%s.%s" % (K.name, names[0]), S2, rad, np.clip(color * tn[:, None], 0, 1), mat, K.coll, W, names))
            # the band that holds it
            mb = w.mat(cloth_material(K.name + " band", s["colors"][3], "cotton", size=H * 2))
            th = np.linspace(0, TAU, 29)[:-1]
            Rr = _basis(_unit(np.cross(o, (0.1, 0.2, 1))), o)
            ring = path[1] + (np.stack([np.cos(th), np.sin(th), 0 * th], 1) * .052 * H) @ _basis(Rr[:, 1], Tn[1]).T
            q = tube(np.concatenate([ring, ring[:2]]), .024 * H, 10, up=Tn[1], cap=False, mat=mb)
            q.V += q.normals() * (N(q.V * 40 / H) * .010 * H)[:, None]
            w.part(q, bone="head")
        if getattr(w, "pom", None) is not None:
            n = 5000
            D = _unit(rng.normal(size=(n, 3)))
            S2 = w.pom[None, None] + D[:, None] * (np.linspace(0.02, .115, 6)[None, :, None] * H * (0.85 + .3 * rng.random((n, 1, 1))))
            cc = rgb(s["colors"][0])
            w.rigid.append(hair_object(K.name + ".pompom", S2, .004 * H, np.repeat(cc[None], n, 0), hair_material(K.name + " wool", s["colors"][0]), K.coll, taper=1))

    def finish(w, arm):
        """Joins the little pieces and hangs everything on the bones."""
        if w.trim:
            g, rows, names = Geo(), [], [n for n in w.B.b if w.B.b[n]["deform"]]
            for q, kinds, bone in w.trim:
                if bone:
                    W = np.zeros((len(q.V), len(names)))
                    W[:, names.index(bone)] = 1
                else:
                    W = np.stack([kinds.get(n, np.zeros(len(q.V))) for n in names], 1) if isinstance(kinds, dict) else w.skin(q.V, kinds)[0]
                g.join(q)
                rows.append(W)
            ob = mesh_object(w.K.name + ".details", g, [m for m in w.mats], w.K.coll, (1, 1))
            put_weights(ob, np.concatenate(rows), names)
            w.objects.append(ob)
        for o in w.objects:
            _attach(o, arm)
        for o in w.rigid:
            to_bone(o, arm, "head")


# ------------------------------------------------------------------ a face that is put on: lamps, teapots, robots

PLATE = {  # mouth: half width, upper and lower opening, corners, roundness; all in face heights. eyes and brows in degrees and eye radii
    "blink": dict(shut=1), "squint": dict(up=-14, low=22), "lid_wide": dict(up=16, low=-8), "look_down": dict(up=-20, low=-10), "look_up": dict(up=12, low=6),
    "brow_up": dict(bz=.42, up=6), "brow_down": dict(bz=-.34, ba=-24, up=-10, tilt=-14), "brow_sad": dict(bz=.12, ba=24, tilt=14),
    "smile": dict(wide=1.22, corner=.062), "frown": dict(wide=.92, corner=-.13), "mouth_wide": dict(wide=1.40), "mouth_narrow": dict(wide=.55),
    "sneer": dict(mu=.030, skew=.05), "cheek_puff": dict(wide=.70, puff=1), "jaw_side": dict(side=.05), "AA": dict(mu=.030, ml=.170, wide=.92, pw=.5), "EE": dict(mu=.028, ml=.045, wide=1.25, pw=.4),
    "IH": dict(mu=.026, ml=.070, wide=1.08, pw=.5), "OH": dict(mu=.050, ml=.110, wide=.55, pw=.5), "OO": dict(mu=.034, ml=.050, wide=.30, pw=.5), "MBP": dict(wide=.92, press=.6),
    "FV": dict(mu=.022, ml=.012, wide=1.0), "TH": dict(mu=.024, ml=.060, wide=1.0, tongue=.8), "L": dict(mu=.030, ml=.095, wide=.95, tongue=1.3), "SS": dict(mu=.024, ml=.030, wide=1.12, pw=.3)}


def plate_face(front, c, H, s, M):
    """Eyes with shell lids, brows and a mouth that lie on a surface. front(x, z): how far forward the surface is there (y). Returns Geo, keys, eyes."""
    r, ex, ez = s["eye"] * H, s["eye_x"] * H, c[2] + s["eye_z"] * H
    s["eye_out"] = max(s["eye_out"], 1.24 - math.sqrt(1 - s["iris"] ** 2))   # or the surface shows inside the iris
    yb = float(np.nanmin(front(np.array([ex * .6, ex, ex * 1.3]), np.full(3, ez))))
    eyes = [Eye(_v(c[0] + sd * ex, yb + r * (1 - s["eye_out"]), ez), r, sd, turn=s["eye_turn"], shift=0) for sd in (1, -1)]
    zm = c[2] + s["mouth_z"] * H
    half = s["mouth"] * H

    def skin(x, z, off):
        """A point on the surface or on an eye, whichever is further out."""
        y = front(x, z)
        return np.stack([x, y - off, z], -1)

    def build(k, side=None):
        """The whole face for one state. side: only this eye moves."""
        parts = []
        for e in eyes:
            q = k if side is None or side == e.side else {}
            U, L = s["lid_up"] + q.get("up", 0), s["lid_low"] + q.get("low", 0) * -1
            L = -L
            meet = -10.0
            b = q.get("shut", 0)
            U, L = U + (meet + 1.5 - U) * b, L + (meet - 1.5 - L) * b
            la = np.radians(np.linspace(-89, 89, 25))
            R = np.stack([_v(1, 0, 0) * e.side, e.f, np.cross(_v(1, 0, 0), e.f)], 1)
            if R[2, 2] < 0:
                R[:, 2] *= -1
            tl = np.radians(q.get("tilt", 0) + s["lid_tilt"])
            for edge, back in ((U, 128.0), (L, -118.0)):
                rows = []
                ed = np.radians(edge) + tl * np.sin(la) * (1 - b)
                rim = [(1.02, 0.0), (1.13, .0), (1.15, .06)]
                for rad, t in rim + [(1.115, x) for x in (.14, .3, .5, .72, 1)]:
                    ph = ed + (np.radians(back) - ed) * t
                    p = np.stack([np.sin(la), np.cos(ph) * np.cos(la), np.sin(ph) * np.cos(la)], 1) * e.r * rad
                    rows.append(e.c + p @ R.T)
                parts.append(np.concatenate(rows))
            # brow
            t = np.linspace(-1, 1, 13)
            x = e.c[0] + e.side * e.r * s["brow_long"] * (t * 1.02 + .08)
            a = np.tan(np.radians(-s["brow_angle"] - q.get("ba", 0)))
            z = e.c[2] + e.r * (1.42 + s["brow_height"] + q.get("bz", 0) + s["brow_arch"] * .55 * (1 - t * t) + a * t)
            for _ in range(8):   # near the edge of the thing the whole brow comes down, it keeps its curve
                if not (np.nan_to_num(front(x, z), nan=1e3) > e.c[1] + 2.0 * e.r).any() or z.mean() < e.c[2] + 1.25 * e.r:
                    break
                z = z - .05 * e.r
            ball_y = e.c[1] - np.sqrt(np.maximum((1.16 * e.r) ** 2 - (z - e.c[2]) ** 2 - (x - e.c[0]) ** 2, 0))
            y = np.minimum(np.nan_to_num(front(x, z), nan=e.c[1]), np.where(ball_y < e.c[1], ball_y, 1e9))
            y = np.minimum(y, e.c[1] - .30 * e.r)   # on a round thing the surface runs away behind the lids: there a brow floats, as in every cartoon
            y = np.convolve(np.pad(y, 2, "edge"), np.ones(5) / 5, "valid")
            w = s["brow_thick"] * H * (1 - .55 * ((t + 1) / 2) ** 1.6) * np.sqrt(np.clip(1.02 - t ** 8, .05, 1))
            parts.append(tube(np.stack([x, y - .012 * H, z], 1), w, 10, flat=.5, up=(0, -1, 0)).V)
        # mouth
        q = k if side is None else {}
        w = half * q.get("wide", 1)
        u = np.linspace(-1, 1, 33)
        cr = s["mouth_smile"] * half / H + q.get("corner", 0)
        x = c[0] + w * u + q.get("side", 0) * H
        L = zm + H * cr * (np.abs(u) ** 1.9 - .40) + q.get("skew", 0) * H * u * .5
        arch = np.maximum(1 - u * u, 0) ** q.get("pw", .6)
        zu, zl = L + q.get("mu", 0) * H * arch, L - q.get("ml", .0) * H * arch
        lip = s["lip"] * H * q.get("press", 1)
        th, tg = .055 * H * (s["tooth_size"]), q.get("tongue", .0)
        A = np.stack([np.interp(v, [0, 1], [0, 1]) * (zl - zu) + zu for v in np.linspace(0, 1, 7)])
        parts.append(np.concatenate([skin(x, a, .0030 * H) for a in A]))
        zt = np.maximum(zu - th * np.maximum(1 - u ** 6, 0) ** .5, zl)
        parts.append(np.concatenate([skin(x, zu + (zt - zu) * v, .0075 * H + .004 * H * math.sin(math.pi * v)) for v in np.linspace(0, 1, 4)]))
        dome = np.maximum(1 - (u / .72) ** 2, 0) ** .6
        zg = np.minimum(zl + (.055 + .06 * tg) * H * dome * min(1, q.get("ml", 0) / .05), zu - .2 * (zu - zl) * (tg < 1))
        parts.append(np.concatenate([skin(x, zl + (np.maximum(zg, zl) - zl) * v, .009 * H + .010 * H * math.sin(math.pi * v * .8 + .3) * dome) for v in np.linspace(0, 1, 5)]))
        ring = np.concatenate([skin(x, zu, .002 * H), skin(x[-2:0:-1], zl[-2:0:-1], .002 * H)])
        rr = np.concatenate([lip * (.55 + .45 * arch ** .5), (lip * (.55 + .55 * arch ** .5))[-2:0:-1]])
        n = len(ring)
        tn = _unit(np.roll(ring, -1, 0) - np.roll(ring, 1, 0) + _v(0, 0, 1e-9))
        nn = np.broadcast_to(_v(0, -1, 0), tn.shape)
        bi = _unit(np.cross(tn, nn))
        an = np.linspace(0, TAU, 9)[:-1]
        parts.append(np.concatenate([ring + (np.cos(a) * bi * rr[:, None] + np.sin(a) * nn * rr[:, None] * .75) for a in an]))
        return parts
    P0 = build({})
    grid = lambda a, b, flip=False: np.stack([(np.arange(a - 1)[:, None] * b + np.arange(b - 1)[None]).ravel() + d for d in ((0, 1, b + 1, b) if not flip else (0, b, b + 1, 1))], 1)
    g, i = Geo(), 0
    solo = tube(np.linspace((0, 0, 0), (1, 0, 0), 13), .1, 10, flat=.5)
    for e in eyes:
        for up in (True, False):
            q = Geo(P0[i], grid(8, 25, (e.side > 0) == up), mat=M["lid"])
            q.data["lidpart"] = np.full(len(q.V), 1.0)
            g.join(q)
            i += 1
        q = Geo(P0[i], solo.Q, solo.T, mat=M["brow"])
        g.join(q)
        i += 1
    for rows, mat in ((7, "inner"), (4, "teeth"), (5, "tongue")):
        g.join(Geo(P0[i], grid(rows, 33, False), mat=M[mat]))
        i += 1
    n = len(P0[i]) // 8
    k = np.arange(n)
    qs = [np.stack([j * n + k, j * n + (k + 1) % n, ((j + 1) % 8) * n + (k + 1) % n, ((j + 1) % 8) * n + k], 1)[:, ::-1] for j in range(8)]
    g.join(Geo(P0[i], np.concatenate(qs), mat=M["lip"]))
    V0 = np.concatenate(P0)
    keys = {}
    for name, st in PLATE.items():
        if name in ("blink", "squint", "lid_wide", "look_down", "look_up", "brow_up", "brow_down", "brow_sad"):
            for sd, x in ((1, ".L"), (-1, ".R")):
                keys[name + x] = np.concatenate(build(st, sd))
                if name == "blink":
                    keys["blink_arc" + x] = V0 + np.concatenate(build(dict(shut=.5), sd)) - .5 * (V0 + keys["blink" + x])
        else:
            keys[name] = np.concatenate(build(st))
    for sd, x in ((1, ".L"), (-1, ".R")):
        keys["fix_squint_blink" + x] = V0 - (keys["squint" + x] - V0) * (np.abs(g.data["lidpart"]) > 0)[:, None]
    n0 = len(g.V)
    for e in eyes:
        o = eyeball(e, M, s["iris"], detail=36)
        g.join(o.set("eye", 1.0).set("eyeside", float(e.side)))
    pad = lambda P: np.concatenate([P, g.V[n0:]])
    return g, {k_: pad(v) for k_, v in keys.items()}, eyes


def _plate_design(s, seed):
    rng = np.random.default_rng(seed)
    d = dict(eye=.17, eye_x=.20, eye_z=.10, eye_turn=3, eye_out=.55, iris=.56, pupil=.46, catchlight=1.0, lid_up=52.0, lid_low=44.0, lid_tilt=0.0, mouth=.23, mouth_z=-.24, mouth_smile=.30, brow_height=0.0,
             brow_long=1.0, brow_angle=0.0, brow_arch=.35, brow_thick=.030, lip=.016, tooth_size=1.0, eyes=str(rng.choice(["brown", "blue", "green", "hazel", "amber"])), mood="cheerful",
             lid_color=None, brow_color="#2A1C16", lip_color=None, white="#F4EFEA", glow=0.10, seed=seed)
    m = {"cheerful": dict(mouth_smile=.12, brow_arch=.1), "grumpy": dict(mouth_smile=-.45, lid_up=-20, lid_tilt=-9, brow_angle=-14, brow_height=-.25), "gentle": dict(lid_up=-10, mouth_smile=.1),
         "worried": dict(mouth_smile=-.4, brow_angle=16, lid_tilt=9), "proud": dict(lid_up=-22, brow_height=.12), "tired": dict(lid_up=-32, mouth_smile=-.25, brow_angle=6), "sly": dict(lid_up=-20, lid_tilt=-6, brow_angle=-8), "neutral": {}}
    mood = s.get("mood", d["mood"])
    if mood not in m:
        raise ValueError("mood: %r. There are: %s" % (mood, ", ".join(m)))
    for k, v in m[mood].items():
        d[k] += v
    return d


def _plate_mats(name, s, arm, lid, coat=.3):
    M = {k: i for i, k in enumerate(("lid", "brow", "inner", "teeth", "tongue", "lip", "eye", "cornea"))}
    lip = s["lip_color"] or tuple(_shift(lid, .55))
    return M, [plain_material(name + " lid", lid, .38, coat=coat), plain_material(name + " brow", s["brow_color"], .6), plain_material(name + " mouth", "#3A0D10", .5), plain_material(name + " teeth", "#F3EBDC", .25, coat=.4),
               plain_material(name + " tongue", "#D0605E", .4, coat=.2), plain_material(name + " lip", lip, .4, coat=coat), eye_material(name + " eye", s["eyes"], arm, white=s["white"], glow=s["glow"]), cornea_material(name + " cornea", arm)]


@_build
def face_on(ob, name=None, at=.62, size=None, look=(0, -1, 0), seed=None, limbs=False, **say):
    """Makes a character of any object: a lamp, a teapot, a tree. at: height of the face (0..1) or a point; size: face height in metres; look: where it looks.

    The object bends and squashes on five bones, the face lies on its surface. limbs=True adds thin arms with gloves and legs with shoes."""
    ob = bpy.data.objects[ob] if isinstance(ob, str) else ob
    name = name or ob.name + " character"
    seed = _seed(name, seed)
    s = _plate_design(say, seed)
    bad = set(say) - set(s)
    if bad:
        raise ValueError("unknown: %s. There are: %s" % (", ".join(sorted(bad)), ", ".join(sorted(s))))
    s.update(say)
    if ob.get("astrid_kit") or (ob.get("astrid_lent_to") or bpy.data.objects.get(name)) != bpy.data.objects.get(name):
        raise ValueError("%r belongs to a character already" % ob.name)
    K = _Kit(name)
    if K.old:
        _give_back(K.old)
    dg = bpy.context.evaluated_depsgraph_get()
    parts = [ob] + [o for o in ob.children_recursive if o.type == "MESH"]
    V, F = [], []
    n0 = 0
    for o in parts:
        if o.type not in ("MESH", "CURVE", "SURFACE", "META", "FONT"):
            continue
        e = o.evaluated_get(dg)
        me = e.to_mesh()
        P = np.empty(3 * len(me.vertices), np.float32)
        me.vertices.foreach_get("co", P)
        M4 = np.array(o.matrix_world)
        V.append(P.reshape(-1, 3) @ M4[:3, :3].T + M4[:3, 3])
        F += [tuple(i + n0 for i in p.vertices) for p in me.polygons]
        n0 += len(P) // 3
        e.to_mesh_clear()
    V = np.concatenate(V).astype(float)
    d = _unit(_v(*look) * _v(1, 1, 0))
    turn = np.stack([_v(-d[1], d[0], 0), -d, _v(0, 0, 1)], 1)   # local (x left of the character, looking along -Y) to world
    lo, hi = V.min(0), V.max(0)
    foot = _v((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2])
    Lv = (V - foot) @ turn
    if not F or np.ptp(Lv[:, 2]) <= 0:
        raise ValueError("%r has no surface a face could lie on" % ob.name)
    # points spread evenly over the surface: a box has corners only, and says nothing about its sides
    tri = np.array([(p[0], p[i], p[i + 1]) for p in F for i in range(1, len(p) - 1)])
    big = np.linalg.norm(np.cross(Lv[tri[:, 1]] - Lv[tri[:, 0]], Lv[tri[:, 2]] - Lv[tri[:, 0]]), axis=1)
    r_ = np.random.default_rng(1)
    a_, b_ = np.sqrt(r_.random(6000))[:, None], r_.random(6000)[:, None]
    q_ = Lv[tri[r_.choice(len(tri), 6000, p=big / big.sum())]]
    Ls = q_[:, 0] * (1 - a_) + q_[:, 1] * a_ * (1 - b_) + q_[:, 2] * a_ * b_
    T = float(Lv[:, 2].max())
    UNIT[0] = T / 1.3
    from mathutils.bvhtree import BVHTree
    tree = BVHTree.FromPolygons([tuple(p) for p in Lv], F)
    far = float(np.ptp(Lv[:, 1])) + T
    zf = at * T if np.ndim(at) == 0 else float(((_v(*at) - foot) @ turn)[2])
    xf = 0.0 if np.ndim(at) == 0 else float(((_v(*at) - foot) @ turn)[0])

    def front(x, z):
        out = np.full(len(x), np.nan)
        for i, (a, b) in enumerate(zip(x, z)):
            h = tree.ray_cast(Vector((a, -far, b)), Vector((0, 1, 0)))
            if h[0] is not None:
                out[i] = h[0].y
        ok = ~np.isnan(out)
        return np.interp(np.arange(len(out)), np.nonzero(ok)[0], out[ok]) if ok.any() else np.full(len(out), y0)
    sees = [z for z in np.linspace(.01 * T, .99 * T, 70) if tree.ray_cast(Vector((xf, -far, z)), Vector((0, 1, 0)))[0] is not None]
    if not sees:
        raise ValueError("no surface in front at x=%.2f: turn look= or give at= as a point on the object" % xf)
    zn = min(sees, key=lambda z: abs(z - zf))
    y0 = tree.ray_cast(Vector((xf, -far, zn)), Vector((0, 1, 0)))[0].y
    # the piece of surface that reaches up and down from there without a jump
    jump = lambda z: (lambda h: h is None or abs(h.y - y0) > .22 * T)(tree.ray_cast(Vector((xf, -far, z)), Vector((0, 1, 0)))[0])
    za_, zb_ = zn, zn
    while za_ > 0 and not jump(za_):
        za_ -= .01 * T
    while zb_ < T and not jump(zb_):
        zb_ += .01 * T
    if size is None:   # as wide as the object is at this height
        near = np.abs(Ls[:, 2] - zf) < .12 * T
        wide = np.ptp(Ls[near, 0]) if near.any() else np.ptp(Lv[:, 0])
        size = min(.95 * wide, .62 * T, 1.30 * max(zb_ - za_, .1 * T))
        zf = float(np.clip(zf, za_ + .42 * size, max(zb_ - .30 * size, za_ + .42 * size)))
    H = float(size)
    c = _v(xf, 0, zf)
    first = next((m.material for o in parts for m in o.material_slots if m.material), None)
    lid = s["lid_color"] or (tuple(first.diffuse_color[:3]) if first is not None and tuple(first.diffuse_color[:3]) != (.8, .8, .8) else "#C98B5A")
    if first is not None and s["lid_color"] is None and first.node_tree:
        for n in first.node_tree.nodes:
            if n.type == "BSDF_PRINCIPLED" and not n.inputs["Base Color"].is_linked:
                lid = tuple(n.inputs["Base Color"].default_value[:3])
    M = {k: i for i, k in enumerate(("lid", "brow", "inner", "teeth", "tongue", "lip", "eye", "cornea"))}
    g, keys, eyes = plate_face(front, c, H, s, M)
    # bones up the middle
    B = Bones(T)
    B.add("root", (0, 0, 0), (0, .2 * T, 0), (0, 0, 1), deform=False)
    leg = .42 * T if limbs else 0.0
    zh = max(zf - .55 * H, .30 * T)
    zs = [0, zh * .36, zh * .68, zh * .92, zh, T]
    fwd = (0, -1, 0)
    for i, n in enumerate(("hips", "spine", "chest", "neck", "head")):
        B.add(n, (0, 0, zs[i]), (0, 0, zs[i + 1]), fwd, ("root", "hips", "spine", "chest", "neck")[i])
    add_gaze(B, eyes, H, "head")
    B.roles = dict(root="root", hips="hips", spine="spine", chest="chest", neck="neck", head="head", eyes="ctl_eyes")
    names = [n for n in B.b if B.b[n]["deform"]]
    ix = {n: i for i, n in enumerate(names)}

    def weigh(P):
        W = np.zeros((len(P), len(names)))
        left = np.ones(len(P))
        for i in range(4, 0, -1):
            w = smooth(P[:, 2], zs[i] - .09 * zh, zs[i] + .09 * zh)
            W[:, ix[("hips", "spine", "chest", "neck", "head")[i]]] = left * w
            left = left * (1 - w)
        W[:, ix["hips"]] = left
        return W
    limb_parts = None
    rig_limbs = []
    if limbs:
        limb_parts, rig_limbs = _noodles(B, Ls, T, zf, H, leg)
        up = _v(0, 0, leg)
        for n, b in B.b.items():
            if n in ("hips", "spine", "chest", "neck", "head", "ctl_eyes") or n.startswith(("eye", "lookat")):
                b["a"], b["b"] = b["a"] + up, b["b"] + up
        names = [n for n in B.b if B.b[n]["deform"]]
        ix = {n: i for i, n in enumerate(names)}
    arm = make_rig(name, B, K.coll, rig_limbs, B.fingers if limbs else None, [(".L", 1), (".R", -1)])
    arm["pupil"], arm["catchlight"] = float(s["pupil"]), float(s["catchlight"])
    arm["astrid_head"], arm["astrid_head_z"] = H, zf + leg
    lid_c = rgb(lid) if isinstance(lid, str) else _v(*lid)
    M, mats = _plate_mats(name, s, arm, tuple(lid_c))
    up = _v(0, 0, leg)
    W = weigh(g.V)
    W[:] = np.where(g.data["eyeside"][:, None] != 0, 0, W) if "eyeside" in g.data else W
    for sd, n in ((1, "eye.L"), (-1, "eye.R")):
        W[g.data["eyeside"] == sd, ix[n]] = 1
    g.V = g.V + up
    face = mesh_object(name + ".face", g, mats, K.coll, (1, 1))
    put_weights(face, W, names)
    add_keys(face, {k: v + up for k, v in keys.items()})
    _attach(face, arm)
    _lids_follow(face, arm)
    arm["astrid_faces"], arm["astrid_height"] = face.name, float(T + leg)
    if limb_parts is not None:
        lg, lw, lm = limb_parts
        o = mesh_object(name + ".limbs", lg, lm(name, tuple(lid_c)), K.coll, (1, 1))
        put_weights(o, lw(lg.V, names, B), names)
        _attach(o, arm)
    # the character stands where the object stood; the object hangs in its bones
    X = Matrix.Translation(foot.tolist()) @ Matrix([[*turn[0], 0], [*turn[1], 0], [*turn[2], 0], [0, 0, 0, 1]])
    arm.matrix_world = X
    arm["astrid_home"] = [x for r in X for x in r]
    bpy.context.view_layer.update()
    for o in parts:
        world = o.matrix_world.copy()
        _lend(o, arm, ix)
        if o.name not in K.coll.objects:
            K.coll.objects.link(o)
        if o.type != "MESH":   # a curve or a text does not bend, it hangs on the chest
            o.parent, o.parent_type, o.parent_bone = arm, "BONE", "chest"
            b = arm.data.bones["chest"]
            o.matrix_parent_inverse = (b.matrix_local @ Matrix.Translation((0, b.length, 0))).inverted()
            o.matrix_basis = Matrix.Translation((0, 0, leg)) @ X.inverted() @ world
            continue
        P = np.empty(3 * len(o.data.vertices), np.float32)
        o.data.vertices.foreach_get("co", P)
        M4 = np.array(world)
        q = ((P.reshape(-1, 3) @ M4[:3, :3].T + M4[:3, 3]) - foot) @ turn
        put_weights(o, weigh(q), names)
        o.parent = arm
        o.matrix_parent_inverse = Matrix()
        o.matrix_basis = Matrix.Translation((0, 0, leg)) @ X.inverted() @ world
        m = o.modifiers.new("Bones", "ARMATURE")
        m.object, m.use_deform_preserve_volume = arm, True
    control_shapes(arm, T)
    bpy.context.view_layer.update()
    return arm


def _noodles(B, Lv, T, zf, H, leg):
    """Thin arms with gloves and legs with shoes for a thing."""
    def side(z):
        """Half the width of the body there. A spout, a handle or a branch is thin, it does not count."""
        q = Lv[np.abs(Lv[:, 2] - z) < .08 * T]
        if not len(q):
            return .3 * T
        d = np.abs(q[:, 1] - (q[:, 1].max() + q[:, 1].min()) / 2)
        return float(np.abs(q[d >= .4 * d.max(), 0]).max()) * 1.04
    za = max(zf - .30 * H, .35 * T)
    xs, xl = side(za) * .97, side(.05 * T) * .45
    r = .020 * T
    L_ = .50 * T
    S = _v(xs * .90, -.30 * side(za) * .9, za + leg)   # in front of a handle
    E = S + _unit(_v(.75, .12, -.66)) * L_ * .5
    Wr = E + _unit(_v(.62, -.22, -.75)) * L_ * .5
    d = _unit(Wr - E)
    palm = _basis(d, (-1, 0, -1))[:, 2]
    R = _basis(d, palm)
    hl = .17 * T
    HS, hb = hand_shape(3, 1.30, .95)
    hand = lambda p: Wr + R @ (np.asarray(p, float) * hl)
    Th, An = _v(xl, 0, leg + .03 * T), _v(xl * 1.05, .01 * T, .060 * T)
    Kn = .5 * (Th + An) + _v(0, -.012 * T, 0)
    fl = .20 * T
    J = dict(ankle=An, ball=_v(xl * 1.15, .01 * T - .52 * fl, .024 * T), toe=_v(xl * 1.2, .01 * T - .74 * fl, .02 * T), heel=_v(xl * 1.02, .01 * T + .2 * fl, .025 * T))
    B.add("shoulder", S * _v(.6, 1, 1), S, (0, -1, 0), "chest", both=True)
    B.add("upper_arm", S, E, (0, -1, 0), "shoulder", both=True, connect=True)
    B.add("forearm", E, Wr, (0, -1, 0), "upper_arm", both=True, connect=True)
    B.add("hand", Wr, hand((0, .42, 0)), palm, "forearm", both=True)
    B.add("thigh", Th, Kn, (0, 1, 0), "hips", both=True)
    B.add("shin", Kn, An, (0, 1, 0), "thigh", both=True, connect=True)
    B.add("foot", An, J["ball"], (0, 0, 1), "shin", both=True)
    B.add("toe", J["ball"], J["toe"], (0, 0, 1), "foot", both=True, connect=True)
    k = .05 * T
    for ik, mch, a, b, u in (("ik_hand", "mch_hand", Wr, hand((0, .42, 0)), palm), ("ik_foot", "mch_foot", An, J["ball"], (0, 0, 1))):
        B.add(ik, a, a + _v(0, k, 0), (0, 0, 1), "root", False, both=True)
        B.add(mch, a, b, u, ik, False, both=True)
    e = E + _unit(E - .5 * (S + Wr)) * .25 * T
    kn = Kn + _v(0, -.30 * T, 0)
    B.add("ik_elbow", e, e + _v(0, k * .6, 0), (0, 0, 1), "root", False, both=True)
    B.add("ik_knee", kn, kn + _v(0, k * .6, 0), (0, 0, 1), "root", False, both=True)
    ct = hand((0, .52, -.16))
    B.add("ctl_fingers", ct, hand((0, .80, -.16)), palm, "hand", False, both=True)
    B.fingers = []
    for n, (a, c, u) in hb.items():
        i, j = n.rsplit("_", 1)
        B.add(n, hand(a), hand(c), R @ u, "hand" if j == "1" else "%s_%d" % (i, int(j) - 1), both=True)
        amount = ({"1": 1.10, "2": 1.28, "3": .80} if not n.startswith("thumb") else {"1": .42, "2": .55, "3": .80})[j]
        B.fingers += [(n + sd, "ctl_fingers" + sd, amount, 0) for sd in (".L", ".R")]
    for sd in (".L", ".R"):
        B.roles.update({"shoulder" + sd: "shoulder" + sd, "hand" + sd: "ik_hand" + sd, "elbow" + sd: "ik_elbow" + sd, "foot" + sd: "ik_foot" + sd, "knee" + sd: "ik_knee" + sd, "toe" + sd: "toe" + sd, "fingers" + sd: "ctl_fingers" + sd})
    B.palm = R[:, 2]
    # shapes
    t = np.linspace(0, 1, 25)[:, None]
    bow = lambda a, b, c: (1 - t) ** 2 * a + 2 * t * (1 - t) * (2 * b - .5 * (a + c)) + t ** 2 * c
    armp, legp = bow(S * _v(.96, 1, 1), E, Wr + d * .02 * T), bow(Th + _v(0, 0, .02 * T), Kn, An)
    A = Blob()
    for p, q in zip(armp[:-1], armp[1:]):
        A.add(limb(p, q, r, r))
    G = Geo()
    hg = surface(HS, .030, sym=False)
    relax(hg, HS, 5)
    F = foot_shape(J, T, fl / (.150 * T), bare=False, fat=1.15)
    F.add(limb(An, An + _v(0, 0, .02 * T), .030 * T, .030 * T), .02 * T)
    F.cut(block((0, 0, -.5 * T), (T, T, .5 * T)), .003 * T)
    fg = surface(F, T / 95, sym=False)
    relax(fg, F, 4)
    for sd in (1, -1):
        m = _v(sd, 1, 1)
        fq = lambda Q: Q if sd > 0 else Q[:, ::-1]
        for path, mat in ((armp, 0), (legp, 0)):
            q = tube(path, r, 12, mat=mat)
            q.data = {}
            G.join(Geo(q.V * m, fq(q.Q), fq(q.T) if len(q.T) else None, mat=0))
        G.join(Geo((Wr + (hg.V * hl) @ R.T) * m, fq(hg.Q), mat=1))
        ring = tube(np.array([Wr + R @ (_v(0, y, 0) * hl) for y in (-.26, -.19, -.12)]), .165 * hl * 1.25, 16, flat=.85, up=palm, mat=1)
        ring.data = {}
        G.join(Geo(ring.V * m, fq(ring.Q), fq(ring.T) if len(ring.T) else None, mat=1))
        G.join(Geo(fg.V * m, fq(fg.Q), mat=2))
    tau = .012 * T
    AF, LF = Blob().add(limb(S, E, r, r)).add(limb(E, Wr, r, r)), Blob().add(limb(Th, Kn, r, r)).add(limb(Kn, An, r, r)).add(F)
    inv = R.T
    local = lambda P: ((P - Wr) @ inv.T) / hl
    pl = Blob().add(limb((0, -.3, 0), (0, .06, 0), .16, .16)).add(limb((0, .05, 0), (0, .42, 0), .22, .22, .4, (0, 0, 1)), .05)
    B.chain("noodle", ["upper_arm", "forearm", "hand"], AF, tau, [.05 * T, .02 * T], both=True)
    B.chain("noodle", ["thigh", "shin", "foot", "toe"], LF, tau, [.05 * T, .02 * T, .02 * T], both=True)
    B.chain("glove", ["forearm", "hand"], lambda P: pl(local(P)) * hl, .035 * hl, [.12 * hl], both=True)
    for n in sorted({b.rsplit("_", 1)[0] for b in hb}):
        Fg = Blob()
        for j in "123":
            a, c, _ = hb[n + "_" + j]
            Fg.add(limb(a, c, .06, .06))
        B.chain("glove", [n + "_1", n + "_2", n + "_3"], lambda P, Fg=Fg: Fg(local(P)) * hl, .022 * hl, [.055 * hl, .05 * hl], both=True)

    def weights(V, names, B_):
        W, nm = B_.weights(V, only={"noodle"})
        near = np.minimum(np.linalg.norm(V - hand((0, .35, 0)), axis=1), np.linalg.norm(V * _v(-1, 1, 1) - hand((0, .35, 0)), axis=1)) < .85 * hl
        W[near] = B_.weights(V[near], only={"glove"})[0]
        return W[:, [nm.index(n) for n in names]]
    mats = lambda name, lid: [plain_material(name + " limbs", tuple(_shift(lid, .35)), .45, coat=.2), cloth_material(name + " gloves", "#F4EEE2", size=T), plain_material(name + " shoes", tuple(_shift(lid, .55, .1)), .3, coat=.5)]
    return (G, weights, mats), [("upper_arm", "forearm", "hand", "ik_hand", "ik_elbow"), ("thigh", "shin", "foot", "ik_foot", "ik_knee")]


# ------------------------------------------------------------------ robots

def painted_metal(name, color, wear=.35, size=1.0, metal=0.0, rough=.36):
    """Paint on steel: chips on the edges, fine scratches, some dirt."""
    n = _Nodes(name)
    p = _rest(n)
    c = tuple(rgb(color))
    k = 1 / size
    big = n.noise(p, 9 * k, 5, .65)
    edge = n("NewGeometry", 7)
    chip = n.m("MULTIPLY", n.ramp(n.m("ADD", edge, n.m("MULTIPLY", n.m("SUBTRACT", big, .5), .30)), .53, .56), min(1.0, wear * 2.6), clamp=True)
    chip = n.m("MAXIMUM", chip, n.m("MULTIPLY", n.ramp(n.noise(p, 34 * k, 3, .6), .70 - .12 * wear, .72 - .12 * wear), min(1.0, wear * 1.6)))
    dirt = n.ramp(n.noise(p, 5 * k, 5, .7), .42, .78, 0, .35 * wear)
    col = n.mix(dirt, c, tuple(rgb(color) * .35 + .01))
    col = n.mix(chip, col, (.42, .40, .38))
    scr = n.noise(n("Mapping", 0, None, Vector=p, Scale=(1, 1, .06)), 160 * k, 2, .7)
    r = n.m("ADD", rough - .06, n.m("MULTIPLY", scr, .20))
    return n.done(n.principled(Base_Color=col, Metallic=n.m("MAXIMUM", chip, metal), Roughness=r, Coat_Weight=.35 * (1 - metal), Coat_Roughness=.18,
                               Normal=n.bump(n.m("ADD", n.m("MULTIPLY", chip, -1.0), n.m("MULTIPLY", big, .25)), .35, .003 * size)))


def _on_axis(g, a, b):
    """Geo built along +Z from 0 to 1 (its width in metres) laid from a to b."""
    a, b = _v(a), _v(b)
    d = _unit(b - a)
    R = _basis(d, (0, -1, 0) if abs(d[1]) < .9 else (1, 0, 0))[:, [0, 2, 1]]
    R[:, 0] *= np.sign(np.linalg.det(R))
    q = g.V.copy()
    q[:, 2] *= np.linalg.norm(b - a)
    g.V = a + q @ R.T
    return g


def _ring(R, r, mat=0, sides=36):
    a = np.linspace(0, TAU, 11)
    return lathe([(R + r * math.cos(x), r * math.sin(x)) for x in a], sides, "z", mat)


@_build
def robot(name="Robot", seed=None, coll=None, **say):
    """A robot of hard parts on the same skeleton as a person, with glowing eyes behind shutters.

    head: box ball dome tv; body: barrel box egg; color, accent, antennas=0..2, wear=0..1, height, heads, eyes, mood."""
    seed = _seed(name, seed)
    s = _plate_design(say, seed)
    rng = np.random.default_rng(seed + 3)
    pick = lambda *a: a[int(rng.integers(len(a)))]
    s.update(head=pick("box", "ball", "dome", "tv"), body=pick("barrel", "box", "egg"), color=pick("#D9A32B", "#4E8FA8", "#C2553B", "#7BA05B", "#D8D2C4"), accent=pick("#2F3A44", "#E8E1D0", "#B8452F"),
             antennas=int(rng.integers(0, 3)), wear=.35, height=1.30, heads=2.9, limb=1.0, eyes="ice", white="#0C1216", glow=2.2, iris=.70, pupil=.36, eye=.175, eye_x=.205, eye_z=.05, mouth_z=-.235, mouth=.21, lip=.014, eye_out=.42,
             brow_thick=.034)
    bad = set(say) - set(s)
    if bad:
        raise ValueError("unknown: %s. There are: %s" % (", ".join(sorted(bad)), ", ".join(sorted(s))))
    s.update(say)
    [rgb(s[k], IRISES if k == "eyes" else None) for k in ("color", "accent", "eyes")]
    K = _Kit(name, coll)
    T = s["height"]
    UNIT[0] = T / 1.3
    H = T / s["heads"]
    p = _defaults(dict(age=12, heads=s["heads"], height=T, build="average", hair="none", neck=.12, shoulder=.150, leg=.36, limb=s["limb"], feet=1.5, stoop=0, bust=0, belly=0, arms=1.0), seed)
    _, _, _, J = person_body(p, T, H)
    c, li = J["headc"], s["limb"] * T
    paint, acc, rub, steel, lamp = range(5)
    parts = []   # Geo, {bone: how much} or a function of the points

    def put(g, bone, mat=None, both=False):
        g.data = {}
        if mat is not None:
            g.mq[:] = mat
            g.mt[:] = mat
        parts.append((g, bone + ".L" if both else bone))
        if both:
            m = _v(-1, 1, 1)
            parts.append((Geo(g.V * m, g.Q[:, ::-1], g.T[:, ::-1] if len(g.T) else None), bone + ".R"))
            parts[-1][0].mq, parts[-1][0].mt = g.mq.copy(), g.mt.copy()

    def solid(f, step, sym=True):
        g = surface(f, step, sym=sym)
        relax(g, f, 5)
        return g

    def pipe(a, b, r0, r1, mat, bone, both=True, belt=0.0):
        t = np.linspace(0, 1, 13)
        e = np.clip(np.minimum(t, 1 - t) / .10, 0, 1)
        r = (r0 + (r1 - r0) * t) * (.80 + .20 * np.sqrt(1 - (1 - e) ** 2)) * (1 + belt * np.exp(-((t - .72) / .10) ** 2))
        prof = [(1e-4, 0)] + list(zip(r, t)) + [(1e-4, 1)]
        put(_on_axis(lathe(prof, 22), a, b), bone, mat, both)

    def bellows(a, b, r, n, b0, b1):
        t = np.linspace(0, 1, n * 8 + 1)
        g = _on_axis(lathe([(r * (1 + .13 * math.cos(x * n * TAU)), x) for x in t], 24, "z", rub), a, b)
        a, b = _v(a), _v(b)
        parts.append((g, lambda P, a=a, d=(b - a) / ((b - a) @ (b - a)): {b0: 1 - smooth((P - a) @ d, .1, .9), b1: smooth((P - a) @ d, .1, .9)}))
        g.data = {}
    # head
    kind = s["head"]
    hw = {"box": (.47, .38, .37), "tv": (.56, .34, .40), "ball": (.45, .43, .42), "dome": (.44, .42, .43)}[kind] * _v(H, H, H)
    if kind in ("box", "tv"):
        hf = Blob(sym=True).add(block(c, hw, (.13 if kind == "box" else .10) * H))
        if kind == "tv":   # a screen that lies in a frame
            hf.cut(block(c + _v(0, -hw[1] - .02 * H, 0), hw * _v(.83, .20, .80), .08 * H), .03 * H)
    elif kind == "ball":
        hf = Blob(sym=True).add(ball(c, hw))
    else:
        hf = Blob(sym=True).add(ball(c + _v(0, 0, -.02 * H), hw * _v(1, 1, 1.05))).add(block(c + _v(0, 0, -.24 * H), hw * _v(1.0, 1.0, .34), .09 * H), .06 * H)
    put(solid(hf, H / 30), "head", paint)
    o = c + _v(hw[0] * .97, .03 * H, .03 * H)
    g = lathe([(1e-4, 0), (.115 * H, 0), (.125 * H, .02 * H), (.115 * H, .065 * H), (.075 * H, .075 * H), (.065 * H, .11 * H), (1e-4, .115 * H)], 28)
    g.V = o + g.V[:, [2, 1, 0]] * _v(1, 1, -1)
    put(g, "head", acc)
    g2 = Geo(g.V * _v(-1, 1, 1), g.Q[:, ::-1], g.T[:, ::-1] if len(g.T) else None)
    put(g2, "head", acc)
    B, R = person_bones(J, T, H, .150 * T, {k: v for k, v in hand_shape(3, 1.25, .95)[1].items()}, [Eye(c + _v(sd * .2 * H, -.3 * H, 0), .1 * H, sd) for sd in (1, -1)])
    roots = {1: [0], 2: [1, -1], 0: []}[min(int(s["antennas"]), 2)]
    for i, x in enumerate(roots):
        a = c + _v(x * .24 * H, .05 * H, hw[2] * (.97 if kind != "ball" else .85))
        d = _unit(_v(x * .30, .05, 1))
        m, e = a + d * .20 * H, a + d * .42 * H
        n = "antenna%d" % (i * 2 + 1), "antenna%d" % (i * 2 + 2)
        B.add(n[0], a, m, (0, -1, 0), "head")
        B.add(n[1], m, e, (0, -1, 0), n[0])
        put(_on_axis(lathe([(1e-4, 0), (.05 * H, 0), (.045 * H, .18), (.012 * H, .24), (.012 * H, 1), (1e-4, 1)], 14), a, m), n[0], steel)
        put(_on_axis(lathe([(1e-4, 0), (.011 * H, 0), (.011 * H, 1), (1e-4, 1)], 10), m, e), n[1], steel)
        put(solid(Blob().add(ball(e, .050 * H)), .018 * H, False), n[1], lamp)
    # trunk
    zc, tor = J["zc"], J["tor"]
    ch = _v(0, .008 * T, zc + .70 * tor)
    W_, D_ = .112 * T, .090 * T
    if s["body"] == "barrel":
        cf = Blob(sym=True).add(ball(ch, (W_ * 1.08, D_ * 1.12, .36 * tor))).add(block(ch, (W_ * .92, D_ * .95, .27 * tor), .05 * T), .03 * T)
    elif s["body"] == "box":
        cf = Blob(sym=True).add(block(ch, (W_ * 1.08, D_, .33 * tor), .030 * T))
    else:
        cf = Blob(sym=True).add(ball(ch + _v(0, -.006 * T, -.06 * tor), (W_ * 1.12, D_ * 1.22, .40 * tor)))
    put(solid(cf, T / 95), "chest", paint)
    fy = lambda x, z: -T + trace(cf, _v(x, -T, z)[None], _v(0, 1, 0)[None])[0]
    lx, lz = .040 * T, ch[2] + .08 * tor
    o = _v(lx, fy(lx, lz), lz)
    nn = _unit(gradient(cf, o[None]))[0]
    for g, m in ((_ring(.024 * T, .0045 * T), steel), (lathe([(1e-4, .009 * T), (.012 * T, .007 * T), (.022 * T, -.002 * T)], 24), lamp)):
        g.V = o + g.V @ _basis(nn, (0, 0, 1))[:, [0, 2, 1]].T
        put(g, "chest", m)
    for i in range(3):
        q = _v(-.022 * T - .020 * T * i, 0, ch[2] + .10 * tor)
        q[1] = fy(q[0], q[2])
        nn = _unit(gradient(cf, q[None]))[0]
        g = lathe([(1e-4, .006 * T), (.0055 * T, .005 * T), (.0070 * T, -.002 * T)], 16)
        g.V = q + g.V @ _basis(nn, (0, 0, 1))[:, [0, 2, 1]].T
        put(g, "chest", (acc, steel, lamp)[i])
    pf = Blob(sym=True).add(ball((0, .004 * T, zc + .10 * tor), (.085 * T, .070 * T, .20 * tor)))
    put(solid(pf, T / 95), "hips", acc)
    bellows((0, .006 * T, zc + .20 * tor), (0, .008 * T, zc + .46 * tor), .058 * T, 4, "hips", "chest")
    bellows(J["neck"] + _v(0, 0, -.03 * T), J["head"] + _v(0, 0, .05 * H), .030 * T, 5, "neck", "head")
    # limbs
    ballj = lambda q, r, bone, m=steel: put(solid(Blob().add(ball(q, r)), r / 5.5, False), bone, m, True)
    S, E, Wr, d = J["shoulder"], J["elbow"], J["wrist"], J["arm_dir"]
    ballj(S, .036 * li, "upper_arm", acc)
    pipe(S + (E - S) * .12, S + (E - S) * .88, .024 * li, .022 * li, paint, "upper_arm")
    ballj(E, .024 * li, "forearm")
    pipe(E + (Wr - E) * .10, Wr - (Wr - E) * .05, .024 * li, .032 * li, paint, "forearm", belt=.12)
    ballj(Wr, .020 * li, "hand")
    hl = .150 * T
    hb = hand_shape(3, 1.25, .95)[1]
    hand = lambda P: Wr + (np.asarray(P, float) * hl) @ R.T
    palm = Blob().add(block((0, .24, .01), (.23, .22, .10), .08))
    g = solid(palm, .045, False)
    g.V = hand(g.V)
    put(g, "hand", paint, True)
    for n, (a, b, _) in hb.items():
        f = Blob().add(limb(a, b, .085, .078, .92, (0, 0, 1)))
        g = solid(f, .034, False)
        g.V = hand(g.V)
        put(g, n, acc if n.endswith("3") else steel, True)
    Th, Kn, An = J["thigh"], J["knee"], J["ankle"]
    ballj(Th, .038 * li, "thigh", acc)
    pipe(Th + (Kn - Th) * .10, Kn - (Kn - Th) * .08, .031 * li, .025 * li, paint, "thigh")
    ballj(Kn, .028 * li, "shin")
    pipe(Kn + (An - Kn) * .10, An - (An - Kn) * .02, .026 * li, .038 * li, paint, "shin", belt=.10)
    ballj(An, .024 * li, "foot")
    ff = foot_shape(J, T, p["feet"], bare=False, fat=1.1)
    ff.cut(block((0, 0, -.5 * T), (T, T, .5 * T)), .004 * T)
    jy = J["ball"][1] + .004 * T
    for part, bone, m in ((Shape(lambda P: np.maximum(ff(P), jy + .003 * T - P[:, 1]), ff.lo, ff.hi), "foot", paint), (Shape(lambda P: np.maximum(ff(P), P[:, 1] - jy + .001 * T), ff.lo, ff.hi), "toe", acc)):
        g = surface(part, T / 130, sym=False)
        put(g, bone, m, True)
    # the face
    fr = lambda x, z: c[1] - H + trace(hf, np.stack([x, np.full(len(x), c[1] - H), z], 1), np.broadcast_to(_v(0, 1, 0), (len(x), 3)), far=2 * H)
    M = {k: i for i, k in enumerate(("lid", "brow", "inner", "teeth", "tongue", "lip", "eye", "cornea"))}
    fc = c + _v(0, 0, 0)
    fg, keys, eyes = plate_face(fr, fc, H * (.92 if kind != "tv" else .86), s, M)
    for k in list(B.b):
        if k.startswith(("eye.", "lookat", "ctl_eyes")):
            del B.b[k]
    add_gaze(B, eyes, H, "head")
    arm = make_rig(name, B, K.coll, [("upper_arm", "forearm", "hand", "ik_hand", "ik_elbow"), ("thigh", "shin", "foot", "ik_foot", "ik_knee")], B.fingers, [(".L", 1), (".R", -1)])
    for lim in [q for b in ("eye.L", "eye.R") for q in arm.pose.bones[b].constraints if q.type == "LIMIT_ROTATION"]:
        lim.min_z, lim.max_z = math.radians(-20), math.radians(20)   # the light is a disc on a black ball: further round only the black is left, and the head has to turn
    arm["pupil"], arm["catchlight"], arm["astrid_head"], arm["astrid_head_z"] = float(s["pupil"]), float(s["catchlight"]), float(H), float(c[2])
    names = [n for n in B.b if B.b[n]["deform"]]
    ix = {n: i for i, n in enumerate(names)}
    G, rows = Geo(), []
    for g, bone in parts:
        w = np.zeros((len(g.V), len(names)))
        if callable(bone):
            for n, x in bone(g.V).items():
                w[:, ix[n]] = x
        else:
            w[:, ix[bone]] = 1
        G.join(g)
        rows.append(w)
    mats = [painted_metal(name + " paint", s["color"], s["wear"], T), painted_metal(name + " accent", s["accent"], s["wear"] * .7, T), plain_material(name + " rubber", "#17181A", .6), painted_metal(name + " steel", "#8E9296", .1, T, 1.0, .30),
            eye_lamp(name + " lamp", rgb(s["eyes"], IRISES))]
    body = mesh_object(name + ".body", G, mats, K.coll, (1, 1))
    put_weights(body, np.concatenate(rows), names)
    _attach(body, arm)
    W = np.zeros((len(fg.V), len(names)))
    W[:, ix["head"]] = 1
    for sd, n in ((1, "eye.L"), (-1, "eye.R")):
        k = fg.data["eyeside"] == sd
        W[k], W[k, ix[n]] = 0, 1
    _, fm = _plate_mats(name, s, arm, tuple(_shift(s["color"], .80)), .4)
    for i in (1, 3, 4, 5):   # a robot has its own; the ones for things would stay in the file
        bpy.data.materials.remove(fm[i])
    fm[1] = painted_metal(name + " brow", s["accent"] if s["brow_color"] == "#2A1C16" else s["brow_color"], .2, T)
    fm[5] = painted_metal(name + " lip", "#8E9296", .1, T, 1.0, .3)
    fm[3] = eye_lamp(name + " mouth light", rgb(s["eyes"], IRISES), 1.6)
    fm[4] = plain_material(name + " tongue", "#20262B", .4)
    face = mesh_object(name + ".face", fg, fm, K.coll, (1, 1))
    put_weights(face, W, names)
    add_keys(face, keys)
    _attach(face, arm)
    _lids_follow(face, arm)
    arm["astrid_faces"], arm["astrid_height"] = face.name, float(T)
    n = R[:, 2]
    arm["astrid_palm.L"], arm["astrid_palm.R"] = n.tolist(), (n * _v(-1, 1, 1)).tolist()
    _attach_all(K, arm)
    control_shapes(arm, T)
    bpy.context.view_layer.update()
    return arm


def eye_lamp(name, color, power=3.0):
    n = _Nodes(name)
    c = tuple(rgb(color) * .8 + .2)
    return n.done(n.principled(Base_Color=c, Roughness=.2, Emission_Color=c, Emission_Strength=power, Coat_Weight=.5))


# ------------------------------------------------------------------ rigs from elsewhere

WORDS = {  # part: words in the bone's name, best first. Names are compared in small letters without prefix, side and signs
    "root": ("root", "master", "main", "global", "origin", "world"), "hips": ("torso", "cog", "hips", "pelvis", "hip"), "spine": ("spinefk001", "spine1", "spine01", "spine001", "waist", "abdomen", "spine"),
    "chest": ("chest", "upperchest", "spine2", "spine02", "spine3", "spine003", "thorax", "ribcage"), "neck": ("neck", "neck1", "neck01"), "head": ("head",), "jaw": ("jaw", "jawmaster", "chin"),
    "eyes": ("eyes", "eyetarget", "eyestarget", "lookat", "eyecontrol"), "shoulder": ("shoulder", "clavicle", "collar"),
    "hand": ("handik", "ikhand", "chandik", "wristik", "handctrl", "hand", "wrist"), "elbow": ("upperarmiktarget", "elbowpole", "elbowtarget", "armpole", "ikelbow", "elbowik", "polearm"),
    "foot": ("footik", "ikfoot", "cfootik", "ankleik", "footctrl", "foot", "ankle"), "knee": ("thighiktarget", "kneepole", "kneetarget", "legpole", "ikknee", "kneeik", "poleleg"),
    "toe": ("toeik", "toesik", "toe", "toebase", "toes", "ball"), "ear": ("ear", "ear1", "ear01", "earbase"), "wing": ("wing", "wing1", "wing01")}


def _plain(name):
    """(core, side) of a bone's name: 'mixamorig:LeftFoot' -> ('foot', 'L'), 'thigh_ik_target.R' -> ('thighiktarget', 'R')."""
    n = name.split(":")[-1]
    side = ""
    for pat, s_ in ((r"[._\- ][lL]($|[._\- ])", "L"), (r"[._\- ][rR]($|[._\- ])", "R"), (r"^[lL][._\- ]", "L"), (r"^[rR][._\- ]", "R"), (r"(?i)left", "L"), (r"(?i)right", "R"),
                     (r"^l(?=[A-Z])", "L"), (r"^r(?=[A-Z])", "R")):
        m = re.search(pat, n)
        if m:
            side, n = s_, n[:m.start()] + "." + n[m.end():]
            break
    n = re.sub(r"(?i)^(\.|def|org|mch|bip0?1?|cc_base|bone|j_bip_c|jnt|joint|b)[._\- ]", "", n)
    return re.sub(r"[^a-z0-9]", "", n.lower()), side


def adopt(arm, height=None, faces=None, ik=True):
    """Gives an armature from elsewhere (Rigify, Mixamo, a game, a BVH file) the roles that acting.py speaks through.

    Bones are recognized by name; arms and legs without IK get it. Shape keys are found by their names (ARKit, visemes, plain words).
    Returns what was found: {role: bone}. Look at it, and correct json in arm["astrid_roles"] by hand where a name was too strange.
    Roles that are there already stay as they are: delete arm["astrid_roles"] to search again."""
    arm = bpy.data.objects[arm] if isinstance(arm, str) else arm
    bones = arm.data.bones
    old = json.loads(arm.get("astrid_roles", "{}"))
    if "hips" in old and all(b in bones for b in old.values()):
        return old
    all_ = {}
    for b in bones:
        core, side = _plain(b.name)
        low = b.name.lower()
        rank = 3 if low.startswith(("mch", "org", "vis")) else 2 if low.startswith("def") else 0   # controls before helpers
        all_.setdefault((core, side), []).append((rank, len(b.parent_recursive), b.name))
    pick = lambda core, side: min(all_[(core, side)])[2] if (core, side) in all_ else None
    roles = {}
    for part, words in WORDS.items():
        for side in ("L", "R") if part in ("shoulder", "hand", "elbow", "foot", "knee", "toe", "ear", "wing") else ("",):
            hit = next((pick(w, side) for w in words if pick(w, side) and min(all_[(w, side)])[0] < 3), None)
            if hit and hit not in roles.values():
                roles[part + ("." + side if side else "")] = hit
    if "root" not in roles:
        top = max((b for b in bones if b.parent is None), key=lambda b: len(b.children_recursive))
        if top.name != roles.get("hips"):
            roles["root"] = top.name
    # a spine without helpful names: count between hips and head
    if "hips" in roles and "head" in roles:
        chain = [b.name for b in bones[roles["head"]].parent_recursive][::-1]
        chain = chain[chain.index(roles["hips"]) + 1:] if roles["hips"] in chain else []
        chain = [n for n in chain if n not in (roles.get("neck"),)]
        if chain and (bones[roles["hips"]].use_deform or "spine" not in roles):
            roles["spine"] = chain[0]
            if len(chain) > 1:
                roles["chest"] = chain[-1]
    tails = sorted((n for (c, sd), l in all_.items() if c.startswith("tail") and not sd for n in [min(l)[2]]), key=lambda n: len(bones[n].parent_recursive))
    for i, n in enumerate(tails):
        roles["tail.%d" % (i + 1)] = n
    roles = {k: v for k, v in roles.items() if v}
    # IK where there is none
    has = {c.subtarget for p in arm.pose.bones for c in p.constraints if c.type == "IK" and c.target == arm}
    reach = set(has)
    for h in has:
        if h in bones:
            reach |= {b.name for b in bones[h].parent_recursive}
    todo = [(r, p) for r, p in (("hand", "elbow"), ("foot", "knee")) for s_ in "LR" if (r + "." + s_) in roles and roles[r + "." + s_] not in reach]
    if ik and todo:
        T = max(b.tail_local.z for b in bones) - min(b.head_local.z for b in bones)
        made = {}
        with _editing(arm) as eb:
            for r, pole in dict.fromkeys(todo):
                for s_ in "LR":
                    end = roles.get(r + "." + s_)
                    if not end or end in reach or eb[end].parent is None or eb[end].parent.parent is None:
                        continue
                    e = eb[end]
                    lo, up = e.parent, e.parent.parent
                    while (lo.tail - lo.head).length < .25 * (up.tail - up.head).length and up.parent:   # twist bones between
                        lo, up = up, up.parent
                    c = eb.new("ik_%s.%s" % (r, s_))
                    c.head, c.tail, c.use_deform = e.head, e.head + Vector((0, .05 * T, 0)), False
                    m = eb.new("mch_%s.%s" % (r, s_))
                    m.head, m.tail, m.roll, m.parent, m.use_deform = e.head, e.tail, e.roll, c, False
                    mid = (up.head + e.head) / 2
                    out = lo.head - mid
                    want = Vector((0, 1, 0)) if r == "hand" else Vector((0, -1, 0))
                    ax = (e.head - up.head).normalized()
                    if out.length < .02 * T:
                        out = want
                    out = (out - ax * out.dot(ax)).normalized()
                    k = eb.new("ik_%s.%s" % (pole, s_))
                    k.head, k.use_deform = lo.head + out * .25 * T, False
                    k.tail = k.head + Vector((0, .03 * T, 0))
                    if roles.get("root"):
                        c.parent = k.parent = eb[roles["root"]]
                    made[(r, s_)] = (up.name, lo.name, end, c.name, m.name, k.name, pole)
        for (r, s_), (up, lo, end, c, m, k, pole) in made.items():
            pb = arm.pose.bones
            i = pb[lo].constraints.new("IK")
            i.target, i.subtarget, i.pole_target, i.pole_subtarget, i.chain_count = arm, m, arm, k, 2
            i.pole_angle = _pole_angle(arm.data.bones[up], arm.data.bones[lo], arm.data.bones[k].head_local)
            q = pb[end].constraints.new("COPY_ROTATION")
            q.target, q.subtarget = arm, m
            roles[r + "." + s_], roles[pole + "." + s_] = c, k
    for p in arm.pose.bones:   # Rigify: a switch between IK and FK. 0 is IK
        if "IK_FK" in p.keys():
            p["IK_FK"] = 0.0
        if "IK_Stretch" in p.keys():
            p["IK_Stretch"] = 0.0
        if "pole_vector" in p.keys():   # elbows and knees listen to their targets
            p["pole_vector"] = True
    arm["astrid_roles"] = json.dumps(roles)
    zs = [z for b in bones if b.use_deform for z in (b.head_local.z, b.tail_local.z)] or [b.tail_local.z for b in bones]
    arm["astrid_height"] = float(height or (max(zs) - min(min(zs), 0)) * arm.matrix_world.to_scale().z)
    # the face
    known = {"blink": ("eyeblink", "blink", "eyesclosed"), "squint": ("eyesquint", "squint", "cheeksquint"), "brow_up": ("browouterup", "browup", "browsup", "browraise", "browinnerup"), "brow_down": ("browdown", "browsdown", "browlowerer", "angry"),
             "sneer": ("nosesneer", "sneer"), "smile": ("mouthsmile", "smile", "joy", "happy"), "frown": ("mouthfrown", "frown", "sad"), "mouth_wide": ("mouthstretch", "mouthwide", "wide"), "mouth_narrow": ("mouthpucker", "narrow", "pucker"),
             "cheek_puff": ("cheekpuff",), "AA": ("jawopen", "visemeaa", "aa", "ah", "a", "mouthopen"), "EE": ("visemee", "visemeee", "ee", "e"), "IH": ("visemeih", "visemei", "ih", "i"), "OH": ("visemeoh", "visemeo", "oh", "o"),
             "OO": ("visemeou", "visemeu", "oo", "ou", "u", "mouthfunnel"), "MBP": ("visemepp", "mbp", "m", "mouthclose"), "FV": ("visemeff", "fv", "ff", "f"), "TH": ("visemeth", "th"), "L": ("visemel", "visemenn", "l", "nn"), "SS": ("visemess", "ss", "s")}
    if faces is None:
        cand = [o for o in arm.children_recursive if o.type == "MESH" and o.data.shape_keys]
        faces = max(cand, key=lambda o: len(o.data.shape_keys.key_blocks), default=None)
    faces = bpy.data.objects.get(faces) if isinstance(faces, str) else faces
    if faces is not None:
        B = faces.data.shape_keys.key_blocks
        idx = {}
        for k in B[1:]:
            idx.setdefault(_plain(k.name), k.name)
        for want, words in known.items():
            for s_ in ("L", "R") if want in ("blink", "squint", "brow_up", "brow_down") else ("",):
                new = want + ("." + s_ if s_ else "")
                if new in B:
                    continue
                src = [idx[(w, x)] for w in words for x in ((s_,) if s_ else ("",)) if (w, x) in idx][:1] or [idx[(w, x)] for w in words[:2] for x in "LR" if not s_ and (w, x) in idx]
                if not src and s_:
                    src = [idx[(w, "")] for w in words if (w, "") in idx][:1]
                if src:   # a new key that is the sum of the old ones
                    base = np.empty(3 * len(faces.data.vertices), np.float32)
                    B[0].data.foreach_get("co", base)
                    P, q = base.copy(), base.copy()
                    for n in src:
                        B[n].data.foreach_get("co", q)
                        P += q - base
                    nk = faces.shape_key_add(name=new, from_mix=False)
                    nk.data.foreach_set("co", P)
                    nk.value = 0
        arm["astrid_faces"] = faces.name
    bpy.context.view_layer.update()
    return roles


# ------------------------------------------------------------------ is it whole?

KEYS = [k + e for k in ("blink", "squint", "brow_up", "brow_down") for e in (".L", ".R")] + ["smile", "frown", "mouth_wide", "mouth_narrow", "sneer", "cheek_puff", "AA", "EE", "IH", "OH", "OO", "MBP", "FV", "TH", "L", "SS"]


def check(who):
    """Measures a character and returns what is wrong with it, as sentences. An empty list is good."""
    arm = bpy.data.objects[who] if isinstance(who, str) else who
    bad, bones = [], arm.data.bones
    roles = json.loads(arm.get("astrid_roles", "{}"))
    H = arm.get("astrid_height", 0)
    bad += ["role %s points to the bone %r, which is not there" % (k, v) for k, v in roles.items() if v not in bones]
    miss = [r for r in ("hips", "chest", "head", "eyes") if r not in roles] + [r + x for r in ("hand", "elbow", "foot", "knee") for x in (".L", ".R") if (r + x in roles) != (r + (".R" if x == ".L" else ".L") in roles)]
    if miss:
        bad.append("no bone for: " + ", ".join(miss))
    if H <= 0:
        bad.append("astrid_height is missing")
    face = bpy.data.objects.get(arm.get("astrid_faces", ""))
    if face is None or not face.data.shape_keys:
        return bad + ["no mesh with a face: astrid_faces"]
    B = face.data.shape_keys.key_blocks
    miss = [k for k in KEYS if k not in B]
    if miss:
        bad.append("the face cannot do: " + ", ".join(miss))
    # an expression moves the face and nothing else
    if "head" in roles and face.vertex_groups:
        up = {b.name for b in bones[roles["head"]].children_recursive} | {roles["head"]}
        gi = {g.index for g in face.vertex_groups if g.name in up}
        w = np.array([sum(g.weight for g in v.groups if g.group in gi) for v in face.data.vertices])
        n = len(w)
        P0, P1 = np.empty(3 * n, np.float32), np.empty(3 * n, np.float32)
        B[0].data.foreach_get("co", P0)
        for k in B[1:]:
            k.data.foreach_get("co", P1)
            d = np.linalg.norm((P1 - P0).reshape(-1, 3), axis=1)
            if (w < .25).any() and d[w < .25].max() > .004 * H:
                bad.append("%s also moves the body, by %.1f percent of the height" % (k.name, 100 * d[w < .25].max() / H))
            if d.max() < .0015 * H and k.name in KEYS:
                bad.append("%s hardly moves anything" % k.name)
    # at rest every bone is where it was built
    keep = [(p, p.matrix_basis.copy()) for p in arm.pose.bones]
    for p, _ in keep:
        p.matrix_basis = Matrix()
    bpy.context.view_layer.update()
    for p, _ in keep:
        if p.bone.use_deform and (p.matrix.translation - p.bone.matrix_local.translation).length > .004 * max(H, .01):
            bad.append("the bone %s jumps at rest: pole or IK is wrong" % p.name)
    for p, m in keep:
        p.matrix_basis = m
    bpy.context.view_layer.update()
    for ob in [face] + list(arm.children_recursive):
        if ob.type == "MESH" and any(m.type == "ARMATURE" for m in ob.modifiers) and not ob.hide_render:
            names = {g.index for g in ob.vertex_groups if g.name in bones and bones[g.name].use_deform}
            loose = sum(1 for v in ob.data.vertices if sum(g.weight for g in v.groups if g.group in names) < .5)
            if loose:
                bad.append("%s: %d points hang on no bone" % (ob.name, loose))
    return list(dict.fromkeys(bad))


# ------------------------------------------------------------------ poses and sheets: to see what one has made

POSES = {  # angles in degrees: (forward, turn to its left, tilt to its left). hands: out, forward, up from the shoulder in arm lengths
    "stand": dict(hand=(.16, .06, -.95), curl=.30, hips=(0, 0, -.01)),
    "wave": dict(hand_L=(.42, .18, .62), palm_L=(0, -1, 0), curl_L=.05, hand_R=(.20, .10, -.93), head=(-4, 6, 9), chest=(-3, 4, 5), hips=(.10, 0, -.02), elbow_L=(1, .2, -.8),
                 keys=dict(smile=1, AA=.35, brow_up=.5)),
    "think": dict(hand_L="chin", fingers_L=(-.3, -.25, .9), palm_L=(.1, .85, .3), curl_L=.8, elbow_L=(.5, -.4, -1), hand_R=(-.44, .56, -.44), fingers_R=(1, -.1, .1), palm_R=(0, 1, .2), curl_R=.35,
                  elbow_R=(1, -.35, -.5), head=(4, -12, 8), chest=(4, 0, 0), hips=(-.12, 0, -.02), foot_L=(.02, .10, 0, 0), keys=dict(brow_up_L=.9, brow_down_R=.5, squint_R=.35, mouth_narrow=.4), look=(.35, .5)),
    "cheer": dict(hand=(.42, .10, .84), palm=(0, -1, .1), curl=1.0, elbow=(1, .3, -.2), head=(-14, 0, 0), chest=(-10, 0, 0), hips=(0, 0, .10), foot_L=(.10, .02, .16, 30), foot_R=(.06, -.06, .22, 38),
                  keys=dict(smile=1, AA=.9, brow_up=.9, squint=.35)),
    "sneak": dict(hips=(0, .05, -.30), chest=(26, -8, 0), spine=(18, 0, 0), head=(-34, 14, 0), hand=(.22, .62, -.15), palm=(0, -.5, -1), fingers=(0, -.8, .2), curl=.45, elbow=(.8, .6, -.7), foot_L=(.04, .52, .10, -14), foot_R=(.02, -.30, 0, 34),
                  keys=dict(brow_down=.4, squint=.5, smile=.5), look=(.5, 0)),
    "sad": dict(hand=(.12, .16, -.95), curl=.15, chest=(13, 0, 0), spine=(6, 0, 0), neck=(6, 0, 0), head=(9, 8, 7), hips=(0, 0, -.05), foot_L=(-.03, 0, 0, 0), keys=dict(brow_sad=1, frown=.8, squint=.2), look=(0, -.6)),
    "sit": dict(hips=(0, .0, -.56), hips_turn=(-8, 0, 0), chest=(10, 0, 0), foot=(.06, .62, 0, 0), hand=(.02, .62, -.62), palm=(0, .1, -1), fingers=(0, -1, -.2), curl=.2, head=(-4, -10, 0), keys=dict(smile=.7), look=(-.3, 0)),
    "run": dict(hips=(0, 0, -.06), chest=(16, 14, 0), spine=(8, 0, 0), head=(-12, -12, 0), hand_L=(.12, .62, -.34), hand_R=(.24, -.42, -.52), curl=1, elbow=(.5, 1, -.4), foot_L=(-.04, -.62, .34, 78), foot_R=(-.04, .66, .20, -20),
                keys=dict(smile=.6, IH=.6, brow_up=.3)),
    "crouch": dict(hips=(0, .12, -.68), chest=(24, 0, 0), spine=(16, 0, 0), head=(-26, 0, 0), hand=(.10, .55, -.70), curl=.3, elbow=(1, .2, 0), foot=(.10, .06, 0, 22), palm=(0, 0, -1), fingers=(0, -1, -.3)),
    "reach": dict(hand=(.10, .02, .995), palm=(0, -1, 0), curl=.0, foot=(0, .02, .05, 34), head=(-26, 0, 0), chest=(-12, 0, 0), hips=(0, 0, .06), elbow=(1, .5, 0), keys=dict(brow_up=1, OO=.6), look=(0, .8)),
    "angry": dict(hand=(.34, .02, -.62), curl=1, elbow=(1, .7, 0), fingers=(-.6, -.3, -.7), palm=(-.4, .8, 0), chest=(12, 0, 0), head=(6, 0, 0), foot=(.12, 0, 0, 0), hips=(0, 0, -.05), keys=dict(brow_down=1, frown=.7, sneer=.5, squint=.45)),
}


POSES4 = {  # on four legs: paws and feet as (out, forward, up, pitch), tail as (up, to its left)
    "sit": dict(hips=(0, -.02, -.60), hips_turn=(-36, 0, 0), chest=(6, 0, 0), neck=(20, 0, 0), head=(12, -14, 6), foot=(.16, .34, 0, 0), hand=(-.02, -.22, 0, 0), tail=(20, 40), keys=dict(smile=.6), look=(-.3, .1)),
    "bow": dict(hips=(0, 0, .02), hips_turn=(24, 0, 0), chest=(6, 0, 0), neck=(-26, 0, 0), head=(-14, 0, 10), hand=(.05, .42, 0, 0), tail=(70, 20), keys=dict(smile=1, AA=.7, brow_up=.6)),
    "howl": dict(neck=(-34, 0, 0), head=(-46, 0, 0), chest=(-6, 0, 0), tail=(-10, 0), keys=dict(OO=1, blink=.9, brow_sad=.6)),
    "sniff": dict(hips_turn=(10, 0, 0), neck=(30, 14, 0), head=(18, 10, 0), hand_L=(0, .20, 0, 0), hips=(0, .06, -.06), tail=(-15, -20), keys=dict(squint=.4, sneer=.3), look=(.3, -.4)),
    "trot": dict(hips=(0, 0, .04), hand_L=(0, .52, .22, 24), hand_R=(0, -.36, .06, 50), foot_L=(0, -.42, .06, 34), foot_R=(0, .34, .16, -14), head=(-4, 0, 0), tail=(35, 0), keys=dict(smile=.7, AA=.35)),
    "stalk": dict(hips=(0, .05, -.26), hips_turn=(4, 0, 0), chest=(4, 0, 0), neck=(22, 0, 0), head=(-14, 0, 0), hand_L=(0, .40, .0, 0), hand_R=(0, -.24, 0, 0), foot_L=(.04, -.22, 0, 0), foot_R=(.04, .22, 0, 0), tail=(-22, 0), keys=dict(brow_down=.8, squint=.4)),
    "ashamed": dict(hips=(0, 0, -.12), neck=(30, 16, 0), head=(20, 12, 14), tail=(-70, 0), keys=dict(brow_sad=1, frown=.7, lid_wide=.2), look=(-.4, .7)),
    "alarm": dict(hips=(0, -.06, .05), hips_turn=(-4, 0, 0), neck=(-16, 22, 0), head=(0, 22, 0), hand_L=(0, .06, .30, 50), tail=(45, 0), keys=dict(brow_up=1, lid_wide=1, OH=.4)),
}


def clear_pose(arm):
    for p in arm.pose.bones:
        p.matrix_basis = Matrix()
    face = bpy.data.objects.get(arm.get("astrid_faces", ""))
    if face and face.data.shape_keys:
        for k in face.data.shape_keys.key_blocks[1:]:
            if not k.name.startswith(("fix_", "blink_arc", "look_")):
                k.value = 0


def on_four(arm):
    r, B = json.loads(arm["astrid_roles"]), arm.data.bones
    return "hand.L" in r and "foot.L" in r and B[r["hand.L"]].head_local.z < .2 * arm["astrid_height"] and B[r["hand.L"]].head_local.y < B[r["foot.L"]].head_local.y - .15 * arm["astrid_height"]


def express(arm, **keys):
    """Sets the face: express(mia, smile=1, brow_up=.5, blink_L=1). Names without a side move both sides."""
    face = bpy.data.objects.get(arm.get("astrid_faces", ""))
    if face is None or not face.data.shape_keys:
        raise ValueError("%s has no face: astrid_faces names no mesh with shape keys" % arm.name)
    B = face.data.shape_keys.key_blocks
    for k, v in keys.items():
        n = k[:-2] + "." + k[-1] if k.endswith(("_L", "_R")) else k
        hit = [x for x in (n, n + ".L", n + ".R") if x in B]
        if not hit:
            raise ValueError("no expression %r. There are: %s" % (k, ", ".join(b.name for b in B[1:])))
        for x in hit:
            B[x].value = v


def pose(arm, name="stand", **more):
    """Puts a character into a pose: a name from POSES, or the same numbers by hand."""
    clear_pose(arm)
    four = on_four(arm)
    table = {**POSES4, "stand": {}} if four else POSES
    if name not in table:
        raise ValueError("no pose %r. There are: %s" % (name, ", ".join(table)))
    can = {k for q in [*POSES.values(), *POSES4.values()] for k in q} | {"squash", "look", "keys", "tail", "hips_turn"}
    can |= {k + e for k in ("hand", "elbow", "palm", "fingers", "curl", "foot") for e in ("", "_L", "_R")}
    if set(more) - can:
        raise ValueError("unknown: %s. There are: %s" % (", ".join(sorted(set(more) - can)), ", ".join(sorted(can))))
    P = {**table[name], **more}
    roles, pb, up = json.loads(arm["astrid_roles"]), arm.pose.bones, bpy.context.view_layer.update
    legs = [r for r in ("foot.L", "foot.R") + (("hand.L", "hand.R") if four else ()) if r in roles]
    leg = arm.data.bones[roles["hips"]].head_local.z
    rad = math.radians

    def turn(role, a):
        if role in roles:
            b = pb[roles[role]]
            R = b.bone.matrix_local.to_3x3()
            f, t, l = a
            W = Matrix.Rotation(rad(t), 3, "Z") @ Matrix.Rotation(rad(f), 3, "X") @ Matrix.Rotation(rad(-l), 3, "Y")
            at, _, big = b.matrix_basis.decompose()   # by matrix: foreign skeletons turn in quaternions
            b.matrix_basis = Matrix.LocRotScale(at, R.inverted() @ W @ R, big)

    def put(role, at, q=None):
        b = pb[roles[role]]
        M = (q or Matrix.Identity(3)) @ b.bone.matrix_local.to_3x3()
        b.matrix = Matrix.Translation(at) @ M.to_4x4()
    if "squash" in P and "root" in roles:   # below 1 flat and wide, above 1 long and thin, the volume stays
        q = P["squash"]
        pb[roles["root"]].scale = (q ** -.5, q ** -.5, q)
    if "hips" in P:
        x, y, z = P["hips"]
        b = pb[roles["hips"]]
        b.location = b.bone.matrix_local.to_3x3().inverted() @ Vector((x * leg, -y * leg, z * leg))
    turn("hips", P.get("hips_turn", (0, 0, 0)))
    for r in ("spine", "chest", "neck", "head"):
        turn(r, P.get(r, (0, 0, 0)))
    up()
    for r in legs:
        s = r[-1]
        a = P.get(r[:4] + "_" + s, P.get(r[:4]))
        if a:
            g = 1 if s == "L" else -1
            h = arm.data.bones[roles[r]].head_local
            put(r, h + Vector((a[0] * g, -a[1], a[2])) * leg, Matrix.Rotation(rad(a[3]), 3, "X"))
            if "toe." + s in roles and a[3] > 0:
                turn("toe." + s, (-min(a[3], 50) * (1 if a[2] < .1 else .3), 0, 0))
    tall, skin, face, chin = arm["astrid_height"], np.zeros((0, 3)), bpy.data.objects.get(arm.get("astrid_faces", "")), None
    if not four and face and "chest" in roles and "neck" in roles and len(face.data.vertices) > 9000:
        q = np.empty(3 * len(face.data.vertices), np.float32)
        face.data.shape_keys.reference_key.data.foreach_get("co", q)
        q = q.reshape(-1, 3)
        z0, z1 = (arm.data.bones[roles[k]].head_local.z for k in ("hips", "neck"))
        skin = q[(q[:, 2] > z0) & (q[:, 2] < z1) & (np.abs(q[:, 0]) < .10 * tall)]   # the trunk
        move = pb[roles["chest"]].head - pb[roles["chest"]].bone.head_local
        H, ez, hb = arm.get("astrid_head", tall / 6), arm.get("astrid_head_z", tall * .9), pb[roles["head"]]
        k = q[(np.abs(q[:, 0]) < .05 * H) & (np.abs(q[:, 2] - ez + .46 * H) < .05 * H)]
        if len(k):
            chin = hb.matrix @ hb.bone.matrix_local.inverted() @ Vector(k[k[:, 1].argmin()].tolist())
    if not four:
        for s, g in (("L", 1), ("R", -1)):
            if "hand." + s not in roles:
                continue
            get = lambda k, d=None: P.get(k + "_" + s, P.get(k, d))
            ctl = arm.data.bones[roles["hand." + s]]
            if get("hand") is None:
                continue
            lo = next((q for q in pb if any(c.type == "IK" and c.subtarget in pb and ctl in [pb[c.subtarget].bone, *pb[c.subtarget].bone.parent_recursive] for c in q.constraints)), None)
            if lo is None or lo.parent is None:
                print("pose: %s: no IK moves hand.%s, it stays where it is" % (arm.name, s))
                continue
            upb = lo.parent
            S = upb.head.copy()
            L = lo.bone.length + upb.bone.length
            at = get("hand")
            x, y, z = at if at != "chin" else (-.36, .44, .08)
            W = S + Vector((x * g, -y, z)) * L
            if at == "chin" and chin is not None:   # the knuckles touch the chin and leave the mouth free
                W = chin + Vector((.015 * g, -.004, -.078)) * tall
            if len(skin):   # a hand lies on a belly, not in it
                w_ = W - move
                near = skin[(np.abs(skin[:, 0] - w_.x) < .03 * tall) & (np.abs(skin[:, 2] - w_.z) < .035 * tall)]
                if at != "chin" and len(near) and near[:, 1].min() < w_.y + .065 * tall and w_.y < near[:, 1].max():
                    W.y = near[:, 1].min() - .065 * tall + move.y
            if (W - S).length > .995 * L:
                W = S + (W - S).normalized() * .995 * L
            e = get("elbow", (.35, .9, -.35))
            e = Vector((e[0] * g, e[1], e[2]))
            d = (W - S).normalized()
            e = (e - d * e.dot(d)).normalized()
            k = math.sqrt(max((L / 2) ** 2 - ((W - S).length / 2) ** 2, 0))
            E = (S + W) / 2 + e * k
            fore = (W - E).normalized()
            fi = get("fingers")
            fi = Vector((fi[0] * g, fi[1], fi[2])) if fi else fore
            pa = get("palm", (-1, 0, 0) if z < -.5 else (0, 0, -1))
            pa = Vector((pa[0] * g, pa[1], pa[2]))
            n = Vector(arm.get("astrid_palm." + s, (0, 0, -1)))
            r0 = (lo.bone.tail_local - lo.bone.head_local).normalized()
            q = Matrix(_basis(fi, pa).tolist()) @ Matrix(_basis(r0, n).tolist()).transposed()
            put("hand." + s, W, q)
            if "elbow." + s in roles:
                put("elbow." + s, E + e * .5 * L)
            c = get("curl", .2)
            if "fingers." + s in roles:
                pb[roles["fingers." + s]].matrix_basis = Matrix.Rotation(c * rad(78), 4, "X")
    if "tail" in P:
        t = sorted((k for k in roles if k.startswith("tail.")), key=lambda k: int(k[5:]))
        for k in t:
            turn(k, (P["tail"][0] / len(t) * 1.3, P["tail"][1] / len(t) * 1.3, 0))
    if "look" in P and "eyes" in roles:
        b = pb[roles["eyes"]]
        far = (b.bone.head_local - arm.data.bones[roles["head"]].head_local).length
        b.location = b.bone.matrix_local.to_3x3().inverted() @ Vector((P["look"][0] * far * .55, 0, P["look"][1] * far * .45))
    if P.get("keys") and face and face.data.shape_keys:   # a face from elsewhere may know less than the pose asks for
        B = face.data.shape_keys.key_blocks
        express(arm, **{k: v for k, v in P["keys"].items() if k in more.get("keys", ()) or any(x in B for x in (k, k + ".L", k[:-2] + "." + k[-1]))})
    up()


FACES = [("neutral", {}), ("happy", dict(smile=1, squint=.45, brow_up=.25)), ("laughing", dict(smile=1, AA=1, squint=.65, brow_up=.45)), ("sad", dict(frown=1, brow_sad=1, squint=.15, blink=.18)),
         ("furious", dict(brow_down=1, squint=.55, sneer=.8, SS=.45, frown=.7)), ("afraid", dict(brow_up=.5, brow_sad=1, lid_wide=1, EE=.8, frown=.7)), ("astonished", dict(brow_up=1, lid_wide=1, OH=1)),
         ("disgusted", dict(sneer=1, brow_down=.8, squint_L=1, squint_R=.5, frown=.9)), ("sly", dict(smile=.75, jaw_side=.9, brow_up_L=1, brow_down_R=.9, squint=.6, blink_R=.2)), ("asleep", dict(blink=1, mouth_narrow=.2)),
         ("kiss", dict(OO=1, blink_L=1, brow_up_R=.6)), ("puffed", dict(cheek_puff=1, brow_down=.5, lid_wide=.4)),
         ("AA", dict(AA=1)), ("EE", dict(EE=1)), ("OH", dict(OH=1)), ("OO", dict(OO=1)), ("MBP", dict(MBP=1)), ("FV", dict(FV=1)), ("tired", dict(blink=.5, brow_sad=.45, brow_down=.15, frown=.35, AA=.12)), ("L", dict(L=1))]


def sheet(who, path, what="turn", width=1280, samples=20, names=None, engine="CYCLES"):
    """One picture to judge a character by. what: turn, faces, poses, limits, or a list of pose names. Several characters: turn."""
    arms = [bpy.data.objects[a] if isinstance(a, str) else a for a in (who if isinstance(who, (list, tuple)) else [who])]
    if not isinstance(what, (list, tuple)) and what not in ("turn", "faces", "poses", "limits"):
        raise ValueError("what: %r. There are: turn, faces, poses, limits, or a list of poses" % what)
    lost = set(names or ()) - {n for n, _ in FACES}
    if lost:
        raise ValueError("no face %s. There are: %s" % (", ".join(sorted(lost)), ", ".join(n for n, _ in FACES)))
    for a in arms:
        if not any(o.type == "MESH" and not o.hide_render for o in a.children_recursive):
            raise ValueError("%s is a skeleton without a mesh under it: there is nothing to look at" % a.name)
    before = [_state(a) for a in arms]
    hidden = {o: o.hide_render for a in arms for o in [a] + list(a.children_recursive)}
    old = bpy.context.scene
    sc = bpy.data.scenes.new("sheet")
    made, still, own, back = [], [], [], None
    for a in arms:   # what is animated stands still for the picture and gets its action back
        for d in [a] + [o.data.shape_keys for o in a.children_recursive if o.type == "MESH" and o.data.shape_keys]:
            ad = d.animation_data
            if ad and (ad.action or ad.nla_tracks):
                still.append((ad, ad.action, ad.action_slot if ad.action else None, ad.use_nla))
                ad.action, ad.use_nla = None, False

    def obj(data, name="sheet"):
        o = bpy.data.objects.new(name, data)
        sc.collection.objects.link(o)
        made.append((o, data))
        return o
    try:
        for a in arms:
            for c in a.users_collection:
                if c.name not in sc.collection.children and c is not old.collection:
                    sc.collection.children.link(c)
        T = max(a["astrid_height"] * a.matrix_world.to_scale().z for a in arms)
        wo = bpy.data.worlds.new("sheet")
        own.append(wo)
        sc.world = wo
        wo.node_tree.nodes["Background"].inputs[0].default_value = (.11, .12, .145, 1)
        me = bpy.data.meshes.new("sheet floor")
        a = np.linspace(0, math.pi / 2, 9)
        prof = [(-9, 0), (4, 0)] + [(4 + 2 * math.sin(x), 2 - 2 * math.cos(x)) for x in a] + [(6, 12)]
        v = [(x, y * T, z * T) for y, z in prof for x in (-30 * T, 30 * T)]
        me.from_pydata(v, [], [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(prof) - 1)])
        me.shade_smooth()
        fm = plain_material("sheet floor", "#7E858F", .85)
        own.append(fm)
        me.materials.append(fm)
        floor = obj(me)
        cam = bpy.data.cameras.new("sheet")
        co = obj(cam)
        sc.camera = co
        rig = obj(None)

        def lamp(loc, e, size, col, z):
            l = bpy.data.lights.new("sheet", "AREA")
            l.energy, l.size, l.color = e * T * T, size * T, col
            o = obj(l)
            o.location = Vector(loc) * T
            o.rotation_euler = (Vector((0, 0, z)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
            o.parent = rig
        lamp((-1.3, -1.9, 1.75), 34, .9, (1, .93, .84), .6)
        lamp((2.0, -1.3, .9), 7, 1.5, (.78, .88, 1), .55)
        lamp((1.1, 1.6, 1.7), 42, .6, (1, .86, .72), .6)
        lamp((-1.4, 1.4, 1.2), 18, .6, (.8, .9, 1), .6)
        r = sc.render
        r.engine = engine
        if engine == "CYCLES":
            sc.cycles.samples, sc.cycles.use_denoising = samples, True
            back = _gpu()
            sc.cycles.device = "GPU" if back else "CPU"
        sc.view_settings.view_transform, sc.view_settings.look = "AgX", "AgX - Medium High Contrast"
        r.resolution_percentage = 100
        r.image_settings.file_format = "PNG"
        shots, said = [], []   # arm, pose, keys, yaw, target, distance, lens
        for arm in arms:
            t = arm["astrid_height"]
            roles = json.loads(arm["astrid_roles"])
            hb = arm.data.bones[roles["head"]]
            boxes = np.array([(arm.matrix_world.inverted() @ o.matrix_world @ Vector(c))[:] for o in arm.children_recursive if o.type == "MESH" and not o.hide_render for c in o.bound_box])
            pts = np.stack([boxes.min(0), boxes.max(0)])
            top = max([t] + [(o.matrix_world @ Vector(c)).z - arm.matrix_world.translation.z for o in arm.children_recursive if o.type == "MESH" and not o.hide_render for c in o.bound_box])
            size = max(np.ptp(pts[:, 0]) * 1.30, np.ptp(pts[:, 1]) * 1.36, top)
            my = float(pts[:, 1].max() + pts[:, 1].min()) / 2 if np.ptp(pts[:, 1]) > t else 0.0
            hh = arm.get("astrid_head", t / 6)
            ec = Vector((0, hb.head_local.y, arm.get("astrid_head_z", hb.head_local.z + .4 * hh)))
            if what == "turn":
                shots += [(arm, None, {}, y, Vector((0, my, top * .5)), size * 3.05, 70) for y in (0, 40, 90, 180)]
                said += [arm.name]
            elif what == "faces":
                shots += [(arm, None, k, 14 if i % 2 else -10, ec, hh * (4.9 if "ear.L" not in roles else 5.7), 95) for i, (n, k) in enumerate(FACES) if not names or n in names]
                said += [n for n, _ in FACES if not names or n in names]
            else:
                l = [p for p in (POSES4 if on_four(arm) else POSES) if p != "stand"][:10] if what == "poses" else what if isinstance(what, (list, tuple)) else ["reach", "crouch", "cheer", "sit", "run"]
                shots += [(arm, p, {}, 28, Vector((0, my, top * .55)), size * 3.55, 70) for p in l]
                said += l
        many = len(shots)
        cols = {"turn": 4, "faces": 5}.get(what if isinstance(what, str) else "", 5)
        cols = min(cols, many)
        w = width // cols
        h = int(w * (1.0 if what == "faces" else 1.38))
        cam.sensor_fit = "VERTICAL" if h > w else "HORIZONTAL"
        r.resolution_x, r.resolution_y = w, h
        rows = (many + cols - 1) // cols
        out = np.full((rows * h, cols * w, 4), (.16, .17, .19, 1), np.float32)
        tmp = bpy.app.tempdir + "sheet.png"
        for i, (arm, p, k, yaw, at, dist, lens) in enumerate(shots):
            for a in arms:
                for o in a.children_recursive:
                    o.hide_render = hidden[o] if a is arm else True
            with bpy.context.temp_override(scene=sc, view_layer=sc.view_layers[0]):
                if p:
                    pose(arm, p)
                else:
                    clear_pose(arm)
                    if k:
                        express(arm, **k)
            M = arm.matrix_world
            cam.lens = lens
            y = math.radians(yaw)
            c = M @ at
            co.location = c + M.to_3x3() @ Vector((math.sin(y), -math.cos(y), .05)) * dist
            co.rotation_euler = (c - co.location).to_track_quat("-Z", "Y").to_euler()
            cam.dof.use_dof = False
            rig.location = M.translation
            rig.rotation_euler.z = M.to_euler().z
            floor.location, floor.rotation_euler.z = M.translation, M.to_euler().z + y
            r.filepath = tmp
            bpy.ops.render.render(write_still=True, scene=sc.name)
            im = bpy.data.images.load(tmp)
            b = np.empty(w * h * 4, np.float32)
            im.pixels.foreach_get(b)
            bpy.data.images.remove(im)
            q, c_ = divmod(i, cols)
            out[(rows - 1 - q) * h:(rows - q) * h, c_ * w:(c_ + 1) * w] = b.reshape(h, w, 4)
        im = bpy.data.images.new("sheet", cols * w, rows * h)
        im.pixels.foreach_set(out.ravel())
        im.filepath_raw, im.file_format = path, "PNG"
        im.save()
        bpy.data.images.remove(im)
        row = 1 if what == "turn" else cols
        print("sheet:", " / ".join(", ".join(said[i:i + row]) for i in range(0, len(said), row)))   # which picture is which
    finally:
        for f in before:
            f()
        for o, h in hidden.items():
            o.hide_render = h
        if back:
            back()
        for ad, act, slot, nla in still:
            ad.action = act
            if slot:
                ad.action_slot = slot
            ad.use_nla = nla
        bpy.data.scenes.remove(sc)
        for o, d in made:
            bpy.data.objects.remove(o)
            if d is not None and d.users == 0:
                getattr(bpy.data, {"Mesh": "meshes", "Camera": "cameras", "AreaLight": "lights"}[type(d).__name__]).remove(d)
        bpy.data.batch_remove(own)
        bpy.context.view_layer.update()
    return path


def _state(arm):
    """Remembers pose and face. Returns the function that brings them back."""
    pose_ = [(p, p.matrix_basis.copy()) for p in arm.pose.bones]
    face = bpy.data.objects.get(arm.get("astrid_faces", ""))
    keys = [(k, k.value) for k in face.data.shape_keys.key_blocks[1:] if not k.name.startswith(("fix_", "blink_arc", "look_"))] if face and face.data.shape_keys else []

    def back():
        for p, m in pose_:
            p.matrix_basis = m
        for k, v in keys:
            k.value = v
    return back


def _gpu():
    """Switches Cycles to the graphics card, if there is one. Returns the function that restores what the person had chosen."""
    try:
        p = bpy.context.preferences.addons["cycles"].preferences
        was, use = p.compute_device_type, {(d.type, d.id): d.use for d in p.devices}

        def back():
            p.compute_device_type = was
            for d in p.devices:
                d.use = use.get((d.type, d.id), d.use)
        for kind in ("OPTIX", "CUDA"):
            p.compute_device_type = kind
            p.get_devices()
            if any(d.type == kind for d in p.devices):
                for d in p.devices:
                    d.use = d.type == kind
                return back
        back()
    except Exception:
        pass
    return None
