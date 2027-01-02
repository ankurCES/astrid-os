"""Draws a page frame by frame on the graphics chip, without a window on anybody's screen. bin/reel starts it: host.py '{"page": FILE, "times": ..., "to": "frames:DIR" | "film:FILE"}'. It answers in JSON lines."""
import atexit, json, os, re, shutil, subprocess, sys, tempfile, time
J = json.loads(sys.argv[1]); HERE = os.path.dirname(os.path.realpath(__file__)); PAGE = os.path.realpath(J['page']); HOME = os.path.dirname(PAGE); W, H = J.get('size') or (1920, 1080)
def say(**m): print(json.dumps(m), flush=True)
def chip():
    """The one that draws the desktop too, so that the big one goes on sleeping."""
    l = sorted(d for d in os.listdir('/dev/dri') if d.startswith('render')); who = {d: open(f'/sys/class/drm/{d}/device/vendor').read().strip() for d in l}
    return '/dev/dri/' + next((d for d in l if who[d] != '0x10de'), l[0])
T = tempfile.mkdtemp(prefix='reel-'); atexit.register(shutil.rmtree, T, True); CHIP = chip(); json.dump({'device': CHIP, 'headless': f'{W}x{H}', 'hwcursor': False}, open(f'{T}/screen', 'w'))
os.environ.update(QT_QPA_PLATFORM='eglfs', QT_QPA_EGLFS_INTEGRATION='eglfs_kms', QT_QPA_EGLFS_KMS_CONFIG=f'{T}/screen', QT_QPA_EGLFS_HIDECURSOR='1', QT_QPA_EGLFS_DISABLE_INPUT='1', QT_SCALE_FACTOR='1', QTWEBENGINE_CHROMIUM_FLAGS=f'--ignore-gpu-blocklist --render-node-override={CHIP} --disable-gpu-vsync --disable-frame-rate-limit --disable-gpu-watchdog --force-color-profile=srgb --max-active-webgl-contexts=4')
if open(f'/sys/class/drm/{os.path.basename(CHIP)}/device/vendor').read().strip() != '0x10de' and os.path.exists(m := '/usr/share/glvnd/egl_vendor.d/50_mesa.json'): os.environ.setdefault('__EGL_VENDOR_LIBRARY_FILENAMES', m)        # or asking for the chips wakes the big one
for k in 'WAYLAND_DISPLAY', 'DISPLAY': os.environ.pop(k, None)
from PyQt6.QtCore import Qt, Q_ARG, QBuffer, QEventLoop, QMetaObject, QObject, QUrl, QUrlQuery, pyqtSlot
from PyQt6.QtGui import QFont, QFontMetricsF, QGuiApplication, QImage, QPainterPath
from PyQt6.QtQml import QQmlApplicationEngine
from PyQt6.QtQuick import QQuickWindow
from PyQt6.QtWebEngineCore import QWebEngineUrlRequestInterceptor, QWebEngineUrlScheme, QWebEngineUrlSchemeHandler
from PyQt6.QtWebEngineQuick import QQuickWebEngineProfile, QtWebEngineQuick
s = QWebEngineUrlScheme(b'reel'); s.setSyntax(s.Syntax.Host); s.setFlags(s.Flag.SecureScheme | s.Flag.CorsEnabled | s.Flag.FetchApiAllowed); s.registerScheme(s)
QtWebEngineQuick.initialize(); app = QGuiApplication(['reel']); app.setQuitOnLastWindowClosed(False)

KIND = {'html': 'text/html', 'js': 'text/javascript', 'mjs': 'text/javascript', 'css': 'text/css', 'json': 'application/json', 'svg': 'image/svg+xml', 'png': 'image/png', 'jpg': 'image/jpeg', 'jpeg': 'image/jpeg', 'webp': 'image/webp', 'avif': 'image/avif', 'mp4': 'video/mp4', 'webm': 'video/webm', 'ttf': 'font/ttf', 'otf': 'font/otf', 'woff2': 'font/woff2', 'wasm': 'application/wasm', 'glb': 'model/gltf-binary'}
def light():
    """Blender's own pictures of real places (CC0), when it is there."""
    return next((f'/usr/share/blender/{v}/datafiles/studiolights/world' for v in sorted(os.listdir('/usr/share/blender'), reverse=True) if v[:1].isdigit()), '') if os.path.isdir('/usr/share/blender') else ''
def glyphs(q):
    """The outlines of letters in any font of this computer, 1 high, y up."""
    f = QFont(q.queryItemValue('font', QUrl.ComponentFormattingOption.FullyDecoded) or 'Schibsted Grotesk'); f.setPixelSize(1000); f.setWeight(QFont.Weight(int(q.queryItemValue('weight') or 700))); f.setHintingPreference(f.HintingPreference.PreferNoHinting); m = QFontMetricsF(f); t = q.queryItemValue('text', QUrl.ComponentFormattingOption.FullyDecoded); l = []
    for i, c in enumerate(t):
        p = QPainterPath(); p.addText(0, 0, f, c); e = [p.elementAt(n) for n in range(p.elementCount())]
        l.append({'c': c, 'x': (m.horizontalAdvance(t[:i + 1]) - m.horizontalAdvance(c)) / 1000, 'path': [[a.type.value, a.x / 1000, -a.y / 1000] for a in e]})
    return json.dumps({'letters': l, 'width': m.horizontalAdvance(t) / 1000, 'cap': m.capHeight() / 1000}).encode()
