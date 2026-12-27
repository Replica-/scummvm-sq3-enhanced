"""Roger's other animations in the look of the chosen walk (B): canvases and klein pixel art jobs.

usage: roger_rest.py prep WORK SRC FRAMES...     FRAMES: VIEW, VIEW:LOOP or VIEW:LOOP:CEL
SRC: hd (the present painted cel) or ega (the game's own cel, blond). Writes WORK/in/V_L_C.png, WORK/jobs.json, WORK/place.json.
"""
import glob
import json
import os
import re
import sys

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
SQ3 = 'D:/development/sq3/'
KEYS = {'green': (0, 177, 64), 'blue': (0, 64, 200)}
SIDE = 'seen from the side'
# what he is doing, by view:loop or view
POSE = {
    '11': 'seen from the front, standing with his legs spread wide apart, keeping his balance',
    '13': 'seen from the side, sitting in a rusty purple metal bucket, his legs inside it',
    '14': SIDE + ', diving head first to the right', '14:0:0': SIDE + ', standing, shading his eyes with his hand, his solid black shadow beside him',
    '14:0:1': SIDE + ', bent forward, his hand on his forehead', '14:0:4': SIDE + ', curled up, falling head first',
    '14:0:5': 'only his head and hands showing', '14:0:6': 'only the top of his blond head showing',
    '16': SIDE + ', lying flat, his body stretched out straight, crawling through a low gap',
    '17': 'tumbling through the air, his arms and legs flung out', '17:0:0': SIDE + ', stepping off a ledge into the air',
    '17:2:0': 'seen from the front, shouting, one leg raised', '17:2:5': 'seen from the front, upside down in the air, his head at the bottom, legs up',
    '17:2:4': 'upside down in the air, his head at the bottom, legs up', '17:2:3': 'upside down in the air, his head at the bottom, legs up',
    '17:3:0': 'seen from behind, one leg raised', '17:3:3': 'upside down in the air, his head at the bottom, legs up',
    '17:3:4': 'upside down in the air, his head at the bottom, legs up', '17:3:5': 'seen from behind, upside down in the air, his head at the bottom, legs up',
    '19': 'seen from behind, climbing up, his arms raised above him, one knee bent, the back of his head',
    '21:1': SIDE + ', climbing down into a hole, only his upper body showing', '21:1:0': SIDE + ', crouching on his knees, reaching down',
    '21:1:5': 'only his head and shoulders showing', '21:1:6': 'only his head showing', '21:1:7': 'only the top of his blond hair showing',
    '22': SIDE + ', sitting in the black seat of a light grey one-man grabber vehicle with a control box, a black pole, a warning lamp on top and tracks below',
    '23': SIDE + ', small, driving a light grey one-man grabber vehicle with a black pole, a warning lamp on top and tracks below',
    '24:0': 'seen from the front, standing, startled, his mouth open', '24:1': 'seen from the front, his head and hands at the top, a gap, and his legs below, the middle of his body missing',
    '24:2': 'seen from above, falling, parts of his body missing', '24:3': SIDE + ', on his hands and knees, getting up to a kneel',
    '25': 'driving a light grey one-man grabber vehicle seen from outside, a black pole with a warning lamp beside him, a dark round hatch and a row of rivets',
    '26': 'driving a light grey one-man grabber vehicle seen from outside, only his head above the hull, a black pole with a warning lamp beside him and a row of rivets',
    '25:2': 'seen from behind, sitting in a light grey one-man grabber vehicle: only the back of his blond head shows above a big round black seat back, no face, no body; the light grey hull frames the seat back, a thin black pole with a warning lamp curves over him, a row of rivets below',
    '26:2': 'seen from the front, driving a light grey one-man grabber vehicle: only his head shows above a tall plain light grey metal hull which hides all of his body, no arms, no chest; a grey pole with a warning lamp curves over him, a row of rivets below',
    '22:2': SIDE + ', sitting bent forward with his head down in the black seat of a light grey one-man grabber vehicle, a big smooth rounded light grey hull in front of him, a thick black pole',
    '17:3:1': 'seen from behind, falling away, the back of his head, his arms flung out', '17:3:2': 'upside down in the air, his head at the bottom, his mouth open, his arms up',
    '750:1:0': 'thrown on his back, his blond head low on the left, his legs up in the air on the right',
    '35:0': SIDE + ', sliding down feet first, leaning back', '35:1': SIDE + ', sitting in splashing water',
    '192:0': 'seen from behind, standing, one arm raised, the back of his head', '192:0:0': 'seen from behind, standing still, arms at his sides, the back of his head',
    '260': SIDE + ', sitting in the black seat of a light grey one-man grabber vehicle with a control box, a black pole and a warning lamp on top',
    '261': SIDE + ', small, driving a light grey one-man grabber vehicle with a black pole and a warning lamp on top',
    '750:1': 'sitting on the ground, knocked over, leaning back on his hands', '750:2': 'small, tumbling',
    # the rest of the game
    '64:2': SIDE + ', punched and falling over backwards', '64:3': SIDE + ', doubled over, then standing up',
    '76': 'crashing head first, upside down', '76:0:0': 'seen from the front, falling, shouting, his arms raised', '76:1:0': 'seen from the front, falling, shouting, his arms raised', '78:3': 'seen from the front, struggling, a red tentacle wrapped round his body',
    '83:0': 'seen from the front, standing, wearing a small cap', '83:1': 'seen from the front, standing on a grey lift platform',
    '84:0': SIDE + ', standing at a brown wooden cabinet, lifting its lid', '84:1': SIDE + ', a bright green tentacled creature jumping at his face', '84:2': 'staggering, a bright green tentacled creature wrapped round his head',
    '84:3': 'collapsing, a bright green tentacled creature wrapped round his head', '84:4': SIDE + ', lying on the floor on his back',
    '85': SIDE + ', sitting in a green seat, only the upper half of his body, eating fast food from a white paper bag with a red letter M',
    '85:7': 'the upper half of his body, bending over', '213': SIDE + ', sitting in a green seat, only the upper half of his body, eating fast food from a white paper bag with a red letter M',
    '213:7': 'the upper half of his body, bending over',
    '87:0': 'seen from behind, carrying a long pole on his shoulders', '87:1': 'seen from behind, climbing a long pole', '87:3': 'seen from behind, kneeling',
    '88': 'falling through the air, his arms and legs flung out',
    '89:0': 'seen from the front, standing, startled', '89:1': 'seen from the front, falling to pieces, upside down', '89:2': 'broken to pieces, legs up in a red puddle',
    '92:4': SIDE + ', holding out his hand',
    '95:0': 'seen from the front, screaming, his arms thrown up', '95:1': 'seen from behind, his arms thrown up',
    '97': 'very small, running away, his arms thrown up', '99': 'falling forwards through the air, screaming, his arms stretched out',
    '100:0': SIDE + ', throwing something', '103:1': 'seen from behind, in plain light grey janitor overalls, no purple sleeves, taking a framed picture from the wall', '104': SIDE + ', holding a long thin pole in both hands, fencing',
    '105': SIDE + ', close, in plain light grey janitor overalls, no purple sleeves', '109': 'close, walking, in plain light grey janitor overalls, no purple sleeves',
    '110': 'close, walking', '114': 'in plain light grey janitor overalls, no purple sleeves, working with his hands', '117': 'small, running and waving',
    '122': SIDE + ', falling forwards onto the floor', '137:0': SIDE + ', walking, his face green with sickness', '137:1': SIDE + ', his face green with sickness, bending over',
    '138': 'walking, wearing a white chicken hat with a red comb and an orange beak', '138:2': 'seen from the front, walking, wearing a white chicken hat with a red comb, two black eyes and a wide orange beak over his forehead, his own face below it',
    '193:0': 'hurt, his mouth open, holding his chest', '193:0:0': SIDE + ', walking', '193:1': SIDE + ', lying on the floor on his back in a small dark red puddle',
    '199': SIDE + ', standing on a round flat dark teal lift platform with a black rim and small red lamps', '199:6': SIDE + ', stepping up and climbing, one leg raised',
    '257': 'falling away, seen from the front', '288:0': 'seen from the front, his arms spread wide, screaming', '288:1': 'seen from the front, standing shocked',
    '288:2': 'lying on the floor, hurt', '289': SIDE + ', walking, then falling onto his knees and hands', '751': 'sitting on the ground, knocked over, leaning back',
}
PROMPT = ('pixel art. Redraw this game character sprite as 16-bit adventure game pixel art, keeping exactly the same pose, '
          'proportions, position and size. A grown man in his thirties, space janitor, {f}: short golden blonde hair, '
          'natural skin, clean-shaven smooth face, light grey jumpsuit with magenta sleeves, black belt, black boots. '
          'Crisp dark outline, simple clean shading, nothing added, plain flat {k} background')


