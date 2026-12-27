"""Redraw Roger's frames a loop at a time, so the frames of one animation agree with each other.

roger_redraw.py sent every cel through SDXL on its own; each came back a little different (a box on his back
in some walk frames, arms and face changing), which flickers when he moves. Here all the cels of one loop
are laid side by side on one canvas at one scale and redrawn in a single img2img pass (same prompt, seed,
denoise 0.5 and model as Roger B), then cut apart and keyed by roger_redraw.install.

usage:
  roger_sheet.py prep    DUMP WORK [VIEWS]    sheets for VIEWS (comma list; default every view with Roger cels)
  roger_sheet.py jobs    WORK JOBS.json       the Fooocus job list for sd_batch.py (one job a sheet)
  roger_sheet.py split   WORK                 out/sheets/*.png -> out/view_NNN/<cel>.png for install
  roger_sheet.py install DUMP WORK DST...     (roger_redraw.install)
"""
import glob
import json
import math
import os
import shutil
import sys

from PIL import Image, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import roger_redraw as rr

MAX_W, MAX_H = 1536, 1280   # an SDXL-sized canvas (about 1.5 MP at most)
CELL_PAD = 40               # backdrop between cels, so one figure doesn't run into the next
MAX_SCALE = 14              # Roger about 600 px tall at most: the detail of the old per-cel redraws


def layout(cels):
    """Columns and scale for a loop's cels: the biggest scale that fits the canvas."""
    best = None
    cw = max(c.width for c in cels)
    ch = max(c.height for c in cels)
    n = len(cels)
    for cols in range(1, n + 1):
        rows = math.ceil(n / cols)
        s = min((MAX_W - CELL_PAD) // cols - CELL_PAD, 10 ** 6) // cw
        s = min(s, ((MAX_H - CELL_PAD) // rows - CELL_PAD) // ch, MAX_SCALE)
        if s >= 1 and (best is None or s > best[1]):
            best = (cols, s)
    return best


def prep(dump, work, views):
    if not views:
        views = sorted(int(os.path.basename(d)[5:]) for d in glob.glob(os.path.join(dump, 'view_*')))
    total = 0
    for v in views:
        src = os.path.join(dump, 'view_%03d' % v)
        loops = {}
        for f in sorted(glob.glob(os.path.join(src, 'loop_*_cel_*.png'))):
            name = os.path.splitext(os.path.basename(f))[0]
            im = Image.open(f).convert('RGBA')
            if rr.roger_cel(im):
                loops.setdefault(int(name[5:7]), []).append((name, im))
        if not loops:
            continue
        dst = os.path.join(work, 'in', 'view_%03d' % v)
        os.makedirs(dst, exist_ok=True)
        meta = {}
        for loop, items in sorted(loops.items()):
            cels = [im for _, im in items]
            cols, s = layout(cels)
            rows = math.ceil(len(cels) / cols)
            cellw = max(c.width for c in cels) * s + CELL_PAD
            cellh = max(c.height for c in cels) * s + CELL_PAD
            key = rr.BLUE if any(rr.has_green(c) for c in cels) else rr.GREEN
            W = min(MAX_W, max(512, cols * cellw + CELL_PAD))
            H = min(MAX_H, max(512, rows * cellh + CELL_PAD))
            W, H = (W + 63) // 64 * 64, (H + 63) // 64 * 64
            canvas = Image.new('RGB', (W, H), key)
            x0 = (W - cols * cellw) // 2 + CELL_PAD // 2
            y0 = (H - rows * cellh) // 2 + CELL_PAD // 2
            sheet = 'loop_%02d' % loop
            for i, (name, im) in enumerate(items):
                big = im.resize((im.width * s, im.height * s), Image.NEAREST)
                rgb = Image.new('RGBA', big.size, key + (255,))
                rgb.alpha_composite(big)
                soft = rgb.filter(ImageFilter.GaussianBlur(s * 0.35))
                # feet on one line: each cel sits at the bottom of its cell, centred across
                ox = x0 + (i % cols) * cellw + (cellw - CELL_PAD - big.width) // 2
                oy = y0 + (i // cols) * cellh + (cellh - CELL_PAD - big.height)
                canvas.paste(soft.convert('RGB'), (ox, oy))
                meta[name] = {'scale': s, 'x': ox, 'y': oy, 'w': im.width, 'h': im.height, 'cw': W, 'ch': H,
                              'key': 'blue' if key == rr.BLUE else 'green', 'sheet': sheet}
            canvas.save(os.path.join(dst, sheet + '.png'))
            total += 1
        json.dump(meta, open(os.path.join(dst, 'placement.json'), 'w'), indent=1)
        print('view %d: %d loops, %d cels' % (v, len(loops), len(meta)), flush=True)
    print(total, 'sheets')


def jobs(work, out_json):
    spec = {'neg': rr.NEG, 'denoise': 0.5, 'seed': 4242, 'cfg': 5.0, 'steps': 30, 'jobs': []}
    for d in sorted(glob.glob(os.path.join(work, 'in', 'view_*'))):
        v = int(os.path.basename(d)[5:])
        place = json.load(open(os.path.join(d, 'placement.json')))
        keys = {p['sheet']: p['key'] for p in place.values()}
        for sheet, key in sorted(keys.items()):
            prompt = (rr.PROMPT % key).replace('full body character of a young man',
                                               'character sheet, the same young man in several poses')
            if v in rr.SEATED:
                prompt = prompt.replace('the same young man in several poses',
                                        'the same young man riding a grey machine, several poses')
            spec['jobs'].append({
                'image': os.path.abspath(os.path.join(d, sheet + '.png')).replace('\\', '/'),
                'out': os.path.abspath(os.path.join(work, 'sheets', os.path.basename(d), sheet + '.png')).replace('\\', '/'),
                'prompt': prompt})
    json.dump(spec, open(out_json, 'w'), indent=1)
    print(len(spec['jobs']), 'jobs')


def split(work):
    """roger_redraw.install reads out/view_NNN/<cel>.png at the canvas size: give each cel its sheet."""
    n = 0
    for d in sorted(glob.glob(os.path.join(work, 'in', 'view_*'))):
        view = os.path.basename(d)
        place = json.load(open(os.path.join(d, 'placement.json')))
        os.makedirs(os.path.join(work, 'out', view), exist_ok=True)
        for name, p in place.items():
            sheet = os.path.join(work, 'sheets', view, p['sheet'] + '.png')
            if os.path.exists(sheet):
                shutil.copyfile(sheet, os.path.join(work, 'out', view, name + '.png'))
                n += 1
    print(n, 'cels ready')


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'prep':
        prep(sys.argv[2], sys.argv[3], [int(x) for x in sys.argv[4].split(',')] if len(sys.argv) > 4 else [])
    elif cmd == 'jobs':
        jobs(sys.argv[2], sys.argv[3])
    elif cmd == 'split':
        split(sys.argv[2])
    elif cmd == 'install':
        rr.install(sys.argv[2], sys.argv[3], sys.argv[4:])
