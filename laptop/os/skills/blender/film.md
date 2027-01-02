# From an idea to a finished film

Read this when the person wants a story, a scene with more than one shot, a short film or a music video. For one single shot SKILL.md is enough. The others: characters.md (who), acting.md (how they move), picture.md (camera, light, color).

**A shot without somebody who acts is lighter as a page** (skill `film`): `{ "id": "040", "page": "pages/title.html", "seconds": 3 }`. It stands in film.json like all others, with "from" for the second where it begins, and gets its sounds from `f.cue` in the page.

You direct. Two tools do the work: `kit/cut` in your shell (plan, render, sheets, sound, cut) and `kit/film.py` inside Blender (it builds each shot, you never call it yourself).
**Always write the whole path, `cut` alone is another program**: `/usr/share/astrid/skills/blender/kit/cut plan ~/Astrid/NAME`. Below it says `cut` for short. Without arguments it shows its help.

## The way, in ten steps

| Step | You do | Then look |
| --- | --- | --- |
| 1 | `cut new ~/Astrid/NAME "Title"`, write the story into film.json | `cut plan DIR`: the plan as a table, and what is odd about it |
| 2 | Show the person plan.html (`desk start firefox --new-window ...`), say the idea in two sentences, **go on unless they object** | |
| 3 | `cut make DIR animatic`: every shot with stand-ins, about 2 s a shot. They stand and slide, they cannot act | `cut sheet DIR animatic --each 5` |
| 4 | `cut film DIR`: the animatic with rough sound and music | `cut check DIR`. Too long? Unclear? Now is the time, everything after this costs hours |
| 5 | cast/NAME.py, sets/NAME.py. Do it soon: with the real characters the animatic still takes only .1 to .2 s a frame, and the script of a shot needs them | `cut make DIR light`, the sheet |
| 6 | shots/ID.py, or "act" in film.json: the main poses first | `cut make DIR animatic`, `cut sheet DIR animatic --shot 030 --each 24` |
| 7 | the movement between the poses, face, what comes after | the same, `--from 1.2 --to 1.9` for the fast parts |
| 8 | look.py: light and color for all shots | `cut make DIR light`: three frames a shot in final quality. Read the color strip too |
| 9 | `cut make DIR final`. It says how long, goes on by itself, also overnight | `cut status DIR`, the sheet |
| 10 | `cut film DIR`, `cut film DIR --upright` | `cut check DIR`, sheets/sound.png, then show it |

Never skip 4. A story that does not work with eggs that have a nose does not work with fur either.

## The story: one idea

- **One sentence** (logline): WHO wants WHAT, but THIS is in the way, so in the end SOMETHING ELSE happens. If you need "and then", it is two films. Offer the person one idea, not three; keep a wish of theirs that is odd, that is where the charm is.
- **Want, obstacle, turn, button.** The want has to be a thing one can see (reach the star, get the last biscuit), the feeling is behind it. The obstacle fights back, three times at most: the first try is reasonable, the second harder, the third goes wrong. The turn comes from who the character is, not from luck. The button is one last small picture after the end that turns the meaning once more: a laugh or a lump in the throat.
- **Two characters, one place, one light** for less than a minute. Every further character or set costs as much as ten seconds of film.
- **No words, if it works without.** Wishes are looks: she looks, we see at what, she looks again. Mute the film in your head: if one no longer understands it, a picture is missing, not a sentence.
- **Ends decide.** Write the last shot first. Then plant what it needs early, where nobody notices: the hat that is too long, the empty chair.

**From the sentence to the shots.** Fill in five lines before film.json, each of them something one SEES: 1. the first picture, and what is different today; 2. the look or the hand that shows the want; 3. what stops it, and what it costs; 4. the turn: who decides something, and how does the face change; 5. the last picture: the first one, with one thing different. Each line is one shot, only 3 may be two or three. Then ask of each cut: what does the next picture tell that this one cannot? No answer: no cut. A feeling asks for close, a place, a joke or being alone for wide, an action for full.

