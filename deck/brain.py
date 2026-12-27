"""Looks things up and finds patterns in everything that was collected. Word lists, statistics and scikit-learn on this Mac:
no language model, nothing leaves the computer."""
import math, re, time
from collections import Counter, defaultdict
from datetime import datetime, timedelta

import numpy as np

import intel

KIND = {'wifi': 'Wi-Fi networks', 'cell': 'Mobile towers', 'device': 'Bluetooth devices', 'sound': 'Sounds', 'moment': 'Moments', 'photo': 'Photos', 'words': 'Words', 'camera': 'Camera events'}
TINT = {'wifi': 0x82A9F2, 'cell': 0x9FB0CC, 'device': 0xF6E37E, 'sound': 0xE0508C, 'moment': 0xF2F2F3, 'photo': 0xC4C4C8, 'words': 0xFF7DB4, 'camera': 0x7FE3C4}
SAID = {'wifi': 'wifi wi-fi network networks router routers hotspot hotspots ssid', 'cell': 'tower towers cell cells mast masts lte', 'device': 'bluetooth device devices gadget gadgets', 'sound': 'sound sounds noise noises', 'moment': 'moment moments', 'photo': 'photo photos picture pictures', 'words': 'word words said heard talk', 'camera': 'camera cameras blink detection detections plate plates'}
SAID = {w: k for k, ws in SAID.items() for w in ws.split()}
SEEN = {'person': 'Person', 'people': 'Person', 'someone': 'Person', 'anyone': 'Person', 'car': 'Car', 'truck': 'Truck', 'van': 'Van', 'bus': 'Bus', 'motorcycle': 'Motorcycle', 'bicycle': 'Bicycle', 'bike': 'Bicycle', 'dog': 'Dog', 'cat': 'Cat', 'package': 'Package', 'parcel': 'Package', 'vehicle': 'Vehicle'}
ORDER = {'loudest': ('loud', 1), 'quietest': ('loud', 0), 'strongest': ('dbm', 1), 'weakest': ('dbm', 0), 'newest': ('t', 1), 'latest': ('t', 1), 'last': ('t', 1), 'recent': ('t', 1), 'oldest': ('t', 0), 'earliest': ('t', 0), 'first': ('t', 0), 'closest': ('d', 0), 'nearest': ('d', 0)}
IDLE = set('a an the in on at of for to from and or with was were is are be been me my i you it that this those these there any all show find list how many much what which when where who did do does have has had see seen around by come came go went pass passed drive drove ever most some time times today\'s please place places spot spots street streets thing things anything everything'.split())
DAYS = 'monday tuesday wednesday thursday friday saturday sunday'.split()


def clock(s, half=None):
    """'3', '3:30', '3 pm', 'noon' -> minutes after midnight."""
    s = s.strip()
    if s in ('noon', 'midday'): return 720
    if s == 'midnight': return 0
    m = re.fullmatch(r'(\d{1,2})(?::(\d\d))?\s*(am|pm)?', s)
    if not m or int(m[1]) > 23: return None
    h, half = int(m[1]), m[3] or half
    if half: h = h % 12 + (12 if half == 'pm' else 0)
    return h * 60 + int(m[2] or 0)


