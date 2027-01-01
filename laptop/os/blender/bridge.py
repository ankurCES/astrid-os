"""Lets the command `blend` work in this Blender, through a socket that only the person can open. `blender` loads it. Without a window it only makes renders take turns.

One request per connection, as JSON, ended by closing that direction. One answer: {"error": "a sentence"} or what the function below returns."""
import ast, atexit, bpy, contextlib, fcntl, io, json, linecache, math, operator, os, re, select, signal, socket, time, traceback

RUN = os.environ.get('XDG_RUNTIME_DIR') or f'/run/user/{os.getuid()}'; SOCK = f'{RUN}/astrid/blender-{os.getpid()}.sock'

class Sorry(Exception): """a sentence for the person"""
class Stopped(BaseException): """not an Exception, so that `except Exception` in a loop does not swallow it"""

def windows(): return bpy.context.window_manager.windows
def view():
    """As if the pointer were over the 3D view. Most of bpy.ops refuses to work without a place."""
    w, a = max(((w, a) for w in windows() for a in w.screen.areas), key=lambda p: (p[1].type == 'VIEW_3D', p[1].width * p[1].height))
    return bpy.context.temp_override(window=w, area=a, region=next(r for r in a.regions if r.type == 'WINDOW'))

@contextlib.contextmanager
def limit(conn, seconds):
    """All this happens on the thread that draws the window: a loop without end would freeze it, and the person's work with it. So a clock ends it, when the time is up or nobody waits for the answer any more."""
    gone = select.poll(); gone.register(conn, 0); end = time.monotonic() + seconds
    def tick(*_):
        if time.monotonic() > end: raise Stopped(f'Stopped after {seconds} seconds')
        if gone.poll(0): raise Stopped('Stopped: nobody waits for it any more')
    old = signal.signal(signal.SIGALRM, tick); signal.siginterrupt(signal.SIGALRM, False); signal.setitimer(signal.ITIMER_REAL, 1, 1)
    try: yield tick        # to be asked between two steps as well: Blender swallows what is raised inside its own calls
    finally: signal.setitimer(signal.ITIMER_REAL, 0); signal.signal(signal.SIGALRM, old or signal.SIG_DFL)

def fixed(v): return v if isinstance(v, (str, int, float)) else tuple(v)        # a color or a place would change under our hands
@contextlib.contextmanager
def put(*changes):
    """Settings for a moment: (thing, name, value). They go back in the same order, as a file format can only be set after its kind."""
    old = [(o, n, fixed(getattr(o, n))) for o, n, _ in changes]
    try:
        for o, n, v in changes: setattr(o, n, v)
        yield
    finally:
        for o, n, v in old: setattr(o, n, v)

@contextlib.contextmanager
def posed(s):
    """Other frames for a moment. A pose without a key is lost as soon as the frame changes, so all that is animated goes back to where the person had it."""
    old = []; at = s.frame_current, s.frame_subframe
    for i in (j for i in bpy.data.all_ids for j in (i, getattr(i, 'node_tree', None))):        # the nodes of a material are not in the list
        a = getattr(i, 'animation_data', None); used = [(a.action, a.action_slot), *((s.action, s.action_slot) for t in a.nla_tracks for s in t.strips)] if a else []
        for path in {c.data_path for act, slot in used if act and slot for l in act.layers for s in l.strips if (b := s.channelbag(slot)) for c in b.fcurves}:
            with contextlib.suppress(Exception):        # keys of something that is gone
                where, name, own = re.fullmatch(r'(.*?)\.?(?:(\w+)|\["((?:[^"\\]|\\.)*)"\])', path).groups(); o = i.path_resolve(where) if where else i
                get, put_, name = (getattr, setattr, name) if name else (operator.getitem, operator.setitem, own); old.append((o, name, fixed(get(o, name)), get, put_))
    try: yield
    finally:
        s.frame_set(at[0], subframe=at[1])
        for o, n, v, get, put_ in old:
            with contextlib.suppress(Exception): fixed(get(o, n)) == v or put_(o, n, v)

def run(q, conn):
    name, code = q['name'], q['code']; out = io.StringIO(); ok = True
    linecache.cache[name] = len(code), None, code.splitlines(True), name        # for the lines in a traceback, also of code that is in no file
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            space = {'__name__': '__main__', '__file__': name, 'bpy': bpy}; steps = ast.parse(code, name).body
            with limit(conn, q['seconds']) as check:
                for step in steps:
                    check()
                    with view(): exec(compile(ast.Module([step], []), name, 'exec'), space)        # one by one, as the place is lost when a step loads a file
        except SystemExit as e: ok = e.code in (None, 0); ok or print(e.code)
        except BaseException as e: ok = False; t = traceback.TracebackException.from_exception(e); t.stack[:] = [f for f in t.stack if f.filename != __file__]; print(*t.format(), sep='', end='')
    undo.append(f'Astrid: {os.path.basename(name)}')        # also after an error, as half of it may be done
    return {'ok': ok, 'out': out.getvalue()}

