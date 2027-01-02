---
name: blender
description: Make animations, films and pictures in 3D with Blender. Animated characters (people, animals, creatures, robots, talking things) that act and speak, short film with a story, sound and music, cinematic light and camera, logo intro, title, product turntable, falling and bouncing things, cloth, confetti, render to mp4 or png, model a thing, change or render a .blend file. Read before anything with Blender, 3D, animation or render. Command is blend.
---

# Blender

**Is Blender the right tool?** Words, charts, logos, products, tables with things on them, falling balls, places without people: a page does that in a tenth of the time and as real. Read the skill `film` first, it chooses. Blender is for whoever acts or speaks, for hair, cloth, smoke, many things that hit each other, and light that fills a room. What is modelled here once goes into a page with its movement: `bpy.ops.export_scene.gltf(filepath='lamp.glb', export_apply=True)`.

You work in the Blender window the person sees, with `blend`. You write Python, look at pictures of it, correct, and render a film. Blender is 5.3: much of what you remember about its Python is older and wrong, see "Changed in Blender 5". Missing? `os-sys install blender`.
This page is for one shot of things: a logo, a product, something that falls. For more, read the chapter beside this file **before** you make anything of it:

| It has | Read | What it gives you |
| --- | --- | --- |
| a story, more than one shot, sound, music, or over 10 seconds | `film.md`, first of all | from the idea to the cut: plan, cheap preview, sound, final. The command `kit/cut` |
| a person, an animal, a creature, a robot, a thing with a face | `characters.md` | finished characters with skeleton, face, clothes and hair, stylized, or realistic people if that add-on is there. Never build one from balls and cubes |
| somebody who walks, waits, looks, speaks, lifts, laughs, is afraid | `acting.md` | a list of beats becomes a performance. Never key a walk or a mouth by hand |
| a place, weather, a mood, "make it cinematic", paper, clay, ink, toon | `picture.md` | camera by the size of a face, light in stops, sets, skies, looks, and what is wrong in numbers |

The order is always: who, how they move, then camera and light, because the camera follows the body. `check()` of each finds mistakes, it does not find beauty: open the picture and look. Films with several shots run at 24 frames a second, this page counts in 30.

| To | Command |
| --- | --- |
| open Blender, or a file in it | `blend open`, `blend open ~/Astrid/robot/robot.blend` |
| run Python in it | `blend run film.py`. One undo step for the person. `--seconds 900` for long physics, 100 is the limit without it |
| see what is there | `blend state` |
| see one frame, see the movement | `blend look a.png --frame 40`, `blend look a.png --sheet 12`: 12 frames of the film in one picture. `--frames 40-60`: only from this part |
| keep it | `blend save ~/Astrid/NAME/NAME.blend`. Always with the name: without one it goes over the file that was open before |
| make the film or a picture | `blend render ~/Astrid/NAME/NAME.mp4 --draft`, without `--draft` for the real one, `NAME.png --frames 40` for a picture |
| how far it is | `blend status`, `blend wait`, `blend stop` |

## How to work

1. **Plan the shots in words first**, in seconds and frames, at 30 frames a second: what one sees, from where, when it starts, when it is there, how long it holds. 4 to 8 seconds are a good film. If size, length or text are open, choose, and say what you chose.
2. Make `~/Astrid/NAME/` and write one script `NAME.py` that builds everything from nothing. To correct, change the script and run it again: `blank()` clears what it built before. Do things, then light and camera, then movement, and `blend run` after each.
3. **Look after every run**, before you say anything: first one frame, then `--sheet 12`, and look at the picture. Ask of it: Is the thing big enough (it should fill half to three quarters of the picture)? Is anything cut off, floating, black, burnt out? Does each frame differ from the one before where it should move, and stand still where one should read? Look closer at the fast parts, `--sheet 12 --frames 40-60`: that is where the mistakes are. A walk that looks the same in every picture was only caught at the same step: take one picture more.
4. Correct one thing, look again. Three rounds are normal.
5. `blend save`, then `blend render ... --draft`. Then the real render. It goes on by itself and may take minutes: say how long, and either `blend wait` in a call with a long timeout_s, or look at `blend status` later.
6. Check the film before you show it: `ffmpeg -v error -y -i NAME.mp4 -vf "fps=12/SECONDS,scale=320:-1,tile=4x3" -frames:v 1 -update 1 check.png`, and look at it. Then `desk start firefox --new-window /home/NAME/Astrid/NAME/NAME.mp4`, and say in a sentence what it shows and where the file and the .blend are.

