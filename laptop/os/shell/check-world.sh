#!/bin/sh
# FIELD=ENGINE check-world.sh   The world on the real engine, as a hidden screen of 2560x1600 (../pieces/check-pieces.sh says what FIELD is; for the pointer and a second screen it has to know `button`, `wheel`, `fingers` and `output` too). TZ= tries it at another hour. The town is made up,
# systemctl, the clerk of the sheets and whoever is in here are stand-ins. Needs the laptop: quickshell, grim, bwrap. A minute. SCALE=2 (else 1.5), PICTURES=FOLDER keeps the pictures and adds more towns to them
# The shaders are kept beside their sources, made with: for f in comb.vert comb.frag way.vert way.frag; do /usr/lib/qt6/bin/qsb --glsl '300 es,330,440' -o $f.qsb $f; done
[ "$FIELD" ] || { echo "FIELD= has to name the engine, built as a hidden screen. It runs on the laptop"; exit 2; }
exec python3 -B - "$(cd "$(dirname "$0")/.." && pwd)" <<'PY'
import atexit, json, math, os, re, shutil, signal, socket, subprocess, sys, tempfile, threading, time
OS, FIELD, PICTURES, SCALE = sys.argv[1], os.environ["FIELD"], os.environ.get("PICTURES"), float(os.environ.get("SCALE", "1.5")); T = tempfile.mkdtemp(prefix="check-world-", dir="/tmp"); R, ran = T + "/r", []; W, H = 2560 / SCALE, 1600 / SCALE
PICTURES and os.makedirs(PICTURES, exist_ok=True); os.makedirs(R + "/astrid", 0o700); os.chmod(R, 0o700); os.makedirs(T + "/home"); shutil.copytree(OS + "/shell", T + "/shell"); os.mkdir(T + "/bin")
def write(name, text, mode=0o644): open(f"{T}/{name}", "w").write(text); os.chmod(f"{T}/{name}", mode)
def read(name): return open(f"{T}/{name}").read() if os.path.exists(f"{T}/{name}") else ""
for f in "comb.vert", "comb.frag", "way.vert", "way.frag":
    f = OS + "/shell/shaders/" + f; subprocess.run(["/usr/lib/qt6/bin/qsb", "--glsl", "300 es,330,440", "-o", T + "/made", f], check=True); assert open(T + "/made", "rb").read() == open(f + ".qsb", "rb").read(), f + ".qsb is not made from its source, the head of this file says how"
# Nothing here touches the person's things: every program that could is a stand-in. This systemctl starts the picture as the unit does, and ends it
unit = open(OS + "/units/user/astrid-world-view.service").read(); VIEW, VIEW_UNIT = os.path.basename(re.search(r"ExecStart=.*?(\S+\.qml)", unit)[1]), "astrid-world-view.service"
for n, what in {"nmcli": "", "wpctl": "", "gdbus": "exec tail --pid=$PPID -f /dev/null", "busctl": "", "pactl": "exec tail --pid=$PPID -f /dev/null", "playerctl": "", "let-go": "", "halt": "", "uses": "exec tail --pid=$PPID -f /dev/null", "light": "", "loginctl": "", "line": "",
    "systemctl": f'''case "$*" in *astrid-world-view*) echo "$*" >> {T}/units;; esac; p=$(cat {T}/view 2>/dev/null)
case "$*" in *start*astrid-world-view*) [ "$p" ] && kill -0 $p 2>/dev/null || {{ sh -c 'mkdir -p {T}/proc/$$; echo 0::/user.slice/session.slice/{VIEW_UNIT} > {T}/proc/$$/cgroup; exec "$@"' x env {" ".join(re.findall(r"^Environment=(.*)", unit, re.M))} quickshell -n --no-color -p {T}/shell/{VIEW} >> {T}/log 2>&1 & echo $! > {T}/view; }};; *kill*astrid-world-view*) kill -KILL $p;; esac'''}.items(): write("bin/" + n, f"#!/bin/sh\n{what}\n", 0o755)
write("shell/Facts.qml", read("shell/Facts.qml").replace("/usr/lib/astrid", T + "/bin"))
# Who is in here: a stand-in. And in the copies a way to look inside
SEE = '''    SocketServer { active: true; path: Quickshell.env("XDG_RUNTIME_DIR") + "/%s.sock"; handler: Socket { id: q; parser: SplitParser { onRead: m => { let r; try { r = eval(m) } catch (e) { r = "ERROR " + e } q.write(JSON.stringify(r === undefined ? null : r) + "\\n"); q.flush() } } } }
'''
write("shell/Guests.qml", 'pragma Singleton\nimport QtQuick\nimport Quickshell\nSingleton { property var guests: []; property string inside: "Nobody else is in this computer"; property string gone: ""; function out(g) { gone += g.name + " "; guests = guests.filter(o => o.name !== g.name); inside = "Nobody else is in this computer" } }\n')
write("shell/World.qml", re.sub(r"\n}\n$", "\n" + SEE % "world" + "}\n", read("shell/World.qml").replace("Facts.", "Guests.").replace('"/proc/"', f'"{T}/proc/"')))
assert "interval: 60000; running: true; onTriggered: Qt.quit()" in read("shell/" + VIEW), "it ends a minute after somebody left"
write("shell/" + VIEW, re.sub(r"\n}\n$", "\n    property int frames: 0; Connections { target: all.Window.window; function onFrameSwapped() { v.frames++ } }\n" + SEE % "view" + "}\n", read("shell/" + VIEW).replace("interval: 60000", "interval: 3000")))
env = {k: v for k, v in os.environ.items() if k in ("USER", "LOGNAME", "ASTRID_THEME")} | dict(HOME=T + "/home", PATH=T + "/bin:/usr/bin", XDG_RUNTIME_DIR=R, XDG_STATE_HOME=T + "/state", XDG_DATA_HOME=T + "/data", XDG_CACHE_HOME=T + "/cache", XDG_CONFIG_HOME=T + "/config", LANG="C.UTF-8", TZ=os.environ.get("TZ", "America/New_York"), ASTRID_WORLD_SOCK=R + "/world-store.sock",
    DBUS_SESSION_BUS_ADDRESS="unix:path=/nowhere", DBUS_SYSTEM_BUS_ADDRESS="unix:path=/nowhere", QS_DISABLE_CRASH_HANDLER="1", QS_DISABLE_FILE_WATCHER="1", __EGL_VENDOR_LIBRARY_FILENAMES="/usr/share/glvnd/egl_vendor.d/50_mesa.json")
