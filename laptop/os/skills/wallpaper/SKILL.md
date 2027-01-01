---
name: wallpaper
description: What hangs behind the windows and on the lock screen. Build any object the person names as a wallpaper (a lighthouse, a guitar, a dragon, their dog), change one, or switch to another with wallpaper (next, keep, off, NAME, make, look, text, forget).
---

# The wallpaper

One object, drawn live as small colored letters, faint, moving a little. Every ten minutes another one: some made by hand, some invented from chance. `wallpaper` lists them, `wallpaper NAME` shows one, `wallpaper next`, `wallpaper keep`, `wallpaper off`.

## Build one: wallpaper make -

Any object can be built from simple shapes. You write it as JSON, and it hangs there at once:

```
wallpaper make - <<'X'
{"name": "Lighthouse", "parts": [
  ["lathe", "#e9eef6", [0, 0, 0], [1, 1, 1], [0, 0, 0], {"profile": [[0.17, 0.08], [0.10, 0.72]], "to": "#b9c6d8"}],
  ["cyl", "#d8556a", [0, 0.30, 0], [0.305, 0.10, 0.305]],
  ["cyl", "#d8556a", [0, 0.52, 0], [0.255, 0.10, 0.255]],
  ["ring", "#8a94a8", [0, 0.74, 0], [0.30, 0.02, 0.30]],
  ["cyl", "#ffe6a3", [0, 0.80, 0], [0.13, 0.11, 0.13], [0, 0, 0], {"much": 4}],
  ["cone", "#d8556a", [0, 0.90, 0], [0.20, 0.10, 0.20]],
  ["face", "#ffe6a3", [0, 0, 0], [1, 1, 1], [0, 0, 0], {"corners": [[0.06, 0.80, 0], [0.75, 0.90, 0], [0.75, 0.70, 0]], "move": 1, "much": 0.4}],
  ["dome", "#5b6472", [0, 0, 0], [0.9, 0.18, 0.7], [0, 0, 0], {"to": "#3f4a52"}]],
 "moves": [{"at": [0, 0.8, 0], "axis": [0, 1, 0], "speed": 0.4}]}
X
```

- x goes right, y up, z to the viewer. Build about 1 high with the foot at 0; it is scaled to fit by itself.
- A part: `[SHAPE, COLOR, [x, y, z], [wide, high, deep], [turn x, y, z in degrees], {more}]`. From the end, what is not needed may be left out. The place is the middle of the part, except `dome`, `lathe`, `plate`, `face` and `tube`: there their own 0.
- `box` `ball` `cyl` `cone` (point up). `dome`: half a ball, flat below. `ring`: a hoop that lies flat; turn it by `[90, 0, 0]` and it stands like a wheel.
- `lathe`: turned on a wheel, `"profile": [[radius, y], …]` from below to the top. For vases, bells, bottles, towers, chess pieces, trunks.
- `tube`: along `"path": [[x, y, z], …]`, `"r": [first, last]` thick. For arms, legs, tails, horns, branches, handles, strings. Six to ten points make it bend softly. Its size stays `[1, 1, 1]`.
- `plate`: `"outline": [[x, y], …]` cut out of a board. Its size is `[1, 1, 0.05]`: the outline as written, 0.05 thick. Ten to twenty points for a soft outline. For wings, leaves, fins, guitar bodies, anything flat with a shape.
- `face`: three or more `"corners"`. For sails, paper, roofs.
- more: `"to"` a second color it runs into, upwards. `"much"` how many letters it gets for its size (0.1 to 20): 3 to 8 for what is small and matters, such as eyes, strings, lamps. `"leaf": true` sways. `"loose"` 0 to 1 comes off and floats away: petals, sparks, smoke, foam.
- moves, four at most: `{"at": [x, y, z], "axis": [x, y, z], "speed": 1}`. `at` is the hinge, a point of the whole object: the shoulder for a wing, the hub for a wheel. With `"swing": degrees` to and fro, `"push": length` along the axis, or neither: round and round. A part joins with `"move": 1`, and with `"phase": 1 to 255` it comes a little later than the others.
- `"front": 30` (degrees) for what has a best side: it only turns a little there. Without it, it turns round slowly.

## So that it is good

- **One object, alone.** No scene, no ground, at most a small foot of rock, water or grass. What makes it that thing at first sight counts: the outline first, then two or three details that only this thing has.
- 15 to 60 parts. Real proportions: think of the real thing and its measures, then divide. Parts touch or go into each other; nothing floats unless it does in life.
- Two to four colors that go together, clear ones, neither near black nor pure white: it hangs on a dark ground and on a light one. Neighbors differ, or they run into one. Shade with `to`.
- Something moves, and softly: speed 0.2 to 1, swing 3 to 20. What plays, flies, turns, breathes or blows in life does it here.
- You get the thing back in plain letters, from the front and from its side. **Look at it.** Would somebody name it from its outline alone? Does each part sit where it belongs, in both pictures? If not, make it again under the same name: three times in all, then leave the best. `wallpaper look NAME` shows it once more, `wallpaper text NAME` gives back what you wrote, for changes.
- `Not good: part 7…` names the part to put right. Nothing was changed then.
- They asked for no certain one ("something new", "surprise me")? Think of one thing they do not have yet.
- Say in one sentence what hangs there now. It stays until they say "another wallpaper"; then it is one of those that take turns.
- No writing, no signs of companies, no real people.
