"""The least of D-Bus that a test needs, as there is no library for it everywhere: names, objects with properties and words, and signals. For check-finds.sh"""
import os, re, socket, struct, threading
WIDE = dict(y=1, b=4, n=2, q=2, i=4, u=4, x=8, t=8, d=8, s=4, o=4, a=4) | {'g': 1, 'v': 1, '(': 8, '{': 8}; PLAIN = dict(y='B', b='I', n='h', q='H', i='i', u='I', x='q', t='Q', d='d')

def split(sig):
    """The whole types in a signature."""
    out = []
    while sig:
        n = 0
        while sig[n] == 'a': n += 1
        if sig[n] in '({':
            deep = 0
            for n in range(n, len(sig)):
                deep += (sig[n] in '({') - (sig[n] in ')}')
                if not deep: break
        out.append(sig[:n + 1]); sig = sig[n + 1:]
    return out
def put(b, sig, v):
    b += bytes(-len(b) % WIDE[sig[0]]); k = sig[0]
    if k in PLAIN: b += struct.pack('<' + PLAIN[k], v)
    elif k in 'so': v = v.encode(); b += struct.pack('<I', len(v)) + v + b'\0'
    elif k == 'g': b += bytes([len(v)]) + v.encode() + b'\0'
    elif k == 'v': put(b, 'g', v[0]); put(b, *v)
    elif k == 'a':
        at = len(b); b += bytes(4); b += bytes(-len(b) % WIDE[sig[1]]); start = len(b)
        for x in v.items() if type(v) is dict else v: put(b, sig[1:], x)
        b[at:at + 4] = struct.pack('<I', len(b) - start)
    else: [put(b, s, x) for s, x in zip(split(sig[1:-1]), v)]
def take(b, at, sig):
    at += -at % WIDE[sig[0]]; k = sig[0]
    if k in PLAIN: n = struct.calcsize(PLAIN[k]); return struct.unpack_from('<' + PLAIN[k], b, at)[0], at + n
    if k in 'sog':
        n, at = (b[at], at + 1) if k == 'g' else (struct.unpack_from('<I', b, at)[0], at + 4); return b[at:at + n].decode(), at + n + 1
    if k == 'v': s, at = take(b, at, 'g'); return take(b, at, s)
    if k == 'a':
        n = struct.unpack_from('<I', b, at)[0]; at += 4; at += -at % WIDE[sig[1]]; end, out = at + n, []
        while at < end: v, at = take(b, at, sig[1:]); out.append(v)
        return dict(out) if sig[1] == '{' else out, at
    out = []
    for s in split(sig[1:-1]): v, at = take(b, at, s); out.append(v)
    return tuple(out), at

class Bus:
    """things: {path: {interface: {property: (type, value)}}}. on(path, member, args) answers a word with (types, values), or None."""
    def __init__(f, address, name, things, on):
        f.things, f.on, f.n, f.lock = things, on, 0, threading.Lock(); f.s = socket.socket(socket.AF_UNIX); p = re.search(r'(path|abstract)=([^,;]+)', address); f.s.connect(p[2] if p[1] == 'path' else '\0' + p[2])
        f.s.sendall(b'\0AUTH EXTERNAL ' + str(os.getuid()).encode().hex().encode() + b'\r\n'); f.s.recv(200); f.s.sendall(b'BEGIN\r\n')
        threading.Thread(target=f.hear, daemon=True).start(); f.call('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus', 'Hello'); f.call('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus', 'RequestName', 'su', name, 4)
    def send(f, kind, heads, sig='', *body):
        b = bytearray(); [put(b, s, v) for s, v in zip(split(sig), body)]
        if sig: heads = heads | {8: ('g', sig)}
        with f.lock: f.n += 1; h = bytearray(b'l' + bytes([kind, 0, 1]) + struct.pack('<II', len(b), f.n)); put(h, 'a(yv)', list(heads.items())); h += bytes(-len(h) % 8); f.s.sendall(h + b)
    def call(f, to, path, face, word, sig='', *body): f.send(1, {1: ('o', path), 2: ('s', face), 3: ('s', word), 6: ('s', to)}, sig, *body)
    def signal(f, path, face, word, sig='', *body): f.send(4, {1: ('o', path), 2: ('s', face), 3: ('s', word)}, sig, *body)
    def set(f, path, face, **to): f.things[path][face].update(to); f.signal(path, 'org.freedesktop.DBus.Properties', 'PropertiesChanged', 'sa{sv}as', face, to, [])
    def hear(f):
        r = f.s.makefile('rb')
        while head := r.read(16):
            size, serial, n = struct.unpack('<III', head[4:16]); rest = r.read(n + -n % 8); body = r.read(size); h = dict(take(head + rest, 12, 'a(yv)')[0])
            if head[1] != 1: continue
            at, args = 0, []
            for s in split(h.get(8, '')): v, at = take(body, at, s); args.append(v)
            path, word = h[1], h[3]; faces = f.things.get(path)
            if h.get(2) == 'org.freedesktop.DBus.Properties' and faces is not None: a = ('a{sv}', [faces.get(args[0], {})]) if word == 'GetAll' else ('v', [faces[args[0]][args[1]]]) if word == 'Get' and args[1] in faces.get(args[0], {}) else None
            elif word == 'Introspect': a = ('s', ['<node>' + ''.join(f'<interface name="{i}"/>' for i in faces or ()) + '</node>'])
            else: a = f.on(path, word, args) if faces is not None else None
            to = {5: ('u', serial), 6: ('s', h[7])}
            if a: f.send(2, to, a[0], *a[1])
            else: f.send(3, to | {4: ('s', 'org.freedesktop.DBus.Error.UnknownMethod')})
