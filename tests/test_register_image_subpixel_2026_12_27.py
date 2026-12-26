# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""register_image. Truth: scenes that are formulas (sums of Gaussian spots, evaluated at shifted coordinates),
so the shift is known exactly and no resampling is involved."""
import numpy as np
import aoi

Y, X = np.mgrid[:96, :96]


def scene(seed, dy=0.0, dx=0.0):
    g = np.random.default_rng(seed)
    r = g.uniform([12, 12, 1.0, .3], [84, 84, 3.0, 1.0], (20, 4))
    return sum(a * np.exp(-((Y - y - dy) ** 2 + (X - x - dx) ** 2) / 2 / s ** 2) for y, x, s, a in r)


def errors(noise=0.01, **kw):
    g = np.random.default_rng(7)
    out = []
    for k in range(12):
        d = g.uniform(-3, 3, 2)
        a, b = (scene(k % 4, *t) + g.normal(0, noise, X.shape) for t in ((0, 0), d))
        r = aoi.register_image(a, b, **kw)
        out.append([r["dy"] - d[0], r["dx"] - d[1]])
    return np.abs(out)


def test_default_call_reaches_its_step():
    e = errors()
    assert e.max() < 0.15 and np.sqrt(np.mean(e ** 2)) < 0.06


def test_periodic_shifts_stay_exact():
    g = np.random.default_rng(1)
    for smooth in (0.02, 0.1):
        f = np.fft.fftfreq(96)
        a = np.real(np.fft.ifft2(np.fft.fft2(g.random((96, 96))) * np.exp(-(f[:, None] ** 2 + f ** 2) / smooth)))
        r = aoi.register_image(a, np.roll(a, (3, -5), (0, 1)))
        assert (r["dy"], r["dx"]) == (3.0, -5.0) and r["residual"] < 1e-9


def test_search_limit_is_respected():
    a = scene(0)
    r = aoi.register_image(a, scene(0, 2.4, 0), max_shift=2.0)
    assert abs(r["dy"]) <= 2.75
