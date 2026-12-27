"""The scow's painted rooms redrawn clean (no brush strokes) in their own colours: style A of klein_styles.py + keep_colours.py.

usage: klein_clean.py prep OUTDIR [TAG] [PIC...]    inputs from the chosen paintings, OUTDIR/jobs_TAG.json (then klein_run.py)
       klein_clean.py tone OUTDIR TAG PIC...        OUTDIR/PIC_TAGt.png: the redraw in the painting's colours
"""
import json
import os
import subprocess
import sys

from PIL import Image

from klein_styles import KEEP, STYLES

SQ3 = 'D:/development/sq3/'
RAW = {p: SQ3 + 'results/klein-scow/raw/pic_%03d_%s.png' % (p, t) for p, t in
       {3: 'b', 4: 'e', 5: 'a', 6: 'd', 7: 'a', 8: 'a', 9: 'c', 10: 'c', 11: 'b', 12: 'c', 13: 'e', 14: 'a', 15: 'a', 20: 'c'}.items()}
RAW[2] = SQ3 + 'results/klein-1440/raw/whole_4242.png'

if __name__ == '__main__':
    what, out = sys.argv[1:3]
    tag = sys.argv[3] if len(sys.argv) > 3 else 'A'
    pics = [int(p) for p in sys.argv[4:]] or sorted(RAW)
    os.makedirs(out, exist_ok=True)
    if what == 'prep':
        jobs = []
        for p in pics:
            f = '%s/%d_now.png' % (out, p)
            Image.open(RAW[p]).convert('RGB').resize((1280, 768), Image.LANCZOS).save(f)
            jobs.append({'image': f, 'out': '%s/%d_%s.png' % (out, p, tag), 'seed': 4242 + 77 * (ord(tag[0]) - 65),
                         'prompt': STYLES['A'][1] + KEEP, 'strength': 0.0, 'exact': True})
        json.dump(jobs, open('%s/jobs_%s.json' % (out, tag), 'w'), indent=1)
        print(len(jobs), 'jobs')
    else:
        for p in pics:
            subprocess.run([sys.executable, SQ3 + 'hires-tools/keep_colours.py', '%s/%d_%s.png' % (out, p, tag),
                            '%s/%d_now.png' % (out, p), '%s/%d_%st.png' % (out, p, tag)], check=True)
