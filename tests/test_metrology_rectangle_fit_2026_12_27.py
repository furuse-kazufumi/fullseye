# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""apply_metrology_model, rectangles. Truth: a rotated rectangle whose Gaussian-blurred image is a closed form
(product of two erf edges in the rectangle's own frame), so no pixel-area code is involved."""
import numpy as np
import pytest
from scipy.special import erf
import measure
import metrology as mt

TRUE = (60.3, 60.7, 0.3, 40.0, 20.0)


def image(row, col, phi, l1, l2, sigma=1.0, size=120):
    y, x = np.mgrid[:size, :size]
    u = (x - col) * np.cos(phi) + (y - row) * np.sin(phi)
    v = -(x - col) * np.sin(phi) + (y - row) * np.cos(phi)
    box = lambda t, h: 0.5 * (erf((t + h) / sigma / 2 ** .5) - erf((t - h) / sigma / 2 ** .5))
    return box(u, l1) * box(v, l2)


def fit(im, nominal, n):
    m = mt.create_metrology_model()
    mt.add_metrology_object_rectangle2_measure(m, *nominal, n=n)
    return mt.apply_metrology_model(m, im)[0]


def mean_side_error(noise):
    rng = np.random.default_rng(0)
    im = image(*TRUE)
    e = [[p["l1"] - 40, p["l2"] - 20] for p in
         (fit(im + rng.normal(0, noise, im.shape), (60, 61, .3, 40, 20), 80)["params"] for _ in range(12))]
    return float(np.abs(np.mean(e, 0)).max())


@pytest.mark.parametrize("noise", [0.0, 0.05, 0.1])
def test_sides_do_not_grow_with_noise(noise):
    assert mean_side_error(noise) < 0.05


def test_square_with_two_points_per_side_keeps_its_direction():
    p = fit(image(50.2, 49.7, 0.05, 20, 20, .5, 100), (50, 50, 0.0, 20, 20), 8)["params"]
    turn = (p["phi"] - 0.05 + np.pi / 4) % (np.pi / 2) - np.pi / 4        # a square repeats every 90 deg
    assert abs(turn) < 0.01 and abs(p["l1"] - 20) < 0.05 and abs(p["l2"] - 20) < 0.05


def test_nominal_off_by_more_than_a_pixel():
    p = fit(image(*TRUE), (61.5, 59.5, .33, 41.5, 18.5), 40)["params"]
    assert np.allclose([p[k] for k in ("row", "col", "phi", "l1", "l2")], TRUE, atol=0.03)


def test_missing_side_is_refused():
    im = image(*TRUE)
    y, x = np.mgrid[:120, :120]
    im[(x - 60.7) * np.cos(.3) + (y - 60.3) * np.sin(.3) > 25] = 1.0       # one short side is hidden
    r = fit(im, (60, 61, .3, 40, 20), 40)
    assert r["params"] is None and "side" in r["error"]


def test_outlier_stays_visible_in_rms():
    t = np.linspace(-.9, .9, 10)
    p = np.vstack([np.c_[0 * t - 20, 40 * t], np.c_[20 * t, 0 * t + 40], np.c_[0 * t + 20, 40 * t], np.c_[20 * t, 0 * t - 40]])
    p[3, 0] -= 4
    q, rms = mt._fit("rect", p, (0, 0, 0, 40, 20), np.repeat(np.arange(4), 10))
    assert abs(q["l1"] - 40) < 1e-6 and abs(q["l2"] - 20) < 1e-6
    assert rms == pytest.approx(4 / 40 ** .5, rel=1e-6)
