#!/bin/bash
# The whole of the pieces for a day, on a screen that nobody sees: the real shell, the real keeper with its real sources, the real view, and a stand-in for
# Astrid's core that plays recorded replies. Stand-ins as well for every program that would touch the person's things. Needs quickshell, grim, wtype, python3 and
# sway, or FIELD=the engine of laptop/field built as a hidden screen and foot; where they are missing (a Mac) it runs in the container astrid-lab. About a minute.
# PICTURES=FOLDER keeps the pictures
set -u; here=$(cd "$(dirname "$0")" && pwd); os=$(dirname "$here")
if ! command -v quickshell >/dev/null; then
    lab=astrid-lab; there=/tmp/check-pieces-$$; trap 'docker exec $lab rm -rf $there' EXIT
    docker exec $lab mkdir -p $there/pictures && COPYFILE_DISABLE=1 tar --no-xattrs -c -C "$os" shell pieces bin units etc | docker exec -i $lab tar -x -C $there 2>/dev/null
    docker exec -e PICTURES=$there/pictures $lab $there/pieces/check-pieces.sh "$@"; e=$?; [ -z "${PICTURES:-}" ] || { mkdir -p "$PICTURES"; docker cp -q $lab:$there/pictures/. "$PICTURES"; }; exit $e
fi
exec python3 - "$os" "$@" <<'PY'
import atexit, json, os, re, select, shutil, signal, socket, subprocess, sys, tempfile, threading, time
OS = sys.argv[1]; T = tempfile.mkdtemp(prefix="pieces-"); R, FIELD, PICTURES, ran, over = T + "/run", os.environ.get("FIELD"), os.environ.get("PICTURES"), [], []
os.makedirs(R + "/astrid", 0o700); os.chmod(R, 0o700); os.makedirs(T + "/home/Downloads")
def write(name, text, mode=0o644): os.makedirs(os.path.dirname(f"{T}/{name}"), exist_ok=True); open(f"{T}/{name}", "w").write(text); os.chmod(f"{T}/{name}", mode)
def changed(name, *pairs):
    t = open(f"{T}/{name}").read()
    for a, b in pairs: assert a in t, (name, a); t = t.replace(a, b)
    write(name, t)
def read(name):
    try: return open(f"{T}/{name}").read()
    except OSError: return ""

# ---- the system as it is installed, in a folder of its own. The view gets one door more, through which this asks what a card shows
for d in "shell", "pieces": shutil.copytree(f"{OS}/{d}", f"{T}/{d}")
changed("shell/Core.qml", ('"/usr/lib/astrid/pipe"', f'"python3", "{OS}/bin/pipe"')); v = read("shell/view.qml").rstrip().replace("/usr/share/astrid/shell", T + "/shell")
write("shell/view.qml", v[:-1] + '    IpcHandler { target: "test"; function ask(what: string): string { try { return JSON.stringify(eval(what)) ?? "null" } catch (e) { return "null" } } }\n}\n')
# The core, and when it sent each word
write("py/astrid/core.py", open(OS + "/shell/check-answer-core.py").read() + f'''
PIECES["tidy"] = """```piece
root = Card("Tidy the downloads", [l])
f = Source("files", {{in: "~/Downloads"}})
l = Table(f.rows, ["name", "size"], Do("file.trash", {{file: row.file}}))
```
Press a file and it goes."""
sent = emit
def emit(name, **d):
    if name == "chat:delta": print(json.dumps([time.time(), d["text"]]), file=open("{T}/deltas", "a"), flush=True)
    sent(name, **d)
''')
write("py/aiohttp.py", "class ClientSession: ws_connect = print"); write("py/astrid/__init__.py", ""); write("py/astrid/daemon.py", "from .core import running"); write("py/astrid/client.py", "from .core import Client"); os.makedirs(T + "/home/Astrid")
for n, what in {"systemctl": f'case "$*" in *pieces*) echo "$*" >> {T}/units;; esac', "wpctl": 'echo "Volume: 0.55"', "playerctl": "", "powerprofilesctl": "echo balanced", "pw-play": "", "pactl": "exec sleep 1000", "nmcli": "", "gdbus": "exec sleep 1000", "busctl": "", "firefox": "",
                "foot": "", "gio": '[ "$1" = trash ] && { b=$XDG_DATA_HOME/Trash; mkdir -p "$b/files" "$b/info"; for f in "$@"; do [ -f "$f" ] && mv "$f" "$b/files/" && printf "[Trash Info]\\nPath=%s\\n" "$f" > "$b/info/${f##*/}.trashinfo"; done; }; :', "xdg-open": "", "loginctl": "", "systemd-inhibit": "exec cat", "light": "echo 45%", "line": "", "box": "exit 1", "let-go": "", "halt": "", "swayidle": "exec sleep 1000"}.items(): write("bin/" + n, f'#!/bin/sh\necho "{n} $*" >> {T}/calls\n{what}\n', 0o755)
