"""Art for the SQ4-style verb bar, at the 4x screen size (1280 wide).
usage: make_verb_ui.py HIRES_DIR   (writes HIRES_DIR/ui/...)

  bar.png / bar_down.png   1280x96: eight raised buttons, and the same buttons pressed in
  cursor_<verb>.png        RGBA cursors (the icon in white with a black outline), hotspot in cursors.txt
  inv.png                  the inventory window: 800x464, item area, Look and OK buttons (inv.txt: rects)"""
import os
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

UI = os.path.join(sys.argv[1], 'ui')
os.makedirs(UI, exist_ok=True)
SYM = 'C:/Windows/Fonts/seguisym.ttf'
BAR_W, BAR_H, SLOT = 1280, 96, 160
VERBS = ['walk', 'look', 'take', 'talk', 'smell', 'item', 'inventory', 'options']
GLYPH = {'walk': '\U0001F6B6', 'look': '\U0001F441', 'take': '\u270B', 'talk': '\U0001F5E3',
         'smell': '\U0001F443', 'inventory': '\U0001F45C'}
# SQ4's bar: warm light grey, raised bevelled buttons, black pictograms
FACE, LIGHT, SHADOW, DARK = (176, 172, 164), (232, 228, 220), (112, 108, 100), (40, 38, 36)


def glyph(name, size, fill, stroke=0, stroke_fill=None):
    """One pictogram as an RGBA image size x size (drawn at 4x and shrunk, for clean edges)."""
    big = size * 4
    im = Image.new('RGBA', (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if name == 'options':  # three sliders, as on SQ4's control panel icon
        w = big // 10
        for i, knob in enumerate((0.62, 0.30, 0.50)):
            x = int(big * (0.25 + 0.25 * i))
            d.rounded_rectangle((x - w // 3, big * 0.08, x + w // 3, big * 0.92), w // 3, fill=fill,
                                outline=stroke_fill, width=stroke * 4 if stroke else 0)
            y = int(big * knob)
            d.rounded_rectangle((x - w, y - w * 0.8, x + w, y + w * 0.8), w // 3, fill=fill,
                                outline=stroke_fill, width=stroke * 4 if stroke else 0)
    else:
        f = ImageFont.truetype(SYM, int(big * 0.8))
        bold = 6 if name == 'smell' else 0  # the nose glyph is a thin outline; thicken it
        x0, y0, x1, y1 = d.textbbox((0, 0), GLYPH[name], font=f, stroke_width=bold + stroke * 4)
        d.text(((big - (x1 - x0)) // 2 - x0, (big - (y1 - y0)) // 2 - y0), GLYPH[name], font=f, fill=fill,
               stroke_width=bold + stroke * 4, stroke_fill=stroke_fill if stroke else fill)
        if stroke:  # redraw the fill over the outline
            d.text(((big - (x1 - x0)) // 2 - x0, (big - (y1 - y0)) // 2 - y0), GLYPH[name], font=f, fill=fill,
                   stroke_width=bold, stroke_fill=fill)
    # fit the drawn shape to the box (glyphs differ a lot in how much of the em they use)
    box = im.getbbox()
    if box:
        im = im.crop(box)
        k = big * 0.94 / max(im.width, im.height)
        im = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.LANCZOS)
        sq = Image.new('RGBA', (big, big), (0, 0, 0, 0))
        sq.alpha_composite(im, ((big - im.width) // 2, (big - im.height) // 2))
        im = sq
    return im.resize((size, size), Image.LANCZOS)


def bevel(d, box, raised):
    x0, y0, x1, y1 = box
    tl, br = (LIGHT, SHADOW) if raised else (SHADOW, LIGHT)
    d.rectangle(box, fill=FACE if raised else (160, 156, 148))
    for i in range(4):
        d.line((x0 + i, y0 + i, x1 - i, y0 + i), fill=tl)
        d.line((x0 + i, y0 + i, x0 + i, y1 - i), fill=tl)
        d.line((x0 + i, y1 - i, x1 - i, y1 - i), fill=br)
        d.line((x1 - i, y0 + i, x1 - i, y1 - i), fill=br)
    d.rectangle(box, outline=DARK)


def bar(pressed):
    im = Image.new('RGBA', (BAR_W, BAR_H), FACE + (255,))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, BAR_W - 1, BAR_H - 1), outline=DARK)
    d.line((0, BAR_H - 2, BAR_W, BAR_H - 2), fill=SHADOW)
    for i, v in enumerate(VERBS):
        box = (i * SLOT + 5, 6, (i + 1) * SLOT - 6, BAR_H - 9)
        bevel(d, box, not pressed)
        if v == 'item':  # the current item sits in a black well
            d.rectangle((box[0] + 14, box[1] + 10, box[2] - 14, box[3] - 10), fill=(0, 0, 0), outline=SHADOW)
            continue
        g = glyph(v, 60, (20, 20, 20, 255))
        off = 2 if pressed else 0
        im.alpha_composite(g, ((box[0] + box[2]) // 2 - 30 + off, (box[1] + box[3]) // 2 - 30 + off))
    return im


bar(False).save(os.path.join(UI, 'bar.png'))
bar(True).save(os.path.join(UI, 'bar_down.png'))

# cursors: white icon, black outline, soft shadow; hotspot in the middle
lines = []
for v in VERBS:
    if v in ('item', 'inventory', 'options'):
        continue
    size = 72
    g = glyph(v, size - 8, (250, 250, 250, 255), stroke=2, stroke_fill=(0, 0, 0, 255))
    cur = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    cur.alpha_composite(g, (4, 4))
    cur.save(os.path.join(UI, 'cursor_%s.png' % v))
    lines.append('%s %d %d' % (v, size // 2, size // 2))
with open(os.path.join(UI, 'cursors.txt'), 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines) + '\n')

# inventory window
IW, IH = 800, 464
inv = Image.new('RGBA', (IW, IH), FACE + (255,))
d = ImageDraw.Draw(inv)
bevel(d, (0, 0, IW - 1, IH - 1), True)
area = (24, 24, IW - 25, IH - 105)
d.rectangle(area, fill=(0, 0, 0), outline=SHADOW)
look_btn = (IW - 300, IH - 88, IW - 172, IH - 20)
ok_btn = (IW - 156, IH - 88, IW - 28, IH - 20)
for b in (look_btn, ok_btn):
    bevel(d, b, True)
g = glyph('look', 52, (20, 20, 20, 255))
inv.alpha_composite(g, ((look_btn[0] + look_btn[2]) // 2 - 26, (look_btn[1] + look_btn[3]) // 2 - 26))
font = ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf', 34)
x0, y0, x1, y1 = d.textbbox((0, 0), 'OK', font=font)
d.text(((ok_btn[0] + ok_btn[2]) // 2 - (x1 - x0) // 2 - x0, (ok_btn[1] + ok_btn[3]) // 2 - (y1 - y0) // 2 - y0), 'OK',
       font=font, fill=(20, 20, 20))
d.text((28, IH - 74), 'Pick an item, then click with it.', font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf', 22),
       fill=(30, 30, 30))
inv.save(os.path.join(UI, 'inv.png'))
with open(os.path.join(UI, 'inv.txt'), 'w', encoding='utf-8') as f:
    f.write('area %d %d %d %d\nlook %d %d %d %d\nok %d %d %d %d\n' % (area + look_btn + ok_btn))
print('verb bar art in', UI)
