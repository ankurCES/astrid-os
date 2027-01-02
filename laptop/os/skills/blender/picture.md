# The picture: camera, light, place, look

Read this when somebody or something is in the scene and it has to look like a film. `kit/picture.py` frames by the real size of a face, lights in stops, builds places and skies, and measures the result. Everything it makes is normal Blender data: cameras, lamps, materials, one compositing tree called `pic.look`. The person can change all of it by hand.

```python
import sys; sys.path.insert(0, "/usr/share/astrid/skills/blender/kit"); import picture as pic

pic.quality("draft")                       # small and fast. "final" at the end
pic.place("snow")                          # 1. where. Always before sky()
pic.sky(17.4, sun=-62)                     # 2. when, and where the sun stands
cam = pic.shot(hero, "MCU", frames=(1, 72), move="push_in", handheld=.2)     # 3. from where, and why
pic.light("sky", hero, cam)                # 4. what a crew adds to it. Always after shot()
pic.look("golden")                         # 5. the grade
pic.check(hero)                            # 6. what is wrong, in numbers
pic.sheet("/tmp/sheet.png", n=8)           # 7. look at it, every time
```

`hero` is an armature from `character.py`, or any object, its name, a list of them, or a point. `pic.stand_in()` is a small figure in a red coat, to try light and camera before the character is ready. Every call can be repeated: it replaces what it made before, and only that. Objects, cameras, markers, worlds and materials of the person stay, also when they lie in one of its collections. Four settings of theirs it does change, so say it: engine and picture size (`quality`), view transform (`look`), the active world (`sky`; theirs is kept) and the active camera (`shot`). A wrong word raises an error with the list of the right ones.

## Before the first camera

Say one sentence for each shot: what does one know or feel after it that one did not before? If there is no answer, the shot goes. Then decide in this order: size, height, lens, light, and last whether the camera moves at all.

Give the film a **color script** first: one line per scene with one main color, one accent and how bright it is. Neighbors must differ. The saddest scene has the least color, the turning point the most contrast, the end is lighter than the beginning or darker, but never the same. Three hues are enough: one takes 60 percent of the picture, one 30, one 10, and the 10 belongs to the hero (red coat in blue snow).

**Value comes before color.** Look at the picture without color, `pic.look("noir")`: light figure on dark or dark figure on light, or one cannot read it. `check()` calls this `separation`. Under 8 the figure melts into the background.

## Camera

| Size | Shows | Lens | Take it for |
| --- | --- | --- | --- |
| `ECU` | the eyes | 100 | a decision, a tear. Once in a film |
| `CU` | the face | 75 | what somebody feels |
| `MCU` | to the chest | 60 | talking, listening |
| `MS`, `MWS` | to the hips, to the knees | 50, 42 | hands, walking and talking |
| `WS` | the whole body | 35 | action, comedy: feet must be seen |
| `EWS`, `XWS` | small in the place, a dot | 28, 24 | where are we, how alone is it |

`shot()` finds the distance itself. It leaves 9 to 13 percent of room over the head (5 in the close-up), puts the eyes on the upper third, and leaves more room on the side the face looks to. `at=(.5, .55)` says it by hand, in parts of the picture from the left and from below. The center is right for symmetry, for a comic pause, and for somebody who looks straight at us.

In a set the plants know the shot: grass, flowers and ferns between lens and hero are cut down to the lower edge of what the size shows, and trees taller than 2.5 m step out of the way, each time you call `shot()`. Rocks, houses and your own things do not. If one of them stands in front, `check()` says how much of the hero is hidden and by what.

