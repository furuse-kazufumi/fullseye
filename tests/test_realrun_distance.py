# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Distance transforms (realrun.distance) against a brute-force reference: every pixel's
distance to every target pixel, minimised -- 1-D to 3-D, the three metrics, anisotropic
pitches, both sides, both border rules, real endpoints, families, the closest-point
transform and the signed distance."""
import itertools

import numpy as np
import pytest

import realrun as R
from realrun import distance as D
from realrun.runset import Frame, RunSet
from clockkit import limit

METRICS = ("euclidean", "cityblock", "chessboard")


def _brute(target, metric, pitch):
    pts = np.argwhere(target)
    out = np.full(target.shape, np.inf)
    if not len(pts):
        return out
    p = np.asarray(pitch, np.float64)
    for c in itertools.product(*[range(n) for n in target.shape]):
        d = np.abs(pts - np.array(c)) * p
        if metric == "euclidean":
            v = np.sqrt((d * d).sum(1))
        elif metric == "cityblock":
            v = d.sum(1)
        else:
            v = d.max(1)
        out[c] = v.min()
    return out


def _dist(a, b, metric, pitch):
    d = np.abs(np.asarray(a) - np.asarray(b)) * np.asarray(pitch, np.float64)
    if metric == "euclidean":
        return float(np.sqrt((d * d).sum()))
    if metric == "cityblock":
        return float(d.sum())
    return float(d.max())


def _same(a, b):
    inf = np.isinf(b)
    assert np.array_equal(np.isinf(a), inf)
    np.testing.assert_allclose(a[~inf], b[~inf], rtol=0, atol=1e-9)


def _cases():
    rng = np.random.default_rng(7)
    out = []
    for nd in (1, 2, 3):
        for k in range(12):
            shape = tuple(int(v) for v in rng.integers(1, 9 if nd < 3 else 6, size=nd))
            dens = (0.0, 0.03, 0.2, 0.6, 1.0)[k % 5]
            mask = rng.random(shape) < dens
            pitch = (1.0,) * nd if k % 2 else tuple(float(v) for v in
                                                   rng.choice([0.5, 1.0, 1.7, 2.0], nd))
            out.append((mask, pitch))
    return out


CASES = _cases()


@pytest.mark.parametrize("metric", METRICS)
@pytest.mark.parametrize("case", range(len(CASES)))
def test_core_transform_matches_brute_force(metric, case):
    target, pitch = CASES[case]
    d, idx = D._transform(target, metric, pitch, True)
    ref = _brute(target, metric, pitch)
    _same(d, ref)
    if target.any():
        for c in itertools.product(*[range(n) for n in target.shape]):
            j = tuple(int(a[c]) for a in idx)
            assert target[j]
            assert abs(_dist(j, c, metric, pitch) - ref[c]) < 1e-9


def _frame(pitch):
    return Frame.make(len(pitch), pitch=pitch)


@pytest.mark.parametrize("metric", METRICS)
@pytest.mark.parametrize("case", range(0, len(CASES), 2))
def test_inside_and_outside_on_pixel_sets(metric, case):
    mask, pitch = CASES[case]
    if mask.ndim == 1:
        pytest.skip("run sets have at least two axes")
    X = RunSet.from_dense(mask, frame=_frame(pitch))
    d_in = R.distance_transform(X, metric)
    ref_in = np.where(mask, _brute(~mask, metric, pitch), 0.0)
    _same(d_in, ref_in)
    d_out = R.distance_transform(X, metric, side="outside")
    ref_out = np.where(mask, 0.0, _brute(mask, metric, pitch))
    _same(d_out, ref_out)


@pytest.mark.parametrize("metric", METRICS)
def test_border_background_measures_to_the_box_edge(metric):
    rng = np.random.default_rng(3)
    mask = rng.random((9, 12)) < 0.8
    X = RunSet.from_dense(mask)
    d = R.distance_transform(X, metric, border="background")
    pad = np.pad(mask, 1, constant_values=False)
    ref = np.where(pad, _brute(~pad, metric, (1, 1)), 0.0)[1:-1, 1:-1]
    _same(d, ref)
    full = R.distance_transform(RunSet.from_dense(np.ones((5, 7), bool)), metric)
    assert np.isinf(full).all()
    edge = R.distance_transform(RunSet.from_dense(np.ones((5, 7), bool)), metric,
                                border="background")
    assert edge[0, 0] == 1 and edge.max() == 3


def test_box_differs_from_the_extent():
    mask = np.zeros((6, 10), bool)
    mask[1:5, 2:8] = True
    X = RunSet.from_dense(mask).with_extent(None)
    with pytest.raises(ValueError, match="extent or an explicit box"):
        R.distance_transform(X)
    box = ((-2, 8), (-3, 12))
    d = R.distance_transform(X, box=box)
    big = np.zeros((10, 15), bool)
    big[3:7, 5:11] = True
    _same(d, np.where(big, _brute(~big, "euclidean", (1, 1)), 0.0))
    with pytest.raises(ValueError, match="integer last-axis"):
        R.distance_transform(X, box=((0, 6), (0.5, 10)))


def test_real_endpoints_use_pixel_centres():
    X = RunSet.from_rows([0, 1, 1, 2], [0.4, 1.6, 4.4, 0.0], [5.6, 3.2, 8.0, 2.4],
                         extent=((0, 3), (0, 8)))
    assert not X.on_pixel_boundaries()
    mask = X.to_dense(rule="center")
    _same(R.distance_transform(X), np.where(mask, _brute(~mask, "euclidean", (1, 1)), 0.0))


def test_squared_and_indices_on_a_run_set():
    rng = np.random.default_rng(11)
    mask = rng.random((7, 9)) < 0.5
    X = R.translate(RunSet.from_dense(mask).with_extent(None), (10, 20)).with_extent(
        ((10, 17), (20, 29)))
    d, near = R.distance_transform(X, return_indices=True)
    sq = R.distance_transform(X, squared=True)
    np.testing.assert_allclose(sq, d * d)
    assert near.shape == (2, 7, 9)
    for r, c in itertools.product(range(7), range(9)):
        y, x = near[:, r, c]
        if mask[r, c]:
            assert not mask[y - 10, x - 20]
            assert abs(np.hypot(y - 10 - r, x - 20 - c) - d[r, c]) < 1e-12
        else:
            assert (y, x) == (r + 10, c + 20) and d[r, c] == 0


def test_indices_minus_one_when_nothing_to_measure():
    X = RunSet.from_dense(np.ones((3, 4), bool))
    d, near = R.distance_transform(X, return_indices=True)
    assert np.isinf(d).all() and (near == -1).all()


def test_signed_distance():
    rng = np.random.default_rng(5)
    mask = rng.random((8, 11)) < 0.45
    X = RunSet.from_dense(mask, frame=_frame((1.5, 1.0)))
    s = R.signed_distance(X)
    ref = np.where(mask, -_brute(~mask, "euclidean", (1.5, 1.0)),
                   _brute(mask, "euclidean", (1.5, 1.0)))
    _same(s, ref)
    assert not (s == 0).any()


def test_family_each_and_union():
    a = np.zeros((6, 9), bool)
    a[1:4, 1:4] = True
    b = np.zeros((6, 9), bool)
    b[2:5, 5:8] = True
    F = R.family_of(RunSet.from_dense(a), RunSet.from_dense(b))
    each = R.distance_transform(F, family="each")
    assert each.shape == (2, 6, 9)
    _same(each[0], R.distance_transform(RunSet.from_dense(a)))
    _same(each[1], R.distance_transform(RunSet.from_dense(b)))
    _same(R.distance_transform(F, family="union"), R.distance_transform(
        RunSet.from_dense(a | b)))
    d, near = R.distance_transform(F, family="each", return_indices=True)
    assert near.shape == (2, 2, 6, 9)
    with pytest.raises(Exception):
        R.distance_transform(F)


def test_three_d_volume():
    rng = np.random.default_rng(9)
    mask = rng.random((5, 6, 7)) < 0.7
    X = RunSet.from_dense(mask, frame=_frame((2.0, 1.0, 0.5)))
    for metric in METRICS:
        _same(R.distance_transform(X, metric),
              np.where(mask, _brute(~mask, metric, (2.0, 1.0, 0.5)), 0.0))


def test_bad_arguments():
    X = RunSet.from_dense(np.ones((2, 2), bool))
    with pytest.raises(ValueError, match="metric"):
        R.distance_transform(X, "octagonal")
    with pytest.raises(ValueError, match="side"):
        R.distance_transform(X, side="both")
    with pytest.raises(ValueError, match="border"):
        R.distance_transform(X, border="mirror")
    with pytest.raises(TypeError):
        R.distance_transform(np.ones((2, 2), bool))


def test_large_image_is_reasonably_fast():
    import time
    rng = np.random.default_rng(0)
    mask = rng.random((512, 512)) > 0.01
    X = RunSet.from_dense(mask)
    t0 = time.perf_counter()
    d = R.distance_transform(X)
    assert time.perf_counter() - t0 < limit(30)
    assert np.isfinite(d).all()


# ------------------------------------------------------------------- hausdorff ---
def _hd_brute(a, b, metric, pitch, directed=False, q=None):
    p = np.asarray(pitch, np.float64)
    pa, pb = np.argwhere(a) * p, np.argwhere(b) * p

    def one(u, v):
        if not len(u):
            return None
        if not len(v):
            return np.full(len(u), np.inf)
        d = np.abs(u[:, None, :] - v[None])
        if metric == "euclidean":
            return np.sqrt((d ** 2).sum(-1)).min(1)
        return (d.sum(-1) if metric == "cityblock" else d.max(-1)).min(1)

    out = 0.0
    for v in ([one(pa, pb)] if directed else [one(pa, pb), one(pb, pa)]):
        if v is not None and len(v):
            out = max(out, v.max() if q is None else np.quantile(v, q, method="higher"))
    return out


@pytest.mark.parametrize("seed", range(4))
@pytest.mark.parametrize("metric", METRICS)
def test_hausdorff_against_brute_force(seed, metric):
    rng = np.random.default_rng(seed)
    for shape, pitch in (((13, 17), (1.0, 1.0)), ((9, 11), (2.0, 0.5)), ((5, 6, 7), (1, 1, 1))):
        a = rng.random(shape) < 0.12
        b = rng.random(shape) < 0.1
        fr = Frame.make(len(shape), pitch=tuple(float(v) for v in pitch))
        X, Y = RunSet.from_dense(a, frame=fr), RunSet.from_dense(b, frame=fr)
        for directed in (False, True):
            for q in (None, 0.5, 0.95):
                got = D.hausdorff_distance(X, Y, metric, directed=directed, quantile=q)
                assert got == pytest.approx(_hd_brute(a, b, metric, pitch, directed, q))


def test_hausdorff_real_endpoints_boxes_and_families():
    X = RunSet.from_rows([0, 3], [0.25, 6.4], [2.6, 9.0])
    Y = RunSet.from_rows([0], [10.5], [11.5])
    a = X.to_dense(((0, 4), (0, 12)), rule="center")
    b = Y.to_dense(((0, 4), (0, 12)), rule="center")
    for directed in (False, True):
        for P, Q, p, q in ((X, Y, a, b), (Y, X, b, a)):
            assert D.hausdorff_distance(P, Q, directed=directed) == pytest.approx(
                _hd_brute(p, q, "euclidean", (1, 1), directed))
    E = RunSet.from_rows([0], [0.1], [0.4])                   # no pixel centre
    assert not E.to_dense(((0, 1), (0, 2)), rule="center").any()
    assert D.hausdorff_distance(E, E) == 0.0
    assert D.hausdorff_distance(X, E) == np.inf
    assert D.hausdorff_distance(E, X, directed=True) == 0.0
    F = R.family_of(X, Y)
    G = R.family_of(Y, X)
    each = D.hausdorff_distance(F, G, family="each")
    assert np.allclose(each, [D.hausdorff_distance(X, Y), D.hausdorff_distance(Y, X)])
    assert D.hausdorff_distance(F, X, family="union") == pytest.approx(
        D.hausdorff_distance(R.union(X, Y), X))
    with pytest.raises(TypeError):
        D.hausdorff_distance(F, G)
    with pytest.raises(ValueError):
        D.hausdorff_distance(F, X, family="each")
    with pytest.raises(ValueError):
        D.hausdorff_distance(X, Y, quantile=1.5)
    with pytest.raises(ValueError):
        D.hausdorff_distance(X, RunSet.from_dense(np.ones((2, 2), bool),
                                                  frame=Frame.make(2, pitch=(2.0, 1.0))))


def _md_brute(a, b, metric, pitch):
    p = np.asarray(pitch, np.float64)
    pa, pb = np.argwhere(a) * p, np.argwhere(b) * p
    if not (len(pa) and len(pb)):
        return np.inf
    d = np.abs(pa[:, None, :] - pb[None])
    if metric == "euclidean":
        return float(np.sqrt((d ** 2).sum(-1)).min())
    return float((d.sum(-1) if metric == "cityblock" else d.max(-1)).min())


def _measure(u, v, metric, pitch):
    d = np.abs(np.subtract(u, v)) * np.asarray(pitch, np.float64)
    if metric == "euclidean":
        return float(np.sqrt((d ** 2).sum()))
    return float(d.sum() if metric == "cityblock" else d.max())


@pytest.mark.parametrize("seed", range(4))
@pytest.mark.parametrize("metric", METRICS)
def test_min_distance_against_brute_force(seed, metric):
    rng = np.random.default_rng(seed)
    for shape, pitch in (((15, 19), (1.0, 1.0)), ((11, 13), (2.0, 0.5)), ((6, 7, 8), (1, 1, 1))):
        for density in (0.02, 0.1):
            a = rng.random(shape) < density
            b = rng.random(shape) < density
            fr = Frame.make(len(shape), pitch=tuple(float(v) for v in pitch))
            X, Y = RunSet.from_dense(a, frame=fr), RunSet.from_dense(b, frame=fr)
            want = _md_brute(a, b, metric, pitch)
            d, px, py = D.min_distance(X, Y, metric, return_points=True)
            assert d == pytest.approx(want)
            assert D.min_distance(Y, X, metric) == pytest.approx(want)
            if np.isfinite(want):
                assert a[px] and b[py]
                assert _measure(px, py, metric, pitch) == pytest.approx(want)
            else:
                assert px is None and py is None


@pytest.mark.parametrize("metric", METRICS)
def test_min_distance_far_apart_regions(metric):
    a = np.zeros((400, 500), bool)
    b = np.zeros((400, 500), bool)
    a[3:6, 2:9] = True
    a[390, 5] = True
    b[350:360, 480:497] = True
    b[10, 490] = True
    X, Y = RunSet.from_dense(a), RunSet.from_dense(b)
    d, px, py = D.min_distance(X, Y, metric, return_points=True)
    assert d == pytest.approx(_md_brute(a, b, metric, (1, 1)))
    assert a[px] and b[py]


def test_min_distance_real_endpoints_overlap_and_families():
    X = RunSet.from_rows([0, 3], [0.25, 6.4], [2.6, 9.0])
    Y = RunSet.from_rows([1], [10.5], [11.5])
    box = ((0, 4), (0, 12))
    a, b = X.to_dense(box, rule="center"), Y.to_dense(box, rule="center")
    assert D.min_distance(X, Y) == pytest.approx(_md_brute(a, b, "euclidean", (1, 1)))
    assert D.min_distance(X, X) == 0.0
    E = RunSet.from_rows([0], [0.1], [0.4])                   # no pixel centre
    assert D.min_distance(X, E) == np.inf
    assert D.min_distance(E, X, return_points=True) == (np.inf, None, None)
    F, G = R.family_of(X, Y), R.family_of(Y, Y)
    assert np.allclose(D.min_distance(F, G, family="each"),
                       [D.min_distance(X, Y), 0.0])
    one = D.min_distance(F, Y, family="each")
    assert np.allclose(one, [D.min_distance(X, Y), 0.0])
    d, pts = D.min_distance(F, Y, family="each", return_points=True)
    assert len(pts) == 2 and pts[1][0] == pts[1][1]
    assert D.min_distance(F, Y, family="union") == 0.0
    with pytest.raises(TypeError):
        D.min_distance(F, G)
    with pytest.raises(ValueError):
        D.min_distance(X, F, family="each")
    with pytest.raises(ValueError):
        D.min_distance(F, R.family_of(X), family="each")
    with pytest.raises(ValueError):
        D.min_distance(X, RunSet.from_dense(np.ones((2, 2), bool),
                                            frame=Frame.make(2, pitch=(2.0, 1.0))))


def _nearest_brute(masks, metric, pitch):
    n = len(masks)
    dist, index = np.full(n, np.inf), np.full(n, -1)
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            d = _md_brute(masks[i], masks[j], metric, pitch)
            if d < dist[i] - 1e-9:
                dist[i], index[i] = d, j
    return dist, index


@pytest.mark.parametrize("seed", range(3))
@pytest.mark.parametrize("metric", METRICS)
def test_nearest_element_against_brute_force(seed, metric):
    rng = np.random.default_rng(seed)
    for shape, pitch in (((30, 40), (1.0, 1.0)), ((20, 25), (1.5, 0.5)), ((8, 9, 10), (1, 1, 1))):
        n = int(rng.integers(2, 9))
        lab = rng.integers(0, n + 1, shape) * (rng.random(shape) < 0.08)
        fr = Frame.make(len(shape), pitch=tuple(float(v) for v in pitch))
        masks = [lab == k for k in range(1, n + 1)]
        F = R.family_of(*[RunSet.from_dense(m, frame=fr) for m in masks])
        got = D.nearest_element(F, metric)
        want_d, want_i = _nearest_brute(masks, metric, pitch)
        assert np.allclose(got["distance"], want_d)
        assert np.array_equal(got["index"], want_i)


def test_nearest_element_ties_overlaps_and_empty():
    m = np.zeros((9, 9), bool)
    parts = []
    for r, c in ((4, 4), (0, 4), (8, 4), (4, 0)):             # a centre, three at distance 4
        p = m.copy()
        p[r, c] = True
        parts.append(RunSet.from_dense(p))
    E = RunSet.from_rows([0], [0.1], [0.4]).with_extent(parts[0].extent)   # no pixel centre
    F = R.family_of(E, *parts, parts[0])
    got = D.nearest_element(F)
    assert got["index"][0] == -1 and np.isinf(got["distance"][0])
    assert got["index"][1] == 5 and got["distance"][1] == 0.0  # the copy of itself
    assert got["index"][5] == 1
    assert got["index"][2] == 1 and got["distance"][2] == pytest.approx(4.0)
    assert got["index"][3] == 1 and got["distance"][3] == pytest.approx(4.0)
    assert got["index"][4] == 1 and got["distance"][4] == pytest.approx(4.0)
    single = D.nearest_element(R.family_of(parts[0]))
    assert single["index"].tolist() == [-1] and np.isinf(single["distance"][0])
    with pytest.raises(TypeError):
        D.nearest_element(parts[0])
