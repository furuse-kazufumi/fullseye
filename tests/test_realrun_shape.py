# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Shape features (realrun.shape): central moments against exact rational integrals over
the run boxes, Hu's invariants against their invariances and known values, circularity
against the box corners, roundness against a fine sampling of the outline."""
import math
from fractions import Fraction as Fr

import numpy as np
import pytest

import realrun as R
from realrun import shape as S
from realrun.contour import contours
from realrun.runset import RunSet


def _regions():
    rng = np.random.default_rng(81)
    out = []
    while len(out) < 60:
        h, w = int(rng.integers(1, 9)), int(rng.integers(1, 11))
        if len(out) % 2:
            m = rng.random((h, w)) < 0.6
            m.flat[int(rng.integers(m.size))] = True
            out.append(RunSet.from_dense(m))
        else:
            n = int(rng.integers(1, 10))
            rows = rng.integers(0, h, n) + int(rng.integers(-3, 4))
            s = np.round(rng.random(n) * w * 4) / 4 - 2
            X = RunSet.from_rows(rows, s, s + np.ceil(rng.random(n) * 16) / 4,
                                 quantum=2 ** -4)
            if len(X):
                out.append(X)
    return out


REGIONS = _regions()


def _exact_boxes(X):
    q = Fr(X.quantum)
    r = X.rows()[:, 0]
    return [(Fr(int(r[k])), Fr(int(r[k])) + 1, X.ustarts[k] * q, X.uends[k] * q)
            for k in range(len(X))]


def _exact_central(X):
    B = _exact_boxes(X)
    a = sum((yb - ya) * (xb - xa) for ya, yb, xa, xb in B)
    cy = sum((yb * yb - ya * ya) / 2 * (xb - xa) for ya, yb, xa, xb in B) / a
    cx = sum((yb - ya) * (xb * xb - xa * xa) / 2 for ya, yb, xa, xb in B) / a

    def mu(p, q):
        return sum(((yb - cy) ** (p + 1) - (ya - cy) ** (p + 1)) / (p + 1)
                   * ((xb - cx) ** (q + 1) - (xa - cx) ** (q + 1)) / (q + 1)
                   for ya, yb, xa, xb in B)
    return a, cy, cx, mu


@pytest.mark.parametrize("i", range(len(REGIONS)))
def test_central_moments_exact(i):
    X = REGIONS[i]
    _, _, _, mu = _exact_central(X)
    got = S.central_moments(X)
    assert got
    scale = max(1.0, max(abs(float(mu(p, q))) for p, q in
                         [(2, 0), (0, 2), (3, 0), (0, 3)]))
    for key in got:
        p, q = int(key[2]), int(key[3])
        assert got[key] == pytest.approx(float(mu(p, q)), abs=1e-9 * scale), key


@pytest.mark.parametrize("i", range(len(REGIONS)))
def test_circularity_against_corners(i):
    X = REGIONS[i]
    a, cy, cx, _ = _exact_central(X)
    r2 = max((y - cy) ** 2 + (x - cx) ** 2
             for ya, yb, xa, xb in _exact_boxes(X) for y in (ya, yb) for x in (xa, xb))
    assert S.circularity(X) == pytest.approx(float(a) / (math.pi * float(r2)), rel=1e-12)
    assert 0 < S.circularity(X) <= 1


def _sampled_roundness(X, n=4000):
    _, cy, cx, _ = _exact_central(X)
    c = np.array([float(cy), float(cx)])
    total_l = s1 = s2 = 0.0
    t = (np.arange(n) + 0.5) / n
    for P in contours(X):
        Q = np.roll(P, -1, axis=0)
        for a, b in zip(P, Q):
            L = float(np.hypot(*(b - a)))
            d = np.hypot(*(a[:, None] + (b - a)[:, None] * t - c[:, None]))
            total_l += L
            s1 += L * d.mean()
            s2 += L * (d * d).mean()
    mu = s1 / total_l
    return mu, math.sqrt(max(s2 / total_l - mu * mu, 0.0))


@pytest.mark.parametrize("i", range(0, len(REGIONS), 3))
def test_roundness_against_sampling(i):
    X = REGIONS[i]
    got = S.roundness(X)
    mu, sigma = _sampled_roundness(X)
    assert got["distance"] == pytest.approx(mu, rel=1e-6)
    assert got["sigma"] == pytest.approx(sigma, abs=1e-5 * mu)
    assert got["roundness"] == pytest.approx(1 - got["sigma"] / got["distance"])


def test_known_values_of_a_rectangle():
    X = RunSet.from_dense(np.ones((3, 5), bool))
    m = S.central_moments(X)
    assert m["mu20"] == pytest.approx(5 * 27 / 12)
    assert m["mu02"] == pytest.approx(3 * 125 / 12)
    for k in ("mu11", "mu30", "mu21", "mu12", "mu03"):
        assert m[k] == pytest.approx(0, abs=1e-9)
    assert S.circularity(X) == pytest.approx(15 / (math.pi * (9 + 25) / 4))
    sq = RunSet.from_dense(np.ones((4, 4), bool))
    h = S.hu_moments(sq)
    assert h[0] == pytest.approx(1 / 6)
    assert np.allclose(h[1:], 0, atol=1e-12)
    one = RunSet.from_dense(np.ones((1, 1), bool))
    assert S.circularity(one) == pytest.approx(2 / math.pi)
    # a unit square: distance from the centre to the outline averages
    # (sqrt(2) + asinh(1)) / 4 along its length
    r = S.roundness(one)
    assert r["distance"] == pytest.approx((math.sqrt(2) + math.asinh(1)) / 4)


def test_circularity_of_a_large_disc_tends_to_one():
    n = 401
    y, x = np.mgrid[:n, :n] + 0.5
    m = (y - n / 2) ** 2 + (x - n / 2) ** 2 <= (n / 2) ** 2
    X = RunSet.from_dense(m)
    assert 0.98 < S.circularity(X) <= 1
    assert S.roundness(X)["roundness"] > 0.995


@pytest.mark.parametrize("i", range(1, len(REGIONS), 2))
def test_hu_invariances(i):
    X = REGIONS[i]
    m = X.to_dense(box=((int(X.rows()[:, 0].min()), int(X.rows()[:, 0].max()) + 1),
                        (int(math.floor(X.starts.min())), int(math.ceil(X.ends.max())))))
    h = S.hu_moments(RunSet.from_dense(m))
    scale = np.abs(h) + 1e-12
    for g, flip in ((m.T, True), (np.rot90(m), False), (m[::-1], True),
                    (np.kron(m, np.ones((3, 3), bool)), False)):
        hg = S.hu_moments(RunSet.from_dense(g.copy()))
        want = h.copy()
        if flip:
            want[6] = -want[6]
        assert np.allclose(hg, want, rtol=1e-8, atol=1e-12 * scale.max()), (g.shape, flip)
    moved = R.translate(RunSet.from_dense(m).with_extent(None), (5, -7))
    assert np.allclose(S.hu_moments(moved), h, rtol=1e-8, atol=1e-14)


def test_families_and_empty():
    regs = [r.with_extent(None) for r in REGIONS[1:8:2]]
    F = R.family_of(*regs)
    with pytest.raises(Exception):
        S.circularity(F)
    c = S.circularity(F, family="each")
    assert np.allclose(c, [S.circularity(r) for r in regs])
    m = S.central_moments(F, family="each")
    assert np.allclose(m["mu30"], [S.central_moments(r)["mu30"] for r in regs])
    h = S.hu_moments(F, family="each")
    assert h.shape == (len(regs), 7)
    rr = S.roundness(F, family="each")
    assert [d["distance"] for d in rr] == pytest.approx(
        [S.roundness(r)["distance"] for r in regs])
    u = R.union(R.union(regs[0], regs[1]), R.union(regs[2], regs[3]))
    assert S.circularity(F, family="union") == pytest.approx(S.circularity(u))
    E = RunSet.empty(2)
    assert math.isnan(S.circularity(E))
    empty_moments = S.central_moments(E)
    assert empty_moments
    assert all(math.isnan(v) for v in empty_moments.values())
    assert np.isnan(S.hu_moments(E)).all()
    assert math.isnan(S.roundness(E)["roundness"])
    with pytest.raises(ValueError):
        S.circularity(RunSet.from_dense(np.ones((2, 2, 2), bool)))
    with pytest.raises(TypeError):
        S.hu_moments(np.ones((2, 2)))


# ------------------------------------------------------- Cauchy-Crofton perimeter ---
def _dense_crofton(m):
    """The same sum on a pixel mask: pixels that change when the mask is moved by v."""
    P = np.pad(m, 2)
    tot = 0.0
    for w, (dr, dc) in zip(S._CROFTON2_W, S._CROFTON2_DIRS):
        moved = np.roll(np.roll(P, dr, axis=0), dc, axis=1)
        tot += w * float(np.count_nonzero(P ^ moved)) / math.hypot(dr, dc)
    return math.pi / 2 * tot


def _disc(r, cy=0.21, cx=0.37):
    rows, s, e = [], [], []
    for y in range(-r - 2, r + 3):
        h = r * r - (y + 0.5 - cy) ** 2
        if h > 0:
            rows.append(y)
            s.append(cx - math.sqrt(h))
            e.append(cx + math.sqrt(h))
    return RunSet.from_rows(rows, s, e, ndim=2)


def test_crofton_weights_and_edge_range():
    assert sum(S._CROFTON2_W) == pytest.approx(1.0, abs=1e-15)
    assert S._CROFTON2_W[0] == S._CROFTON2_W[4] and S._CROFTON2_W[2] == S._CROFTON2_W[6]
    th = np.linspace(0, math.pi, 20001)
    f = math.pi / 2 * sum(w * np.abs(np.cos(th - math.atan2(r, c)))
                          for w, (r, c) in zip(S._CROFTON2_W, S._CROFTON2_DIRS))
    assert 0.985 < f.min() < 0.986 and 1.013 < f.max() < 1.0131


@pytest.mark.parametrize("i", range(1, len(REGIONS), 2))
def test_perimeter_crofton_against_pixels(i):
    X = REGIONS[i]                       # pixel masks, painted back without loss
    assert S.perimeter_crofton(X) == pytest.approx(_dense_crofton(X.to_dense()), rel=1e-12)


def test_perimeter_crofton_discs_converge():
    for r, tol in ((5, 4e-3), (20, 5e-4), (50, 2e-4)):
        assert S.perimeter_crofton(_disc(r)) / (2 * math.pi * r) == pytest.approx(1, abs=tol)


def test_perimeter_crofton_invariance_and_additivity():
    X = _disc(9)
    p = S.perimeter_crofton(X)
    assert S.perimeter_crofton(R.translate(X, (3, 0.625))) == pytest.approx(p, rel=1e-12)
    assert S.perimeter_crofton(R.translate(X, (-7, 11))) == pytest.approx(p, rel=1e-12)
    Y = R.translate(X, (0, 40))
    assert S.perimeter_crofton(R.union(X, Y)) == pytest.approx(2 * p, rel=1e-12)
    # longer runs, longer perimeter: only the ends along the last axis change
    wide = RunSet.from_rows([0, 1, 2], [0, 0, 0], [10, 10, 10.5], ndim=2)
    assert S.perimeter_crofton(wide) > S.perimeter_crofton(
        RunSet.from_rows([0, 1, 2], [0, 0, 0], [10, 10, 10], ndim=2))


def test_perimeter_crofton_families_empty_and_2d_intrinsic_volumes():
    regs = [r.with_extent(None) for r in REGIONS[1:8:2]]
    F = R.family_of(*regs)
    with pytest.raises(TypeError):
        S.perimeter_crofton(F)
    assert np.allclose(S.perimeter_crofton(F, family="each"),
                       [S.perimeter_crofton(r) for r in regs])
    u = R.union(R.union(regs[0], regs[1]), R.union(regs[2], regs[3]))
    assert S.perimeter_crofton(F, family="union") == pytest.approx(S.perimeter_crofton(u))
    assert S.perimeter_crofton(RunSet.empty(2)) == 0
    with pytest.raises(ValueError):
        S.perimeter_crofton(RunSet.from_dense(np.ones((2, 2, 2), bool)))
    X = _disc(12)
    v0, v1, v2 = R.intrinsic_volumes(X)
    assert (v0, v1, v2) == (R.euler_number(X), S.perimeter_crofton(X) / 2, X.area())
    assert R.intrinsic_volumes(RunSet.empty(2)) == (0.0, 0.0, 0.0)
    assert len(R.intrinsic_volumes(F, family="each")) == len(regs)
