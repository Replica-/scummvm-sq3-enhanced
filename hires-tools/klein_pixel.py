"""The first scene as detailed pixel art, straight from klein with its pixel art LoRA on.

usage: klein_pixel.py prep OUTDIR      inputs and OUTDIR/jobs.json (then klein_run.py)
       klein_pixel.py show OUTDIR      full_*.png (2560x1440, whole pixels: 1280 art doubled, 2560 / 1920 as drawn) and t.png
"""
import glob
import json
import os
import sys

from PIL import Image

SCENE = ('Keep the same composition: every large object stays in the same place with the same size and shape. A junk hold in a garbage '
         'freighter in space: steel blue metal walls and machinery, a white and grey escape pod with a cyan window, a red cylindrical engine part '
         'at the left, bent blue pipes at the right, blue machinery with two upright posts in front, brown scrap heaps, green and orange slime '
         'streaks on the wall, cracked grey stone floor, deep black shadows, solid black foreground at the bottom, white ceiling strip lights. '
         'Add rich fine detail where surfaces are plain: rivets, bolts, panel seams, vents, cables, rust, dents, small pieces of scrap in the '
         'heaps, pebbles and cracks on the floor. No paint strokes, no brush marks, no blur, not a photo, no text, no people')
LOOK = 'pixel art. Redraw this picture as beautiful, highly detailed pixel art for a 1990s point-and-click adventure game: crisp square pixels, ' \
       'clean pixel clusters, rich colour ramps, dithered shading, dark outlines. '
R = 'D:/development/sq3/results/'
# start pictures: klein's own detailed drawings of the scene (from the plain original it adds next to nothing)
SRC = {'detailed': R + 'klein-1080/raw_2_detailed.png', 'painted': R + 'klein-1440/raw/whole_4242.png', 'rendered': R + 'klein-1080/raw_6_realistic.png'}
#        name: (start picture, width, LoRA strength, seed)
JOBS = {'A_detailed': ('detailed', 1280, 0.8, 4242), 'B_painted': ('painted', 1280, 0.8, 4242), 'C_rendered': ('rendered', 1280, 0.8, 4242),
        'D_rendered_strong': ('rendered', 1280, 1.1, 7), 'E_painted_fine': ('painted', 1920, 0.8, 7)}

if __name__ == '__main__':
    what, out = sys.argv[1:3]
    os.makedirs(out, exist_ok=True)
    if what == 'prep':
        for s, w, _, _ in JOBS.values():
            Image.open(SRC[s]).convert('RGB').resize((w, w * 3 // 5), Image.LANCZOS).save('%s/in_%s_%d.png' % (out, s, w))
        json.dump([{'image': '%s/in_%s_%d.png' % (out, src, w), 'out': '%s/raw_%s.png' % (out, k), 'seed': seed, 'prompt': LOOK + SCENE,
                    'strength': s, 'exact': True} for k, (src, w, s, seed) in JOBS.items()], open(out + '/jobs.json', 'w'), indent=1)
    else:
        fs = sorted(glob.glob(out + '/raw_*.png'))
        sheet = Image.new('RGB', (1610, 485 * len(fs)))
        for i, f in enumerate(fs):
            im = Image.open(f).convert('RGB')
            k = im.width / 1280
            z = im.crop(tuple(int(v * k) for v in (340, 230, 660, 422))).resize((800, 480), Image.NEAREST)
            im = im.crop((0, 0, im.width, im.width * 9 // 16))
            if im.width == 1280:
                im = im.resize((2560, 1440), Image.NEAREST)
            im.save(f.replace('raw_', 'full_'))
            sheet.paste(im.resize((800, 450), Image.LANCZOS), (0, 485 * i))
            sheet.paste(z, (810, 485 * i))
        sheet.save(out + '/t.png')
        print(len(fs))
