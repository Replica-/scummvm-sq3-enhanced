"""Brown hair -> blonde on finished klein renders of Roger (a palette swap: light and dark stay where they are).

usage: klein_hairswap.py IN_DIR OUT_DIR      (raw loop_LL_cel_CC.png, view 0)
Hair = brown (little blue against its red), darker than skin, in the head's rows; the black ink stays black.
"""
import glob
import json
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

LUM = [0, 24, 50, 72, 110, 170]
RAMP = np.array([(70, 44, 18), (138, 92, 36), (206, 154, 66), (234, 192, 96), (250, 224, 150), (255, 240, 190)], float)


def swap(im, p):
    a = np.asarray(im).astype(np.float32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    hair = (r > 42) & (r < 178) & (r > g + 10) & (g >= b) & (b < r * 0.5) & (g < r * 0.8)
    rows = np.arange(a.shape[0]) / a.shape[0] * p['ch']
    hair &= (rows < p['y'] + p['scale'] * 9.5)[:, None]  # the head is the top 9 rows of the cel
    m = np.asarray(Image.fromarray(hair.astype(np.uint8) * 255).filter(ImageFilter.MedianFilter(5))) > 127
    # only the hair's solid mass: thin brown contours (ear, jaw, brow) keep their colour
    solid = Image.fromarray(m.astype(np.uint8) * 255).filter(ImageFilter.MinFilter(17)).filter(ImageFilter.MaxFilter(29))
    m &= np.asarray(solid) > 127
    lum = r * 0.299 + g * 0.587 + b * 0.114
    new = np.dstack([np.interp(lum, LUM, RAMP[:, c]) for c in range(3)])
    a = a.copy()
    a[m] = new[m]
    return Image.fromarray(a.clip(0, 255).astype(np.uint8)), m


if __name__ == '__main__':
    place = json.load(open('D:/development/sq3/work-hair/in/view_000/placement.json'))
    os.makedirs(sys.argv[2], exist_ok=True)
    for f in sorted(glob.glob(sys.argv[1] + '/loop_*.png')):
        n = os.path.basename(f)
        out, m = swap(Image.open(f).convert('RGB'), place[n[:-4]])
        out.save(sys.argv[2] + '/' + n)
        print(n, int(m.sum()), 'hair pixels')
