"""Realistic people for character.py, acting.py and picture.py: body, skin, hair and clothes of MPFB (MakeHuman), the skeleton, the controls and the 33 face movements of this kit.

MPFB is an add-on of its own and not part of Astrid OS: ready() says whether it is there. Figures for a cartoon are made by character.py, not here.

    import real
    real.ready()                                    # "" is good, else the sentence that says what is missing
    ada = real.person("Ada", age=34, gender="female", origin="african", hair="bob", clothes="jacket", shoes="boots")
"""
import importlib
import json
import math
import os
from types import SimpleNamespace

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

import character as C
from character import HAIRS, _basis, _unit, _v, rgb

ID = "bl_ext.user_default.mpfb"
FOLDERS = [os.environ.get("ASTRID_MPFB", ""), "~/.local/share/astrid/mpfb/extensions", ""]   # the last one: where Blender itself keeps its add-ons

# hair: cards with a picture of strands. They keep their form and move with the head
HAIR = {"none": None, "bob": "bob02", "fringe": "bob01", "long": "long01", "side": "braid01", "ponytail": "ponytail01", "afro": "afro01",
        "short": "short02", "crop": "short01", "sweep": "short03", "slick": "short04"}
BEARD = {"none": None, "beard": ("wild_thick_beard",), "full": ("wild_thick_beard", "wild_thick_moustache"), "mustache": ("wild_thick_moustache",)}
CLOTHES = {"shirt": "male_casualsuit01", "stripes": "male_casualsuit03", "jacket": "male_casualsuit05", "tee": "male_casualsuit06", "suit": "male_elegantsuit01",
           "overalls": "male_worksuit01", "blouse": "female_elegantsuit01"}   # always top and trousers or skirt in one piece. The others of MakeHuman wear its sign
SHOES = {"none": None, "loafers": "shoes01", "flats": "shoes02", "boots": "shoes03", "sneakers": "shoes04", "trainers": "shoes05", "heels": "shoes06"}
EYES = {"brown": "brown", "hazel": "brownlight", "green": "green", "blue": "blue", "grey": "grey", "ice": "ice", "sea": "bluegreen", "deep": "deepblue"}
ORIGIN = {"african": (.9, .05, .05), "asian": (.05, .9, .05), "european": (.05, .05, .9), "mixed": (.34, .33, .33)}

# face movements of the kit as sums of the ones of ARKit and the mouths of speech. "S" becomes Left or Right; (name, much, half): half keeps one side of a movement that moves both
FACE = {
    "blink": [("eyeBlinkS", 1)], "squint": [("eyeSquintS", .9), ("cheekSquintS", .55)], "lid_wide": [("eyeWideS", 1)],
    "brow_up": [("browOuterUpS", .9), ("browInnerUp", .8, 1)], "brow_down": [("browDownS", 1)], "brow_sad": [("browInnerUp", 1, 1), ("browDownS", .35)],
    "look_down": [("eyeLookDownS", .8)], "look_up": [("eyeLookUpS", .8)],
}
MOUTH = {
    "smile": [("mouthSmileLeft", .78), ("mouthSmileRight", .78), ("cheekSquintLeft", .25), ("cheekSquintRight", .25), ("mouthDimpleLeft", .2), ("mouthDimpleRight", .2)],
    "frown": [("mouthFrownLeft", .9), ("mouthFrownRight", .9), ("mouthShrugLower", .35)], "mouth_wide": [("mouthStretchLeft", .8), ("mouthStretchRight", .8)],
    "mouth_narrow": [("mouthPucker", .8)], "sneer": [("noseSneerLeft", .9), ("noseSneerRight", .9), ("mouthUpperUpLeft", .35), ("mouthUpperUpRight", .35)],
    "cheek_puff": [("cheekPuff", 1)], "jaw_side": [("jawLeft", 1)], "AA": [("jawOpen", .62), ("mouthLowerDownLeft", .25), ("mouthLowerDownRight", .25), ("mouthUpperUpLeft", .15), ("mouthUpperUpRight", .15)],
    "EE": [("viseme_E", 1)], "IH": [("viseme_I", 1)], "OH": [("viseme_O", 1)], "OO": [("viseme_U", 1)], "MBP": [("viseme_PP", 1)], "FV": [("viseme_FF", 1)], "TH": [("viseme_TH", 1)], "L": [("viseme_nn", 1)], "SS": [("viseme_SS", 1)],
}
# what makes a face this one face: pairs of MakeHuman that are moved a little by chance, and how far
TRAITS = [("nose/nose-scale-horiz", .5), ("nose/nose-scale-vert", .5), ("nose/nose-hump", .5), ("nose/nose-point-width", .5), ("nose/nose-volume", .4), ("nose/nose-width2", .4), ("mouth/mouth-scale-horiz", .45),
          ("mouth/mouth-upperlip-volume", .5), ("mouth/mouth-lowerlip-volume", .5), ("mouth/mouth-cupidsbow", .5), ("chin/chin-width", .5), ("chin/chin-height", .4), ("chin/chin-jaw-drop", .4), ("chin/chin-prominent", .4),
          ("cheek/*-cheek-bones", .6), ("cheek/*-cheek-volume", .5), ("cheek/*-cheek-inner", .4), ("head/head-scale-horiz", .35), ("head/head-fat", .35), ("eyes/*-eye-scale", .35), ("eyes/*-eye-height2", .4), ("forehead/forehead-temple", .4)]


