#!/bin/sh
# Starts Astrid Deck; with WiGLE files behind it, it shows those: deck/run.sh survey.csv. It needs PyQt6, numpy, scikit-learn and blinkpy in .venv (python3.12 -m venv .venv; .venv/bin/pip install PyQt6 numpy scikit-learn blinkpy), ffmpeg and adb on this Mac, and Xcode only to build the hand detector anew.
d="$(cd "$(dirname "$0")" && pwd)" && exec "$d/.venv/bin/python" "$d/app.py" "$@"
