"""The things themselves. Some are made by hand, so that one knows them at once: a cherry tree, a cello. The others are invented from a seed, in nine families, and there is no end to them. Each gets a source of chance and gives a Cloud (forms.py)"""
from forms import *

# ---- what grows
def tree(R, bark=('#8a5a44', '#c08a6c'), leaf=('#f07fae', '#ffd3e4'), fall='#f7b4cd'):
    """The trunk leans a little, each branch parts in two or three, and the ends carry the blossom"""
    c = Cloud(R); c.sway = .03; bark, leaf, fall = tuple(map(color, bark)), tuple(map(color, leaf)), color(fall); ends = []; rods = []
    def grow(at, d, long, r, level):
        for _ in range(2 if level else 3):        # a branch is no straight stick
            to = add(at, d, long / (2 if level else 3)); r2 = r * (.84 if level else .88); rods.append((at, to, r, r2)); at, r = to, r2; d = unit(add(unit(add(d, ball(R), .16 if level else .10)), (0, 1, 0), .06))
        if level >= 2 and at[1] > .36: ends.append((at, level))
        if level == 4: return
        n, w = 3 if level < 2 or R.random() < .3 else 2, R.uniform(0, tau); u, v = sides(d)
        for i in range(n):
            a = w + i * tau / n + R.uniform(-.35, .35); lean = R.uniform(.55, .95) if level < 2 else R.uniform(.4, .8); e = unit(add(tuple(x * cos(lean) for x in d), add(tuple(x * cos(a) for x in u), v, sin(a)), sin(lean))); grow(at, unit((e[0], e[1] * .8 + .1, e[2])), long * R.uniform(.62, .78), r * .68, level + 1)
    grow((0, 0, 0), unit((R.uniform(-.14, .14), 1, R.uniform(-.1, .1))), .30, .05, 0)
    for i in range(5): w = i * tau / 5 + R.random(); rods.append(((0, .05, 0), (cos(w) * .11, 0, sin(w) * .11), .03, .008))        # roots
    area = sum((x[2] + x[3]) * math.dist(x[0], x[1]) for x in rods)
    for a, b, ra, rb in rods: c.rod(a, b, ra, rb, bark[0], 20 + int(10000 * (ra + rb) * math.dist(a, b) / area), bark[1])
    mid = tuple(sum(p[i] for p, _ in ends) / len(ends) for i in range(3)); mid = (mid[0], mid[1] - .1, mid[2]); sizes = [R.uniform(.06, .125) * (1 if l > 2 else .8) for _, l in ends]; all = sum(r * r for r in sizes)
    for (p, _), r in zip(ends, sizes): c.puff(p, r, leaf[0], leaf[1], int(32000 * r * r / all), mid=mid)
    for _ in range(2600): w, r = R.uniform(0, tau), sqrt(R.random()) * .5; c.put((cos(w) * r + .04, .002 + .008 * R.random(), sin(w) * r), (0, 1, 0), mix(tuple(x * .4 for x in fall), tuple(x * .8 for x in fall), R.random() ** 2))        # what has fallen lies around it
    for _ in range(420): p, _ = R.choice(ends); c.put(add(p, ball(R), .1), (0, 1, 0), mix(leaf[0], leaf[1], R.random()), PETAL)
    return c
def flower(R, colors=None):
    """One open blossom that leans to who looks: three rings of petals, each with a dark heart and a light edge, and dust that leaves it"""
    c = Cloud(R); a, b, heart = (color(x) for x in colors or R.choice([('#9a6cff', '#e3d2ff', '#ffd98a'), ('#ff6f91', '#ffd9e2', '#ffe08a'), ('#4f9bff', '#d5e8ff', '#fff0b0'), ('#ff8a5c', '#ffe3cf', '#fff0b0'), ('#e8ecf6', '#ffffff', '#ffc94a')]))
    c.sway, c.loose, c.front = .03, .8, 0; dark = mix(a, (20, 10, 40), .55); head = (0, .66, 0); lean = (R.uniform(42, 52), 0, R.uniform(-10, 10)); start = R.uniform(0, tau)
    for n, open_, long, wide in (R.randint(7, 9), 1.28, .36, .15), (R.randint(6, 7), .92, .30, .135), (5, .5, .20, .10):
        start += .4
        for k in range(n):
            w, o, curl = start + k * tau / n + R.uniform(-.06, .06), open_ + R.uniform(-.07, .07), R.uniform(.05, .11)
            for _ in range(2000):
                t, z = sqrt(R.random()), R.uniform(-1, 1); half = wide * sin(pi * min(1, t ** .75 * .93 + .03)) ** .8; r, y = long * t * sin(o), long * t * cos(o) + curl * (z * z * .6 - t * t * .5); out, side = (cos(w), 0, sin(w)), (-sin(w), 0, cos(w))
                p = add(add((0, y, 0), out, r), side, half * z); rim = max(abs(z) ** 5, t ** 9); ink = mix(mix(dark, a, min(1, t * 1.8)), b, min(1, rim + .25 * t + (.25 if abs(z) < .07 else 0))); d = unit(add(add((0, sin(o), 0), out, -cos(o) * .8), side, -z * .7)); c.put(add(head, turned(p, lean)), turned(d, lean), ink, LEAF, loose=.05 + .6 * (R.random() < .1 * t))
    for _ in range(1500): p = ball(R); c.put(add(head, turned((p[0] * .055, .05 + p[1] * .035, p[2] * .055), lean)), turned(p, lean), heart, LEAF)
    green, pale = color('#4d8f5b'), color('#9fd08e'); foot = (R.uniform(-.08, .08), 0, 0)
    for i in range(10): t, s = i / 10, (i + 1) / 10; at = lambda t: (foot[0] * (1 - t) + .05 * sin(t * pi), .64 * t, 0); c.rod(at(t), at(s), .012, .012, green, 160, pale, kind=LEAF)
    for g in (-1, 1):
        y0, long = R.uniform(.04, .2), R.uniform(.26, .36)
        for _ in range(1700): t, z = R.random(), R.uniform(-1, 1); c.put((foot[0] + g * long * t * .8, y0 + long * (1.1 * t - .55 * t * t), z * .055 * sin(pi * min(1, t + .04))), unit((-g * .5, 1, z * .6)), mix(green, pale, .8 if abs(z) < .1 else t * .6), LEAF)
    return c
