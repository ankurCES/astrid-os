#!/bin/sh
# check-line.sh [SHELL FOLDER]   Starts the Line on a screen that nobody sees, with a stand-in for niri, for the helper that changes the system
# and for the programs, then uses it over line.sock and with keys. Needs quickshell, sway, grim, foot, wtype, dbus-daemon and python3. Takes about 50 seconds
exec python3 - "$(cd "${1:-$(dirname "$0")}" && pwd)" <<'PY'
import importlib.util, json, os, re, shutil, socket, subprocess, sys, tempfile, threading, time
T = tempfile.mkdtemp(prefix="line-"); R, home, ran = T + "/run", T + "/home", []
os.mkdir(R, 0o700); os.makedirs(home + "/Documents"); os.makedirs(T + "/config/astrid", exist_ok=True); open(T + "/config/astrid/first-done", "w").close(); os.makedirs(T + "/share/applications"); open(home + "/Documents/lisbon plan.txt", "w").close(); open(home + "/Documents/a\n--lisbon", "w").close()
for name, rest in {"Firefox": "Exec=firefox %u\nGenericName=Web Browser", "Blender": "Exec=blender %f", "Htop": "Exec=htop\nTerminal=true"}.items():
    open(f"{T}/share/applications/{name.lower()}.desktop", "w").write(f"[Desktop Entry]\nType=Application\nName={name}\n{rest}\n")
# The way out of the computer is a stand-in that refuses, and what is said then goes into a file
shutil.copytree(sys.argv[1], T + "/shell"); os.symlink(sys.argv[1] + "/../pieces", T + "/pieces"); t = open(T + "/shell/Hits.qml").read(); assert "/usr/lib/astrid/line say" in t; open(T + "/shell/Hits.qml", "w").write(t.replace("/usr/lib/astrid/line", T + "/bin/line")); os.mkdir(T + "/bin")
t = open(T + "/shell/Facts.qml").read(); assert "/usr/lib/astrid/uses" in t; pw = "readonly property var links: Pipewire.linkGroups.values"; assert pw in t; open(T + "/links", "w").write("[]"); open(T + "/shell/Facts.qml", "w").write(t.replace("/usr/lib/astrid/uses", T + "/bin/uses").replace("/run/astrid/door/who.json", T + "/door/who.json").replace(pw, f'property var links: []; property FileView pw_: FileView {{ path: "{T}/links"; watchChanges: true; onFileChanged: reload(); onLoaded: f.links = JSON.parse(text()).map(g => Object.assign(g, {{ state: PwLinkState.Active }})) }}'))      # no PipeWire here: who takes what is in this file
os.mkdir(T + "/door"); open(T + "/door/who.json", "w").write("{}"); open(T + "/uses", "w").close(); open(T + "/bin/uses", "w").write(f"#!/bin/sh\nexec tail -n +1 -f {T}/uses\n"); os.chmod(T + "/bin/uses", 0o755)
t = open(T + "/shell/Line.qml").read(); assert "return { open: open," in t; open(T + "/shell/Line.qml", "w").write(t.replace("return { open: open,", "return { inside: Facts.inside, open: open,"))      # what the world says of it cannot be seen from here
for name, ends in ("systemctl", 1), ("line", 0): open(f"{T}/bin/{name}", "w").write(f'#!/bin/sh\necho "{name} $*" >> {T}/out\nexit {ends}\n'); os.chmod(f"{T}/bin/{name}", 0o755)
env = dict(os.environ, HOME=home, PATH=T + "/bin:" + os.environ["PATH"], XDG_RUNTIME_DIR=R, XDG_DATA_HOME=T + "/data", XDG_DATA_DIRS=T + "/share", XDG_STATE_HOME=T + "/state", XDG_CACHE_HOME=T + "/cache", XDG_CONFIG_HOME=T + "/config", LANG="C.UTF-8",
           NIRI_SOCKET=R + "/niri", ASTRID_ROOT_SOCK=R + "/root", WLR_BACKENDS="headless", WLR_RENDERER="pixman", WLR_LIBINPUT_NO_DEVICES="1", QT_QUICK_BACKEND="software", QS_DISABLE_CRASH_HANDLER="1", QS_DISABLE_FILE_WATCHER="1")
for k in "WAYLAND_DISPLAY", "DISPLAY", "SWAYSOCK", "DBUS_SESSION_BUS_ADDRESS": env.pop(k, None)

actions, asked, watchers, events = [], [], [], []
def put(c, o): c.sendall(json.dumps(o).encode() + b"\n")
def niri(c, m):
    put(c, {"Ok": "Handled"})
    if m != "EventStream": actions.append(m["Action"]); return
    events.append(c); put(c, {"WorkspacesChanged": {"workspaces": [{"id": 1, "idx": 1, "name": None, "output": "HEADLESS-1", "is_active": True, "is_focused": True, "active_window_id": 1}]}})
    put(c, {"WindowsChanged": {"windows": [window(i, t, a) for i, t, a in ((1, "Inbox - Mozilla Firefox", "firefox"), (2, "Garden.blend", "blender"), (3, "One\nline\u202e only", "x"))]}})
def window(i, title, app): return {"id": i, "title": title, "app_id": app, "pid": i, "workspace_id": 1, "is_focused": i == 1, "is_floating": False, "is_urgent": False, "focus_timestamp": {"secs": max(0, 9 - i), "nanos": 0}}
def opens(i, title, app): put(events[-1], {"WindowOpenedOrChanged": {"window": window(i, title, app)}})
# the field: which windows have a home, where each is drawn, and what is in the middle
def field(homes, middle=(1,), names=False, guest=None, distance=0, wide=False, held=None, stopped=False, other=(), gone=False):
    thing = lambda i, r=(0, 0, 9, 9): {"id": i, "home": "left:1", "number": 1, "rect": dict(zip(("x", "y", "width", "height"), r)), "zoom": 1, "read": False}
    put(events[-1], {"FieldChanged": {"distance": distance, "held": held, "stopped": stopped, "moving": False, "names": names, "guest": guest, "flares": [{"workspace": 1, "rect": dict(zip(("x", "y", "width", "height"), (0, 0, 1600, 1000))), "deleted": False, "middle": list(middle), "wide": wide,
        "things": [{"id": i, "home": f"{('left', 'right')[k % 2]}:{k // 2 + 1}", "number": k + 1 if k < 9 else None, "rect": dict(zip(("x", "y", "width", "height"), r)), "zoom": 1, "read": False} for k, (i, r) in enumerate(homes.items())]},
        {"workspace": 2, "rect": dict(zip(("x", "y", "width", "height"), (0, 0, 1600, 1000))), "deleted": gone, "middle": [], "wide": False, "things": [thing(i) for i in other]}]}})
def root(c, m):
    asked.append(m)
    if m["do"] == "watch": watchers.append(c); put(c, {"pending": None})
    if m["do"] == "states": put(c, {"states": [{"name": "20261227-211500", "when": 1798424100, "why": "before: install blender", "size": None}, {"name": "trip", "when": 1798427700, "why": "kept", "size": None}] + [{"name": f"2026122{d}-080000", "when": 1798434900 + d * 86400, "why": "before: update", "size": None} for d in (3, 1, 2)], "running": "now"})
    if m["do"] == "refuse": put(c, {"ok": True}); put(watchers[-1], {"pending": None})
told = []
def clerk(c, m): told.append(m); put(c, {"rows": []} if m["do"] == "names" else {"ok": True})
def serve(path, on):
    s = socket.socket(socket.AF_UNIX); s.bind(path); s.listen()
    def one(c):
        for line in c.makefile(): on(c, json.loads(line))
    def all():
        while True: threading.Thread(target=one, args=(s.accept()[0],), daemon=True).start()
    threading.Thread(target=all, daemon=True).start()
serve(R + "/niri", niri); serve(R + "/root", root)
def anew():
    """An update starts the root helper anew. It is heard again at once, however long it was heard before, or a question that waits for Super+Y would stand nowhere."""
    n = len(watchers); os.rename(R + "/root", R + "/r"); watchers[-1].shutdown(2); time.sleep(.2); os.rename(R + "/r", R + "/root"); wait("the helper is heard again", lambda: len(watchers) > n, 2.5)

def wait(what, test, seconds=5):
    end = time.monotonic() + seconds
    while not (got := test()):
        if time.monotonic() > end: raise AssertionError(what() if callable(what) else what)
        time.sleep(.03)
    return got
def start(*a, **k): ran.append(subprocess.Popen(a, env=env, **k)); return ran[-1]
def say(words):
    with socket.socket(socket.AF_UNIX) as c: c.settimeout(5); c.connect(R + "/astrid/line.sock"); c.sendall(words.encode() + b"\n"); return json.loads(c.makefile().readline())
def state(): return say("state")
def becomes(what, **want): return wait(f"{what}: {want}, but {state()}", lambda: (s := state()) and all(s[k] == v for k, v in want.items()) and s)
def hits(text): assert say("open " + text) == {"ok": True}; return [tuple(h) for h in becomes("the text is there", open=True, view="hits", text=text)["hits"]]
def key(*k): subprocess.run(["wtype", "-s", "150", *k], env=env, check=True)
# what is on the screen, without what lies in these rectangles, and without the clock and the cards below it: the minute may change in between, and a card goes by itself
def picture(without=(), clock=((500, 8, 600, 140),)):
    p = bytearray(subprocess.run(["grim", "-t", "ppm", "-"], env=env, check=True, stdout=subprocess.PIPE).stdout[-1600 * 1000 * 3:])
    for x, y, w, h in [*clock, *without]:
        for row in range(y, y + h): p[(row * 1600 + x) * 3:(row * 1600 + x + w) * 3] = bytes(w * 3)
    return p