def understand(q, now=None):
    """What a question asks for, in parts: kinds, words, a stretch of time, hours of the day, a place, an order. `chips` says it back."""
    s = ' ' + re.sub(r'[?!,"]|\.(?!\d)', ' ', q.lower()).replace('license', 'licence').replace('wi fi', 'wifi') + ' '; now = datetime.fromtimestamp(now or time.time()); day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    r = dict(kinds=set(), seen=set(), words=[], a=None, b=None, h0=None, h1=None, near=None, far=300, order=None, chips=[]); C = r['chips'].append
    def take(p, f):
        nonlocal s
        m = re.search(p, s)
        if m and f(m) is not False: s = s[:m.start()] + ' ' + s[m.end():]
    T = r'(\d{1,2}(?::\d\d)?\s*(?:am|pm)?|noon|midday|midnight)'; say = lambda m: (datetime(2000, 1, 1) + timedelta(minutes=m)).strftime('%-I:%M %p').replace(':00', '')
    def hours(a, b, text=None):
        if a is None or b is None: return False
        r['h0'], r['h1'] = a, b; C(text or (f'After {say(a)}' if b == 1440 else f'Before {say(b)}' if a == 0 else f'{say(a)} to {say(b)}'))
    def span(a, b, text): r['a'], r['b'] = a.timestamp(), b.timestamp(); C(text)
    def dated(m):
        for f in ('%B %d', '%b %d'):
            try: d = datetime.strptime(f'{m[1]} {m[2]} {now.year}', f + ' %Y')
            except ValueError: continue
            d = d.replace(year=now.year - 1) if d > now else d; span(d, d + timedelta(1), d.strftime('%B %-d')); return
        return False
    take(r'\b(?:between|from)\s+' + T + r'\s+(?:and|to|until)\s+' + T + r'(?=\s)', lambda m: hours(clock(m[1], (re.search('am|pm', m[2]) or [None])[0]), clock(m[2])))
    take(r'\b(?:after|since)\s+' + T + r'(?=\s)', lambda m: hours(clock(m[1]), 1440)); take(r'\b(?:before|until)\s+' + T + r'(?=\s)', lambda m: hours(0, clock(m[1])))
    take(r'\b(?:at|around)\s+(\d{1,2}(?::\d\d)?\s*(?:am|pm)|noon|midnight)(?=\s)', lambda m: hours(max(clock(m[1]) - 30, 0), min(clock(m[1]) + 30, 1440)))
    take(r'\b(?:last|past)\s+(\d+)?\s*(hour|day|week)s?\b', lambda m: span(now - timedelta(**{m[2] + 's': int(m[1] or 1)}), now, f'Last {m[1] + " " if m[1] else ""}{m[2]}{"s" if int(m[1] or 1) > 1 else ""}'))
    take(r'\blast night\b', lambda m: span(day - timedelta(hours=6), day + timedelta(hours=6), 'Last night')); take(r'\btonight\b', lambda m: span(day + timedelta(hours=18), day + timedelta(hours=30), 'Tonight'))
    take(r'\byesterday\b', lambda m: span(day - timedelta(1), day, 'Yesterday')); take(r'\btoday\b', lambda m: span(day, day + timedelta(1), 'Today'))
    take(r'\b(?:this )?(morning|afternoon|evening|night)s?\b', lambda m: hours(*{'morning': (300, 720), 'afternoon': (720, 1020), 'evening': (1020, 1320), 'night': (1260, 1440)}[m[1]], m[1].capitalize()))
    take(r'\b(?:on |last )?(' + '|'.join(DAYS) + r')s?\b', lambda m: span(*(lambda d: (d, d + timedelta(1)))(day - timedelta((day.weekday() - DAYS.index(m[1])) % 7)), m[1].capitalize())); take(r'\b(?:on )?([a-z]{3,9}) (\d{1,2})(?:st|nd|rd|th)?\b', dated)
    take(r'\bwithin (\d+)\s*(m|metres|meters|km|feet|ft|miles?)\b', lambda m: r.update(far=float(m[1]) * {'m': 1, 'k': 1000, 'f': .3048}.get(m[2][0], 1) * (1609 if m[2].startswith('mile') else 1)))
    take(r'\b(?:near|at|around|close to|by)\s+(home|here)\b', lambda m: r.update(near=m[1])); take(r'\b(?:near|along|close to)\s+(?!me\b)((?:[\w\'-]+ ?){1,4}?)(?=\s*$|\s+(?:with|after|before|between|that)\b)', lambda m: r.update(near=m[1].strip())); take(r'\bnear me\b', lambda m: r.update(near='here'))
    for w in s.split():
        one = w[:-1] if w.endswith('s') and w[:-1] in SEEN else w
        if one in SEEN: r['seen'].add(SEEN[one]); r['kinds'].add('camera')
        elif w in SAID: r['kinds'].add(SAID[w]); r.update(plate=True) if w.startswith('plate') else None
        elif w in ORDER: r['order'] = ORDER[w]; r['kinds'].add('sound') if ORDER[w][0] == 'loud' else None; C(w.capitalize() + ' first')
        elif w in ('loud', 'quiet'): r['order'] = ('loud', w == 'loud'); r['kinds'].add('sound'); C('Loudest first' if w == 'loud' else 'Quietest first')
        elif w not in IDLE and w not in ('licence', 'number'): r['words'].append(w)
    r['chips'] = [KIND[k] for k in KIND if k in r['kinds'] and not (k == 'camera' and r['seen'])] + sorted(r['seen']) + ['\u201c' + w + '\u201d' for w in r['words']] + r['chips']; return r


