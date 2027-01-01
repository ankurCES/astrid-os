"""Search: where words stand in notes, mails, projects, files and the world, as a sheet (find:WORDS) and as the last rows of the Line.

Nothing is kept ready for it and nothing runs in between. fd looks through the names, rg through the texts, one for each folder of the home folder, so that one that hangs holds up only itself.
What is found later goes below what stands there already, so nothing moves under the eyes. All words have to stand in the same line, in any order; in a note its title counts for each of its lines. Accents do not count, neither typed nor written.
Not looked at are hidden files (keyrings, browsers and most keys are among them), keys, what git ignores (its names are), what builds make, and folders that lie on another computer.
What could not be looked at is said. For Astrid the mail service is asked anew in her name, so that no code comes along, and lines that look like a password are held back."""
import collections, contextlib, functools, importlib.util, itertools, json, os, re, selectors, shutil, socket, subprocess, threading, time, unicodedata
import clerk
from clerk import AWAY, HIS, KEPT, KEY, No, again, flat, fold, peek, run, when

HOME, MAIL, WORLD_, MOUNTS = os.path.realpath(os.path.expanduser('~')), '/run/astrid/mail.sock', os.environ.get('ASTRID_WORLD_SOCK') or '/run/astrid/world.sock', '/proc/self/mountinfo'
MOST, EACH, BEST, AT_ONCE = 2000, 5, 10, 12        # rows of one sheet, rows of one file, rows of one sort before the others have their turn, searches beside each other
ALL, LINES, LARGE = 20000, 100, 1 << 20        # after so many hits a search ends; lines of one file, as rg keeps them in memory until it is through with it; bytes of a file that a sheet opens
SHEET, LINE = (.12, 18), (.12, 1.6)        # seconds until the first rows, and until the end. The clerk waits 20 for a sheet and the Line 2
NOTES, MAILS, CODE, FILES, WORLD = range(5); HEADS = 'Notes', 'Mail', 'Code', 'Files', 'World'
SKIP = 'node_modules', '__pycache__', 'site-packages', 'venv', '**/target/debug', '**/target/release'
RECORD, WARNING = re.compile(rb'([^\0]+)\0(\d+):([^\n]*)\n'), re.compile(rb'.*?: (WARNING: stopped searching binary|binary file matches)[^\n]*\n', re.S)
Hit = collections.namedtuple('Hit', 'kind score path line text at more size', defaults=(None, 0))        # line 0: its name fits. more: the row of a mail, or the name of the project
TAKES = 'find:', 'less:'        # less:PATH:LINE is a place in a file that is too large for a sheet
front, older, mail, no_mail, hung = '', {}, False, 0, []        # the project in front, as the Line said it last; what Google found, by the words; whether an account is connected; until when nobody asks, as there is none; programs that did not even end when they were killed: (folder, when, program)


# ---- words

ACCENTS = collections.defaultdict(str)        # the other way round, for fd and rg
for c in map(chr, itertools.chain(range(0xc0, 0x250), range(0x370, 0x530), range(0x1e00, 0x2000))):
    if len(fold(c)) == 1 and fold(c) != c: ACCENTS[fold(c)] += c
def spelled(w):
    """A word as a pattern that finds all its spellings. Its first 30 letters, as score() looks at the rest and a command has an end."""
    def one(c): two = unicodedata.normalize('NFD', c); return ('[' + re.escape(c) + ACCENTS[c] + ']' if c in ACCENTS else re.escape(c) if two == c else f'({c}|{two})') + '[\u0300-\u036f\u00ad\u200b-\u200f\ufe0f]*'
    return re.sub('ss|.', lambda m: one(m[0]) if len(m[0]) < 2 else f'({one("s") * 2}|ß)', w[:30], flags=re.S)
def pattern(words): return '|'.join('.*'.join(p) for p in itertools.permutations(map(spelled, sorted(set(words), key=len)[-3:])))
def split(typed):
    """The words. Quotation marks around them say nothing here."""
    return fold(re.sub(r'(?<!\S)["“”„]+|["“”„]+(?!\S)', ' ', typed)).split() or fold(typed).split() or [typed]
def score(text, words):
    """0: the words as they were typed, 1: inside of another word, 2: apart, 3: apart and inside of others, 9: not all of them."""
    t = fold(text); at = t.find(' '.join(words))
    if at >= 0: return int(at > 0 and t[at - 1].isalnum())
    if any(w not in t for w in words): return 9
    return 2 if all(re.search(r'(?<![^\W_])' + re.escape(w), t) for w in words) else 3