def done(what): print("ok", what, flush=True)

try:
    log = open(T + "/log", "w")
    env["DBUS_SESSION_BUS_ADDRESS"] = start("dbus-daemon", "--session", "--nofork", "--print-address", stdout=subprocess.PIPE, text=True).stdout.readline().strip()
    open(T + "/sway", "w").write("output * mode 1600x1000\n"); start("sway", "-c", T + "/sway", stdout=log, stderr=log)
    env["WAYLAND_DISPLAY"] = wait("a screen", lambda: [f for f in os.listdir(R) if f.startswith("wayland-") and not f.endswith("lock")], 10)[0]
    shell = start("quickshell", "--no-color", "-p", T + "/shell", stdout=log, stderr=log)
    wait("line.sock", lambda: os.path.exists(R + "/astrid/line.sock"), 15); wait("it watches the helper", lambda: watchers); anew(); time.sleep(.5)

    assert os.stat(R + "/astrid").st_mode & 0o777 == 0o700 and os.path.exists(R + "/astrid/halted")
    becomes("closed at first", open=False, text="", hits=[], pending=False, notes=0, names=[])
    early = time.monotonic(); field({1: (300, 56, 1000, 880), 2: (20, 20, 200, 180)}); opens(9, "early", "x"); field({1: (300, 56, 1000, 880), 2: (20, 20, 200, 180), 9: (1380, 20, 200, 180)}); time.sleep(.7); assert state()["say"] == "", "nobody hears of the first windows after sign-in"
    put(events[-1], {"WindowClosed": {"id": 9}}); field({})
    say("toggle"); assert [h[0] for h in becomes("opens", open=True, view="hits", text="")["hits"]][:3] == ["Blender: Garden.blend", "x: One line only", "Firefox: Inbox"], state(); assert ["Firefox", "Opens"] in state()["hits"] and ["Keys", "Shows them"] in state()["hits"], state()   # hardly anything was used yet
    say("toggle"); becomes("closes", open=False)
    for bad in "nonsense", "card nope", "card ../shell", "card toString", "ask", "": assert "error" in say(bad), bad
    windows = [window(i, t, a) for i, t, a in ((1, "Inbox - Mozilla Firefox", "firefox"), (2, "Garden.blend", "blender"), (3, "One\nline\u202e only", "x"))]; put(events[-1], {"WindowsChanged": {"windows": []}}); becomes("an empty screen says how one begins", say="Super+Space opens and finds anything"); put(events[-1], {"WindowsChanged": {"windows": windows}}); becomes("nothing more is needed", say="")
    done("opens and closes")

    assert hits("firef") == [("Firefox: Inbox", "Goes there"), ("Firefox", "Opens"), ("firef", "Asks Astrid")], state(); assert hits("inbox")[0][0] == hits("firefox: inb")[0][0] == "Firefox: Inbox"
    field({1: (300, 56, 1000, 880), 2: (20, 20, 200, 180)}); wait("the number that Super would show", lambda: hits("garden")[0] == ("Blender: Garden.blend", "Goes there, Super+2")); field({})
    for word in "help", "keys", "shortcuts": assert hits(word)[0] == ("Keys", "Shows them"), (word, state())
    assert {h[0] for h in hits("settings")} >= {"Wi-Fi", "Bluetooth", "Sound", "Screen", "Power", "Model"}, state()
    assert hits("web brow")[0] == ("Firefox", "Opens"); assert hits("wifi")[0] == ("Wi-Fi", "Settings"); at = lambda t: time.strftime("%b %-d, %-I:%M %p", time.localtime(t)); day = lambda d: at(1798434900 + d * 86400); when, later = at(1798424100), at(1798427700); wait("kept states, which come a moment later, the newest first", lambda: [h for h in hits("undo") if h[0].startswith("Go back")] == [(f"Go back to {day(t)}", "Before: update") for t in (3, 2, 1)] + [("Go back to trip", later), ("Go back to " + when, "Before: install blender")]); assert hits("undo")[0][0] == "Ctrl+Z takes back the last thing", "one key too few must not ask to turn the system back"
    for word in "restore", "undo the update", "before the update": assert hits(word)[0] == (f"Go back to {day(3)}", "Before: update"), (word, state())
    n = len(asked); say("close"); hits("undo"); wait("reads the kept states again, there may be new ones", lambda: asked[n:] == [{"do": "states"}])
    assert hits("github.com")[0] == ("github.com", "Opens in Firefox"); assert "Opens in Firefox" not in [h[1] for h in hits("javascript:alert(1)")]
    long = "what is the weather in lisbon"; assert hits(long) == [(long, "Asks Astrid")]
    say("open lisbon"); wait("files", lambda: all([name, "In ~/Documents"] in state()["hits"] for name in ("lisbon plan.txt", "a --lisbon")))
    # more files with a common word than are looked at: the one with all the words is there all the same. fd is a stand-in here that stops like it
    open(T + "/bin/fd", "w").write("#!/usr/bin/python3\nimport os, sys\na = sys.argv[1:]; i = a.index('--'); words = [a[i + 1]] + [x[6:] for x in a[:i] if x.startswith('--and=')]\nprint(end=''.join(p + chr(0) for p in sorted(os.path.join(d, n) for d, _, l in os.walk(a[-1]) for n in l) if all(w in p.rpartition('/')[2].lower() for w in words))[:int(a[a.index('--max-results') + 1]) * 40])\n"); os.chmod(T + "/bin/fd", 0o755)
    os.mkdir(home + "/many"); [open(f"{home}/many/{i:04} minutes.txt", "w").close() for i in range(900)]; open(home + "/many/zz May minutes.txt", "w").close(); say("open may minutes"); wait("the one with both words", lambda: state()["hits"][0][0] == "zz May minutes.txt"); shutil.rmtree(home + "/many"); os.unlink(T + "/bin/fd")
    done("finds windows, programs, settings, states, addresses and files")

    # the words that people use, not only ours. And what the computer can do by itself is done by the Line
    for name, words in {"Wi-Fi": "connect to wifi, no internet, turn off wifi, my wifi", "Bluetooth": "connect my headphones, turn off bluetooth", "Sound": "no sound, check the sound", "Screen": "bigger letters, larger text, make text bigger, font size, zoom", "Keys": "what can you do, how do i, copy, split screen, minimize, menu",
                        "Screenshot": "take a screenshot, print screen", "Sign out": "log me out", "Sleep": "sleep mode", "Shut down": "off, turn of, switch off, turn off the computer, please shut down this computer", "Restart": "restart the computer, reboot now", "Lock": "lock the laptop", "Mail": "check my mail", "Files": "my files", "Notes": "my notes", "Install a program": "install, app store", "Remove a program": "uninstall", "Printers": "print, printer"}.items():
        for w in words.split(", "): assert hits(w)[state()["chosen"]][0] == name, (w, name, state())
    for w in "delete", "time", "print": assert not {h[0] for h in hits(w)} & {"Delete this Flare", "Forget this chat", "Start fresh once", "Screenshot"}, (w, state())
    for w in "remember", "bring everything back", "start", "open", "was", "sara", "stay": assert not any("fresh" in h[0] or "Bring" in h[0] for h in hits(w)), (w, state())      # nobody empties the next start by a word like that
    actions.clear(); hits("start fresh always"); key("-k", "Return"); time.sleep(.3); assert state()["open"] and not actions, "it wants a second Enter"
    assert {"Firefox", "Blender", "Htop"} == {h[0] for h in hits("apps")}; assert re.fullmatch(r"\d+:\d\d [AP]M, \w+, \w+ \d+", hits("what time is it?")[state()["chosen"]][0]), state()
    does = lambda words, *command: (actions.clear(), hits(words), key("-k", "Return"), wait(words, lambda: actions == [{"Spawn": {"command": list(command)}}]), becomes("is done", open=False)); sink = "@DEFAULT_AUDIO_SINK@"; loud = "wpctl set-mute \"$0\" 0; exec wpctl set-volume -l 1.0 \"$0\" \"$1\""
    does("set the volume to 40%", "sh", "-c", loud, sink, "40%"); does("louder", "sh", "-c", loud, sink, "10%+"); does("volume down", "wpctl", "set-volume", sink, "10%-"); does("mute", "wpctl", "set-mute", sink, "1"); does("turn the sound on", "wpctl", "set-mute", sink, "0"); does("brightness 50", "/usr/lib/astrid/light", "50%"); does("make it darker", "/usr/lib/astrid/light", "down")
    assert hits("close") [0] == ("Close Firefox: Inbox", "Super+W"), state(); does("close", "/usr/lib/astrid/shut", "1"); does("quit blender", "/usr/lib/astrid/shut", "2"); hits("install"); key("-k", "Return"); becomes("to be typed on", open=True, text="install ")
    done("knows what people say, and does by itself what needs nobody")

    for text, answer in {"12*3.5": "42", "15% of 80": "12", "80 + 15%": "92", "2^3^2": "512", "(1+2)*-3": "-9", "1,200/4": "300", "0.1+0.2": "0.3"}.items(): assert hits(text)[0] == ("= " + answer, "Copies it"), (text, state())
    for text in "7", "50%", "1/0", "192.0.2.7", "2+", "(1", "2 of 3", "2026-12-27": assert not any(h[0].startswith("= ") for h in hits(text)), (text, state())
    assert hits("What is 15% of 80?")[0] == ("= 12", "Copies it") and state()["chosen"] == 0, state(); key("-k", "Return"); becomes("says what it copied", open=False, say="15% of 80 = 12. Copied"); say("say")
    done("calculates")

    actions.clear(); hits("blender"); key("-k", "Return"); wait("goes to the window", lambda: {"FocusWindow": {"id": 2}} in actions); becomes("closes after that", open=False)
    hits("htop"); key("-k", "Return"); wait("opens a terminal program", lambda: {"Spawn": {"command": ["foot", "htop"]}} in actions)
    hits("firef"); key("-k", "Down", "-k", "Return"); wait("opens a program", lambda: {"Spawn": {"command": ["firefox"]}} in actions); becomes("says that it comes", say="Opening Firefox"); opens(9, "New", "firefox"); becomes("it is there", say=""); put(events[-1], {"WindowClosed": {"id": 9}}); assert hits("firef")[0][1] == "Goes there", "the open window stays first"
    say("close"); say("toggle"); n = len(actions); key("-k", "Delete", "-k", "Tab", "gard"); becomes("typing goes on after Tab", text="gard"); key("-M", "logo", "a", "-m", "logo"); time.sleep(.2); assert state()["text"] == "gard", "a letter with Super is no letter"; assert len(actions) == n, "Delete closes no window"
    hits("shut down"); key("-k", "Return", "-k", "Return"); wait("asks for a second Enter, later than a double press", lambda: state()["hits"][0][1] == "Press Enter again"); n = len(actions); key("-k", "Escape"); key("-k", "Escape"); becomes("Escape leaves", open=False); assert len(actions) == n, actions
    hits("shut down"); key("-k", "Return"); time.sleep(.6); key("-k", "Return"); wait("refused, and that is said", lambda: os.path.exists(T + "/out") and open(T + "/out").read() == "systemctl poweroff\nline say Not now, something still has to finish first. Try again in a moment\n")
    # What was asked for comes into the middle, also of a program that does not say so to the engine. Not where somebody types meanwhile
    there = {1: (300, 56, 1000, 880), 2: (20, 20, 200, 180)}; call = {"FocusWindow": {"id": 9}}
    def film(i): field(there | {i: (1380, 20, 200, 180)}); opens(i, "lisbon plan.txt", "mpv"); time.sleep(.8); put(events[-1], {"WindowClosed": {"id": i}})
    field(there); say("open lisbon plan"); wait("the file", lambda: state()["hits"][0][0] == "lisbon plan.txt"); actions.clear(); key("-k", "Return"); becomes("a file too says that it comes", say="Opening lisbon plan.txt"); time.sleep(.5); film(9); assert actions[1:] == [call] and state()["say"] == "", (actions, state())
    say("open lisbon plan"); wait("the file", lambda: state()["hits"][0][0] == "lisbon plan.txt"); actions.clear(); key("-k", "Return"); time.sleep(.5); key("a"); time.sleep(.4); film(9); assert call not in actions, "somebody typed"; film(9); assert call not in actions, "nobody asked for this one"
    say("open lisbon plan"); wait("the file", lambda: state()["hits"][0][0] == "lisbon plan.txt"); actions.clear(); key("-k", "Return"); opens(2, "lisbon plan.txt (~/Documents) - Text Editor", "blender"); wait("goes to the window that was there and took it", lambda: {"FocusWindow": {"id": 2}} in actions); becomes("and says no more", say=""); opens(2, "Garden.blend", "blender")
    os.mkdir(home + "/Documents/lisbon maps"); say("close"); say("open lisbon maps"); wait("a folder", lambda: state()["hits"][0] == ["lisbon maps", "Folder in ~/Documents"]); serve(R + "/astrid/sheets.sock", clerk); key("-k", "Return"); wait("is a sheet", lambda: told[-1:] == [{"do": "open", "at": home + "/Documents/lisbon maps"}])
    becomes("until it is there", say="Opening lisbon maps"); put(events[-1], {"WindowOpenedOrChanged": {"window": window(1, "lisbon maps - Mozilla Firefox", "firefox")}}); becomes("which can be a window that was there", say=""); opens(1, "Inbox - Mozilla Firefox", "firefox"); field({}); time.sleep(1)
    done("does what is chosen, by keys")

    say("ask how full is the disk"); becomes("asks", open=True, view="answer"); say("toggle"); becomes("the key means the next thing to ask for", open=True, view="hits", text=""); say("toggle"); becomes("closes", open=False); say("card keys"); say("toggle"); becomes("also over a card", open=True, view="hits", card=""); say("close")
    done("gives a question to Astrid")

    # who else is in this computer: beside what else is said, also beside a question. What the world may say of it: that nobody else is here only when everything was counted
    def counted(**o): f = open(T + "/uses", "a"); f.write(json.dumps({"camera": [], "microphone": [], "guests": [], "visit": "", "nobody": "", "missing": [], "away": ""} | o) + "\n"); f.close()
    counted(); becomes("nobody", say="", inside="Nobody else is in this computer"); counted(missing=["chat"]); becomes("not all is counted", inside="Nobody else sees this screen"); counted(missing=["page", "chat"]); becomes("and less", inside="")
    counted(visit="studio-mac is signed in here", missing=["chat"]); becomes("somebody is signed in", say="studio-mac is signed in here", inside="studio-mac is signed in here"); say("open"); becomes("also in the open one", open=True, say="studio-mac is signed in here"); say("close")
    put(watchers[-1], {"pending": {"id": "a9", "title": "Install Blender", "lines": [], "command": "x", "until": int(time.time()) + 60, "held": 0}}); becomes("a question, whole, before who is here", view="asks", say="Super+Y to allow: Install Blender. studio-mac is signed in here"); put(watchers[-1], {"pending": None}); becomes("answered", open=False, say="studio-mac is signed in here")
    counted(away="Phone looked at Blender, 2:10 to 2:25 PM"); becomes("once, when somebody is back", say="While you were away: Phone looked at Blender, 2:10 to 2:25 PM")
    # what a device did is said before who asks, and alone while it stands: it may be about that very device
    def asks(name): open(T + "/a", "w").write(json.dumps({"who": [], "asks": name and {"id": "n1", "name": name, "digits": "4768", "until": 9e9}})); os.rename(T + "/a", T + "/door/who.json")
    say("say"); asks("old-tablet"); becomes("a device asks", say="old-tablet asks to be let in"); counted(away="phone put old-tablet out for good, 2:23 PM"); becomes("first what happened", say="While you were away: phone put old-tablet out for good, 2:23 PM"); wait("then who asks", lambda: state()["say"] == "old-tablet asks to be let in", 8); say("say Something else"); becomes("beside other words it stands", say="old-tablet asks to be let in. Something else"); asks(None); becomes("it has gone", say="Something else"); say("say"); counted()
    counted(nobody="Everybody is out: somebody unknown"); becomes("everybody was put out", say="Everybody is out: somebody unknown", inside="Nobody gets in until you say so"); time.sleep(5); counted(nobody="Everybody is out: somebody unknown", missing=["chat"]); becomes("and for as long as it is so", say="Nobody gets in", inside="Nobody gets in until you say so"); counted(); becomes("until root lets them in", say="")
    say("reads Mail: a list of 14"); becomes("Astrid reads", say="Astrid reads Mail: a list of 14"); counted(nobody="Everybody is out: studio-mac"); soon = lambda what, words: wait(lambda: (what, state()), lambda: state()["say"] == words, 2.5); soon("that comes first", "Everybody is out: studio-mac"); counted(); soon("they may come in again", "")
    done("says who else is in this computer")

    cast = {"stream_id": 7, "session_id": 7, "kind": "WlrScreencopy", "target": {"Output": {"name": "HEADLESS-1"}}, "is_dynamic_target": False, "is_active": False, "pid": os.getpid(), "pw_node_id": None}
    put(events[-1], {"CastsChanged": {"casts": [cast]}}); time.sleep(.2); assert state()["say"] == "", state()
    put(events[-1], {"CastStartedOrChanged": {"cast": cast | {"is_active": True}}}); becomes("who takes the screen", say=f"Screen shared ({open('/proc/self/comm').read().strip()})"); lock = lambda: open(R + "/astrid-used").read(); wait("the lock screen can read it, without who", lambda: lock() == "Screen shared")
    put(events[-1], {"CastStopped": {"stream_id": 7}}); time.sleep(.5); assert state()["say"], "gone before anybody saw it"; becomes("is over", say="")
    me = open("/proc/self/comm").read().strip()
    # one more behind it is counted, and who has stopped goes, also while another one starts again and again
    def film(n, pid, on=True): put(events[-1], {"CastStartedOrChanged": {"cast": cast | {"stream_id": n, "session_id": n, "pid": pid, "is_active": on}}})
    film(7, os.getpid()); film(8, ran[0].pid); becomes("a second one", say=f"Screen shared ({open('/proc/self/comm').read().strip()} and 1 more)"); film(7, os.getpid(), False)
    for i in range(9): film(8, ran[0].pid, i % 2 == 1); time.sleep(.5)
    assert state()["say"] == "Screen shared (dbus-daemon)", state(); film(8, ran[0].pid, False); becomes("both are over", say=""); wait("and that it is over", lambda: lock() == "")
    # what the helper of the page records is said once, with the name of who looks. Without anybody on the page, and beside another one, it is said as it is
    def takes(n, name, on=True): open(T + "/links.w", "w").write(json.dumps([{"source": {"id": n}, "target": {"name": name, "ready": True, "properties": {"application.name": "python3.14"}}}])); os.rename(T + "/links.w", T + "/links"); time.sleep(.2); put(events[-1], {"CastStartedOrChanged": {"cast": cast | {"stream_id": n, "session_id": n, "pid": None, "pw_node_id": n, "is_active": on}}})
    eye = lambda on=True, takes=takes: takes(55, "astrid-eye", on); eye(); becomes("nobody is on the page", say="Screen shared (python3.14)"); eye(False); becomes("over", say="")
    looks = dict(guests=[{"kind": "page", "id": "v1", "name": "Phone", "thing": "Blender", "since": 1}], visit="Phone looks at Blender"); counted(**looks); becomes("somebody is", say="Phone looks at Blender"); eye(); time.sleep(.5); assert state()["say"] == "Phone looks at Blender" and lock() == "", state(); film(7, os.getpid()); becomes("and another program", say=f"Screen shared ({me}). Phone looks at Blender"); film(7, os.getpid(), False); becomes("over", say="Phone looks at Blender"); eye(False); takes(56, "python"); becomes("one that is called otherwise", say="Screen shared (python3.14). Phone looks at Blender"); takes(56, "python", False); becomes("over", say="Phone looks at Blender"); eye(); time.sleep(.3)
    open(T + "/links.w", "w").write("[]"); os.rename(T + "/links.w", T + "/links"); time.sleep(.5); assert state()["say"] == "Phone looks at Blender", ("another window is chosen there: niri says it runs while PipeWire knows nobody who takes it", state()); eye(); time.sleep(.3)
    counted(); time.sleep(.8); assert "Screen" not in state()["say"], state(); becomes("nobody is there any more, and it goes on", say="Screen shared (python3.14)"); eye(False); becomes("over", say="")
    # single pictures, of which only the engine knows. 2.3 and not 2 s: shell.qml starts line.sock anew when nobody asked for 2 s after 500 questions
    taken = lambda p: put(events[-1], {"ScreenTaken": {"pid": p}}); taken(os.getpid()); becomes("a picture was taken", say=f"Screen photographed ({me})"); time.sleep(2.3); assert state()["say"], "too short to read"; becomes("is over", say="")
    taken(2 ** 30); becomes("it was gone before one could look", say="Screen photographed (a program)"); film(8, ran[0].pid); becomes("a film says more", say="Screen shared (dbus-daemon and 1 more)"); film(8, ran[0].pid, False); becomes("both are over", say="")
    say("acting Astrid is looking at the screen"); taken(os.getpid()); becomes("that was not her", say=f"Screen photographed ({me}). Astrid is looking at the screen. Hold Esc to stop"); becomes("over", say="")
    done("says who records the screen")

    put(watchers[-1], {"pending": {"id": "a1", "title": "Install Blender", "lines": ["extra/blender 5.1-2, 412 MB"], "command": "pacman -S blender", "until": int(time.time()) + 60, "held": 0}})
    becomes("a change waits", pending=True); say("card wifi"); say("open x"); say("ask y"); becomes("nothing covers it", open=True, view="asks", hits=[], card="")
    key("-k", "Return"); becomes("Enter allows nothing", view="asks", pending=True); assert not [m for m in asked if m["do"] not in ("watch", "states")], asked
    key("-k", "Escape"); becomes("Escape refuses", pending=False); assert asked[-1] == {"do": "refuse", "id": "a1"}, asked
    done("asks before a change to the system")

    # inside of the thing it belongs to, in whole words, with a title only where it is needed. Not where nothing is seen, and not over the Line
    say("close"); homes = {1: (300, 56, 1000, 880), 2: (20, 20, 200, 180), 3: (1380, 20, 200, 180), 4: (20, 220, 200, 180), 5: (1500, 220, 80, 180), 6: (20, 420, 120, 180), 7: (1380, 420, 28, 180), 8: (-400, 620, 200, 180), 10: (1380, 620, 200, 180), 11: (20, 820, 200, 100), 12: (1380, 820, 200, 100)}
    for i, title, app in (4, "How to build a phased antenna on a balcony \u2014 Mozilla Firefox", "firefox"), (5, "tess@astrid:~/notes/2026/lisbon", "y"), (6, "tess@astrid:~/notes/2026/lisbon", "y"), (7, "narrow", "y"), (8, "outside", "x"), (10, "main - y", "y"), (11, "a" * 90, "org.example.Reader"), (12, "", ""): opens(i, title, app)
    field(homes); time.sleep(.5); line = (340, 953, 920, 36); seen = [r for i, r in homes.items() if i not in (7, 8)] + [line]; before, around = picture([line]), picture(seen); assert state()["names"] == []
    names = ["1 Firefox Inbox", "2 Blender", "3 x One line only", "4 Firefox How to\u2026", "5 y", "6 y lisbon", "9 y main", "Reader", "A program"]
    field(homes, names=True); becomes("names", names=names); time.sleep(.4); assert picture([line]) != before; q = picture(seen); w = [(i // 3 % 1600, i // 4800) for i in range(0, len(q), 3) if q[i:i+3] != around[i:i+3]]; assert not w, ("a name covers something else", len(w), min(w), max(w))
    field(homes, names=True, distance=1); becomes("from afar only the Flare", names=["Firefox"]); field(homes, names=True); say("open x"); becomes("not over the Line", open=True, names=[]); say("close"); becomes("again", open=False, names=names)
    field(homes); becomes("they go", names=[]); time.sleep(.3); assert picture([line]) == before
    # who works here from outside stands in the corner of that window, inside the frame around it, and nowhere else. Also when that window has a dialog, not from afar, and not when no window has those keys
    corner, pics = (310, 66, 150, 28), os.environ.get("PICS"); plain = picture([line, corner]); hand = lambda i, state="works", name="Phone": {"window": i, "name": name, "state": state}
    field(homes, guest=hand(1)); becomes("who works", names=["Phone works here"]); time.sleep(.4); assert picture([line]) != before and picture([line, corner]) == plain, "it stands elsewhere"; pics and subprocess.run(["grim", pics + "/guest.png"], env=env)
    field(homes, guest=hand(2, "waits")); becomes("or waits", names=["Phone waits"]); field(homes, guest=hand(99)); becomes("in a dialog", names=["Phone works here"]); field(homes, guest=hand(1, name='x” \u202eSuper+Y')); becomes("a name is foreign", names=["x Super Y works here"])
    field(homes, guest=hand(None)); becomes("no window has them", names=[]); field(homes, distance=1); becomes("from afar", names=["Firefox"]); time.sleep(.4); apart = picture([line]); field(homes, guest=hand(1), distance=1); time.sleep(.6); assert picture([line]) == apart, "it stands there from afar"; field(homes); becomes("and it goes", names=[]); time.sleep(.3); assert picture([line]) == before
    hair = lambda p: b"".join(p[(y * 1600 + 430) * 3:(y * 1600 + 740) * 3] for y in range(960, 980)); empty = lambda: len({hair(p)[i:i + 3] for p in [picture()] for i in range(0, 18600, 3)}) == 1; assert empty(), "nothing stands beside the mark"
    # the keys, also where nothing is open. And an empty Flare next to a full one says where everything is
    field({}, (), names=True); wait("keys", lambda: not empty()); field({}, ()); wait("and the mark alone again", empty)
    put(events[-1], {"WorkspacesChanged": {"workspaces": [{"id": i, "idx": i, "name": None, "output": "HEADLESS-1", "is_active": i == 2, "is_focused": i == 2, "active_window_id": None} for i in (1, 2, 3)]}}); field(homes); becomes("where everything is", say="Nothing is open here. Super+Page Up goes back to Firefox")
    put(events[-1], {"WorkspaceActivated": {"id": 1, "focused": True}}); becomes("back there", say="")
    done("writes numbers, names and keys while Super is held")

    base = {1: (300, 56, 1000, 880), 2: (20, 20, 200, 180), 3: (1380, 20, 200, 180)}; time.sleep(max(0, early + 11 - time.monotonic())); field(base)
    def comes(i, app, middle=(1,), home=True): opens(i, app, app); field(base | ({i: (20, 220, 200, 180)} if home else {}), middle)
    comes(20, "blender"); becomes("says that it is there", say="Ready: Blender. Super+4"); field(base | {20: base[2]}, (20,)); becomes("it was called", say="")
    comes(21, "blender", (21,)); comes(22, "blender", home=False); time.sleep(.8); assert state()["say"] == "", "not what came into the middle, not a dialog"
    opens(23, "a", "firefox"); comes(24, "y"); becomes("one at a time", say="Ready: y. Super+4"); since = time.monotonic(); wait("and not for long", lambda: not state()["say"], 8); assert time.monotonic() - since > 3
    comes(25, "firefox"); becomes("the next one", say="Ready: Firefox. Super+4"); field(base); becomes("it is gone", say="")
    opens(96, "Tests, garden", "foot"); field(base | {96: (20, 220, 200, 180)}); becomes("which tests, not that it is a terminal", say="Ready: Tests, garden. Super+4"); field(base); becomes("gone", say="")
    comes(27, "Super+Y to allow: Install Update"); becomes("a program that calls itself something else", say="Ready: Super+Y to allow: Insta… Super+4"); field(base); becomes("it is gone too", say="")
    done("says once that something new is there")

    # the outline of a program that is still to come: its name stands in it, for who stands before it also what can be done, and nothing says that it is there
    say("say"); opens(80, "Paint did not open\nEnter tries again. Super+W forgets it", "astrid-home"); rect = (1360, 60, 200, 300); field({1: (300, 56, 1000, 880), 80: rect}); time.sleep(.7); assert state()["say"] == "", state(); ink = lambda at: len({bytes(p[i:i + 3]) for p in [picture()] for y in range(at[1], at[1] + at[3]) for i in range((y * 1600 + at[0]) * 3, (y * 1600 + at[0] + at[2]) * 3, 3)})
    assert ink((1370, 190, 180, 40)) > 9 and ink((1360, 60, 200, 100)) == 1; assert hits("paint")[0] == ("Paint did not open", "Goes there, Super+2"), state(); say("close"); field({1: (1360, 60, 200, 300), 80: (300, 56, 1000, 880)}, (80,), names=True); becomes("only its number under Super, as its name stands in it", names=["1 Firefox", "2"]); time.sleep(.3); assert ink((500, 440, 600, 35)) > 9 and ink((500, 475, 600, 30)) > 9 and ink((1370, 190, 180, 40)) == 1
    field(base | {80: rect}); opens(81, "Sunset", "Paint"); field(base | {80: rect, 81: (20, 220, 200, 180)}); time.sleep(.8); assert state()["say"] == "", ("what comes back is no news", state()); opens(82, "Moon", "blender"); field(base | {80: rect, 81: (20, 220, 200, 180), 82: (20, 420, 200, 180)}); becomes("another one is", say="Ready: Blender. Super+6"); [put(events[-1], {"WindowClosed": {"id": i}}) for i in (81, 82)]; field(base | {80: rect}); becomes("it is gone", say="")
    # from afar in those of all Flares, where the engine draws them. Not while they move, nor in the world
    def afar(distance=1, moving=False): put(events[-1], {"FieldChanged": {"distance": distance, "held": None, "stopped": False, "moving": moving, "names": False, "flares": [{"workspace": i, "rect": {"x": x, "y": 100, "width": 640, "height": 400}, "deleted": False, "middle": [80] if i == 2 else [], "wide": False, "things": [{"id": 80, "home": "left:1", "number": 1, "rect": {"x": 300, "y": 20, "width": 1000, "height": 900}, "zoom": 1, "read": False}] if i == 2 else []} for i, x in ((1, 100), (2, 860))]}}); time.sleep(.4); return ink((984, 270, 392, 40)) > 9
    assert afar() and not afar(moving=True) and afar() and not afar(2); field({80: rect}, ()); put(events[-1], {"WindowClosed": {"id": 80}}); field({}, ()); assert hits("start fresh")[:2] == [("Start fresh once", "Nothing comes back the next time you sign in"), ("Start fresh always", "Forgets what is open, every time you sign out")], state()
    os.makedirs(T + "/config/astrid", exist_ok=True); open(T + "/config/astrid/start", "w").write("fresh"); say("close"); hits("bring everything back"); wait("the other way round", lambda: state()["hits"][0] == ["Bring everything back", "Every time you sign in"]); assert "Start fresh once" not in str(hits("start fresh")); open(T + "/config/astrid/start", "w").write("once"); say("close"); hits("start fresh once"); wait("and for once", lambda: state()["hits"][0] == ["Bring everything back", "The next time you sign in"]); os.unlink(T + "/config/astrid/start"); say("close"); hits("start fresh"); wait("and back", lambda: state()["hits"][1][0] == "Start fresh always"); say("close")
    done("writes the name into the outline of a program that is still to come")

    field(base, held=1); becomes("while she has a window", say="Astrid is working in Firefox. Hold Esc to stop"); say("acting Astrid is working in Firefox"); time.sleep(3.5); becomes("as long as the frame", say="Astrid is working in Firefox. Hold Esc to stop")
    say("acting Astrid is working in Firefox"); field(base); time.sleep(.3); assert state()["say"] == "", "she has it no longer"
    field(base, stopped=True); becomes("she was stopped", say="Astrid is stopped"); time.sleep(6.5); assert state()["say"] == "Astrid is stopped", "until she may work again"; field(base); becomes("she may", say="")
    film(9, os.getpid()); becomes("the screen is shared", say=f"Screen shared ({me})"); field(base, stopped=True); film(9, os.getpid(), False); time.sleep(.9); assert state()["say"] == "Astrid is stopped", ("the held Escape has ended it, so it is named no more", state()["say"]); field(base); wait("over", lambda: not state()["say"], 8)
    field(base, distance=2); becomes("not only black", say="The world. Esc goes back"); field(base)
    flares = lambda *names: put(events[-1], {"WorkspacesChanged": {"workspaces": [{"id": i, "idx": i, "name": n, "output": "HEADLESS-1", "is_active": i == 1, "is_focused": i == 1, "active_window_id": None} for i, n in enumerate(names, 1)]}})
    flares(None, None); field(base, distance=1); becomes("without names: the program, and the empty place", names=["Firefox", "New Flare"]); flares(None, "harbor"); becomes("the names of the Flares", names=["Firefox", "harbor"]); way = "Deleted. Super+Shift+N brings it back"
    field(base, distance=1, other=(3,), gone=True); becomes("the way back", say=way, names=["Firefox"]); time.sleep(7); assert state()["say"] == way; field(base, distance=1, other=(3,)); becomes("it did not close", say="harbor did not close, maybe it asks something. Super+Z shows it")
    field(base, other=(3,), gone=True); becomes("once more, and at once", say=way); field(base); becomes("it is gone for good", say=""); field(base, other=(3,), gone=True); becomes("and again", say=way); say("say a timer rang"); becomes("something else for a moment", say="a timer rang"); wait("the way back once more", lambda: state()["say"] == way, 8); field(base)
    done("says what Astrid holds, where one is and how a Flare comes back")

    # a name is what the engine calls the workspace. The engine takes one that exists without a word, so the shell has to say it
    def named(what, *want): wait(f"{what}: {want}, but {actions}", lambda: actions == list(want)); actions.clear()
    called = lambda name, n=1: {"SetWorkspaceName": {"name": name, "workspace": {"Id": n}}}
    say("name"); becomes("with a Flare around one the Line asks", open=True, text="Name this Flare "); say("close"); field(base, distance=1); time.sleep(.3); actions.clear()
    def edits(*keys): say("name"); becomes("below the Flare", naming=True, open=False, say="Enter keeps the name, Esc does not"); key(*keys)
    edits("garden"); key("-k", "Escape"); becomes("Escape", naming=False, say=""); edits("Garden plan", "-k", "Return"); named("Enter", called("Garden plan")); becomes("it is over", naming=False)
    edits("HARBOR"); becomes("another one has it, and is called so", say='Another Flare is called "harbor"'); key("-k", "Return"); time.sleep(.3); assert state()["naming"] and not actions; key(" 2", "-k", "Return"); named("then it is free", called("HARBOR 2"))
    edits("a" * 90, "-k", "Return"); named("a very long one", called("a" * 60)); edits("港の計画 café", "-k", "Return"); named("another script", called("港の計画 café")); edits("🌊 surf 🌱", "-k", "Return"); named("pictures of two halves stay whole", called("🌊 surf 🌱")); edits("🌊", "-k", "Return"); named("also alone", called("🌊")); edits("half"); field(base); named("going away keeps it", called("half")); field(base, distance=1)
    edits("-k", "Return"); becomes("nothing was typed", naming=False); assert not actions, actions
    flares("Garden\u202e\nplan", "harbor"); becomes("its name", names=["Garden plan", "harbor"])
    flares("Garden plan", "harbor"); edits("garden Plan", "-k", "Return"); named("other capitals alone, which niri takes for the same name", called("garden Plan "), called("garden Plan"))
    # Who opens the Line to go by name still reads them, and what was half typed is kept. A question waits until the name is there
    edits("half"); say("open x"); named("the Line takes the keys", called("half")); becomes("the names stay", open=True, naming=False, names=["Garden plan", "harbor"]); say("name"); becomes("now the name goes into the Line", open=True, naming=False, text="Name this Flare "); say("close")
    focus = lambda i: put(events[-1], {"WindowFocusChanged": {"id": i}}); focus(None); edits("har"); put(watchers[-1], {"pending": {"id": "a0", "title": "Install Blender", "lines": [], "command": "x", "until": int(time.time()) + 60, "held": 0}}); becomes("it is only said", say="Super+Y to allow: Install Blender", open=False, naming=True); key("vest", "-k", "Return"); named("nothing of it went into the question", called("harvest")); put(watchers[-1], {"pending": None}); becomes("answered elsewhere", say="", open=False); focus(1)
    edits("-k", "BackSpace", "-k", "Return"); named("without a name", {"UnsetWorkspaceName": {"reference": {"Id": 1}}}); field(base)
    # the same in the Line, which also goes to a Flare
    assert hits("name this flare 🌊")[0][0] == 'Name this Flare "🌊"', state(); assert hits("name this flare tomatoes")[0] == ('Name this Flare "tomatoes"', "Gives it this name"), state(); key("-k", "Return"); named("from the Line", called("tomatoes")); becomes("said", open=False, say='This Flare is called "tomatoes" now')
    assert hits("Rename the flare to Harbor.")[0] == ('Another Flare is called "harbor"', "Type another name"), state(); key("-k", "Return"); time.sleep(.2); assert state()["open"] and not actions; hits("rename"); key("-k", "Return"); becomes("the beginning of it", open=True, text="Name this Flare ", view="hits"); assert not actions
    assert hits("harb")[0] == ("harbor", "Goes to this Flare"), state(); key("-k", "Return"); named("goes there", {"FocusWorkspace": {"reference": {"Id": 2}}}); assert ("Garden plan", "You are in this Flare") in hits("garden pl") and {h[0] for h in hits("flares")[:2]} == {"Garden plan", "harbor"}, state()
    flares("Firefox 2", "Sound"); wait(lambda: f"a Flare that is called like a program stands behind it: {state()['hits']}", lambda: [h[1] for h in hits("firef") if not h[0].startswith("Read ")][-3:] == ["Opens", "You are in this Flare", "Asks Astrid"]); assert hits("sound")[0] == ("Sound", "Goes to this Flare"), state(); flares("Garden plan", "harbor")
    field(base, distance=1); hits("harbor"); key("-k", "Return"); named("and from afar into it", {"FocusWorkspace": {"reference": {"Id": 2}}}, {"Field": {"what": "closer"}}); hits("garden.bl"); key("-k", "Return"); named("the same for a window", {"FocusWindow": {"id": 2}}, {"Field": {"what": "closer"}})
    assert not [h for h in hits("overview") if h[1] == "Super+Z"], "one is there already"; field(base)
    for word, first, what in ("new", "New Flare", "new-flare"), ("delete this fl", "Delete this Flare", "delete-flare"), ("overview", "All Flares from afar", "further"): assert wait(word, lambda: hits(word)[0][0] == first); key("-k", "Return"); named(word, {"Field": {"what": what}})
    assert ("Read Firefox at rest", "Larger text beside your work") in hits("read"), state(); hits("read firefox"); key("-k", "Return"); named("reads it at rest", {"Field": {"what": "read", "id": 1}})
    assert not [h for h in hits("bring back") if h[0].startswith("Bring back")]; say("close"); field(base, other=(3,), gone=True); say("toggle"); assert state()["hits"][0] == ["Bring back harbor", "It was just deleted"], state(); assert ("harbor", "Goes to this Flare") not in hits("harbor"); hits("undo"); assert state()["hits"][0][0] == "Bring back harbor"; key("-k", "Return"); named("comes back", {"Field": {"what": "undelete-flare"}}); field(base)
    done("names Flares, goes to them, reads at rest and brings back")

    # Once Astrid lets go: how to get back to where one was. Focus comes before the field, as from the engine
    near = lambda i: put(events[-1], {"WindowFocusChanged": {"id": i}}); near(1); time.sleep(.2)
    def takes(i, *before): near(i); field(base, (i,), held=i); becomes("she has it", say=f"Astrid is working in {'Firefox Blender x'.split()[i - 1]}. Hold Esc to stop")
    takes(2); field(base, (2,)); becomes("back", say="Super+Tab: back to Firefox"); near(1); field(base, (1,)); becomes("there", say="")
    time.sleep(.2); takes(2); field(base, (2,)); becomes("she lets go", say="Super+Tab: back to Firefox"); takes(3); field(base, (3,)); becomes("she used two", say="Super+1: back to Firefox"); near(1); field(base, (1,)); becomes("there again", say="")
    time.sleep(.2); field(base, (1,), held=1); time.sleep(.2); field(base, (1,)); time.sleep(.3); assert state()["say"] == "", "she had what the person has"
    # what a guest from outside brought into the middle is not where the person was
    near(1); field(base, (1,)); time.sleep(.3); field(base, (1,), guest={"window": 2, "name": "Phone", "state": "works"}); near(2); field(base, (2,), guest={"window": 2, "name": "Phone", "state": "works"}); time.sleep(.3); field(base, (2,)); takes(3); field(base, (3,)); becomes("back to where the person was, not the guest", say="Super+Tab: back to Firefox"); near(1); field(base, (1,)); becomes("there after the guest", say="")
    takes(2); field(base, (2,), stopped=True); becomes("she was stopped", say="Astrid is stopped"); near(1); field(base, (1,)); wait("over", lambda: not state()["say"], 8)
    wants = lambda i, on=True: put(events[-1], {"WindowUrgencyChanged": {"id": i, "urgent": on}}); wants(2); time.sleep(.1); wants(2, False); time.sleep(.6); assert state()["say"] == "", "taken back at once, as from what only comes back after signing in"; wants(2); becomes("the engine only marks it", say="Asks for you: Blender. Super+2"); field(base, (2,)); near(2); becomes("it was called", say=""); wants(2); time.sleep(.6); assert state()["say"] == ""; near(1); field(base, (1,))
    done("says how one gets back, and what asks for the keyboard")

    # over a fullscreen program only what can not wait
    around = [(0, 0, 1600, 950), (0, 992, 1600, 8), (0, 950, 760, 42), (840, 950, 760, 42)]; mark = lambda: len({bytes(p[i:i + 3]) for p in [picture(around)] for y in range(953, 989) for i in range((y * 1600 + 760) * 3, (y * 1600 + 840) * 3, 3)}) > 1
    keys = lambda: len({bytes(p[i:i + 3]) for p in [picture()] for y in range(960, 980) for i in range((y * 1600 + 560) * 3, (y * 1600 + 740) * 3, 3)}) > 1      # words, where else nothing is
    say("close"); field(base); time.sleep(.3); assert not keys(); full = start("foot", "-F", "-c", "/dev/null", "sleep", "60", stdout=log, stderr=log); time.sleep(1); assert mark(), "the closed Line is there"
    field(base | {1: (0, 0, 1599.4, 999.4)}, names=True); wait("it makes room", lambda: not mark()); assert state()["names"] == []
    say("toggle"); wait("opens over it", mark); key("lisb"); becomes("with the keyboard", open=True, text="lisb"); say("close"); wait("and goes", lambda: not mark())
    say("say vim is still running"); wait("what has to be seen shows", mark); wait("until it was read", lambda: not mark(), 8); say("say it asks again"); wait("shows again", mark); say("say"); wait("taken back", lambda: not mark(), 2); say("acting Testing"); wait("what Astrid does shows", mark); assert state()["say"] == "Testing. Hold Esc to stop"; wait("until it is over", lambda: not mark())
    opens(26, "a", "blender"); field(base | {1: (0, 0, 1600, 1000), 26: (20, 220, 200, 180)}); becomes("something new", say="Ready: Blender. Super+4"); time.sleep(.3); assert not mark(), "that can wait"
    put(watchers[-1], {"working": {"id": "a1", "title": "Install Blender", "out": ":: Retrieving packages..."}}); wait("a change goes on, without the words of the package program", lambda: state()["say"] == "Install Blender: working", 8)
    put(watchers[-1], {"working": None, "result": {"title": "Install Blender", "code": 0, "note": "Done"}}); wait("how a change went can not", mark); assert state()["say"] == "Install Blender: Done"; wait("and not for long", lambda: not mark(), 8); say("toggle"); wait("opens again", mark); say("close"); field(base | {1: (0, 0, 1600, 1000)}, distance=1); wait("from afar it is there", mark); field(base | {1: (0, 0, 1600, 1000)}, distance=1); wait("and says what one can do there", keys); say("name"); wait("but not while a name is typed", lambda: not keys()); key("-k", "Escape"); field(base | {1: (0, 0, 1600, 1000)}); wait("away again", lambda: not mark())
    # who listens or watches: the sentence for 4 s at each change, then a mark of 76x36 and nothing else, on a surface of its own
    small = [(762, 953, 76, 36)]; plain = picture(small, ()); word = lambda: picture(small, ()) != plain
    def shows(what): wait(what + ": the sentence", word); since = time.monotonic(); wait(what + ": the mark alone", lambda: mark() and not word(), 8); assert 2.5 < time.monotonic() - since < 6, time.monotonic() - since
    film(7, os.getpid()); shows("a film"); time.sleep(1); assert mark() and not word(), "it stays"; film(8, ran[0].pid); shows("one more"); say("toggle"); wait("the Line covers it", word); say("close"); wait("and it is there again", lambda: mark() and not word())
    film(8, ran[0].pid, False); film(7, os.getpid(), False); wait("nobody watches", lambda: not mark(), 12); field(base); full.terminate()
    done("makes room for a fullscreen program")
    anew()        # the second time, a while after the first

    # Pieces. Without their keeper the Line is as before, and says so when somebody wants a timer; with it, it finds them, shows readings and starts timers, and Astrid hears of none of it
    say("close"); assert hits("traffic")[-1] == ("traffic", "Asks Astrid"); wait("no reading, no row", lambda: len(state()["hits"]) == 1); say("close"); hits("5 minutes tea"); key("-k", "Return"); becomes("no timer runs, and it says so", open=False, say="Pieces do not answer right now"); wait("said", lambda: not state()["say"], 8)
    spec = importlib.util.spec_from_file_location("keeper", sys.argv[1] + "/check-line-keeper.py"); K = importlib.util.module_from_spec(spec); spec.loader.exec_module(K)
    K.figures["net"] = {"v": {"down": 41.2e6, "up": 1.2e6}, "at": time.time()}; K.serve(R + "/astrid/pieces.sock", T + "/state/astrid/pieces"); there = {}
    def comes(name): there.setdefault(name, 100 + len(there)); opens(there[name], name, "astrid-piece")
    K.opens = comes; row = lambda text, *want: wait(f"{text}: {want}", lambda: hits(text)[0] == want or time.sleep(.2))
    row("traffic", "Traffic: 41.2 Mbit/s down", "Puts it beside your work"); K.figures["net"]["v"]["down"] = 3e6; wait("it follows", lambda: state()["hits"][0][0] == "Traffic: 3 Mbit/s down"); K.figures["net"] = {"silent": "Wi-Fi is off", "at": time.time()}; wait("it says why", lambda: state()["hits"][0][0] == "Traffic: No reading: Wi-Fi is off")
    long = "show me the traffic of today"; hits(long); wait("in a sentence it stands by, and Enter asks Astrid", lambda: (s := state()) and "Traffic: No reading: Wi-Fi is off" in [h[0] for h in s["hits"]] and s["hits"][s["chosen"]] == [long, "Asks Astrid"]); assert not [h for h in hits("trafficking") if h[1].startswith("Puts")]
    say("close"); time.sleep(.5); n = len(K.got); time.sleep(2.5); assert len(K.got) == n, "nobody looks, nobody reads"; hits("traffic"); key("-k", "Return"); d = wait("Enter makes a piece of it", lambda: K.asked("draw"))[-1]
    assert d["text"] == open(sys.argv[1] + "/../pieces/rows/net.piece").read() and (d["kind"], d["open"], d["why"]) == ("piece", False, "traffic"), d; becomes("and closes", open=False); hits("traffic"); actions.clear(); key("-k", "Return"); wait("the second time that one comes", lambda: {"FocusWindow": {"id": there["Traffic"]}} in actions); assert len(K.asked("draw")) == 1
    done("shows a true figure for a word, and makes a piece of it")

    yes = """12 minutes pasta = Pasta, 12 minutes | twelve minutes for the pasta = Pasta, 12 minutes | Twelve minutes for the pasta. = Pasta, 12 minutes | timer 5 min = Timer, 5 minutes | 5 minutes = Timer, 5 minutes | set a timer for 10 minutes = Timer, 10 minutes
      | timer for 12 minutes for the pasta = Pasta, 12 minutes | pasta timer 12 minutes = Pasta, 12 minutes | 5 minute timer = Timer, 5 minutes | 12 minute pasta timer = Pasta, 12 minutes | twenty-five minutes for the bread = Bread, 25 minutes | twenty five min = Timer, 25 minutes
      | sixty minutes = Timer, 1 hour | 1 hour 20 minutes roast = Roast, 1 hour 20 minutes | Set a timer for 1 hour and 20 minutes for the roast = Roast, 1 hour 20 minutes | timer 5 = Timer, 5 minutes | timer five = Timer, 5 minutes | timer 5m = Timer, 5 minutes
      | timer 90s eggs = Eggs, 1 minute 30 seconds | half an hour for the bread = Bread, 30 minutes | an hour = Timer, 1 hour | timer: 3 minutes tea = Tea, 3 minutes | forty minutes = Timer, 40 minutes | 12 minutes green tea = Green tea, 12 minutes | one minute = Timer, 1 minute
      | thirty seconds = Timer, 30 seconds | 12 min timer for the eggs = Eggs, 12 minutes"""
    no = """12 minutes past noon meeting notes | 12 minutes past noon | set 12 minutes past noon | 12 minutes past | 10 minutes to noon | 5 minutes ago | for 5 minutes | 12 minutes in seconds | what is 12 minutes in seconds | how long is 5 minutes | 12 minutes of fame | 15 minutes late email to the team
      | 12 minutes walk to the office | one hour photo shop near me | a minute of your time please | timer for my 5 minute talk tomorrow | 5 minute timer app | timer app | kitchen timer | second timer | timer | timer 0 min | 0 minutes | 2000 minutes | twelve monkeys | one more thing | 12 pasta | 12 | twelve | half | an | 5m | 3 h | hours | 1.5"""
    for text, name in (x.strip().split(" = ") for x in yes.split("|")): h = hits(text)[0]; assert h == (name, "Starts a timer") and state()["chosen"] == 0, (text, h)
    for text in (x.strip() for x in no.split("|")): assert not [h for h in hits(text) if h[1] == "Starts a timer"], (text, state())
    hits("12 minutes pasta"); key("-k", "Return"); act = lambda: K.asked("act")[-1:] and {k: v for k, v in K.asked("act")[-1].items() if k != "when"}; wait("it runs", lambda: act() == {"do": "act", "name": "Pasta", "at": "t", "action": "timer.start", "args": {"timer": "t"}, "typed": {"t": 12}}); d = K.asked("draw")[-1]
    assert (d["text"], d["kind"]) == ('root = Card("Pasta", [t])\nt = Timer("Pasta", 12)\n', "piece"), d; becomes("the Line is gone", open=False); wait("it says when", lambda: re.fullmatch(r"Rings at \d+:\d\d [AP]M", [h[1] for h in hits("pasta") if h[0] == "Pasta"][0]) if there.pop("Pasta", 0) == 0 else put(events[-1], {"WindowClosed": {"id": 101}}))
    hits("twelve minutes for the pasta"); key("-k", "Return"); wait("the first still runs, so this is another", lambda: act()["name"] == "Pasta 2"); K.keep("Pasta", K.texts["Pasta"], armed=""); time.sleep(.3)
    hits("3 minutes pasta"); key("-k", "Return"); wait("it stands still, so it begins again", lambda: act()["name"] == "Pasta" and act()["typed"] == {"t": 3}); d = K.asked("draw")[-1]; assert (d["kind"], d["on"], d["text"]) == ("change", "Pasta", 't = Timer("Pasta", 3)\n'), d; assert state()["view"] == "hits" and not state()["busy"] and not K.asked("warm"), "Astrid heard of it"
    done("starts timers, in digits and in words")

    # until the Line can be seen on the screen, with one look of grim more at most
    look = lambda: subprocess.run(["grim", "-g", "420,900 760x70", "-t", "ppm", "-"], env=env, stdout=subprocess.PIPE).stdout
    def speed(words):
        say("close"); time.sleep(.15); before = look(); t = time.monotonic(); say("open " + words)
        while look() == before: assert time.monotonic() < t + 5
        return (time.monotonic() - t) * 1000
    for i in range(200): K.texts[f"Piece {i}"] = 'root = Card("x", [])\n'; K.index[f"Piece {i}"] = {"name": f"Piece {i}", "why": f"show number {i} of the garden", "at": i, "gone": False, "armed": "", "until": 0}
    K.keep("Miller job", 'root = Card("Miller job", [h])\nh = Hours("Miller job")\n', "track my time for the big client", at=5000); wait("it knows them", lambda: len(hits("pieces")) == 205); every = hits("pieces"); assert [h[0] for h in every[3:7]] == ["Miller job", "Piece 199", "Piece 198", "Piece 197"] and every[-1] == ("pieces", "Asks Astrid"), every[:9]
    slow = [sorted(speed(w) for _ in range(9))[4] for w in ("", "garden")]; say("close"); assert max(slow) < 50, slow
    assert hits("miller")[0] == hits("big client")[0] == hits("track my time for the big client")[0] == ("Miller job", "Opens") and state()["chosen"] == 0; actions.clear(); key("-k", "Return"); wait("opens it and calls it into the middle", lambda: K.asked("open") and {"FocusWindow": {"id": there.get("Miller job")}} in actions)
    wait("as a window it is found once", lambda: [h for h in hits("miller job") if "Miller" in h[0]] == [("Miller job", "Goes there")]); K.keep("Watch", "", armed="alert"); row("watch", "Watch", "Watches")
    hits("miller job"); key("-M", "ctrl", "-k", "Delete"); wait("thrown away", lambda: K.index["Miller job"]["gone"]); becomes("says so", say='Piece "Miller job" is thrown away. Undo is in the Line', open=True); put(events[-1], {"WindowClosed": {"id": there["Miller job"]}})
    wait("its name still finds it", lambda: hits("miller job")[0] == ("Miller job", "Bring back")); assert "Miller job" not in [h[0] for h in hits("pieces")]; say("close"); say("toggle"); assert ['Piece "Miller job" is thrown away', "Undo"] in state()["hits"], state(); hits("undo"); assert state()["hits"][0][1] == "Undo"; key("-k", "Return"); wait("there again", lambda: not K.index["Miller job"]["gone"])
    becomes("said", say="Put back"); K.tell({"told": {"piece": "Miller job", "words": "is thrown away", "undo": True}}); becomes("said", say='Piece "Miller job" is thrown away. Undo is in the Line'); K.tell({"undone": {"name": "Another"}}); say("close"); say("toggle"); assert ['Piece "Miller job" is thrown away', "Undo"] in state()["hits"], state()
    K.tell({"undone": {"name": "Miller job"}}); wait("taken back somewhere else: nothing offers or says it any more", lambda: not [h for h in state()["hits"] if h[1] == "Undo"] and not state()["say"]); hits("miller job")
    row("throw away miller", "Throw away Miller job", "Can be undone"); key("-k", "Return"); wait("away again", lambda: K.index["Miller job"]["gone"]); row("bring back mill", "Miller job", "Bring back"); n = len(K.asked("back")); key("-k", "Return"); wait("and back", lambda: len(K.asked("back")) == n + 1)
    opens(90, "Miller job", "astrid-piece"); wait("the sentence it was made from finds the open one, before Astrid", lambda: hits("track my time for the big client")[0] == ("Miller job", "Goes there") and state()["chosen"] == 0); s = "how much did I earn with the miller job today"; hits(s); wait("in another sentence it stands by, and Enter asks Astrid", lambda: (x := state()) and ["Miller job", "Goes there"] in x["hits"] and x["hits"][x["chosen"]] == [s, "Asks Astrid"], 2); assert ("Miller job", "Goes there") in hits("pieces"); put(events[-1], {"WindowClosed": {"id": 90}})
    K.keep("Ti\u200bmer\u00ad x", "", at=6000); row("timer x", "Timer x", "Opens"); done(f"finds, opens, throws away and brings back what is kept, and opens within 50 ms with 200 of them: {max(slow):.0f}")

    # Questions. One that follows a press opens the Line while a window has the keyboard, another one is said by the closed Line
    say("close"); ask = lambda i, **more: K.tell({"ask": {"id": i, "piece": "Miller job" * 3, "words": "wants to close Fire\u202efox", "lines": ["firefox, 41 windows"], "hard": False, "always": True, "pressed": False, "needs": None, "until": time.time() + 120, **more}})
    opens(1, "Inbox - Mozilla Firefox", "firefox"); busy = start("sh", "-c", "while :; do wtype -k Shift_L; sleep .5; done"); time.sleep(1); ask("q1"); becomes("says it", open=False, pending=True, say='Piece "Miller jobMiller jobMil…" wants to close Firefox'); time.sleep(1); assert not state()["open"]
    say("toggle"); becomes("opened by hand", open=True, view="answer"); key("-k", "Escape"); wait("Escape says no", lambda: K.asked("no")[-1:] and K.asked("no")[-1]["id"] == "q1"); becomes("it is over", pending=False); say("close")
    ask("q2", pressed=True); becomes("a press opens the Line at once", open=True, view="answer", pending=True); time.sleep(.9); key("-k", "Return"); time.sleep(.3); assert not K.asked("yes"), "a plain Enter must not allow"; key("-M", "ctrl", "-k", "Return"); wait("yes", lambda: K.asked("yes")[-1:] and (K.asked("yes")[-1]["id"], K.asked("yes")[-1]["always"]) == ("q2", False)); becomes("the Line goes again", open=False)
    ask("q3", pressed=True); becomes("another", open=True); K.tell({"asked": {"id": "q3", "how": "late"}}); becomes("it lapsed", open=False, pending=False); busy.terminate()
    ask("q4", pressed=True, needs="place", always=False); becomes("a town", open=True, view="answer"); time.sleep(.9); key("springfeild", "-k", "Return"); wait("it goes", lambda: K.asked("yes")[-1]["id"] == "q4"); time.sleep(.03); early = state()["open"]; ask("q5", pressed=True, needs="place", always=False, words="No town called springfeild in the United States"); stays = [(time.sleep(.03), state()["open"])[1] for _ in range(15)]; assert early and stays == [True] * 15, "the Line stays for the next question"; key("-k", "Escape"); becomes("no", open=False, pending=False)
    K.tell({"says": {"piece": "Down\nload", "words": "It is done"}}); becomes("an alert", say='Piece "Down load" says: It is done'); wait("and then as a message", lambda: state()["say"] == "1 message", 8); say("toggle"); assert ['Piece "Down load" says: It is done', "Opens"] in state()["hits"]; say("close")
    K.tell({"line": {"words": "What is wrong here", "data": "x"}}); becomes("a button writes into the Line, and that says what goes along", open=True, text="What is wrong here", view="hits", say="What the card shows goes along"); key("-M", "ctrl", "-k", "a", "-m", "ctrl", "What is new"); becomes("other words", text="What is new"); assert "along" not in state()["say"], state(); say("close")
    open(R + "/astrid-locked", "w").write("locked"); time.sleep(.4); K.tell({"says": {"piece": "Tea", "words": "5 minutes are over"}}); becomes("behind the lock", say='Piece "Tea" says: 5 minutes are over'); wait("a message", lambda: state()["say"].endswith("message") or state()["say"].endswith("messages"), 8); open(R + "/astrid-locked", "w").close(); wait("somebody is back: once more, and when it was", lambda: re.fullmatch(r'Piece "Tea" says: 5 minutes are over, \d+:\d\d [AP]M', state()["say"])); done("asks for pieces, and says what they say")

    # A program that takes a picture every few seconds: its sentence comes once more, stays, and goes some seconds after the last one
    say("close"); photos = lambda: f"Screen photographed ({me})" in state()["say"]; taken(os.getpid()); wait("the first", photos); time.sleep(3.6); assert not photos(); taken(os.getpid()); wait("the second", photos); began = time.monotonic()
    while time.monotonic() - began < 5: assert photos(), "it goes on, so it stands there"; time.sleep(.1)
    wait("over", lambda: not photos(), 6); done("does not blink while a program looks at the screen again and again")

    # A film on a second screen, and the Line open on the first: nothing of it is seen on the film. From afar only the Flare with the keyboard has a bright name
    env["SWAYSOCK"] = next(f"{R}/{f}" for f in os.listdir(R) if f.startswith("sway-ipc")); subprocess.run(["swaymsg", "-q", "create_output"], env=env, check=True); subprocess.run(["swaymsg", "-q", "output HEADLESS-2 mode 1600x1000"], env=env, check=True); time.sleep(1)
    put(events[-1], {"WorkspacesChanged": {"workspaces": [{"id": i, "idx": 1, "name": None, "output": f"HEADLESS-{i}", "is_active": True, "is_focused": i == 1, "active_window_id": None} for i in (1, 2)]}})
    def two(distance=0): rect = dict(zip(("x", "y", "width", "height"), (0, 0, 1600, 1000) if not distance else (200, 100, 800, 500))); put(events[-1], {"FieldChanged": {"distance": distance, "held": None, "stopped": False, "moving": False, "names": False, "flares": [{"workspace": i, "rect": rect, "deleted": False, "middle": [i], "wide": False, "things": [{"id": i, "home": "left:1", "number": 1, "rect": rect if i == 2 else dict(rect, width=400), "zoom": 1, "read": False}]} for i in (1, 2)]}})
    seen = lambda n: subprocess.run(["grim", "-o", f"HEADLESS-{n}", "-t", "ppm", "-"], env=env, check=True, stdout=subprocess.PIPE).stdout[-1600 * 1000 * 3:]
    bright = lambda n: b"\xe7\xe9\xef" in {p[(y * 1600 + x) * 3:(y * 1600 + x) * 3 + 3] for p in [seen(n)] for y in range(614, 632) for x in range(400, 800)}
    two(); time.sleep(.5); film_ = seen(2); say("toggle"); becomes("open on the first", open=True); time.sleep(.4); assert seen(2) == film_, "the Line shows itself on the film"
    film(7, os.getpid()); wait("its mark does", lambda: seen(2) != film_); film(7, os.getpid(), False); say("close"); wait("and goes", lambda: seen(2) == film_, 9)
    two(1); time.sleep(.6); assert (bright(1), bright(2)) == (True, False); done("keeps to its own screen")

    # the shell begins anew while somebody looks: until bin/uses has answered it does not take the page's own helper for a program
    eye(); open(T + "/uses", "w").close(); shell.kill(); shell.wait(); n = len(events); start("quickshell", "--no-color", "-p", T + "/shell", stdout=log, stderr=log); wait("it is back", lambda: len(events) > n, 15); time.sleep(.3); eye(); words = []
    def heard():
        try: words.append(state()["say"])
        except OSError: pass
        return words
    end = time.monotonic() + 1; wait("a second", lambda: heard() and time.monotonic() > end); counted(**looks); wait("its name", lambda: "Phone looks at Blender" in heard()); end = time.monotonic() + 4; wait("some more", lambda: heard() and time.monotonic() > end); assert not [w for w in words if "Screen" in w] and words[-1] == "Phone looks at Blender", sorted({*words})
    counted(); becomes("and a program that is none stays no secret", say="Screen shared (python3.14)"); done("says who looks also right after a start")

    bad = [l for l in open(T + "/log") if any(w in l for w in ("TypeError", "ReferenceError", "Binding loop", "is not a type"))]; assert not bad, bad
    print("The Line works")
except BaseException:
    print(open(T + "/log", errors="replace").read()[-3000:], file=sys.stderr); raise
finally:
    for p in reversed(ran):
        p.terminate()
        try: p.wait(3)
        except subprocess.TimeoutExpired: p.kill()
    shutil.rmtree(T, ignore_errors=True)
PY
