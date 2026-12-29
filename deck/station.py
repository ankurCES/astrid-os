"""The uConsole's screens: a home with everything on it, a bar of sections, a list on the left, what it is about on the right, all with arrow keys and four buttons (qml/Station.qml draws them).
The workbench (Flares, files, code, machines, captures, GitHub, voice) is in bench.py. What the radios hear comes from the listening program (uconsole/src/desk.h), the conversation from the assistant (uconsole/harness/serve.py). Everything else is asked from the system here."""
import json, os, re, select, shutil, signal, socket, struct, subprocess, sys, threading, time, zlib
from pathlib import Path

from PyQt6.QtCore import QAbstractListModel, QModelIndex, QObject, Qt, QTimer, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtNetwork import QLocalSocket

import bench, flares, link, place, play, post, voice
from kit import *

BLIND = re.compile(r'\((always asks: (no element names what this click lands on|the element table for this frame could not be read)|the focused element is unknown)\)$')  # Freefall asks only because it cannot name what it aims at, not because the step looks risky
DEMO = os.environ.get('DECK_STATION') == 'demo'; EAR, ASK, LAB = os.environ.get('ASTRID_RUN', '/run/astrid') + '/ask', os.environ.get('HARNESS_RUN', '/run/astrid-harness') + '/ask', Path(os.environ.get('HARNESS_LAB', '/astrid/lab'))
SAFE = {'Open': '#ffb454', 'WEP': BAD, 'WPA': BAD, 'WPA2': WIFI, 'WPA3': SKY, 'Enterprise': '#a9abff'}
SYSTEMS = dict(G=('GPS', '#8fb8ff'), R=('GLONASS', '#ff9e80'), E=('Galileo', '#7fe3c4'), C=('BeiDou', '#f6e37e'), J=('QZSS', '#c9a6ff')); SPEEDS = [115200, 9600, 19200, 38400, 57600, 74880, 230400, 460800, 921600, 1500000]
SECTIONS = [('home', 'Home', []), ('astrid', 'Astrid', []), ('flares', 'Flares', []),
            ('world', 'World', [('map', 'Map', 'Where you were, and what was there'), ('timeline', 'Timeline', 'When, hour by hour'), ('contacts', 'Contacts', 'Who was heard again'), ('channels', 'Channels', 'How full the air is'), ('traffic', 'Traffic', 'Who talked with whom'), ('patterns', 'Patterns', 'What stands out'), ('search', 'Search', 'Everything, in plain words'), ('photos', 'Photos', 'From all your devices'), ('explore', 'Explore', 'All of it as one picture'), ('agents', 'Agents', 'Let other programs ask')]),
            ('near', 'Nearby', [('drive', 'Drive', 'Wardriving'), ('wifi', 'Wi-Fi', 'Networks around'), ('bluetooth', 'Bluetooth', 'Devices around'), ('towers', 'Mobile towers', 'What the module hears'), ('sky', 'Satellites', 'And where you are')]),
            ('lab', 'Lab', [('terminal', 'Terminal', 'A shell on this machine'), ('network', 'Network', 'Who else is here'), ('capture', 'Capture', 'What goes over it'), ('check', 'Check a machine', 'Is it there, and healthy?'), ('cable', 'Cable', 'Speed, and which switch port'), ('serial', 'Serial', 'Consoles of other boards'), ('usb', 'USB', 'What is plugged in'), ('drives', 'Drives', 'Open, check, take out'), ('devices', 'Bluetooth devices', 'Connect and control'), ('controls', 'Controls', 'Buttons Astrid worked out'), ('pins', 'Pins', 'The expansion header')]),
            ('web', 'Web', [('web', 'Browser', 'Firefox'), ('login', 'Wi-Fi sign-in', 'Hotels, trains, cafes')]),
            ('apps', 'Apps', [('mail', 'Mail', 'Your inbox, sorted'), ('music', 'Music', 'YouTube Music, and files'), ('videos', 'Videos', 'YouTube, and files'), ('files', 'Files', 'This device and USB drives'), ('notes', 'Notes', 'Kept on GitHub if you like'), ('code', 'Code', 'Projects and repositories'), ('machines', 'Machines', 'Shells, near and far'), ('remote', 'Remote desktop', 'Windows and VNC'), ('calc', 'Calculator', 'Units, bits, networks'), ('more', 'More tools', 'Monitor, rescue, passwords'), ('running', 'Open now', 'Programs in the background')]),
            ('system', 'System', [('join', 'Wi-Fi', 'Join a network'), ('voice', 'Voice', 'Headset and speech'), ('github', 'GitHub', 'Sign in, and repositories'), ('tailscale', 'Tailscale', 'Your machines, from anywhere'), ('assistant', 'Assistant', 'Its model and its freedom'), ('module', 'Mobile module', 'Towers, satellites, SIM card'), ('screen', 'Screen and sound', 'Brightness, volume, HDMI'), ('storage', 'Storage and backup', 'What was collected'), ('share', 'Share', 'Hotspot and SSH'), ('power', 'Power', 'Restart, switch off')])]
LENS = ('timeline', 'contacts', 'channels', 'traffic', 'agents'); TILES, ACROSS = ['astrid', 'newflare', 'mail', 'web', 'terminal', 'files', 'notes', 'code', 'machines', 'remote', 'drive', 'wifi', 'bluetooth', 'sky', 'join', 'map', 'timeline', 'capture', 'music', 'videos'], 5  # the home screen, five in a row
KEYS = {0x120: 'x', 0x121: 'ok', 0x122: 'back', 0x123: 'y', 0x128: 'prev', 0x129: 'next'}  # the uConsole's buttons, with the switch on its back at "joystick"
WINDOWS = dict(terminal='astrid-term', web='firefox'); OWN = ('astrid-deck', 'wl_mirror', '')  # pages that are a program of their own; and windows that are not
def ear(order, wait=4):
    """One order to the listening program, and its answer."""
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(wait); s.connect(EAR); s.sendall(order.encode()[:250] + b'\n'); o = b''
            while b := s.recv(1 << 16): o += b
            return o.decode('utf-8', 'replace')
    except OSError: return ''


class Rows(QAbstractListModel):
    """A list that changes in place, so that what is on the screen neither jumps nor is built anew."""
    def __init__(self): super().__init__(); self.r = []
    def rowCount(self, _=None): return len(self.r)
    def data(self, i, _=0): return self.r[i.row()] if 0 <= i.row() < len(self.r) else None
    def roleNames(self): return {256: b'row'}
    def set(self, new):
        old, n = self.r, len(new)
        if n < len(old): self.beginRemoveRows(QModelIndex(), n, len(old) - 1); self.r = old[:n]; self.endRemoveRows()
        for i in range(len(self.r)):
            if self.r[i] != new[i]: self.r[i] = new[i]; self.dataChanged.emit(self.index(i), self.index(i))
        if n > len(self.r): self.beginInsertRows(QModelIndex(), len(self.r), n - 1); self.r = self.r + new[len(self.r):]; self.endInsertRows()
    def put(self, i, row): self.set(self.r[:i] + [row] + self.r[i + 1:])


