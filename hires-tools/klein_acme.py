"""The rocket's ACME lettering in room 3: the garbled letters are painted over with the hull's own colours and brushwork,
the collar the A had broken is mended, and the word is set again up the rocket, bent round it and a little worn.

usage: klein_acme.py PIC_003_2X.png OUT_2X.png      (2560x1600; the painting as first installed, not its own output)
Places are in the crop at (1200, 480), 400x300, shown at 2x: display units, 800x600.
"""
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from smooth_strokes import blur

X, Y, W, H = 1200, 480, 400, 300
O = np.array((145., 275.))                 # the hull's left edge at the collar
AX, PE = np.array((.454, -.891)), np.array((.891, .454))   # up the rocket, across it
EDGE = np.polyval(np.polyfit((0, 60, 112, 200, 260, 309, 415, 501, 592), (0, -31, -46, -68, -79, -78, -34, 19, 105), 4), np.arange(0, 601, 20))
S = 4                                      # masks and letters are drawn at 4x of the picture


def bend(u):
    """How far up the rocket a line round it lies at u across (fitted to the collar's edge)."""
    return np.interp(u, np.arange(0, 601, 20), EDGE)


def mask(draw, soft=0.8):
    m = Image.new('L', (W * S, H * S), 0)
    draw(ImageDraw.Draw(m))
    return np.asarray(m.resize((W, H), Image.BOX).filter(ImageFilter.GaussianBlur(soft))).astype(np.float32)[..., None] / 255


def poly(*pts, soft=1.2):
    return mask(lambda d: d.polygon([(x * S / 2, y * S / 2) for x, y in pts], fill=255), soft)


def line(pts, width):
    return mask(lambda d: d.line([(x * S / 2, y * S / 2) for x, y in pts], fill=255, width=int(width * S / 2), joint='curve'), 0.6)


pic = Image.open(sys.argv[1]).convert('RGB')
assert pic.size == (2560, 1600)
a = np.asarray(pic.crop((X, Y, X + W, Y + H))).astype(np.float32)
yy, xx = np.mgrid[0:H, 0:W] * 2.0
U, V = ((xx - O[0]) * PE[0] + (yy - O[1]) * PE[1]), ((xx - O[0]) * AX[0] + (yy - O[1]) * AX[1])

letters = poly((232, 392), (262, 310), (280, 280), (310, 215), (345, 185), (372, 105), (440, 98), (468, 112), (550, 145), (528, 238),
               (492, 262), (452, 318), (408, 352), (385, 425), (372, 470), (330, 440), soft=2.5)
wedge = poly((176, 424), (170, 440), (240, 378), (330, 418), (362, 425), (372, 492), (300, 512), (258, 520))
hull = (V > bend(U) + 14) & (U > 14) & (U < 520) & (V < 290) & ~((xx > 470) & (yy < 80))
bad = np.maximum(letters, wedge)[..., 0] > 0.004
slot = (xx > 280) & (xx < 380) & (yy < 100)

# the hull's paint where the letters were: mostly what lies up and down the rocket at the same place across it
src = (hull & ~bad & ~slot & (a.mean(-1) > 70))[::3, ::3]
sy, sx = np.nonzero(src)
sy, sx = sy * 3, sx * 3
low = blur(a, 1.5)
ty, tx = np.nonzero(bad)
smooth = a.copy()
for i in range(0, len(ty), 1500):
    y, x = ty[i:i + 1500], tx[i:i + 1500]
    du, dv = U[y, x][:, None] - U[sy, sx][None], V[y, x][:, None] - V[sy, sx][None]
    w = np.exp(-du ** 2 / (2 * 16 ** 2)) * (np.exp(-dv ** 2 / (2 * 40 ** 2)) + 0.03 * np.exp(-dv ** 2 / (2 * 120 ** 2))) + 1e-12
    smooth[y, x] = (w @ low[sy, sx]) / w.sum(1, keepdims=True)
