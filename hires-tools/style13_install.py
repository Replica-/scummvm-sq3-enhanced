"""Install room 1 in style 13 (pixel-art-xl 0.65) into its own hires folder, on a 2x pixel grid in true colour.
usage: style13_install.py SCRATCH HIRES_DIR"""
import glob
import os
import subprocess
import sys

import numpy as np
from PIL import Image

S, H = sys.argv[1], sys.argv[2]
py = [sys.executable, '-I']
here = os.path.dirname(os.path.abspath(__file__))
os.makedirs(H, exist_ok=True)
GRID = 2  # one art pixel = 2x2 screen pixels at 1280x800


def pixelize_rgba(path):
    im = np.asarray(Image.open(path).convert('RGBA')).astype(np.float32) / 255.0
    h, w = im.shape[:2]
    h2, w2 = h // GRID, w // GRID
    im = im[:h2 * GRID, :w2 * GRID]
    a = im[..., 3:4]
    prem = im[..., :3] * a
    blk = lambda x: x.reshape(h2, GRID, w2, GRID, -1).mean(axis=(1, 3))
    pa, pc = blk(a), blk(prem)
    rgb = np.where(pa > 1e-4, pc / np.maximum(pa, 1e-4), 0)
    alpha = (pa >= 0.5).astype(np.float32)
    small = np.dstack([rgb, alpha]).clip(0, 1)
    out = np.repeat(np.repeat(small, GRID, axis=0), GRID, axis=1)
    full = np.zeros((h, w, 4), np.float32)
    full[:h2 * GRID, :w2 * GRID] = out
    Image.fromarray((full * 255).astype(np.uint8), 'RGBA').save(path)


# in-place cels (hatch, floor object) cut from the pxl065 tiles, and the merged background
subprocess.check_call(py + [os.path.join(here, 'room_hd_install.py'), os.path.join(S, 'room2_hd'),
                            os.path.join(S, 'variants', 'pxl065'), H, '2'])
# background: the same pxl065 merge on the 2x grid (picture area starts at y = 40)
bg = Image.open(os.path.join(H, 'pic_002.png')).convert('RGB').crop((0, 40, 1280, 800))
bg = bg.resize((1280 // GRID, 760 // GRID), Image.BOX).resize((1280, 760), Image.NEAREST)
full = Image.new('RGBA', (1280, 800), (0, 0, 0, 255))
full.paste(bg, (0, 40))
full.save(os.path.join(H, 'pic_002.png'))

# Roger: walk (view 0) and climb-out (view 11), keyed off green
for view, sd_in, sd_out in ((0, 'sd_in_all', 'sd13_v0'), (11, 'sd_in_v11', 'sd13_v11')):
    subprocess.check_call(py + [os.path.join(here, 'install_hires.py'), 'D:/development/sq3/dump/view_%03d' % view,
                                os.path.join(S, sd_in), os.path.join(S, sd_out), os.path.join(H, 'view_%03d' % view)])

n = 0
for p in glob.glob(os.path.join(H, 'view_*', '*.png')):
    pixelize_rgba(p)
    n += 1
print('style 13 installed in', H, '-', n, 'sprite frames on a', GRID, 'x grid')
