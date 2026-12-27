"""Brush strokes and scratches smoothed out of a full-size painting (2560x1600), ink lines kept sharp; no redraw.

usage: smooth_big.py IN OUT AMOUNT      AMOUNT 1 light .. 3 strong; about half a minute, in strips on 8 cores
"""
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image, ImageFilter

from smooth_strokes import blur

EDGE = 72    # more than all the steps together reach


def bilateral(a, reach, step, tone, space):
    """Each pixel becomes the mean of those around it of about its own colour, every step-th one looked at."""
    r = reach * step
    p = np.pad(a, ((r, r), (r, r), (0, 0)), mode='edge')
    h, w = a.shape[:2]
    tone = tone * np.clip(0.3 + 1.6 * blur(a.max(-1, keepdims=True), 3), 0.3, 1)    # gentler in the dark
    guide = blur(a, 0.8)
    q0 = np.pad(guide, ((r, r), (r, r), (0, 0)), mode='edge')
    total, weight = np.zeros_like(a), np.zeros((h, w, 1), np.float32)
    k = -1 / (2 * tone * tone)
    for dy in range(-r, r + 1, step):
        for dx in range(-r, r + 1, step):
            if dy * dy + dx * dx > r * r:
                continue
            s = np.s_[r + dy:r + dy + h, r + dx:r + dx + w]
            m = np.exp(((q0[s] - guide) ** 2).sum(-1, keepdims=True) * k - (dx * dx + dy * dy) / (2 * space * space))
            total += p[s] * m
            weight += m
    return total / weight


def strip(job):
    im, amount = job
    a = im.astype(np.float32) / 255
    # thin light scratches: opened away where they are only a little lighter than what is round them
    small = Image.fromarray(im)
    opened = np.asarray(small.filter(ImageFilter.MinFilter(7)).filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(1))).astype(np.float32) / 255
    over = (a - opened).max(-1, keepdims=True)
    scratch = np.clip(over / 0.05, 0, 1) * np.clip((0.12 + 0.07 * amount - over) / 0.05, 0, 1)
    out = a * (1 - scratch) + opened * scratch
    for step in (1, 2, 3, 2, 1)[:2 + int(amount)]:
        out = bilateral(out, 4, step, 0.045 + 0.028 * amount, 3 * step)
    ink = np.clip((blur(a, 6) - a).max(-1) * 6 - 0.8 - 0.15 * amount, 0, 1)[..., None]    # the drawn lines, put back
    out = out * (1 - ink) + blur(a, 0.6) * ink
    return (out * 255).clip(0, 255).round().astype(np.uint8)


if __name__ == '__main__':
    im = np.asarray(Image.open(sys.argv[1]).convert('RGB'))
    h, n = im.shape[0], 16
    cuts = [h * i // n for i in range(n + 1)]
    jobs = [(im[max(0, a - EDGE):b + EDGE], float(sys.argv[3])) for a, b in zip(cuts, cuts[1:])]
    with Pool(8) as pool:
        parts = pool.map(strip, jobs, chunksize=1)
    out = [p[min(a, EDGE):min(a, EDGE) + b - a] for p, a, b in zip(parts, cuts, cuts[1:])]
    Image.fromarray(np.concatenate(out)).save(sys.argv[2])
