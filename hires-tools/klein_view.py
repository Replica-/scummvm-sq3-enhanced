"""Blonde Roger canvases and klein jobs for one more view (uses work-hair's cleaned sources).

usage: klein_view.py OUTDIR VIEW    -> OUTDIR/in/view_NNN/*.png, OUTDIR/jobs_NNN.json
Cels with identical pictures are rendered once ("same" in OUTDIR/same_NNN.json).
"""
import hashlib
import json
import os
import sys

from PIL import Image, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import klein_prep as kp
import roger_redraw as rr

WIDE = 'seen from the front, standing with his legs spread wide apart, keeping his balance'
BENT = 'seen from the front, legs spread wide apart, bending forward with his head down, the top of his hair showing'
POSE = {11: {'loop_00_cel_02': BENT.replace('the top of his hair showing', 'looking down'), 'loop_00_cel_03': BENT,
             'loop_00_cel_04': BENT, 'loop_00_cel_05': BENT, 'loop_02_cel_00': 'seen from the front, squatting down low',
             'loop_02_cel_03': 'seen from the front, squatting down low'}}
RIGHT, LEFT = ', his head turned to the right', ', his head turned to the left'
for _c, _t in ((1, RIGHT), (2, RIGHT), (3, RIGHT), (4, RIGHT), (8, LEFT), (9, LEFT), (10, LEFT)):
    POSE[11]['loop_01_cel_%02d' % _c] = WIDE + _t


def main():
    out, view = os.path.abspath(sys.argv[1]).replace('\\', '/'), int(sys.argv[2])
    d = 'view_%03d' % view
    os.makedirs('%s/in/%s' % (out, d), exist_ok=True)
    place = json.load(open(kp.SQ3 + 'work-hair/in/%s/placement.json' % d))
    jobs, seen, same = [], {}, {}
    for n, p in sorted(place.items()):
        src = Image.open(kp.SQ3 + 'work-hair/src/%s/%s.png' % (d, n)).convert('RGBA')
        h = hashlib.md5(repr(src.size).encode() + src.tobytes()).hexdigest()
        if h in seen:
            same[n] = seen[h]
            continue
        seen[h] = n
        s, key = p['scale'], rr.BLUE if p['key'] == 'blue' else rr.GREEN
        big = Image.new('RGBA', (p['w'] * s, p['h'] * s), key + (255,))
        big.alpha_composite(kp.blonde(src).resize(big.size, Image.NEAREST))
        canvas = Image.new('RGB', (p['cw'], p['ch']), key)
        canvas.paste(big.filter(ImageFilter.GaussianBlur(s * 0.35)).convert('RGB'), (p['x'], p['y']))
        f = '%s/in/%s/%s.png' % (out, d, n)
        canvas.save(f)
        prompt = kp.ROGER.format(f=POSE.get(view, {}).get(n, WIDE)).replace('flat green', 'flat ' + p['key'])
        jobs.append({'image': f, 'out': '%s/raw/%s/%s.png' % (out, d, n), 'prompt': prompt})
    json.dump(jobs, open('%s/jobs_%03d.json' % (out, view), 'w'), indent=1)
    json.dump(same, open('%s/same_%03d.json' % (out, view), 'w'), indent=1)
    print(len(jobs), 'jobs,', len(same), 'repeats')


if __name__ == '__main__':
    main()
