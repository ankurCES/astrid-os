#!/usr/bin/python3
"""Checks who bin/uses counts as being in this computer, and what it says: python3 check-who.py, on any Linux, less than a minute. Sessions, connections, the door and the tailnet are made up, in a folder in /tmp.
What it cannot check without a machine of its own, real shells, the wall and the held key, is in the test machine (os/README.md)"""
import contextlib, json, os, pathlib, queue, re, resource, shutil, socket, struct, subprocess, sys, tempfile, threading, time, atexit
resource.setrlimit(resource.RLIMIT_STACK, (1 << 21, resource.getrlimit(resource.RLIMIT_STACK)[1]))        # what is nested too deep for Python ends in another fault than what is no JSON, and how deep that is hangs on this
HERE = pathlib.Path(__file__).resolve().parent; T = pathlib.Path(tempfile.mkdtemp(prefix='check-who-', dir='/tmp')); atexit.register(shutil.rmtree, T, True)
for d in 'sessions', 'door', 'run/astrid', 'etc', 'bin', 'list', 'users/1000': (T/d).mkdir(parents=True)
def put(name, text): p = T/name; (q := p.with_name(p.name + '.new')).write_text(text); q.rename(p)
text = (HERE.parent/'bin/uses').read_text()
for a, b in (('/run/systemd/sessions', T/'sessions'), ('/run/astrid/door', T/'door'), ('/etc/astrid/nobody', T/'etc/nobody'), ('/home/.astrid-guests', T/'list'), ("'/proc/net/tcp', '/proc/net/tcp6'", f"'{T}/tcp', '{T}/tcp6'"), ("access('/proc/net/tcp'", f"access('{T}/tcp'"), ('/usr/bin/tailscale', T/'bin/tailscale'), ('/usr/bin/journalctl', T/'bin/journalctl'), ('/run/user', T/'users')):
    assert str(a) in text, a; text = text.replace(str(a), str(b))
assert 'STAY = 5 ' in text; put('uses', text.replace('STAY = 5 ', 'STAY = 2 '))        # or this would take a minute more
def tool(name, text): put(f'bin/{name}', '#!/bin/sh\n' + text); (T/'bin'/name).chmod(0o755)
PEERS = {'a': {'DNSName': 'studio-mac.tail1.ts.net.', 'TailscaleIPs': ['100.64.0.2', 'fd7a:115c:a1e0::2']}, 'b': {'DNSName': 'phone.tail1.ts.net.', 'TailscaleIPs': ['100.64.0.3']}, 'c': {'DNSName': 'e\u202evil\nname' + 'x' * 60 + '.ts.net.', 'TailscaleIPs': ['100.64.0.4']}}
put('peers', json.dumps({'Peer': PEERS})); tool('tailscale', f'echo asked >> {T}/asked; exec cat {T}/peers')

def session(n, host, state='active', remote=1): put(f'sessions/{n}', f'# This is private data. Do not parse.\nUID=1000\nSTATE={state}\nREMOTE={remote}\nCLASS=user\n' + (f'REMOTE_HOST={host}\n' if host is not None else '') + 'REALTIME=1798656972910395\n')
def end(n): (T/f'sessions/{n}').unlink()
def hexed(ip): b = socket.inet_pton(socket.AF_INET6 if ':' in ip else socket.AF_INET, ip); return ''.join(b[i:i + 4][::-1].hex().upper() for i in range(0, len(b), 4))
def table(*rows):
    """(state, here, there, uid, inode), as the kernel prints them"""
    for name, six in ('tcp6', True), ('tcp', False):
        put(name, '  sl  local_address\n' + ''.join(f'   {i}: {hexed(a[0])}:{a[1]:04X} {hexed(b[0])}:{b[1]:04X} {s} 00000000:00000000 00:00000000 00000000  {u}        0 {n} 1 0 100\n' for i, (s, a, b, u, n) in enumerate(rows) if (':' in a[0]) == six))
def listen(ip, port, inode=0, uid=1000): return '0A', (ip, port), ('::' if ':' in ip else '0.0.0.0', 0), uid, inode
def conn(a, p, b, q, inode=9, uid=1000): return '01', (a, p), (b, q), uid, inode
table()

