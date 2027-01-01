"""Servers and boards: rows in the Line that open a terminal (ssh:NAME, ssh:NAME/logs, ssh:NAME/screen, serial:ttyUSB0), and the person's own list as a sheet (machines:).

The names come from ~/.ssh/config, which is only read here, and from what Tailscale on this computer knows. Nobody out there is asked anything before Enter."""
import collections, fnmatch, glob, json, os, re, shlex, shutil
from datetime import datetime
import sources
from clerk import No, flat, peek, recall, run, slurp

LIST, LOG = os.path.expanduser('~/.ssh/config'), os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}') + '/astrid/serial'
NAME, WHERE = re.compile(r'(?!-)[\w.@:%+-]+', re.ASCII), re.compile(r'(?!-)[\w.:-]+', re.ASCII)        # what may stand in a command
PHONES = 'android', 'ios', 'tvos'
SHELL, LOGS = 'tmux new -A -s astrid || $SHELL -l; exit 0', 'journalctl -n 200 -f || tail -n 200 -F /var/log/syslog /var/log/messages 2>/dev/null'
# $1 is what to say, $2 the end that is no end; the rest is the program. A line that broke while the lid was closed is one key away, and the window with its last words stays
AGAIN = 'w=$1 e=$2; shift 2; while :; do "$@"; r=$?; case $r in $e) ;; *) exit $r;; esac; printf "\\n%s. Enter tries again, Ctrl+C leaves " "$w"; read -r _ || exit; done'
# A server always ends that with 0, and a line that broke is 255. Anything else is a switch or a router that takes no command: then the same once more without one
PLAIN = '"$@" "$0"; r=$?; [ $r = 0 ] || [ $r = 255 ] && exit $r; exec "$@"'
# picocom writes down what the board says. A board that never stops talking would fill the memory in a day, so only the end of it is kept. Each time it is opened there is a line with the time
BOARD = 'l=$1; shift; printf "\\n--- %s ---\\n" "$(date "+%b %-d, %-I:%M %p")" >> "$l"; (while sleep 60; do [ "$(stat -c %s "$l")" -gt 20000000 ] && tail -c 5000000 "$l" > "$l.new" && cat "$l.new" > "$l"; rm -f "$l.new"; done) & trap "kill $!" EXIT; echo "Ctrl+A, then Ctrl+X ends it. Ctrl+A, then Ctrl+U or Ctrl+D makes it faster or slower than 115,200"; ' + AGAIN
FIRST = '# A machine looks like this, without the # in front:\n#\n# Host nas\n#     HostName nas.example.org\n#     User sam\n'
Machine = collections.namedtuple('Machine', 'host ip user net on os listed since', defaults=(None,))        # since: when one that is off was last there
TAKES = 'ssh:', 'serial:', 'machines:'
READY, rest = 300, []        # rows that stand ready in the Line, which keeps 500 of all sources. A longer list has the rest of them here, for rows()


# ---- machines

def lines(path, block=('host', ['*']), deep=0, seen=None):
    """The words of each line, with the lists that are named in it put in their place, as ssh does it. After such a list goes on what was said before it: `block`."""
    seen = [] if seen is None else seen
    try:
        if deep > 8 or len(seen) > 999: return
        seen.append(path); l = slurp(path)[0].splitlines()
    except (OSError, No): return
    for x in l:
        try: w = shlex.split(re.sub(r'^(\s*\w+)\s*=\s*', r'\1 ', x), comments=True)
        except ValueError: continue
        if w[:1] and w[0].lower() == 'include':
            for p in w[1:]: p = os.path.expanduser(p); yield from (y for f in sorted(glob.glob(os.path.join(os.path.dirname(LIST), p)))[:999] for y in lines(f, block, deep + 1, seen)); yield block
        elif len(w) > 1: x = w[0].lower(), w[1:]; block = x if x[0] in ('host', 'match') else block; yield x
