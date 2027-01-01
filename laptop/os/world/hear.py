"""Writes down which networks NetworkManager heard when it looked around the last time, as numbers (cut.py). It only reads: it cannot have it look around, as its rule on the bus (astrid-world.conf) lets it read properties of NetworkManager and nothing else.
astrid-world-hear.path starts it when the laptop has just connected, as the list is full then, and when the world opens."""
import datetime, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cut

OLD, DAYS = 600, 30        # seconds since a network was heard; days that are kept
def around():
    """[(address, name, dBm)] of what was heard a moment ago."""
    from gi.repository import Gio, GLib
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM); NM = 'org.freedesktop.NetworkManager'; now = time.clock_gettime(time.CLOCK_BOOTTIME) if hasattr(time, 'CLOCK_BOOTTIME') else time.monotonic(); out = []
    def ask(way, path, *a): return bus.call_sync(NM, path, 'org.freedesktop.DBus.Properties', way, GLib.Variant('(' + 's' * len(a) + ')', a), None, Gio.DBusCallFlags.NO_AUTO_START, 3000).unpack()[0]
    for d in ask('Get', '/org/freedesktop/NetworkManager', NM, 'Devices'):
        try:
            if ask('Get', d, NM + '.Device', 'DeviceType') != 2: continue
            for p in ask('Get', d, NM + '.Device.Wireless', 'AccessPoints'):
                try: a = ask('GetAll', p, NM + '.AccessPoint')
                except GLib.Error: continue        # gone meanwhile
                if a['LastSeen'] > 0 and now - a['LastSeen'] <= OLD: out.append((a['HwAddress'], bytes(a['Ssid']).decode('utf-8', 'replace'), a['Strength'] // 2 - 100))
        except GLib.Error: continue
    return out
def note(l, now):
    """One line for each network and day, without the hour, and what is around right now for the place of the laptop."""
    day = time.strftime('%Y-%m-%d', time.localtime(now)); start = int(time.mktime(time.strptime(day, '%Y-%m-%d'))); rules = cut.read('forgotten', []); heard = {}
    for mac, name, dbm in l:
        if not cut.SHY.search(name): n = cut.number(mac); heard[n] = max(dbm, heard.get(n, -200))
    line = lambda t, n, v: json.dumps(dict(t=t, k='net', at=None, v=v, n=n), separators=(',', ':'))
    with cut.alone():
        path = f'from/laptop/Drives/{day}.jsonl'; best = dict(heard)
        for q in filter(None, map(cut.known, cut.lines(path))): best[q['n']] = max(q['v'], best.get(q['n'], -200))
        if best: cut.put('laptop', path, [line(start, n, v) for n, v in sorted(best.items())], rules)
        was = [q for q in map(cut.known, cut.lines('from/laptop/Memory/now.jsonl')) if q]
        # A minute after connecting the list holds only our own network any more: then the full one says better where the laptop is, as long as it is of the last hour. The same list again says nothing new
        if heard and not (was and set(heard) <= {q['n'] for q in was} and now - was[0]['t'] < 3600): cut.put('laptop', 'from/laptop/Memory/now.jsonl', [line(int(now), n, v) for n, v in sorted(heard.items())], rules)
        first = str(datetime.date.fromisoformat(day) - datetime.timedelta(DAYS))
        for d, p in list(cut.holds()):
            if d == 'laptop' and '/Drives/' in p and p[-16:-6] < first: os.unlink(f'{cut.HOME}/{p}')
    cut.ring()
if __name__ == '__main__': cut.begin(); note(around(), time.time())
