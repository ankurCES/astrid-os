"""A heavy ball comes down five steps and rolls out, 6 seconds, with sound. The fall is worked out here, as Blender's physics swallows the bounce. Everything else follows from its blows: that makes it heavy."""
import sys; sys.path.append('/usr/share/astrid/skills/blender'); from basics import *
import array, random, tempfile, wave

R, N, RISE, TREAD, WIDE = .5, 5, .46, 1.25, 3.2       # radius, steps, and their height, depth and width in metres
BOUNCE, GRIP = .52, .6          # the part of the speed that comes back: under .35 it is lead, over .7 rubber

blank(6); s = C.scene; END = s.frame_end; random.seed(2)
stone = material('Stone', '#c9bda9', .8); red = material('Red', '#c4161c', .22, coat=.6)
studio(5, '#8c9aa3')
steps = [cube('Step', (TREAD if i else 5, WIDE, (N - i) * RISE), ((i + .5) * TREAD if i else TREAD - 2.5, 0, (N - i) * RISE / 2), stone) for i in range(N)]
for o in steps: b = o.modifiers.new('Bevel', 'BEVEL'); b.width = .025; b.segments = 3
it = ball('Ball', R, mat=red); it.data.materials.append(material('Band', '#f1e9dc', .35, coat=.6))
for p in it.data.polygons: p.material_index = int(abs(p.center.z) < R * .14)       # without a band nobody sees that it rolls

# ---- The fall, in 100 small steps a frame. blows: frame and strength of each hit
boxes = [(o.location.x - o.dimensions.x / 2, o.location.x + o.dimensions.x / 2, (N - i) * RISE) for i, o in enumerate(steps)] + [(-99, 99, 0)]
x, z, vx, vz, turn, spin, path, blows, T = .2, N * RISE + R, 1.5, 0, 0, 1.5 / R, [], [], 1 / 3000
for n in range(END * 100):
    if n % 100 == 0: path.append(Vector((x, 0, z))); key(it, 'location', (len(path), path[-1], 'linear')); key(it, 'rotation_euler.y', (len(path), turn, 'linear'))
    vz -= 9.81 * T; x += vx * T; z += vz * T; turn += spin * T
    for left, right, top in boxes:
        nx, nz = x - min(max(x, left), right), z - min(z, top); d = math.hypot(nx, nz)      # from the nearest point of the step to the middle of the ball
        if 0 < d < R:
            nx /= d; nz /= d; x += nx * (R - d); z += nz * (R - d); hit = -vx * nx - vz * nz
            if hit > 0:
                if hit > .8 and (not blows or len(path) - blows[-1][0] > 4): blows.append((len(path), hit / 20))
                push = hit * (1 + (0 if hit < .5 else BOUNCE if top else BOUNCE / 2)); vx += push * nx; vz += push * nz
                slip = max(-GRIP * push, min(GRIP * push, (vx * nz - vz * nx - spin * R) * 2 / 7)); vx -= slip * nz; vz += slip * nx; spin += slip * 2.5 / R
at = lambda f: path[min(max(f, 1), END) - 1]

# ---- What it does to the stairs: a step gives way a little and stays there, crumbs jump up
bits = D.collections.new('Crumbs'); s.collection.children.link(bits); ground = cube('Ground', (60, 60, 1), (0, 0, -.5)); ground.hide_render = True
for i in range(4):
    b = bmesh.new(); bmesh.ops.create_icosphere(b, subdivisions=1, radius=1); m = D.meshes.new('Crumb')
    for v in b.verts: v.co *= random.uniform(.5, 1.2)
    b.to_mesh(m); b.free(); o = add('Crumb', m, (0, 0, -9), mat=stone); s.collection.objects.unlink(o); bits.objects.link(o)
for o in (*steps, ground): o.modifiers.new('Collision', 'COLLISION'); o.collision.damping_factor = .6; o.collision.friction_factor = .5
for f, hit in blows:
    p = at(f); i = int(p.x // TREAD)
    if 0 < i < N: o = steps[i]; h = o.location.z; key(o, 'location.z', (f, h), (f + 2, h - .05, 'out'), (f + 9, h - .03)); key(o, 'rotation_euler.y', (f, 0), (f + 2, .012, 'out'), (f + 9, .006))
    e = cube('Puff', (.5, .5, .01), p - Vector((0, 0, R - .03))); e.show_instancer_for_render = False; q = e.modifiers.new('Puff', 'PARTICLE_SYSTEM').particle_system.settings
    q.count = 90; q.frame_start = f; q.frame_end = f + 2; q.lifetime = 300; q.normal_factor = .9; q.factor_random = 1.3; q.drag_factor = .1; q.render_type = 'COLLECTION'; q.instance_collection = bits; q.particle_size = .022; q.size_random = .8
bake()

# ---- The camera goes down with it, a little late, stays at the foot of the stairs and lets it roll out. Every blow shakes it, for about 10 frames
late = [(d, math.exp(-((d + 5) / 13) ** 2)) for d in range(-40, 31)]
def calm(f): return sum((w * Vector((min(at(f + d).x, N * TREAD - .2), 0, at(f + d).z)) for d, w in late), Vector()) / sum(w for _, w in late)
def shake(f): return Vector((0, 0, -sum(1.1 * hit * math.exp((b - f) / 4) * cos((f - b) * 2.1) for b, hit in blows if f >= b)))
cam, aim = camera([it], lens=38)
for f in range(1, END + 1): key(aim, 'location', (f, calm(f) + shake(f) + Vector((.35, 0, -.25)), 'linear')); key(cam, 'location', (f, calm(f) + shake(f) * .4 + Vector((3.5, -5.7, .55)), 'linear'))

# ---- The sound: a dull blow for each hit. It is kept inside the .blend
rate = 24000; snd = [0.0] * (rate * END // 30)
for f, hit in blows:
    start = (f - 1) * rate // 30; hiss = wave_ = 0
    for i in range(min(rate, len(snd) - start)):
        t = i / rate; wave_ += 2 * pi * (42 + 60 * math.exp(-t * 18)) / rate; hiss += .15 * (random.uniform(-1, 1) - hiss)
        snd[start + i] += hit * 9 * (sin(wave_) * math.exp(-t * 7) + hiss * 1.5 * math.exp(-t * 25))
with tempfile.NamedTemporaryFile(suffix='.wav') as t:
    with wave.open(t, 'wb') as w: w.setparams((1, 2, rate, 0, 'NONE', '')); w.writeframes(array.array('h', [int(32000 * max(-1, min(1, v))) for v in snd]).tobytes())
    t.flush(); s.sequence_editor_create().strips.new_sound('Blows', t.name, channel=1, frame_start=1).sound.pack()
print('blows:', *(f'{f} ({hit:.2f})' for f, hit in blows)); check()
