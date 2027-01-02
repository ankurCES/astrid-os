"""The real Line on a screen that nobody sees, with stand-ins for the engine, for the root helper, for the keeper of the cards, for Astrid's core and for ears itself, for check-shell and check-free. Needs quickshell, sway, grim, wtype and dbus-daemon"""
import contextlib, importlib.util, json, os, re, shutil, signal, socket, subprocess, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); SHELL = (sys.argv + [HERE + '/../shell'])[1]
T = tempfile.mkdtemp(prefix='ears-line-'); R, home, ran = T + '/run', T + '/home', []
os.mkdir(R, 0o700); os.makedirs(home); os.makedirs(T + '/share/applications'); shutil.copytree(SHELL, T + '/shell')
for name in ['Firefox', 'Blender', 'Text Editor'] + [f'Program {i}' for i in range(10, 50)]: open(f"{T}/share/applications/{name.lower().replace(' ', '')}.desktop", 'w').write(f'[Desktop Entry]\nType=Application\nName={name}\nExec=true\n')
q = open(T + '/shell/Ears.qml').read(); assert '"/usr/lib/astrid/ears", names' in q; open(T + '/shell/Ears.qml', 'w').write(q.replace('"/usr/lib/astrid/ears", names', f'"{HERE}/stand-in/ears", names'))
os.makedirs(T + '/py/astrid'); shutil.copy(SHELL + '/check-answer-core.py', T + '/py/astrid/core.py')      # and the stand-in for Astrid's core that check-answer.sh has
for name, text in ('__init__', ''), ('daemon', 'from .core import running'), ('client', 'from .core import Client'): open(f'{T}/py/astrid/{name}.py', 'w').write(text)
q = open(T + '/shell/Core.qml').read(); assert '"/usr/lib/astrid/pipe"' in q; open(T + '/shell/Core.qml', 'w').write(q.replace('"/usr/lib/astrid/pipe"', f'"python3", "{SHELL}/../bin/pipe"').replace('"/usr/lib/astrid/rules"', f'"{SHELL}/../bin/rules"'))
q = open(T + '/shell/Facts.qml').read(); r = re.sub(r'    readonly property bool plays: .*\n    readonly property var mic: .*', '    property bool plays: false; property string mic: "one"; property bool muted: false\n    FileView { path: "%s/room"; watchChanges: true; onFileChanged: reload(); onLoaded: { const o = JSON.parse(text()); f.plays = !!o.plays; f.muted = !!o.muted; f.mic = o.mic || "one" } }' % T, q); assert q != r; open(T + '/shell/Facts.qml', 'w').write(r)
def room(**what): open(T + '/room.new', 'w').write(json.dumps(what)); os.replace(T + '/room.new', T + '/room')      # what plays, and which microphone there is: PipeWire is not here
room()
os.makedirs(T + "/config/astrid", exist_ok=True); open(T + "/config/astrid/first-done", "w").close()      # no tour in between
env = dict(os.environ, HOME=home, XDG_RUNTIME_DIR=R, XDG_DATA_HOME=T + '/data', XDG_DATA_DIRS=T + '/share', XDG_STATE_HOME=T + '/state', XDG_CACHE_HOME=T + '/cache', XDG_CONFIG_HOME=T + '/config', LANG='C.UTF-8', NIRI_SOCKET=R + '/niri', ASTRID_ROOT_SOCK=R + '/root',
           WLR_BACKENDS='headless', WLR_RENDERER='pixman', WLR_LIBINPUT_NO_DEVICES='1', QT_QUICK_BACKEND='software', QS_DISABLE_CRASH_HANDLER='1', QS_DISABLE_FILE_WATCHER='1', EARS_SAYS=T + '/says', EARS_LOG=T + '/mic', PYTHONPATH=T + '/py', CALLS=T + '/calls')
for k in 'WAYLAND_DISPLAY', 'DISPLAY', 'SWAYSOCK', 'DBUS_SESSION_BUS_ADDRESS': env.pop(k, None)
actions, watchers, events = [], [], []; LONG = 'Write this down for the garden the tomatoes go by the south wall because it stays warm there until the evening and the beans need something to climb on'
def put(c, o): c.sendall(json.dumps(o).encode() + b'\n')
def window(i, title, app): return {'id': i, 'title': title, 'app_id': app, 'pid': i, 'workspace_id': 1, 'is_focused': i == 1, 'is_floating': False, 'is_urgent': False, 'focus_timestamp': {'secs': 9 - i, 'nanos': 0}}
def niri(c, m):
    put(c, {'Ok': 'Handled'})
    if m != 'EventStream': actions.append(m['Action']); 'LoadConfigFile' in m['Action'] and put(events[-1], {'ConfigLoaded': {'failed': False}}); return
    events.append(c); put(c, {'WorkspacesChanged': {'workspaces': [{'id': 1, 'idx': 1, 'name': None, 'output': 'HEADLESS-1', 'is_active': True, 'is_focused': True, 'active_window_id': 1}]}}); put(c, {'WindowsChanged': {'windows': [window(1, 'Inbox', 'firefox'), window(2, 'Garden.blend', 'blender')]}})
