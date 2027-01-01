#!/usr/bin/python3 -I
"""The mail service: keeps the passwords and the newest mails, sorts them, waits for new ones, and lets a letter go out once root says so.

astrid-mail.socket starts it as a user of its own, so no program of the person can read the password or the letters. JSON lines at /run/astrid/mail.sock, one answer
after the other; what may take a while (talk, find with all, file) goes over a connection of its own. Who asks is told by the user, and by the unit they run in:
that is a wall for `send` (only root can say it, and rootd says it only after Super+Y was held) and a guard for the rest.

The sheet (astrid-sheets.service). `for` left out means astrid; `id` is ACCOUNT/THREAD, or new/DRAFT for a letter that answers nothing
  list pile? for?        {"waits":[NAME],"rows":[ROW],"piles":{PILE:[ALL,NEW]},"state":WORDS,"asof":TIME,"accounts":{N:ADDRESS},"drafts":[{"draft","id","to","subject","line","files","when","by","state","note"}]}
  talk id for?           {"mails":[MAIL],"draft":DRAFT|null,"account":N,"pile":PILE,"more":bool}. "back" of a MAIL: whom an answer goes to. more: the same once more follows, whole, or as whole as it gets without a network. For the person it counts as read
  find words all? for?   {"rows":[ROW]}. all: Google looks through everything there ever was
  people words           {"people":[[NAME,ADDRESS]]}, to whom the person has written
  put ids to             archive inbox bin read unread. inbox also brings back out of the bin
  sort id pile           {"was":PILE|""}, for the way back: pile "" forgets what was taught
  code id                {"code"}        file id n k for?   {"data":BASE64,"more"} …        sent-as id n   {"html"}, a page that reaches no network and runs nothing
  draft …                {"draft":ID}. New without `draft`, or with one that nobody has. Then only what is given changes. With `answers` [ID,N] address, subject and account come by themselves,
                         and without `draft` an answer goes on that was begun in this conversation
  attach draft name data more    {"k"}. The pieces of a file come over one connection, and an error there closes it
  unattach draft k back?    drop draft    seal draft   {"hash","new":[ADDRESS]}
  join who key           {"account":N}    leave account    dates for?   {"rows":[DATE]}    reply id n yes   {"draft":ID}
  listen                 as for the Line, and {"changed":true} whenever `list` would say something else
The Line (astrid-shell.service)
  listen                 {"state":WORDS} at once and at each change, {"new":{"id","who","subject","pile","code"}}, {"sent":{"draft","note"}}; {"none":true} when no mail is connected, then it closes
  now                    the network is back, or the lid was opened
Root
  letter draft           {"title","head","lines","hash"}        send draft hash   {"note"} or {"error"}

Nothing of a mail, a letter or a server is ever printed: a fault says its kind and its lines, never its words."""
import base64, binascii, collections, contextlib, email.utils, errno, html, json, mimetypes, os, re, secrets, select, shutil, socket, sqlite3, struct, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import box
from box import GONE, Refused, Trouble, Unable, Unclear, flat, listing

HOME, PROC = '/home/.astrid-mail', '/proc'
MOST, SLICE, TEXT = 4 << 20, 1_500_000, 200_000        # letters in a line; bytes of a file at once; letters of a mail
REST, QUIET, LOOKS, HERS, FILES = 300, 60, (3, 10, 30, 60), 40, 25 << 20        # seconds until the second line closes; until the service ends without an account; between two looks for a letter; mails that are fetched to be judged at once; bytes in a letter
AWAY, HELD = 'Not connected', 'A code or a sign-in link stands here. It is for the person only'
TABLES = '''
CREATE TABLE IF NOT EXISTS accounts(n INTEGER PRIMARY KEY AUTOINCREMENT, who TEXT UNIQUE, key TEXT, name TEXT DEFAULT '', imap TEXT, smtp TEXT, asof REAL DEFAULT 0, refused INT DEFAULT 0, looked INT DEFAULT 0);
CREATE TABLE IF NOT EXISTS folders(account INT, name TEXT, valid INT, PRIMARY KEY(account, name));
CREATE TABLE IF NOT EXISTS mails(n INTEGER PRIMARY KEY AUTOINCREMENT, account INT, folder TEXT, uid INT, thread TEXT, at REAL, msgid TEXT, seen INT, answered INT, inbox INT, mine INT, whole INT, secret INT, doubt INT, pile TEXT, who TEXT, name TEXT, subject TEXT, line TEXT, code TEXT, links TEXT, ics TEXT, rest TEXT, found REAL, UNIQUE(account, folder, uid));
CREATE INDEX IF NOT EXISTS threads ON mails(account, thread);
CREATE INDEX IF NOT EXISTS inbox ON mails(inbox) WHERE inbox;
CREATE VIRTUAL TABLE IF NOT EXISTS words USING fts5(who, subject, body);
CREATE TABLE IF NOT EXISTS people(address TEXT PRIMARY KEY, name TEXT, at REAL);
CREATE TABLE IF NOT EXISTS taught(who TEXT PRIMARY KEY, pile TEXT);
CREATE TABLE IF NOT EXISTS letters(id TEXT PRIMARY KEY, account INT, thread TEXT, state TEXT, hash TEXT DEFAULT '', number TEXT, at REAL, tried INT DEFAULT 0, by TEXT, d TEXT);'''
SHORT = 'n, account, thread, at, seen, answered, inbox, mine, whole, secret, doubt, pile, who, name, subject, line, code'
REST_OF = ('to', 'cc', 'back', 'id', 'refs', 'files', 'body', 'html', 'gmail', 'bulk', 'auto', 'text')

def clock(t): time.tzset(); return time.strftime('%-I:%M %p' if time.time() - t < 72000 else '%b %-d, %-I:%M %p', time.localtime(t))
def size(n):
    """As the sheets write it. This process can not see their code."""
    for u in 'bytes', 'KB', 'MB':
        if n < 999.5 or u == 'MB': return '1 byte' if (u, n) == ('bytes', 1) else f'{n:.1f} {u}' if u != 'bytes' and n < 9.95 else f'{n:.0f} {u}'
        n /= 1000
def begins(t): t = flat(t); return t if len(t) <= 200 else t[:200].rpartition(' ')[0] + ' …' if ' ' in t[:200] else t[:199] + '…'
def room(files, more=0):
    if sum(f['size'] for f in files) + more > FILES: raise Trouble('Google takes 25 MB at most. These files have more')
def fault(e):
    l = []; t = e.__traceback__
    while t: l.append(f'{os.path.basename(t.tb_frame.f_code.co_filename)}:{t.tb_lineno}'); t = t.tb_next
    print(f'A mistake in the mail service: {type(e).__name__} at {" > ".join(l[-6:])}', file=sys.stderr, flush=True)
    if getattr(e, 'sqlite_errorcode', 0) & 255 in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB):        # systemd starts it again, and then it takes out of the old database what can be read
        with contextlib.suppress(OSError): open(HOME + '/damaged', 'w').close()
        os._exit(1)
def full(e): return getattr(e, 'errno', 0) == errno.ENOSPC or getattr(e, 'sqlite_errorcode', 0) == sqlite3.SQLITE_FULL
def why(e): return str(e) if isinstance(e, Trouble) else 'The disk is full' if full(e) else 'Mail made a mistake, and nothing was done'
def apart(f, *a):
    t = threading.Thread(target=f, args=a, daemon=True); t.start(); return t


# ---- what is asked for: exact fields, exact kinds. Everything else ends here

