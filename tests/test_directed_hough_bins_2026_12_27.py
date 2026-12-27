# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""hough_line_trans_dir, hough_lines_dir. Truth: single edge points whose line x cos(t) + y sin(t) = rho is known
in closed form, for random angles in the whole half turn."""
import numpy as np
import pytest
import tools_geom as tg

SHAPE = (120, 90)


def one(y, x, t):
    m = np.zeros(SHAPE, bool)
    m[y, x] = True
    (rho, ang, votes), = tg.hough_lines_dir(m, np.full(SHAPE, np.sin(t)), np.full(SHAPE, np.cos(t)), thresh=1)
    return rho, ang


def errors(k=300):
    g = np.random.default_rng(0)
    e = []
    for _ in range(k):
        y, x, t = g.integers(0, 120), g.integers(0, 90), np.radians(g.uniform(1, 179))
        rho, ang = one(y, x, t)
        e.append([rho - (x * np.cos(t) + y * np.sin(t)), np.degrees(ang - t)])
    return np.array(e)


def test_no_constant_offset_and_at_most_half_a_bin():
    e = errors()
    assert np.abs(e.mean(0)).max() < 0.1 and np.abs(e).max() < 0.505        # bins: 1.003 px, 1 deg


@pytest.mark.parametrize("t", [np.radians(179.8), -1e-17, np.pi])
def test_wrap_at_half_a_turn(t):
    rho, ang = one(50, 40, t)                                                # the vertical line x = 40, up to 0.2 deg
    assert ang == 0.0 and rho == pytest.approx(40, abs=0.7)
