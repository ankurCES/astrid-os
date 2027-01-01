#!/usr/bin/python3 -I
"""The eye: takes the picture of one window or of everything from the engine, makes H.264 of it and gives it to the door (door.py), which alone decides who gets it.
It also tells the door what is open, and asks Astrid for a guest. It runs as the person, from the first guest to the last one: astrid-guest.path starts it when the door makes the file "look".

What the door says to it and what it answers stands at the top of door.py. One guest is one visit, and each has a picture and a chat of its own.
Behind the lock it goes on as the door wants it: who may still look there the door decides, and what can be seen there the engine, which is black but for what root left open. Only Astrid ends here.
What must not be seen in a shared picture (window-rule … block-out-from in the engine's settings) is black in every cast, and that is the engine's work. Here it is not even in the list.

From the engine's picture to H.264 (each of these was tried on this laptop's Intel chip, and hurts when it is changed):
- Two chains, not one. The encoder asks once whether its source is live, and pipewiresrc says no until it runs: then the last two pictures of a window that stands still never come
- The chip knows this kind of graphics memory as AR24 only. The engine gives the same bytes as XR24, so they are called AR24 here
- H.264 has no odd sizes. The last line is left out, as the chip would stretch the picture and blur every letter
- Colors are always bt709: the chip would take others for small pictures, and the stream does not say which"""
import collections, json, os, queue, re, secrets, signal, socket, subprocess, sys, threading, time
import gi
for name, version in {'Gst': '1.0', 'GstApp': '1.0', 'GstVideo': '1.0', 'GioUnix': '2.0', 'GLibUnix': '2.0'}.items(): gi.require_version(name, version)
from gi.repository import Gio, GioUnix, GLib, GLibUnix, Gst, GstVideo

DOOR, ROOT, RUN, PIPE, RULES = '/run/astrid/door', '/run/astrid/root.sock', os.environ['XDG_RUNTIME_DIR'], '/usr/lib/astrid/pipe', '/etc/niri/config.kdl'
CHIP, INTEL, MUTTER = '/sys/class/drm/renderD128/device/vendor', '0x8086', 'org.gnome.Mutter.ScreenCast'
TAKE = 'video/x-raw(memory:DMABuf),format=DMA_DRM,drm-format={ (string)AR24:0x0100000000000009, (string)XR24:0x0100000000000009 },max-framerate=60/1'
QUALITY = 26        # smaller is sharper and larger. At 26 small text is easy to read, also while it moves, with half the bytes of 20 (33 instead of 67 Mbit/s for a page that never stops scrolling)
MAKE = f'vapostproc ! video/x-raw(memory:VAMemory),format=NV12,colorimetry=bt709SIZE ! vah264enc name=enc rate-control=cqp qpi={QUALITY} qpp={QUALITY} b-frames=0 ref-frames=1 key-int-max=1024 target-usage=7'
FIRST, TRIES, LATE, MOST, LEAST = 400, 5, 250_000, 4096, 128        # ms until the first picture has to be there, and each time as long again, as a busy laptop may never make it in the first ones; how often it is asked for again; µs that a picture may wait for its answer; the largest and the smallest side the chip takes
ANSWER, WAIT, UP = 60_000, 180, 8        # characters of an answer; seconds for a yes, as in the Line; seconds for her to be there
NEVER, BLIND = 'Mail, passwords, private pages and the world are never shown here', 'The laptop cannot tell what is private, so it shows nothing'
GONE, CUT, NONE, AWAY = 'This window is not here any more', 'This picture was ended at the laptop', 'The laptop gives no picture of this right now', 'Astrid does not answer right now'
HERE, READS = 'This waits at the laptop', 'At the laptop Astrid is not set to ask before each change. So from here she only reads and answers'
loop, now = GLib.MainLoop(), lambda: time.monotonic_ns() // 1000 + 7_200_000_000_000        # µs. 2000 hours more than the clock says: the encoders give back another time than they got when it is below 1000 hours
soon = lambda f, *a: GLib.idle_add(lambda: f(*a) and False, priority=GLib.PRIORITY_HIGH)        # on the one thread where everything here happens. The others only read and write
def fault(*what): print(*what, file=sys.stderr, flush=True)
def lines(s):
    with s, s.makefile('rb') as f: yield from f
