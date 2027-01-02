# Characters: who is in the film

Read this before you make a person, an animal, a creature, a robot, or give a thing a face. The others: acting.md (how they move), picture.md (camera, light, color), film.md (story, cut).

`kit/character.py` builds the whole character: one skin that bends, eyes behind a wet cornea, lids, brows, teeth, tongue, hands, clothes with thickness, real hair, a skeleton with controls, and a face with 33 movements. 6 to 15 seconds each. **You decide who it is. Never model a character yourself from balls and cubes.**

```python
import sys; sys.path.insert(0, "/usr/share/astrid/skills/blender/kit"); import character
mia = character.person("Mia", age=7, head="round", hair="pigtails", hair_color="ginger", eyes="green", freckles=1,
                       top="raincoat", bottom="shorts", shoes="boots", colors=("yellow", "navy", "red"), mood="cheerful", seed=3)
fox = character.animal("Fox", "fox")                       # on four legs
owl = character.creature("Owl", "owl", glasses="round")    # on two legs, may wear clothes
bot = character.robot("Bolt", head="tv", body="barrel", color="#D9843B", wear=.5)
pot = character.face_on("Teapot", "Pip", limbs=True)       # any object of yours becomes a character
fox.location = (1.2, 0, 0)                                 # it is a normal object: move, turn and scale the armature
character.check(mia)                                       # [] is good, else sentences that say what is wrong
character.sheet(mia, "/tmp/mia.png", "faces")              # then LOOK at it
```

Each call gives back the armature.

**The name is the character.** Without `seed` it follows from the name: "Tom" and "Ada" are two people, and Tom is Tom again tomorrow. The same name again builds that one anew: place, pose, acting, and what the person hung on it stay; materials and shapes changed by hand do not. If its height or limbs changed, play the acting again. A name that already belongs to something of the person is an error, never overwritten: take another name. `character.remove("Mia")` takes away only what was made here. A thing that got a face stands where it stood before, without the face.

## The way

1. **One sentence first**: who is it, what does it want, what is odd about it? "A lighthouse keeper of 78 who is afraid of the dark." Every number below follows from this. No sentence, no character.
2. **Shape**: choose one main form (table), then head, build, height. For a cast: each one another form and another height.
3. Build with few words and try three `seed`s. What you leave out follows from age and seed: skin, nose, hair, clothes, how crooked the mouth is.
4. `sheet(..., "turn")`. Look at the outline only: would one know it from its shadow? Then `"faces"`, then `"poses"`.
5. Change one thing, build again. Three rounds are normal. Then acting.md.

## Deciding, in numbers

| Form | Says | How |
| --- | --- | --- |
| round | kind, soft, young, funny | `head="round"`, `build="round"`, bob, curly, sweater |
| square | solid, stubborn, safe | `head="square"`, `build="strong"`, short, vest |
| pointed, long | clever, nervous, dangerous | `head="long"` or `"heart"`, `build="thin"`, `nose="long"`, messy, coat |
| pear | comfortable, tired, good-natured | `head="pear"`, `build="pear"`, `nose="bulb"` |

One form leads (70 percent), a second one contradicts it (30 percent): a huge square man with a tiny round nose is a person, a man who is square everywhere is a box.

| Age | Height in heads | Eye (radius, in head heights) | Eyes sit | Reads as |
| --- | --- | --- | --- | --- |
| 3 to 5 | 2.9 to 3.2 | .17 | under the middle of the head | everything is big: head, eyes, cheeks |
| 7 to 10 | 3.5 to 4.1 | .16 | a little under the middle | the hero of most films |
| 14 to 17 | 4.8 to 5.3 | .145 | at the middle | long arms and legs, small body |
| 25 to 50 | 5.4 to 5.6 | .135 | at the middle | shape comes from build and nose |
| 65 and more | 5.2 down to 4.7 | .12 | at the middle | bent, large nose and ears, thin neck |

