"""A small robot walks past, 5 seconds. A skeleton with two leg controls, one round of 30 frames, repeated: the feet do not slide."""
import sys; sys.path.append('/usr/share/astrid/skills/blender'); from basics import *

ROUND, STRIDE = 30, 1.1         # frames for two steps, and how far they carry him in metres

blank(5)
skin = material('Skin', '#f0803c', .35, coat=.4); pale = material('Pale', '#efe6d8', .5); dark = material('Dark', '#23262e', .25); eye = material('Eye', '#9fe8ff', glow=6)

# ---- The skeleton looks to -Y. hips, foot.L and foot.R are handles: they point to +Y, so their location keys are plain x, y, z
rig = add('Robot', D.armatures.new('Robot')); C.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode='EDIT')
def bone(name, head, tail, parent=None):
    b = rig.data.edit_bones.new(name); b.head = head; b.tail = tail; b.parent = rig.data.edit_bones.get(parent or '')
bone('hips', (0, 0, .8), (0, .2, .8)); bone('head', (0, 0, 1.42), (0, .2, 1.42), 'hips')
for s, x in (('.L', .17), ('.R', -.17)):
    bone('thigh' + s, (x, 0, .8), (x, -.04, .45), 'hips'); bone('shin' + s, (x, -.04, .45), (x, 0, .12), 'thigh' + s); rig.data.edit_bones['shin' + s].use_connect = True
    bone('foot' + s, (x, 0, .12), (x, .2, .12)); bone('arm' + s, (2.2 * x, 0, 1.3), (2.2 * x, 0, .85), 'hips')
bpy.ops.object.mode_set(mode='OBJECT'); pose = rig.pose.bones
for s in ('.L', '.R'): k = pose['shin' + s].constraints.new('IK'); k.target = rig; k.subtarget = 'foot' + s; k.chain_count = 2
for b in pose: b.rotation_mode = 'XYZ'      # bones start with quaternions, angles are easier

# ---- The body: beveled boxes, each hung on one bone
def part(name, on, size, at, mat, round=.06):
    o = cube(name, size, at, mat); b = o.modifiers.new('Bevel', 'BEVEL'); b.width = round; b.segments = 5; o.data.shade_smooth()
    o.parent = rig; o.parent_type = 'BONE'; o.parent_bone = on; C.view_layer.update(); o.matrix_world = Matrix.Translation(at); return o
part('Trunk', 'hips', (.62, .44, .62), (0, 0, 1.08), skin, .14); part('Belt', 'hips', (.5, .36, .12), (0, 0, .76), dark, .05)
part('Face', 'head', (.5, .42, .36), (0, 0, 1.63), pale, .12); part('Visor', 'head', (.4, .06, .17), (0, -.2, 1.65), dark, .03)
part('Rod', 'head', (.03, .03, .16), (0, 0, 1.87), dark, .01); part('Tip', 'head', (.08, .08, .08), (0, 0, 1.98), eye, .035)
for x in (-.09, .09): part('Eye', 'head', (.06, .02, .08), (x, -.235, 1.65), eye, .01)
for s, x in (('.L', .17), ('.R', -.17)):
    part('Thigh', 'thigh' + s, (.13, .13, .4), (x, -.02, .625), pale, .06); part('Shin', 'shin' + s, (.15, .15, .36), (x, -.02, .29), pale, .06)
    part('Foot', 'foot' + s, (.2, .36, .12), (x, -.06, .06), dark, .05); part('Arm', 'arm' + s, (.11, .11, .46), (2.2 * x, 0, 1.09), pale, .05); part('Hand', 'arm' + s, (.15, .15, .15), (2.2 * x, 0, .82), dark, .06)

# ---- One round. While a foot is on the ground it goes back exactly as fast as he goes forward
q, h = STRIDE / 4, ROUND // 2
for s, a in (('.L', 1), ('.R', 1 - h)):
    f = pose['foot' + s]; end = a + 2 * h
    key(f, 'location.y', (a, -q), (a + h, q, 'linear'), (end, -q))
    key(f, 'location.z', (a, 0), (a + h, 0, 'hold'), (a + h + 7, .15), (end, 0))
    key(f, 'rotation_euler.x', (a, radians(-20)), (a + 4, 0), (a + h - 5, 0, 'hold'), (a + h, radians(30)), (end, radians(-20)))
    key(pose['arm' + s], 'rotation_euler.x', (a, radians(28)), (a + h, radians(-28)), (end, radians(28)))
    key(pose['arm' + s], 'rotation_euler.z', (1, radians(6 if s == '.L' else -6)))
hips, head = pose['hips'], pose['head']
key(hips, 'location.z', *[(1 + i * h // 2, (-.09, -.03)[i % 2]) for i in range(5)])                 # low when both feet are down, high in between
key(hips, 'location.x', (1, 0), (1 + h // 2, .035), (1 + h + h // 2, -.035), (1 + ROUND, 0))        # over the foot that carries
key(hips, 'rotation_euler', (1, (radians(4), 0, radians(7))), (1 + h, (radians(4), 0, radians(-7))), (1 + ROUND, (radians(4), 0, radians(7))))
key(head, 'rotation_euler', (3, (radians(-3), 0, radians(-6))), (3 + h, (radians(3), 0, radians(6))), (3 + ROUND, (radians(-3), 0, radians(-6))))
loop(rig)
end = C.scene.frame_end; way = STRIDE * (end - 1) / ROUND
rig.rotation_euler.z = radians(90); key(rig, 'location.x', (1, -way / 2), (end, way / 2, 'linear'))

# ---- The place. The posts behind him show how fast he goes
studio(2, '#8fb7c4'); post = cube('Post', (.12, .12, .5), (0, 0, -9), material('Post', '#f4efe6', .6))
for i in range(-9, 10): add('Post', post.data, (i * 1.1, 1.6, .25))

# The camera goes with him at 7 tenths of his speed: he comes in left of the middle and leaves to the right
C.scene.frame_set(end // 2); cam, aim = camera([rig], around=38, above=7, lens=50, room=1.2)
for o in (cam, aim): x = o.location.x; key(o, 'location.x', (1, x - .35 * way), (end, x + .35 * way, 'linear'))
C.scene.frame_set(1); check()
