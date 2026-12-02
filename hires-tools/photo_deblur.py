"""Photo-model backgrounds without the blur on dithered areas: several approaches, all keeping the photo
model's look (option 07), shown side by side.
  1 sharpen     07, unsharp-masked where the original is dithered
  2 edges       07 + the fine edge detail (high-pass) of the undithered render, where dithered
  3 soft dither photo model on the original with only the checkerboard pixels softened a little
  4 smooth 2x   photo model on the original enlarged 2x smoothly, shrunk back to 4x
  5 twice       photo model on its own 4x result, shrunk back to 4x
  6 soft+edges  3, plus the edge detail of 2
usage: photo_deblur.py WORK_DIR OUT.png PIC [PIC ...]"""
import os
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
    for t in (tile, 256, 128):
        subprocess.check_call([EXE, '-i', src, '-o', dst, '-n', 'realesrgan-x4plus', '-s', '4', '-t', str(t)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        out = Image.open(dst).convert('RGB')
        half = (img.width // 2, img.height // 2)
        if np.abs(np.asarray(out.resize(half, Image.BOX)).astype(float) - np.asarray(img.convert('RGB').resize(half, Image.BOX)).astype(float)).mean() < 30:
            return out
    raise RuntimeError('bad upscale ' + tag)


def checker(rgb):
    a = rgb.astype(np.int32)
    key = (a[..., 0] << 16) | (a[..., 1] << 8) | a[..., 2]
    m = np.zeros(key.shape, bool)
    p, q, r, s = key[:-1, :-1], key[:-1, 1:], key[1:, :-1], key[1:, 1:]
    c = (p == s) & (q == r) & (p != q)
    m[:-1, :-1] |= c; m[:-1, 1:] |= c; m[1:, :-1] |= c; m[1:, 1:] |= c
    return m


def blend(base, other, a):
    return base * (1 - a) + other * a


def as_full(area_img):
    full = np.zeros((800, 1280, 3), np.float32)
    full[TOP * 4:] = np.asarray(area_img.convert('RGB')).astype(np.float32)
    return full


rows = []
for pic in PICS:
    name = 'pic_%s.png' % pic
    orig = Image.open(os.path.join(SQ3, 'pics-all', name)).convert('RGB')
    o = np.asarray(orig)
    area = orig.crop((0, TOP, 320, 200))
    p07 = np.asarray(Image.open(os.path.join(SQ3, 'hires-photo-all-t', name)).convert('RGB')).astype(np.float32)
    und = np.asarray(Image.open(os.path.join(SQ3, 'hires-photo-und-t', name)).convert('RGB')).astype(np.float32)

    m = checker(o)
    m[:TOP] = False
    mask = Image.fromarray(m.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(3))
    a = np.asarray(mask.resize((1280, 800), Image.BILINEAR).filter(ImageFilter.GaussianBlur(3))).astype(np.float32)[..., None] / 255

    # 1 sharpen the photo result where dithered
    sharp = np.asarray(Image.fromarray(p07.astype(np.uint8)).filter(ImageFilter.UnsharpMask(4, 160, 2))).astype(np.float32)
    o1 = blend(p07, sharp, a)

    # 2 edge detail of the undithered render added to the photo result
    hp = und - np.asarray(Image.fromarray(und.astype(np.uint8)).filter(ImageFilter.GaussianBlur(3))).astype(np.float32)
    o2 = p07 + hp * a

    # 3 only the checkerboard pixels softened (a 3x3 mean, half strength) before the photo model
    soft = np.asarray(orig.filter(ImageFilter.BoxBlur(1))).astype(np.float32)
    s3 = o.astype(np.float32)
    s3[m] = s3[m] * 0.5 + soft[m] * 0.5
    o3 = as_full(esr(Image.fromarray(s3.round().astype(np.uint8)).crop((0, TOP, 320, 200)), 'p3_' + pic, 512))

    # 4 smooth 2x first
    o4 = as_full(esr(area.resize((640, 380), Image.BICUBIC), 'p4_' + pic, 1024).resize((1280, 760), Image.LANCZOS))

    # 5 photo model on its own result, shrunk back
    o5 = as_full(esr(Image.fromarray(p07[TOP * 4:].astype(np.uint8)), 'p5_' + pic, 512).resize((1280, 760), Image.LANCZOS))

    # 6 soft dither + edge detail
    o6 = o3 + hp * a

    imgs = [('original', np.asarray(orig.resize((1280, 800), Image.NEAREST)).astype(np.float32)), ('07 photo', p07),
            ('1 sharpen', o1), ('2 edges', o2), ('3 soft dither', o3), ('4 smooth 2x', o4), ('5 twice', o5),
            ('6 soft+edges', o6)]
    for lab, img in imgs[2:]:
        Image.fromarray(img.round().clip(0, 255).astype(np.uint8)).save(os.path.join(W, 'deblur_%s_%s.png' % (lab[0], pic)))
    rows.append((pic, imgs))

boxes = {'004': (400, 360, 880, 720), '011': (300, 200, 780, 560), '005': (0, 300, 480, 660), '002': (360, 240, 840, 600)}
cw, ch, cols = 480, 360, 4
per = len(rows[0][1])
lines = (per + cols - 1) // cols
sheet = Image.new('RGB', (cols * (cw + 6), len(rows) * lines * (ch + 22)), (20, 20, 20))
dr = ImageDraw.Draw(sheet)
for r, (pic, imgs) in enumerate(rows):
    b = boxes.get(pic, (400, 300, 880, 660))
    for i, (lab, img) in enumerate(imgs):
        x = (i % cols) * (cw + 6)
        y = (r * lines + i // cols) * (ch + 22)
        sheet.paste(Image.fromarray(img.round().clip(0, 255).astype(np.uint8)).crop(b), (x, y + 22))
        dr.text((x + 4, y + 5), 'pic %s  %s' % (pic, lab), fill=(255, 255, 0))
sheet.save(OUT)
print('wrote', OUT)