def _service(file, name):
    return getattr(importlib.import_module(ID + ".services." + file), name)


def ready():
    """'' when realistic people can be made, else what is missing."""
    import addon_utils
    if ID in bpy.context.preferences.addons and addon_utils.check(ID)[1]:
        return ""
    for f in FOLDERS:
        d = os.path.expanduser(f) or bpy.utils.user_resource("EXTENSIONS")
        if os.path.isfile(os.path.join(d, "user_default", "mpfb", "blender_manifest.toml")):
            if f:
                os.environ["BLENDER_USER_EXTENSIONS"] = d   # only for this Blender
                r = next(r for r in bpy.context.preferences.extensions.repos if r.module == "user_default")
                r.use_custom_directory, r.custom_directory = True, os.path.join(d, "user_default")
            if addon_utils.enable(ID, default_set=True) is None:
                return "MPFB is there but does not start. Look at what Blender printed"
            data = _service("locationservice", "LocationService").get_user_data()
            if not os.path.isdir(os.path.join(data, "skins")) or not os.path.isdir(os.path.join(data, "hair")):
                return "MPFB is there, but not the pack makehuman_system_assets (281 MB, CC0) with skins, hair and clothes"
            return ""
    return ("MPFB is not on this computer: the add-on (46 MB, GPL 3) and the packs makehuman_system_assets (281 MB), faceunits01, visemes02 and haireditor (19 MB together, all CC0) from static.makehumancommunity.org. "
            "Ask before you fetch them, or make the person with character.person")


def _pick(what, word, table):
    word = "none" if word in (None, False) else word
    if word not in table:
        raise ValueError("%s: %r. There are: %s" % (what, word, ", ".join(table)))
    return table[word]


def _tint(ob, color, lowest=None):
    """Gives a thing with a picture another color: the picture keeps its light and dark. lowest: only where the picture is brighter and paler than that (a white shirt over blue jeans)."""
    for m in ob.data.materials:
        img = m.node_tree.nodes.get("diffuseTexture") or next((n for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image and "normal" not in n.image.name.lower() and "_ao" not in n.image.name.lower()), None)      # brows have the same picture twice, the second one for the bumps
        b = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if not img or not b:
            continue
        px = np.empty(len(img.image.pixels), np.float32)
        img.image.pixels.foreach_get(px)
        px = px.reshape(-1, 4)[::7]
        lin = np.where(px[:, :3] <= .04045, px[:, :3] / 12.92, ((px[:, :3] + .055) / 1.055) ** 2.4)
        lum = lin @ np.array((.21, .72, .07))
        seen = px[:, 3] > .5
        mean = float(lum[seen].mean()) if seen.any() else .2
        t, L = m.node_tree, m.node_tree.links
        bw = t.nodes.new("ShaderNodeRGBToBW")
        L.new(img.outputs["Color"], bw.inputs[0])
        k = t.nodes.new("ShaderNodeMath")
        k.operation, k.inputs[1].default_value = "MULTIPLY", 1 / max(mean if lowest is None else float(np.percentile(lum[seen], 90)), 1e-3)
        L.new(bw.outputs[0], k.inputs[0])
        mul = t.nodes.new("ShaderNodeMix")
        mul.data_type, mul.blend_type, mul.inputs[0].default_value = "RGBA", "MULTIPLY", 1
        mul.inputs[6].default_value = (*color, 1)
        L.new(k.outputs[0], mul.inputs[7])
        out = mul.outputs[2]
        if lowest is not None:
            hsv = t.nodes.new("ShaderNodeSeparateColor")
            hsv.mode = "HSV"
            L.new(img.outputs["Color"], hsv.inputs[0])
            r = t.nodes.new("ShaderNodeMapRange")
            r.inputs[1].default_value, r.inputs[2].default_value, r.inputs[3].default_value, r.inputs[4].default_value = lowest, lowest + .08, 1, 0
            L.new(hsv.outputs[1], r.inputs[0])
            mix = t.nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            L.new(r.outputs[0], mix.inputs[0])
            L.new(img.outputs["Color"], mix.inputs[6])
            L.new(out, mix.inputs[7])
            out = mix.outputs[2]
        L.new(out, b.inputs["Base Color"])


