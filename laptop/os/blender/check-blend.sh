#!/bin/bash
# Checks every command of `blend` for real, in a Blender of its own that it closes again. The desktop has to be running. Half a minute on NVIDIA, two on Intel
set -u; export XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR:-/run/user/$UID}; T=$(mktemp -d); cd "$T"; export BLENDER_USER_RESOURCES=$T/settings; mkdir settings; P=; J=~/.cache/astrid/renders; N="check-$$"
end() { chmod -R u+w "$T"; for n in film ray still stop kept; do systemctl --user stop "blend-render-$N-$n" 2>/dev/null; rm -rf "${J:?}/$N-$n"; done; [ -z "$P" ] || kill "$P" 2>/dev/null; rm -rf "$T"; }; trap end EXIT
bad() { echo "FAILED: $1"; echo "${2-}"; exit 1; }
# says CODE TEXT COMMAND...: it ends with this code, and this is in what it says
says() { local c=$1 t=$2 r e; shift 2; r=$(timeout 100 "$@" 2>&1); e=$?; [ $e = "$c" ] || bad "$* ended with $e, not $c" "$r"; grep -qE -- "$t" <<<"$r" || bad "$* did not say: $t" "$r"; echo "ok  ${*//$T\//}"; }
py() { cat > "$1.py"; }
streams() { ffprobe -v error -select_streams v -show_entries stream=codec_name,pix_fmt,width,height,nb_frames -of csv=p=0 "$1"; }

blend state > /dev/null 2>&1 && { echo 'Close Blender first. This check opens its own.'; exit 1; }
says 1 'No Blender is open' blend state
says 0 'Blender 5' blender --version
says 0 'args 1 2$' blender -b --python-expr 'import sys; print("args", *sys.argv[-2:])' -- 1 2
says 0 '^a  b nvidia$|^a  b $' on-nvidia sh -c 'echo "$1 ${__GLX_VENDOR_LIBRARY_NAME-}"' x 'a  b'

says 0 '^Started$' blend open; says 0 'open already' blend open; says 0 'a new file without a name, nothing to save' blend state; P=$(blend state | sed -n '1s/^Blender \([0-9]*\).*/\1/p')
[ "$(stat -c '%a %F' "$XDG_RUNTIME_DIR/astrid/blender-$P.sock")" = '600 socket' ] || bad 'the socket is not for the person alone'
[ "$(tr '\0' '\n' < /proc/$P/cgroup 2>/dev/null | grep -c app.slice)" = 1 ] || bad 'Blender would end with the chat'
[ "$(cat /proc/$P/oom_score_adj)" = 500 ] || bad 'without memory the desktop would go before Blender'

py scene <<'E2'
bpy.ops.wm.read_homefile(use_empty=True)        # the steps after it still need a place to work in
s = bpy.context.scene; s.frame_end = 24; s.render.resolution_x, s.render.resolution_y = 640, 360
bpy.ops.mesh.primitive_plane_add(size=20); bpy.ops.rigidbody.object_add(type='PASSIVE')
bpy.ops.mesh.primitive_cube_add(size=2, location=(1.5, 0, 4)); bpy.context.object.name = 'Falls'; bpy.ops.rigidbody.object_add()
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.subdivide(); bpy.ops.object.mode_set(mode='OBJECT')
bpy.ops.mesh.primitive_uv_sphere_add(radius=.5); o = bpy.context.object; o.name = 'Moves'
for f, x in (1, -3), (24, 0): o.location = x, 0, 1; o.keyframe_insert('location', frame=f)
bpy.ops.object.light_add(type='SUN', rotation=(.6, .3, 0)); bpy.ops.object.camera_add(location=(0, -9, 2), rotation=(1.5, 0, 0)); s.camera = bpy.context.object
s.frame_set(5); print('made', len(s.objects))
E2
says 0 '^made 5$' blend run scene.py
says 0 'Moves \(mesh, animated\)' blend state
py gone <<<'bpy.context.view_layer.objects.active = None'; blend run gone.py; says 0 'Mode: object$' blend state
py twice <<<'for x in 1, 2: bpy.ops.object.empty_add(location=(x, 0, 0))
print(len(bpy.data.objects))'
says 0 '^7$' blend run twice.py; py undo <<<'bpy.ops.ed.undo(); print(len(bpy.data.objects))'; says 0 '^5$' blend run undo.py
py wrong <<<'print("before")
1/0'
says 1 'line 2, in <module>' blend run wrong.py; says 1 '^before$' blend run wrong.py
[ "$(echo 'print(6 * 7)' | blend run -)" = 42 ] || bad 'blend run - does not read what it is given'
py ever <<<'while True:
    try: pass
    except: pass'
says 1 'Stopped after 2 seconds' blend run ever.py --seconds 2; says 0 'Now at 5' blend state

says 1 'no name yet' blend save; says 0 'Saved: .*/film.blend' blend save film.blend; says 0 'nothing to save' blend state
cp film.blend other.blend; says 1 'exists already' blend save other.blend; says 0 'Saved' blend save other.blend --force; says 0 'film.blend, nothing' blend open film.blend
blend run twice.py > /dev/null; says 1 'not saved' blend open other.blend; blend save > /dev/null; says 0 'other.blend' blend open other.blend; says 1 'There is no file' blend open none.blend

