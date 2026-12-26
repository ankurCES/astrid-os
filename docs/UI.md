# The look and the parts of Astrid OS

Brief, in the owner's words: like a Watch Dogs phone, always connected to the grid; then (2026-12-23) "more
minimalistic and clean and futuristic", far less orange, smaller elements, and the Astrid logo, because this
phone is an extended arm of Astrid Cloud; then (same day) "same theme and visuals but more HUD like". No game logos, names or artwork are used.

## One idea
Home is a live map of what is really around the phone, with Astrid's mark above it. Buildings are Wi-Fi
networks, pins are Bluetooth devices, masts are mobile towers, triangles are aircraft. Height and distance
mean signal strength. Your home network always carries the home marker, also when you are away. Light runs
round the mark only while Astrid is working. Everything else stays quiet.

## Tokens (`vela-gfx/src/gfx.rs`)
| Name | Hex | Use |
|---|---|---|
| Void | 000000 | background; the OLED pixels are off |
| Slab | 161618 | photo placeholders |
| Glass | 0C0D10 | panes of the display |
| Edge | 4C4F59 | their rims, rules and ticks |
| Line | 2A2A2E | dividers |
| Fog | 8E8E96 | secondary text |
| Mist | C4C4C8 | icons, values |
| Paper | F2F2F3 | text, the main button, you, home |
| Steel | 99A1B3 | data |
| Signal | D8B56A | Astrid, and what needs you. Nothing else is gold |
| Flare | F0A23A | needs a decision |
| Breach | F0686C | recording, stop, delete, failed |

