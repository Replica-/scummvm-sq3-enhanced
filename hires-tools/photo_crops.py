"""Option 07 (the photo model on the original, dithered art) with its smudged areas redone from crops,
still the photo model on the original pixels: the dithered patches are found, each is cut out of the
original in a few different ways, run through the photo model, and pasted back over 07 with soft edges.
  tight    the patch plus a small margin
  wide     the patch with a lot of surrounding picture
  2x       the crop enlarged 2x (hard pixels) first, the result shrunk back
  3x       the crop enlarged 3x (hard pixels) first, the result shrunk back
  offset   the crop shifted by one pixel
usage: photo_crops.py WORK_DIR OUT.png PIC [PIC ...]"""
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


def esr(img, tag):
    src, dst = os.path.join(W, tag + '_in.png'), os.path.join(W, tag + '.png')
    img.save(src)
    tile = 512 if max(img.size) <= 512 else 1024
    for t in (tile, 256, 128):
        subprocess.check_call([EXE, '-i', src, '-o', dst, '-n', 'realesrgan-x4plus', '-s', '4', '-t', str(t)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        out = Image.open(dst).convert('RGB')
        q = (max(1, img.width // 4), max(1, img.height // 4))
        if np.abs(np.asarray(out.resize(q, Image.BOX)).astype(float) - np.asarray(img.convert('RGB').resize(q, Image.BOX)).astype(float)).mean() < 40:
            return out
    print('  no good upscale for', tag, '- keeping 07 there')
    return None


def checker(rgb):
    a = rgb.astype(np.int32)
    key = (a[..., 0] << 16) | (a[..., 1] << 8) | a[..., 2]
    m = np.zeros(key.shape, bool)
    p, q, r, s = key[:-1, :-1], key[:-1, 1:], key[1:, :-1], key[1:, 1:]
    c = (p == s) & (q == r) & (p != q)
    m[:-1, :-1] |= c; m[:-1, 1:] |= c; m[1:, :-1] |= c; m[1:, 1:] |= c
    return m


def patches(mask, min_px=40):
    """Bounding boxes of the dithered areas (8x8 blocks with dithering, joined when touching)."""
    B = 8
    h, w = mask.shape
    blocks = mask[:h // B * B, :w // B * B].reshape(h // B, B, w // B, B).any(axis=(1, 3))
    seen = np.zeros_like(blocks)
    boxes = []
    for by in range(blocks.shape[0]):
        for bx in range(blocks.shape[1]):
            if not blocks[by, bx] or seen[by, bx]:
                continue
            stack, cells = [(by, bx)], []
            seen[by, bx] = True
            while stack:
                y, x = stack.pop()
                cells.append((y, x))
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        ny, nx = y + dy, x + dx
                        if 0 <= ny < blocks.shape[0] and 0 <= nx < blocks.shape[1] and blocks[ny, nx] and not seen[ny, nx]:
                            seen[ny, nx] = True
                            stack.append((ny, nx))
            ys = [c[0] for c in cells]
            xs = [c[1] for c in cells]
            x0, y0, x1, y1 = min(xs) * B, min(ys) * B, (max(xs) + 1) * B, (max(ys) + 1) * B
            # big areas are redone in pieces, so each crop really is a small part of the picture
            S = 48
            for ty in range(y0, y1, S):
                for tx in range(x0, x1, S):
                    b = (tx, ty, min(tx + S, x1), min(ty + S, y1))
                    if mask[b[1]:b[3], b[0]:b[2]].sum() >= min_px:
                        boxes.append(b)
    return boxes


def redo(orig, box, how, tag):
    """Run one crop of the original through the photo model; returns (4x result for box, mask weight)."""
    x0, y0, x1, y1 = box
    margin = {'tight': 4, 'wide': 40, '2x': 8, '3x': 8, 'offset': 8}[how]
    shift = 1 if how == 'offset' else 0
    cx0, cy0 = max(0, x0 - margin - shift), max(TOP, y0 - margin - shift)
    cx1, cy1 = min(320, x1 + margin - shift), min(200, y1 + margin - shift)
    crop = orig.crop((cx0, cy0, cx1, cy1))
    k = {'2x': 2, '3x': 3}.get(how, 1)
    if k > 1:
        crop = crop.resize((crop.width * k, crop.height * k), Image.NEAREST)
    up = esr(crop, tag)
    if up is None:
        return None, (cx0, cy0)
    if k > 1:
        up = up.resize(((cx1 - cx0) * 4, (cy1 - cy0) * 4), Image.LANCZOS)
    return up, (cx0, cy0)


rows = []
for pic in PICS:
    name = 'pic_%s.png' % pic
    orig = Image.open(os.path.join(SQ3, 'pics-all', name)).convert('RGB')
    o = np.asarray(orig)
    p07 = np.asarray(Image.open(os.path.join(SQ3, 'hires-photo-all-t', name)).convert('RGB')).astype(np.float32)
    m = checker(o)
    m[:TOP] = False
    soft = Image.fromarray(m.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(5))
    weight = np.asarray(soft.resize((1280, 800), Image.BILINEAR).filter(ImageFilter.GaussianBlur(4))).astype(np.float32)[..., None] / 255
    boxes = patches(m)
    imgs = [('original', np.asarray(orig.resize((1280, 800), Image.NEAREST)).astype(np.float32)), ('07 photo', p07)]
    for how in ('tight', 'wide', '2x', '3x', 'offset'):
        layer = p07.copy()
        for i, box in enumerate(boxes):
            up, (cx0, cy0) = redo(orig, box, how, '%s_%s_%d' % (how, pic, i))
            if up is None:
                continue
            u = np.asarray(up).astype(np.float32)
            X0, Y0 = cx0 * 4, cy0 * 4
            # paste only the patch itself (the crop's margin is context for the model, not output)
            bx0, by0 = max(box[0] * 4, X0), max(box[1] * 4, Y0)
            bx1, by1 = min(box[2] * 4, X0 + u.shape[1]), min(box[3] * 4, Y0 + u.shape[0])
            if bx1 > bx0 and by1 > by0:
                layer[by0:by1, bx0:bx1] = u[by0 - Y0:by1 - Y0, bx0 - X0:bx1 - X0]
        out = p07 * (1 - weight) + layer * weight
        Image.fromarray(out.round().clip(0, 255).astype(np.uint8)).save(os.path.join(W, 'crops_%s_%s.png' % (how, pic)))
        imgs.append((how, out))
    print('pic %s: %d dithered patches' % (pic, len(boxes)))
    rows.append((pic, imgs))

boxes_view = {'004': (400, 360, 880, 720), '011': (300, 200, 780, 560), '005': (0, 300, 480, 660)}
cw, ch, cols = 480, 360, 4
per = len(rows[0][1])
lines = (per + cols - 1) // cols
sheet = Image.new('RGB', (cols * (cw + 6), len(rows) * lines * (ch + 22)), (20, 20, 20))
dr = ImageDraw.Draw(sheet)
for r, (pic, imgs) in enumerate(rows):
    b = boxes_view.get(pic, (400, 300, 880, 660))
    for i, (lab, img) in enumerate(imgs):
        x = (i % cols) * (cw + 6)
        y = (r * lines + i // cols) * (ch + 22)
        sheet.paste(Image.fromarray(img.round().clip(0, 255).astype(np.uint8)).crop(b), (x, y + 22))
        dr.text((x + 4, y + 5), 'pic %s  %s' % (pic, lab), fill=(255, 255, 0))
sheet.save(OUT)
print('wrote', OUT)
