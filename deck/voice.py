"""Speaking instead of typing: the microphone of a Bluetooth headset (the uConsole has none of its own), and Whisper on this device. No sound leaves it.
Hold Y and speak, or press Fn+Alt+Space, speak, and stop: a short silence ends it."""
import array, io, json, os, shutil, subprocess, threading, time, urllib.request, uuid, wave
from pathlib import Path

HERE = Path(os.environ.get('VOICE', '/opt/astrid/voice')); RATE, PORT, REACH = 16000, 8178, 10  # REACH: seconds that Whisper is let hear at once; less of a window makes it four times faster on this processor
MODELS = dict(fast='ggml-tiny.en-q5_1.bin', careful='ggml-base.en-q5_1.bin'); able = lambda: (HERE / 'whisper-server').exists()
def loud(b): a = array.array('h', b[:len(b) // 2 * 2]); return (sum(x * x for x in a[::4]) / max(len(a[::4]), 1)) ** .5
def mic():
    """The microphone that would be heard, by its name; '' without one."""
    try: d = json.loads(subprocess.run(['pw-dump'], capture_output=True, text=True, timeout=5).stdout or '[]')
    except (OSError, ValueError, subprocess.TimeoutExpired): return ''
    l = [p for o in d if (p := (o.get('info') or {}).get('props') or {}).get('media.class') in ('Audio/Source', 'Audio/Source/Virtual') and 'monitor' not in p.get('node.name', '')]; return max(l, key=lambda p: 'bluez' in p.get('node.name', '')).get('node.description', 'Microphone') if l else ''
def pieces(pcm):
    """Speech in parts that fit Whisper's window, cut where it is quietest."""
    out, w = [], RATE * 2 // 5
    while len(pcm) > REACH * RATE * 2: cut = min(range(6 * RATE * 2, int((REACH - .3) * RATE * 2), w), key=lambda i: loud(pcm[i:i + w])) + w // 2; cut -= cut % 2; out.append(pcm[:cut]); pcm = pcm[cut:]
    return out + [pcm]
def wav(pcm):
    f = io.BytesIO(); w = wave.open(f, 'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(pcm); w.close(); return f.getvalue()


class Voice:
    """Listens once, and gives the words to `then`. `tell` hears how it stands: (state, level from 0 to 1)."""
    def __init__(self, tell, then): self.tell, self.then, self.on, self.enough, self.server, self.kind, self.lock = tell, then, False, threading.Event(), None, '', threading.Lock()
    def start(self, kind='careful', hold=False):
        if self.on: return
        self.on = True; self.enough.clear(); threading.Thread(target=self.go, args=(kind, hold), daemon=True).start()
    def stop(self): self.enough.set()
    def wake(self, kind):
        """Whisper, ready to be asked. It stays: reading the model in again takes longer than the words."""
        with self.lock:
            if self.server and self.server.poll() is None and self.kind == kind: return
            self.end(); self.kind = kind; self.server = subprocess.Popen([str(HERE / 'whisper-server'), '-m', str(HERE / MODELS[kind]), '-t', '4', '-ac', str(REACH * 50 + 12), '-bs', '1', '-bo', '1', '-nf', '-nt', '-sns', '--host', '127.0.0.1', '--port', str(PORT), '--inference-path', '/v1/audio/transcriptions'], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    def end(self): self.server and self.server.poll() is None and self.server.terminate(); self.server = None
    def go(self, kind, hold):
        try:
            if not mic(): raise RuntimeError('No microphone. Connect a Bluetooth headset under System, Voice')
            threading.Thread(target=self.wake, args=(kind,), daemon=True).start(); pcm = self.hear(hold)
            if not pcm: return self.tell('', 0) or self.then('', '')
            self.tell('think', 0); self.then(self.words(pcm), '')
        except Exception as e: self.then('', str(e)[:160] or type(e).__name__)
        finally: self.on = False; self.tell('', 0)
    def hear(self, hold):
        """What is said until it is quiet for a moment, or the button is let go."""
        p = subprocess.Popen(['arecord', '-q', '-t', 'raw', '-f', 'S16_LE', '-r', str(RATE), '-c', '1'], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL); out, n, quiet, spoke, floor = b'', RATE * 2 // 10, 0, 0, 1e9; t = time.time()
        try:
            while not (self.enough.is_set() and time.time() - t > .5) and time.time() - t < 60:
                b = p.stdout.read(n)
                if len(b) < n: raise RuntimeError('The microphone stopped')
                v = loud(b); floor = min(floor * 1.02, max(v, 30)); talk = v > max(floor * 2.8, 220); spoke += talk; quiet = 0 if talk else quiet + 1; out += b; self.tell('listen', min(1, v / 6000))
                if not hold and (spoke >= 3 and quiet >= 13 or not spoke and quiet >= 70): break  # 1.3 s of silence after words, 7 s without any
        finally: p.terminate(); p.wait()
        return out if spoke >= 2 else b''
    def words(self, pcm): return ' '.join(filter(None, (self.ask(wav(q)) for q in pieces(pcm))))
    def ask(self, sound):
        """One question to Whisper, on this device and nowhere else."""
        b = uuid.uuid4().hex; body = b''.join(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in dict(response_format='json', temperature='0').items()) + f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="a.wav"\r\nContent-Type: audio/wav\r\n\r\n'.encode() + sound + f'\r\n--{b}--\r\n'.encode(); no = urllib.request.build_opener(urllib.request.ProxyHandler({})); end = time.time() + 25
        while True:
            try: t = json.loads(no.open(urllib.request.Request(f'http://127.0.0.1:{PORT}/v1/audio/transcriptions', body, {'Content-Type': f'multipart/form-data; boundary={b}'}), timeout=40).read())['text']; return ' '.join(w for w in t.split() if not w.startswith(('[', '(')) and not w.endswith((']', ')')))
            except urllib.error.URLError:
                if time.time() > end: raise RuntimeError('Whisper did not start') from None
                time.sleep(.3)


def demo():
    import math
    tone = lambda s, a: array.array('h', (int(a * math.sin(i / 9)) for i in range(int(s * RATE)))).tobytes(); p = tone(7, 9000) + tone(.8, 20) + tone(8, 9000); l = pieces(p); assert len(l) == 2 and b''.join(l) == p and abs(len(l[0]) / RATE / 2 - 7.4) < .5, [len(q) / RATE / 2 for q in l]; assert pieces(b'ab') == [b'ab'] and wave.open(io.BytesIO(wav(p))).getnframes() == len(p) // 2; print('voice ok')


if __name__ == '__main__':
    import sys
    if sys.argv[1:]: v = Voice(print, print); v.wake('careful'); t = time.time(); print(v.words(wave.open(sys.argv[1]).readframes(1 << 24)), round(time.time() - t, 1), 's'); v.end()
    else: demo()