Type: Schibsted Grotesk (Astrid Cloud's typeface) and JetBrains Mono for code and keys, both OFL. Icons:
Material Icons outlined (Apache 2.0). The logo is drawn as shapes by `Cv::mark`, so it is sharp at any size.

## Shapes: a head-up display built from the mark (`gfx.rs`, `ui.rs`)
| Shape | Means | Code |
|---|---|---|
| Hexagon | everything you press, and every machine | `hexa`, `hex`, `button`, `tag` |
| Ring | people, and home | `tag` |
| Diamond, the core of the mark | whatever points: sliders, switches, passcode, place on the page, new messages | `gem` |
| Four corners | what the system has its eye on: a warning, a pick, a pressed row, a thing in the camera | `lock`, `pane`, `lock_on` |
| Ticks | everything measured: brightness, volume, battery, and the tape at the right edge that runs with the page | `slider`, `end` |
| 45 degree line | leads from a title to the edge, from a thing to what is said about it, and round Ask Astrid | `rule`, `lead`, `bottom_bar` |

No round boxes. A warning about a device locks onto that device in the city. The two dashed rings there are -65 and -80 dBm.
The small marks beside the network name are the other links that are up: Tailscale, satellites, mesh radio, SimpleX.
Rules and corners run out once, in a quarter of a second, when a page opens; nothing else moves by itself.

## What things look like (`vela-gfx/src/kinds.rs`)
Everything the phone finds has one icon, one colour and one glow, the same on the map, in lists, in Memory and in
warnings; the Nearby page is the legend. The icon always differs, so colour is never the only sign.

| Colour | Kinds |
|---|---|
| Strong red FF5560, the strongest glow | hacking tools only (Flipper Zero, Wi-Fi Pineapple, Marauder and the like) |
| Amber FFB454 | trackers |
| Coral FF9C8A | cameras, camera glasses, drones |
| Green 62E08C | mesh radios, ESP32 and other boards |
| Cyan 79D5F3 | phones, watches |
| Periwinkle A9ABFF | computers, keyboards, game consoles |
| Violet BE90FA, pink F48FCB | speakers and headphones, TVs |
| Yellow F6E37E, lime B7D870 | lights, smart home things, locks and appliances |
| Teal 5FD3C9 | sensors |
| Silver D5DCE8, blue 82A9F2, slate 9FB0CC | cars and printers, Wi-Fi networks, mobile towers |
| White, dim grey | this phone, home and aircraft, unknown |

What a thing is comes from what it says about itself, then its name, then who made its radio (`makers.txt`, taken
from the IEEE list; only makers whose products are nearly all of one kind). It is a guess: a name can lie.

## Rules
- A tap target is registered by the code that draws it, so what you see and what you can tap cannot differ.
- Nothing tappable is under 130 px (48 dp). Ask Astrid, Back and Home are always at the bottom, by the thumb.
- Left aligned, sentence case, no decoration text. An empty screen says what to do next.
- Asking for approval never accepts a stray tap; restart, power off and delete ask once more.

## The screen lock (`vela-gfx/src/lock.rs`)
- Passcode, pattern or cube. The passcode always exists as well and is the only way in after a restart and after five wrong tries. Every fifth
  wrong try means a wait: 30 seconds, then twice as long each time, up to an hour. The count survives a restart.
- `/run/locked` exists while the phone is locked. `rootfs/init` starts the console on the cable only without it, and `vela-ptt` starts no
  voice turn. The UI writes the mark first and then ends what has the cable open. Without a lock the console is open.
- Astrid has no tool that changes the lock, and takes no spoken request while the phone is locked. With "Run commands" on she has root, so on the
  open phone she could still remove it if asked to.
- A car that was allowed before keeps its map while the phone is locked. A new car has to be allowed on the open phone.
- The cube is dealt evenly from all 14,515,200 possible ones, anew whenever the screen wakes and after each try.
- The screen says "No emergency calls", because there are none.

## What it may and may not do with radio
- It listens. It never captures traffic, disconnects, spoofs, jams, cracks or joins what is not yours.
- No hardware address is written to memory. Personal devices without a name are only counted by kind.
- Signs of a hacking tool are signs, not proof, and the text says so. A plain deauth attack against other
  people cannot be seen: this Wi-Fi chip has no monitor mode. Drops of this phone's own link are counted.
- Mesh positions are shown live and not kept, so the record cannot be used to follow a person.
- Astrid answers on a mesh channel only where you allow it, only when named, at most once a minute and 20 an
  hour, marked "(AI)". That answer comes from a separate request with no tools, memory, location or chat.

## Where things are kept (`/var/vault` is encrypted)
| What | Where |
|---|---|
| Memory, one file a day, one moment a line (JSON) | `/var/vault/Memory/YYYY-MM-DD.jsonl` |
| Mesh messages and pairing keys | `/var/vault/Mesh/` |
| Sound map: time, place, level, kind of sound; never audio | `/var/vault/Sound/sound-map.csv` |
| Words: time, place, one word or kind of place, how often; never sound or sentences | `/var/vault/Words/words-*.csv` |
| Wardriving logs (WiGLE CSV), with access points' addresses | `/var/vault/Drives/drive-*.csv` |
| Streets, one square of 0.05 degrees a file, fetched once: where the phone has been | `/var/vault/maps/streets/` |
| The same for the area kept ahead of time, and the view of both from far away. Not in the backup | `/var/vault/maps/area/`, `/var/vault/maps/far/` |
| The certificate shown to cars, made on the phone | `/var/vela/car/` |
| SimpleX profile and messages | `/var/vault/SimpleX/` |
| Texts, one file for each number (its name is the number in hex), and until when each was read. Not in the backup | `/var/vault/Texts/` |
| The backup's key, its log and its git folder | `/var/vault/Backup/` |
| Where home is, from a satellite fix only | `/var/vault/home-at` |
| Photos | `/var/vault/Pictures/` |
| When and where each photo was taken, and what the camera recognised | `/var/vault/Photos/photos.csv` |
| Settings | `/var/vela/settings` |
| Pages and cookies of the browser, the last 12 sites. Not in the backup | `/var/vault/Web/`, `/var/vault/web-recent` |
| The lock in use, passcode and pattern as slow hashes, wrong tries | `/var/vela/lock` |
| The cube's places and number. Not in the backup, not on the USB drive | `/var/vault/Lock/cube` |

"Move to a computer" shares Memory, Pictures, Drives and Sound as a USB drive. The drive is a copy in RAM; when it is
ejected, what you moved off it can be deleted from the phone.

## The sound map
The microphone gives one level a second (A-weighted) and one word for what it hears; the sound is overwritten at once.
YAMNet (Google, Apache 2.0) runs in `ear.rs`; `ear.py` makes `ear.bin` and `ear.txt` from Google's file. Places are cells
of about 20 m. A later visit moves the old value, which never weighs more than two minutes. The microphone runs only after
Start mapping, and rests when the phone stays put; the gold microphone in the status bar shows when it is on.
The scale is not calibrated: `offset()` in `sound.rs` assumes a silent room is about 29 dB. "Match a sound meter" corrects it.

## Offline maps
`streets.rs`. `keep` fetches one square a second at most around the last known place, nearest first, and waits twice as long after every failure in a row, from 10 seconds to 20 minutes. From far away the map
reads `far/`, one small file for 10 by 10 squares with main roads, large water and towns only, so 60 miles draw in about 5 ms. `deck/region.py` makes the same squares from
an OpenStreetMap file. `the_server_and_the_file_agree` compares both ways. For people: [MAPS.md](MAPS.md).

## The car screen
`vela-car` (C++, `vela-rs/vela-car/car.cpp`) speaks the protocol; `car.rs` draws. They share one socket: words go up (`touch 0 45 240`, `night 1`, `gone ...`), one picture of
800 x 480 goes down for each `next`. The port gets an extra USB function that answers when a car asks for an accessory, then shows itself as one (18d1:2d00), and returns when the car is gone.
- **Nothing before you allow it.** Until a car is allowed on the phone it gets an empty screen. It is known by the make, model and number it gives. That can be imitated, so it keeps out strangers' cars and rentals, not someone who copies yours.
- **Our own certificate**, made on the phone at the first start. Never add Google's key or one taken from an app: a car that wants it (status -3) is told apart and named.
- **For a glance:** four pages, large buttons, no lists to scroll, no typing, the red warning only for hacking tools.
- **Speed on the phone:** 6 ms to draw, 2 ms to change colours, 6 ms to encode. Larger car screens get the same picture enlarged.
- `python3 os/test/headunit.py usb` plays the car and checks every step.

## Words
`words.rs`, `words.txt`, `tongues.txt`, `places.txt`, and the program `vela-words` (whisper.cpp with the "tiny" speech model).
- **Off until someone starts it**, off again after a restart. The first tap says what it does and that some places require everyone's consent. The microphone sign in the status bar shows while it listens and leads to the stop button.
- **It cannot follow a conversation.** Six seconds of sound at a time go to the model by a pipe, only while the ear (`ear.rs`) hears people. The text that comes back is compared at once with two fixed lists and thrown away with the sound. What is not on a list ends there: names, numbers, sentences, and subjects such as health, money, politics or religion, which are left off the list on purpose. Keep it that way when adding words.
- **A word is written down once it was heard twice in a spot of about 100 metres.** Order is never kept. Files: `Words/words-YYYY-MM-DD.csv`, one line per hearing with the total so far.
- **Kind of place:** `places.txt` holds announcements ("bag per tray", "with your order") and the network names that would fit. A fitting network nearby makes it `confirmed`; otherwise the screen says "Probably".
- **It stays out of the way.** `vela-words` keeps to the six slow cores at the lowest priority and rests as long as it worked. It stops for the camera, for Astrid's voice, and at 15% battery without a charger. After a minute without speech the model leaves memory.
- **Languages:** the model (`ggml-tiny-q5_1`, multilingual, in `/usr/share/vela/words.bin`) recognises the language by itself. It writes well and translates badly, so Spanish, French and German are written as spoken and matched with `tongues.txt`, which holds the English for each word; the cloud shows both. Any other language goes through the model's own translation, and only what it is sure of counts: Hindi, for one, is recognised but rarely sure enough. To add a language, add its lines to `tongues.txt`.
- Build: `vela-rs/vela-words/build.sh <whisper.cpp> <work folder>`. The phone's cores have no dot-product instructions.

## The backup to GitHub
`backup.sh` runs git on the vault itself, so the repository holds the same files at the same paths and is all the screens
need. It adds six folders and nothing else: Sound, Drives, Memory, Photos (the list of pictures, not the pictures), Words, maps/streets. The repository's name comes from
`/var/vault/Backup/repo`, else `/etc/vela/backup-repo`. The phone made its own key; the public half is a deploy key
of that one repository. It uploads only while GitHub answers "not found" to a stranger, and only to GitHub's pinned server keys.
A phone whose vault was wiped needs a new key: `dropbearkey -t ed25519 -f /var/vault/Backup/key`, then add its public half as a deploy key.

A crash can leave git's own files empty, and then every try fails. `backup.sh` puts such a copy aside as `Backup/repo.git.damaged`
and carries on from GitHub, so no history is lost. If GitHub cannot be read at that moment it waits. Git writes each file through
to storage (`core.fsync committed`).

## Messages (SimpleX Chat)
`simplex.rs` starts the project's own `simplex-chat` (package 7.1.10, AGPL-3.0, github.com/simplex-chat/simplex-chat) from `/usr/lib/simplex` and talks to it on
127.0.0.1:5225. That port has no password: every program on the phone can use it. It starts only once a name was chosen,
ends with the interface, and costs about 93 MB of memory and 1% of one core. `VELA_SIMPLEX=<folder> <test program> two_people_talk` tests it for real.
Someone who asks to connect through the address arrives as a contact without a connection (`state: "ask"`); it stays on the home screen until answered.
`someone_asks_to_connect` tests that way for real. Letters the fonts lack (emoji, other scripts) show as a grey block.

## Camera: light and focus
The kernel has no driver for the rear lens, so `vela-camview/src/focus.rs` talks to its chip itself (LC898219XI, address 0x72 on `/dev/i2c-3`; power from
pin 2 of the PM660L, held through `/dev/gpiochip*`). The position is 12 bits with a sign in 0x84 and 0x85, **high byte first**, useful from about -500 to +770.
The public driver sends the two bytes the other way round, and the lens jumps. The chip has power only while the sensor runs.
First the light is set, then the lens looks through its whole way (11 stops, then 5 around the best), about 3 seconds. It looks again when the picture is no longer
sharp or shows something else, and waits longer after each look in vain (darkness, a bare wall). What it last saw is in `/run/vela-view-focus.log`.
Exposure goes up to 1/18 s, then up to ISO 400, then up to 1/9 s, then up to ISO 800. A finger on the picture measures light and focuses there; - and + are half stops.
The front camera has no lens to move: a finger sets only the light. `/run/vela-view-cmd` takes `shoot`, `stop`, `focus X Y` and `bright 1`.

## Scanning a code
"Scan a code" on Messages and on "Add a channel", and "Add an eSIM", open the rear camera as `vela-camview scan`. It searches each picture for a QR code
(`vela-camview/src/code.rs`: every size and level, any turn), by turns the whole picture and its middle in full detail, and leaves the text in
`/run/vela-view-code`. The screen (`coded` in `main.rs`) accepts only what was asked for: `simplex::coded` a SimpleX link, `mesh::coded` a
Meshtastic channel link, `cell::coded` an eSIM code (`LPA:1$server$code`). It shows what it read and asks; only "Connect" or "Add" hands it on. Any other code is named as the wrong kind,
and its content is neither shown nor opened. While scanning, exposure follows the brightest parts, so a code on a glowing screen is not burnt out.
The lens focuses by itself here too. Not read: mirrored codes, Kanji, texts split over several codes, and very long links (over about 1000 letters) at a steep tilt.

## Browser and Wi-Fi sign-in
`web.rs` is the screen, `vela-rs/vela-web` starts the engine: Chromium's own windowless build from Alpine Linux, one file (`/var/vela/web.sqsh`, 179 MB, made by
`install.sh`, on the data partition and so not part of an image). The two speak Chromium's DevTools protocol over a pipe; no port is opened. The engine draws a page and sends JPEG
pictures, `jpeg.rs` unpacks them, touches and keys go back. It starts with the first page and ends 3 minutes after the browser was left.
- **Locked in.** `vela-web` gives the engine its own file system (its file, an empty `/tmp`, `/var/vault/Web`), its own user (1500), process and mount space, at most 1400 MB, no
  privileges, and Chromium's own sandbox inside that. Routing rules for user 1500 keep it off every address of the phone itself, so no web page reaches the services there (SSH, the
  desktop's port, SimpleX). `vela-web` tries the door before it starts the engine, and does not start if it is open.
  The phone boots inside a chroot, in which the kernel refuses user namespaces; so `vela-web` moves its root over `/` instead of a second chroot, or Chromium finds "no usable sandbox".
