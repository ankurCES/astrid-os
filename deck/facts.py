"""Everything collected as one small database (SQLite, in memory), made anew from the files whenever they change. The files stay the truth; this is for questions.
The Analysis pages (lens.py) and the server for agents (mcp.py) both ask it. Nothing here can change what was collected."""
import csv, glob, json, os, re, sqlite3, threading, time
from datetime import datetime, timezone
from pathlib import Path

REAL = 1577836800  # a clock from before 2020 was never set
TABLES = dict(
    sightings=('Wi-Fi networks, mobile towers and other transmitters, once per drive and transmitter at the place where they were strongest', 'time REAL, day TEXT, hour INTEGER, kind TEXT, mac TEXT, name TEXT, security TEXT, channel INTEGER, dbm REAL, lat REAL, lon REAL, drive TEXT, device TEXT'),
    devices=('Bluetooth and mesh devices with a name, once per moment they were heard in', 'time REAL, day TEXT, hour INTEGER, name TEXT, what TEXT, dbm REAL, lat REAL, lon REAL, moment TEXT'),
    nearby=('Networks heard in a moment, also while standing still', 'time REAL, day TEXT, hour INTEGER, name TEXT, security TEXT, channel INTEGER, mhz INTEGER, dbm REAL, lat REAL, lon REAL'),
    airwaves=('How busy each Wi-Fi channel was: share of the time in use, and devices joined', 'time REAL, day TEXT, hour INTEGER, channel INTEGER, width INTEGER, dbm REAL, busy REAL, joined INTEGER'),
    moments=('Moments the device noted by itself. home is 1 when it was in its own network', 'time REAL, day TEXT, hour INTEGER, kind TEXT, title TEXT, said TEXT, lat REAL, lon REAL, home INTEGER, battery INTEGER'),
    aircraft=('Aircraft overhead in a moment', 'time REAL, day TEXT, hour INTEGER, name TEXT, type TEXT, feet INTEGER, knots INTEGER, km REAL, dir INTEGER'),
    sounds=('How loud it was and what it sounded like. Levels only, never recordings', 'time REAL, day TEXT, hour INTEGER, db REAL, peak REAL, seconds REAL, sound TEXT, lat REAL, lon REAL'),
    words=('Single words that were heard, with their theme', 'time REAL, day TEXT, hour INTEGER, language TEXT, kind TEXT, word TEXT, theme TEXT, n INTEGER, said TEXT, lat REAL, lon REAL'),
    photos=('Photos and videos, and what was recognised in them', 'time REAL, day TEXT, hour INTEGER, file TEXT, kind TEXT, camera TEXT, seen TEXT, lat REAL, lon REAL'),
    captures=('Recordings of network traffic on your own network: one row each', 'id TEXT, time REAL, day TEXT, hour INTEGER, title TEXT, network TEXT, link TEXT, seconds REAL, packets INTEGER, bytes INTEGER'),
    hosts=('Who took part in a capture', 'capture TEXT, ip TEXT, mac TEXT, name TEXT, local INTEGER, sent INTEGER, received INTEGER, first REAL, last REAL'),
    talks=('Who talked with whom in a capture, and in which protocol', 'capture TEXT, a TEXT, b TEXT, protocol TEXT, port INTEGER, packets INTEGER, bytes INTEGER, clear INTEGER'),
    names=('Names looked up or called in a capture', 'capture TEXT, ip TEXT, name TEXT, how TEXT, n INTEGER'),
    flares=('Your Flares: projects with tasks', 'id TEXT, title TEXT, goal TEXT, changed REAL, repo TEXT, public INTEGER'),
    tasks=('Tasks of the Flares', 'flare TEXT, n INTEGER, text TEXT, done INTEGER, note TEXT'))
