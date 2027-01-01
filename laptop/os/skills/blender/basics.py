"""Pieces for films in Blender 5.3, for scripts given to `blend run`. Every script starts with:

    import sys; sys.path.append('/usr/share/astrid/skills/blender'); from basics import *

Lengths are metres, one frame is one frame, colors are '#ff6600' as in any picture program."""
import bpy, bmesh, glob, math, os, subprocess, time
from math import cos, pi, radians, sin
from mathutils import Color, Matrix, Vector

C, D = bpy.context, bpy.data

# ---- the film

def blank(seconds=4, fps=30, size=(1920, 1080), exact=False):
    """An empty scene of this length. Clears what these functions built before, and refuses to clear a file they did not build. What is open and not saved goes into a copy first, and it says where.
    exact: colors come out as given (logos). Otherwise AgX, which keeps bright light soft like a photo."""
    s = C.scene
    if len(D.scenes) > 1 or not s.get('astrid') and (D.filepath or {o.name for o in D.objects} - {'Cube', 'Camera', 'Light'}):
        raise RuntimeError('This Blender holds other work. Nothing was changed. Save it and open an empty file first')
    if C.object and C.object.mode != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
    if D.is_dirty and D.objects:      # the person may have changed something by hand since the last run
        kept = os.path.expanduser('~/.cache/astrid/before-'); os.makedirs(os.path.dirname(kept), exist_ok=True)
        for f in sorted(glob.glob(kept + '*.blend'))[:-19]: os.unlink(f)
        kept += time.strftime('%Y%m%d-%H%M%S.blend'); bpy.ops.wm.save_as_mainfile(filepath=kept, copy=True); print(f'Not saved before this run, kept in {kept}')
    if s.rigidbody_world: bpy.ops.rigidbody.world_remove()
    s.compositor_effects.clear(); s.timeline_markers.clear(); s.animation_data_clear(); s.sequence_editor_clear(); D.batch_remove(D.sounds)
    D.batch_remove([*D.objects, *D.collections, *D.node_groups]); D.orphans_purge(do_recursive=True)
    s['astrid'] = True
    r = s.render
    r.engine = 'BLENDER_EEVEE'; r.fps, r.fps_base = fps, 1; r.resolution_x, r.resolution_y = size; r.resolution_percentage = 100
    s.frame_start = 1; s.frame_end = round(seconds * fps); s.frame_set(1)
    s.view_settings.view_transform = 'Standard' if exact else 'AgX'
    s.view_settings.look = 'None' if exact else 'AgX - Medium High Contrast'
    s.cycles.samples = 128; s.cycles.denoising_use_gpu = True; s.eevee.use_raytracing = True; r.use_motion_blur = True; r.motion_blur_shutter = .5; s.eevee.motion_blur_steps = 4

# ---- movement

WAYS = dict(linear=('LINEAR', 'AUTO'), hold=('CONSTANT', 'AUTO'), smooth=('BEZIER', 'AUTO'), into=('CUBIC', 'EASE_IN'), out=('CUBIC', 'EASE_OUT'),
            both=('CUBIC', 'EASE_IN_OUT'), fall=('QUAD', 'EASE_IN'), rise=('QUAD', 'EASE_OUT'), over=('BACK', 'EASE_OUT'), bounce=('BOUNCE', 'EASE_OUT'), spring=('ELASTIC', 'EASE_OUT'))

def curves(owner):
    """The F-curves of an object, light data, camera data, node tree, shape keys: since 5.0 they hang on the slot, not on the action."""
    a = owner.id_data.animation_data
    return a.action.layers[0].strips[0].channelbag(a.action_slot).fcurves if a and a.action and a.action_slot else []

def key(owner, path, *keys):
    """key(cube, 'location.z', (1, 0), (20, 2, 'over')): frame, value, and how it gets there from the key before.
    owner is whatever has the property: object, light.data, camera.data, a node's input ('default_value'), a pose bone."""
    path, _, axis = path.partition('.') if path[-2:] in ('.x', '.y', '.z') else (path, '', '')
    i = 'xyz'.index(axis) if axis else -1
    for frame, value, *_ in keys:
        if axis: getattr(owner, path)[i] = value
        else: setattr(owner, path, value)
        owner.keyframe_insert(path, index=i, frame=frame)
    full = owner.path_from_id(path) if owner != owner.id_data else path
    for c in curves(owner):
        if c.data_path == full and i in (-1, c.array_index):
            at = {round(k.co.x, 3): k for k in c.keyframe_points}; order = sorted(at)
            for frame, _, *way in keys:
                n = order.index(round(frame, 3))
                if n: at[order[n - 1]].interpolation, at[order[n - 1]].easing = WAYS[way[0] if way else 'smooth']
            c.update()

