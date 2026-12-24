#!/usr/bin/env python3
# Astrid grid image-to-ASCII service: GET /ascii?url=<img>&w=<cols> -> plain text ASCII art
import http.server, urllib.parse, urllib.request, io, sys, ssl
CTX = ssl._create_unverified_context()
from PIL import Image, ImageOps, ImageEnhance
CHARS = " .:-=+*#%@"
def convert(url, w=72):
    req = urllib.request.Request(url, headers={"User-Agent": "AstridOS/1.0 (phone ascii ui)"})
    data = urllib.request.urlopen(req, timeout=20, context=CTX).read()
    im = Image.open(io.BytesIO(data)).convert("L")
    w = max(24, min(120, w))
    h = max(8, int(im.height * w / im.width * 0.5))
    im = ImageOps.autocontrast(im.resize((w, h)))
    im = ImageEnhance.Contrast(im).enhance(1.25)
    px = im.load()
    rows = []
    for y in range(h):
        row = "".join(CHARS[min(len(CHARS) - 1, px[x, y] * len(CHARS) // 256)] for x in range(w))
        if row.strip(): rows.append(row.rstrip())
    return "\n".join(rows)
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == "/health":
            self.send_response(200); self.end_headers(); self.wfile.write(b"ok"); return
        if u.path == "/ascii":
            q = urllib.parse.parse_qs(u.query)
            url = q.get("url", [""])[0]; w = int(q.get("w", ["72"])[0])
            try:
                txt = convert(url, w).encode()
                self.send_response(200); self.send_header("Content-Type", "text/plain; charset=utf-8"); self.end_headers(); self.wfile.write(txt)
            except Exception as e:
                self.send_response(502); self.end_headers(); self.wfile.write(str(e).encode())
            return
        self.send_response(404); self.end_headers()
if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8770
    http.server.ThreadingHTTPServer(("0.0.0.0", port), H).serve_forever()
