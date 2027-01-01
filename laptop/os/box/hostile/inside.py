"""What somebody finds who broke out of the page and out of Chromium's own walls: check-box runs this in the place of host.py. Each line is a door, and "shut" or what stands behind it."""
import ctypes, glob, json, os, socket
found = {}
def door(name, f):
    try: got = f()
    except OSError as e: got = None
    found[name] = got or "shut"
def go(*a): s = socket.socket(); s.settimeout(1); s.connect(a); return "connected"
def write(path):
    with open(path, "a"): return "can be written"
libc = ctypes.CDLL(None, use_errno=True)
def call(n, *a): return "it works" if libc.syscall(n, *a) >= 0 or ctypes.get_errno() not in (1, 13, 38) else ""        # refused, or not there

door("home", lambda: glob.glob("/home/*") + [p for p in glob.glob(os.path.expanduser("~/.*")) if os.path.basename(p) not in (".", "..")]); door("accounts", lambda: open("/etc/passwd").read(20)); door("/run", lambda: os.listdir("/run")); door("programs", lambda: [p for p in os.listdir("/usr/bin") if not p.startswith("python3")])
door("network devices", lambda: [n for _, n in socket.if_nameindex() if n != "lo"]); door("this computer", lambda: go("127.0.0.1", 18765)); door("the other chip", lambda: glob.glob("/dev/nvidia*") + [n for n in glob.glob("/dev/dri/renderD*")[1:]])
door("other sockets", lambda: [l.split()[-1] for l in open("/proc/net/unix") if "@" in l]); door("other processes", lambda: [p for p in os.listdir("/proc") if p.isdigit() and int(p) > 2]); door("other programs' memory", lambda: call(310, os.getppid(), None, 0, None, 0, 0)); door("their traces", lambda: call(101, 16, os.getppid(), 0, 0))
door("libraries", lambda: write("/usr/lib/x")); door("itself", lambda: write(os.path.dirname(os.path.abspath(__file__)) + "/page.js")); door("bpf", lambda: call(321, 0, None, 0)); door("io_uring", lambda: call(425, 1, ctypes.create_string_buffer(120))); door("perf", lambda: call(298, None, 0, -1, -1, 0)); door("keyring", lambda: call(250, 0, -3, 0)); door("new disks", lambda: call(165, b"none", b"/tmp", b"tmpfs", 0, 0)); door("privileges", lambda: open("/proc/self/status").read().partition("CapEff:")[2].split()[0].strip("0"))
print(json.dumps(found), flush=True)
