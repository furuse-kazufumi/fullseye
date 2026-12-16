# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Openings and closings on the bitset of the extent in one native call (design memo 0007,
bitset tiles): no runs between the halves, the same result as the two halves one by one,
for both border rules, in 2-D and 3-D, with data touching the extent's edges."""
import numpy as np
import pytest

import realrun as R
from realrun import _native
from realrun import morph as M
from realrun.runset import RunSet

pytestmark = pytest.mark.skipif(not _native.available(), reason="native layer unavailable")


def _ses(ndim):
    if ndim == 2:
        return [R.box((1, 1)), R.box((0, 2)), R.box((2, 0)), R.disc(2.0), R.cross((1, 1)),
                R.line((1, 2), 0, 2), R.line((1, -1), -1, 1)]
    return [R.box((1, 1, 1)), R.ball(1.5), R.line((1, 0, 1), -1, 1), R.box((0, 1, 2))]


def _masks(seed, ndim, n):
    rng = np.random.default_rng(seed)
    for _ in range(n):
        shape = tuple(int(v) for v in rng.integers(3, 15 if ndim == 2 else 8, ndim))
        yield rng.random(shape) < rng.uniform(0.2, 0.95)


def _halves(fn, X, se, border):
    first_erode = fn is R.opening
    a = R.erode if first_erode else R.dilate
    b = R.dilate if first_erode else R.erode
    kw = {"border": border}
    mid = a(X, se, path="runs", **(kw if first_erode else {}))
    return b(mid, se, path="runs", **({} if first_erode else kw))


@pytest.mark.parametrize("ndim", [2, 3])
@pytest.mark.parametrize("border", ["ignore", "background"])
@pytest.mark.parametrize("fn", [R.opening, R.closing])
def test_chain_same_as_halves(ndim, border, fn):
    ses = _ses(ndim)
    assert ses
    for i, m in enumerate(_masks(7 + ndim, ndim, 40)):
        X = RunSet.from_dense(m)
        for se in ses:
            info = {}
            got = fn(X, se, path="dense", border=border, info=info)
            assert got.equals(_halves(fn, X, se, border)), (i, se)
            assert info["second"]["reason"] in ("same bitset", "forced", "cost")


@pytest.mark.parametrize("ndim", [2, 3])
def test_longer_chains_and_early_stop(ndim):
    for m in _masks(30 + ndim, ndim, 30):
        X = RunSet.from_dense(m)
        for se in _ses(ndim)[:3]:
            for steps in ([True, True, False, False], [False, True, False, True], [True]):
                got, done = _native.morph_chain(X, se, steps, ignore=True)
                assert 1 <= done <= len(steps)
                for st in steps[done:]:
                    got = (R.erode(got, se, path="runs") if st else
                           R.dilate(got, se, path="runs"))
                want = X
                for st in steps:
                    want = (R.erode(want, se, path="runs") if st else
                            R.dilate(want, se, path="runs"))
                assert got.equals(want)


def test_chain_is_taken_and_stops_on_sparse_results(monkeypatch):
    rng = np.random.default_rng(3)
    X = RunSet.from_dense(rng.random((300, 700)) < 0.97)
    calls = []
    real = _native.morph_chain
    monkeypatch.setattr(_native, "morph_chain",
                        lambda *a, **k: calls.append(1) or real(*a, **k))
    info = {}
    out = R.opening(X, R.box((1, 1)), path="dense", info=info)
    assert calls and info["second"]["reason"] == "same bitset"
    monkeypatch.setattr(M, "_pair_bits", lambda *a: None)
    assert out.equals(R.opening(X, R.box((1, 1)), path="dense"))
    # an erosion that leaves almost nothing goes on as runs after the first half
    sparse = RunSet.from_dense(rng.random((300, 700)) < 0.5)
    _, done = real(sparse, R.box((3, 3)), (True, False))
    assert done == 1


def test_no_chain_without_extent_or_native():
    X = RunSet.from_rows([0, 1, 2], [0, 0, 0], [5, 5, 5])
    info = {}
    R.opening(X, R.box((1, 1)), info=info)
    assert info["second"]["reason"] != "same bitset"
    Y = X.with_extent(((0, 3), (0.0, 5.0)))
    R.opening(Y, R.box((1, 1)), native="off", info=info)
    assert info["second"]["reason"] != "same bitset"
