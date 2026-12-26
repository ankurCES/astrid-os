#!/usr/bin/env bash
# Builds Astrid OS for a Google Pixel 3a and installs it with fastboot.
#
#   ./install.sh --check      what this computer still needs
#   ./install.sh --build      build the images, change no phone
#   ./install.sh --fresh      first installation. ERASES THE PHONE, Android included
#   ./install.sh              build, then update a phone that already runs Astrid OS. What it collected stays
#
#   --dry-run (with --fresh or alone): build, then only show what would be sent to the phone
#
# Settings come from .env (cp .env.example .env). Downloads and results go to build/, keys made here to secrets/.
# What is there already is not fetched or built again; to start over, delete build/out and build/work.
set -euo pipefail
cd "$(dirname "$0")"; HERE=$PWD
B=${ASTRID_BUILD:-$HERE/build}; CACHE=$B/cache WORK=$B/work OUT=$B/out KEYS=${ASTRID_SECRETS:-$HERE/secrets} ENV=${ASTRID_ENV:-$HERE/.env}
TOOLS=astrid-build:1 ALPINE=alpine:3.25 TARGET=aarch64-unknown-linux-musl

say() { printf '\033[1m%s\033[0m\n' "$*"; }
die() { TOLD=1; printf '\n%s\n' "$*" >&2; exit 1; }
trap '[ $? = 0 ] || [ -n "${TOLD:-}" ] || printf "\nStopped: the step above did not finish. Its last lines say why. Run the same command again to go on from there.\n" >&2' EXIT
sum() { if command -v sha256sum >/dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d' ' -f1; }
have() { command -v "$1" >/dev/null 2>&1; }

MODE=update DRY=
for a in "$@"; do case $a in
  --check) MODE=check ;; --build) MODE=build ;; --fresh) MODE=fresh ;; --dry-run) DRY=1 ;;
  *) TOLD=1; sed -n '2,/^set /s/^# \{0,1\}//p' "$0"; [ "$a" = --help ] || [ "$a" = -h ]; exit ;;
esac; done

# --- this computer -----------------------------------------------------------
missing() {
  have docker && docker info >/dev/null 2>&1 || echo "Docker, running            https://docs.docker.com/get-docker/"
  have cargo || echo "Rust                       https://rustup.rs"
  ! have rustup || rustup target list --installed | grep -qx $TARGET || echo "Rust for the phone         rustup target add $TARGET"
  have zig || echo "Zig                        https://ziglang.org/download/ (brew install zig)"
  have cmake || echo "CMake                      https://cmake.org/download/ (brew install cmake)"
  have fastboot || echo "fastboot                   https://developer.android.com/tools/releases/platform-tools"
  for t in git curl python3; do have $t || echo "$t"; done
}
m=$(missing); [ -z "$m" ] || die "This computer still needs:
$m"
if [ $MODE = check ]; then say "Everything needed is here."; exit; fi

