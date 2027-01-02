# Acting: how somebody moves

Read this when a character has to do something: walk, wait, speak, lift, laugh, be afraid, hold somebody. `kit/acting.py` moves the body, you direct it. The characters come from `character.py`, camera and light from `picture.md`, a film of several shots from `film.md`.

```python
import sys; sys.path.insert(0, "/usr/share/astrid/skills/blender/kit"); import acting
beats = [
    (1,    "wait",     {"how": "rock", "frames": 46}),
    (50,   "look",     {"at": "Box", "how": "eyes"}),        # the eyes have it first
    (57,   "look",     {"at": "Box"}),                       # then the head
    (72,   "look",     {"at": "right", "how": "quick"}),     # does anybody see it?
    ("+8", "hesitate", {"toward": "Box"}),
    ("+0", "walk",     {"to": "Box", "mood": "sneaky*.4+happy*.6"}),
]
acting.play("Mia", beats, mood="bored", until=200)           # until: the last frame of the shot
acting.check("Mia")                                          # what is wrong, with frames
acting.strip("Mia", "/tmp/mia.png")                          # stick figures: poses and arcs, in a second
```

A performance is this list. To correct, change a line and call `play` again: it replaces its own keys and nothing else, in a second. Frame: a number, `"+8"` is 8 after the beat before has ended, `"=8"` is 8 after it has begun. Beats may overlap: a look during a walk, a face during a line.
Everything that has `astrid_roles` can act: two legs, four, or none. An armature from elsewhere (Mixamo, a game, Rigify) gets them with `character.adopt(arm)`; look at what it found.
If the person had animated the character before, that action is kept, and `acting.clear("Mia")` takes the performance off and puts theirs back, the last frame of the scene too: `play` makes the scene longer when the acting needs it.

## Before the first beat

Write three things per character and shot. If one is missing, the movement will be busy and mean nothing.

1. **What do they want here?** A thing one can see: the box, to get past, that he stays.
2. **What do they feel, and what do they show?** The best scenes have two different answers. Afraid, but plays the brave one: `mood="proud"`, and a `look` over the shoulder.
3. **What changes?** One change per shot. The body before it and after it must look different in a still picture.

Then the order of every reaction: **eyes, a thought, head, chest, hands, feet.** The thought is 6 to 12 frames in which nothing happens but a blink. Leave it out and the character is a puppet. This is the most important line on this page.

**One thing at a time.** Who walks, waves, talks and looks around does none of it. One beat leads, the others are quiet.

## Moods

A mood is posture, stance, step, tempo, breath, blinking and face in one: neutral, happy, sad, tired, proud, sneaky, scared, angry, shy, curious, bored, excited, calm, confident, child, heavy, old, drunk.
Mix them: `"old+happy"`, `"sad*.5+angry*.3"`. In a close picture take `*.6`, in a wide one the whole mood. Any number can be changed: `{"mood": "happy", "swing": 50, "step": .9}`; `acting.style("happy")` lists them.
A mood changes time, not only posture: to pick up the same toy takes 76 frames angry, 94 happy, 181 old. So give beats as `"+8"` and not as numbers, or a new mood breaks the order. `"tremble": .3` for cold, age, held back anger; scared has 1.

- The weight stands on one leg, and that is what makes a body look alive in a still. `stand` says how much of it (0 a soldier, 1 a bored teenager), `hip_drop` how far the hip of the free leg hangs, `stagger` how far the free foot stands before the other.
- A mood must be readable **without the face**: render the walk from the side and fill it black in your head. If two characters walk alike, give one a bit of `child`, `heavy` or `old` and another `seed`.
- Change the mood where the story turns: `("+0", "mood", {"mood": "happy"})`. A mood that stays the same for 8 seconds has become a mask.

## Beats

