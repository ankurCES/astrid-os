#!/bin/sh
# Builds vela-words for the phone from a copy of whisper.cpp (first argument), in a folder for the work (second argument).
# The Pixel 3a has half-precision numbers but no dot products: asking for those stops the program at its first step.
set -e; here=$(cd "$(dirname "$0")" && pwd); mkdir -p "$2"; cd "$2"; Z=$(command -v zig); T="-target aarch64-linux-musl -mcpu=cortex_a55-dotprod"
for t in cc c++; do printf '#!/bin/sh\nexec %s %s %s "$@"\n' $Z $t "$T" > z$t; done; for t in ar ranlib; do printf '#!/bin/sh\nexec %s %s "$@"\n' $Z $t > z$t; done; chmod +x zcc zc++ zar zranlib
cmake -S "$1" -B b -DCMAKE_SYSTEM_NAME=Linux -DCMAKE_SYSTEM_PROCESSOR=aarch64 -DCMAKE_C_COMPILER=$PWD/zcc -DCMAKE_CXX_COMPILER=$PWD/zc++ -DCMAKE_AR=$PWD/zar -DCMAKE_RANLIB=$PWD/zranlib -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF -DGGML_NATIVE=OFF -DGGML_OPENMP=OFF -DWHISPER_BUILD_EXAMPLES=OFF -DWHISPER_BUILD_TESTS=OFF -DWHISPER_BUILD_SERVER=OFF > cmake.log 2>&1 || { cat cmake.log; exit 1; }
cmake --build b -j 8 > build.log 2>&1 || { tail -20 build.log; exit 1; }
./zc++ -O3 -std=c++17 -static -s -I"$1/include" -I"$1/ggml/include" "$here/main.cpp" -o vela-words $(find b -name '*.a' | grep whisper) $(find b -name '*.a' | grep -v whisper) $(find b -name '*.a' | grep ggml-base) -lpthread
ls -la vela-words
