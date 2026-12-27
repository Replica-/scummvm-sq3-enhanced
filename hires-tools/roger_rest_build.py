"""Puts the finished cels together. Run after roger_rest_finish.py.

usage: roger_rest_build.py PAINTED DIRECT OUT [walks]
PAINTED: finished paintings; DIRECT: the present art finished without painting (lamps, splashes and other small moving parts come from it).
Grabber: one painted machine a view, only what moves in the game changes. walks: views that are the walk again (63 bigger, 68 smaller, 82 dusty feet,
138 duck hat), from results/roger-b/slim2.
"""
import glob
import os
import re
import sys

import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

P, D, O = sys.argv[1:4]
G = 3
NAME = '%s/view_%03d/loop_%02d_cel_%02d.png'
WALK = 'results/roger-b/slim2/loop_%02d_cel_%02d.png'


def arr(d, k):
    return np.array(Image.open(NAME % ((d,) + tuple(k))).convert('RGBA'))


def put(k, a):
    os.makedirs('%s/view_%03d' % (O, k[0]), exist_ok=True)
    Image.fromarray(a.astype(np.uint8), 'RGBA').save(NAME % ((O,) + tuple(k)))


def cels(v, l):
    return sorted(int(re.search(r'cel_(\d+)', f).group(1)) for f in glob.glob('dump/view_%03d/loop_%02d_cel_*.png' % (v, l)))


def box(dst, src, rows, cols=None):
    """Copy a box (the game's own pixels, end included) of src over dst."""
    at = lambda n: (n + 1) * 4 + G
    y0, y1 = 0 if rows[0] <= 0 else at(rows[0]), at(rows[1] + 1)
    y1 = min(y1, len(dst), len(src)) if rows[1] < 999 else len(dst)
    x0, x1 = (0, dst.shape[1]) if cols is None else (0 if cols[0] <= 0 else at(cols[0]), at(cols[1] + 1))
    dst[y0:y1, x0:x1] = src[y0:y1, x0:x1]
    return dst


END = 9999


def grabbers():
    for v in (22, 260):
        for l in range(3 if v == 22 else 2):
            for c in cels(v, l):
                own = arr(D, (v, l, c))
                body = arr(P, (22, 0, 0)) if l < 2 else arr(P, (22, 2, 0))
                if l == 1:
                    body = box(body, arr(P, (22, 1, 0)), (17, 37), (-1, 17))
                im = own.copy()
                if v == 260:
                    im = box(im, arr(P, (260, 0, 0)), (44, END))
                    im = box(im, body, (15, 43))
                else:
                    im = box(im, body, (15, 42 if l == 2 else END))
                put((v, l, c), im)
    for v in (25, 26):
        for l in range(6):
            for c in cels(v, l):
                m = 2 if l in (2, 5) else 0
                im = arr(P, (v, m, 0))
                if l in (1, 4):
                    im = box(im, arr(P, (v, 1, 0)), (19, 32) if v == 25 else (18, 26), (11, 24) if v == 25 else (14, 23))
                if l >= 3:
                    im = box(im, arr(P, (v, 5 if m else 3, 0)), (47, END))
                own = arr(D, (v, l, c))
                lamp = {25: ((-1, 7), (3, 15)), 26: ((-1, 7), (9, 21))}[v]
                if m:
                    lamp = {25: ((-1, 5), (10, 21)), 26: ((-1, 5), (6, 17))}[v]
                put((v, l, c), box(im, own, *lamp))
    for v in (23, 261):
        for l in range(3 if v == 23 else 2):
            for c in cels(v, l):
                own = arr(D, (v, l, c))
                im = own.copy()
                if v == 261:
                    im = box(im, arr(P, (261, 0, 0)), (24, END))
                body = arr(P, (23, 0 if l < 2 else 2, 0))
                if l == 1:
                    body = box(body, arr(P, (23, 1, 0)), (9, 17), (8, 15))
                put((v, l, c), box(im, body, (4, 23 if v == 261 else 20 if l == 2 else END)))


def shade(src, dst, pair):
    """dst: src's picture in the light of the walk's shade (view 6)."""
    a = arr(O, src).astype(float)
    m = np.array([[.50, 0, 0, 0], [0, .52, 0, 0], [0, 0, .60, .03]])
    a[..., :3] = a[..., :3] @ m[:, :3].T + m[:, 3] * 255
    a[a[..., 3] == 0] = 0
    if pair:
        a = a[:, ::-1]
    put(dst, a.clip(0, 255))


def grow(m):
    return np.pad(np.kron(m, np.ones((4, 4), bool)), 4 + G)


CYAN = np.array((85, 255, 255))


