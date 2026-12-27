#!/bin/sh
# Builds "Astrid Deck.app" into build/deck-app: Python, Qt, ffmpeg and adb are inside, so it runs without this folder, Homebrew or Xcode.
# Building needs what README.md names for the desktop app, and fetches the Python packages from PyPI into build/deck-app/venv the first time.
# Only the files named below go in; what you collected and your keys stay in ~/Library/Application Support/Astrid Deck.
# ponytail: signed for this Mac only and not notarised; set SIGN to a signing identity to change that.
set -e; cd "$(dirname "$0")"; O=$(cd .. && pwd)/build/deck-app; N="Astrid Deck"; A="$O/dist/$N.app"; V="$O/venv/bin"; R="$A/Contents/Resources"; mkdir -p "$O"
need() { [ -e "$1" ] || { echo "Missing: $2" >&2; exit 1; }; }
real() { python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$1"; }

# --- what goes in
FF=$(command -v ffmpeg) || FF=; ADB=$(command -v adb) || ADB="$HOME/Library/Android/sdk/platform-tools/adb"
need "$FF" "ffmpeg (brew install ffmpeg)"; need "$ADB" "adb (brew install android-platform-tools)"; need screen/astrid-screen.apk "deck/screen/astrid-screen.apk (deck/screen/build.sh)"; FF=$(real "$FF"); ADB=$(real "$ADB")
if [ ! -e hands ] || [ hands.swift -nt hands ]; then xcrun swiftc -O hands.swift -o hands; fi
if [ ! -d "band/Astrid Band.app" ] || [ band/main.swift -nt "band/Astrid Band.app" ]; then band/build.sh; fi
if [ ! -x "$V/pyinstaller" ]; then
    for p in ${PYTHON:-python3.12 /usr/local/bin/python3.12 /opt/homebrew/bin/python3.12}; do "$p" -m venv --clear "$O/venv" >/dev/null 2>&1 && break; done  # some installs of Python cannot make one
    "$V/python" -m pip install -q --disable-pip-version-check PyQt6 numpy scikit-learn blinkpy pyinstaller
fi

# --- the icon, from icon.svg
I="$O/icon.iconset"; mkdir -p "$I"
for s in 16 32 128 256 512; do for x in 1 2; do sips -s format png -z $((s * x)) $((s * x)) icon.svg --out "$I/icon_${s}x$s$([ $x = 1 ] || echo @2x).png" >/dev/null; done; done
iconutil -c icns "$I" -o "$O/icon.icns"

# --- the app
"$V/pyinstaller" app.py --noconfirm --clean --windowed --log-level WARN --name "$N" --icon "$O/icon.icns" --osx-bundle-identifier astrid.deck --distpath "$O/dist" --workpath "$O/work" --specpath "$O" \
    --add-data "$PWD/qml:qml" --add-data "$PWD/fonts:fonts" --add-data "$PWD/screen/astrid-screen.apk:screen" --add-binary "$PWD/hands:." --add-binary "$ADB:bin" \
    --collect-submodules blinkpy --copy-metadata blinkpy
rm -rf "${O:?}/dist/$N"  # the same once more as a loose folder
# ffmpeg with its libraries beside it. Not through PyInstaller: Qt brings smaller ones of the same names, and ffmpeg would get those
B="$A/Contents/Frameworks/bin"; brew=$(brew --prefix); install -m 755 "$FF" "$B/ffmpeg"; had=0
while now=$(ls "$B" | wc -l); [ "$now" != "$had" ]; do had=$now; for f in "$B"/ffmpeg "$B"/*.dylib; do [ -e "$f" ] || continue
    for l in $(otool -L "$f" | awk 'NR > 1 && $1 !~ "^(/usr/lib|/System)/" {print $1}'); do n=${l##*/}
        if [ ! -e "$B/$n" ]; then from=$l; [ -e "$from" ] || from="$brew/lib/$n"; need "$from" "$n, which ffmpeg uses"; install -m 755 "$from" "$B/$n"; fi
        install_name_tool -change "$l" "@loader_path/$n" "$f" 2>/dev/null
    done; done; done
for f in "$B"/*.dylib; do install_name_tool -id "@loader_path/${f##*/}" "$f" 2>/dev/null; done; for f in "$B"/ffmpeg "$B"/*.dylib; do codesign --force --sign "${SIGN:--}" "$f" 2>/dev/null; done
if otool -L "$B"/ffmpeg "$B"/*.dylib | grep "$brew"; then echo "ffmpeg still uses Homebrew" >&2; exit 1; fi
mkdir -p "$A/Contents/Helpers" "$R/licences"; cp -R "band/Astrid Band.app" "$A/Contents/Helpers/"; cp "$(dirname "$ADB")/NOTICE.txt" "$R/licences/adb.txt"; cp "$(dirname "$FF")/../"COPYING.GPLv* "$R/licences/"
set_() { plutil -replace "$1" -string "$2" "$A/Contents/Info.plist"; }
set_ CFBundleShortVersionString 1.0; set_ CFBundleVersion 1; set_ LSApplicationCategoryType public.app-category.utilities
set_ LSMinimumSystemVersion "$(sw_vers -productVersion | cut -d. -f1).0"  # Homebrew's ffmpeg is made for the macOS it was installed on
set_ NSCameraUsageDescription "To steer the deck with your hands in front of a camera. The picture stays on this Mac."
set_ NSLocalNetworkUsageDescription "To reach your phone on its cable, your projector and your cameras."
codesign --force --sign "${SIGN:--}" "$A"; codesign --verify --deep --strict "$A"

# --- it has to start on its own: no Homebrew, no environment, an empty home folder. Its window shows for some seconds
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; cd /
env -i HOME="$T" PATH=/usr/bin:/bin:/usr/sbin:/sbin DECK_NO_USB=1 "$A/Contents/MacOS/$N" --offline --after 8 --shot "$T/shot.png" --do 'import subprocess, nebula, band, link, blinkpy.auth, sklearn.manifold, sklearn.ensemble
assert link.PACKED and band.APP.exists() and nebula.hands_tool().exists()
for t, v in ((nebula.FFMPEG, "-version"), (nebula.ADB, "version")): assert "Astrid Deck.app" in t; subprocess.run([t, v], check=True, capture_output=True)' 2>"$T/log" || { cat "$T/log" >&2; exit 1; }
if [ ! -s "$T/shot.png" ] || grep -q "\.qml:" "$T/log"; then cat "$T/log" >&2; exit 1; fi
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"build","version":"1"}}}' '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' | env -i HOME="$T" PATH=/usr/bin:/bin "$A/Contents/MacOS/$N" --mcp 2>"$T/log" | grep -q '"overview"' || { echo "Agents get no answer (--mcp)" >&2; cat "$T/log" >&2; exit 1; }
cp "$T/shot.png" "$O/first-start.png"; grep -rlF "$HOME" "$A" | sed 's/^/Holds the path of your home folder: /' || true
echo "$A  $(du -sh "$A" | cut -f1)"
