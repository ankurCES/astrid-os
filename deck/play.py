"""Music and videos on the uConsole, worked with the arrow keys and the four buttons. Pages for station.py.
Music comes from YouTube Music Desktop App, which waits out of sight; videos from a Firefox window with nothing in it but the player; files from mpv. The first two are told what to do by the assistant's own tools (harness/bin/music and video).
Everywhere the same: left and right move in time, up and down change the volume, A plays and pauses."""
import importlib.machinery, importlib.util, os, queue, re, subprocess, threading, time
from pathlib import Path

import link
from kit import *

BIN = Path(os.environ.get('HARNESS_BIN', '/opt/astrid/harness/bin')); DEMO = os.environ.get('DECK_STATION') == 'demo'; MUSIC, FILM, MPV = 'youtube-music-desktop-app', 'astrid-video', 'astrid-mpv'
SOUNDS, FILMS = {'.mp3', '.ogg', '.opus', '.flac', '.m4a', '.aac', '.wav'}, {'.mp4', '.mkv', '.webm', '.mov', '.avi', '.m4v', '.mpg', '.ts'}
def tool(name): l = importlib.machinery.SourceFileLoader('astrid_' + name, str(BIN / name)); m = importlib.util.module_from_spec(importlib.util.spec_from_loader(l.name, l)); l.exec_module(m); return m


class Hand(threading.Thread):
    """Tells one of the two programs what to do, one order after the other. The line to it stays open, so that a key takes effect at once."""
    def __init__(self, name, told): super().__init__(daemon=True); self.what, self.told, self.q, self.line, self.m = name, told, queue.Queue(), None, None; self.start()
    def do(self, w, *a): self.q.put((w, a))
    def drop(self):
        try: self.line and self.line.s.close()
        except OSError: pass
        self.line = None
    def there(self): return self.m.page() not in ('', 'elsewhere') if self.what == 'music' else self.m.web.ready()
    def run(self):
        while True:
            w, a = self.q.get()
            try:
                self.m = self.m or tool(self.what); r = None
                if w == 'rest': self.drop(); continue
                if w == 'state' and not self.line and not self.there(): r = {}
                if self.line and r is None:
                    try: r = self.m.act(self.line, w, a)
                    except OSError: self.drop()
                if r is None: self.line = self.m.up(); r = self.m.act(self.line, w, a)
            except Exception as e: self.drop(); r = {} if w == 'state' else plain(str(e) or type(e).__name__)[:160]
            self.told(self.what, w, r)