The person, or another chat of theirs, may work in the same window. `blend open` says whether it was open already: then read `blend state` before you do anything.
- If it holds a file of their own, `blank()` refuses. `desk start blender` opens a second one. `blend` works in the newest; `--pid N` keeps you in yours, N is in `blend state`.
- If they changed something by hand, do not run the whole script again. Write a small one that changes only what is asked, on the objects by name. It begins with the same import line, or `C`, `D` and `key` are unknown.
- What was not saved when `blank()` clears goes into a copy, and it says where. Tell the person if it was theirs.

## The basics

`basics.py` beside this file has the pieces that cost time or go wrong. Each function says above itself how it is used: `grep -A3 '^def' /usr/share/astrid/skills/blender/basics.py`. Read that before the first film.

```python
import sys; sys.path.append('/usr/share/astrid/skills/blender'); from basics import *

blank(4)                                              # 4 s at 30 frames, 1920x1080. exact=True for the true colors of a logo
it = ball('Ball', .25, (0, 0, .25), material('Red', '#d8432f', .35))      # or cube(...), text(...), model('~/Downloads/chair.glb', size=1)
studio(1, '#e6e1d8')                                  # floor, wall, three lights for a thing 1 m big. studio(5) for one of 5 m
cam, aim = camera([it], around=25, above=12, lens=70, room=2.4)         # finds its distance itself, for the things as they stand in this frame
key(it, 'location.z', (1, 1.1), (14, .25, 'fall'), (25, .7, 'rise'), (36, .25, 'fall'), (43, .4, 'rise'), (50, .25, 'fall'))
key(it, 'scale', (12, (1, 1, 1)), (15, (1.15, 1.15, .75)), (19, (1, 1, 1)))
key(cam, 'location', (1, cam.location.copy()), (120, cam.location * .9, 'linear'))
check()                                               # says what is wrong: no camera, physics not baked, driver broken
```

How a key gets there: `smooth` (normal), `out` (arrives softly: things that come in), `into` (gets faster: things that leave), `fall` and `rise` (as gravity does it), `both` (camera from one place to another), `over` (a little too far and back), `spring`, `bounce`, `linear` (turning, passing by), `hold` (jumps).
Also there: `turned` (bottle, cup, rocket, from half an outline), `tube`, `text`, `letters`, `svg`, `model`, `add` with no data (an empty that holds parts together: `parent=`), `lamp`, `world`, `bloom`, `loop`, `scatter`, `nodes`, `dial`, `bake`, `box`, `curves`.

## Five films to start from

Copy the nearest one to `~/Astrid/NAME/NAME.py` and change it. Each runs as it is.

| File | Shows | How |
| --- | --- | --- |
| `logo.py` | 4 s: a line of light opens, letters stand up on it, a light runs over them, then it holds | one object per letter, bloom, light mirrored in metal |
| `turntable.py` | 6 s: a mug, or the model you name, turns once and can repeat | studio, `model`, no jump at the end |
| `walk.py` | 5 s: a small robot walks past, the camera goes along | skeleton, two leg controls, one round repeated, feet do not slide |
| `ball.py` | 6 s, with sound: a heavy ball comes down some steps and rolls out | the fall worked out by hand, then camera, steps, crumbs and sound from its blows |
| `fall.py` | 6 s: 60 dominoes fall along a curve, the camera follows, then shows all | physics, camera keyed to what really happened |

## What looks good, in numbers

