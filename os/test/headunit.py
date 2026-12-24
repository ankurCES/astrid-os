"""A car's head unit, played by this computer, to test vela-car without a car. It opens the link the way a car does, takes the picture apart again, and presses the screen.
usage: python3 os/test/headunit.py <port> [--size 800x480|1280x720] [--seconds 8] [--save folder] [--refuse] [--touch x,y,x,y]
       python3 os/test/headunit.py usb ...    the phone on this computer's USB port, with the accessory handshake; needs libusb
Needs ffmpeg. Prints what it saw and ends with 1 if something was not as a car expects it."""
import argparse, ctypes, ctypes.util, os, socket, ssl, struct, subprocess, sys, tempfile, threading, time
from pathlib import Path

def varint(v): v &= (1 << 64) - 1; return bytes([v]) if v < 128 else bytes([v & 127 | 128]) + varint(v >> 7)
def f(n, v): return varint(n << 3) + varint(v) if isinstance(v, int) else varint(n << 3 | 2) + varint(len(v)) + (v if isinstance(v, bytes) else v.encode())
def fields(b):
    i, o = 0, []
    def num():
        nonlocal i; v = s = 0
        while True:
            c = b[i]; i += 1; v |= (c & 127) << s; s += 7
            if c < 128: return v
    while i < len(b):
        k = num()
        if k & 7 == 0: o.append((k >> 3, num()))
        elif k & 7 == 2: n = num(); o.append((k >> 3, b[i:i + n])); i += n
        else: raise ValueError('a field no car knows')
    return o

class Tcp:
    def __init__(self, port): self.s = socket.create_connection(('127.0.0.1', port), 5); self.s.settimeout(5)
    def read(self): return self.s.recv(65536)
    def write(self, b): self.s.sendall(b)
    def close(self): self.s.close()
class Usb:
    """What a car does with a phone on its cable: asks whether it can be an accessory, says it is Android Auto, asks for the change, and finds the phone again as 18d1:2d00."""
    def __init__(self):
        self.u = u = ctypes.CDLL(ctypes.util.find_library('usb-1.0') or '/opt/homebrew/opt/libusb/lib/libusb-1.0.dylib'); P = ctypes.c_void_p; u.libusb_open_device_with_vid_pid.restype = P; u.libusb_open_device_with_vid_pid.argtypes = [P, ctypes.c_uint16, ctypes.c_uint16]; u.libusb_control_transfer.argtypes = [P, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint16, ctypes.c_uint16, P, ctypes.c_uint16, ctypes.c_uint]; u.libusb_bulk_transfer.argtypes = [P, ctypes.c_uint8, P, ctypes.c_int, ctypes.POINTER(ctypes.c_int), ctypes.c_uint]; u.libusb_claim_interface.argtypes = [P, ctypes.c_int]; u.libusb_release_interface.argtypes = [P, ctypes.c_int]; u.libusb_close.argtypes = [P]; u.libusb_set_configuration.argtypes = [P, ctypes.c_int]; assert u.libusb_init(None) == 0
        self.h = u.libusb_open_device_with_vid_pid(None, 0x18d1, 0x4ee3); assert self.h, 'no phone on USB'
        b = ctypes.create_string_buffer(2); n = u.libusb_control_transfer(self.h, 0xC0, 51, 0, 0, b, 2, 1000); assert n == 2, f'the phone does not answer as an accessory ({n})'; print(f'the phone answers as an accessory, version {b.raw[0]}')
        for i, s in enumerate(['Android', 'Android Auto', 'Android Auto', '2.0.1', 'https://example.org', 'TEST']): s = s.encode() + b'\0'; assert u.libusb_control_transfer(self.h, 0x40, 52, 0, i, ctypes.create_string_buffer(s, len(s)), len(s), 1000) == len(s)
        t = time.time(); u.libusb_control_transfer(self.h, 0x40, 53, 0, 0, None, 0, 1000); u.libusb_close(self.h); self.h = None
        while not self.h and time.time() - t < 12: time.sleep(.2); self.h = u.libusb_open_device_with_vid_pid(None, 0x18d1, 0x2d00)
        assert self.h, 'the phone did not come back as an accessory'; print(f'it came back as an accessory after {time.time() - t:.1f} s'); r = u.libusb_claim_interface(self.h, 0); assert r == 0, f'interface {r}'
    def read(self):
        b = ctypes.create_string_buffer(16384); n = ctypes.c_int()
        for _ in range(20):
            r = self.u.libusb_bulk_transfer(self.h, 0x81, b, 16384, ctypes.byref(n), 250)
            if n.value: return b.raw[:n.value]
            if r not in (0, -7): return b''
        raise TimeoutError('the phone is silent')
    def write(self, b): n = ctypes.c_int(); r = self.u.libusb_bulk_transfer(self.h, 0x01, ctypes.create_string_buffer(b, len(b)), len(b), ctypes.byref(n), 2000); assert r == 0 and n.value == len(b), f'write {r}'
    def close(self): self.u.libusb_release_interface(self.h, 0); self.u.libusb_close(self.h)

