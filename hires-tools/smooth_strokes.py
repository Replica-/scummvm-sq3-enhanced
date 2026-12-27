"""Brush strokes smoothed out of a painting, its outlines kept sharp (no redraw: every shape stays exactly).
usage: smooth_strokes.py IN OUT AMOUNT      AMOUNT 1 light .. 3 strong (made for 1280x768, before enlarging)"""
import sys
import numpy as np
from PIL import Image, ImageFilter


def blur(a, s):
    r = int(3 * s + 1)
    k = np.exp(-np.arange(-r, r + 1) ** 2 / (2 * s * s)).astype(np.float32)
    k /= k.sum()
    for ax in (0, 1):
        p = np.pad(a, [(r, r) if i == ax else (0, 0) for i in range(a.ndim)], mode='edge')
        a = sum(w * np.take(p, np.arange(i, i + a.shape[ax]), axis=ax) for i, w in enumerate(k))
    return a


def bilateral(a, radius, tone, space):
    """Each pixel becomes the mean of the near ones of about its own colour."""
    p = np.pad(a, ((radius, radius), (radius, radius), (0, 0)), mode='edge')
    h, w = a.shape[:2]
    near = blur(a.max(-1, keepdims=True), 2)
    tone = tone * np.clip(0.3 + 1.6 * near, 0.3, 1)  # gentler in the dark, where edges differ by little
    total, weight = np.zeros_like(a), np.zeros((h, w, 1), np.float32)
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            if dy * dy + dx * dx > radius * radius:
                continue
            q = p[radius + dy:radius + dy + h, radius + dx:radius + dx + w]
            m = np.exp(-((q - a) ** 2).sum(-1, keepdims=True) / (2 * tone * tone) - (dx * dx + dy * dy) / (2 * space * space))
            total += q * m
            weight += m
    return total / weight


if __name__ == '__main__':
    im = np.asarray(Image.open(sys.argv[1]).convert('RGB')).astype(np.float32) / 255
    k = float(sys.argv[3])
    out = im
    for _ in range(int(2 + k)):  # small steps that stop at edges: strokes go, outlines stay
        out = bilateral(out, 4, 0.05 + 0.03 * k, 3)
    # ink lines are thinner than anything the filter keeps: put back what was much darker than its surroundings
    ink = np.clip((blur(im, 4) - im).max(-1) * 6 - 0.9, 0, 1)[..., None]
    out = out * (1 - ink) + im * ink
    Image.fromarray((out * 255).clip(0, 255).round().astype(np.uint8)).save(sys.argv[2])
