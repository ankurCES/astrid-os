"""What the uConsole's pages are made of (station.py, bench.py): colours, words, and rows."""
import html, re, subprocess
from pathlib import Path

WIFI, BLUE, TOWER, SKY, GOLD, GOOD, BAD, FOG, STEEL = '#82a9f2', '#f6e37e', '#9fb0cc', '#5fd3c9', '#d8b56a', '#62e08c', '#f0686c', '#8e8e96', '#99a1b3'
plain = lambda s: ' '.join(re.sub(r'[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069]', ' ', str(s)).split())
many = lambda n, a, b: f'{n:,} {a if n == 1 else b}'
span = lambda s: f'{s // 3600}:{s // 60 % 60:02}:{s % 60:02}' if s >= 3600 else f'{s // 60}:{s % 60:02}'
size = lambda n: f'{n / 1e12:.1f} TB'.replace('.0', '') if n >= 9.95e11 else f'{n / 1e9:,.0f} GB' if n >= 1e10 else f'{n / 1e9:.1f} GB' if n >= 1e9 else f'{n / 1e6:,.0f} MB'
def ago(s): return 'now' if s < 6 else f'{s} s ago' if s < 60 else f'{s // 60} min ago' if s < 7200 else f'{s // 3600} h ago' if s < 172800 else f'{s // 86400} days ago'
def dress(t):
    """What the assistant writes, with bold words and code. Everything is escaped first: a reply can bring no pictures, links or markup of its own."""
    t = html.escape(t, quote=False); t = re.sub(r'```\w*\n?(.*?)(```|$)', lambda m: f'<font color="{STEEL}">{m[1].rstrip()}</font>', t, flags=re.S); t = re.sub(r'`([^`\n]+)`', rf'<font color="{STEEL}">\1</font>', t); t = re.sub(r'\*\*([^*\n]+)\*\*', r'<b>\1</b>', t); t = re.sub(r'(?m)^#{1,4} +(.+)$', r'<b>\1</b>', t); t = re.sub(r'(?m)^( *)[-*] +', r'\1•  ', t); return t.replace('\n', '<br>')
def run(*cmd, wait=20, **k):
    try: r = subprocess.run(cmd, capture_output=True, text=True, timeout=wait, stdin=subprocess.DEVNULL, errors='replace', **k); return r.stdout if r.returncode == 0 else r.stdout + r.stderr
    except (OSError, subprocess.TimeoutExpired) as e: return '' if isinstance(e, OSError) else 'It took too long'
def word(p):
    try: return Path(p).read_text(errors='replace').strip()
    except OSError: return ''


def R(id, text, sub='', right='', tint='', ok=None, does='Open', x=None, ask='', kind='row', **k):
    """A row. `ok` is what A does and `does` how that is called, `x` is (name, what X does), `ask` what Y asks the assistant about."""
    r = dict(id=str(id), text=str(text), sub=str(sub), right=str(right), tint=tint, kind=kind, bars=0, value=0, on=False) | k; return r if ok is None and x is None and not ask else r | dict(ok=ok, does=does, x=x, ask=ask)
head = lambda t: R('h ' + t, t, kind='head'); say = lambda t, id='': R(id or 't ' + t[:40], t, kind='text')
