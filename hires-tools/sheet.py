import glob
import os
import sys

from PIL import Image

view_dir, out_path = sys.argv[1], sys.argv[2]
scale = 6
files = sorted(glob.glob(os.path.join(view_dir, "loop_*_cel_*.png")))
rows = {}
for f in files:
    loop = int(os.path.basename(f).split("_")[1])
    rows.setdefault(loop, []).append(Image.open(f).convert("RGBA"))

pad = 4 * scale
cell_w = max(im.width for r in rows.values() for im in r) * scale + pad
cell_h = max(im.height for r in rows.values() for im in r) * scale + pad
cols = max(len(r) for r in rows.values())
sheet = Image.new("RGBA", (cols * cell_w, len(rows) * cell_h), (255, 255, 255, 255))

# checkerboard so transparent pixels are visible
for y in range(0, sheet.height, 12):
    for x in range(0, sheet.width, 12):
        if (x // 12 + y // 12) % 2:
            sheet.paste((200, 200, 200, 255), (x, y, x + 12, y + 12))

for r, loop in enumerate(sorted(rows)):
    for c, im in enumerate(rows[loop]):
        big = im.resize((im.width * scale, im.height * scale), Image.NEAREST)
        sheet.alpha_composite(big, (c * cell_w + pad // 2, r * cell_h + pad // 2))

sheet.convert("RGB").save(out_path)
print(out_path, sheet.size, sum(len(r) for r in rows.values()), "cels")
