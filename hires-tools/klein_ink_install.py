"""Roger's painted walk (klein_ink.py) cut out and put in a view, at the 4x size and at the screen's (_2x.png).

usage: klein_ink_install.py WORK OLD_VIEW DST_VIEW      OLD_VIEW: the pixel art cels the paintings were made from
Every frame is brought to its old cel's size and place (feet, top of the head), its colours to the walk's own mean, so
nothing bobs or flickers. The walk to the left is the walk to the right mirrored."""
import os
import sys

import numpy as np
from PIL import Image, ImageFilter, ImageOps
from scipy import ndimage

work, old, dst = sys.argv[1:4]
FRAMES = [(0, c) for c in range(8)] + [(l, c) for l in (2, 3) for c in range(6)]
K, W, H = 8, 832, 1216


def cut(path):
    a = np.asarray(Image.open(path).convert('RGB')).astype(np.float32)
    back = np.median(np.concatenate([a[:60].reshape(-1, 3), a[:, :40].reshape(-1, 3), a[:, -40:].reshape(-1, 3)]), axis=0)
    room = back[1] - max(back[0], back[2])                      # how green the backdrop is
    green = a[..., 1] - np.maximum(a[..., 0], a[..., 2])
    top2 = np.maximum(a[..., 0], a[..., 2])
    solid = green < max(6, room * 0.3)
    solid &= ~((a[..., 1] > 22) & (a[..., 1] < 95) & (green > 5) & (a[..., 1] > top2 * 1.14))      # his painted shadow on the floor
    if path.endswith('raw_0_1.png'):
        solid[668:725, 515:595] = False                         # a loose end of the belt
    holes, n = ndimage.label(~solid)
    edge = set(np.unique(np.concatenate([holes[0], holes[-1], holes[:, 0], holes[:, -1]])))
    mean = ndimage.mean(green, holes, range(1, n + 1))
    fill = np.zeros(n + 1, bool)
    for i in range(1, n + 1):                                   # greenish greys inside him are his clothes
        fill[i] = i not in edge and mean[i - 1] < room * 0.72
    solid |= fill[holes]
    ys = np.nonzero(solid.any(1) & (solid.sum(1) > 20))[0]
    foot = slice(ys.max() - 90, None)                           # strokes of that shadow beside the boots are thinner than a boot
    solid[foot] &= ndimage.binary_dilation(ndimage.binary_opening(ndimage.binary_opening(solid[foot], np.ones((30, 1))), iterations=8), iterations=1)
    lab, n = ndimage.label(ndimage.binary_opening(solid, iterations=3))
    keep = lab == 1 + np.argmax(ndimage.sum(np.ones(lab.shape), lab, range(1, n + 1)))
    keep = ndimage.binary_dilation(keep, iterations=4) & solid
    al = ndimage.gaussian_filter(keep.astype(np.float32), 1.3)
    a[..., 1] = np.minimum(a[..., 1], np.maximum(a[..., 0], a[..., 2]) + 2)
    return a, al, keep


def bbox(m):
    ys, xs = np.nonzero(m)
    return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1


HEAD = {0: (0, 300, 365), 2: (2, 300, 372), 3: (1, 250, 330)}     # whose head all of a walk wear; the cut, faded between these rows


def share_head(got, l):
    c, r0, r1 = HEAD[l]
    ra, ral, rkeep = got[(l, c)]
    top = bbox(rkeep)[1]
    r0, r1 = r0 * 1216 // 1216, r1
    part = np.s_[max(0, top - 6):r0]
    ref = (ra * ral[..., None]).mean(-1)
    for f in got:
        if f[0] != l or f[1] == c:
            continue
        a, al, keep = got[f]
        lum = (a * al[..., None]).mean(-1)
        best = None
        for dy in range(-28, 29, 2):
            for dx in range(-40, 41, 2):
                m = np.roll(ref, (dy, dx), (0, 1))
                y0, y1 = max(0, top - 6 + dy), r0 + dy
                e = np.abs(m[y0:y1:5, ::5] - lum[y0:y1:5, ::5]).mean()
                if best is None or e < best[0]:
                    best = (e, dy, dx)
        e, dy, dx = best
        w = np.clip((r1 + dy - np.arange(a.shape[0])) / (r1 - r0), 0, 1)[:, None].astype(np.float32)
        sa, sal, sk = (np.roll(v, (dy, dx), (0, 1)) for v in (ra, ral, rkeep))
        nal = sal * w + al * (1 - w)
        na = (sa * (sal * w)[..., None] + a * (al * (1 - w))[..., None]) / np.maximum(nal, 1e-3)[..., None]
        got[f] = (na, nal, nal > 0.5)
        print('head', f, 'moved', dx, dy, 'fit %.1f' % e)


