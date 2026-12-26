"""A Meta Neural Band as another way to steer: this app like an air mouse, or the TV on the network like its remote.

band/ holds the reader, a small app that only talks to the band and to this file. Nothing here touches the Mac's own pointer or keys.
The band is claimed for this Mac in here too; the reader does it, with a sign-in on Meta's own page that this file never sees.
"""
import json
import pathlib
import queue
import subprocess
import threading
import time

from PyQt6.QtCore import QObject, QTimer, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtNetwork import QLocalServer

import link

HERE = pathlib.Path(__file__).parent
APP = HERE.parent / 'Helpers/Astrid Band.app' if link.PACKED else HERE / 'band/Astrid Band.app'
PAGES = ('world', 'search', 'patterns', 'cameras', 'explore')
KEYS = dict(up=19, down=20, left=21, right=22, ok=23, back=4, home=3, louder=24, quieter=25, wake=224)
DECK = [('Point with the forearm', 'Moves the ring'), ('Thumb and index finger', 'Tap opens. Hold and move drags'), ('Thumb and middle finger', 'Tap goes back. Hold returns to the world'), ('The same, held, and turn the wrist', 'Closer, or through a list'), ('Thumb along the index finger', 'Left and right change the screen, up and down scroll'), ('Middle finger twice', 'Over to the TV')]
TV = [('Thumb along the index finger', 'Up, down, left, right'), ('Thumb and index finger', 'Tap is OK. Hold is a long OK'), ('The same, held, and turn the wrist', 'Quickly along a row, or through a film'), ('Thumb and middle finger', 'Tap goes back. Hold goes home'), ('The same, held, and turn the wrist', 'Louder, quieter'), ('Middle finger twice', 'Back to the deck')]


SETUP = ['Remove the band in the Meta AI app, and under Bluetooth in this Mac\'s System Settings if it stands there', 'Hold its button for about 16 seconds. Let go when it flashes white and orange: it is reset', 'Press Claim my band and sign in with Meta in the window that opens', 'Hold the button for 3 seconds, until it flashes white, and leave the band near the Mac', 'Allow it when macOS asks to pair']


class Moves:
    """From fingers that meet and part to taps, holds, turns and double taps. A pinch is only ever one of them."""
    TURN, HOLD, TWICE = 8, .55, .32  # degrees; seconds; seconds. Wrists differ: these are the places to tune
    def __init__(self): self.down, self.tapped = {}, None
    def feed(self, t, what, f, d=0.0):
        out = self.tick(t)
        if what == 'down': self.down[f] = [t, 0.0]
        elif what == 'turn' and f in self.down:
            h = self.down[f]; was = abs(h[1]) >= self.TURN; h[1] = h[1] + d if not was else h[1]
            if was: out.append(('turn', f, d))
        elif what == 'up' and f in self.down:
            t0, turned = self.down.pop(f)
            if abs(turned) >= self.TURN: pass
            elif t - t0 >= self.HOLD: out.append(('hold', f, 0))
            elif f != 'middle': out.append(('tap', f, 0))  # only the middle finger has a double tap, so the other need not wait for one
            elif self.tapped: self.tapped = None; out.append(('twice', f, 0))
            else: self.tapped = t
        return out
    def tick(self, t):
        if self.tapped and t - self.tapped > self.TWICE and 'middle' not in self.down: self.tapped = None; return [('tap', 'middle', 0)]
        return []