| Where in the film | What happens | For 20 s | For 60 s |
| --- | --- | --- | --- |
| 0 to 15 % | who, where, and something is different today. A question in the first 3 seconds | 3 s | 9 s |
| 15 to 25 % | the want | 3 s | 6 s |
| 25 to 55 % | tries, each one bigger | 4 s | 20 s |
| 55 to 70 % | the lowest point. It gets quiet, the longest look | 3 s | 9 s |
| 70 to 80 % | the turn | 3 s | 6 s |
| 80 to 100 % | what became of it, the button, and 1 s to breathe | 5 s | 10 s |

## Shots and seconds

- **How many**: 20 s are 4 to 6 shots, 60 s are 12 to 18, 3 minutes 35 to 50. On average 3 to 5 s. Uneven is good: the turn gets twice the average, tries get shorter each time.
- **How short**: a new picture needs 1 s to be recognized, a detail .8 s, a face with a change of feeling 2.5 s, a wide picture with something to discover 4 s. A shot over 8 s needs something new every 3 s.
- **Every shot has one "why"**: what one knows or feels after it. Two of the same kind: take one out. The first cut is always too long; take out 10 to 20 % with "trim".
- **Sizes tell**: distance and wide: where, alone. full: what the body does, jokes, falls. medium: two people, hands. close: what somebody feels. detail: look at this. The jump in size at a cut is at least two steps, or 30 degrees around, better both. The closest picture belongs to the turn.
- **Same side**: draw a line between two characters, or along the way somebody goes, and keep the camera on one side of it. Who runs to the right runs to the right in the next shot.
- **The eye stays where it is**: what matters after the cut is where it was before, within a third of the width. `cut check` measures it.
- **Cut on movement**: begin it 8 frames before the end of one shot and let the next go on with it: in 96 frames `(88, 'stand', {})`, in the next shot `(-60, 'sit', {}), (-8, 'stand', {})`, from another size. Or cut on a look: her eyes move, 6 frames, cut to what she sees. Only a blow, a joke or a jump in time cuts between two stillnesses.
- **A shot begins in the middle of life.** What was before the cut gets negative frames: who sat in the last shot has `(-60, 'sit', {})` as the first beat. Without it everybody stands at frame 1 and sits down again after every cut.
- **Hold.** Three moments get time in which nobody does anything: before the turn (1 to 2 s, only breath and eyes), after the joke (12 to 20 frames), on the last picture (1 s). Write them into "seconds" of the shot, or the first trim takes them away. A hold is alive: `idle`, one blink, snow or hair that moves.
- **The camera stands where somebody looks to**: she looks to the left of the picture, so it is on that side of her and we see both eyes. `cut check` warns when a close shot shows the back of a head.
- **First and last shot from the same place** is the simplest way to show that something has changed.

Funny: set it up slowly, 10 to 16 frames of nothing before it happens, 4 to 6 frames for the fall itself, then **12 to 20 frames of stillness**, one blink, then the reaction. The joke is in the stillness. A wide shot without a cut is funnier than three clever ones. Wince with him, never at him.
Sad: longer than you dare. 1.5 to 2.5 s on a face that nearly does not move, no cut, no music for the first second, the eyes go down before the head does. Then one small kindness. One does not cry over misery, one cries when somebody is good.

## A model: "Stay", 21 seconds, five shots, no word

| Shot | Seconds | Size | One sees | Why | One hears |
| --- | --- | --- | --- | --- | --- |
| 010 | 3.8 | wide | Night. A gnome looks up. One star trembles, falls, lands beside him | who, where, what is different | crickets, music that asks; whoosh, thud, and the music stops |
| 020 | 3.2 | medium | The star is cold and afraid. It looks up to where it was. So does he | the want: it has to go home | whimper, a low "hm" |
| 030 | 3.9 | full | He holds it up and jumps. Higher. Lands on his bottom, the hat over his eyes | the obstacle, and that he gives all he has | sneaking music, effort, the fall, then nothing |
| 040 | 3.5 | close | Its light nearly goes out. He holds it to his cheek. It gets warm | the turn: not strength, tenderness | the first soft notes |
| 050 | 6.7 | wide, as 010 | It flies home. He waves, is alone, looks down. Then it comes back and sits on his hat. Title | the button: home is where one is wanted | last chord on the arrival, silence, a chime, a giggle |

