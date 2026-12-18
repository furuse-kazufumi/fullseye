# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""rank_region (realrun.region) against references: the window content summed run by run
in exact fractions (real endpoints, 2-D and 3-D, both rules) and a box count on dense
pixel sets."""
import itertools
from fractions import Fraction as Fr

import numpy as np
import pytest

import realrun as R
from realrun.runset import RunSet


def _content(X, row, x, half, w):
    q = Fr(X.quantum)
    tot = Fr(0)
    for rr, s, e in zip(X.rows(), X.ustarts, X.uends):
        if all(abs(int(rr[i]) - row[i]) <= half[i] for i in range(len(half))):
            lo = max(Fr(int(s)) * q, x - w / 2)
            hi = min(Fr(int(e)) * q, x + w / 2)
            if hi > lo:
                tot += hi - lo
    return tot


def _member(Y, row, x):
    q = Fr(Y.quantum)
    for rr, s, e in zip(Y.rows(), Y.ustarts, Y.uends):
        if tuple(int(v) for v in rr) == row and Fr(int(s)) * q <= x < Fr(int(e)) * q:
            return True
    return False


def _cases():
    rng = np.random.default_rng(3)
    out = []
    while len(out) < 12:
        nd = 2 if len(out) % 3 else 3
        shp = tuple(int(v) for v in rng.integers(1, 5, nd - 1))
        W = int(rng.integers(2, 8))
        if len(out) % 2:
            X = RunSet.from_dense(rng.random(shp + (W,)) < 0.5, extent=False)
        else:
            n = int(rng.integers(1, 8))
            rows = np.stack([rng.integers(0, v, n) for v in shp], 1)
            s = rng.random(n) * W
            X = RunSet.from_rows(rows, s, s + rng.random(n) * 3 + 0.05, quantum=2 ** -3)
        if not len(X):
            continue
        size = tuple(int(rng.choice([1, 3])) for _ in shp) + (
            float(rng.choice([0.5, 1, 2, 3])),)
        out.append((X, shp, W, size, float(rng.choice([0.25, 0.5, 1, 2, 3]))))
    return out


CASES = _cases()


@pytest.mark.parametrize("i", range(len(CASES)))
def test_rank_region_against_exact_content(i):
    X, shp, W, size, k = CASES[i]
    half = [v // 2 for v in size[:-1]]
    w = Fr(size[-1])
    q = Fr(X.quantum)
    P = R.rank_region(X, size, k, rule="pixel")
    E = R.rank_region(X, size, k)
    for row in itertools.product(*[range(-1, v + 1) for v in shp]):
        for c in range(-3, W + 4):
            x = Fr(c) + Fr(1, 2)
            assert _member(P, row, x) == (_content(X, row, x, half, w) >= Fr(k))
        for u in range(int(-3 / q), int((W + 4) / q)):
            mid = (Fr(u) + Fr(1, 2)) * q
            cm = _content(X, row, mid, half, w)
            if cm == Fr(k):
                continue
            a = _content(X, row, mid - q / 2, half, w) >= Fr(k)
            b = _content(X, row, mid + q / 2, half, w) >= Fr(k)
            if a != b:
                continue                          # a crossing inside this step: rounded
            assert _member(E, row, mid) == (cm > Fr(k))


@pytest.mark.parametrize("n,k", [(3, 1), (3, 5), (3, 9), (5, 13), (7, 30)])
def test_pixel_rule_is_a_box_count(n, k):
    rng = np.random.default_rng(n * 31 + k)
    m = rng.random((40, 50)) < 0.45
    X = RunSet.from_dense(m)
    h = n // 2
    c = np.pad(np.pad(m.astype(np.int64), h).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    count = c[n:, n:] - c[:-n, n:] - c[n:, :-n] + c[:-n, :-n]
    Y = R.rank_region(X, (n, n), k, rule="pixel")
    assert np.array_equal(Y.to_dense(), count >= k)
    assert Y.on_pixel_boundaries()


def test_k_one_pixel_window_is_identity_and_window_dilates():
    rng = np.random.default_rng(1)
    X = RunSet.from_dense(rng.random((20, 30)) < 0.4)
    assert R.rank_region(X, (1, 1), 1, rule="pixel").equals(X)
    shrunk = RunSet.from_rows(X.rows()[:, 0], X.starts + 0.5, X.ends - 0.5,
                              extent=X.extent)
    assert R.rank_region(X, (1, 1), 1).equals(shrunk)
    Y = R.rank_region(X, (3, 3), 1, rule="pixel")
    assert Y.equals(R.dilate(X, R.box((1, 1))))


def test_family_and_refusals():
    a = RunSet.from_rows([0, 1], [0, 0], [3, 3])
    b = RunSet.from_rows([4], [1], [5])
    F = R.family_of(a, b)
    out = R.rank_region(F, (3, 3), 2, family="each")
    assert out.count() == 2 and out[0].equals(R.rank_region(a, (3, 3), 2))
    assert R.rank_region(F, (3, 3), 2, family="union").equals(
        R.rank_region(R.union(a, b), (3, 3), 2))
    with pytest.raises(Exception):
        R.rank_region(F, (3, 3), 2)
    with pytest.raises(ValueError, match="odd"):
        R.rank_region(a, (2, 3), 1)
    with pytest.raises(ValueError, match="width"):
        R.rank_region(a, (3, 0), 1)
    with pytest.raises(ValueError, match="multiple of the quantum"):
        R.rank_region(a, (3, 3), 0)
    with pytest.raises(ValueError, match="rule"):
        R.rank_region(a, (3, 3), 1, rule="any")
    assert not len(R.rank_region(RunSet.empty(2), (3, 3), 1))