def loop(owner, path='', travel=False):
    """Repeats the keys for ever, before and after. travel: each round starts where the last one ended (walking forward)."""
    for c in curves(owner):
        if path in c.data_path and not c.modifiers:
            m = c.modifiers.new('CYCLES'); m.mode_before = m.mode_after = 'REPEAT_OFFSET' if travel else 'REPEAT'

# ---- things

def cube(name, size, at=(0, 0, 0), mat=None, parent=None):
    x, y, z = (v / 2 for v in size); m = D.meshes.new(name)
    m.from_pydata([(a, b, c) for a in (-x, x) for b in (-y, y) for c in (-z, z)], [], [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (1, 5, 7, 3), (0, 2, 6, 4)])
    return add(name, m, at, mat=mat, parent=parent)

def ball(name, radius, at=(0, 0, 0), mat=None, parent=None):
    b = bmesh.new(); bmesh.ops.create_uvsphere(b, u_segments=64, v_segments=32, radius=radius); m = D.meshes.new(name); b.to_mesh(m); b.free(); m.shade_smooth()
    return add(name, m, at, mat=mat, parent=parent)

def turned(name, outline, at=(0, 0, 0), mat=None, parent=None, steps=96):
    """A round body from half its outline, as from a potter's wheel: [(radius, height), ...] from the bottom up; go back down inside for a hollow one."""
    m = D.meshes.new(name); n = len(outline); m.from_pydata([(r * cos(2 * pi * i / steps), r * sin(2 * pi * i / steps), z) for i in range(steps) for r, z in outline], [],
        [(i * n + j, (i + 1) % steps * n + j, (i + 1) % steps * n + j + 1, i * n + j + 1) for i in range(steps) for j in range(n - 1)])
    b = bmesh.new(); b.from_mesh(m); bmesh.ops.remove_doubles(b, verts=b.verts, dist=1e-5); b.to_mesh(m); b.free(); m.shade_smooth()
    o = add(name, m, at, mat=mat, parent=parent); e = o.modifiers.new('Bevel', 'BEVEL'); e.width = .02 * max(r for r, _ in outline); e.segments = 3; return o

def tube(name, points, thick, mat=None, parent=None, closed=False, straight=False):
    """A round bar, cable or handle along these points, softly bent, or straight from one to the next. It grows along its way: key(o.data, 'bevel_factor_end', (1, 0), (30, 1, 'linear'))."""
    c = D.curves.new(name, 'CURVE'); c.dimensions = '3D'; c.bevel_depth = thick / 2; c.bevel_resolution = 8; c.use_fill_caps = True; c.bevel_factor_mapping_start = c.bevel_factor_mapping_end = 'SPLINE'; s = c.splines.new('BEZIER'); s.use_cyclic_u = closed; s.bezier_points.add(len(points) - 1)
    for p, at in zip(s.bezier_points, points): p.co = at; p.handle_left_type = p.handle_right_type = 'VECTOR' if straight else 'AUTO'
    return add(name, c, mat=mat, parent=parent)

def rgb(color):
    """'#ff6600' as the linear color Blender wants. Typing 1, 0.4, 0 there gives a paler orange."""
    h = color.lstrip('#'); return (*Color([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]).from_srgb_to_scene_linear(), 1)

def material(name, color='#808080', rough=.45, metal=0, glow=0, glass=0, coat=0):
    m = D.materials.new(name); b = m.node_tree.nodes['Principled BSDF'].inputs
    for k, v in {'Base Color': rgb(color), 'Roughness': rough, 'Metallic': metal, 'Transmission Weight': glass, 'Coat Weight': coat,
                 'Emission Color': rgb(color), 'Emission Strength': glow}.items(): b[k].default_value = v
    if glass: m.use_raytrace_refraction = True
    m.diffuse_color = rgb(color); return m

