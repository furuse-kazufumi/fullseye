# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Sparse row index (design memo 0007, candidate A): when the row box is far larger than
the runs, set operations walk only the rows that hold runs and dilation / unbounded
erosion run on the set with long empty gaps shortened.  The results are the same as on the
full row table, with or without the C engines, and rows far past ``MAX_ROWS`` apart no
longer need the NumPy fallback."""
import numpy as np
import pytest

import realrun as R
from realrun import _native
from realrun import runset as RS
from realrun import se as SE
from realrun.runset import RunSet

BIG = 2 ** 31
NATIVE = ["off"] + (["on"] if _native.available() else [])


def _parts(Z):
    return (Z.rows().tolist(), Z.starts.tolist(), Z.ends.tolist(), Z.extent)


def _far(seed, ndim=2, n=12, gap=10 ** 6, quarter=False):
    """Small random clumps of runs whose rows lie ``gap`` or so apart along every
    leading axis."""
    rng = np.random.default_rng(seed)
    rows, s, e = [], [], []
    for _ in range(n):
        base = rng.integers(-3, 4, ndim - 1) * gap + rng.integers(-5, 5, ndim - 1)
        for _ in range(int(rng.integers(1, 6))):
            r = base + rng.integers(0, 4, ndim - 1)
            x0 = float(rng.integers(0, 20)) + (rng.integers(0, 4) / 4 if quarter else 0)
            rows.append(r)
            s.append(x0)
            e.append(x0 + float(rng.integers(1, 6)))
    return RunSet.from_rows(np.array(rows), s, e, ndim=ndim)


def _dense_like(monkeypatch):
    monkeypatch.setattr(RS, "SPARSE_MIN_ROWS", 2 ** 62)


SETOPS = [R.union, R.intersection, R.difference, R.symmetric_difference]


@pytest.mark.parametrize("seed", range(12))
@pytest.mark.parametrize("ndim", [2, 3])
@pytest.mark.parametrize("native", NATIVE)
def test_setops_same_as_full_table(seed, ndim, native, monkeypatch):
    gap = 300
    A = _far(seed, ndim, gap=gap, quarter=True)
    B = _far(seed + 100, ndim, gap=gap, quarter=True)
    monkeypatch.setattr(RS, "SPARSE_MIN_ROWS", 8)
    if native == "on":
        calls = []
        real = _native.setop
        monkeypatch.setattr(_native, "setop", lambda n, *a: calls.append(n) or real(n, *a))
    got = [_parts(f(A, B, native=native)) for f in SETOPS]
    if native == "on":                     # the C engine walked the occupied rows only
        space = RS._combine(A, B)[1].size if A.space != B.space else A.space.size
        assert calls and max(calls) * RS.SPARSE_FACTOR < space
    _dense_like(monkeypatch)
    want = [_parts(f(A, B, native="off")) for f in SETOPS]
    assert got == want


def _se_list(ndim):
    if ndim == 2:
        # symmetric, one-sided and off-centre elements
        return [R.box((1, 1)), R.box((3, 0)), R.disc(2.5), R.line((1, 1), 0, 3),
                SE.from_rows([[0], [2], [3]], [-1.0, 0.0, 0.0], [1.0, 2.0, 0.5])]
    return [R.box((1, 1, 1)), R.ball(1.5), R.line((1, -1, 0), 0, 2),
            SE.from_rows([[0, 0], [2, -1]], [0.0, -1.0], [1.0, 1.0])]


@pytest.mark.parametrize("seed", range(10))
@pytest.mark.parametrize("ndim", [2, 3])
@pytest.mark.parametrize("native", NATIVE)
def test_dilate_erode_same_as_full_table(seed, ndim, native, monkeypatch):
    A = _far(seed, ndim, gap=30)
    for se in _se_list(ndim):
        monkeypatch.setattr(RS, "SPARSE_MIN_ROWS", 8)
        d = R.dilate(A, se, native=native)
        assert R.last_path().get("rows") == "squeezed"
        got = [_parts(d), _parts(R.erode(d, se, native=native)),
               _parts(R.erode(A, se, native=native))]
        _dense_like(monkeypatch)
        d0 = R.dilate(A, se, native="off")
        assert "rows" not in R.last_path()
        want = [_parts(d0), _parts(R.erode(d0, se, native="off")),
                _parts(R.erode(A, se, native="off"))]
        assert got == want


@pytest.mark.parametrize("native", NATIVE)
def test_dilation_with_extent_clips(native, monkeypatch):
    monkeypatch.setattr(RS, "SPARSE_MIN_ROWS", 8)
    A = _far(3, 2, gap=30).with_extent(((-100, 100), (0.0, 12.0)))
    se = R.box((2, 3))
    got = R.dilate(A, se, native=native)
    assert R.last_path().get("rows") == "squeezed"
    assert got.extent == A.extent
    _dense_like(monkeypatch)
    assert _parts(got) == _parts(R.dilate(A, se, native="off"))


def test_erosion_with_extent_keeps_full_table(monkeypatch):
    # the edge rule of an extent reads the empty rows, so erosion in an extent is not
    # squeezed
    monkeypatch.setattr(RS, "SPARSE_MIN_ROWS", 8)
    A = _far(4, 2, gap=30).with_extent(((-100, 100), (0.0, 30.0)))
    R.erode(A, R.box((1, 1)))
    assert "rows" not in R.last_path()


def test_gaps_of_exactly_the_reach():
    # rows 2k+1 apart (and 2k, 2k+2) around the cap: the mapping back keeps them apart
    for k in (1, 2, 3):
        for d in range(2 * k - 1, 2 * k + 4):
            A = RunSet.from_rows([0, d, d + 10 ** 7], [0, 0, 0], [1, 1, 1])
            se = R.box((k, 0))
            want = sorted({(r + o) for r in (0, d, d + 10 ** 7) for o in range(-k, k + 1)})
            assert R.dilate(A, se).rows()[:, 0].tolist() == want
            E = R.erode(R.dilate(A, se), se)
            assert E.rows()[:, 0].tolist() == sorted(
                {r for r in want if all(r + o in want for o in range(-k, k + 1))})


@pytest.mark.skipif(not _native.available(), reason="native layer unavailable")
def test_rows_past_max_rows_run_in_c():
    X = RunSet.from_rows([-BIG, -BIG + 1, BIG - 1], [0, 1.5, 0], [3, 4, 3])
    Y = RunSet.from_rows([-BIG + 1, 5, BIG - 2], [2, 0, 1], [6, 2, 2])
    for f in (lambda n: R.dilate(X, R.box((1, 1)), native=n),
              lambda n: R.erode(R.dilate(X, R.box((1, 1)), native=n), R.box((1, 1)),
                                native=n),
              lambda n: R.union(X, Y, native=n), lambda n: R.intersection(X, Y, native=n),
              lambda n: R.difference(X, Y, native=n),
              lambda n: R.symmetric_difference(X, Y, native=n)):
        assert _parts(f("on")) == _parts(f("off"))


def test_disc_of_many_far_copies_is_fast():
    yy, xx = np.mgrid[-20:21, -20:21]
    D = RunSet.from_dense(yy ** 2 + xx ** 2 <= 400).with_extent(None)
    parts = [R.translate(D, (k * 10 ** 6, 0)) for k in range(200)]
    X = parts[0]
    for P in parts[1:]:
        X = R.union(X, P)
    assert len(X) == 200 * 41
    out = R.dilate(X, R.disc(3))
    assert R.area(out) == pytest.approx(200 * R.area(R.dilate(D, R.disc(3))))
