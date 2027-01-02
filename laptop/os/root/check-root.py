#!/usr/bin/python3
"""Checks the root helper without a laptop: python3 check-root.py, as root on any Linux, about two minutes. Commands that would touch the system are fakes in a folder in /tmp, keyboards are pipes.
  check-root.py page      only the page for the person's own devices, who is let in, and what a held Escape does
  check-root.py broken    breaks each promise about those once, and sees that "page" finds it"""
import asyncio, atexit, base64, contextlib, glob, importlib.util, io, json, os, pathlib, shutil, signal, socket, struct, subprocess, sys, tempfile, termios, time
from concurrent.futures import ThreadPoolExecutor
if sys.argv[1:] == ['broken']:
    here = pathlib.Path(__file__).resolve().parent
    B = {'rootd.py': [('opens without https', "if name not in (s.get('CertDomains') or []): raise", 'if False: raise'), ('opens beside something else', 'if there and there != ', 'if False and there != '), ('opens for no account', "'NeedsMachineAuth') or me.get('Tags'): raise", "'NeedsMachineAuth'): raise"), ('opens without what makes the picture', 'if not all(os.path.exists(PLUG', 'if False and not all(os.path.exists(PLUG'), ('keeps the list of a page that a step back has closed', " and os.path.exists(OPEN)]) == guests()", ']) == guests()'), ('takes any name', "or not word(f'{HOST}(\\\\.{HOST})+', name): raise", 'or False: raise'),
                       ('asks for the page while nobody gets in', "if do == 'door':\n        if os.path.exists(SHUT)", "if do == 'door':\n        if False"), ('takes a new name while the page is open', "if os.path.exists(OPEN): raise No('The address", "if False: raise No('The address"), ('leaves Tailscale with the old name', "*[['systemctl', 'restart', 'tailscaled']] * on]", ']'), ('closes the page and keeps the list', "self.shuts('the page closes'); lets([]); code", "self.shuts('the page closes'); code"), ('lets go of nobody', "lets([k for k in l if k['id'] != a['id']])", 'lets(l)'),
                       ('does not ask the door again after the yes', 'if await plan(do, a, q.id) != p: raise', "if do != 'let-in' and await plan(do, a, q.id) != p: raise"), ('lets in what the door says after the yes', 'if await plan(do, a, q.id) != p: raise', 'if (p := await plan(do, a, q.id)) is None: raise'), ('lets in without the password', "| {'counts': False, 'ask'", "| {'counts': True, 'ask'"), ('believes everybody who says it was right', "and q.uid == uid and await knows(uid, m['with'])", 'and q.uid == uid'), ('believes another user', "and q.uid == uid and await knows", 'and await knows'), ('forgets the held Escape', "if held() != q.mark: raise No(f'Escape was held, so {no}')        # since", 'if False: raise No(no)        # since'), ('empties the log after a held Escape', "if held() != q.mark: raise No(f'Escape was held, so {no}')\n        if empty: await self.typed(q, seat, each, no, time.time(), there)", "pass\n        if empty: await self.typed(q, seat, each, no, time.time(), there)"),
                       ('gives more without a yes', "and grown(k, m['args']) for k in guests())", 'and False for k in guests())'), ('gives more before the password', "k['counts'] or lets([o for o in guests() if o['id'] != k['id']] + [k])", "lets([o for o in guests() if o['id'] != k['id']] + [new])"), ('does not write down that it grew', "new | {'grew': int(time.time())}", 'new'), ('says nothing of the other right that goes', '*less, LOCKS', 'LOCKS'), ('does not say what working means', "WORKS if a['work'] else 'It may not work in them'", "'It may also work in them' if a['work'] else 'It may not work in them'"), ('gives more to one that is closed out', "if os.path.exists(SHUT): raise No('Nobody gets in right now. Let your devices in again first')\n        if not os.path.exists(OPEN): raise No('The page for your devices is not open')\n    if do == 'may'", "if not os.path.exists(OPEN): raise No('The page for your devices is not open')\n    if do == 'may'"),
                       ('asks behind the lock', "if d.get('LockedHint') != 'no': raise", 'if False: raise'), ('goes to sleep beside it', 'while self.clients or self.q or self.left or time', 'while self.clients or self.q or time'),
                       ('leaves it open for keys that it may not have', "if a['work'] and not k['work']: raise", 'if False: raise'), ('leaves it open on battery', "if unplugged(): raise", 'if False: raise'), ('leaves it open with a closed lid', "if await lid(): raise", 'if False: raise'), ('leaves it open for a day', "if not 60 <= a['until'] - time.time() <= LONG: raise", 'if False: raise'), ('says one window and opens all', "if (a['window'] == 'all') != (a['thing'] == ALL): raise", 'if False: raise'), ('leaves it open while the screen is open', "if not await self.locks(q, seat): raise No(f'The screen did not lock, {no}')", 'await self.locks(q, seat)'), ('leaves it open though Escape was held', "if held() != l.mark: return", 'if False: return'),
                       ('stays open when somebody is back', ") != (str(l.uid), 'active', 'yes'): return", ') == 0: return'), ('stays open on battery', "if unplugged(): return", 'if False: return'), ('stays open with a closed lid', "if await lid(): return", 'if False: return'), ('stays open after a sleep', 'if asleep() - l.slept > 1: return', 'if False: return'), ('stays open for ever', 'if not l.since <= time.time() < l.until or time.monotonic() - l.began >= l.until - l.since: return', 'if False: return'), ('stays open when the clock goes back', 'if not l.since <= time.time() < l.until or time', 'if time.time() >= l.until or time'), ('believes only the clock', ' or time.monotonic() - l.began >= l.until - l.since: return', ': return'), ('stays open when nobody gets in', "for k in guests()) or not os.path.exists(OPEN) or os.path.exists(SHUT): return", 'for k in guests()): return'),
                       ('does not hear that somebody is back', "if self.left and self.left.uid == uid: self.shuts('Somebody is back')", 'pass'), ('hears it from another user', 'if self.left and self.left.uid == uid: self.shuts', 'if self.left: self.shuts'), ('says nothing of the dialogs', '. Its dialogs are not shown on {n}', ''), ('goes on with a file that somebody else wrote', "if text(LEFT) != l.text: why", 'if False: why'), ('goes on after it stood still', 'if time.monotonic() - l.touched > OLD: why', 'if False: why'), ('does not touch it', 'os.utime(LEFT); l', 'l'), ('keeps it when it is put out', "if self.left and self.left.id == a['id']: self.shuts('it is out')", 'pass'), ('keeps it when the page closes', "self.shuts('the page closes'); ", ''), ('ends it for another one too', "if self.left and self.left.id == a['id']: self", 'if self.left: self'), ('leaves the file there', 'with contextlib.suppress(OSError): os.remove(LEFT)', 'pass'),
                       ('takes the open screen for the password', "await asyncio.wait_for(q.known.wait(), .5)\n", "await asyncio.wait_for(q.known.wait(), .5)\n                if (await ask('loginctl', 'show-session', seat, '-p', 'LockedHint', '--value'))[1] == 'no': q.known.set()\n"),
                       ('waits for ever', "if time.time() - begun >= WAIT: raise", 'if False: raise'), ('does not see that the screen stays open', "if not await self.locks(q, seat): raise No(f'The screen did not lock, so", "if not await self.locks(q, seat): No(f'The screen did not lock, so"), ('forgets who was put out meanwhile', "if k not in guests() or not os.path.exists(OPEN)", "if not os.path.exists(OPEN)"), ('keeps who did not get in', "except BaseException: k['counts'] or lets([o for o in guests() if o != k]); raise", 'except BaseException: raise'), ('goes on wanting passwords', 'with contextlib.suppress(OSError): os.remove(WAITS)', 'pass'),
                       ('gives the screen no time to lock', "at = time.monotonic(); await ask", "at = time.monotonic() - SOON; await ask"), ('counts a face before the password', "await self.typed(q, seat, each, no, time.time(), there); m = await answer(FACE, {'do': 'keep'", "m = await answer(FACE, {'do': 'keep'"), ('empties the log without the password', 'if empty: await self.typed(q, seat, each, no, time.time(), there)', 'if empty: pass'), ('shows the log without a yes', "m['action'] == 'let-go' or", "m['action'] in ('let-go', 'tries') or"), ('tells everybody who tried', "send(q.w, {'id': q.id, 'try'", "self.tell(**{'try': t}); send(q.w, {'id': q.id, 'try'"), ('learns a face without a yes', "m['action'] in ('camera', 'face') and not m['args']['on']", "(m['action'] == 'face' or m['action'] == 'camera' and not m['args']['on'])"), ('learns a face after a held Escape', "if held() != q.mark: raise No(f'Escape was held, so {no}')\n        try:\n            r, w", "pass\n        try:\n            r, w"),
                       ('hands on any name', "says(1, 24)(m.get('name'))", "m.get('name')"), ('hands on any figures', "word('[0-9]{4}', m.get('digits'))", "m.get('digits')"), ('lets in another one', "or m['id'] != id: raise", 'or False: raise'), ('does not tell the door of a no', "elif result == 'refused':        #", 'elif False:        #'), ('takes silence for a no', "elif result == 'refused':        #", "elif result != 'allowed':        #"), ('counts these for all', "if do != 'let-in': self.noes", 'if True: self.noes'), ('writes a list that nobody can read', "open(GUESTS + '.new', 'w') as f: os.fchmod(f.fileno(), 0o644); ", "open(GUESTS + '.new', 'w') as f: "), ('leaves it open where nobody can read it', "open(path + '.new', 'w') as f: os.fchmod(f.fileno(), 0o644); ", "open(path + '.new', 'w') as f: "), ('says nothing of the mail', "ASKS if a['ask'] else 'It may not ask Astrid'", "'It may ask Astrid' if a['ask'] else 'It may not ask Astrid'"),
                       ('lets the door do more', "if is_door(uid) and m.get('action') != 'let-go': raise", 'if False: raise'), ('does not hear the door', 'or uid and not admin(uid) and not is_door(uid): raise', 'or uid and not admin(uid): raise'), ('gives the door all the places', '(8 if is_door(uid) else 64)', '64')],
         'out': [('leaves it open though Escape is held', '|| rm -f /run/astrid-root/left.json', '|| :'), ('leaves Tailscale to the person\'s programs', '{ timeout 9 tailscale set --operator= && unserve', '{ unserve'), ('does not give it back', '&& { [ -z "$o" ] || timeout 9 tailscale set "$o"; } &&', '&&'), ('gives it back while nobody gets in', '[ -e $D.shut ] && [ ! -e $N ] || return 0', '[ -e $D.shut ] || return 0'), ('gives it back while the page is open', '[ ! -e $D ] || was=', 'true || was='), ('forgets what Tailscale did not hear', 'turn 20 && undo; quiet; exit 0', 'turn 20; quiet; exit 0'), ('forgets how it was before', 'if [ -e $D ] || [ -e $D.shut ]; then', 'if false; then'),
                 ('leaves an old name', '"$at\\":$ours}}}}")', '"$at\\":$ours}}}")'), ('takes away what is not ours', '*"$ours"*) at=', '*"$ours"*) timeout 9 tailscale serve reset; at='), ('takes away what stands under the name of today', '*"\\"$at:443\\":$ours"*)', '*)'), ('leaves half of it', '  close; [ ! -e $D.shut ] ||', '  [ ! -e $D.shut ] ||'), ('opens while nobody gets in', "[ ! -e $N ] || { echo 'Nobody gets in right now, so", "true || { echo 'Nobody gets in right now, so"), ('takes the half for open', '&& sync $D.shut ${D%/*} && rm -f $D || exit', '&& mv $D.shut $D || exit'), ('forgets the Escape on a full disk', ' || touch $N; wall', '; wall'), ('forgets then how it was before', ' || echo "$was" > $W;', ';'), ('does not look there again', 'was=$(cat $W 2>/dev/null || timeout 1', 'was=$(timeout 1'), ('does not look there when all may come in', '; was=${was:-$(cat $W 2>/dev/null)}', ''),
                 ('sets Tailscale quiet only once', '[ -n "$(sed -n 2p $N)" ] || {\n', '[ -z "$(sed -n 2p $N)" ] || return 0; {\n'), ('asks each time how it was before', '[ -n "$(sed -n 2p $N)" ] || {\n', '{\n'), ('does not try again at once', 'quiet || { sleep 1; quiet; }', 'quiet'), ('takes no answer for one', '[ -n "$was" ] || return; ', ''),
                 ('waits for an answer', '|| timeout 1 tailscale debug', '|| tailscale debug'), ('waits until Tailscale is quiet', 'timeout 5 tailscale set --shields-up', 'tailscale set --shields-up'), ('waits for its turn', 'turn 1; quiet', 'turn 60; quiet'), ('waits until all are counted', '$(timeout 2 /usr/lib/astrid/uses now)', '$(/usr/lib/astrid/uses now)'), ('does not hear Escape while it lets all in', '[ ! -e $H ] || stay', 'true || stay'), ('does not hear it in the last moment', '[ ! -e $H ] || { mv', 'true || { mv'), ('hears it only if somebody is in', '\ntouch $H', '\ncase $(/usr/lib/astrid/uses now) in ?*) touch $H;; esac'), ('ends when /run has no room', '\ntouch $H', '\n: > $H'), ('ends there when it waits for its turn', '{ touch /run/astrid-out.lock && exec', '{ exec'), ('gives Tailscale to the programs though Escape was held meanwhile', '\n  quiet  # Escape', '\n  :  # Escape'),
                 ('believes that Tailscale did nothing', 'stay() { quiet >/dev/null 2>&1; ', 'stay() { '), ('lets all in when the disk cannot be written', '$N.old 2>/dev/null || stay', '$N.old 2>/dev/null || true'), ('leaves Tailscale open then', '[ -e $N ] || [ "$all" ] || return 0', '[ -e $N ] || return 0'), ('wants a Tailscale that is not there any more', ' || ! command -v tailscale >/dev/null', ''), ('lets all in without the firewall', "nft destroy table inet astrid_nobody || { mv", "nft destroy table inet astrid_nobody || true || { mv"), ('writes it down when it is too late', '; wall; sync $N ${N%/*} &', '; wall'), ('does not start the door', '&& systemctl start astrid-door.socket; then', '; then')],
         'unlocked': [('wants each password', 'else exit 0;', 'else w=$(/usr/bin/base64 -w0);'), ('hands on the password of who only comes back', 'then w==;', 'then w=$(/usr/bin/base64 -w0);'), ('does not say that somebody is back', 'elif [ -e /run/astrid-root/left.json ]; then w==; ', '')]}
    def tries(what, file, was, now):        # a copy of this folder with one line changed
        with tempfile.TemporaryDirectory(prefix='broken-', dir='/tmp') as d:
            shutil.copytree(here, f'{d}/root'); shutil.copytree(here.parent/'bin', f'{d}/bin', ignore=lambda d, l: [n for n in l if n not in ('os-sys', 'uses')]); f = pathlib.Path(d, 'root', file); t = f.read_text(); assert t.count(was) == 1, f'not there once: {was}'; f.write_text(t.replace(was, now)); p = subprocess.run([sys.executable, f'{d}/root/check-root.py', 'page'], capture_output=True, text=True)
        found = p.returncode and p.stderr.strip().splitlines()[-1]; print(f'A root that {what}: {"found (" + found[:120] + ")" if found else "NOT FOUND"}', flush=True); return bool(found)
    with ThreadPoolExecutor(10) as pool: ok = [*pool.map(lambda b: tries(*b), [(what, f, was, now) for f, l in B.items() for what, was, now in l])]
    sys.exit(print(f'{sum(ok)} of {len(ok)} found') or not all(ok))
sys.dont_write_bytecode = True; signal.signal(signal.SIGINT, signal.default_int_handler)        # started with & it would be ignored, also by os-sys
HERE = pathlib.Path(__file__).resolve().parent; T = pathlib.Path(tempfile.mkdtemp(prefix='check-root-', dir='/tmp')); BIN = T/'bin'; BIN.mkdir(); T.chmod(0o755); atexit.register(shutil.rmtree, T, True)
spec = importlib.util.spec_from_file_location('rootd', HERE/'rootd.py'); rootd = importlib.util.module_from_spec(spec); spec.loader.exec_module(rootd)
def tool(name, text, where=BIN): p = where/name; p.write_text(text.replace('TT', str(T))); p.chmod(0o755); return p
def refused(f, *a):
    try: f(*a)
    except rootd.No: return True
def step(s): print(f'{s}: ok', flush=True)


# ---- hostile input
def propose(action, args): return json.dumps({'do': 'propose', 'action': action, 'args': args}).encode()
good = [('install', {'names': ['blender', 'gtk4', 'libstdc++', 'python-numpy', 'r']}), ('remove', {'names': ['a.b_c@d']}), ('update', {}), ('secure-boot', {}), ('service', {'verb': 'enable', 'name': 'cups'}), ('hostname', {'name': 'thor-2'}),
        ('timezone', {'zone': 'America/Chicago'}), ('keep', {'name': 'before-trip'}), ('goback', {'name': '20261227-211500'}), ('goback', {'name': 'first'}),
        ('send', {'id': 'a1b2c3d4e5f6'}), ('app', {'id': 'org.blender.Blender'}), ('app', {'id': 'com.github.tchx84.Flat-seal_2'}), ('app-remove', {'id': 'org.gimp.GIMP'}),
        ('press', {'name': 'Place order', 'window': 'Firefox, shop.example'}), ('let-again', {}), ('press', {'name': '', 'window': 'Mail'}), ('door', {'open': True}), ('door', {'open': False}), ('camera', {'on': True}), ('camera', {'on': False}), ('face', {'on': True}), ('face', {'on': False}), ('tries', {'empty': False}), ('tries', {'empty': True}), ('let-in', {'id': 'nPhone22CNTRL', 'ask': False, 'work': True}), ('may', {'id': 'nPhone22CNTRL', 'ask': False, 'work': True}), ('leave-open', {'id': 'nP', 'window': 7, 'thing': 'Blender', 'work': False, 'until': 1766900000}), ('leave-open', {'id': 'nP', 'window': 'all', 'thing': 'the whole screen', 'work': True, 'until': 1766900000}), ('let-go', {'id': 'nPhone22CNTRL'}), ('press', {'name': 'Zahlen & "senden" für 5 €', 'window': 'x' * 90})]
