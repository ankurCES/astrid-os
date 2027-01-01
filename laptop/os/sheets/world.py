"""The world as sheets: what your devices heard, by device, day and place. Everything comes from the store (out/world/DESIGN.md, 4.1), and nothing of it is kept here.
  world:                 the picture itself             world:device/ID  world:day/DATE  world:place/N  and drive, photo, column     one thing
  world:show/ID          the picture, with this chosen  world:devices    all of yours, with the machines of the Line                  world:same/ID   which machine that is
  world:find/WORDS       what fits                      world:who        who was in this computer                                     world:lost      where a lost one is shut out
  world:page             the address of the page for your own devices, as words and as a code for a camera
What a model reads is asked anew with "for": "model": then the store itself leaves out every position and every street. So for_astrid() never gives what show() gave."""
import contextlib, json, os, re, socket, tempfile, time
import machines
from clerk import No, again, flat, fold, peek, recall, remember, run
from actions import spawn

SOCK = os.environ.get('ASTRID_WORLD_SOCK') or '/run/astrid/world.sock'        # the variable is for tests
LINE, USES, DOOR, STAT = '/usr/lib/astrid/line', '/usr/lib/astrid/uses', '/run/astrid/door/who.json', '/proc/stat'
OPEN, ALLOWED, ROOT, CODE = '/etc/astrid/door', '/home/.astrid-guests/guests.json', '/run/astrid/root.sock', f'{os.environ.get("XDG_RUNTIME_DIR", "")}/astrid/page.png'        # there while that page is open, with its address in the first line; and who was let in. Both are root's
TAKES = 'world:'
ID = re.compile(r'device/[\w.-]{1,80}|day/\d{4}-\d\d-\d\d|(place|drive|photo|column)/\d{1,9}', re.A); REPO = re.compile(r'\w[\w.-]{0,98}/\w[\w.-]{0,98}', re.A)
ROAD, DEVICES = ['World', 'world:'], ['Devices', 'world:devices']; HAND = 'Only the person does that'; GONE = 'It is gone from this laptop. What brought it still has it'
FOOT = ['Enter opens', 'Ctrl+Space asks Astrid', 'Esc further']; HEARS = 'Writes down which Wi-Fi networks are near when it connects, and when you open the world'
typed, step = {}, {}        # the name of the repository, while it is written. step: how far connecting is. What the store says names the repository until GitHub has decided, and only then counts again


# ---- the store

def ask(do, of=None, **m):
    try:
        with socket.socket(socket.AF_UNIX) as s: s.settimeout(18); s.connect(of or SOCK); s.sendall(json.dumps({'do': do, **m}).encode() + b'\n'); r = json.loads(s.makefile(encoding='utf-8').readline())
    except (OSError, ValueError): raise No('The world does not answer. Try again in a moment' if not of else 'That did not work. Hold Esc to put everybody out') from None
    if 'error' in r: raise No(flat(r['error']))
    return r
def model(how): return {'for': 'model'} if how else {}
def moment(t):
    """When something was, as one says it: "7:12 AM today", "Sunday 4:10 PM", "Dec 17, 4:10 PM"."""
    if not t: return ''
    n, d = (time.strftime('%F', time.localtime(x)) for x in (time.time(), t)); hour = time.strftime('%-I:%M %p', time.localtime(t))
    return hour + ' today' if d == n else time.strftime('%A ' if 0 < time.time() - t < 6 * 86400 else '%b %-d, ', time.localtime(t)) + hour
def lines(l): return [{k: ('\t'.join(map(flat, v.split('\t'))) if k == 'end' else flat(v)[:300]) if type(v) is str and k != 'to' else v for k, v in r.items()} for r in l]        # one line each, whatever a device calls itself
def road(l): return [[flat(w)[:80], a] for w, a in l]


# ---- the sheets

def show(at, more):
    """The window is called after its road. Every program can read that, also what a model runs, so where a street could stand the source gives a name without."""
    s = sheet(at); return s if 'run' in s else {'title': ', '.join(w for w, _ in s['road'])} | s