class Remote:
    """Presses keys on the TV through one adb line that stays open: about 55 ms each. What could not be sent in time is dropped, never sent late."""
    def __init__(self, neb, said): self.neb, self.said, self.q, self.line = neb, said, queue.Queue(), None; threading.Thread(target=self.work, daemon=True).start()
    def press(self, k, long=False): self.q.qsize() < 8 and self.q.put((time.time(), k, long))
    def work(self):
        while True:
            t, k, long = self.q.get()
            if k is None: break
            codes = [KEYS[k]]
            while not long and not self.q.empty() and self.q.queue[0][1] and not self.q.queue[0][2]: codes.append(KEYS[self.q.get()[1]])
            if time.time() - t < 1.5: self.said('' if self.send(f'input keyevent {"--longpress " if long else ""}{" ".join(map(str, codes))}\n') else 'The TV does not answer. Is it on, and set up under Projector?')
        self.line and self.line.kill()
    def send(self, s):
        for fresh in (False, True):
            try:
                if fresh or not self.line or self.line.poll() is not None:
                    self.line and self.line.kill(); self.line = None
                    if not self.neb.d.get('address'): return False
                    if fresh: self.neb.adb('connect', self.neb.d['address'], wait=8)
                    self.line = self.open()
                    try: self.line.wait(.3); continue  # it ended at once: not connected
                    except subprocess.TimeoutExpired: pass
                self.line.stdin.write(s.encode()); self.line.stdin.flush(); return True
            except OSError: pass
        return False
    def open(self):
        from nebula import ADB
        return subprocess.Popen([ADB, '-s', self.neb.d['address'], 'shell'], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Band(QObject):
    changed, moved, told = pyqtSignal(), pyqtSignal(), pyqtSignal(str)

    def __init__(self, neb, act, page, turn, back, home=link.HOME):
        """`act` does what a mouse does; `page()` says which screen is open and `turn(p)` opens one; `back()` closes what is on top."""
        super().__init__(); self.act, self.page, self.turn, self.back, self.path = act, page, turn, back, str(home / 'band.sock'); self.server = self.wire = None; self.text, self.trouble, self.battery, self.state, self.target = '', '', -1, 'off', 'deck'; self.remote = Remote(neb, self.told.emit); self.told.connect(self.tell)
        self.clock = QTimer(self); self.clock.setInterval(60); self.clock.timeout.connect(lambda: self.do(self.moves.tick(time.time()))); self.wait = QTimer(self); self.wait.setSingleShot(True); self.wait.timeout.connect(lambda: self.wire or self.fail('The band reader did not start.')); self.clear()
    def clear(self): self.moves, self.at, self.held, self.sum, self.rest = Moves(), [.5, .5], False, dict(index=0.0, middle=0.0), b''
    def tell(self, s):
        if s != self.trouble: self.trouble = s; self.changed.emit()
    def fail(self, s): self.use(False); self.text = s; self.changed.emit()

    @pyqtSlot(bool)
    def use(self, on):
        if on and not self.server:
            QLocalServer.removeServer(self.path); self.server = QLocalServer(self); self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption); self.server.newConnection.connect(self.met); self.clear(); self.state, self.text, self.trouble = 'calling', 'Starting the band reader', ''
            if not self.server.listen(self.path): return self.fail('The band reader could not be reached.')
            self.wait.start(90000); threading.Thread(target=self.launch, daemon=True).start()
        elif not on and self.server:
            self.let(); self.wait.stop(); self.clock.stop(); s, w, self.server, self.wire = self.server, self.wire, None, None; w and w.disconnectFromServer(); s.close(); self.state, self.text, self.target = 'off', '', 'deck'
        self.changed.emit(); self.moved.emit()
    def launch(self):
        if not link.PACKED and (not APP.exists() or APP.stat().st_mtime < (HERE / 'band/main.swift').stat().st_mtime): subprocess.run([str(HERE / 'band/build.sh')], capture_output=True)
        if self.server: subprocess.run(['open', '-n', '-g', '-a', str(APP), '--args', self.path], capture_output=True)  # an app of its own, so that macOS asks for Bluetooth in its name
    def met(self):
        w = self.server.nextPendingConnection()
        if self.wire: return w.disconnectFromServer()
        self.wait.stop(); self.wire = w; w.readyRead.connect(self.read); w.disconnected.connect(lambda: self.wire is w and self.fail('The band reader ended.')); self.clock.start(); self.ask()
    def ask(self): self.wire and self.wire.write(json.dumps(dict(aim=self.target == 'deck', tall=.5625)).encode() + b'\n')
    def send(self, **v): self.wire and self.wire.write(json.dumps(v).encode() + b'\n')
    @pyqtSlot(bool)
    def claim(self, on): self.send(claim=on)
    @pyqtSlot()
    def forget(self): self.send(forget=True)
    def read(self):
        self.rest += bytes(self.wire.readAll()); *lines, self.rest = self.rest.split(b'\n')
        for l in lines: self.hear(json.loads(l))
    def let(self):
        if self.held: self.held = False; self.act('up', *self.at)

    def hear(self, v):
        t, deck = time.time(), self.target == 'deck'
        for k, x in v.items():
            if k == 'at' and deck: self.at = x; self.act('move' if self.held else 'hover', *x); self.moved.emit()
            elif k in ('down', 'up'):
                if x == 'index' and deck and (k == 'down') != self.held: self.held = k == 'down'; self.act(k, *self.at); self.moved.emit()
                self.do(self.moves.feed(t, k, x))
            elif k == 'turn': self.do(self.moves.feed(t, k, *x))
            elif k == 'swipe': self.do([('swipe', x, 0)])
            elif k == 'battery': self.battery = x; self.changed.emit()
            elif k == 'state': self.state, self.text = x, v.get('text', ''); x != 'on' and self.let(); self.changed.emit(); self.moved.emit()
    def do(self, moves): [(self.on_deck if self.target == 'deck' else self.on_tv)(*m) for m in moves]
    def steps(self, f, d, each):
        self.sum[f] += d; n = int(self.sum[f] / each); self.sum[f] -= n * each; return n
    def on_deck(self, what, f, d):
        p = self.page()
        if what == 'swipe' and f in ('left', 'right'): self.let(); self.turn(PAGES[(PAGES.index(p) + (1 if f == 'right' else -1)) % len(PAGES)])
        elif what == 'swipe': self.act('wheel', *self.at, 300 if f == 'up' else -300)
        elif f != 'middle': pass  # the index finger is the mouse button
        elif what == 'turn': self.act('wheel', *self.at, d * (-20 if p in ('search', 'cameras') else 20))  # clockwise is closer, and further down a list
        elif what == 'tap': self.back()
        elif what == 'hold': self.turn('world')
        elif what == 'twice': self.aim('tv')
    def on_tv(self, what, f, d):
        press = self.remote.press
        if what == 'swipe': press(f)
        elif what == 'turn': n = self.steps(f, d, 12 if f == 'index' else 6); [press((('right', 'left') if f == 'index' else ('louder', 'quieter'))[n < 0]) for _ in range(abs(n))]
        elif what == 'tap': press('ok' if f == 'index' else 'back')
        elif what == 'hold': press('ok', True) if f == 'index' else press('home')
        elif what == 'twice': self.aim('deck')
    @pyqtSlot(str)
    def aim(self, at):
        if at == self.target or not self.server: return
        self.let(); self.target, self.trouble = at, ''; self.sum = dict(index=0.0, middle=0.0); self.ask()
        if at == 'tv': self.remote.press('wake')
        self.changed.emit(); self.moved.emit()

    status = pyqtProperty('QVariantMap', lambda s: dict(on=bool(s.server), state=s.state, text=s.trouble or s.text, battery=s.battery, tv=s.target == 'tv', setup=SETUP, gestures=[list(g) for g in (TV if s.target == 'tv' else DECK)]), notify=changed)
    pointers = pyqtProperty('QVariantList', lambda s: [dict(x=s.at[0], y=s.at[1], closed=s.held, held=0.0)] if s.state == 'on' and s.target == 'deck' else [], notify=moved)