def dial(path):
    s = socket.socket(socket.AF_UNIX)
    try: s.connect(path); return s
    except OSError: s.close(); raise


# ---- what is open, and what of it is not for outside

UNSEEN = re.compile('[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u202a-\u202e\u2028\u2029\u2060-\u206f\u3164\ufeff\uffa0\ufff0-\ufffb\U000e0000-\U000e0fff\x00-\x08\x0b-\x1f\x7f-\x9f]')
def flat(s): return re.sub(r'\s+', ' ', UNSEEN.sub('', str(s or ''))).strip()[:60]
def plain(s): return UNSEEN.sub(lambda m: f'\\u{ord(m[0]):04x}', s)        # a command as it is: what nobody can see is written out

TOKEN = re.compile(r'//[^\n]*|/\*.*?\*/|r(#*)"(.*?)"\1|"((?:[^"\\]|\\.)*)"|([{};\n])|([^\s{};"=]+=?)', re.S)
def private(path=RULES, found=None):
    """The engine's own rules for windows that are black in a shared picture: [(match, exclude)], each a list of {name: pattern}. What cannot be read raises an error."""
    found = [] if found is None else found; node, key, rule, deep = [], '', None, 0        # node: [(name or "", value)]
    with open(path) as f: text = f.read()
    for m in TOKEN.finditer(text):
        raw, string, mark, bare = m.groups()[1:]
        if string is not None and (rule or node[:1] == [('', 'include')]): string = json.loads(f'"{string}"', strict=False)        # nobody asks what the others say
        if bare and bare[-1] == '=': key = bare[:-1]; continue
        if (v := next((x for x in (raw, string, bare) if x is not None), None)) is not None: node.append((key, v)); key = ''
        if not mark: continue
        deep += (mark == '{') - (mark == '}'); what = node[0][1] if node else ''
        if mark == '{' and deep == 1 and what == 'window-rule': rule = {'match': [], 'exclude': [], 'block-out-from': []}
        elif rule and deep <= 1 + (mark == '{') and what in rule: rule[what].append(dict(node[1:]))
        elif deep == 0 and what == 'include':
            at = os.path.join(os.path.dirname(path), os.path.expanduser(node[-1][1]))
            if ('optional', 'true') not in node or os.path.lexists(at): private(at, found)        # a link that leads nowhere from here is a rule that nobody knows
        if rule and deep == 0: found += [(rule['match'], rule['exclude'])] * bool(rule['block-out-from']); rule = None
        node = []
    return found

def fits(rule, w):
    """What this does not know, such as "at the start", counts as true for a match and as false for an exception: rather one window too few in the list."""
    has = lambda p, other: all(re.search(v, w.get({'app-id': 'app_id', 'title': 'title'}[k]) or '') is not None if k in ('app-id', 'title') else other for k, v in p.items())
    try: return (not rule[0] or any(has(p, True) for p in rule[0])) and not any(has(p, False) for p in rule[1])
    except re.error: return True

windows, flares, rules, told, locked, door = {}, {}, [], None, False, None
def shown(w): return bool(rules) and w['app_id'] != 'astrid-home' and not any(fits(r, w) for r in rules)        # astrid-home: an outline of something that will come back
def called(w, known={}):
    """The name of the program, never the window's title: that would be the name of a letter or of a page. A sheet says no more than that it is one."""
    id = flat(w['app_id']); own = {'astrid-sheet': 'Sheet', 'astrid-piece': 'Piece', 'xdg-desktop-portal-gtk': 'Dialog'}
    if id not in known:
        try: known[id] = own.get(id) or flat(GioUnix.DesktopAppInfo.new(id + '.desktop').get_name())
        except TypeError: known[id] = re.sub(r'^\w+(\.[\w-]+)+\.(?=\w+$)', '', id) or 'A program'
    return known[id]

