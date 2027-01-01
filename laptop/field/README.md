# The field: the window engine of Astrid OS

A fork of [niri](https://github.com/niri-wm/niri) 26.12 whose window layout is ours. What it does and why is in [DESIGN.md](DESIGN.md). Everything in this folder is under the GPL-3.0-or-later like niri ([LICENSE](LICENSE)), not under the MIT license of the rest of the repository. The niri people do not know this version: report its faults here, not there.

| File | What it is |
| --- | --- |
| `src/` | our own files, in the places they have in niri's source |
| `field.patch` | our changes to niri's files |
| `PKGBUILD` | the version of niri, by its commit, and how the Arch package `niri` is made from it |
| `build.sh` | makes the package |
| `save` | writes `src/` and `field.patch` from the source you work in |

## Build it

`sudo laptop/field/build.sh`, on Linux with Docker or Podman, makes `laptop/out/niri.pkg.tar.zst` in about 4 minutes. The first time it fetches niri's source and crates into `laptop/out/field`, checks them, and from then on needs only Arch's packages. It compiles without a network, runs niri's tests and ours, then installs the package in a second container over Arch's niri, updates that system, reads our settings with it and removes it. If one of these fails, there is no new package.

`laptop/update.sh NAME` sends it to a laptop together with the desktop. The engine that runs there goes on until the next sign-in, with the settings it has: it does not read new ones any more, as they are for the new engine.

The package is called `niri` too, with a higher "epoch", so a system update never puts Arch's own back. When Arch raises a library that this engine cannot use yet, the laptop is not updated at all, and `os-sys update` says why. Then build the package again and send it with `SYSTEM=1 laptop/update.sh NAME`: that updates everything from Arch and the engine in one step, as neither goes without the other. To go back to Arch's niri: `sudo pacman -S niri`. It does not know our settings.

## What changes with 26.12

- niri no longer knows `keep-max-bpc-unchanged`, and it refuses words that it does not know. Whoever has them in `~/.config/astrid/niri.kdl` deletes them before the update. Otherwise the whole file is put aside at the next sign-in, as `niri.kdl.wrong`, and a message says so.
- Colors go to the screen with 10 bits. niri's documentation warns that the screen can stay dark or white then on some computers with Intel and NVIDIA together. `debug { disable-10bit-output; }` in `os/etc/niri/config.kdl` and `os/etc/greetd/niri.kdl` switches it off. 26.04 refuses these words, so they go to a laptop together with this engine.
- After a held Escape a program that shared the screen or a window gets no picture until it connects anew, which mostly means until it is started again. One that shares through the portal, such as a browser, goes on, but the person is asked again.

## Work on it

The source to work in is `laptop/out/field/niri`. Put our part into a fresh one with `cp -R laptop/field/src/. laptop/out/field/niri/` and, in that folder, `git apply --3way ../../../field/field.patch`. Afterwards `laptop/field/save` stores what you did; it only reads there.

`sudo WARM=~/.cache/field-warm laptop/field/build.sh` keeps what was compiled in the folder named, so the next package takes about a minute. It skips the tests, so build once without it before anybody else gets the package.

Some tests share a window and the screen with real programs or listen to the keys, over a bus and a PipeWire of their own. Without `dbus-daemon`, `pipewire` or a graphics chip they print NOT TRIED and pass. In tests the engine writes to `/run/astrid/out`, calls the door and reads what was left open behind the lock only where the test tells it to. So a hidden engine made from them puts nobody out and lets nobody in. One that is told the real paths runs in `bwrap` with folders of its own there, or it would call the person's own door.

While a GTK 4 program draws with Vulkan on the same Intel chip, what we draw comes out wrong, and tests that compare pictures fail: corners of a rectangle land in the upper left corner of the screen, so triangles lie across it. Those that compare a whole screen say so: "above 0 it is not our memory". `GSK_RENDERER=gl` for that program helps. The cause is not known. About two of three new drawing contexts drew wrong beside such a program, none without it or beside the same program with OpenGL, and one that lives long gets worse and better again. It stays the same without instancing, with Mesa's `INTEL_DEBUG` words noccs, nofc, stall, sync, no8 and no16,no32, and the buffers with the corners still hold the right numbers. mpv with Vulkan does no harm, and a small program of ours that draws rectangles with OpenGL was never hit.

## Go to the next niri version

1. `laptop/field/save`, then move `laptop/out/field` out of the way and clone the new version: `git clone -b v27.04 https://github.com/niri-wm/niri laptop/out/field/niri`
2. Put our part in as above. Where niri changed the same lines, git marks both in the file, as in a merge. For `Cargo.lock` take niri's, then `cargo metadata` in that folder writes our line again.
3. In `PKGBUILD` set `pkgver`, `_commit` (`git rev-parse HEAD`) and `_vendor`, the sha256 of the file with the vendored dependencies on niri's release page.
4. `laptop/field/save`, then `sudo laptop/field/build.sh`. niri's own tests run without our layout: if one fails, our changes broke something of niri.
