"""Install room 1 as option 55: Scale4x (EPX) of the undithered original background, and Scale4x of every
room 1 sprite cel, into its own hires folder.
usage: scale4x_install.py HIRES_DIR"""
import glob
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pixtools  # noqa: E402
import room_hd  # noqa: E402

H = sys.argv[1]
SQ3 = 'D:/development/sq3'
VIEWS = (0, 11, 12, 36)
KEY = (255, 0, 254)  # stands in for transparency while scaling; no EGA colour is this

# background: the picture area starts at y = 10 (40 at 4x)
pic = Image.open(SQ3 + '/pics/pic_002.png').convert('RGB')
und = Image.fromarray(room_hd.undither(np.asarray(pic))[room_hd.TOP:200])
bg = pixtools.scale4x(und)
assert bg.size == (1280, 760), bg.size
os.makedirs(H, exist_ok=True)
full = Image.new('RGBA', (1280, 800), (0, 0, 0, 255))
full.paste(bg, (0, 40))
full.save(os.path.join(H, 'pic_002.png'))


def scale4x_rgba(im):
    a = np.asarray(im.convert('RGBA'))
    rgb = a[..., :3].copy()
    rgb[a[..., 3] < 128] = KEY
    big = np.asarray(pixtools.scale4x(Image.fromarray(rgb)))
    alpha = np.where(np.all(big == KEY, axis=-1), 0, 255).astype(np.uint8)
    return Image.fromarray(np.dstack([big, alpha]), 'RGBA')


n = 0
for v in VIEWS:
    out = os.path.join(H, 'view_%03d' % v)
    os.makedirs(out, exist_ok=True)
    for p in glob.glob(os.path.join(SQ3, 'dump', 'view_%03d' % v, 'loop_*_cel_*.png')):
        scale4x_rgba(Image.open(p)).save(os.path.join(out, os.path.basename(p)))
        n += 1
print('option 55 installed in', H, '-', n, 'sprite frames')
