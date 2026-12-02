"""Paint pupils into eye whites of a 4x background (picture 430: Roger's rolled-back eyes).
The whites are found near the given points, and a green iris + pupil + catchlight is drawn into each,
clipped to the white so the lids cover the edges. Drawn at 4x and shrunk, for smooth edges.
usage: add_pupils.py IN.png OUT.png X,Y [X,Y ...]   (rough eye centres in the 1280x800 picture)"""
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

src, dst = sys.argv[1], sys.argv[2]
centres = [tuple(int(v) for v in p.split(',')) for p in sys.argv[3:]]
img = Image.open(src).convert('RGB')
a = np.asarray(img).astype(np.int32)
out = img.copy()
LOOK_X, LOOK_Y = 0.18, 0.05  # where he looks, as a share of the eye's size (right, slightly down)

for cx, cy in centres:
    # the white around the point: bright, low-saturation pixels connected to it
    R = 70
    x0, y0 = max(0, cx - R), max(0, cy - R)
    win = a[y0:cy + R, x0:cx + R]
    white = (win.min(axis=2) > 170) & ((win.max(axis=2) - win.min(axis=2)) < 60)
    # keep the blob that touches the centre
    seen = np.zeros_like(white)
    stack = [(cy - y0, cx - x0)]
    while stack:
        y, x = stack.pop()
        if y < 0 or x < 0 or y >= white.shape[0] or x >= white.shape[1] or seen[y, x] or not white[y, x]:
            continue
        seen[y, x] = True
        stack.extend(((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)))
    ys, xs = np.nonzero(seen)
    if len(ys) < 20:
        print('no eye white near', cx, cy)
        continue
    ex0, ex1, ey0, ey1 = xs.min() + x0, xs.max() + x0, ys.min() + y0, ys.max() + y0
    ew, eh = ex1 - ex0 + 1, ey1 - ey0 + 1
    icx = (ex0 + ex1) / 2 + LOOK_X * ew
    icy = (ey0 + ey1) / 2 + LOOK_Y * eh
    ir = eh * 0.62  # iris a bit taller than the opening, so the lids cut it
    S = 4
    bx0, by0 = int(icx - ir) - 4, int(icy - ir) - 4
    size = int(ir * 2) + 8
    layer = Image.new('RGBA', (size * S, size * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    c = size * S / 2
    rI, rP = ir * S, ir * 0.48 * S
    d.ellipse((c - rI, c - rI, c + rI, c + rI), fill=(28, 78, 40, 255))             # iris: Roger's green
    d.ellipse((c - rI * 0.82, c - rI * 0.82, c + rI * 0.82, c + rI * 0.82), fill=(60, 132, 66, 255))
    d.ellipse((c - rP, c - rP, c + rP, c + rP), fill=(14, 10, 8, 255))              # pupil
    hl = rI * 0.22
    d.ellipse((c - rI * 0.45 - hl, c - rI * 0.5 - hl, c - rI * 0.45 + hl, c - rI * 0.5 + hl), fill=(255, 255, 255, 235))
    layer = layer.resize((size, size), Image.LANCZOS)
    # only inside the white (the lids hide the rest), with a soft edge
    clip = np.zeros((size, size), np.uint8)
    for yy in range(size):
        for xx in range(size):
            gy, gx = by0 + yy, bx0 + xx
            if y0 <= gy < y0 + seen.shape[0] and x0 <= gx < x0 + seen.shape[1] and seen[gy - y0, gx - x0]:
                clip[yy, xx] = 255
    clip_img = Image.fromarray(clip).filter(ImageFilter.GaussianBlur(0.8))
    alpha = np.minimum(np.asarray(layer)[..., 3].astype(np.float32), np.asarray(clip_img).astype(np.float32)) / 255
    base = np.asarray(out.crop((bx0, by0, bx0 + size, by0 + size))).astype(np.float32)
    rgb = np.asarray(layer)[..., :3].astype(np.float32)
    mixed = base * (1 - alpha[..., None]) + rgb * alpha[..., None]
    out.paste(Image.fromarray(mixed.round().astype(np.uint8)), (bx0, by0))
    print('eye at %d,%d-%d,%d: iris radius %.0f' % (ex0, ey0, ex1, ey1, ir))
out.save(dst)