def fits(name, block): return any(fnmatch.fnmatchcase(name, p) for p in block) and not any(p[:1] == '!' and fnmatch.fnmatchcase(name, p[1:]) for p in block)
def machines(phones=False):
    """By their names, in the order of the list. Then what else is in the tailnet, without what has no shell."""
    out, block, said = {}, ['*'], []
    for key, w in lines(LIST):
        if key == 'match': block = ['*'] * (w == ['all'])
        elif key == 'host': block = w; [out.setdefault(n, {}) for n in w if NAME.fullmatch(n)]        # neither patterns nor what is taken out of one
        elif key in ('hostname', 'user'): said.append((block, key, w[0]))
    for block, key, value in said:        # what is said first counts
        for n in out if re.search('[*?!]', ' '.join(block)) else block:
            if n in out and fits(n, block): out[n].setdefault(key, value)
    out = {n: Machine(d.get('hostname', n).replace('%h', n), '', d.get('user', ''), False, True, '', True) for n, d in out.items() if d.get('user') != 'git'}        # a place for code has no shell
    try: d = json.loads(run('tailscale', 'status', '--json', wait=.8))
    except (No, ValueError): d = {}
    for p in sorted((d.get('Peer') or {}).values(), key=lambda p: (not p.get('Online'), p.get('DNSName', ''))) if d.get('BackendState') == 'Running' else []:
        full = p.get('DNSName', '').rstrip('.'); n = full.split('.')[0]; ips = p.get('TailscaleIPs') or ['']; on, kind = bool(p.get('Online')), p.get('OS', '').lower(); known = [k for k, m in out.items() if m.host.lower() in (full, n, *ips)]; since = None if on else seen(p.get('LastSeen'))
        for k in known: out[k] = out[k]._replace(ip=ips[0], net=True, on=on, os=kind, since=since)
        if not known and n not in out and NAME.fullmatch(n) and WHERE.fullmatch(ips[0]) and (phones or kind not in PHONES): out[n] = Machine(ips[0], ips[0], '', True, on, kind, False, since)
    return out
def seen(t):
    try: d = datetime.fromisoformat(re.sub(r'\.\d+', '', t)); return round(d.timestamp()) if d.year > 2000 else None
    except (TypeError, ValueError): return None
def listed():
    """For the world: names, and whether Tailscale calls them on. No address. One that is the same as a device of the person's goes by the name of that."""
    return [{'name': recall('world-same', n) or n, 'on': m.net and m.on, 'since': m.since} for n, m in machines().items()]
def ssh(name, m, there): return ['ssh', '-t', *([] if m.listed else ['-o', f'HostName={m.ip}', '-o', f'HostKeyAlias={name}']), '--', name, *there]        # Tailscale's own names need its own name server
def terminal(title, *cmd): return {'run': ['foot', f'--title={title}', '--term=xterm-256color', 'sh', '-c', *cmd]}        # other machines do not know foot
def remote(name, part):
    m = machines().get(name)
    if not m or part not in ('', 'logs', 'screen'): raise No(f'There is no machine called {flat(name)[:60]}')
    if part == 'screen':
        if not WHERE.fullmatch(m.host): raise No(f'Where {name} is does not stand in your list')
        to = ('rdp' if m.os == 'windows' else 'vnc') + '://' + (f'[{m.host}]' if m.host.count(':') > 1 else m.host)
        if shutil.which('remmina'): return {'run': ['remmina', '-c', to]}
        return terminal('Remmina', '/usr/lib/astrid/os-sys install remmina freerdp libvncserver && { setsid remmina -c "$1" >/dev/null 2>&1 & sleep 2; exit; }; printf "\\nEnter closes this "; read -r _', 'sh', to)
    say = f'{name} does not answer, or did not let you in' + ('' if m.listed else '. Another name than yours there? Write it into "Machines: your list"')
    return terminal(name if not part else f'{name}, logs', AGAIN, 'sh', say, '255', *(ssh(name, m, [LOGS]) if part else ssh(name, m, []) if m.os == 'windows' else ['sh', '-c', PLAIN, SHELL, *ssh(name, m, [])]))


# ---- boards

def boards():
    """What is plugged in and speaks over a serial line: its name there, and what it says about itself."""
    out = {}
    for p in sorted(glob.glob(sources.SYS + '/class/tty/tty[UA][SC][BM]*'), key=lambda p: (len(p), p)):
        tty, d = os.path.basename(p), os.path.realpath(p + '/device')
        if not re.fullmatch(r'tty(USB|ACM)\d{1,3}', tty): continue
        for _ in range(4):
            if os.path.exists(d + '/idVendor'): break
            d = os.path.dirname(d)
        product, maker, number = (flat(peek(f'{d}/{x}'))[:60] for x in ('product', 'manufacturer', 'serial')); out[tty] = re.sub(r'(?<=\w) (USB|UART)\b.*', '', product) or 'A board', maker, number
    return out
