"""Write the SDXL job list for every frame of one view."""
import glob
import json
import os
import sys

sd_in, out_dir, jobs_path = sys.argv[1:4]
base = ('full body character of a young man, space janitor, light grey jumpsuit with magenta sleeves, '
        'short brown hair, black boots, hand-painted 2D point-and-click adventure game character art, '
        'clean shapes, crisp outlines, soft cel shading, isolated on a plain flat green background')
facing = {0: 'side view facing right, walking', 1: 'side view facing left, walking',
          2: 'front view facing the viewer, walking towards the viewer', 3: 'back view facing away from the viewer, walking away'}
jobs = []
for f in sorted(glob.glob(os.path.join(sd_in, 'loop_*_cel_*.png'))):
    name = os.path.splitext(os.path.basename(f))[0]
    loop = int(name.split('_')[1])
    jobs.append({'image': f, 'out': os.path.join(out_dir, name + '.png'),
                 'prompt': base + ', ' + facing.get(loop, 'standing')})
json.dump({'neg': 'pixelated, pixel art, blocky, jpeg artifacts, blurry, extra limbs, extra fingers, deformed, '
                  'text, watermark, frame, shadow on background, scenery, gradient background, photo, 3d render',
           'denoise': 0.5, 'seed': 4242, 'cfg': 5.0, 'steps': 30, 'jobs': jobs},
          open(jobs_path, 'w'), indent=1)
print(len(jobs), 'jobs')