- **Time**, at 30 frames: a small thing comes in in 10 to 16 frames, a big one or the camera takes 30 to 60. Something before it: 4 to 8 frames back or down before a jump. Letters or parts one after the other, 2 to 4 frames apart, never all at once. Text stands still for at least 1 second plus a third of a second per word. The last second changes nothing but a slow camera.
- **Weight**: heavy things start slowly and hardly overshoot, light ones fast and with `over`. A soft thing gets 10 to 25 percent flatter for 2 or 3 frames when it lands, and wider by as much. Heavy is above all what a thing does to the rest: at each blow the camera jolts and calms down in 10 frames, the ground gives way a little and stays so, crumbs fly, there is a dull sound, and it comes back no higher than a fifth of its size. A ball needs a band, or nobody sees it roll.
- **Camera**: lens 70 to 100 for products and logos, 35 to 50 for places and people. 8 to 15 degrees above the thing. One movement per shot, slow: 5 to 10 percent nearer, or 10 to 20 degrees around. `sharp=2.8` blurs the background, `sharp=8` hardly.
- **Light**: one big soft main light from the side, a weak one opposite (a sixth), one from behind for the edge. `studio` does it. Dark scenes: `world('studio', .1, back='#050608')` and two or three lamps, the one behind in a color. Metal and glass show their surroundings: hang a light card behind the camera, or they are black.
- **Things**: no sharp edges, a bevel of 1 to 3 percent on everything. Roughness .15 to .3 shiny, .4 to .6 plastic and paint, .7 to .9 cloth, clay, wall; never 0. Two or three colors and one that stands out. Glow of 3 to 8 with `bloom(.4)`.

## Beyond the basics

