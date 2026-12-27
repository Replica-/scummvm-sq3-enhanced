"""The room at twice the pixel detail: jobs to repaint the smoothed scene, whole and in four overlapping tiles.

usage: klein_fine.py SMOOTH.png OUTDIR      (then klein_run.py OUTDIR/jobs.json)
"""
import json
import sys
from PIL import Image
sys.path.insert(0, 'D:/development/sq3/hires-tools')
from klein_prep import ROOM

ONE = ROOM.replace('detailed 16-bit VGA pixel art', 'finely detailed high resolution pixel art with small pixels')
assert ONE != ROOM
src, out = sys.argv[1:3]
im = Image.open(src).convert('RGB')
assert im.size == (1280, 768)
im.save(out + '/in/whole.png')
jobs = []
for n, strength, seed in (('w8', 0.8, 4242), ('w5', 0.5, 4242), ('w3', 0.3, 77)):
    jobs.append({'image': out + '/in/whole.png', 'out': out + '/raw/%s.png' % n, 'seed': seed,
                 'prompt': ONE, 'strength': strength, 'exact': True})
json.dump(jobs, open(out + '/jobs.json', 'w'), indent=1)
