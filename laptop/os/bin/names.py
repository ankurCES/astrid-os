"""What the buttons of a window are called, and which of them are for the person to press. For desk, which loads it when it needs a name.

The names are those that a program tells a screen reader: GTK, Qt and Firefox do, Blender and terminals do not. Which of them are for the person stands in web/extension/page.js:
one list, for pages and for programs. A guard, not a wall: a program can call a button what it likes."""
import bisect, functools, json, os, re, time, unicodedata
from gi.repository import Gio, GLib

# ---- the words of page.js
KNOWN = 'LATIN', 'CYRILLIC', 'GREEK', 'ARABIC', 'DEVANAGARI', 'CJK', 'HIRAGANA', 'KATAKANA', 'HANGUL', 'IDEOGRAPHIC', 'HALFWIDTH', 'FULLWIDTH', 'FEMININE', 'MASCULINE', 'EXTENDED ARABIC'
class Words:
    def __init__(w):
        up = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
        with open(next(p for p in (up + '/web/extension/page.js', '/usr/share/astrid/web/extension/page.js') if os.path.exists(p)), encoding='utf-8') as f: t = f.read()
        for n in 'FINE', 'DEALS', 'ACTS', 'GOES', 'PLAIN', 'NO', 'MORE', 'ASKS', 'MONEY', 'RANGE', 'CARD', 'SECRET', 'SEEKS', 'PROGRAM', 'TOOLS':
            m = re.search(rf'\b{n} = /((?:[^/\\\n]|\\.)+)/(\w*)', t); setattr(w, n, re.compile(re.sub(r'\(\?<!\([^)]*\) \)', '', m[1]), re.A | re.I * ('i' in m[2])))        # Python looks back over a fixed length only
        w.NOT_HERS = re.compile(''.join(json.loads(s) for s in re.findall(r'"(?:[^"\\]|\\.)*"', re.search(r'NOT_HERS = new RegExp\((.*?"\))\n', t, re.S)[1])), re.A)
        w.LOOKS = {a.strip('"'): b for a, b in re.findall(r'("."|\S): "(.)"', re.search(r'LOOKS = \{(.*?)\}', t)[1])}; w.UNSEEN = re.compile(re.sub(r'\\u\{e([0-9a-f]{4})\}', r'\\U000e\1', re.search(r'UNSEEN = /(.*?)/gu', t)[1]))
    def flat(w, s): return re.sub(r'[\s\x00-\x1f\x7f-\x9f\u2800\ufeff]+', ' ', w.UNSEEN.sub('', s or '')).strip()
    def bare(w, s): return unicodedata.normalize('NFC', re.sub('[\u0300-\u036f]', '', unicodedata.normalize('NFKD', w.flat(s)).lower()))
    def alike(w, s): s = ''.join(w.LOOKS.get(c, c) for c in w.bare(s)); return re.sub('[^a-z]', '', s) if re.search(r'^\W*[a-z](\W+[a-z])+\W*\Z', s, re.A) else s
    def says(w, what, s): return bool(what.search(w.bare(s)) or what.search(w.alike(s)))
    def forbidden(w, s, leads=False, acts=True, page=True):
        """As in page.js. In other programs some words mean something else, and some more cannot be taken back."""
        if w.NO.search(w.bare(s)): return False
        if leads and len(s.split(' ')) > 4 and not w.GOES.search(s): s = s.split(' ')[0]
        l = [x if page else w.FINE.sub(' ', w.TOOLS.sub(' ', x)) for x in (w.bare(s), w.alike(s))]; return any(w.NOT_HERS.search(w.FINE.sub(' ', x)) or acts and w.ACTS.search(x) or (acts or not page) and w.DEALS.search(x) or leads and re.match(r'\W*yes\b', x, re.A) or not page and w.PROGRAM.search(x) for x in l)
    def short(w, s, most=90):
        """For the question. A page makes a name as long as it likes, so what is far before the word that counts is left out."""
        if m := re.fullmatch(r'(.{1,30}?) \((.+)\)', s): return f'{m[1]} ({w.short(m[2], most - len(m[1]) - 3)})'
        l = s.split(' '); upto = lambda k: ' '.join(l[:k + 1]); k = bisect.bisect_left(range(len(l)), True, key=lambda k: bool(w.MONEY.search(upto(k)) or w.forbidden(upto(k), page=False))); n = len(upto(k)) if k < len(l) else 0
        if n > 32: s = '…' + s[n - 20:].partition(' ')[2]
        return s if len(s) <= most else s[:most - 1].strip() + '…'
    def strange(w, s): return any(unicodedata.category(c) in ('Ll', 'Lo') and not unicodedata.name(c, '').startswith(KNOWN) for c in w.flat(s))

