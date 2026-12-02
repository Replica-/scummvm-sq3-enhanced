"""Detail-keeping room redraw: undither only the real EGA checkerboards, work at 8x in overlapping
SDXL tiles (one original pixel = one SDXL latent cell), then merge and scale to 4x.

  room_hd.py prep  PIC.png PRIORITY.png DUMP_DIR CELS.json WORK_DIR   -> WORK_DIR/inputs + layout.json
  room_hd.py jobs  WORK_DIR PROMPT_JSON DENOISE OUT.json [names...]   -> sd_batch job list (tiles per image)
  room_hd.py merge WORK_DIR RESULT_DIR NAME OUT.png                   -> merged 1280x760 (4x) picture area

CELS.json entries: {"view", "loop", "cel", "x", "y", "priority"}; cel composites are only tiled where the
cel lies, the rest of such an image is taken from the plain background run.
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

TOP = 10                      # status line rows above the picture
W8, H8 = 2560, 1520           # picture area (320x190) at 8x
TW, TH = 1344, 832            # tile size (multiples of 64, about 1.1 MP)
XS = [0, W8 - TW]             # tile origins; overlap 128 px across, 144 px down
YS = [0, H8 - TH]


def undither(rgb):
    """Replace 2x2 checkerboards of two colours by their mix; leave everything else untouched."""
    a = rgb.astype(np.int32)
    h, w = a.shape[:2]
    key = (a[..., 0] << 16) | (a[..., 1] << 8) | a[..., 2]
    mark = np.zeros((h, w), bool)
    p, q, r, s = key[:-1, :-1], key[:-1, 1:], key[1:, :-1], key[1:, 1:]
    checker = (p == s) & (q == r) & (p != q)
    mark[:-1, :-1] |= checker
    mark[:-1, 1:] |= checker
    mark[1:, :-1] |= checker
    mark[1:, 1:] |= checker
    out = a.copy().astype(np.float32)
    # mean of the 2x2 neighbourhood around each marked pixel (mixes the two dither colours)
    pad = np.pad(a, ((0, 1), (0, 1), (0, 0)), mode='edge').astype(np.float32)
    mix = (pad[:-1, :-1] + pad[:-1, 1:] + pad[1:, :-1] + pad[1:, 1:]) / 4.0
    out[mark] = mix[mark]
    return out.clip(0, 255).astype(np.uint8)


def to8x(rgb_low):
    area = Image.fromarray(undither(rgb_low[TOP:200]))
    return area.resize((W8, H8), Image.NEAREST).filter(ImageFilter.GaussianBlur(1.6))


def tiles():
    for ty, y in enumerate(YS):
        for tx, x in enumerate(XS):
            yield tx, ty, x, y


def prep(pic_path, prio_path, dump_dir, cels_path, work):
    os.makedirs(os.path.join(work, 'inputs'), exist_ok=True)
    pic = np.asarray(Image.open(pic_path).convert('RGB')).copy()
    prio = np.asarray(Image.open(prio_path).convert('L')).astype(int) // 17
    images = {'bg': to8x(pic)}
    layout = {'bg': {'tiles': [[tx, ty] for tx, ty, _, _ in tiles()]}}
    for c in json.load(open(cels_path)):
        cel = np.asarray(Image.open(os.path.join(dump_dir, 'view_%03d' % c['view'],
                                                 'loop_%02d_cel_%02d.png' % (c['loop'], c['cel']))).convert('RGBA'))
        h, w = cel.shape[:2]
        comp = pic.copy()
        mask = np.zeros((200, 320), np.uint8)
        for yy in range(h):
            for xx in range(w):
                X, Y = c['x'] + xx, c['y'] + yy
                if 0 <= X < 320 and TOP <= Y < 200 and cel[yy, xx, 3] and c['priority'] >= prio[Y, X]:
                    comp[Y, X] = cel[yy, xx, :3]
                    mask[Y, X] = 255
        name = 'v%d_l%d_c%d' % (c['view'], c['loop'], c['cel'])
        images[name] = to8x(comp)
        Image.fromarray(mask).save(os.path.join(work, 'inputs', name + '_mask.png'))
        # tiles that contain the cel (8x coordinates of the picture area)
        x0, x1 = (c['x'] - 1) * 8, (c['x'] + w + 1) * 8
        y0, y1 = (c['y'] - TOP - 1) * 8, (c['y'] - TOP + h + 1) * 8
        hit = [[tx, ty] for tx, ty, x, y in tiles() if x < x1 and x + TW > x0 and y < y1 and y + TH > y0]
        layout[name] = dict(c, w=w, h=h, tiles=hit)
    for name, img in images.items():
        for tx, ty in layout[name]['tiles']:
            img.crop((XS[tx], YS[ty], XS[tx] + TW, YS[ty] + TH)).save(
                os.path.join(work, 'inputs', '%s_t%d%d.png' % (name, tx, ty)))
    json.dump(layout, open(os.path.join(work, 'layout.json'), 'w'), indent=1)
    print(len(images), 'images,', sum(len(v['tiles']) for v in layout.values()), 'tiles in', work)


def jobs(work, prompt_json, denoise, out_json, names):
    layout = json.load(open(os.path.join(work, 'layout.json')))
    p = json.load(open(prompt_json))
    result_dir = os.path.join(work, 'd%s' % denoise)
    js = []
    for name in (names or layout.keys()):
        for tx, ty in layout[name]['tiles']:
            j = {'image': os.path.join(work, 'inputs', '%s_t%d%d.png' % (name, tx, ty)),
                 'out': os.path.join(result_dir, '%s_t%d%d.png' % (name, tx, ty)),
                 'prompt': p['prompt'], 'seed': 777 + tx + 2 * ty}
            js.append(j)
    json.dump({'neg': p['neg'], 'denoise': float(denoise), 'seed': 777, 'cfg': 5.0, 'steps': 30, 'jobs': js},
              open(out_json, 'w'), indent=1)
    print(len(js), 'jobs ->', result_dir)


def merge(work, result_dir, name, out_path):
    layout = json.load(open(os.path.join(work, 'layout.json')))
    acc = np.zeros((H8, W8, 3), np.float32)
    wsum = np.zeros((H8, W8, 1), np.float32)

    def ramp(n, lo_open, hi_open, fade):
        r = np.ones(n, np.float32)
        if lo_open:
            r[:fade] = np.linspace(0, 1, fade)
        if hi_open:
            r[-fade:] = np.linspace(1, 0, fade)
        return r

    have = {tuple(t) for t in layout[name]['tiles']}
    for tx, ty, x, y in tiles():
        src = name if (tx, ty) in have else 'bg'
        path = os.path.join(result_dir, '%s_t%d%d.png' % (src, tx, ty))
        t = np.asarray(Image.open(path).convert('RGB').resize((TW, TH), Image.LANCZOS)).astype(np.float32)
        wx = ramp(TW, tx > 0, tx < len(XS) - 1, 128)
        wy = ramp(TH, ty > 0, ty < len(YS) - 1, 144)
        wgt = (wy[:, None] * wx[None, :])[..., None]
        acc[y:y + TH, x:x + TW] += t * wgt
        wsum[y:y + TH, x:x + TW] += wgt
    img = Image.fromarray((acc / np.maximum(wsum, 1e-6)).clip(0, 255).astype(np.uint8))
    img.resize((1280, 760), Image.LANCZOS).save(out_path)
    print(out_path)


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'prep':
        prep(*sys.argv[2:7])
    elif cmd == 'jobs':
        jobs(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6:])
    elif cmd == 'merge':
        merge(*sys.argv[2:6])
