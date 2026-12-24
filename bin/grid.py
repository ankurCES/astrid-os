#!/usr/bin/env python3
# Astrid grid client: talk to the phone arm over tailscale (TCP 7731).
import socket, sys, os, re
HOST = os.environ.get("PHONE_HOST", "vela-phone-1")
PORT = int(os.environ.get("PHONE_PORT", "7731"))
CONF = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "build", "rootfs", "etc", "vela", "arm.conf")
def token():
    try:
        for l in open(CONF):
            if l.startswith("token="): return l.strip().split("=", 1)[1]
    except Exception: pass
    return os.environ.get("ARM_TOKEN", "")
def send(line):
    s = socket.create_connection((HOST, PORT), timeout=120)
    tok = token()
    if tok: line = f"TOKEN {tok} {line}"
    s.sendall((line + "\n").encode())
    data = b""
    while not data.endswith(b"\n"):
        ch = s.recv(65536)
        if not ch: break
        data += ch
    s.close()
    return data.decode(errors="replace").strip()
def jfield(txt, key):
    m = re.search(r'"%s":"((?:[^"\\]|\\.)*)"' % key, txt)
    return bytes(m.group(1), "utf-8").decode("unicode_escape") if m else None
def main():
    if len(sys.argv) < 2:
        print("usage: grid.py ping|status|task <prompt>|say <text>|device <action> [value]|handoff <prompt>|astrid <text>"); sys.exit(1)
    cmd = sys.argv[1].lower(); rest = " ".join(sys.argv[2:])
    if cmd in ("ping", "status"):
        print(send(cmd.upper())); return
    if cmd in ("task", "ask"):
        out = send("TASK " + rest); r = jfield(out, "reply"); print(r if r is not None else out); return
    if cmd == "say":
        print(send("SAY " + rest)); return
    if cmd == "device":
        out = send("DEVICE " + rest); r = jfield(out, "result"); print(r if r is not None else out); return
    if cmd == "astrid":
        out = send("ASTRID " + rest); r = jfield(out, "reply"); print(r if r is not None else out); return
    if cmd == "handoff":
        out = send("HANDOFF " + rest); r = jfield(out, "reply"); print(r if r is not None else out); return
    print(send(cmd.upper() + " " + rest))
if __name__ == "__main__":
    main()