class Uses:
    def __init__(self):
        self.p = subprocess.Popen([sys.executable, '-I', T/'uses'], stdout=subprocess.PIPE, text=True, env=os.environ | {'XDG_RUNTIME_DIR': str(T/'run'), 'TZ': 'UTC'}); self.q = queue.Queue(); self.now = {}
        def hear():
            for l in self.p.stdout: self.q.put(json.loads(l))
        threading.Thread(target=hear, daemon=True).start()
    def until(self, test, secs=2.5):
        t = time.monotonic()
        while not (self.now and test(self.now)):
            try: self.now = self.q.get(timeout=max(.01, t + secs - time.monotonic()))
            except queue.Empty: raise AssertionError(f'not within {secs} s: {self.now}') from None
        return round(time.monotonic() - t, 2)
    def says(self, words, secs=2.5): return self.until(lambda s: s['visit'] == words, secs)
    def quiet(self, secs):
        time.sleep(secs)
        while not self.q.empty(): self.now = self.q.get()
        return self.now
def step(s): print(f'{s}: ok', flush=True)

u = Uses()
try:
    u.until(lambda s: s['guests'] == [] and s['visit'] == s['nobody'] == s['away'] == '' and s['camera'] == [], 4)
    # the sentence "nobody else is here" needs all four. The core has not said a word
    assert u.now['missing'] == ['chat']; put('run/astrid/chats.json', '{"who":[]}'); u.until(lambda s: s['missing'] == []); put('door/who.json', '{"who":'); u.until(lambda s: s['missing'] == ['page']); put('door/who.json', '{"open":true,"nobody":false,"who":[],"asks":null}'); u.until(lambda s: s['missing'] == [])
    (T/'sessions').chmod(0); u.until(lambda s: s['missing'] == (['shell'] if os.getuid() else [])) if os.getuid() else None; (T/'sessions').chmod(0o755); u.until(lambda s: s['missing'] == []); (T/'tcp').unlink(); u.until(lambda s: s['missing'] == ['program']); table(); u.until(lambda s: s['missing'] == []); step('what is not counted is named')

    # a shell of a tenth of a second: seen at once, and for a while
    session(3, '100.64.0.2'); time.sleep(.1); end(3); t = u.says('studio-mac is signed in here'); assert t < 1, t; g, = u.now['guests']; assert g | {'id': ''} == {'kind': 'shell', 'id': '', 'name': 'studio-mac', 'thing': '', 'since': 1798656972}, g; u.until(lambda s: s['guests'][0]['id'] == '')        # still shown, but there is nothing left to put out
    assert (T/'run/astrid-visit').read_text() == 'studio-mac is signed in here'; u.quiet(1.2); assert u.now['visit']; u.says(''); assert (T/'run/astrid-visit').read_text() == ''
    for host in '192.168.1.7', 'some.name', '', None, '127.0.0.1': session(4, host); u.says('Somebody is signed in here, from an unknown machine'); end(4)
    session(5, None, remote=0); session(6, '100.64.0.2', state='closing'); assert u.quiet(3.5)['visit'] == ''        # who sits here, and what a shell left behind, are no shell
    session(7, '100.64.0.4'); u.until(lambda s: s['visit'].startswith('evilname')); assert u.now['guests'][0]['name'] == ('evilname' + 'x' * 60)[:24]; end(7); put('sessions/8', '\0\nREMOTE=1\nREALTIME=\n'); time.sleep(1.5); assert u.p.poll() is None; end(8); step('shells')

    # programs: this check itself listens, so its name can be looked up
    s = socket.create_server(('127.0.0.1', 0)); me = open('/proc/self/comm').read().strip()[:24]; inode = os.fstat(s.fileno()).st_ino; LAN, TS = '192.168.1.5', '100.64.0.1'
    u.says('', 9); table(listen('0.0.0.0', 8000, inode), conn(TS, 8000, '100.64.0.2', 50123)); t = u.says(f'studio-mac uses a program here: {me}'); assert t <= 2, t; assert u.now['guests'][0]['thing'] == me and abs(u.now['guests'][0]['since'] - time.time()) < 4
    table(listen('0.0.0.0', 8000, inode)); assert u.quiet(1)['visit']; u.says('', 5)
    table(listen('::', 8000, inode), conn('::ffff:100.64.0.1', 8000, '::ffff:100.64.0.3', 50123)); u.says(f'phone uses a program here: {me}')
    table(listen('::', 8000, inode), conn('fd7a:115c:a1e0::1', 8000, 'fd7a:115c:a1e0::2', 50124)); u.says('phone and 1 more are in this computer'); u.says(f'studio-mac uses a program here: {me}', 7)
    table(conn('fd7a:115c:a1e0::1', 8000, 'fd7a:115c:a1e0::2', 50124)); assert u.quiet(3.5)['visit'] == f'studio-mac uses a program here: {me}'        # it listens no more, and the connection goes on
    # not a visit: what began here, also to the tailnet; this computer with itself; SSH, which is a shell; a share of files that the kernel has open from a low port
    rows = listen('0.0.0.0', 8000, inode), listen('0.0.0.0', 22, 5, 0), conn(LAN, 40000, '203.0.113.9', 443), conn(TS, 40001, '100.64.0.2', 22), conn(TS, 8000, TS, 41000), conn(TS, 41000, TS, 8000), conn('127.0.0.1', 8000, '127.0.0.1', 41001), conn('127.0.0.1', 41001, '127.0.0.1', 8000), conn(TS, 22, '100.64.0.2', 50200, 0, 0), conn(LAN, 800, '192.168.1.9', 2049, 0, 0)
    table(*rows); u.says('', 9); assert u.quiet(2)['visit'] == ''
    # but these are: root's Tailscale handing on what it serves, a program of others, one that listened for a single connection
    table(*rows, conn('127.0.0.1', 8000, '127.0.0.1', 41002), conn('127.0.0.1', 41002, '127.0.0.1', 8000, 7, 0)); u.says(f'Somebody uses a program here: {me}, from an unknown machine')
    table(listen('0.0.0.0', 9, 1, 0), conn(TS, 9, '100.64.0.2', 50125, 2, 0)); u.says('studio-mac uses a program here', 9); table(conn(TS, 5000, '100.64.0.3', 50126, inode)); u.says(f'phone uses a program here: {me}', 9); table(); u.says('', 9)
    # and the kernel tells of a connection that was over before the next look. No guest can come over 127.0.0.1, so this one is only heard, not counted
    assert '1 | 4' in text; step('programs')

    # the page and the chats, with all their words, then more than one
    def page(*who): put('door/who.json', json.dumps({'open': True, 'nobody': False, 'who': [dict(zip(('id', 'name', 'does', 'thing', 'since'), (str(i), *w))) for i, w in enumerate(who)], 'asks': None}))
    # one page is one visit: what it did before does not stand beside what it does now, for no moment. And of its last word it says what it was
    seen = []
    for w, words in ((('Phone', 'looks', 'Firefox', 5), 'Phone looks at Firefox'), (('Phone', 'works', 'Firefox', 5), 'Phone works in Firefox'), (('Phone', 'works', 'the whole screen', 5), 'Phone works on the whole screen'), (('Phone', 'asks', '', 6), 'Phone asks Astrid'), (('Phone', 'looks', 'Blender', 7), 'Phone looks at Blender')): page(w); t = u.until(lambda s: seen.append(s['visit']) or s['visit'] == words); assert t < 1, t
    assert all(' and ' not in w for w in seen), seen; page(); assert u.quiet(1)['visit'] == 'Phone looks at Blender'; page(('Phone', 'looks', 'Mail', 8)); u.says('Phone looks at Mail'); assert len(u.now['guests']) == 1, u.now; put('door/who.json', json.dumps({'who': [{'id': i, 'device': 'n' + i, 'name': 'Phone', 'does': 'looks', 'thing': x, 'since': 9} for i, x in (('1', 'Mail'), ('2', 'Terminal'))]})); u.until(lambda s: [g['thing'] for g in s['guests']] == ['Mail', 'Terminal'])        # but two devices may have the same name
    page(('Phone', 'looks', '', 7)); u.says('Phone looks at this computer', 9); session(3, '100.64.0.2'); u.says('Phone and 1 more are in this computer'); session(4, '192.168.1.7'); session(5, '100.64.0.2'); u.says('Phone and 2 more are in this computer'); u.until(lambda s: sorted(g['id'] for g in s['guests']) == ['0', '3 5', '4']); end(5); u.until(lambda s: sorted(g['id'] for g in s['guests']) == ['0', '3', '4']); page(('Phone', 'looks', '', 7), ('Tablet', 'works', 'Mail', 8)); u.says('Tablet works in Mail. 3 more are in this computer'); page(('Phone', 'looks', '', 7)); u.says('Phone and 2 more are in this computer', 9)        # two shells of one machine are one guest, and go together
    # who puts somebody out while it looks: first what happened, with a name, however many are here
    end(4); page(('Phone', 'looks', 'Mail', 7), ('Phone', 'puts', 'Old', 9)); u.says('Phone puts Old out for good. Phone and 1 more are in this computer', 9); end(3); u.says('Phone puts Old out for good and looks at Mail', 9); session(4, '100.64.0.2')
    page(); end(4); u.says('', 9); session(4, '100.64.0.2'); u.says('studio-mac is signed in here', 9); table(listen('0.0.0.0', 8000, inode), conn(TS, 8000, '100.64.0.2', 50123)); u.says(f'studio-mac is signed in here and uses a program: {me}'); table(); end(4); put('run/astrid/chats.json', '{"who":[{"name":"Phone","since":9}]}'); u.says('Phone reads a chat with Astrid', 9); put('run/astrid/chats.json', '{"who":[]}'); u.says('', 9)
    for bad in '[]', '{"who":1}', '{"who":[1]}', '{"who":[{"name":"x"}]}', '{"who":[{"name":"x","since":"y"}]}', '[' * 60000: put('door/who.json', bad); u.until(lambda s: 'page' in s['missing']); assert u.p.poll() is None; page(); u.until(lambda s: not s['missing'])
    step('the page and the chats')

    # behind the lock: said once, when somebody is back, and only who has gone. The hours are those of the visit
    put('run/astrid-locked', 'locked'); page(('Phone', 'looks', 'Blender', int(time.time()) // 86400 * 86400 + 14 * 3600 + 600)); u.says('Phone looks at Blender'); page(); session(3, '100.64.0.2'); u.until(lambda s: 'studio-mac' in str(s['guests'])); end(3); session(4, '100.64.0.3'); u.until(lambda s: 'phone' in str(s['guests'])); assert u.now['away'] == ''
    u.quiet(3); put('run/astrid-locked', ''); u.until(lambda s: s['away']); a = u.now['away']; assert re.fullmatch(r'Phone looked at Blender, 2:10( PM)? to \d+:\d\d [AP]M\. studio-mac was signed in here', a), a; u.until(lambda s: not s['away']); assert u.now['visit'] == 'phone is signed in here'
    put('run/astrid-locked', 'locked'); u.quiet(1.5); put('run/astrid-locked', ''); assert u.quiet(1.5)['away'] == ''; end(4); u.says('', 9)
    put('run/astrid-locked', 'locked'); page(('Phone', 'works', 'the whole screen', int(time.time()) // 86400 * 86400 + 14 * 3600 + 600)); u.says('Phone works on the whole screen'); page(); u.says('', 9); put('run/astrid-locked', ''); u.until(lambda s: s['away']); a = u.now['away']; assert re.fullmatch(r'Phone worked on the whole screen, 2:10( PM)? to \d+:\d\d [AP]M', a), a; u.until(lambda s: not s['away'])
    # a device that put another one out from there: said first and with its name, and not that it had opened the list for that. "Everybody" only when root has done it
    def behind(*l, nobody=False, rest=4):
        put('run/astrid-locked', 'locked'); now = int(time.time())
        for name, does_, thing, words in l: page((name, does_, thing, now)); u.until(lambda s: any((g['name'], g.get('does'), g['thing']) == (name, does_, thing) for g in s['guests']) and (words == s['visit'] or ' more are in ' in s['visit']), 9)
        if nobody: put('etc/nobody', 'x\n')
        if rest: page(); u.quiet(rest)
        put('run/astrid-locked', ''); t = time.monotonic(); said = []
        if not rest: time.sleep(1.2); page()        # unlocked while it is still at it
        while time.monotonic() < t + 3:
            with contextlib.suppress(queue.Empty): said.append(u.q.get(timeout=.2)['away'])
        (T/'etc/nobody').unlink(missing_ok=True); return [re.sub(r', \d+:\d\d( [AP]M)?( to \d+:\d\d)?( [AP]M)?', '', w) for w in said if w]
    LIST, OLD, ALL = ('phone', 'lists', '', 'phone looks at the list of devices'), ('phone', 'puts', 'old-tablet', 'phone puts old-tablet out for good'), ('phone', 'empties', '', 'phone puts everybody out'); a = behind(('phone', 'looks', '', 'phone looks at this computer'), OLD); assert a == ['phone put old-tablet out for good'], a        # nothing was shown there, so there is no more to say
    a = behind(LIST, OLD); assert a == ['phone put old-tablet out for good'], a; a = behind(LIST, OLD, rest=.3); assert a == ['phone put old-tablet out for good'], a; a = behind(LIST, OLD, rest=0); assert a == ['phone put old-tablet out for good'], a; a = behind(LIST); assert a == ['phone looked at the list of devices'], a; a = behind(LIST, ALL); assert a == ['phone looked at the list of devices'], a; a = behind(LIST, ALL, nobody=True); assert a == ['phone put everybody out'], a
    a = behind(('phone', 'looks', '', 'phone looks at this computer'), ('phone', 'works', 'Mail', 'phone works in Mail'), rest=0); assert a == ['phone worked in Mail. phone looked at this computer'], a        # also when it is still at it, and before what matters less
    a = behind(('phone', 'looks', 'Mail', 'phone looks at Mail'), rest=0); assert a == ['phone looked at Mail'], a; a = behind(('phone', 'looks', 'Notes', 'phone looks at Notes'), rest=.3); assert a == ['phone looked at Notes'], a        # another window: the first one still shows for a moment
    a = behind(*[(n, 'looks', 'Mail', f'{n} looks at Mail') for n in 'abc'], LIST, OLD); assert a[0].startswith('phone put old-tablet out for good. a looked at Mail') and a[0].endswith('And 1 more'), a; step('while you were away')
    # the same thing more than once: from the first time to the last. And behind the lock nobody is named a moment longer than they are in
    day = int(time.time()) // 86400 * 86400; put('run/astrid-locked', 'locked'); u.quiet(1.2)
    for does_, h, words in ('works', 1, 'Phone works in Clock'), ('looks', 2, 'Phone looks at Clock'), ('works', 3, 'Phone works in Clock'): page(('Phone', does_, 'Clock', day + h * 3600)); u.says(words)
    page(); u.says('', 2); put('run/astrid-locked', ''); u.until(lambda s: s['away']); a = u.now['away']; assert re.match(r'Phone worked in Clock, 1:00( AM)? to .*\. Phone looked at Clock, 2:00', a), a; u.until(lambda s: not s['away'])
    # the times are those of the zone of now, also when it changed since this was started
    zone, was = {'time': time}, os.environ.get('TZ'); exec(next(l for l in text.splitlines() if l.startswith('def clock(')), zone); os.environ['TZ'] = 'UTC'; time.tzset(); a = zone['clock'](0); os.environ['TZ'] = 'JST-9'; b = zone['clock'](0); assert (a, b) == ('12:00 AM', '9:00 AM'), (a, b); os.environ.pop('TZ') if was is None else os.environ.update(TZ=was); time.tzset()

    # who was let in is said for a week: after each unlocking on the first day, then after the first of each day. Not in the first minutes, when root says it itself, not who still waits for the password, and nothing from a list that is not in order
    def lets(*l): put('list/guests.json', json.dumps([{'id': 'n' + n, 'name': n, 'since': int(time.time() - ago), 'counts': counts} | ({'grew': int(time.time() - grew[0]), 'work': grew[1:] != ['ask'], 'ask': 'ask' in grew} if grew else {}) for n, ago, counts, *grew in l]))
    def unlocks():
        put('run/astrid-locked', 'locked'); u.quiet(1.3); put('run/astrid-locked', ''); t = time.monotonic(); said = []
        while time.monotonic() < t + 2.2:
            with contextlib.suppress(queue.Empty): said.append(u.q.get(timeout=.2)['lets'])
        return [w for w in said if w]
    def first(): global u; u.p.kill(); u = Uses(); u.until(lambda s: True, 4); return u.now['lets']        # signing in is an unlocking too, and with it this begins anew
    H, D = 3600, 86400; day = lambda ago: time.strftime('%A', time.gmtime(time.time() - ago)); assert u.now['lets'] == '' and unlocks() == []; lets(('Phone', 2 * D, True)); assert u.quiet(1.5)['lets'] == '' and unlocks() == [f'Phone can get in since {day(2 * D)}'] and u.quiet(1.5)['lets'] == '' and unlocks() == [], 'once a day'
    today = time.gmtime(time.time() - 400).tm_mday == time.gmtime().tm_mday; lets(('Phone', 2 * D, True), ('Tablet', 400, True)); assert not today or unlocks() == unlocks() == ['Tablet can get in since today']; assert first() == 'Tablet and Phone can get in'        # the newest first: it is the one that somebody may not know of
    lets(('Tablet', 7 * D - 60, True), ('Old', 7 * D + 60, True), ('New', 200, True), ('Waits', 400, False)); a = first(); assert a == f'Tablet can get in since last {day(7 * D - 60)}', a
    lets(*[(n, 3 * D, True) for n in 'abcde']); a = first(); assert a == 'e, d and 3 more can get in', a; put('etc/nobody', 'x\n'); assert first() == ''; (T/'etc/nobody').unlink()
    # one more right counts from its own day, and its sentence says that and not since when it can get in. With several the first sentence stays as it is
    lets(('Phone', 40 * D, True, 2 * D)); a = first(); assert a == f'Phone may also work here since {day(2 * D)}', a; lets(('Phone', 40 * D, True, 2 * D, 'ask')); a = first(); assert a == f'Phone may also ask Astrid since {day(2 * D)}', a; lets(('Phone', 40 * D, True, 200)); assert first() == '', 'root says it itself'; lets(('Phone', 40 * D, True, 7 * D + 60)); assert first() == ''; lets(('Phone', 40 * D, True, 2 * D), ('Tablet', 3 * D, True)); a = first(); assert a in ('Phone and Tablet can get in', 'Tablet and Phone can get in'), a
    for bad in '{', '[1]', '[{"name": "x"}]', '{}': put('list/guests.json', bad); assert first() == '' and u.p.poll() is None
    (T/'list/guests.json').unlink(); step('who can get in')

    # everybody is out: whoever has gone is forgotten at once, not a while later
    session(3, '100.64.0.2'); u.says('studio-mac is signed in here'); end(3); put('etc/nobody', 'Everybody is out: somebody unknown\n--shields-up=false\n'); u.until(lambda s: s['visit'] == ''); assert u.now['nobody'] == 'Everybody is out: somebody unknown'
    # behind the lock too, for as long as it is so. That sentence is nobody who has just left
    put('etc/nobody', ''); assert u.quiet(1.3)['nobody'] == 'Everybody is out'; put('etc/nobody', 'x\n')        # the disk was full, so nothing stands in it. That it is there is what counts
    def says(words): return u.quiet(1.3) and (T/'run/astrid-visit').read_text() == words
    assert says('Nobody gets in'); page(('Phone', 'looks', 'Firefox', 5)); assert says('Phone looks at Firefox. Nobody gets in'); page(); u.says('', 9); assert says('Nobody gets in'); (T/'etc/nobody').unlink(); u.until(lambda s: s['nobody'] == ''); assert says('')
    # and what root asks for that: the sentence, then what is to be cut
    def now(*kinds): r = subprocess.run([sys.executable, '-I', T/'uses', 'now'], capture_output=True, text=True, env=os.environ | {'XDG_RUNTIME_DIR': '/nowhere'}); assert r.returncode == 0, r.stderr; return r.stdout.splitlines()
    u.p.kill(); assert now() == []; lets(('Phone', 5, True)); assert now() == []; lets(('Phone', 290, False)); assert now() == ['Everybody is out: Phone']; lets(('Phone', 301, False)); assert now() == []; page(('Phone', 'looks', 'Firefox', 5)); session(3, '100.64.0.2'); assert now() == ['Everybody is out: Phone and studio-mac'], now(); session(4, '1.2.3.4'); page(); assert now() == ['Everybody is out: studio-mac and somebody unknown'], now(); session(6, '1.2.3.4'); assert now() == ['Everybody is out: studio-mac and somebody unknown'], now(); session(6, '1.2.3.5'); assert now() == ['Everybody is out: studio-mac and 2 unknown'], now(); end(6)        # one machine is one, however often it is here
    table(listen('::', 8000, inode), conn('fd7a:115c:a1e0::1', 8000, 'fd7a:115c:a1e0::2', 50124), conn('::ffff:100.64.0.1', 8000, '::ffff:100.64.0.9', 50123), conn(TS, 40001, '100.64.0.2', 22)); l = now(); assert l[0] == 'Everybody is out: studio-mac and 2 unknown' and sorted(l[1:]) == ['100.64.0.1:8000 100.64.0.9:50123', '[fd7a:115c:a1e0::1]:8000 [fd7a:115c:a1e0::2]:50124'], l
    end(3); end(4); page(*[(n, 'looks', 'x', 1) for n in 'edcba']); assert now()[0] == 'Everybody is out: a, b, c, 2 more, studio-mac and somebody unknown'.replace('a, b, c, 2 more, studio-mac', 'a, b, c, 3 more'), now(); table(); page(('A', 'asks', '', 1), ('B', 'works', 'x', 1)); assert now() == ['Everybody is out: A and B']; page(('A', 'looks', 'x', 1), ('B', 'looks', 'x', 1), ('A', 'empties', '', 2)); assert now() == ['Everybody is out: B. A did it'], now(); page(('A', 'empties', '', 2)); assert now() == ['Everybody is out. A did it'], now()
    for bad in '{}', '[' * 60000: put('door/who.json', bad); assert now() == ['Everybody is out'], bad[:9]        # what the door says cannot be read, so nobody knows who looks: then it is somebody
    page()
    table(listen('0.0.0.0', 8000, inode), *[conn(LAN, 40000 + i % 20000, f'203.0.113.{i // 20000}', 443) for i in range(60000)], conn(TS, 8000, '100.64.0.2', 50123)); t = time.monotonic(); assert now() == ['Everybody is out: studio-mac', '100.64.0.1:8000 100.64.0.2:50123'], now(); t = time.monotonic() - t; assert t < 2, f'{t:.1f} s, and root/out waits for 2'; table()        # nobody hides at the end of a long list
    put('users/1000/astrid-visit', 'phone uses a program here: python'); assert now() == ['Everybody is out']; put('users/1000/astrid-visit', 'Phone looks at Firefox. Nobody gets in'); assert now() == ['Everybody is out']; put('users/1000/astrid-visit', 'Nobody gets in'); assert now() == []; put('users/1000/astrid-visit', ''); assert now() == []        # the Line named somebody who had just left
    (T/'users/1000/astrid-visit').unlink(); os.mkfifo(T/'users/1000/astrid-visit'); t = time.monotonic(); assert now() == [] and time.monotonic() - t < 1; tool('tailscale', 'exec sleep 9'); session(3, '100.64.0.2'); t = time.monotonic(); assert now() == ['Everybody is out: somebody unknown'] and time.monotonic() - t < 1; end(3); step('everybody is out')

    # the last 30 days, out of the system's journal
    B = {'_BOOT_ID': 'x'}; at = lambda t: {'__REALTIME_TIMESTAMP': str(t * 10**6)}; NEW, END = '8d45620c1a4348dbb17410da57c60c66', '3354939424b4456d9802ca8333ed424a'
    log = [B | at(100) | {'SYSLOG_IDENTIFIER': 'sshd-session', '_PID': '7', 'MESSAGE': 'Accepted publickey for tess from 100.64.0.2 port 1 ssh2: ED25519 SHA256:x'}, B | at(101) | {'SYSLOG_IDENTIFIER': 'systemd-logind', 'MESSAGE_ID': NEW, 'SESSION_ID': '3', 'LEADER': '7', 'MESSAGE': ''}, B | at(102) | {'SYSLOG_IDENTIFIER': 'systemd-logind', 'MESSAGE_ID': NEW, 'SESSION_ID': '4', 'LEADER': '8', 'MESSAGE': 'at the screen'},
           B | at(160) | {'SYSLOG_IDENTIFIER': 'systemd-logind', 'MESSAGE_ID': END, 'SESSION_ID': '3', 'MESSAGE': ''}, B | at(300) | {'SYSLOG_IDENTIFIER': 'astrid-visit', 'MESSAGE': json.dumps({'name': 'Phone', 'does': 'looks', 'thing': 'Blender', 'since': 200, 'until': 300})}, B | at(301) | {'SYSLOG_IDENTIFIER': 'astrid-visit', 'MESSAGE': '{"name":'}, B | at(302) | {'SYSLOG_IDENTIFIER': 'sshd-session', '_PID': '9', 'MESSAGE': [1, 2]}]
    put('log', '\n'.join(map(json.dumps, log)) + '\n'); tool('journalctl', f'exec cat {T}/log'); tool('tailscale', f'exec cat {T}/peers'); r = subprocess.run([sys.executable, '-I', T/'uses', 'past'], capture_output=True, text=True); assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [{'kind': 'page', 'name': 'Phone', 'thing': 'Blender', 'does': 'looks', 'since': 200, 'until': 300}, {'kind': 'shell', 'name': 'studio-mac', 'thing': '', 'since': 101, 'until': 160}], r.stdout
    put('log', '\n'.join(json.dumps(B | at(1000 + i) | {'SYSLOG_IDENTIFIER': 'astrid-visit', 'MESSAGE': json.dumps({'name': 'Phone', 'does': 'looks', 'thing': '', 'since': i, 'until': i + 1})}) for i in range(900)) + '\n'); r = subprocess.run([sys.executable, '-I', T/'uses', 'past'], capture_output=True, text=True); assert len(json.loads(r.stdout)) == 900, 'the sheet says what it leaves out, this does not'; step('the last 30 days')
    # started behind the lock, as after an update: who was in since it locked and has gone is still told, and who was in before that is not
    now_ = int(time.time()); put('log', '\n'.join(json.dumps(B | at(e) | {'SYSLOG_IDENTIFIER': 'astrid-visit', 'MESSAGE': json.dumps({'name': 'Phone', 'does': d, 'thing': w, 'since': s, 'until': e})}) for d, w, s, e in (('looks', 'Notes', now_ - 900, now_ - 800), ('works', 'Mail', now_ - 500, now_ - 400), ('works', 'Mail', now_ - 300, now_ - 200))) + '\n')
    u.p.kill(); page(); put('run/astrid-locked', 'locked'); os.utime(T/'run/astrid-locked', (now_ - 600, now_ - 600)); u = Uses(); u.until(lambda s: True); u.quiet(.5); put('run/astrid-locked', ''); u.until(lambda s: s['away']); a = u.now['away']; c = lambda t: time.strftime('%-I:%M', time.gmtime(t)); assert a.startswith(f'Phone worked in Mail, {c(now_ - 500)}') and c(now_ - 200) in a and 'Notes' not in a, a; step('started behind the lock')
finally: u.p.kill()

# it ends with the shell that reads it
p = subprocess.Popen([sys.executable, '-I', T/'uses'], stdout=subprocess.PIPE, env=os.environ | {'XDG_RUNTIME_DIR': str(T/'run')}); p.stdout.readline(); p.stdout.close(); p.wait(3); step('ends with the shell')
print('who ok')
