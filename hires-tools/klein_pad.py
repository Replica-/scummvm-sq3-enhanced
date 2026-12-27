"""The grabber's control panel in the klein set's painted manner.

usage: klein_pad.py prep SHOT OUTDIR        SHOT: a 2560x1600 game shot with the panel; makes the canvas and jobs.json
       klein_pad.py install RENDER DST      DST/pad_grabber_control.png and _lit.png (the caps pressed in), 2x the art
The layout is VerbBar::drawPad's (the buttons' click areas stay where it puts them), so PLATE and BUTTONS follow it."""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

SQ3 = 'D:/development/sq3/'
AT = (24, 216)          # the panel's corner on the 2560 screen
PLATE = (872, 368)      # its plate, without the 16 of shadow
BUTTONS = [('LEFT', 127, 198, 60), ('STOP', 302, 198, 60), ('RIGHT', 478, 198, 60), ('GRAB', 723, 198, 84)]
CAPS = [(131, 197, 56), (304, 197, 56), (479, 197, 57), (726, 197, 83)]  # the caps as painted in the chosen render (pad_0)
CANVAS, Z = (1408, 640), 1.5
OFF = ((CANVAS[0] - PLATE[0] * Z) / 2, (CANVAS[1] - PLATE[1] * Z) / 2)
PROMPT = ('Repaint this picture as a sharp, richly detailed hand-painted adventure game prop: the control panel of an old industrial '
          'crane. Keep exactly the same composition: every button, plate and line stays in the same place with the same size and shape. '
          'A thick steel plate painted steel blue, clearly blue, with worn chipped edges, light scratches and a screw in each corner, on a plain black background. '
          'An empty blank dark name plate at the top middle. A sunken dark recess at the left with three round buttons in metal rings: '
          'an ivory button with a dark arrow pointing left, an amber yellow button with a dark square, an ivory button with a dark arrow '
          'pointing right. At the right one big round glossy red push button in a heavy metal ring. Small empty blank dark label plates under the '
          'buttons. Fine metal texture, soft lamp light from the upper left, thin dark outlines. No text, no letters, no numbers')


def prep(shot, out):
    os.makedirs(out, exist_ok=True)
    im = Image.open(shot).convert('RGB').crop((AT[0], AT[1], AT[0] + PLATE[0], AT[1] + PLATE[1]))
    d = ImageDraw.Draw(im)
    d.rectangle((60, 34, 812, 74), fill=(78, 82, 92))
    d.rounded_rectangle((276, 26, 596, 72), 8, fill=(22, 24, 30), outline=(130, 136, 148), width=3)
    for _, x, _, r in BUTTONS:
        d.rectangle((x - 58, 296, x + 58, 330), fill=(32, 33, 38) if r < 80 else (62, 66, 74))
        d.rounded_rectangle((x - 54, 299, x + 54, 329), 6, fill=(14, 15, 19), outline=(110, 116, 128), width=2)
    m = Image.new('L', PLATE, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, PLATE[0] - 1, PLATE[1] - 1), 24, fill=255)
    big = Image.new('RGB', CANVAS)
    size = (int(PLATE[0] * Z), int(PLATE[1] * Z))
    big.paste(im.resize(size, Image.LANCZOS), (int(OFF[0]), int(OFF[1])), m.resize(size, Image.LANCZOS))
    big.save(out + '/pad_in.png')
    json.dump([{'image': out + '/pad_in.png', 'out': '%s/pad_%d.png' % (out, i), 'seed': 4242 + 77 * i, 'prompt': PROMPT,
                'strength': 0.0, 'exact': True} for i in range(4)], open(out + '/jobs.json', 'w'), indent=1)


def label(im, box, text, size, fill):
    font = ImageFont.truetype(SQ3 + 'hires-photo-sharp/ui/text.ttf', size)
    x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    lay = Image.new('RGBA', im.size)
    d = ImageDraw.Draw(lay)
    d.text((x + 1.5, y + 1.5), text, font=font, fill=(0, 0, 0, 220), anchor='mm')
    d.text((x, y), text, font=font, fill=fill + (240,), anchor='mm')
    im.paste(lay, (0, 0), lay)


def install(render, dst):
    os.makedirs(dst, exist_ok=True)
    im = Image.open(render).convert('RGB').resize(CANVAS, Image.LANCZOS)
    im = im.crop((int(OFF[0]), int(OFF[1]), int(OFF[0]) + int(PLATE[0] * Z), int(OFF[1]) + int(PLATE[1] * Z))).resize(PLATE, Image.LANCZOS)
    im = ImageEnhance.Brightness(ImageEnhance.Color(im).enhance(0.72)).enhance(0.92)  # as subdued as the rooms
    lit = im.copy()
    for x, y, r in CAPS:  # pressed: the cap a little smaller and lower in its ring, glowing
        R = r - 1
        cap = im.crop((x - R, y - R, x + R, y + R))
        small = ImageEnhance.Brightness(cap.resize((2 * R - 8, 2 * R - 8), Image.LANCZOS)).enhance(1.25)
        m = Image.new('L', (8 * R, 8 * R), 0)
        ImageDraw.Draw(m).ellipse((0, 0, 8 * R - 1, 8 * R - 1), fill=255)
        lit.paste((12, 12, 15), (x - R, y - R), m.resize(cap.size, Image.LANCZOS))
        lit.paste(small, (x - R + 4, y - R + 6), m.resize(small.size, Image.LANCZOS))
    plate = Image.new('L', (PLATE[0] * 4, PLATE[1] * 4), 0)
    ImageDraw.Draw(plate).rounded_rectangle((16, 9, PLATE[0] * 4 - 9, PLATE[1] * 4 - 18), 84, fill=255)
    plate = plate.resize(PLATE, Image.LANCZOS)
    for name, p in (('', im), ('_lit', lit)):
        label(p, (276, 26, 596, 72), 'GRABBER CONTROL', 27, (240, 190, 88))
        for t, x, _, _ in BUTTONS:
            label(p, (x - 54, 299, x + 54, 329), t, 20, (226, 224, 212))
        full = Image.new('L', (PLATE[0] + 16, PLATE[1] + 16), 0)
        full.paste(150, (8, 8), plate)
        shade = full.filter(ImageFilter.GaussianBlur(5))
        out = Image.merge('RGBA', [Image.new('L', full.size, 0)] * 3 + [shade])
        top = Image.new('RGBA', full.size)
        top.paste(p, (0, 0), plate)
        Image.alpha_composite(out, top).save(dst + '/pad_grabber_control%s.png' % name)


if __name__ == '__main__':
    (prep if sys.argv[1] == 'prep' else install)(*sys.argv[2:4])
