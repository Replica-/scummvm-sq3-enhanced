"""The action bar of the klein set: a riveted steel console in the paintings' manner, with painted icons.

usage: klein_bar.py prep OUTDIR                 the plate and icon guides and jobs.json (for klein_run.py)
       klein_bar.py install OUTDIR SEEDP SEEDI DST     DST/bar.png, bar_down.png, bar_over.png, 2560x192 (VerbBar's _barFineArt)
Eight buttons, 320 wide each, in VerbBar::Verb's order; the item's window is centred at y = 74 (kWellMidY)."""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont
from scipy import ndimage

W, H, SLOT = 2560, 192, 320
NAMES = ['WALK', 'LOOK', 'USE', 'TALK', 'SMELL', 'ITEM', 'BAG', 'MENU']
EMOJI = ['\U0001F97E', '\U0001F441', '\U0001F9E4', '\U0001F4AC', '\U0001F443', None, '\U0001F392', '\u2699']
BTN = (20, 14, 300, 172)          # a button in its slot
WELL = (32, 24, 288, 124)         # its dark window
TAG = (90, 130, 230, 162)         # its name plate
CELL = 448                        # icon guides: 4 x 2 cells of this
KEY = (0, 177, 64)
PLATE = ('Repaint this picture as a sharp, richly detailed hand-painted adventure game prop: a long narrow steel control console of an old '
         'spaceship. Keep exactly the same composition: every panel, line and rivet stays in the same place with the same size and shape. '
         'Thick steel plate painted dark steel blue, clearly blue, with worn chipped edges showing brown rust, light scratches, small round '
         'rivets, bold dark ink outlines. Eight raised rectangular steel buttons in a row, each with an empty dark black window and an empty '
         'small blank dark name plate below it. Soft cool light from above. No text, no letters, no numbers, no icons')
ICONS = ('Repaint this picture as a sharp, richly detailed set of hand-painted adventure game icons, bold dark ink outlines, painted shading '
         'with cool light from above, slightly worn, like a painted comic. Keep every object in its place at its size. Top row: a sturdy brown '
         'and grey leather space boot; a single human eye with a teal green iris; a thick grey and orange space work glove, open; an ivory '
         'speech bubble with three dark dots. Bottom row: a human nose seen from the front, skin coloured; an olive green canvas backpack with '
         'leather straps; a heavy worn steel gear wheel. Plain flat green background. No text')


