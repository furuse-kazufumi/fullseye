# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""find_ncc_model(subpixel="interpolation"). Truth: one tilted Gaussian spot given by a formula, moved by known
sub-pixel shifts."""
import numpy as np
import matching as ma

Y, X = np.mgrid[:64, :64]


def spot(dy, dx, tilt, long=5.0, short=2.0):
    y, x = Y - 30 - dy, X - 30 - dx
    u, v = x * np.cos(tilt) + y * np.sin(tilt), -x * np.sin(tilt) + y * np.cos(tilt)
    return np.exp(-u * u / 2 / long ** 2 - v * v / 2 / short ** 2)


def worst(tilt, noise=0.0):
    model = ma.create_ncc_model(spot(0, 0, tilt)[16:45, 16:45])
    g = np.random.default_rng(2)
    e = []
    for _ in range(12):
        d = g.uniform(-2, 2, 2)
        r = ma.find_ncc_model(model, spot(*d, tilt) + g.normal(0, noise, X.shape), subpixel="interpolation")
        e.append([r["row_sub"] - 30 - d[0], r["col_sub"] - 30 - d[1]])
    return float(np.abs(e).max())


def test_tilted_pattern():
    for tilt in (0.4, 0.8, -0.6):
        assert worst(tilt) < 0.08
        assert worst(tilt, 0.01) < 0.12


def test_upright_pattern_is_as_good_as_before():
    assert worst(0.0) < 0.06


def test_peak_on_the_border_of_the_score_map():
    im = spot(0, 0, .6)
    r = ma.find_ncc_model(ma.create_ncc_model(im[:41, :41]), im[:41, :50], subpixel="interpolation")
    assert r["row_sub"] == r["row"] and np.isfinite(r["col_sub"])
