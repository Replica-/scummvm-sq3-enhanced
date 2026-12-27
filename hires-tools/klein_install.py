"""Klein renders -> real pixel art at the game's full 4x resolution, installed as the game's Klein set (<set>/klein).

usage: klein_install.py sprites OUTDIR DST   Roger's raws (view 0 in raw/, others in raw/view_NNN/)
       klein_install.py room    RAW.png PICID DST
       klein_install.py from_hd SET/view_NNN DST/view_NNN [COLOURS]   current HD art in flat pixel art colours

PX art pixels per original pixel: 4 = one per screen pixel (2 was tried: too coarse for eyes and mouth). Each art pixel takes the commonest colour of its
block in a palette shared by all the frames (an average would blur the ink lines and the eyes).
"""
import glob
import json
import os
import sys

import numpy as np
from PIL import Image, ImageOps

SQ3 = 'D:/development/sq3/'
PX = 4


# Roger's own colours, the same in every frame: ink, greys, sleeves, skin, blonde hair, white, buckle
ROGER = np.array([(18, 14, 18), (34, 30, 34), (62, 58, 64), (88, 92, 98), (116, 120, 126), (146, 151, 155), (168, 174, 176),
                  (88, 0, 84), (132, 0, 120), (166, 8, 140), (196, 20, 176), (232, 92, 214), (243, 163, 130), (200, 104, 84),
                  (150, 72, 56), (224, 134, 106), (252, 188, 156), (92, 48, 40), (250, 224, 150), (234, 192, 96), (206, 154, 66), (160, 112, 44), (240, 240, 236),
                  (120, 52, 28)], np.float32)


def make_palette(pixels, n):
    if len(pixels) > 400000:
        pixels = pixels[np.random.default_rng(1).choice(len(pixels), 400000, replace=False)]
    im = Image.fromarray(pixels[None].astype(np.uint8), 'RGB').quantize(n, method=Image.Quantize.MEDIANCUT, kmeans=4)
    return np.array(im.getpalette()[:n * 3], np.float32).reshape(-1, 3)


def nearest(rgb, pal):
    flat = rgb.reshape(-1, 3).astype(np.float32)
    out = np.empty(len(flat), np.int64)
    for i in range(0, len(flat), 200000):
        out[i:i + 200000] = ((flat[i:i + 200000, None] - pal[None]) ** 2).sum(-1).argmin(1)
    if pal is ROGER:
        # pale blonde highlights sit close to light skin: skin is much redder than green, hair isn't
        r, g, b = flat[:, 0], flat[:, 1], flat[:, 2]
        hair = np.nonzero((r > 190) & (r - g < 54) & (g - b > 14))[0]
        golds = np.array([i for i, c in enumerate(pal) if c[0] > 200 and c[0] - c[1] < 54 and c[1] - c[2] > 40])
        if len(hair):
            out[hair] = golds[((flat[hair, None] - pal[golds][None]) ** 2).sum(-1).argmin(1)]
    return out.reshape(rgb.shape[:-1])


def shrink(rgb, mask, pal, outw, outh, dark_weight=1.35):
    """The commonest palette colour of each block, ink counting a little more; covered = half the block is."""
    idx = nearest(rgb, pal)
    h, w = idx.shape
    yb, xb = np.arange(h) * outh // h, np.arange(w) * outw // w
    block = (yb[:, None] * outw + xb[None]).ravel()
    n = len(pal)
    weight = np.where(pal.max(1) < 60, dark_weight, 1.0)[idx].ravel() * mask.ravel()
    votes = np.bincount(block * n + idx.ravel(), weights=weight, minlength=outw * outh * n).reshape(-1, n)
    cover = np.bincount(block, weights=mask.ravel().astype(float), minlength=outw * outh)
    total = np.bincount(block, minlength=outw * outh)
    return pal[votes.argmax(1)].reshape(outh, outw, 3).astype(np.uint8), (cover >= total * 0.45).reshape(outh, outw)


def outline(rgb, m):
    """An unbroken one-pixel ink line round the figure (klein's own is thinner than an art pixel, so it breaks up)."""
    p = np.pad(m, 1)
    edge = m & ~(p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:])
    rgb = rgb.copy()
    rgb[edge] = (18, 14, 18)
    return rgb, m


