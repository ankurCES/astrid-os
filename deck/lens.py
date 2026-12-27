"""The Analysis pages: when, who, on which channel, who talks with whom, your Flares, and the door for agents. Each is a few questions to facts.py.
A page gives a title, a sentence, choices (chips), rows, and one drawing; qml/Analysis.qml shows any of them, here on the big screen and on the uConsole."""
import json, os, re, sys, threading, time
from pathlib import Path

from PyQt6.QtCore import QObject, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QGuiApplication

import facts, link

TABS = [('timeline', 'Timeline'), ('contacts', 'Contacts'), ('channels', 'Channels'), ('traffic', 'Traffic'), ('flares', 'Flares'), ('agents', 'Agents')]
WIFI, BLUE, SOUND, AIR, GOLD, GOOD, BAD, FOG, PAPER = '#82a9f2', '#f6e37e', '#e0508c', '#c9d3e6', '#d8b56a', '#62e08c', '#f0686c', '#8e8e96', '#f2f2f3'; SAFE = {'Open': '#ffb454', 'WEP': BAD, 'WPA': BAD, 'WPA2': WIFI, 'WPA3': '#5fd3c9', 'Enterprise': '#a9abff'}
KINDS = [('all', 'Everything', GOLD), ('sightings', 'Wi-Fi', WIFI), ('devices', 'Bluetooth', BLUE), ('sounds', 'Sound', SOUND), ('moments', 'Moments', PAPER), ('aircraft', 'Aircraft', AIR)]
many = lambda n, a, b=None: f'{n:,} {a if n == 1 else b or a + "s"}'
size = lambda n: f'{n / 1e9:.1f} GB' if n >= 1e9 else f'{n / 1e6:.1f} MB' if n >= 1e6 else f'{n / 1e3:.0f} KB' if n >= 1e3 else f'{n:.0f} B'
at = lambda t, f='%b %-d, %-I:%M %p': time.strftime(f, time.localtime(t))
hour = lambda h: time.strftime('%-I %p', (2000, 1, 1, h % 24, 0, 0, 0, 1, 0))
row = lambda name, detail='', right='', tint=FOG, **k: dict(name=str(name), detail=str(detail), right=str(right), tint=tint, value=-1.0) | k
SPAN = '(max(lat)-min(lat))*111195 + (max(lon)-min(lon))*111195*0.77'  # ponytail: the box around all places in metres, at middle latitudes; enough to tell a street from a town
CONTACTS = f"""SELECT 'wifi' kind, mac key, max(name) name, max(security) what, count(*) n, count(DISTINCT day) days, min(time) first, max(time) last, max(dbm) dbm, {SPAN} span, avg(lat) lat, avg(lon) lon FROM sightings WHERE kind='wifi' AND time>{facts.REAL} GROUP BY mac
 UNION ALL SELECT 'device', name, name, max(what), count(*), count(DISTINCT day), min(time), max(time), max(dbm), {SPAN}, avg(lat), avg(lon) FROM devices WHERE time>{facts.REAL} GROUP BY name"""


def contacts(f):
    """Every transmitter that was heard, with what sets it apart from one that you only passed."""
    end = f.ask('SELECT max(t) t FROM (SELECT max(time) t FROM sightings UNION ALL SELECT max(time) FROM moments)')[0]['t'] or 0; out = f.ask(CONTACTS + ' ORDER BY n DESC')
    for c in out:
        far, old = (c['span'] or 0) > 700, end - c['last'] > 2 * 86400
        c['sort'] = 'with' if far and c['n'] > 2 and c['days'] > 1 else 'gone' if old and c['days'] > 1 else 'new' if end - c['first'] < 86400 else 'often' if c['days'] > 2 else 'once'
    return out
def cells(f, kind='all'):
    """How much was heard in each hour of each day."""
    return f.ask(' UNION ALL '.join(f"SELECT '{k}' kind, day, hour, count(*) n FROM {k} WHERE time>{facts.REAL} GROUP BY day, hour" for k, *_ in KINDS[1:] if kind in ('all', k)))


