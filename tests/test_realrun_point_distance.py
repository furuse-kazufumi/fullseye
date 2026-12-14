# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Point-to-region distances (realrun.distance.point_distance): the solid rule against
the region's outline (distance to the nearest edge when outside, the farthest corner),
the pixel rule against every pixel centre of the dense mask."""
import itertools
import math

import numpy as np
import pytest

import realrun as R
from realrun.contour import contours
from realrun.runset import Frame, RunSet


def _regions():
    rng = np.random.default_rng(21)
    out = []
    while len(out) < 60:
        h, w = int(rng.integers(1, 8)), int(rng.integers(1, 10))
        if len(out) % 2:
            m = rng.random((h, w)) < 0.5
            m.flat[int(rng.integers(m.size))] = True
            out.append(RunSet.from_dense(m))
        else:
            n = int(rng.integers(1, 8))
            rows = rng.integers(0, h, n)
            s = rng.random(n) * w
            X = RunSet.from_rows(rows, s, s + rng.random(n) * 4 + 0.05, quantum=2 ** -6)
            if len(X):
                out.append(X)
    return out


REGIONS = _regions()


def _seg(p, a, b):
    a, b, p = map(np.asarray, (a, b, p))
    d = b - a
    t = np.clip(np.dot(p - a, d) / np.dot(d, d), 0, 1)
    return float(np.hypot(*(a + t * d - p)))


def _inside(X, p):
    rows = X.rows()[:, 0]
    k = np.flatnonzero(rows == math.floor(p[0]))
    return any(X.starts[j] <= p[1] <= X.ends[j] for j in k)


@pytest.mark.parametrize("i", range(len(REGIONS)))
def test_solid_against_outline(i):
    X = REGIONS[i]
    rng = np.random.default_rng(i)
    polys = contours(X)
    for _ in range(6):
        p = rng.random(2) * 12 - 2
        got = R.point_distance(X, p)
        far = max(math.hypot(*(v - p)) for P in polys for v in P)
        near = 0.0 if _inside(X, p) else min(
            _seg(p, P[k], P[(k + 1) % len(P)]) for P in polys for k in range(len(P)))
        assert got["min"] == pytest.approx(near, abs=1e-12)
        assert got["max"] == pytest.approx(far, abs=1e-12)


@pytest.mark.parametrize("i", range(len(REGIONS)))
def test_pixel_against_centres(i):
    X = REGIONS[i]
    rows = X.rows()[:, 0]
    box = ((int(rows.min()), int(rows.max()) + 1), (0, 16))
    m = X.to_dense(box, rule="center") if not X.on_pixel_boundaries() else X.to_dense(box)
    cs = [(a + box[0][0] + 0.5, b + 0.5) for a, b in np.argwhere(m)]
    rng = np.random.default_rng(100 + i)
    for _ in range(4):
        p = rng.random(2) * 12 - 2
        got = R.point_distance(X, p, rule="pixel")
        if not cs:
            assert math.isnan(got["min"]) and math.isnan(got["max"])
            continue
        d = [math.hypot(c[0] - p[0], c[1] - p[1]) for c in cs]
        assert got["min"] == pytest.approx(min(d), abs=1e-12)
        assert got["max"] == pytest.approx(max(d), abs=1e-12)


def test_three_d_pitch_family_and_refusals():
    m = np.zeros((3, 4, 5), bool)
    m[1, 1:3, 2:5] = True
    X = RunSet.from_dense(m, frame=Frame.make(3, pitch=(2.0, 1.0, 0.5)))
    p = (0.5, 0.5, 0.5)
    cs = [(a + 0.5, b + 0.5, c + 0.5) for a, b, c in np.argwhere(m)]
    w = np.array([2.0, 1.0, 0.5])
    d = [float(np.linalg.norm((np.array(c) - p) * w)) for c in cs]
    got = R.point_distance(X, p, rule="pixel")
    assert got["min"] == pytest.approx(min(d)) and got["max"] == pytest.approx(max(d))
    corners = [np.array(c) for c in itertools.product((1, 2), (1, 3), (2, 5))]
    s = R.point_distance(X, p)
    assert s["max"] == pytest.approx(max(np.linalg.norm((c - p) * w) for c in corners))
    assert s["min"] == pytest.approx(np.linalg.norm((np.array([1, 1, 2]) - p) * w))
    a = RunSet.from_rows([0], [0], [2])
    F = R.family_of(a, RunSet.from_rows([5], [5], [6]), RunSet.empty(2))
    e = R.point_distance(F, (0.5, 0.5), family="each")
    assert e["min"][0] == 0 and e["min"][1] == pytest.approx(math.hypot(4.5, 4.5))
    assert math.isnan(e["min"][2])
    assert R.point_distance(F, (0.5, 0.5), family="union")["min"] == 0
    with pytest.raises(Exception):
        R.point_distance(F, (0, 0))
    with pytest.raises(ValueError, match="rule"):
        R.point_distance(a, (0, 0), rule="centre")
    with pytest.raises(ValueError, match="coordinates"):
        R.point_distance(a, (0, 0, 0))
    with pytest.raises(TypeError):
        R.point_distance(np.ones((2, 2)), (0, 0))
