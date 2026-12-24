"""Makes up a town, a phone and a few days of walks, so that the deck can be tried, developed and photographed without a phone and without anyone's data.
usage: python demo.py [folder]      then: DECK_HOME=<folder> DECK_NO_USB=1 ./run.sh --offline
The town stands in the middle of the Atlantic. The same numbers come out every time."""
import csv, json, math, random, struct, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
import numpy as np
import town

LA, LO, TURN, W, D, N = 40.0, -30.0, math.radians(14), 118, 84, 9  # where, how the streets are turned, size of a block, blocks each way
ROWS = ['Harbor Street', 'Fern Lane', 'Cedar Street', 'Mill Road', 'Station Avenue', 'Lantern Street', 'Orchard Lane', 'Quarry Road', 'Garden Street', 'North Quay']
LINES = ['West Gate', 'Tanner Way', 'Bridge Street', 'Market Street', 'Central Avenue', 'Clock Street', 'Museum Way', 'Park Side', 'Hill Street', 'East Gate']
OWNERS = ['Harbor House', 'Cafe Lumen', 'Studio Nine', 'Library Guest', 'Fernweh', 'The Workshop', 'Tide Pool', 'Paper Moon', 'North Star', 'Cobalt', 'Juniper', 'Kite', 'Marlow', 'Old Bakery', 'Rooftop', 'Saffron', 'Tram Depot', 'Velvet Room', 'Willow', 'Zephyr']
DEVICES = [('Living room TV', 'TV'), ('Headphones', 'Headphones'), ('Kitchen lamp', 'Light bulb'), ('Watch', 'Watch'), ('Weather node', 'ESP32 board'), ('Door camera', 'Camera'), ('Keyboard', 'Keyboard'), ('Speaker', 'Speaker'), ('Tablet', 'Tablet')]
SKY = [('G', 'GPS')] * 4 + [('R', 'GLONASS'), ('E', 'Galileo')] * 2 + [('C', 'BeiDou')] * 2
SAYS = {'cafe': ['coffee', 'table', 'order', 'milk', 'sugar', 'ready', 'please'], 'station': ['train', 'platform', 'ticket', 'late', 'doors', 'minutes'], 'market': ['apples', 'price', 'fresh', 'bag', 'change', 'two']}


def place(x, y):
    """Metres in the town's own grid to latitude and longitude."""
    x, y = x - N * W / 2, y - N * D / 2; e, n = x * math.cos(TURN) - y * math.sin(TURN), x * math.sin(TURN) + y * math.cos(TURN); return LA + n / 111195, LO + e / (111195 * math.cos(math.radians(LA)))


