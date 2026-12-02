"""Put a small sprite frame on an SDXL-sized green canvas, enlarged and softened."""
import json
import os
import sys

from PIL import Image, ImageFilter

src_dir, out_dir = sys.argv[1], sys.argv[2]
frames = sys.argv[3:]
CANVAS = (832, 1216)
GREEN = (0, 177, 64)
os.makedirs(out_dir, exist_ok=True)
meta = {}
for name in frames:
    im = Image.open(os.path.join(src_dir, name + ".png")).convert("RGBA")
    scale = min((CANVAS[0] - 160) // im.width, (CANVAS[1] - 120) // im.height)
    big = im.resize((im.width * scale, im.height * scale), Image.NEAREST)
    # soften the pixel steps so SDXL redraws shapes instead of copying blocks
    rgb = Image.new("RGBA", big.size, GREEN + (255,))
    rgb.alpha_composite(big)
    soft = rgb.filter(ImageFilter.GaussianBlur(scale * 0.35))
    canvas = Image.new("RGB", CANVAS, GREEN)
    ox = (CANVAS[0] - big.width) // 2
    oy = (CANVAS[1] - big.height) // 2
    canvas.paste(soft.convert("RGB"), (ox, oy))
    canvas.save(os.path.join(out_dir, name + ".png"))
    meta[name] = {"scale": scale, "x": ox, "y": oy, "w": im.width, "h": im.height}
json.dump(meta, open(os.path.join(out_dir, "placement.json"), "w"), indent=1)
print(json.dumps(meta))
