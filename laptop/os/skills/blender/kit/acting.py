"""acting: characters that move as if they meant it. Works on every armature with "astrid_roles".

    import sys; sys.path.insert(0, "/usr/share/astrid/skills/blender/kit"); import acting
    acting.play("Mia", [
        (1,     "idle",  {"frames": 40}),
        (30,    "look",  {"at": "Door"}),
        ("+8",  "walk",  {"to": "Door", "mood": "sneaky", "stop": .6}),
        ("+6",  "say",   {"text": "Is *anybody* there?"}),
    ], mood="curious")
    acting.check("Mia"); acting.strip("Mia", "/tmp/mia.png")

A performance is this list. Change it and call play again: it replaces its own keys and nothing else.
Frame: a number, "+8" (8 after the beat before has ended) or "=8" (8 after the beat before has begun).
Durations inside are written for 24 frames a second and follow the frame rate of the scene.
Angles in degrees: pitch + is forward and down, turn + to the character's own left, tilt + toward its own left.
Lengths of the body in lengths of its leg, so that one gesture fits a child and a giant.
"""
import bpy, json, math, os, random, re
import numpy as np
from collections import defaultdict
from mathutils import Matrix, Vector, Quaternion
from mathutils.bvhtree import BVHTree
from bpy_extras import anim_utils

# ---------------------------------------------------------------- how a mood stands and moves

NEUTRAL = dict(
    # how it stands
    hips_pitch=0, chest_pitch=2, head_pitch=1, head_tilt=0, hips_up=-.02, hips_fwd=.01, stand=.6, hip_drop=7, stagger=.10, shoulders=0, shoulders_fwd=0,
    arm_out=8, arm_fwd=4, arm_twist=14, elbow=18, wrist=6, curl=.35, width=1.05, toes_out=9, knees_out=6, gaze=2,
    # stand: how much of the weight is on one leg, hip_drop: degrees the hip of the other one hangs, stagger: how far that foot stands before the first
    # how it walks: step in leg lengths, pace in frames a step for a leg of .8 m
    step=.78, pace=12.5, bob=.020, sway=.42, hip_tilt=4.5, hip_turn=7, chest_turn=7, swing=24, elbow_swing=16, lift=.045, heel=20, push=46,
    both=.24, track=.55, lean=2, head_sway=.8, drop=.2,
    # how it does everything else
    tempo=1, snap=.35, over=.05, antic=.08, loose=1, breath=15, breath_deep=1, blink=18, fidget=1, big=1, tail=0, ears=0, tremble=0)       # tail and ears: degrees up from the rest pose. tremble: 1 is fear or cold
MOODS = dict(
    happy=dict(head_tilt=5, hips_fwd=0.03, stagger=0.12, hip_drop=8, stand=0.7, tail=28, ears=4, chest_pitch=-5, head_pitch=-5, hips_up=-.045, arm_out=15, elbow=42, wrist=-6, step=.80, pace=11, bob=.066, sway=.5, hip_tilt=7, hip_turn=10, chest_turn=11, swing=36, elbow_swing=26, lift=.10, push=58, both=.12, head_sway=4,
        tempo=.88, snap=.5, over=.10, antic=.12, blink=18, big=1.2, toes_out=12, gaze=-2, breath=17, face=dict(smile=.75, brow_up=.3, squint=.15)),
    sad=dict(head_tilt=4, width=0.85, stagger=0.05, hip_drop=5, stand=0.35, hips_fwd=0.05, tail=-48, ears=-34, hips_pitch=-13, chest_pitch=22, head_pitch=30, hips_up=-0.055, shoulders=-6, shoulders_fwd=18, arm_out=5, arm_fwd=11, elbow=9, wrist=3, curl=.25, step=.46, pace=17, bob=.012, sway=.55, hip_tilt=3, hip_turn=4, chest_turn=3, swing=6, elbow_swing=3,
        lift=.012, heel=7, push=30, both=.36, toes_out=2, tempo=1.45, snap=.05, over=.02, antic=.02, loose=1.4, breath=12, breath_deep=1.1, blink=9, fidget=.6, big=.65, gaze=22, head_sway=1.5, face={'frown': 1, 'brow_up': 0.95, 'squint': 0.15, 'blink': 0.16, 'mouth_narrow': 0.15}),
    tired=dict(stagger=0.13, hip_drop=11, stand=0.9, hips_fwd=0.075, tail=-34, ears=-22, hips_pitch=-12, chest_pitch=25, head_pitch=24, head_tilt=9, hips_up=-0.09, shoulders=-6, shoulders_fwd=12, arm_out=9, arm_fwd=14, arm_twist=22, elbow=8, wrist=2, curl=.2, width=1.35, step=.50, pace=17.5, bob=.034, sway=1.0, hip_tilt=8, hip_turn=6, chest_turn=5, swing=13, elbow_swing=3,
        lift=.010, heel=4, push=28, both=.38, track=.95, drop=.3, tempo=1.5, snap=0, over=.03, antic=.03, loose=2, breath=13, breath_deep=1.9, blink=11, fidget=.6, big=.7, gaze=14, head_sway=4, face={'blink': 0.5, 'frown': 0.5, 'brow_up': 0.4}),
    proud=dict(width=1.75, stagger=0.16, hip_drop=2, stand=0.25, hips_fwd=0.05, tail=38, ears=6, hips_pitch=10, chest_pitch=-24, head_pitch=-14, hips_up=-0.024, shoulders=1, shoulders_fwd=-20, arm_out=27, arm_fwd=-13, arm_twist=26, elbow=38, wrist=12, curl=.5, step=0.9, pace=15.5, bob=.020, sway=.7, hip_tilt=5, hip_turn=8, chest_turn=12, swing=20, elbow_swing=9, lift=.07, heel=26, push=52,
        both=.2, toes_out=24, track=.45, tempo=1.1, snap=.3, over=.03, antic=.10, breath=12, breath_deep=1.4, blink=9, fidget=.4, big=1.1, gaze=10, head_sway=1.2, face=dict(smile=.3, brow_up=.3, squint=.35)),
    sneaky=dict(stagger=0.42, hip_drop=3, stand=0.45, tail=-6, ears=-8, hips_pitch=10, chest_pitch=32, head_pitch=-4, hips_up=-.19, shoulders=9, shoulders_fwd=10, arm_out=20, arm_fwd=36, arm_twist=26, elbow=98, wrist=48, curl=.45, width=1.15, step=.66, pace=21, bob=.055, sway=.95, hip_tilt=5, hip_turn=12, chest_turn=7, swing=11, elbow_swing=8,
        lift=.33, heel=-26, push=30, both=.1, track=.4, tempo=1.1, snap=.15, over=.03, antic=.12, breath=10, breath_deep=.5, blink=7, gaze=0, head_sway=1, face={'squint': 0.7, 'smile': 0.45, 'brow_down.L': 0.7, 'brow_up.R': 0.55}),
    scared=dict(tremble=1, knees_out=-9, stagger=-0.1, hip_drop=2, stand=0.3, hips_fwd=-0.05, tail=-68, ears=-52, hips_pitch=10, chest_pitch=19, head_pitch=-4, hips_up=-0.115, shoulders=19, shoulders_fwd=16, arm_out=4, arm_fwd=30, arm_twist=42, elbow=112, wrist=15, curl=.7, width=0.62, toes_out=-9, step=.40, pace=9, bob=.012, sway=.3, hip_turn=4, chest_turn=3, swing=4, elbow_swing=4, lift=.03, heel=6, push=30, both=.3, track=.5,
        tempo=.72, snap=.7, over=.06, antic=.04, breath=30, breath_deep=.8, blink=26, fidget=2.2, big=.8, gaze=0, face={'brow_up': 1, 'frown': 0.75, 'mouth_wide': 0.45, 'EE': 0.3, 'lid_wide': 1}),
    angry=dict(hips_up=-0.05, toes_out=16, stagger=0.3, hip_drop=2, stand=0.3, hips_fwd=0.02, tail=22, ears=-46, hips_pitch=2, chest_pitch=17, head_pitch=2, shoulders=8, shoulders_fwd=6, arm_out=24, arm_fwd=-5, arm_twist=20, elbow=46, wrist=0, curl=1, width=1.7, step=.92, pace=9.5, bob=.020, sway=.3, hip_tilt=3, hip_turn=9, chest_turn=14, swing=30, elbow_swing=18, lift=.04, heel=28, push=48, both=.16, lean=7,
        tempo=.78, snap=.75, over=.04, antic=.12, breath=22, breath_deep=1.5, blink=6, fidget=.6, big=1.15, gaze=4, face=dict(brow_down=.95, frown=.45, sneer=.3, squint=.3)),
    shy=dict(hips_up=-0.03, knees_out=-10, stagger=-0.03, hip_drop=10, stand=0.75, hips_fwd=0.02, tail=-30, ears=-28, hips_pitch=0, chest_pitch=8, head_pitch=14, head_tilt=13, shoulders=6, shoulders_fwd=13, arm_out=3, arm_fwd=14, arm_twist=48, elbow=48, wrist=10, width=0.62, toes_out=-15, step=.46, pace=12, bob=.014, sway=.35, swing=6, elbow_swing=4, hip_turn=5, chest_turn=4, lift=.03, heel=10, push=34,
        tempo=1.1, over=.03, big=.6, blink=24, fidget=1.8, gaze=18, face={'smile': 0.35, 'brow_up': 0.7, 'mouth_narrow': 0.5, 'blink': 0.14}),
    curious=dict(stagger=0.26, hip_drop=8, stand=0.8, hips_fwd=-0.01, tail=14, ears=14, hips_pitch=12, chest_pitch=16, head_pitch=-9, head_tilt=12, arm_out=12, arm_fwd=-8, elbow=34, step=.62, pace=12, bob=.028, lift=.07, swing=18, tempo=.95, over=.06, head_sway=2.5, face={'brow_up.L': 0.95, 'brow_up.R': 0.35, 'lid_wide': 0.6, 'mouth_narrow': 0.45}),
    bored=dict(arm_fwd=13, toes_out=20, stagger=0.22, hip_drop=15, stand=1.0, hips_fwd=0.1, tail=-20, ears=-10, hips_pitch=-9, chest_pitch=17, head_pitch=9, head_tilt=15, hips_up=-.03, shoulders=-6, shoulders_fwd=14, arm_out=6, elbow=10, step=.52, pace=16, bob=.02, sway=.9, hip_tilt=8, swing=12, lift=.012, heel=8, push=30, both=.34, tempo=1.35, snap=.05, loose=1.6, breath=12, breath_deep=1.3, blink=10, fidget=1.3, big=.7, gaze=8, face={'blink': 0.46, 'frown': 0.35, 'mouth_narrow': 0.2, 'brow_down.R': 0.25}),
    excited=dict(hips_up=-0.02, width=0.95, stagger=0.08, hip_drop=4, stand=0.35, hips_fwd=0.02, hips_pitch=8, tail=36, ears=10, chest_pitch=4, head_pitch=-7, shoulders=8, arm_out=16, arm_fwd=22, elbow=96, wrist=-10, curl=.5, step=.72, pace=8.5, bob=.065, lift=.12, swing=28, elbow_swing=26, push=60, both=.05, head_sway=5, tempo=.68, snap=.65, over=.14, antic=.15, breath=24, blink=22, fidget=2, big=1.35, gaze=-3, face={'smile': 1, 'brow_up': 0.85, 'AA': 0.3, 'lid_wide': 0.7}),
    child=dict(stagger=0.1, hip_drop=6, stand=0.6, hips_fwd=0.05, hips_pitch=8, chest_pitch=-7, head_pitch=-5, arm_out=26, elbow=46, wrist=-10, curl=.2, width=1.1, toes_out=-4, step=.70, pace=9.5, bob=.055, sway=.75, hip_tilt=6, hip_turn=13, chest_turn=15, swing=30, elbow_swing=18, lift=.13, heel=6, push=38, both=.1, track=1.0, head_sway=6, tempo=.8, snap=.5, over=.13, antic=.14, loose=1.4, breath=22, blink=17, fidget=2, big=1.3, gaze=-4, face=dict(brow_up=.25, smile=.3)),
    heavy=dict(stagger=0.1, hip_drop=3, stand=0.35, hips_fwd=0.06, hips_pitch=4, chest_pitch=-10, head_pitch=4, hips_up=-.045, shoulders_fwd=-3, arm_out=27, arm_fwd=2, arm_twist=22, elbow=26, wrist=14, width=1.8, toes_out=22, knees_out=14, step=.50, pace=16.5, bob=.045, sway=.9, hip_tilt=3, hip_turn=9, chest_turn=5, swing=13, elbow_swing=6, lift=.05, heel=10, push=24, both=.32, track=1.75, drop=.34,
        tempo=1.3, snap=.1, over=.07, antic=.16, loose=1.7, breath=17, breath_deep=1.7, head_sway=4),
    old=dict(tremble=.25, stagger=0.14, hip_drop=5, stand=0.45, hips_fwd=0.02, tail=-26, ears=-14, hips_pitch=-6, chest_pitch=34, head_pitch=-4, hips_up=-0.1, shoulders=2, shoulders_fwd=15, arm_out=8, arm_fwd=12, elbow=38, wrist=14, step=.34, pace=15, bob=.010, sway=.6, hip_tilt=3, hip_turn=3, chest_turn=2, swing=6, elbow_swing=5, lift=.010, heel=3, push=16, both=.4, track=.9, width=1.25, knees_out=12, tempo=1.6, snap=0, over=.01, antic=.05, breath=16, breath_deep=1.2, fidget=1.4, big=.65, gaze=12),
    drunk=dict(stagger=0.28, hip_drop=13, stand=1.1, hips_fwd=0.09, hips_pitch=-7, chest_pitch=1, head_pitch=11, head_tilt=8, hips_up=-.04, arm_out=21, elbow=20, curl=.15, step=.60, pace=15, bob=.03, sway=1.35, hip_tilt=8, swing=18, track=1.4, width=1.5, tempo=1.35, snap=0, over=.16, loose=2.6, head_sway=9, blink=9, fidget=2.5, face={'blink': .35, 'smile': .3}),
    calm=dict(hip_drop=7, stand=0.65, tempo=1.2, snap=.15, breath=11, blink=11, over=.03, fidget=.7, face=dict(smile=.12)),
    confident=dict(hips_up=-.036, arm_fwd=-6, stagger=0.24, hip_drop=12, stand=0.95, hips_fwd=0.05, chest_pitch=-9, head_pitch=-3, shoulders_fwd=-8, arm_out=16, elbow=30, width=1.45, toes_out=20, step=.88, pace=12.5, sway=.55, hip_tilt=6, swing=27, tempo=1, over=.04, fidget=.4, blink=10, face=dict(smile=.25, brow_up=.12)))
RUN = dict(step=1.55, pace=8, bob=.055, both=-.38, lift=.30, heel=4, push=68, swing=46, elbow=30, elbow_swing=18, arm_out=16, chest_turn=15, hip_turn=11, lean=9, track=.35, sway=.12, drop=.30, wrist=0, curl=.65, hips_up=-.05)
FACES = dict(neutral={}, happy=dict(smile=.8, squint=.25, brow_up=.25), sad=dict(frown=.7, brow_up=.55, squint=.3), angry=dict(brow_down=1, frown=.5, squint=.4, sneer=.45), surprised=dict(brow_up=1, OH=.55, lid_wide=.8), scared=dict(brow_up=.9, frown=.45, mouth_wide=.5, EE=.25, lid_wide=.75),
    disgust=dict(sneer=.9, brow_down=.6, squint=.55, frown=.35), think={'squint': .3, 'brow_down.L': .45, 'brow_up.R': .5, 'mouth_narrow': .55}, smirk={'smile': .45, 'brow_up.L': .6, 'squint': .35}, pain=dict(blink=.75, squint=.9, brow_down=.6, EE=.55), effort=dict(squint=.8, brow_down=.9, EE=.35, frown=.45, sneer=.35), tender=dict(smile=.35, brow_up=.45, squint=.2, blink=.12), relief=dict(smile=.4, brow_up=.45, OO=.15), doubt={'brow_up.L': .85, 'brow_down.R': .5, 'mouth_narrow': .55, 'frown': .4, 'squint.R': .3})
SIDES = ('L', 'R')
CHANNELS = 'hips_pitch hips_turn hips_tilt hips_up hips_fwd hips_side chest_pitch chest_turn chest_tilt head_pitch head_turn head_tilt shoulders shoulders_fwd shoulder_L shoulder_R knees_out jaw squash lean tail ears curl_L curl_R hand_L hand_R hands'.split()
WAKE = dict(chest_pitch=3, shoulders=4, hips=5, head=7, arm=8, elbow=9, wrist=11, curl=11)       # a new mood is in the face first, then in the breath and the back, in the hands last
LAG = dict(hips=0, spine=1, chest=1.5, shoulder=2, head=3, arm=2, face=0)       # frames each part comes later than the hips


def style(spec='neutral', **more):
    """Numbers of a mood. "sad", "happy+tired", "sad*.5+angry*.3", or a dict: {"mood": "happy", "swing": 50}."""
    while isinstance(spec, dict): spec = dict(spec); more = {**spec, **more}; spec = more.pop('mood', 'neutral')
    out = dict(NEUTRAL); face = defaultdict(float)
    parts = [(p.partition('*')[0].strip(), float(p.partition('*')[2] or 0)) for p in str(spec).split('+')]; many = len(parts)
    for n, w in parts:
        w = w or 1 / many ** .5 if many > 1 or w else 1
        if n == 'neutral': continue
        if n not in MOODS: raise ValueError(f'No mood "{n}". There are: neutral, {", ".join(MOODS)}')
        for k, v in MOODS[n].items():
            if k == 'face':
                for f, x in v.items(): face[f] += x * w
            else: out[k] += (v - NEUTRAL[k]) * w
    for f, x in (more.pop('face', None) or {}).items(): face[f] = x
    if bad := set(more) - set(out): raise ValueError(f'A mood has no "{sorted(bad)[0]}". It has: {", ".join(out)}')
    out.update(more); out['face'] = dict(face); return out


# ---------------------------------------------------------------- small mathematics

def _ease(u, snap=0):
    """0 to 1, soft at both ends. snap > 0 leaves fast and arrives slowly, < 0 the other way round."""
    u = np.clip(u, 0, 1) ** (1 / (1 + snap)); return u * u * u * (u * (6 * u - 15) + 10)

def _ramp(T, t0, t1, snap=.3, antic=0, over=0):
    """0 before t0, 1 after t1; first a little back, at the end a little too far."""
    d = max(t1 - t0, .01); na = .3 * d if antic else 0; ns = max(.7 * d, 5) if over else .01
    return np.where(T < t0 + na, -antic * _ease((T - t0) / max(na, .01)), np.where(T < t1, -antic + (1 + over + antic) * _ease((T - t0 - na) / (d - na), snap), 1 + over - over * _ease((T - t1) / ns)))

def _through(keys, T):
    """A soft line through (time, value...) that never runs over: like Blender's automatic handles."""
    K = {}
    for k in keys: K[float(k[0])] = [float(v) for v in k[1:]]
    x = np.array(sorted(K)); y = np.array([K[a] for a in x]); T = np.asarray(T, float)
    if len(x) == 1: out = np.repeat(y, len(T), 0)
    else:
        h = np.diff(x)[:, None]; d = np.diff(y, axis=0) / h; m = np.zeros_like(y)
        if len(x) > 2:
            a, b, ha, hb = d[:-1], d[1:], h[:-1], h[1:]; w1, w2 = 2 * hb + ha, hb + 2 * ha; same = a * b > 0
            m[1:-1] = np.where(same, (w1 + w2) / np.where(same, w1 / np.where(same, a, 1) + w2 / np.where(same, b, 1), 1), 0)
        i = np.clip(np.searchsorted(x, T, side='right') - 1, 0, len(x) - 2); hh = h[i, 0]; u = np.clip((T - x[i]) / hh, 0, 1)[:, None]; hh = hh[:, None]
        out = (1 + 2 * u) * (1 - u) ** 2 * y[i] + u * (1 - u) ** 2 * hh * m[i] + u * u * (3 - 2 * u) * y[i + 1] + u * u * (u - 1) * hh * m[i + 1]
    return out[:, 0] if out.shape[1] == 1 else out

def _soft(a, sigma):
    if sigma < .2: return a
    r = int(sigma * 3 + 1); k = np.exp(-.5 * (np.arange(-r, r + 1) / sigma) ** 2); k /= k.sum(); a = np.asarray(a, float)
    f = lambda v: np.convolve(np.concatenate([np.full(r, v[0]), v, np.full(r, v[-1])]), k, 'valid')
    return f(a) if a.ndim == 1 else np.stack([f(a[:, i]) for i in range(a.shape[1])], 1)

def _late(a, frames):
    """The same movement, some frames later."""
    n = np.arange(len(a)); return np.interp(n - frames, n, a)

def _swing(a, hertz, damp, fps):
    """What hangs follows: a pendulum behind a, runs over and settles."""
    w = 2 * math.pi * hertz; x, v = float(a[0]), 0.; out = np.empty(len(a)); n = 6; dt = 1 / fps / n; last = float(a[0])
    for i, g in enumerate(a):
        for j in range(n): goal = last + (g - last) * (j + 1) / n; v += (w * w * (goal - x) - 2 * damp * w * v) * dt; x += v * dt
        last = g; out[i] = x
    return out

def _noise(T, seed, period):
    """Slow wandering between about -1 and 1, the same on each run."""
    r = random.Random(seed); return sum(a * np.sin(2 * math.pi * T / (period * q) + r.uniform(0, 6.28)) for a, q in ((.5, 1), (.33, .617), (.22, .382)))

def _wrap(a): return (a + 180) % 360 - 180
def _clamp(v, a, b): return max(a, min(b, v))
def _q(pitch=0, turn=0, tilt=0):
    """Turn first around the upright axis, then forward, then to the side, in the axes of the character."""
    return Quaternion((0, 0, 1), math.radians(turn)) @ Quaternion((1, 0, 0), math.radians(pitch)) @ Quaternion((0, 1, 0), math.radians(tilt))
def _angles(q):
    m = q.to_matrix(); p = math.asin(_clamp(m[2][1], -1, 1)); return math.degrees(p), math.degrees(math.atan2(-m[0][1], m[1][1])), math.degrees(math.atan2(-m[2][0], m[2][2]))
def _aim(d, n):
    """Axes from a direction and a second one that is only roughly at a right angle."""
    d = d.normalized(); s = n.cross(d); s = s.normalized() if s.length > 1e-6 else d.orthogonal().normalized(); return Matrix((d, s, d.cross(s))).transposed()       # right-handed, or the quaternion of it is upside down
def _limb(a, c, l1, l2, pole):
    """Middle joint of a limb from a to c that bends toward pole."""
    d = c - a; L = _clamp(d.length, abs(l1 - l2) + 1e-5, l1 + l2 - 1e-6); u = d.normalized() if d.length > 1e-9 else Vector((0, 0, -1)); x = (l1 * l1 - l2 * l2 + L * L) / (2 * L); p = pole - u * pole.dot(u)
    return a + u * x + (p.normalized() if p.length > 1e-6 else u.orthogonal()) * math.sqrt(max(0, l1 * l1 - x * x))


# ---------------------------------------------------------------- the body it speaks to

def find(who):
    """The armature of a character, from its name, itself or one of its meshes."""
    o = bpy.data.objects.get(who) if isinstance(who, str) else who
    if o is None: raise ValueError(f'There is no object "{who}". Characters: {", ".join(x.name for x in bpy.data.objects if x.get("astrid_roles")) or "none"}')
    if o.type != 'ARMATURE': o = o.find_armature() or o.parent or o
    if not o.get('astrid_roles'): raise ValueError(f'{o.name} has no "astrid_roles". character.adopt("{o.name}") finds them on a foreign skeleton')
    try: json.loads(o['astrid_roles']).items()
    except (ValueError, TypeError, AttributeError): raise ValueError(f'"astrid_roles" of {o.name} is not {{"role": "bone"}} in JSON. character.adopt("{o.name}") writes it anew') from None
    return o

def _face_of(arm):
    """The mesh with the expressions. In a copy of a character "astrid_faces" still names the first one: then its own mesh with the same shapes is meant."""
    f = bpy.data.objects.get(arm.get('astrid_faces') or ''); own = [o for o in arm.children_recursive if o.type == 'MESH']; keys = lambda o: o.data.shape_keys if o and o.type == 'MESH' else None
    if f and f not in own and any(f.find_armature() == x for x in bpy.data.objects if x.type == 'ARMATURE' and x != arm): f = next((o for o in own if o.name.split('.0')[0] == f.name.split('.0')[0] and keys(o)), None)
    if f and keys(f) and (sharing := [x for x in bpy.data.objects if x != f and x.type == 'MESH' and x.data == f.data and x.find_armature() != arm]): f.data = f.data.copy()       # a linked copy would make the same faces as the other one
    return f if keys(f) else None

class Rig:
    """What the skeleton is made of, measured in its rest pose, in the space of the armature."""
    def __init__(s, who):
        s.arm = a = find(who); B = a.data.bones; s.role = {r: n for r, n in json.loads(a['astrid_roles']).items() if n in B}
        s.rest = {r: B[n].matrix_local.copy() for r, n in s.role.items()}; s.rot = {r: m.to_quaternion() for r, m in s.rest.items()}; s.at = {r: m.to_translation() for r, m in s.rest.items()}
        need = [r for r in ('hips', 'chest', 'head') if r not in s.role]
        if need: raise ValueError(f'{a.name} has no {", ".join(need)} in "astrid_roles"')
        s.H = float(a.get('astrid_height') or max(b.tail_local.z for b in B)); s.limbs = {}
        for side in SIDES:
            for r in ('hand.', 'foot.'): s._find(r + side)
        if len([f for f in s.limbs if f[0] == 'f']) == 1: [s.limbs.pop(f, None) for f in ('foot.L', 'foot.R')]       # one leg: a peg, it hops
        s.four = 'hand.L' in s.limbs and 'hand.R' in s.limbs and s.at['hand.L'].z < .2 * s.H and s.at['hand.L'].y < s.at.get('foot.L', Vector()).y - .15 * s.H
        s.leg = np.mean([sum(s.limbs[f]['len']) for f in ('foot.L', 'foot.R') if f in s.limbs] or [s.H * .45]); s.one = s.limbs.get('hand.L') or s.limbs.get('hand.R') or dict(len=[.17 * s.H, .17 * s.H], top=Vector((.1 * s.H, 0, s.at['chest'].z)))
        s.feet = {}
        for r in ('foot.L', 'foot.R') + (('hand.L', 'hand.R') if s.four else ()):
            if r not in s.limbs: continue
            t = ('toe.' if r[0] == 'f' else 'fingers.') + r[-1]; ankle = s.limbs[r]['end']; tail = B[s.role[t]].head_local if t in s.role else B[s.role[r]].tail_local
            ball = Vector((tail.x, min(tail.y, ankle.y - .02 * s.H), 0)); back = max(.3 * (ankle.y - ball.y), .012 * s.H)
            s.feet[r] = dict(ref=Vector((ankle.x, ankle.y, 0)), ball=ball - Vector((ankle.x, ankle.y, 0)), heel=Vector((0, ball.y - ankle.y + .004 * s.H if s.four and t in s.role else back, 0)), toe=t if t in s.role else None)
        s.center = Vector((0, 0, 0))
        if s.feet: s.center = sum((f['ref'] for f in s.feet.values()), Vector()) / len(s.feet)
        s.legs = 'foot.L' in s.feet and 'foot.R' in s.feet; s.center.x = 0; s.shoulder_z = s.one['top'].z if any(r[0] == 'h' for r in s.limbs) else s.at['head'].z; s.torso = max(.05, s.shoulder_z - s.at['hips'].z)
        s.eye = Vector((0, s.at['head'].y - .06 * s.H, s.at['eyes'].z if 'eyes' in s.role else s.at['head'].z + .5 * (s.H - s.at['head'].z)))
        s.eye_far = max(.5 * s.H, (s.at['eyes'] - s.eye).length) if 'eyes' in s.role else s.H
        s.skin_ = None; s.marks_ = {}; s.face = _face_of(a)
        s.keys = set(k.name for k in s.face.data.shape_keys.key_blocks) if s.face else set()
        if not s.four:
            for side in SIDES:
                if 'hand.' + side in s.limbs: s._hand(side)

    def _find(s, r):
        """The bones the control of a hand or foot pulls: from the IK constraint that aims at it or at something hanging on it."""
        if r not in s.role: return
        B = s.arm.data.bones; me = s.role[r]; hit = None
        for pb in s.arm.pose.bones:
            for c in pb.constraints:
                if c.type != 'IK' or c.target != s.arm or not c.subtarget or c.subtarget not in B: continue
                b = B[c.subtarget]
                while b and b.name != me: b = b.parent
                if b: chain = [pb.bone]; n = c.chain_count or 2; [chain.append(chain[-1].parent) for _ in range(n - 1) if chain[-1].parent]; hit = chain[::-1]
        side = r[-1]; pole = s.at.get(('elbow.' if r[0] == 'h' else 'knee.') + side)
        if hit: top, mid, end, bones = hit[0].head_local.copy(), hit[1].head_local.copy() if len(hit) > 1 else None, hit[-1].tail_local.copy(), [b.name for b in hit]; ls = [sum(b.length for b in hit[:-1]) or hit[0].length / 2, hit[-1].length]
        else:
            sh = s.role.get('shoulder.' + side); end = s.at[r].copy(); top = B[sh].tail_local.copy() if r[0] == 'h' and sh else Vector((end.x, s.at['hips'].y, s.at['hips'].z)); L = (end - top).length * 1.01; mid = None; bones = []; ls = [L / 2, L / 2]
        out = Vector((0, 1, 0)) if r[0] == 'h' else Vector((0, -1, 0))
        if mid is None: mid = _limb(top, end, *ls, out)
        away = (pole - mid) if pole else out * s.H * .3
        s.limbs[r] = dict(top=top, mid=mid, end=end, len=ls, bones=bones, hinge=Vector((0, 0, -1)).cross(flat.normalized() if (flat := Vector((away.x, away.y, 0))).length > 1e-3 * s.H else out), far=max(away.length, .15 * s.H))

    def _hand(s, side):
        """Which way the arm, the fingers and the palm point at rest."""
        l = s.limbs['hand.' + side]; g = 1 if side == 'L' else -1; down = Vector((0, 0, -1)); up = (l['mid'] - l['top']).normalized(); fore = (l['end'] - l['mid']).normalized(); l['side'] = g
        l['hang'] = up.rotation_difference(down); l['hang2'] = fore.rotation_difference(down); back = l['hang2'].inverted(); l['fore'] = fore
        b = s.arm.data.bones[s.role['hand.' + side]]; f = s.role.get('fingers.' + side); tip = s.arm.data.bones[f].tail_local if f else b.tail_local; l['long'] = _clamp((tip - l['end']).length, .04 * s.H, .16 * s.H)
        d = (tip - l['end']); d = d.normalized() if d.length > 1e-4 and d.normalized().dot(fore) > .5 else fore; l['finger'] = d; n = back @ Vector((-g, 0, 0)); p = s.arm.get('astrid_palm.' + side)
        if p: n = Vector(p)
        l['palm'] = (n - d * n.dot(d)).normalized(); l['axes'] = _aim(d, l['palm']).to_quaternion()

    def skin(s, origin, way):
        """Where a ray from outside meets the body (without its arms) in the rest pose, going against `way`."""
        if s.skin_ is None:
            V, F = [], []; inv = s.arm.matrix_world.inverted(); B = s.arm.data.bones; arms = set() if s.four else {b for r, l in s.limbs.items() if r[0] == 'h' for b in l['bones'][:1] + [s.role[r]]}; arms |= {c.name for b in arms for c in B[b].children_recursive}
            for o in s.arm.children_recursive:
                if o.type != 'MESH' or not any(m.type == 'ARMATURE' for m in o.modifiers) or not len(o.data.polygons): continue
                m = np.array(inv @ o.matrix_world); c = np.empty(len(o.data.vertices) * 3, np.float32); (o.data.shape_keys.reference_key.data if o.data.shape_keys else o.data.vertices).foreach_get('co', c); k = len(V)
                V += (c.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]).tolist(); g = {i for i, x in enumerate(o.vertex_groups) if x.name in arms}; out = {v.index for v in o.data.vertices if g and v.groups and max(v.groups, key=lambda e: e.weight).group in g} if g else ()
                F += [[k + i for i in p.vertices] for p in o.data.polygons if not out or not any(i in out for i in p.vertices)]
            s.skin_ = BVHTree.FromPolygons(V, F) if F else False
        o, w = Vector(origin), Vector(way).normalized(); far = 2 * s.H
        if s.skin_:
            hit = s.skin_.ray_cast(o + w * far, -w, far * 1.2)
            if hit[0]: return hit[0], w
        return o + w * .08 * s.H, w

    def wide(s, z0, z1):
        """How far the trunk reaches to the side between two heights: the first skin met from the inside out."""
        s.skin((0, 0, 0), (1, 0, 0)); best = 0
        for i in range(5 if s.skin_ else 0):
            hit = s.skin_.ray_cast(Vector((0, s.at['hips'].y, z0 + (z1 - z0) * i / 4)), Vector((1, 0, 0)), s.H); best = max(best, hit[0].x if hit[0] else 0)
        return best or .1 * s.H

    def mark(s, name, side):
        """A place on its own body for a hand: (role it hangs on, point, palm direction, finger direction, elbow direction, curl)."""
        k = (name, side); g = 1 if side == 'L' else -1; H = s.H; h0 = s.at['head'].z; h = H - h0; y = s.at['head'].y; hz = s.at['hips'].z; V = Vector
        if k in s.marks_: return s.marks_[k]
        T = dict(      # role, inner point, way out, fingers, elbow, curl
            hip=('hips', (0, s.at['hips'].y, hz + .13 * s.torso), (g, .10, 0), (-.05 * g, -.40, -.92), (g, .45, -.45), .85),
            back=('hips', (0, s.at['hips'].y, hz + .35 * s.torso), (.18 * g, 1, 0), (-g, .1, -.15), (g, .6, -.1), .3),
            belly=('chest', (0, s.at['chest'].y, hz + .40 * s.torso), (.22 * g, -1, 0), (-g, -.15, .1), (g, .25, -.7), .3),
            chest=('chest', (0, s.at['chest'].y, hz + .80 * s.torso), (-.10 * g, -1, 0), (-g, -.1, .45), (g, 0, -.8), .25),
            shoulder=('chest', (-.7 * g * abs(s.one['top'].x), s.at['chest'].y, s.shoulder_z - .1 * s.torso), (0, -1, .25), (-g, .3, .5), (.2 * g, -.8, -.6), .35),
            chin=('head', (.02 * g * H, y, h0 + .10 * h), (.12 * g, -1, -.45), (-.35 * g, .25, 1), (.55 * g, -.35, -1), .75),
            mouth=('head', (0, y, h0 + .20 * h), (.05 * g, -1, 0), (-.6 * g, .1, 1), (g, -.3, -.7), .15),
            cheek=('head', (0, y, h0 + .25 * h), (.75 * g, -1, 0), (-.1 * g, .5, 1), (.8 * g, -.4, -.8), .2),
            eyes=('head', (.25 * g * h, y, h0 + .42 * h), (.1 * g, -1, 0), (-.5 * g, .1, 1), (g, -.3, -.6), .2),
            forehead=('head', (0, y, h0 + .68 * h), (.25 * g, -1, .1), (-1 * g, .1, .45), (g, -.3, -.1), .25),
            ear=('head', (0, y, h0 + .40 * h), (g, -.1, 0), (0, .5, 1), (g, -.5, -.4), .3),
            head=('head', (0, y + .02 * H, h0 + .70 * h), (.8 * g, .45, .55), (-.5 * g, .5, .6), (g, -.25, .25), .5),
            top=('head', (.15 * g * h, y, h0 + .85 * h), (.35 * g, -.05, 1), (-.8 * g, .5, 0), (g, -.2, .2), .3))
        if name not in T: raise ValueError(f'No place "{name}" for a hand. There are: {", ".join(T)}, knee, or a point (x, y, z), or an object')
        role, o, out, fin, elb, curl = T[name]; l = s.limbs['hand.' + side]
        for i in range(13):       # arms too short for the place: the nearest one on the way to the shoulder that they reach
            u = i / 12; w = (V(out).normalized() * (1 - u) + V((g, -.45, -.3)).normalized() * u); p, n = s.skin(V(o) + V((0, 0, -.3 * u * h if role == 'head' else 0)), w); f = V(fin).normalized()
            if (p - f * l['long'] * .45 + n * .016 * H - l['top'] - V((0, 0, .02 * H))).length < .80 * sum(l['len']): break
        s.marks_[k] = r = (role, p, -V(out).normalized(), V(fin).normalized(), V(elb).normalized(), curl); return r


class Ground:
    """How high the ground is under a foot: the wide meshes that lie under the character at the beginning (snow, a hill, a road), or the objects named in play(ground=...), stairs for example. Everything in the space of the armature."""
    def __init__(s, arm, what=None):
        s.trees = []; s.pads = []; s.inv = arm.matrix_world.inverted(); s.size = arm.matrix_world.to_scale().z; H = float(arm.get('astrid_height') or 1); p = arm.matrix_world.translation; s.seen = {}; s.names = []
        if what is False: return
        if what is not None:
            for o in what if isinstance(what, (list, tuple)) else [what]: o = bpy.data.objects.get(o) or _no(o) if isinstance(o, str) else o; s._add(o)
        else:
            for o in bpy.context.scene.objects:
                if o.type != 'MESH' or o.hide_render or not len(o.data.polygons) or o.display_type in ('WIRE', 'BOUNDS') or min(o.dimensions.x, o.dimensions.y) < 2.5 * H * s.size or o.find_armature() or any(w in o.name.lower() for w in ('water', 'sea', 'cloud', 'fog', 'haze')): continue
                b = [o.matrix_world @ Vector(c) for c in o.bound_box]
                if not (min(c.x for c in b) <= p.x <= max(c.x for c in b) and min(c.y for c in b) <= p.y <= max(c.y for c in b)): continue
                s._add(o); z = s._ray(s.trees[-1], 0, 0) if s.trees and s.names[-1] == o.name else None
                if z is None or abs(z) > .25 * H: s.trees.pop(); s.names.pop()
        if s.trees and what is None:       # an even floor needs no measuring
            n = [abs(s._at(x * H, y * H)) for x in (-6, -3, -1, 0, 1, 3, 6) for y in (-6, -3, -1, 0, 1, 3, 6)]
            if max(n) < .002 * H: s.trees = []; s.names = []
    def _add(s, o):
        import bmesh
        if any(m.show_viewport and m.type not in ('NODES', 'BEVEL') for m in o.modifiers) and not o.hide_viewport: t = BVHTree.FromObject(o, bpy.context.evaluated_depsgraph_get())
        else: b = bmesh.new(); b.from_mesh(o.data); t = BVHTree.FromBMesh(b); b.free()
        if t: s.trees.append((t, o.matrix_world.copy(), o.matrix_world.inverted())); s.names.append(o.name)
    def _ray(s, tree, x, y):
        t, M, I = tree; up = s.inv.inverted(); a = I @ (up @ Vector((x, y, 60))); b = I @ (up @ Vector((x, y, -60))); hit = t.ray_cast(a, (b - a).normalized(), (b - a).length); return (s.inv @ (M @ hit[0])).z if hit[0] else None
    def _at(s, x, y): return max([z for z in (s._ray(t, x, y) for t in s.trees) if z is not None] + [z for a, b, r, z in s.pads if math.hypot(x - a, y - b) < r], default=0.)
    def __call__(s, x, y):
        if not s.trees and not s.pads: return 0.
        k = round(x, 3), round(y, 3)
        if k not in s.seen: s.seen[k] = s._at(x, y)
        return s.seen[k]


