"""Room 2's sprites cut out of klein's own renders of them in the scene: the ship's hatch (view 12, closed and sliding open)
and the piece of wreckage on the floor (view 36 cel 0).

usage: klein_hatch.py OLD_SET DST_SET      (OLD_SET: view_012 and view_036 as klein_objects.py made them)
"""
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

old, dst = sys.argv[1:3]
R = 'results/klein-hatch/'


def load(name):
    """The render, as light and as coloured as the scene it was made from."""
    a, b = (np.asarray(Image.open(R + f).convert('RGB').filter(ImageFilter.GaussianBlur(0.6))).astype(np.float32) for f in (name + '_4242.png', name + '_in.png'))
    keep = np.ones(a.shape[:2], bool)
    keep[250:900, 200:880] = False
    gain = b[keep].mean(0) / a[keep].mean(0)
    print(name, 'gain', gain)
    return a * (gain * 0.5 + 0.5)


def place(a, x0, y0, scale, w, h, k=4):
    """The part of a render a sprite covers, at k times its size. x0, y0: the sprite's corner in the render."""
    im = Image.fromarray(a.clip(0, 255).astype(np.uint8))
    return np.asarray(im.transform((w * k, h * k), Image.AFFINE, (scale / k, 0, x0, 0, scale / k, y0), Image.BICUBIC)).astype(np.float32)


def shrink(rgb, alpha, k=4):
    h, w = alpha.shape
    al = alpha.reshape(h // k, k, w // k, k).mean((1, 3))
    c = (rgb * alpha[..., None]).reshape(h // k, k, w // k, k, 3).mean((1, 3)) / np.maximum(al, 1e-3)[..., None]
    return Image.fromarray(np.dstack([c, al * 255]).clip(0, 255).round().astype(np.uint8))


def alpha_of(f, k=4):
    m = Image.open(f).convert('RGBA').getchannel('A')
    m = m.resize((m.width * k, m.height * k), Image.BICUBIC)
    return np.asarray(m).astype(np.float32) / 255


# the wreckage
a = load('thing')
W, H = 116, 84
s = 2 / 0.375
rgb = place(a, (1344 - 1267) / 0.375, (1304 - 1136) / 0.375, s, W, H)
line = [(38, 480), (60, 440), (235, 260), (270, 240), (520, 112), (605, 104), (712, 42), (1095, 42), (1200, 112), (1355, 252), (1380, 310),
        (1380, 540), (1260, 735), (1005, 745), (855, 820), (720, 826), (205, 818), (72, 712), (38, 690)]
m = Image.new('L', (W * 4, H * 4), 0)
pts = [((280 + x / 3) / s - (1344 - 1267) / 2, (540 + y / 3) / s - (1304 - 1136) / 2) for x, y in line]
ImageDraw.Draw(m).polygon([(x * 4, y * 4) for x, y in pts], fill=255)
shrink(rgb, np.asarray(m).astype(np.float32) / 255).save(dst + '/view_036/loop_00_cel_00.png')

# the hatch: the seal stays, the door slides up behind it
a = load('hatch')
W, H = 180, 164
rgb = place(a, (928 - 852) * 2, (712 - 620) * 2, 4, W, H)
V = old + '/view_012/loop_%02d_cel_%02d.png'
whole = alpha_of(V % (1, 0))
ring = alpha_of(V % (0, 4))
hole = np.clip(whole - ring, 0, 1)
core = Image.fromarray((hole * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(15)).filter(ImageFilter.MaxFilter(21))
hole *= np.asarray(core) > 127            # not the slivers along the seal's outside
slot = np.clip(whole - alpha_of(V % (0, 0)), 0, 1)
shrink(rgb, whole).save(dst + '/view_012/loop_01_cel_00.png')
ys, xs = np.nonzero(hole > 0.5)
print('hole', xs.min(), xs.max(), ys.min(), ys.max())


# what of the closed door's rim lies on the seal is gone once the door has moved
rim = np.asarray(Image.fromarray(((hole > 0.5) * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(61)).filter(ImageFilter.GaussianBlur(2))).astype(np.float32) / 255
rim = (rim * np.clip((rgb.max(-1) - 34) / 20, 0, 1))[..., None]
seal = rgb * (1 - rim) + np.array((20, 22, 28), np.float32) * rim


def moved(x, up):
    dx, dy = int(round(-up * 0.36)), -int(round(up))
    out = np.zeros_like(x)
    out[:x.shape[0] + dy, :x.shape[1] + dx or None] = x[-dy:, -dx:]
    return out


for n in range(5):
    want = alpha_of(V % (0, n)) * (hole > 0.5)
    want[:int(ys.min() + 200)] = 0            # only the door's lower edge tells how far up it is
    best = min(range(0, 660, 4), key=lambda up: np.abs((moved(hole, up) * hole)[ys.min() + 200:] - want[ys.min() + 200:]).sum()) if n else 0
    if n == 4:
        best = 660
    door = moved(hole * (1 - slot), best) * hole if best < 650 else hole * 0
    al = np.maximum(ring, door)
    c = np.where((ring > 0.5)[..., None], seal if n else rgb, moved(rgb, best) if 0 < best < 650 else rgb)
    shrink(c, al).save(dst + '/view_012/loop_00_cel_%02d.png' % n)
    print('cel', n, 'up', best / 4)