def text(most, pattern=None): return lambda v: type(v) is str and len(v) <= most and (pattern is None or re.fullmatch(pattern, v, re.ASCII) is not None)
def number(v): return type(v) is int and 0 < v < 1 << 53
ID, LETTER = r'\d{1,6}/[0-9a-f]{1,16}|new/[0-9a-z]{6,20}', r'[0-9a-z]{6,20}'
FIELDS = {'id': text(40, ID), 'ids': lambda v: type(v) is list and 0 < len(v) <= 5000 and all(map(text(40, ID), v)), 'n': number, 'account': number, 'k': text(40, r'\d+(\.\d+)*'), 'draft': text(20, LETTER), 'for': text(6, 'person|astrid'), 'pile': text(8, '|'.join(('', *box.PILES))), 'words': text(200), 'all': lambda v: type(v) is bool,
          'to': text(8000), 'cc': text(8000), 'bcc': text(8000), 'subject': text(1000), 'text': text(1_000_000), 'answers': lambda v: type(v) is list and len(v) == 2 and text(40, ID)(v[0]) and number(v[1]), 'by': text(6, 'person|astrid'), 'name': text(300), 'data': text(MOST), 'more': lambda v: type(v) is bool, 'yes': lambda v: type(v) is bool, 'read': lambda v: type(v) is bool, 'back': lambda v: type(v) is bool, 'who': text(200), 'key': text(200), 'hash': text(64, '[0-9a-f]{64}')}
WORDS = {w: (who, set(must.split()), set(may.split())) for who, l in {'sheets': (('list', '', 'pile for'), ('talk', 'id', 'for read'), ('find', 'words', 'all for'), ('people', 'words', ''), ('put', 'ids to', ''), ('sort', 'id pile', ''), ('code', 'id', ''), ('file', 'id n k', 'for'), ('sent-as', 'id n', ''),
         ('draft', '', 'draft account to cc bcc subject text answers by'), ('attach', 'draft name data more', ''), ('unattach', 'draft k', 'back'), ('drop', 'draft', ''), ('seal', 'draft', ''), ('join', 'who key', ''), ('leave', 'account', ''), ('dates', '', 'for'), ('reply', 'id n yes', '')),
         'shell': (('listen', '', ''), ('now', '', '')), 'root': (('letter', 'draft', ''), ('send', 'draft hash', ''))}.items() for w, must, may in l}

def understood(line, who):
    def pairs(p):
        if len(dict(p)) != len(p): raise ValueError('a key twice')
        return dict(p)
    try: m = json.loads(line.decode(), object_pairs_hook=pairs)
    except (ValueError, RecursionError): raise Trouble('Not understood') from None
    do = m.pop('do', None) if type(m) is dict else None
    if type(do) is not str or do not in WORDS: raise Trouble('Not understood')
    whose, must, may = WORDS[do]
    if whose != who and (do, who) != ('listen', 'sheets'): raise Trouble('Not for you')
    if not must <= set(m) <= must | may or not all(FIELDS[k](v) for k, v in m.items()) or do == 'put' and m['to'] not in ('archive', 'inbox', 'bin', 'read', 'unread'): raise Trouble('Not understood')
    return do, m
def caller(pid, uid):
    """By the unit a program runs in. A program of the person can move itself into one of these, and this service cannot ask their systemd: so it is a guard and no wall."""
    if uid == 0: return 'root'
    try: u = open(f'{PROC}/{pid}/cgroup').read(9999).rpartition('::')[2].strip()
    except OSError: return ''
    m = re.fullmatch(rf'/user\.slice/user-{uid}\.slice/user@{uid}\.service/(?:[\w.@\\-]+\.slice/)*astrid-(sheets|shell)\.service', u, re.ASCII); return m[1] if m else ''


class Store:
    """One database, for one thread at a time."""
    def __init__(s, path): s.lock = threading.RLock(); s.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None); s.db.row_factory = sqlite3.Row; s.db.executescript('PRAGMA secure_delete=ON; PRAGMA temp_store=MEMORY;' + TABLES)
    def all(s, q, *a):
        with s.lock: return [dict(r) for r in s.db.execute(q, a)]
    def one(s, q, *a): return next(iter(s.all(q, *a)), None)
    @contextlib.contextmanager
    def change(s):
        """All of it or nothing, and on the disk when it is over."""
        with s.lock:
            if s.db.in_transaction: yield s.db; return
            s.db.execute('BEGIN IMMEDIATE')
            try: yield s.db; s.db.execute('COMMIT')
            except BaseException: s.db.in_transaction and s.db.execute('ROLLBACK'); raise
    def rescue(s, path):
        """Takes out of a damaged database what no server has: accounts, letters, lessons, people. From both ends, and what cannot be read is left out."""
        with s.change() as db, contextlib.closing(sqlite3.connect(path)) as old:
            for t in 'accounts', 'letters', 'taught', 'people':
                ns = []
                for way in '', 'DESC':
                    with contextlib.suppress(sqlite3.DatabaseError): [ns.append(n) for n, in old.execute(f'SELECT rowid FROM {t} NOT INDEXED ORDER BY rowid {way}')]
                for n in ns:
                    with contextlib.suppress(sqlite3.DatabaseError): l = old.execute(f'SELECT * FROM {t} WHERE rowid=?', (n,)); r = l.fetchone(); db.execute(f'INSERT OR IGNORE INTO {t}({",".join(c[0] for c in l.description)}) VALUES({",".join("?" * len(r))})', r)
            db.execute('UPDATE accounts SET asof=0, looked=0')
    def forget(s, ns):
        with s.change() as db: l = [(n,) for n in ns]; db.executemany('DELETE FROM words WHERE rowid=?', l); db.executemany('DELETE FROM mails WHERE n=?', l)


