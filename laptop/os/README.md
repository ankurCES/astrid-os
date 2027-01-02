# The desktop of Astrid OS

`install` puts it in place, `../update.sh` sends it to a laptop and runs that. `../pack` collects what it needs, also the window engine, which has to be built before: see [the field](../field/README.md).

**Engine and settings belong together.** Arch's niri refuses `etc/niri/config.kdl`, so `install` first tries whether the new engine runs on this laptop and reads it. If not, it says why and changes nothing. Then pacman puts the engine in place, and the settings follow. The state that pacman keeps before that has the old engine with the old settings, so `os-sys goback` brings back both. It is called "before: a new desktop"; the same desktop sent once more needs none. Who is signed in keeps the old engine and its settings until the next sign-in; `install` says so at its end, and `../update.sh` lets the Line say it at the laptop.

Since 26.12 the engine could send 10 bits a color to the screens. `etc/niri/config.kdl` and `etc/greetd/niri.kdl` switch that off (`disable-10bit-output`), as the screen can stay dark or white with it on computers with Intel and NVIDIA together. To try it for yourself, write `debug { disable-10bit-output false; }` into `~/.config/astrid/niri.kdl` and sign in again; if the screen stays dark, delete the line from a text console (Ctrl+Alt+F2). 26.04 refuses the word.

**No picture after a change?** The way back, with the keyboard alone:

1. Press Ctrl+Alt+F2. Type your user name, Enter, your password, Enter. Nothing may show while you do.
2. Type `systemctl reboot`, Enter. If the keyboard does nothing, hold the power button until the computer is off, then turn it on.
3. After an update nobody has to choose: if nobody could sign in after two starts, the third is the state from before, by itself (`root/try`). To start it at once, a list shows for 2 seconds: press Down, then Enter. "Astrid OS (before the last change)" starts only this once.
4. The desktop then says which state it is and how to stay there. Otherwise sign in, press Super+T, type `os-sys states`, then `os-sys goback NAME` with the name in the line "before: a new desktop". Hold Super+Y for one second.
5. Press Ctrl+C once, as an older desktop leaves that Y in the command line. Type `systemctl reboot`, Enter, and let it start by itself.

How the parts fit together. The [plan](../PLAN.md) says why, [the concept](../concept/index.html) shows how it should look.

| Folder | Goes to | Runs as |
| --- | --- | --- |
| `shell/` | `/usr/share/astrid/shell` | the person, `astrid-shell.service`: the Line, cards, notifications, permission questions |
| `door/` | `/usr/share/astrid/door` | `lock.qml` the person, `astrid-lock.service`; `greet.qml` the user `greeter`, before anyone signed in |
| `door/out/` | `/usr/share/astrid/door/out` | the way in from outside: `door.py` the user `astrid-door`, `astrid-door.service`; `eye.py` the person, `astrid-guest.service`, only while somebody looks; `page.html` in the browser of the phone |
| `bin/` | `/usr/lib/astrid` | the person; what Astrid calls by name is linked into `/usr/bin` |
| `root/` | `/usr/lib/astrid/root` | root, started on demand through `/run/astrid/root.sock`; `out` by a file in `/run/astrid/out` |
| `skills/` | `/usr/share/astrid/skills` | read by Astrid at the start of a chat. `~/Astrid/AGENTS.md` is a link to the one here; a file of the person's own in its place stays |
| `pieces/` | `/usr/share/astrid/pieces` | the person, `astrid-pieces.service`: the keeper of the cards. `shell/view.qml` draws them, `astrid-pieces-view.service` |
| `sheets/` | `/usr/share/astrid/sheets` | the person, `astrid-sheets.service`. sheets/ holds mail, files, notes, projects with their code, searches, programs and other machines in one kind of window. clerk.py is the helper, one Python file for each source, check-sheets and check-clerk try it all. `shell/sheets.qml` draws them, `astrid-sheets-view.service` |
| `mail/` | `/usr/share/astrid/mail` | the user `astrid-mail`, `astrid-mail.service`: the only one that knows the password of a mailbox. `mail/send` is what root starts after Super+Y |
| `world/` | `/usr/share/astrid/world` | the user `astrid-world`: where the person's own devices were and what they heard. `shell/world-view.qml` draws it, `astrid-world-view.service` |
| `web/` | `/usr/share/astrid/web` | our part of Firefox: the extension, and `host.py`, which Firefox starts as the person. `bin/web` speaks with it |
| `look/` | `/usr/share/astrid/look` | the day colors of the engine, its glass, and style files that give GTK and Qt programs our colors by day and by night. `bin/theme light\|dark` and `bin/theme glass on\|off` switch everything |
| `ears/`, `../out/ggml-base.en-q5_1.bin` | `/usr/share/astrid/ears` | what `bin/ears` hears with, and its licence. The rest of the folder tries `bin/ears` and `shell/Ears.qml` with recorded sentences and no microphone |
| `box/` | `/usr/share/astrid/box` | the person, one process tree for each piece with a page of its own, started by `bin/box`: no network, no files, its own limits. `box/hostile/` holds what tries to get out, `pieces/check-box` runs it |
| `skills/film/kit/` | `/usr/share/astrid/skills/film/kit` | draws films from web pages (HTML, CSS, three.js) without a window, on the small graphics chip; the command is `reel` |
| `blender/` | `/usr/share/astrid/blender` | inside each open Blender; `blend` speaks with it |
| `etc/` | `/etc` | settings, same paths below |
| `../field/` | the package `niri` | the person, `niri.service`: windows, keys, screens; and the user `greeter` |
| `units/system`, `units/user` | `/usr/lib/systemd/{system,user}` | |

