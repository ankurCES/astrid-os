#!/usr/bin/python3 -I
"""The one way Astrid has to change this computer: a short list of actions, each shown first, each allowed by hand.

astrid-root.socket starts it as root. A program of the person at the screen proposes an action (os-sys, the Line). The helper answers in plain words and with
the exact command, and waits up to a minute for Super+Y, held for one second on a keyboard of this computer. It reads that keyboard itself. What programs type
and click never arrives there, so no program can say yes.

What this protects: Astrid, a page it read or any program that runs as the person cannot install, remove, switch or take back anything unless somebody presses
real keys. And a yes got by a trick opens only what is on the list: signed packages from Arch's own repositories, programs from Flathub, a few services, name, time
zone, kept states, one letter, exactly as the mail service (os/mail) has sealed it, the word to Astrid's own hand (os/bin/desk) that it may press one button, the way back in for
your devices and shells after a held Escape has put everybody out (root/out), and a page on which devices of the person's own Tailscale account can look at the desktop, and work there if that was allowed.

Such a device counts only after the screen was locked and opened again with the password, which root compares itself: nobody can say that it was so without knowing it. So does each right it gets later.
What only takes away, closing that page, putting a device out or taking a right from it, needs no yes and nobody at the screen. Putting one out is also all that the page itself may ask for here.
Behind the lock nobody sees anything, unless the person left the laptop open for one of these devices. That stands in left.json, which only root can write (stands).

What it does not protect:
- The question is drawn by the person's own programs, and a hostile one could cover it or show another text.
- Who can use sudo without this helper does not need it: a caught password, or a rule that asks for none.
- Who may write to /dev/input can press real keys. The person must not be in the group "input". And what draws the screen (niri) holds the keyboards open:
  a program that puts itself in niri's place, through the person's own settings, can press them from the next sign-in on.
- Who sits at the open screen is the person. While it is locked, nothing can be allowed.
- A device waits up to five minutes for that password. Whoever types it in that time lets the device in, also if somebody else said yes before: so the lock screen names it (door/lock.qml), a held Escape
  sends it away, and for a week the Line says after each unlocking who can get in (bin/uses).
- The limits in astrid-root.service hold for this program, which reads what strangers send. The work itself runs outside of them, as a unit of its own.
Bluetooth keyboards do not count: they reach the system the same way as simulated ones."""
import asyncio, base64, configparser, contextlib, glob, grp, json, os, pwd, re, secrets, shlex, socket, struct, sys, time, traceback, zoneinfo
from collections import namedtuple
from types import SimpleNamespace

STATE, DB, LISTS, DEVICES, INPUTS = '/usr/lib/astrid/root/state', '/run/astrid-root/db', '/var/lib/pacman/sync', '/dev/input', '/sys/class/input'
MAIL, SEND, FLATS = '/run/astrid/mail.sock', '/usr/share/astrid/mail/send', '/var/lib/flatpak'
SEAL, SETUP = '/usr/lib/astrid/root/seal', 'systemctl reboot --firmware-setup'        # Secure Boot; restarts into the computer's own settings
RENEW = '/usr/lib/astrid/root/renew'        # new versions of this desktop
CAMERA, FACE = '/usr/lib/astrid/root/camera', '/run/astrid/face.sock'        # the second: who knows the person's face (os/face)
OFF = '/var/lib/astrid/camera-off'        # root/camera
OUT, SHUT, OPEN, SNAPS = '/usr/lib/astrid/root/out', '/etc/astrid/nobody', '/etc/astrid/door', '/.snapshots'
PLUG = '/usr/lib/gstreamer-1.0/libgst{}.so'        # what makes the picture
GUESTS, GATE, PAGE = '/home/.astrid-guests/guests.json', '/run/astrid/door/door.sock', 'unix:/run/astrid/door/page.sock'
WAITS, KNOWS, WAIT = '/run/astrid-root/waits', '/usr/bin/unix_chkpwd', 300        # there while something waits for the password (root/unlocked), with the words of the lock screen for it; compares one; seconds
LEFT, HELD, POWER = '/run/astrid-root/left.json', '/run/astrid-out.held', '/sys/class/power_supply/BAT*/status'        # for whom the laptop was left open; touched at each held Escape (root/out)
SOON, OLD, LONG = 10, 15, 12 * 3600        # seconds: so soon the screen has to be locked; a left.json that was not touched for so long is over for all who read it; the longest time for it
ALL = 'the whole screen'
ASK, HOLD, IDLE, PAUSE = 60, 1, 600, 300
FETCH = 60        # nothing else can be asked meanwhile, so a network that swallows everything must not hold it up for long
PACKAGE, HOST, KEPT, DATED = r'[A-Za-z0-9@_+][A-Za-z0-9@._+-]{0,127}', r'[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?', r'(?!now$)[a-z][a-z0-9-]{0,23}', r'[0-9]{8}-[0-9]{6}'
LETTER, DEVICE, APP = r'[0-9a-z]{6,20}', r'[\w-]{1,64}', r'(?=.{5,120}\Z)[A-Za-z][\w-]*(\.[\w-]+){2,}'
REPOS = {'core', 'extra', 'multilib'}
# without these it does not start, connect, ask or come back
NEVER = re.compile(r'base|linux(-lts)?|linux-firmware.*|.*-ucode|socat|swayidle|mkinitcpio.*|systemd.*|glibc|bash|coreutils|pacman.*|archlinux-keyring|btrfs-progs|cryptsetup|dosfstools|tpm2-.*|networkmanager|nftables|sudo|polkit|greetd.*|niri|quickshell|qt6-(base|declarative|wayland)|mesa|vulkan-(intel|radeon)|nvidia-.*|pipewire.*|wireplumber|python|astrid.*')
NEW = re.compile(r'linux(-lts)?|systemd|glibc|nvidia-.*|mesa|niri|quickshell|qt6-base')        # used until the next start in the old version
# what a person calls it, what is switched on, what else belongs to it. Those with a socket start when they are needed
SERVICES = {'bluetooth': ('Bluetooth', 'bluetooth.service'), 'cups': ('printing', 'cups.socket', 'cups.service'), 'docker': ('Docker', 'docker.socket', 'docker.service'), 'podman': ('Podman', 'podman.socket', 'podman.service'),
            'sshd': ('SSH', 'sshd.service'), 'tailscaled': ('Tailscale', 'tailscaled.service'), 'avahi-daemon': ('Avahi', 'avahi-daemon.service', 'avahi-daemon.socket')}
VERBS = {'start': 'Start {}, until the next restart', 'stop': 'Stop {}, until the next restart', 'restart': 'Restart {}', 'enable': 'Turn on {}, now and at every start', 'disable': 'Turn off {}, now and at every start'}
PACMAN = ['--noconfirm', '--noprogressbar', '--color=never']
# systemd-inhibit makes programs end when nobody reads what they say. pacman has to go on also when this helper is gone
AWAKE = ['systemd-inhibit', '--what=shutdown:sleep:handle-lid-switch', '--mode=block', '--who=Astrid', '--why=Changing the system', 'env', '--ignore-signal=PIPE']
# what went wrong, in words
WORDS = [(r'(.+)\nerror: command failed to execute correctly', r'\1'), (r'target not found: (\S+)', r'There is no package called \1'), (r'removing (\S+) breaks dependency .* required by (\S+)', r'\2 needs \1, so it stays'),
         (r'installing (\S+) .* breaks dependency .* required by niri\b', r"Astrid's desktop cannot work with the new \1 yet. The system stays as it is until the desktop is updated"),        # our engine names the libraries it was built with
         (r'unable to lock database', 'Something else is changing packages, or the power went while it did. Wait a moment. If it stays like this, go back to the last state: os-sys states'),
         (r'are in conflict', 'It cannot be together with something that is installed. Nothing was changed'), (r'not enough free disk space', 'The disk is too full. Nothing was changed'),
         (r"Can't find ref (\S+)|No remote refs found for ‘?([\w.-]+)", 'Flathub has nothing with this name'), (r'min-free-space|No space left', 'The disk is too full'), (r'Unable to load summary|Error searching remote', 'Flathub does not answer. Check the network'), (r'failed to synchronize|resolve host', 'The package servers do not answer. Check the network'), (r'failed retrieving file|failed to retrieve', 'A package could not be fetched. Check the network, do os-sys update, then try again')]
