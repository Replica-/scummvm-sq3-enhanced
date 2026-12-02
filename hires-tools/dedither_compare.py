"""Photo model (realesrgan-x4plus, as option 07) on de-dithered pictures, compared with 07.
usage: dedither_compare.py DEDITHERED_DIR WORK_DIR OUT.png PIC [PIC ...]"""
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw

DD, W, OUT = sys.argv[1:4]
PICS = sys.argv[4:]
os.makedirs(W, exist_ok=True)
EXE = 'C:/development/realesrgan/realesrgan-ncnn-vulkan.exe'
SQ3 = 'D:/development/sq3'
TOP = 10


def photo(img, tag):
    src, dst = os.path.join(W, tag + '_in.png'), os.path.join(W, tag + '.png')
    img.save(src)
    for t in (512, 256, 128):
        subprocess.check_call([EXE, '-i', src, '-o', dst, '-n', 'realesrgan-x4plus', '-s', '4', '-t', str(t)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        out = Image.open(dst).convert('RGB')
        q = (img.width // 4, img.height // 4)
        if np.abs(np.asarray(out.resize(q, Image.BOX)).astype(float) - np.asarray(img.resize(q, Image.BOX)).astype(float)).mean() < 30:
            return out
    raise RuntimeError('bad upscale ' + tag)


rows = []
for pic in PICS:
    name = 'pic_%s.png' % pic
    orig = Image.open(os.path.join(SQ3, 'pics-all', name)).convert('RGB')
    dd = Image.open(os.path.join(DD, name)).convert('RGB')
    up = photo(dd.crop((0, TOP, 320, 200)), 'ddp_' + pic)
    full = Image.new('RGB', (1280, 800))
    full.paste(up, (0, TOP * 4))
    full.save(os.path.join(W, 'dd_photo_' + name))
    rows.append((pic, [('original', orig.resize((1280, 800), Image.NEAREST)),
                       ('07 photo (now)', Image.open(os.path.join(SQ3, 'hires-photo-all-t', name)).convert('RGB')),
                       ('de-dithered (no upscale)', dd.resize((1280, 800), Image.NEAREST)),
                       ('de-dithered + photo model', full)]))

boxes = {'004': (400, 360, 880, 720), '011': (300, 200, 780, 560), '005': (0, 300, 480, 660), '002': (360, 240, 840, 600)}
cw, ch = 480, 360
sheet = Image.new('RGB', (4 * (cw + 6), len(rows) * (ch + 22)), (20, 20, 20))
d = ImageDraw.Draw(sheet)
for r, (pic, imgs) in enumerate(rows):
    for c, (lab, img) in enumerate(imgs):
        sheet.paste(img.crop(boxes[pic]), (c * (cw + 6), r * (ch + 22) + 22))
        d.text((c * (cw + 6) + 4, r * (ch + 22) + 5), 'pic %s  %s' % (pic, lab), fill=(255, 255, 0))
sheet.save(OUT)
print('wrote', OUT)