def talk(on): put(events[-1], {'FieldChanged': {'distance': 0, 'held': None, 'stopped': False, 'moving': False, 'names': False, 'talk': on, 'flares': []}})
def free(): put(events[-1], {'HandsFree': {}})      # Super+Shift+Space: only the engine can say that somebody pressed it
def root(c, m):
    if m['do'] == 'watch': watchers.append(c); put(c, {'pending': None})
    if m['do'] == 'refuse': put(c, {'ok': True}); put(watchers[-1], {'pending': None})
def serve(path, on):
    s = socket.socket(socket.AF_UNIX); s.bind(path); s.listen()
    def one(c):
        for line in c.makefile(): on(c, json.loads(line))
    def all():
        while True: threading.Thread(target=one, args=(s.accept()[0],), daemon=True).start()
    threading.Thread(target=all, daemon=True).start()
serve(R + '/niri', niri); serve(R + '/root', root)
spec = importlib.util.spec_from_file_location('keeper', SHELL + '/check-line-keeper.py'); K = importlib.util.module_from_spec(spec); spec.loader.exec_module(K); os.mkdir(R + '/astrid', 0o700); K.serve(R + '/astrid/pieces.sock', T + '/state/astrid/pieces'); K.keep('Copies', 'root = Card("Copies", [])\n', armed='alert')      # something is armed, so the shell listens to it
def lock(on): open(R + '/astrid-locked', 'w').write('locked' * on)
def wait(what, test, seconds=5):
    end = time.monotonic() + seconds
    while not (got := test()):
        if time.monotonic() > end: raise AssertionError(what)
        time.sleep(.02)
    return got
def start(*a, **k): ran.append(subprocess.Popen(a, env=env, **k)); return ran[-1]
def say(words):
    with socket.socket(socket.AF_UNIX) as c: c.settimeout(5); c.connect(R + '/astrid/line.sock'); c.sendall(words.encode() + b'\n'); return json.loads(c.makefile().readline())
def state(): return say('state')
def becomes(what, seconds=5, **want): return wait(f'{what}: {want}, but {state()}', lambda: (s := state()) and all(s[k] == v for k, v in want.items()) and s, seconds)
def key(*k): subprocess.run(['wtype', '-s', '150', *k], env=env, check=True)
def mic(what): return len(re.findall(f'^{what} ', open(T + '/mic').read(), re.M)) if os.path.exists(T + '/mic') else 0
def press(says): open(T + '/says', 'w').write(says); talk(True); say('toggle')      # the engine first, then what the key starts
def speak(says): n = mic('last'); press(says); wait('the sentence is over', lambda: mic('last') > n, 40); time.sleep(.1); talk(False)
def calls(what): return [c for c in map(json.loads, open(T + '/calls')) if c[0] == what] if os.path.exists(T + '/calls') else []      # what Astrid's core was asked for
def ears(): return mic('open') - mic('closed')
def names(): return open(T + '/mic-names').read().split(', ')
def fresh(): say('close'); becomes('closed', open=False)
QUESTION = lambda: {'pending': {'id': 'a1', 'title': 'Install Blender', 'lines': ['extra/blender'], 'command': 'pacman -S blender', 'until': int(time.time()) + 60, 'held': 0}}
PICTURES = os.environ.get('PICTURES')      # a folder, to look at what stood there
def done(what): print('ok  ', what, flush=True)
def picture(name): subprocess.run(['grim', f'{PICTURES}/{name}.png'], env=env, check=True) if PICTURES else None
@contextlib.contextmanager
def stage():
    try:
        log = open(T + '/log', 'w')
        env['DBUS_SESSION_BUS_ADDRESS'] = start('dbus-daemon', '--session', '--nofork', '--print-address', stdout=subprocess.PIPE, text=True).stdout.readline().strip()
        scale = os.environ.get('SCALE'); open(T + '/sway', 'w').write(f'output * mode 2560x1600 scale {scale}\n' if scale else 'output * mode 1600x1000\n'); start('sway', '-c', T + '/sway', stdout=log, stderr=log)
        env['WAYLAND_DISPLAY'] = wait('a screen', lambda: [f for f in os.listdir(R) if f.startswith('wayland-') and not f.endswith('lock')], 10)[0]
        start('wtype', '-s', '3600000')      # a keyboard that stays, as on any computer: else each key() brings the only one, and what it types is lost when the shell needs longer than its 150 ms to see it
        shell = start('quickshell', '--no-color', '-p', T + '/shell', stdout=log, stderr=log); wait('line.sock', lambda: os.path.exists(R + '/astrid/line.sock'), 15); wait('it watches the helper', lambda: watchers); time.sleep(.5)
        yield shell
    except BaseException as e: print('BAD ', repr(e)[:900]); print('\n'.join(l for l in open(T + '/log').read().split('\n') if 'PeerClosed' not in l)[-2500:]); raise SystemExit(1)
    finally:
        for p in reversed(ran): p.kill(); p.wait()
        shutil.rmtree(T, ignore_errors=True)
