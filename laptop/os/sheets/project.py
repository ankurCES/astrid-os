"""Projects: a folder with its history, its tests and its tasks (FOLDER#), what changed there (FOLDER#changes), what was (FOLDER#commits), its files, branches and finds.

Looking at a project never starts anything that it names. git runs shut in, without a network, and finds the settings of the project replaced by a copy that names no program (look, settings).
What changes something runs as in a terminal, hooks and all. A project that would start programs of its own by that is asked about once (careful).
Nothing goes to GitHub before every commit that is not there yet was read for keys, also what a later commit took out again (keys). What was read is sent, by its number, and nothing that came after it."""
import collections, contextlib, functools, glob, hashlib, json, os, re, secrets, shlex, shutil, signal, stat, subprocess, tempfile, threading, time, urllib.parse
import clerk
from clerk import No, again, at_work, flat, gold, move, renaming, recall, remember, slurp, spawn, when
from actions import some, trash, untrash
from sources import shut

H = os.path.realpath(os.path.expanduser('~')); FLARES, BIN = H + '/Flares', '/usr/lib/astrid'
RUNS = f'{os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"}/astrid/run'; ROOMS = (os.environ.get('XDG_STATE_HOME') or H + '/.local/state') + '/quickshell/by-shell/astrid/chats.json'; HOSTS = (os.environ.get('GH_CONFIG_DIR') or (os.environ.get('XDG_CONFIG_HOME') or H + '/.config') + '/gh') + '/hosts.yml'
RULES, OURS, SENTENCE = ('AGENTS.md', 'CLAUDE.md'), H + '/Astrid/AGENTS.md', 'ASTRID_SENTENCE'        # the last one lies in .git: what Astrid proposes as the sentence for a commit
IGNORE = ['.env*', '!.env.example', '*.pem', '*.key', 'id_rsa', 'id_ecdsa', 'id_ed25519', 'node_modules/', '__pycache__/', '.venv/']
SECRET = re.compile(rb'''(?x)-----BEGIN\ [A-Z ]*PRIVATE\ KEY(\ BLOCK)?----- | PuTTY-User-[K]ey-File- | AGE-SECRET-KEY-1[0-9A-Z]{20,} | hooks\.slack\.com/(services|workflows|triggers)/[\w/]{20,}
    | \b(gh[pousr]_\w{30,} | github_pat_\w{30,} | sk-[\w-]{24,} | [sr]k_live_\w{20,} | whsec_\w{24,} | npm_\w{36} | A[KS]IA[0-9A-Z]{16} | xox[abeprs][-.][\w.-]{10,} | xapp-[\w-]{20,} | AIza[\w-]{35} | GOCSPX-[\w-]{20,} | ya29\.[\w-]{20,}
    | gl(pat|dt|rt|cbt|ptt|ft|soat|agent)-[\w-]{20,} | SG\.[\w-]{16,}\.[\w-]{16,} | hf_\w{30,} | do[opr]_v1_[0-9a-f]{64} | pypi-[\w-]{50,} | dckr_[po]at_[\w-]{20,} | shp(at|ca|pa|ss)_[0-9a-f]{32} | lin_api_\w{30,} | ntn_\w{40,} | dapi[0-9a-f]{32} | glsa_\w{32,}
    | hvs\.[\w-]{24,} | ATATT3[\w=-]{50,} | sbp_[0-9a-f]{40} | gsk_\w{40,} | xai-\w{40,} | r8_\w{30,} | fm2_[\w+/=]{50,} | \w{14}\.atlasv1\.[\w-]{50,} | \d{8,10}:AA[\w-]{33})''')        # what must never reach a repository
LIKELY = re.compile(rb'''(?ix) ([\w.-]{0,40}(?:password|passwd|passphrase|secret|token|(?:api|access|private|account|secret)_?key)["']?\s*[:=]\s*)["'](?![<$%{])[^"'\s]{6,}["']
    | (^[+\ -]*(?:export\ )?(?:(?-i:[A-Z0-9_]*(?:PASSWORD|SECRET|TOKEN|(?:API|ACCESS|PRIVATE|ACCOUNT)_?KEY)[A-Z_]*|[\w/.:-]*_authToken)\s*=\s*(?=[^<$%{"'\s]\S{7})|[\w.-]*(?:password|secret|token|(?:api|access|private|account)_?key)\s*[:=]\s*(?=(?=\S*\d)[\w/+=-]{16,}\s*$)))
    | (\b\w+://[^\s:/@"']+:)(?![<$%{*])[^\s:/@"']{3,}@ | (\bBearer\ )(?=\S*\d)[\w.~+/-]{20,} | ((?-i:\beyJ)[\w-]{8,}\.)eyJ[\w-]{8,}\.[\w-]{8,}''')        # what is asked about. It takes long, so only lines with one of these are looked at:
HINT = re.compile(rb'(?i)pass|secret|token|key|://|bearer|eyj')
HIDDEN = re.compile(r'(?i)(\.env(?!(\.\w+)?\.(example|sample|template|dist|defaults?|test)$|rc$).*|id_(rsa|dsa|ecdsa|ed25519)(_\w+)?|\.(netrc|pgpass|pypirc|htpasswd)|.+\.(p12|pfx|jks|keystore|kdbx|tfstate))')        # the same for names: never, and
MAYBE = re.compile(r'(?i).+\.(pem|key)|credentials(\.json)?|service-account.*\.json|secrets?\.(ya?ml|json|toml)|kubeconfig')        # asked about, as many a certificate is called like this too
BASE = '\1'        # in what look() is asked: the last commit
lock = collections.defaultdict(threading.RLock)        # one change at a time in each repository

def TAKES(at): return 3 * bool(re.search(r'#([a-z]+(:.*)?)?$', at) and at[:1] == '/' and not os.path.lexists(at))
def split(at): P, _, what = at.rpartition('#'); return P, *(what.split(':', 1) + [''])[:2]
def named(P): return flat(os.path.basename(P)) or P
def nice(n): return flat(n)[:300]
def peek(f): return clerk.peek(f) if os.path.isfile(f) else ''        # a pipe of that name would hold us up for ever


# ---- days and hours

def clock(t): t = time.localtime(t); return f'{t.tm_hour % 12 or 12}:{t.tm_min:02} {"AM" if t.tm_hour < 12 else "PM"}'
def day(t):
    n, d = time.localtime(), time.localtime(t); days = (time.mktime((*n[:3], 12, 0, 0, 0, 0, -1)) - time.mktime((*d[:3], 12, 0, 0, 0, 0, -1))) // 86400
    if not days: return 'today'
    return time.strftime('%A', d) if 0 < days < 7 else time.strftime('%B ', d) + str(d.tm_mday) + f', {d.tm_year}' * (d.tm_year != n.tm_year)
def on(t): return 'at ' + clock(t) if day(t) == 'today' else 'on ' + day(t)


# ---- looking: git shut in

KEPT = re.compile(r'(core\.(repositoryformatversion|filemode|bare|ignorecase|symlinks|precomposeunicode|autocrlf|eol)|extensions\.(objectformat|refstorage|compatobjectformat|relativeworktrees)|remote\..+\.(url|fetch)|branch\..+\.(remote|merge))$')
QUIET = re.compile(r'''(core\.(logallrefupdates|abbrev|quotepath|whitespace|safecrlf|compression|sharedrepository|commentchar|untrackedcache|preloadindex|splitindex|sparsecheckout|sparsecheckoutcone|commitgraph|multipackindex|checkstat|trustctime)
    |extensions\.partialclone|remote\..+\.(promisor|partialclonefilter)|user\.(name|email|useconfigonly)|init\.defaultbranch|pull\.\w+|push\.(default|autosetupremote|followtags)|fetch\.\w+|rebase\.(autostash|autosquash|updaterefs)|merge\.(ff|conflictstyle)|diff\.(algorithm|renames|colormoved)|color\..+|gc\..+|index\..+|status\..+|log\..+|commit\.(gpgsign|verbose)|lfs\.repositoryformatversion
    |branch\..+\.(rebase|description|pushremote|vscode-merge-base|gh-merge-base)|remote\..+\.(pushurl|tagopt|prune|gh-resolved)|submodule\.(recurse|active|.+\.(url|active|branch)))$''', re.X)
def noted(g):
    """What stood here before git began something that moves the whole folder: it is still noted where that was cut off in the middle. An empty note was cut off itself, and then nothing had begun."""
    try: x = json.loads(peek(g + '/ASTRID_BEFORE'))
    except ValueError: return {}
    return x if type(x) is dict and all(re.fullmatch(p, str(x.get(k))) for k, p in (('branch', r'(\w[^\s~^:?*\\\[]*)?'), ('head', '[0-9a-f]{40,64}'), ('to', '[0-9a-f]{40,64}'), ('work', '([0-9a-f]{40,64})?'))) else {}
def gits(R):
    """Where its history lies, and what several working folders share of it. A .git may be a file that says where."""
    g = R + '/.git'
    if not os.path.isdir(g): m = re.match(r'gitdir: (.+)', peek(g)); g = os.path.join(R, m[1]) if m else g
    g = os.path.realpath(g); c = os.path.realpath(os.path.join(g, peek(g + '/commondir') or '.'))
    if not os.path.isdir(c + '/objects') or not os.path.isfile(g + '/HEAD'): raise No('Its history cannot be read')
    if not peek(g + '/HEAD').strip('\0') and (x := noted(g)): put_new(g + '/HEAD', f'ref: refs/heads/{x["branch"]}\n' if x['branch'] else x['head'] + '\n')        # git moves HEAD without securing it: a cut of the power leaves an empty one, and then no git sees a repository here
    return g, c
def call(cmd, at='/', give=None, wait=60, env=None, fds=()):
    """(how it ended, what it printed, what it said). Never a keyboard, never a question."""
    e = os.environ | {'LC_ALL': 'C.UTF-8', 'GIT_TERMINAL_PROMPT': '0', 'GIT_ASKPASS': '', 'GIT_EDITOR': 'true', 'GIT_SSH_COMMAND': 'ssh -oBatchMode=yes -oConnectTimeout=15', 'GH_PROMPT_DISABLED': '1', 'GH_NO_UPDATE_NOTIFIER': '1', 'NO_COLOR': '1'} | (env or {})
    try: r = subprocess.run(cmd, cwd=at, input=give, stdin=None if give is not None else subprocess.DEVNULL, capture_output=True, timeout=wait, env=e, pass_fds=fds, start_new_session=True)
    except subprocess.TimeoutExpired: raise No(f'No answer in {some(wait, "second")}') from None
    except FileNotFoundError: raise No(f'{os.path.basename(cmd[0])} is not on this computer') from None
    return r.returncode, r.stdout, r.stderr.decode(errors='replace')
def config(c):
    f = c + '/config'; s = os.stat(f); return read_config(f, s.st_ino, s.st_mtime_ns, s.st_size)
@functools.lru_cache(200)
def read_config(f, *_):
    code, out, bad = call(shut(['git', 'config', '--file', f, '--no-includes', '-z', '--list'], [f]), wait=5)
    if code: raise No('Its settings cannot be read')
    return tuple((k, v if n else None) for k, n, v in (x.partition('\n') for x in os.fsdecode(out).split('\0')[:-1]))
def settings(c):
    """The settings of a project, less everything that could name a program."""
    def word(v): return '"' + v.replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n').replace('\t', '\\t') + '"'
    out = []
    for k, v in config(c):
        if KEPT.match(k): a, _, r = k.partition('.'); sub, _, n = r.rpartition('.'); out.append(f'[{a}{" " + word(sub) if sub else ""}]\n{n}{" = " + word(v) if v is not None else ""}\n')
    return os.fsencode(''.join(out))
ALONE = 'git -c safe.directory=* -c core.quotePath=false --no-optional-locks --no-replace-objects --literal-pathspecs '
def ignores():
    """The list of names that the person's own git leaves out everywhere."""
    for f in H + '/.gitconfig', H + '/.config/git/config':
        with contextlib.suppress(OSError, No):
            s = os.stat(f); v = os.path.expanduser(dict(read_config(f, s.st_ino, s.st_mtime_ns, s.st_size)).get('core.excludesfile') or '')
            if os.path.isfile(v): return v
    return H + '/.config/git/ignore'
@contextlib.contextmanager
def jail(R, cmds, at=None):
    """(the command that runs these shut in, what it needs open, the mark after each)."""
    g, c = gits(R); fd = os.memfd_create('settings'); mark = secrets.token_hex(8)
    try:
        os.write(fd, settings(c)); os.lseek(fd, 0, 0)
        sh = f'cd "$1" && B=$({ALONE} rev-parse -q --verify HEAD || {ALONE} hash-object -t tree /dev/null)\n' + ''.join(f'{ALONE}{' '.join('"$B"' if w == BASE else shlex.quote(w) for w in x)}; printf "\\n{mark} %s\\n" $?\n' for x in cmds)
        cmd = shut(['sh', '-c', sh, 'sh', at or R], [R, *(() if (c + '/').startswith(R + '/') else (c,))]); i = cmd.index('--remount-ro')
        cmd[i:i] = ['--setenv', 'GIT_GRAFT_FILE', '/dev/null', '--ro-bind-data', str(fd), c + '/config', '--ro-bind-try', ignores(), '/tmp/.config/git/ignore']; yield cmd, [fd], b'\n%s ' % mark.encode()
    finally: os.close(fd)