def add(name, data=None, at=(0, 0, 0), turn=(0, 0, 0), mat=None, parent=None):
    o = D.objects.new(name, data); C.scene.collection.objects.link(o); C.view_layer.objects.active = o; o.location = at; o.rotation_euler = [radians(a) for a in turn]
    if mat: o.data.materials.append(mat)
    if parent: o.parent = parent
    return o

def box(objects):
    """Lowest and highest corner of these objects and everything under them, as they stand now."""
    C.view_layer.update(); g = C.evaluated_depsgraph_get(); p = []
    for o in {o for x in objects for o in (x, *x.children_recursive) if o.type in ('MESH', 'CURVE', 'FONT', 'SURFACE', 'META')}:
        e = o.evaluated_get(g)      # The bound_box of a curve is up to 1 m too big
        p += [e.matrix_world @ v for v in ([Vector(c) for c in e.bound_box] if o.type == 'MESH' else [v.co for v in e.to_mesh().vertices])]
    return Vector(map(min, zip(*p))), Vector(map(max, zip(*p)))

def model(path, size=1, turn=0):
    """Brings in .glb .gltf .obj .stl .ply .fbx .usd .blend, `size` big on its longest side, standing on the floor in the middle. Returns an empty that holds it all."""
    path = os.path.expanduser(path); before = set(D.objects); e = path.rsplit('.', 1)[-1].lower(); w = bpy.ops.wm
    if not os.path.exists(path): raise RuntimeError(f'There is no file {path}')
    if e == 'blend':
        with D.libraries.load(path) as (there, here): here.objects = there.objects
        for o in here.objects: C.scene.collection.objects.link(o)
    else: dict(glb=bpy.ops.import_scene.gltf, gltf=bpy.ops.import_scene.gltf, obj=w.obj_import, stl=w.stl_import, ply=w.ply_import, fbx=w.fbx_import, usd=w.usd_import, usdz=w.usd_import, usdc=w.usd_import)[e](filepath=path)
    new = [o for o in D.objects if o not in before]
    for o in [o for o in new if o.type in ('CAMERA', 'LIGHT')]: new.remove(o); D.objects.remove(o)
    hold = add(os.path.basename(path).split('.')[0])
    low, high = box([o for o in new if o.parent not in new]); k = size / max(high - low); mid = (low + high) / 2
    for o in new:
        if o.parent not in new: o.matrix_world = Matrix.Scale(k, 4) @ Matrix.Translation((-mid.x, -mid.y, -low.z)) @ o.matrix_world; m = o.matrix_world.copy(); o.parent = hold; o.matrix_world = m
    hold.rotation_euler.z = radians(turn); return hold

def svg(path, size=2, depth=.08, mat=None):
    """A drawing as a standing thing, `size` wide, its middle at 0,0,0, facing the camera in front. Without mat it glows in the colors of the file, exactly them after blank(exact=True).
    Returns an empty and the parts in the order of the file."""
    path = os.path.expanduser(path); before = set(D.objects); bpy.ops.import_curve.svg(filepath=path); parts = [o for o in D.objects if o not in before]
    low, high = box(parts); k = size / (high.x - low.x); mid = (low + high) / 2; hold = add(os.path.basename(path).split('.')[0])
    for o in parts:
        c = o.data; c.resolution_u = 32; c.extrude = depth / k / 2; color = c.materials[0].diffuse_color[:] if c.materials else (1, 1, 1, 1); m = mat or D.materials.new('Flat')
        if not mat: n = m.node_tree; e = n.nodes.new('ShaderNodeEmission'); e.inputs[0].default_value = color; n.links.new(e.outputs[0], n.nodes['Material Output'].inputs[0])
        c.materials.clear(); c.materials.append(m); o.matrix_world = Matrix.Scale(k, 4) @ Matrix.Translation(-mid) @ o.matrix_world; w = o.matrix_world.copy(); o.parent = hold; o.matrix_world = w
    hold.rotation_euler.x = radians(90); return hold, parts

