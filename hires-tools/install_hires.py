"""Key SDXL redraws off their green backdrop and install them as 4x replacements.

usage: install_hires.py SPRITE_DIR SD_IN SD_OUT HIRES_VIEW_DIR
  SPRITE_DIR     the dumped view (original cels, for the outline)
  SD_IN          prepared inputs (placement.json)
  SD_OUT         SDXL outputs named like the cels
  HIRES_VIEW_DIR where loop_LL_cel_CC.png replacements go (e.g. hires/view_000)
Each replacement is (w + 2) x (h + 2) original pixels at 4x: the cel plus one pixel of margin
all round, so the redraw may spill just past the old outline. The engine centres it on the cel.
"""
import glob
import json
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

sprite_dir, sd_in, sd_out, dst_dir = sys.argv[1:5]
place = json.load(open(os.path.join(sd_in, 'placement.json')))
os.makedirs(dst_dir, exist_ok=True)
SCALE = 4

count = 0
for out in sorted(glob.glob(os.path.join(sd_out, 'loop_*_cel_*.png'))):
    name = os.path.splitext(os.path.basename(out))[0]
    p = place[name]
    s = p['scale']
    orig = Image.open(os.path.join(sprite_dir, name + '.png')).convert('RGBA')

    # silhouette of the original, widened by about one original pixel, soft edged
    mask = Image.new('L', (832, 1216), 0)
    mask.paste(orig.getchannel('A').resize((p['w'] * s, p['h'] * s), Image.NEAREST), (p['x'], p['y']))
    mask = mask.filter(ImageFilter.MaxFilter(2 * (s // 2) + 1)).filter(ImageFilter.GaussianBlur(6))
    sil = np.asarray(mask).astype(np.float32) / 255.0

    a = np.asarray(Image.open(out).convert('RGB')).astype(np.float32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    greenness = g - np.maximum(r, b)
    alpha = np.clip((55.0 - greenness) / 30.0, 0.0, 1.0) * sil
    # shrink the edge a little so no backdrop colour survives on the rim
    alpha_img = Image.fromarray((alpha * 255).astype(np.uint8), 'L').filter(ImageFilter.MinFilter(5))
    alpha = np.asarray(alpha_img).astype(np.float32) / 255.0
    # despill: green may not exceed the brighter of red and blue
    g = np.minimum(g, np.maximum(r, b))
    rgba = np.dstack([r, g, b, alpha * 255]).clip(0, 255).astype(np.uint8)
    cut = Image.fromarray(rgba, 'RGBA')

    box = (p['x'] - s, p['y'] - s, p['x'] + (p['w'] + 1) * s, p['y'] + (p['h'] + 1) * s)
    cut = cut.crop(box).resize(((p['w'] + 2) * SCALE, (p['h'] + 2) * SCALE), Image.LANCZOS)
    cut.save(os.path.join(dst_dir, name + '.png'))
    count += 1
print(count, 'replacements in', dst_dir)