- **Sharpness against speed.** The engine draws at 2.0 of 2.7 and `stretch` fills the width: about 21 pictures a second while scrolling instead of 12, measured with a finger that moves
  120 times a second. The graphics chip is not used.
- **Typing.** A script in a space of its own (pages cannot see it) tells when a text field or a list was touched, and only after a real touch. It needs `Runtime.enable`; without it the
  line back is missing on every page after the first. Lists open as a page of this phone, questions of a page as its sheet, named by the site that asks.
- **Certificates.** A site that cannot prove who it is shows a warning; "Open anyway" holds for that one site until the page is closed. The engine reports the refusal only as "aborted",
  so the reason is taken from `Security.certificateError`. A site without encryption is opened only by its own button, never silently.
- **Sign-in on open Wi-Fi.** While Wi-Fi is up the phone asks `http://detectportal.firefox.com/success.txt` (Mozilla's, made for this): any other answer means the network wants its own page. Only if
  there is no answer at all it asks `captive.apple.com`. Then "Sign in" shows on Home and on the Wi-Fi page, and opens by itself if you have just joined there. That page runs with an empty,
  throwaway memory: no cookies in, none kept.
- **What it keeps:** pages and cookies in `/var/vault/Web` (encrypted, not in the GitHub backup), the last 12 sites in `/var/vault/web-recent`. "Delete what the browser remembers" removes both.
- **Not there yet:** sound, saving files, uploads, several tabs side by side, and letters outside Latin, Greek and Cyrillic (the only font is Open Sans).

## Mobile data and eSIM
`vela-rs/vela-cell` does the work, Settings > Mobile data (`cell.rs`) shows it. `init` runs `vela-cell run`: it reads what you chose from `/var/vela/cell`
(`on`, `sim` 1 tray or 2 eSIM, `apn`, `name`) and writes what happens to `/run/cell`. The modem is asked over QRTR (`qmi.rs`), the packets go through
the IPA: `rmnet_ipa0` is the hardware, `rmnet0` on it is channel 1 (raw IP, QMAPv4). `init` attaches the IPA before the modem starts; its driver counts on that.
- **Wi-Fi first.** The mobile route has metric 900, and the kernel skips Wi-Fi's while Wi-Fi is down. The DNS servers are changed with it, and `/run/metered` is there
  while mobile data is in use. Backups and map squares ask for a Wi-Fi name, so they wait.
- **Closed doors.** SSH (22) and the desktop's port (7731) listen everywhere. Two routing rules drop whatever arrives on `rmnet0` for a port below 32768. If they
  cannot be set, there is no mobile data. IPv6 is off on `rmnet0`; an operator that gives only IPv6 does not work yet.
- **eSIM.** `lpac` 2.3.0 (AGPL, its own program, `os/src/lpac.patch` mends its text interface) speaks to the chip through `vela-cell` and to the server through BusyBox. The
  server has to prove itself with the mobile industry's own root certificate (`gsma-ci.crt`). Before the code is used, a rehearsal without it checks chip, network and server.
  The code is passed in a file only root can read, deleted at once, and never shown or logged. The modem falls back to the tray at every start; `vela-cell` changes it again.
- **Several eSIMs.** One is in use at a time. `vela-cell use N` changes to another; the page lists them from `/var/vela/esims` (names only), so looking does not wake the chip.
- **Not every eSIM fits.** Tello (on T-Mobile) loads and works without an APN: 39 Mbit/s measured, and it takes over 2 to 8 seconds after Wi-Fi is gone. Truphone's public Speedtest profile installs (`euicc-manual.osmocom.org`, known test profiles: free, as often as you like, good for testing the loader). The chip (G+D, profile package 2.0) refused a Nomad profile twice with the same answer: "PE processing error", SIMalliance status 10
  (feature not supported) at element 10. `lpac notification dump N` holds that report. The same code may be tried again on the same phone as long as the server
  hears neither a cancellation nor the failure report, so neither is sent. `lpac.patch` also sends the real model (first 8 digits of the IMEI) and radio releases.
- **The ends of the data path** are named as the modem sees them: it receives at the IPA's `tx_endpoint_id` and sends to `rx_endpoint_id`. The wrong way round everything
  connects, but no packet comes back, and the kernel says "unexpected tagged packet from endpoint 2". The modem takes this once per start.
- **Turned away.** A network that refused the SIM (LTE cause 15, for example) is asked again only after the radio was off: at once, then after 2, 4, 8 up to 32 minutes.
  BetterRoaming is refused by Verizon and T-Mobile where this was tested, and works on AT&T. An access point (APN) belongs to one SIM and is dropped with it.
- **Connected, but no page loads:** names resolve and connections open, yet the piece that completes a request is never confirmed. Then the operator is holding the traffic,
  probably because no data is left on the plan. The phone still shows the network as connected, and Tailscale tries all its relays, about 0.8 MB in half a minute.
- **Testing without losing the phone:** stop `vela-wifi` and `wpa_supplicant` with `kill -STOP`, take `wlan0` down, and have a background job undo both.
- By hand: `vela-cell` (state), `slots`, `esims`, `lpac chip info`, `raw <service> <message> <number=hex>` for one question to the modem.

## Texts (SMS)
They sit at the top of Messages (`sms.rs`) once mobile data is on or a text is there. `vela-cell run` also listens for them, awake or with the screen off.
- **Coming in.** As it starts, the modem hands texts to whoever listens and keeps none. `vela-cell/src/sms.rs` tells it to keep them in its memory and to say so (service 5,
  message 0x32). Each is fetched, its pieces are joined, and it is written through to `/var/vault/Texts`. Only then is the modem's copy deleted. While the encrypted storage is
  shut, texts wait in the modem. One that lacks a piece is shown after an hour with "…" in the gap. `/run/texts` changes whenever there is something new to show.
- **Going out.** `vela-cell text <number>` takes the words from stdin, where no list of programs shows them. It says "sent" once the network took the text, not when it arrived.
- **The format** (3GPP 23.040) is in `vela-cell/src/texts.rs`, which `vela-gfx` uses too. 160 letters fit into one text, 70 when one of them is outside the network's alphabet (a "`" or an emoji does
  it). Ten digits are taken for a North American number.
