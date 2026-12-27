"""Many looks of Roger to choose from, klein and Juggernaut, two frames each (side 0_2, front 2_0).

usage: roger_looks.py jobs DIR      klein.json (klein_run.py), jugg.json (sd_batch.py) and mixed.json (klein over a Juggernaut picture)"""
import json
import os
import sys

out = os.path.abspath(sys.argv[2]).replace('\\', '/')
os.makedirs(out, exist_ok=True)
SRC = 'D:/development/sq3/results/klein-ink/walk/in_%s.png'
INK = 'D:/development/sq3/results/klein-ink/walk/raw_%s.png'
WHO = ('a space janitor and unlikely hero with short blond hair, wearing a light grey jumpsuit with purple sleeves, a dark belt and black boots')
KEEP = ' Keep the pose, position, size and framing exactly. Plain flat green background, no shadow on it. No text.'
VIEW = {'0_2': 'seen from the side, walking to the right', '2_0': 'seen from the front, walking towards the viewer'}
KLEIN = {
    'K01': (0, 'Repaint this character as a clean early 1990s hand-painted VGA adventure game hero: %s, %s. Friendly easygoing face, simple clear shapes, soft painted shading, thin dark outline.'),
    'K02': (0, 'Redraw this character as a 1990s Saturday morning cartoon hero: %s, %s. Flat bright cel shading in two tones, smooth even black outline, big expressive eyes, slight smile.'),
    'K03': (0, 'Repaint this character as a soft digital painting without any outlines: %s, %s. Form made only of light and shadow, cool light from above, muted natural colours, relaxed face.'),
    'K04': (0, 'Redraw this character as classic feature film animation, fluid rounded drawing: %s, %s. Charming goofy face, tousled hair, clean coloured outlines, gentle shading.'),
    'K05': (0, 'Redraw this character in clear line European science fiction comic style: %s, %s. Thin even ink lines, flat pastel colours, almost no shading, small simple face.'),
    'K06': (0, 'Repaint this character as a gritty graphic novel figure: %s, %s. Heavy solid black shadows, strong rim light, few muted colours, tired unshaven face.'),
    'K07': (0, 'Repaint this character as a lanky, slightly clumsy man in his thirties: %s, %s. Tall and thin, long legs, small head, bemused face, loose baggy jumpsuit, inked outline and painted shading.'),
    'K08': (0, 'Repaint this character as a realistic painted science fiction book cover figure: %s, %s. Natural adult proportions, natural face, detailed cloth, dramatic cool light from above.'),
    'K09': (0.8, 'Pixel art. Redraw this character as highly detailed modern pixel art: %s, %s. Crisp small pixels, dark outline, careful shading, clear friendly face.'),
    'K10': (0.5, 'Pixel art. Redraw this character as smooth 16-bit adventure game pixel art: %s, %s. Soft dithered shading, rich colours, clear readable face.'),
    'K11': (0, 'Repaint this character as a funny caricature with a big nose, big chin and messy hair: %s, %s. Large hands and boots, bold ink outline, painted comic colours, silly confident grin.'),
    'K12': (0, 'Repaint this character with loose gouache paint: %s, %s. Broad simple planes of colour, dark blue shadows, broken dark outline, face kept very simple.'),
}
NEG = 'extra limbs, extra fingers, deformed, text, watermark, frame, shadow on background, scenery, gradient background, brown hair, red hair, jpeg artifacts, blurry, '
SMOOTH = 'pixelated, pixel art, blocky, '
JUGG = {       # source, denoise, prompt, what to avoid
    'J01': (SRC, 0.50, 'hand-painted 2D point-and-click adventure game character art, clean shapes, crisp outlines, soft cel shading', SMOOTH + 'photo, 3d render'),
    'J02': (SRC, 0.65, 'hand-painted 2D point-and-click adventure game character art, clean shapes, crisp outlines, soft cel shading, friendly face', SMOOTH + 'photo, 3d render'),
    'J03': (SRC, 0.62, 'comic book art, bold black ink outlines, painted colours, deep shadows, confident smile', SMOOTH + 'photo, 3d render'),
    'J04': (SRC, 0.62, 'oil painting, retro science fiction book cover, natural proportions, painted folds, cool light from above', SMOOTH + '3d render, cartoon'),
    'J05': (SRC, 0.65, '1990s animated film character, clean line art, flat cel shading, expressive goofy face', SMOOTH + 'photo, 3d render'),
    'J06': (SRC, 0.65, 'stylised 3d animated movie character, soft studio light, expressive face, detailed cloth', SMOOTH + 'photo, line art'),
    'J07': (SRC, 0.65, 'film still, realistic man, worn cotton jumpsuit, detailed fabric, cinematic cool light', SMOOTH + 'cartoon, drawing, 3d render'),
    'J08': (SRC, 0.62, 'graphic novel art, heavy black shadows, muted colours, rim light, weary face', SMOOTH + 'photo, 3d render'),
    'J09': (INK, 0.45, 'hand-painted 2D adventure game character art, soft painted shading, thin dark outline, relaxed friendly face', SMOOTH + 'photo, 3d render, angry'),
    'J10': (SRC, 0.62, 'watercolour and ink storybook illustration, loose lines, soft washes, kind face', SMOOTH + 'photo, 3d render'),
}
MIXED = {
    'M01': ('J02', 'Same fair light skin as in the picture. Repaint this character as a sharp hand-painted adventure game character: %s, %s. Bold dark ink outline, smooth painted shading, cool light from above, friendly face, slightly dark natural colours.'),
    'M02': ('J04', 'Same fair light skin as in the picture. Redraw this character with a thin dark ink outline and simplified smooth painted shading: %s, %s. Natural proportions, calm face, slightly dark natural colours.'),
}

klein = [dict(image=SRC % f, out='%s/%s_%s.png' % (out, k, f), prompt=p % (WHO, v) + KEEP, seed=4242, strength=s, exact=True)
         for k, (s, p) in KLEIN.items() for f, v in VIEW.items()]
mixed = [dict(image='%s/%s_%s.png' % (out, j, f), out='%s/%s_%s.png' % (out, k, f), prompt=p % (WHO, v) + KEEP, seed=4242, strength=0, exact=True)
         for k, (j, p) in MIXED.items() for f, v in VIEW.items()]
SIDE = {'0_2': 'side view facing right, walking', '2_0': 'front view facing the viewer, walking towards the viewer'}
jugg = [dict(image=src % f, out='%s/%s_%s.png' % (out, k, f), denoise=d, neg=NEG + n,
             prompt='full body character of a young man, space janitor, short blond hair, light grey jumpsuit with purple sleeves, dark belt, black boots, %s, isolated on a plain flat green background, %s' % (p, v))
        for k, (src, d, p, n) in JUGG.items() for f, v in SIDE.items()]
json.dump(klein, open(out + '/klein.json', 'w'), indent=1)
json.dump(mixed, open(out + '/mixed.json', 'w'), indent=1)
json.dump(dict(neg=NEG, denoise=0.6, seed=4242, cfg=5.0, steps=30, jobs=jugg), open(out + '/jugg.json', 'w'), indent=1)
print(len(klein), len(jugg), len(mixed))
