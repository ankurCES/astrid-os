# Astrid OS for the laptop: the plan

Written 2026-12-27. First machine: Acer Predator PHN16S-71 (Core Ultra 9 275HX, 30 GB memory, RTX 5070 Ti with 12 GB, 2560x1600 panel, 954 GB disk). To see how it should feel, open [the concept](concept/index.html).

## 1. What it is

A complete Linux system in which you say or type what you want, and the computer opens it, does it or makes it. Astrid, the assistant from Lumi-Astrid, is a part of the system and not an app on it. There is no dock, no start menu, no bar, no desktop icons and no grid of tiles. Small tools are made when you need them. Ordinary Linux programs run as they do anywhere else.

## 2. How it works for you

| Idea | What it means |
| --- | --- |
| **The Line** | The only thing that is always there: a thin line with Astrid's mark. Press the Super key, or speak, and it opens. It opens programs, finds files, mail and settings, runs commands, makes things and answers. Time, network and battery are in it, and nowhere else. |
| **The middle** | One thing is in the middle, at full size. That is what you work on. |
| **At rest** | Everything else of this project rests beside it, smaller but live: the terminal still scrolls, the build still counts. Click it, or press Super+Tab, and it glides into the middle. Nothing overlaps, nothing is minimized, nothing gets lost. |
| **Side by side** | Super+Enter puts a second thing into the middle, for comparing and writing from a source. Two is the limit; more is what resting is for. |
| **Flares** | Every project is a place of its own: its windows, files, pieces, chat and, if you want, its GitHub repository. It is as you left it when you come back, also after a restart. |
| **Three distances** | Super+scroll or a pinch: this Flare, all Flares, the world. The world is the Deck's map with everything your devices have heard. |
| **Pieces** | Tools that Astrid makes for you, see section 4. |
| **Quiet** | Nothing pops up over your work. What needs you is said in the Line, in one sentence. A microphone, camera or screen in use always shows, and no program can hide that. |

Every action has a key, works with the mouse and the touchpad, and can be said. The wristband and Freefall use the same actions.

**What it is not:** no window has a title bar or buttons. Close is Super+W. There is no settings program: ask for "Bluetooth" and its settings come as a piece.

## 3. What it is built from