What a person kept in the Screen card is in `~/.config/astrid/screen.kdl`; their own niri settings go into `~/.config/astrid/niri.kdl`. A mistake there would cost them the whole desktop, so `bin/own-settings` looks before each start: a file with one is called `.kdl.wrong` until it is right again, and a message says so.

**What was open comes back after signing in.** `bin/flares`, `astrid-flares.service`, listens to the window engine and keeps `~/.local/state/astrid/flares.json`, at most once a second. After signing in it gives the Flares their names and order back and puts an outline with the program's name at every home. It starts the programs of the last Flare, the middle first, and those of the others when somebody goes there. An outline is an ordinary window with nothing in it: Super and its number calls it, Enter or calling it tries again, Super+W forgets it. Terminals come back in their folder, without the command that ran in them. What only the program itself knows (pages, unsaved work, how far one had scrolled) is not brought back by this; Firefox brings its own pages back, also when signing out ended it before it was ready (`browser.sessionstore.max_resumed_crashes` in `etc/firefox`); it writes them down every 5 seconds, so what was opened or closed in the last moments before signing out can be as it was before. A film player is not kept, as it would come back without its film. The questions of the first day (`bin/astrid-first`) open after the outlines, at each sign-in until they are answered. A program that only runs inside of another one and has no entry of its own, like a script, is not kept. What starts by itself after signing in (`autostart`) waits until the outlines stand, goes into its own one, and is started like any other if it does not come within 20 seconds.

**Firefox** is started by `bin/firefox`, which stands before the real one as `/usr/local/bin/firefox`. By itself Firefox would put a page that somebody opens into the window it used last, wherever that is, and take the person there. So `flares firefox` first lets its old windows come home, and then the page opens in the Flare where one is: in the Firefox there, or in a new window.

If the desktop stops within a minute after signing in, the next time the outlines come but nothing is started by itself. Only if it stops again within ten seconds, so with nothing but outlines, it begins empty after that; the file from before is `flares.json.old` then. A file that can not be read goes there too. The Line says each of these.

Whoever reads that file learns the names of the Flares, which programs were open and where they stood, the folders of the terminals and the names of the cards. It holds no titles, pages, files, commands or times, only the person may read it, and private windows of the known browsers are left out. Where a program had several windows there is one byte made from each title, to tell them apart; it fits every 256th title. A Flare without a name is called after its first folder or program. "Start fresh once" in the Line begins empty the next time; "Start fresh always" turns all of this on or off, and while it is off nothing is kept and what was there is deleted: the word `fresh` in `~/.config/astrid/start`. `bin/check-flares` tries all of it.

Astrid's core is not here. It is built from its own repository and lives in `/opt/astrid`; `astrid.service` runs it as the person.

## Between the shell and the rest

**`$XDG_RUNTIME_DIR/astrid/line.sock`**, served by the shell. One command per line, one line of JSON back. `/usr/lib/astrid/line WORDS` sends one.

| Command | Does | Answer |
| --- | --- | --- |
| `toggle`, `close` | opens and closes the Line | `{"ok":true}` |
| `open TEXT` | opens it with this text in it | |
| `name` | a name for the present Flare: from afar it is typed below it, else in the Line. Super+F2 sends it, and from afar F2 | |
| `ask TEXT` | gives the text to Astrid, as if typed. Her own questions open the Line only if nobody is typing; otherwise the closed Line says them | |
| `card NAME` | opens a card: `wifi bluetooth sound screen power model zone keys` | |
| `tour` | shows the first steps from the beginning (`shell/Tour.qml`). They come by themselves until `~/.config/astrid/first-done` is there; `bin/astrid-first` is their step for Tailscale | |
| `show brightness` | shows the level for a moment. Volume is shown by itself | |
| `acting TEXT` | "Astrid is working in Firefox", for 3 seconds; repeat to keep it | |
| `reads WHAT` | "Astrid reads Mail: a list of 14", for 6 seconds, before every other sentence and over a fullscreen program. The clerk of the sheets and `web` send it before she gets a mail, a project, a page or a file that came from elsewhere; without an answer she gets nothing | |
| `about FILE` | opens the Line with a request written and chosen, and something that goes along with whatever is sent: `{"words","name","text"}` in `$XDG_RUNTIME_DIR/astrid/about-*.json`, read once and deleted | |
| `find WORDS` | opens the sheet with everything that has these words | |
| `project FOLDER` | goes to the Flare of this project, or makes it. Astrid has a chat of its own there and works in the folder | |
| `term` | a terminal in the folder of the present Flare, else in that of the sheet in front | |
| `world [ADDRESS]` | goes to the world, and there to `device/ID`, `place/N`, `day/2026-12-26`, `drive/N` or `photo/N` | |
| `offer ADDRESS` | the same address, with `world:` before it, as a row of the Line. It opens nothing: the person does. `world show` sends it for Astrid | |
| `mail`, `sheets` | a mailbox was connected or left; the clerk of the sheets has a question or was started. The shell then listens to them | |
| `say TEXT` | says it for some seconds, also over a fullscreen program. For the desktop's own sentences. Without a text it takes back the last one | |
| `point X Y WIDTH HEIGHT` | a gold frame over the window at this place, for 5 seconds. It takes no press. `desk show` sends it | |
| `stop` | stops what Astrid is doing, and ends hands free | |
| `free off` | ends hands free. No word turns it on, as it opens the microphone: only the person's own key does, and the engine tells the shell | |
| `state` | | `{"open":bool,"view":"hits\|answer\|card\|asks","text":"","hits":[["name","note"]],"card":"","chosen":n,"busy":bool,"mode":"ask\|auto\|plan\|yolo","pending":bool,"notes":n,"say":"the closed Line's sentence","names":["1 Terminal"],"naming":bool}` |