for a, b in good: assert rootd.understood(propose(a, b))['action'] == a
bad = ['-', '--', '-Syu', '--overwrite=*', '--config=/tmp/x', '', ' ', 'a b', 'a\n', '\na', 'a\0', 'a\r', '/tmp/x.pkg.tar.zst', './x', '../x', '.', '..', 'extra/blender', 'https://x/y', 'a>=1', 'a=1', 'a;b', '$(id)', '`id`', 'a*', 'bl\u0435nder', 'ｂlender', 'a\u200b', 'a\u0661', 'é', 'a' * 129, 1, None, True, ['a'], {'a': 1}, 1.5]
for n in bad:
    for l in ([n], ['blender', n]):
        for do in ('install', 'remove'): assert refused(rootd.understood, propose(do, {'names': l})), (do, l)
    for do, args in (('hostname', {'name': n}), ('timezone', {'zone': n}), ('keep', {'name': n}), ('goback', {'name': n}), ('service', {'verb': 'start', 'name': n}), ('service', {'verb': n, 'name': 'cups'})):
        assert refused(rootd.understood, propose(do, args)), (do, n)
for args in ({}, {'names': []}, {'names': 'blender'}, {'names': ['a', 'a']}, {'names': [f'a{i}' for i in range(33)]}, {'names': ['a'], 'x': 1}, {'Names': ['a']}, ['names'], None, 'a'): assert refused(rootd.understood, propose('install', args)), args
for do, args in (('update', {'names': ['a']}), *(('door', a) for a in ({}, {'open': 1}, {'open': 'yes'}, {'open': None}, {'open': True, 'name': 'x.ts.net'})), *((do, a) for do in ('let-in', 'may') for a in ({}, {'id': 'nP'}, {'ask': True, 'work': True}, {'id': 'nP', 'ask': True}, {'id': 'nP', 'work': True}, {'id': 'nP', 'ask': 1, 'work': True}, {'id': 'nP', 'ask': True, 'work': 1}, {'id': 'nP', 'ask': True, 'work': None}, {'id': 'nP', 'ask': True, 'work': True, 'counts': True}, {'id': 'n P', 'ask': True, 'work': True}, {'id': 'nP\n', 'ask': True, 'work': True}, {'id': '', 'ask': True, 'work': True}, {'id': 'n' * 65, 'ask': True, 'work': True}, {'id': ['nP'], 'ask': True, 'work': True})),
                 ('camera', {}), ('camera', {'on': 1}), ('camera', {'on': 'off'}), ('camera', {'on': True, 'x': 1}), ('face', {}), ('face', {'on': 1}), ('face', {'on': True, 'uid': 1000}), ('tries', {}), ('tries', {'empty': 0}), ('tries', {'empty': False, 'uid': 1001}),
                 *(('leave-open', {'id': 'nP', 'window': 7, 'thing': 'Blender', 'work': False, 'until': 1766900000} | a) for a in ({'id': 'n P'}, {'window': '7'}, {'window': 0}, {'window': -1}, {'window': True}, {'window': 1.5}, {'window': 1 << 64}, {'window': None}, {'window': 'ALL'}, {'thing': ''}, {'thing': 'a\nb'}, {'thing': 'x' * 25}, {'thing': 'a” or “b'}, {'thing': '\u202ex'}, {'work': 1}, {'work': 'yes'}, {'until': '6'}, {'until': 0}, {'until': 1.5}, {'until': True}, {'until': 1 << 40}, {'since': 1})), ('leave-open', {}), *(('let-go', a) for a in ({}, {'id': None}, {'id': '../x'}, {'id': 'nP', 'x': 1})), ('let-again', {'id': 'a'}), ('run', {}), ('', {}), (['install'], {}), ('hostname', {'name': '-a'}), ('hostname', {'name': 'a-'}), ('hostname', {'name': 'Thor'}), ('hostname', {'name': 'a.b'}), ('timezone', {'zone': '../../etc/passwd'}), ('timezone', {'zone': 'Mars/Base'}),
                 ('keep', {'name': 'now'}), ('keep', {'name': '20261227-211500'}), ('keep', {'name': 'a' * 25}), ('service', {'verb': 'start', 'name': 'debug-shell'}), ('service', {'verb': 'mask', 'name': 'cups'}), ('service', {'verb': 'start', 'name': 'cups.service'}),
                 ('send', {'id': 'a1b2c'}), ('send', {'id': 'a1b2c3\n'}), ('send', {'id': 'A1b2c3'}), ('send', {'id': '../../etc'}), ('send', {'id': 'a1b2c3', 'hash': '0'}), ('send', {}), ('app', {'id': 'blender'}), ('app', {'id': 'org.blender'}), ('app', {'id': '-y.a.b'}), ('app', {'id': 'org.a.b\n'}), ('app', {'id': 'org.a/b.c'}), ('app', {'id': 'org.a..b'}), ('app', {'id': 'org.a.' + 'b' * 115}), ('app', {'id': ['org.a.b']}), ('app-remove', {'id': '--all.a.b'}),
                 *(('press', a) for a in ({}, {'name': 'Pay'}, {'name': 'Pay', 'window': ''}, {'name': 'Pay', 'window': 'x' * 91}, {'name': 'x' * 91, 'window': 'x'}, {'name': 1, 'window': 'x'}, {'name': 'Pay', 'window': 'x', 'yes': True})), *(('press', {'name': n, 'window': 'x'}) for n in ('a\nb', 'Cancel” or “x', '\u202eyaP', 'P\u200bay', ' ', 'Pay ')), ('press', {'name': 'Pay', 'window': 'a\0'})): assert refused(rootd.understood, propose(do, args)), (do, args)
for line in (b'', b'null', b'[]', b'1', b'"watch"', b'{', b'{"do":"watch","x":1}', b'{"do":["watch"]}', b'{"do":"allow"}', b'{"do":"refuse"}', b'{"do":"refuse","id":1}', b'{"do":"watch","do":"watch"}', b'{"do":"propose","action":"update"}', b'{"do":"unlocked"}', b'{"do":"unlocked","with":""}', b'{"do":"unlocked","with":1}', b'{"do":"unlocked","with":"a b"}', b'{"do":"unlocked","with":"' + b'a' * 4097 + b'"}', b'\xff\xfe{}', b'[' * 60000, b'{"do":' * 9000, b'1' * 60000,
             b'{"do":"propose","action":"install","args":{"names":["a"],"names":["b"]}}'): assert refused(rootd.understood, line), line[:60]
assert all(rootd.NEVER.fullmatch(n) for n in ('linux', 'linux-lts', 'systemd', 'glibc', 'pacman', 'cryptsetup', 'nvidia-utils', 'greetd-tuigreet', 'niri', 'astrid', 'intel-ucode')) and rootd.NEW.fullmatch('niri') and not any(rootd.NEVER.fullmatch(n) for n in ('blender', 'linuxsampler', 'mesa-demos', 'python-numpy'))
assert rootd.reason('error: target not found: blendr') == 'There is no package called blendr' and rootd.reason("error: failed to prepare transaction (could not satisfy dependencies)\n:: removing gtk4 breaks dependency 'gtk4' required by nautilus") == 'nautilus needs gtk4, so it stays'
assert rootd.reason("error: failed to prepare transaction (could not satisfy dependencies)\n:: installing libdisplay-info (0.5-1) breaks dependency 'libdisplay-info.so=4-64' required by niri").startswith("Astrid's desktop cannot work with the new libdisplay-info yet")
assert rootd.reason('(1/1) Keeping the state before this change...\nThere is no room on /boot\nerror: command failed to execute correctly\nerror: failed to commit transaction (failed to run transaction hooks)') == 'There is no room on /boot'
step('hostile input')


# ---- the keys, with made-up time
S, R, Y, ESC = 125, 126, 21, 1
def chord(*events, at):
    c = rootd.Chord()
    for t, code, value in events: c.event(1, code, value, t)
    return c.held(at)
assert chord((0, S, 1), (.2, Y, 1), at=1.1) < 1 == chord((0, S, 1), (.2, Y, 1), at=1.2) == chord((0, Y, 1), (.2, R, 1), at=1.2)
assert chord((0, S, 1), (.2, Y, 1), (.5, Y, 2), (.6, Y, 2), at=1.2) == 1                                  # a key that repeats is still held
assert chord((0, Y, 1), at=9) == chord((0, S, 1), at=9) == chord((.1, Y, 2), (.2, S, 1), at=9) == 0       # one of them was down before the question
assert chord((0, S, 1), (.1, Y, 1), (1, Y, 0), at=9) == 0 and chord((0, S, 1), (.1, Y, 1), (1.15, Y, 0), at=1.2) == 1      # let go too early, and just in time
assert chord((0, 29, 1), (.1, S, 1), (.2, Y, 1), at=9) == chord((0, S, 1), (.1, Y, 1), (.5, ESC, 1), at=9) == 0            # another key is down
assert chord((0, S, 1), (.1, Y, 1), (.5, 30, 1), (.6, 30, 0), at=1.5) < 1 == chord((0, S, 1), (.1, Y, 1), (.5, 30, 1), (.6, 30, 0), at=1.6)
c = rootd.Chord(); c.event(1, S, 1, 0); c.event(1, Y, 1, 0); c.event(0, 3, 0, .5); assert c.held(9) == 0    # events were lost
step('keys')


# ---- what a program from Flathub can use, as five of them say it today, and ways out of the box
def reach(context, rest=''): return rootd.reach(f'[Application]\nname=x\n\n[Context]\n{context}\n{rest}\n[Environment]\nA=%h\n')
for context, rest, can, free in (('shared=ipc;network;\nsockets=fallback-x11;pulseaudio;wayland;\ndevices=dri;\nfilesystems=/run/spnav.sock:ro;host;', '', 'all your files, the network, sound and the microphone', True), ('shared=ipc;network;\nsockets=fallback-x11;pulseaudio;wayland;\ndevices=all;\nfilesystems=xdg-run/pipewire-0;host;', '[Session Bus Policy]\norg.freedesktop.Flatpak=talk', 'all your files, the network, sound, the microphone, the camera and other devices', True),
        ('shared=ipc;network;\nsockets=fallback-x11;wayland;\ndevices=all;\nfilesystems=xdg-config/GIMP:create;xdg-config/gtk-3.0:ro;/tmp;xdg-run/gvfsd;host;xdg-run/gvfs;', '', 'all your files, the network, the camera and other devices', True), ('shared=ipc;\nsockets=fallback-x11;wayland;\ndevices=dri;\nfilesystems=xdg-data/flatpak/overrides:create;/var/lib/flatpak/app:ro;xdg-data/flatpak/app:ro;', '[Session Bus Policy]\norg.freedesktop.impl.portal.PermissionStore=talk', 'all your files', True),
        ('shared=ipc;network;\nsockets=pulseaudio;x11;\ndevices=all;\nfilesystems=xdg-config/kdeglobals:ro;host;', '[Session Bus Policy]\norg.freedesktop.secrets=talk', 'all your files, the network, sound, the microphone, the camera, other devices, what older programs show and hear from the keyboard and your saved passwords', True),
        ('filesystems=home:ro;', '', 'all your files, only to read them,', False), ('filesystems=xdg-download;/mnt;!host;', '', 'the folders /mnt and ~/Downloads', False), ('shared=ipc;', '', '', False), ('sockets=session-bus;', '', 'all your files', True), ('shared=ipc;', '[Session Bus Policy]\norg.freedesktop.Flatpak=talk', 'all your files', True), ('sockets=if:x11:!has-wayland;', '', 'what older programs show and hear from the keyboard', False)):
    l, f = reach(context, rest); assert (rootd.listing(l) if l else '', f) == (can, free), (l, f)
assert rootd.reach('[Application]\nname=x') == ([], False) and refused(rootd.reach, 'nonsense')
step('what a program can use')


# ---- questions from beginning to end
ANY = '#!/bin/bash\necho "${0##*/} $*" >> TT/log\n'
tool('loginctl', '#!/bin/bash\ncase "$*" in show-seat*) cat TT/seat;; *LidClosed*) cat TT/lid 2>/dev/null || echo no;; lock-session*) echo "loginctl $*" >> TT/log; ([ -e TT/awake ] || { sleep .15; sed -i s/^LockedHint=.*/LockedHint=yes/ TT/session; }) >/dev/null 2>&1 &\n;; *--value) sed -n s/^LockedHint=//p TT/session;; *) cat TT/session;; esac\n')
tool('systemctl', ANY + '[ "$1" != show ] || { [[ $* == *docker* ]] && echo not-found || echo loaded; }\n')
tool('camera', '#!/bin/sh\necho "camera $*" >> TT/log\n')
tool('seal', '#!/bin/sh\n[ $1 = state ] && cat TT/secure || { echo "seal $*" >> TT/log; echo Restart; }\n')
tool('renew', '#!/bin/sh\n[ $1 = look ] || { echo "renew $*" >> TT/log; echo Done; exit; }; [ ! -e TT/noplace ] || { echo "The place does not answer"; exit 1; }; cat TT/desktop 2>/dev/null || true\n')
tool('systemd-run', '#!/bin/bash\necho "unit $*" >> TT/log\nwhile [ "$1" != -- ]; do shift; done; shift; "$@"\n')
tool('systemd-inhibit', '#!/bin/bash\nwhile [[ $1 == --* ]]; do shift; done; env --default-signal=PIPE "$@"\n'); tool('timedatectl', ANY); tool('hostnamectl', ANY); tool('sed', '#!/bin/bash\n[[ $* != *127* ]] || { echo "sed $*" >> TT/log; exit; }; exec /usr/bin/sed "$@"\n')
tool('state', '#!/bin/bash\n[ "$1" = list ] && printf "running now\\ntrip 1766900000 kept\\n20261227-211500 1766890000 before: install blender\\n" || echo "state $*" | tee -a TT/log\n')
tool('pacman', ANY + '''case " $* " in *" -Qu "*) cat TT/behind;; *" -Qq "*) while [ "$1" != -- ]; do shift; done; for n in "${@:2}"; do grep -xe "$n" TT/installed; done;;
  *" -S --needed --print-format "*) [ -e TT/lists/extra.db ] || exit 1; cat TT/old 2>/dev/null || cat TT/plan;; *" -Su --needed "*) cat TT/plan; echo '=core/glibc 3-1 9000000';;
  *" --print-format "*) cat TT/plan; [ ! -e TT/next ] || mv TT/next TT/plan;; *" --dbpath "*) [ ! -e TT/db/db.lck ] || { echo 'error: unable to lock database'; exit 1; }; [ ! -e TT/deaf ] || { touch TT/db/db.lck; exec sleep 20; };; *) echo "(1/1) installing"; printf '\\033[1mloud\\033[0m\\n'; sleep .3; cat TT/fail 2>/dev/null; [ ! -e TT/fail ];; esac\n''')
tool('flatpak', ANY + '''[ ! -e TT/noflat ] || { echo "error: Unable to load summary from remote flathub: Could not resolve hostname"; exit 1; }; case "$*" in *no.such.*) echo "error: Error searching remote flathub: Can't find ref no.such.Program"; exit 1;; *--show-metadata*) printf '[Application]\\nname=x\\n[Context]\\nshared=network;\\nfilesystems='; cat TT/files;;
  *runtime/*) printf 'ID: org.gnome.Platform\\nDownload Size: 380.1\\u00a0MB\\n';; remote-info*) printf '\\nThe Blender - Draws\\n\\n ID: x\\n Version: 4.3\\n Download Size: 508.8\\u00a0MB\\nInstalled Size: 1.2 GB\\n Runtime: org.gnome.Platform/x86_64/51\\n Commit: abc\\n';;
  info*) printf 'ID: x\\nInstalled: 1.2 GB\\n';; remote-ls*) cat TT/newer;; *) echo Installing;; esac\n'''); (T/'flat/app').mkdir(parents=True); (T/'files').write_text('host;\n'); (T/'newer').write_text('app/org.blender.Blender/x86_64/stable\nruntime/org.gnome.Platform/x86_64/51\n')
