"""Assemble the room 1 background variations and gallery sheets.
usage: make_variants.py SCRATCH OUT_DIR"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pixtools
import room_hd

S, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)
work = os.path.join(S, 'room2_hd')
var = os.path.join(S, 'variants')
pic = Image.open('D:/development/sq3/pics/pic_002.png').convert('RGB')
area = pic.crop((0, room_hd.TOP, 320, 200))
und = Image.fromarray(room_hd.undither(np.asarray(pic))[room_hd.TOP:200])

_cache = {}


def src(name):
    if name in _cache:
        return _cache[name]
    if name == 'j045':
        img = Image.open(os.path.join(work, 'bg_d0.45.png')).convert('RGB')
    elif name == 'esrgan':
        img = Image.open(os.path.join(var, 'esrgan_undithered.png')).convert('RGB').resize((1280, 760), Image.LANCZOS)
    else:
        merged = os.path.join(var, name + '_merged.png')
        if not os.path.exists(merged):
            room_hd.merge(work, os.path.join(var, name), 'bg', merged)
        img = Image.open(merged).convert('RGB')
    _cache[name] = img
    return img


G2, G1 = (640, 380), (320, 190)
EGA = pixtools.EGA16
recipes = [
    ('00', 'Original EGA pixels (reference)', lambda: area.resize((1280, 760), Image.NEAREST)),
    ('01', 'Scale4x (EPX pixel-art scaler)', lambda: pixtools.scale4x(area).resize((1280, 760), Image.NEAREST)),
    ('02', 'Scale4x of the undithered original', lambda: pixtools.scale4x(und).resize((1280, 760), Image.NEAREST)),
    ('03', 'Real-ESRGAN anime 4x, then 2x pixel grid, 32 colours', lambda: pixtools.pixelize(src('esrgan'), G2, 32)),
    ('04', 'SDXL Juggernaut 0.45 (installed now), smooth', lambda: src('j045')),
    ('05', 'Juggernaut 0.45, 2x pixel grid, 32 colours', lambda: pixtools.pixelize(src('j045'), G2, 32)),
    ('06', 'Juggernaut 0.45, 2x grid, 64 colours, Floyd dither', lambda: pixtools.pixelize(src('j045'), G2, 64, 'floyd')),
    ('07', 'Juggernaut 0.45, 2x grid, the 16 EGA colours, Floyd', lambda: pixtools.pixelize(src('j045'), G2, fixed=EGA, dither='floyd')),
    ('08', 'Juggernaut 0.6 repaint, 2x grid, 64 colours', lambda: pixtools.pixelize(src('j060'), G2, 64)),
    ('09', 'Juggernaut "16-bit SNES pixel art", 2x grid, 48 colours', lambda: pixtools.pixelize(src('jsnes'), G2, 48)),
    ('10', 'Juggernaut "Sierra VGA 256 colour", 2x grid, 256 colours', lambda: pixtools.pixelize(src('jvga'), G2, 256)),
    ('11', 'pixel-art-xl LoRA 0.5, original grid, 16 colours', lambda: pixtools.pixelize(src('pxl050'), G1, 16)),
    ('12', 'pixel-art-xl LoRA 0.5, 2x grid, 32 colours', lambda: pixtools.pixelize(src('pxl050'), G2, 32)),
    ('13', 'pixel-art-xl LoRA 0.65, 2x grid, 32 colours', lambda: pixtools.pixelize(src('pxl065'), G2, 32)),
    ('14', 'PixelArtRedmond LoRA 0.5, 2x grid, 32 colours', lambda: pixtools.pixelize(src('red050'), G2, 32)),
    ('15', 'PixelArtRedmond LoRA 0.65, original grid, 32 colours', lambda: pixtools.pixelize(src('red065'), G1, 32)),
    ('16', 'pixel-art-xl at 0.6 weight + detail, 2x grid, 48 colours, Bayer', lambda: pixtools.pixelize(src('pxlmix'), G2, 48, 'bayer')),
    ('17', 'Scale4x then SDXL 0.3 polish, 2x grid, 64 colours', lambda: pixtools.pixelize(src('s4x030'), G2, 64)),
    ('18', 'Scale4x then SDXL 0.3 polish, full 4x, 128 colours', lambda: pixtools.pixelize(src('s4x030'), (1280, 760), 128)),
    ('19', 'Juggernaut 0.45, 2x grid, EGA colours, Bayer dither', lambda: pixtools.pixelize(src('j045'), G2, fixed=EGA, dither='bayer')),
    ('20', 'pixel-art-xl 0.5, 2x grid, EGA colours, Bayer dither', lambda: pixtools.pixelize(src('pxl050'), G2, fixed=EGA, dither='bayer')),
]

if len(sys.argv) > 3 and sys.argv[3] == 'truecolour':
    # the same sources, no palette limit (true colour) or a 256-colour adaptive palette (VGA mode)
    P = pixtools.pixelize
    recipes = [
        ('00', 'Original EGA pixels (reference)', lambda: area.resize((1280, 760), Image.NEAREST)),
        ('01', 'Real-ESRGAN anime 4x, 2x grid, true colour', lambda: P(src('esrgan'), G2)),
        ('02', 'Juggernaut 0.45, 2x grid, true colour', lambda: P(src('j045'), G2)),
        ('03', 'Juggernaut 0.45, 2x grid, VGA 256 colours', lambda: P(src('j045'), G2, 256)),
        ('04', 'Juggernaut 0.6 repaint, 2x grid, true colour', lambda: P(src('j060'), G2)),
        ('05', 'Juggernaut 0.6 repaint, full 4x, VGA 256 colours', lambda: P(src('j060'), (1280, 760), 256)),
        ('06', 'Juggernaut "16-bit SNES", 2x grid, true colour', lambda: P(src('jsnes'), G2)),
        ('07', 'Juggernaut "Sierra VGA", 2x grid, true colour', lambda: P(src('jvga'), G2)),
        ('08', 'Juggernaut "Sierra VGA", original grid, VGA 256 colours', lambda: P(src('jvga'), G1, 256)),
        ('09', 'pixel-art-xl 0.5, 2x grid, true colour', lambda: P(src('pxl050'), G2)),
        ('10', 'pixel-art-xl 0.5, original grid, true colour', lambda: P(src('pxl050'), G1)),
        ('11', 'pixel-art-xl 0.65 (13 before), 2x grid, true colour', lambda: P(src('pxl065'), G2)),
        ('12', 'pixel-art-xl 0.65, original grid, true colour', lambda: P(src('pxl065'), G1)),
        ('13', 'pixel-art-xl 0.65, full 4x, true colour (no grid)', lambda: src('pxl065')),
        ('14', 'pixel-art-xl 0.6 weight + detail, 2x grid, true colour', lambda: P(src('pxlmix'), G2)),
        ('15', 'PixelArtRedmond 0.5, 2x grid, true colour', lambda: P(src('red050'), G2)),
        ('16', 'PixelArtRedmond 0.65, original grid, true colour', lambda: P(src('red065'), G1)),
        ('17', 'Scale4x + SDXL 0.3, 2x grid, true colour', lambda: P(src('s4x030'), G2)),
        ('18', 'Scale4x + SDXL 0.3, full 4x, true colour', lambda: src('s4x030')),
        ('19', 'Scale4x + SDXL 0.3, full 4x, VGA 256 colours', lambda: P(src('s4x030'), (1280, 760), 256)),
        ('20', 'pixel-art-xl 0.65, 2x grid, VGA 256 colours', lambda: P(src('pxl065'), G2, 256)),
    ]

made = []
for key, label, fn in recipes:
    try:
        img = fn()
    except FileNotFoundError as e:
        print('skip', key, e)
        continue
    full = Image.new('RGB', (1280, 800), (0, 0, 0))
    full.paste(img, (0, 40))
    path = os.path.join(OUT, 'room1_bg_%s.png' % key)
    full.save(path)
    made.append((key, label, img))
print(len(made), 'variations')

font = ImageFont.truetype('arial.ttf', 20)
small = ImageFont.truetype('arial.ttf', 17)

# overview: whole picture, 4 across
TW, TH, LH, PAD = 480, 285, 26, 10
cols = 4
rows = (len(made) + cols - 1) // cols
sheet = Image.new('RGB', (PAD + cols * (TW + PAD), PAD + rows * (TH + LH + PAD)), (28, 28, 34))
d = ImageDraw.Draw(sheet)
for i, (key, label, img) in enumerate(made):
    x = PAD + (i % cols) * (TW + PAD)
    y = PAD + (i // cols) * (TH + LH + PAD)
    d.text((x, y + 3), '%s  %s' % (key, label), fill=(235, 235, 235), font=small)
    sheet.paste(img.resize((TW, TH), Image.LANCZOS), (x, y + LH))
sheet.save(os.path.join(OUT, 'overview.png'))

# detail: the same area at full 4x scale (rubble, red engine part, pod corner), 4 across
box = (0, 200, 420, 460)
cw, ch = box[2] - box[0], box[3] - box[1]
sheet = Image.new('RGB', (PAD + cols * (cw + PAD), PAD + rows * (ch + LH + PAD)), (28, 28, 34))
d = ImageDraw.Draw(sheet)
for i, (key, label, img) in enumerate(made):
    x = PAD + (i % cols) * (cw + PAD)
    y = PAD + (i // cols) * (ch + LH + PAD)
    d.text((x, y + 3), key, fill=(235, 235, 235), font=font)
    sheet.paste(img.crop(box), (x, y + LH))
sheet.save(os.path.join(OUT, 'detail_1to1.png'))
print('sheets in', OUT)
