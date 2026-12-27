"""Roger's close-up head in his ship (view 31, loops 1 and 2) from a klein render on plain grey (run after klein_objects.py 31).
usage: klein_head.py RENDER DST_VIEW_DIR      the render is 2x the art, with the 380x344 cel 20 pixels in, at the bottom"""
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

im = Image.open(sys.argv[1]).convert('RGB')
W, H = im.size
im = im.crop((40, H - 688, 40 + 760, H))
# the grey round the head, joined to the border: filled in from the top and both sides
flat = im.filter(ImageFilter.MedianFilter(3))
grey = np.asarray(flat).astype(int)
back = (abs(grey - np.median(grey[:30], axis=(0, 1))).max(-1) < 26).astype(np.uint8) * 255
back[0] = 255
back[:, 0] = np.where(np.arange(688) < 400, 255, back[:, 0])
back[:, -1] = np.where(np.arange(688) < 400, 255, back[:, -1])
m = Image.fromarray(back).copy()  # (a view of the array could not be drawn on)
for spot in ((0, 0), (759, 0), (0, 687), (759, 687)):
    if m.getpixel(spot) == 255:
        ImageDraw.floodfill(m, spot, 128)
solid = Image.fromarray(((np.asarray(m) != 128) * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1))
a = np.dstack([np.asarray(im).astype(float) * 0.82, np.asarray(solid).astype(float)])
al = a[..., 3:] / 255
p = np.dstack([a[..., :3] * al, al]).reshape(344, 2, 380, 2, 4).mean((1, 3))
p[..., :3] /= np.maximum(p[..., 3:], 1e-3)
p[..., 3] *= 255
out = Image.fromarray(p.clip(0, 255).round().astype(np.uint8))
out.save(sys.argv[2] + '/loop_01_cel_00.png')
out.transpose(Image.FLIP_LEFT_RIGHT).save(sys.argv[2] + '/loop_02_cel_00.png')
print('done')
