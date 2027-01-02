"""A film from film.json: builds each shot into its own .blend, renders its frames, makes the cards and all the sound.

kit/cut calls this file. A shot script, shots/030.py in the film folder, has one function that gets a Shot:

    def make(s):
        pip, star = s.cast['pip'], s.cast['star']     # armature or main object, already standing where film.json says
        s.key(star, 'location', (0, (0, 0, 3)), (1.2, (0, -1, .5), 'into'))       # times in seconds, how it gets there
        s.cue('thud', 1.2, star, size=.4)             # a sound at the place of the star, 1.2 s into the shot

cast/NAME.py and sets/NAME.py have a function make() too, that builds the thing at the origin and returns its main object.
look.py, if there is one, runs its make(s) last in every shot: light of the whole film, grading, haze.
The first part needs neither bpy nor numpy, so that cut can use it."""
import ast, glob, hashlib, json, math, os, re, subprocess, sys, time

try: import bpy
except ImportError: bpy = None
try: import numpy as np
except ImportError: np = None
KIT = os.path.dirname(os.path.realpath(__file__))
if KIT not in sys.path: sys.path.insert(0, KIT)


# ---------------------------------------------------------------- the plan, shared by all

CUT_ONLY = {'see', 'why', 'join', 'trim', 'sound', 'text', 'bed', 'bed_db', 'lead', 'tail', 'crop'}      # changing these renders nothing again
STAGES = {'animatic': dict(engine='BLENDER_WORKBENCH', width=640, step=2), 'anim': dict(engine='BLENDER_EEVEE', width=960, samples=12, step=1), 'final': {}}

class Wrong(Exception): """Something in the film folder does not fit. The text says what."""
class Others(Exception): """Another Blender waits for its turn. cut starts this shot again behind it."""

SIZES = {'distance': (9, 28), 'wide': (3.4, 32), 'full': (1.35, 40), 'medium': (0, 50), 'close': (0, 70), 'detail': (0, 85)}      # height of the picture in heights of the figure, lens
KNOWN = dict(film='title logline look fps size key cast sets music shots font final end poster grain subtitles speak motif paper keys crf voice_space',
    shot='id set seconds size see why light cast camera join trim sound lines bed bed_db lead tail text card crop ground bare frames mood page from', cast='at turn to face is act mood scale from_t to_t how',
    camera='on around above lens place to push follow at look span fstop focus up size t how')

def typos(film):
    """Words in film.json that look like a mistake in writing. Own words are allowed, a look.py may read them."""
    import difflib
    out = []
    def see(what, where, d):
        known = KNOWN[what].split()
        for k in d if isinstance(d, dict) else ():
            if k not in known and (m := difflib.get_close_matches(k, known, 1, .7)): out.append(f'{where}: nobody reads "{k}". Is "{m[0]}" meant?')
    see('film', 'film.json', film)
    for s in film['shots']: see('shot', f'Shot {s["id"]}', s); see('camera', f'The camera of {s["id"]}', s.get('camera')); [see('cast', f'{n} in {s["id"]}', c) for n, c in s['cast'].items()]
    return out

def proper(film, s):
    """What would only fail after a minute in Blender is said at once."""
    id = f'Shot {s["id"]}'; names = list(s['cast']); point = lambda p: isinstance(p, (list, tuple)) and len(p) == 3 and all(isinstance(v, (int, float)) for v in p)
    if s.get('size', 'full') not in SIZES: raise Wrong(f'{id}: "size" is one of {", ".join(SIZES)}, not "{s["size"]}"')
    for n, c in s['cast'].items():
        for k in ('at', 'to'):
            if k in c and not point(c[k]): raise Wrong(f'{id}: "{k}" of {n} has to be three numbers, [x, y, z], in metres')
        if isinstance(c.get('face'), str) and c['face'] not in names: raise Wrong(f'{id}: {n} shall face "{c["face"]}", who is not in this shot. There are: {", ".join(names)}')
    if not re.fullmatch(r'(cut|dissolve|black|white)( \d+)?', str(s.get('join', 'cut'))): raise Wrong(f'{id}: "join" is cut, dissolve, black or white, with a number of frames after it: "dissolve 12"')
    cam = s.get('camera') or {}
    if not isinstance(cam, dict): raise Wrong(f'{id}: "camera" has to look like this: {{"around": 25, "lens": 50}}')
    to = cam.get('to') or []
    for v in [cam, *(to if isinstance(to, list) else [to])]:
        on = v.get('on') or []; look = v.get('look'); who = ([on] if isinstance(on, str) else list(on)) + [x.partition(':')[0] for x in (look, v.get('focus')) if isinstance(x, str)]
        for n in who:
            if n not in names: raise Wrong(f'{id}: the camera wants "{n}", who is not in this shot. There are: {", ".join(names) or "nobody"}')
        if v.get('size', 'full') not in SIZES: raise Wrong(f'{id}: "size" of the camera is one of {", ".join(SIZES)}')
        for k in ('at', 'look'):
            if k in v and not isinstance(v[k], str) and not point(v[k]): raise Wrong(f'{id}: "{k}" of the camera has to be three numbers')

def load(d):
    """film.json with everything filled in that may be left out."""
    try: film = json.load(open(f'{d}/film.json'))
    except FileNotFoundError: raise Wrong(f'There is no film.json in {d}. Begin with: cut new {d} "Title"')
    except ValueError as e: raise Wrong(f'film.json cannot be read: {e}')
    for k, v in dict(title='Untitled', fps=24, size=[1920, 1080], cast={}, sets={}, music=[], shots=[], font='Schibsted Grotesk', final={}).items(): film.setdefault(k, v)
    if film['fps'] != int(film['fps']) or not 1 <= film['fps'] <= 120: raise Wrong('"fps" is a whole number: 24, or 25 and 30 for television and telephones, 12 for paper')
    film['fps'] = int(film['fps'])
    if any(v % 2 for v in film['size']): raise Wrong('Both numbers of "size" have to be even, or H.264 refuses them')
    seen = set()
    for s in film['shots']:
        s['id'] = str(s.get('id', ''))
        if not re.fullmatch(r'[\w-]+', s['id']) or s['id'] in seen: raise Wrong(f'Every shot needs its own "id" of letters and digits, such as "030". Not good: "{s["id"]}"')
        if not isinstance(s.get('seconds'), (int, float)) or s['seconds'] <= 0: raise Wrong(f'Shot {s["id"]} needs "seconds", a number')
        seen.add(s['id']); s['frames'] = max(2, round(s['seconds'] * film['fps']))
        if s.get('page') and not (str(s['page']).endswith('.html') and os.path.isfile(f'{d}/{s["page"]}')): raise Wrong(f'Shot {s["id"]}: there is no page {d}/{s["page"]}')
        if s.get('set') and s['set'] not in film['sets']: raise Wrong(f'Shot {s["id"]} is in the set "{s["set"]}", which is not in "sets"')
        if isinstance(s.get('cast'), list): s['cast'] = {n: {} for n in s['cast']}
        for n, c in s.setdefault('cast', {}).items():
            if (w := c.get('is', n)) not in film['cast']: raise Wrong(f'Shot {s["id"]} has "{w}", which is not in "cast"')
        proper(film, s)
    return film

def shot_of(film, id):
    return next((s for s in film['shots'] if s['id'] == str(id)), None) or (_ for _ in ()).throw(Wrong(f'There is no shot {id}. There are: {", ".join(s["id"] for s in film["shots"])}'))

def timeline(film):
    """When every shot begins in the film, in frames. A dissolve lays two shots over each other, so the film gets shorter by it."""
    out = []; at = 0
    for s in film['shots']:
        kind, _, n = str(s.get('join', 'cut')).partition(' '); n = int(n or {'dissolve': 12, 'black': 24, 'white': 16}.get(kind, 0)); head, tail = s.get('trim', [0, 0])
        long = s['frames'] - head - tail
        if long < 2 or (kind == 'dissolve' and out and n >= min(long, out[-1]['frames'])): raise Wrong(f'Shot {s["id"]} is too short for its trim or its dissolve')
        if kind == 'dissolve' and out: at -= n
        out.append(dict(id=s['id'], at=at, frames=long, head=head, kind=kind, n=n, over=n if kind == 'dissolve' and out else 0)); at += long
    return out, at

def when(film, t):
    """'030@1.5' is 1.5 s into shot 030 as it is seen, '030' its beginning, 'end' the end, a number seconds of the film. Answer in seconds."""
    if isinstance(t, (int, float)): return float(t)
    line, total = timeline(film)
    if t == 'end': return total / film['fps']
    id, _, more = str(t).partition('@'); l = next((l for l in line if l['id'] == id), None)
    if not l: raise Wrong(f'"{t}" means no time in this film. Such as: 12.5, "030", "030@1.5" or "end"')
    return l['at'] / film['fps'] + float(more or 0)

def file_of(d, film, what, name):
    """The .py or .blend a character, thing or set comes from. None when nobody has made it yet."""
    f = film[what][name].get('file'); l = [f'{d}/{f}'] if f else [f'{d}/{what}/{name}{e}' for e in ('.py', '.blend')]
    return next((p for p in l if os.path.exists(p)), None)

def meaning(f, deaf=False):
    """What a file is made of. In a script a comment or an empty line more renders nothing again, and with deaf=True neither does another sound, s.cue(...)."""
    b = open(f, 'rb').read()
    if not f.endswith('.py'): return b
    try: tree = ast.parse(b)
    except (SyntaxError, ValueError): return b
    l = b.split(b'\n')
    for n in sorted((n for n in ast.walk(tree) if deaf and isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and getattr(n.value.func, 'attr', '') == 'cue'), key=lambda n: (-n.lineno, -n.col_offset)):
        a, z = n.lineno - 1, n.end_lineno - 1; l[a:z + 1] = [l[a][:n.col_offset] + l[z][n.end_col_offset:]]
    l = [re.sub(rb'\s*;[\s;]*', b';', re.sub(rb'^(\s*)[;\s]*', rb'\1', x.rstrip(b' \t\r;'))) for x in l]; return b'\n'.join(x for x in l if x.strip() and not x.lstrip().startswith(b'#'))

def digest(*parts):
    """A short name for what is in all of this. "@FILE" stands for the file, "~FILE" for a script without its sounds."""
    h = hashlib.sha1()
    for p in parts: h.update(meaning(p[1:], p[0] == '~') if isinstance(p, str) and p[:1] in ('@', '~') else json.dumps(p, sort_keys=True).encode()); h.update(b'|')
    return h.hexdigest()[:12]

def thing_key(d, film, what, name):
    f = file_of(d, film, what, name); return digest(film[what][name], *(['@' + f] if f else []), *(['@' + g for g in sorted(glob.glob(f'{d}/{what}/*.py')) if os.path.basename(g).startswith('_')]))

def beside(f):
    """A page and everything it names that lies in its folder: pictures, models, scripts, and what these name."""
    home = os.path.dirname(f); all = {os.path.join(a, n): n for a, _, l in os.walk(home) for n in l} if os.path.basename(home) == 'pages' else {p: os.path.basename(p) for p in glob.glob(f'{glob.escape(home)}/*.*')}; out = [f]
    for p in out:
        if p.endswith(('.html', '.js', '.mjs', '.css', '.svg', '.json')): t = open(p, errors='replace').read(); out += [q for q, n in sorted(all.items()) if q not in out and n in t]
    return out
def page_key(d, film, s): return digest({k: v for k, v in s.items() if k not in CUT_ONLY}, film['fps'], film['size'], *[[os.path.basename(p), os.path.getsize(p), os.path.getmtime(p)] if os.path.getsize(p) > 2e6 else '@' + p for p in beside(f'{d}/{s["page"]}')])

def shot_key(d, film, s):
    """Changes when something changes that this shot is made of."""
    if s.get('page'): return page_key(d, film, s)
    names = {c.get('is', n) for n, c in s['cast'].items()}; parts = [{k: v for k, v in s.items() if k not in CUT_ONLY}, film['fps'], film['size'], sorted(names)]
    parts += [thing_key(d, film, 'cast', n) for n in sorted(names)] + ([thing_key(d, film, 'sets', s['set'])] if s.get('set') else [])
    if s.get('lines'): parts += [film.get('speak'), *sorted('@' + f for f in glob.glob(f'{d}/sound/lines/{s["id"]}-*'))]        # the mouth follows the voice
    return digest(*parts, *[k + f for k, f in (('@', f'{d}/look.py'), ('~', f'{d}/shots/{s["id"]}.py')) if os.path.exists(f)])
def cue_key(d, id): f = f'{d}/shots/{id}.py'; return digest('@' + f) if os.path.exists(f) else ''
def deaf(d, film, s):
    """The pictures are right, but the script has other sounds than those that were noted when it was built."""
    b = read(f'{d}/blend/{s["id"]}.json'); return bool(b) and b.get('key') == shot_key(d, film, s) and b.get('cues') != cue_key(d, s['id']) and not by_hand(d, s['id'])

def read(f, other=None):
    try: return json.load(open(f))
    except (OSError, ValueError): return other
def write(f, x):
    os.makedirs(os.path.dirname(f), exist_ok=True); json.dump(x, open(f + '.new', 'w')); os.replace(f + '.new', f)

def by_hand(d, id):
    """True when somebody saved the .blend of a shot after the script had made it: then the file counts, not the script."""
    b = read(f'{d}/blend/{id}.json'); f = f'{d}/blend/{id}.blend'
    return os.path.exists(f) and (not b or digest('@' + f) not in (b['file'], b.get('next')))
def source_key(d, film, s): return digest('@' + f'{d}/blend/{s["id"]}.blend') if by_hand(d, s['id']) else shot_key(d, film, s)

def stage_of(film, stage):
    w, h = film['size']; o = {**STAGES[stage], **(film['final'] if stage == 'final' else {})}; o.setdefault('width', w); o['height'] = round(o['width'] * h / w / 2) * 2
    if o.pop('twos', False): o['step'] = 2
    return {'step': 1, **o}
def frames_dir(d, stage, id): return f'{d}/frames/{stage}/{id}'
def wanted(s, o): return list(range(1, s['frames'] + 1, o['step']))
def three(s, o): l = wanted(s, o); a, b = len(l) // 6, len(l) // 3; return sorted({l[a], l[a + b], l[min(len(l) - 1, a + 2 * b)]})
def whole(f):
    """A PNG that was written to its end."""
    try:
        with open(f, 'rb') as p: p.seek(-12, 2); return b'IEND' in p.read()
    except OSError: return False
def have(d, film, stage, s):
    """The good frames of a shot in a stage, and whether they belong to the shot as it is now."""
    q = frames_dir(d, stage, s['id']); m = read(f'{q}/made.json', {}); o = stage_of(film, stage)
    return [n for n in wanted(s, o) if whole(f'{q}/{n:04}.png')], m.get('key') == digest(source_key(d, film, s), o), m


# ---------------------------------------------------------------- building a shot, in Blender

EASE = {'smooth': ('BEZIER', None), 'both': ('SINE', 'EASE_IN_OUT'), 'out': ('CUBIC', 'EASE_OUT'), 'into': ('QUAD', 'EASE_IN'), 'over': ('BACK', 'EASE_OUT'), 'bounce': ('BOUNCE', 'EASE_OUT'), 'linear': ('LINEAR', None), 'hold': ('CONSTANT', None)}

def curves(owner):
    """The F-curves of an object, a material's node tree, shape keys... Since Blender 5 they live in the slot of an action."""
    a = owner.animation_data
    if not a or not a.action: return []
    from bpy_extras import anim_utils
    b = anim_utils.animdata_get_channelbag_for_assigned_slot(a); return b.fcurves if b else []

def everything(col): return list(col.all_objects)
def alone():
    """All of this empties the scene. In the window of the person that would be their work."""
    if not bpy.app.background: raise Wrong('film.py empties the scene, so it does not run in an open Blender window. Use the command: kit/cut make DIR STAGE')

