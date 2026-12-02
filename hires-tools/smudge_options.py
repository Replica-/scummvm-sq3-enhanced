"""Ways to stop the photo model smearing dithered areas while keeping the photo look, side by side.
  A  edges only: the undithered render only in a narrow band along dither-patch edges (07 inside)
  B  grain: checkerboards replaced by random grain of the same two colours, then the photo model
  C  2x first: the original enlarged 2x (hard pixels), the photo model, shrunk back to 4x
usage: smudge_options.py WORK_DIR OUT.png PIC [PIC ...]"""
import os
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, OUT = sys.argv[1], sys.argv[2]
PICS = sys.argv[3:]
os.makedirs(W, exist_ok=True)
EXE = 'C:/development/realesrgan/realesrgan-ncnn-vulkan.exe'
SQ3 = 'D:/development/sq3'
TOP = 10


def esr(img, tag, tile):
    src, dst = os.path.join(W, tag + '_in.png'), os.path.join(W, tag + '.png')
    img.save(src)
    subprocess.check_call([EXE, '-i', src, '-o', dst, '-n', 'realesrgan-x4plus', '-s', '4', '-t', str(tile)],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    out = Image.open(dst).convert('RGB')
    small = np.asarray(out.resize(img.size, Image.BOX)).astype(float)
    assert np.abs(small - np.asarray(img).astype(float)).mean() < 40, 'bad upscale ' + tag
    return out


def checker(rgb):
    a = rgb.astype(np.int32)
    key = (a[..., 0] << 16) | (a[..., 1] << 8) | a[..., 2]
    m = np.zeros(key.shape, bool)
    p, q, r, s = key[:-1, :-1], key[:-1, 1:], key[1:, :-1], key[1:, 1:]
    c = (p == s) & (q == r) & (p != q)
    m[:-1, :-1] |= c; m[:-1, 1:] |= c; m[1:, :-1] |= c; m[1:, 1:] |= c
    return m


rows = []
for pic in PICS:
    name = 'pic_%s.png' % pic
    orig = Image.open(os.path.join(SQ3, 'pics-all', name)).convert('RGB')
    area = orig.crop((0, TOP, 320, 200))
    o = np.asarray(orig)
    d07 = np.asarray(Image.open(os.path.join(SQ3, 'hires-photo-all-t', name)).convert('RGB')).astype(np.float32)
    und = np.asarray(Image.open(os.path.join(SQ3, 'hires-photo-und-t', name)).convert('RGB')).astype(np.float32)

    # A: edges of the dither patches only
    m = checker(o)
    m[:TOP] = False
    mi = Image.fromarray(m.astype(np.uint8) * 255)
    edge = np.asarray(mi.filter(ImageFilter.MaxFilter(5))).astype(int) - np.asarray(mi.filter(ImageFilter.MinFilter(5))).astype(int)
    band = Image.fromarray((edge > 0).astype(np.uint8) * 255).resize((1280, 800), Image.BILINEAR).filter(ImageFilter.GaussianBlur(3))
    a = np.asarray(band).astype(np.float32)[..., None] / 255
    A = d07 * (1 - a) + und * a

    # B: checkerboards turned into random grain of the same two colours
    rng = np.random.default_rng(1)
    g = o.copy()
    ys, xs = np.nonzero(m)
    for y, x in zip(ys, xs):
        # swap with a random neighbour's colour half the time: same two colours, no regular pattern
        if rng.random() < 0.5:
            nx = x + 1 if x + 1 < 320 else x - 1
            g[y, x] = o[y, nx]
    B = np.zeros_like(d07)
    B[TOP * 4:] = np.asarray(esr(Image.fromarray(g).crop((0, TOP, 320, 200)), 'B_' + pic, 512)).astype(np.float32)

    # C: 2x hard pixels first, photo model, shrunk back
    big = area.resize((640, 380), Image.NEAREST)
    up = esr(big, 'C_' + pic, 1024).resize((1280, 760), Image.LANCZOS)
    C = np.zeros_like(d07)
    C[TOP * 4:] = np.asarray(up).astype(np.float32)

    for tag, img in (('A', A), ('B', B), ('C', C)):
        Image.fromarray(img.round().clip(0, 255).astype(np.uint8)).save(os.path.join(W, '%s_pic_%s_full.png' % (tag, pic)))
    rows.append((pic, [('original', np.asarray(orig.resize((1280, 800), Image.NEAREST)).astype(np.float32)),
                       ('07 photo (now)', d07), ('A edges only', A), ('B grain', B), ('C 2x first', C)]))

boxes = {'004': (400, 360, 880, 720), '011': (300, 200, 780, 560), '005': (0, 300, 480, 660), '002': (360, 240, 840, 600)}
cw, ch = 480, 360
sheet = Image.new('RGB', (5 * (cw + 6), len(rows) * (ch + 22)), (20, 20, 20))
dr = ImageDraw.Draw(sheet)
for r, (pic, imgs) in enumerate(rows):
    b = boxes.get(pic, (400, 300, 880, 660))
    for c, (lab, img) in enumerate(imgs):
        tile = Image.fromarray(img.round().clip(0, 255).astype(np.uint8)).crop(b)
        sheet.paste(tile, (c * (cw + 6), r * (ch + 22) + 22))
        dr.text((c * (cw + 6) + 4, r * (ch + 22) + 5), 'pic %s  %s' % (pic, lab), fill=(255, 255, 0))
sheet.save(OUT)
print('wrote', OUT)