| For | Beats |
| --- | --- |
| going | `walk` (to, path, stop, face, mood, frames), `run`, `turn` (to: something, "left", "around"), `step` (fwd, left; `fwd=-1.5` backs away), `jump` (to, height), `sit` (on or height; hands: "rest", "knee", "belly"), `stand` |
| looking | `look` (at: object, character, "camera", point, "up_left", "behind", "hand.L"; how: "eyes", "quick", "slow"), `blink` |
| waiting | `wait` (how: "rock", "tap", "kick"), `idle`, `shift`, `think`, `hesitate` (toward) |
| speaking with the body | `nod`, `shake`, `shrug`, `point`, `wave`, `bow`, `dance` (beats, bpm), `hands` (on: hip, chin, mouth, head, back, "cross" ...) |
| reacting | `take`, `double_take`, `fright`, `laugh`, `cry`, `sigh`, `cheer` |
| things | `pick` (what, weight in kg), `put` (at), `give` and `receive`, `reach` |
| each other | `hug` (who), `reach` at a character: a hand on the shoulder |
| speech | `say` (text, sound, at) |
| state | `mood`, `face` ("happy", "doubt", ... or `{"brow_up.L": .6, "brow_sad": .5}`, without .L or .R it means both sides; `stay=True`) |
| your own | `pose`: `{"chest_pitch": 20, "hips_up": -.1, "squash": -.08, "hand_L": "chin", "face:smile": .5}` |
| four legs | `walk` with gait "walk", "trot", "gallop", "sneak"; `sit`, `stand`, `wag`; look, moods, reactions; `point` is a look with the whole body |
| no legs | `walk` hops, with squash and stretch, `sit` hops onto it; gait "glide" floats or rolls |

What each one takes: `grep -A1 '^def b_' /usr/share/astrid/skills/blender/kit/acting.py`. Most take `big=`: .5 for a close picture, 1 normal, 1.5 for a wide one.

- **Walk where?** `to` is an object, a character or a point, `stop` how many metres before it. Speed follows from legs and mood. Do not force `frames=` by more than a quarter, it looks like a film played too fast; take another mood or a shorter way. It goes straight, also through a bench: give it `path=[(x, y), ...]` round the furniture.
- **Ground.** Feet follow hills, snow and roads by themselves. Stairs and heaps are named: `play(..., ground=["Hill", "Stairs"])`; `ground=False` is flat. `jump` with `to="Crate"` lands on top and stands there from then on.
- **Lifting.** `weight` decides how: a cup goes in one hand, from a tenth of the own body it takes both, bends, tugs once in vain, comes up with the legs and leans back. It walks heavily for as long as it carries. A full hand goes on holding: gestures take the free one. The fingers close round the thing itself, a pencil or a ball; a flat sheet only lies on the palm, so show it from the thumb side.
- **Waiting is acting.** Every gap over 40 frames gets breath, glances and a shift of weight by itself, on four legs also ears and a tilt of the head, and that is only the least.
- **Sitting down tells the age.** With `mood="old"` or `"tired"` one hand feels for the seat, the other holds the knee, and the last bit is a fall. A `("+4", "sigh")` after it, and the knee needs no line of text.
- **Hands that rest stay.** A hand on the hip, the knee or the mouth stays there while somebody speaks; the other one gestures.
- **A shot begins in the middle.** Nobody sits down because the film starts. Put the first beat before frame 1 and tell `play` where the shot begins: `play("Otto", [(-90, "sit", {"on": "Bench"}), (10, "sigh"), ...], first=1)`.

## Two of them