def tells():
    """The list, as soon as it is another one. A picture of what may no longer be seen ends here."""
    global told
    if not door: return
    l, names, first = [], collections.Counter(), {}
    for w in sorted(windows.values(), key=lambda w: w['id']):
        if not w['shown']: continue
        n = called(w); names[n] += 1; first.setdefault(w['workspace_id'], n); l.append((w, n if names[n] == 1 else f'{n} {names[n]}'))
    at = lambda w: flares.get(w['workspace_id'], {}); l.sort(key=lambda x: (at(x[0]).get('output') or '', at(x[0]).get('idx', 0), x[0]['id']))
    for g in list(guests.values()):
        if g.cast and not (rules if g.cast.what == 'all' else windows.get(g.cast.what, {}).get('shown')): g.stops(GONE if rules else BLIND)
    new = {'list': [{'id': w['id'], 'name': n, 'flare': flat(at(w).get('name')) or first.get(w['workspace_id'], '')} for w, n in l], 'says': NEVER if rules else BLIND, **({} if rules else {'blind': True})}
    if new != told: told = new; door.send(new)

def hears(name, e):
    """What the engine says about windows and Flares."""
    global rules
    if name == 'WindowsChanged': windows.clear(); windows.update((w['id'], w) for w in e['windows'])
    elif name == 'WindowOpenedOrChanged': windows[e['window']['id']] = e['window']
    elif name == 'WindowClosed': windows.pop(e['id'], None)
    elif name == 'WorkspacesChanged': flares.clear(); flares.update((f['id'], f) for f in e['workspaces'])
    elif name == 'ConfigLoaded':
        try: rules = private()
        except (OSError, ValueError, TypeError) as x: rules = []; fault('The rules cannot be read:', x)
    else: return
    for w in windows.values() if name != 'WindowOpenedOrChanged' else [e['window']]: w['shown'] = shown(w)
    tells()
def follows():
    """Ends when the engine does, and the eye with it."""
    try:
        s = dial(os.environ['NIRI_SOCKET']); s.sendall(b'"EventStream"\n')
        for l in lines(s): (name, e), = json.loads(l).items(); soon(hears, name, e)
    finally: soon(leave)
def niri(what):
    s = dial(os.environ['NIRI_SOCKET']); s.settimeout(3); s.sendall(json.dumps(what).encode() + b'\n'); return json.loads(next(lines(s)))['Ok'][what]
def call():
    """The engine is to connect to the door: a guest may work. This says nothing of who or where, and what comes of it the door sees by itself."""
    try:
        with dial(os.environ['NIRI_SOCKET']) as s: s.settimeout(3); s.sendall(b'{"Action":{"Field":{"what":"guest"}}}\n'); s.recv(999)
    except OSError: pass        # it hangs, or is gone


# ---- one guest's picture

