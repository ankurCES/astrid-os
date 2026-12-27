"""Checks serve.py against a pretend model: what runs at once, what is asked about, a no, a stop, the free mode, an earlier chat, and that the key shows up nowhere.  FREEHAND=<folder above freehand/> python3 check.py"""
import http.server, json, os, socket, sys, tempfile, threading, time
from pathlib import Path
T = Path(tempfile.mkdtemp()); KEY = 'k-' + 'e' * 30; os.environ.update(HARNESS_HOME=str(T / 'h'), HARNESS_RUN=str(T / 'r'), HARNESS_LAB=str(T / 'lab'), HARNESS_NOTES=str(T / 'n'), HARNESS_CAGE='off'); (T / 'n').mkdir(); (T / 'n/lab.md').write_text('The printer is at 10.0.0.9.'); (T / 'k').write_text(KEY)
sys.path.insert(0, str(Path(__file__).parent)); import serve  # noqa: E402
calls, seen = [], []  # what the pretend model answers next; what it was sent
def bash(where, command, **k): return dict(tool_calls=[dict(index=0, id=f'c{time.time_ns()}', type='function', function=dict(name='bash', arguments=json.dumps(dict(where=where, command=command, description='Does a thing', **k))))])
class Model(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        seen.append(json.loads(self.rfile.read(int(self.headers['content-length'])))); assert self.headers['authorization'] == 'Bearer ' + KEY
        d = calls.pop(0); self.send_response(200); self.send_header('content-type', 'text/event-stream'); self.end_headers()
        for x in [dict(choices=[dict(index=0, delta=d, finish_reason=None)]), dict(choices=[dict(index=0, delta={}, finish_reason='tool_calls' if 'tool_calls' in d else 'stop')], usage=dict(prompt_tokens=10, completion_tokens=5, total_tokens=15))]: self.wfile.write(f'data: {json.dumps(x)}\n\n'.encode())
        self.wfile.write(b'data: [DONE]\n\n')
web = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Model); threading.Thread(target=web.serve_forever, daemon=True).start(); desk = serve.Desk(); threading.Thread(target=serve.serve, args=(desk,), daemon=True).start(); time.sleep(.3)
c = socket.socket(socket.AF_UNIX); c.connect(str(T / 'r/ask')); lines = c.makefile('r'); rows, about, everything = [], {}, []
def pump():
    for l in lines:
        m = json.loads(l); everything.append(l)
        if 'rows' in m: rows[:] = m['rows']
        if 'about' in m: about.update(m['about'])
        if 'row' in m: rows[m['i']:m['i'] + 1] = [m['row']]
threading.Thread(target=pump, daemon=True).start()
def tell(**m): c.sendall((json.dumps(m) + '\n').encode())
def until(f, what):
    for _ in range(200):
        if f(): return
        time.sleep(.05)
    raise AssertionError(f'{what}: {about.get("state")} {rows[-3:]}')
def said(t): until(lambda: about['state'] == 'idle' and rows and rows[-1]['text'] == t, t)
say = lambda t, *a: (calls.extend(a), tell(do='say', text=t))

