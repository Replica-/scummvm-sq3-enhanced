"""E1 again with the original's lost details back: klein starts from a mix of E1 and the plain original, and is told what went missing.
usage: klein_restore.py OUTDIR      inputs and OUTDIR/jobs.json (then klein_run.py, detail_check.py)"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

from klein_pixel import LOOK, SCENE
from klein_pixel_e import POD

R = 'D:/development/sq3/results/'
LOST = (' Keep all of these details of the picture: the two upright posts have a bright cyan left edge, a very dark right side and a copper brown '
        'right edge; thick black shadow gaps under each wall shelf; a thin blue rim light along the top edge of the black foreground; a teal glass '
        'panel with orange streaks in the blue frame; dark red round spots on the brown heaps and a pile of steel blue scrap metal pieces in the dark hollow of the left heap; dark grey frame round the pod window; '
        'the whole underside of the white pod is solid pitch black shadow, only three thin dark blue cables show in it, no struts, no grey hull there.')
JOBS = {'R1_mix35': (0.35, 4242), 'R2_mix55': (0.55, 4242), 'R3_mix75': (0.75, 4242), 'R4_mix55_heaps': (0.55, 4242), 'R5_mix75_heaps': (0.75, 4242),
        'R6_under': (0.7, 4242), 'R7_under': (0.7, 99), 'R8_under': (0.55, 4242),
        'S1_under': (0.7, 4242), 'S2_under': (0.55, 4242)}
# what neither E1 nor the cleaned original has any more, from the game's own pixels: (colour, 320x180 box, paint)
FIX = [((0, 0, 0), (95, 104, 192, 142), (0, 0, 0)),                      # under the pod: black...
       ((0, 0, 170), (110, 108, 186, 138), (44, 84, 150)),               # ...with thin blue cables
       ((85, 85, 255), (45, 72, 86, 100), (70, 108, 160)),               # blue scrap in the left heap's hollow
       ((170, 0, 0), (8, 50, 94, 84), (140, 42, 30)), ((170, 0, 0), (230, 76, 320, 112), (140, 42, 30))]  # red spots


def fix(im):
    o = np.asarray(Image.open(R + 'klein-pixel3/full_original.png').convert('RGB').resize((320, 180), Image.NEAREST))
    p = Image.open(R + 'klein-fine/s_4x-UltraSharp.png').convert('RGB').crop((0, 0, 1280, 720)).resize((320, 180), Image.BOX)
    dark = np.asarray(p).max(-1) < 90  # the hatch over the window is a sprite: only where the scene itself is dark
    for key, (x0, y0, x1, y1), paint in FIX:
        m = np.zeros((180, 320), bool)
        m[y0:y1, x0:x1] = (o[y0:y1, x0:x1] == key).all(-1)
        if key == (0, 0, 0):
            m &= dark
        if key in ((85, 85, 255), (170, 0, 0)):  # whole pieces only: the loose specks are dithering
            p = np.pad(m, 1)
            near = sum(p[1 + dy:181 + dy, 1 + dx:321 + dx].astype(int) for dy in (-1, 0, 1) for dx in (-1, 0, 1))
            m &= near >= 5
        a = Image.fromarray((m * 255).astype(np.uint8)).resize((1920, 1080), Image.BICUBIC).filter(ImageFilter.GaussianBlur(2))
        im.paste(paint, (0, 0), a)
    return im


if __name__ == '__main__':
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    e1 = Image.open(R + 'klein-pixel3/raw_E1_same_style.png').convert('RGB')
    plain = Image.open(R + 'klein-fine/s_4x-UltraSharp.png').convert('RGB').resize(e1.size, Image.LANCZOS)
    jobs = []
    for k, (mix, seed) in JOBS.items():
        if os.path.exists('%s/raw_%s.png' % (out, k)):
            continue
        f = '%s/in_%s.png' % (out, k)
        im = Image.blend(e1, plain, mix)
        (fix(im) if 'under' in k else im).save(f)
        jobs.append({'image': f, 'out': '%s/raw_%s.png' % (out, k), 'seed': seed, 'prompt': LOOK + SCENE + '.' + POD + LOST, 'strength': 0.8, 'exact': True})
    json.dump(jobs, open(out + '/jobs.json', 'w'), indent=1)
