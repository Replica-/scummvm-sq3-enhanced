"""Redraw Roger's frames with SDXL img2img (the "Roger B" look of views 0 and 11), every view at once.

usage:
  roger_redraw.py prep    DUMP WORK VIEWS     enlarge each Roger cel onto a key-coloured canvas (placement.json)
  roger_redraw.py jobs    WORK JOBS.json      the Fooocus job list for sd_batch.py
  roger_redraw.py install DUMP WORK DST...    key out the backdrop, write 4x replacements into each DST/view_NNN
VIEWS is a comma list. Only cels drawn mostly in Roger's colours are redrawn (speech bubbles, explosions,
dither fades and recoloured frames keep their old art). Wide cels get a landscape canvas; a cel with green
in it gets a blue backdrop instead of green.
"""
import glob
import json
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

GREEN, BLUE = (0, 177, 64), (0, 64, 200)
ROGER = {(170, 170, 170), (85, 85, 85), (170, 85, 0), (255, 85, 85), (170, 0, 170), (255, 85, 255),
         (170, 0, 0), (0, 0, 0), (255, 255, 255), (255, 255, 85)}
PROMPT = ("full body character of a young man, space janitor, light grey jumpsuit with magenta sleeves, short brown "
          "hair, black boots, hand-painted 2D point-and-click adventure game character art, clean shapes, crisp "
          "outlines, soft cel shading, isolated on a plain flat %s background")
NEG = ("pixelated, pixel art, blocky, jpeg artifacts, blurry, extra limbs, extra fingers, deformed, text, watermark, "
       "frame, shadow on background, scenery, gradient background, photo, 3d render")
SEATED = {22, 23, 25, 26, 260, 261, 852}  # Roger riding the grabber / a seat


def roger_cel(im):
    a = np.asarray(im)
    px = a[a[..., 3] > 0][:, :3]
    if len(px) < 30:
        return False
    ok = sum(1 for p in map(tuple, px) if p in ROGER)
    grey_mag = sum(1 for p in map(tuple, px) if p in {(170, 170, 170), (170, 0, 170), (255, 85, 255), (170, 85, 0)})
    return ok / len(px) > 0.7 and grey_mag / len(px) > 0.15


def has_green(im):
    a = np.asarray(im).astype(int)
    m = a[..., 3] > 0
    return bool(((a[..., 1] > a[..., 0] + 40) & (a[..., 1] > a[..., 2] + 40) & m).any())


