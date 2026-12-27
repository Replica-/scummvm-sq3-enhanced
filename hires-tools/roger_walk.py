"""A whole walk (view 0) as inked pixel art at the 4x size, from painted canvases. Run with Fooocus's python (cv2).

usage: roger_walk.py SRC_PATTERN HEAD DST SHARE [SLIM]     SRC_PATTERN: .../raw_%d_%d.png (832x1216, the cel centred at 8x)
HEAD: size of the head (.86); SHARE: 1 gives all frames of a direction one head (painted ones differ a little).
SLIM: width of the body (.88), 1 at the neck, half of it back at the boots so the stride stays. Tops, feet and the bob of the walk stay those of the present cels; all frames share one palette."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
pattern, HEAD, dst, share = sys.argv[1], float(sys.argv[2]), sys.argv[3], sys.argv[4] == '1'
SLIM = float(sys.argv[5]) if len(sys.argv) > 5 else 1.0
sys.argv = ['x', 'results/roger-real', 'x']
src = open(HERE + '/roger_looks_sheet.py', encoding='utf-8').read()
src = src[:src.index('pics = {')].replace("return im.crop(im.getchannel('A')", "return im if WHOLE else im.crop(im.getchannel('A')")
WHOLE = True
exec(src)
import cv2

OLD = 'results/klein-ink/before/view_000/loop_%02d_cel_%02d.png'
G, K, W, H = 4, 8, 832, 1216
FRAMES = [(0, c) for c in range(8)] + [(l, c) for l in (2, 3) for c in range(6)]
BEST = {0: 2, 2: 0, 3: 1}                       # whose head the others get


def box(m):
    ys, xs = np.nonzero(m)
    return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1


def plain(path):
    """The pixel art canvases: a flat key."""
    a = np.asarray(Image.open(path).convert('RGB')).astype(np.float32)
    m = np.abs(a - np.array((0, 177, 64))).max(-1) > 70
    a[..., 1] = np.minimum(a[..., 1], np.maximum(a[..., 0], a[..., 2]) + 4)
    return Image.fromarray(np.dstack([a, m * 255.]).astype(np.uint8))


figs = {}
for f in FRAMES:
    p = pattern % f
    figs[f] = np.asarray(plain(p) if '/in_' in p else cut(p)).astype(np.float32)

out = {}
for l in (0, 2, 3):
    fs = [f for f in FRAMES if f[0] == l]
    # the neck: narrowest row between chin and shoulders, the same distance below the top of the head in all frames
    offs, tops = [], {}
    for f in fs:
        m = figs[f][..., 3] > 128
        b = box(m)
        tops[f] = b[1]
        t = b[3] - b[1]
        w = ndimage.uniform_filter1d(m.sum(1).astype(float), 7)[b[1] + int(t * .17):b[1] + int(t * .29)]
        offs.append(int(t * .17) + int(np.argmin(w)))
    neck = int(np.median(offs))
    ref = (l, BEST[l])
    R = figs[ref]
    rt = tops[ref]
    rx = box(R[rt:rt + neck, :, 3] > 128)
    for f in fs:
        a = figs[f]
        top, m = tops[f], a[..., 3] > 128
        hx = box(m[top:top + neck])
        if share and f != ref:                  # place the shared head by the best fit of the brightness
            x0, x1 = rx[0] - 6, rx[2] + 6
            patch = (R[rt:rt + neck, x0:x1, :3] * R[rt:rt + neck, x0:x1, 3:] / 255).mean(-1)
            lum = (a[..., :3] * a[..., 3:] / 255).mean(-1)
            guess = hx[0] - 6
            best = min((np.abs(lum[top + dy:top + dy + neck, max(0, guess + dx):max(0, guess + dx) + x1 - x0][::4, ::4] - patch[::4, ::4]).mean(), dx, dy)
                       for dx in range(-20, 21, 2) for dy in range(-6, 7, 2))
            shift = guess + best[1] - x0
            dy = best[2]
            head = np.roll(R, (top + dy - rt, shift), (0, 1))
            htop, hc = top + dy, (rx[0] + rx[2]) / 2 + shift
            print(f, 'head moved', shift, top + dy - rt, 'fit %.1f' % best[0])
        else:
            head, htop, hc = a, top, (hx[0] + hx[2]) / 2
        feet = box(m)[3]
        pre = lambda v: Image.fromarray(np.dstack([v[..., :3] * v[..., 3:] / 255, v[..., 3]]).clip(0, 255).astype(np.uint8))
        nk = htop + neck
        ny = htop + round(neck * HEAD)
        k = (feet - nk) / (feet - ny)           # body: new rows ny..feet show nk..feet
        body = pre(a).transform((W, H), Image.AFFINE, (1, 0, 0, 0, k, feet - feet * k), Image.BICUBIC)
        bm = np.asarray(body).astype(np.float32)
        hm = np.asarray(pre(head).transform((W, H), Image.AFFINE, (1 / HEAD, 0, hc - hc / HEAD, 0, 1 / HEAD, htop - htop / HEAD), Image.BICUBIC)).astype(np.float32)
        if SLIM < 1:
            t = feet - ny
            s = np.interp(np.arange(H), [ny, ny + t * .07, ny + t * .72, feet], [1, SLIM, SLIM, (1 + SLIM) / 2]).astype(np.float32)
            xs = (np.arange(W, dtype=np.float32)[None] - hc) / s[:, None] + hc
            ys = np.repeat(np.arange(H, dtype=np.float32)[:, None], W, 1)
            bm = cv2.remap(bm, xs.astype(np.float32), ys, cv2.INTER_LINEAR)
        # head above the neck, body below, a short overlap
        rows = np.arange(H)[:, None, None]
        hm = hm * (rows < ny + 5)
        bm = bm * (rows >= ny - 3)
        out[f] = hm + bm * (1 - hm[..., 3:] / 255)

small = {}
for f in FRAMES:
    p = out[f]
    al = p[..., 3:] / 255
    rgb = np.where(al > .35, p[..., :3] / np.maximum(al, 1e-2), 92).clip(0, 255).astype(np.uint8)
    if '/in_' not in pattern:
        for _ in range(5):
            rgb = cv2.bilateralFilter(rgb, 9, 26, 9)
    cw, chh = Image.open(OLD % f).size
    x0, y0 = (W - cw * K) // 2 - G * K, (H - chh * K) // 2 - G * K
    pre = Image.fromarray(np.dstack([rgb * al, p[..., 3:]]).clip(0, 255).astype(np.uint8)).crop((x0, y0, x0 + (cw + 2 * G) * K, y0 + (chh + 2 * G) * K))
    s = np.asarray(pre.resize((cw + 2 * G, chh + 2 * G), Image.BOX)).astype(np.float32)
    a = s[..., 3] / 255
    c = s[..., :3] / np.maximum(a, 1e-2)[..., None]
    solid = a > 0.5
    lb, n = ndimage.label(solid, np.ones((3, 3)))
    solid = lb == 1 + np.argmax(ndimage.sum(solid, lb, range(1, n + 1)))
    n = np.maximum(ndimage.gaussian_filter(solid.astype(np.float32), 1.2), .05)
    soft = ndimage.gaussian_filter(c.mean(-1) * solid, 1.2) / n
    c = c * np.where(c.mean(-1) < soft - 9, 0.72, 1.04)[..., None]
    grey = c.mean(-1, keepdims=True)
    purple = (c[..., 0] + c[..., 2] - 2 * c[..., 1]) > 45
    c = grey + (c - grey) * np.where(purple, 0.66, 0.95)[..., None]
    t = (grey / 150).clip(0, 1)
    c = c * (0.86 + 0.10 * t) * (np.array((0.88, 0.95, 1.08)) * (1 - t) + np.array((0.98, 0.99, 1.0)) * t)
    pad = np.pad(solid, 1)
    inner = pad[:-2, 1:-1] & pad[2:, 1:-1] & pad[1:-1, :-2] & pad[1:-1, 2:]
    edge = solid & ~inner
    c[edge] = c[edge] * 0.2 + np.array((9, 11, 18)) * 0.8
    small[f] = (c.clip(0, 255).astype(np.uint8), solid)
every = np.concatenate([c[s] for c, s in small.values()])
pal = Image.fromarray(every[:len(every) // 256 * 256].reshape(-1, 256, 3)).quantize(36, Image.Quantize.MAXCOVERAGE, kmeans=4, dither=Image.Dither.NONE)
os.makedirs(dst, exist_ok=True)
for f, (c, s) in small.items():
    q = np.asarray(Image.fromarray(c).quantize(palette=pal, dither=Image.Dither.NONE).convert('RGB'))
    im = Image.fromarray(np.dstack([q * s[..., None], s * 255]).astype(np.uint8))
    im.save('%s/loop_%02d_cel_%02d.png' % ((dst,) + f))
    if f[0] == 0:
        im.transpose(Image.FLIP_LEFT_RIGHT).save('%s/loop_01_cel_%02d.png' % (dst, f[1]))