# ---- what plays. The outline of a cello, one side of it from the foot up
SIDE = [(0, 0), (.20, .01), (.36, .06), (.44, .15), (.45, .25), (.40, .34), (.32, .40), (.27, .46), (.265, .53), (.30, .59), (.34, .63), (.36, .72), (.33, .84), (.24, .94), (.10, .985), (0, 1)]
def cello(R):
    wood, edge = R.choice([('#a8552a', '#d98a4c'), ('#8f3f24', '#c9733f'), ('#b87333', '#e6ad6a')]); o = SIDE + [(-x, y) for x, y in reversed(SIDE[1:-1])]; dark, gold = '#3a2a24', '#e2bd6c'; L = [(x * .9, y * .92 + .04) for x, y in o]
    parts = [['plate', edge, (0, .10, 0), (.50, .56, .10), (0, 0, 0), {'outline': o, 'to': wood}], ['plate', edge, (0, .11, .052), (.46, .54, .016), (0, 0, 0), {'outline': L, 'much': 1.4}], ['box', dark, (0, .71, .075), (.034, .46, .022)], ['tube', wood, (0, 0, 0), (1, 1, 1), (0, 0, 0), {'path': [(0, .62, .03), (0, .92, .05), (0, .985, .04), (0, 1.01, .015), (0, .995, -.01)], 'r': [.026, .020]}],
        ['box', dark, (0, .20, .075), (.05, .16, .02)], ['box', gold, (0, .335, .085), (.12, .05, .012)], ['cyl', gold, (0, .05, 0), (.012, .12, .012)]]
    for s in (-1, 1): parts += [['tube', dark, (0, 0, 0), (1, 1, 1), (0, 0, 0), {'path': [(s * .075, .29, .064), (s * .10, .32, .064), (s * .085, .36, .064), (s * .10, .40, .064), (s * .075, .43, .064)], 'r': [.006, .006], 'much': 3}]] + [['cyl', dark, (s * .04, .90 + .035 * i, .04), (.05, .012, .012), (0, 0, 90)] for i in range(2)]
    for i in range(4): x = (i - 1.5) * .009; parts.append(['tube', '#f4ead0', (0, 0, 0), (1, 1, 1), (0, 0, 0), {'path': [(x * 1.3, .26, .09), (x * 1.5, .36, .105), (x, .93, .068)], 'r': [.0022, .0018], 'much': 3}])
    parts += [['tube', '#c98a52', (0, 0, 0), (1, 1, 1), (0, 0, 0), {'path': [(-.42, .405, .15), (.0, .435, .158), (.42, .475, .15)], 'r': [.007, .005], 'move': 1, 'much': 2}], ['tube', '#fff6e0', (0, 0, 0), (1, 1, 1), (0, 0, 0), {'path': [(-.42, .39, .128), (.42, .46, .128)], 'r': [.004, .004], 'move': 1, 'much': 2}], ['box', dark, (-.40, .395, .14), (.04, .03, .03), (0, 0, 5), {'move': 1}]]
    c = build(Cloud(R), parts); c.front = .35; c.moves = [move((0, 0, 0), (.995, .083, 0), R.uniform(.7, 1.1), push=.20)]; return c
