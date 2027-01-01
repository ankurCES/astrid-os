"""Fetches what is new in the person's private repository, by the exact names of the files and nothing else, and hands it to the cut. What is fetched lies in memory only (PrivateTmp=disconnected) and is gone at the end.
astrid-world-fetch.timer starts it, and astrid-world-fetch.path when somebody opens the world. The key is made here, can only read, and only this service sees it."""
import os, re, subprocess, sys, tempfile, time, urllib.error, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cut

API, HOST = 'https://api.github.com/repos/', os.path.dirname(os.path.abspath(__file__)) + '/github'        # who GitHub is, shipped along: the first line to it may already be somebody else's
KEY, SSH = 'key/id', 'ssh -F /dev/null -i {} -o IdentitiesOnly=yes -o IdentityAgent=none -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile={} -o GlobalKnownHostsFile=/dev/null -o ConnectTimeout=20'
MINE, OURS = {'main': 'phone', 'zero': 'zero', 'uconsole': 'uconsole'}, ('phone', 'laptop')        # branches as the devices name them (sync.sh); names that no other branch gets
FRESH, FIRST, AGAIN, MOST, AT_ONCE = 600, 900, 20, 64 << 20, 64        # seconds until it looks again; how long it waits, since the person connected it, for GitHub to take the key, and how often it tries; bytes in a file; files in one go
OPEN, AWAY = 'Anybody can read your repository, so nothing is taken from it. Make it private, then connect it again', 'GitHub cannot be reached. This laptop tries again by itself'
class Stop(Exception): pass

def private(repo):
    """Asks as a stranger. Only "not found" lets us go on."""
    try: urllib.request.urlopen(urllib.request.Request(API + repo, headers={'User-Agent': 'astrid-os'}), timeout=20).close()
    except urllib.error.HTTPError as e:
        if e.code == 404: return
        raise Stop('') from None        # it does not say. Another time
    except OSError: raise Stop('') from None
    raise Stop(OPEN)
def key(repo):
    """One key for one repository. The private half never leaves the folder key/, which nobody else sees."""
    p = f'{cut.HOME}/{KEY}'
    if cut.read('public', {}).get('repo') == repo and os.path.exists(p): return
    os.makedirs(os.path.dirname(p), 0o700, exist_ok=True); [os.unlink(p + e) for e in ('', '.pub') if os.path.exists(p + e)]; subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-C', 'astrid-world', '-f', p], check=True, stdin=subprocess.DEVNULL, capture_output=True)
    with open(p + '.pub') as f, cut.changing('taken', {}) as t: t['repository'] = {}; t.pop('mark', None); cut.write('public', {'repo': repo, 'key': f.read().strip()})

class Copy:
    """An empty copy, which learns the names of all files and gets the contents of those that are asked for."""
    def __init__(s, at, repo):
        s.at = at; s.env = {'PATH': os.environ.get('PATH', '/usr/bin'), 'LC_ALL': 'C.UTF-8', 'HOME': at, 'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': '/dev/null', 'GIT_TERMINAL_PROMPT': '0', 'GIT_NO_LAZY_FETCH': '1', 'GIT_ALLOW_PROTOCOL': 'ssh', 'GIT_SSH_VARIANT': 'ssh', 'GIT_SSH_COMMAND': SSH.format(f'{cut.HOME}/{KEY}', HOST)}
        s.git('init', '-q', '--bare', '.'); [s.git('config', k, v) for k, v in (('remote.o.url', f'ssh://git@github.com/{repo}.git'), ('remote.o.promisor', 'true'), ('remote.o.partialclonefilter', 'blob:none'), ('core.repositoryformatversion', '1'), ('extensions.partialclone', 'o'))]
    def git(s, *a, give=None): return subprocess.run(['git', *a], cwd=s.at, env=s.env, input=give, stdin=None if give else subprocess.DEVNULL, capture_output=True, check=True, timeout=1200).stdout
    def heads(s): return s.git('ls-remote', '--heads', 'o').decode('utf-8', 'replace')
    def branches(s): s.git('fetch', '-q', '--depth=1', '--filter=blob:none', 'o', '+refs/heads/*:refs/remotes/origin/*'); s.base = set(os.listdir(f'{s.at}/objects/pack')); return s.git('for-each-ref', '--format=%(refname:lstrip=3)', 'refs/remotes/origin').decode('utf-8', 'replace').split()
    def names(s, branch):
        """{path: number}, of plain files only, and only of those that the cut wants."""
        l = (re.fullmatch(r'100\d{3} blob ([0-9a-f]{40,64})\t(.*)', q, re.DOTALL) for q in s.git('ls-tree', '-r', '-z', f'refs/remotes/origin/{branch}', 'Drives', 'Memory', 'Sound', 'Photos', 'maps/streets').decode('utf-8', 'surrogateescape').split('\0')); return {m[2]: m[1] for m in l if m and cut.WANTED.fullmatch(m[2])}
    def contents(s, l):
        """(path, bytes) of each of (path, number). They come in one go, and are let go of before the next one."""
        s.git('-c', 'fetch.negotiationAlgorithm=noop', 'fetch', '-q', '--filter=blob:none', '--stdin', 'o', give=''.join(f'{n}\n' for n in dict.fromkeys(n for _, n in l)).encode())
        for p, n in l: yield p, s.git('cat-file', 'blob', n) if int(s.git('cat-file', '-s', n)) <= MOST else b''
        for f in set(os.listdir(f'{s.at}/objects/pack')) - s.base: os.unlink(f'{s.at}/objects/pack/{f}')

