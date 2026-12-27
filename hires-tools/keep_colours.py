"""A redraw given the colours and light of the picture it was made from (its own lines and clean surfaces stay).

usage: keep_colours.py REDRAW ORIGINAL OUT [RADIUS]
A guided filter: round each spot the original's colours are fitted as a linear function of the redraw's, so light and
colour come back but follow the redraw's edges - no glow across an outline, no strokes, no ghosts of small marks."""
import sys

import numpy as np
from PIL import Image


def box(a, r):
    """Mean over a (2r+1) square, edges repeated."""
    for ax in (0, 1):
        p = np.pad(a, [(r + 1, r) if i == ax else (0, 0) for i in range(a.ndim)], mode='edge').cumsum(ax)
        n = a.shape[ax]
        a = (np.take(p, np.arange(2 * r + 1, 2 * r + 1 + n), axis=ax) - np.take(p, np.arange(0, n), axis=ax)) / (2 * r + 1)
    return a


def guided(guide, want, r, eps):
    mg, mw = box(guide, r), box(want, r)
    cov_gg = box(guide[..., :, None] * guide[..., None, :], r) - mg[..., :, None] * mg[..., None, :]
    cov_gw = box(guide[..., :, None] * want[..., None, :], r) - mg[..., :, None] * mw[..., None, :]
    a = np.linalg.solve(cov_gg + eps * np.eye(3), cov_gw)
    b = mw - (mg[..., None, :] @ a)[..., 0, :]
    ma = box(a.reshape(a.shape[:2] + (9,)), r).reshape(a.shape)
    return (guide[..., None, :] @ ma)[..., 0, :] + box(b, r)


if __name__ == '__main__':
    a, b = (np.asarray(Image.open(f).convert('RGB')).astype(np.float64) / 255 for f in sys.argv[1:3])
    r = int(sys.argv[4]) if len(sys.argv) > 4 else 14
    out = guided(a, b, r, 4e-4)
    # solid black stays solid black
    dark = np.clip((box(b.max(-1, keepdims=True), 3) - 0.02) / 0.05, 0, 1)
    Image.fromarray(((out * dark).clip(0, 1) * 255).round().astype(np.uint8)).save(sys.argv[3])