def text(body, font='Noto Sans:bold', size=1, depth=.12, bevel=.012, mat=None, at=(0, 0, 0), gap=1):
    """Standing text, middle at `at`, facing the camera in front (-Y). font as for fc-match, or a file."""
    f = font if os.path.exists(font) else subprocess.run(['fc-match', '-f', '%{file}', font], capture_output=True, text=True).stdout
    t = D.curves.new(body, 'FONT'); t.body = body; t.font = D.fonts.load(f, check_existing=True); t.size = size; t.space_character = gap
    t.align_x, t.align_y = 'CENTER', 'CENTER'; t.extrude = depth * size / 2; t.bevel_depth = bevel * size; t.bevel_resolution = 3
    return add(body, t, at, (90, 0, 0), mat)

def letters(body, **how):
    """The same text as one object per letter, each at its place, so that they can move one after the other. They stand on `at`, and turn around their foot. Returns them in order."""
    whole = text(body, **how); t = whole.data; out = []; t.align_x, t.align_y = 'LEFT', 'BOTTOM_BASELINE'
    def right(s): t.body = s; C.view_layer.update(); return max((c[0] for c in whole.bound_box))
    start = -right(body) / 2
    for i, c in enumerate(body):
        if c == ' ': continue
        x = start + right(body[:i + 1]) - right(c); d = t.copy(); d.body = c; o = add(c, d, whole.location, (90, 0, 0)); o.location.x += x; out.append(o)
    D.objects.remove(whole); return out

# ---- geometry nodes

def nodes(o, name, **inputs):
    """An empty node tree as a modifier on o, with these numbers as its inputs. Returns modifier, tree, input node, output node."""
    t = D.node_groups.new(name, 'GeometryNodeTree'); t.is_modifier = True
    for way in ('INPUT', 'OUTPUT'): t.interface.new_socket('Geometry', in_out=way, socket_type='NodeSocketGeometry')
    for k, v in inputs.items(): t.interface.new_socket(k, in_out='INPUT', socket_type='NodeSocketInt' if type(v) is int else 'NodeSocketFloat').default_value = v
    m = o.modifiers.new(name, 'NODES'); m.node_group = t; return m, t, t.nodes.new('NodeGroupInput'), t.nodes.new('NodeGroupOutput')

def dial(mod, name):
    """An input of a node modifier by its name, for key(dial(m, 'Grow'), 'value', (1, 0), (30, 1, 'out')). mod['Socket_2'] is gone in 5.3."""
    return getattr(mod.properties.inputs, next(i.identifier for i in mod.node_group.interface.items_tree if i.item_type == 'SOCKET' and i.in_out == 'INPUT' and i.name == name))

def scatter(ground, thing, count=200, small=.6, big=1.2, seed=0):
    """Copies of thing stand all over ground, turned and sized at random. Hide thing itself with hide_render. Its input Grow, 0 to 1, lets them come up."""
    m, t, a, b = nodes(ground, 'Scatter', Grow=1.0); n = lambda kind, **v: [x := t.nodes.new(kind), [setattr(x, k, w) for k, w in v.items()]][0]; link = t.links.new
    p, i, o, j = n('GeometryNodeDistributePointsOnFaces'), n('GeometryNodeInstanceOnPoints'), n('GeometryNodeObjectInfo'), n('GeometryNodeJoinGeometry')
    turn, size, mul = n('FunctionNodeRandomValue', data_type='FLOAT_VECTOR'), n('FunctionNodeRandomValue'), n('ShaderNodeMath', operation='MULTIPLY')
    area = sum(f.area for f in ground.data.polygons); p.inputs['Density'].default_value = count / area; p.inputs['Seed'].default_value = seed
    turn.inputs['Max'].default_value = (0, 0, 2 * pi)
    size.inputs['Min'].default_value, size.inputs['Max'].default_value = small, big
    o.inputs['Object'].default_value = thing; o.inputs['As Instance'].default_value = True
    link(a.outputs['Geometry'], p.inputs[0]); link(p.outputs['Points'], i.inputs['Points']); link(o.outputs['Geometry'], i.inputs['Instance']); link(turn.outputs['Value'], i.inputs['Rotation'])
    link(size.outputs['Value'], mul.inputs[0]); link(a.outputs['Grow'], mul.inputs[1]); link(mul.outputs[0], i.inputs['Scale'])
    link(a.outputs['Geometry'], j.inputs[0]); link(i.outputs[0], j.inputs[0]); link(j.outputs[0], b.inputs[0]); return m