def painted(): return [i.name for i in bpy.data.images if i.is_dirty]        # Blender does not count them as a change of the file
def state(*_):
    bpy.context.view_layer.update(); s = bpy.context.scene; r = s.render; f = bpy.data.filepath; o = bpy.context.view_layer.objects.active; L = 30; p = painted()
    def moves(o): return any(i and i.animation_data and (i.animation_data.action or i.animation_data.nla_tracks or i.animation_data.drivers) for i in (o, o.data, getattr(o.data, 'shape_keys', None)))
    def line(o): return f'  {o.name} ({", ".join([o.type.lower().replace("_", " "), *["animated"] * moves(o), *["hidden in renders"] * o.hide_render])}) at {", ".join(f"{v:.2f}" for v in o.matrix_world.translation)}'
    samples = s.cycles.samples if r.engine == 'CYCLES' else s.eevee.taa_render_samples if r.engine == 'BLENDER_EEVEE' else 0
    return {'file': f, 'frames': [s.frame_start, s.frame_end], 'now': s.frame_current, 'text': '\n'.join([
        f'Blender {os.getpid()}: {f or "a new file without a name"}, {"with changes that are not saved" if bpy.data.is_dirty or p else "nothing to save"}' + f'. Painted: {", ".join(p)}' * bool(p),
        f'Frames {s.frame_start} to {s.frame_end} at {r.fps / r.fps_base:g} per second, {(s.frame_end - s.frame_start + 1) * r.fps_base / r.fps:.1f} s. Now at {s.frame_current}',
        f'{r.engine.replace("BLENDER_", "").capitalize()}, {r.resolution_x}x{r.resolution_y}' + f' at {r.resolution_percentage}%' * (r.resolution_percentage != 100) + f', {samples} samples' * bool(samples),
        f'Camera: {s.camera.name if s.camera else "none"}. Mode: {bpy.context.mode.lower().replace("_", " ")}' + (f', active: {o.name}' if o else ''),
        *[f'Blocked, as this file is not trusted: {bpy.app.autoexec_fail_message}'] * bpy.app.autoexec_fail,
        f'Objects: {len(s.objects)}', *map(line, s.objects[:L]), *[f'  and {len(s.objects) - L} more'] * (len(s.objects) > L)])}

def open_(q, _):
    if bpy.data.is_dirty or painted(): raise Sorry('The open file has changes that are not saved. Save them first: blend save, or blend save FILE.blend if it has no name yet')
    bpy.ops.wm.open_mainfile(filepath=q['file'], use_scripts=bpy.context.preferences.filepaths.use_scripts_auto_execute)        # left out, it would trust this file because the person trusted the one before
def save(q, _):
    now = bpy.data.filepath; f = q['file'] or now
    if not f: raise Sorry('This file has no name yet. Give it one: blend save FILE.blend')
    if os.path.exists(f) and f != now and not q['force']: raise Sorry(f'{f} exists already and is not the open file. Take another name, or --force to replace it')
    for n in painted(): bpy.data.images[n].pack()        # into the .blend: their own files may be photos of the person
    bpy.ops.wm.save_as_mainfile(filepath=f); return {'file': f}

def filmable(s):
    if not (s.camera or any(m.camera for m in s.timeline_markers) or s.sequence_editor and s.sequence_editor.strips): raise Sorry('The scene has no camera. Add one and make it the scene\'s: bpy.context.scene.camera = OBJECT')
def copy(q, _):
    """For a render on its own, while the work here goes on."""
    filmable(bpy.context.scene); home, name = os.path.split(os.path.splitext(bpy.data.filepath)[0])
    if p := painted(): raise Sorry(f'{", ".join(p)}: painted, but not saved, so the render would show the picture as it was. First: blend save')
    bpy.ops.wm.save_as_mainfile(filepath=q['to'], copy=True); cache = f'{home}/blendcache_{name}'
    if name and os.path.isdir(cache): os.symlink(cache, f'{os.path.dirname(q["to"])}/blendcache_scene')        # physics that was baked to the disk is looked for beside the file
    return {'home': home}

def physics(s):
    """Whether the frames have to be gone through one after another. Pictures show only what was worked out that way."""
    return s.rigidbody_world or any(m.type in ('CLOTH', 'SOFT_BODY', 'PARTICLE_SYSTEM', 'DYNAMIC_PAINT', 'FLUID') or m.type == 'NODES' and m.bakes for o in s.objects for m in o.modifiers)