class HeadUnit:
    VIDEO, TOUCH, SENSOR = 3, 1, 2
    def __init__(self, wire, size, refuse):
        self.w, self.size, self.refuse = wire, size, refuse; self.buf, self.part, self.lock = b'', {}, threading.Lock(); self.up = False; self.film, self.at, self.how, self.bytes = [], [], b'', 0; self.focus = self.bound = False; self.sensors = []
        c = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT); c.check_hostname = False; c.verify_mode = ssl.CERT_NONE; c.minimum_version = c.maximum_version = ssl.TLSVersion.TLSv1_2; self.i, self.o = ssl.MemoryBIO(), ssl.MemoryBIO(); self.tls = c.wrap_bio(self.i, self.o)
    def send(self, ch, mid, body=b'', control=False):
        with self.lock:
            m = struct.pack('>H', mid) + body
            if self.up: self.tls.write(m); m = self.o.read()
            self.w.write(struct.pack('>BBH', ch, 3 | control << 2 | self.up << 3, len(m)) + m)
    def message(self):
        """The next whole message. Several channels may take turns, each in pieces."""
        while True:
            while len(self.buf) < 4 or len(self.buf) < (n := struct.unpack('>H', self.buf[2:4])[0]) + (8 if self.buf[1] & 3 == 1 else 4):
                b = self.w.read()
                if not b: raise EOFError
                self.buf += b
            ch, fl = self.buf[:2]; h = 8 if fl & 3 == 1 else 4; p = self.buf[h:h + n]; self.buf = self.buf[h + n:]; assert n <= 16384, 'a frame larger than a USB transfer'
            if fl & 8:
                with self.lock:
                    self.i.write(p); p = b''
                    while self.i.pending or not p:
                        try: p += self.tls.read(65536)
                        except ssl.SSLWantReadError: break
            else: assert not self.up, 'something unsealed after the seal was on'
            self.part[ch] = (b'' if fl & 1 else self.part.get(ch, b'')) + p
            if fl & 2: m = self.part.pop(ch); return ch, bool(fl & 4), struct.unpack('>H', m[:2])[0], m[2:]
    def meet(self):
        self.send(0, 1, struct.pack('>HH', 1, 6)); ch, _, mid, b = self.message(); assert (ch, mid) == (0, 2) and b[-2:] == b'\0\0', 'version'; t = time.time()
        while True:
            try: self.tls.do_handshake(); done = True
            except ssl.SSLWantReadError: done = False
            if o := self.o.read(): self.send(0, 3, o)
            if done: break
            ch, _, mid, b = self.message(); assert (ch, mid) == (0, 3); self.i.write(b)
        print(f'encrypted: {self.tls.version()}, {self.tls.cipher()[0]}, in {time.time() - t:.2f} s'); self.send(0, 4, f(1, -3 if self.refuse else 0)); self.up = True
        if self.refuse: return False
        ch, _, mid, b = self.message(); assert (ch, mid) == (0, 5), mid; print('the phone calls itself', dict(fields(b))[5].decode()); w, h = self.size; r = {(800, 480): 1, (1280, 720): 2, (1920, 1080): 3}[self.size]
        video = f(1, 3) + b''.join(f(4, f(1, k) + f(2, 1) + f(3, 0) + f(4, 0) + f(5, 160)) for k in ({r, 2} if r > 1 else {1, 2})); self.order = list({r, 2} if r > 1 else {1, 2})
        self.send(0, 6, f(1, f(1, 5) + f(3, f(1, 1) + f(2, 3))) + f(1, f(1, self.VIDEO) + f(3, video)) + f(1, f(1, self.TOUCH) + f(4, f(2, f(1, w) + f(2, h)))) + f(1, f(1, self.SENSOR) + f(2, f(1, f(1, 13)) + f(1, f(1, 10)))) + f(2, 'Test') + f(3, 'Bench Car') + f(4, '2026') + f(13, 0) + f(14, 'Bench Car')); return True
    def run(self, seconds, touches):
        end = time.time() + seconds; plan = [(time.time() + 1.5 + k * 1.2, x, y) for k, (x, y) in enumerate(touches)]; self.send(0, 0xb, f(1, 12345)); pong = False; self.starts = 0
        while time.time() < end:
            if plan and self.film and time.time() > plan[0][0]: _, x, y = plan.pop(0); [self.send(self.TOUCH, 0x8001, f(1, time.time_ns()) + f(3, f(1, f(1, x) + f(2, y) + f(3, 0)) + f(2, 0) + f(3, a))) for a in (0, 1)]; print(f'pressed {x},{y} at picture {len(self.film)}')
            ch, ctl, mid, b = self.message(); d = dict(fields(b)) if not (ch == self.VIDEO and mid < 2) else {}
            if ch == 0 and mid == 0xc: pong = d[1] == 12345
            elif ctl and mid == 7: assert d[2] == ch; self.send(ch, 8, f(1, 0), True)
            elif ch == self.VIDEO and mid == 0x8000: assert d[1] == 3; self.send(ch, 0x8003, f(1, 2) + f(2, 4) + b''.join(f(3, i) for i in range(len(self.order)))); self.send(ch, 0x8008, f(1, 1) + f(2, 0))
            elif ch == self.VIDEO and mid == 0x8001: self.session = d[1]; self.starts += 1; self.got = {1: (800, 480), 2: (1280, 720), 3: (1920, 1080)}[self.order[d.get(2, 0)]]; print('the picture starts,', '%dx%d' % self.got)
            elif ch == self.VIDEO and mid == 1: self.how = b
            elif ch == self.VIDEO and mid == 0: assert self.how, 'a picture before how to read it'; self.film.append(b[8:]); self.at.append(time.time()); self.bytes += len(b); self.send(ch, 0x8004, f(1, self.session) + f(2, 1))
            elif ch == self.TOUCH and mid == 0x8002: self.bound = True; self.send(ch, 0x8003, f(1, 0))
            elif ch == self.SENSOR and mid == 0x8001: self.sensors.append(d[1]); self.send(ch, 0x8002, f(1, 0)); self.send(ch, 0x8003, f(13, f(1, 0)) if d[1] == 13 else f(10, f(1, 0)))
        assert pong, 'no answer to a ping'; assert self.bound and sorted(self.sensors) == [10, 13]; assert self.film, 'no picture came'
    def end(self):
        self.send(0, 0xf, f(1, 1)); t = time.time()
        while time.time() - t < 3:
            ch, _, mid, _ = self.message()
            if (ch, mid) == (0, 0x10): print('it said goodbye'); return
        raise AssertionError('no goodbye')