# ---------------------------------------------------------------- one performance: collects what the beats want, then works out every frame

class Play:
    def __init__(s, who, mood='neutral', start=None, face=None, seed=1, ground=None):
        s.placed = {}; s.seen = {}; s.now = bpy.context.scene.frame_start; s.rig = Rig(who); s.arm = s.rig.arm; s.scene = bpy.context.scene; s.fps = s.scene.render.fps / s.scene.render.fps_base; s.k = s.fps / 24; s.seed = seed; s.rng = random.Random(seed)
        s.world = s.arm.matrix_world.copy(); s.inv = s.world.inverted(); s.size = s.world.to_scale().z
        s.st = style(mood); s.moods = [(None, None, s.st)]; s.ramps = defaultdict(list); s.arms = {'L': [], 'R': []}; s.looks = []; s.blinks = []; s.mouth = []; s.contacts = []; s.holds = []; s.events = []; s.marks = set(); s.trouble = []; s.quiet = []; s.busy = []; s.more = defaultdict(list); s.sat = None; s.film = []
        p = s.inv @ Vector((*start[:2], 0)) if start is not None else Vector((0, 0, 0)); s.x, s.y, s.yaw = p.x, p.y, 0.
        if face is not None: s.yaw = s.bearing(face)
        s.high = Ground(s.arm, ground); s.uneven = bool(s.high.trees); s.flights = []; s.z = s.high(s.x, s.y); s.base = [(-1e4, s.x, s.y, s.yaw)]; s.plants = {r: [] for r in s.rig.feet}; s.last = (1, 1); s.lean = s.st['stand'] * (1 if s.rng.random() < .5 else -1)
        for r in s.plants: s.plants[r] = [dict(on=-1e4, off=None, heel=0, **s.stance(r, s.lean))]
        s.ramps['lean'].append((-1e4, -9999, s.lean, 0, 0, 0)); s.first = None

    # places

    def point(s, what):
        """A place in the space of the armature: (x, y, z) of the world, an object, a character (its face), "camera"."""
        if isinstance(what, str) and what == 'camera':
            what = s.scene.camera; m = 'There is no camera yet, so "camera" is straight ahead. Play again when it stands'
            if what is None: m in s.trouble or s.trouble.append(m); fx, fy = s.place(3 * s.rig.H, 0); return Vector((fx, fy, s.rig.eye.z))
        if isinstance(what, str): what = bpy.data.objects.get(what) or _no(what)
        if isinstance(what, bpy.types.Object):
            if what.is_evaluated: pass
            elif what.name in s.placed: return s.placed[what.name] @ (sum((Vector(c) for c in what.bound_box), Vector()) / 8)
            elif what != s.arm and s.moves(what):       # where it is at this moment of the story, not where the scene happens to stand
                key = what.name, round(s.now)
                if key not in s.seen:
                    with _alone(*_line(what)) as (solo, vl): s.seen[key] = s.point(solo.frame(round(s.now), what)[0])
                return s.seen[key].copy()
            if what.get('astrid_roles') and what.name != s.arm.name: b = json.loads(what['astrid_roles']).get('head'); pb = what.pose.bones.get(b or ''); w = what.matrix_world @ ((pb.head + pb.tail) / 2) if pb else what.matrix_world.translation
            elif what.type in ('MESH', 'CURVE', 'FONT', 'SURFACE'): w = what.matrix_world @ (sum((Vector(c) for c in what.bound_box), Vector()) / 8)
            else: w = what.matrix_world.translation
            return s.inv @ w
        w = Vector(what); return s.inv @ (w if len(w) == 3 else Vector((w.x, w.y, 0)))
    def moves(s, o): return any(a.animation_data and (a.animation_data.action or a.animation_data.drivers) or a.constraints for a in _line(o))
    def matrix(s, o):
        """An object in the space of the armature at this moment of the story."""
        if o.name in s.placed: return s.placed[o.name].copy()
        if not s.moves(o): return s.inv @ o.matrix_world
        with _alone(*_line(o)) as (solo, vl): return s.inv @ solo.frame(round(s.now), o)[0].matrix_world
    def track(s, what, T):
        """The same for every frame. Things that move are followed."""
        o = s.scene.camera if what == 'camera' else bpy.data.objects.get(what) if isinstance(what, str) else what if isinstance(what, bpy.types.Object) else None
        if not o or not s.moves(o): return np.repeat(np.array(s.point(what))[None], len(T), 0)
        with _alone(*_line(o)) as (solo, vl):
            out = []
            for t in T: out.append(s.point(solo.frame(t, o)[0])[:])
        return np.array(out)
    def bearing(s, what, x=None, y=None):
        """Turn needed to look at something from where it stands. A number is an angle of the world, 0 looks along -Y."""
        if isinstance(what, (int, float)): return float(what) - math.degrees(s.world.to_euler().z)
        p = s.point(what); return math.degrees(math.atan2(p.x - (s.x if x is None else x), -(p.y - (s.y if y is None else y))))
    def place(s, fwd=0, left=0, x=None, y=None, yaw=None):
        x, y, a = s.x if x is None else x, s.y if y is None else y, math.radians(s.yaw if yaw is None else yaw); return x + fwd * math.sin(a) + left * math.cos(a), y - fwd * math.cos(a) + left * math.sin(a)
    def foot(s, r, x, y, yaw, width=None, out=None, fwd=0):
        """Where a foot stands when the body is at x, y."""
        f = s.rig.feet.get(r) or dict(ref=Vector((.07 * s.rig.H, 0, 0))); g = 1 if r[-1] == 'L' else -1; w = abs(f['ref'].x) * (s.st['width'] if width is None else width); px, py = s.place(fwd - (f['ref'].y - s.rig.center.y), g * w, x, y, yaw)
        return dict(x=px, y=py, yaw=yaw + g * (s.st['toes_out'] if out is None else out) * (0 if s.rig.four else 1))
    def stance(s, r, lean):
        """Where a foot stands at rest: the one without weight a little before the other and turned out more."""
        g = 1 if r[-1] == 'L' else -1; free = 0 if s.rig.four else _clamp(-g * lean / .6, 0, 1); return s.foot(r, s.x, s.y, s.yaw, fwd=(1.0 * free - .35 * (0 if s.rig.four else 1 - free)) * s.st['stagger'] * s.rig.leg, out=s.st['toes_out'] + 9 * free, width=s.st['width'] * (1 + .12 * free))
    def ground(s, r, p):
        """Height and slope under a foot that stands at p: (height, degrees down to the front, degrees down to its left)."""
        if not s.uneven: return 0., 0., 0.
        f = s.rig.feet[r]; w = .035 * s.rig.H; at = lambda fwd, left: s.high(*s.place(fwd, left, p['x'], p['y'], p['yaw'])); b, h = -f['ball'].y, -f['heel'].y; zb, zh, zl, zr = at(b, 0), at(h, 0), at(.4 * b, w), at(.4 * b, -w); line = [at(h + (b * 1.4 - h) * i / 6, 0) for i in range(7)]
        if max(abs(z - (line[0] + (line[-1] - line[0]) * i / 6)) for i, z in enumerate(line)) > .02 * s.rig.H: return max(line), 0., 0.       # the edge of a stair: flat on the upper one
        fwd = _clamp(math.degrees(math.atan2(zh - zb, b - h)), -28, 28); side = _clamp(math.degrees(math.atan2(zr - zl, 2 * w)), -14, 14)
        return zh + (zb - zh) * (0 - h) / (b - h), fwd, side

    # notes for later

    def go(s, name, t0, t1, by, snap=None, antic=None, over=None, lag=True):
        """Moves a channel by an amount from t0 to t1 and leaves it there."""
        if abs(by) < 1e-6: return
        part = name.split('_')[0]; d = LAG.get(part, 0) * s.st['loose'] * s.k if lag else 0
        s.ramps[name].append((t0 + d, t1 + d, by, s.st['snap'] if snap is None else snap, s.st['antic'] if antic is None else antic, s.st['over'] if over is None else over))
    def seq(s, t, poses, back=12, amount=None, tempo=None, snap=None, antic=None, over=None):
        """Pose after pose: (frames to get there, {channel: value}, frames to stay). What a pose leaves out goes back. Returns when the last hold ends."""
        a = s.st['big'] if amount is None else amount; q = (s.st['tempo'] if tempo is None else tempo) * s.k; now = defaultdict(float); names = {c for _, p, _ in poses for c in p}; start = t
        for i, (move, pose, stay) in enumerate(poses):
            t1 = t + max(1, move * q); t2 = t1 + stay * q
            for c in names:
                if c.startswith('hand'):
                    for side in SIDES if c == 'hands' else (c[-1],):
                        if c in pose: s.hand(side, t, t1, pose[c], snap=snap, antic=antic, over=over)
                        elif i and any(c in p for _, p, _ in poses[:i]) and c in poses[i - 1][1]: s.hand(side, t, t1, None)
                    continue
                v = pose.get(c, 0) * (1 if c.startswith('face:') else a); d = v - now[c]; now[c] = v; creep = min(.16, .05 + .003 * stay * q / s.k) if stay * q > 5 * s.k else 0
                s.go(c, t, t1, d * (1 - creep), snap, antic, over); s.go(c, t1, t2, d * creep, 0, 0, 0)
            s.marks |= {round(t1), round(t2)}; t = t2
        if back is not None:
            for c, v in now.items(): s.go(c, t, t + back * q, -v, .1, 0, over)
            for c in names:
                if c.startswith('hand') and c in poses[-1][1]: [s.hand(side, t, t + back * q, None) for side in (SIDES if c == 'hands' else (c[-1],))]
        return t
    def known(s, pose):
        """A wrong name in a pose is an error, not silence."""
        for c in pose:
            if c not in CHANNELS and not c.startswith('face:') and not (c.startswith('curl_') and c[-1] in SIDES): raise ValueError(f'A pose has no "{c}". It has: {", ".join(CHANNELS)}, face:smile and so on')
    def _arm(s, side, d):
        """Turn of the upper arm and of the forearm for angles in degrees, and where that puts the hand, seen from the shoulder."""
        g = 1 if side == 'L' else -1; w = Vector((-math.radians(d['fwd']), -g * math.radians(d['out']), 0)); l1, l2 = s.rig.limbs['hand.' + side]['len']; A = (Quaternion(w.normalized(), w.length) if w.length > 1e-6 else Quaternion()) @ _q(0, -g * d['twist']); F = A @ _q(-d['elbow']); down = Vector((0, 0, -1)); return A, F, A @ down * l1 + F @ down * l2
    def _spot(s, side, goal, t):
        """Roughly where a goal is, seen from the shoulder."""
        goal = goal(t) if callable(goal) else goal; free = {c: s.st['arm_' + c if c != 'elbow' else c] for c in ('fwd', 'out', 'twist', 'elbow')}; top = s.rig.limbs['hand.' + side]['top']
        if goal == 'knee': return Vector((0, -.15, -.35)) * s.rig.H
        if isinstance(goal, str): return s.rig.mark(goal, side)[1] - top
        if goal and ('to' in goal or 'prop' in goal): p = Vector(goal['to'][0] if isinstance(goal['to'], np.ndarray) else goal['to']) if 'to' in goal else goal['prop']['at0'] @ goal['prop']['grip'][side][0]; p = _q(0, -s.yaw) @ (p - Vector((s.x, s.y, s.z))) - top; return p if p.length < sum(s.rig.one['len']) else p.normalized() * sum(s.rig.one['len'])
        return s._arm(side, {**free, **(goal if goal and 'film' not in goal else {})})[2]
    def hand(s, side, t0, t1, goal, snap=None, antic=None, over=None, **more):
        """Takes a hand somewhere. goal: a place on the body ("chin"), {"to": point or object}, {"fwd":, "out":, "twist":, "elbow":, "palm":, "wrist":, "curl":} in degrees, a function of the frame, or None: lets it hang again."""
        if 'hand.' + side not in s.rig.limbs or s.rig.four: return
        if not more.pop('own', False) and (h := next((h for h in s.holds if h['t1'] is None and h['kind'] in (side, 'both')), None)):       # gestures leave a full hand alone, and hanging means carrying
            if goal is not None or h['kind'] == 'both' or not h.get('carry'): return
            goal = h['carry']
        if goal is None and s.sat and s.sat.get('hands'): goal = s.sat['hands'][side]       # who sits puts it back on the knee
        l = LAG['arm'] * s.st['loose'] * s.k if goal is None or isinstance(goal, dict) and 'to' not in goal else 0
        old = s.arms[side][-1]['goal'] if s.arms[side] else None; snap = s.st['snap'] if snap is None else snap; a, b = s._spot(side, old, t0), s._spot(side, goal, t1); far = (a.angle(b, 0) * (a.length + b.length) / 2 + abs(a.length - b.length)) / s.rig.H + .25 * ((goal == 'back') != (old == 'back')); lack = far / (.075 + .05 * (snap > .4)) * s.k - (t1 - t0)       # an arm is not a whip: too short a time grows, backwards when it has to hit something
        if lack > 0:
            if goal is None: t1 += lack
            else: t0 -= .7 * lack; t1 += 0 if isinstance(goal, dict) and ('to' in goal or 'prop' in goal) else .3 * lack
        high = ('chin', 'mouth', 'cheek', 'eyes', 'forehead', 'ear', 'head', 'top')
        if isinstance(goal, str) and goal in high and old != goal or goal is None and isinstance(old, str) and old in high:       # up and down in front of the body, never through it
            s.arms[side].append(dict(t0=t0, t1=t0 + .62 * (t1 - t0), goal=dict(fwd=54, out=20, twist=8, elbow=108, curl=.4), snap=0, antic=0, over=0)); t0 += .34 * (t1 - t0)
        elif (goal == 'back') != (old == 'back'):       # and round the side when it goes behind it
            s.arms[side].append(dict(t0=t0, t1=t0 + .6 * (t1 - t0), goal=dict(fwd=-30, out=30, twist=28, elbow=42, curl=.4), snap=0, antic=0, over=0)); t0 += .45 * (t1 - t0)
        s.arms[side].append(dict(t0=t0 + l, t1=t1 + l, goal=goal, snap=snap, antic=(s.st['antic'] if antic is None else antic) * _clamp((t1 - t0) / s.k / 8 - .75, 0, 1), over=(s.st['over'] if over is None else over) if l else 0, **more))       # a wind-up shorter than 3 frames is a twitch
    def idle(s, a, t0, t1):
        """Is this hand free all the time: nothing in it, and not on the body."""
        L = sorted(s.arms[a], key=lambda l: l['t0']); g = [l['goal'] for l in [l for l in L if l['t0'] <= t0][-1:] + [l for l in L if t0 < l['t0'] < t1]]
        return 'hand.' + a in s.rig.limbs and not any(h['t1'] is None and h['kind'] in (a, 'both') for h in s.holds) and not any(isinstance(x, str) or x and not callable(x) and 'to' in x for x in g)
    def look(s, t, at, how='', head=None):
        s.looks.append(dict(t=t, at=at, how=how, head=head))
    def note(s, do, t, **more): s.events.append(dict(do=do, frame=round(t, 1), **more))
    def step(s, r, t0, t1, x, y, yaw, **how):
        """Lifts a foot at t0 and puts it down at t1."""
        if r not in s.plants: return {}
        old = s.plants[r][-1]
        if t0 < old['on'] + 1: t0 = old['on'] + 1; t1 = max(t1, t0 + 2)
        old['off'] = t0; st = s.st; far = math.hypot(x - old['x'], y - old['y']) / s.rig.leg; big = _clamp(far / (2 * st['step']), .12, 1); old['push'] = how.pop('push', st['push']) * big ** .6
        new = dict(on=t1, off=None, x=x, y=y, yaw=yaw, heel=how.pop('heel', st['heel']) * (big ** .7 if st['heel'] > 0 else 1), ground=s.ground(r, dict(x=x, y=y, yaw=yaw)), lift=how.pop('lift', st['lift']) * (.55 + .45 * big), **how); s.plants[r].append(new); s.marks |= {round(t1), round((t0 + t1) / 2)}
        w = s.world @ Vector((x, y, new['ground'][0])); s.note('step', t1, side=r, at=[round(v, 3) for v in w], hard=round(_clamp(.35 + .5 * big + .3 * (st['step'] > 1.2), 0, 1), 2)); return new
    def move(s, t, x=None, y=None, yaw=None):
        s.x, s.y = s.x if x is None else x, s.y if y is None else y; s.yaw = s.yaw if yaw is None else yaw; s.z = s.high(s.x, s.y); s.base.append((t, s.x, s.y, s.yaw))

    # working it out

    def arr(s, name):
        return sum((d * _ramp(s.T, t0, t1, sn, an, ov) for t0, t1, d, sn, an, ov in s.ramps.get(name, ())), np.zeros(len(s.T))) + sum((f(s.T) for f in s.more.get(name, ())), 0)
    def sty(s, name):
        g = (lambda d: d.get(name, 0)) if name in NEUTRAL else (lambda d: d['face'].get(name[5:], 0)); a = np.full(len(s.T), float(g(s.moods[0][2])))
        late = next((v for c, v in WAKE.items() if name.startswith(c)), 0) * s.k
        for t0, t1, d in s.moods[1:]: a = a + (g(d) - a) * _ramp(s.T, t0 + late, t1 + late, .2)
        return a

    def _feet(s):
        T, k, leg = s.T, s.k, s.rig.leg; out = {}
        for r, P in s.plants.items():
            f = s.rig.feet[r]; n = len(T); X = np.zeros((n, 3)); gz = np.zeros(n); sl = np.zeros((n, 2)); yaw = np.zeros(n); phi = np.zeros(n); down = np.zeros(n); flat = np.ones(n); rise = np.zeros(n); g = 1 if r[-1] == 'L' else -1; other = s.plants.get(r[:-1] + ('R' if g > 0 else 'L'))
            for j, p in enumerate(P):
                off = p['off'] if p['off'] is not None else 1e9; m = (T >= p['on'] - 1e-6) & (T <= off + 1e-6); p.setdefault('ground', None); p['ground'] = p['ground'] or s.ground(r, p); X[m] = p['x'], p['y'], 0; gz[m] = p['ground'][0]; sl[m] = p['ground'][1:]; yaw[m] = p['yaw']; down[m] = 1; h = p.get('heel', 0); fl = (2.8 if h > 0 else 6) * k * p.get('soft', 1); a = np.zeros(n)
                if h: a = -h * (1 - _ease((T - p['on']) / fl, .3))
                if p['off'] is not None and p.get('push'): d = off - max(p['on'], off - 1.45 * s.st['pace'] * k); u = np.clip((T - (off - .56 * d)) / (.56 * d), 0, 1); a = np.where(u > 0, np.maximum(a, 0) + p['push'] * u ** 1.8, a)
                phi[m] = a[m]
                if p['off'] is None or j + 1 >= len(P): continue
                q = P[j + 1]; m = (T > off + 1e-6) & (T < q['on'] - 1e-6)
                if not m.any(): continue
                u = (T[m] - off) / (q['on'] - off); flat[m] = 1 - .75 * _ease(u / .4); rise[m] = .014 * s.rig.H * _ease(np.minimum(u, 1 - u) / .3); v = np.minimum(1, u / (1 - min(.14, 1.4 * k / (q['on'] - off)))); e = v * v * (3 - 2 * v); a0 = np.array([p['x'], p['y']]); a1 = np.array([q['x'], q['y']]); X[m, :2] = a0 + (a1 - a0) * e[:, None]; w = a1 - a0; q['ground'] = q.get('ground') or s.ground(r, q); z0, z1 = p['ground'][0], q['ground'][0]; gz[m] = z0 + (z1 - z0) * (u if q.get('air') else _ease(u / .55) if z1 > z0 else _ease((u - .35) / .65)); sl[m] = np.array(p['ground'][1:]) + (np.array(q['ground'][1:]) - np.array(p['ground'][1:])) * e[:, None]; L = np.linalg.norm(w)
                o = next((x for x in other or () if x['on'] <= off and (x['off'] or 1e9) >= q['on']), None)       # not through the leg it stands on
                if o and L > .02 * leg:
                    c = np.array([o['x'], o['y']]) - a0; v = _clamp(c @ w / (L * L), 0, 1); side = np.array([math.cos(math.radians(p['yaw'])), math.sin(math.radians(p['yaw']))]) * g; near = (a0 + w * v - (a0 + c)) @ side; clear = 1.35 * abs(f['ref'].x)
                    if 0 < v < 1 and near < clear and not s.rig.four: X[m, :2] += side * (clear - near) * .8 * np.sin(np.pi * u)[:, None] ** 1.3
                if s.uneven and not q.get('air'):       # over the edge of a stair, not through it
                    ya = np.radians(p['yaw'] + _wrap(q['yaw'] - p['yaw']) * e); tip = 1.5 * f['ball'].y; h = np.array([max(s.high(x, y), s.high(x - tip * math.sin(a_), y + tip * math.cos(a_)), s.high(x + tip * .4 * math.sin(a_), y - tip * .4 * math.cos(a_))) for (x, y), a_ in zip(X[m, :2], ya)]); d = max(1, round(1.5 * k)); h = np.max([np.pad(h, d, 'edge')[j:len(h) + j] for j in range(2 * d + 1)], 0); gz[m] += np.maximum(h - gz[m], 0) * _ease(u / .3) * _ease((1 - u) / .2)
                push = p.get('push', 0); h = q.get('heel', 0); X[m, 2] = q['lift'] * leg * np.sin(np.pi * u ** .9) ** 1.55 if not q.get('high') else q['lift'] * leg * _through([(0, 0), (.36, 1), (.75, .42), (1, 0)], u)
                if q.get('air'): X[m, 2] += q['air'](u) * leg
                phi[m] = _through([(0, push), (.12, push * 1.12), (.58, push * .22 - max(h, 0) * .3), (.88, -h), (1, -h)], u); yaw[m] = p['yaw'] + _wrap(q['yaw'] - p['yaw']) * e
            roll = (s.arr('roll') + s.arr('roll_' + r[-1])) if r[0] == 'f' else 0; phi = phi + roll * down; ph = np.radians(phi); fore = (ph > 0) | bool(s.rig.four and f['toe']); hz = np.where(fore, s.rig.at[f['toe']].z if f['toe'] else 0, 0); z = s.rig.limbs[r]['end'].z - hz; piv = np.where(fore, f['ball'].y, f['heel'].y); dy = 0 - piv; c, sn = np.cos(ph), np.sin(ph); ly, lz = piv + dy * c - z * sn, hz + dy * sn + z * c; lx = 0; cy, sy = np.cos(np.radians(yaw)), np.sin(np.radians(yaw))       # a paw turns about its toes, the hock can lie down
            low = s._sole(r, lz, ph, flat)
            lz = lz + np.maximum(np.maximum(rise - low, 0), np.where(ph <= 0, .7 * rise - X[:, 2], 0)) * (rise > 0)       # toes and heels do not scrape
            A = np.stack([X[:, 0] + lx * cy - ly * sy, X[:, 1] + lx * sy + ly * cy, X[:, 2] + lz], 1); out[r] = dict(X=X, A=A, yaw=yaw, phi=phi, down=down, flat=flat, gz=gz, slope=sl)
        return out

    def _sole(s, r, z, ph, flat):
        """The height of the tip of the foot, from the height of the ankle and how far the heel is up."""
        f = s.rig.feet[r]; end = s.rig.limbs[r]['end']; c, sn = np.cos(ph), np.sin(ph)
        if not f['toe']: return z - end.z * c + f['ball'].y * sn
        at = s.rig.at[f['toe']]; tip = s.arm.data.bones[s.rig.role[f['toe']]].tail_local; b = ph - np.clip(ph, -1.05 if s.rig.four else 0, 1.05) * flat; return z + f['ball'].y * sn + (at.z - end.z) * c + (tip.y - at.y) * np.sin(b) - at.z * np.cos(b)

    def _body(s):
        """All channels for all frames, before a bone is touched."""
        T, k, rig, leg = s.T, s.k, s.rig, s.rig.leg; n = len(T); st = {c: s.sty(c) for c in NEUTRAL}; ch = lambda c: s.arr(c); b = _through(s.base, T); b[:, :2] = _soft(b[:, :2], 1.3 * k); F = s.feet_ = s._feet(); fps = s.fps
        yaw = b[:, 2]; ya = np.radians(yaw); fw = np.stack([np.sin(ya), -np.cos(ya)], 1); lf = np.stack([np.cos(ya), np.sin(ya)], 1); xy = b[:, :2]; vel = np.gradient(xy, axis=0) * fps if n > 1 else xy * 0; speed = _soft((vel * fw).sum(1), 2 * k); acc = np.gradient(speed) * fps if n > 1 else speed * 0
        go = np.clip(np.linalg.norm(vel, axis=1) / (.35 * leg * 2), 0, 1); go = _soft(go, 2 * k); lean_ = np.clip(ch('lean'), -1, 1); pace = float(np.median([p for _, p in s.contacts])) if s.contacts else 12 * k; 
        two = 'foot.L' in F and 'foot.R' in F and not rig.four; W = lean_; D = np.zeros(n); lat = np.zeros(n); mid = np.zeros(n)
        if two:
            L, R = F['foot.L'], F['foot.R']; raw = L['down'] - R['down']; busy = _soft(np.abs(raw), .3 * pace); own = _soft(raw, max(.19 * pace, 1.2)); busy = np.clip(busy * 1.6, 0, 1); W = own * 1.0 + lean_ * (1 - busy)
            a, c = ((L['A'][:, :2] - xy) * lf).sum(1), ((R['A'][:, :2] - xy) * lf).sum(1); la, lc = _soft(np.where(L['down'] > 0, a, abs(rig.feet['foot.L']['ref'].x)), 1.5 * k), _soft(np.where(R['down'] > 0, c, -abs(rig.feet['foot.L']['ref'].x)), 1.5 * k)
            on = np.maximum(go, _soft(np.any([(T > c - 1.1 * p) & (T < c + .3 * p) for c, p in s.contacts], axis=0) * 1.0, 2 * k)) if s.contacts else go       # steps on the spot: nobody puts all the weight on each foot, that looks like a lurch in a close shot
            lat = ((.5 + .5 * W) * la + (.5 - .5 * W) * lc) * (st['sway'] * on + .82 * (1 - on)); d = ((L['A'] - R['A'])[:, :2] * fw).sum(1); D = np.clip(_soft(d, .07 * pace) / np.maximum(st['step'] * leg, .05), -1.25, 1.25)
            mid = (((.5 + .5 * W) * ((L['A'][:, :2] - xy) * fw).sum(1) + (.5 - .5 * W) * ((R['A'][:, :2] - xy) * fw).sum(1))) * (1 - on) * .7
        s.W, s.D, s.go_ = W, D, go
        ph = None; bob = np.zeros(n)
        if s.contacts:
            K, A_ = [], []; c = sorted(s.contacts); K.append((c[0][0] - c[0][1], -1)); A_.append((c[0][0] - c[0][1], 0))
            for i, (t, p) in enumerate(c):
                if i and t - c[i - 1][0] > 1.7 * p: A_ += [(c[i - 1][0] + c[i - 1][1], 0), (t - p, 0)]; K += [(c[i - 1][0] + c[i - 1][1], len(K) - 1), (t - p, len(K))]
                K.append((t, len(K) - 1)); A_.append((t, 1))
            A_.append((c[-1][0] + 1.2 * c[-1][1], 0)); K.append((c[-1][0] + c[-1][1], len(K) - 1)); ph = np.interp(T, *zip(*K)); bob = _through(A_, T); s.phase = ph
            wave = np.cos(2 * math.pi * (ph - st['drop'])); wave1 = np.cos(2 * math.pi * (ph - st['drop'] - .12 * st['loose']))
        else: wave = wave1 = np.zeros(n)
        # breath: chest and shoulders rise, quicker after effort; chest first, then shoulders
        rate = st['breath'] / 60 * (1 + .8 * np.clip(_soft(np.abs(speed) / leg - 1.6, 12 * k), 0, 1)) ; deep = st['breath_deep']; br = np.cumsum(rate) / fps + s.rng.random(); br = np.sin(2 * math.pi * br) + .25 * np.sin(4 * math.pi * br); calm = 1 - .65 * go
        N = lambda i, per: _noise(T, s.seed * 101 + i, per * k) * st['fidget'] * calm
        shiver = lambda deg, late=0: deg * st['tremble'] * (.65 + .45 * _noise(T, s.seed * 101 + 40, 34 * k)) * np.sin(T / k * 2.1 - late)
        lean_in = np.degrees(np.arctan(np.clip(_soft(acc, 1.5 * k), -7, 7) / 9.8)) * .75; turning = np.gradient(yaw) * fps if n > 1 else yaw * 0; bank = np.degrees(np.arctan(np.radians(_soft(turning, 3 * k)) * speed / 9.8)) * .8
        walk = go * np.sign(speed + 1e-9)
        if rig.four: st['hips_pitch'] = st['hips_pitch'] * .1; st['chest_pitch'] = st['chest_pitch'] * .12; lean_in = lean_in * .12; st['lean'] = st['lean'] * .3; st['shoulders'] = st['shoulders'] * .25; st['shoulders_fwd'] = st['shoulders_fwd'] * .15        # a back that lies flat, whatever the mood
        hp = st['hips_pitch'] + ch('hips_pitch') + .45 * st['lean'] * walk + .4 * lean_in; ht = ch('hips_turn') - st['hip_turn'] * D; one = np.clip(W / .6, -1.3, 1.3) * (1 - go) * (1 - np.clip(ch('sit'), 0, 1)) * (1 if two else 0); hr = ch('hips_tilt') - 1.8 * st['hip_tilt'] * W * go - st['hip_drop'] * one + .5 * bank + .4 * N(1, 90); ht = ht + .5 * st['hip_drop'] * one; ht = ht - 5 * ch('wag') * np.sin(2 * math.pi * 2.6 * T / fps - .5) * (1 - .7 * go)
        cp = st['chest_pitch'] + ch('chest_pitch') + st['lean'] * walk + lean_in - 1.7 * deep * br - 1.6 * bob * wave1 * np.clip(st['bob'] / .02, .4, 2) + .5 * N(2, 110)
        ct = .35 * ch('hips_turn') + ch('chest_turn') + st['chest_turn'] * _late(D, 1.2 * k) + .7 * N(3, 130); cr = ch('chest_tilt') + 1.1 * st['hip_tilt'] * _late(W, 1.5 * k) * go + .62 * st['hip_drop'] * _late(one, 2 * k) + bank + .5 * N(4, 120) + shiver(.32)
        s.hipq, s.chestq = (hp, yaw + ht, hr), (cp, yaw + ct, cr)
        keep = rig.torso * np.sin(np.radians(cp - .3 * hp)) * (.42 - .30 * go)        # bent forward, the seat goes back: it does not fall over
        up = (st['hips_up'] * (1 - np.clip(ch('sit'), 0, 1)) + ch('hips_up') + ch('hips_air') - st['bob'] * bob * wave) * leg
        lat = lat + ch('hips_side') * leg + .004 * leg * N(5, 100); fwd = mid + (ch('hips_fwd') + st['hips_fwd'] * (1 - .6 * go) * (1 - np.clip(ch('sit'), 0, 1))) * leg - keep + .004 * leg * N(6, 140)
        rest = rig.at['hips'] - rig.center; pos = np.stack([xy[:, 0] + lf[:, 0] * lat + fw[:, 0] * (fwd - rest.y), xy[:, 1] + lf[:, 1] * lat + fw[:, 1] * (fwd - rest.y), rest.z + up + s._land(F, xy)], 1)
        # a leg is only so long: the hips come down before a knee snaps straight
        cap = np.full(n, 1e9)
        for r in ('foot.L', 'foot.R'):
            if r not in F: continue
            j = rig.limbs[r]['top'] - rig.at['hips']; q = np.array([(_q(a, b_, c) @ j)[:] for a, b_, c in zip(*s.hipq)]); J = pos + q; d = np.hypot(*(J[:, :2] - F[r]['A'][:, :2]).T); reach = sum(rig.limbs[r]['len']) * .988; lim = F[r]['A'][:, 2] + F[r]['gz'] + np.sqrt(np.maximum(reach ** 2 - d ** 2, (.25 * reach) ** 2)) - q[:, 2]; cap = np.minimum(cap, lim)
        m = max(1, round(1.6 * k)); low = np.minimum(pos[:, 2], cap); low = np.min([np.pad(low, m, 'edge')[j:n + j] for j in range(2 * m + 1)], 0) if go.max() > .1 else low; w = .012 * leg; low = _soft(low, 1.1 * k); low = low - w * np.logaddexp(0, (low - cap) / w); pos[:, 2] = low; s.pos = pos       # no knee snaps straight
        for r in F: d = np.nonzero(F[r]['down'] > 0)[0]; F[r]['air'] = _ease(np.abs(T - T[d[np.clip(np.searchsorted(d, np.arange(n)), 0, len(d) - 1)]]) / (3 * k)) * _ease(np.abs(T - T[d[np.clip(np.searchsorted(d, np.arange(n), 'right') - 1, 0, len(d) - 1)]]) / (3 * k)) if len(d) else np.ones(n)
        for r in F:       # a fast foot passes under the hip, half a leg away from it, not through it
            l = rig.limbs[r]; L = sum(l['len']); J = pos + np.array([(_q(*x) @ (l['top'] - rig.at['hips']))[:] for x in zip(*s.hipq)]); A = F[r]['A']; d = np.hypot(*(J[:, :2] - A[:, :2]).T)
            z = A[:, 2] - l['end'].z; lim = np.maximum(J[:, 2] - F[r]['gz'] - .52 * L * np.exp(-(d / (.62 * L)) ** 2) - l['end'].z, .12 * L); w = .05 * L; A[:, 2] -= np.where(F[r]['down'] > 0, 0, np.minimum(w * np.logaddexp(0, (z - lim) / w), np.clip(s._sole(r, A[:, 2], np.radians(F[r]['phi']), F[r]['flat']) - .012 * rig.H, 0, np.maximum(z, 0))))
        # arms hang from the chest and swing against the legs, like something with weight
        al = sum(rig.one['len']); hz = 1.75 * math.sqrt(.6 / max(al * s.size, .15)) ** .5; sw = _swing(D, max(hz, 2.7 * fps / (2 * pace)), .42, fps) * .9; ew = _late(sw, 1.5 * k * float(np.median(st['loose']))); s.free = {}
        clear = 0
        if not rig.four: x = abs(rig.one['top'].x); clear = math.degrees(math.asin(_clamp((rig.wide(rig.at['hips'].z - .1 * rig.torso, rig.at['hips'].z + .55 * rig.torso) + .028 * rig.H - x) / (.82 * al), -.2, .8)))
        for g, side in ((1, 'L'), (-1, 'R')):
            a = -g * sw; e = -g * ew; f = np.where(a > 0, a, .72 * a)
            own = g * np.tanh(4 * lean_) * (1 - go); odd = g * (1 if s.seed % 2 else -1) * np.clip((st['elbow'] - 60) / 45, 0, 1); s.free[side] = dict(fwd=st['arm_fwd'] + 7 * odd + 5 * own + st['swing'] * f + 1.3 * N(10 + g, 90), out=np.maximum(st['arm_out'], clear) + 2.5 * np.abs(D) * go + .8 * N(14 + g, 120) + 1.2 * (1 - go) * g * -lean_, twist=st['arm_twist'] + 7 * a, elbow=np.maximum(st['elbow'] + st['elbow_swing'] * (.35 + .65 * e) * np.clip(np.abs(D) * 1.3 + go, 0, 1) + 2 * N(18 + g, 100) + 9 * own + 11 * odd + shiver(1.1, 2 + g), 2), palm=0 * f, wrist=st['wrist'] + 5 * e, curl=np.clip(st['curl'] + .05 * N(22 + g, 80), 0, 1))
        s.shoulder = {side: (st['shoulders'] + ch('shoulders') + ch('shoulder_' + side) + shiver(.65, 1) + 2.6 * deep * _late(br, 2 * k) + 2.0 * bob * _late(wave, 2 * k) * np.clip(st['bob'] / .03, 0, 1.5) * -1, st['shoulders_fwd'] + ch('shoulders_fwd') + 3.5 * -g * sw * go) for g, side in ((1, 'L'), (-1, 'R'))}
        s.headbase = (st['head_pitch'] + ch('head_pitch') - .8 * bob * _late(wave, 3 * k) * np.clip(st['bob'] / .02, .5, 2) + 1.0 * deep * _late(br, 2 * k) + .9 * N(7, 95), ch('head_turn') + 1.1 * N(8, 125) + shiver(.45, 1.6), st['head_tilt'] * s._sides(T) - (.35 * st['hip_drop'] * _late(one, 4 * k) if two else 0) + ch('head_tilt') + st['head_sway'] * _late(W, 2.5 * k) * go * (1 if not rig.four else 0) + .9 * N(9, 150))
        s.stc = st; s.yaws = yaw; s.film_ = [s._filmed(d) for d in s.film]; s.xy = xy; s.speed = speed; s.knee = st['knees_out'] + ch('knees_out') + 60 * np.clip(-(up / leg) - .08, 0, .5)

    def _sides(s, T):
        """1 or a little less, and at every second or third look to the other side."""
        r = random.Random(s.seed * 23 + 4); a = np.ones(len(T)); now = 1.
        for l in sorted(s.looks, key=lambda l: l['t']):
            if l['how'] == 'eyes' or l['t'] <= T[0]: continue
            new = -math.copysign(1, now) * r.uniform(.6, 1) if r.random() < .5 else math.copysign(r.uniform(.45, 1.1), now); a = a + (new - now) * _ramp(T, l['t'] + 2 * s.k, l['t'] + 15 * s.k, .1); now = new
        return a

    def _land(s, F, xy):
        """Height of the ground under the body, from the feet, or from the place where there are none."""
        if not s.uneven: return np.zeros(len(s.T))
        if F: g = np.mean([f['gz'] for f in F.values()], 0)
        else: g = np.array([s.high(*p) for p in xy])
        for t0, t1, z0, z1 in s.flights: m = (s.T > t0) & (s.T < t1); g[m] = z0 + (z1 - z0) * (s.T[m] - t0) / (t1 - t0)
        if s.rig.four and len(F) == 4:       # a back that follows the hill
            fore, hind = (np.mean([F[q + a]['gz'] for a in SIDES], 0) for q in ('hand.', 'foot.')); far = max(.1, s.rig.at['foot.L'].y - s.rig.at['hand.L'].y); a = _soft(np.degrees(np.arctan2(hind - fore, far)), 3 * s.k); s.hipq = (s.hipq[0] + a, *s.hipq[1:]); s.chestq = (s.chestq[0] + a, *s.chestq[1:])
        return _soft(g, 2.5 * s.k)

    def _filmed(s, d):
        """Lays a recording over hips, chest and feet, with soft ends."""
        T, k = s.T, s.k; t = d['T']; w = _ease((T - t[0]) / (6 * k)) * (1 - _ease((T - t[-1]) / (9 * k))) * ((T >= t[0]) & (T <= t[-1] + 9 * k)); g = lambda A: np.stack([np.interp(T, t, c) for c in np.asarray(A, float).reshape(len(t), -1).T], 1); mix = lambda a, b: a + (b - a) * w; s.pos = s.pos + (g(d['pos']) - s.pos) * w[:, None]
        H, C = g(d['hips']), g(d['chest']); s.hipq = tuple(mix(a, H[:, i]) for i, a in enumerate(s.hipq)); s.chestq = tuple(mix(a, C[:, i]) for i, a in enumerate(s.chestq)); s.yaws = mix(s.yaws, _soft(.5 * (H[:, 1] + C[:, 1]), 4 * k))
        for r, (A, yaw, phi) in d['feet'].items():
            F = s.feet_[r]; G = g(A); far = np.linalg.norm((G - F['A'])[:, :2], axis=1); F['A'] = F['A'] + (G - F['A']) * w[:, None]; F['A'][:, 2] += np.minimum(.35 * far, .09 * s.rig.leg) * 4 * w * (1 - w); F['yaw'] = mix(F['yaw'], g(yaw)[:, 0]); F['phi'] = mix(F['phi'], g(phi)[:, 0]); F['down'] = np.where(w > .5, 0, F['down'])       # it steps into the recording, it does not slide
            F['A'][:, 2] += np.maximum(0, -s._sole(r, F['A'][:, 2], np.radians(F['phi']), F['flat'])) * (w > 0)
        return w, g(d['head'])

    def _gaze(s, eye, own):
        """Eyes first, then the head, then the chest: angles of all three for all frames. eye: where the eyes are, own: points on itself."""
        T, k, st = s.T, s.k, s.stc; n = len(T); yaw = s.yaws; lead = np.interp(np.arange(n) + 9 * k, np.arange(n), yaw) - yaw; L = sorted(s.looks, key=lambda l: l['t']); st_gaze = st['gaze']
        ey, ep, hy, hp, ct, share = (lead * 1.0, st_gaze * 1.0, lead * .8, np.zeros(n), np.zeros(n), np.zeros(n)); tilt = np.zeros(n); auto = []; ways = dict(ahead=(0, None), down=(0, 34), up=(0, -28), left=(42, 2), right=(-42, 2), away=(38, 12), up_left=(24, -22), up_right=(-24, -22), down_left=(26, 24), down_right=(-26, 24), aside_left=(21, 5), aside_right=(-21, 5), behind=(-112 if s.seed % 2 else 112, 2), behind_left=(112, 2), behind_right=(-112, 2))
        for i, l in enumerate(L):
            at = l['at']; tempo = st['tempo'][min(n - 1, max(0, int(l['t'] - T[0])))]; free = isinstance(at, str) and at in ways
            if free: y, p = ways[at]; y = lead + y; p = st_gaze if p is None else np.full(n, float(p)); sh = np.zeros(n) if at == 'ahead' else np.ones(n)
            else:
                P = own[at] if isinstance(at, str) and at in own else s.track(at, T); d = P - eye; y = _wrap(np.degrees(np.arctan2(d[:, 0], -d[:, 1])) - yaw); p = np.degrees(np.arctan2(-d[:, 2], np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-6))); sh = np.ones(n)
                y = np.degrees(np.unwrap(np.radians(y)))
                y = np.clip(y, -115, 115) * np.clip(np.hypot(d[:, 0], d[:, 1]) / (.14 * s.rig.H), 0, 1)       # right below the nose there is no left and right
            j = int(np.clip(l['t'] - T[0], 0, n - 1)); far = math.hypot(y[j] - ey[j], p[j] - ep[j]); how = l['how']; q = tempo * (dict(quick=.6, slow=1.8).get(how, 1)); t = l['t']
            only = how == 'eyes'; big = np.sign(y) * np.maximum(np.abs(y) - (11 if not free or at not in ('ahead',) else 0), 0) * .92; hh = l['head']; f = .92 if hh is None else hh
            ye = _ramp(T, t, t + (2 if far < 25 else 3) * k); d = (6 + .11 * far) * k * q; a = t + (1.5 if how == 'quick' else 2.5) * k; yh = _ramp(T, a, a + d, st['snap'][j], .02 if far > 30 else 0, .035 if far > 15 else 0); yc = _ramp(T, a + 1.5 * k, a + 1.4 * d + 4 * k, .2, 0, .02)
            if only: gy, gp, gc, gs = 0 * y, 0 * y, 0 * y, 0 * y
            else: gy, gp, gc, gs = big * f / .92 if hh is None or hh else big * 0, np.sign(p) * np.maximum(np.abs(p) - 5, 0) * .8 * f * sh, np.sign(y) * np.maximum(np.abs(y) - 38, 0) * .5, sh
            ey = ey + (y - ey) * ye; ep = ep + (p - ep) * ye
            if not only or i == 0:
                turn = abs(float(gy[j] - hy[j])); hy = hy + (gy - hy) * yh; hp = hp + (gp - hp) * yh; ct = ct + (gc - ct) * yc; share = share + (gs - share) * yh
                if turn > 18: u = np.clip((T - a) / d, 0, 1); hp = hp + min(9, .13 * turn) * np.sin(math.pi * u) ** 2; auto.append(a + .1 * d); tilt += math.copysign(min(5, .06 * turn), float(gy[j] - hy[j]) or 1) * np.sin(math.pi * u) ** 2 * -1
            if far > 34 and only: auto.append(t)
        # small jumps of the eyes while they look: nobody stares at a point
        r = random.Random(s.seed * 7 + 3); jy, jp = np.zeros(n), np.zeros(n); t = T[0] + 14 * k; x = y_ = 0
        while t < T[-1]:
            f = max(.6, st['fidget'][int(_clamp(t - T[0], 0, n - 1))]) ** .6; nx, ny = r.choice((-1, 1)) * r.uniform(1.2, 4.2) * f, r.uniform(-1.8, 1.8) * f
            if (x or y_) and r.random() < .45: nx = ny = 0
            m = _ramp(T, t, t + 1.6 * k); jy += (nx - x) * m; jp += (ny - y_) * m; x, y_ = nx, ny; t += r.choice((6, 9, 14, 20, 27, 36)) * k * r.uniform(.8, 1.25) / f
        hb = s.headbase; s.auto = auto; s.headq = (hb[0] - .65 * share * np.maximum(st['head_pitch'], 0) * 1.0 + hp, yaw + hy + hb[1], hb[2] + tilt); s.eyes = (ey + jy, ep + jp); s.gazechest = ct
        for w, E in s.film_: w = w * (1 - .8 * np.clip(share, 0, 1)); s.headq = tuple(a + (E[:, i] - a) * w for i, a in enumerate(s.headq))
        a = s.headq[0] - s.chestq[0]; s.headq = (s.chestq[0] + np.where(np.abs(a) > 34, np.sign(a) * (34 + 14 * np.tanh((np.abs(a) - 34) / 14)), a), *s.headq[1:])       # a neck has an end, and it comes softly

    def _hold(s, h, i, C, Dc, yaw):
        """Where a thing carried in both hands is."""
        M = h['at0']; t = s.T[i]
        for g in h['path']:
            w = float(_ramp(np.array([t]), g['t0'], g['t1'], g.get('snap', .1), 0, g.get('over', 0))[0])
            if w <= 0: continue
            if g['goal'] == 'carry': o = Vector((0, -h['front'], g.get('up', 0) * s.rig.torso)); q = _q(0, yaw) @ h['rel']; N = Matrix.Translation(C + Dc @ o) @ (Quaternion().slerp(Dc @ _q(0, yaw).inverted(), .6) @ q).to_matrix().to_4x4()
            else: N = g['goal']
            a, b = M.to_translation(), N.to_translation(); p = a.lerp(b, w); p.z += g.get('arc', 0) * math.sin(math.pi * _clamp(w, 0, 1)); q = M.to_quaternion(); r = N.to_quaternion(); q = q.slerp(r if q.dot(r) >= 0 else -r, _clamp(w, 0, 1)); M = Matrix.Translation(p) @ q.to_matrix().to_4x4()
        return M

    def _solve(s, drag=None):
        rig, arm = s.rig, s.arm; P = arm.pose.bones; B = arm.data.bones; n = len(s.T); role = rig.role; names = {v: r for r, v in role.items()}; V = Vector; two = not rig.four; T = s.T
        up = {}; s.index = {a: np.zeros(n) for a in SIDES}
        for r, b in role.items():
            q = B[b].parent
            while q and q.name not in names: q = q.parent
            up[r] = names[q.name] if q else None
        rec = {r: [] for r in role}; out = dict(eye=np.zeros((n, 3)), wrist={a: np.zeros((n, 3)) for a in SIDES}, shoulder={a: np.zeros((n, 3)) for a in SIDES}, fore={a: np.zeros((n, 3)) for a in SIDES}, touch={a: np.zeros(n) for a in SIDES}, lid=np.zeros(n), par={}, prop={h['obj'].name: [None] * n for h in s.holds}, far=[], miss={a: np.zeros((n, 3)) for a in SIDES}, fore4=np.zeros(n))
        chains = s.springs; roots = {c[0]: B[c[0]].parent.name for c in chains if B[c[0]].parent}; s.par = {c: [] for c in roots}
        lay = {a: [(L, _soft(_ramp(T, L['t0'], L['t1'], L['snap'], L['antic'], L['over']), .75 * s.k)) for L in sorted(s.arms[a], key=lambda L: L['t0'])] for a in SIDES}
        chp, cht, chr_ = s.chestq; cht = cht + getattr(s, 'gazechest', 0); extra = {r: s.arr('curl_' + r) for r in SIDES}; jaw = s.arr('jaw'); two_ = rig.legs or rig.four; soft = 1. if (rig.H - rig.at['head'].z) / rig.H > .19 or not two_ else .3; sq = np.clip(1 + soft * s.arr('squash'), .6, 1.5); flat = np.ptp(sq) > .002; s.scales = {}
        def wide(r, z):       # thinner when it is longer, along the axes of the body and not of the bone
            R = rig.rot[r].to_matrix(); g = (z ** -.5, z ** -.5, z); return V([sum(R[j][i] ** 2 * g[j] for j in range(3)) for i in range(3)])
        mine = {c for ch_ in chains for c in ch_}
        for b in role.values():
            while b: mine.add(b); b = B[b].parent.name if B[b].parent else None
        for pb in P:
            if pb.name in mine: pb.matrix_basis = Matrix()
        with _alone(arm) as (_, vl):
            vl.update()
            for i in range(n):
                Dh = _q(*(a[i] for a in s.hipq)); Dc = _q(chp[i], cht[i], chr_[i]); D = {'hips': Dh, 'chest': Dc, 'spine': Dh.slerp(Dc, .5), 'root': Quaternion()}; H = _q(*(a[i] for a in s.headq))
                rel = Dc.inverted() @ H; a, b, c = _angles(rel); H = Dc @ _q(_clamp(a, -48, 52), _clamp(_wrap(b), -76, 76), _clamp(c, -32, 32)); D['neck'] = Dc.slerp(H, .45); D['head'] = H; D['jaw'] = H @ _q(float(jaw[i]))
                for side, g in (('L', 1), ('R', -1)):
                    if two: u, f = s.shoulder[side]; D['shoulder.' + side] = Dc @ Quaternion((0, 1, 0), math.radians(-g * u[i])) @ Quaternion((0, 0, 1), math.radians(-g * f[i]))
                for r in ('hips', 'spine', 'chest', 'neck', 'head', 'shoulder.L', 'shoulder.R', 'jaw'):
                    if r not in role or r not in D: continue
                    z = sq[i] if r == ('head' if two_ else 'hips') else 1.
                    par = up[r]; Q = D[par] if par in D else Quaternion(); q = rig.rot[r].inverted() @ (Q.inverted() @ D[r]) @ rig.rot[r]; p = rig.rot[r].inverted() @ (V(s.pos[i]) - rig.at[r] + V((0, 0, (z - 1) * rig.at[r].z if not two_ else 0))) if r == 'hips' else V((0, 0, 0)); c = wide(r, z) if flat else None; P[role[r]].matrix_basis = Matrix.LocRotScale(p, q, c); rec[r].append((p, q))
                    if c: s.scales.setdefault(r, []).append(c)
                vl.update(); at = lambda r: P[role[r]].matrix.to_translation()
                for c, pn in roots.items(): s.par[c].append(P[pn].matrix.copy())
                def put(r, pos, q):       # a control that is told where to be in the space of the armature
                    pb = P[role[r]]; b = pb.bone; base = pb.parent.matrix @ (b.parent.matrix_local.inverted() @ b.matrix_local) if pb.parent else b.matrix_local; M = base.inverted() @ (Matrix.Translation(pos) @ (q @ rig.rot[r]).to_matrix().to_4x4()); l, r_, _ = M.decompose(); pb.matrix_basis = Matrix.LocRotScale(l, r_, None); rec[r].append((l, r_))
                knee = {}
                for r, F in s.feet_.items():
                    l = rig.limbs[r]; q = _q(F['phi'][i], F['yaw'][i]); A = V(F['A'][i])
                    if s.uneven: a, b = F['slope'][i]; o = V((*F['X'][i][:2], 0)); t = _q(0, F['yaw'][i]); t = t @ _q(a, 0, b) @ t.inverted(); A = o + t @ (A - o) + V((0, 0, F['gz'][i])); q = t @ q
                    g = 1 if r[-1] == 'L' else -1; J = P[l['bones'][0]].matrix.to_translation() if l['bones'] else at('hips') + Dh @ (l['top'] - rig.at['hips'])
                    if not F['down'][i] and (x := (A - J).length / sum(l['len'])) > .92: A = J + (A - J) * min(.99 / x, 1 + F['air'][i] * ((.92 + .065 * (1 - math.exp((.92 - x) / .065))) / x - 1))        # a foot in the air never pulls its leg long, and the knee does not snap straight
                    put(r, A + q @ (rig.at[r] - l['end']), q)
                    m = .5 * (F['yaw'][i] + s.yaws[i] + _wrap(s.hipq[1][i] - s.yaws[i])) if two else s.yaws[i]; pd = (_q(0, m + (g * s.knee[i] if two else 0)) @ l['hinge']).cross((A - J).normalized()); K = _limb(J, A, *l['len'], pd); knee[r] = (J, K, A); pr = ('knee.' if r[0] == 'f' else 'elbow.') + r[-1]
                    if pr in role: put(pr, K + pd * l['far'], Quaternion())
                    t = rig.feet[r]['toe']; bend = F['phi'][i]
                    if t: bend = -_clamp(bend, -60 if rig.four else 0, 60) * F['flat'][i]; q = rig.rot[t].inverted() @ _q(bend) @ rig.rot[t]; P[role[t]].matrix_basis = Matrix.LocRotScale(None, q, None); rec[t].append((V((0, 0, 0)), q))
                    if r[0] == 'h': out['fore4'][i] = max(out['fore4'][i], (J - A).length - sum(l['len']) * .985)
                    if (J - A).length > sum(l['len']) * 1.004 and s.feet_[r]['down'][i]: out['far'].append((int(T[i]), r, (J - A).length - sum(l['len'])))
                hpos = at('head'); Ci = at('chest'); eye0 = hpos + H @ (rig.eye - rig.at['head']); out['eye'][i] = eye0
                if two:
                    for h in s.holds:
                        if h['kind'] == 'both': h['now'] = s._hold(h, i, Ci, Dc, s.yaws[i])
                    for side, g in (('L', 1), ('R', -1)):
                        r = 'hand.' + side
                        if r not in rig.limbs: continue
                        l = rig.limbs[r]; l1, l2 = l['len']; S = P[l['bones'][0]].matrix.to_translation() if l['bones'] else at('chest') + Dc @ (l['top'] - rig.at['chest']); free = {k: float(a[i]) for k, a in s.free[side].items()}
                        def fk(d):
                            A, F, p = s._arm(side, d); return Dc @ p, Dc @ F @ _q(0, -g * d['palm']) @ Quaternion((0, 1, 0), math.radians(g * d['wrist'])) @ _q(-d.get('raise', 0)) @ l['hang2'], Dc @ A @ V((0, 1, 0)), d['curl'], 0.
                        def touch(pt, palm, fin, elb, curl, sure=1.):
                            axes = _aim(fin, palm).to_quaternion(); q = axes @ l['axes'].inverted(); palm = axes @ V((0, 0, 1)); fin = axes @ V((1, 0, 0)); return pt - fin * l['long'] * .45 - palm * .016 * rig.H - S, q, elb, curl, sure
                        def want(L):
                            o = L['goal']
                            if o is None: return fk(free)
                            if callable(o): o = o(T[i])
                            if 'film' in o:
                                q = o['film']; j = int(_clamp(round(T[i] - q['T'][0]), 0, len(q['T']) - 1)); u, f = (V(a[j]) for a in q['arms'][side]); F = Dc @ _q(0, -g * 14) @ _q(-25); return u * l1 + f * l2, (F @ V((0, 0, -1))).rotation_difference(f) @ F @ l['hang2'], u * l1 if (u - f * u.dot(f)).length > .1 else Dc @ V((0, 1, 0)), free['curl'], 0.
                            if o == 'knee' and 'foot.' + side not in knee: o = 'hip'
                            if o == 'knee':
                                J, K, A = knee['foot.' + side]; t = (K - J).normalized(); far = next((x / 200 for x in range(156 if g > 0 else 128, 55, -1) if (J.lerp(K, x / 200) - S).length < .94 * (l1 + l2)), .28); return touch(J.lerp(K, far) + (t.cross(V((0, 0, 1)).cross(t))).normalized() * .040 * rig.H, V((0, 0, -1)) - t * t.dot(V((0, 0, -1))), t, _q(0, s.yaws[i]) @ V((g, .5, .2)), .3)
                            if isinstance(o, str): r_, p, palm, fin, elb, curl = rig.mark(o, side); Q = D[r_]; return touch(at(r_) + Q @ (p - rig.at[r_]), Q @ palm, Q @ fin, Dc @ elb, curl)
                            if 'prop' in o:
                                h = o['prop']; M = h['now'] if h['kind'] == 'both' else h['at0']; p, palm, fin = h['grip'][side]; q = M.to_quaternion(); return touch(M @ p, q @ palm, q @ fin, Dc @ V((g, .55, -.6)), h['curl'])
                            if 'to' in o:
                                p = V(o['to'][i]) if isinstance(o['to'], np.ndarray) else V(o['to']); way = (p - S).normalized(); Y = _q(0, s.yaws[i]); palm = Y @ V(o['palm']) if 'palm' in o else V((0, 0, -1)); fin = Y @ V(o['fingers']) if 'fingers' in o else way
                                if o.get('reach', 1) != 1: p = S + way * (l1 + l2) * o['reach'] + fin * l['long'] * .45
                                return touch(p, palm, fin, Dc @ V(o.get('elbow', (g * .7, .4, -.8))), o.get('curl', .3), o.get('sure', 1.))
                            return fk({**free, **o})
                        now = fk(free); L_ = [(L, float(w[i])) for L, w in lay[side] if abs(w[i]) > 1e-5]; k0 = max([j for j, (_, w) in enumerate(L_) if abs(w - 1) < 1e-5], default=None)
                        for j, (L, w) in enumerate(L_):
                            if k0 is not None and j < k0: continue
                            to = want(L); now = to if abs(w - 1) < 1e-5 else _mix(now, to, w); ix = float(isinstance(L['goal'], dict) and L['goal'].get('index', 0)); s.index[side][i] += (ix - s.index[side][i]) * w
                        d, q, elb, curl, sure = now; m = (l1 + l2) * .997
                        if d.length > m:
                            if sure > .5: out['miss'][side][i] = (d * (1 - m * .995 / d.length) * _clamp(2 * sure - 1, 0, 1))[:]
                            if d.length > m + .008 * rig.H and sure > .9: out['far'].append((int(T[i]), r, d.length - m))
                            d = d * (m / d.length)
                        W = S + d; out['touch'][side][i] = sure; out['wrist'][side][i] = W; out['shoulder'][side][i] = S; E_ = _limb(S, W, l1, l2, elb); out['fore'][side][i] = (W - E_).normalized()
                        if drag is not None:
                            w = V(drag[side][i])
                            if w.length > 1e-5: q = Quaternion(w.normalized(), w.length) @ q
                        put(r, W + q @ (rig.at[r] - l['end']), q); e = 'elbow.' + side
                        if e in role: x = elb - d.normalized() * elb.dot(d.normalized()); put(e, E_ + (x.normalized() if x.length > 1e-5 else V((0, 1, 0))) * l['far'], Quaternion())
                        f = 'fingers.' + side
                        if f in role: rec[f].append(s._curl(side, _clamp(curl + float(extra[side][i]), -.1, 1.05))); P[role[f]].matrix_basis = Matrix.LocRotScale(rec[f][-1][0], rec[f][-1][1], None)
                        for h in s.holds:
                            if h['kind'] == side and T[i] >= h['t0'] - 1e-6:
                                M = Matrix.Translation(W) @ q.to_matrix().to_4x4(); h['off'] = h.get('off') if i and h.get('off') else M.inverted() @ h['at0']; h['now'] = M @ h['off']
                                if h.get('upright'): a = _angles(h['now'].to_quaternion() @ h['at0'].to_quaternion().inverted()); h['now'] = Matrix.Translation(h['now'].to_translation()) @ (_q(0, a[1]) @ h['at0'].to_quaternion()).to_matrix().to_4x4()
                    for h in s.holds:
                        if 'now' in h and h['t0'] - 1e-6 <= T[i] and (h['t1'] is None or T[i] <= h['t1'] + 1e-6): out['prop'][h['obj'].name][i] = h['now'].copy()
                v = H.inverted() @ (_q(s.eyes[1][i], s.yaws[i] + s.eyes[0][i]) @ V((0, -1, 0))); a = _clamp(math.degrees(math.atan2(v.x, -v.y)), -40, 40); b = _clamp(math.degrees(math.atan2(-v.z, math.hypot(v.x, v.y))), -26, 32); out['lid'][i] = b
                if 'eyes' in role: put('eyes', eye0 + H @ (_q(b, a) @ V((0, -rig.eye_far, 0))), Quaternion())
            for h in s.holds: h.pop('off', None); h.pop('now', None)
        s.rec = rec; return out

    def _curl(s, side, c):
        """One control closes the hand: around the axis from the fingers to the palm, or as the armature says in "astrid_curl"."""
        r = 'fingers.' + side; l = s.rig.limbs['hand.' + side]; how = s.arm.get('astrid_curl')
        if how == 'scale': return Vector((0, 0, 0)), Quaternion()
        full = l.get('full') or (57.3 if any(c_.type == 'TRANSFORM' and c_.subtarget == s.rig.role[r] for pb in s.arm.pose.bones for c_ in pb.constraints) else 78); l['full'] = full; ax = l['finger'].cross(l['palm']); q = Quaternion(ax, math.radians(full * c)); return Vector((0, 0, 0)), s.rig.rot[r].inverted() @ q @ s.rig.rot[r]

    def _dragged(s, o):
        """The hand comes after the wrist: the faster, the more it bends back, and it swings out when the arm stops."""
        res = {}
        for side in SIDES:
            if s.rig.four or 'hand.' + side not in s.rig.limbs: res[side] = np.zeros((len(s.T), 3)); continue
            v = np.gradient(o['wrist'][side] - o['shoulder'][side], axis=0) if len(s.T) > 2 else o['wrist'][side] * 0; f = o['fore'][side]; w = -np.cross(f, v) * .95 / s.rig.limbs['hand.' + side]['long'] * s.k * (.5 + .5 * s.stc['loose'])[:, None] * (1 - np.clip(o['touch'][side], 0, 1))[:, None]
            a = np.linalg.norm(w, axis=1); w = w * (np.minimum(a, .75 * np.tanh(a / .75)) / np.maximum(a, 1e-9))[:, None]; res[side] = np.stack([_swing(w[:, j], 3.6, .5, s.fps) for j in range(3)], 1) * (1 - np.clip(_soft(o['touch'][side], 1), 0, 1))[:, None]
        return res

    def work(s, end=None, springs=True):
        """Every frame, twice: once to know where hands and eyes are, once with eyes, wrists and what hangs."""
        t1 = int(math.ceil(end or max([s.last[1] + 18 * s.k] + [e['frame'] + 6 for e in s.events]))); s.T = np.arange(s.first, max(t1, s.first + 1) + 1, dtype=float); s.springs = _chains(s.rig, springs)
        s._body(); s.looks.sort(key=lambda l: l['t'])
        if not s.looks or s.looks[0]['t'] > s.first - 50: s.looks.insert(0, dict(t=-1e4, at='ahead', how='', head=None))
        guess = np.concatenate([s.pos[:, :2], s.pos[:, 2:] + s.rig.eye.z - s.rig.at['hips'].z], 1); own = {'hand.' + a: guess + np.array([0, 0, -.3 * s.rig.H]) for a in SIDES}; own.update({h['obj'].name: own['hand.L'] for h in s.holds}); s._gaze(guess, own); o = s._solve()
        for a in SIDES: own['hand.' + a] = o['wrist'][a]
        for h in s.holds: p = o['prop'][h['obj'].name]; M0 = next((m for m in p if m), h['at0']); own[h['obj'].name] = np.array([(p[i] or (h['at0'] if s.T[i] < h['t0'] else p[max(0, min(len(p) - 1, int((h['t1'] or 0) - s.T[0])))] or M0)).to_translation()[:] for i in range(len(p))]) + np.array(h['mid'])
        for _ in range(3):
            if max(o['fore4'].max(), *(np.linalg.norm(m, axis=1).max() for m in o['miss'].values())) < .004 * s.rig.H: break
            s._give_way(o); o = s._solve()
        s._gaze(o['eye'], own); o = s._solve(s._dragged(o)); s.out = o
        if o['far']:
            by = defaultdict(list); [by[r].append((t, m)) for t, r, m in o['far']]; s.trouble += [f'{r} misses its goal by up to {max(m for _, m in x) * s.size * 100:.0f} cm in frames {_spans([t for t, _ in x])}. Nearer, or bend the body more' for r, x in by.items()]
        s._face(o); s._spring(springs)

    def _give_way(s, o):
        """Hands that hold on to something pull the body along: the hips go where the arms still reach, down more than up."""
        if s.rig.four:       # the shoulders come down to where the front feet are
            w = o['fore4']; r = int(2 * s.k); w = np.max([np.roll(np.pad(w, r), j)[r:-r] for j in range(-r, r + 1)], axis=0); a = _soft(np.minimum(np.degrees(1.25 * w / max(.2 * s.rig.H, s.rig.at['hips'].y - s.rig.limbs['hand.L']['top'].y)), 26), 1.4 * s.k); s.hipq = (s.hipq[0] + a, *s.hipq[1:]); s.chestq = (s.chestq[0] + .7 * a, *s.chestq[1:]); return
        a, b = o['miss']['L'], o['miss']['R']; m = np.where((np.linalg.norm(a, axis=1) > np.linalg.norm(b, axis=1))[:, None], a, b); w = np.linalg.norm(m, axis=1)
        if w.max() < 1e-5: return
        r = int(3 * s.k); wide = np.max([np.roll(np.pad(w, r), j)[r:-r] for j in range(-r, r + 1)], axis=0); near = np.array([m[max(0, i - r) + int(np.argmax(w[max(0, i - r):i + r + 1]))] for i in range(len(w))]); near = near / np.maximum(np.linalg.norm(near, axis=1), 1e-9)[:, None]
        d = _soft(near * np.minimum(wide, .35 * s.rig.leg)[:, None], 1.6 * s.k); s.pos = s.pos + d

    def _face(s, o):
        T, k, n = s.T, s.k, len(s.T); keys = set(s.rig.keys) if s.rig.face else set(); names = {c[5:] for c in s.ramps if c.startswith('face:')} | {f for _, _, d in s.moods for f in d['face']}; f = {}
        for x in names: f[x] = s.arr('face:' + x) + s.sty('face:' + x)
        for x in [x for x in f if x in ('blink', 'squint', 'brow_up', 'brow_down', 'lid_wide') or x not in keys and x + '.L' in keys]: v = f.pop(x); [f.__setitem__(x + '.' + a, f.get(x + '.' + a, 0) + (v if (a == 'L') == (s.seed % 2 == 0) else _late(v, 1.2 * k) * .88)) for a in SIDES]        # never quite the same left and right
        lid = np.array(o['lid']); r = random.Random(s.seed * 13 + 1); times = []; rate = s.stc['blink']; t = T[0] + r.uniform(10, 50) * k; hard = sorted([(a, 'turn') for a in s.auto] + s.blinks)
        while t < T[-1]: times.append(t); t += 60 / max(rate[int(t - T[0])], .5) * s.fps * r.choice((.35, .6, .8, 1, 1.3, 1.9)) * r.uniform(.85, 1.15)
        times = [t for t in times if all(abs(t - h) > 16 * k for h, _ in hard) and not any(a - 2 * k <= t <= b + 2 * k for a, b in s.quiet)] + [h for h, w in hard if w != 'turn' or not any(a <= h <= b for a, b in s.quiet)]; s.blinktimes = sorted(times); shut = np.zeros(n)
        for t in times: q = float(np.interp(t, T, s.stc['tempo'])); q = _clamp(q, .85, 1.7); shut = np.maximum(shut, _through([(t, 0), (t + 2 * k * q ** .5, 1), (t + 3.2 * k * q, 1), (t + 5 * k * q, .35), (t + 7.5 * k * q, 0)], T))
        own = 'look_down.L' in keys; low = np.clip(lid / 30, 0, 1) * (0 if own else .42); high = np.clip(-lid / 24, 0, 1) * .3       # lids ride on the eyes
        for a in SIDES: b = f.get('blink.' + a, 0) + low; f['blink.' + a] = b + (1 - b) * shut; f['lid_wide.' + a] = f.get('lid_wide.' + a, 0) * np.clip(1 - f['blink.' + a], 0, 1); f['brow_up.' + a] = f.get('brow_up.' + a, 0) + high; f['brow_down.' + a] = f.get('brow_down.' + a, 0) + .10 * shut
        if 'brow_sad.L' in keys:       # sorrow lifts only the inner ends of the brows
            for a in SIDES: g = np.clip(np.minimum(f['brow_up.' + a], 1.6 * f.get('frown', 0)), 0, 1); f['brow_sad.' + a] = f.get('brow_sad.' + a, 0) + 1.25 * g; f['brow_up.' + a] = f['brow_up.' + a] - .8 * g
        talk = np.zeros(n)
        for t0, t1, d in s.mouth:       # the words win over smile and frown, but do not wipe them out
            on = _ramp(T, t0 - 4 * k, t0) - _ramp(T, t1, t1 + 6 * k); talk = np.maximum(talk, on)
            for x, (tt, v) in d.items(): f[x] = f.get(x, 0) + np.interp(T, tt, v, 0, 0)
        for x in ('smile', 'frown'):
            if x in f: f[x] = f[x] * (1 - .35 * talk)
        for x in f: f[x] = np.clip(np.broadcast_to(f[x], (n,)), 0, 1)
        s.shapes = {x: v for x, v in f.items() if x in keys}; s.lost = sorted(x for x, v in f.items() if x not in keys and x[:8] != 'lid_wide' and v.max() > .05) if s.rig.face else []

    def _spring(s, on):
        """Hair, ears, tail: every bone of a chain is pulled to where it would be stiff, and comes late."""
        s.recs = {}; B = s.arm.data.bones; n = len(s.T); W = s.world; sub = 4; dt = 1 / s.fps / sub; big = s.rig.H * s.size
        for chain in s.springs:
            root = chain[0]
            if root not in s.par: continue
            o = _spring_of(root, on); rest = [B[c].matrix_local for c in chain]; par0 = B[root].parent.matrix_local; ls = [B[c].length for c in chain]; m0 = W @ s.par[root][0] @ par0.inverted(); tip = [m0 @ B[c].tail_local for c in chain]; vel = [Vector() for _ in chain]; w = 2 * math.pi * o['hertz'] * math.sqrt(1.2 / max(big, .3)); rows = {c: [] for c in chain}; last = m0
            kind = next((w_ for w_ in ('tail', 'ear') if w_ in root.lower()), ''); lift = s.stc['tail'] + s.arr('tail') if kind == 'tail' else s.stc['ears'] + s.arr('ears') if kind else np.zeros(n); side_ = 0 if kind != 'ear' else 1 if root.endswith(('L', 'l')) else -1; wag = s.arr('wag'); wagr = np.array([math.sin(2 * math.pi * 2.6 * t / s.fps) for t in s.T]) * wag
            for i in range(-12, n):       # a short run before, so that it hangs already in the first frame
                goal = W @ s.par[root][max(i, 0)] @ par0.inverted(); prev = last; last = goal
                for q in range(sub):
                    u = (q + 1) / sub; base = Matrix.LocRotScale(prev.to_translation().lerp(goal.to_translation(), u), prev.to_quaternion().slerp(goal.to_quaternion(), u), None).to_3x3(); org = prev.to_translation().lerp(goal.to_translation(), u); Q = base.to_quaternion(); at = max(i, 0)
                    head = org + Q @ (B[root].head_local * s.size); par = Q; D = Q @ _q(float(lift[at]), float(wagr[at]) * 26 if kind == 'tail' else 0, .25 * side_ * float(lift[at])) if kind else Q
                    for j, c in enumerate(chain):
                        stiff = D @ (B[c].tail_local - B[c].head_local) * s.size; want = head + stiff; f = w * (1 - .35 * j / max(1, len(chain))); a = (want - tip[j]) * f * f - vel[j] * 2 * o['damp'] * f + Vector((0, 0, -9.8 * o['weight'])); vel[j] += a * dt; new = tip[j] + vel[j] * dt; d = new - head; L = ls[j] * s.size; d = d.normalized() * L
                        ang = stiff.angle(d, 0); lim = math.radians(o['limit'])
                        if ang > lim: d = Quaternion(stiff.cross(d).normalized(), lim) @ stiff
                        new = head + d; vel[j] = (new - tip[j]) / dt; tip[j] = new; turn = stiff.rotation_difference(d); D2 = turn @ D
                        if q == sub - 1 and i >= 0: r = rest[j].to_quaternion(); rows[c].append(r.inverted() @ (par.inverted() @ D2) @ r)
                        nxt = B[chain[j + 1]].head_local if j + 1 < len(chain) else None
                        if nxt is not None: head = head + D2 @ ((nxt - B[c].head_local) * s.size)
                        D = par = D2
            s.recs.update(rows)


