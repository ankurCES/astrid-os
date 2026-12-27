"""Turns the deck's fonts into the small smooth ones the Cardputer's screen library reads (VLW). Only needed to change them: python3 cardputer/make-fonts.py (needs Pillow)."""
import struct
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent; FONTS = HERE.parent / 'deck/fonts'; ALL = [*range(33, 127), *range(161, 384), 0x2019, 0x2013, 0x2026]
for name, file, size, weight, letters in (('small', 'SchibstedGrotesk.ttf', 12, 500, ALL), ('text', 'SchibstedGrotesk.ttf', 15, 500, ALL), ('head', 'SchibstedGrotesk.ttf', 22, 600, range(33, 127)), ('big', 'SchibstedGrotesk.ttf', 46, 600, map(ord, '-.0123456789'))):
    f = ImageFont.truetype(str(FONTS / file), size); f.set_variation_by_axes([weight]); up, down = f.getmetrics(); table, dots = b'', b''; letters = sorted(letters)
    for c in letters:
        x0, y0, x1, y1 = f.getbbox(chr(c), anchor='ls'); w, h = max(x1 - x0, 1), max(y1 - y0, 1); im = Image.new('L', (w, h)); ImageDraw.Draw(im).text((-x0, -y0), chr(c), 255, f, anchor='ls')
        table += struct.pack('>7i', c, h, w, round(f.getlength(chr(c))), -y0, x0, 0); dots += im.tobytes()
    (HERE / 'assets').mkdir(exist_ok=True); p = HERE / f'assets/{name}.vlw'; p.write_bytes(struct.pack('>6i', len(letters), 11, size, 0, up, down) + table + dots); print(p.name, p.stat().st_size)
