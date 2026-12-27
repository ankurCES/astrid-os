#!/opt/astrid/freefall/bin/python
"""Freefall on the uConsole's screen: you say what you want done in the program in front, and it is done with the pointer and the keys.
Freefall (github.com/walidboulanouar/freefall, MIT) brings the brain: it looks at the screen, plans with your model, and asks before what is risky. Its own Linux program needs a desktop portal that this small window manager has not got, so this one sends the pictures and moves pointer and keys through sway. It speaks Freefall's protocol 1 and uses its own parser and planner of events.
The Deck starts it and talks with it in lines: {"do": "text", "text": …}, {"do": "answer", "id": …, "yes": true}, {"do": "stop"} come in; what is going on goes out."""
import asyncio, ctypes, io, json, os, re, struct, subprocess, sys, time

import websockets
from PIL import Image
from freefall.act.events import HeldState, plan_events
from freefall.act.mapping import Mapping
from freefall.elements import ElementTable
from freefall.commands import Command, parse_line
from freefall.decide.local import EMPTY_LABEL, risky

PORT = int(os.environ.get('FREEFALL_PORT', '8765')); DRY = '--dry' in sys.argv; T0 = time.monotonic(); now = lambda: round(time.monotonic() - T0, 4)
NAMES = {'return': 'Return', 'escape': 'Escape', 'delete': 'BackSpace', 'forwarddelete': 'Delete', 'tab': 'Tab', 'space': 'space', 'up': 'Up', 'down': 'Down', 'left': 'Left', 'right': 'Right', 'home': 'Home', 'end': 'End', 'pageup': 'Prior', 'pagedown': 'Next', '-': 'minus', '=': 'equal', ',': 'comma', '.': 'period', '/': 'slash', '\\': 'backslash', ';': 'semicolon', "'": 'apostrophe', '`': 'grave', '+': 'plus', '[': 'bracketleft', ']': 'bracketright'}
MODS = dict(cmd='logo', rightcmd='logo', control='ctrl', rightcontrol='ctrl', shift='shift', rightshift='shift', option='alt', rightoption='alt'); BUTTONS = dict(left='button1', middle='button2', right='button3')
BLIND = re.compile(r'^\w*click (\d+) (\d+)\b.*(no element names what this click lands on|the element table for this frame could not be read)')
say = lambda **m: print(json.dumps(m, ensure_ascii=False), flush=True)


def steps(events):
    """What sway and wtype have to be called with for some planned events. Keys that belong together go into one call: a key held down ends with the call that holds it."""
    out, keys = [], []
    def flush():
        if keys: out.append(['wtype', *keys]); keys.clear()
    seat = lambda *a: (flush(), out.append(['swaymsg', '-q', '--', 'seat', '-', 'cursor', *a]))
    for e in events:
        if e.kind in ('mouse_move', 'mouse_drag'): seat('set', str(round(e.x)), str(round(e.y)))
        elif e.kind in ('mouse_down', 'mouse_up'): seat('press' if e.kind == 'mouse_down' else 'release', BUTTONS.get(e.button, 'button1'))
        elif e.kind == 'scroll':
            for n, b in ((e.dy, ('button4', 'button5')), (e.dx, ('button6', 'button7'))):
                for _ in range(min(abs(n), 30)): seat('press', b[0 if n > 0 else 1]); seat('release', b[0 if n > 0 else 1])
        elif e.kind == 'unicode': flush(); out.append(['wtype', '--', e.text])
        elif e.kind in ('key_down', 'key_up'):
            down = e.kind == 'key_down'
            if e.key in MODS: keys += ['-M' if down else '-m', MODS[e.key]]
            elif down: keys += ['-k', NAMES.get(e.key) or (e.key.upper() if re.fullmatch(r'f\d+', e.key) else e.key)]
        elif e.kind == 'sleep': flush(); out.append(e.ms / 1000)
    flush(); return out


