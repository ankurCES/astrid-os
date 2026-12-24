#!/bin/sh
# Builds "Astrid Band.app". It is an app of its own so that macOS asks for Bluetooth in its name, whichever terminal the deck was started from.
# ponytail: signed for this Mac only, so macOS asks again after a rebuild; set SIGN to a signing identity to avoid that.
set -e; cd "$(dirname "$0")"; A="Astrid Band.app"; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/$A/Contents/MacOS" "$T/$A/Contents/Resources"
xcrun swiftc -swift-version 6 -O main.swift kinesis/*.swift -o "$T/$A/Contents/MacOS/Astrid Band"
"$T/$A/Contents/MacOS/Astrid Band" --check
cp kinesis/LICENSE "$T/$A/Contents/Resources/Kinesis-LICENSE"
cat > "$T/$A/Contents/Info.plist" <<'END'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>astrid.band</string><key>CFBundleName</key><string>Astrid Band</string><key>CFBundleExecutable</key><string>Astrid Band</string>
<key>CFBundlePackageType</key><string>APPL</string><key>CFBundleShortVersionString</key><string>1.0</string><key>CFBundleVersion</key><string>1</string>
<key>LSMinimumSystemVersion</key><string>14.0</string><key>LSUIElement</key><true/>
<key>NSBluetoothAlwaysUsageDescription</key><string>Astrid Deck reads your Neural Band, so that you can steer the deck and your projector with it.</string>
</dict></plist>
END
codesign --force --sign "${SIGN:--}" "$T/$A"
if [ -d "$A" ]; then rm -r "$A"; fi
mv "$T/$A" "$A"