`person(age=...)` does all of this, with folds, bags and lines from about 40 on (`wrinkles=0..1`). Go past it on purpose, in one place only: `heads=3` for a comic, `eye=.19` for a baby animal, `nose_size=1.6` for a face one remembers. `height` may be anything: a mouse of .08 m and a giant of 40 m come out the same shape. At .08 m the camera has to stand close: `clip_start=.001`.

- **Eyes carry the film.** Between them there is room for about one more eye. The lid cuts the top of the iris, and the white is seen left and right, not above: white above means fright. Black pupil, a dark line along the upper lid, one clear highlight. That is the default. The highlight is your light: if no lamp stands in front of the face, the eyes are dead.
- **Brows are half of the acting.** Their color keeps away from the skin by itself, but hair can cover them: `fringe=False`, no `messy` or `curly` for somebody who has to act with the brows, `brow_thick=.034` for small pictures. Dark hair on dark skin needs a strong light from behind.
- **Asymmetry**: a face that is the same left and right is dead. Mouth and brows are a little crooked by themselves (`crooked=.2` for a rogue, `0` for a doll). Add one thing to the costume: a parting, a scarf, one lifted brow.
- **Colors**: two for the clothes and one small one that stands out near the face (`colors=(top, bottom, shoes, accent)`). In a cast every main character owns one color that nobody else and no wall has. Write `colors` yourself there: only ten sets are ready, and two characters soon wear the same. Skin and background must differ in brightness.
- **Rough beside smooth**: knit against skin, fur against a wet nose, rubber boots against wool. A character of one material looks like a toy.
- **Leave out**: a head, a coat and one odd thing are remembered. Five accessories are not.

## Words

**person**: `age height heads` · `head` round oval square heart long pear · `build` average thin slim stocky round strong barrel pear · `nose` button snub broad long hook bulb · `skin` porcelain fair peach olive tan brown deep ebony · `eyes` brown hazel green blue grey amber violet black ice gold · `hair` none bob long short messy curly afro slick sides bun ponytail pigtails mohawk · `hair_color` black dark brown chestnut ginger blond straw grey white blue pink teal red green · `beard` stubble mustache goatee beard · `mood` cheerful grumpy gentle worried proud tired sly neutral (the face at rest) · `top` tee tank shirt sweater hoodie vest coat raincoat dress · `bottom` trousers jeans shorts skirt · `shoes` bare sneakers boots · `hat` beanie cap · `glasses` round square gold · `scarf=True` or a color · `pattern="stripes"` · `freckles blush wrinkles lashes bust cheeks ears nose_size limbs feet hands`
**animal** (four legs): fox cat dog wolf bear rabbit mouse panda dragon. **creature** (two legs): the same and owl chick penguin monster. Also: `coat under marks` (colors), `horns`, `fluff`, `naked=True`, everything people wear: `creature("Bun", "rabbit", top="dress")`. An animal in one piece of clothing is somebody at once.
**robot**: `head` box ball dome tv · `body` barrel box egg · `color accent antennas=0..2 wear=0..1 eyes` · the eyes are lit discs on a black ball and turn only 20° to the side: for more, `look` with `head=1`
**face_on**: `at` height of the face 0 to 1, or a point · `size` · `look` direction · `limbs=True` arms with gloves and legs with shoes · `mood`. Lids, brows and mouth lie on the surface like a cartoon. `mood="grumpy"` on a teapot is the quickest laugh in this kit. The thing needs enough points to bend: a cube of 8 corners stays stiff, subdivide it first. Do not give it a thing that is animated already.
**All of them**: `style="film"`, `"clay"` (fingerprints), `"felt"`. Every color, also skin, hair, eyes, coat, is "#RRGGBB" or a word: red brick orange mustard yellow cream beige brown olive green moss mint teal turquoise sky blue navy violet lilac pink rose wine white silver grey charcoal black gold. `None` or `False` leaves a piece away. A wrong word is an error that lists the right ones, before anything is built.

## Realistic people

`character.person` is stylized: big eyes, clear shapes, for stories. Does the film want a grown person one could meet in the street, take `kit/real.py`. It is **optional**: it needs MPFB (MakeHuman for Blender), which may not be there.

