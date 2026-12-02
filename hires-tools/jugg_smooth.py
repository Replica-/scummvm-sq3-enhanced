"""Smoothed-gradient versions of the Juggernaut backgrounds: an edge-preserving (guided) filter flattens
the colour banding into gradients but keeps outlines and small details.
usage: jugg_smooth.py SCRATCH OUT_DIR [extra_source_name=path ...]"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

S, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)
var = os.path.join(S, 'variants')
sources = {
    'j045': os.path.join(S, 'room2_hd', 'bg_d0.45.png'),
    'j060': os.path.join(var, 'j060_merged.png'),
    'jsnes': os.path.join(var, 'jsnes_merged.png'),
    'jvga': os.path.join(var, 'jvga_merged.png'),
}
for extra in sys.argv[3:]:
    k, v = extra.split('=', 1)
    sources[k] = v
names = {'j045': 'Juggernaut 0.45', 'j060': 'Juggernaut 0.6 repaint', 'jsnes': 'Juggernaut "16-bit SNES"',
         'jvga': 'Juggernaut "Sierra VGA"', 'jsoft050': 'Juggernaut "soft gradients" 0.5',
         'jsoft055': 'Juggernaut "soft gradients" 0.55'}


def box(a, r):
    """Mean over a (2r+1)^2 window, via cumulative sums (edges clamped)."""
    p = np.pad(a, ((r + 1, r), (r + 1, r), (0, 0)), mode='edge')
    c = p.cumsum(0).cumsum(1)
    k = 2 * r + 1
    return (c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]) / (k * k)


def guided(img, r, eps):
    """Self-guided filter per channel (He et al.): smooths where variation is below eps, keeps edges."""
    I = img.astype(np.float32) / 255.0
    m = box(I, r)
    v = box(I * I, r) - m * m
    a = v / (v + eps)
    b = m - a * m
    q = box(a, r) * I + box(b, r)
    return (q.clip(0, 1) * 255).astype(np.uint8)


def grid2(img):
    h, w = img.shape[:2]
    small = Image.fromarray(img).resize((w // 2, h // 2), Image.BOX)
    return np.asarray(small.resize((w, h), Image.NEAREST))


made = []
for key, path in sources.items():
    if not os.path.exists(path):
        print('missing', key)
        continue
    a = np.asarray(Image.open(path).convert('RGB').resize((1280, 760), Image.LANCZOS))
    soft = guided(a, 6, 0.004)
    softer = guided(guided(a, 10, 0.012), 4, 0.004)
    for tag, img, label in (('raw', a, 'as generated'), ('soft', soft, 'gradients smoothed'),
                            ('softer', softer, 'gradients smoothed more'),
                            ('soft_grid', grid2(soft), 'smoothed, 2x pixel grid')):
        full = Image.new('RGB', (1280, 800))
        full.paste(Image.fromarray(img), (0, 40))
        fn = 'room1_%s_%s.png' % (key, tag)
        full.save(os.path.join(OUT, fn))
        made.append((key, tag, '%s: %s' % (names.get(key, key), label), Image.fromarray(img)))

font = ImageFont.truetype('arial.ttf', 17)
cols, TW, TH, LH, PAD = 4, 480, 285, 26, 10
rows = (len(made) + cols - 1) // cols
sheet = Image.new('RGB', (PAD + cols * (TW + PAD), PAD + rows * (TH + LH + PAD)), (28, 28, 34))
d = ImageDraw.Draw(sheet)
for i, (_, _, label, img) in enumerate(made):
    x, y = PAD + (i % cols) * (TW + PAD), PAD + (i // cols) * (TH + LH + PAD)
    d.text((x, y + 3), label, fill=(235, 235, 235), font=font)
    sheet.paste(img.resize((TW, TH), Image.LANCZOS), (x, y + LH))
sheet.save(os.path.join(OUT, 'overview.png'))

# 1:1 crops of the wall and pod (where the gradients are), same layout
box_ = (300, 0, 780, 300)
cw, ch = box_[2] - box_[0], box_[3] - box_[1]
sheet = Image.new('RGB', (PAD + cols * (cw + PAD), PAD + rows * (ch + LH + PAD)), (28, 28, 34))
d = ImageDraw.Draw(sheet)
for i, (_, _, label, img) in enumerate(made):
    x, y = PAD + (i % cols) * (cw + PAD), PAD + (i // cols) * (ch + LH + PAD)
    d.text((x, y + 3), label, fill=(235, 235, 235), font=font)
    sheet.paste(img.crop(box_), (x, y + LH))
sheet.save(os.path.join(OUT, 'detail_1to1.png'))
print(len(made), 'images in', OUT)
