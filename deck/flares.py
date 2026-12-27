#!/usr/bin/python3
"""Flares: projects of tasks that Astrid can do, one folder each, with a repository of its own on GitHub if you want one.

flare list                          every Flare, and how far it is
flare show NAME                     its goal and its tasks, numbered
flare new TITLE [GOAL]              starts one (the Deck makes the folder, and the repository if that is switched on)
flare add NAME TASK                 one more task
flare done NAME NUMBER [WHAT CAME OUT]
flare open NAME NUMBER              not done after all

A Flare is /astrid/flares/NAME: README.md has title and goal, TASKS.md the tasks as "- [ ] text", and everything else in there is the work. Commits and pushes are made by the Deck, as the person who holds the device; .git can be read here, but not written."""
import json, os, re, shutil, subprocess, sys, time
from pathlib import Path

HOME = Path(os.environ.get('FLARES', '/astrid/flares')); OUT = Path(os.environ.get('FLARES_OUT', '/astrid/own/Flares')); PLACE = 'https://github.com/login/device'
SECRET = re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(gh[pousr]_\w{30,}|github_pat_\w{30,}|sk-[\w-]{24,}|AKIA[0-9A-Z]{16}|xox[baprs]-[\w-]{10,}|AIza[\w-]{35}|glpat-[\w-]{20,})')  # what must never reach a repository
BORN = '# Recordings stay on the device\n*.pcap\n*.pcapng\n*.key\n*.pem\n.env*\n'
slug = lambda t: re.sub(r'[^a-z0-9]+', '-', t.lower()).strip('-')[:40].strip('-') or 'flare'
line = lambda t: ' '.join(re.sub(r'[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069]', ' ', str(t)).split())
class Trouble(Exception): pass


def read(p):
    try: return '' if p.is_symlink() else p.read_text(errors='replace')[:200000]
    except OSError: return ''
def tasks(text):
    """The tasks of TASKS.md. What is indented below one is its note."""
    out = []
    for l in text.splitlines():
        if m := re.match(r'[-*] \[([ xX])\] +(.+)', l): out.append(dict(text=line(m[2]), done=m[1] != ' ', note=''))
        elif out and l.startswith('  ') and l.strip(): out[-1]['note'] = line(out[-1]['note'] + ' ' + l)
    return out
def write(d, l): p = d / 'TASKS.md'; n = d / '.TASKS.new'; n.write_text('# Tasks\n\n' + ''.join(f'- [{"x" if t["done"] else " "}] {line(t["text"])}\n' + (f'  {line(t["note"])}\n' if t['note'] else '') for t in l)); os.replace(n, p)
def one(name):
    d = HOME / Path(name).name
    if not d.is_dir(): raise Trouble(f'There is no Flare called {line(name)[:40]}')
    t = read(d / 'README.md'); title = re.search(r'(?m)^# +(.+)', t); goal = re.sub(r'(?m)^#.*\n?', '', t).strip().split('\n\n')[0]; url = re.search(r'url = https://github\.com/([\w.-]+/[\w.-]+?)(\.git)?\s', read(d / '.git/config')); l = tasks(read(d / 'TASKS.md'))
    return dict(id=d.name, title=line(title[1]) if title else d.name, goal=line(goal)[:600], tasks=l, done=sum(q['done'] for q in l), repo=url[1] if url else '', flare=(d / 'TASKS.md').exists(), at=max((p.stat().st_mtime for p in (d / 'TASKS.md', d / 'README.md', d) if p.exists()), default=0))
def every(): return sorted((one(d.name) for d in HOME.iterdir() if d.is_dir() and not d.name.startswith('.')), key=lambda f: -f['at']) if HOME.is_dir() else []
def change(name, f):
    d = HOME / one(name)['id']; l = tasks(read(d / 'TASKS.md')); f(l); write(d, l)


# --- only as the person who holds the device: folders, git and GitHub
def run(*cmd, at=None, wait=60, ok=False):
    try: r = subprocess.run(cmd, cwd=at, capture_output=True, text=True, errors='replace', timeout=wait, stdin=subprocess.DEVNULL, env=dict(os.environ, GIT_TERMINAL_PROMPT='0', GH_PROMPT_DISABLED='1', NO_COLOR='1'), umask=0o007)
    except subprocess.TimeoutExpired: raise Trouble('It took too long') from None
    except OSError as e: raise Trouble(f'{cmd[0]} is missing') from e
    if r.returncode and not ok: raise Trouble(line(r.stderr or r.stdout)[-240:] or f'{cmd[0]} failed')
    return r.stdout