class light_feet:
    """While one only asks where bones are, the skin, clothes and hair of everybody are left out: thirty times faster."""
    def __enter__(s): s.off = [o for o in bpy.context.scene.objects if o.type in ('MESH', 'CURVES', 'CURVE') and not o.hide_viewport and not o.get('astrid_main')]; [setattr(o, 'hide_viewport', True) for o in s.off]
    def __exit__(s, *_): [setattr(o, 'hide_viewport', False) for o in s.off]

def fresh(film):
    alone()
    bpy.ops.wm.read_factory_settings(use_empty=True); s = bpy.context.scene; r = s.render
    r.fps = film['fps']; r.fps_base = 1; r.resolution_x, r.resolution_y = film['size']; r.resolution_percentage = 100; r.engine = 'BLENDER_EEVEE'; r.dither_intensity = 1
    s.view_settings.view_transform = 'AgX'; s.view_settings.look = 'AgX - Medium High Contrast'; s.eevee.taa_render_samples = 32; s.eevee.use_raytracing = True
    s.cycles.samples = 64; s.cycles.use_denoising = True; s.cycles.use_animated_seed = True; r.use_persistent_data = True; s.unit_settings.system = 'METRIC'
    return s
def script(f, name):
    """Runs a file of the film folder and gives back its make()."""
    import runpy
    for p in (os.path.dirname(f), os.path.dirname(os.path.dirname(f))):
        if p not in sys.path: sys.path.insert(0, p)
    m = runpy.run_path(f, run_name=name).get('make')
    if not m: raise Wrong(f'{f} has no function make()')
    return m

def one(col, name):
    """The object that moves everything in a collection: the one marked, the armature, the only one, or a new empty that holds them all."""
    l = everything(col); m = next((o for o in l if o.get('astrid_main')), None) or next((o for o in l if o.type == 'ARMATURE' and o.get('astrid_roles')), None); tops = [o for o in l if o.parent not in l and o.type not in ('CAMERA', 'LIGHT')]
    if m or len(tops) < 2: return m or (tops or [None])[0]
    arm = [o for o in tops if o.type == 'ARMATURE']
    if len(arm) == 1 and all(o == arm[0] or any(k.type == 'ARMATURE' and k.object == arm[0] for k in o.modifiers) for o in tops): return arm[0]
    bpy.context.view_layer.update(); high = max((o.matrix_world @ __import__('mathutils').Vector(c)).z for o in l for c in o.bound_box); e = bpy.data.objects.new(name, None); col.objects.link(e); e['astrid_height'] = max(.02, high); e.empty_display_size = .1
    for o in tops: o.parent = e
    return e

def pack(d, film, what, name):
    """Makes cast/NAME.blend or sets/NAME.blend from its .py, once, so that it is the same in every shot."""
    f = file_of(d, film, what, name)
    if not f or f.endswith('.blend'): return f
    out = f'{d}/made/{what}-{name}.blend'; key = thing_key(d, film, what, name)
    if os.path.exists(out) and read(out[:-6] + '.json', {}).get('key') == key: return out
    s = fresh(film); main = script(f, name)(); col = bpy.data.collections.new(name); top = s.collection
    for o in list(top.objects): col.objects.link(o); top.objects.unlink(o)
    for c in list(top.children): col.children.link(c); top.children.unlink(c)
    top.children.link(col); main = main if isinstance(main, bpy.types.Object) else one(col, name) if what == 'cast' else None
    if main: main['astrid_main'] = 1
    if s.world: s.world.name = f'{name} world'; s.world.use_fake_user = True
    col['astrid_scene'] = json.dumps({k: v for k in s.keys() if isinstance(v := s[k], (str, int, float))})        # picture.py keeps the hour, the air and the strength of the light on the scene
    os.makedirs(f'{d}/made', exist_ok=True); bpy.context.preferences.filepaths.save_version = 0; bpy.ops.file.pack_all(); bpy.ops.wm.save_as_mainfile(filepath=out); write(out[:-6] + '.json', dict(key=key)); return out

def fetch(f, name, link=False, who=False):
    """Brings a character or a set into the shot: the collection of that name, or all that is in the first scene of the file, without its cameras."""
    with bpy.data.libraries.load(f, link=link) as (src, dst):
        n = next((c for c in src.collections if c.lower() == name.lower()), None) or (src.collections[0] if link and src.collections else None); dst.worlds = src.worlds[:1]
        if n: dst.collections = [n]
        elif link: raise Wrong(f'{f} has no collection, so it cannot be linked. Take "link" out of the set in film.json')
        else: dst.scenes = src.scenes[:1]
    if n: col = dst.collections[0]
    else:
        if not dst.scenes: raise Wrong(f'{f} has no scene to take')
        top = dst.scenes[0].collection; col = bpy.data.collections.new(name); [col.objects.link(o) for o in top.objects]; [col.children.link(c) for c in top.children]; bpy.data.scenes.remove(dst.scenes[0])
        [bpy.data.objects.remove(o) for o in everything(col) if o.type == 'CAMERA' or (who and o.type == 'LIGHT' and not o.parent)]        # a lamp that only stood there to look at it
    bpy.context.scene.collection.children.link(col); l = everything(col)
    for o in l:        # taken twice, its parts are called .001: what is remembered by name has to follow
        if (n := o.get('astrid_faces')) and not link: m = next((x for x in l if x.type == 'MESH' and re.sub(r'\.\d{3}$', '', x.name) == re.sub(r'\.\d{3}$', '', n)), None); o['astrid_faces'] = m.name if m else n
    return col, None if link else one(col, name), (dst.worlds or [None])[0]

def paint(name, color, rough=.7, glow=0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name); b = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'); c = [((v / 12.92) if v <= .04045 else ((v + .055) / 1.055) ** 2.4) for v in (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))]
    b.inputs['Base Color'].default_value = m.diffuse_color = (*c, 1); b.inputs['Roughness'].default_value = rough; b.inputs['Emission Color'].default_value = (*c, 1); b.inputs['Emission Strength'].default_value = glow; return m

def stand_in(name, height=1.6, color='#c9a27a'):
    """A figure for the animatic, until the real one is there: it has a height, a front and a head that can be looked at."""
    import bmesh
    from mathutils import Matrix, Vector
    a = bpy.data.objects.new(name, bpy.data.armatures.new(name)); bpy.context.scene.collection.objects.link(a); bpy.context.view_layer.objects.active = a; bpy.ops.object.mode_set(mode='EDIT')
    for n, z, p in (('root', 0, None), ('spine', .35, 'root'), ('head', .68, 'spine')):
        b = a.data.edit_bones.new(n); b.head = (0, 0, z * height); b.tail = (0, 0, (z + .3) * height); b.parent = a.data.edit_bones.get(p) if p else None
    bpy.ops.object.mode_set(mode='OBJECT'); b = bmesh.new(); h = height
    for z, r, sz in ((.36, .17, 1.9), (.82, .16, 1.05)): bmesh.ops.create_uvsphere(b, u_segments=24, v_segments=16, radius=r * h, matrix=Matrix.Translation((0, 0, z * h)) @ Matrix.Diagonal((1, .85, sz, 1)))
    bmesh.ops.create_cone(b, cap_ends=True, segments=16, radius1=.045 * h, radius2=0, depth=.12 * h, matrix=Matrix.Translation((0, -.18 * h, .82 * h)) @ Matrix.Rotation(math.radians(90), 4, 'X'))
    for x in (-.09, .09): bmesh.ops.create_uvsphere(b, u_segments=16, v_segments=8, radius=.09 * h, matrix=Matrix.Translation((x * h, -.03 * h, .045 * h)) @ Matrix.Diagonal((.8, 1.4, .5, 1)))
    for f in b.faces: f.material_index = 0
    n = len(b.faces); [bmesh.ops.create_uvsphere(b, u_segments=12, v_segments=8, radius=.028 * h, matrix=Matrix.Translation((x * h, -.125 * h, .87 * h))) for x in (-.06, .06)]; b.faces.ensure_lookup_table()
    for f in b.faces[n:]: f.material_index = 1
    m = bpy.data.meshes.new(name + ' body'); b.to_mesh(m); b.free(); m.shade_smooth(); m.materials.append(paint(name, color)); m.materials.append(paint('Stand-in eyes', '#14110f')); o = bpy.data.objects.new(m.name, m); bpy.context.scene.collection.objects.link(o); o.parent = a
    for g in ('spine', 'head'): o.vertex_groups.new(name=g)
    for v in m.vertices: o.vertex_groups['head' if v.co.z > .64 * h else 'spine'].add([v.index], 1, 'REPLACE')
    o.modifiers.new('Armature', 'ARMATURE').object = a; a['astrid_roles'] = json.dumps(dict(root='root', spine='spine', head='head')); a['astrid_height'] = height; a['astrid_stand_in'] = 1; a.data.display_type = 'STICK'; a.hide_render = True
    return a

def role(o, r):
    """The bone of a role of a character: role(pip, 'hand.L')."""
    try: return o.pose.bones.get(json.loads(o.get('astrid_roles') or '{}').get(r) or '')
    except (AttributeError, ValueError): return None

class Names(dict):
    """The cast, which says who there is when somebody is missing."""
    def __init__(s, shot): s.shot = shot
    def __missing__(s, n): raise Wrong(f'Shot {s.shot} has nobody called "{n}". There are: {", ".join(s) or "nobody"}. "cast" of the shot in film.json says who is in it')

