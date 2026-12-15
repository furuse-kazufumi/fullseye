"""partition_dynamic and select_shape_std on real runs (:mod:`realrun.region`)."""

import math

import numpy as np
import pytest

import realrun as R
from realrun.runset import RunSet


def _ref_cuts(m, distance, percent):
    cols = np.flatnonzero(m.any(axis=tuple(range(m.ndim - 1))))
    x0, x1 = int(cols.min()), int(cols.max()) + 1
    flat = m.reshape(-1, m.shape[-1])
    pad = np.pad(flat, ((0, 0), (1, 1)))

    def cost(x):
        return int(np.sum(pad[:, x] & pad[:, x + 1]))
    lo, hi = distance * (1 - percent / 100), distance * (1 + percent / 100)
    cuts, cur = [x0], x0
    while x1 - cur > hi:
        wlo = max(math.ceil(cur + lo), cur + 1)
        whi = max(math.floor(cur + hi), wlo)
        cur = min(range(wlo, whi + 1), key=lambda x: (cost(x), abs(x - cur - distance), x))
        cuts.append(cur)
    return cuts + [x1]


@pytest.mark.parametrize("seed", range(10))
def test_partition_dynamic_against_reference(seed):
    rng = np.random.default_rng(seed)
    shape = (int(rng.integers(3, 12)), int(rng.integers(20, 70)))
    m = rng.random(shape) < rng.uniform(0.4, 0.9)
    X = RunSet.from_dense(m)
    dist, pct = int(rng.integers(3, 15)), float(rng.choice([0, 20, 50, 100]))
    F = R.partition_dynamic(X, dist, pct)
    cuts = _ref_cuts(m, dist, pct)
    want = [m[:, a:b] for a, b in zip(cuts[:-1], cuts[1:])]
    want_parts = []
    for (a, b), w in zip(zip(cuts[:-1], cuts[1:]), want):
        if w.any():
            part = np.zeros_like(m)
            part[:, a:b] = w
            want_parts.append(part)
    got = [g.to_dense(box=((0, shape[0]), (0, shape[1]))) for g in F]
    assert len(got) == len(want_parts)
    for g, w in zip(got, want_parts):
        assert np.array_equal(g, w)
    assert R.is_disjoint(F) and R.union_all(F).equals(X)


def test_partition_dynamic_3d_and_real_cuts():
    m = np.random.default_rng(3).random((3, 4, 30)) < 0.7
    X = RunSet.from_dense(m)
    F = R.partition_dynamic(X, 7, 25)
    assert R.is_disjoint(F) and R.union_all(F).equals(X)
    assert _ref_cuts(m, 7, 25)[1:-1] == [int(R.bbox(g)[-1][0]) for g in list(F)[1:]]
    # a quarter-pixel distance puts the cuts between pixel boundaries
    Y = RunSet.from_rows([0, 1], [0.0, 0.0], [5.0, 5.0])
    G = R.partition_dynamic(Y, 1.25, 0)
    assert np.allclose([R.bbox(g)[-1][0] for g in G], [0, 1.25, 2.5, 3.75])
    assert R.count(G) == 4 and R.union_all(G).equals(Y)


def test_partition_dynamic_errors_and_empty():
    X = RunSet.from_dense(np.ones((3, 9), bool))
    assert R.count(R.partition_dynamic(RunSet.empty(2), 3, 10)) == 0
    assert R.count(R.partition_dynamic(X, 100, 10)) == 1
    with pytest.raises(TypeError):
        R.partition_dynamic(R.family_of(X), 3, 10)
    with pytest.raises(ValueError):
        R.partition_dynamic(X, 0, 10)
    with pytest.raises(ValueError):
        R.partition_dynamic(X, 3, 120)


def test_select_shape_std():
    m = np.zeros((20, 30), bool)
    m[1:5, 1:9] = True                       # rectangle, area 32
    yy, xx = np.mgrid[:20, :30]
    m |= (yy - 12) ** 2 + (xx - 8) ** 2 <= 25      # disc, area 81
    for k in range(8):                       # a diagonal bar, area 24
        m[8 + k, 18 + k:21 + k] = True
    F = R.connection(RunSet.from_dense(m))
    a = R.area(F, family="each")
    big = R.select_shape_std(F, "max_area")
    assert R.count(big) == 1 and np.isclose(R.area(big[0]), max(a))
    r1 = R.select_shape_std(F, "rectangle1", 90)
    assert [R.area(g) for g in r1] == [32]
    # the bar fills 2/3 of its rotated rectangle but under a third of its box
    r2 = R.select_shape_std(F, "rectangle2", 60)
    assert sorted(R.area(g) for g in r2) == [24, 32, 81]
    assert sorted(R.area(g) for g in R.select_shape_std(F, "rectangle1", 60)) == [32, 81]
    assert sorted(R.area(g) for g in R.select_shape_std(F, "rectangle2", 69)) == [32, 81]
    assert R.count(R.select_shape_std(F, "rectangle1", 0)) == 3
    E = R.RunFamily.empty(2, 2)
    assert R.count(R.select_shape_std(E, "max_area")) == 0
    assert R.count(R.select_shape_std(E, "rectangle1", 0)) == 0
    with pytest.raises(TypeError):
        R.select_shape_std(RunSet.from_dense(m), "max_area")
    with pytest.raises(ValueError):
        R.select_shape_std(F, "circle")
    with pytest.raises(ValueError):
        R.select_shape_std(F, "rectangle1", -1)