git = lambda d, *a, **k: run('git', '-c', 'core.hooksPath=/dev/null', '-c', 'core.fsmonitor=false', '-C', str(d), *a, **k)  # the folder is shared with the assistant: nothing in it may start a program here
def me():
    """Who is signed in at GitHub: (name, address for commits), or None."""
    try: u = json.loads(run('gh', 'api', 'user', wait=20)); return u['login'], f'{u["id"]}+{u["login"]}@users.noreply.github.com'
    except (Trouble, ValueError, KeyError): return None
def ready(d, who=None):
    if not (d / '.git').exists(): git(d, 'init', '-q', '-b', 'main', '--shared=0640')
    git(d, 'config', 'user.name', who[0] if who else 'Astrid uConsole'); git(d, 'config', 'user.email', who[1] if who else 'uconsole@localhost')
def new(title, goal='', todo=(), who=None, repo=False, public=False):
    """A folder, its first commit, and a repository when asked for. Gives (name, what went wrong with the repository)."""
    title = line(title)[:80]
    if not title: raise Trouble('It needs a name')
    d = HOME / slug(title); n = 1
    while d.exists(): n += 1; d = HOME / f'{slug(title)}-{n}'
    d.mkdir(parents=True); os.chmod(d, 0o2770); (d / 'README.md').write_text(f'# {title}\n\n{line(goal)}\n'); (d / '.gitignore').write_text(BORN); write(d, [dict(text=t, done=False, note='') for t in todo]); [os.chmod(p, 0o660) for p in d.iterdir()]; ready(d, who); save(d.name, 'Start'); bad = ''
    if repo:
        try: online(d.name, public)
        except Trouble as e: bad = str(e)
    tell(d.name); return d.name, bad
def online(name, public=False):
    """Its own repository on GitHub, private unless told otherwise."""
    d = HOME / name; who = me()
    if not who: raise Trouble('Sign in to GitHub first, under System')
    clean(d); ready(d, who); want = d.name
    for n in range(2, 9):
        if '"name"' not in run('gh', 'repo', 'view', f'{who[0]}/{want}', '--json', 'name', ok=True): break
        want = f'{d.name}-{n}'
    run('gh', 'repo', 'create', want, '--public' if public else '--private', '--source', str(d), '--remote', 'origin', '--push', wait=90); tell(name); return f'{who[0]}/{want}'
def clean(d):
    """Refuses to send keys and passwords. It looks at what git would send, not at the whole folder."""
    for f in git(d, 'ls-files', '-z').split('\0'):
        p = d / f
        if f and p.is_file() and not p.is_symlink() and p.stat().st_size < 5e6 and SECRET.search(p.read_text(errors='replace')): raise Trouble(f'{f[:60]} holds a key or password. Take it out before this goes to GitHub')
def save(name, what='', push=True):
    """Everything that changed, as one commit; and off to GitHub when it has a place there."""
    d = HOME / name; git(d, 'add', '-A'); left = git(d, 'diff', '--cached', '--name-only', '--ignore-submodules=all').split('\n')[:-1]
    if left:
        try: clean(d)
        except Trouble: git(d, 'reset', '-q', ok=True); raise
        git(d, 'commit', '-q', '--no-gpg-sign', '-m', what or f'Update {", ".join(left[:3])}' + (f' and {len(left) - 3} more' if len(left) > 3 else ''))
    if push and one(name)['repo']:
        if git(d, 'ls-remote', '--heads', 'origin', wait=40).strip(): git(d, 'pull', '-q', '--rebase', '--autostash', 'origin', git(d, 'branch', '--show-current').strip(), wait=90, ok=not left)
        git(d, 'push', '-q', '-u', 'origin', 'HEAD', wait=120)
    tell(name); return len(left)
def fetch(repo):
    """An existing repository, as a folder beside the Flares."""
    if not re.fullmatch(r'[\w.-]+/[\w.-]+', repo): raise Trouble('It looks like owner/name')
    d = HOME / repo.split('/')[1]
    if d.exists(): raise Trouble('It is here already')
    run('gh', 'repo', 'clone', repo, str(d), '--', '-q', '-c', 'core.sharedRepository=0640', wait=600); os.chmod(d, 0o2770); ready(d, me()); return d.name