def _no(name): raise ValueError(f'There is no object "{name}"')
def _line(o):
    out = []
    while o and o not in out: out.append(o); o = o.parent
    return out
def _mix(a, b, w):
    """Between two states of an arm on an arc around the shoulder, not on a straight line through the body."""
    x, y = a[0], b[0]; q = x.rotation_difference(y); t = q.axis, q.angle; d = (Quaternion(t[0], t[1] * w) @ x).normalized() * max(.01, x.length + (y.length - x.length) * w); c = _clamp(w, 0, 1); r = b[1] if a[1].dot(b[1]) >= 0 else -b[1]
    e = a[2].normalized().lerp(b[2].normalized(), c); return d, a[1].slerp(r, w) if 0 <= w <= 1 else a[1].slerp(r, c), e if e.length > .05 else b[2], a[3] + (b[3] - a[3]) * c, a[4] + (b[4] - a[4]) * c
def layer(who, keys, name='by hand', much=1.0):
    """Corrections that lie on top and survive every new play(): [(frame, role, {"pitch":, "turn":, "tilt": degrees, "x":, "y":, "z": metres}), ...]. Roles as in "astrid_roles", so "head", "chest", "hand.L". Each value counts from what is there: begin and end with 0. Called again with the same name it replaces the layer, with [] it takes it away."""
    arm = find(who); rig = Rig(arm); ad = arm.animation_data; main = bpy.data.actions.get(arm.name + ' acting')
    if not ad or not main: raise ValueError(f'{arm.name} has no performance yet. play comes first')
    full = f'{arm.name} {name}'; old = bpy.data.actions.get(full); base = next((t for t in ad.nla_tracks if t.name == 'acting'), None); rows = defaultdict(list); [rows[r].append((f, v)) for f, r, v in keys]
    for t in [t for t in ad.nla_tracks if t.name == full]: ad.nla_tracks.remove(t)
    if old: bpy.data.actions.remove(old)
    if bad := [r for r in rows if r not in rig.role]: raise ValueError(f'{arm.name} has no role "{bad[0]}". It has: {", ".join(rig.role)}')
    if bad := [c for _, _, v in keys for c in v if c not in ('pitch', 'turn', 'tilt', 'x', 'y', 'z')]: raise ValueError(f'A layer has no "{bad[0]}". It has pitch, turn, tilt in degrees and x, y, z in metres')
    if not rows:
        if base and len(ad.nla_tracks) == 1: slot = base.strips[0].action_slot; ad.nla_tracks.remove(base); ad.action = main; ad.action_slot = slot
        return
    def lay(action, slot, blend): t = ad.nla_tracks.new(); t.name = 'acting' if action == main else full; a = action.frame_range[0]; st = t.strips.new(action.name, int(a), action); st.action_slot = slot; st.blend_type = blend; st.extrapolation = 'HOLD' if blend == 'REPLACE' else 'NOTHING'; st.influence = much
    if not base: slot = ad.action_slot; ad.action = None; lay(main, slot, 'REPLACE'); ad.nla_tracks[-1].strips[0].influence = 1
    act = bpy.data.actions.new(full); act['astrid'] = True; act.use_fake_user = True; slot = act.slots.new('OBJECT', arm.name); bag = anim_utils.action_ensure_channelbag_for_slot(act, slot)
    for r, v in rows.items():
        v = sorted(v, key=lambda x: x[0]); pb = arm.pose.bones[rig.role[r]]; R = rig.rot[r]; path = f'pose.bones["{pb.name}"].'; q = [R.inverted() @ _q(*(a.get(c, 0) for c in ('pitch', 'turn', 'tilt'))) @ R for _, a in v]; P = [R.inverted() @ Vector([a.get(c, 0) / rig.arm.matrix_world.to_scale().z for c in 'xyz']) for _, a in v]; quat = pb.rotation_mode == 'QUATERNION'
        for what, rows_ in (('rotation_quaternion' if quat else 'rotation_euler', [x[:] if quat else x.to_euler(pb.rotation_mode)[:] for x in q]), ('location', [p[:] for p in P])):
            if not any(abs(x - (1 if quat and what[0] == 'r' and i == 0 else 0)) > 1e-7 for row in rows_ for i, x in enumerate(row)): continue
            for i in range(len(rows_[0])):
                fc = bag.fcurves.new(path + what, index=i, group_name=pb.name)
                for (f, _), row in zip(v, rows_): p = fc.keyframe_points.insert(f, row[i], options={'FAST'}); p.interpolation = 'BEZIER'; p.handle_left_type = p.handle_right_type = 'AUTO_CLAMPED'
                fc.update()
    lay(act, slot, 'COMBINE'); bpy.context.scene.frame_set(bpy.context.scene.frame_current)

def _spans(frames):
    f = sorted(set(int(x) for x in frames)); out = []
    for x in f:
        if out and x - out[-1][1] <= 2: out[-1][1] = x
        else: out.append([x, x])
    return ', '.join(f'{a}-{b}' if a != b else str(a) for a, b in out[:6]) + (f' and {len(out) - 6} more' if len(out) > 6 else '')

class _alone:
    """A scene of its own for a few objects, so that thousands of poses can be tried fast and nothing else is worked out."""
    def __init__(s, *objects): s.o = objects
    def __enter__(s):
        s.sc = bpy.data.scenes.new('acting'); [s.sc.collection.objects.link(o) for o in s.o if o.name not in s.sc.collection.objects]; s.vl = s.sc.view_layers[0]; return s, s.vl
    def frame(s, f, *objects):
        """The objects as they are at a frame. The originals keep their old places, only these copies know."""
        s.sc.frame_set(int(f)); d = s.vl.depsgraph; return [o.evaluated_get(d) for o in objects]
    def __exit__(s, *a): bpy.data.scenes.remove(s.sc)

