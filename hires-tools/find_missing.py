"""Find things the game shows that the hi-res screen lost: compare each shot_NNNN.png (4x), shrunk
back to 320x200, with low_NNNN.png (what the game drew). Big, solid differences are suspects.
usage: find_missing.py SHOTS_DIR [OUT.png]"""
import glob
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

d = sys.argv[1]
rows = []
for lo_path in sorted(glob.glob(os.path.join(d, 'low_*.png'))):
    n = lo_path[-8:-4]
    hi_path = os.path.join(d, 'shot_%s.png' % n)
    if not os.path.exists(hi_path):
        continue
    lo = np.asarray(Image.open(lo_path).convert('RGB')).astype(int)
    hi = np.asarray(Image.open(hi_path).convert('RGB').resize((320, 200), Image.BOX)).astype(int)
    bad = (np.abs(lo - hi).sum(axis=2) > 180)[10:]  # below the status line
    # 8x8 blocks where most pixels are badly off: something there is not shown (or shown wrong)
    B = 8
    h, w = bad.shape[0] // B * B, bad.shape[1] // B * B
    frac = bad[:h, :w].reshape(h // B, B, w // B, B).mean(axis=(1, 3))
    for by, bx in zip(*np.nonzero(frac > 0.5)):
        rows.append((int(frac[by, bx] * 64), n, bx * B, by * B + 10, bx * B + B, by * B + 10 + B))
rows.sort(reverse=True)
seen = set()
picked = []
for r in rows:
    key = (r[2] // 16, r[3] // 16)
    if key in seen:
        continue
    seen.add(key)
    picked.append(r)
for area, n, x0, y0, x1, y1 in picked[:20]:
    print('shot %s: %d px differ in (%d,%d)-(%d,%d)' % (n, area, x0, y0, x1, y1))
if len(sys.argv) > 2 and picked:
    tiles = []
    for area, n, x0, y0, x1, y1 in picked[:8]:
        lo = Image.open(os.path.join(d, 'low_%s.png' % n)).convert('RGB').resize((1280, 800), Image.NEAREST)
        hi = Image.open(os.path.join(d, 'shot_%s.png' % n)).convert('RGB')
        cx, cy = (x0 + x1) * 2, (y0 + y1) * 2
        box = (max(0, cx - 200), max(0, cy - 150), max(0, cx - 200) + 400, max(0, cy - 150) + 300)
        t = Image.new('RGB', (800, 320), (20, 20, 20))
        t.paste(lo.crop(box), (0, 20))
        t.paste(hi.crop(box), (400, 20))
        ImageDraw.Draw(t).text((4, 4), 'shot %s  original | hi-res' % n, fill=(255, 255, 0))
        tiles.append(t)
    sheet = Image.new('RGB', (1600, 320 * ((len(tiles) + 1) // 2)))
    for i, t in enumerate(tiles):
        sheet.paste(t, ((i % 2) * 800, (i // 2) * 320))
    sheet.save(sys.argv[2])
