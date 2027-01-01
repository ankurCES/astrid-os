"""A title in 4 seconds: a line of light opens, the letters stand up on it one after the other, a light runs over them, then it holds still to be read."""
import sys; sys.path.append('/usr/share/astrid/skills/blender'); from basics import *

TITLE, UNDER, LIGHT = 'ASTRID', 'made on this computer', '#ff7a2f'

blank(4)
metal = material('Metal', '#cfd3da', .25, 1); word = letters(TITLE, size=1, depth=.22, bevel=.018, mat=metal, gap=1.12)
low, high = box(word); half = (high.x - low.x) / 2 + .15
bar = cube('Bar', (2 * half, .3, .025), (0, 0, -.03), material('Bar', LIGHT, glow=5))
soft = material('Under', '#d6d8dc', 1); soft.surface_render_method = 'BLENDED'; under = text(UNDER, 'Noto Sans:medium', .17, 0, 0, soft, (0, 0, -.3), 1.25)
cube('Wall', (40, .1, 24), (0, 5, 0), material('Wall', '#15171d', .9))

# The camera sees everything as it stands at the end, and comes 6 percent closer during the whole film: never quite still, never in the way
cam, aim = camera(word + [bar, under], above=6, lens=50, room=1.35); start = cam.location.copy()
key(cam, 'location', (1, start), (120, aim.location + (start - aim.location) * .94, 'linear'))

# Flat metal shows what is behind the camera, so there hangs a big light card. Edge gives the letters a rim in the color of the line, Glow parts them from the wall
world('studio', .1, back='#030406')
lamp('Card', (-3, start.y, 2.5), (0, 0, .3), 500, 5); lamp('Edge', (0, 3.5, 4), (0, 0, .3), 350, 1, LIGHT, wide=6); lamp('Glow', (0, 3, -3), (0, 5, .5), 90, 2, '#7f9dd6')
# Run passes behind the camera and is seen in the letters as in a mirror, so its way is twice as long as the word
run = lamp('Run', (-3 * half, start.y, 0), (-3 * half, 0, 0), 150, 5, wide=.6)

# Each letter lies on its back and swings up in 16 frames, a little too far and back, 3 frames after the one before
key(bar, 'scale.x', (4, 0), (24, 1, 'out'))
for i, o in enumerate(word):
    a = 18 + 3 * i; key(o, 'rotation_euler.x', (a, 0), (a + 16, radians(90), 'over')); key(o, 'scale', (a - 1, (0, 0, 0)), (a, (1, 1, 1), 'hold'))
there = 18 + 3 * len(word) + 16
key(soft.node_tree.nodes['Principled BSDF'].inputs['Alpha'], 'default_value', (there - 6, 0), (there + 10, 1))
key(run, 'location.x', (there, -3 * half), (there + 30, 3 * half, 'linear'))
bloom(.4)
check()