The keys Super+Space and Super+Esc send `toggle` and `stop`. Super+Shift+Space comes from the engine, as the event `HandsFree`. When the shell is there but gives no answer for 3 seconds it hangs, and `line` ends it; systemd starts it again.

**`$XDG_RUNTIME_DIR/astrid-used`**, written by the shell: "Microphone on", "Screen shared", or nothing. The lock screen shows it, since nobody sees the Line there. On an open screen the gold mark (the surface `astrid-mark`) stands there as long as somebody listens or watches, and the engine keeps that surface in front of all others.

**`/usr/lib/astrid/pipe`**: a child of the shell that speaks with the core. JSON lines. In: `{"id":1,"method":"GetMode","args":[]}`. Out: `{"id":1,"result":…}` or `{"id":1,"error":"…"}`, `{"event":"chat:delta","data":{…}|null,"seq":7}`, `{"up":true|false}`. While a chat works it also holds the laptop awake (`systemd-inhibit --list` shows it); `bin/idle-sleep` respects that, except with the lid closed or the battery low.

**`/usr/lib/astrid/uses`**: another child. It says who has the camera open, or a microphone without PipeWire, and who else is in this computer: `{"camera":["ffmpeg"],"microphone":[],"guests":[{"kind":"shell","id":"3","name":"studio-mac","thing":"","since":UNIX}],"visit":"studio-mac is signed in here"}` at each change, with `"lets":"Phone can get in since Tuesday"` for a week after a device was let in, after each unlocking on the first day and then after the first one of a day, `""` for a program it may not look into. The next part says more.

**`$XDG_RUNTIME_DIR/astrid/pieces.sock`**: cards, the small tools that Astrid writes. `astrid-pieces.socket` starts the keeper at the first word, and it ends a minute after nothing needs it. It reads, acts, asks and saves, and believes who speaks by the unit they run in. The words are in the [design](../pieces/DESIGN.md), section 10; `piece` is the command for them.

**`$XDG_RUNTIME_DIR/astrid/sheets.sock`**: the clerk of the sheets. `astrid-sheets.socket` starts it at the first word. The shell asks `{"do":"names"}` when the Line opens, `{"do":"words"}` for the sheet in front, `{"do":"rows","words":"…","front":FOLDER}` while one types, and listens with `{"do":"watch"}` for questions to the person: `{"ask":{"id","words","lines","hard","until"}}`, answered with `yes` or `no` on the same connection. A row is `{"key","name","note","others","at","word","ids"}`: Enter opens `at`, or gives `word` with `ids` to the sheet `at`; without both it is only a sentence. With `{"do":"hers","folder","on","files","patch"}` the shell tells where Astrid begins and ends to work, and what she wrote there: that stands in gold until the person takes it. `names`, `rows`, `words` and `folder` are answered to the shell alone, as what stands in them is made for the person; `{"do":"folder"}` gives `{"folder"}`, where a terminal belongs that is called over the sheet in front. `sheet` is the command for all this.

**`/usr/lib/astrid/rules FOLDER`**: whose rules Astrid follows in a project, looked up before each question there, as a pull can bring some. A project without its own gets a link to ours that git does not see. One with its own `AGENTS.md` or `CLAUDE.md` gives her no orders before the person said "Follow them" to exactly this text.

**`$XDG_RUNTIME_DIR/astrid/web.sock`**: Firefox, while it is open. The shell listens: `{"loaded":{"file","from"}}`, and `{"broken":…}` for a file that did not arrive whole.

**`/run/astrid/mail.sock`**: the mail service, group `wheel`. The shell listens: `{"new":{"id","who","subject","pile","code"}}`, of a mail with a code without its subject, `{"sent":{"draft","note"}}`, and `{"none":true}` when no mailbox is connected. Then it is left alone until `line mail`.