tell(do='say', text='hello'); until(lambda: rows and 'no key' in rows[-1]['text'], 'no key'); tell(do='set', url=f'http://127.0.0.1:{web.server_port}/v1', key=KEY, model='pretend'); until(lambda: about.get('model') == 'pretend', 'set')
say('look', bash('look', 'echo seen $(cat ../k)'), dict(content='All good.')); said('All good.'); assert [r['kind'] for r in rows[-3:]] == ['you', 'step', 'astrid'] and rows[-2]['state'] == 'done' and rows[-2]['out'] == 'seen (key)', rows
assert 'printer is at 10.0.0.9' in json.dumps(seen[0]) and 'transcript.json' in json.dumps(seen[0]); where = seen[0]['tools'][0]['function']['parameters']; assert 'where' in where['required'] and where['properties']['where']['enum'] == ['look', 'lab', 'desk', 'root']
say('change', bash('root', 'echo no > x'), dict(content='Left it.')); until(lambda: about['state'] == 'asking', 'asks'); assert not (T / 'lab/x').exists(); tell(do='answer', id='wrong', yes=True); time.sleep(.3); assert about['state'] == 'asking'; tell(do='answer', id=rows[-1]['ask'], yes=False, note='not today'); said('Left it.'); assert rows[-2]['state'] == 'no' and not (T / 'lab/x').exists() and 'not today' in json.dumps(seen[-1])
say('lab', bash('lab', 'echo a > a; exit 3'), bash('lab', 'echo b > b'), bash('root', 'true'), dict(content='Done.')); until(lambda: about['state'] == 'asking', 'lab'); tell(do='answer', id=rows[-1]['ask'], yes=True, chat=True); until(lambda: about['state'] == 'asking' and rows[-1]['where'] == 'root', 'root still asks'); assert (T / 'lab/b').exists() and rows[-3]['state'] == 'failed'; tell(do='answer', id=rows[-1]['ask'], yes=True); said('Done.')
say('long', bash('look', 'echo tick; sleep 30')); until(lambda: rows[-1].get('out', '').strip() == 'tick', 'shows what runs'); tell(do='stop'); said('Stopped.'); assert rows[-2]['state'] == 'stopped'
tell(do='set', freedom='free'); until(lambda: about['freedom'] == 'free', 'free'); say('go', bash('root', 'echo c > c'), bash('root', 'rm -rf c'), dict(content='Gone.')); until(lambda: about['state'] == 'asking', 'grave asks'); assert (T / 'lab/c').exists() and rows[-1]['grave']; tell(do='say', text='wait, keep it'); until(lambda: rows[-1]['kind'] == 'you', 'while busy'); tell(do='answer', id=rows[-2]['ask'], yes=False); said('Gone.'); assert 'wait, keep it' in json.dumps(seen[-1])
say('bad', bash('root', 'aireplay-ng -0 5 wlan0'), dict(content='No.')); said('No.'); assert 'only listens' in rows[-2]['out']
old = about['chat']; tell(do='new'); until(lambda: not rows, 'new'); tell(do='open', id=old); until(lambda: rows and rows[-1]['text'] == 'No.', 'open'); say('again', dict(content='Yes, again.')); said('Yes, again.'); assert 'wait, keep it' in json.dumps(seen[-1])
(T / 'lab/controls').mkdir(); (T / 'lab/controls/lamp.json').write_text(json.dumps(dict(name='Lamp', controls=[dict(name='On', run='echo lit')]))); got = lambda t: any(json.loads(l).get('pressed') == t for l in everything); tell(do='press', file='lamp.json', n=0, run='echo lit'); until(lambda: got('Done: lit'), 'a button'); tell(do='press', file='../lab/controls/lamp.json', n=0, run='echo other'); until(lambda: got('It has changed since. Look again'), 'another command')
tell(do='set', url='http://127.0.0.1:1/v1'); until(lambda: desk.set['key'] == '', 'key leaves with its address'); assert next(r for r in rows if r['kind'] == 'step')['out'] == 'seen (key)' and KEY not in json.dumps(seen) and (T / 'h/settings.json').stat().st_mode & 0o77 == 0
assert 'look' in serve.cage.__code__.co_consts; serve.CAGE = True; a = serve.cage('look', 'id', 'u', ['/t']); assert '--uid=look' in a and 'PrivateNetwork=yes' in a and '--uid=lab' in serve.cage('lab', 'id', 'u', ['/t']) and 'PrivateNetwork=yes' not in serve.cage('lab', 'id', 'u', ['/t']) and not any('uid' in x for x in serve.cage('root', 'id', 'u', ['/t']))
P = lambda c: bool(serve.PLAIN.match(c)); assert P('web open https://a.example/x?y=1') and P('desk type hello there') and P('music play night drive') and P('video pick 2') and P('deck media next') and serve.GRAVE.search('cat /astrid/deck/mail.json') and not any(map(P, ('deck mail read 3', 'deck mail draft {}', 'music quit; id', 'web look; id', 'desk start foot', 'desk type --terminal id', 'web open $(id)', 'webx look', 'deck open web && id', 'desk key a\nid')))  # what a yes for the chat covers on the screen
for c in ('gh repo delete a/b --yes', 'gh auth token', 'gh api -X DELETE /repos/a/b'): assert serve.GRAVE.search(c), c
assert not serve.GRAVE.search('gh issue list -R a/b')
print('the assistant works')