SPRINGS = dict(ear=dict(hertz=3.0, damp=.35, weight=.1, limit=55), tail=dict(hertz=1.7, damp=.32, weight=.08, limit=50), hair=dict(hertz=2.2, damp=.38, weight=.15, limit=60), wing=dict(hertz=3, damp=.5, weight=.05, limit=30))
def _spring_of(name, on):
    more = next((v for k, v in on.items() if k in name), {}) if isinstance(on, dict) else {}
    return {**dict(hertz=2.2, damp=.38, weight=.1, limit=55), **next((v for k, v in SPRINGS.items() if k in name.lower()), {}), **(more if isinstance(more, dict) else {})}
def _chains(rig, on):
    """What hangs loose: the roles ear and tail, and bones whose name begins with hair, ear, tail, cape, scarf, skirt, cloth, bang, braid, ribbon, antenna, or with a name given in springs."""
    if not on: return []
    B = rig.arm.data.bones; words = ('hair', 'ear', 'tail', 'cape', 'scarf', 'skirt', 'cloth', 'bang', 'braid', 'pony', 'ribbon', 'antenna') + tuple(on if isinstance(on, dict) else ()); used = set(rig.role[r] for r in rig.role if not r.startswith(('ear', 'tail'))); loose = {rig.role[r] for r in rig.role if r.startswith(('ear', 'tail'))}
    loose |= {b.name for b in B if b.name not in used and b.name.lower().lstrip('_').startswith(words) and not b.name.lower().startswith(('earth',)) and not rig.arm.pose.bones[b.name].constraints}; out = []
    for b in B:
        if b.name in loose and b.parent and b.parent.name not in loose:
            c = [b]
            while nxt := next((x for x in c[-1].children if x.name in loose), None): c.append(nxt)
            out.append([x.name for x in c]); [out.append([x.name]) for x in c[0].children if x.name in loose and x not in c]
    return out


# ---------------------------------------------------------------- keys: few, and easy to change by hand

def _keep(owner, ours):
    """What the person has animated here is laid aside, not lost: clear() puts it back."""
    ad = owner.animation_data; old = ad and ad.action
    if not old or old.name == ours: return
    if old.get('astrid'): return
    old.use_fake_user = True; holder = owner if owner.id_type == 'OBJECT' else owner.id_data; holder['astrid_before'] = old.name; print(f'acting: {owner.name} was animated already. "{old.name}" is kept, acting.clear puts it back')

def _back(owner):
    n = owner.get('astrid_before'); old = bpy.data.actions.get(n or ''); ad = owner.animation_data
    if n is not None: del owner['astrid_before']
    if ad: ad.action = old
    if old: ad.action_slot = next((x for x in old.slots if x.target_id_type in (owner.id_type, 'UNSPECIFIED')), None)

def _until(sc):
    """The scene lasts as long as the longest performance, and ends where the person had it when none is left."""
    own, ours = sc.get('astrid_end') or (sc.frame_end, sc.frame_end); own = own if sc.frame_end == ours else sc.frame_end; sc.frame_end = last = max([own] + [json.loads(o['astrid_play'])['last'] for o in sc.objects if o.get('astrid_play')])
    if last > own: sc['astrid_end'] = [own, last]
    elif 'astrid_end' in sc: del sc['astrid_end']

def clear(who):
    """Takes the whole performance off again: keys, layers, things carried. An animation the person had made before is back."""
    arm = find(who); _clean(arm); name = arm.name; face = _face_of(arm); ad = arm.animation_data; mine = [a for a in (bpy.data.actions.get(name + ' acting'), bpy.data.actions.get(name + ' face')) if a]
    for tr in [t for t in ad.nla_tracks if any(st.action and st.action.get('astrid') for st in t.strips)] if ad else []: mine += [st.action for st in tr.strips if st.action and st.action not in mine]; ad.nla_tracks.remove(tr)
    if ad and (not ad.action or ad.action in mine): _back(arm)
    if face and (kb := face.data.shape_keys).animation_data and kb.animation_data.action in mine: _back(kb); [setattr(k, 'value', 0) for k in kb.key_blocks]
    moved = {fc.data_path.split('"')[1] for a in mine for sl in a.slots for b in [anim_utils.action_get_channelbag_for_slot(a, sl)] if b for fc in b.fcurves if fc.data_path.startswith('pose.bones["')}
    for a in mine: bpy.data.actions.remove(a)
    for pb in arm.pose.bones:
        if pb.name in moved: pb.matrix_basis = Matrix()
    for k in ('astrid_play', 'astrid_beats', 'astrid_props'):
        if k in arm: del arm[k]
    _until(bpy.context.scene)
    bpy.context.scene.frame_set(bpy.context.scene.frame_current)

def _bag(owner, name):
    """The curves of an action that belongs to this owner; emptied, so that a second run leaves nothing behind."""
    _keep(owner, name); ad = owner.animation_data or owner.animation_data_create(); act = bpy.data.actions.get(name)
    if act is None: act = bpy.data.actions.new(name)
    act['astrid'] = True; act.use_fake_user = True; slot = next((x for x in act.slots if x.target_id_type in (owner.id_type, 'UNSPECIFIED')), None) or act.slots.new(owner.id_type, owner.name); laid = [st for t in ad.nla_tracks for st in t.strips if st.action == act]
    if not laid: ad.action = act; ad.action_slot = slot
    return anim_utils.action_ensure_channelbag_for_slot(act, slot)

def _knots(T, Y, tol):
    """Fewest Bezier keys that stay within tol of all curves together. Returns frames and the slopes of the handles."""
    n = len(T); m = np.gradient(Y, axis=0) if n > 1 else Y * 0; still = np.abs(np.diff(Y, axis=0)).max(1) < tol * .02 if n > 1 else np.zeros(0, bool); cut = {0, n - 1}
    for i in range(1, n - 1):
        if still[i] != still[i - 1]: cut.add(i)
    cut = sorted(cut); segs = []; stack = [(a, b) for a, b in zip(cut, cut[1:])][::-1]
    while stack:
        a, b = stack.pop(); L = b - a; y = Y[a:b + 1]; u = (np.arange(L + 1) / L)[:, None]
        if still[a:b].all(): segs.append((a, b, Y[a] * 0, Y[a] * 0)); continue
        s0 = m[a] if a and not still[a - 1] else Y[min(a + 1, n - 1)] - Y[a] if not a or L < 3 else (Y[a + 1] - Y[a]) * .6; s1 = m[b] if b < n - 1 and not still[b] else Y[b] - Y[b - 1]
        if a and still[a - 1]: s0 = (Y[a + 1] - Y[a]) * .5
        def bez(s0, s1): return (1 - u) ** 3 * y[0] + 3 * (1 - u) ** 2 * u * (y[0] + s0 * L / 3) + 3 * (1 - u) * u * u * (y[-1] - s1 * L / 3) + u ** 3 * y[-1]
        if L == 1: segs.append((a, b, y[1] - y[0], y[1] - y[0])); continue
        e = np.abs(bez(s0, s1) - y); worst = e.max()
        if (worst > tol or L > 40) and L > 3:
            A = np.concatenate([3 * (1 - u) ** 2 * u, 3 * (1 - u) * u * u], 1)[1:-1]; h = np.linalg.lstsq(A, (y - (1 - u) ** 3 * y[0] - u ** 3 * y[-1])[1:-1], rcond=None)[0]; f0, f1 = (h[0] - y[0]) * 3 / L, (y[-1] - h[1]) * 3 / L; e2 = np.abs(bez(f0, f1) - y)
            if e2.max() <= tol and L <= 40: s0, s1, e, worst = f0, f1, e2, e2.max()
        if worst > tol or L > 40:
            c = a + int(np.clip(e.max(1).argmax(), 1, L - 1)) if L <= 40 else a + L // 2; stack += [(c, b), (a, c)]; continue
        segs.append((a, b, s0, s1))
    return segs

def _write(bag, path, T, Y, tol, group, hold=None):
    """Curves of one property from values per frame. hold: only these frames, and jumps between them."""
    Y = np.asarray(Y, float).reshape(len(T), -1)
    for ax in range(Y.shape[1]):
        fc = bag.fcurves.new(path, index=ax if Y.shape[1] > 1 or path.endswith('location') else 0, group_name=group) if not path.startswith('key_blocks') else bag.fcurves.new(path); y = Y[:, ax]; pts = fc.keyframe_points
        if np.ptp(y) < tol * .05: pts.add(1); pts[0].co = (T[0], y[0]); pts[0].interpolation = 'BEZIER'; continue
        if hold is not None:
            i = np.unique(np.clip(np.asarray(hold) - int(T[0]), 0, len(T) - 1)).astype(int); pts.add(len(i)); pts.foreach_set('co', np.stack([T[i], y[i]], 1).astype(np.float32).ravel()); [setattr(p, 'interpolation', 'CONSTANT') for p in pts]; fc.update(); continue
        yield fc, y

def _bake(bag, path, T, Y, tol, group='', hold=None):
    l = list(_write(bag, path, T, Y, tol, group, hold))
    if not l: return 0
    segs = _knots(T, np.stack([y for _, y in l], 1), tol); segs.sort(key=lambda g: g[0]); idx = [g[0] for g in segs] + [segs[-1][1]]
    for c, (fc, y) in enumerate(l):
        n = len(idx); co = np.array([[T[i], y[i]] for i in idx]); hl, hr = co.copy(), co.copy(); hl[:, 0] -= 1; hr[:, 0] += 1
        for j, (a, b, s0, s1) in enumerate(segs): L = (T[b] - T[a]) / 3; hr[j] = co[j] + (L, s0[c] * L); hl[j + 1] = co[j + 1] - (L, s1[c] * L)
        p = fc.keyframe_points; p.add(n); p.foreach_set('co', co.astype(np.float32).ravel()); [(setattr(k, 'interpolation', 'BEZIER'), setattr(k, 'handle_left_type', 'FREE'), setattr(k, 'handle_right_type', 'FREE')) for k in p]; p.foreach_set('handle_left', hl.astype(np.float32).ravel()); p.foreach_set('handle_right', hr.astype(np.float32).ravel()); fc.update()
    return len(idx)

def _finish(s, keys):
    """Turns what was worked out into curves: on the armature, the face and the things in its hands."""
    arm, T = s.arm, s.T; H = s.rig.H; name = arm.name; hold = None
    if keys == 'blocking': hold = sorted({int(T[0]), int(T[-1])} | {int(_clamp(m, T[0], T[-1])) for m in s.marks})
    elif keys == 'twos': hold = list(range(int(T[0]), int(T[-1]) + 1, 2))
    elif keys != 'smooth': raise ValueError('keys is "smooth", "blocking" or "twos"')
    bag = _bag(arm, name + ' acting'); [bag.fcurves.remove(f) for f in list(bag.fcurves)]; count = 0
    where = {'hips', 'eyes', 'hand.L', 'hand.R', 'foot.L', 'foot.R', 'elbow.L', 'elbow.R', 'knee.L', 'knee.R'}
    todo = [(s.rig.role[r], [p for p, _ in v], [q for _, q in v], r in where, not r.startswith(('elbow', 'knee', 'eyes'))) for r, v in s.rec.items() if len(v) == len(T)] + [(b, None, v, False, True) for b, v in s.recs.items()]
    for r, v in s.scales.items():
        if len(v) == len(T): count += _bake(bag, f'pose.bones["{s.rig.role[r]}"].scale', T, np.array([x[:] for x in v]), .0015, s.rig.role[r], hold)
    for bone, P, Q, loc, rot in todo:
        path = f'pose.bones["{bone}"].'; pb = arm.pose.bones[bone]
        if loc: count += _bake(bag, path + 'location', T, np.array([p[:] for p in P]), .0004 * H, bone, hold)
        if rot:
            if pb.rotation_mode == 'QUATERNION':
                a = np.array([q[:] for q in Q])
                for i in range(1, len(a)): a[i] *= 1 if a[i] @ a[i - 1] >= 0 else -1
                count += _bake(bag, path + 'rotation_quaternion', T, a, .0009, bone, hold)
            elif pb.rotation_mode != 'AXIS_ANGLE':
                e = []; [e.append(q.to_euler(pb.rotation_mode, e[-1]) if e else q.to_euler(pb.rotation_mode)) for q in Q]; count += _bake(bag, path + 'rotation_euler', T, np.array([x[:] for x in e]), .0016, bone, hold)
    for side in SIDES:       # each finger has keys of its own against what the control adds: a straight one to point, and every joint as far as the thing it holds
        r = 'fingers.' + side
        if r not in s.rec or len(s.rec[r]) != len(T): continue
        joints = _joints(s, side); ctl = np.array([q.to_euler().x for _, q in s.rec[r]]); own = defaultdict(lambda: np.zeros(len(T)))
        if s.index[side].max() > .01:
            for b in joints:
                if re.search(r'index|f_1_|finger1', b.lower()): own[b] -= .9 * ctl * joints[b] * s.index[side]
        for h in s.holds:
            w = _ramp(T, h['t0'] - 5 * s.k, h['t0'] + s.k) - (_ramp(T, h['t1'], h['t1'] + 6 * s.k) if h['t1'] is not None else 0)
            for b, x in (_grasp(s, h, side, joints).items() if side in h['grip'] else ()): own[b] += w * (x - ctl * joints[b])
        for b, x in own.items():
            mode = arm.pose.bones[b].rotation_mode
            if mode == 'QUATERNION': count += _bake(bag, f'pose.bones["{b}"].rotation_quaternion', T, np.stack([np.cos(x / 2), np.sin(x / 2), 0 * x, 0 * x], 1), .002, b, hold)
            elif mode != 'AXIS_ANGLE': count += _bake(bag, f'pose.bones["{b}"].rotation_euler', T, np.stack([x, 0 * x, 0 * x], 1), .004, b, hold)
    if s.rig.face:
        kb = s.rig.face.data.shape_keys; bag = _bag(kb, name + ' face'); [bag.fcurves.remove(f) for f in list(bag.fcurves)]
        for x, v in s.shapes.items(): count += _bake(bag, f'key_blocks["{x}"].value', T, v, .008, '', hold)
    things = defaultdict(list); [things[h['obj'].name].append(h) for h in s.holds]
    for n, hs in things.items():
        o = bpy.data.objects[n]; M = [None] * len(T); last = hs[0]['at0']; home = json.loads(arm.get('astrid_props') or '{}')
        if n + ' carried' not in bpy.data.actions: home[n] = [list(r) for r in o.matrix_basis]; arm['astrid_props'] = json.dumps(home); o['astrid_owner'] = name
        for i in range(len(T)): last = s.out['prop'][n][i] or last; M[i] = last
        a, b = max(0, int(hs[0]['t0'] - T[0]) - 1), len(T); inv = o.parent.matrix_world.inverted() if o.parent else Matrix(); back = o.matrix_parent_inverse.inverted(); bag = _bag(o, n + ' carried')
        if o.rotation_mode != 'QUATERNION': o['astrid_mode'] = o.rotation_mode; o.rotation_mode = 'QUATERNION'
        for f in list(bag.fcurves):       # keys before this hold belong to whoever had it before
            q = f.keyframe_points; i = len(q)
            while i: i -= 1; q[i].co.x >= T[a] - .5 and q.remove(q[i], fast=True)
            f.update()
            if not len(q): bag.fcurves.remove(f)
        m = [back @ inv @ s.world @ x for x in M[a:b]]; q = np.array([x.to_quaternion()[:] for x in m])
        for i in range(1, len(q)): q[i] *= 1 if q[i] @ q[i - 1] >= 0 else -1
        for path, Y, tol in (('location', np.array([x.to_translation()[:] for x in m]), .0004 * H), ('rotation_quaternion', q, .0009)):
            if bag.fcurves.find(path, index=0): _append(bag, path, T[a:b], Y)
            else: _bake(bag, path, T[a:b], Y, tol, n, [x for x in hold if x >= T[a]] if hold else None)
    return count

def _joints(s, side):
    """The finger bones that the control of a hand turns, and how much."""
    return {pb.name: (c.to_max_x_rot - c.to_min_x_rot) / max(1e-6, c.from_max_x_rot - c.from_min_x_rot) for pb in s.arm.pose.bones for c in pb.constraints if c.type == 'TRANSFORM' and c.subtarget == s.rig.role['fingers.' + side]}

def _grasp(s, h, side, joints):
    """Closes finger by finger round the thing: a joint stops when its bone or one after it touches. Returns the angle of every joint."""
    try: tree = BVHTree.FromObject(h['obj'], bpy.context.evaluated_depsgraph_get())
    except (ValueError, TypeError, RuntimeError): return {}
    l = s.rig.limbs['hand.' + side]; B = s.arm.data.bones; M = h['at0']; p, palm, fin = h['grip'][side]; q = M.to_quaternion(); axes = _aim(q @ fin, q @ palm).to_quaternion(); turn = axes @ l['axes'].inverted(); W = M @ p - (axes @ Vector((1, 0, 0))) * l['long'] * .45 - (axes @ Vector((0, 0, 1))) * .016 * s.rig.H
    thing = Matrix.Translation(l['end']) @ turn.inverted().to_matrix().to_4x4() @ Matrix.Translation(-W) @ M; back = thing.inverted(); full = s._curl(side, 1.)[1].to_euler().x; out = {}       # the thing as the hand of the rest pose would have it
    for root in [b for b in joints if B[b].parent.name not in joints]:
        chain = [root]
        while n := next((c.name for c in B[chain[-1]].children if c.name in joints), None): chain.append(n)
        th = [0.] * len(chain); free = 0; thick = .30 * B[chain[-1]].length
        for u in np.arange(-.1, 1.12, .02):
            for j in range(free, len(chain)): th[j] = u * full * joints[chain[j]]
            m = Matrix()
            for j, b in enumerate(chain):
                R = B[b].matrix_local; m = m @ R @ Matrix.Rotation(th[j], 4, 'X') @ R.inverted()
                for x in (.55, 1.):
                    a = back @ (m @ B[b].head_local.lerp(B[b].tail_local, x)); c, n_, _, _ = tree.find_nearest(a)
                    if c is not None and ((thing @ c - thing @ a).length < thick or (a - c).dot(n_) < 0): free = max(free, j + 1)
            if free == len(chain): break
        out.update(zip(chain, th))
    return out

def _append(bag, path, T, Y):
    for ax in range(Y.shape[1]):
        fc = bag.fcurves.find(path, index=ax); n = len(fc.keyframe_points); fc.keyframe_points.add(len(T))
        for i, (t, v) in enumerate(zip(T, Y[:, ax])): fc.keyframe_points[n + i].co = (t, v); fc.keyframe_points[n + i].interpolation = 'LINEAR'
        fc.update()


# ---------------------------------------------------------------- beats: moving through the room

def _mood(s, t, what, frames=16):
    s.st = style(what); s.moods.append((t, t + frames * s.k * s.st['tempo'] ** .5, s.st)); return t

def _route(s, pts, yaw):
    """A soft path on the ground that leaves in the direction the character faces. Returns points and lengths along it."""
    P = [np.array(p, float) for p in pts]; seg = [np.linalg.norm(b - a) for a, b in zip(P, P[1:])]; out = []; m = [None] * len(P); a = math.radians(yaw)
    for i in range(1, len(P) - 1): v = (P[i + 1] - P[i - 1]); m[i] = v / max(np.linalg.norm(v), 1e-9)
    d = (P[1] - P[0]) / max(seg[0], 1e-9); m[0] = np.array([math.sin(a), -math.cos(a)]); m[0] = m[0] if m[0] @ d > .3 else d; m[-1] = (P[-1] - P[-2]) / max(seg[-1], 1e-9)
    if len(P) > 2: m[-1] = m[-1] * .8 + (m[-1] - m[-2]) * .5; m[-1] /= np.linalg.norm(m[-1])
    for i, L in enumerate(seg):
        h0 = m[i] * min(L * .9, 1.6 * s.rig.leg if i == 0 else 9e9); h1 = m[i + 1] * L * .9; u = np.linspace(0, 1, 48)[:, None]; out.append(((1 + 2 * u) * (1 - u) ** 2 * P[i] + u * (1 - u) ** 2 * h0 + u * u * (3 - 2 * u) * P[i + 1] + u * u * (u - 1) * h1)[0 if i == 0 else 1:])
    Q = np.concatenate(out); return Q, np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(Q, axis=0), axis=1))])

def b_walk(s, t, to=None, path=None, mood=None, stop=None, face=None, step=None, pace=None, frames=None, run=False, gait=None, **more):
    """Walks to a place, an object or a character, over the points of path. stop: metres before it. face: where to look and stand at the end. frames: how long it may take, or it follows from mood and legs. more: any number of a mood."""
    k = s.k; leg = s.rig.leg
    if s.sat: t = b_stand(s, t) + 2 * k
    if mood or more: _mood(s, t, {'mood': mood or 'neutral', **more} if mood else {**{c: v for c, v in s.st.items()}, **more})
    if s.rig.four: return _trot(s, t, to, path, stop, face, gait or ('trot' if not run else 'gallop'), pace, step, frames)
    if not s.rig.legs: return _hop(s, t, to, path, stop, face, gait or 'hop', frames)
    st0 = st = dict(s.st)
    if run: a = style('neutral'); st = {**st, **{c: v if c not in ('step', 'pace', 'swing', 'bob', 'lift') else v * _clamp(st0[c] / a[c], .6, 1.5) for c, v in RUN.items()}}; s.st = st; s.moods.append((t, t + 9 * k, st))
    if step: st['step'] = step
    if pace: st['pace'] = pace
    burden = max([h.get('load', 0) for h in s.holds if h['t1'] is None] or [0])
    if burden: st['step'] *= 1 - .45 * burden; st['pace'] *= 1 + .25 * burden; st['both'] += .12 * burden; st['bob'] *= .7; st['track'] *= 1 + burden; st['lift'] *= .6; s.st = st; s.moods.append((t, t + 6 * k, st))
    if to is not None and not isinstance(to, (tuple, list, Vector)) and to != 'camera':       # somebody who walks too: where the two meet
        for _ in range(2): p = s.point(to); s.now = t + math.hypot(p.x - s.x, p.y - s.y) / (st['step'] * leg) * st['pace'] * k * _clamp(math.sqrt(leg * s.size / .8), .66, 1.2)
    pts = [s.point(p) for p in list(path or []) + ([to] if to is not None else [])]
    if not pts: raise ValueError('walk needs to= or path=')
    near = 0
    if to is not None:
        o = bpy.data.objects.get(to) if isinstance(to, str) else to if isinstance(to, bpy.types.Object) else None
        near = stop / s.size if stop is not None else 0 if o is None else .85 * s.rig.H if o.get('astrid_roles') else max(o.dimensions.x, o.dimensions.y) / 2 / s.size + .22 * s.rig.H
    pts = [(s.x, s.y)] + [(p.x, p.y) for p in pts]; a, b = np.array(pts[-2]), np.array(pts[-1]); d = np.linalg.norm(b - a); b = a + (b - a) * max(0, d - near) / max(d, 1e-9); pts[-1] = tuple(b); pts = [p for i, p in enumerate(pts) if i == 0 or math.dist(p, pts[i - 1]) > .03 * leg]
    if len(pts) < 2: s.st = st0; return t if face is None else b_turn(s, t, face)
    if len(pts) == 2 and not path and math.dist(*pts) < 1.3 * leg and abs(_wrap(math.degrees(math.atan2(pts[1][0] - s.x, -(pts[1][1] - s.y))) - s.yaw)) > 62:       # nobody turns round for one step back
        v = np.array(pts[1]) - pts[0]; a = math.radians(s.yaw); s.st = st0; e = b_step(s, t, (v[0] * math.sin(a) - v[1] * math.cos(a)) / leg, (v[0] * math.cos(a) + v[1] * math.sin(a)) / leg); return e if face is None else b_turn(s, e, face)
    way = math.degrees(math.atan2(pts[1][0] - pts[0][0], -(pts[1][1] - pts[0][1]))); off = _wrap(way - s.yaw)
    if abs(off) > 62: t = b_turn(s, t, _wrap(s.yaw + off * (1 - 25 / abs(off))) + math.degrees(s.world.to_euler().z), quick=True)
    Q, along = _route(s, pts, s.yaw); S = along[-1]; at = lambda d: (float(np.interp(d, along, Q[:, 0])), float(np.interp(d, along, Q[:, 1])))
    def head(d): p, q = at(max(0, d - .02 * leg)), at(min(S, d + .02 * leg)); return math.degrees(math.atan2(q[0] - p[0], -(q[1] - p[1])))
    P = max(st['pace'] * _clamp(math.sqrt(leg * s.size / .8), .66, 1.2), 5.6) * k; full = st['step'] * leg; ends = [.5, .8] if run else [.74]; tail = [.8, .5] if run else [.84]
    n = max(1, round(S / full + (1 - sum(ends) / len(ends)) * len(ends) + (1 - sum(tail) / len(tail)) * len(tail))); w = np.ones(n)
    for i, e in enumerate(ends[:n]): w[i] = e
    for i, e in enumerate(tail[::-1][:n]): w[-1 - i] = min(w[-1 - i], e)
    w *= np.array([1 + s.rng.uniform(-.025, .025) for _ in w]); p = np.concatenate([[0], np.cumsum(w)]) * S / w.sum(); prep = (.34 + .3 * st['tempo']) * P * (.8 if run else 1)
    if frames: P *= _clamp((frames - 0) / (prep + (n + 1) * P), .5, 2.2); prep = (.34 + .3 * st['tempo']) * P
    c = [t + prep + .92 * P * (1 - max(st['both'], 0) * .3)]
    for i in range(1, n): c.append(c[-1] + P * (1 + s.rng.uniform(-.02, .02) + (.06 if i == n - 1 else 0)))
    close = c[-1] + 1.02 * P; y0 = s.yaw; yaw_end = None
    if face is not None: yaw_end = s.bearing(face, *at(S)); dy = _wrap(yaw_end - head(S)); yaw_end = head(S) + dy if abs(dy) < 75 else None
    first = 'R' if sum(r[2] for r in s.ramps['lean']) > 0 else 'L'
    if abs(off) > 20: first = 'L' if off > 0 else 'R'
    if more_ := s.plants['foot.' + first][-1]['on'] > c[0] - P * .9: first = 'L' if first == 'R' else 'R'
    s.move(t); s.move(t + .7 * prep, *at(.05 * p[1])); turn = lambda y, near_: near_ + _wrap(y - near_); last = y0; track = st['track'] * abs(s.rig.feet['foot.L']['ref'].x)
    for i in range(n + 1):
        side = first if i % 2 == 0 else ('L' if first == 'R' else 'R'); g = 1 if side == 'L' else -1; end = i == n; d = p[-1] if end else p[i + 1]; tc = close if end else c[i]; before = c[i - 1] if i else None; lift = (t + prep if i == 0 else before + st['both'] * P)
        y = turn(head(d), last); wide = track if i < n - 1 else abs(s.rig.feet['foot.L']['ref'].x) * st['width']
        if yaw_end is not None and i >= n - 1: y = y + _wrap(yaw_end - y) * (1 if end else .55)
        px, py = at(d); fwd = s.rng.uniform(-.07, .03) * leg if end else 0; x_, y_ = s.place(fwd - (s.rig.feet['foot.' + side]['ref'].y - s.rig.center.y), g * wide, px, py, y); s.step('foot.' + side, lift, tc, x_, y_, y + g * st['toes_out'] * (.6 if not end else 1), high=run or st['lift'] > .17); s.contacts.append((tc, P))
        db = S if end else p[i + 1] - (p[i + 1] - p[i]) * (.5 if not run else .5 * (1 + st['both'])); s.move(tc if not end else tc - .15 * P, *at(db), turn(y if end else head(min(S, db + .12 * full)), last) if yaw_end is None or i < n - 1 else y); last = s.yaw
    end = close; settle = (7 + 4 * st['tempo']) * k; push = .05 * min(1, full / leg) * (2.2 if run else 1); s.go('hips_fwd', c[-1], close - .1 * P, push, 0, 0, 0); s.go('hips_fwd', close - .1 * P, close + settle, -push, 0, 0, .15); s.go('chest_pitch', close - .5 * P, close + .1 * P, 4 * (2.5 if run else 1), 0, 0, 0); s.go('chest_pitch', close + .1 * P, close + settle * 1.2, -4 * (2.5 if run else 1), 0, 0, .2)
    s.go('hips_up', close - .2 * P, close + .25 * P, -.03 * (2.5 if run else 1), 0, 0, 0); s.go('hips_up', close + .25 * P, close + settle, .03 * (2.5 if run else 1), 0, 0, 0); now = sum(r[2] for r in s.ramps['lean']); goal = .6 if first == ('L' if n % 2 == 0 else 'R') else -.6; s.go('lean', close - .3 * P, close + settle, -goal - now, 0, 0, 0)
    if run or burden: s.st = st0; s.moods.append((close - 1.2 * P, close + 6 * k, st0))
    if face is not None and yaw_end is None: return b_turn(s, close + 2 * k, face)
    return end + 2 * k
def b_run(s, t, **o): return b_walk(s, t, run=True, **o)

def b_turn(s, t, to, mood=None, quick=False, by=None):
    """Turns on the spot: eyes, head, then feet, one after the other. to: a place, object, character, "left", "right", "around", "half_left", "half_right", or an angle of the world."""
    if mood: _mood(s, t, mood)
    ways = dict(left=90, right=-90, around=180, away=180, half_left=45, half_right=-45); y0 = s.yaw; d = float(ways[to]) if isinstance(to, str) and to in ways else _wrap(s.bearing(to) - y0); k = s.k; st = s.st
    if s.rig.four or not s.rig.legs: to = y0 + d + math.degrees(s.world.to_euler().z)
    if abs(d) < 4: return t
    if s.rig.four: return _trot(s, t, None, None, None, to, 'walk', None, None, None)
    if not s.rig.legs: return _hop(s, t, None, None, None, to, 'hop', None)
    if s.sat: s.go('hips_turn', t, t + 12 * k, d * .3); return t + 12 * k
    P = max(7 * k, st['pace'] * k * _clamp(math.sqrt(s.rig.leg * s.size / .8), .66, 1.2) * .95); n = max(1, math.ceil(abs(d) / 85)); x0, y1 = s.x, s.y; bx, by_ = by or (x0, y1); lead = 'L' if d > 0 else 'R'; q = t + (2 if quick else 5) * k; s.move(t); steps = []
    for j in range(n):
        for side in (lead, 'R' if lead == 'L' else 'L'): steps.append((side, (j + 1) / n))
    beat = np.cumsum([0] + [.92 * P * s.rng.uniform(.84, 1.16) for _ in steps])
    for i, (side, u) in enumerate(steps):
        t0 = q + beat[i]; f = s.foot('foot.' + side, x0 + (bx - x0) * u, y1 + (by_ - y1) * u, y0 + d * u); s.step('foot.' + side, t0, t0 + .8 * P, f['x'], f['y'], f['yaw'], heel=3, push=min(st['push'], 30), lift=max(.035, st['lift'] * .8))
    end = q + beat[-2] + .8 * P; s.contacts += [(q + b + .8 * P, P) for b in beat[:-1]] if n > 1 else []; s.move(q); s.move(end - .25 * P, bx, by_, y0 + d); s.go('chest_turn', t + 1, q + P, math.copysign(min(14, abs(d) * .2), d)); s.go('chest_turn', q + P, end + 6 * k, -math.copysign(min(14, abs(d) * .2), d)); return end

def b_step(s, t, fwd=0, left=0, turn=0, frames=None, lift=None):
    """Steps without turning round, in leg lengths: closer, back (fwd=-1.5: backs away), aside. More than half a leg takes several steps."""
    k = s.k; leg = s.rig.leg; d = math.hypot(fwd, left)
    if s.rig.four or not s.rig.legs: x, y = s.place(fwd * leg, left * leg); s.move(t); s.move(t + (frames or 20) * k, x, y, s.yaw + turn); [s.step(r, t + i * 4 * k, t + (i * 4 + 9) * k, **s.foot(r, x, y, s.yaw)) for i, r in enumerate(s.plants)]; return t + (frames or 24) * k
    n = max(1, math.ceil(d / (.62 if fwd >= 0 else .5) - .15)); P = frames * k / (n + 1) if frames else s.st['pace'] * k * _clamp(math.sqrt(leg * s.size / .8), .66, 1.2); a = s.yaw + turn; x0, y0, w0 = s.x, s.y, s.yaw; x, y = s.place(fwd * leg, left * leg); s.move(t); now = sum(r[2] for r in s.ramps['lean']); one = 'L' if left > .05 or (abs(left) <= .05 and now < 0) else 'R'; h = {} if fwd > .05 else dict(heel=-14, push=12)
    for i in range(n + 1):
        side = one if i % 2 == 0 else ('R' if one == 'L' else 'L'); u = min(1, (i + 1) / n); f = s.foot('foot.' + side, x0 + (x - x0) * u, y0 + (y - y0) * u, w0 + _wrap(a - w0) * u, fwd=s.rng.uniform(-.05, .03) * leg if i >= n - 1 else 0); s.step('foot.' + side, t + (.25 + i) * P, t + (1 + i) * P, f['x'], f['y'], f['yaw'], lift=lift or max(.04, s.st['lift']), **h); s.contacts.append((t + (1 + i) * P, P)) if n > 1 else None
    s.move(t + .3 * P); [s.move(t + (.3 + 1.45 * (i + 1) / n + (n - 1) * (i + 1) / n) * P, x0 + (x - x0) * (i + 1) / n, y0 + (y - y0) * (i + 1) / n, w0 + _wrap(a - w0) * (i + 1) / n) for i in range(n)]; return t + (n + 1) * P

def _hop(s, t, to, path, stop, face, gait, frames):
    """Whoever has no two legs: a teapot, a sack, a ghost. It crouches, stretches into the jump, lands and is wide for a moment. gait "glide": it floats or rolls, leans into the start and back at the stop."""
    k = s.k; H = s.rig.H; leg = s.rig.leg; st = s.st; pts = [s.point(p) for p in list(path or []) + ([to] if to is not None else [])]; q = st['tempo'] ** .5 * k * _clamp(math.sqrt(H * s.size / .8), .6, 1.3)
    if gait not in ('hop', 'glide'): raise ValueError('Without legs there is gait="hop" and "glide"')
    s.move(t)
    if pts:
        o = bpy.data.objects.get(to) if isinstance(to, str) else to if isinstance(to, bpy.types.Object) else None; near = stop / s.size if stop is not None else 0 if o is None else .5 * H + max(o.dimensions.x, o.dimensions.y) / 2 / s.size; P = [np.array((s.x, s.y))] + [np.array((p.x, p.y)) for p in pts]; d = np.linalg.norm(P[-1] - P[-2]); P[-1] = P[-2] + (P[-1] - P[-2]) * max(0, d - near) / max(d, 1e-9)
        if np.linalg.norm(P[1] - P[0]) < .05 * H: pts = []
    if pts: Q, along = _route(s, P, s.yaw); S = along[-1]; at = lambda d: (float(np.interp(d, along, Q[:, 0])), float(np.interp(d, along, Q[:, 1]))); way = lambda d: (lambda a, b: math.degrees(math.atan2(b[0] - a[0], -(b[1] - a[1]))))(at(max(0, d - .05 * H)), at(min(S, d + .05 * H)))
    else:
        if face is None: return t
        S = 0; y1 = s.yaw + _wrap(s.bearing(face) - s.yaw); at = lambda d: (s.x, s.y)
    y0 = s.yaw; n = max(1, round(S / (.62 * H * _clamp(st['step'] / .78, .6, 1.3)))) if pts else max(1, math.ceil(abs(y1 - y0) / 80))
    turned = lambda i: y1 - (y1 - y0) * (1 - i / n) if not pts else y0 + _wrap(way(S * i / n) - y0)
    if gait == 'glide':
        T = frames * k if frames else max(18 * q, S / (1.6 * H) * 24 * k * st['tempo']); m = max(6, int(T / (3 * k)))
        for i in range(m + 1): u = i / m; v = u * u * (3 - 2 * u); s.move(t + 4 * q + u * T, *at(S * v), yaw=turned(n * v))
        s.go('hips_pitch', t, t + 9 * q, 13, 0, .1, 0); s.go('chest_pitch', t + 2 * q, t + 11 * q, 9, 0, .1, 0); s.go('hips_pitch', t + .55 * T, t + 4 * q + T, -24, 0, 0, 0); s.go('hips_pitch', t + 4 * q + T, t + 18 * q + T, 11, 0, 0, .3); s.go('chest_pitch', t + .6 * T, t + 5 * q + T, -9, 0, 0, .3); return t + 14 * q + T
    P = (frames * k / n if frames else 15 * q); h = .20 * H / leg * _clamp(.6 + st['bob'] / .05, .5, 1.7); x = t + 1 * k
    for i in range(n):       # each jump a little different from the one before
        r = 1 + s.rng.uniform(-.08, .08); a, b, c = x + .36 * P, x + .86 * P * r, x + P * r; first = i == 0; last = i == n - 1; D = S / n
        s.go('squash', x, x + .22 * P, -.26 if first else -.02, .2, 0, 0); s.go('squash', x + .24 * P, a + 1 * k, .26 + .20, .3, 0, 0); s.go('squash', a + .12 * P, b - 1 * k, -.20, 0, 0, 0); s.go('squash', b - .5 * k, b + 2.2 * k, -.24, .5, 0, 0); last and s.go('squash', b + 2.2 * k, c + 6 * k, .24, .1, 0, .35)
        s.go('hips_pitch', x, a, 13 if pts else 3, 0, .2, 0); s.go('hips_pitch', a, b, -21 if pts else -5, 0, 0, 0); s.go('hips_pitch', b, c + 4 * k, 8 if pts else 2, 0, 0, .3 if last else 0); s.go('hips_tilt', a, b, (4 if i % 2 else -4), 0, 0, 0); s.go('hips_tilt', b, c + 3 * k, (-4 if i % 2 else 4), 0, 0, .2)
        s.more['hips_air'].append(lambda T, a=a, b=b: np.where((T > a) & (T < b), 4 * h * ((T - a) / (b - a)) * (1 - (T - a) / (b - a)), 0)); s.move(a); s.move(b, *at(S * (i + 1) / n), yaw=turned(i + 1)); s.note('leap', a); s.note('land', b, hard=.5); s.marks |= {round(x + .22 * P), round((a + b) / 2), round(b + 2 * k)}; x = c
    return x + 5 * k if face is None or not pts else _hop(s, x + 2 * k, None, None, None, face, 'hop', None)