# a pose without a key has to survive looking at other frames
py pose <<<'bpy.data.objects["Moves"].location.z = 7'; blend run pose.py
says 0 'frame 20$' blend look one.png --frame 20; [ "$(streams one.png)" = png,640,360,rgb24,N/A ] || bad 'the picture is not right' "$(streams one.png)"
says 0 'frames 1, 9, 16, 24$' blend look sheet.png --sheet 4; [ "$(ffprobe -v error -show_entries stream=width -of csv=p=0 sheet.png)" -le 1280 ] || bad 'the sheet is too wide'
says 0 'frames 5, 6, 7$' blend look part.png --sheet 9 --frames 5-7; says 0 'Now at 5' blend state; says 0 'Moves .* 7\.00$' blend state

says 0 'renders frames 1 to 24' blend render "$N-film.mp4"; says 0 "$N-film" blend status; says 0 'is done: .*24 frames' blend wait "$N-film"; [ "$(streams "$N-film.mp4")" = h264,640,360,yuv420p,24 ] || bad 'the film is not right' "$(streams "$N-film.mp4")"
# the cube has to have fallen in the film too: compared with the picture from the open Blender, at the same frame
says 0 'frame 20$' blend look last.png --frame 20; s=$(ffmpeg -v info -i "$N-film.mp4" -i last.png -filter_complex '[0]select=eq(n\,19)[a];[a][1]ssim' -frames:v 1 -f null - 2>&1 | sed -n 's/.*All:\([0-9.]*\).*/\1/p'); awk "BEGIN { exit !(${s:-0} > .98) }" || bad "the film shows something else than the open Blender: $s"
says 0 renders blend render "$N-ray.mp4" --engine cycles --frames 1-6 --samples 8 --draft; says 0 'is done: .*Cycles on [A-Z]+, 8 samples, 320x180' blend wait "$N-ray"; [ "$(streams "$N-ray.mp4")" = h264,320,180,yuv420p,6 ] || bad 'the Cycles film is not right'
[ ! -e /proc/driver/nvidia/version ] || says 0 'OPTIX|CUDA' blend status "$N-ray"
# a File Output node writes beside the .blend, and only when it renders. What was painted has to be saved first
py passes <<'E2'
g = bpy.data.node_groups.new('Passes', 'CompositorNodeTree'); a = g.nodes.new('CompositorNodeRLayers'); n = g.nodes.new('CompositorNodeOutputFile'); n.directory = '//passes/'
n.file_output_items.new('RGBA', 'Image'); g.links.new(a.outputs[0], n.inputs[0]); bpy.context.scene.compositor_effects.new('Passes').node_group = g
i = bpy.data.images.new('Paint', 4, 4); i.use_fake_user = True; i.pixels[:] = [1] * 64
E2
blend run passes.py; blend look one.png > /dev/null; [ ! -e passes ] || bad 'looking wrote the files of a File Output node'
says 1 'Paint: painted, but not saved' blend render "$N-still.png"; says 0 Saved blend save; says 0 'nothing to save$' blend state
says 0 renders blend render "$N-still.png" --size 200x100; says 0 '1 picture' blend wait "$N-still"; [ -e passes ] || bad 'the files of a File Output node are not beside the .blend'
says 0 renders blend render "$N-still.png" --size 200x100; touch "$N-still-0002.png"; says 0 '1 picture' blend wait "$N-still"; says 1 'still-0002.png exists' blend render "$N-still.png" --frames 1-3
mkdir stick; says 0 'frames 1 to 3' blend render "stick/$N-kept.MP4" --frames 1-3 --draft; chmod a-w stick; says 1 'film is ready, but could not be put into' blend wait "$N-kept"; [ "$(streams "$J/$N-kept/ready.mp4")" = h264,320,180,yuv420p,3 ] || bad 'the film is lost'
touch "$N-stop.mp4"; says 1 'exists already' blend render "$N-stop.mp4"; says 0 renders blend render "$N-stop.mp4" --force --engine cycles --samples 9999; sleep 1; says 0 'was stopped' blend stop "$N-stop"; says 1 'was stopped' blend wait "$N-stop"

# a render that gets no more memory: the kernel stops it, and blend says why
says 0 renders blend render "$N-stop.mp4" --force --engine cycles --samples 9999; systemctl --user set-property --runtime "blend-render-$N-stop" MemoryMax=150M MemorySwapMax=0; says 1 'The memory ran out' blend wait "$N-stop"

# one render at a time, all in one slice with a limit, and a word when NVIDIA's driver is stuck
says 0 '/app-blender\.slice/' blender -b --python-expr 'print(open("/proc/self/cgroup").read())'; says 0 '^MemoryMax=[0-9]+$' systemctl --user show -p MemoryMax app-blender.slice
exec 8>> "$XDG_RUNTIME_DIR/astrid-gpu.lock"; flock -w 60 8 || bad 'another render never ends'
says 0 renders blend render "$N-still.png" --size 200x100; sleep 3; says 0 'Waits until another render' blend status "$N-still"; exec 8>&-; says 0 '1 picture' blend wait "$N-still"
mkdir -p proc/7; echo os_acquire_rwlock_read > proc/7/wchan; py loaded <<<'import importlib.machinery, sys; b = importlib.machinery.SourceFileLoader("b", sys.argv[1]).load_module(); b.PROC = sys.argv[2]; print("stuck:" + b.stuck())'
says 0 'Only a restart' python3 loaded.py "$(command -v blend)" proc; says 0 '^stuck:$' python3 loaded.py "$(command -v blend)" none

(echo 'import time; time.sleep(9)' | blend run - > closed 2>&1; echo $? >> closed) & sleep 1; kill -9 "$P"; P=; wait; grep -q 'was closed' closed && grep -qx 1 closed || bad 'a Blender that is closed in the middle' "$(cat closed)"
says 1 'No Blender is open' blend state
echo 'blend works.'