Why it works: one can see the want (up there), the first and the last picture are the same place, and the hat that was too long all the time has its use at the end. One warm light in a blue night leads the eye through every cut, and shows the feeling of the star without a word.

A second one, "Boo", for a joke with a heart. A small monster creeps up on a girl with a lantern (wide), practices his claws (close), roars (full). She looks at him and smiles. He is crushed (close, the longest look). She understands (close: first sorry, then an idea), jumps up, screams and runs. He stands quite still, looks at us, and marches off, proud; behind the tree she peeks out and smiles (wide). The want is his, the turn is hers, and he never finds out.

A third one, "Good night", 25 seconds, seven shots, a realistic person and a robot. An old mechanic turns the last screw in a small robot (wide). Its eyes flicker and go out (detail). He holds his breath, and hope leaves his face (close, the music thins out). He lays a hand on its head, as on that of a child, and switches off the lamp (medium: the picture goes blue). He walks past us into the dark. Nothing. Then two eyes light up, and small steps go to the lamp: click (wide, 5.7 s, no cut). Warm light falls on his back at the gate, he turns round (close). The robot waves, and switches the lamp off itself (full, title). One lamp is the whole story: who switches it says how things stand. The realistic one has the feeling, the simple one the charm.

## Color and light as a story

Before step 5 write for each shot in "light" one word for the light and one or two colors: "blue night, one warm point #1d3357 #ffb25a". The plan shows them, and look.py reads them as `s.data['light']`. Begin cool or pale if it is to end warm. Let one color belong to the want (warm gold for the star) and appear nowhere else. The lowest point is the darkest, the turn the most saturated or brightest. `cut sheet` makes a strip of the average colors, each shot as wide as it is long: one should see the story in it. All one gray-blue means there is none.

## film.json

It is the only source. Everything else is made from it and can be thrown away, except cast, sets, shots, look.py, and sound you were given.

| For the film | |
| --- | --- |
| title, logline, look | words for the plan |
| fps 24, size [1920, 1080] | [1920, 804] is the wide cinema format, [1080, 1920] upright from the start. Small while you try: [1280, 720] |
| cast | {"pip": {"height": .8, "voice": {"pitch": 430, "size": .5}}}. Things that move are cast too. The file is cast/pip.py or .blend, or "file". None yet: a stand-in of that height, in "color" |
| sets | {"hill": {"bed": "night", "ground": "grass", "space": "outside"}}. ground makes the steps by itself. space: outside room big hall cave. "link": true for heavy sets nobody changes |
| key "D", motif, music, speak | see Sound |
| final | {"engine": "cycles", "samples": 64, "twos": false}. Left out: what the .blend says |
| end "black 24", poster "050@4.9", font, grain 3, subtitles "burn" | |

| For a shot | |
| --- | --- |
| id | "010", "020": room for one in between |
| set, seconds, size | size: distance wide full medium close detail. In `pic.shot` of picture.md the same are called XWS EWS WS MS CU ECU |
| see, why, light | for the plan: what one sees, what one knows after it, the colors |
| cast | {"pip": {"at": [0,0,0], "turn": 30, "to": [1,0,0]}}. turn 0 looks along -Y at the camera, plus is to its left. "face": "star" instead of turn. "is": "pip" for a twin. "act": [[1, "walk", {"to": [1,0,0]}], ["+6", "take", {}]], "mood": "sad" are the beats of acting.md, in **frames from 1**, "+6" after the one before; names of the cast work in them. Without "act" and script a finished character breathes, blinks and looks about |
| camera | {"around": 25, "above": 4, "lens": 50, "place": "left", "to": {"push": .1}} frames the one in "on" by size: around in degrees from its front, "to" is where it goes. "follow": true goes along. Or by hand: {"at": [..], "look": [..] or "pip:head"}. "span": .5 shows half a metre. fstop 2.8 blurs, "focus": "pip:head" |
| join | how it begins: "cut", "dissolve 12" (time passes), "black 24" (a chapter), "white 10" (a memory, a blow). 95 of 100 are cuts |
| trim [6, 3] | leaves out frames at the beginning and the end. **Costs no rendering**, like join, sound, text, bed, lead, tail, crop and all music: try these freely |
| sound, lines, bed, lead, tail | see Sound |
| text | [{"text": "Stay", "at": 4.9, "seconds": 1.7, "x": .7, "y": .4, "size": .19}] over the picture |
| card | {"text": "Stay", "under": "a film by ...", "paper": "#0c0d12", "ink": "#f4ecdd"} instead of a set: a title of its own. Ask before you put a name in it |
| crop | for the upright version: .4 (the middle), "pip" or "fit". By itself it takes in everybody in the shot, on a blurred ground if they stand far apart, and in a close shot the face of the one in "on". For a film that is meant for the phone take size [1080, 1920] from the start |