def look(R, *cmds, at=None, give=None, wait=15):
    """What git says to each of these, [(how it ended, bytes)]. Before the first commit BASE is nothing at all."""
    with jail(R, cmds, at) as (cmd, fds, mark): code, out, bad = call(cmd, give=give, wait=wait, fds=fds)
    out = re.findall(rb'(?s)(.*?)%s(\d+)\n' % mark, out)
    if len(out) != len(cmds): raise No(nice((bad.strip().splitlines() or ['Its history cannot be read'])[-1]))
    return [(int(n), t) for t, n in out]
def says(R, *cmd, **k):
    """The same for one command that has to work."""
    code, out = look(R, cmd, **k)[0]
    if code: raise No('Its history cannot be read')
    return out
def top(P):
    """The folder with the history of this one: itself, or one around it. Not the home folder, as everything lies in that."""
    d = P
    while not os.path.lexists(d + '/.git'):
        d = os.path.dirname(d)
        if d in ('/', H): return ''
    return d
def lines(b): return re.findall(rb'[^\n]*\n|[^\n]+\Z', b)

def state(P):
    """All that a project sheet says about the history, in one go."""
    R = top(P); s = {'P': P, 'R': R, 'branch': '', 'oid': '', 'up': '', 'ahead': 0, 'behind': 0, 'files': [], 'changed': [], 'both': [], 'branches': [], 'last': 0, 'commits': 0, 'remote': '', 'url': '', 'first': '', 'apart': []}
    if not R:
        out = call(shut(['rg', '--files', '--null', '--no-require-git', '--no-messages', '--', P], [P]), wait=15)[1]; s['files'] = sorted(os.fsdecode(x)[len(P) + 1:] for x in out.split(b'\0')[:-1]); return s
    a = look(R, ['status', '--porcelain=v2', '--branch', '-z', '--untracked-files=all', '--no-renames', '--ignore-submodules=dirty'], ['diff', '--numstat', '-z', '--no-renames', '--ignore-submodules=dirty', BASE, '--'], ['ls-files', '-z'], ['for-each-ref', '--format=%(refname)', 'refs/heads', 'refs/remotes'], ['log', '-1', '--format=%ct', '--'], ['rev-list', '--count', 'HEAD', '--'], ['rev-list', '--count', 'HEAD', '--not', '--remotes', '--'])
    if a[0][0]: raise No('Its history cannot be read')
    new, added = [], set()
    for x in os.fsdecode(a[0][1]).split('\0'):
        if x.startswith('# branch.'): k, _, v = x[9:].partition(' '); s.update({'head': {'branch': '' if v == '(detached)' else v}, 'oid': {'oid': '' if v == '(initial)' else v}, 'upstream': {'up': v}, 'ab': {'behind': int(v.rpartition('-')[2] or 0)} if k == 'ab' else {}}.get(k, {}))
        elif x[:2] == '? ': d, b = os.path.split(x[2:]); (s['apart'] if x[-1] == '/' or b[:1] == '.' and b[-4:] == '.new' and b[1:-4] and os.path.lexists(f'{R}/{d}/{b[1:-4]}') else new).append(x[2:])        # a project inside this one has a history of its own, and what a save that was cut off left behind is nobody's
        elif x[:2] == 'u ': s['both'].append(x.split(' ', 10)[10])
        elif x[:3] == '1 A': added.add(x.split(' ', 8)[8])
    for x in os.fsdecode(a[1][1]).split('\0')[:-1]:
        p, m, n = x.split('\t', 2); here = os.path.lexists(f'{R}/{n}'); s['changed'].append({'path': n, 'add': int(p) if p != '-' else -1, 'del': int(m) if m != '-' else 0, 'new': n in added, 'gone': not here})
    for n in new:
        s['changed'].append({'path': n, 'add': None, 'del': 0, 'new': True, 'gone': False})
    for i, x in enumerate(s['changed']):
        f = f'{R}/{x["path"]}'; b = b'\0'; x['at'] = 0
        with contextlib.suppress(OSError):
            m = os.lstat(f); x['at'] = m.st_mtime
            if stat.S_ISREG(m.st_mode) and m.st_size <= 1 << 20 and i < 500:
                with open(f, 'rb') as o: b = o.read()
        if x['add'] is None: x['add'] = -1 if b'\0' in b else len(lines(b))
        x['key'] = not x['gone'] and bool(HIDDEN.fullmatch(os.path.basename(x['path'])) or held(b))
    gone = {x['path'] for x in s['changed'] if x['gone']}; s['files'] = sorted({*os.fsdecode(a[2][1]).split('\0'), *new} - gone - {''})
    refs = a[3][1].decode(errors='replace').split(); s['branches'] = [r[11:] for r in refs if r.startswith('refs/heads/')]; s['last'], s['commits'], s['ahead'] = (int(o or 0) if not c else 0 for c, o in a[4:7])
    k = dict(config(gits(R)[1])); names = [n[7:-4] for n in k if re.fullmatch(r'remote\.\w[\w./-]*\.url', n)]; r = k.get(f'branch.{s["branch"]}.remote'); s['remote'] = r if r in names else next(iter(names), ''); s['url'] = k.get(f'remote.{s["remote"]}.url') or ''; s['first'] = k.get(f'remote.{names[0]}.url') or '' if names else ''
    if not s['remote']: s['ahead'] = 0
    return s
def half(R):
    """Something that somebody began in a terminal and did not end."""
    g = gits(R)[0]; return any(os.path.exists(f'{g}/{n}') for n in ('rebase-merge', 'rebase-apply', 'MERGE_HEAD', 'CHERRY_PICK_HEAD', 'REVERT_HEAD'))


# ---- differences, part by part

def parts(R, *cmd):
    """[(path, what, [(line, old lines, new lines, line before)])] of one difference. what: 'part', or for a whole file 'gone', 'new', 'other'. Lines are counted from 0."""
    a = ['--no-renames', '--no-ext-diff', '--no-textconv', '--no-color', '--ignore-submodules=dirty']; (c, names), (d, text) = look(R, [cmd[0], *a, '--numstat', '-z', *cmd[1:]], [cmd[0], *a, '-U0', *cmd[1:]]); out = []
    files = re.split(rb'(?m)^diff --git ', text)[1:]; names = [os.fsdecode(x.split(b'\t', 2)[2]) for x in names.split(b'\0')[:-1] if x.count(b'\t') >= 2]
    if c or d or len(files) != len(names): raise No('What changed cannot be read')
    for n, t in zip(names, files):
        head, *l = re.split(rb'(?m)^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@.*\n', t); hunks = []
        for i in range(0, len(l), 5):
            old, new, now = [], [], None
            for x in lines(l[i + 4]):
                if x[:1] == b'-': old.append(x[1:]); now = old
                elif x[:1] == b'+': new.append(x[1:]); now = new
                elif x[:1] == b'\\' and now: now[-1] = now[-1][:-1]        # no line end at the end of the file
            hunks.append((int(l[i + 2]) - (l[i + 3] != b'0'), old, new, int(l[i]) - (l[i + 1] != b'0')))
        what = 'gone' if b'\ndeleted file' in head else 'new' if b'\nnew file' in head else 'part' if hunks and not re.search(rb'(?m)^(old mode|index \S+ (?!100))', head) else 'other'; out.append((n, what, hunks))
    return out
def number(n, h, seen):
    """What a part is called: the same as long as nobody touches it, wherever it stands."""
    k = hashlib.sha256(repr((n, h[1], h[2])).encode()).hexdigest()[:16]; seen[k] = seen.get(k, 0) + 1; return f'{k}{seen[k]}'
def shown(R, l, most=60):
    """The rows for differences: where, and below it what."""
    seen = {}; words = {'gone': 'gone', 'new': 'new', 'other': 'changed'}
    for n, what, hunks in l:
        f = f'{R}/{n}'; to = {'to': f} if os.path.isfile(f) else {}
        if what != 'part' or not hunks: yield {'id': '=' + n, 'text': f'{nice(n)}, {words.get(what, "changed")}', **to}
        for h in hunks:
            if what == 'part': yield {'id': number(n, h, seen), 'text': f'{nice(n)}, line {h[0] + 1}', **({'to': f'{f}:{h[0] + 1}'} if to else {})}
            t = [(s, x.decode(errors='replace').rstrip('\r\n').expandtabs(4)) for s, g in (('-', h[1]), ('+', h[2])) for x in g]; step = min((len(x) - len(x.lstrip()) for _, x in t if x.strip()), default=0); k = f'{n} {h[0]} '
            yield from ({'id': f'{k}{i}', 'kind': 'diff', 'text': f'{s}   {x[step:][:400]}'} for i, (s, x) in enumerate(t[:most]))
            if len(t) > most: yield {'id': k + 'more', 'kind': 'diff', 'text': f'    … {len(t) - most:,} more lines'}
def put(f, b):
    """A file with other lines in it, whole or not at all, and otherwise as it was."""
    n = '/.'.join(os.path.split(f)) + '.new'
    try:
        with open(os.open(n, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600), 'wb') as o:
            o.write(b); o.flush(); shutil.copystat(f, n); os.utime(n)
            with contextlib.suppress(OSError): os.fchown(o.fileno(), -1, os.stat(f).st_gid)
            os.fsync(o.fileno())
        os.replace(n, f)
    except OSError: os.path.lexists(n) and os.unlink(n); raise
def swap(R, n, at, old, new, after=None):
    """These lines in place of those, where they stand now: near where they stood. Where nothing goes away the line before says the place."""
    f = inside(R, n)
    if os.path.islink(f): raise No(f'{nice(n)} is a link now, so nothing was done')
    with open(f, 'rb') as o: l = lines(o.read())
    if sum(x.endswith(b'\r\n') for x in l) * 2 > len(l) and not any(x.endswith(b'\r\n') for x in (*old, *new)): old, new = ([re.sub(rb'\n\Z', b'\r\n', x) for x in y] for y in (old, new))        # git keeps such a file without the line ends of Windows
    k = len(old); at = min((i for i in range(len(l) - k + 1) if (l[i:i + k] == old if k else after is None or l[max(0, i - 1):i] == after)), key=lambda i: abs(i - at), default=None)
    if at is None: raise No(f'{nice(n)} has changed since, so nothing was done')
    if new and at and not l[at - 1].endswith(b'\n'): l[at - 1] += b'\n'
    l[at:at + k] = new; put(f, b''.join(l))
def inside(R, n):
    """A path in the project that no link leads out of."""
    f = f'{R}/{n}'; d = os.path.realpath(os.path.dirname(f))
    if not n or n[0] == '/' or {'..', '.git'} & {*n.split('/')} or not (d + '/').startswith(os.path.realpath(R) + '/'): raise No('That lies outside the project')
    return f
def away(R, n):
    """A file goes into the trash. Gives the way back."""
    f = inside(R, n); link = os.readlink(f) if os.path.islink(f) else ''; gone = [] if link or not os.path.lexists(f) else trash(f); link and os.unlink(f)        # the trash does not give a link back
    return {'do': 'whole', 'R': R, 'n': n, 'gone': gone, 'link': link, 'made': False}
def whole(R, n):
    """A file as the last commit has it, and the way back."""
    f = inside(R, n); (c, tree), (d, b) = look(R, ['ls-tree', '-z', BASE, '--', n], ['cat-file', 'blob', f'HEAD:{n}']); mode = tree[:6]
    if mode == b'160000': raise No(f'{nice(n)} is a project of its own. What it was at stands in its commits')
    if tree and d: raise No(f'{nice(n)} cannot be read from the history, so nothing was done')
    u = away(R, n)
    if tree:
        os.makedirs(os.path.dirname(f), exist_ok=True); u['made'] = True
        if mode == b'120000': os.symlink(b, os.fsencode(f))
        else:
            with open(f, 'xb') as o: o.write(b); os.fchmod(o.fileno(), 0o755 if mode == b'100755' else 0o644)
    return u


# ---- keys and passwords

