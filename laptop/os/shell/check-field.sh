#!/bin/sh
# FIELD=ENGINE check-field.sh   The shell on the real engine, as a hidden screen of 2560x1600 at 1.5 (../pieces/check-pieces.sh says what FIELD is): what the stand-in of check-line.sh can not tell. Who gets the
# keys and the clicks from afar, whether the ways that the Line names lead there, which surfaces are on the screen and in front. Needs the laptop: quickshell, grim, foot, bwrap, wl-copy, pipewire. Two minutes, or at the same time PART=islands, PART=rest and PART=tour. PICTURES=FOLDER keeps the pictures
[ "$FIELD" ] || { echo "FIELD= has to name the engine, built as a hidden screen. It runs on the laptop"; exit 2; }
exec python3 - "$(cd "$(dirname "$0")/.." && pwd)" <<'PY'
import atexit, json, os, re, shutil, signal, socket, subprocess, sys, tempfile, threading, time
OS, FIELD, PICTURES, PART = sys.argv[1], os.environ["FIELD"], os.environ.get("PICTURES"), os.environ.get("PART"); T = tempfile.mkdtemp(prefix="cf-", dir="/tmp"); R, ran = T + "/r", []
os.makedirs(R + "/astrid", 0o700); os.chmod(R, 0o700); os.makedirs(T + "/home"); os.makedirs(T + "/config/astrid"); shutil.copytree(OS + "/shell", T + "/shell"); os.makedirs(T + "/data/applications"); shutil.copy(OS + "/applications/foot.desktop", T + "/data/applications"); os.mkdir(T + "/bin")
def write(name, text, mode=0o644): open(f"{T}/{name}", "w").write(text); os.chmod(f"{T}/{name}", mode)
# Nothing here touches the person's things: every program that could is a stand-in
write("bin/line", open(OS + "/bin/line").read(), 0o755)
for n, what in {"nmcli": "", "wpctl": "", "gdbus": "exec sleep 1000", "busctl": "", "pactl": "exec sleep 1000", "playerctl": "", "let-go": "", "halt": "", "uses": f"exec tail -n +1 -f {T}/uses", "os-sys": f'echo "$*" >> {T}/os-sys', "mpv": f'echo "$*" >> {T}/mpv', "v4l2-ctl": f'echo "$*" >> {T}/v4l2; printf "%s\\n" "User Controls" "" "    brightness 0x00980900 (int)    : min=-64 max=64 step=1 default=0 value=0" "      contrast 0x00980901 (int)    : min=0 max=100 step=1 default=50 value=50"', "light": "", "systemctl": "", "loginctl": "", "theme": 'f=$XDG_CONFIG_HOME/astrid/theme; w=$1; [ "$1" != glass ] || { read -r w _ < "$f"; [ "$2" = off ] || w="$w glass"; }; echo "$w" > "$f"'}.items(): write("bin/" + n, f"#!/bin/sh\n{what}\n", 0o755)
for q in ("Facts.qml", "Islands.qml", "Quick.qml", "Hits.qml", "Tour.qml", "cards/zone.qml"): write("shell/" + q, open(f"{T}/shell/{q}").read().replace("/usr/lib/astrid", T + "/bin").replace("/usr/bin/os-sys", T + "/bin/os-sys"))
open(T + "/uses", "w").close(); PART == "tour" or write("config/astrid/first-done", "")
def there(**of): open(T + "/uses", "a").write(json.dumps({"camera": [], "microphone": [], "guests": [], "visit": "", "missing": ["page"], "eye": ""} | of) + "\n")
env = {k: v for k, v in os.environ.items() if k in ("USER", "LOGNAME")} | dict(HOME=T + "/home", PATH=T + "/bin:/usr/bin", XDG_RUNTIME_DIR=R, XDG_STATE_HOME=T + "/state", XDG_DATA_HOME=T + "/data", XDG_CACHE_HOME=T + "/cache", XDG_CONFIG_HOME=T + "/config", LANG="C.UTF-8", TZ="America/New_York",
    DBUS_SESSION_BUS_ADDRESS="unix:path=/nowhere", DBUS_SYSTEM_BUS_ADDRESS="unix:path=/nowhere", QS_DISABLE_CRASH_HANDLER="1", QS_DISABLE_FILE_WATCHER="1", __EGL_VENDOR_LIBRARY_FILENAMES="/usr/share/glvnd/egl_vendor.d/50_mesa.json")
