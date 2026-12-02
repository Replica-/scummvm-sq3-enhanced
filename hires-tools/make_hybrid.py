"""Backgrounds without the smudges, still all photo model: the photo model on the original (dithered) art
everywhere, except on the patches the original shades with 2x2 checkerboard dithering - which the photo
model reads as noise and smears - where the photo model's rendering of the undithered art is used. The
patches are found in the original picture, grown a little and feathered, so there is no visible join.
usage: make_hybrid.py DITHERED_DIR UNDITHERED_DIR ORIGINAL_PICS_DIR OUT_DIR"""
import glob
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

DITH, UND, ORIG, OUT = sys.argv[1:5]
os.makedirs(OUT, exist_ok=True)
TOP = 10


def checker_mask(rgb):
    """1 where the original pixel is part of a 2x2 checkerboard of two colours."""
    a = rgb.astype(np.int32)
    key = (a[..., 0] << 16) | (a[..., 1] << 8) | a[..., 2]
    m = np.zeros(key.shape, bool)
    p, q, r, s = key[:-1, :-1], key[:-1, 1:], key[1:, :-1], key[1:, 1:]
    c = (p == s) & (q == r) & (p != q)
    m[:-1, :-1] |= c
    m[:-1, 1:] |= c
    m[1:, :-1] |= c
    m[1:, 1:] |= c
    return m


done = 0
shares = []
for p in sorted(glob.glob(os.path.join(DITH, 'pic_*.png'))):
    name = os.path.basename(p)
    orig = np.asarray(Image.open(os.path.join(ORIG, name)).convert('RGB'))
    m = checker_mask(orig).astype(np.uint8) * 255
    m[:TOP] = 0
    # grow by a pixel (the smear reaches a little past the dither), enlarge to 4x, feather
    mask = Image.fromarray(m).filter(ImageFilter.MaxFilter(3))
    mask = mask.resize((1280, 800), Image.BILINEAR).filter(ImageFilter.GaussianBlur(3))
    a = np.asarray(mask).astype(np.float32)[..., None] / 255.0
    d = np.asarray(Image.open(p).convert('RGB')).astype(np.float32)
    u = np.asarray(Image.open(os.path.join(UND, name)).convert('RGB')).astype(np.float32)
    out = d * (1 - a) + u * a
    full = Image.fromarray(out.round().clip(0, 255).astype(np.uint8)).convert('RGBA')
    full.save(os.path.join(OUT, name))
    shares.append((float(a.mean()), name))
    done += 1
shares.sort(reverse=True)
print(done, 'pictures; most mended:', ', '.join('%s %.0f%%' % (n[4:7], s * 100) for s, n in shares[:8]))