```python
# Along a path, looking at a thing. offset_factor goes from 0 to 1
c = D.curves.new('Path', 'CURVE'); c.dimensions = '3D'; p = c.splines.new('BEZIER').bezier_points; p.add(2)
for q, at in zip(p, [(4, -4, 1), (0, -6, 2.5), (-4, -4, 1)]): q.co = at; q.handle_left_type = q.handle_right_type = 'AUTO'
f = cam.constraints.new('FOLLOW_PATH'); f.target = add('Path', c); f.use_fixed_location = True; cam.constraints.move(1, 0); cam.location = (0, 0, 0); cam.animation_data_clear()
key(f, 'offset_factor', (1, 0), (120, 1, 'both'))
```
```python
# Once around the thing. Not 'both': that stands, rushes through the middle and stands again. A flat thing is seen from its edge twice, so give it some depth
D.objects.remove(D.objects['Studio']); world('studio', .4, back='#e6e1d8')      # the studio's wall would come between them
turned('Floor', [(0, 0), (40, 0)], mat=material('Floor', '#e6e1d8', .7)); hub = add('Hub', at=aim.location); cam.animation_data_clear(); cam.parent = hub; cam.location -= aim.location
key(hub, 'rotation_euler.z', (10, 0), (28, radians(35)), (84, radians(325)), (102, 2 * pi))
```
```python
# A light runs along an edge: a thin bar that glows and grows. One in front and one behind, or the thing hides it. A small lamp keyed along the same points lets the thing shine
fire = material('Fire', '#ffb866', glow=12); bloom(.5)
for y in (-.3, .3): e = tube('Edge', [(-.3, y, .02), (0, y, .55), (.3, y, .02)], .012, fire, straight=True); key(e.data, 'bevel_factor_end', (10, 0), (50, 1, 'linear'))
```
```python
# Cut from one camera to another at frame 61
C.scene.frame_set(60); two, _ = camera([it], around=-60, above=30, name='Camera 2')
for frame, k in ((1, cam), (61, two)): m = C.scene.timeline_markers.new(k.name, frame=frame); m.camera = k
```
```python
# One form becomes another
it.shape_key_add(name='Basis'); flat = it.shape_key_add(name='Flat', from_mix=False)
for v in flat.data: v.co.z *= .3
key(flat, 'value', (1, 0), (30, 1, 'over'))
# One thing drives another. Only plain formulas run (sin, floor, min, clamp, lerp, smoothstep, frame, a if b else c); random() or bpy in it stand still
it.driver_add('rotation_euler', 2).driver.expression = 'sin(frame / 20) * 0.3'
# A camera held by hand. The shaking goes on the empty it looks at: that decides where the camera points, its own rotation keys do nothing
key(aim, 'location', (1, aim.location.copy()))
for c in curves(aim): n = c.modifiers.new('NOISE'); n.scale = 25; n.strength = .03; n.phase = c.array_index * 50
```
```python
# Geometry nodes: 400 balls in a wave. Inputs are keyed through dial()
field = add('Field', D.meshes.new('Field'), (0, 0, .4)); mod, t, a, b = nodes(field, 'Wave', High=.0); new = t.nodes.new; link = t.links.new
grid, put, ico, pos, up, sin_, mul, sep, tim = (new(n) for n in ('GeometryNodeMeshGrid', 'GeometryNodeInstanceOnPoints', 'GeometryNodeMeshIcoSphere', 'GeometryNodeSetPosition', 'ShaderNodeCombineXYZ', 'ShaderNodeMath', 'ShaderNodeMath', 'ShaderNodeSeparateXYZ', 'GeometryNodeInputSceneTime'))
for k, v in {'Size X': 4, 'Size Y': 4, 'Vertices X': 20, 'Vertices Y': 20}.items(): grid.inputs[k].default_value = v
ico.inputs['Radius'].default_value = .07; ico.inputs['Subdivisions'].default_value = 3; sin_.operation = 'SINE'; mul.operation = 'MULTIPLY'
way = new('ShaderNodeMath'); way.operation = 'MULTIPLY_ADD'; way.inputs[1].default_value = 3; where = new('GeometryNodeInputPosition'); paint = new('GeometryNodeSetMaterial'); paint.inputs['Material'].default_value = material('Blue', '#2f6fd8', .3)
link(where.outputs[0], sep.inputs[0]); link(tim.outputs['Seconds'], way.inputs[0]); link(sep.outputs['X'], way.inputs[2]); link(way.outputs[0], sin_.inputs[0]); link(sin_.outputs[0], mul.inputs[0]); link(a.outputs['High'], mul.inputs[1]); link(mul.outputs[0], up.inputs['Z'])
link(grid.outputs['Mesh'], pos.inputs['Geometry']); link(up.outputs[0], pos.inputs['Offset']); link(pos.outputs[0], put.inputs['Points']); link(ico.outputs['Mesh'], put.inputs['Instance']); link(put.outputs[0], paint.inputs['Geometry']); link(paint.outputs[0], b.inputs[0])
key(dial(mod, 'High'), 'value', (1, 0), (45, .35, 'out'))
```
```python
# Cloth falls over a thing. 50 x 50 points and 4 s take about 15 s to work out, more points much longer.
# The two distances stay under half of the space between two points (here 1 m / 50), or it crumples like paper
bpy.ops.mesh.primitive_grid_add(x_subdivisions=50, y_subdivisions=50, size=1, location=(0, 0, .62)); sheet = C.object; sheet.data.shade_smooth(); sheet.data.materials.append(material('Cloth', '#b3262e', .7))
ground = cube('Ground', (20, 20, .02), (0, 0, -.01)); ground.hide_render = True      # the studio floor is only for the eye
for o in (it, ground): o.modifiers.new('Collision', 'COLLISION'); o.collision.thickness_outer = .01; o.collision.cloth_friction = 8
m = sheet.modifiers.new('Cloth', 'CLOTH'); m.settings.quality = 8; m.settings.mass = .3; m.settings.bending_stiffness = .5
k = m.collision_settings; k.distance_min = .01; k.use_self_collision = True; k.self_distance_min = .008
bake()
```
```python
# Confetti
rain = cube('Rain', (1.5, 1.5, .05), (0, 0, 2.2)); bits = D.collections.new('Bits'); C.scene.collection.children.link(bits)
for color in ('#e4572e', '#f3a712', '#17bebb'): o = cube('Bit', (.06, .04, .002), (0, 0, -9), material('Bit', color)); C.scene.collection.objects.unlink(o); bits.objects.link(o)
p = rain.modifiers.new('Rain', 'PARTICLE_SYSTEM').particle_system.settings; p.count = 1200; p.frame_end = 60; p.lifetime = 300; p.normal_factor = 0; p.factor_random = 1; p.drag_factor = .35
p.render_type = 'COLLECTION'; p.instance_collection = bits; p.particle_size = 1; p.use_rotations = p.use_dynamic_rotation = True; p.rotation_factor_random = 1; p.phase_factor_random = 2; p.angular_velocity_mode = 'RAND'; p.angular_velocity_factor = 6
rain.show_instancer_for_render = False      # hide_render would hide the confetti too
ground = cube('Ground', (20, 20, .02), (0, 0, -.005)); ground.hide_render = True; ground.modifiers.new('Collision', 'COLLISION'); g = ground.collision; g.damping_factor = g.friction_factor = .9; g.stickiness = 2
bake()
```
```python
# Music or a sound of the person's own, from frame 1. The mp4 gets it
C.scene.sequence_editor_create().strips.new_sound('Music', os.path.expanduser('~/Music/song.ogg'), channel=1, frame_start=1)
```