# brushwork: fine streaks up the rocket, as strong as those on a clean piece of the hull
strength = (a - blur(a, 4))[188:228, 228:290].std()
rows = np.random.default_rng(5).standard_normal((60, 700, 1)).astype(np.float32)
rows = blur(rows, 0.9)
gu, gv = np.clip(U + 60, 0, 698), np.clip((V + 200) / 14, 0, 58)
iu, iv = gu.astype(int), gv.astype(int)
fu, fv = (gu - iu)[..., None], (gv - iv)[..., None]
grain = (rows[iv, iu] * (1 - fu) + rows[iv, iu + 1] * fu) * (1 - fv) + (rows[iv + 1, iu] * (1 - fu) + rows[iv + 1, iu + 1] * fu) * fv
grain = grain / grain.std() * strength * 0.8 + np.random.default_rng(6).standard_normal((H, W, 1)).astype(np.float32) * strength * 0.35
out = a * (1 - letters) + (smooth + grain) * letters

# the collar's band, from its light left end to its grey right end, under the hull's edge
t = np.clip((xx - 215) / 110, 0, 1)[..., None]
left = np.median(a[190:204, 96:112].reshape(-1, 3), axis=0)
right = np.median(a[246:254, 180:215].reshape(-1, 3), axis=0)
out = out * (1 - wedge) + (left * (1 - t) + right * t + grain * 0.8) * wedge
above = Image.fromarray(((V > bend(U)) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8))
above = np.asarray(above).astype(np.float32)[..., None] / 255 * wedge
out = out * (1 - above) + (smooth + grain) * above
ink = np.array((20, 20, 24), np.float32)
for stroke in (line([(234, 372), (262, 397), (295, 423), (330, 447), (365, 468), (400, 482), (440, 490)], 6),
               line([(160, 435), (188, 459), (215, 481), (240, 500), (268, 518)], 9)):
    out = out * (1 - stroke) + ink * stroke

# the word: flat at first, then each spot of the hull looks up its place in it
FW, FH = 1320, 480
font = ImageFont.truetype('C:/Windows/Fonts/impact.ttf', 600)
box = font.getbbox('ACME')
word = Image.new('L', (box[2] - box[0], box[3] - box[1]), 0)
ImageDraw.Draw(word).text((-box[0], -box[1]), 'ACME', font=font, fill=255)
word = np.asarray(word.resize((FW, FH), Image.LANCZOS))
U0, U1, V0, V1 = 138, 272, 30, 332          # its top and foot across the hull, its start and end above the collar
by, bx = (np.mgrid[0:H * S, 0:W * S] + 0.5) * 2 / S
bu = (bx - O[0]) * PE[0] + (by - O[1]) * PE[1]
bv = (bx - O[0]) * AX[0] + (by - O[1]) * AX[1] - bend(bu)
gx, gy = (bv - V0) / (V1 - V0) * FW, (bu - U0) / (U1 - U0) * FH
ok = (gx >= 0) & (gx < FW) & (gy >= 0) & (gy < FH)
m = np.zeros(ok.shape, np.uint8)
m[ok] = word[gy[ok].astype(int), gx[ok].astype(int)]
m = np.asarray(Image.fromarray(m).resize((W, H), Image.BOX).filter(ImageFilter.GaussianBlur(0.5))).astype(np.float32)[..., None] / 255
# old paint: the hull's own strokes show in it, a few chips are gone
chips = blur(np.random.default_rng(3).standard_normal((H, W, 1)).astype(np.float32), 1.8)
chips = np.clip((chips / chips.std() - 2.7) * 1.5, 0, 1)
m = m * (1 - chips * 0.8)
out = out * (1 - m) + (np.array((30, 30, 34), np.float32) + grain * 0.7 + (blur(out, 6) - 90) * 0.06) * m

pic.paste(Image.fromarray(out.clip(0, 255).round().astype(np.uint8)), (X, Y))
pic.save(sys.argv[2])
