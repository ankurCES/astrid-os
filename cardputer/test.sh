#!/bin/sh
# Checks everything in src/core.h on this computer; no Cardputer needed.
t=$(mktemp -d) && trap 'rm -rf "$t"' EXIT && c++ -std=c++17 -Wall -Wextra -fsanitize=address,undefined -I "$(dirname "$0")/src" "$(dirname "$0")/test.cpp" -o "$t/test" && "$t/test"
