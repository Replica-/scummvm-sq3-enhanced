"""The looks of roger_looks.py on boards: each side and front, large, on a piece of the first scene; and all at game size in it.

usage: roger_looks_sheet.py DIR OUT_PREFIX NAME[=caption] ..."""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy import ndimage

d, prefix = sys.argv[1:3]
names = [(a.split('=') + [''])[:2] for a in sys.argv[3:]]
FONT = 'D:/development/sq3/hires-photo-sharp/ui/text.ttf'
ROOM = Image.open('hires-photo-sharp/klein/pic_002_2x.png').convert('RGB')


def cut(path):
    """GrabCut from the guide's own outline: grey cloth in green light is too near the backdrop for a plain key."""
    import cv2
    a = np.asarray(Image.open(path).convert('RGB'))
    f = path[-7:-4]
    big = os.path.basename(path)[:3] in ('R09', 'R10', 'P09', 'P10')
    g = '%s/guide%s_%s.png' % (d, 'big' if big else '', f)
    if not os.path.basename(path)[0] in "RPXT":
        g = ""
    if not os.path.exists(g):
        g = 'results/klein-ink/walk/in_%s.png' % f
    s = np.asarray(Image.open(g).convert('RGB').resize((a.shape[1], a.shape[0]))).astype(int)
    body = ndimage.binary_fill_holes(np.abs(s - np.array((0, 177, 64))).max(-1) > 60)
    m = np.full(a.shape[:2], cv2.GC_BGD, np.uint8)
    m[ndimage.binary_dilation(body, iterations=34)] = cv2.GC_PR_BGD
    low = np.nonzero(body.any(1))[0].max() - 160                 # a boot may be painted lower than the guide's
    legs = ndimage.binary_dilation(body[low:low + 160].any(0), iterations=30)
    m[low:low + 290, legs] = cv2.GC_PR_BGD
    dark = a.max(-1) < 75
    dark[:low] = False
    m[dark & (m == cv2.GC_PR_BGD)] = cv2.GC_PR_FGD
    m[ndimage.binary_dilation(body, iterations=4)] = cv2.GC_PR_FGD
    m[ndimage.binary_erosion(body, iterations=24)] = cv2.GC_FGD
    lab = cv2.cvtColor(a, cv2.COLOR_RGB2LAB)
    out = np.concatenate([lab[:50].reshape(-1, 3), lab[-30:].reshape(-1, 3)]).astype(np.float32)
    ab = np.median(out, axis=0)[1:]
    v = lab[..., 1:].astype(np.float32) - 128
    b = ab - 128
    along = (v @ b) / (b @ b)                                    # 1: as green as the backdrop, 0: no green
    aside = np.abs(v @ np.array((-b[1], b[0]))) / np.linalg.norm(b)
    m[(along > 0.8) & (aside < 9)] = cv2.GC_BGD                  # also in the gaps between arm and body
    look = np.dstack([lab[..., 0] // 3, lab[..., 1], lab[..., 2]])           # lightness counts less: shadows on the backdrop
    cv2.grabCut(look, m, None, np.zeros((1, 65)), np.zeros((1, 65)), 6, cv2.GC_INIT_WITH_MASK)
    keep = (m == cv2.GC_FGD) | (m == cv2.GC_PR_FGD)
    keep = ndimage.binary_opening(keep, iterations=2)
    lb, n = ndimage.label(keep)
    keep = lb == 1 + np.argmax(ndimage.sum(np.ones(lb.shape), lb, range(1, n + 1)))
    hl, n = ndimage.label(~keep)
    for k in range(1, n + 1):
        if along[hl == k].mean() < 0.5:
            keep |= hl == k
    keep &= ~((along > 0.7) & (aside < 12))
    al = ndimage.gaussian_filter(ndimage.binary_erosion(keep, iterations=2).astype(np.float32), 1.2)
    a = a.astype(np.float32)
    rim = ndimage.gaussian_filter((~keep).astype(np.float32), 5)[..., None].clip(0, .5) * 2           # green light on the rim only
    a[..., 1] = np.minimum(a[..., 1], np.maximum(a[..., 0], a[..., 2]) + 2)
    calm = a.copy()
    calm[..., 1] = np.minimum(a[..., 1], (a[..., 0] + a[..., 2]) / 2 + 3)
    a = a * (1 - rim) + calm * rim
    im = Image.fromarray(np.dstack([a, al * 255]).clip(0, 255).astype(np.uint8))
    return im.crop(im.getchannel('A').point(lambda v: 255 * (v > 90)).getbbox())


def fit(im, h):
    p = np.asarray(im).astype(np.float32)
    p[..., :3] *= p[..., 3:] / 255
    s = Image.fromarray(p.clip(0, 255).astype(np.uint8)).resize((max(1, round(im.width * h / im.height)), h), Image.LANCZOS)
    q = np.asarray(s).astype(np.float32)
    q[..., :3] /= np.maximum(q[..., 3:] / 255, 1e-2)
    return Image.fromarray(q.clip(0, 255).astype(np.uint8))


def stand(im, s, x, y, w):
    sh = Image.new('L', im.size, 0)
    ImageDraw.Draw(sh).ellipse([x - w, y - w // 5, x + w, y + w // 6], fill=135)
    im.paste((8, 10, 16), (0, 0), sh.filter(ImageFilter.GaussianBlur(w // 9)))
    im.paste(s, (x - s.width // 2, y - s.height), s)


pics = {n: (cut('%s/%s_0_2.png' % (d, n)), cut('%s/%s_2_0.png' % (d, n))) for n, _ in names}
cols, cw, ch = 4, 640, 720
rows = (len(names) + cols - 1) // cols
board = Image.new('RGB', (cols * cw, rows * ch), (14, 17, 23))
floor = ROOM.crop((900, 1130, 1380, 1400)).resize((cw - 8, ch - 78), Image.LANCZOS).filter(ImageFilter.GaussianBlur(5))
floor = Image.eval(floor, lambda v: int(v * 0.75))
for i, (n, cap) in enumerate(names):
    cell = floor.copy()
    for s, x in zip(pics[n], (185, 465)):
        stand(cell, fit(s, 570), x, 615, 120)
    x, y = i % cols * cw, i // cols * ch
    board.paste(cell, (x + 4, y + 70))
    t = ImageDraw.Draw(board)
    t.text((x + 14, y + 34), n, font=ImageFont.truetype(FONT, 40), fill=(255, 196, 92), anchor='lm')
    t.text((x + 112, y + 36), cap, font=ImageFont.truetype(FONT, 27), fill=(226, 224, 212), anchor='lm')
board.save(prefix + '_large.png')

scene = ROOM.copy()
SPOTS = [(x, y) for y, xs in ((1245, range(880, 1560, 170)), (1420, range(850, 1560, 170))) for x in xs]
t = ImageDraw.Draw(scene)
for i, (n, _) in enumerate(names[:12]):
    r, c = divmod(i, 6)
    x, y = 690 + c * 235, (1190, 1500)[r]
    stand(scene, fit(pics[n][i % 2], 264), x, y, 62)
    ImageDraw.Draw(scene).text((x, y + 26), n, font=ImageFont.truetype(FONT, 28), fill=(255, 196, 92), anchor='mm', stroke_width=3, stroke_fill=(0, 0, 0))
scene.save(prefix + '_scene.png')
