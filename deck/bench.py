"""The uConsole's workbench: Flares, files, notes, code, other machines, drives, cables, captures, GitHub and voice. Pages for station.py, each a list of rows.
What is a program of its own (Firefox, the editor, a shell) opens in a window between the two bars; everything else is done here with the same four buttons."""
import json, os, re, shlex, shutil, socket, subprocess, threading, time
from pathlib import Path

import flares, link, wire
from kit import *

PI = Path(os.environ.get('HOME', '/home/pi')); TEXT = {'.md', '.txt', '.py', '.sh', '.c', '.h', '.cpp', '.hpp', '.js', '.ts', '.json', '.yaml', '.yml', '.toml', '.ini', '.conf', '.cfg', '.log', '.csv', '.xml', '.css', '.rs', '.go', '.java', '.sql', '.service', '.rules', '.dts', '.ino', '.lua', '.tex', '.env', ''}; WEB = {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.pdf', '.html', '.htm', '.mp3', '.ogg', '.mp4', '.webm', '.wav'}
TOOLS = [('Networks', [('trippy', 'Route to a machine', 'Every step on the way, and where it is slow', ['sudo', 'trip'], 'Name or address'), ('termshark', 'Packets', 'Look into a recording or a live connection', ['sudo', 'termshark', '-i'], ''), ('nethogs', 'Who uses the network', 'Program by program', ['sudo', 'nethogs'], None), ('wavemon', 'Wi-Fi signal', 'Strength and noise, live', ['sudo', 'wavemon'], None), ('speed', 'Internet speed', 'Down, up, and how late', ['speedtest-cli', '--secure'], None)]),
         ('This machine', [('btop', 'Monitor', 'Processor, memory, network, programs', ['btop'], None), ('iotop', 'Who uses the card', 'Program by program', ['sudo', 'iotop-c'], None), ('ncdu', 'What takes up space', 'Folder by folder', ['ncdu', '/'], None), ('logs', 'Logs', 'What the system says, as it happens', ['journalctl', '-f', '-n', '200'], None)]),
         ('Rescue and secrets', [('testdisk', 'Lost partitions', 'Finds and mends them', ['sudo', 'testdisk'], None), ('photorec', 'Deleted files', 'Brings them back from a drive', ['sudo', 'photorec'], None), ('keepassxc', 'Passwords', 'A KeePass safe, opened with keepassxc-cli', ['bash', '-c', 'keepassxc-cli --help; exec bash'], None), ('python', 'Python', 'For a quick calculation or script', ['python3', '-q'], None)])]
kind_ = lambda o: dict(macOS='Mac', iOS='iPhone or iPad').get(o, o.capitalize()); HOST = re.compile(r'(?:([\w.-]+)@)?([\w][\w.:-]*?)(?::(\d{1,5}))?$'); fsize = lambda n: size(n) if n >= 1e6 else f'{n / 1e3:.0f} KB' if n >= 1000 else f'{n} B'


class Bench:
    clip, tested, taken, code, invite, qr_ = None, '', None, '', '', []; pick = dict(link=0, secs=1, keep=True); fresh_ = dict(title='', goal='', repo=None, public=None); calcs = []

    # --- windows
    def shell(self, title, *cmd, at=None, wait=False, id='astrid-tool'):
        """A program in a terminal of its own. If it ends badly, or `wait`, what it said stays until Enter."""
        self.window(id, 'foot', '--app-id', id, '--title', title, *(['--working-directory', str(at)] if at else []), 'sh', '-c', '"$@"; r=$?; [ $r = 0 ] && [ $0 = go ] || { printf "\\n%s\\nEnter closes this " "$([ $r = 0 ] || echo "It ended with $r")"; read _; }', 'wait' if wait else 'go', *map(str, cmd))
    def edit(self, p, line=0): self.shell(Path(p).name, 'micro', f'+{line or 1}', str(p), id='astrid-edit', at=Path(p).parent)
    def browse(self, url=''): self.window('firefox', 'web', 'show', *([url] if url else []))
    def see(self, p):
        """Opens a file with what fits it."""
        e = p.suffix.lower()
        if e in WEB: self.browse(p.resolve().as_uri())
        elif e in ('.pcap', '.pcapng'): self.shell(p.name, 'termshark', '-r', str(p))
        elif e in ('.img', '.iso') or p.name.endswith(('.img.xz', '.img.gz')): self.sub(self.burn, p)
        elif e in TEXT or b'\0' not in self.peek(p): self.edit(p)
        else: self.shell(p.name, 'sh', '-c', 'hexyl --color always -- "$1" | less -R', '_', str(p))
    @staticmethod
    def peek(p):
        try:
            with open(p, 'rb') as f: return f.read(2000)
        except OSError: return b''

    # --- Flares
    def flares_(self):
        if self.got.get('flares') is None: self.got['flares'] = self.count()
        return self.got['flares']
    def count(self):
        try: return flares.every()
        except OSError: return []
    def fresh(self, _=None): self.got['flares'] = self.count(); self.got.pop('git', None); self.turned.emit(); self.draw()
    def p_newflare(self):
        d = self.fresh_; s = link.settings(); who = s.get('github'); repo = (s.get('flare_repo', True) if d['repo'] is None else d['repo']) and bool(who); public = s.get('flare_public', False) if d['public'] is None else d['public']; self.note_ = 'A project with tasks that Astrid can do'
        put = lambda k: lambda t: d.__setitem__(k, plain(t)); yield R('title', d['title'] or 'Give it a name', 'Name', tint=GOLD, ok=lambda: self.want('What is it called?', put('title'), d['title']), does='Write'); yield R('goal', d['goal'] or 'What should come out of it?', 'Goal', tint=GOLD if d['goal'] else FOG, ok=lambda: self.want('What should come out of it?', put('goal'), d['goal'], hint='Astrid makes tasks from this if you ask for it'), does='Write')
        yield head('On GitHub'); yield R('repo', 'With a repository of its own', f'Made at once, at github.com/{who}' if who else 'Sign in to GitHub first', kind='switch', on=bool(repo), ok=(lambda: d.__setitem__('repo', not repo)) if who else lambda: self.open('github'), does='Change' if who else 'Sign in')
        if repo: yield R('public', 'Everyone can see it' if public else 'Only you can see it', 'Public' if public else 'Private', kind='switch', on=not public, ok=lambda: d.__setitem__('public', not public) if public or self.certain('public', 'show it to everyone') else None, does='Change')
        def make(plan=False):
            if not d['title']: return self.say_('It needs a name')
            t, g = d['title'], d['goal']; Bench.fresh_ = dict(title='', goal='', repo=None, public=None)
            def done(r):
                if isinstance(r, str): return self.say_(r)
                self.fresh(); self.show_flare(r[0]); r[1] and self.say_('The repository was not made: ' + r[1]); plan and self.plan(flares.one(r[0]))
            self.job('make', lambda: flares.new(t, g, who=s.get('github') and (s['github'], s['github_mail']), repo=repo, public=public), done)
        yield head('Go'); yield R('go', 'Making it' if 'make' in self.busy else 'Start', 'A folder on this device' + (', and its repository' if repo else ''), tint=GOOD, ok=make, does='Start'); yield R('plan', 'Start, and let Astrid plan the tasks', 'From name and goal', tint=GOLD, ok=lambda: make(True), does='Start')
    def show_flare(self, name): l = [f['id'] for f in self.flares_() if f['flare']]; self.go_to('flares', l.index(name) + 1 if name in l else 0)
    def asked_flare(self, l, told):
        """From the shell: `flare new`. As when it is made by hand, with what the settings say about repositories."""
        try: d = json.loads(l); t, g = plain(d['title'])[:80], plain(d.get('goal', ''))[:600]; assert t
        except (ValueError, KeyError, AssertionError, TypeError): return told('It needs a title')
        s = link.settings(); who = s.get('github')
        def done(r):
            if isinstance(r, str): return told(r)
            self.fresh(); told(f'Made {r[0]} in {flares.HOME / r[0]}' + (f'. Its repository was not made: {r[1]}' if r[1] else f', with the repository {flares.one(r[0])["repo"]}' if who and s.get('flare_repo', True) else ''))
        self.job('make', lambda: flares.new(t, g, who=who and (who, s['github_mail']), repo=bool(who and s.get('flare_repo', True)), public=s.get('flare_public', False)), done)
    def about_flare(self, f): return f'The Flare “{f["title"]}” is in /astrid/flares/{f["id"]}' + (f' (goal: {f["goal"]})' if f['goal'] else '') + '. '
    def plan(self, f): self.hand(self.about_flare(f) + f'Look at what is there, then plan it: add the tasks it needs, three to eight, each something you can do and check, with `flare add {f["id"]} TASK`. Do not start on them yet.')
    def hand(self, text): self.tell(do='new'); self.open('astrid'); self.send(text)
    def do_task(self, f, i): t = f['tasks'][i]; self.hand(self.about_flare(f) + f'Do its task {i + 1}: {t["text"]}' + (f' (note: {t["note"]})' if t['note'] else '') + f' Work in that folder, and keep results there as files. When it is really done and checked, note it with `flare done {f["id"]} {i + 1} WHAT CAME OUT`. If you cannot finish it, say what is missing.')
    def p_flare(self, name=None):
        l = [f for f in self.flares_() if f['flare']]; f = next((q for q in l if q['id'] == name), None) or (l[self.at['flares'] - 1] if 0 < self.at['flares'] <= len(l) else None)
        if not f: yield say('This Flare is gone'); return
        n = f['id']; d = flares.HOME / n; self.title_ = f['title']; self.note_ = f'{f["done"]} of {len(f["tasks"])} done' if f['tasks'] else ''
        if f['goal']: yield say(f['goal'])
        def mark(i): flares.change(n, lambda l: l[i].__setitem__('done', not l[i]['done'])); self.fresh()
        for i, t in enumerate(f['tasks']): yield R(f'task {i}', t['text'], t['note'], 'done' if t['done'] else '', GOOD if t['done'] else GOLD, ok=lambda i=i: self.do_task(f, i), does='Let Astrid do it', x=('Not done' if t['done'] else 'Done', lambda i=i: mark(i)), ask=self.about_flare(f) + f'About its task {i + 1}, {t["text"]}: ')
        yield R('add', 'Add a task', tint=FOG, ok=lambda: self.want('What is to be done?', lambda t: plain(t) and (flares.change(n, lambda l: l.append(dict(text=plain(t), done=False, note=''))), self.fresh())), does='Write'); left = [i for i, t in enumerate(f['tasks']) if not t['done']]
        if left: yield R('all', f'Do all {len(left)} open tasks' if len(left) > 1 else 'Do the open task', 'One after the other; it asks before it changes something', tint=GOLD, ok=lambda: self.hand(self.about_flare(f) + f'Do its open tasks one after the other. See them with `flare show {n}`. Work in that folder, keep results there as files, and note each with `flare done {n} NUMBER WHAT CAME OUT` once it is done and checked.'), does='Start')
        yield R('plan', 'Let Astrid plan it', 'It adds the tasks that are missing', tint=GOLD, ok=lambda: self.plan(f), does='Start'); yield head('Its folder'); yield R('files', 'Files', str(d), ok=lambda: self.sub(self.folder, d)); yield R('code', 'Work on it', 'Changes, search, a shell', ok=lambda: self.sub(self.project, n))
        if f['repo']: yield R('repo', f['repo'], 'Its repository', tint=GOOD, ok=lambda: self.browse(f'https://github.com/{f["repo"]}'), does='Show', x=('Send now', lambda: self.save(n)))
        else: yield R('repo', 'Make a repository', 'Private. Make it public in the row below', ok=lambda: self.online(n, False), does='Make'); yield R('repop', 'Make a public repository', 'Everyone can see it', ok=lambda: self.certain('public ' + n, 'show it to everyone') and self.online(n, True), does='Make')
        yield R('drop', 'Take it off this device', 'What is on GitHub stays there' if f['repo'] else 'It is only here: this deletes it', tint=BAD, ok=lambda: self.certain('drop ' + n, 'delete the folder and everything in it') and (flares.drop(n), self.at.__setitem__('flares', 0), setattr(self, 'in_', False), self.fresh()), does='Delete')
    def online(self, n, public): self.job('make', lambda: flares.online(n, public), lambda r: (self.say_(r if '/' not in r or ' ' in r else f'Made {r}'), self.fresh()))
    def save(self, n, what=''): self.job('save', lambda: flares.save(n, what), lambda r: (self.say_(r if isinstance(r, str) else 'Sent to GitHub' if flares.one(n)['repo'] else 'Saved'), self.fresh()))
    def keep_flares(self):
        """After Astrid has worked: what changed in the Flares becomes a commit, and goes to GitHub where there is a place for it."""
        if DEMO: return
        def go():
            bad = []
            for f in flares.every():
                if f['flare']:
                    try: flares.save(f['id'], push=link.settings().get('flare_push', True))
                    except flares.Trouble as e: bad.append(f'{f["title"]}: {e}')
            return bad
        self.job('keep', go, lambda r: (self.fresh(), r and self.say_(r if isinstance(r, str) else r[0])))

    # --- files
    def p_files(self):
        self.note_ = 'X on a file: copy, move, rename, delete'; self.got['places'] = self.got.get('places') or []; 'drives' in self.got or self.job('drives', self.drives)
        for n, p, s in (('Home', PI, 'Yours'), ('Flares', flares.HOME, 'Projects and notes'), ('Lab', Path('/astrid/lab'), 'What Astrid works on'), ('Collected', Path('/astrid/own'), 'What the radios of this device heard'), ('Recordings', wire.RAW, 'Packets, only on this device'), ('Everything', Path('/'), 'The whole system')):
            if DEMO or p.is_dir(): yield R(str(p), n, s, tint=GOLD, ok=lambda p=p: self.sub(self.folder, p))
        l = [q for q in self.got.get('drives') or [] if isinstance(q, dict) and q['usb']]; yield head('Plugged in'); yield from self.parts(l)
        if not l: yield say('USB sticks and drives show up here, and under Lab, Drives.')
    def folder(self, d):
        self.title_ = d.name or '/'; self.note_ = str(d.parent) if d.name else ''; c = Bench.clip
        if c: yield R('paste', f'{"Move" if c[1] else "Copy"} {c[0].name} here', tint=GOOD, ok=lambda: self.paste(d), does='Do it', x=('Forget', lambda: setattr(Bench, 'clip', None)))
        try: l = sorted(os.scandir(d), key=lambda e: (not e.is_dir(), e.name.startswith('.'), e.name.lower()))
        except OSError as e: yield say('This folder is closed to you' if isinstance(e, PermissionError) else 'It is gone'); return
        for e in l[:800]:
            p = Path(e.path)
            try: s = e.stat(); dir = e.is_dir()
            except OSError: continue
            yield R(p, plain(e.name), time.strftime('%b %-d %Y, %-I:%M %p', time.localtime(s.st_mtime)), '' if dir else fsize(s.st_size), GOLD if dir else WIFI if p.suffix.lower() in WEB else FOG, ok=lambda p=p, dir=dir: self.sub(self.folder, p) if dir else self.see(p), x=('More', lambda p=p: self.sub(self.file, p)), ask=f'About the {"folder" if dir else "file"} {p}: ')
        if len(l) > 800: yield say(f'{len(l) - 800:,} more. A shell shows them all.')
        yield head('Here'); yield R('+file', 'New file', ok=lambda: self.want('Its name', lambda t: self.touch(d, t)), does='Make'); yield R('+dir', 'New folder', ok=lambda: self.want('Its name', lambda t: self.touch(d, t, True)), does='Make'); yield R('sh', 'A shell here', ok=lambda: self.shell(str(d), 'bash', at=d)); yield R('find', 'Find in these files', ok=lambda: self.want('What are you looking for?', lambda t: t and self.sub(self.hits, d, t)), does='Search')
    def touch(self, d, t, dir=False):
        t = plain(t)
        if not t or '/' in t or t in ('.', '..'): return
        try: (d / t).mkdir() if dir else (d / t).touch(exist_ok=False); dir or self.edit(d / t)
        except OSError as e: self.say_(e.strerror)
    def file(self, p):
        self.title_ = plain(p.name); f = lambda c: lambda: (setattr(Bench, 'clip', c), self.say_('Now open the folder where it should go'), self.leave()); mine = str(p).startswith((str(PI), str(flares.HOME), '/run/media', '/astrid/lab')); yield R('open', 'Open', str(p), ok=lambda: self.sub(self.folder, p) if p.is_dir() else self.see(p))
        yield R('edit', 'Open as text', ok=lambda: self.edit(p)); yield R('copy', 'Copy', ok=f((p, False)), does='Copy'); yield R('move', 'Move', ok=f((p, True)), does='Move'); yield R('name', 'Rename', ok=lambda: self.want('New name', lambda t: self.rename(p, t), p.name), does='Write')
        yield R('what', 'What is it?', self.got.get(f'file {p}', ''), ok=lambda: self.job(f'file {p}', lambda: plain(run('file', '-b', str(p)))[:200]), does='Look'); yield R('meta', 'What it says about itself', 'Where and with what a picture or document was made', ok=lambda: self.shell(p.name, 'sh', '-c', 'exiftool -- "$1" | less', '_', p)); yield R('sum', 'Checksum', self.got.get(f'sum {p}', 'SHA-256'), ok=lambda: self.job(f'sum {p}', lambda: run('sha256sum', '-b', str(p), wait=600).split(' ')[0].lstrip('\\')), does='Work out')
        if p.suffix in ('.zip', '.gz', '.xz', '.tgz', '.tar', '.bz2', '.zst'): yield R('unpack', 'Unpack beside it', ok=lambda: self.job('unpack', lambda: self.unpack(p), lambda r: self.say_(r or 'Unpacked')), does='Unpack')
        if p.is_file(): yield R('flash', 'Write it onto a USB drive', 'For card and system images', ok=lambda: self.sub(self.burn, p))
        yield R('trash', 'Delete', 'Into the trash' if mine else 'This is a file of the system', tint=BAD, ok=lambda: self.certain(f'trash {p}', f'delete {p.name[:40]}') and self.job('trash', lambda: subprocess.run(['trash-put', '--', str(p)], capture_output=True, text=True, stdin=subprocess.DEVNULL).returncode, lambda r: (self.say_('In the trash' if r == 0 else 'It could not be put into the trash. Nothing was deleted'), r == 0 and self.leave())), does='Delete')
    def unpack(self, p):
        d = p.with_name(re.sub(r'(\.tar)?\.\w+$', '', p.name) or 'unpacked')
        if d.exists(): return f'{d.name} is there already'
        d.mkdir(); r = subprocess.run(['unzip', '-q', str(p), '-d', str(d)] if p.suffix == '.zip' else ['tar', '-xf', str(p), '-C', str(d), '--no-same-owner'], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=900); return plain(r.stderr)[-150:] if r.returncode else ''
    def rename(self, p, t):
        t = plain(t)
        if not t or '/' in t: return
        if (p.parent / t).exists(): return self.say_('That name is taken')
        try: p.rename(p.parent / t); self.leave()
        except OSError as e: self.say_(e.strerror)
    def paste(self, d):
        p, move = Bench.clip; to = d / p.name
        if to.exists(): return self.say_('There is something of that name here already')
        Bench.clip = None; self.say_('Working on it'); self.job('paste', lambda: (shutil.move(p, to) if move else shutil.copytree(p, to, symlinks=True) if p.is_dir() else shutil.copy2(p, to)) and '', lambda r: (self.say_(plain(r)[:160] if r else 'Done'), self.draw()))
    def hits(self, d, t):
        self.title_ = t; k = f'hits {d} {t}'
        if k not in self.got and k not in self.busy: self.job(k, lambda: run('rg', '-n', '--no-heading', '--color', 'never', '-S', '-F', '-m', '20', '--max-columns', '200', '--', t, str(d), wait=60).splitlines()[:300])
        l = self.got.get(k); self.note_ = 'Searching' if l is None else many(len(l), 'line', 'lines')
        for i, q in enumerate(l or []):
            if m := re.match(r'(.+?):(\d+):(.*)', q): yield R(i, plain(m[3])[:160] or '(empty)', f'{os.path.relpath(m[1], d)}, line {m[2]}', ok=lambda m=m: self.edit(m[1], int(m[2])))
        if l == []: yield say('Nothing found')

    # --- drives
    @staticmethod
    def drives():
        out = []
        for d in json.loads(run('lsblk', '-J', '-b', '-o', 'NAME,PATH,SIZE,TYPE,FSTYPE,LABEL,MOUNTPOINTS,TRAN,MODEL,RO') or '{}').get('blockdevices', []):
            if d['type'] in ('disk', 'rom') and d['size'] and not d['name'].startswith(('zram', 'loop', 'ram')) and 'boot' not in d['name']: parts = d.get('children') or [d]; out.append(dict(path=d['path'], name=plain(d.get('model') or '') or ('Memory card' if d['name'].startswith('mmc') else 'Drive'), size=d['size'], usb=d.get('tran') == 'usb', parts=[dict(path=p['path'], size=p['size'], fs=p.get('fstype') or '', label=plain(p.get('label') or ''), at=next((m for m in p.get('mountpoints') or [] if m), '')) for p in parts]))
        return out
    def parts(self, l):
        for d in l:
            for p in d['parts']: at = p['at']; yield R(p['path'], p['label'] or d['name'], ', '.join(filter(None, (p['path'], p['fs'] or 'no file system', f'open at {at}' if at else ''))), size(p['size']), GOOD if at else FOG, ok=(lambda at=at: self.sub(self.folder, Path(at))) if at else (lambda p=p: self.mount(p)) if p['fs'] else None, does='Open', x=('Take out', lambda p=p: self.job('mount', lambda: run('sudo', '-n', 'umount', p['path'], wait=120), lambda r: (self.say_(plain(r) or 'You can pull it out'), self.job('drives', self.drives)))) if at and d['usb'] else None, ask=f'About the drive {p["path"]} ({p["fs"]}, {size(p["size"])}): ')
    def mount(self, p):
        name = re.sub(r'[^\w-]', '', p['label']) or Path(p['path']).name; at = Path('/run/media/pi') / name
        def go(): return run('sudo', '-n', 'install', '-d', '-m', '755', str(at)) + run('sudo', '-n', 'mount', '-o', 'nosuid,nodev' + (',uid=1000,gid=1000,umask=022' if p['fs'] in ('vfat', 'exfat', 'ntfs') else ''), *(['-t', 'ntfs3'] if p['fs'] == 'ntfs' else []), p['path'], str(at), wait=60)
        self.job('mount', go, lambda r: self.say_(plain(r)[-160:]) if r else (self.sub(self.folder, at), self.job('drives', self.drives), self.draw()))
    def p_drives(self):
        l = self.got.get('drives'); self.px = ('Look again', lambda: self.job('drives', self.drives)); l is None and self.job('drives', self.drives)
        for d in l or []:
            if isinstance(d, str): continue
            yield head(f'{d["name"]}, {size(d["size"])}'); yield from self.parts([d]); yield R('smart ' + d['path'], 'Its health', plain(self.got.get('smart ' + d['path'], '')) or 'What the drive says about itself', ok=lambda d=d: self.job('smart ' + d['path'], lambda: self.smart(d['path'])), does='Ask', ask=f'How healthy is the drive {d["path"]}? ')
        if l == []: yield say('No drives')
        yield say('USB drives open here with all rights that are yours, and nothing on them starts by itself. Ask Astrid before you repair one: a copy first, then the repair.')
    @staticmethod
    def smart(p):
        try: d = json.loads(run('sudo', '-n', 'smartctl', '-a', '-j', p, wait=40)); t = d.get('temperature', {}).get('current'); h = d.get('power_on_time', {}).get('hours'); ok = d.get('smart_status', {}).get('passed'); return ', '.join(filter(None, ('Healthy' if ok else 'FAILING: copy it now' if ok is False else 'It says nothing about its health', f'{h:,} hours on' if h else '', f'{t} °C' if t else '')))
        except (ValueError, AttributeError): return 'It says nothing about its health'
    def burn(self, p):
        self.title_ = f'Write {plain(p.name)[:40]}'; l = self.got.get('drives'); l is None and self.job('drives', self.drives); self.px = ('Look again', lambda: self.job('drives', self.drives)); u = [d for d in l or [] if isinstance(d, dict) and d['usb']]; yield say('Everything on the drive you choose is erased. Only USB drives are listed.')
        for d in u: yield R(d['path'], d['name'], d['path'] + ''.join(f', {q["label"]}' for q in d['parts'] if q['label']), size(d['size']), BAD, ok=lambda d=d: self.certain('burn ' + d['path'], f'erase {d["name"]} ({size(d["size"])})') and self.shell('Write to ' + d['path'], 'sudo', 'sh', '-c', 'case $1 in *.xz) c="xz -dc";; *.gz) c="gzip -dc";; *) c=cat;; esac; for p in $2*; do umount "$p" 2>/dev/null; done; [ "$(lsblk -dno TRAN "$2")" = usb ] || { echo "$2 is not a USB drive"; exit 1; }; echo "Writing. Do not pull it out"; $c "$1" | dd of="$2" bs=4M iflag=fullblock conv=fsync status=progress && echo Checking && blockdev --flushbufs "$2" && $c "$1" | cmp - "$2" 2>&1 | grep -v "EOF on" | grep . && { echo "It came back different: the drive is bad"; exit 1; }; echo "Every byte is right"', '_', p, d['path'], wait=True), does='Erase and write')
        if l is not None and not u: yield say('No USB drive is plugged in.')

    # --- notes
    def noted(self): r = link.settings().get('default_repo'); d = flares.HOME / r.split('/')[1] / 'notes' if r and (flares.HOME / r.split('/')[1]).is_dir() else flares.HOME / 'notes'; return d
    def p_notes(self):
        d = self.noted(); l = sorted(d.glob('*.md'), key=lambda p: -p.stat().st_mtime) if d.is_dir() else []; self.note_ = many(len(l), 'note', 'notes'); yield R('new', 'New note', 'The first line becomes its name', tint=GOLD, ok=lambda: self.want('What is it about?', self.jot), does='Write')
        for p in l: t = flares.read(p); b = [plain(q.lstrip('# ')) for q in t.splitlines() if q.strip()]; yield R(p.name, b[0][:90] if b else p.stem, ' '.join(b[1:])[:120], ago(int(time.time() - p.stat().st_mtime)), ok=lambda p=p: self.edit(p), x=('More', lambda p=p: self.sub(self.file, p)), ask=f'About my note {p}: ')
        r = link.settings().get('default_repo'); yield say(f'They are in {d}, and go to {r} with every change.' if r else f'They are in {d}. Choose a repository for them under System, GitHub, and they are kept there too.')
    def jot(self, t):
        if not plain(t): return
        d = self.noted(); d.mkdir(parents=True, exist_ok=True); p = d / f'{time.strftime("%Y-%m-%d")}-{flares.slug(t)}.md'; p.exists() or p.write_text(f'# {plain(t)}\n\n'); self.edit(p, 3)
    def keep_notes(self):
        r = link.settings().get('default_repo')
        if r and (flares.HOME / r.split('/')[1]).is_dir(): self.job('keep notes', lambda: flares.save(r.split('/')[1], 'Notes') and '', lambda e: e and self.say_(e))

    # --- code
    def p_code(self):
        l = self.flares_(); self.note_ = many(len(l), 'project', 'projects'); yield R('get', 'Get one from GitHub', 'One of your repositories, or any public one', tint=GOLD, ok=lambda: self.sub(self.clone), does='Choose')
        for f in l: yield R(f['id'], f['title'], f['repo'] or f'/astrid/flares/{f["id"]}', 'Flare' if f['flare'] else '', GOOD if f['repo'] else FOG, ok=lambda f=f: self.sub(self.project, f['id']), ask=f'About the project in /astrid/flares/{f["id"]}: ')
        if not l: yield say('Projects are the folders in /astrid/flares: your Flares, and what you get from GitHub.')
    def clone(self):
        self.title_ = 'Get a project'; l = self.got.get('repos'); who = link.settings().get('github'); l is None and who and self.job('repos', self.repos); get = lambda r: (self.say_('Getting it'), self.job('clone', lambda: flares.fetch(r), lambda n: (self.say_(n if ' ' in n else f'{n} is here'), self.fresh(), ' ' in n or self.sub(self.project, n), self.draw())))
        yield R('any', 'Another repository', 'By its name, such as torvalds/linux', tint=GOLD, ok=lambda: self.want('Owner and name', lambda t: t and get(re.sub(r'^https://github\.com/|(\.git)?/?$', '', plain(t))), hint='owner/name'), does='Write')
        for r in l if isinstance(l, list) else []: yield R(r['name'], r['name'].split('/')[-1], r['about'], 'private' if r['private'] else 'public', GOOD, ok=lambda r=r: get(r['name']), does='Get')
        if not who: yield R('sign', 'Sign in to see yours', ok=lambda: self.open('github'), does='Sign in')
    @staticmethod
    def repos(): return [dict(name=r['nameWithOwner'], about=plain(r.get('description') or '')[:100], private=r['isPrivate']) for r in json.loads(flares.run('gh', 'repo', 'list', '--limit', '200', '--json', 'nameWithOwner,description,isPrivate', wait=40))]
    def project(self, n):
        d = flares.HOME / n; k = f'git {n}'
        try: f = flares.one(n)
        except flares.Trouble: yield say('It is gone'); return
        def look(): g = lambda *a: flares.git(d, *a, ok=True); return dict(branch=g('branch', '--show-current').strip(), changes=[l for l in g('status', '--porcelain', '--ignore-submodules=all').splitlines() if l][:60], log=[q.split('\x1f') for q in g('log', '-8', '--format=%h%x1f%s%x1f%cr').splitlines()])
        if self.got.get('git', {}).get(k) is None: self.got.setdefault('git', {})[k] = {}; self.job(k, look, lambda r: self.got.setdefault('git', {}).__setitem__(k, r if isinstance(r, dict) else {}))
        g = self.got['git'][k]; self.title_ = f['title']; self.note_ = g.get('branch', ''); self.px = ('Look again', lambda: self.got.pop('git', None)); c = g.get('changes', []); yield R('files', 'Files', str(d), tint=GOLD, ok=lambda: self.sub(self.folder, d)); yield R('find', 'Find in it', ok=lambda: self.want('What are you looking for?', lambda t: t and self.sub(self.hits, d, t)), does='Search'); yield R('sh', 'A shell in it', ok=lambda: self.shell(f['title'], 'bash', at=d)); yield R('ask', 'Ask Astrid about it', 'It can read and change the files here', tint=GOLD, ok=lambda: self.wonder(f'In the project /astrid/flares/{n}: '), does='Ask')
        yield head(many(len(c), 'change', 'changes') if c else 'No changes')
        for q in c[:20]: yield R('c ' + q, plain(q[3:]), dict(M='changed', A='new', D='deleted', R='renamed').get(q.strip()[0], 'new'), tint=GOOD if q.strip()[0] in '?A' else BAD if 'D' in q[:2] else GOLD, ok=lambda q=q: self.shell(q[3:], 'sh', '-c', 'git -c core.fsmonitor=false diff --color=always HEAD -- "$1" | less -R', '_', q[3:].strip('"'), at=d) if '?' not in q[:2] else self.see(d / q[3:].strip('"')), does='Show')
        if c: yield R('save', 'Save and send' if f['repo'] else 'Save', 'As one commit' + (f', to {f["repo"]}' if f['repo'] else ''), tint=GOOD, ok=lambda: self.want('What did you change?', lambda t: self.save(n, plain(t))), does='Write')
        elif f['repo']: yield R('sync', 'Get what is new', f['repo'], ok=lambda: self.save(n), does='Start')
        yield R('git', 'All of git', 'Branches, history, parts of changes: lazygit', ok=lambda: self.shell('git', 'lazygit', at=d))
        if g.get('log'): yield head('Before'); yield from (R('l ' + q[0], q[1], q[2], q[0]) for q in g['log'] if len(q) == 3)

    # --- other machines
    def book(self):
        out, h = [], None
        for l in word(PI / '.ssh/config').splitlines():
            w = l.strip().split(None, 1)
            if len(w) < 2: continue
            if w[0].lower() == 'host': h = dict(name=w[1].split()[0], host='', user='', mac='') if '*' not in w[1] else None; h and out.append(h)
            elif h: k = dict(hostname='host', user='user', port='port').get(w[0].lower()); k and h.__setitem__(k, w[1])
            if h and (m := re.match(r'#\s*mac\s+([\da-fA-F:]{17})', l.strip())): h['mac'] = m[1]
        return out
    def p_machines(self):
        l = self.book() if not DEMO else self.got.get('machines', []); self.note_ = many(len(l), 'machine', 'machines'); yield R('new', 'Add a machine', 'Its shell opens with one press then', tint=GOLD, ok=lambda: self.want('Who and where', self.enlist, hint='name@address, or name@address:port'), does='Write'); yield R('net', 'Find one in this network', ok=lambda: self.open('network'))
        for h in l: a = f'{h["user"]}@{h["host"]}' if h['user'] else h['host'] or h['name']; yield R(h['name'], h['name'], a + (f', port {h["port"]}' if h.get('port') else ''), tint=GOOD, ok=lambda h=h: self.shell(h['name'], 'ssh', h['name'], id='astrid-ssh'), does='Shell', x=('More', lambda h=h: self.sub(self.machine, h)), ask=f'About the machine {h["name"]} ({a}), which I reach with `ssh {h["name"]}`: ')
        yield from self.tailed(lambda q: lambda: self.reach(q), 'Shell')
        if not l: yield say('Servers, routers and boards that you reach over SSH. They are kept in ~/.ssh/config, so they work in the terminal too.')
    def enlist(self, t, name=''):
        m = HOST.fullmatch(plain(t))
        if not m or not m[1]: return self.say_('It looks like name@address')
        def put(name):
            name = re.sub(r'[^\w.-]', '-', plain(name)) or m[2]; p = PI / '.ssh/config'; p.parent.mkdir(mode=0o700, exist_ok=True)
            if name in [h['name'] for h in self.book()]: return self.say_('That name is taken')
            with open(os.open(p, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), 'a') as f: f.write(f'\nHost {name}\n  HostName {m[2]}\n  User {m[1]}\n' + (f'  Port {m[3]}\n' if m[3] else ''))
        if name: put(name); return True
        QTimer.singleShot(0, lambda: self.want('What do you call it?', put, m[2]))
    def machine(self, h):
        self.title_ = n = h['name']; yield R('sh', 'Shell', ok=lambda: self.shell(n, 'ssh', n, id='astrid-ssh')); yield R('mosh', 'Shell for bad connections', 'mosh: it survives gaps and changes of network. The other side needs it too', ok=lambda: self.shell(n, 'mosh', n, id='astrid-ssh')); yield R('files', 'Its files', 'As a folder on this device', ok=lambda: self.shell(n, 'sh', '-c', 'mkdir -p "$HOME/$1" && sshfs -o reconnect "$1": "$HOME/$1" && echo "They are in ~/$1"', '_', n, wait=True)); yield R('key', 'No more passwords', 'Puts this device\'s key there', ok=lambda: self.shell(n, 'sh', '-c', '[ -e ~/.ssh/id_ed25519 ] || ssh-keygen -q -t ed25519 -N "" -f ~/.ssh/id_ed25519; ssh-copy-id -i ~/.ssh/id_ed25519.pub "$1"', '_', n, wait=True), does='Send'); yield R('check', 'Check it', 'Is it there, and what does it answer?', ok=lambda: self.sub(self.checkup, h['host'] or n), does='Start')
        yield R('wake', 'Wake it up', h['mac'] or 'Over the network, by its hardware address', ok=lambda: self.job('wake', lambda: run('wakeonlan', h['mac']), lambda r: self.say_('Sent')) if h['mac'] else self.want('Its hardware address', lambda t: re.fullmatch(r'([\da-fA-F]{2}:){5}[\da-fA-F]{2}', t.strip()) and self.note_mac(n, t.strip()), hint='Such as 02:11:22:33:44:55'), does='Wake' if h['mac'] else 'Enter')
        yield R('drop', 'Take it off the list', tint=BAD, ok=lambda: self.certain('host ' + n, f'forget {n}') and (self.rewrite(n, None), self.leave()), does='Forget')
    def rewrite(self, name, line):
        """One machine's part of ~/.ssh/config: gone, or with one more line."""
        p = PI / '.ssh/config'; b = re.split(r'(?m)^(?=Host )', p.read_text()); p.write_text(''.join(q if not re.match(rf'Host {re.escape(name)}\s', q) else '' if line is None else q.rstrip('\n') + f'\n  {line}\n\n' for q in b))
    def note_mac(self, n, mac): self.rewrite(n, f'# mac {mac}'); self.say_('Noted. Open the machine again to wake it'); self.leave()
    def p_remote(self):
        l = link.settings().get('screens', []); yield R('new', 'Connect to a screen', 'Windows (RDP), or VNC', tint=GOLD, ok=lambda: self.want('Where', self.screen_, hint='rdp://name@address or vnc://address'), does='Write')
        for u in l: yield R(u, u.split('://')[1], dict(rdp='Windows remote desktop', vnc='VNC').get(u.split(':')[0]), tint=GOOD, ok=lambda u=u: self.screen_(u), does='Connect', x=('Forget', lambda u=u: link.settings(screens=[q for q in l if q != u])))
        yield from self.tailed(lambda q: lambda: self.want('As which user?', lambda t: self.screen_('rdp://' + (plain(t) + '@' if plain(t) else '') + q['host'])) if q['os'] == 'windows' else self.screen_('vnc://' + q['host']), 'Connect', lambda q: q['os'] in ('windows', 'macOS', 'linux')); yield R('all', 'All of Remmina', 'Saved connections and settings', ok=lambda: self.window('org.remmina.Remmina', 'remmina')); yield say('B leaves the other machine\'s screen, which goes on. For a server without a screen use Machines.')
    # --- Tailscale: your own machines, wherever they are
    @staticmethod
    def tail():
        """How this device stands in your tailnet, and who else is in it."""
        if not shutil.which('tailscale'): return dict(state='gone', peers=[])
        try: d = json.loads(run('tailscale', 'status', '--json', wait=10))
        except ValueError: return dict(state='off', peers=[])
        name = lambda p: plain(p.get('DNSName', '')).rstrip('.'); one = lambda p: dict(name=name(p).split('.')[0] or plain(p.get('HostName', '')), host=name(p) or (p.get('TailscaleIPs') or [''])[0], ip=(p.get('TailscaleIPs') or [''])[0], os=plain(p.get('OS', '')), on=bool(p.get('Online')), way=bool(p.get('ExitNodeOption')), out=bool(p.get('ExitNode')), shell=bool(p.get('sshHostKeys')))
        try: s = json.loads(run('tailscale', 'debug', 'prefs', wait=10))
        except ValueError: s = {}
        return dict(state=dict(Running='on', NeedsLogin='new', NoState='off', Stopped='off').get(d.get('BackendState'), 'wait'), me=one(d.get('Self') or {}), peers=sorted(map(one, (d.get('Peer') or {}).values()), key=lambda p: (not p['on'], p['name'])), routes=bool(s.get('RouteAll')), shell=bool(s.get('RunSSH')), said=[plain(h)[:200] for h in d.get('Health') or []])
    def tailing(self, fresh=False):
        if fresh or 'tail' not in self.got: self.job('tail', self.tail)
        t = self.got.get('tail'); return t if isinstance(t, dict) else dict(state='wait', peers=[])
    def tailed(self, f, does, which=lambda q: q['os'] not in ('android', 'iOS', 'tvOS')):
        """The machines of your tailnet as rows, on every page that connects to something."""
        t = self.tailing(self.ticks % 10 == 0); l = [q for q in t['peers'] if which(q)] if t['state'] == 'on' else []
        if l: yield head('Over Tailscale'); yield from (R('t ' + q['host'], q['name'], ', '.join(filter(None, (kind_(q['os']), '' if q['on'] else 'not online'))), tint=GOOD if q['on'] else FOG, ok=f(q), does=does, x=('More', lambda q=q: self.sub(self.peer, q)), ask=f'About my machine {q["name"]} ({q["os"]}), which I reach over Tailscale as {q["host"]}: ') for q in l)
        elif t['state'] in ('new', 'off'): yield R('tail', 'Reach your machines from anywhere', 'Tailscale: sign in with your phone', tint=FOG, ok=lambda: self.open('tailscale'), does='Set up')
    def known(self, q): return next((h for h in self.book() if h['host'] == q['host']), None)
    def reach(self, q, then=None):
        """A shell there. It asks once as whom, and from then on the machine is in ~/.ssh/config like the others."""
        then = then or (lambda h: self.shell(h['name'], 'ssh', h['name'], id='astrid-ssh')); h = self.known(q)
        if h: return then(h)
        def put(t):
            names = [b['name'] for b in self.book()]
            if plain(t) and self.enlist(f'{plain(t)}@{q["host"]}', q['name'] if q['name'] not in names else q['host']): h = self.known(q); h and then(h)
        self.want(f'As which user on {q["name"]}?', put)
    def peer(self, q):
        self.title_ = n = q['name']; self.note_ = q['ip']; yield R('sh', 'Shell', 'It lets you in without a password' if q['shell'] else 'Over SSH', tint=GOOD if q['on'] else FOG, ok=lambda: self.reach(q)); yield R('rdp', 'Its screen, over RDP', 'Windows, or a Linux with xrdp', ok=lambda: self.want('As which user?', lambda t: self.screen_('rdp://' + (plain(t) + '@' if plain(t) else '') + q['host'])), does='Connect'); yield R('vnc', 'Its screen, over VNC', 'On a Mac: System Settings, General, Sharing, Screen Sharing', ok=lambda: self.screen_('vnc://' + q['host']), does='Connect')
        yield R('web', 'A web page on it', ok=lambda: self.want('Which port?', lambda t: t.strip().isdigit() and self.browse(f'http://{q["host"]}:{t.strip()}'), '80'), does='Write'); yield R('more', 'Its files, a key, and more', ok=lambda: self.reach(q, lambda h: (self.sub(self.machine, h), self.draw()))); yield R('check', 'Check it', 'Is it there, and what does it answer?', ok=lambda: self.sub(self.checkup, q['host']), does='Start')
        k = f'way {q["host"]}'; yield R('way', self.got.get(k) or 'How it is reached', 'Straight, or through a relay of Tailscale', ok=lambda: self.job(k, lambda: plain((run('tailscale', 'ping', '-c', '3', '--timeout', '4s', q['ip'], wait=20).splitlines() or ['No answer'])[-1])[:90]), does='Ask')
    def p_tailscale(self):
        t = self.tailing(self.ticks % 3 == 0); s = t['state']; me = t.get('me') or {}; peers = t['peers']; set_ = lambda *a: self.job('tail set', lambda: run('tailscale', *a, wait=30), lambda r: (r and self.say_(plain(r)[:160]), self.tailing(True)))
        if self.invite: self.title_ = 'Scan this with your phone'; self.note_ = 'Waiting for your phone'; self.qr_ = self.got.get('qr', []); yield say('The camera of your phone opens Tailscale. Sign in there if it asks, and allow this device. If you have no account yet, you can make one on that page.'); yield R('url', self.invite.split('//')[-1], 'The same address, by hand', tint=GOLD); yield R('stop', 'Cancel', ok=self.uninvite, does='Cancel'); return
        if s == 'gone': yield say('Tailscale is not on this device.'); return
        if s == 'wait': yield say('Looking'); return
        if s != 'on':
            yield R('sign', 'Asking Tailscale' if 'invite' in self.busy else 'Turn it on' if me.get('name') and s == 'off' else 'Sign in with your phone', 'Scan a code with its camera, and allow it there. Nothing is typed here', tint=GOLD, ok=self.join_tail, does='Start'); yield say('Tailscale joins your own machines into one private network, wherever they are: at home, in a rack, behind somebody else\'s router. You reach their shells, screens and web pages from here, and nobody else does. It is off until you sign in.'); return
        yield R('on', me['name'], me['ip'], kind='switch', on=True, tint=GOOD, ok=lambda: set_('down'), does='Off'); yield from map(say, t.get('said', [])[:2]); yield head(many(len(peers), 'machine', 'machines'))
        for q in peers: yield R(q['host'], q['name'], ', '.join(filter(None, (kind_(q['os']), q['ip'], '' if q['on'] else 'not online'))), tint=GOOD if q['on'] else FOG, ok=lambda q=q: self.sub(self.peer, q), ask=f'About my machine {q["name"]} ({q["os"]}), which I reach over Tailscale as {q["host"]}: ')
        ways = [q for q in peers if q['way']]; yield head('Settings'); yield R('routes', 'Networks behind them', 'Machines without Tailscale, through one that shares its network', kind='switch', on=t.get('routes'), ok=lambda: set_('set', f'--accept-routes={str(not t.get("routes")).lower()}'), does='Change')
        for q in ways: yield R('way ' + q['host'], f'Go online through {q["name"]}', 'All of your traffic takes that way: useful in a strange Wi-Fi', kind='switch', on=q['out'], ok=lambda q=q: set_('set', '--exit-node=' + ('' if q['out'] else q['ip'])), does='Change')
        yield R('shell', 'My machines may open a shell here', 'Tailscale decides who. A key over SSH works without this', kind='switch', on=t.get('shell'), ok=lambda: (t.get('shell') or self.certain('tail shell', 'let your other machines in')) and set_('set', f'--ssh={str(not t.get("shell")).lower()}'), does='Change')
        yield R('drop', 'Fetch files that were sent here', 'Sent with Tailscale on your phone or computer. They go to Downloads', ok=lambda: self.job('drop', lambda: run('tailscale', 'file', 'get', '--conflict=rename', '--verbose', str(PI / 'Downloads'), wait=120), lambda r: self.say_(plain(r)[-120:] or 'Nothing was waiting')), does='Fetch'); yield R('leave', 'Sign out', 'Takes this device out of your network', tint=BAD, ok=lambda: self.certain('tail out', 'sign out') and self.job('tail set', lambda: [run('tailscale', 'logout', wait=30), run('sudo', '-n', 'systemctl', 'disable', '--now', 'tailscaled', wait=30)], lambda r: self.tailing(True)), does='Sign out')
    def join_tail(self):
        """Tailscale's own way in for a device without a keyboard: an address, as a code for the phone's camera."""
        def go():
            run('sudo', '-n', 'systemctl', 'enable', '--now', 'tailscaled', wait=40); p = self.inviting = subprocess.Popen(['sudo', '-n', 'tailscale', 'up', '--operator=pi', '--timeout=15m'], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True); said = ''
            for l in p.stdout:
                said = l if l.strip() else said
                if m := re.search(r'https://\S+', l): self.got['qr'] = square(m[0]); self.invite = m[0]; self.pressed.emit('drawn')
            self.invite = ''
            return '' if p.wait() == 0 else plain(said)[-140:] or 'It was not allowed'
        self.job('invite', go, lambda r: (setattr(self, 'invite', ''), self.say_(r or 'This device is in your network now'), self.tailing(True)))
    inviting = None
    def uninvite(self): self.inviting and self.inviting.poll() is None and subprocess.run(['sudo', '-n', 'pkill', '-P', str(self.inviting.pid)], stdin=subprocess.DEVNULL); self.invite = ''
    def screen_(self, u):
        u = plain(u); u = u if '://' in u else 'rdp://' + u
        if not re.fullmatch(r'(rdp|vnc)://([\w.\\-]+@)?[\w.:-]+', u): return self.say_('It looks like rdp://name@address')
        link.settings(screens=[u, *[q for q in link.settings().get('screens', []) if q != u]][:20]); self.window('org.remmina.Remmina', 'remmina', '-c', u)

    # --- a machine or a cable, looked over
    def p_check(self):
        l = link.settings().get('checked', []); yield R('new', 'Check a machine', 'Name, address or web site', tint=GOLD, ok=lambda: self.want('Which one?', lambda t: self.try_(t)), does='Write'); yield head('Checked before') if l else say('Is it there, how far away is it, what does its name lead to, until when is its certificate good, and what does it answer? Astrid can take it from there: press Y.')
        for h in l: yield R(h, h, ok=lambda h=h: self.try_(h), does='Check again')
    def try_(self, t):
        h = re.sub(r'^\w+://|[/:].*$', '', plain(t))
        if not re.fullmatch(r'[\w.-]+', h or ' '): return self.say_('That is not a name or address')
        link.settings(checked=[h, *[q for q in link.settings().get('checked', []) if q != h]][:20]); [self.got.pop(f'{k} {h}', None) for k in ('ping', 'name', 'way', 'cert', 'ports')]; self.sub(self.checkup, h); self.draw()
    def checkup(self, h):
        self.title_ = h; ask = f'I am checking the machine {h}. '
        def look(k, f): k = f'{k} {h}'; k in self.got or self.job(k, f); return self.got.get(k)
        p = look('ping', lambda: run('ping', '-c', '4', '-i', '0.3', '-W', '2', h, wait=15)); m = re.search(r'= [\d.]+/([\d.]+)/([\d.]+)', p or ''); yield R('ping', 'Asking' if p is None else f'There, after {float(m[1]):.0f} ms' if m else 'No answer to a ping', (re.search(r'(\d+% packet loss)', p or '') or [''])[0] or plain(p or '')[-80:], tint=GOOD if m else FOG if p is None else BAD, ask=ask)
        n = look('name', lambda: run('dig', '+short', '+time=2', '+tries=1', *(['-x', h] if re.fullmatch(r'[\d.]+', h) else [h]), wait=8)); yield R('name', ', '.join(plain(n).split()[:3]) or 'No name' if n is not None else 'Asking', 'What its name leads to', ask=ask); w = look('way', lambda: run('mtr', '-r', '-c', '2', '-n', '-4', h, wait=40)); s = re.findall(r'(?m)^ *\d+\.\|-- (\S+)', w or ''); yield R('way', many(len(s), 'step', 'steps') + ' away' if s else 'Following the way' if w is None else 'The way is unknown', '  '.join(s[:6]), ok=lambda: self.shell('Route', 'sudo', 'trip', h), does='Watch', ask=ask)
        c = look('cert', lambda: plain(run('sh', '-c', 'echo | timeout 8 openssl s_client -connect "$1:443" -servername "$1" 2>/dev/null | openssl x509 -noout -enddate -issuer 2>/dev/null', '_', h, wait=12))); e = re.search(r'notAfter=(\w+ +\d+ [\d:]+ \d+)', c or ''); left = (time.mktime(time.strptime(e[1], '%b %d %H:%M:%S %Y')) - time.time()) / 86400 if e else 0
        yield R('cert', 'Asking' if c is None else f'Certificate good for {left:.0f} days' if left > 0 else 'Certificate has run out' if e else 'No web page with a certificate', (re.search(r'O ?= ?([^,]+)', c or '') or ['', ''])[1], tint=GOOD if left > 20 else BAD if e else FOG, ask=ask)
        q = look('ports', lambda: run('nmap', '-Pn', '-T4', '-F', '-sV', '--version-light', h, wait=120)); l = re.findall(r'(?m)^(\d+)/tcp +open +(\S+) *(.*)$', q or ''); yield head('Answers on ' + many(len(l), 'port', 'ports') if q is not None else 'Looking for open ports')
        for a, b, v in l: yield R('p' + a, f'{b}, port {a}', plain(v), tint=GOOD, ok=(lambda a=a, b=b: self.browse(f'http{"s" if a in ("443", "8443") or "ssl" in b else ""}://{h}:{a}')) if 'http' in b else None, ask=ask + f'It answers on port {a} ({b} {plain(v)}). ')
    def p_cable(self):
        l = [n for n, k in wire.links() if k == 'Cable']; self.note_ = 'What is at the other end'
        for i in l:
            e = self.got.get('eth ' + i) or {}; f'eth {i}' in self.got or self.job('eth ' + i, lambda i=i: dict(re.findall(r'(?m)^\s*(Speed|Duplex|Link detected|Port): (.+)$', run('sudo', '-n', 'ethtool', i)))); a = re.findall(r'inet (\S+)', run('ip', '-4', 'addr', 'show', i)); yield head(i); yield R(i, e.get('Speed', 'Connected').replace('Mb/s', ' Mbit/s'), ', '.join(filter(None, (f'{e.get("Duplex", "").lower()} duplex' if e.get('Duplex') else '', a[0] if a else 'no address yet'))), tint=GOOD if a else GOLD, ask=f'About the wired connection {i}: ')
            s = self.got.get('lldp ' + i); yield R('lldp ' + i, 'Listening for the switch' if 'lldp ' + i in self.busy else s or 'Which switch and port is this?', 'It says so every half minute, if it does (LLDP, CDP)', tint=GOOD if s else FOG, ok=lambda i=i: self.job('lldp ' + i, lambda: self.switch(i)), does='Listen')
        if not l: yield say('No cable. Plug in a USB network adapter: speed, address, and the switch port at the other end show up here. To see what goes over the cable, open Capture.')
    @staticmethod
    def switch(i):
        r = run('sudo', '-n', 'timeout', '65', 'tcpdump', '-i', i, '-c', '1', '-vv', '-nn', '-s', '1500', 'ether proto 0x88cc or (ether[12:2] <= 1500 and ether[20:2] == 0x2000)', wait=75); g = lambda *p: next((plain(m[1]).strip("' ") for q in p if (m := re.search(q, r))), ''); n = g(r'System Name TLV \(5\), length \d+: (.+)', r"Device-ID \(0x01\).*?: '(.+?)'"); p = g(r'Port Description TLV \(4\), length \d+: (.+)', r"Port-ID \(0x03\).*?: '(.+?)'", r'Port ID TLV \(2\).*\n\s+Subtype.*?: (.+)'); v = g(r'port vlan id \(PVID\): (\d+)', r'Native VLAN ID \(0x0a\).*?: (\d+)'); return ', '.join(filter(None, (n, f'port {p}' if p else '', f'VLAN {v}' if v else ''))) or 'It says nothing about itself'

    # --- capture
    SPANS = [(30, '30 seconds'), (120, '2 minutes'), (600, '10 minutes'), (3600, 'One hour')]
    def p_capture(self):
        l = wire.links() if not DEMO else [('wlan0', 'Wi-Fi')]; p = self.pick; t = self.taken; w = self.live.get('wifi') or {}
        if t: s = int(time.time() - t['at']); yield R('stop', 'Recording', f'{t["name"]}, {span(s)} of {span(t["secs"])}', size(self.bytes(t['link']) - t['from']) if not DEMO else '3 MB', BAD, ok=lambda: wire.stop(t['proc']), does='Stop')
        elif 'study' in self.busy: yield R('stop', 'Working out who talked with whom', tint=GOLD)
        elif not l: yield say('No connection to listen to.')
        else: n, k = l[p['link'] % len(l)]; name = (w.get('name') if n == 'wlan0' and w.get('name') else 'Hotspot' if n == 'wlan0' and self.got.get('spot') else k); yield R('go', 'Record this network', f'{name} ({n})', tint=GOLD, ok=lambda: self.capture(n, name), does='Start', x=('Another', lambda: p.__setitem__('link', p['link'] + 1)) if len(l) > 1 else None); yield R('secs', 'For ' + self.SPANS[p['secs']][1].lower(), kind='slide', ok=lambda by: p.__setitem__('secs', (p['secs'] + by) % len(self.SPANS))) | dict(value=p['secs'] / (len(self.SPANS) - 1)); yield R('keep', 'Keep every packet', 'On this device only. Otherwise just the summary stays', kind='switch', on=p['keep'], ok=lambda: p.__setitem__('keep', not p['keep']), does='Change')
        e = wire.every() if not DEMO else self.got.get('captures', []); yield head('Recorded') if e else say('Who talks with whom, about what, and what goes over the network without encryption. On Wi-Fi this is your own traffic and what is said to everyone; with the hotspot on, all of its guests\'; on a cable, what the switch sends. Record only networks that are yours or whose owner agreed.')
        for q in e: f = wire.OUT / f'{q["id"]}.json'; yield R(q['id'], q['id'].split(' ', 2)[-1] if DEMO else time.strftime('%b %-d, %-I:%M %p', time.localtime(q['at'])), self.brief(f) if not DEMO else 'Fern Lane, 14 hosts', 'packets' if q['raw'] else '', WIFI, ok=lambda q=q: self.traffic(q['id']), does='Show', x=('More', lambda q=q: self.sub(self.recording, q['id'], q['raw'])), ask=f'Look into my recording /astrid/captures/{q["id"]}.pcapng (summary: {f}). ')
    def traffic(self, name): self.lens and self.lens.sift_to('traffic', name); self.open('traffic')
    @staticmethod
    def bytes(l): return int(word(f'/sys/class/net/{l}/statistics/rx_bytes') or 0) + int(word(f'/sys/class/net/{l}/statistics/tx_bytes') or 0)
    def brief(self, f):
        k = f'brief {f.name}'
        if k not in self.got:
            try: d = json.loads(f.read_text()); self.got[k] = f'{d["network"] or d["link"]}, {many(len(d["hosts"]), "host", "hosts")}, {size(d["bytes"])}'
            except (OSError, ValueError, KeyError): self.got[k] = ''
        return self.got[k]
    def capture(self, link_, name):
        secs = self.SPANS[self.pick['secs']][0]; id = time.strftime('%Y%m%d-%H%M%S')
        try: p, proc = wire.record(link_, secs, id)
        except (OSError, subprocess.SubprocessError) as e: return self.say_(f'It did not start: {e}')
        self.taken = dict(link=link_, name=name, at=time.time(), secs=secs, proc=proc); self.taken['from'] = self.bytes(link_); keep = self.pick['keep']; n = plain(name)
        def go(): proc.wait(); self.pressed.emit('recorded'); return wire.study(p, f'{n}, {time.strftime("%-I:%M %p")}', n, link_, keep)
        self.job('study', go, lambda r: self.say_(f'Nothing recorded: {r}' if isinstance(r, str) else f'{many(len(r["hosts"]), "host", "hosts")}, {many(r["packets"], "packet", "packets")}'))
    def recording(self, name, raw):
        self.title_ = 'Recording'; yield R('see', 'Who talked with whom', ok=lambda: self.traffic(name))
        if raw: yield R('raw', 'Every packet', 'In termshark', ok=lambda: self.shell('Packets', 'termshark', '-r', wire.RAW / f'{name}.pcapng'))
        yield R('ask', 'Let Astrid look into it', 'What is odd, what is old, what should be encrypted', tint=GOLD, ok=lambda: self.wonder(f'Look into my recording /astrid/captures/{name}.pcapng (summary: /astrid/own/Captures/{name}.json): what is in this network, what is odd, and what goes unencrypted that should not? '), does='Ask')
        if raw: yield R('rawout', 'Delete the packets', 'The summary stays', tint=BAD, ok=lambda: self.certain('raw ' + name, 'delete the packets') and (wire.drop(name, True), self.leave()), does='Delete')
        yield R('out', 'Delete all of it', tint=BAD, ok=lambda: self.certain('cap ' + name, 'delete this recording') and (wire.drop(name), self.leave()), does='Delete')

    # --- small things
    def p_calc(self):
        yield R('new', 'Calculate', 'Also units, money, bits and networks', tint=GOLD, ok=lambda: self.want('What?', self.calc, hint='3 TB / 110 MB/s to hours, 0xff to dec, 24 V * 1.5 A, 10.0.8.0/22'), does='Write')
        for i, (q, a) in enumerate(self.calcs): yield R(i, a, q, tint=GOOD, ok=lambda q=q: self.want('What?', self.calc, q), does='Change', ask=f'I worked out {q} = {a}. ')
        if not self.calcs: yield say('3 TB / 110 MB/s to hours\n0xff to binary\n10.0.8.0/22\n24 V * 1.5 A\n68 °F to °C')
    def calc(self, t):
        if not (t := plain(t)[:300]): return
        net = re.fullmatch(r'[\d.]+/\d+', t); self.job('calc', lambda: ', '.join(plain(l) for l in run('ipcalc-ng', '--no-decorate', '-i', t).splitlines() if re.match(r'(Network|Netmask|HostMin|HostMax|Hosts|Broadcast|Address space)', l)) or 'Not a network' if net else plain(run('qalc', '-t', '--', t, wait=15)), lambda r: (Bench.calcs.insert(0, (t, r[:300])), self.draw()))
    def p_more(self):
        for h, l in TOOLS:
            yield head(h)
            for k, n, s, c, ask in l: yield R(k, n, s, ok=lambda n=n, c=c, ask=ask, k=k: self.shell(n, *c, *([(self.live.get('wifi') or {}).get('if', 'wlan0')] if ask == '' else []), wait=k == 'speed') if not ask else self.want(ask, lambda t: re.fullmatch(r'[\w.:-]+', t) and self.shell(n, *c, t)))
        yield say('More is one sentence away: ask Astrid for a tool, and it installs it after your yes.')

    # --- GitHub
    def p_github(self):
        s = link.settings(); who = s.get('github'); c = self.code
        if c: self.title_ = 'Scan this with your phone'; self.note_ = 'Waiting for your phone'; self.qr_ = self.got.get('qr', []); yield say('The camera of your phone opens GitHub. Sign in there if it asks, and enter this code:'); yield R('code', c, 'One-time code', kind='code'); yield R('stop', 'Cancel', ok=self.unsign, does='Cancel'); yield say('GitHub then asks whether “GitHub CLI” may use your repositories: that is this device. It only works for some minutes.'); return
        if not who: yield R('sign', 'Asking GitHub' if 'sign' in self.busy else 'Sign in with your phone', 'Scan a code with its camera, and allow it there. Nothing is typed here', tint=GOLD, ok=self.sign, does='Start'); yield R('hand', 'Or do it yourself with gh', 'gh auth login, in the terminal', ok=lambda: self.shell('GitHub', 'gh', 'auth', 'login', id='astrid-gh')); self.ticks % 4 or self.job('whoami', self.signed_in, self.greet)
        else: yield R('who', who, 'Signed in', tint=GOOD, ok=lambda: self.browse(f'https://github.com/{who}'), does='Show', x=('Sign out', lambda: self.certain('sign out', 'sign out') and (run('gh', 'auth', 'logout', '-h', 'github.com', '-u', who), link.settings(github='', github_mail=''))))
        yield head('A new Flare'); r, p = s.get('flare_repo', True), s.get('flare_public', False); yield R('repo', 'Gets a repository by itself', 'You can choose otherwise each time', kind='switch', on=r, ok=lambda: link.settings(flare_repo=not r), does='Change'); yield R('public', 'Public: everyone can see it' if p else 'Private: only you can see it', 'Unless you choose otherwise', kind='switch', on=not p, ok=lambda: link.settings(flare_public=not p) if p or self.certain('all public', 'make new Flares public') else None, does='Change'); k = s.get('flare_push', True); yield R('push', 'Sends its changes by itself', 'After Astrid has worked on it. Files with keys or passwords are held back', kind='switch', on=k, ok=lambda: link.settings(flare_push=not k), does='Change')
        yield head('Everything else'); d = s.get('default_repo'); yield R('default', d or 'None yet', 'Default repository: your notes go there', tint=GOOD if d else FOG, ok=lambda: self.sub(self.choose), does='Choose', x=('Leave it', lambda: link.settings(default_repo='')) if d else None)
        yield say('The permission is kept on this device, in ~/.config/gh. Whoever holds the device can use it; you can take it back at github.com/settings/applications.')
    def sign(self):
        """GitHub's sign-in for devices without a keyboard: a code here, and the yes on the phone."""
        def go():
            p = self.signing = subprocess.Popen(['gh', 'auth', 'login', '--web', '-h', 'github.com', '-p', 'https', '--insecure-storage'], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=dict(os.environ, BROWSER='true', GH_BROWSER='true', NO_COLOR='1')); said = ''
            for l in p.stdout:
                said = l
                if m := re.search(r'\b([A-Z0-9]{4}-[A-Z0-9]{4})\b', l): self.got['qr'] = square(flares.PLACE); self.code = m[1]; self.pressed.emit('drawn')
            self.code = ''
            if p.wait(): raise RuntimeError(plain(said)[-120:] or 'It was not allowed')
            return self.signed_in() or 'GitHub does not say who you are'
        self.job('sign', go, lambda r: (setattr(self, 'code', ''), self.say_(r) if isinstance(r, str) else self.greet(r)))
    @staticmethod
    def signed_in():
        """Whom gh knows on this device, also when the sign-in was made in a terminal."""
        w = flares.me(); w and run('gh', 'auth', 'setup-git'); return w
    def greet(self, w):
        if w and not isinstance(w, str) and link.settings().get('github') != w[0]: link.settings(github=w[0], github_mail=w[1]); self.say_(f'Signed in as {w[0]}'); self.got.pop('repos', None)
    signing = None
    def unsign(self): self.signing and self.signing.poll() is None and self.signing.terminate(); self.code = ''
    def choose(self):
        self.title_ = 'Default repository'; who = link.settings().get('github')
        if not who: yield R('sign', 'Sign in first', ok=lambda: self.open('github')); return
        l = self.got.get('repos'); l is None and self.job('repos', self.repos); yield R('new', 'Make one: astrid-notes', 'Private', tint=GOLD, ok=lambda: self.job('default', lambda: self.adopt('', who), self.adopted), does='Make')
        for r in l if isinstance(l, list) else []: yield R(r['name'], r['name'].split('/')[-1], r['about'], 'private' if r['private'] else 'public', ok=lambda r=r: self.job('default', lambda: self.adopt(r['name'], who), self.adopted), does='Use')
    def adopted(self, r): link.settings(default_repo=r) if ' ' not in r else self.say_(r); self.stack and self.leave(); self.fresh()
    def adopt(self, repo, who):
        """The repository for notes: here as a folder, with the notes that were written before."""
        old = flares.HOME / 'notes'
        if not repo: repo = f'{who}/astrid-notes'; '"name"' in flares.run('gh', 'repo', 'view', repo, '--json', 'name', ok=True) or flares.run('gh', 'repo', 'create', repo, '--private', '--add-readme', '-d', 'Notes from my uConsole', wait=60)
        d = flares.HOME / repo.split('/')[1]; d.exists() or flares.fetch(repo); (d / 'notes').mkdir(exist_ok=True)
        if old.is_dir() and old != d: [shutil.move(p, d / 'notes' / p.name) for p in old.glob('*.md') if p.name not in ('README.md', 'TASKS.md') and not (d / 'notes' / p.name).exists()]
        flares.save(d.name, 'Notes'); return repo

    # --- voice
    def p_voice(self):
        import voice; s = link.settings(); m = self.got.get('mic'); self.job('mic', voice.mic) if self.ticks % 5 == 0 or m is None else None; self.px = ('Look for headsets', self.headsets); yield R('mic', m or 'No microphone', 'Hold Y and speak, or press Fn+Alt+Space' if m else 'This device has none of its own. Connect a Bluetooth headset below', tint=GOOD if m else GOLD, ok=lambda: self.speak(test=True), does='Try it', ask='My Bluetooth headset does not work as a microphone. ')
        if self.tested: yield R('heard', self.tested, 'What it understood', tint=GOLD)
        yield head('Headsets'); l = self.got.get('headsets'); isinstance(l, list) or 'headsets' in self.busy or self.job('headsets', lambda: self.heads(0))
        for h in l if isinstance(l, list) else []: a = h['address']; yield R(a, h['name'], 'Connected' if h['on'] else 'Known' if h['paired'] else 'New', tint=GOOD if h['on'] else BLUE, ok=lambda a=a, h=h: self.wear(a, h), does='Disconnect' if h['on'] else 'Connect', x=('Forget', lambda a=a: self.job('wear', lambda: run('bluetoothctl', 'remove', a), lambda _: self.headsets(0))) if h['paired'] else None)
        yield R('look', 'Looking around' if 'headsets' in self.busy else 'Look for headsets', 'Put yours into pairing mode first', ok=self.headsets, does='Start'); k = s.get('voice', 'careful'); yield head('Understanding'); yield R('kind', dict(fast='Fast', careful='Careful')[k], 'About 1 second for a sentence' if k == 'fast' else 'About 4 seconds for a sentence, with fewer mistakes', ok=lambda: link.settings(voice='fast' if k == 'careful' else 'careful'), does='Change'); a = s.get('aloud', False); yield R('aloud', 'Reads answers to you', kind='switch', on=a, ok=lambda: link.settings(aloud=not a), does='Change')
        yield say('Speech becomes text on this device, with Whisper; no sound leaves it. On the Deck, what you say goes to Astrid. While a program is open, it goes to Freefall, which works that program for you: it sees the screen, moves the pointer and types. The picture of the screen goes to your model then, and it asks before what is risky.')
    def headsets(self, secs=10): self.job('headsets', lambda: self.heads(secs))
    @staticmethod
    def heads(secs):
        secs and run('bluetoothctl', '--timeout', str(secs), 'scan', 'bredr', wait=secs + 8); out = []
        for a, n in re.findall(r'(?m)^Device ([0-9A-F:]{17}) (.*)$', run('bluetoothctl', 'devices')):
            i = run('bluetoothctl', 'info', a)
            if 'audio-' in i or '0000111e' in i or '0000110b' in i: out.append(dict(address=a, name=plain(n), on='Connected: yes' in i, paired='Paired: yes' in i))
        return sorted(out, key=lambda h: (not h['on'], not h['paired']))
    def wear(self, a, h):
        def go():
            if h['on']: return run('bt', 'drop', a, wait=45) and 'Disconnected'
            if not h['paired'] and (r := run('bt', 'pair', a, wait=70).strip()) != 'Paired': return plain(r)[-120:] or 'It did not pair. Put it into pairing mode, and hold it close'
            r = run('bt', 'connect', a, wait=45); return 'Connected. Sound and microphone go through it now' if 'successful' in r else plain(r)[-120:]
        self.say_('One moment'); self.job('wear', go, lambda r: (self.say_(r), self.headsets(0), self.got.pop('mic', None)))


def square(text):
    """A QR code as rows of 0 and 1."""
    r = run('qrencode', '-t', 'ASCII', '-m', '2', '-l', 'M', text); return [''.join('1' if l[i] == '#' else '0' for i in range(0, len(l), 2)) for l in r.splitlines() if l.strip() or l]


from PyQt6.QtCore import QTimer  # noqa: E402
DEMO = os.environ.get('DECK_STATION') == 'demo'
