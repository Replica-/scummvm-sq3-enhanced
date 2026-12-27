"""More of klein_pixel.py's version E (fine, tidy pixel art from the painted scene), klein's drawings as they come.
usage: klein_pixel_e.py OUTDIR      inputs and OUTDIR/jobs.json (then klein_run.py, then klein_pixel.py show OUTDIR)"""
import json
import os
import sys

from PIL import Image

from klein_pixel import LOOK, SCENE, SRC

POD = ' The cyan pod window is one single pane of glass with no bar across it.'
MORE = ' Even more small detail: rows of rivets, warning labels without letters, grilles, bolts, rust streaks, wires and tiny scrap parts, all tidy.'
MOODY = ' Darker mood: strong pools of light under the lamps, glowing cyan window lighting the floor, deep blue shadows.'
WARM = ' Warm yellow lamp light against cool blue walls, richer rust and copper colours in the scrap.'
#        name: (start picture, width, LoRA strength, seed, extra words)
JOBS = {'E1_same_style': ('painted', 1920, 0.8, 4242, ''), 'E2_more_detail': ('painted', 1920, 0.8, 7, MORE),
        'E3_moody': ('painted', 1920, 0.8, 7, MOODY), 'E4_warm_light': ('painted', 1920, 0.8, 99, WARM),
        'E5_rust_and_rivets': ('detailed', 1920, 0.8, 7, ''), 'E6_finest_1440p': ('painted', 2560, 0.8, 7, '')}

if __name__ == '__main__':
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    jobs = []
    for k, (src, w, s, seed, extra) in JOBS.items():
        f = '%s/in_%s_%d.png' % (out, src, w)
        Image.open(SRC[src]).convert('RGB').resize((w, w * 3 // 5), Image.LANCZOS).save(f)
        jobs.append({'image': f, 'out': '%s/raw_%s.png' % (out, k), 'seed': seed, 'prompt': LOOK + SCENE + '.' + POD + extra, 'strength': s, 'exact': True})
    json.dump(jobs, open(out + '/jobs.json', 'w'), indent=1)
    print(len(jobs))