| Part | Choice | Why | Not chosen |
| --- | --- | --- | --- |
| Base | Arch Linux, official packages only | Newest kernel and NVIDIA driver, which this laptop needs; every modern program is there | Debian (too old for this hardware), a fork of Omarchy (its look and habits come along) |
| Display protocol | Wayland | Today's programs and drivers are made for it. It is plumbing and sets no look; X11 programs run too, through `xwayland-satellite` | X11: no smooth mixed scaling, no isolation between programs |
| Window engine, "field" | A fork of [niri](https://github.com/niri-wm/niri) (Rust, 92,000 lines, GPL-3). Its layout is taken out and ours put in | Scaled live windows, blur, screen sharing, touchpad gestures and headless tests are there and proven. Writing those again would take months and gain nothing you see | From zero on Smithay; Hyprland; KWin; Qt's own compositor (no X11 programs) |
| Surfaces, "shell" | QML in [Quickshell](https://archlinux.org/packages/extra/x86_64/quickshell/) | The Deck, Lumi-Astrid and Lapis 100 are all QML, so their parts can be used | GTK, a web view for everything (memory) |
| Assistant | The core of Lumi-Astrid as a system service | One process that owns chats, permissions, undo, schedule, models and the grid; it has 10,000 lines where Freya has over 200,000 | Freya (heavier), the uConsole's small server (made for a CM4) |
| Speech | whisper.cpp on the graphics card, Freefall for "do this on the screen" | As on the uConsole; nothing you say leaves the computer | Cloud speech |
| Disk | Encrypted; btrfs with a snapshot before each change to the system | Every update and everything Astrid does to the system can be taken back | Read-only images: safer, but you build on this machine |
| Two graphics chips | The desktop and ordinary programs draw on the Intel one; Blender, games, CUDA and models use the NVIDIA one, which sleeps otherwise | Battery, silence, and Files opens in 0.25 s instead of 2.8 s, the time the NVIDIA chip takes to wake | Everything on NVIDIA |
| Performance modes | Three, in the power card or by asking: save power, balanced, performance. They set the processor, the fans and the power of the graphics chip together | Measured with Blender on the Predator: 79, 88 and 116 W for the graphics chip, the same picture in 18.3, 16.8 and 14.6 s | One fixed setting |

The fork keeps its GPL-3 license in a folder of its own; everything else stays MIT. The core stays in its own repository: `laptop/` holds only what connects to it, and the core is built from its folder when the laptop is set up.

```mermaid
flowchart TB
  you["You: keys, touchpad, voice, wristband, phone"] --> field
  subgraph session["Your session"]
    field["field: windows, focus, three distances (Rust)"]
    shell["shell: the Line, pieces, lock, mail, files (QML)"]
    apps["Programs: Firefox, Blender, Steam, anything"]
    boxes["Boxes: larger pieces, each shut in"]
  end
  core["Astrid: chats, permissions, undo, models"]
  sys["Root helper: a fixed list of named actions"]
  ears["Listener: Wi-Fi, Bluetooth, receivers (listens only)"]
  field --- shell
  field --- apps
  field --- boxes
  shell <--> core
  core -->|"look, click, type, arrange"| field
  core --> sys
  ears --> world["World: map, timeline, search, MCP"]
  shell --- world
  core <-->|tailnet| other["Your phone, uConsole and other machines"]
```

## 4. Pieces: tools made on the spot

You say "show what slows this network", and a piece grows beside your work, part by part, while it is still being written. Three sizes, and Astrid takes the smallest that does the job:

| Size | Made of | Ready in | For |
| --- | --- | --- | --- |
| **Card** | About 30 ready parts (number, list, chart, form, timer, map, camera …), put together in a short text that the shell draws. Based on the canvas in Lumi-Astrid and Lapis 100 | first part under 1 s, whole under 3 s | Most things: status, timers, comparisons, forms, switches |
| **Box** | A small web page with its own code, in a closed process: no network, no files, no other windows, unless you allow a certain one | 5 to 20 s | Calculators with their own logic, drawing, small games, converters |
| **Flare** | A real project with files, tests and a repository | minutes | What grows up. "Make this a real program" turns a box into one |

- **They show true numbers.** The model never writes a reading into a piece. It names a source ("traffic of wlan0, every second"), and the system fills it in. A source that does not answer says so.
- **They stay yours.** A piece is one text file in its Flare, with its history in git. "Source" shows it, "make the bars thicker" changes it, and it can be sent to the uConsole or the phone.
- **A press is checked.** A button in a piece can only ask for a named action, and that goes through the same permission check as everything else.
- **They work without a model.** Once made, a piece runs by itself.

## 5. Astrid in control

| Astrid can | Through | You decide |
| --- | --- | --- |
| Open, place, read and work any window | field itself; the names of buttons from the accessibility tree; a picture only when a program names nothing | Allowed; a frame in gold shows where it is working. Touch the mouse or a key and it lets go |
| Browse | Firefox in Astrid's look, by its own control channel | Signing in, paying and sending are asked every time |
| Change the system | The root helper with named actions: packages, services, network, power, users, disks | Asked, with the exact command; a snapshot first |
| Use hardware | USB, serial, Bluetooth, cameras, sound, as on the uConsole | First use of each device is asked |
| Build | Shell, git, compilers, containers, in the folder of the Flare | Free inside the Flare, asked outside |
| Use your other machines | Tailscale: shell, screen, Astrid's grid | Each machine is allowed once |

- The modes of Lumi-Astrid stay: ask, auto, plan, yolo. At first it is "auto": it runs, and asks before anything that is hard to undo or sends something to another computer (`curl`, `ssh`, `git push`, a page in Firefox). That is a guard against accidents, not a wall: a program she writes herself and then runs is not seen.
- **Never, in any mode:** type a password, pay, turn off the listening-only rule, or answer its own questions.
- **Stop:** hold Escape for one second. This is in field, so it works even if Astrid hangs.
- **Models:** the provider you use now, and models on the graphics card (12 GB) for speech, quick decisions, sorting and small cards, so the basics work offline. Which ones is measured in phase 3, not guessed here.

## 6. What is in it

| Need | Made by us | Reused from |
| --- | --- | --- |
| Mail that sorts itself, Gmail with an app password | yes | uConsole's `deck/post.py`; its page made for a large screen |
| Files, notes, search in all of it | yes | `deck/bench.py` |
| Code: editor, terminal, tests, git, Flares with public or private repositories | yes, light; opens any project | `deck/bench.py`, `deck/flares.py`, Lumi-Astrid's terminal |
| Browser with Wi-Fi sign-in pages | Firefox in Astrid's look | uConsole's `web` |
| Music and videos | the player | uConsole's `music` and `video` |
| World: map, timeline, contacts, patterns, capture of your own network, MCP | the Deck in 3D | `deck/` |
| Servers, serial, SSH, remote desktop | the lab | uConsole |
| Settings, calculator, timer, monitor, weather, converter and so on | **no program at all: pieces** | |
| Blender, driven by Astrid: "make me a 5 second intro with a gold hexagon" | the bridge, the command `blend` and a skill for animations | the real Blender. She works in the window you see, one undo step at a time, looks at a sheet of frames, and renders in the background on the NVIDIA chip |
| Animated films: "a 40 second film about a lamp that is afraid of the dark" | four chapters she reads and a kit she directs with: characters with a rig and a face, acting, camera and light, and the way from an idea over shots, sound and cut to the finished file | Blender's own Rigify, hair tools and light environments |
| Light films: "a clip that shows my numbers", a launch film, a logo, a product on a table | a web page with HTML, CSS and three.js, drawn frame by frame by the command `reel`, and a skill that first chooses the lightest tool for each shot | the browser engine that is there already, on the small graphics chip, without a window: true depth of field, motion blur and soft shadows. 3 seconds for a picture, half a minute to two minutes for a film of 5 to 7 seconds in full HD. Shots from pages and from Blender go into one film with the same sound, music and cut |
| Word files, Steam, Teams, CAD, Android Studio | the real program | Arch packages, Flatpak, AppImage; "install Blender" in the Line |

Programs from elsewhere look calm here too: no title bars, our colors for GTK and Qt, dark by default. Their inside stays theirs.

## 7. Remote control

Tailscale is in the base. Nothing answers on any other network: the firewall lets only the tailnet in, and that is already so in the first image. From another machine you get a shell, the whole screen (one window or everything) and Astrid itself. From this one you reach all your machines by name in the Line: "nas, show the logs". A session from outside always shows, and one key ends it.

## 8. How fast it has to be

Measured on the Predator after each phase. A phase that misses one is not done.

| What | At most |
| --- | --- |
| Key press to the Line open | 50 ms |
| Moving windows and zooming | every frame of the panel, none dropped, with 12 windows |
| Resting, nothing moving | below 1% of one core, no frames drawn |
| Memory after signing in | 1.2 GB without local models |
| Power button to the sign-in | 12 s |
| First part of a card | 1 s |

## 9. Phases

Each one ends with a system you can use, and with your look at it. The times are my own working time, a rough guess from the uConsole, where the whole way from its first image to the version with mail, music and videos took about five hours. Your looks and restarts come on top.

| | Phase | Done when | About |
| --- | --- | --- | --- |
| 0 | **Base.** Stick, installer, encryption, drivers, firewall, Tailscale | The Predator starts from its own disk and I reach it over the tailnet | done, see section 11 |
| 1 | **Astrid is there.** Core as a service, root helper, snapshots and undo, the Line, sign-in and lock, sound, brightness, Wi-Fi, Bluetooth, sleep, performance modes, CUDA, Blender under Astrid's control | You can work a day with it, on niri's stock layout | installed Dec 27, sleep with the lid Jan 1 |
| 2 | **The field.** Our layout in the fork: middle, rest, side by side, three distances, Flares, gestures, the stop key | The concept, with real programs, within section 8 | installed Dec 29 |
| 3 | **Pieces.** Cards, boxes, sources, actions; local models chosen by measuring; speech and Freefall | Ten everyday tools made by asking, none of them installed | installed Dec 29. The ten tools made by asking on Jan 1, on a hidden screen. Two of them by voice are still yours |
| 4 | **Programs.** Mail, files, notes, code, browser, media, installing others | You need no other computer for a day | installed Dec 30. Your Gmail and your GitHub are not connected yet |
| 5 | **World.** The Deck as the third distance, the listener for this laptop's radios, data from the phone, Cardputers and uConsole | All devices on one map | installed Dec 30 and 31. What the phone heard needs a key that may only read it |
| 6 | **The new look.** Light and dark for every program, islands at the top with the quick actions, messages as cards | You switch the theme in an island and everything follows | installed Jan 1 |
| 7 | **Music and the living wallpaper.** A player of its own for YouTube Music and Apple Music. What plays, its picture and its buttons stand in the island in the middle. Behind the windows and on the lock screen a 3D object drawn in letters by the engine of [gen-ascii-game](https://github.com/ankurCES/gen-ascii-game), always another one and made on the spot: a cherry tree in blossom that sways a little, an instrument that plays. Quiet, below a veil in the color of the theme | A song from each service, started in the Line and stopped in the island. You sign in to both yourself. A wallpaper that you like, and a resting desktop that stays within section 8 | installed Jan 1 |
| 8 | **Glass.** A switch beside light and dark, for both of them: every window, island, card and panel is a pane of glass over a blurred ground, with a mild to medium dark tint in the dark theme and a light one in the light theme. Astrid's core with its newest fixes | You switch glass on in the island, in the light and in the dark, and everything follows, every text still easy to read; a resting desktop stays within section 8 | installed Jan 1 |
| 9 | **Face unlock.** The laptop's infrared camera opens the lock, never the photo of a face. The password always works too, and a change to the system still needs Super+Y | It knows you in the dark and not your picture | installed Jan 1. It knew its person 10 of 11 times, in the dark and with other glasses too, and found no face on a phone. A printed photo and another person have not been tried |
| 9b | **The lock that sees you.** The diamond of the logo floats in the middle. Pressed, it falls apart into tiles that lie on the face in front of the camera: in many colors while it looks, green for the right one, red for anybody else. After a restart the diamond shows who there is, then the password. Faces that were not known are kept with the time, for the person alone | You see yourself in the tiles, the password works at every moment, and who tried stands in a log that nobody else can read or empty | installed Jan 1 |
| 10 | **For others.** An installer that asks for the keyboard too, an image in which a check finds nobody's keys or names, a tour at the first start, new versions of the desktop that come signed with `update`, a system that goes back by itself when a change does not start, Secure Boot with keys of the laptop's own, [a guide](GUIDE.md) | Someone else installs it from the stick alone | installed Jan 1. An image without anybody's keys went through it all in virtual machines: installed, Secure Boot, a new version, a change that does not start. Nobody else has installed it yet. Not decided: a key that signs new versions, and where image and versions are published |
| 11 | **Films.** The film kits for Blender finished, characters from free sources, the NVIDIA driver under several renders. Beside it light films from web pages, and a skill that chooses the lighter tool for each shot | A short test film, made by Astrid with her skills alone, that you like | since Jan 1 in the making |

## 10. Rules that stay

- It listens and never attacks. Capture is for your own network.
- Nothing about you leaves the computer except to the model you chose and the services you signed in to.
- No keys, names or positions in the image, the repository or pictures.
- Every part has one check that fails when it breaks. Field's layout is tested without a screen, the image in a virtual machine.

## 11. The stick

- `laptop/build.sh` makes the image, on Linux with Docker or Podman. `laptop/test.sh` installs it in a virtual machine by answering its questions, starts what it installed and looks inside: encryption, security chip, firewall, SSH settings, services. `laptop/write-stick.sh` writes it to a USB stick on a Mac and reads it back.
- The installer erases the whole disk after you typed ERASE. It asks for a name, a password and a phrase for the disk. The laptop's security chip opens the disk from then on, so it can restart without you; the phrase is the second way in.
- An image built with `KEY=` lets that key sign in, for developing from another computer. Leave it out for an image that you share.
- `laptop/update.sh NAME` puts the present `os/` folder onto a laptop that already runs Astrid OS, in a few seconds. The test does the same to its virtual machine when it is given `PACK=`.
- State on 2026-12-29:
  - **On the Predator:** phases 1 and 2, and of phase 3 the cards, the boxes and speech with Super+Space held, installed on December 29. It restarted in 46 seconds, 3 of them for switching off, and the keyring opened at sign-in. Sign-in, brightness and volume keys, the lid's lock and Astrid with a real model work there (DeepSeek Flash over OpenRouter; another one can be chosen in the Line). A card and a page in its box were opened there from files. Still to try there: sleep, going dark when idle.
  - **Installed there at 2:17 PM on December 29, not yet seen by a person after signing in again:** the desktop remembers its places after a restart (`os/bin/flares`), names for Flares, the ground of the third distance, and a mark over everything while somebody listens or watches. The whole test passes from the state of the Predator and from a new installation. Two independent testing agents (a day of use, and the seams between the parts) found 20 faults; the high and medium ones are repaired: Firefox starts through `bin/firefox`, so its old windows come home first and a page then opens in the Flare where one is; what the Line opens by its file name comes to the middle; Flares not visited yet show from afar what stands in them; a refused shutdown is said. Astrid asks before she sends something to another computer.
  - **Not tried by anybody yet:** a human voice at the real microphone, and Astrid writing cards on the Predator. Nobody but its builder has tested the walls of the boxes; a second, independent test is still missing.
  - **Phase 4, in `os/` since 2:35 PM, not on the Predator yet:** the kind of window that mail, files, notes and code will share (`os/sheets`), the mail service with its own user, sending only through the root helper, Firefox with our extension and our looks, `web` for Astrid, Flathub as the second source. All single checks and both whole tests pass. Being built: the windows themselves, search, machines, and the bigger Line. Nothing of it has met a real mail account or GitHub.
  - The image in `laptop/out` holds the private core and is not for sharing. The stick still holds an older one.

## 12. What could go wrong

| Risk | What is done about it |
| --- | --- |
| The interface looks good and is tiring after an hour | Phase 2 comes early and you use it for real work before anything is built on it. The numbers in it (size at rest, speed) are settings |
| niri moves on and the fork falls behind | Our layout sits in files of its own; the engine is updated on its own schedule |
| NVIDIA and sleep | Tested in phase 1; until it works, closing the lid only locks |
| A made piece does something it should not | It cannot: no network, no files, named actions only. Tested with hostile pieces |
| A program wants a classic desktop (tray, floating dialogs) | Dialogs float above their window; tray programs show in the Line |

**Not in the first version:** touch screens and tablets, ARM laptops, more than two screens, an app store, several users at once.