class Mirage:
    """Reads what is written around a point, on this device: Cactus Mirage, 22 MB. For programs that do not say what is where. About 3 seconds on this processor, so only for a click that nothing else names."""
    lib = None
    def read(self, picture, x, y):
        if not self.lib:
            l = ctypes.CDLL('/opt/astrid/voice/libcactus.so'); C, I, N = ctypes.c_char_p, ctypes.c_int, ctypes.c_size_t; l.cactus_load.argtypes = [C, N]; l.cactus_describe.argtypes = [C, I, I, C, C, C, C, N]; b = open('/opt/astrid/voice/mirage.cact', 'rb').read()
            if l.cactus_load(b, len(b)) < 0: raise OSError('Mirage could not be opened')
            self.lib = l
        im = Image.open(io.BytesIO(picture)).convert('RGB'); w, h = 320, 120; a, b = max(0, min(x - w // 2, im.width - w)), max(0, min(y - h // 2, im.height - h)); buf = ctypes.create_string_buffer(1 << 16); o = dict(sections=['text'], fields=['bbox', 'score'], max_text_lines=8, text_conf=.35)
        if self.lib.cactus_describe(im.crop((a, b, a + w, b + h)).tobytes(), w, h, json.dumps(o).encode(), None, None, buf, len(buf)) < 0: raise OSError('Mirage could not read this')
        far = lambda q: abs((q[0] + q[2]) / 2000 * w - (x - a)) / 2 + abs((q[1] + q[3]) / 2000 * h - (y - b))
        return ' '.join(' '.join(t['string'] for t in sorted(json.loads(buf.value).get('text') or [], key=lambda t: far(t['bbox'])) if t.get('string')).split())[:80]


class Hands:
    def __init__(self): self.ws, self.seq, self.held, self.sizes, self.want, self.last, self.stopped, self.waits, self.front, self.table, self.focus, self.ran, self.mirage, self.eye = None, 0, HeldState(), {}, asyncio.Event(), b'', False, set(), '', {}, None, '', Mirage(), asyncio.Lock()
    async def out(self, *cmd):
        p = await asyncio.create_subprocess_exec(*cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE); o, e = await p.communicate()
        if p.returncode: raise RuntimeError(e.decode('utf-8', 'replace').strip()[:160] or cmd[0])
        return o
    async def send(self, kind, **data): self.n = getattr(self, 'n', 0) + 1; await self.ws.send(json.dumps(dict(type=kind, id=f'c{self.n}', session=self.id, ts=now(), data=data)))
    async def picture(self):
        """The screen, when it changed, together with which program is in front and what it says is where. One at a time: an order must not go out before the names have."""
        async with self.eye:
            t = now(); p = await self.out('grim', '-t', 'ppm', '-')  # Debian's grim writes no JPEG, and the brain takes nothing else
            if p == self.last: return
            b = await asyncio.to_thread(self.jpeg, p); i = b.find(b'\xff\xc0'); h, w = struct.unpack('>HH', b[i + 5:i + 9]); ran = self.ran
            tree = json.loads(await self.out('swaymsg', '-t', 'get_tree')); f = [n for n in self.walk(tree) if n.get('focused')]; self.front = (f[0].get('app_id') or 'astrid-deck') if f else ''; d = await self.names(); f = d.get('focus') or {}; self.focus = f.get('role'); self.table = {e['n']: e for e in d.get('list', [])}
            self.last = p; self.seq += 1; self.sizes = {**dict(list(self.sizes.items())[-20:]), self.seq: (w, h)}
            await self.send('ax.elements', table=f't{self.seq}', frame_seq=self.seq, frame=[w, h], app='Firefox' if self.table else self.front or 'none', elements=[*self.table.values()])
            await self.send('client.state', held=[], frontmost_app=self.front, pointer=dict(x=0, y=0), **(dict(ax_focus=dict(role=f['role'], title=f['title'], **(dict(after_cmd=ran) if ran else {}))) if f else {}))
            await self.send('media.frame.meta', seq=self.seq, width=w, height=h, display=1, scale=1, changed_rect=[], captured=t); await self.ws.send(struct.pack('>BdI', 1, t, self.seq) + b)
    @staticmethod
    def jpeg(p): o = io.BytesIO(); Image.open(io.BytesIO(p)).convert('RGB').save(o, 'JPEG', quality=70); return o.getvalue()
    async def names(self):
        """What Firefox says is where, while it is under remote control. Exact, and in a fraction of a second."""
        if self.front != 'firefox': return {}
        try: return json.loads(await asyncio.wait_for(self.out('web', 'spots'), 4) or b'{}')
        except (RuntimeError, ValueError, asyncio.TimeoutError): return {}
    def walk(self, n):
        yield n
        for k in ('nodes', 'floating_nodes'):
            for c in n.get(k, []): yield from self.walk(c)
    async def look(self):
        """A picture every half second while something is being done, and right after each action."""
        while True:
            try: await self.picture()
            except (OSError, RuntimeError, ValueError, StopIteration) as e: say(error=f'The screen could not be read: {e}')
            try: await asyncio.wait_for(self.want.wait(), .5)
            except asyncio.TimeoutError: pass
            self.want.clear()
    async def do(self, c):
        """One line of the brain, as pointer and keys."""
        if self.stopped: return dict(ok=False, error='permission')
        w, h = self.sizes.get(c.get('frame_seq')) or next(reversed(self.sizes.values()), (1280, 720)); q = parse_line(c['line'], width=w, height=h, elements=ElementTable('t', 0, w, h, self.table))
        if c.get('element'):  # by its number: only if it is still the same thing
            n = c['element']['n']; was = self.table.get(n); is_ = next((e for e in (await self.names()).get('list', []) if e['n'] == n), None)
            if not was or not is_ or (was['role'], was['title']) != (is_['role'], is_['title']): return dict(ok=False, error='stale_target')
            x, y = is_['x'] + is_['w'] // 2, is_['y'] + is_['h'] // 2; todo = [f'click {x} {y}']
            if q.verb == 'el_type': todo += ['press ctrl+a', 'type ' + json.dumps(q.args['text'], ensure_ascii=False)]
            for l in todo:
                r = await self.do(dict(line=l))
                if not r['ok']: return r
            return r
        if not isinstance(q, Command): return dict(ok=False, error='bad_command')
        if q.verb == 'open': return await self.open(q.args)
        if self.focus == 'password field' and q.verb == 'type': return dict(ok=False, error='A password is for the person to type')
        if q.verb in ('say', 'done', 'note', 'task', 'inspect'): return dict(ok=True, observed=dict(via='noop'))
        plan = steps(plan_events(q, Mapping(w, h, 0, 0, 1280, 720, 1), self.held))
        if not DRY:
            for s in plan:
                if self.stopped: return dict(ok=False, error='permission')
                await asyncio.sleep(s) if isinstance(s, float) else await self.out(*(['wtype', '-s', '80', '-d', '6', *s[1:]] if s[0] == 'wtype' else s))  # each wtype is a new keyboard; Firefox loses keys that come sooner or faster
        return dict(ok=True, observed=dict(via='dry-run' if DRY else 'hid-events', planned=[' '.join(s)[:80] if isinstance(s, list) else f'wait {s}' for s in plan][:20]))
    async def open(self, a):
        """The Deck opens programs; it knows their names."""
        name = str(a.get('text') or a.get('name') or '').lower(); page = next((p for k, p in (('fire', 'web'), ('brows', 'web'), ('web', 'web'), ('term', 'terminal'), ('shell', 'terminal'), ('file', 'files'), ('note', 'notes'), ('code', 'code'), ('edit', 'code'), ('map', 'map'), ('calc', 'calc'), ('setting', 'screen'), ('remote', 'remote'), ('monitor', 'monitor')) if k in name), None)
        if not page: return dict(ok=False, error='no_target_app')
        if not DRY: await self.out('deck', 'open', page); await asyncio.sleep(1.5)
        return dict(ok=True, observed=dict(via='pid-events', open='app', opened_app=name[:60]))
    async def commands(self, d):
        out = []
        for c in d['cmds']:
            say(doing=c['line'][:200])
            try: r = await self.do(c)
            except (RuntimeError, ValueError, OSError) as e: r = dict(ok=False, error=str(e)[:160])
            out.append(dict(cmd_id=c['cmd_id'], at=now(), **r)); self.ran = c['cmd_id']
        await self.send('computer.command.results', results=out); self.want.set()
    async def ask(self, d):
        """A question for the person. Where Freefall cannot name what it wants to click, what is written there goes with it, and whether that sounds like something that cannot be undone."""
        near = ''
        if (m := BLIND.search(d['summary'])) and self.last:
            try: near = await asyncio.to_thread(self.mirage.read, self.last, int(m[1]), int(m[2]))
            except (OSError, ValueError, KeyError): pass
        say(ask=d['confirm_id'], text=d['summary'][:300], near=near, risky=bool(near and (risky(near) or EMPTY_LABEL.fullmatch(near))), secs=d['countdown_s'])
    async def heard(self):
        """From the brain."""
        async for m in self.ws:
            if isinstance(m, bytes): continue
            m = json.loads(m); k, d = m.get('type'), m.get('data') or {}
            if k == 'computer.commands': t = asyncio.create_task(self.commands(d)); self.waits.add(t); t.add_done_callback(self.waits.discard)
            elif k == 'confirm.request': t = asyncio.create_task(self.ask(d)); self.waits.add(t); t.add_done_callback(self.waits.discard)
            elif k == 'say': say(said=d['text'][:600])
            elif k == 'computer.label.updated': say(label=d['label'][:80])
            elif k == 'task.updated': say(task=d['title'][:160], state=d['state'])
            elif k == 'error': say(error=d['message'][:300])
            elif k == 'session.created': say(ready=True, model=d.get('provider'))
    async def told(self):
        """From the Deck. When it goes, so does this."""
        r = asyncio.StreamReader(); await asyncio.get_running_loop().connect_read_pipe(lambda: asyncio.StreamReaderProtocol(r), sys.stdin)
        while l := await r.readline():
            m = json.loads(l); w = m.get('do')
            if w == 'text': self.stopped = False; await self.picture(); await self.send('input.text.append', text=m['text'][:4000], spoken=bool(m.get('spoken')))
            elif w == 'answer': await self.send('confirm.reply', confirm_id=m['id'], approved=m.get('yes') is True)
            elif w == 'stop': self.stopped = True; await self.send('computer.input.nack', scope='escape', cmd_ids=[], released=[]); say(state='stopped', task='')
    async def go(self):
        async with websockets.connect(f'ws://127.0.0.1:{PORT}/v1/session', ping_interval=None, max_size=8 << 20) as self.ws:
            self.id = 's' + os.urandom(6).hex(); mode = 'dry-run' if DRY else 'drive'; await self.send('session.create', client='freefall-linux/astrid', platform='linux', displays=[dict(id=1, width_pt=1280, height_pt=720, scale=1, origin=[0, 0])], modes=['dry-run', 'drive'], mode=mode, input_backend='sway', capabilities=['say.stream', 'ax.elements'], drive_consent=not DRY, capture='screen', confirmations=True)
            l = [asyncio.create_task(f()) for f in (self.look, self.heard, self.told)]; done, _ = await asyncio.wait(l, return_when=asyncio.FIRST_COMPLETED); [t.cancel() for t in l]; [t.result() for t in done]


def demo():
    p = lambda l: steps(plan_events(parse_line(l, width=1280, height=720), Mapping(1280, 720, 0, 0, 1280, 720, 1), HeldState()))
    c = p('click 100 200'); assert [s[6:] for s in c] == [['set', '100', '200'], ['press', 'button1'], ['release', 'button1']], c
    assert p('press ctrl+l') == [['wtype', '-M', 'ctrl', '-k', 'l', '-m', 'ctrl']], p('press ctrl+l'); assert p('press enter') == [['wtype', '-k', 'Return']] and p('type "a b"') == [['wtype', '--', 'a b']]; assert p('scroll 10 10 0 80')[1][6:] == ['press', 'button5'] and p('press alt+f4')[0][-3] == 'F4'; print('hands ok')


if __name__ == '__main__':
    if 'demo' in sys.argv: demo()
    else:
        try: asyncio.run(Hands().go())
        except (OSError, websockets.WebSocketException) as e: say(error=f'Freefall does not answer: {e}'); sys.exit(1)