class Cast:
    """Of one window, or of "all" that the screen with the keyboard shows. Two chains with a bridge: the last picture is kept in between, so that a new size and a new decoder get it at once though nothing changes."""
    def __init__(c, g, what): c.g, c.what, c.over, c.tries, c.new, c.last, c.a, c.b, c.kind, c.made, c.held, c.way, c.lock = g, what, False, 0, None, None, None, None, '', None, False, collections.deque(), threading.Lock()
    def start(c):
        c.session, c.heard, c.timer = None, [], GLib.timeout_add(FIRST * (c.tries + 1), c.missing); cursor = {'cursor-mode': GLib.Variant('u', 1)}
        on = lambda path, part, sign, f: c.heard.append(bus.signal_subscribe(MUTTER, MUTTER + part, sign, path, None, 0, lambda *a: f(*a[5].unpack())))
        try:
            c.session, = ask('/org/gnome/Mutter/ScreenCast', '', 'CreateSession', '(a{sv})', {})
            stream, = ask(c.session, '.Session', 'RecordMonitor', '(sa{sv})', niri('FocusedOutput')['name'], cursor) if c.what == 'all' else ask(c.session, '.Session', 'RecordWindow', '(a{sv})', cursor | {'window-id': GLib.Variant('t', c.what)})
            on(stream, '.Stream', 'PipeWireStreamAdded', c.takes); on(c.session, '.Session', 'Closed', c.ended); ask(c.session, '.Session', 'Start')
        except (GLib.Error, OSError, ValueError, KeyError, TypeError) as e: fault('No cast:', e); soon(c.g.stops, NONE)
    def missing(c):
        """A window that stands still: one time in five the engine draws its first picture before there is room for it, and forgets it. Also when something else failed before the first H.264."""
        c.timer = 0; c.tries += 1; c.shut()
        if c.tries <= TRIES: c.start()
        else: c.g.stops(NONE)
        return False

    def chain(c, text):
        p = Gst.parse_launch(text + ' ! appsink name=out emit-signals=true sync=false async=false max-buffers=1'); b = p.get_bus(); b.add_signal_watch(); b.connect('message::error', c.wrong); return p
    def takes(c, node):
        """That a cast ended is what the engine says (Closed). pipewiresrc can say so too, but it means every change of its buffers by it, a new size as well, and holds PipeWire's one thread for all casts while it says it."""
        c.a = c.chain(f'pipewiresrc path={node} stream-properties="p,node.name=astrid-eye" ! {TAKE}'); out = c.a.get_by_name('out'); out.set_property('drop', True); c.stop = threading.Event(); out.connect('new-sample', c.comes, c.stop); threading.Thread(target=runs, args=(c.a, c.stop), daemon=True).start()
    def comes(c, out, stop):
        with c.lock:
            if stop.is_set(): return Gst.FlowReturn.EOS
            c.new = out.emit('pull-sample')        # if there is no time for one, the next one takes its place
        soon(c.fresh); return Gst.FlowReturn.OK
    def fresh(c):
        s, c.new = c.new, None
        if c.over or not s: return
        b = s.get_buffer()
        if (kind := s.get_caps().to_string()) != c.kind:
            c.kind = kind; c.w, c.h = (int(re.search(n + r'=\(int\)(\d+)', kind)[1]) & ~1 for n in ('width', 'height'))
            c.caps = Gst.Caps.from_string(re.sub(r'(width|height)=\(int\)\d+', lambda m: f'{m[1]}=(int){c.w if m[1] == "width" else c.h}', kind.replace('XR24:', 'AR24:')))
        if m := GstVideo.buffer_get_video_meta(b): m.width, m.height = c.w, c.h
        c.last = b; c.fit(); c.push()

    def fit(c):
        """The second chain, anew when the window or the page has another size: as large as the page can show, in the window's own shape, and never larger than the window."""
        k = min(1, *(min(MOST, max(LEAST, most)) / n for n, most in zip((c.w, c.h), c.g.size or (MOST, MOST)))); size = tuple(max(2, int(n * k)) & ~1 for n in (c.w, c.h))
        if (c.kind, size) == c.made: return False
        c.made = c.kind, size; c.close(c.b); c.b = c.chain('appsrc name=in is-live=true format=time max-buffers=1 leaky-type=downstream ! ' + MAKE.replace('SIZE', f',width={size[0]},height={size[1]},pixel-aspect-ratio=1/1' if k < 1 else '') + ' ! video/x-h264,stream-format=byte-stream,alignment=au')
        c.b.get_by_name('in').set_property('caps', c.caps); c.b.get_by_name('out').connect('new-sample', c.done); c.b.set_state(Gst.State.PLAYING); return True
    def whole(c):
        """The page begins anew: a whole picture, and what was on its way does not count."""
        c.way.clear()
        if c.last and not c.fit(): c.b.get_by_name('enc').get_static_pad('src').send_event(GstVideo.video_event_new_upstream_force_key_unit(Gst.CLOCK_TIME_NONE, True, 1))
        c.push()
    def push(c):
        """Before H.264 is where pictures are left out when the page is slow. Afterwards each one is needed for the next."""
        c.held = bool(c.way) and now() - c.way[0] > LATE
        if c.held or not c.last: return
        b = c.last.copy_region(Gst.BufferCopyFlags.FLAGS | Gst.BufferCopyFlags.META | Gst.BufferCopyFlags.MEMORY, 0, c.last.get_size()); Gst.Buffer.add_parent_buffer_meta(b, c.last); b.pts, b.dts, b.duration = now() * 1000, Gst.CLOCK_TIME_NONE, Gst.CLOCK_TIME_NONE; c.b.get_by_name('in').emit('push-buffer', b)        # its parent goes with it, or the engine would draw the next picture into this one while the chip reads it
    def done(c, out):
        b = out.emit('pull-sample').get_buffer(); t = b.pts // 1000; c.way.append(t)
        door.put({'guest': c.g.id, 'picture': 9 + b.get_size()}, bytes([not b.has_flags(Gst.BufferFlags.DELTA_UNIT)]) + t.to_bytes(8, 'big') + b.extract_dup(0, b.get_size()), c); c.timer and soon(c.came); return Gst.FlowReturn.OK
    def came(c):
        if c.timer: GLib.source_remove(c.timer); c.timer = 0        # not sooner: whatever fails on the way to the first H.264 is asked for again, and in the end said
    def got(c, t):
        while c.way and c.way[0] <= t: c.way.popleft()
        if c.held: c.push()

    def close(c, p):
        if p: p.get_bus().remove_signal_watch(); p.set_state(Gst.State.NULL)
    def shut(c):
        if c.timer: GLib.source_remove(c.timer)
        for h in c.heard: bus.signal_unsubscribe(h)
        c.close(c.b)
        if c.a:
            with c.lock: c.new = c.last = None; c.stop.set()        # a picture that is let go after its chain is a fault in pipewiresrc that ends the whole program
            c.a.get_bus().remove_signal_watch()
        c.a = c.b = c.made = None; c.kind, c.timer, c.heard = '', 0, []
        if c.session: bus.call(MUTTER, c.session, MUTTER + '.Session', 'Stop', None, None, Gio.DBusCallFlags.NO_AUTO_START, 3000, None, None)
        c.session = None
    def ended(c):
        """The engine says so, and not because of us: Escape held, somebody took the picture away, or PipeWire is gone. It is never asked for again by itself. That a window closed may be heard a moment later on another way."""
        c.over = True; c.shut(); GLib.timeout_add(200, lambda: c.g.cast is c and c.g.stops(GONE if c.what != 'all' and c.what not in windows else CUT) and False)
    def wrong(c, bus, m):
        """Before the first picture missing() asks again. Later this is often how an end is heard first, from who joins the two chains, and the engine's own word comes right behind it."""
        fault('No picture:', *(str(x)[:300] for x in m.parse_error())); c.timer or GLib.timeout_add(200, lambda: not c.over and c.g.stops(NONE) and False)