def held(b): return SECRET.search(b.replace(b'\0', b''))        # some programs of Windows put a nought between all letters
def flow(R, cmd, give):
    """What git says, line by line as it comes: a whole history does not fit into the memory. A line of more than a megabyte comes in pieces, each with the end of the one before: (piece, whether it goes on with a line)."""
    fd = os.memfd_create('revisions'); os.write(fd, give); os.lseek(fd, 0, 0); end = last = b''
    with open(fd, 'rb') as f, jail(R, [cmd]) as (cmd, fds, mark), subprocess.Popen(cmd, stdin=f, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, pass_fds=fds, start_new_session=True) as p:
        try:
            while l := p.stdout.readline(1 << 20): yield last + l, bool(last); last = b'' if l[-1:] == b'\n' else l[-200:]; end = l
        finally: p.kill()
    if end != mark[1:] + b'0\n': raise No('Not every commit could be read. Nothing was sent')
def keys(R, revs):
    """Reads what every one of these commits brings: (the first thing that must not leave, or None, [sentences about what only looks like a key]). A thing is (file, time of the commit)."""
    a = ['log', '--ignore-missing', '--stdin', '-c', '--no-renames', '--no-ext-diff', '--no-textconv', '--no-color']; give = '\n'.join(revs).encode() + b'\n'; at, name, part, gone, likely = 0, '', False, False, {}
    code, names = look(R, [*a, '--diff-filter=d', '--name-only', '-z', '--format=%x01%ct'], give=give, wait=600)[0]
    if code: raise No('Not every commit could be read. Nothing was sent')
    for x in names.split(b'\0'):
        x = os.fsdecode(x.lstrip(b'\n')); n = os.path.basename(x)
        if x[:1] == '\1': at = int(x[1:].split('\n')[0])
        elif HIDDEN.fullmatch(n): return (x, at), []
        elif MAYBE.fullmatch(n): likely[f'{nice(x)} is called like a key'] = 1
    for l, more in flow(R, [*a, '--text', '-U0', '--format=%x01%ct%n%w(0,1,1)%an %ae %cn %ce%n%B'], give):        # the words of a commit are set in by one, so none of them can look like a line of git
        if more: pass        # it is what the line began as
        elif m := re.fullmatch(rb'\x01(\d+)\n', l): at, name, part, gone = int(m[1]), '', False, False
        elif l[:7] == b'diff --': part = gone = False
        elif l[:2] == b'@@': part, gone = True, False
        elif not part and l[:4] == b'+++ ': name = os.fsdecode(l[4:]).rstrip('\t\n'); name = (re.sub(r'\\(["\\])', r'\1', name[1:-1]) if name[:1] == '"' else name).removeprefix('b/')
        else: gone = part and l[:1] == b'-'
        if gone: continue        # it was there before
        if held(l): return (name, at), []
        if name and HINT.search(l) and (m := LIKELY.search(l)): likely[f'This looks like a password: {nice(name)}: {nice(m[m.lastindex].decode(errors="replace"))} "…"'] = 1
    l = [*likely]; return None, l[:5] + [f'and {len(l) - 5:,} more like these'] * (len(l) > 5)
def told(R, x):
    """The sentence for a key: whether it still stands in the file or only in the history."""
    n, t = x
    if n: code, b = look(R, ['cat-file', 'blob', f'HEAD:{n}'])[0]
    if n and not code and (HIDDEN.fullmatch(os.path.basename(n)) or held(b)): return f'{nice(n)} holds a key or password. Take it out before this goes to GitHub'
    return f'A commit of {day(t)} holds a key. Get a new one where it came from. Astrid can take it out of the history'
@functools.lru_cache(50)        # the same for the same last commit
def waiting(R, oid, ahead):
    try: x = keys(R, ['HEAD', '--not', '--remotes'])[0]; return x and told(R, x)
    except No: return ''        # a push says it then. The sheet opens all the same


# ---- git at work, as in a terminal

def plain(bad):
    for what, words in ((r'resolve host|[Ee]rror connecting|Failed to connect|Could ?n.t connect|unreachable|[Tt]imed out|Connection (refused|reset)', 'It cannot be reached now'), (r'could not read Username|Authentication failed|403|publickey|not logged|gh auth login', 'It does not let you in. The word "Sign in to GitHub" helps'), (r'not uptodate|Could not reset', 'Something changed here since, so nothing was done'), (r'empty ident|identity unknown|tell me who you are', 'It needs a name first. Your first commit asks for it'), (r'[Nn]ot found|does not appear to be a git', 'It is not there, or not for you')):
        if re.search(what, bad): return words
    l = [re.sub(r'^(error|fatal|remote|warning): *', '', x).strip() for x in bad.splitlines() if x.strip() and not x.startswith('hint:')]; return nice(l[-1]) if l else 'It did not work'
def git(R, *a, wait=60, **k):
    code, out, bad = call(['git', '-C', R, '-c', 'core.quotePath=false', *a], R, wait=wait, **k)
    if code: raise No(plain(bad))
    return out.decode(errors='surrogateescape').strip()
def settled(d): call(['sync', '-f', d], wait=900)        # git secures its history, but not the files that it lays into the folder: without them a pull would look like changes that take it back
def finished(R): g = gits(R)[0]; settled(R); os.unlink(g + '/ASTRID_BEFORE'); settled(g)        # in this order, so that no cut of the power leaves a half thing that looks whole, or a whole one that looks half
def starts(R):
    """What of this project would run when git works here, {name: what it says}: hooks, and settings that can name a program. Settings that nobody here knows count as such."""
    g, c = gits(R); k = [(k, v or '') for k, v in config(c) if not KEPT.match(k) and not QUIET.match(k)]; own = [os.path.join(R, os.path.expanduser(v)) for k, v in k if k == 'core.hookspath']
    l = {f'hooks/{os.path.basename(h)}': peek(h) for h in sorted(glob.glob(glob.escape(c) + '/hooks/*')) if not h.endswith('.sample') and os.access(h, os.X_OK)} | {nice(k): v for k, v in k}
    for d in own: l[f'{nice(d.removeprefix(R + "/"))}'] = ''.join(f'{h}\n{peek(h)}' for h in sorted(glob.glob(glob.escape(d.rstrip('/').removesuffix('/_')) + '/*')))        # husky names a folder _ below the one with the hooks
    for x in os.fsdecode(says(R, 'ls-files', '-s', '-z')).split('\0'):
        if x.startswith('160000 ') and os.path.lexists(f'{R}/{(n := x.split(chr(9), 1)[1])}/.git'): l |= {f'{nice(n)}: {k}': v for k, v in starts(inside(R, n)).items() if k != 'core.worktree'}
    return l
def trust(P, **k): remember('trusts', P, {**recall('trusts', P, {}), **k})
def careful(P, do):
    """Does it, after a question if programs of the project would run with it. Once for each of them as they are now: a pull can bring others."""
    l = starts(top(P)); h = hashlib.sha256(json.dumps(l).encode()).hexdigest(); old = recall('trusts', P, {}).get('git')
    def yes(): trust(P, git=h); return do()
    return {'ask': {'words': f'{named(P)} starts {"other " * bool(old)}programs of its own {"than before " * bool(old)}when git works here. Go on?', 'lines': [*[*l][:10], 'They can do all that you can'], 'hard': True, 'then': yes}} if l and h != old else do()
def where(url):
    """(OWNER/NAME at GitHub or '', what the place is called)"""
    m = re.fullmatch(r'(?:https://(?:[^@/]*@)?github\.com/|(?:ssh://)?git@github\.com[:/])([\w.-]+/[\w.-]+?)(?:\.git)?/?', url); h = re.search(r'^(?:\w+://)?(?:[^@/]*@)?([\w.-]+)[:/]', url)
    return (m[1], 'GitHub') if m else ('', h[1] if h and url[:1] not in '/.' else 'another folder')
def login(): m = re.search(r'(?ms)^github\.com:\n(?: .*\n)*?    user: ([\w-]+)$', peek(HOSTS)); return m[1] if m else ''
def stranger(P, s):
    """Who else wrote this, as far as its first address or its commits say it: a name, or '?' where nothing says it. '' if it is the person's own, or they said yes once."""
    t, o = recall('trusts', P, {}).get('run'), where(s['first'])[0].split('/')[0]
    if t or t is None and (o and o.lower() == login().lower() or not s['first'] and s['oid'] and says(s['R'], 'log', '-n1', '--format=%H', '-F', f'--author=<{me(s["R"], "email") or "?"}>', 'HEAD', '--')): return ''
    return o or '?'        # it came on a stick, in an archive, or was made in Files
seen = {}        # OWNER/NAME: (private or public, when that was asked)
def visible(o, at, now=False):
    """Asked for in the background, or now, and only of who signed in."""
    v, t = seen.get(o, ('', 0))
    def ask():
        with contextlib.suppress(No): code, out, _ = call(['gh', 'api', f'repos/{o}', '--jq', '.visibility'], wait=15); new = out.decode().strip(); new = new if not code and new in ('public', 'private', 'internal') else ''; seen[o] = new, time.time(); new == v or again(at)
    if o and login() and (now and not v or time.time() - t > 600): seen[o] = v, time.time(); ask() if now else threading.Thread(target=ask, daemon=True).start()
    return seen.get(o, (v,))[0]


# ---- the project sheet

def flares():
    """The folder of each Flare that has one."""
    try: d = json.loads(peek(ROOMS)); return {n: os.path.realpath(x['folder']) for n, x in d.items() if type(x) is dict and type(x.get('folder')) is str and x['folder'][:1] == '/'}
    except (ValueError, AttributeError): return {}
def of(path):
    """The project that a file belongs to: the folder of a Flare or of a history, whichever is nearer."""
    d = os.path.dirname(path); return max([top(d), *(f for f in flares().values() if (d + '/').startswith(f + '/'))], key=len)
def road(P, *l): d = os.path.dirname(P); return [[named(P), P + '#'], *l] if l else [[named(d), d], [named(P), P + '#']]
def has(P, n): return os.path.isfile(f'{P}/{n}')
def rules(P):
    """What the project brings as instructions for Astrid: (files, their mark). The same files and the same mark as bin/rules has."""
    l = []
    try: R = subprocess.run(['git', '-c', 'core.fsmonitor=false', 'rev-parse', '--show-toplevel'], cwd=P, capture_output=True, text=True).stdout.rstrip('\n')
    except OSError: R = ''
    for d in dict.fromkeys((os.path.realpath(R or P), P)):
        f = next((f'{d}/{n}' for n in RULES if has(d, n)), None)
        if f and os.path.realpath(f) != os.path.realpath(OURS): l.append(f)
    h = hashlib.sha256()
    for f in l:
        with contextlib.suppress(OSError), open(f, 'rb') as o: h.update(o.read())
    return l, h.hexdigest()
def guess(P):
    if has(P, 'Cargo.toml'): return 'cargo test'
    if has(P, 'package.json'):
        with contextlib.suppress(ValueError, AttributeError, TypeError):
            t = json.loads(peek(P + '/package.json')).get('scripts', {}).get('test', '')
            if t and 'no test specified' not in t: return next((c for f, c in (('pnpm-lock.yaml', 'pnpm test'), ('yarn.lock', 'yarn test'), ('bun.lock', 'bun run test'), ('bun.lockb', 'bun run test')) if has(P, f)), 'npm test')
    if has(P, 'go.mod'): return 'go test ./...'
    if any(has(P, f) for f in ('pyproject.toml', 'setup.py', 'pytest.ini', 'tox.ini')) or glob.glob(glob.escape(P) + '/test_*.py') or glob.glob(glob.escape(P) + '/tests/test_*.py'):
        return 'uv run pytest -q' if has(P, 'uv.lock') else '.venv/bin/pytest -q' if has(P, '.venv/bin/pytest') else 'pytest -q' if shutil.which('pytest') else 'python3 -m unittest'
    if has(P, 'Makefile') and (m := re.search(r'(?m)^(test|check):', peek(P + '/Makefile'))): return 'make ' + m[1]
    return 'python3 test.py' if has(P, 'test.py') else ''
def command(P): return recall('tests', P) or guess(P)
def mark(P): return f'{RUNS}/{hashlib.sha256(os.fsencode(P)).hexdigest()[:32]}'
def tested(P):
    """What `run` wrote down last. 'on': they run now. 'rests': its window is still there and can run them again."""
    try: r = json.loads(peek(mark(P) + '.json')); r = {'failed': None, 'of': None, **r, 'end': r['at'] + r['seconds'], 'places': [(p, int(n), w) for p, n, w in r['places'] if type(p) is type(w) is str]}
    except (ValueError, LookupError, TypeError): return {}
    r['rests'] = BIN + '/run' in peek(f'/proc/{int(r["pid"])}/cmdline').split('\0'); r['on'] = r['code'] is None and r['rests']; return r
def outcome(r):
    n, t = r['of'], on(r['end'])
    if r['code'] is None or r['code'] < 0 or r['code'] == 130: return 'The tests were stopped'
    if r['code'] in (126, 127): return 'The tests could not start. "Other test command" changes what runs'
    if n == 0: return 'No test was found ' + t
    if not r['code']: return (some(n, 'test') if n else 'The tests') + f' passed {t}'
    return f'{r["failed"]:,} of {some(n, "test")} failed {t}' if n and r['failed'] else f'The tests failed {t}'
