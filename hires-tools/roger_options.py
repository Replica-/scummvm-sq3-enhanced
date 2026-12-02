"""Side-by-side sheet of every Roger (view 0, the walk) made so far, on the room 1 floor.
usage: roger_options.py OUT.png"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

SQ3 = 'D:/development/sq3'
SETS = [
    ('A  Original EGA, enlarged', None),
    ('B  SDXL 0.5 redraw (the first in-game Roger)', SQ3 + '/hires/view_000'),
    ('C  Style 13: pixel-art-xl, 2x grid', SQ3 + '/hires-13/view_000'),
    ('D  Real-ESRGAN anime, 2x grid (option 74)', SQ3 + '/hires-esrgan/view_000'),
    ('E  Real-ESRGAN photo, full 4x (option 85)', SQ3 + '/hires-esrgan-photo/view_000'),
    ('F  Real-ESRGAN photo, dithered (whole game, blurry)', SQ3 + '/hires-photo-all/view_000'),
    ('G  Real-ESRGAN photo, undithered (whole game, sharp)', SQ3 + '/hires-photo-sharp/view_000'),
    ('H  Scale4x (option 55)', SQ3 + '/hires-55/view_000'),
]
FRAMES = ['loop_00_cel_00', 'loop_00_cel_02', 'loop_00_cel_04', 'loop_01_cel_01', 'loop_02_cel_00', 'loop_03_cel_00']
CW, CH, LH = 190, 210, 30
floor = Image.open(SQ3 + '/hires-photo-sharp/pic_002.png').convert('RGB').crop((560, 520, 560 + CW, 520 + CH))
font = ImageFont.truetype('arial.ttf', 20)
sheet = Image.new('RGB', (len(FRAMES) * CW, len(SETS) * (CH + LH)), (24, 24, 32))
d = ImageDraw.Draw(sheet)
for r, (label, folder) in enumerate(SETS):
    y = r * (CH + LH)
    d.text((8, y + 5), label, fill=(255, 225, 90), font=font)
    for c, fr in enumerate(FRAMES):
        tile = floor.copy()
        if folder is None:
            cel = Image.open(SQ3 + '/dump/view_000/%s.png' % fr).convert('RGBA')
            cel = cel.resize((cel.width * 4, cel.height * 4), Image.NEAREST)
        else:
            p = os.path.join(folder, fr + '.png')
            cel = Image.open(p).convert('RGBA') if os.path.exists(p) else None
        if cel is not None:
            tile.paste(cel, ((CW - cel.width) // 2, CH - cel.height - 8), cel)
        sheet.paste(tile, (c * CW, y + LH))
sheet.save(sys.argv[1])
