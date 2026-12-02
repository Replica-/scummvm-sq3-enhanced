"""Whole game in the photo model look (gallery option 07): Real-ESRGAN realesrgan-x4plus at full 4x on the
original, dithered art - every room picture and every sprite cel.
usage: photo_all_install.py WORK_DIR HIRES_DIR [PICS_DIR] [DUMP_DIR] [--undither]
--undither: turn 2x2 checkerboard dithering into its mixed colour first. Without it the photo model reads
the checkerboards as noise and smears them into blur.

Pictures (all 320x190 picture areas) go through the upscaler as one folder. Sprite cels are packed onto
512x512 sheets, one upscaler tile each (each cel padded with its own edge colours so neighbours don't bleed in),
upscaled per sheet and cut back out. A cel's alpha is its own mask enlarged smoothly (Lanczos) and cut at 50%:
running the masks through the upscaler sometimes gave back all-black sheets, which left whole sprites invisible.
Every upscaled image is checked against its input and redone on its own (smaller tiles) if it came back wrong."""
import glob
import json
import os
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from room_hd import undither  # noqa: E402

UNDITHER = '--undither' in sys.argv
args = [a for a in sys.argv[1:] if a != '--undither']
W, H = args[0], args[1]
PICS = args[2] if len(args) > 2 else 'D:/development/sq3/pics-all'
DUMP = args[3] if len(args) > 3 else 'D:/development/sq3/dump'
prep = (lambda im: Image.fromarray(undither(np.asarray(im)))) if UNDITHER else (lambda im: im)
EXE = 'C:/development/realesrgan/realesrgan-ncnn-vulkan.exe'
MODEL = 'realesrgan-x4plus'
TOP = 10      # status line rows above the picture
PAD = 4       # border round each cel, filled with its edge colours
SHEET = 512   # sprite sheets small enough to go through the upscaler as one tile
TILE = 512    # covers a whole 320x190 picture, or a whole sheet


