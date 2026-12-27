"""On the CardputerZero the small screen and its keys steer this window (cardputer-zero/src/main.cpp): one line comes in, one line about how things are goes back."""
import json
import os
import socket
import struct
import threading
import time

import numpy as np
from PyQt6.QtCore import QEvent, QObject, Qt, pyqtSignal
from PyQt6.QtGui import QGuiApplication, QKeyEvent
from PyQt6.QtNetwork import QLocalServer

import ask

PAGES, VIEWS = ('world', 'search', 'patterns', 'photos', 'explore'), ('walk', 'fly', 'above'); K = Qt.Key
KEYS = dict(up=K.Key_Up, down=K.Key_Down, left=K.Key_Left, right=K.Key_Right)


def who(c):
    """The user at the other end."""
    with socket.socket(fileno=os.dup(int(c.socketDescriptor()))) as s: return struct.unpack('3i', s.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[1] if hasattr(socket, 'SO_PEERCRED') else os.getuid()


class Remote(QObject):
    told = pyqtSignal(object, str)
    def __init__(self, path, win, deck, mind, roam, layers, finger, shoot):
        super().__init__(); self.win, self.deck, self.mind, self.roam, self.finger, self.shoot = win, deck, mind, roam, finger, shoot; self.desk = None;  # desk: the uConsole's screens (station.py)
        self.layers = [(k, n) for k, n, _ in layers if k != 'town']  # buildings are fetched and drawn in thousands: too much for this device
        self.server = QLocalServer(self); self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption | QLocalServer.SocketOption.GroupAccessOption); QLocalServer.removeServer(path); self.server.listen(path) or print('No remote:', self.server.errorString()); self.server.newConnection.connect(self.come); self.told.connect(self.tell); self.facts = None; self.drawn = 0; win.frameSwapped.connect(self.count)
    def count(self): self.drawn += 1
    def come(self):
        while c := self.server.nextPendingConnection(): c.disconnected.connect(c.deleteLater); c.readyRead.connect(lambda c=c: self.read(c)); self.read(c)
    def read(self, c):
        if not c.canReadLine(): return
        l = bytes(c.readLine(4000)).decode('utf-8', 'replace').strip()
        if self.desk and l.split(' ')[0] in ('flare', 'speak', 'sql', 'overview', 'mail'):  # from the uConsole's shell (uconsole/harness/bin/deck, flares.py)
            if l.startswith(('flare', 'speak', 'mail')) and (who(c) not in (0, os.getuid(), *((__import__('pwd').getpwnam('lab').pw_uid,) if l.startswith('flare') else ()))): return self.tell(c, 'Not from here')  # the user that may only look around starts nothing, and nobody else opens the microphone
            if l == 'speak': self.desk.speak(); return self.tell(c, 'Listening')
            if l.startswith('mail'): return self.desk.asked_mail(l[5:], lambda t: self.told.emit(c, t))
            if l.startswith('flare'): return self.desk.asked_flare(l[6:], lambda t: self.tell(c, t))
            return threading.Thread(target=lambda: self.told.emit(c, self.count_(l)), daemon=True).start()
        if l == 'patterns' or l.startswith('find '): c.write((self.find(l) + '\n').encode()); c.flush(); return c.disconnectFromServer()
        try: self.do(l)
        except Exception as e: print(f'Remote: {l}: {type(e).__name__} {e}')  # one odd line must not stop the next
        c.write((self.state() + '\n').encode()); c.flush(); c.disconnectFromServer()

    def tell(self, c, t):
        try: c.write((t + '\n').encode()); c.flush(); c.disconnectFromServer()
        except RuntimeError: pass  # it has not waited
    def count_(self, l):
        """The database of everything collected, with rounded places and without addresses, as for any other agent (mcp.py)."""
        import mcp
        try: self.facts = self.facts or mcp.Desk(exact=False); r = self.facts.overview() if l == 'overview' else self.facts.sql(l[4:]); return json.dumps(r, ensure_ascii=False, default=str)
        except Exception as e: return f'{type(e).__name__}: {e}'
    def find(self, l):
        """For the assistant's shell (uconsole/harness/bin/deck): what the search finds, without addresses, exact places and whole number plates."""
        b = self.mind.brain
        if not b: self.mind.wake('search'); return 'Everything collected is being read in. Ask again in a minute'
        if l == 'patterns': return json.dumps([ask.clean(f'{g["title"]}. {g["text"]}') for g in b.found] or ['Nothing stands out yet'])
        return json.dumps(ask.rows(b.search(l[5:], self.deck.here_[::2])).split('\n'))
    def key(self, k):
        for t in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease): QGuiApplication.sendEvent(self.win, QKeyEvent(t, k, Qt.KeyboardModifier.NoModifier))
    def wheel(self, x, n): self.finger('wheel', x, .5, n)
    def do(self, l):
        what, _, a = l.partition(' '); d, p, x = self.deck, self.win.property('page'), self.roam
        if self.desk and what in ('open', 'say', 'media'): return self.desk.open(a) if what == 'open' else self.desk.media(a) if what == 'media' else self.desk.say_(a)
        if what == 'page' and a in PAGES: self.win.setProperty('page', a)
        elif what == 'search': p == 'search' or self.win.setProperty('page', 'search'); self.mind.look(a[:80])
        elif what == 'hold': k, _, on = a.partition(' '); k in tuple('wasdqe') and d.hold(k, on == '1')
        elif what == 'layer' and a in dict(self.layers): d.toggle(a)
        elif what == 'play': x.flip('tour') if p == 'explore' else d.play()
        elif what in ('more', 'less'):
            s = 1 if what == 'more' else -1
            if p == 'world': d.fast(1.5 ** s) if d.mode == 'walk' else d.zoom(300 * s)
            elif p == 'explore': x.pull(.6 * s)
            elif p == 'patterns': self.wheel(.28, 240 * s)
        elif what == 'move' and a in KEYS:
            side, up = (a == 'right') - (a == 'left'), (a == 'down') - (a == 'up')
            if p == 'world':
                if up: d.keys.clear(); d.go(VIEWS[(VIEWS.index(d.mode) - up) % 3])
                elif d.mode == 'fly': d.drag(-70 * side, 0)
                elif d.world: d.seek(min(max(d.at + .01 * side, 0), 1))
            elif p == 'explore': x.drag(-120 * side, -120 * up)
            elif p == 'patterns': self.wheel(.8, -300 * up) if up else None
            else: self.key(KEYS[a])
        elif what == 'ok':
            if p == 'world': self.what()
            elif p == 'explore': x.tap(x.size[0] / 2, x.size[1] / 2)
            elif p == 'search' and self.mind.pick_: self.mind.world_(self.mind.pick_['j']); self.win.setProperty('page', 'world')
        elif what == 'tab' and p == 'explore': w = [i['key'] for i in x.status['ways']]; w and x.arrange(w[(w.index(x.way) + 1) % len(w)])
        elif what == 'picture': self.shoot(self.win, os.path.join(os.environ['DECK_HOME'], 'picture.png'))  # for tests, as "astrid picture" is for the small screen
        elif what == 'back': x.home() if p == 'explore' else d.choose(-1)
    def what(self):
        """What is closest right here; asked again, the next one."""
        d, w = self.deck, self.deck.world
        if w is None or w.empty: return
        ok = np.flatnonzero((w.when <= (1e12 if d.all else d.t)) & np.array([d.on.get(k, True) and k not in ('sound', 'words') for k in w.layer])); x, _, z = d.here_; near = ok[np.argsort(np.hypot(w.xyz[ok, 0] - x, w.xyz[ok, 2] - z))][:12].tolist()
        if near: i = d.chosen_.get('i'); d.playing = False; d.choose(near[(near.index(i) + 1) % len(near) if i in near else 0])

    def title(self, p):
        d, m = self.deck, self.mind
        if d.world is None: return 'Reading the map'
        if d.world.empty: return 'Nothing collected yet'
        if p == 'world': return d.chosen_['name'] if d.chosen_ else ', '.join(filter(None, (d.hud_.get('street'), ' '.join(filter(None, (d.hud_.get('clock'), d.hud_.get('half')))))))
        if p == 'search': return m.result_.get('text') or ('' if m.brain else 'Reading everything in')
        if p == 'patterns': return m.found_[0]['title'] if m.found_ else 'Looking for patterns' if m.busy else 'Not enough collected yet to find patterns'
        if p == 'photos': return str((self.win.findChild(QObject, 'photos') or self.win).property('title') or '')
        return (self.roam.about(self.roam.pin_).get('name') or '') if self.roam.pin_ >= 0 else ''
    def state(self):
        d, p = self.deck, self.win.property('page'); plain = lambda t: ' '.join(str(t).split())[:120]
        return '\t'.join(f'{k}={plain(v)}' for k, v in dict(page=p, mode=d.mode, playing=int(d.playing), speed=f'{d.speed:.1f}'.removesuffix('.0'), at=f'{min(max(d.at, 0), 1):.4f}', title=self.title(p), ask=self.mind.query, drawn=self.drawn, layers='|'.join(f'{k}:{n}:{int(bool(d.on.get(k)))}' for k, n in self.layers)).items())
