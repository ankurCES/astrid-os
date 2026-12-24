#!/bin/sh
# Starts Astrid Deck. It needs PyQt6, numpy, scikit-learn and blinkpy in .venv (python3.12 -m venv .venv; .venv/bin/pip install PyQt6 numpy scikit-learn blinkpy), ffmpeg and adb on this Mac, and Xcode only to build the hand detector anew.
cd "$(dirname "$0")" && exec .venv/bin/python app.py "$@"
