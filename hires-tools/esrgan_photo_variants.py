"""Room 1 background variations on Real-ESRGAN's photo model (realesrgan-x4plus), all at full 4x.
usage: esrgan_photo_variants.py WORK_DIR OUT_DIR   (writes room1_photo_NN.png at 1280x800 and labels.json)"""
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pixtools  # noqa: E402
import room_hd  # noqa: E402

W, OUT = sys.argv[1], sys.argv[2]
os.makedirs(W, exist_ok=True)
os.makedirs(OUT, exist_ok=True)
EXE = 'C:/development/realesrgan/realesrgan-ncnn-vulkan.exe'
PLUS, ANIME = 'realesrgan-x4plus', 'realesrgan-x4plus-anime'
SIZE = (1280, 760)

pic = Image.open('D:/development/sq3/pics/pic_002.png').convert('RGB')
dith = pic.crop((0, room_hd.TOP, 320, 200))
und = Image.fromarray(room_hd.undither(np.asarray(pic))[room_hd.TOP:200])
_cache = {}


def esr(img, model, tag):
    """One image per call (the ncnn build garbles folders of differently sized images), cached by tag."""
    if tag not in _cache:
        src, dst = os.path.join(W, tag + '_in.png'), os.path.join(W, tag + '.png')
        if not os.path.exists(dst):
            img.save(src)
            subprocess.check_call([EXE, '-i', src, '-o', dst, '-n', model, '-s', '4'],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        _cache[tag] = Image.open(dst).convert('RGB')
    return _cache[tag]


fit = lambda im: im.resize(SIZE, Image.LANCZOS) if im.size != SIZE else im
photo = lambda: esr(und, PLUS, 'plus_und')


def box(a, r):
    p = np.pad(a, ((r + 1, r), (r + 1, r), (0, 0)), mode='edge')
    c = p.cumsum(0).cumsum(1)
    k = 2 * r + 1
    return (c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]) / (k * k)


def guided(img, r, eps):
    """Self-guided edge-preserving filter: smooths gradients, keeps outlines."""
    I = np.asarray(img).astype(np.float32) / 255.0
    m = box(I, r)
    v = box(I * I, r) - m * m
    a = v / (v + eps)
    b = m - a * m
    return Image.fromarray(((box(a, r) * I + box(b, r)).clip(0, 1) * 255).astype(np.uint8))


def punchy():
    im = ImageEnhance.Color(photo()).enhance(1.15)
    return ImageEnhance.Contrast(im).enhance(1.08).filter(ImageFilter.UnsharpMask(6, 40, 1))


def vga():
    return photo().quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).convert('RGB')


recipes = [
    ('01', 'Photo model, full 4x (option 85, in the game now)', photo),
    ('02', 'Photo model on the dithered original', lambda: esr(dith, PLUS, 'plus_dith')),
    ('03', 'Photo model, sharpened', lambda: photo().filter(ImageFilter.UnsharpMask(3, 120, 2))),
    ('04', 'Photo model, gradients smoothed', lambda: guided(photo(), 6, 0.004)),
    ('05', 'Photo model, smoothed more', lambda: guided(guided(photo(), 10, 0.012), 4, 0.004)),
    ('06', 'Photo model, richer colour and contrast', punchy),
    ('07', 'Photo model, VGA 256 colours', vga),
    ('08', 'Photo model twice (16x), shrunk to 4x', lambda: fit(esr(photo(), PLUS, 'plus16_und'))),
    ('09', 'Scale2x first, then photo model, shrunk to 4x', lambda: fit(esr(pixtools.scale2x(und), PLUS, 'plus_s2x'))),
    ('10', 'Doubled pixels first, then photo model, shrunk to 4x',
     lambda: fit(esr(und.resize((640, 380), Image.NEAREST), PLUS, 'plus_nn2'))),
    ('11', 'Photo model mixed 50/50 with the anime model', lambda: Image.blend(photo(), esr(und, ANIME, 'anime_und'), 0.5)),
    ('12', 'Photo model mixed 50/50 with Scale4x', lambda: Image.blend(photo(), pixtools.scale4x(und), 0.5)),
]

labels = {}
for key, label, make in recipes:
    img = make().convert('RGB')
    assert img.size == SIZE, (key, img.size)
    full = Image.new('RGB', (1280, 800))
    full.paste(img, (0, 40))
    full.save(os.path.join(OUT, 'room1_photo_%s.png' % key))
    labels[key] = label
    print(key, label)
with open(os.path.join(OUT, 'labels.json'), 'w', encoding='utf-8') as f:
    json.dump(labels, f, indent=1)
