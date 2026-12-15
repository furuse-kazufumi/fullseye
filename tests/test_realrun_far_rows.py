# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Regions whose rows lie far apart: holes, fill_up and the skeleton squeeze the empty
rows and give the same result as on pixel masks; any other row table larger than
``MAX_ROWS`` is refused with MemoryError before it is allocated; the C engines, which read
dense row tables, hand such sets to the NumPy engines (the same result), except where they
walk only the occupied rows (set operations, dilation, unbounded erosion)."""
from collections import deque

import numpy as np
import pytest

import realrun as R
from realrun import _keys as K
from realrun import _native
from realrun.runset import RunSet

BIG = 2 ** 31


def _with_empty_bands(m, rng):
    """``m`` with bands of 1 to 4 empty rows inserted at random places."""
    out = []
    for row in m:
        out.append(row)
        if rng.random() < 0.3:
            out.extend([np.zeros_like(row)] * int(rng.integers(1, 5)))
    return np.array(out)


def _masks():
    rng = np.random.default_rng(1215)
    out = []
    for _ in range(40):
        h, w = int(rng.integers(2, 10)), int(rng.integers(2, 12))
        m = rng.random((h, w)) < 0.65
        out.append(_with_empty_bands(m, rng))
    ring = np.ones((5, 5), bool)
    ring[2, 2] = False
    out.append(np.vstack([ring, np.zeros((7, 5), bool), ring, np.zeros((1, 5), bool), ring]))
    return out


MASKS = _masks()


def _holes_dense(m, conn_fg):
    """Background pixels that the dual connectivity cannot lead out of the mask's box."""
    nd = m.ndim
    if nd == 2:
        offs = ([(-1, 0), (1, 0), (0, -1), (0, 1)] if conn_fg == 8 else
                [(a, b) for a in (-1, 0, 1) for b in (-1, 0, 1) if (a, b) != (0, 0)])
    else:
        offs = [o for o in np.ndindex(3, 3, 3) if sum(abs(v - 1) for v in o) == 1]
        offs = [tuple(v - 1 for v in o) for o in offs]
    p = np.pad(m, 1)
    seen = np.zeros_like(p)
    q = deque([tuple([0] * nd)])
    seen[q[0]] = True
    while q:
        c = q.popleft()
        for o in offs:
            n = tuple(a + b for a, b in zip(c, o))
            if all(0 <= v < s for v, s in zip(n, p.shape)) and not p[n] and not seen[n]:
                seen[n] = True
                q.append(n)
    return (~p & ~seen)[(slice(1, -1),) * nd]


def _zhang_suen(m):
    m = np.pad(m.astype(np.uint8), 1)
    nb = ((-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1))
    while True:
        changed = False
        for sub in (0, 1):
            dele = []
            for y, x in np.argwhere(m):
                p = [int(m[y + a, x + b]) for a, b in nb]
                B = sum(p)
                A = sum(1 for k in range(8) if p[k] == 0 and p[(k + 1) % 8] == 1)
                P2, _, P4, _, P6, _, P8, _ = p
                if 2 <= B <= 6 and A == 1:
                    if sub == 0 and P2 * P4 * P6 == 0 and P4 * P6 * P8 == 0:
                        dele.append((y, x))
                    if sub == 1 and P2 * P4 * P8 == 0 and P2 * P6 * P8 == 0:
                        dele.append((y, x))
            for y, x in dele:
                m[y, x] = 0
            changed |= bool(dele)
        if not changed:
            return m[1:-1, 1:-1].astype(bool)


def _place(*parts):
    """One region from ``(region, (dr, dc))`` parts, built from rows (set operations on
    rows this far apart would need a row table past ``MAX_ROWS``)."""
    rows = np.concatenate([P.rows()[:, 0] + d[0] for P, d in parts])
    s = np.concatenate([P.starts + d[1] for P, d in parts])
    e = np.concatenate([P.ends + d[1] for P, d in parts])
    return RunSet.from_rows(rows, s, e)


def _dense(Z, shape):
    if R.is_family(Z):
        Z = R.union_all(Z)
    return Z.to_dense(box=tuple((0, s) for s in shape))


@pytest.mark.parametrize("i", range(len(MASKS)))
@pytest.mark.parametrize("conn", [4, 8])
def test_holes_and_fill_up_with_empty_bands(i, conn):
    m = MASKS[i]
    X = RunSet.from_dense(m)
    h = _holes_dense(m, conn)
    assert np.array_equal(_dense(R.holes(X, conn), m.shape), h)
    assert np.array_equal(_dense(R.fill_up(X, conn), m.shape), m | h)


@pytest.mark.parametrize("i", range(len(MASKS)))
def test_skeleton_with_empty_bands(i):
    m = MASKS[i]
    S = R.skeleton(RunSet.from_dense(m))
    assert np.array_equal(_dense(S, m.shape), _zhang_suen(m))