def runs(p, stop):
    """The first chain, on a thread of its own: it stands until the engine and PipeWire have found each other, and that must not hold up the others."""
    p.set_state(Gst.State.PLAYING); stop.wait(); p.set_state(Gst.State.NULL)
def ask(path, part, what, kind='()', *a): return bus.call_sync(MUTTER, path, MUTTER + part, what, GLib.Variant(kind, a), None, Gio.DBusCallFlags.NO_AUTO_START, 3000, None).unpack()

def intel():
    """The large chip sleeps, and nothing here wakes it. The unit lets this program see one chip only."""
    try:
        with open(CHIP) as f: return f.read().strip() == INTEL
    except OSError: return False

guests = {}
class Guest:
    def __init__(g, id): g.id, g.size, g.cast, g.chat = id, None, None, None
    def say(g, **k): door.send({'guest': g.id} | k)
    def stops(g, says=None):
        c, g.cast = g.cast, None
        if c and not c.over: c.over = True; c.shut()
        if says: g.say(state='waits', says=says)
    def wish(g, what, size):
        g.size = size
        if g.cast and g.cast.what == what and not g.cast.over: return g.cast.whole()
        g.stops()
        if what is None: return
        if not rules: g.say(state='waits', says=BLIND)
        elif what != 'all' and not (what in windows and windows[what]['shown']): g.say(state='waits', says=GONE)        # word for word the same, whether it is private or was never there
        elif not intel(): g.say(state='waits', says=NONE)
        else: g.cast = Cast(g, what); g.cast.start()
    def leaves(g): g.stops(); g.chat and g.chat.stop()


