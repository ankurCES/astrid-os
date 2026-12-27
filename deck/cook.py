"""On the CardputerZero the world and the patterns are worked out in a process of their own: the memory that takes goes back when it ends,
the picture stays smooth, and the result waits on the card, so that the next start shows it at once."""
import hashlib, os, pickle, subprocess, sys, threading
from pathlib import Path

import numpy as np

import link

WORLD, MIND, BUSY = link.HOME / 'world.ready', link.HOME / 'mind.ready', threading.Lock()


def now():
    """What there is to work with, and by which rules. The same again means the same result."""
    p = sorted(q for q in link.DATA.rglob('*') if q.is_file() and not q.relative_to(link.DATA).as_posix().startswith(link.APART)) + [Path(__file__).with_name(n) for n in ('intel.py', 'brain.py', 'cook.py', 'flat.py')]; return hashlib.sha256('\n'.join(f'{q} {(s := q.stat()).st_size} {s.st_mtime_ns}' for q in p).encode()).hexdigest()

class Out(pickle.Pickler):  # the patterns point into the world; it is not written twice
    w = None
    def persistent_id(self, o): return 'world' if o is self.w and o is not None else None
class In(pickle.Unpickler):
    w = None
    def persistent_load(self, _): return self.w

def save(path, w, *what):
    t = path.with_suffix('.part')
    with open(t, 'wb') as f:
        for o in what: p = Out(f, 5); p.w = w; p.dump(o)
    os.replace(t, path)
def load(path, n, w=None):
    """The first n things in it, or None for each when it is not there or cannot be read."""
    try:
        with open(path, 'rb') as f:
            out = []
            for _ in range(n): p = In(f); p.w = w; out.append(p.load())
            return out
    except Exception as e: isinstance(e, FileNotFoundError) or print(f'{path.name}: {type(e).__name__} {e}', file=sys.stderr); return [None] * n

def new(path): return path.with_suffix('.new')
def work(what):
    if what == 'mind': import brain; sig, w = load(new(WORLD), 2); return save(new(MIND), w, sig, brain.Brain(w).study())
    import flat, intel; sig = now(); w = intel.World(link.DATA, link.PHOTOS); w.sheets, w.meshes = flat.Sheets(w.meshes), {}; save(new(WORLD), None, sig, w)
def run(what): return subprocess.run([sys.executable, '-c', 'import sys, cook; cook.work(sys.argv[1])', what], cwd=Path(__file__).parent, preexec_fn=lambda: os.nice(5)).returncode == 0
def fresh():
    """Works out what is new, one thing after the other. Nothing new: nothing to do. World and patterns belong together, so they change places with the old ones
    together, at the end; interrupted (a screen was connected), it goes on from there the next time."""
    with BUSY:
        link.FROM and link.from_here(); sig = now(); has = lambda p: load(p, 1)[0] == sig
        if has(WORLD) and has(MIND): return
        for path, what in ((WORLD, 'world'), (MIND, 'mind')): has(new(path)) or run(what)
        for path in (WORLD, MIND): has(new(path)) and os.replace(new(path), path)
def world(old=None):
    """The World as it was last worked out; None if `old` is that one. Only when there is none yet does the window wait for it: this device has no room for
    both, so what is new is worked out while no big screen is connected (astrid-cook.service)."""
    for again in (1, 0):
        sig, = load(WORLD, 1)
        if sig and sig == getattr(old, 'sig', None): return
        w = load(WORLD, 2)[1] if sig else None
        if w: w.sig = sig; w.photos(); return w  # with the pictures taken since
        if again: WORLD.unlink(missing_ok=True); fresh()  # none yet, or a damaged one
def mind(w):
    """The Brain for this world, with everything it has found; None if there is none."""
    sig, b = load(MIND, 2, w); return b if b and sig == w.sig else None

if __name__ == '__main__':
    if sys.argv[1:] == ['new']: fresh()
    else:  # self-check, with made-up data in a folder of its own: DECK_HOME=<new folder> python cook.py
        import demo; assert not list(link.HOME.glob('*')), 'DECK_HOME must be a new, empty folder'; demo.make(link.HOME)
        a = world(); b = mind(a); assert a.things and b.w is a and len(b.rows) >= len(a.things) and b.search('open networks')['n'] and not world(a)
        assert len(a.sheets.go) and a.sheets.go.max() + 1 < len(a.sheets.p) and np.allclose(np.hypot(*a.sheets.side.T), 1, atol=.01) and set(a.sheets.kind) <= set(range(8)) and len(a.sheets.far[0]) < len(a.sheets.near[0])
        assert not list(link.HOME.glob('*.new')); t = WORLD.stat().st_mtime_ns; fresh(); assert WORLD.stat().st_mtime_ns == t and mind(world()).found  # nothing new: nothing is worked out again
        f = next(link.DATA.glob('Drives/*.csv')); os.utime(f, (1, 1)); assert not world(a); work('world'); assert not world(a) and mind(a); fresh(); c = world(a); assert c.sig != a.sig and mind(c).w is c and not mind(a)  # something new
        n = len(c.pictures); f = link.DATA / 'Photos/photos.csv'; f.write_text(f.read_text().rstrip('\n') + '\n%d,photo-9.jpg,photo,rear,,,,4,3,9,\n' % (c.t0 + 60)); assert not world(c) and len(world().pictures) == n + 1  # a new picture, without working anything out
        WORLD.write_bytes(WORLD.read_bytes()[:900]); assert world().sig == now(); print('cook ok')  # a damaged file is made again
