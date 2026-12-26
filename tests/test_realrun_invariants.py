# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Moment invariants in HALCON's published forms and the thickness along the main axis."""
import math

import numpy as np
import pytest

import realrun as R
from realrun.invariants import _affine, _psi
from realrun.runset import RunSet
from realrun.shape import _central

RNG = np.random.default_rng(20261215)


def _mask(h, w, p=0.6):
    m = RNG.random((h, w)) < p
    m[0, 0] = True
    return m


def _mu_pixels(m):
    """Central moments (``mu[p, q]``, p rows) summed over pixel centres, brute force."""
    y, x = np.nonzero(m)
    y = y + 0.5
    x = x + 0.5
    cy, cx = y.mean(), x.mean()
    mu = np.zeros((4, 4))
    for p in range(4):
        for q in range(4 - p):
            mu[p, q] = np.sum((y - cy) ** p * (x - cx) ** q)
    return mu


def _poly_pow(a, b, n):
    """Coefficients ``c[i, j]`` of ``(a x + b y)**n`` (``x**i y**j``)."""
    c = np.zeros((n + 1, n + 1))
    for i in range(n + 1):
        c[i, n - i] = math.comb(n, i) * a ** i * b ** (n - i)
    return c


def _mul(c1, c2):
    out = np.zeros((c1.shape[0] + c2.shape[0] - 1, c1.shape[1] + c2.shape[1] - 1))
    for i, j in zip(*np.nonzero(c1)):
        out[i:i + c2.shape[0], j:j + c2.shape[1]] += c1[i, j] * c2
    return out


def _linear_map(mu, A):
    """Central moments after the linear map ``(x', y') = A (x, y)`` (x column, y row),
    from the moments before it (``mu[p, q]``: p rows, q columns)."""
    (a, b), (c, d) = A
    det = abs(a * d - b * c)
    out = np.zeros_like(mu)
    for p in range(4):
        for q in range(4 - p):
            poly = _mul(_poly_pow(c, d, p), _poly_pow(a, b, q))   # y'**p x'**q
            s = 0.0
            for i, j in zip(*np.nonzero(poly)):                   # x**i y**j
                s += poly[i, j] * mu[j, i]
            out[p, q] = det * s
    return out


@pytest.mark.parametrize("seed", range(6))
def test_psi_are_affine_invariants(seed):
    rng = np.random.default_rng(seed)
    X = RunSet.from_dense(_mask(9, 13))
    mu = _central(X)[0]
    ref = _psi(mu)
    assert ref
    for _ in range(5):
        A = rng.normal(size=(2, 2))
        if abs(np.linalg.det(A)) < 0.2:
            continue
        got = _psi(_linear_map(mu, A))
        for k in ref:
            assert got[k] == pytest.approx(ref[k], rel=1e-8, abs=1e-14)


def test_the_affine_invariants_change_with_the_shape():
    I_a = _affine(_central(RunSet.from_dense(_mask(9, 13)))[0])
    I_b = _affine(_central(RunSet.from_dense(_mask(9, 13)))[0])
    assert not np.allclose(I_a, I_b)


@pytest.mark.parametrize("seed", range(4))
def test_pixel_sampling_matches_sums_over_pixel_centres(seed):
    m = np.random.default_rng(seed).random((11, 17)) < 0.6
    mu = _mu_pixels(m)
    F = mu[0, 0]
    got = R.moments_2nd_invar(RunSet.from_dense(m), sampling="pixels")
    assert got["M20"] == pytest.approx(mu[2, 0] / F ** 2)
    assert got["M02"] == pytest.approx(mu[0, 2] / F ** 2)
    assert got["M11"] == pytest.approx(mu[1, 1] / F ** 2, abs=1e-12)
    g3 = R.moments_3rd_invar(RunSet.from_dense(m), sampling="pixels")
    for k, (p, q) in {"M21": (2, 1), "M12": (1, 2), "M03": (0, 3), "M30": (3, 0)}.items():
        assert g3[k] == pytest.approx(mu[p, q] / F ** 2.5, abs=1e-12)


def test_area_and_pixel_sampling_differ_by_the_pixel_extent():
    m = _mask(8, 12)
    X = RunSet.from_dense(m)
    a = R.moments_2nd_invar(X)
    p = R.moments_2nd_invar(X, sampling="pixels")
    F = float(m.sum())
    assert a["M20"] - p["M20"] == pytest.approx((F / 12) / F ** 2)
    assert a["M02"] - p["M02"] == pytest.approx((F / 12) / F ** 2)
    assert a["M11"] == pytest.approx(p["M11"], abs=1e-12)


def test_pixel_sampling_needs_pixel_boundaries():
    X = RunSet.from_rows([0, 1], [0.5, 0], [3, 2])
    with pytest.raises(ValueError, match="pixel boundaries"):
        R.moments_central_invar(X, sampling="pixels")
    with pytest.raises(ValueError, match="sampling"):
        R.moments_2nd_invar(X, sampling="dense")


def test_rel_invar_is_halcons_printed_formula():
    X = RunSet.from_dense(_mask(7, 10))
    m = R.moments_2nd_invar(X)
    r = R.moments_2nd_rel_invar(X)
    assert r["PHI1"] == pytest.approx(m["M20"] + m["M02"])
    assert r["PHI2"] == pytest.approx((m["M20"] - m["M02"]) ** 2 + 4 * m["M11"] ** 2)


