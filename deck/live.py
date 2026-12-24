"""What the projector's home screen shows of this Mac while nothing is projected: cards with small pictures and a few counts. Goes over the quiet line only, and only what changed."""
import json, threading, time
from pathlib import Path

from PyQt6.QtCore import QBuffer, QObject, QSize, Qt, QTimer
from PyQt6.QtGui import QImage

GOLD, SEEN = '#d8b56a', '#7fe3c4'
when = lambda t: time.strftime('%-I:%M %p' if time.time() - t < 72000 else '%b %-d, %-I:%M %p', time.localtime(t))

def small(im):
    """640 by 360, filled, as a JPEG."""
    im = QImage(im) if isinstance(im, str) else im
    if im.isNull(): return b''
    q = QSize(640, 360); im = im.scaled(q, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation); im = im.copy((im.width() - 640) // 2, (im.height() - 360) // 2, 640, 360); b = QBuffer(); b.open(QBuffer.OpenModeFlag.WriteOnly); im.save(b, 'JPG', 80); return bytes(b.data())


class Live(QObject):
    def __init__(self, neb, deck, mind, eyes, view=None, layers=()):
        super().__init__(); self.neb, self.deck, self.mind, self.eyes, self.view, self.layers = neb, deck, mind, eyes, view, layers; self.line, self.sent, self.told, self.busy, self.world, self.grab, self.n, self.asked = None, {}, '', False, None, None, 0, -1e9
        self.clock = QTimer(self); self.clock.setInterval(2000); self.clock.timeout.connect(self.tick); self.clock.start()
    def tick(self):
        z = self.neb
        if z.sock is not self.line: self.line, self.sent, self.told = z.sock, {}, ''  # a new line: nothing is there yet
        if self.line is None or z.state in ('on', 'connecting') or not z.facing or self.busy: return
        if self.n % 4 == 0: self.look()
        self.n += 1
        if time.monotonic() - self.asked > 600: self.asked = time.monotonic(); self.mind.wake('home')
        cards, pics = self.cards(); text = json.dumps(dict(cards=cards, facts=self.facts(), news=self.news(cards))); self.sent = {k: v for k, v in self.sent.items() if k in pics}
        new = [(k, mark, im) for k, (mark, im) in pics.items() if self.sent.get(k) != mark]
        if text != self.told or new: self.busy = True; threading.Thread(target=self.send, args=(self.line, text, new), daemon=True).start()
    def send(self, line, text, new):
        try:
            if text != self.told: self.neb.send('N', text.encode()); self.told = text
            for k, mark, im in new:
                if self.neb.sock is not line: return
                b = small(im); i = k.encode(); b and self.neb.send('Q', bytes([len(i)]) + i + b); self.sent[k] = mark
        except RuntimeError: pass  # it went away; the next line starts afresh
        finally: self.busy = False
    def look(self):
        """A small picture of the 3D world, when it is on the screen anyway."""
        v = self.view
        if v is None or not v.isVisible() or not v.window() or not v.window().isExposed(): return
        g = v.grabToImage(QSize(640, 360))
        if g: g.ready.connect(lambda: setattr(self, 'world', (time.time(), g.image())) or setattr(self, 'grab', None)); self.grab = g
    def cards(self):
        """The cards, and for some a picture: {id: (what tells it from the one before, the picture)}."""
        out, pics, hud, bare = [], {}, self.deck.hud_, self.deck.hidden; add = lambda i, name, line, why, page, tint=GOLD: out.append(dict(id=i, name=name, line=line, why=why, page=page, tint=tint, picture=i in pics))
        for n, c in self.eyes.cams.items():
            if c is None: continue
            i, on = 'cam ' + n[:80], c.player.isPlaying()
            if on and c.pic is not None: pics[i] = (c.last, c.pic)
            elif c.still and Path(c.still).exists(): pics[i] = (Path(c.still).stat().st_mtime, c.still)
            elif c.pic is not None: pics[i] = (c.last, c.pic)
            add(i, n, ', '.join(b['text'] for b in c.boxes if not b['parked']) or c.state or ('Live' if on else 'No picture yet' if i not in pics else 'Last picture from ' + when(Path(c.still).stat().st_mtime) if c.still else 'Last picture'), 'Press to open the cameras.', 'cameras', SEEN)
        for r in self.eyes.store.rows(8):
            i = f'event {r["id"]}'
            if r['picture'] and Path(r['picture']).exists(): pics[i] = (Path(r['picture']).stat().st_mtime, r['picture'])
            add(i, r['known'] or r['kind'], f'{r["camera"]}, {when(r["t"])}', 'Plate ' + r['plate'] if r['plate'] and not bare else '', 'cameras', SEEN)
        if not out: add('none', 'No cameras yet', 'Add your Blink cameras in Astrid Deck, under Cameras.', 'What they see then shows here.', 'cameras', SEEN)
        if self.world: pics['world'] = self.world
        w = self.deck.world; n = sum(v for k, v in hud.get('totals', {}).items() if k != 'town')
        if w is not None and not w.empty: add('world', 'World', f'{n:,} things collected', 'Until ' + when(w.t0 + w.end), 'world')
        for f in self.mind.found_[:8]: add('found ' + f['key'], f['title'], '' if bare else f.get('text', ''), '', 'patterns')  # with names hidden, only how many
        return out, pics
    def facts(self):
        h = self.deck.hud_; t = h.get('totals', {}); out = [[f'{t[k]:,}', n[0].lower() + n[1:] if n[:2] not in ('Wi', 'Bl') else n, f'#{c:06x}'] for k, n, c in self.layers if t.get(k) and k in ('wifi', 'device', 'cell')]
        today = time.mktime(time.localtime()[:3] + (0,) * 5 + (-1,)); n = self.eyes.store.do('select count(*) from event where t>=?', today)[0][0]; return out + ([[str(n), 'seen by cameras today', SEEN]] if n else [])
    def news(self, cards):
        """What stands in the corner of the home screen: the newest thing a camera saw today, else a camera, else the world."""
        r = self.eyes.store.rows(1); ids = [c['id'] for c in cards]; return f'event {r[0]["id"]}' if r and time.time() - r[0]['t'] < 86400 else next((i for i in ids if i.startswith('cam ')), 'world' if 'world' in ids else '')


def demo():
    from types import SimpleNamespace as N
    from PyQt6.QtGui import QGuiApplication
    app = QGuiApplication(['live', '-platform', 'offscreen']); im = QImage(320, 240, QImage.Format.Format_RGB32); im.fill(0x336699); out = []; box = [dict(text='Person', parked=False)]
    cam = N(player=N(isPlaying=lambda: True), pic=im, last=1.0, still='', boxes=box, state='Live'); rows = [dict(id=7, t=time.time(), camera='Door', kind='Car', plate='ABC123', known='', picture='')]
    neb = N(sock=1, state='off', facing=True, send=lambda k, d: out.append((k, d))); deck = N(hud_=dict(totals=dict(wifi=1200)), hidden=False, world=N(empty=False, t0=0, end=5)); eyes = N(cams={'Door': cam}, store=N(rows=lambda n: rows[:n], do=lambda *a: [(1,)])); mind = N(found_=[dict(key='a', title='Two places', text='Main Street')], wake=lambda p: None)
    l = Live(neb, deck, mind, eyes, layers=[('wifi', 'Wi-Fi networks', 0x82A9F2)])
    def go():
        out.clear(); l.tick()
        while l.busy: time.sleep(.01)
        return [k for k, _ in out]
    assert go() == ['N', 'Q'] and out[1][1][:9] == b'\x08cam Door' and out[1][1][9:11] == b'\xff\xd8'; d = json.loads(out[0][1]); assert d['news'] == 'event 7' and d['facts'][0][:2] == ['1,200', 'Wi-Fi networks'] and 'ABC123' in out[0][1].decode() and 'Main Street' in out[0][1].decode()
    assert go() == []; cam.last = 2.0; assert go() == ['Q']; deck.hidden = True; assert go() == ['N'] and b'ABC123' not in out[0][1] and b'Main Street' not in out[0][1]
    neb.facing = False; cam.last = 3.0; assert go() == []; neb.facing = True; neb.sock = 2; assert go() == ['N', 'Q']; neb.state = 'on'; cam.last = 4.0; assert go() == []; print('live ok')
if __name__ == '__main__': demo()