def b_jump(s, t, to=None, height=.5, frames=None, arms=True):
    """Down, up, land, settle. height in leg lengths. to: where it lands, on top of it if it is an object, or (x, y, z)."""
    k = s.k; q = s.st['tempo'] * k; o = bpy.data.objects.get(to) if isinstance(to, str) else to if isinstance(to, bpy.types.Object) else None; p = s.point(to) if to is not None else Vector((s.x, s.y, s.z)); leg = s.rig.leg; z1 = (_top(s, o, p.x, p.y) if o and not o.get('astrid_roles') else p.z if to is not None and not o and len(to) > 2 and p.z > s.high(p.x, p.y) + .01 * leg else s.high(p.x, p.y)); up = (z1 - s.z) / leg; h = max(height, up + .22, .05); far = math.hypot(p.x - s.x, p.y - s.y) / leg; g_ = 9.8 / (leg * s.size); rise, fall = math.sqrt(2 * h / g_), math.sqrt(2 * (h - up) / g_); fly = (frames or (rise + fall) * 24) * k; deep = _clamp(.16 + .28 * h + .05 * far, .15, .42); t1 = t + 11 * q; t2 = t1 + 3.2 * k; t3 = t2 + fly; top = t2 + fly * rise / (rise + fall)
    A = dict(fwd=-52, out=18, elbow=14, twist=0); U = dict(fwd=128, out=30, elbow=26, twist=10); s.seq(t, [(9, {'hips_up': -deep, 'chest_pitch': 30 if arms else 16, 'hips_pitch': 14 if arms else 8, 'head_pitch': -12, **({'hands': A} if arms else {}), 'shoulders': 3, 'squash': -.05}, 2)], None, 1, snap=.1, over=0)
    s.go('hips_up', t1, t2, deep + .05, -.3, 0, 0); s.go('chest_pitch', t1, t2, -38 if arms else -20, 0, 0, 0, False); s.go('hips_pitch', t1, t2, -18 if arms else -10, 0, 0, 0, False); s.go('shoulders', t1, t2, 9, 0, 0, 0); s.go('squash', t1, t2 + k, .12, 0, 0, 0); s.go('squash', top - 2 * k, t3 - k, -.07, 0, 0, 0); s.go('head_pitch', t1, t2, 6, 0, 0, 0)
    if arms: [s.hand(a, t1 - 3.5 * k + i * k * .7, t2 + 3 * k, U, snap=0, antic=0, over=0) for i, a in enumerate(SIDES)]
    if up > .01:       # from here on it stands on that
        s.high._add(o) if o else s.high.pads.append((p.x, p.y, .6 * leg, z1)); s.high.seen = {}; s.uneven = True
    if s.uneven: s.flights.append((t2, t3, s.z, z1))
    def arc(u): T = u * fly; a = top - t2; return np.where(T < a, h * (1 - ((a - T) / a) ** 2), up + (h - up) * (1 - ((T - a) / (fly - a)) ** 2)) - up * u
    s.more['hips_air'].append(lambda T: np.where((T > t2) & (T < t3), arc(np.clip((T - t2) / fly, 0, 1)), 0)); s.move(t2 - 2 * k); y = s.yaw if far < .1 else s.bearing(tuple(s.world @ p)) if abs(_wrap(s.bearing(tuple(s.world @ p)) - s.yaw)) < 60 else s.yaw; s.move(t3, p.x, p.y, y)
    for i, a in enumerate(('hand.L', 'hand.R', 'foot.L', 'foot.R') if s.rig.four else ('foot.L', 'foot.R')):       # front legs leave and land first
        j = i % 2; x = 2.5 * k * (a[0] == 'h'); f = s.foot(a, p.x, p.y, y, width=s.st['width'] * 1.25); s.step(a, t2 - x + j * .5 * k, t3 - .6 * x + (j * 1.4 - .3) * k, f['x'], f['y'], f['yaw'], air=arc, lift=(.10 + .18 * min(1, h)) * (1 + .5 * j), heel=0 if s.rig.four else -26, push=30 if s.rig.four else 58, soft=.45)
    s.go('hips_up', t3 - .5 * k, t3 + 3.4 * k, -.05 - deep * .95, .4, 0, 0); s.go('hips_up', t3 + 3.4 * k, t3 + 15 * q, deep * .95, .1, 0, .10); s.go('chest_pitch', t3 - 1 * k, t3 + 4.5 * k, 34, .2, 0, 0, False); s.go('chest_pitch', t3 + 4.5 * k, t3 + 17 * q, -26, 0, 0, .12); s.go('hips_pitch', t3, t3 + 4 * k, 12, 0, 0, 0); s.go('hips_pitch', t3 + 4 * k, t3 + 15 * q, -8, 0, 0, 0); s.go('shoulders', t3, t3 + 8 * k, -12, 0, 0, .2); s.go('head_pitch', t3 - k, t3 + 4 * k, -14, 0, 0, 0); s.go('head_pitch', t3 + 5 * k, t3 + 17 * q, 20, 0, 0, .1); s.go('squash', t3 - k, t3 + 3 * k, -.10, .4, 0, 0); s.go('squash', t3 + 3 * k, t3 + 11 * k, .10, .1, 0, .3)
    if arms: [s.hand(a, t3 - 5 * k + i * k, t3 + 3 * k, dict(fwd=34, out=84, elbow=26, twist=-10), snap=0, antic=0, over=0) or s.hand(a, t3 + 2.5 * k + i * k, t3 + 9 * k, dict(fwd=-16, out=34, elbow=22), over=0) or s.hand(a, t3 + 10 * k, t3 + 21 * q, None) for i, a in enumerate(SIDES)]
    s.note('leap', t2); s.note('land', t3, hard=round(_clamp(.5 + h * .5, 0, 1), 2)); s.marks |= {round(x) for x in (t1, t2, (t2 + t3) / 2, t3, t3 + 3.4 * k)}; return t3 + 14 * q

def _top(s, o, x, y):
    """Height of an object at a place, in the space of the armature."""
    d = bpy.context.evaluated_depsgraph_get(); e = o.evaluated_get(d); m = e.matrix_world.inverted(); a, b = m @ (s.world @ Vector((x, y, 50))), m @ (s.world @ Vector((x, y, -50))); hit = e.ray_cast(a, (b - a).normalized()); return (s.inv @ (e.matrix_world @ hit[1])).z if hit[0] else (s.inv @ (o.matrix_world @ Vector(o.bound_box[1]))).z

def b_sit(s, t, on=None, height=None, face=None, hands='rest', back=0):
    """Sits down on an object, or on something that high (metres). It goes there first if it is far, and turns its back to it. face: where it looks when it sits. back: degrees it leans back. hands: "rest" as the mood has it, "knee", "belly" ..., or None. The old and the tired hold on to knee and seat and let themselves fall for the last bit. Four legs sit on the ground with straight front legs."""
    if s.rig.four:
        if on is not None: t = b_walk(s, t, to=on, stop=0) + 2 * s.k
        q = s.st['tempo'] ** .7 * s.k; hip = s.rig.at['hips']; L = max(.1, hip.y - s.rig.limbs['hand.L']['top'].y); l = s.rig.limbs['foot.L']; f = s.rig.feet['foot.L']; leg = s.rig.leg; e = t + 19 * q
        d = min(.86 * s.rig.skin((0, hip.y, hip.z), (0, 0, -1))[0].z, .78 * L); a = math.asin(d / L); far = L * (1 - math.cos(a)) + .06 * leg; paw = -f['ball'].y; up = l['end'].z - (s.rig.at[f['toe']].z if f['toe'] else 0); lie = math.degrees(math.atan2(up, paw)) - 12 if f['toe'] else 0
        o = l['top'] - hip; x = l['end'].y - paw + math.hypot(up, paw) * .98 - (hip.y - far + o.y * math.cos(a) + o.z * math.sin(a)) + .45 * l['len'][0]; s.sat = dict(four={'hips_up': -d / leg, 'hips_pitch': -math.degrees(a), 'chest_pitch': -math.degrees(a) * .85, 'hips_fwd': far / leg, 'roll_L': -lie, 'roll_R': -lie})       # the shin from the hock down lies on the ground, the knee stands beside the belly
        for i, r in enumerate(SIDES): f = s.foot('foot.' + r, s.x, s.y, s.yaw, width=1.25, fwd=x); s.step('foot.' + r, t + (1 + 4 * i) * q, t + (7 + 4 * i) * q, f['x'], f['y'], f['yaw'], lift=.06, heel=0)
        for c, v in s.sat['four'].items(): s.go(c, t + dict(chest_pitch=5, roll_L=8, roll_R=12).get(c, 3) * q, e, v, .1, .03, .04 if c[:4] != 'roll' else 0)
        s.go('head_pitch', t, t + 9 * q, 9, 0, 0, 0); s.go('head_pitch', t + 9 * q, e + 5 * q, -9, 0, 0, .1); s.note('sit', e); s.marks |= {round(t), round(e)}; return e + 3 * q
    if not s.rig.legs: return b_jump(s, t, on, height=.35) if on is not None else b_pose(s, t, {'squash': -.12, 'hips_pitch': -6}, back=None)       # it hops onto it
    k = s.k; q = s.st['tempo'] ** .7 * k; l = s.rig.limbs['foot.L']; thigh = l['len'][0]; p, w = s.rig.skin(l['top'].lerp(l['mid'], .45), (0, -1, 0)); thick = max(.025 * s.rig.H, abs(p.y - l['top'].lerp(l['mid'], .45).y)) if s.rig.skin_ else .05 * s.rig.H; gap = .80 * thigh
    if on is not None:
        o = bpy.data.objects.get(on) if isinstance(on, str) else on; o = o or _no(on); c = s.point(o); z = height / s.size + s.z if height is not None else _top(s, o, c.x, c.y)
        y = s.bearing(face, c.x, c.y) if face is not None else math.degrees(math.atan2(s.x - c.x, -(s.y - c.y))) if math.hypot(s.x - c.x, s.y - c.y) > .05 else s.yaw; fx, fy = s.place(gap, 0, c.x, c.y, y)
        turn = lambda t: b_turn(s, t, y + math.degrees(s.world.to_euler().z)) + 2 * k if abs(_wrap(y - s.yaw)) > 12 else t; near = math.hypot(fx - s.x, fy - s.y) < 1.5 * s.rig.leg
        if near: t = b_turn(s, t, y + math.degrees(s.world.to_euler().z), by=(fx, fy)) + 2 * k if abs(_wrap(y - s.yaw)) > 45 and math.hypot(fx - s.x, fy - s.y) < s.rig.leg else turn(t)
        if near and math.hypot(fx - s.x, fy - s.y) > .10 * s.rig.leg: a = math.radians(s.yaw); vx, vy = (fx - s.x) / s.rig.leg, (fy - s.y) / s.rig.leg; t = b_step(s, t, vx * math.sin(a) - vy * math.cos(a), vx * math.cos(a) + vy * math.sin(a)) - 2 * k
        elif not near: t = turn(b_walk(s, t, to=tuple(s.world @ Vector((fx, fy, 0))), stop=0) + 2 * k)
    else: z = (height or .45) / s.size + s.z
    drop = (z - s.z + thick - l['top'].z) / s.rig.leg; far = gap / s.rig.leg; w = _clamp((s.st['tempo'] - 1.15) / .35, 0, 1); one = s.rng.choice(SIDES); two = 'R' if one == 'L' else 'L'; g = 1 if two == 'L' else -1; H = s.rig.H; rest = {x: hands for x in SIDES} if hands else {}
    x, y = s.place(-gap, g * (s.rig.wide(l['top'].z - .1 * s.rig.torso, l['top'].z + .2 * s.rig.torso) + .05 * H)); seat = None       # beside it, if the seat is wide enough and the arm long enough
    if on is not None and s.rig.shoulder_z - l['top'].z + thick < sum(s.rig.one['len']): M = s.matrix(o); p = M.inverted() @ Vector((x, y, z)); c = [Vector(v) for v in o.bound_box]; seat = dict(to=(x, y, z + .01 * H), palm=(0, 0, -1), fingers=(g * .4, -.9, 0), elbow=(g * .5, .8, -.2), curl=.06, sure=.35) if all(min(v[i] for v in c) < p[i] < max(v[i] for v in c) for i in (0, 1)) else None
    if hands == 'rest': rest = {one: 'knee', two: 'hip' if s.st['shoulders_fwd'] < -6 else seat if seat and (w > .4 or s.st['stand'] >= .75) else 'knee'}
    a, b = t + 11 * q, t + (24 + 6 * w) * q; c = b + 14 * q; f = b - 5 * k; r = .35 + .65 * w; lean = sum(r_[2] for r_ in s.ramps['lean']); s.go('lean', t, b, -lean, 0, 0, 0); s.go('sit', t, b, 1, 0, 0, 0)
    s.go('chest_pitch', t, a + 3 * q, 36, .1, 0, 0); s.go('hips_pitch', t, a, 20, 0, 0, 0); s.go('hips_fwd', t, a + 5 * q, -far * .62, 0, .04, 0); s.go('hips_fwd', a, b, -far * .38, .1, 0, 0); s.go('hips_up', t + 2 * q, b if not w else f + 2 * k, (drop - .02) * (1 - .3 * w), -.15 if not w else 0, 0, 0); w and s.go('hips_up', f, b, (drop - .02) * .3 * w, -.45, 0, 0); s.go('hips_up', b, b + 8 * q, .02, 0, 0, .2); s.go('head_pitch', t, a, -12, 0, 0, 0); s.go('head_pitch', b, c, 12, 0, 0, 0)
    s.go('chest_pitch', b - 2 * q, c, -32 - back, .1, 0, .06); s.go('hips_pitch', b - q, c, -22 - back * .8, 0, 0, 0); s.note('sit', b); s.marks |= {round(x) for x in (a, b, c)}; s.sat = dict(up=drop, fwd=-far, hands=rest, back=back)
    for n, v, late in (('chest_pitch', 8, 0), ('head_pitch', 11, 2), ('shoulders', -7, 1)): s.go(n, b + (late - 1) * k, b + (late + 3) * k, v * r, .3, 0, 0); s.go(n, b + (late + 3) * k, b + (late + 14) * k, -v * r, 0, 0, 0)       # the seat stops the hips, the rest goes on
    for i, side in enumerate((one, two)):
        s.hand(side, t + i * 3 * k, a + i * 5 * k, ('knee' if side == one else seat or 'knee') if w > .4 else dict(fwd=24, out=16 + 6 * i, elbow=30)); rest and s.hand(side, b - 4 * q + i * 4 * k + 8 * w * k, b + 9 * q + i * 6 * k + 8 * w * k, rest[side])
    return c

def b_stand(s, t):
    """Stands up: feet under, nose over the toes, then the legs push."""
    if not s.sat: return t
    if 'four' in s.sat:
        q = s.st['tempo'] ** .7 * s.k; e = t + 16 * q; [s.go(c, t, t + 8 * q if c[:4] == 'roll' else e, -v, .1, 0, 0) for c, v in s.sat['four'].items()]; s.sat = None; [s.step('foot.' + x, t + (9 + 4 * i) * q, t + (15 + 4 * i) * q, *[s.foot('foot.' + x, s.x, s.y, s.yaw)[c] for c in ('x', 'y', 'yaw')], lift=.06, heel=0) for i, x in enumerate(SIDES)]; s.go('head_pitch', t, t + 7 * q, -8, 0, 0, 0); s.go('head_pitch', t + 7 * q, e + 5 * q, 8, 0, 0, 0); s.note('stand', e); return e + 2 * q
    k = s.k; q = s.st['tempo'] ** .7 * k; o = s.sat; s.sat = None; a, b, c = t + 12 * q, t + 26 * q, t + 38 * q; [s.hand(a_, *((t + i * 3 * k, a) if s.st['tempo'] > 1.3 else (a - 2 * q + i * 2 * k, b)), 'knee' if s.st['tempo'] > 1.3 else dict(fwd=16, out=12, elbow=22)) or s.hand(a_, b, c, None) for i, a_ in enumerate(SIDES)]
    s.go('chest_pitch', t, a, 40 + o['back'], .1, .04, 0); s.go('hips_pitch', t, a, 24 + o['back'] * .8, 0, 0, 0); s.go('hips_fwd', a - 5 * q, b - 2 * q, -o['fwd'] + .04, .1, 0, 0); s.go('hips_fwd', b, c, -.04, 0, 0, 0); s.go('hips_up', a - q, b + 2 * q, -o['up'] + .015, .1, .03, 0); s.go('hips_up', b + 2 * q, c, -.015, 0, 0, 0); s.go('sit', a, b, -1, 0, 0, 0); s.go('head_pitch', t, a, -14, 0, 0, 0); s.go('head_pitch', a + 4 * q, c, 14, 0, 0, 0)
    s.go('chest_pitch', a + 2 * q, c, -44, .1, 0, .06); s.go('hips_pitch', a + 2 * q, c, -22, 0, 0, 0); s.go('lean', c - 8 * q, c + 10 * q, s.rng.choice((-.5, .5)), 0, 0, 0); s.note('stand', b); s.marks |= {round(x) for x in (a, b, c)}; return c


# ---------------------------------------------------------------- beats: hands, things, other people

def b_look(s, t, at='ahead', how='', head=None, frames=0, lean=0):
    """Looks at an object, a character, "camera", (x, y, z), "hand.L", or ahead down up left right away up_left down_right aside_left behind behind_left and so on. Eyes first, the head 2 or 3 frames later. how: "", "quick", "slow", or "eyes" when the head stays. head: how much of the way the head goes, 0 to 1. lean: degrees the chest goes toward it."""
    s.look(t, at, how, head); k = s.k * s.st['tempo']
    if lean: s.go('chest_pitch', t + 4 * k, t + 16 * k, lean); s.go('hips_fwd', t + 3 * k, t + 16 * k, .004 * lean)
    return t + max(frames * s.k, 10 * k)

def _side(s, hand, at=None):
    """The hand that is nearer, and free if possible."""
    if hand in SIDES: return hand
    busy = {x for h in s.holds if h['t1'] is None for x in (SIDES if h['kind'] == 'both' else h['kind'])}; have = [a for a in SIDES if 'hand.' + a in s.rig.limbs]; free = [a for a in have if a not in busy] or have[-1:] or ['R']
    if at is None or len(free) == 1: return free[-1]
    return 'L' if ((at - Vector((s.x, s.y, 0))).x * math.cos(math.radians(s.yaw)) + (at.y - s.y) * math.sin(math.radians(s.yaw))) > .02 * s.rig.H else 'R'

def b_point(s, t, at, hand=None, frames=24, look=True):
    """Points at something: eyes, a small pull back, then the arm shoots out and the finger lies on the line between eye and thing."""
    k = s.k; q = s.st['tempo'] * k; P = s.point(at); a = _side(s, hand, P); g = 1 if a == 'L' else -1
    if s.rig.four or 'hand.' + a not in s.rig.limbs: s.look(t, at); return s.seq(t + 4 * q, [(8, {'hips_pitch': 7, 'hips_fwd': .06, 'head_pitch': 5}, frames)], 14, 1)       # the nose points
    eye = Vector((s.x, s.y, s.z + s.rig.eye.z)); d = (P - eye).normalized(); arm = sum(s.rig.limbs['hand.' + a]['len']); off = _wrap(math.degrees(math.atan2(d.x, -d.y)) - s.yaw)
    if look: s.look(t, at)
    t0 = t + 5 * q; s.hand(a, t0, t0 + 7 * q, dict(fwd=46, out=10, elbow=100, wrist=20, curl=.8, index=1), snap=.1, antic=0); s.hand(a, t0 + 7 * q, t0 + 13 * q, dict(to=tuple(eye + d * arm * 2.2), reach=.965, palm=(-g * .5, 0, -.85), curl=.92, index=1, elbow=(g * .8, .2, -.6), sure=.3), snap=.8, antic=0)
    s.seq(t0, [(7, {'chest_turn': -.10 * off - 6 * g, 'chest_pitch': -4, 'hips_fwd': -.03, 'hips_up': -.03, 'shoulder_' + a: 4}, 0), (6, {'chest_turn': .28 * _clamp(off, -60, 60) - 13 * g, 'chest_pitch': 9, 'hips_pitch': 5, 'hips_fwd': .07, 'hips_up': -.015, 'shoulder_' + a: 9, 'chest_tilt': 3 * g}, frames - 4)], 14, 1, over=.05); e = t0 + 13 * q + frames * k; s.hand(a, e, e + 13 * q, None); s.note('point', t0 + 13 * q); return e

def b_wave(s, t, at=None, hand=None, times=3, frames=None):
    """Waves: the hand goes up, then the forearm leads and the hand comes after."""
    k = s.k; q = s.st['tempo'] * k; a = _side(s, hand, s.point(at) if at else None); g = 1 if a == 'L' else -1; n = 9 * q; t1 = t + 11 * q; t2 = t1 + times * n; big = s.st['big']
    if at: s.look(t, at)
    pose = lambda f: dict(fwd=42 + 14 * big, out=58 + 16 * big, twist=-74, elbow=88 - 6 * big + 25 * big * math.sin(2 * math.pi * (f - t1) / n) * float(_ease((f - t1 + .5 * n) / n) * _ease((t2 + .5 * n - f) / n)), palm=0, wrist=-6, curl=.08)
    s.hand(a, t, t1, pose, snap=.3, antic=.05, over=.03); s.seq(t, [(11, {'chest_tilt': -4 * g, 'chest_pitch': -3, 'shoulder_' + a: 7, 'head_tilt': 5 * g, 'hips_up': .008}, (t2 - t1) / q)], 14); s.hand(a, t2, t2 + 13 * q, None); return t2

def b_hands(s, t, on='hip', hand='both', frames=30, back=True, tap=0):
    """Puts one hand or both on the own body: hip back belly chest shoulder chin mouth cheek eyes forehead ear head top knee. tap: how often it pats, scratches or drums there. back=False: they stay. on "cross": folded arms."""
    k = s.k; q = s.st['tempo'] * k; sides = SIDES if hand == 'both' else (hand,); end = t + 12 * q
    for i, a in enumerate(sides):
        g = 1 if a == 'L' else -1; go = dict(fwd=34, out=2, twist=62, elbow=112 - 7 * i, palm=20, wrist=14, curl=.45) if on == 'cross' else 'back' if on == 'behind' else on; t0 = t + i * 2.2 * q; s.hand(a, t0, t0 + 12 * q, go, over=0); end = t0 + 12 * q
        if tap and isinstance(go, str):
            def f(T, a=a, t0=t0 + 12 * q): return 13 * np.sin(2 * math.pi * np.clip((T - t0) / (7 * q), 0, tap)) ** 2
            s.more['curl_' + a].append(lambda T, f=f: f(T) / 26)
    e = max(end + tap * 7 * q, t + 12 * q + frames * k); g = 1 if sides[0] == 'L' else -1; n = (e - t) / q; s.seq(t, [(12, {'chest_pitch': -4 if on in ('hip', 'back', 'behind') else 2, 'chest_turn': -3 * g, 'hips_side': .015 * g, 'head_tilt': 3 * g}, 2), (12 + .4 * n, {'chest_pitch': -2 if on in ('hip', 'back', 'behind') else 3, 'chest_turn': 3 * g, 'hips_side': -.012 * g, 'head_tilt': -2 * g}, max(0, .6 * n - 26))], 12, 1)
    if back: [s.hand(a, e + i * 2 * k, e + 13 * q, None) for i, a in enumerate(sides)]
    return e

def _hold_of(s, what=None):
    o = bpy.data.objects.get(what) if isinstance(what, str) else what
    h = next((h for h in reversed(s.holds) if h['t1'] is None and (o is None or h['obj'].name == o.name)), None)
    if not h: raise ValueError('Nothing is in the hands at this moment. pick or receive comes first')
    return h

def _grips(s, o, M, kind, load):
    """Where hands take hold of a thing, in its own axes: from the sides with both, from the near side with one."""
    c = [M @ Vector(v) for v in o.bound_box]; mid = sum(c, Vector()) / 8; a = math.radians(s.yaw); left, fwd = Vector((math.cos(a), math.sin(a), 0)), Vector((math.sin(a), -math.cos(a), 0)); half = lambda d: max((p - mid).dot(d) for p in c); I = M.inverted(); R = M.to_quaternion().inverted(); hx, hy, hz = half(left), half(fwd), half(Vector((0, 0, 1))); near = lambda way: _skin_of(o, M, mid, way, dict(x=hx, y=hy, z=hz))
    if kind == 'both': low = mid - Vector((0, 0, hz * (.45 if load > .15 else .1))) - fwd * hy * .45; g = {a_: (I @ (near(left * n) + (low - mid)), R @ (-left * n), R @ (fwd * .85 + Vector((0, 0, -.35))).normalized()) for a_, n in (('L', 1), ('R', -1))}
    else:
        n = 1 if kind == 'L' else -1; flat = hz < .35 * min(hx, hy) or hz < .02 * s.rig.H
        way = Vector((0, 0, 1)) if flat else (left * n * .95 - fwd * .2 + Vector((0, 0, .2))).normalized(); p = near(way) + way * .006 * s.rig.H
        if hz < .012 * s.rig.H and hy > .05 * s.rig.H: p = p - fwd * (hy - .02 * s.rig.H)       # a sheet by its edge, between fingers and thumb
        g = {kind: (I @ p, R @ -way, R @ ((fwd * .8 - left * n * .35).normalized() if flat else (fwd * .95 + left * n * .2).normalized()))}       # the palm beside the thing, the fingers past it
    d = [M.to_3x3() @ Vector([(o.bound_box[6][j] - o.bound_box[0][j]) * (i == j) for j in range(3)]) for i in range(3)]; d.sort(key=lambda v: v.length)
    if kind != 'both' and d[2].length > 2.5 * d[1].length: p, palm, fin = g[kind]; ax = R @ d[2].normalized(); round_ = fin - ax * fin.dot(ax); g[kind] = (p, palm, round_.normalized() if round_.length > .2 else palm.cross(ax).normalized())       # the fingers go round a stick, not along it
    return g, mid, (hx, hy, hz)
def _skin_of(o, M, mid, way, h):
    I = M.inverted(); a = I @ (mid + way * 3 * (h['x'] + h['y'] + h['z'])); b = I @ mid
    try: hit = o.ray_cast(a, (b - a).normalized())
    except RuntimeError: hit = (False,)
    return M @ hit[1] if hit[0] else mid + way * min(h.values())

def _bend(s, points, load=0, turn=0):
    """How deep the body has to go so that both hands arrive: tries it out on the measured skeleton. Returns channels of the pose."""
    rig = s.rig; l = rig.one; reach = sum(l['len']) * .93; a = math.radians(s.yaw); hz = rig.at['hips'].z; best = None
    for i in range(41):
        b = i / 40; up = -(.58 + .12 * load) * b; cp = (68 - 18 * load) * min(1, b * 1.25); keep = rig.torso * math.sin(math.radians(cp)) * .42; S0 = l['top'] - rig.at['hips']; far = 0
        for side, p in points.items():
            n = 1 if side == 'L' else -1; S = Vector((abs(S0.x) * n, S0.y, S0.z)); S = _q(cp, turn) @ S; S = _q(0, s.yaw) @ (S + Vector((0, keep, 0))) + Vector((s.x, s.y, s.z + hz + (s.st['hips_up'] + up) * rig.leg)); far = max(far, (p - S).length)
        best = (far, b, up, cp) if best is None or far < best[0] - 1e-4 else best
        if far <= reach: break
    far, b, up, cp = best if far > reach else (far, b, up, cp); return b, {'hips_up': up, 'chest_pitch': cp - s.st['chest_pitch'] * .6, 'hips_pitch': cp * .42, 'head_pitch': -.25 * cp, 'chest_turn': turn, 'knees_out': 10 * b}, far <= reach * 1.03

def b_pick(s, t, what, hand=None, weight=0, carry=None, upright=None, look=True):
    """Takes a thing: walks to it if it is too far, looks, bends as deep as it needs, takes hold, comes up. weight in kilograms: from a tenth of its own body on it takes both hands, tries once in vain, pulls with the legs and leans back. hand: L, R, both. carry: up or down from the chest, in lengths of the trunk. upright: a cup or a lantern does not tip over; by itself for whatever stands higher than it is long."""
    o = bpy.data.objects.get(what) if isinstance(what, str) else what; o = o or _no(what); k = s.k; q = s.st['tempo'] * k; rig = s.rig; leg = rig.leg; H = rig.H * s.size
    if o == s.arm or o.find_armature() == s.arm: raise ValueError(f'{s.arm.name} cannot pick up itself')
    load = _clamp(weight / (21 * H * H) / .55, 0, 1); c = s.point(o); size = max(o.dimensions) / s.size
    big = size > .26 * rig.H or load > .12; hand = hand or ('both' if big else None); near = (.36 * sum(rig.one['len']) + min(o.dimensions.x, o.dimensions.y) / 2 / s.size + .10 * leg) if hand == 'both' else .55 * sum(rig.one['len']); away = math.hypot(c.x - s.x, c.y - s.y)
    if not s.sat and away > near * 1.45: t = b_walk(s, t, to=tuple(s.world @ Vector((c.x, c.y, 0))), stop=near * s.size) + 2 * k
    if not s.sat and abs(_wrap(s.bearing(what) - s.yaw)) > (9 if hand == 'both' else 30): t = b_turn(s, t, what) + 2 * k
    if not any(r[0] == 'h' for r in rig.limbs): raise ValueError(f'{s.arm.name} has no hands to pick something up')
    M = s.matrix(o); kind = 'both' if hand == 'both' else _side(s, hand, c); g, mid, half = _grips(s, o, M, kind, load); turn = 0 if kind == 'both' else (14 if kind == 'R' else -14); depth, pose, ok = _bend(s, {a: M @ p[0] for a, p in g.items()}, load, turn)
    if not ok: s.trouble.append(f'{o.name} is too far from the hands at frame {round(t)}')
    if s.sat: pose = {'chest_pitch': pose['chest_pitch'] * .8, 'chest_turn': turn}
    upright = half[2] >= .55 * max(half[:2]) if upright is None else upright; front = -rig.skin((0, rig.at['chest'].y, rig.at['chest'].z), (0, -1, 0))[0].y + rig.at['chest'].y + half[1] + .012 * rig.H; h = dict(obj=o, t0=0, t1=None, kind=kind, at0=M, grip=g, curl=_clamp(.95 - 3.2 * min(half) / rig.H, .15, .85), load=load, upright=upright, front=front, mid=(mid - M.to_translation())[:], rel=_q(0, s.yaw).inverted() @ M.to_quaternion(), path=[], pose={})
    if look: s.look(t, o)
    if load > .12:       # wide stand first
        P = 10 * q
        for i, a in enumerate(SIDES): f = s.foot('foot.' + a, s.x, s.y, s.yaw, width=1.75, out=18, fwd=(.05 if i else -.05) * leg); s.step('foot.' + a, t + (i + .1) * P, t + (i + .9) * P, f['x'], f['y'], f['yaw'], heel=4, push=14)
        t += 1.7 * P; now = sum(r[2] for r in s.ramps['lean']); s.go('lean', t, t + 10 * q, -now, 0, 0, 0)
    t0 = t + 5 * q; down = (10 + 16 * depth) * q * (1 + .25 * load); tg = t0 + down; [s.go(c_, t0 + (2 * q if c_ == 'head_pitch' else 0), tg - (2 * q if c_ == 'hips_up' else 0), v, .1, .02, 0) for c_, v in pose.items()]
    for i, a in enumerate(g): s.hand(a, t0 + .25 * down + i * 1.4 * k, tg - (1 - i) * 1.2 * k, dict(prop=h), snap=.2, antic=0, over=0)
    s.marks |= {round(t0), round(tg)}; h['t0'] = tg + 2 * k; s.holds.append(h); s.note('grab', tg, what=o.name)
    if load > .12:
        a = tg + 7 * q; b = a + (8 + 5 * load) * q; tug = 5 + 5 * load       # it does not come
        s.go('hips_up', a, a + 7 * q, .06, .4, 0, 0); s.go('hips_up', b, b + 6 * q, -.07, 0, 0, 0); s.go('chest_pitch', a, a + 8 * q, -tug, .4, 0, 0); s.go('chest_pitch', b, b + 6 * q, tug + 1, 0, 0, .1); s.go('shoulders', a, a + 5 * q, -9, .4, 0, 0); s.go('shoulders', b, b + 5 * q, 9, 0, 0, .2); s.go('head_pitch', a, a + 6 * q, 14); s.go('head_pitch', b + 2 * q, b + 12 * q, -26, 0, 0, 0)
        b_face(s, a, 'effort', frames=(b - a) / k, amount=.7, ramp=4); u = b + 16 * q; b_blinks(s, b + 2 * q); s.look(b + 5 * q, 'ahead'); s.go('chest_pitch', b + 8 * q, u, -3 - 2 * load); s.quiet.append((u, u + 30 * q)); s.note('strain', a, what=o.name)        # breathes in, looks up, tries again
        L = (20 + 40 * load) * q; v = u + L; rise = -pose.get('hips_up', 0); b_face(s, u - 2 * q, 'effort', frames=(L + 8 * q) / k, amount=1, ramp=5)
        s.go('hips_up', u, u + .55 * L, .55 * rise, -.2, .04, 0); s.go('hips_up', u + .45 * L, v + 3 * q, .45 * rise - .05 - .07 * load + .001, 0, 0, .04); s.go('chest_pitch', u + .28 * L, v, -pose['chest_pitch'] - 5 - 13 * load + 3 + 2 * load, 0, .05, .05); s.go('hips_pitch', u + .15 * L, v, -pose['hips_pitch'] - 4 * load, 0, 0, 0); s.go('hips_fwd', u + .4 * L, v, .05 + .08 * load, 0, 0, 0); s.go('head_pitch', u + .2 * L, v, -pose['head_pitch'] + 12 + 5 * load, 0, 0, 0); s.go('shoulders', u, u + 6 * q, -7 - 3 * load, .3, 0, 0); s.go('knees_out', u, v, 8, 0, 0, 0)
        shake = lambda T, w=1.: w * load * np.clip((T - u) / (6 * q), 0, 1) * (np.clip((v + 14 * q - T) / (14 * q), .18, 1)) * (np.sin(T / k * 2.35) + .6 * np.sin(T / k * 3.7 + 1)); s.more['chest_pitch'].append(lambda T: shake(T, .55)); s.more['head_tilt'].append(lambda T: shake(T, .8)); s.more['chest_tilt'].append(lambda T: shake(T, .35)); s.more['chest_tilt'].append(lambda T: 5 * load * np.sin(np.clip((T - u) / (v - u), 0, 1) * 2 * math.pi) * np.clip((v - T) / (5 * q), 0, 1))
        h['path'].append(dict(t0=u + .10 * L, t1=v, goal='carry', up=(carry if carry is not None else -.30) , snap=-.25, over=0)); h['pose'] = {'hips_up': -.05 - .07 * load, 'chest_pitch': -5 - 13 * load, 'hips_pitch': -4 * load, 'hips_fwd': .05 + .08 * load, 'head_pitch': 0, 'shoulders': -7 - 3 * load, 'knees_out': 8}; s.marks |= {round(x) for x in (a + 7 * q, b, u, v)}; s.note('lift', v, what=o.name)
        i = 'L' if s.rng.random() < .5 else 'R'; f = s.foot('foot.' + i, s.x, s.y, s.yaw, width=1.6, out=16, fwd=-.20 * leg); s.step('foot.' + i, v + 3 * q, v + 10 * q, f['x'], f['y'], f['yaw'], heel=-10, push=12); s.go('chest_tilt', v + 1 * q, v + 8 * q, 4 * (-1 if i == 'L' else 1)); s.go('chest_tilt', v + 8 * q, v + 20 * q, -4 * (-1 if i == 'L' else 1)); return v + 16 * q
    u = tg + 4 * k; v = u + (11 + 13 * depth) * q; [s.go(c_, u + (0 if c_ == 'hips_up' else 1.5 * q), v + (3 * q if c_ == 'chest_pitch' else 0), -v_, .1, .03, .05) for c_, v_ in pose.items()]
    if kind == 'both': h['path'].append(dict(t0=u + .1 * (v - u), t1=v, goal='carry', up=carry if carry is not None else -.15, snap=0, arc=.02 * rig.H)); h['pose'] = {'chest_pitch': -3}; s.go('chest_pitch', u, v, -3)
    else:
        h['carry'] = c_ = dict(fwd=30 + 40 * (carry or 0), out=15, twist=20, elbow=72, palm=0, wrist=0, curl=h['curl']); W = M @ g[kind][0]; l1, l2 = rig.limbs['hand.' + kind]['len']
        while c_['elbow'] < 124 and s.z + rig.shoulder_z - l1 * math.cos(math.radians(c_['fwd'])) - l2 * math.cos(math.radians(c_['fwd'] + c_['elbow'])) < W.z + .11 * rig.H: c_['elbow'] += 4; c_['fwd'] += .5       # a table is higher than the hand it hangs from: not through it
        s.hand(kind, u - 2 * k, u + .45 * (v - u), dict(to=tuple(W + Vector((0, 0, .10 * rig.H))), curl=h['curl'], palm=tuple(_q(0, -s.yaw) @ (M.to_quaternion() @ g[kind][1])), fingers=tuple(_q(0, -s.yaw) @ (M.to_quaternion() @ g[kind][2])), sure=.4), snap=0, over=0, antic=0, own=True); s.hand(kind, u + .4 * (v - u), v + 3 * q, h['carry'], over=.03, antic=0, own=True)
    s.marks.add(round(v)); return v + 3 * q

def b_put(s, t, at=None, what=None, look=True):
    """Puts down what it holds: at is an object to put it on, a place (x, y, z), or None for the ground in front."""
    h = _hold_of(s, what); o = h['obj']; k = s.k; q = s.st['tempo'] * k; rig = s.rig; load = h['load']; low = min((o.matrix_world.to_quaternion() @ Vector(c) * o.matrix_world.to_scale().x).z for c in o.bound_box) / s.size
    if at is None: x, y = s.place(h['front'] + .05 * rig.leg if h['kind'] == 'both' else .45 * rig.leg, 0 if h['kind'] == 'both' else (.14 * rig.leg * (1 if h['kind'] == 'L' else -1))); p = Vector((x, y, s.high(x, y) - low))
    else:
        t_ = bpy.data.objects.get(at) if isinstance(at, str) else at if isinstance(at, bpy.types.Object) else None; p = s.point(at)
        if t_: p = Vector((p.x, p.y, _top(s, t_, p.x, p.y) - low))
        elif not isinstance(at, str) and len(at) < 3: p.z = s.high(p.x, p.y) - low
        near = h['front'] + .10 * rig.leg if h['kind'] == 'both' else .5 * sum(rig.one['len']); w = tuple(s.world @ p)
        if not s.sat and math.hypot(p.x - s.x, p.y - s.y) > near * 1.5: t = b_walk(s, t, to=(w[0], w[1], 0), stop=near * s.size) + 2 * k
        if not s.sat and abs(_wrap(s.bearing(w) - s.yaw)) > (9 if h['kind'] == 'both' else 30): t = b_turn(s, t, w) + 2 * k
    M = Matrix.Translation(p) @ (_q(0, s.yaw) @ h['rel'] if h['kind'] == 'both' or not h.get('upright') else h['at0'].to_quaternion()).to_matrix().to_4x4() @ Matrix.Diagonal((*h['at0'].to_scale(), 1)); s.placed[o.name] = M; depth, pose, ok = _bend(s, {a: M @ g[0] for a, g in h['grip'].items()}, load)
    if s.sat: pose = {'chest_pitch': pose['chest_pitch'] * .8}
    if look: s.look(t, tuple(s.world @ p))
    t0 = t + 3 * q; tg = t0 + (12 + 16 * depth) * q * (1 + .5 * load); [s.go(c, t0, tg, v, 0, .02, 0) for c, v in pose.items()]; s.marks |= {round(t0), round(tg)}
    if h['kind'] == 'both': h['path'].append(dict(t0=t0, t1=tg, goal=M, snap=0, arc=.03 * rig.H)); [s.hand(a, tg + 5 * q + i * k, tg + 18 * q, None, own=True) for i, a in enumerate(h['grip'])]
    else:
        a = h['kind']; hold = dict(h, at0=M, kind=a); s.hand(a, t0, tg, dict(prop=dict(h, at0=M)), antic=0, over=0, own=True); s.hand(a, tg + 5 * q, tg + 17 * q, None, own=True)
    h['t1'] = tg + 2 * k; u = tg + 6 * q; v = u + (11 + 12 * depth) * q; [s.go(c, u, v, -v_, .1, 0, .05) for c, v_ in pose.items()]; [s.go(c, u, v, -v_, 0, 0, 0) for c, v_ in h['pose'].items()]; look and s.look(v - 6 * q, 'ahead'); s.note('put', tg, what=o.name, hard=round(.3 + .6 * load, 2)); return v

