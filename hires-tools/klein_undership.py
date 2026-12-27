"""Room 2: under the pod the floor carries on, its plates in deep shadow. The repaint had made the black there a solid box
with struts; it is taken out and the painting's own floor from in front of the ship, mirrored, is laid in its place.

usage: klein_undership.py PIC_002_2X.png OUT_2X.png      (2560x1600; the painting as first installed, not its own output)
Places are in the picture's own pixels.
"""
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

X, Y, W, H = 700, 820, 1200, 450
MIRROR, DOWN = 2260, 240        # the floor at (x, y) under the ship is the floor at (MIRROR - x, y + DOWN)


def mask(draw, soft):
    m = Image.new('L', (W * 2, H * 2), 0)
    draw(ImageDraw.Draw(m))
    m = m.resize((W, H), Image.BOX).filter(ImageFilter.GaussianBlur(soft))
    return np.asarray(m).astype(np.float32)[..., None] / 255


def poly(pts, soft):
    return mask(lambda d: d.polygon([((x - X) * 2, (y - Y) * 2) for x, y in pts], fill=255), soft)


pic = Image.open(sys.argv[1]).convert('RGB')
assert pic.size == (2560, 1600)
full = np.asarray(pic).astype(np.float32)
a = full[Y:Y + H, X:X + W]
yy, xx = np.mgrid[Y:Y + H, X:X + W]

AREA = [(796, 1100), (835, 1110), (1016, 1058), (1026, 1040), (1040, 1018), (1056, 1032), (1085, 1034), (1272, 990), (1298, 936),
              (1312, 974), (1330, 974), (1462, 937), (1476, 1000), (1498, 1085), (1380, 1040), (1370, 1064), (1300, 1088), (1244, 1122),
              (1192, 1164), (1130, 1150), (1098, 1172), (1000, 1184), (930, 1196), (900, 1206), (868, 1218), (846, 1218)]
front = 1210 - (xx - 850) * 0.238       # the front of the shadow
# crisp against the ship and the blue plate, melting into the floor's own shadow at the front
melt = np.maximum(np.clip((yy - front + 75) / 30, 0, 1), np.clip((yy - 1112) / 15, 0, 1) * (xx < 880)) * np.clip((1350 - xx) / 20, 0, 1)
under = poly(AREA, 1.5) * (1 - melt[..., None]) + poly(AREA, 6) * melt[..., None]
cable = mask(lambda d: d.line([((x - X) * 2, (y - Y) * 2) for x, y in ((1326, 968), (1350, 984), (1385, 1001), (1420, 1006), (1480, 1002))],
                              fill=255, width=30, joint='curve'), 1)
under = under * (1 - cable)

floor = full[np.clip(yy + DOWN, 0, 1599), MIRROR - xx].mean(-1, keepdims=True) * np.array((.80, 1., 1.27), np.float32)
# deepest against the hull, a little light left at the front
d = np.clip((front - yy) / 130, 0, 1)[..., None]
floor = floor * (0.185 * (1 - d) + 0.085 * d)

# the ship's shadow on the floor in front: deep at the ship, gone some way out
near = poly([(806, 1130), (850, 1222), (1100, 1172), (1220, 1150), (1340, 1112), (1368, 1052), (1260, 1082), (1100, 1140)], 9)
wide = poly([(800, 1130), (865, 1245), (1120, 1212), (1260, 1192), (1340, 1150), (1370, 1052), (1260, 1082), (1100, 1140)], 24)
blue = np.clip((a[..., 2:] - a[..., :1] - 45) / 30, 0, 1)      # the blue plate standing in front is not in it
out = a * (1 - (1 - blue) * np.maximum(near * 0.62, wide * 0.42))
out = out * (1 - under) + floor * under
pic.paste(Image.fromarray(out.clip(0, 255).round().astype(np.uint8)), (X, Y))
pic.save(sys.argv[2])
