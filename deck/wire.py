"""What goes over the network you are in: records packets for a while, and says who talked with whom, about what, and what went without encryption.
It only listens at this device's own connection: on Wi-Fi that is its own traffic and what is said to everyone, on its hotspot all of its guests', on a cable whatever the switch sends. It pulls nothing towards itself.
dumpcap records as root; tshark, which has to understand what strangers sent, reads the file as `look`, a user without rights. The recording stays on this device; the summary goes to /astrid/own/Captures, and with the backup to the Deck."""
import json, os, re, subprocess, sys, time
from pathlib import Path

RAW, OUT = Path(os.environ.get('CAPTURES', '/astrid/captures')), Path(os.environ.get('CAPTURES_OUT', '/astrid/own/Captures')); MOST = 200_000  # kB
FIELDS = 'frame.time_epoch frame.len eth.src eth.dst ip.src ip.dst ipv6.src ipv6.dst _ws.col.protocol tcp.srcport tcp.dstport udp.srcport udp.dstport dns.qry.name dns.resp.name dns.a tls.handshake.extensions_server_name http.host dhcp.option.hostname http.user_agent dns.flags.response'.split()
CLEAR = {21: 'FTP', 23: 'Telnet', 25: 'SMTP', 80: 'HTTP', 110: 'POP3', 143: 'IMAP', 161: 'SNMP', 389: 'LDAP', 513: 'rlogin', 514: 'Syslog', 554: 'RTSP', 1883: 'MQTT', 5060: 'SIP', 5900: 'VNC', 8080: 'HTTP', 9100: 'Printer', 502: 'Modbus', 69: 'TFTP'}
plain = lambda s: ' '.join(re.sub(r'[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069]', ' ', str(s)).split())[:120]
private = lambda ip: bool(re.match(r'(10|127|192\.168|169\.254|172\.(1[6-9]|2\d|3[01])|100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7]))\.|fe[89ab]|f[cd]', ip))
def many(ip): return ip.startswith(('224.', '239.', 'ff', '255.')) or ip.endswith('.255')


def links():
    """Connections that can be listened to: (name, what it is)."""
    out = []
    for p in sorted(Path('/sys/class/net').iterdir()) if Path('/sys/class/net').is_dir() else []:
        try: up = (p / 'operstate').read_text().strip() == 'up'
        except OSError: continue
        if up and p.name != 'lo' and not p.name.startswith(('wwan', 'docker', 'veth')): out.append((p.name, 'Wi-Fi' if (p / 'wireless').exists() else 'VPN' if p.name.startswith(('wg', 'tun')) else 'Cable'))
    return out
