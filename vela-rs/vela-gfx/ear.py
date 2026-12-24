#!/usr/bin/env python3
"""ear.bin: Google's sound model YAMNet (Apache 2.0), repacked for ear.rs. Run: python3 -I ear.py lite-model_yamnet_classification_tflite_1.tflite"""
import struct, sys, zipfile, os
d = open(sys.argv[1], 'rb').read(); u = lambda f, p: struct.unpack_from('<' + f, d, p)[0]
class T:  # one table of the file's flatbuffer
    def __init__(s, p): s.p = p; s.v = p - u('i', p); s.n = u('H', s.v)
    def at(s, i): o = 4 + 2 * i; o = u('H', s.v + o) if o < s.n else 0; return s.p + o if o else None
    def num(s, i, f, no=0): q = s.at(i); return u(f, q) if q else no
    def sub(s, i): q = s.at(i); return T(q + u('I', q)) if q else None
    def raw(s, i, size): q = s.at(i); q = q + u('I', q) if q else None; return d[q + 4:q + 4 + size * u('I', q)] if q else b''
    def all(s, i): q = s.at(i); q += u('I', q); return [T(q + 4 + 4 * k + u('I', q + 4 + 4 * k)) for k in range(u('I', q))]
m = T(u('I', 0)); codes = [max(o.num(0, 'b'), o.num(3, 'i')) for o in m.all(1)]; g = m.all(2)[0]; bufs = m.all(4); ints = lambda b: struct.unpack('<%di' % (len(b) // 4), b)
class Tensor:
    def __init__(s, t): q = t.sub(4); s.shape = ints(t.raw(0, 4)); s.data = bufs[t.num(2, 'I')].raw(0, 1); s.scale = struct.unpack('<%df' % (len(q.raw(2, 4)) // 4), q.raw(2, 4)) if q else (); s.zero = struct.unpack('<%dq' % (len(q.raw(3, 8)) // 8), q.raw(3, 8)) if q else ()
ts = [Tensor(t) for t in g.all(0)]; out = b''; layers = []; bank = None
for o in g.all(3):
    c = codes[o.num(0, 'I')]; i = [ts[k] for k in ints(o.raw(1, 4)) if k >= 0]; r = ts[ints(o.raw(2, 4))[0]]; opt = o.sub(4)
    if c == 18: window = i[1].data
    elif c == 9 and i[1].data and len(i[1].scale) == 0: bank = i[1].data + i[2].data                   # the 64 bands, and what is added before the logarithm
    elif c == 114: first = struct.pack('<fi', r.scale[0], r.zero[0])
    elif c in (3, 4, 9):                                                                              # 1: every channel with every other, 2: each channel by itself
        w, b = i[1], i[2]; n = w.shape[3] if c == 4 else w.shape[0]; ws = w.scale if len(w.scale) == n else w.scale * n; k = w.shape[1] if c != 9 else 1; stride = opt.num(1, 'i', 1) if c != 9 else 1
        assert c == 9 or (opt.num(0, 'b') == 0 and opt.num(3 if c == 3 else 4, 'b') in (1, 3) and r.zero[0] == -128), 'padding or activation this runner does not know'
        layers.append(struct.pack('<6i', 2 if c == 4 else 1, w.shape[-1], n, k, stride, r.zero[0]) + struct.pack('<i', i[0].zero[0]) + struct.pack('<%df' % n, *[i[0].scale[0] * s / r.scale[0] for s in ws]) + b.data + w.data)
        last = struct.pack('<fi', r.scale[0], r.zero[0])
assert len(window) == 1600 and len(bank) == 65792 + 256 and len(layers) == 28, (len(window), len(bank), len(layers))
out = window + bank + first + last + struct.pack('<i', len(layers)) + b''.join(layers); here = os.path.dirname(os.path.abspath(__file__))
open(os.path.join(here, 'ear.bin'), 'wb').write(out); open(os.path.join(here, 'ear.txt'), 'wb').write(zipfile.ZipFile(sys.argv[1]).read('yamnet_label_list.txt')); print(len(out), 'bytes')