# ---- what is looked through

def tilde(path): return '~' + path[len(HOME):] if under(path, HOME) else path
def under(path, folder): return (path + '/').startswith(folder.rstrip('/') + '/')
def far():
    """What lies on another computer, by the kernel's list of mounts: only to look at such a folder can take for ever."""
    l = [(a.split()[4], b.split()[0]) for a, b in (l.split(' - ', 1) for l in peek(MOUNTS).splitlines())]
    return [re.sub(r'\\([0-7]{3})', lambda m: chr(int(m[1], 8)), at) for at, kind in l if AWAY.match(kind)]
def real(path, away):
    """Where a path leads. os.path.realpath does the same, and would wait for the other computer."""
    at, left = '/', path.split('/')[::-1]
    for _ in range(300):
        if not left: break
        to = os.path.normpath(os.path.join(at, left.pop()))
        if any(under(to, a) for a in away): return os.path.join(to, *left[::-1])
        if os.path.islink(to): x = os.readlink(to); left += x.split('/')[::-1]; at = '/' if x[0] == '/' else at
        else: at = to
    return at
def folders(first, notes, away):
    """The near ones first. A link in the home folder that leads out of it is a folder like the others, as whoever has their documents on a second disk made it."""
    l = [notes, first, HOME + '/Documents', HOME + '/Flares']; home = [first] * bool(first) + [notes] * (os.path.islink(HOME + '/Notes') and '/.' not in notes)
    with os.scandir(HOME) as d:
        for e in d:
            if e.name[0] == '.' or e.name in SKIP: continue
            if e.is_symlink():
                to = real(e.path, away)
                if not under(to, HOME) and not under(HOME, to) and '/.' not in to: home.append(to)
            elif e.is_dir(follow_symlinks=False): home.append(e.path)
    here = set(home); there = {p for p in here if any(under(p, a) for a in away)}; return [p for p in dict.fromkeys(l + sorted(home)) if p in here - there], [a for a in away if under(a, HOME)] + sorted(p for p in there if not under(p, HOME))

class Lack:
    """How much was found, by its path, and what could not be looked at."""
    def __init__(k): k.of, k.cut, k.closed, k.broken, k.late, k.far, k.dead = collections.Counter(), set(), set(), set(), [], [], []; k.names = k.mail = k.world = k.held = k.more = False
    n = property(lambda k: k.of.total())
    def __str__(k):
        some = lambda l, one, many: l and f'{", ".join(l[:2])}{f" and {len(l) - 2} more" if len(l) > 2 else ""} {one if len(l) == 1 else many}'
        return ', '.join(filter(None, (k.closed and ('one folder is closed' if len(k.closed) == 1 else f'{len(k.closed):,} folders are closed'), k.broken and ('one file cannot be read' if len(k.broken) == 1 else f'{len(k.broken):,} files cannot be read'), some(k.late, 'was too large', 'were too large'), some(k.far, 'is on another computer', 'are on another computer'), some(k.dead, 'does not answer', 'do not answer'),
            k.names and 'there are too many names', k.mail and 'your mail does not answer', k.world and 'the world does not answer', k.held and 'what looks like a password or a key')))