def few(l, n=3): return ', '.join(l[:n]) + f' and {len(l) - n} more' * (len(l) > n)
def cut(R): return noted(gits(R)[0])
hers = {}        # when Astrid worked here last, as far as anybody looked: [from, to]
def worked(P):
    x = hers.setdefault(P, [0, 0]); now = time.time()
    if at_work(P) or at_work(H + '/Astrid'): x[:] = [x[0] if not x[1] and x[0] else now - 2, 0]
    elif x[0] and not x[1]: x[1] = now
    return x[0], x[1] or now
def sentence(P, s, r):
    R, n = s['R'], len(s['changed']); names = [os.path.basename(nice(x['path'])) for x in s['changed']]; bad = next((nice(x['path']) for x in s['changed'] if x['key']), '')
    if r.get('on'): return 'The tests are running'
    if R and cut(R): return 'Git was cut off in the middle here. Ctrl+Enter puts everything back as it was'
    if s['both']: return f'Both changed {few(s["both"])}. Ask Astrid, or open a terminal'
    if R and half(R): return 'Something was begun here in a terminal and is not finished'
    if bad: return f'{bad} holds a key or password. Take it out before this goes to GitHub'
    if 0 < s['ahead'] <= 200 and (w := waiting(R, s['oid'], s['ahead'])): return w
    if r: l = [os.path.basename(nice(x['path'])) for x in s['changed'] if x['at'] > r['at']]; return outcome(r) + (f'. Changed since: {few(l)}' if l else '')
    if not {*s['files']} - {'.gitignore', 'AGENTS.md'}: return 'Nothing is in here. Ctrl+N writes the first file'
    if not R: return "A folder without git. The word 'Keep its history' starts it"
    if not s['oid']: return f'Nothing is committed yet, {some(n, "file")} {"is" if n == 1 else "are"} new'
    if n: return 'Not tested yet, ' * bool(command(P)) + f'{some(n, "file")} changed since the last commit'
    return 'Nothing changed since the last commit, ' + when(s['last'])
def note(R, x, span):
    a, d, g = x['add'], x['del'], gold(f'{R}/{x["path"]}')
    if x['key']: return 'Holds a key or password'
    if x['gone']: return 'gone'
    if g: return f'{some(g, "line")} by Astrid' + f', {a - g:,} by you' * (a > g)
    if span[0] and span[0] <= x['at'] <= span[1]: return 'Changed while Astrid worked'
    if a < 0: return 'new' if x['new'] else 'changed'
    return ('new, ' if x['new'] else '') + (some(a, 'line') if d or x['new'] else some(a, 'new line')) if a else some(d, 'line') + ' gone' if d else 'new, empty' if x['new'] else 'changed'
def tasks(P): return next((f for f in ('TASKS.md', 'TODO.md') if has(P, f)), 'TASKS.md')
had = {}        # what the open sheet of each project was made from
def project(P, _=''):
    s, r = state(P), tested(P); R, c = s['R'], command(P); o, place = where(s['url']) if s['url'] else ('', ''); rows, own, span = [], rules(P), worked(P); had[P] = s
    fact = [s['branch'] or 'no branch', f'{some(s["ahead"], "commit")} to push' if s['ahead'] else '', f'on {place}' if place else '', visible(o, P + '#')] if R else []
    if r and not r['on'] and r['code']: rows += [{'id': 'failed', 'kind': 'head', 'text': 'Failed'}] * bool(r['places']) + [{'id': f'!{i}', 'text': f'{os.path.basename(nice(p))}, line {n}', 'note': nice(w), 'tone': 'bad', 'to': f'{P}/{p}:{n}'} for i, (p, n, w) in enumerate(r['places'][:50])]
    if own[0] and (t := recall('trusts', P, {}).get('rules')) != own[1]: rows.append({'id': 'rules', 'text': ('Its instructions for Astrid have changed' if t else 'It brings instructions for Astrid') + '. Enter reads them', 'to': own[0][-1]})
    if s['behind']: rows.append({'id': 'there', 'text': f'{some(s["behind"], "commit")} on {place} {"is" if s["behind"] == 1 else "are"} not here yet', 'to': P + '#there'})
    if s['changed']: rows.append({'id': 'changed', 'kind': 'head', 'text': 'Changed'})
    for x in sorted(s['changed'], key=lambda x: -x['at'])[:300]: d = os.path.dirname(x['path']); rows.append({'id': '=' + x['path'], 'text': os.path.basename(nice(x['path'])), 'note': note(R, x, span), 'end': (nice(d) + '\t') * bool(d) + (when(x['at']) if x['at'] else ''), 'to': f'{P}#changes' if x['gone'] or x['add'] < 0 else f'{R}/{x["path"]}', **({'tone': 'bad'} if x['key'] else {})})
    f = tasks(P); todo = [(i, m[1]) for i, l in enumerate(peek(f'{P}/{f}').splitlines(), 1) if (m := re.match(r'\s*[-*] \[ \] (.+)', l))]
    if todo: rows += [{'id': 'todo', 'kind': 'head', 'text': 'To do'}, *({'id': f'[{i} {t}', 'text': '[ ] ' + nice(t), 'to': f'{P}/{f}:{i}'} for i, t in todo[:20])]
    new = {f'{R}/{x["path"]}' for x in s['changed']}; last = [f for f in recall('last', P, []) if type(f) is str and has(P, f) and f'{P}/{f}' not in new][:6]
    if last: rows += [{'id': 'last', 'kind': 'head', 'text': 'Opened last'}, *({'id': '<' + f'{P}/{f}'.removeprefix((R or P) + '/'), 'kind': 'word', 'text': os.path.basename(nice(f)), 'to': f'{P}/{f}'} for f in last)]
    n = len(s['files']); rows += [{'id': 'blank', 'kind': 'head', 'text': ''}] * bool(rows) + [{'id': k, 'kind': 'word', 'text': f'{w} {n:,}', 'to': f'{P}#{k}'} for k, w, n in (('files', 'All files', n), ('commits', 'Commits', s['commits']), ('branches', 'Branches', len(s['branches'])), ('changes', 'Changes', len(s['changed']))) if n]
    if 'oauth_token:' in peek(HOSTS) and place == 'GitHub': rows.append({'id': 'key', 'text': 'The key to GitHub lies in a file, as no keyring answered', 'tone': 'faint'})
    wait = bool(R and cut(R)); yes = 'mend' if wait else 'test' if c or s['files'] else ''
    return {'road': road(P), 'fact': ', '.join(filter(None, fact)), 'says': sentence(P, s, r), 'rows': rows, **({'on': '!0'} if rows and rows[0]['id'] == 'failed' else {}), 'more': True, 'yes': yes, 'foot': ['letters find a file', *(['Ctrl+Enter puts it back'] if wait else [f'Ctrl+Enter runs `{nice(c)[:40]}`' if c else 'Ctrl+Enter sets up tests'] if yes else ['Ctrl+N writes a file']), 'Super+Space more'], 'reads': f'the project {named(P)}'}
def fits(l, words):
    """Files for what was typed: first those that are called so, then those that have it anywhere, at last those with all its letters in this order."""
    q = words.casefold().split(); loose = re.compile('.*'.join(map(re.escape, ''.join(q)))); out = []
    for f in l:
        n = f.casefold(); b = os.path.basename(n); k = 0 if b.startswith(q[0]) and all(w in n for w in q) else 1 if all(w in b for w in q) else 2 if all(w in n for w in q) else 3 if len(''.join(q)) > 2 and loose.search(n) else 4
        if k < 4: out.append((k, len(f), f))
    return [f for *_, f in sorted(out)[:300]]
def listed(P, l): return [{'id': '<' + f, 'text': nice(f), 'to': f'{P}/{f}'} for f in l]
def files(P, _=''): s = had[P] = state(P); l = s['files']; return {'road': road(P, ['Files', P + '#files']), 'fact': some(len(l), 'file'), 'says': 'Everything in ' + named(P), 'rows': listed(s['R'] or P, l[:2000]), 'more': True, 'foot': ['Enter opens', 'letters find a file', 'Ctrl+N writes one']}


# ---- what changed, what was

drafts = {}        # what stands in fields and in the sentence for a commit, by address. The clerk keeps it over a night
def typed(at): return drafts[at] if at in drafts else recall('typed', at, '')
def write(at, field, text):
    P, what, _ = split(at); drafts[at] = text; remember('typed', at, text or None)
    if what == 'changes' and (R := top(P)):
        with contextlib.suppress(OSError): os.unlink(f'{gits(R)[0]}/{SENTENCE}')        # what the person writes counts, and her proposal is in it
def differs(P, s):
    """All that changed, also the files that git does not know yet."""
    R = s['R']; l = parts(R, 'diff', BASE, '--') if s['oid'] or s['changed'] else []; have = {n for n, *_ in l}
    for x in s['changed']:
        if x['path'] not in have and not x['gone']:
            b = b''
            if x['add'] > 0:
                with contextlib.suppress(OSError), open(f'{R}/{x["path"]}', 'rb') as o: b = o.read(1 << 20)
            l.append((x['path'], 'new', [(0, [], lines(b), 0)] if b else []))
    return l
def meant(R, l, ids):
    """Which of these differences the rows mean: [(path, one part of it, or None for the whole file)]."""
    seen_, out = {}, []; ids = {*rowed(ids, list(shown(R, l)))}
    for n, what, hunks in l:
        if (what != 'part' or not hunks) and '=' + n in ids: out.append((n, None))
        for h in hunks if what == 'part' else (): number(n, h, seen_) in ids and out.append((n, h))
    if not out: raise No('That is not there any more')
    return out
doing, refused = {}, {}        # what git does right now, by history; what it said when it refused a commit, by project
def reasons(R, t):
    """The last lines of that, and where one names a place in the project it leads there."""
    for i, l in enumerate([l for l in re.sub(r'\x1b\[[\d;]*m', '', t).splitlines() if l.strip()][-20:]):
        m = re.match(r'\s*([^\s:]+):(\d+)\b', l); f = os.path.normpath(os.path.join(R, m[1])) if m else ''; yield {'id': f'?{i}', 'kind': 'line', 'text': l, **({'to': f'{f}:{m[2]}', 'tone': 'bad'} if f.startswith(R + '/') and os.path.isfile(f) else {})}
def subjects(R, *a):
    out = says(R, 'log', '-z', '--format=%H%x01%ct%x01%s', *a); return [x.split('\1', 2) for x in out.decode(errors='replace').split('\0') if x.count('\1') > 1]
def listing(P, l, wait=()): return [{'id': h, 'text': nice(t), 'end': 'to push\t' * (h in wait) + when(int(d)), 'to': f'{P}#commit:{h}'} for h, d, t in l]
def changes(P, _=''):
    s = state(P); R = s['R']; at = P + '#changes'
    if not R: raise No("A folder without git. The word 'Keep its history' starts it")
    c, n = s['changed'], s['ahead']; fact = f'{some(n, "commit")} to push' if n else ''; base = {'road': road(P, ['Changes', at]), 'fact': fact}
    if not c: return {**base, 'fact': s['branch'], 'says': fact or 'Nothing changed since the last commit' + (', ' + when(s['last']) if s['last'] else ''), 'rows': listing(P, subjects(R, '-n100', 'HEAD', '--not', '--remotes', '--')) if n else [], 'yes': 'push' if n else '', 'foot': ['Enter opens', 'Ctrl+Enter pushes'] if n else ['Escape further']}
    new, a, d = [os.path.basename(nice(x['path'])) for x in c if x['new']], sum(max(0, x['add']) for x in c), sum(x['del'] for x in c); mine = typed(at); hers = '' if mine else peek(f'{gits(R)[0]}/{SENTENCE}').strip()[:2000]; text = mine or hers
    out = sum(not f'{R}/{x["path"]}'.startswith(P + '/') for x in c); no = refused.get(P); says_ = (f'Commits {some(len(c), "file")}, {len(new)} new: {few(new)}. ' if new else some(len(c), 'file') + ', ') + f'{some(a, "new line")}, {d:,} gone' + f'. {out:,} outside {named(P)}' * bool(out)
    return {**base, 'says': doing.get(R) or says_, 'rows': [*([{'id': 'refused', 'kind': 'head', 'text': 'What stopped the commit'}, *reasons(R, no)] if no else ()), *shown(R, differs(P, s)), *([] if hers else [{'id': 'sentence', 'kind': 'head', 'text': 'In one sentence, what changed'}])], **({'on': '?0'} if no else {}), 'body': {'id': 'sentence', 'text': text, 'gold': [[1, text.count('\n') + 1]] if hers else []}, 'yes': 'take' if hers else 'commit',
            'foot': ['Ctrl+Enter takes the sentence, once more commits all' if hers else 'Ctrl+Enter commits all', 'Delete puts a part back', 'Super+Space more'], 'reads': f'what changed in {named(P)}'}
