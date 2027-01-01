"""A stand-in for the keeper of pieces, for check-line.sh and check-answer.sh: pieces.sock and index.json as in pieces/DESIGN.md,
section 10. It keeps texts and checks nothing: a text with "dwn" in it is wrong. What came in stands in `got`"""
import json, os, re, socket, threading, time

got, listeners, texts, index, turns, figures, asks, shown = [], [], {}, {}, {}, {}, {}, set()
opens = lambda name: None      # what happens when a piece gets a window
state, server, busy = "", None, threading.RLock()

def send(c, o):
    try: c.sendall(json.dumps(o).encode() + b"\n")
    except OSError: pass
def tell(o):
    if "ask" in o: asks[o["ask"]["id"]] = o
    if "asked" in o: asks.pop(o["asked"]["id"], None)
    for c in list(listeners): send(c, o)
def save():
    with busy:
        os.makedirs(state, exist_ok=True); all = sorted(index.values(), key=lambda x: -x["at"])
        open(state + "/new", "w").write(json.dumps({"armed": bool(shown) or any(x["armed"] for x in all), "pieces": all})); os.replace(state + "/new", state + "/index.json")
def keep(name, text, why="", at=None, **more): texts[name] = text; index[name] = {"name": name, "why": why, "at": at or time.time(), "gone": False, "armed": "", "until": 0, **index.get(name, {}), **more}; save()
def merge(old, new):
    lines = {l.split(" = ")[0]: l for l in (old + "\n" + new).split("\n") if " = " in l}
    return "\n".join(lines.values()) + "\n"

def one(c, m):
    got.append({**m, "when": time.monotonic()}); do = m.get("do"); name = m.get("name")
    if do in ("draw", "open"): shown.add(name)      # a card on the screen may ask something, so the shell has to listen
    if do == "listen": listeners.append(c); [send(c, o) for o in asks.values()]
    elif do in ("yes", "no"): asks.pop(m["id"], None)
    elif do == "draw":
        if m["turn"] not in turns:
            title = re.search(r'^root = \w+\("([^"]*)"', m["text"], re.M)
            if m["kind"] == "change": turns[m["turn"]] = m["on"], texts[m["on"]]
            else:
                name, n = title[1], 2
                while name in index: name = f"{title[1]} {n}"; n += 1
                turns[m["turn"]] = name, ""
        name, before = turns[m["turn"]]; now = re.search(r'^root = \w+\("([^"]*)"', m["text"], re.M)
        if m["kind"] == "change" and now and now[1] != name and not m["open"]:       # it gets another name
            index[now[1]] = {**index.pop(name), "name": now[1]}; texts[now[1]] = texts.pop(name); tell({"renamed": {"name": name, "to": now[1]}}); name = now[1]; turns[m["turn"]] = name, before
        keep(name, merge(before, m["text"]), m["why"]); opens(name)
        faults = [[l.split(" = ")[0], "n has no dwn, it has down, up"] for l in texts[name].split("\n") if "dwn" in l]
        tell({"piece": {"name": name, "turn": m["turn"], "state": "growing" if m["open"] else "unfinished" if m.get("cut") else "faulty" if faults else "ready", "faults": faults if not m["open"] else []}})
    elif do == "act": keep(name, texts[name], armed="timer", until=int(time.time()) + 60 * m["typed"][m["at"]])
    elif do == "reading": time.sleep(.3); send(c, {"reading": figures.get(m["source"], {"silent": "It is not there", "at": time.time()})})
    elif do == "text": send(c, {"ok": True, "text": "# piece 1\n" + texts[name], "values": {}} if name in texts and not index[name]["gone"] else {"error": "There is no such piece"})
    elif do == "open": send(c, {"ok": True} if name in texts else {"error": "There is no such piece"}); name in texts and (save(), opens(name))
    elif do == "throw": keep(name, texts[name], gone=True); send(c, {"ok": True}); tell({"told": {"piece": name, "words": "is thrown away", "undo": True}})
    elif do in ("back", "undo"): keep(name, texts[name], gone=False); tell({"undone": {"name": name}}); send(c, {"ok": True, "words": "Put back"})

def serve(path, where):
    global state, server
    state = where; server = socket.socket(socket.AF_UNIX); server.bind(path); server.listen(64)
    def lines(c):
        try:
            for line in c.makefile(): one(c, json.loads(line))
        except OSError: pass
        if c in listeners: listeners.remove(c)
    def all():
        while True: threading.Thread(target=lines, args=(server.accept()[0],), daemon=True).start()
    threading.Thread(target=all, daemon=True).start()
def asked(*what): return [m for m in got if m.get("do") in what]