def sunk(k, ref):
    a, b = dump(*k), dump(*ref)
    dry = lambda x: (x[..., 3] > 0) & (np.abs(x[..., :3] - CYAN).max(-1) > 8)
    A, B = dry(a), dry(b)
    best = None
    for dy in range(-22, 23):
        for dx in range(-14, 15):
            y0, x0, y1, x1 = max(dy, 0), max(dx, 0), max(-dy, 0), max(-dx, 0)
            h, w = min(a.shape[0] - y0, b.shape[0] - y1), min(a.shape[1] - x0, b.shape[1] - x1)
            if h < 1 or w < 1:
                continue
            pa, pb = a[y0:y0 + h, x0:x0 + w], b[y1:y1 + h, x1:x1 + w]
            hit = (A[y0:y0 + h, x0:x0 + w] & B[y1:y1 + h, x1:x1 + w] & (np.abs(pa - pb).max(-1) < 9)).sum()
            if best is None or hit > best[0]:
                best = (hit, dy, dx)
    hit, dy, dx = best
    print(k, 'from', ref, 'moved', dy, dx, 'agree %d of %d' % (hit, A.sum()))
    s = arr(O, ref)
    if k[0] == 35 and k[1] == 1:                # without the water of the other frame
        s[grow(np.abs(b[..., :3] - CYAN).max(-1) < 9)] = 0
    out = np.zeros((a.shape[0] * 4 + 8 + 2 * G, a.shape[1] * 4 + 8 + 2 * G, 4), np.uint8)
    ys, xs = np.nonzero(s[..., 3])
    ty, tx = ys + dy * 4, xs + dx * 4
    ok = (ty >= 0) & (tx >= 0) & (ty < out.shape[0]) & (tx < out.shape[1])
    out[ty[ok], tx[ok]] = s[ys[ok], xs[ok]]
    see = ndimage.binary_dilation(grow(ndimage.binary_closing(np.pad(A, 2), np.ones((3, 3)))[2:-2, 2:-2]), np.ones((3, 3)), iterations=3)
    rows = np.nonzero(A.any(1))[0]
    see[(rows.max() + 2) * 4 + G:] = False      # a clean edge where he is cut off
    see[:max(0, (rows.min() + 1) * 4 + G - 3)] = False
    out[~see] = 0
    put(k, out)


def water(k):
    a, d = arr(O, k), dump(*k)
    w = grow((d[..., 3] > 0) & (np.abs(d[..., :3] - CYAN).max(-1) < 9))
    p = np.pad(w, 1)
    top = w & ~p[:-2, 1:-1]
    low = w & ~p[2:, 1:-1]
    a[w] = (128, 190, 204, 255)
    a[top] = (206, 236, 240, 255)
    a[low] = (84, 140, 160, 255)
    put(k, a)


def green(k):
    """The lamp's glass where the game has it green."""
    a, d = arr(O, k), dump(*k)
    m = (d[..., 3] > 0) & (d[..., 1] - np.maximum(d[..., 0], d[..., 2]) > 60)
    m[9:] = False
    bright = grow(m & (d[..., 0] > 60))
    m = grow(m)
    inner = ndimage.binary_erosion(a[..., 3] > 0)
    m &= inner
    lum = a[..., :3].astype(float).mean(-1)
    lum = np.where(bright, 105 + lum * .45, 52 + lum * .45)
    col = np.stack([lum * .58, lum * 1.12, lum * .5], -1).clip(0, 255)
    a[m, :3] = col[m]
    put(k, a)


def glow(k):
    """The strip of light under the hovering grabber, in the game's colours, a little softer."""
    a, d = arr(O, k), dump(*k)
    m = (d[..., 3] > 0) & (d[..., :3].max(-1) - d[..., :3].min(-1) > 60)
    m[:d.shape[0] * 3 // 4] = False
    rgb = np.pad(np.kron(d[..., :3] * .82 + 24, np.ones((4, 4, 1))), ((4 + G,) * 2, (4 + G,) * 2, (0, 0)))
    m = grow(m)
    a[m] = np.dstack([rgb, np.full(m.shape, 255.)])[m].clip(0, 255).astype(np.uint8)
    put(k, a)


def resized(im, size):
    """Pixel art at another size: smooth, reduced, back on the walk's colours with a new outline."""
    k = 8
    b = np.asarray(im).astype(np.float32)
    pre = Image.fromarray(np.dstack([b[..., :3] * b[..., 3:] / 255, b[..., 3]]).astype(np.uint8), 'RGBA')
    pre = pre.resize((im.width * k, im.height * k), Image.NEAREST).filter(ImageFilter.GaussianBlur(3.2)).resize(size, Image.BOX)
    s = np.asarray(pre).astype(np.float32)
    solid = s[..., 3] > 128
    c = s[..., :3] / np.maximum(s[..., 3:] / 255, .02)
    p = np.pad(solid, 1)
    edge = solid & ~(p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:])
    c[edge] = c[edge] * .2 + np.array((9, 11, 18)) * .8
    q = PAL[((c.reshape(-1, 1, 3) - PAL[None]) ** 2).sum(-1).argmin(1)].reshape(c.shape)
    return np.dstack([q * solid[..., None], solid * 255]).astype(np.uint8)


def dump(v, l, c):
    return np.asarray(Image.open('dump/view_%03d/loop_%02d_cel_%02d.png' % (v, l, c)).convert('RGBA')).astype(int)