- **Links** are only opened from a row that names the site. The browser opens them.
- **Not yet:** pictures and group messages (MMS) arrive only as a line that says so. There are no names for numbers. Mobile data has to be on, because the modem falls back to the tray at every start.
- **Measured** with Tello: "BALANCE" to 800 was taken in about 1 second, the answer was on the screen after 5. Texts to 911 were never tested. With no network the text is marked "not sent" at once.

## Starting up

The boot animation ("first light", `vela-rs/boot-splash`) runs in the initramfs from 1.7 s after the kernel starts. A gold
spark splits in two lights, one draws the ring and one the hexagon of the mark, they meet in the core, and a thread drops to
the ground where the grid of the Home map wakes. Then the mark glides to where Home shows it, over the same grid. Its last
position and the camera are copied from `scene.rs` (`block`): move Astrid there, and `HOME` and `ground` must follow (a test
checks the sums). `killall boot-splash` means "finish and hand over"; the rootfs `init` sends it and waits at most 3 s.

Installed: `build/boot_b-2026-12-25.img` on `boot_b`, since 2026-12-26 `build/rootfs-2026-12-26b.sqsh` on `system_b` (both read back from the phone).
The phone makes a new SSH key at every start; compare it over USB (`dropbearkey -y -f /run/ssh/hostkey`) before trusting it.
The way back is `build/rootfs-2026-12-26a.sqsh` on `system_b`, with `fastboot flash`; it does not show texts, the rest is the same. The image's own `init` is older than the one in `os/rootfs`: add changes to it, never copy the file over it.
What is installed can be read back from the running phone: `system_b` is a squashfs whose length is the 8 bytes at offset 40, rounded up to 4096.
The bootloader takes one try away with every start and gives up on a slot at none, unless it is marked good. `init` runs
`vela-gfx good` (`slot.rs`) after a minute of living screen: one bit in the partition table, written to the backup copy first.
Flashing clears the mark and gives 3 tries; `fastboot set_active b` gives 7.

