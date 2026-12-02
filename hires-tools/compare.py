import os
import sys

from PIL import Image, ImageDraw, ImageFont

src, anime, plus, out = sys.argv[1:5]
frames = ["loop_00_cel_00", "loop_00_cel_02", "loop_01_cel_05", "loop_02_cel_00", "loop_03_cel_00"]
rows = [
    ("Original (pixels enlarged 8x)", lambda f: Image.open(os.path.join(src, f + ".png")), Image.NEAREST),
    ("Real-ESRGAN x4plus-anime", lambda f: Image.open(os.path.join(anime, f + ".png")), Image.LANCZOS),
    ("Real-ESRGAN x4plus", lambda f: Image.open(os.path.join(plus, f + ".png")), Image.LANCZOS),
]
display_scale = 8  # every image shown at 8x the original sprite size
label_h, pad = 34, 16

cells = []
for _, load, _ in rows:
    cells.append([load(f).convert("RGBA") for f in frames])

base = [Image.open(os.path.join(src, f + ".png")) for f in frames]
cell_w = max(b.width for b in base) * display_scale + pad
cell_h = max(b.height for b in base) * display_scale + pad
W = cell_w * len(frames) + pad
H = (cell_h + label_h) * len(rows) + pad
sheet = Image.new("RGBA", (W, H), (40, 40, 48, 255))
draw = ImageDraw.Draw(sheet)
try:
    font = ImageFont.truetype("arial.ttf", 22)
except OSError:
    font = ImageFont.load_default()

for r, (label, _, resample) in enumerate(rows):
    y0 = pad + r * (cell_h + label_h)
    draw.text((pad, y0), label, fill=(235, 235, 235, 255), font=font)
    for c, im in enumerate(cells[r]):
        b = base[c]
        im = im.resize((b.width * display_scale, b.height * display_scale), resample)
        x = pad + c * cell_w
        y = y0 + label_h
        # light checkerboard behind each sprite so transparency reads clearly
        for cy in range(0, im.height, 16):
            for cx in range(0, im.width, 16):
                shade = 70 if (cx // 16 + cy // 16) % 2 else 58
                sheet.paste((shade, shade, shade + 8, 255), (x + cx, y + cy, x + min(cx + 16, im.width), y + min(cy + 16, im.height)))
        sheet.alpha_composite(im, (x, y))

sheet.convert("RGB").save(out)
print(out, sheet.size)
