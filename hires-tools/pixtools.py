"""Pixel-art helpers: Scale2x/Scale4x (EPX), pixelize to a grid with a limited palette, Bayer dithering."""
import numpy as np
from PIL import Image

EGA16 = [(0, 0, 0), (0, 0, 170), (0, 170, 0), (0, 170, 170), (170, 0, 0), (170, 0, 170), (170, 85, 0), (170, 170, 170),
         (85, 85, 85), (85, 85, 255), (85, 255, 85), (85, 255, 255), (255, 85, 85), (255, 85, 255), (255, 255, 85),
         (255, 255, 255)]


def scale2x(img):
    """Scale2x / EPX: doubles pixel art, rounding diagonal steps without new colours."""
    a = np.asarray(img.convert('RGB')).astype(np.int32)
    k = (a[..., 0] << 16) | (a[..., 1] << 8) | a[..., 2]
    p = np.pad(k, 1, mode='edge')
    E = p[1:-1, 1:-1]
    B, H = p[:-2, 1:-1], p[2:, 1:-1]
    D, F = p[1:-1, :-2], p[1:-1, 2:]
    cond = (B != H) & (D != F)
    e0 = np.where(cond & (D == B), D, E)
    e1 = np.where(cond & (B == F), F, E)
    e2 = np.where(cond & (D == H), D, E)
    e3 = np.where(cond & (H == F), F, E)
    h, w = k.shape
    out = np.zeros((h * 2, w * 2), np.int64)
    out[0::2, 0::2], out[0::2, 1::2], out[1::2, 0::2], out[1::2, 1::2] = e0, e1, e2, e3
    rgb = np.dstack([(out >> 16) & 255, (out >> 8) & 255, out & 255]).astype(np.uint8)
    return Image.fromarray(rgb)


def scale4x(img):
    return scale2x(scale2x(img))


def _palette_image(colours):
    pal = []
    for c in colours:
        pal += list(c)
    pal += [0] * (768 - len(pal))
    pi = Image.new('P', (1, 1))
    pi.putpalette(pal)
    return pi


BAYER4 = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], np.float32) / 16.0 - 0.5


def pixelize(img, grid, colours=None, dither='none', fixed=None, out_size=(1280, 760)):
    """Resample img onto a grid (w, h) of big pixels, limit the palette, scale back up with hard edges.
    colours: palette size picked from the image (median cut); fixed: a list of RGB tuples instead.
    dither: 'none', 'floyd' or 'bayer'."""
    small = img.convert('RGB').resize(grid, Image.BOX)
    if colours or fixed:
        if fixed:
            pal_img = _palette_image(fixed)
        else:
            pal_img = small.quantize(colors=colours, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        if dither == 'bayer':
            pal = np.array(pal_img.getpalette()[:3 * (len(fixed) if fixed else colours)], np.float32).reshape(-1, 3)
            a = np.asarray(small).astype(np.float32)
            h, w = a.shape[:2]
            spread = 48.0
            t = np.tile(BAYER4, (h // 4 + 1, w // 4 + 1))[:h, :w][..., None] * spread
            a = (a + t).clip(0, 255)
            d = ((a[:, :, None, :] - pal[None, None]) ** 2).sum(-1)
            small = Image.fromarray(pal[d.argmin(-1)].astype(np.uint8))
        else:
            small = small.quantize(palette=pal_img, dither=Image.Dither.FLOYDSTEINBERG if dither == 'floyd'
                                   else Image.Dither.NONE).convert('RGB')
    return small.resize(out_size, Image.NEAREST)