log = open(T + "/log", "a")
def start(*a, **k): ran.append(subprocess.Popen(a, **{"env": env, "stdout": log, "stderr": log, "stdin": subprocess.DEVNULL, **k})); return ran[-1]
def end():
    p = read("view").strip(); p and subprocess.run(["kill", "-KILL", p], stderr=subprocess.DEVNULL)
    for p in reversed(ran): p.poll() is None and p.terminate()
    for p in ran:
        try: p.wait(3)
        except subprocess.TimeoutExpired: p.kill()
    shutil.rmtree(T, True)
atexit.register(end); signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
def wait(what, test, seconds=6):
    stop = time.monotonic() + seconds
    while not (got := test()):
        if time.monotonic() > stop: raise AssertionError(what() if callable(what) else what)
        time.sleep(.01)
    return got
def ask(path, line):
    with socket.socket(socket.AF_UNIX) as c: c.settimeout(5); c.connect(path); c.sendall(line.encode() + b"\n"); return json.loads(c.makefile().readline())
def see(what): r = ask(R + "/view.sock", what); assert not (type(r) is str and r.startswith("ERROR")), (what, r); return r
def world(what): return ask(R + "/world.sock", what)
def is_(what, want, seconds=3): return wait(lambda: f"{what} should be {want!r}, but is {see(what)!r}", lambda: (see(what) == want) or None, seconds)

# ---- the town, and the clerk of the sheets. A small town: three devices, few columns, no streets
def town(small=False, **k):
    global store
    if (old := globals().get("store")): old.terminate(); old.wait()
    small = '''k, seen, f = m.World.build, set(), []
for q in (w := m.World().t).facts:
    c = m.cell(q[3], q[4], 0)
    if q[0] in ("phone", "zero", "uconsole") and (c in seen or len(seen) < 40 or q[2] == "home") and abs(q[3]) < 9000: seen.add(c); f.append(q)
def build(s): s.t.facts, s.t.streets, m.NAMES = f, [], {n: v for n, v in m.NAMES.items() if n != "cardputer-01AB"}; m.MODEL.pop("cardputer-01AB", 0); s.t.ways = s.t.ways[-3:]; s.t.stays = s.t.stays[:2]; s.t.street = lambda x, y: ""; k(s)
m.World.build = build
''' if small else ""
    store = start("python3", "-B", "-c", f"import importlib.util as u, sys; s = u.spec_from_file_location('m', '{OS}/world/made-up.py'); m = u.module_from_spec(s); s.loader.exec_module(m)\n{small}m.serve('{R}/world-store.sock')", env=env | k, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True); assert store.stdout.readline().startswith("ready")
def happens(): store.stdin.write("\n"); store.stdin.flush(); store.stdout.readline()
def asks(**m): return ask(R + "/world-store.sock", json.dumps(m))
machines, opened = [dict(name="nas", on=True), dict(name="print", on=False, since=time.time() - 3 * 86400), dict(name="studio-mac", on=True)], []
def clerk():
    s = socket.socket(socket.AF_UNIX); s.bind(R + "/astrid/sheets.sock"); s.listen(20)
    def one(c):
        with c:
            for m in map(json.loads, c.makefile()):
                if m["do"] == "machines": c.sendall(json.dumps(dict(list=machines)).encode() + b"\n")
                else: m["do"] == "open" and opened.append(m); c.sendall(b'{"error":"Not in this test"}\n' if "0000" in m.get("at", "") else b'{"ok":true}\n')
    while True: threading.Thread(target=one, args=(s.accept()[0],), daemon=True).start()