def main():
    os.makedirs(dst, exist_ok=True)
    got, means = {}, {}
    for f in FRAMES:
        p = '%s/raw_%d_%d.png' % ((work,) + f)
        got[f] = cut(p)
        a, al, keep = got[f]
        means[f] = a[keep].mean(0)
    for l in (0, 2, 3):
        old_box = {f: bbox(np.asarray(Image.open('%s/loop_%02d_cel_%02d.png' % ((old,) + f)).convert('RGBA'))[..., 3] > 127) for f in FRAMES if f[0] == l}
        s = float(np.median([(o[3] - o[1] + 2) * 2 / (bbox(got[f][2])[3] - bbox(got[f][2])[1]) for f, o in old_box.items()]))
        share_head(got, l)
        mean = np.median([means[f] for f in FRAMES if f[0] == l], axis=0)
        for f in FRAMES:
            if f[0] != l:
                continue
            a, al, keep = got[f]
            a = a * np.clip(mean / means[f], 0.9, 1.1)
            was = Image.open('%s/loop_%02d_cel_%02d.png' % ((old,) + f)).convert('RGBA')
            G = 4                                                # the picture may be this much larger all round (kMaxSpill)
            w, h = was.size[0] + 2 * G, was.size[1] + 2 * G
            o = tuple(v + G for v in bbox(np.asarray(was)[..., 3] > 127))             # the old figure, 4x pixels
            n = bbox(keep)                                       # the painted one, 32x
            foot = min(o[3] + 2, h - 1)
            full, s = s, float(min(s, (foot - 1) * 2 / (n[3] - n[1])))
            cx = (n[0] + n[2]) / 2
            ow, nw = o[2] - o[0], (n[2] - n[0]) * s / 2
            x0 = cx - (o[0] + o[2]) / s                          # the render's column at the picture's left edge
            y0 = n[3] - foot * 2 / s
            pre = np.dstack([a * al[..., None], al * 255]).clip(0, 255).astype(np.uint8)
            k = 1 / s
            big = Image.fromarray(pre).filter(ImageFilter.GaussianBlur(k * 0.32))
            fine = big.transform((w * 2, h * 2), Image.AFFINE, (k, 0, x0, 0, k, y0), Image.BICUBIC)
            q = np.asarray(fine).astype(np.float32)
            q[..., :3] /= np.maximum(q[..., 3:] / 255, 1e-3)
            q[q[..., 3] < 6] = 0
            fine = Image.fromarray(q.clip(0, 255).round().astype(np.uint8))
            print(f, 'scale %.3f' % (s * K / 2), 'width %d -> %.0f' % (ow, nw), 'height %d -> %.0f' % (o[3] - o[1], (n[3] - n[1]) * s / 2))
            s = full
            for loop, pic in ((l, fine), (1, ImageOps.mirror(fine))) if l == 0 else ((l, fine),):
                name = '%s/loop_%02d_cel_%02d' % (dst, loop, f[1])
                pic.save(name + '_2x.png')
                p = np.asarray(pic).astype(np.float32)
                al4 = p[..., 3].reshape(h, 2, w, 2).mean((1, 3))
                c = (p[..., :3] * p[..., 3:]).reshape(h, 2, w, 2, 3).mean((1, 3)) / np.maximum(al4, 1e-3)[..., None]
                Image.fromarray(np.dstack([c, al4]).clip(0, 255).round().astype(np.uint8)).save(name + '.png')


if __name__ == '__main__':
    main()