class Brain:
    def __init__(self, world, events=()):
        """`events`: what the cameras saw, as (time, kind, camera, detail, id, picture)."""
        self.w = w = world; self.rows = []; self.found, self.map = [], {}; m = w.moments and [q for q in w.things if q[0] == 'moment']
        for i, (k, name, detail, x, y, z, t, tint) in enumerate(w.things): self.rows.append(dict(i=i, kind=k, name=name or 'No name', detail=detail, x=x, z=z, t=w.t0 + t, tint=tint))
        had = {(r['name'], round(r['x'] / 200), round(r['z'] / 200)) for r in self.rows if r['kind'] == 'wifi'}
        for q in w.moments:  # networks noted in a moment but not on a drive, such as those at home
            for name, safe, mhz, ch, dbm in q.get('nets', ()):
                k = (name, round(q['x'] / 200), round(q['z'] / 200))
                if name and k not in had: had.add(k); self.rows.append(dict(i=-1, kind='wifi', name=name, detail=f'Wi-Fi {"2.4 GHz" if mhz < 3000 else "5 GHz" if mhz < 5950 else "6 GHz"}, {safe or "Open"}, channel {ch}, {dbm:.0f} dBm', x=q['x'], z=q['z'], t=w.t0 + q['t'], tint=intel.SAFE.get(safe, TINT['wifi'])))
        self.guest = getattr(w, 'guest', False); self.home = self.stays()[0] if not w.empty and not self.guest else None  # someone else's survey: where they live or go is not looked for
        for t, kind, camera, detail, n, pic in events: self.rows.append(dict(i=-1, event=n, picture=pic, kind='camera', name=kind, detail=', '.join(filter(None, (detail, camera))), x=self.home['x'] if self.home else 0.0, z=self.home['z'] if self.home else 0.0, t=t, tint=TINT['camera']))
        self.text = [f'{r["name"]} {r["detail"]}'.lower() for r in self.rows]; self.t = np.array([r['t'] for r in self.rows]); self.xz = np.array([(r['x'], r['z']) for r in self.rows]).reshape(-1, 2); self.kind = np.array([r['kind'] for r in self.rows]); self.near_ = None
        lt = np.array([time.localtime(t)[3:5] for t in self.t]).reshape(-1, 2); self.minute = lt[:, 0] * 60 + lt[:, 1]; n = lambda p: np.array([float((re.search(p, s) or [0, 'nan'])[1]) for s in self.text]); self.val = dict(loud=n(r'(\d+) db on average'), dbm=n(r'(-\d+) dbm'), t=self.t)

    # --- looking up
    def spot(self, name, here):
        """A place by its name: home, here, a named place, or a street."""
        if name == 'home': return ('home', [(self.home['x'], self.home['z'])]) if self.home else None
        if name == 'here': return 'here', [here]
        w = self.w; p = [(n, [(x, z)]) for n, x, z in getattr(w, 'places', []) if name in n.lower()] or [(n, q) for n, q in getattr(w, 'named', []) if name in n.lower()]
        if not p: return None
        return min((n for n, _ in p), key=len) if len({n for n, _ in p}) == 1 else name.title(), np.concatenate([np.asarray(q, float) for _, q in p])
    def search(self, q, here=(0.0, 0.0), now=None, most=300):
        u = understand(q, now); ok = np.ones(len(self.rows), bool); d = None
        if not len(self.rows) or not q.strip(): return dict(rows=[], n=0, chips=[], kinds=[], when=[], text='')
        if u['near']:
            s = self.spot(u['near'], here)
            if s: d = np.min([np.hypot(*(self.xz - p).T) for p in np.asarray(s[1])[:: max(len(s[1]) // 60, 1)]], 0); ok &= d < u['far']; u['chips'].append(f'Within {u["far"]:.0f} m of {s[0]}')
            else: u['words'] += u['near'].split(); u['chips'].append(f'\u201c{u["near"]}\u201d')
        if u['order'] and u['order'][0] == 'd' and d is None: d = np.hypot(*(self.xz - np.array(here)).T)
        if u['kinds']: ok &= np.isin(self.kind, list(u['kinds']))
        if u['seen']: v = {'Car', 'Truck', 'Van', 'Bus', 'Motorcycle'} if 'Vehicle' in u['seen'] else set(); ok &= np.array([r['kind'] != 'camera' or r['name'] in u['seen'] | v for r in self.rows])
        if u.get('plate'): ok &= np.array([r['kind'] != 'camera' or 'plate' in s for r, s in zip(self.rows, self.text)])
        if u['a']: ok &= (self.t >= u['a']) & (self.t < u['b'])
        if u['h0'] is not None: ok &= (self.minute >= u['h0']) & (self.minute < u['h1'])
        for x in u['words']: f = x[:-1] if len(x) > 4 and x.endswith('s') and not x.endswith('ss') else x; ok &= np.array([f in s for s in self.text])
        i = np.flatnonzero(ok); k = u['order']; v = d if k and k[0] == 'd' else self.val[k[0]] if k else None
        if v is not None: i = i[~np.isnan(v[i])]; i = i[np.argsort(-v[i] if k[1] else v[i], kind='stable')]
        else: i = np.array(sorted(i, key=lambda j: (not all(x in self.rows[j]['name'].lower() for x in u['words']), self.rows[j]['name'] == 'No name', -self.t[j])), int)
        n = Counter(self.kind[i]); r = dict(rows=[self.row(j, d) for j in i[:most]], n=len(i), chips=u['chips'], kinds=[dict(key=a, name=KIND[a], n=n[a], tint=TINT[a]) for a in KIND if n[a]], when=self.when(i)); r['text'] = self.sentence(i, u, r); return r
    def row(self, j, d=None): r = self.rows[j]; return dict(r, j=int(j), when=time.strftime('%b %-d, %-I:%M %p', time.localtime(r['t'])), where=self.street(r['x'], r['z']) if r['kind'] != 'camera' else '', away=round(float(d[j])) if d is not None else -1)
    def when(self, i, n=96):
        """How many there are over the whole time, by kind: what the little chart shows."""
        if not len(i): return []
        a, b = float(self.t.min()), float(self.t.max()) + 1; h = {k: np.histogram(self.t[i[self.kind[i] == k]], n, (a, b))[0] for k in set(self.kind[i])}; top = max(sum(h.values()).max(), 1); return [dict(f=c / n, parts=[dict(h=float(v[c] / top), tint=TINT[k]) for k, v in h.items() if v[c]]) for c in range(n) if any(v[c] for v in h.values())]
    def sentence(self, i, u, r):
        if not len(i): return 'Nothing matches that.'
        k = r['kinds'][0]; what = f'{len(i):,} ' + (k['name'].lower().replace('wi-fi', 'Wi-Fi').replace('bluetooth', 'Bluetooth') if len(r['kinds']) == 1 else 'things'); what = re.sub(r's$', '', what) if len(i) == 1 else what; t = self.t[i]; f = lambda x: time.strftime('%b %-d, %-I:%M %p', time.localtime(x)); s = f'{what}, ' + (f'at {f(t[0])}' if len(i) == 1 else f'from {f(t.min())} to {f(t.max())}'); p = Counter(filter(None, (self.street(*self.xz[j]) for j in i[:: max(len(i) // 400, 1)] if self.kind[j] != 'camera'))).most_common(1)
        if p and len(i) > 3: s += f'. Most are near {p[0][0]}'
        return s + '.'
    def street(self, x, z):
        """The nearest named street, or nothing when none is within 80 metres."""
        w = self.w
        if not getattr(w, 'named', None): return ''
        if not hasattr(self, 'tree'):
            from scipy.spatial import cKDTree
            self.tree = cKDTree(np.concatenate([q for _, q in w.named])); self.who = np.repeat(np.arange(len(w.named)), [len(q) for _, q in w.named])
        d, j = self.tree.query((x, z)); return w.named[self.who[j]][0] if d < 80 else ''
    def like(self, j, n=30):
        """Things whose name and description read most like this one."""
        from sklearn.feature_extraction.text import TfidfVectorizer
        if self.near_ is None: self.near_ = TfidfVectorizer(analyzer='char_wb', ngram_range=(3, 4), sublinear_tf=True).fit_transform(self.text)
        s = (self.near_ @ self.near_[j].T).toarray().ravel(); s[j] = -1; i = [int(k) for k in np.argsort(-s)[:n] if s[k] > .15]; c = Counter(self.kind[i]) if i else {}
        return dict(rows=[self.row(k) for k in i], n=len(i), chips=[f'Like \u201c{self.rows[j]["name"]}\u201d'], kinds=[dict(key=a, name=KIND[a], n=c[a], tint=TINT[a]) for a in KIND if c.get(a)], when=self.when(np.array(i, int)), text=f'{len(i)} things that read most like {self.rows[j]["name"]}.')

    # --- patterns
    def stays(self):
        """Places where time was spent: positions close together (DBSCAN), longest stay first."""
        from sklearn.cluster import DBSCAN
        w = self.w; dt = np.clip(np.diff(w.ft, append=w.ft[-1]), 0, 900); xz = np.stack([w.fx, w.fz], -1); cell = np.round(xz / 25); u, inv = np.unique(cell, axis=0, return_inverse=True); inv = inv.ravel(); spent = np.bincount(inv, dt); keep = spent > 120
        if not keep.any(): keep = spent >= spent.max()
        lab = np.full(len(u), -1); lab[keep] = DBSCAN(eps=60, min_samples=1).fit_predict(u[keep] * 25); out = []
        for k in range(lab.max() + 1):
            m = lab[inv] == k; c = np.average(xz[m], axis=0, weights=dt[m] + 1e-6); out.append(dict(x=float(c[0]), z=float(c[1]), spent=float(dt[m].sum()), t=float(w.t0 + w.ft[m][0])))
        out.sort(key=lambda s: -s['spent']); at = [(m['x'], m['z']) for m in w.moments if m.get('home')]  # where the phone itself said it was home
        if at: x, z = np.median(np.array(at), 0); out.sort(key=lambda s: math.hypot(s['x'] - x, s['z'] - z) > 150)
        return out
    def study(self):
        """Every pattern, most useful first, and the map of likenesses. A pattern that has nothing to say stays away."""
        if self.w.empty: return self
        for f in (self.odd, self.routers, self.families) if self.guest else (self.moving, self.odd, self.routers, self.noisy, self.staying, self.rhythm, self.families):
            r = f()
            if r: self.found.append(r)
        return self
    def moving(self):
        """The same transmitter around you again and again at places far apart, over ten minutes or more: yours, or something that follows you. Whatever only passed by stays out."""
        w = self.w; at = defaultdict(list)
        for c in intel.rows('Drives/*.csv', w.data):
            if len(c) == 11 and c[10] == 'WIFI' and intel.num(c[6]) == intel.num(c[6]): at[c[0], c[1]].append((intel.num(c[6]), intel.num(c[7]), c[3]))
        out = []
        for (mac, name), p in at.items():
            if len(p) < 3 or len({q[2][:15] for q in p}) < 2: continue
            x, z = w.flat([q[0] for q in p], [q[1] for q in p]); far = float(np.hypot(x.max() - x.min(), z.max() - z.min()))
            if far > 700: out.append((far, len(p), name or 'No name'))
        best = {}
        for far, n, name in out: best[name] = max(best.get(name, (0, 0)), (far, n))
        r = sorted(best.items(), key=lambda q: (-q[1][1], -q[1][0]))[:8]
        if r: return dict(key='moving', title='Something stayed with you' if len(best) == 1 else f'{len(best)} things stayed with you', text='Heard around you again at places far apart. Usually your own phone or car; if you do not know it, it is worth a look.', rows=[self.link(n, f'{a / 1609.344:.1f} miles between places, heard {k} times') for n, (a, k) in r])
    def link(self, name, detail, kind='wifi'):
        j = next((j for j, r in enumerate(self.rows) if r['name'] == name and r['kind'] == kind), -1); return dict(name=name, detail=detail, j=j, tint=self.rows[j]['tint'] if j >= 0 else TINT[kind])
    def nets(self):
        """What is known about each network in numbers, and its hardware address, in the order of the rows."""
        if not hasattr(self, 'nets_'):
            w = self.w; best = {}
            for c in intel.rows('Drives/*.csv', w.data):
                if len(c) == 11 and c[10] == 'WIFI' and re.fullmatch(r'(?i)[0-9a-f]{2}(:[0-9a-f]{2}){5}', c[0]) and intel.num(c[5]) == intel.num(c[5]) and (c[0] not in best or intel.num(c[5]) > best[c[0]][2]): best[c[0]] = (c[1], c[2], intel.num(c[5]), intel.num(c[4], 0), intel.num(c[6]), intel.num(c[7]))
            self.nets_ = [(int(m.replace(':', ''), 16), *v) for m, v in best.items()]
        return self.nets_
    def odd(self):
        """Networks unlike the rest, by an isolation forest, each with the property that sets it apart."""
        from sklearn.ensemble import IsolationForest
        q = self.nets()
        if len(q) < 100: return
        vendor = Counter(m >> 24 for m, *_ in q); same = Counter(n[1] for n in q); rank = {'Open': 0, 'WEP': 0, 'WPA': 1, 'WPA2': 2, 'Enterprise': 3, 'WPA3': 3}
        X = np.array([(rank[intel.security(a)], c if c <= 14 else 20 + c / 20, c, d, len(n), sum(ch.isdigit() for ch in n) / max(len(n), 1), sum(not ch.isalnum() and ch not in ' -_.' for ch in n), math.log(vendor[m >> 24]), math.log(same[n]) if n else 0, 'WPS' in a) for m, n, a, d, c, la, lo in q], float); f = IsolationForest(n_estimators=200, random_state=1).fit(X); s = f.score_samples(X); med = np.median(X, 0); mad = np.maximum(np.std(X, 0), 1e-6); why = ['how it is protected', 'its band', 'its channel', 'how strong it is', 'the length of its name', 'the digits in its name', 'the signs in its name', 'its rare maker', 'how often its name occurs', 'its quick-connect button']; out, had = [], set()
        for i in np.argsort(s):
            n = q[i][1]
            if not n or n in had: continue
            had.add(n); z = np.abs(X[i] - med) / mad; z[2] *= .5; out.append(self.link(n, f'Stands out by {why[int(z.argmax())]}. {intel.security(q[i][2])}, channel {q[i][4]:.0f}, {q[i][3]:.0f} dBm'))
            if len(out) == 8: break
        weak = sum(intel.security(n[2]) in ('Open', 'WEP') for n in q); return dict(key='odd', title='Networks unlike the others', text=f'Compared with {len(q):,} networks by ten properties. {weak:,} of all are open to anyone.', rows=out)
    def routers(self):
        """Networks whose hardware addresses are neighbours and that stand together are one box with several names (DBSCAN)."""
        from sklearn.cluster import DBSCAN
        q = [n for n in self.nets() if n[5] == n[5]]
        if len(q) < 20: return
        x, z = self.w.flat([n[5] for n in q], [n[6] for n in q]); m = np.array([n[0] & 0xFFFDFFFFFFFF & ~0x020000000000 for n in q], np.int64); m = m & 0xFFFFFFFFFF; X = np.stack([x / 90, z / 90, (m >> 24) * 50.0, (m & 0xFFFFFF) / 16.0], -1); lab = DBSCAN(eps=1.0, min_samples=2).fit_predict(X); g = defaultdict(list)
        for l, n in zip(lab, q):
            if l >= 0: g[l].append(n[1] or 'No name')
        n = len(set(lab) - {-1}) + int((lab == -1).sum()); big = sorted({tuple(sorted(set(v))) for v in g.values() if len(set(v) - {'No name'}) > 1}, key=lambda v: (-len(v), v))[:8]
        if big: return dict(key='routers', title=f'{len(q):,} networks are about {n:,} devices', text='Several names often come from one box, such as a home network and its guest network.', rows=[self.link(v[0] if v[0] != 'No name' else v[1], ', '.join(v)[:90]) for v in big])
    def noisy(self):
        """The loudest and the quietest streets, from the energy of every measurement near them."""
        s = [(self.street(r['x'], r['z']), v, r['name'], j) for j, (r, v) in enumerate(zip(self.rows, self.val['loud'])) if r['kind'] == 'sound' and v == v]; g = defaultdict(list)
        for n, v, k, j in s:
            if n: g[n].append((v, k, j))
        g = {n: v for n, v in g.items() if len(v) >= 5}
        if len(g) < 2: return
        e = lambda v: 10 * math.log10(np.mean([10 ** (a[0] / 10) for a in v])); o = sorted(g, key=lambda n: -e(g[n])); c = lambda n: dict(name=n, detail=f'{e(g[n]):.0f} dB, mostly {Counter(a[1] for a in g[n]).most_common(1)[0][0].lower()}', j=max(g[n])[2], tint=int(sum(int(x * 255) << b for x, b in zip(intel.hue(intel.loud(np.array([e(g[n])])))[0][:3], (16, 8, 0)))))
        return dict(key='noisy', title=f'{o[0]} is the loudest street', text=f'{o[-1]} is the quietest of {len(g)} streets with enough measurements.', rows=[c(n) for n in (o[:4] + o[-3:] if len(o) > 7 else o)])
    def staying(self):
        s = [q for q in self.stays() if q['spent'] > 600][:6]
        if s: name = lambda q: self.street(q['x'], q['z']) or 'Away from named streets'; return dict(key='staying', title=f'{len(s)} places where you stayed' if len(s) > 1 else 'One place where you stayed', text='Positions close together for more than ten minutes. The first counts as home when you ask for things near home.', rows=[dict(name=('Home, ' if k == 0 else '') + name(q), detail=(f'{q["spent"] / 3600:.1f} hours' if q['spent'] > 5400 else f'{q["spent"] / 60:.0f} minutes') + time.strftime(', first %b %-d at %-I:%M %p', time.localtime(q['t'])), j=int(np.argmin(np.hypot(*(self.xz - (q['x'], q['z'])).T) + 1e9 * (self.kind == 'camera'))), tint=0xD8B56A) for k, q in enumerate(s)])
    def rhythm(self):
        """When the cameras see what: the usual hour of each kind and of each number plate, with how regular it is (circular statistics)."""
        g = defaultdict(list)
        for j, r in enumerate(self.rows):
            if r['kind'] != 'camera': continue
            g[r['name']].append(j); p = re.search(r'plate (\w+)', r['detail'])
            if p: g['Plate ' + p[1]].append(j)
        out = []
        for n, js in g.items():
            if len(js) < 4: continue
            a = self.minute[js] / 1440 * 2 * math.pi; c = np.exp(1j * a).mean(); h = np.angle(c) % (2 * math.pi) / (2 * math.pi) * 24; k = abs(c); out.append((k, dict(name=n, detail=f'{len(js)} times, ' + (f'usually around {datetime(2000, 1, 1, int(h) % 24):%-I %p}' if k > .6 else 'at any hour'), j=js[-1], tint=TINT['camera'])))
        if out: return dict(key='rhythm', title='What comes when', text='The usual hour of everything your cameras have seen at least four times.', rows=[r for _, r in sorted(out, key=lambda q: -q[0])[:8]])
    def families(self, most=1200 if intel.SMALL else 2600):
        """A map where alike things lie together: names and properties as text, squeezed (SVD, t-SNE) and grouped (HDBSCAN)."""
        from sklearn.cluster import HDBSCAN
        from sklearn.decomposition import TruncatedSVD
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.manifold import TSNE
        i = [j for j, r in enumerate(self.rows) if r['name'] != 'No name' and r['kind'] in ('wifi', 'device', 'camera')]
        if len(i) < 60: return
        every, bare = i, lambda i: [re.sub(r'\d', '0', self.rows[j]['name'].lower()) for j in i]; i = [i[int(k)] for k in np.linspace(0, len(i) - 1, min(len(i), most))]; V = TfidfVectorizer(analyzer='char_wb', ngram_range=(2, 4), sublinear_tf=True, min_df=2); T = V.fit_transform(bare(i)); D = TruncatedSVD(min(24, T.shape[1] - 1), random_state=1); unit = lambda S: S / (np.linalg.norm(S, axis=1, keepdims=True) + 1e-6); S = unit(D.fit_transform(T))
        turns = 'max_iter' if 'max_iter' in TSNE().get_params() else 'n_iter'  # Debian's version still has the old name
        P = TSNE(2, init='pca', perplexity=min(30, len(i) // 4), random_state=1, **{turns: 600}).fit_transform(np.hstack([S, np.array([[.5 * (self.rows[j]['kind'] == k) for k in ('wifi', 'device', 'camera')] for j in i])])); P = (P - P.min(0)) / np.ptp(P, 0); lab = HDBSCAN(min_cluster_size=14, min_samples=4, copy=True).fit_predict(P); groups = []
        for l in range(lab.max() + 1):
            m = np.flatnonzero(lab == l); c = Counter(re.sub(r'[\W\d_]+$', '', re.split(r'[-_ ]', self.rows[i[k]]['name'])[0]) for k in m); c.pop('', None); n, k = c.most_common(1)[0] if c else ('', 0)
            if k >= .35 * len(m) and len(n) > 1: groups.append(dict(name=n, n=len(m), x=float(np.median(P[m, 0])), y=float(np.median(P[m, 1])), j=i[int(m[0])]))
        from scipy.spatial import cKDTree
        self.near = every, cKDTree(S).query(unit(D.transform(V.transform(bare(every)))))[1]; merged = {}  # the map holds a part of them; for all of them, the one on the map most like it
        for g in sorted(groups, key=lambda g: -g['n']): merged.setdefault(g['name'].lower(), g)
        g = list(merged.values()); self.map = dict(x=P[:, 0].tolist(), y=P[:, 1].tolist(), j=i, tint=[self.rows[j]['tint'] for j in i], groups=g[:26])
        if g: return dict(key='families', title=f'{len(g)} families of names', text='Names that follow the same pattern, usually one provider or one maker. The map shows them side by side.', rows=[dict(name=q['name'], detail=f'{q["n"]} with names like this', j=q['j'], tint=self.rows[q['j']]['tint']) for q in g[:8]])


def demo():
    n = datetime(2026, 12, 23, 18, 0).timestamp(); u = understand('How many open networks near home yesterday between 1 and 3 pm?', n)
    assert u['kinds'] == {'wifi'} and u['words'] == ['open'] and u['near'] == 'home' and (u['h0'], u['h1']) == (780, 900) and u['b'] - u['a'] == 86400 and datetime.fromtimestamp(u['a']).day == 22, u
    u = understand('red cars after 5pm on monday', n); assert u['seen'] == {'Car'} and u['words'] == ['red'] and u['h0'] == 1020 and datetime.fromtimestamp(u['a']).day == 21, u
    u = understand('loudest places along Eagle Street', n); assert u['order'] == ('loud', 1) and u['near'] == 'eagle street', u; assert understand('plate ABC 1234 last 2 days', n)['words'] == ['abc', '1234']; assert understand('december 20 photos', n)['kinds'] == {'photo'}
    class W: pass
    w = W(); w.empty = False; w.moments = []; w.t0 = n - 7200; w.ft = np.arange(0, 7200, 10.0); w.fx = np.where(w.ft < 5000, 0, (w.ft - 5000) * 2.0); w.fz = np.zeros(720); w.named = [('Main Street', np.stack([np.arange(0, 5000, 20.0), np.zeros(250)], -1))]; w.places = []; w.data = None
    w.things = [('wifi', f'NET-{i}', 'Wi-Fi 2.4 GHz, ' + ('Open' if i % 5 == 0 else 'WPA2') + f', channel 6, -{40 + i} dBm', i * 40.0, 5, 0.0, 60.0 * i, 0x82A9F2) for i in range(100)]
    b = Brain(w, [(n - 86400 * k - 3600, 'Car', 'Driveway', 'plate ABC1234', k, '') for k in range(5)]); r = b.search('open networks near home', now=n); assert r['n'] == 2 and r['kinds'][0]['n'] == 2, r['n']; assert b.search('strongest network', now=n)['rows'][0]['name'] == 'NET-0'
    assert b.search('cars today', now=n)['n'] == 1 and b.search('plate abc1234', now=n)['n'] == 5 and b.search('zebra', now=n)['text'] == 'Nothing matches that.'; assert b.home['x'] < 60 and b.street(400, 30) == 'Main Street' and b.like(3)['n'] > 5; q = b.rhythm(); assert q['rows'][0]['detail'].endswith('around 5 PM'), q; print('brain ok')


if __name__ == '__main__':
    import link
    demo(); t = time.time(); w = intel.World(link.DATA, link.PHOTOS); b = Brain(w); print(f'{len(b.rows)} rows after {time.time() - t:.1f} s'); t = time.time(); b.study(); print(f'patterns after {time.time() - t:.1f} s')
    for f in b.found: print('\n' + f['title'] + '\n  ' + f['text']); [print('   ', r['name'], '|', r['detail'], '|', r['j']) for r in f['rows'][:5]]
    for q in ('open networks near home', 'loudest places', 'bluetooth speakers', 'networks along eagle street after 1 pm', 'strongest towers'): t = time.time(); r = b.search(q); print(f'\n{q}: {r["chips"]} {r["text"]} ({(time.time() - t) * 1000:.0f} ms)'); [print('   ', x['name'], '|', x['detail'], '|', x['where']) for x in r['rows'][:3]]
