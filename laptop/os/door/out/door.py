#!/usr/bin/python3 -I
"""The door: one page for the person's own devices, and the one place that decides who may look through it, and who may work there. It hands pictures and lines between that page and the eye, keys from the page to the engine, and keeps none.

astrid-door.socket starts it as a user of its own, and it ends by itself when nobody is there. It has no network, only the sockets in /run/astrid/door:
  page.sock   root only: `tailscale serve` hands over whoever calls, and says from which address. Who that is, Tailscale tells (whose), never a name in a header
  door.sock   group wheel: the shell, the lock screen, the eye (astrid-guest.service) and rootd. One JSON object a line, an answer to each: {"ok":true} or {"error":WORDS}
  hand.sock   group wheel: the window engine alone (niri.service), which connects when the eye calls it. What a guest types goes there and nowhere else

Nobody gets a picture before all of this is true: the machine belongs to the account of this laptop (whose), somebody let it in at the laptop (let_in), it has shown finger or face on this very
connection (proven), and the laptop shows that it is there (rule). Connection gone, everything gone: there are no cookies.
Keys and pointer go in only while besides all that root's list says so for this device, a picture of the thing goes out, no other device works, and the engine takes them. All of it is looked at again for every
single key. A real hand at the laptop comes first, and that is the engine's work, as is where a key may arrive.

While the laptop is locked every visit is over, but for one device, if the person left the laptop open for it (left.json, root's, see opened). That visit is one behind the lock from its proof on: it sees only what
was left open, asks Astrid nothing, and only the lock screen's "seen" counts for it. It ends with the file.

There is one more kind of visit, for a device that got lost, also while the laptop is locked. It begins with the same proof ("away"), knows the names of the other devices and can only put out: no picture, no list
of windows and no Astrid, whether the laptop is unlocked meanwhile or not. It is over with what it did, after 2 minutes, and by all that ends the others, except the lock.
Whoever puts somebody out, from whichever visit, the laptop says so for some seconds and the journal keeps it, also when that visit is over in the same moment (did).

The page       door →  {"hello":WORDS,"step":"ask|asks|unlock|come|rest","n":CHALLENGE,"name","user","passkey"?,"digits"?,"left"?}: what this device can do next, again at each change
                       "open":true in it: the laptop is locked, and left open for this device
                       {"state":"waits|looks|locked|out|left","says"}    {"says":WORDS}: one sentence, nothing else changed    {"may":["ask","work"],"devices":[{"id","name"}]}: again when it changes    {"pong":N}
                       {"hands":"works|waits|no","says","letters"?}: whether its keys go in, and why not. "no" once at each end. letters: all that the laptop's keyboard can type
                       {"state":"away","n","may":[],"devices"}: in, and only to put out
                       {"list":[{"id","name","flare"}],"says","all"?}: "all":false, there is only this one window    {"none":WORDS}: why there is no picture    {"answer":WORDS,"more":bool}    {"question":{"id","words"}|null}
                       a picture is binary: 1 byte (1 = whole), 8 bytes time, then H.264 as it comes (Annex B)
               page →  one word at a time, see WORDS. Those of a guest's hand (HANDS) go on to the engine, or without an answer nowhere
The laptop     {"do":"seen","id"}            only astrid-shell and astrid-lock, every 2 s for each "id" in who.json. Holds 5 s, for this visit alone. The lock screen says it only while it is locked, and that ends the visit, unless it can only put out
                                            For a visit behind the lock only the lock screen's word counts, and ends nothing
               {"do":"locks"}                only astrid-shell: in a minute
               {"do":"end","id":ID|"all"}    puts out
               {"do":"asks"}                 only root: {"id","name","account","digits","passkey","key","since","until"}, who asks to be let in. {"do":"no","id"}: refused at the laptop
The eye        {"do":"eye"}, then lines both ways. "guest" is the "id" in who.json
               door →  {"guest","look":ID|"all"|null,"size":[W,H]|null}: all it wants now, and its next picture is a whole one    {"guest","got":TIME}    {"guest","ask":WORDS,"work":bool}    {"guest","yes":Q}
                       {"guest","no":Q}    {"guest","gone":true}    {"lost":DEVICE}: tell rootd, let-go    {"hand":true}: call the engine    {"end":true}
               eye →   {"list":[…],"says","blind"?}: "blind":true, it cannot tell what is private    {"guest","picture":N} and N bytes behind it    {"guest","state":"waits","says"}: no picture    {"guest", and "says" or "answer" and "more" or "question"}    {"locked":true}    {"here":true} each second: without a word for 2 seconds the picture may stand still, and keys wait
The engine     each line with "t", the milliseconds of CLOCK_MONOTONIC when it was read from the page: the engine throws away what is old, and "t" of a "guest" stands in every answer about it. "wheel" is how far the page shall go, as a part of the picture
               door →  {"guest":{"device":ID,"name","window":ID|"all"}|null}: this one works, there; nobody    and the words in HANDS as they came
               engine → {"letters":WORDS} first, and when the keyboard changes    {"state":"works|no"}    {"state":"waits","why":"busy|question|other|private"}    {"refused":"question|private"}: one click
who.json       {"who":[{"id","name","does":"looks|works|asks|lists|puts|empties","thing","since","device"}],"asks":{"id","name","digits","until"}|null}. "puts" and "empties" stand beside what the same visit looks at, or alone
look           an empty file, there while a guest who is seen at the laptop is in: it starts the eye"""
import asyncio, base64, collections, contextlib, gzip, hashlib, ipaddress, json, os, re, secrets, signal, socket, struct, subprocess, time
from types import SimpleNamespace

