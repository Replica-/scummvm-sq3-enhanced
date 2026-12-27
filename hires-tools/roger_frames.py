"""Redraw every Roger frame one at a time, the way his walk (view 0, "Roger B") was made, so all match.

View 0 came from prep_sd.py + make_jobs.py: one frame per 832x1216 canvas (Roger about 1100 px tall),
Juggernaut XL v8 in Fooocus (sd_batch.py), img2img denoise 0.5, seed 4242, cfg 5, 30 steps, and a prompt
that says which way he faces. roger_redraw.py later did his other views without the facing words. This
redoes them all (view 0 too) the view 0 way, and first cleans one thing out of the sources: in side views
his far arm is a dark grey patch standing off his back, which SDXL draws as a box on his back. Those
pixels are taken out (the arm is behind him).

usage:
  roger_frames.py prep    DUMP WORK [VIEWS]   canvases (+ placement.json) for every Roger cel
  roger_frames.py jobs    WORK JOBS.json
  roger_frames.py install DUMP WORK DST...    (roger_redraw.install, reading the cleaned sources)
"""
import glob
import json
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import roger_redraw as rr

DARK, SLEEVE = (85, 85, 85), (170, 0, 170)
MAGENTAS = {(170, 0, 170), (255, 85, 255)}
FACING = {0: 'side view facing right, walking', 1: 'side view facing left, walking',
          2: 'front view facing the viewer, walking towards the viewer',
          3: 'back view facing away from the viewer, walking away'}


def clean_far_arm(im, loop):
    """Side views: dark grey pixels on an arm row (one with magenta) beyond the rest of the body's span
    on that row are the far arm in shadow: take them out."""
    if loop not in (0, 1):
        return im, 0
    a = np.array(im)
    h, w = a.shape[:2]
    changed = 0
    for y in range(h):
        row = [tuple(a[y, x, :3]) if a[y, x, 3] else None for x in range(w)]
        if not any(p in MAGENTAS for p in row):
            continue
        body = [x for x, p in enumerate(row) if p is not None and p != DARK]
        if not body:
            continue
        lo, hi = min(body), max(body)
        for x, p in enumerate(row):
            if p == DARK and (x < lo or x > hi):
                a[y, x] = 0  # gone: the arm is behind him (as sleeve, SDXL still drew a box)
                changed += 1
    return Image.fromarray(a, 'RGBA'), changed


FACE_RED, HAIR, SKIN = (170, 0, 0), (170, 85, 0), (255, 85, 85)
BROW = (85, 42, 21)


def calm_face(im):
    """The EGA face's dark red (brows, eyes, mouth) next to his brown hair makes SDXL draw red hair in some
    frames: on the canvas sent to SDXL (not in the game's outline), dark red touching skin or hair is a dark
    brown instead. The belt's red (next to the grey suit) stays."""
    a = np.array(im)
    rgb = a[..., :3]
    red = np.all(rgb == FACE_RED, -1) & (a[..., 3] > 0)
    head = (np.all(rgb == HAIR, -1) | np.all(rgb == SKIN, -1)) & (a[..., 3] > 0)
    near = np.zeros_like(head)
    h, w = head.shape
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            near[max(dy, 0):h + min(dy, 0), max(dx, 0):w + min(dx, 0)] |= \
                head[max(-dy, 0):h + min(-dy, 0), max(-dx, 0):w + min(-dx, 0)]
    m = red & near
    a[m, :3] = BROW
    return Image.fromarray(a, 'RGBA'), int(m.sum())


