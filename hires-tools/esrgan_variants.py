"""Room 1 background variations built on Real-ESRGAN: different models, inputs, chained passes, grids and palettes.
usage: esrgan_variants.py WORK_DIR OUT_DIR   (writes room1_esr_NN.png at 1280x800 and labels.json)"""
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pixtools  # noqa: E402
import room_hd  # noqa: E402

W, OUT = sys.argv[1], sys.argv[2]
os.makedirs(W, exist_ok=True)
os.makedirs(OUT, exist_ok=True)
EXE = 'C:/development/realesrgan/realesrgan-ncnn-vulkan.exe'
SIZE = (1280, 760)
G2 = (640, 380)

pic = Image.open('D:/development/sq3/pics/pic_002.png').convert('RGB')
dith = pic.crop((0, room_hd.TOP, 320, 200))
und = Image.fromarray(room_hd.undither(np.asarray(pic))[room_hd.TOP:200])
_cache = {}


def esr(img, model, scale, tag):
    """Run one image through realesrgan-ncnn-vulkan (one file per call), cached by tag."""
    if tag in _cache:
        return _cache[tag]
    src, dst = os.path.join(W, tag + '_in.png'), os.path.join(W, tag + '.png')
    if not os.path.exists(dst):
        img.save(src)
        subprocess.check_call([EXE, '-i', src, '-o', dst, '-n', model, '-s', str(scale)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    _cache[tag] = Image.open(dst).convert('RGB')
    return _cache[tag]


ANIME, PLUS, VID = 'realesrgan-x4plus-anime', 'realesrgan-x4plus', 'realesr-animevideov3'
anime = lambda: esr(und, ANIME, 4, 'anime_und')
plus = lambda: esr(und, PLUS, 4, 'plus_und')
vid4 = lambda: esr(und, VID, 4, 'vid4_und')
fit = lambda im: im.resize(SIZE, Image.LANCZOS) if im.size != SIZE else im
grid = lambda im, colours=None, fixed=None: pixtools.pixelize(fit(im), G2, colours, fixed=fixed)


def vid2x2():
    return esr(esr(und, VID + '-x2', 2, 'vid2_und'), VID + '-x2', 2, 'vid2x2_und')


def anime16():
    return fit(esr(anime(), ANIME, 4, 'anime16_und'))


def s2x_anime():
    return fit(esr(pixtools.scale2x(und), ANIME, 4, 'anime_s2x'))


def nn2_anime():
    return fit(esr(und.resize(G2, Image.NEAREST), ANIME, 4, 'anime_nn2'))


def mix_s4x():
    return Image.blend(fit(anime()), pixtools.scale4x(und), 0.5)


def sharp_grid():
    return grid(fit(anime()).filter(ImageFilter.UnsharpMask(3, 120, 2)))


recipes = [
    ('01', 'Anime model, full 4x, true colour', lambda: fit(anime())),
    ('02', 'Anime model, 2x grid, true colour (in the game now)', lambda: grid(anime())),
    ('03', 'Anime model, 2x grid, VGA 256 colours', lambda: grid(anime(), 256)),
    ('04', 'Anime model, 2x grid, 32 colours', lambda: grid(anime(), 32)),
    ('05', 'Anime model, 2x grid, EGA 16 colours', lambda: grid(anime(), fixed=pixtools.EGA16)),
    ('06', 'Anime model, sharpened, 2x grid', sharp_grid),
    ('07', 'Anime model on the dithered original, full 4x', lambda: fit(esr(dith, ANIME, 4, 'anime_dith'))),
    ('08', 'Anime model on the dithered original, 2x grid', lambda: grid(esr(dith, ANIME, 4, 'anime_dith'))),
    ('09', 'Photo model (x4plus), full 4x', lambda: fit(plus())),
    ('10', 'Photo model (x4plus), 2x grid', lambda: grid(plus())),
    ('11', 'Photo model (x4plus), 2x grid, 64 colours', lambda: grid(plus(), 64)),
    ('12', 'Anime-video model x4, full 4x', lambda: fit(vid4())),
    ('13', 'Anime-video model x4, 2x grid', lambda: grid(vid4())),
    ('14', 'Anime-video model x2 twice, full 4x', lambda: fit(vid2x2())),
    ('15', 'Anime-video model x3, resized to 4x', lambda: fit(esr(und, VID + '-x3', 3, 'vid3_und'))),
    ('16', 'Anime model twice (16x), shrunk to 4x', anime16),
    ('17', 'Scale2x first, then anime model, shrunk to 4x', s2x_anime),
    ('18', 'Doubled pixels first, then anime model, shrunk to 4x', nn2_anime),
    ('19', 'Anime model mixed 50/50 with Scale4x', mix_s4x),
    ('20', 'Anime model twice (16x), 2x grid', lambda: grid(anime16())),
]

labels = {}
for key, label, make in recipes:
    img = make().convert('RGB')
    assert img.size == SIZE, (key, img.size)
    full = Image.new('RGB', (1280, 800))
    full.paste(img, (0, 40))
    full.save(os.path.join(OUT, 'room1_esr_%s.png' % key))
    labels[key] = label
    print(key, label)
with open(os.path.join(OUT, 'labels.json'), 'w', encoding='utf-8') as f:
    json.dump(labels, f, indent=1)
