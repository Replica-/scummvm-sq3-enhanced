"""Original, B and C side by side: a still board, the three in the first scene, and all of them walking (gif).
usage: roger_compare.py OUTDIR"""
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

out = sys.argv[1]
FONT = 'D:/development/sq3/hires-photo-sharp/ui/text.ttf'
ROOM = Image.open('hires-photo-sharp/klein/pic_002_2x.png').convert('RGB')
SETS = [('B before', 'results/roger-b/view'), ('B slimmer', 'results/roger-b/slim1'), ('B slimmest', 'results/roger-b/slim2')]
COUNT = {0: 8, 1: 8, 2: 6, 3: 6}


def cel(path, l, c):
    im = Image.open('%s/loop_%02d_cel_%02d.png' % (path, l, c)).convert('RGBA')
    if path.startswith('dump'):
        im = im.resize((im.width * 4, im.height * 4), Image.NEAREST)
        big = Image.new('RGBA', (im.width + 8, im.height + 8))
        big.paste(im, (4, 4))
        im = big
    return im


def stand(im, s, x, y, w):
    sh = Image.new('L', im.size, 0)
    ImageDraw.Draw(sh).ellipse([x - w, y - w // 5, x + w, y + w // 6], fill=135)
    im.paste((8, 10, 16), (0, 0), sh.filter(ImageFilter.GaussianBlur(w // 9)))
    im.paste(s, (x - s.width // 2, y - s.height), s)


def up(s, k):
    return s.resize((s.width * k, s.height * k), Image.NEAREST)


text = lambda n: ImageFont.truetype(FONT, n)
floor = ROOM.crop((800, 1100, 1480, 1450))
board = Image.new('RGB', (2520, 1040), (14, 17, 23))
for i, (n, p) in enumerate(SETS):
    cell = floor.resize((832, 960), Image.LANCZOS)
    for (l, c), x in zip(((0, 2), (2, 0), (3, 1)), (180, 440, 680)):
        stand(cell, up(cel(p, l, c), 5), x, 850, 110)
    board.paste(cell, (i * 840 + 4, 76))
    ImageDraw.Draw(board).text((i * 840 + 20, 38), n, font=text(46), fill=(255, 196, 92), anchor='lm')
board.save(out + '/compare_large.png')

scene = ROOM.copy()
for i, (n, p) in enumerate(SETS):
    for (l, c), x, y in (((0, 2), 760 + i * 330, 1190), ((2, 0), 800 + i * 330, 1500)):
        stand(scene, up(cel(p, l, c), 2), x, y, 62)
        ImageDraw.Draw(scene).text((x, y + 26), n, font=text(28), fill=(255, 196, 92), anchor='mm', stroke_width=3, stroke_fill=(0, 0, 0))
scene.save(out + '/compare_scene.png')

k, cw, ch = 3, 250, 450
base = Image.new('RGB', (4 * cw + 0, 3 * (ch + 34)), (14, 17, 23))
cell = floor.resize((cw, ch), Image.LANCZOS)
for r, (n, p) in enumerate(SETS):
    for l in range(4):
        base.paste(cell, (l * cw, r * (ch + 34) + 34))
    ImageDraw.Draw(base).text((12, r * (ch + 34) + 17), n, font=text(24), fill=(255, 196, 92), anchor='lm')
frames = []
for t in range(24):
    im = base.copy()
    for r, (n, p) in enumerate(SETS):
        for l in range(4):
            stand(im, up(cel(p, l, t % COUNT[l]), k), l * cw + cw // 2, (r + 1) * (ch + 34) - 24, 66)
    frames.append(im)
pal = frames[2].quantize(255, dither=Image.Dither.NONE)
frames = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
frames[0].save(out + '/compare_walk.gif', save_all=True, append_images=frames[1:], duration=110, loop=0)
