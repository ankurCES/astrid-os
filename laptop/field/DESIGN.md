# The field: one design

Phase 2 of Astrid OS. A fork of niri whose window layout is ours: designed on v26.04, moved to v26.12 on December 30, 2026.

- Paths without a leading folder are relative to niri's source (commit 916ab0ab, tag v26.12; the line numbers in this text are those of v26.04, commit 8ed0da44) with our part in it, which is not in the repository: [the README](README.md) says how to put it into `laptop/out/field/niri`. Our own files stand in `laptop/field/src`. `layout/`, `input/`, `handlers/` and so on stand in its `src/`. `os/` means `laptop/os/`.
- Sizes are logical pixels unless "px" is written. "Thing" = a program's window or a piece. "Flare" = one niri workspace. "Real" input comes from a device, not from Astrid.
- **[A]** = assumption about Smithay's inside, written without its source. The source is in `vendor/smithay` of `vendor.tar.xz`, which `build.sh` fetches into `laptop/out/field/dl`; whoever builds a part checks its [A] there.
- Nothing was built or run on a screen for this text. Speeds and memory are arithmetic. Package 1 starts with the first real measurement.

**The idea.** The field is niri's floating space plus an arranger of ours. niri keeps the windows, dialogs, fullscreen, screen sharing and input.
We decide three things for each window: place, drawn size, and whether it takes input. Every thing has a fixed home in a column left or right. One thing is in the middle at full size.
A resting program keeps its size and is only drawn smaller, so a plain swap waits for no program. Only a pair, "wide" and another screen give a program a new size.

| Question | Decision | Why |
| --- | --- | --- |
| Which niri part carries it? | the floating space | `Workspace::refresh` runs for every workspace (layout/mod.rs:4895-4897) before drawing, and floating sends sizes at its end (layout/floating.rs:1165-1210). A space of our own must answer about 94 functions |
| Exchange places, or fixed homes? | fixed homes | "It is where it was" is how you find things. Super+1..9 and restoring need it |
| New size at rest, or only drawn smaller? | drawn smaller | Resizing makes two programs re-wrap on every swap, and the swap waits for the slower one |
| Tell a resting program a smaller scale? | no | A terminal computes other cells and re-wraps; all X11 programs are one client [A]. In reserve, 6.5 |
| Sharp and fast when small? | a kept picture at half size, niri's `OffscreenBuffer` | no new shader |
| Pointer during the glide? | nothing for 250 ms, then real input | a double click on a resting thing must not press a button in it |
| Flares from afar | a grid in reading order, computed from niri's index | nothing to store, no holes, and "next" is always the one to the right |

---

## 1. What the person sees and does

One ground, dark or light (`field { gold; line; rim; soft; shade }` in the settings, read again at once when they change). One thing in the middle. The rest of the Flare stands left and right, smaller and alive, 12% darker. Thin outlines mark empty homes.
The top 56 px stay free for the islands of the shell (`field { top 56 }`). Things have round edges, and a thin light line goes around the one with the keyboard. No title bars, no bar across the screen, no dock.