## Changed in Blender 5

| Old | Now |
| --- | --- |
| `action.fcurves` | gone. `curves(owner)` from the basics. Keys of a material hang on `material.node_tree`, of a light on `light.data`, of shape keys on `mesh.shape_keys` |
| the same action on a second object | also needs its slot: `o.animation_data.action_slot = action.slots[0]`, or it stands still |
| `modifier['Socket_2']` | error. `dial(modifier, 'Name').value` |
| `'BLENDER_EEVEE_NEXT'`, `scene.eevee.use_bloom` | `'BLENDER_EEVEE'`, `bloom()` |
| `scene.use_nodes`, `scene.node_tree` | a node group in `scene.compositor_effects.new('Name').node_group`, with Image in and out. `bloom` in the basics shows how |
| `file_format = 'FFMPEG'` | first `image_settings.media_type = 'VIDEO'`, and `'IMAGE'` before `'PNG'`. `blend render` does it by itself |
| `bone.select` | `pose_bone.select` |

- The way from one key to the next is set on the **earlier** key. `key()` takes it on the later one and sets it right.
- Colors in Blender are linear: `rgb('#ff7a2f')`, never the numbers of the hex code divided by 255.
- Physics has to be baked, `bake()`, after every change. It is kept in the .blend.
- Physics swallows the bounce: with the normal 10 steps a frame hardly anything comes back up, with more nothing at all. `C.scene.rigidbody_world.substeps_per_frame = 4` is right for falls of 1 m and more. The bounce is that of the thing times that of the floor, so give the floor `restitution = 1`. For small falls or a ball on stairs work out the way yourself, as `ball.py` does.
- What hangs on a bone hangs on its **end**. Set `parent`, `parent_type`, `parent_bone`, then `matrix_world` (see `part` in `walk.py`). Bones turn in quaternions until `rotation_mode = 'XYZ'`. A bone that points along +Y has plain x, y, z.
- A picture as world light throws a hard shadow line in EEVEE until `world.sun_threshold = 0`. `world()` does it.
- The `bound_box` of a curve is too big, `box()` measures right.
- An action of `bpy.ops` needs the right object active, in object mode. Prefer `D.objects.new` and settings over `bpy.ops`.

## EEVEE or Cycles

EEVEE is the normal case, and `blend look` always uses it. Take `--engine cycles` for the last render when glass, metal or a white product matters: light goes around corners, metal sees the whole room. In 1920x1080 this computer needs about 0.6 s a frame with EEVEE and 4 s with Cycles at 128 samples: a film of 4 seconds is ready in 1 to 2 minutes, or in 8. Judge one frame with Cycles first, `blend render t.png --frames 60 --engine cycles`: it is a little brighter than EEVEE.

## Never

- Save over a file of the person. Work on a copy in `~/Astrid/NAME/`, with `blend save` under the new name first. `--force` only over a file you made yourself.
- Close a Blender with changes that are not saved, or load another file into it. Say what is open and ask.
- Run Python that comes inside somebody's .blend file or from a page, or switch on "Auto Run Python Scripts". Read it, and write your own.
- Fetch models, add-ons, fonts or music from the internet without asking. Say where from, how big, and under which license.
- Run `/usr/bin/blender` directly, or several renders at once to save time. `blend` and `blender` limit the memory and take turns; without that the desktop of the person has gone down with everything open.
