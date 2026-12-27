"""Make a cel's hi-res art cover all of its low-res cel: every 4x4 block under an opaque low-res pixel becomes
opaque, coloured from the nearest art pixel. For props drawn over something in the picture they hide (the pod
hatch over the pod's window), where a thin gap at the art's edge shows the picture underneath.
--grow N also covers N hi-res pixels round the cel (the upscaled picture can bleed what the prop hides, like
the pod window's cyan, a little past the low-res edge).
usage: fill_mask.py [--grow N] DUMP_DIR VIEW_DIR [VIEW_DIR ...]   (originals kept in VIEW_DIR.gapped the first time)"""
import glob
import os
import shutil
import sys

import numpy as np
from PIL import Image

S = 4
args = sys.argv[1:]
grow = 0
if args[0] == '--grow':
    grow = int(args[1])
    args = args[2:]
dump = args[0]
for d in args[1:]:
    d = d.rstrip('/\\')
    view = os.path.basename(d)
    if not os.path.exists(d + '.gapped'):
        shutil.copytree(d, d + '.gapped')
    total = 0
    for f in sorted(glob.glob(os.path.join(d + '.gapped', '*.png'))):
        name = os.path.basename(f)
        low = os.path.join(dump, view, name)
        hi = np.asarray(Image.open(f).convert('RGBA')).copy()
        if not os.path.exists(low):
            Image.fromarray(hi, 'RGBA').save(os.path.join(d, name))
            continue
        L = np.asarray(Image.open(low).convert('RGBA'))[..., 3] > 0
        H, W = hi.shape[:2]
        oy, ox = (H - L.shape[0] * S) // 2, (W - L.shape[1] * S) // 2  # the driver centres the art on the cel
        mask = np.zeros((H, W), bool)
        mask[oy:oy + L.shape[0] * S, ox:ox + L.shape[1] * S] = np.kron(L, np.ones((S, S), bool))
        for _ in range(grow):
            mask = mask | np.roll(mask, 1, 0) | np.roll(mask, -1, 0) | np.roll(mask, 1, 1) | np.roll(mask, -1, 1)
        gap = mask & (hi[..., 3] < 255)
        if gap.any():
            # nearest solid art pixel's colour, by growing the solid area outward
            have = hi[..., 3] == 255
            rgb = hi[..., :3].astype(np.float32)
            for _ in range(32):
                todo = gap & ~have
                if not todo.any():
                    break
                acc = np.zeros_like(rgb)
                cnt = np.zeros((H, W), np.float32)
                for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    h = np.roll(have, (dy, dx), (0, 1))
                    acc += np.where(h[..., None], np.roll(rgb, (dy, dx), (0, 1)), 0)
                    cnt += h
                new = ~have & (cnt > 0)
                rgb[new] = acc[new] / cnt[new][:, None]
                have |= new
            hi[gap, :3] = rgb[gap].round().astype(np.uint8)
            hi[gap, 3] = 255
            total += int(gap.sum())
        Image.fromarray(hi, 'RGBA').save(os.path.join(d, name))
    print('%s: %d gap pixels filled' % (d, total))