class Play:
    tune, film, hands_, asked_, signing, loud_, sounding, calmed, warm, mine = {}, {}, {}, '', False, (0, 0), False, False, 0, {}
    def tell_player(self, name, w, *a):
        if DEMO: return
        if name not in self.hands_: self.hands_[name] = Hand(name, self.tuned.emit)
        self.hands_[name].do(w, *a)
    def told_player(self, name, w, r):
        """What came back: a list to choose from, how it stands, or what is wrong."""
        if w == self.asked_: self.asked_ = ''
        if name == 'video' and self.signing: return
        if isinstance(r, str): self.say_({'The person has to sign in first: music signin': 'Sign in first, in the window of YouTube Music', 'The person has to sign in first: video signin': 'Sign in to YouTube first'}.get(r, r)); return self.draw()
        if isinstance(r, list): self.page == dict(music='music', video='videos')[name] and not self.front and self.sub(self.tracks if name == 'music' else self.clips, self.wanted, r)
        else:
            if 'new' in r: self.mine = dict(signed=r.pop('signed'), new=r.pop('new'))  # only the videos say what is new; music says `signed` too, and keeps it
            r = r | dict(t=time.time()) if r else {}
            if name == 'music': self.tune = r
            else: self.film = r
        if self.page in ('music', 'videos') and not self.front: self.draw()
        self.barred.emit()
    def playing_tick(self):
        """Asks how it stands: often while you look at it, now and then otherwise."""
        near = self.kind == 'player' or self.page == 'music' and self.key_ == 'apps' and not self.front
        if self.ticks % (2 if near else 7) == 0 and ('music' not in self.hands_ or self.hands_['music'].q.empty()): self.tell_player('music', 'state')
        if self.front == FILM and not self.signing and self.ticks % 2 == 0 and self.film: self.tell_player('video', 'state')
    def look_for(self, name, title, w, *a): self.wanted, self.asked_ = title, w; self.tell_player(name, w, *a); self.say_('One moment' if self.tune or name != 'music' else 'Starting the music program. The first time takes a moment')
    def media(self, w):
        """The buttons of a headset, and `deck play`: they reach whatever plays."""
        if self.front == FILM: return self.tell_player('video', dict(next='seek', back='seek').get(w, 'pause'), *({'next': ['+30'], 'back': ['-10']}.get(w, [])))
        if self.front == MPV: return self.give('-k', dict(next='Right', back='Left').get(w, 'space'))
        if self.tune: self.tell_player('music', w if w in ('next', 'back') else 'pause')

    # --- how loud
    def louder(self, by): self.job('loud', lambda: run('wpctl', 'set-volume', '-l', '1', '@DEFAULT_AUDIO_SINK@', f'{abs(by)}%{"+" if by > 0 else "-"}'))
    def hearing(self):
        """Hears of every change of the volume, whichever key made it, and whether anything plays or listens."""
        streams = lambda: setattr(self, 'sounding', 'Corked: no' in run('pactl', 'list', 'sink-inputs') + run('pactl', 'list', 'source-outputs'))
        while True:
            streams()
            self.pressed.emit('loud ' + run('wpctl', 'get-volume', '@DEFAULT_AUDIO_SINK@').strip())
            try:
                with subprocess.Popen(['pactl', 'subscribe'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as p:
                    for l in p.stdout:
                        if ' on sink-input #' in l or ' on source-output #' in l: streams()
                        if ' on sink #' in l or ' on server' in l: self.pressed.emit('loud ' + run('wpctl', 'get-volume', '@DEFAULT_AUDIO_SINK@').strip())
            except OSError: pass
            time.sleep(5)
    def volume_(self): m = re.search(r'([\d.]+)( \[MUTED\])?', str(self.got.get('volume', ''))); return (min(1, float(m[1])), bool(m[2])) if m else (0, False)
    def sounded(self, t):
        old = self.got.get('volume'); self.got['volume'] = t
        if old and old != t: self.loud_ = (time.time() + 2, 1); self.barred.emit(); self.page == 'screen' and self.draw()

    # --- music
    def at_(self, n): return min(n['at'] + (time.time() - n['t'] if n.get('playing') else 0), n['long'] or 1e9) if n else 0
    def play_(self):
        n = self.tune; q = n.get('queue', []); i = next((k for k, r in enumerate(q) if r['now']), -1); v, off = self.volume_()
        return dict(title='An advertisement comes first' if n.get('ad') else n.get('title') or 'Nothing is playing', artist=('A skips it' if n.get('skip') else 'It cannot be skipped yet') if n.get('ad') else n.get('artist', ''), cover=n.get('cover', '') if str(n.get('cover', '')).startswith(('https://', 'file:')) else '', at=self.at_(n), long=n.get('long', 0), was=span(int(self.at_(n))), end=span(int(n.get('long', 0))), playing=bool(n.get('playing')), liked=bool(n.get('liked')), volume=0 if off else v, loud='Muted' if off else f'{v * 100:.0f}%', next=[dict(title=plain(r['title']), artist=plain(r['artist'])) for r in q[i + 1:i + 4]])
    def player(self): return ()  # its picture is Player.qml, its keys are below
    def controls(self): self.sub(self.player); self.draw(); self.turned.emit()
    def playing_key(self, k):
        n = self.tune
        if k in ('left', 'right') and n and not n.get('ad'): n.update(at=max(0, min(self.at_(n) + (10 if k == 'right' else -10), n['long'])), t=time.time()); self.tell_player('music', 'seek', round(n['at']))
        elif k in ('up', 'down'): self.louder(5 if k == 'up' else -5)
        elif k == 'ok' and n: self.tell_player('music', 'skip' if n.get('skip') else 'pause'); n.get('skip') or n.update(at=self.at_(n), t=time.time(), playing=not n.get('playing'))
        elif k == 'x' and n: self.tell_player('music', 'next')
        elif k == 'back': self.leave(); return self.turned.emit()
        elif k == 'y': return self.wonder(f'About the song “{plain(n.get("title", ""))}” by {plain(n.get("artist", ""))}: ')
        self.barred.emit()
    def p_music(self):
        n = self.tune; self.note_ = 'One moment' if self.asked_ else ''; self.px = ('Pause' if n.get('playing') else 'Play', lambda: self.tell_player('music', 'pause')) if n.get('title') else None
        if n.get('title'): yield R('now', n['title'], 'An advertisement comes first' if n.get('ad') else n['artist'], right=f'{span(int(self.at_(n)))} / {span(n["long"])}', tint=GOOD if n.get('playing') else GOLD, ok=self.controls, does='Controls', ask=f'About the song “{plain(n["title"])}”: ')
        yield R('find', 'Play something', 'A song, an artist, an album or a mood', tint=GOLD, ok=lambda: self.want('What do you want to hear?', lambda t: t.strip() and self.look_for('music', plain(t), 'find', plain(t))), does='Write')
        yield R('home', 'Suggestions', 'What is played a lot now' if not n.get('signed') else 'Picked for you', ok=lambda: self.look_for('music', 'Suggestions', 'home')); yield R('mine', 'Your playlists', 'From your account', ok=lambda: self.look_for('music', 'Your playlists', 'library')) if n.get('signed') else R('window', 'Sign in', 'For your playlists. Once, B when you are done', ok=self.join_music)
        q = n.get('queue', []); i = next((k for k, r in enumerate(q) if r['now']), -1)
        if n.get('title'): yield R('like', 'You like this song' if n.get('liked') else 'Like this song', 'Kept in your account' if n.get('signed') else 'It needs you signed in', kind='switch', on=bool(n.get('liked')), ok=lambda: self.tell_player('music', 'like'), does='Change')
        if q[i + 1:]: yield head('Up next')
        for k, r in enumerate(q[i + 1:i + 26], i + 2): yield R(f'q {k}', r['title'], r['artist'], right=r['long'], ok=lambda k=k: self.tell_player('music', 'queue', k), does='Play')
        yield from self.shelf('music', SOUNDS)
        if n: yield head('The program'); n.get('signed') and (yield R('window', 'The whole program', 'YouTube Music, with everything it has', ok=self.whole)); yield R('quit', 'Close it', 'It keeps about 1 GB of memory while it is open', ok=lambda: (run(str(BIN / 'music'), 'quit'), setattr(self, 'tune', {})), does='Close')
        yield say('Music goes on when you leave this page. B takes you back, and the button of your headset pauses it.')
    def whole(self): self.window(MUSIC, 'music', 'show'); self.job('front', lambda: (time.sleep(1.5), run(str(BIN / 'music'), 'front')))
    def join_music(self): self.say_('One moment'); self.job('signin', lambda: run(str(BIN / 'music'), 'signin', wait=100), lambda _: self.whole())
    def tracks(self, title, l):
        self.title_, self.note_, under = title, 'One moment' if self.asked_ else '', ''
        for i, r in enumerate(l):
            if r['under'] and r['under'] != under: under = r['under']; yield head(plain(under))
            hear = lambda r=r: (self.tell_player('music', 'go', r['play']), self.controls()); go = (lambda r=r: self.look_for('music', plain(r['title']), 'open', r['open'])) if r['open'] else hear
            yield R(f'{i} {r["title"]}', plain(r['title']), plain(r['about']), tint=GOLD if r['open'] else WIFI, ok=go, does='Open' if r['open'] else 'Play', x=('Play all of it', hear) if r['open'] and r['play'] else None)
        if not l: yield say('Nothing found.')

    # --- videos
    def p_videos(self):
        if time.time() - self.warm > 900 and not (DEMO or self.signing or self.front): self.warm, self.asked_ = time.time(), 'warm'; self.tell_player('video', 'warm')  # the window opens out of sight while you choose, and says what is new
        f, mine = self.film, self.mine; self.note_ = 'One moment' if self.asked_ else ''
        if f.get('title'): yield R('now', f['title'], f.get('artist', ''), right=f'{span(f["at"])} / {span(f["long"])}', tint=GOLD, ok=lambda: self.watch(None), does='Go on', x=('Close', lambda: (self.tell_player('video', 'rest'), run(str(BIN / 'video'), 'quit'), setattr(self, 'film', {}))))
        yield R('find', 'Find a video', 'On YouTube', tint=GOLD, ok=lambda: self.want('What do you want to see?', lambda t: t.strip() and self.look_for('video', plain(t), 'find', plain(t))), does='Write')
        for k, t, s in (('later', 'Watch later', 'Your list'), ('history', 'History', 'What you have seen')) if mine.get('signed') else (): yield R(k, t, s, ok=lambda k=k, t=t: self.look_for('video', t, 'feed', k))
        if not mine.get('signed'): self.asked_ == 'warm' or (yield R('signin', 'Sign in to YouTube', 'Once. Then your subscriptions, your list and your history are here. B when you are done', ok=self.sign_in))
        elif mine['new']: yield head('New from the channels you follow'); yield from map(self.film_row, mine['new'])
        yield from self.shelf('films', FILMS)
        if mine.get('signed'): yield head('Your account'); yield R('signin', 'Signed in to YouTube', 'Its own page, to sign out or change the account', tint=GOOD, ok=self.sign_in)
        yield say('In a video: left and right move in time, up and down change the volume, A plays and pauses, X fills the screen.')
    def clips(self, title, l):
        self.title_, self.note_ = title, 'One moment' if self.asked_ else ''
        yield from map(self.film_row, l)
        if not l: yield say('Nothing found.')
    def film_row(self, r): return R(r['id'], plain(r['title']), ', '.join(filter(None, (plain(r['by']), plain(r['about'])))), right=r['long'], tint=WIFI, ok=lambda r=r: self.watch(r['id']), does='Play', ask=f'About the video “{plain(r["title"])}” by {plain(r["by"])} (youtube.com/watch?v={r["id"]}): ')
    def watch(self, id):
        self.signing = False; self.tune.get('playing') and self.tell_player('music', 'pause'); self.window(FILM, 'true'); self.tell_player('video', *(('open', id) if id else ('pause',)))
    def sign_in(self): self.signing, self.warm, self.mine = True, 0, {}; self.film = {}; self.tell_player('video', 'rest'); self.say_('One moment'); self.job('signin', lambda: run(str(BIN / 'video'), 'quit', wait=20), lambda _: self.window(FILM, 'video', 'signin'))
    def shelf(self, name, kinds):
        """Files on this device and on USB drives."""
        if (l := self.got.get('files ' + name)) is None: self.job('files ' + name, lambda: self.on_shelf(kinds)); return
        if l: yield head('On this device')
        for p in l if isinstance(l, list) else []: yield R(p, Path(p).stem, str(Path(p).parent).replace(str(Path.home()), 'Home'), ok=lambda p=p: self.window(MPV, 'mpv', '--wayland-app-id=' + MPV, '--force-window', '--hwdec=auto-safe', '--profile=fast', '--save-position-on-quit', '--no-input-default-bindings', '--input-conf=/opt/astrid/web/mpv.conf', '--script-opts=osc-boxalpha=200', '--', p), does='Play')
    @staticmethod
    def on_shelf(kinds):
        out = []
        for d in (*(Path.home() / x for x in ('Music', 'Videos', 'Downloads')), Path('/media')):
            for at, dirs, files in os.walk(d):
                if len(Path(at).relative_to(d).parts) > 4: dirs.clear()
                out += [os.path.join(at, f) for f in files if Path(f).suffix.lower() in kinds and not f.startswith('.')]
        return sorted(out, key=lambda p: Path(p).name.lower())[:150]
    filming = property(lambda s: s.front == MPV or s.front == FILM and not s.signing)
    def film_key(self, k):
        """The arrow keys go straight to the player; these do not."""
        if k == 'x': subprocess.Popen(['swaymsg', '-q', '--', f'[app_id="^{self.front}$"] fullscreen toggle'])
        elif self.front == MPV: self.give('-k', 'space')
        else: self.tell_player('video', 'skip' if self.film.get('skip') else 'pause')
    def left_film(self, was):
        """A video waits when you leave it; a file remembers where it was."""
        if was == FILM: self.signing or self.tell_player('video', 'hush'); self.tell_player('video', 'rest'); self.signing = False
        elif was == MPV: subprocess.Popen(['swaymsg', '-q', '--', f'[app_id="^{MPV}$"] kill'])
