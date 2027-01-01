"""A Cardputer or a Zero on the cable: astrid-world-cable@ttyACM0.service, started by udev when a serial number begins with ASTRID.
Who is new is asked for its name and nothing else, until the person has said that it is theirs. What is copied goes through the cut in memory. The words that are ever said to a device are astrid?, clock, list and get:
never `got`, after which it may delete what the deck has, as this laptop does not keep the whole of it."""
import json, os, re, select, sys, termios, time, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cut

WAIT, MOST, ALL = 3600, 64 << 20, 20000        # seconds for a yes; bytes in a file; files on a device

class Wire:
    """Its serial line, as deck/gear.py speaks it."""
    def __init__(s, port):
        s.fd, s.left = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK), b''
        a = termios.tcgetattr(s.fd); a[0] = a[1] = a[3] = 0; a[2] |= termios.CLOCAL | termios.CREAD; termios.tcsetattr(s.fd, termios.TCSANOW, a); termios.tcflush(s.fd, termios.TCIOFLUSH)
    def more(s, end):
        if not select.select([s.fd], [], [], max(end - time.monotonic(), 0))[0]: raise TimeoutError
        b = os.read(s.fd, 65536)
        if not b: raise OSError('gone')
        s.left += b
    def line(s, wait=4):
        end = time.monotonic() + wait
        while b'\n' not in s.left:
            if len(s.left) > 20000: raise OSError('not one of ours')
            s.more(end)
        l, s.left = s.left.split(b'\n', 1); return l.decode('utf-8', 'replace').strip()
    def take(s, n, wait=20):
        end = time.monotonic() + wait
        while len(s.left) < n: s.more(end)
        b, s.left = s.left[:n], s.left[n:]; return b
    def ask(s, words): s.left = b''; os.write(s.fd, words.encode() + b'\n'); return s.line()
    def files(s):
        l, out = s.ask('list'), {}
        while l != 'end' and len(out) < ALL:
            m = re.fullmatch(r'file (\d{1,12}) (.+)', l)
            if m and cut.WANTED.fullmatch(m[2]) and int(m[1]) <= MOST: out[m[2]] = int(m[1])
            l = s.line()
        return out
    def get(s, name, at):
        """What stands in it from `at` on, in pieces of 64 KB, up to the end of the last whole line."""
        out = bytearray()
        while len(out) <= MOST and (m := re.fullmatch(r'data (\d{1,6})', s.ask(f'get {at + len(out)} {name}'))) and int(m[1]):
            b = s.take(int(m[1]))
            if s.line() != f'sum {zlib.crc32(b):08x}': raise OSError('damaged on the way')
            out += b
        return bytes(out[:out.rfind(b'\n') + 1])

def main(port):
    w = Wire(port); time.sleep(.3)
    try: q = json.loads(w.ask('astrid?'))
    except ValueError: return
    if type(q) is not dict or q.get('astrid') != 1 or not re.fullmatch(r'[\w-]{1,12}', str(q.get('id', '')), re.ASCII): return        # calls itself Astrid and does not speak like it
    kind = str(q.get('kind')); kind = kind if re.fullmatch('[a-z][a-z-]{0,20}', kind) else 'device'; id = f'cable.{kind}-{q["id"]}'; d = 'zero' if kind == 'cardputer-zero' else id[6:]; end = time.monotonic() + WAIT        # Zero by cable and Zero by the repository are one
    yes = cut.yours(id, d, q.get('name', ''), 0)        # asked for each number once, and again whenever it is plugged in without an answer
    while yes is None and time.monotonic() < end:
        if select.select([w.fd], [], [], 1)[0] and not os.read(w.fd, 65536): return
        yes = cut.read('yours', {}).get(id, {}).get('yes')
    if not yes: return
    w.ask(f'clock {int(time.time())} {time.localtime().tm_gmtoff}'); new = []
    for n, size in sorted(w.files().items(), reverse=True):
        at = cut.read('taken', {}).get('cable', {}).get(d, {}).get(cut.plain(n), 0); at = at if at <= size else 0
        if at == size: continue
        b = w.get(n, at); new += [m['t'] for m in cut.keep(d, n, b, more=at > 0)]
        with cut.changing('taken', {}) as t: t.setdefault('cable', {}).setdefault(d, {})[cut.plain(n)] = at + len(b)
    if new: cut.tell(machine=d, since=min(new), until=max(new))
if __name__ == '__main__':
    cut.begin()
    try: main(sys.argv[1])
    except (OSError, termios.error) as e: print(f'The device does not answer any more: {type(e).__name__}')