```python
import real
missing = real.ready()                                     # "" is good, else a sentence that says what is missing, from where, how big, which license
walt = real.person("walt", age=71, gender="male", origin="european", hair="slick", hair_color="grey", beard="full", eyes="blue", clothes="overalls", shoes="boots", height=1.74, seed=12)
```
Something missing? Tell the person the sentence, ask, and use `character.person` until they have said yes. Never load it by yourself.

It gives back the same kind of armature: `check`, `pose`, `express`, every beat of acting.py, `pic.shot` and `pic.light` work, and both kinds act in one film. 4 to 6 seconds each. In cast/walt.py: `import real`, `def make(): return real.person("walt", ...)`.

- `age` 4 to 90 · `gender` female male or 0..1 · `origin` african asian european mixed, or `{"asian": .6, "european": .4}` · `height weight muscle proportions` · `character` 0..2: how far the face goes from the average. Three seeds are three faces.
- `hair` none bob fringe long side ponytail afro short crop sweep slick · `hair_color` as above · `beard` none beard full mustache · `eyes` brown hazel green blue grey ice sea deep · `clothes` shirt stripes jacket tee suit overalls blouse, `color` for the tee · `shoes` none loafers flats boots sneakers trainers heels.
- Good: face, skin, hands, grown people (looked at from 29 to 71). Weak: `short` looks like a cap (take crop, slick, sweep), `bob` and `fringe` cover one eye, cloth has painted folds and does not swing, a child looks like a small grown-up (take `character.person`), hair from very close.
- **Render them in Cycles**, 48 samples are enough; in EEVEE the edge of a shadow on the skin sparkles. Warm lamps at 3700 K, not 3000: skin turns orange quickly. Sorrow is `brow_sad=.75, frown=.55`, joy after sorrow `smile=.85, squint=.45, brow_sad=.25`.
- An invented face only. Never somebody who exists, also not "like" somebody.

## Judge the sheets

`sheet(who, path, what)` in one picture: `"turn"` four sides, `"faces"` 20 states, `"poses"` 10 poses, `"limits"` the extremes, or a list like `["sad", "cheer"]`. `names=["happy", "sad"]` picks faces, `width=640` is fast. It prints which picture is which, row by row. Pose, face and animation are the same afterwards.

- **turn**: Is the outline clear? Does the head read first? Does anything float, or poke through the cloth?
- **faces**: Look before you read the names. Can you tell sad from tired, furious from disgusted? If two look alike, the brows are hidden: by a fringe or a hat. A mustache hides the smile, a muzzle half of it: there lids, brows and head must say it.
- **poses**: One line runs through the body from the foot to the head. Hands beside the body, not in front of it.
- Then one large picture of the face, 1000 pixels, in the light of the film. Look for: teeth through the lip, hair in the eye, a grey or greenish skin, eyes without highlight. **That picture is what the person judges you by.**

If you would not want to look at this face for a minute, do not animate it. Change head, eyes and mood before anything else, a better light does not save it.

## Poses and faces by hand

```python
character.pose(mia, "think")                                   # stand wave think cheer sneak sad sit run crouch reach angry
character.pose(fox, "howl")                                    # on four legs: sit bow howl sniff trot stalk ashamed alarm
character.pose(mia, "sit", head=(10, -20, 6), hand_L=(.4, .5, .3), curl_L=0, keys=dict(smile=1), look=(-.5, .2), squash=.9)
character.pose(kai, "stand", hand_L=(0, .8, 0), palm_L=(-1, 0, 0), fingers_L=(-.3, -1, 0), curl_L=.55)   # holds out a cup
character.express(mia, smile=.8, squint=.4, brow_up_L=.6)      # without _L or _R both sides
```
Angles: forward, turn, tilt, the last two to its own left. Hands: outward, forward, up from the shoulder, in lengths of the arm, or `"chin"`. `palm_L` and `fingers_L` are directions: outward, y (forward is -1), up. `look`: to its left and up, -1 to 1. This sets a pose, it does not key it. For movement use acting.md.