log = open(T + "/log", "w")
def start(*a, **k): ran.append(subprocess.Popen(a, **{"env": env, "stdout": log, "stderr": log, "stdin": subprocess.DEVNULL, **k})); return ran[-1]
def end():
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
        time.sleep(.02)
    return got

# A sound system without any sound: something to hear with, a microphone, and a program that can listen to it
nodes = ("node.name = test-sink media.class = Audio/Sink", "node.name = test-mic media.class = Audio/Source", 'node.name = chat application.name = "Voice chat" media.class = Stream/Input/Audio')
write("sound.conf", '''context.properties = { core.daemon = true core.name = pipewire-0 support.dbus = false }
context.spa-libs = { audio.convert.* = audioconvert/libspa-audioconvert support.* = support/libspa-support }
context.modules = [ ''' + " ".join("{ name = libpipewire-module-" + m + " }" for m in ("protocol-native", "metadata", "spa-node-factory", "client-node", "access", "adapter", "link-factory")) + ''' ]
context.objects = [ { factory = metadata args = { metadata.name = default metadata.values = [ { key = default.audio.sink type = "Spa:String:JSON" value = { name = test-sink } } { key = default.audio.source type = "Spa:String:JSON" value = { name = test-mic } } ] } }
  { factory = spa-node-factory args = { factory.name = support.node.driver node.name = driver priority.driver = 20000 } }
''' + "\n".join("  { factory = adapter args = { factory.name = support.null-audio-sink " + n + " audio.position = [ FL FR ] object.linger = true adapter.auto-port-config = { mode = dsp monitor = true position = preserve } } }" for n in nodes) + " ]\n")