def _strands(ob):
    """Cards shine like a helmet. Fine dark and light lines along them, and a dull surface, make hair of them."""
    for m in ob.data.materials:
        t, L = m.node_tree, m.node_tree.links
        b = next(n for n in t.nodes if n.type == "BSDF_PRINCIPLED")
        col = b.inputs["Base Color"].links[0].from_socket
        uv, size, n = t.nodes.new("ShaderNodeUVMap"), t.nodes.new("ShaderNodeMapping"), t.nodes.new("ShaderNodeTexNoise")
        size.inputs["Scale"].default_value = (420, 5, 1)
        n.inputs["Detail"].default_value = 3
        L.new(uv.outputs[0], size.inputs[0]), L.new(size.outputs[0], n.inputs["Vector"])
        r = t.nodes.new("ShaderNodeMapRange")
        for i, v in enumerate((.32, .68, .35, 1.45), 1):
            r.inputs[i].default_value = v
        mul, bump = t.nodes.new("ShaderNodeMix"), t.nodes.new("ShaderNodeBump")
        mul.data_type, mul.blend_type, mul.inputs[0].default_value = "RGBA", "MULTIPLY", 1
        L.new(n.outputs[0], r.inputs[0]), L.new(col, mul.inputs[6]), L.new(r.outputs[0], mul.inputs[7]), L.new(mul.outputs[2], b.inputs["Base Color"])
        bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = .6, .002
        L.new(n.outputs[0], bump.inputs["Height"]), L.new(bump.outputs[0], b.inputs["Normal"])
        b.inputs["Roughness"].default_value, b.inputs["Specular IOR Level"].default_value = .6, .03


def _folds(ob):
    """The pictures of MakeHuman have seams and pockets but hardly a fold, and a smooth shirt looks like plastic. Long soft creases, fixed to the cloth."""
    for m in ob.data.materials:
        t, L = m.node_tree, m.node_tree.links
        b = next(n for n in t.nodes if n.type == "BSDF_PRINCIPLED")
        co, size, n, bump = (t.nodes.new("ShaderNode" + k) for k in ("TexCoord", "Mapping", "TexNoise", "Bump"))
        size.inputs["Scale"].default_value = [k * d / z / 10 for k, d, z in zip((26, 26, 13), ob.dimensions, ob.scale)]      # so many creases in a metre. Generated runs from 0 to 1 over the thing, and MakeHuman builds in tenths of a metre
        n.inputs["Scale"].default_value, n.inputs["Detail"].default_value, n.inputs["Roughness"].default_value, n.inputs["Distortion"].default_value = 1, 2, .5, .6
        bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = .4, .05
        was = b.inputs["Normal"].links
        if was:
            L.new(was[0].from_socket, bump.inputs["Normal"])
        L.new(co.outputs["Generated"], size.inputs[0]), L.new(size.outputs[0], n.inputs["Vector"]), L.new(n.outputs[0], bump.inputs["Height"]), L.new(bump.outputs[0], b.inputs["Normal"])


def _calm(body, much):
    """The pictures of dark skin are redder than skin is, and film light makes them redder still."""
    for m in body.data.materials:
        for n in [n for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image and "normal" not in n.image.name.lower()] if m and m.node_tree else ():
            to = [(l.to_node, l.to_socket) for l in n.outputs["Color"].links]
            h = m.node_tree.nodes.new("ShaderNodeHueSaturation")
            h.inputs["Hue"].default_value, h.inputs["Saturation"].default_value, h.inputs["Value"].default_value = .5 + .012 * (1 - much) / .25, much, 1.06
            m.node_tree.links.new(n.outputs["Color"], h.inputs["Color"])
            for _, s in to:
                m.node_tree.links.new(h.outputs[0], s)