- **Stage it first.** The line between the two runs across the picture, the camera stands square to it or up to 40 degrees round, never behind one of them. Seen along the line, the nearer one hides the hands, and with the hands the whole scene. Different heights of the heads are good: let one sit. What is handed over belongs in the hand nearer to the camera: `"hand": "L"` in `pick`.
- **One acts, the other listens.** Listening is a `look` at the speaker, one nod late, a blink at the end of the sentence, an answer in the face before the answer in words. It begins on the important word, not after the sentence.
- **Order of play.** Each `play` sees what the other has already done, at the right frame. So: the one who stays, the one who comes, then again the one who answers. Changes in one shift the looks of the other a little: when it is good, play the round twice more in this order, then it stands still.
- **Handing over.** `r = acting.play("Mia", [... ("+4", "give", {"to": "Otto"})])`, then `f = next(e["touch"] for e in r["events"] if e["do"] == "give")` is the frame at which the hands meet, and Otto gets `(f, "receive", {"what": "Cup", "from_": "Mia"})`: he takes it, draws it to himself, looks at it, and then at her. Let him look at the cup some 45 frames before, and at her 30 before. The present is not the thing, it is that look.
- **A switch, a knock, a doorbell.** `reach` writes the frame at which the hand arrives: `f = next(e["frame"] for e in r["events"] if e["do"] == "touch")`. There the lamp goes on and the click sounds, not at a frame you guess.
- **Hug.** `("+4", "hug", {"who": "Otto"})` walks up and holds. The frame is in the event `"hug"`; the answer begins about 6 frames before it. Before it, `("...", "take", {"big": .4})` for one who did not expect it. No answer at all is also a scene.
- `check` both, and look through the camera at whether arms and heads pass through each other. It measures each one only against itself.

## Timing at 24 frames a second

`play` follows the frame rate of the scene; the numbers mean 24.

| What | Frames |
| --- | --- |
| blink | 2 down, 1 shut, 3 up. Every 2 to 6 s, more when nervous, almost none when staring |
| jump of the eyes | 1 to 2, never slower. The head follows 2 to 3 later |
| glance | 8 to 14. Under 6 nobody sees at what |
| turn of the head | 8 quick, 12 normal, 20 thinking |
| thought between two actions | 6 to 12. Decision: 16 to 30 |
| wind up before an action | 4 to 8, the faster the action the longer. Jump: 10 |
| hit, catch, fright | 2 to 4 |
| settle after it | 8 to 14 |
| pose one should read | 12 at least, 18 in a wide picture |
| walk, one step | 9 angry, 12 normal, 17 sad or tired |
| run, one step | 7 to 8 |
| pause before the funny thing | 10 to 16 of nothing, then the thing in 4, then 12 to 20 of stillness |
| a hug | 40 at least. Under 30 it is a greeting |

- **Contrast makes timing.** Three beats of the same length are a machine. Long, long, short.
- **Look away before the hard word**, down for shame, up and aside to remember. Look back on it.
- **Silhouette.** Hands beside the body, not before it; air between arm and trunk; the nose or the look past the outline of the face. Turn the character, or move the camera.
- **No twins.** Both arms in the same pose at the same time look like a doll, except for cheering, lifting and begging. The beats shift them by 2 frames; in your own `pose` do it yourself.
- **Too small** is the usual mistake in wide shots, too much in close ones. In a close-up only eyes, brows and breath act.

## Speech

```python
(20, "say", {"text": "I *told* you... the moon belongs to everybody!", "at": "Otto", "sound": "/path/line.wav"})
```

- With `sound` the mouth follows the recording, and the text says which sounds to look for. It must be exactly what is spoken. Without it the line takes the time a calm voice would, `rate=1.2` is faster.
- `*word*` or CAPITALS is the word that carries the sentence: brows up, nod, hand. **One per sentence**, and never the last one by habit. Commas and dots are pauses, "..." is a long one: only write one where the voice makes one.
- Mouth, brows and hands say the same thing three times. For quiet people and close-ups `gestures=.3`.
- English spelling, roughly German. If a word looks wrong, write it as it sounds ("kwik"). If a program knows the times of the words: `words=[("I", .02, .15), ...]`.
- `film.py` gives the lines to `say` by itself when they are in film.json.

## The way to a good shot

