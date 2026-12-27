"""Makes the small screen's icons from the phone's (ui.bin, Material Icons, 58 pixels tall), as fonts its screen library reads (VLW). Only needed to change them: python3 cardputer-zero/make-icons.py (needs Pillow)."""
import struct
from pathlib import Path
from PIL import Image

HERE = Path(__file__).resolve().parent; SRC = HERE.parent / 'vela-rs/vela-gfx/src/fonts'; b = (SRC / 'ui.bin').read_bytes(); code = {n: int(h, 16) for n, h in (l.split() for l in (SRC / 'icons.txt').read_text().splitlines())}
USED = 'computer directions_car radar photo_camera sensors graphic_eq satellite_alt folder wifi tune bluetooth hub lock check videocam photo_library brightness_6 bedtime schedule restart_alt power_settings_new cloud cloud_off refresh battery_full bolt person info search play_arrow explore visibility auto_awesome public stop place article warning'.split()
o, glyphs = 2, {}
for _ in range(struct.unpack_from('<H', b)[0]):
    size, n = struct.unpack_from('<HH', b, o); o += 4
    for i in range(n):
        c, adv, x, y, w, h, at = struct.unpack_from('<IhhhhhI', b, o); o += 18
        if size == 58 and c > 0xe000: glyphs[c] = (x, y, w, h, at)
USED = list(dict.fromkeys(USED)); mine = {u: 0xE000 + i for i, u in enumerate(USED)}  # the library only knows 16-bit characters, so they get places of their own
for name, size in (('icon', 18), ('icons', 56)):
    table, dots = b'', b''; missing = [u for u in USED if code[u] not in glyphs]; assert not missing, missing
    for u, c in mine.items():
        x, y, w, h, at = glyphs[code[u]]; d = b[o + at:o + at + (w * h + 1) // 2]; px = [v for a in d for v in ((a & 15) * 17, (a >> 4) * 17)][:w * h]; im = Image.new('L', (58, 58)); g = Image.new('L', (w, h)); g.putdata(px); im.paste(g, (x, 58 + y)); im = im.resize((size, size), Image.LANCZOS)
        table += struct.pack('>7i', c, size, size, size, size, 0, 0); dots += im.tobytes()
    p = HERE / f'assets/{name}.vlw'; p.write_bytes(struct.pack('>6i', len(mine), 11, size, 0, size, 0) + table + dots); print(p.name, len(mine), p.stat().st_size)
(HERE / 'src/icons.h').write_text('// Written by make-icons.py\n#pragma once\n' + ''.join(f'#define I_{u.upper()} "{chr(mine[u])}"\n' for u in USED))