# ---- the names of a window. Roles and states are numbers there (atspi-constants.h)
A, C, P, BUS = 'org.a11y.atspi.Accessible', 'org.a11y.atspi.Component', 'org.freedesktop.DBus.Properties', 'org.freedesktop.DBus'
ACTIVE, CHECKED, DEFAULT, EDITABLE, FOCUSABLE, FOCUSED, HAS_POPUP, LINES, MODAL, SELECTED, SENSITIVE, SHOWING = (1 << n for n in (1, 4, 39, 7, 11, 12, 42, 17, 16, 23, 24, 25))
KIND = {43: 'button', 62: 'button', 7: 'box to tick', 130: 'box to tick', 44: 'choice', 88: 'link', 35: 'menu item', 8: 'menu item', 45: 'menu item', 33: 'menu', 129: 'menu', 11: 'list', 51: 'slider', 37: 'tab', 32: 'row', 91: 'row', 56: 'row', 26: 'row',
        79: 'field', 61: 'field', 76: 'field', 52: 'field', 60: 'field', 40: 'password field'}
PRESS = 'button', 'box to tick', 'choice', 'link', 'menu item'
PAGE, OVER, POPUP, SCROLL, TEXT = 95, (2, 16), (33, 41, 69), (49, 68), (73, 83, 95)        # a page of the web; alert and dialog; a menu that lies over the window; what cuts off its content; a paragraph, a headline and the page itself
NAMELESS, MOST = 'something without a name', 20000

def v(sign, *a): return GLib.Variant(sign, a)
def hidden(t):
    """What stands in a list that is closed. GTK 4 does not tell."""
    l, out = [t], []
    while l and len(out) < 500: l = bus.things([k for o in l for k in o.kids], [o for o in l for k in o.kids]); out += [o.name for o in l if o.name]
    return out
def family(pid, top=''):
    """The numbers of a program. One from Flathub tells its names through a helper, which has a number of its own and lies in the same group."""
    try:
        with open(f'{top}/proc/{pid}/cgroup') as f: g = f.read().rstrip().rpartition('::')[2]
        if '/app-flatpak-' not in g: return {pid}
        with open(f'{top}/sys/fs/cgroup{g}/cgroup.procs') as f: return {pid, *map(int, f.read().split())}
    except OSError: return {pid}
def inside(r, x, y): return r[0] <= x < r[0] + r[2] and r[1] <= y < r[1] + r[3]
def middle(r): return r[0] + r[2] // 2, r[1] + r[3] // 2
def cut(r, c): x, y = max(r[0], c[0]), max(r[1], c[1]); return x, y, max(0, min(r[0] + r[2], c[0] + c[2]) - x), max(0, min(r[1] + r[3], c[1] + c[3]) - y)

class Bus:
    late = False        # a program did not answer in time. It may be busy for a moment
    def __init__(b):
        s = Gio.bus_get_sync(Gio.BusType.SESSION); there = 'org.a11y.Bus', '/org/a11y/bus'
        if not s.call_sync(*there, P, 'Get', v('(ss)', 'org.a11y.Status', 'IsEnabled'), None, 0, 2000).unpack()[0]:        # Firefox and Qt tell names only from now on, until the person signs out
            s.call_sync(*there, P, 'Set', v('(ssv)', 'org.a11y.Status', 'IsEnabled', GLib.Variant('b', True)), None, 0, 2000); time.sleep(.4)
        b.c = Gio.DBusConnection.new_for_address_sync(s.call_sync(*there, there[0], 'GetAddress', None, None, 0, 2000).unpack()[0], Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)
    def ask(b, l):
        """Many at once, as each takes a way there and back, but no more than a program can answer in a second. None for what has no answer."""
        out, left, loop = [None] * len(l), [0], GLib.MainLoop()
        def back(c, r, i):
            try: out[i] = c.call_finish(r).unpack()[0]
            except GLib.Error as e: b.late |= e.matches(Gio.io_error_quark(), Gio.IOErrorEnum.TIMED_OUT)
            left[0] -= 1; left[0] or loop.quit()
        for k in range(0, len(l), 500):
            if b.late: break
            left[0] = len(l[k:k + 500])
            for i, q in enumerate(l[k:k + 500], k): b.c.call(*q, None, 0, 1000, None, back, i)
            loop.run()
        return out
    def apps(b):
        l = b.ask([('org.a11y.atspi.Registry', '/org/a11y/atspi/accessible/root', A, 'GetChildren', None)])[0] or []
        return list(zip(map(tuple, l), b.ask([(BUS, '/org/freedesktop/DBus', BUS, 'GetConnectionUnixProcessID', v('(s)', to)) for to, _ in l])))
    def pids(b): return b.ask([(BUS, '/org/freedesktop/DBus', BUS, 'GetConnectionUnixProcessID', v('(s)', n)) for n in b.ask([(BUS, '/org/freedesktop/DBus', BUS, 'ListNames', None)])[0] or () if n[0] == ':'])
    def states(b, l): return [s[0] | s[1] << 32 if s else 0 for s in b.ask([(*t, A, 'GetState', None) for t in l])]
    def things(b, l, up=None):
        r = b.ask([q for t in l for q in ((*t, P, 'Get', v('(ss)', A, 'Name')), (*t, A, 'GetRole', None), (*t, A, 'GetState', None), (*t, C, 'GetExtents', v('(u)', 1)), (*t, A, 'GetChildren', None))])
        return [Thing(t, up and up[i], *r[i * 5:i * 5 + 5]) for i, t in enumerate(l)]
