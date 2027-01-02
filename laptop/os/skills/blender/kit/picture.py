"""picture.py: camera, light, sky, sets, air, materials, looks and a check, for Blender 5.3.

    import sys; sys.path.insert(0, "/usr/share/astrid/skills/blender/kit"); import picture as pic
    pic.quality("draft")
    pic.place("forest"); pic.sky(18.5)
    cam = pic.shot(hero, "MS", move="push_in", to="CU", frames=(1, 96))
    pic.light("golden", hero, cam); pic.look("film")
    pic.sheet("/tmp/a.png"); print(pic.check(hero))

One rule holds it together: ALL LIGHT IS COUNTED IN STOPS. At 0 stops a gray card in front of the
light is middle gray. +1 is twice the light, -1 half. The number sits in each light's own Exposure.
A subject is an armature with astrid_roles, any object, a list of them, or a point (x, y, z).
Characters look along -Y, the camera stands on their -Y side, sets are built towards +Y.
"""
import bpy, contextlib, json, math, os, random, time
import numpy as np
from mathutils import Vector, Matrix, Euler, Quaternion

PI = math.pi
_S = lambda: bpy.context.scene


# ------------------------------------------------------------------ small tools

def _one(word, table, what):
    """The entry a word stands for. A wrong word gets the list of the right ones, not a KeyError."""
    if isinstance(word, str) and isinstance(table, dict) and word in table:
        return table[word]
    if isinstance(word, str) and not isinstance(table, dict):
        for k in (word, word.lower(), word.upper()):
            if k in table:
                return k
    raise ValueError(f"{what} {word!r}? One of " + ", ".join(str(k) for k in table))


def _sub(sub):
    """Who is meant: an object, its name, a list of them, or a place (x, y, z)."""
    if isinstance(sub, str):
        if sub not in bpy.data.objects:
            raise ValueError(f"nobody is called {sub!r}. Characters: " + ", ".join(o.name for o in _S().objects if "astrid_roles" in o))
        return bpy.data.objects[sub]
    if isinstance(sub, bpy.types.Object):
        return sub
    if isinstance(sub, (list, tuple, Vector)) and len(sub):
        if not hasattr(sub[0], "__float__"):
            return [_sub(s) for s in sub]
        if len(sub) == 3:
            return tuple(float(q) for q in sub)
    raise ValueError(f"who is {sub!r}? An object, its name, a list of them or a place (x, y, z)")


def _rgb(c, a=1.0):
    """Any color as linear RGBA: "#c84b31" (as seen on the screen), 3200 (kelvin) or (r, g, b)."""
    if isinstance(c, str):
        h = c.lstrip("#")
        if len(h) != 6 or set(h.lower()) - set("0123456789abcdef"):
            raise ValueError(f"color {c!r}? Written '#c23a2b', a temperature like 3200, or (r, g, b)")
        v = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        return tuple(x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in v) + (a,)
    if isinstance(c, (int, float)):
        return _kelvin(c) + (a,)
    c = tuple(c)
    return c if len(c) == 4 else c + (a,)


def _kelvin(k):
    """Color of a glowing body with luminance 1 (close fit, good from 1000 to 20000 K)."""
    t = k / 100
    r = 255 if t <= 66 else 329.7 * (t - 60) ** -.1332
    g = 99.47 * math.log(t) - 161.12 if t <= 66 else 288.12 * (t - 60) ** -.0755
    b = 255 if t >= 66 else 0 if t <= 19 else 138.52 * math.log(t - 10) - 305.04
    v = [(max(0, min(255, x)) / 255) ** 2.2 for x in (r, g, b)]
    y = .2126 * v[0] + .7152 * v[1] + .0722 * v[2]
    return tuple(x / y for x in v)


def _mix(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def _coll(name, parent=None, clear=True):
    """A collection by name, emptied when it exists, so that a repeated call replaces its work. What somebody else put
    in there (objects without the mark "pic_made") moves up into the scene and stays."""
    c = bpy.data.collections.get(name)
    if c and clear:
        for ch in list(c.children):
            _coll(ch.name)
            bpy.data.collections.remove(ch)
        for o in list(c.objects):
            if len(o.users_collection) > 1:       # it lives elsewhere too: only let it go
                c.objects.unlink(o)
                continue
            if "pic_made" not in o:
                _S().collection.objects.link(o)
                c.objects.unlink(o)
                continue
            d, mods = o.data, [m.node_group for m in o.modifiers if m.type == "NODES" and m.node_group]
            for x in (o, d):
                if x and x.animation_data and x.users < 2:
                    _unkey(x)
            bpy.data.objects.remove(o)
            for x in [d] + mods:
                if x and x.users == 0:
                    bpy.data.batch_remove([x])
    if not c:
        c = bpy.data.collections.new(name)
    par = parent or _S().collection
    if c.name not in {x.name for x in _S().collection.children_recursive}:
        par.children.link(c)
    return c


def _obj(name, data, coll, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1)):
    o = bpy.data.objects.new(name, data)
    o.location, o.rotation_euler = loc, rot
    o.scale = (scale,) * 3 if isinstance(scale, (int, float)) else scale
    o["pic_made"] = name
    coll.objects.link(o)
    return o


def _mine(name):
    """An object of this file by its name, never one of the person that happens to be called the same."""
    return next((o for o in bpy.data.objects if o.get("pic_made") == name), None)


def _mesh(name, verts, faces, mat=None, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in np.asarray(verts, float).tolist()], [], [tuple(f) for f in faces])
    if smooth:
        me.shade_smooth()
    for m in (mat if isinstance(mat, (list, tuple)) else [mat]):
        if m:
            me.materials.append(m)
    me.validate()
    return me


def _grid(name, xs, ys, height, mat=None):
    """A sheet of land: xs and ys are the lines, height(X, Y) works on arrays."""
    X, Y = np.meshgrid(xs, ys)
    Z = height(X, Y)
    n, m = X.shape
    i = np.arange(n * m).reshape(n, m)
    f = np.stack([i[:-1, :-1], i[:-1, 1:], i[1:, 1:], i[1:, :-1]], -1).reshape(-1, 4)
    return _mesh(name, np.stack([X, Y, Z], -1).reshape(-1, 3), f.tolist(), mat)


def _lathe(name, profile, mat=None, n=32, wobble=0, seed=0, cap=True):
    """Turn a profile [(radius, z), ...] around Z."""
    rnd = random.Random(seed)
    v, f = [], []
    ph = rnd.random() * 9
    for r, z in profile:
        for k in range(n):
            a = 2 * PI * k / n
            q = r * (1 + wobble * math.sin(a * 3 + ph + z * 2.3) * .6 + wobble * math.sin(a * 7 + ph * 2 + z) * .4)
            v.append((q * math.cos(a), q * math.sin(a), z))
    for j in range(len(profile) - 1):
        for k in range(n):
            f.append((j * n + k, j * n + (k + 1) % n, (j + 1) * n + (k + 1) % n, (j + 1) * n + k))
    if cap:
        f.append(tuple(reversed(range(n))))
        f.append(tuple(range((len(profile) - 1) * n, len(profile) * n)))
    return _mesh(name, v, f, mat)


def _box(name, size, mat=None, bevel=0, seg=2):
    x, y, z = (s / 2 for s in size)
    v = [(-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z), (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)]
    f = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    def grain(me):                               # wood grows along the longest side, and no two boards are the same
        if mat and mat.get("pic_kind") == "wood":
            k = size.index(max(size))
            r = random.Random(me.name)
            off = [r.uniform(1, 9) for _ in range(3)]
            me.attributes.new("rest_position", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", [q.co[(k + 1 + i) % 3] + off[i] for q in me.vertices for i in range(3)])
        return me
    if not bevel:
        return grain(_mesh(name, v, f, mat, False))
    import bmesh
    me = _mesh(name, v, f, mat, False)
    b = bmesh.new()
    b.from_mesh(me)
    bmesh.ops.bevel(b, geom=b.edges[:], offset=bevel, segments=seg, affect="EDGES", profile=.6)
    b.to_mesh(me)
    b.free()
    me.shade_smooth()
    n = [Vector() for _ in me.vertices]          # the big faces decide the normals: flat stays flat, only the edge is round
    for q in me.polygons:
        for i in q.vertices:
            n[i] += q.normal * q.area ** 2
    me.normals_split_custom_set_from_vertices([tuple(q.normalized()) for q in n])
    return grain(me)


def _noise2(X, Y, seed=0, octaves=5, ridge=False, gain=.5):
    """Smooth value noise on arrays, 0..1. ridge=True gives crests as on mountains."""
    rng = np.random.default_rng(seed)
    P = rng.random((256, 256))
    out, amp, tot, w = np.zeros_like(X, float), 1.0, 0.0, 1.0
    for o in range(octaves):
        x, y = X * 2 ** o + 17.3 * o, Y * 2 ** o + 9.1 * o
        xi, yi = np.floor(x).astype(int), np.floor(y).astype(int)
        fx, fy = x - xi, y - yi
        fx, fy = fx ** 3 * (fx * (fx * 6 - 15) + 10), fy ** 3 * (fy * (fy * 6 - 15) + 10)
        g = lambda a, b: P[(xi + a) % 256, (yi + b) % 256]
        n = (g(0, 0) * (1 - fx) + g(1, 0) * fx) * (1 - fy) + (g(0, 1) * (1 - fx) + g(1, 1) * fx) * fy
        if ridge:
            n = (1 - np.abs(2 * n - 1)) ** 2 * w
            w = np.clip(n * 2.4, .22, 1)
        out, tot, amp = out + n * amp, tot + amp, amp * gain
    return out / tot


class _G:
    """Writes node trees in few words. g("ShaderNodeBump", Strength=.3) makes a node and returns it;
    values that are sockets or nodes become links, everything else a default. Inputs with the same name:
    give a list. Properties of the node: a dict as p."""

    def __init__(self, tree, clear=False):
        self.t = tree
        if clear:
            tree.nodes.clear()

    def __call__(self, kind, p=None, **inputs):
        n = self.t.nodes.new(kind)
        for k, v in (p or {}).items():
            setattr(n, k, v)
        for k, v in inputs.items():
            socks = [s for s in n.inputs if s.name.replace(" ", "_") == k]
            if not socks:
                raise KeyError(f"{kind} has no input {k}: {[s.name for s in n.inputs]}")
            live = [s for s in socks if s.enabled] or socks
            for s, x in zip(live, v if isinstance(v, list) else [v]):
                self.put(s, x)
        return n

    def put(self, sock, x):
        if isinstance(x, bpy.types.Node):
            x = next(o for o in x.outputs if o.enabled)
        if isinstance(x, bpy.types.NodeSocket):
            self.t.links.new(x, sock)
        elif x is not None:
            if sock.type == "RGBA" and not isinstance(x, (bpy.types.bpy_prop_array,)):
                x = (x, x, x, 1) if isinstance(x, (int, float)) and x < 500 else _rgb(x)
            sock.default_value = x

    def m(self, op, a, b=0.0, c=0.0, clamp=False):
        n = self.t.nodes.new("ShaderNodeMath")
        n.operation, n.use_clamp = op, clamp
        for s, x in zip(n.inputs, (a, b, c)):
            self.put(s, x)
        return n.outputs[0]

    def v(self, op, a, b=(0, 0, 0), scale=1.0, out=0):
        n = self.t.nodes.new("ShaderNodeVectorMath")
        n.operation = op
        self.put(n.inputs[0], a)
        self.put(n.inputs[1], b)
        self.put(n.inputs[3], scale)
        return n.outputs[out]

    def mix(self, f, a, b, mode="MIX"):
        n = self.t.nodes.new("ShaderNodeMix")
        n.data_type, n.blend_type = "RGBA", mode
        for i, x in ((0, f), (6, a), (7, b)):
            self.put(n.inputs[i], x)
        return n.outputs[2]

    def ramp(self, f, stops, mode="LINEAR"):
        """stops: [(position, color), ...]"""
        n = self.t.nodes.new("ShaderNodeValToRGB")
        r = n.color_ramp
        r.interpolation = mode
        while len(r.elements) < len(stops):
            r.elements.new(.5)
        for e, (pos, _) in zip(r.elements, stops):
            e.position = pos
        for e, (_, col) in zip(r.elements, stops):
            e.color = _rgb(col) if not isinstance(col, float) else (col, col, col, 1)
        self.put(n.inputs[0], f)
        return n.outputs[0]

    def range(self, x, a, b, c=0.0, d=1.0, smooth=True):
        n = self.t.nodes.new("ShaderNodeMapRange")
        n.interpolation_type = "SMOOTHSTEP" if smooth else "LINEAR"
        for s, q in zip(n.inputs[:5], (x, a, b, c, d)):
            self.put(s, q)
        return n.outputs[0]

    def noise(self, vec, scale=5.0, detail=3.0, rough=.5, dist=0.0, dim="3D", w=0.0, color=False):
        n = self("ShaderNodeTexNoise", {"noise_dimensions": dim}, Scale=scale, Detail=detail, Roughness=rough, Distortion=dist)
        if vec is not None:
            self.put(n.inputs["Vector"], vec)
        if "4" in dim:
            self.put(n.inputs["W"], w)
        return n.outputs[1 if color else 0]

    def tidy(self):
        """Lay the nodes out in columns, so that a person can read the tree."""
        depth, todo = {}, [n for n in self.t.nodes if not any(o.is_linked for o in n.outputs)]
        for n in todo:
            depth[n] = 0
        links = {}
        for l in self.t.links:
            links.setdefault(l.to_node, []).append(l.from_node)
        for _ in range(60):
            nxt = []
            for n in todo:
                for q in links.get(n, []):
                    if depth.get(q, -1) < depth[n] + 1:
                        depth[q] = depth[n] + 1
                        nxt.append(q)
            if not nxt:
                break
            todo = nxt
        rows = {}
        for n, d in depth.items():
            n.location = (-230 * d, -rows.get(d, 0))
            rows[d] = rows.get(d, 0) + 190
        return self


def _curves(owner):
    """The fcurves of an object or data block (slotted actions of Blender 5)."""
    from bpy_extras import anim_utils
    ad = owner.animation_data
    if not ad or not ad.action:
        return []
    cb = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)
    return cb.fcurves if cb else []


def _secs(owner, path="default_value", k=1):
    """A driver that counts seconds, at the frame rate the scene has now."""
    r = _S().render
    owner.driver_add(path).driver.expression = f"frame / {r.fps / r.fps_base:g} * {k}"


def _unkey(owner):
    """Takes the animation off, and with it an action that nobody else uses."""
    a = owner.animation_data and owner.animation_data.action
    owner.animation_data_clear()
    if a and not a.users:
        bpy.data.actions.remove(a)


def _key(owner, path, frame, value=None, how=None, index=-1):
    if value is not None:
        if index >= 0:
            getattr(owner, path)[index] = value
        else:
            setattr(owner, path, value)
    owner.keyframe_insert(path, frame=frame, index=index)
    if how:
        for c in _curves(owner):
            if c.data_path == path:
                for k in c.keyframe_points:
                    if abs(k.co.x - frame) < .01:
                        k.interpolation = how


# ------------------------------------------------------------------ measuring a subject

def _role(rig, role):
    r = rig.get("astrid_roles")
    b = json.loads(r).get(role) if r else None
    return rig.pose.bones.get(b) if b else None


def _parts(sub):
    """All objects that belong to a subject: the thing, what hangs on it, what it deforms."""
    if isinstance(sub, (list, tuple)) and sub and not isinstance(sub[0], (int, float)):
        return [p for s in sub for p in _parts(s)]
    if not isinstance(sub, bpy.types.Object):
        return []
    out = [sub] + list(sub.children_recursive)
    if sub.type == "ARMATURE":
        for o in _S().objects:
            if o not in out and any(m.type == "ARMATURE" and m.object == sub for m in o.modifiers):
                out += [o] + list(o.children_recursive)
    return list(dict.fromkeys(o for o in out if o.type not in {"LIGHT", "CAMERA"}))


_SEEN = {}


def _head_local(rig):
    """Where eyes, chin, crown and face front sit in the space of the head bone. Read from the shape keys
    (blink moves lids: that is where the eyes are; AA moves the jaw: that is the chin), so it fits any head."""
    head = _role(rig, "head")
    face = bpy.data.objects.get(rig.get("astrid_faces", "") or "")
    tag = (rig.session_uid, face.data.session_uid if face and face.data else 0, round(rig.get("astrid_height", 0), 4))
    if tag in _SEEN:
        return _SEEN[tag]
    H = float(rig.get("astrid_height", 1.7))
    inv = (head.bone.matrix_local).inverted() if head else Matrix()
    rigi = rig.matrix_world.inverted()
    if not head:
        r = {"L": Vector((.03 * H, -.08 * H, .93 * H)), "R": Vector((-.03 * H, -.08 * H, .93 * H)), "chin": Vector((0, -.07 * H, .87 * H)),
             "crown": Vector((0, 0, H)), "wide": .1 * H, "deep": .12 * H, "fwd": Vector((0, -1, 0))}
        return r
    names = {b.name for b in [head.bone] + list(head.bone.children_recursive)}
    pts = []
    for o in _parts(rig):
        if o.type != "MESH" or o.hide_render or len(o.data.vertices) == 0:
            continue
        M = rigi @ o.matrix_world
        co = np.empty(len(o.data.vertices) * 3, "f")
        o.data.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        if o.parent_type == "BONE" and o.parent == rig:
            keep = np.full(len(co), o.parent_bone in names)
            M = rig.data.bones[o.parent_bone].matrix_local @ rig.pose.bones[o.parent_bone].matrix.inverted() @ M if keep.any() else M
        else:
            ids = {g.index for g in o.vertex_groups if g.name in names}
            keep = np.array([sum(g.weight for g in v.groups if g.group in ids) > .5 * max(1e-6, sum(g.weight for g in v.groups)) and len(v.groups) > 0
                             for v in o.data.vertices]) if ids else np.zeros(len(co), bool)
        if keep.any():
            pts.append(co[keep] @ np.array(M.to_3x3()).T + np.array(M.translation))
    P = np.concatenate(pts) if pts else np.array([head.bone.head_local, head.bone.tail_local])
    r = {}
    if face and face.type == "MESH" and face.data.shape_keys:
        kb = face.data.shape_keys.key_blocks
        M = rigi @ face.matrix_world

        def moved(name, share=.35):
            k = kb.get(name)
            if not k:
                return None
            n = len(face.data.vertices)
            a, b = np.empty(n * 3, "f"), np.empty(n * 3, "f")
            k.data.foreach_get("co", a)
            (k.relative_key or kb[0]).data.foreach_get("co", b)
            a, b = a.reshape(-1, 3), b.reshape(-1, 3)
            d = np.linalg.norm(a - b, axis=1)
            if d.max() < 1e-5:
                return None
            q = d > share * d.max()
            return a[q], b[q]
        for s in "LR":
            q = moved("blink." + s)
            if q:
                allp = np.concatenate(q)
                c = (allp.min(0) + allp.max(0)) / 2
                c[1] = allp[:, 1].min() if abs(M.to_3x3() @ Vector((0, 1, 0)) @ Vector((0, 1, 0))) > .5 else c[1]
                r[s] = M @ Vector(c)
        q = moved("AA", .5)
        if q:
            w = [M @ Vector(p) for p in q[1]]
            r["chin"] = min(w, key=lambda p: p.z)
    lo, hi = np.percentile(P[:, 2], 2), P[:, 2].max()
    mid = np.median(P[:, 0])
    if "L" not in r or "R" not in r:
        ey = lo + .52 * (hi - lo)
        fr = np.percentile(P[:, 1], 1)
        w = .22 * (np.percentile(P[:, 0], 98) - np.percentile(P[:, 0], 2))
        r["L"], r["R"] = Vector((mid + w, fr, ey)), Vector((mid - w, fr, ey))
    eye = (r["L"] + r["R"]) / 2
    if "chin" not in r or eye.z - r["chin"].z < .05 * (hi - lo):
        r["chin"] = Vector((mid, eye.y, min(lo, eye.z - .15 * (hi - lo))))
    down = eye.z - r["chin"].z
    band = np.abs(P[:, 2] - eye.z) < .8 * down
    B = P[band] if band.sum() > 8 else P
    r["wide"] = float(np.percentile(B[:, 0], 98) - np.percentile(B[:, 0], 2))
    r["deep"] = float(np.percentile(B[:, 1], 98) - np.percentile(B[:, 1], 2))
    r["crown"] = Vector((mid, eye.y + r["deep"] * .4, min(hi, eye.z + 1.7 * down)))
    r["tip"] = Vector((mid, eye.y + r["deep"] * .4, hi))
    r = {k: (inv @ v if isinstance(v, Vector) else v) for k, v in r.items()}
    r["fwd"] = inv.to_3x3() @ Vector((0, -1, 0))
    _SEEN[tag] = r
    return r


def measure(sub, frame=None):
    """What a camera needs to know: eyes, face direction, chin, crown, chest, hips, knees, feet, in world space."""
    sc, sub = _S(), _sub(sub)
    if frame is not None:                          # always: values set by hand since the last frame change are not what will be rendered
        sc.frame_set(int(frame), subframe=frame - int(frame))
    else:
        bpy.context.view_layer.update()
    if isinstance(sub, (list, tuple)) and isinstance(sub[0], (int, float)):
        p = Vector(sub)
        return dict(kind="point", eyes=p, L=p, R=p, crown=p + Vector((0, 0, .5)), chin=p - Vector((0, 0, .5)), chest=p - Vector((0, 0, .5)),
                    hips=p - Vector((0, 0, .5)), knees=p - Vector((0, 0, .5)), feet=p - Vector((0, 0, .5)), top=p + Vector((0, 0, .5)),
                    fwd=Vector((0, -1, 0)), wide=1, deep=1, face=1, box=[p])
    if isinstance(sub, (list, tuple)):
        ms = [measure(s) for s in sub]
        eyes = sum((m["eyes"] for m in ms), Vector()) / len(ms)
        lo = lambda k: Vector((eyes.x, eyes.y, min(m[k].z for m in ms)))
        a, b = ms[0]["eyes"], ms[-1]["eyes"]
        n = (b - a).cross(Vector((0, 0, 1))).normalized() if (b - a).length > 1e-4 else Vector((0, -1, 0))
        return dict(kind="group", eyes=eyes, L=a, R=b, crown=Vector((eyes.x, eyes.y, max(m["crown"].z for m in ms))),
                    top=Vector((eyes.x, eyes.y, max(m["top"].z for m in ms))), chin=lo("chin"), chest=lo("chest"), hips=lo("hips"),
                    knees=lo("knees"), feet=lo("feet"), fwd=n, wide=max(m["wide"] for m in ms), deep=max(m["deep"] for m in ms),
                    face=max(m["face"] for m in ms), box=[p for m in ms for p in m["box"]], members=ms)
    dg = bpy.context.evaluated_depsgraph_get()
    lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
    for o in _parts(sub):
        if o.type in {"MESH", "CURVE", "CURVES", "FONT", "META", "SURFACE", "GREASEPENCIL"} and not o.hide_render:
            e = o.evaluated_get(dg)
            for c in e.bound_box:
                w = e.matrix_world @ Vector(c)
                lo, hi = Vector(map(min, lo, w)), Vector(map(max, hi, w))
    if lo.x > hi.x:
        lo, hi = sub.matrix_world.translation - Vector((.5,) * 3), sub.matrix_world.translation + Vector((.5,) * 3)
    box = [Vector((x, y, z)) for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z)]
    mid = (lo + hi) / 2
    at = lambda z: Vector((mid.x, mid.y, z))
    if sub.type != "ARMATURE":
        s = hi.z - lo.z
        return dict(kind="thing", eyes=mid, L=mid, R=mid, crown=at(hi.z), top=at(hi.z), chin=at(lo.z), chest=at(lo.z), hips=at(lo.z), knees=at(lo.z),
                    feet=at(lo.z), fwd=(sub.matrix_world.to_3x3() @ Vector((0, -1, 0))).normalized(), wide=hi.x - lo.x, deep=hi.y - lo.y, face=s, box=box)
    h, head = _head_local(sub), _role(sub, "head")
    M = sub.matrix_world @ (head.matrix if head else Matrix())
    g = {k: M @ h[k] for k in ("L", "R", "chin", "crown")}
    g["tip"] = M @ h.get("tip", h["crown"])
    eyes = (g["L"] + g["R"]) / 2
    H = float(sub.get("astrid_height", hi.z - lo.z)) * sub.matrix_world.to_scale().z
    pos = lambda r, f: (sub.matrix_world @ _role(sub, r).matrix).translation if _role(sub, r) else Vector((eyes.x, eyes.y, sub.matrix_world.translation.z + f * H))
    hips, feet = pos("hips", .5), Vector((mid.x, mid.y, lo.z))
    chest = pos("chest", .68)
    k = M.to_scale().z
    return dict(kind="character", eyes=eyes, L=g["L"], R=g["R"], chin=g["chin"], crown=g["crown"], top=Vector((eyes.x, eyes.y, max(g["tip"].z, g["crown"].z))),
                chest=chest, hips=hips, knees=hips.lerp(feet, .5), feet=feet, fwd=(M.to_3x3() @ h["fwd"]).normalized(),
                wide=h["wide"] * k, deep=h["deep"] * k, face=(g["crown"] - g["chin"]).length, box=box, height=H)


def anchor(sub, name=None):
    """An empty that rides on the eyes: to focus on, to aim at, to hang light on. One per character."""
    sub = _sub(sub)
    n = name or f"pic.eyes.{sub.name}" if isinstance(sub, bpy.types.Object) else "pic.eyes.point"
    e = bpy.data.objects.get(n)
    m = measure(sub)
    if not e:
        e = _obj(n, None, _coll("pic.helpers", clear=False))
        e.empty_display_size = max(.02, m["face"] * .3)
        e.empty_display_type = "SPHERE"
        e.hide_render = True
    head = _role(sub, "head") if isinstance(sub, bpy.types.Object) and sub.type == "ARMATURE" else None
    if head:
        e.parent, e.parent_type, e.parent_bone = sub, "BONE", head.name
    elif isinstance(sub, bpy.types.Object):
        e.parent = sub
    e.matrix_world = Matrix.Translation(m["eyes"])
    bpy.context.view_layer.update()
    return e


# ------------------------------------------------------------------ the camera

# size: (lowest thing in the frame, room over the head, room under it, lens, blur of the far background in frame heights)
SIZES = {
    "ECU": ("nose", -.16, 0, 100, .060),   # eyes: a decision, a tear
    "CU": ("neck", .05, 0, 75, .050),      # the face: what somebody feels
    "MCU": ("chest", .09, 0, 60, .036),    # face and shoulders: talking
    "MS": ("hips", .11, 0, 50, .022),      # to the hips: hands join in
    "MWS": ("knees", .10, 0, 42, .013),    # to the knees: walk and talk
    "WS": ("feet", .13, .09, 35, .006),    # all of the body: action, comedy
    "EWS": ("feet", .46, .16, 28, .0),     # small in the place: where are we
    "XWS": ("feet", .56, .30, 24, .0),     # a dot: alone
}
SIZE_ORDER = ["ECU", "CU", "MCU", "MS", "MWS", "WS", "EWS", "XWS"]
ANGLES = {"front": 0, "slight": 18, "three_quarter": 38, "profile": 88, "back_three_quarter": 140, "back": 178}
MOVES = ["push_in", "pull_out", "dolly", "crane_up", "crane_down", "orbit", "zoom", "vertigo", "drift", "follow", "pan", "static"]
HEIGHTS = {"worm": -34, "low": -15, "eye": 0, "high": 18, "top": 62, "bird": 85}


def _sensor(cam=None):
    r = _S().render
    a = r.resolution_x * r.pixel_aspect_x / (r.resolution_y * r.pixel_aspect_y)
    w = cam.data.sensor_width if cam else 36.0
    return (w, w / a, a) if a >= 1 else (w * a, w, a)


def project(p, M, lens):
    """World point -> (u, v, distance): 0..1 from left and from below."""
    sw, sh, _ = _sensor()
    q = M.inverted() @ Vector(p)
    d = max(1e-6, -q.z)
    return .5 + q.x / d * lens / sw, .5 + q.y / d * lens / sh, -q.z


def _look(pos, direction, roll=0.0):
    q = direction.to_track_quat("-Z", "Y")
    return Matrix.Translation(pos) @ (q.to_matrix() @ Matrix.Rotation(roll, 3, "Z")).to_4x4()


def _solve(m, size, lens, az, el, at, side_dir, roll=0.0, dist=None, tight=1.0, ground=None):
    """Find the camera that puts this subject at this size at this place. Returns matrix, distance, lens."""
    sw, sh, asp = _sensor()
    low, head, foot, _, _ = SIZES[size]
    eye, down = m["eyes"], (m["eyes"] - m["chin"]).length
    big = m["kind"] != "character" and m["kind"] != "group"
    if big:                       # things: fill the frame by the same steps as a face would
        fill = {"ECU": 2.2, "CU": .92, "MCU": .74, "MS": .56, "MWS": .42, "WS": .34, "EWS": .16, "XWS": .06}[size]
        top, bot, vt, vb = m["top"], m["feet"], .5 + fill / 2, .5 - fill / 2
    else:
        top = m["crown"] if size in {"ECU", "CU"} else m["top"]
        if size == "MCU":
            top = m["crown"].lerp(m["top"], .5)
        bot = {"nose": eye - Vector((0, 0, down * .62)), "neck": m["chin"] - Vector((0, 0, down * .42)),
               "chest": m["chin"].lerp(m["hips"], .42) if m["chest"].z > m["chin"].z - .7 * down else m["chest"],
               "hips": m["hips"], "knees": m["knees"], "feet": m["feet"]}[low]
        if size in {"MCU", "MS"} and bot.z > m["chin"].z - down * (1.0 if size == "MCU" else 1.9):
            bot = m["chin"] - Vector((0, 0, down * (1.0 if size == "MCU" else 1.9)))
        if m["kind"] == "character" and size not in {"WS", "EWS", "XWS"}:   # measured at the depth of the eyes, also when bent
            bot = Vector((eye.x, eye.y, bot.z))
        vt, vb = 1 - head, foot
        if size == "ECU":
            top = eye + Vector((0, 0, down * .55))
            vt, vb = 1.02, -.02
    span = max(.01, (top - bot).length)
    if tight > 1 and not big:                 # closer: the room over the head stays, the feet go
        vb = vt - (vt - vb) * tight
        tight = 1.0
    want = (vt - vb) * tight
    vc = (vt + vb) / 2
    f = side_dir.copy()
    f.z = 0
    f = f.normalized() if f.length > 1e-4 else Vector((0, -1, 0))
    d = Matrix.Rotation(math.radians(az), 3, "Z") @ f
    e = math.radians(el)
    d = Vector((d.x * math.cos(e), d.y * math.cos(e), math.sin(e)))
    mid = (top + bot) / 2
    D = dist or span * math.cos(e * .8) * lens / (sh * want)
    ua = at[0] if at and at[0] is not None else .5
    va = at[1] if at and len(at) > 1 and at[1] is not None else None
    aim_u, aim_v = 0.0, 0.0
    for _ in range(40):
        pos = eye + d * D
        if ground is not None and pos.z < ground + .04 * span:
            pos.z = ground + .04 * span
        view = (mid - pos).normalized() if abs(el) > 40 else (Vector((eye.x, eye.y, pos.z if abs(el) < 1 else mid.z)) - pos).normalized()
        M = _look(pos, view)
        M = M @ (Matrix.Rotation(aim_u, 4, "Y") @ Matrix.Rotation(aim_v, 4, "X"))
        ut, vT, _ = project(top, M, lens)
        _, vB, _ = project(bot, M, lens)
        ue, ve, dep = project(eye, M, lens)
        s = abs(vT - vB)
        if dist is None and abs(el) <= 50:
            D *= 1 + .8 * (max(.02, s) / want - 1)
        elif dist is not None:
            lens *= 1 - .7 * (s / want - 1) if s > 1e-4 else 1
            lens = max(8, min(400, lens))
        aim_u += math.atan((ua - ue) * sw / lens) * .9
        cur = ve if va is not None else ((vT + vB) / 2 if abs(el) <= 50 else ve)
        goal = va if va is not None else (vc if abs(el) <= 50 else .5)
        aim_v -= math.atan((goal - cur) * sh / lens) * .9
    # nothing important may leave at the sides
    if m["kind"] in {"thing", "group"} and dist is None:
        us = [project(p, M, lens)[0] for p in (m["box"] if m["kind"] == "thing" or size in {"WS", "EWS", "XWS", "MWS"} else [m["L"], m["R"]])]
        pad = .04 if m["kind"] == "thing" else .10
        over = max((.5 - min(us)) / (.5 - pad), (max(us) - .5) / (.5 - pad))
        if over > 1 and tight > .15 and size != "ECU":
            return _solve(m, size, lens, az, el, at, side_dir, roll, None, tight / over, ground)
    if roll:
        M = M @ Matrix.Rotation(math.radians(roll), 4, "Z")
    return M, (Vector(M.translation) - eye).length, lens


def _stop_for(blur, lens, dist, deep, scale=1.0):
    """The f-stop that melts the far background by "blur" of the frame height and still keeps the head sharp."""
    sh = _sensor()[1]
    f, d = lens / 1000, max(.02, dist)
    N = f * f / max(1e-9, blur * sh / 1000 * max(1e-3, d - f)) if blur > 0 else 64
    near = max(.01, deep * .5)              # nose to ear stays under .5 % of the frame height
    c = lambda n: f * f / n * near / max(1e-3, (d - near) * (d - f)) / (sh / 1000)
    return max(.01, min(64, max(N, c(1.0) / .005)))


def line(a, b, side=None):
    """The line of action between two characters (or places). All following shots stay on one side of it.
    side: "near" (the camera is on the -Y side, default) or "far"."""
    A, B = measure(a)["eyes"], measure(b)["eyes"]
    n = (B - A).cross(Vector((0, 0, 1)))
    n.z = 0
    n.normalize()
    if (n.y > 0) != (side == "far"):
        n = -n
    _S()["pic_line"] = [A.x, A.y, B.x, B.y, n.x, n.y]
    return n


def _line_side(p):
    q = _S().get("pic_line")
    return None if not q else (p[0] - q[0]) * q[4] + (p[1] - q[1]) * q[5]


def shot(sub, size="MCU", lens=None, angle="three_quarter", height="eye", at=None, move=None, to=None, frames=None,
         over=None, side=None, amount=1.0, ease="smooth", hold=None, handheld=0.0, blur=None, fstop=None, roll=0.0,
         name=None, focus=None, mark=True):
    """A camera on a subject, framed by its real size. Repeating a call with the same name replaces the shot.

    size    ECU CU MCU MS MWS WS EWS XWS     angle   front slight three_quarter profile back.. or degrees (+ = its left side)
    height  worm low eye high top or degrees over the eyes      at  "left" "right" "center" or (u, v) of the eyes; default: look room
    move    push_in pull_out dolly crane_up crane_down orbit zoom vertigo drift follow pan; to=SIZE sets where it ends
    over    the other one: shoot over the shoulder; over=x, size="POV" looks through the eyes of x
    frames  (first, last). Binds the camera to a marker, so that the timeline cuts by itself.
    blur    how much the far background melts, in frame heights (.05 is a lot); fstop overrules it
    handheld 0..1  1 is a nervous reporter, .25 a living camera"""
    sc = _S()
    f0, f1 = frames or (sc.frame_current, None)
    sub, over = _sub(sub), _sub(over) if over is not None else None
    if f1 is not None and f1 < f0:
        f0, f1 = f1, f0
        frames = (f0, f1)
    name = name or f"shot.{f0:04d}"
    pov = str(size).upper() == "POV"
    size, to = "MCU" if pov else _one(size, SIZE_ORDER, "size"), to and _one(to, SIZE_ORDER, "to")
    if move:
        move = _one(move, MOVES, "move")
    if (move or to) and not frames:
        raise ValueError("a move needs its time: frames=(first, last)")
    m = measure(sub, f0)
    subs = sub if isinstance(sub, (list, tuple)) and not isinstance(sub[0], (int, float)) else [sub]
    lens = lens or SIZES[size][3]
    az = _one(angle, ANGLES, "angle") if isinstance(angle, str) else angle
    el = _one(height, HEIGHTS, "height") if isinstance(height, str) else height
    base = m["fwd"].copy()
    if m["kind"] == "group" and isinstance(angle, str) and angle == "three_quarter":
        az = 0
    if m["kind"] == "group" and base.y > 0 and "pic_line" not in sc:
        base = -base
    mirror = side in ("right", -1)
    if side is None and "pic_line" in sc and m["kind"] != "point":
        q = sc["pic_line"]
        if m["kind"] == "group":
            base = Vector((q[4], q[5], 0))
        else:
            d = Matrix.Rotation(math.radians(az), 3, "Z") @ Vector((base.x, base.y, 0)).normalized()
            d2 = Matrix.Rotation(math.radians(-az), 3, "Z") @ Vector((base.x, base.y, 0)).normalized()
            n = Vector((q[4], q[5], 0))
            mirror = d2.dot(n) > d.dot(n) + 1e-3
    elif side is None and "pic_set" in sc and m["kind"] == "character":   # sets are built to be seen from -Y
        d, d2 = [(Matrix.Rotation(math.radians(a), 3, "Z") @ Vector((base.x, base.y, 0)).normalized()).y for a in (az, -az)]
        mirror = d2 < d - .1
    if mirror:
        az = -az
    ground = m["feet"].z if m["kind"] in {"character", "group"} else None

    def solve(mm, sz, ln, a, e, k=1.0, where=at, dist=None):
        if where is None or isinstance(where, str):
            if where in (None, "look") and mm["kind"] == "character":
                turn = math.sin(math.radians(a))      # + : it looks to the left of the picture
                u = .5 + turn * (.15 if sz in {"MCU", "MS", "MWS", "WS"} else .08 if sz in {"CU", "ECU"} else .17)
            else:
                u = {"left": 1 / 3, "right": 2 / 3}.get(where, .5)
            where = (u, None)
        elif isinstance(where, (int, float)):
            where = (where, None)
        return _solve(mm, sz, ln, a, e, where, base, roll, dist, k, ground)

    cd = bpy.data.cameras.get(name) or bpy.data.cameras.new(name)
    cam = bpy.data.objects.get(name)
    if cam and cam.type == "CAMERA":
        _unkey(cam)
        _unkey(cd)
        cam.constraints.clear()
        cam.delta_rotation_euler, cam.delta_location = (0, 0, 0), (0, 0, 0)
    else:
        cam = _obj(name, cd, _coll("pic.cameras", clear=False))
    cam.rotation_mode = "XYZ"
    cd.sensor_width, cd.clip_start, cd.clip_end = 36, max(.003, m["face"] * .05), 5000

    if over is not None:                      # over the shoulder, or through the eyes
        o = measure(over, f0)
        toward = (o["eyes"] - m["eyes"])
        flat = Vector((toward.x, toward.y, 0)).normalized()
        across = flat.cross(Vector((0, 0, 1)))
        q = sc.get("pic_line")
        if q and across.dot(Vector((q[4], q[5], 0))) < 0 or side in ("right", -1):
            across = -across
        if pov:
            pos = o["eyes"] + o["fwd"] * o["deep"] * .1
        else:
            pos = o["eyes"] + flat * o["wide"] * 1.9 + across * o["wide"] * .86 + Vector((0, 0, o["face"] * .12))
        d = pos - m["eyes"]
        az = math.degrees(math.atan2(base.x * d.y - base.y * d.x, base.x * d.x + base.y * d.y))
        el = math.degrees(math.asin(max(-1, min(1, d.z / d.length))))
        # the back of the head fills one side, the face sits on the other third
        side_u = 1 if across.dot(Vector((0, 0, 1)).cross(-flat)) > 0 else -1
        at2 = (.5 - .12 * side_u * -1, None) if at is None and not pov else at
        M, dist, lens = solve(m, size, lens, az, el, 1.0, at2, d.length)
        solve_at = at2
    else:
        solve_at = at
        M, dist, lens = solve(m, size, lens, az, el)
    cam.matrix_world = M
    cd.lens = lens
    cam["pic"] = json.dumps({"size": size, "sub": [getattr(s, "name", None) for s in subs], "az": az})

    # depth of field: the focus rides on the eyes
    cd.dof.use_dof = True
    fo = _sub(focus) if focus is not None else (sub if not isinstance(sub, (list, tuple)) else None)
    cd.dof.focus_object = anchor(fo) if isinstance(fo, bpy.types.Object) else None
    cd.dof.focus_distance = abs((M.inverted() @ Vector(fo)).z) if focus is not None and isinstance(fo, tuple) else dist
    b = SIZES[size][4] if blur is None else blur
    deep = m["deep"] if m["kind"] != "group" else abs(project(m["L"], M, lens)[2] - project(m["R"], M, lens)[2]) + m["deep"]
    cd.dof.aperture_fstop = fstop or _stop_for(b, lens, dist, deep if size != "ECU" else deep * .35)
    cd.dof.aperture_blades, cd.dof.aperture_ratio = 0, 1.0

    if mark and frames:
        for mk in list(sc.timeline_markers):
            if mk.name == name or mk.frame == f0 and mk.camera and "pic" in mk.camera:
                sc.timeline_markers.remove(mk)
            elif mk.frame == f0 and mk.camera:         # the marker of the person stays, it only gets our camera
                print(f"pic: marker {mk.name!r} at {f0} showed camera {mk.camera.name!r}, now {name!r}")
                mk.camera = cam
        sc.timeline_markers.new(name, frame=f0).camera = cam
    elif not frames:                          # a marker of the timeline would win over scene.camera: give it this camera
        here = max((k for k in sc.timeline_markers if k.camera and k.frame <= sc.frame_current), key=lambda k: k.frame, default=None)
        if here and "pic" in here.camera:
            here.camera = cam
        elif here:
            print(f"pic: the marker {here.name!r} shows camera {here.camera.name!r} here, not this shot. Give frames=(first, last)")
    sc.camera = cam
    _sight(name, sub, m, size if over is None else "CU", f0)
    C = M.translation - m["eyes"]
    cam["pic_from"] = Vector((C.x, C.y, 0)).normalized()
    _lenses()
    if f1 is None or f1 <= f0:
        if handheld:
            shake(cam, handheld)
        return cam

    # the move: solve where it starts and where it ends, and let weight decide what happens between
    kind = move if move not in (None, "static", "handheld") else ("push_in" if to and SIZE_ORDER.index(to) < SIZE_ORDER.index(size) else "pull_out" if to else None)
    h0, h1 = hold if hold is not None else ((6, 10) if ease == "smooth" else (0, 0))
    a0, a1 = f0 + (h0 if ease != "out" else 0), f1 - (h1 if ease != "in" else 0)
    if a1 - a0 < 8:
        a0, a1 = f0, f1
    if kind in {"follow", "pan"}:
        _follow(cam, sub, kind, f0, f1, solve, size, lens, az, el, amount)
    elif kind:
        m1 = measure(sub, a1)
        s1, k1, ln1, az1, el1, dd = to or size, 1.0, lens, az, el, None
        if not to:
            k1 = {"push_in": 1 + .28 * amount, "pull_out": 1 / (1 + .35 * amount), "drift": 1 + .06 * amount, "zoom": 1 + .5 * amount}.get(kind, 1.0)
        if kind == "orbit":
            az1 = az + (40 * amount if az <= 0 else -40 * amount)
        if kind == "drift":
            az1 = az - math.copysign(5 * amount, az or 1)
        if kind == "crane_up":
            el1 = el + 24 * amount
        if kind == "crane_down":
            el, el1 = el + 24 * amount, el
        n = 1 if kind in {"push_in", "pull_out", "zoom", "dolly"} else max(4, int(abs(az1 - az) / 12) + abs(int((el1 - el) / 8)) + 1)
        if kind == "vertigo":
            n = 6
        right = M.to_3x3() @ Vector((1, 0, 0))
        for i in range(n + 1):
            t = i / n
            q = _ease(t, ease) if n > 1 else t
            fr = a0 + (a1 - a0) * t
            mm = measure(sub, round(fr)) if n > 1 else (m if i == 0 else m1)
            if kind == "zoom":                 # the camera stands, only the glass moves: flat, watched, a bit rude
                Mi, _, li = solve(m1 if i else m, s1 if i else size, lens, az, el, k1 if i else 1.0, solve_at, dist)
                Mi = Matrix.Translation(M.translation) @ Mi.to_3x3().to_4x4()
            elif kind == "vertigo":            # the size stays, the world behind it stretches
                Mi, _, li = solve(mm, size, lens, az, el, 1.0, solve_at, dist * (1 - .55 * q * min(1.4, amount)))
            elif kind == "dolly":              # slide past: near things run, far things stay
                if i == 0:
                    M0 = solve(m, size, lens, az, el, 1.0, (.5, None) if at is None else at)[0]
                w = (t - .5) * amount * _sensor()[0] / lens * dist * .42
                Mi, li = Matrix.Translation(right * w) @ M0, lens
            else:
                if to:
                    Ma, _, _ = solve(mm, size, lens, az + (az1 - az) * q, el + (el1 - el) * q)
                    Mb, _, _ = solve(mm, to, lens, az + (az1 - az) * q, el + (el1 - el) * q)
                    Mi = Matrix.Translation(Ma.translation.lerp(Mb.translation, q)) @ Ma.to_quaternion().slerp(Mb.to_quaternion(), q).to_matrix().to_4x4()
                else:
                    Mi, _, _ = solve(mm, s1, lens, az + (az1 - az) * q, el + (el1 - el) * q, 1 + (k1 - 1) * q)
                li = lens
            _key_cam(cam, fr, Mi, li if kind in {"zoom", "vertigo"} else None)
        _shape(cam, ease, n)
        if to and focus is None:
            b1 = SIZES[to][4] if blur is None else blur
            d1 = (Mi.translation - m1["eyes"]).length
            dp = m1["deep"] if to != "ECU" else m1["deep"] * .35
            stop = fstop or _stop_for(b1, lens, d1, dp)
            if abs(stop / cd.dof.aperture_fstop - 1) > .05:        # the glass opens or closes on the way
                _key(cd.dof, "aperture_fstop", a0, cd.dof.aperture_fstop)
                _key(cd.dof, "aperture_fstop", a1, stop)
        sc.frame_set(f0)
    if handheld:
        shake(cam, handheld)
    sc.frame_set(f0)
    return cam


def _lenses():
    """sky() opens the lens for somebody with the sun behind. A shot from the sunny side needs it closed again: that goes into
    the exposure of the view, from cut to cut."""
    sc = _S()
    air, base = json.loads(sc.get("pic_air", "{}")), json.loads(sc.get("pic_look_call", "null"))
    base, low = base[2] if base else 0.0, air.get("low", 0) * {"room": 0, "workshop": 0, "forest": .4}.get(sc.get("pic_set"), 1)
    s = Vector((*air.get("dir", (0, 1))[:2], 0)).normalized()
    sees = lambda c: -s.dot(Vector(c["pic_from"]))      # 1: the lens looks into the sun, -1: the sun stands behind the camera
    x = [(f, base + low * (max(0.0, sees(c)) ** .6 - max(0.0, s.y) ** .6 - .6 * max(0.0, .3 - sees(c)))) for f, _, c in _shots() if "pic_from" in c]
    for c in [c for c in _curves(sc) if c.data_path == "view_settings.exposure"]:
        _bag(sc).fcurves.remove(c)
    sc.view_settings.exposure = x[0][1] if x else base
    for f, e in x if len({round(e, 2) for _, e in x}) > 1 else ():
        sc.view_settings.exposure = e
        sc.keyframe_insert("view_settings.exposure", frame=f)
    for c in _curves(sc):
        for k in c.keyframe_points if c.data_path == "view_settings.exposure" else ():
            k.interpolation = "CONSTANT"


def _sight_empty():
    e = _mine("pic.sight")
    if not e:
        e = _obj("pic.sight", None, _coll("pic.helpers", clear=False), scale=0)      # width 0: nobody looks yet
        e.empty_display_size, e.hide_render = .1, True
    return e


def _clear(g, pos, high):
    """Nodes for "stay out of the picture": 1 where a plant may be as high as it is, less where it would hide the subject or
    hang before the lens. Low plants are cut to the line of sight, trees (more than 2.5 m) step aside. high: its height, a socket."""
    C = g("GeometryNodeObjectInfo", {"transform_space": "RELATIVE"}, Object=g("GeometryNodeInputActiveCamera")).outputs["Location"]
    s = g("GeometryNodeObjectInfo", {"transform_space": "RELATIVE"}, Object=_sight_empty())
    F, wide = s.outputs["Location"], g("ShaderNodeSeparateXYZ", Vector=s.outputs["Scale"]).outputs[0]
    flat = lambda v: g.v("MULTIPLY", v, (1, 1, 0))
    d, q = flat(g.v("SUBTRACT", F, C)), flat(g.v("SUBTRACT", pos, C))
    t = g.m("DIVIDE", g.v("DOT_PRODUCT", q, d, out=1), g.m("MAXIMUM", g.v("DOT_PRODUCT", d, d, out=1), 1e-4))
    t1 = g.m("MINIMUM", g.m("MAXIMUM", t, 0.0), 1.0)
    side = g.v("LENGTH", g.v("SUBTRACT", q, g.v("SCALE", d, scale=t1)), out=1)
    half = g.m("MULTIPLY", wide, g.m("ADD", .45, g.m("MULTIPLY", t1, .75)))
    way = g.m("MULTIPLY", g.range(side, g.m("MULTIPLY", half, 1.7), half), g.m("LESS_THAN", t, .97))
    zc, zf, zp = (g("ShaderNodeSeparateXYZ", Vector=v).outputs[2] for v in (C, F, pos))
    room = g.m("SUBTRACT", g.m("ADD", g.m("MULTIPLY", zc, g.m("SUBTRACT", 1.0, t1)), g.m("MULTIPLY", zf, t1)), zp)
    cut = g.m("MINIMUM", g.m("DIVIDE", g.m("MAXIMUM", room, 0.0), g.m("MAXIMUM", high, 1e-3)), 1.0)
    cut = g.m("ADD", g.m("MULTIPLY", cut, g.m("LESS_THAN", high, 2.5)), g.m("MULTIPLY", g.m("GREATER_THAN", cut, .999), g.m("GREATER_THAN", high, 2.5)))
    near = g.m("MINIMUM", g.m("MULTIPLY", g.v("LENGTH", d, out=1), .30), .9)                    # nothing hangs before the lens
    lens = g.range(g.v("LENGTH", q, out=1), g.m("MULTIPLY", near, .55), near)
    lens = g.m("MAXIMUM", lens, g.m("LESS_THAN", g.m("ADD", zp, high), g.m("SUBTRACT", zc, g.m("MULTIPLY", near, .5))))      # what stays far under it may stay
    k = g.m("MULTIPLY", lens, g.m("SUBTRACT", 1.0, g.m("MULTIPLY", way, g.m("SUBTRACT", 1.0, cut))))
    return g.m("ADD", g.m("MULTIPLY", k, g.m("GREATER_THAN", wide, 0.0)), g.m("LESS_THAN", wide, 1e-6))


def _sight(name, sub, m, size, f0):
    """Tells the plants of the set what must stay visible: an empty on the subject, keyed from shot to shot. Everything scattered
    keeps out of the way between lens and subject, as if a gardener stood by (see _clear)."""
    e = _sight_empty()
    H = m.get("height") or max(.05, (m["top"] - m["feet"]).length)
    low = {"ECU": m["chin"], "CU": m["chin"], "MCU": m["chest"], "MS": m["hips"], "MWS": m["knees"]}.get(size, m["feet"] + Vector((0, 0, .16 * H))).z
    one = isinstance(sub, bpy.types.Object)
    wide = H * .42 if one else .3 * H + .5 * max((a - b).length for a in m["box"] for b in m["box"][:1])
    book = json.loads(e.get("pic_shots", "{}"))
    book = {k: v for k, v in book.items() if k in bpy.data.objects and v[0] != f0}
    book[name] = [f0, m["eyes"].x, m["eyes"].y, low, wide, sub.name if one else ""]
    e["pic_shots"] = json.dumps(book)
    _unkey(e)
    e.constraints.clear()
    cs = {}
    for k, v in book.items():
        if v[5] and v[5] in bpy.data.objects:
            cs[k] = c = e.constraints.new("COPY_LOCATION")
            c.target, c.use_z, c.name = anchor(bpy.data.objects[v[5]]), False, k
            c.influence = float(len(book) == 1)
    for k, v in sorted(book.items(), key=lambda q: q[1][0]):
        e.location, e.scale = v[1:4], (v[4],) * 3
        if len(book) > 1:
            e.keyframe_insert("location", frame=v[0])
            e.keyframe_insert("scale", frame=v[0])
            for q, c in cs.items():
                c.influence = float(q == k)
                c.keyframe_insert("influence", frame=v[0])
    for c in _curves(e):
        for k in c.keyframe_points:
            k.interpolation = "CONSTANT"


def _ease(t, how):
    """Weight: a heavy camera starts slowly and takes longer to come to rest."""
    if how == "linear":
        return t
    if how == "in":
        return t ** 2.2
    if how == "out":
        return 1 - (1 - t) ** 2.6
    p = t ** .92
    return p * p * p * (p * (p * 6 - 15) + 10)


def _key_cam(cam, frame, M, lens=None):
    e = M.to_euler("XYZ", cam.rotation_euler) if _curves(cam) else M.to_euler("XYZ")
    cam.location, cam.rotation_euler = M.translation, e
    cam.keyframe_insert("location", frame=frame)
    cam.keyframe_insert("rotation_euler", frame=frame)
    if lens:
        cam.data.lens = lens
        cam.data.keyframe_insert("lens", frame=frame)


def _shape(cam, ease, n):
    for c in list(_curves(cam)) + [c for c in _curves(cam.data) if c.data_path == "lens"]:
        ks = c.keyframe_points
        if len(ks) == 2:
            dt = ks[1].co.x - ks[0].co.x
            o, i = {"smooth": (.42, .58), "in": (.55, .05), "out": (.05, .65), "linear": (.33, .33)}[ease]
            dy = ks[1].co.y - ks[0].co.y
            for k in ks:
                k.interpolation = "BEZIER"
                k.handle_left_type = k.handle_right_type = "FREE"
            s0 = 0 if ease in {"smooth", "in"} else (1 / 3 if ease == "linear" else .12)
            s1 = 0 if ease in {"smooth", "out"} else (1 / 3 if ease == "linear" else .12)
            ks[0].handle_right = (ks[0].co.x + dt * o, ks[0].co.y + dy * s0)
            ks[1].handle_left = (ks[1].co.x - dt * i, ks[1].co.y - dy * s1)
        else:
            for k in ks:
                k.interpolation = "BEZIER"
                k.handle_left_type = k.handle_right_type = "AUTO_CLAMPED"
        c.update()


def _follow(cam, sub, kind, f0, f1, solve, size, lens, az, el, amount):
    """follow: the camera travels along. pan: it stands and turns its head. Both come a little late, as people do."""
    sc = _S()
    step = max(4, (f1 - f0) // 240)
    fr = list(range(f0, f1, step)) + [f1]
    ms = [measure(sub, f) for f in fr]
    P = np.array([list(m["eyes"]) for m in ms])
    T = np.array(fr, float)
    S = np.zeros_like(P)
    for i, t in enumerate(T):                 # smooth over 5 frames each way, and 2 frames late
        w = np.exp(-.5 * ((T - (t - 2)) / (5 * step / 4)) ** 2)
        S[i] = (P * w[:, None]).sum(0) / w.sum()
    if kind == "follow":
        for i, f in enumerate(fr):
            mm = dict(ms[0])
            d = Vector(S[i]) - ms[0]["eyes"]
            d.z *= .35                        # not every step is a wave
            for q in ("eyes", "crown", "top", "chin", "chest", "hips", "knees", "feet"):
                mm[q] = ms[0][q] + d
            _key_cam(cam, f, solve(mm, size, lens, az, el)[0])
    else:
        mid = ms[len(ms) // 2]
        M, _, _ = solve(mid, size, lens, az, el)
        u, v0, _ = project(mid["eyes"], M, lens)
        for i, f in enumerate(fr):
            view = (Vector(S[i]) - M.translation).normalized()
            q = _look(M.translation, view)
            sw, sh, _ = _sensor()
            q = q @ Matrix.Rotation(math.atan((u - .5) * sw / lens), 4, "Y") @ Matrix.Rotation(-math.atan((v0 - .5) * sh / lens), 4, "X")
            _key_cam(cam, f, q)
    _shape(cam, "smooth", 9)


def shake(cam, much=.25, seed=0):
    """Hand on the camera: slow sway and small tremble as Noise modifiers on Delta Rotation and Delta Location.
    Measured in the picture, so it feels the same with every lens. Remove the modifiers and it stands still."""
    sw, sh, _ = _sensor(cam)
    fov = 2 * math.atan(sh / 2 / cam.data.lens)
    seed += sum(map(ord, cam.name)) % 97
    for path in ("delta_rotation_euler", "delta_location"):
        for c in [c for c in _curves(cam) if c.data_path == path]:
            _bag(cam).fcurves.remove(c)
        for i in range(3):
            cam.keyframe_insert(path, index=i, frame=_S().frame_start)
        for c in [c for c in _curves(cam) if c.data_path == path]:
            i = c.array_index
            rot = path.endswith("euler")
            amp = fov * much * (1.0, .5, 1.1)[i] if rot else much * .012 * (1, 1, .7)[i] * _far(cam)
            for scale, part, dep in ((38, .046, 0), (13, .012, 0), (4.2, .0028, 1)) if rot else ((55, 1, 0),):
                n = c.modifiers.new("NOISE")
                n.blend_type, n.scale, n.phase, n.depth = "ADD", scale, seed * 7.13 + i * 31.7 + scale, dep
                n.strength = amp * part * 2 if rot else amp * 2
                n.offset = seed * 11.0
    return cam


def _bag(o):
    from bpy_extras import anim_utils
    return anim_utils.action_get_channelbag_for_slot(o.animation_data.action, o.animation_data.action_slot)


def _far(cam):
    f = cam.data.dof.focus_object
    return (cam.matrix_world.translation - f.matrix_world.translation).length if f else cam.data.dof.focus_distance


def focus_pull(cam, stops, turn=12):
    """Carry the sharpness from one to the next: focus_pull(cam, [(1, hero), (40, letter)]). It starts at that
    frame and takes "turn" frames: 8 is a shock, 12 a glance, 30 a memory."""
    n = f"pic.focus.{cam.name}"
    e = _mine(n) or _obj(n, None, _coll("pic.helpers", clear=False))
    _unkey(e)
    e.constraints.clear()
    e.empty_display_type, e.empty_display_size = "PLAIN_AXES", .1
    for i, (f, target) in enumerate(stops):
        target = _sub(target)
        if not isinstance(target, bpy.types.Object):
            p = _mine(f"{n}.{i}") or _obj(f"{n}.{i}", None, _coll("pic.helpers", clear=False))
            p.location = target
        else:
            p = anchor(target)
        c = e.constraints.new("COPY_LOCATION")
        c.target, c.name = p, f"focus {i}"
        c.influence = 1 if i == 0 else 0
        if i:
            c.keyframe_insert("influence", frame=f)
            c.influence = 1
            c.keyframe_insert("influence", frame=f + turn)
    for c in _curves(e):
        for k in c.keyframe_points:
            k.interpolation, k.easing = "SINE", "EASE_IN_OUT"
    cam.data.dof.use_dof, cam.data.dof.focus_object = True, e
    return e


# ------------------------------------------------------------------ light

# every light: stops over a gray card, color (kelvin or "#hex"), softness (size : distance), azimuth, elevation.
# azimuth counts from the camera around the subject: 0 = beside the camera, 90 = from the side, 180 = from behind.
# + is the side of the key, - the side of the shadow. back: backdrop low, high, stops.
MOODS = {
    "day": dict(key=(.35, 5300, .16, 46, 42), fill=(-2.1, "#a9c8ee", 1.2, -30, 14), rim=(1.5, 5000, .3, -140, 36), under=(-2.7, "#e8c79c"),
                eye=0, back=("#cfe6ee", "#4a8fd0", -.7), amb=.35),
    "comedy": dict(key=(.30, 5200, .6, 36, 38), fill=(-1.2, "#fff0df", 1.4, -35, 12), rim=(1.3, 6000, .35, -142, 35), under=(-2.2, "#ffd9b0"),
                   eye=.2, back=("#ffd27a", "#f08a4b", -.7), amb=.4),
    "golden": dict(key=(-.35, 3900, .75, 62, 14), fill=(-3.0, "#8f9fd8", 1.3, -40, 18), rim=(2.9, 2700, .16, -138, 18), kick=(1.6, 2500, .3, 128, 12),
                   under=(-2.6, "#ff9d57"), eye=.1, back=("#ffb35c", "#56629a", -.75), amb=.22),
    "tender": dict(key=(-.2, 4300, 1.0, 44, 30), fill=(-2.2, "#f2b7b5", 1.4, -42, 6), rim=(1.6, 3600, .4, -140, 34), under=(-2.6, "#f6b48f"),
                   eye=.3, back=("#e2977f", "#5c3f63", -1.4), amb=.35),
    "sad": dict(key=(-.35, 7600, 1.2, 58, 56), fill=(-3.0, "#8ea6b8", 1.4, -40, 10), rim=(.1, 8200, .5, -140, 40), eye=-.2,
                back=("#93a1aa", "#3e4a55", -1.6), amb=.3),
    "night": dict(key=(-.55, "#d3dcea", .30, 58, 34), fill=(-3.7, "#6a7f96", 1.3, -35, 8), rim=(2.3, "#cddcf8", .3, -136, 34), kick=(.5, 2600, .4, 132, 8),
                  eye=-.3, back=("#31475a", "#0a1018", -1.7), amb=.25),
    "fire": dict(key=(-.5, 2100, .42, 34, -16), fill=(-4.8, "#33456e", 1.3, -45, 20), rim=(.5, "#8fb2ee", .3, -138, 40), kick=(.2, 1800, .4, 118, -6),
                 eye=.1, flicker=.5, back=("#3a221a", "#07080f", -1.7), amb=.2),
    "lamp": dict(key=(-.15, 3300, .45, 58, 22), fill=(-3.4, "#8a6a5c", 1.4, -40, 6), rim=(.7, "#7fa3e0", .4, -140, 26), under=(-3.2, "#d98b4e"),
                 eye=0, back=("#7a4628", "#1a1220", -1.5), amb=.3),
    "menace": dict(key=(-.3, "#c9d8c0", .08, 84, 56), fill=(-5.6, "#30463c", 1.2, -30, 0), rim=(1.0, "#ff4a30", .2, -136, 12), eye=-.9,
                   back=("#2c3b33", "#040605", -1.8), amb=.12),
    "wonder": dict(key=(-.3, "#8fe8df", .7, 24, -24), fill=(-3.4, "#5a4fc0", 1.4, -45, 22), rim=(2.0, "#d9a0ff", .3, -138, 30), kick=(1.2, "#ffd08a", .3, 132, 12),
                   eye=.6, back=("#3d5c86", "#120e2c", -1.6), amb=.25),
    "neon": dict(key=(-.4, "#ff5a9e", .4, 64, 18), fill=(-4.0, "#3a2f90", 1.3, -30, 8), rim=(1.8, "#35d6ff", .3, -128, 20), eye=0,
                 back=("#3c2450", "#05050f", -1.7), amb=.2),
    "silhouette": dict(key=(-5.5, 6500, .8, 40, 30), fill=None, rim=(.4, 4000, .3, -165, 20), eye=-3,
                       back=("#ffcf8a", "#b9566f", .2), amb=.02),
    "studio": dict(key=(.25, 5600, .5, 45, 40), fill=(-2.0, 6000, 1.3, -40, 8), rim=(1.4, 6200, .35, -140, 38), eye=0, back=("#8a8f98", "#3a3e46", -1.1), amb=.35),
    "sky": dict(key=(-1.6, "bounce", 1.0, 54, 10), fill=(-3.7, "air", 1.4, -35, 10), rim=(.8, "sun", .3, -140, 34), eye=-.1),   # sky() has the sun: a warm board, a rim
}


def light(mood, sub, cam=None, side=None, stops=0.0, frames=None, follow=False, backdrop=None, gobo=None, name=None, **change):
    """Light a subject by a mood word (see MOODS). The lights place themselves around it, seen from the camera:
    the key comes from the side the face turns to, so that the shadow side looks at us and has form.
    side    "left" or "right" of the picture, when the light has a reason there (window, fire): keep it for the scene
    stops   all of it up or down     frames  (a, b): only lit in this shot
    gobo    "leaves" "blinds" "window" "branches": what stands before the key light
    follow  the key travels with the subject too (rim, fill and eye light always do: they touch only the subject)
    key= fill= rim= kick= under= eye=  overrule one light, None leaves it out:  light("night", hero, cam, kick=None)
    backdrop  None: a gradient if there is no sky() yet, False: leave the world alone, True: always"""
    sc = _S()
    spec, sub = dict(_one(mood, MOODS, "mood")), _sub(sub)
    if gobo:
        gobo = _one(gobo, ("leaves", "blinds", "window", "branches"), "gobo")
    spec.update(change)
    tag = str([getattr(x, "name", 0) for x in (sub if isinstance(sub, (list, tuple)) else [sub])])
    tag = f"@{frames[0]}{tag}" if frames else tag
    for c in [c for c in bpy.data.collections if c.get("pic_light_for") and not any(n in bpy.data.objects for n in json.loads(c["pic_light_for"]))]:
        _coll(c.name)                                                     # the one it was for is gone, and its key would light the next one too
        bpy.data.collections.remove(c)
    if not name:                                                          # a new mood takes the place of the old one
        for n in [c.name for c in bpy.data.collections if c.get("pic_light") == tag]:
            if n in bpy.data.collections:
                _coll(n)
                bpy.data.collections.remove(bpy.data.collections[n])
    if not name:
        name = f"light.{mood}" + (f".{frames[0]}" if frames else "")
        if bpy.data.collections.get(name) and bpy.data.collections[name].get("pic_light") != tag:      # it belongs to somebody else
            name += "." + (getattr(sub, "name", "") or "more")
    cam = cam or sc.camera
    if frames:
        sc.frame_set(frames[0])
    m = measure(sub)
    col = _coll(name)
    col["pic_light"] = tag
    col["pic_light_for"] = json.dumps([x.name for x in (sub if isinstance(sub, (list, tuple)) else [sub]) if isinstance(x, bpy.types.Object)])
    e = m["eyes"]
    C = (cam.matrix_world.translation - e) if cam else Vector((.5, -2, 0))
    C.z = 0
    C.normalize()
    F = m["fwd"]
    f = Vector((F.x, F.y, 0)).normalized() if abs(F.z) < .98 else C
    turn = math.degrees(math.atan2(C.x * f.y - C.y * f.x, C.dot(f)))      # + : the face turns to the right of the picture
    s = {"left": -1, "right": 1}.get(side) or (1 if turn > 8 else -1)
    span = [max(p[i] for p in m["box"]) - min(p[i] for p in m["box"]) for i in range(3)]
    H = m.get("height") or max(span[2], .6 * math.hypot(span[0], span[1]), .02) if len(m["box"]) > 1 else 1.7
    d = 1.9 * H
    only = _coll(name + ".only", col)                                     # the cheats touch nothing but the subject
    subs = sub if isinstance(sub, (list, tuple)) and not isinstance(sub[0], (int, float)) else [sub]
    for o in _parts(subs):
        if o.name not in only.objects:
            only.objects.link(o)
    rigs = {}
    for k in ("set", "with"):
        r = _obj(f"{name}.{k}", None, col, e)
        r.empty_display_size = .1 * H
        rigs[k] = r
    if isinstance(subs[0], bpy.types.Object):
        c = rigs["with"].constraints.new("COPY_LOCATION")
        c.target = anchor(subs[0])
        if len(subs) > 1:
            c.influence = 1
            c2 = rigs["with"].constraints.new("COPY_LOCATION")
            c2.target, c2.influence = anchor(subs[-1]), .5
    air = json.loads(sc.get("pic_air", "{}"))
    out = {}
    deep = [{"brown": .25, "deep": .45, "ebony": .6}.get(json.loads(o.get("astrid_design", "{}")).get("skin"), 0) * (not any(p.name.endswith(".fur") for p in _parts(o))) for o in subs if isinstance(o, bpy.types.Object)]
    deep = sum(deep) / max(1, len(deep))                                  # dark skin takes more light to read the same
    for k in ("key", "fill"):
        if spec.get(k) and k not in change:
            spec[k] = (spec[k][0] + deep,) + tuple(spec[k][1:])

    def lamp(key, st, color, soft, az, el, dist=d, cheat=True, where=None):
        L = bpy.data.lights.new(f"{name}.{key}", "AREA")
        L.shape, L.size = "DISK", max(.002, soft * dist)
        L.energy, L.exposure = PI ** 2 * dist * dist, st + stops
        color = {"air": air.get("mid", "#9db7d8"), "sun": air.get("sun", 5000), "bounce": _mix(air.get("sun", (1.2, 1, .8)), (1.12, 1.0, .86), .78)}.get(color, color) if isinstance(color, str) else color
        if isinstance(color, (int, float)):
            L.use_temperature, L.temperature = True, color
        else:
            c = _rgb(color)[:3]
            y = max(1e-4, .2126 * c[0] + .7152 * c[1] + .0722 * c[2])
            L.color = [x / y for x in c]                                   # luminance 1, so that stops stay honest
        a = math.radians(az) * s
        q = Matrix.Rotation(a, 3, "Z") @ C
        ee = math.radians(el)
        v = where or Vector((q.x * math.cos(ee), q.y * math.cos(ee), math.sin(ee)))
        o = _obj(L.name, L, col)
        o.parent = rigs["with" if cheat or follow else "set"]
        o.location, o.rotation_mode = v * dist, "XYZ"
        o.rotation_euler = (-v).to_track_quat("-Z", "Y").to_euler()
        o.visible_camera = False
        if cheat:
            o.light_linking.receiver_collection = o.light_linking.blocker_collection = only
        if frames:
            for fr, off in ((sc.frame_start - 1, frames[0] > sc.frame_start), (frames[0], False), (frames[1] + 1, True)):
                _key(o, "hide_render", fr, off, "CONSTANT")
                _key(o, "hide_viewport", fr, off, "CONSTANT")
        out[key] = o
        return o

    if mood == "sky" and "key" not in change and spec.get("key"):         # where the lens is open for the shadow side, the board stays back
        spec["key"] = (spec["key"][0] - .75 * air.get("ev", 0) * (sc.get("pic_set") not in {"forest", "room", "workshop"}),) + tuple(spec["key"][1:])
    if spec.get("key"):
        lamp("key", *spec["key"], cheat=mood == "sky")
    for k in ("fill", "rim", "kick"):
        if spec.get(k):
            lamp(k, *spec[k], cheat=True)
    if spec.get("under"):
        lamp("under", *spec["under"], 1.1, 12, -48)
    own = [o for o in subs if isinstance(o, bpy.types.Object) and "catchlight" in o]
    for o in own:                                                         # eyes of character.py carry their own small light: one is enough
        o["catchlight"] = 0.0 if spec.get("eye") is None else 2.0 ** spec["eye"]
        o.update_tag()
        for c in {sl.material for p in _parts(o) for sl in p.material_slots if sl.material and "cornea" in sl.material.name.lower()}:
            for n in [n for n in c.node_tree.nodes if n.type == "BSDF_GLOSSY"]:
                n.inputs["Color"].default_value = (.10, .10, .10, 1)      # or every big lamp stands as a gray disc in the pupil
    if len(own) < len(subs) and spec.get("eye") is not None and F.dot(cam.matrix_world.translation - e if cam else C) > 0:
        # on a ball that looks along F the reflection must sit at ten o'clock (or two): that fixes where the lamp hangs
        up = Vector((0, 0, 1))
        across = up.cross(C)                                               # to the right of the picture
        n = (F.normalized() + across * s * .36 + up * .40).normalized()
        v = ((cam.matrix_world.translation if cam else e + C) - e).normalized()
        l = (2 * n.dot(v) * n - v).normalized()
        o = lamp("eye", spec["eye"], 6000 if mood not in {"fire", "lamp", "golden"} else 3600, .20, 0, 0, 1.3 * H, True, l)
        o.data.energy = 30 * PI * PI / 4 * o.data.size ** 2                # by brightness of the lamp itself, not by what it lights
        o.data.diffuse_factor, o.data.transmission_factor, o.data.volume_factor = .04, 0, 0
        o.visible_diffuse = o.visible_transmission = o.visible_volume_scatter = False
        o.data.use_shadow = False
    if spec.get("flicker"):
        for k in ("key", "kick"):
            if k in out:
                L = out[k].data
                L.keyframe_insert("exposure", frame=1)
                c = next(c for c in _curves(L) if c.data_path == "exposure")
                for scale, amp in ((9, .9), (3.1, .45)):
                    n = c.modifiers.new("NOISE")
                    n.blend_type, n.scale, n.strength, n.phase = "ADD", scale, spec["flicker"] * amp, scale * 3.3
    if gobo and "key" in out:
        out["gobo"] = _gobo(gobo, out["key"], H, col)
        out["key"].data.size = d * (.012 if gobo in {"blinds", "window"} else .035)       # a small lamp, or the pattern melts away
    if backdrop is not False and spec.get("back") and (backdrop or (sc.world or {}).get("pic") != "sky"):
        _backdrop(*spec["back"], C, s, stops, spec.get("amb", .3))
    sc["pic_mood"] = mood
    if cam:
        cam["pic_mood"] = mood
    sc["pic_key"] = (spec["key"][0] - deep if spec.get("key") and mood != "sky" else float(sc.get("pic_key", 0))) + stops
    return out


def _world(name):
    """Our world. The one that was there stays in the file, under its name."""
    sc = _S()
    if sc.world and "pic" not in sc.world:
        sc.world.use_fake_user = True
    w = bpy.data.worlds.get(name) or bpy.data.worlds.new(name)
    sc.world = w
    return w


def _backdrop(low, high, st, C, s, stops, amb=.3):
    """A gradient that is lighter behind the shadow side of the subject and darker behind its light side."""
    w = _world("pic.backdrop")
    w["pic"] = "backdrop"
    g = _G(w.node_tree, True)
    d = g("ShaderNodeTexCoord").outputs["Generated"]
    z = g("ShaderNodeSeparateXYZ", Vector=d).outputs[2]
    right = Vector((0, 0, 1)).cross(C)
    b = g.ramp(g.range(z, -.35, .75), [(0, _mix(_rgb(low), _rgb(high), .35)), (.42, low), (1, high)], "EASE")
    behind = (-C + right * -s * .20).normalized()
    glow = g.range(g.v("DOT_PRODUCT", d, tuple(behind), out=1), .66, 1.0)
    lit = g.m("ADD", .40, g.m("MULTIPLY", glow, 1.35))
    cam = g("ShaderNodeLightPath").outputs["Is Camera Ray"]
    k = g.mix(cam, float(amb), lit)
    bg = g("ShaderNodeBackground", Color=g.mix(1.0, b, k, "MULTIPLY"), Strength=2 ** (st + stops))
    g("ShaderNodeOutputWorld", Surface=bg)
    g.tidy()


def _gobo(kind, key, H, col):
    """Something real between light and subject, that only the light sees."""
    rnd = random.Random(4)
    v, f = [], []

    def quad(cx, cy, w, h, a=0.0):
        i = len(v)
        for x, y in ((-w, -h), (w, -h), (w, h), (-w, h)):
            v.append((cx + x * math.cos(a) - y * math.sin(a), cy + x * math.sin(a) + y * math.cos(a), 0))
        f.append((i, i + 1, i + 2, i + 3))

    def leaf(cx, cy, r, a, el=.45):
        i = len(v)
        for k in range(10):
            t = 2 * PI * k / 10
            x, y = r * math.cos(t), r * el * math.sin(t) * (1 - .35 * math.cos(t))
            v.append((cx + x * math.cos(a) - y * math.sin(a), cy + x * math.sin(a) + y * math.cos(a), rnd.uniform(-.1, .1)))
        f.append(tuple(range(i, i + 10)))
    if kind == "blinds":
        for i in range(-14, 15):
            quad(0, i * .125, 2, .036)
    elif kind == "window":
        for x, y, w, h in ((-.24, 0, .03, 1), (0, -.26, .8, .03), (1.44, 0, .98, 3), (-1.7, 0, .98, 3), (0, 1.6, 1, 1.15), (0, -2, 1, 1.15)):
            quad(x, y, w, h)
    else:
        for i in range(420 if kind == "leaves" else 110):
            x, y = rnd.uniform(-1.5, 1.5), rnd.uniform(-1.7, 1.3)
            if math.hypot(x + .05, y - .02) > .17:   # a hole for the face
                leaf(x, y, rnd.uniform(.05, .11), rnd.random() * 6.3)
        for i in range(9):
            a = rnd.random() * 6.3
            quad(rnd.uniform(-1, 1), rnd.uniform(-1.2, .2), 1.4, rnd.uniform(.01, .03), a)
    o = _obj(key.name + ".gobo", _mesh("gobo", v, f, material("matte", "#000000"), False), col)
    o.parent, o.location = key, (0, 0, -key.location.length * .5)
    o.scale = (H * .55,) * 3
    o.visible_camera = o.visible_glossy = o.visible_diffuse = False
    if kind in {"leaves", "branches"}:
        for i in range(2):                                              # wind
            o.keyframe_insert("rotation_euler", index=i, frame=1)
        for c in _curves(o):
            n = c.modifiers.new("NOISE")
            n.blend_type, n.scale, n.strength, n.phase = "ADD", 34, .10, 5 * c.array_index
    return o


# ------------------------------------------------------------------ sky

# hour: zenith, half way, horizon, light color, light stops, stars, how much the sky lights over what one sees
_SKY = {
    0: ("#070e22", "#0f1e3e", "#223b5c", "#b4cbf2", -2.3, 1.0, 2.6),
    4.6: ("#0a1430", "#1c2f58", "#4a5e86", "#b4cbf2", -2.9, .7, 2.0),
    5.7: ("#22386b", "#6d7fae", "#eab59a", "#ff9c6a", -2.6, .1, 1.4),
    6.4: ("#3d62a0", "#a9b5cf", "#ffc99a", 2700, -.2, 0, 1.5),
    8: ("#3a78c2", "#8fbbe0", "#f3dfc4", 4100, .7, 0, 1.15),
    12: ("#2a69bd", "#6fa9e0", "#cfe4f0", 5400, .9, 0, 1.0),
    16: ("#3572bd", "#86b2dc", "#ecdcc0", 4500, .8, 0, 1.15),
    17.4: ("#40639f", "#b3a8b4", "#ffc67a", 3100, .45, 0, 1.6),
    18.2: ("#2f4a86", "#9488a8", "#ffab4e", 2500, -.4, 0, 1.6),
    19: ("#182a5c", "#4d5690", "#d67a70", "#ff8a6a", -3.2, .15, 1.6),
    20: ("#0f1830", "#26365a", "#56688c", "#b4cbf2", -2.9, .6, 2.0),
    21.5: ("#070d1e", "#101c36", "#263a56", "#b4cbf2", -2.3, 1.0, 2.5),
    24: ("#070e22", "#0f1e3e", "#223b5c", "#b4cbf2", -2.3, 1.0, 2.6),
}


HOURS = {"dawn": 5.7, "sunrise": 6.4, "morning": 8.4, "noon": 12.0, "golden": 17.4, "sunset": 18.2, "dusk": 19.0, "blue": 20.0, "night": 22.0}


def _open_sky():
    """How much of the sky reaches the ground: Cycles finds out by itself, EEVEE has to be told."""
    w, sc = bpy.data.worlds.get("pic.sky"), _S()
    L, air = _mine("window light"), json.loads(sc.get("pic_air", "{}"))
    if L and air:                                        # the sky in the window: a large soft lamp, of the color and brightness of the hour
        c = [.65 * a + .35 * b for a, b in zip(air["mid"], air["edge"])]
        y = max(1e-4, .2126 * c[0] + .7152 * c[1] + .0722 * c[2])
        L.data.color, L.data.exposure = [q / y for q in c], max(-3.6, math.log2(y * air["amb"] / .37)) + .35 - (sc.render.engine == "CYCLES")
    if w and "open sky" in w.node_tree.nodes:
        w.node_tree.nodes["open sky"].outputs[0].default_value = 1.0 if sc.render.engine == "CYCLES" else _COVER.get(sc.get("pic_set"), 1.0)


def _hour(h):
    h %= 24
    ks = sorted(_SKY)
    i = max(k for k in ks if k <= h)
    j = min(k for k in ks if k > h)
    t = (h - i) / (j - i)
    t = t * t * (3 - 2 * t)
    A, B = _SKY[i], _SKY[j]
    c = [_mix(_rgb(a)[:3], _rgb(b)[:3], t) for a, b in zip(A[:3], B[:3])]
    unit = lambda x: tuple(q / max(1e-4, .2126 * _rgb(x)[0] + .7152 * _rgb(x)[1] + .0722 * _rgb(x)[2]) for q in _rgb(x)[:3])
    c.append(_mix(unit(A[3]), unit(B[3]), t))
    return c + [A[k] + (B[k] - A[k]) * t for k in (4, 5, 6)]


def sky(hour=10.0, sun=-68, clouds=.45, frames=None, stars=1.0, moon=True, stops=0.0, height=None):
    """A sky that also lights: gradient, sun or moon, clouds, stars, and the lamp that belongs to it.
    hour    0..24, or a word: dawn 5.7, sunrise 6.4, morning 8.4, noon 12, golden 17.4, sunset 18.2, dusk 19, blue 20, night 22
    sun     where it stands, degrees from +Y (behind the character) to the right: 0 is backlight, -68 from the left and behind, 180 is
            behind the camera and flat. The best light for a picture comes from behind and from the side.
    height  elevation in degrees, if the one of the hour does not suit the shot
    frames  with hour=(from, to): time passes between these frames"""
    sc = _S()
    hours = [_one(h, HOURS, "hour") if isinstance(h, str) else h for h in (hour if isinstance(hour, (tuple, list)) else (hour, hour))]
    w = _world("pic.sky")
    w["pic"] = "sky"
    if w.node_tree.animation_data:
        _unkey(w.node_tree)
    g = _G(w.node_tree, True)
    val = {}

    def V(name):
        n = g("ShaderNodeValue")
        n.name = n.label = name
        val[name] = n.outputs[0]
        return n.outputs[0]

    def C(name):
        n = g("ShaderNodeRGB")
        n.name = n.label = name
        val[name] = n.outputs[0]
        return n.outputs[0]
    d = g("ShaderNodeTexCoord").outputs["Generated"]
    sx = g("ShaderNodeSeparateXYZ", Vector=d)
    z = sx.outputs[2]
    zc = g.m("MAXIMUM", z, 0.0)
    zen, mid, hor, lit = C("zenith"), C("half way"), C("horizon"), C("light")
    sf = g.v("DOT_PRODUCT", g.v("NORMALIZE", g.v("MULTIPLY", d, (1, 1, 0))), g("ShaderNodeCombineXYZ").outputs[0], out=1)
    flat = next(l.from_node for l in w.node_tree.links if l.to_socket == sf.node.inputs[1])
    flat.name = flat.label = "sun side"
    edge = g.mix(g.m("MULTIPLY", g.range(sf, .55, -.55), V("cool side")), hor, g.mix(.30, mid, zen))
    a = g.mix(g.range(zc, 0.0, .30), edge, mid)
    base = g.mix(g.range(zc, .16, .85), a, zen)
    sd = g("ShaderNodeCombineXYZ")
    sd.name = sd.label = "sun direction"
    dot = g.v("DOT_PRODUCT", d, sd.outputs[0], out=1)
    glow = g.m("MULTIPLY", g.m("POWER", g.m("MAXIMUM", dot, 0.0), 9.0), g.range(zc, .55, 0.0))
    tight = g.m("POWER", g.m("MAXIMUM", dot, 0.0), 220.0)
    gl = V("glow")
    base = g.mix(g.m("MULTIPLY", glow, g.m("MULTIPLY", gl, .55), clamp=True), base, g.mix(1.0, lit, hor, "MULTIPLY"), "ADD")
    base = g.mix(g.m("MULTIPLY", tight, gl, clamp=True), base, g.mix(.5, lit, hor), "ADD")
    # clouds: noise on a flat ceiling, lit from the sun side by comparing with a second look towards the sun
    cover = V("clouds")
    drift = V("drift")
    inv = g.m("DIVIDE", 1.0, g.m("ADD", zc, .16))
    uv = g("ShaderNodeCombineXYZ", X=g.m("MULTIPLY", sx.outputs[0], inv), Y=g.m("MULTIPLY", sx.outputs[1], inv), Z=drift).outputs[0]
    warp = g.v("ADD", uv, g.v("SCALE", g.noise(uv, .9, 2, color=True), scale=.5))
    n1 = g.noise(warp, .85, 7, .56)
    n2 = g.noise(g.v("ADD", warp, g.v("SCALE", sd.outputs[0], scale=.16)), .85, 7, .56)
    lo = g.m("SUBTRACT", .76, g.m("MULTIPLY", cover, .50))
    dens = g.m("MULTIPLY", g.range(n1, lo, g.m("ADD", lo, .16)), g.range(zc, .015, .16))
    shade = g.range(g.m("SUBTRACT", n1, n2), -.07, .09)
    bright = g.mix(g.m("MULTIPLY", gl, .55), g.mix(.35, hor, 1.0), g.mix(.45, lit, hor))
    dark = g.mix(.45, mid, hor)
    cl = g.mix(shade, g.mix(1.0, dark, V("cloud shade"), "MULTIPLY"), bright)
    st = V("stars")
    # stars: only what the camera sees
    vor = g("ShaderNodeTexVoronoi", Vector=d, Scale=95.0)
    mag = g.m("POWER", g("ShaderNodeSeparateColor", Color=vor.outputs["Color"]).outputs[0], 7.0)
    star = g.m("MULTIPLY", g.range(vor.outputs["Distance"], .17, .02), g.m("MULTIPLY", mag, g.range(zc, .04, .5)))
    milky = g.m("MULTIPLY", g.range(g.m("ABSOLUTE", g.v("DOT_PRODUCT", d, (.62, .28, -.36), out=1)), .30, .0), g.noise(d, 5.0, 6, .62))
    milky = g.m("MULTIPLY", g.m("POWER", milky, 2.0), .06)
    seen = g.mix(g.m("MULTIPLY", g.m("ADD", g.m("MULTIPLY", star, 6.0), milky), st), base, (1.0, .97, .92), "ADD")
    # the disc of sun or moon
    ds = V("disc size")
    disc = g.range(dot, ds, g.m("ADD", ds, g.m("MULTIPLY", g.m("SUBTRACT", 1.0, ds), .12)))
    spots = g.range(g.noise(d, 34.0, 3), .38, .62, .62, 1.0)
    face = g.mix(1.0, lit, g.mix(V("is moon"), 1.0, spots), "MULTIPLY")
    seen = g.mix(disc, seen, g.mix(1.0, face, V("disc light"), "MULTIPLY"))
    seen = g.mix(g.m("MULTIPLY", dens, .92), seen, cl)
    air_ = g.m("SUBTRACT", 1.0, g.m("EXPONENT", g.m("DIVIDE", g.m("MULTIPLY", V("veil"), -1.0), g.m("ADD", zc, .05))))
    seen = g.mix(g.m("MULTIPLY", air_, g.m("SUBTRACT", 1.0, g.m("MULTIPLY", disc, .75))), seen,
                 g.mix(g.m("POWER", g.m("MAXIMUM", dot, 0.0), 5.0), C("color"), C("towards the sun")))
    soft = g.mix(g.m("MULTIPLY", dens, .92), base, cl)
    ground = g.mix(.65, hor, zen)
    far = g.range(z, -.02, -.25)
    seen, soft = g.mix(far, seen, g.mix(1.0, ground, .5, "MULTIPLY")), g.mix(far, soft, g.mix(1.0, ground, .35, "MULTIPLY"))
    cam = g("ShaderNodeLightPath").outputs["Is Camera Ray"]
    bg = g("ShaderNodeBackground", Color=g.mix(cam, g.mix(1.0, soft, g.m("MULTIPLY", V("sky light"), V("open sky")), "MULTIPLY"), g.mix(1.0, seen, V("lens"), "MULTIPLY")), Strength=2 ** stops)
    g("ShaderNodeOutputWorld", Surface=bg)
    g.tidy()

    o = _mine("pic.sun") or _obj("pic.sun", bpy.data.lights.new("pic.sun", "SUN"), _coll("pic.sky", clear=False))
    L = o.data
    _unkey(o)
    _unkey(L)
    L.use_temperature, L.energy = False, PI
    o.rotation_mode = "QUATERNION"
    a, b = frames or (sc.frame_current, sc.frame_current)
    steps = 1 if hours[0] == hours[1] or not frames else max(2, int(abs(hours[1] - hours[0]) * 3))
    air, haze_ = None, bpy.data.node_groups.get("pic.haze")
    near = haze_ and haze_.nodes["density"].outputs[0].default_value > .012
    if haze_ and haze_.animation_data:
        _unkey(haze_)
    for i in range(steps + (steps > 1)):
        t = i / steps
        h = hours[0] + (hours[1] - hours[0]) * t
        fr = a + (b - a) * t
        ze, mi, ho, li, ls, sr, amb = _hour(h)
        up = 60 * math.sin((h - 6) / 12.3 * PI)
        night = up < -3 and moon
        e = math.radians(height if height is not None else (max(2.0, up) if not night else 26 + 12 * math.sin((h % 24) / 24 * 2 * PI)))
        az = math.radians(sun if not night else sun * .45)
        v = Vector((math.sin(az) * math.cos(e), math.cos(az) * math.cos(e), math.sin(e)))
        disc = math.cos(math.radians(1.7 if night else 1.1))
        x = max(0.0, min(1.0, (up - 6) / 30))
        ev = float(sc.get("pic_ev", 0)) * x * x * (3 - 2 * x)
        # against a low sun the lens is open for the shadow side: edges, grass and leaves burn. _lenses() closes it for the shot from the other side
        low = 0.0 if night else .95 * max(0.0, min(1.0, (50 - math.degrees(e)) / 25)) * max(0.0, min(1.0, (up + 1) / 5))
        ev += low * max(0.0, math.cos(az)) ** .6
        put = {"zenith": ze + (1,), "half way": mi + (1,), "horizon": ho + (1,), "light": tuple(li) + (1,), "stars": sr * stars * (1 - .5 * clouds), "clouds": clouds,
               "drift": h * .35, "cloud shade": .62 if not night else .8, "glow": .75 if not night else .10, "disc size": disc,
               "is moon": float(night), "cool side": .85 * max(0.0, min(1.0, (34 - up) / 26)) * (not night), "disc light": 5.0 if not night else 1.1, "sky light": amb * 2 ** (ev * .7), "lens": 2 ** (ev * .45)}
        for k, x in put.items():
            val[k].default_value = x
            if steps > 1:
                val[k].keyframe_insert("default_value", frame=fr)
        for q, u in ((sd, v), (flat, Vector((v.x, v.y, 0)).normalized())):
            for j in range(3):
                q.inputs[j].default_value = u[j]
                if steps > 1:
                    q.inputs[j].keyframe_insert("default_value", frame=fr)
        o.rotation_quaternion = (-v).to_track_quat("-Z", "Y")
        L.specular_factor = .3 if night else 1.0     # or the moon burns white in every puddle
        L.color, L.exposure, L.angle = li, ls - 1.6 * clouds ** 2 + stops + ev * (.25 if sc.get("pic_set") in {"room", "workshop"} else 1), math.radians(1.2 + 14 * clouds ** 2)
        if steps > 1:
            o.keyframe_insert("rotation_quaternion", frame=fr)
            for p in ("color", "exposure", "angle"):
                L.keyframe_insert(p, frame=fr)
        far = _mix(ho, mi, .48)                    # what lies far away is bluer than the edge of the sky, and golden only towards the sun
        open_ = 2 ** (ev * .45)
        far, hz = [q * open_ for q in far], [q * open_ for q in ho]
        if steps > 1 and haze_:                      # the haze goes with the hours
            air_haze_color(hz if near else far, li, v, fr)
        air = air or {"horizon": list(far), "edge": list(hz), "ev": ev, "mid": list(mi), "amb": amb * 2 ** ev, "sun": list(li), "dir": list(v), "low": low, "zenith": list(ze), "night": night, "hour": h}
    sc["pic_air"] = json.dumps(air)
    sc["pic_key"] = _hour(hours[0])[4] - 1.6 * clouds ** 2 + stops + air["ev"]
    val["veil"].default_value = 0.0
    _open_sky()
    _lenses()
    if haze_ and steps == 1:
        air_haze_color(air["edge" if near else "horizon"], air["sun"], air["dir"])
    beams = _mine("shafts")
    if beams and beams.get("pic_call"):                  # the beams turn with the sun
        _shafts(*json.loads(beams["pic_call"]))
    return o


# ------------------------------------------------------------------ air

def _haze_group():
    """One node group for the haze of the whole scene: the farther, the more of the color of the horizon,
    more towards the sun, more near the ground. It sits last in every material: no noise, no flicker, free."""
    t = bpy.data.node_groups.get("pic.haze")
    if t:
        return t
    t = bpy.data.node_groups.new("pic.haze", "ShaderNodeTree")
    t.interface.new_socket("Shader", in_out="INPUT", socket_type="NodeSocketShader")
    t.interface.new_socket("Shader", in_out="OUTPUT", socket_type="NodeSocketShader")
    g = _G(t)
    i, o = g("NodeGroupInput"), g("NodeGroupOutput")

    def val(name, x):
        n = g("ShaderNodeValue")
        n.name = n.label = name
        n.outputs[0].default_value = x
        return n.outputs[0]
    col, glow, sun = g("ShaderNodeRGB"), g("ShaderNodeRGB"), g("ShaderNodeCombineXYZ")
    for n, k in ((col, "color"), (glow, "towards the sun"), (sun, "sun direction")):
        n.name = n.label = k
    geo = g("ShaderNodeNewGeometry")
    dist = g("ShaderNodeCameraData").outputs["View Distance"]
    z = g("ShaderNodeSeparateXYZ", Vector=geo.outputs["Position"]).outputs[2]
    d = g.m("MAXIMUM", g.m("SUBTRACT", dist, val("begins at", 3)), 0.0)
    hf = g.m("EXPONENT", g.m("MULTIPLY", g.m("MAXIMUM", z, 0.0), g.m("DIVIDE", -1.0, val("height", 60))))
    amt = g.m("SUBTRACT", 1.0, g.m("EXPONENT", g.m("MULTIPLY", g.m("MULTIPLY", d, val("density", .01)), g.m("MULTIPLY", hf, -1.0))))
    amt = g.m("MULTIPLY", g.m("MULTIPLY", amt, val("most", .96)), g("ShaderNodeLightPath").outputs["Is Camera Ray"])
    to = g.m("POWER", g.m("MAXIMUM", g.v("DOT_PRODUCT", g.v("SCALE", geo.outputs["Incoming"], scale=-1.0), sun, out=1), 0.0), 5.0)
    e = g("ShaderNodeEmission", Color=g.mix(to, col.outputs[0], glow.outputs[0]))
    mx = g("ShaderNodeMixShader", Factor=amt)
    t.links.new(i.outputs[0], mx.inputs[1])
    t.links.new(e.outputs[0], mx.inputs[2])
    t.links.new(mx.outputs[0], o.inputs[0])
    g.tidy()
    return t


def air_haze_color(col, sun, direction, frame=None):
    n = bpy.data.node_groups["pic.haze"].nodes
    k = [min(q, 3.0) for q in sun]
    n["color"].outputs[0].default_value = tuple(col[:3]) + (1,)
    n["towards the sun"].outputs[0].default_value = tuple(c * .85 + (.45 * c + .10) * q * .5 for c, q in zip(col, k)) + (1,)
    for s, x in zip(n["sun direction"].inputs, direction):
        s.default_value = x
    if frame is not None:
        for s in (n["color"].outputs[0], n["towards the sun"].outputs[0], *n["sun direction"].inputs):
            s.keyframe_insert("default_value", frame=frame)
    _veil(frame)


def haze(density=.01, begins=3.0, height=60.0, color=None, most=.96):
    """Depth: far things take the color of the horizon, and the lower sky with them. density per metre: .1 thick fog in a room or
    forest, .01 a valley, .002 clear mountains. Goes into every material there is: call it again after new things came.
    0 or None takes it out of all of them again."""
    if not density:
        t = bpy.data.node_groups.get("pic.haze")
        for m in bpy.data.materials if t else ():
            for h in [n for n in m.node_tree.nodes if n.type == "GROUP" and n.node_tree == t] if m.node_tree and not m.library else ():
                src, to = h.inputs[0].links[0].from_socket if h.inputs[0].is_linked else None, [l.to_socket for l in h.outputs[0].links]
                m.node_tree.nodes.remove(h)
                for s in to if src else ():
                    m.node_tree.links.new(src, s)
        if t:
            bpy.data.node_groups.remove(t)
        _veil()
        return
    t = _haze_group()
    air = json.loads(_S().get("pic_air", "{}"))
    if color is not None:
        c = _rgb(color)[:3]
        air_haze_color(c, _mix(c, (1, 1, 1), .3), air.get("dir", (0, 1, 0)))
    elif air:
        air_haze_color(air["edge" if density > .012 else "horizon"], air["sun"], air["dir"])      # among trees the glow, far away the blue
    for k, x in (("density", density), ("begins at", begins), ("height", height), ("most", most)):
        t.nodes[k].outputs[0].default_value = x
    for m in bpy.data.materials:
        nt = m.node_tree
        if not nt or m.library or m.get("pic_nohaze") or m.is_grease_pencil or any(n.type == "GROUP" and n.node_tree == t for n in nt.nodes):
            continue
        for out in [n for n in nt.nodes if n.type == "OUTPUT_MATERIAL" and n.inputs[0].is_linked]:
            src = out.inputs[0].links[0].from_socket
            h = nt.nodes.new("ShaderNodeGroup")
            h.node_tree, h.location = t, (out.location.x - 20, out.location.y - 140)
            nt.links.new(src, h.inputs[0])
            nt.links.new(h.outputs[0], out.inputs[0])
    _veil()
    return t


def _veil(frame=None):
    """The haze between us and the sky: the lower one looks, the more of it. Without this a blue hole stands behind foggy trees."""
    w, t = bpy.data.worlds.get("pic.sky"), bpy.data.node_groups.get("pic.haze")
    if not w or "veil" not in w.node_tree.nodes:
        return
    n = w.node_tree.nodes
    pairs = [(n["veil"].outputs[0], t.nodes["density"].outputs[0].default_value * t.nodes["height"].outputs[0].default_value * .5 if t else 0.0)]
    if t:
        pairs += [(n[k].outputs[0], tuple(t.nodes[k].outputs[0].default_value)) for k in ("color", "towards the sun")]
    for s, x in pairs:
        s.default_value = x
        if frame is not None:
            s.keyframe_insert("default_value", frame=frame)


# ------------------------------------------------------------------ materials

_KIND = {   # rough, rough variation, bump depth, grain (metres), hue variation, more
    "skin": dict(r=.48, rv=.10, b=.10, g=.004, v=.05, sss=.35, sheen=.12),
    "matte": dict(r=.9, rv=.05, b=0, g=.02, v=0),
    "cloth": dict(r=.86, rv=.06, b=.35, g=.0016, v=.10, sheen=.35, weave=True),
    "curtain": dict(r=.86, rv=.06, b=.35, g=.0016, v=.10, weave=True, thin=.4),
    "felt": dict(r=.95, rv=.04, b=.55, g=.006, v=.14, sheen=.8, fuzz=True),
    "leather": dict(r=.42, rv=.18, b=.35, g=.005, v=.16, cell=True, wear=.35),
    "clay": dict(r=.52, rv=.12, b=.55, g=.045, v=.05, sss=.12, prints=True),
    "wood": dict(r=.55, rv=.2, b=.25, g=.05, v=.3, wood=True, wear=.25),
    "metal": dict(r=.32, rv=.22, b=.10, g=.03, v=.05, metal=1, wear=.4),
    "ceramic": dict(r=.18, rv=.10, b=.12, g=.10, v=.04, coat=.5, sss=.08),
    "stone": dict(r=.85, rv=.12, b=.8, g=.10, v=.28, wear=.4),
    "paper": dict(r=.92, rv=.03, b=.28, g=.0035, v=.05, fibre=True),
    "leaf": dict(r=.5, rv=.15, b=.2, g=.03, v=.3, thin=.35),
    "snow": dict(r=.62, rv=.1, b=.5, g=.06, v=.02, sss=.35, glitter=True),
    "soil": dict(r=.95, rv=.05, b=1.0, g=.06, v=.4),
}


def _place(g):
    """Coordinates that stick to the surface in metres, also on bodies that bend: the attribute rest_position where an
    object has it (Object > Relations: Add Rest Position), else object coordinates."""
    at = g("ShaderNodeAttribute", {"attribute_name": "rest_position"})
    oc = g("ShaderNodeTexCoord").outputs["Object"]
    n = g("ShaderNodeMix", {"data_type": "VECTOR"})
    g.put(n.inputs[0], g.m("GREATER_THAN", g.v("LENGTH", at.outputs["Vector"], out=1), 1e-6))
    g.put(n.inputs[4], oc)
    g.put(n.inputs[5], at.outputs["Vector"])
    return n.outputs[1]


def material(kind="matte", color="#b0a090", name=None, rough=None, bump=1.0, vary=1.0, second=None, wet=0.0, size=1.0, glow=0.0):
    """A surface with a history: color that is not the same everywhere, roughness that breaks, bumps in two sizes, worn edges.
    kind: skin cloth felt leather curtain clay wood metal ceramic stone paper leaf snow soil matte, glass, glow.
    size scales the pattern (a mouse has finer cloth: .2), wet 0..1 darkens and shines, second is the color it wears down to."""
    name = name or f"pic.{kind}.{color if isinstance(color, str) else 'c'}"
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    g = _G(m.node_tree, True)
    out = g("ShaderNodeOutputMaterial")
    c = _rgb(color)
    m.diffuse_color, m["pic_kind"] = c, kind
    m["pic_color"] = list(c)
    if kind == "glow":
        g.put(out.inputs[0], g("ShaderNodeEmission", Color=c, Strength=glow or 6.0))
        g.tidy()
        return m
    if kind == "glass":
        b = g("ShaderNodeBsdfPrincipled", Base_Color=c, Roughness=rough if rough is not None else .04, Transmission_Weight=1.0, IOR=1.45)
        m.use_raytrace_refraction = True
        g.put(out.inputs[0], b)
        g.tidy()
        return m
    k = _one(kind, {**_KIND, "glass": 0, "glow": 0}, "material")
    p = _place(g)
    s = 1.0 / size
    big = g.noise(p, s * .5 / k["g"] ** .5 * .55, 4, .6)
    fine = g.noise(p, s / k["g"], 4, .62)
    amt = k["v"] * vary
    hsv = g("ShaderNodeHueSaturation", Color=c, Hue=g.range(big, .25, .75, .5 - .03 * amt / .1 * .3, .5 + .03 * amt / .1 * .3, False),
            Saturation=g.range(fine, .3, .7, 1 + amt, 1 - amt, False), Value=g.range(big, .28, .72, 1 - amt * 1.1, 1 + amt * .8, False))
    col = hsv.outputs[0]
    h = g.m("ADD", g.m("MULTIPLY", big, .7), g.m("MULTIPLY", fine, .3))
    q = g.v("MULTIPLY", p, (s, s, s))
    if k.get("weave"):
        w = [g("ShaderNodeTexWave", {"wave_type": "BANDS", "bands_direction": x}, Vector=q, Scale=.32 / k["g"], Distortion=.6, Detail=1.0).outputs[1] for x in "XYZ"]
        h = g.m("ADD", g.m("MULTIPLY", g.m("ADD", g.m("MULTIPLY", w[0], w[2]), w[1]), .4), g.m("MULTIPLY", big, .3))
        col = g.mix(g.m("MULTIPLY", h, .35), col, g.mix(1.0, col, .72, "MULTIPLY"))
    if k.get("cell"):
        vo = g("ShaderNodeTexVoronoi", {"feature": "SMOOTH_F1"}, Vector=q, Scale=1 / k["g"], Smoothness=.4).outputs[0]
        h = g.m("ADD", g.m("MULTIPLY", vo, -.5), g.m("MULTIPLY", big, .5))
    if k.get("prints"):      # thumbs: broad dents with fine whorls in some of them
        dent = g.noise(q, 1 / k["g"], 1, .4)
        whorl = g("ShaderNodeTexWave", {"wave_type": "RINGS"}, Vector=g.v("ADD", q, g.v("SCALE", g.noise(q, .6 / k["g"], 1, color=True), scale=.09)), Scale=9 / k["g"] * .045 * 5, Distortion=1.5, Detail=1.0).outputs[1]
        where = g.range(g.noise(q, .45 / k["g"], 1), .50, .62)
        h = g.m("ADD", dent, g.m("MULTIPLY", g.m("MULTIPLY", whorl, where), .055))
    if k.get("wood"):
        st = g.v("MULTIPLY", q, (1, 1, .08))
        ring = g("ShaderNodeTexWave", {"wave_type": "BANDS", "bands_direction": "X", "wave_profile": "SAW"}, Vector=st, Scale=5.5, Distortion=7.0, Detail=3.0, Detail_Scale=1.6).outputs[1]
        fib = g.noise(g.v("MULTIPLY", q, (1, 1, .03)), 160, 3)
        col = g.mix(g.m("MULTIPLY", ring, .55), col, g.mix(1.0, col, _rgb(second or "#8a6a50"), "MULTIPLY"))
        col = g.mix(g.range(fib, .35, .7, 0, .35), col, g.mix(1.0, col, .55, "MULTIPLY"))
        h = g.m("ADD", g.m("MULTIPLY", ring, .25), g.m("MULTIPLY", fib, .75))
    if k.get("fibre"):
        f1 = g.noise(g.v("MULTIPLY", q, (1, .25, 1)), 1 / k["g"], 3, .7)
        h = g.m("ADD", g.m("MULTIPLY", f1, .6), g.m("MULTIPLY", big, .5))
        col = g.mix(g.range(f1, .55, .8, 0, .10), col, 1.0)
    if k.get("wear"):        # edges and hollows, from the real shape
        ao = g("ShaderNodeAmbientOcclusion", {"samples": 6}, Distance=.05 * size)
        dirt = g.range(ao.outputs["AO"], .35, .95, 1.0, 0.0)
        col = g.mix(g.m("MULTIPLY", dirt, .7 * vary), col, g.mix(1.0, col, .35, "MULTIPLY"))
        patch = g.range(big, .58, .68)
        col = g.mix(g.m("MULTIPLY", patch, k["wear"] * .5 * vary), col, _rgb(second) if second else g.mix(.35, col, 1.0))
    r = rough if rough is not None else k["r"]
    ro = g.range(fine, .3, .7, max(.03, r - k["rv"]), min(1.0, r + k["rv"]), False)
    if wet:
        pud = g.range(big, .62 - .5 * wet, .72 - .4 * wet)
        ro = g("ShaderNodeMix").outputs[0].node
        g.put(ro.inputs[0], pud)
        ro.inputs[2].default_value, ro.inputs[3].default_value = r, .06
        ro = ro.outputs[0]
        col = g.mix(g.m("MULTIPLY", pud, .6), col, g.mix(1.0, col, .4, "MULTIPLY"))
        h = g.m("MULTIPLY", h, g.m("SUBTRACT", 1.0, g.m("MULTIPLY", pud, .95)))
    b = g("ShaderNodeBsdfPrincipled", Base_Color=col, Roughness=ro)
    if k["b"] and bump:
        g.put(b.inputs["Normal"], g("ShaderNodeBump", Strength=min(1.0, k["b"] * bump), Distance=k["g"] * size * .8, Height=h))
    put = lambda n, x: g.put(b.inputs[n], x)
    if k.get("sss"):
        put("Subsurface Weight", k["sss"])
        put("Subsurface Radius", (1.0, .35, .18) if kind == "skin" else (1.0, .8, .6) if kind != "snow" else (.5, .8, 1.0))
        put("Subsurface Scale", (.03 if kind == "skin" else .05) * size)
    if k.get("sheen"):
        put("Sheen Weight", k["sheen"])
        put("Sheen Roughness", .45)
        put("Sheen Tint", g.mix(.5, c, 1.0))
    if k.get("metal"):
        put("Metallic", 1.0)
    if k.get("coat"):
        put("Coat Weight", k["coat"])
        put("Coat Roughness", .08)
    if k.get("glitter"):
        sp = g("ShaderNodeTexVoronoi", Vector=q, Scale=260.0)
        gl = g.m("GREATER_THAN", g("ShaderNodeSeparateColor", Color=sp.outputs["Color"]).outputs[0], .985)
        put("Coat Weight", g.m("MULTIPLY", gl, .8))
        put("Coat Roughness", .15)
    if glow:
        put("Emission Color", c)
        put("Emission Strength", glow)
    sh = b.outputs[0]
    if k.get("thin"):
        tr = g("ShaderNodeBsdfTranslucent", Color=g.mix(1.0, col, (1.1, 1.25, .5) if kind == "leaf" else 1.0, "MULTIPLY"))
        mx = g("ShaderNodeMixShader", Factor=k["thin"])
        g.put(mx.inputs[1], sh)
        g.put(mx.inputs[2], tr)
        sh = mx.outputs[0]
    g.put(out.inputs[0], sh)
    g.tidy()
    return m


# ------------------------------------------------------------------ quality

def quality(level="draft", engine=None, size=None, aspect=None, budget=None, transparent=False):
    """draft: EEVEE, small, seconds. final: EEVEE with everything on. cycles: path tracing with OptiX and denoiser.
    size    height in pixels (draft 540, else 1080), or (width, height)     aspect  16/9, 1.85, 2.39 (wide, epic), 1.33, 1, 9/16. Stays as it is if left out
    budget  seconds for one picture: renders the current one twice, small in samples, and sets the samples from that.
            Call it with the heaviest frame current, after everything is built."""
    sc = _S()
    r, ev, cy = sc.render, sc.eevee, sc.cycles
    engine = engine or ("cycles" if level == "cycles" else "eevee")
    if level not in {"draft", "final", "cycles"}:
        raise ValueError(f"quality {level!r}? One of draft, final, cycles")
    if engine not in {"eevee", "cycles"}:
        raise ValueError(f"engine {engine!r}? eevee or cycles")
    if isinstance(aspect, str):                          # "16:9", "2.39:1", "2.39"
        a, _, b = aspect.replace("/", ":").partition(":")
        aspect = float(a) / float(b or 1)
    if isinstance(size, (tuple, list)):                 # (1920, 1080) instead of a height
        aspect, size = size[0] / size[1], size[1]
    now, was = r.resolution_x * r.pixel_aspect_x / (r.resolution_y * r.pixel_aspect_y), sc.get("pic_aspect", 0)
    aspect = aspect or (was if abs(now / (was or 1) - 1) < .01 else now)
    sc["pic_aspect"] = aspect
    hgt = size or (540 if level == "draft" else 1080)
    r.resolution_y, r.resolution_x, r.resolution_percentage = int(hgt / 2) * 2, int(round(hgt * aspect / 2)) * 2, 100
    r.pixel_aspect_x = r.pixel_aspect_y = 1
    r.film_transparent = transparent
    r.use_motion_blur, r.motion_blur_shutter = level != "draft", .5
    r.use_persistent_data = True
    r.dither_intensity = 1.0
    vs = sc.view_settings
    if vs.view_transform not in {"AgX", "Standard"}:
        vs.view_transform = "AgX"
    fine = level != "draft"
    r.engine = "BLENDER_EEVEE"
    ev.taa_render_samples = 128 if fine else 24
    ev.use_raytracing, ev.ray_tracing_method = True, "SCREEN"
    ev.ray_tracing_options.resolution_scale = "1" if fine else "2"
    ev.ray_tracing_options.use_denoise = True
    ev.use_fast_gi, ev.fast_gi_method = True, "GLOBAL_ILLUMINATION"
    ev.fast_gi_resolution, ev.fast_gi_ray_count, ev.fast_gi_step_count = ("1", 3, 12) if fine else ("2", 2, 8)
    ev.shadow_ray_count, ev.shadow_step_count = (3, 10) if fine else (1, 6)
    ev.shadow_pool_size = "1024"
    ev.use_volumetric_shadows, ev.volumetric_samples = True, 128 if fine else 64
    ev.volumetric_tile_size = "2" if fine else "4"
    ev.volumetric_sample_distribution = .85
    ev.use_bokeh_jittered, ev.bokeh_max_size, ev.bokeh_overblur = fine, 200, 5
    ev.clamp_surface_indirect = 8
    ev.motion_blur_steps = 2 if fine else 1
    ev.use_overscan, ev.overscan_size = True, 5       # screen space effects must not pop at the edge
    ev.gi_diffuse_bounces = 3
    cy.samples, cy.use_adaptive_sampling = 256 if fine else 48, True
    cy.adaptive_threshold, cy.adaptive_min_samples = (.015, 32) if fine else (.05, 12)
    cy.use_denoising, cy.denoising_input_passes, cy.denoising_prefilter = True, "RGB_ALBEDO_NORMAL", "ACCURATE" if fine else "FAST"
    cy.max_bounces, cy.diffuse_bounces, cy.glossy_bounces, cy.transmission_bounces = 8, 3, 3, 8
    cy.transparent_max_bounces, cy.volume_bounces = 16, 0
    cy.caustics_reflective = cy.caustics_refractive = False
    cy.blur_glossy, cy.sample_clamp_indirect, cy.sample_clamp_direct = 1.0, 4.0, 0.0     # no fireflies
    cy.use_light_tree, cy.light_sampling_threshold = True, .005
    cy.use_animated_seed = True                      # a frozen noise pattern looks like a dirty window
    cy.time_limit = 0
    if engine == "cycles":
        _gpu()
        r.engine = "CYCLES"
    _open_sky()
    if budget:
        use = cy.use_adaptive_sampling

        def took(n):
            start = [time.time()]
            begins = lambda *_: start.__setitem__(0, time.time())       # comes after the wait for another render, which is not ours to count
            bpy.app.handlers.render_pre.append(begins)
            try:
                with _still(os.path.join(bpy.app.tempdir, "budget.png"), samples=n):
                    bpy.ops.render.render(write_still=True)
            finally:
                bpy.app.handlers.render_pre.remove(begins)
            return time.time() - start[0]
        cy.use_adaptive_sampling = False
        took(4)                                       # shaders and kernels are loaded now
        t1, t2 = took(16), took(64)
        per = max(1e-4, (t2 - t1) / 48)
        n = int(max(16, min(4096 if engine == "cycles" else 512, (budget - (t1 - 16 * per)) / per)))
        cy.use_adaptive_sampling = use
        cy.samples = ev.taa_render_samples = n
        print(f"pic: {per * 1000:.1f} ms per sample, {t1 - 16 * per:.2f} s fixed: {n} samples for {budget} s")
        return n


def _gpu():
    sc = _S()
    if "cycles" not in bpy.context.preferences.addons:
        import addon_utils
        addon_utils.enable("cycles")
    p = bpy.context.preferences.addons["cycles"].preferences
    for kind, den in (("OPTIX", "OPTIX"), ("CUDA", "OPENIMAGEDENOISE"), ("HIP", "OPENIMAGEDENOISE"), ("ONEAPI", "OPENIMAGEDENOISE")):
        try:
            p.compute_device_type = kind
            p.refresh_devices()
        except TypeError:
            continue
        ds = [x for x in p.devices if x.type == kind]
        if ds:
            for x in p.devices:
                x.use = x.type == kind
            sc.cycles.device = "GPU"
            sc.cycles.denoiser = "OPENIMAGEDENOISE"
            sc.cycles.denoising_use_gpu = True
            sc.cycles_curves.shape = "THICK_LINEAR"     # hair: the chip has a part of its own for these. Ribbons take three times as long
            return kind
    sc.cycles.device = "CPU"
    return "CPU"


# ------------------------------------------------------------------ pictures and the check

@contextlib.contextmanager
def _still(path, height=None, samples=None, alpha=False):
    """Settings for one small picture, and everything as it was afterwards, also when the scene is set to make a video."""
    sc = _S()
    r, im = sc.render, sc.render.image_settings
    keep = [(r, k, getattr(r, k)) for k in ("filepath", "resolution_percentage", "use_motion_blur", "film_transparent", "use_compositing")]
    keep += [(im, k, getattr(im, k)) for k in ("media_type", "file_format", "color_mode") if hasattr(im, k)]
    keep += [(sc.eevee, "taa_render_samples", sc.eevee.taa_render_samples), (sc.cycles, "samples", sc.cycles.samples)]
    try:
        if hasattr(im, "media_type"):
            im.media_type = "IMAGE"
        im.file_format, im.color_mode = "PNG", "RGBA" if alpha else "RGB"
        r.filepath = path
        if height:
            r.resolution_percentage = max(1, round(100 * height / r.resolution_y))
        if samples:
            sc.eevee.taa_render_samples = sc.cycles.samples = samples
        yield r
    finally:
        for o, k, v in keep:
            setattr(o, k, v)


def _render(path=None, height=None, samples=None):
    """Render the current frame. Returns the picture as an array (rows from above), display values 0..1."""
    path = path or os.path.join(bpy.app.tempdir, "pic.png")
    with _still(path, height, samples):
        bpy.ops.render.render(write_still=True)
    return _load(path)


def _load(path, alpha=False):
    im = bpy.data.images.load(path, check_existing=False)
    im.colorspace_settings.name = "Non-Color"
    w, h = im.size
    a = np.empty(w * h * im.channels, "f")
    im.pixels.foreach_get(a)
    a = a.reshape(h, w, im.channels)[::-1, :, :4 if alpha else 3].copy()
    bpy.data.images.remove(im)
    return a


def _save(a, path):
    h, w = a.shape[:2]
    im = bpy.data.images.new("pic.save", w, h, alpha=False)
    im.colorspace_settings.name = "Non-Color"
    b = np.ones((h, w, 4), "f")
    b[:, :, :3] = np.clip(a[::-1, :, :3], 0, 1)
    im.pixels.foreach_set(b.ravel())
    im.filepath_raw, im.file_format = path, "PNG"
    im.save()
    bpy.data.images.remove(im)


def sheet(path, frames=None, n=8, cols=None, width=1280, samples=None):
    """Frames of the film side by side: the way to look at movement. frames: a list, or n of them over the whole length."""
    sc = _S()
    if not frames:
        a, b = sc.frame_start, sc.frame_end
        frames = [round(a + (b - a) * i / (n - 1)) for i in range(n)]
    cols = cols or (len(frames) if len(frames) <= 3 else 3 if len(frames) in (5, 6, 9) else 4)
    cw = width // cols
    hgt = cw * sc.render.resolution_y / sc.render.resolution_x
    keep, cam, ims = sc.frame_current, sc.camera, []
    for f in frames:
        sc.frame_set(f)
        for mk in sorted(sc.timeline_markers, key=lambda k: k.frame):
            if mk.camera and mk.frame <= f:
                sc.camera = mk.camera
        ims.append(_render(height=hgt, samples=samples))
    sc.camera = cam
    sc.frame_set(keep)
    h, w = min(i.shape[0] for i in ims), min(i.shape[1] for i in ims)
    rows = -(-len(ims) // cols)
    out = np.full((rows * (h + 4) - 4, cols * (w + 4) - 4, 3), .02, "f")
    for i, im in enumerate(ims):
        y, x = i // cols * (h + 4), i % cols * (w + 4)
        out[y:y + h, x:x + w] = im[:h, :w]
    _save(out, path)
    return path


# ------------------------------------------------------------------ the look: one compositing tree, one grade

# contrast around middle gray, saturation, color of the shadows, color of the lights (both by strength), bloom, halation,
# vignette, grain, contrast preset of AgX, exposure, softness
LOOKS = {
    "clean": dict(),
    "film": dict(contrast=1.10, sat=1.04, low=("#2f5a6a", .18), high=("#ffd9a8", .16), bloom=.10, halation=.10, vignette=.22, grain=.10),
    "golden": dict(contrast=1.10, sat=1.05, low=("#4a4a86", .20), high=("#ffc98a", .20), bloom=.16, halation=.16, vignette=.22, grain=.09),
    "night": dict(contrast=1.14, sat=.88, low=("#1f4a58", .22), high=("#ffe2bd", .10), bloom=.18, halation=.14, vignette=.30, grain=.13),
    "cold": dict(contrast=1.08, sat=.78, low=("#3c5668", .25), high=("#dfeaf2", .15), bloom=.08, halation=.03, vignette=.24, grain=.11),
    "epic": dict(contrast=1.20, sat=1.05, low=("#124f63", .30), high=("#ffc68c", .20), bloom=.12, halation=.10, vignette=.28, grain=.08),
    "dream": dict(contrast=.98, sat=1.0, low=("#a07ab0", .16), high=("#ffe9d6", .18), bloom=.36, halation=.22, vignette=.14, grain=.05, soft=.35),
    "storybook": dict(contrast=1.06, sat=1.22, low=("#5a4a90", .18), high=("#fff0c8", .14), bloom=.10, halation=.05, vignette=.16, grain=.04),
    "noir": dict(contrast=1.42, sat=0.0, low=("#303438", 0), high=("#ffffff", 0), bloom=.14, halation=0, vignette=.42, grain=.22),
    "bleach": dict(contrast=1.34, sat=.48, low=("#39484a", .15), high=("#f4ead6", .15), bloom=.08, halation=.05, vignette=.28, grain=.18),
    "faded": dict(contrast=.92, sat=.82, low=("#5a4a5e", .30), high=("#ffe0ac", .25), bloom=.10, halation=.14, vignette=.26, grain=.20),
}
STYLES = {"painterly": "storybook", "paper": "storybook", "clay": "film", "toon": "clean", "ink": "clean"}


def look(name="film", much=1.0, exposure=0.0, **change):
    """The last step: glow of the lights, color, edges, grain. All in one tree (Compositing workspace), every number by hand
    if wished. much 0..1.5 is how strongly the look bites. The rest of LOOKS can be overruled: look("film", grain=0)."""
    sc = _S()
    spec = dict(contrast=1.0, sat=1.0, low=("#808080", 0), high=("#808080", 0), bloom=.06, halation=0.0, vignette=0.0, grain=0.0, soft=0.0,
                agx="AgX - Medium High Contrast", bend=0.0, fringe=0.0, paint=0.0, lines=0.0, ink=0.0, canvas=0.0)
    spec.update(_one(name, LOOKS, "look"))
    spec.update(change)
    k = lambda x: 1 + (x - 1) * much
    vs = sc.view_settings
    vs.view_transform, vs.exposure, vs.gamma = "AgX", exposure, 1.0
    vs.look = spec["agx"]
    old = bpy.data.node_groups.get("pic.look")
    if old:
        bpy.data.node_groups.remove(old)
    t = bpy.data.node_groups.new("pic.look", "CompositorNodeTree")
    t.interface.new_socket("Image", in_out="INPUT", socket_type="NodeSocketColor")
    t.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    for e in [e for e in sc.compositor_effects if e.name.startswith("pic.look")]:
        sc.compositor_effects.remove(e)
    sc.compositor_effects.new("pic.look").node_group = t      # since 5.3 effects stand in a row; this one comes last
    sc.render.use_compositing = True
    g = _G(t)
    rl = g("CompositorNodeRLayers")
    x = src = g("NodeGroupInput").outputs["Image"]
    H = sc.render.resolution_y
    uv = g("CompositorNodeImageCoordinates", Image=src)
    nrm = uv.outputs["Normalized"]
    asp = sc.render.resolution_x / H
    flat = g.v("MULTIPLY", nrm, (asp, 1, 0))
    frame = g("CompositorNodeSceneTime").outputs["Frame"]
    if spec["paint"]:
        x = _paint(g, rl, x, flat, frame, spec["paint"], H)
    if spec["soft"]:                      # a stocking over the lens
        b = g("CompositorNodeBlur", Image=x, Size=(H * .012, H * .012))
        x = g.mix(spec["soft"] * much, x, b, "LIGHTEN")
    if spec["bloom"]:
        x = g("CompositorNodeGlare", Image=x, Type="Bloom", Quality="High", Threshold=.9, Smoothness=.6, Strength=min(1, spec["bloom"] * much), Size=.62,
              Clamp=True, Maximum=30.0).outputs["Image"]
    if spec["halation"]:                  # light that went through the film and came back red
        hi = g("CompositorNodeGlare", Image=src, Type="Bloom", Quality="Medium", Threshold=1.6, Smoothness=.4, Strength=1.0, Size=.22, Clamp=True, Maximum=12.0).outputs["Glare"]
        x = g.mix(min(1, spec["halation"] * much * 2.2), x, g.mix(1.0, hi, (1.0, .36, .12), "MULTIPLY"), "ADD")
    if spec["bend"] or spec["fringe"]:
        x = g("CompositorNodeLensdist", Image=x, Distortion=spec["bend"], Dispersion=spec["fringe"], Fit=True)
    c = k(spec["contrast"])
    if abs(c - 1) > .005:                 # contrast that leaves middle gray where it is
        sl = .18 ** ((1 - c) / c)
        n = g("CompositorNodeColorBalance", Image=x, Type="Offset/Power/Slope (ASC-CDL)")
        for s in n.inputs:
            if s.name == "Slope" and s.type == "VALUE":
                s.default_value = sl
            if s.name == "Power" and s.type == "VALUE":
                s.default_value = c
        x = n.outputs[0]
    lum = g("CompositorNodeRGBToBW", Image=x).outputs[0]
    for (hexa, st), a, b in ((spec["low"], .30, .0), (spec["high"], .12, .9)):
        if st:
            col = _rgb(hexa)[:3]
            y = max(1e-4, .2126 * col[0] + .7152 * col[1] + .0722 * col[2])
            x = g.mix(g.m("MULTIPLY", g.range(lum, a, b), min(1, st * much)), x, g.mix(1.0, x, tuple(q / y for q in col), "MULTIPLY"))
    raw = x
    if abs(spec["sat"] - 1) > .005:       # against the luminance: the Hue/Saturation node would turn red into white
        bw = g("CompositorNodeRGBToBW", Image=x).outputs[0]
        gray = g("CompositorNodeCombineColor", Red=bw, Green=bw, Blue=bw)
        n = g("ShaderNodeMix", {"data_type": "RGBA", "clamp_factor": False})
        for i, q in ((0, max(0.0, k(spec["sat"]) if spec["sat"] else 0.0)), (6, gray), (7, x)):
            g.put(n.inputs[i], q)
        x = n.outputs[2]
    if spec["ink"]:
        x = _ink(g, raw, flat, frame, spec["ink"], H)
    if spec["lines"]:
        x = g.mix(g.m("MULTIPLY", _lines(g, rl, flat, frame, spec["lines"], H), .96), x, _rgb(spec.get("line_color", "#1a1420")))
    if spec["vignette"]:
        r = g.v("LENGTH", g.v("MULTIPLY", g.v("SUBTRACT", nrm, (.5, .5, 0)), (1.0, .82, 0)), out=1)
        x = g.mix(g.m("MULTIPLY", g.range(r, .26, .74), min(1, spec["vignette"] * much * 1.6)), x, g.mix(1.0, x, .12, "MULTIPLY"))
    if spec["canvas"]:
        f = g.noise(g.v("MULTIPLY", flat, (1.0, 1.25, 1)), 420, 3, .65, dim="2D")
        f2 = g.noise(flat, 26, 3, .6, dim="2D")
        x = g.mix(spec["canvas"], x, g.mix(1.0, x, g.range(g.m("ADD", g.m("MULTIPLY", f, .7), g.m("MULTIPLY", f2, .3)), .32, .68, .55, 1.40, False), "MULTIPLY"))
    if spec["grain"]:
        n = g.noise(flat, H / 1.5 if H < 800 else 700.0, 1, .5, dim="4D", w=g.m("MULTIPLY", frame, 7.31), color=True)
        bw = g("CompositorNodeRGBToBW", Image=n).outputs[0]
        n = g.mix(.25, g("CompositorNodeCombineColor", Red=bw, Green=bw, Blue=bw), n)
        amt = g.m("MULTIPLY", g.range(g("CompositorNodeRGBToBW", Image=x).outputs[0], 1.4, .02, .35, 1.0), spec["grain"] * much)
        x = g.mix(amt, x, g.mix(1.0, x, g.mix(1.0, n, 2.0, "MULTIPLY"), "MULTIPLY"))
    g("NodeGroupOutput", Image=x)
    g.tidy()
    sc["pic_look"], sc["pic_look_call"] = name, json.dumps([name, much, exposure, change])
    _lenses()
    return t


def _who(g, rl):
    """The two marks that style() leaves in the materials: figures, and quiet things without lines (grass, leaves)."""
    if "pic_who" not in _S().view_layers[0].aovs:
        return 0.0, 0.0
    q = g("CompositorNodeSeparateColor", Image=rl.outputs["pic_who"])
    return q.outputs[0], q.outputs[1]


def _paint(g, rl, x, flat, frame, much, H):
    """Dabs: every cell of a loose mosaic takes its color from one near place, then strokes run along the forms.
    A painter spends the small brush on people and the big one on everything else: so does this."""
    beat = g.m("FLOOR", g.m("DIVIDE", frame, 3.0))
    px = H * much
    fig = _who(g, rl)[0]
    calm = g.range(g("CompositorNodeBlur", Image=fig, Size=(H * .014, H * .014)).outputs[0], .02, .30, 1.0, 0.0) if not isinstance(fig, float) else 1.0
    got = []                              # near a figure the big brush holds still, or it drags the coat into the field
    for cell, off, ksize in ((40.0, .0095, .0080), (130.0, .0008, .0032)):
        v = g("ShaderNodeTexVoronoi", {"voronoi_dimensions": "3D"}, Vector=g.v("ADD", g.v("MULTIPLY", flat, (1.0, 1.7, 0)), g("ShaderNodeCombineXYZ", X=g.m("MULTIPLY", beat, .37), Y=g.m("MULTIPLY", beat, .61), Z=0.0).outputs[0]),
              Scale=cell, Randomness=1.0)
        o = g.v("SCALE", g.v("SUBTRACT", v.outputs["Color"], (.5, .5, .5)), scale=g.m("MULTIPLY", calm, off * 2 * px) if cell < 100 else off * 2 * px)
        d = g("CompositorNodeDisplace", Image=x, Displacement=o, Extension_X="Extend", Extension_Y="Extend")
        q = g("CompositorNodeKuwahara", Image=d, Size=max(1.5, ksize * px), Type="Anisotropic", Uniformity=5, Sharpness=.9, Eccentricity=1.8).outputs[0]
        tone = g.range(g("CompositorNodeSeparateColor", Image=v.outputs["Color"]).outputs[1], 0, 1, .90, 1.10, False)
        got.append(g.mix(1.0, q, tone if cell < 100 else 1.0, "MULTIPLY"))
    m = g("CompositorNodeBlur", Image=fig, Size=(H * .004, H * .004)).outputs[0]
    return g.mix(g.range(m, .30, .75), got[0], got[1])


def _edge(g, img, kind="Sobel"):
    return g("CompositorNodeFilter", Image=img, Type=kind).outputs[0]


def _lines(g, rl, flat, frame, width, H):
    """Contours from depth and from the turn of the surface: 0..1. They tremble a little, every third frame anew."""
    lay = _S().view_layers[0]
    lay.use_pass_z = lay.use_pass_normal = True
    dep, nor = rl.outputs["Depth"], rl.outputs["Normal"]
    inv = g.m("DIVIDE", 1.0, g.m("ADD", dep, .05))
    e1 = g("CompositorNodeRGBToBW", Image=_edge(g, g("CompositorNodeCombineColor", Red=inv, Green=inv, Blue=inv))).outputs[0]
    e1 = g.range(g.m("DIVIDE", e1, inv), .10, .30)
    e2 = g.range(g("CompositorNodeRGBToBW", Image=_edge(g, g.v("ADD", nor, (1, 1, 1)))).outputs[0], .75, 1.5)
    fig, quiet = _who(g, rl)                      # on a figure only a real fold makes a line, or lids and lips fill with ink
    e = g.m("MULTIPLY", g.m("MAXIMUM", e1, g.m("MULTIPLY", e2, g.m("SUBTRACT", 1.0, g.m("MULTIPLY", fig, .75), clamp=True))), g.m("SUBTRACT", 1.0, g.m("MINIMUM", quiet, 1.0)))
    w = max(.45, H / 1080 * 1.1 * width)
    b = g("CompositorNodeBlur", Image=e, Size=(w * 1.6, w * 1.6)).outputs[0]
    beat = g.m("MULTIPLY", g.m("FLOOR", g.m("DIVIDE", frame, 3.0)), 3.7)
    n = g.noise(flat, 7.0, 2, .5, dim="4D", w=beat, color=True)
    line_ = g.range(b, .16, .42)
    d = g("CompositorNodeDisplace", Image=line_, Displacement=g.v("SCALE", g.v("SUBTRACT", n, (.5, .5, .5)), scale=H * .006), Extension_X="Extend", Extension_Y="Extend").outputs[0]
    press = g.range(g.noise(flat, 9.0, 2, .5, dim="4D", w=beat), .3, .62, .55, 1.0)
    return g.m("MULTIPLY", g("CompositorNodeRGBToBW", Image=d).outputs[0], press)


def _ink(g, x, flat, frame, much, H):
    """Brush and pen on paper: washes in four steps that bleed, hatching where it gets dark."""
    beat = g.m("MULTIPLY", g.m("FLOOR", g.m("DIVIDE", frame, 3.0)), 2.9)
    n = g.noise(flat, 5.0, 5, .6, dim="4D", w=beat, color=True)
    d = g("CompositorNodeDisplace", Image=x, Displacement=g.v("SCALE", g.v("SUBTRACT", n, (.5, .5, .5)), scale=H * .020), Extension_X="Extend", Extension_Y="Extend").outputs[0]
    d = g("CompositorNodeKuwahara", Image=d, Size=H * .006, Type="Anisotropic", Uniformity=4).outputs[0]
    L = g("CompositorNodeRGBToBW", Image=d).outputs[0]
    v = g.m("ADD", g.m("DIVIDE", g.m("LOGARITHM", g.m("MAXIMUM", L, .001), 2.0), 8.0), .92)      # stops, 0..1
    v = g.m("ADD", v, g.m("MULTIPLY", g.m("SUBTRACT", g.noise(flat, 3.2, 5, .62, dim="2D"), .5), .16))
    wash = None
    for lo, amount in ((.74, .16), (.57, .26), (.40, .34), (.24, .42)):
        e = g.range(v, lo + .018, lo - .018)
        rim = g.m("MULTIPLY", g.range(g.m("ABSOLUTE", g.m("SUBTRACT", v, lo - .012)), .022, .0), .10)        # pigment gathers at the edge
        a = g.m("ADD", g.m("MULTIPLY", e, amount), rim)
        wash = a if wash is None else g.m("ADD", wash, a)
    wash = g.m("MULTIPLY", wash, g.range(g.noise(flat, 60, 4, .6, dim="2D"), .3, .7, .82, 1.12, False))
    for ang, lo, sc_ in ((.72, .50, 95.0), (-.62, .32, 110.0)):
        r = g.v("DOT_PRODUCT", flat, (math.cos(ang), math.sin(ang), 0), out=1)
        r = g.m("ADD", r, g.m("MULTIPLY", g.noise(flat, 6, 2, dim="2D"), .025))
        s = g.m("ABSOLUTE", g.m("SUBTRACT", g.m("FRACT", g.m("MULTIPLY", r, sc_)), .5))
        thick = g.range(v, lo, lo - .30, .0, .36)
        wash = g.m("ADD", wash, g.m("MULTIPLY", g.range(s, thick, g.m("SUBTRACT", thick, .07)), g.m("MULTIPLY", .55 * much, g.range(v, lo, lo - .04))))
    wash = g.m("MINIMUM", wash, .97)
    paper = g.mix(g.noise(flat, 240, 3, .6, dim="2D"), _rgb("#efe6d2"), _rgb("#fff9ea"))
    return g.mix(wash, g.mix(1.0, paper, 1.15, "MULTIPLY"), _rgb("#15161c"))


# ------------------------------------------------------------------ styles: other materials plus their look

def style(name=None, only=None, **change):
    """Turn the whole scene into: "painterly" (gouache dabs), "paper" (cut layers with white edges), "clay" (thumb prints, on twos),
    "toon" (flat tones and ink lines, EEVEE), "ink" (washes and hatching on paper). None takes it back. The first materials
    stay in the file and return. only: a list of objects. change goes to look()."""
    sc = _S()
    objs = [o for o in (only or sc.objects) if o.type in {"MESH", "CURVE", "SURFACE", "META", "FONT", "CURVES"}]
    for o in objs:                                          # back to the originals first
        for md in [m for m in o.modifiers if m.name.startswith("pic.style")]:
            o.modifiers.remove(md)
        for i, sl in enumerate(o.material_slots):
            if sl.material and sl.material.get("pic_from"):
                src = bpy.data.materials.get(sl.material["pic_from"])
                if src:
                    sl.material = src
                    if src.get("pic_kept"):
                        src.use_fake_user = False
                        del src["pic_kept"]
        if o.type == "MESH":
            for i in reversed(range(len(o.data.materials))):
                if o.data.materials[i] and o.data.materials[i].name.startswith("pic.edge."):
                    o.data.materials.pop(index=i)
    for c in bpy.data.cameras:
        if "pic_dof" in c:
            c.dof.use_dof = bool(c["pic_dof"])
            del c["pic_dof"]
    was = sc.pop("pic_style", None)
    if name is None:
        for m in bpy.data.materials:
            if not m.library and m.node_tree and "pic_who" in m.node_tree.nodes:
                m.node_tree.nodes.remove(m.node_tree.nodes["pic_who"])
        for m in [m for m in bpy.data.materials if m.get("pic_from") and m.users == 0]:
            bpy.data.materials.remove(m)
        if was and "pic_look_was" in sc:                    # and the grade that was there before
            q = json.loads(sc["pic_look_was"])
            if q:
                look(q[0], q[1], q[2], **{k: tuple(v) if isinstance(v, list) else v for k, v in q[3].items()})
            else:
                for x in [x for x in sc.compositor_effects if x.name.startswith("pic.look")]:
                    sc.compositor_effects.remove(x)
                sc.view_settings.view_transform, sc.view_settings.look = "AgX", "None"
        sc.pop("pic_look_was", None)
        return
    if name not in STYLES:
        raise ValueError(f"style {name!r}? One of {', '.join(STYLES)}")
    if name in {"toon", "paper"} and sc.render.engine == "CYCLES":
        sc.render.engine = "BLENDER_EEVEE"                  # only EEVEE can make tones out of light
        print(f"pic: {name} needs EEVEE, switched")
    if not was:
        sc["pic_look_was"] = sc.get("pic_look_call", "null")
    lay = sc.view_layers[0]
    if "pic_who" not in lay.aovs:
        v = lay.aovs.add()
        v.name, v.type = "pic_who", "COLOR"
    figs = {p.name for o in sc.objects if o.type == "ARMATURE" and "astrid_roles" in o for p in _parts(o)}
    marks = {}
    for o in objs:
        for sl in o.material_slots:
            if sl.material:
                q = marks.setdefault(sl.material.name, [0.0, 0.0, 0.0])
                q[0] = max(q[0], float(o.name in figs))
                q[1] = max(q[1], float(sl.material.name.startswith(("pic.blade", "pic.leaf", "pic.fern", "pic.needles", "pic.petal", "pic.house", "pic.air", "pic.water"))))
    for mn, q in marks.items():
        m = bpy.data.materials[mn]
        if m.library or not m.node_tree:
            continue
        n = m.node_tree.nodes.get("pic_who") or m.node_tree.nodes.new("ShaderNodeOutputAOV")
        n.name, n.aov_name = "pic_who", "pic_who"
        n.inputs[0].default_value = q + [1.0]
    made = {}
    inside = {o.name for c in bpy.data.collections if c.name == "pic.parts" for o in c.all_objects}
    if name in {"toon", "paper", "clay"}:
        for o in objs:
            if o.get("pic_keep") or not o.material_slots:
                continue
            for sl in o.material_slots:
                m = sl.material
                if not m or m.get("pic_keep") or m.name.startswith("pic.edge"):
                    continue
                if m.name not in made:
                    made[m.name] = _restyle(m, name, marks.get(m.name, [0])[0] > 0)
                sl.material = made[m.name]
            if name == "paper" and o.type == "MESH" and o.name not in inside and max(o.dimensions) < 20 and len(o.data.vertices) > 8:
                _hull(o, min(.006 * _size_of(o), .035 * max(o.dimensions), .011), "#f6efe2", "paper")
            if name == "clay" and o.type == "MESH" and o.name not in inside and len(o.data.vertices) > 60:
                tx = bpy.data.textures.get("pic.clay") or bpy.data.textures.new("pic.clay", "CLOUDS")
                tx.noise_scale, tx.noise_depth = .11, 1
                d = o.modifiers.new("pic.style lumps", "DISPLACE")
                d.texture, d.strength, d.mid_level = tx, .012 * _size_of(o), .5
    if name != "clay":                                      # drawn and painted pictures know no lens blur
        for c in bpy.data.cameras:
            c["pic_dof"] = c.dof.use_dof
            c.dof.use_dof = False
    spec = {"painterly": dict(paint=1.0, canvas=.45, contrast=1.06, sat=1.10, grain=0, vignette=.12, bloom=.08, halation=0),
            "paper": dict(contrast=1.05, sat=1.10, grain=.04, bloom=.0, halation=0, vignette=.18),
            "clay": dict(grain=.05, vignette=.2),
            "toon": dict(lines=1.0, bloom=.05, agx="None", sat=1.05),
            "ink": dict(ink=1.0, lines=1.35, sat=.0, bloom=0, agx="None")}[name]
    spec.update(change)
    look(STYLES[name], **spec)
    if name in {"ink", "toon"}:
        sc.view_settings.view_transform = "Standard"
        sc.view_settings.look = "None"
    sc["pic_style"] = name


def _size_of(o):
    """The size of the whole figure an object belongs to, so that edges are equally wide on hand and coat."""
    p = o
    while p.parent:
        p = p.parent
    return float(p.get("astrid_height", 0)) * p.matrix_world.to_scale().z or min(2.0, max(o.dimensions))


def _hull(o, width, color, kind):
    m = bpy.data.materials.get("pic.edge." + kind) or bpy.data.materials.new("pic.edge." + kind)
    g = _G(m.node_tree, True)
    back = g("ShaderNodeNewGeometry").outputs["Backfacing"]
    e = g("ShaderNodeEmission", Color=_rgb(color), Strength=.9 * 2 ** float(_S().get("pic_key", 0)))
    mx = g("ShaderNodeMixShader", Factor=back)
    g.put(mx.inputs[1], e)                              # the shell is inside out: its near half lets us through
    g.put(mx.inputs[2], g("ShaderNodeBsdfTransparent"))
    g("ShaderNodeOutputMaterial", Surface=mx)
    g.tidy()
    if m.name not in [s.material.name for s in o.material_slots if s.material]:
        o.data.materials.append(m)
    d = o.modifiers.new("pic.style edge", "SOLIDIFY")
    d.thickness, d.offset, d.use_flip_normals, d.use_rim = width, 1, True, False
    d.material_offset = [s.material.name if s.material else "" for s in o.material_slots].index(m.name)
    return d


def _is_eye(m):
    return any(w in m.name.lower() for w in ("eye", "iris", "cornea", "sclera", "pupil")) and "brow" not in m.name.lower()


def _base(m):
    """The Principled node of a material, and what feeds its color (a socket or a value)."""
    b = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not b:
        return None, None
    s = b.inputs["Base Color"]
    return b, (s.links[0].from_socket if s.is_linked else tuple(s.default_value))


def _restyle(m, name, figure=True):
    n = bpy.data.materials.get(f"{m.name}.{name}")
    if n:
        bpy.data.materials.remove(n)
    n = m.copy()
    n.name = f"{m.name}.{name}"
    n["pic_from"] = m.name
    if not m.use_fake_user:                                 # nobody uses the original now: it must still be in the file tomorrow
        m.use_fake_user = m["pic_kept"] = True
        n.pop("pic_kept", None)
        n.use_fake_user = False
    b, col = _base(n)
    if b is None or "cornea" in m.name.lower() or "glass" in m.name.lower():      # clear things stay clear
        return n
    g = _G(n.node_tree)
    outs = [x for x in n.node_tree.nodes if x.type == "OUTPUT_MATERIAL"]
    flat = m.get("pic_color")
    p = _place(g)
    if name == "clay":
        c = tuple(flat) if flat else col
        s = g.noise(p, 9.0, 3)
        beat = g("ShaderNodeValue")
        beat.label = "boil: a new thumb print every third frame"
        dr = beat.outputs[0].driver_add("default_value")
        dr.driver.expression = "floor(frame / 3) * .037"
        dent = g.noise(p, 15.0, 2, .5, dim="4D", w=beat)
        whorl = g("ShaderNodeTexWave", {"wave_type": "RINGS", "rings_direction": "SPHERICAL"}, Vector=g.v("ADD", p, g.v("SCALE", g.noise(p, 7.0, 1, color=True), scale=.30)), Scale=52.0, Distortion=2.0, Detail=1.0).outputs[1]
        h = g.m("ADD", dent, g.m("MULTIPLY", g.m("MULTIPLY", whorl, g.range(g.noise(p, 8.0, 1), .5, .6)), .07))
        rough = max(.42, min(.62, b.inputs["Roughness"].default_value))
        dark = isinstance(col, bpy.types.NodeSocket) and _is_eye(m)
        nb = g("ShaderNodeBsdfPrincipled", Base_Color=col if dark else g.mix(g.range(s, .35, .65, 0, .12), c, g.mix(1.0, c, .55, "MULTIPLY")),
               Roughness=.25 if dark else rough, Subsurface_Weight=.15, Subsurface_Radius=(1, .7, .5), Subsurface_Scale=.02, Coat_Weight=.12, Coat_Roughness=.35)
        if not dark:
            g.put(nb.inputs["Normal"], g("ShaderNodeBump", Strength=.55, Distance=.012, Height=h))
        sh = nb.outputs[0]
    else:
        key = 2 ** float(_S().get("pic_key", 0))
        lam = g("ShaderNodeShaderToRGB", Shader=g("ShaderNodeBsdfDiffuse", Color=(.8, .8, .8))).outputs[0]
        v = g.m("DIVIDE", g("ShaderNodeSeparateColor", {"mode": "HSV"}, Color=lam).outputs[2], key)
        tint = g("ShaderNodeSeparateColor", {"mode": "HSV"}, Color=lam)
        warm = g("ShaderNodeCombineColor", {"mode": "HSV"}, Red=tint.outputs[0], Green=g.m("MULTIPLY", tint.outputs[1], .75), Blue=1.0)
        base = tuple(flat) if flat and (figure or m.name.startswith("pic.water")) and not _is_eye(m) else col
        if name == "toon":
            soft = .035
            a, h = g.range(v, .11 - soft, .11 + soft), g.range(v, .34 - soft, .34 + soft)
            shade = g("ShaderNodeHueSaturation", Color=base, Hue=.51, Saturation=1.12, Value=.44)
            c = g.mix(a, g.mix(.16, shade, _rgb("#4a4f8c"), "MIX"), g.mix(1.0, base, .74, "MULTIPLY"))
            c = g.mix(h, c, base)
            c = g.mix(.8, c, g.mix(1.0, c, warm, "MULTIPLY"))
            c = g.mix(1.0, c, 1.0 * key, "MULTIPLY")
        else:                              # paper: three soft tones, fibres, and the light still falls on it
            f = g.noise(g.v("MULTIPLY", p, (1, .22, 1)), 190, 3, .7)
            f2 = g.noise(p, 30, 4, .65)
            t1 = g.m("ADD", v, g.m("MULTIPLY", g.m("SUBTRACT", f2, .5), .10))
            a, h = g.range(t1, .10, .15), g.range(t1, .32, .40)
            c = g.mix(a, g("ShaderNodeHueSaturation", Color=base, Hue=.51, Saturation=1.10, Value=.48).outputs[0], g.mix(1.0, base, .78, "MULTIPLY"))
            c = g.mix(h, c, base)
            c = g.mix(.7, c, g.mix(1.0, c, warm, "MULTIPLY"))
            c = g.mix(1.0, c, g.range(g.m("ADD", g.m("MULTIPLY", f, .6), g.m("MULTIPLY", f2, .4)), .32, .68, .84, 1.13, False), "MULTIPLY")
            c = g.mix(1.0, c, 1.0 * key, "MULTIPLY")
        if _is_eye(m):
            gl = g("ShaderNodeShaderToRGB", Shader=g("ShaderNodeBsdfAnisotropic", Roughness=.12)).outputs[0]
            c = g.mix(g.range(gl, 3.0 * key, 3.5 * key), c, min(1.0, key * 1.4))
        sh = g("ShaderNodeEmission", Color=c).outputs[0]
    for o in outs:                          # the haze stays last
        last = o.inputs[0].links[0].from_node if o.inputs[0].is_linked else None
        if last and last.type == "GROUP" and last.node_tree and last.node_tree.name == "pic.haze":
            g.put(last.inputs[0], sh)
        else:
            g.put(o.inputs[0], sh)
    return n


# ------------------------------------------------------------------ building blocks for sets

class _Buf:
    """Collects tubes, leaves and boxes into one mesh."""

    def __init__(self):
        self.v, self.f, self.m, self.n = [], [], [], []

    def add(self, verts, faces, mat=0, normals=None):
        i = len(self.v)
        self.v += [tuple(p) for p in verts]
        self.f += [tuple(i + k for k in q) for q in faces]
        self.m += [mat] * len(faces)
        self.n += [tuple(p) for p in normals] if normals is not None else [None] * len(verts)

    def tube(self, path, radii, n=8, mat=0, rnd=None):
        path = [Vector(p) for p in path]
        vs, u = [], Vector((1, 0, 0))
        for i, p in enumerate(path):
            t = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
            a = t.cross(u if abs(t.dot(u)) < .95 else Vector((0, 1, 0))).normalized()
            b = t.cross(a)
            for k in range(n):
                q = 2 * PI * k / n
                r = radii[i] * (1 + (rnd.uniform(-.09, .09) if rnd else 0))
                vs.append(p + (a * math.cos(q) + b * math.sin(q)) * r)
        self.add(vs, [(i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k) for i in range(len(path) - 1) for k in range(n)], mat)

    def leaf(self, at, along, across, length, width, normal, mat=1, fold=.15):
        at, along, across = Vector(at), Vector(along).normalized(), Vector(across).normalized()
        up = along.cross(across)
        p = [at, at + along * length * .45 + across * width / 2 + up * fold * width, at + along * length, at + along * length * .45 - across * width / 2 + up * fold * width]
        self.add(p, [(0, 1, 2, 3)], mat, [normal] * 4)

    def mesh(self, name, mats):
        me = _mesh(name, self.v, self.f, mats)
        me.polygons.foreach_set("material_index", self.m[:len(me.polygons)])
        if any(n is not None for n in self.n):
            vn = [Vector(n).normalized() if n is not None else Vector() for n in self.n]
            for i, n in enumerate(self.n):
                if n is None:
                    vn[i] = me.vertices[i].normal.copy()
            me.normals_split_custom_set_from_vertices([tuple(q) for q in vn])
        return me


def _bark(name="pic.bark", color="#5b4535", moss="#5d6b33", much=.5):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    g = _G(m.node_tree, True)
    p = g("ShaderNodeTexCoord").outputs["Object"]
    q = g.v("ADD", p, g.v("SCALE", g.noise(p, 3.0, 3, color=True), scale=.10))
    crack = lambda x, w: g.range(g.m("ABSOLUTE", g.m("SUBTRACT", x, .5)), 0.0, w)            # where a noise crosses its middle runs a line
    v = g.m("MULTIPLY", crack(g.noise(g.v("MULTIPLY", q, (1, 1, .10)), 9.0, 2, .5), .085), g.m("ADD", .45, g.m("MULTIPLY", crack(g.noise(g.v("MULTIPLY", q, (1, 1, .16)), 21.0, 2, .5), .10), .55)))
    n = g.m("ADD", g.m("MULTIPLY", g.noise(g.v("MULTIPLY", p, (1, 1, .35)), 34.0, 6, .70), .6), g.m("MULTIPLY", crack(g.noise(g.v("MULTIPLY", q, (1, 1, .22)), 52.0, 3, .6), .12), .4))
    h = g.m("ADD", g.m("MULTIPLY", v, .66), g.m("MULTIPLY", n, .64))
    c = g.mix(g.range(h, .2, 1.1), g.mix(1.0, _rgb(color), .28, "MULTIPLY"), g.mix(g.noise(p, 1.7, 3), _rgb(color), g.mix(.35, _rgb(color), _rgb("#a89a86"))))
    nz = g("ShaderNodeSeparateXYZ", Vector=g("ShaderNodeNewGeometry").outputs["Normal"])
    z = g("ShaderNodeSeparateXYZ", Vector=p).outputs[2]
    ms = g.m("MULTIPLY", g.range(g.m("ADD", g.noise(p, 3.1, 5, .7), g.m("ADD", g.m("MULTIPLY", nz.outputs[2], .3), g.m("MULTIPLY", z, -.05))), .48, .60), much)
    c = g.mix(ms, c, g.mix(g.noise(p, 40, 2), _rgb(moss), g.mix(1.0, _rgb(moss), .5, "MULTIPLY")))
    b = g("ShaderNodeBsdfPrincipled", Base_Color=c, Roughness=.86, Normal=g("ShaderNodeBump", Strength=.75, Distance=.035, Height=h))
    g("ShaderNodeOutputMaterial", Surface=b)
    m["pic_color"] = list(_rgb(color))
    m.diffuse_color = _rgb(color)
    g.tidy()
    return m


def _leafy(name, color, tip=None, height=None, thin=.45):
    """Leaves and grass: every plant and every leaf a little different. Light goes through, and for that the real side of the
    leaf counts, not the soft normal of the plant: that is why a field glows against the sun."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    g = _G(m.node_tree, True)
    oi = g("ShaderNodeObjectInfo").outputs["Random"]
    geo = g("ShaderNodeNewGeometry")
    c, t = _rgb(color), _rgb(tip or color)
    r = g.m("ADD", g.m("MULTIPLY", oi, .55), g.m("MULTIPLY", geo.outputs["Random Per Island"], .45))
    base = g.mix(r, c, t)
    base = g("ShaderNodeHueSaturation", Color=base, Hue=g.range(oi, 0, 1, .485, .515, False), Value=g.range(geo.outputs["Random Per Island"], 0, 1, .72, 1.25, False))
    if height:
        z = g("ShaderNodeSeparateXYZ", Vector=g("ShaderNodeTexCoord").outputs["Object"]).outputs[2]
        base = g.mix(g.range(z, 0, height * .7), g.mix(1.0, base, .50, "MULTIPLY"), g.mix(.45, base, g.mix(1.0, t, 1.35, "MULTIPLY")))
    b = g("ShaderNodeBsdfPrincipled", Base_Color=base, Roughness=.55, Specular_IOR_Level=.25)
    tr = g("ShaderNodeBsdfTranslucent", Color=g.mix(1.0, base, (2.3, 2.0, .75), "MULTIPLY"), Normal=geo.outputs["True Normal"])
    mx = g("ShaderNodeMixShader", Factor=thin)
    g.put(mx.inputs[1], b)
    g.put(mx.inputs[2], tr)
    g("ShaderNodeOutputMaterial", Surface=mx, Thickness=.0005)
    m.thickness_mode = "SLAB"
    m["pic_color"] = list(_mix(c, t, .5))
    m.diffuse_color = _mix(c, t, .5)
    g.tidy()
    return m


def _ground(name, low, high, patch=None, scale=1.0, bump=.8, wet=0.0, path=None):
    """Earth, moss, meadow, sand: two colors by noise, a third in patches, a trodden path at x = 0."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    g = _G(m.node_tree, True)
    p = g("ShaderNodeTexCoord").outputs["Object"]
    a, b = g.noise(p, .55 * scale, 6, .62), g.noise(p, 9 * scale, 6, .68)
    c = g.mix(g.range(g.m("ADD", g.m("MULTIPLY", a, .5), g.m("MULTIPLY", b, .5)), .36, .64), _rgb(low), _rgb(high))
    if patch:
        c = g.mix(g.range(g.noise(p, .9 * scale, 5, .7), .53, .62), c, _rgb(patch))
    if path:
        s = g("ShaderNodeSeparateXYZ", Vector=p)
        w = g.m("ABSOLUTE", g.m("ADD", s.outputs[0], g.m("MULTIPLY", g.m("SINE", g.m("MULTIPLY", s.outputs[1], .35)), .5)))
        c = g.mix(g.range(g.m("ADD", w, g.m("MULTIPLY", b, .8)), 1.35, .75), c, _rgb(path))
    h = g.m("ADD", g.m("MULTIPLY", b, .6), g.m("MULTIPLY", g.noise(p, 40 * scale, 4, .7), .25))
    r = g.range(a, .42, .52, .06, .85) if wet else .92
    if wet:
        c = g.mix(g.range(a, .52, .42, 0, .6 * wet), c, g.mix(1.0, c, .3, "MULTIPLY"))
        h = g.m("MULTIPLY", h, g.range(a, .42, .52, .03, 1.0))
    bs = g("ShaderNodeBsdfPrincipled", Base_Color=c, Roughness=r, Normal=g("ShaderNodeBump", Strength=bump, Distance=.08 / scale, Height=h))
    g("ShaderNodeOutputMaterial", Surface=bs)
    m["pic_color"] = list(_mix(_rgb(low), _rgb(high), .6))
    m.diffuse_color = _mix(_rgb(low), _rgb(high), .6)
    g.tidy()
    return m


def _scatter(name, pts, parts, coll, scale=(.8, 1.2), wind=0.0, seed=0, tilt=.08, turns=None, clear=True):
    """Many things on points, as one object with a geometry nodes group: light in memory, sways in the wind."""
    pts = np.asarray(pts, float).reshape(-1, 3)
    rng = np.random.default_rng(seed)
    n = len(pts)
    me = bpy.data.meshes.new(name)
    me.vertices.add(n)
    me.vertices.foreach_set("co", pts.ravel().astype("f"))
    parts = sorted(parts, key=lambda p: p.name)                      # the node takes them by name
    tops = np.array([max(v[2] for v in (p.bound_box if isinstance(p, bpy.types.Object) else [q.co for q in p.vertices])) for p in parts])
    big, pick = rng.uniform(*scale, n), rng.integers(0, len(parts), n)
    for a, kind, x in (("size", "FLOAT", big), ("turn", "FLOAT", turns if turns is not None else rng.uniform(0, 2 * PI, n)), ("pick", "INT", pick), ("high", "FLOAT", big * tops[pick])):
        me.attributes.new(a, kind, "POINT").data.foreach_set("value", x.astype("f" if kind == "FLOAT" else "i"))
    o = _obj(name, me, coll)
    src = _coll(name + ".parts", _coll("pic.parts", clear=False))
    for p in parts:
        ob = p if isinstance(p, bpy.types.Object) else bpy.data.objects.new(p.name, p)
        ob["pic_made"] = True
        src.objects.link(ob)
        ob.location = (0, 0, 0)
    bpy.data.collections["pic.parts"].hide_render = bpy.data.collections["pic.parts"].hide_viewport = True
    t = bpy.data.node_groups.new(name, "GeometryNodeTree")
    t.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    t.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    t.is_modifier = True
    g = _G(t)
    at = lambda a, k: g("GeometryNodeInputNamedAttribute", {"data_type": k}, Name=a).outputs[0]
    pos, sec = g("GeometryNodeInputPosition").outputs[0], g("GeometryNodeInputSceneTime").outputs["Seconds"]
    nz = g("ShaderNodeSeparateXYZ", Vector=g.noise(g.v("ADD", g.v("SCALE", pos, scale=.35), g("ShaderNodeCombineXYZ", X=g.m("MULTIPLY", sec, .55), Y=g.m("MULTIPLY", sec, .3), Z=0.0)), 1.0, 2, color=True))
    fix = g("ShaderNodeSeparateXYZ", Vector=g.noise(g.v("SCALE", pos, scale=13.7), 1.0, 0, color=True))
    r = [g.m("ADD", g.m("MULTIPLY", g.m("SUBTRACT", nz.outputs[i], .5), wind * 2), g.m("MULTIPLY", g.m("SUBTRACT", fix.outputs[i], .5), tilt * 2)) for i in (0, 1)]
    rot = g("ShaderNodeCombineXYZ", X=r[0], Y=r[1], Z=at("turn", "FLOAT"))
    ci = g("GeometryNodeCollectionInfo", Collection=src, Separate_Children=True, Reset_Children=True)
    ip = g("GeometryNodeInstanceOnPoints", Points=g("NodeGroupInput").outputs[0], Instance=ci.outputs[0], Pick_Instance=True, Instance_Index=at("pick", "INT"),
           Rotation=rot.outputs[0], Scale=g.m("MULTIPLY", at("size", "FLOAT"), _clear(g, pos, at("high", "FLOAT"))) if clear else at("size", "FLOAT"))
    g("NodeGroupOutput", Geometry=ip.outputs[0])
    g.tidy()
    o.modifiers.new("scatter", "NODES").node_group = t
    return o


def _spots(n, area, keep=None, seed=0, near=0.0):
    """Random points in ((x0, x1), (y0, y1)), at least "near" apart, where keep(x, y) allows."""
    rng = random.Random(seed)
    out, cell = [], {}
    for _ in range(n * 14):
        x, y = rng.uniform(*area[0]), rng.uniform(*area[1])
        if keep and not keep(x, y):
            continue
        if near:
            i, j = int(x // near), int(y // near)
            if any((x - a) ** 2 + (y - b) ** 2 < near * near for p in range(i - 1, i + 2) for q in range(j - 1, j + 2) for a, b in cell.get((p, q), ())):
                continue
            cell.setdefault((i, j), []).append((x, y))
        out.append((x, y))
        if len(out) >= n:
            break
    return out


def _cloud(b, rnd, c, r, n, size, mid):
    """Leaves in a loose ball, turned outwards from the middle of the tree: that makes light and shade of the whole crown."""
    for _ in range(n):
        d = Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1))).normalized()
        bump = 1 + .20 * math.sin(d.x * 5 + c.x) * math.sin(d.y * 6) + rnd.uniform(-.40, .10)
        p = c + Vector((d.x, d.y, d.z * .78)) * r * bump
        t = Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1)))
        al = (t - d * t.dot(d) * .8).normalized()
        b.leaf(p, al, d.cross(al) + d * .2, size * rnd.uniform(.75, 1.2), size * .6, d * .7 + (p - mid).normalized() * .5)


def _tree(kind="leaf", h=7.0, seed=0, bark=None, leaf=None):
    """One tree as a mesh: "pine", "leaf" (round crown), "bare", "tall" (a high forest: long trunk, crown far up)."""
    rnd, b = random.Random(seed), _Buf()
    if kind == "pine":
        lean = [rnd.uniform(-.02, .02) * h for _ in range(2)]
        b.tube([(lean[0] * t * t, lean[1] * t * t, h * t) for t in (0, .05, .3, .6, .85, 1)], [h * .030, h * .021, h * .016, h * .010, h * .005, .004], 7, 0, rnd)
        N, ph = 250, rnd.random() * 6.3
        for i in range(N):
            t = 1 - (1 - (i + rnd.random()) / N) ** .74 * rnd.uniform(.905, .925)
            a = i * 2.39996 + rnd.uniform(-.3, .3)
            L = h * (.25 * (1 - t) ** .86 + .010) * rnd.uniform(.5, 1.15) * (1 + .20 * math.sin(2 * a + ph + t * 7) + .22 * math.sin(t * 23 + ph * 2 + math.sin(a + ph)))
            top = Vector((lean[0] * t * t, lean[1] * t * t, h * t))
            d, side = Vector((math.cos(a), math.sin(a), 0)), Vector((-math.sin(a), math.cos(a), 0))
            lift, sag, turn = rnd.uniform(.05, .30) + .35 * t, rnd.uniform(.45, .85) * (1.05 - .5 * t), rnd.uniform(-.25, .25)
            m = max(3, int(L / (h * .019)))
            for j in range(m):                   # a branch is a hanging feather: needles left, right and below
                s = (j + .5) / m
                p = top + d * L * s + side * turn * L * s * s + Vector((0, 0, L * (lift * s - sag * s * s)))
                w = h * .044 * (1.25 - s * .8) * rnd.uniform(.8, 1.25)
                nrm = d * .8 + Vector((0, 0, .7))
                for q in (-1, 0, 1):
                    b.leaf(p, d * (.9 if q else 1.2) + side * q * rnd.uniform(.45, 1.0) + Vector((0, 0, -.50 - rnd.uniform(.2, .6) * (q == 0))), side * .8 + d * (.3 * q) + Vector((0, 0, .25)), w, w * .42, nrm + side * q * .35)
        return b.mesh(f"pine.{seed}", [bark, leaf])
    if kind == "tall":
        R = h * rnd.uniform(.018, .032)
        path = [(rnd.uniform(-.015, .015) * h * t, rnd.uniform(-.015, .015) * h * t, h * t) for t in (0, .012, .03, .08, .2, .4, .6, .8, 1)]
        path[0] = (0, 0, -.3)
        b.tube(path, [R * f for f in (2.2, 1.7, 1.35, 1.1, 1.0, .92, .82, .7, .5)], 14, 0, rnd)
        for i in range(5):                       # roots
            a = 2 * PI * i / 5 + rnd.uniform(-.4, .4)
            d = Vector((math.cos(a), math.sin(a), 0))
            s = Vector((-d.y, d.x, 0)) * rnd.uniform(-.9, .9)
            b.tube([d * R * .6 + Vector((0, 0, R * 1.7)), d * R * 1.4 + Vector((0, 0, R * .75)), (d + s * .2) * R * 2.3 + Vector((0, 0, R * .16)), (d + s * .5) * R * 3.4 + Vector((0, 0, -R * .35)), (d + s) * R * 4.6 + Vector((0, 0, -R * 1.5))],
                   [R * .58, R * .46, R * .30, R * .19, R * .05], 8, 0, rnd)
        for i in range(rnd.randint(2, 5)):       # dead branches
            z, a = h * rnd.uniform(.22, .8), rnd.random() * 6.3
            d = Vector((math.cos(a), math.sin(a), rnd.uniform(-.1, .5)))
            L = h * rnd.uniform(.05, .13)
            b.tube([d * R * .6 + Vector((0, 0, z)), d * L * .5 + Vector((0, 0, z + L * .06)), d * L + Vector((rnd.uniform(-.1, .1), 0, z - L * .05))], [R * .22, R * .13, .004], 5, 0, rnd)
        for i in range(10):                      # its own crown: a trunk that ends in the sky is a pole
            f, a = .56 + .046 * i, i * 2.4 + rnd.uniform(-.4, .4)
            L = h * rnd.uniform(.10, .19) * (1.25 - f * .6) * (i < 9)
            p0, c = Vector((0, 0, h * f)), Vector((math.cos(a) * L, math.sin(a) * L, h * f + L * rnd.uniform(.25, .7)))
            if i < 9:
                b.tube([p0, p0.lerp(c, .5) - Vector((0, 0, L * .05)), c], [R * .40, R * .24, R * .06], 6, 0, rnd)
            _cloud(b, rnd, c, h * rnd.uniform(.065, .10), 210, .30, Vector((0, 0, h * .8)))
        return b.mesh(f"tall.{seed}", [bark, leaf])
    # a crown: branches that divide, clouds of leaves at their ends
    th = h * rnd.uniform(.28, .36)
    bend = Vector((rnd.uniform(-.08, .08), rnd.uniform(-.08, .08), 0)) * h
    if kind != "crown":                      # a crown alone hangs in the roof of the forest
        b.tube([(0, 0, -.2), (0, 0, h * .03), bend * .3 + Vector((0, 0, th * .5)), bend * .7 + Vector((0, 0, th)), bend + Vector((0, 0, h * .62))], [h * .052, h * .034, h * .027, h * .022, h * .008], 10, 0, rnd)
    ends = [(bend + Vector((0, 0, h * .80)), h * .20)]
    n = rnd.randint(6, 8)
    for i in range(n):
        a = 2 * PI * i / n + rnd.uniform(-.35, .35)
        z0 = th * rnd.uniform(.85, 1.25)
        r, z1 = h * rnd.uniform(.20, .32), h * rnd.uniform(.50, .74)
        p0, p2 = bend * .7 + Vector((0, 0, z0)), Vector((math.cos(a) * r, math.sin(a) * r, z1)) + bend
        p1 = p0.lerp(p2, .5) + Vector((0, 0, -.04 * h))
        b.tube([p0, p1, p2], [h * .014, h * .009, h * .003], 6, 0, rnd)
        ends.append((p2, h * rnd.uniform(.13, .19)))
        if kind == "bare":
            for _ in range(5):
                q = p1.lerp(p2, rnd.random())
                e = q + Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.uniform(.3, 1.2))) * h * .06
                b.tube([q, q.lerp(e, .5) + Vector((0, 0, .01 * h)), e], [h * .004, h * .0025, .003], 4, 0, rnd)
    if kind != "bare":
        mid = bend + Vector((0, 0, h * .62))
        for c, r in ends:
            _cloud(b, rnd, c, r, 330, h * .032, mid)
    return b.mesh(f"{kind}.{seed}", [bark, leaf])


def _tuft(kind, seed=0, mat=None, h=.35):
    """grass, fern, flower: one plant."""
    rnd, b = random.Random(seed), _Buf()
    if kind == "fern":
        for i in range(8):
            a = 2 * PI * i / 8 + rnd.uniform(-.3, .3)
            d, s = Vector((math.cos(a), math.sin(a), 0)), Vector((-math.sin(a), math.cos(a), 0))
            L, up = h * rnd.uniform(1.1, 1.6), rnd.uniform(.75, 1.05)
            for j in range(15):
                t = (j + 1) / 15.5
                p = d * L * t * .95 + Vector((0, 0, h * up * math.sin(t * 2.35)))
                w = h * .42 * math.sin(PI * min(1, t * .92 + .10)) ** .8
                for q in (-1, 1):
                    b.leaf(p, s * q + d * .45 + Vector((0, 0, -.25)), d, w, w * .30, Vector((0, 0, 1)) + d * .3, 0)
        return b.mesh(f"fern.{seed}", [mat])
    if kind == "clover":                         # what covers a forest floor: small round leaves close to the ground
        for i in range(64):
            a, r = rnd.random() * 6.3, h * 2.6 * rnd.random() ** .6
            c = Vector((math.cos(a) * r, math.sin(a) * r, h * (.12 + .62 * rnd.random() * (1.15 - r / (h * 2.6)))))
            up = Vector((rnd.gauss(0, .30), rnd.gauss(0, .30), 1)).normalized()
            u1 = up.orthogonal().normalized()
            u2, q = up.cross(u1), h * rnd.uniform(.13, .26)
            b.add([c + (u1 * math.cos(t) + u2 * math.sin(t) * .8) * q for t in (0, 1.05, 2.1, 3.14, 4.2, 5.25)], [tuple(range(6))], 0, [up] * 6)
        return b.mesh(f"clover.{seed}", [mat])
    n = 70 if kind == "grass" else 6
    for i in range(n):
        a, k = rnd.random() * 6.3, rnd.random()
        r = h * (.75 if kind == "grass" else .25) * rnd.random() ** .6
        p, d = Vector((math.cos(a) * r, math.sin(a) * r, 0)), Vector((math.cos(a + rnd.uniform(-1.4, 1.4)), math.sin(a + rnd.uniform(-1.4, 1.4)), 0))
        L, lean = h * (.35 + .75 * k * k + .15 * rnd.random()) * (1.1 - .35 * r / h), rnd.uniform(.10, .85)
        if kind == "flower" and i < 4:
            L, lean = h * rnd.uniform(.75, 1.1), rnd.uniform(.05, .30)
        w = h * (.0125 if kind == "grass" else .010)
        s = Vector((-d.y, d.x, 0))
        q = [p + d * lean * L * t * t + Vector((0, 0, L * t * (1 - .30 * lean * t))) for t in (0, .38, .72, 1)]
        v = [q[0] - s * w, q[0] + s * w, q[1] - s * w * .9, q[1] + s * w * .9, q[2] - s * w * .6, q[2] + s * w * .6, q[3]]
        nn = Vector((0, 0, 1)) + d * .25
        b.add(v, [(0, 1, 3, 2), (2, 3, 5, 4), (4, 5, 6)], 0, [nn] * 7)
        if kind == "flower" and i < 4:
            up, z = Vector((rnd.uniform(-.4, .4), rnd.uniform(-.4, .4), 1)).normalized(), rnd.uniform(.05, .55)      # a flower looks somewhere, not all up
            u1 = up.orthogonal().normalized()
            u2, k = up.cross(u1), rnd.choice((5, 6, 7))
            for j in range(k):                 # petals are round at the end: three faces each, a cup, not a star
                e = 2 * PI * (j + rnd.uniform(-.12, .12)) / k
                o = (u1 * math.cos(e) + u2 * math.sin(e))
                y, g_ = up.cross(o), h * .072 * rnd.uniform(.85, 1.15)
                P = lambda l, x, c: q[3] + o * g_ * l + y * g_ * x + up * g_ * (z * l + c)
                b.add([P(.1, -.10, 0), P(.1, .10, 0), P(.6, .36, .06), P(1.0, .30, .02), P(1.12, 0, -.05), P(1.0, -.30, .02), P(.6, -.36, .06)], [(0, 1, 2, 6), (2, 3, 5, 6), (3, 4, 5)], 1, [up + o * .3] * 7)
            b.add([q[3] + (u1 * math.cos(j) + u2 * math.sin(j)) * h * .020 + up * h * .012 for j in (0, 1.05, 2.1, 3.14, 4.2, 5.25)] + [q[3] + up * h * .026], [(j, (j + 1) % 6, 6) for j in range(6)], 2, [up] * 7)
    return b.mesh(f"{kind}.{seed}", mat if isinstance(mat, list) else [mat])


def _rock(seed=0, mat=None, r=1.0):
    pr = [(max(1e-3, math.sin(PI * i / 14)), -math.cos(PI * i / 14)) for i in range(15)]
    me = _lathe(f"rock.{seed}", pr, mat, 22, cap=False)
    rnd = random.Random(seed)
    cuts = [(Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, .8))).normalized(), rnd.uniform(.45, .85)) for _ in range(13)]
    k = Vector((rnd.uniform(.8, 1.3), rnd.uniform(.7, 1.1), rnd.uniform(.5, .8)))
    for v in me.vertices:
        p = v.co.normalized()
        for n, d in cuts:                        # planes cut away: that is what makes a stone and not a potato
            q = p.dot(n)
            if q > d:
                p = p - n * (q - d) * .96
        v.co = Vector((p.x * k.x, p.y * k.y, p.z * k.z)) * r
    return me


def _plane_cut(name, outline, mat, coll, loc, thick=.02, rot=(PI / 2, 0, 0)):
    """A flat cut-out with a thickness, standing upright. outline: [(x, z), ...]"""
    me = _mesh(name, [(x, z, 0) for x, z in outline], [tuple(range(len(outline)))], mat, False)
    o = _obj(name, me, coll, loc, rot)
    s = o.modifiers.new("thick", "SOLIDIFY")
    s.thickness = thick
    return o


# ------------------------------------------------------------------ sets

# what a photographer would open the lens by in daylight: leaves are dark, snow is bright. sky() adds it to the sun
_EV = {"forest": .9, "meadow": .8, "mountains": .3, "city": .5, "roof": .3, "sea": .2, "snow": -.1, "room": 1.1, "workshop": 1.1}
_COVER = {"forest": .58, "city": .7, "room": .28, "workshop": .28}       # what is left of the light of the sky under leaves, between houses. EEVEE cannot see that, Cycles does


def place(kind, seed=1, hazy=True, keep=False, **o):
    """A place with depth, built towards +Y around (0, 0, 0), where the ground is flat at z = 0 for a character.
    forest   season="summer" "autumn" "spring" "dark"   meadow   season too, flowers=True
    mountains  season too                            snow     cabin=True
    city     a street at night, wet=.8               roof     a flat roof over the lights of a town
    room     window="back" or "left", table=True     sea      a jetty over moving water
    workshop a bench, tools, shelves with parts
    stage    color="#..." a seamless backdrop        theatre  paper scenery in layers on strings
    Everything lies in the collection set.KIND and replaces the set before, unless keep=True. After that sky() for the hour (it opens the lens for the set), light("sky", hero, cam)."""
    f = globals().get("_set_" + kind)
    if not f:
        raise ValueError(f"place {kind!r}? One of " + ", ".join(k[5:] for k in globals() if k.startswith("_set_")))
    if "pic.panes" in bpy.data.collections and (kind == "city" or not keep):     # it holds the glass of the shops too, and nothing goes that is held elsewhere
        bpy.data.collections.remove(bpy.data.collections["pic.panes"])
    for n in [c.name for c in bpy.data.collections if c.name.startswith("set.") and not keep]:
        if n in bpy.data.collections:
            _coll(n)
            if n in bpy.data.collections and n != "set." + kind:
                bpy.data.collections.remove(bpy.data.collections[n])
                for a in [c.name for c in bpy.data.collections if c.name.startswith("air.")]:      # its weather goes with it
                    if a in bpy.data.collections:
                        _coll(a)
    col = _coll("set." + kind)
    dens = f(col, random.Random(seed), seed, **o)
    _S()["pic_set"], _S()["pic_ev"] = kind, _EV.get(kind, 0.0)
    if hazy and dens:
        haze(*dens)
    return col


_SEASON = {"summer": ("#4f7a2c", "#8aa83c", "#3a4a20", "#5e6d2c", "#6b5a3a"), "autumn": ("#b5551c", "#e0a02e", "#5a4a22", "#8a6a2c", "#7a5a34"),
           "dark": ("#20402e", "#3c6040", "#1e2a1c", "#33442a", "#3a3226"), "spring": ("#7fa53e", "#b8c95a", "#4c6428", "#7f9638", "#7a6844")}


def _set_forest(col, rnd, seed, season="summer"):
    lf, lt, lo, hi, pth = _one(season, _SEASON, "season")
    bark, leaf = _bark(), _leafy("pic.leaf." + season, lf, lt)
    fern, grass = _leafy("pic.fern." + season, lf if season != "autumn" else "#6a6a26", lt, .4), _leafy("pic.blade." + season, hi, lt, .3, .6)
    low, old = _leafy("pic.leaf.low." + season, _mix(_rgb(lf), _rgb(hi), .5), lt, None, .5), _leafy("pic.leaf.old", "#8a6038", "#c49a5a", None, .4)

    def H(x, y):
        r = np.sqrt(x ** 2 + y ** 2)
        n = _noise2(x / 9 + 40, y / 9 + 40, seed, 5) - .5
        w = np.clip((np.abs(x + np.sin(y * .35) * .5) - 1.2) / 3, 0, 1)
        return (n * 1.9 + w * w * .55) * np.clip((r - 1.4) / 5, 0, 1) * (.25 + .75 * w)
    s = np.sinh(np.linspace(-3.2, 3.2, 170)) / math.sinh(3.2)
    _obj("ground", _grid("ground", s * 70, s * 70 + 8, H, _ground("pic.floor." + season, lo, hi, lf if season == "autumn" else None, .8, .9, path=pth)), col)
    h = lambda x, y: float(H(np.array([float(x)]), np.array([float(y)]))[0])
    free = lambda x, y: abs(x) > (1.5 + .42 * abs(y) if y < 0 else 1.25 + .02 * y) and math.hypot(x, y) > 2.6
    near = _spots(52, ((-17, 17), (-9, 22)), free, seed, 2.0)
    far = _spots(300, ((-55, 55), (20, 74)), lambda x, y: abs(x) > 1.6, seed + 1, 1.9)
    back = _spots(150, ((-45, 45), (-55, -11)), lambda x, y: abs(x) > 2.2 + .22 * min(-y, 20), seed + 15, 2.2)       # for the shot from the other side
    trunks = [_tree("tall", 19, seed + i, bark, leaf) for i in range(5)]
    _scatter("trunks", [(x, y, h(x, y)) for x, y in near + far + back], trunks, col, (.7, 1.25), tilt=.05, seed=seed)
    young = [_tree("leaf", 3.2, seed + 9 + i, bark, leaf) for i in range(3)]
    _scatter("young trees", [(x, y, h(x, y) - .05) for x, y in _spots(46, ((-26, 26), (1, 44)), lambda x, y: abs(x) > 2.6 + .1 * y, seed + 2, 2.4) + _spots(24, ((-26, 26), (-44, -12)), lambda x, y: abs(x) > 4, seed + 16, 2.4)], young, col, (.5, 1.25), .06, seed)
    # the roof of leaves: clouds of leaves high up, with holes for the sun
    roof = [bpy.data.objects.new(m.name, m) for m in (_tree("crown", 9, seed + 20 + i, bark, leaf) for i in range(2))]
    for q in roof:                                   # the crowns of the trunks throw shade enough: this way the sun reaches the floor in patches
        q.visible_shadow = False
    _scatter("roof", [(x, y, 9.5 + 3 * rnd.random()) for x, y in _spots(96, ((-34, 34), (-46, 60)), None, seed + 3, 4.6)], roof, col, (.8, 1.3), .03, seed)
    wild = lambda x, y: abs(x + math.sin(y * .35) * .5) > .95 + .5 * rnd.random() and math.hypot(x, y) > 1.1
    _scatter("ferns", [(x, y, h(x, y)) for x, y in _spots(620, ((-13, 13), (-22, 26)), lambda x, y: wild(x, y) and _noise2(np.array([x / 4.0 + 9]), np.array([y / 4.0 + 9]), seed + 5, 2)[0] > .45, seed + 4, .5)],
             [_tuft("fern", seed + i, fern, .34) for i in range(4)], col, (.55, 1.25), .07, seed, .2)
    lush = lambda x, y, k: _noise2(np.array([x / 2.6 + 30]), np.array([y / 2.6 + 30]), seed + 12, 3)[0] > k
    _scatter("grass", [(x, y, h(x, y)) for x, y in _spots(3000, ((-11, 11), (-6, 20)), lambda x, y: wild(x, y) and lush(x, y, .50), seed + 6)], [_tuft("grass", seed + i, grass, .19) for i in range(4)], col, (.45, 1.35), .10, seed, .2)
    _scatter("low leaves", [(x, y, h(x, y)) for x, y in _spots(7000, ((-12, 12), (-15, 22)), lambda x, y: wild(x, y) and lush(x, y, .33), seed + 13)], [_tuft("clover", seed + i, low, .10) for i in range(4)], col, (.6, 1.5), 0, seed, .12, clear=False)
    if season != "autumn":
        _scatter("fallen leaves", [(x, y, h(x, y) + .010) for x, y in _spots(1800, ((-9, 9), (-6, 15)), None, seed + 8)], [_fallen(seed + i, old) for i in range(3)], col, (.5, 1.1), 0, seed, .5, clear=False)
    _scatter("twigs", [(x, y, h(x, y) + .012) for x, y in _spots(420, ((-9, 9), (-5, 15)), None, seed + 14)], [_twig(seed + i, bark) for i in range(3)], col, (.5, 1.6), 0, seed, .1, clear=False)
    st = _rockmat()
    _scatter("stones", [(x, y, h(x, y) - .04) for x, y in _spots(60, ((-12, 12), (-5, 26)), wild, seed + 7, .8)], [_rock(seed + i, st) for i in range(4)], col, (.08, .42), 0, seed, .3)
    if season == "autumn":
        _scatter("fallen leaves", [(x, y, h(x, y) + .012) for x, y in _spots(3500, ((-8, 8), (-6, 14)), None, seed + 8)], [_fallen(seed + i, leaf) for i in range(3)], col, (.6, 1.3), 0, seed, .5, clear=False)
    return (.017, 5, 26)


def _twig(seed, mat):
    b, rnd = _Buf(), random.Random(seed)
    p = [Vector((x * .11, rnd.uniform(-.025, .025), rnd.uniform(0, .015))) for x in range(-1, 3)]
    b.tube(p, [.006, .0055, .004, .002], 5, 0, rnd)
    b.tube([p[1], p[1] + Vector((.05, .05, .01)), p[1] + Vector((.13, .08, .012))], [.0035, .003, .001], 4, 0, rnd)
    return b.mesh(f"twig.{seed}", [mat])


def _fallen(seed, mat):
    b, rnd = _Buf(), random.Random(seed)
    b.leaf((0, 0, 0), (1, rnd.uniform(-.2, .2), .1), (0, 1, .1), .075, .05, (0, 0, 1), 0, .3)
    return b.mesh(f"fallen.{seed}", [mat])


def _rockmat(name="pic.rock", color="#77736a", moss=True, snow=0.0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    g = _G(m.node_tree, True)
    p = g("ShaderNodeTexCoord").outputs["Object"]
    n, f = g.noise(p, 2.2, 7, .62), g.noise(p, 17, 6, .7)
    h = g.m("ADD", g.m("MULTIPLY", n, .7), g.m("MULTIPLY", f, .3))
    c = g.mix(g.range(h, .36, .64), g.mix(1.0, _rgb(color), .35, "MULTIPLY"), g.mix(.2, _rgb(color), 1.0))
    if moss:
        up = g("ShaderNodeSeparateXYZ", Vector=g("ShaderNodeNewGeometry").outputs["Normal"]).outputs[2]
        c = g.mix(g.range(g.m("ADD", up, g.m("MULTIPLY", f, .8)), .95, 1.25), c, g.mix(f, _rgb("#4d5a24"), _rgb("#7d8a3a")))
    g("ShaderNodeOutputMaterial", Surface=g("ShaderNodeBsdfPrincipled", Base_Color=c, Roughness=.88, Normal=g("ShaderNodeBump", Strength=.8, Distance=.08, Height=h)))
    m["pic_color"] = list(_rgb(color))
    g.tidy()
    return m


def _peakmat(name, rock="#5d5a5e", snowline=.45, green=None, top=1.0):
    """Rock with layers, snow where it can lie, meadow below."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    g = _G(m.node_tree, True)
    p = g("ShaderNodeTexCoord").outputs["Object"]
    up = g("ShaderNodeSeparateXYZ", Vector=g("ShaderNodeNewGeometry").outputs["Normal"]).outputs[2]
    z = g.m("DIVIDE", g("ShaderNodeSeparateXYZ", Vector=p).outputs[2], top)
    q = g.v("SCALE", p, scale=1 / top)
    n = g.noise(q, 9, 8, .62)
    bent = lambda k, w: g.v("ADD", g.v("MULTIPLY", q, k), g.v("SCALE", g.noise(q, 7, 4, color=True), scale=w))
    lay = g.range(g.noise(bent((3, 3, 34), 1.6), 1.0, 6, .70), .43, .57)
    cut = lambda k, w: g.range(g.m("ABSOLUTE", g.m("SUBTRACT", g.noise(bent(k, w), 1.0, 5, .60), .5)), 0.0, .13, smooth=False)      # a crease where the noise crosses its middle
    rib = g.m("ADD", g.m("MULTIPLY", cut((13, 13, 3.5), 1.2), .6), g.m("MULTIPLY", cut((34, 34, 9), 2.4), .4))
    form = g.m("ADD", g.m("ADD", g.m("MULTIPLY", n, .30), g.m("MULTIPLY", lay, .16)), g.m("MULTIPLY", rib, .54))
    c = g.mix(g.range(form, .30, .72), g.mix(1.0, _rgb(rock), .30, "MULTIPLY"), g.mix(.28, _rgb(rock), _rgb("#c9b8a8")))
    cr = g("ShaderNodeAttribute", {"attribute_name": "crest"}).outputs[2]
    c = g.mix(1.0, c, g.range(cr, .15, .80, .35, 1.45, False), "MULTIPLY")
    if green:
        c = g.mix(g.range(g.m("ADD", z, g.m("MULTIPLY", g.m("SUBTRACT", n, .5), .7)), .34, .20), c, g.mix(n, _rgb(green), g.mix(1.0, _rgb(green), .5, "MULTIPLY")))
    sn = g.m("ADD", g.m("MULTIPLY", g.m("SUBTRACT", z, snowline), 1.5), g.m("ADD", g.m("MULTIPLY", g.m("SUBTRACT", up, .66), 1.5), g.m("ADD", g.m("MULTIPLY", g.m("SUBTRACT", .5, cr), .8), g.m("MULTIPLY", g.m("SUBTRACT", n, .5), 2.0))))
    c = g.mix(g.range(sn, -.08, .14), c, _rgb("#eef3fa"))
    b = g("ShaderNodeBsdfPrincipled", Base_Color=c, Roughness=.85, Normal=g("ShaderNodeBump", Strength=.9, Distance=.030 * top, Height=g.m("ADD", form, g.m("MULTIPLY", g.noise(q, 60, 5, .7), .22))))
    g("ShaderNodeOutputMaterial", Surface=b)
    m["pic_color"] = list(_rgb(rock))
    g.tidy()
    return m


def _range(name, y0, y1, width, top, seed, mat, col, base=0.0, valley=.0, nx=300, ny=110):
    """Mountains all around, y0 to y1 metres away: the full height before us (+Y), lower behind, so that the shot from the
    other side has a background too. valley: how deep the middle lies open, width: how wide."""
    s = np.linspace(-1, 1, nx * 3 // 2)
    A, R = np.meshgrid(PI * (.42 * s + .58 * s ** 3), np.linspace(y0, y1, ny))
    X, Y = R * np.sin(A), R * np.cos(A)
    t = (R - y0) / (y1 - y0)
    env = np.sin(np.clip(t, 0, 1) * PI) ** 1.1 * (.55 + .45 * np.clip((np.cos(A) + .5) / .8, 0, 1))
    q = top * 1.5
    wx, wy = _noise2(X / q * 1.3 + 7, Y / q * 1.3, seed + 11, 4) - .5, _noise2(X / q * 1.3, Y / q * 1.3 + 31, seed + 12, 4) - .5
    a = _noise2(X / q + 50 + seed + wx * .7, Y / q + 50 + wy * .7, seed, 8, True, .56)
    b = _noise2(X / (q * 2.6) + 90, Y / (q * 9) + 90, seed + 3, 2)
    Z = top * env * (a * 1.15 + .08) * (.35 + 1.1 * b) * (1 - valley * np.exp(-(X / (width * .10)) ** 2) * (Y > 0))
    da, dr = np.abs(np.diff(A, axis=1)) * R[:, 1:] * 1.25, (y1 - y0) / (ny - 1) * 1.25     # rock falls until the slope is about 50 degrees: no needles
    for _ in range(40):
        Z[:, 1:] = np.minimum(Z[:, 1:], Z[:, :-1] + da)
        Z[:, :-1] = np.minimum(Z[:, :-1], Z[:, 1:] + da)
        Z[1:] = np.minimum(Z[1:], Z[:-1] + dr)
        Z[:-1] = np.minimum(Z[:-1], Z[1:] + dr)
    n, m = Z.shape
    i = np.arange(n * m).reshape(n, m)
    f = np.stack([i[:-1, :-1], i[:-1, 1:], i[1:, 1:], i[1:, :-1]], -1).reshape(-1, 4)
    me = _mesh(name, np.stack([X, Y, base + Z], -1).reshape(-1, 3), f.tolist(), mat)
    z = Z
    q = z.copy()
    for _ in range(6):                           # height against its neighbourhood: crests catch light, gullies are dark
        q = (np.roll(q, 1, 0) + np.roll(q, -1, 0) + np.roll(q, 1, 1) + np.roll(q, -1, 1) + q) / 5
    d = (z - q) / (np.std(z - q) + 1e-6)
    me.attributes.new("crest", "FLOAT", "POINT").data.foreach_set("value", np.clip(d * .25 + .5, 0, 1).astype("f").ravel())
    return _obj(name, me, col)


def _set_mountains(col, rnd, seed, season="summer", pines=True):
    lf, lt, lo, hi, _ = _one(season, _SEASON, "season")
    rk = _rockmat()

    def H(x, y):
        r = np.hypot(x, y)
        out = np.hypot(x * .72, np.maximum(y, 0))                    # a shoulder of the mountain: it falls away on three sides
        edge = 9 + 2.5 * np.sin(x * .3 + seed)
        drop = np.clip((out - edge) / 30, 0, 3)
        n = _noise2(x / 7 + 20, y / 7 + 20, seed, 6) - .5
        return n * 1.1 * np.clip((r - 1.5) / 5, 0, 1) - drop ** 1.15 * 26 + np.clip(-y - 7, 0, 60) * .22
    s = np.sinh(np.linspace(-3, 3, 150)) / math.sinh(3)
    _obj("ledge", _grid("ledge", s * 80, s * 60 + 10, H, _ground("pic.alp." + season, _mix(_rgb(lo), _rgb("#141a0c"), .5), _mix(_rgb(lo), _rgb(hi), .25), _mix(_rgb(lo), _rgb("#5c5344"), .5), 1.0)), col)
    h = lambda x, y: float(H(np.array([float(x)]), np.array([float(y)]))[0])
    gm = _leafy("pic.blade." + season, _mix(_rgb(hi), _rgb(lt), .35), lt, .3, .62)
    fl = [_leafy("pic.petal." + c, c, c, None, .5) for c in ("#e8d8f0", "#f0c33c", "#b45ad0")]
    heart = material("matte", "#d8962a", "pic.petal.heart")
    ok = lambda x, y: math.hypot(x, y) > .55
    _scatter("grass", [(x, y, h(x, y)) for x, y in _spots(12000, ((-13, 13), (-8, 13)), ok, seed + 1)], [_tuft("grass", seed + i, gm, .17) for i in range(4)], col, (.5, 1.4), .16, seed, .25)
    _scatter("flowers", [(x, y, h(x, y)) for x, y in _spots(330, ((-11, 11), (-6, 11)), lambda x, y: ok(x, y) and _noise2(np.array([x / 3.0]), np.array([y / 3.0 + 60]), seed, 2)[0] > .5, seed + 2)],
             [_tuft("flower", seed + i, [gm, fl[i % 3], heart], .26) for i in range(6)], col, (.6, 1.2), .16, seed, .2)
    _scatter("stones", [(x, y, h(x, y) - .05) for x, y in _spots(46, ((-14, 14), (-4, 14)), lambda x, y: math.hypot(x, y) > 2.4, seed + 3, 1.2)], [_rock(seed + i, rk) for i in range(4)], col, (.10, .75), 0, seed, .3)
    if pines:
        bark, nd = _bark("pic.bark.pine", "#4a382c", much=.2), _leafy("pic.needles", "#1f3a26", "#3f5c30", None, .2)
        pn = [_tree("pine", 9, seed + i, bark, nd) for i in range(3)]
        pts = [(x, y, h(x, y) - .2) for x, y in _spots(12, ((-22, 22), (5, 16)), lambda x, y: abs(x) > 6.5, seed + 4, 2.2)]
        _scatter("pines", pts, pn, col, (.55, 1.1), .012, seed)
    vm = _peakmat("pic.hills." + season, "#6a6a5a", 9, _mix(_rgb("#41582c"), _rgb(hi), .0 if season == "summer" else .6), 160)
    _range("near hills", 90, 520, 1500, 170, seed + 1, vm, col, -75, .55)
    if pines:                                    # a wood on the hills gives them their size
        from mathutils.bvhtree import BVHTree
        me = next(o for o in col.objects if o.name.startswith("near hills")).data
        tree = BVHTree.FromPolygons([v.co for v in me.vertices], [q.vertices for q in me.polygons])
        keep = []
        for x, y in _spots(5200, ((-420, 420), (-60, 330)), lambda x, y: math.hypot(x, y) > 125, seed + 5):
            hit = tree.ray_cast(Vector((x, y, 900)), Vector((0, 0, -1)))[0]
            if hit and _noise2(np.array([x / 60.0 + 7]), np.array([y / 60.0 + 7]), seed, 3)[0] > .47:
                keep.append((x, y, hit.z - .5))
        _scatter("wood", keep, pn, col, (1.0, 2.0), 0, seed)
    _range("mountains", 600, 1500, 3600, 560, seed + 2, _peakmat("pic.peaks", "#66616a", .30, None, 560), col, -120, .45, 420, 150)
    _range("far mountains", 1900, 3600, 8200, 1300, seed + 7, _peakmat("pic.peaks.far", "#62626e", .18, None, 1300), col, -200, .15, 420, 120)
    return (.00036, 20, 420)


def _set_meadow(col, rnd, seed, season="summer", flowers=True, tree=True):
    lf, lt, lo, hi, pth = _one(season, _SEASON, "season")

    def H(x, y):
        r = np.hypot(x, y)
        n = _noise2(x / 34 + 20, y / 34 + 20, seed, 4) - .5
        far = np.clip((y - 14) / 60, 0, 6)
        return n * 9 * np.clip((r - 2) / 22, 0, 1) + far * 1.6 + (_noise2(x / 5 + 5, y / 5 + 5, seed + 1, 3) - .5) * .35 * np.clip((r - 1.2) / 4, 0, 1)
    s = np.sinh(np.linspace(-4, 4, 190)) / math.sinh(4)
    _obj("meadow", _grid("meadow", s * 380, s * 320 + 40, H, _ground("pic.meadow." + season, lo, hi, None, .5, .7, path=pth)), col)
    h = lambda x, y: float(H(np.array([float(x)]), np.array([float(y)]))[0])
    gm = _leafy("pic.blade." + season, hi, lt, .34, .62)
    ok = lambda x, y: abs(x + math.sin(y * .35) * .5) > .75
    _scatter("grass", [(x, y, h(x, y)) for x, y in _spots(16000, ((-18, 18), (-8, 28)), ok, seed + 1)], [_tuft("grass", seed + i, gm, .30) for i in range(4)], col, (.45, 1.15), .20, seed, .25)
    _scatter("far grass", [(x, y, h(x, y)) for x, y in _spots(6000, ((-55, 55), (24, 90)), None, seed + 2)], [_tuft("grass", seed + i, gm, .5) for i in range(3)], col, (.6, 1.4), .15, seed, .2)
    if flowers:
        fl = [_leafy("pic.petal." + c, c, c, None, .5) for c in ("#f4efe6", "#e24b3a", "#f0c33c", "#7f6ad8")]
        heart = material("matte", "#d8962a", "pic.petal.heart")
        _scatter("flowers", [(x, y, h(x, y)) for x, y in _spots(3800, ((-16, 16), (-6, 28)), lambda x, y: ok(x, y) and _noise2(np.array([x / 4.0]), np.array([y / 4.0 + 60]), seed, 2)[0] > .42, seed + 3)],
                 [_tuft("flower", seed + i, [gm, fl[i % 4], heart], .36) for i in range(8)], col, (.6, 1.25), .2, seed, .2)
    bark, leaf = _bark(), _leafy("pic.leaf." + season, lf, lt)
    if tree:
        o = _obj("the tree", _tree("leaf", 8.5, seed + 3, bark, leaf), col, (4.6, 10, h(4.6, 10) - .1))
        o["pic_note"] = "stands on the third of a wide picture"
    tr = [_tree("leaf", 8, seed + 30 + i, bark, leaf) for i in range(3)]
    _scatter("trees", [(x, y, h(x, y) - .2) for x, y in _spots(150, ((-150, 150), (45, 260)), lambda x, y: _noise2(np.array([x / 40.0]), np.array([y / 40.0 + 9]), seed, 2)[0] > .52, seed + 4, 4)], tr, col, (.7, 1.5), .02, seed)
    _range("hills", 330, 1000, 2600, 120, seed + 1, _peakmat("pic.hills.soft", "#6a705a", 9, "#4f6a34", 130), col, -6, 0, 260, 60)
    _range("blue hills", 1100, 2600, 6000, 420, seed + 4, _peakmat("pic.hills.blue", "#5a6070", 3, "#42583c", 420), col, -20, 0, 300, 60)
    return (.0016, 15, 260)


def _set_snow(col, rnd, seed, cabin=True, pines=True):
    sm = material("snow", "#e9eff8", "pic.snow", size=2.0)

    def H(x, y):
        r = np.hypot(x, y)
        n = _noise2(x / 22 + 20, y / 22 + 20, seed, 4) - .5
        return n * 5 * np.clip((r - 2) / 14, 0, 1) + np.clip((y - 16) / 40, 0, 8) * 2.4 + (_noise2(x / 2.6, y / 6 + 5, seed + 1, 3) - .5) * .16 * np.clip((r - .8) / 2, 0, 1)
    s = np.sinh(np.linspace(-3.4, 3.4, 210)) / math.sinh(3.4)
    _obj("snowfield", _grid("snowfield", s * 160, s * 130 + 30, H, sm), col)
    h = lambda x, y: float(H(np.array([float(x)]), np.array([float(y)]))[0])
    if pines:
        bark = _bark("pic.bark.pine", "#4a382c", much=0)
        nd = _leafy("pic.needles.snow", "#1d3530", "#35524a", None, .1)
        g = _G(nd.node_tree)                      # snow lies on what looks up
        b, src = _base(nd)
        up = g("ShaderNodeSeparateXYZ", Vector=g("ShaderNodeNewGeometry").outputs["Normal"]).outputs[2]
        nn = g.noise(g("ShaderNodeTexCoord").outputs["Object"], 3.0, 3)
        g.put(b.inputs["Base Color"], g.mix(g.range(g.m("ADD", up, g.m("MULTIPLY", nn, .7)), .82, 1.10), src, _rgb("#eaf0fa")))
        pn = [_tree("pine", 8, seed + i, bark, nd) for i in range(4)]
        _scatter("pines", [(x, y, h(x, y) - .15) for x, y in _spots(260, ((-60, 60), (8, 110)), lambda x, y: abs(x - 1) > 2.6 + .05 * y and not (cabin and math.hypot(x + 7.5, y - 23) < 6.5), seed + 4, 2.6) + _spots(120, ((-60, 60), (-90, -13)), lambda x, y: abs(x) > 3.5, seed + 6, 2.6)], pn, col, (.45, 1.25), .01, seed)
        _scatter("near pines", [(x, y, h(x, y) - .1) for x, y in ((-6.2, 6.5), (7.2, 7.5), (9.5, 4.0), (-9.5, 3.5))], pn, col, (.6, 1.0), .012, seed + 1)
    if cabin:
        _cabin(col, (-7.5, 23, h(-7.5, 23) - .1), sm)
    _range("mountains", 260, 1000, 2600, 330, seed + 2, _peakmat("pic.peaks.snow", "#626a78", .02, None, 330), col, -30, .3, 300, 110)
    return (.0075, 5, 60)


def _cabin(col, at, snow):
    wood = material("wood", "#6a452c", "pic.cabin.wood", size=2.5)
    glow = material("glow", "#ffb257", "pic.cabin.light", glow=5.0)
    root = _obj("cabin", None, col, at, (0, 0, .5))
    def add(n, me, loc=(0, 0, 0), rot=(0, 0, 0)):
        o = _obj(n, me, col, loc, rot)
        o.parent = root
        return o
    for i in range(9):
        add("log", _box("log", (4.6, 3.6, .25), wood, .11, 3), (0, 0, .13 + i * .25))
    me = _mesh("gable", [(-2.3, -1.8, 2.25), (-2.3, 1.8, 2.25), (-2.3, 0, 3.7), (2.3, -1.8, 2.25), (2.3, 1.8, 2.25), (2.3, 0, 3.7)], [(0, 2, 1), (3, 4, 5), (0, 3, 5, 2), (1, 2, 5, 4)], wood, False)
    add("gable", me)
    for s in (1, -1):
        add("roof", _box("roof", (5.4, 2.75, .34), snow, .15, 3), (0, s * 1.08, 3.05), (s * -.68, 0, 0))
    for x in (-1.2, 1.1):
        add("window", _box("window", (.75, .05, .75), glow), (x, -1.83, 1.35))
        for a, b in ((.05, .9), (.9, .05)):
            add("bar", _box("bar", (a, .08, b), wood), (x, -1.85, 1.35))
    add("chimney", _box("chimney", (.5, .5, 1.3), material("stone", "#6a625c", "pic.cabin.stone"), .05), (1.3, .5, 3.7))
    L = bpy.data.lights.new("cabin light", "AREA")
    L.size, L.energy, L.exposure, L.use_temperature, L.temperature = 1.6, PI ** 2 * 9, -.2, True, 2300
    o = add("cabin light", L, (0, -2.1, 1.5), (math.radians(68), 0, 0))
    o.visible_camera = False


def _facade(name, wall, lit=.42, cool=.25, w=1.6, h=3.1, bright=3.0):
    """A house front by shader: floors, frames, some windows lit, curtains, no two alike."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    g = _G(m.node_tree, True)
    p = g("ShaderNodeSeparateXYZ", Vector=g("ShaderNodeTexCoord").outputs["Object"])
    n = g("ShaderNodeSeparateXYZ", Vector=g("ShaderNodeTexCoord").outputs["Normal"])
    side = g.m("GREATER_THAN", g.m("ABSOLUTE", n.outputs[0]), .5)
    u = g.m("ADD", g.m("MULTIPLY", p.outputs[1], side), g.m("MULTIPLY", p.outputs[0], g.m("SUBTRACT", 1.0, side)))
    u, v = g.m("DIVIDE", g.m("ADD", u, 200.0), w), g.m("DIVIDE", p.outputs[2], h)
    cu, cv = g.m("FLOOR", u), g.m("FLOOR", v)
    fu, fv = g.m("FRACT", u), g.m("FRACT", v)
    oi = g("ShaderNodeObjectInfo").outputs["Random"]
    # whole numbers only: white noise looks at the last bit, and there every chip and every engine rounds differently
    wn = g("ShaderNodeTexWhiteNoise", {"noise_dimensions": "3D"}, Vector=g("ShaderNodeCombineXYZ", X=cu, Y=cv, Z=g.m("ADD", g.m("FLOOR", g.m("MULTIPLY", oi, 997.0)), g.m("MULTIPLY", side, 1000.0))))
    r = g("ShaderNodeSeparateColor", Color=wn.outputs["Color"])
    box = lambda a, lo, hi, e=.015: g.m("MULTIPLY", g.range(a, lo - e, lo + e), g.range(a, hi + e, hi - e))
    frame = g.m("MULTIPLY", box(fu, .18, .82), box(fv, .20, .86))
    glass = g.m("MULTIPLY", g.m("MULTIPLY", box(fu, .22, .78), box(fv, .23, .83)), g.m("SUBTRACT", 1.0, g.m("MAXIMUM", box(fu, .488, .512, .006), box(fv, .60, .618, .006))))
    wall_ = g.m("LESS_THAN", g.m("ABSOLUTE", n.outputs[2]), .5)
    up = g.m("GREATER_THAN", cv, .5)
    glass = g.m("MULTIPLY", g.m("MULTIPLY", glass, wall_), up)
    on = g.m("LESS_THAN", r.outputs[0], lit)
    warm = g.mix(g.range(r.outputs[1], 0, 1, 0, 1, False), _rgb("#ff9a3c"), _rgb("#ffd79a"))
    tone = g.mix(g.m("LESS_THAN", r.outputs[2], cool), warm, _rgb("#9fd0ff"))
    wn2 = g("ShaderNodeSeparateColor", Color=g("ShaderNodeTexWhiteNoise", {"noise_dimensions": "3D"}, Vector=g("ShaderNodeCombineXYZ", X=cu, Y=cv, Z=g.m("ADD", g.m("FLOOR", g.m("MULTIPLY", oi, 997.0)), g.m("ADD", 5000.0, g.m("MULTIPLY", side, 1000.0))))).outputs["Color"])
    wx, wz = g.range(fu, .22, .78, 0, 1, False), g.range(fv, .23, .83, 0, 1, False)
    dx, dz = g.m("SUBTRACT", wx, g.range(wn2.outputs[0], 0, 1, .15, .85, False)), g.m("SUBTRACT", wz, g.range(wn2.outputs[1], 0, 1, .45, .95, False))
    lamp = g.m("EXPONENT", g.m("MULTIPLY", g.m("ADD", g.m("MULTIPLY", dx, dx), g.m("MULTIPLY", g.m("MULTIPLY", dz, dz), 1.6)), -5.0))      # where the lamp of this room hangs
    room = g.m("MULTIPLY", g.m("ADD", .20, g.m("MULTIPLY", lamp, 1.1)), g.range(wz, 0, .35, .45, 1.0))
    edge_ = g.m("ADD", .08, g.m("MULTIPLY", wn2.outputs[2], .26))                          # curtains at both sides, in folds
    cl_ = g.range(g.m("MINIMUM", wx, g.m("SUBTRACT", 1.0, wx)), edge_, g.m("SUBTRACT", edge_, .02))
    fold = g.m("ADD", .30, g.m("MULTIPLY", g.m("SINE", g.m("MULTIPLY", wx, 95.0)), .10))
    blind = g.m("MULTIPLY", g.range(wz, g.m("SUBTRACT", 1.0, g.m("MULTIPLY", wn2.outputs[0], .75)), g.m("SUBTRACT", 1.01, g.m("MULTIPLY", wn2.outputs[0], .75))), g.m("GREATER_THAN", wn2.outputs[1], .62))
    curtain = g.m("ADD", g.m("MULTIPLY", g.m("ADD", g.m("MULTIPLY", room, g.m("SUBTRACT", 1.0, cl_)), g.m("MULTIPLY", fold, cl_)), g.m("SUBTRACT", 1.0, blind)), g.m("MULTIPLY", blind, .42))
    e = g.m("MULTIPLY", g.m("MULTIPLY", on, glass), g.m("MULTIPLY", curtain, g.m("MULTIPLY", g.m("ADD", .22, g.m("POWER", r.outputs[1], 2.5)), bright * 1.35)))
    pp = g("ShaderNodeTexCoord").outputs["Object"]
    brick = g("ShaderNodeTexBrick", Vector=g("ShaderNodeCombineXYZ", X=g.m("MULTIPLY", u, w), Y=p.outputs[2], Z=0.0), Color1=(1, 1, 1, 1), Color2=(.55, .55, .55, 1), Mortar=(.35, .35, .35, 1), Scale=4.0, Mortar_Size=.012, Brick_Width=.9, Row_Height=.3)
    dirt = g.range(g.noise(g.v("MULTIPLY", pp, (1, 1, .25)), .8, 6, .7), .3, .7, .55, 1.2, False)
    c = g.mix(1.0, g.mix(.7, _rgb(wall), g.mix(1.0, _rgb(wall), brick.outputs[0], "MULTIPLY")), dirt, "MULTIPLY")
    c = g("ShaderNodeHueSaturation", Color=c, Hue=g.range(oi, 0, 1, .47, .53, False), Value=g.range(oi, 0, 1, .6, 1.35, False)).outputs[0]
    c = g.mix(g.m("MULTIPLY", frame, wall_), c, g.mix(1.0, c, 1.7, "MULTIPLY"))
    c = g.mix(glass, c, _rgb("#0a0d14"))
    b = g("ShaderNodeBsdfPrincipled", Base_Color=c, Roughness=g.range(glass, 0, 1, .85, .08), Emission_Color=tone, Emission_Strength=e)
    g.put(b.inputs["Normal"], g("ShaderNodeBump", Strength=.5, Distance=.06, Height=g.m("ADD", g.m("MULTIPLY", frame, .6), g.m("SUBTRACT", g.m("MULTIPLY", brick.outputs[1], -.3), g.m("MULTIPLY", glass, 1.0)))))
    g("ShaderNodeOutputMaterial", Surface=b)
    m["pic_color"] = list(_rgb(wall))
    g.tidy()
    return m


def _shop(name, col, at, side, w, h, color, rnd, metal, wall):
    """A bay window one can look into: lit back wall, shelves, bottles, boxes, pots, books. side: +1 it looks to -X."""
    deep, b = .62, _Buf()
    c = _rgb(color)
    x = lambda d: -d if side > 0 else d                      # d: metres from the house towards the street
    def box(d, y, z, sx, sy, sz, mat):
        v = [(x(d) + i * sx / 2, y + j * sy / 2, z + k * sz / 2) for k in (-1, 1) for j in (-1, 1) for i in (-1, 1)]
        b.add(v, [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)], mat)
    def pot(d, y, z, prof, mat, n=10):
        v = [(x(d) + r * math.cos(2 * PI * k / n), y + r * math.sin(2 * PI * k / n), z + q) for r, q in prof for k in range(n)]
        b.add(v, [(i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k) for i in range(len(prof) - 1) for k in range(n)], mat)
    box(.02, 0, h / 2, .02, w, h, 1)                         # back wall, floor, ceiling with the light
    box(deep / 2, 0, .02, deep, w, .04, 2)
    box(deep / 2, 0, h - .02, deep, w, .04, 2)
    box(deep * .55, 0, h - .07, .10, w * .8, .03, 3)
    for z in (.04, h * .36, h * .66):
        low = z < .1
        if not low:
            box(.16, 0, z, .28, w * .94, .025, 2)
        y = -w * .45
        while y < w * .44:
            r = rnd.uniform(.03, .075) * (1.35 if low else 1)
            if rnd.random() < .16:
                y += rnd.uniform(.08, .3)
                continue
            d, t = (rnd.uniform(.16, deep - .14) if low else .16 + rnd.uniform(-.04, .04)), min(h * .26, r * rnd.uniform(1.6, 5.0))
            y += r * 1.1
            kind, mat = rnd.random(), 4 + rnd.randrange(6)
            if kind < .38:
                box(d, y, z + .013 + t / 2, r * 1.5, r * 1.9, t, mat)
            elif kind < .72:
                pot(d, y, z + .013, [(.001, 0), (r, 0), (r, t * .60), (r * .36, t * .78), (r * .36, t), (.001, t)], mat)
            else:
                pot(d, y, z + .013, [(.001, 0), (r * .7, 0), (r * 1.1, t * .35), (r * .8, t * .62), (r * .95, t * .68), (.001, t * .66)], mat)
            y += r * 1.1 + rnd.uniform(.01, .05)
    def glowing(n, base, st):                                 # lit from its own ceiling: lighter above, darker in the corners. The object gives the color of the light
        m = bpy.data.materials.get(n) or bpy.data.materials.new(n)
        g = _G(m.node_tree, True)
        q, c = g("ShaderNodeSeparateXYZ", Vector=g("ShaderNodeTexCoord").outputs["Generated"]), g("ShaderNodeObjectInfo").outputs["Color"]
        f = g.m("MULTIPLY", g.range(q.outputs[2], .0, 1, .22, 1.0), g.range(g.m("ABSOLUTE", g.m("SUBTRACT", q.outputs[1], .5)), .55, .10, .30, 1.0))
        up = g.range(g("ShaderNodeSeparateXYZ", Vector=g("ShaderNodeNewGeometry").outputs["Normal"]).outputs[2], -1, 1, .45, 1.35, False)
        g("ShaderNodeOutputMaterial", Surface=g("ShaderNodeBsdfPrincipled", Base_Color=base, Roughness=.35, Emission_Color=g.mix(1.0, base, c, "MULTIPLY"), Emission_Strength=g.m("MULTIPLY", g.m("MULTIPLY", f, up), st)))
        m["pic_color"], m["pic_keep"] = list(_rgb(base)), True
        g.tidy()
        return m
    goods = ["#d8c8a0", "#8a3a2c", "#3a5a4a", "#c98a3a", "#46506a", "#e8dcc8"]
    mats = [metal, glowing("pic.shop.wall", _rgb("#c9b090"), 1.0), glowing("pic.shop.board", _rgb("#6a4a30"), .8), glowing("pic.shop.light", (1, 1, 1, 1), 9.0)]
    mats += [glowing(f"pic.shop.goods.{i}", _rgb(q), 1.0) for i, q in enumerate(goods)]
    for sy in (-1, 1):                                       # posts, bars, sill and head of the bay
        box(deep / 2, sy * w / 2, h / 2, deep, .05, h, 0)
        box(deep, sy * w / 2, h / 2, .07, .07, h, 0)
    for i in range(1, max(2, round(w / .8))):
        box(deep, -w / 2 + i * w / max(2, round(w / .8)), h / 2, .035, .03, h, 0)
    box(deep, 0, h * .80, .035, w, .03, 0)
    o = _obj(name, b.mesh(name, mats), col, at)
    o.color = c
    gl = bpy.data.materials.get("pic.shop.glass") or bpy.data.materials.new("pic.shop.glass")
    g = _G(gl.node_tree, True)
    mx = g("ShaderNodeMixShader", Factor=g.m("MULTIPLY", g("ShaderNodeLayerWeight", Blend=.35).outputs["Fresnel"], .6))
    g.put(mx.inputs[1], g("ShaderNodeBsdfTransparent"))
    g.put(mx.inputs[2], g("ShaderNodeBsdfAnisotropic", Roughness=.06))
    g("ShaderNodeOutputMaterial", Surface=mx)
    gl["pic_keep"], gl.surface_render_method = True, "BLENDED"
    p = _obj("shop glass", _box("shop glass", (.008, w, h), gl), col, (at[0] + x(deep), at[1], at[2] + h / 2))
    p.visible_shadow = False
    for z, t in ((at[2] / 2 - .02, at[2] - .04), (at[2] + h + .06, .12)):   # foot and cornice of the bay
        _obj("bay", _box("bay", (deep + .10, w + .12, t), wall, .015), col, (at[0] + x(deep / 2 + .02), at[1], z if z > at[2] else at[2] / 2))
    return o


def _point(name, col, at, color, stops, reach=3.0, r=.12, parent=None):
    """A small real lamp: at "reach" metres it gives that many stops."""
    L = bpy.data.lights.new(name, "POINT")
    L.shadow_soft_size, L.energy, L.exposure = r, 4 * PI ** 2 * reach ** 2, stops
    if isinstance(color, (int, float)):
        L.use_temperature, L.temperature = True, color
    else:
        c = _rgb(color)[:3]
        L.color = [x / max(1e-3, .2126 * c[0] + .7152 * c[1] + .0722 * c[2]) for x in c]
    o = _obj(name, L, col, at)
    o.visible_camera = False
    if parent:
        o.parent = parent
    return o


def _bulbs(col, a, b, n, sag, glow, wire, r=.045):
    """A string of lamps between two points."""
    a, b, buf = Vector(a), Vector(b), _Buf()
    pts = [a.lerp(b, i / 40) - Vector((0, 0, sag * 4 * (i / 40) * (1 - i / 40))) for i in range(41)]
    buf.tube(pts, [.008] * 41, 4, 0)
    for i in range(n):
        t = (i + .5) / n
        c = a.lerp(b, t) - Vector((0, 0, sag * 4 * t * (1 - t) + r * 1.6))
        for k in range(1):
            m = _lathe("x", [(max(1e-4, r * math.sin(PI * j / 6)), -r * math.cos(PI * j / 6)) for j in range(7)], None, 10, cap=False)
            buf.add([v.co + c for v in m.vertices], [tuple(p.vertices) for p in m.polygons], 1)
            bpy.data.meshes.remove(m)
    return _obj("string of lights", buf.mesh("string of lights", [wire, glow]), col)


def _neon(rnd, metal, glow):
    """A sign across the street: a dark board, and a drawing of glass tubes on both sides."""
    b, w, h = _Buf(), .92, rnd.choice((.92, 1.25))
    v = [(i * w / 2, j * .05, k * h / 2) for k in (-1, 1) for j in (-1, 1) for i in (-1, 1)]
    b.add(v, [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)], 0)
    ring = lambda x, z, r, a=0.0, e=6.2832, n=22: [(x + r * math.cos(a + (e - a) * i / n), z + r * math.sin(a + (e - a) * i / n)) for i in range(n + 1)]
    draw = rnd.choice((
        [[(-.22, .10), (-.18, -.20), (.12, -.20), (.16, .10), (-.22, .10)], ring(.17, -.03, .09, -1.4, 1.5), [(-.10, .16), (-.06, .22), (-.11, .28)], [(.03, .16), (.07, .22), (.02, .28)]],            # a cup
        [[(.24 * math.sin(PI * i / 5) * (1 if i % 2 == 0 else .42), .24 * math.cos(PI * i / 5) * (1 if i % 2 == 0 else .42)) for i in range(11)]],                                                       # a star
        [ring(-.02, 0, .24, .75, 5.53), [(.10 + .17 * math.cos(q), .17 * math.sin(q)) for q in np.linspace(1.35, 4.93, 16)]],                # a moon
        [[(-.26 + .40 * i / 16, .15 * math.sin(PI * i / 16)) for i in range(17)] + [(.28, -.14), (.28, .14), (.14, 0)] + [(.14 - .40 * i / 16, -.15 * math.sin(PI * i / 16)) for i in range(17)], ring(-.15, .03, .02, n=8)],     # a fish
        [ring(0, .10, .13), [(0, -.03), (0, -.28)], [(0, -.18), (.10, -.18)], [(0, -.27), (.10, -.27)]]))                                                                                                 # a key
    m = .055
    frame = [(-w / 2 + m, -h / 2 + m), (w / 2 - m, -h / 2 + m), (w / 2 - m, h / 2 - m), (-w / 2 + m, h / 2 - m), (-w / 2 + m, -h / 2 + m)]
    for y in (-.085, .085):
        for p in draw + [frame]:
            b.tube([(x * (1 if y < 0 else -1), y, z) for x, z in p], [.013] * len(p), 6, 1)
    return b.mesh("sign", [metal, glow])


def _set_city(col, rnd, seed, wet=.8, lights=True):
    walls = [_facade(f"pic.house.{i}", c, l, k) for i, (c, l, k) in enumerate((("#6e4a3c", .34, .2), ("#5a5a62", .40, .35), ("#7a6a54", .30, .15), ("#3f4a56", .45, .4)))]
    road = _ground("pic.asphalt", "#17181b", "#2a2b2f", None, .55, .35, wet)
    walk = _ground("pic.pavement", "#3a3937", "#55534f", None, .8, .35, wet * .6)
    stone, metal = material("stone", "#5c5852", "pic.kerb"), material("metal", "#1c2022", "pic.iron", rough=.45)
    _obj("road", _grid("road", np.linspace(-3.6, 3.6, 30), np.linspace(-14, 130, 160), lambda x, y: -.006 * x * x + 0 * y, road), col)
    for s in (1, -1):
        _obj("pavement", _box("pavement", (3.0, 146, .24), walk, .02), col, (s * 5.1, 59, -.06))
    y = {1: -12.0, -1: -12.0}
    trim = material("stone", "#8a8074", "pic.trim")
    shopc = ["#ffb45e", "#ff9a5a", "#a8dcd8", "#ffd98a", "#ffb08a", "#d8d88a"]
    for s in (1, -1):
        while y[s] < 118:
            w, h, d = rnd.uniform(6.4, 11), 3.1 * rnd.randint(3, 7) + (0 if y[s] < 30 else rnd.uniform(0, 30)), 9
            c = y[s] + w / 2
            o = _obj("house", _box("house", (d, w - .12, h), rnd.choice(walls), .04), col, (s * (6.6 + d / 2) + rnd.uniform(-.1, .1), c, h / 2))
            o.data.transform(Matrix.Translation((0, 0, h / 2)))
            o.location.z = 0
            for k in range(1, int(h / 3.1) + 1):
                if k in (1, int(h / 3.1)) or rnd.random() < .3:
                    _obj("ledge", _box("ledge", (.28, w, .16), trim, .03), col, (s * 6.52, c, k * 3.1))
            if y[s] < 44:                              # shops: glowing glass, an awning, a sign
                gc = rnd.choice(shopc)
                n = max(1, int(w / 3.4))
                front = material("wood", rnd.choice(["#2f4a40", "#5a2a24", "#2a3448", "#4a3826"]), None, size=2)
                for i in range(n):
                    yy = y[s] + (i + .5) * w / n
                    _shop("shop window", col, (s * 6.58, yy, .52), s, w / n * .76, 1.75, gc, rnd, metal, front)
                if rnd.random() < .75:
                    aw = _box("awning", (1.3, w * .82, .05), material("cloth", rnd.choice(["#8a2f2a", "#2f5a52", "#c9a24a", "#39466e"]), None, size=2), .01)
                    _obj("awning", aw, col, (s * 5.95, c, 2.78), (0, s * .34, 0))
                if rnd.random() < .7:
                    nc = rnd.choice(["#ff4a6a", "#35e0ff", "#ffb02e", "#8aff9a"])
                    _obj("sign", _neon(rnd, metal, material("glow", nc, f"pic.neon.{nc}", glow=9.0)), col, (s * 6.02, c + rnd.uniform(-2, 2), 4.3))
                if lights:
                    _point("shop light", col, (s * 5.45, c, 1.7), gc, -1.4, 2.2, .7)
            y[s] += w
    lampg = material("glow", "#ffc377", "pic.lamp.glow", glow=22.0)
    for i in range(8):
        for s in (1, -1):
            yy = 5.5 + i * 13 + (6.5 if s < 0 else 0)
            b = _Buf()
            b.tube([(0, 0, 0), (0, 0, .5), (0, 0, .52), (0, 0, 3.9), (-s * .25, 0, 4.3), (-s * .8, 0, 4.4)], [.10, .09, .055, .045, .04, .035], 10)
            _obj("lamp post", b.mesh("lamp post", [metal]), col, (s * 4.0, yy, 0))
            _obj("lamp", _lathe("lamp", [(.02, .10), (.12, .06), (.17, -.02), (.15, -.10), (.02, -.13)], lampg, 16), col, (s * 3.2, yy, 4.28))
            if lights and i < 3:
                _point("street light", col, (s * 3.2, yy, 4.1), 2700, -.6, 3.6, .15)
    bulbs, wire = material("glow", "#ffc56e", "pic.bulb", glow=14.0), material("matte", "#0c0c0e", "pic.wire")
    for i in range(6):
        yy = 7 + i * 7.5
        _bulbs(col, (-6.4, yy, 5.6 + rnd.random() * .5), (6.4, yy + rnd.uniform(-2, 2), 5.6 + rnd.random() * .5), 15, .8, bulbs, wire)
    panes = [o for o in col.objects if o.get("pic_made") == "shop glass"]
    if panes:                                                 # the small lamps shine on everything but the glass: in each pane they would hang as a disc
        mute = bpy.data.collections.get("pic.panes") or bpy.data.collections.new("pic.panes")
        for o in panes:
            mute.objects.link(o)
        for q in mute.collection_objects:
            q.light_linking.link_state = "EXCLUDE"
        for o in col.objects:
            if o.type == "LIGHT":
                o.light_linking.receiver_collection = mute
    return (.010, 7, 45)


def _set_roof(col, rnd, seed, wet=.5, lights=True):
    fl = _ground("pic.roofing", "#26262a", "#3c3a3c", None, .9, .5, wet)
    br, metal = _facade("pic.house.0", "#6e4a3c", .34, .2), material("metal", "#30363a", "pic.iron", rough=.5)
    stone = material("stone", "#6a625a", "pic.parapet")
    _obj("roof", _box("roof", (14, 11, .4), fl, .02), col, (0, 0, -.2))
    for x, y, w, d in ((0, 5.4, 14, .35), (-6.9, 0, .35, 11), (6.9, 0, .35, 11), (0, -5.4, 14, .35)):
        for o in (_obj("parapet", _box("parapet", (w, d, .55), br, .02), col, (x, y, .275)), _obj("coping", _box("coping", (w + .12, d + .14, .09), stone, .025), col, (x, y, .59))):
            if y < 0:
                _wild(o, (0, 1, 0), -5.75)
    _obj("stair house", _box("stair house", (2.6, 2.4, 2.5), br, .03), col, (4.9, 3.3, 1.25))
    _obj("eaves", _box("eaves", (2.9, 2.7, .12), stone, .03), col, (4.9, 3.3, 2.54))
    _obj("door", _box("door", (.92, .06, 2.0), material("wood", "#4d6a66", "pic.roofdoor", size=2), .012), col, (4.75, 2.09, 1.02))
    for x, z, w, h in ((4.24, 1.06, .09, 2.12), (5.26, 1.06, .09, 2.12), (4.75, 2.10, 1.10, .09)):
        _obj("door frame", _box("door frame", (w, .10, h), stone, .01), col, (x, 2.08, z))
    _obj("door lamp", _lathe("door lamp", [(.001, -.10), (.06, -.08), (.075, 0), (.06, .06), (.001, .07)], material("glow", "#ffca85", "pic.doorlamp", glow=5.0), 20, cap=False), col, (4.75, 1.98, 2.30))
    if lights:
        _point("door light", col, (4.75, 1.72, 2.25), 2600, -.4, 1.6, .08)
    b = _Buf()                                      # a water tank, as roofs like them
    for a in range(4):
        q = a * PI / 2 + .785
        b.tube([(1.0 * math.cos(q), 1.0 * math.sin(q), 0), (.85 * math.cos(q), .85 * math.sin(q), 1.9)], [.06, .06], 6)
    _obj("legs", b.mesh("legs", [metal]), col, (-4.9, 3.6, 0))
    wd = material("wood", "#5a4030", "pic.tank", size=2)
    _obj("tank", _lathe("tank", [(.02, 1.9), (1.05, 1.9), (1.08, 2.1), (1.02, 3.6), (1.15, 3.62), (.03, 4.35)], wd, 28), col, (-4.9, 3.6, 0))
    for x, y in ((2.2, 4.1), (-1.9, 4.4)):
        _obj("vent", _lathe("vent", [(.13, 0), (.13, .7), (.24, .74), (.24, .82), (.03, 1.0)], metal, 18), col, (x, y, 0))
    glow, wire = material("glow", "#ffc56e", "pic.bulb", glow=10.0), material("matte", "#0c0c0e", "pic.wire")
    for a, bb in (((-6.6, 5.2, 2.7), (4.9, 4.6, 2.75)), ((-4.9, 2.8, 3.4), (3.8, 2.2, 2.7))):
        _bulbs(col, a, bb, 17, .55, glow, wire)
    for x in (-6.6,):
        b = _Buf()
        b.tube([(x, 5.2, 0), (x, 5.2, 2.75)], [.03, .025], 8)
        _obj("post", b.mesh("post", [metal]), col)
    if lights:
        for x, y, z in ((-3, 4.4, 2.3), (1.6, 4.0, 2.2)):
            _point("bulbs", col, (x, y, z), 2500, -1.5, 2.6, .9)
    # the town: three depths of houses below and beyond
    walls = [_facade(f"pic.town.{i}", c, l, k, 2.2, 3.2, 3.6) for i, (c, l, k) in enumerate((("#4a4450", .42, .25), ("#39424e", .36, .35), ("#5a4a42", .46, .15), ("#2c323c", .5, .45)))]
    for i in range(450):
        r = rnd.random()
        yy = 26 + 420 * r ** 1.5
        x = rnd.uniform(-1, 1) * (45 + yy * .95)
        tall = rnd.random() < .16
        h = rnd.uniform(12, 26) + (rnd.uniform(18, 95) * min(1, yy / 170) if tall else 0) + yy * .035
        yy = -yy if i > 329 else yy
        o = _obj("town", _box("town", (rnd.uniform(9, 20), rnd.uniform(9, 18), h), rnd.choice(walls), 0), col, (x, yy, -26), (0, 0, rnd.choice((0, 0, .12, -.1, PI / 2))))
        o.data.transform(Matrix.Translation((0, 0, h / 2)))
        if tall and h > 60:
            b = _Buf()
            b.tube([(0, 0, h), (0, 0, h + 9)], [.25, .05], 5)
            _obj("mast", b.mesh("mast", [metal]), col, (x, yy, -26))
            _obj("beacon", _box("beacon", (.9, .9, .9), material("glow", "#ff3a2a", "pic.beacon", glow=9.0)), col, (x, yy, -26 + h + 9))
    _obj("streets", _box("streets", (1400, 1400, .5), _ground("pic.street.glow", "#1a1512", "#3a2a1c", None, .05), 0), col, (0, 0, -26.3))
    return (.0036, 12, 60)


def _bed(col, x0, y1, wood, rnd, long=1.95, wide=.98):
    """A bed that somebody left this morning: along the wall, head to the left."""
    y0, x1 = y1 - wide, x0 + long
    for x, h in ((x0, .98), (x1, .60)):
        _obj("bed end", _box("bed end", (.05, wide, h), wood, .02, 3), col, (x, (y0 + y1) / 2, h / 2))
    for y in (y0 + .015, y1 - .015):
        _obj("bed side", _box("bed side", (long, .03, .20), wood, .006), col, ((x0 + x1) / 2, y, .28))
    white, bl = material("cloth", "#e9e2d2", "pic.linen", size=1.5), material("cloth", "#3f6f86", "pic.blanket", size=2.5)
    _obj("mattress", _box("mattress", (long - .06, wide - .05, .20), white, .055, 5), col, ((x0 + x1) / 2, (y0 + y1) / 2, .40))
    n = 34                                           # a pillow: two sheets that are thickest in the middle, with a hollow of a head
    u = np.linspace(-1, 1, n)
    U, V = np.meshgrid(u, u)
    body = (np.clip(1 - np.abs(U) ** 3.2, 0, 1) * np.clip(1 - np.abs(V) ** 3.2, 0, 1)) ** .5
    crease = (_noise2(U * 3 + 9, V * 3 + 5, 4, 4) - .5) * .05 * body
    pull = 1 - .10 * (np.abs(U) * np.abs(V)) ** .5 * (1 - np.abs(np.abs(U) - np.abs(V)))
    v, f = [], []
    for s in (1, -1):
        z = s * (.085 * body + crease * (s > 0)) - (s > 0) * .045 * np.exp(-((U * .9) ** 2 + (V * .8) ** 2) * 3) * body
        k = len(v)
        v += list(zip((U * .21 * pull).ravel(), (V * .33 * pull).ravel(), z.ravel()))
        for j in range(n - 1):
            for i in range(n - 1):
                q = (k + j * n + i, k + j * n + i + 1, k + (j + 1) * n + i + 1, k + (j + 1) * n + i)
                f.append(q if s > 0 else q[::-1])
    _obj("pillow", _mesh("pillow", v, f, white), col, (x0 + .30, (y0 + y1) / 2 + .02, .585), (0, -.18, .08))
    a, b = np.linspace(0, 1, 90), np.linspace(0, 1, 80)  # the blanket: puffed on top, thrown back at the head, hanging in folds at the front
    A, B = np.meshgrid(a, b)
    over, drop = wide - .06, .30
    w = B * (over + drop)
    X = x0 + .58 + A * (long - .66) + .10 * np.sin(B * 2.6 + .6) * (1 - A) ** 2
    top = _noise2(A * 4 + 3, B * 3 + 2, 8, 4) - .5
    fold = np.sin(A * 34 + 4 * _noise2(A * 3, A * 0, 3, 2)) * np.clip((w - over) / drop, 0, 1)
    r = .05
    bend = np.clip((w - over + r) / (r * 1.6), 0, 1)
    Y = y1 - .03 - np.minimum(w, over) - .035 * bend - .022 * fold - .03 * np.clip((w - over) / drop, 0, 1)
    Z = .525 + .065 * np.sin(np.clip(w / over, 0, 1) * PI) ** .4 + .085 * top * (1 - bend) - np.clip(w - over, 0, None) - .02 * bend ** 2
    roll = np.exp(-(A / .055) ** 2)
    Z = Z + .055 * roll * (1 - bend * .5)
    m = A.shape[1]
    i = np.arange(A.size).reshape(A.shape)
    f = np.stack([i[:-1, :-1], i[1:, :-1], i[1:, 1:], i[:-1, 1:]], -1).reshape(-1, 4)
    o = _obj("blanket", _mesh("blanket", np.stack([X, Y, Z], -1).reshape(-1, 3), f.tolist(), bl), col)
    t = o.modifiers.new("thick", "SOLIDIFY")
    t.thickness, t.offset = .022, 1


def _wild(o, n, c):
    """A wild wall, as in a studio: it is gone while the camera stands behind it. n: where it looks, c: its place along n."""
    name = "pic.wild " + " ".join(f"{q:g}" for q in (*n, c))
    t = bpy.data.node_groups.get(name)
    if not t:
        t = bpy.data.node_groups.new(name, "GeometryNodeTree")
        t.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        t.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        t.is_modifier = True
        g = _G(t)
        cam = g("GeometryNodeObjectInfo", Object=g("GeometryNodeInputActiveCamera")).outputs["Location"]
        here = g.m("GREATER_THAN", g.v("DOT_PRODUCT", cam, n, out=1), c)
        g("NodeGroupOutput", Geometry=g("GeometryNodeSwitch", {"input_type": "GEOMETRY"}, Switch=here, **{"True": g("NodeGroupInput").outputs[0]}).outputs[0])
        g.tidy()
    o.modifiers.new("wild", "NODES").node_group = t


def _wilds(col, x1, y0, y1, H):
    """Walls, and all that stands or hangs at them, let the camera look in from behind. The front wall throws no shadow: the lamps of light() may stand beyond."""
    bpy.context.view_layer.update()
    for o in [o for o in col.objects if o.type == "MESH"]:
        b = np.array([o.matrix_world @ Vector(c) for c in o.bound_box])
        lo, hi = b.min(0), b.max(0)
        m = (lo + hi) / 2
        if hi[2] < .1:                               # floor and rug
            continue
        d, n, c = min((abs(x1 - m[0]), (-1, 0, 0), -lo[0]), (abs(m[0] + x1), (1, 0, 0), hi[0]), (abs(y1 - m[1]), (0, -1, 0), -lo[1]), (abs(m[1] - y0), (0, 1, 0), hi[1]))
        if lo[2] > H - .05:
            d, n, c = 0, (0, 0, -1), -H
        if d < .75:
            _wild(o, n, math.floor(c * 4) / 4)
            o.visible_shadow = n != (0, 1, 0)


def _shell(col, W, D, H, window, pl, white, dark, hole=0.0, curtains=True):
    """Four walls and a ceiling, with a window at the back or on the left. _wilds() opens them for the camera."""
    y0, y1 = -D / 2 - .25, D / 2
    ww, wh, wz = 1.25, 1.35, 1.55
    def wall_(L, hole, M):
        """A wall in its own plane, x along, z up, with a hole at x = hole."""
        out = []
        th = .16
        if hole is None:
            out.append((_box("wall", (L, th, H), pl), (0, th / 2, H / 2)))
        else:
            a, b = hole - ww / 2, hole + ww / 2
            out += [(_box("wall", (a + L / 2, th, H), pl), ((a - L / 2) / 2, th / 2, H / 2)), (_box("wall", (L / 2 - b, th, H), pl), ((b + L / 2) / 2, th / 2, H / 2)),
                    (_box("wall", (ww, th, wz - wh / 2), pl), (hole, th / 2, (wz - wh / 2) / 2)), (_box("wall", (ww, th, H - wz - wh / 2), pl), (hole, th / 2, (H + wz + wh / 2) / 2))]
            for sx, sz, px, pz in ((ww + .16, .08, hole, wz - wh / 2), (ww + .16, .08, hole, wz + wh / 2), (.08, wh + .16, hole - ww / 2, wz), (.08, wh + .16, hole + ww / 2, wz), (.035, wh, hole, wz), (ww, .035, hole, wz + .12)):
                out.append((_box("window frame", (sx, .10, sz), white, .012), (px, .03, pz)))
            out.append((_box("sill", (ww + .3, .26, .045), white, .012), (hole, -.08, wz - wh / 2 - .03)))
            cl = material("curtain", "#d8c9a8", "pic.curtain")
            for s in (-1, 1) if curtains else ():   # curtains with folds
                xs = np.linspace(0, .42, 40)
                v = [(hole + s * (ww / 2 + .16 - x * (.75 + .25 * (z / 1.7) ** 2)), -.10 + .028 * math.sin(x * 75 + z * .8) - .01, wz + wh / 2 + .16 - 1.75 * (1 - z / 1.75)) for z in np.linspace(0, 1.75, 14) for x in xs]
                f = [(j * 40 + i, j * 40 + i + 1, (j + 1) * 40 + i + 1, (j + 1) * 40 + i) for j in range(13) for i in range(39)]
                out.append((_mesh("curtain", v, f, cl), (0, 0, 0)))
            b = _Buf()
            curtains and b.tube([(hole - ww / 2 - .32, -.10, wz + wh / 2 + .17), (hole + ww / 2 + .32, -.10, wz + wh / 2 + .17)], [.014, .014], 10)
            curtains and out.append((b.mesh("rod", [dark]), (0, 0, 0)))
        out.append((_box("skirting", (L, .03, .12), white, .008), (0, -.015, .06)))
        for me, at in out:
            o = _obj(me.name, me, col)
            o.matrix_world = M @ Matrix.Translation(at)
    if window not in {"back", "left", None}:
        raise ValueError(f"window {window!r}? One of back, left, None")
    wall_(W, hole if window == "back" else None, Matrix.Translation((0, y1, 0)))
    wall_(W, None, Matrix.Translation((0, y0, 0)) @ Matrix.Rotation(PI, 4, "Z"))
    wall_(D + .5, .3 if window == "left" else None, Matrix.Translation((-W / 2, 0, 0)) @ Matrix.Rotation(PI / 2, 4, "Z"))
    wall_(D + .5, None, Matrix.Translation((W / 2, 0, 0)) @ Matrix.Rotation(-PI / 2, 4, "Z"))
    _obj("ceiling", _box("ceiling", (W + .3, D + .8, .1), white), col, (0, 0, H + .05))
    if window:                                       # what comes in at the window. sky() gives it color and strength
        L = bpy.data.lights.new("window light", "AREA")
        L.shape, L.size, L.size_y, L.energy = "RECTANGLE", ww, wh, PI ** 2 * 1.9 ** 2
        at, into = ((hole, y1 - .02, wz), Vector((0, -1, -.18))) if window == "back" else ((-W / 2 + .02, .3, wz), Vector((1, 0, -.18)))
        o = _obj("window light", L, col, at, into.to_track_quat("-Z", "Y").to_euler())
        o.visible_camera = o.visible_glossy = False
        _S()["pic_window"] = [*at, *into, ww, wh]


def _set_room(col, rnd, seed, window="back", lamp=True, wall="#7d8f86", size=(5.4, 4.6, 2.7), table=False):
    W, D, H = size
    y0, y1 = -D / 2 - .25, D / 2
    pl = material("stone", wall, "pic.plaster", bump=.12, vary=.12, rough=.9)
    wood, dark = material("wood", "#8a5a38", "pic.boards", size=1.4), material("wood", "#4a2f22", "pic.furniture", size=1.2)
    white = material("matte", "#e6dfd0", "pic.paint")
    for i in range(int(W / .17)):                  # boards, each a little off
        x = -W / 2 + .085 + i * .17
        _obj("board", _box("board", (.166, D + .5, .03), wood, .004, 1), col, (x, 0, -.015 - rnd.random() * .002))
    _shell(col, W, D, H, window, pl, white, dark, -.95)
    rug = _lathe("rug", [(.01, .012), (1.0, .013), (1.12, .012), (1.15, .0)], None, 72, .015, seed)
    rm = material("felt", "#9c4a3a", "pic.rug", size=2.5)
    g = _G(rm.node_tree)
    b, src = _base(rm)
    rr = g.v("LENGTH", g("ShaderNodeTexCoord").outputs["Object"], out=1)
    g.put(b.inputs["Base Color"], g.mix(g.ramp(rr, [(0, 0.0), (.45, 1.0), (.55, 0.0), (.80, 1.0), (.88, 0.0)], "CONSTANT"), src, _rgb("#d8c39a")))
    rug.materials.append(rm)
    _obj("rug", rug, col, (.1, .1, 0), (0, 0, .2), (1.15, .92, 1))
    # desk with lamp and things of somebody who lives here
    dx, dy = 1.35, y1 - .42
    _obj("desk top", _box("desk top", (1.5, .66, .05), dark, .012), col, (dx, dy, .74))
    for x in (-.68, .68):
        for y in (-.27, .27):
            _obj("leg", _lathe("leg", [(.018, 0), (.03, .72)], dark, 12), col, (dx + x, dy + y, 0))
    _obj("drawer", _box("drawer", (1.3, .56, .14), dark, .01), col, (dx, dy, .64))
    pap = material("paper", "#e8dcc0", "pic.sheets")
    for i in range(5):
        _obj("paper", _box("paper", (.21, .29, .002), pap), col, (dx - .18 + rnd.uniform(-.1, .1), dy - .1 + rnd.uniform(-.06, .06), .767 + i * .002), (0, 0, rnd.uniform(-.5, .5)))
    cup = _obj("cup", _lathe("cup", [(.001, .0), (.032, 0), (.04, .09), (.036, .09), (.028, .008), (.001, .008)], material("ceramic", "#4a7a8a", "pic.cup"), 24, cap=False), col, (dx + .28, dy - .16, .766))
    _obj("pencils", _lathe("pencils", [(.03, 0), (.034, .1)], material("ceramic", "#c9773a", "pic.pot"), 20), col, (dx - .62, dy + .12, .765))
    for i in range(5):
        b = _Buf()
        a = rnd.random() * 6.3
        b.tube([(0, 0, .02), (.028 * math.cos(a), .028 * math.sin(a), rnd.uniform(.16, .21))], [.0035, .0035], 6)
        _obj("pencil", b.mesh("pencil", [material("matte", rnd.choice(["#d8a83a", "#b8402e", "#3a6a8a"]))]), col, (dx - .62, dy + .12, .765))
    if lamp:
        br = material("metal", "#b88a4a", "pic.brass", rough=.3)
        lx, ly = dx + .52, dy + .10
        _obj("lamp foot", _lathe("lamp foot", [(.001, 0), (.085, 0), (.08, .018), (.02, .03), (.011, .05), (.011, .33)], br, 28, cap=False), col, (lx, ly, .765))
        o = _obj("lamp shade", _lathe("lamp shade", [(.075, .52), (.15, .32)], _shade(), 36, cap=False), col, (lx, ly, .765))
        _apart(_point("desk lamp", col, (lx, ly, .765 + .40), 2550, -.2, 1.5, .035), o)
    _obj("seat", _lathe("seat", [(.001, .43), (.18, .43), (.19, .45), (.18, .475), (.001, .48)], dark, 28, cap=False), col, (dx - .1, dy - .62, 0))
    for i in range(4):
        q = i * PI / 2 + .6
        b = _Buf()
        b.tube([(.21 * math.cos(q), .21 * math.sin(q), 0), (.12 * math.cos(q), .12 * math.sin(q), .44)], [.013, .017], 8)
        _obj("stool leg", b.mesh("stool leg", [dark]), col, (dx - .1, dy - .62, 0))
    # shelf with books on the left or the right, whatever has no window
    sx = W / 2 - .17
    for z in (.02, .42, .82, 1.22, 1.62, 2.0):
        _obj("shelf", _box("shelf", (.30, 1.5, .03), dark, .005), col, (sx, .55, z))
    for y in (-.2, 1.3):
        _obj("shelf side", _box("shelf side", (.30, .03, 2.02), dark, .005), col, (sx, y, 1.01))
    bc = ["#7a2f2a", "#2f4a5e", "#c9a24a", "#5a6a3a", "#d8cbb0", "#3a2f4a", "#a85a32", "#6a8a86"]
    for z in (.035, .435, .835, 1.235, 1.635):
        y = -.17
        while y < 1.22:
            if rnd.random() < .10:
                y += rnd.uniform(.05, .25)
                continue
            t, h = rnd.uniform(.018, .05), rnd.uniform(.19, .32)
            _obj("book", _box("book", (rnd.uniform(.15, .22), t, h), material("leather", rnd.choice(bc), size=.5, bump=.4), .004, 1), col, (sx - .01, y + t / 2, z + h / 2), (rnd.uniform(-.02, .02) + (.16 if rnd.random() < .08 else 0), 0, 0))
            y += t + .002
    for x, z, w, h, c in ((.75, 1.75, .42, .54, "#c9a24a"), (1.36, 1.62, .32, .26, "#4a6a7a"), (1.42, 1.98, .26, .30, "#a85a42")):
        _obj("picture frame", _box("picture frame", (w, .025, h), dark, .008), col, (x + .35, y1 - .013, z))
        pm = _ground(f"pic.painting.{c}", c, "#e8dcc0", "#2f3a4a", 3.5, 0)
        _obj("painting", _box("painting", (w - .06, .01, h - .06), pm), col, (x + .35, y1 - .028, z))
    _bed(col, -W / 2 + .08, y1 - .04, dark, rnd)
    if window != "back":                             # flags over the bed
        buf, n = _Buf(), 11
        line_ = [Vector((-W / 2 + .1 + 2.6 * i / 30, y1 - .03, 2.42 - .22 * 4 * (i / 30) * (1 - i / 30))) for i in range(31)]
        buf.tube(line_, [.004] * 31, 4, 0)
        for i in range(n):
            p = line_[round((i + .5) * 30 / n)]
            buf.add([p + Vector((-.085, 0, 0)), p + Vector((.085, 0, 0)), p + Vector((rnd.uniform(-.01, .01), -.03, -.19))], [(0, 2, 1)], 1 + i % 4)
        _obj("flags", buf.mesh("flags", [white] + [_leafy("pic.flag." + c, c, c, None, .35) for c in ("#c9533a", "#e0b04a", "#5a8a8a", "#e8dcc4")]), col)
    # the side behind the camera, for the reverse shot: a door, a cupboard, a coat on its hook
    paint = material("wood", "#5b6f72", "pic.door", size=2, vary=.5)
    for x, z, w, h, t in ((.55, 1.02, .86, 2.04, .05), (.55, 1.48, .60, .80, .075), (.55, .50, .60, .62, .075)):
        _obj("door", _box("door", (w, t, h), paint, .012), col, (x, y0 + t / 2, z))
    for x, z, w, h in ((.07, 1.05, .09, 2.12), (1.03, 1.05, .09, 2.12), (.55, 2.10, 1.05, .10)):
        _obj("door frame", _box("door frame", (w, .09, h), white, .01), col, (x, y0 + .045, z))
    _obj("knob", _lathe("knob", [(.001, 0), (.012, 0), (.012, .05), (.030, .065), (.030, .085), (.001, .095)], material("metal", "#b88a4a", "pic.brass", rough=.3), 20, cap=False), col, (.89, y0 + .05, 1.0), (-PI / 2, 0, 0))
    _obj("cupboard", _box("cupboard", (1.25, .50, 1.86), dark, .015), col, (-1.55, y0 + .26, .95))
    for s in (-1, 1):
        _obj("cupboard door", _box("cupboard door", (.58, .03, 1.68), dark, .02), col, (-1.55 + s * .30, y0 + .52, .97))
        _obj("cupboard knob", _box("cupboard knob", (.03, .05, .03), white, .012), col, (-1.55 + s * .05, y0 + .55, 1.0))
    for x, y, z, w, d, h, c in ((-1.8, .24, 1.96, .62, .36, .16, "#a85a42"), (-1.35, .26, 1.94, .40, .32, .12, "#c9a24a")):
        _obj("suitcase", _box("suitcase", (w, d, h), material("leather", c, None, size=.8), .03, 3), col, (x, y0 + y, z))
    _obj("rail", _box("rail", (.9, .03, .09), dark, .01), col, (1.95, y0 + .015, 1.62))
    b = _Buf()                                       # it hangs in folds from one point
    n, rows = 40, 16
    v = []
    for j in range(rows):
        t = j / (rows - 1)
        for k in range(n):
            a = 2 * PI * k / n
            r = (.05 + .17 * t ** .55) * (1 + (.05 + .13 * t) * math.sin(7 * a + 2 * t))
            v.append((r * math.cos(a), .10 + r * math.sin(a) * .48, -.98 * t))
    b.add(v, [(j * n + k, (j + 1) * n + k, (j + 1) * n + (k + 1) % n, j * n + (k + 1) % n) for j in range(rows - 1) for k in range(n)], 0)
    _obj("coat", b.mesh("coat", [material("felt", "#8a3a2c", "pic.coat", size=1.5)]), col, (1.75, y0 + .02, 1.60))
    if table:                                        # for two who talk: sit them down on "chair left" and "chair right"
        _table(col, rnd, dark, white)
    ball = material("leather", "#c8452f", "pic.ball", rough=.45, bump=.5)
    _obj("ball", _lathe("ball", [(max(1e-4, .11 * math.sin(PI * i / 16)), -.11 * math.cos(PI * i / 16)) for i in range(17)], ball, 28, cap=False), col, (1.62, .15, .11))
    for i, (x, y, z, a, c) in enumerate(((1.25, -.25, .045, .3, "#d8a83a"), (1.37, -.16, .045, .9, "#4a7a8a"), (1.30, -.21, .135, 1.5, "#b8583a"))):
        _obj("block", _box("block", (.09, .09, .09), material("wood", c, None, size=.6), .008), col, (x, y, z), (0, 0, a))
    pot = _obj("pot", _lathe("pot", [(.001, 0), (.11, 0), (.15, .24), (.165, .25), (.165, .29), (.14, .29), (.001, .27)], material("clay", "#a85a38", "pic.terracotta"), 32, cap=False), col, (.12, y1 - .30, 0))
    _obj("plant", _tuft("fern", seed, _leafy("pic.houseplant", "#3f6a34", "#7a9a4a", .6), .52), col, (.12, y1 - .30, .26))
    _wilds(col, W / 2, y0, y1, H)
    return (.02, 2.5, 50)


def _shade(color="#f0b765"):
    """A lamp shade: the bulb shines through its middle, less at the rims."""
    m = bpy.data.materials.get("pic.shade") or bpy.data.materials.new("pic.shade")
    g = _G(m.node_tree, True)
    z = g("ShaderNodeSeparateXYZ", Vector=g("ShaderNodeTexCoord").outputs["Generated"]).outputs[2]
    e = g("ShaderNodeValue")
    e.name = e.label = "lamp"
    e.outputs[0].default_value = 1.0
    f = g.m("MULTIPLY", g.m("MULTIPLY", g.range(z, 0.0, .45, .55, 1.0), g.range(z, 1.0, .5, .45, 1.0)), 2.6)
    g("ShaderNodeOutputMaterial", Surface=g("ShaderNodeBsdfPrincipled", Base_Color=_rgb("#d9c6a0"), Roughness=.9, Emission_Color=g.mix(g.range(z, .1, .9), _rgb(color), _rgb("#ffd9a0")), Emission_Strength=g.m("MULTIPLY", f, e)))
    m["pic_color"] = list(_rgb("#e8c48a"))
    g.tidy()
    return m


def _apart(lamp, *things):
    """The lamp shines on everything but these, which stand so near that they would burn out."""
    c = bpy.data.collections.new("pic.apart")
    for o in things:
        c.objects.link(o)
    for q in c.collection_objects:
        q.light_linking.link_state = "EXCLUDE"
    lamp.light_linking.receiver_collection = c


def _hanging(col, at, H, metal, r=.20, stops=.3):
    """A lamp on a cord, open below."""
    x, y, z = at
    _obj("cord", _box("cord", (.008, .008, H - z - .16), metal), col, (x, y, (H + z + .16) / 2))
    o = _obj("hanging lamp", _lathe("hanging lamp", [(.025, .17), (.03, .11), (r * .55, .07), (r, -.03), (r * .97, -.03), (r * .5, .055), (.02, .09)], metal, 40, cap=False), col, at)
    b = _obj("bulb", _lathe("bulb", [(max(1e-4, .032 * math.sin(PI * i / 8)), -.032 * math.cos(PI * i / 8)) for i in range(9)], _shade(), 16, cap=False), col, (x, y, z + .01))
    _apart(_point("lamp light", col, (x, y, z - .02), 2650, stops, 1.0, .04), b)
    return o


def _table(col, rnd, wood, white):
    """A round table for two, laid, under a lamp: chairs at x = -.80 and .80, seat .45 high, the top .74."""
    b = _Buf()
    _obj("table", _lathe("table", [(.001, 0), (.24, 0), (.22, .03), (.05, .07), (.04, .35), (.055, .66), (.12, .70), (.44, .705), (.46, .72), (.455, .74), (.001, .742)], wood, 56, cap=False), col)
    for s, n in ((-1, "chair left"), (1, "chair right")):
        b = _Buf()
        for x, y in ((-.17, -.17), (-.17, .17), (.17, -.17), (.17, .17)):
            top = .92 if x < 0 else .43
            b.tube([(x * 1.12, y * 1.10, 0), (x, y, .43), (x - .05 * (x < 0), y, top)], [.017, .018, .015], 10)
        for z in (.62, .74, .86):
            b.tube([(-.205 - .03 * (z - .6), -.17, z), (-.225 - .03 * (z - .6), 0, z), (-.205 - .03 * (z - .6), .17, z)], [.014, .017, .014], 8)
        me = _box("seat", (.42, .42, .035), wood, .014, 3)
        b.add([v.co + Vector((0, 0, .4325)) for v in me.vertices], [tuple(p.vertices) for p in me.polygons])
        bpy.data.meshes.remove(me)
        _obj(n, b.mesh(n, [wood]), col, (s * .80, 0, 0), (0, 0, 0 if s < 0 else PI))
    cup = [(.001, 0), (.030, 0), (.040, .015), (.042, .085), (.038, .085), (.034, .012), (.001, .010)]
    for x, y, c in ((-.26, -.10, "#c8553d"), (.27, .06, "#3f7a86")):
        m = material("ceramic", c, None)
        _obj("mug", _lathe("mug", cup, m, 28, cap=False), col, (x, y, .742))
        b = _Buf()
        b.tube([(.040 + .028 * math.sin(PI * i / 8), 0, .070 - .050 * i / 8) for i in range(9)], [.006] * 9, 8)
        _obj("handle", b.mesh("handle", [m]), col, (x, y, .742), (0, 0, rnd.uniform(-1, 1)))
    _obj("plate", _lathe("plate", [(.001, .004), (.07, .004), (.12, .020), (.122, .017), (.07, 0), (.001, 0)], material("ceramic", "#e8e0cf", "pic.plate"), 40, cap=False), col, (.02, .12, .742))
    bis = material("clay", "#b9793c", "pic.biscuit", size=.4)
    for i in range(5):
        a = i * 1.3
        _obj("biscuit", _lathe("biscuit", [(.001, 0), (.030, 0), (.034, .005), (.030, .011), (.001, .012)], bis, 18, .03, i, cap=False), col, (.02 + .045 * math.cos(a) * (i > 0), .12 + .045 * math.sin(a) * (i > 0), .748 + .012 * (i == 0)), (.10 * (i > 0), .08, a))
    _hanging(col, (0, 0, 1.78), 2.7, material("metal", "#2f4a45", "pic.lamp.green", rough=.35), stops=-.9)


def _gear(r=.10, n=12, t=.03, mat=None):
    v, f = [], []
    k = n * 4
    for z in (-t / 2, t / 2):
        for i in range(k):
            a = 2 * PI * (i + .5) / k
            v.append((r * (1 if i % 4 in (1, 2) else .82) * math.cos(a), r * (1 if i % 4 in (1, 2) else .82) * math.sin(a), z))
        v += [(r * .28 * math.cos(2 * PI * (i + .5) / k), r * .28 * math.sin(2 * PI * (i + .5) / k), z) for i in range(k)]
    for i in range(k):
        j = (i + 1) % k
        f += [(i, j, 2 * k + j, 2 * k + i), (k + j, k + i, 3 * k + i, 3 * k + j), (2 * k + i, 2 * k + j, 3 * k + j, 3 * k + i), (j, i, k + i, k + j)]
    return _mesh("gear", v, f, mat, False)


def _tool(kind, b):
    """The outline of a tool, hanging from (0, 0): dull steel is material 0, the handle 1."""
    def bar(x, z, w, h, m, t=.018):
        b.add([(x + i * w / 2, -.02 + j * t / 2, z + k * h / 2) for k in (-1, 1) for j in (-1, 1) for i in (-1, 1)], [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)], m)
    if kind == "hammer":
        bar(0, -.03, .13, .035, 0, .035)
        b.tube([(0, -.02, -.04), (0, -.02, -.30)], [.010, .014], 8, 1)
    if kind == "saw":
        b.add([(-.02, -.02, 0), (.03, -.02, 0), (.05, -.02, -.42), (-.07, -.02, -.42)], [(0, 1, 2, 3)], 0)
        b.tube([(-.05, -.02, .0), (-.06, -.02, .10), (.05, -.02, .11), (.05, -.02, .01), (-.05, -.02, .0)], [.014] * 5, 8, 1)
    if kind == "wrench":
        bar(0, -.13, .022, .20, 0, .010)
        for z, r in ((-.02, .028), (-.245, .022)):
            b.tube([(r * math.cos(a), -.02, z + r * math.sin(a)) for a in np.linspace(-1.0, 4.1, 14) + (0 if z > -.1 else PI)], [.009] * 14, 6, 0)
    if kind == "driver":
        b.tube([(0, -.02, 0), (0, -.02, -.02), (0, -.02, -.085), (0, -.02, -.09)], [.008, .016, .014, .005], 8, 1)
        b.tube([(0, -.02, -.09), (0, -.02, -.20)], [.004, .004], 6, 0)
    if kind == "pliers":
        for s in (-1, 1):
            b.tube([(s * .008, -.02, .0), (s * .014, -.02, -.05), (-s * .004, -.02, -.075)], [.005, .012, .010], 6, 0)
            b.tube([(-s * .004, -.02, -.075), (s * .030, -.02, -.12), (s * .024, -.02, -.20)], [.010, .009, .009], 6, 1)


def _set_workshop(col, rnd, seed, window="left", lamp=True, wall="#5f6f6c"):
    """Where things are built and mended: a bench along the back wall (top at .86), tools on their board, shelves with parts."""
    W, D, H = 6.0, 5.0, 2.9
    y0, y1 = -D / 2 - .25, D / 2
    pl = material("stone", wall, "pic.shopwall", bump=.35, vary=.45, rough=.9)
    wood, dark = material("wood", "#a87a4a", "pic.bench", size=1.6), material("wood", "#5a4030", "pic.furniture", size=1.2)
    frame, iron = material("matte", "#39423f", "pic.shopframe"), material("metal", "#5a6064", "pic.steel", rough=.42)
    brass, red = material("metal", "#b88a4a", "pic.brass", rough=.3), material("leather", "#b5412c", "pic.handle", size=.4, bump=.3)
    _obj("floor", _box("floor", (W, D + .5, .06), material("stone", "#6d675f", "pic.concrete", size=3, bump=.18, vary=.6, rough=.62), 0), col, (0, 0, -.03))
    _shell(col, W, D, H, window, pl, frame, dark, -1.4, False)
    put = lambda n, me, at, rot=(0, 0, 0): _obj(n, me, col, at, rot)
    bx, by, top = .35, y1 - .40, .86                  # the bench
    put("bench", _box("bench", (3.0, .74, .075), wood, .012), (bx, by, top - .0375))
    for x in (-1.38, 0, 1.38):
        for y in (-.29, .29):
            put("bench leg", _box("bench leg", (.09, .09, top - .075), dark, .008), (bx + x, by + y, (top - .075) / 2))
    put("low board", _box("low board", (2.8, .60, .03), dark, .004), (bx, by, .22))
    for i in range(7):
        w, h = rnd.uniform(.24, .40), rnd.uniform(.16, .34)
        put("crate", _box("crate", (w, .42, h), material("wood" if i % 3 else "metal", rnd.choice(["#8a6a44", "#6b7f7a", "#a85a32", "#4a5a66"]), None, size=.35), .012), (bx - 1.15 + i * .40, by - .02, .235 + h / 2), (0, 0, rnd.uniform(-.08, .08)))
    put("vise", _box("vise", (.13, .16, .10), iron, .012), (bx - 1.22, by - .30, top + .05))
    for x in (-.05, .06):
        put("jaw", _box("jaw", (.035, .20, .11), iron, .008), (bx - 1.22 + x, by - .33, top + .13))
    b = _Buf()
    b.tube([(.05, 0, 0), (.24, 0, 0)], [.014, .014], 10)
    b.tube([(.22, -.09, .05), (.22, .09, -.05)], [.007, .007], 8)
    put("screw", b.mesh("screw", [iron]), (bx - 1.22, by - .33, top + .10))
    for i, (x, y, r, n, m) in enumerate(((-.75, -.10, .12, 14, brass), (-.62, .05, .08, 10, iron), (.95, -.18, .10, 12, iron), (1.05, .02, .15, 18, brass))):
        put("gear", _gear(r, n, .028, m), (bx + x, by + y, top + .016 + .028 * (i == 1)), (0, 0, rnd.random()))
    put("gear", _gear(.17, 20, .035, brass), (bx + .55, by + .26, top + .17), (PI / 2 - .12, 0, 0))
    glass = material("glass", "#dfeee8", "pic.jar")
    for i in range(4):                               # jars with screws
        x, y = bx + .05 + i * .125, by + .20 - .03 * (i % 2)
        put("jar", _lathe("jar", [(.001, 0), (.045, 0), (.047, .01), (.047, .10), (.036, .115), (.036, .125)], glass, 24, cap=False), (x, y, top + .001))
        put("lid", _lathe("lid", [(.040, .118), (.040, .138), (.001, .140)], brass if i % 2 else iron, 24, cap=False), (x, y, top))
        put("screws", _lathe("screws", [(.001, .003), (.042, .003), (.042, .03 + .02 * (i % 3)), (.001, .04 + .02 * (i % 3))], material("stone", ["#8a7a5a", "#6a6e72", "#a87a3a", "#5a4a42"][i], None, size=.12), 16, .08, i, cap=False), (x, y, top + .001))
    put("oil can", _lathe("oil can", [(.001, 0), (.055, 0), (.058, .02), (.055, .09), (.012, .15), (.008, .22), (.003, .26)], red, 28, cap=False), (bx + .72, by - .16, top))
    put("motor", _lathe("motor", [(.001, -.10), (.06, -.10), (.07, -.08), (.07, .08), (.06, .10), (.015, .10), (.013, .17), (.001, .17)], iron, 28, cap=False), (bx - .28, by - .12, top + .07), (0, PI / 2, .5))
    spring = _Buf()
    spring.tube([(.022 * math.cos(i * .7), .022 * math.sin(i * .7), i * .0016) for i in range(80)], [.003] * 80, 5)
    put("spring", spring.mesh("spring", [iron]), (bx + .30, by - .22, top + .025), (0, PI / 2, .9))
    put("tool board", _box("tool board", (2.3, .03, .92), material("matte", "#2f4440", "pic.toolboard"), .006), (bx + .05, y1 - .016, 1.62))
    x = bx - .98
    for i, k in enumerate(("hammer", "saw", "wrench", "wrench", "wrench", "driver", "driver", "driver", "driver", "pliers", "pliers", "hammer")):
        b = _Buf()
        _tool(k, b)
        z = {"wrench": 1.25 - .13 * (i - 2), "driver": .95 + .12 * (i % 3)}.get(k, 1.15)
        o = put("tool", b.mesh("tool", [iron, red if i % 3 else wood]), (x, y1 - .04, 1.98 - .05 * (i % 2)), (0, rnd.uniform(-.05, .05), 0))
        o.scale = (z,) * 3
        x += .22 if k in {"hammer", "saw"} else .155
    sx = W / 2 - .19                                  # shelves with parts
    for z in (.10, .62, 1.14, 1.66, 2.14):
        put("shelf", _box("shelf", (.36, 2.3, .035), dark, .005), (sx, .85, z))
    for y in (-.30, 2.0):
        put("shelf post", _box("shelf post", (.36, .05, 2.30), dark, .006), (sx, y, 1.15))
    for z in (.118, .638, 1.158, 1.678):
        y = -.23
        while y < 1.75:
            w = rnd.uniform(.15, .34)
            k = rnd.random()
            if k < .45:
                h = rnd.uniform(.16, .34)
                put("box", _box("box", (.28, w, h), material("paper" if k < .28 else "metal", rnd.choice(["#b08a5a", "#c49a62", "#7a8f8a", "#c0603a", "#4f6274"]), None), .008), (sx, y + w / 2, z + h / 2), (0, 0, rnd.uniform(-.06, .06)))
            elif k < .62:                             # a head that waits for its body
                h = w * .78
                put("old head", _box("old head", (w * .8, w, h), material("metal", rnd.choice(["#c9a24a", "#7fa39a", "#b8b2a4"]), None, rough=.5), w * .14, 4), (sx - .02, y + w / 2, z + h / 2))
                for q in (-.22, .22):
                    put("socket", _lathe("socket", [(w * .13, 0), (w * .13, .012), (w * .09, .012), (w * .085, -.01), (.001, -.01)], iron, 20, cap=False), (sx - .02 - w * .4, y + w / 2 + q * w, z + h * .56), (0, -PI / 2, 0))
            elif k < .82:
                put("wheel", _lathe("wheel", [(w * .18, -.03), (w * .36, -.03), (w * .48, -.045), (w * .5, 0), (w * .48, .045), (w * .36, .03), (w * .18, .03)], material("leather", "#2a2a2c", "pic.rubber", size=.5), 36, cap=False), (sx, y + w / 2, z + w * .5), (0, PI / 2, 0))
            else:
                put("can", _lathe("can", [(.001, 0), (.075, 0), (.075, .19), (.068, .192), (.066, .18), (.001, .18)], material("metal", rnd.choice(["#a8483a", "#3f6a72", "#c8b48a"]), None), 28, cap=False), (sx, y + .09, z))
                w = .18
            y += w + rnd.uniform(.02, .10)
    # on the floor and in the corners
    put("stool", _lathe("stool", [(.001, .52), (.17, .52), (.18, .54), (.17, .565), (.001, .57)], wood, 32, cap=False), (-.35, by - .75, 0))
    b = _Buf()
    for i in range(3):
        a = i * 2.094 + .4
        b.tube([(.20 * math.cos(a), .20 * math.sin(a), 0), (.09 * math.cos(a), .09 * math.sin(a), .53)], [.013, .015], 8)
    put("stool legs", b.mesh("stool legs", [iron]), (-.35, by - .75, 0))
    put("barrel", _lathe("barrel", [(.001, 0), (.27, 0), (.28, .02), (.275, .28), (.295, .30), (.275, .32), (.275, .58), (.295, .60), (.275, .62), (.28, .86), (.26, .88), (.001, .86)], material("metal", "#3f6f78", "pic.barrel", second="#8a4a2a"), 44, cap=False), (-W / 2 + .42, y1 - .45, 0))
    for i in range(4):
        b = _Buf()
        b.tube([(0, 0, 0), (rnd.uniform(-.1, .1), .02, 1.9 + .1 * i)], [.02 + .006 * (i % 2)] * 2, 12)
        put("pipe", b.mesh("pipe", [iron if i % 2 else brass]), (-W / 2 + .86 + i * .07, y1 - .16 - .04 * (i % 2), 0))
    coil = _Buf()
    coil.tube([((.16 + .012 * math.sin(i * .9)) * math.cos(i * .35), (.16 + .012 * math.sin(i * .9)) * math.sin(i * .35), .012 + i * .0009) for i in range(110)], [.010] * 110, 6)
    put("cable", coil.mesh("cable", [material("leather", "#c4492f", "pic.cable", size=.3)]), (1.55, -.55, 0))
    for x, y, r, n in ((1.35, .35, .11, 13), (-1.75, -.2, .16, 18)):
        put("gear", _gear(r, n, .035, iron), (x, y, .018), (0, 0, rnd.random()))
    # behind the camera: a wide door, plans, a fuse box, a cupboard for paint
    for s in (-1, 1):
        put("gate", _box("gate", (.98, .06, 2.25), dark, .012), (-.6 + s * .5, y0 + .03, 1.13))
        for z in (.45, 1.13, 1.85):
            put("gate bar", _box("gate bar", (.90, .035, .13), dark, .008), (-.6 + s * .5, y0 + .075, z))
        put("gate handle", _box("gate handle", (.03, .05, .26), iron, .01), (-.6 + s * .09, y0 + .10, 1.10))
    chalk = material("matte", "#d5e4ec", "pic.chalk")
    for x, z, w, h in ((1.05, 1.62, .62, .44), (1.62, 1.50, .36, .50)):
        put("plan", _box("plan", (w, .006, h), material("matte", "#24527c", "pic.plan")), (x, y0 + .006, z))
        b = _Buf()
        for r in (.13, .055):
            b.tube([(-.07 + r * math.cos(a), 0, r * math.sin(a)) for a in np.linspace(0, 2 * PI, 33)], [.0022] * 33, 4)
        for x1, z1, x2, z2 in ((-.24, 0, .12, 0), (-.07, -.17, -.07, .17), (.10, -.12, .16, -.12), (.10, .14, .16, .14), (.10, .09, .16, .09), (.10, .04, .14, .04)):
            b.tube([(x1 * w / .62, 0, z1), (x2 * w / .62, 0, z2)], [.0018, .0018], 4)
        put("drawing", b.mesh("drawing", [chalk]), (x, y0 + .011, z))
    put("fuse box", _box("fuse box", (.34, .13, .46), material("metal", "#8f9a92", "pic.fuse", rough=.5), .015), (-1.55, y0 + .065, 1.62))
    put("cupboard", _box("cupboard", (1.05, .42, 1.05), material("wood", "#4f6a62", "pic.paintbox", size=2), .012), (1.35, y0 + .22, .53))
    for i in range(4):
        put("paint", _lathe("paint", [(.001, 0), (.07, 0), (.07, .15), (.064, .152), (.062, .14), (.001, .14)], material("metal", ["#c8553d", "#e0b04a", "#3f7a86", "#d8cbb0"][i], None), 24, cap=False), (1.0 + i * .22, y0 + .20, 1.056))
    if lamp:
        _hanging(col, (.55, .95, 2.0), H, material("metal", "#3a5048", "pic.lamp.green", rough=.35), .24, -.4)
    _wilds(col, W / 2, y0, y1, H)
    return (.03, 2.5, 50)


def _set_sea(col, rnd, seed, waves=.4, jetty=True):
    """Water from the Ocean modifier: it moves by itself with the frames."""
    m = bpy.data.materials.get("pic.water") or bpy.data.materials.new("pic.water")
    m["pic_color"] = list(_rgb("#3a93ad"))            # for the flat styles, which know no mirrors
    g = _G(m.node_tree, True)
    p = g("ShaderNodeTexCoord").outputs["Object"]
    sec = g("ShaderNodeValue")
    sec.label = "seconds"
    _secs(sec.outputs[0])
    d = g("ShaderNodeCameraData").outputs["View Distance"]
    n = g.noise(g.v("ADD", g.v("MULTIPLY", p, (1.0, 2.2, 1)), g("ShaderNodeCombineXYZ", X=g.m("MULTIPLY", sec, .25), Y=g.m("MULTIPLY", sec, -.4), Z=0.0)), 1.1, 6, .62, dim="4D", w=g.m("MULTIPLY", sec, .35))
    b = g("ShaderNodeBsdfPrincipled", Base_Color=_rgb("#06232c"), Roughness=g.range(d, 3, 120, .07, .40), IOR=1.33, Specular_IOR_Level=.6,
          Normal=g("ShaderNodeBump", Strength=g.range(d, 3, 90, .55, .30), Distance=.6, Height=n))
    g.put(b.inputs["Base Color"], g.mix(g.range(g("ShaderNodeSeparateXYZ", Vector=p).outputs[2], -.1, .5), _rgb("#062029"), _rgb("#1c6a68")))
    g("ShaderNodeOutputMaterial", Surface=b)
    m["pic_color"] = list(_rgb("#1b5360"))
    g.tidy()
    me = _mesh("sea", [(-1, -1, 0), (1, -1, 0), (1, 1, 0)], [(0, 1, 2)], m)
    o = _obj("sea", me, col, (0, 60, -.55))
    oc = o.modifiers.new("waves", "OCEAN")
    oc.geometry_mode, oc.repeat_x, oc.repeat_y = "GENERATE", 5, 5
    oc.resolution = oc.viewport_resolution = 10
    oc.spatial_size, oc.size, oc.wave_scale, oc.choppiness = 44, 1.0, waves, 1.1
    oc.wave_alignment, oc.wave_direction, oc.wind_velocity, oc.wave_scale_min, oc.random_seed = .35, math.radians(70), 9, .02, seed
    o.location.x, o.location.y = -88, -5         # the tiles grow from one corner
    _secs(oc, "time", .8)
    if len(o.data.materials) == 0:
        o.data.materials.append(m)
    far = _obj("far sea", _grid("far sea", np.array([-6000, -105, 105, 6000.0]), np.array([-12000.0, -5, 188, 12000]), lambda x, y: x * 0 - .55, m), col)
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(far.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if abs(f.calc_center_median().x) < 10 and 0 < f.calc_center_median().y < 180], context="FACES")
    bm.to_mesh(far.data)
    bm.free()
    if jetty:
        wd = material("wood", "#7a6652", "pic.jetty", size=1.6, wet=.35)
        for i in range(74):
            y = -9.5 + i * .165
            _obj("plank", _box("plank", (1.9 + rnd.uniform(-.05, .05), .150, .045), wd, .006, 1), col, (rnd.uniform(-.02, .02), y, -.0225 + rnd.uniform(-.004, .003)), (rnd.uniform(-.006, .006), 0, rnd.uniform(-.012, .012)))
        for i in range(6):
            for s in (1, -1):
                h = .75 if i in (5, 3) else .12
                _obj("pile", _lathe("pile", [(.085, -3), (.09, -.3), (.082, h), (.05, h + .03)], wd, 14, .05, i), col, (s * .98, -9 + i * 2.35, 0))
        for s in (1, -1):
            _obj("beam", _box("beam", (.10, 12.4, .14), wd, .01), col, (s * .75, -3.4, -.12))
    st = _rockmat("pic.searock", "#4a4a4c", False)
    for x, y, r in ((-9, 17, 1.7), (-11.6, 18.4, 2.4), (-7.2, 19, .9), (13, 38, 3.0)):
        _obj("rock", _rock(seed + int(x), st, r), col, (x, y, -.7), (0, 0, x))
    _range("coast", 900, 2600, 7000, 260, seed + 3, _peakmat("pic.coast", "#5a6070", 4, "#3f4f44", 260), col, -12, .92, 300, 60)
    return (.0011, 12, 160)


def _bowl(col, mat, r, y, h=12):
    """A wall in a half circle behind the camera, up to y at both ends. There only for a camera that has turned round."""
    way = [(-r, y)] + [(-r * math.cos(a), -r * math.sin(a)) for a in np.linspace(0, PI, 25)] + [(r, y)]
    side = [(1.0, 0), (.97, 0), (.985, .06), (1.0, .5), (1.0, h)]                 # it leaves the floor in a curve
    v = [(x * k, p * (k if p < 0 else 1), z + .002) for k, z in side for x, p in way]
    n = len(way)
    o = _obj("behind", _mesh("behind", v, [(j * n + i, j * n + i + 1, (j + 1) * n + i + 1, (j + 1) * n + i) for j in range(1, 4) for i in range(n - 1)], mat), col)
    o.visible_shadow = False
    _wild(o, (0, 1, 0), 0)
    return o


def _set_stage(col, rnd, seed, color="#8f98a3", radius=2.2):
    """Floor and wall in one curve, no corner, no horizon. For portraits, tests, commercials."""
    y = [-12, 3.0] + [3.0 + radius * math.sin(a) for a in np.linspace(.1, PI / 2, 14)] + [3.0 + radius] * 2
    z = [0, 0] + [radius - radius * math.cos(a) for a in np.linspace(.1, PI / 2, 14)] + [6, 12]
    v = [(x, a, b) for a, b in zip(y, z) for x in (-16, 16)]
    f = [(i * 2, i * 2 + 1, i * 2 + 3, i * 2 + 2) for i in range(len(y) - 1)]
    _obj("sweep", _mesh("sweep", v, f, material("matte", color, "pic.sweep")), col)
    _bowl(col, material("matte", color, "pic.sweep"), 9, 5.2)
    return None


def _set_theatre(col, rnd, seed, colors=("#1f3352", "#3c5a78", "#7f8fa0", "#d99a6c", "#f2cf9a"), moon=True):
    """A toy theatre of paper: hills, firs and clouds as layers with gaps, so that shadows fall between them."""
    cs = [_rgb(c) for c in colors]
    mats = [material("paper", cs[i], f"pic.paper.{i}", bump=1.3) for i in range(len(cs))]
    _obj("floor", _box("floor", (24, 6.4, .02), mats[1]), col, (0, -1.8, -.012))
    for k in range(5):
        y = .75 + k * .42
        amp, base = .16 + .10 * k, .10 + k * .27
        xs = np.linspace(-9, 9, 170)
        ph = rnd.random() * 9
        ys = [base + amp * (math.sin(x * (1.6 - .17 * k) + ph) * .6 + math.sin(x * 2.9 + ph * 2) * .25 + .12 * math.sin(x * 6.1 + ph)) for x in xs]
        _plane_cut(f"hill {k}", list(zip(xs, ys)) + [(9, -.3), (-9, -.3)], mats[k], col, (0, y, 0), .018)
        if k < 4:
            for i in range(22 - 2 * k):
                x = rnd.uniform(-8.6, 8.6)
                if abs(x) < .55 and k == 0:
                    continue
                h = rnd.uniform(.40, .75) * (1 - .10 * k)
                j = int((x + 9) / 18 * 169)
                n, o1 = 5, []
                for q in range(n):
                    t = q / n
                    w = h * .30 * (1 - t) + .02
                    o1 += [(w, h * (.14 + .86 * t)), (w * .52, h * (.14 + .86 * (t + .62 / n)))]
                pts = [(h * .035, 0), (h * .035, h * .14)] + o1 + [(0, h)]
                pts += [(-a, b) for a, b in reversed(pts[:-1])]
                _plane_cut("fir", pts, mats[max(0, k - (0 if rnd.random() < .6 else 1))], col, (x, y - .06 - rnd.random() * .12, ys[j] - .05), .012, (PI / 2 + rnd.uniform(-.03, .03), rnd.uniform(-.04, .04), rnd.uniform(-.12, .12)))
    _obj("sky", _box("sky", (24, .02, 11), mats[-1]), col, (0, 3.35, 4.6))
    wire = material("matte", "#d8cbb4", "pic.thread")

    def hang(x, y, z):
        b = _Buf()
        b.tube([(x, y, z), (x, y, 5)], [.0025, .0025], 4)
        _obj("thread", b.mesh("thread", [wire]), col)
    if moon:
        n = 64
        _plane_cut("moon", [(.40 * math.cos(2 * PI * i / n), .40 * math.sin(2 * PI * i / n)) for i in range(n)], material("paper", "#fff3d6", "pic.paper.moon", glow=.35), col, (1.25, 2.85, 2.05), .015)
        hang(1.25, 2.85, 2.44)
    for i in range(11):
        x, y, z, s = rnd.uniform(-6, 6), rnd.uniform(1.5, 3.0), rnd.uniform(1.65, 2.6), rnd.uniform(.5, 1.0)
        top = [(s * math.cos(a) * .55, s * .17 * (1 + .55 * abs(math.sin(a * 2.5 + .4))) * math.sin(a) ** .5) for a in np.linspace(.02, PI - .02, 50)]
        _plane_cut("cloud", top + [(-.55 * s, -.02), (.55 * s, -.02)], material("paper", "#f7ecd8", "pic.paper.cloud"), col, (x, y, z), .014)
        hang(x - .2 * s, y, z + .1 * s)
        hang(x + .2 * s, y, z + .1 * s)
    for i in range(60):
        x, z = rnd.uniform(-7.5, 7.5), rnd.uniform(1.8, 4.6)
        r = rnd.uniform(.02, .045)
        _plane_cut("star", [((r if q % 2 else r * .42) * math.sin(PI * q / 5), (r if q % 2 else r * .42) * math.cos(PI * q / 5)) for q in range(10)], material("paper", "#fff3d6", "pic.paper.moon", glow=.35), col, (x, 3.30, z), .008)
    for x in (-3.4, 0, 3.4):                         # lamps in the flies: the sky of paper is the brightest thing
        _point("sky light", col, (x, 2.3, 4.4), 3600, -.7, 2.2, .3)
    # the other side: who sits there and looks
    _obj("floor", _box("floor", (24, 9, .02), material("paper", "#2c1218", "pic.paper.stalls", glow=.3)), col, (0, -9.5, -.10))
    _bowl(col, material("paper", "#5a2230", "pic.paper.hall", glow=1.1), 10, 3.3)
    hall = []
    lamps = material("glow", "#ffc56e", "pic.footlight", glow=7.0)
    for i in range(17):
        hall.append(_obj("footlight", _lathe("footlight", [(.035 * math.sin(PI * j / 6) + 1e-4, -.035 * math.cos(PI * j / 6)) for j in range(7)], lamps, 12, cap=False), col, ((i - 8) * .55, -4.9, .03)))
    for k in range(4):
        m = material("paper", ("#2c2438", "#3a2c42", "#4c3546", "#5c3c44")[k], None, glow=.35)
        for i in range(-7, 8):
            q, top = rnd.uniform(.8, 1.15), rnd.choice(("", "", "ears", "bun", "hat"))
            half = [(.055, .27), (.15, .235), (.25, .17), (.29, .05), (.29, -.7)]
            head = [(.125 * math.cos(a), .40 + .14 * math.sin(a)) for a in np.linspace(-1.1, PI + 1.1, 26)]
            if top == "hat":
                head = head[:9] + [(.19, .46), (.19, .485), (.10, .49), (.085, .66), (-.085, .66), (-.10, .49), (-.19, .485), (-.19, .46)] + head[17:]
            pts = [(x * q, z * q) for x, z in [p for p in reversed(half)] + head + [(-x, z) for x, z in half]]
            at = ((i + .5 * (k % 2)) * .74 + rnd.uniform(-.08, .08), -5.6 - .72 * k, .12 + .24 * k)
            hall.append(_plane_cut("guest", pts, m, col, at, .014, (PI / 2, 0, -.10 * (i + .5 * (k % 2)) + rnd.uniform(-.1, .1))))
            for s in {"ears": (-1, 1), "bun": (0,)}.get(top, ()):
                hall.append(_plane_cut("guest", [((s * .11 + .055 * math.cos(a)) * q, (.53 + .055 * math.sin(a)) * q) for a in np.linspace(0, 2 * PI, 17)[:-1]], m, col, at, .014, (PI / 2, 0, 0)))
    for o in hall:
        o.visible_shadow = False
        _wild(o, (0, 1, 0), 0)
    return None


# ------------------------------------------------------------------ what floats in the air

_AIR = {   # count per cubic metre, box, size, fall, drift, turbulence, color, glow
    "snow": (46, (12, 12, 6), .0070, -.85, .25, .35, "#f6f9ff", .12),
    "rain": (40, (10, 10, 6), .0011, -8.5, .5, 0, "#cfe0f0", .25),
    "dust": (22, (4, 4, 3), .00055, -.015, .03, .22, "#fff0d6", .8),
    "fireflies": (.55, (12, 12, 2.4), .009, .02, .05, 1.1, "#d8ff6a", 40),
    "embers": (9, (3, 3, 3.5), .006, .75, .12, .7, "#ff7a26", 26),
    "leaves": (.9, (12, 12, 5), .045, -.55, .5, .9, "#d9822b", 0),
    "petals": (2.6, (10, 10, 4), .017, -.38, .55, .8, "#f7c6d2", 0),
}


def air(kind, much=1.0, at=(0, 0, 0), size=None, color=None, wind=1.0, seed=0):
    """What floats: snow rain dust fireflies embers leaves petals, looping for ever, no simulation, right at any frame.
    shafts: beams of light falling from holes in the leaves or a window, along the sun of sky(): call it after sky().
    at: the middle of its floor. It lives in one object with a geometry nodes modifier."""
    if kind == "shafts":
        return _shafts(much, at, size or (15, 15, 12), color)
    n, box, s, fall, dr, turb, col, glow = _one(kind, {**_AIR, "shafts": 0}, "air")
    box = size or box
    cnt = int(min(60000, n * much * box[0] * box[1] * box[2]))
    rng = np.random.default_rng(seed)
    c = _coll("air." + kind)
    me = bpy.data.meshes.new(kind)
    me.vertices.add(cnt)
    home = rng.random((cnt, 3)).ravel().astype("f")
    me.vertices.foreach_set("co", home)
    me.attributes.new("home", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", home)      # "Position" would change its meaning after Set Position
    me.attributes.new("rnd", "FLOAT", "POINT").data.foreach_set("value", rng.random(cnt).astype("f"))
    o = _obj(kind, me, c, at)
    if kind in {"leaves", "petals"}:
        m = _leafy("pic." + kind, color or col, None, None, .5)
        b = _Buf()
        b.leaf((-.5, 0, 0), (1, 0, .12), (0, 1, 0), 1.0, .62, (0, 0, 1), 0, .5)
        part = b.mesh(kind, [m])
    else:
        m = material("glow", color or col, "pic.air." + kind, glow=glow) if glow > 1 else None
        if not m:
            m = bpy.data.materials.get("pic.air." + kind) or bpy.data.materials.new("pic.air." + kind)
            g = _G(m.node_tree, True)
            g("ShaderNodeOutputMaterial", Surface=g("ShaderNodeBsdfPrincipled", Base_Color=color or col, Roughness=.6, Emission_Color=color or col, Emission_Strength=glow * (1 if kind in {"dust", "snow"} else .12),
                                                    Alpha=.45 if kind in {"rain"} else 1.0))
        if kind == "rain":
            part = _lathe(kind, [(.02, -1), (.5, -.55), (1, 0), (.02, 1)], m, 5)
            for v in part.vertices:
                v.co.z *= 62
        elif kind == "snow":                     # a flake is a loose clump of small crystals
            b, rn = _Buf(), random.Random(seed)
            for i in range(9):
                n_ = Vector((rn.gauss(0, 1), rn.gauss(0, 1), rn.gauss(0, 1))).normalized()
                c_, u_ = Vector((rn.gauss(0, .36), rn.gauss(0, .36), rn.gauss(0, .26))), n_.orthogonal().normalized()
                w_, r_ = n_.cross(u_), rn.uniform(.35, .75)
                b.add([c_ + (u_ * math.cos(PI * k / 3) + w_ * math.sin(PI * k / 3)) * r_ * (1 if k % 2 else .55) for k in range(6)], [tuple(range(6))], 0)
            part = b.mesh(kind, [m])
        else:
            part = _lathe(kind, [(.02, -1), (.75, -.6), (1, 0), (.75, .6), (.02, 1)], m, 7)
    src = _coll("air." + kind + ".parts", _coll("pic.parts", clear=False))
    one = bpy.data.objects.new(kind + ".one", part)
    one.visible_shadow = kind in {"leaves", "petals"}        # near flakes made stars on the coat
    one["pic_made"] = one["pic_keep"] = True
    src.objects.link(one)
    bpy.data.collections["pic.parts"].hide_render = bpy.data.collections["pic.parts"].hide_viewport = True
    if "air." + kind in bpy.data.node_groups:
        bpy.data.node_groups.remove(bpy.data.node_groups["air." + kind])
    t = bpy.data.node_groups.new("air." + kind, "GeometryNodeTree")
    t.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    t.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    t.is_modifier = True
    g = _G(t)
    sec = g("GeometryNodeInputSceneTime").outputs["Seconds"]
    home = g("GeometryNodeInputNamedAttribute", {"data_type": "FLOAT_VECTOR"}, Name="home").outputs[0]
    p = g("ShaderNodeSeparateXYZ", Vector=home)
    r = g("GeometryNodeInputNamedAttribute", {"data_type": "FLOAT"}, Name="rnd").outputs[0]
    sp = g.m("ADD", .65, g.m("MULTIPLY", r, .7))
    q = [g.m("FRACT", g.m("ADD", p.outputs[i], g.m("MULTIPLY", g.m("MULTIPLY", sec, sp), v / box[i]))) for i, v in enumerate((dr * wind, dr * wind * -.35, fall))]
    pos = g("ShaderNodeCombineXYZ", X=g.m("MULTIPLY", g.m("SUBTRACT", q[0], .5), box[0]), Y=g.m("MULTIPLY", g.m("SUBTRACT", q[1], .5), box[1]), Z=g.m("MULTIPLY", q[2], box[2])).outputs[0]
    w = g("ShaderNodeTexNoise", {"noise_dimensions": "4D"}, Vector=g.v("ADD", g.v("SCALE", pos, scale=.45), g.v("SCALE", home, scale=9.0)), W=g.m("MULTIPLY", sec, .28 if kind != "embers" else .8), Scale=1.0, Detail=1.0)
    pos2 = g.v("ADD", pos, g.v("SCALE", g.v("SUBTRACT", w.outputs["Color"], (.5, .5, .5)), scale=2.2 * turb))
    # shrink at the borders of the box: nothing may pop in or out, or streak through the picture when it wraps
    fade = None
    for i in range(3):
        e = g.m("MULTIPLY", g.range(q[i], 0, .05), g.range(q[i], 1, .95))
        fade = e if fade is None else g.m("MULTIPLY", fade, e)
    if kind == "fireflies":
        fade = g.m("MULTIPLY", fade, g.range(g.m("SINE", g.m("ADD", g.m("MULTIPLY", sec, g.m("ADD", 1.1, r)), g.m("MULTIPLY", r, 60.0))), -.2, .7))
    if kind == "embers":
        fade = g.m("MULTIPLY", fade, g.range(q[2], .95, .1))
    cam = g("GeometryNodeObjectInfo", {"transform_space": "RELATIVE"}, Object=g("GeometryNodeInputActiveCamera"))
    a_, b_ = {"rain": (2.4, 4.2), "snow": (1.3, 3.0)}.get(kind, (.25, 1.1))          # none in the lens: out of focus they become bars and discs
    if kind in {"rain", "snow"}:
        there = g("GeometryNodeObjectInfo", {"transform_space": "RELATIVE"}, Object=_sight_empty())
        way = g.m("MULTIPLY", g.v("DISTANCE", there.outputs["Location"], cam.outputs["Location"], out=1), g.m("GREATER_THAN", g("ShaderNodeSeparateXYZ", Vector=there.outputs["Scale"]).outputs[0], 0.0))
        a_, b_ = g.m("MINIMUM", 5.0, g.m("MAXIMUM", a_, g.m("MULTIPLY", way, .42))), g.m("MINIMUM", 7.0, g.m("MAXIMUM", b_, g.m("MULTIPLY", way, .62)))
    fade = g.m("MULTIPLY", fade, g.range(g.v("DISTANCE", pos2, cam.outputs["Location"], out=1), a_, b_))
    spin = g.v("SCALE", g("ShaderNodeCombineXYZ", X=g.m("ADD", r, g.m("MULTIPLY", sec, .13)), Y=g.m("MULTIPLY", g.m("ADD", r, g.m("MULTIPLY", sec, .09)), 3.7), Z=g.m("MULTIPLY", r, 11.0)), scale=6.28)
    if kind == "rain":
        spin = g("ShaderNodeCombineXYZ", X=0.0, Y=-dr * wind / abs(fall), Z=0.0)
    sp2 = g("GeometryNodeSetPosition", Geometry=g("NodeGroupInput").outputs[0], Position=pos2)
    ip = g("GeometryNodeInstanceOnPoints", Points=sp2.outputs[0], Instance=g("GeometryNodeCollectionInfo", Collection=src).outputs[0], Rotation=spin,
           Scale=g.m("MULTIPLY", fade, g.m("MULTIPLY", s, g.m("ADD", .5, r))))
    g("NodeGroupOutput", Geometry=ip.outputs[0])
    g.tidy()
    o.modifiers.new("air", "NODES").node_group = t
    o["pic_keep"] = True
    return o


def _shafts(much, at, size, color):
    """Beams as soft round tubes along the light of sky(): no volume, no noise, the same in both engines."""
    air = json.loads(_S().get("pic_air", "{}"))
    call = json.dumps([much, list(at), list(size), list(color) if color and not isinstance(color, str) else color])
    much *= max(.10, min(1.0, 2 ** (float(_S().get("pic_key", 0)) - .3)))              # moonlight makes faint ones
    a = Vector(air.get("dir", (-.5, .6, .6))).normalized()
    a = Vector((a.x, a.y, max(a.z, .30))).normalized()
    if color is None:
        sun, edge = air.get("sun", (1.05, 1, .85)), air.get("edge", (.9, .85, .75))
        color = [min(1.6, .5 * q + .5 * w) for q, w in zip(sun, edge)] + [1]
    m = bpy.data.materials.get("pic.air.shafts") or bpy.data.materials.new("pic.air.shafts")
    g = _G(m.node_tree, True)
    ax = g("ShaderNodeCombineXYZ", X=a.x, Y=a.y, Z=a.z)
    ax.name = ax.label = "direction"
    geo = g("ShaderNodeNewGeometry")
    flat = lambda q: g.v("SUBTRACT", q, g.v("SCALE", ax.outputs[0], scale=g.v("DOT_PRODUCT", q, ax.outputs[0], out=1)))
    f = g.m("ABSOLUTE", g.v("DOT_PRODUCT", g.v("NORMALIZE", flat(geo.outputs["Incoming"])), geo.outputs["Normal"], out=1))
    uv = g("ShaderNodeSeparateXYZ", Vector=g("ShaderNodeUVMap"))
    along = g.m("MULTIPLY", g.range(uv.outputs[1], 0.0, .30), g.range(uv.outputs[1], 1.0, .55))
    sec = g("ShaderNodeValue")
    sec.name = sec.label = "seconds"
    _secs(sec.outputs[0])
    live = g.range(g("ShaderNodeTexNoise", {"noise_dimensions": "4D"}, Vector=g.v("ADD", g.v("SCALE", flat(geo.outputs["Position"]), scale=.9), g.v("SCALE", geo.outputs["Position"], scale=.22)), W=g.m("MULTIPLY", sec.outputs[0], .10), Scale=1.0, Detail=3.0).outputs[0], .36, .66, .06, 1.0)
    near = g.range(g("ShaderNodeCameraData").outputs["View Distance"], .4, 2.5)
    k = g.m("MULTIPLY", g.m("MULTIPLY", g.m("MULTIPLY", g.m("POWER", f, 3.6), along), g.m("MULTIPLY", live, uv.outputs[0])), near)
    k = g.m("MULTIPLY", k, g.range(g.v("LENGTH", flat(geo.outputs["Incoming"]), out=1), .22, .6))       # not into the open end
    add = g("ShaderNodeAddShader")
    g.t.links.new(g("ShaderNodeBsdfTransparent").outputs[0], add.inputs[0])
    g.t.links.new(g("ShaderNodeEmission", Color=_rgb(color), Strength=g.m("MULTIPLY", k, .95 * much)).outputs[0], add.inputs[1])
    g("ShaderNodeOutputMaterial", Surface=add)
    m.surface_render_method = "BLENDED"
    m["pic_nohaze"] = m["pic_keep"] = True
    g.tidy()
    rnd = random.Random(3)
    v, fa, uvs, tubes = [], [], [], []
    u = a.cross(Vector((0, 1, 0)) if abs(a.y) < .9 else Vector((1, 0, 0))).normalized()
    w = a.cross(u)
    bpy.context.view_layer.update()
    dg, sc = bpy.context.evaluated_depsgraph_get(), _S()

    def free(p, r):                                  # light does not come through a trunk
        for q in (Vector(), u * r, u * -r, w * r, w * -r):
            hit, h, *_ = sc.ray_cast(dg, Vector(at) + p + q + a * 1.2, a)
            if hit and h.z < at[2] + .55 * size[2]:
                return False
        return True
    win = _S().get("pic_window") if _S().get("pic_set") in {"room", "workshop"} else None
    if win:                                          # through the panes, down to the floor. Only when the sun looks in
        into = Vector(win[3:6])
        across = Vector((0, 0, 1)).cross(into).normalized()
        for i in range(34 if a.dot(into) < -.15 else 0):
            r = rnd.uniform(.05, .15)
            p = Vector(win[:3]) + across * rnd.uniform(-.5, .5) * (win[6] - .2) + Vector((0, 0, rnd.uniform(-.5, .5) * (win[7] - .2))) - Vector(at)
            tubes.append((p - a * ((p.z + .1) / a.z), (p.z + .1) / a.z, r, rnd.uniform(.25, .7) * .26))
    for grp in range(0 if win else 15):              # holes in the leaves come in groups: a few strong, most of them faint
        cx, cy, st = rnd.uniform(-.5, .5) * size[0], rnd.uniform(.05, .95) * size[1], .3 + 1.1 * rnd.random() ** 2.5
        for _ in range(rnd.randint(2, 6)):
            r = rnd.uniform(.05, .20) * (3 if rnd.random() < .25 else 1)
            foot = Vector((cx + rnd.gauss(0, .9), cy + rnd.gauss(0, .9), -.3))
            if free(foot, r):
                for _ in range(3):                       # one hole, several overlapping beams: soft inside, never a pipe
                    q = r * rnd.uniform(.6, 1.7)
                    tubes.append((foot + (u * rnd.gauss(0, 1) + w * rnd.gauss(0, 1)) * r * .8, size[2] / a.z, q, st * rnd.uniform(.3, .8) / (1.6 + q * 2)))
    for foot, L, r, st in tubes:
        i = len(v)
        for j in range(20):
            t = 2 * PI * (j % 10) / 10
            v.append(foot + a * (L if j > 9 else 0) + (u * math.cos(t) + w * math.sin(t)) * r * (1.0 if j < 10 else .8 if not win else .9))
        for j in range(10):
            q = (j + 1) % 10
            fa.append((i + j, i + q, i + 10 + q, i + 10 + j))
            uvs += [(st, 0), (st, 0), (st, 1), (st, 1)]
    me = _mesh("shafts", v, fa, m, True)
    lay = me.uv_layers.new(name="UVMap")
    lay.data.foreach_set("uv", [q for z in uvs for q in z])
    c = _coll("air.shafts")
    o = _obj("shafts", me, c, at)
    o["pic_keep"], o["pic_call"] = True, call
    o.visible_diffuse = o.visible_glossy = o.visible_transmission = o.visible_shadow = False
    if win and not tubes:
        print("air: from where sky() has put it the sun does not shine in at this window: no beams")
    return o


# ------------------------------------------------------------------ the check

def _shots():
    """[(frame, last frame, camera)] from the markers of the timeline, or the one camera there is."""
    sc = _S()
    mk = sorted((m for m in sc.timeline_markers if m.camera), key=lambda m: m.frame)
    if not mk:
        return [(sc.frame_start, sc.frame_end, sc.camera)] if sc.camera else []
    return [(m.frame, (mk[i + 1].frame - 1) if i + 1 < len(mk) else max(sc.frame_end, m.frame), m.camera) for i, m in enumerate(mk)]


def _subject_of(cam):
    names = json.loads(cam.get("pic", "{}")).get("sub") or []
    obs = [bpy.data.objects[n] for n in names if n and n in bpy.data.objects]
    return obs if len(obs) > 1 else obs[0] if obs else None


def _hidden(cam, sub, m, dg):
    """How much of face and body stands behind something: (part, name of what is in the way), or None."""
    names, o = {p.name for p in _parts(sub)}, cam.matrix_world.translation
    L, hit = cam.data.lens, []
    for q in m.get("members", [m]):
        across = q["fwd"].cross(Vector((0, 0, 1)))
        body = [q["eyes"], q["L"], q["R"], q["chin"], q["crown"]] + [q["chin"].lerp(q["feet"], t) + across * s * q["wide"] * .3 for t in (.15, .35, .6, .85) for s in (-1, 1)]
        for i, p in enumerate(body):
            u, v, dep = project(p, cam.matrix_world, L)
            if not (0 < u < 1 and 0 < v < 1) or dep < 0:
                continue
            way, at, what = p - o, o, None
            for _ in range(6):
                ok, x, _, _, ob, _ = _S().ray_cast(dg, at, way.normalized(), distance=max(1e-4, (p - at).length - q["deep"] * .75))
                if ok and ob and (ob.name in names or ob.get("pic_keep") or not ob.visible_camera or ob.display_type == "WIRE"):
                    at = x + way.normalized() * 1e-3
                    continue
                what = ob.name if ok and ob else None
                break
            hit += [(what, 4 if i < 5 else 1)]
    lost = sum(w for n, w in hit if n)
    if not hit or lost < .30 * sum(w for _, w in hit):
        return None
    who = [n for n, w in hit if n for _ in range(w)]
    return lost / sum(w for _, w in hit), max(set(who), key=who.count)


def _cast(cam, sub, m, w=128):
    """What stands in which part of the picture: 0 nothing, 1 the set, 2 the subject, 3 a face. The outline comes from
    a render where everything else is a hole (so hair counts), the face from looking along rays."""
    sc = _S()
    r = sc.render
    h = max(8, round(w * r.resolution_y / r.resolution_x))
    names = {p.name for p in _parts(sub)}
    was = [(o, o.is_holdout) for o in bpy.data.objects]
    path = os.path.join(bpy.app.tempdir, "pic.mask.png")
    try:
        for o, _ in was:
            o.is_holdout = o.name not in names
        with _still(path, 2 * h, 8, True):
            r.film_transparent, r.use_compositing, r.use_motion_blur = True, False, False
            bpy.ops.render.render(write_still=True)
    finally:
        for o, x in was:
            o.is_holdout = x
    who = np.where(_shrink(_load(path, True)[..., 3], h, w) > .5, 2, 1)
    dg = bpy.context.evaluated_depsgraph_get()
    sw, sh, _ = _sensor(cam)
    L = cam.evaluated_get(dg).data.lens
    M = cam.matrix_world.copy()
    o0, R = M.translation, M.to_3x3()
    for q in m.get("members", [m]):
        if q["kind"] != "character":
            continue
        u, v, dep = project(q["eyes"], M, L)
        f = (q["eyes"] - q["chin"]).length
        k = f * 1.1 / max(1e-3, dep) * L
        for j in range(max(0, int((1 - v - k / sh) * h)), min(h, int((1 - v + k / sh) * h) + 1)):
            for i in range(max(0, int((u - k / sw) * w)), min(w, int((u + k / sw) * w) + 1)):
                if who[j, i] != 2:
                    continue
                d = (R @ Vector((((i + .5) / w - .5) * sw / L, (.5 - (j + .5) / h) * sh / L, -1))).normalized()
                o = o0.copy()
                for _ in range(5):
                    hit, at, _, _, ob, _ = sc.ray_cast(dg, o, d)
                    if hit and ob and (ob.get("pic_keep") or ob.display_type == "WIRE" or not ob.visible_camera or "gobo" in ob.name):
                        o = at + d * 1e-3
                        continue
                    break
                if hit and ob and ob.name in names:
                    x = at - q["eyes"]
                    if x.length < f * 1.05 and x.dot(q["fwd"]) > -.55 * q["deep"] * .5 and abs(x.dot(q["fwd"].cross(Vector((0, 0, 1))))) < .34 * q["wide"]:
                        who[j, i] = 3
    return who


_lin = lambda a: np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4)
_lum = lambda a: a[..., 0] * .2126 + a[..., 1] * .7152 + a[..., 2] * .0722


def _shrink(a, h, w):
    H, W = a.shape[:2]
    ys, xs = (np.arange(H) * h // H), (np.arange(W) * w // W)
    out = np.zeros((h, w) + a.shape[2:])
    n = np.zeros((h, w))
    np.add.at(out, (ys[:, None], xs[None, :]), a)
    np.add.at(n, (ys[:, None], xs[None, :]), 1)
    return out / (n[..., None] if a.ndim == 3 else n)


def check(sub=None, frame=None, flicker=False, film=False, height=300, path=None, show=True):
    """Render small and measure what an eye would complain about. Returns numbers and "notes": each note says what to change.
    flicker=True renders three frames in a row (at the samples that are set). film=True looks at every shot of the timeline
    in its middle and at every cut: the line, jump cuts, where the eye has to jump."""
    sc = _S()
    sub = _sub(sub) if isinstance(sub, str) or sub else None
    if film:
        sh = _shots()
        out = {"shots": [check(None, (a + b) // 2, False, False, height, None, show) for a, b, c in sh], "cuts": _cuts(sh, show)}
        return out
    if frame is not None:
        sc.frame_set(frame)
    for a, b, c in _shots():
        if a <= sc.frame_current <= b:
            sc.camera = c
    cam = sc.camera
    sub = sub or _subject_of(cam)
    notes, r = [], {"frame": sc.frame_current, "camera": cam.name}
    img = _render(path, height)
    H, W = img.shape[:2]
    Y = _lum(img)
    r["clipped"] = round(float((img.min(-1) > .965).mean()) * 100, 1)
    r["crushed"] = round(float((img.max(-1) < .02).mean()) * 100, 1)
    r["mean"] = round(float(Y.mean()) * 100)
    mood = cam.get("pic_mood", sc.get("pic_mood", ""))
    if r["clipped"] > 2:
        notes.append(f"{r['clipped']} % of the picture is burnt out: lower the lamp or sky that does it (its Exposure), or look(exposure=-.3)")
    if r["crushed"] > (45 if mood in {"menace", "fire", "night", "silhouette"} else 22):
        notes.append(f"{r['crushed']} % is black without detail: fill +1 stop, a kick light, haze(), or something far away that glows")
    if sub:
        m = measure(sub)
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        cd = cam.evaluated_get(dg).data
        M, L = cam.matrix_world.copy(), cd.lens
        ue, ve, dep = project(m["eyes"], M, L)
        vt, vc, vb = project(m["top"], M, L)[1], project(m["chin"], M, L)[1], project(m["feet"], M, L)[1]
        face = abs(project(m["crown"], M, L)[1] - vc)
        r.update(eyes=(round(ue, 2), round(ve, 2)), headroom=round(1 - vt, 2), face_height=round(face, 2))
        asked = json.loads(cam.get("pic", "{}")).get("size", "")
        if not (0 < ue < 1 and 0 < ve < 1) or dep < 0:
            notes.append("the eyes are outside of the picture")
        elif vt > 1 and asked not in {"ECU", "CU"}:
            notes.append("the head is cut off above")
        elif 1 - vt > .34 and asked not in {"EWS", "XWS", ""} and m["kind"] == "character":
            notes.append(f"much empty room over the head ({1 - vt:.0%}): the figure sinks")
        right = M.to_3x3() @ Vector((1, 0, 0))
        looks = m["fwd"].dot(right)
        if m["kind"] == "character" and abs(looks) > .35 and (ue - .5) * looks > .09:
            notes.append(f"it looks out of the picture: put the eyes at u = {.5 - .14 * math.copysign(1, looks):.2f} (at=), unless that is the point")
        for n, v in (("ankles", project(m["feet"].lerp(m["knees"], .22), M, L)[1]), ("knees", project(m["knees"], M, L)[1])):
            if m["kind"] == "character" and abs(v) < .025 and dep > 0:
                notes.append(f"the lower edge cuts at the {n}: go closer or wider")
        # sharpness of the eyes
        if cd.dof.use_dof:
            fo = cd.dof.focus_object
            fd = -(M.inverted() @ fo.evaluated_get(dg).matrix_world.translation).z if fo else cd.dof.focus_distance
            f = L / 1000
            coc = f * f / cd.dof.aperture_fstop / max(1e-3, fd - f) * abs(dep - fd) / max(1e-3, dep) / (_sensor(cam)[1] / 1000)
            r["eye_blur"] = round(coc * 100, 2)
            if coc > .004 and m["kind"] == "character":
                notes.append(f"the eyes are soft (blur {coc:.1%} of the height): focus on them, or fstop {cd.dof.aperture_fstop * coc / .002:.1f}")
        who = _cast(cam, sub, m)
        h, w = who.shape
        small, sy = _shrink(img, h, w), None
        sy = _lum(small)
        fig, fc = who >= 2, who == 3
        r["figure"] = round(float(fig.mean()) * 100, 1)
        hid = _hidden(cam, sub, m, dg)
        if not fig.any() and dep > 0:
            notes.append("the subject cannot be seen: something stands in front of it, or it is not in the frame")
        elif hid:
            notes.append(f"{hid[0]:.0%} of it is hidden behind {hid[1]!r}: camera higher or to the other side, or take that away")
        if fig.any() and (~fig).any():
            pad = np.pad(fig, 1)
            inn = fig & ~(pad[:-2, 1:-1] & pad[2:, 1:-1] & pad[1:-1, :-2] & pad[1:-1, 2:])
            diffs = []
            for j, i in zip(*np.nonzero(inn)):
                ya, yb, xa, xb = max(0, j - 3), j + 4, max(0, i - 3), i + 4
                a, b = sy[ya:yb, xa:xb][fig[ya:yb, xa:xb]], sy[ya:yb, xa:xb][~fig[ya:yb, xa:xb]]
                ca, cb = small[ya:yb, xa:xb][fig[ya:yb, xa:xb]], small[ya:yb, xa:xb][~fig[ya:yb, xa:xb]]
                if len(b) > 2 and 0 < j < h - 1:
                    diffs.append((abs(a.mean() - b.mean()), np.abs(ca.mean(0) - cb.mean(0)).max(), i, j))
            if diffs:
                d = np.array(diffs)
                r["separation"] = round(float(np.median(d[:, 0])) * 100)          # of value
                r["separation_color"] = round(float(np.median(d[:, 1])) * 100)
                lost = float(((d[:, 0] < .05) & (d[:, 1] < .10)).mean())
                r["lost_edge"] = round(lost * 100)
                if r["figure"] > 1 and (r["separation"] < 8 and r["separation_color"] < 16 and lost > .22 or lost > .45):
                    weak = d[(d[:, 0] < .05)]
                    side = "left" if len(weak) and weak[:, 2].mean() < d[:, 2].mean() else "right"
                    dark = sy[fig].mean() < .35
                    notes.append(f"the figure melts into the background ({r['lost_edge']} % of its edge, mostly {side}): "
                                 + ("rim +1 stop, or something brighter behind it" if dark else "darker or bluer background, haze() behind it, or turn the camera"))
        if fc.sum() >= 6:
            v = sy[fc]
            r["face"] = round(float(np.median(v)) * 100)
            ln = np.sort(_lin(v))
            a, b = ln[int(len(ln) * .15)], ln[int(len(ln) * .85)]
            r["face_ratio"] = round(float(np.log2(max(b, 1e-3) / max(a, 1e-3))), 1)
            lo, hi = {"night": (16, 50), "fire": (22, 62), "menace": (8, 45), "silhouette": (0, 20), "sad": (24, 55), "neon": (20, 60), "lamp": (28, 66)}.get(mood, (34, 74))
            lit = r["face"]
            if m["kind"] in {"character", "group"} and not sc.get("pic_style"):      # dark skin is not a dark light: hold a light meter to the face
                lit = r["meter"] = _meter(sub, fc, height)
            if lit < lo:
                notes.append(f"too little light on the face (meter {lit}, this mood wants {lo} to {hi}): key or fill +{max(.5, round(math.log2(max(1.1, (lo + 10) / max(4, lit))) * 2.2, 1))} stops")
            if lit > hi:
                notes.append(f"too much light on the face (meter {lit}, this mood wants {lo} to {hi}): key -{max(.3, round(math.log2(max(1.1, lit / hi)) * 2.4, 1))} stops")
            if r["face_ratio"] < .5 and face > .12 and mood not in {"comedy", "silhouette"}:
                notes.append("the face is flat: key further to the side (azimuth 55 to 70) or fill -1 stop")
            if r.get("figure") and face > .16 and m["kind"] == "character":
                for s in "LR":
                    u, v_, _ = project(m[s], M, L)
                    q = max(3, int(face * H * .10))
                    x, y = int(u * W), int((1 - v_) * H)
                    z = Y[max(0, y - q):y + q, max(0, x - q):x + q]
                    seen = z.size and m["fwd"].dot((M.translation - m[s]).normalized()) > .25
                    if seen:
                        r["eye_light." + s] = round(float(z.max() - np.median(z)) * 100)
                if r.get("eye_blur", 0) < 1 and sc.get("pic_style") not in {"paper", "ink"} and all(r.get("eye_light." + s, 99) < 25 for s in "LR"):
                    notes.append("dead eyes, no light in them: light(..., eye=.8), or raise the Exposure of the lamp .eye")
        else:
            v = None
    if flicker:
        f = sc.frame_current
        ys = []
        for i in range(3):
            sc.frame_set(f + i)
            ys.append(_shrink(_lum(_render(None, height)), 36, 64))
        sc.frame_set(f)
        d = np.abs(ys[1] - (ys[0] + ys[2]) / 2)
        r["flicker"] = round(float(np.percentile(d, 75)) * 100, 2)
        r["pump"] = round(float(abs(ys[1].mean() - (ys[0].mean() + ys[2].mean()) / 2)) * 100, 2)
        if r["flicker"] > .6:
            notes.append(f"still parts flicker ({r['flicker']} %): more samples; EEVEE: quality('final'); Cycles: twice the samples, threshold .01")
    r["notes"] = notes
    if show:
        print("check " + " ".join(f"{k}={v}" for k, v in r.items() if k != "notes"))
        for n in notes:
            print("  ! " + n)
        if not notes:
            print("  nothing to complain about: now look at it")
    return r


def _meter(sub, fc, height):
    """The brightness a face of middle light skin would have in this light, whatever color this one has."""
    n = "pic_meter"
    m = bpy.data.materials.get(n) or bpy.data.materials.new(n)
    g = _G(m.node_tree, True)
    g("ShaderNodeOutputMaterial", Surface=g("ShaderNodeBsdfDiffuse", Color=(.46, .46, .46, 1)))
    vl = bpy.context.view_layer
    clear = [o for o in vl.objects if o.type == "MESH" and not o.hide_render and (any(c.name.startswith("air.") for c in o.users_collection) or
             o.material_slots and all(s.material and s.material.surface_render_method == "BLENDED" for s in o.material_slots))]
    keep, vl.material_override = vl.material_override, m
    try:
        for o in clear:                              # panes, beams and rain would turn into grey walls
            o.hide_render = True
        y = _lum(_shrink(_render(None, height), *fc.shape))
    finally:
        for o in clear:
            o.hide_render = False
        vl.material_override = keep
        bpy.data.materials.remove(m)
    return round(float(np.median(y[fc])) * 100)


def _cuts(sh, show=True):
    """Between the shots: the line, the 30 degrees, the direction a character looks, the way of the eye."""
    sc = _S()
    keep, info, notes = sc.frame_current, [], []
    for a, b, c in sh:
        sub = _subject_of(c)
        q = []
        for f in (a, b):
            sc.frame_set(f)
            M, L = c.matrix_world.copy(), c.data.lens
            m = measure(sub) if sub else None
            q.append(dict(M=M, m=m, eye=project(m["eyes"], M, L) if m else None, look=m["fwd"].dot(M.to_3x3() @ Vector((1, 0, 0))) if m else 0,
                          face=abs(project(m["crown"], M, L)[1] - project(m["chin"], M, L)[1]) if m else 0))
        info.append((a, b, c, sub, q))
    sc.frame_set(keep)
    for x, y in zip(info, info[1:]):
        A, B, tag = x[4][1], y[4][0], f"cut at {y[0]} ({x[2].name} > {y[2].name})"
        sa, sb = _line_side(A["M"].translation), _line_side(B["M"].translation)
        if sa is not None and sa * sb < 0:
            notes.append(f"{tag}: the camera jumps over the line. Turn the angle to the other side, or cut to a wide shot, or move across it in one shot")
        if A["m"] and B["m"] and x[3] is y[3]:
            va, vb = [(q["M"].translation - q["m"]["eyes"]).normalized() for q in (A, B)]
            ang = math.degrees(va.angle(vb))
            step = max(A["face"], B["face"]) / max(1e-3, min(A["face"], B["face"]))
            if ang < 25 and step < 1.45:
                notes.append(f"{tag}: a jump cut: {ang:.0f} degrees and size x{step:.1f}. Turn by 30 or change the size by two steps")
            if A["look"] * B["look"] < 0 and min(abs(A["look"]), abs(B["look"])) > .3 and A["m"]["fwd"].angle(B["m"]["fwd"]) < .8 and sa is None:
                notes.append(f"{tag}: it suddenly looks the other way across the screen")
        if A["eye"] and B["eye"]:
            d = math.hypot(A["eye"][0] - B["eye"][0], (A["eye"][1] - B["eye"][1]) * .56)
            if d > .42:
                notes.append(f"{tag}: the eye has to jump {d:.0%} of the picture. Let the second shot begin where the first one ended")
    if show:
        for n in notes:
            print("  ! " + n)
        if not notes and len(info) > 1:
            print(f"  {len(info) - 1} cuts: the line holds")
    return notes


# ------------------------------------------------------------------ a stand-in

def stand_in(name="pip", at=(0, 0, 0), turn=0.0, coat="#c23a2b", skin="#e8b08a", height=1.1):
    """A child in a hooded coat with the roles and faces of the contract, to try light and camera before the hero exists."""
    if _mine(name):                                    # a repeated call replaces it, also where its data were kept
        for o in [_mine(name), *_mine(name).children_recursive]:
            bpy.data.objects.remove(o)
    col = _coll(name)
    arm = bpy.data.armatures.new(name)
    rig = _obj(name, arm, col)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    bones = {"root": ((0, 0, 0), (0, .2, 0), None), "hips": ((0, 0, .36), (0, 0, .5), "root"), "chest": ((0, 0, .5), (0, 0, .64), "hips"),
             "neck": ((0, 0, .64), (0, 0, .68), "chest"), "head": ((0, 0, .68), (0, 0, 1.1), "neck"), "eyes": ((0, -1, .86), (0, -1.1, .86), "root")}
    for b, (h, t, p) in bones.items():
        e = arm.edit_bones.new(b)
        e.head, e.tail, e.parent = h, t, arm.edit_bones.get(p) if p else None
    bpy.ops.object.mode_set(mode="OBJECT")

    def part(n, me, bone):
        o = _obj(f"{name}.{n}", me, col)
        o.parent = rig
        o.vertex_groups.new(name=bone).add(range(len(me.vertices)), 1, "REPLACE")
        o.modifiers.new("rig", "ARMATURE").object = rig
        o.add_rest_position_attribute = True
        return o

    def ball(n, c, r, mat, bone, seg=48, fn=None):
        pr = [(max(1e-4, math.sin(PI * i / (seg // 2))), -math.cos(PI * i / (seg // 2))) for i in range(seg // 2 + 1)]
        me = _lathe(n, pr, mat, seg, cap=False)
        for v in me.vertices:
            q = Vector((v.co.x * r[0], v.co.y * r[1], v.co.z * r[2]))
            v.co = (fn(q) if fn else q) + Vector(c)
        return part(n, me, bone)
    mc = material("felt", coat, name + ".coat", size=.8)
    ms = material("skin", skin, name + ".skin")
    g = _G(ms.node_tree)                               # warm cheeks and nose
    b = next(n for n in ms.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    p, src = g("ShaderNodeAttribute", {"attribute_name": "rest_position"}).outputs["Vector"], b.inputs["Base Color"].links[0].from_socket
    x = g("ShaderNodeSeparateXYZ", Vector=p)
    q = g("ShaderNodeCombineXYZ", X=g.m("ABSOLUTE", x.outputs[0]), Y=x.outputs[1], Z=x.outputs[2]).outputs[0]
    red = g.m("ADD", g.range(g.v("DISTANCE", q, (.098, -.13, .810), out=1), .062, .0), g.range(g.v("DISTANCE", q, (0, -.175, .845), out=1), .04, .0))
    g.put(b.inputs["Base Color"], g.mix(g.m("MULTIPLY", red, .55), src, g.mix(1.0, src, _rgb("#ff8f78"), "MULTIPLY")))
    ml = material("leather", "#4a2f22", name + ".boots")
    v, f, n, rows = [], [], 64, 26                     # the hood grows from the edge around the face to the back
    for i in range(rows + 1):
        th = math.radians(46) + (PI - math.radians(46)) * i / rows
        for k in range(n):
            a = 2 * PI * k / n
            q = Vector((.215 * math.sin(th) * math.cos(a), -.205 * math.cos(th), .228 * math.sin(th) * math.sin(a)))
            top = max(0, q.z / .228)
            q += Vector((0, .10 * top ** 2 - (.035 if i == 0 else 0), .06 * top ** 3 + .03 * max(0, q.y / .2) * top))
            v.append(q + Vector((0, .035, .872)))
    f = [(i * n + k, (i + 1) * n + k, (i + 1) * n + (k + 1) % n, i * n + (k + 1) % n) for i in range(rows) for k in range(n)]
    hood = part("hood", _mesh("hood", v, f, mc), "head")
    so = hood.modifiers.new("thick", "SOLIDIFY")
    so.thickness, so.offset = .024, -.2
    su = hood.modifiers.new("soft", "SUBSURF")
    su.levels = su.render_levels = 1
    face = ball("face", (0, -.005, .86), (.172, .165, .178), ms, "head", 64,
                lambda q: q + Vector((0, -.012 * math.exp(-((q.x / .02) ** 2 + ((q.z + .012) / .016) ** 2)) * (q.y < 0) - .010 * math.exp(-(((abs(q.x) - .085) / .04) ** 2 + ((q.z + .055) / .04) ** 2)) * (q.y < 0), 0)))
    # eyes: ball with iris in the shader, lids in the face mesh that can close
    me = bpy.data.materials.new(name + ".eye")
    g = _G(me.node_tree, True)
    lay = g("ShaderNodeAttribute", {"attribute_name": "gaze"}).outputs[2]
    iris = g.ramp(lay, [(0, "#000000"), (.36, "#050303"), (.40, "#5a2c14"), (.66, "#a8622c"), (.74, "#2a130a"), (.80, "#efe6dc"), (1, "#f4ece4")])
    g("ShaderNodeOutputMaterial", Surface=g("ShaderNodeBsdfPrincipled", Base_Color=iris, Roughness=.06, Coat_Weight=1.0, Coat_Roughness=.02, Subsurface_Weight=.1, Subsurface_Scale=.01))
    g.tidy()
    for s, x in (("L", .066), ("R", -.066)):
        c = Vector((x, -.137, .872))
        e = ball("eye." + s, c, (.041, .036, .047), me, "head", 40)
        gz = Vector((x * .10, -1, .02)).normalized()
        at_ = e.data.attributes.new("gaze", "FLOAT", "POINT")
        for i, v in enumerate(e.data.vertices):
            q = (v.co - c)
            q = Vector((q.x / .041, q.y / .036, q.z / .047)).normalized()
            at_.data[i].value = min(1, math.degrees(q.angle(gz)) / 62)
    vs, fs, shut = [], [], {"L": {}, "R": {}}
    for s, x in (("L", .066), ("R", -.066)):
        for up in (1, -1):
            i0 = len(vs)
            for a in range(5):
                for b in range(17):
                    th, ph = math.radians(8 + a * 14 - 8), PI * b / 16
                    lat = math.radians(62 if up > 0 else 66) + a * math.radians(9)
                    def on(t):
                        return Vector((x - .043 * math.cos(ph) * 1.0, -.137 - .0385 * math.sin(ph) * math.cos(t), .872 + .0495 * math.sin(ph) * math.sin(t)))
                    t_open = up * (math.radians(50) + a * math.radians(10))
                    t_shut = up * a * math.radians(20) - math.radians(18)
                    shut[s][len(vs)] = on(t_shut)
                    vs.append(on(t_open))
            for a in range(4):
                for b in range(16):
                    fs.append((i0 + a * 17 + b, i0 + a * 17 + b + 1, i0 + (a + 1) * 17 + b + 1, i0 + (a + 1) * 17 + b))
    lids = part("lids", _mesh("lids", vs, fs, ms), "head")
    lids.shape_key_add(name="Basis")
    for s in "LR":
        k = lids.shape_key_add(name="blink." + s, from_mix=False)
        k.value = 0
        for i, p in shut[s].items():
            k.data[i].co = p
    so = lids.modifiers.new("thick", "SOLIDIFY")
    so.thickness, so.offset = .003, 1
    mouth = [(x / 10 * .034, -.158 - .0135 * (1 - (x / 10) ** 2) , .782 + .008 * (x / 10) ** 2) for x in range(-10, 11)]
    v, f = [], []
    for i, p in enumerate(mouth):
        for k in range(6):
            t = 2 * PI * k / 6
            r = .0026 * (1 - (abs(i - 10) / 10.6) ** 2) ** .5
            v.append((p[0], p[1] + r * math.cos(t), p[2] + r * math.sin(t)))
    f = [(i * 6 + k, i * 6 + (k + 1) % 6, (i + 1) * 6 + (k + 1) % 6, (i + 1) * 6 + k) for i in range(20) for k in range(6)]
    part("mouth", _mesh("mouth", v, f, material("skin", "#8a3b30", name + ".lip")), "head")
    for s in (1, -1):
        b = [(s * (.030 + .066 * i / 10), -.160 + .028 * (i / 10) ** 2 , .950 + .010 * math.sin(PI * i / 10) - .012 * (i / 10) ** 2) for i in range(11)]
        v, f = [], []
        for i, p in enumerate(b):
            r = .0062 * math.sin(PI * (i + .8) / 11.5)
            for k in range(6):
                v.append((p[0], p[1] + r * .7 * math.cos(2 * PI * k / 6), p[2] + r * math.sin(2 * PI * k / 6)))
        f = [(i * 6 + k, i * 6 + (k + 1) % 6, (i + 1) * 6 + (k + 1) % 6, (i + 1) * 6 + k) for i in range(10) for k in range(6)]
        part("brow" + ("L" if s > 0 else "R"), _mesh("brow", v, f, material("felt", "#5a3020", name + ".brow", size=.3)), "head")
    part("coat", _lathe("coat", [(.16, .13), (.225, .135), (.232, .15), (.205, .30), (.17, .45), (.135, .60), (.10, .67), (.07, .69)], mc, 64, .03, 2), "hips")
    sc_ = _lathe("scarf", [(.09 + .045 * math.cos(2 * PI * k / 14) * 1.15, .675 + .034 * math.sin(2 * PI * k / 14)) for k in range(15)], material("cloth", "#e9d8b4", name + ".scarf", size=1.6), 48, .05, 5, cap=False)
    part("scarf", sc_, "chest")
    for s in (1, -1):
        ball(f"arm{s}", (s * .195, -.02, .46), (.052, .055, .15), mc, "chest", 28, lambda q, s=s: Matrix.Rotation(s * -.32, 3, "Y") @ q)
        ball(f"mitt{s}", (s * .247, -.035, .315), (.043, .046, .05), material("cloth", "#e9d8b4", name + ".scarf", size=1.6), "chest", 24)
        ball(f"button{s}", (.0, -.150 if s > 0 else -.195, .54 if s > 0 else .40), (.017, .012, .017), ml, "chest", 20)
        ball(f"boot{s}", (s * .085, -.025, .055), (.066, .098, .075), ml, "root", 28, lambda q: Vector((q.x, q.y, max(q.z, -.055))))
        part(f"leg{s}", _lathe("leg", [(.05, .06), (.052, .2)], material("cloth", "#3a3f55", name + ".leg"), 20), "root").location.x = s * .085
    rig["astrid_roles"] = json.dumps({k: k for k in bones})
    rig["astrid_faces"], rig["astrid_height"] = lids.name, 1.1
    rig.location, rig.rotation_euler, rig.scale = at, (0, 0, math.radians(turn)), (height / 1.1,) * 3
    bpy.context.view_layer.update()
    return rig
