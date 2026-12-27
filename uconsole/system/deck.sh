#!/bin/sh
# Astrid Deck as the uConsole's screen. Whatever happens to it, it comes back
export DECK_STATION=1 DECK_SMALL=1 DECK_HOME=/astrid/deck DECK_FROM=/astrid/own:/astrid/others DECK_ASK=/run/astrid-deck/ask DECK_NO_USB=1 PYTHONUNBUFFERED=1 QT_QPA_PLATFORM=wayland QT_WAYLAND_DISABLE_WINDOWDECORATION=1 QSG_RHI_BACKEND=opengl PATH="/opt/astrid/harness/bin:$PATH"
swaymsg -q workspace 1; while swaymsg -q -t get_version; do cd /opt/astrid/deck && python3 app.py; sleep 2; done