def commits(P, words=''):
    s = state(P)
    if not s['R']: raise No("A folder without git. The word 'Keep its history' starts it")
    l = subjects(s['R'], '-n500', *(['-i', '-F', '--all-match', *(f'--grep={w}' for w in words.split())] if words else []), 'HEAD', '--') if s['oid'] else []; wait = {h for h, *_ in subjects(s['R'], '-n500', 'HEAD', '--not', '--remotes', '--')} if s['ahead'] else set()
    return {'road': road(P, ['Commits', P + '#commits']), 'fact': f'{some(len(wait), "commit")} to push' if wait else s['branch'], 'says': some(s['commits'], 'commit') if l or words else 'Nothing is committed yet', 'more': True, 'foot': ['Enter opens', 'letters find a commit', 'Super+Space more'],
            'rows': listing(P, l, wait)}
def coming(P, _=''):
    """What lies where it came from and is not here yet."""
    s = state(P); l = subjects(s['R'], '-n500', 'HEAD..@{upstream}', '--') if s['behind'] else []; w = f'{some(s["behind"], "commit")} {"is" if s["behind"] == 1 else "are"} not here yet' if l else 'Everything is here'
    return {'road': road(P, ['New commits', P + '#there']), 'fact': s['branch'], 'says': w, 'rows': listing(P, l), 'yes': 'pull' if l else '', 'foot': ['Enter opens', 'Ctrl+Enter gets them'] if l else ['Escape further']}
def one(P, h):
    R = top(P)
    if not R or not re.fullmatch('[0-9a-f]{7,64}', h): raise No('There is no such commit')
    (c, head), (_, none) = look(R, ['log', '-1', '--format=%ct%x01%an%x01%P%x01%B', h, '--'], ['hash-object', '-t', 'tree', '/dev/null'])
    if c: raise No('There is no such commit')
    t, who, before, text = head.decode(errors='replace').split('\1', 3); first, _, rest = text.strip().partition('\n'); l = parts(R, 'diff', before.split()[0] if before else none.decode().strip(), h, '--')
    return {'road': road(P, ['Commits', P + '#commits'], [h[:7], f'{P}#commit:{h}']), 'fact': f'{nice(who)}, {when(int(t))}', 'says': nice(first), 'rows': [{'id': 'text', 'kind': 'text', 'text': rest.strip(), 'open': True}] * bool(rest.strip()) + [*shown(R, l)], 'foot': ['Enter opens', 'Escape further']}
def branches(P, _=''):
    s = state(P); R = s['R']
    if not R: raise No("A folder without git. The word 'Keep its history' starts it")
    l = [x.split('\1') for x in says(R, 'for-each-ref', '--sort=-committerdate', '--format=%(refname)%01%(committerdate:unix)%01%(contents:subject)', 'refs/heads', 'refs/remotes').decode(errors='replace').splitlines() if x.count('\1') == 2]; mine = {r[11:] for r, *_ in l if r.startswith('refs/heads/')}; rows = []; l.sort(key=lambda x: x[0] != 'refs/heads/' + s['branch'])
    for r, t, w in l:
        n = r[11:] if r.startswith('refs/heads/') else r.split('/', 3)[3]
        if r.startswith('refs/heads/') or n != 'HEAD' and n not in mine: rows.append({'id': n, 'text': nice(n), 'note': nice(w), 'end': ('here\t' if n == s['branch'] else '' if n in mine else 'not here yet\t') + (when(int(t)) if t else '')}); mine.add(n)
    return {'road': road(P, ['Branches', P + '#branches']), 'says': f'You are in {s["branch"]}' if s['branch'] else 'You are in no branch', 'rows': rows, 'foot': ['Enter goes there', 'Delete takes a merged one away', 'Super+Space more']}
DEFINES = r'(?x)\b(def|class|fn|func|function|struct|enum|union|trait|type|interface|impl|mod|module|namespace|const|let|var|val|static|macro|define|signal|property|table|record|data)\b[^=(]*?(?<!\w){0}(?!\w) | ^\s*{0}\s*(:=|=(?!=)|\(\)\s*\{{) | ^[\w<>*&:\s]+\s\**{0}\s*\([^;]*$'
def finds(P, arg, part=False):
    w = urllib.parse.unquote(arg); whole = re.fullmatch(r'\w+', w) and not part; out = call(shut(['rg', '-n', '--null', '--no-heading', '--no-messages', '--max-columns=400', '-m100', '--sort=path', '-F', *(['-w'] if whole else []), '-e', w, '--', P], [P]), wait=15)[1] if w else b''; l = []
    for x in out.split(b'\n')[:3000]:
        f, _, x = x.partition(b'\0'); n, _, t = x.partition(b':')
        if n.isdigit(): f, t = os.fsdecode(f)[len(P) + 1:], t.decode(errors='replace'); l.append((not re.search(DEFINES.format(re.escape(w)), t), f, int(n), t))
    if whole and not l: return finds(P, arg, True)        # no whole word is called so: then a part of one
    l.sort(key=lambda x: x[0]); k = sum(not x[0] for x in l)
    return {'road': road(P, [nice(w), f'{P}#find:{arg}']), 'fact': some(len(l), 'place'), 'says': f"'{nice(w)}' " + (f'stands in {some(len({f for _, f, *_ in l}), "file")}' if l else f'stands nowhere in {named(P)}'), 'foot': ['Enter opens', 'letters find among them'],
            'rows': [r for i, (u, f, n, t) in enumerate(l) for r in [{'id': f'head{u}', 'kind': 'head', 'text': 'Used' if u else 'Made'}] * (bool(k) and i in (0, k)) + [{'id': f'{n} {f}', 'text': f'{os.path.basename(nice(f))}, line {n}', 'note': nice(t), 'end': nice(os.path.dirname(f)), 'to': f'{P}/{f}:{n}'}]]}
FORMS = {'test': ('Which command runs the tests?', 'Command', 'keep-test', 'Ctrl+Enter keeps it and runs it'), 'new': ('What is the new file called?', 'Name', 'make', 'Ctrl+Enter makes it'), 'name': ('Under which name? It stands in every commit', 'Your name', 'commit', 'Ctrl+Enter commits')}
def form(what): return lambda P, _='': {'road': road(P, [{'test': 'Tests', 'new': 'New file', 'name': 'Your name'}[what], f'{P}#{what}']), 'says': FORMS[what][0], 'fields': [{'id': 'words', 'label': FORMS[what][1], 'value': typed(f'{P}#{what}') or (command(P) if what == 'test' else ''), 'kind': 'text'}], 'yes': FORMS[what][2], 'foot': [FORMS[what][3], 'Escape further']}
SHOWS = {'': project, 'changes': changes, 'commits': commits, 'commit': one, 'files': files, 'branches': branches, 'there': coming, 'find': finds, **{w: form(w) for w in FORMS}}
def show(at, more=None):
    P, what, arg = split(at)
    if not os.path.isdir(P): raise No(f'{named(P)} is not there')
    if what not in SHOWS: raise No('There is no such sheet')
    return SHOWS[what](P, arg)
def narrow(at, words, more=None):
    P, what, _ = split(at)
    if what == 'commits': return commits(P, words)
    if what not in ('', 'files'): return []
    s = had.get(P) or state(P); return listed(s['R'] or P, fits(s['files'], words)) + [{'id': 'where', 'text': f"'{nice(words)}' in all files", 'to': f'{P}#find:{urllib.parse.quote(words, safe="")}'}] * bool(words.strip())        # the sheet is watched, so this is as new as what it shows
def watch(at):
    P, what, _ = split(at); R = top(P); os.makedirs(RUNS, 0o700, exist_ok=True)
    if what in ('', 'changes', 'files'): return [P, RUNS, *([gits(R)[0]] if R else []), *sorted({os.path.dirname(f'{R or P}/{n}') for n in had.get(P, {'files': ()})['files']}, key=len)[:400]]        # ponytail: the 400 upper folders. A change further below is seen the next time the sheet is
    return [gits(R)[0]] if R and what in ('commits', 'branches', 'there') else []


# ---- tests

def begin(P, c):
    """In a window of its own at rest. One that is still there from the last time is used again."""
    r = tested(P)
    if r.get('on'): return {'says': 'The tests are running'}
    os.makedirs(RUNS, 0o700, exist_ok=True)
    if r.get('rests'):
        with contextlib.suppress(OSError):
            with open(mark(P) + '.next', 'w') as f: f.write(c)
            os.kill(r['pid'], signal.SIGUSR1); return None
    spawn('env', '-u', 'XDG_ACTIVATION_TOKEN', '-u', 'DESKTOP_STARTUP_ID', 'foot', '-o', 'locked-title=yes', '-T', f'Tests, {named(P)}', '-D', P, BIN + '/run', P, c)
def scripts(P, c):
    """What stands behind `npm test`: nobody can say yes to a name."""
    with contextlib.suppress(ValueError, AttributeError, TypeError):
        t = json.loads(peek(P + '/package.json')).get('scripts', {}); return [f'{k}: {flat(str(t[k]))[:240]}' for k in ('pretest', 'test', 'posttest') if k in t] if re.match(r'(npm|pnpm|yarn|bun)\b', c) else []
    return []
def test(P, who):
    c, o = command(P), stranger(P, state(P))
    if not c: return {'to': P + '#test'}
    def yes(): trust(P, run=True); return begin(P, c)
    if not o: return begin(P, c)
    return {'ask': {'words': f'Run the tests of {named(P)}?', 'lines': ['This runs programs' + (f' that {o} wrote' if o != '?' else ', and nothing here says who wrote them') + '. They can do all that you can', f'It runs: {c}', *scripts(P, c)], 'hard': True, 'then': yes}}
def failing(P, at, back):
    """The next file where a test failed, seen from this one, and its first place, or back its last."""
    r = tested(P); l = r['places'] if r and r['code'] else []; files = [*dict.fromkeys(p for p, *_ in l)]
    if not l: raise No('No test failed')
    p = files[((files.index(at) if at in files else back - 1) + (-1 if back else 1)) % len(files)]; return {'to': f'{P}/{p}:{(max if back else min)(n for q, n, _ in l if q == p)}'}


# ---- git, what the person and Astrid can have done

def unlocked(R):
    """A git that was killed leaves its .lock behind, and then no other ever does anything again. They go when no git works with this history."""
    g = gits(R); t = time.time(); l = [f for d in {*g} for f in (*glob.glob(glob.escape(d) + '/*.lock'), *glob.glob(glob.escape(d) + '/refs/**/*.lock', recursive=True))]
    for d in glob.glob('/proc/[0-9]*') if l else ():
        with contextlib.suppress(OSError, No):
            if peek(d + '/comm')[:3] == 'git' and (r := top(os.path.realpath(d + '/cwd'))) and gits(r)[1] == g[1]: return
    for f in l:
        with contextlib.suppress(OSError): os.path.getmtime(f) < t and os.unlink(f)        # one that is younger belongs to a git that began meanwhile
def ready(P, commits=True):
    """The state of a project in which git can begin something."""
    s = state(P); R = s['R']
    if not R: raise No("A folder without git. The word 'Keep its history' starts it")
    if at_work(P): raise No('Astrid works here. One moment')
    if R in doing: raise No('One moment, it is being committed')
    if s['both'] or half(R) or cut(R): raise No('Something was begun here and is not finished, so nothing was done')
    with lock[R]: unlocked(R)
    if commits and not s['oid']: raise No('Nothing is committed yet')
    return s
def me(R, n): c, out, _ = call(['git', '-C', R, 'config', '--get', 'user.' + n], R); return '' if c else out.decode(errors='replace').strip()
def staged(R, l):
    """Only these parts go into the next commit: each file as the last commit has it, with them in it."""
    names = [*dict.fromkeys(n for n, _ in l)]; own = git(R, 'check-attr', '-z', 'filter', '--', *(n for n, h in l if h)).split('\0') if any(h for _, h in l) else []
    if own := [n for n, v in zip(own[::3], own[2::3]) if v not in ('unspecified', 'unset')]: raise No(f'{nice(own[0])} goes through a program on its way into git, so only all of it can be committed')
    git(R, 'reset', '-q')
    for n in names:
        part = [h for m, h in l if m == n]
        if not part[0]: git(R, 'add', '-A', '--', ':(literal,top)' + n); continue
        was = lines(says(R, 'cat-file', 'blob', f'HEAD:{n}')); mode = says(R, 'ls-tree', 'HEAD', '--', n)[:6].decode()
        for _, old, new, at in reversed(part): was[at:at + len(old)] = new
        git(R, 'update-index', '--cacheinfo', f'{mode},{git(R, "hash-object", "-w", "--stdin", give=b"".join(was))},{n}')