- **Lens.** 18 to 28: near and strange, fingers and noses grow, speed. Good for a small one in front of a giant. 35 to 50: we stand beside them. 75 to 135: calm, flat, the background comes close, the face is kind. Never make a face big with a short lens unless it should be funny or frightening. A film looks like one film when it keeps to three lenses.
- **Height.** `eye` is the default, and means the eyes of the character, also when it is 20 cm tall: a mouse filmed from the height of a man is a mouse in a trap. A small animal in grass wants `low` and MS or closer, or it is one percent of the picture between stalks. `low` (-15) makes it big, `high` (18) makes it small, `worm`, `top` and `bird` are for one shot per film.
- **Angle.** `three_quarter` shows both eyes and the form of the face. `front` is direct. `profile` hides something. With a set in the scene the camera takes the side from which the set is built, unless `side=` says otherwise.
- **Depth.** Three layers in every wide shot: something dark and blurred near the lens (a branch, a shoulder), the hero, something paler far away. `haze()` makes the third one. A picture with one layer is a stage.
- **Sharpness.** The focus hangs on the eyes and moves with them. `blur=` says how much the far background melts, in heights of the picture: .05 is a lot, .01 is a wide shot, 0 is all sharp. A small character has naturally much more blur: with a lot of it everything looks like a toy. If a person should look like a person, stay under .04.

### Moves

A move has a reason, or the camera stands. It starts slowly, takes longer to stop than to start, and stands 6 frames before and 10 after: that is built in. Cut before the stop when the next shot moves the same way.

| Move | Means | How long |
| --- | --- | --- |
| `push_in` | a thought arrives. 28 percent nearer, or `to="CU"` | 48 to 120 frames |
| `pull_out` | left alone; or: look where we are | 72 and more |
| `drift` | alive, nothing more: 6 percent and 5 degrees. For talking | the shot |
| `dolly` | past things: near ones run, far ones stay | 48 to 96 |
| `crane_up`, `crane_down` | leaving, the end; arriving | 72 to 144 |
| `orbit` | the world turns around one moment. Once | 72 and more |
| `follow`, `pan` | goes along; stands and turns the head | the shot |
| `zoom` | watched, comic, a little rude. Fast: 8 to 14 frames with `hold=(0, 0)` | short |
| `vertigo` | the ground goes away. Once in a film, or never | 48 to 72 |

A move needs `frames=`. `amount=` makes it stronger or weaker, `ease=` is `smooth`, `in`, `out` or `linear` (only if both cuts lie inside the move). `handheld=` lays slow sway and small tremble over anything: .15 to .3 is a living camera, .6 is trouble, 1 is running. It is noise in three speeds on Delta Rotation, delete it there. A comic world has a camera without any.

**Focus pull:** `pic.focus_pull(cam, [(1, hero), (40, letter)], turn=12)`. The look goes first, the focus follows it. 8 frames are a shock, 12 a glance, 30 a memory. Both must stand in the picture, side by side and one well behind the other (1.5 m for a child), and the shot wants `fstop=1.5`: the normal one keeps a whole head sharp, and then nobody sees it happen.

### Cutting

- **The line.** Two who talk have a line between them, and the camera stays on one side: `pic.line(a, b)` once, and every `shot()` after it keeps to it. Then one looks left and the other right, always. Cross it only inside a moving shot or over a wide one.
- **Talking:** first both (`pic.shot([a, b], "MWS")`), then over the shoulder (`pic.shot(a, "MCU", over=b)`, and the same the other way), then `CU` when it gets close. Same size and same lens for both, unless one is winning. `pic.shot(b, "POV", over=a)` looks through the eyes of a.
- **Between two shots of the same thing** the size changes by two steps or the angle by 30 degrees and more. Less looks like a mistake.
- **The eye** stays where it was: what matters in the new shot begins near where the last one ended. Cut on movement, a third before it and two thirds after.
- `frames=(a, b)` binds the camera to a marker, so the timeline cuts by itself. `pic.check(film=True)` looks at every shot and every cut and names the line, jump cuts and long ways for the eye. If `film.py` makes the film, it does the cuts, and each shot is its own file: there `s.camera` is enough, and `pic.shot(s.cast['mia'], 'CU', frames=(1, s.frames), move='push_in')` in the shot's script is for the finer ones.

## Light