RUN, OUT, SHUT, GUESTS, KEPT, HELPER, LEFT = '/run/astrid/door', '/run/astrid/out', '/etc/astrid/nobody', '/home/.astrid-guests/guests.json', '/home/.astrid-door/kept.json', '/run/astrid/root.sock', '/run/astrid-root/left.json'
TAILSCALE, PROC, FONTS, ROOT = '/run/tailscale/tailscaled.sock', '/proc', '/usr/share/fonts/astrid', 0
SEEN, LINE, REST, WARN, TAKES, HELPS = 5, 20, 1800, 60, 120, 10        # seconds: one "seen" holds; without a word from the page; without a touch there; so long before that it says so; a visit that only puts out; root has to have done it
TOLD, AGAIN = 5, 60        # so long the laptop says who put somebody out; so often root is begun once more for what it did not do
ASKING, NOS, STRANGE, UNUSED = 300, 600, 900, 90 * 86400        # a device asks to be let in, and has to be unlocked for; not heard after three times no; a page on which nobody does anything; a device that did not come
EMPTY, MANY, PAGES = 30, 32, 4        # seconds until this ends when nobody is there; connections in all; pages of one device
LONG, FULL = 16384, 4 << 20        # bytes in a message of the page; bytes that may wait for it
FRESH, LONGEST = 15, 12 * 3600        # root touches left.json each second, and older than this it does not count; nothing is left open for longer
ANSWERS, CALLS, HANGS, STILL, QUIET = 2, 5, 65536, 1.25, 2        # seconds in which the engine takes a guest or not; so often it is called; bytes that may wait for it; a round of this program that takes longer: it stood still; the eye without a word
GONE = 15        # seconds in which neither the desktop nor the lock said that this visit stands on the screen: the person signed out
LATE = 'The laptop was not unlocked in 5 minutes. Ask again, then unlock it with the password'
NOT_SEEN, OUTSIDE = 'The laptop cannot show that you are here, so there is no picture', 'Everybody is out. Nobody gets in until somebody at the laptop says so'
LOCKED, NOBODY = 'The laptop is locked. It locks 10 minutes after the last key typed there, and shows nothing until somebody unlocks it', 'Nobody is signed in at the laptop. It shows nothing until somebody signs in there'
OVER, CLOSED = 'The laptop is not left open any more. Only somebody at the laptop can leave it open again', 'The window that was left open is closed. The laptop shows nothing until somebody unlocks it'
NO_KEYS, NO_EYE, HERE, HANDS = 'The laptop does not take keys right now. You can look', 'The picture stands still. Your keys wait', 'This waits at the laptop', ('key', 'text', 'at', 'button', 'wheel', 'held')
WHY = {'busy': 'Somebody is at the laptop. Your keys wait', 'question': 'The laptop is asking something. Your keys wait until that is answered there', 'other': 'Another window is in front there. ', 'private': 'This window is never shown here, so no key goes there'}
now = time.monotonic; un = lambda s: base64.urlsafe_b64decode(s + '=' * (-len(s) % 4)); b64 = lambda b: base64.urlsafe_b64encode(b).decode().rstrip('=')
def clock(t): time.tzset(); return time.strftime('%-I:%M %p', time.localtime(t))
def short(s): return ''.join(c for c in str(s) if c.isprintable()).strip()[:24]

class No(Exception):
    """Refused, and why, for the person."""
    def __init__(s, says, code=403, step='ask'): super().__init__(says); s.code, s.step = code, step


# ---- who calls, and who may

async def tailscale(path):
    r, w = await asyncio.open_unix_connection(TAILSCALE)
    try: w.write(f'GET /localapi/v0/{path} HTTP/1.0\r\nHost: local-tailscaled.sock\r\n\r\n'.encode()); head, _, body = (await r.read()).partition(b'\r\n\r\n')
    finally: w.close()
    code = head.split()[1]
    if code not in (b'200', b'404'): raise ValueError(code)
    return json.loads(body) if code == b'200' else None

async def whose(h):
    """The device that calls. Its id is Tailscale's own for that machine: nobody can choose or change it, as they can its name. From the open internet there is not even a reason."""
    try: at = str(ipaddress.ip_address(h.get('x-forwarded-for', '')))
    except ValueError: raise No('', 404) from None
    if 'tailscale-funnel-request' in h: raise No('', 404)
    try:
        async with asyncio.timeout(3): me, it = (await tailscale('status?peers=false'))['Self'], await tailscale('whois?addr=' + at)
        if not it: raise No('', 404)
        node = it['Node']
        if node.get('Tags'): raise No('This machine belongs to no account, so there is no page for it', 404)
        if node['User'] != me['UserID'] or me.get('Tags'): raise No('This laptop belongs to another Tailscale account. If it is yours, sign in to the Tailscale app on this device with the same account')
        if node['StableID'] == me['ID']: raise No('This is the laptop itself. Open this page on another device of yours')
        return SimpleNamespace(id=str(node['StableID']), name=short(node['Name'].split('.')[0]) or 'A device', account=str(it['UserProfile']['LoginName'])[:200], host=me['DNSName'].rstrip('.'))
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError): raise No('The laptop cannot tell who you are right now. Try again in a moment', 503) from None

guests, stamp, KINDS = {}, None, dict(id=str, name=str, passkey=str, key=str, since=int, counts=bool, ask=bool, work=bool)
def read():
    """Who was let in. Root writes the file. If anything in it is not as it should be, nobody comes in."""
    global guests, stamp
    try:
        s = os.stat(GUESTS); was, stamp = stamp, (s.st_ino, s.st_mtime_ns, s.st_size)
        if was == stamp: return
        with open(GUESTS) as f: l = json.load(f)
        if not all(type(k[n]) is t for k in l for n, t in KINDS.items()): raise ValueError
        guests = {k['id']: k for k in l}
    except (OSError, ValueError, KeyError, TypeError): guests = {}

past = None        # the file whose window is closed: it is not offered again
def opened():
    """What root left open behind the lock, or None. Anything that is not as it should be, late, or too long ago means that nothing is."""
    try:
        with open(LEFT) as f: d, t = json.load(f), time.time(); age = t - os.fstat(f.fileno()).st_mtime
        if all(type(d[n]) is k for n, k in dict(id=str, name=str, thing=str, work=bool, since=int, until=int).items()) and (d['window'] == 'all' or count(d['window'])) and -2 <= age <= FRESH and d['since'] <= t < d['until'] <= d['since'] + LONGEST and d['since'] != past: return d
    except (OSError, ValueError, KeyError, TypeError): pass

