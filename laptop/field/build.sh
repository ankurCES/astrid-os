#!/bin/bash
# Makes the package of the engine: laptop/out/niri.pkg.tar.zst. On a Linux computer with Docker or Podman, as root; 4 minutes on the Predator, about 6 GB of space
#   sudo laptop/field/build.sh
#   FROM=folder with niri's source (niri, a git clone) and the crates it needs (dl/vendor.tar.xz). Without it: laptop/out/field. What is missing there is fetched
#   WARM=folder that keeps what was compiled: the next package takes about a minute. Its source is replaced by ours, and nothing is tested: for trying things out
set -euo pipefail
if [ -z "${INSIDE:-}" ]; then
  F=$(cd "$(dirname "$0")" && pwd) OUT=$(dirname "$F")/out; FROM=${FROM:-$OUT/field}; mkdir -p "$OUT" "$FROM/dl" ${WARM:+"$WARM"}; FROM=$(realpath "$FROM") WARM=${WARM:+$(realpath "$WARM")}
  D=$(command -v docker || command -v podman); REL=$(date -u +%Y%m%d.%H%M); P=niri-$REL.pkg.tar.zst; trap 'rm -f "$OUT/$P"' EXIT
  # SYS_ADMIN is what taking the network away from the compiler needs, and the tests draw with the graphics card if there is one
  G=$([ ! -e /dev/dri ] || echo --device=/dev/dri); run() { $D run --rm --cap-add SYS_ADMIN $G -e INSIDE="$1" -e REL="$REL" -e WARM="$WARM" -e P="$P" -v "$F:/field:ro" -v "$F/../os/etc/niri:/etc/niri:ro" -v "$FROM:/from" -v "$OUT:/out" ${WARM:+-v "$WARM:$WARM"} -v astrid-pacman:/var/cache/pacman/pkg docker.io/library/archlinux:latest bash /field/build.sh; }
  run build; [ -n "$WARM" ] && echo 'Not tested. Build it without WARM before anybody else gets it' || run try; mv "$OUT/$P" "$OUT/niri.pkg.tar.zst"; ls -la "$OUT/niri.pkg.tar.zst"; exit
fi
. /field/PKGBUILD; get() { pacman -Syu --noconfirm --noprogressbar --needed "$@" >/dev/null; }

if [ $INSIDE = build ]; then
  get base-devel rsync "${makedepends[@]}" "${checkdepends[@]}" ${depends[@]/xdg-*}; n=/p/src/niri t=/tmp/niri; mkdir -p /p/src $t; if [ -n "$WARM" ]; then ln -s "$WARM" $n; else mkdir $n; fi; u=$(stat -Lc %u $n); [ $u != 0 ] || u=1000; useradd -mu $u b
  g=https://github.com/niri-wm/niri; [ -e /from/niri ] || { git -c advice.detachedHead=false clone -q -b v$pkgver $g /from/niri; chown -R --reference=/from /from/niri; }
  v=/from/dl/vendor.tar.xz; right() { sha256sum -c --status <<< "$_vendor  $v"; }; right || { curl -fLo $v $g/releases/download/v$pkgver/niri-$pkgver-vendored-dependencies.tar.xz; chown --reference=/from $v; right; }
  # niri's source as the commit names it, whatever the clone has open; ours; and where cargo finds the crates
  git -c safe.directory='*' -C /from/niri archive $_commit | tar -xC $t; cp -r /field/src/. $t/; cd $t; git apply /field/field.patch; mkdir -p .cargo
  { printf '[source.crates-io]\nreplace-with = "vendor"\n[source.vendor]\ndirectory = "vendor"\n'; grep -o 'git+[^#"]*' Cargo.lock | sort -u | sed -E 's|git\+(.*)\?rev=(.*)|[source."&"]\ngit = "\1"\nrev = "\2"\nreplace-with = "vendor"|'; } > .cargo/config.toml
  rsync -rlpc --delete --exclude=/vendor --exclude=/target $t/ $n/  # writes only what differs, or cargo would compile it all again
  [ "$(cat $n/vendor/.sha256 2>/dev/null)" = $_vendor ] || { rm -rf $n/vendor; tar -xf $v -C $n; echo $_vendor > $n/vendor/.sha256; }
  cp /field/PKGBUILD /p/; chown -R b /p $n/; cd /p; HOME=/home/b unshare -n runuser -u b -- makepkg -d ${WARM:+--nocheck}
  chown --reference=/out niri-*.pkg.tar.zst; mv niri-*.pkg.tar.zst "/out/$P"
else  # as on a laptop: ours comes in place of Arch's, stays there when the system is updated, reads our settings, says where it crashed, and can go
  ok() { echo "$*: ok"; }; get niri xdg-desktop-portal-gtk; pacman -Qlq niri | sort > /tmp/arch
  pacman -U --noconfirm --noprogressbar "/out/$P" >/dev/null; pacman -Qlq niri | sort | comm -3 /tmp/arch -; get; [ "$(pacman -Q niri)" = "niri $epoch:$pkgver-$REL" ]; ok 'an update leaves it alone'
  niri --version; niri validate; { niri panic 2>&1 || true; } | grep -A1 cause_panic | grep src/utils/mod.rs; pacman -R --noconfirm niri >/dev/null; [ ! -e /usr/bin/niri ]; ok 'it can be removed'
fi
