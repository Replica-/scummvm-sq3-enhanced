"""SDXL jobs for view 11 (Roger climbing out of the pod), isolated on green like view 0."""
import glob
import json
import os
import sys

sd_in, out_dir, jobs_path = sys.argv[1:4]
base = ('full body character of a young man, space janitor, light grey jumpsuit with magenta sleeves, '
        'short brown hair, black boots, hand-painted 2D point-and-click adventure game character art, '
        'clean shapes, crisp outlines, soft cel shading, isolated on a plain flat green background')
pose = {0: 'front view facing the viewer, crouching low with knees bent and arms out, waking up and stretching',
        1: 'front view facing the viewer, crouching with knees bent and arms out, looking around',
        2: 'front view facing the viewer, getting up from a crouch'}
jobs = []
for f in sorted(glob.glob(os.path.join(sd_in, 'loop_*_cel_*.png'))):
    name = os.path.splitext(os.path.basename(f))[0]
    loop = int(name.split('_')[1])
    jobs.append({'image': f, 'out': os.path.join(out_dir, name + '.png'), 'prompt': base + ', ' + pose[loop]})
json.dump({'neg': 'pixelated, pixel art, blocky, jpeg artifacts, blurry, extra limbs, extra fingers, deformed, '
                  'text, watermark, frame, shadow on background, scenery, gradient background, photo, 3d render',
           'denoise': 0.5, 'seed': 4242, 'cfg': 5.0, 'steps': 30, 'jobs': jobs}, open(jobs_path, 'w'), indent=1)
print(len(jobs), 'jobs')