All lamps are counted in **stops** over a gray card, in the field Exposure of the lamp: +1 is twice the light. It does not matter how big or far away the lamp is, both engines agree. So a relation can be said in words: fill two stops under the key is a friendly face (4:1), three is serious (8:1), one is comedy (2:1), five is a threat.

`pic.light(mood, hero, cam)` sets key, fill, rim, bounce and eye light around the hero, seen from the camera. The key stands on the side the face turns to, so the side toward us has shadow and form. Everything but the key touches only the hero and moves along with it.

| Mood | Key | Fill under it | For |
| --- | --- | --- | --- |
| `day` `comedy` `studio` | big, high, 46 degrees aside | 2.5, 1.5, 2 | clear, light, explaining |
| `golden` `tender` | low and warm, very soft | 2.6, 2 | memory, love, the end |
| `sad` | cool, from above, soft | 2.7 | the face gives nothing back |
| `night` | one stop darker, cool gray, not blue | 3.4 | rim does the work, one warm lamp far away |
| `fire` `lamp` | from below and flickering; warm from the side | 4.3, 3.4 | cold rim against it |
| `menace` | small and hard, 84 degrees aside | 5.3 | half a face |
| `wonder` | from below, cyan, violet rim | 3.1 | something glows in front of it |
| `neon` | pink from one side, blue from the other | 3.6 | city |
| `silhouette` | none, light behind | | the shape must say everything |
| `sky` | the sun of `sky()` is the key, plus a warm board at the face and a rim | 2 | outdoors and in a room by day, always |

Change one lamp in the call: `light("night", hero, cam, kick=None, rim=(2, "#cddcf8", .2, -138, 40))`: stops, color or kelvin, softness, degrees around, degrees up. `stops=-.5` takes all down. `side="left"` when the window is on the left, and then in every shot of the scene. One lamp set per shot with `frames=(a, b)`: crews light every setup anew, and the reverse shot needs it.

- **Motivation.** Name the thing the key comes from, and let one see it, or its pattern: `gobo="leaves"`, `"blinds"`, `"window"`, `"branches"`.
- **A lamp in the picture** is the key: put it where the light comes from, give it `side=`, and let `key=(-.25, 3700, .45, 50, -4)` come from as low as the lamp stands. Key its `exposure` to -14 when somebody switches it off, and leave a weak blue light in the window: dark is blue and readable, not black.
- **Eyes.** No light in the eye is a dead eye. The lamp `.eye` makes one at ten o'clock and lights nothing else. `check()` warns if both are dark. For grief or menace, `eye=-1.5` instead of nothing.
- **Night** is not dark and not blue. The hero is one stop under, the sky is the darkest blue you can still name, there is one warm light in the picture and a wet or pale thing that mirrors it. Fill needs two stops and more under the key, or it is day with a blue filter.
- **Dark skin, dark fur** do not get more key. They get a rim, a kick from the side and some shine. `check()` measures with a light meter (`meter`), not by how light the skin is.
- **Too pretty and flat?** Take the fill away before you add a lamp. Black on the shadow side is a tool.

`pic.sky(hour, sun=-68)` is gradient, clouds, stars, sun or moon, and the lamp that belongs to it. `sun` counts from behind the hero: 0 is backlight, -68 from the left and behind, 180 behind the camera and flat. The best is between 40 and 110, on either side. Against a low sun the lens opens by up to one stop, as a cameraman would: grass, leaves and hair burn at the edges, the face stays readable. The haze and the lower sky take the color of the hour together, and beams turn with the sun.

| Hour, or its word | Light | Take it for |
| --- | --- | --- |
| 6.4 `sunrise` | low, warm, pale sky | beginnings |
| 8 to 10 `morning` | clear, long shadows | everyday |
| 12 `noon` | hard, from above | heat, boredom; seldom |
| 17.4 `golden` | gold | the best hour, use it once |
| 18.2 `sunset` | red edge, violet shadow | an end |
| 19 `dusk`, 20 `blue` | no sun, soft and cool | longing; windows are lit now |
| 22 `night` | moon | secrets |