def told(repo, says):
    """How it stands with this repository. Whoever looks sees it at once: the picture of the world through the store, the sheet through the file beside its socket."""
    was = cut.read('fetched', {}); cut.write('fetched', {'t': time.time(), 'repo': repo, 'says': says})
    if says != was.get('says'): cut.touch('new'); cut.ring()
def fetch(repo):
    """Everything that is new in it. Whether there was something."""
    new = False
    with tempfile.TemporaryDirectory(prefix='copy-') as at:
        c = Copy(at, repo); names = {}; heads = c.heads(); mark = lambda: [heads, cut.read('taken', {}).get('squares', []), [i for i, q in cut.read('yours', {}).items() if q['yes']]]
        if cut.read('fetched', {}).get('says', '-'): told(repo, '')        # it lets us in. The first time takes minutes, and the person has to know now
        if cut.read('taken', {}).get('mark') == mark(): return False        # nobody wrote anything: then not even the names of the files are fetched, which are many after a year
        for b in c.branches():
            if not re.fullmatch(r'[\w-]{1,30}', b, re.ASCII): continue
            d = MINE.get(b) or b + '-branch' * (b in OURS)
            if b in MINE or cut.yours(f'repository.{b}', d, b, 86400): names[b] = d, c.names(b)        # whoever is new is a question, not a device
        for maps in False, True:        # the streets come last, and only of where something was heard
            for b, (d, there) in names.items():
                have = cut.read('taken', {}); near = set(have.get('squares', [])); have = have.get('repository', {}).get(b, {}); todo = [(p, n) for p, n in sorted(there.items(), reverse=True) if have.get(cut.plain(p)) != n and p.startswith('maps/') == maps and (not maps or p[13:-4] in near)]
                for i in range(0, len(todo), AT_ONCE):
                    seen = set()
                    for p, raw in c.contents(todo[i:i + AT_ONCE]): l = cut.keep(d, p, raw); new = new or bool(l) or maps; seen |= {cut.square(m['at']) for m in l if m['at']}
                    with cut.changing('taken', {}) as t: t.setdefault('repository', {}).setdefault(b, {}).update((cut.plain(p), n) for p, n in todo[i:i + AT_ONCE]); t['squares'] = sorted(seen.union(t.get('squares', [])))
        with cut.changing('taken', {}) as t: t['mark'] = mark()
    return new

def main():
    begin, first = time.time(), True
    while repo := cut.read('repo', ''):
        key(repo); was = cut.read('fetched', {}); says = ''
        if first and was.get('repo') == repo and 0 <= time.time() - was['t'] < (60 if was['says'] else FRESH): return
        first = False
        try: private(repo); fetch(repo) and (cut.touch('new'), cut.ring())
        except Stop as e: says = e.args[0] or AWAY
        except subprocess.CalledProcessError as e:
            says = f'GitHub does not let this laptop read {repo} yet. Look at its name, then connect it again' if re.search(rb'Permission denied|Repository not found', e.stderr or b'') else AWAY        # such as in a network without a way for ssh. git itself speaks of access rights each time. Nothing of its words here: they can hold names
        if says == AWAY and cut.read('taken', {}).get('mark'): return print(AWAY)        # a laptop on the road. What it has goes on counting
        if cut.read('repo', '') != repo: continue        # the person wrote another name meanwhile
        told(repo, says)
        if not says or says == OPEN or time.time() - begin > FIRST or time.time() - os.path.getmtime(f'{cut.HOME}/repo') > FIRST: return
        for _ in range(AGAIN):        # GitHub is just being told of the key
            if cut.read('fetched', {}).get('repo') == repo: time.sleep(1)        # somebody who connects it again does not wait
if __name__ == '__main__': cut.begin(); main()
