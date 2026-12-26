# Astrid Deck: the desktop companion

A PyQt6 app that turns everything the phone has collected into one 3D map you can walk through, on a screen or a projector. The map is drawn by plain scripts from times and GPS positions, without AI. Around it stand search, patterns, cameras and a space to explore, all of it steered by mouse, by hand or with a Meta Neural Band, and the picture can go to an Anker Nebula projector, whose home screen it feeds.

## Where the data comes from

| Way in | When | What comes over |
| --- | --- | --- |
| USB | As soon as the phone is plugged in; checked every 3 seconds | Drives, memory, sound map, words, streets, photo list, and the photo files |
| Private GitHub repository `astrid-phone-data` | When the phone is not on USB | The same files, without the photo files |

- **USB** uses the network port the phone already offers over its cable, and the SSH key the phone already trusts. The app asks the phone for its identity over the cable's serial line first, so a phone that has restarted is recognised and a stranger is not.
- **GitHub** uses this Mac's own `git` sign-in. The app only pulls. It never writes to the repository.
- **Photos** come over USB only and stay in the app's folder. What syncs through GitHub is `Photos/photos.csv`: time, place, size and camera of each picture, and what the camera recognised in it.
- Both ways fill one local folder, readable by you only: `~/Library/Application Support/Astrid Deck`. Lines are joined, never replaced, so nothing disappears here when you free space on the phone.

## WiGLE surveys

`deck/run.sh survey.csv`, "Open survey" (Cmd O), or a file dropped on the window shows a Wi-Fi survey instead of your own data. "Close survey" brings yours back.