os.mkfifo(T + "/units")
os.makedirs(T + "/config/astrid", exist_ok=True); open(T + "/config/astrid/first-done", "w").close()      # no tour in between
env = dict(os.environ, HOME=T + "/home", PATH=f"{T}/bin:{os.environ['PATH']}", PYTHONPATH=T + "/py", CALLS=T + "/said", GOOD=OS + "/pieces/good", XDG_RUNTIME_DIR=R, XDG_CACHE_HOME=T + "/cache", XDG_STATE_HOME=T + "/state", XDG_DATA_HOME=T + "/data", XDG_CONFIG_HOME=T + "/config", LANG="C.UTF-8", TZ="America/New_York",
           QS_DISABLE_CRASH_HANDLER="1", QS_DISABLE_FILE_WATCHER="1", DBUS_SESSION_BUS_ADDRESS="unix:path=/nowhere", DBUS_SYSTEM_BUS_ADDRESS="unix:path=/nowhere", **({"__EGL_VENDOR_LIBRARY_FILENAMES": "/usr/share/glvnd/egl_vendor.d/50_mesa.json"} if FIELD else {"QT_QUICK_BACKEND": "software"}))
for k in "WAYLAND_DISPLAY", "DISPLAY", "SWAYSOCK", "NIRI_SOCKET", "BASH_ENV", "ENV": env.pop(k, None)
log = open(T + "/log", "w")
def start(*a, **k): ran.append(subprocess.Popen(a, **{"env": env, "stdout": log, "stderr": log, "stdin": subprocess.DEVNULL, **k})); return ran[-1]
def end():
    over.append(1)
    for p in reversed(ran): p.poll() is None and p.terminate()
    for p in ran:
        try: p.wait(3)
        except subprocess.TimeoutExpired: p.kill()
    shutil.rmtree(T, True)
atexit.register(end); signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
def wait(what, test, seconds=8, every=.02):
    stop = time.monotonic() + seconds
    while not (got := test()):
        if time.monotonic() > stop: raise AssertionError(what() if callable(what) else what)
        time.sleep(every)
    return got

# ---- the screen: the field itself, or sway with a stand-in for what the field says of it
def put(c, o):
    try: c.sendall(json.dumps(o).encode() + b"\n")
    except OSError: pass