# ---- Astrid, for a guest who may ask

class Astrid:
    """The same program between here and her as the Line has. It is there while somebody asks."""
    def __init__(a):
        a.up, a.waits, a.calls, a.count = False, [], {}, 0; a.p = subprocess.Popen([PIPE], stdin=subprocess.PIPE, stdout=subprocess.PIPE); threading.Thread(target=a.reads, daemon=True).start()
        GLib.timeout_add_seconds(UP, lambda: not a.up and a.off() and False)
    def reads(a):
        for l in a.p.stdout: soon(a.hears, json.loads(l))
        soon(a.off)
    def off(a): a.up = False; a.waits.clear(); a.calls.clear(); [g.chat.done(AWAY) for g in guests.values() if g.chat and g.chat.busy]
    def call(a, method, args, then=lambda result, error: None):
        a.count += 1; a.calls[a.count] = then; l = json.dumps({'id': a.count, 'method': method, 'args': args}).encode() + b'\n'
        if a.up: a.write(l)
        else: a.waits.append(l)
    def write(a, l):
        try: a.p.stdin.write(l); a.p.stdin.flush()
        except OSError: a.off()
    def hears(a, m):
        if 'id' in m: a.calls.pop(m['id'], lambda *_: None)(m.get('result'), m.get('error'))
        elif m.get('up'): a.up = True; l, a.waits = a.waits, []; [a.write(x) for x in l]
        elif 'up' in m: a.off()
        elif m.get('event') == 'astrid:settings': [g.chat.check() for g in guests.values() if g.chat and g.chat.asks]
        elif d := m.get('data'): [g.chat.hears(m['event'], d) for g in guests.values() if g.chat and g.chat.id == d.get('session')]
astrid = None

