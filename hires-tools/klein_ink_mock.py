"""Mock-up: Roger's new and present frames in the same spots of the first scene, at the size the game shows him."""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

W = 'results/klein-ink/'
SPOTS = [('0_2', 640, 1130), ('2_0', 1240, 1300), ('0_6', 1800, 1290), ('3_2', 2020, 1150)]     # middle of the feet, in the 2560x1440 view


def cut(name):
    a = np.asarray(Image.open(W + 'raw_%s.png' % name).convert('RGB')).astype(np.float32)
    green = a[..., 1] - np.maximum(a[..., 0], a[..., 2])
    solid = green < 8
    lab, n = ndimage.label(ndimage.binary_opening(solid, iterations=3))
    keep = lab == 1 + np.argmax(ndimage.sum(np.ones(lab.shape), lab, range(1, n + 1)))
    keep = ndimage.binary_dilation(keep, iterations=4) & solid
    al = ndimage.gaussian_filter(keep.astype(np.float32), 1.2)
    a[..., 1] = np.minimum(a[..., 1], np.maximum(a[..., 0], a[..., 2]) + 2)
    im = Image.fromarray(np.dstack([a * al[..., None], al * 255]).clip(0, 255).astype(np.uint8))
    small = np.asarray(im.resize((im.width // 4, im.height // 4), Image.BOX)).astype(np.float32)
    small[..., :3] /= np.maximum(small[..., 3:] / 255, 1e-3)
    im = Image.fromarray(small.clip(0, 255).astype(np.uint8))
    return im.crop(im.getchannel('A').point(lambda v: 255 * (v > 60)).getbbox())


def old(name):
    l, c = map(int, name.split('_'))
    im = Image.open('hires-photo-sharp/klein/view_000/loop_%02d_cel_%02d.png' % (l, c)).convert('RGBA')
    im = im.resize((im.width * 2, im.height * 2), Image.NEAREST)
    return im.crop(im.getchannel('A').getbbox())


base = Image.open('results/klein-smooth/full_smooth.png').convert('RGB')
clean = Image.open('results/klein-smooth/s1.png').convert('RGB').crop((0, 80, 2560, 1520))
base.paste(clean.crop((300, 640, 560, 780)), (300, 640))         # the walking Roger of the shot, behind the engine
for out, get in (('new', cut), ('now', old)):
    im = base.copy()
    for name, x, y in SPOTS:
        s = get(name)
        sh = Image.new('L', im.size, 0)
        ImageDraw.Draw(sh).ellipse([x - 75, y - 16, x + 75, y + 12], fill=130)
        im.paste((8, 10, 16), (0, 0), sh.filter(ImageFilter.GaussianBlur(8)))
        im.paste(s, (x - s.width // 2, y - s.height), s)
        print(out, name, s.size)
    im.save(W + 'roger_%s.png' % out)
