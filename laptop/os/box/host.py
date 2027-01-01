"""The page of a piece and the window around it. bin/box starts it within the walls; it speaks with the keeper in JSON lines:
  keeper  {"name": NAME}  {"keep": the state it left}  {"page": the next part of it}  {"end": true}, and a page after that is a new one
          {"values": {NAME: VALUE}}  {"file": {"name", "data"}}  {"how": middle, rest or away}  {"foot": WORDS}  {"back": {"rows", "text"}}  {"loose": false} when it is saved  {"keep": true} asks for the state  {"quit": true}
  box     {"did": NAME}, right after the first canvas: {"picture": the next part of it}  {"kept": STATE}  {"loose": 1 when something was done in it that it does not keep, or ""}
          {"text": what the person copied}  {"odd": NAME of a picture that it can not show}  {"large": NAME of one that has too many points}  {"error": [LINE, WORDS]}  {"state": back, edit or closed}"""
import base64, html, json, os, secrets, signal, sys
from PyQt6.QtCore import Q_ARG, QBuffer, QByteArray, QEvent, QIODevice, QMetaObject, QObject, QSocketNotifier, QUrl
from PyQt6.QtGui import QGuiApplication, QImage, QImageReader, QSurfaceFormat
from PyQt6.QtQml import QQmlApplicationEngine
from PyQt6.QtQuick import QQuickWindow
from PyQt6.QtWebEngineCore import QWebEngineUrlRequestInterceptor, QWebEngineUrlScheme, QWebEngineUrlSchemeHandler
from PyQt6.QtWebEngineQuick import QQuickWebEngineProfile, QtWebEngineQuick

HERE, URL = os.path.dirname(os.path.abspath(__file__)), 'box://piece/'; HEAD = open(HERE + '/head.html').read()
CSP = b"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; media-src data: blob:; font-src data:; base-uri 'none'; form-action 'none'; frame-src 'none'"
s = QWebEngineUrlScheme(b'box'); s.setSyntax(s.Syntax.Host); s.setFlags(s.Flag.SecureScheme | s.Flag.CorsEnabled); s.registerScheme(s)
f = QSurfaceFormat(); f.setRedBufferSize(8); f.setGreenBufferSize(8); f.setBlueBufferSize(8); QSurfaceFormat.setDefaultFormat(f)        # or Mesa gives 16 bits for each point, and near-black is another black in every part
QtWebEngineQuick.initialize(); QQuickWindow.setDefaultAlphaBuffer(True); app = QGuiApplication(['astrid-piece']); app.setDesktopFileName('astrid-piece')
def say(**m):
    b = memoryview(json.dumps(m).encode() + b'\n')
    while b: b = b[os.write(1, b):]

MOST = 25_000_000        # points of a picture: with more of them the page would come to the limit of its memory
page, whole, kept, given, files, png = bytearray(), True, '', {}, {}, bytearray()
class Reading(QIODevice):
    """The page as far as it is written. It goes on until the end is there."""
    all = []
    def __init__(r): super().__init__(); r.at, r.of = 0, page; r.head = f'<!doctype html><html{" light" if root.property("light") else ""}{" glass" if root.property("glass") else ""}{f""" data-keep="{html.escape(kept)}" """ if kept else ""}>{HEAD}'.encode(); r.open(r.OpenModeFlag.ReadOnly); r.all[:] = [r]
    def rest(r): return len(r.head) + len(r.of) - r.at
    def isSequential(r): return True
    def bytesAvailable(r): return r.rest() + super().bytesAvailable()
    def atEnd(r): return r.over() and not r.rest()
    def over(r): return whole or r.of is not page
    def readData(r, n): b = bytes((r.head + r.of)[r.at:r.at + n]); r.at += len(b); return b if b or not r.over() else None