def b_give(s, t, to, what=None, frames=10):
    """Holds a thing out to another character and lets go 3 frames after the other hand has it. The other one gets ("receive", {"what":, "from_":}) at the frame "touch" in this event. It goes nearer if the arms are too short, and holds it as high as the other one's chest is at that moment: play the other one first, sitting or standing, and once more with the receive."""
    h = _hold_of(s, what); k = s.k; q = s.st['tempo'] * k; b = find(to); r = Rig(b); a = 'both' if h['kind'] == 'both' else h['kind']; arm = sum(s.rig.one['len']); size = b.matrix_world.to_scale().z / s.size; arm2 = sum(r.one['len']) * size; you = s.point(b); d = math.hypot(you.x - s.x, you.y - s.y)
    if not s.sat and d > .8 * (arm + arm2) + .05 * s.rig.H: t = b_walk(s, t, to=b, stop=.72 * (arm + arm2) * s.size) + 2 * k
    if abs(_wrap(s.bearing(b) - s.yaw)) > 14: t = b_turn(s, t, b) + 2 * k
    t0 = t + 5 * q; tg = t0 + 14 * q; let = tg + frames * k
    with _alone(*_line(b)) as (solo, vl): e = solo.frame(round(tg), b)[0]; C = s.inv @ e.matrix_world @ e.pose.bones[r.role['chest']].matrix.to_translation()
    me = Vector((s.x, s.y, 0)); C.z += .02 * r.H * size; way = Vector((C.x - s.x, C.y - s.y, 0)); far = way.length; p = me + way.normalized() * min(far * .56, arm * .95 + .03 * s.rig.H, far - .3 * arm2); p.z = min(.35 * (s.z + s.rig.at['chest'].z) + .65 * C.z, C.z + .02 * s.rig.H); s.look(t, h['obj'], '', .5); s.look(t0 + 4 * q, b)
    if a == 'both': p.z -= .05 * s.rig.H; h['path'].append(dict(t0=t0, t1=tg, goal=Matrix.Translation(p) @ (_q(0, s.yaw) @ h['rel']).to_matrix().to_4x4() @ Matrix.Diagonal((*h['at0'].to_scale(), 1)), snap=.1, arc=.02 * s.rig.H)); [s.hand(x, let + 4 * k + i * k, let + 18 * q, None, own=True) for i, x in enumerate(SIDES)]
    else: s.hand(a, t0, tg, dict(to=tuple(p), curl=h['curl'], palm=((.6 if a == 'R' else -.6), 0, .8), fingers=(0, -1, .1), sure=.5), antic=.03, own=True); s.hand(a, let + 5 * k, let + 18 * q, None, own=True)
    low = _clamp((s.z + s.rig.at['chest'].z - p.z) / s.rig.H, 0, .3); s.seq(t0, [(14, {'chest_pitch': 7 + 70 * low, 'hips_pitch': 40 * low, 'hips_up': -.5 * low, 'hips_fwd': .05, 'head_pitch': -4}, frames + 2)], 16, 1); [s.go(c, let, let + 12 * q, -v, 0, 0, 0) for c, v in h['pose'].items()]; h['t1'] = let; s.note('give', let, what=h['obj'].name, to=b.name, touch=round(let - 4 * k), place=[round(v, 3) for v in s.world @ p]); return let + 6 * k

def b_receive(s, t, what, from_=None, hand=None, upright=None):
    """Takes a thing out of the hands of another character, draws it to itself, looks at it and then at the giver. t: the frame the hand arrives, "touch" in what the giver's play returned; the reaching begins 11 frames before. Play the giver first."""
    o = bpy.data.objects.get(what) or _no(what); k = s.k; q = s.st['tempo'] * k
    with _alone(*_line(o)) as (solo, vl): M = s.inv @ solo.frame(round(t), o)[0].matrix_world
    kind = hand or ('both' if max(o.dimensions) / s.size > .26 * s.rig.H else _side(s, None, M.to_translation())); g, mid, half = _grips(s, o, M, kind, 0); rig = s.rig; upright = half[2] >= .55 * max(half[:2]) if upright is None else upright; front = -rig.skin((0, rig.at['chest'].y, rig.at['chest'].z), (0, -1, 0))[0].y + rig.at['chest'].y + half[1] + .012 * rig.H; tg = t + 4 * k
    h = dict(obj=o, t0=tg, t1=None, kind=kind, at0=M, grip=g, curl=_clamp(.95 - 3.2 * min(half) / rig.H, .15, .85), load=0, upright=upright, front=front, mid=(mid - M.to_translation())[:], rel=_q(0, s.yaw).inverted() @ M.to_quaternion(), path=[], pose={}); s.holds.append(h); s.look(t - 14 * q, o)
    for i, a in enumerate(g): s.hand(a, t - 11 * q + i * 1.5 * k, t, dict(prop=h), antic=.04, over=0, own=True)
    s.seq(t - 11 * q, [(11, {'chest_pitch': 9, 'hips_fwd': .04, 'head_pitch': 2}, 6)], 18, 1); u = tg + 4 * k; v = u + 18 * q
    if kind == 'both': h['path'].append(dict(t0=u, t1=v, goal='carry', up=-.15))
    else: h['carry'] = dict(fwd=32, out=3, twist=34, elbow=98, wrist=0, curl=h['curl']); s.hand(kind, u, v, h['carry'], antic=0, own=True)
    s.seq(u + 4 * q, [(15, {'shoulders': 4, 'chest_pitch': 4, 'head_pitch': 6}, 14)], 16, 1); from_ and s.look(v + 14 * q, from_); s.note('grab', t, what=o.name); return v + 18 * q

def b_reach(s, t, at, hand=None, frames=16, curl=.2, palm=None, look=True):
    """Touches a place or a thing and leaves the hand there for some frames: a door, a wall. On a character it is the shoulder that is nearer; the eyes stay on the face."""
    k = s.k; q = s.st['tempo'] * k; o = bpy.data.objects.get(at) if isinstance(at, str) else at if isinstance(at, bpy.types.Object) else None; P = s.point(at); a = _side(s, hand, P); S = Vector((s.x, s.y, s.z + s.rig.shoulder_z)); g = {}
    if o and o.type == 'MESH': M = s.matrix(o); P = _skin_of(o, M, P, (S - P).normalized(), dict(x=.5, y=.5, z=.5))
    who = o.get('astrid_roles') if o and o != s.arm else None
    if who:
        ro = json.loads(who)
        with _alone(*_line(o)) as (solo, vl): p = solo.frame(round(t + 16 * q), o)[0]; near = [s.inv @ (p.matrix_world @ p.pose.bones[ro[r]].tail) for r in ('shoulder.L', 'shoulder.R') if ro.get(r) in o.pose.bones]
        if near: P = min(near, key=lambda p: (p - S).length); P = P + Vector((0, 0, .035 * o['astrid_height'] * o.matrix_world.to_scale().z / s.size)) + .02 * s.rig.H * (S - P).normalized(); palm = palm or (0, 0, -1)
    far = math.hypot(P.x - s.x, P.y - s.y); want = .8 * sum(s.rig.one['len'])
    if not s.sat and s.rig.legs and far > 1.35 * want + .05 * s.rig.H: t = b_walk(s, t, to=tuple(s.world @ Vector((P.x, P.y, 0))), stop=want * s.size) + 2 * k; S = Vector((s.x, s.y, s.z + s.rig.shoulder_z))
    if look: s.look(t, o.name if who else tuple(s.world @ P))
    depth, pose, ok = _bend(s, {a: P}, 0, 12 if a == 'R' else -12); t0 = t + 4 * q; tg = t0 + 12 * q
    if not ok: s.trouble.append(f'{getattr(o, "name", at)} is too far for the hand at frame {round(tg)}')
    s.hand(a, t0, tg, dict(to=tuple(P), curl=curl, **({'palm': palm} if palm else {}), fingers=(0, -1, .1) if who else (0, -.5, .85) if P.z > .5 * s.rig.shoulder_z else (0, -.8, -.4)), over=0); s.seq(t0, [(12, pose, frames / s.st['tempo'])], 13, 1); e = tg + frames * k; s.hand(a, e, e + 13 * q, None); look and s.look(e + 4 * q, 'ahead'); s.note('touch', tg); return e


def b_hug(s, t, who, frames=44, how=1):
    """Takes another character into its arms: opens them on the way, closes them behind the back, the head goes to the side, the eyes close, and it holds longer than one would think. The other one answers with a hug of its own some 10 frames later, played afterwards, or stands stiff and does not, which is also a story."""
    k = s.k; q = s.st['tempo'] ** .5 * k; b = find(who); r = Rig(b); size = b.matrix_world.to_scale().z / s.size; front = lambda g: g.at['chest'].y - g.skin((0, g.at['chest'].y, g.at['chest'].z), (0, -1, 0))[0].y; near = front(s.rig) + front(r) * size + .035 * s.rig.H
    def chest(f):
        with _alone(*_line(b)) as (solo, vl): p = solo.frame(round(f), b)[0]; return s.inv @ p.matrix_world @ p.pose.bones[r.role['chest']].matrix.to_translation()
    you = chest(t + 17 * q); d = math.hypot(you.x - s.x, you.y - s.y); near += .10 * s.rig.leg * (abs(s.z + s.rig.at['chest'].z - you.z) > .3 * s.rig.H)
    if not s.sat and s.rig.legs and d > near + .5 * s.rig.leg: t = b_walk(s, t, to=tuple(s.world @ Vector((you.x, you.y, 0))), stop=(near + .12 * s.rig.leg) * s.size)
    elif abs(_wrap(s.bearing(b) - s.yaw)) > 14: t = b_turn(s, t, b) + 2 * k
    you = chest(t + 17 * q); d = math.hypot(you.x - s.x, you.y - s.y)
    if not s.sat and s.rig.legs and near + .04 * s.rig.leg < d < near + .8 * s.rig.leg: b_step(s, t - 4 * q, fwd=(d - near) / s.rig.leg)
    tg = t + 17 * q; e = tg + frames * k; C = you
    way = Vector((C.x - s.x, C.y - s.y, 0)).normalized(); side = Vector((-way.y, way.x, 0)); deep = (r.skin((0, r.at['chest'].y, r.at['chest'].z), (0, 1, 0))[0].y - r.at['chest'].y) * size; tall = (s.z + s.rig.shoulder_z - C.z) / s.rig.H; low = _clamp(tall - .12, 0, .3); g = 1 if s.rig.H > r.H * size or s.rig.H == r.H * size and s.arm.name < b.name else -1; reach = sum(s.rig.one['len'])
    for i, a in enumerate(SIDES):
        n = 1 if a == 'L' else -1; z = C.z + (.10 if n == g else -.02) * r.H * size; P = Vector((C.x, C.y, z)) + way * (deep + .01 * s.rig.H) - side * n * .035 * s.rig.H; P.z = min(P.z, s.z + s.rig.shoulder_z + .3 * reach)
        s.hand(a, t - 8 * q + i * 2 * k, t + 5 * q, dict(fwd=62, out=58, twist=6, elbow=26, palm=-10, curl=.1), over=0); s.hand(a, t + 5 * q + i * 1.5 * k, tg + i * 1.5 * k, dict(to=tuple(P), palm=(0, 1, 0), fingers=(-n, 0, .15), elbow=(n * .9, -.1, -.35), curl=.18, sure=.5), snap=0, antic=0, over=0); s.hand(a, e + i * 2 * k, e + 18 * q, None)
    s.look(t - 10 * q, b); b_face(s, tg - 4 * k, dict(blink=.92, smile=.5, brow_up=.5), frames=frames - 6, ramp=8); s.quiet.append((tg - 4 * k, e))
    s.seq(t, [(17, {'chest_pitch': 6 + 105 * low, 'hips_pitch': 45 * low, 'hips_up': -.8 * low, 'head_pitch': 12 if g > 0 else -9, 'head_tilt': -15 * g, 'head_turn': 12 * g, 'shoulders': 5, 'hips_fwd': .02}, .5 * frames * k / q), (12, {'chest_pitch': 9 + 105 * low, 'hips_pitch': 45 * low, 'hips_up': -.8 * low - .01, 'head_pitch': 14 if g > 0 else -11, 'head_tilt': -18 * g, 'head_turn': 13 * g, 'shoulders': 9, 'hips_fwd': .03, 'chest_tilt': 3 * g}, max(1, .5 * frames * k / q - 12))], 20, how, q / k, snap=.05, over=.02); s.note('hug', tg, who=b.name); return e

def b_dance(s, t, beats=8, bpm=112, big=1):
    """Dances on the spot in the time of the music: into the knees on every beat, from side to side, the arms against it, a clap on every fourth. bpm: of the song; the first beat falls on t."""
    k = s.k; P = s.fps * 60 / bpm; g = 1 if sum(r[2] for r in s.ramps['lean']) < 0 else -1; now = sum(r[2] for r in s.ramps['lean']); on = lambda T: _ease((T - t + 2 * k) / (4 * k)) * _ease((t + beats * P + 2 * k - T) / (6 * k)); u = lambda T: (T - t) / P; e = t + beats * P; dip = lambda T, late=0: np.cos(2 * math.pi * (u(T) - late)); s.go('lean', t - 3 * k, t + 2 * k, -now, 0, 0, 0)
    side = lambda T, late=0: np.cos(math.pi * (u(T) - late)); s.more['hips_up'].append(lambda T: big * on(T) * (-.06 - .045 * dip(T))); s.more['hips_side'].append(lambda T: .10 * big * g * on(T) * side(T)); s.more['hips_tilt'].append(lambda T: -9 * big * g * on(T) * side(T, .06)); s.more['hips_turn'].append(lambda T: 10 * big * g * on(T) * side(T)); s.more['chest_turn'].append(lambda T: -12 * big * g * on(T) * side(T, .12)); s.more['chest_tilt'].append(lambda T: 7 * big * g * on(T) * side(T, .15)); s.more['chest_pitch'].append(lambda T: 5 * big * on(T) * dip(T, .1)); s.more['shoulders'].append(lambda T: 4 * big * on(T) * dip(T, .2)); s.more['head_tilt'].append(lambda T: 8 * big * g * on(T) * side(T, .25)); s.more['head_pitch'].append(lambda T: 7 * big * on(T) * dip(T, .12)); s.more['squash'].append(lambda T: -.05 * big * on(T) * dip(T, .05)); s.contacts.append((t, P))
    def arm(a):
        n = 1 if a == 'L' else -1; w = lambda f: math.cos(math.pi * ((f - t) / P - .18)) * n * g
        return lambda f: dict(fwd=8 + 30 * w(f), out=40 + 10 * w(f), twist=-6, elbow=78 + 16 * w(f), wrist=-16 * w(f), curl=.45)
    clap = lambda n: dict(fwd=38, out=6, twist=42, elbow=68, palm=0, wrist=4, curl=.05); [s.hand(a, t - 7 * k, t + 1 * k, arm(a), over=0, antic=0) for a in SIDES]
    for i in range(3, beats, 4): c = t + i * P; [s.hand(a, c - .5 * P, c, clap(a), snap=.2, over=0, antic=0) or s.hand(a, c + 1.5 * k, c + .6 * P, arm(a), over=0, antic=0) for a in SIDES]; s.note('clap', c)
    if s.rig.legs and not s.rig.four:
        for i in range(beats):       # the free foot lifts and comes down on the beat
            a = 'R' if (g > 0) == (i % 2 == 0) else 'L'; f = s.foot('foot.' + a, s.x, s.y, s.yaw, width=1.5 * s.st['width'], out=16, fwd=(.10 if i % 4 < 2 else -.04) * s.rig.leg); s.step('foot.' + a, t + (i + .42) * P, t + (i + 1) * P, f['x'], f['y'], f['yaw'], heel=-16, push=26, lift=.09 * big)
    b_face(s, t - 4 * k, dict(smile=.8, brow_up=.4), frames=beats * P / k, ramp=8); [s.hand(a, e, e + 13 * k, None) for a in SIDES]; s.go('lean', e, e + 12 * k, .55 * g, 0, 0, 0); s.marks |= {round(t + i * P) for i in range(beats + 1)}; return e


# ---------------------------------------------------------------- beats: feelings that show

def b_mood(s, t, mood, frames=16, **more):
    """Another mood from here on, in posture, movement and face. "happy+tired", "sad*.5", and any number of a mood."""
    return _mood(s, t, {'mood': mood, **more} if more else mood, frames)
def b_face(s, t, face, amount=1, frames=24, ramp=5, stay=False):
    """A face: a name of FACES or {"smile": .8, "brow_up.L": .5}. One side of the brows comes a little later by itself. stay: it remains."""
    f = FACES.get(face) if isinstance(face, str) else face; k = s.k
    if f is None: raise ValueError(f'No face "{face}". There are: {", ".join(FACES)}')
    for i, (x, v) in enumerate(f.items()): d = i * .5 * k; s.go('face:' + x, t + d, t + d + ramp * k, v * amount, .3, 0, .06 if ramp < 9 else 0); stay or s.go('face:' + x, t + d + (ramp + frames) * k, t + d + (ramp + frames + ramp * 1.8) * k, -v * amount, 0, 0, 0)
    return t + ramp * k if stay else t + (ramp + frames) * k
def b_blinks(s, t, times=1): [s.blinks.append((t + i * 7 * s.k, 'beat')) for i in range(times)]; return t + 7 * s.k * times
def b_blink(s, t, times=1): "A blink of its own. Two in a row are doubt or surprise."; return b_blinks(s, t, times)
def b_idle(s, t, frames=48): "Stands, breathes, shifts its weight, looks about. The same happens by itself in every gap longer than 40 frames. For waiting that shows there is wait."; return t + frames * s.k
def _roll(s, f, side=''):
    """Rolls the standing feet: heels up for positive degrees, toes up for negative ones, and the body rises with the heels. f: degrees for every frame."""
    if not s.rig.feet: return
    b = abs(s.rig.feet['foot.L']['ball'].y) / s.rig.leg; s.more['roll' + ('_' + side if side else '')].append(f); side or s.more['hips_up'].append(lambda T: b * np.sin(np.radians(np.maximum(f(T), 0))))
def b_wait(s, t, frames=72, how='rock', back=True):
    """Waits so that one sees it. how: "rock" on heels and toes with the hands behind the back, "tap" with one foot and crossed arms, "kick" at nothing on the ground with the eyes down."""
    k = s.k; e = t + frames * k; on = lambda T, a=8: _ease((T - t) / (a * k)) * _ease((e - T) / (a * k)); q = s.st['tempo'] ** .5 * k; g = 1 if sum(r[2] for r in s.ramps['lean']) > 0 else -1; free = 'R' if g > 0 else 'L'
    if s.rig.four: return e
    if not s.rig.legs: s.seq(t, [x for i in range(max(1, round(frames / 26))) for x in ((13, {'hips_tilt': 7, 'head_tilt': 5, 'squash': -.04}, 0), (13, {'hips_tilt': -7, 'head_tilt': -5, 'squash': .03}, 0))], 10, 1, 1); return e
    if how == 'rock':
        p = 30 * q; w = lambda T: np.sin(2 * math.pi * np.maximum(T - t - 4 * k, 0) / p); _roll(s, lambda T: on(T) * np.where(w(T) > 0, 17 * w(T), 11 * w(T))); s.more['hips_fwd'].append(lambda T: .060 * on(T) * w(T + 1.2 * k)); s.more['chest_pitch'].append(lambda T: -5 * on(T) * w(T - 1.5 * k)); s.more['head_tilt'].append(lambda T: 4 * on(T) * np.sin(math.pi * (T - t) / p)); now = sum(r[2] for r in s.ramps['lean']); s.go('lean', t, t + 8 * k, -now); s.go('lean', e - 4 * k, e + 12 * k, now)
        for i, a in enumerate(SIDES): s.hand(a, t + i * 2 * k, t + (16 + i * 2) * k, 'back'); back and s.hand(a, e + i * 2 * k, e + (18 + i * 2) * k, None)
    elif how == 'tap':
        p = 11 * q; _roll(s, lambda T: -17 * on(T, 6) * (T > t + 10 * k) * np.abs(np.sin(math.pi * (T - t) / p)) ** 1.5 * (np.sin(math.pi * (T - t) / (4.5 * p)) > -.35), free); s.go('hips_side', t, t + 10 * k, .06 * g); s.go('hips_side', e, e + 12 * k, -.06 * g); s.go('hips_tilt', t, t + 10 * k, -5 * g); s.go('hips_tilt', e, e + 12 * k, 5 * g); b_hands(s, t, 'cross', frames=frames - 12, back=back); s.go('head_tilt', t + 4 * k, t + 16 * k, 7 * g); s.go('head_tilt', e, e + 12 * k, -7 * g)
    elif how == 'kick':
        s.look(t, 'down', 'slow'); s.look(e, 'ahead'); b_shift(s, t, 'L' if g > 0 else 'R', .85); s.seq(t, [(12, {'chest_pitch': 7, 'shoulders': 3, 'head_tilt': 5 * g}, frames - 14)], 14, 1, 1); x = t + 14 * k; f0 = s.foot('foot.' + free, s.x, s.y, s.yaw)
        while x + 20 * q < e: f = s.foot('foot.' + free, s.x, s.y, s.yaw, fwd=.20 * s.rig.leg, width=1.15); s.step('foot.' + free, x, x + 8 * q, f['x'], f['y'], f['yaw'], heel=-14, push=22, lift=.04); s.step('foot.' + free, x + 11 * q, x + 19 * q, f0['x'], f0['y'], f0['yaw'], heel=-10, push=8, lift=.02); x += (26 + s.rng.uniform(0, 12)) * q
    else: raise ValueError('wait knows how="rock", "tap" and "kick"')
    return e
def b_hesitate(s, t, toward=None, hold=9):
    """Wants to go and does not dare: weight forward, half a step, stops in the middle, a blink, and back again."""
    k = s.k; q = s.st['tempo'] ** .5 * k; leg = s.rig.leg
    if s.rig.four or not s.rig.legs: return s.seq(t, [(9, {'hips_fwd': .13, 'head_pitch': 6}, hold), (10, {'hips_fwd': -.05, 'head_pitch': -4}, 6)], 12, 1, q / k)
    if toward is not None and abs(_wrap(s.bearing(toward) - s.yaw)) > 25: t = b_turn(s, t, toward)
    side = 'R' if sum(r[2] for r in s.ramps['lean']) > 0 else 'L'; g = 1 if side == 'L' else -1; now = sum(r[2] for r in s.ramps['lean']); s.go('lean', t, t + 9 * q, -.8 * g - now, 0, 0, 0); f0 = s.foot('foot.' + side, s.x, s.y, s.yaw); f = s.foot('foot.' + side, s.x, s.y, s.yaw, fwd=.42 * leg); a, b = t + 5 * q, t + 15 * q; c = b + hold * k; s.step('foot.' + side, a, b, f['x'], f['y'], f['yaw'], heel=-16, push=30, lift=.09); s.step('foot.' + side, c, c + 12 * q, f0['x'], f0['y'], f0['yaw'], heel=-12, push=10, lift=.05); s.contacts.append((b, 10 * q)); b_blinks(s, b + 2 * k)
    other = 'R' if side == 'L' else 'L'; s.hand(other, t + 5 * q, b, dict(fwd=42, out=12, twist=10, elbow=60, palm=-20, wrist=-14, curl=.25)); s.hand(other, c - 2 * k, c + 9 * q, dict(fwd=20, out=6, twist=40, elbow=96, curl=.75, wrist=20)); s.hand(other, c + 16 * q, c + 30 * q, None)
    return s.seq(t, [(15, {'hips_fwd': .13, 'chest_pitch': 7, 'head_pitch': -3, 'hips_up': -.02}, hold * k / q), (13, {'hips_fwd': -.03, 'chest_pitch': -5, 'head_pitch': 6, 'shoulders': 6, 'hips_up': -.01}, 8)], 14, 1, q / k, snap=.1, over=.02)
def b_shift(s, t, to=None, amount=.7):
    """Weight over to the other leg, or to "L" or "R"."""
    now = sum(r[2] for r in s.ramps['lean']); goal = amount * (dict(L=1, R=-1)[to] if to else -math.copysign(1, now or 1)); d = 18 * s.st['tempo'] * s.k; s.go('lean', t, t + d, goal - now, 0, .06, .05); s.go('hips_up', t, t + .5 * d, -.012, 0, 0, 0); s.go('hips_up', t + .5 * d, t + d, .012, 0, 0, 0); return t + d
def b_pose(s, t, pose, frames=10, hold=24, back=14, look=None):
    """A pose of your own: {"chest_pitch": 20, "hips_up": -.1, "head_tilt": 8, "hand_L": "chin", "hand_R": {"fwd": 60, "elbow": 90}, "face:smile": .5}. Or a list of (frames to get there, pose, frames to stay). back=None: it stays."""
    L = pose if isinstance(pose, list) else [(frames, pose, hold)]; [s.known(p) for _, p, _ in L]; e = s.seq(t, L, back, 1, 1); [s.look(t, look)] if look else None; return e

def b_nod(s, t, times=2, big=1):
    """Yes: the first nod is the deepest."""
    q = s.st['tempo'] ** .5; e = s.seq(t, [x for i in range(times) for x in ((4, {'head_pitch': 15 * big * .68 ** i, 'chest_pitch': 2.5 * big * .68 ** i}, 0), (4.5, {'head_pitch': -2.5 * big * .68 ** i}, 0))], 6, None, q, snap=.1, over=0, antic=0); return e
def b_shake(s, t, times=2, big=1):
    """No: smaller from turn to turn, and it ends in the middle."""
    q = s.st['tempo'] ** .5; g = s.rng.choice((-1, 1)); b_blinks(s, t); return s.seq(t, [(4, {'head_turn': 13 * g * big, 'head_pitch': 3}, 0)] + [(5.5, {'head_turn': -g * (-1) ** i * 17 * big * .74 ** i, 'head_pitch': 3, 'chest_turn': -g * (-1) ** i * 2.5}, 0) for i in range(times * 2 - 1)], 6, None, q, snap=0, over=0, antic=0)
def b_shrug(s, t, frames=12, big=1):
    """No idea: shoulders to the ears, palms out, head to one side, then everything falls."""
    g = s.rng.choice((-1, 1)); a = dict(fwd=14, out=26, twist=-38, elbow=88, palm=-92, wrist=-26, curl=.08); b = dict(a, elbow=76, out=33, fwd=22); q = s.st['tempo'] * s.k; b_face(s, t + 1 * s.k, dict(brow_up=.95, frown=.55, mouth_narrow=.2), frames=frames + 4); s.hand('L', t + s.k, t + 9 * q, a if g > 0 else b); s.hand('R', t + 2.4 * q, t + 10.4 * q, b if g > 0 else a)
    e = s.seq(t, [(4, {'shoulders': -5, 'chest_pitch': 6, 'head_pitch': 6, 'hips_up': -.025, 'squash': -.03}, 0), (6, {'shoulders': 25 * big, 'chest_pitch': -5, 'chest_tilt': -4 * g, 'hips_side': -.03 * g, 'head_tilt': 15 * g, 'head_pitch': -5, 'hips_up': .008, 'squash': -.03}, frames)], 10, 1, snap=.45, over=.06); s.go('shoulders', e + 1 * s.k, e + 8 * q, -7, .3, 0, 0); s.go('shoulders', e + 8 * q, e + 20 * q, 7, 0, 0, 0); s.hand('L', e + 1 * s.k, e + 12 * q, None); s.hand('R', e, e + 11 * q, None); return e
def b_bow(s, t, deep=40, frames=10):
    """Bows, the head last on the way down and last on the way up."""
    return s.seq(t, [(16, {'chest_pitch': deep, 'hips_pitch': deep * .55, 'head_pitch': deep * 1.25}, frames)], 20, 1, snap=.1, over=.02)
def b_think(s, t, frames=48, hand=None):
    """Hand to the chin, weight on one leg, the eyes search up at the side; then it has it, or not."""
    a = _side(s, hand); o = 'R' if a == 'L' else 'L'; g = 1 if a == 'L' else -1; k = s.k; q = s.st['tempo'] * k; s.look(t, 'up_left' if g < 0 else 'up_right', 'slow', .4); s.hand(a, t + 3 * q, t + 15 * q, 'chin', over=0); s.hand(o, t + 1 * q, t + 13 * q, dict(fwd=36, out=7, twist=64, elbow=98, palm=30, curl=.4)); b_face(s, t + 4 * q, 'think', frames=frames)
    m = .5 * frames / s.st['tempo']; e = s.seq(t, [(14, {'head_tilt': 10 * g, 'chest_tilt': -4 * g, 'chest_pitch': 3, 'head_pitch': -4, 'hips_side': .02 * g}, m), (11, {'head_tilt': -6 * g, 'chest_tilt': 2 * g, 'chest_pitch': 6, 'head_pitch': 4, 'hips_side': -.01 * g}, max(2, m - 11))], 14, 1); s.more['curl_' + a].append(lambda T: .16 * np.sin(2 * math.pi * np.clip((T - t - 17 * q) / (8 * k), 0, max(1, round(frames / 20)))) ** 2); s.look(t + .55 * frames * k + 10 * q, 'down_left' if g < 0 else 'down_right', 'eyes'); s.hand(a, e, e + 13 * q, None); s.hand(o, e + 2 * k, e + 14 * q, None); s.look(e, 'ahead'); return e

def b_take(s, t, at=None, big=1, frames=14):
    """Sees something and cannot believe it. 4 frames of nothing, down with the eyes shut, up with everything open, settle, and hold."""
    k = s.k; q = _clamp(s.st['tempo'], .75, 1.15) * k; leg = s.rig.leg
    if at is not None: s.look(t, at, 'quick'); t += 6 * q
    t += 3 * k; d, u = t + 5 * q, t + 9 * q; H1, H2 = dict(fwd=26, out=16, elbow=76, curl=.8, wrist=16), dict(fwd=8, out=52, elbow=96, twist=-24, curl=.02, wrist=-34); b_face(s, t, dict(blink=.95, brow_down=.65, squint=.6, mouth_narrow=.45), amount=min(1, big), frames=1.2, ramp=3.5); b_face(s, d + .5 * k, dict(brow_up=1, OH=.5, AA=.5, lid_wide=.9), amount=min(1, big), frames=frames + 8, ramp=3); s.quiet.append((t, u + frames * k))
    for i, a in enumerate(SIDES): s.hand(a, t + i * k, d, H1, antic=0, over=0); s.hand(a, d, u + (1 + 1.4 * i) * k, H2 if not i else dict(H2, out=44, elbow=84), snap=.5, antic=0, over=.05)
    e = s.seq(t, [(5, {'hips_up': -.17 * big, 'chest_pitch': 24 * big, 'head_pitch': 22 * big, 'shoulders': 13 * big, 'hips_fwd': .04, 'hips_pitch': 8 * big, 'squash': -.15 * big}, 0), (4, {'hips_up': .05 * big, 'chest_pitch': -20 * big, 'head_pitch': -13 * big, 'shoulders': 12 * big, 'hips_fwd': -.07 * big, 'squash': .15 * big}, 2), (8, {'hips_up': -.02 * big, 'chest_pitch': -12 * big, 'head_pitch': 2 * big, 'shoulders': 9 * big, 'hips_fwd': -.06 * big, 'squash': .02 * big}, frames)], 14, 1, q / k, snap=.45, over=.12, antic=0)
    if big > .6 and not s.sat and s.rig.legs and not s.rig.four:       # the heels leave the ground, then one foot has to catch it
        _roll(s, lambda T: 30 * min(1.3, big) * _ease((T - d) / (3 * k)) * _ease((u + 2.6 * k - T) / (3 * k))); one = 'foot.' + ('R' if sum(r[2] for r in s.ramps['lean']) > 0 else 'L'); f = s.foot(one, s.x, s.y, s.yaw, fwd=-.24 * leg * big, width=1.25 * s.st['width'], out=s.st['toes_out'] + 10); s.step(one, u + 3 * k, u + 9 * k, f['x'], f['y'], f['yaw'], heel=-20, push=20, lift=.06)
    s.hand('L', e, e + 14 * q, None); s.hand('R', e + 1.5 * k, e + 15 * q, None); b_blinks(s, u + (frames + 5) * k, 2); s.note('take', u); s.marks |= {round(d), round(u)}; return e
def b_double_take(s, t, at, big=1, frames=14, away=None):
    """Looks, sees nothing special, looks away pleased, then it arrives in the brain."""
    k = s.k; q = _clamp(s.st['tempo'], .8, 1.2) * k; away = away or ('left' if _wrap(s.bearing(at) - s.yaw) < 0 else 'right'); s.look(t, at); s.look(t + 17 * q, away, '', .8); b_face(s, t + 16 * q, dict(smile=.4), frames=6); s.quiet.append((t + 27 * q, t + 34 * q)); return b_take(s, t + 32 * q, at, big, frames)
def b_fright(s, t, at=None, big=1, frames=20, back=.30):
    """Jumps back from something: the body goes away from it, the eyes stay on it, the hands come between."""
    k = s.k; q = _clamp(s.st['tempo'], .7, 1) * k; leg = s.rig.leg; at is not None and s.look(t, at, 'quick'); t += 2 * k; x, y = s.place(-back * leg); s.move(t + 1.5 * k)
    for i, a in enumerate(SIDES): f = s.foot('foot.' + a, x, y, s.yaw, width=1.5, fwd=(-.10 if i else .10) * leg); s.step('foot.' + a, t + (2 + i * .8) * k, t + (8 + i * 1.6) * k, f['x'], f['y'], f['yaw'], heel=-24, push=20, lift=.10 * big + .02, soft=.6)
    s.move(t + 9 * k, x, y); a_ = dict(fwd=46, out=24, twist=4, elbow=96, palm=-20, wrist=-58, curl=.05); s.hand('L', t + 1 * k, t + 6.5 * k, a_, snap=.7, antic=0, over=.08); s.hand('R', t + 2 * k, t + 8 * k, dict(a_, fwd=36, elbow=108, out=18), snap=.7, antic=0, over=.08); b_face(s, t, 'scared', frames=frames, ramp=3); b_face(s, t, dict(AA=.7), frames=5, ramp=3); s.quiet.append((t, t + (8 + frames) * k)); shake = lambda T: np.clip((T - t - 9 * k) / (4 * k), 0, 1) * np.clip((t + (12 + frames) * k - T) / (10 * k), 0, 1); s.more['chest_tilt'].append(lambda T: .5 * big * shake(T) * np.sin(T / k * 2.5)); s.more['shoulders'].append(lambda T: 1.0 * big * shake(T) * np.sin(T / k * 2.1 + 1))
    s.contacts.append((t + 9 * k, 9 * k)); e = s.seq(t, [(3, {'hips_up': -.03 * big, 'shoulders': 10, 'chest_pitch': -6 * big, 'head_pitch': 4}, 0), (4, {'hips_up': .02 * big, 'chest_pitch': -16 * big, 'hips_fwd': -.05, 'head_pitch': 9 * big, 'shoulders': 19 * big}, 1), (7, {'hips_up': -.10 * big, 'chest_pitch': 8 * big, 'hips_fwd': -.08, 'head_pitch': 4 * big, 'shoulders': 15 * big, 'chest_turn': 14}, frames)], 18, 1, 1, snap=.5, over=.08, antic=0); s.hand('L', e, e + 16 * q, None); s.hand('R', e + 2 * k, e + 18 * q, None); s.note('gasp', t + 2 * k); return e
def b_laugh(s, t, big=1, rounds=2):
    """Laughs: head and chest back with the mouth open, bursts that shake the shoulders at 5 a second and lose strength, a breath, then it folds over a knee, and again. The face stays where one can see it."""
    k = s.k; n = 30 * rounds; b_face(s, t, dict(smile=1, squint=.7, brow_up=.5), frames=n + 12, ramp=6, amount=min(1, .6 + .4 * big)); b_face(s, t + 5 * k, dict(AA=.42 * min(1, big)), frames=n - 8, ramp=4); [b_face(s, t + (10 + 30 * i) * k, dict(blink=.75), frames=9, ramp=4) for i in range(rounds)]; t0 = t + 7 * k; s.quiet.append((t, t + (n + 8) * k)); g = s.rng.choice((-1, 1)); a, b = ('L', 'R') if g > 0 else ('R', 'L')
    s.seq(t, [x for r in range(rounds) for x in ((7, {'chest_pitch': -19 * big, 'head_pitch': -20 * big, 'hips_pitch': -7 * big, 'hips_up': -.02 * big, 'hips_fwd': .08 * big, 'head_tilt': 7 * g, 'squash': .04 * big} if r % 2 == 0 else {'chest_pitch': 34 * big, 'head_pitch': 3 * big, 'hips_pitch': 15 * big, 'hips_up': -.13 * big, 'hips_fwd': -.07 * big, 'head_tilt': -9 * g, 'chest_turn': 9 * g, 'squash': -.05 * big}, 15), (8, {'chest_pitch': 3 * big, 'head_pitch': -5 * big, 'shoulders': 7, 'hips_up': -.02 * big}, 0))], 16, 1, 1, snap=.15, over=.03, antic=.05)
    def beat(T, amp=1., late=0):
        out = np.zeros(len(T))
        for r in range(rounds): u = (T - t0 - r * 30 * k - late * k) / (4.7 * k); out += np.where((u >= 0) & (u < 4), 1.15 * np.sin(math.pi * u) ** 2 * np.exp(-.18 * u), 0)
        return amp * big * out
    s.more['chest_pitch'].append(lambda T: beat(T, 5)); s.more['shoulders'].append(lambda T: beat(T, 9, .6)); s.more['head_pitch'].append(lambda T: beat(T, -6, 1.4)); s.more['hips_up'].append(lambda T: beat(T, -.013)); s.more['face:AA'].append(lambda T: beat(T, .5)); s.ramps['face:AA'] += []
    if big > .7:
        s.hand(a, t + 3 * k, t + 15 * k, 'belly', over=0); s.hand(b, t + 2 * k, t + 14 * k, dict(fwd=-6, out=40, twist=-20, elbow=62, palm=-60, wrist=-10, curl=.12)); e = t + (n + 6) * k
        for r in range(1, rounds): s.hand(b, t + 30 * r * k, t + (30 * r + 11) * k, 'knee' if r % 2 else dict(fwd=-6, out=40, twist=-20, elbow=62, palm=-60, curl=.12), over=0); r % 2 and s.hand(b, t + (30 * r + 18) * k, t + (30 * r + 32) * k, dict(fwd=-2, out=26, twist=-10, elbow=48, palm=-30, curl=.2), over=0)
        [s.hand(x, e + i * 2 * k, e + 15 * k, None) for i, x in enumerate((b, a))]
    s.note('laugh', t0, frames=round(n * k)); return t + (n + 2) * k
def b_sigh(s, t, deep=1):
    """Breathes in until the shoulders stand, holds for a moment, and lets everything go: the head last."""
    k = s.k; q = _clamp(s.st['tempo'], .8, 1.3); s.look(t + 2 * k, 'up', 'slow', .3); s.look(t + 20 * q * k, 'down', 'slow'); b_blinks(s, t + 22 * q * k); b_face(s, t, dict(brow_up=.5), frames=16 * q, ramp=10); b_face(s, t + 20 * q * k, dict(OO=.6, cheek_puff=.5, frown=.25), frames=11, ramp=5); s.note('sigh', t + 20 * k)
    return s.seq(t, [(16, {'chest_pitch': -13 * deep, 'shoulders': 17 * deep, 'head_pitch': -8 * deep, 'hips_up': .012, 'hips_fwd': .02, 'squash': .03}, 4), (15, {'chest_pitch': 17 * deep, 'shoulders': -9 * deep, 'shoulders_fwd': 9 * deep, 'head_pitch': 16 * deep, 'hips_pitch': -6 * deep, 'hips_up': -.05 * deep, 'hips_fwd': .05 * deep, 'squash': -.02}, 14)], 26, 1, q, snap=.1, antic=0, over=.03)
