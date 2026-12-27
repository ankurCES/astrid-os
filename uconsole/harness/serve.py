#!/usr/bin/python3
"""The assistant that runs the uConsole. The engine is Microsoft's FreeHand (MIT, /opt/astrid/freehand): one loop, one bash tool, and a model that manages its own memory.
What Astrid adds is where a command runs, and who is asked first. FreeHand itself has neither a sandbox nor a question:

  look   reads this machine as a user without rights: no network, no devices, nothing can be changed. Runs at once.
  lab    a user of its own with the network, Bluetooth, USB, serial ports, pins and the folder /astrid/lab. The owner is asked, once for each command or once for the chat.
  desk   the owner's own user on the screen: Firefox (`web`), and any other program with pointer and keys (`desk`). A yes for the whole chat is only for those two; anything else is asked about each time.
  root   everything. The owner is asked every time, unless they let it work on its own in the settings; and what can wreck the system is asked about even then.

Linux keeps these borders (systemd-run), not the model. The two lists of words below only help: GRAVE brings a question back in the free mode, NEVER keeps the tools for disturbing others out of reach. The chat screen (deck/station.py) speaks to this program over a socket that only the screen's user can open: a command can never say yes to itself."""
import json, os, re, shutil, socket, struct, subprocess, sys, threading, time, uuid
from pathlib import Path

HOME, RUN = Path(os.environ.get('HARNESS_HOME', '/astrid/harness')), Path(os.environ.get('HARNESS_RUN', '/run/astrid-harness')); LAB, NOTES = Path(os.environ.get('HARNESS_LAB', '/astrid/lab')), Path(os.environ.get('HARNESS_NOTES', '/astrid/notes'))
HERE = Path(__file__).resolve().parent; sys.path.insert(0, os.environ.get('FREEHAND', str(HERE.parent))); os.environ.setdefault('FREEHAND_HOME', str(HOME))
from freehand.runtime import agent as engine  # noqa: E402
from freehand.runtime import osutil  # noqa: E402

CAGE = os.environ.get('HARNESS_CAGE', 'systemd') == 'systemd'  # off only for tests on a computer without systemd
FIRST = dict(url='https://api.minimax.io/v1', model='MiniMax-M4', kind='openai-chat', key='', freedom='ask', effort='medium', window=200000)
KINDS = ('openai-chat', 'anthropic', 'openai-responses'); WHERE = ('look', 'lab', 'desk', 'root')
# asked about even when it may work on its own: what erases disks, switches the machine off, or takes the reins from its owner
GRAVE = re.compile(r'\b(mkfs\S*|wipefs|sfdisk|fdisk|parted|shred|blkdiscard|poweroff|reboot|halt|shutdown|passwd|userdel|usermod|visudo|flashrom|rpi-eeprom\S*|cryptsetup)\b|\bdd\b.*\bof=|\brm\s+-\w*[rR]|\bgit\s+push\b|/astrid/(harness|sync|deck/(mail|drafts))|/opt/astrid|system-connections|authorized_keys|\bsudoers|>\s*/dev/(sd|mmc|nvme)|\bapt(-get)?\s+(purge|remove|autoremove)|\btailscale\s+(up|down|login|logout|switch|set|serve|funnel|lock|cert)\b|\bgh\s+(repo\s+(create|delete|edit|archive|rename)|auth|secret|ssh-key)|\bgh\s+api\b.*(-X|--method|-f|-F|--field)')
# what a yes for the whole chat covers on the screen: one plain call of `web` or `desk`, not into a terminal, and nothing strung together
PLAIN = re.compile(r'(music\s+(play|find|home|library|pick|pause|next|back|skip|like|shuffle|seek|volume|queue|state|show)|video\s+(find|feed|pick|open|pause|seek|skip|state)|web\s+(open|look|read|click|type|press|scroll|back|reload|accept|dismiss|tabs|tab|close|picture)|desk\s+(look|windows|front|leave|click|double|right|drag|type|key|scroll|wait)|deck\s+(open|say|state|find|media))(?!\s+--terminal)\b[^;&|<>`$\n\\]*$')
EYES = 'astrid-eyes.service'  # Freefall's brain, which works the program in front when the owner says so
# this machine listens. What disturbs or breaks into other people's radio is not run at all
NEVER = re.compile(r'\b(aireplay-ng|airbase-ng|mdk[34]|hcxdumptool|bettercap|wifite|reaver|bully|hostapd-wpe|wifiphisher|eaphammer|btlejack|crackle)\b', re.I)
SAY = dict(look='Reads this machine: no network, no devices, and nothing but your context file and /astrid/notes can be written. Runs at once.', lab='As the user lab, with the network, Bluetooth, USB, serial ports, pins and /astrid/lab (keep files there: /tmp is a new one for every command). The person is asked first.', desk='On the screen, as the person themself: `web` (Firefox: pages as text, click, type) and `desk` (any program, with pointer and keys; starts them too). For what needs a program with a window. The person is asked first.', root='As root: everything. The person is asked every time.')


