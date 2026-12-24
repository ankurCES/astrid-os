#!/bin/sh
# The program that talks to a car's screen: Cisco's OpenH264 is built in, OpenSSL is the system's own. usage: build.sh <openh264 source> <work folder> <folder with libssl.so.3 and libcrypto.so.3> <out>
# The Pixel 3a has no dot products: asking for those stops the program at its first step. OpenH264 names a processor in a way zig does not know, so that is left out.
set -e; here="$(cd "$(dirname "$0")" && pwd)"; mkdir -p "$2"; w="$(cd "$2" && pwd)"; l="$(cd "$3" && pwd)"
for t in cc c++; do printf '#!/bin/sh\nfor a; do shift; case $a in -march=*) ;; *) set -- "$@" "$a" ;; esac; done\nexec zig %s -target aarch64-linux-musl -mcpu=cortex_a55-dotprod "$@"\n' $t > "$w/z$t"; done; printf '#!/bin/sh\nexec zig ar "$@"\n' > "$w/zar"; chmod +x "$w/zcc" "$w/zc++" "$w/zar"
[ -f "$w/libopenh264.a" ] || { rm -rf "$w/src"; cp -R "$1" "$w/src"; make -s -C "$w/src" -j8 OS=linux ARCH=arm64 CC="$w/zcc" CXX="$w/zc++" AR="$w/zar" CFLAGS_OPT=-O3 libopenh264.a > "$w/openh264.log" 2>&1 || { tail -20 "$w/openh264.log"; exit 1; }; cp "$w/src/libopenh264.a" "$w/"; }
[ "$4" ] || exit 0; "$w/zc++" -std=c++17 -O2 -s -Wall -Wno-misleading-indentation -I"$1/codec/api/wels" "$here/car.cpp" "$w/libopenh264.a" "$l/libssl.so.3" "$l/libcrypto.so.3" -lpthread -o "$4"