ears, cards, middle = [], {}, []
def scene():
    rect = lambda x, y, w, h: dict(x=x, y=y, width=w, height=h)
    window = lambda i, title, app, first: dict(id=i, title=title, app_id=app, pid=1, workspace_id=1, is_focused=first, is_floating=False, is_urgent=False, focus_timestamp=None)
    for c in list(ears):
        put(c, {"WorkspacesChanged": {"workspaces": [{"id": 1, "idx": 1, "name": None, "output": "HEADLESS-1", "is_active": True, "is_focused": True, "active_window_id": 1}]}})
        put(c, {"WindowsChanged": {"windows": [window(1, "Inbox - Mozilla Firefox", "firefox", not middle), *(window(i, t, "astrid-piece", i in middle) for i, t in cards.items())]}})
        put(c, {"FieldChanged": {"distance": 0, "held": None, "stopped": False, "moving": False, "names": False, "flares": [{"workspace": 1, "rect": rect(0, 0, 1600, 1000), "deleted": False, "wide": False, "middle": middle or [1],
            "things": [{"id": i, "home": f"right:{k + 1}", "number": k + 1 if k < 9 else None, "zoom": 1 if i in middle else .57, "read": i not in middle, "rect": rect(1300, 20, 285, 265)} for k, i in enumerate([1, *cards])]}]}})
def ear(c):
    for m in map(json.loads, c.makefile()):
        if m == "Windows": put(c, {"Ok": {"Windows": [{"id": i, "title": t, "app_id": "astrid-piece"} for i, t in cards.items()]}}); continue
        put(c, {"Ok": "Handled"}); a = m.get("Action", {}) if isinstance(m, dict) else {}
        if m == "EventStream": ears.append(c); scene()
        elif "FocusWindow" in a: middle[:] = [a["FocusWindow"]["id"]]; tidy(); scene()
        elif "CloseWindow" in a: sway(f"[con_id={a['CloseWindow']['id']}]", "kill")
def sway(*a): return subprocess.run(["swaymsg", *a], env=env, capture_output=True, text=True).stdout
def tidy():       # as the field does it: what is called comes into the middle and gets the size it asks for, the others go to their homes
    for i in cards: sway(f"[con_id={i}]", *(["resize set 760 900, move absolute position 420 20, focus"] if i in middle else ["resize set 500 466, move absolute position 1080 20"]))
def tree():
    todo, new = [json.loads(sway("-t", "get_tree", "-r") or "{}")], {}
    while todo:
        n = todo.pop(); todo += n.get("nodes", []) + n.get("floating_nodes", [])
        if n.get("app_id") == "astrid-piece": new[n["id"]] = n["name"]
    if new != cards:
        cards.clear(); cards.update(new); had = list(middle); middle[:] = [i for i in middle if i in new]
        if had != middle: sway("[app_id=never]", "focus")
        scene()