def cage(where, command, unit, open_files):
    """The same command, inside its borders."""
    if not CAGE: return ['bash', '-c', command]
    p = [f'KillMode=process', f'WorkingDirectory={LAB}', 'TasksMax=512', 'MemoryMax=1500M', 'OOMScoreAdjust=700', f'ReadWritePaths={" ".join(map(str, open_files))}']; env = dict(HOME=LAB, PATH='/opt/astrid/harness/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin', LANG='C.UTF-8', TERM='dumb', PAGER='cat', SYSTEMD_PAGER='', GIT_TERMINAL_PROMPT=0, GIT_CONFIG_COUNT=1, GIT_CONFIG_KEY_0='safe.directory', GIT_CONFIG_VALUE_0='/astrid/flares/*', DEBIAN_FRONTEND='noninteractive')
    tight = ['ProtectSystem=strict', 'ProtectHome=yes', 'PrivateTmp=yes', 'NoNewPrivileges=yes', 'ProtectKernelTunables=yes', 'ProtectKernelModules=yes', 'ProtectControlGroups=yes', 'RestrictSUIDSGID=yes', 'CapabilityBoundingSet=', 'AmbientCapabilities=', 'UMask=0007', f'InaccessiblePaths=-{HOME}/settings.json -/astrid/sync -/run/astrid-harness']
    if where == 'look': p += tight + ['PrivateNetwork=yes', 'PrivateDevices=yes', 'SupplementaryGroups=astrid systemd-journal']
    elif where == 'lab': p += tight + [f'ReadWritePaths={LAB} -/astrid/flares', 'SupplementaryGroups=astrid dialout plugdev bluetooth gpio i2c spi']
    elif where == 'desk':
        import pwd; u = pwd.getpwnam(os.environ.get('HARNESS_SCREEN', 'pi')); run = f'/run/user/{u.pw_uid}'; at = lambda g: next((q.name if g[0] == 'w' else str(q) for q in sorted(Path(run).glob(g)) if q.suffix != '.lock'), ''); env.update(HOME=u.pw_dir, XDG_RUNTIME_DIR=run, WAYLAND_DISPLAY=at('wayland-*'), SWAYSOCK=at('sway-ipc.*.sock'))
        p += ['ProtectSystem=strict', 'NoNewPrivileges=yes', 'ProtectKernelTunables=yes', 'ProtectControlGroups=yes', 'RestrictSUIDSGID=yes', 'UMask=0007', f'ReadWritePaths={LAB} {run} -/astrid/flares', f'InaccessiblePaths=-{HOME}/settings.json -/astrid/sync -/run/astrid-harness -{u.pw_dir}/.ssh -{u.pw_dir}/.config/gh -/astrid/deck/mail.json -/astrid/deck/drafts', f'SupplementaryGroups=astrid video render']  # sudo does nothing in here, and what it starts through sway outlives it
    return ['systemd-run', '--quiet', '--pipe', '--wait', '--collect', f'--unit={unit}', '--slice=astrid-hands.slice'] + ([] if where == 'root' else [f'--uid={os.environ.get("HARNESS_SCREEN", "pi") if where == "desk" else where}', '--gid=hands']) + [x for q in p for x in ('-p', q)] + [f'--setenv={k}={v}' for k, v in env.items()] + ['--', 'bash', '-c', command]


def end(unit=''):
    """Ends a command with everything it started; without a name, all of them."""
    try: Path('/sys/fs/cgroup/astrid.slice/astrid-hands.slice', unit, 'cgroup.kill').write_text('1')
    except OSError: pass