class Account:
    """One account with its two lines: one sleeps in the inbox, the other one works when there is something to do."""
    def __init__(a, post, r): a.post, a.db, a.n, a.who, a.key, a.imap, a.smtp = post, post.db, r['n'], r['who'], r['key'], r['imap'], r['smtp']; a.lock, a.looking, a.wake = threading.RLock(), threading.Lock(), threading.Event(); a.line = a.ear = a.timer = None; a.used, a.state, a.gone, a.refused = 0, '', False, bool(r['refused']); a.state = a.no() if a.refused else ''; a.valid = {f['name']: f['valid'] for f in a.db.all('SELECT * FROM folders WHERE account=?', a.n)}
    def no(a): return box.REFUSED if len(a.post.accounts) < 2 else f'Google does not take the app password of {a.who} any more. Enter connects it again'
    def get(a, what): return (a.db.one(f'SELECT {what} FROM accounts WHERE n=?', a.n) or {what: 0})[what]
    def set(a, **k):
        with a.db.change() as db: [db.execute(f'UPDATE accounts SET {x}=? WHERE n=?', (v, a.n)) for x, v in k.items()]
    def say(a, t):
        if t != a.state: a.state = t; a.post.said()
    def away(a, t=AWAY): at = a.get('asof'); return t + (f'. This is your mail as of {clock(at)}' if at else '')

    # the line that waits
    def run(a):
        wait = 5
        while not a.gone:
            a.wake.clear()
            if a.refused: a.wake.wait(); continue        # until it is connected again. Asking on with a wrong password locks an account
            try:
                a.ear = box.Line(a.who, a.key, a.imap); a.ear.select('INBOX'); a.sync(); wait = 5
                while not a.gone: a.ear.idle(box.RENEW); a.sync()        # also when nothing was heard: what was read or answered on the phone is not always said
            except Refused: a.wrong()
            except Exception as e:
                net = isinstance(e, (OSError, box.imaplib.IMAP4.error)) and not full(e); net or isinstance(e, Trouble) or fault(e)
                a.gone or a.say(a.away() if net else str(e) if isinstance(e, Trouble) else a.away(why(e)))
            if a.ear: a.ear.close(); a.ear = None
            if not a.gone and not a.refused: a.wake.wait(wait); wait = min(300, wait * 2)
    def wrong(a): a.refused = True; a.set(refused=1); a.say(a.no())
    def now(a):
        """Lines from before the lid was closed are dead, and nobody told them."""
        a.wake.set(); [l.cut() for l in (a.ear, a.line) if l]

    # the line that works
    def with_(a, f):
        """One request, over a new line if the old one died meanwhile."""
        with a.lock:
            while True:
                old = a.line
                try:
                    if a.refused: raise Refused(a.no())
                    if a.gone: raise Trouble('This account is not connected any more')
                    if not a.line: a.line = box.Line(a.who, a.key, a.imap, a.valid)
                    r = f(a.line); a.used = time.monotonic()
                    if not a.timer: a.close_in(REST)
                    return r
                except Refused: a.wrong(); raise
                except (OSError, box.imaplib.IMAP4.abort):
                    a.hang_up()
                    if not old: raise Trouble(a.away()) from None
                except box.imaplib.IMAP4.error: a.hang_up(); raise Unable('The mail server did not do that') from None        # what is left of its answer must not be taken for the next one
    def heads(a, folder, uids, bare=False):
        """What has to be known of some mails. If the server fails at one of them, each comes alone, and that one without its parts."""
        try: return a.with_(lambda l: l.heads(folder, uids, bare))
        except Unable:
            if bare: raise
            return a.heads(folder, uids, True) if len(uids) == 1 else [m for u in uids for m in a.heads(folder, [u])]
    def close_in(a, t): a.timer = threading.Timer(t, a.close_line); a.timer.daemon = True; a.timer.start()
    def close_line(a):
        with a.lock: a.timer = None; left = a.used + REST - time.monotonic(); a.close_in(left) if left > .1 and a.line else a.hang_up()
    def hang_up(a):
        with a.lock:
            if a.line: a.line.close(); a.line = None
    def end(a):
        a.gone = True; a.now()
        with a.lock: a.hang_up()

    def sync(a):
        """Looks at the newest mails: what is new, what has other marks, what is gone."""
        with a.looking:
            first, fresh, changed = not a.get('looked'), [], False
            if first: people = a.with_(lambda l: l.written_to()); a.post.wrote(people)
            folders = a.with_(lambda l: l.folders); a.db.forget(r['n'] for r in a.db.all(f"SELECT n FROM mails WHERE account=? AND folder NOT IN ('bin', {','.join('?' * len(folders))})", a.n, *folders))        # Gmail does not show it any more
            for folder in folders:
                marks, valid, least = a.with_(lambda l: l.newest(folder)); anew = first or a.valid.get(folder) != valid
                if anew: a.db.forget(r['n'] for r in a.db.all('SELECT n FROM mails WHERE account=? AND folder=?', a.n, folder))
                with a.db.change() as db:
                    kept = {r['uid']: r for r in a.db.all('SELECT n, uid, seen, answered, inbox, found FROM mails WHERE account=? AND folder=?', a.n, folder)}
                    gone = [r['n'] for u, r in kept.items() if u not in marks and (u > least or (r['found'] or 0) < time.time() - 86400)]; other = [(*m[:3], kept[u]['n']) for u, m in marks.items() if u in kept and m[:3] != tuple(map(bool, (kept[u]['seen'], kept[u]['answered'], kept[u]['inbox'])))]
                    a.db.forget(gone); db.executemany('UPDATE mails SET seen=?, answered=?, inbox=? WHERE n=?', other); db.execute('INSERT OR REPLACE INTO folders VALUES(?,?,?)', (a.n, folder, valid)); changed |= bool(gone or other)
                a.valid[folder] = valid
                new = sorted(set(marks) - set(kept), reverse=True)
                for i in range(0, len(new), 50):
                    if first: a.say(f'Fetching your mail for the first time, {i:,} of {len(new):,}')
                    l = a.heads(folder, new[i:i + 50]); known = a.post.keep(a, l); changed = True
                    if not anew: fresh += [m for m in l if m['uid'] >= least and m['inbox'] and not m['seen'] and not m['mine'] and m['msgid'] not in known]
            with a.db.change() as db: db.execute("DELETE FROM letters WHERE state='sent' AND at<?", (time.time() - 7 * 86400,)); a.db.forget(r['n'] for r in a.db.all("SELECT n FROM mails WHERE account=? AND folder='bin' AND found<?", a.n, time.time() - 30 * 86400)); a.set(asof=time.time(), looked=1)
            a.say('')
            if changed: a.post.tell('sheets', changed=True)
            for m in sorted(fresh, key=lambda m: m['at'])[-3:]:        # after a week away nobody wants to hear all of them
                l = a.db.all(f'SELECT {SHORT} FROM mails WHERE account=? AND thread=? ORDER BY at', a.n, m['thread'])
                if l and not (r := a.post.row(l, False))['doubt']: a.post.tell(new=dict(id=r['id'], who=r['who'] if not r['secret'] else a.post.veiled(m), subject='' if r['secret'] else r['subject'], pile=r['pile'], code=r['code']))

    def fill(a, l):
        """Fetches the whole text of mails (rows of the table) of which only the first part is here."""
        for folder in {m['folder'] for m in l if not m['whole'] and m['folder'] != 'bin'}:
            some = [m for m in l if m['folder'] == folder and not m['whole']]
            for i in range(0, len(some), 20): a.post.keep_text(a.with_(lambda line: line.all_of(folder, some[i:i + 20])))
    def begins_before(a, l): return l[0]['folder'] != 'INBOX' and bool(l[0]['refs']) and l[0]['refs'][0] not in {m['id'] for m in l}
    def older(a, thread, l):
        """A conversation that begins before the mails that are kept. Whether something came."""
        if l and not a.begins_before(l): return False
        have = {m['uid'] for m in l if m['folder'] != 'bin'}; uids = [u for u in a.with_(lambda line: line.thread(thread)) if u not in have]
        if uids: a.post.keep(a, a.heads(a.with_(lambda line: line.all or 'INBOX'), uids), found=time.time())
        return bool(uids)


class Conn:
    def __init__(c, s): c.s = s; c.lock = threading.Lock(); c.up = None; c.pid, c.uid, _ = struct.unpack('3i', s.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)); c.who = caller(c.pid, c.uid); s.setsockopt(socket.SOL_SOCKET, socket.SO_SNDTIMEO, struct.pack('ll', 20, 0))        # who does not listen is let go
    def send(c, o):
        try:
            with c.lock: c.s.sendall(json.dumps(o).encode() + b'\n')
        except OSError: c.cut()
    def cut(c):
        try: c.s.shutdown(socket.SHUT_RDWR)
        except OSError: pass