| Action | Key | Mouse | Touchpad | IPC (`Field` = our one new action) |
| --- | --- | --- | --- | --- |
| Bring a thing into the middle | Super+1..9 (its number) | click it | tap it | `FocusWindow{id}` (exists) |
| The one used before | Super+Tab, with Shift the other way | click it | tap it | `Field tab`, `tab-back` |
| Into the left, right column; up, down in a column | Super+arrows | click | tap | `Field left`, `right`, `up`, `down` |
| Second thing beside; undo | Super+Enter | Super+middle click on it | Super+3-finger click | `Field pair` (id optional) |
| Whole width; undo | Super+F | Super+middle click on the single middle | same | `Field wide` |
| Fullscreen | Super+Shift+F | the program's own button | same | `FullscreenWindow` (exists) |
| Close | Super+W | Super+right button, held 0.5 s | Super+2-finger press, held 0.5 s | `CloseWindow` (exists) |
| Exchange two homes | Super+Shift+arrows | Super+drag onto it | Super+drag | `Field home` with `left:2` |
| Push a dialog aside | Super+Shift+arrows, 48 at a time | drag its header, or Super+drag | same | `Field home` with `x,y` |
| Read it while it rests | Super+R | in the Line | in the Line | `Field read` |
| Further away | Super+Z | Super+wheel down | Super+2 fingers up; pinch together; 3 or 4 fingers up | `Field further` |
| Closer | Enter (far only) | Super+wheel up, or click | Super+2 fingers down; pinch apart; fingers down | `Field closer` |
| Back where you were | Escape (far only) | click that Flare | tap | `Field back` |
| Next, previous Flare | Super+PageDown, PageUp | far: click it | 3 fingers sideways | `FocusWorkspace` (exists) |
| The Flare you came from | Super+` | far: click it | tap | `FocusWorkspacePrevious` (exists) |
| Choose a Flare from afar | arrows, Tab; Enter goes in | click | tap | `FocusWorkspace` (exists) |
| Take the thing along | with Shift | far: drag it over | same | `MoveWindowToWorkspace` (exists) |
| New Flare | Super+N | far: click the empty place | tap | `Field new-flare` |
| Name a Flare | far: F2 | far: double click the name | same | `SetWorkspaceName` (exists) |
| Delete a Flare; bring it back | far: Delete; Super+Shift+N | far: Super+right held on its ground; in the Line | same | `Field delete-flare`, `undelete-flare` |
| Other screen; take along | Super+O; Super+Shift+O | click there; drag there | same | `FocusMonitorNext`, `MoveWindowToMonitorNext` (exist) |
| Names and numbers | hold Super 0.35 s | same | same | `Windows` (exists) |
| Let Astrid go; stop her | any key; Escape held 1 s | any movement; stop in the Line | same | `Field let-go`, `Field stop` |
| Put everybody out | Escape held 1 s | - | - | none, on purpose |
| Hands-free speech on, off | Super+Shift+Space | - | - | `Field free`, but it only counts from a real key |

- **Why "held" for closing.** The touchpad has `tap` on (os/etc/niri/config.kdl:8), so a two-finger tap is a right click, and a bind fires at the press (input/mod.rs:2779-2799). A pinch that is too short would close a program. The bind only starts a 0.5 s timer; when it fires, the button must still be in `suppressed_buttons` (it leaves at release, 2750). The thing darkens meanwhile.
- **Super+two fingers** needs its own binds: wheel binds are looked up only for a real wheel (3101), touchpad binds at 3363-3413. These fire many times in one movement, so `scroll-further` and `scroll-closer` count one step until 250 ms have passed without a tick.
- **Super+Tab walks by last use, in this Flare only.** The first Tab copies the order into a list, the next ones walk that list, and it ends when Super goes up or a letter is typed. Only then the thing counts as used. niri's own times cannot be used: it waits a fixed 750 ms and does not look at Super (niri.rs:1279-1305), and its previous-window action writes the time at each press (input/mod.rs:872). Over IPC one `tab` is a whole step.
- **A click on a resting thing only says "come here".** Hover, wheel and drag do nothing in it. niri does the same in its overview (layout/monitor.rs:1569-1571).
- **From the first frame of a swap** keys belong to the coming thing. We never move the pointer.
- **A two-finger pinch belongs to the program** (browser, Blender). Ours is three or more fingers, or two with Super, or any at the far distance. In the world, two fingers over a surface that takes input belong to that surface.

**A new window: who gets the keys.** From package 1 on. The first rule that fits decides:
1. The window rule `open-focused` (used for picture-in-picture, 7.2). 2. An empty Flare: into the middle. 3. A dialog: above its window; the keys only if that window has them.
4. It carries an activation token (programs started by a key or the Line do, input/mod.rs:696-703) and you typed nothing into a program since: into the middle.
5. Same program as the middle, and you clicked or typed there less than 1 s ago (Ctrl+N): into the middle, in place of the old one.
6. Everything else rests at its new home with a short gold line, and the Line says it once with its number: "Ready: Firefox. Super+4". What it is comes first and the name is cut, as a program can call itself anything. That includes a password window from a helper: it never catches what you type elsewhere.

A window that calls for itself later follows rule 4 or is only marked.

**When the middle closes**, the thing *used* before glides in; in a pair the partner stays and gets the keys. This needs our own list: niri takes the topmost window (layout/floating.rs:516-519), and a new window is put on top even when it was never used (406-408).
The choice is made at the removal, not in `arrange()`: niri sets the keyboard before it refreshes the layout (niri.rs:792-835), so a later choice would send a key to the wrong program.

## 2. Geometry

W, H = logical size of the screen. Everything comes from these two; no fixed pixels for one laptop.

```
e = clamp(round(W/80), 16, 28)                      edge, and gap beside the middle
g = round(0.6 e)                                    gap between resting things
B = 58                                              the Line's strip: 36 high, 22 below it (os/shell/shell.qml:34-35)
F = floor8( clamp(0.62 W, min(960, W-4e-320), 1440) )   width of the middle
A = floor8( H - e - B )                             height of the middle; its top is at e
c = min( (W-F)/2 - 2e, 420 )                        width of a column; it ends e before the middle
c2 = clamp( (W-5e-1520)/2, min(160, c), c )         column while two are in the middle
P = floor8( (W-5e-2 c2)/2 )                         width of each of the two
```

`floor8` rounds down to a multiple of 8, so the middle and its exact half are whole px at scale 1.25, 1.5, 1.75 and 2 (needed in 6.2).

**A column with m homes.** For k = 1, 2, 3 homes side by side: r = ceil(m/k), cw = (c-(k-1)g)/k, ch = (A-(r-1)g)/r. Take the k with the largest min(cw/F, ch/A).
A thing of size w x h is drawn at **s = min(1, cw/w, ch/h)**: never larger than itself, never out of its cell. For a thing with dialogs w x h is the box around all of them. The stack is centred on the middle's height, things align to the outer edge.

**Homes and numbers.** The first thing goes left, each new one to the end of the shorter column (equal: left). Left counts 1 3 5 7 9, right 2 4 6 8, from top to bottom: opening a thing never changes a number, closing one only those below it.
From the tenth on there is no number: click, arrows, or the Line. The home of a thing in the middle stays reserved as an outline; a single thing has none. Nothing is rebalanced: a swap moves two things, everything else stands still.
Super+Left or Right calls the thing at the same height in that column; if the middle's own home is there, the next one below.

**Two in the middle.** Super+Enter brings the thing used before beside you; the keys stay where they are. Each stands on the side of its home; if both homes are on one side, the one that was there first keeps its side. A third one replaces the partner, the one *without* the keys. Again Super+Enter: the partner goes home.
A window that is being shared keeps its size in a pair, so viewers see no jump; it is drawn smaller if it must be.
**Wide:** (W-2e) x A. The columns slide out at the sides, stay alive, and are not drawn at any distance. **Fullscreen:** W x H, no scaling.

**Dialogs.** A dialog has no home. It opens centred on its window, a second one shifted by e, and keeps an offset from its window that you change by dragging its header or with Super+drag. At least 48 of it stays inside the screen. At rest it shrinks with its window.

**Other sizes.** A program with a largest or fixed size stands centred at its size. One whose smallest size is above F gets "wide". If it is still too wide, it sticks out, as in niri.
A terminal snaps to its cells and becomes a little smaller than asked: we compare what we *asked*, not what came, so it is not asked again.

| Screen | Logical | Middle | Drawn at rest: 2-6 things | 8 | 10 | 12 | 15 | Pair, each | At rest beside a pair, up to 8 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **2560x1600 at 1.5** (Predator) | 1707x1067 | 1056x984 | 283x264 | 253x236 | 200x186 | 164x153 | 135x126 | 640 | 160x149 |
| 2560x1600 at 1.25 | 2048x1280 | 1264x1192 | 340x320 | 303x286 | 239x225 | 196x185 | 162x152 | 760 | 199x187 |
| 2560x1600 at 2 | 1280x800 | 896x720 | 160x128 | 160x128 | 160x128 | 138x111 | 101x81 | 440 | 160x128 |
| 2880x1800 at 2 | 1440x900 | 960x824 | 204x175 | 204x175 | 181x156 | 149x128 | 108x93 | 512 | 160x137 |
| 2256x1504 at 1.5 | 1504x1003 | 960x920 | 234x224 | 231x221 | 182x175 | 150x144 | 111x106 | 544 | 160x153 |
| 1920x1080 at 1 | 1920x1080 | 1184x992 | 320x268 | 283x237 | 223x187 | 183x153 | 153x128 | 736 | 160x134 |
| 3840x2160 at 1.5 | 2560x1440 | 1440x1352 | 420x394 | 346x325 | 273x256 | 224x211 | 201x189 | 784 | 346x325 |
| 1366x768 at 1 | 1366x768 | 960x688 | 169x121 | 169x121 | 169x121 | 148x106 | 107x77 | 480 | 160x114 |

Checked with a small script: these formulas on 12 screens (one turned, one ultra-wide), 1 to 40 things, 20 random size mixes each (a fifth of the things with a box for dialogs), once single and once as a pair: 18,960 layouts, no overlap, nothing outside the screen or in the Line's strip. This run becomes the first test.

**The honest price.** On the Predator a 14 px text is 5.6 px high at rest and 3.2 px beside a pair. You see that the build runs or that red appears; you do not read. The concept page cheats here: it gives resting windows a new size of 500x370.
**Super+R, "read it at rest"**, does that for one thing: 400 ms after it came to rest (a one-shot timer, because nothing else changes then) it is asked for a small size and drawn at min(1, cw/w, ch/h). The size is the smallest one in the shape of the middle that holds 500x370 (500x466 on the Predator, drawn at 0.57 there, so 14 px text is about 12 px): it fills the same home as before, and only its text gets larger. With 500x370 itself the thing changed its height 400 ms after it had come to rest, which looks like a second jump. Remembered per program. On from the start for terminals and our own pieces, because the concept promises a terminal you can follow at rest and terminals re-wrap quickly; off for all other programs.
**Many things.** Nothing is hidden, paged or piled. Below about 160 wide you need the name (hold Super). Above 16 things the Line offers once to split the Flare.

**The glide.** Three springs per thing: centre x, centre y, drawn width. Critically damped, stiffness 400: half way after 84 ms, 90% after 195 ms, done after 495 ms. Distance: stiffness 230, 90% after 257 ms.
- Read from niri's own settings (`window-movement`, `overview-open-close`), so "animations off" works. Epsilon 0.00005: at 0.0001 a long way ends in a visible step.
- **A new target keeps the present speed.** `Animation::restarted` ignores the given speed for springs (animation/mod.rs:129-137). We use `Animation::new(clock, from, to, speed, config)`, which takes it.
- zoom = drawn width / tile width of this moment. At the end of the middle's glide it is set to exactly 1 on whole px.
- **When a size does change** the target follows the size the program really has. The glide starts at once with the old size; when the program answers, niri's own resize cross-fade (layout/tile.rs:264-385) runs inside our rectangle. A program that never answers stays at its size. The two of a pair may change one after the other (window/mapped.rs:828-831). Accepted.

**All Flares.** A grid of C columns in reading order, by niri's index; the empty place for a new Flare is always last and counts as one. C is the value that makes z largest:

`z = min( 0.92 / (C + 0.12(C-1)), 0.88 / (R + 0.22(R-1) + 0.16) )` -> 2 places 0.43, 4: 0.37, 6: 0.28, 9: 0.24, 12: 0.21.

From near, the Flares stand in one row, 1.12 W apart, so fingers sideways and "next" are the same way. For each Flare **place(p) = near + (far - near) p**, zoom = 1 + (z-1) p, p from 0 (here) to 1 (far).
When you choose a Flare at p = 1, niri's index is set at once: the picture does not change there, and the way in is a straight line. If you catch the zoom half way, niri's own switch spring runs along and the path bends a little, without a jump.
When a Flare comes or goes while you look from afar, one spring moves all from the old places to the new ones.

**The world.** A second number q from 0 to 1, our own: the grid shrinks on to 0.03 and fades. niri's p stays as it is, because it is limited to 0..1 and ends as a yes or no (layout/mod.rs:3746, 3774-3779). One pinch is one step; p follows the fingers, the step to the world is only triggered.

## 3. Structure in the code

**The switch.** `layout { field { } }`. Without it the engine is stock niri, and its 154 layout and compositor tests must pass unchanged. That is the cheapest proof for each new niri version.

**The one call.** `arrange()` at the top of `Workspace::refresh` (layout/workspace.rs:1813). It builds a short signature: window ids, active one, parents, smallest and largest sizes, real sizes, `logical_pos`, screen, scale, our state. Nothing changed: return. Otherwise:
1. Give new things a home, close up the columns of gone ones. 2. The active thing, or the window of an active dialog, must be in the middle; if not, swap. 3. Bring stray windows back from the scrolling space, except the fullscreen one.
4. Compute the targets, write `logical_pos`, set new springs, ask for a new size only if it is a middle size that differs from the last one asked.

So click, `FocusWindow`, an unplugged screen, a dialog that names its window late (handlers/xdg_shell.rs:904-917) and a program that shifts its own window (handlers/compositor.rs:345-355) need no hook of their own.
Not repaired by it, and therefore hooked: who comes next after a closing (section 1), moves and resizes by hand (below).

**What niri then does for free:** raise on activate (layout/floating.rs:573-583), dialogs above their window (438-446, 472), popups as part of the tile (layout/tile.rs:1078), sharing one window at full size (window/mapped.rs:498),
drop on a resting window after holding 750 ms (layout/mod.rs:2663), Flares moved when a screen is pulled out (layout/monitor.rs:724-741).

**What stays quiet.** niri's position of a tile (`logical_pos`) holds the *final* place of the middle or the home, never the slide out of a "wide" Flare: niri itself keeps 75 px of it on the screen (layout/floating.rs:136-150). Only our springs hold the picture. So a glide makes one event for the shell, not 240 a second.

**Moving and resizing by hand.** Programs can start both without Super: a pulled header bar (handlers/xdg_shell.rs:73-146), an own edge (151-249).
- Resize: `Layout::interactive_resize_begin` (layout/mod.rs:4391) says no in the field; both callers then stop. The width and height actions (layout/floating.rs:744, 791) do nothing.
- Move: niri's own drag takes the window out of its Flare (layout/mod.rs:3963-3968) and drops it as the active one (4299-4312): the home is lost and two swaps follow. So the field has a drag of its own behind the same three functions (3793, 3854, 4081); the window never leaves its Flare.
- A dialog may always be dragged. A thing with a home only with Super; without it the drag does not begin, and a tab strip or header bar stays what it is.
- Super+drag: niri would call the thing at the press (input/mod.rs:2886, 2985-2987). One hook before 2876 starts the `MoveGrab` itself and returns. A press without 8 px of movement stays a click (input/move_grab.rs:86-100, 188-190). Dropped on another thing or home, the two exchange homes; if one of them is the middle, the other one comes in. Dropped on a Flare or a screen, it moves there. Elsewhere it glides back.

**Fullscreen.** niri puts the window into the scrolling space (layout/workspace.rs:1258-1312) and draws it unscaled.
- While it is the current thing, only it and its own dialogs are drawn and hit. niri would draw the whole floating space as soon as a dialog is active (1682-1688). When the dialog closes, the keys go back to the fullscreen window: hook at 723-735, which today keeps floating active while anything floats.
- Calling another thing does not end it for the program. It becomes niri's *windowed fullscreen* at the same size W x H: the program keeps its size and its "fullscreen" state, only the bounds change (tests/floating.rs:1104-1144). It rests like any other thing. Called again, it glides to W x H and is really fullscreen from then on. If the program itself leaves fullscreen, it becomes an ordinary thing.

**Own files** (child modules see the private fields of their parent in Rust, so nothing in niri becomes public)

| File | Holds | Lines (est.) | Package |
| --- | --- | --- | --- |
| `src/layout/field.rs` | pure functions: section 2. Numbers in, rectangles out | 240 | 1 |
| `src/layout/workspace/field.rs` | `arrange()`, fullscreen, size of a new window | 230 | 1 |
| `src/layout/floating/field.rs` | per thing: home, springs, asked size, last used, dialog offsets; drawing, hits, outlines, corners, gold frame | 560 | 1 |
| `src/layout/floating/field/picture.rs` | the kept half picture (6.2) | 150 | 2 |
| `src/layout/floating/field/drag.rs` | our own drag (package 1: dialogs only) | 160 | 1, 3 |
| `src/layout/monitor/field.rs` | row, grid, world, Flare under the pointer | 220 | 1, 3 |
| `src/input/field.rs` | the action, last real input, Tab walk, held buttons, names | 220 | 1 |
| `src/input/field/far.rs`, `src/input/field/hand.rs` | far keys, pinch, scroll steps; hold, let go, Escape | 170, 150 | 3; 4 |
| `src/input/field/guest.rs`, `src/field/left.rs` | the hand of somebody from outside; what was left open behind the lock (section 5) | 1350, 120 | phase 5 |
| `src/field.rs`, `src/field/pace.rs` | event for the shell; pace and meter | 130, 150 | 1; 2 |
| `src/backend/headless/draw.rs` | the headless backend really draws, for tests | 70 | 2 |
| `niri-config/src/field.rs`, `niri-ipc/src/field.rs` | settings; words, event, state | 150 | 1 |
| `src/layout/tests/field.rs`, `src/tests/field.rs` and `src/tests/field/{input,drawn,far,hand}.rs` | tests, and an input backend for tests | 900 | 1; 2, 3, 4 |

**The patch, place by place.** All of it is written in package 1; what a later package fills calls an empty function of ours until then.

| niri file | Places (line in v26.04) | What | Lines |
| --- | --- | --- | --- |
| niri-config/src/layout.rs, lib.rs | 26, 54, 80, 128; 36, 1468 | setting `field`; module; niri's stored test result | 7 |
| niri-config/src/binds.rs | 362, 697 | action `Field` | 3 |
| niri-ipc/src/lib.rs, state.rs | 62, 912, 1668; 53, 104, 114 | module, action, event; state for new listeners | 14 |
| src/ipc/server.rs, client.rs | 585; 480 | send, print the event | 4 |
| src/layout/floating.rs | 31, 54, 75, 220, 249, 260, 264, 555, 1066 | module, state, element kind, new, advance, "still moving" twice, close, draw | 14 |
| | 516-519; 744, 791 | who comes next; no size by hand | 6 |
| src/layout/workspace.rs | 43, 601, 817, 1813 | module; everything opens floating; first size is the middle's; `arrange()` | 6 |
| | 723, 1323, 1756 | back to fullscreen; no "maximized"; our hits | 8 |
| src/layout/mod.rs | 80, 2365 | module; zoom of the active screen | 3 |
| | 3793, 3854, 4081, 4391 | our drag; no resize | 9 |
| | 4552 | naming adds the empty Flare on the screen of that Flare, not on the active one | 2 |
| src/layout/monitor.rs | 36, 83, 300, 1077, 1373 | module, state, "still moving", zoom | 9 |
| | 469, 1399, 1474, 1539, 1800 | index at once at p = 1; no 70-line correction; row and grid; exact Flare under the pointer (niri widens it, 1544-1546); no edge scroll | 11 |
| src/input/mod.rs | 59, 116, 650; in `on_keyboard` | module; real or hers; action; Tab walk and swallowed key | 9 |
| | 534, 2807, 2876, 3080 | far keys; far buttons; Super+drag; far wheel and two fingers | 9 |
| | 3815-3848, 3942, 3960, 3978 | three fingers: sideways = Flares (3848 passes only up and down today); pinch | 10 |
| src/niri.rs | 372, 2583, 5056 | one field for our input state; pace | 4 |
| src/handlers/compositor.rs, mod.rs | 161; 831 | who gets the keys | 6 |
| src/handlers/xdg_shell.rs | 460-472 | a late "maximize" is answered, not carried out | 2 |
| src/backend/headless.rs, tty.rs, src/tests/client.rs | 129; 1773, 1941; 340 | draw; lost and direct frames; coloured clients | 9 |
| src/lib.rs, tests/mod.rs, layout/tests.rs, Cargo.toml | | modules; build only (Cargo.lock too) | 7 |

Not touched: `scrolling.rs`, `mapped.rs`, `closing_window.rs`, transactions, shaders. Glass changes a little in `tile.rs` and in niri's blur (6.9). Screen sharing and the lock only so far: from the moment that a lock is asked for every shared picture is black but what was left open for one device (section 5), a screenshot too or it is not taken, no color is picked, and the lock alone hears the keys, holding Escape ends all sharing, and a window that stands still comes at once to whoever begins to look.

**Stored as** `laptop/field/`: `src/` (own files in niri's tree), `field.patch` (against a clean v26.12), `build.sh` (fetches it by checksum, copies, `git apply --3way`, all tests with the field off, ours with it on, builds).
The result is an Arch package named `niri` with `epoch=1`, so an ordinary system update never puts the stock one back. `laptop/pack` takes it along, `os/install` puts it in place. GPL-3 like niri.

**Cases**

| Case | What happens |
| --- | --- |
| Fractional scale | final places on whole px; the middle is unscaled, so text is as in niri |
| Popups, menus, input method | only in the middle, zoom 1, niri's code unchanged. A swap closes menus that hold the keyboard (niri.rs:1307-1323). Tooltips and completion lists have no such grab and stay open: a resting thing is therefore cropped to its rectangle, as niri crops its workspaces (layout/monitor.rs:1728) |
| Input regions | in the middle the program's own; at rest the whole drawn rectangle is one button |
| Click during a glide | the first 250 ms: nothing (96% of the way is done then). After that real input at `p - (p - P)/zoom`, p = pointer, P = drawn corner; the engine subtracts this place from p (niri.rs:3371-3387), so the program gets its own true point |
| Several windows of a program | each window without a parent is a thing with a home |
| X11 | ordinary windows through xwayland-satellite; no resize at rest helps them most. "Same program" is decided by app id for them |
| Program hangs | its last picture glides like any other and can be sent home |
| Asks for "maximized" | gets an answer, nothing changes; the rule `open-maximized-to-edges false` covers the start, the hook at handlers/xdg_shell.rs:460 the time until it shows |
| Second screen | own Flares, own columns, same formulas; one distance for both. Pulled out: its Flares come after the others and get the next places in the grid, never the same one; plugged in again they go back (layout/mod.rs:750-760) |
| Other screen or scale | new middle size at once for the middle; resting things when they next come in. Homes stay |
| Lock screen | drawn first, then return (niri.rs:4231-4256); nothing of a Flare is visible or takes input, also no layer and no popup of an input method. Every picture that others get is black but what was left open for one device (section 5), already while the lock waits for its own pictures; a single window is not saved then either. A shortcut that does nothing there is no letter of the password. The stop key works |
| Typing at the lock | from the moment it is asked for only the lock hears the keys. The window before it, menus, input methods and programs on the accessibility bus hear nothing, whenever they asked for the keys, and no input method reads or writes the field of the password. Only what a device types from outside goes to what was left open for it, and never to the lock (section 5). After unlocking all of them go on without asking anew. So a screen reader does not repeat keys there, and its own keys (Insert or Caps Lock with another) do nothing; what the lock itself says over the accessibility bus is not touched |
| Another program wants all keys | the layer that asked first keeps them, so nothing takes them from the open Line (niri: the last one). A held key ends with the window that had it |
| A program sends `toggle-touchpad` or `change-vt` | refused over the socket, a key of yours does both |
| Capture blocked (KeePassXC) | never put into a kept picture for a capture; drawn directly, so niri's black box stays |

## 4. Flares: name, save, restore

**In the engine: almost nothing.** Flares are workspaces. A named one stays when empty; one empty one always stands at the end (layout/monitor.rs:625-653): that is the place "New Flare".
- **New:** Super+N goes there. Without a name it vanishes when empty and left. The helper names it after its first folder or program; F2 or the Line renames it.
  niri refuses a name that exists, without a word (layout/mod.rs:4522-4525), so the helper adds a number first.
- **Delete:** no question, and nothing is lost by a wrong key. The Flare only goes out of sight: it moves to the last place before the empty one and is not drawn. Its programs live on for 10 s; Super+Shift+N, the Line, or walking to it brings it back complete, with everything that runs in it.
  After 10 s its windows are asked to close and the name is removed. If a program asks about unsaved work, the Flare comes back into the grid and the Line says so; the view does not jump.

**Outside: one helper**, `os/bin/flares`, a user service in Python like `os/bin/desk`. It listens to the event stream and writes `~/.local/state/astrid/flares.json`, at most once a second, new file then rename. Not in the engine: writing a file there could cost a frame, and a fault must not take the screen away.

| Kept | From |
| --- | --- |
| name, order, which was last | event `WorkspacesChanged` |
| per thing: home, middle, pair, wide, "read at rest", and where a program has several windows one byte made from each title, to tell them apart | `FieldChanged`, `WindowsChanged` |
| how to start it | desktop entry by app id; else `/proc/<pid>/cmdline`. Folder of a terminal: the shell's `cwd` |

**After sign-in:** names are set with `SetWorkspaceName`, in order. Not with `workspace` lines in the config: niri puts those at index 0 (layout/mod.rs:2906 ff.) and every change would reload it. The homes stand there at once as outlines with the program's name.
Programs of the last Flare start, the middle first. The other Flares start when you go to them, or memory and the first minute suffer. A new window is matched by process id, then app id, title, order; `Field home` puts it in its place. A program that opens one new window at each start, as Files does, or that ran already, fills the outline it was started for, whatever its title says. If nothing comes within 30 s the outline stays; Enter, a click or its number tries again.
Programs that start by themselves wait until the outlines stand, at most 20 s, and go into their own one. What only comes back never takes the middle, the keyboard or a gold line. A film player is not kept, as it would come back without its film; a player for music waits for Enter. What stands in front comes home last, because Firefox calls one of its windows when all are back, and from a window with the keyboard that would take the person to another Flare. A terminal of the person's own niri settings has one second to come by itself before ours is started.
If the desktop stops within a minute after signing in, the next time only the outlines come. If it stops again within ten seconds, it begins empty after that. The Line says each.

**What cannot be restored, and the system says so:** unsaved work, scroll position, undo; what ran in a terminal (only its folder); which of two alike windows of one program was which; one-time arguments; X11 programs by process id (they all belong to xwayland-satellite).
v26.04 has no protocol by which a program names its windows over a restart. Firefox and editors restore their inside themselves.

## 5. The stop key and Astrid's gold frame

**Real or hers** (a third kind, somebody from outside, stands below). Every real device and Astrid's pointer come through one function, `process_input_event<I>` (input/mod.rs:116). Hers has its own type, `VirtualPointerInputBackend` (protocols/virtual_pointer.rs:34, handlers/mod.rs:671-690). One line at its top tells them apart, before the accessibility code that can return early (input/mod.rs:396-417).

Since phase 5 each kind of device says so itself: `NiriInputDevice::IS_REAL` (input/backend_ext.rs) has no default, so a new kind does not compile before somebody has decided it. **The ear** opens only for a real key pressed with a real Super: `talk`, and the event `HandsFree`, which the shell takes in place of a program started by the key, because everybody can start a program.

**Hold.** Before she works in a window, `desk` sends `Field hold <id>`. This one word brings the window into the middle, gives it the keys and the frame: 2 px, #D8B56A, not moving (anything that breathes draws frames for ever). On a fullscreen window it is drawn inside the edge.
- **She never takes the middle under your hands.** The engine refuses a hold while your last real input is younger than 2 s. `desk` reads `held` from `FieldChanged`, tries again, and the Line says "Astrid waits until you pause".
- Without a hold the engine refuses every virtual pointer. Today only `desk` uses one. When the remote screen of PLAN section 7 comes, the hold must also remember whose pointer it is.

**Let go.** Any real key, button, wheel, touch or movement, in the same event: the hold ends, the frame is gone in the next picture, her pointer is refused, `FieldChanged` is sent, and the engine starts `let-go` (it ends the running `wtype`).
- The key press that ends a hold is swallowed, so your letter or Enter does not land in her window. Super binds still work.
- Things stay where they are. The Line says "Super+Tab: back to ..."; nothing jumps under your hand by itself.
- Any movement counts, as promised. If a trembling desk ends holds by itself, a dead zone in px is a setting; it starts at 0.

**Gap, honestly.** Her *keys* do not come through that function: virtual keyboards are handled inside Smithay (niri.rs:2331, handlers/mod.rs:283) [A]. `desk` types up to 100 letters per call, about a second (os/bin/desk:19, 124). So: ending `wtype` cuts it within milliseconds, and `desk` asks for the hold before each piece. A test measures how many letters still arrive; the goal is under 5. Since v26.12 her keys come as a kind of device too: `her_keyboard` (input/field/hand.rs) gives them only to the window that she holds, and those of an input method only while nothing is locked.

**Escape for one second.** Physical Escape goes down on a real keyboard: one timer in the engine, built like the key repeat (input/mod.rs:561-590). The program still gets Escape at once, unless this press ended a hold. After 0.3 s the gold frame starts to fade, so you see that it works. Together with Super it only stops what she is answering, however long it is held; while a button is down, Super only drags and does not count. At 1.0 s, in this order and without waiting for anybody:
0. Every shared picture ends, for every program: casts, and copies of the screen, of a window or of the pointer through either protocol. Many programs ask again as soon as they are told of the end, so whoever has looked over one of the two protocols, or asked for a cast on the bus, gets nothing more until it connects anew, which mostly means until it is started again. Only the portal may cast on, as it asks the person. A sharing that it remembers ("Remember this selection") it would start again without a question, and the engine cannot tell the two apart, so `halt` ends the portal and lets it forget. (Without Escape a cast ends when the program that asked for it leaves the bus, as one does that was killed.) Then an empty file appears in `/run/astrid/out`, by which root knows that whoever is in from outside has to go. It is made with `mknod`, which needs no program, no thread and no open file, as there may be none left. This half also works without `field { }`, so at the sign-in as well; `Field stop` does not do it.
1. The engine itself: hold ended, her pointer and every new hold refused (`stopped`). This has then already happened, whatever hangs outside.
2. It starts `/usr/lib/astrid/halt`: ends `wtype` and the portal, asks the core to stop, waits 1 s, then restarts `astrid.service` by force. The engine lifts `stopped` itself, when that very process has ended with 0. If it hangs or fails, she stays stopped. It needs neither the shell nor the core. Programs she started stay open (`KillMode=process`, os/units/user/astrid.service).

A guest from outside is put out in the same moment, before 0., and the line to the door takes no other one (below).

It works locked, in fullscreen, at every distance. Today's Super+Escape goes through the Line and fails when the shell hangs (os/etc/niri/config.kdl); it stays as a second way. If the engine itself hangs, nothing in it can help.

**Somebody from outside: the guest.** The person, or whoever they let in, works in a window or in everything from the page on a phone. What they press comes from the door, which has looked at who they are. The engine never takes the door's word for what may be reached: all of the following holds whatever the door sends (`input/field/guest.rs`).
- **Who counts as the door.** `Field guest` over the socket of niri only makes the engine call `/run/astrid/door/hand.sock`, one line at a time, a fixed path. So any program may say the word, and none becomes a guest by it. The lines are those of the contract between door and engine; a line that is not one of them, or longer than 8 KB, ends the connection.
- **Not one of the other two kinds.** A guest's events do not go through `process_input_event`. So they are no sign that somebody sits here (idle time, monitors, `touched()`), start no shortcut of the config, open no ear, answer no question and count as no held Escape: Escape goes to the window. Keys go straight to the program that has the window, with modifiers of their own: the person's layout, Num Lock on, Caps Lock off. A text becomes key presses in that layout. What it cannot type without a dead key is left out, and `letters` told the page before.
- **One window:** keys only to it, the pointer only to it and its menus. Its dialogs are windows of their own and not in its picture, so while one is in front the keys wait (`other`). A click brings the window back, a key never does. **Everything:** the pointer on every window but never on a layer surface (Line, question, world), and with Super only the walk with Tab and 1 to 9. A window that is black in shared pictures gets nothing from anybody outside.
- **Two fingers** say how far as a part of the picture, and the page goes as far as they do in Firefox, GTK 4 and foot: each makes another way out of one step, and that is measured (`pace`). How far GTK 3 goes depends on the size of its page, and Qt goes no even way: there it can be up to five and two times as far.
- **The person comes first.** Any real event: whatever the guest holds is let go in the same event, what they carry is not dropped, a text ends where it is, and nothing of theirs is taken for 2 s. The key that stopped them goes nowhere, as with Astrid, but at the lock it is the first letter of the password. She gets no hold while a guest is there.
- **Nothing stays down** when the line is lost or the door is silent for a second. A line older than 500 ms is thrown away, but the word that nobody works any more counts however old it is.
- **The frame** is the one of section 5, around the window that has the guest's keys, also while they wait. `FieldChanged` names the guest, and the shell writes the name.

**Left open behind the lock.** Before the person locks they may leave one window or everything open for one device. Root writes that down in `/run/astrid-root/left.json` and touches the file every second; the engine reads it at most five times a second (`field/left.rs`). It is good only if it was touched less than 15 s ago, was made for this lock and not before it, is not over, lasts 12 hours at most, and Escape was not held since. A lock screen that dies and comes back is the same lock. In any doubt nothing is open.
- **Seen** is only what the file names, and only in casts that `astrid-guest.service` asked for on the bus; the engine reads the unit from the kernel. Of everything they get the desktop without the lock and without a pointer. It goes on moving while the monitors are dark.
- **Worked in** is it only if the file says so for that device. Keyboard and pointer of the seat stay with the lock: the program hears a guest directly, and believes that it has the keyboard. A menu that a guest opens stays open and gets no grab; without a guest every menu behind the lock closes as before. So the whole password goes to the lock while somebody works.
- **Unlocking ends it**, guest and casts, in the same event and whatever the file says. So does a held Escape.
- Tried with GTK 4, GTK 3, Qt 6 and Firefox. Not with X11 programs, nor carrying things from one program to another, nor copying from one program to another.

## 6. Drawing and speed

**6.1 Where the cost is.** Eleven resting programs keep full pictures: 1584x1476 px, 9.4 MB each. Reading all of them in each frame is 103 MB, 25 GB/s at 240 Hz. Writing the panel is 16 MB. So the trouble is reading pictures that are far too large, not the drawing.

**6.2 The kept picture.** A thing drawn below half size is drawn from a picture of exactly half size that we keep.
- Made with niri's `OffscreenBuffer` (render_helpers/offscreen.rs:72): it has its own damage tracking, so only changed parts are redrawn. It grows with its elements, so popups are cropped away first.
- At exactly 0.5 plain filtering averages 2x2 pixels [A]: nothing is skipped, letters do not flicker. niri notes the missing step itself ("this could use mipmaps", ui/mru.rs:450).
- Below a quarter (beside a pair, 10 and more things, far) a second step of the same kind is made from the half picture. Without it only a part of the pixels would be read and text would flicker.
- Size: 2.3 MB each, 26 MB for eleven, a quarter more with the second step; reading them costs at most 6 GB/s if everything redraws, nothing where nothing changed. Freed when the Flare is out of sight.
- Above half size: drawn directly. The same rule holds during a glide, so nothing switches at its end.
- niri knows windows drawn this way: `set_offscreen_data` as for its own fades (layout/tile.rs:1337-1383), read in `update_primary_scanout_output` (niri.rs:4738, 4795-4806). So they still count as visible and get their signals.

**6.3 What moves is what costs.** In a swap only two things and what they cross are redrawn. The zoom to all Flares redraws everything: that is the hard case, and the kept pictures are for it. No shadows on windows, and blur only with glass (6.9). Round edges are drawn with the one clipping shader that niri has, and the line around them is one more (`field/ring.rs`). Edges are 1 px lines, left out below a quarter; "12% darker" is one see-through rectangle over the thing.

**6.4 Pace.** A program draws when it gets a frame signal. niri sends one per frame to every visible window (niri.rs:5056-5063), so eleven resting programs could draw at 240 Hz against us.

| Window | Signals a second |
| --- | --- |
| middle, fullscreen, shared, or of the same client as the middle | every frame |
| at rest, and everything at the far distance | 60 (a setting) |
| not drawn (other Flares, slid out by "wide", under fullscreen) | none, as in niri since v26.12. After 3 s they are told so (`suspended`). The window rule `offscreen-fps` gives one some |

- How: for a resting window that is not due yet, the loop skips the call.
- **The trap:** signals are only sent around a drawn frame. If one is held back and nothing else changes, the program waits for as long as nothing else is drawn (in v26.04 up to 2 s). So one timer per screen, set only while a signal is owed, calls the same function again and draws nothing.
- "Same client" matters because a program may wait inside its drawing call for the resting window and stall the one in the middle.

**6.5 If the numbers miss, in this order:** signals at rest 60 -> 30, and 0 during a glide; no edges below half size; a smaller preferred scale for resting programs (`set_preferred_scale_transform`, layout/mod.rs:237), not for X11; a higher lowest clock for the Intel chip. Moving at 120 Hz is not a way out.

**6.6 At rest.** No spring running and no program drawing: no frame. Any commit of any window queues a redraw (handlers/compositor.rs:364-367), but an empty change shows no frame (backend/tty.rs:1987).

**6.7 The Line over fullscreen: two promises collide.** The Line is a see-through surface as large as the screen on the Overlay layer (os/shell/shell.qml:21-24), and niri draws Overlay above fullscreen (niri.rs:4354-4361), so nothing goes directly to the panel. On layer Top it lies below fullscreen (niri.rs:4361-4375).
- Nothing in use: the closed Line is taken away. Fullscreen is direct.
- Microphone, camera or screen in use (`Facts.used` is true the whole time, os/shell/Facts.qml:60-63, so for a whole evening of voice chat): **"always shows" wins, because it is a promise about safety.** Over fullscreen the sentence shows for 4 s at each change, then a mark of 76x36 stays, on a surface of its own size, not the screen's.
- Measured in the virtual machine with overlay planes off: with the mark no picture goes straight to the panel (0 of 571, without it 572 of 572), and the engine needs about five times the processor time. So a game with voice chat is composed by the engine.
- The surface `astrid-mark` is there whenever something is in use, also when nothing is fullscreen, except on the screen where the Line is open. The engine keeps it in front of every other surface, so that no program can cover it. The lock screen shows the same, from the file `astrid-used`.

**6.8 Memory.** Eleven resting programs with up to three full pictures each are up to 310 MB of graphics memory that we do not control. That is the price of "no resize". The limit of 1.2 GB is measured after sign-in, where only the last Flare starts.

**6.9 Glass.** With the theme "glass" each window lies over the blurred ground, which niri keeps once for all windows (`xray`). The first try lost a quarter of the frames of a zoom with 12 windows. Now:
- The ground is not in the kept pictures (6.2). It moves with each step of a zoom, and all pictures were drawn again in each frame. It is drawn below them (`Tile::render_behind_glass`).
- The blur ends at a quarter of the size. The steps back to full size were five sixths of its cost, and the chip smooths the rest when it draws (`BlurOptions::halved`).
- While something moves the glass keeps the ground that it has, also when the wallpaper changes. The last frame of the movement brings what is new (`EffectBuffer::keep`).
- What lies under glass is not drawn: `XrayElement` says where nothing shines through.

Measured with 12 windows at 240 Hz and a wallpaper that changes six times a second, frames that came late: zoom 0 of 960 (before 252), swaps 4 to 9 of 960 (before 46, without glass 1). While nothing moves, a frame in which the wallpaper changes takes 5 ms instead of 11.

## 7. IPC, and what changes in laptop/os

**7.1 One action, one event.** `Field { what, id?, to? }` with the words of section 1 and `scroll-further`, `scroll-closer`, `hold`, `let-go`, `stop`, `free`, `meter`, `guest` (section 5); in the config `field "pair"`. `what` is a list in our own file, so later words never touch niri's files.

```
FieldChanged { distance: 0|1|2, held: id|null, stopped: bool, moving: bool, names: bool, talk: bool,
  guest: { window: id|null, name, state: "works"|"waits" }|null,
  flares: [{ workspace, rect, deleted, middle: [ids], wide, things: [{ id, home: "left:2", number, rect, zoom, read }] }] }
