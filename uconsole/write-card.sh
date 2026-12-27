#!/bin/bash
# Writes build/uconsole/astrid-uconsole.img to a memory card and puts your settings on it. Everything on that card is erased. The same as cardputer-zero/write-card.sh, which says what it takes from .env; the assistant's model comes from .envllm.
#   uconsole/write-card.sh          shows the cards that are plugged in
#   uconsole/write-card.sh disk4    writes to that one (macOS; on Linux: sdb or mmcblk0)
#   uconsole/write-card.sh disk4 settings    erases nothing: only puts your settings on a card that has Astrid already
IMAGE=build/uconsole/astrid-uconsole.img DEVICE=uConsole FOLDER=uconsole exec "$(dirname "$0")/../cardputer-zero/write-card.sh" "$@"