class Hands(engine.Agent):
    """FreeHand's agent, asking before it acts."""
    def __init__(self, root, ask): super().__init__(root); self.ask_, self.trusted, self.log_to_stderr = ask, set(), False
    @property
    def tools(self):
        s = engine.tool_specs('one of four users', interactive=True); p = s[0]['parameters']; p['properties']['where'] = dict(type='string', enum=list(WHERE), description=' '.join(f'{k}: {v}' for k, v in SAY.items())); p['required'].append('where')
        s[0]['description'] = 'Run a bash command. `where` says what it can reach; take the least that will do. Returns combined stdout+stderr and the exit code; it is killed after timeout_s seconds. For a job that should keep running, start it detached and log to a file: nohup CMD > LOG 2>&1 &  then read LOG later.'; return s
    def save_transcript(self, good=True):
        super().save_transcript(good); p = self.h / 'transcript.json'; os.chmod(p, 0o660)  # the model may shorten its own memory, from any of the places
    def tool_bash(self, args, k):
        where, cmd = args.get('where') if args.get('where') in WHERE else 'look', str(args.get('command') or '')
        if NEVER.search(cmd): return 'bash: not run. This machine only listens; it does not disturb or break into other people\'s radio or devices.'
        if no := self.ask_(self, where, cmd, args): return no
        unit = 'astrid-hand-' + uuid.uuid4().hex[:12]; osutil.bash_argv = lambda shell, command, env, login=True: cage(where, command, unit, [self.h / 'transcript.json', NOTES]); done = False
        try: r = super().tool_bash(args, k); done = '[killed after' not in r[-60:]
        finally: done or end(unit + '.service')  # systemd-run alone ending would leave the command running
        key = os.environ.get('ASTRID_KEY'); return r.replace(key, '(key)') if key else r