class Chat:
    """A chat of this visit alone. Who may only ask gets answers and no changes ("plan" is her way that reads and asks nothing). Who may also work is asked before each change, if she is set to ask."""
    def __init__(c, g): c.g, c.id, c.busy, c.asks, c.text, c.gap, c.timer, c.open, c.root = g, f'guest-{secrets.token_hex(6)}', False, False, '', False, 0, None, None
    def ask(c, words, work):
        global astrid
        if c.busy: return c.g.say(says='She is still answering. Ask again when she is done')
        if not astrid or astrid.p.poll() is not None: astrid = Astrid()
        c.busy, c.asks, c.text, c.gap = True, False, '', False; astrid.call('SetSessionWorkspace', [c.id, os.path.expanduser('~/Astrid')])
        if work: astrid.call('GetMode', [], lambda mode, error: c.send(words, mode == 'ask', error, READS))
        else: c.send(words, False)
    def send(c, words, asks, error=None, says=''):
        if not c.busy: return
        if error: return c.done(AWAY)
        c.asks = asks; asks or says and c.g.say(says=says); failed = lambda _, error: error and c.done(AWAY)
        astrid.call(*(('SendMessage', [c.id, words]) if asks else ('SendAlone', [c.id, words, 'plan'])), failed)
    def check(c): astrid.call('GetMode', [], lambda mode, error: c.busy and c.asks and mode != 'ask' and (c.stop(), c.done(READS)))        # somebody changed it at the laptop while she works
    def stop(c):
        if c.busy: astrid.call('CancelRun', [c.id])
        c.closes(); c.hush()
    def done(c, says=''):
        c.busy = c.asks = False; c.hush(); c.closes(); c.answers()
        if says: c.g.say(says=says)
    def answers(c):
        if c.timer: GLib.source_remove(c.timer); c.timer = 0
        c.g.say(answer=c.text if len(c.text) <= ANSWER else '…' + c.text[-ANSWER:], more=c.busy)
    def later(c): c.timer = 0; c.answers(); return False
    def closes(c):
        if c.open: GLib.source_remove(c.open[2]); c.open = None; c.g.say(question=None)
    def answer(c, id, yes):
        if c.open and c.open[0] == id: nonce = c.open[1]; c.closes(); astrid.call('AnswerApproval', [c.id, yes, nonce])
    def late(c): c.open and c.answer(c.open[0], False); return False
    def hears(c, name, d):
        if not c.busy: return
        if name == 'chat:delta': c.text += '\n\n' * bool(c.gap and c.text) + str(d.get('text', '')); c.gap = False; c.timer = c.timer or GLib.timeout_add(100, c.later)
        elif name == 'chat:tool': c.gap = True; c.root or c.watches()
        elif name == 'chat:approve':
            c.closes(); words = question(d); id = secrets.token_hex(8)
            if not c.asks: astrid.call('AnswerApproval', [c.id, False, d.get('nonce')])
            elif len(words) > 8000: c.g.say(says=HERE)        # nobody says yes to what this page cannot show as a whole
            else: c.open = id, d.get('nonce'), GLib.timeout_add_seconds(WAIT, c.late); c.g.say(question={'id': id, 'words': words})
        elif name == 'chat:approve-resolved': c.closes()
        elif name == 'chat:error': c.g.say(says=flat(d.get('error')) or AWAY)
        elif name == 'chat:done': c.done()
    def watches(c):
        """While a command of hers runs: whether root's helper asks something. Its yes is Super+Y, held at the laptop, and nothing here can answer it."""
        try: c.root = dial(ROOT); c.root.sendall(b'{"do":"watch"}\n'); threading.Thread(target=c.waits, args=(c.root,), daemon=True).start()
        except OSError: c.root = None
    def waits(c, s):
        try:
            for l in lines(s): json.loads(l).get('pending') and soon(lambda: c.root is s and c.g.say(says=HERE))
        except (OSError, ValueError): pass
    def hush(c):
        s, c.root = c.root, None
        try: s and s.shutdown(socket.SHUT_RDWR)
        except OSError: pass
def question(d):
    """What it is for, why she asks, and then the command, exactly."""
    try: a = json.loads(d['args'])
    except (ValueError, KeyError, TypeError): a = {}
    a = a if type(a) is dict else {}; return '\n'.join(plain(str(x)) for x in (a.get('description'), d.get('why'), a.get('command') or d.get('args')) if x)


# ---- the door

class Door:
    """Two threads read and write, so that a door that hangs holds up nothing here."""
    def __init__(d, s): d.s, d.q = s, queue.SimpleQueue(); [threading.Thread(target=f, daemon=True).start() for f in (d.reads, d.writes)]; d.send({'do': 'eye'})
    def put(d, m, data=b'', cast=None): d.q.put((json.dumps(m).encode() + b'\n' + data, cast))
    send = put
    def writes(d):
        try:
            while True:
                data, cast = d.q.get()
                if not (cast and cast.over): d.s.sendall(data)        # a picture that nobody wants any more stays here
        except OSError: soon(leave)
    def reads(d):
        try:
            for l in lines(d.s): soon(orders, json.loads(l))
        except (OSError, ValueError) as e: fault('The door:', e)
        soon(leave)

