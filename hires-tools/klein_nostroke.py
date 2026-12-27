"""The first scene asked of klein again from the original picture, without paint strokes; its answer is used as it comes.
usage: klein_nostroke.py OUTDIR     writes the inputs and OUTDIR/jobs.json (then klein_run.py)"""
import json
import sys
from PIL import Image

out = sys.argv[1]
PROMPT = ('Redraw this picture as a sharp, richly detailed, clean digital adventure game background. Keep exactly the same composition: every '
          'object, line and patch of colour stays in the same place with the same size and shape. Natural, slightly dark colours as in the '
          'picture: steel blue painted metal walls and machinery, a white and grey escape pod with a cyan window, a red cylindrical engine part '
          'at the left, bent blue pipes at the right, blue machinery with two upright posts in front, brown scrap heaps, green and orange '
          'streaks on the wall, grey stone floor, deep black shadows and a solid black foreground at the bottom, plain white ceiling strip '
          'lights. Smooth clean surfaces with smooth even shading, panel seams, rivets, soft lamp light, thin dark outlines. '
          'Do not use paint strokes: no brush strokes, no brush marks, no paint texture, no canvas texture. No text, no people')
src = Image.open('D:/development/sq3/results/klein-fine/s_4x-UltraSharp.png').convert('RGB')
print(src.size)
jobs = []
for name, size, seed in (('a', (1280, 768), 4242), ('b', (1280, 768), 7), ('big', (2560, 1536), 4242)):
    f = '%s/in_%d.png' % (out, size[0])
    src.resize(size, Image.LANCZOS).save(f)
    jobs.append({'image': f, 'out': '%s/%s.png' % (out, name), 'seed': seed, 'prompt': PROMPT, 'strength': 0.0, 'exact': True})
json.dump(jobs, open(out + '/jobs.json', 'w'), indent=1)