def holder(path):
    """Which program has it open now, as far as one may see."""
    for f in glob.glob(sources.PROC + '/[0-9]*/fd/*'):
        try:
            if os.readlink(f) == path: return flat(peek(f'{os.path.dirname(os.path.dirname(f))}/comm')) or 'Another program'
        except OSError: pass
def serial(tty):
    port = sources.port(tty)
    if not os.path.exists(port): raise No(f'{tty} is not plugged in')
    who = holder(os.path.realpath(port))
    if who == 'picocom': raise No(f'{tty} is open already')
    if who: raise No(f'{"A piece" if who == "cat" else who} is reading {tty}. Close it first')
    if not os.access(port, os.R_OK | os.W_OK): raise No(f'Only who is in the group "uucp" may use {tty}')
    os.makedirs(LOG, 0o700, exist_ok=True); log = f'{LOG}/{tty}.log'
    return terminal(f'{boards().get(tty, ("A board",))[0]}, {tty}', BOARD, 'sh', log, f'{tty} is gone or taken', '[1-9]*', 'picocom', '-q', '-b', '115200', '--logfile', log, port)


# ---- what the clerk asks for

def names():
    screen = 'Remmina' if shutil.which('remmina') else 'Remmina, not installed yet'; l = []
    for n, m in machines().items():
        net = (', tailnet' if m.net else '') + ('' if m.on else ', not online now'); hit = lambda part, name, note, *others: l.append({'key': f'ssh:{n}{part}', 'name': name, 'note': note, 'others': list(others), 'at': f'ssh:{n}{part}'})
        hit('', n, 'Opens its shell' + net, f'ssh {n}', 'ssh', 'servers', 'machines'); hit('/logs', f'{n}: logs', 'Follows them in a terminal', f'logs of {n}'); hit('/screen', f'{n}: its screen', screen, f'screen of {n}')
    if len(l) > READY: l.sort(key=lambda h: '/' in h['at'])        # the shells first
    rest[:] = l[READY:]; l[:] = l[:READY]; l[:0] = [{'key': f'serial:{t}', 'name': f'{b}, {t}', 'note': ', '.join(filter(None, ('Opens its line', maker, number and f'number {number}'))), 'others': ['serial', 'board', 'console', t], 'at': f'serial:{t}'} for t, (b, maker, number) in boards().items()]
    return [{'key': 'machines:', 'name': 'Machines: your list', 'note': 'Add one, or change it', 'others': ['ssh', 'servers', 'add a machine'], 'at': 'machines:'}] + l        # first, as the Line has an end
def rows(words, front, more):
    if re.fullmatch(r'(?i)\s*(serial|(the |my )?board|(serial )?console|tty\w*)\s*', words) and not boards(): return [{'key': 'serial:', 'name': 'No board is plugged in'}]
    return [h for h in rest if all(w in f'{h["name"]} {h["others"][0]}'.lower() for w in words.lower().split())][:3]
def show(at, more):
    kind, _, name = at.partition(':')
    if kind == 'serial': return serial(name)
    if kind == 'ssh': return remote(*name.partition('/')[::2])
    road = [['Machines', 'machines:'], ['Your list', 'machines:']]
    if os.path.exists(LIST): return {'road': road, 'says': 'ssh uses this list too', 'body': {'file': LIST, 'kind': 'ini', 'asked': True}, 'foot': ['Ctrl+S saves']}
    return {'road': road, 'says': 'You have no list yet', 'rows': [{'id': 'begin', 'text': 'Begin one', 'note': 'With an example in it'}], 'foot': ['Enter begins it']}
def word(at, name, ids, text, who):
    if at != 'machines:' or name != 'open' or list(ids) != ['begin']: raise No('That does nothing here')
    if who != 'person': raise No('Only the person does that')
    os.makedirs(os.path.dirname(LIST), 0o700, exist_ok=True)
    with open(LIST, 'x', opener=lambda p, how: os.open(p, how, 0o600)) as f: f.write(FIRST)
    return {'to': 'machines:list'}        # the same sheet under another name, so that the window goes there and the keyboard into the text