def _points(ob, key=None):
    src = ob.data.shape_keys.key_blocks[key].data if key else ob.data.shape_keys.reference_key.data if ob.data.shape_keys else ob.data.vertices
    a = np.empty(3 * len(src), np.float32)
    src.foreach_get("co", a)
    return a.reshape(-1, 3).astype(float)


def _faces(ob):
    """The movements of the kit from those of ARKit, and nothing else stays."""
    sk = ob.data.shape_keys
    if not sk:
        return
    have = {k.name for k in sk.key_blocks}
    base = _points(ob)
    move = lambda n: _points(ob, n) - base if n in have else np.zeros_like(base)
    left = C.smooth(base[:, 0], -.012, .012)[:, None]   # MakeHuman is in metres here
    new = {}
    for k, parts in FACE.items():
        for s, word, half in ((".L", "Left", left), (".R", "Right", 1 - left)):
            new[k + s] = sum(move(p[0][:-1] + word if p[0].endswith("S") else p[0]) * p[1] * (half if len(p) > 2 else 1) for p in parts)
    for k, parts in MOUTH.items():
        new[k] = sum(move(n) * much for n, much in parts)
    ob.shape_key_clear()
    ob.shape_key_add(name="Basis", from_mix=False)
    for k, d in new.items():
        if np.abs(d).max() > 1e-5 or ob.name.endswith(".body"):
            q = ob.shape_key_add(name=k, from_mix=False)
            q.data.foreach_set("co", (base + d).astype(np.float32).ravel())
            q.slider_min, q.slider_max, q.value = -.5, 1.5, 0
    if len(ob.data.shape_keys.key_blocks) == 1:
        ob.shape_key_clear()


def _follow(ob, body):
    """Teeth, tongue, brows, lashes make the face of the skin."""
    sk = ob.data.shape_keys
    for k in sk.key_blocks[1:] if sk else ():
        C._drive(k, "value", "v", v=(body.data.shape_keys, 'key_blocks["%s"].value' % k.name))


def _hidden(ob):
    """The points that the masks of MPFB hide: helpers, and the skin under the clothes."""
    hide = np.zeros(len(ob.data.vertices), bool)
    for m in [m for m in ob.modifiers if m.type == "MASK"]:
        g = ob.vertex_groups.get(m.vertex_group)
        if g:
            w = np.array([next((e.weight for e in v.groups if e.group == g.index), 0) > m.threshold for v in ob.data.vertices])
            hide |= w if m.invert_vertex_group else ~w
        ob.modifiers.remove(m)
    return hide


def _drop(ob, dead):
    """Takes points away, also from the shape keys."""
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.verts[i] for i in np.nonzero(dead)[0]], context="VERTS")
    bm.to_mesh(ob.data)
    bm.free()