def sheet(at):
    kind, _, id = at[6:].partition('/')
    if not at[6:]: return {'run': [LINE, 'world']}
    if kind == 'show' and ID.fullmatch(id): return {'run': [LINE, 'world', id]}
    if kind == 'same' and id.startswith('device/') and ID.fullmatch(id): return same(at, id)
    if kind == 'find' and id.strip(): return finds(at, id)
    if ID.fullmatch(at[6:]): return thing(at)
    if at[6:] in PAGES: return PAGES[at[6:]](at)
    raise No('There is no such sheet')
def thing(at, how=''):
    """A day, a place, a device, a drive, a photo or a column of the ground."""
    r = ask('about', id=at[6:], **model(how)); kind, _, id = at[6:].partition('/'); l = lines(r['rows'])
    if kind == 'device' and not how: l += [{'id': 'show', 'text': 'Show it in the world', 'to': f'world:show/{at[6:]}'}, {'id': 'same', 'text': 'Is the same as …', 'note': 'If a machine of yours has another name', 'to': f'world:same/{at[6:]}'}]
    if kind in FORGET and not how and not any(x['id'] == 'forget' for x in l): l.append({'id': 'forget', 'text': FORGET[kind][:-1]})
    if how: l = [x for x in l if x['id'] != 'forget']
    return {'title': ', '.join(w for w, _ in road((r if how else ask('about', id=at[6:], **model(True)))['road'])), 'road': road(r['road']), 'says': flat(r['says']), 'rows': l, 'more': r['more'] > 0, 'foot': FOOT, 'on': next((x['id'] for x in l), '')}
def finds(at, words, how=''):
    r = ask('find', words=' '.join(words.split())[:200], **model(how)); l = lines(r['rows'])
    if how: l = [{'id': x['id'], 'text': x['id'], 'note': f'{x["text"]}, {x["note"]}'.strip(', '), 'end': x.get('end', '')} for x in l]        # she needs the address, to ask on
    return {'title': 'World, What you looked for', 'road': [ROAD, [flat(words)[:80], at]], 'says': flat(r['says']), 'rows': l, 'more': len(r['spots']) > len(l), 'foot': FOOT}
def devices(at, how=''):
    """All of yours in one list: those with data, the newest first, then the machines that Tailscale and your own list know."""
    now = dict(step); r = ask('open', **model(how)); mine = [q for q in r['spots'] if q['kind'] == 'device']; laptop = next((q for q in mine if q['id'] == 'device/laptop'), None); l = []; have = {fold(q['name']): q for q in mine}
    line = lambda q, note='', end='': {'id': q['id'], 'text': q['name'], 'note': ', '.join(filter(None, (note or q['note'], f'battery {q["battery"]}%' if q['battery'] is not None else ''))), 'end': end or moment(q['when']), 'to': 'world:' + q['id']}
    heard = any(q['when'] for q in mine if q is not laptop); l += [line(q) for q in sorted(mine, key=lambda q: -(q['when'] or 0)) if q is not laptop and heard]; on = {fold(m['name']): m for m in machines.listed()}
    for x in l: x['note'] += ', on now' * bool(on.get(fold(x['text']), {}).get('on'))
    l += [{'id': 'machine ' + m['name'], 'text': m['name'], 'note': 'On' if m['on'] else f'Off since {moment(m["since"]).split()[0].rstrip(",") if time.time() - m["since"] < 6 * 86400 and "today" not in moment(m["since"]) else moment(m["since"])}' if m['since'] else '', 'to': 'ssh:' + m['name']} for m in on.values() if fold(m['name']) not in have]
    if not how and not any(q['id'].startswith('device/cardputer') and q['when'] for q in mine): l.insert(0 if not heard else len(l), {'id': 'cardputer', 'text': 'A Cardputer', 'note': 'Plug it in, and say that it is yours'})
    if laptop or not how: l.insert(1 if not heard else len(l), {'id': 'laptop', 'text': 'This laptop', 'note': HEARS, 'end': moment(laptop and laptop['when']), 'to': 'world:device/laptop'} if not laptop or not laptop['when'] else line({**laptop, 'name': 'This laptop'}, HEARS))
    s = {'road': [ROAD, DEVICES], 'says': flat(r['says']), 'foot': FOOT}; repo = recall('world', 'repo')
    if how: return s | {'rows': lines(l)}
    if now and (now['busy'] or now['repo'] in s['says']): s['says'] = now['says']
    elif now == step: step.clear()
    if repo and heard and not r['says'].endswith('connect it again'): l.append({'id': 'repo', 'text': 'Your repository', 'note': repo, 'end': 'Opens its page', 'to': f'https://github.com/{repo}'})
    else: s |= {'face': 'rows' if heard and not repo else 'text', 'fields': [{'id': 'repo', 'label': 'Your repository', 'value': typed.get('repo', repo or ''), 'kind': 'text'}], 'yes': 'connect'}
    if s['says'].startswith('Connected.'): s['says'] += '. Super+Z twice shows it on a map'
    if not repo and not heard and not now: s['says'] += '. Write the name of your private repository on GitHub, such as you/astrid-phone-data'
    return s | {'rows': lines(l) + [{'id': 'page', 'text': 'From your phone', 'note': 'The address, and a code for its camera' if os.path.exists(OPEN) else 'Closed. No device can look from outside', 'to': 'world:page'}] + [{'id': 'lost', 'text': 'Lost?', 'note': 'Shuts a lost one out', 'to': 'world:lost'}] + [{'id': 'forget', 'text': 'Forget everything', 'note': 'What this laptop has of them'}] * heard, 'on': l[0]['id']}