POSE['25:5'], POSE['26:5'] = POSE['25:2'], POSE['26:2']


def pose(v, l, c):
    for k in ('%d:%d:%d' % (v, l, c), '%d:%d' % (v, l), '%d' % v):
        if k in POSE:
            return POSE[k]
    return 'exactly as shown'


def expand(args):
    out = []
    for a in args:
        p = [int(x) for x in a.split(':')]
        g = 'dump/view_%03d/loop_%s_cel_%s.png' % (p[0], '%02d' % p[1] if len(p) > 1 else '*', '%02d' % p[2] if len(p) > 2 else '*')
        for f in sorted(glob.glob(SQ3 + g)):
            m = re.search(r'loop_(\d+)_cel_(\d+)', f)
            out.append((p[0], int(m.group(1)), int(m.group(2))))
    return out


def source(v, l, c, src):
    """The cel at the 4x size with the hi-res art's one original pixel all round."""
    n = 'view_%03d/loop_%02d_cel_%02d.png' % (v, l, c)
    if src == 'ega':
        import klein_prep
        import roger_frames as rf
        clean = SQ3 + 'work-hair/src/' + n
        im = klein_prep.blonde(Image.open(clean if os.path.exists(clean) else SQ3 + 'dump/' + n).convert('RGBA'))
        big = Image.new('RGBA', (im.width * 4 + 8, im.height * 4 + 8))
        big.paste(im.resize((im.width * 4, im.height * 4), Image.NEAREST), (4, 4))
        return big
    for d in ('results/klein-before/', 'hires-photo-sharp/klein/', 'hires-photo-sharp/'):
        if os.path.exists(SQ3 + d + n):
            return Image.open(SQ3 + d + n).convert('RGBA')