waits = []
class Give(QWebEngineUrlSchemeHandler):
    def requestStarted(g, job):
        u = job.requestUrl(); p = u.path(); root, name = (HERE, p[5:]) if p.startswith('/kit/') else (light(), p[7:]) if p.startswith('/light/') else (HOME, p[1:])
        if p == '/glyphs': b, kind = glyphs(QUrlQuery(u)), 'application/json'
        else:
            f = os.path.realpath(f'{root}/{name}')
            if not root or not f.startswith(os.path.realpath(root) + '/') or not os.path.isfile(f): say(odd=f'there is no file {p[1:]}'); return job.fail(job.Error.UrlNotFound)
            b, kind = open(f, 'rb').read(), KIND.get(f.rsplit('.', 1)[-1].lower(), 'application/octet-stream')
            if f == PAGE:        # the clock and the names of the kit come before everything of the page
                t = b.decode('utf-8-sig', 'replace'); film = re.search(r'<meta[^>]*name=["\']?film\b[^>]*>', t, re.I); head = f'{film[0] if film else ""}<script>{open(HERE + "/page.js").read()}</script><script type="importmap">{{"imports": {{"three": "/kit/three/three.module.js", "three/addons/": "/kit/three/addons/", "reel": "/kit/reel.js"}}}}</script><style>html,body{{margin:0;overflow:hidden}}body{{background:#000}}*{{caret-color:transparent}}</style>'
                t = re.sub(r'(<script\b(?![^>]*\bsrc\b)[^>]*\btype=["\']?module\b[^>]*>)(.*?)</script>', lambda m: waits.append(1) or f'{m[1]}{m[2]}\n;__reel.end()</script>', t, flags=re.I | re.S)
                d = re.match(r'\s*<!doctype[^>]*>', t, re.I); b = ((d[0] if d else '<!doctype html>') + '<meta charset="utf-8">' + head + t[d.end() if d else 0:]).encode()
        o = QBuffer(job); o.setData(b); o.open(QBuffer.OpenModeFlag.ReadOnly); job.reply(kind.encode() + (b';charset=utf-8' if kind.startswith('text') else b''), o)
class Only(QWebEngineUrlRequestInterceptor):
    def interceptRequest(o, i):
        u = i.requestUrl().toString()
        if not u.startswith(('reel://film/', 'data:', 'blob:reel:')): i.block(True); say(odd=f'the page wanted something from outside, which never comes into a film: {u[:120]}. Put it beside the page')
class Ear(QObject):
    got = []
    @pyqtSlot(str, int)
    def heard(e, t, level):
        if t.startswith('\x01'): e.got.append(json.loads(t[1:]))
        elif level > 0 or J.get('loud'): say(page=t[:600])
give, only, ear, profile = Give(), Only(), Ear(), QQuickWebEngineProfile(); profile.setOffTheRecord(True); profile.installUrlSchemeHandler(b'reel', give); profile.setUrlRequestInterceptor(only); engine = QQmlApplicationEngine(); engine.rootContext().setContextProperty('ear', ear); engine.rootContext().setContextProperty('calm', profile)
open(f'{T}/w.qml', 'w').write(f'''import QtQuick
import QtWebEngine
Window {{ id: w; width: {W}; height: {H}; visible: true; color: "black"; property alias at: v.url; property alias busy: v.loading
  function js(t) {{ v.runJavaScript(t) }}
  WebEngineView {{ id: v; width: {W}; height: {H}; zoomFactor: 1; backgroundColor: "black"; settings.showScrollBars: false; settings.playbackRequiresUserGesture: false
    profile: calm
    onJavaScriptConsoleMessage: (level, text) => ear.heard(text, level)
    onRenderProcessTerminated: (why, code) => ear.heard("\\u0001" + JSON.stringify({{ dead: "the page ended, most likely it needed too much memory" }}), 0) }} }}''')
engine.load(f'{T}/w.qml'); win = engine.rootObjects()[0]
def js(t): QMetaObject.invokeMethod(win, 'js', Q_ARG('QVariant', t))
def until(key, seconds, ask=None):
    end = time.monotonic() + seconds; soon = 0
    while time.monotonic() < end:
        if ask and time.monotonic() > soon: js(ask); soon = time.monotonic() + .05
        for m in ear.got[:]:
            ear.got.remove(m)
            if 'wrong' in m or 'dead' in m: say(wrong=m.get('wrong') or m['dead'])
            if 'dead' in m or 'wrong' in m and key == 'film': sys.exit(3)        # half a page makes no film
            if 'odd' in m: say(odd=m['odd'])
            if key in m: return m[key]
        app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents | QEventLoop.ProcessEventsFlag.WaitForMoreEvents, 4)
    say(wrong=f'the page did not answer for {seconds} seconds'); sys.exit(4)
