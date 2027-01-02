# What others made

The project's own code is under the [MIT licence](LICENSE). The parts below keep the licence of the people who made them.

## In this repository

| Part | Where | By | Licence |
| --- | --- | --- | --- |
| Kernel patches | `os/kernel/*.patch` | Astrid contributors, changes to Linux | GPL-2.0-only |
| Kernel settings | `os/kernel/config-6.11.3-sargo` | From the [sdm670-mainline](https://gitlab.com/sdm670-mainline/linux) project, adapted | GPL-2.0-only |
| pil-squasher | `os/src/pil-squasher.c` | Linaro | BSD-3-Clause |
| Root certificate of the mobile industry for eSIM servers | `vela-rs/vela-cell/gsma-ci.crt` | GSM Association | Public certificate |
| stb_image | `os/src/stb_image.h` | Sean Barrett and others | Public domain or MIT |
| The laptop's window engine: our changes to [niri](https://github.com/niri-wm/niri) 26.12 | `laptop/field/` | Ivan Molodetskikh and the other authors of niri, Astrid contributors | GPL-3.0-or-later, `laptop/field/LICENSE` |
| The way the piece language is parsed and changed | `laptop/os/shell/language.js` | From [FreeHand](https://github.com/microsoft/FreeHand), `canvas.js`, rewritten. MIT License, Copyright (c) Microsoft Corporation. The language is a small part of [OpenUI Lang](https://github.com/thesysdev/openui), MIT | MIT, the text stands below |
| The way the wallpaper describes a thing and picks the letter for its light | `laptop/os/wallpaper/` | Carried over from [gen-ascii-game](https://github.com/ankurCES/gen-ascii-game), rewritten. MIT License, Copyright (c) 2026-2027 ankurCES and the Astrid contributors | MIT |
| Kinesis | `deck/band/kinesis/` | [callbacked](https://github.com/callbacked/kinesis) and contributors | MIT, `deck/band/kinesis/LICENSE` |
| Schibsted Grotesk | `deck/fonts`, `vela-rs/vela-gfx/fontsrc`, `cardputer/assets` | Schibsted | SIL Open Font License 1.1 |
| JetBrains Mono | `deck/fonts`, `vela-rs/vela-gfx` | JetBrains | SIL Open Font License 1.1 |
| Material Icons | Drawn into the phone's icon font | Google | Apache-2.0 |
| YAMNet, sound recognition | `vela-rs/vela-gfx/ear.bin`, `ear.txt` | Google | Apache-2.0 |
| Outlines of the continents | `vela-rs/vela-gfx` | [Natural Earth](https://www.naturalearthdata.com) | Public domain |

The hand control was built after reading [air-gestures](https://github.com/896kb/air-gestures). How a phone and a car talk was learned from [aasdk](https://github.com/f1xpl/aasdk) and other public descriptions of the protocol. No code, keys or certificates were taken from them.

The notice of FreeHand, for `laptop/os/shell/language.js`. The one of gen-ascii-game, for `laptop/os/wallpaper/`, is the same with "Copyright (c) 2026-2027 ankurCES and the Astrid contributors":

```
MIT License

Copyright (c) Microsoft Corporation.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Fetched when you build

`install.sh` gets these from their makers and checks each against a fixed checksum. They are not in this repository.

| Part | Licence |
| --- | --- |
| [Linux 6.11.3 for SDM670](https://gitlab.com/sdm670-mainline/linux) | GPL-2.0-only |
| [Alpine Linux](https://alpinelinux.org) packages, among them BusyBox, Dropbear, Tailscale, wpa_supplicant, cryptsetup, git | Each its own |
| [FFmpeg](https://ffmpeg.org) 6.1.2 | LGPL-2.1-or-later as built here |
| [whisper.cpp](https://github.com/ggml-org/whisper.cpp), [llama.cpp](https://github.com/ggml-org/llama.cpp) | MIT |
| [OpenH264](https://github.com/cisco/openh264) 2.6.0 (Cisco), makes the video for a car's screen | BSD-2-Clause. H.264 is covered by patents in some countries. Cisco pays those fees only for the files it builds itself, not for one built from source as here |
| [OpenSSL](https://www.openssl.org) 3, from Alpine Linux, encrypts the link to a car | Apache-2.0 |
| Whisper "tiny" speech model | MIT |
| [Qwen2.5-0.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) | Apache-2.0 |
| [SmolVLM-256M-Instruct](https://huggingface.co/HuggingFaceTB/SmolVLM-256M-Instruct) | Apache-2.0 |
| [Cactus](https://github.com/cactus-compute/cactus) runtime and [Mirage](https://huggingface.co/Cactus-Compute/mirage) model | Apache-2.0 |
| [SimpleX Chat](https://github.com/simplex-chat/simplex-chat) 7.1.10, run as a separate program | AGPL-3.0 |
| [Chromium](https://www.chromium.org) (windowless build) and the libraries it needs, from Alpine Linux, run as a separate program for the browser | BSD-3-Clause; its parts and the libraries each their own, among them LGPL-2.1 and MPL-2.0 |
| [Open Sans](https://github.com/googlefonts/opensans), the browser's font | OFL-1.1 |
| [lpac](https://github.com/estkme-group/lpac) 2.3.0, loads eSIMs, run as a separate program. Changes: `os/src/lpac.patch` | AGPL-3.0, its library LGPL-2.1 |
| **Firmware of the Pixel 3a** (Google, Qualcomm and others) | **Proprietary.** For your own phone only |

**Do not pass on built images.** They contain the proprietary firmware, and your own keys.

## Desktop app

| Part | Licence |
| --- | --- |
| [PyQt6](https://www.riverbankcomputing.com/software/pyqt/) | GPL-3.0 or commercial. Whoever passes on the app together with PyQt6 has to follow the GPL for the whole, or buy a licence |
| [NumPy](https://numpy.org), [scikit-learn](https://scikit-learn.org) | BSD-3-Clause |
| [blinkpy](https://github.com/fronzbot/blinkpy) | MIT. Not made or supported by Blink |

## Cardputer

PlatformIO fetches these when you build `cardputer/`.

| Part | Licence |
| --- | --- |
| [Arduino core for ESP32](https://github.com/espressif/arduino-esp32) 2.0.17 | LGPL-2.1, its ESP-IDF parts Apache-2.0 |
| [M5Cardputer](https://github.com/m5stack/M5Cardputer), [M5Unified](https://github.com/m5stack/M5Unified), [M5GFX](https://github.com/m5stack/M5GFX) | MIT, M5GFX also FreeBSD |
| [NimBLE-Arduino](https://github.com/h2zero/NimBLE-Arduino) | Apache-2.0 |
| [RadioLib](https://github.com/jgromes/RadioLib) | MIT |

The CardputerZero's program is built from the same M5GFX (0.3.2) and RadioLib (8.0.0). `cardputer-zero/build.sh` fetches them, and these for its card image, which you should not pass on without their sources and licences:

| Part | Licence |
| --- | --- |
| [Raspberry Pi OS](https://www.raspberrypi.com/software/) and [Debian](https://www.debian.org) packages, PyQt6, SciPy and scikit-learn among them | Each its own, under `/usr/share/doc` on the card. The Raspberry Pi firmware may only be used on Raspberry Pi devices |
| [M5Stack's image recipe](https://github.com/CardputerZero/pi-gen), from Raspberry Pi's pi-gen | BSD-3-Clause |
| [M5Stack's drivers](https://github.com/m5stack/m5stack-linux-dtoverlays) for screen, keys and battery | GPL-2.0 |
| [Material Icons](https://fonts.google.com/icons), a few of them as `cardputer-zero/assets` | Apache-2.0 |

The uConsole's image is built by `uconsole/build.sh` from the same program, from Raspberry Pi OS and Debian as above, and from these:

| Part | Licence |
| --- | --- |
| [Microsoft FreeHand](https://github.com/microsoft/FreeHand), the loop of the assistant | MIT |
| [ak-rex's image recipe](https://github.com/ak-rex/ClockworkPi-pi-gen) for ClockworkPi devices, from Raspberry Pi's pi-gen | BSD-3-Clause |
| [ak-rex's kernel](https://github.com/ak-rex/rpi-linux) with the uConsole's screen, keys and battery | GPL-2.0 |
| [Freefall](https://github.com/walidboulanouar/freefall), works the screen by voice, and the Python packages of its brain | MIT; the packages each their own |
| [whisper.cpp](https://github.com/ggml-org/whisper.cpp) with the Whisper models "tiny.en" and "base.en" | MIT |
| [Cactus](https://github.com/cactus-compute/cactus) runtime and [Mirage](https://huggingface.co/Cactus-Compute/mirage) model | Apache-2.0 |
| [YouTube Music Desktop App](https://github.com/ytmdesktop/ytmdesktop) 2.1.0, unchanged, from its own releases, run as a separate program. Not made or supported by YouTube or Google | GPL-3.0 |
| [Tailscale](https://tailscale.com), from its makers' own package source | BSD-3-Clause |
| From Debian, run as programs of their own: [Firefox](https://www.mozilla.org/firefox/) (MPL-2.0; a trademark of Mozilla, only its looks are set here), [mpv](https://mpv.io) (GPL-2.0-or-later), [Remmina](https://remmina.org) (GPL-2.0-or-later), [Wireshark's tools](https://www.wireshark.org) (GPL-2.0-or-later), [GitHub CLI](https://cli.github.com) (MIT) and the others in `uconsole/stage/00-astrid/00-packages-nr` | Each its own, under `/usr/share/doc` on the card |

Astrid OS for laptops is put together by `laptop/iso` from [Arch Linux](https://archlinux.org) packages, each under its own licence, and from our window engine and piece language named above. For speech:

| Part | Licence |
| --- | --- |
| [whisper.cpp](https://github.com/ggml-org/whisper.cpp) and [ggml](https://github.com/ggml-org/ggml), from Arch | MIT |
| Whisper "base.en" speech model (OpenAI), as `ggml-base.en-q5_1.bin` from [ggerganov/whisper.cpp](https://huggingface.co/ggerganov/whisper.cpp) | MIT, Copyright (c) 2022 OpenAI |

For the face that opens the lock. The two networks are not in the repository:

| Part | Licence |
| --- | --- |
| [YuNet](https://huggingface.co/opencv/face_detection_yunet), finds a face, as `face_detection_yunet_2023mar.onnx` | MIT |
| [SFace](https://huggingface.co/opencv/face_recognition_sface), tells faces apart, as `face_recognition_sface_2021dec.onnx` | Apache-2.0 |
| [ONNX Runtime](https://github.com/microsoft/onnxruntime), runs both, from Arch | MIT |

For the sheets of the laptop (mail, files, notes, code) and what stands beside them, from Arch:

| Part | Licence |
| --- | --- |
| [KSyntaxHighlighting](https://invent.kde.org/frameworks/syntax-highlighting), the colors of code | MIT |
| [mpv-mpris](https://github.com/hoyon/mpv-mpris), the keys for films and music | MIT |
| [picocom](https://github.com/npat-efault/picocom), the line to a board | GPL-2.0-or-later |

For the picture of the laptop's screen on the person's own phone (`laptop/os/door/out`), also from Arch:

| Part | Licence |
| --- | --- |
| [gst-plugin-pipewire](https://pipewire.org), the picture of the screen | MIT |
| [gst-plugin-va](https://gstreamer.freedesktop.org), makes the film of it on the Intel chip | LGPL-2.1-or-later |

For the boxes, Astrid's pieces that bring a page of their own (`laptop/os/box/host.py`), also from Arch:

| Part | Licence |
| --- | --- |
| [PyQt6](https://www.riverbankcomputing.com/software/pyqt/) and PyQt6-WebEngine | GPL-3.0 or commercial. Our file stays under MIT, but whoever passes on a finished image of the laptop with both in it has to follow the GPL for this program: its text, and the source of both parts |
| [Qt WebEngine](https://doc.qt.io/qt-6/qtwebengine-licensing.html) with Chromium | LGPL-3.0 or commercial; Chromium BSD-3-Clause, its parts each their own |

Only this process, and the one that draws films, imports PyQt6. The desktop, the keeper of the pieces and Astrid's core speak with it in lines of JSON.

The head that the lock screen of the laptop looks for (`laptop/os/door/head.png`, made by `make-head.py` beside it):

| Part | Licence |
| --- | --- |
| The base mesh of [MakeHuman](http://www.makehumancommunity.org) and eight of its shapes, mixed into a head that is nobody's | CC0, released by Data Collection AB, Joel Palmius and Jonas Hauquier |

For films from web pages (`laptop/os/skills/film` and `laptop/os/skills/cinetic-studio`). Its host imports PyQt6 too, as a process of its own:

| Part | Licence |
| --- | --- |
| [three.js](https://threejs.org) r188, in `kit/three`: the core and a few of its add-ons, unchanged | MIT, Copyright © 2010-2026 three.js authors |
| [meshoptimizer](https://github.com/zeux/meshoptimizer) 1.3, its decoder, comes with three.js | MIT, Copyright (C) 2016-2026 Arseny Kapoulkine |
| [fflate](https://github.com/101arrowz/fflate) 0.8.4, comes with three.js | MIT |
| Cinetic v3, a skill for directing launch films and moving words, unchanged | MIT, Copyright (c) 2026 Leonxlnx |
| The pictures of real places that come with Blender, by Greg Zaal ([Poly Haven](https://polyhaven.com)). Not in the repository, read from Blender when it is installed | CC0 |

How mesh packets are built was learned from the public documentation and source code of [Meshtastic](https://meshtastic.org). None of its code is used. Meshtastic is a trademark of Meshtastic LLC, which has no part in this project.

## Data from the network

| Data | From | Terms |
| --- | --- | --- |
| Streets, water, parks | © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, through the Overpass API, or from files you fetch at [Geofabrik](https://download.geofabrik.de) | ODbL 1.0 |
| Streets in the laptop's world, as the devices saved them: `laptop/os/world` fetches none itself | © OpenStreetMap contributors, through the person's own collection | ODbL 1.0 |
| Buildings | [Overture Maps Foundation](https://overturemaps.org), © OpenStreetMap contributors and others | ODbL 1.0 |
| Aircraft | [adsb.lol](https://www.adsb.lol) | ODbL 1.0 |
| Ships | [Fintraffic / Digitraffic](https://www.digitraffic.fi/en/) | CC BY 4.0 |
| Earthquakes, weather, space weather, natural events, buoys | USGS, NOAA, NASA | Public domain |
| Internet outages | [IODA](https://ioda.inetintel.cc.gatech.edu), Georgia Tech | See their page |
| Headlines | BBC, Al Jazeera (RSS) | Theirs; shown as headline and link only |
| Towns of the United States and where they are, in `laptop/os/pieces/places.txt`, made by `laptop/os/pieces/make-places` | [US Census Bureau](https://www.census.gov/geographies/reference-files/time-series/geo/gazetteer-files.html), the file `2025_Gaz_place_national` | Public domain |
| Position from the networks around, only on the uConsole and only when switched on | [beaconDB](https://beacondb.net) | See their page. Its makers write that they do not keep what is asked |
| Rough position from the internet address, position of the space station | [ipwho.is](https://ipwho.is), [wheretheiss.at](https://wheretheiss.at) | See their pages |

If you publish a picture with a map in it, name the source: "© OpenStreetMap contributors, Overture Maps Foundation".