def esrgan_dir(src, dst):
    """Upscale a folder of same-sized PNGs (the ncnn build garbles folders of mixed sizes)."""
    os.makedirs(dst, exist_ok=True)
    # -t: one tile per image. The default (about 200 px on this GPU) cuts images into tiles that
    # are upscaled separately, which leaves visible seams where they meet.
    subprocess.check_call([EXE, '-i', src, '-o', dst, '-n', MODEL, '-s', '4', '-f', 'png', '-t', str(TILE)],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def upscaled_ok(src, dst):
    """The upscale looks like its input when shrunk back (it can come back black, with no error)."""
    if not os.path.exists(dst):
        return False
    a = Image.open(src).convert('RGB')
    b = Image.open(dst).convert('RGB')
    if b.size != (a.width * 4, a.height * 4):
        return False
    # compared at half size, where dithering (which the model smooths out on purpose) averages away
    half = (max(1, a.width // 2), max(1, a.height // 2))
    a = np.asarray(a.resize(half, Image.BOX)).astype(float)
    b = np.asarray(b.resize(half, Image.BOX)).astype(float)
    return np.abs(a - b).mean() < 30


def esrgan_checked(src_dir, dst_dir):
    """esrgan_dir, then redo any image that came back wrong on its own, with smaller tiles."""
    esrgan_dir(src_dir, dst_dir)
    for name in sorted(os.listdir(src_dir)):
        src, dst = os.path.join(src_dir, name), os.path.join(dst_dir, name)
        for tile in (TILE, 256, 128):
            if upscaled_ok(src, dst):
                break
            print('  redoing', name, 'with tile', tile)
            one_in, one_out = fresh(os.path.join(W, 'one_in')), fresh(os.path.join(W, 'one_out'))
            shutil.copy(src, one_in)
            subprocess.check_call([EXE, '-i', os.path.join(one_in, name), '-o', os.path.join(one_out, name), '-n', MODEL,
                                   '-s', '4', '-f', 'png', '-t', str(tile)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            shutil.copy(os.path.join(one_out, name), dst)
        assert upscaled_ok(src, dst), 'could not upscale ' + src


def fresh(d):
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    return d


# --- pictures ---
pin, pout = fresh(os.path.join(W, 'pics_in')), fresh(os.path.join(W, 'pics_out'))
pics = sorted(p for p in glob.glob(os.path.join(PICS, 'pic_*.png')) if 'priority' not in p)
for p in pics:
    prep(Image.open(p).convert('RGB')).crop((0, TOP, 320, 200)).save(os.path.join(pin, os.path.basename(p)))
esrgan_checked(pin, pout)
os.makedirs(H, exist_ok=True)
for p in pics:
    up = Image.open(os.path.join(pout, os.path.basename(p))).convert('RGB')
    assert up.size == (1280, 760), (p, up.size)
    full = Image.new('RGBA', (1280, 800), (0, 0, 0, 255))
    full.paste(up, (0, TOP * 4))
    full.save(os.path.join(H, os.path.basename(p)))
print(len(pics), 'pictures')


# --- sprite cels ---
def padded(path):
    """The cel with a PAD border; transparent pixels take the nearest drawn colour. Returns (rgb, mask)."""
    a = np.asarray(Image.open(path).convert('RGBA'))
    a = np.pad(a, ((PAD, PAD), (PAD, PAD), (0, 0)))
    mask = a[..., 3] >= 128
    rgb = Image.fromarray(np.where(mask[..., None], a[..., :3], 0).astype(np.uint8))
    if UNDITHER:  # only inside the cel: transparent black must not pair up with drawn black
        u = np.asarray(prep(rgb))
        rgb = Image.fromarray(np.where(mask[..., None], u, np.asarray(rgb)).astype(np.uint8))
    m = Image.fromarray((mask * 255).astype(np.uint8))
    for _ in range(PAD + 2):
        grown, mg = rgb.filter(ImageFilter.MaxFilter(3)), m.filter(ImageFilter.MaxFilter(3))
        new = (np.asarray(mg) > 0) & ~(np.asarray(m) > 0)
        r = np.asarray(rgb).copy()
        r[new] = np.asarray(grown)[new]
        rgb, m = Image.fromarray(r), mg
    return rgb, Image.fromarray((mask * 255).astype(np.uint8))


cels = sorted(glob.glob(os.path.join(DUMP, 'view_*', 'loop_*_cel_*.png')))
cin, cout = fresh(os.path.join(W, 'cels_in')), fresh(os.path.join(W, 'cels_out'))
sheets, places = [], []   # places: (cel path, sheet no, x, y, w, h)
x = y = shelf = 0
cur = None


def new_sheet():
    s = Image.new('RGB', (SHEET, SHEET))
    sheets.append(s)
    return s


cur = new_sheet()
for c in sorted(cels, key=lambda p: -Image.open(p).size[1]):
    rgb, mask = padded(c)
    w, h = rgb.size
    if w > SHEET or h > SHEET:
        print('too big, skipped', c)
        continue
    if x + w > SHEET:
        x, y, shelf = 0, y + shelf, 0
    if y + h > SHEET:
        cur = new_sheet()
        x = y = shelf = 0
    cur.paste(rgb, (x, y))
    places.append((c, len(sheets) - 1, x, y, w, h, mask))
    x += w
    shelf = max(shelf, h)
for i, col in enumerate(sheets):
    col.save(os.path.join(cin, 'c%03d.png' % i))
print(len(places), 'cels on', len(sheets), 'sheets')
esrgan_checked(cin, cout)

big = {}
lost = 0
for c, si, x, y, w, h, mask in places:
    if si not in big:
        big[si] = np.asarray(Image.open(os.path.join(cout, 'c%03d.png' % si)).convert('RGB'))
    rgb = big[si][y * 4:(y + h) * 4, x * 4:(x + w) * 4]
    alpha = np.where(np.asarray(mask.resize((w * 4, h * 4), Image.LANCZOS)) >= 128, 255, 0).astype(np.uint8)
    if np.asarray(mask).any() and not alpha.any():
        lost += 1
    view = os.path.basename(os.path.dirname(c))
    os.makedirs(os.path.join(H, view), exist_ok=True)
    Image.fromarray(np.dstack([rgb, alpha]), 'RGBA').save(os.path.join(H, view, os.path.basename(c)))
with open(os.path.join(H, 'contents.json'), 'w', encoding='utf-8') as f:
    json.dump({'look': 'Real-ESRGAN photo model (realesrgan-x4plus), full 4x, %s original'
               % ('undithered' if UNDITHER else 'dithered'),
               'pictures': len(pics), 'cels': len(places)}, f, indent=1)
print('installed in', H, '-', lost, 'cels came out empty')