def piano(R):
    wood, shine = R.choice([('#4a5068', '#8f97b5'), ('#7a3f2a', '#c27a50'), ('#c9c4ba', '#fffaf0')]); o = [(-.5, 0), (.5, 0), (.5, .30), (.46, .42), (.34, .50), (.22, .60), (.14, .74), (.03, .88), (-.16, .95), (-.36, .92), (-.47, .80), (-.5, .60)]
    parts = [['plate', shine, (0, .44, .36), (1.05, 1.05, .13), (-90, 0, 0), {'outline': o, 'to': wood}], ['plate', '#b08a4a', (0, .512, .33), (.96, .96, .006), (-90, 0, 0), {'outline': o, 'to': '#e2bd6c'}]]
    lid = lambda x, y: turned((x * 1.05, 0, -y * 1.05), (0, 0, 0)); a = 36 * pi / 180        # it opens about its long straight side, on the left
    parts.append(['face', shine, (0, 0, 0), (1, 1, 1), (0, 0, 0), {'corners': [(-.525 + (x + .5) * 1.05 * cos(a), .515 + (x + .5) * 1.05 * sin(a), .20 - y * 1.05) for x, y in [(-.5, 0), (.5, 0), (.5, .15), (.46, .27), (.34, .35), (.22, .45), (.14, .59), (.03, .73), (-.16, .80), (-.36, .77), (-.47, .65), (-.5, .45)]], 'to': wood}])
    parts += [['tube', wood, (0, 0, 0), (1, 1, 1), (0, 0, 0), {'path': [(.40, .5, .16), (.30, 1.08, .10)], 'r': [.006, .006]}], ['box', wood, (0, .425, .43), (1.05, .05, .17)], ['box', shine, (0, .60, .29), (.50, .17, .012), (-14, 0, 0), {'to': wood}], ['box', '#fbf7ec', (.06, .61, .30), (.22, .13, .004), (-14, 0, 0), {'much': 1.5}]]
    for x, z in ((-.44, .38), (.44, .38), (-.12, -.48)): parts += [['cone', shine, (x, .19, z), (.085, .42, .085), (180, 0, 0), {'to': wood}], ['ball', '#e2bd6c', (x, .015, z), (.03, .03, .03)]]
    for i in range(28): parts.append(['box', '#fffdf6', (-.472 + i * .035, .462, .445), (.031, .02, .13), (0, 0, 0), {'move': 1, 'phase': 1 + (i * 97) % 250, 'much': 2}])
    for i in range(28): i % 7 in (2, 6) or parts.append(['box', '#2c2f3a', (-.4545 + i * .035, .478, .42), (.017, .02, .08), (0, 0, 0), {'move': 1, 'phase': 1 + (i * 61) % 250, 'much': 3}])
    parts += [['box', wood, (0, .27, .78), (.36, .05, .17)]] + [['cyl', wood, (x, .13, z), (.02, .25, .02)] for x in (-.15, .15) for z in (.72, .84)]
    c = build(Cloud(R), parts); c.moves = [move((0, 0, 0), (0, -1, 0), R.uniform(1.3, 1.9), push=.016)]; c.front = -.45; return c
def gramophone(R):
    horn, inside = R.choice([('#e2bd6c', '#fff0c0'), ('#d97c8c', '#ffd3d9'), ('#62b0a8', '#c8f0ea')]); flare = [(.022, 0), (.030, .15), (.045, .32), (.075, .5), (.125, .68), (.20, .84), (.30, .95), (.36, 1)]
    parts = [['box', '#9a5a38', (0, .11, 0), (.52, .17, .52), (0, 0, 0), {'to': '#6b3a24'}], ['box', '#c98a52', (0, .025, 0), (.58, .05, .58)], ['box', '#c98a52', (0, .205, 0), (.56, .025, .56)], ['cyl', '#3c4152', (0, .235, 0), (.46, .012, .46), (0, 0, 0), {'move': 1, 'to': '#6a7188'}], ['cyl', horn, (0, .244, 0), (.15, .008, .15), (0, 0, 0), {'move': 1, 'much': 3}]]
    for i in range(3): w = i * tau / 3; parts.append(['box', '#a9b2cc', (cos(w) * .15, .244, sin(w) * .15), (.13, .003, .012), (0, -w * 180 / pi, 0), {'move': 1, 'much': 5}])        # what glints on the record, so that one sees it turn
    parts += [['lathe', horn, (-.17, .50, -.10), (1, .62, 1), (38, 0, -30), {'profile': flare, 'to': inside}], ['tube', '#d9c08a', (0, 0, 0), (1, 1, 1), (0, 0, 0), {'path': [(-.20, .22, -.20), (-.23, .40, -.20), (-.20, .49, -.14), (-.14, .50, -.10)], 'r': [.018, .022]}], ['tube', '#d9c08a', (0, 0, 0), (1, 1, 1), (0, 0, 0), {'path': [(-.17, .47, -.08), (-.08, .36, .0), (.02, .28, .07), (.07, .262, .09)], 'r': [.014, .008]}], ['cyl', '#e6e9ef', (.08, .27, .095), (.05, .02, .05), (70, 0, 30)],
        ['tube', '#d9c08a', (0, 0, 0), (1, 1, 1), (0, 0, 0), {'path': [(.26, .12, 0), (.33, .12, 0), (.33, .12, 0.001)], 'r': [.008, .008]}], ['tube', '#d9c08a', (.33, .12, 0), (1, 1, 1), (0, 0, 0), {'path': [(0, 0, 0), (0, .09, 0), (.05, .09, 0)], 'r': [.008, .01], 'move': 2}]]
    c = build(Cloud(R), parts); c.moves = [move((0, .235, 0), (0, 1, 0), -1.1), move((.33, .12, 0), (1, 0, 0), .8)]; c.front = .5; return c

