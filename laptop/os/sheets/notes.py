"""Notes: plain Markdown in ~/Notes, one file each. The first line is the title, and the file is named after it and the day: 2026-12-29-rack-12-tuesday.md.

Typing, saving and Astrid's gold lines are the clerk's. A new note begins as DATE-note.md and gets its name when the list is shown and nobody has it open any more, so nothing moves under a cursor.
"note WORDS" in the Line is the row that rows() gives: its word is "add", its id the words."""
import contextlib, os, re, threading, time, unicodedata
import clerk, files
from clerk import No, flat, fold, peek, when
from files import H

D = H + '/Notes'; FIRST = re.compile(r'(\d{4}-\d\d-\d\d)-note( \d+)?\.md')
def TAKES(at): return 3 if at == 'notes:' or at.startswith(D + '/') and at.endswith('.md') and os.path.isfile(at) else 0
def lines(t): return [l for l in (flat(re.sub(r'^[#>*\s-]*(\[[ xX]\])?', '', l)) for l in t.split('\n')) if l]        # without the marks of a heading, a list and a box
def title(t): return next(iter(lines(t[:4000])), '')
def slug(t):
    """What a file is called for this title: small letters, digits and dashes, not in the middle of a word."""
    s = ''.join(c for c in unicodedata.normalize('NFKD', t.lower()) if not unicodedata.combining(c)); s = '-'.join(re.findall(r'\w+', s)); return s if len(s) < 60 else s[:60].rpartition('-')[0] or s[:60]
def born(name, t):
    """A new file for a note, never one that is there."""
    os.makedirs(D, exist_ok=True)
    with files.beside(D) as p:
        with open(p + '/new', 'w') as f: f.write(t); f.flush(); os.fsync(f.fileno())
        os.chmod(p + '/new', 0o644); return files.settle(p + '/new', D, f'{time.strftime("%Y-%m-%d")}-{name or "note"}.md')
def notes():
    """[(when, name, text)], the newest first."""
    out = []
    for n in os.listdir(D) if os.path.isdir(D) else ():
        with contextlib.suppress(OSError):
            if n.endswith('.md') and n[0] != '.' and files.fine(n) and os.path.isfile(f := f'{D}/{n}'): out.append((os.stat(f).st_mtime, n, peek(f)))
    return sorted(out, reverse=True)
tidying = threading.Lock()        # who reads a folder while something in it gets another name can miss both
def tidy(l):
    """The new ones that nobody has open get their name, and those in which nothing was written go. All of them, as they are then."""
    for at, n, t in l:
        m = FIRST.fullmatch(n); f = f'{D}/{n}'
        if not m or f in (*clerk.clerk.sheets, *(re.sub(r':\d+$', '', a) for a in clerk.clerk.state['was'])) or time.time() - at < 5: continue
        with contextlib.suppress(OSError):
            if not t: os.path.getsize(f) or os.unlink(f)
            elif slug(title(t)) in ('', 'note'): continue        # it has this name already
            else: files.settle(f, D, f'{m[1]}-{slug(title(t))}.md')
            l = None
    return notes() if l is None else l

def listed(l, words=()):
    rows = []
    for at, n, t in l[:files.MOST]:
        first, *rest = lines(t) or ['Empty note']; here = next((x for w in words for x in rest if w in fold(x)), None)        # where the words stand, else how it goes on
        rows.append({'id': n, 'text': first, 'note': here or ''.join(rest[:1]), 'end': when(at), 'to': f'{D}/{n}'})
    return rows
def sheet(l, says, rows): return {'road': [['Notes', 'notes:']], 'says': says, 'rows': rows, 'more': bool(l), 'foot': ['Enter opens', 'Ctrl+N writes one', 'Space looks', 'Delete to the trash'] if l else ['Ctrl+N writes one']}        # more: a row holds one line of a note, so letters always come to us
def show(at, more):
    if at == 'notes:':
        with tidying: l = tidy(notes())
        return sheet(l, f'{len(l):,} note{"s" * (len(l) != 1)}' if l else 'No notes yet. Ctrl+N writes one', listed(l))
    t = peek(at); n = title(t) or 'A new note'; gold = clerk.gold(at)
    return {'road': [['Notes', 'notes:'], [n, at]], 'fact': f'saved {when(os.path.getmtime(at))}' if t else '', 'says': n, 'body': {'file': at, 'kind': 'markdown', 'end': True}, 'yes': 'tick' if not gold and re.search(r'(?m)^\s*[-*+] \[[ xX]\]', t) else '', 'foot': [f"Ctrl+Enter takes Astrid's line{'s' * (gold != 1)}", 'Ctrl+Z puts it back', 'Ctrl+Space Astrid goes on', 'Escape further'] if gold else []}
def fitting(l, words):
    """Letters look through the whole text, those with the words in the title come first."""
    q = fold(words).split(); return sorted((x for x in l if all(w in fold(x[2]) for w in q)), key=lambda x: not all(w in fold(title(x[2])) for w in q))
