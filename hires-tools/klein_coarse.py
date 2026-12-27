"""Finished 4x Klein cels -> half the detail (2x2 screen pixels per art pixel), to sit with the room art.

usage: klein_coarse.py SRC_SET DST_SET VIEW...
Halving the finished cels (not the renders) keeps the shared heads and suits identical in every frame.
"""
import glob
import os
import sys
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from klein_faces import fix

INK = np.array((18, 14, 18))
BUCKLE = {(206, 154, 66), (234, 192, 96)}
HEAD = 17  # rows of the head


def halve(a):
    h, w = a.shape[0] // 2, a.shape[1] // 2
    assert a.shape[0] % 2 == 0 and a.shape[1] % 2 == 0, a.shape
    solid = a[..., 3] > 127
    p = np.pad(solid, 1)
    inner = p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:] & solid
    out = np.zeros((h, w, 4), np.uint8)
    for y in range(h):
        for x in range(w):
            s = solid[2 * y:2 * y + 2, 2 * x:2 * x + 2].ravel()
            if s.sum() < 2:
                continue
            c = a[2 * y:2 * y + 2, 2 * x:2 * x + 2, :3].reshape(-1, 3)
            dark = 1.1 if y < HEAD else 0.9
            i = inner[2 * y:2 * y + 2, 2 * x:2 * x + 2].ravel()
            votes = {}
            for k in range(4):
                if s[k]:
                    t = tuple(int(v) for v in c[k])
                    # the outline is redrawn below, so its old pixels count little; dark features and eye whites win ties
                    v = 0.2 if not i[k] else dark if max(t) < 100 else 1.2 if min(t) > 230 or t in BUCKLE else 1
                    votes[t] = votes.get(t, 0) + v
            out[y, x] = (*max(votes, key=votes.get), 255)
    m = np.pad(out[..., 3] > 0, 1)
    edge = m[1:-1, 1:-1] & ~(m[:-2, 1:-1] & m[2:, 1:-1] & m[1:-1, :-2] & m[1:-1, 2:])
    out[edge, :3] = INK
    return out


if __name__ == '__main__':
    src, dst = sys.argv[1:3]
    for v in sys.argv[3:]:
        for f in sorted(glob.glob('%s/%s/loop_*.png' % (src, v))):
            name = v + '/' + os.path.basename(f)
            left = name.startswith('view_000/loop_01')  # walking left is walking right, mirrored
            name0 = name.replace('loop_01', 'loop_00') if left else name
            half = halve(np.asarray(Image.open(src + '/' + name0).convert('RGBA')))
            print(name, 'faces set', fix(half, name0))
            half = half[:, ::-1] if left else half
            o = Image.fromarray(half)
            os.makedirs('%s/%s' % (dst, v), exist_ok=True)
            o.resize((o.width * 2, o.height * 2), 0).save('%s/%s/%s' % (dst, v, os.path.basename(f)))
        print(v)
