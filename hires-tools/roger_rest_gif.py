"""Animations next to the game's own, moving. usage: roger_rest_gif.py OUT.gif SCALE COLUMNS V:L[=Name] ...   (SCALE: of the 4x art)"""
import os
import re
import glob
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

out, z, cols = sys.argv[1], float(sys.argv[2]), int(sys.argv[3])
FONT = 'D:/development/sq3/hires-photo-sharp/ui/text.ttf'
SET = 'hires-photo-sharp/klein'
f1, f2 = ImageFont.truetype(FONT, 20), ImageFont.truetype(FONT, 15)
tiles = []
for a in sys.argv[4:]:
    k, name = (a.split('=') + [''])[:2]
    v, l = map(int, k.split(':')[:2])
    lim = int(k.split(':')[2]) if k.count(':') > 1 else 99
    fs = sorted(glob.glob('dump/view_%03d/loop_%02d_cel_*.png' % (v, l)))[:lim]
    old, new = [], []
    for f in fs:
        o = Image.open(f).convert('RGBA')
        n = Image.open('%s/view_%03d/%s' % (SET, v, os.path.basename(f))).convert('RGBA')
        g = (n.width - o.width * 4) // 2
        b = Image.new('RGBA', n.size)
        b.paste(o.resize((o.width * 4, o.height * 4), Image.NEAREST), (g, g))
        sz = lambda i: (round(i.width * z), round(i.height * z))
        old.append(b.resize(sz(b), Image.NEAREST))
        new.append(n.resize(sz(n), Image.NEAREST))
    tiles.append((name, old, new))
hh = max(max(i.height for i in o + n) for _, o, n in tiles) + 44
ww = max(max(i.width for i in o) + max(i.width for i in n) for _, o, n in tiles) + 40
rows = (len(tiles) + cols - 1) // cols
base = Image.new('RGB', (cols * ww, rows * hh), (52, 62, 72))
d = ImageDraw.Draw(base)
for i, (name, o, n) in enumerate(tiles):
    x, y = i % cols * ww, i // cols * hh
    d.rectangle((x + 2, y + 2, x + ww - 3, y + hh - 3), fill=(70, 82, 92))
    d.text((x + ww // 2, y + 18), name, font=f1, fill=(255, 196, 92), anchor='mm')
frames = []
for t in range(24):
    im = base.copy()
    for i, (_, o, n) in enumerate(tiles):
        x, y = i % cols * ww, i // cols * hh
        for j, s in enumerate((o, n)):
            q = s[t % len(s)] if len(s) < 13 else s[t * len(s) // 24]
            im.paste(q, (x + ww * (1 + 2 * j) // 4 - q.width // 2, y + hh - 10 - max(k.height for k in s)), q)
    frames.append(im)
mix = Image.new('RGB', (base.width, base.height * 3))
for i in range(3):
    mix.paste(frames[i * 5], (0, i * base.height))
pal = mix.quantize(255, Image.Quantize.MAXCOVERAGE, kmeans=3, dither=Image.Dither.NONE)
fs = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
fs[0].save(out, save_all=True, append_images=fs[1:], duration=170, loop=0)
print(base.size)