## The files you write

```python
# cast/mia.py: builds her at the origin, once. The same Mia is in every shot. sets/hill.py works alike (+Y is the far side, with S.world and lamps)
import character
def make(): return character.person("mia", age=8, hair="bob", top="hoodie")
```
```python
# shots/030.py: what film.json cannot say. Times in seconds from the beginning of the shot
import acting
def make(s):
    mia, star = s.cast['mia'], s.cast['star']                     # objects, already standing where film.json put them
    acting.play(mia, [(1, 'idle', {'frames': 20}), ('+0', 'take', {'at': star})], mood='curious')
    s.key(star, 'location', (0, (0, 0, 3)), (1.2, (0, -1, .1), 'into'), (1.4, (0, -1, .3), 'out'), (1.6, (0, -1, .1), 'into'))
    s.cue('thud', 1.2, star, size=.3, hit=True)                   # hit: the music tries to meet it
    s.camera({'size': 'full', 'on': 'mia', 'around': 30}, {'t': 1.0}, {'t': 2.5, 'size': 'close', 'how': 'both'})
```
```python
# look.py: runs last in every shot. One grade for all, the light by who the shot is about
import picture as pic
def make(s):
    mia, star = s.cast['mia'], s.cast.get('star'); cam = s.scene.camera; s.scene.frame_set(s.f(s.seconds / 2))      # where they are in the middle of the shot
    pic.light('lamp', star if s.id == '040' else mia, cam, side='left')
    pic.look('film'); s.scene.render.use_motion_blur = s.id in ('030',)      # 1 s more a frame: only where something is fast
```
**One key per shot.** Lamps light everybody: a second `pic.light` for the second character doubles the light on the first and burns the face out. Give it `key=None`, so that it only draws edges, unless the two stand far apart. Fur sparkles white in a hard rim: `kick=None, rim=(.5, "#cddcf8", .4, -138, 40)`. A set is `pic.place(...)` and `pic.sky(...)` of picture.md plus the three things the story needs, made by you.
Ways in `s.key`: smooth both out into over bounce linear hold. Also `s.f(seconds)` gives the frame, `s.place('mia', 'head')` where it is now, `s.camera()` without words the camera of film.json once more, after you moved somebody, `s.focus('mia', 'head', 2.8)`, `s.parts['mia']` its collection, `s.set`. Helpers for all shots go into cast/_NAME.py (`from cast._NAME import *`): a change there renders all shots anew, a change in shots/030.py only that one.

A light that acts (a star, a candle, a phone) is the cheapest drama there is: key its strength with the feeling. If it stands where it does not reach the face, cheat: move the lamp, not the thing.

## Rendering

