"""Install a redrawn room: background as pic_NNN.png and each in-scene cel redraw as a view replacement.

usage: room_install.py IN_DIR OUT_DIR HIRES_DIR PIC_ID
IN_DIR has cels.json and the <name>_mask.png files from room_prep.py; OUT_DIR the SDXL results
(bg.png, <name>.png). Rows 10..199 of the 320x200 screen map to the 1280x760 redraws.
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

in_dir, out_dir, hires_dir, pic_id = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
TOP, S = 10, 4

def load_area(path):
    return Image.open(path).convert('RGB').resize((1280, 760), Image.LANCZOS)

bg = load_area(os.path.join(out_dir, 'bg.png'))
full = Image.new('RGBA', (1280, 800), (0, 0, 0, 255))
full.paste(bg, (0, TOP * S))
full.save(os.path.join(hires_dir, 'pic_%03d.png' % pic_id))

cels = json.load(open(os.path.join(in_dir, 'cels.json')))
done = 0
for c in cels:
    res_path = os.path.join(out_dir, c['name'] + '.png')
    if not os.path.exists(res_path):
        continue
    redraw = Image.new('RGB', (1280, 800))
    redraw.paste(load_area(res_path), (0, TOP * S))
    mask_low = Image.open(os.path.join(in_dir, c['name'] + '_mask.png')).convert('L')
    # 4x mask of the pixels the cel really covered, edges softened by about half an original pixel
    mask = mask_low.resize((1280, 800), Image.NEAREST).filter(ImageFilter.GaussianBlur(1.5))

    x0, y0 = (c['x'] - 1) * S, (c['y'] - 1) * S
    box = (x0, y0, x0 + (c['w'] + 2) * S, y0 + (c['h'] + 2) * S)
    rgb = redraw.crop(box)
    alpha = mask.crop(box)
    out = rgb.convert('RGBA')
    out.putalpha(alpha)
    d = os.path.join(hires_dir, 'view_%03d' % c['view'])
    os.makedirs(d, exist_ok=True)
    out.save(os.path.join(d, 'loop_%02d_cel_%02d.png' % (c['loop'], c['cel'])))
    done += 1
print('pic_%03d.png +' % pic_id, done, 'cels installed in', hires_dir)