| Feeling | Keys | The part people forget |
| --- | --- | --- |
| glad | smile 1, squint .45, brow_up .25 | the lower lid. Without squint a smile is a lie |
| laughing | smile 1, AA 1, squint .65, brow_up .45 | the head goes back, the shoulders up |
| sad | brow_sad 1, frown .8, squint .15 | the look goes down |
| afraid | brow_sad .8, lid_wide 1, EE .5 | the shoulders go up |
| furious | brow_down 1, squint .5, sneer .8, frown .7 | the head goes down, the eyes stay up |
| astonished | brow_up 1, lid_wide 1, OH .8 | nothing else moves for 8 frames |
| sly | smile .7, brow_up_L 1, squint .5 | only one side |

The keys: `blink squint brow_up brow_down brow_sad lid_wide` (each .L and .R), `smile frown mouth_wide mouth_narrow sneer cheek_puff jaw_side`, the mouths `AA EE IH OH OO MBP FV TH L SS`. The lids follow the eyes by themselves (`look_up`, `look_down`). Mix two feelings at most. Hidden corrections named `fix_` and `blink_arc` run by drivers: leave them alone.

## The skeleton

An own one, not Rigify. Measured side by side: 71 bones against 706, one pose .16 ms against 2.1 ms, elbows and knees equally calm, and no add-on to switch on. The controls stand in the bone collection "Controls": `hips chest head`, `ik_hand.L ik_foot.L` (they pull arm and leg behind them), `ik_elbow.L ik_knee.L` (where the joint points), `ctl_eyes` (where it looks), `ctl_fingers.L` (curl: turn x). Squash and stretch: scale `root`, or `squash=.8` in `pose`.

Every character carries what acting.py reads: `arm["astrid_roles"]` (role to bone), `arm["astrid_faces"]` (the mesh with the expressions), `arm["astrid_height"]`.

**A model from elsewhere** (the person's file, Mixamo, Rigify, a game):
```python
roles = character.adopt("Armature")        # finds hips, hands, feet, jaw ... by their names, adds IK where there is none, and the face keys it can find
print(roles, character.check("Armature"))  # missing one? put it into json in arm["astrid_roles"] by hand
```
It must look along -Y and stand on z = 0, in metres. Turn and scale it first, then apply both.

## Changing by hand

All of it is normal Blender: shape keys, vertex groups, materials with plain names, a subdivision modifier called Smooth. The person can sculpt, paint and pose it. **Building again throws sculpting and painting away**, so ask before you do.
Another material: `bpy.data.objects["Mia.raincoat"].data.materials[0]`. Something in the hand: parent it to the bone `hand.L`.

## Traps in Blender 5.3

- Hair, fur and feathers come from curves. In Cycles they are only drawn if they sit on a hair-curves object, not on a mesh with a node modifier.
- A material can not be given to a modifier input from Python any more. Put it into the node group.
- `material.use_nodes = True` warns, it is always on. Shape keys do not survive if you change the number of points.
- Foreign skeletons often turn their bones in quaternions: writing `rotation_euler` does nothing there. `pose()` works on them, by hand set `matrix_basis`.
- Fur looks grey and dull without light from behind. Always one light behind, from above.
- **Memory**: each character takes about 2.5 GB while rendering (two and a snow set 8 GB, twice that while `pic.check(film=True)` looks at several shots), a realistic person under 2 GB. All renders together get 60 % of what the computer has, and are ended above it. Use `blender -b` or `blend`, never several at once to save time.
- Skin, hair and fur from close: Cycles, 64 samples or more with the denoiser. Before you trust EEVEE with a film, look at the same frame in both.
- Never scale the mesh of a character. Scale the armature.
- Subdivision costs time in the window: `bpy.data.objects["Mia.body"].modifiers["Smooth"].show_viewport = False` while you animate.

## Never

- Show a character you have not looked at from close.
- Take the first seed because it works. Try three and choose.
- Copy a character of a film, a game or a brand, or the face of a real person who did not ask for it. Say it and offer one of your own in the same spirit.
- Fetch models, hair or add-ons without asking: say where from, how big, which license.