# ---- the screen, with a real keyboard and a real mouse
write("field.kdl", re.sub(r"(?m)^(include|spawn-sh-at-startup) .*$", "", open(OS + "/etc/niri/config.kdl").read()).replace("/usr/lib/astrid", T + "/bin") + '\noutput "headless-1" { scale 1.5; }\n')
nodes = [n for n in sorted(os.listdir("/dev/dri")) if n.startswith("renderD") and open(f"/sys/class/drm/{n}/device/vendor").read().strip() != "0x10de"][:1]        # Mesa would open every chip there is, and wake the large one
e = start("bwrap", "--dev-bind", "/", "/", "--tmpfs", "/dev/dri", *(x for n in nodes for x in ("--dev-bind", "/dev/dri/" + n, "/dev/dri/" + n)), "--die-with-parent", FIELD, "box_host", "--ignored", "--nocapture", "--test-threads", "1", env=dict(env, BOX_CONFIG=T + "/field.kdl"), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
line = next(l for l in e.stdout if "ready " in l).split(); env.update(WAYLAND_DISPLAY=line[-2], NIRI_SOCKET=line[-1]); threading.Thread(target=lambda: [log.write(l) for l in e.stdout], daemon=True).start()
def niri(m):
    with socket.socket(socket.AF_UNIX) as c: c.settimeout(5); c.connect(env["NIRI_SOCKET"]); c.sendall(json.dumps(m).encode() + b"\n"); return json.loads(c.makefile().readline())["Ok"]
def do(name, /, **a): niri({"Action": {name: a}})
field = {}
def watch():
    c = socket.socket(socket.AF_UNIX); c.connect(env["NIRI_SOCKET"]); c.sendall(b'"EventStream"\n')
    for m in map(json.loads, c.makefile()): field.update(m.get("FieldChanged", {}))
threading.Thread(target=watch, daemon=True).start()
def hand(words): e.stdin.write(words + "\n"); e.stdin.flush(); time.sleep(.04)
CODES = {c: n for row, first in (("1234567890-", 2), ("qwertyuiop", 16), ("asdfghjkl", 30), ("zxcvbnm", 44)) for n, c in enumerate(row, first)} | {" ": 57, "`": 41, "esc": 1, "back": 14, "tab": 15, "enter": 28, "shift": 42, "ctrl": 29, "f2": 60, "right": 106, "left": 105, "up": 103, "down": 108, "super": 125}
def key(*k): hand("press " + " ".join(str(CODES[x]) for x in k))
def types(t): [key(c) for c in t]
def pastes(t): subprocess.run(["wl-copy", "--", t], env=env, check=True); time.sleep(.1); key("ctrl", "v"); time.sleep(.2)      # the clipboard of this screen, not the person's
def click(x, y): hand(f"point {round(x)} {round(y)}"); hand("click")
def rest(): wait("it stands still", lambda: not niri_field()["moving"]); time.sleep(.1)
def niri_field(): return field
def spaces(): return sorted(niri("Workspaces")["Workspaces"], key=lambda w: w["idx"])
def names(): return [w["name"] for w in spaces()]
def present(): return next(i for i, w in enumerate(spaces()) if w["is_focused"])
def windows(): return {w["title"]: w["id"] for w in niri("Windows")["Windows"]}
def focused(): return next((w["title"] for w in niri("Windows")["Windows"] if w["is_focused"]), None)
def surfaces(): return {l["namespace"]: l for l in niri("Layers")["Layers"]}
def say(words):
    with socket.socket(socket.AF_UNIX) as c: c.settimeout(5); c.connect(R + "/astrid/line.sock"); c.sendall(words.encode() + b"\n"); return json.loads(c.makefile().readline())
def state(): s = say("state"); s["say"] = re.sub(r"^Screen photographed \(p\d+( and \d more)?\)(\. )?", "", s["say"]); return s      # the pictures of this test are said too, for some seconds
def becomes(what, **want): return wait(lambda: f"{what}: {want}, but {state()}", lambda: (s := state()) and all(s[k] == v for k, v in want.items()) and s)
def grab(): return subprocess.run(["grim", "-t", "ppm", "-"], env=env, check=True, stdout=subprocess.PIPE).stdout[-2560 * 1600 * 3:]
def picture(name):
    # each by a program of another name, or the shell would take them for one that looks again and again
    if PICTURES: os.makedirs(PICTURES, exist_ok=True); p = f"{T}/bin/p{len(os.listdir(T + '/bin'))}"; os.symlink("/usr/bin/grim", p); subprocess.run([p, f"{PICTURES}/{name}.png"], env=env, check=True)
def quiet(): wait("nothing is said", lambda: not say("state")["say"], 12)
def opens(title, app="foot", ground="14181c", text=""):
    write(title, text or title); start("foot", "--config=/dev/null", "-a", app, "-T", title, "-o", f"colors-dark.background={ground}", "-o", "main.pad=28x24", "-o", "main.font=monospace:size=13", "sh", "-c", 'cat "$1"; exec sleep 600', "sh", f"{T}/{title}"); wait(title + " is there", lambda: title in windows())
def done(what): print("ok    ", what, flush=True)

def day():
    opens("Plan", "org.gnome.TextEditor", "1b1a17", "Harbor district\n\n  1  walk the pier at low tide\n  2  ask for the old maps\n  3  draw what is missing\n"); rest(); opens("Notes"); opens("Pictures", "org.gnome.Nautilus", "17191d"); rest()
    do("Field", what="new-flare"); opens("Garden", "firefox", "16201a", "Tomatoes\n\n  sow in March, plant in May\n"); do("Field", what="new-flare"); opens("Bridge", "blender", "1d1b22"); do("FocusWorkspace", reference={"Index": 1}); rest()

    # ---- names
    key("super", "z"); rest(); becomes("what stands below them", names=["Text Editor", "Firefox", "Blender", "New Flare"]) if os.path.exists("/usr/share/applications/org.gnome.TextEditor.desktop") else None; quiet(); picture("1-afar")
    key("f2"); becomes("F2 alone asks for the name (the engine needs f2.patch)", naming=True, open=False); time.sleep(.2); types("harbor"); picture("2-naming"); key("enter"); wait(lambda: f"the engine has it: {names()}", lambda: names()[0] == "harbor"); becomes("it is over", naming=False, names=["harbor", "Firefox", "Blender", "New Flare"])
    time.sleep(.2); key("right"); wait("the arrows are the engine's again", lambda: present() == 1); rest(); at = field["flares"][2]["rect"]; x, y = at["x"] + at["width"] / 2, at["y"] + at["height"] + 22
    click(x, y); wait("a click on a name chooses that Flare", lambda: present() == 2); assert field["distance"] == 1; time.sleep(.6); hand(f"point {round(x)} {round(y)}"); hand("click"); hand("click"); becomes("a double click gives a name", naming=True); time.sleep(.2); types("harbor")
    becomes("another one has it", say='Another Flare is called "harbor"'); time.sleep(.2); picture("3-taken"); key("enter"); time.sleep(.2); assert state()["naming"] and names()[2] is None; types(" 2"); key("enter"); wait("then it is free", lambda: names()[2] == "harbor 2")
    key("super", "f2"); becomes("with Super too", naming=True); time.sleep(.2); key("esc"); becomes("Escape leaves it", naming=False); assert names()[2] == "harbor 2" and field["distance"] == 1
    # What only Qt's own JavaScript, a real clipboard and the engine show. Three lines stand in the box as they will be kept
    def renames(what, how, want): key("f2"); becomes(what, naming=True); time.sleep(.2); how(); picture("4-" + what); key("enter"); wait(lambda: f"{what}: {names()}", lambda: names()[2] == want)
    renames("emoji", lambda: pastes("🌊 surf 🌱"), "🌊 surf 🌱"); renames("one emoji", lambda: pastes("🌊"), "🌊"); renames("three lines", lambda: pastes("first line\nsecond line\nthird"), "first line second line third"); renames("small", lambda: types("bridge"), "bridge"); renames("capitals", lambda: (key("shift", "b"), types("ridge")), "Bridge"); renames("nothing", lambda: key("back"), None)
    for w, name in zip(spaces()[1:3], ("野菜の庭と春の計画", "A name that is so long that nobody will ever read all 60")): do("SetWorkspaceName", name=name, workspace={"Id": w["id"]})
    wait("other names", lambda: "野菜の庭と春の計画" in state()["names"]); quiet(); picture("4-names"); done("F2 and a double click give a name from afar, and the keys go where they should")

    key("enter"); rest(); assert field["distance"] == 0 and present() == 2; say("open harb"); becomes("the Line finds it", hits=[["harbor", "Goes to this Flare"], ["harb", "Asks Astrid"]]); time.sleep(.3); picture("5-line-flare"); key("enter"); wait("and goes there", lambda: present() == 0); rest(); assert field["distance"] == 0
    key("super", "z"); rest(); far = wait("from afar", lambda: len(n := state()["names"]) == 4 and n); key("super", " "); becomes("over the names", open=True, names=far); time.sleep(.2); picture("5-line-afar"); say("open garden"); becomes("a window", hits=[["Firefox: Garden", "Goes there, in 野菜の庭と春の計画"], ["garden", "Asks Astrid"]]); key("enter"); wait(lambda: f"in it, with the keys: {focused()} {field['distance']}", lambda: focused() == "Garden" and field["distance"] == 0); rest(); do("FocusWorkspace", reference={"Index": 1}); rest()
    key("super", "f2"); becomes("near, the Line asks", open=True, text="Name this Flare "); time.sleep(.3); types("pier"); time.sleep(.2); picture("6-line-name"); key("enter"); wait("the name", lambda: names()[0] == "pier"); becomes("said", say='This Flare is called "pier" now'); done("the Line goes to Flares and names them")

    # ---- the ways that it names
    quiet(); ids = windows(); do("FocusWindow", id=ids["Plan"]); rest(); time.sleep(10)        # nobody hears of what opens after sign-in
    do("SetWindowUrgent", id=ids["Pictures"]); becomes("a program wants the keyboard and does not get it", say="Asks for you: Files. Super+3"); time.sleep(.2); picture("14-asks"); key("super", "3"); becomes("called", say=""); do("SetWindowUrgent", id=ids["Garden"]); becomes("on another Flare", say="Asks for you: Firefox, in 野菜の庭と春の計画"); do("FocusWindow", id=ids["Plan"]); rest(); quiet()
    def takes(title): wait(title + " is hers", lambda: (do("Field", what="hold", id=ids[title]), time.sleep(.1), field["held"] == ids[title])[2]); rest()
    takes("Notes"); becomes("she works", say="Astrid is working in Terminal. Hold Esc to stop"); do("Field", what="let-go"); becomes("and lets go", say="Super+Tab: back to Text Editor"); time.sleep(.2); picture("7-back"); key("super", "tab"); wait(lambda: f"there: {focused()}", lambda: focused() == "Plan"); becomes("nothing more to say", say="")
    time.sleep(2.2); takes("Notes"); takes("Pictures"); do("Field", what="let-go"); s = wait("she used two", lambda: re.fullmatch(r"Super\+(\d): back to Text Editor", state()["say"])); time.sleep(.2); key("super", s[1]); wait(lambda: f"there: {focused()}", lambda: focused() == "Plan"); rest()
    time.sleep(2.2); takes("Garden"); assert present() == 1; do("Field", what="let-go"); becomes("from another Flare", say="Super+`: back to Text Editor"); time.sleep(.2); key("super", "`"); wait(lambda: f"there: {focused()}", lambda: focused() == "Plan"); rest(); done("Super+Tab, the number and Super+` lead back to where one was")
    say("open read"); assert ["Read Text Editor at rest", "Larger text beside your work"] in wait("it can be read", lambda: state()["hits"]), state(); say("close"); do("Field", what="delete-flare"); say("toggle"); assert state()["hits"][0] == ["Bring back pier", "It was just deleted"], state(); time.sleep(.3); picture("8-bring-back"); key("enter"); wait("it is there again", lambda: not any(f["deleted"] for f in field["flares"])); rest(); done("brings a deleted Flare back from the Line")

    # ---- the world and back
    do("FocusWindow", id=ids["Plan"]); rest(); before = [(f["workspace"], f["middle"]) for f in field["flares"]]; key("super", "z"); rest(); assert "astrid-world" not in surfaces(); key("super", "z"); time.sleep(.09); picture("9-world-half"); rest(); time.sleep(.3); quiet_world = state()["say"]; assert quiet_world.endswith("The world. Esc goes back"), quiet_world
    assert "astrid-world" in surfaces(); wait("nothing else is said", lambda: state()["say"] == "The world. Esc goes back", 9); picture("9-world"); key("esc"); time.sleep(.08); picture("9-world-back"); rest(); wait("its surface goes", lambda: "astrid-world" not in surfaces()); assert field["distance"] == 0 and focused() == "Plan" and [(f["workspace"], f["middle"]) for f in field["flares"]] == before; done("the world, and back to the same place")

    # ---- many Flares
    for i in range(4): do("Field", what="new-flare"); opens(f"More {i}", "org.gnome.Nautilus", "17191d")
    do("FocusWindow", id=ids["Plan"]); rest(); key("super", "z"); rest(); quiet(); picture("15-many"); at = spaces(); do("FocusWorkspace", reference={"Id": at[-1]["id"]}); rest(); key("f2"); becomes("the empty place gets a name too", naming=True); time.sleep(.2); types("later"); key("enter"); wait("and there is a new one behind it", lambda: names()[-2:] == ["later", None])
    key("f2"); becomes("once more", naming=True); time.sleep(.2); key("back"); key("enter"); wait("without a name it is as before", lambda: names()[-1] is None and "later" not in names()); key("esc"); rest(); assert focused() == "Plan"; done("many Flares, and the empty place")

    # ---- who listens and who looks, over a fullscreen program
    quiet(); do("FullscreenWindow", id=ids["Plan"]); wait("the closed Line goes", lambda: "astrid-line" not in surfaces()); assert "astrid-mark" not in surfaces()
    port = next(p for p in subprocess.run(["pw-link", "-o"], env=env, capture_output=True, text=True).stdout.split() if p.startswith("test-mic:")); listens = lambda *off: subprocess.run(["pw-link", *off, port, "chat:input_FL"], env=env, check=True); listens(); becomes("a program listens", say="Microphone on (Voice chat)"); since = time.monotonic(); wait("its sentence", lambda: {"astrid-line", "astrid-mark"} <= set(surfaces()))
    wait("and then the mark alone", lambda: "astrid-line" not in surfaces(), 7); assert "astrid-mark" in surfaces() and 3 < time.monotonic() - since < 6, time.monotonic() - since; time.sleep(2); assert "astrid-line" not in surfaces() and "astrid-mark" in surfaces(), "it stays as long as somebody listens"; picture("11-mark")
    gold = lambda: (p := grab()) and b"\xe2\xbd\x6c" in {p[(1556 * 2560 + x) * 3:(1556 * 2560 + x) * 3 + 3] for x in range(1224, 1336)}; assert gold(), "gold in the middle of it"
    write("shell.qml", 'import QtQuick\nimport Quickshell\nimport Quickshell.Wayland\nPanelWindow { anchors.bottom: true; margins.bottom: 10; exclusionMode: ExclusionMode.Ignore; implicitWidth: 400; implicitHeight: 60; color: "#f0f0f0"; WlrLayershell.namespace: "cover"; WlrLayershell.layer: WlrLayer.Overlay }'); cover = start("quickshell", "--no-color", "-p", T + "/shell.qml")
    wait("a program lays something above everything", lambda: "cover" in surfaces()); time.sleep(.3); picture("11-covered"); assert gold(), "nothing covers the mark (the engine needs mark.patch)"; cover.terminate(); cover.wait(); time.sleep(3); grab(); becomes("grim took a picture", say="Screen photographed, microphone on (grim and 1 more)"); time.sleep(.2); picture("12-photographed")
    click(1706.67 / 2, 1066.67 - 29); becomes("a click opens the Line", open=True); assert "astrid-mark" not in surfaces(); time.sleep(.2); picture("13-line-over"); key("esc"); becomes("and it goes", open=False); wait("the mark is there again", lambda: "astrid-mark" in surfaces())
    listens("-d"); wait("nobody listens any more", lambda: "astrid-mark" not in surfaces() and "astrid-line" not in surfaces(), 12); listens(); becomes("once more", say="Microphone on (Voice chat)"); time.sleep(.2); picture("10-microphone"); do("FullscreenWindow", id=ids["Plan"]); rest(); assert "astrid-mark" in surfaces(), "also where the Line says it all the time"; time.sleep(.3); picture("10-near"); done("over a fullscreen program: the sentence for 4 s, then a mark of its own size as long as somebody listens")

def islands():
    # ---- the islands: with the mouse, and with the keys alone
    ids = windows(); do("FocusWindow", id=ids["Plan"]); rest(); quiet(); did = lambda n: open(f"{T}/{n}").read() if os.path.exists(f"{T}/{n}") else ""; at = lambda x, y: grab()[(round(y * 1.5) * 2560 + round(x * 1.5)) * 3:][:3]
    key("super", "a"); becomes("the quick actions", island="right"); time.sleep(.5); picture("16-quick"); dark = at(1515, 240); click(1595, 202); wait("the other theme", lambda: did("config/astrid/theme") == "light\n"); wait(lambda: f"at once: {at(1515, 240)}", lambda: min(at(1515, 240)) > 200 > 60 > max(dark)); picture("16-light"); assert state()["island"] == "right", "it stays open"
    glass = at(1515, 480); click(1595, 244); wait("glass, and still day", lambda: did("config/astrid/theme") == "light glass\n"); wait(lambda: f"clear at once: {at(1515, 480)} after {glass}", lambda: at(1515, 480) != glass); time.sleep(.3); picture("16-glass"); click(1440, 244); wait("solid again", lambda: did("config/astrid/theme") == "light\n"); wait("as before", lambda: at(1515, 480) == glass)
    click(1467, 384); becomes("awake for an hour", awake=1); wait("the engine is told", lambda: "astrid-awake" in surfaces()); click(1383, 384); becomes("and no more", awake=0); wait("nor is the engine", lambda: "astrid-awake" not in surfaces())
    key("tab"); key("tab"); key("tab"); key("left"); wait("the keys do the same", lambda: did("config/astrid/theme") == "dark\n"); key("esc"); becomes("Escape", island=""); wait("the keys are the program's again", lambda: focused() == "Plan")
    say("say The tide turned"); becomes("a card", cards=["The tide turned"]); time.sleep(.4); picture("16-card"); click(1030, 77); becomes("put away", cards=[], say="")
    key("super", "shift", "a"); becomes("the middle one", island="middle"); time.sleep(.3); picture("16-middle"); key("super", "a"); becomes("one at a time", island="right"); key("super", "a"); becomes("the same key closes it", island=""); key("super", "a"); becomes("again", island="right"); key("super", " "); becomes("the Line has the keys", open=True, island=""); key("esc")
    # the camera and the microphone. Nothing real is opened or switched: who uses them comes from a file here, and so do the words for root
    there(eye="on", camera=["firefox"]); becomes("who looks", say="Camera on (Firefox)"); time.sleep(.5); picture("16-camera"); key("super", "a"); time.sleep(.5); picture("16-quick-camera")
    click(1367, 120); wait("off, by root", lambda: did("os-sys") == "camera off\n"); there(eye="off"); becomes("nobody looks", say=""); time.sleep(.4); picture("16-camera-off"); click(1367, 120); wait("on again is a question for root", lambda: did("os-sys") == "camera off\ncamera on\n"); there(eye="on")
    sounds = lambda: {n["info"]["props"].get("node.name"): [p.get("mute") for p in n["info"].get("params", {}).get("Props", []) if "mute" in p] for n in json.loads(subprocess.run(["pw-dump"], env=env, capture_output=True, text=True).stdout) if n.get("type") == "PipeWire:Interface:Node"}; muted = lambda: sounds().get("test-mic") == [True]; assert not muted(); click(1537, 120); time.sleep(.5); picture("16-mute"); wait(lambda: f"nobody hears anything: {sounds()}", muted); click(1537, 120); wait("and again", lambda: not muted()); key("esc")
    say("card camera"); becomes("the card", open=True, card="camera"); wait("what it can change", lambda: "-l" in did("v4l2")); time.sleep(.4); picture("16-card-camera"); key("down"); key("down"); key("right"); wait(lambda: f"brighter: {did('v4l2')}", lambda: "-c brightness=" in did("v4l2")); key("up"); key("enter"); wait("a mirror", lambda: "av://v4l2:/dev/video" in did("mpv")); say("close"); there()
    click(85, 28); becomes("the windows", island="left"); time.sleep(.4); picture("16-left"); key("esc"); becomes("closed", island=""); assert focused() == "Plan"; done("the islands: theme, staying awake, cards that go, one open at a time, all with the keys too")

def door():
    """A pointer on the diamond: at the lock it looks, or says why not, and at the sign-in the people come. Door.qml as lock.qml and greet.qml set it up, which would need a session of their own."""
    shutil.copytree(OS + "/door", T + "/door"); looks = re.search(r"onLooked: (.*?)\s+//", open(OS + "/door/lock.qml").read())[1]; lock = "sees: root.sees; face: root.known; onLooked: " + looks + "; onSeesChanged: console.log('CAME sees', sees);"
    for what, known, ready, more, at, clicks in (("the lock", "true", "", lock, .50, [((853, 0), ["looks"])]), ("the lock without a face", "false", "{}", lock, .50, [((853, 0), ["sees No face is saved yet"])]), ("the lock without a camera", "false", "", lock, .50, [((853, 0), ["sees Type your password"])]),
            ("the sign-in", "false", "", "signIn: true; name: 'sam'; people: [{ name: 'sam', full: 'Sam Rivera' }, { name: 'ines', full: 'Ines Okafor' }]; onOpenedChanged: console.log('CAME opened', opened); onNameChanged: console.log('CAME name', name);", .54, [((640, 0), []), ((820, 0), ["opened true"]), ((853, 20), ["name ines"])])):
        write("door/try.qml", "import QtQuick\nimport Quickshell\nimport Quickshell.Wayland\nShellRoot { id: root; property bool known: %s; property string waits; property string sees; function look() { console.log('CAME looks') } QtObject { id: pam; property bool active: false } QtObject { id: faces; function text() { return '%s' } }\nPanelWindow { anchors { top: true; bottom: true; left: true; right: true } exclusionMode: ExclusionMode.Ignore; WlrLayershell.layer: WlrLayer.Overlay; WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive\nDoor { id: door; anchors.fill: parent; theme: '/none'; %s } } }" % (known, ready, more))
        log.flush(); was = os.path.getsize(T + "/log"); p = start("quickshell", "-n", "--no-color", "-p", T + "/door/try.qml"); time.sleep(2); came = lambda: re.findall(r"CAME (.*)", open(T + "/log", errors="replace").read()[was:]); had = len(came())
        for (x, y), want in clicks: click(x, 1066 * at + y); wait(lambda: f"{what}, a click at {x}: {came()[had:]}, not {want}", lambda: len(came()) >= had + len(want)); time.sleep(.4); got = came()[had:]; assert len(got) == len(want) and all(g.startswith(w) for g, w in zip(got, want)), (what, x, got, want); had = len(came())
        picture("20-" + what.replace(" ", "-")); p.terminate(); p.wait(5)
    done("a click on the diamond never stays without an answer")

# ---- the first steps: each goes on by what the person really does, and by nothing else. There is no network here, no other time zone and no Tailscale
def tour():
    write("bin/theme", f'#!/bin/sh\necho "$*" >> {T}/theme\necho "$1" > {T}/config/astrid/theme\n', 0o755); at = lambda what, step: becomes(what, tour=step)
    at("it comes by itself", "hello"); time.sleep(.6); picture("30-hello"); key("tab"); key("tab"); key("enter"); wait("a look is chosen with the keys", lambda: os.path.exists(T + "/theme")); time.sleep(.5); picture("31-look"); write("config/astrid/theme", "dark")
    key("shift", "tab"); key("shift", "tab"); key("enter"); s = wait("Enter begins", lambda: (t := state()["tour"]) != "hello" and t); assert s in ("wifi", "zone", "open"), s; time.sleep(.6); picture("32-first")
    if s == "wifi": say("tour"); at("from the beginning", "hello")
    for step in ("wifi", "zone"):
        if state()["tour"] == "hello": time.sleep(.3); key("enter"); time.sleep(.3)
        if state()["tour"] == step: time.sleep(.5); key("enter"); becomes("Enter opens what is needed: " + step, open=True, view="card", card=step, tour=step); key("esc"); becomes("closed", open=False); time.sleep(.3); key("tab"); key("enter"); wait("Skip goes on", lambda: state()["tour"] != step)
    at("the first thing to do", "open"); time.sleep(1.4); assert state()["tour"] == "open", "it goes on though nothing was done"; picture("33-open"); [(write("config/astrid/theme", l), time.sleep(.7), picture("33-" + l.replace(" ", "-"))) for l in ("light", "light glass", "dark glass", "dark")]; key("super", " "); becomes("the Line opens beside it", open=True, tour="open"); time.sleep(.3); picture("34-line"); key("esc"); becomes("and closes", open=False, tour="open")
    opens("Plan"); time.sleep(.3); picture("35-done"); at("something was opened", "names"); hand("down 125"); time.sleep(.8); picture("36-names"); hand("up 125"); at("the names were seen", "quick"); say("island right"); time.sleep(.5); picture("37-quick"); at("the quick actions were seen", "voice"); say("island right"); time.sleep(.5); picture("38-voice"); click(1707 - 24 - 372 + 60, 1067 - 24 - 22 - 16)
    at("the end", "end"); time.sleep(.5); picture("39-end"); assert not os.path.exists(T + "/config/astrid/first-done"); say("tour"); at("once more", "hello"); time.sleep(.5); key("esc"); at("Escape ends it", ""); wait("and it does not come again", lambda: os.path.exists(T + "/config/astrid/first-done")); assert "astrid-tour" not in surfaces(); done("the first steps go on by what one does, and end for good")
    say("card zone"); time.sleep(.8); picture("40-zone"); types("germany"); time.sleep(.4); picture("41-germany"); key("enter"); wait("the city waits for Super+Y", lambda: os.path.exists(T + "/os-sys") and "timezone Europe/Berlin" in open(T + "/os-sys").read()); becomes("and the Line is gone", open=False); done("a time zone is found by its country")

try:
    start("pipewire", "-c", T + "/sound.conf"); wait("the sound system", lambda: os.path.exists(R + "/pipewire-0")); time.sleep(.5)
    start("quickshell", "--no-color", "-p", T + "/shell"); wait("the Line", lambda: os.path.exists(R + "/astrid/line.sock"), 15); stop = time.monotonic() + 1.5
    while time.monotonic() < stop: assert "Volume" not in (s := state()["say"]), ("nobody has changed the volume", s); time.sleep(.03)
    subprocess.run(["pw-cli", "s", "test-sink", "Props", "{ channelVolumes: [ 0.064, 0.064 ] }"], env=env, stdout=subprocess.DEVNULL, check=True); becomes("now somebody has", say="Volume 40%"); done("the volume shows when it changes, not when the shell starts")
    [opens(n, a) for n, a in (("Plan", "org.gnome.TextEditor"), ("Notes", "foot"), ("Pictures", "org.gnome.Nautilus"))] if PART == "islands" else None if PART == "tour" else day(); tour() if PART == "tour" else None; PART in ("rest", "tour") or islands(); PART in ("rest", "tour") or door()
    bad = [l for l in open(T + "/log") if any(w in l for w in ("TypeError", "ReferenceError", "Binding loop", "is not a type"))]; assert not bad, bad; print("The shell and the field work together")
except BaseException:
    print("\n".join(l for l in open(T + "/log", errors="replace").read().splitlines() if "PeerClosed" not in l)[-2500:], file=sys.stderr); raise
PY