only = {}        # the parts of a commit that waits for a name
def commit(P, who, what, ids=None):
    """All that changed, or only what these rows mean."""
    s = ready(P, False); R, at = s['R'], P + '#changes'; c = s['changed']; g = gits(R)[0]; named_ = P + '#name'; ids = only.get(P) if what == 'name' else ids
    if not c: raise No('Nothing changed since the last commit')
    text = typed(at).strip(); l = [] if ids is None else meant(R, differs(P, s), ids); mine = {n for n, _ in l}
    if not text: raise No('Write in one sentence what changed. It stands at the end')
    if who == 'astrid': raise No('What stands there is not hers')        # hers goes with `git commit -m`
    n, m = me(R, 'name'), me(R, 'email')
    if not n:
        n = flat(typed(named_)); only[P] = ids
        if not n: return {'to': named_}
        call(['git', 'config', '--global', 'user.name', n])
    if not m: call(['git', 'config', '--global', 'user.email', 'nobody@localhost'])
    def do():
        with lock[R]:
            if look(R, ['rev-parse', '-q', '--verify', 'HEAD'])[0][1].decode().strip() != s['oid']: raise No('Something was committed here a moment ago')
            i = g + '/index'; old = g + '/index.astrid'; was = s['oid']; os.path.exists(i) and shutil.copy2(i, old); doing[R] = 'Committing'; refused.pop(P, 0); again(at)
            try:
                if l: staged(R, l)
                else: git(R, 'add', '-A', '--', '.', *(':(exclude,literal,top)' + x.rstrip('/') for x in s['apart']))
                code, out, bad = call(['git', '-C', R, 'commit', '-q', '-F', '-'], R, give=text.encode(), wait=900)
                if code: refused[P] = bad or out.decode(errors='replace'); raise No('The commit did not go through: ' + plain(refused[P]))
            except BaseException: os.path.exists(old) and os.replace(old, i); raise        # what was marked for a commit before is so again
            finally: doing.pop(R)
            for f in old, f'{g}/{SENTENCE}':
                with contextlib.suppress(OSError): os.unlink(f)
            now = git(R, 'rev-parse', 'HEAD'); settled(R); only.pop(P, 0); [(drafts.update({a: ''}), remember('typed', a, None)) for a in (at, named_)]
        return {'says': (f'{some(len(l), "part")} committed, the rest is still here' if l else 'Committed') + ('. You are in no branch, so nothing sends it' if not s['branch'] else '. "Push" sends it to ' + where(s['url'])[1] if s['remote'] else ''), 'undo': {'do': 'commit', 'P': P, 'was': was, 'now': now, 'text': text}, **({'to': at} if what == 'name' else {})}
    bad = [nice(x['path']) for x in c if x['key'] and (not l or x['path'] in mine)]
    def go(): return careful(P, do)
    return {'ask': {'words': f'Commit {few(bad)} with a key or password inside?', 'lines': ['What was once in a commit stays in the history, also when you take it out later', 'It does not go to GitHub like this'], 'hard': True, 'then': go}} if bad else go()
def lines_of(R, sha, n=8): return [nice(t) for *_, t in subjects(R, f'-n{n}', sha, '--')]
def there(R, remote):
    """What is there where it goes: {REF: SHA}."""
    url = git(R, 'remote', 'get-url', '--push', '--all', '--', remote).splitlines()
    if len(url) != 1: raise No('This goes to several places at once. A terminal can push it')
    return {r: h for h, _, r in (l.partition('\t') for l in git(R, 'ls-remote', '--', url[0]).splitlines()) if r != 'HEAD' and not r.endswith('^{}')}
def push(P):
    s = ready(P); R, b, sha = s['R'], s['branch'], s['oid']
    if not b: raise No('You are in no branch, so nothing was sent. "New branch" makes one here')
    if not s['remote']: raise No('It has no place to go yet. "Put it on GitHub" makes one')
    def go():
        have = there(R, s['remote']); o, place = where(dict(config(gits(R)[1])).get(f'remote.{s["remote"]}.pushurl') or s['url']); ref = f'refs/heads/{b}'; old = have.get(ref)
        if old == sha: git(R, 'fetch', '-q', '--no-recurse-submodules', '--', s['remote'], f'+{ref}:refs/remotes/{s["remote"]}/{b}'); return {'says': f'Everything is on {place} already'}
        if old and look(R, ['merge-base', '--is-ancestor', old, sha])[0][0]: raise No(f'{place} has commits that are not here. "Get what is new" comes first')
        revs = [sha, *{'^' + h for h in have.values()}]; bad, likely = keys(R, revs)
        if bad: raise No(told(R, bad))
        if held(b.encode()): raise No('The name of this branch holds a key. Give it another one')
        n = int(look(R, ['rev-list', '--count', '--ignore-missing', '--stdin'], give='\n'.join(revs).encode() + b'\n')[0][1] or 0); vis = visible(o, P + '#', True); reads = {'public': 'Everybody can read it there. Not every key can be recognized here, so look yourself', '': 'Who can read it there is not known here'}.get(vis)
        def yes():
            with lock[R]:
                git(R, 'push', '-q', '--no-follow-tags', '--recurse-submodules=no', '--', s['remote'], f'{sha}:{ref}', wait=1800)
                if not s['up']:
                    with contextlib.suppress(No): git(R, 'branch', f'--set-upstream-to={s["remote"]}/{b}', b)
            return {'says': f'{some(n, "commit")} went to {place}'}
        return {'ask': {'words': f'Push {some(n, "commit")} of {named(P)} to {o or place}?', 'hard': vis == 'public' or bool(likely),
                        'lines': [reads] * bool(reads) + likely + lines_of(R, sha, min(n, 5)), 'then': yes}}
    return careful(P, go)
def signed():
    if not login(): raise No('Sign in first. The word "Sign in to GitHub" does it')
def online(P):
    signed(); s = ready(P); R, sha, b = s['R'], s['oid'], s['branch'] or 'main'
    if s['remote']: raise No(f'It is on {where(s["url"])[1]} already')
    def go():
        bad, likely = keys(R, [sha])
        if bad: raise No(told(R, bad))
        name = re.sub(r'[^\w.-]+', '-', named(P), flags=re.A).strip('-.') or 'project'
        def yes():
            for i in range(1, 9):
                n = name + f'-{i}' * (i > 1); code, out, err = call(['gh', 'repo', 'create', n, '--private'])
                if not code: break
                if 'already exists' not in err or i == 8: raise No('GitHub did not make it: ' + plain(err))
            url = f'https://github.com/{login()}/{n}.git'; git(R, 'remote', 'add', 'origin', url)
            try: git(R, 'push', '-q', '--no-follow-tags', '--recurse-submodules=no', '--', 'origin', f'{sha}:refs/heads/{b}', wait=1800)
            except No as e: raise No(f'It is on GitHub now, but still empty: {e}. "Push" tries again') from None
            if s['branch']: git(R, 'branch', f'--set-upstream-to=origin/{b}', b)
            seen.pop(f'{login()}/{n}', 0); return {'says': f'It is on GitHub as {n}. Only you can see it'}
        return {'ask': {'words': f'Put {named(P)} on GitHub, where only you can see it?', 'hard': bool(likely), 'lines': [f'{some(s["commits"], "commit")}, {some(len(s["files"]), "file")}', *likely], 'then': yes}}
    return careful(P, go)
def public(P):
    """Everybody will read what lies there, not what lies here. So that is fetched whole into a place of its own and read there."""
    signed(); s = ready(P); o, _ = where(s['url'])
    if not o: raise No('It is not on GitHub')
    os.makedirs(H + '/.cache/astrid', exist_ok=True); T = tempfile.mkdtemp(prefix='look-', dir=H + '/.cache/astrid'); url = f'https://github.com/{o}.git'
    try:
        code, _, bad = call(['git', 'clone', '-q', '--mirror', '--', url, T + '/.git'], T, wait=1800)
        if code: raise No(plain(bad))
        refs = says(T, 'for-each-ref', '--format=%(objectname) %(refname)'); bad, likely = keys(T, ['--all'])
        if not bad and (m := held(says(T, 'for-each-ref', '--format=%(contents)', 'refs/tags'))): bad = '', time.time()
        if bad: raise No(told(T, bad))
        out = says(T, 'log', '--all', '--format=%ae%n%ce%n%ct').decode(errors='replace').split('\n'); mails = sorted({x for x in out if '@' in x}); times = [int(x) for x in out if x.isdigit()]; n = len(says(T, 'ls-tree', '-r', '-z', '--name-only', 'HEAD').split(b'\0')) - 1 if times else 0
    finally: shutil.rmtree(T, ignore_errors=True)
    def yes():
        code, now, err = call(['git', 'ls-remote', '--', url])
        if code or {l.replace(b'\t', b' ') for l in now.splitlines() if b'^{}' not in l and not l.endswith(b'\tHEAD')} != {*refs.splitlines()}: raise No('Something new came there meanwhile, so nothing was done. Try it once more')
        code, _, err = call(['gh', 'repo', 'edit', o, '--visibility', 'public', '--accept-visibility-change-consequences'])
        if code: raise No(plain(err))
        seen.pop(o, 0); again(P + '#'); return {'says': f'Everybody can read it now: github.com/{o}'}
    return {'ask': {'words': f'Let everybody read {o}?', 'hard': True, 'then': yes, 'lines': [f'{some(n, "file")} and all {some(len(times), "commit")} since {day(min(times or [time.time()]))}, also what you took out again', 'Everything else that is there: branches, tags, issues, and what its runs wrote', *likely, 'Not every key can be recognized here, so look yourself', f'These mail addresses stand in its commits: {few(mails, 6)}']}}

@contextlib.contextmanager
def room(R, to):
    """Our link with Astrid's rules goes out of the way of a file of that name that comes. Everything else that git does not know is left where it is, also what it was told to ignore: git itself would write over that."""
    f = R + '/AGENTS.md'; ours = os.path.islink(f) and os.path.realpath(f) == os.path.realpath(OURS) and os.readlink(f); have = {*os.fsdecode(says(R, 'ls-files', '-z')).split('\0')}
    def stands(n):        # that name itself, or a file where its folder comes
        if os.path.lexists(f'{R}/{n}'): return n
        while (n := os.path.dirname(n)) and not os.path.isdir(f'{R}/{n}'):
            if os.path.lexists(f'{R}/{n}'): return n
    new = [x for n in os.fsdecode(says(R, 'diff', '--name-only', '--no-renames', '--diff-filter=A', '-z', BASE, to)).split('\0') if n and n not in have and (x := stands(n)) and x not in have and not (ours and n == 'AGENTS.md')]
    if new: raise No(f'{few([nice(n) for n in dict.fromkeys(new)])} is here already and was never committed, so nothing was done')
    if ours: os.unlink(f)
    try: yield
    finally: ours and not os.path.lexists(f) and os.symlink(ours, f)
def aside(R): return look(R, ['log', '-g', '-n1', '--format=%H %gs', 'refs/stash', '--'])[0][1].decode(errors='replace').strip()
@contextlib.contextmanager
def moving(s, to):
    """Around a git that moves the whole folder to another commit: all of it, or the folder is as it was. If the power goes in the middle, the note says what was."""
    R = s['R']; x = {'branch': s['branch'], 'head': s['oid'], 'to': to, 'work': git(R, 'stash', 'create'), 'aside': aside(R)}; put_new(gits(R)[0] + '/ASTRID_BEFORE', json.dumps(x))
    try: yield x
    except Exception: finished(R) if x.get('stands') else restore(R, x); raise        # stands: git did not even begin
    finished(R)
def restore(R, x):
    """The folder exactly as it was before: the branch, its commits, and what was not committed."""
    if x['work'] and any(c for c, _ in look(R, ['cat-file', '-e', x['work'] + '^2'], ['cat-file', '-e', x['work'] + '^{tree}'])): raise No('What was not committed yet cannot be read any more, so nothing was touched. Open a terminal')        # the next lines throw it away here
    if half(R): call(['git', '-C', R, 'rebase', '--quit'], R)
    git(R, 'checkout', '-q', '-f', '--no-recurse-submodules', *(['-B', x['branch']] if x['branch'] else ['--detach']), x['head'])
    left = [n for n in os.fsdecode(says(R, 'diff', '--name-only', '--no-renames', '--diff-filter=A', '-z', x['head'], x['to'])).split('\0') if n and os.path.lexists(f'{R}/{n}')]
    if left:        # files that came already and that no commit here knows: none of these names was there before, see room()
        d = tempfile.mkdtemp(prefix='left-over-', dir=R); [os.renames(f'{R}/{n}', f'{d}/{n}') for n in left]
        with contextlib.suppress(No): trash(d)
    if x['work']: git(R, 'stash', 'apply', '-q', '--index', x['work'])
    if (a := aside(R)) != x.get('aside') and a.endswith(' autostash'): git(R, 'stash', 'drop', '-q')        # git's own copy of it
    finished(R)
