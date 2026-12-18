# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Convex hull and hull features (realrun.hull) against references written with exact
fractions: the hull of every run corner, chords of that hull, a point-in-hull test for
pixel centres, the largest pairwise corner distance, enclosing circles through two or
three hull vertices and a scan of rectangle angles."""
import itertools
import math
from fractions import Fraction as Fr

import numpy as np
import pytest

import realrun as R
from realrun import hull as H
from realrun.runset import RunSet


def _corners(X):
    q = Fr(X.quantum)
    pts = set()
    for r, s, e in zip(X.rows()[:, 0], X.ustarts, X.uends):
        for h in (int(r), int(r) + 1):
            for x in (int(s), int(e)):
                pts.add((Fr(h), Fr(x) * q))
    return sorted(pts)


def _cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _hull(pts):
    pts = sorted(set(pts))
    if len(pts) < 3:
        return pts
    lo, up = [], []
    for p in pts:
        while len(lo) >= 2 and _cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and _cross(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


def _chord(hull, y):
    xs = []
    for i in range(len(hull)):
        a, b = hull[i], hull[(i + 1) % len(hull)]
        if a[0] == y:
            xs.append(a[1])
        if a[0] != b[0] and (a[0] - y) * (b[0] - y) <= 0:
            xs.append(a[1] + (b[1] - a[1]) * (y - a[0]) / (b[0] - a[0]))
    return min(xs), max(xs)


def _in_hull(hull, p):
    if len(hull) == 1:
        return p == hull[0]
    if len(hull) == 2:
        a, b = hull
        return (_cross(a, b, p) == 0 and min(a[0], b[0]) <= p[0] <= max(a[0], b[0])
                and min(a[1], b[1]) <= p[1] <= max(a[1], b[1]))
    return all(_cross(hull[k], hull[(k + 1) % len(hull)], p) >= 0 for k in range(len(hull)))


def _regions():
    rng = np.random.default_rng(4)
    out = []
    while len(out) < 120:
        h, w = int(rng.integers(1, 9)), int(rng.integers(1, 12))
        if len(out) % 2:
            m = rng.random((h, w)) < 0.4
            m.flat[int(rng.integers(m.size))] = True
            out.append((RunSet.from_dense(m), w))
        else:
            n = int(rng.integers(1, 8))
            rows = rng.integers(0, h, n)
            s = rng.random(n) * w
            X = RunSet.from_rows(rows, s, s + rng.random(n) * 3 + 0.01, quantum=2 ** -4)
            if len(X):
                out.append((X, w + 4))
    return out


REGIONS = _regions()


@pytest.mark.parametrize("i", range(len(REGIONS)))
def test_hull_and_fill(i):
    X, _ = REGIONS[i]
    ref = _hull(_corners(X))
    P = H.convex_hull(X)
    assert sorted(map(tuple, P.tolist())) == sorted((float(a), float(b)) for a, b in ref)
    area = abs(sum(ref[k][0] * ref[(k + 1) % len(ref)][1] - ref[(k + 1) % len(ref)][0]
                   * ref[k][1] for k in range(len(ref)))) / 2
    assert H.hull_area(X) == pytest.approx(float(area), abs=1e-9)
    assert H.convexity(X) == pytest.approx(X.area() / float(area))
    C = H.convex_fill(X)
    q = Fr(X.quantum)
    rows = C.rows()[:, 0]
    rr = X.rows()[:, 0]
    for r in range(int(rr.min()), int(rr.max()) + 1):
        a0, b0 = _chord(ref, Fr(r))
        a1, b1 = _chord(ref, Fr(r + 1))
        a = math.ceil(max(a0, a1) / q) * q
        b = math.floor(min(b0, b1) / q) * q
        k = np.flatnonzero(rows == r)
        if b > a:
            assert len(k) == 1
            assert Fr(int(C.ustarts[k[0]])) * q == a and Fr(int(C.uends[k[0]])) * q == b
        else:
            assert not len(k)
    assert not len(R.difference(X.with_extent(None), C.with_extent(None)))
    assert H.convex_fill(C).equals(C)
    assert np.array_equal(np.sort(H.convex_hull(C), 0), np.sort(P, 0))


@pytest.mark.parametrize("i", range(1, len(REGIONS), 2))
def test_pixel_rule(i):
    X, w = REGIONS[i]
    rr = X.rows()[:, 0]
    box = ((int(rr.min()), int(rr.max()) + 1), (0, w))
    m = X.to_dense(box)
    hull = _hull([(Fr(2 * a + 1), Fr(2 * b + 1)) for a, b in np.argwhere(m)])
    exp = np.zeros_like(m)
    for a, b in itertools.product(range(m.shape[0]), range(m.shape[1])):
        exp[a, b] = _in_hull(hull, (Fr(2 * a + 1), Fr(2 * b + 1)))
    C = H.convex_fill(X, "pixel")
    assert np.array_equal(C.to_dense(box), exp)
    assert H.convex_fill(C, "pixel").equals(C)


@pytest.mark.parametrize("i", range(0, len(REGIONS), 3))
def test_diameter_circle_rectangle(i):
    X, _ = REGIONS[i]
    cs = _corners(X)
    pts = np.array([[float(a), float(b)] for a, b in cs])
    d = H.diameter(X)
    assert d["length"] == pytest.approx(max(math.dist(a, b) for a in pts for b in pts))
    assert math.dist(d["p0"], d["p1"]) == pytest.approx(d["length"])
    c = H.smallest_circle(X)
    assert np.all(np.hypot(*(pts - c["center"]).T) <= c["radius"] + 1e-9)
    hv = np.array([[float(a), float(b)] for a, b in _hull(cs)])
    best = math.inf
    for a, b in itertools.combinations(range(len(hv)), 2):
        o, r = H._circle2(hv[a], hv[b])
        if np.all(np.hypot(*(hv - o).T) <= r + 1e-9):
            best = min(best, r)
    for a, b, k in itertools.combinations(range(len(hv)), 3):
        o, r = H._circle3(hv[a], hv[b], hv[k])
        if np.all(np.hypot(*(hv - o).T) <= r + 1e-9):
            best = min(best, r)
    assert c["radius"] == pytest.approx(best, abs=1e-9)
    rc = H.smallest_rectangle2(X)
    a = rc["angle"]
    assert -math.pi / 2 < a <= math.pi / 2
    u = np.array([-math.sin(a), math.cos(a)])
    v = np.array([u[1], -u[0]])
    L1, L2 = rc["half_lengths"]
    assert L1 >= L2
    rel = pts - rc["center"]
    assert np.all(np.abs(rel @ u) <= L1 + 1e-9) and np.all(np.abs(rel @ v) <= L2 + 1e-9)
    scan = min(np.ptp(pts @ np.array([math.cos(t), math.sin(t)]))
               * np.ptp(pts @ np.array([-math.sin(t), math.cos(t)]))
               for t in np.linspace(0, math.pi, 1801))
    assert 4 * L1 * L2 <= scan + 1e-9


def test_rectangle_and_disc_values():
    X = RunSet.from_rows([2, 3, 4], [1, 1, 1], [9, 9, 9])
    assert H.convexity(X) == 1
    rc = H.smallest_rectangle2(X)
    assert np.allclose(rc["center"], [3.5, 5]) and np.allclose(rc["half_lengths"], [4, 1.5])
    assert rc["angle"] == pytest.approx(0)
    assert H.diameter(X)["length"] == pytest.approx(math.hypot(3, 8))
    one = RunSet.from_rows([0], [0], [1])
    assert H.diameter(one)["length"] == pytest.approx(math.sqrt(2))
    assert H.smallest_circle(one)["radius"] == pytest.approx(math.sqrt(2) / 2)
    yy, xx = np.mgrid[:201, :201]
    D = RunSet.from_dense((yy - 100) ** 2 + (xx - 100) ** 2 <= 90 ** 2)
    assert H.convexity(D) > 0.98
    assert H.smallest_circle(D)["radius"] == pytest.approx(90.5, abs=0.5)
    assert H.convex_fill(D, "pixel").equals(D)


def test_l_shape_is_filled():
    m = np.zeros((6, 6), bool)
    m[:, 0] = True
    m[5, :] = True
    X = RunSet.from_dense(m)
    C = H.convex_fill(X, "pixel")
    assert np.array_equal(C.to_dense(), np.tril(np.ones((6, 6), bool)))
    assert H.convexity(X) == pytest.approx(11 / 23.5)


def test_family_and_empty():
    a = RunSet.from_rows([0, 1], [0, 0], [2, 4])
    b = RunSet.from_rows([3], [5], [6])
    F = R.family_of(a, b, RunSet.empty(2))
    hulls = H.convex_hull(F, family="each")
    assert len(hulls) == 3 and hulls[2].shape == (0, 2)
    fill = H.convex_fill(F, family="each")
    assert fill.count() == 3 and fill[0].equals(H.convex_fill(a))
    assert np.isnan(H.convexity(F, family="each")[2])
    assert H.hull_area(F, family="each")[2] == 0
    assert np.isnan(H.diameter(F, family="each")[2]["length"])
    assert np.isnan(H.smallest_circle(RunSet.empty(2))["radius"])
    assert np.isnan(H.smallest_rectangle2(RunSet.empty(2))["angle"])
    assert H.hull_area(F, family="union") == pytest.approx(H.hull_area(R.union(a, b)))
    with pytest.raises(Exception):
        H.convex_hull(F)


def test_refusals():
    V = RunSet.from_dense(np.ones((2, 2, 2), bool))
    with pytest.raises(ValueError, match="2-D"):
        H.convex_hull(V)
    with pytest.raises(ValueError, match="rule"):
        H.convex_fill(RunSet.from_rows([0], [0], [1]), "outer")
    with pytest.raises(ValueError, match="pixel-boundary"):
        H.convex_fill(RunSet.from_rows([0], [0.5], [1]), "pixel")
    with pytest.raises(TypeError):
        H.convex_hull(np.ones((2, 2)))
