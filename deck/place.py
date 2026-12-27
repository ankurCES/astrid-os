"""Where the device is when no satellites are heard: from the networks and towers around it, and where your own drives have met them before. That happens on the device, and nothing is sent.
Only if you switch it on, beaconDB (a public database of networks) is asked for what your drives do not know. Then the addresses of the networks around you go there; not their names, and not your position."""
import json, math, urllib.error, urllib.request

ASK = 'https://api.beacondb.net/v1/geolocate'; MOVES = 400  # metres: a network met further apart than this travels itself (a phone, a bus) and says nothing about a place
def metres(a, b): k = 111195 * math.cos(math.radians((a[0] + b[0]) / 2)); return math.hypot((a[0] - b[0]) * 111195, (a[1] - b[1]) * k)
def middle(l): w = sum(q[2] for q in l); return sum(q[0] * q[2] for q in l) / w, sum(q[1] * q[2] for q in l) / w
def known(ask, ids):
    """Where these addresses were met: {id: (lat, lon, weight)}. `ask` is Facts.ask; only drives count, and those had satellites."""
    met = {}
    for n in range(0, len(ids), 400):
        for r in ask(f'SELECT mac, lat, lon, dbm FROM sightings WHERE lat IS NOT NULL AND mac IN ({",".join("?" * len(ids[n:n + 400]))})', *ids[n:n + 400]): met.setdefault(r['mac'], []).append((r['lat'], r['lon'], 10 ** (max(-110, r['dbm'] or -90) / 20)))
    return {k: (*middle(l), l) for k, l in met.items() if max(metres(middle(l), q) for q in l) < MOVES}
def find(ask, nets, cells=()):
    """The best guess: dict(lat, lon, acc, by, n), or None. Two networks have to agree on a place; a single one may have moved house."""
    now = {n['mac']: n['dbm'] for n in nets if n.get('ago', 0) <= 60}; l = [(*q[:2], 10 ** (now[k] / 25)) for k, q in known(ask, list(now)).items()]
    near = max(([q for q in l if metres(p, q) < 250] for p in l), key=len, default=[])
    if len(near) >= 2: m = middle(near); return dict(lat=m[0], lon=m[1], acc=max(40, 1.5 * math.sqrt(sum(q[2] * metres(m, q) ** 2 for q in near) / sum(q[2] for q in near)) + 25), by='networks', n=len(near))
    seen = {}
    for c in cells:
        if c.get('ago', 0) <= 300:
            for r in ask('SELECT lat, lon, dbm FROM sightings WHERE mac=? AND lat IS NOT NULL', c['id']): seen.setdefault(c['id'], []).append((r['lat'], r['lon'], 10 ** (max(-140, r['dbm'] or -120) / 30)))
    if not seen: return None
    l = next(iter(seen.values())); m = middle(l); return dict(lat=m[0], lon=m[1], acc=max(1500, *(metres(m, q) for q in l)), by='tower', n=1)
def lookup(nets):
    """What beaconDB says about at least two networks. Networks whose owners do not want to be on maps (_nomap) and made-up addresses, as phones have them, are left out."""
    l = [n for n in nets if n.get('ago', 0) <= 60 and not n.get('name', '').endswith('_nomap') and not int(n['mac'][:2], 16) & 2][:25]
    if len(l) < 2: return None
    q = urllib.request.Request(ASK, json.dumps(dict(considerIp=False, fallbacks=dict(ipf=False, lacf=False), wifiAccessPoints=[dict(macAddress=n['mac'], signalStrength=n['dbm']) for n in l])).encode(), {'Content-Type': 'application/json', 'User-Agent': 'astrid-deck'})
    try:
        with urllib.request.urlopen(q, timeout=15) as r: return answer(json.loads(r.read(20000)), len(l))
    except urllib.error.HTTPError as e:
        if e.code == 404: return None
        raise
def answer(d, n):
    try: la, lo, acc = float(d['location']['lat']), float(d['location']['lng']), float(d['accuracy'])
    except (KeyError, TypeError, ValueError): return None
    return dict(lat=la, lon=lo, acc=max(20, acc), by='beaconDB', n=n) if abs(la) <= 90 and abs(lo) <= 180 and 0 <= acc <= 3000 else None


def demo():
    import sqlite3; db = sqlite3.connect(':memory:'); db.row_factory = sqlite3.Row; db.execute('CREATE TABLE sightings (mac, lat, lon, dbm)'); ask = lambda s, *a: [dict(r) for r in db.execute(s, a)]; home = (39.7, -98.1); far = (40.1, -98.1)
    db.executemany('INSERT INTO sightings VALUES (?,?,?,?)', [('a', 39.7001, -98.1, -50), ('a', 39.7, -98.1002, -70), ('b', 39.6999, -98.1001, -60), ('bus', *home, -50), ('bus', *far, -50), ('moved', *far, -40), ('t', 39.71, -98.1, -90)]); n = lambda *l, ago=5: [dict(mac=m, dbm=-55, ago=ago) for m in l]
    r = find(ask, n('a', 'b', 'bus', 'moved', 'new')); assert r['by'] == 'networks' and r['n'] == 2 and metres((r['lat'], r['lon']), home) < 25 and 25 < r['acc'] < 80, r
    assert find(ask, n('a')) is None and find(ask, n('a', 'moved')) is None and find(ask, n('a', 'b', ago=90)) is None and find(ask, []) is None; assert find(ask, n('a'), [dict(id='t', ago=3)])['by'] == 'tower'
    assert answer(dict(location=dict(lat=1, lng=2), accuracy=30), 3)['lon'] == 2 and answer(dict(location=dict(lat=1, lng=2), accuracy=25000), 3) is None and answer({}, 1) is None and answer(dict(location=dict(lat='nan', lng=2), accuracy=1), 1) is None; print('place ok')


if __name__ == '__main__': demo()