The Line says what comes from there once, for 6 seconds: never while a microphone, a camera or a shared screen is in use, a program fills the screen or nobody is there. Then it waits, and what waited is one sentence. `shell/check-finds.sh` tries all of this with stand-ins.

**`/usr/lib/astrid/ears NAMES`**: speech, English only. While Super+Space is held the engine says `talk` in its `FieldChanged`; `shell/Ears.qml` then starts one `ears`, which opens the microphone, finds the words on this computer with whisper.cpp and ends. Out: `{"on":true}`, `{"heard":"…","sure":n}` as one speaks, at last `{"said":"…"}` or `{"no":"why","words":"…"}`. In: `{"do":"stop"}` when the key goes up.

**Hands free** is the same `ears`, which goes on. Only Super+Shift+Space begins it: the engine sends `HandsFree` when a real key was pressed, and `line free` opens nothing. After `on` the shell sends `{"do":"stay"}`, and again with every word that is for Astrid. Then each sentence ends by itself after a second of silence with a `said` of its own, and a minute after the last `stay` it all ends, also when the shell hangs. While it is on the Line says so everywhere; a Line that a voice opened leaves the keyboard where it was until Super+Space; and the engine reads `etc/niri/free.kdl`, where Escape ends it wherever the keyboard is. It waits while somebody types there, and while a card is open that they opened. Her name comes first; while any program plays sound it is needed each time, and only the one sentence counts that begins with it.

What the system or the core asks is never answered by a voice: a question about the system ends hands free, and one of Astrid's stays with the key that answers it. A plain yes to Astrid stays in the Line. `Shut down`, `Sleep`, whatever closes or throws away something and what a sheet does with its things wait for Super+Space and Enter, since somebody else in the room may have said it. An order begins with "Astrid"; for 20 seconds after her name the next ones need none, counted from the name and not from the last order. In that time whatever is said in the room is taken for the person's: it goes to Astrid, and she acts on it as far as her mode lets her. Turn it off when others are there. In a quiet room it costs next to nothing; while people talk without a pause it takes about two cores of the processor (measured over ten minutes: 1.9 for a scene of a film, 2.4 for several voices at once). `ears/check-free` tries the shell's part, `ears/check-ears free` what `ears` itself does.

The model is not in the repository: `ggml-base.en-q5_1.bin` from huggingface.co/ggerganov/whisper.cpp belongs into `laptop/out`. Without it `../pack` says so, and the desktop is the same but for speech.

**`/run/astrid/root.sock`**: changes to the system. JSON lines, group `wheel`.

| In | Out |
| --- | --- |
| `{"do":"propose","action":"install","args":{"names":["blender"]}}` | `{"id":"a1b2","title":"Install Blender","lines":["extra/blender 5.1-2, 412 MB"],"command":"pacman -S …","until":UNIX}` or `{"error":"…"}`, with `"at":"https://…"` where the person can put it right; then on the same connection `{"id","state":"allowed\|refused\|expired"}`, `{"id","out":"one line"}` …, `{"id","done":true,"code":0,"note":"…"}` |
| `{"do":"watch"}` (the shell) | at once and at each change `{"pending":null}` or `{"pending":{"id","title","lines","command","until","held":0.0-1.0,"other":bool}}`; while it works `{"working":{"id","title","out":"last line"}}`, then `{"working":null,"result":{"title","code","note"}}` |
| `{"do":"refuse","id":"a1b2"}` | `{"ok":true}` |
| `{"do":"states"}` | `{"states":[{"name":"20261227-211500","when":UNIX,"why":"before: install blender","size":null}],"running":"now\|NAME"}` |

`other`: a keyboard is connected that can not say yes, over the air for example. The Line then says which one can. Errors carry `"nobody":true` when nobody at the screen could answer. A proposal with nothing to do is answered with `{"done":true,"code":0,"note"}` and has no id. `lines` has at most 12 entries.

