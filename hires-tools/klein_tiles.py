"""The room at 2560x1536 from klein, in overlapping 1280x768 tiles.

usage: klein_tiles.py prep SMOOTH_2560.png OUTDIR [STRENGTH SEED TAG]   then klein_run.py OUTDIR/jobs_TAG.json
       klein_tiles.py merge OUTDIR TAG OUT.png                          (colours held to the smooth picture's)
"""
import json
import os
import sys
import numpy as np
from PIL import Image, ImageFilter

XS, YS, TW, TH = (0, 640, 1280), (0, 384, 768), 1280, 768
PROMPT = ('Redraw this close-up part of an adventure game background as sharp, finely detailed high resolution digital '
          'game art, keeping exactly the same composition, colours and lighting, every object and every line in the same '
          'place, size and shape. The junk hold of a derelict garbage freighter in space: painted metal walls and '
          'machinery with panel seams, rivets, scratches and wear, slime with wet highlights, heaps of rusty scrap, '
          'grey floor plates with cracks. Clean black outlines, crisp edges, no blur, no people, no text, no new objects')

cmd = sys.argv[1]
if cmd == 'prep':
    im = Image.open(sys.argv[2]).convert('RGB')
    out = sys.argv[3]
    strength, seed, tag = (float(sys.argv[4]), int(sys.argv[5]), sys.argv[6]) if len(sys.argv) > 6 else (0.0, 4242, 'a')
    assert im.size == (2560, 1536), im.size
    os.makedirs(out + '/in', exist_ok=True)
    im.save(out + '/smooth.png')
    jobs = []
    for j, y in enumerate(YS):
        for i, x in enumerate(XS):
            f = out + '/in/t%d%d.png' % (i, j)
            im.crop((x, y, x + TW, y + TH)).save(f)
            jobs.append({'image': f, 'out': '%s/raw/%s_t%d%d.png' % (out, tag, i, j), 'seed': seed, 'prompt': PROMPT,
                         'strength': strength, 'exact': True})
    jobs.sort(key=lambda q: 't11' not in q['out'])  # the middle first, to judge by
    json.dump(jobs, open('%s/jobs_%s.json' % (out, tag), 'w'), indent=1)
else:
    out, tag, dst = sys.argv[2:5]
    src = np.asarray(Image.open(out + '/smooth.png').convert('RGB')).astype(np.float32)
    acc, tot = np.zeros_like(src), np.zeros(src.shape[:2] + (1,), np.float32)
    blur = lambda a: np.asarray(Image.fromarray(a.clip(0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(40))).astype(np.float32)
    ramp = lambda n, lo, hi, f: np.minimum(np.where(lo, np.clip((np.arange(n) - 60) / f, 0, 1), 1), np.where(hi, np.clip((n - 60 - np.arange(n)) / f, 0, 1), 1))
    for j, y in enumerate(YS):
        for i, x in enumerate(XS):
            t = np.asarray(Image.open('%s/raw/%s_t%d%d.png' % (out, tag, i, j)).convert('RGB')).astype(np.float32)
            t = t + blur(src[y:y + TH, x:x + TW]) - blur(t)
            w = (ramp(TH, j > 0, j < 2, 100)[:, None] * ramp(TW, i > 0, i < 2, 160)[None])[..., None] + 1e-4
            acc[y:y + TH, x:x + TW] += t * w
            tot[y:y + TH, x:x + TW] += w
    Image.fromarray((acc / tot).clip(0, 255).round().astype(np.uint8)).save(dst)
