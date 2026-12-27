"""The same room drawn by other methods (fewer brush strokes), from its current painting, to choose from.

usage: klein_styles.py prep OUTDIR PIC=RAW.png ...     inputs and OUTDIR/jobs.json (then klein_run.py OUTDIR/jobs.json)
       klein_styles.py sheet OUTDIR PIC X,Y           whole pictures, and a zoom at 2560 of the 400x240 spot at X,Y
"""
import json
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

SQ3 = 'D:/development/sq3/'
COMFY = 'C:/development/ComfyUI_windows_portable/'
KEEP = (' Keep exactly the same picture: every object, edge, colour, light and shadow stays in the same place, with the same size and '
        'shape and the same slightly dark natural colours. No brush strokes, no paint texture, no canvas grain, no hatching, no new objects, no text, no people')
STYLES = {
    'A': ('Clean cel shading', 'Redraw this picture as clean digital cartoon art: crisp even dark outlines, flat smooth areas of colour with one clean '
          'shadow tone and one light tone, perfectly smooth surfaces, like a modern HD point-and-click adventure game.'),
    'B': ('Smooth airbrush', 'Redraw this picture as smooth airbrushed digital game art: thin crisp dark outlines, soft seamless gradients on every surface, '
          'smooth polished metal, clean sharp edges, only a few small scratches and rivets.'),
    'C': ('Inked comic', 'Redraw this picture as a clean inked comic book panel: confident black ink outlines, solid even digital colours, '
          'smooth simple gradients, sharp hard-edged shadows, tidy details.'),
    'D': ('Rendered 3D', 'Redraw this picture as a high quality pre-rendered 3D adventure game background: smooth real metal and stone materials, '
          'clean geometry, precise crisp edges, soft realistic lamp light and shadows, fine detail that looks real and not drawn.'),
    'E': ('Animated film', 'Redraw this picture as a background from a modern animated feature film: smooth soft digital colour, gentle glowing lamp light, '
          'clear simple shapes, thin soft outlines in darker colours instead of black, clean surfaces.'),
    'F': ('Flat vector', 'Redraw this picture as flat vector illustration: no outlines at all, shapes made of solid flat colours, '
          'two or three clean tones on each surface, razor sharp edges.'),
    'G': ('Fine pixel art', 'Redraw this picture as detailed 16-bit pixel art for a point-and-click adventure game: small square pixels, a limited palette, '
          'clean pixel clusters, dark pixel outlines, smooth pixel shading without noise.'),
}


def prep(out, args):
    os.makedirs(out, exist_ok=True)
    jobs = []
    for a in args:
        p, raw = a.split('=')
        Image.open(raw).convert('RGB').resize((1280, 768), Image.LANCZOS).save('%s/%s_now.png' % (out, p))
        for k, (_, prompt) in STYLES.items():
            jobs.append({'image': '%s/%s_now.png' % (out, p), 'out': '%s/%s_%s.png' % (out, p, k), 'seed': 4242,
                         'prompt': prompt + KEEP, 'strength': 0.0, 'exact': True})
    json.dump(jobs, open(out + '/jobs.json', 'w'), indent=1)
    print(len(jobs), 'jobs')


def sheet(out, p, spot):
    x, y = map(int, spot.split(','))
    font = ImageFont.truetype(SQ3 + 'hires-photo-sharp/ui/text.ttf', 30)
    names = [('now', 'Now'), ('S1', '1: Same picture, strokes smoothed (light)'), ('S2', '2: Same picture, strokes smoothed (more)')]
    names += [(k, k + ': ' + n) for k, (n, _) in STYLES.items() if os.path.exists('%s/%s_%s.png' % (out, p, k))]
    names += [(k + 't', k + ' with the current colours') for k in STYLES if os.path.exists('%s/%s_%st.png' % (out, p, k))]
    names = [n for n in names if os.path.exists('%s/%s_%s.png' % (out, p, n[0]))]
    s = Image.new('RGB', (1620, 520 * len(names)), (24, 24, 28))
    d = ImageDraw.Draw(s)
    for i, (k, name) in enumerate(names):
        im = Image.open('%s/%s_%s.png' % (out, p, k)).convert('RGB').resize((1280, 768), Image.LANCZOS)
        crop, big = '%s/crop_%s_%s.png' % (out, p, k), '%s/crop_%s_%s_2x.png' % (out, p, k)
        im.crop((x, y, x + 400, y + 240)).save(crop)
        if not os.path.exists(big) or os.path.getmtime(big) < os.path.getmtime('%s/%s_%s.png' % (out, p, k)):
            subprocess.run([COMFY + 'python_embeded/python.exe', SQ3 + 'hires-tools/cpu_upscale.py',
                            COMFY + 'ComfyUI/models/upscale_models/2x-AnimeSharpV3.safetensors', crop, big], check=True, stdout=subprocess.DEVNULL)
        d.text((10, 520 * i + 2), name, font=font, fill=(245, 220, 140))
        s.paste(im.resize((800, 480), Image.LANCZOS), (0, 520 * i + 40))
        s.paste(Image.open(big).convert('RGB'), (820, 520 * i + 40))
    s.save('%s/sheet_%s.png' % (out, p))


if __name__ == '__main__':
    if sys.argv[1] == 'prep':
        prep(sys.argv[2], sys.argv[3:])
    else:
        sheet(*sys.argv[2:5])
