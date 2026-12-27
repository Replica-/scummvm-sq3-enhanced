"""Take the backdrop's colour off a cut-out's edges (the teal/olive rim left by SDXL's green backdrop, and the
junk colours of half-transparent pixels). Half-transparent pixels, and greenish pixels within RIM px of the
edge, get the hue of the nearest clean solid pixel, at their own brightness (so dark outlines stay dark).
Alpha is left alone. Only for characters without green or cyan at their edges.
usage: despill.py VIEW_DIR [VIEW_DIR ...]   (the originals are kept in VIEW_DIR.spill the first time)"""
import glob
import os
import shutil
import sys

import numpy as np
from PIL import Image

RIM = 3


def shift(a, dy, dx):
    out = np.zeros_like(a)
    h, w = a.shape[:2]
    out[max(dy, 0):h + min(dy, 0), max(dx, 0):w + min(dx, 0)] = a[max(-dy, 0):h + min(-dy, 0), max(-dx, 0):w + min(-dx, 0)]
    return out


def despill(path):
    im = np.asarray(Image.open(path).convert('RGBA')).astype(np.float32)
    rgb, a = im[..., :3], im[..., 3]
    solid = a >= 255
    # backdrop spill: greener than red (a character with no green or cyan parts at its edges, as Roger)
    spill = rgb[..., 1] > rgb[..., 0] + 10
    near = ~solid  # within RIM px of anything not solid
    for _ in range(RIM):
        near = near | shift(near, 1, 0) | shift(near, -1, 0) | shift(near, 0, 1) | shift(near, 0, -1)
    one_in = solid & shift(solid, 1, 0) & shift(solid, -1, 0) & shift(solid, 0, 1) & shift(solid, 0, -1)
    # colour sources: solid, clean, a pixel in from the edge (so thin parts like hands keep their own colour)
    inside = one_in & ~spill
    # recoloured: the half-transparent pixels, and spill near the edge
    rim = (a > 0) & ((a < 255) | (spill & near))
    # spread the inside colours outward until every rim pixel has one (average of the neighbours that have one)
    have = inside.copy()
    src = np.where(inside[..., None], rgb, 0)
    for _ in range(64):
        if not (rim & ~have).any():
            break
        acc = np.zeros_like(src)
        cnt = np.zeros(have.shape, np.float32)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            h = shift(have, dy, dx)
            acc += np.where(h[..., None], shift(src, dy, dx), 0)
            cnt += h
        new = ~have & (cnt > 0)
        src[new] = acc[new] / cnt[new][:, None]
        have |= new
    fix = rim & have
    luma = lambda c: c[..., 0] * 0.299 + c[..., 1] * 0.587 + c[..., 2] * 0.114
    lp, ls = luma(rgb), np.maximum(luma(src), 1.0)
    out = rgb.copy()
    out[fix] = np.clip(src[fix] * (lp[fix] / ls[fix])[:, None], 0, 255)
    im[..., :3] = out
    Image.fromarray(im.round().astype(np.uint8), 'RGBA').save(path)
    return int(fix.sum())


for d in sys.argv[1:]:
    d = d.rstrip('/\\')
    if not os.path.exists(d + '.spill'):
        shutil.copytree(d, d + '.spill')
    total = 0
    files = sorted(glob.glob(os.path.join(d + '.spill', '*.png')))
    for f in files:
        dst = os.path.join(d, os.path.basename(f))
        shutil.copyfile(f, dst)  # always from the original, so running twice is the same as once
        total += despill(dst)
    print('%s: %d cels, %d rim pixels recoloured' % (d, len(files), total))
