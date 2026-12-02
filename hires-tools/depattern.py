"""Remove the leftover checkerboard from a 4x photo-model result (the '2x crops' one) inside the dithered
areas only: at 4x a 1-pixel checkerboard repeats every 8 pixels, and averaging each pixel with the pixels
4 to the right, 4 below and 4 diagonally cancels it exactly while edges soften by one original pixel.
usage: depattern.py IN_4X.png ORIGINAL_320.png OUT.png"""
import sys

import numpy as np
from PIL import Image, ImageFilter

src, orig_path, out_path = sys.argv[1:4]
img = np.asarray(Image.open(src).convert('RGB')).astype(np.float32)
o = np.asarray(Image.open(orig_path).convert('RGB')).astype(np.int32)
key = (o[..., 0] << 16) | (o[..., 1] << 8) | o[..., 2]
m = np.zeros(key.shape, bool)
p, q, r, s = key[:-1, :-1], key[:-1, 1:], key[1:, :-1], key[1:, 1:]
c = (p == s) & (q == r) & (p != q)
m[:-1, :-1] |= c; m[:-1, 1:] |= c; m[1:, :-1] |= c; m[1:, 1:] |= c
m[:10] = False
mask = Image.fromarray(m.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(3))
a = np.asarray(mask.resize((1280, 800), Image.BILINEAR).filter(ImageFilter.GaussianBlur(2))).astype(np.float32)[..., None] / 255

pad = np.pad(img, ((2, 2), (2, 2), (0, 0)), mode='edge')
# centred 2-tap averages 4 apart in x and in y (taps at -2 and +2): cancels the period-8 pattern
h, w = img.shape[:2]
ax = (pad[2:2 + h, 0:w] + pad[2:2 + h, 4:4 + w]) / 2
padx = np.pad(ax, ((2, 2), (0, 0), (0, 0)), mode='edge')
flat = (padx[0:h] + padx[4:4 + h]) / 2
out = img * (1 - a) + flat * a
Image.fromarray(out.round().clip(0, 255).astype(np.uint8)).save(out_path)
print('wrote', out_path)