class Shot:
    """One shot while it is built. Times are seconds from its beginning; s.f(t) is the frame."""
    def __init__(s, d, film, data):
        s.dir, s.film, s.data, s.id, s.fps, s.frames, s.seconds = d, film, data, data['id'], film['fps'], data['frames'], data['frames'] / film['fps']; s.cast = Names(s.id); s.parts = {}; s.set = s.cam = s.aim = None; s.cues = []; s.scene = bpy.context.scene

    def f(s, t): return 1 + round(t * s.fps)

    def key(s, o, path, *keys):
        """Keys as (seconds, value) or (seconds, value, how it gets there). path 'location', 'location.z', 'rotation_euler', '["name"]'. o: object, pose bone, light, node input, shape key."""
        for t, v, *how in keys:
            if how and how[0] not in EASE: raise Wrong(f'Shot {s.id}: "{how[0]}" is no way to get to a key. There are: {" ".join(EASE)}')
        p, _, axis = path.partition('.') if path[-2:] in ('.x', '.y', '.z') else (path, '', ''); n = 'xyz'.index(axis) if axis else -1; marks = []
        if p == 'rotation_euler' and getattr(o, 'rotation_mode', 'XYZ') == 'QUATERNION': o.rotation_mode = 'XYZ'
        for t, v, *how in keys:
            if n >= 0: getattr(o, p)[n] = v
            elif p.startswith('['): o[p[2:-2]] = v
            else: setattr(o, p, v)
            o.keyframe_insert(p, index=n, frame=s.f(t)); marks.append((s.f(t), how[0] if how else 'smooth'))
        full = p if isinstance(o, bpy.types.ID) else o.path_from_id() + (p if p.startswith('[') else '.' + p); hows = {marks[i - 1][0]: marks[i][1] for i in range(1, len(marks))}
        for c in curves(o.id_data):
            if c.data_path != full or (n >= 0 and c.array_index != n): continue
            for k in c.keyframe_points:
                if round(k.co.x) in hows: i, e = EASE[hows[round(k.co.x)]]; k.interpolation = i; k.easing = e or 'AUTO'
        return o

    def cue(s, do, at, where=None, **more):
        """A sound at the time it is loudest. where: a name of the cast, an object or a point, for left and right, near and far."""
        if do not in MAKERS and do not in SAYS and do not in ('giggle', 'laugh', 'mutter') and not more.get('file'): raise Wrong(f'Shot {s.id}: there is no sound "{do}". There are: {" ".join(MAKERS)}, voices {" ".join(SAYS)} giggle laugh mutter, or file="sound/x.wav"')
        if isinstance(where, str): s.cast[where]
        if hasattr(where, 'get') and not isinstance(where, str): where = next((n for n, o in s.cast.items() if o == where), None) or list(where.matrix_world.translation)
        s.cues.append(dict(do=do, at=round(float(at), 4), **({'where': where if isinstance(where, str) else [float(v) for v in where]} if where is not None else {}), **more))

    # where things are

    def place(s, who, part='head'):
        """Where a part of somebody is at the current frame, wherever the bones have carried it. part is a role, or 'top', 'middle', 'foot'."""
        from mathutils import Vector
        o = s.cast[who] if isinstance(who, str) else who; e = o.evaluated_get(bpy.context.evaluated_depsgraph_get()); m = e.matrix_world
        if o.type != 'ARMATURE': return m.translation.copy()
        at = lambda r: m @ e.pose.bones[role(o, r).name].head if role(o, r) else None; h = s.height(o); head, body = at('head'), at('hips') or at('root') or m.translation; base = at('root') or m.translation; foot = Vector((body.x, body.y, base.z))
        if part == 'foot' or (part != 'top' and part != 'middle' and not role(o, part)): return foot + Vector((0, 0, h * {'foot': 0, 'head': .8, 'hips': .45}.get(part, .5)))
        if part == 'top': return head + Vector((0, 0, h - o.data.bones[role(o, 'head').name].head_local.z * abs(m.to_scale().z))) if head else foot + Vector((0, 0, h))
        return (foot + s.place(o, 'top')) / 2 if part == 'middle' else at(part)
    def front(s, o, part='hips'):
        """Where somebody faces, flat on the ground: with the hips, or with 'head'."""
        from mathutils import Vector
        e = o.evaluated_get(bpy.context.evaluated_depsgraph_get()); m = e.matrix_world.to_3x3(); b = role(o, part) or role(o, 'hips') or role(o, 'root') if o.type == 'ARMATURE' else None
        if b: m = m @ e.pose.bones[b.name].matrix.to_3x3() @ o.data.bones[b.name].matrix_local.to_3x3().inverted()
        v = m @ Vector((0, -1, 0)); v.z = 0; return v.normalized() if v.length > .01 else Vector((0, -1, 0))
    def seen(s, o, cam):
        """How much of a face one sees: 1 from the front, 0 from the side, -1 the back of the head."""
        from mathutils import Vector
        b = role(o, 'head') if o.type == 'ARMATURE' else None
        if not b: return 1
        e = o.evaluated_get(bpy.context.evaluated_depsgraph_get()); m = e.matrix_world @ e.pose.bones[b.name].matrix; v = (m.to_3x3() @ o.data.bones[b.name].matrix_local.to_3x3().inverted() @ Vector((0, -1, 0))).normalized(); return round(v.dot((cam.matrix_world.translation - m.translation).normalized()), 2)
    def height(s, o):
        if o.get('astrid_height'): return float(o['astrid_height']) * abs(o.matrix_world.to_scale().z)
        z = [(o.matrix_world @ __import__('mathutils').Vector(c)).z for c in o.bound_box] if o.type != 'EMPTY' else [0, .2]; return max(.02, max(z) - min(z))

    # the camera

    def view(s, spec):
        """Turns {'size': 'close', 'on': 'pip', 'around': 30, 'above': 5, 'lens': 70} into a place, a point to look at and a lens, for the current frame. {'at': [...], 'look': [...] or 'pip:head'} works as well."""
        from mathutils import Vector
        size = spec.get('size', 'full')
        if size not in SIZES: raise Wrong(f'Shot {s.id}: "size" is one of {", ".join(SIZES)}')
        on = spec.get('on') or list(s.cast)[:1]; on = [on] if isinstance(on, str) else on; many, lens = SIZES[size]; lens = spec.get('lens', lens); look = spec.get('look')
        if isinstance(look, str): n, _, part = look.partition(':'); look = s.place(n, part or 'head')
        elif look: look = Vector(look)
        if 'at' in spec: at = Vector(spec['at']); return at, look or (s.place(on[0], 'middle') if on else at + Vector((0, 1, 0))), lens
        if not on: raise Wrong(f'Shot {s.id} has nobody in it, so its camera needs "at" and "look"')
        a, b, c = [], [], []; aspect = s.film['size'][0] / s.film['size'][1]
        for n in on:
            o = s.cast[n]; foot, top, head = s.place(n, 'foot'), s.place(n, 'top'), s.place(n, 'head'); h = max((top - foot).length, .05) if o.type == 'ARMATURE' else s.height(o)
            if o.type != 'ARMATURE': foot = top = head = s.place(n); many = {'medium': 2.4, 'close': 1.7, 'detail': .9}.get(size, many); mid = foot; span = h * many
            else:
                skull = max(top.z - head.z, h * .16)
                if many: span = h * many; mid = foot + Vector((0, 0, h * (.5 if size == 'full' else .9)))
                elif size == 'medium': low = s.place(n, 'hips').z if role(o, 'hips') else foot.z + h * .42; span = (top.z - low) * 1.2; mid = Vector((head.x, head.y, (top.z + low) / 2 + span * .02))
                else: span = skull * (1.75 if size == 'close' else .85); mid = head + Vector((0, 0, skull * (.42 if size == 'close' else .5)))
            a.append(mid); b.append(span); c.append(o)
        mid = look if look and 'span' in spec else sum(a, Vector()) / len(a); span = spec.get('span') or max(b)       # "span": so many metres fit into the picture from top to bottom
        if len(a) > 1 and 'span' not in spec: span = max(span, (max(p.z for p in a) - min(p.z for p in a)) + span, max((p - q).to_2d().length for p in a for q in a) * 1.35 / aspect + span * .5)
        front = s.front(c[0]); turn = math.atan2(front.x, -front.y) if c[0].type == 'ARMATURE' else 0; g = turn + math.radians(spec.get('around', 25)); u = math.radians(spec.get('above', 4))
        far = span / (2 * math.tan(math.atan(36 / aspect / 2 / lens))) * (1 - spec.get('push', 0)); at = mid + Vector((math.sin(g) * math.cos(u), -math.cos(g) * math.cos(u), math.sin(u))) * far; at.z = max(at.z, .04)
        side = Vector((math.cos(g), math.sin(g), 0)); gaze = side.dot(s.front(c[0], 'head')) if c[0].type == 'ARMATURE' and len(c) == 1 else 0; place = spec.get('place', 'auto')
        shift = (0 if look else {'left': .17, 'right': -.17, 'middle': 0}.get(place, .13 * max(-1, min(1, gaze * 1.6)))) * span * aspect; mid = mid + side * shift + Vector((0, 0, spec.get('up', 0) * span))
        return at + side * shift, look or mid, lens

    def camera(s, spec=None, *then):
        """The camera of the shot; without a word the one of film.json, for where everybody is now. More views after it, each with 't' in seconds, are where it goes, 'how' the way there. 'follow': true keeps the framing while somebody moves."""
        from mathutils import Vector
        spec = dict(spec or {'size': s.data.get('size', 'full'), **s.data.get('camera', {})}); D = bpy.data
        if not s.cam:
            s.cam = D.objects.new('Camera', D.cameras.new('Camera')); s.aim = D.objects.new('Camera looks here', None); s.aim.empty_display_size = .1
            for o in (s.cam, s.aim): s.scene.collection.objects.link(o)
            t = s.cam.constraints.new('TRACK_TO'); t.target = s.aim; t.track_axis = 'TRACK_NEGATIVE_Z'; t.up_axis = 'UP_Y'; s.cam.data.clip_start = .01; s.cam.data.clip_end = 2000
        for o in (s.cam, s.aim, s.cam.data): o.animation_data_clear()
        s.scene.camera = s.cam; views = []; last = {k: v for k, v in spec.items() if k != 'to'}; way = list(then) or ([spec['to']] if isinstance(spec.get('to'), dict) else spec.get('to') or [])
        views.append((last.get('t', 0), last, 'both'))
        for w in way: last = {**last, **w}; views.append((w.get('t', s.seconds - 1 / s.fps), last, w.get('how', 'both')))
        if spec.get('follow'):
            n = max(2, int(s.seconds * 3) + 1); pts = []
            with light_feet():
                for i in range(n): s.scene.frame_set(s.f(s.seconds * i / (n - 1))); pts.append(s.view(spec))
            for i in range(n):        # softened, or every step of the walk is in the camera
                near = [pts[min(n - 1, max(0, i + k))] for k in (-2, -1, 0, 1, 2)]; t = s.seconds * i / (n - 1); s.key(s.cam, 'location', (t, sum((p[0] for p in near), Vector()) / 5)); s.key(s.aim, 'location', (t, sum((p[1] for p in near), Vector()) / 5))
            s.cam.data.lens = pts[0][2]
        else:
            got = []
            for t, v, how in views: s.scene.frame_set(s.f(t)); got.append((t, *s.view(v), how))
            if len(got) == 1: _, s.cam.location, s.aim.location, s.cam.data.lens, _ = got[0]
            else: s.key(s.cam, 'location', *[(t, a, h) for t, a, _, _, h in got]); s.key(s.aim, 'location', *[(t, b, h) for t, _, b, _, h in got]); len({g[3] for g in got}) > 1 and s.key(s.cam.data, 'lens', *[(t, l, h) for t, _, _, l, h in got]); s.cam.data.lens = got[0][3]
        if spec.get('fstop'):
            f = spec.get('focus') or spec.get('on') or next(iter(s.cast), None); f = f[0] if isinstance(f, list) else f; n, _, part = str(f).partition(':'); s.focus(n, part or 'head', spec['fstop'])
        return s.cam

    def focus(s, who, part='head', fstop=2.8):
        """Sharp on somebody, blurred before and behind."""
        o = s.cast[who] if isinstance(who, str) else who; e = bpy.data.objects.get('Focus') or bpy.data.objects.new('Focus', None); e.empty_display_size = .05
        if e.name not in s.scene.collection.objects: s.scene.collection.objects.link(e)
        for c in list(e.constraints): e.constraints.remove(c)
        c = e.constraints.new('COPY_LOCATION'); c.target = o; b = role(o, part)
        if b: c.subtarget = b.name; c.head_tail = .5
        d = s.cam.data.dof; d.use_dof = True; d.focus_object = e; d.aperture_fstop = fstop; d.aperture_blades = 7

    # what is worked out from the finished shot

    def steps(s, who):
        """The frames in which a foot comes down, out of the movement itself, however it was made: (second, 'L' or 'R', how hard 0..1.5, place)."""
        o = s.cast[who]; feet = {k: b.name for k in 'LR' if (b := role(o, f'foot.{k}'))}; h = s.height(o); way = {k: [] for k in feet}; out = []; k9 = max(3, round(9 * s.fps / 24))
        if o.type != 'ARMATURE' or not feet: return out
        inv = o.matrix_world.inverted(); size = h / abs(o.matrix_world.to_scale().z); sole = {k: [] for k in feet}; bone = o.data.bones; side = {k: bone[n].head_local.x for k, n in feet.items()}
        for m in s.scene.objects:        # points of the skin or the shoe that stand on the ground, and the bones that carry them: who sneaks comes down with the toes, who walks with the heel
            if m.type != 'MESH' or not any(q.type == 'ARMATURE' and q.object == o for q in m.modifiers): continue
            to = inv @ m.matrix_world; low = [(p, v) for v in m.data.vertices for p in [to @ v.co] if abs(p.z) < .03 * size]; name = {g.index: g.name for g in m.vertex_groups if g.name in bone}
            for k in feet:
                own = sorted(((p, v) for p, v in low if p.x * side[k] > 0), key=lambda q: q[0].y)
                for p, v in own[::max(1, len(own) // 12)] + own[-1:]: g = [(name[w.group], w.weight, bone[name[w.group]].matrix_local.inverted() @ p) for w in v.groups if w.group in name and w.weight > .01]; g and sole[k].append(g)
        for k, n in feet.items(): sole[k] = sole[k] or [[(n, 1, bone[n].matrix_local.inverted() @ bone[n].head_local)]]
        with light_feet():
            for f in range(1, s.frames + 1):
                s.scene.frame_set(f); e = o.evaluated_get(bpy.context.evaluated_depsgraph_get()); M = {b: e.matrix_world @ e.pose.bones[b].matrix for b in {b for l in sole.values() for g in l for b, *_ in g} | set(feet.values())}
                for k, n in feet.items(): way[k].append((min(sum(w * (M[b] @ p).z for b, w, p in g) / sum(w for _, w, _ in g) for g in sole[k]), M[n].translation))
        for k, way_ in way.items():
            up = [u for u, _ in way_]; last = -9
            for i in range(1, len(up)):
                floor = min(up[i:i + 1 + k9 // 2])
                if up[i] - floor > .009 * h or up[i - 1] - floor <= .009 * h or i - last < k9 or max(up[max(0, i - k9):i]) - floor < .02 * h or floor > min(up[max(0, i - 2 * k9):i + k9]) + .05 * h: continue        # not down yet, down already, or it only stopped in the air
                fall = max((up[j - 1] - up[j]) / h * s.fps / 24 for j in range(max(1, i - k9 // 2), i + 1))
                if fall > .009: out.append((i / s.fps, k, min(1.5, .35 + 6 * fall), [round(v, 3) for v in way_[i][1]])); last = i
        return sorted(out)

    def walk(s, who, ground, **more):
        """Puts a step under each of them. more: db=6 when the steps are the story."""
        s.cues += [dict(do='step', at=round(t, 4), ground=ground, hard=round(v, 2), who=who, where=p, **more) for t, _, v, p in s.steps(who)]

    def across(s, o, cam):
        """The left and the right end of somebody in the picture, with the hands."""
        e = o.evaluated_get(bpy.context.evaluated_depsgraph_get()); h = s.height(o); m = cam.matrix_world.normalized().inverted() @ e.matrix_world
        if o.type == 'ARMATURE': b = [(b.head, .06) for b in e.pose.bones if b.bone.use_deform] + [(b.tail, .15 if b.name == getattr(role(o, 'head'), 'name', '') else .06) for b in e.pose.bones if b.bone.use_deform]
        else: b = [(__import__('mathutils').Vector(c), 0) for c in o.bound_box]
        x = [(p.x + k * w * h, max(.01, -p.z)) for v, w in b for p in [m @ v] for k in (-1, 1)]; wide = 2 * math.tan(cam.data.angle_x / 2); x = [a / (z * wide) + .5 for a, z in x]; return min(x), max(x)
    def face(s, o):
        """The point between the eyes, or the head."""
        e = o.evaluated_get(bpy.context.evaluated_depsgraph_get()); b = [e.pose.bones[k].head for k in ('eye.L', 'eye.R') if k in e.pose.bones] if o.type == 'ARMATURE' else []
        return e.matrix_world @ ((b[0] + b[1]) / 2) if len(b) == 2 else s.place(o, 'head')
    def watch(s):
        """Where everybody is in the picture, every second frame: for the upright version, for left and right in the sound, and for the check of the cuts. [frame, x, y of the face, y of the foot, distance, how much of the face one sees, left end, right end]"""
        from bpy_extras.object_utils import world_to_camera_view as see
        out = {n: [] for n in s.cast}
        with light_feet():
          for f in range(1, s.frames + 1, 2):
            s.scene.frame_set(f); cam = s.scene.camera.evaluated_get(bpy.context.evaluated_depsgraph_get())
            for n, o in s.cast.items(): a, b = see(s.scene, cam, s.face(o)), see(s.scene, cam, s.place(n, 'foot')); out[n].append([f, *(round(v, 3) for v in (a.x, a.y, b.y, a.z)), s.seen(o, cam), *(round(v, 3) for v in s.across(o, cam))])
        return out
    def heard(s, p, t):
        """A fixed point as left/right and distance."""
        from bpy_extras.object_utils import world_to_camera_view as see
        from mathutils import Vector
        s.scene.frame_set(max(1, min(s.frames, s.f(t)))); v = see(s.scene, s.scene.camera, Vector(p)); return round(v.x, 3), round(v.z, 3)

    def remember(s, **more):
        for c in s.cues:
            if isinstance(c.get('where'), list): c['x'], c['far'] = s.heard(c.pop('where'), c['at'])
        write(f'{s.dir}/cues/{s.id}.json', dict(cues=s.cues, watch=s.watch(), height={n: round(s.height(o), 3) for n, o in s.cast.items()}, **more))

def beats(s, n, c, own):
    """What somebody does in this shot: "act" of film.json, the lines it says with its mouth, and at least breathing and blinking, if nobody else moves it."""
    b = [(x[0], x[1], {k: s.cast.get(v, v) if isinstance(v, str) else v for k, v in (x[2] if len(x) > 2 else {}).items()}) for x in c.get('act', [])]; o = s.cast[n]
    if o.get('astrid_stand_in'): b and print(f'acting: {n} is still a stand-in and cannot act. Write cast/{n}.py, the preview is as fast with the real one'); return []
    if o.type != 'ARMATURE' or not o.get('astrid_roles') or not o.get('astrid_faces'): return b
    said = {x[2].get('text') for x in b if x[1] == 'say'}
    for i, l in enumerate(s.data.get('lines', [])):
        if l.get('who') == n and l['text'] not in said: f = speak(s.dir, s.film, s.data, i, l); b.append((1 + float(l.get('at', 0)) * s.fps, 'say', {'text': l['text'], **({'sound': f, 'hear': False} if f else {})}))
    return b or ([] if own or c.get('to') else [(1, 'idle', {'frames': s.frames})])

class Hear:
    """Listens to what the kits print, and keeps what they complain about."""
    def __init__(s): s.out = sys.stdout; s.said = []; s.rest = ''
    def write(s, t):
        s.out.write(t); *l, s.rest = (s.rest + t).split('\n'); s.said += [x[8:].strip() for x in l if x.startswith('acting: ') and x[8:].strip() not in s.said]
    def flush(s): s.out.flush()
    def __enter__(s): sys.stdout = s; return s
    def __exit__(s, *_): sys.stdout = s.out

def build(d, id, again=False):
    with Hear() as h: return build_(d, id, again, h)
def build_(d, id, again, heard):
    """film.json, cast, set and shots/ID.py become blend/ID.blend. Leaves a file alone that somebody changed by hand, unless again=True."""
    film = load(d); data = shot_of(film, id); out = f'{d}/blend/{id}.blend'; note = f'{d}/blend/{id}.json'
    if not again and by_hand(d, id): return listen(d, film, data)
    key = shot_key(d, film, data)
    if not again and os.path.exists(out) and read(note, {}).get('key') == key and not deaf(d, film, data): return 'as it was'
    parts = {n: pack(d, film, 'cast', c.get('is', n)) for n, c in data['cast'].items()}; place = pack(d, film, 'sets', data['set']) if data.get('set') else None
    scene = fresh(film); s = Shot(d, film, data); scene.frame_start, scene.frame_end = 1, data['frames']; scene.name = f'{film["title"]} {id}'
    if place:
        s.set, _, scene.world = fetch(place, data['set'], film['sets'][data['set']].get('link', False))
        for k, v in json.loads(s.set.get('astrid_scene') or '{}').items(): scene[k] = v
    elif not data.get('bare'): m = bpy.data.meshes.new('Stand-in ground'); m.from_pydata([(-60, -60, 0), (60, -60, 0), (60, 60, 0), (-60, 60, 0)], [], [(0, 1, 2, 3)]); m.materials.append(paint('Stand-in ground', '#6f7a72')); scene.collection.objects.link(bpy.data.objects.new(m.name, m))
    if not scene.world: w = scene.world = bpy.data.worlds.new('World'); w.color = (.05, .06, .08); b = next((n for n in w.node_tree.nodes if n.type == 'BACKGROUND'), None); b and setattr(b.inputs[0], 'default_value', (.32, .38, .48, 1))
    for n, c in data['cast'].items():
        info = film['cast'][c.get('is', n)]
        if parts[n]: s.parts[n], s.cast[n], _ = fetch(parts[n], c.get('is', n), who=True)
        else: s.cast[n] = stand_in(n, info.get('height', 1.6), info.get('color', '#c9a27a'))
        if s.cast[n] is None: raise Wrong(f'In the file of {n} there is no object')
        if 'astrid_height' not in s.cast[n] and info.get('height'): s.cast[n]['astrid_height'] = float(info['height'])
    for n, c in data['cast'].items():
        o = s.cast[n]; o.location = c.get('at', o.location)
        if 'scale' in c: o.scale = [c['scale']] * 3
        look = c.get('face'); p = s.data['cast'].get(look, {}).get('at', [0, 0, 0]) if isinstance(look, str) else look
        if look is not None or 'turn' in c: o.rotation_mode = 'XYZ'; o.rotation_euler.z = math.atan2(p[0] - o.location.x, -(p[1] - o.location.y)) if look is not None else math.radians(c['turn'])
        if 'to' in c: s.key(o, 'location', (c.get('from_t', 0), o.location.copy()), (c.get('to_t', s.seconds), c['to'], c.get('how', 'linear')))
    heavy = [o for o in (everything(s.set) if s.set else []) if o.type == 'MESH' and not o.hide_viewport and len(o.data.polygons) > 30000]        # grass and the like: out of the way while the frames are gone through, ten times faster
    if not film['sets'].get(data.get('set'), {}).get('link'): [setattr(o, 'hide_viewport', True) for o in heavy]
    f = f'{d}/shots/{id}.py'; view = {'size': data.get('size', 'full'), **data.get('camera', {})}; bpy.context.view_layer.update(); seen = data['cast'] or 'at' in view; played = False
    if seen: s.camera(view)        # before they play, because somebody may look into it, and after, because they have moved
    for n, c in data['cast'].items():        # a performance written in film.json: "act": [[frame, beat, {options}], ...]
        if b := beats(s, n, c, os.path.exists(f)): import acting; acting.play(s.cast[n], b, mood=c.get('mood', 'neutral'), keys=film.get('keys', 'smooth'), until=data['frames']); played = True
    if seen and played: s.camera(view)
    if os.path.exists(f):
        now = lambda: (scene.camera, s.cam and [tuple(s.cam.location), tuple(s.aim.location), s.cam.data.lens, len(s.cam.constraints)] + [len(c.keyframe_points) for o in (s.cam, s.aim, s.cam.data) for c in curves(o)]); was = now()
        try: script(f, f'shot_{id}')(s)
        except ValueError as e:
            if 'astrid_roles' in str(e) and (l := [n for n, o in s.cast.items() if o.get('astrid_stand_in')]): raise Wrong(f'{" and ".join(l)} cannot act yet, only a stand-in is there. Write cast/{l[0]}.py first: the preview is as fast with the real one')
            raise
        if seen and was == now(): s.camera(view)        # the script has moved them, and left the camera to film.json
    if os.path.exists(f'{d}/look.py'): script(f'{d}/look.py', 'look')(s)
    if not scene.camera: raise Wrong(f'Shot {id} has no camera: neither "camera" in film.json nor one from shots/{id}.py')
    try: s.cues += [dict(do=c.pop('do'), at=c.pop('at'), **c) for c in map(dict, json.loads(scene.get('astrid_cues', '[]'))) if c['at'] >= 0]       # from other tools: [{"do": "step", "at": seconds, ...}]. What was before the shot is not heard
    except (ValueError, KeyError): print('astrid_cues of the scene is not a list of {"do", "at"}')
    names = {o.name: n for n, o in s.cast.items()}; [c.update({k: names[c[k]]}) for c in s.cues for k in ('who', 'where') if isinstance(c.get(k), str) and c[k] in names]
    ground = data.get('ground') or film['sets'].get(data.get('set'), {}).get('ground')
    if ground and not any(c['do'] == 'step' for c in s.cues):
        for n in s.cast: s.walk(n, ground)
    s.remember(); [setattr(o, 'hide_viewport', False) for o in heavy]; scene.frame_start, scene.frame_end = 1, data['frames']; scene.frame_set(1); bpy.context.preferences.filepaths.save_version = 0; os.makedirs(f'{d}/blend', exist_ok=True); bpy.ops.file.pack_all(); part = f'{d}/blend/{id}.part.blend'; bpy.ops.wm.save_as_mainfile(filepath=part)
    old = read(note, {'key': '', 'file': ''}); write(note, {**old, 'next': digest('@' + part)}); os.replace(part, out)        # stopped in between, nobody takes it for a change by hand
    write(note, dict(key=key, cues=cue_key(d, id), file=digest('@' + out), cast={n: o.name for n, o in s.cast.items()}, said=heard.said)); return 'made'

def listen(d, film, data):
    """Somebody changed the .blend by hand: it stays as it is, but the steps and places are taken from it anew."""
    alone()
    id = data['id']; f = f'{d}/blend/{id}.blend'; now = digest('@' + f); old = read(f'{d}/cues/{id}.json', {}); names = read(f'{d}/blend/{id}.json', {}).get('cast', {}); how = 'changed by hand, so it stays'
    if old.get('of') == now: return how
    bpy.ops.wm.open_mainfile(filepath=f); s = Shot(d, film, data); s.cast = {n: bpy.data.objects[o] for n, o in names.items() if o in bpy.data.objects}; s.cues = [c for c in old.get('cues', []) if c['do'] != 'step']; steps = [c for c in old.get('cues', []) if c['do'] == 'step']
    for n in {c.get('who') for c in steps} & set(s.cast): s.walk(n, next(c for c in steps if c.get('who') == n).get('ground', 'wood'))
    s.remember(of=now); return how


# ---------------------------------------------------------------- frames

def device():
    p = bpy.context.preferences.addons['cycles'].preferences
    for t in ('OPTIX', 'CUDA', 'HIP', 'ONEAPI'):
        try: p.compute_device_type = t; p.refresh_devices()
        except (TypeError, ValueError): continue
        if any(x.type == t for x in p.devices):
            for x in p.devices: x.use = x.type == t
            return t
    return 'CPU'

def tone(m):
    """The rough color of a material, for the animatic: what stands in it, or somewhere behind its color input, or is painted on the mesh."""
    b = next((n for n in m.node_tree.nodes if n.type in ('BSDF_PRINCIPLED', 'EMISSION', 'BSDF_DIFFUSE', 'BSDF_HAIR_PRINCIPLED')), None) if m.node_tree else None; todo = [b.inputs[0]] if b else []
    for _ in range(40):
        if not todo: break
        i = todo.pop(0)
        if not i.is_linked:
            c = getattr(i, 'default_value', None)
            if hasattr(c, '__len__') and len(c) == 4 and tuple(c)[:3] not in ((.5, .5, .5), (0, 0, 0)): return tuple(c)
            continue
        n = i.links[0].from_node
        if n.type == 'RGB': return tuple(n.outputs[0].default_value)
        if n.type == 'VALTORGB': e = n.color_ramp.elements; return tuple(e[len(e) // 2].color)
        if n.type in ('ATTRIBUTE', 'VERTEX_COLOR'):
            name = getattr(n, 'attribute_name', '') or getattr(n, 'layer_name', '')
            for o in bpy.data.objects:
                if o.type == 'CURVES' and m.name in o.data.materials and name in o.data.attributes and o.data.attributes[name].data_type == 'FLOAT_COLOR':        # hair
                    a = o.data.attributes[name].data; v = np.empty(len(a) * 4, 'f4'); a.foreach_get('color', v); return tuple(v.reshape(-1, 4).mean(0))
                if o.type != 'MESH' or m.name not in o.data.materials or name not in o.data.color_attributes: continue
                a = o.data.color_attributes[name]; k = len(a.data); v = np.empty(k * 4, 'f4'); a.data.foreach_get('color', v); own = o.data.materials.find(m.name); f = np.empty(len(o.data.polygons), 'i4'); o.data.polygons.foreach_get('material_index', f)
                q = np.unique([w for p in np.flatnonzero(f == own)[::7] for w in (o.data.polygons[p].vertices if a.domain == 'POINT' else o.data.polygons[p].loop_indices)]).astype(int); return tuple(v.reshape(-1, 4)[q if len(q) else slice(None)].mean(0))
        todo += [x for x in n.inputs if x.type == 'RGBA' and (x.is_linked or n.type in ('MIX', 'MIX_RGB'))]
    return (.5, .5, .5, 1)

def pupils():
    """Eyes whose iris is only a shader are blank in the animatic, and then nobody sees where they look. This paints it on the faces, and makes the cornea clear."""
    dark, iris = [bpy.data.materials.new(n) for n in ('Pupil', 'Iris')]; dark.diffuse_color = (.01, .01, .012, 1); iris.diffuse_color = (.16, .08, .03, 1)
    for m in bpy.data.materials:
        t = {n.type for n in m.node_tree.nodes} if m.node_tree else set()
        if 'BSDF_TRANSPARENT' in t and not t & {'BSDF_PRINCIPLED', 'BSDF_DIFFUSE', 'BSDF_HAIR_PRINCIPLED'}: m.diffuse_color = (1, 1, 1, 0)
    for me in {o.data for o in bpy.data.objects if o.type == 'MESH' and 'iris' in o.data.attributes}:
        eye = [i for i, m in enumerate(me.materials) if m and m.node_tree and any(n.type == 'ATTRIBUTE' and n.attribute_name == 'iris' for n in m.node_tree.nodes)]; a = me.attributes['iris']
        if not eye or a.domain != 'POINT' or a.data_type != 'FLOAT_VECTOR' or me.library: continue
        for i in eye: me.materials[i].diffuse_color = (.9, .88, .85, 1)
        v = np.empty(len(a.data) * 3, 'f4'); a.data.foreach_get('vector', v); r = np.hypot(*v.reshape(-1, 3)[:, :2].T); of = np.empty(len(me.polygons), 'i4'); me.polygons.foreach_get('material_index', of); k = len(me.materials); me.materials.append(dark); me.materials.append(iris)
        for p in np.flatnonzero(np.isin(of, eye)):
            far = r[list(me.polygons[p].vertices)].mean()
            if far < .97: of[p] = k if far < .5 else k + 1
        me.polygons.foreach_set('material_index', of); me.update()

def set_stage(scene, o, stage):
    r = scene.render; r.resolution_x, r.resolution_y, r.resolution_percentage = o['width'], o['height'], 100; i = r.image_settings; i.media_type = 'IMAGE'; i.file_format = 'PNG'; i.color_mode = 'RGB'; i.color_depth = '8'; i.compression = 25; r.use_border = r.use_stamp = False
    if e := o.get('engine'): r.engine = {'eevee': 'BLENDER_EEVEE', 'cycles': 'CYCLES'}.get(e, e)
    if r.engine == 'BLENDER_WORKBENCH':        # shows the color of the thing, not of the light: is it readable?
        s = scene.display.shading; s.light = 'STUDIO'; s.color_type = 'MATERIAL'; s.show_shadows = s.show_cavity = True; s.shadow_intensity = .35; s.background_type = 'WORLD' if hasattr(s, 'background_type') else s.background_type; r.use_compositing = False; r.use_motion_blur = False; scene.view_settings.view_transform = 'Standard'; scene.view_settings.look = 'None'; scene.render.film_transparent = False
        for m in bpy.data.materials:
            if all(abs(v - .8) < .001 for v in m.diffuse_color[:3]): m.diffuse_color = (*tone(m)[:3], 1)
        pupils()
        if scene.world: b = next((n for n in scene.world.node_tree.nodes if n.type == 'BACKGROUND'), None) if scene.world.node_tree else None; c = (b.inputs[0].default_value[:3] if b and not b.inputs[0].is_linked else (.12, .14, .18)); scene.world.color = [min(1, v) for v in c]
        scene.display.render_aa = '8'; r.use_simplify = True; r.simplify_subdivision_render = 0        # with the smooth skin a frame takes fifty times as long and looks the same
    if r.engine == 'BLENDER_EEVEE' and o.get('samples'): scene.eevee.taa_render_samples = o['samples']
    if r.engine == 'CYCLES':
        if o.get('samples'): scene.cycles.samples = o['samples']
        t = device(); scene.cycles.device = 'CPU' if t == 'CPU' else 'GPU'; r.use_persistent_data = True
        if scene.cycles.use_denoising: scene.cycles.denoising_use_gpu = t != 'CPU'
        scene.cycles_curves.shape = 'THICK_LINEAR'        # hair: the chip has a part of its own for these. As ribbons a beard of 15 000 hairs took three quarters of the frame
    if o['step'] == 2: r.use_motion_blur = False
    if stage == 'anim': r.use_motion_blur = False
    return r.engine

def plain_path(f): return f.replace('{', '{{').replace('}', '}}')        # Blender 5 reads {words} in a path as a template
class Turn:
    """One Blender of all films at a time, from its first file to its end, whatever chip it uses: four at once took 30 GB, and the system killed the desktop of the person. bridge.py takes the same lock for all other renders."""
    def __init__(t):
        import fcntl; t.held = open(os.path.join(os.environ.get('XDG_RUNTIME_DIR') or '/tmp', 'astrid-gpu.lock'), 'a')
        try: fcntl.flock(t.held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError: print('WAITS', flush=True); fcntl.flock(t.held, fcntl.LOCK_EX); print('GOES ON', flush=True)        # cut status reads this
        t.since = time.time()
    def wanted(t):
        try: here = str(os.fstat(t.held.fileno()).st_ino); return any('->' in l and l.split()[-3].endswith(':' + here) for l in open('/proc/locks'))
        except (OSError, IndexError): return False
turn = None

def runs(l):
    """Frames with the same distance belong into one run: [1, 2, 3, 7, 9, 11] is (1, 2, 3) and (7, 9, 11)."""
    out = []
    for n in l:
        if out and (len(out[-1]) == 1 or n - out[-1][-1] == out[-1][1] - out[-1][0]): out[-1].append(n)
        else: out.append([n])
    return out

def begin(d, film, s, stage):
    """An empty folder for the frames of a shot, when those in it belong to an older version. That one stays, to compare."""
    o = stage_of(film, stage); q = frames_dir(d, stage, s['id']); key = digest(source_key(d, film, s), o); note = f'{q}/made.json'
    if read(note, {}).get('key') != key:
        if os.path.isdir(q): import shutil; shutil.rmtree(q + '.before', ignore_errors=True); os.rename(q, q + '.before')
        write(note, dict(key=key, secs={}))
    return o, q, note

def frames(d, id, stage, only=None, until=None):
    """Renders what is still missing of a shot, one file per frame. Can be stopped at any moment and goes on from there."""
    alone(); film = load(d); s = shot_of(film, id); o, q, note = begin(d, film, s, stage)
    [os.unlink(f) for f in glob.glob(glob.escape(q) + '/part-*')]; missing = lambda: [n for n in (only or wanted(s, o)) if not whole(f'{q}/{n:04}.png')]; todo = missing()
    if not todo: return 0
    bpy.ops.wm.open_mainfile(filepath=f'{d}/blend/{id}.blend'); scene = bpy.context.scene; r = scene.render; engine = set_stage(scene, o, stage); m = read(note); m['engine'] = engine; did = 0
    if engine == 'BLENDER_EEVEE' and s.get('size') in ('distance', 'wide'): [setattr(x, 'visible_shadow', False) for x in scene.objects if x.type == 'CURVES']        # the skin throws the same shadow. That of every hair took 4 of 5.8 s a frame, and in a wide picture nobody sees it
    last = [0.]; r.filepath = plain_path(f'{q}/part-####.png'); r.use_overwrite = True; r.use_placeholder = False
    def kept(*_):
        """Each frame gets its real name when it is complete."""
        n = scene.frame_current; f = f'{q}/part-{n:04}.png'
        if whole(f): os.replace(f, f'{q}/{n:04}.png'); m['secs'][str(n)] = round(time.time() - last[0], 2); write(note, m); last[0] = time.time()
    bpy.app.handlers.render_write.append(kept); many = 6
    while todo and not (until and time.time() > until):
        # One run of frames in one call: a call of its own for each frame builds the whole scene anew each time, 8 s instead of 1 with two characters. Not too long, because it cannot be interrupted for others.
        l = runs(todo)[0][:many]; scene.frame_start, scene.frame_end, scene.frame_step = l[0], l[-1], (l[1] - l[0] if len(l) > 1 else 1)
        last[0] = began = time.time()
        try: bpy.ops.render.render(animation=True)
        except RuntimeError as e:
            if scene.render.engine != 'CYCLES' or scene.cycles.device == 'CPU': raise Wrong(f'Shot {id}, frames {l[0]} to {l[-1]}: {str(e).strip()}')
            print('The graphics chip did not manage it, now on the processor:', str(e).strip()); scene.cycles.device = 'CPU'
        left = missing(); new = len(todo) - len(left); did += new
        if not new and scene.cycles.device != 'CPU': raise Wrong(f'Frame {l[0]} of shot {id} was not written. Is the disk full?')
        todo = left; each = sorted(m['secs'].get(str(n), 0) for n in l)[len(l) // 2]; many = max(4, int((45 if turn and turn.wanted() else 90) / max(.05, each)))
        if until and each: many = max(1, min(many, int((until - time.time()) / each)))
        if todo and turn and time.time() - turn.since > 120 and turn.wanted(): raise Others()        # an end, not a pause: a Blender that waits still holds its memory. Not sooner: to begin again costs 20 s
    return did


# ---------------------------------------------------------------- titles

def font_of(name):
    """(file, family) for a title. The family tells when it is another one than wanted."""
    if os.path.isfile(os.path.expanduser(name)): return os.path.expanduser(name), name
    for n in (name, 'Schibsted Grotesk', 'Adwaita Sans', 'Noto Sans'):
        family, _, f = subprocess.run(['fc-match', '-f', '%{family}|%{file}', n], capture_output=True, text=True).stdout.partition('|')
        if n.lower() in family.lower(): break
    return f, family

def card(d, film, out, size, spec):
    """A line of type, or several, as a picture: on a color, or on nothing to lie over a shot. spec: text, under, size (.13 of the height), ink, paper, place (middle low high corner) or x and y from the left and from above."""
    alone(); bpy.ops.wm.read_factory_settings(use_empty=True); D = bpy.data; s = bpy.context.scene; r = s.render; w, h = size; ratio = w / h
    r.engine = 'BLENDER_EEVEE'; s.eevee.taa_render_samples = 32; r.resolution_x, r.resolution_y = w, h; r.film_transparent = True; s.view_settings.view_transform = 'Standard'; i = r.image_settings; i.media_type = 'IMAGE'; i.file_format = 'PNG'; i.color_mode = 'RGBA'; r.dither_intensity = 1
    cam = D.objects.new('Camera', D.cameras.new('Camera')); s.collection.objects.link(cam); s.camera = cam; cam.location.z = 5; cam.data.type = 'ORTHO'; cam.data.ortho_scale = max(1, ratio); face = D.fonts.load(font_of(spec.get('font') or film['font'])[0])
    def ink(color, much=1):
        m = D.materials.new('Ink'); n = m.node_tree.nodes; l = m.node_tree.links; n.clear(); e = n.new('ShaderNodeEmission'); t = n.new('ShaderNodeBsdfTransparent'); x = n.new('ShaderNodeMixShader'); o = n.new('ShaderNodeOutputMaterial')
        e.inputs[0].default_value = paint('_', color).diffuse_color; x.inputs[0].default_value = much; l.new(t.outputs[0], x.inputs[1]); l.new(e.outputs[0], x.inputs[2]); l.new(x.outputs[0], o.inputs[0]); m.surface_render_method = 'BLENDED'; return m
    if spec.get('paper'): m = D.meshes.new('Paper'); m.from_pydata([(-9, -9, -1), (9, -9, -1), (9, 9, -1), (-9, 9, -1)], [], [(0, 1, 2, 3)]); m.materials.append(ink(spec['paper'])); s.collection.objects.link(D.objects.new('Paper', m))
    def line(text, em, color, much, track):
        t = D.curves.new('Text', 'FONT'); t.body = text; t.font = face; t.size = em; t.align_x = 'CENTER' if spec.get('place') != 'corner' else 'LEFT'; t.align_y = 'TOP_BASELINE'; t.space_character = track; t.space_line = .92; o = D.objects.new('Text', t); t.materials.append(ink(color, much)); s.collection.objects.link(o); bpy.context.view_layer.update()
        if o.dimensions.x > .84 * min(ratio, 1.6): t.size *= .84 * min(ratio, 1.6) / o.dimensions.x; bpy.context.view_layer.update()
        return o
    base = spec.get('size', .13) * min(1, ratio); color = spec.get('ink', '#f4ecdd'); a = line(spec['text'], base, color, 1, spec.get('track', 1.0 if base > .07 else 1.03)); rows = [a]
    if spec.get('under'): rows.append(line(spec['under'], max(.032 * min(1, ratio), base * .3), color, .72, 1.04))
    place = spec.get('place', 'middle'); gap = base * .62; tall = [o.data.size * (.72 + .92 * o.data.body.count('\n')) for o in rows]; full = sum(tall) + gap * (len(rows) - 1)
    y = {'middle': full / 2 + .015, 'low': -.5 + .1 + full, 'high': .5 - .1, 'corner': -.5 + .1 + full}.get(place, full / 2)
    if 'y' in spec: y = .5 - spec['y'] + full / 2
    for o, t in zip(rows, tall): o.location = (-ratio / 2 + .1 if place == 'corner' else (spec.get('x', .5) - .5) * ratio, y - o.data.size * .72, 0); y -= t + gap
    os.makedirs(os.path.dirname(out), exist_ok=True); r.filepath = plain_path(out); bpy.ops.render.render(write_still=True); return out


# ---------------------------------------------------------------- sound: 48 kHz, made of numbers. All times in seconds

SR = 48000
def rng(*seed): return np.random.default_rng(int(hashlib.sha1(repr(seed).encode()).hexdigest()[:12], 16))
def T(n): return np.arange(n) / SR
def N(sec): return max(8, int(sec * SR))
def noise(n, lo, hi, r, steep=3):
    """Noise between two frequencies, loudness 1."""
    m = max(n, 512); f = np.fft.rfftfreq(m, 1 / SR) + 1e-9; y = np.fft.irfft(np.fft.rfft(r.standard_normal(m)) / np.sqrt(1 + (lo / f) ** (2 * steep)) / np.sqrt(1 + (f / hi) ** (2 * steep)), m)[:n]; return y / (y.std() + 1e-9)
def ring(n, modes, r=None):
    """A body that was struck: (frequency, loudness, seconds until it is almost gone) each."""
    t = T(n); y = np.zeros(n)
    for f, a, d in modes:
        if f < SR / 2.2: y += a * np.exp(-t * 5 / d) * np.sin(2 * np.pi * f * t + (r.uniform(0, 6) if r is not None and f > 300 else 0))
    return y
def soft(y, a=.001, z=.01):
    a, z = min(N(a), len(y)), min(N(z), len(y)); y = y.copy(); y[:a] *= np.linspace(0, 1, a); y[-z:] *= np.linspace(1, 0, z); return y
def sweep(sec, freq, loud, r, width=.6, hop=256):
    """Noise whose color moves: freq(u) and loud(u) for u from 0 to 1, width in octaves."""
    n, win = N(sec), hop * 4; k = n // hop + 5; w = np.hanning(win); f = np.fft.rfftfreq(win, 1 / SR) + 1; u = np.clip((np.arange(k) - 2) * hop / n, 0, 1); y = np.zeros((k + 4) * hop); at = np.broadcast_to(freq(u), u.shape)
    for i in range(0, k, 512):
        s = np.fft.rfft(r.standard_normal((min(512, k - i), win)) * w); s *= np.exp(-(np.log2(f[None] / at[i:i + 512, None]) / width) ** 2) / np.sqrt(at[i:i + 512, None] * width / 1000)
        for j, b in enumerate(np.fft.irfft(s, win) * w): y[(i + j) * hop:(i + j) * hop + win] += b
    y = y[2 * hop:2 * hop + n]; return y / (np.abs(y).max() + 1e-9) * loud(np.linspace(0, 1, n))
def grains(sec, many, lo, hi, long, r, shape=lambda u: 1 - u):
    """Many tiny cracks: snow, gravel, fire, leaves."""
    n = N(sec); y = np.zeros(n + N(.05))
    for u in r.random(many):
        m = N(long * r.uniform(.4, 1.6)); c = 2 ** r.uniform(np.log2(lo), np.log2(hi)); i = int(u * (n - 8)); g = noise(m, c * .7, c * 1.4, r, 2) * np.exp(-T(m) * 5 / (m / SR)); y[i:i + m] += (g * r.uniform(.2, 1) * shape(u))[:len(y) - i]
    return y / (np.abs(y).max() + 1e-9)
def heard(y, sec=.1):
    """How loud it seems, in dB: the loudest tenth of a second, weighted as the ear does (EBU R128). Peaks say nothing about that: a crack and a hum with the same peak are 15 dB apart."""
    m = len(y) + N(sec); f = np.fft.rfftfreq(m, 1 / SR) + 1e-9; g = np.sqrt((1 + 2.5 * (f / 1500) ** 4) / (1 + (f / 1500) ** 4)) / np.sqrt(1 + (38 / f) ** 4); y = np.fft.irfft(np.fft.rfft(y, m) * g, m); c = np.cumsum(np.concatenate(([0], y ** 2))); return 10 * math.log10((c[N(sec):] - c[:-N(sec)]).max() / N(sec) + 1e-12)
def lay(n, *parts):
    """Puts sounds over each other: (second, loudness, sound)."""
    y = np.zeros(N(n))
    for at, a, x in parts: i = max(0, int(at * SR)); x = x[:max(0, len(y) - i)]; y[i:i + len(x)] += a * x
    return y

GROUND = {      # body that rings, noise of the touch (from, to, seconds), loudness of body, touch and grains
    'wood':   dict(body=[(112, 1, .11), (187, .7, .09), (315, .45, .06), (540, .2, .04)], touch=(300, 3200, .018), mix=(.9, .28, 0)),
    'stone':  dict(body=[(92, .8, .05), (780, .16, .025), (1650, .1, .015)], touch=(900, 7000, .012), mix=(.6, .5, .1), grain=(8, 3000, 8000, .003, .05)),
    'grass':  dict(body=[(74, 1, .07), (120, .4, .05)], touch=(1200, 6500, .07), mix=(.5, .2, .35), grain=(22, 2000, 7500, .006, .13)),
    'snow':   dict(body=[(82, 1, .09), (140, .5, .06)], touch=(500, 2600, .09), mix=(.45, .22, .7), grain=(70, 900, 4200, .007, .17)),
    'gravel': dict(body=[(88, .7, .05)], touch=(1500, 8000, .03), mix=(.35, .25, .9), grain=(32, 1800, 8500, .005, .15)),
    'carpet': dict(body=[(70, 1, .08), (105, .5, .05)], touch=(120, 700, .05), mix=(.9, .25, 0)),
    'metal':  dict(body=[(143, .6, .25), (412, .7, .5), (873, .45, .42), (1390, .3, .3), (2230, .15, .2)], touch=(1500, 9000, .008), mix=(.8, .3, 0)),
    'water':  dict(body=[(95, .5, .06)], touch=(400, 5000, .14), mix=(.3, .5, .5), grain=(26, 700, 3500, .02, .28)),
}
MATTER = {'wood': [(1, 1, .16), (2.57, .6, .1), (4.2, .35, .07), (6.9, .15, .04)], 'metal': [(1, .7, 1.6), (2.76, .8, 1.2), (5.4, .5, .8), (8.9, .3, .5), (13.3, .15, .3)], 'glass': [(1, .8, .7), (2.32, .6, .5), (4.25, .4, .3), (6.6, .25, .2)], 'soft': [(1, 1, .12), (1.6, .3, .07)], 'stone': [(1, .8, .07), (3.1, .4, .04), (7.3, .25, .02)], 'plastic': [(1, .9, .09), (2.1, .5, .06), (3.7, .3, .04)]}

def step(ground='wood', weight=1, hard=1, r=None, **_):
    """Heel, then sole 60 to 90 ms later. weight 1 is a grown person, .3 something small."""
    g = GROUND.get(ground) or GROUND['wood']; p = weight ** -.33 * r.uniform(.94, 1.07); lo, hi, d = g['touch']; B, C, G = g['mix']; parts = []
    for at, a in ((0, 1), (r.uniform(.05, .085) * min(1.2, weight ** .3), .42)):
        n = N(.6 if ground == 'metal' else .3); parts.append((at, a * B * (.5 + .5 * hard), soft(ring(n, [(f * p, x, t) for f, x, t in g['body']], r), .0015))); m = N(d * 4); parts.append((at, a * C, noise(m, lo * p ** .5, hi, r) * np.exp(-T(m) / d) * .3))
    if G: k, a, b, l, sec = g['grain']; parts.append((0, G * .8, grains(sec * r.uniform(.85, 1.2), int(k * r.uniform(.8, 1.2)), a, b, l, r, lambda u: math.sin(math.pi * min(1, u * 1.15 + .12)) ** .7)))
    return lay(.7, *parts), 0
def whoosh(size=1, seconds=None, r=None, **_):
    """Something goes past. Loudest at its time."""
    sec = seconds or .32 + .25 * size; hi = 1500 / size ** .7; peak = .55; bump = lambda u: np.where(u < peak, (u / peak) ** 2.2, np.clip((1 - u) / (1 - peak), 0, 1) ** 1.6)
    return sweep(sec, lambda u: hi * (.35 + .9 * bump(u)), bump, r, .75) + .35 * sweep(sec, lambda u: hi * .28 * (1 + .4 * bump(u)), bump, r, .5), peak * sec
def drive(y): return (y * .4 + np.tanh(8 * y) * .4) * np.linspace(1, 0, len(y)) ** .5        # overtones: the speaker of a laptop plays nothing under 200 Hz, and the ear adds the low note by itself
def thud(size=1, matter='soft', r=None, **_):
    """Something lands or hits. size 1 is a person, .2 a cup, 5 a car."""
    base = {'soft': 95, 'wood': 170, 'metal': 230, 'glass': 1500, 'stone': 210, 'plastic': 420}.get(matter, 95) * size ** -.4; n = N(.4 + min(1.6, .5 * size ** .5) + (1.2 if matter == 'metal' else 0)); t = T(n); low = 62 * size ** -.25
    deep = np.sin(2 * np.pi * (low * t + low * 1.1 * .035 * (1 - np.exp(-t / .035)))) * np.exp(-t / (.05 + .07 * size ** .4)); m = N(.05)
    return lay(n / SR, (0, .75 * min(1.2, size ** .35), drive(deep)), (0, .5, ring(n, [(base * f * r.uniform(.98, 1.02), a, d * (1 + .3 * size ** .4)) for f, a, d in MATTER.get(matter, MATTER['soft'])], r)), (0, .22, noise(m, 200, 1800 if matter == 'soft' else 7000, r) * np.exp(-T(m) / .012) * .9)), 0
def pop(size=.3, r=None, **_): n = N(.09); t = T(n); f = 420 / (size + .4); return soft(np.sin(2 * np.pi * (f * t + f * 6 * t ** 2)) * np.exp(-t / .022), .001), .004
def boing(size=.5, r=None, **_):
    n = N(.75); t = T(n); f = 150 / (size + .3); w = f * t + f * .32 / (2 * np.pi * 11) * (1 - np.cos(2 * np.pi * 11 * t)) * np.exp(-t * 3); return soft(sum(np.sin(2 * np.pi * w * k) * a for k, a in ((1, 1), (2, .5), (3.01, .3), (5.02, .12))) * np.exp(-t * 5.5) * .5, .002), 0
def bell(midi, sec=1.6, bright=1):
    f = 440 * 2 ** ((midi - 69) / 12); return soft(ring(N(sec), [(f, 1, sec), (f * 2.004, .22, sec * .5), (f * 3.01, .1 * bright, sec * .3), (f * 6.27, .07 * bright, .12)]), .002, .05)
def sparkle(seconds=.9, up=True, scale=None, r=None, size=1, **_):
    """A run of tiny bells, in the key of the film's music."""
    k = max(5, int(seconds * 11)); l = sorted(r.choice(scale, k, replace=k > len(scale))); l = l if up else l[::-1]; return lay(seconds + 1.4, *[(seconds * (i / k) ** .85 + r.uniform(0, .02), r.uniform(.15, .4) * (.5 + .5 * math.sin(math.pi * (i + 1) / (k + 1))), bell(m + 12, 1.1)) for i, m in enumerate(l)]), 0
def chime(scale=None, note=0, r=None, **_): return bell(scale[len(scale) // 2 + note], 2.4), 0
def click(r=None, matter='plastic', size=.1, **_): m = N(.012); return lay(.12, (0, .5, noise(m, 1500, 9000, r) * np.exp(-T(m) / .0015) * .4), (.001, .6, ring(N(.1), [(1400 * f / (size * 10 + .1) ** .3, a, d * .5) for f, a, d in MATTER.get(matter, MATTER['plastic'])], r))), 0
def rustle(seconds=.35, r=None, **_): return sweep(seconds, lambda u: 2600 + 1500 * np.sin(u * 9), lambda u: np.sin(np.pi * u) ** 1.5 * (.6 + .4 * np.sin(u * 40 + 2 * np.sin(u * 13))), r, .8), seconds / 2
def creak(seconds=.8, size=1, r=None, **_):
    n = N(seconds); u = np.linspace(0, 1, n); f = 38 / size ** .4 * (1 + .9 * np.sin(np.pi * u) + .25 * np.interp(u, np.linspace(0, 1, 14), r.standard_normal(14))); ph = np.cumsum(np.maximum(f, 8)) / SR; hits = np.flatnonzero(np.diff(np.floor(ph)) > 0); y = np.zeros(n + N(.06)); g = ring(N(.05), [(430 / size ** .3, 1, .03), (890 / size ** .3, .7, .025), (1710, .4, .015), (2600, .2, .01)], r)
    for i in hits: y[i:i + len(g)] += g * r.uniform(.5, 1) * math.sin(math.pi * i / n) ** .6
    return y / (np.abs(y).max() + 1e-9), seconds / 2
def splash(size=1, r=None, **_): s = .5 + .5 * size; return lay(s + .3, (0, .6, sweep(s, lambda u: 2600 * (1 - .6 * u), lambda u: np.minimum(1, u * 25) * (1 - u) ** 2.4, r, 1.1)), (.02, .5, grains(s, int(30 * size + 8), 500, 2600, .03, r)), (0, .5, thud(size * .6, r=r)[0])), .01
def drip(r=None, **_): n = N(.12); t = T(n); f = r.uniform(700, 1100); return soft(np.sin(2 * np.pi * (f * t + 2600 * t ** 2)) * np.exp(-t / .025), .002), 0
def beat(r=None, size=1, **_): n = N(.6); t = T(n); one = drive(np.sin(2 * np.pi * (52 * t + .8 * (1 - np.exp(-t / .02)))) * np.exp(-t / .055)); return lay(.6, (0, 1, one), (.17, .7, one)), 0
def rise(seconds=2, r=None, **_): return soft(sweep(seconds, lambda u: 160 * 2 ** (4.3 * u), lambda u: u ** 2.4 * np.minimum(1, (1 - u) * 60), r, .7) + .3 * np.sin(2 * np.pi * np.cumsum(110 * 2 ** np.linspace(0, 1.6, N(seconds))) / SR) * np.linspace(0, 1, N(seconds)) ** 3, .01, .012), seconds
def boom(size=2, r=None, **_): n = N(2.6); t = T(n); return lay(2.6, (0, 1, drive(np.sin(2 * np.pi * (36 * t + 2.2 * (1 - np.exp(-t / .06)))) * np.exp(-t / .55))), (0, .25, noise(n, 40, 900, r) * np.exp(-t / .35)), (0, .5, thud(size, r=r)[0])), 0
def crack(seconds=.4, r=None, **_): return grains(seconds, int(40 * seconds) + 4, 900, 6000, .006, r), 0

# Voices without words. (part of the time, half tones over the voice's own height, mouth, loudness); breath
MOUTH = dict(AA=(800, 1200, 2800), EE=(300, 2300, 3000), IH=(420, 1950, 2600), OH=(520, 920, 2500), OO=(330, 800, 2300), UH=(620, 1250, 2500), MM=(270, 950, 2200))
SAYS = {'oh': (.5, [(0, 1, 'OO', 0), (.12, 6, 'OH', .9), (.4, 7, 'OH', 1), (1, -2, 'OO', 0)], .06), 'ooh': (.9, [(0, 0, 'OO', 0), (.2, 3, 'OO', .8), (.6, 8, 'OO', 1), (1, 5, 'OO', 0)], .08), 'hm': (.42, [(0, -1, 'MM', 0), (.2, 0, 'MM', .9), (.7, 5, 'MM', .8), (1, 8, 'MM', 0)], .02), 'aww': (.95, [(0, 7, 'AA', 0), (.12, 7, 'AA', 1), (.6, 2, 'OH', .8), (1, -4, 'OO', 0)], .08),
        'ah': (.35, [(0, 3, 'UH', 0), (.15, 8, 'AA', 1), (1, 5, 'AA', 0)], .1), 'whimper': (.6, [(0, 9, 'MM', 0), (.15, 12, 'MM', .6), (.35, 9, 'MM', .1), (.5, 11, 'MM', .55), (1, 5, 'MM', 0)], .1), 'effort': (.55, [(0, -3, 'MM', 0), (.2, 1, 'IH', .7), (.75, 4, 'IH', 1), (1, 3, 'UH', 0)], .25), 'yay': (.7, [(0, 3, 'EE', 0), (.15, 7, 'EE', .9), (.5, 14, 'EE', 1), (1, 10, 'IH', 0)], .06),
        'sigh': (1.2, [(0, 5, 'UH', 0), (.15, 4, 'AA', .45), (.5, -2, 'OH', .3), (1, -8, 'OO', 0)], .8), 'gasp': (.32, [(0, 5, 'AA', 0), (.6, 9, 'AA', .15), (1, 12, 'EE', 0)], 1.4), 'yawn': (1.8, [(0, -2, 'OH', 0), (.3, 5, 'AA', .7), (.6, 4, 'AA', 1), (1, -7, 'OO', 0)], .35), 'no': (.4, [(0, 4, 'MM', .4), (.25, 5, 'OH', 1), (1, -3, 'OO', 0)], .05),
        'scream': (1.1, [(0, 6, 'AA', 0), (.06, 15, 'AA', 1), (.35, 17, 'AA', 1), (.8, 15, 'AA', .9), (1, 9, 'UH', 0)], .3, .25), 'roar': (1.0, [(0, -7, 'UH', 0), (.18, -2, 'AA', .9), (.6, -1, 'AA', 1), (1, -9, 'OH', 0)], .5, .9), 'growl': (1.1, [(0, -10, 'MM', 0), (.2, -9, 'UH', .7), (.8, -8, 'UH', .8), (1, -12, 'MM', 0)], .25, 1), 'snore': (1.5, [(0, -12, 'OH', 0), (.45, -10, 'UH', .8), (.55, -10, 'UH', .1), (1, -12, 'MM', 0)], .9, 1)}
def say(what='oh', pitch=300, size=.6, seconds=None, r=None, **_):
    """pitch in Hz, size 1 is a grown throat, .55 a small creature."""
    if what == 'giggle': return lay(1.1, *[(i * .125 + r.uniform(-.01, .01), 1 - .1 * i, voice(.1, [(0, 9 - i, 'IH', 0), (.3, 8 - i, 'EE', 1), (1, 4 - i, 'IH', 0)], .5, pitch, size, r)) for i in range(5)]), 0
    if what == 'mutter':
        sec = seconds or 1.2; k = max(2, int(sec * 5.5)); pts = [(0, 2, 'MM', 0)]
        for i in range(k): u = (i + .5) / k; pts += [(u - .28 / k, 4 - 6 * u + r.uniform(-2, 3), r.choice(['AA', 'EE', 'IH', 'OH', 'OO', 'UH']), r.uniform(.7, 1)), (u + .4 / k, 3 - 6 * u, 'MM', r.uniform(.05, .3))]
        return voice(sec, pts + [(1, -5, 'MM', 0)], .05, pitch, size, r), 0
    if what == 'laugh': return lay(1.9, *[(i * .19 + r.uniform(-.012, .012), 1 - .09 * i, voice(.15, [(0, 4 - i, 'UH', 0), (.25, 6 - i, 'AA', 1), (1, -i, 'UH', 0)], .6, pitch, size, r)) for i in range(7)]), 0
    sec, pts, breath, *rough = SAYS.get(what) or SAYS['oh']; return voice(seconds or sec, pts, breath, pitch * r.uniform(.97, 1.03), size, r, *rough), 0
def voice(sec, pts, breath, pitch, size, r, rough=0):
    """rough 0..1: the throat rattles, 25 to 70 times a second, as in a roar or a snore."""
    n = N(sec); u = np.linspace(0, 1, n); at = [p[0] for p in pts]; s = lambda v: np.interp(u, at, v); k = N(.03) | 1; smooth = lambda y: np.convolve(np.pad(y, k // 2, 'edge'), np.hanning(k) / np.hanning(k).sum(), 'valid')[:n]
    tone = smooth(s([p[1] for p in pts])); a = smooth(s([p[3] for p in pts])); drift = np.interp(u, np.linspace(0, 1, 9), r.normal(0, .12, 9)); f0 = pitch * 2 ** ((tone + drift + .25 * np.sin(2 * np.pi * 5.5 * u * sec) * u) / 12); ph = 2 * np.pi * np.cumsum(f0) / SR
    form = [smooth(s([MOUTH[p[2]][i] / size ** .55 for p in pts])) for i in range(3)]; wide = (90, 130, 220); y = np.zeros(n); gain = lambda f: sum(g / (1 + ((f - F) / (w / size ** .3)) ** 2) for F, w, g in zip(form, wide, (1, .55, .28))) + .015
    for h in range(1, int(min(40, 9000 / pitch)) + 1): f = f0 * h; y += np.where(f < 15000, gain(f) * h ** -.9, 0) * np.sin(ph * h + h * .7)
    if rough: y *= 1 - rough * .8 * (.5 + .5 * np.sin(2 * np.pi * np.cumsum((26 + 14 / size ** .5) * (1 + .3 * np.interp(u, np.linspace(0, 1, 12), r.normal(0, 1, 12)))) / SR)) ** 1.5
    air = sweep(sec, lambda v: np.interp(v, at, [MOUTH[p[2]][1] / size ** .55 for p in pts]), lambda v: np.ones_like(v), r, .55); env = np.maximum(a, .6 * np.sin(np.pi * u) ** .8 if breath > .5 else 0); y = y / (np.abs(y).max() + 1e-9) * a + air * breath * .4 * env; return soft(y, .006, .02)

def bed(kind, sec, r):
    """What a place sounds like while nothing happens. Never let a film be quite silent: that sounds like a fault."""
    n = N(sec); t = T(n); slow = lambda speed, lo, hi, q: lo + (hi - lo) * np.clip(np.interp(t, np.arange(0, sec + 2 / speed, 1 / speed), q.random(len(np.arange(0, sec + 2 / speed, 1 / speed)))), 0, 1); out = []
    for side in (0, 1):
        q = rng(kind, side, r.integers(1 << 30)); same = rng(kind, 'both', sec); y = np.zeros(n)
        if kind == 'room': y = .8 * noise(n, 60, 380, q, 1) + .12 * noise(n, 1000, 6000, q, 1) + .1 * np.sin(2 * np.pi * 50 * t) + .06 * np.sin(2 * np.pi * 100 * t)
        elif kind in ('wind', 'forest', 'night'): a = slow(.45, .1, 1, same); b = slow(1.7, .6, 1, q); y = noise(n, 140, 420, q, 2) * a * b + .35 * noise(n, 500, 1300, q, 2) * a ** 3 * b; y *= {'wind': 1, 'forest': .4, 'night': .22}[kind]
        elif kind == 'rain': y = .45 * noise(n, 900, 9000, q, 1) * slow(.6, .8, 1, same) + .3 * noise(n, 180, 700, q, 1); g = grains(sec, int(sec * 26), 1500, 6000, .006, q, lambda u: 1)[:n]; y[:len(g)] += 3 * g
        elif kind == 'sea': a = (.5 + .5 * np.sin(2 * np.pi * t / 7.3 + .3 * side)) ** 2.2 * slow(.3, .6, 1, same); y = noise(n, 120, 700, q, 1) * (.25 + a) + .7 * noise(n, 1200, 6000, q, 1) * a ** 1.7
        elif kind == 'city': y = noise(n, 45, 260, q, 1) * slow(.25, .5, 1, q) + .1 * noise(n, 600, 2500, q, 1) * slow(.5, .1, 1, same)
        elif kind == 'hum': y = sum(np.sin(2 * np.pi * 60 * h * t + h * side) / h ** 1.4 for h in (1, 2, 3, 4, 6)) * slow(1, .9, 1, same) + .15 * noise(n, 300, 1800, q, 1)
        elif kind == 'fire': y = .6 * noise(n, 70, 320, q, 1) * slow(3, .5, 1, q); g = grains(sec, int(sec * 11), 900, 5500, .005, q, lambda u: 1)[:n]; y[:len(g)] += 4 * g
        elif kind == 'space': y = sum(np.sin(2 * np.pi * f * t + 3 * np.sin(2 * np.pi * .05 * t + side)) * a for f, a in ((55, 1), (82.6, .5), (110.4, .35))) * slow(.2, .7, 1, same) + .12 * noise(n, 200, 900, q, 1)
        else: raise Wrong(f'There is no bed "{kind}". There are: room wind forest night rain sea city hum fire space, or a file')
        if kind == 'night':
            for f, gap, a, pan in ((4150, .62, .5, .3), (4720, .83, .33, .75), (3650, 1.13, .22, .55)):      # crickets: three strokes, a rest
                p = (t + gap * f % 1) % gap; y += np.sin(2 * np.pi * f * t) * a * (pan if side else 1 - pan) * sum(np.exp(-((p - .05 - .034 * i) / .009) ** 2) for i in range(3)) * slow(.2, .3, 1, rng(f))
        if kind == 'forest':
            z = rng('birds', sec)
            for at in np.arange(z.uniform(.4, 2), sec - .8, 2.7) + z.uniform(-.8, .8, len(np.arange(z.uniform(.4, 2), sec - .8, 2.7))) * 0:
                f, pan = z.uniform(2300, 4200), z.random()
                for j in range(z.integers(2, 6)): m = N(.07); v = np.linspace(0, 1, m); i = int((at + j * .11) * SR); g = np.sin(2 * np.pi * np.cumsum(f * (1 + .25 * np.sin(v * 5 + j))) / SR) * np.sin(np.pi * v) ** 2 * .7 * (pan if side else 1 - pan); y[i:i + m] += g[:max(0, n - i)]
        out.append(y)
    y = np.stack(out, 1); return y / (np.sqrt((y ** 2).mean()) + 1e-9)

# Music: a small theme that belongs to the film, chords under it, and a tempo that meets the cuts
KEYS = {k: i for i, l in enumerate(('C', 'C#/Db', 'D', 'D#/Eb', 'E', 'F', 'F#/Gb', 'G', 'G#/Ab', 'A', 'A#/Bb', 'B')) for k in l.split('/')}
SCALE = dict(major=(0, 2, 4, 5, 7, 9, 11), minor=(0, 2, 3, 5, 7, 8, 10), dorian=(0, 2, 3, 5, 7, 9, 10), lydian=(0, 2, 4, 6, 7, 9, 11), phrygian=(0, 1, 3, 5, 7, 8, 10))
MOODS = {'tender': dict(bpm=(62, 88), beats=3, scale='major', chords=(0, 5, 3, 4), lead='felt', reply='celesta', layers=('arp', 'pad', 'bass')), 'wonder': dict(bpm=(58, 80), beats=4, scale='lydian', chords=(0, 1, 5, 1), lead='celesta', reply='flute', layers=('pad', 'high', 'low')), 'sad': dict(bpm=(52, 70), beats=4, scale='minor', chords=(0, 5, 2, 6), lead='felt', layers=('low', 'pad', 'strings')),
         'warm': dict(bpm=(66, 92), beats=4, scale='major', chords=(0, 3, 5, 4), lead='felt', reply='flute', layers=('arp', 'strings', 'bass')), 'playful': dict(bpm=(100, 136), beats=4, scale='major', chords=(0, 5, 1, 4), lead='marimba', reply='flute', layers=('oompah', 'shaker', 'bass')), 'sneaky': dict(bpm=(88, 116), beats=4, scale='minor', chords=(0, 5, 3, 4), lead='pizz', reply='flute', layers=('bassline', 'offbeat')),
         'tense': dict(bpm=(84, 112), beats=4, scale='phrygian', chords=(0, 1, 0, 6), lead=None, layers=('pulse', 'pad', 'low')), 'chase': dict(bpm=(138, 168), beats=4, scale='minor', chords=(0, 5, 6, 4), lead='marimba', reply='flute', layers=('pulse', 'bassline', 'shaker', 'strings')), 'night': dict(bpm=(54, 70), beats=4, scale='dorian', chords=(0, 3, 0, 6), lead='celesta', layers=('pad', 'low'), rare=True)}

def play(kind, midi, sec, vel):
    """One note. Answers with the sound, longer than sec by its ringing."""
    f = 440 * 2 ** ((midi - 69) / 12); r = rng(kind, midi)
    if kind in ('felt', 'pizz', 'marimba', 'celesta', 'bass'):
        if kind == 'felt': long = min(7, 5.5 * (220 / f) ** .5); m = [(f * k * math.sqrt(1 + .00035 * k * k), k ** -1.3 * math.exp(-(k - 1) * (.5 - .35 * vel)), long * .45 / (1 + .3 * k)) for k in range(1, 13)]; m += [(a * 1.0011, b * .45, c * 2.4) for a, b, c in m[:6]]        # two strings: one gives the stroke, the other sings on
        elif kind == 'celesta': m = [(f, 1, 1.9), (2.003 * f, .16, .9), (4.02 * f, .1, .35), (6.8 * f, .03, .1)]
        elif kind == 'marimba': m = [(f, 1, .55), (3.93 * f, .28 * vel, .14), (9.2 * f, .08 * vel, .05)]
        elif kind == 'pizz': m = [(f * k, k ** -1.25 * math.exp(-(k - 1) * .22), .62 / k ** .7) for k in range(1, 12)]
        else: m = [(f, 1, 1.6), (2 * f, .32, .8), (3 * f, .1, .4)]
        ends = kind in ('felt', 'bass'); n = N(min(max(d for *_, d in m), (sec + .5) if ends else 9)); y = ring(n, m, r); y = soft(y, .004 if kind != 'bass' else .012, .03)
        if ends: t = T(n); y *= np.where(t > sec, np.exp(-(t - sec) / .12), 1)
        if kind == 'felt': k = N(.03); y[:k] += noise(k, 90, 700, r) * np.exp(-T(k) / .008) * .05 * vel
        return y * vel * .3
    slow, off = {'pad': (.9, 1.4), 'strings': (.38, .7), 'flute': (.07, .16)}[kind]; n = N(sec + off); t = T(n); env = np.clip(t / min(slow, sec * .7), 0, 1) ** 1.3 * np.clip((sec + off - t) / off, 0, 1) ** 1.6; y = np.zeros((n, 2))
    for v, det in enumerate((-.0035, 0, .0038) if kind != 'flute' else (0,)):
        vib = .0035 * np.sin(2 * np.pi * (4.9 + .3 * v) * t + v) * np.clip(t - .5, 0, 1) * (0 if kind == 'pad' else 1); ph = 2 * np.pi * np.cumsum(f * (1 + det + vib)) / SR + v * 2; cut = {'pad': 1400, 'strings': 2400, 'flute': 2600}[kind]; w = sum(np.sin(ph * k) * k ** (-1.0 if kind == 'strings' else -1.6) / math.sqrt(1 + (f * k / cut) ** 4) for k in range(1, 15) if f * k < 12000); p = .5 + (v - 1) * .32 if kind != 'flute' else .5; y += np.stack((w * math.cos(p * math.pi / 2), w * math.sin(p * math.pi / 2)), 1)
    return y * env[:, None] * vel * {'pad': .1, 'strings': .09, 'flute': .25}[kind]

def tempo(land, bpm, marks):
    """So many beats up to the last chord that every cut can fall on one, if the tempo gives way a little between two cuts, as a conductor would do it. (how many, [(beat, second)] of the cuts it meets, how many it misses, the biggest change of tempo)"""
    best = None
    for n in range(2, 2000):
        b = n / land; far = max(0, bpm[0] / 60 / b - 1, b * 60 / bpm[1] - 1); way = [(0, 0.)]; bad = missed = most = 0
        if b * 60 > bpm[1] * 1.5 and best: break
        for m in sorted(marks) + [land]:
            k = n if m == land else round(way[-1][0] + (m - way[-1][1]) * b); off = abs((k - way[-1][0]) / max(.01, (m - way[-1][1]) * b) - 1)
            if m < land and (off > .14 or k <= way[-1][0] or k >= n): bad += .3; missed += 1
            else: way.append((k, m)); bad += off + (off > .2); most = max(most, off)
        bad = bad / (len(marks) + 1) + (.15 * far if far < .12 else 1 + far)
        if not best or bad < best[0]: best = (bad, n, way, missed, most)
    return best[1:]
def bars(many, beats, cuts):
    """(first beat, how many) of every bar. A new one begins at each cut, so that the harmony changes with the picture; for that a bar may be longer or shorter than the others."""
    edges = [0]
    for c in sorted(cuts): c - edges[-1] >= 2 and many - c >= 2 and edges.append(c)
    out = []
    for a, b in zip(edges, edges[1:] + [many]): k = max(1, round((b - a) / beats)); at = [a + round((b - a) * i / k) for i in range(k + 1)]; out += [(x, y - x) for x, y in zip(at, at[1:])]
    return out

def compose(film, sec, part, marks, last):
    """One piece from its beginning to its last chord, in stereo. The theme is the same in every mood, so that it can come back changed. The last piece slows down into its end and closes, the others stop on a question."""
    mood = MOODS.get(part.get('mood', 'tender'))
    if not mood: raise Wrong(f'There is no mood "{part["mood"]}". There are: {" ".join(MOODS)}')
    beats = part.get('beats', mood['beats']); land = part['land']; many, way, missed, most = tempo(land, part.get('bpm') and [part['bpm']] * 2 or mood['bpm'], marks); q = land / many; bpm = 60 / q; root = KEYS.get(film.get('key', 'D'), 2) + 48; scale = SCALE[part.get('scale', mood['scale'])]; r = rng(film['title'], 'theme'); h = rng(film['title'], part.get('mood'), 'hands')
    cuts = {k for k, _ in way[1:-1]}; plan = bars(many, beats, cuts) + [(many, 0)]; n = len(plan) - 1
    if last and way[-2][0] < many - 4: way.insert(-1, (many - 2, land - 2.25 * q))        # slower into the end
    second = lambda b: float(np.interp(b, *zip(*way))) + max(0, b - many) * q
    lift = [0]; note = lambda deg, up=0: root + 12 * up + scale[int(deg) % 7] + 12 * (int(deg) // 7) + (lift[0] if int(deg) % 7 == 6 else 0); seq = [mood['chords'][i % len(mood['chords'])] for i in range(n)]; opens = part.get('open', not last); events = []
    if n > 1: seq[-1] = 4 if mood['scale'] in ('major', 'minor') and not opens else 3 if seq[-1] == 4 else seq[-1]
    seq.append(4 if opens and n > 1 else 0); add = lambda at, midi, long, vel, kind, pan=.5: events.append((max(0, second(at) + (h.normal(0, .006) if 0 < at < many else 0)), midi, long * q, vel * (1.25 if at in cuts else 1), kind, pan))
    if film.get('motif'): theme = [tuple(m) for m in film['motif']]
    else: theme = [(int(d), l) for d, l in zip(np.cumsum([r.choice([4, 2, 7]), *r.choice([-1, 1, -2, 2, 1, -1, 3], 3)]), [[1.5, .5, 1, 1], [1, 1, .5, 1.5], [2, .5, .5, 1], [1, .5, .5, 2]][r.integers(4)])]
    def fit(cell, full):
        """The same rhythm in a bar of another length, in halves of a beat, and the last note takes the rest."""
        k = full / sum(l for _, l in cell); out = [(d, max(.5, round(l * k * 2) / 2)) for d, l in cell]; return out[:-1] + [(out[-1][0], max(.5, full - sum(l for _, l in out[:-1])))]
    prev = [note(4), note(0, 1), note(2, 1)]; layers = part.get('layers', mood['layers']); lead = part.get('lead', mood['lead'])
    for i, (c, (at, full)) in enumerate(zip(seq, plan)):
        lift[0] = int(c == 4 and mood['scale'] == 'minor'); end = i == n; long = full if not end else max(1, (sec - land) / q); want = [c, c + 2, c + 4] + ([c + 8] if mood['scale'] in ('lydian', 'dorian') else []); voices = [min((note(d, o) for o in (0, 1, 2)), key=lambda m, p=p: abs(m - p)) for d, p in zip(want, prev + [note(8, 1)])]; prev = voices[:3]; build_up = .75 + .25 * i / max(1, n)
        low = note(c, -1 if note(c) > 50 else 0)
        if end: [add(at, m, long * .8, .5, 'pad') for m in voices]; add(at, low, long, .7, 'bass')
        for k in layers:
            if k in ('pad', 'strings') and not end: [add(at, m, long * 1.02, (.75 if k == 'pad' else .6) * build_up, k) for m in voices]
            if k == 'high' and i % 2 == 0: add(at, note(c + 4, 2), long * 1.8, .22, 'flute')
            if k == 'low': add(at, low, long * .95, .55 * build_up, 'felt')
            if k == 'bass' and not end: add(at, low, long * .55, .55 * build_up, 'bass'); full > 2 and add(at + (full + 1) // 2, note(c + 4, -1 if note(c + 4) > 50 else 0), long * .4, .4 * build_up, 'bass')
            if k == 'arp':
                pat = [low, voices[0], voices[1], voices[2], voices[1], voices[0]] if beats == 3 else [low, voices[0], voices[1], voices[2], voices[1] + 12, voices[2], voices[1], voices[0]]
                [add(at + j * (.25 if end else .5), m, (long if end else 1.2), (.42 if j else .55) * build_up * h.uniform(.85, 1.05), 'felt', .4) for j, m in enumerate(pat[:4] if end else (pat * 3)[:full * 2])]
            if k in ('oompah', 'offbeat'): [add(at + b, low if b % 2 == 0 else m, .4, .6 if b % 2 == 0 else .3, 'pizz', .42) for b in range(full if not end else 1) if k == 'oompah' or b % 2 or end for m in ([low] if b % 2 == 0 else voices)]
            if k == 'bassline': [add(at + b, note(c + d, -1), .45, .6, 'pizz', .5) for b, d in [(0, 0), (1, 4), (2, 2), (3, 4), (3.5, 3), (4, 0), (5, 4)][:None if not end else 1] if b < full or end]
            if k == 'pulse': [add(at + b * .5, low, .3, (.5 if b % 2 == 0 else .3) * build_up, 'pizz', .5) for b in range(full * 2 if not end else 1)]
            if k == 'shaker' and not end: [add(at + b * .5, 0, .1, .5 if b % 2 else .25, 'shaker', .65) for b in range(full * 2)]
        if not lead or (mood.get('rare') and i % 2) or (part.get('wait') and i < part['wait']): continue
        up = (1 if note(0, 1) >= 60 else 2) + (mood['scale'] not in ('minor', 'phrygian'))
        if end: add(at, note(0 if not opens else c + 2, up), long, .6, lead, .55); opens or add(at + .5, note(7, up), long, .3, 'celesta', .6); continue
        chord = [d + 7 * o for d in want[:3] for o in (-1, 0, 1)]; x = at; answer = i % 4 == 3 or (i == n - 1 and n > 2); cell = fit(theme if i % 4 != 1 else [(d + (1 if j else 0), l) for j, (d, l) in enumerate(theme)], full); cell = fit([(cell[0][0], 1), (cell[-1][0] + 1, 1)], full) if answer else cell
        for j, (d, l) in enumerate(cell):
            if x >= at + full - .01: break
            d = min(chord, key=lambda e: abs(e - d)) if j == 0 or l >= 1 else d; add(x, note(d, up), l * 1.05, (.62 + .12 * math.sin(math.pi * (i % 4 + j / len(cell)) / 4)) * h.uniform(.93, 1.05), mood.get('reply', lead) if answer and 'lead' not in part else lead, .56); x += l
    y = np.zeros((N(sec + 4), 2)); kept = {}
    for at, midi, long, vel, kind, pan in events:
        k = (kind, midi, round(long, 2), round(vel, 1)); i = int(at * SR)
        if k not in kept:
            if kind == 'shaker': m = N(.07); kept[k] = noise(m, 5000, 12000, rng(at)) * np.sin(np.pi * np.linspace(0, 1, m)) ** 2 * .03 * k[3]
            else: kept[k] = play(kind, midi, max(.05, k[2]), max(.1, k[3]))
        x = kept[k] * vel / max(.1, k[3]); x = x if x.ndim == 2 else np.stack((x * math.cos(pan * math.pi / 2), x * math.sin(pan * math.pi / 2)), 1) * 1.41; x = x[:max(0, len(y) - i)]; y[i:i + len(x)] += x
    fade = min(N(part.get('fade', 1.2 if last else .5)), N(sec)); n = N(sec); y[n - fade:n] *= np.linspace(1, 0, fade)[:, None] ** 1.5; y[n:] = 0; return y, f'{bpm:.0f} a minute, {many} beats, {len(plan)} chords' + f', {len(cuts)} of {len(cuts) + missed} cuts on a beat' * bool(marks) + (f' (the tempo gives way by {most:.0%})' if most > .02 else '')

def space(y, kind):
    """The air of a place: outside almost none, a room short, a hall long."""
    long, wet, dull = {'outside': (.35, .05, 3000), 'room': (.45, .14, 5000), 'big': (1.5, .22, 4200), 'hall': (2.6, .3, 5200), 'cave': (3.2, .4, 2600)}.get(kind, (.45, .14, 5000)); n = N(long * 1.2); t = T(n); out = np.zeros((len(y) + n, 2)); m = 1 << (len(out) - 1).bit_length()
    for c in (0, 1): r = rng(kind, c); ir = noise(n, 160, dull, r, 1) * np.exp(-6.9 * t / long) * np.clip(t / .012, 0, 1); ir /= math.sqrt((ir ** 2).sum()); out[:, c] = np.fft.irfft(np.fft.rfft(y[:, c], m) * np.fft.rfft(ir, m), m)[:len(out)]
    out *= wet; out[:len(y)] += y; return out[:len(y)]

def wav(f, y=None):
    """Reads any sound file as stereo at 48 kHz, or writes one."""
    if y is None:
        p = subprocess.run(['ffmpeg', '-v', 'error', '-i', f, '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-'], capture_output=True, stdin=subprocess.DEVNULL)
        if p.returncode: raise Wrong(f'The sound {f} cannot be read: {p.stderr.decode().strip()[:200]}')
        return np.frombuffer(p.stdout, 'f4').reshape(-1, 2).astype(float)
    os.makedirs(os.path.dirname(f), exist_ok=True); subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-i', '-', '-c:a', 'pcm_s24le', f], input=y.astype('f4').tobytes(), check=True); return f
def db(x): return 10 ** (x / 20)

MAKERS = dict(step=step, whoosh=whoosh, thud=thud, pop=pop, boing=boing, sparkle=sparkle, chime=chime, click=click, rustle=rustle, creak=creak, splash=splash, drip=drip, beat=beat, rise=rise, boom=boom, crack=crack)
LEVEL = dict(step=-22, whoosh=-20, thud=-15, pop=-20, boing=-19, sparkle=-24, chime=-21, click=-27, rustle=-29, creak=-24, splash=-18, drip=-27, beat=-21, rise=-20, boom=-13, crack=-23,        # as heard() measures it. Speech has -15, music -27
    scream=-14, roar=-14, laugh=-18, yay=-18, giggle=-20, growl=-21, sigh=-25, gasp=-22, yawn=-21, snore=-25, whimper=-23, mutter=-17)

def plain(line): return line['text'].replace('*', '')        # *this* word matters: for the mouth and the brows, not for the eye
def speak(d, film, s, i, line):
    """The sound of a spoken line: a file somebody recorded, the voice program that film.json names in "speak", or none."""
    own = [f for f in glob.glob(f'{d}/sound/lines/{s["id"]}-{i + 1}.*') if not f.endswith('.txt')]
    if own: return own[0]
    how = film.get('speak') or (__import__('shutil').which('espeak-ng') and ['espeak-ng', '-w', '{out}', '--', '{text}']); v = film['cast'].get(line.get('who'), {}).get('voice', {}); mutter = line.get('voice') == 'mutter' or v.get('mutter')
    if not how and not mutter: return None
    out = f'{d}/sound/spoken/{digest([line["text"], line.get("who"), line.get("seconds"), v, "mutter" if mutter else how])}.wav'; os.makedirs(os.path.dirname(out), exist_ok=True)
    if mutter:        # a file like any other, or the mouth would not know of it
        if not os.path.exists(out): y, _ = say('mutter', seconds=line.get('seconds') or len(line['text'].split()) / 2.6 + .3, r=rng(line['text']), **throat(film, line.get('who'))); wav(out, np.stack((y, y), 1) * .5)
        return out
    a = [p.replace('{out}', out).replace('{text}', plain(line)).replace('{voice}', str(v.get('name', ''))) for p in how]
    if not os.path.exists(out) and (p := subprocess.run(a, input=plain(line), capture_output=True, text=True)).returncode: raise Wrong(f'The voice program did not work: {p.stderr.strip()[:200]}')
    return out
def throat(film, who):
    """What a character sounds like: from film.json, or from how tall it is."""
    i = film['cast'].get(who, {}); v = i.get('voice', {}); h = max(.1, float(i.get('height', 1.6))); return dict(pitch=v.get('pitch', min(620, 150 * (1.75 / h) ** .62)), size=v.get('size', max(.38, min(1.2, (h / 1.75) ** .35))))

def sound(d):
    """Everything one hears, as one file per layer in sound/ and all of it in sound/mix.wav, which cut brings to its loudness."""
    film = load(d); line, total = timeline(film); fps = film['fps']; end = total / fps; n = N(end) + N(.5); L = {k: np.zeros((n, 2)) for k in ('steps and things', 'places', 'music', 'voices')}; note = []; spoken = []; root = KEYS.get(film.get('key', 'D'), 2); mood = (film['music'] or [{}])[0].get('mood', 'tender'); degrees = SCALE[MOODS.get(mood, MOODS['tender'])['scale']]; scale = [m for m in range(60, 96) if (m - root) % 12 in degrees and (m - root) % 12 not in (5, 11, 6)]
    def put(y, t, pan=.5, gain=0, layer='steps and things'):
        i = int(round(t * SR)); y = y if y.ndim == 2 else np.stack((y * math.cos(pan * math.pi / 2), y * math.sin(pan * math.pi / 2)), 1) * 1.41; j = max(0, -i); y = y[j:j + max(0, n - max(i, 0))]; i = max(0, i); L[layer][i:i + len(y)] += y * db(gain)
    spaces = {}; marks = []; heard_at = []
    for l, s in zip(line, film['shots']):
        begin = l['at'] / fps - l['head'] / fps; made = read(f'{d}/cues/{s["id"]}.json', {}); stage = film['sets'].get(s.get('set'), {}); cues = made.get('cues', []) + [dict(c, _json=1) for c in s.get('sound', [])]; marks.append(l['at'] / fps); watch = made.get('watch', {}); tall = made.get('height', {})
        for k, c in enumerate(cues):
            c = dict(c); kind = c.pop('do', None); t = float(c.pop('at', 0)); who = c.pop('where', c.pop('who', None)) if not isinstance(c.get('where'), list) else None; at = begin + t; x, far = c.pop('x', None), c.pop('far', None); who_ = c.get('who') or who
            if watch.get(who) and x is None: w = min(watch[who], key=lambda w: abs(w[0] - 1 - t * fps)); x, far = w[1], w[4]
            pan = .5 + .32 * max(-1, min(1, (x if x is not None else .5) * 2 - 1)); near = 0 if far is None else max(-14, min(3, -6 * math.log2(max(.2, far) / 3.5) * .55)); r = rng(film['title'], s['id'], k, kind); gain = c.pop('db', 0) + near
            if c.get('hit'): marks.append(at)
            weight = c.pop('weight', None) or max(.05, (float(tall.get(who_, film['cast'].get(who_, {}).get('height', 1.6) if who_ else 1.6)) / 1.75) ** 2)
            if c.get('file'): y, sync = wav(f'{d}/{c["file"]}'), 0; level = 0; heard_at.append((at, s['id'], c['file'], 'steps and things'))
            elif kind in SAYS or kind in ('giggle', 'laugh', 'mutter'): v = {**throat(film, who_), **{k: c[k] for k in ('pitch', 'size', 'seconds') if k in c}}; y, _ = say(kind, r=r, **v); put(y, at, pan, LEVEL.get(kind, -19) - heard(y) + gain, 'voices'); heard_at.append((at + len(y) / SR * .4, s['id'], kind, 'voices')); continue
            elif kind in MAKERS: y, sync = MAKERS[kind](r=r, scale=scale, weight=weight, **{a: b for a, b in c.items() if a not in ('scale', 'weight', 'who', 'hit')}); level = LEVEL[kind] - heard(y) + (4 * math.log2(max(.3, c.get('hard', 1))) + 1.5 * math.log2(weight) if kind == 'step' else 0); heard_at.append((at, s['id'], kind, 'steps and things'))
            else: raise Wrong(f'Shot {s["id"]}: there is no sound "{kind}". There are: {" ".join(MAKERS)}, voices {" ".join(SAYS)} giggle laugh mutter, or "file"')
            spaces.setdefault(c.get('space') or stage.get('space', 'outside' if stage.get('bed') in ('wind', 'night', 'forest', 'rain', 'sea', 'city') else 'room'), []).append((y, at - sync, pan, level + gain))
        for i, say_ in enumerate(s.get('lines', [])):
            t = begin + float(say_.get('at', 0)); f = speak(d, film, s, i, say_); words = max(1, len(say_['text'].split())); dur = say_.get('seconds') or words / 2.6 + .3
            if f: y = wav(f); dur = len(y) / SR; put(y, t, .5, -15 - heard(y.mean(1)) + say_.get('db', 0), 'voices'); heard_at.append((t + dur / 3, s['id'], 'line', 'voices'))
            spoken.append(dict(start=round(t, 3), end=round(max(t + dur + .25, t + 1.0), 3), text=plain(say_), who=say_.get('who')))
    # places: the same place goes on over a cut, another one comes in with "lead" seconds before it (J) or stays "tail" seconds after it (L)
    runs = []
    for l, s in zip(line, film['shots']):
        b = s.get('bed', film['sets'].get(s.get('set'), {}).get('bed')); a, z = l['at'] / fps - s.get('lead', 0), (l['at'] + l['frames']) / fps + s.get('tail', 0); g = s.get('bed_db', 0)
        if b and runs and runs[-1][0] == b and runs[-1][3] == g and a <= runs[-1][2] + .3: runs[-1][2] = z
        elif b: runs.append([b, a, z, g])
    for b, a, z, g in runs:
        a, z = max(0, a - .06), min(end, z + .06); m = N(z - a); path = f'{d}/{b}'; y = wav(path) if os.path.isfile(path) else None
        if y is not None: y = np.tile(y, (m // len(y) + 1, 1))[:m] / (np.sqrt((y ** 2).mean()) + 1e-9)
        else:        # long ones out of pieces of 20 s that flow into each other
            y = np.zeros((m, 2)); over = N(1.5)
            for i in range(0, m, N(18.5)):
                q = bed(b, min(20, (m - i) / SR + .1), rng(b, i))[:m - i]
                if i: q[:over] *= np.linspace(0, 1, over)[:len(q), None] ** .5
                if i + N(20) < m: q[-over:] *= np.linspace(1, 0, over)[:, None] ** .5
                y[i:i + len(q)] += q
        k = min(N(.12 if a > .1 else .5), m // 2); y[:k] *= np.linspace(0, 1, k)[:, None]; k = min(N(.12 if z < end - .1 else .6), m // 2); y[-k:] *= np.linspace(1, 0, k)[:, None]; put(y, a, .5, {'rain': -33, 'sea': -33, 'wind': -35, 'fire': -33}.get(b, -39) + g, 'places')
    # music
    tempi = []
    for i, p in enumerate(film['music']):
        a, z = when(film, p.get('from', 0)), when(film, p.get('to', 'end')); last = i == len(film['music']) - 1
        if z - a < 1: raise Wrong(f'The music from {p.get("from")} to {p.get("to")} is shorter than a second')
        if p.get('file'): y = wav(f'{d}/{p["file"]}')[N(p.get('skip', 0)):][:N(z - a)]; k = min(N(p.get('fade', 1.2)), len(y)); y[-k:] *= np.linspace(1, 0, k)[:, None]
        else:
            land = when(film, p['land']) - a if p.get('land') is not None else z - a - (min(2.5, (z - a) * .3) if last else min(.6, (z - a) * .2)); near = sorted({round(m - a, 3) for m in marks if a + .1 < m < a + land - .05}); y, how = compose(film, z - a, {**p, 'land': land}, near, last); tempi.append(f'{p.get("mood", "tender")} {how}, last chord at {a + land:.2f} s')
        put(y, a, .5, -27 - heard(y.mean(1), min(3, len(y) / SR)) + p.get('db', 0), 'music')
    for k, l in spaces.items():
        keep = L['steps and things']; L['steps and things'] = np.zeros((n, 2)); [put(*x) for x in l]; L['steps and things'] = keep + space(L['steps and things'], k)
    L['music'] = space(L['music'], 'hall') if any(not p.get('file') for p in film['music']) else L['music']; L['voices'] = space(L['voices'], film.get('voice_space', 'room'))
    for l in ('voices', 'steps and things'): L[l] = .63 * np.tanh(L[l] / .63)        # a crack has peaks far above its loudness, and the limiter would press everything else down with them
    # speech pushes the music down by 9 dB and the places by 5, a step or a thing the music by 4: fast down and slowly up
    hop = 480
    for by, floor, back, down in (('voices', -34, .975, dict(music=9, places=5)), ('steps and things', -40, .95, dict(music=4))):
        env = np.zeros(n // hop + 1); g = 0
        for i in range(len(env)): x = L[by][i * hop:(i + 6) * hop]; g = g + (1 - g) * .3 if len(x) and np.abs(x).max() > db(floor) else g * back; env[i] = g        # it hears 50 ms ahead, so that the first sound is not swallowed
        env = np.interp(np.arange(n), np.arange(len(env)) * hop, env)[:, None]
        for l, much in down.items(): L[l] = L[l] * db(-much * env)
    third = 100 * 2 ** (np.arange(22) / 3); parts = lambda y, t: (p := np.abs(np.fft.rfft((q := y[N(t) - 9:N(t) + N(.1)].mean(1)) * np.hanning(len(q)), 9600)) ** 2, [p[int(a / 5):int(a * 1.26 / 5) + 1].sum() + 1e-12 for a in third])[1]; lost = []
    for t, id, kind, own in heard_at:        # heard is what stands out somewhere in the thirds of an octave
        if .01 < t < end - .1 and max(10 * math.log10(a / b) for a, b in zip(parts(L[own], t), parts(sum(y for l, y in L.items() if l != own), t))) < 4: lost.append(f'{id}: one hardly hears the {kind} at {t:.1f} s of the film')
    k = N(end); mix = sum(L.values())[:k]; f = min(N(.05), k); mix[-f:] *= np.linspace(1, 0, f)[:, None]
    for name, y in L.items(): wav(f'{d}/sound/{name}.wav', y[:k])
    wav(f'{d}/sound/mix.wav', mix); write(f'{d}/sound/sound.json', dict(spoken=spoken, tempo=tempi, lost=lost, loud={a: round(20 * math.log10(np.sqrt((y ** 2).mean()) + 1e-9), 1) for a, y in L.items()})); return tempi


# ---------------------------------------------------------------- called by cut

def main(a):
    do, d, *a = a
    if do == 'sound': print('\n'.join(sound(d)))
    elif do == 'card': film = load(d); card(d, film, a[0], [int(v) for v in a[1].split('x')], json.loads(a[2]))
    elif do == 'shot':
        id, stage, until, only = a; t = time.time(); how = build(d, id); print(f'{id} {how}', flush=True); n = frames(d, id, stage, json.loads(only), float(until) or None) if stage != 'build' else 0; print(f'{id} {n} frames in {time.time() - t:.0f} s', flush=True)
    elif do == 'again': build(d, a[0], again=True)

if __name__ == '__main__' and ('--' in sys.argv or not bpy):
    try:
        if bpy: turn = Turn()
        main(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:])
    except Wrong as e: print(f'WRONG {e}'); sys.stdout.flush(); os._exit(3)
    except Others: sys.stdout.flush(); os._exit(6)
    except Exception as e:
        import traceback; traceback.print_exc(); t = traceback.extract_tb(e.__traceback__); t = [x for x in t if not x.filename.startswith(KIT) and '<' not in x.filename and 'runpy' not in x.filename][-1:] + [x for x in t[-1:] if '<' not in x.filename]
        print(f'WRONG {type(e).__name__}: {" ".join(str(e).split())}. ' + ', then '.join(f'{os.path.basename(x.filename)} line {x.lineno}' + (f': {x.line[:140]}' if i == 0 else '') for i, x in enumerate(t))); sys.stdout.flush(); os._exit(4)