def same(at, id):
    name = road(ask('about', id=id)['road'])[-1]; return {'road': [ROAD, DEVICES, name, ['The same as', at]], 'says': f'Which of these is {name[0]}?', 'rows': [{'id': n, 'text': n} for n in machines.machines()], 'foot': ['Enter makes them one', 'Esc further']}
def page(owner=''): r = recall('world', 'repo'); return 'https://github.com/' + (r + owner if r else 'settings/keys' if owner else '')
def outside(at, how=''):
    """Black in every shared picture, as all of the world: the address has both names in it."""
    s = {'road': [ROAD, DEVICES, ['From your phone', at]], 'foot': FOOT[2:]}; address = peek(OPEN).partition('\n')[0]
    if not address: return s | {'says': 'The page is closed. No device can look from outside. Press Super+Space, type "let a device in" and press Enter'}
    run('qrencode', '-s', '12', '-m', '4', '-o', CODE, address)
    new = [flat(g['name'])[:40] for g in allowed() if time.time() - g['since'] < 900]        # the sheet stands there while the phone is let in
    return s | {'says': f'{new[-1]} is let in. Super+W closes this. For another device: point its camera at this, or open {address} there' if new else f'Point the camera of your phone at this, or open {address} there. The phone needs the Tailscale app, signed in to your account and turned on', 'look': {'file': CODE, 'w': 330, 'h': 330}}
def allowed():
    try: return [g for g in json.loads(peek(ALLOWED) or '[]') if g['counts'] is True]
    except (ValueError, TypeError, KeyError): return []
def lost(at, how=''):
    here = [{'id': 'out ' + g['id'], 'text': flat(g['name'])[:40], 'note': f'Put it out for good. It can get in since {moment(g["since"])}'} for g in allowed()]
    return {'road': [ROAD, DEVICES, ['Lost?', at]], 'says': 'Put it out here first. ' * bool(here) + 'A lost uConsole or Zero carries a key to your collection. Take it away on both pages. What is on it stays on it', 'foot': ['Enter puts it out, or opens the page' if here else FOOT[0], FOOT[2]], 'rows': here + [
        {'id': 'tailscale', 'text': 'Tailscale', 'note': 'Its list of machines. Remove it there, and it reaches nothing of yours any more', 'to': 'https://login.tailscale.com/admin/machines'}, {'id': 'github', 'text': 'GitHub', 'note': 'Its list of keys. Delete the one of the lost device, and your collection is closed to it', 'to': page('/settings/keys')}]}
def forgotten(at, how=''): return {'road': [ROAD, DEVICES, ['Forgotten', at]], 'says': GONE, 'rows': [{'id': 'repo', 'text': 'Open your repository', 'note': 'There you can delete it for good', 'to': page()}, {'id': 'devices', 'text': 'Your devices', 'to': 'world:devices'}], 'foot': FOOT[:1] + FOOT[2:]}


# ---- who was here