def looked(typed, first, hers, wait, lack):
    """The hits in parts, as they come, and an empty part now and then: whoever asks can say there that it is enough. Whatever still runs then is ended, and not waited for."""
    lacks = next((n for n, p in (('fd', 'fd'), ('ripgrep', 'rg')) if not shutil.which(p)), None)
    if lacks: raise No(f'Search needs {lacks}. Type "install {lacks}"')
    end, sel, ran, away, words, seen, count, lines = time.monotonic() + wait, selectors.DefaultSelector(), [], far(), split(typed), set(), collections.Counter(), collections.Counter()
    hung[:] = [x for x in hung if x[2].poll() is None]; dead = [at for at, when, _ in hung if time.monotonic() > when + 2]; notes = real(HOME + '/Notes', away)
    tops, l = folders(first, notes, away + dead); lack.far, lack.dead = [tilde(p) for p in l if p not in dead], [tilde(p) for p in dict.fromkeys(dead)]
    names = [n for a in away + dead if under(a, HOME) for n in ('-E', re.sub(r'([][*?{}!\\])', r'\\\1', a[len(HOME):]))]; texts = [n.replace('-E', '-g') if n == '-E' else '!' + HOME + n for n in names]
    def start(kind, at, *cmd):
        p = subprocess.Popen(['nice', *cmd], stdin=-3, stdout=-1, stderr=-1, cwd='/', env=os.environ | {'LC_ALL': 'C.UTF-8'}); ran.append((at, p))
        for f, k in (p.stdout, kind), (p.stderr, 'faults'): os.set_blocking(f.fileno(), False); sel.register(f, 1, [k, at, b'', f])
    def most(at): return LINES * 10 if at == notes else LINES
    def text(at, *more): start('texts', at, 'rg', '--no-config', '--no-ignore-parent', '--no-ignore-global', '-in0M', '20000', '-m', str(most(at)), '--no-heading', '--color=never', *more, *(x for n in SKIP for x in ('-g', '!' + n)), *texts, '-e', '|'.join(map(spelled, words)) if at == notes else pattern(words), '--', at)
    @functools.cache
    def project(d):
        """The folder of the project that this one belongs to, or ''."""
        return '' if d in (HOME, '/') else d if os.path.dirname(d) == HOME + '/Flares' or os.path.lexists(d + '/.git') else project(os.path.dirname(d))
    @functools.cache
    def about(path): return fold(f'{os.path.basename(path)} {titled(path)}')
    def hit(path, line, t):
        path = os.fsdecode(path); name = os.path.basename(path); note = under(path, notes) and name.endswith('.md'); n = score(t if line else path if '/' in typed else name, words)
        if n == 9 and t == '[Omitted long matching line]' and len(words) < (2 if note else 4): t, n = 'In a very long line', 3
        if n == 9 and note and (rest := [w for w in words if w not in about(path)]) and (some := score(t, rest)) < 9: n = 2 + some % 2        # who remembers what a note is about, and a word in it
        line *= not (note and line == 1); id = f'{path}:{line}' if line else path        # its first line is what a note is called
        if n == 9 or id in seen: return
        seen.add(id)
        if KEPT.fullmatch(name) and (line or hers) or hers and secret(name, t): lack.held |= hers; return
        many = count[path, n] > EACH or count[line > 0, n] >= MOST        # nobody sees more of one file, or of one sort
        try: s = many or os.lstat(path)        # what a link leads to can be on a computer that does not answer
        except OSError: return
        lack.of[path] += 1; count[line > 0] += 1
        if many: return
        count[path, n] += 1; count[line > 0, n] += 1
        of = project(os.path.dirname(path)); return Hit(NOTES if note else CODE if of else FILES, n, path, line, t or name, s.st_mtime, flat(os.path.basename(of)), s.st_size)
    def read(job, b):
        """What stands in the whole lines that came so far."""
        kind, at, rest, _ = job; b = rest + b
        if kind == 'faults':
            *l, job[2] = b.split(b'\n')
            for x in l:
                if m := re.match(rb'rg: (.+): (Permission denied|Input/output error) \(', x, re.S): (lack.closed if m[2][:1] == b'P' and os.path.isdir(m[1]) else lack.broken).add(m[1])        # some are told twice
            return
        if kind == 'names': *l, job[2] = b.split(b'\0'); lines[at] += len(l); lack.more |= lines[at] >= ALL; return [hit(p.rstrip(b'/'), 0, '') for p in l]
        if kind == 'world': *l, job[2] = b.split(b'\n'); return [h for x in l for h in places(json.loads(x))]
        if kind == 'mail': *l, job[2] = b.split(b'\n'); return [h for x in l for h in mails(json.loads(x))]
        l, last = [], 0
        for m in RECORD.finditer(b):
            last, path = m.end(), WARNING.sub(b'', m[1]) if b'\n' in m[1] else m[1]; lines[at, path] += 1
            if lines[at, path] == most(at): lack.more = True; lack.cut.add(os.fsdecode(path))
            l.append(hit(path, int(m[2]), m[3].decode(errors='replace')))
        job[2] = b[last:]; return l
    def mails(m):
        global mail, no_mail
        if 'accounts' in m: mail = lack.mail = bool(m['accounts']); no_mail = 0 if mail else time.monotonic() + 30; return []
        if 'rows' in m: lack.mail = False        # else it says why not, and that is no reason to say that nothing is there
        for r in m.get('rows', ()): lack.of[r['id']] += 1
        return [Hit(MAILS, 0, r['id'], 0, '', r['when'], r) for r in m.get('rows', ())]
    def places(m):
        """From the world: devices, places, days, photos. For Astrid the store leaves out positions and streets itself."""
        lack.world = 'rows' not in m
        for r in m.get('rows', ()): lack.of['world:' + r['id']] += 1
        return [Hit(WORLD, 0, 'world:' + r['id'], 0, '', -i, r) for i, r in enumerate(m.get('rows', ()))]        # in its own order
    try:
        s = socket.socket(socket.AF_UNIX); s.settimeout(.3)
        try: s.connect(WORLD_); s.sendall(json.dumps({'do': 'find', 'words': typed[:200]} | ({'for': 'model'} if hers else {})).encode() + b'\n'); s.shutdown(1); s.setblocking(False); sel.register(s, 1, ['world', 'the world', b'', s]); lack.world = True
        except OSError as e: s.close(); lack.world = not isinstance(e, (FileNotFoundError, PermissionError, ConnectionRefusedError))
        if time.monotonic() > no_mail:
            s = socket.socket(socket.AF_UNIX); s.settimeout(.3)
            try: s.connect(MAIL); s.sendall(b''.join(json.dumps(m).encode() + b'\n' for m in ([] if hers else [{'do': 'list', 'pile': 'codes', 'for': 'person'}]) + [{'do': 'find', 'words': typed[:200], 'for': 'astrid' if hers else 'person'}])); s.shutdown(1); s.setblocking(False); sel.register(s, 1, ['mail', 'your mail', b'', s]); lack.mail = True
            except OSError as e: s.close(); lack.mail = mail or not isinstance(e, (FileNotFoundError, PermissionError))        # a computer without mail
        start('names', '', 'fd', '-0Ii', '--color=never', '--max-results', str(ALL), *names, *(x for n in SKIP for x in ('-E', n)), '--', pattern([w.rstrip('/').rpartition('/')[2] or w for w in words]), HOME, *(t for t in tops if not under(t, HOME)))
        text(HOME, '--max-depth', '1')
        while sel.get_map() or tops:
            while tops and sum(k.data[0] == 'texts' for k in sel.get_map().values()) < AT_ONCE: text(tops.pop(0))
            found = []
            for k, _ in sel.select(max(0, min(.03, end - time.monotonic()))):
                b = os.read(k.fd, 1 << 18); found += filter(None, read(k.data, b) or ())
                if not b: sel.unregister(k.fileobj); k.data[3].close()
            yield found
            if count[True] > ALL: lack.more = True; return
            if time.monotonic() > end: left = [k.data for k in sel.get_map().values()]; lack.names = any(k == 'names' for k, *_ in left); lack.late = [tilde(p) for p in [at for k, at, *_ in left if k == 'texts'] + tops]; return
    finally:
        for k in list(sel.get_map().values()): k.data[3].close()
        sel.close()
        for at, p in ran:
            if p.poll() is None: p.kill(); at in ('', HOME) or hung.append((at, time.monotonic(), p))