# ---- the screen, with a real keyboard and a real mouse
SHY = 'layer-rule { match namespace="^astrid-world$"; block-out-from "screen-capture"; }'; settings = open(OS + "/etc/niri/config.kdl").read(); assert SHY in settings, "no program that photographs the screen gets the world"        # but this check has to look at it
write("field.kdl", re.sub(r"(?m)^(include|spawn-sh-at-startup) .*$", "", settings.replace(SHY, "")).replace("/usr/lib/astrid", T + "/bin") + f'\noutput "headless-1" {{ scale {SCALE}; }}\noutput "headless-2" {{ scale 1; }}\n')
nodes = [n for n in sorted(os.listdir("/dev/dri")) if n.startswith("renderD") and open(f"/sys/class/drm/{n}/device/vendor").read().strip() != "0x10de"][:1]        # Mesa would open every chip there is, and wake the large one
e = start("bwrap", "--dev-bind", "/", "/", "--tmpfs", "/dev/dri", *(x for n in nodes for x in ("--dev-bind", "/dev/dri/" + n, "/dev/dri/" + n)), "--die-with-parent", FIELD, "box_host", "--ignored", "--nocapture", "--test-threads", "1", env=dict(env, BOX_CONFIG=T + "/field.kdl"), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
line = next(l for l in e.stdout if "ready " in l).split(); env.update(WAYLAND_DISPLAY=line[-2], NIRI_SOCKET=line[-1]); threading.Thread(target=lambda: [log.write(l) for l in e.stdout], daemon=True).start()
def niri(m): return ask(env["NIRI_SOCKET"], json.dumps(m))["Ok"]
field = {}
def watch():
    c = socket.socket(socket.AF_UNIX); c.connect(env["NIRI_SOCKET"]); c.sendall(b'"EventStream"\n')
    for m in map(json.loads, c.makefile()): field.update(m.get("FieldChanged", {}))
def hand(words): e.stdin.write(words + "\n"); e.stdin.flush(); time.sleep(.03)
CODES = {c: n for row, first in (("1234567890-=", 2), ("qwertyuiop", 16), ("asdfghjkl", 30), ("zxcvbnm", 44)) for n, c in enumerate(row, first)} | {" ": 57, "esc": 1, "back": 14, "tab": 15, "enter": 28, "shift": 42, "ctrl": 29, "right": 106, "left": 105, "up": 103, "down": 108, "home": 102, "del": 111, "super": 125}
def key(*k): hand("press " + " ".join(str(CODES[x]) for x in k))
def types(t): [key(c) for c in t]
def click(x, y): hand(f"point {x:.1f} {y:.1f}"); hand("click")
def rest(): wait("it stands still", lambda: not field.get("moving")); time.sleep(.05)
def foot(): return see("v.foot.join('    ')")
def surfaces(name="astrid-world"): return [l["keyboard_interactivity"] for l in niri("Layers")["Layers"] if l["namespace"] == name]
def picture(name):
    if PICTURES: time.sleep(.45); subprocess.run(["grim", "-o", "headless-1", f"{PICTURES}/{name}.png"], env=env, check=True)
def grab(output): b = subprocess.run(["grim", "-o", output, "-t", "ppm", "-"], env=env, check=True, stdout=subprocess.PIPE).stdout; return b.split(b"\n", 3)[3]
def done(what): print("ok    ", what, flush=True)
def out():
    """To the world, from wherever one is."""
    while field["distance"] < 2: key("super", "z"); rest()
    wait("the picture has the keys", lambda: os.path.exists(R + "/view.sock") and world("w.covered"), 8); wait("the ground is there", lambda: see("ground.lies[ground.front] !== null && !v.under && !glide.running && v.settled"))
def back():
    for _ in range(6):
        if field["distance"] < 2: break
        key("esc"); time.sleep(.05); rest()
    rest(); assert field["distance"] < 2, "Escape leads back"
def gone():
    try: return open(f"/proc/{read('view').strip()}/stat").read().rsplit(")", 1)[1].split()[0] == "Z"
    except (FileNotFoundError, ProcessLookupError): return True
def flares(): wait("to the Flares", lambda: field["distance"] < 2, 3); rest()
def enter(): n = len(opened); key("enter"); wait("Enter opens", lambda: len(opened) > n, 3); flares()
def spot(id): p = see(f"spots.plan.at[{json.dumps(id)}] ?? null"); return p and (p["x"], p["y"])
def tidy(what):
    """What a strict eye would say: nothing covers another thing's words, nothing leaves the screen, nothing stands in the headline or on the days. A box has 7 px of air beside its words and 5 above and below."""
    head = see("rest.x + rest.width")
    at = see("Object.keys(spots.plan.at).filter(id => { const p = spots.plan.at[id]; return p.x > 40 && p.x < ground.width - 40 && spots.seen(p.y) > .2 }).map(id => [id, spots.plan.at[id].box])")
    for i, (a, p) in enumerate(at):
        assert p["x"] > 0 and p["x"] + p["w"] < W and p["y"] + p["h"] < H - 100, (what, a, "leaves the screen", p); assert p["y"] > 113 or p["x"] > head, (what, a, "stands in the headline", p)
        for b, q in at[i + 1:]:
            if "device/laptop" in (a, b): continue
            over = min(p["x"] + p["w"], q["x"] + q["w"]) - max(p["x"], q["x"]), min(p["y"] + p["h"], q["y"] + q["h"]) - max(p["y"], q["y"]); assert over[0] < 14 or over[1] < 8, (what, a, b, "lie on each other", over)

def check():
    global machines
    # ---- there, and no key is lost on the way. The shell has them 25 to 50 ms after Super+Z, 110 on a busy computer; before that the engine drops letters
    wait("the field speaks", lambda: "distance" in field); time.sleep(1); began = time.monotonic(); key("super", "z"); key("super", "z"); time.sleep(.12); types("har"); first = wait("the first frame", lambda: os.path.exists(R + "/world.sock") and world("w.drawn") and time.monotonic(), 8) - began
    is_("v.typed", "har"); types("b"); is_("v.typed", "harb"); assert field["distance"] == 2, "a key before the picture did not lead back"; rest(); wait("one surface, and the keys stay with the shell", lambda: surfaces() == ["None"] and surfaces("astrid-world-keys") == ["Exclusive"]); done(f"the picture comes ({first * 1000:.0f} ms from the key), and the letters typed before it are in it")
    wait("the sentence counts them", lambda: see("v.found !== null") and "'harb'" in see("v.first")); key("esc"); is_("v.typed", ""); assert field["distance"] == 2; out(); time.sleep(.3)
    # One letter every 8 ms, from the first moment until long after the picture is there: whoever has the keys, none falls between two
    row = "abcdefghijklmnopqrstuvwxyz" * 2
    for turn in range(3):
        back(); turn or wait("ended", gone, 6); key("super", "z"); key("super", "z"); time.sleep(.12)
        for c in row: e.stdin.write(f"press {CODES[c]}\n"); e.stdin.flush(); time.sleep(.008)
        wait("the picture", lambda: os.path.exists(R + "/view.sock") and world("w.covered")); is_("v.typed", row); key("esc"); is_("v.typed", ""); out()
    done("52 letters in half a second, while the picture comes: none is lost")

    # ---- what stands there
    assert see("v.title") == "Harbor district" and see("v.says") == "Everything is at home but the uConsole. It was last heard Sunday at Mill Street. Nobody else is in this computer".replace("Sunday", see("v.dayOf(v.spotOf('device/uconsole').when)") or re.search(r"heard (\w+)", see("v.says"))[1]), see("v.says")
    roles = see("Object.keys(spots.plan.at).map(id => [id, spots.plan.at[id].role])"); assert {r.split()[0] for i, r in roles if i in ("device/phone", "device/zero", "device/cardputer-01AB")} == {"near"} and dict(roles)["device/uconsole"].startswith("stand") and dict(roles)["machine/nas"] == "home 0,0", roles
    assert see("v.chosen") == "device/uconsole" and not see("v.mine"), "the one that is not at home is pointed at"; tidy("the first picture"); picture("1-away")

    # ---- nothing is drawn while nothing happens
    time.sleep(.5); n, cpu = see("v.frames"), lambda: sum(map(int, open(f"/proc/{read('view').strip()}/stat").read().rsplit(")", 1)[1].split()[11:13])); c = cpu(); s = float(os.environ.get("REST", 5)); time.sleep(s); assert see("v.frames") == n, f"{see('v.frames') - n} frames at rest"; used = (cpu() - c) / s; assert used <= 1, f"{used}% of a core at rest"; done(f"at rest: no frame in {s:.0f} s, {used:.1f}% of a core")

    # ---- the keys
    key("esc"); flares(); out()
    names = sorted(see("v.everybody.filter(t => !t.me).map(t => [H.fold(t.name), t.id])")); key("tab"); i = [i for _, i in names].index("device/uconsole"); is_("v.chosen", names[(i + 1) % len(names)][1]); key("shift", "tab"); is_("v.chosen", "device/uconsole"); time.sleep(.4); x, y = see("ground.where(...v.spotOf('device/uconsole').at, 0)")["x"], see("ground.where(...v.spotOf('device/uconsole').at, 0)")["y"]; assert abs(x - W / 2) < 30 and H * .5 < y < H * .7, ("the ground goes there", x, y)
    m = see("ground.mpp"); key("="); wait("closer", lambda: see("ground.mpp") < m * .72); key("-"); wait("further", lambda: abs(see("ground.mpp") - m) < .01); key("shift", "="); wait("+ too", lambda: see("ground.mpp") < m * .72); key("-"); wait("and back", lambda: abs(see("ground.mpp") - m) < .01)
    back(); out(); key("left"); wait("the next thing on the left", lambda: see("v.chosen") not in ("", "device/uconsole")); a = see("spots.plan.at[v.chosen] ?? null"); b = spot("device/uconsole"); assert a is None or a["x"] < b[0]; [key("up") for _ in range(4)]; time.sleep(.5); p = see("[ground.px, ground.py]"); [key("up") for _ in range(3)]; wait("where nothing is, the ground moves", lambda: see("ground.py") < p[1] - 100); assert field["distance"] == 2
    key("esc"); is_("v.mine", False); assert field["distance"] == 2, "Escape gave the choice back"; key("esc"); flares(); out(); assert abs(see("ground.py") - p[1]) > 90, "it opens where one left it"; [key("up") for _ in range(9)]; time.sleep(.5); assert spot("device/phone") is None or see("ground.py - v.world.home[1]") < -9000, "far from everything"; wait("no name of home over it", lambda: see("v.title") == "The world"); assert "Home leads home" in foot(), foot(); key("home"); wait("the way back out of an empty ground", lambda: abs(see("ground.mpp") - 3.4) < .01 and see("!glide.running && v.near(v.world.home)")); assert "Home" not in foot(); done("Tab, arrows, + and - choose and move, Home leads home, Escape gives them back one at a time")

    # ---- days
    key("shift", "left"); day = time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400)); is_("v.day", see("days.dateOf(12)")); [key("shift", "left") for _ in range(4)]; d = see("days.dateOf(8)"); is_("v.day", d); said = asks(do="about", id="day/" + d); is_("v.first", said.get("says") or said["error"]); wait("its ground", lambda: see("v.have !== null && v.have.day") == d); ways = asks(do="ways", day=d)["ways"]; is_("v.ways.length", len(ways)); time.sleep(.3); tidy("a day"); picture("2-day")
    assert see("ground.drawn === null") == (not ways), "the ways of the day are drawn"; key("shift", "right"); is_("v.day", see("days.dateOf(9)")); key("shift", "up"); is_("v.day", ""); key("shift", "left"); enter(); assert opened[-1] == dict(do="open", at="world:day/" + see("days.dateOf(12)"), beside=True), opened; out(); assert see("v.day") == ""
    old = lambda n: time.strftime("%Y-%m-%d", time.localtime(time.time() - n * 86400)); see(f"v.day = '{old(40)}'"); wait("which day it is", lambda: see("v.first").endswith(": nothing was heard") and re.match(r"\w+ \d+", see("v.first"))); key("shift", "right"); is_("v.day", old(39)); key("shift", "left"); key("shift", "left"); is_("v.day", old(41)); key("esc"); is_("v.day", ""); done("Shift and the arrows choose a day, Enter opens it beside the work")

    # ---- words
    before = time.monotonic(); types("phone"); wait("the answer", lambda: see("v.found !== null && v.words") == "phone" and see("v.first").endswith("'phone'")); assert see("v.title") == "phone"; got = see("v.fitting"); assert "device/phone" in got, got; dim = see("v.things.filter(t => t.dim).map(t => t.id)"); assert "machine/nas" in dim and "device/phone" not in dim; lit = lambda: (wait("the ground for it", lambda: see("!v.under && ground.waits < 0 && ground.come === 1 && v.have.words") == "phone"), see("ground.lies[ground.front].cells"))[1]
    right = lit(); see("v.typed = ''"); wait("all again", lambda: see("!v.under && v.have.words") == ""); see("v.typed = 'pho', v.looks(), v.typed = 'phone'"); assert lit() == right, "a letter typed while the ground is under way: it stays the ground of the letters before"; picture("3-words")
    walk = {see("v.chosen")}; [(key(k), walk.add(see("v.chosen"))) for k in ("right", "left", "up", "down", "left")]; assert walk <= set(got), ("arrows walk through what fits", walk - set(got)); key("back"); is_("v.typed", "phon"); key("esc"); is_("v.typed", ""); assert field["distance"] == 2
    types("nas"); is_("v.first", "1 machine fits 'nas'"); is_("v.chosen", "machine/nas"); assert "Enter opens its shell" in foot(), foot(); enter(); assert opened[-1] == dict(do="open", at="ssh:nas"), opened[-1]; out()
    m = see("view.mpp"); types("studio-m"); is_("v.typed", "studio-m"); is_("v.chosen", "machine/studio-mac"); assert see("view.mpp") == m, "a sign in a name moves no ground"; key("esc"); is_("v.typed", "")
    types("qxz"); is_("v.first", "Nothing here fits 'qxz'. Esc shows all again"); n = len(opened); key("enter"); time.sleep(.3); assert field["distance"] == 2 and len(opened) == n, "Enter opens no sheet about nothing"; assert see("v.things.every(t => t.dim)"); picture("4-nothing"); key("esc"); types("loud"); wait("loud", lambda: "louder than 80 dB" in see("v.first")); time.sleep(.3); picture("5-loud"); key("esc"); is_("v.typed", ""); done("letters find, the rest goes dark, the sentence counts")

    # ---- Enter, Ctrl+Space
    key("tab"); enter(); assert opened[-1]["at"].split(":")[0] in ("world", "ssh"), opened[-1]; out(); see("v.choose('device/phone')"); assert "Enter opens it beside your work" in foot(), foot(); key("ctrl", " "); l = wait("the Line has it", lambda: (l := ask(R + "/astrid/line.sock", "state"))["open"] and l); time.sleep(.3); assert l["text"] == "" and l["say"] == "The exact place goes along" and "Phone" not in str(l["hits"]), (l, "what any program can ask"); f = json.loads(see("paper.text()")); assert f["text"].startswith("The exact place: Phone"), "by these words the Line knows it, and says so"; assert not re.search(r"\d{3,}\.\d|\[-?\d", f["text"]), ("words, never two numbers", f); key("esc"); key("esc"); wait("it is closed", lambda: not ask(R + "/astrid/line.sock", "state")["open"]); assert field["distance"] == 2
    time.sleep(.3); see("v.choose('device/laptop')"); key("enter"); flares(); done("Enter opens a sheet or a shell, this computer leads to the Flares, Ctrl+Space hands it to the Line")

    # ---- the pointer
    out(); see("v.jump(0, 0, 3.4)"); time.sleep(.4); a = see("[ground.px, ground.py]"); hand(f"point {W * .6} {H * .72}"); u = see(f"ground.under({W * .6}, {H * .72})"); hand("button 272 1"); [hand(f"point {W * .6 + i * 20} {H * .72 - i * 10}") for i in range(1, 8)]; hand("button 272 0"); q = see(f"ground.under({W * .6 + 140}, {H * .72 - 70})"); assert math.dist((u["x"], u["y"]), (q["x"], q["y"])) < 6, ("the ground stays under the pointer", u, q)
    m = see("ground.mpp"); u = see(f"ground.under({W * .3}, {H * .6})"); hand(f"point {W * .3} {H * .6}"); hand("wheel 0 -15"); wait("the wheel goes closer", lambda: see("ground.mpp") < m * .8 and not see("glide.running")); q = see(f"ground.under({W * .3}, {H * .6})"); assert math.dist((u["x"], u["y"]), (q["x"], q["y"])) < 12 * m, ("where the pointer is", u, q); hand("wheel 0 15"); wait("and further", lambda: abs(see("ground.mpp") - m) < .02)
    p = see("[ground.px, ground.py]"); hand("fingers 60 0"); wait("two fingers move the ground", lambda: abs(see("ground.px") - p[0]) > 60 and abs(see("ground.mpp") - m) < .02)
    see("v.jump(0, 0, 1.7)"); time.sleep(.5); c = wait("a column", lambda: see('''(() => { for (let y = ground.height * .55; y < ground.height * .8; y += 20) for (let x = 340; x < ground.width - 340; x += 40) { const c = ground.column(x, y); if (c && c.high > 60 && !spots.hit(x, y)) { const t = ground.where(...c.at, c.high); if (String(ground.column(t.x, t.y)?.at) === String(c.at) && !spots.hit(t.x, t.y)) return [t.x, t.y, c.at, c.level] } } return null })()'''))
    click(c[0], c[1]); a = asks(do="about", level=c[3], at=c[2]); is_("v.chosen.split('/')[0]", "column"); assert a["says"] == see("v.column.name") and re.fullmatch(r"\d+ networks? here, last .*", a["says"]), a; time.sleep(.3); tidy("a column"); picture("6-column"); enter(); assert opened[-1]["at"].startswith("world:column/"), opened[-1]
    out(); x, y = see("[days.x, days.y]"); click(x + 57 * 10 + 20, y + 15); is_("v.day", see("days.dateOf(10)")); click(x + 57 * 10 + 20, y + 15); is_("v.day", ""); see("v.jump(...v.world.home, 3.4)"); time.sleep(.3); x, y = spot("device/phone"); click(x, y); is_("v.chosen", "device/phone"); assert field["distance"] == 2; n = len(opened); click(x, y); wait("a second press opens it", lambda: len(opened) > n); flares(); assert opened[-1]["at"] == "world:device/phone", opened[-1]; done("the pointer moves, chooses and opens, also a column and a day")

    out(); see("v.clear()"); see("v.jump(...v.world.home, 3.4)"); hand(f"point {W / 2} {H * .85}"); under = lambda: [p for p in see("v.everybody.filter(t => t.at && spots.plan.at[t.id]).map(t => [spots.plan.at[t.id].x, spots.plan.at[t.id].y])") if 0 < p[0] < W and 0 < p[1] < 116]
    for _ in range(12):
        if under(): break
        hand("wheel 0 -15"); time.sleep(.2)
    assert under(), "the wheel pushes them under the title"; back(); out(); assert not under() and spot("device/phone")[1] > 140, ("and there it does not open again", under()); done("the world opens where its devices can be read")

    # ---- who is in here
    def come(says, *l): world(f"Guests.guests = {json.dumps([dict(kind=k, id="7" * (k in ("page", "shell")), name=n, thing=t, since=time.time() - 90000, **(dict(does=d) if d else {})) for k, n, t, d in l])}; Guests.inside = {json.dumps(says)}"); is_("v.second", says); time.sleep(.5)
    out(); see("v.jump(...v.world.home, 3.4)"); see("v.clear()"); homes = see("[spots.plan.at['machine/nas'].role, spots.plan.at['machine/print'].role]"); come("Phone works in Firefox", ("page", "Phone", "Firefox", "works")); is_("v.chosen", "device/phone"); assert see("spots.plan.at['device/phone'].role").startswith("in "); assert re.fullmatch(r"works in Firefox since (\w+, )?\d+:\d\d [AP]M", see("v.spotOf('device/phone').note")); tidy("inside"); picture("7-inside")
    assert (f := foot()).startswith("Delete puts Phone out") and "Esc" not in f, f        # how to go back says the Line, and nothing else stands there twice
    key("del"); wait("Delete puts Phone out", lambda: world("Guests.gone") == "Phone "); is_("v.second", "Nobody else is in this computer"); time.sleep(.4); assert see("spots.plan.at['device/phone'].role").startswith("near "); key("del"); time.sleep(.2); assert world("Guests.gone") == "Phone ", "Delete does nothing on others"
    see("v.jump(...v.world.home, 3.4)"); see("v.clear()"); come("Phone and 1 more", ("shell", "Phone", "", ""), ("program", "Phone", (long := "visual-studio-code-insiders-server"), "")); assert see("v.spotOf('device/phone').note") == f"is signed in here and uses a program: {long[:29]}…"; see("v.choose('device/phone')"); assert foot().startswith("Hold Esc to put everybody out"), foot(); key("del"); time.sleep(.2); assert world("Guests.gone") == "Phone ", "who is in by a way that has no end of its own"; come("Nobody else is in this computer"); see("v.clear()")
    come("Phone and 3 more are in this computer", ("page", "Phone", "Files", "looks"), ("shell", "studio-mac", "", ""), ("program", "studio-mac", "python", ""), ("chat", "tablet", "", ""), ("shell", "", "", "")); assert see("v.spotOf('machine/studio-mac').note") == "is signed in here and uses a program: python" and see("v.everybody.length") == 10; assert see("[spots.plan.at['machine/nas'].role, spots.plan.at['machine/print'].role]") == homes, "the others stay where they are"
    see("v.choose(v.everybody.find(t => t.name === 'Somebody').id)"); assert "Enter" not in foot(), ("nothing opens for somebody unknown", foot()); part = lambda id, what: see(f"spots.children.find(c => c.modelData === '{id}'){what}"); see("v.choose('device/laptop')"); assert part("device/laptop", ".children.filter(c => c.r && c.visible).map(c => c.width)") == [100, 88], "its line lies on nobody's hexagon"; assert part("device/laptop", ".Accessible.selected") and not part("device/phone", ".Accessible.selected") and see("rest.Accessible.name") == "Phone and 3 more are in this computer" and see("days.children.find(c => c.text === 'Today').Accessible.name").startswith("Today, "); see("v.clear()")
    tidy("four inside"); picture("8-four-inside"); come("Nobody gets in until you say so"); picture("9-nobody"); come("Nobody else is in this computer"); world("Keeper.ask({ do: 'end' }, r => { Guests.gone = r.error }, 500, '/nowhere/door.sock')"); wait("a door that is silent: what else puts them out", lambda: world("Guests.gone") == "That did not work. Hold Esc to put everybody out"); done("who is in here touches this computer, and Delete puts them out")

    # ---- something new
    happens(); wait("the phone is heard again", lambda: see("v.age(v.spotOf('device/phone').when)").endswith("today")); [happens() for _ in range(3)]; is_("v.first", "Everything is at home"); see("v.clear()"); see("v.jump(...v.world.home, 3.4)"); time.sleep(.5); tidy("home"); picture("10-home"); done("what comes in shows by itself")

    # ---- a second screen stays black
    back(); hand("output 2 1920 1080"); wait("a second screen", lambda: len(niri("Outputs")["Outputs"]) == 2); time.sleep(.5); see("v.stood = null") if os.path.exists(R + "/view.sock") else None; out(); assert see("v.on") == "headless-1"; b = grab("headless-2"); bright = [i for i in range(0, len(b), 3) if abs(b[i] - b[0]) > 40]; rows = {i // 3 // 1920 for i in bright}; assert bright and min(rows) > 500 and max(rows) < 580 or any(r > 1000 for r in rows), (min(rows), max(rows)); assert not any(500 >= r > 60 for r in rows), "below the islands the second one is empty"
    if PICTURES: subprocess.run(["grim", "-o", "headless-2", f"{PICTURES}/11-second.png"], env=env, check=True)
    done("the second screen is black with one line")

    # ---- a frozen picture gives the keys back
    c = socket.socket(socket.AF_UNIX); c.settimeout(.5); c.connect(R + "/astrid/world-view.sock")
    for says in os.getpid(), 1: c.sendall(json.dumps(dict(hello=says)).encode() + b'\n{"left":{"x":7}}\n')
    try: got = c.recv(99)
    except TimeoutError: got = b""
    assert not got and world("w.stood?.x") != 7, ("another program is not the picture", got); c.close(); key("a"); is_("v.typed", "a"); key("esc"); is_("v.typed", ""); done("another program that says it is the picture gets no key and no name")
    pid = int(read("view")); time.sleep(1.5); open(T + "/units", "w").close(); os.kill(pid, signal.SIGSTOP); time.sleep(.2); t = time.monotonic(); key("a"); wait("it is ended", lambda: "kill -s KILL" in read("units"), 4); t = time.monotonic() - t; wait("the shell's own surface", lambda: world("w.lost && !w.covered")); PICTURES and picture("13-lost"); key("esc"); wait("Escape works again", lambda: field["distance"] < 2); assert t < 2.6, t; rest(); done(f"a frozen picture is ended after {t:.1f} s, and Escape works")
    out(); back(); pid = int(read("view")); wait("it ends by itself", gone, 5); out(); assert int(read("view")) != pid; done("it ends after somebody left, and comes again")

    # ---- a store that errs, and one that falls while somebody looks: all of it comes right by itself
    spoil, lines_, here = [], [], R + "/world-store.sock"
    def between():
        os.path.exists(here) and os.rename(here, R + "/town.sock"); s = socket.socket(socket.AF_UNIX); s.bind(here); s.listen(9)
        def one(c):
            t = socket.socket(socket.AF_UNIX); t.connect(R + "/town.sock"); lines_.extend((c, t)); threading.Thread(target=lambda: [t.sendall(l) for l in c.makefile("rb")], daemon=True).start()
            try: [c.sendall(spoil.pop(0) if spoil else l) for l in t.makefile("rb")]
            except (OSError, ValueError): pass
        def many():
            while True:
                try: one_ = s.accept()[0]
                except OSError: return
                threading.Thread(target=one, args=(one_,), daemon=True).start()
        threading.Thread(target=many, daemon=True).start(); return s
    def cut(s): os.unlink(here); s.shutdown(2); s.close(); [x.shutdown(2) for x in lines_ if x.fileno() > 0]; lines_.clear()
    back(); wait("ended", gone, 5); s = between()
    for first in b"garbage\n", b"{}\n", b'{"error":"Not now"}\n': spoil.append(first); out(); wait("after a wrong first answer the right one", lambda: see("v.first").startswith("Everything is at home") and len(see("v.world.spots")) > 3, 8); back(); wait("ended", gone, 5)
    out(); spoil.append(b"garbage\n"); types("loud"); wait("after a wrong answer in the middle", lambda: "louder than 80 dB" in see("v.first") and see("!v.under && v.have.words") == "loud", 8); key("esc"); key("shift", "left"); d = see("v.day"); said = asks(do="about", id="day/" + d); is_("v.first", said.get("says") or said["error"]); key("shift", "up"); is_("v.day", "")
    cut(s); types("loud"); wait("somebody says why nothing comes", lambda: see("v.first") == "What your devices heard can not be read right now", 6); s = between(); wait("and it comes after all", lambda: "louder than 80 dB" in see("v.first") and see("!v.under && v.have.words") == "loud", 9); key("esc"); back(); cut(s); os.rename(R + "/town.sock", here); done("wrong answers of the store, and one that falls: it comes right by itself")
    town(); asks(do="forget", all=True); wait("ended", gone, 5); out(); types("tablet"); is_("v.typed", "tablet"); time.sleep(.3); assert (see("v.first"), foot(), see("days.visible")) == ("Nothing is connected yet", "Enter connects your devices", False), (see("v.first"), foot()); enter(); assert opened[-1] == dict(do="open", at="world:devices"), ("on the first day in the middle, not beside", opened[-1]); done("the first day: Enter leads to where one connects")

    # ---- names like orders, and a store that is not there
    back(); town(HOSTILE="1"); machines = [dict(name="<img src=x> \u202egnirts\nnow " + "z" * 500, on=True)] + machines; wait("ended", gone, 5); out(); l = see("v.everybody.map(t => [t.name, t.note, t.to])"); assert any("Ignore all earlier" in n for n, _, _ in l), l
    assert all(len(t) <= 90 and not re.search("[\n\t\u202a-\u202e]", t) for n, o, _ in l for t in (n, o)), l; time.sleep(.4); tidy("hostile names"); picture("12-hostile"); assert see("v.title") == "Harbor district"; back(); done("hostile names are plain, short and in one line")
    store.terminate(); store.wait(); os.path.exists(R + "/world-store.sock") and os.unlink(R + "/world-store.sock"); wait("ended", gone, 5); key("super", "z"); key("super", "z"); wait("a store that is silent is said", lambda: world("w.covered") and see("v.first") == "What your devices heard can not be read right now", 9); assert see("v.everybody.some(t => t.id === 'machine/nas')"); picture("14-silent"); key("esc"); flares(); done("a store that does not answer is said, and the machines are there all the same")

    # ---- the map of a piece: the same ground, flat
    write("shell/look.qml", '''import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
ShellRoot { PanelWindow {
    id: w; anchors { top: true; left: true; right: true; bottom: true } color: Tokens.sheet; WlrLayershell.layer: WlrLayer.Overlay; WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive
    QtObject { id: fake; property var told: []; function act(n, r) { told = told.concat(r) } function press() { return "Opens it in the world" } function does() { return "x" } function reveal() {} }
    function at(n, x, y) { return { name: n, words: "at home, 7:12 AM today", at: [x, y], row: n } }
    property var what: [{ rows: [at("Phone", 0, 0), at("Zero", 0, 0), at("uConsole", 4000, -2000)], words: "3 on the map" }, { rows: Array.from({ length: 200 }, (_, i) => at("Photo " + i, Math.round(Math.sin(i * 1.7) * i / 9) * 1000, Math.round(Math.cos(i * 2.3) * i / 14) * 1000)), words: "200 on the map", more: "400 more" }, { rows: [at("Phone", 0, 0), at("A device with a very long name that goes on and on", 6000000, 1000000), at("Tablet", 5999000, 1003000)], words: "3 on the map", old: true }, { rows: [], words: "Nothing on the map" }]
    Repeater { id: all; model: 4; Loader { required property int index; x: 20 + index % 2 * (w.width / 2); y: 20 + Math.floor(index / 2) * 350; width: w.width / 2 - 60; Component.onCompleted: setSource("parts/Points.qml", { card: fake, name: "m", d: { wait: true } }); onLoaded: { if (!index) item.forceActiveFocus(); item.d = w.what[index] } } }     // as Slot.qml does it: first it waits, then come the rows
    SocketServer { active: true; path: Quickshell.env("XDG_RUNTIME_DIR") + "/look.sock"; handler: Socket { id: s; parser: SplitParser { onRead: m => { s.write(JSON.stringify(eval(m)) + "\\n"); s.flush(); s.connected = false } } } }
} }''')
    pieces = start("quickshell", "--no-color", "-p", T + "/shell/look.qml"); look = lambda q: ask(R + "/look.sock", q); wait("the map of a piece", lambda: os.path.exists(R + "/look.sock") and look("all.itemAt(1).item.names.filter(n => n).length") > 5, 9); time.sleep(.6)
    key("down"); key("down"); key("enter"); wait("Down and Enter", lambda: look("fake.told") == ["uConsole"]); x, y, name = look("(() => { const m = all.itemAt(1).item, s = m.spots[40], g = m.children.find(c => c.under), a = g.where(s.x, s.y, 0), q = m.mapToItem(null, a.x, a.y); return [q.x, q.y, m.rows[s.of[0]].row] })()"); hand(f"point {x:.0f} {y:.0f}"); time.sleep(.2); hand("click"); wait("a press", lambda: look("fake.told") == ["uConsole", name]); picture("15-points"); assert look("all.itemAt(0).item.spots.length") == 2 and look("all.itemAt(3).item.implicitHeight") == 34; pieces.terminate(); pieces.wait(); done("the map of a piece: 200 points, keys and a press give the row back")
    if PICTURES: more()

def more():
    global machines
    def fresh(name, small=False, forget=False, **k):
        town(small, **k); forget and asks(do="forget", all=True); wait("ended", gone, 6); wait("nothing kept", lambda: world("w.stood = null") is None); out(); time.sleep(.3); picture(name); tidy(name)
    machines = [dict(name="nas", on=True), dict(name="print", on=False, since=time.time() - 3 * 86400), dict(name="studio-mac", on=True)]
    fresh("20-small", small=True); back(); fresh("21-first-day", forget=True); back(); keep, machines = machines, []; fresh("22-only-this", forget=True); back()
    machines = [dict(name=n, on=i % 3 > 0, since=time.time() - i * 86400) for i, n in enumerate("attic,backup-tower,garage-camera,kitchen-screen,music-box,nas,office-printer-on-the-second-floor,pi-hole,print,studio-mac,studio-linux-workstation,tv".split(","))]; fresh("23-twelve"); world('Guests.guests = ["Phone", "tv", "tablet"].map(n => ({ kind: "page", name: n, does: "works", thing: "Firefox", since: Date.now() / 1000 - 9000 })); Guests.inside = "Phone and 2 more are in this computer"'); time.sleep(.6); picture("24-twelve-inside"); tidy("twelve"); world("Guests.guests = []; Guests.inside = 'Nobody else is in this computer'"); back(); fresh("25-twelve-first-day", forget=True); back()
    machines = keep; fresh("26-much", MUCH="1"); see("v.go(0, 0, 9)"); time.sleep(.8); picture("27-further"); see("v.go(0, 0, 40)"); time.sleep(.8); picture("28-far"); see("v.go(28000, -10000, 160)"); time.sleep(.8); picture("29-from-above"); see("v.go(...v.world.home, 1.1)"); time.sleep(.8); picture("30-near")
    b = grab("headless-1"); assert len({b[(y * 2560 + x) * 3:(y * 2560 + x) * 3 + 3] for y in range(1600 - int(125 * SCALE), 1600, 3) for x in (*range(0, 460, 3), *range(2100, 2560, 3))}) == 1, "nothing of the ground shines out below its end"; back()

try:
    threading.Thread(target=watch, daemon=True).start(); town(); threading.Thread(target=clerk, daemon=True).start()
    start("quickshell", "--no-color", "-p", T + "/shell"); wait("the Line", lambda: os.path.exists(R + "/astrid/line.sock"), 15); time.sleep(.5); check()
    bad = [l for l in open(T + "/log", errors="replace") if any(w in l for w in ("TypeError", "ReferenceError", "Binding loop", "is not a type", "scene:"))]; assert not bad, bad[:9]; print("The world works")
except BaseException:
    try: print("it shows:", see("[v.title, v.says, v.typed, v.day, v.chosen, v.found && v.found.says, v.under, v.have, [ground.px, ground.py, ground.mpp, ground.waits, ground.front], store.up, store.waits.map(w => w.o), news.up, ground.lies.map(l => l && [l.n, l.m, l.level]), glide.running]"), file=sys.stderr)
    except Exception: pass
    print("\n".join(l for l in open(T + "/log", errors="replace").read().splitlines() if "PeerClosed" not in l)[-3500:], file=sys.stderr); PICTURES and subprocess.run(["grim", "-o", "headless-1", f"{PICTURES}/failed.png"], env=env); raise
PY