# --- settings: taken as they stand, never run as commands ----------------------
[ -f "$ENV" ] || die "There is no .env yet. Make one:  cp .env.example .env && chmod 600 .env  and fill it in."
conf() { sed -n "s/^$1=//p" "$ENV" | tail -1 | tr -d '\r'; }
SSID=$(conf WIFI_SSID) PSK=$(conf WIFI_PASSWORD) PUB=$(conf SSH_PUBLIC_KEY); PUB=${PUB/#\~/$HOME}
[ -n "$SSID" ] && [ "$SSID" != "Your network" ] || die "WIFI_SSID in .env is not filled in."
[ -z "$PSK" ] || { [ ${#PSK} -ge 8 ] && [ ${#PSK} -le 63 ]; } || die "WIFI_PASSWORD in .env must have 8 to 63 characters, or be empty for an open network."
[ -f "$PUB" ] && grep -qE '^(ssh|ecdsa|sk)-' "$PUB" || die "SSH_PUBLIC_KEY in .env must name a public key file. Make one with:  ssh-keygen -t ed25519"
[ "$(conf LLM_API_KEY)" != your-llm-api-key ] || die "LLM_API_KEY in .env still has the example text. Fill it in, or leave it empty to go without."

umask 077; mkdir -p "$CACHE" "$WORK" "$OUT" "$KEYS"

# --- fetching: every file is checked against the one this was written with -------
get() { # address, name, sha256
  local f=$CACHE/$2; [ -f "$f" ] || { say "Fetching $2"; curl -fL --retry 3 -# -o "$f.part" "$1"; mv "$f.part" "$f"; }
  [ "$(sum "$f")" = "$3" ] || die "$f is not the file this script expects. Delete it and try again; if it stays so, the source has changed."
}
repo() { # address, name, commit
  local d=$WORK/$2; [ "$(git -C "$d" rev-parse HEAD 2>/dev/null)" != "$3" ] || return 0
  say "Fetching $2"; rm -rf "$d"; git init -q "$d"; git -C "$d" fetch -q --depth 1 "$1" "$3"; git -C "$d" checkout -q FETCH_HEAD
}
box() { docker run --rm --platform linux/arm64 -v "$WORK:/w" -v "$CACHE:/cache:ro" -v "$OUT:/out" -v "$HERE/os:/os:ro" "$@"; }

tools() {
  docker image inspect $TOOLS >/dev/null 2>&1 && return
  say "Making the build container"; docker build -q --platform linux/arm64 -t $TOOLS - <<'END'
FROM debian:bookworm
RUN apt-get update && apt-get install -y --no-install-recommends build-essential bison flex bc libssl-dev libelf-dev \
  python3 perl cpio kmod xz-utils zstd ca-certificates patch squashfs-tools e2fsprogs android-sdk-libsparse-utils libgmp10 zlib1g openssl
END
}

# --- the parts ---------------------------------------------------------------
kernel() {
  [ -f "$OUT/Image.gz" ] && [ -f "$OUT/sargo.dtb" ] && return
  get https://gitlab.com/sdm670-mainline/linux/-/archive/sdm670-v6.11.3/linux-sdm670-v6.11.3.tar.gz linux-6.11.3.tar.gz fa15a9108f0c095d8b2d91997aed6cca8c26415a55a861cd2135ea77318dbebb
  say "Building the kernel (10 to 40 minutes)"
  box $TOOLS sh -ec 'mkdir /src; cd /src; tar xzf /cache/linux-6.11.3.tar.gz --strip-components=1
    for p in /os/kernel/*.patch; do patch -sp1 < $p; done; cp /os/kernel/config-6.11.3-sargo .config; export KBUILD_BUILD_USER=astrid KBUILD_BUILD_HOST=build
    make -s ARCH=arm64 olddefconfig; make -s ARCH=arm64 -j$(nproc) Image.gz qcom/sdm670-google-sargo.dtb
    cp arch/arm64/boot/Image.gz /out/Image.gz; cp arch/arm64/boot/dts/qcom/sdm670-google-sargo.dtb /out/sargo.dtb'
}

firmware() { # made by Google and Qualcomm: fetched for your own phone, never passed on
  [ -f "$WORK/firmware/done" ] && return
  get https://codeload.github.com/TheMuppets/proprietary_vendor_google_sargo/tar.gz/c631f0f2aa24ea60cfb505d327cd4ae56ca27f16 firmware-vendor.tar.gz 8edfb6930283743f58a30ca69fd2359e373ae9baae316f91c72e4f63a2f168dd
  get https://gitlab.com/flamingradian/firmware-google-sargo-modem/-/archive/34bbe2c27f35537f13747c9eba67ece6ae141806/a.tar.gz firmware-modem.tar.gz e75caad841cecfac3001b9ca1ec8fa919f4883ceb5e2d187b8e4fd7da0eb4c39
  say "Unpacking the firmware"
  box $TOOLS sh -ec 'mkdir /v /m; tar xzf /cache/firmware-vendor.tar.gz -C /v --strip-components=1 --wildcards "*/proprietary/vendor/firmware/*"; tar xzf /cache/firmware-modem.tar.gz -C /m --strip-components=1
    v=/v/proprietary/vendor/firmware; s=/w/firmware/qcom/sdm670/sargo; rm -rf /w/firmware; mkdir -p $s /w/firmware/qca; cc -O2 -o /ps /os/src/pil-squasher.c
    for f in a615_zap ipa_fws; do /ps $s/$f.mbn $v/$f.mdt; done
    cd $v; cp adsp.mbn cdsp.mbn venus.mbn wlanmdsp.mbn adspr.jsn adspua.jsn cdspr.jsn modemuw.jsn $s/; cp crbtfw21.tlv crnv21.bin /w/firmware/qca/; cp /m/modemfw/* $s/; touch /w/firmware/done'
}

models() {
  local hf=https://huggingface.co
  get $hf/ggerganov/whisper.cpp/resolve/main/ggml-tiny.en-q5_1.bin ggml-tiny.en-q5_1.bin c77c5766f1cef09b6b7d47f21b546cbddd4157886b3b5d6d4f709e91e66c7c2b
  get $hf/ggerganov/whisper.cpp/resolve/main/ggml-tiny-q5_1.bin ggml-tiny-q5_1.bin 818710568da3ca15689e31a743197b520007872ff9576237bda97bd1b469c3d7
  get $hf/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf qwen0.5b-q4km.gguf 74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db
  get $hf/Cactus-Compute/mirage/resolve/main/mirage.cact mirage.cact 4249a0f7515272ff76b9414bec17d7e7daf84b15b66c7fb4f17fce1e66f9f237
  get $hf/Cactus-Compute/cactus/resolve/main/releases/4.2.2/python/cactus_runtime-4.2.2-py3-none-musllinux_1_2_aarch64.whl cactus.whl f36703126b7220f546512294cc70b0ca54957570fb0a75cc3a7eec93f3cc8187
  get $hf/ggml-org/SmolVLM-256M-Instruct-GGUF/resolve/main/SmolVLM-256M-Instruct-Q8_0.gguf smolvlm.gguf 2a31195d3769c0b0fd0a4906201666108834848db768af11de1d2cef7cd35e65
  get $hf/ggml-org/SmolVLM-256M-Instruct-GGUF/resolve/main/mmproj-SmolVLM-256M-Instruct-Q8_0.gguf smolvlm-mmproj.gguf 7e943f7c53f0382a6fc41b6ee0c2def63ba4fded9ab8ed039cc9e2ab905e0edd
  get https://github.com/simplex-chat/simplex-chat/releases/download/v7.1.10/simplex-chat-ubuntu-22_04-aarch64.deb simplex-chat.deb ccbc2990caa82a3a41188576edd4538a056859b8504e7a21dd269dabd4cfb2ec
}

programs() {
  local bin=$WORK/bin z=$WORK/words r="ai-runtimed vela-voice vela-ptt vela-gfx boot-splash vela-agent vela-loc vela-play vela-cam vela-camview vela-cell vela-web" p; mkdir -p "$bin" "$WORK/lib"
  python3 -c 'import sys, zipfile; open(sys.argv[2], "wb").write(zipfile.ZipFile(sys.argv[1]).read("cactus/libcactus.so"))' "$CACHE/cactus.whl" "$WORK/lib/libcactus.so"
  say "Building the phone's programs"
  (cd vela-rs; RUSTFLAGS=-Awarnings cargo build -q --release --locked --target $TARGET --target-dir "$WORK/rust" $(printf -- '-p %s ' $r); vela-mirage/build.sh "$bin/vela-mirage" "$WORK/lib")
  for p in $r; do cp "$WORK/rust/$TARGET/release/$p" "$bin/"; done
  repo https://github.com/ggml-org/whisper.cpp whisper.cpp c331e9ca30b539cb5104150cabd654b6d6cd011c
  [ -f "$bin/whisper-mini" ] || {
    say "Building speech recognition"; vela-rs/vela-words/build.sh "$WORK/whisper.cpp" "$z" >/dev/null; cp "$z/vela-words" "$bin/"
    (cd "$z"; ./zc++ -O3 -std=c++17 -static -s -I"$WORK/whisper.cpp/include" -I"$WORK/whisper.cpp/ggml/include" "$HERE/os/src/whisper_mini.cpp" -o "$bin/whisper-mini" $(archives b whisper))
  }
  repo https://github.com/ggml-org/llama.cpp llama.cpp a5377922fc65d365f423e58a6999dbbfddbda2bd
  [ -f "$bin/llama-served" ] || {
    say "Building the language model's program"
    (cd "$z"; cmake -S "$WORK/llama.cpp" -B l -DCMAKE_SYSTEM_NAME=Linux -DCMAKE_SYSTEM_PROCESSOR=aarch64 -DCMAKE_C_COMPILER="$z/zcc" -DCMAKE_CXX_COMPILER="$z/zc++" -DCMAKE_AR="$z/zar" -DCMAKE_RANLIB="$z/zranlib" -DCMAKE_BUILD_TYPE=Release -DCMAKE_EXE_LINKER_FLAGS="-static -s" \
      -DBUILD_SHARED_LIBS=OFF -DGGML_NATIVE=OFF -DGGML_OPENMP=OFF -DLLAMA_OPENSSL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=OFF -DLLAMA_BUILD_APP=OFF -DLLAMA_BUILD_TOOLS=ON > llama.log 2>&1
     cmake --build l -j 8 --target llama-mtmd-cli >> llama.log 2>&1 || { tail -20 llama.log; exit 1; }
     cp l/bin/llama-mtmd-cli "$bin/"; ./zc++ -O3 -std=c++17 -static -s -I"$WORK/llama.cpp/include" -I"$WORK/llama.cpp/ggml/include" "$HERE/os/src/llama_served.cpp" -o "$bin/llama-served" $(archives l libllama.a))
  }
  [ -f "$bin/lpac" ] || { # loads eSIMs. Only its text interface is built in: the modem and the web are reached through vela-cell
    get https://codeload.github.com/estkme-group/lpac/tar.gz/c2fcf5e4b21c712d54e35a11da2ad9ad134fb821 lpac-2.3.0.tar.gz f3e92f08d10121cf3633cce66853ba1260eb5daa35c594f903cc2720fc11f9ee
    rm -rf "$WORK/lpac"; mkdir -p "$WORK/lpac"; tar xzf "$CACHE/lpac-2.3.0.tar.gz" -C "$WORK/lpac" --strip-components=1; patch -s -d "$WORK/lpac" -p1 < os/src/lpac.patch
    (cd "$WORK/lpac"; sed 's/@LPAC_VERSION@/v2.3.0/' src/version.h.in > src/version.h; zig cc -target aarch64-linux-musl -D_GNU_SOURCE -std=gnu99 -Os -static -s -Icjson -Ieuicc -Iutils -Idriver -Isrc -I. $(find cjson euicc utils src -name '*.c') driver/driver.c driver/apdu/stdio.c driver/http/stdio.c -o "$bin/lpac")
  }
  zig cc -target aarch64-linux-musl -O2 -static -s os/src/img2ascii.c -o "$bin/img2ascii" -lm
  zig cc -target aarch64-linux-musl -O2 -static -s os/src/tilemap.c -o "$bin/vela-tilemap" -lm
  [ -f "$bin/ffmpeg" ] || {
    get https://ffmpeg.org/releases/ffmpeg-6.1.2.tar.xz ffmpeg-6.1.2.tar.xz 3b624649725ecdc565c903ca6643d41f33bd49239922e45c9b1442c63dca4e38
    say "Building the video player's decoder"
    box $TOOLS sh -ec 'mkdir /f; cd /f; tar xJf /cache/ffmpeg-6.1.2.tar.xz --strip-components=1
      ./configure --disable-everything --disable-doc --disable-ffprobe --disable-ffplay --disable-network --disable-debug --enable-small --enable-static --disable-shared --extra-ldflags=-static --enable-protocol=file,pipe --enable-demuxer=mov,matroska --enable-decoder=h264,aac,vp9,vp8,opus,vorbis --enable-parser=h264,aac,vp9,vp8,opus,vorbis --enable-filter=scale,fps,format --enable-swscale --enable-avfilter --enable-muxer=rawvideo,s16le --enable-encoder=rawvideo,pcm_s16le --enable-bsf=aac_adtstoasc >/dev/null
      make -s -j$(nproc) ffmpeg >/dev/null 2>&1; cp ffmpeg /w/bin/'
  }
}
archives() { find "$1" -name '*.a' | grep "$2"; find "$1" -name '*.a' | grep -v "$2" | grep -E 'ggml(-cpu)?\.a$'; find "$1" -name '*.a' | grep ggml-base; echo -lpthread; } # in the order the linker wants them

base() { # Alpine Linux with what the programs call; and a small one with cryptsetup for the data partition; and the smallest for starting up
  [ -f "$WORK/base.tar" ] && [ -f "$WORK/sysroot.tar" ] && [ -f "$WORK/ram.tar" ] && return
  say "Fetching the base system"
  box $ALPINE sh -ec 'root() { d=$1; shift; mkdir -p $d/etc/apk; cp /etc/apk/repositories $d/etc/apk/; apk add -q --root $d --initdb --no-cache --keys-dir /etc/apk/keys "$@"; }; apk add -q --no-cache tar zstd
    root /b alpine-baselayout alpine-keys alpine-release apk-tools busybox busybox-binsh musl-utils ca-certificates-bundle ssl_client alsa-utils alsa-lib v4l-utils dropbear dropbear-dbclient wpa_supplicant iw tailscale git rmtfs tqftpserv libstdc++ libgcc
    root /s cryptsetup e2fsprogs; root /r alpine-baselayout busybox busybox-binsh; root /f linux-firmware-ath10k
    d=$(dirname "$(find /f -path "*WCN3990/hw1.0/board-2.bin*")"); mkdir -p /b/lib/firmware/ath10k/WCN3990/hw1.0; for f in board-2.bin firmware-5.bin; do if [ -f $d/$f.zst ]; then zstd -qdc $d/$f.zst; else cat $d/$f; fi > /b/lib/firmware/ath10k/WCN3990/hw1.0/$f; done
    ln -sf /run/resolv.conf /b/etc/resolv.conf; mkdir -p /b/models /b/var/vela /b/var/vault /b/var/lib/tqftpserv /b/usr/share/vela /b/etc/dropbear
    for i in "b base" "s sysroot" "r ram"; do set -- $i; tar -C /$1 -cf /w/$2.tar.new .; mv /w/$2.tar.new /w/$2.tar; done'
}

web() { # the browser's engine: Chromium without a window, one file on the data partition. vela-web locks it in when it starts it
  [ -f "$OUT/web.sqsh" ] && return
  say "Fetching the browser's engine"
  box $ALPINE sh -ec 'mkdir -p /r/etc/apk; cp /etc/apk/repositories /r/etc/apk/; apk add -q --root /r --initdb --no-cache --no-scripts --keys-dir /etc/apk/keys chromium-headless-shell font-opensans icu-data-full ca-certificates-bundle
    cd /r; rm -rf bin sbin usr/bin usr/sbin data dev etc/apk etc/pulse lib/apk proc run tmp usr/libexec var usr/lib/apk usr/lib/pipewire-0.3 usr/lib/spa-0.2 usr/lib/pkgconfig usr/lib/systemd usr/share/X11/locale usr/share/bash-completion usr/share/doc usr/share/gettext usr/share/glib-2.0 usr/share/locale usr/share/man usr/share/pipewire
    find usr/lib/chromium/locales -type f ! -name "en-US*" -delete; mkdir -p data dev etc proc run tmp var/cache/fontconfig; rm -f etc/resolv.conf; ln -s /run/net/resolv.conf etc/resolv.conf; printf "127.0.0.1 localhost\n::1 localhost\n" > etc/hosts
    printf "root:x:0:0::/:/bin/false\nweb:x:1500:1500::/data:/bin/false\n" > etc/passwd; printf "root:x:0:\nweb:x:1500:\n" > etc/group; chown -R 0:0 .; chmod 755 .; [ -x usr/lib/chromium/chromium-headless-shell ]; tar -cf /w/web.tar .'
  box $TOOLS sh -ec 'mkdir /r; tar xf /w/web.tar -C /r; rm -f /out/web.new; mksquashfs /r /out/web.new -comp lz4 -Xhc -b 131072 -noappend -quiet -no-progress; mv /out/web.new /out/web.sqsh; rm /w/web.tar'
}

car() { # the link to a car's screen. It uses the base system's own OpenSSL, so it comes after that
  [ -f "$WORK/bin/vela-car" ] && [ "$WORK/bin/vela-car" -nt vela-rs/vela-car/car.cpp ] && return
  get https://codeload.github.com/cisco/openh264/tar.gz/refs/tags/v2.6.0 openh264-2.6.0.tar.gz 558544ad358283a7ab2930d69a9ceddf913f4a51ee9bf1bfb9e377322af81a69
  say "Building the link to the car"; rm -rf "$WORK/openh264"; mkdir -p "$WORK/openh264" "$WORK/lib"; tar xzf "$CACHE/openh264-2.6.0.tar.gz" -C "$WORK/openh264" --strip-components=1
  local l; for l in $(tar tf "$WORK/base.tar" | grep -E '/lib(ssl|crypto)\.so\.3$'); do tar xOf "$WORK/base.tar" "$l" > "$WORK/lib/${l##*/}"; done
  vela-rs/vela-car/build.sh "$WORK/openh264" "$WORK/car" "$WORK/lib" "$WORK/bin/vela-car"
}

boot() {
  say "Packing the boot image"
  box $TOOLS sh -ec 'mkdir /r; tar xf /w/ram.tar -C /r; cp /os/initramfs/init /w/bin/boot-splash /r/; chmod 755 /r/init /r/boot-splash; mkdir -p /r/lib/firmware/qcom/sdm670/sargo /r/lib/firmware/qca
    cp /w/firmware/qca/* /r/lib/firmware/qca/; cd /w/firmware/qcom/sdm670/sargo; cp adsp.mbn cdsp.mbn adspr.jsn adspua.jsn cdspr.jsn /r/lib/firmware/qcom/sdm670/sargo/
    chown -R 0:0 /r; cd /r; find . | cpio -o -H newc --quiet | gzip -9n > /w/ramdisk.gz
    python3 /os/pack_bootimg.py /out/Image.gz /w/ramdisk.gz /out/sargo.dtb /out/boot.img "console=tty0 loglevel=4 firmware_class.path=/newroot/lib/firmware qcom_q6v5_pas.no_auto_boot=1"'
  [ $(($(wc -c < "$OUT/boot.img"))) -lt 33554432 ] || die "The boot image is over 32 MB. The Pixel 3a takes such an image but does not start from it."
}

serial() { [ -n "${SERIAL:-}" ] || SERIAL=$(conf DEVICE_SERIAL); [ -n "$SERIAL" ] || SERIAL=$(phonevar serialno); }

private() { # what is yours: Wi-Fi, keys, addresses. Sealed for this one phone where the programs can read it sealed
  local e=$WORK/private/etc v=$WORK/private/etc/vela k=$KEYS/luks-$SERIAL t; rm -rf "$WORK/private"; mkdir -p "$v" "$e/dropbear"
  { echo "ctrl_interface=/run/wpa"; [ -z "$(conf WIFI_COUNTRY)" ] || echo "country=$(conf WIFI_COUNTRY)"; echo "network={"; printf '\tssid="%s"\n' "$SSID"; if [ -n "$PSK" ]; then printf '\tpsk="%s"\n' "$PSK"; else printf '\tkey_mgmt=NONE\n'; fi; echo "}"; } > "$e/wpa_supplicant.conf"
  cp "$PUB" "$e/dropbear/authorized_keys"
  [ -z "$(conf LLM_API_KEY)" ] || printf 'endpoint=%s\nmodel=%s\nmodels=%s\napi_key=%s\ntts_provider=%s\neleven_key=%s\n' "$(conf LLM_URL)" "$(conf LLM_MODEL)" "$(conf LLM_MODELS)" "$(conf LLM_API_KEY)" "$(conf TTS_PROVIDER)" "$(conf ELEVENLABS_KEY)" | python3 os/seal.py "$SERIAL" > "$v/vault.bin"
  # The key of the encrypted data. Lose it and the data is gone, so it is made once for each phone and kept.
  if [ -f "$k.sealed" ]; then cp "$k.sealed" "$v/luks.key"; else [ -s "$k" ] || python3 -c 'import secrets; print(secrets.token_hex(32), end="")' > "$k"; python3 os/seal.py "$SERIAL" < "$k" > "$v/luks.key"; fi
  t=$(conf ARM_TOKEN); [ -n "$t" ] || { [ -s "$KEYS/arm-token" ] || python3 -c 'import secrets; print(secrets.token_urlsafe(24))' > "$KEYS/arm-token"; t=$(cat "$KEYS/arm-token"); }
  printf 'token=%s\nupstream=\nastrid_bridge=%s\nastrid_token=%s\n' "$t" "$(conf ASTRID_BRIDGE)" "$(conf ASTRID_BRIDGE_TOKEN)" > "$v/arm.conf"; cp "$v/arm.conf" "$KEYS/arm.conf"
  [ -z "$(conf TAILSCALE_AUTHKEY)" ] && [ -z "$(conf TAILSCALE_HOSTNAME)" ] || printf "TAILSCALE_AUTHKEY='%s'\nTAILSCALE_HOSTNAME='%s'\n" "$(conf TAILSCALE_AUTHKEY | tr -cd 'A-Za-z0-9_-')" "$(conf TAILSCALE_HOSTNAME | tr -cd 'A-Za-z0-9-')" > "$v/tailscale.conf"
  [ -z "$(conf BACKUP_REPO)" ] || conf BACKUP_REPO > "$v/backup-repo"
}

engine() { # an update leaves the data partition alone, so the browser's engine is copied to the running phone
  echo "For the browser, copy its engine once the phone is up (and again after a newer Chromium):"
  echo "  ssh root@PHONE 'cat > /var/vela/web.new && mv /var/vela/web.new /var/vela/web.sqsh' < $OUT/web.sqsh"
}

system() {
  say "Packing the system"
  box $TOOLS sh -ec 'mkdir /r /o /x; tar xf /w/base.tar -C /r; dpkg-deb -x /cache/simplex-chat.deb /x; L=/usr/lib/aarch64-linux-gnu
    mkdir -p /o/usr/bin /o/usr/lib/simplex /o/usr/lib/glibc /o/usr/share/vela /o/models /o/lib/firmware; cp -r /os/rootfs/. /o/
    cd /w/bin; cp ai-runtimed vela-* lpac img2ascii whisper-mini llama-served llama-mtmd-cli ffmpeg /o/usr/bin/; cp /w/lib/libcactus.so /o/usr/lib/; cp -r /w/firmware/qcom /w/firmware/qca /o/lib/firmware/
    cp /x/usr/bin/simplex-chat $L/libcrypto.so.3 $L/libz.so.1 $L/libgmp.so.10 $L/libm.so.6 /o/usr/lib/simplex/; cp $L/libc.so.6 $L/ld-linux-aarch64.so.1 /o/usr/lib/glibc/
    cp /cache/ggml-tiny.en-q5_1.bin /cache/qwen0.5b-q4km.gguf /o/models/; cp /cache/ggml-tiny-q5_1.bin /o/usr/share/vela/words.bin
    chmod -R u=rwX,go=rX /o; chmod 755 /o/init /o/usr/bin/* /o/usr/lib/simplex/simplex-chat /o/usr/lib/glibc/ld-linux-aarch64.so.1; cp -r /w/private/. /o/
    chown -R 0:0 /o; tar -C /o -cf - . | tar -C /r --keep-directory-symlink --no-overwrite-dir -xpf -; [ -x /r/init ] && [ -x /r/bin/busybox ] || { echo "The system is not complete." >&2; exit 1; }
    rm -f /out/rootfs.sqsh; mksquashfs /r /out/rootfs.sqsh -comp xz -b 131072 -noappend -quiet -no-progress'
}

data() { # only for a first installation: the partition for settings and models, and the mark that asks the phone to make its encrypted vault
  say "Making the data partition"
  box $TOOLS sh -ec 'mkdir -p /v/sysroot /v/models; tar xf /w/sysroot.tar -C /v/sysroot; cp /cache/mirage.cact /cache/smolvlm.gguf /cache/smolvlm-mmproj.gguf /v/models/; cp /out/web.sqsh /v/; chown -R 0:0 /v; chmod -R go=rX /v/models
    mke2fs -q -t ext4 -L vela -d /v /var.img 3000M; img2simg /var.img /out/var.simg'
  python3 - "$OUT" <<'END'
import struct, sys
open(sys.argv[1] + '/new-vault.img', 'wb').write(b'ASTRID-NEW-VAULT'.ljust(4096, b'\0'))
# "do not verify", in the bootloader's own format (AVB 1.0, no signature, flags 3). It is accepted because the bootloader is unlocked
open(sys.argv[1] + '/vbmeta.img', 'wb').write((struct.pack('>4s2L2QL11QLL', b'AVB0', 1, 0, 0, 0, 0, *[0] * 11, 3, 0) + b'astrid').ljust(4096, b'\0'))
END
}

# --- the phone -----------------------------------------------------------------
phonevar() { fastboot getvar "$1" 2>&1 | sed -n "s/^$1: *//p" | tr -d '\r' | head -1; }
fb() { if [ -n "$DRY" ]; then echo "  fastboot $*"; else fastboot "$@"; fi; }
attached() { [ "$(fastboot devices | grep -c .)" = 1 ]; }
phone() {
  attached || die "Connect one phone in its bootloader: switch it off, then hold power and volume down. (Seen now: $(fastboot devices | grep -c . || true))"
  [ "$(phonevar product)" = sargo ] || die "This is a \"$(phonevar product)\". The images are for the Pixel 3a (sargo) only and would not start on it."
  [ "$(phonevar unlocked)" = yes ] || die "The bootloader is locked. Unlock it first (README, \"Unlock the bootloader\"); that erases the phone."
  SERIAL=$(phonevar serialno)
  if [ $MODE = update ]; then
    [ -f "$KEYS/luks-$SERIAL" ] || [ -f "$KEYS/luks-$SERIAL.sealed" ] || die "secrets/ has no key for this phone's data, so an update would lock it out of what it collected.
First installation: ./install.sh --fresh   Installed from another computer: copy its secrets/ folder here."
    [ "$(phonevar current-slot)" = b ] || die "This phone does not start from slot b, so it does not run Astrid OS. For a first installation: ./install.sh --fresh"
  fi
}
agree() {
  [ -z "$DRY" ] || return 0
  if [ $MODE = fresh ]; then echo; say "This erases the phone: Android, apps, photos, everything. There is no undo."; read -r -p "Type  erase  to go on: " a; [ "$a" = erase ] || die "Nothing was changed."
  else read -r -p "Update this phone now? Its data stays. [y/N] " a; [ "$a" = y ] || die "Nothing was changed."; fi
}
flash() {
  agree
  fb flash boot_b "$OUT/boot.img"; fb flash system_b "$OUT/rootfs.sqsh"
  if [ $MODE = fresh ]; then
    fb flash vbmeta_b "$OUT/vbmeta.img"
    fb erase system_a; fb flash system_a "$OUT/var.simg"; fb erase userdata; fb flash userdata "$OUT/new-vault.img"
  fi
  fb set_active b; fb reboot
}

[ $MODE = build ] || [ -n "$DRY" ] || phone # first of all: no long build for a phone that cannot take it
[ -z "$DRY" ] || ! attached || phone
serial; [ -n "$SERIAL" ] || die "Which phone is this for? Connect it in its bootloader, or put its serial number in DEVICE_SERIAL in .env."
tools; kernel; firmware; models; programs; base; web; car; boot; private; system; [ $MODE = update ] || data
say "Built: $(cd "$OUT"; ls -1 boot.img rootfs.sqsh | tr '\n' ' ')in $OUT"
[ $MODE != build ] || { engine; exit 0; }
[ -z "$DRY" ] || say "Would now run:"
flash
[ -n "$DRY" ] || say "Done. The first start takes about a minute longer. Keep secrets/ safe: it holds the key to the phone's data."
[ $MODE != update ] || engine
