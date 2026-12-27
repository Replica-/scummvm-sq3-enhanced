"""Roger redrawn in the painted rooms' own look (ink outlines, painted shading), one frame a canvas.

usage: klein_ink.py prep WORK LOOP:CEL [LOOP:CEL ...]      writes WORK/in_L_C.png and WORK/jobs.json for klein_run.py
"""
import json
import sys

from PIL import Image, ImageFilter

FACING = {0: 'seen from the side, walking to the right', 1: 'seen from the side, walking to the left',
          2: 'seen from the front, walking towards the viewer', 3: 'seen from behind, walking away'}
PROMPT = ('Repaint this character as a sharp, richly detailed hand-painted adventure game character, %s. A young man, a space janitor '
          'with short blond hair, wearing a worn light grey jumpsuit with muted plum purple sleeves, a dark leather belt and black boots. '
          'Bold dark ink outlines of varying width, smooth painted shading with deep shadows, cool light from above, slightly dark natural '
          'colours, fabric folds, like a painted comic. Plain trousers without pockets, one small chest pocket. No pixels. Keep the pose, proportions, position and framing exactly. '
          'Plain flat green background. No text.')
K, W, H = 8, 832, 1216

if __name__ == '__main__':
    work, jobs = sys.argv[2], []
    for f in sys.argv[3:]:
        l, c = map(int, f.split(':'))
        im = Image.open('hires-photo-sharp/klein/view_000/loop_%02d_cel_%02d.png' % (l, c)).convert('RGBA')
        big = im.resize((im.width * K, im.height * K), Image.NEAREST).filter(ImageFilter.GaussianBlur(3.5))
        bg = Image.new('RGB', (W, H), (0, 177, 64))
        bg.paste(big, ((W - big.width) // 2, (H - big.height) // 2), big)
        name = '%s/in_%d_%d.png' % (work, l, c)
        bg.save(name)
        jobs.append(dict(image=name, out='%s/raw_%d_%d.png' % (work, l, c), prompt=PROMPT % FACING[l], seed=4242, strength=0, exact=True))
    json.dump(jobs, open(work + '/jobs.json', 'w'))