The Wi-Fi chip has no address of its own. `init` keeps the first random one in `/var/vela/wlan-mac`; the Bluetooth address is
made from it, so deleting that file ends every pairing. A radio that turns down its saved key twice is asked for a new code.
Its firmware can crash. The link then still looks connected, but nothing goes through and no network is heard, and the kernel does not notice. `vela-wifi`
asks for a scan when the router stays silent; answers -19, -100 or -108 mean a crash. Only a new start of the modem
helps (the Wi-Fi runs on it), and **stopping the modem on a running phone freezes the whole phone about every second time** (4 of 9 tries on 2026-12-26; the kernel
says "port failed halt" just before). So the phone itself starts anew, about 50 seconds, once the screen is off and at most once an hour. `/run/wifi-reset.log`
and `/run/wifi-crash.log` say what happened. After a test that may freeze the phone, `echo b > /proc/sysrq-trigger` from a program started before often still works.
Never read `/sys/kernel/debug/gpio`: it touches protected pins and one core hangs for good.

## Code (`vela-rs/vela-gfx/src`)
`web.rs` browser and Wi-Fi sign-in, `jpeg.rs` its pictures. `gfx.rs` canvas, fonts, logo. `scene.rs` the map and the globe. `ui.rs` and `meshui.rs` screens, pure functions
of state. `main.rs` loop, touch, actions. `sys.rs` phone state and Wi-Fi. `radio.rs` Bluetooth, NFC, towers,
suspicious devices. `kinds.rs` what a thing is and how it looks. `mesh.rs` the Meshtastic link: Bluetooth, pairing, protocol, QR invites. `world.rs` feeds.
`memory.rs` the record and the orb. `detail.rs` and `facts.rs` the page about one thing. `drive.rs` wardriving. `streets.rs` street maps from OpenStreetMap.
`sound.rs` and `ear.rs` the sound map. `words.rs` the word cloud. `simplex.rs` and `simplexui.rs` private messages. `sms.rs` texts. `backup.rs` and `backup.sh` the backup. `car.rs` the car screen. `lock.rs` the screen lock. `usb.sh` the USB drive. `card.rs` cards.
`cargo test -p vela-gfx --target aarch64-apple-darwin` draws every screen on the Mac into `$VELA_SHOTS`, and
runs the mesh link against a made-up radio, and reads back codes that were turned, blurred and shaded. The camera is its own program, `vela-camview`. Fonts are rebuilt with `vela-gfx/fonts.py`.