# ---- what hangs, flies or turns
def lantern(R):
    a, b = R.choice([('#e0483e', '#ff9a72'), ('#f0a860', '#ffe3b0'), ('#e8799a', '#ffd3df')]); ribs = [(.02 + .30 * sin(pi * (.12 + .76 * i / 24)) ** .7 * (1 - .035 * (i % 2)), i / 24) for i in range(25)]; n = R.randint(1, 3); c = Cloud(R); parts = []
    for i in range(n):
        x, s, h = [(0, 1, .0), (-.46, .72, .26), (.44, .62, .12)][i]; k = lambda q: (x + q[0] * s, h + q[1] * s, q[2] * s); more = {'move': i + 1}
        parts += [['lathe', a, k((0, .24, 0)), (s, .56 * s, s), (0, 0, 0), {'profile': ribs, 'to': b, **more}], ['cyl', '#3a2a24', k((0, .235, 0)), (.24 * s, .03 * s, 1), (0, 0, 0), more], ['cyl', '#3a2a24', k((0, .81, 0)), (.24 * s, .03 * s, 1), (0, 0, 0), more], ['tube', '#e2bd6c', k((0, .82, 0)), (1, 1, 1), (0, 0, 0), {'path': [(0, 0, 0), (0, 1.02 - k((0, .82, 0))[1], 0)], 'r': [.004, .004], 'much': 3, **more}]] + [['tube', '#e2bd6c', k((0, 0, 0)), (1, 1, 1), (0, 0, 0), {'path': [(0, .22 * s, 0), (j * .012 * s, .03 * s, (j % 2) * .01)], 'r': [.004, .002], 'much': 2, **more}] for j in (-2, -1, 0, 1, 2)]
        c.moves.append(move((x, 1.02, 0), (.3, 0, .95), R.uniform(.5, .8), swing=3.5))
    c.front = 0; return build(c, parts)
def crane(R):
    a, b = R.choice([('#f4f1ea', '#c9d2e6'), ('#f2a7c3', '#fff0f5'), ('#e2bd6c', '#fff3d0'), ('#9fc3f0', '#eef6ff')]); f = lambda *p, **m: ['face', a, (0, 0, 0), (1, 1, 1), (0, 0, 0), {'corners': list(p), 'to': b, **m}]
    parts = []
    for s in (-1, 1): parts += [f((.02, .34, s * .02), (.20, .50, s * .03), (.10, .92, s * .66), (-.24, .56, s * .03), move=1 if s > 0 else 2, much=1.3), f((.20, .54, 0), (0, .30, s * .09), (-.20, .54, 0)), f((.13, .44, s * .035), (.47, .86, 0), (.43, .80, 0), (.05, .36, 0)), f((-.13, .44, s * .035), (-.50, .74, 0), (-.05, .36, 0))]
    parts.append(f((.47, .86, 0), (.60, .74, 0), (.44, .81, 0), much=2)); c = build(Cloud(R), parts, 40000); v = R.uniform(1.1, 1.5); c.moves = [move((0, .5, .02), (1, 0, 0), v, swing=17), move((0, .5, -.02), (-1, 0, 0), v, swing=17)]; c.front = .85; return c
def butterfly(R):
    a, b = R.choice([('#5f8ff0', '#cfe0ff'), ('#f0a04a', '#ffe0b0'), ('#c86fd9', '#f6d6ff'), ('#4fb89a', '#d2fff0')]); up = [(0, 0), (.06, .16), (.22, .36), (.42, .46), (.50, .40), (.46, .22), (.34, .05), (.16, -.03)]; low = [(0, 0), (.14, -.02), (.30, -.05), (.37, -.18), (.30, -.34), (.20, -.38), (.10, -.26), (.03, -.10)]; c = Cloud(R); parts = []
    for s in (1, -1):
        for o, k in (up, 1), (low, .9): inner = [(x * .74 + .035, y * .74 + (.03 if y > 0 else -.02)) for x, y in o]; parts += [['plate', '#39405a', (0, .48, 0), (s, 1, .006), (0, 0, 0), {'outline': o, 'move': 1 if s > 0 else 2, 'to': a, 'much': .7}], ['plate', a, (0, .48, .006), (s, 1, .004), (0, 0, 0), {'outline': inner, 'move': 1 if s > 0 else 2, 'to': b}], ['plate', a, (0, .48, -.006), (s, 1, .004), (0, 0, 0), {'outline': inner, 'move': 1 if s > 0 else 2, 'to': b}]]
        parts.append(['tube', '#8a91a8', (0, 0, 0), (1, 1, 1), (0, 0, 0), {'path': [(0, .62, 0), (s * .03, .74, .03), (s * .09, .84, .05)], 'r': [.004, .003], 'much': 3}])
    parts += [['ball', '#8a91a8', (0, .46, 0), (.045, .34, .045), (0, 0, 0), {'to': '#4a5068'}], ['ball', '#8a91a8', (0, .645, 0), (.05, .05, .05)]]; build(c, parts, 42000); v = R.uniform(1.2, 1.7); c.moves = [move((0, .48, 0), (0, 1, 0), v, swing=38), move((0, .48, 0), (0, -1, 0), v, swing=38)]; c.front = .1; return c
def rings(R):
    a, b = R.choice([('#e2bd6c', '#fff3d0'), ('#9fb0d9', '#eef3ff'), ('#d98a6a', '#ffe0cf')]); c = Cloud(R); parts = [['ball', a, (0, .5, 0), (.20, .20, .20), (0, 0, 0), {'to': b, 'much': 1.5}]]
    for i in range(4):
        d = .96 - i * .14; t = (R.uniform(0, 180), 0, R.uniform(0, 180)); n = turned((0, 1, 0), t); u, v = sides(n); w = R.uniform(0, tau); p = add((0, .5, 0), add(tuple(x * cos(w) for x in u), v, sin(w)), (d - .03) / 2)        # each turns about a line through its own middle, and carries a small moon
        parts += [['ring', a, (0, .5, 0), (d, .026, d), t, {'move': i + 1, 'to': b}], ['ball', b, p, (.07, .07, .07), (0, 0, 0), {'move': i + 1, 'much': 2}]]; c.moves.append(move((0, .5, 0), u, R.choice((-1, 1)) * R.uniform(.10, .22)))
    return build(c, parts)
