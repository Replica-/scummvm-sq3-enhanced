"""Room objects recoloured and smoothed to sit in klein's painted rooms: neon EGA colours become the paintings' paint
(magenta -> dusty plum, cyan -> teal, blue -> steel blue, ...), stepped edges become smooth ones. Shapes stay put.

usage: klein_objects.py SRC_SET DST_SET VIEW [VIEW ...]      e.g. hires-photo-sharp hires-photo-sharp/klein 13 22
"""
import glob
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

K = 4    # worked out at 4x the art, then averaged down
PAD = 8
# hue -> the paint at full brightness (hues between two entries are blended)
HUES = [0, 60, 120, 180, 225, 245, 300, 330, 360]
PAINT = np.array([(176, 48, 40), (214, 184, 58), (88, 146, 62), (92, 166, 156), (80, 122, 162), (72, 110, 152),
                  (122, 80, 130), (150, 70, 100), (176, 48, 40)], float)
SLEEVE = (188, 14, 172)  # klein Roger's own sleeves at full brightness
METAL = (13, 29, 33, 36)  # scratched and grained like the paintings' metal, lit from above
WALK = {6: (0.40, 0.48, 0.70), 32: (1.22, 1.22, 1.30)}  # Roger's walk (view 0) in deep shade / in the lamp light, 12 pixels in
# views with Roger in them: rows (as a part of the cel's height) his hair can be in, per loop or for all
HAIR = {22: 0.52, 192: 0.35, **dict.fromkeys((14, 16, 17, 19, 21, 23, 24, 25, 26, 31, 35, 260, 261), 1.0)}
HAIR_CELS = {(13, 0, 2): 0.4, (750, 1, 1): 0.5, (750, 1, 2): 0.5}
LUM = [0, 24, 50, 72, 110, 170]
BLONDE = np.array([(70, 44, 18), (138, 92, 36), (206, 154, 66), (234, 192, 96), (250, 224, 150), (255, 240, 190)], float)
# how far outlines are rounded, in art pixels (2.0 when not given)
SMOOTH = {7: 2.5, 18: 2.5, **dict.fromkeys((10, 14, 15, 16, 17, 19, 21, 22, 23, 24, 25, 26, 35, 192, 260, 261, 750, 752), 1.0)}


TONE = {34: (0.50, 0.56, 0.66)}  # the rats' heads close by, in the dark
HULL = (759, 1, 0)  # the hole blown in the scow, in the hull's own blue


def paint(rgb, roger, closeup=False):
    table = PAINT.copy()
    if closeup:  # Roger's head filling the view: his skin is drawn plain red
        table[0] = table[8] = (238, 164, 126)
    if roger:
        table[6] = SLEEVE
    hi, lo = rgb.max(-1), rgb.min(-1)
    c = np.maximum(hi - lo, 1e-3)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    hue = np.where(hi == r, ((g - b) / c) % 6, np.where(hi == g, (b - r) / c + 2, (r - g) / c + 4)) * 60
    sat = c / np.maximum(hi, 1)
    new = np.dstack([np.interp(hue, HUES, table[:, k]) for k in range(3)]) * (hi / 255)[..., None]
    new = new * sat[..., None] + hi[..., None] * (1 - sat[..., None])  # tints stay tints
    amount = np.clip((sat - 0.35) / 0.3, 0, 1)
    amount = np.where((hue > 8) & (hue < 50), 0, amount)  # skin, hair, leather
    return rgb * (1 - amount[..., None]) + new * amount[..., None]


def blonde(rgb, rows):
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    hair = (r > 42) & (r < 190) & (r > g + 10) & (g >= b) & (b < r * 0.45) & (g < r * 0.8) & (g > r * 0.25)
    hair[int(rows * rgb.shape[0]):] = False
    lum = r * 0.299 + g * 0.587 + b * 0.114
    new = np.dstack([np.interp(lum, LUM, BLONDE[:, k]) for k in range(3)])
    return np.where(hair[..., None], new, rgb)