def demo():
    import socket, tempfile
    from types import SimpleNamespace as N
    from PyQt6.QtCore import QCoreApplication
    m = Moves(); go = lambda *e: [x[:2] for a in e for x in m.feed(*a)]
    assert go((0, 'down', 'index'), (.1, 'up', 'index')) == [('tap', 'index')] and go((1, 'down', 'index'), (1.8, 'up', 'index')) == [('hold', 'index')]
    assert go((2, 'down', 'middle'), (2.1, 'up', 'middle')) == [] and m.tick(2.2) == [] and m.tick(2.5) == [('tap', 'middle', 0)] and m.tick(2.6) == []
    assert go((3, 'down', 'middle'), (3.1, 'up', 'middle'), (3.3, 'down', 'middle'), (3.45, 'up', 'middle')) == [('twice', 'middle')] and m.tick(9) == []
    assert go((10, 'down', 'middle'), *[(10 + i / 10, 'turn', 'middle', 3) for i in range(1, 8)], (11, 'up', 'middle')) == [('turn', 'middle')] * 4  # a turn is neither a hold nor a tap
    app = QCoreApplication([]); did, keys, opened = [], [], []; page = ['world']; neb = N(d=dict(address='x')); home = pathlib.Path(tempfile.mkdtemp()); b = Band(neb, lambda *a: did.append(a), lambda: page[0], lambda p: page.__setitem__(0, p), lambda: did.append(('back',)), home); b.remote.send = lambda s: keys.append(s.strip()) or True; b.launch = lambda: opened.append(1)
    spin = lambda s=.15: [app.processEvents() or time.sleep(.01) for _ in range(int(s * 100))]
    b.use(True); c = socket.socket(socket.AF_UNIX); c.connect(b.path); f = c.makefile('r'); spin(); assert opened and json.loads(f.readline()) == dict(aim=True, tall=.5625)
    say = lambda *v: (c.sendall(b''.join(json.dumps(x).encode() + b'\n' for x in v)), spin()); say(dict(state='on', text=''), dict(at=[.4, .5]), dict(down='index'), dict(at=[.5, .5]), dict(up='index'), dict(swipe='right'), dict(swipe='left'), dict(swipe='left'))
    assert did == [('hover', .4, .5), ('down', .4, .5), ('move', .5, .5), ('up', .5, .5)] and page == ['explore'] and b.pointers[0]['x'] == .5, (did, page)
    say(dict(down='middle'), dict(up='middle'), dict(down='middle'), dict(up='middle')); assert b.status['tv'] and not b.pointers and json.loads(f.readline())['aim'] is False
    say(dict(swipe='up'), dict(down='index'), dict(up='index'), dict(down='index'), dict(turn=['index', 9]), dict(turn=['index', 25]), dict(up='index'), dict(down='middle'), dict(turn=['middle', -9]), dict(turn=['middle', -13]), dict(up='middle')); assert ' '.join(k.split('keyevent ')[1] for k in keys) == '224 19 23 22 22 25 25', keys
    n = len(did); say(dict(down='index')); time.sleep(.6); say(dict(up='index')); assert keys[-1] == 'input keyevent --longpress 23' and len(did) == n
    say(dict(state='none', text='Not set up')); b.claim(True); spin(); assert json.loads(f.readline()) == dict(claim=True) and b.status['state'] == 'none' and not b.pointers
    b.forget(); spin(); assert json.loads(f.readline()) == dict(forget=True)
    b.use(False); spin(); assert c.recv(10) == b'' and not b.status['on']; b.remote.q.put((0, None, 0)); print('band ok')


if __name__ == '__main__': demo()