def look(q, conn):
    """Quick pictures with Eevee, also when the film will be made with Cycles."""
    s = bpy.context.scene; r = s.render; i = r.image_settings; filmable(s); n = q['sheet']; a, b = q['part'] or (s.frame_start, s.frame_end)
    frames = sorted({round(a + (b - a) * k / max(n - 1, 1)) for k in range(n)}) if n else [s.frame_current if q['frame'] is None else q['frame']]
    w, h = r.resolution_x * r.pixel_aspect_x, r.resolution_y * r.pixel_aspect_y; cols = min(len(frames), math.ceil(math.sqrt(len(frames) * h / w))); rows = math.ceil(len(frames) / cols)
    k = min((1284 / cols - 4) / w, (1284 / rows - 4) / h, 1); w, h = max(int(w * k), 4), max(int(h * k), 4)
    stamp = [(r, p, p in ('use_stamp', 'use_stamp_frame')) for p in dir(r) if p.startswith('use_stamp')] + [(r, 'stamp_font_size', max(12, h // 14)), (r, 'stamp_foreground', (1, 1, 1, 1)), (r, 'stamp_background', (0, 0, 0, .7))] if n else [(r, 'use_stamp', False)]
    x = bpy.data.images.get('Render Result'); slots = [(x.render_slots, 'active_index', len(x.render_slots) - 1)] if x else []        # what the person rendered last stays in its own slot
    moving = physics(s); files = []; writes = [(n, 'mute', True) for g in bpy.data.node_groups if g.type == 'COMPOSITING' for n in g.nodes if n.type == 'OUTPUT_FILE']        # or they go over what the person rendered
    try:
        with posed(s), put(*slots, *writes, (r, 'engine', r.engine if r.engine == 'BLENDER_WORKBENCH' else 'BLENDER_EEVEE'), (s.eevee, 'taa_render_samples', 16), (r, 'resolution_x', w), (r, 'resolution_y', h), (r, 'resolution_percentage', 100), (r, 'pixel_aspect_x', 1), (r, 'pixel_aspect_y', 1),
                (r, 'use_border', False), (r, 'use_multiview', False), (r, 'use_file_extension', True), (r, 'filepath', ''), (i, 'media_type', 'IMAGE'), (i, 'file_format', 'PNG'), (i, 'color_mode', 'RGB'), (i, 'color_depth', '8'), *stamp), limit(conn, q['seconds']) as check:
            last = s.frame_start
            for f in frames:
                if moving:
                    for g in range(last, f): check(); s.frame_set(g)
                check(); last = f; s.frame_set(f); r.filepath = f'{q["to"]}/{len(files):03}.png'; bpy.ops.render.render(write_still=True); files.append(r.filepath)
    except Stopped as e: raise Sorry(f'{e}, with {len(files)} of {len(frames)} pictures. Take fewer, or let it go on by itself: blend render OUT.mp4 --draft')
    return {'frames': frames, 'files': files, 'cols': cols}

def placed(f):
    def g(*a):
        with view(): return f(*a)
    return g
DO = {'run': run, 'open': placed(open_), 'state': placed(state), 'save': placed(save), 'copy': placed(copy), 'look': placed(look)}
undo = []
def tick():
    if undo:        # not at the end of the run: when that has loaded a file, Blender calls the file unchanged a moment later
        with contextlib.suppress(Exception), view(): bpy.ops.ed.undo_push(message=undo.pop())
    try: conn, _ = server.accept()
    except OSError: return .1
    with conn:
        try:
            conn.settimeout(2); q = json.loads(b''.join(iter(lambda: conn.recv(65536), b'')))
            if busy := [o.name for w in windows() for o in w.modal_operators]: raise Sorry(f'The person is in the middle of something in Blender ({busy[0]}). Try again when it is done')
            a = DO[q['do']](q, conn) or {}
        except Sorry as e: a = {'error': str(e)}
        except BaseException as e: a = {'error': str(e).strip().removeprefix('Error: ') or type(e).__name__}        # whatever it is: a timer that fails is never called again
        with contextlib.suppress(OSError): conn.settimeout(10); conn.sendall(json.dumps(a).encode())
    return 0

held = None
@bpy.app.handlers.persistent
def turn(*_, waits=lambda: print('Waits until another render is done', flush=True)):
    """Renders without a window go one after another, on whatever chip: with several at once NVIDIA's driver stood still until the computer was restarted (620.85), and the memory ran out. kit/film.py takes the same lock by itself, and says so with ASTRID_TURN."""
    global held
    if held or 'ASTRID_TURN' in os.environ or not os.path.isdir(RUN): return
    held = open(f'{RUN}/astrid-gpu.lock', 'a')
    try: fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError: waits(); fcntl.flock(held, fcntl.LOCK_EX)
@bpy.app.handlers.persistent
def turned(*_):
    global held
    if held: held.close(); held = None

if bpy.app.background: h = bpy.app.handlers; h.render_init.append(turn); h.render_complete.append(turned); h.render_cancel.append(turned)
else:
    os.makedirs(os.path.dirname(SOCK), mode=0o700, exist_ok=True)
    with contextlib.suppress(FileNotFoundError): os.unlink(SOCK)
    server = socket.socket(socket.AF_UNIX); mask = os.umask(0o177); server.bind(SOCK); os.umask(mask); server.listen(64); server.setblocking(False)
    atexit.register(lambda: os.path.exists(SOCK) and os.unlink(SOCK)); bpy.app.timers.register(tick, persistent=True)
    if os.environ.pop('ASTRID_OPENED', None):        # nobody is there to click the start picture away
        v = bpy.context.preferences.view; shown = v.show_splash; v.show_splash = False; bpy.app.use_userpref_skip_save_on_exit = True
        def back(): v.show_splash = shown; bpy.context.preferences.is_dirty = bpy.app.use_userpref_skip_save_on_exit = False
        bpy.app.timers.register(back, first_interval=1, persistent=True)
