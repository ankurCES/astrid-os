<div align="center">

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/images/astrid-light.svg">
  <img alt="Astrid" src="docs/images/astrid-dark.svg" width="260">
</picture>

# Astrid OS

**Your laptop, your phone and your radios as one system that runs on hardware you own.**<br>
Say or type what you want, and the computer opens it, does it or makes it.

<a href="https://github.com/ankurCES/astrid-os/releases"><img alt="Latest release" src="https://img.shields.io/github/v/release/ankurCES/astrid-os?include_prereleases&sort=date&style=flat-square&labelColor=0b0c10&color=3d4354"></a>
<a href="LICENSE"><img alt="License" src="https://img.shields.io/github/license/ankurCES/astrid-os?style=flat-square&labelColor=0b0c10&color=3d4354"></a>
<a href="https://github.com/ankurCES/astrid-os/commits/main"><img alt="Last commit" src="https://img.shields.io/github/last-commit/ankurCES/astrid-os?style=flat-square&labelColor=0b0c10&color=3d4354"></a>
<a href="https://github.com/ankurCES/astrid-os/stargazers"><img alt="Stars" src="https://img.shields.io/github/stars/ankurCES/astrid-os?style=flat-square&labelColor=0b0c10&color=3d4354"></a>

<img alt="Arch Linux" src="https://img.shields.io/badge/Arch%20Linux-1793d1?style=flat-square&labelColor=0b0c10&logo=archlinux&logoColor=white">
<img alt="Wayland" src="https://img.shields.io/badge/Wayland-3d4354?style=flat-square&labelColor=0b0c10&logo=wayland&logoColor=white">
<img alt="Rust" src="https://img.shields.io/badge/Rust-3d4354?style=flat-square&labelColor=0b0c10&logo=rust&logoColor=white">
<img alt="Qt 6 and QML" src="https://img.shields.io/badge/Qt%206%20and%20QML-3d4354?style=flat-square&labelColor=0b0c10&logo=qt&logoColor=white">
<img alt="Python" src="https://img.shields.io/badge/Python-3d4354?style=flat-square&labelColor=0b0c10&logo=python&logoColor=white">
<img alt="CUDA" src="https://img.shields.io/badge/CUDA-5b8a00?style=flat-square&labelColor=0b0c10&logo=nvidia&logoColor=white">
<img alt="Blender" src="https://img.shields.io/badge/Blender-3d4354?style=flat-square&labelColor=0b0c10&logo=blender&logoColor=white">
<img alt="Tailscale" src="https://img.shields.io/badge/Tailscale-3d4354?style=flat-square&labelColor=0b0c10&logo=tailscale&logoColor=white">

<a href="#astrid-os-for-laptops"><img alt="Laptop x86_64" src="https://img.shields.io/badge/Laptop-x86__64-e2bd6c?style=flat-square&labelColor=0b0c10"></a>
<a href="#install-the-phone"><img alt="Phone Pixel 3a" src="https://img.shields.io/badge/Phone-Pixel%203a-e2bd6c?style=flat-square&labelColor=0b0c10"></a>
<a href="#uconsole"><img alt="Cyberdeck uConsole" src="https://img.shields.io/badge/Cyberdeck-uConsole-e2bd6c?style=flat-square&labelColor=0b0c10"></a>
<a href="#cardputer"><img alt="Pocket Cardputer" src="https://img.shields.io/badge/Pocket-Cardputer-e2bd6c?style=flat-square&labelColor=0b0c10"></a>
<a href="#cardputerzero"><img alt="Pocket CardputerZero" src="https://img.shields.io/badge/Pocket-CardputerZero-e2bd6c?style=flat-square&labelColor=0b0c10"></a>
<a href="#desktop-app"><img alt="Mac Astrid Deck" src="https://img.shields.io/badge/Mac-Astrid%20Deck-e2bd6c?style=flat-square&labelColor=0b0c10"></a>
<a href="#tv-app"><img alt="TV Astrid Screen" src="https://img.shields.io/badge/TV-Astrid%20Screen-e2bd6c?style=flat-square&labelColor=0b0c10"></a>

