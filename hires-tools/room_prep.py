"""Prepare SDXL inputs for one room: the background alone, and the background with each cel
composited in place (respecting the priority screen, as the engine draws it).

usage: room_prep.py PIC.png PRIORITY.png DUMP_DIR CELS.json OUT_DIR
CELS.json: [{"view": 12, "loop": 0, "cel": 0, "x": 120, "y": 93, "priority": 10}, ...]  (x, y = top left)
Picture area is rows 10..199 (below the status line). Writes OUT_DIR/bg.png and OUT_DIR/v{view}_l{loop}_c{cel}.png
at 1280x760 plus OUT_DIR/cels.json with each cel's drawn-pixel mask file.
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

pic_path, prio_path, dump_dir, cels_path, out_dir = sys.argv[1:6]
os.makedirs(out_dir, exist_ok=True)
TOP = 10
pic = np.asarray(Image.open(pic_path).convert('RGB')).copy()
prio = np.asarray(Image.open(prio_path).convert('L')).astype(int) // 17


def prepare(rgb_low):
    area = Image.fromarray(rgb_low[TOP:200])
    big = area.resize((1280, 760), Image.NEAREST)
    # merge the EGA dither checkerboards into flat mixed colours, soften the pixel steps
    return big.filter(ImageFilter.GaussianBlur(float(os.environ.get('PREP_BLUR', '3.0'))))


prepare(pic).save(os.path.join(out_dir, 'bg.png'))
cels = json.load(open(cels_path))
for c in cels:
    cel = np.asarray(Image.open(os.path.join(dump_dir, 'view_%03d' % c['view'],
                                             'loop_%02d_cel_%02d.png' % (c['loop'], c['cel']))).convert('RGBA'))
    h, w = cel.shape[:2]
    comp = pic.copy()
    mask = np.zeros((200, 320), np.uint8)
    for yy in range(h):
        for xx in range(w):
            X, Y = c['x'] + xx, c['y'] + yy
            if 0 <= X < 320 and TOP <= Y < 200 and cel[yy, xx, 3] and c['priority'] >= prio[Y, X]:
                comp[Y, X] = cel[yy, xx, :3]
                mask[Y, X] = 255
    name = 'v%d_l%d_c%d' % (c['view'], c['loop'], c['cel'])
    prepare(comp).save(os.path.join(out_dir, name + '.png'))
    Image.fromarray(mask).save(os.path.join(out_dir, name + '_mask.png'))
    c['name'] = name
    c['w'], c['h'] = w, h
json.dump(cels, open(os.path.join(out_dir, 'cels.json'), 'w'), indent=1)
print('background +', len(cels), 'cel composites in', out_dir)
