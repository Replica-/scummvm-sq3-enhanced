"""Which of the original's details a redraw lost, cell by cell.

usage: detail_check.py ORIGINAL_VIEW.png REDRAW_VIEW.png OUT_PREFIX [x0,y0,x1,y1 ...]   (16:9 views; boxes in 320x180 units are left out: sprites)
The original is recoloured with the colours the redraw gives each of its 16, both are blurred past the dithering, and
in each 20x20 cell the redraw's local contrast is projected on the original's: 100 % = every mark and colour is there.
Writes PREFIX_map.png (red = most detail lost), PREFIX_cells.png (worst cells side by side); prints the ranking."""
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from smooth_strokes import blur

C = 20


def compare(orig, new, skip=()):
    o = np.asarray(orig.convert('RGB').resize((320, 180), Image.NEAREST)).astype(np.float32) / 255
    n = np.asarray(new.convert('RGB').resize((320, 180), Image.BOX)).astype(np.float32) / 255
    want = np.zeros_like(o)
    for c in np.unique(o.reshape(-1, 3), axis=0):
        m = (o == c).all(-1)
        want[m] = np.median(n[m], axis=0)
    # a colour the redraw dropped altogether has no colour of its own left there: keep some of the original's
    want = 0.6 * want + 0.4 * o
    hp = [blur(a, 0.8) - blur(a, 5) for a in (want, n)]
    ok = np.ones((180, 320), bool)
    for x0, y0, x1, y1 in skip:
        ok[y0:y1, x0:x1] = False
    kept, lost = np.ones((9, 16)), np.zeros((9, 16))
    for r in range(9):
        for c in range(16):
            s = np.s_[r * C:(r + 1) * C, c * C:(c + 1) * C]
            m = ok[s]
            if m.mean() < 0.4:
                continue
            w, h = hp[0][s][m], hp[1][s][m]
            e = (w * w).sum()
            kept[r, c] = np.clip((w * h).sum() / (e + 1e-3), 0, 1)
            lost[r, c] = np.sqrt(e / m.sum()) * (1 - kept[r, c])
    return kept, lost


if __name__ == '__main__':
    orig, new = (Image.open(f).convert('RGB') for f in sys.argv[1:3])
    kept, lost = compare(orig, new, [tuple(map(int, a.split(','))) for a in sys.argv[4:]])
    order = sorted(((lost[r, c], r, c) for r in range(9) for c in range(16)), reverse=True)
    print('average kept %.0f%%' % (100 * kept[lost > 0].mean()))
    for v, r, c in order[:14]:
        print('%s%d kept %.0f%% lost %.3f' % ('ABCDEFGHI'[r], c + 1, 100 * kept[r, c], v))
    font = ImageFont.truetype('D:/development/sq3/hires-photo-sharp/ui/text.ttf', 24)
    m = new.resize((1600, 900), Image.LANCZOS)
    red = Image.new('RGB', m.size)
    a = Image.fromarray((np.clip(lost / lost.max(), 0, 1) * 190).astype(np.uint8)).resize(m.size, Image.NEAREST)
    m.paste((255, 30, 30), (0, 0), a)
    d = ImageDraw.Draw(m)
    for r in range(9):
        for c in range(16):
            d.rectangle((c * 100, r * 100, c * 100 + 100, r * 100 + 100), outline=(0, 0, 0))
            d.text((c * 100 + 4, r * 100 + 2), '%s%d' % ('ABCDEFGHI'[r], c + 1), font=font, fill=(255, 255, 255), stroke_width=2, stroke_fill=(0, 0, 0))
    m.save(sys.argv[3] + '_map.png')
    s = Image.new('RGB', (4 * 410, 3 * 440), (24, 24, 28))
    d = ImageDraw.Draw(s)
    for i, (v, r, c) in enumerate(order[:6]):
        for j, im in enumerate((orig, new)):
            k = im.width / 320
            x, y = i % 2 * 820 + j * 405, i // 2 * 440
            s.paste(im.crop(tuple(int(q * k) for q in (c * C - 5, r * C - 5, c * C + 25, r * C + 25))).resize((400, 400), Image.NEAREST), (x, y + 32))
            d.text((x + 6, y + 2), '%s%d %s' % ('ABCDEFGHI'[r], c + 1, ('original', 'redraw, %.0f%% kept' % (100 * kept[r, c]))[j]), font=font, fill=(245, 220, 140))
    s.save(sys.argv[3] + '_cells.png')
