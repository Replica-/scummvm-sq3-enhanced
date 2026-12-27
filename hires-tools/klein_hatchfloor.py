"""The ship cabin's floor grating slid open (view 28 loop 0): cut from the cabin painting, over a dark hole with the wires.
usage: klein_hatchfloor.py KLEIN_SET SRC_SET      (run after klein_objects.py 28)"""
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

klein, src = sys.argv[1:3]
im = Image.open(klein + '/pic_014_2x.png').convert('RGB').resize((1280, 800), Image.LANCZOS)
X, Y, W, H, M = 224, 720, 312, 80, 16  # the cel's place on the picture, and its margin
grate = [(X + x, Y + y) for x, y in ((54, -2), (182, -2), (133, 82), (-21, 82))]
SHIFT = 165


def mask(points, dx=0):
    m = Image.new('L', (1280 * 4, 800 * 4), 0)
    ImageDraw.Draw(m).polygon([((x + dx) * 4, y * 4) for x, y in points], fill=255)
    return m.resize((1280, 800), Image.BOX)


out = im.copy()
out.paste((9, 10, 13), (0, 0), mask(grate))
cel = np.asarray(Image.open(src + '/view_028/loop_00_cel_00.png').convert('RGB')).astype(int)[M:M + H, M:M + W]
r, g, b = cel[..., 0], cel[..., 1], cel[..., 2]
for wire, tone in (((r > 110) & (r > b * 1.8) & (r > g * 1.3), (168, 58, 38)), ((g > 90) & (g > r * 1.6) & (g > b * 1.6), (84, 146, 62))):
    wire[:, 150:] = False  # (the gold rim further right is the grating's edge)
    m = Image.new('L', (1280, 800), 0)
    m.paste(Image.fromarray((wire * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8)), (X, Y))
    inside = np.minimum(np.asarray(m), np.asarray(mask(grate)))
    out.paste(tone, (0, 0), Image.fromarray(inside))
moved = Image.new('RGB', im.size)
moved.paste(im, (SHIFT, 0))
edge = [(x + dx, y) for (x, y), dx in zip(grate, (-4, 3, 3, -4))]
out.paste((8, 9, 11), (0, 0), mask(edge, SHIFT))
out.paste(moved, (0, 0), mask(grate, SHIFT))
res = Image.new('RGBA', (W + 2 * M, H + 2 * M))
res.paste(out.crop((X, Y, X + W, Y + H)), (M, M))
res.save(klein + '/view_028/loop_00_cel_00.png')
