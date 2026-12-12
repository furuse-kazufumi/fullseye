# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Fixed synthetic inputs for the ``realrun`` benchmark and cost calibration.

Every generator is deterministic (seeded) and numpy-only."""
from __future__ import annotations

import numpy as np


def part_2d(n=1024):
    """Machined-part silhouette: a plate with three holes, a ring and a slot."""
    y, x = np.mgrid[0:n, 0:n]
    m = (np.abs(y - n / 2) < n * 0.35) & (np.abs(x - n / 2) < n * 0.4)
    for cy, cx, r in ((0.3, 0.3, 0.08), (0.3, 0.7, 0.08), (0.7, 0.5, 0.12)):
        m &= (y - cy * n) ** 2 + (x - cx * n) ** 2 > (r * n) ** 2
    d2 = (y - n / 2) ** 2 + (x - n / 2) ** 2
    m |= (d2 < (0.45 * n) ** 2) & (d2 > (0.42 * n) ** 2)
    m[int(0.85 * n):int(0.88 * n), int(0.1 * n):int(0.9 * n)] = True
    return m


def text_2d(n=1024, seed=1):
    """Text-like page: lines of glyph-sized cells made of 1-3 px strokes."""
    rng = np.random.default_rng(seed)
    m = np.zeros((n, n), bool)
    ch, cw = 14, 9
    for top in range(16, n - 24, 22):
        x = 16
        while x < n - 24:
            if rng.random() < 0.15:             # word gap
                x += cw
                continue
            for _ in range(rng.integers(2, 5)):
                t = int(rng.integers(1, 3))
                if rng.random() < 0.5:          # vertical stroke
                    cx = x + int(rng.integers(0, cw - t))
                    y0 = top + int(rng.integers(0, ch // 2))
                    y1 = top + int(rng.integers(ch // 2, ch))
                    m[y0:y1, cx:cx + t] = True
                else:                           # horizontal stroke
                    cy = top + int(rng.integers(0, ch - t))
                    x0 = x + int(rng.integers(0, cw // 2))
                    x1 = x + int(rng.integers(cw // 2, cw))
                    m[cy:cy + t, x0:x1] = True
            x += cw + 2
    return m


def speckle_2d(n, fill, seed=2):
    """Independent pixels set with probability ``fill``."""
    return np.random.default_rng(seed).random((n, n)) < fill


def thin_lines_2d(n=1024, count=100, seed=3):
    """1-px straight segments in random directions."""
    rng = np.random.default_rng(seed)
    m = np.zeros((n, n), bool)
    for _ in range(count):
        y0, x0, y1, x1 = rng.integers(0, n, 4)
        k = int(max(abs(int(y1) - int(y0)), abs(int(x1) - int(x0)))) + 1
        yy = np.rint(np.linspace(y0, y1, k)).astype(np.int64)
        xx = np.rint(np.linspace(x0, x1, k)).astype(np.int64)
        m[yy, xx] = True
    return m


def ball_axes_3d(n=128):
    """A ball with a cylinder through it (along z)."""
    z, y, x = np.ogrid[0:n, 0:n, 0:n]
    c = n / 2.0
    m = ((z - c) ** 2 + (y - c) ** 2 + (x - c) ** 2) <= (n * 0.22) ** 2
    m = m | (((y - c) ** 2 + (x - c) ** 2) <= (n * 0.06) ** 2)
    return np.ascontiguousarray(np.broadcast_to(m, (n, n, n)))


def _box_blur(v, r):
    for ax in range(v.ndim):
        c = np.cumsum(np.pad(v, [(r + 1, r) if a == ax else (0, 0) for a in range(v.ndim)],
                             mode="edge"), axis=ax)
        hi = np.take(c, np.arange(2 * r + 1, c.shape[ax]), axis=ax)
        lo = np.take(c, np.arange(0, c.shape[ax] - 2 * r - 1), axis=ax)
        v = (hi - lo) / (2 * r + 1)
    return v


def porous_3d(n=128, seed=4, porosity=0.3):
    """CT-like porous solid: a cylinder of material with smooth random pores."""
    rng = np.random.default_rng(seed)
    v = _box_blur(rng.standard_normal((n, n, n)).astype(np.float32), 2)
    solid = v > np.quantile(v, porosity)
    z, y, x = np.ogrid[0:n, 0:n, 0:n]
    c = n / 2.0
    cyl = ((y - c) ** 2 + (x - c) ** 2) <= (0.45 * n) ** 2
    cyl = cyl & (z >= 4) & (z < n - 4)
    return np.ascontiguousarray(solid & cyl)


def grey_values(shape, seed=5):
    """Smooth float32 values in [0, 1)."""
    rng = np.random.default_rng(seed)
    v = rng.random(shape, dtype=np.float32)
    if len(shape) == 2:
        y, x = np.mgrid[0:shape[0], 0:shape[1]]
        v = 0.5 * v + 0.5 * (np.sin(x / 17.0) * np.cos(y / 23.0) * 0.5 + 0.5)
    return v.astype(np.float32)


def coverage_mask(shape, cover, seed=6):
    """Domain with about ``cover`` of the pixels: smooth blobs (2D/3D)."""
    rng = np.random.default_rng(seed)
    v = rng.standard_normal(shape).astype(np.float32)
    v = _box_blur(v, 3 if len(shape) == 3 else 6)
    return v > np.quantile(v, 1.0 - cover)