def jelly(R):
    a, b = R.choice([('#7f9cf5', '#dfe8ff'), ('#d98ae0', '#ffe0ff'), ('#5fc6c9', '#dcffff')]); a, b = color(a), color(b); c = Cloud(R); c.sway, c.loose = .05, .8; bell = lambda t: .36 * sin(pi * .5 * min(1, t * 1.12)) * (1 - .16 * max(0, t - .8) * 5)
    for _ in range(21000): t, w = R.random() ** .6, R.uniform(0, tau); r = bell(t) * (1 + .025 * cos(w * 16) * t); c.put((cos(w) * r, .99 - .34 * t ** 1.9, sin(w) * r), unit((cos(w) * t, 1.05 - t, sin(w) * t)), mix(a, b, .5 + .5 * cos(w * 16) * t), LEAF, loose=.04)
    for i in range(54):
        w, long, r0, k, h = R.uniform(0, tau), R.uniform(.3, .66), R.uniform(.04, .33), R.uniform(3, 7), R.uniform(0, tau)
        for _ in range(430): t = R.random(); c.put((cos(w) * r0 * (1 - .3 * t) + .03 * t * sin(t * k + h), .68 - long * t, sin(w) * r0 * (1 - .3 * t) + .03 * t * cos(t * k + h)), (cos(w), .4, sin(w)), mix(b, a, t), LEAF, loose=.05 + .4 * t)
    return c

# ---- what is nothing but a form
def two(R): w = R.random(); f = lambda w: tuple(150 + 95 * cos(tau * (w + k)) for k in (0, .33, .67)); return f(w), f(w + R.uniform(.16, .36))
def knot(R):
    c = Cloud(R); a, b = two(R); p, q = R.choice([(2, 3), (3, 2), (2, 5), (3, 4), (3, 5), (4, 3)]); r, many = R.uniform(.045, .07), 46000; lean = R.uniform(-40, 40); at = lambda t: turned(((.31 + .13 * cos(q * t)) * cos(p * t), .13 * sin(q * t), (.31 + .13 * cos(q * t)) * sin(p * t)), (68, 0, lean)); k = R.randint(2, 5); flute = R.choice((0, 0, 3, 4))
    for _ in range(many): t, w = R.uniform(0, tau), R.uniform(0, tau); x = at(t); d = unit(add(at(t + .004), x, -1)); u, v = sides(d); n = add(tuple(y * cos(w) for y in u), v, sin(w)); c.put(add(x, n, r * (1 + .22 * cos(flute * (w + 3 * t)) if flute else 1)), n, mix(a, b, .5 + .5 * sin(k * t)))
    return c
def current(R):
    """The way of a point that is pulled around without end, drawn as threads (the attractors of Thomas and Aizawa)"""
    c = Cloud(R); c.loose = .5; a, b = two(R); kind = R.random() < .5; k = R.uniform(.17, .205)
    for _ in range(46):
        x, y, z = (R.uniform(-.5, .5) for _ in range(3))
        for i in range(1180):
            if kind: d, h = (sin(y) - k * x, sin(z) - k * y, sin(x) - k * z), .07
            else: d, h = ((z - .7) * x - 3.5 * y, 3.5 * x + (z - .7) * y, .6 + .95 * z - z ** 3 / 3 - (x * x + y * y) * (1 + .25 * z) + .1 * z * x ** 3), .012
            x, y, z = add((x, y, z), d, h); v = min(1, sqrt(sum(q * q for q in d)) / (2.2 if kind else 5))
            if i > 180: c.put((x, z, y), unit((x, z - (0 if kind else .6), y)), mix(a, b, v), loose=.15 if i % 7 else .8)
    return c

# ---- what is invented. Colors first: two or three that go together, now and then quiet ones
def paint(h, s, v): i = int(h * 6) % 6; f = h * 6 % 1; p, q, t = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f)); return tuple(255 * x for x in ((v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q))[i])
def colors(R): h, s = R.random(), R.choice((.3, .55, .65, .75)); return paint(h, s, .85), paint((h + R.choice((.06, .1, -.08, .45, .55))) % 1, s * .7, 1), paint((h + R.uniform(.3, .6)) % 1, s * .8, .9)
def hex_(c): return '#%02x%02x%02x' % tuple(max(0, min(255, int(x))) for x in c)
def skin(c, many, at, wide, ink, a=0, b=1, **kw):
    """A tube along at(t), as wide as wide(t, w) where w goes round it, in the color ink(t, w)"""
    e = (b - a) * .002; top = max(wide(a + (b - a) * i / 40, 0) for i in range(41)) * 1.15 + 1e-6
    while many > 0:
        t, w = c.R.uniform(a, b), c.R.uniform(0, tau); r = wide(t, w)
        if r < top * c.R.random() * .96: continue        # more points where it is thicker
        many -= 1; x = at(t); d = unit(add(at(t + e), x, -1)); u, v = sides(d); n = add(tuple(q * cos(w) for q in u), v, sin(w)); slope = (wide(t + e, w) - r) / (2 * e + 1e-9); c.put(add(x, n, r), unit(add(n, d, -max(-2, min(2, slope)))), ink(t, w), **kw)