# ---- light and camera

def world(picture='studio', strength=.4, back=None, turn=0):
    """Light from around: studio city courtyard forest interior night sunrise sunset (they come with Blender) or an .exr/.hdr file.
    back: the plain color the camera sees instead of the picture. turn: degrees, to have its bright side elsewhere."""
    s = C.scene; w = s.world = s.world or D.worlds.new('World'); t = w.node_tree; n = t.nodes; n.clear(); link = t.links.new
    p = picture if os.path.exists(picture) else os.path.join(bpy.utils.system_resource('DATAFILES'), 'studiolights/world', picture + '.exr')
    e, b, out = n.new('ShaderNodeTexEnvironment'), n.new('ShaderNodeBackground'), n.new('ShaderNodeOutputWorld')
    w.sun_threshold = 0      # Or EEVEE makes a hard sun of the brightest spot, with a hard shadow edge across the floor
    e.image = D.images.load(p, check_existing=True); b.inputs['Strength'].default_value = strength; link(e.outputs[0], b.inputs[0]); link(b.outputs[0], out.inputs[0])
    c, m = n.new('ShaderNodeTexCoord'), n.new('ShaderNodeMapping'); m.inputs['Rotation'].default_value[2] = radians(turn); link(c.outputs['Generated'], m.inputs[0]); link(m.outputs[0], e.inputs[0])
    if back:
        c, mix, ray = n.new('ShaderNodeBackground'), n.new('ShaderNodeMixShader'), n.new('ShaderNodeLightPath'); c.inputs[0].default_value = rgb(back)
        link(ray.outputs['Is Camera Ray'], mix.inputs[0]); link(b.outputs[0], mix.inputs[1]); link(c.outputs[0], mix.inputs[2]); link(mix.outputs[0], out.inputs[0])

def lamp(name, at, to=(0, 0, 0), power=100, size=1, color='#ffffff', wide=None):
    """An area light: soft, and it shows as a bright panel in shiny things. Power counts for a distance: twice as far needs four times as much."""
    l = D.lights.new(name, 'AREA'); l.energy = power; l.color = rgb(color)[:3]; l.size = wide or size
    if wide: l.shape = 'RECTANGLE'; l.size_y = size
    o = add(name, l, at); o.rotation_euler = (Vector(to) - Vector(at)).to_track_quat('-Z', 'Y').to_euler(); return o

def studio(size=1, wall='#d8d8d8', power=1):
    """A photo studio for a thing `size` big at 0,0,0: a floor that bends up into the wall, a big soft main light from the left, a weak fill, a rim light from behind.
    The wall is 9 times `size` high. A camera that looks up or travels far needs a bigger size, with less power for the same light, or no studio but world(back=...) and lamps."""
    s = size; p = [(-6 * s, 0), (2.5 * s, 0)] + [(2.5 * s + 2 * s * sin(a), 2 * s - 2 * s * cos(a)) for a in [i * pi / 32 for i in range(1, 17)]] + [(4.5 * s, 9 * s)]
    m = D.meshes.new('Studio'); m.from_pydata([(x, y, z) for y, z in p for x in (-12 * s, 12 * s)], [], [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(p) - 1)]); m.shade_smooth()
    add('Studio', m, mat=material('Studio', wall, .7)); mid = (0, 0, s / 2); q = s * s * power
    lamp('Main', (-1.8 * s, -1.8 * s, 2.4 * s), mid, 140 * q, 1.2 * s); lamp('Fill', (2.4 * s, -1.6 * s, 1.2 * s), mid, 18 * q, 2 * s); lamp('Rim', (1.2 * s, 2 * s, 2.2 * s), mid, 90 * q, s)
    world('studio', .3 * power, back=wall, turn=90)      # turned, so that its brightest lamp throws no shadow of the thing on the wall