class Lens(QObject):
    changed, made, turned = pyqtSignal(), pyqtSignal(int, object), pyqtSignal()
    def __init__(self, deck=None, data=None):
        super().__init__(); self.deck, self.facts = deck, facts.Facts(data or link.DATA); self.tab_, self.view_, self.chip, self.sel, self.turn, self.busy = 'timeline', {}, {}, {}, 0, False; self.made.connect(self.take); deck is None or deck.changed.connect(lambda: self.view_ and self.look())
    @pyqtSlot(str)
    def open(self, tab):
        if tab in dict(TABS): self.tab_ = tab; self.view_ = {}; self.changed.emit(); self.look()
    @pyqtSlot()
    def look(self):
        """Works the page out, away from the window's own thread. What was asked last wins."""
        self.turn += 1; n, tab = self.turn, self.tab_
        def work():
            try: self.facts.fresh(); v = getattr(self, 'see_' + tab)()
            except Exception as e: v = dict(title='This page could not be made', text=f'{type(e).__name__}: {e}')
            self.made.emit(n, v)
        threading.Thread(target=work, daemon=True).start()
    def take(self, n, v):
        if n == self.turn: self.view_ = dict(title='', text='', chips=[], rows=[], fig='', at=0) | v; self.changed.emit()
    def now(self): self.facts.fresh(); self.take(self.turn, getattr(self, 'see_' + self.tab_)())  # at once, for tests

    # --- steering, with mouse or keys
    @pyqtSlot(str)
    def sift(self, key): self.chip[self.tab_] = key; self.sel[self.tab_] = 0; self.look()
    @pyqtSlot(int)
    def pick(self, i): self.sel[self.tab_] = i; self.look()
    @pyqtSlot(str, int)
    def cell(self, day, h): self.sel['timeline'] = (day, h); self.look()
    @pyqtSlot(str, result=bool)
    def key(self, k):
        """Arrow keys and buttons. True when A should take you to the map."""
        v, t = self.view_, self.tab_; chips = [c['key'] for c in v.get('chips', [])]; c = next((i for i, q in enumerate(v.get('chips', [])) if q['lit']), 0); step = (k in ('down', 'right')) - (k in ('up', 'left'))
        if t == 'timeline' and k in ('up', 'down', 'left', 'right') and v.get('days'): d = [q['day'] for q in v['days']]; day, h = v['cell']; i = d.index(day) if day in d else 0; self.cell(d[min(max(i + step, 0), len(d) - 1)] if k in ('up', 'down') else day, min(max(h + (0 if k in ('up', 'down') else step), 0), 23))
        elif k in ('left', 'right', 'x') and chips and not (t == 'timeline' and k != 'x'): self.sift(chips[(c + (1 if k == 'x' else step)) % len(chips)])
        elif k in ('up', 'down') and v.get('rows'): self.pick(min(max(v.get('at', 0) + step, 0), len(v['rows']) - 1))
        elif k == 'ok' and t == 'agents': self.press()
        elif k == 'ok': return self.go()
        return False
    @pyqtSlot(result=bool)
    def go(self):
        """To the map, at the place and time this is about."""
        s, w = self.view_.get('spot'), self.deck and self.deck.world
        if not s or not w or w.empty: return False
        t, la, lo = s
        if la is None: p = w.where(t - w.t0); (x, z) = p if p else (None, None)
        else: x, z = map(float, w.flat(la, lo))
        if x is None: return False
        self.deck.spot(x, z, t); return True
    @pyqtSlot()
    def press(self):
        r = (self.view_.get('rows') or [{}])[self.view_.get('at', 0)]
        if r.get('do') == 'exact': link.settings(agents_exact=not link.settings().get('agents_exact', False))
        elif r.get('do') == 'copy': QGuiApplication.clipboard().setText(self.view_['code']); self.copied = time.time()
        self.look()
    copied = 0

    # --- the pages
    def chips(self, l, now): return [dict(key=k, name=n, tint=t, lit=k == now) for k, n, t in l]
    def see_timeline(self):
        f, kind = self.facts, self.chip.get('timeline', 'all'); l = cells(f, kind); chips = self.chips(KINDS, kind)
        if not l: return dict(title='Nothing collected yet', chips=chips)
        n = {}
        for c in l: n[c['day'], c['hour']] = n.get((c['day'], c['hour']), 0) + c['n']
        days = sorted({d for d, _ in n}, reverse=True)[:21]; top = max(n.values()); day, h = self.sel.get('timeline') or max(((d, h) for d, h in n), key=lambda q: q); day = day if day in days else days[0]
        r = [dict(day=d, name=time.strftime('%a, %b %-d', time.strptime(d, '%Y-%m-%d')), cells=[(n.get((d, q), 0) / top) ** .45 for q in range(24)]) for d in days]
        one = lambda q, *a: f.ask(q, *a)[0]; rows = []; w = (day, h); s = one("SELECT count(DISTINCT mac) n, max(dbm) dbm, min(time) t, avg(lat) la, avg(lon) lo FROM sightings WHERE kind='wifi' AND day=? AND hour=?", *w)
        if s['n']: new = one("SELECT count(*) n FROM (SELECT mac, min(time) t FROM sightings WHERE kind='wifi' GROUP BY mac) JOIN (SELECT min(time) a, max(time) b FROM sightings WHERE day=? AND hour=?) ON t BETWEEN a AND b", *w)['n']; rows.append(row(many(s['n'], 'network'), f'{new:,} of them for the first time' if new else 'All known from before', '', WIFI))
        d = one('SELECT count(DISTINCT name) n, group_concat(DISTINCT what) w FROM devices WHERE day=? AND hour=?', *w); d['n'] and rows.append(row(many(d['n'], 'named device'), ', '.join(q for q in (d['w'] or '').split(',') if q)[:90], '', BLUE))
        q = one('SELECT count(*) n, max(peak) p, avg(db) a FROM sounds WHERE day=? AND hour=?', *w); q['n'] and rows.append(row(f'{q["a"]:.0f} dB on average', 'Mostly ' + one('SELECT sound s, count(*) c FROM sounds WHERE day=? AND hour=? GROUP BY sound ORDER BY c DESC', *w)['s'].lower(), f'peak {q["p"]:.0f} dB', SOUND))
        a = one('SELECT count(DISTINCT name) n, min(km) k FROM aircraft WHERE day=? AND hour=?', *w); a['n'] and rows.append(row(many(a['n'], 'aircraft', 'aircraft'), f'The closest {a["k"] * .621371:.0f} miles away' if a['k'] is not None else '', '', AIR))
        m = f.ask('SELECT time, title, said, kind, lat, lon FROM moments WHERE day=? AND hour=? ORDER BY kind="signal", time', *w); rows += [row(x['title'], x['said'] or at(x['time'], '%-I:%M %p'), '', BAD if x['kind'] == 'threat' else PAPER) for x in m[:12]]
        p = [(s['t'], s['la'], s['lo'])] if s['n'] and s['la'] is not None else [(x['time'], x['lat'], x['lon']) for x in m if x['lat'] is not None]
        return dict(title=f'{time.strftime("%A, %B %-d", time.strptime(day, "%Y-%m-%d"))}, {hour(h)}', text=many(n.get(w, 0), 'record') if n.get(w) else 'Nothing was collected in this hour', chips=chips, fig='grid', days=r, cell=[day, h], tint=dict((k, t) for k, _, t in KINDS)[kind], rows=rows, at=-1, spot=p[0] if p else None)
    def see_contacts(self):
        l = contacts(self.facts); names = dict(new='New', often='Regulars', gone='Gone', once='Passed once'); names['with'] = 'Goes along'; said = dict(new='First heard within the last day of the record.', often='Heard on three days or more, always in the same area.', gone='Heard on several days, but not in the last two.', once='Heard while passing.'); said['with'] = 'Heard again and again at places far apart: your own things, or something that travels with you.'
        order = ('with', 'often', 'new', 'gone', 'once'); have = {k: sum(c['sort'] == k for c in l) for k in order}; kind = self.chip.get('contacts') or next((k for k in order if have[k]), 'with'); l = [c for c in l if c['sort'] == kind]; l.sort(key=lambda c: (-c['last'] if kind in ('new', 'gone') else -c['span'] if kind == 'with' else -c['n'], c['name'] or '~')); l = l[:250]; i = min(self.sel.get('contacts', 0), max(len(l) - 1, 0))
        rows = [row(c['name'] or 'Hidden network', ', '.join(filter(None, (c['what'] or ('Bluetooth device' if c['kind'] == 'device' else ''), f'{c["span"] / 1609.344:.1f} miles apart' if (c['span'] or 0) > 700 else '', many(c['days'], 'day')))), f'{c["n"]}x', SAFE.get(c['what'], WIFI) if c['kind'] == 'wifi' else BLUE) for c in l]; v = dict(title=names[kind], text=said[kind], chips=self.chips([(k, f'{names[k]} {have[k]:,}', GOLD) for k in order], kind), rows=rows, at=i, fig='strip')
        if not l: return v | dict(fig='', text='None. ' + said[kind])
        c = l[i]; s = self.facts.ask('SELECT time t, dbm, lat, lon FROM sightings WHERE mac=? ORDER BY time' if c['kind'] == 'wifi' else 'SELECT time t, dbm, lat, lon FROM devices WHERE name=? ORDER BY time', c['key']); s = [q for q in s if q['t'] > facts.REAL]; a, b = s[0]['t'], s[-1]['t']; best = max(s, key=lambda q: q['dbm'] or -200); la = [q for q in s if q['lat'] is not None]; box = max(max((q['lat'] for q in la), default=0) - min((q['lat'] for q in la), default=0), (max((q['lon'] for q in la), default=0) - min((q['lon'] for q in la), default=0)) * .77, 1e-5)
        return v | dict(who=c['name'] or 'Hidden network', about=[f'First heard {at(c["first"])}', f'Last heard {at(c["last"])}', f'{many(c["n"], "time")} on {many(c["days"], "day")}, at best {c["dbm"]:.0f} dBm' if c['dbm'] is not None else many(c['n'], 'time')] + ([c['key']] if c['kind'] == 'wifi' else []), spots=[dict(f=(q['t'] - a) / max(b - a, 1), h=min(max(((q['dbm'] or -95) + 100) / 65, .06), 1)) for q in s[:: max(len(s) // 300, 1)]], ends=[at(a), at(b)], places=[dict(x=.5 + (q['lon'] - (max(p['lon'] for p in la) + min(p['lon'] for p in la)) / 2) * .77 / box, y=.5 - (q['lat'] - (max(p['lat'] for p in la) + min(p['lat'] for p in la)) / 2) / box) for q in la[:: max(len(la) // 200, 1)]], tint=rows[i]['tint'], spot=(best['t'], best['lat'], best['lon']))
    def see_channels(self):
        f, band = self.facts, self.chip.get('channels', '2'); low = 'channel<=14' if band == '2' else 'channel>14'; l = f.ask(f"SELECT channel, security, count(DISTINCT mac) n FROM sightings WHERE kind='wifi' AND channel>0 AND {low} GROUP BY channel, security"); home = f.ask(f'SELECT channel, avg(busy) b, count(*) n FROM airwaves WHERE {low} AND busy IS NOT NULL AND time IN (SELECT time FROM moments WHERE home=1) GROUP BY channel HAVING n>4'); busy = {q['channel']: q['b'] for q in home}; by = {}
        for q in l: by.setdefault(q['channel'], {})[q['security']] = q['n']
        chips = self.chips([('2', '2.4 GHz', GOLD), ('5', '5 GHz', GOLD)], band)
        if not by: return dict(title='No channels heard yet', chips=chips)
        top = max(sum(v.values()) for v in by.values()); weak = sum(n for v in by.values() for s, n in v.items() if s in ('Open', 'WEP', 'WPA')); full = max(by, key=lambda c: sum(by[c].values())); good = {c: busy[c] for c in busy if band == '5' or c in (1, 6, 11)}; calm = min(good, key=good.get) if len(good) > 1 else None; i = min(self.sel.get('channels', 0), len(by) - 1)
        return dict(title=f'Channel {full} is the fullest', text=(f'At home, channel {calm} is the calmest: in use {good[calm] * 100:.0f}% of the time. ' if calm else '') + f'{weak:,} networks on this band are open or badly protected.', chips=chips, fig='bars', bars=[dict(name=str(c), parts=[dict(h=by[c][s] / top, tint=SAFE[s]) for s in SAFE if by[c].get(s)], line=busy.get(c, -1.0)) for c in sorted(by)], key=[dict(name=s, tint=t) for s, t in SAFE.items() if any(v.get(s) for v in by.values())] + ([dict(name='In use at home', tint=PAPER)] if busy else []), at=i, rows=[row(f'Channel {c}', ', '.join(f'{n:,} {s}' for s, n in sorted(by[c].items(), key=lambda q: -q[1])), f'{busy[c] * 100:.0f}% in use' if c in busy else '', WIFI) for c in sorted(by)])
    def see_traffic(self):
        f = self.facts; l = f.ask('SELECT * FROM captures ORDER BY time DESC LIMIT 6'); now = self.chip.get('traffic'); c = next((c for c in l if c['id'] == now), l[0] if l else None)
        if not c: return dict(title='No recordings yet', text='On the uConsole, open Lab, Capture, and record what your own network says. The summary comes here with the next backup.')
        h = f.ask('SELECT * FROM hosts WHERE capture=? ORDER BY sent+received DESC LIMIT 60', c['id']); i = min(self.sel.get('traffic', 0), max(len(h) - 1, 0)); talks = f.ask('SELECT * FROM talks WHERE capture=? ORDER BY bytes DESC', c['id']); known = {q['ip']: q['name'] or q['ip'] for q in h}; me = h[i]['ip'] if h else ''; clear = [t for t in talks if t['clear']]
        own, far = [q['ip'] for q in h if q['local']][:12], [q['ip'] for q in h if not q['local']][:18]; top = max((t['bytes'] for t in talks), default=1); lines = [dict(a=own.index(p), b=far.index(q), w=.6 + 5 * (t['bytes'] / top) ** .4, lit=me in (p, q), tint=BAD if t['clear'] else WIFI) for t in talks for p, q in ((t['a'], t['b']), (t['b'], t['a'])) if p in own and q in far]
        n = f.ask('SELECT name, how, n FROM names WHERE capture=? AND ip=? ORDER BY n DESC LIMIT 14', c['id'], me); mine = [t for t in talks if me in (t['a'], t['b'])][:14]
        return dict(title=c['title'] or c['network'], text=f'{at(c["time"])}, {many(len(h), "host")}, {many(c["packets"], "packet")}, {size(c["bytes"])}.' + (f' {many(len(clear), "conversation")} without encryption, in red.' if clear else ' Everything seen was encrypted.'), chips=self.chips([(q['id'], at(q['time'], '%b %-d, %-I:%M %p'), GOLD) for q in l], c['id']), fig='links', left=[dict(name=known[q], lit=q == me) for q in own], right=[dict(name=known[q], lit=q == me) for q in far], lines=lines, at=i,
            rows=[row(q['name'] or q['ip'], ', '.join(filter(None, (q['ip'] if q['name'] else '', 'in your network' if q['local'] else ''))), size(q['sent'] + q['received']), GOOD if q['local'] else FOG) for q in h], who=known.get(me, ''), about=[f'Sent {size(h[i]["sent"])}, received {size(h[i]["received"])}'] + [f'{q["name"]}, {many(q["n"], "time")}' for q in n] + ([] if n else [f'{t["protocol"]} {t["port"] or ""} with {known.get(t["b"] if t["a"] == me else t["a"], "")}, {size(t["bytes"])}' for t in mine]) if h else [])
    def see_flares(self):
        f = self.facts; l = f.ask('SELECT f.*, count(t.n) n, coalesce(sum(t.done), 0) d FROM flares f LEFT JOIN tasks t ON t.flare=f.id GROUP BY f.id ORDER BY changed DESC'); i = min(self.sel.get('flares', 0), max(len(l) - 1, 0))
        if not l: return dict(title='No Flares yet', text='A Flare is a project with tasks. Start one on the uConsole; it comes here with the next backup.')
        q = l[i]; return dict(title=q['title'], text=q['goal'], fig='tasks', at=i, tasks=[dict(text=t['text'], done=bool(t['done']), note=t['note']) for t in f.ask('SELECT * FROM tasks WHERE flare=? ORDER BY n', q['id'])], who=q['repo'], rows=[row(x['title'], f'{x["d"]} of {many(x["n"], "task")} done' + (f', {x["repo"]}' if x['repo'] else ''), at(x['changed'], '%b %-d'), GOOD if x['n'] and x['n'] == x['d'] else GOLD, value=x['d'] / x['n'] if x['n'] else 0.0) for x in l])
    def see_agents(self):
        run = [sys.executable, '--mcp'] if link.PACKED else [sys.executable, str(Path(__file__).with_name('app.py')), '--mcp'] if not link.FROM else ['deck', 'mcp']; exact = link.settings().get('agents_exact', False); asked = []
        try: asked = [json.loads(l) for l in (link.HOME / 'agents.log').read_text().splitlines()[-30:]][::-1]
        except (OSError, ValueError): pass
        code = json.dumps(dict(mcpServers=dict(astrid=dict(command=run[0], args=run[1:]))), indent=2)
        return dict(title='Let an agent look into this', text='Any program that speaks MCP can ask Astrid Deck questions: search in plain words, or SQL over everything collected. It can only read. What it reads goes to the model behind it.', fig='code', code=code, at=min(self.sel.get('agents', 0), 1),
            rows=[row('Copied' if time.time() - self.copied < 4 else 'Copy the settings for the agent', 'Paste them where it keeps its MCP servers', '', GOLD, do='copy'), row('Exact places and addresses', 'On: agents get exact positions and hardware addresses' if exact else 'Off: places are rounded to about half a mile, and addresses are shortened', 'On' if exact else 'Off', GOLD if exact else FOG, do='exact')] + [row(q['tool'], q['about'], at(q['at'], '%b %-d, %-I:%M %p'), FOG) for q in asked])

    tab = pyqtProperty(str, lambda s: s.tab_, notify=changed); view = pyqtProperty('QVariantMap', lambda s: s.view_, notify=changed); tabs = pyqtProperty('QVariantList', lambda s: [dict(key=k, name=n) for k, n in TABS], constant=True)


def demo():
    import tempfile
    d = Path(tempfile.mkdtemp()); [(d / k).mkdir() for k in ('Drives', 'Captures', 'Flares')]; n = 0; L = ['WigleWifi-1.4', 'MAC']
    for day in (20, 21, 22, 23):
        for i in range(3): L.append(f'02:00:00:00:00:01,My car,[WPA2-PSK],2026-12-{day} 1{i}:00:00,6,-50,{39.7 + i * .02 + day * .001},-98.1,1,5,WIFI')
        L.append(f'02:00:00:00:00:02,Fern Lane,[ESS],2026-12-{day} 10:00:00,11,-60,39.7,-98.1,1,5,WIFI')
    L.append('02:00:00:00:00:03,Late one,[WPA2-PSK],2026-12-23 12:00:00,36,-70,39.7,-98.1,1,5,WIFI'); (d / 'Drives/drive-a.csv').write_text('\n'.join(L))
    (d / 'Captures/a.json').write_text(json.dumps(dict(time=1798047292.0, title='Desk', network='Fern Lane', link='wlan0', seconds=60, packets=9, bytes=5000, hosts=[dict(ip='10.0.0.2', mac='', name='lamp', local=True, sent=1000, received=3000, first=1, last=2), dict(ip='192.0.2.1', mac='', name='cloud.example', local=False, sent=3000, received=1000, first=1, last=2)], talks=[['10.0.0.2', '192.0.2.1', 'http', 80, 9, 4000, 1]], names=[['10.0.0.2', 'cloud.example', 'dns', 3]])))
    s = Lens(None, d); s.now(); v = s.view_; assert v['fig'] == 'grid' and len(v['days']) == 4 and v['spot'], v; s.look = s.now; s.key('up'); s.key('left'); assert s.view_['cell'][1] == v['cell'][1] - 1; s.key('x'); assert s.chip['timeline'] == 'sightings'
    c = {q['name']: q['sort'] for q in contacts(s.facts)}; assert c == {'My car': 'with', 'Fern Lane': 'often', 'Late one': 'new'}, c
    for t, _ in TABS: s.tab_ = t; s.now(); assert s.view_['title'], t; s.key('down'); s.key('up')
    s.tab_ = 'traffic'; s.now(); assert s.view_['lines'][0]['tint'] == BAD and 'cloud.example, 3 times' in s.view_['about'] and 'without encryption' in s.view_['text']; s.tab_ = 'channels'; s.chip['channels'] = '5'; s.now(); assert s.view_['title'] == 'Channel 36 is the fullest'; print('lens ok')


if __name__ == '__main__':
    from PyQt6.QtCore import QCoreApplication; app = QCoreApplication([]); demo(); s = Lens()
    for t, _ in TABS: s.tab_ = t; q = time.time(); s.now(); v = s.view_; print(f'{t}: {time.time() - q:.2f} s, {len(v["rows"])} rows, {[c["name"] for c in v["chips"]][:0]}{len(str(v))} characters')