used, lost, saved = {}, {}, {}        # {device: when}: last here; given up on the page of another device, and there it is when that one had been let in: a clock can be wrong, but this stays the same; what of that is on the disk
def put(path, o):
    with open(path + '.new', 'w') as f: json.dump(o, f); f.flush(); os.fsync(f.fileno())        # only this tells of a full disk
    os.rename(path + '.new', path)
def keep(): put(KEPT, {'used': used, 'lost': lost, 'past': past}); saved.update(lost)
async def strikes(id):
    """Root takes a device off its list, without a yes, as that only takes away. True if it says that this is done."""
    try:
        async with asyncio.timeout(HELPS):
            r, w = await asyncio.open_unix_connection(HELPER)
            try: w.write(json.dumps({'do': 'propose', 'action': 'let-go', 'args': {'id': id}}).encode() + b'\n'); return json.loads(await r.readline()).get('code') == 0
            finally: w.close()
    except (OSError, ValueError): return False

def let_in(id):
    k, t = guests.get(id), time.time()
    if not k or lost.get(id) == k['since'] or not k['counts'] and t - k['since'] > ASKING: raise No('This device is not let in yet')
    if not k['counts']: raise No('Unlock the laptop with the password first. Then this device counts', step='unlock')
    if t - max(k['since'], used.get(id, 0)) > UNUSED: raise No('This device was not here for 90 days. Ask to be let in again')
    return k

CURVE, RSA = bytes.fromhex('3059301306072a8648ce3d020106082a8648ce3d03010703420004'), bytes.fromhex('300d06092a864886f70d0101010500')
def is_key(k): return len(k) == 91 and k.startswith(CURVE) or len(k) in (294, 422, 550) and k[4:19] == RSA
def proven(g, p):
    """The one check of a proof. The challenge counts once, whatever comes of it."""
    n, g.n = g.n, b64(secrets.token_bytes(32)); k = let_in(g.device.id)
    if p['id'] != k['passkey']: raise No('This passkey belongs to another device')
    try: data, client, sign, key = un(p['data']), un(p['client']), un(p['sign']), un(k['key']); c = json.loads(client); what, challenge, origin, flags = c['type'], c['challenge'], c['origin'], data[32]
    except (ValueError, KeyError, TypeError, IndexError, RecursionError): raise No('The proof is wrong') from None
    if what != 'webauthn.get' or challenge != n: raise No('This proof belongs to another visit')
    if origin != 'https://' + g.device.host or c.get('crossOrigin') or data[:32] != hashlib.sha256(g.device.host.encode()).digest(): raise No('This proof belongs to another page')
    if flags & 5 != 5: raise No('Without finger or face nobody comes in')        # 1: somebody was there, 4: and it was you
    files = [os.memfd_create(n) for n in ('key', 'sign')]        # openssl reads files. These are only in memory
    try:
        for f, d in zip(files, (key, sign)): os.write(f, d)
        ok = is_key(key) and subprocess.run(['/usr/bin/openssl', 'dgst', '-sha256', '-keyform', 'DER', '-verify', f'/dev/fd/{files[0]}', '-signature', f'/dev/fd/{files[1]}'], input=data + hashlib.sha256(client).digest(), pass_fds=files, capture_output=True, timeout=5).returncode == 0
    except (OSError, subprocess.SubprocessError): ok = False
    finally: [os.close(f) for f in files]
    if not ok: raise No('The proof is wrong')
    return k


# ---- a page that is open, and the visit on it

worker = hand = letters = called_ = None; reach, turn, calm, begun, spoke = False, 0, 0, 0, 0        # who works; the engine, and what its keyboard has: before it said that, nothing is offered; when the eye was begun to call it. reach: there is a hand.sock. turn: the last round of this program. calm: until then all that came is from before. begun: "t" of the present guest. spoke: when the eye said something last
pages, asks, eye, nos, windows, late = {}, None, None, collections.defaultdict(lambda: [0, 0]), {'list': [], 'says': '', 'blind': True}, {}        # nos: {device: [how many, counted until]}. late: {device: until when it waits for the password}
def rests(id): n, until = nos[id]; return n >= 3 and until > now()
def visitors(): return [g for g in pages.values() if g.id]
def line(w, **k): w.is_closing() or w.write(json.dumps(k).encode() + b'\n')
def tell_eye(g, **k): eye and line(eye, guest=g.id, **k)
def ms(): return int(now() * 1000)
def tell_hand(t=None, **k):
    """To the engine. When it takes nothing any more, it hangs."""
    if hand: line(hand, **k, t=t or ms()); hand.transport.get_write_buffer_size() > HANGS and hangs()
def hangs():
    """The engine is gone or does not answer. What it held down for a guest it lets go by itself, and the eye calls it again."""
    global hand, letters
    w, hand, letters = hand, None, None; w.transport.abort(); worker and worker.lets(NO_KEYS)
def writes(d): print(json.dumps({k: d[k] for k in ('name', 'does', 'thing', 'since')} | {'until': int(time.time())}), flush=True)        # one line in the system's journal
def starts(work): t = asyncio.Task(work, loop=asyncio.get_running_loop(), eager_start=True); deeds.add(t); t.add_done_callback(deeds.discard)        # at once, before the next word of the page is heard: that may end the visit
did = []        # what visits have put out a moment ago, and it is said whether they go on or not
def who(before=[None]):
    d = {'who': [{'id': g.id, 'name': g.name, 'does': g.does, 'thing': g.thing, 'since': g.since, 'device': g.device.id} for g in visitors() if g.on or all(d['id'] != g.id for d in did)] + did, 'asks': asks and {k: asks[k] for k in ('id', 'name', 'digits', 'until')}}
    if d != before[0]: put(RUN + '/who.json', d); before[0] = d
def drop_asks(): global asks; asks = None; who()

