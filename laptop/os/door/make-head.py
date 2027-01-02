#!/usr/bin/env python3
"""Makes head.png, the head that the lock looks for (Head.qml, shaders/tiles.vert): make-head.py MPFB/data head.png

The head is MakeHuman's base mesh, released as CC0 (see the first lines of its base.obj), in the middle between its women and men from three parts of the world. So it is nobody.
Each tile of the lock is one small face of it. head.png has six pictures of 128 x 152 above each other, one point for each tile: its place (coarse, fine), its two sides, which way it looks, and how open it lies, from where on the way of the camera it is seen and until where."""
import gzip, sys
import numpy as np
from PIL import Image
N, M = (128, 152), 128 * 152
WAY = lambda s: (np.radians(84 * (1 - s) ** 1.0), np.radians(-34 * (1 - s)))        # the camera: 0 above, 1 in front. tiles.vert has the same two lines

def load(d):
    v, f, g = [], [], ''
    for l in open(f'{d}/3dobjs/base.obj'):
        if l.startswith('v '): v.append([float(x) for x in l.split()[1:4]])
        elif l.startswith('g '): g = l.split()[1]
        elif l.startswith('f ') and g in ('body', 'helper-l-eye', 'helper-r-eye'): f.append([int(p.split('/')[0]) - 1 for p in l.split()[1:]] + [g != 'body'])
    v, f = np.array(v), np.array(f); m = f'{d}/targets/macrodetails/'
    for w, names in ((1 / 6, [f'{r}-{s}-young' for r in ('african', 'asian', 'caucasian') for s in ('female', 'male')]), (1 / 2, [f'universal-{s}-young-averagemuscle-averageweight' for s in ('female', 'male')])):
        for n in names:
            for l in gzip.open(f'{m}{n}.target.gz', 'rt'):
                if l.strip() and l[0] != '#': i, *x = l.split(); v[int(i)] += w * np.array([float(a) for a in x])
    return v, f[:, :4], f[:, 4].astype(bool)

def finer(v, f, eye):
    """Catmull and Clark, once: four faces out of each, and round."""
    mid = v[f].mean(1); pairs = np.sort(np.stack([f, np.roll(f, -1, 1)], 2).reshape(-1, 2), 1); e, back, often = np.unique(pairs, axis=0, return_inverse=True, return_counts=True); back = back.reshape(-1)
    near = np.zeros((len(e), 3)); np.add.at(near, back, np.repeat(mid, 4, 0)); half = v[e].mean(1); edge = np.where(often[:, None] == 2, (near / 2 + half) / 2, half)
    n = np.bincount(f.reshape(-1), minlength=len(v)); F = np.zeros_like(v); np.add.at(F, f.reshape(-1), np.repeat(mid, 4, 0)); m = np.bincount(e.reshape(-1), minlength=len(v)); R = np.zeros_like(v); np.add.at(R, e.reshape(-1), np.repeat(half, 2, 0))
    rim = np.zeros(len(v), bool); rim[e[often != 2].reshape(-1)] = True; k = np.maximum(n, 1)[:, None]; new = np.where((rim | (n == 0))[:, None], v, (F / k + 2 * R / np.maximum(m, 1)[:, None] + (k - 3) * v) / k)
    a = len(v); b = a + len(e); E = a + back.reshape(-1, 4); c = b + np.arange(len(f)); return np.concatenate([new, edge, mid]), np.stack([np.stack([f[:, i], E[:, i], c, E[:, i - 1]], 1) for i in range(4)], 1).reshape(-1, 4), np.repeat(eye, 4)

def seen(points, dense, to, up=(0, 1, 0), fine=.022, slack=.035):
    """Which of these points does nothing stand before, looked at from that side."""
    to = np.array(to, float); to /= np.linalg.norm(to); x = np.cross(up, to); x /= np.linalg.norm(x) or 1; y = np.cross(to, x)
    at = lambda p: [np.clip(np.floor(p @ a / fine).astype(int) + 300, 0, 599) for a in (x, y)]; z = np.full((600, 600), -9.); i, j = at(dense); np.maximum.at(z, (i, j), dense @ to); i, j = at(points); return points @ to > z[i, j] - slack

def sides(v, f):
    q = v[f]; a, b = (q[:, 1] + q[:, 2] - q[:, 0] - q[:, 3]) / 2, (q[:, 2] + q[:, 3] - q[:, 0] - q[:, 1]) / 2; n = np.cross(a, b); return q, q.mean(1), a, b, n / np.maximum(np.linalg.norm(n, axis=1), 1e-9)[:, None]

