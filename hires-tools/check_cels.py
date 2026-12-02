"""List hi-res cels that lost their picture: no or almost no opaque pixels where the original cel has many.
usage: check_cels.py HIRES_DIR [DUMP_DIR]"""
import glob
import os
import sys

import numpy as np
from PIL import Image

H = sys.argv[1]
DUMP = sys.argv[2] if len(sys.argv) > 2 else 'D:/development/sq3/dump'
bad, total = [], 0
for d in sorted(glob.glob(os.path.join(DUMP, 'view_*'))):
    view = os.path.basename(d)
    for f in sorted(glob.glob(os.path.join(d, 'loop_*_cel_*.png'))):
        hp = os.path.join(H, view, os.path.basename(f))
        if not os.path.exists(hp):
            continue
        total += 1
        # opaque pixel counts (the hi-res cel has a padded border, so fractions don't compare)
        lo = int((np.asarray(Image.open(f).convert('RGBA'))[..., 3] > 0).sum())
        hi = int((np.asarray(Image.open(hp).convert('RGBA'))[..., 3] > 0).sum()) / 16.0
        if lo >= 4 and hi < lo * 0.5:
            bad.append((view, os.path.basename(f), round(lo, 2), round(hi, 2)))
print('%d of %d cels lost most of their picture' % (len(bad), total))
views = sorted(set(b[0] for b in bad))
print('views:', ' '.join(v[5:] for v in views))