class Page:
    def __init__(g, w, device): g.w, g.device, g.n, g.heard, g.purse, g.paid, g.step = w, device, b64(secrets.token_bytes(32)), now(), 400, now(), None; g.empty()
    def empty(g): g.id = g.look = g.size = g.on = g.away = g.doing = g.behind = g.hands = g.may = None; g.still = False; g.does, g.thing, g.since, g.told, g.warned, g.need, g.shown, g.seen, g.touched = 'looks', '', 0, False, False, True, False, 0, now()        # behind: the file, if this is a visit behind the lock. shown: a picture of what it looks at has gone out
    def send(g, data, kind=1):
        n = len(data)
        if g.w.is_closing(): return
        if g.w.transport.get_write_buffer_size() > FULL: return g.w.transport.abort()        # it takes nothing any more
        g.w.write(bytes([128 | kind]) + (bytes([n]) if n < 126 else b'\x7e' + struct.pack('>H', n) if n < 65536 else b'\x7f' + struct.pack('>Q', n)) + data)
    def say(g, **k): g.send(json.dumps(k).encode())
    def close(g, code): g.send(struct.pack('>H', code), 8); g.w.close()
    def pays(g, much):
        """A page may say two hundred things a second, and some of them count as many. A picture is one, and so is each step of a finger."""
        t = now(); g.purse = min(400, g.purse + (t - g.paid) * 200) - much; g.paid = t; return g.purse >= 0

    def hello(g, again=True):
        """What this device can do next, before somebody has shown who holds it."""
        id, more = g.device.id, {}
        try: more['passkey'] = let_in(id)['passkey']; step, says = 'come', 'Show that it is you'
        except No as e: step, says = e.step, str(e)
        if asks and asks['id'] == id: step, says, more = 'asks', 'Say yes at the laptop, if it shows the same figures', {'digits': asks['digits']}
        elif step == 'ask' and rests(id): step, says = 'rest', 'The laptop said no three times. You can ask again in ten minutes'
        elif step == 'ask' and time.time() >= late.get(id, 1e12): says = LATE
        elif step != 'unlock': late.pop(id, None)        # in, asking anew, or put out before that
        if step == 'unlock': late[id] = guests[id]['since'] + ASKING
        if step == 'come' and (o := opened()) and o['id'] == id: says, more['open'] = f'The laptop is left open for you until {clock(o["until"])}', True
        if (new := (step, says, more)) == g.step and not again: return
        if step == 'asks': more = more | {'left': int(asks['until'] - time.time())}
        g.step = new; g.say(hello=says, step=step, n=g.n, name=g.device.name, user=b64(hashlib.sha256(id.encode()).digest()[:16]), **more)

    def comes(g, k, away=False):
        for o in visitors():
            if o.device.id == g.device.id: o.ends('out', 'This device came in again on another page')
        g.empty(); g.id, g.name, g.k = secrets.token_hex(4), short(k['name']), k; used[g.device.id] = int(time.time())
        with contextlib.suppress(OSError): keep()        # a full disk keeps nobody out
        if away: g.away = now(); g.turns('lists', ''); return g.rights(state='away', n=g.n)
        if (o := opened()) and o['id'] == g.device.id: g.behind = o
        g.turns('looks', ''); g.say(state='waits', says='', n=g.n); g.rights()
    def works(g): return g.k['work'] and (not g.behind or g.behind['work'])
    def mays(g): return ['ask'] * (g.k['ask'] and not g.away and not g.behind) + ['work'] * bool(g.on and g.works() and letters is not None)
    def rights(g, **more): g.may = g.mays(); g.say(may=g.may, devices=[{'id': i, 'name': short(k['name'])} for i, k in guests.items() if i != g.device.id and saved.get(i) != k['since']], **more)
    async def puts_out(g, v):
        """Everybody, or one device for good. It says only what has happened, to the page and at the laptop, and a visit that is there for nothing else is over with it."""
        id, g.doing, d = g.id, g.away or v == 'all', {'id': g.id, 'name': g.name, 'does': 'empties', 'thing': '', 'since': int(time.time()), 'device': g.device.id}
        if v == 'all':
            did.append(d); who(); end = now() + HELPS        # before it happens: root asks who is in, and shuts nothing if nobody is
            try:
                with contextlib.suppress(OSError):
                    open(f'{OUT}/door-{secrets.token_hex(8)}', 'x').close()        # the same as the held Escape: root does the rest, and `rule` ends this visit
                    while now() < end and not os.path.exists(SHUT): await asyncio.sleep(.1)
            finally: done = os.path.exists(SHUT); done and writes(d); did.remove(d); who()        # here, as root stops this program in the middle of it. What did not happen is not written down
            if done: return rule()
            says = 'Devices can still come in. Putting them out did not work. Try again, or take them off the list of machines in your Tailscale account'
        else:
            name, lost[v], root = short(guests[v]['name']), guests[v]['since'], asyncio.create_task(strikes(v)); d |= {'does': 'puts', 'thing': name}
            try: keep(); out = True
            except OSError: out = await root
            if out: did.append(d); who(); writes(d); asyncio.get_running_loop().call_later(TOLD, lambda: (did.remove(d), who()))
            says = f'{name} does not come in any more. ' + ('Only somebody at the laptop can let it in again' if await root else 'Its name still stands in the laptop\'s list, which could not be changed yet')
            if not out: says = f'{name} may still come in. The laptop could not write down that it is out. Take it off the list of machines in your Tailscale account'
            read()
        if g.id != id: g.say(says=says)        # the visit was over before. What it did is said, and no name of another device
        elif g.away: g.ends('out', says)
        else: g.doing = None; g.say(says=says); g.rights()
    def turns(g, does, thing):
        """What the laptop says about this guest. Each thing it saw is one line in the system's journal, which only root can clean. Never what is in it."""
        if g.since and (does, thing) == (g.does, g.thing): return
        g.writes(); g.does, g.thing, g.since = does, thing, int(time.time()); who()
    def writes(g, last=False):
        if g.since and (g.thing or g.does != 'looks' or last and not g.told): g.told = True; writes(vars(g))
    def ends(g, state, says):
        """The visit is over. The page may stay, and whoever holds it can show again who they are."""
        g.lets(on=False); g.writes(True); tell_eye(g, gone=True); g.empty(); g.say(state=state, says=says); g.hello(); who()
    def wish(g):
        """Tells the eye all that this guest wants now. What is still on its way from before is not shown any more."""
        g.need = True; g.on and tell_eye(g, look=g.look, size=g.size)
    def chooses(g, look):
        w = next((w for w in windows['list'] if w['id'] == look), None); g.lets(on=False); g.shown, g.look = False, look if (w or look == 'all') and (not g.behind or g.behind['window'] in ('all', look)) else None
        if g.look != look: g.say(says='That window is not there any more')
        g.turns('looks', '' if g.look is None else 'the whole screen' if look == 'all' else short(w['name'])); g.wish()
    def lists(g):
        """What it may choose from. When one window was left open there is nothing else, and no word of anything else."""
        global past
        l, one = windows['list'], g.behind and type(g.behind['window']) is int
        if one and not (l := [x for x in l if x['id'] == g.behind['window']]) and not windows['blind']:
            past = g.behind['since']
            with contextlib.suppress(OSError): keep()
            return g.ends('out', CLOSED)
        g.say(list=l, says=windows['says'], **({'all': False} if one else {}))

    # its hand. Everything that is wrong or unknown means that no key goes in
    def begins(g):
        global worker, begun
        if not g.works(): g.say(says='This device may only look')
        elif not g.shown: g.say(says='First choose a window')
        elif letters is None: g.say(hands='no', says=NO_KEYS)
        elif worker and worker is not g: g.say(hands='no', says=f'{worker.name} is working there right now. You can look')
        elif not worker: worker, g.hands, g.letters, g.still, begun = g, '', None, now() - spoke > QUIET, max(ms(), begun + 1); tell_hand(begun, guest={'device': g.device.id, 'name': g.name, 'window': g.look})
    def lets(g, says='', on=True):
        """Its hand is gone: all that is down is let go, and the page hears it once. on: it goes on looking at the same."""
        global worker
        if worker is not g: return
        worker = g.hands = None; tell_hand(guest=None); g.say(hands='no', says=says); on and g.does == 'works' and g.turns('looks', g.thing)
    def hands_say(g, m):
        """What the engine says about this guest's keys."""
        if 'refused' in m: return g.say(says=HERE if m['refused'] == 'question' else WHY['private'])
        if m['state'] == 'no': return g.lets(NO_KEYS)
        g.last, g.hands, says, more = m, m['state'], WHY.get(m.get('why'), ''), {}
        if m.get('why') == 'other': says += f'Tap the picture to go on in {g.thing}' if g.behind and g.behind['window'] != 'all' else f'Tap the picture for {g.thing}, or look under Windows'
        if g.hands == 'works':
            g.turns('works', g.thing)
            if g.letters != letters: g.letters = more['letters'] = letters
        g.say(hands='waits' if g.still else g.hands, says=NO_EYE if g.still else says, **more)