tool('send', 'import sys; open("TT/sent", "a").write(" ".join(sys.argv[1:]) + "\\n"); import os; bad = os.path.exists("TT/fail"); print("failed" if bad else "done"); sys.exit(bad)\n')
def put(name, text): (T/name).write_text(text)
def log(): t = (T/'log').read_text() if (T/'log').exists() else ''; (T/'log').unlink(missing_ok=True); return t
def session(user=0, state='active', locked='no', cls='user'): put('session', f'User={user}\nClass={cls}\nState={state}\nLockedHint={locked}\n')
put('seat', '2\n'); session(); put('behind', ''); put('installed', 'gtk4\nblender\n'); (T/'lists').mkdir(); put('lists/extra.db', ''); PLAN = '=extra/libfoo 1-1 0\n=extra/gimp 3.2-1 40000000\n'; put('plan', PLAN)
MINE = []        # the ends of the pipes that this check holds open
def keyboard(n, place, keys=(S, Y, 30)):
    d = T/'sys/devices'/place/f'input{n}/event{n}'; (d/'device/capabilities').mkdir(parents=True); bits = f'{sum(1 << k for k in keys):032x}'; (d/'device/capabilities/key').write_text(f'{int(bits[:16], 16):x} {int(bits[16:], 16):x}\n')
    (T/'class').mkdir(exist_ok=True); (T/'dev').mkdir(exist_ok=True); os.mkfifo(T/f'dev/event{n}'); (T/f'class/event{n}').symlink_to(d); MINE.append(os.open(T/f'dev/event{n}', os.O_RDWR | os.O_NONBLOCK)); return MINE[-1]
