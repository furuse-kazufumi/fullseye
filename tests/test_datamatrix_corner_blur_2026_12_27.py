# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Truth: symbol drawn by sub-pixel counting, symmetric blur, known corners. Noise at wide blur and small sharp modules were made worse by a fixed 1 px filter."""
import numpy as np
from scipy import ndimage
import dmsym



def draw(M, mod, a, g, blur, no, dots=False, S=6):
    R, C = M.shape
    H = int(1.25 * mod * np.hypot(R, C) + 12)
    c = np.array([H / 2, H / 2]) + g.uniform(-0.5, 0.5, 2)
    e = (np.arange(H * S) + 0.5) / S - 0.5
    x, y = np.meshgrid(e, e)
    u = ((x - c[0]) * np.cos(a) + (y - c[1]) * np.sin(a)) / mod + C / 2
    v = (-(x - c[0]) * np.sin(a) + (y - c[1]) * np.cos(a)) / mod + R / 2
    i, j = (np.floor(v).astype(int), np.floor(u).astype(int))
    q = (i >= 0) & (j >= 0) & (i < R) & (j < C)
    d = np.zeros(q.shape)
    d[q] = M[i[q], j[q]]
    if dots:
        d *= np.hypot(u - j - 0.5, v - i - 0.5) < 0.42
    im = 1 - 0.8 * d.reshape(H, S, H, S).mean((1, 3))
    im = ndimage.gaussian_filter(im, blur) if blur else im
    im = im + g.normal(0, no, im.shape)
    K = np.array([[-C / 2, -R / 2], [C / 2, -R / 2], [C / 2, R / 2], [-C / 2, R / 2]]) * mod
    co, s = (np.cos(a), np.sin(a))
    return (im, (np.c_[K[:, 0] * co - K[:, 1] * s, K[:, 0] * s + K[:, 1] * co] + c)[:, ::-1])
M = np.array(dmsym.dm_encode('TRUTH-0042')['modules'])



def err(mod, blur, noise, k=8):
    e = []
    for i in range(k):
        g = np.random.default_rng(i)
        im, t = draw(M, mod, g.uniform(-0.7, 0.7), g, blur, noise, S=6)
        c = dmsym.dm_locate(im)['corners']
        e.append(min((np.abs(np.roll(c, j, 0) - t).max() for j in range(4))))
    return float(np.median(e))



def test_small_sharp_modules():
    assert err(2.0, 0, 0) < 0.2



def test_blur():
    assert err(6.0, 0.9, 0) < 0.12



def test_wide_blur_with_noise():
    assert err(10.0, 3.0, 0.05) < 1.05