class Give(QWebEngineUrlSchemeHandler):
    def requestStarted(g, job):
        if job.requestUrl().toString() != URL or job.requestMethod() != b'GET': return job.fail(job.Error.UrlNotFound)
        job.setAdditionalResponseHeaders({QByteArray(b'Content-Security-Policy'): [QByteArray(CSP)]}); job.reply(b'text/html;charset=utf-8', Reading())
class Filter(QWebEngineUrlRequestInterceptor):
    def interceptRequest(f, i): i.requestUrl().toString().startswith((URL, 'data:', 'blob:box:')) or i.block(True)
profile, give, only = QQuickWebEngineProfile(), Give(), Filter(); profile.setOffTheRecord(True); profile.installUrlSchemeHandler(b'box', give); profile.setUrlRequestInterceptor(only)

def ask(f, *a): QMetaObject.invokeMethod(root, f, *(Q_ARG('QVariant', x) for x in a))
def grown():
    for r in Reading.all: r.readyRead.emit(); whole and r.readChannelFinished.emit()
def heard(m):
    global page, whole, kept
    (what, v), = m.items()
    if what == 'page':
        if whole: page, whole = bytearray(), False; ask('load')
        page += v.encode(); grown()
    elif what == 'end': whole = True; grown()
    elif what == 'keep' and v is not True: kept = v
    elif what == 'keep': ask('keep', None)
    elif what == 'values': given.update(v); ask('give', json.dumps(v))
    elif what == 'file':
        n, d, b = v['name'], v['data'], QBuffer(); b.setData(base64.b64decode(d)); s = QImageReader(b).size(); given.pop(n, None)
        if s.width() * s.height() > MOST: return say(large=n)
        files[n] = d; ask('file', n, d)
    elif what == 'quit': ask('leave')
    else: root.setProperty(what, v)
def told(what, v):
    global kept
    if what == 'ready':
        png.clear()
        ask('give', json.dumps(given))
        for n, d in files.items(): ask('file', n, d)
    elif what == 'picture': png.extend(base64.b64decode(v))
    elif what == 'did':        # the picture is drawn anew: what goes out is a picture and nothing else that came from the page
        i, b = QImage.fromData(png), QBuffer(); png.clear(); b.open(b.OpenModeFlag.ReadWrite); i.isNull() or i.save(b, 'PNG', 75); del i; b.seek(0)
        while d := b.read(786432): say(picture=base64.b64encode(d).decode())
        say(did=v)
    elif what == 'error': line, _, words = v.partition(' '); say(error=[max(0, int(line) - HEAD.count('\n')), words[:500]])
    elif what == 'stuck': os.kill(int(v), signal.SIGKILL)
    elif what == 'gone': say(state='closed') if v else None; os._exit(0)
    else:
        if what == 'kept': kept = v
        say(**{what: v})

class Seen(QObject):
    """A page that nobody saw for a while comes back black, and stays so until it paints something. So it is shown anew whenever the engine draws the window again."""
    was = True
    def eventFilter(s, _, e):
        if e.type() == QEvent.Type.Expose: is_ = root.isExposed(); is_ and not s.was and ask('seen'); s.was = is_
        return False
left = bytearray()
def read():
    b = os.read(0, 1 << 20)
    if not b: os._exit(0)        # the keeper is gone
    at = len(left); left.extend(b)
    while (i := left.find(b'\n', at)) >= 0: m = json.loads(left[:i]); del left[:i + 1]; at = 0; heard(m)
engine = QQmlApplicationEngine(); token = secrets.token_hex(16); engine.setInitialProperties({'prof': profile, 'token': token, 'script': open(HERE + '/page.js').read().replace('TOKEN', token), 'name': sys.argv[1], 'called': sys.argv[2:] == ['called'], 'wide': sys.argv[2:] == ['called']})
engine.load(QUrl.fromLocalFile(HERE + '/box.qml')); root, = engine.rootObjects(); root.said.connect(told); seen = Seen(); root.installEventFilter(seen)
note = QSocketNotifier(0, QSocketNotifier.Type.Read); note.activated.connect(read); app.exec(); os._exit(0)