def sleeps(): return time.clock_gettime(time.CLOCK_BOOTTIME) - time.clock_gettime(time.CLOCK_MONOTONIC)        # how long this computer has slept since it started
slept = None
def rule():
    """The only place that says whether pictures go out, and when a visit is over. Four times a second, and at once when something changes."""
    global slept, called_
    t, was = now(), slept; slept = sleeps(); read(); left = opened()
    if asks and (asks['until'] < time.time() or asks['id'] in guests and guests[asks['id']]['since'] >= asks['since']): drop_asks()
    for g in list(pages.values()):
        if t - g.heard > LINE: g.id and g.ends('out', 'The line was gone for 20 seconds'); g.w.transport.abort()
        elif not g.id: g.close(4000) if t - g.touched > STRANGE else g.hello(False)
        elif os.path.exists(SHUT): g.ends('out', OUTSIDE)
        elif slept - was > 1: g.ends('out', 'The laptop was asleep')
        elif g.behind and g.behind != left: g.ends('out', OVER)
        elif left and not g.behind and not g.away: g.ends('locked', LOCKED)        # the file is there only behind the lock. So this waits for nobody else to say it
        elif t - g.touched > REST: g.ends('out', 'Nobody touched this page for half an hour')
        elif g.away and t - g.away > TAKES + bool(g.doing) * (HELPS + 5): g.ends('out', 'The 2 minutes are over')
        else:
            try: g.k = let_in(g.device.id)
            except No: g.ends('out', 'This device was put out for good'); continue
            if not g.away and not g.behind and t - max(g.seen, g.touched) > GONE: g.ends('locked', NOBODY); continue
            if g.away: continue        # so it is never "on", and nothing of the eye goes there
            if t - g.touched > REST - WARN and not g.warned: g.warned = True; g.say(says='Touch the page, or this ends in a minute')
            if worker is g and not g.works(): g.lets('This device may only look now')
            if worker is g and not g.hands and ms() - begun > ANSWERS * 1000: hangs()
            if worker is g and g.hands and g.still != (t - spoke > QUIET): g.still = not g.still; g.hands_say(g.last)
            on = t - g.seen < SEEN
            if on != g.on and (on or g.on is not None or t - g.touched >= SEEN):
                g.on = on; on or g.lets(); g.say(state='looks' if on else 'waits', says=NOT_SEEN if not on else f'Left open for you until {clock(g.behind["until"])}' if g.behind else '')
                if on: g.wish(); eye and g.lists()
                else: g.shown = False; tell_eye(g, gone=True)
            if g.id and g.mays() != g.may: g.rights()
    if reach and eye and not hand and (called_ is None or t - called_ > CALLS) and any(g.on and g.works() for g in visitors()): called_ = t; line(eye, hand=True)
    want, p = any(g.on for g in visitors()), RUN + '/look'
    if want and not os.path.exists(p): open(p, 'w').close()
    if not want and os.path.exists(p): os.remove(p); eye and line(eye, end=True)
    if hand and not visitors(): called_ = None; hangs()        # Escape held at the laptop shuts this line for good, also while nobody is in and nobody is put out. So whoever comes next gets a new one


