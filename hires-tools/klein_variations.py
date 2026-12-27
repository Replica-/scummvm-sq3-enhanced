"""Variations of the first scene at 1080p (1920x1152, of which a 16:9 screen shows the top 1080 rows), straight from klein.
usage: klein_variations.py OUTDIR     writes the input and OUTDIR/jobs.json (then klein_run.py)"""
import json
import sys
from PIL import Image

out = sys.argv[1]
SCENE = ('Keep exactly the same composition: every object, line and patch of colour stays in the same place with the same size and shape. '
         'The picture shows steel blue painted metal walls and machinery, a white and grey escape pod with a cyan window, a red cylindrical '
         'engine part at the left, bent blue pipes at the right, blue machinery with two upright posts in front, brown scrap heaps, green and '
         'orange streaks on the wall, grey stone floor, deep black shadows and a solid black foreground at the bottom, plain white ceiling '
         'strip lights. Straight smooth edges. Do not use paint strokes: no brush strokes, no brush marks, no paint texture, no canvas texture. '
         'No text, no people')
STYLES = {
    '1_clean': 'Redraw this picture as a sharp, clean digital adventure game background with smooth even shading, soft lamp light and thin dark outlines. ',
    '2_detailed': 'Redraw this picture as a richly detailed digital adventure game background: many small rivets, bolts, panel seams, dents and rust '
                  'spots on smooth metal, crisp thin dark outlines, soft lamp light. ',
    '3_moody': 'Redraw this picture as a dark cinematic digital adventure game background: smooth surfaces, strong pools of lamp light, glowing cyan '
               'window, deep soft shadows, thin dark outlines. ',
    '4_cartoon': 'Redraw this picture as clean modern cartoon art: bold even black outlines, flat bright colours with one shadow tone. ',
    '5_no_outlines': 'Redraw this picture as smooth digital concept art without outlines: shapes made only by light, shadow and soft gradients, '
                     'polished metal, clean edges. ',
    '6_realistic': 'Turn this picture into a realistic high quality 3D rendered scene: real worn metal, real stone floor, real scrap, soft realistic '
                   'lamp light and shadows, sharp focus. ',
}
src = Image.open('D:/development/sq3/results/klein-fine/s_4x-UltraSharp.png').convert('RGB')
src.resize((1920, 1152), Image.LANCZOS).save(out + '/in.png')
json.dump([{'image': out + '/in.png', 'out': '%s/raw_%s.png' % (out, k), 'seed': 4242 + 77 * i, 'prompt': p + SCENE, 'strength': 0.0, 'exact': True}
           for i, (k, p) in enumerate(STYLES.items())], open(out + '/jobs.json', 'w'), indent=1)