def test_three_d_holes_with_empty_planes():
    cube = np.ones((3, 3, 3), bool)
    cube[1, 1, 1] = False
    v = np.zeros((11, 9, 3), bool)
    v[0:3, 0:3] = cube
    v[8:11, 6:9] = cube                    # apart along both leading axes
    X = RunSet.from_dense(v)
    assert np.array_equal(_dense(R.holes(X), v.shape), _holes_dense(v, 26))
    assert R.count(R.holes(X)) == 2


def test_rows_at_the_ends_of_int32():
    X = RunSet.from_rows([-BIG, BIG - 1], [0, 0], [3, 3])
    assert R.count(R.holes(X)) == 0
    assert R.fill_up(X).equals(X)
    assert R.skeleton(X).equals(X)
    ring = RunSet.from_dense(np.array([[1, 1, 1], [1, 0, 1], [1, 1, 1]], bool)).with_extent(None)
    far = _place((ring, (-BIG, 0)), (ring, (BIG - 3, 5)))
    H = R.holes(far)
    assert R.count(H) == 2
    rows = sorted(int(R.only(R.select(H, [k])).rows()[0, 0]) for k in range(2))
    assert rows == [-BIG + 1, BIG - 2]
    assert R.area(R.fill_up(far)) == pytest.approx(18)
    sk = R.skeleton(far)
    s1 = R.skeleton(ring)
    assert sk.equals(_place((s1, (-BIG, 0)), (s1, (BIG - 3, 5))))
    assert R.holes(far.with_extent(((-BIG, BIG), (0.0, 8.0)))).extent == \
        ((-BIG, BIG), (0.0, 8.0))


def _parts(Z):
    if R.is_family(Z):
        return [_parts(R.only(R.select(Z, [k]))) for k in range(R.count(Z))]
    return (Z.rows().tolist(), Z.starts.tolist(), Z.ends.tolist())


def test_far_rows_take_the_numpy_path_with_the_same_result():
    # Past MAX_ROWS rows the C engines would need a dense row table; "auto" takes the
    # NumPy path instead, so the result does not depend on whether C is present.
    X = RunSet.from_rows([-BIG, -BIG + 1, BIG - 1], [0, 1.5, 0], [3, 4, 3])
    Y = RunSet.from_rows([-BIG + 1, 5, BIG - 2], [2, 0, 1], [6, 2, 2])
    for f in (lambda n: R.dilate(X, R.box((1, 1)), native=n),
              lambda n: R.erode(R.dilate(X, R.box((1, 1)), native=n), R.box((1, 1)),
                                native=n),
              lambda n: R.connection(X, native=n),
              lambda n: R.union(X, Y, native=n), lambda n: R.intersection(X, Y, native=n),
              lambda n: R.difference(X, Y, native=n),
              lambda n: R.symmetric_difference(X, Y, native=n)):
        assert _parts(f("auto")) == _parts(f("off"))
    assert _parts(R.dilate(X, R.box((1, 1)))) == (
        [[-BIG - 1], [-BIG], [-BIG + 1], [-BIG + 2], [BIG - 2], [BIG - 1], [BIG]],
        [-1.0, -1.0, -1.0, 0.5, -1.0, -1.0, -1.0], [4.0, 5.0, 5.0, 5.0, 4.0, 4.0, 4.0])
    assert R.count(R.connection(X)) == 2
    assert R.euler_number(X) == 2
    assert R.boundary(X).equals(X)
    assert len(R.contours(X)) == 2


@pytest.mark.skipif(not _native.available(), reason="native layer unavailable")
def test_native_on_names_the_limit():
    # set operations, dilation and unbounded erosion walk only the occupied rows (see
    # test_realrun_sparse_rows); erosion in an extent still reads the extent's rows
    X = RunSet.from_rows([-BIG, BIG - 1], [0, 0], [3, 3])
    with pytest.raises(MemoryError, match="MAX_ROWS"):
        R.erode(X.with_extent(((-BIG, BIG), (0.0, 5.0))), R.box((1, 1)), native="on")


def test_row_tables_past_the_limit_are_refused(monkeypatch):
    X = RunSet.from_rows([-BIG, BIG - 1], [0, 0], [3, 3])
    with pytest.raises(MemoryError, match="MAX_ROWS"):
        R.convex_fill(X)
    monkeypatch.setattr(K, "MAX_ROWS", 100)
    near = RunSet.from_rows([0, 99], [0, 0], [2, 2])
    assert len(R.convex_fill(near)) == 100
    with pytest.raises(MemoryError, match="MAX_ROWS"):
        R.convex_fill(RunSet.from_rows([0, 100], [0, 0], [2, 2]))
    a = RunSet.from_rows([0, 60], [0, 0], [1, 1])
    b = RunSet.from_rows([200, 260], [0, 0], [1, 1])
    with pytest.raises(MemoryError, match="element boxes"):
        R.family_of(a, b)