def walks():
    for v, l, c in [(v, l, c) for v in (63, 68, 82, 138) for l in range(4) for c in cels(v, l)]:
        w = Image.open(WALK % (l, c)).convert('RGBA')
        a, b = dump(v, l, c), dump(0, l, c)
        if v in (63, 68):
            sy, sx = a.shape[0] / b.shape[0], a.shape[1] / b.shape[1]
            s = sy
            im = resized(w, (round(w.width * s), round(w.height * s)))
            H, W = a.shape[0] * 4 + 8 + 2 * G, a.shape[1] * 4 + 8 + 2 * G
            out = np.zeros((H, W, 4), np.uint8)     # feet on the same row, middle on the middle
            ys = np.nonzero(im[..., 3].any(1))[0]
            foot = (np.nonzero(a[..., 3].any(1))[0].max() + 1) * 4 + 4 + G
            y0, x0 = foot - (ys.max() + 1) + (1 if v == 63 else 0), (W - im.shape[1]) // 2
            for y in range(im.shape[0]):
                if 0 <= y + y0 < H:
                    xs = np.arange(im.shape[1])
                    ok = (xs + x0 >= 0) & (xs + x0 < W)
                    out[y + y0, xs[ok] + x0] = im[y, xs[ok]]
            put((v, l, c), out)
            continue
        # the same size: where the walk's cel lies in this one, and what is new here
        best = None
        for dy in range(-3, 6):
            for dx in range(-3, 4):
                t = np.zeros(a.shape, int)
                y0, x0 = max(dy, 0), max(dx, 0)
                part = b[max(-dy, 0):, max(-dx, 0):][:a.shape[0] - y0, :a.shape[1] - x0]
                t[y0:y0 + part.shape[0], x0:x0 + part.shape[1]] = part
                diff = np.abs(t - a).max(-1) > 8
                if best is None or diff.sum() < best[0]:
                    best = (diff.sum(), dy, dx, diff)
        n, dy, dx, diff = best
        out = np.zeros((a.shape[0] * 4 + 8 + 2 * G, a.shape[1] * 4 + 8 + 2 * G, 4), np.uint8)
        s = np.asarray(w)
        t = np.roll(np.pad(s, ((20, 40), (20, 40), (0, 0))), (dy * 4, dx * 4), (0, 1))[20:20 + out.shape[0], 20:20 + out.shape[1]]
        out[:] = t
        if v == 82:                             # dust kicked up: the game's own specks
            m = diff & (np.abs(a[..., :3] - np.array((255, 85, 255))).max(-1) < 9)
            m[:a.shape[0] * 2 // 3] = False
            m = np.pad(np.kron(m, np.ones((4, 4), bool)), 4 + G)
            m[3::4] = m[:, 3::4] = False          # a little smaller than a whole pixel of the game
            out[m] = (176, 104, 176, 255)
            put((v, l, c), out)
            continue
        own = arr(P if l == 2 else D, (v, l, c)) if os.path.exists(NAME % (P if l == 2 else D, v, l, c)) else arr(D, (v, l, c))
        m = diff & (a[..., 3] > 0)
        m = np.pad(np.kron(ndimage.binary_dilation(m), np.ones((4, 4), bool)), 4 + G)
        m &= own[..., 3] > 0
        m[52:] = False                          # only the hat and the face
        out[m] = own[m]
        put((v, l, c), out)
        print((v, l, c), 'differs in', n, 'at', dy, dx)


if __name__ == '__main__':
    PAL = np.unique(np.concatenate([a[a[..., 3] > 0][:, :3] for a in (np.asarray(Image.open(f).convert('RGBA')) for f in glob.glob('results/roger-b/slim2/*.png'))]), axis=0).astype(np.float32)
    if len(sys.argv) > 4:
        walks()
    else:
        for f in glob.glob(P + '/view_*/*.png'):    # painted as they are
            k = tuple(int(x) for x in re.search(r'view_(\d+).loop_(\d+)_cel_(\d+)', f).groups())
            if k[0] not in (22, 23, 25, 26, 260, 261):
                put(k, arr(P, k))
        grabbers()
        # going out of sight: the last whole frame, moved as in the game and cut off where the game does
        for k, ref in [((21, 1, c), (21, 1, 3)) for c in (4, 5, 6, 7)] + [((35, 0, c), (35, 0, 3)) for c in (0, 1, 2)] + [((35, 1, c), (35, 1, 0)) for c in (1, 2)]:
            sunk(k, ref)
        # one instant of the tumble Klein can't draw: the next pose instead
        s, like = Image.fromarray(arr(O, (17, 3, 3))), arr(O, (17, 3, 2))
        im = Image.new('RGBA', like.shape[1::-1])
        im.paste(s, ((im.width - s.width) // 2, (im.height - s.height) // 2))
        put((17, 3, 2), np.asarray(im))
        for c in range(3):
            water((35, 1, c))
        for v in (22, 23, 25, 26, 260, 261):
            for l in range(6):
                for c in cels(v, l):
                    green((v, l, c))
        for v in (22, 23):
            for c in cels(v, 2):
                glow((v, 2, c))
        for c in range(8):
            shade((19, 0, c), (19, 1, c), False)
        for c in range(2):
            shade((16, 0, c), (16, 1, c), False)