def tell(name):
    """How it stands, for the Deck on every device (it goes along with the backup)."""
    f = one(name); OUT.is_dir() and f['flare'] and (OUT / f'{name}.json').write_text(json.dumps(dict(title=f['title'], goal=f['goal'], changed=f['at'], repo=f['repo'], tasks=f['tasks']), ensure_ascii=False))
def drop(name):
    """Off this device. What is on GitHub stays there."""
    d = HOME / one(name)['id']; shutil.rmtree(d); (OUT / f'{name}.json').unlink(missing_ok=True)


def main(a):
    w = a[0] if a else ''
    if w == 'list': return '\n'.join(f'{f["id"]}: {f["title"]}, {f["done"]} of {len(f["tasks"])} done' + (f', {f["repo"]}' if f['repo'] else '') for f in every() if f['flare']) or 'No Flares yet'
    if w == 'show' and len(a) == 2: f = one(a[1]); return '\n'.join([f'{f["title"]} ({HOME / f["id"]})', f['goal'], *(f'{i}. [{"x" if t["done"] else " "}] {t["text"]}' + (f'\n   {t["note"]}' if t['note'] else '') for i, t in enumerate(f['tasks'], 1))])
    if w == 'new' and len(a) > 1: import socket; s = socket.socket(socket.AF_UNIX); s.settimeout(60); s.connect(os.environ.get('DECK_ASK', '/run/astrid-deck/ask')); s.sendall(('flare ' + json.dumps(dict(title=a[1][:80], goal=' '.join(a[2:])[:250])) + '\n').encode()); return s.recv(4000).decode().strip()
    if w == 'add' and len(a) > 2: change(a[1], lambda l: l.append(dict(text=' '.join(a[2:]), done=False, note=''))); return 'Added'
    if w in ('done', 'open') and len(a) > 2 and a[2].isdigit():
        def f(l):
            if not 0 < int(a[2]) <= len(l): raise Trouble('It has no task with this number')
            t = l[int(a[2]) - 1]; t['done'] = w == 'done'; t['note'] = ' '.join(a[3:]) or t['note']
        change(a[1], f); return 'Noted'
    raise Trouble(__doc__)


def demo():
    global HOME, OUT
    import tempfile
    top = Path(tempfile.mkdtemp()); HOME, OUT = top / 'flares', top / 'out'; OUT.mkdir(); n, bad = new('Rack 4: map & label', 'Know what is in the rack', ['Find every host', 'Label the switch']); assert n == 'rack-4-map-label' and not bad and new('Rack 4 map label')[0].endswith('-2')
    main(['done', n, '1', '14', 'hosts,', 'two', 'new']); main(['add', n, 'Draw', 'it']); f = one(n); assert [t['done'] for t in f['tasks']] == [True, False, False] and f['tasks'][0]['note'] == '14 hosts, two new' and f['goal'] == 'Know what is in the rack' and f['title'] == 'Rack 4: map & label', f
    assert save(n) == 1 and save(n) == 0; assert json.loads((OUT / f'{n}.json').read_text())['tasks'][0]['done']; mode = (HOME / n / '.git').stat().st_mode & 0o777; assert mode & 0o022 == 0, oct(mode)
    (HOME / n / 'a.txt').write_text('token = ghp_' + 'a' * 36)
    try: save(n); assert 0
    except Trouble as e: assert 'a.txt' in str(e)
    assert 'a.txt' not in git(HOME / n, 'ls-files'); (HOME / n / 'a.txt').unlink(); (HOME / n / 'x.pcapng').write_text('x'); assert save(n) == 0; (HOME / n / 'TASKS.md').unlink(); (HOME / n / 'TASKS.md').symlink_to('/etc/passwd'); assert one(n)['tasks'] == []; drop(n); assert len(every()) == 1; print('flares ok')


if __name__ == '__main__':
    os.umask(0o007)
    if sys.argv[1:] == ['demo']: demo()
    else:
        try: print(main(sys.argv[1:]))
        except (Trouble, OSError) as e: sys.exit(str(e))
