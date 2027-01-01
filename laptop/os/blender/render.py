"""Does the work of `blend render`, in a Blender without a window. How far it is and how it ended goes into job.json, beside the copy of the scene."""
import bpy, contextlib, json, os, re, shutil, subprocess, sys, time

sys.path.insert(0, os.path.dirname(__file__)); from bridge import physics, turn
D = sys.argv[-1]; J = json.load(open(f'{D}/job.json')); A, B = J['frames']; OUT = J['out']; FILM = OUT.lower().endswith('.mp4')
def note(**k):
    J.update(k)
    with open(f'{D}/job.json.new', 'w') as f: json.dump(J, f)
    os.replace(f'{D}/job.json.new', f'{D}/job.json')
def device():
    """The fastest that Cycles can use here. OptiX and CUDA are the same chip, OptiX with its ray tracing cores."""
    p = bpy.context.preferences.addons['cycles'].preferences
    for t in ('OPTIX', 'CUDA', 'HIP', 'ONEAPI'):
        try: p.compute_device_type = t; p.refresh_devices()
        except (TypeError, ValueError): continue        # not in this Blender
        if any(d.type == t for d in p.devices):
            for d in p.devices: d.use = d.type == t
            return t
    return 'CPU'
def whole(f):
    """On a full disk Blender writes cut films and empty pictures, and goes on without a word."""
    if FILM: return not subprocess.run(['ffprobe', '-v', 'error', f]).returncode
    with contextlib.suppress(OSError), open(f, 'rb') as p: p.seek(-8, 2); return p.read(4) == b'IEND'

def main():
    turn(waits=lambda: note(how='Waits until another render is done'))
    s = bpy.context.scene; r = s.render; i = r.image_settings; at = 0; first = s.frame_start
    if J['engine']: r.engine = {'eevee': 'BLENDER_EEVEE', 'cycles': 'CYCLES'}[J['engine']]
    k = r.resolution_percentage / (200 if J['draft'] else 100); w, h = J['size'] or (int(r.resolution_x * k), int(r.resolution_y * k))
    r.resolution_x, r.resolution_y, r.resolution_percentage = w - w % 2 * FILM, h - h % 2 * FILM, 100        # H.264 knows even sizes only
    r.use_border = r.use_stamp = r.use_placeholder = r.use_multiview = False; r.use_overwrite = True; s.frame_start, s.frame_end, s.frame_step = A, B, 1; how = r.engine.replace('BLENDER_', '').capitalize()
    if r.engine == 'CYCLES': s.cycles.samples = J['samples'] or (min(s.cycles.samples, 32) if J['draft'] else s.cycles.samples); t = device(); s.cycles.device = 'CPU' if t == 'CPU' else 'GPU'; s.cycles.denoising_use_gpu = t != 'CPU'; how += f' on {t}, {s.cycles.samples} samples'
    if r.engine == 'BLENDER_EEVEE': s.eevee.taa_render_samples = J['samples'] or (min(s.eevee.taa_render_samples, 16) if J['draft'] else s.eevee.taa_render_samples); how += f', {s.eevee.taa_render_samples} samples'
    if FILM:
        i.media_type = 'VIDEO'; i.file_format = 'FFMPEG'; i.color_mode = 'RGB'; i.color_depth = '8'; f = r.ffmpeg; f.format = 'MPEG4'; f.codec = 'H264'; f.use_lossless_output = False; f.constant_rate_factor = 'HIGH'; f.audio_codec = 'AAC' if bpy.data.sounds else 'NONE'; r.filepath = f'{D}/film.mp4'
    else: i.media_type = 'IMAGE'; i.file_format = 'PNG'; r.filepath = OUT if A == B else OUT[:-4] + '-####.png'
    for g in bpy.data.node_groups:
        for n in g.nodes:
            if n.type == 'OUTPUT_FILE' and n.directory.startswith('//'): n.directory = os.path.join(J['home'], n.directory[2:])        # beside the person's file, not beside the copy
    note(how=f'{how}, {r.resolution_x}x{r.resolution_y}', begun=time.time(), done=0)

    def written(*_): nonlocal at; at += 1; note(done=at)
    def within(text, *_):
        m = re.search(r'Sample (\d+)/(\d+)', str(text))
        if m: note(done=at + int(m[1]) / int(m[2]))
    bpy.app.handlers.render_write.append(written); bpy.app.handlers.render_stats.append(within)
    if physics(s):
        for f in range(first, B + 1): s.frame_set(f)        # all of it first: while it renders, Blender only looks up what is known
    s.frame_set(A); bpy.ops.render.render(write_still=True) if A == B and not FILM else bpy.ops.render.render(animation=True)
    files = [r.filepath] if FILM or A == B else [f'{OUT[:-4]}-{n:04}.png' for n in range(A, B + 1)]; good = len([*filter(whole, files)])
    if good < len(files): raise RuntimeError(('The film' if FILM else f'{len(files) - good} of {len(files)} pictures') + ' could not be written whole. Is the disk full?')
    if FILM:
        files = [OUT]; ready = f'{D}/ready.mp4'; os.rename(f'{D}/film.mp4', ready)
        try: os.makedirs(os.path.dirname(OUT), exist_ok=True); shutil.copyfile(ready, OUT + '.new'); os.replace(OUT + '.new', OUT); os.unlink(ready)
        except OSError as e:
            with contextlib.suppress(OSError): os.unlink(OUT + '.new')
            raise RuntimeError(f'The film is ready, but could not be put into {os.path.dirname(OUT)} ({e.strerror}). It is here: {ready}')
    if bpy.app.autoexec_fail: J['how'] += f'. Without what this file may not run by itself: {bpy.app.autoexec_fail_message}'
    note(done=at, made=files[0] if len(files) == 1 else f'{files[0]} to {files[-1]}', bytes=sum(map(os.path.getsize, files)), ended=time.time())

bad = ''
try: main()
except Exception as e: bad = str(e).strip().removeprefix('Error: ') or type(e).__name__
for f in 'scene.blend', 'film.mp4':        # before the last note, which may need the room
    with contextlib.suppress(FileNotFoundError): os.unlink(f'{D}/{f}')
if bad: note(ended=time.time(), error=bad)
