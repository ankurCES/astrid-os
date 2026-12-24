"""Opens WiGLE files (.csv or .csv.gz, format 1.4 and 1.6) from any phone or tool, so that a survey can be walked through without an Astrid phone.
A survey gets a folder of its own that is gone when it is closed: it never mixes with what you collected.
Left out, as on the phone: Bluetooth devices and hotspots, because they move with people, and networks whose owners opted out of maps.
usage: deck/run.sh survey.csv [another.csv.gz ...]      Without files, python wigle.py checks itself."""
import csv, gzip, math, os, tempfile, zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
import link

HEAD = ['MAC', 'SSID', 'AuthMode', 'FirstSeen', 'Channel', 'RSSI', 'CurrentLatitude', 'CurrentLongitude', 'AltitudeMeters', 'AccuracyMeters', 'Type']  # 1.4, as the phone writes it
CELLS = {'GSM', 'CDMA', 'WCDMA', 'LTE', 'NR'}; MOST = 2_000_000  # ponytail: rows read at most, all of it is held in memory; split larger surveys
MOBILE = ['iphone', 'ipad', 'androidap', 'direct-', 'galaxy ', "'s galaxy", '\u2019s galaxy', 'pixel ', 'mifi', 'jetpack']  # the same words as in vela-gfx/src/drive.rs
AREA = Path(__file__).resolve().parent.parent / 'build/maps/area'  # where region.py puts a state or country


def number(s):
    try: v = float(s); return v if math.isfinite(v) else None
    except ValueError: return None
def channel(mhz): return 14 if mhz == 2484 else int(mhz - 2407) // 5 if mhz < 2500 else int(mhz - 5000) // 5  # as on the phone
def when(s, latest):
    """The time (UTC, as WiGLE has it), or None. WiGLE began in 2001, so anything older is a clock that was not set."""
    s = s.strip()[:19]
    try: t = datetime.fromisoformat(s)
    except ValueError:
        try: t = datetime.strptime(s, '%Y-%m-%d %H:%M:%S')  # some tools write 2026-1-5 7:03:09
        except ValueError: return None
    return t if t.tzinfo is None and 2001 <= t.year and t < latest else None


def rows(f):
    """The lines of one file as {column: value}. The columns are found by their names, because every version and tool has them elsewhere. A file that breaks off counts up to there."""
    at = None
    try:
        with open(f, 'rb') as h: packed = h.read(2) == b'\x1f\x8b'
        with (gzip.open if packed else open)(f, 'rt', encoding='utf-8-sig', errors='replace', newline='') as h:
            for c in csv.reader(h):
                if 'MAC' in c and 'SSID' in c: at = {n.strip(): i for i, n in enumerate(c)}; at = at if all(n in at for n in HEAD if n not in ('Channel', 'AltitudeMeters', 'AccuracyMeters')) else None
                elif at and len(c) >= len(at): yield {n: c[i] for n, i in at.items()}
    except (OSError, csv.Error, EOFError, zlib.error): pass


