"""A stand-in for Astrid's core, for check-answer.sh: it takes the place of the modules astrid.daemon and astrid.client under the
real bin/pipe and plays runs as the real core sends them. The question decides which one."""
import itertools, json, os, threading, time

here = None                      # the client that is connected
down = threading.Event()         # set while there is no core
ring, seq, said, pending, answered = [], itertools.count(1), {}, {}, threading.Event()
state = {"mode": "auto", "yes": None, "stop": threading.Event(), "busy": "", "provider": "", "model": ""}
keys, own = {}, {}
if not os.environ.get("NO_MODEL"): keys["anthropic"] = "x"; state.update(provider="anthropic", model="claude-opus-5-5")
KNOWN = {"anthropic": ("Anthropic", "anthropic", "https://api.anthropic.com"), "openai": ("OpenAI", "openai_compat", "https://api.openai.com/v1"), "mistral": ("Mistral", "openai_compat", "https://api.mistral.ai/v1"), "local": ("Local (Ollama)", "openai_compat", "http://localhost:11434/v1")}
REPLY = """The disk is **62% full**, 360 GB are free. Most of it is in two folders:

| Folder | Size |
|---|---:|
| Videos | 210 GB |
| Pictures | 41 GB |

- `~/.cache` can go at any time
- more on [the Arch wiki](https://wiki.archlinux.org/title/File_systems)

```sh
du -sh ~/* | sort -h
```
Picture: ![x](TRAP/a.png) <img src="TRAP/b.png">""".replace("TRAP", os.environ.get("TRAP", "http://127.0.0.1:9"))

# What she wrote once when a tool was wanted. The question decides which one; "wrong" is put right in a turn of its own, "stubborn" is not
NET = """```piece
root = Card("What slows this network", [now, trend, who])
n = Source("net", {}, 1)
now = Row([down, up])
down = Stat("Down", n.down)
up = Stat("Up", n.up)
trend = Chart(p.rows, "name", "down", "bars", "thin")
p = Source("programs", {by: "net", top: 5}, 5)
who = Table(p.rows, ["name", "down", "up"], Do("program.end", {process: row.process}))
```
The programs that use it most stand below."""
PIECES = {"vanish": NET.replace("slows", "stops"), "call it traffic": '```change\nroot = Card("Traffic", [now, trend, who])\n```\nIt is called Traffic now.', "nine at once": "".join(f'```piece\nroot = Card("Number {i}", [t])\nt = Timer("Tea", 3)\n```\n' for i in range(9)), "slows": NET, "thicker": '```change\ntrend = Chart(p.rows, "name", "down", "bars", "thick")\n```\nThey are thicker now.', "wrong": NET.replace("slows", "loads").replace("n.down)", "n.dwn)"), "stubborn": NET.replace("slows", "holds up").replace("n.down)", "n.dwn)"),
          "[piece What loads this network]": '```change\ndown = Stat("Down", n.down)\n```', "[piece What holds up this network]": '```change\ndown = Stat("Down", n.dwn)\n```',
          "Go on": '```change\np = Source("programs", {by: "net", top: 5}, 5)\n```\nNow it is whole.', "nothing": "```piece\nThis network is slow.\n```\nI can not say more.", "two": '```piece\nroot = Card("Tea", [t])\nt = Timer("Tea", 3)\n```\nand\n```piece\nroot = Card("Tea", [t])\nt = Timer("Tea", 4)\n```'}

def running(): return None if down.is_set() else {"pid": 1}

def emit(name, **data):
    frame = {"event": name, "data": [data], "seq": next(seq) if name.startswith("chat:") else 0}
    if frame["seq"]: ring.append(frame)
    if name == "chat:done": ring.clear()
    if here and here.on_event: here.on_event(name, data, frame["seq"])

def step(sid, i, what, command, result, status="ok", lines=(), ask=False):
    args = json.dumps({"command": command, "description": what})
    emit("chat:tool", session=sid, tool="bash", args=args, id=str(i))
    if ask:
        pending[sid] = {"tool": "bash", "args": args, "destructive": True, "nonce": 7, "why": "This can send something to another computer: ssh"}; answered.clear()
        emit("chat:approve", session=sid, **pending[sid])
        while not answered.wait(.05) and not state["stop"].is_set(): pass
        pending.pop(sid); emit("chat:approve-resolved", session=sid)
        if state["stop"].is_set(): return
        if not state["yes"]: emit("chat:denied", session=sid, tool="bash", reason="the person said no", id=str(i)); return
    emit("astrid:output", session=sid, id=str(i), text=f"$ {command}\n")
    for l in lines: time.sleep(.12); emit("astrid:output", session=sid, id=str(i), text=l + "\n")
    emit("chat:result", session=sid, tool="bash", result=result, status=status, id=str(i))