if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('port'); a.add_argument('--size', default='800x480'); a.add_argument('--seconds', type=float, default=8); a.add_argument('--save'); a.add_argument('--refuse', action='store_true'); a.add_argument('--touch', default=''); a = a.parse_args(); t = list(map(int, a.touch.split(','))) if a.touch else []
    w = Usb() if a.port == 'usb' else Tcp(int(a.port)); h = HeadUnit(w, tuple(map(int, a.size.split('x'))), a.refuse)
    if not h.meet(): print('refused, as asked'); time.sleep(.5); w.close(); sys.exit()
    h.run(a.seconds, list(zip(t[::2], t[1::2]))); h.end(); w.close()
    gap = sorted(b - a for a, b in zip(h.at, h.at[1:])); print(f'{len(h.film)} pictures, {(len(h.at) - 1) / max(h.at[-1] - h.at[0], .001):.1f} a second, longest wait {gap[-1] * 1000:.0f} ms, {h.bytes * 8 / max(h.at[-1] - h.at[0], .001) / 1e6:.2f} Mbit/s')
    d = Path(a.save or tempfile.mkdtemp()); d.mkdir(parents=True, exist_ok=True); (d / 'film.h264').write_bytes(h.how + b''.join(h.film)); r = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'h264', '-i', d / 'film.h264', '-f', 'null', '-stats', '-'], capture_output=True, text=True); assert 'error' not in r.stderr.lower(), r.stderr
    if a.save: [subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'h264', '-i', d / 'film.h264', '-vf', f'select=eq(n\\,{int(len(h.film) * k)})', '-frames:v', '1', d / f'{i}.png']) for i, k in enumerate((.15, .4, .65, .97))]
    print('every picture could be read')
