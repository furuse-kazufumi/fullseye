# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""End points, junction points and branches of thin line sets on real runs
(realrun.skelgraph) against the same tests written pixel by pixel on masks."""
import itertools

import numpy as np
import pytest

import realrun as R
from realrun import skelgraph as G
from realrun.runset import RunSet

_NB = ((-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1))


def _ring(m, y, x):
    H, W = m.shape
    return tuple(int(0 <= y + dy < H and 0 <= x + dx < W and m[y + dy, x + dx])
                 for dy, dx in _NB)


def _groups_bf(p):
    """Runs of set neighbours round the ring, counted by walking it."""
    if all(p) or not any(p):
        return 0
    k0 = next(k for k in range(8) if not p[k])
    n, prev = 0, 0
    for i in range(1, 9):
        v = p[(k0 + i) % 8]
        n += v and not prev
        prev = v
    return n


def _end_bf(p):
    on = [k for k in range(8) if p[k]]
    return len(on) == 1 or (len(on) == 2 and (on[1] - on[0]) in (1, 7))


def _dense_pick(m, pred):
    out = np.zeros_like(m)
    for y, x in zip(*np.nonzero(m)):
        out[y, x] = pred(_ring(m, y, x))
    return out


def _rs(m):
    return RunSet.from_dense(m, extent=None)


def _mask(X, shape):
    return X.to_dense(box=((0, shape[0]), (0.0, float(shape[1]))))


def test_patterns_are_exact():
    for name, pred in (("end", G._is_end), ("junction", G._is_junction)):
        pats = G._patterns(name)
        for b in itertools.product((0, 1), repeat=8):
            hit = any(all(v is None or v == w for v, w in zip(p, b)) for p in pats)
            assert hit == pred(b)


def test_groups_against_search():
    for b in itertools.product((0, 1), repeat=8):
        assert G._groups(b) == _groups_bf(b)


@pytest.mark.parametrize("seed", range(12))
def test_random_masks(seed):
    rng = np.random.default_rng(seed)
    m = rng.random((23, 29)) < 0.3
    X = _rs(m)
    for fn, pred in ((R.skeleton_endpoints, _end_bf),
                     (R.skeleton_junctions, lambda p: _groups_bf(p) >= 3)):
        got = _mask(fn(X), m.shape)
        assert np.array_equal(got, _dense_pick(m, pred))


@pytest.mark.parametrize("seed", range(6))
def test_on_skeletons(seed):
    rng = np.random.default_rng(100 + seed)
    m = np.zeros((40, 50), bool)
    for _ in range(4):
        y, x = rng.integers(5, 35), rng.integers(5, 45)
        m[max(0, y - 6):y + 6, max(0, x - 3):x + 3] = True
        m[max(0, y - 2):y + 2, max(0, x - 12):x + 12] = True
    S = R.skeleton(_rs(m))
    sm = _mask(S, m.shape)
    assert np.array_equal(_mask(R.skeleton_endpoints(S), m.shape), _dense_pick(sm, _end_bf))
    assert np.array_equal(_mask(R.skeleton_junctions(S), m.shape),
                          _dense_pick(sm, lambda p: _groups_bf(p) >= 3))


def test_known_shapes():
    m = np.zeros((9, 9), bool)
    m[4, 1:8] = True           # horizontal line
    m[1:4, 4] = True           # branch up: a T
    X = _rs(m)
    E = _mask(R.skeleton_endpoints(X), m.shape)
    assert sorted(zip(*np.nonzero(E))) == [(1, 4), (4, 1), (4, 7)]
    J = _mask(R.skeleton_junctions(X), m.shape)
    assert sorted(zip(*np.nonzero(J))) == [(4, 4)]
    B, Jr = R.split_skeleton(X)
    assert R.count(B) == 3
    assert Jr.equals(R.skeleton_junctions(X))
    assert R.union(R.union_all(B), Jr).equals(X)
    assert sorted(int(a) for a in R.area(B, family="each")) == [3, 3, 3]
    # a closed ring has neither end points nor junctions
    r = np.zeros((7, 7), bool)
    r[1, 1:6] = r[5, 1:6] = True
    r[1:6, 1] = r[1:6, 5] = True
    Y = _rs(r)
    assert not len(R.skeleton_endpoints(Y)) and not len(R.skeleton_junctions(Y))
    # an isolated point is neither
    p = np.zeros((3, 3), bool)
    p[1, 1] = True
    assert not len(R.skeleton_endpoints(_rs(p))) and not len(R.skeleton_junctions(_rs(p)))


def test_far_rows_and_offsets():
    m = np.zeros((5, 9), bool)
    m[2, 1:8] = True
    X = _rs(m)
    far = RunSet.from_rows(np.concatenate([X.rows(), X.rows() + 10 ** 9]),
                           np.concatenate([X.starts, X.starts]) + 0.0,
                           np.concatenate([X.ends, X.ends]), ndim=2)
    E = R.skeleton_endpoints(far)
    assert len(E) == 4
    assert sorted(E.rows()[:, 0].tolist()) == [2, 2, 10 ** 9 + 2, 10 ** 9 + 2]


def test_real_endpoints_use_lattice_steps():
    # a single run [0.25, 3.25) on row 0: its points step by one along x
    X = RunSet.from_rows(np.array([[0]]), np.array([0.25]), np.array([3.25]), ndim=2)
    E = R.skeleton_endpoints(X)
    # the two end strips of length 1 have one neighbour each; the middle has two
    assert np.isclose(E.area(), 2.0)


def test_family_and_extent():
    m = np.zeros((9, 9), bool)
    m[4, 1:8] = True
    m[1:4, 4] = True
    X = RunSet.from_dense(m)
    F = R.family_of(X, X)
    out = R.skeleton_endpoints(F, family="each")
    assert R.count(out) == 2 and out.extent == X.extent
    with pytest.raises(TypeError):
        R.skeleton_endpoints(F)
    with pytest.raises(ValueError):
        R.skeleton_junctions(RunSet.from_dense(np.ones((2, 2, 2), bool)))
    assert not len(R.skeleton_endpoints(RunSet.empty(2)))


def test_split_cross_and_chain():
    m = np.zeros((11, 11), bool)
    m[5, 1:10] = True
    m[1:10, 5] = True          # a plus: four arms
    B, J = R.split_skeleton(_rs(m))
    assert R.count(B) == 4 and len(J)
    assert R.union(R.union_all(B), J).equals(_rs(m))
    assert R.is_disjoint(B)
    # no junction: one branch per component
    n = np.zeros((5, 12), bool)
    n[1, 1:5] = True
    n[3, 6:11] = True
    B2, J2 = R.split_skeleton(_rs(n))
    assert R.count(B2) == 2 and not len(J2)


@pytest.mark.parametrize("seed", range(4))
def test_split_partitions_the_set(seed):
    rng = np.random.default_rng(200 + seed)
    m = np.zeros((40, 50), bool)
    for _ in range(5):
        y, x = rng.integers(5, 35), rng.integers(5, 45)
        m[max(0, y - 6):y + 6, max(0, x - 2):x + 2] = True
        m[max(0, y - 2):y + 2, max(0, x - 10):x + 10] = True
    S = R.skeleton(_rs(m))
    B, J = R.split_skeleton(S)
    assert R.is_disjoint(B)
    assert R.union(R.union_all(B), J).equals(S)
    assert not len(R.intersection(R.union_all(B), J))