def canvas(im, src):
    cw, ch = (832, 1216) if im.height >= im.width * .9 else (1216, 832)
    k = max(1, min((cw - 40) // im.width, (ch - 40) // im.height))
    a = np.asarray(im).astype(int)
    solid = a[a[..., 3] > 200][:, :3]
    green = ((solid[:, 1] - solid[:, [0, 2]].max(1)) > 40).mean() if len(solid) else 0
    key = 'blue' if green > .004 else 'green'
    big = im.resize((im.width * k, im.height * k), Image.NEAREST if src == 'ega' else Image.BICUBIC)
    if src == 'ega':
        # the blur mixes with the key as before (premultiplied would leave dark rims)
        lay = Image.new('RGB', big.size, KEYS[key])
        lay.paste(big, (0, 0), big)
        lay = lay.filter(ImageFilter.GaussianBlur(k * 4 * .35))
    else:
        lay = Image.new('RGB', big.size, KEYS[key])
        lay.paste(big, (0, 0), big)
    x, y = (cw - big.width) // 2, (ch - big.height) // 2
    bg = Image.new('RGB', (cw, ch), KEYS[key])
    bg.paste(lay, (x, y))
    return bg, dict(k=k, x=x, y=y, w=im.width, h=im.height, cw=cw, ch=ch, key=key)


if __name__ == '__main__':
    work, src = os.path.abspath(sys.argv[2]).replace('\\', '/'), sys.argv[3]
    os.makedirs(work + '/in', exist_ok=True)
    jobs, place, seen, same = [], {}, {}, {}
    for v, l, c in expand(sys.argv[4:]):
        n = '%d_%d_%d' % (v, l, c)
        raw = Image.open(SQ3 + 'dump/view_%03d/loop_%02d_cel_%02d.png' % (v, l, c)).convert('RGBA')
        key = (raw.size, raw.tobytes())
        flip = (raw.size, raw.transpose(Image.FLIP_LEFT_RIGHT).tobytes())
        if key in seen or flip in seen:         # drawn once
            same[n] = [seen.get(key) or seen[flip], key not in seen]
            continue
        seen[key] = n
        bg, place[n] = canvas(source(v, l, c, src), src)
        bg.save('%s/in/%s.png' % (work, n))
        jobs.append(dict(image='%s/in/%s.png' % (work, n), out='%s/raw/%s.png' % (work, n), seed=4242, exact=True,
                         prompt=PROMPT.format(f=pose(v, l, c), k=place[n]['key'])))
    json.dump(jobs, open(work + '/jobs.json', 'w'), indent=1)
    json.dump(place, open(work + '/place.json', 'w'), indent=1)
    json.dump(same, open(work + '/same.json', 'w'), indent=1)
    print(len(jobs), 'to paint,', len(same), 'repeats')