[Laptop](#astrid-os-for-laptops) · [Devices](#devices) · [Film](#film) · [It only listens](#it-only-listens) · [Quick start](#quick-start) · [Troubleshooting](#troubleshooting) · [Contributing](#contributing-and-licence)

</div>

<picture><source media="(prefers-color-scheme: light)" srcset="docs/images/laptop-work-light.jpg"><img alt="The desktop: code in the middle, a terminal and files at rest beside it, islands above" src="docs/images/laptop-work-dark.jpg"></picture>

## Astrid OS for laptops

A complete Linux system, based on Arch, with a desktop of its own. There is no dock, no start menu and no desktop full of icons. One thing stands in the middle, the others rest beside it, and you ask for what you want.

| The Line: type it or say it | Quick actions in an island |
| --- | --- |
| <picture><source media="(prefers-color-scheme: light)" srcset="docs/images/laptop-line-light.jpg"><img alt="The Line with what it found" src="docs/images/laptop-line-dark.jpg"></picture> | <picture><source media="(prefers-color-scheme: light)" srcset="docs/images/laptop-quick-light.jpg"><img alt="Mail, and the quick actions with theme, performance and battery" src="docs/images/laptop-quick-dark.jpg"></picture> |
| **Music and messages** | **All Flares from afar** |
| <picture><source media="(prefers-color-scheme: light)" srcset="docs/images/laptop-middle-light.jpg"><img alt="What plays, and messages as cards" src="docs/images/laptop-middle-dark.jpg"></picture> | <picture><source media="(prefers-color-scheme: light)" srcset="docs/images/laptop-afar-light.jpg"><img alt="Four places with their windows" src="docs/images/laptop-afar-dark.jpg"></picture> |
| **The world: your devices and what they heard** | **The lock screen** |
| <picture><source media="(prefers-color-scheme: light)" srcset="docs/images/laptop-world-light.jpg"><img alt="A made-up town with the ways of a phone" src="docs/images/laptop-world-dark.jpg"></picture> | <picture><source media="(prefers-color-scheme: light)" srcset="docs/images/laptop-lock-light.jpg"><img alt="The time and a field for the password" src="docs/images/laptop-lock-dark.jpg"></picture> |

*Every picture shows made-up people, places and data. They follow your own light or dark setting, as the desktop does.*

| Part | What it does |
| --- | --- |
| **The Line** | Super+Space finds programs, files, mail, tabs and settings. Hold it and speak instead. What it does not find, it asks Astrid |
| **Islands** | Three small islands float at the top. Left: the window and its Flare. Middle: the time, music and messages. Right: Wi-Fi, Bluetooth, microphone, camera, light or dark, stay awake, performance, battery. Press one and it opens |
| **Light and dark** | One switch for everything: the desktop, terminals, Firefox, GTK and Qt programs, while they run |
| **Flares** | A place of its own for each project, with its windows, files, chat and, if you like, a GitHub repository. It is as you left it, also after a restart |
| **Pieces** | Small tools that Astrid makes while you wait, from live data or your files. They stay beside your work, and you can change them by asking |
| **Mail, files, code, notes** | In one kind of window, with the same keys everywhere. Mail sorts itself into who waits for you and what can wait |
| **Astrid** | The assistant in the system. She runs programs, edits files and works in Firefox and Blender. What needs the rights of the system waits until you hold Super+Y |
| **Films** | Ask for one. Words, numbers, products and logos become a short film in a minute or two. For figures that act, Astrid builds characters, sets, light and sound in Blender, and both go into one film |
| **From your phone** | Look at the laptop or work on it from a browser, over Tailscale and only for devices you let in. The laptop shows who is there |
| **The way back** | Every change of the system keeps the state before it, and one command returns to it |

Programs of others run as on any Linux: from Arch's repositories, from Flathub, and older ones over X11. NVIDIA's driver and CUDA are included, and the performance mode is one press away.

### Put it on a laptop

**[The guide](laptop/GUIDE.md) goes through all of it**, from the empty stick to the first hour, Secure Boot and the way back when something goes wrong. In short:

It is built and used on one machine, an Acer Predator with Intel and NVIDIA graphics, and tested in virtual machines. Other x86_64 laptops with UEFI are untested. There is no ready image to download: you build your own, on a Linux computer with Docker or Podman. First the window engine, then the image:

```bash
sudo laptop/field/build.sh
```

```bash
sudo laptop/build.sh
```

The image holds nobody's keys, names or networks; the build looks for them at its end. Then write it to a USB stick on a Mac (without a name it only lists the sticks), and start the laptop from it. **Installing erases the laptop's disk.** A short tour at the first start shows the rest.

```bash
laptop/write-stick.sh
```

`os-sys update` brings new programs, and new versions of the desktop once they are published, signed. A change that does not start takes itself back after two tries.

The assistant's core comes from a repository of its own that is not public yet. Without it the desktop works, but nobody answers your questions. More: [the plan](laptop/PLAN.md), [how the desktop is put together](laptop/os/README.md), [the window engine](laptop/field/README.md).

## Devices

| Device | Runs | What it does | State |
| --- | --- | --- | --- |
| **x86_64 laptop**<br>Acer Predator PHN16S-71 | [Astrid OS for laptops](#astrid-os-for-laptops) | The desktop above | In use. You build the image yourself |
| **Google Pixel 3a**<br>`sargo` | [Astrid OS](#install-the-phone) | Linux instead of Android. Maps networks, towers, satellites, aircraft and sound; offline streets, camera, browser, mobile data over eSIM, text messages, mesh radio, an assistant, and its own screens in a car | In daily use |
| **ClockworkPi uConsole**<br>with a CM4 and the 4G module (SIM7600G-H) | [Astrid uConsole](#uconsole) | A cyberdeck for the road and the lab: the map worked with keys, serial, flashing and network tools, Firefox, mail, music, code, and an assistant that asks first | [Card image](https://github.com/ankurCES/astrid-os/releases/tag/uconsole-2026-12-27) |
| **M5Stack CardputerZero**<br>with the Cap LoRa-1262 | [Astrid CardputerZero](#cardputerzero) | Maps, photos, video and mesh messages in the hand, the whole deck on HDMI | [Card image](https://github.com/ankurCES/astrid-os/releases/tag/cardputerzero-2026-12-26) |
| **M5Stack Cardputer-Adv**<br>with the Cap LoRa-1262 | [Astrid Cardputer](#cardputer) | A pocket companion: Wi-Fi, Bluetooth, mesh radios, satellites, loudness | [Firmware](cardputer/firmware-2026-12-26.bin) |
| **Mac** | [Astrid Deck](#desktop-app) | Everything that was heard as a 3D map: search in plain words, patterns, cameras, [WiGLE files](#wi-fi-surveys-from-any-phone) from any phone | In daily use |
| **Android TV or projector**<br>built for an Anker Nebula | [Astrid Screen](#tv-app) | The TV's home screen, and the deck's picture on the wall | Works |
| **Meshtastic radio**<br>tested: Heltec V3 | its own firmware | Connects to the phone over Bluetooth | Works |

Other small devices can join over the same cable and the same few lines of text: [docs/DEVICES.md](docs/DEVICES.md).

## Film

<div align="center">

[![Watch the film: This Old Phone Maps Every Signal Around You](https://img.youtube.com/vi/C_CkUOuInqU/maxresdefault.jpg)](https://www.youtube.com/watch?v=C_CkUOuInqU)

**[This Old Phone Maps Every Signal Around You, on YouTube](https://www.youtube.com/watch?v=C_CkUOuInqU)**

</div>

## How the devices work together

Each device listens to what is broadcast around it and remembers it with time, place and strength. The Mac, the uConsole and the CardputerZero rebuild the ground from that. Everything stays on hardware you own.

```mermaid
flowchart LR
  A[Around you<br>Wi-Fi, Bluetooth, towers,<br>satellites, aircraft, sound] -->|only listens| P[Phone<br>Astrid OS]
  P -->|USB cable| D[Mac<br>Astrid Deck]
  A -->|only listens| K[Cardputer]
  K -->|USB cable| D
  A -->|only listens| Z[CardputerZero<br>with its own deck on HDMI]
  Z -->|USB cable, or your<br>private GitHub repository| D
  A -->|only listens| U[uConsole<br>with its own deck and a lab]
  U -->|your private GitHub repository| D
  U -.->|questions, optional| L
  P -->|your private GitHub repository| D
  D -->|adb on your network| T[TV or projector<br>Astrid Screen]
  P -.->|USB cable, experimental| C[Car<br>its own screen]
  P <-->|Tailscale, optional| D
  P -.->|questions, optional| L[Language model]
  P -->|your private GitHub repository| X[Laptop<br>Astrid OS]
  X -.->|questions, optional| L
```

## It only listens

This is the rule the project is built on, not a setting.

- **No attacks.** It does not join, jam, imitate, crack or intercept anything, and has no hidden switch for it. Changes that add this are not accepted.
- **The lab is for what is yours.** The uConsole can connect to Bluetooth devices, serial ports and machines in your network, because that is what a lab needs. It does so when you press a button or say yes, never by itself, and its assistant refuses tools that disturb or break into the radio of others.
- **No contents.** It keeps what is broadcast to everyone: names, addresses, strength, time, place. It never reads messages or traffic of others.
- **On the mesh it speaks only for you.** The CardputerZero can write to other Meshtastic radios. It stays silent until you send your first message, and reads only what is said to everyone or to you.
- **Nothing is recorded by itself.** The CardputerZero films with sound, but only when you start it, and a red mark stays on its screen until you stop it. Filming and recording people is forbidden without their consent in many places. Apart from that the sound map keeps decibels and one word for the kind of sound. The word cloud is off until you start it, keeps single everyday words from a fixed list, and never sentences.
- **It warns.** It recognises hacking tools, trackers and copied networks near you.

Logging networks, listening for words and taking pictures are regulated differently from place to place. You are responsible for following the law where you are. What you collect shows where you have been: treat it as private.

## Latest updates

| When | What is new |
| --- | --- |
| 2027-01-02 | **Laptop: films, light and heavy**: the command `reel` draws web pages with three.js, HTML and CSS as films with real materials, soft shadows and blur, in a minute or two. The Blender tools have better faces, fur, robots and acting. One film can mix both, and a skill chooses the lighter tool for each shot |
| 2027-01-02 | **Laptop: a real head on the lock**: until the camera finds you, the tiles of the diamond lie on the 3D head of nobody, seen from above and then from the front |
| 2027-01-01 | **Laptop, for others**: an image without anybody's keys, a tour at the first start, signed new versions, a system that goes back by itself when a change does not start, Secure Boot with its own keys, and [a guide](laptop/GUIDE.md) |
| 2027-01-01 | **Laptop: the lock that sees you**: the diamond of the logo falls apart into tiles that lie on the face in front of the camera (colours while it looks, green for the right one, red for anyone else); unknown faces kept with time for you alone, behind Super+Y |
| 2027-01-01 | **Laptop: music, living wallpaper, glass and face unlock**: a player for YouTube Music/Apple Music in the middle island; a 3D object drawn in letters behind windows and on the lock, made on the spot; a glass switch beside light/dark for every window, island, card and panel; the infrared camera opens the lock (never a photo; password always works) |
| 2027-01-01 | **A new look for the laptop**: islands instead of lines, messages as cards, light and dark for every program, camera and microphone switches, and it stays awake with the lid closed while Astrid works or the page is open |
| 2026-12-28 → 30 | **Astrid OS for laptops**: ISO (x86_64, Arch base, UEFI stick/install) with the field window engine, the Line, Flares, Pieces, sheets, web/Blender hooks |
| 2026-12-27 | The uConsole as a daily tool: a home screen, Firefox in Astrid's looks, sign-in pages of open Wi-Fi, notes, code, SSH and remote desktops, **Flares** (projects with tasks and an optional GitHub repository), recording of your own network's traffic, Tailscale, speech with a Bluetooth headset, music and videos, a mail inbox that sorts itself, and a position from networks when no satellites are heard. In the deck: Timeline, Contacts, Channels, Traffic and Flares, and a [door for agents (MCP)](#let-agents-ask-mcp) |
| 2026-12-27 | **Astrid uConsole**: a fourth device, a card image for the ClockworkPi uConsole (CM4). The deck with arrow keys, a lab with serial, USB, Bluetooth and network tools, and an assistant on [Microsoft FreeHand](https://github.com/microsoft/FreeHand) that runs the system and asks before it changes anything: [uConsole](#uconsole) [Card image](https://github.com/ankurCES/astrid-os/releases/tag/uconsole-2026-12-27) |

<details>
<summary>Earlier</summary>

| When | What is new |
| --- | --- |
| 2026-12-26 | **Astrid CardputerZero**: a third device, a card image for the M5Stack CardputerZero. A menu in the hand, the whole deck on HDMI, photos and video, messages over the LoRa mesh without a phone or network, sync over Wi-Fi: [CardputerZero](#cardputerzero). Card image on the [release](https://github.com/ankurCES/astrid-os/releases/tag/cardputerzero-2026-12-26) |
| 2026-12-26 | **Astrid Cardputer**: a second device — M5Stack Cardputer-Adv with the Cap LoRa-1262 (Wi-Fi, Bluetooth, mesh, satellites, sound), handing its data to the deck over USB. Firmware ready to flash: [cardputer/firmware-2026-12-26.bin](cardputer/firmware-2026-12-26.bin) |
| 2026-12-25 | Text messages over the modem (kept only in the phone's vault); a web browser and sign-in pages of open Wi-Fi; mobile data and eSIM; rear-camera autofocus; the deck as a Mac app of its own |
| 2026-12-24 | Offline street maps (visited for good, area around you, whole states); Astrid on a car's screen; WiGLE surveys in the deck; screen lock with passcode, pattern or cube; USB shell only while unlocked |
| 2026-12-23 | The HUD redesign, perception layer (radio, sound, words, world, mesh), the reproducible installer with sealed keys, the deck, TV app and band |

</details>

## More screens

*Real screens with made-up signals and names, in a made-up town. The offline map and the car screen use the public map of Liechtenstein.*

![The desktop app walking through collected signals](docs/images/desktop-street.jpg)

<details open>
<summary><b>Phone</b></summary>

| Home | Nearby | One network | Signals |
| --- | --- | --- | --- |
| ![Home](docs/images/phone-home.jpg) | ![Nearby](docs/images/phone-nearby.jpg) | ![One network](docs/images/phone-network.jpg) | ![Signals](docs/images/phone-signals.jpg) |

| Sound map | Wardriving | Offline map | Memory | World | Camera |
| --- | --- | --- | --- | --- | --- |
| ![Sound map](docs/images/phone-sound-map.jpg) | ![Wardriving](docs/images/phone-wardriving.jpg) | ![Offline map](docs/images/phone-maps.jpg) | ![Memory](docs/images/phone-memory.jpg) | ![World](docs/images/phone-world.jpg) | ![Camera](docs/images/phone-camera.jpg) |

</details>

<details>
<summary><b>Astrid Deck on the Mac</b></summary>

| Walk through what was heard | Sound as terrain |
| --- | --- |
| ![Walk](docs/images/desktop-world.jpg) | ![Sound](docs/images/desktop-sound.jpg) |
| **Search in plain words** | **Patterns** |
| ![Search](docs/images/desktop-search.jpg) | ![Patterns](docs/images/desktop-patterns.jpg) |
| **Explore** | **Everything from above** |
| ![Explore](docs/images/desktop-explore.jpg) | ![Above](docs/images/desktop-above.jpg) |

</details>

<details>
<summary><b>uConsole</b></summary>

| The home screen | The assistant asks before it acts |
| --- | --- |
| ![Tiles for programs, radios and the map](docs/images/uconsole-home.jpg) | ![The chat with a question before a command](docs/images/uconsole-chat.jpg) |
| **An inbox that sorts itself** | **Music** |
| ![Mail in piles: waiting for your answer, from people, codes](docs/images/uconsole-mail.jpg) | ![What is playing and what comes next](docs/images/uconsole-music.jpg) |
| **The map** | **What was heard, hour by hour** |
| ![The flat map](docs/images/uconsole-map.jpg) | ![The timeline](docs/images/uconsole-timeline.jpg) |
| **Satellites** | **Wi-Fi networks nearby** |
| ![Satellites overhead](docs/images/uconsole-sky.jpg) | ![Networks with strength and security](docs/images/uconsole-wifi.jpg) |
| **Buttons the assistant worked out** | **What is plugged in** |
| ![Controls of a lamp](docs/images/uconsole-controls.jpg) | ![USB devices](docs/images/uconsole-usb.jpg) |

</details>

<details>
<summary><b>CardputerZero</b></summary>

| Menu | Drive | Nearby |
| --- | --- | --- |
| ![The menu](docs/images/zero-menu.jpg) | ![Mapping Wi-Fi](docs/images/zero-drive.jpg) | ![Wi-Fi networks nearby](docs/images/zero-nearby.jpg) |
| **Camera** | **Settings** | **The keys while a big screen is connected** |
| ![Photo or video](docs/images/zero-camera.jpg) | ![Settings](docs/images/zero-settings.jpg) | ![Steering the big screen](docs/images/zero-deck.jpg) |
| **Mesh: everyone on LongFast** | **Mesh: one node** | **Writing** |
| ![Messages on the LongFast channel](docs/images/zero-mesh.jpg) | ![Messages with one node](docs/images/zero-mesh-node.jpg) | ![Writing a message](docs/images/zero-mesh-write.jpg) |

What the HDMI screen shows meanwhile, with made-up data:

![The deck on HDMI](docs/images/zero-hdmi.jpg)

</details>

<details>
<summary><b>Cardputer</b></summary>

| Home | Drive | Networks |
| --- | --- | --- |
| ![Everything it hears around you](docs/images/cardputer-home.jpg) | ![A drive with its way](docs/images/cardputer-drive.jpg) | ![Wi-Fi networks nearby](docs/images/cardputer-networks.jpg) |
| **Mesh** | **Sky** | **Sound** |
| ![Mesh radios heard](docs/images/cardputer-mesh.jpg) | ![Satellites overhead](docs/images/cardputer-sky.jpg) | ![How loud it is](docs/images/cardputer-sound.jpg) |

</details>

<details>
<summary><b>Car screen</b></summary>

| Road | Nearby |
| --- | --- |
| ![The road ahead with collected signals](docs/images/car-road.jpg) | ![What is sending nearby](docs/images/car-nearby.jpg) |
| **Aircraft** | **Sound** |
| ![Aircraft](docs/images/car-sky.jpg) | ![Sound level](docs/images/car-sound.jpg) |

</details>

## The phone in detail

| Phone | Code name | State |
| --- | --- | --- |
| **Google Pixel 3a** | `sargo` | Supported, in daily use |

| Works | Does not |
| --- | --- |
| Screen, touch, buttons, both cameras (autofocus on the rear one), microphone, speaker, Wi-Fi, Bluetooth, NFC reading, GPS, hearing mobile towers, a web browser, sign-in pages of open Wi-Fi, mobile data over an eSIM (tested with Tello and BetterRoaming; the chip refuses some others) or a SIM card (untested), text messages (no pictures or group messages), charging, USB | Calls, picture and group messages, vibration, fingerprint reader |

The installer refuses every other phone: the images would not start there.

### Future devices

None of these work yet. They are the realistic candidates, because Linux already has a device description for them.

| Order | Phone | Chip | What stands in the way |
| --- | --- | --- | --- |
| 1 | Pixel 3a XL (`bonito`) | SDM670 | Closest relative: other display driver and size |
| 2 | OnePlus 6 and 6T, Poco F1, SHIFT6mq | SDM845 | Firmware, camera set-up, partition names, display size |
| 3 | Fairphone 4, Fairphone 5 | SM7225, QCM6490 | The same, and a newer boot layout |
| 4 | Pixel 3, Pixel 3 XL, Pixel 4a | SDM845, SM7150 | No device description in the kernel used here |

[CONTRIBUTING.md](CONTRIBUTING.md#bringing-it-to-another-phone) lists what a port has to change.

## What you need

| For | You need |
| --- | --- |
| **Laptop** | See [Put it on a laptop](#put-it-on-a-laptop) |
| **Phone** | A Pixel 3a whose bootloader can be unlocked (phones sold by Verizon usually cannot), a USB-C data cable |
| **Building** | macOS or Linux, about 25 GB free, [Docker](https://docs.docker.com/get-docker/), [Rust](https://rustup.rs), [Zig](https://ziglang.org/download/), [CMake](https://cmake.org/download/), [fastboot and adb](https://developer.android.com/tools/releases/platform-tools), git, curl, Python 3 |
| **Desktop app** | macOS, Python 3.12, ffmpeg, adb. Xcode for hand control and the wristband |
| **TV app** | An Android TV device with developer options on the same network |

On a Mac:

```bash
brew install --cask docker-desktop android-platform-tools
```

```bash
brew install rustup zig cmake ffmpeg python@3.12
```

Homebrew does not put Rust on the path by itself, so add it (and this line to `~/.zshrc`) before the last step:

```bash
export PATH="$(brew --prefix rustup)/bin:$PATH"
```

```bash
rustup default stable && rustup target add aarch64-unknown-linux-musl
```

Then start Docker and ask the script what is still missing:

```bash
./install.sh --check
```

## Quick start

For the phone. The other devices have their own sections below.

```bash
cp .env.example .env && chmod 600 .env
```

1. Fill in `.env`: Wi-Fi, SSH key and, if you want answers from a large model, its key. Everything else can stay empty. See [Keys and accounts](#keys-and-accounts).
2. [Unlock the bootloader](#1-unlock-the-bootloader).
3. Build and install. **This erases the phone.**

```bash
./install.sh --fresh
```

4. Start the [desktop app](#desktop-app) and plug the phone in.

## Keys and accounts

Everything goes into `.env`. The script takes the values as they stand and never runs them. `.env`, `secrets/` and `build/` are in `.gitignore`.

> **Never share an image you built.** `rootfs.sqsh` contains your Wi-Fi password and your keys. They are sealed with a key made from the phone's serial number, which keeps them from a casual look but not from someone who has both the image and the serial number.

| What | Needed? | Settings in `.env` |
| --- | --- | --- |
| [Wi-Fi](#wi-fi) | Yes | `WIFI_SSID`, `WIFI_PASSWORD`, `WIFI_COUNTRY` |
| [SSH key](#ssh-key) | Yes | `SSH_PUBLIC_KEY` |
| [Language model](#language-model) | For good answers | `LLM_URL`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_MODELS` |
| [Voice](#voice) | Optional | `TTS_PROVIDER`, `ELEVENLABS_KEY` |
| [Tailscale](#tailscale) | Optional | `TAILSCALE_AUTHKEY`, `TAILSCALE_HOSTNAME` |
| [Commands from your computer](#commands-from-your-computer) | Optional | `ARM_TOKEN`, `ASTRID_BRIDGE`, `ASTRID_BRIDGE_TOKEN` |
| [Backup repository](#backup-repository) | Optional | `BACKUP_REPO` |
| [Blink, MiniMax, wristband](#in-the-desktop-app) | Optional | Entered in the desktop app |

[`examples/`](examples) shows every file these settings end up in, for doing it by hand.

### Wi-Fi

```ini
WIFI_SSID=Your network
WIFI_PASSWORD=your-wifi-password
WIFI_COUNTRY=US
```

Further networks are added on the phone, under Settings.

### SSH key

The desktop app reads the phone over USB with this key. Use one you have, or make one:

```bash
ssh-keygen -t ed25519
```

```ini
SSH_PUBLIC_KEY=~/.ssh/id_ed25519.pub
```

Only the public half (`.pub`) goes to the phone.

### Language model

The phone carries a small model of its own (Qwen 2.5, 0.5B) for simple things. For more it asks any service that speaks the **Anthropic Messages API**. Give the whole address, up to and with `/messages`.

```ini
LLM_URL=https://api.minimax.io/anthropic/v1/messages
LLM_API_KEY=your-llm-api-key
LLM_MODEL=MiniMax-M3.1-Flash
LLM_MODELS=MiniMax-M3.1-Flash,MiniMax-M4,MiniMax-M3
```

- **MiniMax:** make a key at [platform.minimax.io](https://platform.minimax.io). The same key also gives the voice.
- **Anthropic:** make a key at [platform.claude.com](https://platform.claude.com), set `LLM_URL=https://api.anthropic.com/v1/messages` and the models you want.
- **None:** leave `LLM_API_KEY` empty.

Your question and what the assistant looks up for it go to that service. Collected data does not, unless you ask about it.

### Voice

`TTS_PROVIDER=minimax` uses the key above. For ElevenLabs make a key at [elevenlabs.io](https://elevenlabs.io/app/settings/api-keys) with access to text to speech only, and set:

```ini
TTS_PROVIDER=elevenlabs
ELEVENLABS_KEY=your-elevenlabs-key
```

Speech recognition runs on the phone and needs no key.

### Tailscale

Reaches the phone from your computer anywhere, without open ports.

1. Make an account at [tailscale.com](https://tailscale.com) and install Tailscale on your computer.
2. Open [Settings, Keys](https://login.tailscale.com/admin/settings/keys) and choose **Generate auth key**. Leave **Reusable** and **Ephemeral** off. If your network asks for device approval, switch on **Pre-approved**.
3. Put it in `.env`:

   ```ini
   TAILSCALE_AUTHKEY=tskey-auth-your-one-time-key
   TAILSCALE_HOSTNAME=astrid-phone
   ```

4. The key is used at the first start only. The sign-in is then kept in the phone's encrypted vault, so the key may expire.
5. Check it from your computer:

   ```bash
   tailscale ping astrid-phone
   ```

6. Under [Machines](https://login.tailscale.com/admin/machines) you may choose **Disable key expiry** for the phone. Otherwise it has to sign in again after some months.

**Without an auth key:** leave it empty, start the phone, plug it in and read the address to sign in at:

```bash
python3 deck/link.py 'cat /run/tailscale.log'
```

`deck/link.py` runs one command on the phone over the USB cable, on a Mac. On Linux give the phone's network port the address `172.16.42.2/24` and use `ssh root@172.16.42.1` in its place.

**Keep the phone in its corner.** By default every device in a tailnet reaches every other. To let your devices reach the phone and the phone reach nothing, make the auth key with the tag `tag:phone` and use this in [Access controls](https://login.tailscale.com/admin/acls) instead of the rule that allows everything:

```json
{
  "tagOwners": { "tag:phone": ["autogroup:admin"] },
  "grants": [
    { "src": ["autogroup:member"], "dst": ["autogroup:self"], "ip": ["*"] },
    { "src": ["autogroup:member"], "dst": ["tag:phone"], "ip": ["tcp:22", "tcp:7731"] }
  ]
}
```

### Commands from your computer

The phone takes commands on port 7731, protected by a password. Leave `ARM_TOKEN` empty and the script makes one up in `secrets/arm-token`.

```bash
PHONE_HOST=astrid-phone ARM_TOKEN="$(cat secrets/arm-token)" python3 bin/grid.py status
```

`task`, `say`, `device` and more: [docs/GRID.md](docs/GRID.md). `ASTRID_BRIDGE` and `ASTRID_BRIDGE_TOKEN` are only for people who run an Astrid server of their own.

### Backup repository

The phone can keep its collected data in a **private** GitHub repository. The desktop app reads it when the phone is not plugged in.

1. Make an empty **private** repository, for example `astrid-phone-data`.
2. Set `BACKUP_REPO=your-github-name/astrid-phone-data` in `.env` before building.
3. After the first start, plug the phone in and have it make its own key. This prints the public half:

   ```bash
   python3 deck/link.py 'mkdir -p /var/vault/Backup && dropbearkey -t ed25519 -f /var/vault/Backup/key | grep ^ssh-'
   ```

4. In the repository open **Settings, Deploy keys, Add deploy key**. Paste that line and tick **Allow write access**.
5. On the phone: Memory, "Backup to GitHub", then "Back up now". "Back up by itself" keeps it going.

The key opens this one repository only. The phone asks GitHub first whether strangers can see the repository, and uploads nothing if they can. Pictures, messages, passwords and keys are never uploaded.

### On the phone

| What | How |
| --- | --- |
| **Home network** | Open a network's page and press "Make this home". It then carries the home sign everywhere |
| **Meshtastic radio** | Switch the radio on, open Mesh, choose it, type the six digits its display shows. Only one device can be connected to a radio at a time, so quit the Meshtastic app on other phones |
| **Text messages** | Needs mobile data. Open Messages, tap "New text", type the number, then the text. New ones show on Home |
|  | Texts are kept only in the phone's encrypted vault, one file per number, and are never sent to Astrid, into Memory or into your backup. No pictures or group texts |
| **SimpleX messages** | Open Messages, choose a name. Scan the other person's code or show yours. No account, no number |
| **Offline map** | Settings, "Offline map": 15, 30 or 60 miles around you. See [Offline maps](#offline-maps) |
| **Car screen** | Settings, "Car screen". See [Car screen](#car-screen) |
| **Screen lock** | Settings, "Screen lock": passcode, pattern or cube. See [Screen lock](#screen-lock) |
| **YouTube cards** | Optional. A Google OAuth client of the type "TVs and Limited Input devices" in `/var/vela/youtube.conf`, as `client_id=`, `client_secret=` and `api_key=` |

### In the desktop app

| What | Where | Kept in |
| --- | --- | --- |
| **MiniMax** for "Ask MiniMax" | Search, "Ask MiniMax", paste the key | `minimax.json`, readable by you only |
| **Blink cameras** | Cameras, sign in with e-mail, password and the code Blink sends. Clips need a Blink plan or a Sync Module 2 with a USB stick | Only the access key Blink hands out, never the password |
| **Other cameras** | Cameras, add the address (RTSP) | `cameras/` |
| **Meta Neural Band** | Explore, "Use my band", "Claim my band". This takes the band away from Meta glasses until it is reset. Steps: [docs/DECK.md](docs/DECK.md#neural-band) | The Mac's keychain |
| **Webcam hands** | Explore, "Use my hands". macOS asks for the camera once | Nothing is kept |

All of it lives in `~/Library/Application Support/Astrid Deck`, outside the project folder.

## Install the phone

### 1. Unlock the bootloader

**This erases the phone.** Save what you need first.

1. Install all Android updates. The phone has two copies of its start-up software, and updates keep both current.
2. Settings, About phone: tap **Build number** seven times.
3. Settings, System, Developer options: switch on **OEM unlocking** and **USB debugging**.
4. Connect the phone and start its bootloader:

   ```bash
   adb reboot bootloader
   ```

5. Unlock, then confirm on the phone with the volume and power buttons:

   ```bash
   fastboot flashing unlock
   ```

If "OEM unlocking" is grey, connect the phone to the internet once. If it stays grey, this phone cannot be unlocked.

### 2. Build and install

Put the phone in its bootloader (switch it off, then hold power and volume down) and run:

```bash
./install.sh --fresh
```

The script

1. checks this computer, your `.env`, and that the phone is an unlocked Pixel 3a,
2. fetches the sources, firmware and models and checks each against a fixed checksum,
3. builds the kernel, the programs and the images (30 to 90 minutes the first time, a few minutes after that),
4. asks you to type `erase`,
5. writes the images and restarts the phone.

| Command | Does |
| --- | --- |
| `./install.sh --check` | Lists what this computer still needs |
| `./install.sh --build` | Builds only |
| `./install.sh --fresh --dry-run` | Builds and shows what would be sent to the phone |
| `./install.sh` | Updates a phone that already runs Astrid OS; its data stays |

What is written where:

| Partition | Gets |
| --- | --- |
| `boot_b` | Kernel and first start |
| `system_b` | The system, read-only |
| `vbmeta_b` | "Do not verify", accepted because the bootloader is unlocked |
| `system_a` | Settings and models. Replaces Android |
| `userdata` | A mark that asks the phone to make its encrypted vault |

The partitions with the phone's identity and calibration (`persist`, `modemst1`, `modemst2`, `fsg`, `fsc`) and its bootloader are never touched.

> **Keep `secrets/` safe.** It holds the key of the phone's encrypted vault. Without it an update cannot open the data any more.

### 3. First start

The first start takes about a minute longer, while the vault is made. Then set the home network, a passcode, and start the maps you want under Signals. Wardriving and the sound map run with the screen off.

| Buttons | Does |
| --- | --- |
| Power | Screen off and on |
| Hold power | Talk to Astrid |
| Power and volume up | Power menu |

## Offline maps

The phone keeps every street, river and park it has been to. It can also keep the area around you ready before you need it.

- **On the phone:** Settings, "Offline map", then 15, 30 or 60 miles. It fetches one square after another from OpenStreetMap's public server while it is on Wi-Fi, and the area moves with you. 60 miles take about 40 MB, and a day or more to arrive when that server is busy.
- **A whole state or country, the quicker way:** a computer turns a free OpenStreetMap file into squares and copies them over the USB cable:

  ```bash
  deck/.venv/bin/python deck/region.py colorado-latest.osm.pbf --phone
  ```

Steps, sizes and what is kept where: [docs/MAPS.md](docs/MAPS.md).

## Browser

Tap "Browser" on Home, then type an address or words to search for (DuckDuckGo). Pages scroll, zoom with two fingers and take text, passwords and lists. The left arrow goes back, the cross closes the page.

**Open Wi-Fi with a sign-in page:** join the network under Wi-Fi. If it wants a page of its own first, that page opens by itself; Home also shows "Sign in". When the network lets you through, the page says "You are online".

It is Chromium underneath, locked away from the rest of the phone. No sound, no downloads and one page at a time for now, and letters outside Latin, Greek and Cyrillic stay blank. Chromium gets security fixes every few weeks: delete `build/out/web.sqsh` and run `./install.sh --build` now and then, then copy the engine again as the installer shows. How it works: [docs/UI.md](docs/UI.md#browser-and-wi-fi-sign-in).

## Screen lock

Settings, "Screen lock". The first thing you choose is a passcode. It stays your backup: the phone asks for it after a restart, after five wrong tries, and before anything about the lock can be changed.

| Lock | How it opens |
| --- | --- |
| **Passcode** | 4 digits or more |
| **Pattern** | A line through at least 4 dots. Finger marks on the glass can give it away |
| **Cube** | 27 digits in three layers. Like a sudoku, every layer, row and column slice holds 1 to 9 once, and they change every time |

For the cube you remember 4 to 6 places in order, and a number to add. If your places show 4 9 1 7 and your number is 2, you type 6 2 3 9 (past 9 it starts again at 1). Next time the same places show other digits.

**What the cube is good for:** someone who sees you type, or finds your finger marks, has nothing for next time. Someone who films the whole screen does: in a simulation with five tries they got in after one filmed unlock in 11% of cases with 4 places, 8% with 5 and 4% with 6, and after two in about 80%. No code of this kind can avoid that, because each answer tells something about the secret.

**While the phone is locked,** the root console on the USB cable is closed and Astrid does not answer to the power key. Without a screen lock, anyone with a cable has full control of the phone. Your SSH key works either way.

**This phone cannot make emergency calls.** Carry another one.

## Car screen

**Experimental.** Astrid draws its own screens on a car's display, over the USB cable you would use for Android Auto: the road ahead with the signals you collected, what is sending nearby, aircraft, and sound. The car's touch screen and knob work, and it dims at night when the car says so.

1. On the phone: Settings, "Car screen", switch on "Use a car's screen".
2. Parked, connect the phone to the car's USB port for Android Auto.
3. A car the phone does not know gets an empty screen until you allow it on the phone. Do that once for each car.

| Know before you try | |
| --- | --- |
| **Many cars will refuse it** | They accept only phones with a certificate from Google. Astrid has its own and does not copy Google's. The page on the phone says when a car refused |
| **What was tested** | A simulated car on a computer, over a real USB cable: about 29 pictures a second at 800 × 480. The first real car **refused it** because of the certificate. If you try another, please [report](CONTRIBUTING.md#reporting-a-problem) make, year and what happened |
| **What it is not** | It is not Android Auto. It has no calls, music, voice or directions, and works by cable only |
| **The USB port** | While a car uses it, the desktop app cannot reach the phone over USB. Afterwards the port returns to normal by itself |

Set it up while parked and keep your eyes on the road.

## Cardputer

For the M5Stack **Cardputer-Adv** with the **Cap LoRa-1262** on its back. Without the cap it still hears Wi-Fi and Bluetooth and measures sound, but has no place to put them.

**Install it.** You need [PlatformIO](https://platformio.org/install/cli) (`pio`) and about 600 MB of Espressif's build tools (2.5 GB unpacked), which it fetches the first time. This replaces what is on the Cardputer. Copy that first if you want it back:

1. Switch the Cardputer off, hold **G0**, connect it by USB, let go. It now waits for a program, its screen stays dark.
2. Keep what is on it, 8 MB, about two minutes. The file can hold your keys and passwords:

   ```bash
   mkdir -p build && pio pkg exec -p platformio/tool-esptoolpy -- esptool.py --chip esp32s3 --baud 921600 --after no_reset read_flash 0 0x800000 build/cardputer-before.bin
   ```

3. Install. Later versions go on with the same command without `--first`, with nothing to hold, and what it has collected stays:

   ```bash
   cardputer/install.sh --first
   ```

To go back: step 1, then the same line with `write_flash 0 build/cardputer-before.bin` in place of `read_flash` and what follows.

**Use it.** The arrow keys <kbd>,</kbd> <kbd>/</kbd> change the page and <kbd>;</kbd> <kbd>.</kbd> scroll, <kbd>1</kbd> to <kbd>9</kbd> jump, <kbd>`</kbd> goes home.

| Page | Shows |
| --- | --- |
| 1 Home | Everything heard, near the mark when it is strong |
| 2 Drive | <kbd>Enter</kbd> starts and stops mapping Wi-Fi. It begins once satellites are found, and goes on after a restart |
| 3 Wi-Fi, 4 Bluetooth | What is near, strongest first. Hacking tools in red |
| 5 Mesh | Meshtastic radios heard on LongFast, with the name they announce. It never reads messages |
| 6 Airwaves | How busy 902 to 928 MHz is, now and over the last seconds |
| 7 Sky | Satellites, position quality, height, speed |
| 8 Sound | Loudness. <kbd>Enter</kbd> adds it to the sound map; <kbd>[</kbd> and <kbd>]</kbd> correct the scale |
| 9 This device | Battery, space, level |

**Sync it.** Plug it into the Mac while the deck runs. The deck says what it hears, sets its clock and fetches everything new into the same map as the phone's data. It keeps its data on a microSD card in a folder `Astrid`, or in 5 MB inside, enough for some tens of thousands of networks. Files the deck has are only removed when space runs low.

- The deck draws one way through time for everything it gets. Carry the phone and the Cardputer together, or map with one of them.
- It hears 2.4 GHz only, as its chip does. The phone also maps 5 GHz.
- The first position can take some minutes under open sky, and rarely comes indoors.
- In Europe set `MESH_HZ=869525000` in `cardputer/platformio.ini`.
- It sends nothing: Wi-Fi and Bluetooth scan passively, the LoRa radio never leaves receive, the infrared lamp is unused, and it joins no network.
- Its files are not encrypted. Whoever holds the Cardputer or its card can read where you have been.

## CardputerZero

For the M5Stack **CardputerZero** with the **Cap LoRa-1262**. It is a Raspberry Pi CM0 with keys, a small screen, a camera and HDMI. Without the cap it has no satellites and no mesh, so nothing it hears gets a place.

**Make the card.** You need Docker, about 12 GB of space and a microSD card of 8 GB or more. The first build fetches about 1.5 GB (Debian, Raspberry Pi and M5Stack) and takes about half an hour. Later builds take a few minutes.

```bash
cardputer-zero/build.sh
```

Put the card into this computer. The first line lists what is plugged in, the second erases the card you name, writes it, reads it back and adds your settings:

```bash
cardputer-zero/write-card.sh
```

```bash
cardputer-zero/write-card.sh disk4
```

From `.env` it takes, each if it is there: `WIFI_SSID` and `WIFI_PASSWORD` (or join on the device), `SSH_PUBLIC_KEY`, and `BACKUP_REPO`, for which it makes a key of the card's own and adds it with `gh`, or shows you the line to add by hand. At the first start the device takes these settings in and removes them from the part of the card that other computers can read. The image itself holds none of them.

**Use it.** <kbd>Up</kbd> and <kbd>Down</kbd> choose, <kbd>Enter</kbd> opens, <kbd>Esc</kbd> goes back, the digits jump. The keys printed with arrows work without <kbd>Fn</kbd>. The last line of every page says what else its keys do.

| Page | Shows |
| --- | --- |
| Drive | <kbd>Enter</kbd> starts and stops mapping Wi-Fi. It goes on while you look at other pages, and after a restart |
| Nearby | Wi-Fi, Bluetooth and mesh radios, strongest first, hacking tools in red. <kbd>Enter</kbd> shows everything about one |
| Mesh | Messages over LoRa: to everyone on LongFast or to one node. See below |
| Camera | <kbd>Space</kbd> takes a photo, <kbd>V</kbd> starts and stops a video with sound. Both with time and place |
| Airwaves | How busy 902 to 928 MHz is, and where it is loudest |
| Sound | Loudness. <kbd>Enter</kbd> adds it to the sound map |
| Sky | Satellites, position, height, speed |
| Collected | What is on the card, and the last sync |
| Network | <kbd>Enter</kbd> joins a Wi-Fi network, <kbd>Backspace</kbd> forgets one |
| Settings | Brightness, time zone, deck on HDMI, sync, mesh radio and your name on it, spirit level, switch off |

**Write over the mesh.** The page Mesh lists LongFast, the public channel of [Meshtastic](https://meshtastic.org), and every node it has heard. <kbd>Enter</kbd> opens one, <kbd>Enter</kbd> again writes, up to 200 letters. No phone, no network and no second radio is needed.

| Beside your message | Means |
| --- | --- |
| Sent | It went out. Nobody has repeated or confirmed it yet |
| Passed on | Another node heard it and repeated it |
| Received | The node you wrote to has it |
| No answer | Sent three times without a confirmation. It is out of range or off |
| It gave no key | That node has not told its key, so nothing can be sealed for it. Try again when it is heard |

- LongFast is public: anyone in range can read it. A message to one node is sealed for that node, so relays pass it on without being able to read it.
- It sends nothing until your first message. From then on it introduces itself with its name every three hours, so that others can write to you, and confirms what they send. Settings, "Mesh radio" makes it silent again. It passes on nothing for others and never sends your position.
- It is called "Astrid" and four signs until you choose a name in Settings. Its number is made up by chance.
- Messages stay on this device: they go neither to the repository nor over the cable. <kbd>Backspace</kbd> twice in the list deletes a conversation, and a node's key with it, which is needed when somebody has set up their radio anew.
- It speaks LongFast with the key every radio comes with. Channels with a key of their own are not supported.

**Connect a screen.** Plug in HDMI and after about 15 seconds the deck is there: no desktop, no login, only Astrid, with what this device and all your others have collected. The map is flat and in colours here, seen from above; the walk in 3D needs the Mac. The small screen turns into its remote: <kbd>1</kbd> to <kbd>5</kbd> change the page, <kbd>/</kbd> searches, the arrows move through time, change between following you, moving freely and the whole map, or turn the pages. Pull the cable and it is a handheld again. Mapping goes on meanwhile.

The map and the patterns are worked out ahead, after a drive and every half hour, while no big screen is connected. With 25,000 finds that takes about two and a half minutes. Only when you connect a screen before the very first time is over does it make you wait. New photos show at once.

**Sync it.** With a repository and Wi-Fi it backs up by itself, to a branch `zero` beside the phone's `main`, and fetches what the others have added. Photos and videos never go there, only the list of them. They come over the cable: push the USB switch on the left side up, away from "USB Hub", so that its green light goes out, connect the right USB-C port to the Mac while the deck runs, and everything new is fetched, as with the Cardputer. In that position its other USB ports are off.

- It hears and joins 2.4 GHz only, as its chip does.
- It sends nothing but what joining your own Wi-Fi, syncing and your mesh messages need. Wi-Fi and Bluetooth scan passively. The LoRa radio sends with up to 22 dBm on 906.875 MHz, the American LongFast. In Europe build with `MESH_HZ=869525000 COUNTRY=DE cardputer-zero/build.sh`.
- The card is not encrypted, and over the cable it hands its files to any computer that asks. Whoever holds it can read where you have been.
- Nobody can log in unless you gave it a key. With one: `ssh pi@astrid-zero.local`, then `sudo astrid health`.
- The 3D map, the buildings layer, hands, wristband, Blink and MiniMax need the Mac.

## uConsole

For the ClockworkPi **uConsole** with a **Raspberry Pi CM4** (made for the one with 4 GB). With the **4G module** it also hears mobile towers and satellites, without a SIM card; satellites need the module's GNSS antenna. Without the module it still collects Wi-Fi and Bluetooth, but nothing gets a place unless a u-blox receiver is plugged in.

**Make the card.** You need Docker, about 25 GB of space and a microSD card of 16 GB or more. The first build takes about an hour and fetches about 2.5 GB, later builds some minutes. The second line lists the cards that are plugged in, the third erases the one you name:

```bash
uconsole/build.sh
```

```bash
uconsole/write-card.sh
```

```bash
uconsole/write-card.sh disk4
```

It takes the same settings from `.env` as the [CardputerZero](#cardputerzero), and the assistant's model from `.envllm` (`BASE_URL` and `API_KEY`, the same as for the phone). The key goes only onto your card. Without one, enter it on the device under System, Assistant. Do not use the settings of Raspberry Pi Imager with this image.

**Use it.** The bar at the bottom always says what the keys do.

| Key | Does |
| --- | --- |
| Arrows | Choose, change a slider, move on the map. In music and videos: left and right move in time, up and down change the volume |
| <kbd>A</kbd> or <kbd>Enter</kbd> | Open, start, answer, play and pause. In other programs: Enter |
| <kbd>B</kbd> or <kbd>Esc</kbd> | Back, also from every other program |
| <kbd>X</kbd> | A second thing, such as stop, forget, archive, the next song or the full screen |
| <kbd>Y</kbd> or <kbd>Ctrl</kbd>+<kbd>Y</kbd> | Ask Astrid about what is selected. Held: speak |
| <kbd>Select</kbd> and <kbd>Start</kbd>, or <kbd>1</kbd> to <kbd>9</kbd> | The section before, the next one, or one of the nine |
| <kbd>Fn</kbd>+<kbd>Alt</kbd>+<kbd>Esc</kbd> | Back from another program, from the keyboard. With <kbd>1</kbd> to <kbd>9</kbd> instead of <kbd>Esc</kbd>: to a section |

The switch on the back decides whether the four buttons are buttons or letters. "Joystick" is the better position: only then do they work over other programs.

| Section | Has |
| --- | --- |
| Home | The clock, how things are, and twenty tiles |
| Astrid | The assistant, and your earlier chats |
| Flares | Projects with tasks |
| World | Map, timeline, contacts, channels, traffic, patterns, search, photos and the picture of everything, from all your devices |
| Nearby | Drive (wardriving), Wi-Fi, Bluetooth, mobile towers, satellites |
| Lab | Terminal, your network, traffic recording, checking a machine, cable test, serial consoles, USB, drives, Bluetooth devices, learned controls, pins |
| Web | Firefox, and the sign-in pages of hotel, train and café Wi-Fi |
| Apps | Mail, music, videos, files, notes, code, machines (SSH), remote desktop (Windows and VNC), calculator, more tools, and what is open |
| System | Wi-Fi, voice, GitHub, Tailscale, the assistant's settings, the mobile module, screen and sound, backup, hotspot and SSH, power |

**The assistant.** It is part of the system: it can find out what is plugged in, read logs, install what is missing, talk to a board, or search what was collected. Its loop is [Microsoft FreeHand](https://github.com/microsoft/FreeHand). What Astrid adds is where a command runs and who is asked first. Linux keeps these borders, not the model:

| A command runs as | It can reach | You are asked |
| --- | --- | --- |
| look | Reads this machine. No network, no devices, nothing can be changed | No |
| lab | The network, Bluetooth, USB, serial ports, pins and its folder `/astrid/lab` | Yes, for each command or once for the chat |
| desk | The screen, as you: any program, with Firefox, music and videos by name | Yes, for each command or once for the chat. Reading your mail: every time |
| root | Everything | Every time |

You see the command before you answer. "Works on its own" under System, Assistant ends the questions, except for what erases, switches off or takes control away from you. What you write and what commands print goes to the model you chose; one in your own network works too.

**Control a Bluetooth device.** Open Lab, Bluetooth devices, choose one of yours and press <kbd>Y</kbd>. The assistant connects, reads what the device offers, tries what it finds out with your permission, and saves what works as buttons under Lab, Controls. From then on they work without the assistant.

**Flares.** A Flare is a project with tasks that you or the assistant work through. It can have a repository on GitHub, made with the project. Under System, GitHub you choose whether new ones are private (as it is at first) or public, and whether one is made at all; for each new Flare you can choose differently. To sign in, scan the code on the screen with your phone and type the eight characters there. The device uses GitHub's own `gh`.

**Speech.** Pair a headset under Lab, Bluetooth devices, hold <kbd>Y</kbd> and talk. [Whisper](https://github.com/ggml-org/whisper.cpp) turns it into text on the device; no sound leaves it. What you say goes to the assistant, or, over another program, to [Freefall](https://github.com/walidboulanouar/freefall), which does it on the screen step by step. Freefall asks before it pays, sends or deletes. Small steps are decided on the device, with the names Firefox gives its buttons, and with the [Mirage](https://huggingface.co/Cactus-Compute/mirage) model (22 MB) where a program names nothing.

**Music and videos.** Music comes from [YouTube Music Desktop App](https://github.com/ytmdesktop/ytmdesktop), which plays out of sight while you do something else; videos from YouTube in a Firefox window with only the player in it. Both also play files from the device and from USB drives. The buttons of a headset work. You can use both without an account. Music and videos each have a row for signing in to Google; after that your playlists, new videos from the channels you follow, Watch later and History are there. The first video takes about ten seconds to start, the next ones two or three. Advertisements are not blocked. The music program needs about 1 GB of memory while it is open.

**Mail.** For Gmail, with an [app password](https://myaccount.google.com/apppasswords): the page shows a code to scan, you make the password on your phone and type its 16 letters. The inbox sorts itself into what waits for your answer, people, what is worth a look (a failed payment, something overdue), sign-in codes, dates, bills, deliveries, servers, newsletters, offers and more. That happens on the device, by rules you can read in [`deck/post.py`](deck/post.py), and it learns when you put a sender elsewhere. Mail is kept in memory only. It goes to the model only when you ask Astrid about one. Astrid can write a draft, but only you can send it, by pressing the button twice.

**Recording traffic.** Lab, Capture records what the network you are in says to this device, with `tcpdump`, and sums up who talked with whom, in which protocol, and what was not encrypted. The summary goes to the deck with the next backup, the recording itself stays on the device. Use it in networks that are yours.

**Your position.** With satellites, exact. Without, for example indoors, it is worked out from the networks and towers around and where your own drives have met them before. Nothing is sent for that. Nearby, Satellites has a switch to ask [beaconDB](https://beacondb.net) as well, for places you have not driven yet. It is off at first, because it sends the addresses of the networks around you. A drive always needs satellites, so that a guess never ends up in the map.

- **Its USB ports are a host, always.** You can plug in sticks, serial adapters, programmers and receivers, but no computer can see the uConsole as a USB device: on the CM4 board the USB-C socket only charges, and the one USB line feeds the keyboard, the module and the USB port through a hub. To hand over files use SSH and SFTP, the hotspot under System, Share, or a stick.
- Wi-Fi and Bluetooth scan passively, with 2.4 and 5 GHz. They share one antenna with your network and your headset, so they listen without a pause only while you look at Nearby or drive, once a minute otherwise, and hold back while sound plays. "Find the devices in this network" sends, and only when you start it.
- Wi-Fi and Bluetooth use the antenna on the CM4 itself. On the uConsole this was tried on, Bluetooth was about 20 dB too weak with the one on the plug, and a headset broke up. If yours is better, System, Wi-Fi has a switch at the end of the list.
- Mobile data is not set up yet. Towers and satellites need no SIM card.
- An HDMI screen shows the same picture.
- Mail works with Gmail. Other providers need two more lines in `/astrid/deck/mail.json` (`imap` and `smtp`), and cannot archive.
- The card is not encrypted, and `sudo` asks for no password. Whoever holds the device can read and do everything on it.
- Nobody can log in over the network unless you gave it a key. With one: `ssh pi@astrid-uconsole.local`.

## Desktop app

```bash
cd deck && python3.12 -m venv .venv && .venv/bin/pip install PyQt6 numpy scikit-learn blinkpy
```

```bash
deck/run.sh
```

- **Phone on USB:** the app finds it, checks that it is yours and fetches everything new, pictures included.
- **Cardputer on USB:** the same, and it shows live what the [Cardputer](#cardputer) hears. This works beside the phone.
- **CardputerZero on USB:** the same, with its photos and videos.
- **Phone away:** it reads the backup repository with your computer's own `git` sign-in. It learns the repository's name from the phone the first time, or from `settings.json` ([example](examples/desktop/settings.json.example)).
- **Projector or second screen:** press `P`, or start with `deck/run.sh --projector`. Names are hidden there.
- **Buildings:** switch on "Buildings with signals" at the top right. The outlines are fetched from Overture Maps for the squares you walked through.

Keys, hand gestures and everything else: [docs/DECK.md](docs/DECK.md).

### As a Mac app of its own

```bash
deck/build-app.sh
```

This makes `build/deck-app/dist/Astrid Deck.app`. Python, Qt, ffmpeg and adb are inside it, so it runs without this folder, Homebrew or Xcode: drag it into Applications. Only building needs the tools listed under "What you need", Xcode included. The first time, the script fetches the Python packages from PyPI (more than 100 MB).

- **Your data** stays in `~/Library/Application Support/Astrid Deck`, the same folder `deck/run.sh` uses. Both show the same, and a new version of the app does not touch it. The app itself contains no keys and nothing you collected.
- **First start:** the app is signed for the Mac it was built on, but not notarised by Apple. There it simply opens. On another Mac, try to open it once, then press "Open Anyway" under System Settings > Privacy & Security. That Mac needs the same kind of processor and at least the macOS version the app was built on.
- **Permissions:** macOS asks for the local network, and for the camera or Bluetooth when you switch on hand control or the wristband. It asks again after every rebuild; build with `SIGN="your signing identity"` to avoid that.
- **Backup repository:** reading it still uses macOS's own `git`, which needs Apple's command line tools (`xcode-select --install`). The phone on USB works without.
- **Offline maps from `deck/region.py`:** the app looks for them in `~/Library/Application Support/Astrid Deck/area`. Copy `build/maps/area` there if you made some.
- **Passing it on:** ffmpeg and PyQt6 are under the GPL, so whoever gets the app from you must also be able to get the source.

### Let agents ask (MCP)

The deck is also an [MCP](https://modelcontextprotocol.io) server, so that any agent that speaks this protocol can analyse what you collected. Open Analysis, then Agents in the bar on the left (on the uConsole: World, Agents), press "Copy the settings for the agent", and paste them where your agent keeps its MCP servers. The tools are `overview`, `sql`, `search`, `patterns` and `contacts`.

- Agents can only read. Nothing they ask changes a file, and a question ends after 15 seconds.
- Exact places and addresses are left out until you allow them on the same page. Before that, positions are rounded to about half a mile and addresses are replaced by numbers.
- It runs only while your agent uses it, on the same computer, and nothing listens on the network. What the agent reads goes to the model that the agent uses.

### Wi-Fi surveys from any phone

You do not need the phone for this. The desktop app opens the CSV files that [WiGLE](https://wigle.net)'s Android app and many other tools write, and lets you walk through the survey in 3D, search it in plain words and look for patterns:

```bash
deck/run.sh survey.csv
```

Or press "Open survey", or drop the file on the window. It takes `.csv` and `.csv.gz`, format 1.4 and 1.6, and several files at once. A survey never mixes with your own data, and the app forgets it when you close it. Bluetooth devices, phones' hotspots and networks that opted out of maps are left out. Streets and details: [docs/DECK.md](docs/DECK.md#wigle-surveys).

## TV app

Built for an Anker Nebula with Google TV. Other Android TV devices should run the home screen; the camera functions are for the Nebula.

1. **On the TV:** Settings, System, About: press OK on **Android TV OS build** seven times. Then Developer options: switch on **USB debugging** (some devices: **Wireless debugging**).
2. **Find its address:** Settings, Network. Give it a fixed address in your router if you can.
3. **Connect once** and accept the question on the TV, with "Always allow":

   ```bash
   adb connect 192.0.2.14:5555
   ```

4. **In the deck:** Projector, type the address. The deck installs the app by itself and can then
   - show itself on the wall,
   - make Astrid the TV's home screen (Google's is switched off, not removed, and one button brings it back),
   - use the projector's camera to fit the picture and to follow your hand.

Whoever can reach the debugging port controls the TV. Do this only on a network you trust, and switch debugging off if you stop using it.

The finished app is `deck/screen/astrid-screen.apk`. To build it yourself: `deck/screen/build.sh` (Android SDK, NDK and JDK 17).

## Updating and going back to Android

**Update:** fetch the new version of this project, put the phone in its bootloader and run `./install.sh`. Settings and collected data stay.

**If a new version does not start:** the bootloader tries it a few times and then stops at its own screen. Nothing is lost. Hold power and volume down and install the previous version.

**Back to Android:** use Google's [flash tool](https://flash.android.com) or the [factory image for sargo](https://developers.google.com/android/images#sargo) and its `flash-all`. This erases the phone. Lock the bootloader again only after Android has started.

**Before you give the phone away:** go back to Android as above and delete the phone's deploy key on GitHub and its entry in Tailscale.

## Try it without a phone

A made-up town with five walks, hundreds of signals and no one's data:

```bash
deck/.venv/bin/python deck/demo.py demo-data
```

```bash
DECK_HOME="$PWD/demo-data" DECK_NO_USB=1 deck/run.sh --offline
```

Or open a [Wi-Fi survey](#wi-fi-surveys-from-any-phone) of your own.

## Troubleshooting

| What you see | What to do |
| --- | --- |
| The script stops | Its last lines say why. Run the same command again: it goes on from there |
| "is not the file this script expects" | A download was cut off or its source has changed. Delete the named file and try again |
| "Connect one phone in its bootloader" | `fastboot devices` must show exactly one. Try another cable; many only charge. On Linux you may need [udev rules](https://developer.android.com/studio/run/device#setting-up) |
| "secrets/ has no key for this phone's data" | The phone was installed from another computer. Copy that computer's `secrets/` folder here |
| The phone returns to the bootloader | Give it another seven tries with `fastboot set_active b`, then `fastboot reboot`. If it returns again, install the previous version |
| No Wi-Fi | Check name, password and country in `.env`, or join on the phone under Settings |
| The assistant answers only simple things | No key, or the address does not end in `/messages`. Look at Settings, Model |
| Tailscale does not appear | `python3 deck/link.py 'cat /run/tailscale.log'`. An auth key works once and only until it expires |
| SSH warns that the host key changed | Expected: the phone makes a new one at every start. `deck/link.py` asks for it over the cable each time. For an address you use with `ssh`, remove the old one with `ssh-keygen -R` and that address |
| The backup says the repository is public | It is, or GitHub could not be asked. The phone uploads only to private ones |
| The radio does not pair | Quit the Meshtastic app on other phones, switch the radio off and on, choose it again |
| The car shows nothing | It must have Android Auto by cable, and "Car screen" must be on before you connect. Look at that page on the phone: it says what happened, or that the car wants Google's certificate |
| The offline map stands still | It fetches on Wi-Fi only, and only while charging or above 30% battery. The public server is sometimes busy; the phone waits and asks again |
| The deck does not find the phone | Use a data cable and give the phone a minute after starting. The SSH key in `.env` must be this computer's |
| The deck does not find the Cardputer | Use a data cable and switch it on. Page 9 says "Deck: Connected" when they talk. A Cardputer with other software needs [installing](#cardputer) first |
| The Cardputer finds no satellites | Under open sky, cap up, for some minutes. Page 9 counts packets and page 7 satellites; "No receiver" means the cap is not seated: switch off, then press it on |
| The CardputerZero stays dark | The first start takes about a minute. If nothing comes, write the card again: the script reads it back and says when a card is bad |
| HDMI stays black | Settings, "Astrid Deck on HDMI" must be on. It shows 1280 x 720; some monitors want the cable plugged in again |
| No satellites on the CardputerZero | The cap needs open sky. Indoors it finds none, and the first time outside takes a few minutes |
| Photos of the CardputerZero are upside down | Camera modules can be mounted either way. Change `rotation=0` to `rotation=180` in `/boot/firmware/config.txt` and restart |
| uConsole: sound over Bluetooth breaks up | Try the other antenna: System, Wi-Fi, at the end of the list. Then disconnect the headset and connect it again under System, Voice |
| A mesh message stays at "Sent" or gets "No answer" | Nobody in range heard it. Go outside or higher up, antenna upright, and check that the build is for your region |
| The deck does not find the CardputerZero | The green light beside its USB switch must be off (switch up), and the cable in the right USB-C port. The left ports never connect it to a computer |
| "No LoRa radio found" on the CardputerZero | Switch it off, press the cap on, switch it on |
| The TV refuses the connection | Switch debugging off and on, run `adb connect` again, accept the question on the TV |

## How it is built

| Folder | Holds |
| --- | --- |
| [`laptop/`](laptop) | The laptop: `os/` the desktop and its helpers, `field/` the window engine, `iso/` the installer, `pieces/` the kit for small tools, `concept/` how it should look |
| [`install.sh`](install.sh) | Builds everything and installs the phone |
| [`os/`](os) | Kernel settings and two patches, first start, start script, assistant skills, a simulated car for tests |
| [`vela-rs/`](vela-rs) | The phone's programs, in Rust. `vela-gfx` draws every screen straight to the display, `vela-car` sends pictures to a car |
| [`cardputer/`](cardputer) | The Cardputer's program, in C++. `test.sh` checks its logic without the device |
| [`uconsole/`](uconsole) | The uConsole: `src/` what its listening program does beyond the CardputerZero's, `harness/` the assistant, `system/` its services, `stage/` the recipe for the card image. Its screens are `deck/station.py` and `deck/qml/Station.qml` |
| [`cardputer-zero/`](cardputer-zero) | The CardputerZero: `src/` the program with the small screen, in C++, `system/` its services, `stage/` the recipe for the card image. `build.sh program` compiles and checks the program alone |
| [`deck/`](deck) | The desktop app, in Python and QML. `screen/` is the TV app, `band/` the wristband reader |
| [`bin/`](bin) | Small tools for your computer |
| [`examples/`](examples) | Every settings file with example values |
| [`docs/`](docs) | [Look and parts of the OS](docs/UI.md), [desktop app](docs/DECK.md), [offline maps](docs/MAPS.md), [other devices](docs/DEVICES.md), [remote commands](docs/GRID.md), and the notes from getting it to run |

**How the phone starts:** Google's bootloader starts `boot_b`: a mainline Linux 6.11.3 kernel and a small first-start system that shows the animation. That mounts `system_b` (Alpine Linux, squashfs, read-only), then the settings (`system_a`) and the encrypted vault (`userdata`, LUKS2). `vela-gfx` draws the interface without a window system.

**Limits worth knowing**

- The screen lock keeps people out who pick up the phone. It does not encrypt anything by itself: the vault opens when the phone starts, and an unlocked bootloader starts any system. Passcode and pattern are kept as slow hashes, but a short code can still be tried out by someone who gets hold of that file.
- The key that seals the vault's key comes from the phone's serial number. It protects a copy of the data, not a phone in the hands of someone who knows how it is made. The Pixel's security chip is not used.
- The system is checked by checksum when you build it, not by signature when it starts.
- Places are only as good as GPS. A signal's strength says how near it was, not where it came from.
- Recognised hacking tools go by what they say about themselves. A tool with a changed name is not recognised.

## Contributing and licence

- [CONTRIBUTING.md](CONTRIBUTING.md): setting up, checks, bringing it to another phone, and what is not accepted.
- The project's own code is under the [MIT licence](LICENSE); the kernel patches are GPL-2.0, and the laptop's window engine in `laptop/field` is GPL-3.0-or-later.
- [THIRD_PARTY.md](THIRD_PARTY.md) lists what others made and under which terms. Google's and Qualcomm's firmware is proprietary: the script fetches it for your own phone, and it must not be passed on.

Not connected with Google, Anker, Amazon (Blink), Meta, MiniMax, ElevenLabs, Tailscale, GitHub, SimpleX Chat or Meshtastic. Their names belong to them. Android Auto is a trademark of Google LLC; the car screen is not made, tested or approved by Google or any car maker.