def speak(sid, text, pause=.01):
    for i in range(0, len(text), 9):
        if state["stop"].is_set(): return
        emit("chat:delta", session=sid, text=text[i:i + 9]); time.sleep(pause)

def cut(seconds):
    down.set(); here.on_close(); time.sleep(seconds); down.clear()

def run(sid, text, origin=""):
    state["busy"] = sid; state["stop"].clear(); reason, error, reply = "done", "", ""
    emit("chat:user", session=sid, text=text, start="true", **{"from": origin})
    wanted = text.split("\n\n[")[0]; piece = next((v for k, v in PIECES.items() if k in wanted), "")
    if "recorded" in wanted:      # pieces/good/reply-*.jsonl, at the pace of a real model
        began = time.time()
        for x in map(json.loads, open(f"{os.environ['GOOD']}/reply-{wanted.split()[-1]}.jsonl")):
            d = x["data"][0]; time.sleep(max(0, began + x["at"] - time.time())); error = d.get("error", error)
            if x["event"] == "chat:delta": reply += d["text"]; emit("chat:delta", session=sid, text=d["text"])
        if error: reason = "error"
    elif piece:
        reply = piece
        if "halfway" in wanted: reply = piece[:piece.index("p = Source") + 9]
        if "cut" in wanted: at = piece.index("up = Stat") + 5; speak(sid, piece[:at]); threading.Thread(target=cut, args=(.4,)).start(); time.sleep(.2); speak(sid, piece[at:], .03)
        elif "vanish" in wanted: speak(sid, piece[:piece.index("up = Stat")]); ring.clear(); state["busy"] = ""; return cut(.3)
        else: speak(sid, reply); "linger" in wanted and state["stop"].wait(9)
    elif "disk" in text:
        reply = REPLY
        step(sid, 1, "Reads how full the disk is", "df -h /", "exit 0\n62%", lines=["Filesystem Size Used Avail Use%", "/dev/mapper/astrid 954G 594G 360G 62%"])
        step(sid, 2, "Adds up the folders in your home", "du -sh ~/*", "exit 0", lines=[f"{n} GB  folder {n}" for n in range(12)] if "slow" not in text else [f"{n} GB  folder {n}" for n in range(60)])
        speak(sid, REPLY); emit("astrid:changes", session=sid, files=[{"status": "A", "path": "disk.txt"}, {"status": "M", "path": "notes/house.md"}])
    elif "remove" in text:
        step(sid, 1, "Removes the old videos", "rm -rf ~/Videos/old\u202e && echo done", "exit 0", ask=True)
        if "both" in text: step(sid, 2, "Empties the bin " * 300, "rm -rf ~/bin\u061c", "exit 0", ask=True)
        reply = "They are gone." if state["yes"] else "I left them where they are."; speak(sid, reply)
    elif "key" in text: reason, error = "error", "the provider did not accept the API key (HTTP 401)"
    elif "silent" in text: state["stop"].wait(30)
    elif "cut" in text:
        speak(sid, "Before the cut. "); threading.Thread(target=cut, args=(.6,)).start(); time.sleep(.3)
        emit("chat:delta", session=sid, text="During the cut. "); time.sleep(2); emit("chat:delta", session=sid, text="After the cut."); reply = "Before the cut. During the cut. After the cut."
    elif "gone" in text: speak(sid, "Half a sen"); time.sleep(.5); ring.clear(); state["busy"] = ""; return cut(.3)
    elif "late" in text: speak(sid, "First answer."); time.sleep(.8); reply = "First answer."   # what is said meanwhile is lost, as in the real core
    elif "endless" in text: reply = "![a](http://a" * 3000 + "\n\nStill here."; emit("chat:delta", session=sid, text=reply)   # a line that a careless pattern reads for hours
    else: reply = "You said: " + text; speak(sid, reply)
    if state["stop"].is_set(): reason = "stopped"
    said.setdefault(sid, []).extend([{"role": "user", "content": text}, {"role": "assistant", "content": reply}])
    state["busy"] = ""
    if os.environ.get("SAID"): json.dump(said, open(os.environ["SAID"], "w"))      # so that a shell that starts again finds it
    emit("astrid:meter", session=sid, context=70000 if "long" in text else 9000)
    if error: emit("chat:error", session=sid, error=error)
    emit("chat:done", session=sid, reason=reason)