SAYS = {'looks': ('looks at {}', 'looked at {}'), 'works': ('works in {}', 'worked in {}'), 'asks': ('asks Astrid', 'asked Astrid'), 'lists': ('looks at the list of devices', 'looked at the list of devices'), 'puts': ('puts {} out for good', 'put {} out for good'), 'empties': ('puts everybody out', 'put everybody out'), 'shell': ('is signed in here', 'was signed in here')}; MOST = 200        # rows
def who(at, how=''):
    """The last 30 days as `uses` reads them from the journal that root keeps, and what the door shows now: who is here, then those without a name, then the others, the newest first.
    What one of them did on one day is one row, or a program that connects all day would bury the one visit that counts. It never says that nobody is here: only the shell counts all ways in."""
    try: l, says = json.loads(run(USES, 'past', wait=12)), ''
    except (No, ValueError): l, says = [], 'The visits of the last 30 days can not be read right now'
    with contextlib.suppress(ValueError, TypeError, KeyError): l += [{**g, 'kind': 'page', 'until': None} for g in json.loads(peek(DOOR) or '{"who":[]}')['who'] if g.get('does') != 'puts']        # who puts a device out is written down at once, and need not stand here twice
    boot = int((re.search(r'(?m)^btime (\d+)', peek(STAT)) or [0, 0])[1]); hour = lambda t: time.strftime('%-I:%M %p', time.localtime(t)); rows, all_ = [], {}
    for g in sorted(l, key=lambda g: -g['since']):
        on = g['until'] is None and g['since'] >= boot; name = flat(g['name'])[:40]; says_ = SAYS.get(g.get('does') or g['kind'], SAYS['looks'])[not on].format(flat(g['thing'])[:40] or 'this computer').replace(' in the whole screen', ' on the whole screen')        # a shell without an end is from before the last start: the power went
        q = all_.setdefault((name, says_, time.strftime('%F', time.localtime(g['since']))) if name and not on else len(all_), {'name': name, 'says': says_, 'on': on, 'until': 0, 'times': 0}); q |= {'since': g['since'], 'until': max(q['until'], g['until'] or g['since']), 'times': q['times'] + 1}
    for q in sorted(all_.values(), key=lambda q: (not q['on'], q['name'] != '', -q['since']))[:MOST]:
        since, today, _ = moment(q['since']).partition(' today'); till = f' to {hour(q["until"])}' if hour(q['until']) != hour(q['since']) else ''
        rows.append({'id': str(len(rows)), 'text': q['name'] or 'Somebody', 'note': q['says'] + ', from an unknown machine' * (not q['name']) + f', {q["times"]} times' * (q['times'] > 1), 'end': 'since ' * q['on'] + since + till + today, 'gold': q['on']})
    return {'road': [ROAD, ['Who was here', at]], 'says': says or ('Who was in this computer in the last 30 days' + f'. {len(all_) - MOST:,} older ones are not shown' * (len(all_) > MOST) if rows else 'No visit is written down in the last 30 days'), 'rows': rows, 'foot': ['Escape, held for a second, puts everybody out']}
def watch(at): return {'world:devices': [os.path.dirname(SOCK) + '/world/new'], 'world:page': [OPEN, ALLOWED], 'world:lost': [ALLOWED]}.get(at, [])        # the first is touched when something came, or GitHub answered
PAGES = {'devices': devices, 'page': outside, 'lost': lost, 'forgotten': forgotten, 'who': who}


# ---- for a model

def for_astrid(at, more):
    kind, _, rest = at[6:].partition('/'); n = lambda k, one='place': f'the world: {k:,} {one}' + 's' * (k != 1)
    if kind == 'ask':
        r = ask('ask', sql=rest); out = [' | '.join(r['columns'])] + [' | '.join('' if v is None else flat(v) for v in q) for q in r['rows']]
        return {'road': [ROAD], 'says': f'{len(r["rows"])} lines' + ', and there are more' * r['more'], 'body': {'text': '\n'.join(out), 'fixed': True}, 'reads': n(len(r['rows']), 'line')}
    if not at[6:]: s = devices(at, 'model'); return {'road': [ROAD], 'says': s['says'], 'rows': s['rows'][:4], 'reads': n(len(s['rows']), 'device')}
    if kind == 'devices': s = devices(at, 'model'); return s | {'reads': n(len(s['rows']), 'device')}
    if at == 'world:who': return who(at) | {'reads': 'who was here'}
    if kind == 'find' and rest.strip(): s = finds(at, rest, 'model')
    elif ID.fullmatch(at[6:]): s = thing(at, 'model')
    else: raise No('That is only for the person')
    return s | {'reads': n(len(s['rows']) or 1)}
