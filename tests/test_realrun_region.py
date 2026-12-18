# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Region operations (realrun.region) against dense references written independently:
boundaries, holes and fill_up, clip, rectangle, point tests, clear_border, run filtering
and statistics, the exact boundary measure, moments and partition -- 2-D and 3-D,
pixel sets and real endpoints, single regions and families."""
import itertools

import numpy as np
import pytest

import realrun as R
from realrun import region as G
from realrun.runset import Frame, RunSet

from test_realrun_family import _blobs, _ref_labels

SEEDS = [0, 1, 2]
SHAPES = [(23, 31), (1, 19), (17, 1), (6, 8, 13), (1, 1, 9)]


def _nb(ndim, k):
    return [d for d in itertools.product((-1, 0, 1), repeat=ndim)
            if 0 < sum(map(abs, d)) <= k]


def _shift(a, d, fill):
    out = np.full_like(a, fill)
    src = tuple(slice(max(0, -o), n - max(0, o)) for o, n in zip(d, a.shape))
    dst = tuple(slice(max(0, o), n - max(0, -o)) for o, n in zip(d, a.shape))
    out[dst] = a[src]
    return out


def _mask(shape, seed):
    return _blobs(shape, max(3, int(np.prod(shape)) // 30), seed)


def _rs(m):
    return RunSet.from_dense(m)


def _dense(X, shape):
    return X.to_dense(tuple((0, n) for n in shape))


# ------------------------------------------------------------------- boundaries ---
@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.parametrize("seed", SEEDS)
def test_boundary_inner_and_outer_match_neighbour_tests(shape, seed):
    m = _mask(shape, seed)
    X = _rs(m)
    nb = _nb(m.ndim, 1)
    out_in = np.zeros_like(m)          # a 4/6-neighbour inside the array is background
    out_bg = np.zeros_like(m)          # ... or the neighbour is outside the array
    outer = np.zeros_like(m)
    for d in nb:
        out_in |= ~_shift(m, d, True)
        out_bg |= ~_shift(m, d, False)
        outer |= _shift(m, d, False)
    assert np.array_equal(_dense(G.boundary(X), shape), m & out_in)
    assert np.array_equal(_dense(G.boundary(X, border="background"), shape), m & out_bg)
    assert np.array_equal(_dense(G.boundary(X, "outer"), shape), outer & ~m)
    grad = _dense(G.gradient(X), shape)
    assert np.array_equal(grad, (m | outer) & ~(m & ~out_in))


def test_boundary_family_each_matches_single_regions():
    m = _mask((20, 26), 3)
    F = R.connection(_rs(m))
    assert len(F) > 0
    got = G.boundary(F, family="each")
    assert got.count() == F.count()
    for g, x in zip(got, F):
        assert g.equals(G.boundary(x))
    with pytest.raises(TypeError):
        G.boundary(F)


# ------------------------------------------------------------------------ holes ---
def _ref_holes(m, conn_bg):
    p = np.pad(m, 1)
    lab = _ref_labels(~p, conn_bg)
    edge = np.zeros_like(p)
    for a in range(p.ndim):
        sl = [slice(None)] * p.ndim
        sl[a] = 0
        edge[tuple(sl)] = True
        sl[a] = -1
        edge[tuple(sl)] = True
    outer = np.unique(lab[edge & (lab > 0)])
    h = (lab > 0) & ~np.isin(lab, outer)
    return h[tuple(slice(1, -1) for _ in range(p.ndim))], lab


@pytest.mark.parametrize("shape", [(23, 31), (19, 17), (6, 8, 13), (7, 7, 7)])
@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("conn", [None, "low"])
def test_fill_up_matches_dense_hole_filling(shape, seed, conn):
    m = _blobs(shape, max(4, int(np.prod(shape)) // 15), seed, p=0.9)
    nd = m.ndim
    fg = {None: None, "low": 4 if nd == 2 else 6}[conn]
    bg = {None: 4 if nd == 2 else 6, "low": 8 if nd == 2 else 26}[conn]
    want, _ = _ref_holes(m, bg)
    X = _rs(m)
    assert np.array_equal(_dense(G.fill_up(X, fg), shape), m | want)
    H = G.holes(X, fg)
    assert np.array_equal(_dense(R.union_all(H), shape) if R.count(H) else
                          np.zeros_like(m), want)
    ref_count = len(np.unique(_ref_labels(want, bg)[want]))
    assert R.count(H) == ref_count


def test_fill_up_shape_fills_only_the_selected_holes():
    m = np.ones((12, 20), bool)
    m[2:4, 2:4] = False                 # hole of area 4
    m[6:10, 8:16] = False               # hole of area 32
    X = _rs(m)
    small = G.fill_up_shape(X, "area", 0, 10)
    want = m.copy()
    want[2:4, 2:4] = True
    assert np.array_equal(_dense(small, m.shape), want)
    assert G.fill_up(X).equals(_rs(np.ones_like(m)))


def test_holes_with_real_endpoints_and_open_background():
    # a ring of real runs: the gap [3.25, 6.5) on rows 2..4 is enclosed, the notch on
    # row 0 opens to the outside
    rows = [0, 0, 1, 2, 2, 3, 3, 4, 4, 5]
    st = [1.0, 6.0, 1.0, 1.0, 6.5, 1.0, 6.5, 1.0, 6.5, 1.0]
    en = [3.0, 9.0, 9.0, 3.25, 9.0, 3.25, 9.0, 3.25, 9.0, 9.0]
    X = RunSet.from_rows(rows, st, en)
    H = G.holes(X, 4)
    assert R.count(H) == 1
    h = R.only(H)
    assert h.area() == pytest.approx(3 * 3.25)
    assert G.fill_up(X, 4).equals(X | h)


def test_fill_up_family_each():
    m = np.zeros((14, 30), bool)
    m[1:6, 1:6] = True
    m[3, 3] = False
    m[1:8, 10:20] = True
    m[3:5, 12:15] = False
    F = R.connection(_rs(m))
    assert len(F) > 0
    got = G.fill_up(F, family="each")
    for g, x in zip(got, F):
        assert g.equals(G.fill_up(x))
    assert R.area(got, family="each").sum() == R.area(F, family="each").sum() + 1 + 6


# ------------------------------------------------------------------ clip / boxes ---
@pytest.mark.parametrize("shape", SHAPES)
def test_clip_and_rectangle(shape):
    m = _mask(shape, 4)
    X = _rs(m)
    box = tuple((n // 4, max(n // 4, 3 * n // 4)) for n in shape)
    want = np.zeros_like(m)
    sl = tuple(slice(a, b) for a, b in box)
    want[sl] = m[sl]
    got = G.clip(X, box)
    assert got.extent == X.extent
    assert np.array_equal(_dense(got, shape), want)
    r = G.rectangle(X)
    if m.any():
        idx = np.argwhere(m)
        lo, hi = idx.min(0), idx.max(0) + 1
        w = np.zeros_like(m)
        w[tuple(slice(a, b) for a, b in zip(lo, hi))] = True
        assert np.array_equal(_dense(r, shape), w)


def test_clip_real_box_and_family():
    X = RunSet.from_rows([0, 1, 2], [0.5, 1.25, 2.0], [7.75, 3.0, 9.5], extent=((0, 4), (0, 10)))
    got = G.clip(X, ((1, 3), (2.5, 8.0)))
    want = RunSet.from_rows([1, 2], [2.5, 2.5], [3.0, 8.0], extent=X.extent)
    assert got.equals(want) and got.extent == X.extent
    F = R.family_of(X, X.translate((1, 0)))
    gf = G.clip(F, ((1, 3), (2.5, 8.0)), family="each")
    assert gf[0].equals(want)


# ------------------------------------------------------------------ point tests ---
def test_contains_and_select_point():
    m = _mask((20, 25), 5)
    X = _rs(m)
    rng = np.random.default_rng(0)
    for _ in range(200):
        p = (rng.uniform(0, 20), rng.uniform(0, 25))
        assert G.contains(X, p) == bool(m[int(p[0]), int(p[1])])
    F = R.connection(X)
    labels = R.to_labels(F)
    for _ in range(50):
        p = (rng.uniform(0, 20), rng.uniform(0, 25))
        sel = G.select_point(F, p)
        lab = labels[int(p[0]), int(p[1])]
        assert R.count(sel) == (1 if lab else 0)
        if lab:
            assert sel[0].equals(F[lab - 1])
    Y = RunSet.from_rows([3], [1.25], [2.5])
    assert G.contains(Y, (3.9, 1.25)) and not G.contains(Y, (3.0, 2.5))
    assert not G.contains(Y, (4.0, 2.0))


@pytest.mark.parametrize("shape", [(23, 31), (6, 8, 13)])
@pytest.mark.parametrize("seed", SEEDS)
def test_clear_border(shape, seed):
    m = _mask(shape, seed)
    conn = 8 if len(shape) == 2 else 26
    lab = _ref_labels(m, conn)
    edge = np.zeros_like(m)
    for a in range(m.ndim):
        sl = [slice(None)] * m.ndim
        sl[a] = 0
        edge[tuple(sl)] = True
        sl[a] = -1
        edge[tuple(sl)] = True
    bad = np.unique(lab[edge & m])
    want = m & ~np.isin(lab, bad)
    X = _rs(m)
    assert np.array_equal(_dense(G.clear_border(X), shape), want)
    F = R.connection(X)
    kept = G.clear_border(F)
    assert R.count(kept) == len(np.unique(lab[want]))


# ------------------------------------------------------------------- run lengths ---
def _dense_runs(m):
    out = []
    for idx in np.ndindex(m.shape[:-1]):
        row = np.concatenate([[False], m[idx], [False]]).astype(np.int8)
        d = np.diff(row)
        for s, e in zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)):
            out.append((idx, s, e))
    return out


@pytest.mark.parametrize("shape", SHAPES)
def test_select_runs_and_run_stats(shape):
    m = _mask(shape, 6)
    X = _rs(m)
    runs = _dense_runs(m)
    want = np.zeros_like(m)
    for idx, s, e in runs:
        if 2 <= e - s <= 4:
            want[idx + (slice(s, e),)] = True
    assert np.array_equal(_dense(G.select_runs(X, 2, 4), shape), want)
    st = G.run_stats(X)
    assert st["runs"] == len(runs)
    if runs:
        ln = np.array([e - s for _, s, e in runs], float)
        assert st["rows"] == len({r[0] for r in runs})
        assert st["mean_length"] == pytest.approx(ln.mean())
        assert st["min_length"] == ln.min() and st["max_length"] == ln.max()
        assert st["k_factor"] == pytest.approx(len(runs) / np.sqrt(ln.sum()))


def test_select_runs_and_run_stats_family_each():
    m = _mask((20, 30), 7)
    F = R.connection(_rs(m))
    F = R.concat(F, R.RunFamily.empty(1, 2, extent=F.extent))
    assert len(F) > 0
    got = G.select_runs(F, 0, 3, family="each")
    for g, x in zip(got, F):
        assert g.equals(G.select_runs(x, 0, 3))
    st = G.run_stats(F, family="each")
    for i, x in enumerate(F):
        one = G.run_stats(x)
        for k, v in one.items():
            if np.isnan(v):
                assert np.isnan(st[k][i])
            else:
                assert st[k][i] == pytest.approx(v)


# ------------------------------------------------------------- exact measures ---
def _fine(X, upp):
    """Dense array at the quantum resolution along x (``upp`` cells per pixel)."""
    lo = [int(a) for a, _ in X.bbox()[:-1]]
    hi = [int(b) for _, b in X.bbox()[:-1]]
    x0 = int(X.ustarts.min())
    x1 = int(X.uends.max())
    a = np.zeros(tuple(h - l for l, h in zip(lo, hi)) + (x1 - x0,), bool)
    for r, s, e in zip(X.rows(), X.ustarts, X.uends):
        a[tuple(int(v - l) for v, l in zip(r, lo)) + (slice(s - x0, e - x0),)] = True
    return a, np.array(lo + [x0], float)


def _ref_measure(a, cell):
    total = 0.0
    for ax in range(a.ndim):
        p = np.pad(a, [(1, 1) if i == ax else (0, 0) for i in range(a.ndim)])
        faces = np.count_nonzero(np.diff(p.astype(np.int8), axis=ax))
        total += faces * float(np.prod([c for i, c in enumerate(cell) if i != ax]))
    return total


@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.parametrize("seed", SEEDS)
def test_boundary_measure_matches_face_count(shape, seed):
    m = _mask(shape, seed)
    pitch = tuple(0.5 + 0.25 * i for i in range(len(shape)))
    X = RunSet.from_dense(m, frame=Frame.make(len(shape), pitch))
    want = _ref_measure(m, pitch) if m.any() else 0.0
    assert G.boundary_measure(X) == pytest.approx(want)


def test_boundary_measure_real_endpoints_and_family():
    rng = np.random.default_rng(1)
    q = 2.0 ** -3
    rows = rng.integers(0, 6, 40)
    st = rng.uniform(0, 20, 40)
    X = RunSet.from_rows(rows, st, st + rng.uniform(0.2, 3, 40), quantum=q)
    a, _ = _fine(X, 8)
    assert G.boundary_measure(X) == pytest.approx(_ref_measure(a, (1.0, q)))
    F = R.connection(X)
    got = G.boundary_measure(F, family="each")
    assert np.allclose(got, [G.boundary_measure(x) for x in F])


def _ref_moments(a, cell, lo):
    idx = np.argwhere(a).astype(float)
    cen = lo + (idx + 0.5) * np.asarray(cell)
    w = float(np.prod(cell))
    area = len(idx) * w
    mu = cen.mean(0)
    cov = np.cov(cen.T, bias=True).reshape(a.ndim, a.ndim) + np.diag(np.asarray(cell) ** 2 / 12)
    return area, mu, cov


@pytest.mark.parametrize("shape", [(23, 31), (6, 8, 13)])
@pytest.mark.parametrize("seed", SEEDS)
def test_moments_match_cell_sums(shape, seed):
    m = _mask(shape, seed)
    X = _rs(m)
    got = G.moments(X)
    area, mu, cov = _ref_moments(m, (1.0,) * m.ndim, np.zeros(m.ndim))
    assert got["area"] == pytest.approx(area)
    assert np.allclose(got["center"], mu)
    assert np.allclose(got["center"], R.centroid(X))
    assert np.allclose(got["cov"], cov)


def test_moments_real_endpoints_family_and_angle():
    q = 2.0 ** -3
    X = RunSet.from_rows([0, 0, 1, 2, 5], [0.25, 4.5, 1.125, 2.0, 7.0],
                         [3.0, 6.0, 5.5, 9.875, 7.5], quantum=q)
    a, lo = _fine(X, 8)
    area, mu, cov = _ref_moments(a, (1.0, q), lo * np.array([1.0, q]))
    got = G.moments(X)
    assert got["area"] == pytest.approx(area)
    assert np.allclose(got["center"], mu) and np.allclose(got["cov"], cov)
    F = R.concat(R.connection(X), R.RunFamily.empty(1, 2, quantum=q))
    assert len(F) > 0
    ge = G.moments(F, family="each")
    for i, x in enumerate(F):
        if not len(x):
            assert np.isnan(ge["angle"][i]) and np.all(np.isnan(ge["center"][i]))
            continue
        one = G.moments(x)
        assert np.allclose(ge["cov"][i], one["cov"])
    # a bar rising to the right (rows go down): positive angle; long semi-axis ~ length/2
    yy, xx = np.mgrid[0:60, 0:60]
    t = np.deg2rad(30)
    u = (xx - 30) * np.cos(t) - (yy - 30) * np.sin(t)
    v = (xx - 30) * np.sin(t) + (yy - 30) * np.cos(t)
    bar = (np.abs(u) < 20) & (np.abs(v) < 3)
    mm = G.moments(_rs(bar))
    assert mm["angle"] == pytest.approx(t, abs=0.02)
    disc = (yy - 30) ** 2 + (xx - 30) ** 2 < 15 ** 2
    md = G.moments(_rs(disc))
    assert md["radii"] == pytest.approx([15, 15], rel=0.03)


# --------------------------------------------------------------------- partition ---
@pytest.mark.parametrize("shape,size", [((23, 31), (4, 5)), ((23, 31), (1, 1)),
                                        ((6, 8, 13), (2, 3, 4)), ((1, 19), (1, 7))])
def test_partition_matches_dense_cells(shape, size):
    m = _mask(shape, 8)
    X = _rs(m)
    P = G.partition(X, size)
    idx = np.argwhere(m)
    lo = idx.min(0)
    cells = {}
    for p in idx:
        cells.setdefault(tuple((p - lo) // np.asarray(size)), []).append(p)
    assert cells
    assert R.count(P) == len(cells)
    for el, key in zip(P, sorted(cells)):
        w = np.zeros_like(m)
        for p in cells[key]:
            w[tuple(p)] = True
        assert np.array_equal(_dense(el, shape), w)
    assert R.union_all(P).equals(X)
    assert R.is_disjoint(P)


def test_partition_real_endpoints():
    X = RunSet.from_rows([0, 1, 1], [0.25, 0.5, 5.125], [7.5, 3.0, 9.0])
    P = G.partition(X, (1, 2.0))
    assert R.union_all(P).equals(X) and R.is_disjoint(P)
    lo, hi = R.bbox(P, family="each")
    assert np.all(hi[:, 1] - lo[:, 1] <= 2.0)
    with pytest.raises(ValueError):
        G.partition(X, (1, 0.3))


def test_holes_3d_cavity_and_tunnel():
    m = np.zeros((7, 7, 7), bool)
    m[1:6, 1:6, 1:6] = True
    m[3, 3, 3] = False
    X = _rs(m)
    assert R.count(G.holes(X)) == 1
    assert G.fill_up(X).equals(_rs(np.pad(np.ones((5, 5, 5), bool), 1)))
    t = m.copy()
    t[3, 3, :] = False                 # a tunnel along x: no cavity
    assert R.count(G.holes(_rs(t))) == 0
    d = m.copy()
    d[2, 2, 2] = False                 # touches the cavity only at a corner
    d[3, 3, 3] = False
    assert R.count(G.holes(_rs(d), 6)) == 1          # background 26: one cavity
    assert R.count(G.holes(_rs(d))) == 2             # background 6: two cavities


# ----------------------------------------------------------------------- domains ---
@pytest.mark.parametrize("shape", [(23, 31), (6, 8, 13)])
def test_domain_helpers(shape):
    rng = np.random.default_rng(2)
    v = rng.random(shape)
    dm = _mask(shape, 9)
    img = R.DomainImage(v, _rs(dm))
    assert R.get_domain(img).equals(_rs(dm))
    full = R.full_domain(img)
    assert np.array_equal(full.domain.to_dense(), np.ones(shape, bool))
    reg = _mask(shape, 10)
    red = R.reduce_domain(img, RunSet.from_dense(reg, extent=False))
    assert np.array_equal(red.domain.to_dense(), dm & reg)
    ch = R.change_domain(img, RunSet.from_dense(reg))
    assert np.array_equal(ch.domain.to_dense(), reg)
    cr = R.crop_domain(img)
    idx = np.argwhere(dm)
    lo, hi = idx.min(0), idx.max(0) + 1
    sl = tuple(slice(a, b) for a, b in zip(lo, hi))
    assert np.array_equal(cr.values, v[sl])
    assert np.array_equal(cr.domain.to_dense(), dm[sl])
    with pytest.raises(ValueError):
        R.reduce_domain(img, RunSet.from_rows([[0] * (len(shape) - 1)], [0.5], [2.0],
                                              ndim=len(shape)))
    empty = R.crop_domain(R.DomainImage(v, RunSet.empty(len(shape),
                                                         extent=tuple((0, n) for n in shape))))
    assert empty.values.size == 0


# ------------------------------------------------------------- topology / maps ---
@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("conn", [8, 4])
def test_euler_number(seed, conn):
    m = _blobs((25, 33), 30, seed, p=0.9)
    bg = 4 if conn == 8 else 8
    comps = len(np.unique(_ref_labels(m, conn)[m]))
    h, _ = _ref_holes(m, bg)
    nh = len(np.unique(_ref_labels(h, bg)[h])) if h.any() else 0
    assert G.euler_number(_rs(m), conn) == comps - nh


@pytest.mark.parametrize("shape", SHAPES)
def test_mirror_matches_flips(shape):
    m = _mask(shape, 11)
    X = _rs(m)
    for ax, n in enumerate(shape):
        got = G.mirror(X, ax, n / 2.0)
        assert np.array_equal(_dense(got, shape), np.flip(m, ax))
        assert G.mirror(got, ax, n / 2.0).equals(X)
    Y = RunSet.from_rows([0, 2], [0.25, 3.5], [1.0, 3.75])
    Z = G.mirror(Y, 1, 2.0)
    assert Z.starts.tolist() == [3.0, 0.25] and Z.ends.tolist() == [3.75, 0.5]
    with pytest.raises(ValueError):
        G.mirror(Y, 0, 0.3)


@pytest.mark.parametrize("shape", SHAPES)
def test_zoom_integer_factors_match_repeat(shape):
    m = _mask(shape, 12)
    X = _rs(m).with_extent(None)
    f = tuple(2 if i % 2 == 0 else 3 for i in range(len(shape)))
    want = m
    for ax, k in enumerate(f):
        want = np.repeat(want, k, axis=ax)
    got = G.zoom(X, f)
    assert np.array_equal(got.to_dense(tuple((0, n * k) for n, k in zip(shape, f))), want)
    half = G.zoom(RunSet.from_rows([1], [1.0], [3.0]), (1, 0.5))
    assert half.starts.tolist() == [0.5] and half.ends.tolist() == [1.5]


def test_transpose():
    m = _mask((17, 23), 13)
    X = _rs(m)
    T = G.transpose(X)
    assert T.extent == ((0, 23), (0, 17))
    assert np.array_equal(T.to_dense(), m.T)
    assert G.transpose(T).equals(X)
    with pytest.raises(ValueError):
        G.transpose(RunSet.from_rows([0], [0.5], [2.0]))


@pytest.mark.parametrize("shape", SHAPES)
def test_run_lengths_and_distribution(shape):
    m = _mask(shape, 8)
    X = _rs(m)
    runs = _dense_runs(m)
    ln = np.array([e - s for _, s, e in runs], float)
    assert np.array_equal(np.sort(G.run_lengths(X)), np.sort(ln))
    gaps = []
    for (i1, s1, e1), (i2, s2, e2) in zip(runs, runs[1:]):
        if i1 == i2:
            gaps.append(s2 - e1)
    assert np.array_equal(np.sort(G.run_lengths(X, gaps=True)), np.sort(gaps))
    edges = np.arange(0, max(shape) + 2) + 0.5
    assert np.array_equal(G.runlength_distribution(X, edges), np.histogram(ln, edges)[0])
    assert np.array_equal(G.runlength_distribution(X, edges, gaps=True),
                          np.histogram(np.array(gaps, float), edges)[0])


def test_run_lengths_real_endpoints_and_family():
    X = RunSet.from_rows([0, 0, 1], [0.25, 4.0, 1.5], [2.0, 9.75, 2.125])
    assert np.allclose(G.run_lengths(X), [1.75, 5.75, 0.625])
    assert np.allclose(G.run_lengths(X, gaps=True), [2.0])
    assert np.array_equal(G.runlength_distribution(X, [0, 1, 2, 6]), [1, 1, 1])
    m = _mask((20, 30), 7)
    F = R.connection(_rs(m))
    F = R.concat(F, R.RunFamily.empty(1, 2, extent=F.extent))
    each = G.run_lengths(F, family="each")
    assert len(each) == R.count(F) and len(each[-1]) == 0
    edges = [0.5, 1.5, 2.5, 4.5, 30]
    h = G.runlength_distribution(F, edges, family="each")
    g = G.runlength_distribution(F, edges, gaps=True, family="each")
    elements = list(F)
    assert elements
    for i, x in enumerate(elements):
        assert np.array_equal(each[i], G.run_lengths(x))
        assert np.array_equal(h[i], G.runlength_distribution(x, edges))
        assert np.array_equal(g[i], G.runlength_distribution(x, edges, gaps=True))
    assert np.array_equal(G.runlength_distribution(F, edges, family="union"),
                          G.runlength_distribution(R.union_all(F), edges))
    with pytest.raises(TypeError):
        G.run_lengths(F)
    with pytest.raises(ValueError):
        G.runlength_distribution(m.any() and _rs(m), [2, 1])