def load():
    win.setProperty('at', QUrl('reel://film/' + os.path.basename(PAGE) + '?' + '&'.join(f'{k}={J[k]}' for k in ('samples', 'draft', 'fps', 'whole') if J.get(k))))
    # asked until the page itself is there: right after the line above the view may still say that nothing loads, and then the question went to an empty page
    return until('film', 90, f'window.__reel && document.readyState === "complete" && !window.__asked && (window.__asked = 1, __reel.ready({len(waits)}))')
n = 0
def one(t):
    """The picture of the page at t seconds."""
    global n
    n = n % 65000 + 1; js(f'__reel.at({t * 1000!r}, {n}, {1000 / film["fps"]!r})')
    if until('at', 120) < 0: sys.exit(5)
    end = time.monotonic() + 10
    while True:
        i = win.grabWindow(); c = i.pixelColor(W - 2, H - 1)
        if (c.red(), c.green(), c.blue()) == (n & 255, n >> 8 & 255, 90): break
        if time.monotonic() > end: say(wrong='the picture did not come to the screen'); sys.exit(6)
        app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 2)
    i = i.convertToFormat(QImage.Format.Format_RGB888)
    for y in H - 2, H - 1:        # where the mark was, the points above it
        for x in range(W - 4, W): i.setPixelColor(x, y, i.pixelColor(x, H - 3))
    return i

film = load(); say(film=film); fps = film['fps'] = J.get('fps') or film['fps']; a, b = (J.get('part') or [0, film['seconds']]); b = min(b, film['seconds'])
if 'times' in J: times = [min(max(0, t), film['seconds'] - .5 / fps) for t in J['times']]
elif 'sheet' in J: k = J['sheet']; times = [a + (b - a) * (i + .5) / k for i in range(k)]
else: times = [i / fps for i in range(round(a * fps), round(b * fps))]
blur = 1 if 'times' in J and 'whole' not in J or 'sheet' in J or J.get('draft') else int(film['blur']); how, to = J['to'].split(':', 1); pipe = None; began = time.time()
if how == 'film':
    pipe = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(fps), '-i', '-', '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p', '-c:v', 'libx264', '-preset', 'veryfast' if J.get('draft') else 'slow', '-crf', '24' if J.get('draft') else '18', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-movflags', '+faststart', to], stdin=subprocess.PIPE)
def raw(i): p = i.constBits(); p.setsize(i.sizeInBytes()); l = i.bytesPerLine(); return bytes(p) if l == W * 3 else b''.join(bytes(p[y * l:y * l + W * 3]) for y in range(H))
import numpy
LIGHT = ((numpy.arange(256) / 255) ** 2.2 * 65535 + .5).astype('u4'); BACK = ((numpy.arange(65536) / 65535) ** (1 / 2.2) * 255 + .5).astype('u1')
was = None
def seen(i):
    """In numbers what nobody watches: how bright, how much is pure white, how much moved since the one before."""
    global was
    s = i.scaled(96, 54).convertToFormat(QImage.Format.Format_RGB888); p = s.constBits(); p.setsize(s.sizeInBytes()); a = numpy.frombuffer(bytes(p), 'u1').reshape(54, s.bytesPerLine())[:, :288].astype('f4'); m = 99 if was is None else float(abs(a - was).mean()); was = a
    return dict(bright=round(float(a.mean()), 1), burnt=round(float((a.reshape(54, 96, 3).min(2) > 250).mean() * 100), 1), moved=round(m, 3))
for k, t in enumerate(times):
    if blur > 1:        # the shutter is open for half the time of a frame
        l = [raw(one(t + j / blur * .5 / fps)) for j in (0, blur - 1)]
        if l[0] == l[1]: i = QImage(l[0], W, H, W * 3, QImage.Format.Format_RGB888).copy()        # nothing moves
        else: m = sum(LIGHT[numpy.frombuffer(x, 'u1')] for x in l + [raw(one(t + j / blur * .5 / fps)) for j in range(1, blur - 1)]) // blur; i = QImage(BACK[m].tobytes(), W, H, W * 3, QImage.Format.Format_RGB888).copy()
    else: i = one(t)
    if J.get('wide', W) != W: i = i.scaledToWidth(J['wide'], Qt.TransformationMode.SmoothTransformation)
    if pipe: pipe.stdin.write(raw(i))
    elif not i.save(f := to.replace('%', f'{J["names"][k] if "names" in J else k + 1:04}'), 'PNG', 80): say(wrong=f'{f} could not be written'); sys.exit(7)
    say(done=k + 1, of=len(times), at=round(t, 3), seen=seen(i), spent=round(time.time() - began, 2))
if pipe: pipe.stdin.close(); sys.exit(pipe.wait()) if pipe.wait() else 0
shutil.rmtree(T, ignore_errors=True); say(ended=True); sys.stdout.flush(); os._exit(0)        # Chromium takes seconds to say goodbye
