# Astrid OS on your laptop

For somebody who has never seen it: from an empty USB stick to the first hour of use. Writing the stick takes about ten minutes, installing five.

**Installing erases the whole disk of that laptop.** There is no "beside Windows". Save what you want to keep first.

## What you need

| | |
| --- | --- |
| A laptop or PC | x86_64, UEFI, a disk inside of 32 GB or more, better 128 GB. It is used daily on one machine, an Acer Predator with Intel and NVIDIA graphics, and tested in virtual machines. Others are likely to work, but nobody has tried |
| A USB stick | 8 GB or more. Everything on it is erased |
| A network | not to install, but for everything after that |
| The image | `astrid-os-DATE-x86_64.iso` and the small file `.sha256` beside it |

There is no image to download yet. You build it on a Linux computer with Docker or Podman and about 15 GB of space, first the window engine, then the image:

```bash
sudo laptop/field/build.sh
```

```bash
sudo laptop/build.sh
```

It lands in `laptop/out`. Nothing of whoever built it is inside: `laptop/check-image` looks for keys, names and networks at the end, and an image in which it finds something is called `.private` and is not for others.

Astrid herself, the assistant, comes from a repository that is not public yet. Without her the desktop, mail, files, notes, search, voice, updates and everything else here work, and nobody answers questions.

## Write the stick

On a **Mac**. Without a name it only lists the sticks. It asks again before it erases, and reads the stick back:

```bash
laptop/write-stick.sh
```

On **Linux**, where `/dev/sdX` is the stick, which `lsblk` shows. The wrong letter erases the wrong disk:

```bash
sudo dd if=astrid-os-DATE-x86_64.iso of=/dev/sdX bs=4M conv=fsync status=progress
```

On **Windows** use Rufus and choose "DD image" when it asks.

## Start from it

1. Put the stick in, turn the laptop on and press the key for its boot menu: often F12, on others F2, F9, Esc or Del.
2. Choose the stick, the line with UEFI if there are two.
3. If it refuses the stick, turn **Secure Boot** off in the laptop's settings. You can turn it on again later, with your own keys.

Only the disk inside is offered. If none is found, look in the settings for "VMD", "RAID" or "Intel RST" and choose AHCI.

## Install

It asks, and nothing is changed before you have typed `ERASE`:

| It asks | What to know |
| --- | --- |
| Keyboard | Enter for US. `?` shows the names of all others, such as `uk` or `de` |
| `ERASE` | shows the disk with its name and size before. Look at it |
| A name and a password | to sign in, and for what needs more than a yes |
| A phrase for the disk | The disk is encrypted and the laptop's security chip opens it by itself. When the chip does not, only this phrase does. **Write it on paper.** Nobody can bring your files back without it |
| A name for the computer | as your other devices will see it |

Then take the stick out and press Enter.

## The first minutes

Sign in. A small panel shows you around: the look, Wi-Fi, the time, and five things to try. Each goes on when you have done it, and "Skip this" leaves one out. Type `tour` in the Line to see it again.

What to remember:

| Keys | |
| --- | --- |
| **Super+Space** | the Line: programs, files, settings, questions, all in one place |
| **Super+Space, held** | the same with your voice, in English. It is worked out on the laptop |
| **Super, held** | shows what is open, with names and numbers. Super+3 goes to the third |
| **Super+W, Super+L** | closes a window, locks the screen |
| **Super+Y, held for a second** | allows a change to the system. Only a real keyboard can, no program |

`keys` in the Line shows the others. A **Flare** is a place of its own for a project, with its windows: Super+N makes one, Super+Z shows all from afar.

## Programs

Type `install` and a name in the Line. It looks in Arch Linux's own packages and on Flathub, shows what would change, and waits for Super+Y. `remove` takes one away again.

## Updates, and back again

Type `update` in the Line, or `os-sys update` in a terminal. Packages and new versions of this desktop come together. A new version counts only if it is signed with a key that is already on your laptop.

Before each change the system keeps itself as it is. So there are two ways back:

- **You do not like it.** Type `go back` in the Line, choose a state, Super+Y, restart. Your own files are not touched by that.
- **It does not start.** Wait, about five minutes. If the sign-in does not show after two starts, the third is the system from before the change, by itself. It says so, and how to stay with it.

In the menu at the start the state from before is also there to choose, and an older kernel.

## Secure Boot

Without it, somebody who has your laptop in their hands for a while could change what starts, before the disk is opened. With it only what your own laptop signed starts, and what Microsoft or the maker of the laptop signed.

1. Have the phrase of your disk at hand.
2. Restart into the laptop's settings: `systemctl reboot --firmware-setup`. Clear the Secure Boot keys there. It is called "Setup Mode", "Erase all Secure Boot settings" or "Reset to setup mode". Save.
3. Type `secure boot` in the Line, and hold Super+Y. The laptop makes keys of its own, signs, and gives them to the firmware together with Microsoft's and the maker's, as graphics chips need those.
4. Restart. It asks for the phrase, once. If Secure Boot is not on then, turn it on in the settings.

Updates are signed by themselves. To start from a stick again, turn it off first. While it is off, every start asks for the phrase. Set a password for the laptop's settings too, or anybody can turn it off.

## From your phone

Type `phone` in the Line. With Tailscale on both, a browser shows the laptop's screen and can work on it, only for devices that you let in one by one. The laptop shows who is there, and a held Esc puts everybody out.

## When something is wrong

| What you see | What to do |
| --- | --- |
| The laptop starts Windows or nothing | Choose the stick, or "Astrid OS", in the boot menu. In the settings put it first |
| It asks for the phrase of the disk, though it did not before | The settings of the laptop or its firmware changed, so the chip is careful. Type the phrase. If it goes on asking: `sudo systemd-cryptenroll --wipe-slot=tpm2 --tpm2-device=auto --tpm2-pcrs=7 /dev/DISK`, with the name that `lsblk` shows beside `crypto_LUKS` |
| A black screen after an update | Hold the power button and start again. After two starts that fail the state from before comes by itself |
| A program does not open | `journalctl --user -b` in a terminal has its last words |
| No Wi-Fi | Connect a cable, or your phone by USB with its hotspot on, and update: a newer kernel may know your Wi-Fi chip |
| You forgot your password, but have the phrase | Start from the stick, press Ctrl+C at the first question, open the disk with `cryptsetup open /dev/DISK astrid`, `mount -o subvol=@ /dev/mapper/astrid /mnt`, then `arch-chroot /mnt passwd NAME` |
| You want the old system back | Its maker's own stick. Nothing of it is left on the disk |

Something else: open an issue, with what you did, what you saw, and the name of the laptop. Leave names, addresses and keys out.
