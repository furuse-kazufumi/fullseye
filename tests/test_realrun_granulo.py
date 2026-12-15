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
