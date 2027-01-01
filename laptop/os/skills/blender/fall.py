"""Dominoes along a curve, 6 seconds. Blender works out the fall, then the camera is keyed to follow what really happened."""
import sys; sys.path.append('/usr/share/astrid/skills/blender'); from basics import *

N, GAP, START = 60, .11, 20     # stones, metres between them, frame in which the first is let go
COLORS = ['#e4572e', '#f3a712', '#76b041', '#17bebb', '#4e598c']

blank(6); s = C.scene; s.render.motion_blur_shutter = .25       # half the usual: the camera is fast here, and the stones must stay readable
studio(2, '#ebe4d8')

# ---- The stones stand along an S. Each looks along the curve
at = lambda t: Vector((3.1 * (t - .5) * 2, .75 * sin(t * 2 * pi), 0))
line = [at(i / 2000) for i in range(2001)]; far = [0]
for a, b in zip(line, line[1:]): far.append(far[-1] + (b - a).length)
mats = [material('Stone', c, .3, coat=.3) for c in COLORS]; stones = []; shape = {}
for i in range(N):
    n = min(range(2001), key=lambda n: abs(far[n] - i * far[-1] / (N - 1))); way = line[min(n + 1, 2000)] - line[max(n - 1, 0)]
    o = cube('Stone', (.05, .22, .42), line[n] + Vector((0, 0, .212)), mats[i * len(mats) // N]); o.rotation_euler.z = math.atan2(way.y, way.x)
    b = o.modifiers.new('Bevel', 'BEVEL'); b.width = .008; b.segments = 2; stones.append(o)

# ---- Physics: the floor stands still, the stones are free. The first is held, tilted, and let go in frame START
bpy.ops.rigidbody.world_add(); world_ = s.rigidbody_world; world_.substeps_per_frame = 20; world_.solver_iterations = 20
def solid(o, kind, shape='BOX'):
    with C.temp_override(object=o, active_object=o, selected_objects=[o]): bpy.ops.rigidbody.object_add(type=kind)
    b = o.rigid_body; b.collision_shape = shape; b.friction = .4; b.restitution = .05; b.use_margin = True; b.collision_margin = .001; return b
solid(cube('Ground', (40, 40, 1), (0, 0, -.5)), 'PASSIVE'); D.objects['Ground'].hide_render = True
for o in stones: b = solid(o, 'ACTIVE'); b.mass = .1; b.use_deactivation = b.use_start_deactivated = o != stones[0]
first = stones[0]; key(first, 'rotation_euler.y', (1, 0), (START, radians(16), 'both')); key(first.rigid_body, 'kinematic', (1, True), (START, True), (START + 1, False))
bake()

# ---- Where the wave is: the frame in which each stone has tilted by 30 degrees
wave = {}
for f in range(1, s.frame_end + 1):
    s.frame_set(f)
    for i, o in enumerate(stones):
        if i not in wave and o.matrix_world.to_3x3().col[2].z < cos(radians(30)): wave[i] = f
print(f'{len(wave)} of {N} fell, the last in frame {max(wave.values())}'); s.frame_set(1)

# ---- The camera stays close to the wave, low, ahead of it. When the last stone lies it goes up and shows the whole curve, and holds
last = max(wave.values()); near = Vector((.9, -1.5, .55)); mids = [i for i in range(0, N, 6) if i in wave] + [N - 1]
wide, middle = camera(stones, above=38, lens=40, room=1.2, sharp=5.6); over, centre = wide.location.copy(), middle.location.copy()
key(middle, 'location', (1, line[0] + Vector((.1, 0, .25))), *[(wave[i], stones[i].location.copy()) for i in mids], (last + 36, centre, 'both'))
key(wide, 'location', (1, line[0] + near), *[(wave[i], stones[i].location + near) for i in mids], (last + 36, over, 'both'))
check()