class Survey:
    """One or more WiGLE files, rewritten the way the phone's own drives are kept. `text` says what was found, `left` what was left out and why."""
    def __init__(self, files):
        self.tmp = tempfile.TemporaryDirectory(prefix='astrid-survey-', ignore_cleanup_errors=True); self.data = Path(self.tmp.name); (self.data / 'Drives').mkdir(); (self.data / 'maps/streets').mkdir(parents=True)
        files = [Path(f) for f in files]; nets, towers, moving, asked, squares, bad, n = set(), set(), set(), set(), set(), 0, 0; latest = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=1)
        with open(self.data / 'Drives/drive-survey.csv', 'w', newline='', encoding='utf-8') as h:
            out = csv.writer(h); out.writerow(HEAD)
            for r in (r for f in files for r in rows(f)):
                who, kind, name = r['MAC'].strip().lower(), r['Type'].strip().upper(), ''.join(c if c.isprintable() else ' ' for c in r['SSID'])[:64].strip(); low = name.lower()
                if kind in ('BT', 'BLE') or kind == 'WIFI' and any(w in low for w in MOBILE): moving.add(who); continue
                if low.endswith('_nomap') or '_optout' in low: asked.add(who); continue
                t, la, lo, dbm = when(r['FirstSeen'], latest), number(r['CurrentLatitude']), number(r['CurrentLongitude']), number(r['RSSI'])
                if kind != 'WIFI' and kind not in CELLS or not who or None in (t, la, lo) or abs(la) > 85 or abs(lo) > 180 or la == lo == 0: bad += 1; continue
                if n >= MOST: self.cut = True; break
                mhz, ch = number(r.get('Frequency', '')) or 0, number(r.get('Channel', '')) or 0; ch = channel(mhz) if kind == 'WIFI' and 2400 < mhz < 7200 else int(ch)  # the frequency also tells 6 GHz from 2.4, where the channels have the same numbers
                n += 1; squares.add((math.floor(la / .05), math.floor(lo / .05))); (nets if kind == 'WIFI' else towers).add(who)
                out.writerow([who, name, r['AuthMode'][:200], t.isoformat(' ', 'seconds'), ch, round(dbm) if dbm is not None and -150 < dbm < 0 else -95, f'{la:.6f}', f'{lo:.6f}', 0, 0, 'WIFI' if kind == 'WIFI' else 'LTE'])  # LTE: how the deck calls any mobile tower
        for a, b in squares:  # streets, where the phone or region.py has them
            f = next((f for f in (link.DATA / f'maps/streets/{a}_{b}.map', AREA / f'{a}_{b}.map') if f.exists()), None)
            if f: (self.data / f'maps/streets/{f.name}').symlink_to(f.resolve())
        some = lambda n, one, more: f'{n:,} {one if n == 1 else more}'; name = files[0].name if len(files) == 1 else some(len(files), 'file', 'files'); self.ok = n > 1
        self.text = f'{name}: {some(len(nets), "network", "networks")}' + (f', {some(len(towers), "tower", "towers")}' if towers else '') + (f' (first {MOST:,} lines)' if hasattr(self, 'cut') else '') if self.ok else f'{name}: nothing found that has a place and a time. Is it a WiGLE file?'
        self.left = ', '.join(filter(None, (moving and some(len(moving), 'Bluetooth device or hotspot', 'Bluetooth devices and hotspots'), asked and some(len(asked), 'network that opted out', 'networks that opted out'), bad and some(bad, 'line without a place or time', 'lines without a place or time'))))