# ---- what the page says: one word at a time, exact kinds. Everything else ends here

def text(most, pattern=None): return lambda v: type(v) is str and 0 < len(v) <= most and (pattern is None or re.fullmatch(pattern, v, re.ASCII) is not None)
def shape(**f): return lambda v: type(v) is dict and set(v) == set(f) and all(ok(v[k]) for k, ok in f.items())
CODE = r'[A-Za-z0-9_-]+'; PROOF = shape(id=text(1400, CODE), data=text(400, CODE), client=text(2000, CODE), sign=text(1000, CODE)); yes = lambda v: v is True; count = lambda v: type(v) is int and 0 <= v < 1 << 63
def pair(a, b): return lambda v: type(v) is list and len(v) == 2 and a(v[0]) and b(v[1])
def between(a, b): return lambda v: type(v) in (int, float) and a <= v <= b        # not a bool, and what is no number is not between
CODES = {*range(1, 58), *range(59, 69), *range(71, 84), *range(86, 89), *range(96, 99), 100, *range(102, 112), 125, 127}; whole = lambda ok: lambda v: type(v) is int and v in ok; bit = lambda v: type(v) is bool        # places on the keyboard, by their numbers in Linux. Not Caps Lock and its like, Print, power, sound and media
WORDS = {'ping': (1, count), 'got': (1, count), 'touch': (1, yes), 'size': (5, lambda v: type(v) is list and len(v) == 2 and all(type(n) is int and 16 <= n <= 8192 for n in v)), 'look': (10, lambda v: v is None or v == 'all' or count(v)), 'leave': (1, yes),
         'pair': (20, shape(key=text(800, CODE), id=text(1400, CODE))), 'proof': (20, PROOF), 'away': (20, PROOF), 'ask': (20, text(4000)),
         'work': (5, bit), 'key': (1, pair(whole(CODES), bit)), 'text': (lambda v: 1 + len(v) // 10 if type(v) is str else 20, lambda v: type(v) is str and 0 < len(v) <= 500 and all(c in '\b\n\t' or c.isprintable() for c in v)), 'at': (1, pair(between(0, 1), between(0, 1))), 'button': (1, pair(whole((1, 2, 3)), bit)), 'wheel': (1, pair(between(-1, 1), between(-1, 1))), 'held': (1, yes),
          'yes': (20, shape(id=text(64), proof=PROOF)), 'no': (10, text(64)), 'out': (20, text(64))}        # word: (how much it counts, or what counts it, its kind)

async def frame(r):
    a, b = await r.readexactly(2); n = b & 127
    if not a & 128 or a & 112 or not b & 128 or n == 127 or a & 8 and n > 125: raise ValueError        # in pieces, not masked, or far too long
    if n == 126: n = struct.unpack('>H', await r.readexactly(2))[0]
    if n > LONG: raise ValueError
    k, d = await r.readexactly(4), await r.readexactly(n); return a & 15, (int.from_bytes(d, 'big') ^ int.from_bytes((k * (n // 4 + 1))[:n], 'big')).to_bytes(n, 'big')

def hears(g, word, v):
    global asks
    if word in HANDS:        # on their way when it ended, perhaps: then they go nowhere, and nobody is told
        if worker is not g or not g.hands or g.still: return
        if not WORDS[word][1](v): raise ValueError
        if word != 'held': g.touched, g.warned = now(), False
        return tell_hand(int(g.heard * 1000), **{word: v})
    if g.away and word not in ('ping', 'got', 'touch', 'leave', 'out'): return g.say(says='From here devices can only be put out. To look, leave and show again that it is you')
    if not WORDS[word][1](v): raise ValueError
    if word not in ('ping', 'got'): g.touched, g.warned = now(), False
    mine = asks and asks['id'] == g.device.id
    if word == 'ping': g.say(pong=v)
    elif word == 'touch': pass
    elif word == 'got': g.on and tell_eye(g, got=v)        # may still come when the visit is over
    elif word == 'leave' and g.id: g.ends('left', 'You have left')
    elif word == 'leave': mine and drop_asks(); g.hello()
    elif word in ('proof', 'away'):
        try: g.comes(proven(g, v), word == 'away')
        except No as e: g.hello(); g.say(says=str(e))
    elif not g.id and word != 'pair': g.hello(); g.say(says='First show that it is you')
    elif word == 'pair':
        if g.id or g.step[0] not in ('ask', 'asks', 'come'): g.hello()        # come: its passkey may be gone
        elif asks and not mine: g.say(says='Another device is asking right now. Try again in a few minutes')
        elif not is_key(un(v['key'])): g.say(says='This device made a key that the laptop does not know')
        else: t = int(time.time()); asks = {'id': g.device.id, 'name': g.device.name, 'account': g.device.account, 'digits': f'{secrets.randbelow(10000):04}', 'passkey': v['id'], 'key': v['key'], 'since': t, 'until': t + ASKING}; who(); g.hello()
    elif word == 'look': g.chooses(v)
    elif word == 'size': g.size = v; g.look is not None and g.wish()
    elif word == 'work': g.begins() if v else g.lets()
    elif word == 'out' and g.doing: g.say(says='One moment')        # one proof, one device; and everybody once
    elif word == 'out' and v != 'all' and (v == g.device.id or v not in guests): g.ends('out', 'That device is not let in any more') if g.away else g.say(says='That device is not there any more')
    elif word == 'out': starts(g.puts_out(v))
    elif g.behind: g.say(says='Astrid waits until somebody unlocks the laptop')
    elif not g.k['ask']: g.say(says='This device may not ask Astrid. Somebody at the laptop can allow it')
    elif not (eye and g.on): g.say(says='Astrid does not answer right now')
    elif word == 'ask': g.lets(on=False); g.turns('asks', ''); tell_eye(g, ask=v, work=g.k['work'])
    elif word == 'no': tell_eye(g, no=v)
    elif not g.k['work']: g.say(says=HERE)
    else:
        try: proven(g, v['proof']); tell_eye(g, yes=v['id'])
        except No as e: g.say(says=str(e))
        g.say(n=g.n)

PAGE, ONLY = b'', ''
def begin():
    global PAGE, ONLY, past
    try:
        with open(KEPT) as f: d = json.load(f); used.update(d['used']); lost.update(d['lost']); saved.update(lost); past = d.get('past')
    except (OSError, ValueError, KeyError, TypeError): pass
    with open(os.path.dirname(os.path.abspath(__file__)) + '/page.html', 'rb') as f: PAGE = f.read()
    for name, file in (b'LETTERS', 'SchibstedGrotesk.ttf'), (b'FIGURES', 'JetBrainsMono-Regular.ttf'):        # inside the page, which has no outside parts
        try:
            with open(f'{FONTS}/{file}', 'rb') as f: PAGE = PAGE.replace(name, base64.b64encode(f.read()))
        except OSError: pass
    ONLY = ''.join(f"{tag}-src 'sha256-{base64.b64encode(hashlib.sha256(re.search(f'<{tag}>(.*?)</{tag}>'.encode(), PAGE, re.S)[1]).digest()).decode()}'; " for tag in ('script', 'style'))
def answer(h, code, body=b'', host='none.invalid', more=''):
    if body and 'gzip' in h.get('accept-encoding', ''): body = gzip.compress(body, 6); more += 'Content-Encoding: gzip\r\n'
    return (f"HTTP/1.1 {code} -\r\nContent-Length: {len(body)}\r\nConnection: close\r\nCache-Control: no-store\r\nContent-Type: text/html; charset=utf-8\r\nReferrer-Policy: no-referrer\r\nX-Content-Type-Options: nosniff\r\nCross-Origin-Opener-Policy: same-origin\r\n"
            f"Content-Security-Policy: default-src 'none'; {ONLY}font-src data:; img-src data:; connect-src 'self' wss://{host}; base-uri 'none'; form-action 'none'; frame-ancestors 'none'\r\n{more}\r\n").encode() + body

calls, deeds = set(), set()
async def called(r, w):
    """Whoever `tailscale serve` hands over: the page, or its one web socket."""
    g, h, path, wrong = None, {}, '', 0
    if peer(w)[1] != ROOT or len(calls) >= MANY: return w.close()        # the socket is root's alone. This says it once more
    calls.add(w)
    try:
        async with asyncio.timeout(10): head = (await r.readuntil(b'\r\n\r\n')).decode('latin1').split('\r\n')
        h = {k.lower(): v.strip() for k, v in (x.split(':', 1) for x in head[1:] if ':' in x)}; way, path = head[0].split()[:2]; device = await whose(h)
        if os.path.exists(SHUT): raise No(OUTSIDE)
        if path == '/': return w.write(answer(h, 200, PAGE, device.host))
        if path == '/left': return w.write(answer(h, 200, more='Clear-Site-Data: "cache", "storage"\r\n'))        # not "cookies": that would clear those of the tailnet's other machines too, and there are none here
        if path != '/ws' or 'sec-websocket-key' not in h: raise No('', 404)
        if h.get('origin') != 'https://' + device.host: raise No('Another page may not call here')
        if sum(p.device.id == device.id for p in pages.values()) >= PAGES: raise No('This page is open too many times on this device', 429)
        w.write(('HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: ' + base64.b64encode(hashlib.sha1((h['sec-websocket-key'] + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode() + '\r\n\r\n').encode())
        g = pages[w] = Page(w, device); read(); g.hello()
        while True:
            kind, d = await frame(r)
            if kind == 8: return
            if kind == 9: g.send(d, 10)
            if kind > 8: continue
            g.heard, word, v = now(), None, None
            try: (word, v), = json.loads(d).items() if kind == 1 else ()
            except (ValueError, AttributeError, RecursionError): pass
            if word in HANDS and (now() - turn > STILL or now() < calm): continue        # this program stood still, and these waited meanwhile. Now they would come late, with a new time on them
            much = WORDS[word][0] if word in WORDS else 20
            if not g.pays(much(v) if callable(much) else much): g.id and g.ends('out', 'This page sent too much at once'); return g.close(1008)
            if word in HANDS or word == 'work': rule()        # what root wrote counts from now on, and not from the next round
            try: hears(g, word, v)
            except (ValueError, KeyError):
                if (wrong := wrong + 1) > 5: return g.close(1008)
                g.say(says='Not understood')
            word in HANDS or rule()
    except No as e: w.write(answer(h, e.code, PAGE.replace(b'data-no=""', b'data-no="%s"' % str(e).encode()) if path == '/' and e.code != 404 else str(e).encode()))
    except (OSError, EOFError, ValueError, asyncio.LimitOverrunError): pass        # gone, or not what a browser says
    finally:
        calls.discard(w)
        if g: g.id and g.ends('out', 'The line is gone'); pages.pop(w, None); rule()
        w.close()


# ---- what this laptop says

def peer(w): return struct.unpack('3i', w.get_extra_info('socket').getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[:2]
def unit(pid, uid):
    """The unit a program runs in. A program of the person can move itself into one of these, so it is a guard and no wall."""
    try:
        with open(f'{PROC}/{pid}/cgroup') as f: u = f.read(9999).rpartition('::')[2].strip()
    except OSError: return ''
    m = re.fullmatch(rf'/user\.slice/user-{uid}\.slice/user@{uid}\.service/(?:[\w.@\\-]+\.slice/)*(?:astrid-(shell|lock|guest)|(niri))\.service', u, re.ASCII); return m[1] or m[2] if m else ''
def told(m, uid, unit):
    do, id = m['do'], m.get('id')
    if do == 'seen':
        if unit not in ('shell', 'lock'): raise No('Only the shell and the lock screen say that')
        for g in visitors():
            if g.id == id and (not g.behind or unit == 'lock'): g.seen = now(); unit == 'lock' and not g.away and not g.behind and g.ends('locked', LOCKED)
    elif do == 'locks':
        if unit != 'shell': raise No('Only the shell says that')
        for g in visitors(): g.on and not g.behind and g.say(says='The laptop locks in a minute')
    elif do == 'end':
        for g in visitors():
            if id in ('all', g.id): g.ends('out', 'Somebody at the laptop put you out')
    elif do in ('asks', 'no') and uid != ROOT: raise No('Only root asks that')
    elif do == 'asks':
        if not asks: raise No('No device asks to be let in')
        return asks
    elif do == 'no':
        if asks and asks['id'] == id:
            n, until = nos[id]; nos[id] = [n + 1 if until > now() else 1, now() + NOS]; drop_asks()
            for g in pages.values():
                if g.device.id == id: g.hello(); g.say(says='The laptop said no')
    else: raise No('Not understood')
    return {'ok': True}
async def looks(r, w):
    """The eye. Its pictures go through without being looked at or kept."""
    global eye, spoke
    eye and eye.close(); eye, spoke = w, now(); [(g.lets(), setattr(g, 'shown', False), g.wish()) for g in visitors()]; [line(w, lost=i) for i, k in guests.items() if lost.get(i) == k['since']]; any(g.on for g in visitors()) or line(w, end=True)
    try:
        while l := await r.readline():
            m = json.loads(l); g = next((g for g in visitors() if g.on and g.id == m.get('guest')), None); spoke = now()
            if 'picture' in m:
                if not 9 < m['picture'] <= FULL: return
                d = await r.readexactly(m['picture'])
                if g and g.look is not None and (d[0] or not g.need): g.need, g.shown = False, True; g.send(d, 2)
            elif 'list' in m:
                windows.update(list=[{'id': int(x['id']), 'name': short(x['name']), 'flare': short(x.get('flare') or '')} for x in m['list'][:200]], says=str(m.get('says') or '')[:200], blind=m.get('blind') is True)
                for g in visitors():
                    g.on and g.lists()
                    if type(g.look) is int and all(x['id'] != g.look for x in windows['list']): g.chooses(g.look)
            elif 'locked' in m: [g.ends('locked', LOCKED) for g in visitors() if not g.away and not g.behind]
            elif g and m.get('state') == 'waits': g.lets(on=False); g.shown, g.look = False, None; g.turns('looks', ''); g.say(none=str(m['says']))        # ended at the laptop, or gone: only a new choice there begins it again
            elif g: g.say(**{k: v for k, v in m.items() if k in ('says', 'answer', 'more', 'question')})
    finally:
        if eye is w: eye = None; windows.update(list=[], says='', blind=True); [(g.lets(), setattr(g, 'shown', False), g.say(says='The picture has stopped. The laptop tries again')) for g in visitors() if g.on and g.look is not None]
def said(m):
    """Whether this is a line of the engine, exactly."""
    if set(m) == {'letters'}: return type(m['letters']) is str and len(m['letters']) <= 4000
    return type(m['t']) is int and (set(m) == {'state', 't'} and m['state'] in ('works', 'no') or set(m) == {'state', 'why', 't'} and m['state'] == 'waits' and m['why'] in WHY or set(m) == {'refused', 't'} and m['refused'] in ('question', 'private'))
async def hands(r, w):
    """The engine. One at a time, and a line that is not one of its own ends it: then nothing is typed."""
    global hand, letters
    try:
        if hand or unit(*peer(w)) != 'niri': return
        hand = w
        while l := await r.readline():
            m = json.loads(l)
            if not said(m): return
            if 'letters' in m: letters = m['letters']; worker and worker.hands == 'works' and worker.hands_say({'state': 'works'}); rule()
            elif worker and m['t'] == begun: worker.hands_say(m)        # what it says of the one before is late
            if hand is not w: return
    except (OSError, EOFError, ValueError, KeyError, TypeError, AttributeError): pass
    finally: w.close(); hand is w and (hangs(), rule())
async def inside(r, w):
    try:
        pid, uid = peer(w); u = unit(pid, uid)
        while l := await r.readline():
            try:
                m = json.loads(l)
                if m.get('do') == 'eye' and u == 'guest': return await looks(r, w)
                a = told(m, uid, u) if m.get('do') != 'eye' else {'error': 'That is not the eye'}; rule()
            except No as e: a = {'error': str(e)}
            line(w, **a)
    except (OSError, EOFError, ValueError, KeyError, TypeError, AttributeError): pass
    finally: w.close()

async def main(sockets):
    global reach, turn, calm
    begin(); reach, turn = any(s.getsockname().endswith('/hand.sock') for s in sockets), now(); stop = asyncio.Event(); asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, stop.set); who(); rule(); last = asked = now()
    for s in sockets: await asyncio.start_unix_server({'page': called, 'door': inside, 'hand': hands}[os.path.basename(s.getsockname())[:4]], sock=s, limit=1 << 20, cleanup_socket=False)        # or Python would take the socket's file away at the end, and nobody could call again
    while not stop.is_set() and now() - last < EMPTY:
        try:
            async with asyncio.timeout(.25): await stop.wait()
        except TimeoutError: rule()
        if now() - turn > STILL: calm = now() + .25        # it stood still. What waited in front of a full socket comes in this moment
        turn = now()
        left = [i for i, k in guests.items() if lost.get(i) == k['since']]        # out, but root did not take them off its list: at the laptop they stand there as somebody who can get in
        if not left: asked = now()
        elif now() - asked > AGAIN:
            asked = now(); [starts(strikes(i)) for i in left]
            with contextlib.suppress(OSError): keep()
        if calls or eye or asks or left or did or any(until > now() for _, until in nos.values()): last = now()        # or a device that goes and comes again would never be told no three times. Looked at last, so that nobody comes in between and is sent away
    for g in list(pages.values()): g.id and g.ends('out', OUTSIDE if os.path.exists(SHUT) else 'The laptop has closed this page'); g.close(1001)
    await asyncio.sleep(.1)
if __name__ == '__main__': asyncio.run(main([socket.socket(fileno=3 + i) for i in range(int(os.environ['LISTEN_FDS']))]))
