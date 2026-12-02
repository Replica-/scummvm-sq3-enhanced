"""Find where the 4x shots differ from the plain enlarged original (the replaced sprites) and
make before/after close-ups.  usage: ingame_compare.py SHOTS OUT.png N"""
import glob
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

shots, out, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
pairs = []
for hi_path in sorted(glob.glob(os.path.join(shots, 'shot_*.png'))):
    lo_path = hi_path.replace('shot_', 'low_')
    hi = Image.open(hi_path).convert('RGB')
    lo = Image.open(lo_path).convert('RGB').resize(hi.size, Image.NEAREST)
    diff = np.abs(np.asarray(hi).astype(int) - np.asarray(lo).astype(int)).sum(axis=2) > 40
    ys, xs = np.nonzero(diff)
    if len(xs) < 200:
        continue
    cx, cy = int(np.median(xs)), int(np.median(ys))
    pairs.append((hi_path, lo, hi, cx, cy))

# spread the picks over the walk
if len(pairs) > n:
    idx = np.linspace(0, len(pairs) - 1, n).round().astype(int)
    pairs = [pairs[i] for i in idx]

CW, CH, Z = 150, 190, 2
try:
    font = ImageFont.truetype('arial.ttf', 20)
except OSError:
    font = ImageFont.load_default()
pad, label = 12, 30
W = pad + len(pairs) * (CW * Z + pad)
H = label + 2 * (CH * Z + label) + pad
sheet = Image.new('RGB', (W, H), (30, 30, 36))
d = ImageDraw.Draw(sheet)
d.text((pad, 6), 'Original sprite (game at 4x)', fill=(230, 230, 230), font=font)
d.text((pad, label + CH * Z + 6 + label - 24), 'SDXL 0.5 replacement in the running game', fill=(230, 230, 230), font=font)
for i, (path, lo, hi, cx, cy) in enumerate(pairs):
    box = (cx - CW // 2, cy - CH // 2, cx + CW // 2, cy + CH // 2)
    x = pad + i * (CW * Z + pad)
    sheet.paste(lo.crop(box).resize((CW * Z, CH * Z), Image.NEAREST), (x, label))
    sheet.paste(hi.crop(box).resize((CW * Z, CH * Z), Image.NEAREST), (x, 2 * label + CH * Z))
sheet.save(out)
print(out, sheet.size, [os.path.basename(p[0]) for p in pairs])
