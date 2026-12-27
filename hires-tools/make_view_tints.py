"""Lighting variants of a character (Roger in shadow, in red light ...) drawn as the base character's
hi-res art recoloured, instead of their own separately upscaled art.

For each variant view, an affine colour transform (rgb' = M rgb + b) is fitted from the game's own pixel
pairs: every pixel of every frame of the base view against the same pixel of the variant (same loop, cel
and size). Written to HIRES_DIR/views.txt as
    tint VARIANT BASE m00 m01 m02 b0 m10 m11 m12 b1 m20 m21 m22 b2     (0..1 colour space)
    skip VARIANT LOOP CEL      (a frame with no same-sized base frame: keeps its own art)
usage: make_view_tints.py HIRES_DIR [BASE:VARIANT,VARIANT ...]"""
import glob
import os
import sys

import numpy as np
from PIL import Image

H = sys.argv[1]
DUMP = 'D:/development/sq3/dump'
groups = sys.argv[2:] or ['0:6,18,32,113,126,127']
# variants drawn with a chosen colouring instead of the fitted one: view 6, Roger in shade
NATURAL = {6: [0.50, 0, 0, 0, 0, 0.52, 0, 0, 0, 0, 0.60, 0.03]}

lines = ['# lighting variants drawn as the base view recoloured (make_view_tints.py)']
for g in groups:
    base, variants = g.split(':')
    base = int(base)
    for v in (int(x) for x in variants.split(',')):
        src, dst = [], []
        frames = 0
        skips = []
        for f in sorted(glob.glob(os.path.join(DUMP, 'view_%03d' % v, 'loop_*_cel_*.png'))):
            bf = os.path.join(DUMP, 'view_%03d' % base, os.path.basename(f))
            loop, cel = int(os.path.basename(f)[5:7]), int(os.path.basename(f)[12:14])
            if not os.path.exists(bf):
                skips.append('skip %d %d %d' % (v, loop, cel))
                continue
            a = np.asarray(Image.open(bf).convert('RGBA')).astype(float) / 255
            b = np.asarray(Image.open(f).convert('RGBA')).astype(float) / 255
            if a.shape != b.shape:
                skips.append('skip %d %d %d' % (v, loop, cel))  # a frame of its own: keep its own art
                continue
            both = (a[..., 3] > 0) & (b[..., 3] > 0)
            src.append(a[both][:, :3])
            dst.append(b[both][:, :3])
            frames += 1
        if not frames:
            print('view %d: no frames match view %d' % (v, base))
            continue
        X = np.concatenate(src)
        Y = np.concatenate(dst)
        X1 = np.hstack([X, np.ones((len(X), 1))])
        coef, *_ = np.linalg.lstsq(X1, Y, rcond=None)  # 4x3
        M = coef.T  # 3x4: rows r, g, b
        err = np.abs(X1 @ coef - Y).mean() * 255
        if v in NATURAL:
            # the game's palette swap for this light turns hair and skin purple: in true colour a
            # plain darkening reads better (and fades in without changing hue)
            M = np.array(NATURAL[v], dtype=float).reshape(3, 4)
        lines.append('tint %d %d %s' % (v, base, ' '.join('%.4f' % c for c in M.flatten())))
        lines.extend(skips)
        print('view %3d from view %d: %d frames, %d pixels, mean error %.1f/255' % (v, base, frames, len(X), err))
with open(os.path.join(H, 'views.txt'), 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines) + '\n')
print('wrote', os.path.join(H, 'views.txt'))
