---
name: film
description: Make a film, video, clip, ad, launch film, explainer, logo intro, title, moving text, animated chart, product shot, music video or any animation as mp4 or picture. Read this first, before anything that moves: it says which tool is right (a web page with HTML, CSS and three.js, drawn by reel in seconds to minutes, or Blender for characters, hair, cloth and physics) and how to make a page look like filmed reality. Commands are reel, blend and cut.
---

# Film

## First choose the tool, shot by shot

Take the lightest one that can show it. A film may mix them: each shot has its own.

| In the shot | Tool | A second of film in full HD takes |
| --- | --- | --- |
| words, numbers, an interface, a diagram, flat drawings, logos | page with **HTML and CSS** | 5 to 20 s |
| real objects, products, drinks, tables, rooms, letters of metal, charts as things, water, rocks, a sky, something that falls or turns | page with **three.js**, the kit `reel` | 10 to 30 s |
| a finished model with its movement (.glb), seen from many sides or in many films | the same, `f.model` | 10 to 30 s |
| a person, animal or creature that acts or speaks, fur and hair, cloth, smoke, hundreds of things that hit each other, light that bounces from wall to wall | **Blender**: skill `blender`, its chapters `film.md` and `characters.md` | 1 to 30 min |
| something that exists: a place, a hand, a real face | a photo or video of the person, in a page. Ask them for it, never make up a real person | 5 to 20 s |

Not sure? Make one picture with `reel look`. It costs 3 seconds. If it lacks something from the fourth row, go to Blender for that shot alone.
What was modelled once in Blender goes into a page as a file: `bpy.ops.export_scene.gltf(filepath='chair.glb', export_apply=True)`. Movement of bones and objects comes along.

## The command

| To | |
| --- | --- |
| start from an example | `reel new ~/Astrid/NAME logo`. `reel new` alone lists them. Read the one that is nearest, all are short: `ls /usr/share/astrid/skills/film/examples` |
| one picture | `reel look NAME.html a.png --at 2.5` |
| see the movement | `reel look NAME.html a.png --sheet 12`, and closer: `--from 1 --to 1.6` |
| the film | `reel render NAME.html NAME.mp4 --draft`, then without `--draft`. It goes on by itself: `reel wait`, `reel status`, `reel stop` |
| a picture in full quality | `reel render NAME.html NAME.png --at 3 --samples 200` |
| sound, music, several shots, a version for the phone | `cut`, see "With sound" |

`reel` also measures, and says what it finds: nearly black, burnt out, nothing moves, a file that is missing, a mistake in the page with its line. Believe it, but it does not see beauty. **Open every picture you make and look at it** before you say anything about it.

Nothing comes from the internet into a film: no CDN, no web fonts. Pictures, models, videos lie beside the page. Every font of this computer works by its name; `Schibsted Grotesk` and `JetBrains Mono` are there.

## How to work

1. **One sentence**: who sees it, what do they know or feel afterwards. Then the shots in words, with seconds: what one sees first, what changes, where it ends. If length, size or text are open, choose, and say what you chose.
2. Page, one picture, look. Is the thing big enough (half of the picture)? Is there one clear place to look? Light from the side, something dark, something bright?
3. Sheet of 12, look. Then the fast parts alone.
4. `--draft`, then the real one. Look at a sheet of the finished file: `ffmpeg -v error -y -i NAME.mp4 -vf "fps=2,scale=480:-2,tile=4x4" -frames:v 1 -update 1 check.png`
5. Show it: `desk start firefox --new-window /home/NAME/Astrid/NAME/NAME.mp4`. Say in a sentence what it shows and where the file is.

## A page with three.js

```html
<!doctype html><title>What it shows</title>
<script type="module">
import { film, keys, part, drop, noise, THREE } from 'reel'
const f = await film({ seconds: 6 })                       // fps 24, size [1920, 1080], samples 48
await f.world('window', { back: '#0b0a09' })               // all the light from far away
f.add(f.box(1.6, .04, .9, .004), f.mat('oak'), { at: [0, -.04, 0] })          // a table top, its upper side at 0
const cup = f.add(f.turned([[0, .004], [.03, 0], [.04, .04], [.0425, .085], [.039, .084], [.031, .012], [0, .01]]), f.mat('ceramic'))
f.draw(t => { cup.rotation.y = part(t, 1, 3) * 1.2 })      // from the time alone, never add up
f.camera(t => ({ on: cup, around: 18 + 14 * part(t, 0, 6, 'linear'), above: 16, lens: 70, fill: .45, stop: 4 }))
</script>
```

**Everything is in real meters and at its real size**: a cup is .085 high, a table .74, a room 2.6. Grain of wood, weave of cloth, blur of the lens all come from that. A cup of 2 m looks like a toy. y is up, things stand on y = 0, the camera looks from +z.

