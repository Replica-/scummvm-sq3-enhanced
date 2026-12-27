"""Klein looks of Roger that are not cartoons: natural proportions, no ink outlines. Two frames each (side 0_2, front 2_0).

usage: roger_real.py DIR      writes the guides (his head made smaller, the body longer) and DIR/klein.json"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

out = os.path.abspath(sys.argv[1]).replace('\\', '/')
os.makedirs(out, exist_ok=True)
KEY = (0, 177, 64)
W, H = 832, 1216


def adult(path, head, dst):
    """The figure with its head at `head` of its size, stretched back to its full height."""
    a = np.asarray(Image.open(path).convert('RGB')).astype(int)
    m = np.abs(a - np.array(KEY)).max(-1) > 40
    ys = np.nonzero(m.any(1))[0]
    y0, y1 = ys[0], ys[-1] + 1
    t = y1 - y0
    wide = m[y0 + int(t * .17):y0 + int(t * .30)].sum(1)
    neck = y0 + int(t * .17) + int(np.argmin(wide))
    xs = np.nonzero(m[neck])[0]
    cx = int(xs.mean())
    alpha = Image.fromarray((m * 255).astype(np.uint8))
    rgba = Image.fromarray(a.astype(np.uint8)).convert('RGBA')
    rgba.putalpha(alpha)
    top = rgba.crop((0, y0, W, neck + 8))
    small = top.resize((round(W * head), round(top.height * head)), Image.LANCZOS)
    body = rgba.crop((0, neck - 6, W, y1))
    bh = t - small.height + 10
    body = body.resize((W, bh), Image.LANCZOS)
    im = Image.new('RGBA', (W, H), KEY + (255,))
    im.alpha_composite(body, (0, y1 - bh))
    im.alpha_composite(small, (round(cx - cx * head), y0))
    im.convert('RGB').filter(ImageFilter.GaussianBlur(2.5)).save(dst)


for f in ('0_2', '2_0'):
    adult('results/klein-ink/walk/in_%s.png' % f, 0.74, '%s/guide_%s.png' % (out, f))
    adult('results/klein-ink/walk/in_%s.png' % f, 0.86, '%s/guidebig_%s.png' % (out, f))

VIEW = {'0_2': 'seen exactly from the side, walking to the right', '2_0': 'seen from the front, walking towards the viewer'}
WHO = ('a grown man of about thirty, a space janitor, with short blond hair and a natural adult face with fair skin, wearing a worn light grey work jumpsuit '
       'with muted purple sleeves, a dark leather belt and black work boots, %s')
END = (' Not a cartoon: natural human anatomy and proportions, small natural eyes, no black outlines, no flat colours. Keep the pose and position. '
       'Plain flat bright green chroma key background, evenly lit, no shadow on it. No text.')
LOOKS = {
    'R01': ('guide', 'Turn this figure into a realistic oil painting of %s. Visible form, soft edges, cool light from above, natural muted colours.'),
    'R02': ('guide', 'Turn this figure into a film photograph of %s. Real cloth with creases and wear, soft cool overhead light.'),
    'R03': ('guide', 'Turn this figure into 1970s science fiction paperback cover art of %s. Realistic airbrushed gouache, strong cool top light, deep blue shadows.'),
    'R04': ('guide', 'Turn this figure into modern film concept art of %s. Realistic digital painting, confident soft brushwork, rim light, dark moody colours.'),
    'R05': ('guide', 'Turn this figure into a painted character of a 1990s adventure game with digitised realistic actors: %s. Fine grain, natural face, clear soft light.'),
    'R06': ('guide', 'Turn this figure into a dark, grimy realistic painting of %s. Dirty oil-stained cloth, tired unshaven face, heavy shadows, cold light from above.'),
    'R07': ('guide', 'Turn this figure into a realistic modern video game character render of %s. Physically based cloth and leather, natural skin, soft cool light.'),
    'R08': ('guide', 'Turn this figure into a classical matte painting figure: %s. Simplified realistic planes of light and shadow, few details, muted grey blue palette.'),
    'R09': ('guidebig', 'Turn this figure into a realistic painting of %s. Slightly larger head so his face reads well at small size, clear features, cool top light.'),
    'R10': ('guidebig', 'Turn this figure into a semi-realistic painted adventure game hero: %s. Clear readable face, soft painted shading, thin darker edges in the colour of the cloth.'),
    'R11': ('guide', 'Turn this figure into a realistic watercolour and pencil study of %s. Fine pencil modelling, restrained washes, natural face.'),
    'R12': ('guide', 'Turn this figure into a realistic painted film poster figure: %s. Warm light on the face, cool blue shadows, easygoing half smile.'),
}
jobs = [dict(image='%s/%s_%s.png' % (out, g, f), out='%s/%s_%s.png' % (out, k, f), prompt=p % (WHO % v) + END, seed=4242, strength=0, exact=True)
        for k, (g, p) in LOOKS.items() for f, v in VIEW.items()]
json.dump(jobs, open(out + '/klein.json', 'w'), indent=1)