def prep(out):
    k = 2
    im = Image.new('RGB', (W * k, 256 * k), (0, 0, 0))
    d = ImageDraw.Draw(im)
    s = lambda *b: tuple(int(v * k) for v in b)
    oy = 32
    d.rectangle(s(0, oy, W, oy + H - 8), fill=(44, 78, 112), outline=(12, 14, 20), width=5 * k)
    d.line(s(6, oy + 7, W - 6, oy + 7), fill=(104, 144, 178), width=3 * k)
    for i in range(8):
        x = i * SLOT
        b = lambda r, g=0: s(x + r[0] - g, oy + r[1] - g, x + r[2] + g, oy + r[3] + g)
        d.rounded_rectangle(b(BTN, 5), 20 * k, fill=(14, 18, 26))
        d.rounded_rectangle(b(BTN), 16 * k, fill=(78, 116, 150))
        d.rounded_rectangle(s(x + BTN[0] + 5, oy + BTN[1] + 5, x + BTN[2] - 3, oy + BTN[3] - 3), 13 * k, fill=(56, 92, 126))
        d.rounded_rectangle(b(WELL, 4), 12 * k, fill=(116, 126, 138))
        d.rounded_rectangle(b(WELL), 10 * k, fill=(12, 16, 22))
        d.rounded_rectangle(b(TAG, 3), 7 * k, fill=(120, 128, 138))
        d.rounded_rectangle(b(TAG), 5 * k, fill=(16, 18, 24))
        for rx, ry in ((44, 150), (276, 150)):
            d.ellipse(s(x + rx - 6, oy + ry - 6, x + rx + 6, oy + ry + 6), fill=(150, 160, 172), outline=(16, 18, 24), width=2 * k)
        if i:
            d.line(s(x, oy + 12, x, oy + H - 20), fill=(16, 22, 32), width=4 * k)
    im.resize((W, 256), Image.LANCZOS).save(out + '/plate_in.png')
    sheet = Image.new('RGB', (4 * CELL, 2 * CELL), KEY)
    font = ImageFont.truetype('C:/Windows/Fonts/seguiemj.ttf', 300)
    n = 0
    for e in EMOJI:
        if e is None:
            continue
        g = Image.new('RGBA', (600, 600))
        ImageDraw.Draw(g).text((120, 100), e, font=font, embedded_color=True, fill=(120, 124, 130))
        g = g.crop(g.getbbox())
        f = 340 / max(g.size)
        g = g.resize((int(g.width * f), int(g.height * f)), Image.LANCZOS)
        cx, cy = (n % 4) * CELL + CELL // 2, (n // 4) * CELL + CELL // 2
        sheet.paste(g, (cx - g.width // 2, cy - g.height // 2), g)
        n += 1
    sheet.save(out + '/icons_in.png')
    jobs = [dict(image=out + '/plate_in.png', out='%s/plate_%d.png' % (out, i), prompt=PLATE, seed=4242 + i, strength=0, exact=True) for i in range(2)]
    jobs += [dict(image=out + '/icons_in.png', out='%s/icons_%d.png' % (out, i), prompt=ICONS, seed=4242 + i, strength=0, exact=True) for i in range(3)]
    json.dump(jobs, open(out + '/jobs.json', 'w'), indent=1)


def icons(path):
    """The painted icons cut off their green, each trimmed."""
    a = np.asarray(Image.open(path).convert('RGB').resize((4 * CELL, 2 * CELL), Image.LANCZOS)).astype(np.float32)
    off = np.abs(a - np.median(a[:16].reshape(-1, 3), axis=0)).max(-1)
    outside = ndimage.binary_propagation(np.pad(np.zeros((2 * CELL - 2, 4 * CELL - 2), bool), 1, constant_values=True), mask=off <= 34)
    lab, n = ndimage.label(ndimage.binary_opening(off < 22, iterations=2) & ~outside)      # the gear's hole
    for k in range(1, n + 1):
        if (lab == k).sum() > 150:
            outside |= ndimage.binary_dilation(lab == k, iterations=3) & (off < 60)
    lab, n = ndimage.label(ndimage.binary_opening(~outside, iterations=2))
    size = ndimage.sum(np.ones(lab.shape), lab, range(1, n + 1))
    best = [k + 1 for k in np.argsort(size)[::-1][:7]]
    mid = {k: ndimage.center_of_mass(lab == k) for k in best}
    best.sort(key=lambda k: (mid[k][0] > CELL, mid[k][1]))
    found = []
    for k in best:
        al = ndimage.gaussian_filter(ndimage.binary_erosion(lab == k, iterations=3).astype(np.float32), 1.2)
        spill = np.clip((a[..., 1] - np.maximum(a[..., 0], a[..., 2] + 12) - 22) / 20, 0, 1)      # the backdrop's green on an edge
        rgb = a.copy()
        rgb[..., 1] = a[..., 1] * (1 - spill) + np.maximum(a[..., 0], a[..., 2]) * spill
        im = Image.fromarray(np.dstack([rgb, al * 255]).clip(0, 255).astype(np.uint8))
        found.append(im.crop(im.getchannel('A').point(lambda v: 255 * (v > 90)).getbbox()))
    return found[:5] + [None] + found[5:]


def shape(box, rad, soft=0):
    m = Image.new('L', (W * 2, H * 2), 0)
    d = ImageDraw.Draw(m)
    for i in range(8):
        d.rounded_rectangle([(v + (i * SLOT if j % 2 == 0 else 0)) * 2 for j, v in enumerate(box)], rad * 2, fill=255)
    m = m.resize((W, H), Image.LANCZOS)
    return m.filter(ImageFilter.GaussianBlur(soft)) if soft else m


def install(out, sp, si, dst):
    os.makedirs(dst, exist_ok=True)
    plate = Image.open('%s/plate_%s.png' % (out, sp)).convert('RGB').crop((5, 32, W, 32 + H)).resize((W, H), Image.LANCZOS)
    plate = ImageEnhance.Brightness(ImageEnhance.Color(plate).enhance(0.85)).enhance(0.92)
    pics = icons('%s/icons_%s.png' % (out, si))
    font = ImageFont.truetype('D:/development/sq3/hires-photo-sharp/ui/text.ttf', 23)
    well, tag, btn = shape(WELL, 10), shape(TAG, 5), shape(BTN, 16)
    glow = ImageChops.multiply(shape((52, 44, 268, 116), 40, 18), well)
    for name in ('bar', 'bar_down', 'bar_over'):
        down, over = name == 'bar_down', name == 'bar_over'
        im = plate.copy()
        # clean dark glass in the windows and name plates
        glass = Image.new('RGB', im.size, (13, 17, 24))
        im.paste(glass, (0, 0), ImageChops.multiply(well, Image.new('L', im.size, 225)))
        im.paste(glass, (0, 0), ImageChops.multiply(tag, Image.new('L', im.size, 235)))
        if down or over:
            lit = (222, 146, 44) if down else (70, 150, 160)
            im.paste(lit, (0, 0), ImageChops.multiply(glow, Image.new('L', im.size, 190 if down else 130)))
        if down:      # pressed in: shaded from its upper edge
            sh = ImageChops.subtract(btn, shape((30, 26, 306, 182), 16, 5))
            im.paste((4, 6, 10), (0, 0), ImageChops.multiply(sh, Image.new('L', im.size, 200)))
        elif over:
            im = Image.composite(ImageEnhance.Brightness(im).enhance(1.16), im, btn)
        im = im.convert('RGBA')
        for i, (t, p) in enumerate(zip(NAMES, pics)):
            cx = i * SLOT + SLOT // 2
            off = 2 if down else 0
            if p is not None:
                f = min(92 / p.height, 190 / p.width)
                g = p.resize((int(p.width * f), int(p.height * f)), Image.LANCZOS)
                if not (down or over):
                    g = Image.merge('RGBA', ImageEnhance.Brightness(ImageEnhance.Color(g.convert('RGB')).enhance(0.8)).enhance(0.84).split() + (g.getchannel('A'),))
                sh = Image.new('RGBA', im.size)
                sh.paste((0, 0, 0, 200), (cx - g.width // 2 + 4, 74 - g.height // 2 + 5 + off), g.getchannel('A'))
                im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(3)))
                im.alpha_composite(g, (cx - g.width // 2, 74 - g.height // 2 + off))
            d = ImageDraw.Draw(im)
            fill = (255, 196, 92) if down else (240, 240, 228) if over else (196, 194, 182)
            d.text((cx, 146), t, font=font, fill=fill, anchor='mm')
        # its lower edge and a soft shadow on the room
        al = Image.new('L', im.size, 255)
        ImageDraw.Draw(al).rectangle((0, H - 8, W, H), fill=0)
        im.putalpha(al)
        shade = np.zeros((H, W, 4), np.uint8)
        for y in range(H - 8, H):
            shade[y, :, 3] = int(150 * (H - y) / 9)
        base = Image.fromarray(shade)
        base.alpha_composite(im)
        base.save('%s/%s.png' % (dst, name))


if __name__ == '__main__':
    if sys.argv[1] == 'prep':
        os.makedirs(sys.argv[2], exist_ok=True)
        prep(sys.argv[2])
    else:
        install(*sys.argv[2:6])
