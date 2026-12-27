"""Roger between cartoon and realism: inked, simply painted, pixelated, as the rooms are. Run with Fooocus's python (cv2).

usage: roger_mid.py OUT_PREFIX NAME=side.png,front.png,head[,caption] ...      head: 1 keeps the head, .86 makes it smaller"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[1:]
sys.argv = ['x', 'results/roger-real', args[0]]
src = open(HERE + '/roger_looks_sheet.py', encoding='utf-8').read()
exec(src[:src.index('pics = {')])
import cv2

TALL = 268


def small_head(im, k):
    if k >= 1:
        return im
    a = np.asarray(im)
    m = a[..., 3] > 128
    h = im.height
    w = ndimage.uniform_filter1d(m.sum(1).astype(float), 5)
    neck = int(h * .17) + int(np.argmin(w[int(h * .17):int(h * .30)]))
    cx = np.nonzero(m[neck])[0].mean()
    head = im.crop((0, 0, im.width, neck + 6))
    hs = head.resize((round(im.width * k), round(head.height * k)), Image.LANCZOS)
    body = im.crop((0, neck - 6, im.width, h)).resize((im.width, h - hs.height + 10), Image.LANCZOS)
    out = Image.new('RGBA', im.size)
    out.alpha_composite(body, (0, h - body.height))
    out.alpha_composite(hs, (max(0, round(cx - cx * k)), 0))
    return out


def inked(im, dot, colours):
    """Painted in few shades with dark lines, one pixel a dot."""
    h = round(TALL / dot)
    p = np.asarray(im).astype(np.uint8)
    rgb = p[..., :3].copy()
    rgb[p[..., 3] < 90] = (90, 90, 95)
    for _ in range(5):                       # cloth texture goes, edges and folds stay
        rgb = cv2.bilateralFilter(rgb, 9, 26, 9)
    al = p[..., 3:].astype(np.float32) / 255
    pre = Image.fromarray(np.dstack([rgb * al, p[..., 3:]]).clip(0, 255).astype(np.uint8))
    s = np.asarray(pre.resize((max(1, round(im.width * h / im.height)), h), Image.BOX)).astype(np.float32)
    a = s[..., 3] / 255
    c = s[..., :3] / np.maximum(a, 1e-2)[..., None]
    solid = a > 0.5
    n = np.maximum(ndimage.gaussian_filter(solid.astype(np.float32), 1.2), .05)
    f = np.dstack([ndimage.gaussian_filter(c[..., k] * solid, 1.2) / n for k in range(3)])
    lum, soft = c.mean(-1), f.mean(-1)
    c = c * np.where(lum < soft - 9, 0.72, 1.04)[..., None]                # dark lines darker: the ink
    # the rooms' colours: muted, cool shadows
    grey = c.mean(-1, keepdims=True)
    c = grey + (c - grey) * np.where((c[..., 0] + c[..., 2] - 2 * c[..., 1]) > 45, 0.72, 0.95)[..., None]
    t = (grey / 150).clip(0, 1)
    c = c * (0.86 + 0.10 * t) * (np.array((0.88, 0.95, 1.08)) * (1 - t) + np.array((0.98, 0.99, 1.0)) * t)
    pad = np.pad(solid, 1)
    inner = pad[:-2, 1:-1] & pad[2:, 1:-1] & pad[1:-1, :-2] & pad[1:-1, 2:]
    edge = solid & ~inner
    c[edge] = c[edge] * 0.2 + np.array((9, 11, 18)) * 0.8
    flat = Image.fromarray(c[solid].clip(0, 255).astype(np.uint8)[None])
    q = np.asarray(flat.quantize(colours, Image.Quantize.MAXCOVERAGE, kmeans=4, dither=Image.Dither.NONE).convert('RGB'))[0]
    out = np.zeros(solid.shape + (4,), np.uint8)
    out[solid, :3] = q
    out[solid, 3] = 255
    return Image.fromarray(out)


def up(im, k):
    return im.resize((im.width * k, im.height * k), Image.NEAREST)


items = []
for s in args[1:]:
    n, v = s.split('=', 1)
    side, front, head, cap = (v.split(',') + [''])[:4]
    figs = [small_head(cut(f), float(head)) for f in (side, front)]
    items.append((n, cap, {2: [inked(f, 2, 30) for f in figs], 3: [inked(f, 3, 26) for f in figs]}))
cols, cw, ch = 4, 640, 640
rows = (len(items) + 1) // 2
board = Image.new('RGB', (cols * cw, rows * ch), (14, 17, 23))
floor = ROOM.crop((900, 1130, 1380, 1400)).resize((cw - 8, ch - 60), Image.LANCZOS)
for i, (n, cap, pix) in enumerate(items):
    for j, k in enumerate((2, 3)):
        cell = floor.copy()
        for s, x in zip(pix[k], (180, 465)):
            stand(cell, up(s, k * 2), x, ch - 82, 110)
        x, y = (i % 2 * 2 + j) * cw, i // 2 * ch
        board.paste(cell, (x + 4, y + 50))
        t = ImageDraw.Draw(board)
        t.text((x + 12, y + 26), '%s-%d' % (n, k), font=ImageFont.truetype(FONT, 34), fill=(255, 196, 92), anchor='lm')
        t.text((x + 130, y + 27), cap, font=ImageFont.truetype(FONT, 24), fill=(210, 208, 198), anchor='lm')
board.save(prefix + '_large.png')
scene = ROOM.copy()
for r, k in enumerate((2, 3)):
    for i, (n, _, pix) in enumerate(items[:8]):
        x, y = 660 + i * 178, (1190, 1500)[r]
        stand(scene, up(pix[k][(i + r) % 2], k), x, y, 62)
        ImageDraw.Draw(scene).text((x, y + 26), '%s-%d' % (n, k), font=ImageFont.truetype(FONT, 28), fill=(255, 196, 92), anchor='mm', stroke_width=3, stroke_fill=(0, 0, 0))
scene.save(prefix + '_scene.png')