class Post:
    def __init__(s, home):
        s.home, s.letters = home, home + '/letters'; os.makedirs(s.letters, 0o700, exist_ok=True); path = home + '/mail.db'
        if os.path.exists(home + '/damaged'):
            for x in '', '-journal':
                with contextlib.suppress(FileNotFoundError): os.replace(path + x, path + '.old' + x)
            os.unlink(home + '/damaged')
        s.db = Store(path)
        if os.path.exists(path + '.old') and not s.db.one('SELECT n FROM accounts'): s.db.rescue(path + '.old'); s.db.one('SELECT n FROM accounts') and s.forget_old()
        for x in set(os.listdir(s.letters)) - {l['id'] for l in s.db.all('SELECT id FROM letters')}: shutil.rmtree(f'{s.letters}/{x}', True)        # the power went in between
        s.ears, s.clients, s.busy, s.sending, s.sealing = {}, set(), set(), threading.Lock(), threading.Lock(); s.bell, s.ring = os.pipe2(os.O_CLOEXEC | os.O_NONBLOCK); s.accounts = {}
        s.friends = {r['address'] for r in s.db.all('SELECT address FROM people')}; s.taught = {r['who']: r['pile'] for r in s.db.all('SELECT * FROM taught')}
        for r in s.db.all('SELECT * FROM accounts'): s.accounts[r['n']] = Account(s, r)
        for a in list(s.accounts.values()): apart(a.run)
        for l in s.db.all("SELECT id FROM letters WHERE state='going'"): apart(s.look, l['id'])        # the power went while it was sent

    def forget_old(s):
        for x in '', '-journal':
            with contextlib.suppress(FileNotFoundError): os.unlink(f'{s.home}/mail.db.old{x}')

    # ---- who speaks with it

    def serve(s, server):
        server.setblocking(False)
        while True:
            r, _, _ = select.select([server, s.bell], [], [], None if s.accounts or s.clients or s.busy else QUIET)
            if not r: return
            if s.bell in r: os.read(s.bell, 999)
            if server in r:
                try: c, _ = server.accept()
                except OSError: continue
                c.setblocking(True); s.clients.add(c); apart(s.client, c)
    def client(s, sock):
        c = None
        try:
            c = Conn(sock)
            if not c.who or len(s.clients) > 32: c.send({'error': 'Not for you'}); return
            f = sock.makefile('rb')
            while line := f.readline(MOST + 1):
                if len(line) > MOST: c.send({'error': 'Too long'}); return
                if not s.asked(c, line): return
        except OSError: pass
        finally:
            if c: s.ears.pop(c, None); s.let_go(c)
            sock.close(); s.clients.discard(sock); os.write(s.ring, b'.')
    def asked(s, c, line):
        """Answers one line. Whether another one may come."""
        do = ''; time.tzset()        # the time zone may have changed since the start
        try:
            do, m = understood(line, c.who)
            if do == 'listen': return s.listen(c)
            f = getattr(s, 'do_' + do.replace('-', '_')); m = {k + '_' * (k in ('for', 'all', 'id')): v for k, v in m.items()}
            r = f(c, **m) if do == 'attach' else f(**m)
            for o in r if hasattr(r, '__next__') else [r]: c.send({'ok': True} if o is None else o)
        except Exception as e:
            odd = isinstance(e, binascii.Error); c.send({'error': 'Not understood' if odd else why(e)}); odd or isinstance(e, Trouble) or fault(e)
            return not c.up and do != 'attach'        # after a piece that is missing the next one must not find its file
        return True
    def listen(s, c):
        c.s.setsockopt(socket.SOL_SOCKET, socket.SO_SNDTIMEO, struct.pack('ll', 2, 0)); s.ears[c] = c.who        # the others wait behind one that does not listen
        if s.accounts: c.send({'state': s.state()}); return True
        c.send({'none': True}); return False
    def tell(s, only='', **o):
        for c, who in list(s.ears.items()):
            if who == only or not only: c.send(o)
    def state(s): return next((a.state for a in list(s.accounts.values()) if a.state), '') if s.accounts else 'The mail on this computer was damaged. Connect your account again. Letters that had not gone out may be lost' * os.path.exists(s.home + '/mail.db.old')
    def said(s): s.tell(state=s.state())
    def do_now(s): [a.now() for a in list(s.accounts.values())]

    # ---- keeping mails

    def wrote(s, l):
        """To whom the person has written: never a stranger, and offered for a new letter."""
        with s.db.change() as db: db.executemany('INSERT INTO people VALUES(?,?,?) ON CONFLICT(address) DO UPDATE SET at=excluded.at, name=CASE excluded.name WHEN \'\' THEN name ELSE excluded.name END', [(flat(a).lower(), flat(n)[:80], time.time()) for n, a in l])
        new = {flat(a).lower() for _, a in l} - s.friends; s.friends |= new
        if new: s.again('who IN (' + ','.join('?' * len(some := list(new)[:900])) + ')', *some)
    def again(s, where, *a):
        """Finds the piles anew: somebody became a friend, or the person said where a sender belongs."""
        with s.db.change() as db: db.executemany('UPDATE mails SET pile=? WHERE n=?', [(box.kind(m, s.taught, s.friends), m['n']) for m in s.mails(where, *a)])
    def keep(s, a, l, found=None):
        """Puts mails into the database. Which of them were in it before, under another number."""
        known = {r['msgid'] for r in s.db.all('SELECT msgid FROM mails WHERE account=?', a.n)}; s.wrote([p for m in l if m['mine'] for p in m['to'] + m['cc']])
        with s.db.change() as db:
            if a.gone: raise Trouble('This account is not connected any more')
            for m in l:
                m['doubt'] |= m['who'] in {*s.friends, a.who} and not m['mine'] and not m['vouched']; m['msgid'] = str(m['msgid'] or f'{m["folder"]}{m["uid"]}'); s.judge(m); s.db.forget(r['n'] for r in s.db.all("SELECT n FROM mails WHERE account=? AND (folder=? AND uid=? OR folder='bin' AND msgid=?)", a.n, m['folder'], m['uid'], m['msgid']))
                n = db.execute(f'INSERT INTO mails(account, folder, uid, thread, at, msgid, seen, answered, inbox, mine, whole, secret, doubt, pile, who, name, subject, line, code, links, ics, rest, found) VALUES({",".join("?" * 23)})', (a.n, *(m[k] for k in ('folder', 'uid', 'thread', 'at', 'msgid', 'seen', 'answered', 'inbox', 'mine', 'whole', 'secret', 'doubt')), box.kind(m, s.taught, s.friends), *(m[k] for k in ('who', 'name', 'subject', 'line', 'code')), json.dumps(m['links']), m['ics'], json.dumps({k: m[k] for k in REST_OF}), found)).lastrowid
                db.execute('INSERT INTO words(rowid, who, subject, body) VALUES(?,?,?,?)', (n, f'{s.veiled(m)} {m["who"]}', f'{m["subject"]} {m["name"]}', m['full']))
            if name := next((m['name'] for m in l if m['mine'] and m['who'] == a.who and m['name'] != a.who), ''): db.execute("UPDATE accounts SET name=? WHERE n=? AND name=''", (name, a.n))        # as the person calls themselves in their other letters
        return known
    def judge(s, m): m['secret'] = m.get('cut', False) or box.secret(m, m['full'], m['links']); m['code'] = box.code(f'{m["subject"]}\n{m["full"]}'); m['line'] = begins(m['text'])
    def keep_text(s, l):
        with s.db.change() as db:
            for m in l: s.judge(m); db.execute('UPDATE mails SET whole=?, secret=?, code=?, line=?, links=?, rest=? WHERE n=?', (m['whole'], m['secret'], m['code'], m['line'], json.dumps(m['links']), json.dumps({k: m[k] for k in REST_OF}), m['n'])); db.execute('UPDATE words SET body=? WHERE rowid=?', (m['full'], m['n']))
    def mails(s, where, *a):
        out = s.db.all(f'SELECT * FROM mails WHERE {where} ORDER BY at', *a)
        for m in out: m |= json.loads(m.pop('rest')); m['links'] = [tuple(x) for x in json.loads(m['links'])]
        return out
    def talk_of(s, id): n, _, t = id.partition('/'); a = s.accounts.get(int(n)) if n != 'new' else None; return a, t
    def one(s, id, n):
        a, t = s.talk_of(id); m = s.mails('n=? AND account=? AND thread=?', n, a.n if a else 0, t)
        if not m: raise Trouble(GONE)
        return a, m[0]

    # ---- what the sheet asks

    def veiled(s, m): return m['who'] if re.search(r'\d{3}', m['name']) or box.holds(m['name']) else m['name']        # a name can be a code too
    def row(s, l, hers, found=()):
        """A conversation as one row: its newest mail that is not the person's own, with the words of the one that was looked for. It waits for an answer when anything asks that came after the person's last word."""
        m = next((m for m in reversed(l) if not m['mine']), l[-1]); f = next((x for x in reversed(l) if x['n'] in found and not x['secret']), m); pile = m['pile']; new = [x for x in l if not x['mine'] and not x['seen']]; last = max((x['at'] for x in l if x['mine']), default=0)
        if pile in ('answer', 'people'): pile = 'answer' if any(x['pile'] == 'answer' and not x['mine'] and not x['answered'] and x['at'] > last for x in l) else 'people'
        r = dict(id=f'{m["account"]}/{m["thread"]}', mine=bool(m['mine']), who=m['name'], address=m['who'], subject=f['subject'], line='You: ' * (f['mine'] > m['mine']) + f['line'], when=m['at'], pile=pile, new=bool(new), count=len(l), code=bool(m['code'] and m['secret']), secret=bool(m['secret']), doubt=bool(m['doubt']), known=m['who'] in s.friends and not m['doubt'], account=m['account'])
        return r | dict(who=s.veiled(m), subject='', line=HELD, code=False, secret=True) if hers and (m['secret'] or not m['whole'] or not f['whole']) else r
    def talks(s, where, *a):
        """Whole conversations of which at least one mail fits, the newest first."""
        out = collections.defaultdict(list)
        for m in s.db.all(f'SELECT {SHORT} FROM mails WHERE (account, thread) IN (SELECT account, thread FROM mails WHERE {where}) ORDER BY at', *a): out[m['account'], m['thread']].append(m)
        return sorted(out.values(), key=lambda l: -max(m['at'] for m in l))
    def judged(s, l):
        """Fetches the newest of the mails that are not whole, as nobody knows yet whether they hold a secret. The others are held back."""
        ns = [m['n'] for m in sorted(l, key=lambda m: -m['at']) if not m['whole']][:HERS]
        if not ns: return False
        for a in list(s.accounts.values()):
            try: a.fill(s.mails(f'account=? AND n IN ({",".join("?" * len(ns))})', a.n, *ns))
            except Trouble: pass
        return True
    def do_list(s, pile='', for_='astrid'):
        l = s.talks('inbox=1'); hers = for_ == 'astrid'; shown = lambda l: next((m for m in reversed(l) if not m['mine']), l[-1])
        if hers and s.judged([shown(x) for x in l]): l = s.talks('inbox=1')
        rows = [s.row(x, hers) for x in l]; piles = {p: [0, 0] for p in box.PILES}
        for r in rows: piles[r['pile']][0] += 1; piles[r['pile']][1] += r['new']
        drafts = [] if hers else [dict(draft=x['id'], id=f'{x["account"]}/{x["thread"]}' if x['thread'] else f'new/{x["id"]}', to=d['to'], subject=d['subject'], line=begins(d['text'][:400]), files=len(d['files']), when=x['at'], by=x['by'], state=x['state'], note=d.get('note', '')) for x in s.db.all("SELECT * FROM letters WHERE state!='sent' ORDER BY at DESC") for d in [json.loads(x['d'])]]
        return dict(waits=list(dict.fromkeys(r['who'] for r in rows if r['pile'] == 'answer')), rows=[r for r in rows if not pile or r['pile'] == pile], piles=piles, state=s.state(), asof=min((a.get('asof') for a in list(s.accounts.values())), default=0), accounts={str(n): a.who for n, a in list(s.accounts.items())}, drafts=drafts)
    def do_find(s, words, all_=False, for_='astrid'):
        hers = for_ == 'astrid'; q = ' '.join(f'"{w}"*' for w in re.findall(r'\w+', words)); ns = []; new = set()
        if not q: return dict(rows=[])
        if all_:
            for a in list(s.accounts.values()):
                uids = a.with_(lambda l: l.find(flat(words))); folder = a.with_(lambda l: l.all or 'INBOX'); have = {r['uid']: r['n'] for r in s.db.all('SELECT uid, n FROM mails WHERE account=? AND folder=?', a.n, folder)}
                if lack := [u for u in uids if u not in have]: s.keep(a, a.heads(folder, lack), found=time.time()); have = {r['uid']: r['n'] for r in s.db.all('SELECT uid, n FROM mails WHERE account=? AND folder=?', a.n, folder)}
                ns += [have[u] for u in uids if u in have]; new |= {have[u] for u in lack if u in have}
        else: ns = [r['n'] for r in s.db.all('SELECT rowid AS n FROM words WHERE words MATCH ? ORDER BY rowid DESC LIMIT ?', q, 5000 if hers else 400)]        # one that is held back below must not be missing from a number of hers
        marks = lambda l: ','.join('?' * len(l))
        if hers:        # a secret mail is found by its sender only. Otherwise one could ask for one digit after the other
            s.judged(s.db.all(f'SELECT {SHORT} FROM mails WHERE n IN ({marks(ns)})', *ns)); by = {r['n'] for r in s.db.all('SELECT rowid AS n FROM words WHERE words MATCH ? LIMIT 5000', f'who : ({q})')}
            ns = [r['n'] for r in s.db.all(f'SELECT n, secret, whole FROM mails WHERE n IN ({marks(ns)})', *ns) if r['whole'] and not r['secret'] or r['n'] in by]; s.db.forget(new - set(ns))        # nor would she see, later and by its sender, that Google had one with these digits
        return dict(rows=[s.row(l, hers, set(ns)) for l in s.talks(f"n IN ({marks(ns)}) AND folder!='bin'", *ns)[:400]])
    def do_people(s, words):
        w = re.sub(r'([\\%_])', r'\\\1', flat(words)); return dict(people=[[r['name'], r['address']] for r in s.db.all(r"SELECT name, address FROM people WHERE address LIKE ? ESCAPE '\' OR name LIKE ? ESCAPE '\' OR name LIKE ? ESCAPE '\' ORDER BY at DESC LIMIT 500", f'{w}%', f'{w}%', f'% {w}%')])

    def date(s, m, hers):
        """What an invitation says. Its code stands in the title or the place, though the mail beside it says nothing of one."""
        d = box.invitation(m['ics']) if m['ics'] else None; held = d and hers and (m['secret'] or not m['whole'] or box.holds(f'{d["title"]} {d["where"]} {d["link"]}')); return d | dict(title=f'A date from {s.veiled(m)}', where='', link='') if held else d
    def mail(s, m, hers):
        """A mail as the sheet gets it."""
        d = dict(n=m['n'], who=m['name'], address=m['who'], when=m['at'], mine=bool(m['mine']), doubt=bool(m['doubt']), known=m['who'] in s.friends and not m['doubt'])
        if hers and (m['secret'] or not m['whole']): return d | dict(who=s.veiled(m), subject='', to=[], cc=[], back='', text=HELD, quoted='', links=[], files=[], date=None, whole=True, secret=True)
        full = (s.db.one('SELECT body FROM words WHERE rowid=?', m['n']) or {'body': ''})['body']; own, quoted = box.parted(full, m['subject']); long = len(own) > TEXT
        return d | dict(subject=m['subject'], to=m['to'], cc=m['cc'], back=s.whom(m), text=own[:TEXT] + '\n\nThis mail is very long. As it was sent shows all of it' * long, quoted='' if hers and len(quoted) > 4000 else quoted[:TEXT], links=[dict(words=w, host=box.host(u), url=u) for w, u in m['links']], files=[{k: f[k] for k in ('k', 'name', 'size', 'kind')} for f in m['files']][:100], date=s.date(m, hers), whole=bool(m['whole']), secret=bool(m['secret']))
    def do_talk(s, id_, for_='astrid', read=True):
        hers = for_ == 'astrid'; a, t = s.talk_of(id_); q = "account=? AND thread=? AND folder!='bin'"
        if not a:
            l = s.letter(t) if id_.startswith('new/') else None
            if not l: raise Trouble('This letter is not there any more' if id_.startswith('new/') else 'This account is not connected any more')
            yield dict(mails=[], draft=s.shown(l, hers), account=l['account'], more=False); return
        l = s.mails(q, a.n, t); got = lambda more: dict(mails=[s.mail(m, hers) for m in l], draft=s.draft_of(a, t, hers), account=a.n, pile=s.row(l, hers)['pile'], more=more)
        lack = not l or not all(m['whole'] for m in l) or a.begins_before(l)
        if l and not (hers and lack): yield got(lack)
        if lack:
            try:
                if a.older(t, l): l = s.mails(q, a.n, t)
                a.fill(l)
            except Trouble:
                if not l: raise
            l = s.mails(q, a.n, t)
            if not l: raise Trouble(GONE)
            yield got(False)
        if read and not hers and any(not m['seen'] and not m['mine'] for m in l):
            try: s.do_put([id_], 'read')
            except Trouble: pass        # without a network it stays new
    def do_put(s, ids, to):
        by = collections.defaultdict(list)
        for id in ids:
            a, t = s.talk_of(id)
            if a: by[a].append(t)
        if not by: raise Trouble(GONE)
        for a, l in by.items():
            for i in range(0, len(l), 500):
                some = l[i:i + 500]; mails = s.db.all(f'SELECT n, folder, uid, msgid, thread, at, seen, inbox, mine FROM mails WHERE account=? AND thread IN ({",".join("?" * len(some))}) ORDER BY at', a.n, *some); binned = [m for m in mails if m['folder'] == 'bin']; mails = [m for m in mails if m['folder'] != 'bin']
                if not mails and not binned: raise Trouble(GONE)
                if to == 'unread': last = {m['thread']: m for m in mails if not m['mine']}; mails = list(last.values())
                elif to == 'read': mails = [m for m in mails if not m['seen']]
                elif to == 'archive': mails = [m for m in mails if m['inbox']]
                elif to == 'inbox': mails = [m for m in mails if not m['mine'] and not m['inbox']]
                if binned and to == 'inbox': a.with_(lambda line: line.mark('', [m['uid'] for m in binned], 'back', [m['msgid'] for m in binned])); apart(s.guarded, a.sync)
                for folder in {m['folder'] for m in mails}:
                    here = [m for m in mails if m['folder'] == folder]; a.with_(lambda line: line.mark(folder, [m['uid'] for m in here], to, [m['msgid'] for m in here]))
                    with s.db.change() as db: db.executemany({'archive': 'UPDATE mails SET inbox=0 WHERE n=?', 'inbox': 'UPDATE mails SET inbox=1 WHERE n=?', 'read': 'UPDATE mails SET seen=1 WHERE n=?', 'unread': 'UPDATE mails SET seen=0 WHERE n=?', 'bin': f"UPDATE mails SET inbox=0, folder='bin', uid=-n, found={time.time()} WHERE n=?"}[to], [(m['n'],) for m in here])        # what lies in the bin stays known here, for the way back
        s.tell('sheets', changed=True)
    def guarded(s, f, *a):
        try: f(*a)
        except (Trouble, OSError, box.imaplib.IMAP4.error): pass
        except Exception as e: fault(e)
    def do_sort(s, id_, pile):
        l = next(iter(s.talks('account=? AND thread=?', *s.where(id_))), None)
        if not l: raise Trouble(GONE)
        who = s.row(l, False)['address']; was = s.taught.get(who, '')
        with s.db.change() as db:
            db.execute('DELETE FROM taught WHERE who=?', (who,)); s.taught.pop(who, None)
            if pile: db.execute('INSERT INTO taught VALUES(?,?)', (who, pile)); s.taught[who] = pile
            s.again('who=?', who)
        s.tell('sheets', changed=True); return dict(was=was)
    def where(s, id): a, t = s.talk_of(id); return a.n if a else 0, t
    def do_code(s, id_):
        r = s.db.one("SELECT code FROM mails WHERE account=? AND thread=? AND code!='' ORDER BY at DESC", *s.where(id_))
        if not r: raise Trouble('There is no code in it')
        return dict(code=r['code'])
    def do_file(s, id_, n, k, for_='astrid'):
        a, m = s.one(id_, n)
        if for_ == 'astrid':
            s.judged([m]); _, m = s.one(id_, n)
            if m['secret'] or not m['whole']: raise Trouble(HELD)
        f = next((f for f in m['files'] if f['k'] == k), None)
        if not f or m['folder'] == 'bin': raise Trouble('This file is not there any more')
        at, rest, more = 0, b'', True
        while more:
            b = a.with_(lambda line: line.piece(m['folder'], m['uid'], k, at, SLICE)); at += len(b); more = len(b) == SLICE; b = rest + (re.sub(rb'[^A-Za-z0-9+/]', b'', b) if f['enc'] == 'base64' else b)
            cut = len(b) if not more or f['enc'] not in ('base64', 'quoted-printable') else len(b) // 4 * 4 if f['enc'] == 'base64' else b.rfind(b'\n') + 1; b, rest = b[:cut], b[cut:]
            yield dict(data=base64.b64encode(box.unwrapped(f['enc'], b)).decode(), more=more)
    def do_sent_as(s, id_, n):
        a, m = s.one(id_, n); get = lambda p, most: a.with_(lambda line: line.piece(m['folder'], m['uid'], p['k'], 0, most))
        if m['folder'] == 'bin': raise Trouble('This mail is in the bin')
        page = box.decoded(m['html'], get(m['html'], 2_000_000)) if m['html'] else '<pre style="white-space:pre-wrap">' + html.escape((s.db.one('SELECT body FROM words WHERE rowid=?', n) or {'body': ''})['body']) + '</pre>'; room = 2_500_000 - len(page)
        for f in m['files']:
            if not (f['cid'] and f['kind'] in ('image/png', 'image/jpeg', 'image/gif', 'image/webp') and f['enc'] == 'base64' and f['size'] * 1.4 < room and 'cid:' + f['cid'] in page): continue
            data = re.sub(rb'[^A-Za-z0-9+/=]', b'', get(f, room)).decode(); room -= len(data); page = page.replace('cid:' + f['cid'], f'data:{f["kind"]};base64,{data}')
        # Its own frame has no rights at all: no scripts, no forms, no way to turn itself into another page. And the page around it, whose rule holds inside too, fetches nothing
        return dict(html='<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'"><title>As it was sent</title><style>body{margin:0}iframe{position:fixed;inset:0;width:100%;height:100%;border:0;background:#fff}</style><iframe sandbox referrerpolicy="no-referrer" srcdoc="' + html.escape(box.sound(page)) + '"></iframe>')
    def do_dates(s, for_='astrid'):
        hers = for_ == 'astrid'; out = {}; l = s.mails("ics!='' AND folder!='bin'")
        if hers and s.judged(l): l = s.mails("ics!='' AND folder!='bin'")
        for m in l:
            e, method = box.event(m['ics']); key = e.get('UID', ('', str(m['n'])))[1]
            if method == 'REPLY': continue
            out[key] = s.date(m, hers) if method != 'CANCEL' and e.get('STATUS', ('', ''))[1].upper() != 'CANCELLED' else None
        return dict(rows=sorted((d for d in out.values() if d and d['ends'] >= time.time()), key=lambda d: d['when'])[:100])

    # ---- letters

    def letter(s, id): return s.db.one('SELECT * FROM letters WHERE id=?', id)
    def mine(s, id):
        """A letter that can still be changed."""
        l = s.letter(id)
        if not l: raise Trouble('This letter is not there any more')
        if l['state'] not in ('draft', 'sealed'): raise Trouble('This letter is on its way' if l['state'] == 'going' else 'This letter was sent')
        return l, json.loads(l['d'])
    def shown(s, l, hers):
        d = json.loads(l['d']); r = {k: d[k] for k in ('to', 'cc', 'bcc', 'subject', 'text', 'answers', 'files')} | dict(draft=l['id'], account=l['account'], by=l['by'], state=l['state'], note=d.get('note', ''))
        if not hers: return r
        head, _, t = r['text'].partition('\n---------- Forwarded message')[2].partition('\n\n')
        if box.holds(f'{r["subject"]}\n{r["text"]}') or head and box.secret(dict(who='', name='', auto=True, bulk=False, subject=head, files=r['files']), t, []): return r | dict(subject='', text=HELD)        # what was held back in a mail is so in the letter that sends it on
        m = r['answers'] and s.db.one('SELECT secret FROM mails WHERE n=?', r['answers'][1]); return r | dict(subject='', to=', '.join(a for _, a in email.utils.getaddresses([r['to']]) if a)) if m and m['secret'] else r        # a name can be a code too
    def draft_of(s, a, t, hers): l = s.db.one("SELECT * FROM letters WHERE account=? AND thread=? AND state!='sent' ORDER BY at DESC", a.n, t); return s.shown(l, hers) if l else None
    def whom(s, m):
        """To whom an answer to a mail goes."""
        return ', '.join(box.full(*p) for p in m['to']) if m['mine'] else m['back'] if m['back'] != m['who'] or m['name'] == m['who'] else box.full(m['name'], m['who'])
    def write(s, id, d, **more):
        """Keeps a changed letter. Whatever was sealed before does not hold any more."""
        with s.db.change() as db:
            l, _ = s.mine(id); db.execute("UPDATE letters SET state='draft', hash='', at=?, d=? WHERE id=?", (time.time(), json.dumps(d), id)); [db.execute(f'UPDATE letters SET {k}=? WHERE id=?', (v, id)) for k, v in more.items()]
        if l['hash']: s.unlink(id, l['hash'])
    def unlink(s, id, name):
        with contextlib.suppress(OSError): os.unlink(f'{s.letters}/{id}/{name}')
    def do_draft(s, draft=None, account=None, answers=None, by=None, **new):
        with s.db.change() as db:
            if answers and not draft and (l := s.db.one("SELECT id FROM letters WHERE account=? AND thread=? AND state!='sent' ORDER BY at DESC", *s.where(answers[0]))): draft, answers = l['id'], None
            if draft and s.letter(draft): l, d = s.mine(draft); more = {}
            else:
                if not s.accounts: raise Trouble('No mail is connected')
                d = dict(to='', cc='', bcc='', subject='', text='', answers=None, files=[]); more = dict(by='person'); draft = draft or secrets.token_hex(6); account = account or next(iter(s.accounts)); thread = ''
            if answers:
                a, m = s.one(*answers); more |= dict(account=a.n, thread=m['thread']); account = a.n; new = {'to': s.whom(m), 'subject': 'Re: ' + re.sub(r'(?i)^(re: *)+', '', m['subject'])} | new; d |= dict(answers=answers, id=m['id'], refs=m['refs'])
            if account:
                if account not in s.accounts: raise Trouble('This account is not connected any more')
                more['account'] = account
            if by: more['by'] = by
            if not s.letter(draft): db.execute("INSERT INTO letters(id, account, thread, state, number, at, by, d) VALUES(?,?,'','draft',?,?,'person','{}')", (draft, account, box.number(s.accounts[account].who), time.time()))
            d.pop('note', None); s.write(draft, d | new, **more)
        os.makedirs(f'{s.letters}/{draft}', 0o700, exist_ok=True); s.tell('sheets', changed=True); return dict(draft=draft)
    def do_attach(s, c, draft, name, data, more):
        """The pieces of a file come over one connection. Only when the last one is there does it belong to the letter, as that is then."""
        _, d = s.mine(draft); b = base64.b64decode(data, validate=True); name = flat(name).replace('/', '-')[:200] or 'Without a name'
        if not c.up or c.up[:2] != [draft, name]: s.let_go(c); k = str(secrets.randbelow(10**9)); c.up = [draft, name, k, open(f'{s.letters}/{draft}/{k}', 'xb'), 0]        # two files can come at the same time
        c.up[3].write(b); c.up[4] += len(b); k, f, n = c.up[2:]
        room(d['files'], n)
        if not more:
            f.flush(); os.fsync(f.fileno()); f.close()
            with s.db.change(): _, d = s.mine(draft); room(d['files'], n); s.write(draft, d | dict(files=[*d['files'], dict(k=k, name=name, size=n, kind=mimetypes.guess_type(name)[0] or 'application/octet-stream')]))
            c.up = None
        return dict(k=k)
    def let_go(s, c):
        if c.up: c.up[3].close(); s.unlink(c.up[0], c.up[2]); c.up = None
    def do_unattach(s, draft, k, back=False):
        """What is taken out lies there until the letter is gone, so that it can come `back`."""
        with s.db.change(): _, d = s.mine(draft); a, b = ('out', 'files') if back else ('files', 'out'); d[b] = d.get(b, []) + [f for f in d.get(a, []) if f['k'] == k]; d[a] = [f for f in d.get(a, []) if f['k'] != k]; room(d['files']); s.write(draft, d)
    def do_drop(s, draft):
        with s.db.change() as db: s.mine(draft); db.execute('DELETE FROM letters WHERE id=?', (draft,))
        shutil.rmtree(f'{s.letters}/{draft}', True); s.tell('sheets', changed=True)
    def do_reply(s, id_, n, yes):
        a, m = s.one(id_, n); to, title, ics = box.answer(m['ics'], a.who, a.get('name'), yes); id = s.do_draft(draft=secrets.token_hex(6), answers=[id_, n], to=to, subject=f'{"Accepted" if yes else "Declined"}: {title}', text='Yes, I come.' if yes else 'No, I do not come.')['draft']; _, d = s.mine(id); s.write(id, d | dict(ics=ics)); return dict(draft=id)

    def do_seal(s, draft):
        with s.sealing:        # Ctrl+Enter twice in one second gives the same letter twice
            l, d = s.mine(draft); a = s.accounts.get(l['account']); to = [p for k in ('to', 'cc', 'bcc') for p in box.people(d[k])]
            if not a: raise Trouble('This account is not connected any more')
            if not to: raise Trouble('To whom?')
            if len(to) > 20: raise Trouble('A letter goes to 20 people at most')
            if not d['text'].strip() and not d['files']: raise Trouble('Nothing is written yet')
            if l['tried'] and a.with_(lambda line: line.went(l['number'])): note = f'It went out at {clock(l["at"])}'; s.sent(draft, note); raise Trouble(note)
            new = f'{s.letters}/{draft}/new'
            try:
                sha = box.seal(d | dict(number=l['number']), a.who, a.get('name'), [(f['name'], f['kind'], f'{s.letters}/{draft}/{f["k"]}') for f in d['files']], new)
                with s.db.change() as db:
                    if db.execute("UPDATE letters SET state='sealed', hash=? WHERE id=? AND d=? AND state IN ('draft', 'sealed')", (sha, draft, l['d'])).rowcount != 1: raise Trouble('The letter changed meanwhile. Ctrl+Enter asks again')
                    os.replace(new, f'{s.letters}/{draft}/{sha}')
            finally: s.unlink(draft, 'new')
            if l['hash'] not in ('', sha): s.unlink(draft, l['hash'])
            return dict(hash=sha, new=[p for _, p in to if p.lower() not in s.friends])
    def do_letter(s, draft):
        """What the person has to see before it goes. Root shows it; every address stands there in full."""
        l, d = s.mine(draft)
        if l['state'] != 'sealed': raise Trouble('The letter changed meanwhile. Ctrl+Enter asks again')
        one = lambda p: f'{flat(re.sub(r"[<>@,;:]", " ", p[0]))[:60]} <{p[1]}>'.strip(); head = [f'{w} {", ".join(map(one, box.people(d[k])))}' for w, k in (('To', 'to'), ('Cc', 'cc'), ('Bcc', 'bcc')) if d[k].strip()]
        words = len(d['text'].split()); f = d['files']; text = flat(d['text']); new = [p for k in ('to', 'cc', 'bcc') for _, p in box.people(d[k]) if p.lower() not in s.friends]
        files = f'{len(f)} file{"s" * (len(f) > 1)}, {size(sum(x["size"] for x in f))}: {listing([x["name"][:60] for x in f[:4]] + [f"{len(f) - 4} more"] * (len(f) > 4))}' if f else 'no files'
        drawn = lambda t: ''.join(c if c.isprintable() or c == '\n' else '\u25a1' for c in t)        # a new emoji, a sign of an icon font: root shows only what it knows
        return dict(title='Send this letter', head=drawn('\n'.join(head)), lines=[drawn(x) for x in (f'{flat(d["subject"])[:150] or "Without a subject"}. {words} word{"s" * (words != 1)}, {files}. From {s.accounts[l["account"]].who}', f'"{text}"' if len(text) <= 100 else f'"{text[:100].rpartition(" ")[0] or text[:100]} …"', *([f'New: you have never written to {listing(new)}'] if new else []))], hash=l['hash'])
    def do_send(s, draft, hash):
        """Only root says this. The state is on the disk before the first byte goes out and after the last, so no letter goes twice, whatever breaks in between."""
        with s.sending:
            path = f'{s.letters}/{draft}/{hash}'
            with s.db.change() as db:
                if db.execute("UPDATE letters SET state='going', at=? WHERE id=? AND state='sealed' AND hash=?", (time.time(), draft, hash)).rowcount != 1: raise Trouble('This letter is not as it was shown, so it was not sent')
            l = s.letter(draft); d = json.loads(l['d']); a = s.accounts.get(l['account']); s.busy.add(draft)
            try:
                with open(path, 'rb') as f:
                    if box.hashlib.file_digest(f, 'sha256').hexdigest() != hash: raise Trouble('This letter is not as it was shown, so it was not sent')
                s.tell(sent=dict(draft=draft, note='Sending')); bad = box.deliver(a.who, a.key, a.smtp, path)
            except Unclear: apart(s.look, draft); raise
            except Trouble as e: s.settled(s.back, draft, str(e)); raise
            except BaseException: apart(s.look, draft); raise        # nobody knows how far it came
            finally: s.busy.discard(draft)
            good = [flat(n) or p for k in ('to', 'cc', 'bcc') for n, p in box.people(d[k]) if p.lower() not in bad]; note = f'Sent to {listing(good)}. The server does not know {listing(bad)}' if bad else f'Sent at {clock(time.time())}'; s.settled(s.sent, draft, note, bad); return dict(note=note)
    def settled(s, f, id, *a):
        """Writes down how a letter ended. If the disk is full, `look` goes on with it: a letter that went must not look like one that did not."""
        try: f(id, *a)
        except Exception as e: fault(e); apart(s.look, id, f, *a)
    def noted(s, id, note, **k):
        with s.db.change() as db: l = s.letter(id); k['d'] = json.dumps(json.loads(l['d']) | dict(note=note)); db.execute(f'UPDATE letters SET {",".join(x + "=?" for x in k)} WHERE id=?', (*k.values(), id))
        s.tell(sent=dict(draft=id, note=note)); s.tell('sheets', changed=True); return l
    def back(s, id, note): l = s.noted(id, note, state='draft', hash='', tried=1); s.unlink(id, l['hash'])        # tried: before the next time it is looked for. A server can say no and keep it all the same
    def sent(s, id, note, bad=()):
        l = s.noted(id, note, state='sent', hash=''); shutil.rmtree(f'{s.letters}/{id}', True); d = json.loads(l['d']); s.wrote([p for k in ('to', 'cc', 'bcc') for p in box.people(d[k]) if p[1].lower() not in bad]); apart(s.guarded, s.after, l, d)
    def after(s, l, d):
        """What was answered says so on the server too, and the letter shows up in its conversation."""
        a = s.accounts.get(l['account'])
        if a and d['answers']: _, m = s.one(*d['answers']); m['folder'] == 'bin' or a.with_(lambda line: line.mark(m['folder'], [m['uid']], 'answered'))
        if a: a.sync()
    def look(s, id, f=None, *a):
        """After a line that broke at the very end: did the letter go out? It is looked for by its number. Only when it still is not there after a while can it be sent again. `f`: it is known, and only has to be written down."""
        s.busy.add('look ' + id); looks = list(LOOKS); wait = looks.pop(0); said = False
        while True:
            try:
                l = s.letter(id); b = s.accounts.get(l['account']) if l else None
                if not b or l['state'] != 'going': break
                if not f and not said: s.noted(id, 'Looking whether it went out'); said = True
                time.sleep(wait)
                if f: f(id, *a); break
                found = b.with_(lambda line: line.went(l['number']))
                if found: s.sent(id, f'It went out at {clock(l["at"])}'); break
                if found is None: s.back(id, 'Nobody can tell from here whether it went out. Look in Gmail before you send it again'); break
                if not looks: s.back(id, 'It did not go out. Ctrl+Enter asks again'); break
                wait = looks.pop(0)
            except Exception as e: isinstance(e, Trouble) or fault(e); time.sleep(wait := min(300, wait * 2))        # not connected, or no room to write: later
        s.busy.discard('look ' + id); os.write(s.ring, b'.')

    # ---- accounts

    def do_join(s, who, key):
        who, key = flat(who).lower(), re.sub(r'\s', '', key)
        if not box.ADDRESS.fullmatch(who): raise Trouble(f"'{who[:40]}' is not a mail address")
        if not re.fullmatch(r'[!-~]{1,100}', key): raise Trouble('An app password has 16 plain letters')
        try: box.Line(who, key, box.IMAP).close()
        except Refused as e: raise Trouble(str(e) if len(key) == 16 else 'Google wants an app password with 16 letters, not the one you sign in with') from None
        except (OSError, box.imaplib.IMAP4.error): raise Trouble('Not connected. Look at the network, then Ctrl+Enter asks again') from None
        with s.db.change() as db:
            db.execute('INSERT INTO accounts(who, key, imap, smtp) VALUES(?,?,?,?) ON CONFLICT(who) DO UPDATE SET key=excluded.key, refused=0', (who, key, box.IMAP, box.SMTP)); r = s.db.one('SELECT * FROM accounts WHERE who=?', who)
        if a := s.accounts.get(r['n']): a.key, a.refused = key, False; a.hang_up(); a.now()
        else: s.accounts[r['n']] = a = Account(s, r); apart(a.run)
        s.forget_old()
        return dict(account=r['n'])
    def do_leave(s, account):
        a = s.accounts.get(account)
        if not a: raise Trouble('This account is not connected any more')
        if s.db.one("SELECT id FROM letters WHERE account=? AND state='going'", account): raise Trouble('A letter is on its way. Try again in a minute')
        a.end(); s.accounts.pop(account)
        with s.db.change() as db:
            s.db.forget(r['n'] for r in s.db.all('SELECT n FROM mails WHERE account=?', account)); letters = [r['id'] for r in s.db.all('SELECT id FROM letters WHERE account=?', account)]
            for t, c in ('accounts', 'n'), ('folders', 'account'), ('letters', 'account'): db.execute(f'DELETE FROM {t} WHERE {c}=?', (account,))
            if not s.accounts: db.execute('DELETE FROM people'); s.friends = set()
        for id in letters: shutil.rmtree(f'{s.letters}/{id}', True)
        s.tell('sheets', changed=True); s.said()
        if not s.accounts: s.tell(none=True); [c.cut() for c in list(s.ears)]


def main():
    if os.environ.get('LISTEN_FDS') != '1' or os.environ.get('LISTEN_PID') != str(os.getpid()): sys.exit('astrid-mail.socket starts this')
    os.umask(0o077); sys.excepthook = lambda k, e, t: fault(e); threading.excepthook = lambda x: fault(x.exc_value); sys.unraisablehook = lambda x: fault(x.exc_value)        # Python's own would print the words of an error, and those can come from a mail
    Post(HOME).serve(socket.socket(fileno=3))

if __name__ == '__main__': main()