def cel(im, view, loop, n):
    a = np.asarray(im.convert('RGBA'))
    h, w = a.shape[:2]
    solid = a[..., 3] > 127
    if not solid.any():
        return im
    rgb = a[..., :3].astype(float)
    # Roger in deep shade is drawn blue all over: as dark as his shaded walk
    blue = (rgb[..., 2] > 100) & (rgb[..., 2] > rgb[..., 0] * 1.6) & solid
    shade = view in (16, 19) and blue.sum() > solid.sum() * 0.25
    rows = HAIR.get(view) or HAIR_CELS.get((view, loop, n))
    if rows:
        rgb = blonde(rgb, rows)
    head = view == 31 and w > 300
    if head:  # the solid black of his hair is its shaded side
        dark = Image.fromarray(((rgb.max(-1) < 40) & solid).astype(np.uint8) * 255).filter(ImageFilter.MedianFilter(9))
        dark = np.asarray(dark.filter(ImageFilter.GaussianBlur(3))).astype(float)[..., None] / 255
        rgb = rgb * (1 - dark) + np.array([112, 76, 32]) * dark
    rgb = paint(rgb, bool(rows) and view != 13, head)
    if (view, loop, n) == (13, 0, 2):  # Roger riding the bucket: his face is drawn red, his grey vest green
        r, g, b = (np.asarray(im.convert('RGB')).astype(float)[..., k] for k in range(3))
        hi = np.maximum(np.maximum(r, g), b)
        y = np.arange(h)[:, None]
        pink = (r > g * 1.6) & (b > g * 1.6)
        red = (r > 1.5 * g) & (r > 1.5 * b) & (r > 110)
        for where, tone in ((red | (pink & (y < 52)), (246, 172, 132)), ((g > r * 1.08) & (g > b * 1.08), (168, 170, 172)),
                            (pink & (y >= 52), SLEEVE)):
            where = where & (y < 100) & ~((r < 190) & (b < r * 0.45) & (g > r * 0.25))
            rgb = np.where(where[..., None], np.array(tone) * np.clip(hi / 235, 0.45, 1)[..., None], rgb)
    rgb = rgb * TONE.get(view, (1, 1, 1))
    if (view, loop, n) == HULL:
        rgb = rgb.mean(-1, keepdims=True) * np.array([0.42, 0.92, 1.35]) * 0.9
    if shade:
        rgb = rgb * 0.62
    if view in (7, 18):  # his shadow on the red wall
        rgb[:] = (58, 14, 13)
    # colour runs on past the edge, so the smoothed outline never picks up the see-through part's colour
    p = np.pad(rgb, ((PAD, PAD), (PAD, PAD), (0, 0)))
    m = np.pad(solid, PAD)
    for _ in range(PAD):
        if m.all():
            break
        s, t = np.zeros_like(p), np.zeros(m.shape)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            mm = np.roll(m, (dy, dx), (0, 1))
            s += np.roll(p, (dy, dx), (0, 1)) * mm[..., None]
            t += mm
        grow = ~m & (t > 0)
        p[grow] = s[grow] / t[grow][:, None]
        m = m | grow
    H, W = p.shape[:2]
    big = Image.fromarray(p.clip(0, 255).astype(np.uint8)).filter(ImageFilter.MedianFilter(3)).resize((W * K, H * K), Image.BICUBIC)
    big = np.asarray(big).astype(float)
    if view in METAL:
        rng = np.random.default_rng(view)  # the same marks in every frame
        marks = Image.new('L', (W * K, H * K), 128)
        d = ImageDraw.Draw(marks)
        for _ in range(W * H // 260):
            x, y, n2, ang = rng.uniform(0, W * K), rng.uniform(0, H * K), rng.uniform(12, 90), rng.uniform(0, 6.28)
            d.line([x, y, x + n2 * np.cos(ang), y + n2 * np.sin(ang)], fill=int(rng.choice([80, 100, 165, 200])), width=int(rng.integers(2, 5)))
        grain = Image.fromarray(rng.integers(0, 256, (H * K // 10 + 1, W * K // 10 + 1), np.uint8)).resize((W * K, H * K), Image.BICUBIC)
        light = 1 + (np.asarray(marks).astype(float) - 128) / 230 + (np.asarray(grain).astype(float) - 128) / 2200
        big *= (light * np.linspace(1.15, 0.8, H * K)[:, None])[..., None]
    # a cel cut straight at its own border goes on past it: only outlines inside the cel are rounded
    edge = np.pad(solid, PAD, mode='edge')
    r = SMOOTH.get(view, 2.0) * K
    body = Image.fromarray(edge.astype(np.uint8) * 255).resize((W * K, H * K), Image.NEAREST).filter(ImageFilter.GaussianBlur(r))
    body = (np.asarray(body) > 127).astype(float)
    if view in METAL:  # the paintings' thin dark outline
        core = np.asarray(Image.fromarray((body * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(3.5))).astype(float) / 255
        big *= np.clip((core - 0.5) / 0.42, 0.12, 1)[..., None]
    out = np.dstack([big.clip(0, 255) * body[..., None], body * 255])
    out = out.reshape(H, K, W, K, 4).mean((1, 3))[PAD:-PAD, PAD:-PAD]
    out[..., :3] /= np.maximum(out[..., 3:] / 255, 1e-3)
    return Image.fromarray(out.clip(0, 255).round().astype(np.uint8))


if __name__ == '__main__':
    src, dst = sys.argv[1:3]
    for v in map(int, sys.argv[3:]):
        fs = sorted(glob.glob('%s/view_%03d/loop_*.png' % (src, v)))
        d = '%s/view_%03d' % (dst, v)
        os.makedirs(d, exist_ok=True)
        for f in fs:
            name = os.path.basename(f)
            im = Image.open(f)
            if v in WALK:
                out = Image.new('RGBA', im.size)
                out.paste(Image.open('%s/view_000/%s' % (dst, name)).convert('RGBA'), (12, 12))
                a = np.asarray(out).astype(float)
                a[..., :3] *= WALK[v]
                out = Image.fromarray(a.clip(0, 255).round().astype(np.uint8))
            else:
                out = cel(im, v, int(name[5:7]), int(name[12:14]))
            out.save(d + '/' + name)
        print(v, len(fs), 'cels')
