"""The painted canvases of roger_rest.py -> cels in the look of the chosen walk. Run with Fooocus's python (cv2).

usage: roger_rest_finish.py WORK DST [PART/PARTS]     several parts can run at the same time (whole views each)
WALK: the finished walk whose colours are used (results/roger-b/slim2)
The head is found in the game's own cel (its hair and skin), made smaller towards the neck; the body slimmed across its length.
"""
import json
import os
import sys

import cv2
import numpy as np
from PIL import Image
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import klein_install as ki

HEAD, G, K = .84, 3, 8                          # G: spill round the present cel (4x pixels), K: canvas scale while bending
HAIR = [(170, 85, 0)]
SKIN = [(255, 85, 85), (170, 0, 0)]
MACHINE = {35, 13, 22, 23, 25, 26, 260, 261, 852, 78, 83, 84, 85, 87, 88, 89, 100, 103, 104, 105, 109, 110, 114, 137, 138, 193, 199, 213, 288}  # things in the picture beside him: colours of their own
# (width of the body, direction of its length in degrees: 90 upright, 0 lying); otherwise upright .84
SLIM = {'11': (.86, 90), '13': (1, 90), '14': (.82, 90), '14:0:4': (.9, 90), '16': (.9, 0), '17': (.88, None), '19': (.82, 90), '21': (.9, None),
        '64': (.88, None), '64:3:2': (.8, 90), '64:3:3': (.8, 90), '76': (.88, 90), '78': (.86, 90), '83': (.8, 90), '84:0': (.86, 90), '84:1': (.84, 90), '84:2': (.84, 90),
        '84:3': (.9, None), '84:4': (.9, 0), '85': (.9, 90), '213': (.9, 90), '87': (.86, 90), '88': (.88, None), '89:0': (.8, 90), '89:1': (.88, 90), '89:2': (1, 90),
        '95': (.82, 90), '97': (.9, 90), '99': (.9, None), '99:1:0': (.84, 90), '100': (.82, 90), '103': (.82, 90), '104': (.9, 90), '105': (.84, 90), '109': (.84, 90),
        '110': (.79, 90), '114': (.84, 90), '117': (.9, 90), '122': (.9, None), '122:0:0': (.84, 90), '122:0:1': (.86, 90), '137': (.8, 90), '137:1': (.86, 90),
        '138': (.79, 90), '193:0': (.82, 90), '193:1': (.9, 0), '199': (.8, 90), '199:6': (.84, 90), '257': (.88, None), '288:0': (.84, 90), '288:1': (.84, 90),
        '288:2': (.9, 0), '289': (.9, None), '289:0:0': (.84, 90), '289:0:7': (.8, 90), '289:0:8': (.8, 90), '289:0:9': (.8, 90), '751': (.9, None), '750': (.9, None),
        '22': (1, 90), '23': (1, 90), '25': (1, 90), '26': (1, 90), '260': (1, 90), '261': (1, 90), '852': (1, 90),
        '24:0': (.80, 90), '24:1': (.86, 90), '24:2': (.88, 90), '24:3': (.9, None), '35': (.9, None), '192': (.79, 90)}


def look(t, v, l, c, d):
    for k in ('%d:%d:%d' % (v, l, c), '%d:%d' % (v, l), '%d' % v):
        if k in t:
            return t[k]
    return d


def head_of(v, l, c):
    """The head and the neck in 4x pixels of the game's cel, or None."""
    a = np.asarray(Image.open('dump/view_%03d/loop_%02d_cel_%02d.png' % (v, l, c)).convert('RGBA')).astype(int)
    solid = a[..., 3] > 0
    near = lambda cs: solid & np.any([np.abs(a[..., :3] - np.array(q)).max(-1) < 8 for q in cs], 0)
    hair, skin = near(HAIR), near(SKIN)
    lb, n = ndimage.label(hair, np.ones((3, 3)))
    if not n:
        return None
    sizes = ndimage.sum(hair, lb, range(1, n + 1))
    if sizes.max() < 5:
        return None
    big = lb == 1 + int(np.argmax(sizes))
    reach = ndimage.binary_dilation(big, np.ones((3, 3)), iterations=4)
    cy, cx = np.argwhere(big).mean(0)
    yy, xx = np.indices(solid.shape)
    head = big | (skin & reach & (np.hypot(yy - cy, xx - cx) < 9))
    lb, n = ndimage.label(head, np.ones((3, 3)))
    head = lb == lb[tuple(np.argwhere(big)[0])]
    head = ndimage.binary_fill_holes(head)
    body = solid & ~ndimage.binary_dilation(head, iterations=1)
    if body.sum() < 6:
        return None
    hc = np.argwhere(head).mean(0)
    # the neck: where the head touches the suit, nearest the middle of that touch
    touch = ndimage.binary_dilation(head) & solid & ~head
    pts = np.argwhere(touch)
    if not len(pts):
        return None
    bc = np.argwhere(body).mean(0)
    u = (bc - hc) / max(np.hypot(*(bc - hc)), 1e-3)
    along = (pts - hc) @ u
    neck = pts[along >= np.percentile(along, 50)].mean(0)
    return head, neck