```
Sent when a *final* value changes, never during movement; `moving` changes once at each end; `names` is true while Super is held, `talk` while Super+Space is. `guest` is written as `null` too, never left out: by that the shell knows an engine that lets somebody work from outside. A new listener gets the present state first, like for niri's own events (niri-ipc/src/state.rs:97-106).

**7.2 `os/etc/niri/config.kdl`** (package 1; the lines that change)

```
layout {
    field {                     // all numbers of the field; these are also the built-in ones
        middle 0.62; column 420; rest-rate 60
        read-size 500 370; read-at-rest "^(foot|astrid-piece)"
        let-go "/usr/lib/astrid/let-go"; halt "/usr/lib/astrid/halt"
    }
    border { off; }             // removed: column widths, center-focused-column, struts, gaps
}
overview { workspace-shadow { off; }; backdrop-color "#070709"; }
animations {                    // window-movement and window-resize 400, workspace-switch and overview-open-close 230
    window-movement { spring damping-ratio=1.0 stiffness=400 epsilon=0.00005; }
}
window-rule { open-maximized-to-edges false; }
window-rule { match title="^Picture.in.[Pp]icture$"; open-focused false; }
binds {
    Mod+Tab { field "tab"; }                 Mod+Shift+Tab { field "tab-back"; }
    Mod+1 { field "home-1"; }                // to Mod+9
    Mod+Left { field "left"; }               // Right, Up, Down; with Shift "to-left" and so on
    Mod+Return repeat=false { field "pair"; }   Mod+F repeat=false { field "wide"; }
    Mod+MouseMiddle { field "pair-here"; }   Mod+MouseRight { field "hold-close"; }
    Mod+Z repeat=false { field "further"; }  Mod+Grave { focus-workspace-previous; }
    Mod+WheelScrollDown cooldown-ms=200 { field "further"; }   Mod+WheelScrollUp cooldown-ms=200 { field "closer"; }
    Mod+TouchpadScrollDown { field "scroll-further"; }         Mod+TouchpadScrollUp { field "scroll-closer"; }
    Mod+Page_Down { focus-workspace-down; }  Mod+Shift+Page_Down { move-window-to-workspace-down; }   // and Page_Up
    Mod+N { field "new-flare"; }             Mod+Shift+N { field "undelete-flare"; }
    Mod+R { field "read"; }                  Mod+O { focus-monitor-next; }   Mod+Shift+O { move-window-to-monitor-next; }
}
```
Mod+V (float by hand) goes: everything floats now. Space, Escape, L, T, B, W, Y, Shift+F, sound and light keys stay. With natural scrolling, fingers up is "down" for niri; package 1 checks the direction by hand.
**Trap:** stock niri does not know `field { }` and refuses the whole file. Engine and config therefore ship together in one snapshot, and the build runs `niri validate` on this file with our engine.

| File | Package | Change |
| --- | --- | --- |
| `shell/shell.qml` | 1 | one line: `layer: line.open \|\| line.asks \|\| line.wants \|\| Facts.used ? WlrLayer.Overlay : WlrLayer.Top` |
| | 5 | the 76x36 mark of 6.7; the surface `astrid-world` with the ground and one sentence |
| `shell/Field.qml` (new) | 1 | a layer surface without input that writes names and numbers under the things while `names` is true. Text in the shell costs no patch and uses Astrid's fonts |
| | 5 | names of the Flares under their rectangles from afar, F2 and double click to rename |
| `shell/Niri.qml` | 1 | `property var field` and one line for `FieldChanged`; unknown events already fall through (os/shell/Niri.qml:21-28) |
| `shell/Hits.qml` | 5 | Flares as hits, "Name this Flare", "Read at rest", "Bring back". `pane()` keeps `FocusWindow` and `CloseWindow` (line 37) |
| `shell/Line.qml` | 5 | "Ready: Firefox. Super+4", "Astrid waits until you pause", "back to ...", 10 s way back after deleting |
| `bin/desk` | 4 | `front` and every click or piece of typing go through `hold`, and stop when `held` is gone. New: `bin/let-go`, `bin/halt` |
| `bin/flares`, its unit | 6 | the helper of section 4 |
| `shell/Facts.qml` | 5 | a program that takes plain pictures of the screen in a loop is shown too: niri tells nobody about those, so our engine sends the event `ScreenTaken { pid }`, at most once a second (hook in `protocols/screencopy.rs`, written in package 1) |
| `laptop/pack`, `os/install` | 1 | carry and install the engine package |

**The world.** Distance 2 exists from package 3 on, its surface from package 5. Phase 5 fills that surface; the engine does not change.

## 8. Tests

All run in the Linux build container. **P** pure function, **L** niri's random operations on the layout (layout/tests.rs:408), **F** whole compositor with real clients (tests/fixture.rs), **G** the same but drawn, **V** virtual machine, **M** the Predator. The last column is the package.

Tools to add: an input backend for tests, modelled on the virtual pointer (package 1). The headless backend draws nothing today and reports empty states (backend/headless.rs:129-154); ours draws the real list into a texture, and test clients, transparent today (tests/client.rs:340), get a colour each (package 2).

| Promise | Test | P |
| --- | --- | --- |
| Stock niri is not broken | its 154 tests, field off | 1 |
| Never overlapping, nothing lost | P: the 18,960 layouts of section 2, dialogs and pairs included. L: after every step each window has exactly one home, 1 or 2 in the middle, the active one among them | 1 |
| A swap moves two things; numbers hold | L: exactly two targets change; opening a thing changes no number | 1 |
| No program is resized by a swap | F: each size sent equals the program's own (niri always sends one, window/mapped.rs:1096-1102), and no buffer of another size is committed. A pair changes exactly two; a shared one keeps its size; a program that never answers; one with a minimum; a terminal that snaps | 1 |
| The right one comes after closing | L: A used, B used, C opens by itself, close B: A. A in the middle, Tab three times to D, close D: A. A pair: the partner. F: a key sent in the same pass reaches it | 1 |
| Tab walks on | L: three Tabs in 200 ms, speed without a jump. F: Tab, wait 1 s, Tab: the third thing | 1 |
| Who gets the keys | F: one test for each of the six rules; while typing no new window ever gets a letter | 1 |
| Programs cannot move or resize the field | F: `move` and `resize` requests, attach offset, `SetWindowWidth`, late maximize, late parent: same homes, same middle | 1 |
| Dialogs | F: drag one aside, it stays there after a swap; the second is shifted; at rest all are inside the cell | 1 |
| Fullscreen | F: dialog opens and closes: still fullscreen, same focus, nothing else drawn. Away and back: no new size, still "fullscreen" for the program | 1 |
| A tap closes nothing | F: Super+right for 0.1 s nothing, 0.6 s closes | 1 |
| Middle exactly 1.0 | L: zoom == 1 and whole px after settling. G `egl_middle_is_exact`: a striped picture arrives byte for byte | 1, 2 |
| It comes to rest | F `settles`: after any operations no spring, timer or frame is left after 2 s | 1 |
| The pointer agrees with the picture | G `egl_color_is_hit`: 200 random points at random moments; the colour is the window the engine names | 2 |
| Double click does not press a button | F: second press within 250 ms never reaches the client; after it the client's point is right within half a pixel | 1 |
| Small pictures leave no crumbs | G `egl_damage_equals_full`, also with an open tooltip: niri warns of a damage fault when cropping (layout/monitor.rs:1686-1692). Closing at rest: no pixel outside its cell changes | 2 |
| No resting program freezes | F `pace_never_starves`, `same_client_full_rate`, `shared_window_untouched` | 2 |
| Every way leads to the same state | F: key, wheel, two fingers with Super (one step per movement), pinch, click, IPC for each action; a cancelled pinch goes back. P: list of actions, each with a key and an IPC word; one missing fails the build | 3 |
| The way in is straight | L: from far into any Flare each corner stays on its line within 1 px | 3 |
| Flares hold together | F: screen pulled out and in with far open: no two on one place. Delete, bring back: same process ids. Name the last Flare of the other screen: an empty one is still there | 3 |
| Real hand ends the hold, hers does not | F: one real movement; her own; a hold refused 1 s after a real key; the ending key is not delivered; Escape 0.9 s nothing, 1.0 s stop. V: with the shell stopped (`kill -STOP`), with the core stopped, locked, in fullscreen; letters after letting go | 4 |
| Somebody from outside reaches what they may, and the person comes first | F, G: `src/tests/field/guest.rs`, one test for each sentence of section 5 | phase 5 |
| Behind the lock only what was left open, only for that device | F, G: `src/tests/field/left.rs`, with casts over a bus and a PipeWire of their own; each condition of the file is wrong once | phase 5 |
| Flares survive | P: write and read. F: new engine, same programs in another order, same homes. V: restart | 6 |

**The meter** (`Field meter`, read over SSH): frames shown, frames lost while something moved (the panel's own counter, backend/tty.rs:1773-1777), processor time per redraw, frames shown directly from a program's picture, signals held back.

**On the Predator.** Everyday scene: 3 foot (one scrolling), 2 Firefox (one with a video), mpv, Blender, an Electron, a GTK 4, a Qt and an X11 program, a piece. 50 glides, 50 interrupted ones, 20 pairs, 20 zooms, 20 changes of Flare; from 10 s of rest, on mains and on battery.

| Passed when (PLAN section 8) | Limit |
| --- | --- |
| Frames lost while moving, everyday scene, three runs | 0 |
| Processor time per redraw, 99 of 100 | 1.5 ms |
| 60 s at rest with 12 windows | 0 frames; engine and shell each below 1% of a core |
| Memory after sign-in | below 1.2 GB |
| Fullscreen video, no microphone in use | at least 95% of frames direct |

Reported, not required: fullscreen with the microphone in use (6.7); 12 scrolling foot (drawn by the processor, copied by the engine's one thread [A]: the likeliest loser); 12 vkcube; 6 Flares with 12 windows.
**The person's hour** comes last: swap 20 times, type while Firefox starts, compare two, go away and come back, hold Escape. Did anything move that you did not move? Did you search for something? Is the size at rest right?

## 9. Order of work

`field.patch` has one author at a time. Package 1 writes every hook, so 2, 3, 4 and 5 change only files of their own and can run side by side. If one of them needs a further hook, it stops and says so; the hook is added between packages.

1. **The field, usable every day** (one builder). First v26.04 builds and its 154 tests pass, and **stock niri's overview with 12 windows is measured on the Predator**: it draws scaled live windows already. If it loses frames, package 2 comes before the comfort parts. Then the pure functions, `arrange()` without movement, the springs, hits, Tab, numbers, pair, wide, dialogs, fullscreen, who gets the keys, refused moves and resizes, config, install.
   From afar for now: niri's own column of Flares, with arrows, Enter and Escape already ours, because niri's Down looks for a window below first (layout/monitor.rs:773-777) and would swap for ever. Resting text may still flicker, and Super+drag moves only dialogs.
2. **Sharp and fast.** Kept pictures, pace, drawn tests, meter, the numbers of 6 and 8, or the first step of 6.5.
3. **The three distances.** Row and grid, straight way in, pinch and fingers, delete and undo, drag to a home and to a Flare, the step to the world.
4. **Astrid's hand.** Hold, let go, Escape, `halt`, `desk`.
5. **The shell.** Names from afar, the Line's sentences, hits, the mark over fullscreen, the world's surface.
6. **It remembers.** The helper `flares`.
7. **The proof.** All numbers again on the Predator, then the person's hour.

Each package ships as a snapshot; going back is one restart.

## 10. What we leave out, and where this can be wrong

- **A layout space of our own**, and stock niri driven over IPC (no zoom per window, one round trip late, dead when the helper hangs).
- **Taking niri's scrolling layout out of the source.** PLAN section 3 says "taken out". It stays as untouched code whose only job is to hold a fullscreen window; taking it out would mean rebuilding fullscreen and a much larger patch. Nothing of it can be seen or reached.
- **Real input into resting windows.** Popups, input regions, input methods and pointer locks would each need changes; one click replaces all of it.
- Resizing by hand (dialogs too), "maximize", tabs, preset widths, a floating layer beside the field, moving the pointer. Hiding, paging or piling many things.
- Fixed places for Flares that survive a deletion: the grid closes up, as a list does.
- Saving what is inside programs. Touch screens and more than two screens (PLAN: not in the first version). The content of the world (phase 5).

1. **5.6 px at rest may disappoint** after the concept page. Super+R is the answer, and terminals have it from the start, at the price of re-wrapping. A pair is worse still: 3.2 px.
2. **240 Hz on the Intel chip is not proven.** Package 1 and package 2 decide it. A program that keeps the chip busy with one long job can still make us late.
3. **The floating space carries our whole weight**, while niri treats it as the side case: bugs there hit us first. The quiet danger of a new version is a changed order of keyboard, refresh and draw; `settles`, "the right one comes after closing" and the size tests are the net.
4. **Windowed fullscreen** is proven for size and state by niri's own test, not for every game: a program that watches the bounds may still react.
5. **Her last letters** after letting go (5) depend on Smithay. If they cannot be cut to under 5, typing must go through the engine instead of `wtype`.
6. **Who asked for a window** is partly a guess; some programs ignore a valid token (handlers/mod.rs:792-798). A wrong guess must end at rest, never in the keys.
7. **The empty home** may look like a hole. The other way, exchanging places, is one function; decide after an hour.
8. All line counts are estimates.
