"""usage: roger_rest_install.py BUILT [VIEW ...]    Copies finished cels to the Klein set; what was there goes to results/roger-rest/before (once).
Stops if a cel does not fit its original (size, spill)."""
import glob
import os
import re
import shutil
import sys

from PIL import Image

SET, OLD = 'hires-photo-sharp/klein', 'results/roger-rest/before'
only = {int(v) for v in sys.argv[2:]}
todo = []
for f in sorted(glob.glob(sys.argv[1] + '/view_*/loop_*.png')):
    v, l, c = map(int, re.search(r'view_(\d+).loop_(\d+)_cel_(\d+)', f).groups())
    if only and v not in only:
        continue
    n = 'view_%03d/loop_%02d_cel_%02d.png' % (v, l, c)
    a, b = Image.open(f).size, Image.open('dump/' + n).size
    dx, dy = a[0] - b[0] * 4, a[1] - b[1] * 4
    assert dx == dy and 0 <= dx <= 16 and dx % 2 == 0, (n, a, b)
    todo.append((f, n))
for f, n in todo:
    dst, old = '%s/%s' % (SET, n), '%s/%s' % (OLD, n)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    os.makedirs(os.path.dirname(old), exist_ok=True)
    if os.path.exists(dst) and not os.path.exists(old):
        shutil.copy(dst, old)
    if os.path.exists(dst[:-4] + '_2x.png'):
        shutil.move(dst[:-4] + '_2x.png', old[:-4] + '_2x.png')
    shutil.copy(f, dst)
print(len(todo), 'cels in', len({n[:8] for _, n in todo}), 'views')