def secret(name, t): return HIS.fullmatch(name) or KEY.search(t or name)


# ---- the sheet

def snippet(t, words):
    """The part of a line in which the words stand."""
    t = unicodedata.normalize('NFC', flat(re.sub(r'^\s*([-*+>]\s+(\[.\]\s+)?|#+\s+|\d+\.\s+)+', '', t))); l = fold(t); at = l.find(' '.join(words)); at = at if at >= 0 else min((i for w in words if (i := l.find(w)) >= 0), default=0)
    if at > 40: cut = t.find(' ', at - 30); t = '… ' + t[cut + 1 if 0 <= cut < at else at:]
    return t[:300]
def titled(path):
    """A note is called what its first line says."""
    try:
        with open(path, encoding='utf-8', errors='replace', opener=lambda p, how: os.open(p, how | os.O_NONBLOCK | os.O_NOFOLLOW)) as f: t = flat(re.sub(r'^\s*#+\s+', '', f.readline(300)))
    except OSError: t = ''
    return t or re.sub(r'^\d{4}-\d\d-\d\d-|\.md$', '', flat(os.path.basename(path)))
def held(r): return 'A code or a sign-in link' if r['secret'] else ''        # the digits stand in the mail alone, as others can look on
def row(h, words, hers):
    if h.kind == MAILS: r = h.more; says = held(r) or snippet(next((r[k] for k in ('line', 'subject') if score(r[k], words) < 9), r['line'] or r['subject']), words); at = to = 'mail:' + r['id']; l = {'text': flat(r['who']), 'note': says, 'end': when(h.at)}
    elif h.kind == WORLD: at = to = h.path; l = {k: flat(h.more.get(k, ''))[:200] for k in ('text', 'note', 'end')}
    else:
        at = f'{h.path}:{h.line}' if h.line else h.path; to = 'less:' * bool(h.line and h.size > LARGE) + at; d, name = os.path.split(h.path); name = flat(name); folder = 'Home' if d == HOME else flat(os.path.basename(d)); n = f'{name}, line {h.line}' if h.line else name; note = snippet(h.text, words) if h.line else ''
        if h.kind == NOTES: l = {'text': titled(h.path), 'note': note, 'end': when(h.at, True)}
        elif h.line: l = {'text': n, 'note': note, 'end': folder if h.kind == FILES else h.more}
        else: l = {'text': n, 'end': h.more} if h.kind == CODE else {'text': n, 'note': folder, 'end': when(h.at)} if len(n) < 21 else {'text': n, 'end': f'{folder}\t{when(h.at)}'}        # a name that was looked for shall be read to its end
    if hers: l = {'text': tilde(at), 'note': ' '.join(filter(None, (l['text'] + ':' if h.kind in (NOTES, MAILS, WORLD) else '', l.get('note', '')))), 'end': l['end']}        # she needs the address, to read on there
    return {'id': at, 'to': to, **l}