def providers():
    return [{"id": i, "name": n, "kind": k, "baseUrl": u, "hasKey": bool(keys.get(i)), "active": i == state["provider"], "usable": bool(keys.get(i)) or "localhost" in u} for i, (n, k, u) in {**KNOWN, **own}.items()]

def answer(m, a):
    if os.environ.get("CALLS"): print(json.dumps([m, *a]), file=open(os.environ["CALLS"], "a"))   # what the shell asks for, for the check
    if m == "SendMessage":
        if not state["busy"]: threading.Thread(target=run, args=a).start()
    elif m == "SendAutomated":
        if state["busy"]: raise ValueError("Home is busy with a turn")
        threading.Thread(target=run, args=(*a, "automation")).start()
    elif m == "SetSessionWorkspace": return a[1].endswith(("/Astrid", "/Flares/Budget", "/Flares/Shed")) and state["busy"] != a[0]
    elif m == "CancelRun": state["stop"].set()
    elif m == "AnswerApproval":
        if a[2] == 7: state["yes"] = a[1]; answered.set()
    elif m == "bridge.follow": return {"epoch": 1, "seq": ring[-1]["seq"] if ring else 0, "whole": True, "events": list(ring)}
    elif m == "LoadSession": return said.get(a[0], [])
    elif m == "GetSessions": return [{"id": s, "updated": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(time.time() - 3600 * os.path.exists(os.environ.get("CALLS", "") + ".old")))[:-2] + ":00"} for s in reversed(said)]
    elif m == "GetActiveRuns": return [state["busy"]] if state["busy"] else []
    elif m == "GetFleet": return {"runs": [{"session": state["busy"], "state": "running", "title": "", **({"approval": pending[state["busy"]]} if state["busy"] in pending else {})}] if state["busy"] else []}
    elif m == "GetChanges": return {"files": [{"path": "plan.md", "status": "M", "added": 1, "deleted": 0}], "patch": "+her line"} if os.path.exists(os.environ.get("CALLS", "") + ".changed") else {"files": [], "patch": ""}
    elif m == "DeleteSession": return said.pop(a[0], None) is not None
    elif m == "Undo": return {"label": "", "files": []}
    elif m == "GetMode": return state["mode"]
    elif m == "SetMode": state["mode"] = a[0]; return a[0]
    elif m == "GetProviders": return providers()
    elif m == "GetProviderCatalog": return [{"id": i, "name": n, "kind": k, "baseUrl": u} for i, (n, k, u) in KNOWN.items() if i != "local"]
    elif m == "GetModels": return [{"name": state["model"], "active": True}] if state["model"] else []
    elif m == "AddProvider":
        assert len(a) == 9; own[a[0]] = (a[1], a[2], a[3]); return ""
    elif m == "SetProviderKey": keys[a[0]] = a[1]; emit("astrid:settings"); return True
    elif m == "FetchModels":
        if keys.get(a[0]) == "wrong": return {"ok": False, "models": [], "error": "HTTP 401: invalid x-api-key"}
        return {"ok": True, "models": [f"model-{n}-{size}" for n in range(1, 8) for size in ("small", "large")], "error": ""}
    elif m == "SetActivity": state["provider"], state["model"] = a[1], a[2]; emit("astrid:settings"); return True
    return None

if os.path.exists(os.environ.get("SAID", "")): said.update(json.load(open(os.environ["SAID"])))
class Client:
    def __init__(self, **_):
        global here
        self.on_event = self.on_close = None; here = self
    def call(self, method, *args, timeout=0): return answer(method, args)
    def close(self): pass
    def send(self, method, args, done):
        def work():
            try: done(answer(method, args), "")
            except Exception as e: done(None, repr(e))
        threading.Thread(target=work).start()