def _bones(rig, eyes, T, H):
    """The skeleton of the kit in this body, with the joints where MPFB has them."""
    b = {x.name: (_v(rig.matrix_world @ x.head_local), _v(rig.matrix_world @ x.tail_local)) for x in rig.data.bones}
    at, end = (lambda n: b[n][0]), (lambda n: b[n][1])
    mid = lambda p: p * _v(0, 1, 1)
    B, fwd = C.Bones(T), (0, -1, 0)
    B.add("root", (0, 0, 0), (0, .16 * T, 0), (0, 0, 1), deform=False)
    line = [mid(at(n)) for n in ("pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "head")]
    B.add("hips", line[0], line[1], fwd, "root")
    B.add("spine", line[1], line[2], fwd, "hips")
    B.add("chest", line[2], line[4], fwd, "spine")
    B.add("neck", line[4], line[5], fwd, "chest")
    B.add("head", line[5], _v(0, line[5][1], T), fwd, "neck")
    B.add("shoulder", at("clavicle_l"), at("upperarm_l"), fwd, "chest", both=True)
    sh, el, wr = at("upperarm_l"), at("lowerarm_l"), at("hand_l")
    B.add("upper_arm", sh, el, fwd, "shoulder", both=True, connect=True)
    B.add("forearm", el, wr, fwd, "upper_arm", both=True, connect=True)
    d = _unit(at("middle_01_l") - wr)
    across = _unit(at("pinky_01_l") - at("index_01_l"))
    palm = _unit(np.cross(across, d))
    palm = palm if palm @ _v(-1, 0, -1) > 0 else -palm
    long = np.linalg.norm(end("middle_03_l") - wr)
    hand = wr + d * .42 * long
    B.add("hand", wr, hand, palm, "forearm", both=True)
    hip, kn, an, ba = at("thigh_l"), at("calf_l"), at("foot_l"), at("ball_l")
    B.add("thigh", hip, kn, (0, 1, 0), "hips", both=True)
    B.add("shin", kn, an, (0, 1, 0), "thigh", both=True, connect=True)
    B.add("foot", an, ba, (0, 0, 1), "shin", both=True)
    B.add("toe", ba, ba * _v(1, 1, .8) + _v(0, -.035 * T, 0), (0, 0, 1), "foot", both=True, connect=True)
    k = .05 * T
    B.add("ik_hand", wr, wr + _v(0, k, 0), (0, 0, 1), "root", False, both=True)
    B.add("mch_hand", wr, hand, palm, "ik_hand", False, both=True)
    out = el - .5 * (sh + wr)
    out = out if np.linalg.norm(out) > .012 * T else _v(0, 1, 0)
    p = el + _unit(out) * .24 * T
    B.add("ik_elbow", p, p + _v(0, .6 * k, 0), (0, 0, 1), "root", False, both=True)
    B.add("ik_foot", an, an + _v(0, k, 0), (0, 0, 1), "root", False, both=True)
    B.add("mch_foot", an, ba, (0, 0, 1), "ik_foot", False, both=True)
    out = (kn - .5 * (hip + an)) * _v(.3, 1, 1)
    out = out if out[1] < -.004 * T else _v(0, -1, 0)
    p = kn + _unit(out) * .28 * T
    B.add("ik_knee", p, p + _v(0, .6 * k, 0), (0, 0, 1), "root", False, both=True)
    c = wr + d * .52 * long - palm * .16 * long
    B.add("ctl_fingers", c, c + d * .28 * long, palm, "hand", False, both=True)
    names, fingers = {}, []
    for i, f in enumerate(("index", "middle", "ring", "pinky", "thumb")):
        for j in (1, 2, 3):
            n = "thumb_%d" % j if f == "thumb" else "f_%d_%d" % (i + 1, j)
            a, e = b["%s_%02d_l" % (f, j)]
            q = _unit(e - a)
            up = _unit(palm * .65 + across * .75) if f == "thumb" else palm
            B.add(n, a, e, _unit(up - q * (up @ q)), "hand" if j == 1 else n[:-1] + str(j - 1), both=True)
            much = (.30, .45, .70)[j - 1] if f == "thumb" else (1.10, 1.30, .80)[j - 1]
            fingers += [(n + s, "ctl_fingers" + s, much, 0) for s in (".L", ".R")]
            names["%s_%02d" % (f, j)] = n
    names.update(pelvis="hips", spine_01="spine", spine_02="chest", spine_03="chest", neck_01="neck", head="head", Root="hips", clavicle="shoulder", upperarm="upper_arm", lowerarm="forearm", hand="hand", thigh="thigh", calf="shin", foot="foot", ball="toe")
    C.add_gaze(B, eyes, H, "head")
    B.roles = dict(root="root", hips="hips", spine="spine", chest="chest", neck="neck", head="head", eyes="ctl_eyes")
    for s in (".L", ".R"):
        B.roles.update({"shoulder" + s: "shoulder" + s, "hand" + s: "ik_hand" + s, "elbow" + s: "ik_elbow" + s, "foot" + s: "ik_foot" + s, "knee" + s: "ik_knee" + s, "toe" + s: "toe" + s, "fingers" + s: "ctl_fingers" + s})
    return B, fingers, names, palm


def _weights(ob, names, eye=None):
    """Names of the kit for the groups of MPFB. Two that become one are added up."""
    n, by = len(ob.data.vertices), {}
    for g in ob.vertex_groups:
        core, side = (g.name[:-2], "." + g.name[-1].upper()) if g.name[-2:] in ("_l", "_r") else (g.name, "")
        if core in names:
            by[g.index] = names[core] + side
    W = {k: np.zeros(n) for k in by.values()}
    for v in ob.data.vertices:
        for e in v.groups:
            if e.group in by:
                W[by[e.group]][v.index] += e.weight
    if eye is not None:
        W = {"eye.L": (eye >= 0).astype(float), "eye.R": (eye < 0).astype(float)}
    ob.vertex_groups.clear()
    if not W:
        W = {"head": np.ones(n)}
    A = np.stack(list(W.values()), 1)
    lost = A.sum(1) < 1e-4
    A = A / np.maximum(A.sum(1, keepdims=True), 1e-9)
    C.put_weights(ob, A, list(W))
    if lost.any():
        (ob.vertex_groups.get("head") or ob.vertex_groups.new(name="head")).add(np.nonzero(lost)[0].tolist(), 1, "REPLACE")


def _ball(P):
    """Middle and radius of the ball that fits these points best."""
    A = np.c_[2 * P, np.ones(len(P))]
    x = np.linalg.lstsq(A, (P ** 2).sum(1), rcond=None)[0]
    return x[:3], math.sqrt(max(x[3] + x[:3] @ x[:3], 1e-12))


@C._build
def person(name="Person", seed=None, coll=None, age=30, gender="female", origin="mixed", height=None, weight=.5, muscle=.5, proportions=.7, character=1.0, skin=None, eyes=None, hair="short", hair_color=None,
           beard=None, clothes="tee", color=None, shoes="sneakers"):
    """A realistic person, clothed, about 8 seconds. What is left out follows from name and age.

    age 4 to 90 · gender female male or 0..1 · origin african asian european mixed, or a dict of them · height in metres (left out: what fits) · weight muscle proportions 0..1 · character 0..2: how far the face goes from the average
    hair none bob fringe long side ponytail afro short crop sweep slick · hair_color as in character.person · beard none beard full mustache · clothes shirt stripes jacket tee suit overalls blouse · color: of the tee
    shoes none loafers flats boots sneakers trainers heels · eyes brown hazel green blue grey ice sea deep · skin: a folder of MakeHuman, if the one for age and origin does not fit"""
    lack = ready()
    if lack:
        raise RuntimeError(lack)
    suit, cut, whisk, shoe = _pick("clothes", clothes, CLOTHES), _pick("hair", hair, HAIR), _pick("beard", beard, BEARD), _pick("shoes", shoes, SHOES)
    if isinstance(origin, str):
        origin = dict(zip(("african", "asian", "european"), _pick("origin", origin, ORIGIN)))
    male = dict(female=0.0, male=1.0).get(gender, gender)
    if not isinstance(male, (int, float)) or not 4 <= age <= 90:
        raise ValueError("gender: female, male or 0..1. age: 4 to 90")
    seed = C._seed(name, seed)
    rng = np.random.default_rng(seed)
    total = sum(origin.values())
    o = {k: origin.get(k, 0) / total for k in ("african", "asian", "european")}
    most = max(o, key=o.get)
    if hair_color is None:
        hair_color = "white" if age > 72 else "grey" if age > 58 else str(rng.choice(["black", "dark"] if most != "european" else ["dark", "brown", "chestnut", "blond"]))
    if eyes is None:
        eyes = "brown" if most != "european" else str(rng.choice(["brown", "hazel", "green", "blue", "grey"]))
    iris, hair_c = _pick("eyes", eyes, EYES), rgb(hair_color, HAIRS)
    K = C._Kit(name, coll)
    Hu, Ta, Fa = _service("humanservice", "HumanService"), _service("targetservice", "TargetService"), _service("faceservice", "FaceService")
    data, own = (_service("locationservice", "LocationService").get_user_data(), _service("locationservice", "LocationService").get_mpfb_data("targets"))
    seen = set(bpy.data.objects)

    def file(kind, folder, end):
        return next(os.path.join(r, x) for r, _, fs in os.walk(os.path.join(data, kind, folder)) for x in sorted(fs) if x.endswith(end))
    act, sel = bpy.context.view_layer.objects.active, list(bpy.context.selected_objects)
    # ---- the body: age, build, and a face of its own
    macro = Ta.get_default_macro_info_dict()
    macro.update(gender=float(male), age=float(np.interp(age, (1, 10, 25, 90), (0, .1875, .5, 1))), muscle=float(muscle), weight=float(weight), height=.5, proportions=float(proportions),
                 race=dict(african=o["african"], asian=o["asian"], caucasian=o["european"]))
    body = Hu.create_human(macro_detail_dict=macro)
    body.name = name + ".body"
    for t, much in TRAITS:
        x = float(np.clip(rng.normal(0, .55), -1, 1)) * much * character * (.5 if age < 12 else 1)
        for s in ("l", "r") if "*" in t else ("",):
            for way in (("decr", "incr")[x > 0],):
                f = os.path.join(own, t.replace("*", s) + "-%s.target.gz" % way)
                if os.path.isfile(f):
                    Ta.load_target(body, f, weight=abs(x), name="face " + os.path.basename(f))
    bpy.context.view_layer.update()
    old = Hu.add_builtin_rig(body, "game_engine")
    years = "young" if age < 40 else "middleage" if age < 62 else "old"
    folk = {"african": "african", "asian": "asian", "european": "caucasian"}[most]
    Hu.set_character_skin(file("skins", skin or "%s_%s_%s" % (years, folk, "male" if male > .5 and age > 15 else "female"), ".mhmat"), body, skin_type="ENHANCED_SSS")
    _calm(body, 1 - .22 * o["african"] - .12)
    things = {}

    def add(word, kind, folder, sort):
        ob = Hu.add_mhclo_asset(file(kind, folder, ".mhclo"), body, asset_type=sort, subdiv_levels=1)
        ob.name = "%s.%s" % (name, word)
        for m in ob.data.materials:
            m.name = "%s %s" % (name, word)
        things[word] = ob
        return ob
    add("eyes", "eyes", "high-poly", "Eyes"), add("teeth", "teeth", "teeth_base", "Teeth"), add("tongue", "tongue", "tongue01", "Tongue")
    add("brows", "eyebrows", "eyebrow0%02d" % (int(rng.choice((2, 3, 4, 5, 10))) if male < .5 else int(rng.choice((1, 9, 12)))), "Eyebrows"), add("lashes", "eyelashes", "eyelashes0%d" % (2 if male < .5 else 1), "Eyelashes")
    _folds(add("clothes", "clothes", suit, "Clothes"))
    if shoe:
        add("shoes", "clothes", shoe, "Clothes")
    if cut:
        _tint(add("hair", "hair", cut, "Hair"), hair_c)
        _strands(things["hair"])
    _tint(things["brows"], np.clip(hair_c * (.8 if age < 58 else .6), 0, 1))
    if color and clothes == "tee":
        _tint(things["clothes"], rgb(color), .18)
    img = next((n for m in things["eyes"].data.materials for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image), None)
    if img:
        img.image = bpy.data.images.load(os.path.join(data, "eyes", "materials", iris + "_eye.png"), check_existing=True)
    # ---- the beard lies on the average head: the nodes of MPFB carry it over to this one
    strands = None
    if whisk:
        body.add_rest_position_attribute = True
        with bpy.data.libraries.load(os.path.join(data, "hair", "haireditor", "hair.blend")) as (a, to):
            to.objects = list(whisk)
        strands = []
        for h in to.objects:
            bpy.context.scene.collection.objects.link(h)
            h.data.surface, h.data.surface_uv_map, h.parent = body, body.data.uv_layers[0].name, body
            bpy.context.view_layer.update()
            cu = h.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
            P = np.empty(3 * len(cu.points), np.float32)
            cu.position_data.foreach_get("vector", P)
            P, first = P.reshape(-1, 3), [c.first_point_index for c in cu.curves] + [len(cu.points)]
            strands += [C._resample(P[None, a:b].astype(float), 7) for a, b in zip(first, first[1:]) if b - a > 1]
        strands = np.concatenate(strands)
        if beard == "mustache":
            strands = strands[:, :1] + .6 * (strands - strands[:, :1])           # as it comes it is a walrus
        far = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())   # a few lose the skin on the way
        strands = strands[[far.find_nearest(s[0])[3] < .006 and np.linalg.norm(np.diff(s, axis=0), axis=1).max() < .02 for s in strands]]
        for h in to.objects:
            was = h.data
            bpy.data.objects.remove(h)
            bpy.data.hair_curves.remove(was)
    # ---- the form becomes the basis, then the face gets its movements
    Ta.bake_targets(body)
    Fa.load_targets(body, load_microsoft_visemes=False, load_meta_visemes=True, load_arkit_faceunits=True)
    Fa.interpolate_targets(body)
    skinned = [body] + [things[k] for k in ("teeth", "tongue", "brows", "lashes")]
    for x in skinned:
        _faces(x)
    dead = _hidden(body)
    everyone = [body, *things.values()]
    V = _points(body)
    lo, hi = V[~dead][:, 2].min(), V[~dead][:, 2].max()
    if shoe:
        lo = min(lo, float(_points(things["shoes"])[:, 2].min()))
    k = (height / (hi - lo)) if height else 1.0
    M = Matrix.Scale(k, 4) @ Matrix.Translation((0, 0, -lo))
    for x in everyone:   # stands on z = 0, with the height one asked for
        x.parent = None
        x.matrix_world = Matrix()
        x.data.transform(M, shape_keys=True)
        for m in [m for m in x.modifiers if m.type == "ARMATURE"]:
            x.modifiers.remove(m)
    old.matrix_world = M @ old.matrix_world
    T = float((hi - lo) * k)
    E = _points(things["eyes"])
    eyeballs = []
    for side in (1, -1):
        c, r = _ball(E[E[:, 0] * side > 0])
        eyeballs.append(SimpleNamespace(c=c, r=r, f=_v(0, -1, 0), side=side))
    bpy.context.view_layer.update()
    neck = (old.matrix_world @ old.data.bones["head"].head_local).z
    H = (T - neck) * 1.02
    B, fingers, names, palm = _bones(old, eyeballs, T, H)
    bpy.data.objects.remove(old)
    arm = C.make_rig(name, B, K.coll, [("upper_arm", "forearm", "hand", "ik_hand", "ik_elbow"), ("thigh", "shin", "foot", "ik_foot", "ik_knee")], fingers, [(".L", 1), (".R", -1)])
    arm["astrid_head"], arm["astrid_head_z"], arm["pupil"], arm["catchlight"] = float(H), float((T + neck) / 2), .4, 1.0
    for w, x in [("body", body), *things.items()]:
        for c in list(x.users_collection):
            c.objects.unlink(x)
        K.coll.objects.link(x)
        x["astrid_kit"] = True
        _weights(x, names, E[:, 0] if w == "eyes" else None)
        C._attach(x, arm)
    _drop(body, dead)   # before the beard: a hair that lies on a hidden helper face would fly beside the head
    if strands is not None:
        S = np.stack([(np.c_[strands[:, i], np.ones(len(strands))] @ np.array(M).T)[:, :3] for i in range(strands.shape[1])], 1)
        uv = body.data.uv_layers[0]
        poly = [list(p.vertices) for p in body.data.polygons]
        tree = BVHTree.FromPolygons(_points(body).tolist(), poly)
        co, where = _points(body), np.zeros((len(S), 2))
        for i, p in enumerate(S[:, 0]):
            f = tree.find_nearest(p)[2]
            li = body.data.polygons[f].loop_indices
            w = 1 / (np.linalg.norm(co[poly[f]] - p, axis=1) + 1e-6) ** 2
            where[i] = (np.array([uv.uv[j].vector for j in li]) * w[:, None]).sum(0) / w.sum()
        tone = np.clip(hair_c * (.85 + .3 * rng.random((len(S), 1))), 0, 1)
        bd = C.hair_object(name + ".beard", S, .00045 * T, tone, C.hair_material(name + " beard", hair_color), K.coll, body, where)
        bd.data.surface_uv_map, bd.parent = uv.name, arm
    for x in skinned[1:]:
        _follow(x, body)
    body.modifiers.new("Smooth", "SUBSURF").render_levels = 1
    arm["astrid_faces"], arm["astrid_height"] = body.name, T
    arm["astrid_palm.L"], arm["astrid_palm.R"] = palm.tolist(), (palm * _v(-1, 1, 1)).tolist()
    C._lids_follow(body, arm)
    C._attach_all(K, arm)
    C.control_shapes(arm, T)
    arm["astrid_design"] = json.dumps(dict(kind="real", age=age, gender=gender, hair=hair, clothes=clothes, seed=seed))
    for x in [x for x in bpy.data.objects if x not in seen and x.name not in K.coll.objects and not x.name.startswith("astrid_shape_")]:   # what MPFB leaves lying about
        bpy.data.objects.remove(x)
    for x in sel:
        x.select_set(True)
    bpy.context.view_layer.objects.active = act
    bpy.context.view_layer.update()
    return arm
