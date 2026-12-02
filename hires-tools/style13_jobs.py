"""One pixel-art-xl batch for everything in room 1 in "style 13": in-place hatch/item tiles matching the
pxl065 background run, and Roger (views 0 and 11) on green.  usage: style13_jobs.py SCRATCH"""
import glob
import json
import os
import sys

S = sys.argv[1]
work = os.path.join(S, 'room2_hd')
layout = json.load(open(os.path.join(work, 'layout.json')))
bg_spec = json.load(open(os.path.join(S, 'variants', 'batch_pixelartxl.json')))
bg_prompt = [j for j in bg_spec['jobs'] if j['denoise'] == 0.65][0]['prompt']

jobs = []
for name, info in layout.items():
    if name == 'bg':
        continue
    for tx, ty in info['tiles']:
        jobs.append({'image': os.path.join(work, 'inputs', '%s_t%d%d.png' % (name, tx, ty)),
                     'out': os.path.join(S, 'variants', 'pxl065', '%s_t%d%d.png' % (name, tx, ty)),
                     'prompt': bg_prompt, 'denoise': 0.65, 'seed': 777 + tx + 2 * ty})

char = ('pixel art, full body character of a young man, space janitor, light grey jumpsuit with magenta sleeves, '
        'short brown hair, black boots, retro adventure game character sprite, crisp pixels, '
        'isolated on a plain flat green background')
char_neg = ('blurry, jpeg artifacts, extra limbs, extra fingers, deformed, text, watermark, frame, '
            'shadow on background, scenery, gradient background, photo, 3d render')
poses = {
    0: {0: 'side view facing right, walking', 1: 'side view facing left, walking',
        2: 'front view facing the viewer, walking towards the viewer', 3: 'back view facing away, walking away'},
    11: {0: 'front view, crouching low with knees bent and arms out, waking up and stretching',
         1: 'front view, crouching with knees bent and arms out, looking around',
         2: 'front view, getting up from a crouch'},
}
for view, sd_in in ((0, 'sd_in_all'), (11, 'sd_in_v11')):
    for f in sorted(glob.glob(os.path.join(S, sd_in, 'loop_*_cel_*.png'))):
        name = os.path.splitext(os.path.basename(f))[0]
        loop = int(name.split('_')[1])
        jobs.append({'image': f, 'out': os.path.join(S, 'sd13_v%d' % view, name + '.png'),
                     'prompt': char + ', ' + poses[view][loop], 'neg': char_neg, 'denoise': 0.6, 'seed': 4242})

spec = {'neg': bg_spec['neg'], 'denoise': 0.65, 'seed': 777, 'cfg': 5.0, 'steps': 30,
        'loras': [['pixel-art-xl.safetensors', 1.0]], 'jobs': jobs}
json.dump(spec, open(os.path.join(S, 'batch_style13.json'), 'w'), indent=1)
print(len(jobs), 'jobs')