def mend(P):
    R = top(P); x = cut(R)
    if not x: raise No('Nothing was cut off here')
    def do():
        with lock[R]: unlocked(R); restore(R, x)
        return {'says': 'Everything is as it was'}
    return careful(P, do)
def bring(s, new, *cmd):
    """Takes another commit in with this command of git, and gives the way back. Whether it fits is tried before anything moves."""
    R, sha = s['R'], s['oid']; end = 'so nothing was taken over. Ask Astrid, or open a terminal'
    with room(R, new):
        code, out, _ = call(['git', '-C', R, 'merge-tree', '--write-tree', '--name-only', '--no-messages', '-z', new, git(R, 'stash', 'create') or sha], R)
        if code == 1: raise No(f'Both changed {few([nice(os.fsdecode(x)) for x in out.split(chr(0).encode())[1:] if x])}, {end}')
        with moving(s, new) as x:
            code, out, bad = call(['git', '-C', R, '-c', 'rebase.updateRefs=false', '-c', 'core.quotePath=false', *cmd], R, wait=1800)
            if code and not re.search('CONFLICT|could not apply', out.decode(errors='replace') + bad): raise No(plain(bad))
            if code or aside(R) != x['aside']: raise No(f'Both changed the same lines, {end}')
    return {'do': 'came', 'P': s['P'], 'was': sha, 'now': git(R, 'rev-parse', 'HEAD')}
def branch_of(s, n):
    """A branch by its name, here or where the project came from."""
    r = next((r for r in (f'refs/heads/{n}', *(f'refs/remotes/{x}/{n}' for x in [s['remote']] if x)) if not look(s['R'], ['rev-parse', '-q', '--verify', r])[0][0]), '')
    if not r: raise No(f'There is no branch {nice(n)}')
    return r, says(s['R'], 'rev-parse', r + '^{commit}').decode().strip()
def named_like(n): return re.sub(r'\s+', '-', n.strip())
def merge(P, n):
    s = ready(P); R, b = s['R'], s['branch']; n = named_like(n)
    if not n: return {'to': P + '#branches'}
    if not b: raise No('You are in no branch, so nothing was taken over')
    if n == b: raise No(f'You are in {n} already')
    def do():
        with lock[R]:
            r, new = branch_of(s, n); k = int(says(R, 'rev-list', '--count', f'HEAD..{new}'))
            if not k: return {'says': f'Everything of {n} is here already'}
            return {'says': f'{some(k, "commit")} of {n} {"is" if k == 1 else "are"} in {b} now', 'undo': bring(s, new, 'merge', '-q', '--autostash', '-m', f"Merge branch '{n}'", r)}
    return careful(P, do)
def pull(P):
    s = ready(P, False); R, b, sha = s['R'], s['branch'], s['oid']
    if not s['remote']: raise No('It came from nowhere, so there is nothing to get')
    if not b: raise No('You are in no branch, so nothing was taken over')
    def do():
        with lock[R]:
            r = s['remote']; git(R, 'fetch', '-q', '--no-recurse-submodules', '--', r, f'+refs/heads/*:refs/remotes/{r}/*', wait=1800); m = dict(config(gits(R)[1])).get(f'branch.{b}.merge') or f'refs/heads/{b}'; to = f'refs/remotes/{r}/' + m.removeprefix('refs/heads/')
            code, new = look(R, ['rev-parse', '-q', '--verify', to])[0]; new = new.decode().strip()
            if code: raise No(f'{nice(b)} is not on {where(s["url"])[1]} yet')
            if not sha: git(R, 'merge', '-q', '--ff-only', '--no-overwrite-ignore', new); settled(R); return {'says': 'Everything is here now'}
            n = int(says(R, 'rev-list', '--count', f'{sha}..{new}'))
            if not n: return {'says': 'Nothing new is there'}
            u = bring(s, new, 'rebase', '-q', '--no-autosquash', '--autostash', new)
        return {'says': f'{some(n, "new commit")} came' + ('. It brings instructions for Astrid' if rules(P)[0] and recall('trusts', P, {}).get('rules') != rules(P)[1] else ''), 'undo': u}
    return careful(P, do)
def put_new(f, t):
    with open(f, 'w') as o: o.write(t); o.flush(); os.fsync(o.fileno())
def switch(P, n, new=False):
    s = ready(P); R = s['R']; n = named_like(n); was = s['branch']
    if n[:1] == '-' or look(R, ['check-ref-format', 'refs/heads/' + n])[0][0]: raise No(f'A branch cannot be called "{nice(n)}"')
    if n == was: return {'says': f'You are in {n} already'}
    if new and n in s['branches']: raise No(f'There is a branch {n} already')
    def do():
        with lock[R]:
            if new: git(R, 'switch', '-q', '--no-recurse-submodules', '-c', n); settled(R)
            else: go_to(s, *branch_of(s, n), n)
        return {'says': f'You are in {n}', 'undo': {'do': 'branch', 'P': P, 'was': was or s['oid'], 'new': n if new else '', 'at': s['oid']}}
    return careful(P, do)
def go_to(s, r, sha, *name):
    R = s['R']
    with room(R, r), moving(s, sha) as x:
        code, _, bad = call(['git', '-C', R, 'switch', '-q', '--no-recurse-submodules', *name], R); l = [nice(y) for y in bad.splitlines() if y[:1] == '\t']; x['stands'] = bool(l)
        if code: raise No(f'{few(l)} changed and would be lost, so nothing was done. Commit first' if l else plain(bad))
def drop(P, n):
    s = ready(P); R = s['R']
    if n not in s['branches'] or n == s['branch']: raise No('You are in this branch' if n == s['branch'] else 'It is not on this computer')
    sha = says(R, 'rev-parse', 'refs/heads/' + n).decode().strip()
    if look(R, ['merge-base', '--is-ancestor', sha, 'HEAD'])[0][0]: raise No(f'{nice(n)} has commits that are nowhere else, so it stays')
    git(R, 'update-ref', '-d', 'refs/heads/' + n, sha); return {'says': f'{nice(n)} is gone', 'undo': {'do': 'ref', 'P': P, 'ref': 'refs/heads/' + n, 'sha': sha}}
def keep(P):
    """A history for a folder. Names that hold keys as a rule never get into it."""
    if P == H or not os.path.isdir(P): raise No('The whole home folder is too much for that')
    if top(P): raise No('It has a history already')
    code, _, bad = call(['git', 'init', '-q', '-b', 'main', '--', P], P)
    if code: raise No(plain(bad))
    f = P + '/.gitignore'; have = peek(f).splitlines() if has(P, '.gitignore') else []
    if not os.path.lexists(f) or has(P, '.gitignore') and not os.path.islink(f):
        with open(f, 'a') as o: o.write('\n' * bool(have and peek(f)[-1:] != '\n') + ''.join(x + '\n' for x in IGNORE if x not in have))
    if os.path.islink(P + '/AGENTS.md') and os.path.realpath(P + '/AGENTS.md') == os.path.realpath(OURS):
        os.makedirs(P + '/.git/info', exist_ok=True)
        with open(P + '/.git/info/exclude', 'a') as o: o.write('/AGENTS.md\n')
    return {'says': 'It keeps its history from now on', 'to': P + '#changes'}


# ---- projects that come

def line(*a): subprocess.Popen([BIN + '/line', *a], stdin=-3, stdout=-3, stderr=-3)
def get(o):
    """Only its files come. Nothing in it is started, and its first tests ask."""
    if not re.fullmatch(r'\w[\w.-]*/[\w.-]+', o): raise No('That is no name at GitHub')
    n = o.split('/')[1].removesuffix('.git').lstrip('.-') or 'project'; D = f'{FLARES}/{n}'; done = threading.Event()
    if os.path.lexists(D):
        if os.path.isdir(D + '/.git') and where(state(D)['first'])[0].lower() == o.lower(): line('project', D); return {'says': 'It is here already'}
        raise No(f'{n} is in Flares already, and it is something else')
    os.makedirs(FLARES, exist_ok=True); T = tempfile.mkdtemp(prefix='.get-', dir=FLARES); end = []
    def go():
        try:
            code, _, bad = call(['git', 'clone', '-q', '--no-recurse-submodules', '--', f'https://github.com/{o}.git', T + '/x'], T, wait=7200)
            if code: raise No(plain(bad))
            settled(T); trust(D, run=False, rules=None, git=None); os.rename(T + '/x', D); line('project', D)
        except (No, OSError) as e: end.append(f'{o} did not come: {e if type(e) is No else "the disk says no"}'); done.is_set() or line('say', end[0]) if late else None
        finally: shutil.rmtree(T, ignore_errors=True); done.set()
    late = []; threading.Thread(target=go, daemon=True).start(); here = done.wait(3); late.append(1)
    if end: raise No(end[0])
    return {'says': f'{n} is here' if here else f'Getting {o}. Its Flare opens when it is here'}
def create(n):
    n = re.sub('/', '-', flat(n)).strip('. ')[:60]; D = f'{FLARES}/{n}'
    if not n: raise No('It needs a name')
    if os.path.lexists(D): raise No(f'There is a Flare called {n} already')
    os.makedirs(D); keep(D); trust(D, run=True); line('project', D); return {'says': f'{n} is there'}
known, looked = [], 0.
def names():
    """Every folder with a history, and every Flare with a folder. What was found last is there at once, and is looked for anew behind it."""
    global looked; f = flares(); named_ = {d: n for n, d in f.items()}
    def go():
        code, out, _ = call(['fd', '-H', '--no-ignore', '--prune', '-g', '.git', H, '-d', '6', *(x for d in ('.cache', '.local', '.cargo', '.rustup', '.npm', '.mozilla', '.var', '.config', 'node_modules', '.get-*') for x in ('-E', d))], wait=60)
        if not code: known[:] = [d for d in (os.path.dirname(os.fsdecode(x).rstrip('/')) for x in out.splitlines()) if d != H]; remember('projects', 'all', known[:2000])
    known or known.extend(recall('projects', 'all', []))
    if time.time() - looked > 10: looked = time.time(); t = threading.Thread(target=go, daemon=True); t.start(); known or t.join(.8)        # the first time nothing is known yet
    return [{'key': 'project:' + d, 'name': named_.get(d) or named(d), 'note': 'Project' + (f', in {named(os.path.dirname(d))}' if os.path.dirname(d) != H else ''), 'others': ['project', 'code'], 'at': d + '#'} for d in dict.fromkeys([*f.values(), *known]) if os.path.isdir(d)]
def rows(words, front, more):
    if m := re.fullmatch(r'(?i)(?:get|clone|git clone)\s+(?:https://github\.com/|git@github\.com:)?(\w[\w.-]*/[\w.-]+?)(?:\.git)?/?', words.strip()): return [{'key': 'get:' + m[1], 'name': 'Get ' + m[1], 'note': 'From GitHub into Flares. Nothing in it is started', 'at': f'{FLARES}/{m[1].split("/")[1]}#', 'word': 'get', 'ids': [m[1]]}]
    if m := re.fullmatch(r'(?i)new project\s+(.+)', words.strip()): return [{'key': 'new-project', 'name': 'New project ' + nice(m[1]), 'note': 'A folder in Flares, with a history', 'at': FLARES + '/x#', 'word': 'create', 'ids': [m[1]]}]
    return []


# ---- words

MINE = set('push public online follow unfollow sign-in get create mend'.split())        # only the person's own hand. The others may come from Astrid too
def words(at, ids):
    P, what, _ = split(at); s, own, r = state(P), rules(P), tested(P); l, R = [], s['R']; o, place = where(s['url']) if s['url'] else ('', '')
    def w(key, name, note='', **k): l.append({'key': key, 'name': name, 'note': note, 'word': key, 'at': P + '#', 'ids': [], **k})
    def to(key, name, note, at): l.append({'key': key, 'name': name, 'note': note, 'at': at})
    c = command(P)
    if len(ids) == 1 and ids[0][:1] == '[' and what == '': w('tick', 'This is done', nice(ids[0].partition(' ')[2]), ids=ids[:1])
    if what in ('', 'files') and (n := [i[1:] for i in ids if i[:1] in ('=', '<')]): import files; l += files.handed(nice(os.path.basename(n[0])) if len(n) == 1 else f'{len(n)} chosen')
    if R and cut(R): w('mend', 'Put everything back', 'As it was before')
    if c: w('test', 'Run the tests', c)
    w('keep-test', 'Other test command …', 'Now ' + c if c else 'None yet')
    if not R: w('keep', 'Keep its history', 'With git, on this computer')
    else:
        if s['changed'] or s['ahead']: to('changes', 'Changes', few([os.path.basename(nice(x['path'])) for x in s['changed']]) or f'{some(s["ahead"], "commit")} to push', P + '#changes')
        if s['remote']: w('push', 'Push', f'{some(s["ahead"], "commit")} to {place}' if s['ahead'] else f'To {place}'); w('pull', 'Get what is new', f'From {place}')
        to('commits', 'Commits', some(s['commits'], 'commit'), P + '#commits'); w('branch', 'New branch …', f'From {s["branch"]}' if s['branch'] else ''); w('switch', 'Go to branch …', others := few([b for b in s['branches'] if b != s['branch']])); others and w('merge', 'Bring in branch …', others)
        if what == 'changes' and 0 < len(ids) < 50: w('only', 'Commit only this' if len(ids) == 1 else f'Commit only these {len(ids)}', 'The rest stays as it is', ids=list(ids), at=at)
        if what == 'branches' and len(ids) == 1 and ids[0] != s['branch']: w('merge-this', f'Bring {nice(ids[0])} in here', f'Into {s["branch"]}', ids=ids[:1], word='merge')
        if not s['remote']: w('online', 'Put it on GitHub', 'Only you can see it')
        elif o and visible(o, P + '#') != 'public': w('public', 'Make it public', 'Asks first, and says what everybody will read')
    login() or w('sign-in', 'Sign in to GitHub', 'In Firefox')
    if own[0]: follows = recall('trusts', P, {}).get('rules') == own[1]; w('unfollow' if follows else 'follow', 'Do not follow them' if follows else 'Follow them', f'What {few([os.path.basename(f) for f in own[0]])} tells Astrid')
    to('files', 'Show in Files', '', P); return l