- Stages: `animatic` (Workbench, 640 wide, every second frame, the color of the things and no light), `anim` (EEVEE, 960), `light` (3 frames a shot, which final uses later), `final`. Frames are files in frames/STAGE/ID/, never only a video. Stopped, crashed, switched off: the same command goes on where it was.
- Only what changed is rendered. `cut make DIR final 030` for one shot, `--minutes 420` until the morning, `cut stop DIR`. The version before stays in ID.before to compare.
- `cut status DIR` after `light` knows how long final takes if nobody else renders, and a minute into final at the pace it really has. EEVEE at 960x540, two characters, one in fur, snow and trees: 1.2 s a frame in a wide shot, 1.7 in a close one, and 10 to 35 s for the first frame of each shot. Cycles in 1920x1080 with 48 samples, a realistic man and a robot in a workshop: 9 to 15 s a frame, 25 seconds of film in about 1 h 45 min. Say it to the person before you begin. Over an hour: propose the night, and `powerprofilesctl` or the card for power.
- **One render at a time, on whatever chip.** Films and `blend render` take turns by themselves (a film lets the others in every 2 minutes, status says "it waits for its turn"), and all renders together may use 60 % of the memory: above it Blender ends, not the desktop, and status says so. If you must run Blender without a window yourself, `blender -b ...` is the right command: it has the same limit and waits for its turn when it renders. Never `/usr/bin/blender`, that goes round both, and four at once have already ended the desktop of the person with all that was open.
- One shot fails, the others go on. status names the file and the line, and passes on what acting did not understand ("? 040: ..."). "Nothing new for ..." means the driver may hang (`nvidia-smi` does not answer either). Then mostly only a restart helps: ask the person, never do it yourself. The frames are safe.
- In shots of size wide and distance hair casts no shadow in EEVEE: nobody sees it, and it makes the frame three times as fast.
- The .blend of each shot is blend/ID.blend. When the person changes and saves one, it stays as it is and the script no longer touches it; the steps are read out of it anew. `--again` builds it anew and keeps their version as blend/ID.by-hand-1.blend: ask before, and say where it is.

## Sound is half the film

`cut film` makes all of it. You cannot hear it: look at sheets/sound.png (the layers, the cuts, the names) and the numbers of `cut check`, and tell the person that you judged by eye.

- **Steps** come by themselves in the frame in which heel or toes touch, louder and lower with weight. ground: wood stone grass snow gravel carpet metal water. In shots/ID.py `s.walk('pip', 'snow', db=6)` makes one of them louder.
- **Things**, `s.cue(...)` or "sound": [{"do": "thud", "at": 1.2, "where": "pip", "db": -3}]. "at" is the loudest moment, exactly on the contact frame, never before it. step whoosh thud pop boing sparkle chime click rustle creak splash drip beat rise boom crack. size .2 is a cup, 1 a person, 5 a car; matter: wood metal glass stone plastic soft. "file": "sound/door.wav" takes a real one, and a real one is better.
- **Voices without words**: oh ooh ah aww hm no yay gasp sigh yawn effort whimper giggle laugh mutter scream roar growl snore. They follow the height of who makes them. One every 3 to 4 seconds; in the sad part one. Another `s.cue` in a shot renders no picture again.
- **Places** (bed): room wind forest night rain sea city hum fire space, or a file. The film is never quite silent. "lead": .8 lets the place of the next shot begin before its picture (J cut), "tail": .6 lets it go on after (L cut): change places like this. The sound of a cue with "at": -.4 comes before its picture.
- **Music**: "music": [{"mood": "night", "from": 0, "to": "030"}, {"mood": "tender", "from": "040@1.4", "land": "050@1.5", "to": "050@2.4"}]. Moods: night wonder tender warm sad playful sneaky tense chase. The last chord falls on "land" (left out: .6 s before "to", for the last piece 2.5 s; at "to" the music is gone), the cuts fall on beats, and each cut brings a new chord. The last piece comes home, the ones before end on a question. All share one theme, so that it can come back changed: "motif": [[4, 1.5], [2, .5], [0, 2]] (step of the scale, beats). "file" for the person's own.
- **Take music away**: stop it half a second before the fall or the lowest point, wait 1 to 3 s, and let it begin on the turn. Under a joke none.
- **Speech**: "lines": [{"who": "mia", "at": .5, "text": "I *told* you."}]. A character of characters.md moves mouth, brows and head to it by itself, strongest on the word between stars; in shots/ID.py you write the beat "say" yourself. A recording of the person as sound/lines/030-1.wav (first line of shot 030) is best, the mouth follows it; else the program in "speak": ["espeak-ng", "-s", "150", "-w", "{out}", "--", "{text}"] says it (a tin voice, good for robots and for the timing; a better program is set in the same way, but `piper` from the packages is for mice, not for voices); "voice": "mutter" makes gibberish with that melody, and the mouth moves to it; else silence and a subtitle. Subtitles are written as .srt and .vtt, burnt in with "subtitles": "burn" and always in the upright version. 2.6 words a second, and .3 s before each answer. Do not imitate the voice of a real person.
- Everything ends at -16 LUFS with nothing above -1.5 dB. All sounds have a fitting loudness already: "db" only for what the story wants louder or softer. Under speech the music goes down by 9 dB, under steps and things by 4. `cut check` names what one hardly hears.