def make(home):
    r = random.Random(7); home = Path(home); data = home / 'data'; [(data / n).mkdir(parents=True, exist_ok=True) for n in ('Drives', 'Sound', 'Memory', 'Photos', 'Words', 'maps/streets')]; (home / 'town').mkdir(exist_ok=True)
    # streets, as the phone keeps them
    a, b = math.floor(LA / .05), math.floor(LO / .05); o = b'AMAP1'
    ways = [(1 if i == 4 else 3, n, [(x * W / 4, i * D) for x in range(4 * N + 1)]) for i, n in enumerate(ROWS)] + [(1 if i == 4 else 3, n, [(i * W, y * D / 4) for y in range(4 * N + 1)]) for i, n in enumerate(LINES)] + [(5, 'Harbor', [(-60 + 40 * math.sin(i / 3), -90 + i * 30) for i in range(32)])]
    for kind, name, at in ways: o += struct.pack('<BB', kind, len(name)) + name.encode() + struct.pack('<H', len(at)) + b''.join(struct.pack('<HH', round((la - (a - 1) * .05) / .15 * 65535), round((lo - (b - 1) * .05) / .15 * 65535)) for la, lo in (place(*p) for p in at))
    (data / f'maps/streets/{a}_{b}.map').write_bytes(o)
    # houses; the block at 6, 6 is a park
    tiles, nets = {}, []
    for i in range(N):
        for j in range(N):
            for k in range(8):
                if (i, j) == (6, 6): continue
                w, d = W / 4, D / 2; x, y = i * W + (k % 4 + .5) * w, j * D + (k // 4 + .5) * d; hw, hd = w * r.uniform(.24, .38), d * r.uniform(.2, .32); tall = max(4.5, r.gauss(8, 3) + 40 * math.exp(-math.hypot(i - 4, j - 4) ** 2 / 3) * r.random() ** 2)
                n = 2 ** town.Z; at = [((lo + 180) / 360 * n, (1 - math.asinh(math.tan(math.radians(la))) / math.pi) / 2 * n) for la, lo in (place(x + p * hw, y + q * hd) for p, q in ((-1, -1), (-1, 1), (1, 1), (1, -1)))]; tiles.setdefault((int(at[0][0]), int(at[0][1])), []).append((at, tall))
                for _ in range(r.choice((0, 1, 1, 2, 3))): nets.append((x + r.uniform(-hw, hw), y + r.uniform(-hd, hd), ':'.join(f'{r.randrange(256):02x}' for _ in range(6)), f'{r.choice(OWNERS)} {r.randrange(2, 99)}', r.choices(('[WPA2-PSK-CCMP][ESS]', '[RSN-SAE-CCMP][ESS]', '[ESS]', '[WPA2-EAP-CCMP][ESS]'), (60, 25, 9, 6))[0], r.choice((1, 6, 11, 36, 44, 149))))
    for (x, y), v in tiles.items():
        m = len(v); np.savez_compressed(home / f'town/{x}-{y}.npz', pts=np.array([(p - x, q - y) for at, _ in v for p, q in at], np.float32), start=np.arange(m + 1, dtype=np.int32) * 4, tri=(np.arange(m)[:, None, None] * 4 + np.array([[0, 1, 2], [0, 2, 3]])).reshape(-1, 3).astype(np.int32), low=np.zeros(m, np.float32), high=np.array([h for _, h in v], np.float32), who=np.arange(m, dtype=np.int64) + x * 100000 + y)
    # walks: corner to corner, with a rest at the end
    walks = [[(1, 1), (1, 4), (4, 4), (4, 7), (7, 7), (7, 5)], [(1, 1), (4, 1), (4, 4), (8, 4), (8, 7)], [(1, 1), (1, 4), (6, 4), (6, 8), (3, 8)], [(1, 1), (1, 4), (4, 4), (4, 7), (7, 7), (7, 5)], [(1, 1), (3, 1), (3, 6), (6, 6), (6, 3)]]; sound, words, photos = [], [], []
    for day, walk in enumerate(walks):
        t = datetime(2026, 12, 14 + day * 2, 8 + day % 3 * 4, 10, tzinfo=timezone.utc).timestamp(); pts = [(walk[0][0] * W, walk[0][1] * D)]
        for p, q in zip(walk, walk[1:]): n = int(math.hypot((q[0] - p[0]) * W, (q[1] - p[1]) * D) / 7); pts += [((p[0] + (q[0] - p[0]) * s / n) * W, (p[1] + (q[1] - p[1]) * s / n) * D) for s in range(1, n + 1)]
        log, memory = [], []
        for i, (x, y) in enumerate(pts + [pts[-1]] * 60):
            t += 5; la, lo = place(x, y); z = datetime.fromtimestamp(t, timezone.utc).strftime('%Y-%m-%d %H:%M:%S'); near = sorted((math.hypot(n[0] - x, n[1] - y), n) for n in nets if abs(n[0] - x) < 70 and abs(n[1] - y) < 70)
            for far, n in near:
                if far < 65 and r.random() < .5: log.append((n[2], n[3], n[4], z, n[5], round(-38 - 30 * math.log10(max(far, 3) / 3) - r.random() * 8), f'{la:.6f}', f'{lo:.6f}', 12, 5, 'WIFI'))
            if i % 12 == 0: k = 1 + (x > 4 * W) + 2 * (y > 4 * D); log.append((f'310_1_{k}', 'Demo Mobile', 'LTE', z, 5, -80 - r.randrange(25), f'{la:.6f}', f'{lo:.6f}', 12, 5, 'LTE'))
            if i % 3 == 0 and i < len(pts):
                busy = abs(x - 4 * W) < 9 or abs(y - 4 * D) < 9; park = 5.8 * W < x < 7.2 * W and 5.8 * D < y < 7.2 * D; dig = math.hypot(x - 4 * W, y - 6 * D) < 60; kind = 'Construction' if dig else 'Nature' if park else 'Traffic' if busy else r.choice(('Quiet', 'People', 'Quiet', 'Music')); db = {'Construction': 82, 'Nature': 44, 'Traffic': 71, 'Quiet': 41, 'People': 58, 'Music': 63}[kind] + r.gauss(0, 3); sound.append((round(t), f'{la:.6f}', f'{lo:.6f}', round(db, 1), round(db + 7, 1), 15, kind))
            if i % 26 == 5:
                what = r.choice(('signal', 'signal', 'place', 'world', 'talk')); memory.append(dict(t=round(t), kind=what, title=dict(place='Saved this corner', world='Looked at the sky', talk='What is around me?').get(what, ''), said='Eleven networks, two of them open, and three aircraft overhead.' if what == 'talk' else '', at=[round(la, 6), round(lo, 6)], battery=90 - i // 12,
                    networks=[dict(name=n[3], security='WPA2', mhz=2437, channel=n[5], dbm=round(-40 - f / 2)) for f, n in near[:8]], devices=[dict(name=n, what=w, dbm=-50 - r.randrange(40)) for n, w in r.sample(DEVICES, 3)], towers=[dict(name='Demo Mobile', what='LTE', dbm=-91)],
                    satellites=[dict(name=f'{c}{r.randrange(1, 32)}', what=w, up=r.randrange(12, 85), dir=r.randrange(360), snr=r.randrange(14, 44)) for c, w in SKY],
                    aircraft=[dict(name=f'DEMO{r.randrange(100, 999)}', what='A320', feet=r.randrange(4, 38) * 1000, km=r.randrange(4, 40), knots=420, dir=r.randrange(360)) for _ in range(3)]))
            if i % 40 == 20: s, where = r.choice([(SAYS['cafe'], 'Caf\u00e9'), (SAYS['station'], 'Station'), (SAYS['market'], 'Market')]); words += [(round(t), f'{la:.6f}', f'{lo:.6f}', 'en', 'word', v, where.lower(), r.randrange(2, 9), '') for v in s] + [(round(t), f'{la:.6f}', f'{lo:.6f}', 'en', 'place', where, '', 4, '')]
            if i % 90 == 45: photos.append((round(t), f'photo-{round(t)}.bmp', 'photo', 'rear', f'{la:.6f}', f'{lo:.6f}', 12, 4032, 3024, 0, r.choice(('bicycle 0.81;person 0.66', 'cup 0.74;table 0.58', 'car 0.88;traffic light 0.61'))))
        put(data / f'Drives/drive-{datetime.fromtimestamp(t, timezone.utc):%Y-%m-%d-%H-%M-%S}.csv', [('WigleWifi-1.4', 'demo'), ('MAC', 'SSID', 'AuthMode', 'FirstSeen', 'Channel', 'RSSI', 'CurrentLatitude', 'CurrentLongitude', 'AltitudeMeters', 'AccuracyMeters', 'Type')] + log)
        (data / f'Memory/{datetime.fromtimestamp(t, timezone.utc):%Y-%m-%d}.jsonl').write_text('\n'.join(map(json.dumps, memory)) + '\n')
    put(data / 'Sound/sound-map.csv', [('time', 'latitude', 'longitude', 'decibels', 'loudest', 'seconds', 'sound')] + sound); put(data / 'Words/words-2026-12.csv', words); put(data / 'Photos/photos.csv', [('time', 'file', 'kind', 'camera', 'latitude', 'longitude', 'accuracy', 'width', 'height', 'bytes', 'seen')] + photos)


def put(f, rows):
    with open(f, 'w', newline='', encoding='utf-8') as h: csv.writer(h).writerows(rows)


if __name__ == '__main__':
    import intel
    d = Path(sys.argv[1] if len(sys.argv) > 1 else 'demo-data').resolve(); make(d); w = intel.World(d / 'data', d / 'photos', d / 'town')
    assert w.count('wifi', 1e12) > 100 and w.count('town', 1e12) > 50 and len(w.trip_at) == 5 and any(w.street_at) and w.clouds, 'the made-up data does not read back'
    print(f'{d}: {len(w.things)} finds along {w.length / 1000:.1f} km\n\nDECK_HOME="{d}" DECK_NO_USB=1 ./run.sh --offline')