class Station(bench.Bench, play.Play, post.Post, QObject):
    tuned = pyqtSignal(str, str, object); heard_, meter, seen_ = pyqtSignal(str, str), pyqtSignal(str, float), pyqtSignal(str); turned, board, barred, pressed, done, talked, chatted, prompted, stirred = pyqtSignal(), pyqtSignal(), pyqtSignal(), pyqtSignal(str), pyqtSignal(str, object), pyqtSignal(), pyqtSignal(), pyqtSignal(), pyqtSignal(str)
    def __init__(self, deck, mind, win, steer, lens=None):
        super().__init__(); self.deck, self.mind, self.win, self.steer, self.lens = deck, mind, win, steer, lens; self.tile, self.away, self.touched, self.late, self.synced, self.eyes_, self.hand = 0, False, 0, set(), None, None, {}; self.said_ = ('', 0); self.mouth = voice.Voice(self.meter.emit, self.heard_.emit); self.heard_.connect(self.understood); self.meter.connect(self.gauge); self.seen_.connect(self.acted); self.tuned.connect(self.told_player); self.sec, self.at, self.in_, self.sel, self.stack, self.rows, self.chat, self.fns = 0, {k: 0 for k, *_ in SECTIONS}, True, '', [], Rows(), Rows(), {}; self.title_, self.note_, self.sky_ = '', '', []; self.live, self.got, self.busy = {}, {}, set(); self.toast_, self.sure_, self.prompt_ = '', ('', 0), {}; self.front, self.speed, self.typed_at = '', 0, 0
        self.talk, self.about_, self.old, self.draft_, self.point, self.asked_at, self.choice, self.held = [], dict(state='off', ready=False, freedom='ask', model='', url='', kind=''), [], '', -1, 0, 0, ''; [q.connect(self.barred) for q in (self.turned, self.board, self.chatted, self.prompted)]; self.pressed.connect(self.key); self.done.connect(self.take); self.stirred.connect(self.say_)
        self.line = QLocalSocket(self); self.line.readyRead.connect(self.hear); self.line.disconnected.connect(self.lost); self.again = QTimer(self); self.again.timeout.connect(self.dial); self.again.start(3000)
        self.beat = QTimer(self); self.beat.timeout.connect(self.tick); self.beat.start(1000); self.ticks = 0; self.cooked = time.time()
        if DEMO: import station_demo; station_demo.make(self)
        else: self.dial(); [threading.Thread(target=f, daemon=True).start() for f in (self.buttons, self.windows, self.fingers, self.hearing)]
        self.draw()

    # --- where we are
    key_ = property(lambda s: SECTIONS[s.sec][0]); page = property(lambda s: SECTIONS[s.sec][2][s.at[s.key_]][0] if SECTIONS[s.sec][2] else dict(home='home', astrid='chat').get(s.key_) or ('flare' if s.at['flares'] else 'newflare'))
    def items_(self): return ([dict(key='new', name='New chat', sub='Ask, or give it something to do')] + [dict(key=c['id'], name=c['title'], sub=time.strftime('%b %-d, %-I:%M %p', time.localtime(c['at'])).replace('am', 'AM').replace('pm', 'PM')) for c in self.old]) if self.key_ == 'astrid' else [dict(key='new', name='New Flare', sub='A project with tasks')] + [dict(key=f['id'], name=f['title'], sub=f'{f["done"]} of {len(f["tasks"])} done' if f['tasks'] else 'No tasks yet') for f in self.flares_() if f['flare']] if self.key_ == 'flares' else [dict(key=k, name=n, sub=s) for k, n, s in SECTIONS[self.sec][2]]
    def open(self, page, away=False):
        """Any page by its name, also for the assistant's `deck open`. `away`: from the home screen, so that back leads there again."""
        page = page.strip(); self.prompt_ and self.close()
        for i, (k, _, l) in enumerate(SECTIONS):
            for j, q in enumerate(l):
                if q[0] == page: self.sec, self.at[k], self.in_, self.stack, self.away = i, j, True, [], away; self.enter(); return True
        if page in ('world', 'near', 'lab', 'apps', 'system'): self.front and self.window(''); self.section(next(i for i, q in enumerate(SECTIONS) if q[0] == page)); return True
        if page in ('astrid', 'home', 'newflare', 'flares'): self.go_to(dict(newflare='flares').get(page, page), 0 if page == 'newflare' else None, away); return True
        if page == 'back' and self.front: self.key('back'); return True
        return False
    def go_to(self, key, i=None, away=False): self.sec = next(n for n, q in enumerate(SECTIONS) if q[0] == key); self.at[key] = self.at[key] if i is None else i; self.in_, self.stack, self.away = True, [], away; self.enter()
    def turn(self, by): self.section((self.sec + by) % len(SECTIONS))
    @pyqtSlot(int)
    def section(self, i):
        if 0 <= i < len(SECTIONS): self.sec = i; self.in_ = self.key_ in ('home', 'astrid'); self.stack, self.away = [], False; self.prompt_ and self.close(); self.enter()
    def enter(self):
        self.sel = ''; self.point = -1; p = self.page
        if self.key_ == 'world': p in LENS and self.lens and self.lens.open(p); self.win.setProperty('page', 'world' if p == 'map' else 'analysis' if p in LENS else p)
        if self.key_ == 'flares' and not DEMO: self.got.pop('flares', None)
        self.window(WINDOWS.get(p, '') if self.in_ else '')
        if p == 'devices' and self.in_ and 'scan' not in self.got: self.scan()
        if p in ('music', 'videos') and not DEMO: self.got.pop('files music', None); self.got.pop('files films', None)
        self.draw(); self.turned.emit()
    def window(self, app, *cmd):
        """A program of its own lies over the content, between the two bars; the others wait out of sight. One that is here already is only brought back, except for Firefox and Remmina, which are told what to show."""
        if app == 'astrid-tool': app = f'astrid-{zlib.crc32(repr(cmd).encode()):x}'
        if DEMO or app == self.front == '': return
        filmed = self.filming; was, self.front = self.front, app; was != app and self.left_film(was); film = self.filming; start = cmd or {'astrid-term': ('foot', '--app-id', 'astrid-term', 'tmux', 'new-session', '-A', '-s', 'deck'), 'firefox': ('web', 'show'), 'org.remmina.Remmina': ('remmina',)}.get(app, ()); start = [app if a == 'astrid-tool' else a for a in start]
        def go():
            sway = lambda *c: subprocess.run(['swaymsg', *c], capture_output=True, text=True).stdout; one = f'[app_id="^{re.escape(app)}$"]'
            for key, by in (('Up', '5%+'), ('Down', '5%-')): film != filmed and sway('--', f'bindsym {key} exec wpctl set-volume -l 1 @DEFAULT_AUDIO_SINK@ {by}' if film else f'unbindsym {key}')
            if was and was != app: sway('--', f'[app_id="^{re.escape(was)}$"] move scratchpad')
            if not app: return sway('--', '[app_id="^astrid-deck$"] focus')
            here = any(w['app'] == app for w in self.programs())
            if here and cmd and app == 'astrid-serial': sway('--', f'{one} kill'); here = False  # one port at a time
            if here: sway('--', f'{one} focus, resize set 1280 616, move absolute position 0 62')
            if start and (not here or cmd and app in ('firefox', 'org.remmina.Remmina')): subprocess.Popen(start, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True, cwd=str(Path.home()))
        threading.Thread(target=go, daemon=True).start(); self.barred.emit()
    @staticmethod
    def programs():
        """Every window that is open, except the Deck's own."""
        out = []
        def walk(n):
            if n.get('pid') and (n.get('app_id') or '') not in OWN: out.append(dict(app=n['app_id'], name=plain(n.get('name') or n['app_id']), id=n['id']))
            for c in n.get('nodes', []) + n.get('floating_nodes', []): walk(c)
        try: walk(json.loads(run('swaymsg', '-t', 'get_tree') or '{}'))
        except ValueError: pass
        return out
    def windows(self):
        """Hears of windows that open and close: one that you have left meanwhile waits out of sight, one that the assistant opened is shown, and after the last one the Deck is back."""
        while True:
            try:
                with subprocess.Popen(['swaymsg', '-t', 'subscribe', '-m', '["window"]'], stdout=subprocess.PIPE, text=True) as p:
                    for l in p.stdout:
                        m = json.loads(l); a = m['container'].get('app_id') or ''
                        if a in OWN: continue
                        if m['change'] == 'new' and a != self.front: self.pressed.emit(f'came {m["container"]["id"]} {a}')
                        if m['change'] == 'close' and a == self.front and not any(w['app'] == a for w in self.programs()): self.pressed.emit('closed')
            except (OSError, ValueError, KeyError): pass
            time.sleep(3)
    def came(self, id, app):
        if app == play.MUSIC: return subprocess.Popen(['swaymsg', '--', f'[con_id={id}] move scratchpad'], stdout=subprocess.DEVNULL)  # it plays out of sight
        known = app in WINDOWS.values() or app.startswith(('astrid-', 'org.remmina'))
        if known and not self.asked_for(app): subprocess.Popen(['swaymsg', '--', f'[con_id={id}] move scratchpad'], stdout=subprocess.DEVNULL)  # it came late, and you are elsewhere
        else: self.window(app, 'true'); self.in_ = True; self.turned.emit(); self.barred.emit()
    def asked_for(self, app): return self.about_['state'] in ('working', 'thinking')  # the assistant opened it
    def p_running(self):
        l = self.got.get('running') if not DEMO else [dict(app='firefox', name='Rack plan', id=1), dict(app='astrid-term', name='Terminal', id=2)]; DEMO or self.job('running', self.programs) if self.ticks % 2 == 0 or l is None else None; seen = set()
        for w in l or []:
            if w['app'] in seen: continue
            seen.add(w['app']); yield R(w['app'], w['name'], dict(firefox='Firefox').get(w['app'], ''), tint=GOOD, ok=lambda w=w: self.window(w['app']), does='Back to it', x=('Close', lambda w=w: subprocess.Popen(['swaymsg', '--', f'[app_id="^{re.escape(w["app"])}$"] kill'], stdout=subprocess.DEVNULL)))
        if l == []: yield say('Nothing. Programs that you leave with B go on running, and are listed here.')

    # --- keys and buttons
    def buttons(self):
        """The four buttons, Select and Start. They come as a joystick of their own, so they work over every program. Y is two buttons in one: held, it listens."""
        held = None
        def long():
            nonlocal held; held = 'spoke'; self.pressed.emit('speak')
        while True:
            try:
                with open('/dev/input/astrid-buttons', 'rb', buffering=0) as f:
                    while b := f.read(24):
                        _, _, kind, code, v = struct.unpack('qqHHi', b); k = KEYS.get(code) if kind == 1 else None
                        if k: self.touched = time.monotonic()
                        if k == 'y' and v == 1: held = threading.Timer(.35, long); held.start()
                        elif k == 'y' and v == 0: (self.pressed.emit('hush') if held == 'spoke' else held and (held.cancel(), self.pressed.emit('y'))); held = None
                        elif k and v == 1: self.pressed.emit(k)
            except OSError: time.sleep(3)
    def fingers(self):
        """When a key was last really pressed. The assistant can type, too; only a finger may answer its questions, and give it more freedom."""
        while True:
            l = {}
            for p in Path('/dev/input').glob('event*'):
                try: l[os.open(p, os.O_RDONLY | os.O_NONBLOCK)] = p
                except OSError: pass
            end = time.time() + 20
            while l and time.time() < end:
                for f in select.select(list(l), [], [], 5)[0]:
                    try: b = os.read(f, 24 * 64)
                    except OSError: end = 0; break
                    if any(struct.unpack('qqHHi', b[i:i + 24])[2] == 1 for i in range(0, len(b) - 23, 24)): self.touched = time.monotonic()
            [os.close(f) for f in l]; l or time.sleep(5)
    real = property(lambda s: DEMO or time.monotonic() - s.touched < 1.2)
    # each wtype is a new keyboard to the program in front, and Firefox loses keys that come before it has taken that in (measured: 60 ms are enough)
    def give(self, *keys): DEMO or subprocess.Popen(['wtype', '-s', '80', *keys], stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    @pyqtSlot(str)
    def key(self, k):
        if k.startswith('came '): return self.came(*k.split(' ', 2)[1:])
        if k in ('recorded', 'drawn'): self.taken = None if k == 'recorded' else self.taken; return self.draw()
        if k.startswith('loud '): return self.sounded(k[5:])
        if k.startswith('letter '): self.window(''); self.open('mail'); self.sub(self.letter, Path(k[7:])); self.draw(); return self.turned.emit()
        if k == 'speak': return self.speak(hold=True)
        if k == 'hush': return self.mouth.stop()
        if k == 'closed':
            if self.front.startswith('astrid-'): self.keep_notes()
            k = 'back' if self.front else ''
        elif self.hand and self.steering(k): return
        if self.filming and k in ('ok', 'x'): return self.film_key(k)
        if self.front and k in ('ok', 'x'): return self.give('-k', 'Return' if k == 'ok' else 'Tab')
        if self.front and k == 'y': return self.wonder(f'In the program that is open on the screen ({self.front}): ')
        if self.front and k not in ('prev', 'next', 'back'): return
        if k in ('prev', 'next'): self.prompt_ and self.close(); return self.turn(1 if k == 'next' else -1)
        if self.prompt_: return self.close() if k == 'back' else None
        if k == 'back' and self.front:
            self.window('')
            if self.page in WINDOWS: return self.out()
            self.draw(); return self.turned.emit()  # back to the list it was opened from
        if self.key_ == 'home': return self.homely(k)
        if not self.in_: return self.beside(k)
        if self.key_ == 'astrid': return self.talking(k)
        if self.key_ == 'world': return self.world(k)
        if self.kind == 'player': return self.playing_key(k)
        l = [r for r in self.rows.r if r['kind'] not in ('head', 'text')]; i = next((n for n, r in enumerate(l) if r['id'] == self.sel), 0); r = l[i] if l else {}; f = self.fns.get(r.get('id'), {})
        if k in ('up', 'down') and l: self.sel = l[max(0, min(len(l) - 1, i + (1 if k == 'down' else -1)))]['id']; self.board.emit()
        elif k in ('left', 'right') and r.get('kind') == 'slide': f['ok'](1 if k == 'right' else -1); self.draw()
        elif k == 'left' or k == 'back': self.leave()
        elif k in ('ok', 'right') and f.get('ok') and r['kind'] != 'slide': f['ok'](); self.draw()
        elif k == 'x' and f.get('x'): f['x'][1](); self.draw()
        elif k == 'x' and self.fns.get('page x'): self.fns['page x'][1](); self.draw()
        elif k == 'y': self.wonder(f.get('ask') or f'About the page “{self.title_}”: ')
    def leave(self):
        if self.stack: self.sel = self.stack.pop()[1]; self.draw()
        else: self.out()
    def out(self):
        """One step back: from a page to its shelf, or home when it was opened from there."""
        if self.away: return self.go_to('home')
        self.in_ = False; self.stack = []; self.draw(); self.turned.emit()
    def homely(self, k):
        i = self.tile
        if k in ('left', 'right'): self.tile = max(0, min(len(TILES) - 1, i + (1 if k == 'right' else -1)))
        elif k in ('up', 'down'): self.tile = i + (ACROSS if k == 'down' else -ACROSS) if 0 <= i + (ACROSS if k == 'down' else -ACROSS) < len(TILES) else i
        elif k == 'ok': return self.press_tile(i)
        elif k == 'y': return self.wonder('')
        self.board.emit()
    @pyqtSlot(int)
    def press_tile(self, i): self.tile = i; self.open(TILES[i], away=True)
    def beside(self, k):
        n = len(self.items_()); a = self.key_
        if k == 'back': return self.go_to('home')
        if k in ('up', 'down'): self.at[a] = max(0, min(n - 1, self.at[a] + (1 if k == 'down' else -1))); self.enter() if a != 'astrid' else self.turned.emit()
        elif k in ('ok', 'right'):
            if a == 'astrid': i = self.items_()[self.at[a]]['key']; self.tell(do='new') if i == 'new' else self.tell(do='open', id=i)
            self.in_ = True; self.enter()
        elif k == 'x' and a == 'astrid' and self.at[a]: i = self.items_()[self.at[a]]; self.certain('delete ' + i['key'], 'delete this chat') and (self.tell(do='delete', id=i['key']), self.at.__setitem__(a, 0))
        elif k == 'y': self.wonder('')
    def world(self, k):
        d, p = self.steer.do, self.page
        if k == 'back': (d('back') if self.deck.chosen_ and p == 'map' else self.out())
        elif p in LENS and k != 'y': self.lens.key(k) and self.open('map', self.away)
        elif p == 'search' and k in ('up', 'down', 'left', 'right', 'ok'): d('ok') if k == 'ok' else self.steer.key(dict(up=Qt.Key.Key_Up, down=Qt.Key.Key_Down, left=Qt.Key.Key_Left, right=Qt.Key.Key_Right)[k]); k == 'ok' and self.win.property('page') == 'world' and self.open('map')
        elif k in ('up', 'down', 'left', 'right'): d('move ' + k)
        elif k == 'ok': d('ok')
        elif k == 'x': d('tab' if p == 'explore' else 'play')
        elif k == 'y': c = self.deck.chosen_ if p == 'map' else None; self.wonder(f'About {plain(c["name"])} ({plain(c["detail"])}), which I passed on {c["when"]}: ' if c else f'About the page {p} in World ({plain(self.lens.view_.get("title", ""))}): ' if p in LENS else 'About where I was: ')
    def say_(self, t): self.toast_ = plain(t)[:160]; self.barred.emit(); QTimer.singleShot(5000, lambda t=self.toast_: self.toast_ == t and (setattr(self, 'toast_', ''), self.barred.emit()))
    def certain(self, what, name):
        if not self.real: return False
        if self.sure_[0] == what and time.time() - self.sure_[1] < 5: self.sure_ = ('', 0); return True
        self.sure_ = (what, time.time()); self.say_(f'Press again to {name}'); return False
    def want(self, title, then, value='', secret=False, hint=''): self.prompt_ = dict(title=title, value=value, secret=secret, hint=hint); self.then = then; self.prompted.emit()
    def close(self): self.prompt_ = {}; self.prompted.emit()
    @pyqtSlot(str)
    def typed(self, t): self.close(); self.then(t); self.draw()

    # --- work that takes a while
    def job(self, name, f, then=None):
        if name in self.busy or DEMO: return
        self.busy.add(name); self.then_ = {**getattr(self, 'then_', {}), name: then}
        def go():
            try: r = f()
            except (RuntimeError, flares.Trouble) as e: r = str(e) or 'It did not work'  # written for the person
            except Exception as e: r = f'{type(e).__name__}: {e}'
            self.done.emit(name, r)
        threading.Thread(target=go, daemon=True).start()
    def take(self, name, r):
        self.busy.discard(name); self.got[name] = r; f = self.then_.pop(name, None); f and f(r)
        if name == 'live':
            try: self.live = json.loads(r) if r else {}
            except ValueError: pass
            if self.live.get('said') and self.live['said'] != self.held: self.say_(self.live['said'])
            self.held = self.live.get('said', ''); self.barred.emit()
        self.draw()
    def tick(self):
        self.ticks += 1; near = self.key_ in ('near', 'system') or self.ticks % 4 == 1
        if not DEMO and near: self.job('live', lambda: ear('look' if self.key_ == 'near' and not self.front else 'live'))
        if not DEMO and (self.sounding != self.calmed or self.sounding and self.ticks % 10 == 0): self.calmed = self.sounding; self.job('calm', lambda n=25 * self.sounding: ear(f'calm {n}'))  # the radios that listen hold back while there is sound: the headset and the network share an antenna with them
        if not DEMO and self.ticks % 3 == 0: self.job('mirror', self.mirror)
        if not DEMO and self.ticks % 30 == 8: self.job('news', self.news, lambda n: n != self.synced and (self.cook() if self.synced is not None or n else None, setattr(self, 'synced', n)))
        if not DEMO and self.ticks % 5 == 3: self.gate()
        self.playing_tick(); DEMO or self.mail_tick(); DEMO or self.ticks % 30 == 12 and self.locate()
        if not DEMO and time.time() - self.cooked > 1800 and 'cook' not in self.busy: self.cook()
        if self.page in ('usb', 'serial', 'pins', 'controls', 'storage', 'screen', 'share', 'capture', 'cable', 'running', 'voice', 'tailscale', 'music') and not self.front: self.draw()
        self.barred.emit()
    @staticmethod
    def news():
        """What the other devices have sent: when it changes, the map is worked out again at once."""
        return sum(p.stat().st_size for d in link.FROM[1:] if d.is_dir() for k in ('Drives', 'Sound', 'Memory', 'Photos', 'Words', 'maps') for p in d.glob(f'*/{k}/**/*') if p.is_file())
    def cook(self): self.cooked = time.time(); self.job('cook', lambda: subprocess.run([sys.executable, 'cook.py', 'new'], cwd=Path(__file__).parent, preexec_fn=lambda: os.nice(12)).returncode, lambda _: self.deck.build())  # the map and the patterns, in a process of their own
    def order(self, o): self.job('order ' + o, lambda: ear(o, 12), lambda r: r.strip() not in ('ok', '') and self.say_(r)); self.job('live', lambda: ear('live'))
    def scan(self): self.job('scan', lambda: json.loads(run('bt', 'scan', '8', '--json', wait=40) or '[]'))

    # --- pages: each gives its rows, and draw() keeps what the keys do apart from what is shown
    def draw(self):
        if self.key_ in ('home', 'astrid', 'world'): self.board.emit(); return
        self.sky_ = []; self.qr_ = []; self.note_ = ''; fn, a = (self.stack[-1][0], self.stack[-1][2]) if self.stack else (getattr(self, 'p_' + self.page), ()); self.title_ = next((q[1] for q in SECTIONS[self.sec][2] if q[0] == self.page), 'New Flare'); self.fns = {}; out = []
        for r in fn(*a):
            if 'ok' in r: self.fns[r['id']] = dict(ok=r.pop('ok'), x=r.pop('x'), ask=r.pop('ask')); r['hint'] = ('' if r['kind'] in ('slide',) else r.pop('does')) if self.fns[r['id']]['ok'] else ''; r['more'] = (self.fns[r['id']]['x'] or [''])[0]
            r.pop('does', None); out.append(r)
        if self.px: self.fns['page x'] = self.px
        self.px = None; self.rows.set(out); l = [r['id'] for r in out if r['kind'] not in ('head', 'text')]
        if self.sel not in l: self.sel = l[0] if l else ''
        self.board.emit()
    px = None
    def sub(self, f, *a): self.stack.append((f, self.sel, a)); self.sel = ''

    def p_drive(self):
        d, l = self.live.get('drive') or {}, self.live; on = d.get('on'); f = l.get('fix')
        if l.get('alert'): yield R('alert', l['alert'], 'A sign, not proof', tint=BAD, ask=f'My uConsole warns: {l["alert"]}. What does that mean, and what should I look for? ')
        yield R('on', 'Collecting' if on else 'Start collecting', 'Networks, devices and towers, with the place where they were heard. Nothing is sent', kind='switch', on=bool(on), ok=lambda: self.order(f'drive {int(not on)}'), does='Stop' if on else 'Start')
        yield head('This drive'); yield R('n', many(d.get('count', 0), 'network', 'networks') if on else 'Not started', f'{d.get("miles", 0):.1f} miles in {span(d.get("secs", 0))}' if on else '', tint=WIFI)
        yield R('fix', 'Position known' if f else 'Looking for satellites' if not self.placed else self.whereabouts()[0] + '. A drive needs satellites', f'Within {f["acc"] * 3.28:.0f} feet, {f["mph"]:.0f} mph' if f else many(len(l.get('sky', [])), 'satellite', 'satellites') + ' heard so far. It needs its antenna and a view of the sky', tint=GOOD if f else GOLD, ok=lambda: self.open('sky'), does='Satellites')
        yield head('All drives'); yield R('kept', many(d.get('kept', 0), 'drive', 'drives') + ' on this device', 'Together with those of your other devices on the map', ok=lambda: self.open('map'), does='Map'); yield R('cook', 'Working out the map' if 'cook' in self.busy else 'Bring the map up to date', 'Happens by itself every half hour', ok=self.cook, does='Start')
    def p_wifi(self):
        l = self.live.get('nets', []); self.note_ = many(len(l), 'network', 'networks') + ', only listened to'
        for n in l: yield R(n['mac'], n['name'] or 'Hidden network', ', '.join(filter(None, (n['security'], f'channel {n["chan"]}', '5 GHz' if n['chan'] > 14 else '2.4 GHz', n['odd'], 'yours' if n['known'] else ''))), f'{n["dbm"]} dBm', BAD if n['odd'] else SAFE.get(n['security'], WIFI), ok=lambda n=n: self.sub(self.net, n['mac']), ask=self.of(n)) | dict(bars=self.bars(n['dbm']))
        if not l: yield say('Listening for networks')
    def of(self, n): return f'About the Wi-Fi network “{plain(n["name"]) or "hidden"}” ({n["security"]}, channel {n["chan"]}, {n["dbm"]} dBm): '
    bars = staticmethod(lambda d: 4 if d > -55 else 3 if d > -67 else 2 if d > -78 else 1)
    def net(self, mac):
        n = next((n for n in self.live.get('nets', []) if n['mac'] == mac), None); self.title_ = 'Wi-Fi network'
        if not n: yield say('Not heard any more'); return
        self.title_ = n['name'] or 'Hidden network'; yield R('s', f'{n["dbm"]} dBm', ago(n['ago']), kind='meter', tint=SAFE.get(n['security'], WIFI)) | dict(value=max(0, min(1, (n['dbm'] + 95) / 60)))
        yield R('sec', {'Open': 'Open: everyone can read along', 'WEP': 'WEP: broken long ago', 'WPA': 'WPA: outdated'}.get(n['security'], n['security']), 'Security', tint=SAFE.get(n['security'], WIFI), ask=self.of(n)); yield R('ch', f'Channel {n["chan"]}', '5 GHz' if n['chan'] > 14 else '2.4 GHz', ask=self.of(n)); yield R('mac', n['mac'], 'Address of the access point' + (', ' + n['odd'] if n['odd'] else ''), ask=self.of(n))
        if n['name']: yield self.joiner(n)
    def joiner(self, n):
        w = self.live.get('wifi', {}); here = w.get('name') == n['name']; go = lambda: self.order('join ' + n['mac']) if n['known'] or n['security'] == 'Open' else self.want(f'Password for {n["name"]}', lambda t: t and self.order(f'join {n["mac"]} {t}'), secret=True)
        return R('join ' + n['mac'], n['name'], 'Connected' if here else 'Connecting' if w.get('joining') == n['name'] else ', '.join(filter(None, ('known' if n['known'] else '', n['security']))), f'{n["dbm"]} dBm', GOOD if here else SAFE.get(n['security'], WIFI), ok=None if here else go, does='Join', x=('Forget', lambda: self.certain('forget ' + n['name'], f'forget {n["name"]}') and self.order('forget ' + n['name'])) if n['known'] else None, ask=self.of(n)) | dict(bars=self.bars(n['dbm']))
    def p_bluetooth(self):
        l = self.live.get('devs', []); self.note_ = many(len(l), 'device', 'devices') + ', only listened to' if not self.live.get('hushed') else 'The listener rests while a device is connected'
        for d in l: yield R(d['id'], d['name'] or d['what'] or 'Unnamed device', ', '.join(filter(None, (d['what'] if d['name'] else '', f'here for {span(d["secs"])}'))), f'{d["dbm"]} dBm', BAD if d['mark'] else BLUE, ok=lambda: self.open('devices'), does='Connect', ask=f'About a Bluetooth device near me ({plain(d["name"]) or "no name"}, {d["what"] or "kind unknown"}, {d["dbm"]} dBm, here for {span(d["secs"])}): ') | dict(bars=self.bars(d['dbm'] + 8))
        if not l: yield say('Listening for devices')
    def p_towers(self):
        m = self.live.get('modem') or {}; c = self.live.get('cells', []); yield R('m', m.get('name') or 'Mobile module', m.get('is', 'No answer'), tint=GOOD if m.get('is') == 'On' else FOG, ok=lambda: self.open('module'), does='Settings', ask='About the mobile module: ')
        if c: yield head('Heard in the last 15 minutes')
        for i in c: yield R(i['id'], i['name'], ', '.join(filter(None, (i['kind'], i['band'], f'channel {i["chan"]}', 'tower ' + i['id'].split('_')[-1]))), f'{i["dbm"]} dBm', TOWER, ask=f'About the mobile tower {i["id"]} ({i["name"]}, {i["kind"]} {i["band"]}, {i["dbm"]} dBm): ') | dict(bars=self.bars(i['dbm'] + 32))
        if self.live.get('operators'): yield head('Networks around'); yield from (R('o' + o, o, 'Heard without a SIM card', tint=TOWER) for o in self.live['operators'])
        if not c and m.get('is') == 'On': yield say('No tower yet. Without a SIM card the module may stay on none; it then looks around every quarter of an hour and lists the networks it hears.')
    placed = None
    def locate(self):
        """Without satellites: where the networks and towers around say this is. For what is noted meanwhile, the listening program is told, too; a drive keeps to satellites."""
        if self.live.get('fix') or not self.lens: self.placed = None; return
        def go():
            f, l = self.lens.facts, self.live; f.db or f.fresh(); r = place.find(f.ask, l.get('nets', []), l.get('cells', []))
            if (not r or r['by'] == 'tower') and link.settings().get('beacondb'):
                try: r = place.lookup(l.get('nets', [])) or r
                except (OSError, ValueError): pass
            if r and r['acc'] < 1000: ear(f'place {r["lat"]:.6f} {r["lon"]:.6f} {r["acc"]:.0f}')
            return r
        self.job('place', go, lambda r: setattr(self, 'placed', r if isinstance(r, dict) else None))
    def whereabouts(self):
        """How well the position is known: words for it, and how exact."""
        f, p = self.live.get('fix'), self.placed; far = lambda m: f'Within {m * 3.28:.0f} feet' if m < 300 else f'Within {m / 1609:.1f} miles'
        return ('Position known', far(f['acc']), GOOD) if f else (dict(networks='Position by networks', tower='Position by a tower').get(p['by'], 'Position by beaconDB'), far(p['acc']) + (f', from {p["n"]} networks' if p['by'] == 'networks' else ''), WIFI) if p else ('No position yet', '', GOLD)
    def p_sky(self):
        f, s = self.live.get('fix'), sorted(self.live.get('sky', []), key=lambda a: -a[4]); self.sky_ = [dict(name=f'{a[0]}{a[1]}', up=a[2], dir=a[3], snr=a[4], tint=SYSTEMS.get(a[0], ('', STEEL))[1]) for a in s]; strong = sum(a[4] >= 20 for a in s); self.note_ = f'{strong} of {len(s)} strong enough'
        if not f and (p := self.placed): yield R('placed', f'{p["lat"]:.4f}, {p["lon"]:.4f}', '. '.join(self.whereabouts()[:2]), tint=WIFI, ask='About my position, which comes from the networks around: ')
        yield R('at', f'{f["lat"]:.5f}, {f["lon"]:.5f}' if f else 'No satellite position yet' if self.placed else 'No position yet', f'Within {f["acc"] * 3.28:.0f} feet, {f["alt"] * 3.28:,.0f} feet up, {f["mph"]:.0f} mph' if f else 'Four strong satellites are needed' if s else 'The module hears none. Is its GNSS antenna connected, and is there sky above?', tint=GOOD if f else GOLD, ask='My uConsole finds no position. ' if not f else 'About my position: ')
        for k, (n, t) in SYSTEMS.items():
            l = [a for a in s if a[0] == k]
            if l: yield R(k, n, f'{sum(a[4] >= 20 for a in l)} strong', str(len(l)), t)
        on = bool(link.settings().get('beacondb')); yield head('Without satellites'); yield say('Then the networks and towers around tell where you are, if you have passed them on a drive before. That is worked out here, and nothing is sent.'); yield R('beacondb', 'Ask beaconDB as well', 'For places you have not driven yet. Sends the addresses of the networks around you to beacondb.net', kind='switch', on=on, ok=lambda: (link.settings(beacondb=not on), self.locate()), does='Switch off' if on else 'Switch on')

    def p_terminal(self): yield R('go', 'Terminal', 'It keeps running while you look at something else', ok=lambda: self.window('astrid-term')); yield say('B, Select and Start bring you back here. When the switch on the back is set to letters, Fn+Alt+Esc does, and Fn+Alt+1 to 9 go to the sections. sudo asks for no password: whoever holds this device owns it.')
    def p_web(self): yield R('go', 'Open Firefox', 'It keeps running while you look at something else', ok=lambda: self.window('firefox')); yield R('at', 'Go to an address', ok=lambda: self.want('Where to?', lambda t: plain(t) and self.browse(self.address(plain(t))), hint='An address, or words to search for'), does='Write'); yield R('ask', 'Let Astrid use it', 'It reads pages, fills in and clicks. It asks you first', tint=GOLD, ok=lambda: self.wonder('In the browser: '), does='Ask'); yield say('Over a page, A is Enter, X the next field, B comes back here. Hold Y and say what you want done: Freefall does it on the screen.')
    @staticmethod
    def address(t): from urllib.parse import quote_plus; return t if re.match(r'(https?|file|about):', t) else 'https://' + t if re.fullmatch(r'[\w-]+(\.[\w-]+)+(:\d+)?(/\S*)?', t) else 'http://' + t if re.fullmatch(r'[\w-]+:\d+(/\S*)?', t) else 'https://duckduckgo.com/?q=' + quote_plus(t)
    def p_login(self):
        w = self.live.get('wifi') or {}; g = self.got.get('gate'); g = g if isinstance(g, dict) else {}; yield R('net', w.get('name') or 'Not connected', dict(open='The internet is reachable', gate='It wants you to sign in first', none='No way to the internet').get(g.get('is'), 'Looking'), tint=GOOD if g.get('is') == 'open' else GOLD if g.get('is') == 'gate' else BAD, ok=lambda: self.open('join'), does='Wi-Fi')
        yield R('go', 'Open its sign-in page', plain(g.get('url', ''))[:80] or 'Any page without encryption: the network puts its own in its place', tint=GOLD, ok=lambda: self.browse(g.get('url') or 'http://neverssl.com'), does='Open'); yield R('again', 'Look again', ok=lambda: self.gate(True), does='Start'); yield say('After you join a network like that, this page opens by itself. Your hardware address is what such networks remember, so most ask only once.')
    def gate(self, now=False):
        """Networks that want a sign-in answer every plain page with their own."""
        w = self.live.get('wifi') or {}; k = w.get('name') if w.get('ip') else None
        if now or k != self.got.get('gate at'):
            fresh = not now and k and 'gate at' in self.got; self.got['gate at'] = k
            if k: self.job('gate', self.knock, lambda g: isinstance(g, dict) and g['is'] == 'gate' and (self.say_(f'{k} wants you to sign in'), fresh and not self.front and self.browse(g['url'])))
    @staticmethod
    def knock():
        r = run('curl', '-s', '-m', '8', '-w', '\n%{http_code} %{redirect_url}', 'http://detectportal.firefox.com/success.txt', wait=12); b, _, l = r.rpartition('\n'); code, _, url = l.partition(' ')
        return dict(**{'is': 'open' if code == '200' and b.strip() == 'success' else 'none' if code in ('', '000') else 'gate'}, url=url if url.startswith('http') else 'http://neverssl.com')
    def ports(self):
        out = []; names = {os.path.realpath(p): p.name for p in Path('/dev/serial/by-id').glob('*')} if Path('/dev/serial/by-id').is_dir() else {}
        for p in sorted([*Path('/dev').glob('ttyUSB*'), *Path('/dev').glob('ttyACM*')]):
            d = Path(f'/sys/class/tty/{p.name}/device').resolve(); u = next((q for q in (d, *d.parents) if (q / 'idVendor').exists()), None)
            if u and word(u / 'idVendor') == '1e0e': continue  # its own mobile module
            out.append((str(p), plain(' '.join(filter(None, (word(u / 'manufacturer'), word(u / 'product')))) if u else names.get(str(p), '')) or 'Serial port'))
        return out
    def p_serial(self):
        s = SPEEDS[self.speed]; l = self.got.get('ports') if DEMO else self.ports(); yield R('speed', f'{s:,} baud', 'Speed', kind='slide', ok=lambda by: setattr(self, 'speed', (self.speed + by) % len(SPEEDS))) | dict(value=self.speed / (len(SPEEDS) - 1)); yield head('Ports')
        for p, n in l: yield R(p, n, p, tint=STEEL, ok=lambda p=p: self.window('astrid-serial', 'foot', '--app-id', 'astrid-serial', '--title', p, 'tio', '-b', str(s), '--log', '--log-directory', str(Path.home()), p), does='Open', ask=f'A board is connected to the serial port {p} ({n}). Find out its speed and what it is. ')
        if not l: yield say('Nothing is plugged in. USB adapters, Arduinos and other boards show up here by themselves.')
        yield say('In the console: Ctrl+T, then Q ends it. What it shows is also kept in a file in your home folder.')
    def usb(self):
        for d in sorted(Path('/sys/bus/usb/devices').glob('[0-9]*-*')) if Path('/sys/bus/usb/devices').is_dir() else []:
            if ':' in d.name or not (d / 'idVendor').exists(): continue
            i = f'{word(d / "idVendor")}:{word(d / "idProduct")}'; own = {'1eaf:0024': 'Keyboard and trackball', '1e0e:9001': 'Mobile module'}.get(i) or ('Hub inside' if word(d / 'bDeviceClass') == '09' else ''); drivers = sorted({(q / 'driver').resolve().name for q in d.glob(f'{d.name}:*') if (q / 'driver').exists()}); yield dict(id=i, at=d.name, name=plain(' '.join(filter(None, (word(d / 'manufacturer'), word(d / 'product'))))) or own or 'USB device', own=own, speed=word(d / 'speed'), power=word(d / 'bMaxPower'), drivers=drivers)
    def p_usb(self):
        l = self.got.get('usb', []) if DEMO else list(self.usb()); other = [d for d in l if not d['own']]; yield head('Plugged in')
        for d in other: yield R(d['at'], d['name'], ', '.join(filter(None, (d['id'], f'{d["speed"]} Mbit/s', d['power'], ' '.join(d['drivers']) or 'no driver'))), tint=GOOD if d['drivers'] else GOLD, ask=f'This USB device is plugged in: {d["name"]} ({d["id"]}, drivers: {", ".join(d["drivers"]) or "none"}). What is it, and what can I do with it here? ')
        if not other: yield say('Nothing. Sticks, serial adapters, programmers, logic analysers, radio receivers and Ethernet adapters all work here.')
        yield head('Inside'); yield from (R(d['at'], d['own'], d['id'], tint=FOG) for d in l if d['own'])
        yield say('This port can only be a host. On this board the USB-C socket carries power alone, and the one USB line of the processor feeds keyboard and module; a computer can never see the uConsole as a USB device. To hand files over, use Share under System, or a USB stick.')
    def p_devices(self):
        l = self.got.get('scan') or []; self.px = ('Look again', self.scan); self.note_ = 'Looking around' if 'scan' in self.busy else many(len(l) if isinstance(l, list) else 0, 'device', 'devices') + '. Connect only to your own'
        if isinstance(l, str): yield say(l); return
        for d in l: yield R(d['address'], plain(d['name']) or 'Unnamed device', ', '.join([d['address'], *map(plain, d['offers'][:2])]), f'{d["dbm"]} dBm', BLUE, ok=lambda d=d: (self.sub(self.device, d), self.job('look ' + d['address'], lambda: json.loads(self.checked('bt', 'look', d['address'], '--json')))), does='Connect', ask=self.learn(d)) | dict(bars=self.bars(d['dbm'] + 8))
        if not l and 'scan' not in self.busy: yield say('Nothing heard. Put the device into pairing mode, and close the phone app that uses it.')
    learn = staticmethod(lambda d: f'Connect to my Bluetooth device “{plain(d["name"]) or "without a name"}” ({d["address"]}), work out how it is controlled, and make buttons for it on the page Controls. ')
    def checked(self, *cmd):
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=90, stdin=subprocess.DEVNULL)
        if r.returncode: raise RuntimeError(plain(r.stderr)[-200:] or 'It did not answer')
        return r.stdout
    def device(self, d):
        a = d['address']; self.title_ = plain(d['name']) or 'Unnamed device'; r = self.got.get('look ' + a); wait = 'look ' + a in self.busy; self.note_ = 'Connecting' if wait else ''
        yield R('learn', 'Let Astrid work out the controls', 'It reads what the device offers and makes buttons for it', tint=GOLD, ok=lambda: self.wonder(self.learn(d)), does='Ask', ask=self.learn(d)); yield R('pair', 'Pair', 'For keyboards, speakers and whatever asks for a bond', ok=lambda: self.job('pair', lambda: self.checked('bt', 'pair', a) and self.checked('bt', 'connect', a), lambda t: self.say_(t)), does='Pair', x=('Forget', lambda: self.job('pair', lambda: self.checked('bt', 'forget', a), self.say_)))
        if isinstance(r, str): yield say(r)
        elif r:
            for s in r:
                yield head(s['name'] if s['name'] != 'Unknown' else s['uuid'])
                for c in s['has']: yield R(c['number'], c['name'] if c['name'] != 'Unknown' else c['uuid'][:8], ', '.join(c['can']), c.get('text') or c.get('hex', '')[:24], ok=(lambda c=c: self.job('read', lambda: json.loads(self.checked('bt', 'read', a, str(c['number']), '--json')), lambda v: self.say_(v if isinstance(v, str) else f'{v["hex"]}  {v["text"]}'))) if 'read' in c['can'] else None, does='Read', x=('Write', lambda c=c: self.want(f'Bytes for {c["name"]}', lambda t: t and self.job('write', lambda: self.checked('bt', 'write', a, str(c['number']), t), self.say_), hint='Hex such as 01ff00, or text:hello')) if any(q.startswith('write') for q in c['can']) else None, ask=f'About the characteristic {c["uuid"]} ({c["name"]}) of my Bluetooth device {a}: ')
    def p_network(self):
        w = self.live.get('wifi') or {}; h = self.got.get('hosts'); self.px = ('Look again', self.hosts); yield R('me', w.get('name') or 'Not connected', w.get('ip', ''), tint=GOOD if w.get('ip') else FOG, ok=lambda: self.open('join'), does='Wi-Fi'); yield R('scan', 'Looking' if 'hosts' in self.busy else 'Find the devices in this network', 'Only in networks that are yours', ok=self.hosts, does='Start')
        if isinstance(h, list):
            yield head(many(len(h), 'device', 'devices'))
            for q in h: yield R(q['ip'], q['name'] or q['maker'] or 'Unknown', ', '.join(filter(None, (q['ip'], q['maker'] if q['name'] else ''))), tint=STEEL, ok=lambda q=q: (self.sub(self.host, q), self.job('host ' + q['ip'], lambda: run('nmap', '-Pn', '-T4', '-F', '-sV', '--version-light', q['ip'], wait=120))), does='Look closer', ask=f'About the device {q["ip"]} ({q["name"] or q["maker"] or "unknown"}) in my network: ')
        elif h: yield say(h)
    def hosts(self):
        def go():
            r = run('sudo', '-n', 'nmap', '-sn', '-T4', '-oX', '-', self.live.get('wifi', {}).get('ip', '') + '/24', wait=90); import xml.etree.ElementTree as X
            return [dict(ip=next(a.get('addr') for a in q.iter('address') if a.get('addrtype') == 'ipv4'), name=plain(next((n.get('name') for n in q.iter('hostname')), '')), maker=plain(next((a.get('vendor') for a in q.iter('address') if a.get('vendor')), ''))) for q in X.fromstring(r).iter('host')]
        self.job('hosts', go) if self.live.get('wifi', {}).get('ip') else self.say_('Join a Wi-Fi network first')
    def host(self, q):
        self.title_ = q['name'] or q['ip']; r = self.got.get('host ' + q['ip'], ''); self.note_ = 'Looking closer' if 'host ' + q['ip'] in self.busy else ''; yield R('ip', q['ip'], q['maker'], ask=f'About the device {q["ip"]} in my network: ')
        for m in re.finditer(r'(?m)^(\d+)/tcp +open +(\S+) *(.*)$', r):
            go = {'ssh': lambda: self.want(f'User name on {q["ip"]}', lambda u: re.fullmatch(r'[\w.-]+', u) and self.shell(q['ip'], 'ssh', f'{u}@{q["ip"]}')), 'http': lambda p=m[1]: self.browse(f'http://{q["ip"]}:{p}')}.get(m[2]); yield R(m[1], f'{m[2]}, port {m[1]}', plain(m[3]), tint=GOOD, ok=go, ask=f'{q["ip"]} in my network answers on port {m[1]} ({m[2]} {plain(m[3])}). ')
    def p_controls(self):
        n = 0
        for f in sorted((LAB / 'controls').glob('*.json')) if not DEMO else self.got.get('controls', []):
            try: c = json.loads(f.read_text()) if not DEMO else f; l = [(plain(b['name'])[:60], str(b['run'])) for b in c['controls']]
            except (OSError, ValueError, KeyError, TypeError): continue
            yield head(plain(c.get('name', ''))[:60]); n += 1; name = f.name if not DEMO else c['name']
            for i, (b, cmd) in enumerate(l): yield R(f'{name} {i}', b, plain(cmd)[:110], self.got.get(f'press {name} {i}', ''), GOLD, ok=lambda name=name, i=i, cmd=cmd: self.tell(do='press', file=name, n=i, run=cmd), does='Press', ask=f'About the control “{b}” of {plain(c.get("name", ""))}: ')
        if not n: yield say('None yet. Open Bluetooth devices, choose one of yours and let Astrid work out how it is controlled. What it learns becomes buttons here; things on your network and on serial ports work as well.')
    def p_pins(self):
        for m in re.finditer(r'(?m)^ *(\d+): +(\S+) +(.*?)\| (hi|lo|--) +// (.*)$', self.got.get('pins', '') if DEMO else run('pinctrl', 'get', '0-27')): own = {15: 'mobile module', 24: 'mobile module', **{i: 'screen and power' for i in range(4, 14)}}.get(int(m[1])); yield R(m[1], f'GPIO {m[1]}', ', '.join(filter(None, (plain(m[5].split('=')[-1]), 'used by the ' + own if own else ''))), dict(hi='high', lo='low').get(m[4], ''), GOOD if m[4] == 'hi' else FOG, ask=f'About GPIO {m[1]} of my uConsole ({plain(m[5])}, now {m[4]}): ')
        yield say('The pins work with 3.3 volts. Ask Astrid to switch or watch one.')

    def p_join(self):
        l = self.live.get('nets', []); w = self.live.get('wifi') or {}; seen = set(); yield R('now', w.get('name') or 'Not connected', w.get('ip', ''), f'{w["dbm"]} dBm' if w.get('name') else '', GOOD if w.get('ip') else FOG); yield head('Around')
        for n in sorted(l, key=lambda n: (not n['known'], -n['dbm'])):
            if n['name'] and n['name'] not in seen: seen.add(n['name']); yield self.joiner(n)
        a = self.live.get('antenna', 1); yield head('Radio'); yield R('antenna', 'Antenna: ' + ('on the plug' if a == 2 else 'built in'), 'For Wi-Fi and Bluetooth. Take the one with which a headset does not break up', ok=lambda: self.order(f'antenna {3 - a}'), does='Change')
    def p_assistant(self):
        a = self.about_; f = a.get('freedom') == 'free'; key = lambda: self.want('Key for the model', lambda t: t and self.tell(do='set', key=t), secret=True, hint='It stays on this device, and goes only to the address below')
        yield R('free', 'Works on its own' if f else 'Asks before it acts', 'Reading this machine never needs a yes. Erasing, switching off and the like always do', kind='switch', on=not f, ok=lambda: self.tell(do='set', freedom='ask' if f else 'free') if f or self.certain('free', 'let it run commands as root without asking') else None, does='Change')
        yield R('effort', dict(low='Quick', medium='Balanced', high='Thorough').get(a.get('effort', 'medium'), a.get('effort')), 'How long it thinks', ok=lambda: self.tell(do='set', effort=dict(low='medium', medium='high').get(a.get('effort', 'medium'), 'low')), does='Change'); yield head('Model')
        yield R('model', a.get('model') or 'None', 'Name of the model', ok=lambda: self.want('Name of the model', lambda t: t and self.tell(do='set', model=t), a.get('model', '')), does='Change'); yield R('url', a.get('url') or '', 'Its address. One on your own network works too', ok=lambda: self.want('Address of the model', lambda t: t and self.tell(do='set', url=t), a.get('url', '')), does='Change')
        yield R('kind', {'openai-chat': 'Chat Completions', 'anthropic': 'Anthropic Messages', 'openai-responses': 'Responses'}.get(a.get('kind'), ''), 'The language it speaks', ok=lambda: self.tell(do='set', kind=dict(zip(k := ['openai-chat', 'anthropic', 'openai-responses'], k[1:] + k[:1]))[a.get('kind', 'openai-chat')]), does='Change'); yield R('key', 'A key is set' if a.get('ready') else 'No key yet', 'Its key', tint=GOOD if a.get('ready') else BAD, ok=key, does='Enter')
        yield say('What you write to it, and what its commands print, goes to this model. The engine is Microsoft FreeHand.')
    def p_module(self):
        m = self.live.get('modem') or {}; on = m.get('want'); yield R('on', 'Mobile module', m.get('is', 'No answer'), kind='switch', on=bool(on), ok=lambda: self.order(f'modem {int(not on)}'), does='Off' if on else 'On'); yield R('sim', {'Ready': 'SIM card ready', 'Wants its PIN': 'The SIM card wants its PIN'}.get(m.get('sim'), 'No SIM card'), 'Towers and satellites need none', tint=GOOD if m.get('sim') == 'Ready' else FOG, ask='A SIM card is in my uConsole. Help me set up mobile data. ' if m.get('sim') == 'Ready' else 'What do I need for mobile data on my uConsole? ')
        yield R('t', 'Towers', many(len(self.live.get('cells', [])), 'tower', 'towers') + ' heard', tint=TOWER, ok=lambda: self.open('towers')); yield R('s', 'Satellites', many(len(self.live.get('sky', [])), 'satellite', 'satellites') + ' heard', tint=SKY, ok=lambda: self.open('sky')); yield say('It takes about 20 seconds to start, and makes the battery last less long.')
    def light(self): p = next(iter(sorted(Path('/sys/class/backlight').glob('*'))), None) if Path('/sys/class/backlight').is_dir() else None; return p
    def p_screen(self):
        p = self.light(); b = int(word(p / 'brightness') or 5) if p else 5; top = int(word(p / 'max_brightness') or 9) if p else 9
        def bright(by):
            try: (p / 'brightness').write_text(str(max(1, min(top, b + by))))
            except (OSError, TypeError): self.say_('The brightness could not be changed')
        yield R('b', 'Brightness', kind='slide', right=f'{b}', ok=bright) | dict(value=b / top); v, _ = self.volume_()
        yield R('v', 'Volume', kind='slide', right=f'{v * 100:.0f}%', ok=lambda by: self.louder(5 * by)) | dict(value=v); on = link.settings().get('mirror', True); yield head('Big screen'); yield R('hdmi', 'Same picture on HDMI', 'Connected' if self.got.get('mirror') else 'Nothing connected', kind='switch', on=on, ok=lambda: link.settings(mirror=not on), does='Change')
    def mirror(self):
        """The same picture on a screen at the HDMI socket, while there is one."""
        there = any(word(p) == 'connected' for p in Path('/sys/class/drm').glob('card*-HDMI-A-*/status')); p = getattr(self, 'glass', None); want = there and link.settings().get('mirror', True)
        if want and (not p or p.poll() is not None):
            o = json.loads(run('swaymsg', '-t', 'get_outputs') or '[]'); hdmi = next((q['name'] for q in o if q['name'].startswith('HDMI')), None); own = next((q['name'] for q in o if q['name'].startswith('DSI')), None)
            if hdmi and own: self.glass = subprocess.Popen(['wl-mirror', '--fullscreen-output', hdmi, own], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif p and p.poll() is None and not want: p.terminate()
        return there
    def p_storage(self):
        l = self.live; s = l.get('sync') or {}; yield R('room', f'{size(l.get("room", 0))} free', f'of {size(l.get("all", 0))}', kind='meter', tint=STEEL) | dict(value=1 - l.get('room', 0) / max(l.get('all', 1), 1)); yield head('Backup on GitHub'); off = s.get('said') == 'Not set up'
        yield R('sync', 'Copying' if s.get('busy') else 'Copy now', (s.get('said') or 'Not yet') + (f', {ago(int(time.time() - s["at"]))}' if s.get('at') else ''), tint=GOOD if s.get('said') == 'Up to date' else FOG, ok=lambda: self.order('sync'), does='Start', ask='The backup says: ' + str(s.get('said')) + '. ' if s.get('said') else ''); yield R('auto', 'By itself, on Wi-Fi', kind='switch', on=bool(s.get('auto', True)), ok=lambda: self.order(f'autosync {int(not s.get("auto", True))}'), does='Change')
        yield say('uconsole/write-card.sh sets the backup up when it knows your repository.' if off else 'What your other devices have collected comes with it, and shows on the map.')
    def p_share(self):
        n = self.got.get('spot') if isinstance(self.got.get('spot'), dict) else {}; ip = self.live.get('wifi', {}).get('ip', ''); ssh = self.got.get('ssh', False) if DEMO else Path('/home/pi/.ssh/authorized_keys').exists(); yield R('spot', n.get('name') or 'Hotspot', f'Password: {n["word"]}' if n else 'Other devices join the uConsole. It leaves its own Wi-Fi meanwhile', kind='switch', on=bool(n), ok=self.spot, does='Off' if n else 'On'); yield head('Files and shell')
        yield R('ssh', f'ssh pi@{n.get("ip") or ip or "astrid-uconsole.local"}' if ssh else 'SSH is off', 'With the key that write-card.sh put here. Files: sftp, the same address' if ssh else 'Give write-card.sh your public key, then it is on', tint=GOOD if ssh else FOG, ask='Help me copy files between my computer and my uConsole. ')
    def spot(self):
        if self.got.get('spot'): return self.job('spot', lambda: run('sudo', '-n', 'nmcli', 'connection', 'delete', 'Astrid hotspot', wait=30) and {})
        import secrets; w = ''.join(secrets.choice('abcdefghjkmnpqrstuvwxyz23456789') for _ in range(12)); name = 'Astrid uConsole'
        def go():
            r = run('sudo', '-n', 'nmcli', 'device', 'wifi', 'hotspot', 'con-name', 'Astrid hotspot', 'ssid', name, 'password', w, wait=45); run('sudo', '-n', 'nmcli', 'connection', 'modify', 'Astrid hotspot', 'connection.autoconnect', 'no')
            if 'successfully' not in r: self.stirred.emit(plain(r) or 'The hotspot did not start'); return {}
            return dict(name=name, word=w, ip='10.42.0.1')
        self.job('spot', go)
    def p_power(self):
        go = lambda what, name: lambda: self.certain(what, name) and subprocess.Popen(['sudo', '-n', 'systemctl', what]); b = self.live.get('battery', -1); yield R('bat', f'{b}% battery' if b >= 0 else 'Battery', 'Charging' if self.live.get('charging') else 'On battery', kind='meter', tint=BAD if 0 <= b < 15 else GOOD) | dict(value=max(b, 0) / 100); yield R('off', 'Switch off', ok=go('poweroff', 'switch off'), does='Switch off'); yield R('re', 'Restart', ok=go('reboot', 'restart'), does='Restart')
        yield head('About'); yield R('v', 'Astrid on the uConsole', f'Linux {os.uname().release}' if not DEMO else 'Linux 7.3.1', ask='How is this system doing? Look at its logs, memory and temperature. ')

    # --- the assistant
    def dial(self):
        if not DEMO and self.line.state() == QLocalSocket.LocalSocketState.UnconnectedState: self.line.connectToServer(ASK)
    def lost(self): self.about_ = dict(self.about_, state='off'); self.chatted.emit()
    def tell(self, **m): self.line.write((json.dumps(m) + '\n').encode()) if self.line.state() == QLocalSocket.LocalSocketState.ConnectedState else self.say_('The assistant is starting') if not DEMO else None
    def hear(self):
        while self.line.canReadLine():
            try: self.heard(json.loads(bytes(self.line.readLine())))
            except ValueError: pass
    def heard(self, m):
        if 'chats' in m: self.old = m['chats']; self.turned.emit()
        if 'rows' in m: self.talk = m['rows']; self.point = -1; self.show()
        if 'row' in m:
            i, r = m['i'], m['row']; fresh = r.get('state') == 'ask' and (i >= len(self.talk) or self.talk[i].get('state') != 'ask')
            if i < len(self.talk): self.talk[i] = r
            else: self.talk.append(r)
            if fresh: self.asked_at, self.choice = time.time(), 1 if r.get('grave') or time.time() - self.typed_at < 6 else 0; self.key_ == 'astrid' and not self.front or (self.go_to('astrid', away=self.away) if self.front else self.say_('Astrid asks for your permission'))
            self.show(i)
        if 'about' in m: idle = self.about_.get('state') != 'idle' and m['about']['state'] == 'idle'; self.about_ = m['about']; self.key_ == 'system' and self.draw(); idle and (self.tell(do='chats'), self.keep_flares(), self.read_out(), self.front and self.say_('Astrid is done. B shows its answer'))
        if 'eyes' in m: self.eyes_ready(m['eyes'])
        if 'pressed' in m: self.got[f'press {m["file"]} {m["n"]}'] = m['pressed'][:40]; self.say_(m['pressed']); self.draw()
        self.chatted.emit()
    def show(self, i=None):
        def one(n, r): return dict(kind=r['kind'], text=dress(r['text']) if r['kind'] == 'astrid' else r['text'], state=r.get('state', ''), where=r.get('where', ''), command=r.get('command', ''), out='\n'.join(plain_lines(r.get('out', '')).splitlines()[-(40 if n == self.point else 6):]), secs=r.get('secs', 0), grave=bool(r.get('grave')), open=n == self.point or r.get('state') in ('run', 'ask'))
        self.chat.set([one(n, r) for n, r in enumerate(self.talk)]) if i is None else self.chat.put(i, one(i, self.talk[i]))
    asks = property(lambda s: next((r for r in reversed(s.talk) if r.get('state') == 'ask'), None))
    def choices(self): r = self.asks; return [] if not r else ['Run it', 'No'] + (['Yes to all of this kind in this chat'] if r.get('wide') else [])
    @pyqtSlot()
    def typing(self): self.typed_at = time.time()
    def talking(self, k):
        if q := self.asks:
            if k in ('left', 'up', 'right', 'down'): self.choice = (self.choice + (1 if k in ('right', 'down') else -1)) % len(self.choices()); return self.chatted.emit()
            if k == 'ok' and self.real and time.time() - max(self.asked_at, self.typed_at) > .9: self.tell(do='answer', id=q['ask'], yes=self.choice != 1, chat=self.choice == 2); return  # a key that was already on its way answers nothing
            if k == 'ok': return
        if k == 'x': return self.tell(do='stop')
        if k in ('back', 'left'): self.point = -1; self.show(); return self.out()
        steps = [i for i, r in enumerate(self.talk) if r['kind'] == 'step']
        if k in ('up', 'down') and self.talk: n = self.point if self.point >= 0 else len(self.talk); l = [i for i in range(len(self.talk)) if (i < n if k == 'up' else i > n)]; self.point = (l[-1] if k == 'up' else l[0]) if l else (self.point if k == 'up' else -1); self.show(); self.chatted.emit()
    @pyqtSlot(str)
    def send(self, t):
        if t.strip(): self.draft_ = ''; self.point = -1; self.tell(do='say', text=t)
    def wonder(self, t):
        """Y: the assistant, with a sentence begun."""
        self.window(''); self.draft_ = t; self.go_to('astrid', away=self.key_ == 'home' or self.away); QTimer.singleShot(300, lambda: setattr(self, 'draft_', ''))

    # --- speaking, and Freefall, which works the program in front
    def speak(self, hold=False, test=False):
        if self.mouth.on: return self.mouth.stop()
        if not voice.able(): return self.say_('Whisper is not on this device')
        self.for_ = 'test' if test else 'hand' if self.front else 'chat'; self.mouth.start(link.settings().get('voice', 'careful'), hold)
    def gauge(self, state, v): self.said_ = (state, v); self.barred.emit()
    def understood(self, text, bad):
        if bad: return self.say_(bad)
        if not text: return self.say_('I heard nothing')
        if self.for_ == 'test': self.tested = text; return self.draw()
        if self.for_ == 'hand': return self.steer_app(text)
        if self.key_ != 'astrid': self.go_to('astrid', away=self.key_ == 'home' or self.away)
        self.send(text)
    def read_out(self):
        t = self.talk[-1]['text'] if self.talk and self.talk[-1]['kind'] == 'astrid' else ''
        if t and link.settings().get('aloud'): subprocess.Popen(['espeak-ng', '-v', 'en-us', '-s', '165', '--', plain(re.sub(r'[`*#]', '', t))[:600]], stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    def steer_app(self, text):
        """What you want done in the program in front: Freefall looks at the screen, and does it with pointer and keys."""
        if not link.settings().get('sees'): self.hand = dict(ask='first', text='Freefall looks at this screen, and the picture goes to your model. All right?', want=text); return self.barred.emit()
        self.hand = dict(label='Looking', want=text, said='')
        if self.eyes_ and self.eyes_.poll() is None: self.order_hand(do='text', text=text, spoken=True)
        else: self.tell(do='eyes')
        self.barred.emit()
    def eyes_ready(self, r):
        if not self.hand.get('want') or self.eyes_ and self.eyes_.poll() is None: return  # the answer goes to everyone who listens, also when somebody else asked
        if r is not True: self.hand = {}; return self.say_(str(r))
        p = self.eyes_ = subprocess.Popen(['/opt/astrid/freefall/bin/python', '/opt/astrid/voice/hands.py'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        def go():
            for l in p.stdout: self.seen_.emit(l)
            self.seen_.emit('{"gone": true}')
        threading.Thread(target=go, daemon=True).start()
    def order_hand(self, **m):
        try: self.eyes_.stdin.write(json.dumps(m) + '\n'); self.eyes_.stdin.flush()
        except (OSError, AttributeError): self.hand = {}
    def acted(self, l):
        try: m = json.loads(l)
        except ValueError: return
        h = self.hand
        if m.get('ready'): h.get('want') and self.order_hand(do='text', text=h['want'], spoken=True)
        elif 'ask' in m and h:
            t = plain(m['text']); near = plain(m.get('near', '')); h['blind'] = bool(BLIND.search(t)) and not m.get('risky'); t += f'. It says there: “{near}”' if near else ''
            if h.get('all') and h['blind']: self.order_hand(do='answer', id=m['ask'], yes=True)
            else: h.update(ask=m['ask'], text=t); self.asked_at = time.time()
        elif 'doing' in m and h: h['label'] = plain(m['doing'])[:70]
        elif 'said' in m: h and h.update(label=plain(m['said'])[:120]); self.say_(m['said'])
        elif m.get('state') in ('done', 'stopped'): self.hand = {}; m['state'] == 'done' and self.say_('Done')
        elif 'error' in m or 'gone' in m: h and self.say_(m.get('error', 'Freefall has stopped')); self.hand = {}
        self.barred.emit()
    def steering(self, k):
        """Keys while Freefall works: B stops it, and its questions are answered with A and B. True when the key was for that."""
        h = self.hand
        if h.get('ask') and (k in ('ok', 'back') or k == 'x' and h.get('blind')):
            if k != 'back' and (not self.real or time.time() - self.asked_at < .6): return True
            a = h.pop('ask'); h['all'] = h.get('all') or k == 'x'
            if a == 'first': k == 'ok' and link.settings(sees=True); self.hand = {}; k == 'ok' and self.steer_app(h['want'])
            else: self.order_hand(do='answer', id=a, yes=k != 'back')
        elif k == 'back': self.order_hand(do='stop'); self.hand = {}; self.say_('Stopped')
        else: return False
        self.barred.emit(); return True

    # --- what the screen reads
    def tiles_(self):
        l = self.live; f = [q for q in self.flares_() if q['flare']]; todo = sum(len(q['tasks']) - q['done'] for q in f); d = l.get('drive') or {}; w = l.get('wifi') or {}; g = [a for a in l.get('sky', []) if a[4] >= 20]
        n = dict(astrid='Working' if self.about_['state'] not in ('idle', 'off') else 'Ask, or say it', newflare=many(todo, 'open task', 'open tasks') if f else 'Start a project', web='Firefox', terminal='A shell', files=f'{size(l["room"])} free' if l.get('room') else '', notes='Write', code=many(len(self.flares_()), 'project', 'projects'), machines='SSH', remote='Windows, VNC', mail=self.post_(), music=plain(self.tune['title']) if self.tune.get('playing') else 'YouTube Music', videos='YouTube, files', drive=f'{d.get("miles", 0):.1f} miles' if d.get('on') else 'Off', wifi=f'{len(l.get("nets", []))} around', bluetooth=f'{len(l.get("devs", []))} around', sky=self.whereabouts()[0] if l.get('fix') or self.placed else f'{len(g)} of 4 needed', map='Your world', timeline='Analysis', capture='Recording' if self.taken else 'This network', join=w.get('name') or 'Not connected')
        name = dict(astrid='Astrid', newflare='New Flare', web='Browser', drive='Drive', join='Join Wi-Fi', remote='Remote'); return [dict(key=k, name=name.get(k) or next(q[1] for _, _, s in SECTIONS for q in s if q[0] == k), sub=n[k], on=k == 'drive' and bool(d.get('on')) or k == 'capture' and bool(self.taken) or k == 'music' and bool(self.tune.get('playing')) or k == 'mail' and bool(self.fresh_mail) or k == 'astrid' and self.about_['state'] not in ('idle', 'off')) for k in TILES]
    def home_(self):
        l = self.live; w = l.get('wifi') or {}; f = l.get('fix'); s = l.get('sync') or {}; return dict(date=time.strftime('%A, %B %-d'), lines=[q for q in (dict(t=l['alert'], tint=BAD) if l.get('alert') else None, dict(t=f'{w["name"]}, {w["ip"]}' if w.get('ip') else 'Not connected', tint=GOOD if w.get('ip') else GOLD), dict(t=self.whereabouts()[0], tint=self.whereabouts()[2] if f or self.placed else FOG), dict(t=f'Backup: {s["said"]}', tint=GOOD if s.get('said') == 'Up to date' else FOG) if s.get('said') else None, dict(t='Hold Y and speak' if self.got.get('mic') else 'Y: ask Astrid', tint=GOLD)) if q])
    tiles = pyqtProperty('QVariantList', tiles_, notify=barred); home = pyqtProperty('QVariantMap', home_, notify=barred); tiled = pyqtProperty(int, lambda s: s.tile, notify=board); qr = pyqtProperty('QStringList', lambda s: s.qr_, notify=board)
    sections = pyqtProperty('QVariantList', lambda s: [n for _, n, _ in SECTIONS], constant=True); chosen = pyqtProperty(int, lambda s: s.sec, notify=turned); where = pyqtProperty(str, lambda s: s.key_, notify=turned); items = pyqtProperty('QVariantList', items_, notify=turned); item = pyqtProperty(int, lambda s: s.at[s.key_], notify=turned); inside = pyqtProperty(bool, lambda s: s.in_, notify=turned)
    wide = pyqtProperty(bool, lambda s: s.in_ and (s.key_ in ('home', 'world') or bool(s.front) or s.kind == 'player'), notify=turned); kind = pyqtProperty(str, lambda s: 'player' if s.stack and s.stack[-1][0] == s.player else s.page, notify=turned); play = pyqtProperty('QVariantMap', play.Play.play_, notify=barred); title = pyqtProperty(str, lambda s: s.title_, notify=board); note = pyqtProperty(str, lambda s: s.note_, notify=board); list = pyqtProperty(QObject, lambda s: s.rows, constant=True); mark = pyqtProperty(int, lambda s: next((i for i, r in enumerate(s.rows.r) if r['id'] == s.sel), -1), notify=board); sky = pyqtProperty('QVariantList', lambda s: s.sky_, notify=board)
    def hints_(self):
        r = next((r for r in self.rows.r if r['id'] == self.sel), {}); p = self.page
        if self.prompt_: return [['Enter', 'Done'], ['B', 'Cancel']]
        if self.hand: return [['A', 'Yes'], *([['X', 'Yes, for all of this task']] if self.hand.get('blind') else []), ['B', 'No']] if self.hand.get('ask') else [['B', 'Stop']]
        if self.filming: return [['◀▶', 'Back, forward'], ['▲▼', 'Volume'], ['A', 'Skip the advertisement' if self.film.get('skip') and self.front == play.FILM else 'Play, pause'], ['X', 'Fill the screen'], ['B', 'Leave']]
        if self.front: return [['A', 'Enter'], ['X', 'Next field'], ['B', 'Leave it open'], ['Hold Y', 'Say what to do']]
        if self.key_ == 'home': return [['▲▼◀▶', 'Choose'], ['A', 'Open'], ['Select Start', 'Sections'], ['Hold Y', 'Speak']]
        if not self.in_: return [['▲▼', 'Choose'], ['A', 'Open'], ['B', 'Home']] + ([['X', 'Delete']] if self.key_ == 'astrid' and self.at['astrid'] else [])
        if self.key_ == 'astrid': return [['◀▶', 'Choose'], ['A', 'Answer']] if self.asks else [['A', 'Send'], ['▲▼', 'Read back'], ['B', 'Chats']] + ([['X', 'Stop']] if self.about_['state'] not in ('idle', 'off') else [])
        if self.key_ == 'world' and p in LENS: return ([['◀▶▲▼', 'Hour and day'], ['X', 'Kind']] if p == 'timeline' else [['A', 'Do it']] if p == 'agents' else [['▲▼', 'Choose']] + ([['◀▶', 'Group']] if p != 'flares' else [])) + ([['A', 'On the map']] if self.lens and self.lens.view_.get('spot') else []) + [['B', 'Back'], ['Y', 'Ask Astrid']]
        if self.key_ == 'world': return dict(map=[['◀▶', 'Time'], ['▲▼', 'View'], ['A', 'What is here'], ['X', 'Play']], search=[['▲▼', 'Choose'], ['A', 'Show on the map']], explore=[['◀▶▲▼', 'Move'], ['A', 'Open'], ['X', 'Arrange']]).get(p, [['◀▶▲▼', 'Move']]) + [['B', 'Back'], ['Y', 'Ask Astrid']]
        if self.kind == 'player': return [['◀▶', '10 seconds'], ['▲▼', 'Volume'], ['A', 'Skip the advertisement' if self.tune.get('skip') else 'Pause' if self.tune.get('playing') else 'Play'], ['X', 'Next song'], ['B', 'Back'], ['Y', 'Ask Astrid']]
        return ([['◀▶', 'Change']] if r.get('kind') == 'slide' else []) + ([['A', r['hint']]] if r.get('hint') else []) + ([['X', r.get('more') or self.fns.get('page x', [''])[0]]] if r.get('more') or self.fns.get('page x') else []) + [['B', 'Back'], ['Y', 'Ask Astrid']]
    hints = pyqtProperty('QVariantList', hints_, notify=barred)
    def bar_(self):
        l = self.live; m, w = l.get('modem') or {}, l.get('wifi') or {}; return dict(clock=time.strftime('%-I:%M'), half=time.strftime('%p').upper(), battery=l.get('battery', -1), charging=bool(l.get('charging')), wifi=self.bars(w['dbm']) if w.get('ip') else 0, tower=bool(m.get('tower')), module=m.get('is') == 'On', fix=bool(l.get('fix')), driving=bool((l.get('drive') or {}).get('on')), alert=l.get('alert', ''), toast=(self.hand.get('text') if self.hand.get('ask') else 'Freefall: ' + self.hand.get('label', '')) if self.hand else dict(listen='Listening', think='Working out what you said').get(self.said_[0]) or self.toast_ or (f'Playing: {plain(self.tune["title"])[:60]}' if self.tune.get('playing') and self.kind != 'player' else ''), loud=self.volume_()[0] if time.time() < self.loud_[0] and self.kind != 'player' else -1.0, voice=self.said_[1] if self.said_[0] == 'listen' else -1.0, thinking=self.about_['state'] not in ('idle', 'off'), asks=bool(self.asks))
    bar = pyqtProperty('QVariantMap', bar_, notify=barred); words = pyqtProperty(QObject, lambda s: s.chat, constant=True); about = pyqtProperty('QVariantMap', lambda s: dict(s.about_, choices=s.choices(), choice=s.choice, point=s.point), notify=chatted); draft = pyqtProperty(str, lambda s: s.draft_, notify=turned); prompt = pyqtProperty('QVariantMap', lambda s: s.prompt_, notify=prompted)


def plain_lines(t): return re.sub(r'[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]', '', re.sub(r'\x1b\[[0-9;?]*[A-Za-z]', '', str(t)))


def check():
    """The keys, without a screen: DECK_STATION=demo python station.py"""
    from PyQt6.QtCore import QCoreApplication; import station_demo
    app = QCoreApplication([]); told = []
    class Win:
        def setProperty(self, *_): pass
        def property(self, _): return 'world'
    class Deck: chosen_ = None
    class Steer:
        did = []
        def do(self, o): self.did.append(o)
        def key(self, k): self.did.append(k)
    import lens; s = Station(Deck(), None, Win(), Steer(), lens.Lens(None, link.DATA)); s.lens.look = s.lens.now; s.tell = lambda **m: told.append(m); s.order = lambda o: told.append(o); press = lambda *k: [s.key(q) for q in k]; mark = lambda: s.rows.r[s.mark]
    for _, _, l in SECTIONS:
        for k, *_ in l: assert s.open(k) and s.page == k and (k in WINDOWS or s.key_ == 'world' or s.rows.r), k; press('down', 'up'); assert s.hints_()
    assert Station(Deck(), None, Win(), Steer()).key_ == 'home'; s.open('home'); press('down', 'down', 'right', 'ok'); assert s.page == 'wifi' and s.in_; press('back'); assert s.key_ == 'home' and s.tile == 11; press('next'); assert s.key_ == 'astrid'; press('prev', 'prev'); assert s.key_ == 'system' and not s.in_; press('back'); assert s.key_ == 'home'  # it starts at home, and back leads there
    s.open('drive'); press('ok'); assert told.pop() == 'drive 0'  # A on the first row stops the drive
    s.open('wifi'); press('down', 'ok'); assert s.stack and s.title_ == 'Fern Lane 4'; press('down'); assert mark()['id'] == 'sec'; press('back'); assert not s.stack and mark()['text'] == 'Fern Lane 4'  # back is back on the same row
    press('back'); assert not s.in_; press('down'); assert s.page == 'bluetooth' and not s.in_; press('ok'); assert s.in_; press('y'); assert s.key_ == 'astrid' and 'Kitchen Speaker' in s.draft_
    s.open('join'); press('down', 'down', 'down', 'ok'); assert s.prompt_['secret']; press('ok'); assert s.prompt_; s.typed('open sesame'); assert told.pop() == 'join 02:00:00:00:00:01 open sesame' and not s.prompt_
    s.open('controls'); press('ok'); assert told.pop() == dict(do='press', file='Desk Lamp', n=0, run='bt write 02:11:22:33:44:55 14 7e0004f00001ff00ef')
    s.open('assistant'); n = len(told); press('ok'); assert len(told) == n; press('ok'); assert told.pop() == dict(do='set', freedom='free')  # more freedom takes a second press
    s.open('astrid'); station_demo.talk(s); n = len(told); press('ok'); assert len(told) == n; s.asked_at -= 2; press('ok'); assert told.pop()['yes'] is True  # a key that was on its way answers nothing
    press('right', 'ok'); assert told.pop()['yes'] is False
    said = []; s.order_hand = lambda **m: said.append(m); s.hand = dict(want='w', label=''); s.acted('{"ask": "a", "text": "click 6 4 (always asks: no element names what this click lands on)"}'); s.asked_at = 0; globals()['DEMO'] = False; s.touched = 0; s.steering('x'); assert not said  # a key that nobody pressed says yes to nothing
    globals()['DEMO'] = True; s.steering('x'); s.acted('{"ask": "b", "text": "press return (the focused element is unknown)"}'); assert [m['id'] for m in said] == ['a', 'b'] and all(m['yes'] for m in said); s.acted('{"ask": "c", "text": "click Delete (this deletes something)"}'); s.asked_at = 0; s.steering('x'); assert s.hand['ask'] == 'c' and len(said) == 2; s.steering('back'); assert said[-1] == dict(do='answer', id='c', yes=False); s.hand = {}; del s.order_hand
    s.hand = dict(all=True); s.order_hand = lambda **m: said.append(m); s.acted('{"ask": "d", "text": "click 6 4 (always asks: no element names what this click lands on)", "near": "Buy now", "risky": true}'); assert s.hand['ask'] == 'd' and 'Buy now' in s.hand['text'] and said[-1]['id'] == 'c'; s.hand = {}; del s.order_hand
    q = dict(kind='step', text='Erase the stick', command='mkfs.ext4 /dev/sda', where='root', state='ask', grave=True, ask='z'); s.heard(dict(row=q, i=7)); assert s.choice == 1 and len(s.choices()) == 2; s.heard(dict(row=dict(q, state='no'), i=7)); s.heard(dict(row=dict(s.talk[6], state='done'), i=6)); assert not s.asks
    assert '<img' not in dress('<img src=http://x/> **a** `b`') and '<b>a</b>' in dress('**a**'); s.open('map'); press('left', 'x', 'next'); assert s.steer.did[-2:] == ['move left', 'play'] and s.key_ == 'near'
    s.open('music'); press('ok'); assert s.kind == 'player'; asked = []; s.tell_player = lambda *a: asked.append(a); s.louder = lambda by: asked.append(by); at = s.play_()['at']; press('right'); assert asked.pop()[:2] == ('music', 'seek') and 9 < s.play_()['at'] - at < 11; press('up', 'down'); assert asked == [5, -5]; press('ok'); assert asked.pop() == ('music', 'pause') and not s.play['playing']; press('x'); assert asked.pop() == ('music', 'next'); press('back'); assert s.kind == 'music' and s.in_
    s.front = play.FILM; s.film = dict(title='x', skip=False); asked.clear(); press('ok'); assert asked == [('video', 'pause')] and s.hints_()[1] == ['▲▼', 'Volume']; s.media('next'); assert asked[-1] == ('video', 'seek', '+30'); s.front = ''; s.film = {}; del s.tell_player, s.louder; s.sounded('Volume: 0.50'); assert s.bar_()['loud'] == .5
    s.told_player('music', 'state', dict(title='Blue', artist='Miles Davis', cover='https://a.example/c', at=1, long=337, playing=True, signed=True, queue=[])); assert s.play_()['title'] == 'Blue' and s.play_()['cover'] and s.play_()['playing'] and s.tune['signed']; s.open('music'); assert mark()['id'] == 'now'  # as the music program answers
    ids = lambda: [r['id'] for r in s.rows.r]; s.open('videos'); assert 'signin' in ids() and 'later' not in ids(); v = dict(id='abcdefghijk', title='Rack tour', by='Lab', about='', long='9:12'); s.told_player('video', 'warm', dict(signed=True, new=[v])); s.draw(); assert {'later', 'history', 'abcdefghijk'} < set(ids()) and next(r for r in s.rows.r if r['id'] == 'signin')['text'].startswith('Signed in') and not s.film; s.mine = {}
    s.open('mail'); sent = []; s.box.send = lambda d: sent.append(d); s.job = lambda n, f, then=None: then(f()) if then else f(); s.sub(s.letter, 'd'); s.draw(); s.sel = 'send'; press('ok'); assert not sent; s.touched = 0; globals()['DEMO'] = False; press('ok'); globals()['DEMO'] = True; assert not sent, 'a key that nobody pressed sent a mail'
    d = dict(post.drafts()[0], file=Path('/nonexistent/d')); post.drafts = lambda: [d]; s.sub(s.letter, d['file']); s.draw(); s.sel = 'send'; press('ok', 'ok'); assert sent == [d] and not s.stack[-1][2] == (d['file'],)
    s.live = dict(s.live, fix=None); s.placed = dict(lat=40.0, lon=-30.0, acc=60, by='networks', n=5); assert s.whereabouts()[:2] == ('Position by networks', 'Within 197 feet, from 5 networks'); s.open('sky'); assert any(r['id'] == 'placed' for r in s.rows.r)
    print('the uConsole\'s keys work')


if __name__ == '__main__': check()
