"""A 1280x768 room render -> pixel art of 2x2 screen pixels (the size of Roger's), installed as pic_NNN.png.

usage: klein_room.py RENDER.png PICID DST_SET [COLOURS]
"""
import sys
import numpy as np
from PIL import Image
sys.path.insert(0, 'D:/development/sq3/hires-tools')
from klein_install import make_palette, shrink

raw, pic, dst = sys.argv[1], int(sys.argv[2]), sys.argv[3]
colours = int(sys.argv[4]) if len(sys.argv) > 4 else 96
a = np.asarray(Image.open(raw).convert('RGB')).astype(np.float32)[:760, :1280]
assert a.shape == (760, 1280, 3), a.shape
np.random.seed(1)
small, _ = shrink(a, np.ones(a.shape[:2], bool), make_palette(a.reshape(-1, 3), colours), 640, 380, 1.15)
full = np.zeros((800, 1280, 3), np.uint8)
full[40:] = np.repeat(np.repeat(small, 2, 0), 2, 1)
Image.fromarray(full).save('%s/pic_%03d.png' % (dst, pic))
print('pic', pic, len(np.unique(small.reshape(-1, 3), axis=0)), 'colours')