`pic.sky((6, 20), frames=(1, 240))` lets the day pass.

## Places

`place(kind)` builds towards +Y around the origin; there it is flat for a figure, and the camera belongs on the -Y side. For the reverse shot turn the camera no further than `profile`: behind it there are lower hills, trees or the other side of the street, but nothing composed, and a room has no fourth wall. `seed=` gives another one. It takes the place of the set before, with its weather.

| Kind | Options | Build |
| --- | --- | --- |
| `forest`, `meadow`, `mountains` | `season="summer"`, `"autumn"`, `"spring"`, `"dark"` | 5 s, 11 s, 5 s |
| `snow`, `sea` | `cabin=False` in the snow | 1 to 2 s |
| `city`, `roof` | `wet=.8`; best from 20 to 5 o'clock: shops with goods, neon signs, a room behind each window | 2 s, 1 s |
| `room` | `window="back"` or `"left"`; bed, desk, books, toys. By day `sky("morning", sun=-80)`, `air("shafts")` and `light("sky", ...)`. The sun shines in at the left window from -140 to -40, at the back one from -60 to 60. In the evening `light("lamp", ...)` | 1 s |
| `workshop` | `window="left"`, `lamp=False` for a lamp of your own; bench along the back (top at .86 m), tools, shelves, a gate behind the camera. Put your own table in the middle. `light("lamp", ...)` | 1 s |
| `stage`, `theatre` | `color=`; paper scenery on strings, made for `style("paper")` | 1 s |

`pic.air("snow")`, also `rain dust fireflies embers leaves petals`, and `shafts`: beams through the leaves or the window, along the sun, faint by moonlight. `much=.5` for half. Rain and snow keep clear of the lens. Dust is for backlight, and one hardly sees it: that is right. Something moving in the air makes a still shot live.

`pic.haze(density, begins)`: .1 is fog in a room, .017 the forest, .002 clear mountains, 0 takes it away. It sits in the materials, costs nothing and does not flicker. Call it again after new things came, they have none yet. A small hero far away drowns in it: `begins=` is then the distance of the hero.

**Materials** that do not look like plastic: `pic.material("felt", "#b03a2e")`, kinds `skin cloth felt leather clay wood metal ceramic stone paper leaf snow soil matte glass glow`. Real surfaces are not the same everywhere: these vary in color by 5 to 15 percent and in roughness, have bumps in two sizes and worn edges. No pure white, no pure black: 4 to 80 percent. Nothing in one scene is more colorful than the hero. `size=.2` for the finer cloth of a small one, `wet=.6` after rain. Wood grows along Z of the object, so lay a board down by turning it, not by modelling it flat.

## The look

`pic.look(name)` is the last step: contrast around middle gray, colors of shadow and light, glow, red halation, vignette, grain. Names: `clean film golden night cold epic dream storybook noir bleach faded`. **One look for a film**, at most one more for memories. `much=.6` for less. Single values: `look("film", grain=0, vignette=.1)`. Grain helps against bands in dark skies, but makes an mp4 bigger: 0 for something that is sent around. `bend=.02, fringe=.01` is an old lens. `exposure` is for the whole film, never to rescue one lamp.

The view stays AgX: bright things turn pale like on film instead of burning out. A logo that needs its exact color uses `Standard`, not this.

`pic.style(name)` changes the whole world, and `pic.style(None)` gives it back, with the materials and the look that were there before:

| Style | What it does | Note |
| --- | --- | --- |
| `painterly` | gouache dabs, coarse behind, fine on the face | re-drawn every third frame |
| `paper` | cut layers with white edges, flat color | `place("theatre")`, hard key, no push-ins |
| `clay` | thumb prints, lumps, soft shine | animate on twos: steps of 2 frames |
| `toon` | two tones and ink lines | like `paper` only in EEVEE, it switches by itself |
| `ink` | washes and hatching on paper, one color | strong light, few things |