num = lambda s, d=None: float(s) if re.fullmatch(r'-?\d+(\.\d+)?', str(s).strip()) else d
def security(a): a = a.upper(); return 'WPA3' if 'SAE' in a or 'WPA3' in a else 'Enterprise' if 'EAP' in a or 'ENTERPRISE' in a else 'WPA2' if 'WPA2' in a or 'RSN-PSK' in a else 'WPA' if 'WPA' in a else 'WEP' if 'WEP' in a else 'Open'
def when(t): q = time.localtime(t); return t, time.strftime('%Y-%m-%d', q), q.tm_hour


def fill(db, data):
    """Reads the folder in. One odd line or file is left out, never everything."""
    data = Path(data); out = {k: [] for k in TABLES}
    def lines(p):
        for f in sorted(glob.glob(str(data / p))):
            with open(f, encoding='utf-8', errors='replace', newline='') as h:
                for c in csv.reader(l.replace('\0', '') for l in h): yield Path(f).stem, c
    device = ''
    for drive, c in lines('Drives/drive-*.csv'):
        if c and c[0].startswith('WigleWifi'): device = next((x[6:] for x in c if x.startswith('model=')), ''); continue
        if len(c) != 11 or num(c[5]) is None: continue
        try: t = datetime.fromisoformat(c[3]).replace(tzinfo=timezone.utc).timestamp()
        except ValueError: continue
        wifi = c[10] == 'WIFI'; out['sightings'].append((*when(t), 'wifi' if wifi else 'tower' if c[10] in ('LTE', 'GSM', 'WCDMA', 'CDMA', 'NR') else c[10].lower(), c[0], c[1], security(c[2]) if wifi else c[2], num(c[4]), num(c[5]), num(c[6]), num(c[7]), drive, device))
    for _, c in lines('Sound/sound-map.csv'):
        v = [num(x) for x in c[:6]]
        if len(c) >= 7 and None not in v: out['sounds'].append((*when(v[0]), v[3], v[4], v[5], c[6], v[1], v[2]))
    for _, c in lines('Words/*.csv'):
        if len(c) >= 8 and num(c[0]): out['words'].append((*when(num(c[0])), c[3], c[4], c[5], c[6], num(c[7], 1), c[8] if len(c) > 8 else '', num(c[1]), num(c[2])))
    for _, c in lines('Photos/photos.csv'):
        if len(c) >= 10 and num(c[0]): out['photos'].append((*when(num(c[0])), c[1], c[2], c[3], c[10].replace(';', ', ') if len(c) > 10 else '', num(c[4]), num(c[5])))
    each = lambda m, k: [q for q in m.get(k) or [] if isinstance(q, dict)] if isinstance(m.get(k), list) else []
    for f in sorted(glob.glob(str(data / 'Memory/*.jsonl'))):
        for l in open(f, encoding='utf-8', errors='replace'):
            try: m = json.loads(l); t = when(float(m['t']))
            except (ValueError, KeyError, TypeError): continue
            at = m['at'] if isinstance(m.get('at'), list) and len(m['at']) == 2 else (None, None); g = lambda q, *k: tuple(q.get(x) if not isinstance(q.get(x), (dict, list)) else None for x in k)
            out['moments'].append((*t, *g(m, 'kind', 'title', 'said'), *at, int(bool(m.get('home'))), *g(m, 'battery'))); title = str(m.get('title', ''))
            out['devices'] += [(*t, q.get('name') or '', q.get('what') or ('Mesh radio' if k == 'mesh' else ''), q.get('dbm'), *at, title) for k in ('devices', 'mesh') for q in each(m, k) if q.get('name')]
            out['nearby'] += [(*t, *g(q, 'name', 'security', 'channel', 'mhz', 'dbm'), *at) for q in each(m, 'networks')]; out['airwaves'] += [(*t, *g(q, 'channel', 'width', 'dbm', 'busy', 'joined')) for q in each(m, 'airwaves')]; out['aircraft'] += [(*t, *g(q, 'name', 'what', 'feet', 'knots', 'km', 'dir')) for q in each(m, 'aircraft')]
    for f in sorted(glob.glob(str(data / 'Captures/*.json'))):
        try:
            m = json.loads(Path(f).read_text()); i = Path(f).stem; rows = dict(captures=[(i, *when(m['time']), m['title'], m['network'], m['link'], m['seconds'], m['packets'], m['bytes'])], hosts=[(i, h['ip'], h['mac'], h['name'], int(h['local']), h['sent'], h['received'], h['first'], h['last']) for h in m['hosts']], talks=[(i, *h) for h in m['talks'] if len(h) == 7], names=[(i, *h) for h in m['names'] if len(h) == 4])
        except (OSError, ValueError, KeyError, TypeError): continue
        for k, v in rows.items(): out[k] += v
    for f in sorted(glob.glob(str(data / 'Flares/*.json'))):
        try: m = json.loads(Path(f).read_text()); i = Path(f).stem; one = (i, m['title'], m['goal'], m['changed'], m.get('repo', ''), int(bool(m.get('public')))); l = [(i, n + 1, q['text'], int(q['done']), q.get('note', '')) for n, q in enumerate(m['tasks'])]
        except (OSError, ValueError, KeyError, TypeError): continue
        out['flares'].append(one); out['tasks'] += l
    for k, (_, cols) in TABLES.items(): db.execute(f'CREATE TABLE {k} ({cols})'); db.executemany(f'INSERT INTO {k} VALUES ({",".join("?" * len(cols.split(",")))})', out[k])
    for k, c in (('sightings', 'mac'), ('sightings', 'time'), ('devices', 'name')): db.execute(f'CREATE INDEX {k}_{c} ON {k} ({c})')
    db.commit()