if FIELD:
    config = re.sub(r"(?m)^(include|spawn-sh-at-startup) .*$", "", open(OS + "/etc/niri/config.kdl").read()).replace("/usr/lib/astrid", T + "/bin"); write("field.kdl", config + '\noutput "headless-1" { scale 1.6; }\n')
    nodes = [n for n in sorted(os.listdir("/dev/dri")) if n.startswith("renderD") and open(f"/sys/class/drm/{n}/device/vendor").read().strip() != "0x10de"][:1]        # Mesa in the engine would open every chip there is, and wake the large one
    e = start("bwrap", "--dev-bind", "/", "/", "--tmpfs", "/dev/dri", *(x for n in nodes for x in ("--dev-bind", "/dev/dri/" + n, "/dev/dri/" + n)), "--die-with-parent", FIELD, "box_host", "--ignored", "--nocapture", "--test-threads", "1", env=dict(env, BOX_CONFIG=T + "/field.kdl", QT_QUICK_BACKEND=""), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    line = next(l for l in e.stdout if "ready " in l).split(); env.update(WAYLAND_DISPLAY=line[-2], NIRI_SOCKET=line[-1]); threading.Thread(target=lambda: [log.write(l) for l in e.stdout], daemon=True).start()
else:
    env["NIRI_SOCKET"] = R + "/niri"; s = socket.socket(socket.AF_UNIX); s.bind(R + "/niri"); s.listen()
    def all():
        while True: threading.Thread(target=ear, args=(s.accept()[0],), daemon=True).start()
    threading.Thread(target=all, daemon=True).start(); write("sway", 'output * mode 1600x1000\noutput * bg #2b2a28 solid_color\ndefault_border none\ndefault_floating_border none\nfor_window [app_id="astrid-piece"] floating enable, border none, move absolute position 1080 20\nno_focus [app_id="astrid-piece"]\n')
    start("sway", "-c", T + "/sway", env=dict(env, WLR_BACKENDS="headless", WLR_RENDERER="pixman", WLR_LIBINPUT_NO_DEVICES="1"))
    env["WAYLAND_DISPLAY"] = wait("a screen", lambda: [f for f in os.listdir(R) if re.fullmatch(r"wayland-\d+", f)], 10)[0]; env["SWAYSOCK"] = wait("sway", lambda: [f"{R}/{f}" for f in os.listdir(R) if f.startswith("sway-ipc")])[0]
    p = start("swaymsg", "-m", "-t", "subscribe", '["window"]', stdout=subprocess.PIPE, text=True); threading.Thread(target=lambda: [tree() for _ in p.stdout], daemon=True).start()
FIELD or start("wtype", "-s", "600000")       # a keyboard that stays, or the window would lose it after each key
def niri(m):
    with socket.socket(socket.AF_UNIX) as c: c.settimeout(5); c.connect(env["NIRI_SOCKET"]); put(c, m); return json.loads(c.makefile().readline())["Ok"]
born, places = {}, {}                # when each window came, and what the engine says of each: "middle", or how large it is drawn at rest
def watch():
    c = socket.socket(socket.AF_UNIX); c.connect(env["NIRI_SOCKET"]); put(c, "EventStream"); names = {}
    for m in map(json.loads, c.makefile()):
        for w in m.get("WindowsChanged", {}).get("windows", []) + [x["window"] for x in [m.get("WindowOpenedOrChanged")] if x]: names[w["id"]] = w["title"]; born.setdefault(w["title"], time.time())
        for f in m.get("FieldChanged", {}).get("flares", []): f["deleted"] or places.update({names.get(t["id"]): "middle" if t["id"] in f["middle"] else t["zoom"] for t in f["things"]})
threading.Thread(target=watch, daemon=True).start()
def shown(): return {w["title"]: w["id"] for w in niri("Windows")["Windows"] if w["app_id"] == "astrid-piece"}

# ---- systemd, as far as the two units ask for it. The keeper knows its callers by their unit; here there are none, so it goes by their command line
def unit(name): t = open(f"{OS}/units/user/{name}.service").read(); w = re.search(r"(?m)^Environment=(.*)$", t); return dict(x.split("=", 1) for x in w[1].split()) if w else {}, "Restart=on-failure" in t and float(re.search(r"(?m)^RestartSec=(.*)$", t)[1])
def serve(name, begin, first):       # started by `first`; what ends with a fault starts again
    more, pause = unit(name); again = False
    while not over:
        if not again: first()
        p = live[name] = start(*begin, env=dict(env, **more), **({"preexec_fn": lambda: (os.dup2(door.fileno(), 3), os.set_inheritable(3, True)), "close_fds": False} if "view" not in name else {}))
        again = p.wait() not in (0, -15) and pause is not False; again and time.sleep(pause)
live = {}; door = socket.socket(socket.AF_UNIX); door.bind(R + "/astrid/pieces.sock"); door.listen(64); units = open(os.open(T + "/units", os.O_RDWR))
def wanted():
    while "start" not in units.readline(): pass
write("looks", ""); KEEPER = f'''import os, sys, time; sys.dont_write_bytecode = True; sys.path.insert(0, "{T}/pieces"); os.environ["LISTEN_PID"] = str(os.getpid()); import keeper, actions, sources
keeper.LINE, keeper.BOX, actions.BIN = "{T}/bin/line", "{T}/bin/box", "{T}/bin"
keeper.who = lambda pid: (lambda c: "view" if "view.qml" in c else "shell" if "{T}/shell" in c else "other")(open(f"/proc/{{pid}}/cmdline").read())
def counted(n, f): return lambda a: (print(time.time(), n, file=open("{T}/looks", "a")), f(a))[1]
sources.ALL = {{n: counted(n, f) for n, f in sources.ALL.items()}}; keeper.main()'''
threading.Thread(target=serve, args=("astrid-pieces", ("python3", "-s", "-c", KEEPER), lambda: select.select([door], [], [])), daemon=True).start()
threading.Thread(target=serve, args=("astrid-pieces-view", ("quickshell", "-n", "--no-color", "-p", T + "/shell/view.qml"), wanted), daemon=True).start()
def memory(name): return sum(int(x) for x in re.findall(r"(?m)^Pss:\s+(\d+)", open(f"/proc/{live[name].pid}/smaps_rollup").read())) / 1024

# ---- what a person does, and what is there then
def say(words):
    with socket.socket(socket.AF_UNIX) as c: c.settimeout(5); c.connect(R + "/astrid/line.sock"); c.sendall(words.encode() + b"\n"); return json.loads(c.makefile().readline())
def state(): return say("state")
CODES = dict(Escape=1, Tab=15, Return=28, ctrl=29, Delete=111)
def key(*k):                         # the last one, while the others are held. The field takes keys from a real keyboard only, so its hidden screen has one
    time.sleep(.12)
    if FIELD: e.stdin.write(f"press {' '.join(str(CODES[x]) for x in k)}\n"); e.stdin.flush(); time.sleep(.05)
    else: subprocess.run(["wtype", *(a for x in k[:-1] for a in ("-M", x)), "-k", k[-1]], env=env, check=True)
def ask(js):
    r = subprocess.run(["quickshell", "ipc", "-p", T + "/shell/view.qml", "call", "test", "ask", js], env=env, capture_output=True, text=True)
    try: return json.loads(r.stdout)
    except ValueError: return None
def card(name, what): return ask(f"{{ const c = cards[{json.dumps(name)}]; c ? (() => {{ {what} }})() : null }}")
def figures(name): return json.dumps(card(name, "return c.slots.map(s => s.d ?? null)"))
def picture(name):
    if PICTURES: os.makedirs(PICTURES, exist_ok=True); time.sleep(.5); subprocess.run(["grim", f"{PICTURES}/{name}.png"], env=env, check=True)
def index(): return {x["name"]: x for x in json.loads(read("state/astrid/pieces/index.json") or '{"pieces": []}')["pieces"]}
def piece(name): return read(f"home/Pieces/{name}.piece")
def hits(text): say("open " + text); return wait("the words are in the Line", lambda: (s := state())["text"] == text and [tuple(h) for h in s["hits"]])
def row(text, name, note): wait(lambda: f"{text}: {name} / {note}, but {state()}", lambda: (h := hits(text)) and h[0][0].startswith(name) and h[0][1].startswith(note), 6, .15); time.sleep(.3); key("Return")        # the words are there a moment before the keyboard is
def idle(): wait("she is done", lambda: not state()["busy"], 15)
def tell(words, name): say("ask " + words); wait(lambda: f"{name} is ready, but {index()}", lambda: name in index() and name in shown(), 12); idle()
def called(name): return places.get(name) == "middle" and card(name, "return c.called")
def done(what): print("ok    ", what, flush=True)

def day():
    N = "What slows this network"; say("ask show what slows this network recorded new"); wait("its window", lambda: N in shown()); assert state()["busy"] or len(piece(N)) < 400; at = next(t for t, w in map(json.loads, read("deltas").splitlines()) if "])" in w)
    print(f"        the title {1000 * (born[N] - at):.0f} ms after its line"); size = lambda: card(N, "return [c.called, c.width, c.height <= 466 && c.height > 440]"); early = size(); idle(); wait("it is kept", lambda: N in index()); picture("1-beside")
    assert early == size() == [False, 500, True], (early, size()); assert json.loads(read("deltas").splitlines()[0])[0] and "who = Table(" in piece(N); wait("true figures", lambda: re.search(r'"unit": "\w+/s"', figures(N)), 6); done("a sentence becomes a card that grows beside the work")
    key("Return"); wait("it comes into the middle", lambda: called(N)); assert not state()["open"]; wait("as wide as it likes", lambda: card(N, "return c.width") == 760); picture("2-middle"); done("Enter brings it into the middle")

    say("toggle"); say("ask make the bars thicker"); idle(); wait("the change is in the file", lambda: '"thick"' in piece(N)); wait("and in the card", lambda: '"thick"' in card(N, "return c.text")); assert list(index()) == [N] and "Stat" in piece(N), index(); picture("3-changed"); done("a change in words, in the same card")
    say("close"); row("undo", "Piece", "Undo"); wait("the file is as before", lambda: '"thick"' not in piece(N)); wait("and the card", lambda: '"thick"' not in card(N, "return c.text")); done("Undo takes it back")

    asked = len(read("said")); row("2 seconds tea", "Tea, 2 seconds", "Starts a timer"); wait("it runs", lambda: index().get("Tea", {}).get("armed") == "timer"); wait("its window", lambda: "Tea" in shown()); wait("it rings", lambda: "pw-play" in read("calls"), 6); wait("the Line says it", lambda: "Tea" in state()["say"]); picture("4-rang")
    assert "SendMessage" not in read("said")[asked:]; wait("it does not run any more", lambda: not index()["Tea"]["armed"]); done("a timer without a model rings")

    n = shown()[N]; niri({"Action": {"CloseWindow": {"id": n}}}); wait("closed", lambda: N not in shown()); assert piece(N); t = time.time(); row("slows", N, "Opens"); wait("it opens in the middle", lambda: called(N)); wait("with figures", lambda: re.search(r'"unit": "\w+/s"', figures(N)), 6); done("a kept piece is opened by its name")
    niri({"Action": {"CloseWindow": {"id": shown()[N]}}}); wait("closed", lambda: N not in shown()); born.pop(N); time.sleep(.3); t = time.time(); subprocess.run(["python3", OS + "/bin/piece", "open", N], env=env, check=True, stdout=log); wait("open", lambda: N in born); print(f"        a kept piece stands {1000 * (born[N] - t):.0f} ms after the word")

    G = "Tidy the downloads"; write("home/Downloads/old.txt", "old"); say("close"); tell("tidy my downloads", G); wait("the file in its row", lambda: "old.txt" in figures(G)); key("Return"); wait("in the middle", lambda: called(G)); wait("it can be pressed", lambda: card(G, "return c.armed")); time.sleep(.8)
    def press(): key("Return"); wait("a question in the Line", lambda: (s := state())["pending"] and s["open"])
    key("Tab"); press(); picture("5-question"); key("Return"); time.sleep(.3); assert os.path.exists(T + "/home/Downloads/old.txt"), "Enter must not answer"; key("Escape"); wait("no", lambda: not state()["pending"]); assert os.path.exists(T + "/home/Downloads/old.txt") and not state()["open"]; done("a press asks, Enter is no answer, Escape says no")
    time.sleep(.3); press(); time.sleep(.9); key("ctrl", "Return"); wait("it is in the trash", lambda: not os.path.exists(T + "/home/Downloads/old.txt")); assert os.path.exists(T + "/data/Trash/files/old.txt"); say("close"); row("undo", "Piece", "Undo"); wait("it is back", lambda: os.path.exists(T + "/home/Downloads/old.txt")); done("Ctrl+Enter says yes, and Undo brings the file back")

    say("close"); hits("tidy the"); key("ctrl", "Delete"); wait("thrown away", lambda: index()[G]["gone"] and G not in shown() and not piece(G)); say("close"); row("undo", "Piece", "Undo"); wait("it is back, and its window", lambda: piece(G) and G in shown())
    row("throw away tidy the downloads", "Throw away", ""); wait("away again", lambda: index()[G]["gone"]); row("tidy the", G, "Bring back"); wait("back by its name", lambda: piece(G) and G in shown()); done("thrown away and brought back")
    subprocess.run(["python3", OS + "/bin/piece", "throw", G], env=env, check=True, stdout=log); wait("away by the command", lambda: G not in shown()); say("close"); tell("tidy my downloads", G); key("Return"); wait("Enter brings it in", lambda: called(G)); done("asked for again under the name of one that was thrown away, it comes in with Enter")

    W = "What loads this network"; say("close"); say("ask the wrong one"); wait("the mistake is put right", lambda: "n.down)" in piece(W) and "dwn" not in piece(W), 12); idle(); assert read("said").count("SendAutomated") == 1; wait("the card has it", lambda: "dwn" not in (card(W, "return c.text") or "dwn")); picture("6-repaired"); done("a faulty line, and its repair")

    say("close"); row("1 minute egg", "Egg, 1 minute", "Starts"); wait("it runs", lambda: "Egg" in shown() and index()["Egg"]["armed"] == "timer"); was = set(shown()); assert len(was) >= 5, was; time.sleep(1.2); t = time.time(); live["astrid-pieces-view"].kill(); wait("the cards fall", lambda: not shown()); wait("all are back", lambda: set(shown()) == was, 10)
    print(f"        {len(was)} cards are back {1000 * (time.time() - t):.0f} ms after the view was killed"); wait("the timer goes on in its card", lambda: '"until": 1' in json.dumps(card("Egg", "return c.typed"))); picture("7-view-back"); done("the view is killed and comes back")
    say("close"); row("6 seconds rice", "Rice, 6 seconds", "Starts"); wait("it runs", lambda: index().get("Rice", {}).get("armed") == "timer"); n = read("calls").count("pw-play"); was = set(shown()); k = live["astrid-pieces"]; k.kill(); wait("another keeper", lambda: live["astrid-pieces"] is not k); wait("the timer still rings", lambda: read("calls").count("pw-play") > n, 12)
    assert set(shown()) == was; niri({"Action": {"FocusWindow": {"id": shown()[N]}}}); t = time.time(); looks = lambda: [x.split()[1] for x in read("looks").splitlines() if float(x.split()[0]) > t]; wait("the card reads on", lambda: looks().count("net") > 1); done("the keeper is killed, and the timer still rings")

    write("run/astrid-locked", "locked"); time.sleep(1.5); t = time.time(); time.sleep(4); assert not looks(), f"looks behind the lock: {looks()}"; write("run/astrid-locked", ""); wait("it reads again", lambda: "net" in looks(), 4); done("behind the lock nothing is read, after it at once")
    time.sleep(1.5); print(f"        memory: the keeper {memory('astrid-pieces'):.0f} MB, the view with {len(shown())} cards {memory('astrid-pieces-view'):.0f} MB")

try:
    if FIELD: start("/usr/bin/foot", "sleep", "1000"); wait("some work beside which a card stands", lambda: "middle" in places.values())
    start("quickshell", "--no-color", "-p", T + "/shell"); wait("the Line", lambda: os.path.exists(R + "/astrid/line.sock"), 15); time.sleep(1); day()
except BaseException as e:
    if not isinstance(e, SystemExit):
        import traceback; traceback.print_exc()
        try: picture("stopped"); print("the Line:", state(), "\nthe pieces:", index(), "\nwindows:", shown(), places)
        except Exception: pass
        log.flush(); print("\n".join(l for l in read("log").splitlines() if not re.search(r"pw\.conf|INFO|PeerClosed|wl_keyboard|libEGL|MESA", l))[-3000:]); print("STOPPED")
    sys.exit(1)
print("The day went as it should")
PY