def shell(R):
    """A spiral that grows by the same share each turn: snails, horns, a nautilus"""
    c = Cloud(R); a, b, e = colors(R); turns, grow, rise, ribs, r0 = R.uniform(2.5, 5), R.uniform(.12, .26), R.choice((0, .3, .9, 1.6)), R.randint(8, 26), R.uniform(.42, .62); g = lambda t: math.exp(grow * t); end = turns * tau; many = R.randint(3, 9)
    skin(c, 46000, lambda t: (cos(t) * g(t), -rise * g(t), sin(t) * g(t)) if rise else (cos(t) * g(t), sin(t) * g(t), 0), lambda t, w: r0 * g(t) * (1 + .07 * cos(ribs * t)), lambda t, w: mix(mix(a, b, .5 + .5 * sin(w * 2 + t)), e, .8 if cos(many * w) > .55 else 0), a=0, b=end); return c
def crystals(R):
    c = Cloud(R); a, b, e = colors(R); parts = []
    for i in range(R.randint(7, 15)):
        w, lean, h, r = R.uniform(0, tau), R.uniform(0, 42) * (i > 0), R.uniform(.35, .75) if i else 1, R.uniform(.05, .11) * (1.3 if not i else 1); n = R.choice((4, 6, 6)); tip = R.uniform(.14, .26); ring = [(cos(k * tau / n) * r, sin(k * tau / n) * r) for k in range(n)]; t = (lean, w * 180 / pi, 0); f = lambda *p: ['face', hex_(mix(a, e, R.random() * .5)), (sin(w) * lean * .003, 0, cos(w) * lean * .003), (1, 1, 1), (0, 0, 0), {'corners': [turned(q, t) for q in p], 'to': hex_(b)}]
        for k in range(n): (x, z), (u, v) = ring[k], ring[(k + 1) % n]; parts += [f((x, 0, z), (x, h * (1 - tip), z), (u, h * (1 - tip), v), (u, 0, v)), f((x, h * (1 - tip), z), (0, h, 0), (u, h * (1 - tip), v))]
    return build(c, parts)
