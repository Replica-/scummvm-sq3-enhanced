"""Klein renders -> true pixel sprites + comparison sheet.
usage: klein_sheet.py DIR PIXELS COLOURS     (PIXELS = art pixels per original game pixel, 2 or 4)
Writes DIR/px{PIXELS}/NAME.png (transparent) and DIR/sheet_px{PIXELS}.png: original | current HD | Klein."""
import glob, json, os, sys
import numpy as np
from PIL import Image, ImageDraw

SQ3 = 'D:/development/sq3/'
d, px, ncol = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
place = json.load(open(SQ3 + 'work-hair/in/view_000/placement.json'))
names = [os.path.splitext(os.path.basename(f))[0] for f in sorted(glob.glob(d + '/raw/loop_*.png'))]
os.makedirs('%s/px%d' % (d, px), exist_ok=True)
cut = {}
for n in names:
    p = place[n]
    im = Image.open('%s/raw/%s.png' % (d, n)).convert('RGB').resize((p['cw'], p['ch']), Image.LANCZOS)
    a = np.asarray(im).astype(np.float32)
    bg = np.median(np.concatenate([a[:20].reshape(-1, 3), a[-20:].reshape(-1, 3)]), 0)  # the green it really drew
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    key = (g - np.maximum(r, b)) / max(bg[1] - max(bg[0], bg[2]), 1)
    alpha = np.clip((0.6 - key) / 0.3, 0, 1)
    g = np.minimum(g, np.maximum(r, b) + 4)
    s = p['scale']
    box = (p['x'] - s, p['y'] - s, p['x'] + (p['w'] + 1) * s, p['y'] + (p['h'] + 1) * s)
    rgba = Image.fromarray(np.dstack([r * alpha, g * alpha, b * alpha, alpha * 255]).astype(np.uint8), 'RGBA')
    small = np.asarray(rgba.crop(box).resize(((p['w'] + 2) * px, (p['h'] + 2) * px), Image.BOX)).astype(np.float32)
    al = small[..., 3:] / 255
    rgb = np.where(al > 0, small[..., :3] / np.maximum(al, 1e-3), 0).clip(0, 255)
    cut[n] = (rgb.astype(np.uint8), al[..., 0] >= 0.5)
allpx = np.concatenate([rgb[m] for rgb, m in cut.values()])
pal = Image.fromarray(allpx[None], 'RGB').quantize(ncol, method=Image.Quantize.MEDIANCUT, kmeans=3)
H, gap, tiles = 640, 24, []
for n in names:
    rgb, m = cut[n]
    q = np.asarray(Image.fromarray(rgb, 'RGB').quantize(palette=pal, dither=Image.Dither.NONE).convert('RGB'))
    spr = Image.fromarray(np.dstack([q, m.astype(np.uint8) * 255]), 'RGBA')
    spr.save('%s/px%d/%s.png' % (d, px, n))
    p = place[n]
    orig = Image.open(SQ3 + 'work-hair/src/view_000/%s.png' % n).convert('RGBA')
    pad = Image.new('RGBA', (p['w'] + 2, p['h'] + 2))
    pad.paste(orig, (1, 1))
    hd = Image.open(SQ3 + 'hires-photo-sharp/view_000/%s.png' % n).convert('RGBA')
    k = H // pad.height
    size = (pad.width * k, pad.height * k)
    tiles.append([pad.resize(size, Image.NEAREST), hd.resize(size, Image.LANCZOS), spr.resize(size, Image.NEAREST)])
W = gap + sum(max(t.width for t in c) + gap for c in tiles)
rows = [max(c[r].height for c in tiles) for r in range(3)]
sheet = Image.new('RGBA', (W, sum(rows) + 4 * gap + 60), (58, 62, 70, 255))
dr = ImageDraw.Draw(sheet)
x = gap
for c in tiles:
    y = gap
    for r in range(3):
        sheet.alpha_composite(c[r], (x, y + 20 + rows[r] - c[r].height))
        y += rows[r] + gap + 20
    x += max(t.width for t in c) + gap
y = gap
for r, t in enumerate(('ORIGINAL', 'CURRENT HD (JUGGERNAUT)', 'KLEIN PIXEL ART, %dx, %d colours' % (px, ncol))):
    dr.text((gap, y), t, fill=(255, 255, 255), font_size=16)
    y += rows[r] + gap + 20
sheet.convert('RGB').save('%s/sheet_px%d.png' % (d, px))
print(sheet.size, len(names))
