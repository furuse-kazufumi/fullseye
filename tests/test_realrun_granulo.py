# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Morphological skeleton by openings and its reconstruction on real runs
(realrun.granulo) against the same formulas on padded pixel masks."""
import numpy as np
import pytest

import realrun as R
from realrun import _dense as D
from realrun.runset import RunSet


def _rs(m, extent=None):
    return RunSet.from_dense(m, extent=extent)


def _dense_skeleton(m, se, pad):
    m = np.pad(m, pad)
    out = []
    cur = m
    while cur.any():
        op = D.morph(D.morph(cur, se, True), se, False)
        out.append(cur & ~op)
        cur = D.morph(cur, se, True)
    return [o[tuple(slice(pad, -pad) for _ in o.shape)] for o in out]


@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("which", ["box", "cross", "disc"])
def test_2d_against_masks(seed, which):
    rng = np.random.default_rng(seed)
    m = np.zeros((30, 34), bool)
    for _ in range(4):
        y, x = rng.integers(3, 27, 2)
        m[max(0, y - rng.integers(2, 8)):y + rng.integers(2, 8),
          max(0, x - rng.integers(2, 9)):x + rng.integers(2, 9)] = True
    m &= rng.random(m.shape) < 0.97
    se = {"box": R.box((1, 1.0)), "cross": R.cross((1, 1.0)), "disc": R.disc(2)}[which]
    S = R.morph_skeleton(_rs(m), se)
    ref = _dense_skeleton(m, se, 12)
    assert ref
    assert R.count(S) == len(ref)
    box = ((0, m.shape[0]), (0.0, float(m.shape[1])))
    for e, r in zip(S, ref):
        assert np.array_equal(e.to_dense(box=box), r)
    assert R.morph_skeleton_reconstruct(S, se).equals(_rs(m))


def test_disjoint_and_inside():
    rng = np.random.default_rng(7)
    m = rng.random((25, 25)) < 0.6
    X = _rs(m)
    S = R.morph_skeleton(X)
    assert R.is_disjoint(S)
    assert R.difference(R.union_all(S), X).area() == 0


def test_3d_and_real_endpoints():
    rng = np.random.default_rng(3)
    m = np.zeros((9, 11, 12), bool)
    m[1:8, 2:10, 1:11] = True
    m &= rng.random(m.shape) < 0.9
    X = _rs(m)
    S = R.morph_skeleton(X)
    assert R.morph_skeleton_reconstruct(S).equals(X)
    Y = RunSet.from_rows(np.array([[0], [1], [2], [3], [4]]),
                         np.array([0.25, 0.0, -0.5, 0.0, 0.25]),
                         np.array([7.75, 8.5, 9.125, 8.5, 7.75]), ndim=2)
    T = R.morph_skeleton(Y)
    assert R.morph_skeleton_reconstruct(T).equals(Y)
    assert R.is_disjoint(T)


def test_max_n_and_partial_reconstruction():
    m = np.zeros((21, 21), bool)
    m[2:19, 2:19] = True
    m[9:12, 0:21] = True
    X = _rs(m)
    se = R.box((1, 1.0))
    full = R.morph_skeleton(X, se)
    short = R.morph_skeleton(X, se, max_n=2)
    assert R.count(short) == 3
    assert R.morph_skeleton_reconstruct(short, se).equals(X)
    for k in range(R.count(full)):
        got = R.morph_skeleton_reconstruct(full, se, n_min=k)
        want = X
        for _ in range(k):
            want = R.erode(want, se)
        for _ in range(k):
            want = R.dilate(want, se)
        assert got.equals(want)


def test_extent_kept_and_empty():
    m = np.zeros((6, 6), bool)
    m[1:5, 1:5] = True
    X = RunSet.from_dense(m)
    S = R.morph_skeleton(X)
    assert S.extent == X.extent
    assert R.morph_skeleton_reconstruct(S).equals(X)
    E = R.morph_skeleton(RunSet.empty(2))
    assert R.count(E) == 0
    assert not len(R.morph_skeleton_reconstruct(E))
    with pytest.raises(ValueError):
        R.morph_skeleton(X, max_n=-1)
    with pytest.raises(TypeError):
        R.morph_skeleton(R.family_of(X))


# ------------------------------------------------------------- size distributions ---
def _blobs(seed, shape=(40, 44)):
    rng = np.random.default_rng(seed)
    m = np.zeros(shape, bool)
    yy, xx = np.mgrid[:shape[0], :shape[1]]
    for _ in range(6):
        cy, cx = rng.integers(4, shape[0] - 4), rng.integers(4, shape[1] - 4)
        r = rng.integers(2, 9)
        m |= (yy - cy) ** 2 + (xx - cx) ** 2 <= r * r
    return m


@pytest.mark.parametrize("seed", range(4))
def test_granulometry_against_openings(seed):
    X = _rs(_blobs(seed))
    sizes = [0, 1, 2, 3.5, 5, 8]
    plain = R.granulometry(X, sizes, sieve=False)
    want = [X.area()] + [R.opening(X, R.disc(r)).area() for r in sizes[1:]]
    assert np.allclose(plain, want)
    a = R.granulometry(X, sizes)
    ops = [X] + [R.opening(X, R.disc(r)) for r in sizes[1:]]
    for i in range(len(sizes)):
        u = ops[i]
        for o in ops[i + 1:]:
            u = R.union(u, o)
        assert np.isclose(a[i], u.area())
    assert np.all(np.diff(a) <= 0) and np.all(a >= plain - 1e-9)
    ps = R.pattern_spectrum(X, sizes)
    assert len(ps) == len(sizes) - 1 and np.all(ps >= 0)
    assert np.isclose(ps.sum(), a[0] - a[-1])
    c = R.granulometry(RunSet.from_dense(_blobs(seed)), [0, 1, 2, 4], kind="closing",
                       shape="box")
    assert np.all(np.diff(c) >= 0)


def test_granulometry_3d_and_callable():
    m = np.zeros((12, 14, 15), bool)
    zz, yy, xx = np.mgrid[:12, :14, :15]
    m |= (zz - 6) ** 2 + (yy - 7) ** 2 + (xx - 7) ** 2 <= 25
    X = _rs(m)
    a = R.granulometry(X, [0, 2, 5, 6])
    assert a[0] == m.sum() and a[2] == m.sum() and a[3] == 0
    b = R.granulometry(X, [1, 2], shape=lambda r: R.cross((int(r),) * 2 + (float(r),)))
    assert np.isclose(b[0], R.opening(X, R.cross((1, 1, 1.0))).area())
    with pytest.raises(ValueError):
        R.granulometry(X, [2, 1])
    with pytest.raises(ValueError):
        R.granulometry(X, [1.5], shape="box")
    with pytest.raises(ValueError):
        R.granulometry(X, [1], kind="top")


def test_area_open_and_close():
    m = np.zeros((20, 20), bool)
    m[1:3, 1:3] = True            # area 4
    m[5:12, 5:12] = True          # area 49 with a hole of 1 and a hole of 9
    m[7, 7] = False
    m[8:11, 9:10] = False
    m[8:11, 8:11] &= True
    m[15:18, 15:19] = True        # area 12
    X = RunSet.from_dense(m)
    big = R.area_open(X, 10)
    assert np.isclose(big.area(), X.area() - 4)
    assert R.area_open(X, 1000).area() == 0
    filled = R.area_close(X, 2)
    assert np.isclose(filled.area(), X.area() + 1)
    assert R.area_close(X, 100).equals(R.fill_up(X))
    assert R.area_close(X, 0).equals(X)


def test_reconstruction_filters():
    m = np.zeros((24, 24), bool)
    m[2:12, 2:12] = True          # survives a 3 x 3 erosion
    m[15:17, 2:20] = True         # a bar 2 rows high: removed whole
    m[5:7, 12:22] = True          # a thin arm attached to the square: kept with it
    X = RunSet.from_dense(m)
    se = R.box((1, 1.0))
    O = R.opening_by_reconstruction(X, se)
    ref = np.zeros_like(m)
    ref[2:12, 2:12] = True
    ref[5:7, 12:22] = True
    assert np.array_equal(O.to_dense(), ref)
    # the plain opening loses the arm, the reconstruction keeps it
    assert R.opening(X, se).area() < O.area()
    # closing by reconstruction fills the background parts that the dilation closes
    n = np.ones((20, 20), bool)
    n[3:5, 3:15] = False          # thin gap: filled
    n[8:16, 8:16] = False         # big hole: kept
    Y = RunSet.from_dense(n)
    Cr = R.closing_by_reconstruction(Y, se)
    want = n.copy()
    want[3:5, 3:15] = True
    assert np.array_equal(Cr.to_dense(), want)
    with pytest.raises(ValueError):
        R.closing_by_reconstruction(Y.with_extent(None), se)


def _each_ref(F, sizes, **kw):
    return np.array([R.granulometry(R.only(R.select(F, [i])), sizes, **kw)
                     for i in range(R.count(F))])


@pytest.mark.parametrize("seed", range(3))
@pytest.mark.parametrize("native", ["auto", "off"])
def test_granulometry_each_element(seed, native):
    F = R.connection(_rs(_blobs(seed)))
    sizes = [0, 1, 2, 3.5, 5]
    a = R.granulometry(F, sizes, family="each", native=native)
    assert a.shape == (R.count(F), len(sizes))
    assert np.allclose(a, _each_ref(F, sizes))
    assert np.allclose(a[:, 0], R.area(F, family="each"))
    ps = R.pattern_spectrum(F, sizes, family="each", native=native)
    assert ps.shape == (R.count(F), len(sizes) - 1) and np.all(ps >= 0)
    c = R.granulometry(F, [0, 1, 2], kind="closing", shape="box", family="each",
                       native=native)
    assert np.allclose(c, _each_ref(F, [0, 1, 2], kind="closing", shape="box"))
    plain = R.granulometry(F, sizes, sieve=False, family="each", native=native)
    assert np.allclose(plain, _each_ref(F, sizes, sieve=False))


def test_granulometry_each_3d_and_modes():
    m = np.zeros((14, 16, 30), bool)
    zz, yy, xx = np.mgrid[:14, :16, :30]
    m |= (zz - 7) ** 2 + (yy - 8) ** 2 + (xx - 7) ** 2 <= 25
    m |= (zz - 7) ** 2 + (yy - 8) ** 2 + (xx - 22) ** 2 <= 9
    F = R.connection(_rs(m))
    a = R.granulometry(F, [0, 2, 4, 5], family="each")
    assert np.allclose(a, _each_ref(F, [0, 2, 4, 5]))
    assert a[np.argmax(a[:, 0]), 3] > 0 and a[np.argmin(a[:, 0]), 2] == 0
    u = R.granulometry(F, [0, 2], family="union")
    assert np.allclose(u, R.granulometry(R.union_all(F), [0, 2]))
    with pytest.raises(TypeError):
        R.granulometry(F, [0, 2])


@pytest.mark.parametrize("seed", range(3))
def test_size_map_matches_the_sieve(seed):
    X = _rs(_blobs(seed))
    sizes = [0, 1, 2, 3.5, 5, 8]
    F = R.size_map(X, sizes)
    assert R.count(F) == len(sizes)
    a = R.area(F, family="each")
    g = R.granulometry(X, sizes)
    assert np.allclose(a[:-1], R.pattern_spectrum(X, sizes)) and np.isclose(a[-1], g[-1])
    assert R.union_all(F).equals(X) and np.isclose(a.sum(), X.area())
    for i in range(len(sizes)):              # disjoint, and the points at size >= r_i
        for j in range(i + 1, len(sizes)):
            assert len(R.intersection(F[i], F[j])) == 0
        kept = R.union_all(R.select(F, list(range(i, len(sizes)))))
        assert np.isclose(kept.area(), g[i])
    # a point's class is the largest listed disc that fits around it
    big = np.zeros((40, 60), bool)
    big[5:35, 5:35] = True                 # a 30 x 30 square
    big[18:22, 35:55] = True               # a 4-wide bar
    S = R.size_map(_rs(big), [0, 1, 5])
    assert R.contains(S[2], (20.5, 20.5)) and R.contains(S[1], (20.5, 45.5))


def test_size_map_real_endpoints_and_start():
    X = RunSet.from_rows(np.arange(10), np.full(10, 0.25), np.full(10, 9.75))
    F = R.size_map(X, [0, 2])
    assert R.union_all(F).equals(X)
    G = R.size_map(X, [2])
    assert R.count(G) == 1 and G[0].equals(R.opening(X, R.disc(2)))