def about(at, ids):
    """Ctrl+Space: the only way on which an exact place goes to a model. The first words of it are what the Line looks for, to say so before it is sent."""
    if not ID.fullmatch(at[6:]) and at != 'world:devices' and not at.startswith('world:find/'): return None
    s = show(at, None); l = [r for r in s['rows'] if r['id'] in ids and r['id'] not in ('forget', 'same', 'show', 'lost', 'repo', 'page')] if at == 'world:devices' or at.startswith('world:find/') else s['rows']; name = l[0]['text'] if len(l) == 1 else s['road'][-1][0]
    return {'words': 'What do you know about this?', 'name': name, 'text': '\n'.join(['The exact place: ' + ' > '.join(w for w, _ in s['road'][1:]), s['says'], *('   '.join(r[k] for k in ('text', 'note', 'end') if r.get(k)) for r in l if r['id'] not in ('forget', 'same', 'show', 'lost', 'repo', 'page'))])}


# ---- what a key does. All of it is the person's

FORGET = {'device': 'Forget what it brought?', 'day': 'Forget this day?', 'place': 'Forget this place?', 'devices': 'Forget everything?'}
def write(at, field, text):
    if at != 'world:devices' or field != 'repo': raise No('Nothing can be written here')
    typed['repo'] = text[:200].strip()
def word(at, name, ids, text, who):
    if who != 'person': raise No(HAND)
    kind, _, id = at[6:].partition('/'); ids = list(ids)
    if name in ('open', 'forget') and kind in FORGET and ids in ([], ['forget']) and (ids or name == 'forget'):
        def yes(): ask('forget', **({'all': True} if kind == 'devices' else {'day': id} if kind == 'day' else {'place': int(id)} if kind == 'place' else {'id': id})); again('world:'); return {'says': GONE, 'to': 'world:forgotten'}
        return {'ask': {'words': FORGET[kind], 'lines': ['It will be gone from this laptop, and does not come back here. What brought it still has it'], 'hard': True, 'then': yes}}
    if name == 'open' and kind == 'same' and len(ids) == 1 and id.startswith('device/'):
        r = ask('same', id=id[7:], machine=ids[0]); remember('world-same', ids[0], road(ask('about', id=id)['road'])[-1][0]); return {'says': flat(r['says']), 'to': 'world:devices'}
    if name == 'yours' and len(ids) == 3:
        new = flat(ids[2])[:40]; return {'ask': {'words': f'{new} is new here. Is it yours, and do you carry it yourself?' if ids[1] == 'cable' else f'Something new writes into your repository: {new}. Is it yours?', 'lines': ['Only its name and the names of its files are known so far. After a yes its ways are drawn as yours'], 'then': lambda: (r := ask('yours', id=ids[0], yes=True)) and {'says': flat(r['says'])}}}
    if name == 'not-yours' and len(ids) == 1: return {'says': flat(ask('yours', id=ids[0], yes=False)['says'])}
    if name == 'open' and kind == 'lost' and len(ids) == 1 and ids[0][:4] == 'out ': r = ask('propose', ROOT, action='let-go', args={'id': ids[0][4:]}); again('world:lost'); return {'says': flat(r.get('note') or 'It is out for good')}        # it only takes away, so root does it without a yes
    if name == 'connect' and at == 'world:devices': return connect(typed.get('repo', recall('world', 'repo') or ''))
    if name == 'open' and ids == ['cardputer']: return {'says': 'Plug it in with a cable. The Line then asks whether it is yours'}
    raise No('That does nothing here')