def main(data, out):
    v, f, eye = load(data); k = v[f][:, :, 1].min(1) > 4.6; v, f, eye = finer(v, f[k], eye[k])
    ball = v[np.unique(f[eye])]; l, r = ball[ball[:, 0] > 0].mean(0), ball[ball[:, 0] < 0].mean(0); v = (v - (l + r) / 2) * [1, -1, 1] / (l[0] - r[0])        # in eye distances, from between the eyes: x right, y down, z to the front
    v2, f2, eye2 = finer(v, f, eye); q, c, a, b, n = sides(v, f); sign = np.sign(((c - [0, 0, -1]) * n).sum(1).mean())
    dense = np.concatenate([v2[f2].mean(1), v2[np.unique(f2)], *(v2[f2] * .5 + v2[f2].mean(1)[:, None] * .5).transpose(1, 0, 2)]); steps = np.linspace(0, 1, 29); rnd = np.random.default_rng(4)
    def way(c, n):        # from where until where on the way of the camera nothing stands before it. What only looks away is for the shader
        best, free, run, since, first, last, ever = np.full(len(c), -1), 0, np.full(len(c), -1), np.zeros(len(c), int), np.zeros(len(c)), np.zeros(len(c)), np.zeros(len(c), bool)
        for i, s in enumerate(steps):
            up, side = WAY(s); to = np.array([np.sin(side) * np.cos(up), -np.sin(up), np.cos(side) * np.cos(up)]); face = n @ to; ok = seen(c, dense, to, (0, -1, 0), slack=.04 + .2 * (1 - np.clip(face, 0, 1))); ever |= ok & (face > .05); free = ok | (face < .05)
            since = np.where(free, np.where(run < 0, i, since), 0); run = np.where(free, np.maximum(run, 0) + (ok & (face > .05)), -1); better = run >= np.maximum(best, 0); best = np.where(better, run, best); first = np.where(better, since, first); last = np.where(better, i, last)
        return ever, first, last
    ever, *_ = way(c, n * sign); i = np.flatnonzero(ever & (c[:, 1] < 3.1) & (rnd.random(len(c)) > np.clip((c[:, 1] - 2.15) / .9, 0, 1) ** 1.3))
    # the largest ones in four, until nearly every tile has a face. A few hundred stay free and float around it
    big = (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1))[i]; much = (M - 700 - len(i)) // 3; cut = np.zeros(len(i), bool); cut[np.argsort(-big)[:much]] = True; whole, parts = i[~cut], (i[cut][:, None] * 4 + np.arange(4)).reshape(-1)
    _, c2, a2, b2, n2 = sides(v2, f2); c, a, b, n, eye = (np.concatenate([x[whole], y[parts]]) for x, y in ((c, c2), (a, a2), (b, b2), (n, n2), (eye, eye2))); n = n * sign; ever, first, last = way(c, n)
    # how open it lies: light from everywhere, more of it from above and from the front
    d = rnd.normal(size=(260, 3)); d /= np.linalg.norm(d, axis=1)[:, None]; light, all_ = np.zeros(len(c)), np.zeros(len(c))
    for to in d: k = np.maximum(0, n @ to); w = 1 + .5 * to[2] - .4 * to[1]; light += w * k * seen(c, dense, to, (0, 1, .01), slack=.05); all_ += w * k
    open_ = light / np.maximum(all_, 1e-9)
    # the iris and the pupil
    o = c - np.where(c[:, :1] > 0, .5, -.5) * [[1, 0, 0]]; o /= np.linalg.norm(o, axis=1)[:, None]; open_ = np.where(eye, np.where(o[:, 2] > .955, .05, np.where(o[:, 2] > .80, .34, 1.)) * np.maximum(open_, .5), open_)
    # each to the tile that lies nearest where it is in the picture: so the head melts into the face in front of the camera, and keeps its colors
    full = np.concatenate([np.arange(len(c)), np.full(M - len(c), -1)]); p = np.where(full[:, None] >= 0, c[full][:, :2], rnd.random((M, 2)) * [5.2, 5.6] - [2.6, 2.3]); order = np.argsort(p[:, 0], kind='stable').reshape(N[0], N[1]); order = np.take_along_axis(order, np.argsort(p[order, 1], axis=1, kind='stable'), 1); tile = full[order.T.reshape(-1)]; ok = tile >= 0
    pic = np.zeros((6, M, 3), np.uint8); place = np.round(np.clip((c[tile] + 4) / 8, 0, 1) * 65535).astype(int); pic[0], pic[1] = place >> 8, place & 255; half = lambda x: np.round(np.clip(x / .25 * .5 + .5, 0, 1) * 255); pic[2], pic[3], pic[4] = half(a[tile]), half(b[tile]), np.round((n[tile] * .5 + .5) * 255); pic[5] = np.round(np.stack([open_[tile], first[tile] / 28, last[tile] / 28], 1) * 255); pic[:, ~ok] = 0; pic[5][~ok] = (0, 255, 0)
    Image.fromarray(pic.reshape(N[1] * 6, N[0], 3)).save(out, optimize=True); print(len(c), 'faces for', M, 'tiles; sides at most', round(float(max(np.abs(a).max(), np.abs(b).max())), 3))
if __name__ == '__main__': main(*sys.argv[1:3])