def demo():
    """The rows WiGLE shows on its own format page, and what real files get wrong."""
    old = 'WigleWifi-1.4,appRelease=2.53,model=X,"brand=Moog, LLC"\n' + ','.join(HEAD) + '\n'; new = 'WigleWifi-1.6,appRelease=2.78,star=Sol,body=3,subBody=0\nMAC,SSID,AuthMode,FirstSeen,Channel,Frequency,RSSI,CurrentLatitude,CurrentLongitude,AltitudeMeters,AccuracyMeters,RCOIs,MfgrId,Type\n'
    a = new + '''1a:9f:ee:5c:71:c6,Scampoodle,[WPA2-EAP-CCMP][ESS],2018-08-01 13:08:27,161,5805,-43,37.76578028,-123.45919439,67,3.2160000801086426,5A03BA0000 BAA2D00000,,WIFI
1a:9f:ee:5c:71:c7,"Six, ""GHz""",[RSN-SAE-CCMP][ESS],2018-08-01 13:08:30,5,5975,-60,37.7659,-123.4592,67,3.2,,,WIFI
310410_56967_4118917,AT&T Mobility,WCDMA;310410,2018-08-03 18:14:15,,4385,-81,37.72090053,-122.44579219,104,34.3,,,WCDMA
63:56:ac:c4:d5:30,Someone's headset,Headphones;10,2018-08-03 18:14:20,0,,-67,37.7209,-122.4458,104,5,,,BLE
1a:9f:ee:5c:71:c8,Quiet_nomap,[WPA2-PSK-CCMP][ESS],2018-08-03 18:14:21,1,2412,-70,37.7209,-122.4458,104,5,,,WIFI
1a:9f:ee:5c:71:c9,Sam\u2019s iPhone,[WPA2-PSK-CCMP][ESS],2018-08-03 18:14:21,1,2412,-70,37.7209,-122.4458,104,5,,,WIFI
1a:9f:ee:5c:71:ca,No clock,[ESS],1970-01-01 00:00:12,1,2412,-70,37.7209,-122.4458,104,5,,,WIFI
1a:9f:ee:5c:71:cb,No fix,[ESS],2018-08-03 18:14:21,1,2412,-70,0.0,0.0,0,5,,,WIFI
1a:9f:ee:5c:71:cc,,[WEP][ESS],2018-08-03 18:14:22,11,2462,0,37.7209,-122.4458,104,5,,,WIFI
'''
    b = '\ufeff' + old + 'AA:BB:CC:DD:EE:FF,"Cafe, Free",[ESS],2018-08-03 18:20:00,36,-70,37.7210,-122.4457,0,5,WIFI\r\n' + '1,2\n' + new + '1a:9f:ee:5c:71:c6,Scampoodle,[WPA2-EAP-CCMP][ESS],2018-8-3 18:21:7,161,5805,-40,37.7211,-122.4456,0,5,,,WIFI\n'
    with tempfile.TemporaryDirectory() as d:
        f = [Path(d) / n for n in ('a.csv', 'b.csv.gz', 'broken.csv.gz', 'shopping.csv', 'empty.csv')]; f[0].write_text(a); f[1].write_bytes(gzip.compress(b.encode())); f[2].write_bytes(gzip.compress((a + ''.join(os.urandom(9).hex() for _ in range(3000))).encode())[:9000]); f[3].write_text('milk,2\nbread,1\n'); f[4].write_text('')
        s = Survey(f[:1]); r = list(csv.reader(open(s.data / 'Drives/drive-survey.csv')))[1:]; assert s.ok and s.text == 'a.csv: 3 networks, 1 tower' and s.left == '2 Bluetooth devices and hotspots, 1 network that opted out, 2 lines without a place or time', (s.text, s.left)
        assert all(len(q) == 11 for q in r) and [q[4] for q in r] == ['161', '195', '0', '11'] and r[1][1] == 'Six, "GHz"' and r[2][10] == 'LTE' and r[3][5] == '-95', r
        s2 = Survey(f[:2]); assert s2.text == '2 files: 4 networks, 1 tower', s2.text; assert Survey(f[2:3]).text == 'broken.csv.gz: 3 networks, 1 tower'; assert not Survey(f[3:4]).ok and not Survey(f[4:]).ok
        import brain, intel
        w = intel.World(s2.data); w.guest = True; q = brain.Brain(w).study(); assert w.stats['security'] == {'Enterprise': 1, 'WPA3': 1, 'WEP': 1, 'Open': 1} and w.count('cell', 1e12) == 1 and q.home is None and q.search('cafe')['n'] == 1 and any('6 GHz' in t[2] for t in w.things), w.stats
        gone = s.data; s.tmp.cleanup(); assert not gone.exists()
    for auth, safe in {'[RSN-PSK-CCMP-128][ESS]': 'WPA2', '[WPA2-PSK-CCMP-128][RSN-PSK-CCMP-128][ESS][WPS]': 'WPA2', '[RSN-SAE-CCMP][ESS]': 'WPA3', '[WPA3_PSK]': 'WPA3', '[WPA2_WPA3_PSK]': 'WPA3', '[WPA2_ENTERPRISE]': 'Enterprise', '[WPA-PSK-TKIP][ESS]': 'WPA', '[RSN-OWE-CCMP][ESS]': 'Open', '[OPEN]': 'Open', '': 'Open'}.items(): assert intel.security(auth) == safe, (auth, intel.security(auth))


if __name__ == '__main__': demo(); print('WiGLE files read as they should')