def cutout(raw, p):
    im = Image.open(raw).convert('RGB').resize((p['cw'], p['ch']), Image.LANCZOS)
    a = np.asarray(im).astype(np.float32)
    bg = np.median(np.concatenate([a[:20].reshape(-1, 3), a[-20:].reshape(-1, 3)]), 0)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    if p['key'] == 'blue':
        key = (b - np.maximum(r, g)) / max(bg[2] - max(bg[0], bg[1]), 1)
        b = np.minimum(b, np.maximum(r, g) + 4)
    else:
        key = (g - np.maximum(r, b)) / max(bg[1] - max(bg[0], bg[2]), 1)
        g = np.minimum(g, np.maximum(r, b) + 4)
    s = p['scale']
    y0, y1, x0, x1 = p['y'] - s, p['y'] + (p['h'] + 1) * s, p['x'] - s, p['x'] + (p['w'] + 1) * s
    return np.dstack([r, g, b])[y0:y1, x0:x1].clip(0, 255), (key < 0.45)[y0:y1, x0:x1]


def save_art(rgb, mask, path):
    im = Image.fromarray(np.dstack([rgb, mask.astype(np.uint8) * 255]), 'RGBA')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    im.resize((im.width * 4 // PX, im.height * 4 // PX), Image.NEAREST).save(path)


# The walk's heads: the game draws the same head in every step, klein a slightly new one each time (the face
# would flicker), so one good head per direction goes on all its frames. (the frame, art rows down to the chin)
HEADS = {'loop_00': ('loop_00_cel_02', 37), 'loop_02': ('loop_02_cel_01', 34), 'loop_03': ('loop_03_cel_00', 39)}


def one_head(done):
    src = {n: np.asarray(Image.open(SQ3 + 'work-hair/src/view_000/%s.png' % n).convert('RGBA')).astype(int)
           for d, n in done if d == 'view_000'}
    for (d, n), (rgb, m) in done.items():
        master, rows = HEADS.get(n[:7], ('', 0)) if d == 'view_000' else ('', 0)
        if not rows or n == master or (d, master) not in done:
            continue
        # where this frame's head sits against the master's: the shift at which the game's own pixels agree
        a, b = src[master][:8], src[n]
        best = min((np.abs(np.where(a[..., 3:] > 0, a - np.roll(np.roll(b, -dy, 0), -dx, 1)[:8], 0)).sum(), abs(dx) + abs(dy), dx, dy)
                   for dy in range(0, 3) for dx in range(-4, 5))
        dx, dy = best[2] * PX, best[3] * PX
        hr, hm = done[d, master]
        head = np.zeros_like(m)
        head[:rows] = hm[:rows]
        ys, xs = np.nonzero(head)
        cut = rows + dy
        rgb, m = rgb.copy(), m.copy()
        neck = m[:cut].copy()
        x0, x1 = xs.min() + dx, xs.max() + dx  # take the old head out, but not a raised arm beside it
        m[:cut, max(x0 - 2, 0):x1 + 3] = False
        ok = (xs + dx >= 0) & (xs + dx < m.shape[1]) & (ys + dy < m.shape[0])
        rgb[ys[ok] + dy, xs[ok] + dx] = hr[ys[ok], xs[ok]]
        m[ys[ok] + dy, xs[ok] + dx] = True
        # shoulders and collar beside the chin, which the cut-out may have taken
        side = np.zeros_like(m)
        side[cut - 5:cut] = neck[cut - 5:cut] & ~m[cut - 5:cut]
        m |= side
        if n[:7] in ('loop_02', 'loop_03'):
            # likewise the front and back of the suit (badge, zip, pockets): where the game draws plain suit in both
            suit = [np.all(np.abs(s[8:20, :, :3] - 170) < 2, -1) | np.all(s[8:20, :, :3] == 255, -1) for s in (src[master], b)]
            both = np.zeros_like(m)
            tile = np.kron(suit[0] & suit[1], np.ones((PX, PX), bool))
            both[9 * PX:9 * PX + tile.shape[0], PX:PX + tile.shape[1]] = tile
            both &= hm & m
            both[:cut] = False
            rgb[both] = hr[both]
        done[d, n] = (rgb, m)
        print(n, 'head from', master, 'shift', best[2:], 'difference', int(best[0]))


def one_body(done):
    """View 11 loop 1: he stands and looks about; only the head moves in the game, so one body for all."""
    d, master, chin = 'view_011', 'loop_01_cel_01', 36
    if (d, master) not in done:
        return
    read = lambda n: np.asarray(Image.open(SQ3 + 'work-hair/src/%s/%s.png' % (d, n)).convert('RGBA'))[10:]
    for (v, n), (rgb, m) in done.items():
        if v == d and n.startswith('loop_01') and n != master and np.array_equal(read(n), read(master)):
            rgb, m = rgb.copy(), m.copy()
            rgb[chin:], m[chin:] = done[d, master][0][chin:], done[d, master][1][chin:]
            done[v, n] = (rgb, m)
            print(n, 'body from', master)


def sprites(out, dst):
    todo = {}
    for f in sorted(glob.glob(out + '/raw/loop_*.png')) + sorted(glob.glob(out + '/raw/view_*/loop_*.png')):
        d = os.path.basename(os.path.dirname(f))
        d = d if d.startswith('view_') else 'view_000'
        n = os.path.splitext(os.path.basename(f))[0]
        place = json.load(open(SQ3 + 'work-hair/in/%s/placement.json' % d))
        todo[d, n] = (place[n],) + cutout(f, place[n])
    pal = ROGER
    done = {}
    for (d, n), (p, rgb, m) in todo.items():
        done[d, n] = outline(*shrink(rgb, m, pal, (p['w'] + 2) * PX, (p['h'] + 2) * PX, 1.0))
    one_head(done)
    one_body(done)
    for d, n in list(done):
        save_art(*done[d, n], '%s/%s/%s.png' % (dst, d, n))
        if d == 'view_000' and n.startswith('loop_00'):  # left = right mirrored, as in the game
            rgb2, m2 = done[d, n]
            save_art(rgb2[:, ::-1], m2[:, ::-1], '%s/%s/%s.png' % (dst, d, n.replace('loop_00', 'loop_01')))
    for f in glob.glob(out + '/same_*.json'):
        d = 'view_' + os.path.basename(f)[5:8]
        for n, src in json.load(open(f)).items():
            if (d, src) in done:
                save_art(*done[d, src], '%s/%s/%s.png' % (dst, d, n))
    print(len(done), 'cels,', len(pal), 'colours')


def room(raw, pic, dst):
    a = np.asarray(Image.open(raw).convert('RGB')).astype(np.float32)[:760, :1280]
    assert a.shape == (760, 1280, 3), a.shape
    full = np.zeros((800, 1280, 3), np.uint8)
    full[40:] = a.astype(np.uint8)  # as rendered: it is drawn at screen resolution already
    os.makedirs(dst, exist_ok=True)
    Image.fromarray(full).save('%s/pic_%03d.png' % (dst, pic))
    print('pic', pic)


def from_hd(src, dst, colours):
    ims = {os.path.basename(f): np.asarray(Image.open(f).convert('RGBA')) for f in sorted(glob.glob(src + '/loop_*.png'))}
    pal = make_palette(np.concatenate([a[a[..., 3] > 200][:, :3] for a in ims.values()]), colours)
    for n, a in ims.items():
        rgb, m = shrink(a[..., :3].astype(np.float32), a[..., 3] > 127, pal, a.shape[1] * PX // 4, a.shape[0] * PX // 4)
        save_art(rgb, m, dst + '/' + n)
    print(len(ims), 'cels')


if __name__ == '__main__':
    c = sys.argv[1]
    col = lambda i, d: int(sys.argv[i]) if len(sys.argv) > i else d
    if c == 'sprites':
        sprites(sys.argv[2], sys.argv[3])
    elif c == 'room':
        room(sys.argv[2], int(sys.argv[3]), sys.argv[4])
    elif c == 'from_hd':
        from_hd(sys.argv[2], sys.argv[3], col(4, 24))