def record(link, secs, name):
    """Starts recording. End it with stop()."""
    p = RAW / f'{name}.pcapng'; subprocess.run(['sudo', '-n', 'install', '-m', '640', '-o', 'root', '-g', 'hands', '/dev/null', str(p)], check=True, stdin=subprocess.DEVNULL)
    return p, subprocess.Popen(['sudo', '-n', 'dumpcap', '-q', *(['-p'] if link.startswith('wl') else []), '-i', link, '-a', f'duration:{secs}', '-a', f'filesize:{MOST}', '-w', str(p)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
def stop(p): p.poll() is None and subprocess.run(['sudo', '-n', 'pkill', '-INT', '-P', str(p.pid)], stdin=subprocess.DEVNULL)


def boil(rows):
    """From one line per packet to hosts, talks and names."""
    hosts, talks, names, known, n, total, t0, t1 = {}, {}, {}, {}, 0, 0, 0, 0
    def host(ip, mac, t): h = hosts.setdefault(ip, dict(ip=ip, mac='', name='', local=private(ip), sent=0, received=0, first=t, last=t)); h['last'] = t; h['mac'] = h['mac'] or (mac if h['local'] else ''); return h
    def name(ip, v, how):
        for q in v.split(','):
            if (q := plain(q).rstrip('.').lower()) and ip: k = (ip, q, how); names[k] = names.get(k, 0) + 1
    for l in rows:
        v = dict(zip(FIELDS, l.rstrip('\n').split('\t') + [''] * len(FIELDS)))
        try: t, size = float(v['frame.time_epoch']), int(v['frame.len'])
        except ValueError: continue
        n += 1; total += size; t0 = t0 or t; t1 = t; a, b = (v['ip.src'] or v['ipv6.src']).split(',')[0], (v['ip.dst'] or v['ipv6.dst']).split(',')[0]
        if not a or not b: continue
        h = host(a, v['eth.src'], t); h['sent'] += size
        if not many(b): host(b, v['eth.dst'], t)['received'] += size
        sp, dp = [int(q.split(',')[0]) if q else 0 for q in ((v['tcp.srcport'] or v['udp.srcport']), (v['tcp.dstport'] or v['udp.dstport']))]; port = min(sp, dp) if sp and dp and min(sp, dp) < 1024 else dp if dp in CLEAR or dp < sp else sp; how = CLEAR.get(port) or v['_ws.col.protocol'].split(',')[0][:16] or 'IP'; how = 'HTTPS' if port == 443 else how
        if not many(b): k = (*sorted((a, b)), port); q = talks.setdefault(k, [k[0], k[1], how, port, 0, 0, int(port in CLEAR and v['_ws.col.protocol'] not in ('TLSv1.2', 'TLSv1.3', 'SSH'))]); q[4] += 1; q[5] += size
        if v['dns.qry.name'] and v['dns.flags.response'] not in ('1', 'True') and port != 5353: name(a, v['dns.qry.name'], 'dns')
        if v['tls.handshake.extensions_server_name']: name(a, v['tls.handshake.extensions_server_name'], 'tls'); known.setdefault(b, plain(v['tls.handshake.extensions_server_name']))
        if v['http.host']: name(a, v['http.host'], 'http'); known.setdefault(b, plain(v['http.host']))
        if v['http.user_agent']: name(a, v['http.user_agent'], 'program')
        if v['dns.a'] and v['dns.qry.name'] and port != 5353: [known.setdefault(ip, plain(v['dns.qry.name'].split(',')[0])) for ip in v['dns.a'].split(',')]
        if v['dhcp.option.hostname']: known[a if a != '0.0.0.0' else b] = plain(v['dhcp.option.hostname'])
        if port == 5353 and (m := re.search(r'([\w-]+)\.local\b', v['dns.resp.name'])) and h['local']: known.setdefault(a, plain(m[1]))
    for ip, h in hosts.items(): h['name'] = known.get(ip, '')
    top = sorted(hosts.values(), key=lambda h: -(h['sent'] + h['received']))[:400]; return dict(packets=n, bytes=total, seconds=round(t1 - t0, 1), hosts=top, talks=sorted(talks.values(), key=lambda q: -q[5])[:1500], names=sorted(([*k, c] for k, c in names.items()), key=lambda q: -q[3])[:1500])
def study(path, title='', network='', link='', keep=True):
    """The summary of a recording: also written down for the Deck."""
    cmd = ['tshark', '-n', '-r', str(path), '-T', 'fields', '-E', 'occurrence=a', *(x for f in FIELDS for x in ('-e', f))]; cmd = ['sudo', '-n', '-u', 'look', 'env', 'HOME=/tmp', 'nice', *cmd] if RAW.as_posix().startswith('/astrid') else cmd
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors='replace', stdin=subprocess.DEVNULL) as p: s = boil(p.stdout); why = p.stderr.read()
    if not s['packets']: raise RuntimeError(plain(why)[-160:] or 'Nothing was heard')
    s = dict(time=path.stat().st_mtime - s['seconds'], title=title or path.stem, network=network, link=link) | s; OUT.is_dir() and (OUT / f'{path.stem}.json').write_text(json.dumps(s, ensure_ascii=False)); keep or drop(path.stem, True); return s
def every(): return sorted((dict(id=p.stem, at=p.stat().st_mtime, raw=(RAW / f'{p.stem}.pcapng').exists()) for p in OUT.glob('*.json')), key=lambda q: -q['at']) if OUT.is_dir() else []
def drop(name, raw=False): subprocess.run(['sudo', '-n', 'rm', '-f', str(RAW / f'{Path(name).name}.pcapng')], stdin=subprocess.DEVNULL); raw or (OUT / f'{Path(name).name}.json').unlink(missing_ok=True)


def demo():
    r = lambda **k: '\t'.join(str(k.get(f.replace('.', '_'), '')) for f in FIELDS); a, c = '10.0.0.5', '192.0.2.7'
    s = boil([r(frame_time_epoch=100, frame_len=80, eth_src='02:00:00:00:00:05', ip_src=a, ip_dst='10.0.0.1', _ws_col_protocol='DNS', udp_srcport=5000, udp_dstport=53, dns_qry_name='lamp.example'), r(frame_time_epoch=100.1, frame_len=120, ip_src='10.0.0.1', ip_dst=a, _ws_col_protocol='DNS', udp_srcport=53, udp_dstport=5000, dns_qry_name='lamp.example', dns_a=c, dns_flags_response='1'),
              r(frame_time_epoch=101, frame_len=300, ip_src=a, ip_dst=c, _ws_col_protocol='HTTP', tcp_srcport=40000, tcp_dstport=80, http_host='lamp.example'), r(frame_time_epoch=102, frame_len=900, ip_src=c, ip_dst=a, _ws_col_protocol='TCP', tcp_srcport=80, tcp_dstport=40000), r(frame_time_epoch=103, frame_len=600, ip_src=a, ip_dst='198.51.100.9', _ws_col_protocol='TLSv1.3', tcp_srcport=40001, tcp_dstport=443, tls_handshake_extensions_server_name='safe.example'), r(frame_time_epoch=104, frame_len=70, ip_src=a, ip_dst='224.0.0.251', _ws_col_protocol='MDNS', udp_srcport=5353, udp_dstport=5353, dns_resp_name='desk-pi.local'), 'junk'])
    h = {q['ip']: q for q in s['hosts']}; assert s['packets'] == 6 and h[a]['local'] and h[a]['name'] == 'desk-pi' and h[c]['name'] == 'lamp.example' and not h[c]['local'] and h[c]['sent'] == 900, h
    assert {(q[2], q[6]) for q in s['talks']} == {('DNS', 0), ('HTTP', 1), ('HTTPS', 0)} and [a, 'safe.example', 'tls', 1] in s['names'] and [a, 'lamp.example', 'dns', 1] in s['names'], s['talks']; print('wire ok')


if __name__ == '__main__': demo() if sys.argv[1:] in ([], ['demo']) else print(json.dumps({k: v if not isinstance(v, list) else len(v) for k, v in study(Path(sys.argv[1])).items()}))