def b_cry(s, t, frames=80, big=1):
    """The face goes first, then the chin, then the shoulders in uneven jerks. Hands to the eyes. Between the sobs it fights for air."""
    k = s.k; b_face(s, t, dict(frown=.9, brow_up=.75, squint=.7, blink=.35, mouth_wide=.3), frames=frames, ramp=14); s.seq(t, [(20, {'chest_pitch': 15 * big, 'head_pitch': 20 * big, 'shoulders': 6 * big, 'hips_up': -.02}, frames - 16)], 26, 1, 1, snap=0, over=0); s.look(t + 6 * k, 'down', 'slow'); r = random.Random(s.seed + 9); jerks = []; x = t + 20 * k
    while x < t + frames * k: n = r.choice((2, 3, 3, 4)); [jerks.append((x + i * r.uniform(5, 6.5) * k, 1 - .18 * i)) for i in range(n)]; x += (n * 6 + r.uniform(9, 16)) * k; jerks.append((x - 7 * k, -.8))
    def sob(T, amp, late=0): return amp * big * sum((a * np.where(T > j + late, np.exp(-(T - j - late) / (2.6 * k)) * np.clip((T - j - late) / (1.6 * k), 0, 1), 0) for j, a in jerks), np.zeros(len(T)))
    s.more['shoulders'].append(lambda T: sob(T, 11)); s.more['chest_pitch'].append(lambda T: sob(T, 4.5)); s.more['head_pitch'].append(lambda T: sob(T, 5, 1.5 * k)); s.hand('R', t + 14 * k, t + 28 * k, 'eyes', over=0); big > .6 and s.hand('L', t + 18 * k, t + 33 * k, dict(fwd=40, out=9, twist=62, elbow=104, palm=24, wrist=10, curl=.4) if big <= 1 else 'eyes', over=0); e = t + frames * k; [s.hand(a, e + i * 3 * k, e + 20 * k, None) for i, a in enumerate(SIDES)]; [s.note('sob', j) for j, a in jerks if a > .8]; return e
def b_cheer(s, t, times=2):
    """Yes! Fists up beside the head, a jump for each time, and the last landing goes into the knees."""
    k = s.k; q = s.st['tempo'] * k; U = dict(fwd=158, out=50, elbow=26, curl=1, twist=-30); D = dict(fwd=36, out=26, elbow=112, curl=1); b_face(s, t, dict(smile=1, brow_up=.8, AA=.6, squint=.2), frames=16 * times + 8); e = t
    for i in range(times):
        x = e if i else t; n0 = len(s.events); e = b_jump(s, x, height=.24 - .05 * (i % 2), arms=False); land = next(v['frame'] for v in s.events[n0:] if v['do'] == 'land')
        for j, a in enumerate(SIDES): s.hand(a, x + j * k, x + 9 * q, D, antic=0, over=0); s.hand(a, x + (9.5 + j * .7) * q, land - 4 * k, U, snap=.5, antic=0, over=.03)
        e = land + 3 * k if i < times - 1 else e
    [s.hand(a, e + (6 + i) * k, e + (13 + i) * k, dict(fwd=88, out=84, elbow=58, curl=.7), over=0) or s.hand(a, e + (12 + i) * k, e + (22 + i) * k, None) for i, a in enumerate(SIDES)]; return e + 6 * k
def b_wag(s, t, frames=60, big=1):
    """Swings the tail."""
    s.go('wag', t, t + 8 * s.k, big, 0, 0, 0); s.go('wag', t + frames * s.k, t + (frames + 14) * s.k, -big, 0, 0, 0); return t + frames * s.k


# ---------------------------------------------------------------- beats: speech

SHAPE = dict(AA=dict(AA=1), AE=dict(AA=.72, EE=.25), AH=dict(AA=.42, IH=.25), AO=dict(OH=.95, AA=.15), EH=dict(IH=.75, AA=.28), ER=dict(OO=.35, IH=.35), IH=dict(IH=.85), IY=dict(EE=.95), UH=dict(OO=.6, IH=.15), UW=dict(OO=1),
    P=dict(MBP=1), B=dict(MBP=1), M=dict(MBP=1), F=dict(FV=1), V=dict(FV=.95), TH=dict(TH=1), S=dict(SS=.95), SH=dict(SS=.62, OO=.38), L=dict(L=.85), R=dict(OO=.38, IH=.15), W=dict(OO=.95), Y=dict(EE=.55), T=dict(L=.16), K=dict(), H=dict())
TWO = dict(AY=('AA', 'IY'), AW=('AA', 'UH'), OW=('AO', 'UW'), OY=('AO', 'IY'), EY=('EH', 'IY')); VOWELS = set('AA AE AH AO EH ER IH IY UH UW'.split()) | set(TWO)
LONG = dict(P=80, B=75, M=75, F=95, V=65, TH=75, S=100, SH=100, L=65, R=65, W=65, Y=55, T=60, K=70, H=50); LONG.update({v: 105 for v in VOWELS}); LONG.update({v: 165 for v in TWO}, IH=80, AH=75, UH=85)
ODD = {}       # words that English does not write as it says them
for w_ in """a:AH an:AE,T and:AE,T,T the:TH,AH to:T,UW too:T,UW two:T,UW do:T,UW who:H,UW you:Y,UW your:Y,AO,R youre:Y,AO,R of:AH,V one:W,AH,T once:W,AH,T,S was:W,AH,S were:W,ER are:AA,R i:AY im:AY,M ill:AY,L id:AY,T ive:AY,V he:H,IY she:SH,IY we:W,IY me:M,IY be:B,IY been:B,IH,T has:H,AE,S have:H,AE,V had:H,AE,T
is:IH,S his:H,IH,S as:AE,S says:S,EH,S said:S,EH,T some:S,AH,M come:K,AH,M done:T,AH,T none:T,AH,T gone:K,AO,T love:L,AH,V give:K,IH,V live:L,IH,V move:M,UW,V what:W,AH,T there:TH,EH,R their:TH,EH,R theyre:TH,EH,R they:TH,EY where:W,EH,R here:H,IY,R hear:H,IY,R very:V,EH,R,IY every:EH,V,R,IY any:EH,T,IY many:M,EH,T,IY
anybody:EH,T,IY,B,AA,T,IY somebody:S,AH,M,B,AA,T,IY nobody:T,OW,B,AA,T,IY everybody:EH,V,R,IY,B,AA,T,IY could:K,UH,T would:W,UH,T should:SH,UH,T put:P,UH,T push:P,UH,SH pull:P,UH,L full:F,UH,L good:K,UH,T look:L,UH,K book:B,UH,K friend:F,R,EH,T,T heart:H,AA,R,T eye:AY eyes:AY,S people:P,IY,P,L little:L,IH,T,L water:W,AO,T,ER
because:B,IH,K,AO,S does:T,AH,S dont:T,OW,T wont:W,OW,T cant:K,AE,T know:T,OW no:T,OW go:K,OW so:S,OW oh:OW hello:H,AH,L,OW hey:H,EY yes:Y,EH,S yeah:Y,AE ok:OW,K,EY okay:OW,K,EY again:AH,K,EH,T away:AH,W,EY today:T,AH,T,EY nothing:T,AH,TH,IH,T something:S,AH,M,TH,IH,T other:AH,TH,ER mother:M,AH,TH,ER brother:B,R,AH,TH,ER father:F,AA,TH,ER wait:W,EY,T
world:W,ER,L,T word:W,ER,T work:W,ER,K sorry:S,AA,R,IY sure:SH,UH,R sugar:SH,UH,K,ER school:S,K,UW,L blood:B,L,AH,T door:T,AO,R four:F,AO,R more:M,AO,R before:B,IH,F,AO,R beautiful:B,Y,UW,T,IH,F,L busy:B,IH,S,IY pretty:P,R,IH,T,IY minute:M,IH,T,IH,T money:M,AH,T,IY month:M,AH,TH only:OW,T,L,IY open:OW,P,EH,T over:OW,V,ER never:T,EH,V,ER ever:EH,V,ER even:IY,V,EH,T
always:AO,L,W,EY,S finally:F,AY,T,L,IY find:F,AY,T,T kind:K,AY,T,T mind:M,AY,T,T old:OW,L,T cold:K,OW,L,T told:T,OW,L,T light:L,AY,T laugh:L,AE,F enough:IH,T,AH,F through:TH,R,UW thought:TH,AO,T though:TH,OW great:K,R,EY,T break:B,R,EY,K bear:B,EH,R dead:T,EH,T head:H,EH,T ready:R,EH,T,IY robot:R,OW,B,AA,T astrid:AE,S,T,R,IH,T""".split(): ODD[w_.partition(':')[0]] = w_.partition(':')[2].split(',')
SPELL = [(re.compile(a), b.split()) for a, b in (('[ts]ion', 'SH AH T'), ('ture', 'SH ER'), ('ough(?=t)', 'AO'), ('ough', 'OW'), ('augh', 'AO'), ('eigh', 'EY'), ('igh', 'AY'), ('tch|ch', 'SH'), ('sh', 'SH'), ('ph', 'F'), ('th', 'TH'), ('wh', 'W'), ('wr', 'R'), ('kn|gn', 'T'), ('ck', 'K'), ('qu', 'K W'), ('ng(?![aeiou])', 'K'), ('dge?', 'T'), ('x', 'K S'), ('all', 'AO L'), ('ee|ea|ie(?=[flvnc])|ei', 'IY'),
    ('oo(?=k)', 'UH'), ('oo', 'UW'), ('ou|ow(?=[nld])', 'AW'), ('ow|oa', 'OW'), ('oi|oy', 'OY'), ('au|aw', 'AO'), ('ai|ay|ey', 'EY'), ('ew|ue', 'UW'), ('ar', 'AA R'), ('er|ir|ur', 'ER'), ('or', 'AO R'), ('a(?=[^aeiouwxyr]e[sd]?$)', 'EY'), ('i(?=[^aeiouwxy]e[sd]?$)|i(?=nd$|ld$)', 'AY'), ('o(?=[^aeiouwxy]e[sd]?$|ld|st$)', 'OW'), ('u(?=[^aeiouwxy]e[sd]?$)', 'UW'), ('are$', 'EH R'), ('e[ds]?$', '-'), ('y$', 'Y$'),
    ('y(?=[aeiou])', 'Y'), ('a', 'AE'), ('e', 'EH'), ('i|y', 'IH'), ('o', 'AA'), ('u', 'AH'), ('c(?=[eiy])', 'S'), ('[ckqg]', 'K'), ('[tdnj]', 'T'), ('[sz]', 'S'), ('[fv]', 'F'), ('[pbm]', 'P'), ('l', 'L'), ('r', 'R'), ('w', 'W'), ('h', 'H'))]
SMALL = set('a an the to of and or but is are was were be been am i me my you your he she it we they his her our its in on at by for from with as so if than that this there then do does did have has had can could will would should just im its'.split())

def _sounds(word):
    """The sounds of an English word, near enough for a mouth."""
    w = re.sub("[^a-z]", '', word.lower().replace('ä', 'e').replace('ö', 'er').replace('ü', 'u').replace('é', 'e'))
    if w in ODD: return ODD[w]
    if w.endswith('s') and w[:-1] in ODD: return ODD[w[:-1]] + ['S']
    w = re.sub(r'([bcdfgklmnpqrstvz])\1', r'\1', w); out = []; i = 0
    while i < len(w):
        for r, p in SPELL:
            m = r.match(w, i)
            if not m or (r.pattern in ('wr', 'kn|gn') and i): continue
            if p == ['-']: p = [x for x in ([] if any(q in VOWELS for q in out) else ['IY']) + (['T'] if m[0][-1] == 'd' else ['S'] if m[0][-1] == 's' else [])]
            elif p == ['Y$']: p = ['IY' if any(q in VOWELS for q in out) else 'AY']
            out += p; i = m.end(); break
        else: i += 1
    return out or ['AH']

def _script(text):
    """Words with their sounds, weight and the pause after them. *word* and CAPITALS carry the sentence."""
    W = []
    for m in re.finditer(r"([*_]?)([\w'’äöüé]+)[*_]?([^\w*_'’]*)", text):
        w = m[2]; tail = m[3]; p = _sounds(w); low = re.sub("[^a-z]", '', w.lower()); n = sum(x in VOWELS for x in p); W.append(dict(word=w, sounds=p, strong=bool(m[1]) or (len(w) > 1 and w.isupper()), small=low in SMALL, pause=700 if '...' in tail or '…' in tail else 480 if re.search('[.!?]', tail) else 340 if re.search('[–—:;]|--', tail) else 230 if ',' in tail else 0, ask='?' in tail, loud='!' in tail))
    if not W: raise ValueError('say has no words in its text')
    a = 0
    for i, w in enumerate(W):       # each phrase has one word that carries it: the marked one, or the last with a meaning
        if w['pause'] or i == len(W) - 1:
            P = W[a:i + 1]
            if not any(x['strong'] for x in P): next((x for x in reversed(P) if not x['small']), P[-1])['strong'] = True
            for x in P: x['phrase'] = a
            a = i + 1
    return W

def _speak(W, rate):
    """Times in milliseconds for each sound, as a calm speaker would say it: strong vowels long, small words short, the end of a phrase slow."""
    t = 0; out = []
    for i, w in enumerate(W):
        n = 0; w['t0'] = t
        for j, p in enumerate(w['sounds']):
            v = p in VOWELS; first = v and n == 0; n += v; q = (1.35 if w['strong'] and first else .72 if w['small'] else 1 if first else .85) if v else (.9 if w['small'] else 1); q *= 1.4 if v and w['pause'] and not any(x in VOWELS for x in w['sounds'][j + 1:]) else 1; d = LONG.get(p, 70) * q / rate; out.append([p, t, t + d, w, first]); t += d
        w['t1'] = t; t += w['pause'] / rate
    return out

def _hear(path, W, seconds=None):
    """Finds the sounds of the words in a recording: a vowel is loud and more or less open, s is bright hiss, p b t k a gap with a click, m and l loud with a closed mouth. Cuts are cheap where the sound changes. Times in milliseconds, and the loudness."""
    import aud
    if not os.path.exists(os.path.expanduser(path)): raise ValueError(f'There is no sound file {path}')
    snd = aud.Sound(os.path.expanduser(path)); a = np.asarray(snd.data()); hz = int(snd.specs[0]); a = a.mean(1) if a.ndim > 1 else a; hop = int(hz * .01); n = len(a) // hop - 2
    if n < 10: raise ValueError(f'{path} is empty or no sound')
    win = np.hanning(hop * 3); X = np.abs(np.fft.rfft(np.stack([a[i * hop:i * hop + hop * 3] * win for i in range(n - 1)]), axis=1)) ** 2; f = np.fft.rfftfreq(hop * 3, 1 / hz); E = X.sum(1); N = len(E); band = lambda lo, hi: X[:, (f >= lo) & (f < hi)].sum(1)
    hiss = band(3000, 1e5) / (E + 1e-12); db = 10 * np.log10(E + 1e-12); top = np.percentile(db, 95); floor = max(np.percentile(db, 3) + 6, top - 36); e = np.clip((db - floor) / max(6, top - floor), 0, 1); hiss = hiss * (e > .1)
    wide = np.max([np.roll(np.pad(db, 12, mode='edge'), j)[12:-12] for j in range(-12, 13, 2)], axis=0); dip = np.clip((wide - db) / 14, 0, 1.5)       # how much quieter than round about
    m = (f > 200) & (f < 1100); opn = np.clip(((X[:, m] * f[m]).sum(1) / (X[:, m].sum(1) + 1e-12) - 330) / 330, 0, 1); lows = band(0, 420) / (E + 1e-12)
    L = np.log10(np.stack([band(*b) for b in ((0, 300), (300, 600), (600, 1000), (1000, 1800), (1800, 3000), (3000, 5000), (5000, 1e5))], 1) + 1e-7 * E.max()); d = np.abs(np.roll(L, -1, 0) - np.roll(L, 2, 0)).sum(1); d[:2] = d[-2:] = 0; flux = np.zeros(N + 1); flux[:N] = np.clip(d / max(1e-6, np.percentile(d, 92)), 0, 1.2)
    P = lambda x, at, tol: -np.minimum(((x - at) / tol) ** 2, 6); kind = {}
    for v in VOWELS: kind[v] = .9 + P(np.minimum(e, .95), .95, .30) + P(hiss, 0, .30) + .5 * P(opn, dict(AA=.95, AE=.9, AH=.8, AO=.7, EH=.75, ER=.45, IH=.4, IY=.1, UH=.35, UW=.1, AY=.7, AW=.75, OW=.55, OY=.5, EY=.45).get(v, .5), .45) + .6 * P(dip, 0, .5)
    for c in ('S', 'SH'): kind[c] = 1.0 + 1.3 * P(np.minimum(hiss, .8), .8, .35) + P(np.minimum(e, .4), .4, .3)
    for c in ('F', 'TH', 'H', 'V'): kind[c] = .55 + .5 * P(e, .55, .35) + .5 * P(hiss, .3 if c != 'V' else .05, .45) + .5 * P(np.minimum(dip, .7), .7, .5)
    for c in ('P', 'B', 'K', 'T'): kind[c] = .75 + .8 * P(np.minimum(dip, .9), .9, .45) + .3 * P(e, .45, .40) - .25 * (e < .04)
    for c in ('M', 'L', 'R', 'W', 'Y'): kind[c] = .75 + .7 * P(np.minimum(e, .85), .85, .3) + P(hiss, 0, .3) + .5 * P(opn, .15, .4) + (.25 * lows if c == 'M' else 0)
    kind['_'] = 1.0 + 1.4 * P(e, 0, .16)
    still = np.convolve(np.convolve(e < .06, np.ones(12), 'full')[:N + 11] > 11.5, np.ones(12), 'full')[11:N + 11] > 0        # a silence of more than 0.12 s is a pause and nothing else
    for c in kind: kind[c] = np.where(still, 1.0 if c == '_' else -3.0, kind[c])
    tok = [('_', 0, None, False)]
    for w in W:
        n = 0
        for p in w['sounds']: tok.append((p, LONG.get(p, 70) / 10 * ((1.3 if w['strong'] else .75 if w['small'] else 1) if p in VOWELS else .8), w, p in VOWELS and n == 0)); n += p in VOWELS
        tok.append(('_', w['pause'] / 10, w, False))
    speed = _clamp((e > .3).sum() / max(1, sum(t[1] for t in tok if t[0] != '_')), .6, 1.8); best = np.full(N + 1, -1e9); best[0] = 0; back = []
    for p, d0, w, _ in tok:
        c = np.concatenate([[0], np.cumsum(kind[p])]); new = np.full(N + 1, -1e9); src = np.zeros(N + 1, int); lo, hi = (0, min(N, 500)) if p == '_' else (2, int(45 * max(1, speed))); d1 = max(2.5, d0 * speed)
        for d in range(lo, hi + 1):
            pen = (0 if d0 or not d else -.9 - 12 * min(1, d / 15)) - (6 if d0 and not d else 0) if p == '_' else -3 * math.log(d / d1) ** 2
            v = best[:N + 1 - d] + c[d:] - c[:N + 1 - d] + pen + (2 * flux[d:] if d else 0); m = v > new[d:]; new[d:][m] = v[m]; src[d:][m] = np.arange(N + 1 - d)[m]
        back.append(src); best = new
    t = N; cuts = []
    for src in reversed(back): cuts.append((src[t], t)); t = src[t]
    out = []
    for (p, _, w, first), (x, y) in zip(tok, reversed(cuts)):
        if p == '_': continue
        w.setdefault('t0', x * 10); w['t1'] = y * 10; out.append([p, x * 10., y * 10., w, first])
    return out, np.interp(np.arange(N * 10) / 10, np.arange(N), e), N * 10

def _mouth(S, k, t, energy, loud=None):
    """Shapes of the mouth for every half frame. Lips shut fully for m b p, f and v bite, round sounds begin early and stay late, t d n k leave the lips to their neighbours."""
    fr = 24 / 1000 * k; end = S[-1][2] * fr; G = np.arange(-5 * k, end + 7 * k, .5); out = defaultdict(lambda: np.zeros(len(G))); shut = np.zeros(len(G))
    def bump(a, b, r0, r1): return _ease((G - (a - r0)) / r0) * (1 - _ease((G - b) / r1))
    for p, a, b, w, first in S:
        a, b = a * fr - .6 * k, b * fr - .6 * k; d = b - a; much = (1 if first and w['strong'] else .82 if first and not w['small'] else .55) if p in VOWELS else .95
        if loud is not None and p in VOWELS: i, j = int(S[0][1] if False else a / fr), int(b / fr); part = loud[max(0, i):max(i + 1, j)]; much *= .55 + .55 * float(part.max() if len(part) else .7)
        much *= .55 + .45 * energy if p in VOWELS else 1
        for n, q in enumerate(TWO.get(p, (p,))):
            x, y = (a, b) if p not in TWO else (a, a + .5 * d) if n == 0 else (a + .55 * d, b)
            if p in ('P', 'B', 'M'): c = .5 * (x + y); h = max(.42 * d, .55 * k); np.maximum(shut, bump(c - h, c + h, 1.6 * k, 1.5 * k), out=shut); continue
            for s_, v in SHAPE[q].items():
                rnd = s_ == 'OO'; r = (3.6 if rnd else 2.4) * k; v = v * (much if q in VOWELS or p in TWO else 1) * (.75 if n else 1); np.maximum(out[s_], v * bump(x, x + .75 * (y - x), r, r), out=out[s_])
    lip = out.get('FV', np.zeros(len(G))); tot = sum((v for s_, v in out.items() if s_ != 'FV'), np.zeros(len(G)))
    for s_ in list(out):
        if s_ != 'FV': out[s_] = out[s_] / np.maximum(tot, 1) * (1 - .92 * lip)
        out[s_] = out[s_] * (1 - shut)
    out['MBP'] = shut; return {s_: (t + G, v) for s_, v in out.items() if v.max() > .02}

def b_say(s, t, text, sound=None, at=None, rate=1, energy=None, gestures=1, words=None, hear=True):
    """Says a line, with mouth, brows, head, breath, eyes and hands. Mark the word that matters: "I *told* you". With sound= (wav, mp3, ogg) the mouth follows the recording, which begins at this frame; hear: puts it on the timeline too. Without, it takes the time a voice would. words: [("told", from, to in seconds)] if some program knows them. at: whom it talks to. gestures: 0 to 1.5. Punctuation makes the pauses."""
    k = s.k; W = _script(text); st = s.st; energy = energy if energy is not None else _clamp(.35 + .5 * st['big'], .5, 1.1); loud = None; rate = rate / _clamp(st['tempo'], .8, 1.35) ** .6
    if words:
        S = []
        for w, (_, a, b) in zip(W, words): one = _speak([dict(w, pause=0)], 1); q = (b - a) * 1000 / one[-1][2]; w['t0'], w['t1'] = a * 1000, b * 1000; S += [[p, a * 1000 + x * q, a * 1000 + y * q, w, f] for p, x, y, _, f in one]
    elif sound: S, loud, _ = _hear(sound, W)
    else: S = _speak(W, rate)
    fr = lambda ms: t + ms * .024 * k; end = fr(S[-1][2]); s.mouth.append((fr(S[0][1]), end, _mouth(S, k, t, energy, loud))); at is not None and s.look(t - 4 * k, at); r = random.Random(s.seed * 17 + len(text)); say = [w for w in W]; g = r.choice((-1, 1))
    if sound and hear:
        se = s.scene.sequence_editor or s.scene.sequence_editor_create(); n = f'{s.arm.name} {round(t)}'; se.strips.new_sound(n, os.path.abspath(os.path.expanduser(sound)), channel=2 + sum(1 for x in se.strips if x.type == 'SOUND') % 20, frame_start=round(t))['astrid_who'] = s.arm.name
    # breath before, blink after a phrase, eyes away while it thinks of a long one
    starts = sorted({w['phrase'] for w in W}); hands = [a for a in SIDES if s.idle(a, t, end)]; heat = 1.6 if st['face'].get('brow_down', 0) > .4 else 1; stands = s.rig.legs and not s.rig.four and not s.sat; much = gestures * st['big'] * (1 if len(W) > 2 else .6); free = not s.rig.four and hands and much > .25; last = None; talking = hands[0] if hands and r.random() < .5 else hands[-1] if hands else None; up = False
    for n, i in enumerate(starts):
        P = [w for w in W if w['phrase'] == i]; a, b = fr(P[0]['t0']), fr(P[-1]['t1']); key = next(w for w in P if w['strong']); vowel = next((x for x in S if x[3] is key and x[4]), None) or next(x for x in S if x[3] is key); hit = fr(vowel[1]); ask, no = P[-1]['ask'], any(w['word'].lower().replace('’', "'") in ('no', 'not', 'never', "don't", 'nothing', "can't", "won't", 'nobody') for w in P)
        if n == 0 or P and W[max(0, i - 1)]['pause'] >= 300: s.go('shoulders', a - 9 * k, a - 1 * k, 3.2, 0, 0, 0); s.go('shoulders', a, b, -3.2, 0, 0, 0); s.go('chest_pitch', a - 9 * k, a - k, -2, 0, 0, 0); s.go('chest_pitch', a, b, 2, 0, 0, 0)
        if n or r.random() < .5: b_blinks(s, a - 3 * k)
        # the head: up a little before, down on the vowel, slowly back. Brows go with the word that matters.
        big = energy * (1.15 if key['word'].isupper() else 1); tilt = g * r.uniform(2, 5) * big; g = -g; s.go('head_tilt', a - 2 * k, a + 9 * k, tilt, 0, 0, .05); s.go('head_tilt', b, b + 14 * k, -tilt, 0, 0, 0); turn = r.uniform(-5, 5) * big; s.go('head_turn', a, a + 10 * k, turn, 0, 0, 0); s.go('head_turn', b, b + 14 * k, -turn, 0, 0, 0)
        s.go('head_pitch', hit - 7 * k, hit - 3 * k, -4 * big, 0, 0, 0); s.go('head_pitch', hit - 3 * k, hit + 1 * k, 12 * big, .2, 0, 0); s.go('head_pitch', hit + 1.5 * k, hit + 11 * k, -8 * big, 0, 0, 0); v = 4 * big * heat; s.go('chest_pitch', hit - 9 * k, hit - 4 * k, -.4 * v, 0, 0, 0); s.go('chest_pitch', hit - 4 * k, hit + 2 * k, 1.4 * v, .2, 0, 0); s.go('chest_pitch', hit + 3 * k, hit + 16 * k, -v, 0, 0, 0)
        if stands:       # the weight goes to the listener with it, and to the other leg from phrase to phrase
            v = .035 * big * heat; s.go('hips_fwd', hit - 10 * k, hit - 4 * k, -.5 * v, 0, 0, 0); s.go('hips_fwd', hit - 4 * k, hit + 3 * k, 1.5 * v, .1, 0, 0); s.go('hips_fwd', b, b + 18 * k, -v, 0, 0, 0)
            if n and much > .3: now = sum(x[2] for x in s.ramps['lean']); s.go('lean', a - 6 * k, a + 14 * k, -math.copysign(.55, now or 1) - now, 0, 0, .04)
        for w in P:       # smaller nods on the other words with a meaning
            if w is not key and not w['small'] and (x := next((x for x in S if x[3] is w and x[4]), None)) and abs(fr(x[1]) - hit) > 8 * k: h = fr(x[1]); s.go('head_pitch', h - 3 * k, h + k, 4 * big, 0, 0, 0); s.go('head_pitch', h + k, h + 8 * k, -4 * big, 0, 0, 0)
        brow = dict(brow_up=.6 * big) if not st['face'].get('brow_down', 0) > .4 and not key['loud'] else dict(brow_down=.55 * big, squint=.25); stay = (b - hit) / k + 4 if ask else 8; b_face(s, hit - 4 * k, brow, frames=stay, ramp=3.5)
        if ask: s.go('head_pitch', b - 6 * k, b + 2 * k, -5 * big, 0, 0, 0); s.go('head_pitch', b + 12 * k, b + 26 * k, 5 * big, 0, 0, 0); s.go('hips_fwd', a, b, .02, 0, 0, 0); s.go('hips_fwd', b + 14 * k, b + 30 * k, -.02, 0, 0, 0)
        elif not ask: s.go('head_pitch', b - 4 * k, b + 3 * k, 2.5 * big, 0, 0, 0); s.go('head_pitch', b + 6 * k, b + 18 * k, -2.5 * big, 0, 0, 0)
        if no: b_shake(s, max(a, hit - 5 * k), 1, .55 * big)
        if n and (b - a) > 30 * k and r.random() < .7: s.look(a - 5 * k, r.choice(('up_left', 'up_right', 'aside_left', 'aside_right')), 'eyes'); s.look(a + r.uniform(9, 15) * k, at if at is not None else 'ahead', 'eyes')
        # one hand talks: ready, down with the vowel, waits, and the other one joins only when it matters
        if free:
            me = any(w['word'].lower() in ('i', 'me', 'my', "i'm", "i've") for w in P); c = talking; s_ = 1 if c == 'L' else -1; ready = dict(fwd=24, out=13, twist=20, elbow=84 + 14 * much, palm=8, wrist=-10, curl=.35); stroke = r.choice((dict(fwd=34, out=17, twist=-2, elbow=62, palm=-62, wrist=-12, curl=.15), dict(fwd=40, out=9, twist=14, elbow=52, palm=0, wrist=-20, curl=.2), dict(fwd=22, out=26, twist=-26, elbow=70, palm=-74, wrist=-16, curl=.12)))
            if last == (stroke['fwd'],): stroke = dict(stroke, out=stroke['out'] + 8, elbow=stroke['elbow'] - 14)
            last = (stroke['fwd'],); f0 = max(a - 4 * k, hit - 15 * k); s.hand(c, f0, max(f0 + 6 * k, hit - 4 * k), 'chest' if me and not ask and n % 2 == 0 and much > .5 else ready, antic=0, over=0)
            if not (me and not ask and n % 2 == 0 and much > .5): s.hand(c, hit - 4.5 * k, hit + .5 * k, stroke, snap=.35, antic=.10, over=.10)
            s.go('shoulder_' + c, hit - 5 * k, hit, 2.5, 0, 0, 0); s.go('shoulder_' + c, hit + 2 * k, hit + 14 * k, -2.5, 0, 0, 0); s.go('chest_turn', a, hit, -s_ * 4 * much, 0, 0, 0); s.go('chest_turn', b, b + 16 * k, s_ * 4 * much, 0, 0, 0); up = True
            if (key['word'].isupper() or energy * much > 1) and len(hands) > 1 and n == len(starts) - 1: o = 'R' if c == 'L' else 'L'; s.hand(o, hit - 9 * k, hit - 2.5 * k, dict(ready, elbow=78, out=18), antic=0, over=0); s.hand(o, hit - 2.5 * k, hit + 3 * k, dict(stroke, out=stroke['out'] + 6, elbow=stroke['elbow'] + 12), snap=.3, antic=0, over=.08); s.hand(o, end + 4 * k, end + 18 * k, None)
            if n < len(starts) - 1 and r.random() < .35 and len(hands) > 1: s.hand(c, b, b + 14 * k, None); talking = 'R' if c == 'L' else 'L'; up = False
    if up: s.hand(talking, end + 7 * k, end + 22 * k, None)
    s.marks |= {round(fr(x[1])) for x in S if x[4] and x[3]['strong']}; s.note('say', t, text=text, until=round(end, 1), words=[(w['word'], round(fr(w['t0']), 1), round(fr(w['t1']), 1)) for w in W], **({'sound': sound} if sound else {})); return end


# ---------------------------------------------------------------- beats: four legs

GAIT = dict(       # when each foot comes down in the round (hind left, fore left, hind right, fore right), share on the ground, length of a round in legs, frames of a round for a leg of .5 m
    walk=((0, .25, .5, .75), .64, 1.55, 25, dict(lift=.10, bob=.012)), trot=((0, .52, .5, .02), .43, 2.15, 14.5, dict(lift=.19, bob=.034)), gallop=((0, .52, .10, .40), .30, 3.9, 11.5, dict(lift=.30, bob=.055)), sneak=((0, .25, .5, .75), .76, 1.15, 40, dict(lift=.17, bob=.010)))

def _trot(s, t, to, path, stop, face, gait, pace, step, frames):
    rig = s.rig; k = s.k; leg = rig.leg
    if gait not in GAIT: raise ValueError(f'No gait "{gait}". There are: {", ".join(GAIT)}')
    phase, duty, far, C, own = GAIT[gait]; order = ('foot.L', 'hand.L', 'foot.R', 'hand.R'); st0 = s.st; mood = _clamp(st0['pace'] / NEUTRAL['pace'], .72, 1.45); C = (pace * 2 if pace else C * mood ** .8 * _clamp(math.sqrt(leg * s.size / .5), .6, 1.4)) * k; far = (step or far * _clamp(st0['step'] / NEUTRAL['step'], .62, 1.15)) * leg
    pts = [s.point(p) for p in list(path or []) + ([to] if to is not None else [])]; spin = not pts
    if spin: d = _wrap(s.bearing(face) - s.yaw); S = 0; n = max(1, abs(d) / 62); Q = None
    else:
        o = bpy.data.objects.get(to) if isinstance(to, str) else to if isinstance(to, bpy.types.Object) else None; near = stop / s.size if stop is not None else 0 if o is None else .55 * rig.H + (max(o.dimensions.x, o.dimensions.y) / 2 / s.size if o.type != 'ARMATURE' else .2 * rig.H); P = [(s.x, s.y)] + [(p.x, p.y) for p in pts]; a, b = np.array(P[-2]), np.array(P[-1]); d = np.linalg.norm(b - a); P[-1] = tuple(a + (b - a) * max(0, d - near) / max(d, 1e-9))
        if math.dist(P[0], P[1]) < .05 * leg: return t
        way = math.degrees(math.atan2(P[1][0] - P[0][0], -(P[1][1] - P[0][1]))); off = _wrap(way - s.yaw)
        if abs(off) > 75: t = _trot(s, t, None, None, None, _wrap(s.yaw + off * .8) + math.degrees(s.world.to_euler().z), 'walk', None, None, None)
        Q, along = _route(s, P, s.yaw); S = along[-1]; n = max(1, S / far + .7)
    n = max(1, round(n)); C = (frames - 6 * k) / n if frames else C; T0 = t + 5 * k; T1 = T0 + n * C; soft = min(.45, .9 / n); y0 = s.yaw; x0, y_ = s.x, s.y
    def went(T): u = _clamp((T - T0) / (T1 - T0), 0, 1); v = 1 / (1 - soft); return v * (u * u / (2 * soft) if u < soft else u - soft / 2 if u < 1 - soft else 1 - soft - (1 - u) ** 2 / (2 * soft))
    def body(T):
        q = went(T)
        if spin: return x0, y_, y0 + d * q
        z = q * S; at = lambda z: (float(np.interp(z, along, Q[:, 0])), float(np.interp(z, along, Q[:, 1]))); a, b = at(max(0, z - .25 * leg)), at(min(S, z + .25 * leg)); return *at(z), y0 + _wrap(math.degrees(math.atan2(b[0] - a[0], -(b[1] - a[1]))) - y0)
    st = {**st0, **own}; st['bob'] *= _clamp(st0['bob'] / NEUTRAL['bob'], .5, 1.8) ** .6; st['lift'] *= _clamp(st0['lift'] / NEUTRAL['lift'], .4, 1.8) ** .5; st['drop'] = .5 if gait == 'gallop' else duty; s.st = st; s.moods.append((t, T0 + .4 * C, st)); s.move(t); T = T0
    while T < T1 + 1: s.move(T, *body(T)); T += 2 * k
    s.move(T1 + k, *body(T1)); beat = C if gait == 'gallop' else C / 2
    for r, f in zip(order, phase):
        if r not in rig.feet: continue
        lastp = None; hind = r[0] == 'f'
        for j in range(n + 1):
            on = T0 + (j + f) * C; up = on - (1 - duty) * C
            if on < T0 + .2 * C or on > T1 + .15 * C: continue
            up = max(up, T0 - .12 * C + (.05 * C if r[-1] == 'R' else 0))       # nobody is dragged over a foot that forgot to leave
            g = s.foot(r, *body(min(on + .5 * duty * C, T1))); lastp = s.step(r, up, on, g['x'], g['y'], g['yaw'], heel=0, push=34 if hind else 26, high=gait in ('trot', 'gallop'))
        g = s.foot(r, *body(T1)); old = s.plants[r][-1]
        if math.dist((g['x'], g['y']), (old['x'], old['y'])) > .02 * leg or abs(_wrap(g['yaw'] - old['yaw'])) > 3: up = max(old['on'] + .35 * C, T1 - .55 * C + f * .5 * C); s.step(r, up, up + .5 * C, g['x'], g['y'], g['yaw'], heel=0, push=14)
    s.contacts += [(T0 + i * beat, beat) for i in range(int(n * C / beat) + 1)]; env = lambda T: np.clip((T - T0) / (.7 * C), 0, 1) * np.clip((T1 + .2 * C - T) / (.7 * C), 0, 1); w = lambda T, f=0., m=1.: np.sin(2 * math.pi * (m * (T - T0) / C + f)); big = _clamp(st0['hip_turn'] / 7, .5, 1.6); add = lambda c, a, f, m=1.: s.more[c].append(lambda T: a * w(T, f, m) * env(T))
    if gait in ('walk', 'sneak'): add('hips_turn', 6 * big, .25); add('hips_tilt', 4.5 * big, .5); add('chest_turn', -7 * big, .22); add('chest_tilt', -3.5 * big, .72); add('head_pitch', 4.2, .05, 2.); add('hips_side', .035 * big, .25)
    elif gait == 'trot': add('hips_turn', 3.5 * big, .3); add('hips_tilt', 3 * big, .55); add('chest_turn', -4 * big, .27); add('head_pitch', 2.2, .1, 2.); add('hips_pitch', 1.0, .4, 2.)
    else: add('hips_pitch', 9, .68); add('chest_pitch', -7, .72); add('head_pitch', -6, .62); add('hips_fwd', .05, .1)
    s.st = st0; s.moods.append((T1 - .5 * C, T1 + 6 * k, st0)); end = max(p[-1]['on'] for p in s.plants.values())
    if face is not None and not spin and abs(_wrap(s.bearing(face) - s.yaw)) > 6: return _trot(s, end + 2 * k, None, None, None, face, 'walk', None, None, None)
    return end + 2 * k


# ---------------------------------------------------------------- beats: recorded movement