## Longer than a minute

- One finished minute is 1440 frames, 15 shots, and with 5 s a frame 2 hours of rendering. Your own work is more than that: say what a film of 3 minutes costs before you begin, and propose 40 seconds first.
- Write scenes of 20 to 40 s, each with its own want and turn, and finish one before the next. The plan of all scenes stays on one page.
- **Use again**: three sets from two sides each are six places. Walks, idles, blinks from acting.py. One crowd figure in four colors. One look.py for all, which tells day from night by `s.data['light']`.
- **On twos**: "twos": true renders every second frame, half the time. It suits figures of clay, paper and wool. Not with a moving camera or fast flights: those need every frame.
- Too expensive? Cut in this order: whole shots, a character, a set, camera moves, size (1280 x 720 is fine on a phone), samples. Never the turn, never the sound.
- Render the animatic for all, then the two hardest shots to the end. If those are good, the rest will be.

## Before you show it

1. `cut check DIR`: length, loudness, sounds nobody hears, frozen pictures, flat or dark shots, jumps of the eye, changes of side, somebody cut by the edge. Remarks, not laws: know why, if you leave one.
2. `cut sheet DIR` as if you saw it for the first time: does one understand it without the words? Is every shot worth a picture on the wall?
3. For each fast part `--shot ID --from --to --each 12`: feet that slide, hands inside bodies, eyes that look past.
4. Change the worst thing, not the easiest. Then the next. Three rounds are normal.
5. Show out/NAME.mp4 (H.264 and AAC, plays in Firefox and on phones; out/NAME.jpg is the poster), say what is still weak in one sentence, and ask one question. Never publish or send it unless asked.

## Traps

- A shot is built from an empty file. What a set changes in the scene (color management, compositor, engine) does not come along, only its collection, world and lamps. Such things belong into look.py.
- Changing cast/ or sets/ renders every shot anew that uses it. Get them right in `light` before `final`. A newer kit alone changes nothing; `--again` if you want it.
- The first key counts for the way that begins there: `s.key` takes the way at the later one and sets it right.
- Seconds count from 0, frames from 1: 1.0 s is frame 25.
- Sorrow is `{'brow_sad': .75, 'frown': .55}` with the head down and a slow blink. More than that is a mask, and a beard hides the mouth anyway.
- In a close shot the feet come first, then the face: a smile that begins in the last step of a turn is not seen. Begin the turn in the shot before or on its first frame, and let the smile wait until the head stands still.
- A character has to be readable in the warm and in the cold light of the film: brown fur in a blue night is black, violet and mustard hold in both. Look at `light` before you fall in love with a color.
- A big round light in the middle of the pupil looks blind. `eye=.2` in `pic.light`, and look at a close shot in full size.
- Shape keys made in Python can begin at 1. Set `.value = 0`, or all expressions show at once.
- Thousands of small glowing things (stars) slow Cycles down: `material.cycles.emission_sampling = 'NONE'`.
- Bright and saturated turns white in AgX. For a glowing thing with a face stay at strength 1 to 1.5, take a deeper orange than you want to see, and let the bloom do the rest.
- With the film in the browser on a laptop, dark shots are darker: bright parts under 25 % in `cut check` are lost on a phone.