| | |
| --- | --- |
| **Files** | `.csv` and `.csv.gz` in [WiGLE's format](https://api.wigle.net/csvFormat.html), 1.4 and 1.6. Columns are found by their names, so files from other tools that keep to the format work too. Several files become one survey. At most 2 million lines |
| **Shown** | Wi-Fi networks and mobile towers (GSM, CDMA, WCDMA, LTE, NR), the way travelled, the time |
| **Left out** | Bluetooth devices and phones' hotspots, because they move with people; networks ending in `_nomap` or containing `_optout`; lines without a place or with a clock that was not set. The app says how many |
| **Not looked for** | Where the person who made the survey lives, stays or goes, and what followed them. Patterns shows networks unlike the others, routers with several names and families of names |
| **Kept** | Nothing. The survey lies in a temporary folder until you close it, apart from your own data |
| **Sent** | Nothing by itself. Only if you switch them on: "Buildings with signals" asks for the squares along the way, "Ask MiniMax" sends the question and the rows found |

**Streets** come from the phone's offline map where it has them. Anywhere else, make them from a state or country file with `region.py`, without `--phone`: [docs/MAPS.md](MAPS.md#a-state-or-country). The app finds them in `build/maps/area`.

**Good to know:** times are shown in this Mac's time zone. Files from two people who were out at the same time jump back and forth between them: open them one after the other.

## How a thing gets its place

Everything has a time. Most things have a position too. The rest get theirs from the track: where was the phone at that moment?

| What | Placed by | Drawn as |
| --- | --- | --- |
| Wi-Fi networks | The spot where each was loudest | Glass tower on the roof of the nearest building with room, or beside the street. Height is signal strength, colour is security |
| Mobile towers | The spot where each was loudest | Tall mast with rings |
| Sound | Position of each stay | Landscape of noise, lower while buildings are shown. Height and colour are decibels |
| Bluetooth devices | Position of the reading; signal strength gives the distance | Small light in the colour of its kind |
| Moments of the memory | Their own position | Gem above the ground |
| Satellites | Direction and height in the sky at that moment | Satellites on a dome over you. Light runs down the lines of those strong enough to give the position |
| Aircraft | Distance and direction at that moment | Wing shape at its height |
| Photos | Position, or the track at that time | Picture standing on the ground, with what the camera recognised written under it |
| Words | Where they were heard, in spots of about 60 metres | Word cloud over the place, larger when said more often, coloured by theme. Under it the kind of place |
| You | Every position in time order | Line of light along the ground |

**Words** come from the phone ([UI.md](UI.md), "Words"). "Restaurant" means an announcement said so and a network nearby fits; "Probably: restaurant" means only the announcement did. Words spoken in Spanish, French or German are shown as they were said, with the English under them.

**What the map cannot know:** a radio hears how strong a signal is, not where it comes from. A tower stands within reach of the place where it was loudest; the side of the street, and so the building, is a guess, always the same one for the same network.

## Buildings

"Buildings with signals" in the list at the top right switches them on and off.

- **Source:** the open building map of the [Overture Maps Foundation](https://docs.overturemaps.org/guides/buildings), which starts from OpenStreetMap and fills gaps from other open outlines. Licence ODbL; the credit stands under the list.
- **What you see:** real outlines at their real or usual height. A building lights up in the colour of its networks at the moment the first one was heard. The rest stay dark.
- **What is fetched:** squares of about 2 km that lie within 500 m of your way, once each, about 60 KB per square. They stay in `town/`. A new area is fetched by itself after the next sync. Without internet everything else works.
- **What the server learns:** this Mac's internet address and which squares were asked for, nothing about signals. Switched off, nothing is asked.

## The walkthrough

- A camera follows your track. Signals rise from the ground at the moment you passed them, so the city builds up as you walk.
- The timeline at the bottom shows sound level and new signals over the whole trip. Drag it to go anywhere.
- Long stops are skipped. Trips far apart follow each other.
- **Walk** follows the track, **Fly** is free movement with mouse and keys, **Above** shows everything from the top.

| Key | Does |
| --- | --- |
| Space | Play or pause |
| 1, 2, 3 | Walk, fly, above |
| W A S D, Q E, Shift | Fly level, down and up, faster |
| Left, right | Move along the timeline |
| + and - | Faster, slower |
| / | Find a network, device or place |
| T | Show everything at once, or only what was found so far |
| N | Hide or show names |
| P, Esc | Projector mode on, off |

Drag turns the view, the wheel zooms, a click on something shows what it is.

## Search, Patterns, Cameras, Explore

| Key | Screen |
| --- | --- |
| Cmd 1 | World |
| Cmd 2 | Search |
| Cmd 3 | Patterns |
| Cmd 4 | Cameras |
| Cmd 5 | Explore |
| Esc | Back to the world |

- **Search** reads plain words, times and places ("open wifi near main street yesterday evening"). "More like this" finds things that read alike, "Show in the world" flies there. All of it is computed on this Mac.
- **Patterns** come from ordinary machine learning (scikit-learn): places where you stayed, families of names, things that stayed with you, networks unlike the others.
- **Ask MiniMax** is the only part that uses a language model, and only when you press it. It sends the question and the rows found for it. The key is typed in the app and kept in `minimax.json`, readable by you only.

### Cameras

- **Blink** goes through `blinkpy`, an unofficial library that Blink can break at any time. The password is never saved, only the key Blink hands out; "Sign out of Blink" deletes it.
- Clips need a Blink plan or a Sync Module 2 with a USB stick. New clips are looked for once a minute. Live view needs neither, uses battery, and may end after about a minute without a plan.
- **Other cameras** are added by their address (RTSP or a file).
- The Cactus model on this Mac names people, vehicles and animals and reads plates. Something that never moves is not reported.
- Events and pictures stay in `cameras/` on this Mac for 30 days and are not in the GitHub backup. No face recognition. Plates are not linked to phones or networks.

### Explore

Everything collected as one space of points, after the idea of [Continuous UI](https://code.chuanqisun.com/continuous-ui/) but with code of our own. A lens under the pointer spreads the points; what comes near grows from a point to a name to all that is known.

| Arrangement | Key | Order |
| --- | --- | --- |
| Kinds | 1 | A disc for each kind. Rings are colours, names run from A to Z around each ring. Sounds: the loudest in the middle |
| Alike | 2 | Names that read alike lie together (the map of the Patterns screen). Ready some seconds later |
| Places | 3 | Map, north up |
| Time | 4 | A lane for each kind. Full hours get more room |

| Mouse and keys | In front of the webcam | Does |
| --- | --- | --- |
| Move | Point with one hand | Moves the lens |
| Click | Pinch thumb and index finger briefly | Opens a thing with lines to the six most like it, or goes where a title leads |
| Drag | Pinch, hold and move | Moves the space |
| Wheel, trackpad pinch, + and - | Spread thumb and index finger of the other hand | Comes closer, goes away |
| Esc | "Show all" | Everything again; Esc once more leaves |
| Space, N, F, H | | Wander by itself, hide names, full screen, hands on and off |

- **An open thing stays open** when the arrangement changes, so you see the same network as a place, a moment and a name.
- **Hands work on every screen** once they are on. The buttons then stand large at the bottom.
- **The camera is this Mac's**, not the projector's. "Other camera" takes the next one; virtual cameras come last. macOS asks for permission the first time.
- **No picture is kept, shown or sent.** `hands.swift` reads 21 points of each hand and passes on only those. It stops with the app.
- **Full screen** takes the second display if there is one. While the deck is shown on the Nebula, Explore is there too.

## Neural Band

A Meta Neural Band steers this app like an air mouse, or the TV on the network like its remote. It never moves the Mac's own pointer and presses no keys on the Mac. The webcam stays the other choice; whichever was switched on last steers the deck.

**Setting it up, once**

1. The band serves one owner. Claiming it for this Mac takes it away from Meta glasses and the Meta AI app until it is reset and set up there again.
2. Quit Kinesis if it runs: the band talks to one program at a time. Remove the band in the Meta AI app, and under Bluetooth in this Mac's System Settings if it stands there.
3. Hold its button for about 16 seconds and let go when it flashes white and orange. That resets it.
4. In the deck: Explore, "Use my band", then "Claim my band". Sign in on Meta's page; the window's title shows whose page it is.
5. Hold the button for 3 seconds, until it flashes white, and keep the band near the Mac. macOS asks for Bluetooth once, and then to pair with the band.
6. "Forget this band", under Projector while the band is connected, removes the key and the sign-in from this Mac. It does not reset the band.

| Gesture | Deck | TV |
| --- | --- | --- |
| Point with the forearm | Moves the ring | |
| Thumb and index finger, tap | Opens | OK |
| held and moved | Drags | |
| held | | Long OK |
| held, wrist turned | | Quickly along a row, or through a film |
| Thumb and middle finger, tap | Back | Back |
| held | World | Home |
| held, wrist turned | Closer, or through a list | Volume |
| Thumb along the index finger | Left, right: next screen. Up, down: scroll | Up, down, left, right |
| Middle finger twice | Over to the TV | Back to the deck |

- **How it works:** `band/` is a small app of its own ("Astrid Band"), built from the connection, encryption and pointer of [Kinesis](https://github.com/callbacked/kinesis) (MIT, in `band/kinesis/`, with two fixes for newer band firmware that Kinesis has not taken over yet, see `SOURCE` there) and one file of ours. It tells the deck over a private socket where the forearm points and what the fingers do. It ends with the deck.
- **The TV** gets key presses through one open `adb` line, about 55 ms each, in every app. The deck need not be shown there. Keys that could not be sent within 1.5 seconds are dropped.
- **Claiming** needs Meta's server once. The password goes to Meta's page only. The key made for the band and the sign-in stay in this Mac's keychain.
- **Speed:** `Moves` in `band.py` holds the times and angles for taps, holds and turns.
- **After a rebuild** of `band/` macOS asks for Bluetooth again, and whether "Astrid Band" may use its own keychain entries. `SIGN="Apple Development: ..." band/build.sh` avoids that.
- **Linux:** the deck itself runs on macOS only so far. `band.py` would work there as it is; it needs a reader that writes the same lines, for which [air-gestures](https://github.com/896kb/air-gestures) (Rust, BlueZ, MIT) is the base.
- The protocol is reverse-engineered. A firmware update by Meta can end it.

## Projector mode

- Opens full screen on the second display when there is one, otherwise on this one.
- Larger text, no buttons, plays by itself and starts over at the end. Leaving it returns to the window.
- **Names are hidden** in the world; Explore has its own "Hide names". Network and device names become their kind ("Wi-Fi 5 GHz"), photos stay blank, and street names are left out. `N` shows them again.

## Anker Nebula

One app of ours, `astrid.screen`, is both the projection and the home screen. The deck reaches it over wireless debugging (`adb`), so nothing listens on the open network. The deck installs it, and installs it again after `screen/build.sh` made a new one.

- **Projecting:** "Projector" in the deck, or the Deck tile on the wall. Back on the remote returns to the home screen. The remote moves the walkthrough.
- **Fitting:** the projector's own camera finds obstacles and evens out the wall's colour. It sits beside the lens, so it cannot see the shape of the wall; that needs a camera where you sit.
- **Hands:** "Follow my hands" finds the arm and the fingertip against the bright wall. Rest a finger to press, rest and move to drag. Stand to the side, not in front of the lens.
- **The projector's camera** is mounted upside down, reconnects every 30 minutes (Android then asks for permission again), and is handed back to the projector afterwards.

### Home screen

You stand in one space. Up and down change the level, left and right turn.

| Level | What stands there |
| --- | --- |
| Suggestions | One ring for each app that publishes some |
| Live from the deck | Cameras, what they saw, patterns, the world. Only while the deck is open. OK opens it on the wall |
| Found | After a search |
| Carry on | Started titles, the likeliest in front |
| Until when? | Left and right set an end; above it stays only what is over by then. It lapses when that time has come |
| Console | Apple TV, deck, apps by use, search, settings |

- Hold OK on a title: not this one. Hold OK on an app: its details, to remove it. Back: to "Carry on". Home: here from anywhere.
- The top right shows network, sound, storage and whether the deck is live.
- **Order** is learnt on the projector from what is opened when. Nothing about it leaves the device. The internet permission fetches the pictures of titles from the addresses their apps published.
- **Search** goes through titles and apps here and can pass the words to YouTube and the Play Store. Google's own search opens for Google's home only, but the microphone key still reaches the assistant.
- **What the deck sends:** `live.py` looks every two seconds and sends only what changed: up to 20 cards, small pictures, three or four counts. With names hidden in the deck, plates and names stay out of it. Anyone in the room sees the rest.

**Google's home** (`com.google.android.apps.tv.launcherx`) and its setup helper (`com.google.android.tungsten.setupwraith`) are switched off, not removed. Without them "For you", the live tab and Google's input list are missing. To bring them back: "Bring Google's home back" in the deck's Projector panel, or

```bash
adb -s <projector-address>:5555 shell 'pm enable com.google.android.apps.tv.launcherx; pm enable com.google.android.tungsten.setupwraith'
```

Switching the setup helper off removes Wi-Fi networks it had added. This happened once here; the network was added again in Settings and now belongs to the system.

## Next

1. The memory orb and the mesh network as their own 3D rooms.
2. Comparing two trips along the same street: what is new, what is gone, louder or quieter.
3. An installable Mac app with an icon.

## Files

| File | Does |
| --- | --- |
| `app.py`, `qml/` | The window |
| `link.py` | Gets the data |
| `wigle.py` | Reads WiGLE files |
| `intel.py` | Places and shapes |
| `town.py` | Buildings: which squares, fetching, reading |
| `brain.py`, `mind.py`, `ask.py` | Search and patterns; their screen; MiniMax |
| `eyes.py` | Cameras, detection, plates, the record of events |
| `nebula.py`, `live.py` | The projector; what its home screen shows of the deck |
| `explore.py` | The Explore screen: arrangements, lens, names, the webcam |
| `band.py`, `band/` | The Neural Band: gestures, the TV's remote; the reader |
| `touch.py`, `hands.swift` | Hands on the wall and in front of the webcam |
| `screen/` | The Android app: `Main.java` projection and link, `Home.java` what there is and what is chosen, `Space.java` the drawing. `build.sh` builds it |

`build-app.sh` makes `build/deck-app/dist/Astrid Deck.app`, which has all of this inside and needs nothing else on the Mac (`link.PACKED` tells the two apart).
Start with `run.sh`; `run.sh --projector` starts on the wall. It needs PyQt6, numpy, scikit-learn and blinkpy in `.venv`, and `ffmpeg` and `adb` on the Mac. Each of `wigle.py`, `intel.py`, `brain.py`, `eyes.py`, `ask.py`, `nebula.py`, `touch.py`, `live.py`, `town.py`, `explore.py` and `band.py` checks itself when run on its own; `screen/build.sh` checks the home screen.
