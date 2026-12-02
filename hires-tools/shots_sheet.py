import glob
import os
import sys

from PIL import Image, ImageDraw

shots, out = sys.argv[1], sys.argv[2]
files = sorted(glob.glob(os.path.join(shots, 'low_*.png')))
cols = 5
w, h = 320, 200
sheet = Image.new('RGB', (cols * (w + 8) + 8, ((len(files) + cols - 1) // cols) * (h + 24) + 8), (30, 30, 36))
d = ImageDraw.Draw(sheet)
for i, f in enumerate(files):
    x = 8 + (i % cols) * (w + 8)
    y = 8 + (i // cols) * (h + 24)
    sheet.paste(Image.open(f).convert('RGB'), (x, y + 16))
    d.text((x, y + 2), os.path.basename(f), fill=(220, 220, 220))
sheet.save(out)
print(out, sheet.size, len(files))