def weave(R):
    """Two or more threads that wind around each other on a closed way"""
    c = Cloud(R); ink = colors(R); n = R.randint(1, 3); x, y, z = R.choice(((1, 2, 3), (2, 3, 1), (1, 3, 2), (2, 1, 3), (3, 2, 4), (1, 1, 2))); h = [R.uniform(0, tau) for _ in range(3)]; r = R.uniform(.03, .045); off = R.uniform(.055, .08) * (n > 1); k = R.randint(5, 14)
    mid = lambda t: (.46 * sin(x * t + h[0]), .46 * sin(y * t + h[1]), .46 * sin(z * t + h[2]))
    def way(i):
        def at(t): p = mid(t); u, v = sides(unit(add(mid(t + .004), p, -1))); w = k * t + i * tau / n; return add(add(p, u, off * cos(w)), v, off * sin(w))
        return at
    for i in range(n): skin(c, 46000 // n, way(i), lambda t, w: r, lambda t, w, i=i: mix(ink[i], ink[(i + 1) % 3], .5 + .5 * sin(t)) if n == 1 else ink[i], a=0, b=tau)
    return c
def creature(R):
    """A body along a line that bends, with one to three pairs of wings or fins that beat: a fish, a bird, a moth, something nobody has seen"""
    c = Cloud(R); a, b, e = colors(R); long, fat, at = R.uniform(.7, 1.2), R.uniform(.05, .13), R.uniform(.22, .45); bend = R.uniform(-.12, .12); body = lambda t: (long * (.5 - t), .5 + bend * cos(t * 3), .03 * sin(t * 5)); wide = lambda t, w: fat * (min(1, t / at) ** .5 if t < at else max(.04, 1 - ((t - at) / (1 - at)) ** 1.2)) * (1 + .25 * abs(sin(w)) ** 2); bands = R.choice((0, 0, 6, 11, 17))
    skin(c, 15000, body, wide, lambda t, w: mix(a, e, .8) if bands and sin(t * tau * bands / 2) > .5 else mix(a, b, .5 + .5 * sin(w)), a=.001, b=.999); many, v = R.randint(1, 3), R.uniform(.9, 2); c.moves = []
    for i in range(many):        # a wing: bones that fan out from one place, and skin between them
        t0 = .22 + i * R.uniform(.12, .2); span, back, up = R.uniform(.35, .75) * (1 - .25 * i), R.uniform(-.1, .5), R.uniform(0, .4); root = body(t0); deep = R.uniform(.14, .34); lobes = R.randint(0, 5); edge = lambda q: (1 - q ** R_[i]) ** .8 * (1 + .14 * cos(q * tau * lobes)); R_ = [R.uniform(1.5, 4) for _ in range(3)]
        for s in (1, -1):
            m = len(c.moves) + 1
            if m > 4: break
            c.moves.append(move(root, (s, 0, 0), v, swing=R.uniform(12, 30) if s > 0 else c.moves[-1]['swing']))
            for _ in range(6500): q, g = R.random() ** .8, R.uniform(-.5, 1); w = deep * edge(q) * g; vein = abs((g * 6) % 1 - .5) < .12; c.put((root[0] - back * q * span - w, root[1] + up * q * span, root[2] + s * (fat * .5 + q * span)), (.1, 1, -s * up), e if vein else mix(b, a, q), move=m)
    for g in (-1, 1):        # the tail
        for _ in range(2200): q, w = R.random() ** .7, R.random(); p = body(.97); c.put((p[0] - q * .26, p[1] + g * q * .22 * (.3 + .7 * w), p[2]), (0, 0, 1), mix(a, b, q), LEAF, loose=.3 * q)
    t = (R.uniform(24, 40), 0, R.uniform(-14, 14)); c.all = [(turned(p, t), turned(n, t), *q) for p, n, *q in c.all]; c.moves = [m | {'at': turned(m['at'], t), 'axis': turned(m['axis'], t)} for m in c.moves]; c.sway = .01; return c        # seen a little from above
def machine(R):
    """Wheels that turn into each other, each as fast as its teeth ask for"""
    c = Cloud(R); ink = [hex_(x) for x in colors(R)]; parts = []; m = .028; wheels = [(0, 0, R.randint(18, 30), 0)]
    for i in range(3): x, y, n, _ = wheels[R.randrange(i + 1)]; k = R.randint(9, 24); w = R.uniform(0, tau); wheels.append((x + cos(w) * (n + k) * m / 2, y + sin(w) * (n + k) * m / 2, k, _ + 1))
    for i, (x, y, n, gen) in enumerate(wheels):
        r = n * m / 2; z = .07 * (i % 2 if i > 1 else 0); parts.append(['ring', ink[i % 3], (x, y, z), (2 * r - .01, .05, 2 * r - .01), (90, 0, 0), {'move': i + 1, 'to': ink[(i + 1) % 3]}])
        for j in range(n): w = j * tau / n; parts.append(['box', ink[i % 3], (x + cos(w) * r, y + sin(w) * r, z), (.034, .017, .05), (0, 0, w * 180 / pi), {'move': i + 1}])
        for j in range(R.randint(3, 6)): w = j * tau / 5; parts.append(['box', ink[(i + 1) % 3], (x + cos(w) * r * .5, y + sin(w) * r * .5, z), (r, .022, .03), (0, 0, w * 180 / pi), {'move': i + 1}])
        parts.append(['cyl', ink[2], (x, y, z), (.07, .09, .07), (90, 0, 0), {'move': i + 1}]); c.moves.append(move((x, y, z), (0, 0, 1), (1 if gen % 2 else -1) * 5 / n))
    return build(c, parts)
def tower(R):
    """Storeys, each a little narrower, with or without roofs: a pagoda, a lighthouse, a minaret, a keep"""
    c = Cloud(R); a, b, e = [hex_(x) for x in colors(R)]; n, sides_, roofs = R.randint(2, 7), R.choice((4, 4, 6, 8, 40)), R.random() < .65; r, y, parts = R.uniform(.16, .30), 0, []; less, h = R.uniform(.78, .95), R.uniform(.14, .3); pts = lambda r, y, t=0: [(cos((k + .5) * tau / sides_ + t) * r, y, sin((k + .5) * tau / sides_ + t) * r) for k in range(sides_)]
    def hoop(r1, y1, r2, y2, col, to, **m): p, q = pts(r1, y1), pts(r2, y2); [parts.append(['face', col, (0, 0, 0), (1, 1, 1), (0, 0, 0), {'corners': [p[k], q[k], q[(k + 1) % sides_], p[(k + 1) % sides_]], 'to': to, **m}]) for k in range(sides_)]
    hoop(r * 1.35, 0, r * 1.25, .04, b, a); hoop(r * 1.25, .04, 0, .04, b, a); y = .04
    for i in range(n):
        hoop(r, y, r * less, y + h, a, b)
        for k in range(min(sides_, 8)): w = (k + 1) * tau / min(sides_, 8); parts.append(['box', '#fff0c0', (cos(w) * r * .93, y + h * .5, sin(w) * r * .93), (.04, h * .34, .04), (0, -w * 180 / pi, 0), {'much': 2.5}])        # lit windows
        y += h; r *= less
        if roofs: over = r * R.uniform(1.5, 1.75) if i == 0 else r * 1.6; hoop(over, y - .01, r * .86, y + h * .34, e, a, much=1.3); hoop(over, y - .01, r * .95, y, e, a, much=.6); y += h * .30
        h *= R.uniform(.82, .98)
    hoop(r * (1.1 if roofs else 1.3), y, .004, y + h * R.uniform(.7, 1.6), e, a); parts.append(['ball', '#fff0c0', (0, y + h * 1.2, 0), (.05, .05, .05)]); return build(c, parts)
def bush(R):
    """Any plant: the same way of growing as the cherry tree, with other angles, and leaves, balls or hanging strings at the ends"""
    c = Cloud(R); c.sway = .04; a, b, e = colors(R); stem = mix(paint(R.uniform(.05, .35), .5, .5), a, .2); angle, levels, kids, droop = R.uniform(.25, .95), R.randint(3, 5), R.randint(2, 3), R.choice((-.25, .02, .12)); ends, rods = [], []; kind = R.choice(('leaf', 'ball', 'string', 'star'))
    def grow(p, d, long, r, l):
        q = add(p, d, long); rods.append((p, q, r, r * .72))
        if l == levels: ends.append((q, d)); return
        u, v = sides(d); w0 = R.uniform(0, tau)
        for i in range(kids + (l == 0) + (l < levels - 2 and R.random() < .3)): w = w0 + i * 2.39996; k = angle * R.uniform(.7, 1.25); grow(q, unit(add(add(tuple(x * cos(k) for x in d), add(tuple(x * cos(w) for x in u), v, sin(w)), sin(k)), (0, 1, 0), droop)), long * R.uniform(.68, .86), r * .68, l + 1)
    grow((0, 0, 0), unit((R.uniform(-.1, .1), 1, R.uniform(-.1, .1))), .26, .026, 0); area = sum((x[2] + x[3]) * math.dist(x[0], x[1]) for x in rods)
    for p, q, r1, r2 in rods: c.rod(p, q, r1, r2, stem, 12 + int(9000 * (r1 + r2) * math.dist(p, q) / area), mix(stem, b, .4), kind=LEAF)
    many = 33000 // len(ends); size = R.uniform(.05, .09) * (30 / len(ends)) ** .25
    for p, d in ends:
        if kind == 'ball': c.puff(p, size, a, b, many, flat=1)
        elif kind == 'string':
            for _ in range(many): t = R.random(); z = ball(R); c.put(add((p[0], p[1] - t * size * 4.5, p[2]), z, size * .36 * (1 - t) + .004), unit((z[0], .3, z[2])), mix(b, a, t), LEAF, loose=.35 * t)
        else:
            u, v = sides(d); n = R.randint(5, 8) if kind == 'star' else 3
            for k in range(n):
                w = k * tau / n; out = unit(add(add(tuple(x * cos(w) for x in u), v, sin(w)), d, .5)); side = unit(cross(d, out))
                for _ in range(many // n): t, z = sqrt(R.random()), R.uniform(-1, 1); c.put(add(add(p, out, t * size * 1.7), side, z * size * .5 * sin(pi * min(1, t + .05))), unit(add(d, out, t * .5)), mix(a, b, t) if kind == 'leaf' else mix(e, b, min(1, t * 2)), LEAF)
    return c
def wave(R):
    """A ball whose skin stands in waves, as a drop that hums"""
    c = Cloud(R); a, b, e = colors(R); k = [(R.randint(1, 6), R.randint(0, 7), R.uniform(0, tau), R.uniform(.05, .16)) for _ in range(3)]; lines = R.choice((0, 9, 16, 24)); h = lambda n: 1 + sum(s * sin(p * math.asin(max(-1, min(1, n[1]))) * 2 + o) * cos(q * math.atan2(n[2], n[0])) for p, q, o, s in k)
    for _ in range(46000):
        n = ball(R)
        if lines and sin(n[1] * lines * 3) < -.1: continue        # cut into bands, so that one looks through it
        r = h(n); u, v = sides(n); g = [(h(unit(add(n, x, .03))) - r) / .03 for x in (u, v)]; c.put(tuple(x * r for x in n), unit(add(add(n, u, -g[0]), v, -g[1])), mix(a, e if r > 1.12 else b, max(0, min(1, (r - .75) * 2))))
    return c
def lattice(R):
    """Balls and bars around a middle, the same from several sides, as in a molecule"""
    c = Cloud(R); a, b, e = [hex_(x) for x in colors(R)]; n, g = R.randint(3, 8), R.randint(2, 4); parts = []; node = []
    for i in range(g):
        r, y, t = R.uniform(.18, .55), R.uniform(-.5, .5), R.uniform(0, tau); node.append([(cos(t + k * tau / n) * r, y, sin(t + k * tau / n) * r) for k in range(n)])
    for i, l in enumerate(node):
        s = R.uniform(.05, .12); parts += [['ball', (a, b, e)[i % 3], p, (s, s, s), (0, 0, 0), {'to': b, 'much': 2}] for p in l]; bar = lambda p, q: parts.append(['tube', e, (0, 0, 0), (1, 1, 1), (0, 0, 0), {'path': [p, q], 'r': [.011, .011], 'to': a, 'much': 1.5}])
        for k in range(n): bar(l[k], l[(k + 1) % n]); i + 1 < len(node) and bar(l[k], node[i + 1][k]); i or bar(l[k], (0, l[k][1] + .25, 0))
    parts.append(['ball', b, (0, node[0][0][1] + .25, 0), (.12, .12, .12)]); return build(c, parts)

autumn = lambda R: tree(R, leaf=R.choice([('#d9482f', '#ffb05a'), ('#e07a2f', '#ffe08a')]), fall='#e8814a')
THINGS = {'Cherry tree': tree, 'Maple': autumn, 'Flower': flower, 'Cello': cello, 'Piano': piano, 'Gramophone': gramophone, 'Lantern': lantern, 'Paper crane': crane, 'Butterfly': butterfly, 'Rings': rings, 'Jellyfish': jelly, 'Knot': knot, 'Current': current}
INVENTED = {'Shell': shell, 'Crystals': crystals, 'Weave': weave, 'Creature': creature, 'Machine': machine, 'Tower': tower, 'Plant': bush, 'Wave': wave, 'Lattice': lattice}
