#!/bin/bash
# Builds Astrid's card image for the ClockworkPi uConsole with a Raspberry Pi CM4: build/uconsole/astrid-uconsole.img. It holds no names, keys or passwords; write-card.sh adds yours to the card.
# Needs Docker and about 25 GB of space. The first run takes about an hour; after that only Astrid's own part is made again, in some minutes.
#   build.sh           the whole image        build.sh program   only compiles and checks the collecting program        build.sh base   only the system below Astrid        build.sh files   only what belongs to Astrid (for update.sh)
set -eu; HERE=$(cd "$(dirname "$0")" && pwd); ROOT=$(dirname "$HERE"); W=$ROOT/build/uconsole; P=$W/pi-gen; NAME=astrid_uconsole; mkdir -p "$W/lib" "$W/obj" "$W/voice"
RECIPE=4c90542730df02de39ae97ca1139ec753624cd37 FREEHAND=6812004f612c3814039ad331217360b39c3680c0 FREEFALL=f5e19abac1d4d8f6868625b83ff0ccc30ab6e65d # versions of ak-rex's recipe (kernel, screen, keys, battery), of FreeHand and of Freefall that are known to work here
at() { [ -d "$1" ] || git clone -q "$2" "$1"; git -C "$1" cat-file -e "$3^{commit}" 2>/dev/null || git -C "$1" fetch -q origin "$3"; git -C "$1" checkout -qf "$3"; }

if [ "${1:-}" != base ]; then
  # the program that listens: the CardputerZero's, without its small screen
  for l in M5GFX RadioLib; do [ -d "$W/lib/$l" ] || { [ -d "$ROOT/build/zero/lib/$l" ] && cp -R "$ROOT/build/zero/lib/$l" "$W/lib/$l"; } || git clone -q --depth 1 --branch "$([ $l = M5GFX ] && echo 0.3.2 || echo 8.0.0)" "https://github.com/$([ $l = M5GFX ] && echo m5stack || echo jgromes)/$l.git" "$W/lib/$l"; done
  docker build -q -t astrid-uconsole-cc - > /dev/null <<'D'
FROM debian:trixie
RUN apt-get update && apt-get install -y --no-install-recommends g++ make iw libssl-dev cmake git curl unzip ca-certificates
D
  docker run --rm -v "$ROOT:/w:ro" -v "$W/obj:/o" -w /w/cardputer-zero astrid-uconsole-cc sh -c "make -j$(getconf _NPROCESSORS_ONLN) OUT=/o LIB=/w/build/uconsole/lib DEVICE=UCONSOLE > /tmp/log 2>&1 || { grep -A3 error /tmp/log | head -40; exit 1; }; /o/astrid check"
  [ "${1:-}" != program ] || exit 0
  docker run --rm -v "$HERE/voice:/w:ro" -v "$W/voice:/o" astrid-uconsole-cc bash /w/get.sh /o  # speech

  # what goes to /opt/astrid
  at "$W/lib/freehand" https://github.com/microsoft/FreeHand.git $FREEHAND; at "$W/lib/freefall" https://github.com/walidboulanouar/freefall.git $FREEFALL
  rm -rf "${W:?}/files"; O=$W/files/opt/astrid; mkdir -p "$O/deck" "$O/freehand" "$O/voice" "$O/freefall-src" "$W/files/units"; cp "$W/obj/astrid" "$HERE"/system/*.sh "$HERE"/system/{sway.conf,mark.png,local.nft} "$ROOT"/cardputer-zero/system/{github,sync.sh,first.sh} "$O/"; cp "$HERE"/system/*.service "$W/files/units/"; cp -R "$HERE/harness" "$HERE/web" "$O/"; cp "$HERE"/voice/{hands.py,freefall.toml} "$W"/voice/{whisper-server,ggml-*.bin,LICENSE.whisper,libcactus.so,mirage.cact} "$O/voice/"
  cp -R "$W/lib/freefall/src" "$W/lib/freefall/LICENSE" "$W/lib/freefall/scripts/brain-lock.txt" "$O/freefall-src/"; echo $FREEFALL > "$O/freefall-src/commit"
  cp -R "$W/lib/freehand/src/freehand/runtime" "$W/lib/freehand/src/freehand/__init__.py" "$W/lib/freehand/LICENSE" "$O/freehand/"; cp -R "$HERE/system/etc" "$W/files/etc"
  cp "$ROOT"/deck/*.py "$O/deck/"; cp -R "$ROOT/deck/qml" "$ROOT/deck/fonts" "$O/deck/"; find "$W/files" \( -name .DS_Store -o -name __pycache__ \) -prune -exec rm -rf {} +
  [ "${1:-}" != files ] || exit 0
fi

# the system
at "$P" https://github.com/ak-rex/ClockworkPi-pi-gen.git $RECIPE; rm -rf "${P:?}/stage-astrid"; touch "$P/stage2/SKIP_IMAGES" "$P/stage2/04-cloud-init/SKIP"; STAGES="stage0 stage1 stage2"
if [ "${1:-}" != base ]; then cp -R "$HERE/stage" "$P/stage-astrid"; cp -R "$W/files" "$P/stage-astrid/files"; STAGES="$STAGES stage-astrid"; fi
cat > "$P/config" <<C
IMG_NAME=astrid-uconsole
IMG_DATE=now
RELEASE=trixie
STAGE_LIST="$STAGES"
DEPLOY_COMPRESSION=none
TARGET_HOSTNAME=astrid-uconsole
TIMEZONE_DEFAULT=Etc/UTC
WPA_COUNTRY=${COUNTRY:-US}
KEYBOARD_KEYMAP=us
KEYBOARD_LAYOUT="English (US)"
ENABLE_SSH=1
ENABLE_CLOUD_INIT=0
FIRST_USER_NAME=pi
FIRST_USER_PASS=$(openssl rand -hex 24)
DISABLE_FIRST_BOOT_USER_RENAME=1
C
cd "$P"; export CONTAINER_NAME=$NAME PRESERVE_CONTAINER=1; rm -f stage[012]/SKIP
if [ -n "$(docker ps -aq --filter name="^$NAME\$")" ]; then export CONTINUE=1; docker run --rm --volumes-from $NAME debian:trixie sh -c 'rm -f /pi-gen/deploy/*; test -e /pi-gen/work/*/stage2/rootfs/etc/rpi-issue' && touch stage0/SKIP stage1/SKIP stage2/SKIP; fi
rm -rf "${P:?}/deploy"; ./build-docker.sh; [ "${1:-}" != base ] || exit 0
I=$(ls deploy/*.img); mv "$I" "$W/astrid-uconsole.img"; echo "Done: build/uconsole/astrid-uconsole.img"
