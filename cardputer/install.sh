#!/bin/sh
# Builds the Cardputer's program and installs it over USB. What it has collected stays. `install.sh --first` also writes what a new device needs (its old contents are lost: README, "Cardputer").
# If it does not start: switch off, hold G0, plug in, let go, run this again.
cd "$(dirname "$0")" || exit 1; P=${PLATFORMIO_CORE_DIR:-$HOME/.platformio}; E=${PIO_ENV:-cardputer}; B=.pio/build/$E; PY=$(head -1 "$(command -v pio)" | cut -c3-)
pio run -s -e "$E" || exit 1; T="$PY $P/packages/tool-esptoolpy/esptool.py --chip esp32s3"
# a running Astrid makes way when its port is opened at 1200; its other port then takes some seconds to appear
N=$("$PY" -c 'import serial, time
from serial.tools.list_ports import comports
for p in comports():
    if (p.serial_number or "").startswith("ASTRID"):
        try: serial.Serial(p.device, 1200).close()
        except Exception: pass  # it is often gone before the port is closed
for _ in range(24):
    n = [p.device for p in comports() if (p.vid, p.pid) == (0x303A, 0x1001) and (p.product or "").startswith("USB JTAG")]
    if n: print(n[0]); break
    time.sleep(0.5)' 2>/dev/null)
[ -n "$N" ] || { echo "No Cardputer in loading mode. Switch it off, hold G0, plug it in, let go." >&2; exit 1; }
set -- "$1" 0x10000 "$B/firmware.bin"; [ "$1" = --first ] && { $T --port "$N" --after no_reset erase_flash || exit 1; set -- "$1" 0x0 "$B/bootloader.bin" 0x8000 "$B/partitions.bin" 0xe000 "$P/packages/framework-arduinoespressif32/tools/partitions/boot_app0.bin" 0x10000 "$B/firmware.bin"; }; shift
$T --port "$N" --baud 921600 --after watchdog_reset write_flash --flash_size 8MB "$@" | grep -E "Wrote|verified|rror"