def test_rel_invar_does_not_change_when_the_region_is_turned():
    y, x = np.mgrid[:601, :601] - 300.0
    got = []
    for deg in (0, 17, 45, 90):
        t = np.radians(deg)
        u, v = x * np.cos(t) + y * np.sin(t), y * np.cos(t) - x * np.sin(t)
        got.append(R.moments_2nd_rel_invar(RunSet.from_dense((abs(u) < 220) & (abs(v) < 60))))
    # a solid rectangle a x b: M20 - M02 = (a / b - b / a) / 12
    truth = ((440 / 120 - 120 / 440) / 12) ** 2
    assert [g["PHI2"] for g in got] == pytest.approx([truth] * 4, rel=0.02)
    assert [g["PHI1"] for g in got] == pytest.approx([(440 / 120 + 120 / 440) / 12] * 4, rel=0.02)


def test_rel_invar_is_the_answer_of_object_table():
    import fullseye as fs
    m = _mask(9, 14)
    t = fs.object_table([m], features="moments_phi1 moments_phi2 moments_m21_invar area")
    r = R.moments_2nd_rel_invar(RunSet.from_dense(m), sampling="pixels")
    assert (t["moments_phi1"][0], t["moments_phi2"][0]) == pytest.approx((r["PHI1"], r["PHI2"]), rel=1e-9)
    third = R.moments_3rd_invar(RunSet.from_dense(m), sampling="pixels")["M21"]
    assert t["moments_m21_invar"][0] == pytest.approx(third / t["area"][0] ** 0.5, rel=1e-9)


def test_scaling_keeps_the_invariants_with_area_sampling():
    m = _mask(6, 9)
    big = np.kron(m, np.ones((3, 3), bool))
    a, b = RunSet.from_dense(m), RunSet.from_dense(big)
    for f in (R.moments_2nd_invar, R.moments_3rd_invar, R.moments_2nd_rel_invar,
              R.moments_central_invar):
        fa, fb = f(a), f(b)
        for k in fa:
            assert fb[k] == pytest.approx(fa[k], rel=1e-9, abs=1e-14)


def test_mirroring_and_transposing_keep_psi():
    m = _mask(9, 11)
    ref = R.moments_central_invar(RunSet.from_dense(m))
    assert ref
    for mm in (m[::-1], m[:, ::-1], m.T):
        got = R.moments_central_invar(RunSet.from_dense(np.ascontiguousarray(mm)))
        for k in ref:
            assert got[k] == pytest.approx(ref[k], rel=1e-9, abs=1e-14)


def test_empty_and_family():
    E = RunSet.from_rows([], [], [])
    empty_invariants = R.moments_central_invar(E)
    assert empty_invariants
    assert all(math.isnan(v) for v in empty_invariants.values())
    a = RunSet.from_dense(_mask(5, 6)).with_extent(None)
    b = RunSet.from_dense(_mask(7, 4)).with_extent(None)
    F = R.family_of(a, b)
    got = R.moments_3rd_invar(F, family="each")
    assert got["M21"][1] == pytest.approx(R.moments_3rd_invar(b)["M21"])
    with pytest.raises(TypeError):
        R.moments_2nd_invar(F)
    th = R.region_thickness(F, family="each")
    assert np.array_equal(th[0][0], R.region_thickness(a)[0])
    t, h = R.region_thickness(E)
    assert len(t) == 0 and len(h) == 0


def test_thickness_of_an_axis_parallel_rectangle():
    m = np.zeros((3, 10), bool)
    m[:] = True
    t, h = R.region_thickness(RunSet.from_dense(m))
    assert len(t) == 11                  # k = -5 .. 5 around the centre column 5
    assert np.allclose(t, 3.0)
    assert h.tolist() == [0, 0, 0, 11]
    t2, _ = R.region_thickness(RunSet.from_dense(np.ascontiguousarray(m.T)))
    assert np.allclose(t2, 3.0) and len(t2) == 11


def test_holes_do_not_shorten_the_thickness():
    m = np.ones((4, 12), bool)
    m[1:3, 2:10] = False
    full = np.ones((4, 12), bool)
    t, _ = R.region_thickness(RunSet.from_dense(m))
    tf, _ = R.region_thickness(RunSet.from_dense(full))
    assert np.allclose(t, tf)


def _thickness_sampled(m, step=1e-3):
    X = RunSet.from_dense(m)
    mo = R.moments(X)
    cy, cx = mo["center"]
    a = mo["angle"]
    d = np.array([-math.sin(a), math.cos(a)])
    n = np.array([math.cos(a), math.sin(a)])
    H, W = m.shape
    L = math.hypot(H, W) + 2
    out = []
    for k in range(-int(L), int(L) + 1):
        u = np.arange(-L, L, step)
        y = cy + k * d[0] + u * n[0]
        x = cx + k * d[1] + u * n[1]
        iy, ix = np.floor(y).astype(int), np.floor(x).astype(int)
        ok = (iy >= 0) & (iy < H) & (ix >= 0) & (ix < W)
        ok[ok] = m[iy[ok], ix[ok]]
        if ok.any():
            out.append(u[ok].max() - u[ok].min())
    return np.array(out)


@pytest.mark.parametrize("seed", range(4))
def test_thickness_matches_dense_sampling(seed):
    rng = np.random.default_rng(100 + seed)
    m = rng.random((10, 14)) < 0.5
    m[2:8, 1:13] |= rng.random((6, 12)) < 0.6
    t, h = R.region_thickness(RunSet.from_dense(m))
    ref = _thickness_sampled(m)
    # the sampled lines miss touching corners; compare where both see the region
    assert len(ref) <= len(t) <= len(ref) + 2
    off = int(np.argmin([np.abs(t[i:i + len(ref)] - ref).max()
                         for i in range(len(t) - len(ref) + 1)]))
    assert np.allclose(t[off:off + len(ref)], ref, atol=5e-3)
    assert h.sum() == len(t)
