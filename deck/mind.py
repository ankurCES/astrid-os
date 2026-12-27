"""What the Search and Patterns screens show. The work happens in brain.py, away from the window's own thread."""
import threading

from PyQt6.QtCore import QObject, pyqtProperty, pyqtSignal, pyqtSlot

import ask, brain

tint = lambda c: f'#{c:06x}'
def dressed(v):
    """The same data with colours the window understands."""
    if isinstance(v, dict): return {k: tint(x) if k == 'tint' and isinstance(x, int) else dressed(x) for k, x in v.items()}
    return [dressed(x) for x in v] if isinstance(v, (list, tuple)) else v


class Mind(QObject):
    changed, picked, made, studied, told = pyqtSignal(), pyqtSignal(), pyqtSignal(object), pyqtSignal(object), pyqtSignal(object)

    def __init__(self, deck):
        super().__init__(); self.deck, self.brain, self.world = deck, None, None; self.busy, self.query, self.only, self.result_, self.found_, self.map_, self.pick_ = False, '', '', {}, [], {}, {}; self.page = 'world'; self.events = lambda: ()
        self.asker, self.talk_ = ask.Ask(), {}; self.told.connect(self.hear); self.made.connect(self.take); self.studied.connect(self.learnt); deck.changed.connect(lambda: self.wake(self.page))

    @pyqtSlot(str)
    def wake(self, page):
        """Reads everything in when a screen that needs it is first opened, and again when new data came."""
        if page != 'home': self.page = page  # home: the projector's home screen shows what was found, too
        w = self.deck.world
        if page not in ('search', 'patterns', 'explore', 'home') or w is None or self.busy or self.world is w: return
        self.busy = True; self.changed.emit(); ev = [] if w.guest else list(self.events())
        def work():
            if getattr(w, 'sig', None): import cook; b = cook.mind(w) or brain.Brain(w); self.made.emit(b); return self.studied.emit(b)  # the CardputerZero: worked out before
            b = brain.Brain(w, ev); self.made.emit(b); self.studied.emit(b.study())
        threading.Thread(target=work, daemon=True).start()
    def stale(self): self.world = None  # the cameras saw something new: read it in when Search or Patterns is opened next
    def take(self, b): self.brain, self.world = b, b.w; self.look(self.query)
    def learnt(self, b): self.found_, m = dressed(b.found), b.map; self.map_ = dict(m, tint=[tint(c) for c in m['tint']], groups=dressed(m['groups'])) if m else {}; self.busy = False; self.changed.emit(); self.wake(self.page)

    @pyqtSlot(str)
    def look(self, q):
        self.query = q
        if self.brain: self.show(self.brain.search(q, self.deck.here_[::2]))
    def show(self, r):
        if self.only and self.only not in [k['key'] for k in r['kinds']]: self.only = ''
        self.all_ = r; self.result_ = dressed(dict(r, rows=[x for x in r['rows'] if not self.only or x['kind'] == self.only])); self.pick_ = self.result_['rows'][0] if self.result_['rows'] else {}; self.changed.emit(); self.picked.emit()
    @pyqtSlot(str)
    def sift(self, kind): self.only = '' if self.only == kind else kind; self.show(self.all_)
    @pyqtSlot(int)
    def pick(self, j):
        if self.brain and j >= 0: self.pick_ = dressed(self.brain.row(j)); self.picked.emit()
    @pyqtSlot(int)
    def like(self, j):
        if self.brain and j >= 0: self.query = ''; self.only = ''; self.show(self.brain.like(j))
    @pyqtSlot(int)
    def world_(self, j):
        r = self.brain.rows[j]; self.deck.visit(r['i']) if r['i'] >= 0 else self.deck.spot(r['x'], r['z'], r['t'])

    # --- the same question, answered in sentences by MiniMax; only when asked to
    @pyqtSlot(str)
    def question(self, q):
        if not q.strip() or not self.brain or self.talk_.get('busy'): return
        self.hear(dict(open=True, busy=self.asker.able, question=q, answer='', sent=[], trouble='')); b, here = self.brain, self.deck.here_[::2]
        if self.asker.able: threading.Thread(target=lambda: self.told.emit(self.asker.answer(q, b, here)), daemon=True).start()
    @pyqtSlot(str)
    def key(self, k): self.asker.keep(k); self.hear(dict(self.talk_)); k.strip() and self.question(self.talk_.get('question', ''))
    @pyqtSlot()
    def hush(self): self.hear({})
    def hear(self, v): self.talk_ = v; self.talked.emit()
    talked = pyqtSignal(); talk = pyqtProperty('QVariantMap', lambda s: dict(s.talk_, able=s.asker.able), notify=talked)

    result = pyqtProperty('QVariantMap', lambda s: s.result_, notify=changed)
    asked = pyqtProperty(str, lambda s: s.query, notify=changed)
    kind = pyqtProperty(str, lambda s: s.only, notify=changed)
    found = pyqtProperty('QVariantList', lambda s: s.found_, notify=changed)
    map = pyqtProperty('QVariantMap', lambda s: s.map_, notify=changed)
    chosen = pyqtProperty('QVariantMap', lambda s: s.pick_, notify=picked)
    working = pyqtProperty(bool, lambda s: s.busy, notify=changed)
    ready = pyqtProperty(bool, lambda s: s.brain is not None, notify=changed)