BVH_NAMES = dict(hips='^(hip|hips|pelvis|root)$', chest='spine0?[23]$|upperchest|^chest[24]?$|spine_0[23]|spine1$|^spine$|^torso$', head='^head$', shoulder='(shoulder|clavicle|collar)', arm='(uparm|upperarm|upper_arm|shldr|^arm$|arm$(?<!forearm)(?<!lowarm))', fore='(forearm|lowarm|lowerarm|lower_arm|elbow)', hand='(hand|wrist)$', leg='(upleg|upperleg|upper_leg|thigh|hip$)', shin='(shin|calf|lowleg|lowerleg|lower_leg|knee|^leg$|leg$)', foot='(foot|ankle)$', toe='toe')
def _bvh(path):
    """Joints with place and turn for every frame of a .bvh file, turned to our axes, height as in the file."""
    tok = open(os.path.expanduser(path), errors='replace').read(); head, _, motion = tok.partition('MOTION'); J = []; stack = []; words = head.split(); i = 0
    while i < len(words):
        w = words[i]
        if w in ('ROOT', 'JOINT', 'End'): J.append(dict(name=words[i + 1] if w != 'End' else '', up=stack[-1] if stack else -1, ch=[], off=None)); i += 2; continue
        if w == '{': stack.append(len(J) - 1)
        elif w == '}': stack.pop()
        elif w == 'OFFSET': J[stack[-1]]['off'] = np.array([float(x) for x in words[i + 1:i + 4]]); i += 3
        elif w == 'CHANNELS': n = int(words[i + 1]); J[stack[-1]]['ch'] = words[i + 2:i + 2 + n]; i += 1 + n
        i += 1
    lines = [l for l in motion.strip().splitlines() if l.strip()]; dt = float(lines[1].split(':')[1]); D = np.array([[float(x) for x in l.split()] for l in lines[2:]]); n = len(D); c = 0; R, P, R0, P0 = [], [], [], []
    def rot(ax, a): a = np.radians(a); C, S_, O, I = np.cos(a), np.sin(a), np.zeros(n), np.ones(n); return np.stack({'X': [I, O, O, O, C, -S_, O, S_, C], 'Y': [C, O, S_, O, I, O, -S_, O, C], 'Z': [C, -S_, O, S_, C, O, O, O, I]}[ax], 1).reshape(n, 3, 3)
    for j in J:
        m = np.repeat(np.eye(3)[None], n, 0); p = np.repeat(j['off'][None], n, 0)
        for h in j['ch']:
            if h.endswith('position'): p[:, 'XYZ'.index(h[0])] = D[:, c]       # stands for the offset
            else: m = m @ rot(h[0], D[:, c])
            c += 1
        u = j['up']; R.append(m if u < 0 else R[u] @ m); P.append(p if u < 0 else P[u] + (R[u] @ p[:, :, None])[:, :, 0]); P0.append(j['off'] if u < 0 else P0[u] + j['off'])
    return J, np.stack(R, 1), np.stack(P, 1), np.stack(P0), dt

def b_mocap(s, t, file, from_=0, to=None, speed=1, feet=True, hands=True):
    """Plays recorded movement from a .bvh file on this character: from_ and to in seconds of the recording. It starts where the character stands and looks where it looks; feet that stand in the recording are held still. Eyes, face, speech and gestures of other beats lie on top."""
    J, R, P, P0, dt = _bvh(file); k = s.k; rig = s.rig; clean = lambda n: re.sub(r'^(.*[:|])', '', n).lower().replace('-', '_'); got = {}
    for i, j in enumerate(J):
        n = clean(j['name']); side = 'L' if re.search(r'left|^l_|_l$|\.l$|^l(?=[a-z]*(arm|leg|shldr|thigh|shin|foot|hand|collar|clav|hip|knee|ank|elb|wri|toe))', n) else 'R' if re.search(r'right|^r_|_r$|\.r$|^r(?=[a-z]*(arm|leg|shldr|thigh|shin|foot|hand|collar|clav|hip|knee|ank|elb|wri|toe))', n) else ''; n = re.sub(r'left|right|^l_|^r_|_l$|_r$|\.[lr]$', '', n)
        if side and re.match(r'^[lr](?=(arm|leg|shldr|thigh|shin|foot|hand|collar|clav|hip|knee|ank|elb|wri|toe|up|low|fore|sho))', n): n = n[1:]
        for part in (('hips', 'chest', 'head') if not side else ('toe', 'foot', 'shin', 'leg', 'hand', 'fore', 'shoulder', 'arm')) if n else ():
            if part == 'shin' and re.search('up|thigh', n) or part == 'arm' and re.search('fore|low', n): continue
            if re.search(BVH_NAMES[part], n): (got.__setitem__(part + side, i) if part == 'chest' or part + side not in got else None); break
    if not side and 'hipsL' in got: pass
    for a in SIDES:       # some files call the upper arm shoulder and the thigh hip
        if 'arm' + a not in got and 'shoulder' + a in got: got['arm' + a] = got['shoulder' + a]
    lack = [x for x in ('hips', 'head', 'armL', 'foreL', 'handL', 'legL', 'shinL', 'footL', 'armR', 'foreR', 'handR', 'legR', 'shinR', 'footR') if x not in got]
    if lack: raise ValueError(f'{file}: found no joint for {", ".join(lack)}. Its joints: {", ".join(j["name"] for j in J if j["name"])}')
    ax = P0[got['legL']] - P0[got['legR']]; upa = int(np.argmax(np.abs(P0[got['head']] - P0[got['footL']]))); up = np.zeros(3); up[upa] = np.sign((P0[got['head']] - P0[got['footL']])[upa]); left = ax - up * (ax @ up); left /= np.linalg.norm(left); M = np.stack([left, np.cross(up, left), up]); R = M @ R @ M.T; P = P @ M.T; P0 = P0 @ M.T       # left is +X, back is +Y, up is +Z
    a = int(from_ / dt); b = min(len(P) - 1, int((to if to is not None else 1e9) / dt)); n = max(2, int(round((b - a) * dt / speed * s.fps)) + 1); src = np.linspace(a, b, n); lerp = lambda A: A[np.clip(np.floor(src).astype(int), 0, len(A) - 1)] * (1 - src % 1).reshape((-1,) + (1,) * (A.ndim - 1)) + A[np.clip(np.floor(src).astype(int) + 1, 0, len(A) - 1)] * (src % 1).reshape((-1,) + (1,) * (A.ndim - 1)); P = lerp(P); R = lerp(R); size = rig.leg / (np.linalg.norm(P0[got['legL']] - P0[got['shinL']]) + np.linalg.norm(P0[got['shinL']] - P0[got['footL']])); floor = np.percentile(np.minimum(P[:, got['footL'], 2], P[:, got['footR'], 2]), 3)
    ang = lambda i: np.array([_angles(Matrix(m.tolist()).to_quaternion()) for m in R[:, got[i]]]); H, C, E = ang('hips'), ang('chest' if 'chest' in got else 'hips'), ang('head')
    for q in (H, C, E): q[:, 1] = np.degrees(np.unwrap(np.radians(q[:, 1])))
    turn = s.yaw - H[0, 1]; c0, s0 = math.cos(math.radians(turn)), math.sin(math.radians(turn)); spin = np.array([[c0, -s0, 0], [s0, c0, 0], [0, 0, 1]]); o = P[0, got['hips']].copy(); o[2] = floor; q = lambda i: ((P[:, got[i]] - o) @ spin.T) * size; hip = q('hips'); T = t + np.arange(n); base = np.array([s.x, s.y, 0]); d = dict(T=T, pos=hip + base, hips=H + (0, turn, 0), chest=C + (0, turn, 0), head=E + (0, turn, 0), arms={}, feet={}); hz = rig.at['hips'].z; d['pos'][:, 2] = hip[:, 2] + (hz - rig.limbs['foot.L']['top'].z) - (P0[got['hips'], 2] - P0[got['legL'], 2]) * size + rig.limbs['foot.L']['end'].z
    for g in SIDES:
        u = (P[:, got['fore' + g]] - P[:, got['arm' + g]]) @ spin.T; f = (P[:, got['hand' + g]] - P[:, got['fore' + g]]) @ spin.T; d['arms'][g] = (u / np.linalg.norm(u, axis=1)[:, None], f / np.linalg.norm(f, axis=1)[:, None]); A = q('foot' + g) + base; A[:, 2] += rig.limbs['foot.' + g]['end'].z - max(0, np.percentile(A[:, 2], 5)); z = A[:, 2] - rig.limbs['foot.' + g]['end'].z; v = np.linalg.norm(np.gradient(A[:, :2], axis=0), axis=1); fr = np.array([_angles(Matrix(m.tolist()).to_quaternion()) for m in R[:, got['foot' + g]]]); still = (v < .012 * rig.leg * 24 / s.fps * max(1, speed)) & (z < .09 * rig.leg); i = 0
        if feet:
            while i < n:       # a foot that stands is nailed down, and the way in and out is spread over 4 frames
                if not still[i]: i += 1; continue
                j = i
                while j + 1 < n and (still[j + 1] or (j + 2 < n and still[j + 2])): j += 1
                if j - i >= 2:
                    m = np.median(A[i:j + 1], 0); m[2] = rig.limbs['foot.' + g]['end'].z; move = [(m - A[i]).copy(), (m - A[j]).copy()]; A[i:j + 1] = m; fr[i:j + 1, 0] *= .15
                    for w in range(1, 5):
                        if i - w >= 0 and not still[i - w]: A[i - w] += move[0] * (1 - w / 5) ** 2
                        if j + w < n and not still[j + w]: A[j + w] += move[1] * (1 - w / 5) ** 2
                    s.note('step', T[i], side='foot.' + g, at=[round(x, 3) for x in s.world @ Vector((m[0], m[1], 0))], hard=.6)
                i = j + 1
        A[:, 2] = np.maximum(A[:, 2], rig.limbs['foot.' + g]['end'].z); d['feet']['foot.' + g] = (A, np.degrees(np.unwrap(np.radians(fr[:, 1]))) + turn, np.clip(fr[:, 0], -40, 75))
    s.film.append(d); s.move(t); s.move(T[-1], float(d['pos'][-1, 0]), float(d['pos'][-1, 1]), float(d['hips'][-1, 1]))
    for g in SIDES: r = 'foot.' + g; A, y, _ = d['feet'][r]; s.plants[r][-1]['off'] = t; s.plants[r].append(dict(on=T[-1], off=None, x=float(A[-1, 0]), y=float(A[-1, 1]), yaw=float(y[-1]), heel=0, lift=0)); hands and (s.hand(g, t, t + 6 * k, dict(film=d)), s.hand(g, T[-1] - 2, T[-1] + 10 * k, None))
    return float(T[-1])


# ---------------------------------------------------------------- the three things you call

def play(who, beats, mood='neutral', start=None, face=None, seed=1, keys='smooth', until=None, springs=True, first=None, ground=None):
    """Plays a list of beats: (frame, name, {options}). Writes the keys and returns what happened when: {"end": frame, "events": [...], "marks": [...], "trouble": [...]}.
    mood: how it stands and moves from the beginning. start: (x, y) in the world, or where it stands now; face: what it looks toward. seed: another number, other small habits: give each character its own.
    keys: "smooth"; "blocking": only the main poses, held, to judge story and timing; "twos": a new pose every second frame, like drawn film. until: last frame. springs: {"hair": {"hertz": 2, "damp": .3, "weight": .1, "limit": 60}} or False.
    first: the frame it begins; beats may lie before the first frame of the shot, so that it opens in the middle of something. ground: found by itself; or names of what it walks on (["Stairs", "Hill"]), or False for flat."""
    arm = find(who); _clean(arm); s = Play(arm, mood, start, face, seed, ground); num = lambda b: b[0] if isinstance(b[0], (int, float)) else None; s.first = int(first if first is not None else min([b for b in map(num, beats) if b is not None] + [s.scene.frame_start])); begin = end = float(s.first)
    for beat in beats:
        if not isinstance(beat, (list, tuple)) or not 2 <= len(beat) <= 3 or len(beat) > 2 and not isinstance(beat[2], dict): raise ValueError(f'A beat is (frame, "name", {{options}}), not {beat!r}')
        when, name, opt = beat[0], beat[1], dict(beat[2]) if len(beat) > 2 else {}
        t = float(when) if isinstance(when, (int, float)) else (end if when[0] == '+' else begin) + float(when[1:] or 0) if when[:1] in '+=' else _no_time(when)
        f = globals().get('b_' + name)
        if not f: raise ValueError(f'No beat "{name}". There are: {", ".join(sorted(x[2:] for x in globals() if x.startswith("b_")))}')
        s.now = t
        try: e = f(s, t, **opt)
        except TypeError as x:
            if 'argument' in str(x) and 'b_' + name in str(x): raise ValueError(f'Beat "{name}" at {when}: {str(x).split("()")[-1].strip()}. It takes: {", ".join(f.__code__.co_varnames[2:f.__code__.co_argcount])}') from None
            raise
        s.busy.append((t, e, name)); begin, end = t, e; s.last = (t, max(s.last[1], e)); s.marks |= {round(t), round(e)}
    _live(s, until or s.last[1] + 18 * s.k); s.work(until, springs); n = _finish(s, keys); T = s.T; cues = s.scene.get('astrid_cues'); heard = dict(gasp='gasp', sigh='sigh', strain='effort', laugh='giggle', put='thud'); mine = [dict(do=heard[e['do']], at=round((e['frame'] - s.scene.frame_start) / s.fps, 3), who=arm.name, **({'hard': e['hard']} if 'hard' in e else {})) for e in s.events if e['do'] in heard]       # film.py makes sounds of these; it finds the steps by itself
    try: old = [c for c in json.loads(cues or '[]') if c.get('who') != arm.name]
    except (ValueError, AttributeError): old = []
    s.scene['astrid_cues'] = json.dumps(old + mine); arm['astrid_play'] = json.dumps(dict(ground=dict(names=s.high.names, pads=[list(p) for p in s.high.pads]), first=int(T[0]), last=int(T[-1]), keys=keys, events=s.events, marks=sorted(s.marks), blinks=[round(b) for b in s.blinktimes], quiet=[(round(a), round(b)) for a, b in s.quiet])); arm['astrid_beats'] = json.dumps([list(b) for b in beats], default=lambda o: getattr(o, 'name', None) or [float(x) for x in o])
    for st in [st for tr in arm.animation_data.nla_tracks for st in tr.strips if st.action and st.action.name == arm.name + ' acting']: st.action_frame_start, st.action_frame_end = T[0], T[-1]; st.frame_start = T[0]; st.frame_end = T[-1]       # under layers
    _until(s.scene)
    s.scene.frame_set(s.scene.frame_current); r = dict(first=int(T[0]), end=int(T[-1]), beats=[(round(a), round(b), c) for a, b, c in s.busy], events=s.events, marks=sorted(s.marks), trouble=s.trouble + ([f'The face has no shape for: {", ".join(s.lost)}'] if s.lost else []), keys=n)
    [print('acting:', x) for x in r['trouble']]; return r

def _no_time(w): raise ValueError(f'"{w}" is no frame. A number, "+8" after the end of the beat before, or "=8" after its beginning')

def _clean(arm):
    """Puts back what the last performance of this character had moved, before a new one."""
    for n in json.loads(arm.get('astrid_props') or '{}'):
        o = bpy.data.objects.get(n)
        if o and o.animation_data and (a := bpy.data.actions.get(n + ' carried')) and o.get('astrid_owner') == arm.name: _back(o); bpy.data.actions.remove(a); o.matrix_basis = Matrix(json.loads(arm['astrid_props'])[n]); o.rotation_mode = o.get('astrid_mode', o.rotation_mode)
    arm['astrid_props'] = '{}'; se = bpy.context.scene.sequence_editor; [se.strips.remove(x) for x in list(se.strips if se else []) if x.get('astrid_who') == arm.name]; bpy.context.view_layer.update()

def _live(s, end):
    """Between the beats nobody is a statue: the weight goes over to the other leg, the eyes wander off and come back."""
    k = s.k; b = sorted((a, e) for a, e, n in s.busy if n not in ('look', 'face', 'mood', 'blink', 'say', 'idle', 'wag', 'hands')); gaps = []; t = s.first
    for a, e in b:
        if a - t > (18 if s.rig.four else 40) * k: gaps.append((t, a))
        t = max(t, e)
    if end - t > (18 if s.rig.four else 40) * k: gaps.append((t, end))
    r = random.Random(s.seed * 31 + 5)
    for a, e in gaps:
        t = a + r.uniform(20, 36) * k; q = next((m for t0, t1, m in reversed(s.moods) if t0 is None or t0 <= t), s.st); sits = False
        for x0, x1, n in sorted(s.busy):
            if x0 > t: break
            if n in ('sit', 'stand', 'walk', 'run'): sits = n == 'sit'
        if s.rig.four:       # one leg rests, an ear turns to a sound, the head goes to one side
            t = a + r.uniform(2, 6) * k; g = r.choice((-1, 1))
            while t < e - 14 * k:
                s.go('ears', t, t + 2 * k, -30, 0, 0, 0); s.go('ears', t + 2.5 * k, t + 9 * k, 30, 0, 0, .2); d = r.uniform(12, 18) * k; h = min(r.uniform(18, 40) * k, e - t - 2 * d); g = -g; t += 14 * k
                if h > 0:
                    for c, v in (('hips_side', .07 * g), ('hips_tilt', -4 * g), ('hips_up', -.02), ('head_tilt', 11 * g)): x = t - (12 if c == 'head_tilt' else 0) * k; s.go(c, x, x + d, v, 0, 0, .05); s.go(c, x + d + h, x + 2 * d + h, -v, 0, 0, 0)
                    t += d + h + r.uniform(10, 24) * k
        while t < e - 24 * k and not s.rig.four:
            now = sum(x[2] * (1 if x[1] <= t else 0) for x in s.ramps['lean']); d = 22 * q['tempo'] ** .5 * k
            if e - t < d + 6 * k: break
            goal = -math.copysign(r.uniform(.45, .75), now or 1) * (.35 if sits else 1); L = s.ramps['lean']; j = min((i for i, x in enumerate(L) if x[0] >= t), key=lambda i: L[i][0], default=None)
            if j is not None: L[j] = (*L[j][:2], L[j][2] - goal + now, *L[j][3:])       # the next beat wants its own weight, not this on top
            s.go('lean', t, t + d, goal - now, 0, .06, .05); s.go('hips_up', t, t + .5 * d, -.010, 0, 0, 0); s.go('hips_up', t + .5 * d, t + d, .010, 0, 0, 0); s.go('hips_turn', t, t + d, 3 * math.copysign(1, goal)); s.go('hips_turn', t + d, t + 2.2 * d, -3 * math.copysign(1, goal)); s.marks.add(round(t + d)); t += d + r.uniform(46, 96) / max(.4, q['fidget']) ** .5 * k
        looks = [l for l in s.looks if a - 1 <= l['t'] <= e]; t = a + r.uniform(34, 60) * k
        if not looks:
            cur = next((l for l in reversed(sorted(s.looks, key=lambda l: l['t'])) if l['t'] <= a), dict(at='ahead'))
            while t < e - 34 * k: way = r.choice(('left', 'right', 'down_left', 'down_right', 'up_right')); s.look(t, way, 'eyes' if r.random() < .5 else 'slow', .35); t += r.uniform(16, 34) * k; s.look(t, cur['at'], 'slow'); t += r.uniform(50, 100) * k


# ---------------------------------------------------------------- looking at it with numbers

def _sample(arm, frames, things=()):
    """World places of the joints for each frame, and the picture of a stick figure."""
    rig = Rig(arm); role = rig.role; limb = rig.limbs; J = defaultdict(list)
    with _alone(*_line(arm), *things) as (solo, vl):
        for f in frames:
            me, *held = solo.frame(f, arm, *things); W = me.matrix_world; P = me.pose.bones
            for r in ('hips', 'spine', 'chest', 'neck', 'head'):
                if r in role: J[r].append((W @ P[role[r]].head)[:])
            h = P[role['head']]; J['top'].append((W @ (h.matrix @ (h.bone.matrix_local.inverted() @ Vector((0, rig.at['head'].y, rig.H)))))[:]); J['nose'].append((W @ (h.matrix @ (h.bone.matrix_local.inverted() @ (rig.eye + Vector((0, -.10 * rig.H, 0))))))[:])
            if 'eyes' in role: J['eyes'].append((W @ P[role['eyes']].head)[:])
            J['look'].append(((W.to_3x3() @ (h.matrix @ h.bone.matrix_local.inverted()).to_3x3()) @ Vector((0, -1, 0)))[:])
            for r, l in limb.items():
                if l['bones']: a, b = P[l['bones'][0]], P[l['bones'][-1]]; J['a ' + r].append((W @ a.head)[:]); J['b ' + r].append((W @ b.head)[:]); J['c ' + r].append((W @ b.tail)[:])
                c = P[role[r]]; m = W @ c.matrix @ c.bone.matrix_local.inverted()
                if r in rig.feet: F = rig.feet[r]; J['heel ' + r].append((m @ (F['ref'] + F['heel']))[:]); J['ball ' + r].append((m @ (F['ref'] + F['ball']))[:])
                else: J['tip ' + r].append((m @ (l['end'] + (l['finger'] * l['long'] if 'finger' in l else Vector())))[:])
                if r[0] == 'f' and 'toe.' + r[-1] in role: t = P[role['toe.' + r[-1]]]; J['toe ' + r].append((W @ (t.matrix @ (t.bone.matrix_local.inverted() @ Vector((*t.bone.tail_local[:2], 0)))))[:])
            for o in held: J['* ' + o.name].append(o.matrix_world.translation[:])
    return rig, {k: np.array(v) for k, v in J.items()}

def strip(who, path, frames=None, count=12, view='side', columns=6, size=230, trail=('hand.L', 'hand.R')):
    """Stick figures of many frames in one PNG, in a second and without rendering: poses, arcs and spacing. Left limbs orange, right ones blue. view: "side" (of the character at the first frame), "front", "top", or an angle.
    frames: a list, or count of them over the whole performance. The dots behind a hand are its last 8 frames: close dots are slow, wide ones fast; they should lie on a soft curve."""
    arm = find(who); info = json.loads(arm.get('astrid_play') or '{}'); a, b = info.get('first', bpy.context.scene.frame_start), info.get('last', bpy.context.scene.frame_end); frames = list(frames or np.linspace(a, b, count).round().astype(int)); near = sorted({f - i for f in frames for i in range(9) if f - i >= a}); rig, J = _sample(arm, near); at = {f: i for i, f in enumerate(near)}
    d = J['look'][at[frames[0]]]; yaw = math.atan2(d[0], -d[1]) if abs(d[2]) < .9 else 0; yaw = {'front': yaw, 'side': yaw + math.pi / 2, 'top': yaw}.get(view, math.radians(view) if isinstance(view, (int, float)) else 0); right = np.array([math.cos(yaw), math.sin(yaw), 0]); upv = np.array([0, 0, 1.]) if view != 'top' else np.array([math.sin(yaw) * -1, math.cos(yaw), 0]); H = rig.H * rig.arm.matrix_world.to_scale().z; tall = 1.45 * H if not rig.four else 1.7 * H; rows = -(-len(frames) // columns); img = np.ones((rows * size, columns * size, 3)) * np.array([.97, .96, .94]); yy, xx = np.mgrid[0:size, 0:size]
    def line(cell, p, q, c, w):
        v = q - p; L = v @ v; u = np.clip(((xx - p[0]) * v[0] + (yy - p[1]) * v[1]) / max(L, 1e-9), 0, 1); d = np.hypot(xx - p[0] - u * v[0], yy - p[1] - u * v[1]); a = np.clip(w - d + .5, 0, 1)[..., None]; cell[:] = cell * (1 - a) + np.array(c) * a
    ink = {'L': (.93, .45, .10), 'R': (.13, .42, .78)}
    for n, f in enumerate(frames):
        r, c = divmod(n, columns); cell = np.ones((size, size, 3)) * np.array([.97, .96, .94]); i = at[f]; mid = J['hips'][i] @ right
        def xy(p): return np.array([((p @ right) - mid) / tall * size + size / 2, (p @ upv - (0 if view != 'top' else J['hips'][i] @ upv)) / tall * size + (size * .10 if view != 'top' else size / 2)])
        line(cell, np.array([0, size * .10]), np.array([size, size * .10]), (.80, .79, .76), .6) if view != 'top' else None
        order = [x for x in rig.limbs]; far = {x: -(J['c ' + x][i] @ np.cross(right, upv)) if 'c ' + x in J else 0 for x in order}
        for x in trail:
            if 'c ' + x in J:
                for j in range(8, 0, -1):
                    if f - j in at: p = xy(J['c ' + x][at[f - j]]); line(cell, p, p, [1 - (1 - v) * (.75 - .07 * j) for v in ink[x[-1]]], size * .008)
        def limb(x):
            col = ink[x[-1]]; A = [J[q + x][i] for q in ('a ', 'b ', 'c ') if q + x in J]; [line(cell, xy(p), xy(q), col, size * .013) for p, q in zip(A, A[1:])]
            if 'heel ' + x in J: h, b_ = xy(J['heel ' + x][i]), xy(J['ball ' + x][i]); line(cell, h, b_, col, size * .010); 'toe ' + x in J and line(cell, b_, xy(J['toe ' + x][i]), col, size * .010)
            elif A: line(cell, xy(A[-1]), xy(J['tip ' + x][i]), col, size * .016)
        back = [x for x in order if far[x] < 0]; [limb(x) for x in back]; dark = (.20, .19, .22); S = [J[q][i] for q in ('hips', 'spine', 'chest', 'neck', 'head') if q in J]; [line(cell, xy(p), xy(q), dark, size * .022) for p, q in zip(S, S[1:])]
        for q in ('hand.', 'foot.'):
            if 'a ' + q + 'L' in J: line(cell, xy(J['a ' + q + 'L'][i]), xy(J['a ' + q + 'R'][i]), dark, size * .014)
        h, t = J['head'][i], J['top'][i]; m = (h + t) / 2; line(cell, xy(m), xy(m), dark, abs(np.linalg.norm(t - h)) / tall * size * .5); e = J['nose'][i]; line(cell, xy(m + (e - m) * .8), xy(e), (.85, .25, .2), size * .012); [limb(x) for x in order if x not in back]
        for j, ch in enumerate(str(f)): _digit(cell, ch, 6 + j * 9, size - 16)
        cell[:, -1] = cell[0] = (.88, .87, .85); R = rows - 1 - r; img[R * size:(R + 1) * size, c * size:(c + 1) * size] = cell
    out = bpy.data.images.new('strip', img.shape[1], img.shape[0]); out.colorspace_settings.name = 'sRGB'; out.pixels.foreach_set(np.concatenate([img, np.ones(img.shape[:2] + (1,))], 2).astype(np.float32).ravel()); out.filepath_raw = path; out.file_format = 'PNG'; out.save(); bpy.data.images.remove(out); return path

def _digit(cell, ch, x, y):
    rows = {'0': '757', '1': '262', '2': '727', '3': '737', '4': '571', '5': '747', '6': '477', '7': '711', '8': '777', '9': '771', '-': '070'}; F = {'0': (7, 5, 5, 5, 7), '1': (2, 6, 2, 2, 7), '2': (7, 1, 7, 4, 7), '3': (7, 1, 7, 1, 7), '4': (5, 5, 7, 1, 1), '5': (7, 4, 7, 1, 7), '6': (7, 4, 7, 5, 7), '7': (7, 1, 1, 1, 1), '8': (7, 5, 7, 5, 7), '9': (7, 5, 7, 1, 7), '-': (0, 0, 7, 0, 0)}
    for j, r in enumerate(F.get(ch, (0,) * 5)):
        for i in range(3):
            if r >> (2 - i) & 1: cell[y + 8 - 2 * j:y + 10 - 2 * j, x + 2 * i:x + 2 * i + 2] = (.35, .34, .33)


def check(who, first=None, last=None, floor=None, quiet=False):
    """Measures the finished movement and says what is wrong, with frames. Returns {"slide": [...], "pop": [...], "floor": [...], "through": [...], "dead": [...], "twins": [...], "eyes": [...], "reach": [...], "balance": [...], "feet": worst slide in mm}. floor: a height of the world, or the ground that play walked on."""
    arm = find(who); info = json.loads(arm.get('astrid_play') or '{}'); sc = bpy.context.scene; a, b = first if first is not None else info.get('first', sc.frame_start), last if last is not None else info.get('last', sc.frame_end); F = np.arange(a, b + 1); rig, J = _sample(arm, F); real = arm.matrix_world.to_scale().z; size = 1.; H = rig.H; I = np.array(arm.matrix_world.inverted()); J = {x: (v @ I[:3, :3].T + I[:3, 3] if x != 'look' else v @ I[:3, :3].T * real) for x, v in J.items()}; G = info.get('ground') or {}; high = Ground(arm, G.get('names') or False); high.pads = G.get('pads', []); under = (lambda p: np.array([high(*q[:2]) for q in p])) if floor is None else (lambda p: np.full(len(p), (arm.matrix_world.inverted() @ Vector((*arm.matrix_world.translation[:2], floor))).z)); k = sc.render.fps / 24; n = len(F); say = defaultdict(list); held = info.get('keys', 'smooth') != 'smooth'; ev = info.get('events', []); near = lambda f, what, d: any(e['do'] in what and abs(e['frame'] - f) <= d for e in ev)
    if n < 4: raise ValueError('At least 4 frames')
    worst = 0.
    for r in rig.feet:       # 1. the lowest point of a foot that touches must not travel
        pts = [J[p + r] for p in ('heel ', 'ball ', 'toe ') if p + r in J]; z = np.stack([p[:, 2] - under(p) for p in pts]); low = z.min(0); on = low < .004 * H; run = 0.; start = None
        for i in range(1, n):
            if on[i] and on[i - 1] and (i < 2 or on[i - 2]) and (i > n - 2 or on[i + 1]):       # the frames of touching down and leaving may move
                c = [p for p, q in zip(pts, z) if q[i] < low[i] + .004 * H and q[i - 1] < low[i - 1] + .004 * H]; step = min((float(np.linalg.norm(p[i, :2] - p[i - 1, :2])) for p in c), default=0.); start = i - 1 if start is None else start; run += step if step > .0008 * H else 0
            if start is not None and (not on[i] or i == n - 1):
                worst = max(worst, run)
                if run > .006 * H: say['slide'].append(f'{r} slides {run * real * 1000:.0f} mm in frames {F[start]}-{F[i]}')
                run = 0.; start = None
        deep = -low
        if (bad := deep > .008 * H).any(): say['floor'].append(f'{r} is {deep.max() * real * 1000:.0f} mm under the floor, frames {_spans(F[bad])}')
    for x, w in (('nose', 'the face'), ('hips', 'the hips'), ('chest', 'the chest')):
        if x in J and (rig.legs or rig.four or x == 'nose') and (bad := J[x][:, 2] - under(J[x]) < .015 * H).any(): say['floor'].append(f'{w} is in the floor, frames {_spans(F[bad])}')
    names = [x for x in J if x[:2] in ('b ', 'c ', 'ti') or x in ('head', 'hips', 'chest')]
    if not held and n > 6:       # 2. a place that lies off the curve through its neighbours: a jump of one or two frames
        for x in names:
            p = J[x]; off = np.linalg.norm(p[2:-2] - (4 * (p[1:-3] + p[3:-1]) - p[:-4] - p[4:]) / 6, axis=1); v = np.linalg.norm(np.diff(p, axis=0), axis=1); fast = np.stack([v[i:n - 4 + i] for i in range(4)]).max(0); hit = lambda f: (rig.four or x[1:7] != ' hand.') and (near(f, ('step', 'land', 'leap'), 3) or x[1:7] == ' foot.' and near(f, ('land', 'gasp'), 14)); bad = [F[i + 2] for i in np.nonzero((off > .010 * H) & (off > .45 * fast))[0] if not (hit(F[i + 2]) and (off[i] < .025 * H or off[i] < .6 * fast[i]))]       # ground may jerk a leg, but a knee does not turn over
            if bad: say['pop'].append(f'{dict(b="middle joint of ", c="end of ", t="tip of ").get(x[0], "") if x[1:2] == " " or x[:3] == "tip" else ""}{x.split(" ")[-1]} jumps at frames {_spans(bad)}')
    for r, l in rig.limbs.items():       # 3. straight limbs and ends that do not arrive
        if 'a ' + r not in J: continue
        L = sum(l['len']) * size; q = np.linalg.norm(J['c ' + r] - J['a ' + r], axis=1) / L; want = J['c ' + r] - (J['heel ' + r] if r in rig.feet else J['c ' + r]); on = q > (1.012 if rig.legs or rig.four else 1.2)       # who has no legs squashes and stretches, arms and all
        if on.any(): say['reach'].append(f'{r} is stretched by {(q.max() - 1) * 100:.0f} percent, frames {_spans(F[on])}')
    allp = np.stack([J[x] for x in names], 1); L = int(10 * k)
    if not held and n > L:       # 4. nothing at all moves
        still = np.linalg.norm(allp[L:] - allp[:-L], axis=2).max(1) + np.linalg.norm(allp[L // 2:n - L + L // 2] - allp[:-L], axis=2).max(1) < .0012 * H; bad = sorted({F[i] + d for i in np.nonzero(still)[0] for d in range(L + 1)})
        if bad: say['dead'].append(f'nothing at all moves in frames {_spans(bad)}')
    grabs = sorted((e['frame'], e['do']) for e in ev if e['do'] in ('grab', 'put', 'give')); full = lambda f: next((d == 'grab' for t, d in reversed(grabs) if t <= f), False)
    if 'c hand.L' in J and 'c hand.R' in J and not rig.four:       # 5. both arms do the same at the same time
        d = J['look'].copy(); d[:, 2] = 0; d /= np.maximum(np.linalg.norm(d, axis=1), 1e-9)[:, None]; s_ = np.stack([-d[:, 1], d[:, 0], d[:, 0] * 0], 1); loc = lambda g: np.stack([((J['c hand.' + g] - J['chest']) * s_).sum(1) * (1 if g == 'L' else -1), ((J['c hand.' + g] - J['chest']) * d).sum(1), J['c hand.' + g][:, 2] - J['chest'][:, 2]], 1); L, R = loc('L'), loc('R'); off = np.linalg.norm(L - R, axis=1); mv = np.linalg.norm(np.diff(L, axis=0, prepend=L[:1]), axis=1); mv2 = np.linalg.norm(np.diff(R, axis=0, prepend=R[:1]), axis=1); raised = np.maximum(L[:, 2], R[:, 2]) > -.60 * (J['chest'][:, 2] - J['hips'][:, 2] + .1 * H); tw = (off < .022 * H) & raised & (np.maximum(mv, mv2) > .0012 * H); jumps = [e['frame'] for e in ev if e['do'] == 'land']; run = [f for f, x in zip(F, tw) if x and not full(f) and not any(-24 * k < f - j < 14 * k for j in jumps)]
        for sp in _spans(run).split(', ') if run else []:
            x = sp.split(' ')[0].split('-'); len(x) == 2 and int(x[1]) - int(x[0]) > 5 * k and say['twins'].append(f'both arms move like mirrors in frames {sp}')
    if 'eyes' in J:       # 6. eyes that neither move nor blink
        e = J['eyes'] - J['head']; h = J['look']; e = e / np.linalg.norm(e, axis=1)[:, None]; mv = np.degrees(np.arccos(np.clip((e[1:] * e[:-1]).sum(1), -1, 1))); live = sorted({int(F[i + 1]) for i in np.nonzero(mv > .5)[0]} | {int(x) for x in info.get('blinks', [])} | {f for q in info.get('quiet', []) for f in range(q[0], q[1] + 1)} | {int(a), int(b)}); [say['eyes'].append(f'the eyes do nothing in frames {x}-{y}') for x, y in zip(live, live[1:]) if y - x > 54 * k]
    if 'heel foot.L' in J and 'heel foot.R' in J and not rig.four:       # 7. would it fall over?
        com = .50 * (J['chest'] + J['hips']) / 2 + .12 * J['head'] + .38 * (J['hips'] + .25 * (J['c foot.L'] + J['c foot.R'] - 2 * J['hips'])); q = np.gradient(com, axis=0); slow = np.linalg.norm(q, axis=1) < .0035 * H / k; pts = np.stack([J[p + r] for r in ('foot.L', 'foot.R') for p in ('heel ', 'ball ', 'toe ') if p + r in J], 1); on = np.stack([pts[:, j, 2] - under(pts[:, j]) for j in range(pts.shape[1])], 1) < .02 * H; bad = []
        for i in np.nonzero(slow)[0]:
            c = pts[i][on[i]][:, :2]
            if len(c) and not any(e['do'] == 'sit' and e['frame'] - 12 <= F[i] <= next((x['frame'] for x in ev if x['do'] == 'stand' and x['frame'] > e['frame']), 1e9) for e in ev): m = c.mean(0); r_ = np.linalg.norm(c - m, axis=1).max() + .05 * H; bad += [F[i]] if np.linalg.norm(com[i, :2] - m) > r_ else []
        if len(bad) > 6 * k: say['balance'].append(f'its weight is not over its feet in frames {_spans(bad)}')
    if t := _through_body(arm, rig, F[::max(1, int(3 * k))]): say['through'] += t
    for w, l in say.items():
        for x in l: quiet or print(f'check {arm.name}: {x}')
    if not say and not quiet: print(f'check {arm.name}: frames {a}-{b} are clean, feet move at most {worst * real * 1000:.1f} mm on the ground')
    return {**{w: say.get(w, []) for w in ('slide', 'pop', 'floor', 'through', 'dead', 'twins', 'eyes', 'reach', 'balance')}, 'feet': round(worst * real * 1000, 1)}

def _through_body(arm, rig, frames):
    """Hands and forearms inside the trunk, the head or the thighs, measured on capsules around the bones."""
    sides = [g for g in SIDES if 'hand.' + g in rig.limbs and rig.limbs['hand.' + g]['bones']]
    if rig.four or not sides: return []
    size = arm.matrix_world.to_scale().z; z0, z1 = rig.at['hips'].z, rig.shoulder_z; rad = []; c = Vector((0, rig.at['chest'].y, 0))
    for u in (.05, .35, .65, .9): z = z0 + (z1 - z0) * u; x, y, y2 = rig.skin((0, c.y, z), (1, 0, 0))[0].x, -(rig.skin((0, c.y, z), (0, -1, 0))[0].y - c.y), rig.skin((0, c.y, z), (0, 1, 0))[0].y - c.y; rad.append((u, max(.01, x), max(.01, y), max(.01, y2)))
    h0 = rig.at['head'].z; hc = Vector((0, rig.at['head'].y, h0 + .42 * (rig.H - h0))); hr = min(rig.skin(hc, (1, 0, 0))[0].x, -(rig.skin(hc, (0, -1, 0))[0].y - hc.y)); hit = defaultdict(list); role = rig.role
    with _alone(*_line(arm)) as (solo, vl):
        for f in frames:
            P = solo.frame(f, arm)[0].pose.bones; Hm = P[role['hips']].matrix @ rig.rest['hips'].inverted(); Cm = P[role['chest']].matrix @ rig.rest['chest'].inverted(); hd = P[role['head']].matrix @ rig.rest['head'].inverted()
            for g in sides:
                l = rig.limbs['hand.' + g]; lo = P[l['bones'][-1]]; m = P[role['hand.' + g]]; hm = m.matrix @ rig.rest['hand.' + g].inverted(); palm = hm @ (l['end'] + l['finger'] * l['long'] * .35); pts = {'hand.' + g: palm, 'forearm.' + g: lo.head.lerp(lo.tail, .6)}
                for n, p in pts.items():
                    for M, lo_, hi_ in ((Hm, 0, .5), (Cm, .5, 1)):
                        q = M.inverted() @ p; u = (q.z - z0) / (z1 - z0)
                        if not lo_ <= u <= hi_: continue
                        x, y, y2 = (np.interp(u, [r[0] for r in rad], [r[i] for r in rad]) for i in (1, 2, 3)); d = math.hypot(q.x / x, (q.y - c.y) / (y if q.y < c.y else y2))
                        if d < .80: hit[f'{n} is inside the trunk'].append(f)
                    if ((hd.inverted() @ p) - hc).length < .80 * hr: hit[f'{n} is inside the head'].append(f)
    return [f'{n}, frames {_spans(f)}' if len(f) < 2 else f'{n}, around frames {_wide(f, frames)}' for n, f in hit.items()]
def _wide(f, frames):
    step = int(frames[1] - frames[0]) if len(frames) > 1 else 1; out = []
    for x in f:
        if out and x - out[-1][1] <= step: out[-1][1] = x
        else: out.append([x, x])
    return ', '.join(f'{a}-{b}' for a, b in out[:5])
