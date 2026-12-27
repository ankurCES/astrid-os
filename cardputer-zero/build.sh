#!/bin/bash
# Builds Astrid's card image for the M5Stack CardputerZero: build/zero/astrid-zero.img. It holds no names, keys or passwords; write-card.sh adds yours to the card.
# Needs Docker and about 12 GB of space. The first run takes about half an hour; after that only Astrid's own part is made again, in a few minutes. `build.sh program` only compiles and checks the program.
set -eu; HERE=$(cd "$(dirname "$0")" && pwd); ROOT=$(dirname "$HERE"); W=$ROOT/build/zero; P=$W/pi-gen; mkdir -p "$W/lib" "$W/obj"
RECIPE=3b0e6f61520afb59598b188c803c1b9e8d63737f DRIVERS=a3fd3e83c0247e16e194e7e40f7fc1f5be933dd4 # versions of M5Stack's recipe and drivers that are known to run on the device
get() { [ -d "$W/lib/$1" ] && return; git clone -q --depth 1 --branch "$3" "https://github.com/$2.git" "$W/lib/$1"; } # what draws on the small screen, and what speaks to the LoRa radio
get M5GFX m5stack/M5GFX 0.3.2; get RadioLib jgromes/RadioLib 8.0.0

# the program
docker build -q -t astrid-zero-cc - > /dev/null <<'D'
FROM debian:trixie
RUN apt-get update && apt-get install -y --no-install-recommends g++ make iw libssl-dev
D
docker run --rm -v "$ROOT:/w:ro" -v "$W/obj:/o" -w /w/cardputer-zero astrid-zero-cc sh -c "make -j$(getconf _NPROCESSORS_ONLN) OUT=/o ${MESH_HZ:+MESH_HZ=$MESH_HZ} > /tmp/log 2>&1 || { grep -A3 error /tmp/log | head -40; exit 1; }; /o/astrid check"
[ "${1:-}" != program ] || exit 0

# what goes to /opt/astrid
rm -rf "${W:?}/files"; O=$W/files/opt/astrid; mkdir -p "$O/deck" "$W/files/units"; cp "$W/obj/astrid" "$HERE"/system/*.sh "$HERE/system/github" "$O/"; cp "$HERE"/system/*.service "$W/files/units/"; cp "$HERE/system/st7789" "$W/files/"
cp "$ROOT"/deck/*.py "$O/deck/"; cp -R "$ROOT/deck/qml" "$ROOT/deck/fonts" "$O/deck/"; find "$W/files" -name .DS_Store -delete

# the system
[ -d "$P" ] || git clone -q https://github.com/CardputerZero/pi-gen.git "$P"; git -C "$P" checkout -qf $RECIPE; S=$P/stage2/05-cardputerzero
rm -f "$S"/02-run.sh "$S"/03-run.sh "$S"/04-run.sh; : > "$S/00-packages" # M5Stack's launcher, its apps and their fonts: not needed here
perl -pi -e "s{^git clone --depth=1 (\S+) .*}{git clone -q \$1 /tmp/dtoverlays && git -C /tmp/dtoverlays checkout -q $DRIVERS}; s{^ +/tmp/dtoverlays\n}{}" "$S/01-run.sh"; grep -q "checkout -q $DRIVERS" "$S/01-run.sh"
touch "$P/stage2/SKIP_IMAGES"; rm -rf "${P:?}/stage-astrid"; cp -R "$HERE/stage" "$P/stage-astrid"; cp -R "$W/files" "$P/stage-astrid/files"
cat > "$P/config" <<C
IMG_NAME=astrid-zero
IMG_DATE=now
RELEASE=trixie
ARCH=arm64
STAGE_LIST="stage0 stage1 stage2 stage-astrid"
DEPLOY_COMPRESSION=none
IMAGE_TOTAL_SIZE=5368709120
export ROOT_MIN_FREE=$((600 * 1024 * 1024))
TARGET_HOSTNAME=astrid-zero
RANDOMIZE_DISK_ID_ON_FIRST_BOOT=0
WPA_COUNTRY=${COUNTRY:-US}
TIMEZONE_DEFAULT=UTC
KEYBOARD_KEYMAP=us
ENABLE_SSH=1
FIRST_USER_PASS=$(openssl rand -hex 24)
DISABLE_FIRST_BOOT_USER_RENAME=1
C
cd "$P"; export CONTAINER_NAME=astrid_zero PRESERVE_CONTAINER=1; rm -f stage[012]/SKIP
if [ -n "$(docker ps -aq --filter name='^astrid_zero$')" ]; then export CONTINUE=1; docker run --rm --volumes-from astrid_zero debian:trixie sh -c 'rm -f /pi-gen/deploy/*; test -e /pi-gen/work/*/stage2/rootfs/etc/cardputerzero-dtoverlays.commit' && touch stage0/SKIP stage1/SKIP stage2/SKIP; fi
rm -rf "${P:?}/deploy"; ./build-docker.sh; I=$(ls deploy/*.img); [ "$(stat -f %z "$I" 2>/dev/null || stat -c %s "$I")" = 5368709120 ]; mv "$I" "$W/astrid-zero.img"; echo "Done: build/zero/astrid-zero.img"
