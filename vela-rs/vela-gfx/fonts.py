#!/usr/bin/env python3
"""Builds src/fonts/ui.bin (all UI fonts and icons, 4-bit alpha). Run: python3 fonts.py <canvas-fonts dir> <flutter dir>
Layout: u16 font count, then per font: u16 size, u16 glyph count, glyphs {u32 char, i16 adv, xoff, yoff, w, h, u32 data offset}; then data."""
import re, struct, sys, pathlib
from PIL import ImageFont
fonts, flutter = map(pathlib.Path, sys.argv[1:3])
TEXT = [chr(c) for c in range(32, 127)] + [chr(c) for c in range(161, 256)] + list("–—‘’“”…•→←↑↓€™−≈≤≥█▓▒░")
ICONS = """dns directions_boat waves water_drop usb blur_on auto_awesome bug_report gpp_maybe public radar bluetooth headphones tv speaker sell watch smartphone phone_iphone phone_android keyboard print router cell_tower nfc cast sensors vibration cyclone volcano local_fire_department flood warning cloud_off newspaper flight satellite_alt center_focus_strong invert_colors
photo_camera map forum dashboard photo_library folder wifi settings mic keyboard arrow_back home close chevron_right
power_settings_new lock lock_open brightness_6 volume_up volume_off bolt check delete refresh search timer wb_sunny place person
calendar_today article stop cameraswitch backspace keyboard_arrow_up send restart_alt bedtime screenshot public memory shield
schedule record_voice_over computer play_arrow info warning error star music_note cloud ac_unit umbrella shopping_cart link image
vpn_key battery_full thermostat air local_cafe restaurant local_pharmacy fitness_center park terminal circle tune smartphone hub
router visibility insert_drive_file add notifications trending_up
lightbulb videocam directions_car sports_esports power kitchen toys explore chat_bubble_outline qr_code_2 group person_add link construction groups forest train graphic_eq cloud""".split()
dart = (flutter / "packages/flutter/lib/src/material/icons.dart").read_text()
code = {n: int(h, 16) for n, h in re.findall(r"IconData (\w+)_outlined = IconData\(\s*0x([0-9a-f]+)", dart)}
code = {**{n: int(h, 16) for n, h in re.findall(r"IconData (\w+) = IconData\(\s*0x([0-9a-f]+)", dart)}, **code} # outlined where there is one
missing = [i for i in ICONS if i not in code]; assert not missing, missing
MONO = fonts / "JetBrainsMono-Regular.ttf"; SG = pathlib.Path(__file__).parent / "fontsrc/SchibstedGrotesk.ttf" # the typeface of Astrid Cloud (OFL), with its weight axis
ICO = flutter / "bin/cache/artifacts/material_fonts/MaterialIcons-Regular.otf"
ic = [chr(code[i]) for i in ICONS]
SET = [((SG, 400), 184, list("0123456789: ")), ((SG, 500), 62, TEXT), ((SG, 500), 44, TEXT), ((SG, 400), 38, TEXT), ((SG, 600), 38, TEXT), ((SG, 400), 29, TEXT), ((MONO, 0), 24, TEXT), ((ICO, 0), 58, ic), ((ICO, 0), 44, ic), ((ICO, 0), 27, ic)]
def load(p, size):
    f = ImageFont.truetype(str(p[0]), size)
    if p[1]: f.set_variation_by_axes([p[1]])
    return f
head, data = struct.pack("<H", len(SET)), bytearray()
for path, size, chars in SET:
    f = load(path, size); head += struct.pack("<HH", size, len(chars))
    spare = [load((MONO, 0), size)]
    blank = lambda f: bytes(f.getmask("\uffff", mode="L")) # what this font draws for a character it lacks
    for ch in sorted(chars):
        g = next((x for x in [f, *spare] if bytes(x.getmask(ch, mode="L")) != blank(x)), None)
        if g is None: print("no glyph for", ch); g = f
        mask, (ox, oy) = g.getmask2(ch, mode="L", anchor="ls"); w, h = mask.size
        head += struct.pack("<IhhhhhI", ord(ch), round(g.getlength(ch)), ox, oy, w, h, len(data))
        px = [v >> 4 for v in bytes(mask)] + [0]
        data += bytes(px[i] | px[i + 1] << 4 for i in range(0, w * h, 2))
out = pathlib.Path(__file__).parent / "src/fonts"
(out / "ui.bin").write_bytes(head + data)
(out / "icons.txt").write_text("".join(f"{i} {code[i]:x}\n" for i in ICONS))
print(len(head) + len(data), "bytes")