def prep(dump, work, views):
    if not views:
        views = sorted(int(os.path.basename(d)[5:]) for d in glob.glob(os.path.join(dump, 'view_*')))
    clean_root = os.path.join(work, 'src')
    total = cleaned = 0
    for v in views:
        src = os.path.join(dump, 'view_%03d' % v)
        cels = []
        for f in sorted(glob.glob(os.path.join(src, 'loop_*_cel_*.png'))):
            im = Image.open(f).convert('RGBA')
            if rr.roger_cel(im):
                cels.append((os.path.splitext(os.path.basename(f))[0], im))
        if not cels:
            continue
        loops = {int(n[5:7]) for n, _ in cels}
        walk = loops <= {0, 1, 2, 3} and len(loops) >= 2  # a walk-like view: the loops are directions
        dst = os.path.join(work, 'in', 'view_%03d' % v)
        cdir = os.path.join(clean_root, 'view_%03d' % v)
        os.makedirs(dst, exist_ok=True)
        os.makedirs(cdir, exist_ok=True)
        meta = {}
        for name, im in cels:
            loop = int(name[5:7])
            im, n = clean_far_arm(im, loop) if walk else (im, 0)
            cleaned += n > 0
            im.save(os.path.join(cdir, name + '.png'))
            im, _ = calm_face(im)  # only what SDXL sees: the saved source above keeps the game's colours
            canvas_size = (1216, 832) if im.width > im.height * 1.2 else (832, 1216)
            key = rr.BLUE if rr.has_green(im) else rr.GREEN
            scale = min((canvas_size[0] - 160) // im.width, (canvas_size[1] - 120) // im.height)
            big = im.resize((im.width * scale, im.height * scale), Image.NEAREST)
            rgb = Image.new('RGBA', big.size, key + (255,))
            rgb.alpha_composite(big)
            from PIL import ImageFilter
            soft = rgb.filter(ImageFilter.GaussianBlur(scale * 0.35))
            canvas = Image.new('RGB', canvas_size, key)
            ox, oy = (canvas_size[0] - big.width) // 2, (canvas_size[1] - big.height) // 2
            canvas.paste(soft.convert('RGB'), (ox, oy))
            canvas.save(os.path.join(dst, name + '.png'))
            meta[name] = {'scale': scale, 'x': ox, 'y': oy, 'w': im.width, 'h': im.height,
                          'cw': canvas_size[0], 'ch': canvas_size[1], 'key': 'blue' if key == rr.BLUE else 'green',
                          'facing': FACING.get(loop) if walk else None}
            total += 1
        json.dump(meta, open(os.path.join(dst, 'placement.json'), 'w'), indent=1)
        print('view %d: %d cels%s' % (v, len(meta), ' (walk)' if walk else ''), flush=True)
    print(total, 'cels,', cleaned, 'with the far arm cleaned')


def jobs(work, out_json):
    spec = {'neg': rr.NEG, 'denoise': 0.5, 'seed': 4242, 'cfg': 5.0, 'steps': 30, 'jobs': []}
    for d in sorted(glob.glob(os.path.join(work, 'in', 'view_*'))):
        v = int(os.path.basename(d)[5:])
        place = json.load(open(os.path.join(d, 'placement.json')))
        for name, p in sorted(place.items()):
            prompt = rr.PROMPT % p['key']
            if v in rr.SEATED:
                prompt = prompt.replace('full body character of a young man', 'a young man riding a grey machine')
            elif p.get('facing'):
                prompt += ', ' + p['facing']
            spec['jobs'].append({
                'image': os.path.abspath(os.path.join(d, name + '.png')).replace('\\', '/'),
                'out': os.path.abspath(os.path.join(work, 'out', os.path.basename(d), name + '.png')).replace('\\', '/'),
                'prompt': prompt})
    json.dump(spec, open(out_json, 'w'), indent=1)
    print(len(spec['jobs']), 'jobs')


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'prep':
        prep(sys.argv[2], sys.argv[3], [int(x) for x in sys.argv[4].split(',')] if len(sys.argv) > 4 else [])
    elif cmd == 'jobs':
        jobs(sys.argv[2], sys.argv[3])
    elif cmd == 'install':
        rr.install(os.path.join(sys.argv[3], 'src'), sys.argv[3], sys.argv[4:])