def prep(dump, work, views):
    for v in views:
        src = os.path.join(dump, 'view_%03d' % v)
        dst = os.path.join(work, 'in', 'view_%03d' % v)
        os.makedirs(dst, exist_ok=True)
        meta = {}
        for f in sorted(glob.glob(os.path.join(src, 'loop_*_cel_*.png'))):
            name = os.path.splitext(os.path.basename(f))[0]
            im = Image.open(f).convert('RGBA')
            if not roger_cel(im):
                continue
            canvas_size = (1216, 832) if im.width > im.height * 1.2 else (832, 1216)
            key = BLUE if has_green(im) else GREEN
            scale = min((canvas_size[0] - 160) // im.width, (canvas_size[1] - 120) // im.height)
            big = im.resize((im.width * scale, im.height * scale), Image.NEAREST)
            rgb = Image.new('RGBA', big.size, key + (255,))
            rgb.alpha_composite(big)
            soft = rgb.filter(ImageFilter.GaussianBlur(scale * 0.35))
            canvas = Image.new('RGB', canvas_size, key)
            ox, oy = (canvas_size[0] - big.width) // 2, (canvas_size[1] - big.height) // 2
            canvas.paste(soft.convert('RGB'), (ox, oy))
            canvas.save(os.path.join(dst, name + '.png'))
            meta[name] = {'scale': scale, 'x': ox, 'y': oy, 'w': im.width, 'h': im.height,
                          'cw': canvas_size[0], 'ch': canvas_size[1], 'key': 'blue' if key == BLUE else 'green'}
        json.dump(meta, open(os.path.join(dst, 'placement.json'), 'w'), indent=1)
        print('view %d: %d cels' % (v, len(meta)), flush=True)


def jobs(work, out_json):
    spec = {'neg': NEG, 'denoise': 0.5, 'seed': 4242, 'cfg': 5.0, 'steps': 30, 'jobs': []}
    for d in sorted(glob.glob(os.path.join(work, 'in', 'view_*'))):
        v = int(os.path.basename(d)[5:])
        place = json.load(open(os.path.join(d, 'placement.json')))
        for name, p in place.items():
            prompt = PROMPT % p['key']
            if v in SEATED:
                prompt = prompt.replace('full body character of a young man', 'a young man riding a grey machine')
            spec['jobs'].append({'image': os.path.abspath(os.path.join(d, name + '.png')).replace('\\', '/'),
                                 'out': os.path.abspath(os.path.join(work, 'out', os.path.basename(d),
                                                                     name + '.png')).replace('\\', '/'),
                                 'prompt': prompt})
    json.dump(spec, open(out_json, 'w'), indent=1)
    print(len(spec['jobs']), 'jobs')


def install(dump, work, dsts):
    total = 0
    for d in sorted(glob.glob(os.path.join(work, 'out', 'view_*'))):
        view = os.path.basename(d)
        place = json.load(open(os.path.join(work, 'in', view, 'placement.json')))
        for out in sorted(glob.glob(os.path.join(d, 'loop_*_cel_*.png'))):
            name = os.path.splitext(os.path.basename(out))[0]
            p = place[name]
            s = p['scale']
            orig = Image.open(os.path.join(dump, view, name + '.png')).convert('RGBA')
            mask = Image.new('L', (p['cw'], p['ch']), 0)
            mask.paste(orig.getchannel('A').resize((p['w'] * s, p['h'] * s), Image.NEAREST), (p['x'], p['y']))
            mask = mask.filter(ImageFilter.MaxFilter(2 * (s // 2) + 1)).filter(ImageFilter.GaussianBlur(6))
            sil = np.asarray(mask).astype(np.float32) / 255.0
            img = Image.open(out).convert('RGB')
            if img.size != (p['cw'], p['ch']):
                img = img.resize((p['cw'], p['ch']), Image.LANCZOS)
            a = np.asarray(img).astype(np.float32)
            r, g, b = a[..., 0], a[..., 1], a[..., 2]
            if p['key'] == 'blue':
                keyness = b - np.maximum(r, g)
            else:
                keyness = g - np.maximum(r, b)
            alpha = np.clip((55.0 - keyness) / 30.0, 0.0, 1.0) * sil
            alpha_img = Image.fromarray((alpha * 255).astype(np.uint8), 'L').filter(ImageFilter.MinFilter(5))
            alpha = np.asarray(alpha_img).astype(np.float32) / 255.0
            if p['key'] == 'blue':
                b = np.minimum(b, np.maximum(r, g))
            else:
                g = np.minimum(g, np.maximum(r, b))
            cut = Image.fromarray(np.dstack([r, g, b, alpha * 255]).clip(0, 255).astype(np.uint8), 'RGBA')
            box = (p['x'] - s, p['y'] - s, p['x'] + (p['w'] + 1) * s, p['y'] + (p['h'] + 1) * s)
            cut = cut.crop(box).resize(((p['w'] + 2) * 4, (p['h'] + 2) * 4), Image.LANCZOS)
            for root in dsts:
                vdir = os.path.join(root, view)
                backup = vdir + '.esrgan'
                if os.path.isdir(vdir) and not os.path.exists(backup):
                    import shutil
                    shutil.copytree(vdir, backup)
                os.makedirs(vdir, exist_ok=True)
                cut.save(os.path.join(vdir, name + '.png'))
            total += 1
    print(total, 'cels installed into', ', '.join(dsts))


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'prep':
        prep(sys.argv[2], sys.argv[3], [int(x) for x in sys.argv[4].split(',')])
    elif cmd == 'jobs':
        jobs(sys.argv[2], sys.argv[3])
    elif cmd == 'install':
        install(sys.argv[2], sys.argv[3], sys.argv[4:])
