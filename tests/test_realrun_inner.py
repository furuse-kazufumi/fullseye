# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Inner circle and largest inner rectangle (realrun.inner): the rectangle against a
search over every box with corners on run endpoints, the circle against a scan of every
pixel centre's distance to the nearest centre outside."""
import itertools
import math
from fractions import Fraction as Fr

import numpy as np
import pytest

import realrun as R
from realrun import inner as I
from realrun.runset import RunSet


def _regions():
    rng = np.random.default_rng(8)
    out = []
    while len(out) < 80:
        h, w = int(rng.integers(1, 8)), int(rng.integers(1, 10))
        if len(out) % 2:
            m = rng.random((h, w)) < 0.6
            m.flat[int(rng.integers(m.size))] = True
            out.append(RunSet.from_dense(m))
        else:
            n = int(rng.integers(1, 10))
            rows = rng.integers(0, h, n)
            s = np.round(rng.random(n) * w * 4) / 4
            X = RunSet.from_rows(rows, s, s + np.ceil(rng.random(n) * 16) / 4,
                                 quantum=2 ** -4)
            if len(X):
                out.append(X)
    return out


REGIONS = _regions()


def _covers(X, r0, r1, a, b):
    rows = X.rows()[:, 0]
    for r in range(r0, r1):
        k = np.flatnonzero(rows == r)
        if not any(X.ustarts[j] <= a and b <= X.uends[j] for j in k):
            return False
    return True


@pytest.mark.parametrize("i", range(len(REGIONS)))
def test_rectangle_against_all_boxes(i):
    X = REGIONS[i]
    rows = X.rows()[:, 0]
    xs = sorted(set(X.ustarts.tolist()) | set(X.uends.tolist()))
    best = None
    for r0 in range(int(rows.min()), int(rows.max()) + 1):
        for r1 in range(r0 + 1, int(rows.max()) + 2):
            for a, b in itertools.combinations(xs, 2):
                if _covers(X, r0, r1, a, b):
                    key = ((r1 - r0) * (b - a), -r0, -a)
                    if best is None or key > best[0]:
                        best = (key, r0, r1, a, b)
    (area, _, _), r0, r1, a, b = best
    got = I.inner_rectangle1(X)
    q = Fr(X.quantum)
    assert got["rows"] == (r0, r1)
    assert got["cols"] == (float(a * q), float(b * q))
    assert Fr(got["area"]) == area * q


@pytest.mark.parametrize("i", range(1, len(REGIONS), 2))
def test_circle_against_pixel_scan(i):
    X = REGIONS[i]
    m = X.to_dense()
    H, W = m.shape
    ins = np.argwhere(m)
    best = None
    for y, x in ins:
        d = math.inf
        for yy in range(-1, H + 1):
            for xx in range(-1, W + 1):
                if not (0 <= yy < H and 0 <= xx < W and m[yy, xx]):
                    d = min(d, math.hypot(yy - y, xx - x))
        if best is None or d > best[0]:
            best = (d, y, x)
    got = I.inner_circle(X)
    assert got["radius"] == pytest.approx(best[0])
    assert got["center"] == (best[1] + 0.5, best[2] + 0.5)


def test_values():
    m = np.zeros((9, 12), bool)
    m[1:8, 2:11] = True
    X = RunSet.from_dense(m)
    assert I.inner_rectangle1(X) == {"rows": (1, 8), "cols": (2.0, 11.0), "area": 63.0}
    c = I.inner_circle(X)
    assert c == {"center": (4.5, 5.5), "radius": 4.0}   # first of the ties, row-major
    L = RunSet.from_rows([0, 1, 2], [0.5, 0.5, 0.5], [3.25, 1.5, 1.5], quantum=2 ** -8)
    assert I.inner_rectangle1(L) == {"rows": (0, 3), "cols": (0.5, 1.5), "area": 3.0}
    thin = RunSet.from_rows([0], [0.2], [0.4], quantum=2 ** -8)
    assert math.isnan(I.inner_circle(thin)["radius"])     # no pixel centre inside


def test_family_empty_and_refusals():
    a = RunSet.from_rows([0, 1], [0, 0], [3, 2])
    F = R.family_of(a, RunSet.empty(2))
    each = I.inner_rectangle1(F, family="each")
    assert each[0] == I.inner_rectangle1(a) and each[1]["area"] == 0.0
    assert math.isnan(I.inner_circle(F, family="each")[1]["radius"])
    assert I.inner_rectangle1(F, family="union") == I.inner_rectangle1(a)
    with pytest.raises(Exception):
        I.inner_circle(F)
    with pytest.raises(ValueError, match="2-D"):
        I.inner_rectangle1(RunSet.from_dense(np.ones((2, 2, 2), bool)))
    with pytest.raises(TypeError):
        I.inner_circle(np.ones((2, 2)))