Call it last, after everything is in the scene. A style is a decision for the whole film. It wants poses and shapes that are simple too: a realistic face in paper is a mask.

## Render

| `quality(...)` | 1920x1080 | For |
| --- | --- | --- |
| `"draft"` | EEVEE, 24 samples, 960x540: under 1 s a frame | everything until the end |
| `"final"` | EEVEE, 128 samples: 5 s a room, more in a forest or a street | the film. Hair, fog, glow are fine |
| `"cycles"` | OptiX, 256 samples, cleaned: 16 s and more, 41 s a room | glass, a room lit through a window, a still |

Take the time of one frame in the heaviest shot before you promise when a film is ready. Colors and framing are the same in both engines, the shade is only close: EEVEE does not see that leaves, houses or a ceiling cover the sky, so the sets take its light down by a fixed part, and Cycles finds out by itself. In a room Cycles is warmer, because light comes back from the walls. Decide before you light, or run `check()` again after the change. `size=(1080, 1350)` is width and height, a single number the height. `quality("cycles", budget=6)` measures this scene and takes as many samples as fit into 6 seconds a frame; that is 33 in a room. In a forest 22 looked like 256 as a still, but boiled twice as much (.3 against .15). Before a long render look at `check(flicker=True)`: over .6 the still parts boil. With a camera that stands, `scene.cycles.use_animated_seed = False` is five times calmer; with a moving one the pattern would stick to the glass. `aspect=2.39` is cinema, `aspect=9/16` a telephone: call it before `shot()`, framing depends on it. Left out, the format stays as it is. The frame rate stays too: 24 for a film. Set it before the sets, water and beams take the one they find.

## Reading check()

It renders small and says what an eye would complain about, with the remedy behind it. The numbers: `clipped` and `crushed` in percent of the picture; `mean`; `eyes` where they are; `headroom`; `face_height`, `eye_blur`; `separation` in value, `separation_color`, `lost_edge` the part of the outline that is lost; `face` how bright it is, and `meter` how bright a middle skin would be in the same light; `face_ratio` in stops between its light and dark side; `eye_light.L` and `.R`, under 25 is dead. "Nothing to complain about" means there is no mistake. It does not mean that it is good. Then open the picture and ask:

1. Where do I look first? Is it the right place? Make the picture 200 pixels wide: do I still see it?
2. Could this be a frame of any film, or only of this one?
3. What can go away? A lamp, a prop, a move.

## What goes wrong

- **Gray and foggy:** haze too thick, or no black anywhere. Haze down by half, `look(contrast=1.2)`, something dark near the lens.
- **Like a computer game:** everything sharp, everything equally bright, sun from the front. Sun behind, blur .03, half of the picture in shadow.
- **Like a toy when it should be big:** too much blur, camera too high. fstop up, camera under its eyes, 28 mm, haze.
- **Orange and blue everywhere:** that is a preset. Take the accent from the story.
- **The hero stands on the picture instead of in it:** no shadow under the feet, or its light comes from another side than that of the set. Same `side=` for all, and look at the feet.
- `scene.camera` does nothing when the timeline has markers with cameras: the marker wins. `shot()` without `frames` gives its camera to the marker of the present frame.
- Compositing sits in `scene.compositor_effects` since 5.3, several in a row, and `scene.compositing_node_group` is only the active one of them. `bloom()` of the basics adds a second glow to this look: take one of them.
- Names of AOVs may have no dot. Lamps have `use_temperature`, `temperature` and `exposure`; `diffuse_factor` works in EEVEE only, Cycles wants `object.visible_diffuse = False`.
- `place()`, then `sky()`, then `shot()`, then `light()`, then `look()`, then `style()`. In another order the haze has the wrong color, the lamps stand where the camera was, new things have no style.
- White Noise in a material looks at the last bit of its number. Feed it whole numbers (`FLOOR`), or other windows are lit in the next render, on the other chip, in the other engine.
- The noise of a real volume flickers in EEVEE and eats minutes in Cycles. Haze and shafts here are not volumes, that is why.
