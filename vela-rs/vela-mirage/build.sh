#!/bin/sh
# vela-mirage is outside the workspace: it is the one program linked dynamically, to libcactus.so in the rootfs. usage: build.sh <out> [folder with libcactus.so]
cd "$(dirname "$0")" && exec rustc --edition 2021 -O -C strip=symbols --target aarch64-unknown-linux-musl -C target-feature=-crt-static -C linker="$PWD/../zigcc.sh" -L "${2:-../../build/rootfs/usr/lib}" -l cactus src/main.rs -o "$1"
