#!/bin/bash
# In a Debian 13 for arm64 (build.sh): Whisper for the uConsole's processor, a Cortex-A72, with its two English models, checked against their known sums. get.sh OUT
set -eu; O=$1; cd "$(mktemp -d)"
if [ ! -e "$O/mirage.cact" ]; then  # Cactus Mirage, which reads what is written under a click
  curl -sfL -o c.whl https://huggingface.co/Cactus-Compute/cactus/resolve/main/releases/4.2.2/python/cactus_runtime-4.2.2-py3-none-manylinux2014_aarch64.whl; curl -sfL -o m https://huggingface.co/Cactus-Compute/mirage/resolve/main/mirage.cact
  echo '835f97473f618e9c78d0453c71bada103aa67cdae5f7b12b425414cf8e8bed7d  c.whl
4249a0f7515272ff76b9414bec17d7e7daf84b15b66c7fb4f17fce1e66f9f237  m' | sha256sum -c --quiet
  unzip -p c.whl cactus/libcactus.so > "$O/libcactus.so"; mv m "$O/mirage.cact"; rm c.whl
fi
[ ! -e "$O/ok" ] || exit 0
git clone -q --depth 1 --branch v1.9.5 https://github.com/ggml-org/whisper.cpp .; [ "$(git rev-parse HEAD)" = d1be6fde11ac6e0407606b4e42fe72d34add8037 ]
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF -DGGML_NATIVE=OFF -DGGML_CPU_ARM_ARCH=armv8-a+crc -DGGML_OPENMP=OFF -DWHISPER_BUILD_SERVER=ON -DWHISPER_SDL2=OFF -DWHISPER_CURL=OFF -DWHISPER_BUILD_TESTS=OFF > /dev/null
cmake --build build -j "$(nproc)" --target whisper-server > /dev/null 2>&1; strip build/bin/whisper-server; cp build/bin/whisper-server "$O/"; cp LICENSE "$O/LICENSE.whisper"
R=5359861c739e955e79d9a303bcbc70fb988958b1; for m in tiny.en-q5_1 base.en-q5_1; do curl -sfL -o "$O/ggml-$m.bin" "https://huggingface.co/ggerganov/whisper.cpp/resolve/$R/ggml-$m.bin"; done
(cd "$O"; sha256sum -c --quiet) <<'C'
4baf70dd0d7c4247ba2b81fafd9c01005ac77c2f9ef064e00dcf195d0e2fdd2f  ggml-base.en-q5_1.bin
c77c5766f1cef09b6b7d47f21b546cbddd4157886b3b5d6d4f709e91e66c7c2b  ggml-tiny.en-q5_1.bin
C
touch "$O/ok"