Plan = namedtuple('Plan', 'title lines steps note all head')


class No(Exception):
    """It is not going to happen, and why, for a person."""
    code, more = 1, {}
class Nobody(No): """Nobody at the screen could answer."""; more = {'nobody': True}
class Unready(No): """The person has to turn something on first, at this address."""; more = {'at': 'https://login.tailscale.com/admin/dns'}
class Already(No): """There is nothing to do."""; code = 0


# ---- what is asked for: exact keys, exact types, whole patterns. Everything else ends here

def word(pattern, v): return type(v) is str and re.fullmatch(pattern, v, re.ASCII) is not None        # fullmatch, as $ lets a newline through
def says(least, most): return lambda v: type(v) is str and least <= len(v) <= most and v.isprintable() and v == v.strip() and not set('“”') & set(v)        # a name that others gave, in one line, and it cannot end its own quotation marks
def flag(v): return type(v) is bool
def packs(v): return type(v) is list and 0 < len(v) <= 32 and all(word(PACKAGE, n) for n in v) and len(set(v)) == len(v)

ACTIONS = {'install': ('Say the exact names of packages, up to 32', {'names': packs}), 'remove': ('Say the exact names of packages, up to 32', {'names': packs}), 'update': ('It takes nothing else', {}), 'secure-boot': ('It takes nothing else', {}),
           'service': (f'Such as: enable cups. Verbs: {" ".join(VERBS)}. Services: {" ".join(SERVICES)}', {'verb': lambda v: type(v) is str and v in VERBS, 'name': lambda v: type(v) is str and v in SERVICES}),
           'hostname': ('A name for the computer is made of small letters, digits and -', {'name': lambda v: word(HOST, v)}),
           'timezone': ('Such as America/Chicago', {'zone': lambda v: type(v) is str and v in zoneinfo.available_timezones()}),
           'keep': ('A name is made of small letters, digits and -, such as before-trip', {'name': lambda v: word(KEPT, v)}), 'goback': ('See the names with os-sys states', {'name': lambda v: word(f'{KEPT}|{DATED}', v)}),
           'app': ('Say the name that Flathub uses, such as org.blender.Blender', {'id': lambda v: word(APP, v)}), 'app-remove': ('Say the name that Flathub uses, such as org.blender.Blender', {'id': lambda v: word(APP, v)}), 'send': ('Letters are sent from Mail', {'id': lambda v: word(LETTER, v)}),
           'press': ('Buttons are pressed by desk', {'name': says(0, 90), 'window': says(1, 90)}), 'let-again': ('It takes nothing else', {}),
           'camera': ('It is on or off: os-sys camera off', {'on': flag}), 'face': ('It is on or off: os-sys face on', {'on': flag}), 'tries': ('Such as: os-sys tries, or os-sys tries empty', {'empty': flag}),
           'door': ('It is opened or closed: os-sys door open', {'open': flag}), 'let-in': ('A device is let in while it asks: os-sys let-in', {'id': lambda v: word(DEVICE, v), 'ask': flag, 'work': flag}), 'let-go': ('Such as: os-sys let-go NAME', {'id': lambda v: word(DEVICE, v)}),
           'may': ('Such as: os-sys may NAME work', {'id': lambda v: word(DEVICE, v), 'ask': flag, 'work': flag}),
           'leave-open': ('The Line leaves it open: leave it open for my phone', {'id': lambda v: word(DEVICE, v), 'window': lambda v: v == 'all' or type(v) is int and 0 < v < 1 << 64, 'thing': says(1, 24), 'work': flag, 'until': lambda v: type(v) is int and 0 < v < 1 << 40})}
KEYS = {'propose': {'do', 'action', 'args'}, 'refuse': {'do', 'id'}, 'watch': {'do'}, 'states': {'do'}, 'unlocked': {'do', 'with'}}

KIND = {'send': 1, 'press': 2, 'let-again': 3, 'door': 4, 'let-in': 5, 'may': 6, 'leave-open': 7, 'camera': 8, 'face': 9, 'tries': 10}

def understood(line):
    def pairs(p):
        if len(dict(p)) != len(p): raise ValueError('a key twice')
        return dict(p)
    try: m = json.loads(line.decode(), object_pairs_hook=pairs)
    except (ValueError, RecursionError): raise No('Not understood') from None
    do = m.get('do') if type(m) is dict else None
    if type(do) is not str or set(m) != KEYS.get(do) or do == 'refuse' and type(m['id']) is not str or do == 'unlocked' and not word('[A-Za-z0-9+/=]{1,4096}', m['with']): raise No('Not understood')
    if do == 'propose':
        a = m['args']
        if type(m['action']) is not str or m['action'] not in ACTIONS: raise No('That is not on the list: ' + ' '.join(ACTIONS))
        hint, checks = ACTIONS[m['action']]
        if type(a) is not dict or set(a) != set(checks) or not all(check(a[k]) for k, check in checks.items()): raise No(hint)
    return m


# ---- asking and working

