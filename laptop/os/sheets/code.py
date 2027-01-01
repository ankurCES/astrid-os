"""A file of a project, or any other text: its language, what Astrid changed in it, what changed since the last commit and where a test fails. The clerk reads and writes it."""
import os
from clerk import No, gold, recall, remember
from actions import some
from project import BASE, H, RUNS, back, command, gits, named, nice, of, on, outcome, parts, tested, top
import files, project

NAMES = {w: k for l in '''Python: py pyi pyw; C: c h; C++: cc cpp cxx hh hpp hxx ino; Rust: rs; JavaScript: js mjs cjs; JavaScript React (JSX): jsx; TypeScript: ts mts cts; TypeScript React (TSX): tsx; HTML: html htm; CSS: css; SCSS: scss; Bash: sh bash bashrc bash_profile profile PKGBUILD; Zsh: zsh zshrc; Fish: fish
JSON: json; JSONC: jsonc; YAML: yaml yml clangd; TOML: toml Cargo.lock uv.lock; Markdown: ; SQL: sql; QML: qml; Go: go; Java: java; Kotlin: kt kts; Swift: swift; C#: cs; Scala: scala sbt; Dart: dart; Lua: lua; Ruby: rb Rakefile Gemfile; PHP (HTML): php; Perl: pl pm; R: r; Julia: jl; Elixir: ex exs; Haskell: hs; Zig: zig; Nim: nim; Vue: vue; XML: xml svg ui; INI Files: ini cfg conf editorconfig gitconfig desktop service timer socket
Diff: diff patch; LaTeX: tex sty; CMake: cmake CMakeLists.txt; Makefile: mk Makefile makefile GNUmakefile; Dockerfile: Dockerfile Containerfile; Protobuf: proto; GraphQL: graphql gql; Terraform: tf; Nix: nix; Verilog: v; SystemVerilog: sv; VHDL: vhd vhdl; GLSL: glsl vert frag comp; WGSL: wgsl; KDL: kdl; CSV: csv; Matlab: m; Git Ignore: gitignore dockerignore ignore; Meson: meson.build; Just: justfile; OpenSCAD: scad; Devicetree Source (DTS): dts dtsi; Tcl/Tk: tcl xdc; GNU Assembler: s asm
markdown: md markdown; plain: txt text log'''.replace('\n', '; ').split('; ') for k, _, l in [l.partition(': ')] for w in l.split()}
STARTS = {'python3': 'Python', 'python': 'Python', 'sh': 'Bash', 'bash': 'Bash', 'zsh': 'Zsh', 'node': 'JavaScript', 'ruby': 'Ruby', 'perl': 'Perl', 'fish': 'Fish'}
def kind(at, first):
    """The language, by the name of the file or by its first line. What nobody here knows the highlighter looks up by its ending."""
    n = os.path.basename(at); end = n.rpartition('.')[2] if '.' in n else ''
    k = len(n) > 5 and NAMES.get(n) or NAMES.get(end) or NAMES.get(end.lower())
    if not k and first[:2] == '#!': l = first[2:].split(); k = STARTS.get(os.path.basename((l[1:] if l and l[0].endswith('/env') else l or [''])[0] if l else ''))
    return k or (end if n[0] != '.' and end.isalnum() and len(end) < 12 else 'plain')
def begins(at):
    """How it begins, or None if it is no text."""
    try:
        with open(at, 'rb') as f: b = f.read(8192)
    except OSError: return None
    return None if b'\0' in b else b.split(b'\n')[0][:200].decode(errors='replace')
def TAKES(at): return 1.5 * (at[:1] == '/' and os.path.isfile(at) and begins(at) is not None)        # less than who knows a file better, more than who takes every file

def sheet(at):
    d, n = os.path.split(at); P = of(at); first = begins(at); size = os.stat(at)
    if first is None: raise No('This is no text')
    if size.st_size > 1 << 20: return {'run': ['foot', '-T', nice(n), 'less', '--', at]}
    k = kind(at, first); R = top(d); g = gold(at); r = tested(P) if P else {}; bad = [(m, w) for p, m, w in r['places'] if f'{P}/{p}' == at] if r and not r['on'] and r['code'] else []; marks = [[m, 'bad', nice(w)] for m, w in bad]
    hunks = [h for *_, l in parts(R, 'diff', BASE, '--', at[len(R) + 1:]) for h in l] if R and not g else []
    new, gone = sum(len(h[2]) for h in hunks), sum(len(h[1]) for h in hunks); marks += [[max(1, h[0] + bool(h[2])), 'good', f'{some(len(h[2]), "line")} here since the last commit' + f', {len(h[1]):,} gone' * bool(h[1]) if h[2] else f'{some(len(h[1]), "line")} gone here since the last commit'] for h in hunks]
    if g: says = f'Astrid changed {some(g, "line")} here'
    elif r.get('on'): says = 'The tests are running'
    elif bad: says = f'A test fails in line {bad[0][0]}: {nice(bad[0][1])}'
    elif r and r['at'] > size.st_mtime: says = outcome(r)
    elif new or gone: says = f'{some(max(new, gone), "line")} changed since the last commit'
    else: says = f'Saved {on(size.st_mtime)}'
    c = command(P) if P and not g else ''
    return {'road': [[named(P), P + '#'] if P else [named(d), d], [nice(n), at]], 'fact': {'plain': 'Text', 'markdown': 'Markdown'}.get(k) or (k if len(k) > 3 or k[0].isupper() else k.upper()), 'says': says, 'yes': 'test' if c else '', 'foot': [f'Ctrl+Enter runs `{c[:40]}`', *['Ctrl+S saves'] * (k not in ('plain', 'markdown')), 'Escape further'] if c else [],
            'body': {'file': at, 'kind': k, 'marks': marks, 'asked': k not in ('plain', 'markdown')}, 'reads': nice(n)}
def show(at, more):
    s = sheet(at)
    if (P := of(at)) and 'run' not in s: f = at[len(P) + 1:]; l = recall('last', P, []); l[:1] == [f] or remember('last', P, [f, *(x for x in l if x != f)][:12])
    return s
def for_astrid(at, more): return sheet(at)
def watch(at): P, R = of(at), top(os.path.dirname(at)); return [RUNS] * bool(P and os.path.isdir(RUNS)) + ([gits(R)[0]] if R else [])
def words(at, ids): P = of(at); return files.handed(nice(os.path.basename(at))) + (project.words(P + '#', []) if P else [])
def word(at, name, ids, text, who):
    if name in files.HANDS: return files.HANDS[name]([at], who)
    P = of(at) or os.path.dirname(at)
    if P == H or not of(at) and name != 'where': raise No('This file belongs to no project')
    return project.word(P + '#', name, [at[len(P) + 1:]] if name == 'next' else ids, text, who)