def orders(m):
    if m.get('end') is True: return leave()
    if m.get('hand') is True: return threading.Thread(target=call, daemon=True).start()
    if type(m.get('lost')) is str: return threading.Thread(target=lost, args=(m['lost'],), daemon=True).start()
    id = m.get('guest')
    if type(id) is not str or not id or left: return
    if m.get('gone'): g = guests.pop(id, None); return g and g.leaves()
    g = guests.get(id) or guests.setdefault(id, Guest(id)); c = g.chat
    if 'look' in m:
        what, size = m['look'], m.get('size')
        if (what is None or what == 'all' or type(what) is int) and (size is None or type(size) is list and len(size) == 2 and all(type(n) is int and n > 0 for n in size)): g.wish(what, size)
    elif type(m.get('got')) is int: g.cast and g.cast.got(m['got'])
    elif type(m.get('ask')) is str and locked: g.say(says=AWAY)
    elif type(m.get('ask')) is str: g.chat = c or Chat(g); g.chat.ask(m['ask'][:4000], m.get('work') is True)
    elif type(q := m.get('yes', m.get('no'))) is str: c and c.answer(q, 'yes' in m)
    else: g.say(says='This does not exist from outside')
def lost(device):
    """Somebody lost a device and said so on the page of another one. Root strikes it from the list, and needs no yes as that only takes away."""
    try: s = dial(ROOT); s.settimeout(10); s.sendall(json.dumps({'do': 'propose', 'action': 'let-go', 'args': {'id': device}}).encode() + b'\n'); m = json.loads(next(lines(s))); 'error' in m and fault('Root:', m['error'])
    except (OSError, ValueError, StopIteration) as e: fault('Root:', e)

def lock(*a):
    """Written by the lock screen. This is for the words, and so that Astrid does not work on behind it."""
    global locked
    try:
        with open(RUN + '/astrid-locked') as f: on = bool(f.read().strip())
    except FileNotFoundError: on = False
    was, locked = locked, on
    if on and not was:
        door.send({'locked': True})
        for g in guests.values():
            if g.chat: g.chat.stop(); g.chat = None

left = False
def leave():
    """The last guest is gone, the door is, or the engine. What she still does for a guest ends first."""
    global left
    if left: return
    left = True; [g.leaves() for g in guests.values()]; guests.clear(); wait = [40]
    GLib.timeout_add(50, lambda: wait.append(wait.pop() - 1) or bool(astrid and astrid.up and astrid.calls and wait[0]) or loop.quit())

if __name__ == '__main__':
    while True:        # while the file is there, astrid-guest.path would start this again and again
        try: s = dial(DOOR + '/door.sock'); break
        except OSError: time.sleep(1); os.path.exists(DOOR + '/look') or sys.exit()
    Gst.init(None); bus = Gio.bus_get_sync(Gio.BusType.SESSION); hears('ConfigLoaded', None); hears('WorkspacesChanged', {'workspaces': niri('Workspaces')}); hears('WindowsChanged', {'windows': niri('Windows')})
    door = Door(s); watch = Gio.File.new_for_path(RUN + '/astrid-locked').monitor_file(0); watch.connect('changed', lock); lock(); tells()        # in this order: behind the lock no name goes out
    GLib.timeout_add(1000, lambda: door.send({'here': True}) or True); threading.Thread(target=follows, daemon=True).start()
    GLibUnix.signal_add(GLib.PRIORITY_HIGH, signal.SIGTERM, leave); GLib.timeout_add_seconds(30, lambda: bool(guests) or leave()); loop.run()
    if astrid: astrid.p.stdin.close()
    os._exit(0)        # the threads wait for a door that may be gone