def blur(db):
    """For agents that may not have exact places: they are not in this copy at all. Positions keep two decimals (half a mile or so); an address keeps its maker and gets a number, so that the same one is still the same."""
    db.execute('CREATE TABLE who AS SELECT mac, row_number() OVER (ORDER BY mac) n FROM (SELECT mac FROM sightings UNION SELECT mac FROM hosts)'); db.execute('CREATE INDEX who_mac ON who (mac)')
    for k, (_, cols) in TABLES.items():
        if ' lat ' in f' {cols}': db.execute(f'UPDATE {k} SET lat=round(lat, 2), lon=round(lon, 2)')
        if 'mac TEXT' in cols: db.execute(f"UPDATE {k} SET mac=CASE WHEN mac='' THEN '' WHEN mac LIKE '__:__:__:%' THEN substr(mac, 1, 8) || ' #' ELSE '#' END || (SELECT n FROM who WHERE who.mac={k}.mac)")
    db.execute('DROP TABLE who'); db.commit(); db.execute('VACUUM')


class Facts:
    def __init__(self, data, coarse=False): self.data, self.lock, self.db, self.at, self.coarse = Path(data), threading.RLock(), None, None, coarse
    def stamp(self): return tuple(sorted((str(p), p.stat().st_size, p.stat().st_mtime_ns) for w in ('Drives', 'Sound', 'Memory', 'Words', 'Photos', 'Captures', 'Flares') for p in (self.data / w).glob('*')))
    def fresh(self):
        """Reads everything in again when a file has changed. True when it did."""
        with self.lock:
            s = self.stamp()
            if self.db and s == self.at: return False
            db = sqlite3.connect(':memory:', check_same_thread=False); fill(db, self.data); self.coarse and blur(db); db.execute('PRAGMA query_only=1'); self.db, old, self.at = db, self.db, s; old and old.close(); return True
    def ask(self, sql, *a):
        """Rows as dictionaries."""
        with self.lock: c = (self.db or (self.fresh(), self.db)[1]).execute(sql, a); return [dict(zip([d[0] for d in c.description], r)) for r in c]
    def query(self, sql, most=500, seconds=15):
        """Somebody else's question: only reading, not forever, and not everything at once. Returns columns, rows and whether there were more."""
        ok = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}
        with self.lock:
            self.db or self.fresh(); end = time.time() + seconds; self.db.set_authorizer(lambda what, a, b, *_: sqlite3.SQLITE_OK if what in ok and not (what == sqlite3.SQLITE_FUNCTION and str(b).lower() in ('load_extension', 'writefile', 'readfile')) else sqlite3.SQLITE_DENY); self.db.set_progress_handler(lambda: time.time() > end, 20000)
            try: c = self.db.execute(sql); r = c.fetchmany(most + 1) if c.description else []; return [d[0] for d in c.description or []], [list(q) for q in r[:most]], len(r) > most
            finally: self.db.set_authorizer(None); self.db.set_progress_handler(None, 0)


