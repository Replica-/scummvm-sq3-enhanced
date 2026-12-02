"""Install room 1 as Real-ESRGAN anime 4x on a 2x pixel grid in true colour (gallery option 29):
the undithered background and every room 1 sprite cel, into its own hires folder.
usage: esrgan_install.py WORK_DIR HIRES_DIR [MODEL] [GRID]
MODEL: realesrgan-x4plus-anime (default) or realesrgan-x4plus; GRID: 2 (2x pixel grid, default) or 1 (full 4x)"""
import glob
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import room_hd  # noqa: E402

W, H = sys.argv[1], sys.argv[2]
MODEL = sys.argv[3] if len(sys.argv) > 3 else 'realesrgan-x4plus-anime'
GRID = int(sys.argv[4]) if len(sys.argv) > 4 else 2
SQ3 = 'D:/development/sq3'
EXE = 'C:/development/realesrgan/realesrgan-ncnn-vulkan.exe'
VIEWS = (0, 11, 12, 36)
PAD = 2  # transparent border round each cel, so the upscaler sees its edges
os.makedirs(W, exist_ok=True)
os.makedirs(H, exist_ok=True)


def esrgan(img, name):
    """One image per call: the ncnn build garbles folders of differently sized images."""
    src, dst = os.path.join(W, name + '_in.png'), os.path.join(W, name + '_x4.png')
    img.save(src)
    subprocess.check_call([EXE, '-i', src, '-o', dst, '-n', MODEL, '-s', '4'],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return Image.open(dst).convert('RGB')


def grid2(a):
    """Average onto 2x2 blocks (one art pixel = 2x2 screen pixels) and scale back with hard edges."""
    if GRID == 1:
        return a
    h, w = a.shape[:2]
    h2, w2 = h // 2, w // 2
    b = a[:h2 * 2, :w2 * 2].reshape(h2, 2, w2, 2, -1).mean(axis=(1, 3))
    out = np.zeros_like(a)
    out[:h2 * 2, :w2 * 2] = np.repeat(np.repeat(b, 2, axis=0), 2, axis=1)
    return out


# background
pic = Image.open(SQ3 + '/pics/pic_002.png').convert('RGB')
und = Image.fromarray(room_hd.undither(np.asarray(pic))[room_hd.TOP:200])
bg = esrgan(und, 'bg')
assert bg.size == (1280, 760), bg.size
bg = grid2(np.asarray(bg).astype(np.float32)).round().astype(np.uint8)
full = Image.new('RGBA', (1280, 800), (0, 0, 0, 255))
full.paste(Image.fromarray(bg), (0, 40))
full.save(os.path.join(H, 'pic_002.png'))


def cel(path, name):
    a = np.asarray(Image.open(path).convert('RGBA'))
    a = np.pad(a, ((PAD, PAD), (PAD, PAD), (0, 0)))
    mask = a[..., 3] >= 128
    # fill the transparent area with the nearest drawn colours so no dark fringe bleeds in
    rgb = Image.fromarray(np.where(mask[..., None], a[..., :3], 0).astype(np.uint8))
    m = Image.fromarray((mask * 255).astype(np.uint8))
    for _ in range(PAD + 2):
        grown = rgb.filter(ImageFilter.MaxFilter(3))
        mg = m.filter(ImageFilter.MaxFilter(3))
        new = (np.asarray(mg) > 0) & ~(np.asarray(m) > 0)
        r = np.asarray(rgb).copy()
        r[new] = np.asarray(grown)[new]
        rgb, m = Image.fromarray(r), mg
    colour = np.asarray(esrgan(rgb, name)).astype(np.float32)
    alpha = np.asarray(esrgan(Image.fromarray((mask * 255).astype(np.uint8)).convert('RGB'), name + '_a'))
    alpha = alpha[..., :1].astype(np.float32) / 255.0
    g = grid2(np.dstack([colour * alpha, alpha]))
    a_out = g[..., 3:4]
    rgb_out = np.where(a_out > 1e-4, g[..., :3] / np.maximum(a_out, 1e-4), 0)
    return Image.fromarray(np.dstack([rgb_out.clip(0, 255), (a_out >= 0.5) * 255]).astype(np.uint8), 'RGBA')


n = 0
for v in VIEWS:
    out = os.path.join(H, 'view_%03d' % v)
    os.makedirs(out, exist_ok=True)
    for p in sorted(glob.glob(os.path.join(SQ3, 'dump', 'view_%03d' % v, 'loop_*_cel_*.png'))):
        base = os.path.basename(p)
        cel(p, 'v%03d_%s' % (v, base[:-4])).save(os.path.join(out, base))
        n += 1
print('Real-ESRGAN set installed in', H, '-', n, 'sprite frames')