`grep '/\*\*' /usr/share/astrid/skills/film/kit/reel.js` shows every function with how it is used. Read that once. In short:

| For | |
| --- | --- |
| forms | `box ball can turned tube cutout`, `rock` for stone, `formed` for what grows, is baked or is soft, with its colors (`examples/bread.html`), `await f.letters('ASTRID', {...})`, `await f.svg('logo.svg', {...})`, `f.many(...)` for hundreds of the same, any geometry of THREE |
| surfaces | `f.mat('walnut', color, { rough, scale, strength })`. Woods: wood oak walnut varnished. Metals: metal chrome gold copper brass brushed anodized cast. Stone: stone concrete plaster marble dark_marble asphalt sand earth. Cloth: linen canvas wool velvet leather. Smooth: plain plastic satin rubber ceramic porcelain paint carpaint worn paper wax skin. Clear: `glass` (walls: cup, bottle, window), `crystal` (full: ball, lens), `frosted`, `liquid` (a drink, inside the glass: water without a color, tea `#c9772b`, wine `#7a1020`), `water` (sea, for `f.floor`). `glow` shines and lights nothing: put an `f.lamp` at its place |
| light | `f.world`: studio soft dark window day cloudy sunset night, a .hdr or .exr file, `/light/forest.exr` and others when Blender is there, or your own soft boxes. `f.lamp` for one nearby: candle, desk lamp, light that runs over metal |
| ground | `f.floor` (with `mirror: true` things are seen in it, with `kind: 'shadow'` only their shadows, for a real place behind), `f.cove` a studio without a corner |
| air | `f.haze`, `f.dust`. A little of both makes a place deep |
| lens | `f.camera`: `on`, `around`, `above`, `lens` (35 room, 50 to 85 things, 100 details), `stop` (2 very soft, 4 to 5.6 usual, 0 all sharp), `focus`, `shift`, `shake` |
| time | `keys(t, [0, 1], [.5, 3, 'out'])`, `part(t, from, to, way)`, `drop(t, height, back)` for what falls. Ways: linear smooth both out into fall rise over spring bounce hold |
| several shots | `f.shot(3, { show: [cup], camera: t => ..., draw: t => ..., world })`, one after the other. t is 0 at the start of each |
| a label, a screen, a page | `f.mat('paper', null, { map: await f.picture(canvas or 'a.jpg') })` on `new THREE.PlaneGeometry(w, h)` or around a bottle, see `examples/product.html` |
| words in the picture | HTML over it: it is drawn into the film too. When it comes is CSS: `animation: in .5s 4.6s forwards` starts at 4.6 s. `f.pin(element, thing)` keeps it at a thing. A word belongs where the picture is calm and dark or light enough, not over the thing |
| parts of a thing | `f.add(..., { in: cup, at: [0, .05, 0] })`: `at` counts from the origin of `cup`, and it moves along. `f.sit(cup, table)` puts one on another |

## What makes it look filmed

- **Something a hand has made**: edges that are round (box has it as its fourth number), three forms in a thing instead of one, a lid that is a separate part. Look up in your head how the thing is built: a book is two covers, a back and paper.
- **Things stand on something and near something.** One thing in an empty space is a computer picture. Two or three others around it, smaller, out of focus, cut by the edge of the picture, tell where we are. Crumbs, a drop, a crease say that somebody was here. Not in a row, not parallel: turn each by 5 to 20 degrees.
- **A form is known by what is special about it.** Bread by its cuts and the flour, a knife by the curve of its edge and the rivets, an apple by the hollow and the stem. A ball and a box are no bread and no knife. Ask of the first picture: would somebody name this thing without the words?
- **One light leads**, from the side or from behind, and the side away from it goes dark. `window` and `dark` do that by themselves. `soft` and `studio` are for a clean, bright product. Turn the world (`turn: 40`) until an edge of light draws the form.
- **Metal and glass show what is around them.** They need bright and dark to mirror: `studio`, `dark`, or a real place. In an even world gold is mustard.
- **Three colors**, one of them in only one place. Little saturation everywhere else. White is `#e9e6df`, black is `#0e0e10`, never 0 or 255.
- **The camera has weight**: one slow movement in a shot, out of the same direction from beginning to end, 5 to 20 degrees or a tenth of the distance in 5 seconds. Cut instead of flying around. `shake: .15` for a hand.
- **A lens**: 50 to 85 mm with `stop: 4` and the focus on the one thing that matters. Wide and all sharp looks like a game.
- **Gravity is known to everybody.** What falls uses `drop`, or `'fall'` and `'rise'`. Heavy things start slowly and stop hard, light ones sway. Nothing of weight moves `linear`. Two things never start at the same moment: 2 to 4 frames apart.
- **Stillness**: after something has arrived it holds for a second. The end holds for 1 to 1.5 s.

