"""Put smoothed paintings (smooth_big.py, 2560x1600) in the Klein set. usage: smooth_install.py ROOM [ROOM ...]"""
import sys

import numpy as np
from PIL import Image

for r in map(int, sys.argv[1:]):
    im = Image.open('results/klein-smooth/rooms/pic_%03d.png' % r).convert('RGB')
    was = Image.open('results/klein-painted-final/pic_%03d_2x.png' % r).convert('RGB')
    assert im.size == was.size == (2560, 1600)
    d = np.abs(np.asarray(im.resize((320, 200), Image.BOX)).astype(int) - np.asarray(was.resize((320, 200), Image.BOX))).mean()
    assert d < 6, (r, d)      # the same picture, only smoother
    im.save('hires-photo-sharp/klein/pic_%03d_2x.png' % r)
    im.resize((1280, 800), Image.BOX).save('hires-photo-sharp/klein/pic_%03d.png' % r)
    print(r, 'in, difference %.1f' % d)