def follow(P):
    l, h = rules(P)
    if not l: raise No('It brings no instructions')
    text = [x for x in (flat(x) for f in l for x in peek(f).split('\n')) if x]
    def yes(): trust(P, rules=h); return {'says': f'Astrid follows them in {named(P)}, as long as they stay as they are'}
    return {'ask': {'words': f'Shall Astrid follow what {named(P)} tells her?', 'lines': [*(x if len(x) < 280 else x[:240] + f' … and {len(x) - 240} more letters' for x in text[:10]), *([f'… and {len(text) - 10} more lines. Enter on the row shows them all'] if len(text) > 10 else [])], 'hard': True, 'then': yes}}
def rowed(ids, l): return [r['id'] for r in l if r.get('kind') != 'diff' and ids.words.casefold() in r['text'].casefold()] if hasattr(ids, 'words') else list(ids)
def each(f, l):
    """Does this to all of them or to none, and gives the way back."""
    out = []
    try:
        for x in l: out.append(f(*x))
    except Exception:
        for u in reversed(out): back(u)
        raise
    return {'do': 'all', 'l': out[::-1]}
def undone(P, ids):
    """Parts of what changed go back to what the last commit has."""
    s = state(P); R = s['R']
    if at_work(P): raise No('Astrid works here. One moment')
    def do(n, h):
        if not h: return whole(R, n)
        with open(inside(R, n), 'rb') as o: before = lines(o.read())[max(0, h[0] - 1):h[0]]
        swap(R, n, h[0], h[2], h[1]); return {'do': 'part', 'R': R, 'n': n, 'at': h[0], **{k: [x.decode('latin-1') for x in y] for k, y in (('old', h[1]), ('new', h[2]), ('after', before))}}
    with lock[R]: l = meant(R, differs(P, s), ids); u = each(do, l[::-1])
    return {'says': (f'{nice(l[0][0])} is as it was' if not l[0][1] else 'As it was') if len(l) == 1 else f'{len(l)} parts are as they were', 'undo': u}
def paths(P, l):
    """Rows that are files, as paths."""
    l = [inside(top(P) or P, n) for n in l]
    if not all(map(os.path.lexists, l)): raise No('That is not there any more')
    return l
def binned(P, l):
    R = top(P) or P
    if at_work(P): raise No('Astrid works here. One moment')
    paths(P, l)
    return {'says': f'{nice(l[0]) if len(l) == 1 else some(len(l), "file")} went to the trash', 'undo': each(away, [(R, n) for n in l])}
def renamed(R, n, new):
    a, b = inside(R, n), inside(R, new); os.makedirs(os.path.dirname(b), exist_ok=True)
    try:
        with renaming(os.path.join(os.path.realpath(os.path.dirname(a)), os.path.basename(a)), os.path.realpath(b)): move(a, b)
    except FileExistsError: raise No(f'{nice(new)} is there already') from None
def rename(P, n, new):
    R = top(P) or P; new = new.strip().rstrip('/')
    if not new.strip('./'): raise No('It needs a name')
    if at_work(P): raise No('Astrid works here. One moment')
    new = os.path.normpath(new if '/' in new else os.path.join(os.path.dirname(n), new)); renamed(R, n, new); return {'says': f'It is called {nice(new)} now', 'undo': {'do': 'name', 'R': R, 'n': new, 'was': n}}
def tick(P, id):
    n, _, t = id[1:].partition(' '); n = int(n) if n.isdigit() else 0; f = tasks(P); l = lines(slurp(f'{P}/{f}')[0].encode('utf-8', 'surrogateescape')) if has(P, f) else []; old = l[n - 1] if 0 < n <= len(l) else b''
    if not re.match(rb'\s*[-*] \[ \] ', old) or t.encode() not in old: raise No('That is not there any more')
    new = old.replace(b'[ ]', b'[x]', 1); swap(P, f, n - 1, [old], [new]); return {'says': 'Done: ' + nice(t), 'undo': {'do': 'part', 'R': P, 'n': f, 'at': n - 1, 'old': [new.decode('latin-1')], 'new': [old.decode('latin-1')], 'after': []}}
def make(P, n):
    f = inside(P, n := n.strip().rstrip('/')); d = os.path.dirname(f)
    if os.path.lexists(f): raise No(f'{nice(n)} is there already')
    os.makedirs(d, exist_ok=True); open(f, 'x').close(); os.chmod(f, 0o644); drafts[P + '#new'] = ''; remember('typed', P + '#new', None); return {'to': f, 'undo': {'do': 'made', 'f': f}}
def word(at, name, ids, text, who):
    P, what, _ = split(at); one_ = ids[0] if len(ids) == 1 else ''
    if name in MINE and who != 'person': raise No('The person sends this. Say that it is ready' if name in ('push', 'online', 'public') else 'Only the person does that')
    if name == 'get': return get(one_)
    if name == 'create': return create(one_)
    if not os.path.isdir(P): raise No(f'{named(P)} is not there')
    if name == 'test': return test(P, who)
    if name == 'keep-test':
        c = flat(text) or flat(typed(P + '#test'))
        if not c: raise No('Type the command that runs them')
        if who != 'person': raise No('Only the person does that')
        remember('tests', P, c); drafts[P + '#test'] = ''; remember('typed', P + '#test', None); return {'says': f'The tests run with {c} now', **({'to': P + '#'} if what == 'test' else {})}
    if name == 'keep': return keep(P)
    if name == 'where':
        if not text.strip(): raise No('Put the cursor on a word first')
        return {'to': f'{P}#find:{urllib.parse.quote(text.strip()[:200], safe="")}'}
    if name == 'new': return {'to': P + '#new'}
    if name == 'make': return make(P, text or typed(P + '#new'))
    if name in ('open', 'switch') and what == 'branches' and one_: return switch(P, one_)
    if name == 'switch': return switch(P, text) if text.strip() else {'to': P + '#branches'}
    if name == 'branch':
        if not text.strip(): raise No('It needs a name')
        return switch(P, text, True)
    if name == 'tick' or name == 'delete' and what == '' and one_[:1] == '[': return tick(P, one_)
    if name == 'delete' and what == 'branches' and one_: return drop(P, one_)
    if name == 'delete' and what == 'changes': return undone(P, ids)
    own = [i[1:] for i in ids if i[:1] in ('=', '<')] if what in ('', 'files') else []        # rows that are files
    if name == 'delete' and own: return binned(P, own)
    import files
    if name in files.HANDS and own: return files.HANDS[name](paths(P, own), who)
    if name == 'rename' and len(own) == 1: return rename(P, own[0], text)
    if name == 'next': return failing(P, one_, bool(text))
    if name == 'merge': return merge(P, one_ or text)
    if name == 'take' and what == 'changes': t = peek(f'{gits(top(P))[0]}/{SENTENCE}').strip()[:2000]; write(at, 'sentence', t); return {'says': f'Ctrl+Enter commits all as "{flat(t)[:90]}"'}        # it may stand far below what is seen
    if name == 'put-back' and what == 'changes':
        if typed(at): raise No('What stands there is not hers')
        write(at, 'sentence', ''); return {'says': 'Her sentence is gone'}
    if name == 'commit': return commit(P, who, what)
    if name == 'only' and what == 'changes': return commit(P, who, what, ids)
    if name == 'follow': return follow(P)
    if name == 'unfollow': trust(P, rules=None); return {'says': 'Astrid does not follow them any more'}
    if name == 'sign-in': spawn('foot', '-T', 'Sign in to GitHub', BIN + '/git-key', 'sign-in'); return None
    if name in DOES: return DOES[name](P)
    raise No('That does nothing here')
DOES = {'push': push, 'online': online, 'public': public, 'pull': pull, 'mend': mend}
def back(u):
    k = u['do']
    if k == 'all': [back(x) for x in u['l']]; return {'says': 'There again'}
    if k == 'part': swap(u['R'], u['n'], u['at'], *([x.encode('latin-1') for x in u[y]] for y in ('old', 'new')), after=[x.encode('latin-1') for x in u['after']] if not u['old'] else None); return {'says': 'There again'}
    if k == 'whole':
        f = inside(u['R'], u['n']); u['made'] and os.path.lexists(f) and (os.unlink if os.path.islink(f) else trash)(f); u['gone'] and untrash(u['gone']); u['link'] and os.symlink(u['link'], f); return {'says': f'{nice(u["n"])} is there again' if u['gone'] or u['link'] else f'{nice(u["n"])} is gone again'}
    if k == 'name': renamed(u['R'], u['n'], u['was']); return {'says': f'It is called {nice(u["was"])} again'}
    if k == 'made':
        if os.path.getsize(u['f']): raise No('Something stands in it by now, so it stays')
        os.unlink(u['f']); return {'says': 'It is gone again'}
    P = u['P']; R = top(P); s = ready(P)
    with lock[R]:
        if k == 'ref': git(R, 'update-ref', u['ref'], u['sha'], ''); return {'says': 'There again'}
        if k == 'branch':
            if u['new'] and (s['oid'] != u['at'] or s['branch'] != u['new']): raise No('Something was committed there by now, so it stays')
            go_to(s, u['was'], says(R, 'rev-parse', u['was'] + '^{commit}').decode().strip(), *([u['was']] if u['was'] != u['at'] else ['--detach', u['was']]))
            u['new'] and git(R, 'branch', '-q', '-D', '--', u['new']); return {'says': f'You are in {nice(u["was"])}'}
        if s['oid'] != u['now']: raise No('There is another commit after it, so it stays')
        if k == 'came':
            with room(R, u['was']), moving(s, u['was']): git(R, 'reset', '-q', '--keep', u['was'])
            return {'says': 'All of it is as it was before'}
        if says(R, 'for-each-ref', '--count=1', '--contains', u['now'], 'refs/remotes'): raise No('It was pushed already, so it stays')
        if u['was']: git(R, 'reset', '-q', u['was'])
        else: git(R, 'update-ref', '-d', 'HEAD', u['now']); git(R, 'rm', '-r', '-q', '--cached', '--ignore-unmatch', '.')
    write(P + '#changes', 'sentence', u['text']); return {'says': 'The commit is gone, and all that was in it is here'}
def about(at, ids):
    """The obvious request to Astrid, and what she has to know for it."""
    P, what, _ = split(at); r = tested(P); at_ = f'The project {named(P)} in {P}.'
    if what == 'changes': return {'words': 'Write the sentence for this commit', 'name': 'Changes, ' + named(P), 'text': f'{at_} Look at what is not committed yet. Then write one plain sentence that says what changed into {gits(top(P))[0]}/{SENTENCE}. It stands in my sheet then, and I take it or write my own.'} if top(P) else None
    if (what == 'there' or what == '' and not (r and r['code'])) and top(P) and (s := state(P))['behind']: return {'words': 'Join what is new there with what is here', 'name': 'New commits, ' + named(P), 'text': f'{at_} In branch {s["branch"]}, {some(s["behind"], "commit")} of {s["up"]} are not here yet, and perhaps both changed the same lines. Join them with a rebase: keep what each side meant, and all that is not committed yet. Run the tests, and say what you decided where both had changed something. Do not push.'}
    if what == '' and r and r['code']: return {'words': 'Mend what fails', 'name': 'Tests, ' + named(P), 'text': '\n'.join([f'{at_} `{r["command"]}` says: {outcome(r)}.', *(f'{p}:{n}: {w}' for p, n, w in r['places'][:30])])}