## A page with only HTML and CSS

`<meta name="film" content="seconds=6 fps=60 size=1920x1080 blur=6">` says what it is. Then an ordinary page with `@keyframes`, `animation-delay` for when, or `requestAnimationFrame`, `setTimeout`, `<canvas>`, `<video data-at="2">` (starts at second 2). Time stands still between two frames, so nothing stutters. `blur=6` opens the shutter: fast things get soft edges as in a camera. Use 60 frames a second for words and interfaces, 24 for everything that should look like cinema.

- **Words are big**: a line alone in the picture 110 to 160 px high, never under 40. One thought of 1 to 6 words at a time. Time to read: .3 s for a word and .4 s on top.
- **They come fast and stay quiet**: in .3 to .5 s with `cubic-bezier(.16, 1, .3, 1)`, each word .05 to .08 s after the one before, out in half the time. While one reads, the words stand still and something else moves.
- **Typed text**: each letter in an `<i>` that goes from `font-size: 0` to its size in .01 s, .07 s after the one before, and the cursor after the last one. Then the cursor walks with the letters. With `opacity` it stands at the end from the beginning. The whole line once more with `visibility: hidden` keeps the place, or the words slide to the side.
- **The sentence does what it says.** A slot opens between two words and the thing itself is in it; a marked word grows into the next picture. That is stronger than any effect around it.
- **One sans serif, two weights, left or centered, not both.** No ALL CAPS labels, no gradient behind everything, no card in a card.
- An interface in a film is not a screenshot: leave out everything that does not matter for the one thing that happens, make that one big, and show the finger or the pointer only when it does something.

For a launch film, an ad, a visual article or moving words with music read the skill `cinetic-studio` too. It is about directing: the first two seconds, rhythm, transitions, music. Its own tools for that run here: `listen.py motion.py rhythm.py stage.py sound.py tempo.py review.py study.py`. Not its `fx.py`, `fx_preview.py`, `kinetic.py`, `lettering.py`: what they do, you do in a page with CSS filters, `clip-path`, `mask` and the kit.

## With sound, or more than one shot from different tools

**One page with sound.** `reel new` has put a `film.json` beside the page; its `seconds`, `size` and `fps` are those of the page, change them there too. The sounds stand in the page, each at its second: `f.cue('thud', 1.2, { matter: 'wood', size: .2 })`. Then, with `C=/usr/share/astrid/skills/blender/kit/cut`:

1. `$C make ~/Astrid/NAME final --wait 90` draws the frames and goes on by itself. The same command again waits on, until it says `complete`. Nothing is drawn twice.
2. `$C film ~/Astrid/NAME` makes the sounds and the film, `out/NAME.mp4`. Only when all frames are there.
3. `$C check ~/Astrid/NAME` measures it. `"music": [{ "mood": "wonder", "from": 0, "to": "end" }]` in film.json puts music under it.

`cut` (always with its whole path: `/usr/share/astrid/skills/blender/kit/cut`) makes sound effects and music itself, and puts shots together. Its chapter is `/usr/share/astrid/skills/blender/film.md`. Pages are shots like all others, in the folder of the film or in `pages/`:

```json
{ "title": "Morning", "size": [1920, 1080], "fps": 24,
  "shots": [
    { "id": "010", "page": "pages/words.html", "seconds": 3 },
    { "id": "020", "page": "pages/cup.html", "seconds": 5, "join": "dissolve 12" },
    { "id": "030", "set": "kitchen", "cast": ["mia"], "seconds": 4, "camera": { "on": "mia", "size": "close" } } ] }
```

The page is drawn in the size and the speed of the film, `"from": 2` begins inside it. Sounds stand in the page, in its own seconds: `f.cue('thud', 1.2, { matter: 'wood', size: .2 })`, in a page without the kit `window.cues = [{ do: 'whoosh', at: .4 }]`. `cut` without arguments lists them.

## When something is wrong

| One sees | It is |
| --- | --- |
| everything soft | the focus is not on the thing (`focus: thing`), or `stop` is too small for something so near: 5.6 or 8 |
| grain or dots in soft shadows, a pattern in blurred lights | more `samples`: 96. Small bright points far out of focus always need more |
| flat and gray | too much light from everywhere: `window` or `dark`, or `f.grade({ contrast: .7 })` |
| too dark, too bright | `f.grade({ exposure: .5 })`, in stops. Not more lamps |
| a thing floats | `f.sit(thing, on)`, and is there a shadow under it? |
| a surface looks like plastic | the thing has the wrong size in meters, or its `scale` is wrong. 1 is real |
| black where a thing should be | its faces look inward: turn the order of the points around |
| it jumps or is different each time | something adds up in `draw`. Everything has to come from `t` |
