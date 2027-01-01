#!/opt/astrid/core/bin/python
"""Is the laptop held awake exactly while Astrid works? A core and a pipe of their own, in a folder of their own, with a stand-in for the
model, and the real logind. Then idle-sleep with a stand-in for the battery and the lid. It disturbs nobody and never sleeps. Half a minute"""
import http.server, json, os, pathlib, shutil, signal, subprocess, sys, tempfile, threading, time

BIN = pathlib.Path(__file__).resolve().parent; T = pathlib.Path(tempfile.mkdtemp(prefix="awake-")); ran = []
env = dict(os.environ, HOME=str(T), FREYA_SKIP_KEYCHAIN="1", PATH=f"{T}/bin:{os.environ['PATH']}")
def write(name, text): p = T / name; p.parent.mkdir(exist_ok=True); p.write_text(text); p.chmod(0o755); return str(p)
def change(name, *pairs):   # a copy that does not take 20 minutes
    text = (BIN / name).read_text()
    for a, b in pairs: assert a in text, f"{a} is no longer in {name}"; text = text.replace(a, b)
    return write(name, text)

class Model(http.server.BaseHTTPRequestHandler):
    """The last line decides: "talk" speaks for 3 seconds, "run COMMAND" runs it, "silent" says nothing"""
    def do_POST(self):
        last = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["messages"][-1]
        text = last["content"] if isinstance(last["content"], str) else "\n".join(p.get("text", "") for p in last["content"])
        text = text.strip().split("\n")[-1]
        self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
        def say(delta, end=None): self.wfile.write(b"data: " + json.dumps({"choices": [{"index": 0, "delta": delta, "finish_reason": end}]}).encode() + b"\n\n"); self.wfile.flush()
        try:
            if last["role"] == "tool": say({"content": "That is done."}, "stop")
            elif text == "silent": time.sleep(60)
            elif text.startswith("run "): say({"tool_calls": [{"index": 0, "id": "c1", "type": "function", "function": {"name": "bash", "arguments": json.dumps({"command": text[4:], "description": "Waits"})}}]}, "tool_calls")
            else:
                for _ in range(15): say({"content": "word "}); time.sleep(.2)
                say({}, "stop")
            self.wfile.write(b"data: [DONE]\n\n")
        except OSError: pass
    log_message = lambda *_: None
model = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Model); model.daemon_threads = True; threading.Thread(target=model.serve_forever, daemon=True).start()

def start(*a, **k): ran.append(subprocess.Popen(a, env=env, **k)); return ran[-1]
def within(seconds, what, test):
    end = time.monotonic() + seconds
    while not (got := test()):
        if time.monotonic() > end: raise AssertionError(f"{what}: not within {seconds} s")
        time.sleep(.05)
    return got
def holds(p):   # what logind shows of this pipe
    def mine(pid):
        try: return int(pathlib.Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[1]) == p.pid
        except OSError: return False
    return [(r["what"], r["who"], r["why"], r["mode"]) for r in json.loads(subprocess.run(["systemd-inhibit", "--list", "--json=short"], capture_output=True, text=True).stdout or "[]") if mine(r["pid"])]
class Pipe:
    def __init__(self, path):
        self.p = start(sys.executable, path, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True); self.pid, self.last, self.said, self.up = self.p.pid, 0, {}, False
        threading.Thread(target=self.read, daemon=True).start()
    def read(self):
        for line in self.p.stdout:
            m = json.loads(line)
            if "up" in m: self.up = m["up"]
            if "id" in m: self.said[m["id"]] = m
    def ask(self, method, *args):
        self.last += 1; self.p.stdin.write(json.dumps({"id": self.last, "method": method, "args": args}) + "\n"); self.p.stdin.flush()
        m = within(15, method, lambda: self.said.get(self.last)); assert not m.get("error"), m; return m.get("result")
def core(): return start(sys.executable, "-m", "astrid.cli", "serve", "--stay", stdout=log, stderr=log)
def held(p, what): assert within(8, "held awake while " + what, lambda: holds(p)) == [("idle", "Astrid", "Working in a chat", "block-weak")], holds(p)   # "block" would keep the screen from locking
def free(p, what): within(3, "let go " + what, lambda: not holds(p))
def works(): return [r["state"] for r in pipe.ask("GetFleet")["runs"] if not r["endedAt"]]
def done(what): print("ok", what, flush=True)