def connect(repo):
    """The name, or the address of its page as one copies it. The key is made here and can only read. GitHub gets it from this laptop if it is signed in, else from the hand of the person."""
    import project; who = project.login(); repo = re.sub(r'^(https?://|git@)?(www\.)?github\.com[/:]|(\.git)?/*$', '', repo); repo = f'{who}/{repo}' if who and repo and '/' not in repo else repo
    if not REPO.fullmatch(repo): raise No('Its name looks like you/astrid-phone-data')
    if step.get('busy') and step['repo'] == repo: return {}        # a second Enter while it is on its way
    def says(words, busy=False): step.update(repo=repo, says=words, busy=busy); again('world:devices')
    says('Making the key', True)
    try: half = ask('connect', repo=repo)['key']
    except No: step.clear(); raise
    typed['repo'] = repo; remember('world', 'repo', repo)
    if not who:
        says((w := 'The key is copied. Paste it on GitHub, and leave "Allow write access" empty') + '. If GitHub finds no such page, correct the name here'); spawn(LINE, 'say', w); spawn('sh', '-c', 'printf %s "$0" | wl-copy', half); spawn('firefox', f'https://github.com/{repo}/settings/keys/new'); return {'says': 'Ctrl+Enter copies it again'}
    says('The key is made. GitHub gets it when you allow it')
    def yes():
        says('Giving the key to GitHub', True)
        try:
            with tempfile.NamedTemporaryFile('w', prefix='astrid-key-', suffix='.pub') as f:
                f.write(half + '\n'); f.flush(); code, _, bad = project.call(['gh', 'repo', 'deploy-key', 'add', f.name, '-R', repo, '-t', 'Astrid OS, only reads'])
        finally: step.clear()
        if code and 'already in use' not in bad: raise No('GitHub does not know this name, or you may not change it' if 'HTTP 404' in bad else project.plain(bad))        # in use: it has the key from an earlier try, and nobody else ever gets this one
        ask('connect', repo=repo); return {'says': 'GitHub has the key'}        # once more, so that it is looked for at once
    return {'ask': {'words': 'Let this laptop read what your devices collected? It can read, never write', 'lines': [repo], 'then': yes}}


# ---- the Line

def names(): return [{'key': 'world', 'name': 'World', 'note': 'Where your things are', 'others': ['map', 'where is everything', 'where are my things'], 'at': 'world:'}, {'key': 'devices', 'name': 'Devices', 'note': 'All of yours, and where they were last', 'others': ['my devices', 'connect a device', 'forget everything', 'which devices'], 'at': 'world:devices'}, {'key': 'lost', 'name': 'Lost?', 'note': 'Shuts a lost one out', 'others': ['lost', 'lost phone', 'my phone is lost', 'i lost my phone'], 'at': 'world:lost'}]
def rows(said, folder, more):
    """A device that is named: where it was last. Enter shows it in the world. Before anything is connected, a way to do that."""
    name = re.sub(r"(?i)^\s*(where('s| is| are| was)\s+)?((my|the)\s+)?|\s*\?*\s*$", '', said)
    if len(name) < 3 or len(name) > 60: return []
    try: l = [q for q in ask('find', words=name)['spots'] if q['kind'] == 'device' and fold(name) in fold(q['name'])]
    except No: l = []        # a laptop whose world was never opened
    if not l and re.match(r'(?i)\s*where\b', said) and not recall('world', 'repo') and (w := next((w for w in ('Phone', 'uConsole', 'Zero', 'Cardputer') if fold(w) == fold(name)), '')): return [{'key': 'connect', 'name': f'{w} is not connected yet', 'note': 'Connects your devices', 'at': 'world:devices'}]
    return [{'key': f'world:show/{q["id"]}', 'name': flat(f'{q["name"][:60]}: {q["note"]}' + (', ' + moment(q['when']) if q['when'] else '')), 'note': 'Shows it in the world', 'at': f'world:show/{q["id"]}'} for q in l[:3]]
def words(at, ids):
    kind = at[6:].partition('/')[0]
    if not ID.fullmatch(at[6:]): return []
    return [{'key': 'show', 'name': 'Show it in the world', 'others': ['map', 'where is it'], 'at': f'world:show/{at[6:]}'}] + [{'key': 'forget', 'name': FORGET[kind][:-1], 'others': ['delete this'], 'word': 'forget', 'at': at} for _ in [0] if kind in FORGET]