1. **Blocking**: `play(..., keys="blocking")`. Only the main poses, held. Look at 4 to 6 of them with `blend look a.png --sheet 6`. Can one understand the story from the still pictures? If not, no movement will save it.
2. `keys="smooth"`, `check`, `strip`. The dots behind a hand should lie on a soft curve, wide where it is fast.
3. **Look at the film in pictures**, 12 for the whole shot, then every second frame of the fast part. In this order: eyes, silhouette, weight, hands, feet.
4. **Then ask what gives it away.** Is a pose the same in three pictures in a row? Do the hips stay level? Do both feet stand side by side? Do all actions take the same time? Does the head keep one angle for the whole shot? Does it look at nothing? Each yes is a line to change.
5. Take away. Which beat could go without anybody missing it? It goes.
6. Correct one place by hand with a layer, not by turning keys in 60 channels:
   `acting.layer("Mia", [(30, "head", {}), (38, "head", {"tilt": 9}), (60, "head", {})])`. It lies on top, survives every new `play`, and `layer("Mia", [])` takes it away.

`keys="twos"` gives a new pose every second frame, like drawn or stop-motion film. Then keep the camera on ones, and do not use motion blur.

`check()` measures feet that slide, jumps of one frame, feet or face in the floor, hands inside the body, arms like mirrors, dead holds, eyes that neither move nor blink, limbs pulled long and lost balance. It must be clean, or you know why not. It cannot tell you whether it is boring. A jump of a hand in a `take` or `double_take` is its snap; a knee or an elbow that jumps is always a fault. A forearm at the edge of a wide coat for a few frames is often only the cloth: look from the camera.

## Four legs

Walk: one foot after the other, hind before fore on the same side. Trot: diagonal pairs, the back stays level, an animal that knows where it goes. Gallop: gathers and stretches, all feet in the air once. Tail and ears are the face: up is happy, back and low is afraid, `wag` for joy. A mood sets them.

## Hair, ears, tails, cloth

Bones named hair, ear, tail, scarf, cape, skirt and so on swing by themselves. `springs={"scarf": {"hertz": 1.2, "damp": .25, "weight": .3}}`: fewer hertz is longer and heavier, less damp swings on. `springs=False` turns it off. Real cloth simulation only where somebody looks at it for a second or longer.

## Recorded movement

`("+0", "mocap", {"file": "walk.bvh", "from_": 1.2, "to": 4})` puts a .bvh on this character, whatever its size, and holds the standing feet still. Eyes, face, speech and hands of other beats lie on top: recordings have none, and that is why they look dead. Take weight and rhythm from it, then exaggerate with a layer. Files must come from the person or be allowed by them; nothing is delivered with it.

## What goes wrong

- **The camera looks at an empty place.** The root bone stays where it was, hips, feet and hands travel. A camera or light follows the bone in the role "head" or "hips", never the object. `picture.shot()` does that.
- **`"at": "camera"`** needs a camera. Acting comes before the camera, so it says so and looks straight ahead: play once more after `shot()`. The same when something was moved that somebody looks at.
- **"misses its goal by up to 9 cm"**: the thing is too far, too low, or behind something. Nearer with `stop=`, or let it walk. Never ignore it, one sees a hand in the air.
- **A prop is somewhere else after a new play**: do not move it by hand in between, `play` puts it back to where the performance found it. Move it before the first play, or name another place in `put`.
- **The end freezes.** `until=` is earlier than the last beat. Look at `r["end"]` after `play`, a hug or a walk to somebody takes longer than one thinks.
- **Keys by hand vanish** at the next `play`. Use `layer`, or stop calling `play`.
- **Old animation code**: in Blender 5 an action has slots, `action.fcurves` is gone. `anim_utils.action_get_channelbag_for_slot(action, slot).fcurves` has them. Shape keys have their own action, on the `shape_keys` data block.
- **Drivers and constraints** of a character read one frame late in a script: `scene.frame_set(f)`, then read `obj.evaluated_get(depsgraph)`, not `obj`.
- **Subsurf, hair and fur** make every frame slow while you act. Hide them in the viewport (`modifier.show_viewport`, the hair object's `hide_viewport`) and look at the acting in Solid. Pupils are only seen with materials: check the eyes in EEVEE.
