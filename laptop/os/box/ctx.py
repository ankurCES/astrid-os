"""The one connection to the window engine that a box gets, made with security-context-v1: the engine gives it only what a shut-in program may have, and knows its name.
What is asked of the engine here is three requests long, so the words of Wayland are written by hand."""
import os, socket, struct, tempfile

def text(s): b = s.encode() + b'\0'; return struct.pack('<I', len(b)) + b + b'\0' * (-len(b) % 4)
class Engine:
    """A client of the engine, as far as it is needed. offers: what there is, by its name."""
    def __init__(e, s): e.s, e.id, e.b, e.offers = s, 1, b'', {}; e.reg = e.new(); e.ask(1, 1, struct.pack('<I', e.reg)); e.sync()
    def new(e): e.id += 1; return e.id
    def ask(e, obj, op, args=b'', fds=()): socket.send_fds(e.s, [struct.pack('<II', obj, 8 + len(args) << 16 | op) + args], fds)
    def bind(e, name, version): i = e.new(); e.ask(e.reg, 0, struct.pack('<I', e.offers[name]) + text(name) + struct.pack('<II', version, i)); return i
    def sync(e):
        """Until everything that was asked is done."""
        cb = e.new(); e.ask(1, 0, struct.pack('<I', cb))
        while True:
            while len(e.b) >= 8:
                obj, x = struct.unpack_from('<II', e.b); n = x >> 16
                if len(e.b) < n: break
                m, e.b = e.b[8:n], e.b[n:]
                if (obj, x & 0xffff) == (1, 0): raise OSError(f'the engine refuses: {m[12:]}')
                if (obj, x & 0xffff) == (e.reg, 0): name, l = struct.unpack_from('<II', m); e.offers[m[8:7 + l].decode()] = name
                if obj == cb: return
            d = e.s.recv(65536)
            if not d: raise OSError('the engine closed the connection')
            e.b += d

def main(): s = socket.socket(socket.AF_UNIX); s.connect(os.path.join(os.environ['XDG_RUNTIME_DIR'], os.environ['WAYLAND_DISPLAY'])); return s
def door():
    """(the connection, a handle that the box has to keep). The way to it is gone as soon as it is made, so no other can follow."""
    e = Engine(main()); l, c = socket.socket(socket.AF_UNIX), socket.socket(socket.AF_UNIX); r, w = os.pipe()
    with tempfile.TemporaryDirectory(dir=os.environ['XDG_RUNTIME_DIR'], prefix='box-') as d:
        l.bind(d + '/w'); l.listen(1); m, x = e.bind('wp_security_context_manager_v1', 1), e.new()
        e.ask(m, 1, struct.pack('<I', x), (l.fileno(), r)); e.ask(x, 1, text('os.astrid.box')); e.ask(x, 2, text('astrid-piece')); e.ask(x, 3, text(str(os.getpid()))); e.ask(x, 4); e.sync()
        c.connect(d + '/w')
    return c.detach(), w