class Page:
    """The rows in the order in which they came: what stands there stays where it is. Each time the best of every sort, and the rest when all is looked through, so that a thousand pictures do not stand before the one line that was meant."""
    def __init__(p, words, lack, hers=False): p.words, p.lack, p.hers, p.rows, p.heads, p.of, p.rest, p.n, p.later = words, lack, hers, [], [], collections.Counter(), {}, 0, []
    def add(p, hits, last=False):
        l, p.later, sorts = sorted(p.later + hits, key=lambda h: (h.score % 2, h.kind, h.score, not (front and under(h.path, front)), h.line > 0, -h.at, h.path, h.line)), [], collections.Counter()
        for h in l:
            if sorts[h.kind, h.line > 0, h.score % 2] >= BEST and not last: p.later.append(h); continue
            each = 2 if h.kind == NOTES else EACH; p.of[h.path] += 1; left = p.of[h.path] - each
            if left > 1 or len(p.rows) >= MOST: continue
            sorts[h.kind, h.line > 0, h.score % 2] += 1; r = row(h, p.words, p.hers)
            if p.heads[-1:] != [h.kind]: p.rows.append({'id': f'head {len(p.heads)}', 'kind': 'head', 'text': 'More ' + HEADS[h.kind].lower() if h.kind in p.heads else HEADS[h.kind]}); p.heads.append(h.kind)
            if left < 1: p.n += 1
            else: p.rest[h.path] = r, each; r.update(id=r['id'] + '//more', text=r['text'].rsplit(', line ', 1)[0], tone='faint')        # no path has two of them
            p.rows.append(r)
        for path, (r, each) in p.rest.items(): r['note'] = 'and many more in it' if path in p.lack.cut else f'and {p.lack.of[path] - each:,} more in it'


def asked(at, words=None):
    """What is looked for: what the address says, and what is typed into the sheet as long as it is open."""
    s = clerk.clerk and clerk.clerk.sheets.get(at); t = ' '.join(re.sub(r'[\0-\x1f\x7f]', ' ', f'{at[5:]} {words if words is not None else s.words if s else ""}').split())[:200]; return t if flat(t) else ''