def finish(v, l, c, rgb, m, pal):
    """rgb, m: the cel at 4x (with the one-pixel border of the art); returns it bent, toned and inked, G bigger all round."""
    h, w = m.shape
    big = np.zeros(((h + 2 * G) * K, (w + 2 * G) * K, 4), np.float32)
    lay = np.dstack([rgb * m[..., None], m * 255.]).astype(np.float32)
    big[G * K:-G * K, G * K:-G * K] = np.kron(lay, np.ones((K, K, 1), np.float32))
    big = cv2.GaussianBlur(big, (0, 0), 3.5)
    H, W = big.shape[:2]
    ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
    width, ang = look(SLIM, v, l, c, (.84, 90))
    hd = head_of(v, l, c)
    f = 4 * K                                   # canvas pixels to one of the game's
    off = (1 * 4 + G) * K
    wh = np.zeros((H, W), np.float32)
    if hd:
        head, neck = hd
        full = np.zeros((H, W), np.float32)
        t = np.kron(head.astype(np.float32), np.ones((f, f), np.float32))
        full[off:off + t.shape[0], off:off + t.shape[1]] = t[:H - off, :W - off]
        full = cv2.dilate(full, np.ones((f * 2 + 1, f * 2 + 1), np.uint8))
        wh = cv2.GaussianBlur(full, (0, 0), f * .45)
        ny, nx = (neck + .5) * f + off
    if width < 1:
        body = np.argwhere(big[..., 3] * (1 - wh) > 128)
        if len(body) < 200:
            body = np.argwhere(big[..., 3] > 128)
        cy, cx = body.mean(0)
        if ang is None:
            q = body[::97] - (cy, cx)
            e, vec = np.linalg.eigh(q.T @ q)
            d = vec[:, 1]
        else:
            d = np.array((np.sin(np.radians(ang)), np.cos(np.radians(ang))))
        n = np.array((-d[1], d[0]))             # across the body
        if hd:                                  # the neck stays where it is
            along = (cy - ny) * d[0] + (cx - nx) * d[1]
            if ang == 90:
                cx = .5 * cx + .5 * nx
        s = (ys - cy) * n[0] + (xs - cx) * n[1]
        k = s * (1 / width - 1) * (1 - wh)
        sy, sx = ys + n[0] * k, xs + n[1] * k
    else:
        sy, sx = ys, xs
    if hd:
        # the neck moved with the body: the head goes along
        shy = shx = 0.
        if width < 1:
            s0 = (ny - cy) * n[0] + (nx - cx) * n[1]
            shy, shx = -n[0] * s0 * (1 - width), -n[1] * s0 * (1 - width)
        sy = sy * (1 - wh) + wh * (ny + (ys - ny - shy) / HEAD)
        sx = sx * (1 - wh) + wh * (nx + (xs - nx - shx) / HEAD)
    big = cv2.remap(big, sx.astype(np.float32), sy.astype(np.float32), cv2.INTER_LINEAR)
    s = np.asarray(Image.fromarray(big.clip(0, 255).astype(np.uint8), 'RGBA').resize((w + 2 * G, h + 2 * G), Image.BOX)).astype(np.float32)
    a = s[..., 3] / 255
    col = s[..., :3] / np.maximum(a, 1e-2)[..., None]
    solid = a > .5
    lb, n = ndimage.label(solid, np.ones((3, 3)))
    if n > 1:                                   # crumbs
        sz = ndimage.sum(solid, lb, range(1, n + 1))
        solid = np.isin(lb, 1 + np.nonzero(sz >= max(10, sz.max() * .01))[0])
    # as roger_walk.py from here: ink, quieter colours, cool shadows, an outline
    nn = np.maximum(ndimage.gaussian_filter(solid.astype(np.float32), 1.2), .05)
    soft = ndimage.gaussian_filter(col.mean(-1) * solid, 1.2) / nn
    col = col * np.where(col.mean(-1) < soft - 9, .72, 1.04)[..., None]
    grey = col.mean(-1, keepdims=True)
    purple = (col[..., 0] + col[..., 2] - 2 * col[..., 1]) > 45
    col = grey + (col - grey) * np.where(purple, .66, .95)[..., None]
    t = (grey / 150).clip(0, 1)
    col = col * (.86 + .10 * t) * (np.array((.88, .95, 1.08)) * (1 - t) + np.array((.98, .99, 1.)) * t)
    p = np.pad(solid, 1)
    edge = solid & ~(p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:])
    col[edge] = col[edge] * .2 + np.array((9, 11, 18)) * .8
    q = pal[((col.reshape(-1, 1, 3) - pal[None]) ** 2).sum(-1).argmin(1)].reshape(col.shape)
    return Image.fromarray(np.dstack([q * solid[..., None], solid * 255]).astype(np.uint8), 'RGBA')