class Thing:
    text = first = ''; behind = False
    def __init__(t, to, up, name, role, state, rect, kids):
        t.to, t.up, t.name, t.role, t.state, t.rect, t.kids = to, up, name or '', role or 0, state[0] | state[1] << 32 if state else 0, rect or (0, 0, 0, 0), [tuple(k) for k in kids or ()]
        t.kind = KIND.get(t.role, ''); t.page = bool(up and (up.page or up.role == PAGE)); t.loose = bool(up and up.loose)
        t.clip = None if not up or t.role in POPUP else up.clip
        if t.clip and t.rect[2]: t.rect = cut(t.rect, t.clip)
        if t.role in SCROLL: t.clip = t.rect
    def has(t, s): return bool(t.state & s)
    def says(t): return t.text if t.name in t.text else f'{t.name} {t.text}'.strip()
    def over(t):
        """What it lies in, the nearest first."""
        while t := t.up: yield t

bus = words = None
class Names:
    """What can be used in a window, each with its name and its place on the screen. `known`: whether the program tells them. A terminal, a game and Blender do not. `late`: it does, but not now, so nobody knows what is there.
    `over`: another window of the program that has to be answered first, and takes the keys of this one."""
    def __init__(n, w, at, out=False, page=True):
        """w and at: the window as the engine tells it, and where it stands, with `small` for one that belongs to another window, and `files` for a file manager and a list of what is to be done: their rows are names, as those of our sheets are of mails, and "Pay the rent" pays nothing. out: a program that sends things out, such as a browser or mail. page: also what stands on a page of the web"""
        global bus, words; words = words or Words(); n.known, n.late, n.over, n.out, n.files, n.all, n.things, start = False, True, None, out, w.get('files') or w.get('app_id') == 'astrid-sheet', [], [], time.monotonic()
        try: bus = bus or Bus()
        except GLib.Error: return        # nobody tells anything now
        while True:
            bus.late = False; tops = n.tops(w); n.late = bus.late or tops == []        # it is there, but has no window yet, or no time
            if tops or not (n.late or out) or time.monotonic() > start + 1 + 2 * n.late: break
            time.sleep(.03)
        if not tops: return
        if tops[0].has(MODAL) or w.get('small'): tops[0].role, tops[0].name = 16, w['title'] or ''        # a dialog, whatever the program calls it
        now, seen = tops, set()
        while now and len(n.all) < MOST:
            n.all += now; todo = [(k, t) for t in now if (t.has(SHOWING) or not t.up or t.role == 41) and (page or t.role != PAGE) and not (t.clip and t.kind == 'row' and 0 in t.rect[2:]) for k in t.kids]
            if len(todo) > 300: todo = [q for q, s in zip(todo, bus.states([k for k, _ in todo])) if s & SHOWING]        # a list with thousands of rows
            seen |= {t.to for t in now}; todo = [*{k: (k, t) for k, t in todo if k not in seen}.values()]        # GTK 3 shows the menu of a list twice
            now = [t for t in bus.things([k for k, _ in todo], [t for _, t in todo]) if t.has(SHOWING) or t.role == 41]        # Qt does not say it of a menu, only of what is in it. What is in a closed menu of Firefox says so for ever
        n.place(w, at)
        for t in n.all: n.read(t)
        bare = [t for t in n.all if t.kind and not t.name]
        for t, d, a in zip(bare, bus.ask([(*t.to, P, 'Get', v('(ss)', A, 'Description')) for t in bare]), bus.ask([(*t.to, A, 'GetAttributes', None) for t in bare])): t.name = words.flat('field' not in t.kind and t.text or d or (a or {}).get('placeholder-text'))
        n.late = bus.late or bool(now); n.known = not n.late
        if n.late: n.all = []; return        # what is missing may be what is pressed
        n.things = [t for t in n.all if t.kind and (t.loose or all(t.rect[2:]))]
        menu = next(([o for o in t.over() if o.kind == 'menu'][-1:] for t in n.things if t.kind == 'menu item' and 'gecko' not in n.kit), []); lids = [o for o in n.all[1:] if o.role in OVER and all(o.rect[2:])]
        for t in n.things: up = [t, *t.over()]; t.behind = any(o not in up for o in menu) or not t.loose and any(o not in up and inside(o.rect, *middle(t.rect)) for o in lids)        # a press there would only close the menu, or reach the dialog
    def tops(n, w):
        """Its windows on the bus: this one, and the menus over it. None if the program is not there."""
        apps = bus.apps(); pids = family(w['pid']); mine = [a for a, pid in apps if pid in pids]
        if not mine and pids & {*bus.pids()}: return []        # that list forgets a program which gave no answer for half a minute, and takes it back late
        near = mine or [a for a, _ in apps]; size, name = w['layout']['window_size'], w['title'] or ''
        app = {tuple(k): a for a, l in zip(near, bus.ask([(*a, A, 'GetChildren', None) for a in near])) for k in l or ()}; l = bus.things(list(app))
        own = [t for t in l if t.role not in POPUP and (mine or name and t.name == name)]        # through Xwayland, or out of its box, a program has the number of somebody else
        if not own: return [] if mine else None
        top = max(own, key=lambda t: (t.name == name, t.has(ACTIVE) == w['is_focused'], abs(t.rect[2] - size[0]) < 25 and abs(t.rect[3] - size[1]) < 25))
        n.kit = ' '.join(x or '' for x in bus.ask([(*app[top.to], P, 'Get', v('(ss)', 'org.a11y.atspi.Application', k)) for k in ('ToolkitName', 'Version')])).lower()
        n.over = next((t for t in l if t.has(MODAL) and t.has(SHOWING) and app[t.to] == app[top.to]), None) if not top.has(MODAL) else None        # GTK gives it the keys of all others. Qt does not tell, but there the others take none
        over = [t for t in l if t.role in POPUP and t.has(SHOWING) and app[t.to] == app[top.to]]
        for t in over: t.loose = True        # nobody says where it is
        return [top, *over]
    def place(n, w, at):
        size, r = w['layout']['window_size'], n.all[0].rect; z = r[2] / size[0] if r[2] > size[0] * 1.1 and abs(r[2] / size[0] - r[3] / size[1]) < .03 else 1        # through Xwayland they count the points of the screen
        off = [max(0, (r[k + 2] / z - size[k]) / 2) for k in (0, 1)] if r[2] else (0, 0)        # and GTK 3 its shadow
        for t in n.all: a, b, c, d = t.rect; t.rect = round(a / z - off[0] + at[0]), round(b / z - off[1] + at[1]), round(c / z), round(d / z)
        for t in n.all if re.match('gtk 3|gail', n.kit) else (): t.loose |= t.kind in ('menu item', 'menu') and any(o.kind == 'menu' for o in t.over())        # it counts the points of its own menu
    def read(n, t):
        """What is written in a row or on a button is its name, and what is written in a dialog says what it is about."""
        t.name = words.flat(t.name); up = next((o for o in t.over() if o.kind), None)
        if t.has(EDITABLE) and (t.role == 11 or not t.kind and t.has(FOCUSABLE) and (t.page or t.role == PAGE)): t.kind = 'field'; t.state |= LINES * (t.role != 11)        # the address of a browser, and where a page or a letter is written
        if t.kind == 'menu item' and (any(k.up is t for k in n.all if k.role in POPUP) or t.has(HAS_POPUP) and not t.page) or t.kind == 'button' and t.has(HAS_POPUP) and not t.page: t.kind = 'menu'        # it only opens
        if up and t.kind and up.name == t.name and up.kind in ('button', 'list', 'row', 'box to tick'): (t if up.kind == 'list' and t.kind != 'field' else up).kind = ''        # one thing in two parts
        elif up and up.role == 11 and t.kind == 'field': up.name = ''        # Qt calls it by what somebody wrote into it
        if t.kind or not t.name: return
        for o in t.over():
            if len(o.text) < 1500 and o.text != t.name: o.text = f'{o.text} {t.name}'.strip()
            o.first = o.first or t.name
            if o.kind or o.role in OVER or o.role == PAGE: return

    # ---- which of them a press or a key reaches
    def at(n, x, y):
        """The innermost first."""
        menu = [t for t in n.things if t.kind == 'menu item']; on = [t for t in menu if (t.has(SELECTED | FOCUSED) if t.loose else inside(t.rect, x, y))]        # an open menu lies over everything else
        l = on or [t for t in n.things if not t.loose and inside(t.rect, x, y)]; over = [o for o in n.all[1:] if o.role in OVER and inside(o.rect, x, y)]
        l = [t for t in l if on or not over or over[-1] in t.over()] or [t for t in n.all[1:] if t.name and t.role != PAGE and not t.loose and inside(t.rect, x, y)][-1:]        # a program can listen for a press on any of its words
        return l[::-1]
    def bare(n, x, y):
        """Only text lies there, or the empty page, and nothing listens for a press."""
        l = [t for t in n.all if not t.loose and inside(t.rect, x, y)]; l = [t for t in l if t.page or t.role == PAGE] or l; return bool(l) and l[-1].role in TEXT and not any(bus.ask([(*t.to, P, 'Get', v('(ss)', 'org.a11y.atspi.Action', 'NActions')) for t in l])) and not bus.late
    def focus(n):
        l = [t for t in reversed(n.all) if t.has(FOCUSED)]; l = [t for t in l if t.kind != 'row' or any(o.has(FOCUSED) for o in t.over())] or l        # a list of Qt says it of its row for ever, also when a button has the keys
        return next((t for t in l if t.kind), l[0] if l else None)
    def sums(n):
        """What it costs may change while the person is asked."""
        return [m[0] for t in n.all for m in words.MONEY.finditer(t.name)]
    def menu(n):
        """The open menu that has the keys. What Firefox lays below a field to choose from has not."""
        l = [t for t in n.things if t.kind == 'menu item' and t.has(SENSITIVE)]; return l if not n.things or 'gecko' not in n.kit or any(t.has(FOCUSED) for t in n.all if t.role == 33 or t.kind == 'menu item') else []
    def breaks(n, f): return f.has(LINES) or f.role == 60        # Enter there is a new line, or one for a terminal
    def chosen(n, o):
        """The rows that are chosen in it. How many, a long list does not tell: only of those that can be seen."""
        l = [t for t in n.things if t.kind == 'row' and t.has(SELECTED) and o in t.over()]; return l and (l[0].name or l[0].first) + ' and more' * (len(l) > 1)
    @functools.cached_property
    def buttons(n):
        """What a person sees as buttons, each with the words for where it is: the row that it is in, else which part of the window. The arrows of a field or of a list are parts of these."""
        r = n.all[0].rect; at = lambda t, k, words: words[min(2, max(0, (middle(t.rect)[k] - r[k]) * 3 // max(1, r[k + 2])))]; l = [(t, next((o for o in t.over() if o.kind), None)) for t in n.things if t.role in (43, 62, 129) and not t.loose]
        return [(t, o and (o.name or o.first) or ' '.join(filter(None, (at(t, 1, ('top', '', 'bottom')), at(t, 0, ('left', '', 'right'))))) or 'in the middle') for t, o in l if not o or o.kind == 'row']
    def nameless(n, t):
        """A button with only a picture tells nobody what it does, so the question says where it is, and which one of those there, as one reads them."""
        p = next((p for b, p in n.buttons if b is t), ''); l = [b.rect for b, q in n.buttons if q == p and b.behind == t.behind]; x, y, _, h = t.rect; k = sum(b[1] + b[3] // 2 < y or b[1] + b[3] // 2 < y + h and b[0] <= x for b in l)
        return p and f'a button without a name ({f"number {k} of {len(l)}, " * (len(l) > 1)}{p})'
    def key(n, k, chat=False, files=False):
        """What this key would press, and why that is for the person: enter, ctrl+enter, space, Delete, a letter, or alt+ a letter. `slide`: what moves a slider."""
        f = n.focus(); menu = n.menu(); on = [t for t in menu if t.has(SELECTED | FOCUSED)]; field = f and 'field' in f.kind; press = [t for t in n.things if t.kind in PRESS]; asks = n.all[0].role in OVER
        if k == 'Delete':
            row = f and f.kind == 'row'; what = n.chosen(f.up if row else f) or row and (f.name or f.first)
            return f, ('Delete' + f' ({what})' * bool(what)) * bool((files or n.out or row and not n.files) and not field and not menu)
        if k == 'slide' or len(k) == 1 and f and f.kind == 'slider': return f, f and f.kind == 'slider' and n.why(f) or ''
        if len(k) == 1 or k.startswith('alt+'): l = [t for t in menu or (press if len(k) > 1 or asks and not field else []) if k[-1] in words.bare(t.name)]        # the letter that is underlined in a name. Which one it is few programs tell
        elif menu: l = on
        elif n.out and (not f or f.role == PAGE and k != 'space'): return f, NAMELESS        # nothing is chosen, so the page itself may wait for it
        elif not f: l = [t for t in press if asks or t.has(DEFAULT)] * (k != 'space')
        elif k == 'space': l = [] if field else [f, *(o for o in f.over() if o.kind)]
        elif field and (chat or n.out and k == 'ctrl+enter' or f.page and n.breaks(f)): return f, f'{k.replace("e", "E", 1)} in {f.name or "a field"}'
        elif field and n.breaks(f): l = []
        else:
            l = next(filter(None, ([t for t in press if t.has(DEFAULT) and t.page == f.page and o in t.over()] for o in f.over())), [])        # that of its own form, if there are more, and for the address of a browser none on the page
            if field and f.page and not l and not words.says(words.SEEKS, f.name): return f, f'Enter in {f.name or "a field"}'
            if not l and 'gecko' not in n.kit and (field and not words.says(words.SEEKS, f.name) or asks): l = [t for t in press if t.kind == 'button']        # GTK 4 does not say which one Enter takes, and in the others a field can send by itself
            l = [f, *(o for o in f.over() if o.kind), *l * (f.kind != 'button')]
        return next(((t, w) for t in l if (w := n.why(t))), (f, ''))
    def why(n, t):
        """The name for which it is the person's to press, or nothing. As `refused` in page.js, as far as a program tells."""
        s, w, leads, page = t.name, words, t.kind == 'link', t.page
        if t.kind == 'menu' and t.role in (43, 62, 129): return s if w.forbidden(s, False, False, page) else ''        # the press itself may do it, and only the arrow beside it opens the menu
        if t.kind not in PRESS: return next((q for q in (s, t.first) if (len(q.split(' ')) < 4 if not t.kind else t.kind == 'slider' or t.kind == 'row' and not n.files) and not re.search(r'\.(?=\d?[a-z])\w{2,4}\Z', q, re.I) and w.forbidden(q, len(q.split(' ')) > 3, n.out, page)), '')        # a row can do something, and so can a word. A long one counts by its first word, as a link does
        if not s: return NAMELESS if n.out else n.nameless(t)
        if w.forbidden(s, leads, n.out and t.kind in ('button', 'menu item'), page) or n.out and not leads and w.strange(s) or not leads and w.MONEY.search(s) and not w.RANGE.search(s): return next((f'{s} ({q})' for o in [*t.over()][:-1] if (q := n.chosen(o))), s) if n.files and t.kind == 'menu item' else s        # "Move to Trash": which file. The window itself has the places at the side too, and one of those is always chosen
        if leads or w.NO.search(w.bare(s)): return ''
        if page and any(o.kind == 'password field' or 'field' in o.kind and (w.says(w.CARD, o.name) or w.says(w.SECRET, o.name)) for o in n.things if o.page) and not re.search(r'\b(show|hide|forgot|what|help|info|generate)\b', s, re.I): return s
        if w.MORE.search(w.bare(s)) or re.match(r'(save|keep)\b', w.bare(s)): return ''
        near = next((o for o in t.over() if len(o.text) > 19), None); around = [next((o for o in t.over() if o.role in OVER), None), next((o for o in t.over() if o.text), None) if w.PLAIN.search(w.bare(s)) else None] if t.kind == 'button' else []
        if page and near and len(near.text) < 1500 and w.ASKS.search(w.bare(near.text)): return s
        return next((f'{s} ({q})' for o in around if o for q in (o.text[:1500], o.says()[:1500]) if (len(q) < 300 or w.PLAIN.search(w.bare(s))) and w.forbidden(q, False, False, page)), '')        # "OK", below "Delete this file?", or in a window that is called so