def demo():
    import tempfile
    d = Path(tempfile.mkdtemp()); [(d / k).mkdir() for k in ('Drives', 'Memory', 'Sound', 'Captures', 'Flares')]
    (d / 'Drives/drive-a.csv').write_text('WigleWifi-1.4,appRelease=Astrid,model=uConsole\nMAC,SSID\n02:00:00:00:00:01,"Fern, Lane",[WPA2-PSK-CCMP][ESS],2026-12-23 10:00:00,6,-50,39.7,-98.1,200,5,WIFI\n1_2_3,Carrier,LTE,2026-12-23 10:01:00,5,-90,39.7,-98.1,200,5,LTE\nbad\n')
    (d / 'Memory/a.jsonl').write_text(json.dumps(dict(t=1798047292, kind='signal', title='A', at=[1.0, 2.0], devices=[dict(name='Lamp', dbm=-60, what='Light')], networks=[dict(name='N', channel=6)], home=[dict(name='x')])) + '\nnot json\n[1]\n'); (d / 'Sound/sound-map.csv').write_text('time,latitude\n1798047292,39.7,-98.1,60,70,3,Traffic\n'); (d / 'Captures/x.json').write_text('{"broken"')
    (d / 'Flares/x.json').write_text(json.dumps(dict(title='Rack', goal='Label it', changed=1.0, tasks=[dict(text='Look', done=True)])))
    f = Facts(d); assert f.fresh() and not f.fresh(); r = f.ask('SELECT * FROM sightings ORDER BY time'); assert [q['kind'] for q in r] == ['wifi', 'tower'] and r[0]['name'] == 'Fern, Lane' and r[0]['security'] == 'WPA2' and r[0]['device'] == 'uConsole' and r[0]['time'] == 1798020000, r
    assert f.ask('SELECT home FROM moments')[0]['home'] == 1 and f.ask('SELECT name FROM devices') == [dict(name='Lamp')] and f.ask('SELECT done FROM tasks') == [dict(done=1)] and not f.ask('SELECT * FROM captures')
    assert f.query('SELECT name FROM sightings', 1) == (['name'], [['Fern, Lane']], True)
    for bad in ('DROP TABLE sightings', 'INSERT INTO sightings(name) VALUES (1)', "ATTACH '/tmp/x' AS y", 'PRAGMA query_only=0', 'WITH RECURSIVE q(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM q) SELECT max(n) FROM q'):
        try: f.query(bad, seconds=.3); assert 0, bad
        except sqlite3.Error: pass
    assert len(f.ask('SELECT * FROM sightings')) == 2; g = Facts(d, True); g.fresh(); r = g.ask('SELECT * FROM sightings ORDER BY time'); assert r[0]['mac'] == '02:00:00 #1' and r[1]['mac'] == '#2' and 'Carrier' == r[1]['name'], r; time.sleep(.01); (d / 'Drives/drive-b.csv').write_text('WigleWifi\n'); assert f.fresh(); print('facts ok')


if __name__ == '__main__': demo(); import link; t = time.time(); f = Facts(link.DATA); f.fresh(); print({k: f.ask(f'SELECT count(*) n FROM {k}')[0]['n'] for k in TABLES}, f'{time.time() - t:.2f} s')