async def ask(*argv):
    """Runs a command that only looks. (code, output, errors)"""
    p = await asyncio.create_subprocess_exec(*argv, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try: out, err = await asyncio.wait_for(p.communicate(), 60)
    except TimeoutError: p.kill(); await p.wait(); raise No(f'{argv[0]} does not answer') from None
    return p.returncode, out.decode(errors='replace').strip(), err.decode(errors='replace').strip()

async def job(unit, argv, each=lambda line: None, about=()):
    """Runs a command that changes something: as a unit of its own, so it goes on when this helper is restarted, and without this helper's limits, which would break pacman."""
    p = await asyncio.create_subprocess_exec('systemd-run', '--quiet', '--collect', '--wait', '--pipe', f'--unit={unit}', '--setenv=LC_ALL=C.UTF-8', '-p', 'PrivateTmp=yes', '-p', 'ProtectHome=tmpfs', *about, '--', *argv,
                                             stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, limit=1 << 20)
    text = []
    while raw := await p.stdout.readline():
        if line := ''.join(c for c in raw.decode(errors='replace') if c.isprintable()).strip()[:9000]: text.append(line); each(line[:300])
    return await p.wait(), '\n'.join(text)

def reason(text):
    for pattern, words in WORDS:
        if m := re.search(pattern, text): return m.expand(words)
    lines = text.splitlines(); return re.sub('^error: ', '', next((l for l in lines if l.startswith('error: ')), lines[-1] if lines else 'It did not work'))[:300]

def admin(uid):
    try: p, g = pwd.getpwuid(uid), grp.getgrnam('wheel')
    except KeyError: return False
    return p.pw_name in g.gr_mem or p.pw_gid == g.gr_gid
def is_door(uid):
    """The page for the person's own devices (door/out). It may put a device out that got lost, and nothing else."""
    try: return pwd.getpwuid(uid).pw_name == 'astrid-door'
    except KeyError: return False

async def seated(uid):
    """The person must be at the open screen: signed in there, in front, not locked. A sign-in over the network never is, though the system calls it active."""
    _, s, _ = await ask('loginctl', 'show-seat', 'seat0', '-p', 'ActiveSession', '--value'); text = ''
    if word(r'\w{1,64}', s): _, text, _ = await ask('loginctl', 'show-session', s, '-p', 'User', '-p', 'Class', '-p', 'State', '-p', 'LockedHint')
    d = dict(l.partition('=')[::2] for l in text.splitlines())
    if (d.get('User'), d.get('Class'), d.get('State')) != (str(uid), 'user', 'active') or not admin(uid): raise Nobody('Only the person at the screen of this computer can be asked. From another machine, use sudo')
    if d.get('LockedHint') != 'no': raise Nobody('The screen is locked. Try again when somebody is there')
    return s


# ---- what would be done

def size(n): return f'{n / 1e9:.1f} GB' if n >= 1e9 else f'{max(1, round(n / 1e6))} MB' if n else 'already fetched'
def listing(l): return ' and '.join(filter(None, (', '.join(l[:-1]), l[-1])))
def names(l): return ', '.join(l[:3]) + (f' and {len(l) - 3} more' if len(l) > 3 else '') if len(l) > 1 else l[0].capitalize() if l[0].isalpha() else l[0]

async def packages(how, wanted=(), repos=REPOS):
    """What pacman would take, [(repo, name, version, size)], the wanted ones first. Asking changes nothing."""
    code, out, err = await ask('pacman', *how, '--print-format', '=%r/%n %v %s', *(['--', *wanted] if wanted else []))
    if code: raise No(reason(f'{err}\n{out}'))
    got = [re.fullmatch(r'=([\w-]+)/([\w@.+-]+) (\S+) (\d+)', l, re.ASCII) for l in out.splitlines() if l.startswith('=')]
    if not all(m and m[1] in repos for m in got): raise No('Something in it does not come from the official repositories')
    return sorted(((m[1], m[2], m[3], int(m[4])) for m in got), key=lambda p: p[1] not in wanted)

def listed(got):
    l = [f'{r}/{n} {v}, {size(s)}' if r != 'local' else f'{n} {v}, {size(s)}' if s else f'{n} {v}' for r, n, v, s in got]; return l if len(l) <= 12 else l[:11] + [f'and {len(l) - 11} more, {size(sum(p[3] for p in got))} in all']

async def installed(l): return set((await ask('pacman', '-Qq', '--', *l))[1].split())

async def fresh():
    """A list of packages of our own, as the servers have it now. The system's own list may only become newer together with everything on it."""
    os.makedirs(DB, exist_ok=True); os.chmod(DB, 0o755)
    if not os.path.islink(f'{DB}/local'): os.symlink('/var/lib/pacman/local', f'{DB}/local')
    if os.path.exists(f'{DB}/db.lck'): os.unlink(f'{DB}/db.lck')        # stays behind when the time was over. Nobody else uses this list
    code, text = await job(f'astrid-list-{secrets.token_hex(4)}', ['timeout', '-k5', str(FETCH), 'pacman', '-Sy', '--dbpath', DB, '--logfile', '/dev/null', *PACMAN])
    if code: raise No('The package servers do not answer. Check the network' if code in (124, 137) else reason(text))

async def flatpak(*a):
    """What flatpak says. It needs a network, and these limits leave none."""
    code, text = await job(f'astrid-ask-{secrets.token_hex(4)}', ['timeout', '-k5', str(FETCH), 'flatpak', *a])
    if code: raise No('Flathub does not answer. Check the network' if code in (124, 137) else reason(text))
    return text
def facts(text, id):
    """The lines "Name: value" of it, and what people call the program: that stands in the first line, once somebody has fetched the long list."""
    d = dict(re.split(r':\s*', l, maxsplit=1) for l in text.splitlines() if ': ' in l); first = text.partition('\n')[0].partition(' - ')[0]
    return {k.removesuffix(' Size'): re.sub(r'^([\d.,]+) ?([A-Za-z]+)$', r'\1 \2', v) for k, v in d.items()} | {'name': first[:60] if first and ':' not in first else id.rpartition('.')[2]}
PLACES = {'xdg-config': '~/.config', 'xdg-data': '~/.local/share', 'xdg-cache': '~/.cache', 'xdg-download': '~/Downloads', 'xdg-documents': '~/Documents', 'xdg-music': '~/Music', 'xdg-pictures': '~/Pictures', 'xdg-videos': '~/Videos', 'xdg-desktop': '~/Desktop', 'xdg-public-share': '~/Public', 'xdg-templates': '~/Templates'}
def reach(metadata):
    """What a program from Flathub can use besides its own window and folder, as its makers wrote it down: in the words of a person, and whether that is everything the person can."""
    c = configparser.RawConfigParser(strict=False, delimiters='=', comment_prefixes='#'); c.optionxform = str
    try: c.read_string(metadata)
    except configparser.Error: raise No('What it can use is not known before it is here, so it was not installed') from None
    has = lambda k: {re.sub(r'^if:([^:]*).*', r'\1', x) for x in c.get('Context', k, fallback='').split(';') if x and x[0] != '!'}; talks = {k for s in ('Session Bus Policy', 'System Bus Policy') if c.has_section(s) for k, v in c.items(s) if v in ('talk', 'own')}
    files = {x.split(':')[0]: x.endswith(':ro') for x in has('filesystems')}; sockets, devices = has('sockets'), has('devices'); every = {'host', 'home', '~', '/', '/home'} & set(files); pipe = 'xdg-run/pipewire-0' in files
    free = any(not files[x] for x in every) or 'session-bus' in sockets or bool({'org.freedesktop.Flatpak', 'org.freedesktop.systemd1', 'org.freedesktop.impl.portal.PermissionStore', '*'} & talks) or any(not ro and 'flatpak' in x for x, ro in files.items())        # each of them is a way out of its box
    folders = sorted(PLACES.get(x.split('/')[0], x.split('/')[0]) + x[len(x.split('/')[0]):] for x in files if not x.startswith('xdg-run') and x not in every) if not every else []
    l = [('all your files' if free or not every else 'all your files, only to read them,', free or every), (f'the folder{"s" * (len(folders) > 1)} {listing(folders[:4] + [f"{len(folders) - 4} more"] * (len(folders) > 4))}' if folders else '', not free), ('the network', 'network' in has('shared')), *[(w, 'pulseaudio' in sockets or pipe) for w in ('sound', 'the microphone')], ('the camera', 'all' in devices or pipe), ('other devices', {'all', 'input', 'usb'} & devices), ('what older programs show and hear from the keyboard', 'x11' in sockets),
         ('printers', 'cups' in sockets), ('your saved passwords', {'org.freedesktop.secrets', 'org.kde.kwalletd5', 'org.kde.kwalletd6'} & talks), ('your SSH and GPG keys', {'ssh-auth', 'gpg-agent'} & sockets)]
    return [w for w, yes in l if w and yes], free
async def program(id):
    """(title, lines, what has to be the same after the yes) for a program from Flathub: all of it read before anything is fetched."""
    if os.path.exists(f'{FLATS}/app/{id}'): raise Already(f'Already installed: {id}')
    d = facts(await flatpak('remote-info', '--system', 'flathub', id), id); can, free = reach(await flatpak('remote-info', '--show-metadata', '--system', 'flathub', id)); ref = d.get('Runtime', '')
    lines = [f'{" ".join(filter(None, (id, d.get("Version"))))} from Flathub, {d.get("Download", "?")} to fetch, {d.get("Installed", "?")} on the disk']
    if word(r'[\w.-]+/\w+/[\w.-]+', ref) and not os.path.exists(f'{FLATS}/runtime/{ref}'): r = facts(await flatpak('remote-info', '--system', 'flathub', f'runtime/{ref}'), ref); lines.append(f'With it comes {ref.split("/")[0]}, {r.get("Download", "?")} to fetch, which others from there use too')
    lines.append(f'It can use {listing(can)}' if can else 'It can use nothing but its own window, and the files you open in it')
    return f'Install {d["name"]}', lines + ['So it is as free as a program from Arch'] * free, [d.get('Commit'), *can]

async def desktop():
    """(sum, size, what is new) of a newer version of this desktop. Only what root/signers allows gets here."""
    code, text = await job(f'astrid-ask-{secrets.token_hex(4)}', ['timeout', '-k5', str(FETCH), RENEW, 'look'])
    if code: raise No('The place with new versions of this desktop does not answer' if code in (124, 137) else reason(text))
    if not text: return None
    m = re.fullmatch(r'astrid-desktop (\d{12})\nsum ([0-9a-f]{64})\nsize (\d{1,10})((\n.{1,120}){1,10})', text, re.ASCII)
    if not m: raise No('The note about the new version of this desktop cannot be read')
    return m[2], int(m[3]), m[4].split('\n')[1:]

def after(got): return 'Done. Restart when it suits you, some of it is used from then on' if any(NEW.fullmatch(p[1]) for p in got) else 'Done'

async def plan(do, a, id):
    """What the action would do now. It is made again after the yes, and only the same plan is carried out."""
    def made(title, lines, steps, note='Done', all=(), head=''): return Plan(title, lines, steps, note, all, head)
    if do == 'install':
        there = await installed(a['names']); want = [n for n in a['names'] if n not in there]
        if not want: raise Already(f'Already installed: {" ".join(a["names"])}')
        await fresh(); how, got = '-S', await packages(['-S', '--needed', '--dbpath', DB], want); new = [(r, n) for r, n, _, _ in got if n in want]
        if odd := set(want) - {n for _, n in new}: raise No(f'{min(odd)} is not the name of one package')        # a group, or something that a package brings along
        title = f'Install {names([n for _, n in new])}'
        # The system's own list will do while it says the same and no update stopped halfway. If it is missing, as on a new system, or old, everything is brought up to date
        # in the same step: the servers keep only the newest files, and those may need newer parts than there are here
        half = any(not l.endswith('[ignored]') for l in (await ask('pacman', '-Qu'))[1].splitlines())
        try: same = not half and await packages(['-S', '--needed'], want) == got
        except No: same = False
        if not same:
            how, least = '-Syu', len(got); got = await packages(['-Su', '--needed', '--dbpath', DB], want)
            if (more := len(got) - least) > 0: title += f' and update everything: {more} package{"s" * (more != 1)}'
        return made(title, listed(got), [['pacman', how, '--needed', *PACMAN, '--', *(f'{r}/{n}' for r, n in new)]], after(got), got)
    if do == 'remove':
        if odd := set(a['names']) - await installed(a['names']): raise No(f'{min(odd)} is not installed')
        got = await packages(['-Rs'], a['names'], {'local'})
        if keep := [n for _, n, _, _ in got if NEVER.fullmatch(n)]: raise No(f'{keep[0]} would go too, and this computer needs it. Nothing was changed')
        return made(f'Remove {names(a["names"])}', listed(got), [['pacman', '-Rs', *PACMAN, '--', *a['names']]], all=got)
    if do == 'update':
        await fresh(); new, flats, lines = None, [], []
        try: new = await desktop()
        except No as e: lines = [f'{e}. Everything else can be updated']
        try: got = await packages(['-Su', '--dbpath', DB])
        except No:        # such as a library that this engine cannot use yet. The new desktop brings its own
            if not new: raise
            got = []
        if glob.glob(FLATS + '/app/*'):
            try: flats = sorted({l.split('/')[-3] for l in (await flatpak('remote-ls', '--system', '--updates', '--columns=ref')).splitlines() if l.count('/') > 1})
            except No: lines.append('Flathub does not answer, so what came from there stays as it is')
        old = got or not glob.glob(LISTS + '/*.db')
        if not old and not flats and not new: raise Already('Everything is up to date' if not lines else lines[0])
        if flats: lines.append(f'From Flathub: {names([f.rpartition(".")[2] for f in flats])}')
        top = [f'A new version of this desktop, {size(new[1])}:', *(f'- {l}' for l in new[2])] if new else ['Only the list of packages'] * bool(old and not got)
        what = ['a new desktop'] * bool(new) + [f'{len(got)} package{"s" * (len(got) != 1)}'] * bool(got or old and not new) + [f'{len(flats)} from Flathub'] * bool(flats)
        steps = [[RENEW, 'put', new[0]]] if new else [['pacman', '-Syu', *PACMAN]] * bool(old)        # the first brings everything from Arch too
        return made('Update everything: ' + listing(what), [*top, *listed(got), *lines], steps + [['flatpak', 'update', '--system', '--noninteractive']] * bool(flats), 'Done. This desktop starts again in a moment' if new else after(got), [*got, *flats, new])
    if do == 'secure-boot':
        _, now, _ = await ask(SEAL, 'state')
        if now == 'on': raise Already('Secure Boot is on')
        if now == 'taken': raise No(f'This computer still has the keys of its maker. Restart into its settings: {SETUP}. Clear the Secure Boot keys there, often called Setup Mode or Erase all Secure Boot settings, save, and ask again')
        if now == 'off': raise No(f'Everything is signed, but Secure Boot is switched off. Restart into the settings of the computer and turn it on there: {SETUP}')
        if now != 'ready': raise No('This computer has no Secure Boot')
        if lost := {'sbctl', 'systemd-ukify'} - await installed(['sbctl', 'systemd-ukify']): raise No(f'It needs something first: os-sys install {" ".join(sorted(lost))}')
        return made('Turn on Secure Boot', ['Only this system starts here from then on, and what Microsoft or the maker of this computer signed', 'The next start asks for the phrase of your disk, once. Without that phrase nobody opens the disk any more, so have it at hand',
                                            'The USB stick with Astrid OS starts only while Secure Boot is off'], [[SEAL, 'on']], 'Restart to finish, with the phrase of your disk at hand')
    if do == 'service':
        label, *units = SERVICES[a['name']]; on = a['verb'] in ('start', 'enable')
        if (await ask('systemctl', 'show', '-p', 'LoadState', '--value', '--', units[0]))[1] != 'loaded': raise No(f'{label[0].upper()}{label[1:]} is not installed')
        verb = [a['verb'], '--now'] if a['verb'] in ('enable', 'disable') else [a['verb']]
        return made(VERBS[a['verb']].format(label), [' '.join(units)], [['systemctl', *verb, '--', *(units[:1] if on else [u for u in units if u.endswith('.service')] if a['verb'] == 'restart' else units)]])
    if do == 'hostname':
        if os.path.exists(OPEN): raise No('The address of your page has this name in it. Close the page first; afterwards each device has to be let in again')        # each passkey belongs to that address too
        n = a['name']; on = (await ask('systemctl', 'is-active', 'tailscaled'))[0] == 0        # Tailscale takes a new name only when it starts
        return made(f'Name this computer {n}', ['Your other machines see it under this name'], [['hostnamectl', 'set-hostname', n], ['sed', '-i', f's/^127\\.0\\.1\\.1[[:space:]].*/127.0.1.1 {n}/', '/etc/hosts'], *[['systemctl', 'restart', 'tailscaled']] * on])
    if do == 'timezone': return made(f'Set the time zone to {a["zone"]}', ['Clocks change at once'], [['timedatectl', 'set-timezone', a['zone']]])
    if do == 'send': m = await letter(a['id']); return made(m['title'], m['lines'], [['/usr/bin/python3', '-I', SEND, a['id'], m['hash']]], 'Sent', head=m['head'])
    if do == 'press': what = f'“{a["name"]}”' if a['name'] else 'something without a name'; return made(f'Press in {a["window"]}: {what}', [f'Astrid wants to press this button in {a["window"]}. Without your yes nothing is pressed'], [], 'Allowed. Astrid presses it when your hands lie still', head=a['name'] or 'No name')        # nothing is done here: desk waits for this yes
    if do == 'let-again':
        try: at = os.stat(SHUT).st_mtime
        except FileNotFoundError: raise Already('Nobody is kept out') from None
        time.tzset(); return made('Let your devices in again', [f'Everybody was put out {time.strftime("%b %-d, %-I:%M %p", time.localtime(at))}', 'Your own devices can come in again as before'], [[OUT, 'again']])
    if do == 'face':
        if os.path.exists(SHUT): raise No('Nobody gets in right now. Let your devices in again first')
        if os.path.exists(OFF): raise No('The camera is off. Turn it on first')
        if not os.path.exists(FACE): raise No('This computer has no infrared camera that could know a face')
        return made('Let your face open the lock', ['The infrared camera looks at you for about 15 seconds. Of you it keeps rows of numbers. Of a face that it does not know it keeps a picture and the time, for you alone. Nothing leaves this laptop', 'Only the lock. Signing in, sudo and Super+Y stay as they are, and your password always works', 'A face opens it less safely than a password: a twin could, or somebody who holds the laptop in front of you', LOCKS.format(WAIT // 60, 'nothing changes')], [], 'Your face opens the lock now')
    if do == 'tries':
        if not os.path.exists(FACE): raise No('This computer has no infrared camera that could know a face')
        if a['empty']: return made('Empty the log of who tried to unlock', ['All faces and times in it are gone for good', LOCKS.format(WAIT // 60, 'nothing changes')], [], 'The log is empty')
        return made('Show who tried to unlock', ['The faces that the lock did not know, and when. No program can read this log by itself', 'What asked for it gets the pictures. In the Line that is its own card'], [], 'These are all')
    if do == 'camera': return made('Turn the camera on', ['Programs can find it again. The island says which one uses it'], [[CAMERA, 'on']], 'The camera is on')
    if do == 'door':
        if os.path.exists(SHUT): raise No('Nobody gets in right now. Let your devices in again first')
        if not all(os.path.exists(PLUG.format(n)) for n in ('pipewire', 'va')): raise No('The picture needs two packages: os-sys install gst-plugin-pipewire gst-plugin-va')        # before anything is public. No longer than this, or the Line cuts the command off
        name = await host(); return made('Open a page for your own devices', ['Everybody can read these two names in a public list of web addresses, also after you close the page:', *name.split('.', 1), 'Your phone needs the Tailscale app, signed in to your own account. No device gets in before you let it in here', 'While it is open, changing Tailscale needs your password'], [[OUT, 'open', name], [OUT, 'certificate', name]], '')
    if do == 'let-in':
        if os.path.exists(SHUT): raise No('Nobody gets in right now. Let your devices in again first')
        q = await asks(a['id']); n, digits = q['name'], ' '.join(q['digits']); k = {i: q[i] for i in ('id', 'name', 'passkey', 'key')} | {'counts': False, 'ask': a['ask'], 'work': a['work']}
        return made(f'Let {n} in', [f'{n}, of your own account {q["account"]}', f'It shows {digits}', LOOKS, WORKS if a['work'] else 'It may not work in them', ASKS if a['ask'] else 'It may not ask Astrid', LOCKS.format(WAIT // 60, f'{n} stays outside')], [], f'{n} may {rights(k)} now', k, digits)
    if do in ('may', 'leave-open'):
        k = next((k for k in guests() if k['id'] == a['id'] and k['counts']), None); time.tzset()
        if not k: raise No('That device is not let in')
        n, more = k['name'], do == 'may' and grown(k, a)
        if do == 'may' and not more: raise Already(f'Nothing changes for {n}')
        if os.path.exists(SHUT): raise No('Nobody gets in right now. Let your devices in again first')
        if not os.path.exists(OPEN): raise No('The page for your devices is not open')
    if do == 'may':
        new = k | {'ask': a['ask'], 'work': a['work'], 'grew': 0}; less = ['It may not ask Astrid any more'] * (k['ask'] and not a['ask']) + ['It may not work here any more'] * (k['work'] and not a['work'])
        return made(f'Let {n} ' + ' and '.join(more), [f'{n} can get in since {day(k["since"])}', LOOKS, *[WORKS] * ('work here' in more), *[ASKS] * ('ask Astrid' in more), *less, LOCKS.format(WAIT // 60, f'nothing changes for {n}')], [], f'{n} may {rights(new)} now', [k, new])
    if do == 'leave-open':
        if (a['window'] == 'all') != (a['thing'] == ALL): raise No(ACTIONS[do][0])
        if a['work'] and not k['work']: raise No(f'{n} may not work here yet. Say first: let my phone work')
        if unplugged(): raise No('Put the laptop on the cable first. On battery it goes to sleep, and nobody reaches it')
        if await lid(): raise No('Open the lid first')
        if not 60 <= a['until'] - time.time() <= LONG: raise No('Say a time within the next 12 hours')
        return made(f'Leave the laptop open for {n}', [f'It locks now. Only {n} can go on behind the lock, until you are back', 'Everything on the screen. Mail, passwords and private pages stay black' if a['window'] == 'all' else f'Only {a["thing"]}. Its dialogs are not shown on {n}', 'It may also work there. Then it can do everything you can do, except what needs Super+Y' if a['work'] else 'It may look, and none of its keys get in',
                                                            f'Until {time.strftime("%-I:%M %p", time.localtime(a["until"]))}, or sooner when you come back, close the lid, pull the cable or hold Escape'], [], 'It is left open', k)
    if do == 'app':
        title, lines, got = await program(a['id']); return made(title, lines, [['flatpak', 'install', '--system', '--noninteractive', 'flathub', a['id']]], all=got)
    if do == 'app-remove':
        if not os.path.exists(f'{FLATS}/app/{a["id"]}'): raise No(f'{a["id"]} is not installed')
        d = facts(await flatpak('info', '--system', a['id']), a['id']); return made(f'Remove {d["name"]}', [f'{a["id"]}, {d.get("Installed", "")}'.rstrip(', '), 'What it saved in your home stays'], [['flatpak', 'uninstall', '--system', '--noninteractive', a['id']]])
    old = {s['name']: s for s in (await states())['states']}
    if do == 'keep': return made(f'Keep this state as {a["name"]}', ['Programs and system settings as they are now. Your own files are not part of it', *(['It takes the place of the older state with this name'] if a['name'] in old else [])], [[STATE, 'keep', a['name']]], 'Kept')
    if a['name'] not in old: raise No(f'There is no state called {a["name"]}. See os-sys states')
    s = old[a['name']]; time.tzset()        # the time zone may have changed since the start
    back, stay = ['passwords', 'Wi-Fi networks'], ['Your own files']
    for d, what in ('flatpak', 'Flatpak programs'), ('containers', 'containers of the system'): (stay if os.path.ismount(f'/var/lib/{d}') else back).append(what)        # in a place of their own (os/install)?
    open_ = ['Your other devices can come in again after this'] if os.path.exists(SHUT) and not os.path.exists(f'{SNAPS}/{s["name"]}{OUT}') else []        # a state from before the wall was invented (root/state keeps it up in the others)
    when = time.strftime('%b %-d, %-I:%M %p', time.localtime(s['when'])); return made('Go back to ' + (when if re.fullmatch(DATED, s['name']) else f'{s["name"]}, {when}'), [s['why'][:1].upper() + s['why'][1:], f'Programs and system settings become what they were, also {listing(back)}. {listing(stay)} stay', *open_, 'It needs a restart'],
                [[STATE, 'goback', a['name']]], 'Restart to finish')

LOOKS, LOCKS = 'It may look at windows and at the whole screen', 'The screen locks after your yes. Unlock it with your password within {} minutes, or {}'
WORKS, ASKS = 'It may also work in them. Then it can do everything you can do, except what needs Super+Y', 'It may ask Astrid. She can read it your mail and files'
def rights(k): return listing(['look'] + ['work'] * k['work'] + ['ask Astrid'] * k['ask'])
def grown(k, a): return [w for r, w in (('work', 'work here'), ('ask', 'ask Astrid')) if a[r] and not k[r]]
def day(t): d = time.localtime(t); return time.strftime('%-I:%M %p' if d[:3] == time.localtime()[:3] else '%A' if time.time() - t < 6 * 86400 else '%B %-d', d)
def unplugged(): return any(text(p).strip() == 'Discharging' for p in glob.glob(POWER))
async def lid(): return (await ask('loginctl', 'show-session', '-p', 'LidClosed', '--value'))[1] != 'no'        # without a session it tells of the whole computer
def text(path):
    try:
        with open(path) as f: return f.read()
    except OSError: return ''
def put(path, text):
    """For everybody to read, and never half of it."""
    with open(path + '.new', 'w') as f: os.fchmod(f.fileno(), 0o644); f.write(text)
    os.rename(path + '.new', path)
def held():
    """When Escape was held last. What differs from before came after it, whatever anybody does to the clock."""
    try: return os.stat(HELD).st_mtime_ns
    except OSError: return 0
def asleep(): return time.clock_gettime(time.CLOCK_BOOTTIME) - time.monotonic()        # how long this computer slept since its start

async def answer(path, o, no):
    """One line to another service of ours, and what it says."""
    try:
        async with asyncio.timeout(10): r, w = await asyncio.open_unix_connection(path, limit=1 << 16); send(w, o); m = json.loads(await r.readline()); w.close(); return m
    except (OSError, ValueError, TimeoutError, RecursionError): raise No(no) from None

async def letter(id):
    """What the mail service would send. It works with what strangers wrote, so its words are looked at like theirs. What it sent and what was shown is tied together by the hash."""
    def text(v, most): return type(v) is str and len(v) <= most and all(c.isprintable() or c == '\n' for c in v)
    m = await answer(MAIL, {'do': 'letter', 'draft': id}, 'Mail does not answer')
    if type(m) is dict and text(m.get('error'), 300): raise No(m['error'])
    if type(m) is not dict or not (text(m.get('title'), 100) and text(m.get('head'), 8000) and m['head'] and type(m.get('lines')) is list and len(m['lines']) < 6 and all(text(l, 6000) for l in m['lines']) and word('[0-9a-f]{64}', m.get('hash'))): raise No('Mail does not answer')
    return m

async def host():
    """The name of this computer in its tailnet, as Tailscale says it, if a page of ours can stand there. It must not show anything else already: one page belongs to one name."""
    async def says(*a):
        try: return json.loads((await ask('timeout', '5', 'tailscale', *a))[1]) or {}
        except ValueError: raise No('Tailscale is off. Open a terminal and type os-sys service start tailscaled') from None
    s = await says('status', '--json', '--peers=false'); state, me = s.get('BackendState'), s.get('Self') or {}; name = str(me.get('DNSName')).rstrip('.')
    if state in ('NeedsLogin', 'NoState', 'NeedsMachineAuth') or me.get('Tags'): raise No('Tailscale is not set up on this laptop yet. Open a terminal and type astrid-first' if not me.get('Tags') else 'This laptop belongs to no account in Tailscale, so no device could be yours')
    if state != 'Running' or not word(f'{HOST}(\\.{HOST})+', name): raise No('Tailscale is off. Open a terminal and type tailscale up, then try again')
    if name not in (s.get('CertDomains') or []): raise Unready('Tailscale has no https yet. Turn it on at its page, then open yours here')
    there = {k: v for k, v in (await says('serve', 'status', '--json')).items() if v}; web = there.get('Web') or {}
    if there and there != {'TCP': {'443': {'HTTPS': True}}, 'Web': {h: {'Handlers': {'/': {'Proxy': PAGE}}} for h in [*web][:1]}}: raise No('Tailscale already shows something else from this laptop, so nothing was changed. See: tailscale serve status')
    if f'{name}:443' in web and os.path.exists(OPEN): raise Already('The page for your devices is open already')
    return name

async def asks(id):
    """Who asks at the door to be let in. The door hears what comes from outside, so its words are looked at like those of a stranger."""
    m = await answer(GATE, {'do': 'asks'}, 'The page for your devices is not open')
    if type(m) is not dict or not (word(DEVICE, m.get('id')) and says(1, 24)(m.get('name')) and says(1, 200)(m.get('account')) and word('[0-9]{4}', m.get('digits')) and word(r'[\w-]{1,1400}', m.get('passkey')) and word(r'[\w-]{1,800}', m.get('key'))) or m['id'] != id: raise No('No device asks to be let in any more')
    return m

def guests():
    """Who was let in. The list lies below /home: whoever was put out stays out also when the system goes back to an older state."""
    try:
        with open(GUESTS) as f: return [k for k in json.load(f) if k['counts'] or time.time() - k['since'] < WAIT]
    except (OSError, ValueError, KeyError, TypeError): return []
def lets(l):
    with open(GUESTS + '.new', 'w') as f: os.fchmod(f.fileno(), 0o644); json.dump(l, f); f.flush(); os.fsync(f.fileno())
    os.rename(GUESTS + '.new', GUESTS); d = os.open(os.path.dirname(GUESTS), os.O_RDONLY); os.fsync(d); os.close(d)

async def knows(uid, given):
    """Whether this is the password of the person. The system's own helper compares it, as it does for the lock screen. Any program may ask it that, so nobody learns something new here."""
    try: name, secret = pwd.getpwuid(uid).pw_name, base64.b64decode(given).split(b'\0')[0]
    except (KeyError, ValueError): return False
    p = await asyncio.create_subprocess_exec(KNOWS, name, 'nonull', stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
    await p.communicate(secret + b'\0'); return p.returncode == 0

async def states():
    code, out, err = await ask(STATE, 'list')
    if code: raise No(err.splitlines()[-1] if err else 'The states cannot be read')
    first, *rest = out.splitlines(); return {'states': [{'name': n, 'when': int(t), 'why': w, 'size': None} for n, t, w in (l.split(' ', 2) for l in rest)], 'running': first.split()[1]}


# ---- the yes

class Chord:
    """Super and Y on one keyboard, both pressed after the question came, nothing else down, for a second.
    ponytail: a keyboard that shows up as two devices, one for Super and one for Y, would not count"""
    def __init__(self): self.down, self.since, self.full = set(), None, False
    def event(self, kind, code, value, now):
        if kind == 0 and code == 3: self.down, self.since = {0}, None; return        # events were lost, so what is down is not known: 0 is no key, and this keyboard is out
        if kind != 1 or value == 2: return
        self.full = self.held(now) == 1        # let go just after the second was over
        (self.down.add if value else self.down.discard)(code); self.since = now if self.down in ({125, 21}, {126, 21}) else None
    def held(self, now): return 1 if self.full else 0 if self.since is None else max(0, min(1, (now - self.since) / HOLD))

def keyboards():
    """The devices with Super and Y, and whether they are really there. What programs make (uinput, uhid) lives under /devices/virtual."""
    for p in glob.glob(INPUTS + '/event*'):
        try: keys = int(''.join(w.zfill(16) for w in open(p + '/device/capabilities/key').read().split()), 16)
        except (OSError, ValueError): continue
        if keys >> 125 & 1 and keys >> 21 & 1: yield f'{DEVICES}/{os.path.basename(p)}', '/devices/virtual/' not in os.path.realpath(p)

class Keys:
    """Reads the keyboards while a question is open, and only then. Times are the kernel's, of each key: by the time of reading, a program that keeps this one busy could stretch a short press."""
    EV = struct.Struct('llHHi')
    def __enter__(self): self.open, self.next, self.other = {}, 0, False; return self
    def __exit__(self, *_):
        for fd, _ in self.open.values(): os.close(fd)
    def read(self, p):
        fd, chord = self.open[p]
        try:
            while data := os.read(fd, self.EV.size * 64):
                for s, us, kind, code, value in self.EV.iter_unpack(data): chord.event(kind, code, value, s + us / 1e6)
        except BlockingIOError: return
        except OSError: pass
        os.close(fd); del self.open[p]        # unplugged
    def held(self):
        now = time.time()
        if time.monotonic() >= self.next:        # also those plugged in since
            self.next = time.monotonic() + 1; l = list(keyboards()); self.other = not all(real for _, real in l)        # one that does not count: the person has to know
            for p, real in l:
                if p in self.open or not real: continue
                try: fd = os.open(p, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
                except OSError: continue
                self.open[p] = fd, Chord()
        for p in list(self.open): self.read(p)        # all that was pressed and let go, before it is judged
        return max((c.held(now) for _, c in self.open.values()), default=0)


# ---- the socket

def send(w, o):
    if w.is_closing(): return
    w.write(json.dumps(o).encode() + b'\n')
    if w.transport.get_write_buffer_size() > 1 << 20: w.transport.abort()        # it does not listen

class Root:
    def __init__(self): self.q, self.watchers, self.tasks, self.clients, self.noes, self.rest, self.last, self.left = None, set(), set(), 0, [0] * 11, [0] * 11, time.monotonic(), None        # both for changes, for letters, for buttons, for the way back in, for the page, for devices, for what they may and for leaving open: what Astrid asks for must not lock the others
    def tell(self, **o):
        for w in self.watchers: send(w, o)

    async def client(self, r, w):
        uid = struct.unpack('=iII', w.get_extra_info('socket').getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[1]; self.clients += 1
        try:
            if self.clients > (8 if is_door(uid) else 64) or uid and not admin(uid) and not is_door(uid): raise No('Not for you')        # few for the door, which talks to outside: it must not take the places of the others
            line = await asyncio.wait_for(r.readuntil(b'\n'), 5)
            while line:
                try: await self.request(w, uid, understood(line))
                except No as e: send(w, {'error': str(e)})
                line = await r.readuntil(b'\n')
        except No as e: send(w, {'error': str(e)})
        except asyncio.LimitOverrunError: send(w, {'error': 'Too long'})
        except (asyncio.IncompleteReadError, TimeoutError, OSError): pass
        finally:
            self.clients -= 1; self.last = time.monotonic(); self.watchers.discard(w); w.close()
            if self.q and self.q.w is w: self.q.refused = self.q.refused or 'withdrawn'        # who asked is gone. Work that has begun goes on

    async def request(self, w, uid, m):
        q = self.q
        if is_door(uid) and m.get('action') != 'let-go': raise No('Not for you')        # for a device that got lost, also while nobody is signed in
        if m['do'] == 'watch':
            self.watchers.add(w); send(w, {'pending': q.shown if q else None})
            if q and q.working: send(w, {'working': q.working})
        elif m['do'] == 'states': send(w, await states())
        elif m['do'] == 'refuse':
            if not (q and q.shown and q.id == m['id'] and q.uid == uid): raise No('That question is no longer open')
            q.refused = 'refused'; send(w, {'ok': True})
        elif m['do'] == 'unlocked':
            if self.left and self.left.uid == uid: self.shuts('Somebody is back')        # the look each second may miss it when the screen is locked again at once
            if q and (known := q.known) and q.uid == uid and await knows(uid, m['with']): known.set()
            send(w, {'ok': True})
        elif m['action'] == 'let-go' or m['action'] in ('camera', 'face') and not m['args']['on'] or m['action'] == 'door' and not m['args']['open'] or m['action'] == 'may' and not any(k['id'] == m['args']['id'] and k['counts'] and grown(k, m['args']) for k in guests()): await self.away(w, uid, m['action'], m['args'])
        else:
            if q: raise No('Something else is open: wait until it is answered and done')
            if (wait := self.rest[KIND.get(m['action'], 0)] - time.monotonic()) > 0: n = int(wait // 60) + 1; n = f'{n} minute{"s" * (n > 1)}'; raise No(f'The next question can come in {n}. The letter is kept' if m['action'] == 'send' else f'Three questions in a row had no yes. The next one can come in {n}')
            self.q = q = SimpleNamespace(id=secrets.token_hex(4), uid=uid, w=w, shown=None, working=None, refused='', known=None)        # taken before anything else can come in
            t = asyncio.create_task(self.propose(q, m['action'], m['args'])); self.tasks.add(t); t.add_done_callback(self.tasks.discard)

    async def away(self, w, uid, do, a):
        """What only takes away: at once, beside any other question, and also while the screen is locked."""
        code = 0
        try:
            if do == 'may':
                l = guests(); k = next((k for k in l if k['id'] == a['id'] and k['counts']), None)
                if not k: code, note = 1, 'That device is not let in'
                elif (new := k | {'ask': a['ask'], 'work': a['work']}) == k: note = f'Nothing changes for {k["name"]}'
                else:
                    if not a['ask'] and not a['work']: new.pop('grew', None)        # nothing is left of what it got later
                    lets([new if o == k else o for o in l]); note = f'{k["name"]} may {rights(new) if a["ask"] or a["work"] else "only look"} now'
            elif do == 'let-go':
                if self.left and self.left.id == a['id']: self.shuts('it is out')
                l = guests(); note = next((f'{k["name"]} is out for good' for k in l if k['id'] == a['id']), 'That device is not let in'); lets([k for k in l if k['id'] != a['id']])
            elif do == 'face': m = await answer(FACE, {'do': 'forget', 'uid': uid}, 'That did not work'); code = 0 if m.get('ok') else 1; note = 'Your face opens nothing any more' if not code else 'That did not work'
            elif do == 'camera': code, _ = await job(f'astrid-job-{secrets.token_hex(4)}', [CAMERA, 'off']); note = 'A camera did not go off' if code else 'The camera is off. No program finds it until you turn it on'
            else: self.shuts('the page closes'); lets([]); code, text = await job(f'astrid-job-{secrets.token_hex(4)}', [*AWAKE, OUT, 'close']); note = reason(text)        # and nobody is on the list, if a step back to an older state should open the page again
        except (OSError, No): traceback.print_exc(); code, note = 1, 'That did not work. See: journalctl -u astrid-root'
        send(w, {'done': True, 'code': code, 'note': note}); print(f'uid={uid} {do} {json.dumps(a)}: {note}', file=sys.stderr, flush=True)

    async def locks(self, q, seat):
        """Locks the screen. False: it is still open a while later. Later than now: the camera may have looked for half a minute since the yes."""
        at = time.monotonic(); await ask('loginctl', 'lock-session', seat)
        while (await ask('loginctl', 'show-session', seat, '-p', 'LockedHint', '--value'))[1] != 'yes' and not (q.known and q.known.is_set()):
            if time.monotonic() - at >= SOON: return False
            await asyncio.sleep(.1)
        return True

    async def enters(self, q, k, new, seat, each):
        """Locks the screen. What was allowed counts once it was opened with the password: root/unlocked brings what PAM took for right, and root compares it once more, itself.
        k: the device as it stands on the list until then. new: as it stands there afterwards. One that is new here is on the list too, and does not count."""
        no = f'nothing changes for {k["name"]}' if k['counts'] else f'{k["name"]} stays outside'; begun = int(time.time()) if k['counts'] else k['since']
        def there():
            if held() != q.mark: raise No(f'Escape was held, so {no}')        # since the question came. Also if nobody was in, and so nothing was shut
            if k not in guests() or not os.path.exists(OPEN) or os.path.exists(SHUT): raise No(no[0].upper() + no[1:])        # put out or changed meanwhile, or everybody was
        k['counts'] or lets([o for o in guests() if o['id'] != k['id']] + [k])
        try: await self.typed(q, seat, each, no, begun, there); lets([new if o == k else o for o in guests()])
        except BaseException: k['counts'] or lets([o for o in guests() if o != k]); raise

    async def typed(self, q, seat, each, no, begun, there):
        """Locks the screen and waits until it was opened with the password. there: raises why it is over"""
        try:
            q.known = asyncio.Event(); put(WAITS, f'Unlock with your password within {WAIT // 60} minutes, or {no}\n'); each('Unlock the laptop with your password')
            if not await self.locks(q, seat): raise No(f'The screen did not lock, so {no}')
            while not q.known.is_set():
                if time.time() - begun >= WAIT: raise No(f'Not unlocked within {WAIT // 60} minutes, so {no}')
                there()
                with contextlib.suppress(TimeoutError): await asyncio.wait_for(q.known.wait(), .5)
            there()
        finally:
            q.known = None
            with contextlib.suppress(OSError): os.remove(WAITS)

    async def learns(self, q, seat, each):
        """A face that may open the lock. Whoever could only press the keys gets no further than the password."""
        no = 'nothing changes'
        def there():
            if held() != q.mark: raise No(f'Escape was held, so {no}')
        try:
            r, w = await asyncio.open_unix_connection(FACE, limit=1 << 16); send(w, {'do': 'learn', 'uid': q.uid})
            try:
                while 'ok' not in (m := json.loads(await asyncio.wait_for(r.readline(), 60))):
                    there(); each(str(m['say'])[:100]) if 'say' in m else None
                    if 'say' not in m: raise No(str(m.get('error', 'The camera does not answer'))[:200])
            finally: w.close()
        except (OSError, ValueError, TypeError, TimeoutError): raise No('The camera does not answer') from None
        await self.typed(q, seat, each, no, time.time(), there); m = await answer(FACE, {'do': 'keep', 'uid': q.uid}, 'The camera does not answer')
        if 'ok' not in m: raise No(str(m.get('error'))[:200])

    async def tries(self, q, seat, each, empty):
        """Who tried to unlock. Only the one who asked gets the pictures, and nobody empties this without the password: whoever finds the laptop open could wipe out their own face."""
        no = 'nothing changes'
        def there():
            if held() != q.mark: raise No(f'Escape was held, so {no}')
        if empty: await self.typed(q, seat, each, no, time.time(), there)
        try:
            r, w = await asyncio.open_unix_connection(FACE, limit=1 << 20); send(w, {'do': 'empty' if empty else 'tries', 'uid': q.uid})
            try:
                while 'ok' not in (m := json.loads(await asyncio.wait_for(r.readline(), 10))): t = m['try']; send(q.w, {'id': q.id, 'try': {'at': int(t['at']), 'pic': str(t['pic'])}})
            finally: w.close()
        except (OSError, ValueError, TypeError, KeyError, TimeoutError): raise No('The log does not answer') from None

    # ---- the laptop is left open for one device. The engine, the door and the lock screen read left.json, each for itself, and it is over for them as soon as it is gone, wrong or was not touched for 15 seconds
    async def leaves(self, q, k, a, seat):
        no = 'so nothing was left open'
        if not await self.locks(q, seat): raise No(f'The screen did not lock, {no}')
        since = int(time.time()); l = SimpleNamespace(id=k['id'], uid=q.uid, seat=seat, mark=q.mark, since=since, until=min(a['until'], since + LONG), began=time.monotonic(), touched=time.monotonic(), slept=asleep())
        if why := await self.over(l): raise No(f'{why}, {no}')
        l.text = json.dumps({'id': k['id'], 'name': k['name'], 'window': a['window'], 'thing': a['thing'], 'work': a['work'], 'since': since, 'until': l.until}); put(LEFT, l.text)
        self.left = l; t = asyncio.create_task(self.stands(l)); self.tasks.add(t); t.add_done_callback(self.tasks.discard)

    async def over(self, l):
        """Why it has to end now, or None."""
        if held() != l.mark: return 'Escape was held'
        if not l.since <= time.time() < l.until or time.monotonic() - l.began >= l.until - l.since: return 'The time is over'        # also when somebody set the clock back
        if asleep() - l.slept > 1: return 'The laptop slept'
        if unplugged(): return 'The cable was pulled'
        if not any(k['id'] == l.id and k['counts'] for k in guests()) or not os.path.exists(OPEN) or os.path.exists(SHUT): return 'That device is not let in any more'
        d = dict(x.partition('=')[::2] for x in (await ask('loginctl', 'show-session', l.seat, '-p', 'User', '-p', 'State', '-p', 'LockedHint'))[1].splitlines())
        if (d.get('User'), d.get('State'), d.get('LockedHint')) != (str(l.uid), 'active', 'yes'): return 'Somebody is back'
        if await lid(): return 'The lid was closed'

    async def stands(self, l):
        """Looks at everything each second, and only then touches the file. One that is gone is over, and so is one that this did not touch for too long: for the others it was over by then, and must not come back."""
        why = None
        try:
            while not (why := await self.over(l)):
                if text(LEFT) != l.text: why = 'Its file is gone'; break
                if time.monotonic() - l.touched > OLD: why = 'This stood still'; break
                os.utime(LEFT); l.touched = time.monotonic(); await asyncio.sleep(1)
        except (OSError, No) as e: why = str(e)
        finally:
            if self.left is l: self.shuts(why or 'This could not look any more')
    def shuts(self, why):
        """What was left open is over."""
        with contextlib.suppress(OSError): os.remove(LEFT)
        if self.left: self.left = None; self.last = time.monotonic(); print(f'left open: over. {why}', file=sys.stderr, flush=True)

    async def propose(self, q, do, a):
        steps, result, note, code = [], 'failed', 'The helper made a mistake. See: journalctl -u astrid-root', 1; p = None
        try:
            await seated(q.uid); p = await plan(do, a, q.id); steps = p.steps
            if q.refused: result = 'withdrawn'; return
            q.mark = held()
            q.shown = {'id': q.id, 'title': p.title, 'lines': p.lines, 'command': p.head or ' && '.join(map(shlex.join, steps)), 'until': int(time.time()) + ASK}
            send(q.w, q.shown); q.shown |= {'held': 0.0, 'other': False}; self.tell(pending=q.shown); result = await self.answer(q)
            try:
                if result == 'allowed': seat = await seated(q.uid)
            except No: result = 'refused'
            i = KIND.get(do, 0)
            if do != 'let-in': self.noes[i] = 0 if result == 'allowed' else self.noes[i] + (i != 1 or result == 'refused')        # who went for a coffee or closed Mail did not say no to a letter
            elif result == 'refused':        # the door counts for each device, and does not hear it for a while after the third
                with contextlib.suppress(No): await answer(GATE, {'do': 'no', 'id': a['id']}, '')
            if self.noes[i] == 3: self.noes[i], self.rest[i] = 0, time.monotonic() + PAUSE
            q.shown = None; self.tell(pending=None); send(q.w, {'id': q.id, 'state': result})
            if result != 'allowed': return
            q.working = {'id': q.id, 'title': p.title, 'out': ''}; self.tell(working=q.working)
            def each(line): q.working['out'] = line; send(q.w, {'id': q.id, 'out': line}); self.tell(working=q.working)
            if await plan(do, a, q.id) != p: raise No('What it would do changed in the meantime, so nothing was done. Ask again')
            if do == 'let-in': k = p.all | {'since': int(time.time())}; await self.enters(q, k, k | {'counts': True}, seat, each)        # what stood in the question comes in, if it still asks, and nobody else
            if do == 'may': k, new = p.all; await self.enters(q, k, new | {'grew': int(time.time())}, seat, each)
            if do == 'leave-open': await self.leaves(q, p.all, a, seat)
            if do == 'face': await self.learns(q, seat, each)
            if do == 'tries': await self.tries(q, seat, each, a['empty'])
            for n, step in enumerate(steps):
                code, text = await job(f'astrid-job-{q.id}-{n}', [*AWAKE, *step], each, ['--description=Sends a letter'] if do == 'send' else ['-p', 'ProtectHome=no'] if step[0] == RENEW else ())        # a new desktop looks after its links in the home
                if code: raise No('Mail says how it went' if do == 'send' else reason(text))
            code, note, result = 0, p.note or reason(text), 'done'
        except No as e:
            note, code = str(e), code or e.code if q.working else e.code; result = note
            if not q.working: send(q.w, {'done': True, 'code': 0, 'note': note} if not e.code else {'error': note} | e.more)
        except Exception:
            traceback.print_exc()
            if not q.working: send(q.w, {'error': note})
        finally:
            if q.shown: self.tell(pending=None)
            if q.working: send(q.w, {'id': q.id, 'done': True, 'code': code, 'note': note}); self.tell(working=None, result={'title': p.title, 'code': code, 'note': note})
            self.q = None; self.last = time.monotonic(); print(f'send {a["id"]}: {"done" if result == "done" else "failed"}' if do == 'send' else f'uid={q.uid} id={q.id} {do} {json.dumps(a if do in ("let-in", "may", "leave-open", "face", "tries") else steps)}: {result}', file=sys.stderr, flush=True)        # others can read this, and to whom somebody writes is not their business

    async def answer(self, q):
        end = time.monotonic() + ASK
        with Keys() as keys:
            while not q.refused:
                held = keys.held()
                if held == 1: return 'allowed'
                if time.monotonic() >= end: return 'expired'
                if held or q.shown['held'] or keys.other != q.shown['other']: q.shown |= {'held': round(held, 2), 'other': keys.other}; self.tell(pending=q.shown)
                await asyncio.sleep(.1)
        return q.refused

    async def idle(self):
        while self.clients or self.q or self.left or time.monotonic() - self.last < IDLE: await asyncio.sleep(min(60, IDLE))


async def main():
    if os.environ.get('LISTEN_FDS') != '1' or os.environ.get('LISTEN_PID') != str(os.getpid()): sys.exit('astrid-root.socket starts this')
    # who waited for the password when the power went has nobody to wait for, and the lock would go on promising it. While the page is closed nobody is on the list: a step back to an older state closes it, but the list lies below /home
    for f in WAITS, LEFT:        # they go with the folder of the unit. Should one be there all the same, nobody looked after it meanwhile
        with contextlib.suppress(OSError): os.remove(f)
    with contextlib.suppress(OSError): (l := [k for k in guests() if k['counts'] and os.path.exists(OPEN)]) == guests() or lets(l)
    root = Root(); await asyncio.start_unix_server(root.client, sock=socket.socket(fileno=3), limit=1 << 16, cleanup_socket=False)        # the socket is systemd's and stays
    await root.idle()

if __name__ == '__main__': asyncio.run(main())
