#!/usr/bin/env python3
"""Builds src/world.bin and src/countries.txt from a world-atlas countries-110m.json (Natural Earth, public domain).
usage: world.py countries-110m.json
world.bin: land as 150x300 bits (1.2 degree cells, north first), then coastlines as [count u16, (lon, lat) i16 in 1/90 degree ...]."""
import json, struct, sys, pathlib
t = json.load(open(sys.argv[1])); (kx, ky), (tx, ty) = t["transform"]["scale"], t["transform"]["translate"]
arcs = []
for a in t["arcs"]:
    x = y = 0; pts = []
    for dx, dy in a: x += dx; y += dy; pts.append((x * kx + tx, y * ky + ty))
    arcs.append(pts)
def ring(ids):
    out = []
    for i in ids: p = arcs[i] if i >= 0 else arcs[~i][::-1]; out += p[1:] if out else p
    return out
use, rings, names = {}, [], []
for g in t["objects"]["countries"]["geometries"]:
    polys = {"Polygon": [g.get("arcs")], "MultiPolygon": g.get("arcs")}.get(g["type"], []); best = (0, 0, 0)
    for p in polys:
        for r in p:
            for i in r: use[i if i >= 0 else ~i] = use.get(i if i >= 0 else ~i, 0) + 1
            rings.append(ring(r))
        o = ring(p[0]); xs, ys = [q[0] for q in o], [q[1] for q in o]; area = (max(xs) - min(xs)) * (max(ys) - min(ys))
        if area > best[0]: best = (area, sum(xs) / len(xs), sum(ys) / len(ys))
    names.append((g["properties"]["name"], best[2], best[1]))
bits = bytearray(150 * 300 // 8)
for r in range(150):
    lat = 90 - (r + .5) * 1.2; cuts = []
    for g in rings:
        for (x1, y1), (x2, y2) in zip(g, g[1:]):
            if (y1 > lat) != (y2 > lat) and abs(x1 - x2) < 180: cuts.append(x1 + (lat - y1) * (x2 - x1) / (y2 - y1))
    cuts.sort()
    for a, b in zip(cuts[::2], cuts[1::2]):
        for c in range(300):
            if a <= -180 + (c + .5) * 1.2 < b: k = r * 300 + c; bits[k // 8] |= 1 << k % 8
out = bytearray(bits)
for i, a in enumerate(arcs):
    if use.get(i) == 1 and len(a) > 3: out += struct.pack("<H", len(a)) + b"".join(struct.pack("<hh", round(x * 90), round(y * 90)) for x, y in a)
here = pathlib.Path(__file__).parent / "src"; (here / "world.bin").write_bytes(out)
long = {"United States of America": "United States", "Dem. Rep. Congo": "Congo", "Central African Rep.": "Central African Republic", "Bosnia and Herz.": "Bosnia", "Dominican Rep.": "Dominican Republic", "S. Sudan": "South Sudan", "Czechia": "Czech Republic", "W. Sahara": "Western Sahara", "Côte d'Ivoire": "Ivory Coast"}
(here / "countries.txt").write_text("".join(f"{long.get(n, n)}|{a:.1f}|{b:.1f}\n" for n, a, b in sorted(names)))
land = sum(bin(b).count("1") for b in bits); assert 7000 < land < 20000, land; print(land, "land dots,", len(out), "bytes,", len(names), "countries")
for r in range(6, 150, 7): print("".join("#" if bits[(r * 300 + c) // 8] >> (r * 300 + c) % 8 & 1 else "." for c in range(0, 300, 3)))
