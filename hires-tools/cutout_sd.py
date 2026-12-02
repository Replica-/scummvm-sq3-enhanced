"""Key the green background out of SDXL redraws and build comparison sheets.

usage: cutout_sd.py SPRITE_DIR SD_IN SD_OUT OUT_DIR frame...
"""
import glob
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sprite_dir, sd_in, sd_out, out_dir = sys.argv[1:5]
frames = sys.argv[5:]
strengths = sorted(os.listdir(sd_out))  # e.g. d0.5, d0.65
place = json.load(open(os.path.join(sd_in, "placement.json")))
os.makedirs(out_dir, exist_ok=True)


def key_green(img, silhouette):
    a = np.asarray(img.convert("RGB")).astype(np.float32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    greenness = g - np.maximum(r, b)  # high on the backdrop
    alpha = np.clip((70.0 - greenness) / 40.0, 0.0, 1.0)  # 0 = backdrop, 1 = character
    alpha *= silhouette
    # despill: pull green down to the other channels where it dominates
    g2 = np.minimum(g, np.maximum(r, b) + 10)
    out = np.dstack([r, g2, b, alpha * 255]).clip(0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


results = {}  # frame -> {strength: cutout}
for f in frames:
    p = place[f]
    orig = Image.open(os.path.join(sprite_dir, f + ".png")).convert("RGBA")
    big_mask = orig.getchannel("A").resize((p["w"] * p["scale"], p["h"] * p["scale"]), Image.NEAREST)
    mask = Image.new("L", (832, 1216), 0)
    mask.paste(big_mask, (p["x"], p["y"]))
    # allow the redraw to stray ~1 original pixel outside the outline, softly
    mask = mask.filter(ImageFilter.MaxFilter(2 * (p["scale"] // 2) + 1)).filter(ImageFilter.GaussianBlur(6))
    sil = np.asarray(mask).astype(np.float32) / 255.0
    box = (max(p["x"] - p["scale"], 0), max(p["y"] - p["scale"], 0),
           min(p["x"] + p["w"] * p["scale"] + p["scale"], 832), min(p["y"] + p["h"] * p["scale"] + p["scale"], 1216))
    results[f] = {}
    for s in strengths:
        found = sorted(glob.glob(os.path.join(sd_out, s, f, "*.png")))
        if not found:
            continue
        cut = key_green(Image.open(found[-1]), sil).crop(box)
        cut.save(os.path.join(out_dir, f"{f}_{s}_big.png"))
        # in-game 4x size (same as the engine would draw at 1280x800)
        game = cut.resize(((p["w"] + 2) * 4, (p["h"] + 2) * 4), Image.LANCZOS)
        game.save(os.path.join(out_dir, f"{f}_{s}_4x.png"))
        results[f][s] = (cut, game)
    results[f]["orig"] = (orig, None)

try:
    font = ImageFont.truetype("arial.ttf", 22)
except OSError:
    font = ImageFont.load_default()


def checker(sheet, x, y, w, h, step):
    for cy in range(0, h, step):
        for cx in range(0, w, step):
            shade = 70 if (cx // step + cy // step) % 2 else 58
            sheet.paste((shade, shade, shade + 8, 255), (x + cx, y + cy, x + min(cx + step, w), y + min(cy + step, h)))


def make_sheet(rows, cell, out_path, step):
    pad, label_h = 16, 34
    W = pad + len(frames) * (cell[0] + pad)
    H = pad + len(rows) * (label_h + cell[1] + pad)
    sheet = Image.new("RGBA", (W, H), (40, 40, 48, 255))
    d = ImageDraw.Draw(sheet)
    for r, (label, get) in enumerate(rows):
        y0 = pad + r * (label_h + cell[1] + pad)
        d.text((pad, y0), label, fill=(235, 235, 235, 255), font=font)
        for c, f in enumerate(frames):
            im = get(f)
            if im is None:
                continue
            x = pad + c * (cell[0] + pad)
            y = y0 + label_h
            checker(sheet, x, y, cell[0], cell[1], step)
            sheet.alpha_composite(im, (x + (cell[0] - im.width) // 2, y + (cell[1] - im.height) // 2))
    sheet.convert("RGB").save(out_path)
    print(out_path, sheet.size)


def fit(im, h, resample):
    return im.resize((max(1, round(im.width * h / im.height)), h), resample)


BIG_H = 440
rows = [("Original (pixels enlarged)", lambda f: fit(results[f]["orig"][0], BIG_H, Image.NEAREST))]
for s in strengths:
    rows.append((f"SDXL redraw, strength {s[1:]}", lambda f, s=s: fit(results[f][s][0], BIG_H, Image.LANCZOS) if s in results[f] else None))
make_sheet(rows, (230, BIG_H), os.path.join(out_dir, "sd_compare_large.png"), 16)

# true in-game size at 4x, shown at 2x screen zoom so it is easy to see
rows = [("Original at 4x (as the 1280x800 game would show it, zoom 2)",
         lambda f: results[f]["orig"][0].resize((results[f]["orig"][0].width * 8, results[f]["orig"][0].height * 8), Image.NEAREST))]
for s in strengths:
    rows.append((f"SDXL {s[1:]} at 4x, zoom 2",
                 lambda f, s=s: results[f][s][1].resize((results[f][s][1].width * 2, results[f][s][1].height * 2), Image.NEAREST) if s in results[f] else None))
make_sheet(rows, (150, 290), os.path.join(out_dir, "sd_compare_ingame.png"), 8)