## Fetching from the internet
Every program fetches with `busybox wget`. Alpine's build hands HTTPS to `/usr/bin/ssl_client` (OpenSSL), which checks the certificate and
the name against `/etc/ssl/certs/ca-certificates.crt` and gives nothing when either is wrong. Another busybox build may not check at all, so
after changing busybox run `VELA_NET=1 <test program> only_proven_servers` on the phone. Never use `http://` for anything on the internet, nor
`--no-check-certificate`. The desk bridge is plain HTTP to a tailnet address: Tailscale encrypts it.

## Sources shown on the World screen
All free and without a key: USGS, NASA EONET, NWS and SWPC, IODA (internet outages), wheretheiss.at, BBC and
Al Jazeera headlines, adsb.lol (ODbL), Fintraffic digitraffic.fi (CC BY 4.0;
ships in the Baltic only, no free worldwide ship feed exists without a key), NOAA buoys. Map: Natural Earth. Streets: © OpenStreetMap contributors (ODbL), through overpass-api.de, which learns the square asked for.
Without a satellite fix in the last hour, ipwho.is judges the place from the network address (1,000 requests a day are free; this screen asks every ten minutes while it is lit, every minute while no feed answers).

## Two traps in this phone's hardware
- Bluetooth must be switched on through the kernel's manager (mgmt Set Powered). Switched on with the old ioctl, the
  kernel leaves out its pairing service and no protected link can be made.
- The front camera's driver talks to the sensor before it is awake. `vela-camview` powers it first. The rear sensor
  reads out turned by 180 degrees, so both pictures need the same quarter turn clockwise.
