"""A thing turns once on a studio floor, 6 seconds, and can be played in a circle. Put a file in MODEL, or keep the mug."""
import sys; sys.path.append('/usr/share/astrid/skills/blender'); from basics import *

MODEL = ''          # such as '~/Downloads/chair.glb'
WALL = '#d9d4cc'

def mug():
    hold = add('Mug'); glaze = material('Glaze', '#1f5f6b', .12, coat=.5); clay = material('Clay', '#c9a27c', .8)
    turned('Foot', [(0, 0), (.33, 0), (.365, .04), (.38, .2)], mat=clay, parent=hold)
    turned('Body', [(.38, .2), (.38, .92), (.365, .95), (.35, .95), (.34, .92), (.34, .12), (.3, .07), (0, .06)], mat=glaze, parent=hold)
    tube('Handle', [(.35, 0, .78), (.62, 0, .74), (.6, 0, .36), (.35, 0, .26)], .09, glaze, hold); return hold

blank(6)
thing = model(MODEL) if MODEL else mug()
studio(1, WALL)
camera([thing], above=14, lens=85, room=1.3, sharp=8, turns=True)
# Frame 181 looks like frame 1 but is not in the film, so the turn has no stop when it repeats
key(thing, 'rotation_euler.z', (1, radians(30)), (181, radians(390), 'linear'))
check()