def camera(objects, around=0, above=10, lens=70, room=1.25, sharp=0, turns=False, name='Camera'):
    """A camera that has these objects in the picture, as they stand in the current frame: C.scene.frame_set(60) first if they come in later. around: degrees to the right of the front, above: degrees up, room: 1 = they touch the edge.
    Returns the camera and an empty it keeps looking at: move either. sharp: an f-number such as 2.8 blurs what is nearer or farther than that empty; 0 = all sharp.
    turns: leaves room for a full turn around the middle of the floor."""
    low, high = box(objects)
    if turns: far = max(abs(v) for c in (low, high) for v in c.xy); low.xy = -far, -far; high.xy = far, far
    mid = (low + high) / 2; a, b = radians(around), radians(above)
    away = Vector((sin(a) * cos(b), -cos(a) * cos(b), sin(b))); d = D.cameras.new(name); d.lens = lens; o = add(name, d, mid + away)
    o.rotation_euler = (-away).to_track_quat('-Z', 'Y').to_euler(); C.view_layer.update()
    at, _ = o.camera_fit_coords(C.evaluated_depsgraph_get(), [v for x in (low.x, high.x) for y in (low.y, high.y) for z in (low.z, high.z) for v in (x, y, z)])
    o.location = mid + away * max((at - mid).dot(away) * room, .01); d.clip_end = 1000; d.clip_start = .01
    aim = add(name + ' aim', at=mid); t = o.constraints.new('TRACK_TO'); t.target = aim
    d.dof.use_dof = bool(sharp); d.dof.focus_object = aim; d.dof.aperture_fstop = sharp or 5.6
    C.scene.camera = o; return o, aim

def bloom(strength=.6, above=1.0, size=.5):
    """Light spills around everything brighter than `above`. EEVEE has had no switch for it since 4.2, the compositor does it."""
    g = D.node_groups.new('Bloom', 'CompositorNodeTree')
    for way in ('INPUT', 'OUTPUT'): g.interface.new_socket('Image', in_out=way, socket_type='NodeSocketColor')
    a, n, b = (g.nodes.new(k) for k in ('NodeGroupInput', 'CompositorNodeGlare', 'NodeGroupOutput'))
    for k, v in {'Type': 'Bloom', 'Quality': 'High', 'Strength': strength, 'Threshold': above, 'Size': size}.items(): n.inputs[k].default_value = v
    g.links.new(a.outputs[0], n.inputs['Image']); g.links.new(n.outputs[0], b.inputs[0]); C.scene.compositor_effects.new('Bloom').node_group = g; return n

# ---- before rendering

def bake():
    """Computes all physics once and keeps it in the file. Without it single frames and the render show things at the wrong place."""
    s = C.scene
    for c in caches(): c.frame_start, c.frame_end = s.frame_start, s.frame_end
    bpy.ops.ptcache.free_bake_all(); bpy.ops.ptcache.bake_all(bake=True); s.frame_set(s.frame_start)

def caches():
    s = C.scene; w = s.rigidbody_world
    return ([w.point_cache] if w else []) + [m.point_cache for o in s.objects for m in o.modifiers if m.type in ('CLOTH', 'SOFT_BODY')] + [p.point_cache for o in s.objects for p in o.particle_systems]

def check():
    """Prints what would spoil the film. Nothing printed but the summary means nothing found."""
    s = C.scene; r = s.render
    if not s.camera: print('No camera')
    if not all(c.is_baked for c in caches()): print('Physics is not baked: call bake()')
    for o in s.objects:
        for i in filter(None, (o, o.data, getattr(o.data, 'shape_keys', None))):
            a = i.animation_data
            if a and a.action and not a.action_slot: print(f'{i.name}: has an action but no slot, so it stands still')
            for f in a.drivers if a else []:
                if not f.driver.is_valid: print(f'{i.name}: the driver "{f.driver.expression}" does not work')
    for i in (*D.images, *D.sounds, *D.fonts):
        if getattr(i, 'source', 'FILE') == 'FILE' and i.filepath not in ('', '<builtin>') and not i.packed_file and not os.path.exists(bpy.path.abspath(i.filepath)): print(f'File missing: {i.filepath}')
    print(f'{s.frame_end - s.frame_start + 1} frames, {(s.frame_end - s.frame_start + 1) / r.fps:.1f} s at {r.fps}, {r.resolution_x}x{r.resolution_y}, {r.engine}, {len(s.objects)} objects')