log = open(T / "log", "w")
try:
    astrid = core(); pipe = Pipe(str(BIN / "pipe")); hasty = Pipe(change("pipe", ("awake = 1200", "awake = 2"), ("gone.wait(60)", "gone.wait(.3)")))
    within(20, "the core", lambda: pipe.up and hasty.up); assert not holds(pipe)
    assert not pipe.ask("AddProvider", "fake", "Fake", "openai_compat", f"http://127.0.0.1:{model.server_port}/v1", "", "", "", "", ""); pipe.ask("SetProviderKey", "fake", "x"); assert pipe.ask("SetActivity", "lead", "fake", "m"); pipe.ask("SetMode", "ask")

    # started from elsewhere: by the command, and by the clock
    r = start(sys.executable, "-m", "astrid.cli", "run", "talk", "--workdir", str(T), stdout=log, stderr=log); held(pipe, "'astrid run' is answered"); assert r.wait(20) == 0; free(pipe, "after it")
    chat = pipe.ask("CreateSession")["id"]; pipe.ask("Wake", chat, "talk", time.time() + 1, 0, "you"); held(pipe, "a scheduled chat works"); within(15, "its end", lambda: not works()); free(pipe, "after it"); done("held while a chat works, whoever started it")

    pipe.ask("SendMessage", chat, "run sleep 4"); ask = within(8, "her question", lambda: pipe.ask("GetPendingApproval", chat)); free(pipe, "while she waits for a yes")
    pipe.ask("AnswerApproval", chat, True, ask["nonce"]); held(pipe, "the command runs"); held(hasty, "the command runs"); time.sleep(2.5); assert works() and holds(hasty), "a silent command is work"
    within(10, "its end", lambda: not works()); free(pipe, "after the command"); done("a question to the person is no work, a silent command is")

    pipe.ask("SendMessage", chat, "silent"); held(pipe, "the model thinks"); time.sleep(2.5); free(hasty, "of a model that says nothing for too long"); assert works() == ["running"] and holds(pipe)
    late = Pipe(str(BIN / "pipe")); held(late, "a pipe that came later watches"); late.p.kill(); free(late, "when the pipe is killed")
    late = Pipe(str(BIN / "pipe")); held(late, "a pipe that came later watches"); late.p.stdin.close(); free(late, "when the shell is gone")
    astrid.kill(); free(pipe, "when the core is killed"); within(5, "the pipe says so", lambda: not pipe.up); done("lets go when the pipe, the shell or the core dies")

    # idle-sleep, with a real hold of the pipe
    astrid = core(); within(20, "the core again", lambda: pipe.up); pipe.ask("SetMode", "yolo"); slept = T / "slept"; battery = T / "BAT1/status"
    write("bin/systemctl", f'#!/bin/sh\necho "$@" >> {slept}\n'); write("lid", "false"); write("locked", "true")
    write("bin/busctl", f'#!/bin/sh\ncase $* in *LockedHint) echo b $(cat {T}/locked) ;; *) /usr/bin/busctl "$@" | sed "s/^b .*/b $(cat {T}/lid)/" ;; esac\n'); write("BAT1/status", "Discharging\n")
    nap = change("idle-sleep", ("/sys/class/power_supply", str(T)), ("sleep 60", "sleep .1"))
    # first the round ends that still saw what was before
    def sleeps(): time.sleep(.3); slept.unlink(missing_ok=True); time.sleep(.6); return slept.exists() and slept.read_text().split("\n")[0] == "suspend"
    nap = start(nap); assert sleeps(), "on battery it sleeps"
    pipe.ask("SendMessage", chat, "run sleep 9"); held(pipe, "the command runs"); assert not sleeps(), "awake while she works"
    write("BAT1/capacity", "10\n"); assert not sleeps(), "awake with 10 percent"; write("BAT1/capacity", "9\n"); assert sleeps(), "sleeps before the battery is empty"; write("BAT1/capacity", "80\n")
    write("lid", "true"); assert sleeps(), "with the lid closed it sleeps all the same"; write("BAT1/status", "Charging\n"); assert not sleeps(), "on the charger it goes on, also with the lid closed"
    write("lid", "false"); write("BAT1/status", "Discharging\n"); assert not sleeps() and works(); within(10, "its end", lambda: not works()); free(pipe, "after the command"); assert sleeps(), "sleeps once her work is done"
    write("locked", "false"); within(2, "its end when somebody is back", lambda: nap.poll() is not None)
    done("on battery it sleeps after her work, and with the lid closed or the battery low also while she works"); print("Awake while Astrid works")
except BaseException: print("".join(open(T / "log", errors="replace").readlines()[-20:]), file=sys.stderr); raise
finally:
    for p in reversed(ran): p.kill(); p.wait()
    shutil.rmtree(T, ignore_errors=True)