def press(fd, *keys, value=1):
    t = divmod(time.time_ns() // 1000, 10**6)
    for k in keys: os.write(fd, struct.pack('llHHi', *t, 1, k, value) + struct.pack('llHHi', *t, 0, 0, 0))
real, fake, mouse = keyboard(3, 'pci0/usb1'), keyboard(9, 'virtual/input'), keyboard(4, 'pci0/usb2', (272, 273))
os.environ['PATH'] = f'{BIN}:{os.environ["PATH"]}'; os.environ['TZ'] = 'UTC'
rootd.STATE, rootd.DB, rootd.LISTS, rootd.DEVICES, rootd.INPUTS, rootd.ASK = f'{BIN}/state', f'{T}/db', f'{T}/lists', f'{T}/dev', f'{T}/class', 3; rootd.admin = lambda uid: uid == 0; rootd.MAIL, rootd.SEND, rootd.CAMERA, rootd.RENEW, rootd.SEAL, rootd.FLATS = f'{T}/mail.sock', f'{BIN}/send', f'{BIN}/camera', f'{BIN}/renew', f'{BIN}/seal', f'{T}/flat'; rootd.OUT, rootd.SHUT = str(tool('out', ANY)), f'{T}/nobody'; rootd.SNAPS = f'{T}/snaps'
cli = tool('os-sys', (HERE.parent/'bin/os-sys').read_text().replace('/run/astrid/root.sock', f'{T}/root.sock').replace('/run/astrid/door/who.json', f'{T}/who.json').replace('/home/.astrid-guests', f'{T}/list'))

async def begin():
    root = rootd.Root(); (T/'root.sock').unlink(missing_ok=True)
    s = socket.socket(socket.AF_UNIX); s.bind(f'{T}/root.sock'); s.listen(); os.chmod(f'{T}/root.sock', 0o666); await asyncio.start_unix_server(root.client, sock=s, limit=1 << 16, cleanup_socket=False); return root
async def connect(*first):
    r, w = await asyncio.open_unix_connection(f'{T}/root.sock', limit=1 << 20)
    async def say(o): w.write((o if type(o) is bytes else json.dumps(o).encode()) + b'\n'); await w.drain()
    async def hear(t=8): l = await asyncio.wait_for(r.readline(), t); return json.loads(l) if l else None
    for o in first: await say(o)
    return say, hear, w
async def until(hear, key):
    while key not in (m := await hear()): assert m, key
    return m
def reading(): return sum(1 for f in glob.glob('/proc/self/fd/*') if os.path.realpath(f).startswith(f'{T}/dev')) - len(MINE)
async def hold(fd=real, t=1.3, keys=(S, Y)): press(fd, *keys); await asyncio.sleep(t); press(fd, *reversed(keys), value=0)
async def command(*a, keys=None, stop=False):
    p = await asyncio.create_subprocess_exec(cli, *a, stdout=-1, stderr=-2); out = b''
    if keys or stop:
        while b'Hold Super' not in out:
            l = await p.stdout.readline(); out += l; assert l, out
        await asyncio.sleep(.3); p.send_signal(2) if stop else await keys()
    out += (await p.communicate())[0]
    if stop: await asyncio.sleep(.3)        # the question is still being closed
    return p.returncode, out.decode()
async def questions():
    root = await begin()
    BLEND = {'do': 'propose', 'action': 'install', 'args': {'names': ['gimp']}}

    _, seen, _ = await connect({'do': 'watch'}); assert await seen() == {'pending': None} and reading() == 0
    code, out = await command('install', 'gimp', keys=hold); l = log()
    assert code == 0 and 'Install Gimp\n  extra/gimp 3.2-1, 40 MB\n  extra/libfoo 1-1, already fetched\n  $ pacman -S --needed --noconfirm --noprogressbar --color=never -- extra/gimp\nHold Super+Y' in out and 'Allowed' in out and out.endswith('Done\n') and '\033' not in out, (code, out)
    assert '\npacman -S --needed --noconfirm --noprogressbar --color=never -- extra/gimp\n' in l and '--unit=astrid-job-' in l and ' -U' not in l, l
    m = await until(seen, 'pending'); p = m['pending']; assert set(p) == {'id', 'title', 'lines', 'command', 'until', 'held', 'other'} and p['held'] == 0 and 0 < p['until'] - time.time() + 3 < 9
    held = []
    while (m := await seen()).get('pending'): held.append(m['pending']['held'])
    assert m == {'pending': None} and 6 <= len(held) <= 13 and held == sorted(held) and held[-1] < 1, held
    m = await until(seen, 'working'); assert m['working']['title'] == 'Install Gimp'; m = await until(seen, 'result'); assert m == {'working': None, 'result': {'title': 'Install Gimp', 'code': 0, 'note': 'Done'}} and reading() == 0
    step('allowed and done')

    # keys that do not count: down before the question, simulated, too short, with others. The one keyboard that is plugged in while the question is open does
    press(real, S, Y); say, hear, _ = await connect(BLEND); q = await hear(); assert set(q) == {'id', 'title', 'lines', 'command', 'until'}; await asyncio.sleep(.3); assert reading() == 1
    press(real, S, Y, value=0); await asyncio.sleep(.1); await hold(fake); await hold(t=.6); other = keyboard(5, 'pci0/usb3'); press(real, 29); press(real, S, Y); m = await hear(); assert m == {'id': q['id'], 'state': 'expired'}, m
    press(real, S, Y, 29, value=0); assert '--unit=astrid-job' not in log() and reading() == 0
    say, hear, _ = await connect(BLEND); q = await hear(); new = keyboard(6, 'pci0/usb4'); await asyncio.sleep(1.2); await hold(new); assert (await hear())['state'] == 'allowed'; assert (await until(hear, 'done'))['code'] == 0
    root.noes[0] = 0; say, hear, _ = await connect(BLEND); q = await hear(); press(real, S, Y); await asyncio.sleep(.3); press(real, S, Y, value=0); time.sleep(1.2)        # a short press while the helper is kept busy
    await asyncio.sleep(.2); await say({'do': 'refuse', 'id': q['id']}); assert (await until(hear, 'state'))['state'] == 'refused'; await asyncio.sleep(.2)
    step('keys that do not count')

    # one at a time, refusing, leaving, three times no
    root.noes[0] = 0; say, hear, _ = await connect(BLEND); q = await hear(); say2, hear2, _ = await connect(BLEND); assert 'open' in (await hear2())['error']
    await say2({'do': 'refuse', 'id': 'nope'}); assert 'error' in await hear2(); await say2({'do': 'refuse', 'id': q['id']}); assert await hear2() == {'ok': True} and (await hear())['state'] == 'refused'
    await say2({'do': 'refuse', 'id': q['id']}); assert 'error' in await hear2()                                   # used once
    code, out = await command('update', stop=True); assert code == 3 and 'Refused' in out, (code, out); await asyncio.sleep(.3)
    _, hear, w = await connect(BLEND); assert 'title' in await hear(); w.close(); await asyncio.sleep(.4); assert root.q is None and reading() == 0          # who asked has left
    code, out = await command('update'); assert code == 1 and 'Three questions' in out, out; root.rest[0] = 0; log()
    step('refused, left, paused')

    # nobody there: another person's session, a locked screen, locked while asking, no session at all
    for a in (dict(user=1000), dict(locked='yes'), dict(state='online'), dict(cls='greeter')): session(**a); code, out = await command('update'); assert code == 4, (a, out)
    put('seat', '\n'); session(); assert (await command('update'))[0] == 4; put('seat', '2\n')
    async def locks(): session(locked='yes'); await hold()
    code, out = await command('install', 'gimp', keys=locks); assert code == 3 and 'extra/gimp\n' not in log().replace(' --print-format', ''), out; session()
    step('nobody at the screen')

    # the plan: changed in between, not from the repositories, groups, needed by the system, half an update, already there, none
    root.noes[0] = 0; put('next', PLAN + '=extra/more 1-1 5\n'); code, out = await command('install', 'gimp', keys=hold); assert code == 1 and 'changed in the meantime' in out and '-- extra/gimp\n' not in log(), out
    for plan, do, words in ((PLAN + '=evil/x 1 1\n', 'install gimp', 'official'), (PLAN, 'install gnome', 'not the name of one package'), ('=local/gtk4 1 1\n=local/systemd 1 1\n', 'remove gtk4', 'systemd would go too'), (PLAN, 'remove gimp', 'gimp is not installed')):
        put('plan', plan); code, out = await command(*do.split()); assert code == 1 and words in out, out
    put('plan', '=local/gtk4 1 0\n'); code, out = await command('remove', 'gtk4', stop=True); assert code == 3 and '  gtk4 1\n' in out, out; await asyncio.sleep(.3)
    put('plan', ''); code, out = await command('install', 'gtk4'); assert code == 0 and 'Already installed' in out; code, out = await command('update'); assert code == 0 and 'up to date' in out; assert 'pacman -Sy --dbpath' in log()
    put('plan', PLAN); log()
    # half an update, a list that is old, or none, as on a new system: everything comes up to date in the same step. Never a new list alone for the system, or a program from an old one
    async def whole():
        root.noes[0] = 0; code, out = await command('install', 'gimp', keys=hold); l = log()
        return code == 0 and 'Install Gimp and update everything: 1 package\n  extra/gimp 3.2-1, 40 MB\n' in out and 'Restart' in out and '\npacman -Syu --needed --noconfirm --noprogressbar --color=never -- extra/gimp\n' in l and '\npacman -S --needed --noconfirm' not in l and all(f'--dbpath {T}/db' in x for x in l.splitlines() if x.startswith('pacman -Sy '))
    put('behind', 'gtk4 1 -> 2 [ignored]\nx 1 -> 2\n'); assert await whole(); put('behind', 'gtk4 1 -> 2 [ignored]\n'); assert not await whole()
    put('old', PLAN.replace('3.2', '3.1')); assert await whole(); (T/'old').unlink(); (T/'lists/extra.db').unlink(); assert await whole(); put('lists/extra.db', ''); put('behind', '')
    put('fail', 'error: failed retrieving file\n'); code, out = await command('install', 'gimp', keys=hold); assert code == 1 and 'could not be fetched' in out, out; (T/'fail').unlink()
    put('plan', ''.join(f'=core/p{i} 1-1 1000000\n' for i in range(40)) + '=core/linux 7-1 1000000\n'); code, out = await command('update', keys=hold); assert code == 0 and 'Update everything: 41 packages' in out and 'and 30 more, 41 MB in all' in out and 'Restart' in out, out; assert '\npacman -Syu --noconfirm' in log()
    # a new version of the desktop brings everything from Arch with it, also when its old engine keeps that out. Without an answer from there the rest goes on, and a note that is not as agreed counts for nothing
    note = 'astrid-desktop 202701020000\nsum ' + 'ef' * 32 + '\nsize 90000000\nA tour for the first start\n'; put('plan', PLAN); put('desktop', note); code, out = await command('update', keys=hold); l = log()
    assert code == 0 and 'Update everything: a new desktop and 2 packages\n  A new version of this desktop, 90 MB:\n  - A tour for the first start\n  extra/' in out and f'renew put {"ef" * 32}\n' in l and 'ProtectHome=no' in l and 'pacman -Syu' not in l, (out, l)
    put('plan', '=evil/x 1 1\n'); code, out = await command('update', stop=True); assert code == 3 and 'Update everything: a new desktop\n' in out, out; root.noes[0] = 0
    put('plan', PLAN); put('desktop', note.replace('\nsize', 'c\nsize')); code, out = await command('update', stop=True); assert code == 3 and 'a new desktop' not in out and 'cannot be read. Everything else' in out, out; root.noes[0] = 0
    put('noplace', ''); code, out = await command('update', stop=True); assert code == 3 and '2 packages\n' in out and 'The place does not answer. Everything else can be updated' in out, out; root.noes[0] = 0; (T/'noplace').unlink(); (T/'desktop').unlink(); log()
    # Secure Boot: what has to be done first is said, and nothing is asked before. Then the phrase of the disk is named in the question
    for now, code, words in ('on', 0, 'Secure Boot is on'), ('taken', 1, 'keys of its maker'), ('off', 1, 'switched off'), ('none', 1, 'has no Secure Boot'), ('ready', 1, 'os-sys install sbctl systemd-ukify'): put('secure', now); assert (got := await command('secure-boot'))[0] == code and words in got[1], got
    put('installed', 'gtk4\nblender\nsbctl\nsystemd-ukify\n'); log(); code, out = await command('secure-boot', keys=hold); assert code == 0 and 'the phrase of your disk, once' in out and 'seal on\n' in log() and out.endswith('with the phrase of your disk at hand\n'), out; put('installed', 'gtk4\nblender\n')
    # a network that swallows everything: a clear sentence, and the next question is heard
    put('plan', PLAN); put('deaf', ''); rootd.FETCH = 1; code, out = await command('install', 'gimp'); assert (code, out) == (1, 'The package servers do not answer. Check the network\n'), out
    (T/'deaf').unlink(); rootd.FETCH = 60; assert (await command('install', 'gimp', keys=hold))[0] == 0
    step('plans')

    for a, words, ran in (('service enable cups', 'Turn on printing, now and at every start', 'systemctl enable --now -- cups.socket'), ('service stop avahi-daemon', 'Stop Avahi', 'systemctl stop -- avahi-daemon.service avahi-daemon.socket'),
                          ('hostname thor', 'Name this computer thor', 'hostnamectl set-hostname thor\n'), ('timezone America/Chicago', 'America/Chicago', 'timedatectl set-timezone America/Chicago'), ('keep trip', 'takes the place', 'state keep trip'), ('goback trip', 'Dec 28, 5:33 AM', 'state goback trip')):
        root.noes[0] = 0; code, out = await command(*a.split(), keys=hold); l = log(); assert code == 0 and words in out and ran in l, (code, out, l)
    assert (await command('service', 'enable', 'docker'))[1] == 'Docker is not installed\n' and (await command('goback', 'nope'))[0] == 1
    # the camera: off at once and without a question, on only after the yes. And the script itself, on a bus of files: first every part may be used, then the first part of each camera is looked for
    code, out = await command('camera', 'off'); assert (code, out) == (0, 'The camera is off. No program finds it until you turn it on\n') and 'camera off' in log(), out
    code, out = await command('camera', 'on', stop=True); assert code == 3 and 'Turn the camera on' in out and 'camera on' not in log(), out; root.noes[8] = 0
    code, out = await command('camera', 'on', keys=hold); assert code == 0 and out.endswith('The camera is on\n') and 'camera on' in log(), out; assert (await command('camera'))[0] == (await command('camera', 'maybe'))[0] == 2
    bus = T/'rooted/sys/bus/usb'; D = bus/'devices'; parts = {'3-6:1.0': '0e 01', '3-6:1.1': '0e 02', '3-6:1.2': '0e 01', '3-6:1.4': 'fe 01', '1-1:1.0': '03 01'}
    for n, k in parts.items(): (D/n).mkdir(parents=True); (D/n/'bInterfaceClass').write_text(k[:2] + '\n'); (D/n/'bInterfaceSubClass').write_text(k[3:] + '\n'); (D/n/'authorized').write_text('1\n')
    def camera(word): return subprocess.run(['sh', pathlib.Path(rootd.__file__).parent/'camera', word], env={'ROOT': str(T/'rooted'), 'PATH': os.environ['PATH']}).returncode, {n: (D/n/'authorized').read_text().strip() for n in parts}
    off = T/'rooted/var/lib/astrid/camera-off'; assert camera('off') == (0, {n: '01'[k[:2] != '0e'] for n, k in parts.items()}) and off.exists(); assert camera('on') == (0, dict.fromkeys(parts, '1')) and not off.exists() and (bus/'drivers_probe').read_text() in ('3-6:1.0\n', '3-6:1.2\n'); assert camera('x')[0] == 2
    code, out = await command('states'); assert code == 0 and 'trip' in out and 'before: install blender' in out; assert (await command('service', 'enable'))[0] == (await command())[0] == (await command('remove'))[0] == 2
    say, hear, _ = await connect({'do': 'states'}); m = await hear(); assert m['running'] == 'now' and m['states'][0] == {'name': 'trip', 'when': 1766900000, 'why': 'kept', 'size': None}
    step('services, names, states')

    # on a terminal the held Y is typed as well, and still is for a moment after the yes: nothing of it is left there as the beginning of the next command
    root.noes[0] = 0; mine, theirs = os.openpty(); was = termios.tcgetattr(theirs); p = await asyncio.create_subprocess_exec('setsid', '--ctty', cli, 'keep', 'trip', stdin=theirs, stdout=-1)
    while b'Hold Super' not in await p.stdout.readline(): pass
    async def typing():
        for _ in range(55): os.write(mine, b'y'); await asyncio.sleep(.03)
    await asyncio.gather(typing(), hold(), p.wait()); os.write(mine, b'\n'); left = os.read(theirs, 999); assert p.returncode == 0 and left == b'\n' and termios.tcgetattr(theirs) == was, left
    step('the held key is no letter')

    # Flathub: what it can use stands there before the yes; what is there, what is not; and the update that takes both along
    root.noes[0] = 0; code, out = await command('app', 'org.blender.Blender', keys=hold); l = log(); assert code == 0 and 'Install The Blender\n  org.blender.Blender 4.3 from Flathub, 508.8 MB to fetch, 1.2 GB on the disk\n  With it comes org.gnome.Platform, 380.1 MB to fetch, which others from there use too\n  It can use all your files and the network\n  So it is as free as a program from Arch\n  $ flatpak install --system --noninteractive flathub org.blender.Blender\n' in out, out; assert '\nflatpak install --system --noninteractive flathub org.blender.Blender\n' in l and 'astrid-ask-' in l
    async def more(): put('files', 'host;/x;\n[Session Bus Policy]\norg.freedesktop.secrets=talk\n'); await hold()
    code, out = await command('app', 'org.blender.Blender', keys=more); assert code == 1 and 'changed in the meantime' in out and 'flatpak install' not in log(), out
    code, out = await command('app', 'no.such.Program'); assert (code, out) == (1, 'Flathub has nothing with this name\n'), out; code, out = await command('app-remove', 'org.gimp.GIMP'); assert (code, out) == (1, 'org.gimp.GIMP is not installed\n')
    (T/'flat/app/org.gimp.GIMP').mkdir(); assert await command('app', 'org.gimp.GIMP') == (0, 'Already installed: org.gimp.GIMP\n'); code, out = await command('app-remove', 'org.gimp.GIMP', keys=hold); assert code == 0 and 'Remove GIMP\n  org.gimp.GIMP, 1.2 GB\n  What it saved in your home stays\n' in out and '\nflatpak uninstall --system --noninteractive org.gimp.GIMP\n' in log(), out
    put('plan', '=core/zlib 1-1 1000000\n'); code, out = await command('update', keys=hold); l = log(); assert code == 0 and 'Update everything: 1 package and 2 from Flathub\n  core/zlib 1-1, 1 MB\n  From Flathub: Blender, Platform\n' in out and l.index('\npacman -Syu') < l.index('\nflatpak update --system --noninteractive\n'), out
    put('plan', ''); code, out = await command('update', keys=hold); assert code == 0 and 'Update everything: 2 from Flathub' in out and 'From Flathub: Blender, Platform\n' in out and '\npacman -Syu' not in log(), out; put('newer', ''); assert 'up to date' in (await command('update'))[1]; put('noflat', ''); code, out = await command('update'); assert code == 0 and 'Flathub does not answer' in out, out; assert (r := await command('app', 'org.blender.Blender')) == (1, 'Flathub does not answer. Check the network\n'), r; (T/'noflat').unlink(); put('plan', PLAN); log()
    step('Flathub')

    # letters: a made-up mail service. The question shows what it says, and the letter goes only when it still says the same after the yes
    says = [LETTER := {'title': 'Send this letter', 'head': 'To Ana Reyes <ana@example.org>\nCc <theo@example.net>', 'lines': ['Rack 12 on Tuesday. 31 words, no files. From you@example.org', '"Yes, Tuesday works. …"'], 'hash': 'ab' * 32}]; heard = []
    async def mail(r, w): heard.append(json.loads(await r.readline())); w.write((says[0] if type(says[0]) is bytes else json.dumps(says[0]).encode()) + b'\n'); await w.drain(); len(says) > 1 and says.pop(0); w.close()
    SENDS = {'do': 'propose', 'action': 'send', 'args': {'id': 'a1b2c3d4'}}; _, hear, _ = await connect(SENDS); assert 'Mail does not answer' in (await hear())['error']; await asyncio.start_unix_server(mail, f'{T}/mail.sock')
    async def asks(end=hold): _, hear, _ = await connect(SENDS); q = await hear(); assert q.get('title') == 'Send this letter', q; await end(); return q, await until(hear, 'done') if end is hold else await until(hear, 'state')
    async def refuses(): say, _, _ = await connect({'do': 'refuse', 'id': root.q.id}); await asyncio.sleep(.2)
    q, m = await asks(); assert q['command'] == LETTER['head'] and q['lines'] == LETTER['lines'] and m['code'] == 0 and m['note'] == 'Sent' and (T/'sent').read_text() == f'a1b2c3d4 {"ab" * 32}\n' and heard == [{'do': 'letter', 'draft': 'a1b2c3d4'}] * 2 and '--description=Sends a letter' in log(), (q, m)
    says[:] = [LETTER, LETTER | {'hash': 'cd' * 32}]; q, m = await asks(); assert m['code'] == 1 and 'changed in the meantime' in m['note']; says[:] = [LETTER, LETTER | {'head': 'To <x@evil.example>'}]; assert (await asks())[1]['code'] == 1; says[:] = [LETTER]; put('fail', ''); assert (await asks())[1]['note'] == 'Mail says how it went'; (T/'fail').unlink(); assert len((T/'sent').read_text().splitlines()) == 2
    for bad in ({'error': 'The letter changed meanwhile'}, {}, [], b'{', b'x' * 70000, b'[' * 60000, LETTER | {'hash': 'x'}, LETTER | {'hash': 1}, LETTER | {'head': ''}, LETTER | {'head': 'To \u202eana'}, LETTER | {'lines': 'x'}, LETTER | {'lines': [1]}, LETTER | {'title': None}): says[:] = [bad]; _, hear, _ = await connect(SENDS); m = await hear(); assert set(m) == {'error'} and ('meanwhile' in m['error']) == (type(bad) is dict and 'error' in bad), (bad, m)
    # three installations with no yes do not lock a letter; a letter that nobody answered is no no, and Mail that closed its window is none; three real ones are, and lock nothing else
    says[:] = [LETTER]; root.noes[:] = [0] * 8
    for _ in range(3): assert (await command('install', 'gimp', stop=True))[0] == 3; await asyncio.sleep(.2)
    assert 'Three questions' in (await command('update'))[1]; assert (await asks())[1]['code'] == 0
    async def nothing(): pass
    rootd.ASK = 1
    for _ in range(3): assert (await asks(nothing))[1]['state'] == 'expired'
    rootd.ASK = 3
    for _ in range(4): _, hear, w = await connect(SENDS); assert (await hear()).get('title') == 'Send this letter'; w.close(); await asyncio.sleep(.3)
    for _ in range(3): assert (await asks(refuses))[1]['state'] == 'refused'; await asyncio.sleep(.2)
    _, hear, _ = await connect(SENDS); assert (await hear())['error'] == 'The next question can come in 5 minutes. The letter is kept'; root.rest[0] = 0; assert (await command('install', 'gimp', keys=hold))[0] == 0; root.rest[1] = 0
    # a keyboard that does not count is said while it is there
    _, seen, w = await connect({'do': 'watch'}); await seen(); _, hear, w2 = await connect(SENDS); await hear(); await asyncio.sleep(.5); assert root.q.shown['other']; (T/'class/event9').unlink(); await asyncio.sleep(1.3); assert root.q.shown['other'] is False; l = []
    while (m := await seen()).get('pending'): l.append(m['pending']['other'])
    assert l[0] is False and l[1] is True and l[-1] is False and len(l) < 6, l
    step('letters')

    # a button that desk wants to press: the yes is all there is to it. Three questions without one lock no letter and no change, and theirs do not lock it
    def button(name='Place order', window='Firefox, shop.example'): return {'do': 'propose', 'action': 'press', 'args': {'name': name, 'window': window}}
    log(); say, hear, _ = await connect(button()); q = await hear(); assert (q['title'], q['lines'], q['command']) == ('Press in Firefox, shop.example: “Place order”', ['Astrid wants to press this button in Firefox, shop.example. Without your yes nothing is pressed'], 'Place order'), q
    await hold(fake); await asyncio.sleep(.2); assert root.q.shown; await hold(); assert (await hear())['state'] == 'allowed' and (m := await hear())['done'] and m['code'] == 0 and '--unit' not in log(), m
    _, hear, _ = await connect(button('')); q = await hear(); assert (q['title'], q['command']) == ('Press in Firefox, shop.example: something without a name', 'No name'), q; await refuses(); assert (await hear())['state'] == 'refused'
    rootd.ASK = 1; _, hear, _ = await connect(button()); assert 'title' in await hear() and (await hear())['state'] == 'expired'; await asyncio.sleep(.2); _, hear, w = await connect(button()); await hear(); w.close(); await asyncio.sleep(.3); rootd.ASK = 3
    _, hear, _ = await connect(button()); assert (await hear())['error'] == 'Three questions in a row had no yes. The next one can come in 5 minutes'
    assert (await asks())[1]['code'] == 0 and (await command('install', 'gimp', keys=hold))[0] == 0; root.rest[2] = 0; root.rest[:2] = [time.monotonic() + 99] * 2; _, hear, _ = await connect(button()); assert 'title' in await hear(); await refuses(); root.rest[:] = [0] * 8; root.noes[:] = [0] * 8
    step('buttons')

    # everybody was put out: one question brings them back, a simulated key does not. Nobody was: there is nothing to do. Refusals of this one lock nothing else, and those of others not this
    again = {'do': 'propose', 'action': 'let-again', 'args': {}}; root.rest[:] = [0] * 8; root.noes[:] = [0] * 8; log()
    _, hear, _ = await connect(again); m = await hear(); assert m == {'done': True, 'code': 0, 'note': 'Nobody is kept out'}, m
    put('nobody', 'Everybody is out: evil words\n\n'); os.utime(T/'nobody', (1766900000, 1766900000)); _, hear, _ = await connect(again); q = await hear()
    assert (q['title'], q['command']) == ('Let your devices in again', f'{BIN}/out again') and q['lines'] == ['Everybody was put out Dec 28, 5:33 AM', 'Your own devices can come in again as before'], q
    await hold(fake); await asyncio.sleep(.2); assert root.q.shown and 'out again' not in log(); await hold(); assert (await hear())['state'] == 'allowed' and (await until(hear, 'done'))['note'] == 'Done' and '\nout again\n' in log()
    root.rest[:3] = [time.monotonic() + 99] * 3
    for _ in range(3): _, hear, _ = await connect(again); assert 'title' in await hear(); await refuses(); assert (await hear())['state'] == 'refused'; await asyncio.sleep(.1)
    _, hear, _ = await connect(again); assert 'Three questions' in (await hear())['error']; root.rest[:3] = [0] * 3; assert (await command('install', 'gimp', keys=hold))[0] == 0; root.rest[3] = 0
    # back to a state that knows no wall: that is said before the yes. To one that knows it, or with nobody put out, there is nothing to say
    for told in True, False, False:
        assert ('Your other devices can come in again after this' in (await command('goback', 'trip', keys=hold))[1]) is told, told
        if told: p = T/f'snaps/trip{rootd.OUT}'; p.parent.mkdir(parents=True); p.touch()
        else: shutil.rmtree(T/'snaps', True); (T/'nobody').unlink(missing_ok=True)
    step('let in again')

    # too long, half a line, a stranger. And everybody else is still served
    _, hear, w = await connect(); w.write(b'x' * 70000); assert (await hear()) == {'error': 'Too long'} and await hear() is None
    say, hear, _ = await connect(b'{"do":"allow"}', b'\0\0', {'do': 'states'}); assert 'error' in await hear() and 'error' in await hear() and 'states' in await hear()
    _, hear, w = await connect(); w.write(b'{"do"'); assert await hear() is None
    p = await asyncio.create_subprocess_exec(sys.executable, '-c', f'import socket; s = socket.socket(socket.AF_UNIX); s.connect("{T}/root.sock"); s.sendall(b"{{\\"do\\":\\"states\\"}}\\n"); print(s.recv(999))', stdout=-1, user=65534)
    assert b'Not for you' in (await p.communicate())[0]
    step('strangers and nonsense')
# ---- the page for the person's own devices. root/out is the real one, with a Tailscale, a firewall and units that are made up
tool('tailscale', '''#!/usr/bin/python3 -I
import json, os, sys
F, a = 'TT/ts.json', sys.argv[1:]; d = json.load(open(F)); bad = open('TT/ts-bad').read().split('\\n') if os.path.exists('TT/ts-bad') else []; open('TT/log', 'a').write('tailscale ' + ' '.join(a) + '\\n')
if any(b and (' '.join(a) + '$').startswith(b) for b in bad) or 'all' in bad: 'once' in bad and os.remove('TT/ts-bad'); print('error: it does not want to', file=sys.stderr); sys.exit(1)
if a[:2] == ['set', '--shields-up=false'] and os.path.exists('TT/meanwhile'): os.rename('TT/meanwhile', 'TT/held/x'); os.system('TT/bin/out-real')
if a == ['serve', 'reset'] and os.path.exists('TT/closing'): os.rename('TT/closing', 'TT/held/x'); os.system('TT/bin/out-real'); d = json.load(open(F))
P, H = d['prefs'], d['status']['Self'].get('DNSName', '').rstrip('.') + ':443'
if a[0] == 'status': print(json.dumps(d['status'], indent=2))
elif a == ['debug', 'prefs']: print(json.dumps({k: v for k, v in P.items() if v != '' or k != 'OperatorUser'}, indent='\\t'))
elif a[0] == 'set':
    for k, v in (x[2:].split('=') if '=' in x else (x[2:], 'true') for x in a[1:]): k = {'operator': 'OperatorUser', 'shields-up': 'ShieldsUp', 'ssh': 'RunSSH'}[k]; P[k] = v if k == 'OperatorUser' else v == 'true'
elif a == ['serve', 'status', '--json']: print(json.dumps(d['serve'], indent=2))
elif a[:2] == ['serve', '--bg'] and os.path.exists('TT/cut'): os.system('/usr/bin/pkill -9 -f TT/bin/out-real')
elif a[:2] == ['serve', '--bg']: assert a[2].startswith('unix:/') and len(a) == 3; d['serve'].setdefault('TCP', {})['443'] = {'HT' 'TPS': True}; d['serve'].setdefault('Web', {}).setdefault(H, {'Handlers': {}})['Handlers']['/'] = {'Proxy': a[2]}
elif a == ['serve', 'reset']: d['serve'] = {}
elif a == ['serve', '--yes', '--https=443', '--set-path=/', 'off']:
    h = d['serve']['Web'][H]['Handlers']; del h['/']
    if not h: del d['serve']['Web'][H], d['serve']['TCP']['443']; d['serve'] = {k: v for k, v in d['serve'].items() if v}
elif a[0] == 'cert': assert a[1:3] == ['--cert-file=-', '--key-file=-'] and a[3] + ':443' == H; print('-----BEGIN PRIVATE KEY-----')
else: sys.exit('error: what is ' + ' '.join(a))
json.dump(d, open(F + '.new', 'w')); os.replace(F + '.new', F)        # whole, as it may be read while this still writes
if a[:2] == ['set', '--shields-up=false'] and os.path.exists('TT/late'): os.remove('TT/late'); sys.exit(1)        # nobody waited for it any more, and it did it all the same
''')
def ts(f=None): d = json.loads((T/'ts.json').read_text()); f and (f(d), put('ts.json', json.dumps(d))); return d
def fresh_ts(): put('ts.json', json.dumps({'prefs': {'ShieldsUp': False, 'RunSSH': True, 'OperatorUser': 'tess', 'ControlURL': 'x'}, 'serve': {}, 'status': {'BackendState': 'Running', 'Self': {'DNSName': 'laptop.made-up.ts.net.'}, 'CertDomains': ['laptop.made-up.ts.net']}}))
OURS = {'TCP': {'443': {'HTTPS': True}}, 'Web': {'laptop.made-up.ts.net:443': {'Handlers': {'/': {'Proxy': rootd.PAGE}}}}}
real_out = (HERE/'out').read_text()
for a, b in (('/etc/astrid/nobody', f'{T}/nobody'), ('/etc/astrid/door', f'{T}/open'), ('PATH=/usr/bin', f'PATH={BIN}:/usr/bin:/usr/sbin'), ('/run/astrid-out.', f'{T}/out.'), ('/run/astrid/out/*', f'{T}/held/*'), ('/usr/lib/astrid/uses', f'{BIN}/uses'), ('/run/astrid-root/left.json', f'{T}/left.json')): assert a in real_out, a; real_out = real_out.replace(a, b)
(tool('out-real', '')).write_text(real_out); tool('nft', '#!/bin/bash\necho "nft $*" >> TT/log\n[ "$1" != -f ] || { cat >/dev/null; touch TT/wall; }; [ "$1" != destroy ] || { [ ! -e TT/nofire ] || exit 1; rm -f TT/wall; [ ! -e TT/last ] || { mv TT/last TT/held/x; TT/bin/out-real; }; }\n'); tool('uses', '#!/bin/bash\ncat TT/inside\n'); tool('pkill', ANY); tool('ss', ANY); tool('sync', ANY); (T/'held').mkdir(); (T/'list').mkdir(); put('inside', '')
tool('knows', '#!/usr/bin/python3 -I\nimport sys; open("TT/log", "a").write("knows " + " ".join(sys.argv[1:]) + "\\n"); sys.exit(sys.argv[1:] != ["root", "nonull"] or sys.stdin.buffer.read() != b"right words\\0")\n')
unlocked = tool('unlocked', (HERE/'unlocked').read_text().replace('/run/astrid-root/', f'{T}/').replace('/run/astrid/root.sock', f'{T}/root.sock').replace('/usr/bin/socat', f'{BIN}/socat')); tool('socat', ANY + 'tee TT/brought | /usr/bin/socat "$@"\n')
def out(*a, code=0): p = subprocess.run([BIN/'out-real', *a], capture_output=True, text=True); assert p.returncode == code, (a, p); return p.stdout.strip()
def held(who='Everybody is out: Phone'): put('inside', who and who + '\n'); put('held/x', ''); out(); assert (T/'nobody').exists() == (T/'wall').exists() == bool(who) and not os.listdir(T/'held')
def before(): d = ts(); return d['prefs']['OperatorUser'] == 'tess' and d['serve'] == {} and not (T/'open').exists() and not (T/'open.shut').exists()
def is_open(): d = ts(); return d['prefs']['OperatorUser'] == '' and d['serve'] == OURS and (T/'open').read_text() == 'https://laptop.made-up.ts.net/\n--operator=tess\n' and not (T/'open.shut').exists()

def hanging():
    "Whoever holds Escape waits for nobody: all that this asks hangs, and somebody else is just changing Tailscale. First the wall, then the rest"
    H = T/'slow'; (H/'held').mkdir(parents=True); (H/'bin').mkdir(); tool('out-real', '', H/'bin').write_text(real_out.replace(str(T), str(H))); N = H/'nobody'
    for n in 'nft', 'pkill', 'loginctl', 'ss': tool(n, '#!/bin/sh\n[ "$1" != -f ] || cat > TT/slow/wall\n', H/'bin')
    tool('uses', '#!/bin/sh\nexec sleep 30\n', H/'bin'); tool('systemctl', '#!/bin/sh\n[ "$1" = kill ] || exec sleep 30\n', H/'bin'); lock = subprocess.Popen(['flock', H/'out.lock', 'sleep', '60'], start_new_session=True)
    try:
        for hangs, most in ('debug', 12), ('set', 22):        # 7 and 15 s, with every limit reached
            tool('tailscale', f'#!/bin/sh\n[ $1 != {hangs} ] || exec sleep 30\n[ $1 != debug ] || printf \'\\t"ShieldsUp": false,\\n\'\n', H/'bin'); (H/'held/x').touch(); at = time.time(); subprocess.run([H/'bin/out-real'], timeout=most, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            assert (H/'wall').stat().st_mtime - at < 5 and not os.listdir(H/'held') and N.read_text() == 'Everybody is out\n' + '--shields-up=false' * (hangs == 'set') + '\n', (hangs, N.read_text()); N.unlink(); (H/'wall').unlink()
    finally: os.killpg(lock.pid, 9); lock.wait()

async def page():
    os.umask(0o077); was, rootd.OUT = rootd.OUT, f'{BIN}/out-real'; rootd.OPEN, rootd.GUESTS, rootd.GATE, rootd.WAITS, rootd.KNOWS, rootd.PLUG, rootd.WAIT, rootd.SOON, rootd.LEFT, rootd.HELD, rootd.POWER = f'{T}/open', f'{T}/list/guests.json', f'{T}/door.sock', f'{T}/waits', f'{BIN}/knows', f'{T}/gst-{{}}', 60, 2, f'{T}/left.json', f'{T}/out.held', f'{T}/battery*'; put('gst-va', ''); fresh_ts(); root = await begin()
    DOOR = {'do': 'propose', 'action': 'door', 'args': {'open': True}}; SHUT = {'do': 'propose', 'action': 'door', 'args': {'open': False}}; L = T/'list/guests.json'; log()
    async def says(o): _, hear, w = await connect(o); m = await hear(20); w.close(); await asyncio.sleep(.05); return m
    async def yes(o, end=hold): _, hear, _ = await connect(o); q = await hear(); assert 'title' in q, q; await end(); m = await until(hear, 'state'); return q, m if m['state'] != 'allowed' else await until(hear, 'done')

    # each reason why it cannot be opened, in its own words, and nothing was touched
    assert 'os-sys install gst-plugin-pipewire gst-plugin-va' in (await says(DOOR))['error'], 'no picture without them'; put('gst-pipewire', '')
    put('nobody', 'x\n\n'); assert await says(DOOR) == {'error': 'Nobody gets in right now. Let your devices in again first'}; (T/'nobody').unlink()
    off, dead, https = 'Tailscale is off. Open a terminal and type tailscale up, then try again', 'Tailscale is off. Open a terminal and type os-sys service start tailscaled', 'Tailscale has no https yet. Turn it on at its page, then open yours here'
    for f, words in ((lambda d: d['status'].update(BackendState='Stopped'), off), (lambda d: d['status'].update(BackendState='NeedsLogin', Self={}), 'Tailscale is not set up on this laptop yet. Open a terminal and type astrid-first'), (lambda d: d['status']['Self'].update(Tags=['tag:x']), 'This laptop belongs to no account in Tailscale, so no device could be yours'),
                     *((lambda d, n=n: d['status']['Self'].update(DNSName=n), off) for n in ('', 'laptop', 'lap top.ts.net.', '-x.ts.net.', 'x.ts.net\nsafe.ts.net.', 'x;y.ts.net.'))): fresh_ts(); ts(f); m = await says(DOOR); assert m == {'error': words}, (m, words)
    for l in (None, [], ['other.made-up.ts.net']): fresh_ts(); ts(lambda d: d['status'].update(CertDomains=l)); assert await says(DOOR) == {'error': https, 'at': 'https://login.tailscale.com/admin/dns'}
    code, text = await command('door', 'open'); assert code == 1 and text == f'{https} https://login.tailscale.com/admin/dns\n', text; fresh_ts(); put('ts-bad', 'status'); assert await says(DOOR) == {'error': dead}; put('ts-bad', 'serve status'); assert await says(DOOR) == {'error': dead}; (T/'ts-bad').unlink()
    W = 'laptop.made-up.ts.net:443'
    for x in ({'TCP': {'443': {'HTTPS': True}}, 'Web': {W: {'Handlers': {'/': {'Proxy': 'http://127.0.0.1:3000'}}}}}, {'TCP': {'22': {'TCPForward': '127.0.0.1:22'}}}, OURS | {'AllowFunnel': {W: True}}, {'TCP': OURS['TCP'], 'Web': {W: {'Handlers': {'/': {'Proxy': rootd.PAGE}, '/x': {'Text': 'x'}}}}}, OURS | {'Foreground': {'a': OURS}}, OURS | {'TCP': OURS['TCP'] | {'8443': {'HTTPS': True}}}):
        ts(lambda d: d.update(serve=x)); d = ts(); assert await says(DOOR) == {'error': 'Tailscale already shows something else from this laptop, so nothing was changed. See: tailscale serve status'} and ts() == d, x
    assert not any(w in (l := log()) for w in ('tailscale set', '--bg', 'reset', 'off\n', 'unit ')), l; fresh_ts(); step('why the page does not open')

    # the question shows both names as Tailscale says them, and each half that fails is undone
    q, m = await yes(DOOR); assert (q['title'], q['command']) == ('Open a page for your own devices', f'{BIN}/out-real open laptop.made-up.ts.net && {BIN}/out-real certificate laptop.made-up.ts.net') and q['lines'][:4] == ['Everybody can read these two names in a public list of web addresses, also after you close the page:', 'laptop', 'made-up.ts.net', 'Your phone needs the Tailscale app, signed in to your own account. No device gets in before you let it in here'], q
    assert m['code'] == 0 and m['note'] == 'The page is open' and is_open(), (m, ts()); l = log(); assert l.index('tailscale set --operator=\n') < l.index('tailscale serve --bg') < l.index('systemctl start astrid-door.socket') < l.index('tailscale cert') and 'PRIVATE' not in str(m), l
    assert await says(DOOR) == {'done': True, 'code': 0, 'note': 'The page for your devices is open already'}; m = await says({'do': 'propose', 'action': 'hostname', 'args': {'name': 'thor'}}); assert 'Close the page first' in m['error'], m
    CLOSED = {'done': True, 'code': 0, 'note': 'The page is closed. No device can look from outside'}; put('list/guests.json', '[]'); assert await says(SHUT) == CLOSED and before() and 'systemctl stop astrid-door.socket astrid-door.service' in log(); assert await says(SHUT) == CLOSED and before()        # also twice
    _, hear, _ = await connect(DOOR); await hear(); await hold(fake); assert root.q.shown and before(); ts(lambda d: (d['status'].update(CertDomains=['other.made-up.ts.net']), d['status']['Self'].update(DNSName='other.made-up.ts.net.'))); await hold(); m = await until(hear, 'done'); assert m['code'] == 1 and 'changed in the meantime' in m['note'] and before(), m; fresh_ts()
    for bad in ('set --operator=$', 'serve --bg'): put('ts-bad', bad); m = (await yes(DOOR))[1]; assert m['code'] == 1 and m['note'] == 'Tailscale did not open the page, so everything is as before. error: it does not want to' and before(), (bad, m, ts())
    put('ts-bad', 'cert'); m = (await yes(DOOR))[1]; assert m['code'] == 0 and m['note'] == 'The page is open. Wait a few minutes before you open it on your phone' and is_open(), m; root.noes[4] = 0
    # Tailscale is off while the page is closed: the door shuts at once, the rest is done at the next start of Tailscale. The same when only half was undone
    put('ts-bad', 'all'); assert await says(SHUT) == CLOSED and not (T/'open').exists() and (T/'open.shut').exists(); (T/'ts-bad').unlink(); out(); assert before(), ts(); await yes(DOOR); put('ts-bad', 'set --operator=tess'); await says(SHUT); d = ts(); assert d['serve'] == {} and d['prefs']['OperatorUser'] == '' and (T/'open.shut').exists(); (T/'ts-bad').unlink()
    await yes(DOOR); assert is_open(), ts(); await says(SHUT); assert before()        # opened again before the rest was done: what stood there first is not forgotten
    ts(lambda d: d['prefs'].update(OperatorUser='')); await yes(DOOR); await says(SHUT); assert ts()['prefs']['OperatorUser'] == '' and ts()['serve'] == {} and not (T/'open.shut').exists(); fresh_ts()        # there was none
    await yes(DOOR); ts(lambda d: d['serve']['Web'][W]['Handlers'].update({'/x': {'Text': 'x'}})); await says(SHUT); assert ts()['serve'] == {'TCP': {'443': {'HTTPS': True}}, 'Web': {W: {'Handlers': {'/x': {'Text': 'x'}}}}}; fresh_ts(); ts(lambda d: d.update(serve={'TCP': {'22': {'TCPForward': 'x'}}})); await says(SHUT); assert ts()['serve'], 'what is not ours stays'; fresh_ts()
    # after a new name of the laptop our page stands under the old one: alone, beside a page of the person, or beside our new one. What stands under the name of today is taken away only if it is ours
    old, mine = {'old.made-up.ts.net:443': OURS['Web'][W]}, {'Handlers': {'/': {'Proxy': 'http://127.0.0.1:3000'}}}
    for now, left in ({}, None), ({W: mine}, old | {W: mine}), ({W: OURS['Web'][W]}, old): await yes(DOOR); ts(lambda d: d.update(serve={'TCP': OURS['TCP'], 'Web': old | now})); await says(SHUT); assert ts()['serve'].get('Web') == left and ts()['prefs']['OperatorUser'] == 'tess' and not (T/'open.shut').exists(), ts(); fresh_ts()
    put('cut', ''); out('open', 'laptop.made-up.ts.net', code=-9); (T/'cut').unlink(); assert not (T/'open').exists() and (T/'open.shut').exists() and not ts()['prefs']['OperatorUser'], 'the power went in the middle: nobody may take it for open'; out(); assert before()
    step('the page opens and closes')

    WAS = '--shields-up=false --ssh=true --operator=tess'; quiet = lambda: (p := ts()['prefs'])['ShieldsUp'] and not p['RunSSH'] and not p['OperatorUser']; loud = lambda: (p := ts()['prefs'])['RunSSH'] and not p['ShieldsUp']
    # a held Escape, and in again: page, list and operator are as before. Closed or opened in between, too
    await yes(DOOR); put('list/guests.json', '[{"id": "nOther", "counts": true, "since": 1}]'); held(); p = ts()['prefs']; assert p['ShieldsUp'] and not p['RunSSH'] and not p['OperatorUser'] and 'systemctl stop astrid-door.socket' in log(); assert await says(DOOR) == {'error': 'Nobody gets in right now. Let your devices in again first'}
    out('again'); assert is_open() and 'nOther' in L.read_text() and not (T/'wall').exists() and 'systemctl start astrid-door.socket' in log() and (ts()['prefs']['ShieldsUp'], ts()['prefs']['RunSSH']) == (False, True), ts()
    held(); await says(SHUT); assert ts()['serve'] == OURS and ts()['prefs']['OperatorUser'] == '' and (T/'open.shut').exists(); out('again'); assert before() and not ts()['prefs']['ShieldsUp'], ts(); held(); assert ts()['prefs']['OperatorUser'] == ''; put('open', 'https://laptop.made-up.ts.net/\n--operator=tess\n'); out('again'); assert ts()['prefs']['OperatorUser'] == '', 'half open: no operator'; await says(SHUT); assert before()
    held(''); assert before(); put('nobody', 'x\n\n'); assert 'nothing was changed' in out('open', 'laptop.made-up.ts.net', code=1) and before(); (T/'nobody').unlink()
    # the disk is full, and so is Tailscale's: the wall stands all the same, and how Tailscale was before is not lost. Written down before anything waits for Tailscale: the power may go at any time
    for there_ in False, True:
        if there_: held(); was_ = (T/'nobody').read_text()        # a second Escape leaves what stood there
        (T/'nobody.new').symlink_to('/dev/full'); log(); held(); assert (T/'nobody').read_text() == (was_ if there_ else '') and ts()['prefs']['ShieldsUp'] and not ts()['prefs']['OperatorUser'], ts(); l = log(); assert l.index('sync') < l.index('tailscale'), l
        for _ in range(2): out(); assert (T/'nobody').read_text() == (was_ if there_ else '') and quiet()        # still full, at later starts
        (T/'nobody.new').unlink(); there_ or out(); assert WAS in (T/'nobody').read_text(); out('again'); assert before() and loud(), ts()
    (T/'nobody.new').symlink_to('/dev/full'); held(); out(); out('again'); (T/'nobody.new').unlink(); assert before() and loud() and not (T/'out.was').exists(), ('in again while it is still full', ts())
    # Tailscale refuses, or has no answer: it is set quiet again at once, and at each later start, also when somebody changed it. How it was before is asked once, and never becomes how this left it
    kept = lambda: (T/'nobody').read_text().split('\n')[1]
    for bad in 'set --shields-up', 'debug prefs':
        put('ts-bad', f'{bad}\nonce'); held(); assert quiet() and kept() == WAS, (bad, 'at once', ts()); out('again'); assert before() and loud(), ts()
        put('ts-bad', bad); held(); out(); assert loud() and kept() == (WAS if 'set' in bad else ''), (bad, kept()); (T/'ts-bad').unlink(); out(); assert quiet() and kept() == WAS, (bad, 'at a later start', ts(), kept())
        for again_ in out, held, out: ts(lambda d: d['prefs'].update(ShieldsUp=False, OperatorUser='tess')); log(); again_(); assert quiet() and kept() == WAS and 'debug prefs' not in log(), (bad, ts(), kept())
        out(); assert quiet() and kept() == WAS; out('again'); assert before() and loud(), ts()
    # Escape is held while Tailscale takes its time to let everybody in again: nobody is let in, also if nobody was here to be put out
    for in_ in 'Everybody is out: Phone\n', '':
        held(); put('inside', in_); put('meanwhile', ''); log(); assert out('again', code=1) == 'Escape was held in the meantime, so nobody was let in' and (T/'wall').exists() and quiet() and kept() == WAS and 'systemctl start' not in (l := log()) and 'nft destroy' not in l, (in_, ts()); out('again'); assert before() and loud(), ts()
        held(); put('inside', in_); put('last', ''); assert out('again', code=1) == 'Escape was held in the meantime, so nobody was let in' and (T/'wall').exists() and quiet() and kept() == WAS and not (T/'nobody.old').exists(), (in_, 'in the moment when the wall goes', ts()); out('again'); assert before() and loud(), ts()
    # Escape is held while the page is just closed: Tailscale stays with nobody, and gets back who may set it only with all the rest
    await yes(DOOR); put('inside', 'Everybody is out: Phone\n'); put('closing', ''); await says(SHUT); assert (T/'wall').exists() and quiet() and (T/'open.shut').exists(), ts(); out('again'); assert before() and loud(), ts()
    # Tailscale answers too late, and does it all the same
    held(); put('late', ''); assert out('again', code=1).startswith('Tailscale does not answer') and (T/'wall').exists() and quiet() and kept() == WAS, ts(); out('again'); assert before() and loud(), ts()
    # no room in /run, not even for an empty file. sh ends where it cannot open one
    for n in 'held', 'lock': (T/f'out.{n}').unlink(True); (T/f'out.{n}').mkdir()
    tool('touch', '#!/bin/bash\n[[ "$*" != */out.* ]] || exit 1; exec /usr/bin/touch "$@"\n'); held(); assert quiet() and kept() == WAS, ts(); (BIN/'touch').unlink(); [(T/f'out.{n}').rmdir() for n in ('held', 'lock')]
    # the disk cannot be written: nobody is let in, as only the file says at the next start that the wall stands. And who is in is put out without it
    tool('mv', '#!/bin/bash\n[[ "$*" != */nobody.old ]] || exit 1; exec /usr/bin/mv "$@"\n'); assert out('again', code=1) == 'The disk cannot be written, so nobody was let in' and (T/'wall').exists() and quiet(), ts(); (BIN/'mv').unlink()
    put('nofire', ''); assert out('again', code=1) == 'The firewall does not answer, so nobody was let in' and (T/'nobody').exists() and quiet(), ts(); (T/'nofire').unlink(); out('again'); assert before() and loud() and not (T/'wall').exists(), ts()
    tool('touch', '#!/bin/bash\n[[ "$*" != */nobody ]] || exit 1; exec /usr/bin/touch "$@"\n'); (T/'nobody.new').symlink_to('/dev/full'); put('held/x', ''); out(); assert (T/'wall').exists() and not (T/'nobody').exists() and quiet(), ts()
    (T/'nobody.new').unlink(); (BIN/'touch').unlink(); (T/'wall').unlink(); (T/'out.was').unlink(); fresh_ts()
    # Tailscale was removed meanwhile: there is nothing to give back
    held(); (BIN/'tailscale').rename(BIN/'gone'); out('again'); (BIN/'gone').rename(BIN/'tailscale'); assert not (T/'wall').exists() and not (T/'nobody').exists(); fresh_ts()
    step('a held Escape, and in again')

    # letting a device in: a made-up door, whose words are those of a stranger
    PHONE = {'id': 'nPhone22CNTRL', 'name': 'Phone', 'account': 'sam@example.org', 'digits': '4172', 'passkey': 'p' * 22, 'key': 'K' * 120, 'since': 1}; asks, told = [PHONE], []
    async def door(r, w):
        m = json.loads(await r.readline()); told.append(m); o = {'ok': True} if m['do'] == 'no' else asks[0]; w.write((o if type(o) is bytes else json.dumps(o).encode()) + b'\n'); await w.drain(); w.close()
    IN = {'do': 'propose', 'action': 'let-in', 'args': {'id': PHONE['id'], 'ask': False, 'work': False}}; assert await says(IN) == {'error': 'The page for your devices is not open'}; await asyncio.start_unix_server(door, f'{T}/door.sock'); await yes(DOOR)
    for bad in ({'error': 'No device asks to be let in'}, {}, [], None, b'{', b'x' * 70000, b'[' * 60000, PHONE | {'id': 'nOther'}, PHONE | {'id': 1}, PHONE | {'name': 'Super\u202eY'}, PHONE | {'name': 'x' * 25}, PHONE | {'name': ''}, PHONE | {'name': ['x']}, PHONE | {'account': 'a\nb'}, PHONE | {'digits': '41 72'}, PHONE | {'digits': 4172}, PHONE | {'digits': '\u0664172'}, PHONE | {'key': 'a b'}, PHONE | {'key': 'K' * 801}, PHONE | {'passkey': ''}, {k: v for k, v in PHONE.items() if k != 'key'}):
        asks[0] = bad; m = await says(IN); assert m == {'error': 'No device asks to be let in any more' if type(bad) is not bytes else 'The page for your devices is not open'}, (bad, m)
    asks[0] = PHONE; put('nobody', 'x\n\n'); assert (await says(IN))['error'].startswith('Nobody gets in'); (T/'nobody').unlink(); assert not L.exists() or L.read_text() == '[]'; put('list/guests.json', '[{"id": "nOther", "counts": true, "since": 1}]')
    def there(): return {k['id']: k for k in json.loads(L.read_text())}
    def types(words, user=0): return subprocess.run([unlocked], input=words + b'\0', user=user, capture_output=True, timeout=5)
    async def opens(words, user=0): await asyncio.to_thread(types, words, user); await asyncio.sleep(.1)
    told.clear(); log(); T0 = int(time.time()); _, hear, _ = await connect(IN); q = await hear()
    assert (q['title'], q['command']) == ('Let Phone in', '4 1 7 2') and q['lines'] == ['Phone, of your own account sam@example.org', 'It shows 4 1 7 2', 'It may look at windows and at the whole screen', 'It may not work in them', 'It may not ask Astrid', 'The screen locks after your yes. Unlock it with your password within 1 minutes, or Phone stays outside'], q
    await hold(fake); assert root.q.shown and 'nPhone22CNTRL' not in there(); asks[0] = {'error': 'No device asks to be let in'}
    async def none(words): await hold(); m = await until(hear, 'done'); assert m['code'] == 1 and words in m['note'] and [*there()] == ['nOther'] and 'lock-session' not in log(), m        # what stood in the question comes in, and nobody else
    await none('No device asks to be let in any more'); session()        # taken back on the phone, meanwhile
    for now in {'key': 'E' * 120}, {'digits': '9999'}, {'id': 'nEvil'}: asks[0] = PHONE; _, hear, _ = await connect(IN); await hear(); asks[0] = PHONE | now; await none('No device' if 'id' in now else 'changed in the meantime')
    told.clear(); asks[0] = PHONE; watch, seen, _ = await connect({'do': 'watch'}); await seen(); _, hear, _ = await connect(IN); await hear(); await hold(); assert (await until(hear, 'state'))['state'] == 'allowed'; m = await until(hear, 'out'); assert m['out'] == 'Unlock the laptop with your password'; await asyncio.sleep(.5)
    k = there()['nPhone22CNTRL']; assert set(k) == {'id', 'name', 'passkey', 'key', 'since', 'counts', 'ask', 'work'} and (k['key'], k['counts'], k['ask'], k['work'], k['name']) == (PHONE['key'], False, False, False, 'Phone') and T0 <= k['since'] <= time.time() and told == [{'do': 'asks'}] * 2, (k, told)        # for the question, and once more after the yes
    assert oct(L.stat().st_mode)[-3:] == '644' and 'loginctl lock-session 2' in log() and 'LockedHint=yes' in (T/'session').read_text() and (T/'waits').read_text() == 'Unlock with your password within 1 minutes, or Phone stays outside\n' and oct((T/'waits').stat().st_mode)[-3:] == '644'
    # open again without the password, or with a wrong one, or said by another user: it does not count
    session(); await asyncio.sleep(.8); assert not there()['nPhone22CNTRL']['counts']; await opens(b'wrong words'); assert 'knows root nonull' in log() and not there()['nPhone22CNTRL']['counts']; rootd.admin, a = (lambda uid: True), rootd.admin; await opens(b'right words', 65534); rootd.admin = a; assert not there()['nPhone22CNTRL']['counts'] and 'knows' not in log() and 'Something else is open' in (await says(DOOR))['error']
    await opens(b'right words'); m = await until(hear, 'done'); assert m['code'] == 0 and m['note'] == 'Phone may look now' and there()['nPhone22CNTRL'] == k | {'counts': True} and there()['nOther']['counts'] and not (T/'waits').exists(), m; m = await until(seen, 'result'); assert m['result'] == {'title': 'Let Phone in', 'code': 0, 'note': 'Phone may look now'}
    log(); await opens(b'right words'); say, hear, _ = await connect({'do': 'unlocked', 'with': base64.b64encode(b'right words').decode()}); assert await hear() == {'ok': True} and 'knows' not in (l := log()) and 'socat' not in l, l; asks[0] = PHONE        # nobody waits: nobody wants to see a password
    # it may work here and ask Astrid too: the question says what that means
    _, hear, _ = await connect(IN | {'args': {'id': PHONE['id'], 'ask': True, 'work': True}}); q = await hear(); assert q['lines'][3:5] == ['It may also work in them. Then it can do everything you can do, except what needs Super+Y', 'It may ask Astrid. She can read it your mail and files']; await hold(); await until(hear, 'out'); await asyncio.sleep(.3); assert not there()['nPhone22CNTRL']['counts']; await opens(b'right words'); m = await until(hear, 'done'); assert m['note'] == 'Phone may look, work and ask Astrid now' and there()['nPhone22CNTRL']['ask'] is there()['nPhone22CNTRL']['work'] is True and len(there()) == 2, m; session()
    step('letting a device in')

    # a face: after Super+Y it is learned, and it counts only once the screen was opened with the password. The service that knows faces is made up here
    does, script, slow = [], [{'say': 'Look at the screen'}, {'ok': True}], [rootd.SOON + .3]        # the camera takes longer than the lock may
    async def face(r, w):
        m = json.loads(await r.readline()); does.append((m['do'], m['uid']))
        for o in script if m['do'] in ('learn', 'tries') else [{'ok': True}]: w.write(json.dumps(o).encode() + b'\n'); await w.drain(); await asyncio.sleep(slow.pop() if slow else .05)
        w.close()
    rootd.FACE, rootd.OFF = f'{T}/face.sock', f'{T}/camera-off'; ON, NOT = ({'do': 'propose', 'action': 'face', 'args': {'on': o}} for o in (True, False)); session(); assert (await says(ON))['error'].startswith('This computer has no infrared'); await asyncio.start_unix_server(face, rootd.FACE)
    put('camera-off', ''); assert (await says(ON))['error'] == 'The camera is off. Turn it on first'; (T/'camera-off').unlink(); put('nobody', 'x\n\n'); assert (await says(ON))['error'].startswith('Nobody gets in'); (T/'nobody').unlink()
    async def faced(): session(); log(); does.clear(); _, hear, hear.keep = await connect(ON); q = await hear(); assert q['title'] == 'Let your face open the lock' and len(q['lines']) == 4 and not does, q; await hold(); return hear
    hear = await faced(); l = [(await until(hear, 'out'))['out'] for _ in range(2)]; assert l == ['Look at the screen', 'Unlock the laptop with your password'], l; await asyncio.sleep(.4); assert does == [('learn', 0)] and 'loginctl lock-session 2' in log() and (T/'waits').read_text() == 'Unlock with your password within 1 minutes, or nothing changes\n'
    session(); await asyncio.sleep(.8); await opens(b'wrong words'); assert does == [('learn', 0)]; await opens(b'right words'); m = await until(hear, 'done'); assert (m['code'], m['note']) == (0, 'Your face opens the lock now') and does == [('learn', 0), ('keep', 0)] and not (T/'waits').exists(), (m, does)
    hear = await faced(); await until(hear, 'out'); await asyncio.sleep(.6); held(); m = await until(hear, 'done'); assert m['note'] == 'Escape was held, so nothing changes' and does == [('learn', 0)], m; out('again'); await yes(DOOR) if not (T/'open').exists() else None
    rootd.WAIT = 2; hear = await faced(); m = await until(hear, 'done'); assert m['note'].startswith('Not unlocked within') and does == [('learn', 0)], m; rootd.WAIT = 60
    script[:] = [{'say': 'Look at the screen'}, {'error': 'The camera did not see your face'}]; hear = await faced(); m = await until(hear, 'done'); assert (m['code'], m['note']) == (1, 'The camera did not see your face') and 'lock-session' not in log(), m
    script[:] = []; hear = await faced(); m = await until(hear, 'done'); assert (m['code'], m['note']) == (1, 'The camera does not answer') and does == [('learn', 0)], m
    session(locked='yes'); does.clear(); assert await says(NOT) == {'done': True, 'code': 0, 'note': 'Your face opens nothing any more'} and does == [('forget', 0)]; session(); step('a face that opens the lock')

    # the log of who tried: faces after Super+Y, and only for the one who asked. Empty only after the password
    TRIES, EMPTY = ({'do': 'propose', 'action': 'tries', 'args': {'empty': e}} for e in (False, True)); PIC = 'data:image/png;base64,' + 'A' * 90000; script[:] = [{'try': {'at': 1767300000 + i, 'pic': PIC}} for i in range(3)] + [{'ok': True}]; does.clear()
    _, others, others.keep = await connect({'do': 'watch'}); await others(); _, hear, hear.keep = await connect(TRIES); q = await hear(); assert q['title'] == 'Show who tried to unlock' and not does, q; await hold(); l = [(await until(hear, 'try'))['try'] for _ in range(3)]; m = await until(hear, 'done'); assert [x['at'] for x in l] == [1767300000, 1767300001, 1767300002] and l[0]['pic'] == PIC and (m['code'], m['note']) == (0, 'These are all') and does == [('tries', 0)], m
    while 'result' not in (m := await others()): assert m and '"pic"' not in json.dumps(m), m
    code, came = await command('tries', keys=hold); assert code == 0 and came.count('"pic"') == 3 and 'These are all' in came, came[:300]; assert (await command('tries', 'all'))[0] == 2; code, came = await command('tries', stop=True); assert code == 3 and '"pic"' not in came; root.noes[10] = 0
    does.clear(); session(); log(); _, hear, hear.keep = await connect(EMPTY); q = await hear(); assert q['title'] == 'Empty the log of who tried to unlock', q; await hold(); await until(hear, 'out'); await asyncio.sleep(.4); assert not does and 'lock-session' in log(); session(); await asyncio.sleep(.8); await opens(b'wrong words'); assert not does; await opens(b'right words'); m = await until(hear, 'done'); assert (m['code'], m['note']) == (0, 'The log is empty') and does == [('empty', 0)], (m, does)
    does.clear(); session(); _, hear, hear.keep = await connect(EMPTY); q = await hear(); assert 'title' in q, q; await hold(); await until(hear, 'out'); await asyncio.sleep(.6); held(); m = await until(hear, 'done'); assert m['note'] == 'Escape was held, so nothing changes' and not does, m; out('again'); await yes(DOOR) if not (T/'open').exists() else None
    session(); step('the log of who tried to unlock')

    # nobody unlocks it in time, the screen does not lock, it is put out meanwhile, everybody is, the page is closed: it stays outside, and the others stay in
    async def waits(): session(); _, hear, hear.keep = await connect(IN); await hear(); await hold(); await until(hear, 'out'); await asyncio.sleep(.3); return hear
    rootd.WAIT = 2; hear = await waits(); m = await until(hear, 'done'); assert m['code'] == 1 and m['note'].startswith('Not unlocked within') and [*there()] == ['nOther'], m; rootd.WAIT = 60
    put('awake', ''); session(); _, hear, _ = await connect(IN); await hear(); await hold(); m = await until(hear, 'done'); assert m['note'] == 'The screen did not lock, so Phone stays outside' and [*there()] == ['nOther'], m; (T/'awake').unlink()
    hear = await waits(); assert await says({'do': 'propose', 'action': 'let-go', 'args': {'id': PHONE['id']}}) == {'done': True, 'code': 0, 'note': 'Phone is out for good'}; m = await until(hear, 'done'); assert (m['code'], m['note']) == (1, 'Phone stays outside') and [*there()] == ['nOther'], m
    hear = await waits(); held(); m = await until(hear, 'done'); assert m['note'] == 'Escape was held, so Phone stays outside' and [*there()] == ['nOther'], m; out('again'); hear = await waits(); await says(SHUT); m = await until(hear, 'done'); assert m['note'] == 'Phone stays outside' and there() == {}, m; await yes(DOOR) if session() is None else 0
    # no, three times: the door hears each and is the one who does not listen for a while; only silence is no no. Nothing else is held up, nor does something else hold this up
    told.clear(); rootd.ASK = 1; assert (await yes(IN, lambda: asyncio.sleep(0)))[1]['state'] == 'expired'; rootd.ASK = 3; assert told == [{'do': 'asks'}], told; root.rest[0] = root.rest[4] = time.monotonic() + 99
    async def refuses(): _, hear, _ = await connect({'do': 'refuse', 'id': root.q.id}); await hear()
    for _ in range(4): assert (await yes(IN, refuses))[1]['state'] == 'refused'; await asyncio.sleep(.1)
    assert told[1:] == [{'do': 'asks'}, {'do': 'no', 'id': PHONE['id']}] * 4, told; root.rest[:] = [0] * 11; step('it stays outside')

    # one that is in already may do more: only with a yes and the password, and until then it stands on the list as before. Less is at once, also behind the lock
    def may(work=False, ask=False, id=PHONE['id']): return {'do': 'propose', 'action': 'may', 'args': {'id': id, 'ask': ask, 'work': work}}
    IS = PHONE | {'counts': True, 'since': int(time.time()) - 2 * 86400, 'ask': False, 'work': False}; IS = {k: IS[k] for k in ('id', 'name', 'passkey', 'key', 'since', 'counts', 'ask', 'work')}; TAB = IS | {'id': 'nTab', 'name': 'Tablet'}; both = json.dumps([IS, TAB]); put('list/guests.json', both); session()
    assert await says(may(True, id='nX')) == {'done': True, 'code': 1, 'note': 'That device is not let in'} and await says(may()) == {'done': True, 'code': 0, 'note': 'Nothing changes for Phone'} and L.read_text() == both
    put('nobody', 'x\n\n'); assert await says(may(True)) == {'error': 'Nobody gets in right now. Let your devices in again first'}; (T/'nobody').unlink(); (T/'open').rename(T/'o'); assert await says(may(True)) == {'error': 'The page for your devices is not open'}; (T/'o').rename(T/'open')
    async def asked(o, *how): _, hear, hear.keep = await connect(o); q = await hear(); assert 'title' in q, q; await hold(); m = await until(hear, 'state'); assert m['state'] == 'allowed'; how or await until(hear, 'out'); await asyncio.sleep(.3); return q, hear
    WORKS, ASKS = 'It may also work in them. Then it can do everything you can do, except what needs Super+Y', 'It may ask Astrid. She can read it your mail and files'; LAST = 'The screen locks after your yes. Unlock it with your password within 1 minutes, or nothing changes for Phone'; day = time.strftime('%A', time.localtime(IS['since']))
    log(); q, hear = await asked(may(True)); assert (q['title'], q['command'], q['lines']) == ('Let Phone work here', '', [f'Phone can get in since {day}', 'It may look at windows and at the whole screen', WORKS, LAST]), q
    assert L.read_text() == both and 'loginctl lock-session 2' in log() and (T/'waits').read_text() == 'Unlock with your password within 1 minutes, or nothing changes for Phone\n'; session(); await opens(b'wrong words'); await asyncio.sleep(.6); assert L.read_text() == both
    await opens(b'right words'); m = await until(hear, 'done'); k = there()[IS['id']]; assert m['note'] == 'Phone may look and work now' and abs(k.pop('grew') - time.time()) < 3 and k == IS | {'work': True} and there()['nTab'] == TAB and not (T/'waits').exists(), (m, k); session()
    q, hear = await asked(may(False, True)); assert q['title'] == 'Let Phone ask Astrid' and q['lines'][2:] == [ASKS, 'It may not work here any more', LAST], q; await opens(b'right words'); assert (await until(hear, 'done'))['note'] == 'Phone may look and ask Astrid now' and (there()[IS['id']]['ask'], there()[IS['id']]['work']) == (True, False); put('list/guests.json', both); session()
    q, hear = await asked(may(True, True)); assert q['title'] == 'Let Phone work here and ask Astrid' and q['lines'][2:4] == [WORKS, ASKS], q; put('held/x', ''); put('inside', ''); out(); m = await until(hear, 'done'); assert (m['code'], m['note']) == (1, 'Escape was held, so nothing changes for Phone') and L.read_text() == both and not (T/'nobody').exists(), m; session()        # nobody was in, and so nothing was shut
    rootd.WAIT = 2; q, hear = await asked(may(True)); m = await until(hear, 'done'); assert m['note'] == 'Not unlocked within 0 minutes, so nothing changes for Phone' and L.read_text() == both, m; rootd.WAIT = 60; session()
    q, hear = await asked(may(True)); await says({'do': 'propose', 'action': 'let-go', 'args': {'id': PHONE['id']}}); m = await until(hear, 'done'); assert m['note'] == 'Nothing changes for Phone' and [*there()] == ['nTab'], m; put('awake', ''); session(); put('list/guests.json', both); q, hear = await asked(may(True), 1); m = await until(hear, 'done'); assert m['note'] == 'The screen did not lock, so nothing changes for Phone' and L.read_text() == both, m; (T/'awake').unlink()
    put('list/guests.json', json.dumps([IS | {'work': True, 'ask': True, 'grew': 7}, TAB])); session(locked='yes'); assert await says(may(True)) == {'done': True, 'code': 0, 'note': 'Phone may look and work now'} and there()[IS['id']] == IS | {'work': True, 'grew': 7} and await says(may()) == {'done': True, 'code': 0, 'note': 'Phone may only look now'} and there()[IS['id']] == IS and there()['nTab'] == TAB; session(); step('what a device may do')

    # the laptop is left open for one: why not, the question, and each way it ends. Whatever ends it, the file is gone
    J, HOUR = T/'left.json', int(time.time()) // 60 * 60 + 7200
    def leave(**k): return {'do': 'propose', 'action': 'leave-open', 'args': {'id': PHONE['id'], 'window': 7, 'thing': 'Blender', 'work': False, 'until': HOUR} | k}
    CABLE = 'Put the laptop on the cable first. On battery it goes to sleep, and nobody reaches it'; WHEN = 'Say a time within the next 12 hours'; ALL = dict(window='all', thing='the whole screen')
    for o, why in (leave(id='nX'), 'That device is not let in'), (leave(work=True), 'Phone may not work here yet. Say first: let my phone work'), (leave(until=int(time.time())), WHEN), (leave(until=int(time.time()) + 12 * 3600 + 5), WHEN), (leave(window='all'), 'The Line leaves it open: leave it open for my phone'), (leave(thing='the whole screen'), 'The Line leaves it open: leave it open for my phone'): m = await says(o); assert m == {'error': why}, (m, why)
    put('battery1', 'Discharging\n'); assert await says(leave()) == {'error': CABLE}; put('battery1', 'Charging\n'); put('lid', 'yes\n'); assert await says(leave()) == {'error': 'Open the lid first'}; (T/'lid').unlink(); put('nobody', 'x\n\n'); assert (await says(leave()))['error'].startswith('Nobody gets in'); (T/'nobody').unlink(); (T/'open').rename(T/'o'); assert (await says(leave())) == {'error': 'The page for your devices is not open'}; (T/'o').rename(T/'open')
    session(locked='yes'); assert (await says(leave()))['nobody']; session(); put('list/guests.json', json.dumps([IS | {'work': True}, TAB]))
    async def left(**k): session(); q, hear = await asked(leave(**k), 1); m = await until(hear, 'done'); assert m['code'] == 0 and m['note'] == 'It is left open' and J.exists(), m; return q, json.loads(J.read_text())
    till = time.strftime('%-I:%M %p', time.localtime(HOUR)); log(); q, l = await left(); assert (q['title'], q['command'], q['lines']) == ('Leave the laptop open for Phone', '', ['It locks now. Only Phone can go on behind the lock, until you are back', 'Only Blender. Its dialogs are not shown on Phone', 'It may look, and none of its keys get in', f'Until {till}, or sooner when you come back, close the lid, pull the cable or hold Escape']), q
    now = time.time(); assert l == {'id': PHONE['id'], 'name': 'Phone', 'window': 7, 'thing': 'Blender', 'work': False, 'since': l['since'], 'until': HOUR} and now - 5 < l['since'] <= now and oct(J.stat().st_mode)[-3:] == '644' and 'loginctl lock-session 2' in log(), l
    text, was_ = J.read_text(), J.stat().st_mtime; await asyncio.sleep(2.3); assert J.read_text() == text and J.stat().st_mtime > was_ + 1 and not list(T.glob('left.json.*'))        # touched, and nothing else
    assert await says({'do': 'propose', 'action': 'let-go', 'args': {'id': 'nTab'}}) and J.exists(); await asyncio.sleep(1.2); assert J.exists()        # another one
    assert (await says(DOOR))['nobody'] and (await says(may(ask=True)))['nobody']; here_, root.clients, root.last, rootd.IDLE, a = root.clients, 0, 0, .1, rootd.IDLE; t = asyncio.create_task(root.idle()); await asyncio.sleep(.5); assert not t.done(), 'nobody would look after it'; t.cancel(); root.clients, rootd.IDLE = root.clients + here_, a        # it is a lock like any other for whoever asks, and root stays
    async def over(why): await asyncio.sleep(2.6); assert not J.exists() and not root.left, why
    rootd.admin, a = (lambda uid: True), rootd.admin; await opens(b'right words', 65534); rootd.admin = a; assert J.exists(), 'another user said so'; await opens(b'right words'); assert not J.exists() and not root.left and base64.b64encode(b'right wor').decode() not in (T/'brought').read_text(), 'unlocked, and locked again before anybody looked, and no password'; await over('and it does not come back'); await left()
    session(); await over('it was unlocked'); q, l = await left(work=True, **ALL); assert l['window'] == 'all' and l['work'] is True and q['lines'][1:3] == ['Everything on the screen. Mail, passwords and private pages stay black', 'It may also work there. Then it can do everything you can do, except what needs Super+Y'], (q, l)
    assert await says(may()); await asyncio.sleep(1.5); assert J.exists(), 'the door and the engine take the keys away, and looking goes on'; session(); await over('unlocked again'); put('list/guests.json', json.dumps([IS, TAB]))
    await left(); put('battery1', 'Discharging\n'); await over('the cable was pulled'); put('battery1', 'Full\n'); await left(); put('lid', 'yes\n'); await over('the lid was closed'); (T/'lid').unlink(); await left(); put('held/x', ''); put('inside', ''); out(); assert not J.exists(); await over('Escape was held'); assert not (T/'nobody').exists()
    await left(); real_asleep, rootd.asleep = rootd.asleep, lambda: real_asleep() + 3; await over('it slept'); rootd.asleep = real_asleep; await left(); session(state='online', locked='yes'); await over('somebody else is there'); await left(); put('session', ''); await over('nobody is signed in'); await left(); J.unlink(); await over('the file is gone'); await left(); J.write_text(J.read_text().replace('"work": false', '"work": true')); await over('the file is another one')
    await left(); put('nobody', 'x\n\n'); await over('nobody gets in'); (T/'nobody').unlink(); await left(); assert (await says({'do': 'propose', 'action': 'let-go', 'args': {'id': PHONE['id']}}))['code'] == 0 and not J.exists(); await over('it was put out'); put('list/guests.json', json.dumps([IS, TAB]))
    await left(); root.left.until = time.time(); await over('the time is over'); await left(); root.left.since = time.time() + 60; await over('the clock went back'); await left(); root.left.began -= root.left.until - root.left.since; await over('the clock was set back, and so much time has gone'); await left(); root.left.touched -= 16; await over('root stood still')
    put('awake', ''); session(); _, hear, _ = await connect(leave()); await hear(); await hold(); m = await until(hear, 'done'); assert (m['code'], m['note']) == (1, 'The screen did not lock, so nothing was left open') and not J.exists(), m; _, hear, _ = await connect(leave()); await hear(); await hold(); await until(hear, 'state'); put('held/x', ''); out(); session(locked='yes'); m = await until(hear, 'done'); assert (m['code'], m['note']) == (1, 'Escape was held, so nothing was left open') and not J.exists(), m; (T/'awake').unlink()
    await left(); assert (await says(SHUT))['code'] == 0 and not J.exists() and there() == {}; session(); await yes(DOOR); step('left open for one, and over')

    # putting out and closing need no yes: beside an open question, behind the lock, and by the words of the command
    put('list/guests.json', json.dumps([PHONE | {'counts': True, 'since': 5}, PHONE | {'id': 'nTab', 'name': 'Tablet', 'counts': True, 'since': 5}])); GO = {'do': 'propose', 'action': 'let-go', 'args': {'id': 'nPhone22CNTRL'}}; _, hear, w = await connect({'do': 'propose', 'action': 'keep', 'args': {'name': 'x'}}); await hear(); session(locked='yes'); assert root.q and await says(GO) == {'done': True, 'code': 0, 'note': 'Phone is out for good'} and [*there()] == ['nTab'] and root.q, there(); w.close()
    assert await says(GO) == {'done': True, 'code': 0, 'note': 'That device is not let in'}; assert await says(DOOR) == {'error': 'The screen is locked. Try again when somebody is there', 'nobody': True}; put('seat', '99\n'); code, text = await command('let-go', 'phone'); assert code == 2 and 'Tablet' in text and 'nTab' in text, text; assert await command('let-go', 'tablet') == (0, 'Tablet is out for good\n') and there() == {}
    # the door (door/out, a user of its own) may put out one that got lost, and nothing else, not even what only takes away. A full disk is said, and it cannot take the places of the others
    async def door_says(*l): p = await asyncio.create_subprocess_exec(sys.executable, '-c', f'import socket, sys; s = socket.socket(socket.AF_UNIX); s.connect("{T}/root.sock"); f = s.makefile("rb"); [(s.sendall(l.encode() + b"\\n"), print(f.readline().decode(), end="", flush=True)) for l in sys.argv[1:]]', *map(json.dumps, l), stdout=-1, user=65534); return [json.loads(x) for x in (await p.communicate())[0].splitlines()]
    pwd, rootd.pwd = rootd.pwd, rootd.SimpleNamespace(getpwuid=lambda n: rootd.SimpleNamespace(pw_name='astrid-door' if n else 'root', pw_gid=n), getpwnam=rootd.pwd.getpwnam); both = json.dumps([PHONE | {'counts': True, 'since': 5}, PHONE | {'id': 'nTab', 'name': 'Tablet', 'counts': True, 'since': 5}])
    put('list/guests.json', both); assert await door_says(GO) == [{'done': True, 'code': 0, 'note': 'Phone is out for good'}] and [*there()] == ['nTab'], there()
    a = await door_says({'do': 'states'}, {'do': 'watch'}, {'do': 'refuse', 'id': 'x'}, {'do': 'unlocked', 'with': 'eA=='}, *({'do': 'propose', 'action': n, 'args': a} for n, a in (('door', {'open': False}), ('door', {'open': True}), ('let-in', {'id': 'nTab', 'ask': False, 'work': False}), ('may', may(True, id='nTab')['args']), ('may', may(id='nTab')['args']), ('leave-open', leave(id='nTab')['args']), ('let-again', {}), ('update', {}), ('keep', {'name': 'x'})))); assert a == [{'error': 'Not for you'}] * 13 and not root.q and [*there()] == ['nTab'], (a, there())
    put('list/guests.json', both); (T/'list/guests.json.new').mkdir()
    with contextlib.redirect_stderr(io.StringIO()) as e: a = await door_says(GO)
    (T/'list/guests.json.new').rmdir(); assert a[0]['code'] == 1 and [*there()] == ['nPhone22CNTRL', 'nTab'] and 'IsADirectoryError' in e.getvalue(), (a, there())
    n = root.clients; many = [await connect() for _ in range(8 - n)]; assert await door_says(GO) == [{'error': 'Not for you'}] and await says({'do': 'states'}); [x[2].close() for x in many]; await asyncio.sleep(.2); assert (await door_says(GO))[0]['code'] == 0 and root.clients <= n, (n, root.clients); rootd.pwd = pwd
    put('list/guests.json', json.dumps([PHONE | {'counts': True, 'since': 5}])); assert await command('door', 'close') == (0, CLOSED['note'] + '\n') and before() and there() == {}; put('seat', '2\n'); session()        # whoever steps back to a state in which the page was open lets nobody in with it
    put('who.json', json.dumps({'who': [], 'asks': {'id': PHONE['id'], 'name': 'Phone', 'digits': '4172'}})); await asyncio.sleep(.2); code, text = await command('door', 'open', keys=hold); assert code == 0 and text.endswith('The page is open\n'), text; told.clear()
    async def types_it(): await hold(); await asyncio.sleep(.8); await opens(b'right words')
    code, text = await command('let-in', 'ask', keys=types_it); assert code == 0 and 'Unlock the laptop with your password' in text and text.endswith('Phone may look and ask Astrid now\n'), text; session(); code, text = await command('may', 'phone', 'work', 'ask', keys=types_it); assert code == 0 and text.endswith('Phone may look, work and ask Astrid now\n'), text; session()
    assert await command('may', 'phone', 'work') == (0, 'Phone may look and work now\n') and await command('may', 'phone') == (0, 'Phone may only look now\n') and (await command('may', 'phone', 'fly'))[0] == 2 and (await command('may'))[0] == 2 and (await command('may', 'phone', 'ask', 'ask'))[0] == 2
    await says(SHUT); log(); code, text = await command('hostname', 'thor', keys=hold); l = log(); assert code == 0 and l.index('hostnamectl set-hostname thor') < l.index('\nsystemctl restart tailscaled'), l; step('out for good'); rootd.OUT = was; os.umask(0o022)

with ThreadPoolExecutor(1) as pool:        # beside the others, as it takes 22 s
    limits = pool.submit(hanging)
    with open(T/'journal', 'w') as j, contextlib.redirect_stderr(j):
        try: asyncio.run(asyncio.wait_for(page(), 300))
        except BaseException: j.flush(); print(*(T/'journal').read_text().splitlines()[-12:], sep='\n'); raise
    limits.result(); step('a held Escape waits for nobody')
j = (T/'journal').read_text(); assert 'Traceback' not in j and 'let-in {"id": "nPhone22CNTRL", "ask": false, "work": false}: done' in j and not any(w in j for w in ('right words', base64.b64encode(b'right words').decode(), 'K' * 20, '4172', 'sam@')), j        # a password least of all
# started by a socket, as systemd does it, and gone by itself without taking the socket along. Who waited for the password when the power went is promised nothing more,
# and while the page is closed nobody is on the list: a step back to an older state closes it, and leaves the list
s = socket.socket(socket.AF_UNIX); s.bind(f'{T}/two.sock'); s.listen(); put('short.py', (HERE/'rootd.py').read_text().replace('IDLE, PAUSE = 60, 1, 600', 'IDLE, PAUSE = 60, 1, 1').replace('/usr/lib/astrid/root/state', f'{BIN}/state').replace('uid and not admin(uid)', 'False').replace('/home/.astrid-guests', f'{T}/list').replace('/etc/astrid/door', f'{T}/open'))
for opened, stay in (True, ['nIn']), (False, []):
    put('list/guests.json', json.dumps([{'id': 'nIn', 'counts': True, 'since': 5}, {'id': 'nWaits', 'counts': False, 'since': int(time.time())}])); put('open', 'x') if opened else (T/'open').unlink()
    p = subprocess.Popen(['bash', '-c', f'export LISTEN_FDS=1 LISTEN_PID=$$; exec {sys.executable} -I {T}/short.py 3<&{s.fileno()}'], pass_fds=[s.fileno()]); c = socket.socket(socket.AF_UNIX); c.connect(f'{T}/two.sock'); c.sendall(b'{"do":"states"}\n'); assert b'"running": "now"' in c.recv(4096); c.close(); l = [k['id'] for k in json.loads((T/'list/guests.json').read_text())]; assert l == stay, (opened, l)
    assert p.wait(6) == 0 and (T/'two.sock').exists()
step('started by its socket, ends when idle')
if sys.argv[1:] == ['page']: sys.exit()
with open(T/'journal', 'w') as j, contextlib.redirect_stderr(j): asyncio.run(asyncio.wait_for(questions(), 140))
l = (T/'journal').read_text(); assert 'press []: done' in l and 'order' not in l and 'shop' not in l, l        # what is pressed where is nobody else's business
j = (T/'journal').read_text(); assert 'Traceback' not in j and 'uid=0 id=' in j and 'install [["pacman", "-S", "--needed", "--noconfirm", "--noprogressbar", "--color=never", "--", "extra/gimp"]]: done' in j and ': refused' in j and ': expired' in j, j
assert set(l for l in j.splitlines() if 'a1b2c3d4' in l) == {'send a1b2c3d4: done', 'send a1b2c3d4: failed'} and not any(w in j for w in ('ana@', 'Rack 12', 'ab' * 32, 'evil')), j        # of a letter nothing but its number

# the helper dies while pacman works: pacman goes on, though nobody reads it any more
tool('pacman', '#!/bin/bash\nfor i in {1..8}; do echo upgrading; sleep .1; done; touch TT/whole\n')
if not (pid := os.fork()): asyncio.run(rootd.job('x', [*rootd.AWAKE, 'pacman']))
time.sleep(.5); os.kill(pid, 9); os.waitpid(pid, 0); assert not (T/'whole').exists(); time.sleep(1); assert (T/'whole').exists(); step('the helper dies')


# ---- states, with a pretended btrfs: subvolumes are folders
D, B, SN = T/'disk', T/'boot', T/'disk/@snapshots'; tool('state', (HERE/'state').read_text().replace('\nR=\n', f'\nR={T}\n').replace('"$R/usr/lib/astrid/root/seal"', f'"{BIN}/seal"')); FAKE = '#!/usr/bin/python3 -I\nimport os, shutil, sys\na = sys.argv[1:]\n'
tool('btrfs', FAKE + '''assert a[:2] == ['-q', 'subvolume'] and all(p.startswith('TT/') for p in a[-1:])
if a[2] == 'snapshot': f, t = a[-2:]; assert not os.path.exists(t); os.path.exists('TT/nospace') and sys.exit('No space left on device'); shutil.copytree('TT/disk/@' if f == 'TT/' else f, t, symlinks=True)
elif a[2] == 'delete': sys.exit('not empty') if os.path.isdir(a[3] + '/var/lib/machines') and os.listdir(a[3] + '/var/lib/machines') else shutil.rmtree(a[3])''')
tool('df', FAKE + '''print('Avail'); print(int(open('TT/room').read()) - 10**9 * len(os.listdir('TT/boot/astrid') if os.path.isdir('TT/boot/astrid') else []))''')
tool('du', FAKE + "for p in a[1:]: print(10**9 if os.path.isdir(p) else os.path.getsize(p), p, sep='\\t')\nprint(sum(10**9 if os.path.isdir(p) else os.path.getsize(p) for p in set(a[1:])), 'total', sep='\\t')")
tool('findmnt', '#!/bin/bash\n[ "$1" = -no ] && cat TT/fstype || echo /dev/mapper/astrid\n'); tool('mountpoint', '#!/bin/bash\n[ ! -e TT/unmounted ]\n')
tool('mount', FAKE + "assert a == ['-o', 'subvolid=5', '/dev/mapper/astrid', a[-1]]; os.rmdir(a[-1]); os.symlink('TT/disk', a[-1])"); tool('umount', FAKE + "os.unlink(a[0]); os.mkdir(a[0])"); (BIN/'sed').unlink(); tool('pacman', '#!/bin/bash\nTT/bin/state before; exit $?\n')
for d in ('disk/@/usr/lib/modules/7.1', 'disk/@/var/lib/pacman', 'disk/@/var/lib/machines', 'disk/@/etc', 'boot/loader/entries', 'proc', 'run'): (T/d).mkdir(parents=True)
(T/'usr').symlink_to(D/'@/usr'); (T/'.snapshots').symlink_to(SN); put('disk/@/var/lib/pacman/db.lck', ''); put('disk/@/etc/version', '1'); put('proc/cmdline', 'root=x rootflags=subvol=@ rw quiet'); put('fstype', 'overlay'); put('room', str(10**11))
A = 'title Astrid OS\nlinux /vmlinuz-linux\ninitrd /initramfs-linux.img\noptions rd.luks.name=U=astrid root=/dev/mapper/astrid rootflags=subvol=@ rw quiet\n'; put('boot/loader/entries/astrid.conf', A)
def kernel(v):
    for k in ('linux', 'linux-lts'): put(f'boot/vmlinuz-{k}', f'{k} {v}'); put(f'boot/initramfs-{k}.img', f'files of {k} {v}')
def run(*a, code=0): p = subprocess.run([str(x) for x in a], capture_output=True, text=True); assert p.returncode == code, (a, p.returncode, p.stdout, p.stderr); return p.stdout + p.stderr
def state(*a, code=0): return run(BIN/'state', *a, code=code)
def change(*a, code=0): return run(BIN/'pacman', *a, code=code)
def listed(): l = [x.split(' ', 2) for x in state('list').splitlines()[1:]]; assert [int(x[1]) for x in l] == sorted((int(x[1]) for x in l), reverse=True); return [x[0] for x in l]
def autos(): return [n for n in listed() if n[0].isdigit()]
def sets(): return sorted(os.listdir(B/'astrid'))
def entry(): return (B/'loader/entries/astrid-before.conf').read_text()
kernel(1)
# a system without this layout: changes go on, everything else says so. One whose disks are missing: nothing goes on
assert 'keeps no states' in change('-S', 'x'); state('keep', 'a', code=1); state('list', code=1); put('fstype', 'btrfs'); state('list', code=1) if not SN.exists() else None
shutil.copytree(D/'@', SN/'first'); put('unmounted', ''); assert 'nothing was changed' in change('-S', 'x', code=1); (T/'unmounted').unlink(); assert listed() == ['first'] and state('list').startswith('running now\n')
change('-S', '--needed', '--noconfirm', '--', 'extra/blender', 'gimp'); n = autos()[0]; t = state('list')
assert f'{n} ' in t and 'before: install blender gimp\n' in t and 'as installed' in t and set(listed()) == {n, 'first'} and len(sets()) == 1 and (SN/'first.info').exists()
assert entry() == f'title Astrid OS (before the last change)\nsort-key astrid-2\nlinux /astrid/{sets()[0]}/vmlinuz-linux\ninitrd /astrid/{sets()[0]}/initramfs-linux.img\noptions rd.luks.name=U=astrid root=/dev/mapper/astrid rootflags=subvol=@snapshots/{n}.start rw quiet\n', entry()
assert (SN/n/'var/lib/pacman/db.lck').exists() and not (SN/f'{n}.start/var/lib/pacman/db.lck').exists() and oct(SN.stat().st_mode)[-3:] == '700' and (B/f'astrid/{sets()[0]}/vmlinuz-linux-lts').read_text() == 'linux-lts 1'
for a, w in ((['-Syu', '--noconfirm'], 'update'), (['-Syu', '--needed', '--', 'extra/gimp'], 'update and install gimp'), (['-Rs', '--', 'gimp'], 'remove gimp'), (['-U', '/home/x/a b$(id).zst'], 'install a bid.zst'), (['--what'], 'a change'), (['--config', '/etc/pacman.conf', '--noconfirm', '-U', 'niri.pkg.tar.zst'], 'a new desktop')): change(*a); assert f'before: {w}\n' in state('list'), state('list')
state('before', 'a new desktop'); assert 'before: a change\n' in (l := state('list')) and l.count('before: a new desktop\n') == 2, l
assert len(autos()) == 8 and len(sets()) == 1 and [p.name for p in SN.glob('*.start')] == [autos()[0] + '.start']            # same kernel, one copy; only the newest can be started
step('states before a change')

for bad in ('', '-r', '../x', 'a/b', 'A', 'a b', 'now', '20261227-211500'): state('keep', bad, code=1)
state('nonsense', code=2); put('disk/@/etc/version', '2'); state('keep', 'trip'); put('disk/@/etc/version', '3'); state('keep', 'trip'); assert (SN/'trip/etc/version').read_text() == '3' and listed().count('trip') == 1
for v in range(2, 7): kernel(v); change('-Syu'); assert len(sets()) <= 3
assert {'first', 'trip'} <= set(listed()) and len(autos()) == 8 + 2 and f'/astrid/{(SN/(autos()[0] + ".info")).read_text().split()[0]}/' in entry()                                                      # named ones and their kernel stay, and what shares it
state('keep', 'other'); kernel(7); assert 'no room for more' in state('keep', 'third', code=1) and 'third' not in listed(); kernel(6); state('keep', 'b'); state('keep', 'c'); assert 'There are 5 states' in state('keep', 'd', code=1); state('keep', 'c')
for i in range(13): change('-S', f'p{i}')
assert len(autos()) == 10 and set(listed()) - set(autos()) == {'first', 'trip', 'other', 'b', 'c'} and 'p12' in state('list') and 'p2\n' not in state('list')
f = SN/(autos()[0] + '.info'); f.write_text(f.read_text().replace(f.read_text().split()[1], str(int(time.time()) + 9999))); old = autos()[0]; change('-S', 'later'); assert autos()[1] == old and f'{autos()[0]}.start' in entry()        # the clock went back
step('names, limits, pruning')

# /boot is full: old states give way, but only when that is enough. Otherwise nothing changes
kernel(8); put('room', str(3 * 10**9 + 5 * 10**7)); change('-Syu'); assert len(sets()) == 3 and {'first', 'trip', 'other', 'b', 'c'} < set(listed()) and 'later' in state('list'); before = state('list'), entry(), sets(); kernel(9); put('room', str(2 * 10**9 + 5 * 10**7))
assert 'no room on /boot' in change('-Syu', code=1) and before == (state('list'), entry(), sets()); put('room', str(10**11))
step('/boot is full')

# back to a state: /, kernel and menu follow; until the restart nothing else can change; this step can be taken back
state('goback', autos()[0]); assert len(sets()) == 4 and (B/'vmlinuz-linux').read_text() == 'linux 8'; (T/'run/astrid-restart').unlink(); kernel(9)        # one more kernel than usual, rather than losing where we are or where we go
put('disk/@/etc/version', 'now'); put('boot/vmlinuz-linux-zen', 'zen'); change('-S', 'zen'); assert 'Restart' in state('goback', 'trip'); v = lambda: (D/'@/etc/version').read_text()
assert v() == '3' and (B/'vmlinuz-linux').read_text() == 'linux 1' and not (B/'vmlinuz-linux-zen').exists() and not (D/'@/var/lib/pacman/db.lck').exists() and not (D/'@next').exists() and not list((T/'run').glob('astrid-top*'))
b = autos()[0]; assert 'before: going back to trip' in state('list') and (SN/b/'etc/version').read_text() == 'now' and b in entry() and len(list(SN.glob('was-*.start'))) == 1
for a in (lambda: change('-S', 'x', code=1), lambda: state('keep', 'x', code=1), lambda: state('goback', b, code=1)): assert 'Restart first: the computer then goes back to trip' in a()
(T/'run/astrid-restart').unlink(); (next(SN.glob('was-*.start'))/'var/lib/machines/box').mkdir(); assert 'something is still in it' in change('-S', 'x'); shutil.rmtree(next(SN.glob('was-*.start'))/'var/lib/machines/box'); change('-S', 'y'); assert not list(SN.glob('was-*.start'))
at = time.strftime('%b %-d, %-I:%M %p', time.localtime(int((SN/f'{b}.info').read_text().split()[1]))); state('goback', b); assert f'before: going back to {at}\n' in state('list'), state('list'); assert v() == 'now' and (B/'vmlinuz-linux-zen').read_text() == 'zen' and (B/'vmlinuz-linux').read_text() == 'linux 9'; (T/'run/astrid-restart').unlink()
state('goback', 'nope', code=1); state('goback', '../first', code=1)
# whoever was put out stays out, in a state that knows the wall
(T/'etc/astrid').mkdir(parents=True); put('etc/astrid/nobody', 'Everybody is out: studio-mac\n--ssh=true\n'); there = D/'@/etc/astrid/nobody'; state('goback', 'trip'); assert not there.exists(); (T/'run/astrid-restart').unlink()
(D/'@/usr/lib/astrid/root').mkdir(parents=True); put('disk/@/usr/lib/astrid/root/out', '')
# how Tailscale was before is not taken along: its own settings go back too, and are asked there, or stand there already
for stood, line in ('', ''), ('Everybody is out: Phone\n--ssh=false\n', '--ssh=false'):
    if stood: there.parent.mkdir(exist_ok=True); there.write_text(stood)
    state('keep', 'trip'); state('goback', 'trip'); assert there.read_text() == f'Everybody is out: studio-mac\n{line}\n' and oct(there.stat().st_mode)[-3:] == '644', there.read_text(); (T/'run/astrid-restart').unlink(); there.unlink()
(T/'etc/astrid/nobody').unlink()
# / cannot be exchanged, or the kernel not written: the kernel in /boot is the one of now again
kernel(10); change('-S', 'k'); w = v(); real_mv = shutil.which('mv')
for bad in ('--exchange', 'new.tmp'):
    tool('mv', f'#!/bin/bash\n[[ "$*" == *{bad}* && ! -e TT/once ]] && touch TT/once && exit 1; exec {real_mv} "$@"\n'); assert 'so nothing was changed' in state('goback', 'trip', code=1); (T/'once').unlink()
    assert (B/'vmlinuz-linux').read_text() == 'linux 10' and v() == w and not (B/'new.tmp').exists() and not (T/'run/astrid-restart').exists() and 'trip' in listed() and not list((T/'run').glob('astrid-top*'))
(BIN/'mv').unlink(); step('going back')

# started from the menu, for a look: no changes there, but it can be made to stay. Also when the power went in the middle of an update
put('disk/@/etc/version', 'broken'); n = autos()[0]; put('proc/cmdline', f'rootflags=subvol=@snapshots/{n}.start rw quiet'); assert state('list').startswith(f'running {n}\n'); assert f'os-sys goback {n}' in change('-S', 'x', code=1) and 'for a look' in state('keep', 'x', code=1)
state('goback', n); assert v() == (SN/n/'etc/version').read_text() != 'broken' and (SN/autos()[0]/'etc/version').read_text() == 'broken' and (SN/f'{n}.start').exists(); (T/'run/astrid-restart').unlink()
(B/'initramfs-linux.img').unlink(); (B/'vmlinuz-linux').unlink(); state('goback', n); assert (B/'initramfs-linux.img').exists() and v() != 'broken'; (T/'run/astrid-restart').unlink(); put('proc/cmdline', 'rootflags=subvol=@ rw')
(B/'initramfs-linux.img').unlink(); l = listed(); assert 'not complete' in change('-Syu') and listed() == l; state('keep', 'x', code=1); kernel(9)
put('boot/loader/entries/astrid.conf', A.replace('subvol=@ rw', 'subvol=@,noatime rw')); change('-S', 'z'); assert '.start,noatime rw' in entry(); put('boot/loader/entries/astrid.conf', A.replace('subvol=@', 'subvolid=9')); assert 'not as the installer wrote it' in change('-S', 'z', code=1)
step('started from a state, power lost')

# a name is used again: the older state goes only when the new one is there, and no other state has to go, as its kernel makes room
shutil.rmtree(SN); SN.mkdir(); shutil.rmtree(B/'astrid'); put('boot/loader/entries/astrid.conf', A); kernel(1); state('keep', 'a'); kernel(2); put('room', str(10**9 + 5 * 10**7)); assert 'no room on /boot' in state('keep', 'a', code=1) and listed() == ['a']; put('room', str(10**11))
put('nospace', ''); state('keep', 'a', code=1); (T/'nospace').unlink(); assert listed() == ['a']; state('keep', 'b'); kernel(3); change('-S', 'p'); l = listed(); kernel(4); state('keep', 'b'); assert set(listed()) == set(l) and len(sets()) == 3 and not (SN/'b.start').exists()
step('a name used again')

# a change makes the next start a try (root/try), and what did not start gets its name back when somebody goes back from it
E = B/'loader/entries'; assert (T/'run/astrid-try').exists() and 'sort-key astrid-2\n' in entry(); n = autos()[0]; (E/'astrid.conf').rename(E/'astrid+0-2.conf'); put('proc/cmdline', f'rootflags=subvol=@snapshots/{n}.start rw quiet')
assert 'for a look' in state('keep', 'x', code=1) and not (E/'astrid.conf').exists(); state('goback', n); assert (E/'astrid.conf').read_text() == A and not (E/'astrid+0-2.conf').exists() and not (T/'run/astrid-try').exists(); (T/'run/astrid-restart').unlink(); put('proc/cmdline', 'rootflags=subvol=@ rw')
# with Secure Boot each new entry is signed, and so is what one goes back to. A state that cannot sign does not start with it, and without it the entries become as they were
seal = D/'@/usr/lib/astrid/root/seal'; said = lambda: [l for l in log().splitlines() if l.startswith('seal')]; (SN/'.secure').mkdir(); put('disk/@snapshots/.secure/given', ''); put('disk/@/usr/lib/astrid/root/seal', f'#!/bin/bash\n[ "$1" = state ] && cat {T}/secure || echo "seal $*" >> {T}/log\n'); seal.chmod(0o755); log()
change('-S', 'q'); assert said() == ['seal ']; change('-S', 'r'); new = autos()[0]; log(); state('goback', new); assert said() == ['seal ', 'seal ']; (T/'run/astrid-restart').unlink()
old = next(n for n in listed() if not (SN/n/'usr/lib/astrid/root/seal').exists()); put('secure', 'on'); assert 'from before Secure Boot' in state('goback', old, code=1) and not (T/'run/astrid-restart').exists(); put('secure', 'off'); log(); state('goback', old); assert said()[-1] == 'seal open'; (T/'run/astrid-restart').unlink()
step('starts that are counted, and signed')
print('root ok')