def narrow(at, words, more): l = notes(); hits = fitting(l, words); return {**sheet(l, f'{len(hits):,} of {len(l):,} notes', listed(hits, fold(words).split())), 'more': len(hits) > files.MOST}
def watch(at): return [D] if os.path.isdir(D) else [H]
def named(id):
    f = f'{D}/{files.unkey(id)}'; return f if id.endswith('.md') and os.path.isfile(f) else files.no('That note is not there any more')
def look(at, id): return {'text': peek(named(id))} if at == 'notes:' else None

def today():
    """The note of this day, made if there is none. Whoever calls has `tidying`: two at the same moment would make two."""
    day = time.strftime('%A, %b %-d'); n = f'{time.strftime("%Y-%m-%d")}-{slug(day)}.md'; return f'{D}/{n if os.path.exists(f"{D}/{n}") else born(slug(day), f"# {day}{chr(10) * 2}")}'
def add(words):
    """One line at the end of today's note. If it is open with words that are not saved yet, the clerk joins both."""
    with tidying, open(today(), 'r+b') as o:
        o.seek(max(0, o.seek(0, 2) - 1)); end = o.read(); o.write((b'' if end in (b'\n', b'') else b'\n') + f'{time.strftime("%-I:%M %p")} {words}\n'.encode('utf-8', 'replace')); o.flush(); os.fsync(o.fileno())
def note(name):
    """For `sheet add`: the note of that title, or a new one."""
    q = fold(flat(name)).removesuffix('.md')
    with tidying: return today() if q in ('', 'today', 'notes') else next((f'{D}/{n}' for _, n, t in notes() if q in (fold(title(t)), n[:-3], n[11:-3])), None) or f'{D}/{born(slug(name), f"# {flat(name)}{chr(10) * 2}")}'
def word(at, name, ids, text, who):
    if name == 'new': return {'to': f'{D}/{born("", "")}'}
    if name == 'add': words = flat(ids[0] if ids else text); words or files.no('There are no words to note'); add(words[:4000]); return {'says': 'Noted'}
    if name == 'tick' and at != 'notes:': return tick(at, ids)
    if name == 'delete' and at == 'notes:': l = [named(i) for i in (ids if type(ids) is not clerk.All else [n for _, n, _ in fitting(notes(), ids.words)])]; return binned(l) if l else None
    if name == 'send': return files.letter([named(i) for i in ids] or [at], who)
    raise No('The first line of a note is its name' if name == 'rename' else 'That does nothing here')
def binned(l):
    what = f'"{title(peek(l[0])) or "The empty note"}" is' if len(l) == 1 else f'{len(l):,} notes are'
    with files.Work('Into the trash:', D, len(l)) as w: steps, left, _ = files.discard(l, w)
    if len(left) == len(l): raise No('It could not be deleted')
    return {'says': f'{what} in the trash. Ctrl+Z brings {"it" if len(l) == 1 else "them"} back', 'undo': steps}
def back(undo): return files.back(undo, lambda p: title(peek(p)) or 'The empty note')
def tick(at, ids):
    """One letter in the file, so nothing else in it can change by this."""
    n = int(ids[0]) if ids and ids[0].isdigit() else 0
    with open(at, 'r+b') as f:
        l = f.read().split(b'\n'); m = re.match(rb'\s*[-*+] \[([ xX])\]', l[n - 1]) if 0 < n <= len(l) else None
        if not m: raise No('There is nothing to tick in this line')
        f.seek(sum(len(x) + 1 for x in l[:n - 1]) + m.start(1)); f.write(b'x' if m[1] == b' ' else b' ')
def names(): return [{'key': 'notes', 'name': 'Notes', 'note': 'Everything you wrote down', 'others': ['note', 'memos', 'write something down', 'make a list', 'to do list', 'todo', 'list', 'shopping list'], 'at': 'notes:'}]
def rows(words, front, more):
    m = re.fullmatch(r'\s*(?:note|write down)[:,]?\s+(\S.*)', words, re.I | re.S); return [{'key': 'note', 'name': f'Note "{flat(m[1])[:200]}"', 'note': "Into today's note", 'at': 'notes:', 'word': 'add', 'ids': [m[1]]}] if m else []
def words(at, ids): return [{'key': 'notes:new', 'name': 'New note', 'word': 'new'}] + ([{'key': 'notes:send', 'name': 'Send by mail', 'word': 'send'}] if ids or at != 'notes:' else [])
def about(at, ids): return None if at == 'notes:' and not ids else {'words': 'Go on with this' if at != 'notes:' else 'Look at this', 'name': title(peek(named(ids[0]) if at == 'notes:' else at)) or 'A note', 'text': f'The note is {named(ids[0]) if at == "notes:" else at}\n\n{peek(named(ids[0]) if at == "notes:" else at)[:60000]}'}
