# Contributing

Thank you for helping. Fixes, ports to other phones, translations of the word lists and better documentation are all welcome.

**Contents:** [What is not accepted](#what-is-not-accepted) · [Setting up](#setting-up) · [Checks](#checks) · [Sending a change](#sending-a-change) · [Style](#style) · [Bringing it to another phone](#bringing-it-to-another-phone) · [Reporting a problem](#reporting-a-problem)

## What is not accepted

Astrid OS only listens. This is the one rule that is not up for discussion, also not behind a switch, a build option or a warning.

- **Nothing that acts on other people's devices or networks:** joining without permission, jamming, disconnecting, imitating, cracking, replaying, injecting.
- **Nothing that reads contents:** traffic, messages, calls, or names and sentences from the microphone.
- **No sound recordings.** Sound becomes levels and single words from a fixed list, and is overwritten at once.
- **No hidden collecting.** Whatever uses the microphone or camera shows it in the status bar and has a way to stop there.
- **No sending of collected data** anywhere the owner has not set up.

The word lists leave out health, money, politics, religion and names on purpose. Please keep it that way.

## Setting up

You do not need a phone for most work.

| To work on | You need |
| --- | --- |
| The phone's screens | Rust. The screens are drawn on your computer as pictures |
| The desktop app | A Mac, Python 3.12 and the [made-up data](README.md#try-it-without-a-phone) |
| The TV app | Android SDK with platform 34, NDK, JDK 17 |
| Images for the phone | Everything in ["What you need"](README.md#what-you-need) |

`./install.sh --build` builds all images and does not touch a phone.

## Checks

Run those for the part you changed. There is no server that does it for you.

| Part | Command |
| --- | --- |
| Phone screens and logic | `cd vela-rs && cargo test -p vela-gfx --target aarch64-apple-darwin` (on Linux: your own target) |
| Pictures of every screen | The same with `VELA_SHOTS=/some/folder` in front |
| Desktop app | Each of `wigle.py`, `intel.py`, `brain.py`, `eyes.py`, `ask.py`, `nebula.py`, `touch.py`, `live.py`, `town.py`, `explore.py`, `band.py` and `region.py` in `deck/` checks itself: `cd deck && .venv/bin/python intel.py` |
| Car screen | `python3 os/test/headunit.py usb` plays the car for a phone on this computer's USB port. Switch "Car screen" on first and allow "Bench Car" on the phone. Needs ffmpeg and libusb. Without a phone: `serve_a_car` in `vela-rs/vela-gfx/src/shots.rs` |
| TV app | `deck/screen/build.sh` checks the home screen while it builds |
| Sealing of keys | `python3 os/seal.py TEST < /dev/null > /dev/null` checks the cipher against RFC 8439 |
| Install script | `bash -n install.sh`, then `./install.sh --fresh --dry-run` |
| Start script of the phone | `sh -n os/rootfs/init` |

New logic with a branch, a loop or a parser gets one small check beside it, in the same way. No test frameworks.

## Sending a change

1. For anything bigger than a fix, open an issue first and say what you want to do.
2. Work on a branch. One subject for each pull request.
3. Say what you checked, and on what: a phone, your computer, or not at all. "Not tested on a phone" is a fine answer; leaving it out is not.
4. For changes you can see, add a picture before and after, made with the made-up data.
5. Update the documentation in the same change.

**Before you send, look for private things.** These must never be in a change, a picture or an issue:

- keys, passwords, tokens, `.env`, `secrets/`, or an image from `build/`
- collected data: drives, memory, sound maps, photos
- names or addresses of real networks and devices, serial numbers, positions
- firmware

`.gitignore` covers the usual places, but it cannot see into a picture. If a key did get out, replace it at once; deleting the commit is not enough.

**Licence:** by sending a change you agree that it is published under the [MIT licence](LICENSE), and GPL-2.0 for changes to the kernel. If you bring in someone else's work, name it with its licence in [THIRD_PARTY.md](THIRD_PARTY.md).

## Style

- **Small.** Prefer what the system or the standard library already has. A new dependency needs a reason; the phone's programs have none.
- **Plain words on screen.** Short sentences, no jargon, no exclamation marks. Say what happened and what to do.
- **The look** is described in [docs/UI.md](docs/UI.md): black, white, and one gold that means "Astrid, or something needs you".
- **Quiet.** The phone lives on a battery. Nothing polls, animates or listens without a reason.
- **Trust nothing from the air.** Names and data from radios, codes and feeds are untrusted: check lengths, never put them into a command.

Tasks are kept with [beads](https://github.com/gastownhall/beads): `bd ready` lists open ones. You do not need it to contribute.

## Bringing it to another phone

The best candidates are in the [list of future devices](README.md#future-devices). You need an unlocked bootloader, a device description in mainline Linux or a close relative of it, and patience.

| What | Where | What changes |
| --- | --- | --- |
| Kernel source and device description | `install.sh`, `kernel` | The source tree and the name of the `.dtb` |
| Kernel settings | `os/kernel/config-*` | Display, touch, sound, camera and charger drivers |
| Boot image | `os/pack_bootimg.py` | Header version, page size and offsets. The Pixel 3a uses version 0 and must stay below 32 MB |
| Firmware | `install.sh`, `firmware` | Files and the paths the kernel looks for them |
| Partitions | `os/initramfs`, `os/rootfs/init`, `install.sh` | The names. They are looked up by name, not by number |
| Which phone it is | `install.sh`, `phone` | The answer to `fastboot getvar product` |
| Screen size | `vela-rs/vela-gfx`, `vela-rs/boot-splash` | Written for 1080 × 2220 |
| Cameras | `vela-rs/vela-cam`, `vela-rs/vela-camview` | Sensor names, formats and routes. The Pixel 3a has IMX363 and IMX355 |
| Buttons | `vela-rs/vela-ptt` | Usually nothing |

A good order: kernel with a picture on the display, touch, USB network and SSH, Wi-Fi, sound, Bluetooth, GPS, cameras.

**Never write to** `persist`, `modemst1`, `modemst2`, `fsg`, `fsc` or the partitions of the bootloader. They hold what makes the phone that phone, and no download brings them back. Keep a copy of every partition you replace. First start a new kernel with `fastboot boot boot.img`, which changes nothing on the phone.

A phone moves to "supported" when its images start from a clean install, an update keeps the data, and someone uses it.

## Reporting a problem

Say what you did, what you expected and what happened, and which phone and version. Useful logs, with the phone on USB:

```bash
python3 deck/link.py 'dmesg | tail -100'
```

For the car screen add `cat /run/vela-car.log`, and the car's make, model and year.

Read them before you post them: they can contain the names of networks near you.

**A security problem** should not go into a public issue. Use "Report a vulnerability" under the repository's Security tab.
