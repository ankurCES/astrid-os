"""One hold of the key, for check-ears and for measuring: starts ears with the stand-ins, lets go of the key, gives back what came and when"""
import json, os, re, subprocess, sys, tempfile, threading, time, wave
HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.path.expanduser('~/.cache/speech/work'); SOUNDS = WORK + '/sounds/'
MODEL = os.path.expanduser('~/.cache/speech/model/ggml-base.en-q5_1.bin'); NAMES = 'Astrid, Firefox, Blender, Files, Text Editor, mpv, Htop, Inkscape, Krita, GIMP, LibreOffice, Wi-Fi, Bluetooth'
WANT = json.load(open(SOUNDS + 'words.json')) if os.path.exists(SOUNDS) else {}
def seconds(name):
    with wave.open(SOUNDS + name + '.wav') as w: return w.getnframes() / 16000

for f in 'pw-record', 'wpctl': assert os.access(f'{HERE}/stand-in/{f}', os.X_OK), 'without the stand-ins the real microphone would be opened'
def around(sound, log): return os.environ | {'PATH': HERE + '/stand-in:' + os.environ['PATH'], 'PIPEWIRE_REMOTE': 'nobody', 'EARS_SOUND': SOUNDS + sound + '.wav', 'EARS_LOG': log}      # nobody: the real recorder would find no microphone either

class Hold:
    def __init__(self, sound='still', names=NAMES, model=MODEL, ears=HERE + '/../bin/ears', **env):
        self.log = tempfile.mktemp(prefix='ears-', dir=os.environ['XDG_RUNTIME_DIR']); self.lines = []; self.length = seconds(sound); self.began = time.time()
        self.p = subprocess.Popen([ears, names, model], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=around(sound, self.log) | env)
        self.reader = threading.Thread(target=self.read, daemon=True); self.reader.start()
    def read(self):
        for l in self.p.stdout: self.lines.append((time.time(), json.loads(l)))
    def noted(self, what): return next((float(l.split()[1]) for l in (open(self.log).read() if os.path.exists(self.log) else '').splitlines() if l.startswith(what + ' ')), None)
    def wait(self, what, most=10):
        end = time.time() + most
        while not (got := what()):
            if time.time() > end: raise AssertionError('waited too long: ' + str(self.lines[-2:]))
            time.sleep(.005)
        return got
    def tell(self, do):
        self.told = time.time()
        try: self.p.stdin.write(json.dumps({'do': do}) + '\n'); self.p.stdin.flush()
        except OSError: pass
    def free(self): self.wait(lambda: self.lines); self.tell('stay'); return self      # hands free, for a minute
    def play(self, more=0):      # until the end of the sound file, then the key goes up
        start = self.wait(lambda: self.noted('sound')); time.sleep(max(0, start + self.length + more - time.time())); self.tell('stop'); return self
    def end(self, most=15):
        self.reader.join(most); code = self.p.wait(most)
        try: self.p.stdin.close()
        except OSError: pass
        self.err = self.p.stderr.read(); self.p.stdout.close(); self.p.stderr.close(); os.path.exists(self.log) and os.unlink(self.log)
        self.last = self.lines[-1][1] if self.lines else {}; self.took = self.lines[-1][0] - self.told if self.lines and hasattr(self, 'told') else 0; self.said = self.last.get('said', ''); return self