def tone(p):
    """What the toning above does to plain colours (for the machines' own)."""
    p = p.astype(np.float32)
    g = p.mean(-1, keepdims=True)
    t = (g / 150).clip(0, 1)
    return (g + (p - g) * .95) * (.86 + .10 * t) * (np.array((.88, .95, 1.08)) * (1 - t) + np.array((.98, .99, 1.)) * t)


if __name__ == '__main__':
    work, dst = sys.argv[1], sys.argv[2]
    walk = 'results/roger-b/slim2'
    part, parts = map(int, sys.argv[3].split('/')) if len(sys.argv) > 3 else (0, 1)
    px = [np.asarray(Image.open('%s/%s' % (walk, f)).convert('RGBA')) for f in sorted(os.listdir(walk)) if f.endswith('.png')]
    base = np.unique(np.concatenate([p[p[..., 3] > 0][:, :3] for p in px]), axis=0).astype(np.float32)
    place, same = json.load(open(work + '/place.json')), json.load(open(work + '/same.json'))
    views = sorted({int(n.split('_')[0]) for n in place})
    mine = set(views[part::parts])
    place = {n: p for n, p in place.items() if int(n.split('_')[0]) in mine}
    raws, extra = {}, {}
    for n, p in place.items():
        r = '%s/raw/%s.png' % (work, n)
        if not os.path.exists(r):
            continue
        v = int(n.split('_')[0])
        q = dict(p, scale=p['k'] * 4, w=p['w'] / 4 - 2, h=p['h'] / 4 - 2, x=p['x'] + p['k'] * 4, y=p['y'] + p['k'] * 4)
        q = {k: (int(x) if isinstance(x, float) else x) for k, x in q.items()}
        raws[n] = ki.cutout(r, q)
        if v in MACHINE:
            extra.setdefault(v, []).append(raws[n][0][raws[n][1]][::37])
    extra = {v: ki.make_palette(np.concatenate(e), 26) for v, e in extra.items()}
    for v in extra:
        if v in (22, 23, 25, 26, 260, 261, 852):    # the lamp's greens and yellows, too few pixels to win a place
            extra[v] = np.vstack([extra[v], [(48, 104, 44), (76, 150, 62), (120, 196, 92), (250, 214, 96), (255, 240, 170), (120, 196, 196), (70, 140, 150)]]).astype(np.float32)
    done = {}
    for n, (rgb, m) in raws.items():
        v, l, c = map(int, n.split('_'))
        pal, fin = ki.ROGER, base
        if v in extra:
            pal = np.vstack([ki.ROGER, extra[v]])
            fin = np.vstack([base, tone(extra[v])]).astype(np.float32)
        small, cover = ki.outline(*ki.shrink(rgb, m, pal, place[n]['w'], place[n]['h'], 1.0))
        # nothing far outside the game's own picture (it is what may show in front of the room)
        a = np.asarray(Image.open('dump/view_%03d/loop_%02d_cel_%02d.png' % (v, l, c)).convert('RGBA'))[..., 3] > 0
        near = np.pad(np.kron(a, np.ones((4, 4), bool)), 4)
        gy, gx = (cover.shape[0] - near.shape[0]) // 2, (cover.shape[1] - near.shape[1]) // 2
        if gy or gx:                            # art with a wider margin
            small, cover = small[gy:gy + near.shape[0], gx:gx + near.shape[1]], cover[gy:gy + near.shape[0], gx:gx + near.shape[1]]
        near = ndimage.binary_dilation(near, np.ones((3, 3)), iterations=2 if v == 24 and l in (1, 2) else 7)
        if (cover & ~near).any():
            small, cover = ki.outline(small, cover & near)
        done[n] = finish(v, l, c, small.astype(np.float32), cover, fin)
    for n, (src, flip) in same.items():
        if src in done:
            done[n] = done[src].transpose(Image.FLIP_LEFT_RIGHT) if flip else done[src]
    for n, im in done.items():
        v, l, c = map(int, n.split('_'))
        os.makedirs('%s/view_%03d' % (dst, v), exist_ok=True)
        im.save('%s/view_%03d/loop_%02d_cel_%02d.png' % (dst, v, l, c))
    print(len(done), 'cels')
