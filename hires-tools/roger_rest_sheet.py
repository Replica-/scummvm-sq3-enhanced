"""usage: roger_rest_sheet.py OUT.png SCALE V:L:C,... DIR [DIR ...]   (the first row is the game's own cel, then each DIR)"""
import os
import sys

from PIL import Image, ImageDraw

out, z, fr, dirs = sys.argv[1], float(sys.argv[2]), [tuple(map(int, f.split(':'))) for f in sys.argv[3].split(',')], ['dump'] + sys.argv[4:]
rows = []
for d in dirs:
    r = []
    for v, l, c in fr:
        p = '%s/view_%03d/loop_%02d_cel_%02d.png' % (d, v, l, c)
        im = Image.open(p).convert('RGBA') if os.path.exists(p) else Image.new('RGBA', (8, 8))
        k = z * 4 if d == 'dump' else z
        r.append(im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.NEAREST if k >= 1 else Image.BOX))
    rows.append(r)
ws = [max(r[i].width for r in rows) + 10 for i in range(len(fr))]
hs = [max(i.height for i in r) + 8 for r in rows]
S = Image.new('RGB', (sum(ws), sum(hs) + 14), (90, 102, 112))
y = 14
for r, h in zip(rows, hs):
    x = 0
    for i, im in enumerate(r):
        S.paste(im, (x + (ws[i] - im.width) // 2, y + (h - im.height) // 2), im)
        x += ws[i]
    y += h
d, x = ImageDraw.Draw(S), 0
for w, f in zip(ws, fr):
    d.text((x + 3, 1), '%d:%d:%d' % f, fill=(255, 220, 120))
    x += w
S.save(out)
print(S.size)