class Desk:
    """The chats, and everyone who looks at them. What a chat shows is a list of rows: you, astrid, step (a command) and note."""
    def __init__(self):
        for d in (HOME, HOME / 'sessions'): d.mkdir(parents=True, exist_ok=True)
        self.lock, self.eyes, self.rows, self.id, self.agent, self.state, self.open_, self.asks, self.step = threading.RLock(), [], [], '', None, 'idle', -1, None, 0
        self.set = {**FIRST, **(json.loads((HOME / 'settings.json').read_text()) if (HOME / 'settings.json').exists() else {})}; os.environ['ASTRID_KEY'] = self.set['key']; threading.Thread(target=self.follow, daemon=True).start()

    # --- to the screen
    def tell(self, **m):
        with self.lock:
            for e in list(self.eyes):
                try: e.sendall((json.dumps(m, ensure_ascii=False) + '\n').encode())
                except OSError: self.eyes.remove(e)
    def about(self): s = self.set; return dict(model=s['model'], url=s['url'], kind=s['kind'], freedom=s['freedom'], effort=s['effort'], ready=bool(s['key'] or not s['url'].startswith('https')), chat=self.id, state=self.state, trusted=sorted(self.agent.trusted) if self.agent else [], cost=round(self.agent.meta['cost_usd'], 3) if self.agent and self.agent.meta.get('cost_known', True) else None, context=self.agent.meta['last_context_tokens'] if self.agent else 0, window=s['window'])
    def be(self, state): self.state = state; self.tell(about=self.about())
    def put(self, i=None, **r):
        """A new row, or row i with something changed."""
        with self.lock:
            if i is None: self.rows.append(dict(kind='note', text='', at=int(time.time())) | r); i = len(self.rows) - 1
            else: self.rows[i].update(r)
            self.tell(i=i, row=self.rows[i]); return i
    def chats(self):
        out = []
        for d in sorted((HOME / 'sessions').iterdir(), reverse=True):
            try: r = json.loads((d / 'rows.json').read_text()); out.append(dict(id=d.name, title=next((x['text'] for x in r if x['kind'] == 'you'), 'Empty')[:80], at=r[-1]['at']))
            except (OSError, ValueError, IndexError): continue
        return out[:200]
    def keep(self):
        if self.agent and self.rows: p = self.agent.h / 'rows.json'; p.with_suffix('.new').write_text(json.dumps(self.rows, ensure_ascii=False)); os.chmod(p.with_suffix('.new'), 0o600); os.replace(p.with_suffix('.new'), p)

    # --- a chat
    def begin(self, id=None):
        """A new chat, or an earlier one again."""
        s, d = self.set, HOME / 'sessions' / (id or time.strftime('%Y%m%d-%H%M%S-') + uuid.uuid4().hex[:4]); new = not d.exists(); d.mkdir(mode=0o750, exist_ok=True)
        if new:
            seen = ''.join(f'\n\n{p.name}:\n{p.read_text(errors="replace")[:3000]}' for p in sorted(NOTES.glob('*.md'))[:12]) if NOTES.is_dir() else ''
            (d / 'prompt.md').write_text((HERE / 'prompt.md').read_text() + (f'\nNotes from earlier chats (/astrid/notes):{seen}\n' if seen else ''))
        c = dict(model=s['model'], api_base=s['url'], provider=s['kind'], api_key_env='ASTRID_KEY', workdir=str(LAB), reasoning_effort=s['effort'], context_window=s['window'], compaction=dict(enabled=True), progress_updates=True, max_turns=150, unbounded_connection_retries=False, request_max_retries=2, stream_max_retries=2, tool_output_max_chars=16000)
        old = json.loads((d / 'config.json').read_text()) if (d / 'config.json').exists() else c
        if old['provider'] != c['provider']: c.update({k: old[k] for k in ('model', 'api_base', 'provider')})  # a chat stays in the language it was begun in
        (d / 'config.json').write_text(json.dumps(c)); os.chmod(d / 'config.json', 0o600); a = Hands(d, self.ask); a.start(); os.chmod(d / '.state', 0o700); (HOME / 'trace').mkdir(mode=0o700, exist_ok=True); a.observer = self.seen
        self.agent, self.id, self.open_ = a, d.name, -1
        try: self.rows = json.loads((d / 'rows.json').read_text())
        except (OSError, ValueError): self.rows = []
        for r in self.rows:
            if r.get('state') in ('run', 'ask'): r['state'] = 'stopped'
        self.tell(rows=self.rows, about=self.about())
    def seen(self, kind, d):
        """What FreeHand is doing, as rows."""
        if kind == 'model_call': self.open_ = -1; self.be('thinking')
        elif kind == 'stream' and d['event'] == 'response.output_text.delta':
            t = str(d['data'].get('delta') or '')
            if self.open_ < 0 and not t.strip(): return
            if self.open_ < 0: self.open_ = self.put(kind='astrid', text=t.lstrip())
            else: self.put(self.open_, text=self.rows[self.open_]['text'] + t)
        elif kind == 'tool_start':
            a = d['args']; self.open_ = -1; self.step = self.put(kind='step', text=str(a.get('description') or 'Runs a command'), command=str(a.get('command') or ''), where=a.get('where') if a.get('where') in WHERE else 'look', state='run', out='', file=d['output'] or ''); self.be('working')
        elif kind == 'tool_end': t = d['result'].rstrip(); end = re.search(r'\[exit (-?\d+), ([\d.]+)s\]$', t); self.put(self.step, state='done' if end and end[1] == '0' else 'no' if 'said no' in t else 'failed', out=t[:end.start()].rstrip()[-6000:] if end else t[-6000:], secs=float(end[2]) if end else 0); self.keep()
        elif kind == 'retry' and self.open_ >= 0: self.put(self.open_, text=''); self.open_ = -1  # what came of a broken answer comes again
    def follow(self):
        """The last lines of what is running, while it runs."""
        while time.sleep(.7) is None:
            with self.lock:
                if self.state != 'working' or not self.rows: continue
                i = self.step; r = self.rows[i]
            if r.get('state') != 'run' or not r.get('file'): continue
            try:
                with open(r['file'], 'rb') as f: f.seek(max(0, os.path.getsize(r['file']) - 3000)); t = f.read().decode('utf-8', 'replace')
            except OSError: continue
            t = t.split('\n', 1)[-1][-2000:] if t.startswith('$ ') else t[-2000:]
            if t != r['out'] and r['state'] == 'run': self.put(i, out=t)
    def ask(self, agent, where, cmd, args):
        """None when it may run, or what the model is told instead."""
        grave = bool(GRAVE.search(cmd)); wide = not grave and (where == 'lab' or where == 'desk' and bool(PLAIN.match(cmd.strip())))
        if where == 'look' or not grave and (self.set['freedom'] == 'free' or wide and where in agent.trusted): return None
        q = dict(id=uuid.uuid4().hex, said=threading.Event(), yes=False, note='', wide=where if wide else ''); self.asks = q; self.put(self.step, state='ask', ask=q['id'], grave=grave, wide=wide); self.be('asking')
        while not q['said'].wait(.2): agent._check_cancel()
        self.asks = None; self.put(self.step, state='run' if q['yes'] else 'no', ask=''); self.be('working')
        return None if q['yes'] else 'bash: not run. The person said no' + (f': {q["note"]}' if q['note'] else '. Do not try the same thing another way; ask what they would rather have, or do without it.')
    def work(self, text):
        while text:
            try: status, said = self.agent.submit(text); self.put(text={'stopped_max_turns': 'It took too many steps and stopped here. Say "go on" to continue.'}.get(status, said.replace('Pick another model with /model, or check api_base', 'Look under System, Assistant'))) if status != 'replied' else None
            except engine.Cancelled: self.put(text='Stopped.')
            except Exception as e: self.put(text=f'It could not go on ({type(e).__name__}: {str(e)[:300]})')
            with self.lock:
                self.asks = None; self.open_ = -1
                for i, r in enumerate(self.rows):
                    if r.get('state') in ('run', 'ask'): self.put(i, state='stopped')
                self.keep(); text = '\n\n'.join(self.agent.take_inbox())  # said too late for this turn
                if not text: self.be('idle')

    def press(self, file, n, run):
        """A button that was worked out earlier (/astrid/lab/controls): exactly the command that the screen showed, as lab."""
        try:
            if json.loads((LAB / 'controls' / Path(file).name).read_text())['controls'][n]['run'] != run: raise ValueError('It has changed since. Look again')
            if NEVER.search(run): raise ValueError('This machine only listens')
            unit = 'astrid-hand-' + uuid.uuid4().hex[:12]; p = subprocess.run(cage('lab', run, unit, [NOTES]), capture_output=True, text=True, errors='replace', timeout=60, stdin=subprocess.DEVNULL); said = ' '.join((p.stdout or p.stderr).split())[-200:]; self.tell(pressed=('Done' + (f': {said}' if said else '')) if not p.returncode else f'It failed: {said}', file=file, n=n)
        except subprocess.TimeoutExpired: end(unit + '.service'); self.tell(pressed='It took too long', file=file, n=n)
        except (OSError, ValueError, KeyError, IndexError, TypeError) as e: self.tell(pressed=str(e)[:120], file=file, n=n)

    def eyes_up(self):
        """Starts Freefall's brain, with the model that is chosen here. It runs as a user of its own, which has the network and nothing else; the key reaches it through a file in memory that only root can read."""
        s = self.set
        if s['kind'] != 'openai-chat' or not s['key']: return self.tell(eyes='Freefall needs a model with a key, spoken to in the OpenAI way: System, Assistant')
        up = lambda: subprocess.run(['systemctl', 'is-active', '-q', EYES]).returncode == 0; here = lambda: not socket.socket().connect_ex(('127.0.0.1', 8765)); m = f'openai-compatible:{s["model"]}'
        if up() and getattr(self, 'eyes_for', '') != (s['url'], s['model'], s['key']): subprocess.run(['systemctl', 'stop', EYES])
        if not up():
            self.eyes_for = (s['url'], s['model'], s['key']); subprocess.run(['systemctl', 'reset-failed', EYES], stderr=subprocess.DEVNULL)
            k = RUN / 'eyes.env'; k.unlink(missing_ok=True)  # only root reads this file, and it goes as soon as the brain has started. systemctl would show a key given with -E to everyone
            with os.fdopen(os.open(k, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as f: f.write('OPENAI_COMPATIBLE_API_KEY=' + json.dumps(s['key'].replace('\n', '')) + '\n')
            r = subprocess.run(['systemd-run', '-p', f'EnvironmentFile={k}', '--quiet', '--collect', f'--unit={EYES}', '-E', f'FREEFALL_OPENAI_COMPATIBLE_BASE_URL={s["url"]}', '-E', 'HOME=/run/astrid-eyes', *(x for q in ('DynamicUser=yes', 'RuntimeDirectory=astrid-eyes', 'WorkingDirectory=/run/astrid-eyes', 'ProtectHome=yes', 'ProtectSystem=strict', 'PrivateDevices=yes', 'NoNewPrivileges=yes', 'CapabilityBoundingSet=', 'InaccessiblePaths=-/astrid', 'MemoryMax=900M', 'RuntimeMaxSec=6h', 'Nice=5') for x in ('-p', q)),
                '/opt/astrid/freefall/bin/python', '-m', 'freefall', 'serve', '--host', '127.0.0.1', '--port', '8765', '--provider', m, '--decider', 'local', '--only-named-hosted', '--config', '/opt/astrid/voice/freefall.toml', '--runs-dir', '/run/astrid-eyes/runs'], capture_output=True, text=True, stdin=subprocess.DEVNULL)
            if r.returncode: k.unlink(missing_ok=True); return self.tell(eyes=f'Freefall did not start: {r.stderr.strip()[-160:]}')
        end = time.time() + 40
        while not here():
            if time.time() > end or not up(): (RUN / 'eyes.env').unlink(missing_ok=True); return self.tell(eyes='Freefall did not start')
            time.sleep(.3)
        (RUN / 'eyes.env').unlink(missing_ok=True); self.tell(eyes=True)

    # --- from the screen
    def do(self, m):
        w = m.get('do')
        with self.lock:
            busy = self.state != 'idle'
            if w == 'say' and str(m.get('text', '')).strip():
                t = str(m['text']).strip()[:20000]
                if busy: self.put(kind='you', text=t); return self.agent.queue_message(t)  # taken in before its next step
                if not self.about()['ready']: return self.put(text='There is no key for the model yet. Add one under System, Assistant.')
                if not self.agent: self.begin()
                self.put(kind='you', text=t); self.be('thinking'); threading.Thread(target=self.work, args=(t,), daemon=True).start()
            elif w == 'answer' and self.asks and m.get('id') == self.asks['id']:
                q = self.asks; q['yes'], q['note'] = m.get('yes') is True, str(m.get('note', ''))[:500]
                if q['yes'] and m.get('chat') is True and q['wide']: self.agent.trusted.add(q['wide'])  # commands in that place run without a question until this chat is left
                q['said'].set()
            elif w == 'stop' and busy: self.agent.cancel(); end()  # and everything it left running
            elif w == 'new' and not busy: self.agent, self.id, self.rows = None, '', []; self.tell(rows=[], about=self.about())
            elif w == 'open' and not busy and re.fullmatch(r'[\w-]+', str(m.get('id'))) and (HOME / 'sessions' / m['id']).is_dir(): self.begin(m['id'])
            elif w == 'delete' and not busy and re.fullmatch(r'[\w-]+', str(m.get('id'))):
                for d in ('sessions', 'trace'): shutil.rmtree(HOME / d / m['id'], ignore_errors=True)
                if m['id'] == self.id: self.do(dict(do='new'))
                self.tell(chats=self.chats())
            elif w == 'chats': self.tell(chats=self.chats())
            elif w == 'eyes': threading.Thread(target=self.eyes_up, daemon=True).start()
            elif w == 'press': threading.Thread(target=self.press, args=(str(m.get('file')), m.get('n'), m.get('run')), daemon=True).start()
            elif w == 'set':
                s = {k: str(v).strip() for k, v in m.items() if k in ('url', 'model', 'key', 'kind', 'freedom', 'effort')}
                if s.get('kind', KINDS[0]) not in KINDS or s.get('freedom', 'ask') not in ('ask', 'free') or 'url' in s and not re.match(r'https://|http://[^/]+', s['url']): return
                if 'url' in s and 'key' not in s and s['url'] != self.set['url']: s['key'] = ''  # a key goes only to the place it was given for
                self.set.update(s); p = HOME / 'settings.json'
                with os.fdopen(os.open(p.with_suffix('.new'), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f: json.dump(self.set, f)
                os.replace(p.with_suffix('.new'), p); os.environ['ASTRID_KEY'] = self.set['key']; self.tell(about=self.about())


def serve(desk):
    RUN.mkdir(parents=True, exist_ok=True); p = RUN / 'ask'; p.unlink(missing_ok=True); s = socket.socket(socket.AF_UNIX); s.bind(str(p)); mine = {0, os.getuid()}
    if user := os.environ.get('HARNESS_SCREEN'): import pwd; u = pwd.getpwnam(user).pw_uid; mine.add(u); os.chown(p, u, -1)
    os.chmod(p, 0o600); s.listen(8)
    def one(c):
        try:
            who = struct.unpack('3i', c.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[1] if hasattr(socket, 'SO_PEERCRED') else os.getuid()
            if who not in mine: return
            c.settimeout(None); c.setsockopt(socket.SOL_SOCKET, socket.SO_SNDTIMEO, struct.pack('ll', 2, 0))
            with desk.lock: c.sendall((json.dumps(dict(rows=desk.rows, about=desk.about(), chats=desk.chats())) + '\n').encode()); desk.eyes.append(c)
            for l in c.makefile('r', encoding='utf-8', errors='replace'):
                try: desk.do(json.loads(l))
                except Exception as e: print(f'{type(e).__name__}: {e}', file=sys.stderr)  # one odd line must not end the conversation
        except OSError: pass
        finally:
            with desk.lock: c in desk.eyes and desk.eyes.remove(c)
            c.close()
    while True: threading.Thread(target=one, args=(s.accept()[0],), daemon=True).start()


if __name__ == '__main__': os.umask(0o027); serve(Desk())