def search(at, typed, more, hers=False):
    """Everything that has these words."""
    lack = Lack(); words = split(typed); page = Page(words, lack, hers); new, next_ = [], time.monotonic() + SHEET[0]; name = f"'{flat(typed)}'"
    def sheet(says, fact=''): return {'road': [['Everything', 'find:'], [flat(at[5:]), at]][:1 + bool(at[5:])], 'fact': fact, 'says': says, 'rows': page.rows[:MOST], 'more': lack.more or lack.n > page.n, 'foot': ['Enter opens at the place', 'letters narrow it', 'Shift+Enter beside'] if lack.n else ['Enter asks Google'] if page.rows and typed not in older else []}
    with contextlib.closing(looked(typed, front, hers, SHEET[1], lack)) as l:
        for hits in l:
            new += hits
            if time.monotonic() > next_: next_ = time.monotonic() + (1 if new else SHEET[0]); page.add(new); new = []; more(sheet('Looking'))        # also when nothing is new: it is here that one hears that nobody waits any more
    page.add(new); page.add([], True); u = 10 ** (len(str(lack.n)) - 1); places = f'more than {lack.n // u * u:,} places' if lack.more else 'one place' if lack.n == 1 else f'{lack.n:,} places'; said = str(lack)
    if not hers and mail: page.rows = page.rows[:MOST - 1] + google(typed, words, {r['id'] for r in page.rows})
    s = sheet(f"{name} stands in {places}" if not said and lack.n else f'Nothing has {name} in it' + (f'. Not looked at: {said}' if said else '') if not lack.n else f'Not everything was looked at: {said}', places if said and lack.n else '' if lack.n else 'Hidden files are not looked at')
    read = [f'mail that has {name} in it'] * (MAILS in page.heads) + ['the world'] * (WORLD in page.heads); return s | ({'reads': ' and '.join(read)} if hers and read else {})
def google(typed, words, have):
    """The last rows: what is older than the mails that are kept here only Google knows, and it is asked when somebody wants that. The row that was pressed stays, so the eyes have it where it was."""
    l = older.get(typed); new = [row(Hit(MAILS, 0, r['id'], 0, '', r['when'], r), words, False) for r in l if 'mail:' + r['id'] not in have] if type(l) is list else []
    if typed not in older: return [{'id': 'google', 'text': 'Ask Google for older mail'}]
    return [{'id': 'google', 'tone': 'faint', 'text': 'Asking Google' if l is None else l if type(l) is str else 'Older mail, from Google' if new else 'Google has no older mail with these words'}, *new]
def show(at, more):
    if at.startswith('less:'):
        p, line = placed(at[5:]) or ('', 0)
        if not os.path.isfile(p): raise No('This file is not there any more')
        return {'run': ['foot', '-T', flat(os.path.basename(p))[:80], 'less', f'+{line}', '--', p]}
    typed = asked(at, '')
    if typed: return search(at, typed, more)
    l = [(n, w, a) for n, w, a in (('Files', 'files', HOME), ('Notes', 'notes', 'notes:'), ('Mail', 'mail', 'mail:'), ('World', 'world', 'world:devices')) if importlib.util.find_spec(w)]
    return {'road': [['Everything', at]], 'says': 'What are you looking for?', 'rows': [{'id': w, 'text': n, 'to': a} for n, w, a in l] or [{'id': 'none', 'kind': 'head', 'text': 'Type a word of it'}], 'more': True, 'foot': ['Letters look everywhere', 'Enter opens'][:1 + bool(l)]}
def narrow(at, words, more): return search(at, asked(at, words), more)
def for_astrid(at, more):
    typed = asked(at)        # she sees what the person sees
    if not typed: raise No('Say what to look for')
    return search(at, typed, more, True)

def word(at, name, ids, text, who):
    import files
    if (l := list(dict.fromkeys(p for p, _ in filter(None, map(placed, ids))))) and name in files.HANDS: return files.HANDS[name](l, who)
    if name != 'open' or list(ids) != ['google']: raise No('That does nothing here')
    if who != 'person': raise No('Only the person does that')
    typed = asked(at)
    if older.get(typed, '') is None: return        # it is being asked
    def ask():
        try:
            with socket.socket(socket.AF_UNIX) as s:
                s.settimeout(90); s.connect(MAIL); s.sendall(json.dumps({'do': 'find', 'words': typed, 'all': True, 'for': 'person'}).encode() + b'\n'); r = json.loads(s.makefile(encoding='utf-8').readline())
            older[typed] = flat(r['error']) if 'error' in r else r['rows']
        except (OSError, ValueError, LookupError): older[typed] = 'Google does not answer. Not connected?'
        again(at)
    len(older) > 9 and older.clear(); older[typed] = None; threading.Thread(target=ask, daemon=True).start()
def placed(id):
    """A row as the file and the line it is about. None, if it is about something else."""
    id = id.removesuffix('//more'); m = re.fullmatch(r'(/.*?)(?::(\d+))?', id, re.S); return m and ((id, 0) if os.path.lexists(id) else (m[1], int(m[2] or 0)))
