"""Realistic Roger looks as pixel art in the painted rooms' colours. Run with Fooocus's python (cv2).

usage: roger_pixel.py DIR OUT_PREFIX NAME[=caption] ...     each at 2, 3 and 4 screen pixels a dot (2560x1600)"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
src = open(HERE + '/roger_looks_sheet.py', encoding='utf-8').read()
exec(src[:src.index('pics = {')])            # cut, fit, stand, ROOM, FONT, d, prefix, names

TALL = 268                                   # his height in the game at 2560x1600
SIZES = (2, 3, 4)


def pixels(im, dot, colours):
    """A cut-out figure as pixel art, still one pixel a dot."""
    h = round(TALL / dot)
    p = np.asarray(im).astype(np.float32)
    al = p[..., 3:] / 255
    pre = Image.fromarray(np.dstack([p[..., :3] * al, p[..., 3:]]).clip(0, 255).astype(np.uint8))
    s = np.asarray(pre.resize((max(1, round(im.width * h / im.height)), h), Image.BOX)).astype(np.float32)
    a = s[..., 3] / 255
    c = s[..., :3] / np.maximum(a, 1e-2)[..., None]
    solid = a > 0.5
    # a little local contrast: small faces go flat when averaged
    f = np.dstack([ndimage.gaussian_filter(c[..., k] * solid, 1.1) / np.maximum(ndimage.gaussian_filter(solid.astype(np.float32), 1.1), .05) for k in range(3)])
    c = c + (c - f) * 0.55
    # the rooms' light: cooler, a little darker, deeper shadows, less colour
    grey = c.mean(-1, keepdims=True)
    c = grey + (c - grey) * 0.86
    c = 255 * (c.clip(0, 255) / 255) ** 1.12 * np.array((0.93, 0.97, 1.03))
    # a darker edge in the cloth's own colour, as the rooms' lines, not a black cartoon line
    pad = np.pad(solid, 1)
    inner = pad[:-2, 1:-1] & pad[2:, 1:-1] & pad[1:-1, :-2] & pad[1:-1, 2:]
    c[solid & ~inner] = c[solid & ~inner] * 0.42 + np.array((6, 8, 14)) * 0.58
    flat = Image.fromarray(c[solid].clip(0, 255).astype(np.uint8)[None])
    q = np.asarray(flat.quantize(colours, Image.Quantize.MAXCOVERAGE, kmeans=3, dither=Image.Dither.NONE).convert('RGB'))[0]
    out = np.zeros(solid.shape + (4,), np.uint8)
    out[solid, :3] = q
    out[solid, 3] = 255
    return Image.fromarray(out)


def up(im, k):
    return im.resize((im.width * k, im.height * k), Image.NEAREST)


if __name__ == '__main__':
    art = {n: [cut('%s/%s_%s.png' % (d, n, f)) for f in ('0_2', '2_0')] for n, _ in names}
    pix = {(n, k): [pixels(p, k, 40 if k == 2 else 32) for p in art[n]] for n in art for k in SIZES}
    cw, ch, left = 760, 640, 40
    board = Image.new('RGB', (left + 3 * cw, 60 + ch * len(names)), (14, 17, 23))
    t = ImageDraw.Draw(board)
    floor = ROOM.crop((900, 1130, 1380, 1400)).resize((cw - 8, ch - 60), Image.LANCZOS)
    for j, k in enumerate(SIZES):
        t.text((left + j * cw + 12, 32), 'Size %d: %s' % (k, ('fine', 'medium', 'chunky')[j]), font=ImageFont.truetype(FONT, 32), fill=(226, 224, 212), anchor='lm')
    for i, (n, cap) in enumerate(names):
        for j, k in enumerate(SIZES):
            cell = floor.copy()
            z = {2: 4, 3: 6, 4: 8}[k] // 2
            for s, x in zip(pix[n, k], (200, 540)):
                stand(cell, up(s, k * 2), x, ch - 82, 110)
            x, y = left + j * cw, 60 + i * ch
            board.paste(cell, (x + 4, y + 50))
            ImageDraw.Draw(board).text((x + 12, y + 26), '%s-%d' % (n, k), font=ImageFont.truetype(FONT, 34), fill=(255, 196, 92), anchor='lm')
            ImageDraw.Draw(board).text((x + 140, y + 27), cap, font=ImageFont.truetype(FONT, 24), fill=(200, 198, 188), anchor='lm')
    board.save(prefix + '_large.png')
    scene = ROOM.copy()
    for r, k in enumerate(SIZES[:2]):
        for i, (n, _) in enumerate(names[:6]):
            x, y = 690 + i * 235, (1190, 1500)[r]
            stand(scene, up(pix[n, k][i % 2], k), x, y, 62)
            ImageDraw.Draw(scene).text((x, y + 26), '%s-%d' % (n, k), font=ImageFont.truetype(FONT, 28), fill=(255, 196, 92), anchor='mm', stroke_width=3, stroke_fill=(0, 0, 0))
    scene.save(prefix + '_scene.png')