The door of [the page](#from-your-phone) may only ask for `let-go`, everybody else is a member of `wheel`. Nothing on `root.sock` can allow anything. That takes **Super+Y held for one second on a real keyboard**, which the helper reads itself from the keyboard. Actions: `install remove update service hostname timezone keep goback`, `app` and `app-remove` for a program from Flathub, `let-again` after everybody was put out, `door`, `let-in`, `may`, `leave-open` and `let-go` for [the way in from outside](#from-your-phone), `send` for one letter, exactly as it was sealed, and `press` with `{"name","window"}` for one button that `desk` wants to press: the helper only asks, and desk presses after the yes. `os-sys` is the command for it.

## Updates, and what starts

**A new desktop comes with `os-sys update`.** `root/renew look` reads `astrid-desktop.txt` beside the latest release on GitHub: the version, the sum and the size of the file, and what is new in it. Only a text signed by a key in `root/signers` counts, a file already on the laptop, and only a version newer than `/usr/share/astrid/version`. The question for Super+Y says what is new. Then `renew put` fetches the file, compares its sum and runs the `install` in it, and the person's services start again. Without `root/signers` nobody is asked. `../release.sh` makes and signs such a release; it publishes nothing.

**A change that does not start takes itself back.** After each change `astrid-try.service` gives the main entry of the menu two tries as the computer goes down (`astrid+2.conf`), and the loader counts them. `astrid-came.service` waits up to two minutes for the sign-in. When it is there, the entry gets its plain name back; if not, the computer starts again, and after the second time the loader takes `astrid-before.conf`. From there a message offers to stay (`bin/own-settings`).

**Secure Boot** is `root/seal`, and `os-sys secure-boot` asks for it. The keys are made on this laptop and lie on its encrypted disk, in `/.snapshots/.secure`, outside of every state. What the menu starts is then one signed file for each entry, with kernel, first files and options in it, so nobody can add an option there. `seal` signs again after each kernel, state and desktop, but only files that this system made itself: `/boot` is not encrypted, and what somebody else put there stays unsigned. The security chip opens the disk only for the keys it knows; after they change it asks for the phrase once and learns them (`astrid-seal.service`).

`root/check-root.py` tries all three with stand-ins, `root/check-renew.sh` the signatures, and `START=1 ../test.sh` the whole way in a virtual machine.

## Who is here

`uses` counts four ways in: who is signed in over SSH, who uses a program on this computer over the network, a linked device that reads a chat, and a device that looks at the page of the next part. The closed Line names whoever is in, also over the lock screen, which reads the sentence from `$XDG_RUNTIME_DIR/astrid-visit`. It does not know a program that somebody left as a timer, as a service or running in tmux when they went. "Who is here" in the Line lists them, and those of the last 30 days. Ctrl+Delete there, or Delete in the world, puts out one who is signed in or looks at a page (`Facts.out`).

**Escape held for one second puts everybody out**, also on the lock screen and also when the desktop hangs. The engine counts the second on a real keyboard, stops what Astrid does (`bin/halt`), ends every shared picture and puts an empty file into `/run/astrid/out`. A program that shared gets no picture again until it is started anew; one that shares through the portal has to ask you again, also if "Remember this selection" was on in its question (`bin/halt` ends the portal and lets it forget, which `bin/check-halt` tries; an open question of it, such as which file to open, closes too). `astrid-out.path` sees it, and root runs `root/out`, in a unit of its own, `astrid-held.service`: `astrid-out.service`, which every start of the firewall and of Tailscale brings, may be waiting for Tailscale just then:

- It ends what came in from outside, also [the page for your phone](#from-your-phone), shuts a wall in the firewall and closes Tailscale's own ways in. Tailscale may refuse, so it is told again whenever it or the firewall starts. How it was set before is asked only once, is kept also when the disk is full, and comes back with "Let in again". What this computer itself began outside goes on, and so does what works as a service: `../update.sh` puts a new desktop in place as one, so an update over SSH is never cut in the middle. Its new windows then come with the next sign-in.
- `/etc/astrid/nobody` remembers it, so the wall stands again after a restart, before the network does. `os-sys goback` takes it along; to a state from before there was a wall it cannot, and the question says so. How Tailscale was before is not taken along: Tailscale's settings go back too, and are asked there.
- If nobody was in, it shuts nothing.

From then on "Nobody gets in" stands in the closed Line, over the lock screen and at the sign-in, and the open Line has the row "Nobody gets in. Let in again". It needs Super+Y held for a second at this keyboard. If Escape is held while that still goes on, nobody is let in. Until then this laptop can not be reached from anywhere, also not by whoever looks after it over SSH.

Super+Esc and `line stop` stop Astrid and shut nobody out, however long the keys are held. In Firefox pages cannot take Escape for themselves (`etc/firefox/policies`): it would tell people to press and hold Esc to leave the full screen.

## The face

`face/faced.py` opens the lock for the person the laptop belongs to, on laptops with an infrared camera that is made for it (Windows Hello). Its first lines say what it promises and what it does not.

| Step | What happens |
| --- | --- |
| Learn | "Let my face open the lock" in the Line, or `os-sys face on`: Super+Y, 15 seconds in front of the camera, then the screen locks and the password makes it count (`root/rootd.py`, `learns`). Again adds to it, such as glasses |
| Look | `door/lock.qml` asks when somebody is there: a press on the diamond, a key after the screen went dark, the lid, a wake-up, Enter without a password, or a wrong password. Never just because it locked. PAM decides, with a file of its own (`etc/pam.d/astrid-face`) |
| See | The diamond in the middle of the lock falls apart into 19,456 tiles. Until the camera has found somebody they are a head that is nobody's (`door/head.png`, one small face of it for each tile), seen from above and then from the front, with a line of light that runs over it. Then they lie on the face in front of the camera: in many colors while it looks, green when it is the right one, red when not (`door/Head.qml`, `door/shaders/tiles.vert`) |
| Forget | "Forget my face" or `os-sys face off`, at once and without a question |

**The password comes first** after each start, after 12 hours, after a held Escape, after five looks at somebody else, and while a device waits to be let in. Signing in, the disk, sudo and Super+Y never ask for a face.

**Our own light.** The camera lights every second picture. Only the difference of two pictures in a row is used, so what shines by itself, a phone or a screen, leaves nothing. A camera on a cable does not count, whatever it calls itself.

**Who can see it.** The service has a user of its own, `astrid-face`, no network, and the infrared camera for itself: `etc/udev/rules.d/72-astrid-face.rules` takes it from every other program. Of the person it keeps rows of numbers in `/home/.astrid-face`, never a picture. While it looks, the lock screen gets 128 x 152 points of light around the face for its tiles, and never how alike somebody is. `/run/astrid-face/ready` says who has a face here, `looks` is there while the camera runs, so the island can name it (`bin/uses`).

**Who tried.** Of a face that was not known, the picture and the time are kept in the same folder, the last 100. The Line says it once the screen is open again, and "Who tried to unlock" shows them, as `os-sys tries` does: the faces come only after Super+Y, and only to what asked. Emptying the log needs Super+Y and the password (`os-sys tries empty`), so nobody who finds the laptop open can wipe out their own face. `/run/astrid-face/tries` has the count and the time of the last one, for everybody here. The person can be in the log too, in bad light for example. A wrong password makes the camera look as well. After five faces that were not known it does not look again before the next right password, so more than that do not come in between.

**The password always works.** Its field stands on the lock all the time, also while the camera looks, and what is typed then is not lost. No fault of the camera, of its service or of the drawing takes it away.

**The two networks** are not in the repository: `face_detection_yunet_2023mar.onnx` and `face_recognition_sface_2021dec.onnx` from huggingface.co/opencv belong into `laptop/out/face`. Without them, or without such a camera, nothing offers a face. `face/check-face` tries every promise with made-up pictures, `check-face broken` breaks each one once.

## From your phone

"Look at this from my phone", typed or said, brings the row "Let a device in". Until somebody says yes to it there is no page.

1. **Open a page, once.** The question shows the names of the laptop and of its tailnet word for word, since everybody can read both in a public list of web addresses from then on, also after the page is closed: that is how certificates work. "Give the laptop another name first" stands above it. Tailscale has to have https; if not, the Line has the row that opens its page for that. Without the two packages below nothing is opened, and the Line names them.
2. **Point the camera of the phone at the code.** The sheet `world:page` shows the address as words and as a code, black in every shared picture. The phone needs the Tailscale app, signed in to the same account.
3. **Let it in, once.** The phone makes a passkey and shows four figures. The closed Line says "Phone asks to be let in", nothing pops up, and neither the lock screen nor the sign-in says it. It is the first row of the open Line, and there are four answers: it may look, and besides that ask Astrid, work here, or both. After Super+Y the screen locks. Without the password within 5 minutes the phone stays outside: the PAM of the lock screen hands root what was typed (`root/unlocked`), and root compares it itself. That lock also ends the look of a device that is in already; it opens the page again.

From then on: open the page, show finger or face, choose a window or the whole screen, and look. Whoever signs out at the laptop ends every look after 15 seconds; the page needs finger or face again then. The laptop says who looks at what, also over the lock screen, and a picture only goes out while the shell tells the door every 2 seconds that it says so (`Facts.qml`, `{"do":"seen"}`; behind the lock the lock screen alone). A locked laptop shows nothing, and it locks 10 minutes after the last key there, also while a phone looks: the page says so, and also one minute before, as the shell tells the door then (`{"do":"locks"}`).

**Working from there** is a right of its own. A device gets it when it is let in, or later: "let my phone type" brings the row "Phone may also work", and that needs Super+Y and the password like the letting in. Until the password was typed nothing changes. It means everything the person can do at the desktop except what needs Super+Y, and the question says that. "My phone may only look" takes every right but looking away at once, without a question, also behind the lock. Rows for working are there only while the window engine that runs can take keys from outside, so after an update not before the next sign-in (`"guest" in Niri.field`).

You come first: any key, button or movement at the laptop makes the keys from outside wait until you rest for 2 seconds. While somebody works the frame around that window is gold and double, "Phone works here" stands in its corner, the Line says "Phone works in Blender", and Astrid gets no window: `desk` ends with "Phone is working here right now. Nothing was done". What a guest typed or touched counts nowhere as yours: not for the lock, not for a yes, and not as the window you used last. It never reaches the Line, a question or a window that is black in shared pictures.

**Leaving the laptop open.** "Leave it open for my phone until 6" locks the laptop after Super+Y and lets that one device go on behind the lock, in the window used last or in everything, looking or also working. "Until 6", "till 6 pm", "until 18:30" and "for 2 hours" are understood. Without a time it is the next full hour that is at least 3 hours away, and never more than 12 hours. The device wants finger or face again. The lock screen says all the time for whom, what and until when, and who works right now. It goes dark after 30 seconds as always, and the first touch shows it again. It is over when somebody unlocks the laptop, when the time is over, the lid is closed, the cable pulled, Escape held, the page closed or the device put out, and after sleep, a restart, an update or signing out. Then it has to be said again. It needs the cable, because on battery the laptop goes to sleep; on the cable it stays awake by itself. A window left open alone shows none of its dialogs, so nobody can answer one from outside.

Only root decides all this (`root/rootd.py`). It writes `left.json`, looks each second whether something has ended it, and touches the file only after that look. The engine, the door and the lock screen each read it for themselves, and one that was not touched for 15 seconds is over, so a helper that hangs or dies leaves nothing open. `root/out` removes it before anything else, also when nobody is in.

"Who can get in?" in the Line lists every device, since when, and "Put it out for good". "Close the page for your devices" also empties that list, and while the page is closed for any other reason, such as a step back to an older state, nobody is on it either. "Lost?", in the Line and in the sheet of the devices, puts one out too. Away from the laptop another device does it from its page.

**A device is lost and the laptop is locked.** The page of a device that is let in says "The laptop is locked", if it was opened only now after the first finger or face, and has two rows, "A device is lost" and "Put everybody out". Each begins with finger or face. What follows can only put out: the names of the other devices, for 2 minutes at most, and no picture, no window and no Astrid, also if somebody unlocks the laptop meanwhile. It is over once one device is shut out, and the page says what became of it: root takes the device off the list (`let-go`, the one thing that the door may ask of `root.sock`), the door remembers it as well, and if neither could be written down it says that. While root does not answer, the door asks it again each minute, until the device is off the list. The lock screen names who does it, and after the unlocking the Line says once: "While you were away: phone put old-tablet out for good, 9:41 AM". The same is said, and stands under "Who was here?", when it is done during a look or the page leaves at once; after "Put everybody out" the Line says "Everybody is out: studio-mac. phone did it". After a new start, before anybody has signed in, the page has the same two rows inside a visit; then it stands only under "Who was here?". Without another device at hand, take the lost one off the list of machines in the Tailscale account.

None of this needs Super+Y, as it only takes away, and a held Escape ends every look at once. Opening the page and letting in take a yes at this keyboard, so Astrid can do neither. In a terminal the same is `os-sys door open`, `door close`, `let-in [ask] [work]`, `may NAME [ask] [work]` (all that it may do from now on besides looking) and `let-go NAME`. Only the Line leaves the laptop open.

| File | Says |
| --- | --- |
| `/etc/astrid/door` | there while the page is open; its first line is the address |
| `/home/.astrid-guests/guests.json` | who was let in, what each may do (`ask`, `work`), and when one got a right later (`grew`; the Line then says for a week "Phone may also work here since Tuesday"). Below `/home`, so a step back to an older state brings nobody back |
| `/run/astrid-root/waits` | the lock screen's sentence while something hangs on the password |
| `/run/astrid-root/left.json` | for whom the laptop was left open: `id name window thing work since until`. Root's alone, and gone with the helper |
| `/run/astrid/door/who.json` | who looks now, who put somebody out a moment ago, and who asks |

Two packages of Arch are there for this alone: `gst-plugin-pipewire` (0.07 MB) takes the picture from the window engine, `gst-plugin-va` (0.23 MB) lets the Intel chip make a film of it. `door/check-door.sh` tries the lock, `shell/check-finds.sh` the rows and questions, `sheets/check-world` the sheet, `door/out/check-door`, `check-page` and `check-eye` the way itself. The phone lags behind by 63 ms for a letter at home and 126 ms over the phone network, and by 97 and 434 ms for a whole new page. `door/out/check-delay` measures that.

## The world

Super+Z leads back until all Flares are seen from afar, and once more to the world: a map of six-sided cells with what the person's own devices heard, where each one was last, and who is in this computer. Escape leads back to the window. Only the laptop's own screen shows it; a projector stays black.

`world/cut.py` is the list of what is kept of the devices. Everything else, all names of other people's devices first, is dropped before it reaches the disk.

| File in `world/` | Does | Unit |
| --- | --- | --- |
| `store.py` | answers on `/run/astrid/world.sock`, group `wheel`, without a network; `cells.py` makes its table | `astrid-world.socket`, `astrid-world.service` |
| `fetch.py` | fetches the devices' collection from the person's private repository, with a key that can only read | `astrid-world-fetch.timer`, `.path`, `.service` |
| `cable.py` | copies a device on the USB cable | `astrid-world-cable@.service`, started by `80-astrid-world.rules` |
| `hear.py` | writes down which networks the laptop itself heard, as numbers | `astrid-world-hear.path`, `.service` |
| `made-up.py` | a made-up town. All checks use it and no real data | |

The person connects the repository in the sheet "Devices", by its name or the address of its page. The laptop makes a key. If `gh` is signed in, GitHub gets it after a question, else it is copied and the page opens where it belongs. The file `fetched` says in words how that stands, and `/run/astrid/world/new` is touched when it changes, so the sheet and the picture tell it at once: a wrong name, no network, a repository that anybody can read.

Everything lies in `/home/.astrid-world`, which only the user `astrid-world` can read. Exact places go to the picture, the sheets and the shell. Everybody else gets "place 12, near Harbor": Astrid, who asks with the command `world`, and cards, whose points are rounded to 0.6 miles (1 km). "Forget everything" is in the sheet "Your devices". Two ways past this stay open: a program of the person can read the names on the screen, streets too, as a screen reader does, and when Astrid looks at the whole screen she sees a card with a map as it stands there, so what lies how far from what, to 0.6 miles. And that only our own picture is taken for the world is a guard, not a wall: `World.qml` looks at the process whose number the program itself gives.

At rest nothing of it runs. Store and picture end about a minute after the person left the world.

Measured with made-up data on this laptop (the store with 150,000 lines), the last row in a test machine:

| What | Measured | Limit |
| --- | --- | --- |
| Super+Z twice, until the first sentence | 149 to 226 ms | 260 ms |
| … until the whole ground | 175 to 280 ms | 400 ms |
| One picture while moving, 99 of 100, on the Intel chip | 0.8 to 1.0 ms; 1.7 to 9.1 ms in a town where every cell is full | 1.5 ms |
| Memory while it is open: picture, store | 54 to 66 MB, 26 MB | 90 MB, 60 MB |
| Table made new after new data | 1.2 s | 2 s |
| Escape held, until everybody is out | 0.1 s after the second | 1 s |

`world/check-store` and `world/check-made-up` try the store and the cut, `shell/check-world.sh` the picture, `sheets/check-world` its sheets, `root/check-who.py` who is counted. `../test.sh` holds Escape in a whole machine.

## Look

Colors, sizes and times come from `shell/Tokens.qml`, for the day and for the night. The word for it stands in `~/.config/astrid/theme`; `bin/theme light|dark|toggle` and `bin/theme glass on|off|toggle` write it and tell every program. Two typefaces: Schibsted Grotesk for sentences, JetBrains Mono for figures, names and keys. Each quick action has a color of its own, as in code, and wears it only while it is on.

**Islands** (`shell/Islands.qml`) stand at the top, in the strip the engine keeps free, and grow into a panel: at the left edge the window in front and the others, in the center of the screen the time, what goes on, music and messages, at the right edge the quick actions (Super+A): Wi-Fi, Bluetooth, camera, microphone, theme, staying awake, performance, volume, light, battery. What comes shows as a card below the middle one, goes by itself after six seconds, and waits behind the bell until you put it away. Over a fullscreen program only what must be seen appears. One panel is open at a time, and each can be used with Tab, the arrows, Enter and Escape alone.

**Music** (`bin/music`, `music/`) is YouTube Music or Apple Music in a Firefox of its own, with a profile of its own, in the Flare "Music". `music play WORDS` looks for the words and presses the best hit; `pause`, `next`, `back`, `state`, `open`, `quit`. The Line knows "play WORDS" and the two names. The middle island shows the picture, the song, its place and the buttons, for any other player too; a press on the picture brings its window. Signing in is yours to do there, and the row with the address comes back on every page that is not the music's. Apple Music plays only after you press "Enable DRM" once: Firefox then fetches that part from Google. Advertisements of an account without a subscription stay. `music/check-music` tries it without a network.

**The wallpaper** (`bin/wallpaper`, `wallpaper/`) is one thing in 3D, drawn in letters, faint behind the windows and on the lock screen, and every so often another one: made by hand, made up on the spot, or made by Astrid from a word (`skills/wallpaper`). `wallpaper/check-wallpaper` tries it.

**Glass** is a switch of its own beside light and dark, in the quick actions, in the Line ("glass") and as `bin/theme glass on`. Every window, island, card and panel is then a tinted pane. Behind it lies soft light in the colors of the thing on the wallpaper (`wallpaper/Glow.qml`), blurred by the engine (`look/glass.kdl`), once for all windows. What floats blurs what is right below it. Our own windows and the terminal are clear in their ground only, so letters stay full. Programs of others know nothing of glass: the engine shows them at 84%, full screen at 100%, and those for pictures, films, 3D and games are left as they are. The world keeps its plain ground, for the names on the map. Without a wallpaper the light stays. Measured on the Predator with six windows: at rest the same 6.1 W as without, while windows move without a pause 14.1 W instead of 12.7. How it keeps up with 240 pictures a second stands in `../field/DESIGN.md`, 6.9. `check-theme` computes whether every text can be read on the brightest and darkest light there may be behind it.

**The camera** is off for every program when the island says so (`root/camera`): the kernel lets go of it, also after a restart and for one that is plugged in later. Off needs no question. On needs Super+Y, or a program could do it. The microphone is muted in PipeWire, which a program of yours could undo.

**Who follows the theme.** At once: the shell, our own windows, the window engine (`look/day.kdl`, through a link in `~/.config/astrid`), the terminal, GTK 3 and 4, Qt 6, Firefox and the pages in it. mpv when it is looked at next. Programs on X11 when they start again, as they know no other way. The screen where you sign in reads `/var/lib/astrid/theme`. The numbers of the night stand in `etc/niri/config.kdl` and `etc/xdg/foot/foot.ini`, and the same colors once more in `look/`; `check-theme` finds any that differ from `shell/Tokens.qml`, and text that is too weak to read.

Shadows only below what floats. Text from anywhere else is always `Text.PlainText`. Nothing moves while nothing happens: no endless animation, no polling faster than a minute (only `uses` reads a few small kernel files each second), clocks tick by the minute. US units, 12-hour clock. Plain words: "Not connected", never an error code alone.