def look(at, id):
    """The lines around a place. Everything else looks as it does in its folder."""
    p, line = placed(id) or ('', 0)
    if line: return {'text': run('sh', '-c', 'tail -n "+$2" -- "$1" | head -n 200 | head -c 40000', 'sh', p, str(max(1, line - 7)), wait=15)} if os.path.isfile(p) else None
    return importlib.import_module('files').seen(p) if p and importlib.util.find_spec('files') else None
def words(at, ids):
    import files; l = list(filter(None, map(placed, ids)))
    return [] if not l else [{'key': 'folder', 'name': 'Show its folder', 'others': ['folder', 'where is it'], 'at': os.path.dirname(l[0][0])}] * (len(ids) == len(l) == 1) + files.handed(flat(os.path.basename(l[0][0])) if len(l) == 1 else f'{len(l)} chosen')
def about(at, ids):
    """Astrid gets what she would find herself, so that a mail with a code does not go along unseen."""
    s = for_astrid(at, lambda *_: None); l = [r for r in s['rows'] if r['id'] in ids] or s['rows'][:40]
    return {'words': 'Look at this', 'name': flat(asked(at)), 'text': '\n'.join('   '.join(r[k] for k in ('text', 'note', 'end') if r.get(k)) for r in l) or s['says']}


# ---- the last rows of the Line

OTHER = re.compile(r'(?i)\s*((install|remove|uninstall) +\S|(update|upgrade)( +(everything|all|programs|(the )?system))?\s*$|get +[\w.-]+/[\w.-]+\s*$|(note|write down|music)[,:]? )')        # as `lead` and `none` in shell/Finds.qml: nobody looks for a text then
def names(): return [{'key': 'find', 'name': 'Everything', 'note': 'Files, notes, mail, code and the world', 'others': ['find', 'search', 'look for'], 'at': 'find:'}]
def rows(said, folder, more):
    """At most three: the best places, and one that shows all of them. Mails and the world are only counted here: they have rows of their own."""
    global front
    front = os.path.normpath(folder) if folder.startswith('/') and '/.' not in tilde(folder) else ''; front = '' if under(HOME, front) else front        # nobody works on the whole disk
    typed = asked('find:' + re.sub(r'(?i)^\s*(find|search|look)(\s+for)?\s+', '', said), '')
    if len(typed) < 3 or OTHER.match(said): return []
    words = split(typed); lack, l, sent, next_ = Lack(), [], [], time.monotonic() + LINE[0]; best = lambda h: (h.score % 2, h.score, not (front and under(h.path, front)), h.kind, -h.at, h.path, h.line); fd = max(fold(said).split(), key=len, default='')
    def ours(): return [h for h in l if h.kind not in (MAILS, WORLD) and (h.line or h.kind == NOTES or fd not in h.text.casefold())]        # the other names the Line finds by itself, with fd and its longest word
    def shy(h): return secret(os.path.basename(h.path), h.text)        # Astrid can ask for these rows, too
    def some(most):
        """The best ones that are not there yet, one for each file."""
        out = []; twins = collections.Counter(os.path.basename(p) for p in {h.path for h in ours()})
        for h in sorted(ours(), key=best):
            if len(sent) >= most: break
            if h.path not in sent and not shy(h): r = row(h, words, False); sent.append(h.path); out.append({'key': 'text:' + r['id'], 'name': r['text'] + f', in {flat(os.path.basename(os.path.dirname(h.path)))}' * bool(h.line and h.kind != NOTES and twins[os.path.basename(h.path)] > 1), 'note': r['note'] if h.line else 'In ' + tilde(os.path.dirname(h.path)), 'at': r['to']})
        return out
    with contextlib.closing(looked(typed, front, False, LINE[1], lack)) as parts:
        for hits in parts:
            l += hits; more([])
            if time.monotonic() > next_ and (first := some(2)): next_ += 9; more(first)
    n, own = lack.n, len({h.path for h in ours()})
    if n < 4 and (n < 2 or n == own) and not lack.late and not any(map(shy, ours())): return some(3)
    return some(2) + [{'key': 'find:' + typed, 'name': f"Look further for '{flat(typed)}'" if n < 2 else f"Show all with '{flat(typed)}'" if lack.more or lack.late else f"Show all {n:,} with '{flat(typed)}'", 'note': f'Not everything was looked at: {lack}' if str(lack) else '', 'at': 'find:' + typed}]
