# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Outlines of 2-D real-run regions (realrun.contour): the contours fill back to the
region by their winding number, their signed areas add up to the area, their length is
the staircase boundary measure, and the number of outer and hole contours matches the
connected components of the region and of its complement."""
from fractions import Fraction as Fr

import numpy as np
import pytest

import realrun as R
from realrun import contour as CT
from realrun.region import boundary_measure
from realrun.runset import RunSet


def _regions():
    rng = np.random.default_rng(11)
    out = []
    while len(out) < 120:
        h, w = int(rng.integers(1, 10)), int(rng.integers(1, 12))
        if len(out) % 2:
            m = rng.random((h, w)) < 0.45
            m.flat[int(rng.integers(m.size))] = True
            out.append(RunSet.from_dense(m))
        else:
            n = int(rng.integers(1, 12))
            rows = rng.integers(0, h, n)
            s = np.round(rng.random(n) * w * 4) / 4      # some ends meet exactly
            X = RunSet.from_rows(rows, s, s + np.ceil(rng.random(n) * 12) / 4,
                                 quantum=2 ** -4)
            if len(X):
                out.append(X)
    return out


REGIONS = _regions()


def _fill(polys, q):
    """Region of the contours by winding number, row band by row band."""
    edges = []
    for P in polys:
        for k in range(len(P)):
            (y0, x0), (y1, x1) = P[k], P[(k + 1) % len(P)]
            if x0 == x1 and y0 != y1:
                edges.append((int(min(y0, y1)), int(max(y0, y1)), x0, 1 if y1 > y0 else -1))
            else:
                assert y0 == y1, "contour edges must be axis-parallel"
    rows, st, en = [], [], []
    if not edges:
        return rows, st, en
    for r in range(min(e[0] for e in edges), max(e[1] for e in edges)):
        cr = sorted((x, s) for a, b, x, s in edges if a <= r < b)
        wnd, open_at = 0, None
        for x, s in cr:
            before = wnd
            wnd -= s                      # a downward edge is a left end: enter
            if before <= 0 < wnd:
                open_at = x
            elif wnd <= 0 < before:
                rows.append(r)
                st.append(open_at)
                en.append(x)
        assert wnd == 0
    return rows, st, en


def _count(F):
    return F.count()


def _complement_in_box(X):
    """The complement of ``X`` inside its bounding box grown by one row and one pixel."""
    rr = X.rows()[:, 0]
    lo, hi = int(rr.min()) - 1, int(rr.max()) + 2
    x0 = float(np.floor(X.starts.min())) - 1
    x1 = float(np.ceil(X.ends.max())) + 1
    box = RunSet.full(((lo, hi), (x0, x1)), quantum=X.quantum)
    return R.difference(box, X.with_extent(((lo, hi), (x0, x1))))


@pytest.mark.parametrize("i", range(len(REGIONS)))
def test_fill_area_length_and_counts(i):
    X = REGIONS[i]
    q = Fr(X.quantum)
    for conn in (8, 4):
        polys = CT.contours(X, connectivity=conn)
        for P in polys:
            assert P.shape[1] == 2 and len(P) >= 4 and len(P) % 2 == 0
            d = np.roll(P, -1, axis=0) - P
            assert np.all((d[:, 0] == 0) != (d[:, 1] == 0))   # axis-parallel, non-zero
            turn = (d[:, 0] == 0) != (np.roll(d, 1, axis=0)[:, 0] == 0)
            assert np.all(turn)                               # only corners are listed
            assert np.all(np.mod(P[:, 0], 1) == 0)
            assert all((Fr(float(v)) / q).denominator == 1 for v in P[:, 1])
        rows, st, en = _fill(polys, q)
        back = RunSet.from_rows(rows, st, en, quantum=X.quantum) if rows else \
            RunSet.empty(2, quantum=X.quantum)
        assert back.with_extent(None).equals(X.with_extent(None))
        exact = sum(Fr(float(P[k, 1])) * Fr(float(P[(k + 1) % len(P), 0]))
                    - Fr(float(P[(k + 1) % len(P), 1])) * Fr(float(P[k, 0]))
                    for P in polys for k in range(len(P))) / 2
        assert exact == Fr(X.area())
        assert polys
        for P in polys:
            assert np.sign(CT.polygon_area(P)) != 0
        assert sum(CT.contour_length(P) for P in polys) == pytest.approx(boundary_measure(X))
        outer = [P for P in polys if CT.polygon_area(P) > 0]
        hole = [P for P in polys if CT.polygon_area(P) < 0]
        assert len(outer) == _count(R.connection(X, conn))
        other = 4 if conn == 8 else 8
        assert len(hole) == _count(R.connection(_complement_in_box(X), other)) - 1
        assert [P.tolist() for P in CT.contours(X, holes=False, connectivity=conn)] == \
            [P.tolist() for P in outer]
        firsts = [tuple(P[0]) for P in polys]
        assert firsts == sorted(firsts)
        for P in polys:
            assert tuple(P[0]) == min(map(tuple, P.tolist()))


def test_square_with_hole_and_corner_touch():
    m = np.zeros((6, 7), bool)
    m[1:5, 1:6] = True
    m[2:4, 2:4] = False
    m[5, 6] = True
    X = RunSet.from_dense(m)
    c8 = CT.contours(X)
    assert [P.tolist() for P in c8] == [
        [[1, 1], [1, 6], [5, 6], [5, 7], [6, 7], [6, 6], [5, 6], [5, 1]],
        [[2, 2], [4, 2], [4, 4], [2, 4]]]
    assert [CT.polygon_area(P) for P in c8] == [21.0, -4.0]
    c4 = CT.contours(X, connectivity=4)
    assert [CT.polygon_area(P) for P in c4] == [20.0, -4.0, 1.0]
    assert CT.contour_length(c4[0], pitch=(2.0, 1.0)) == pytest.approx(2 * (5 + 8))


def test_real_endpoints():
    X = RunSet.from_rows([0, 1], [0.25, 0.5], [2.5, 3.0], quantum=2 ** -8)
    (P,) = CT.contours(X)
    assert P.tolist() == [[0, 0.25], [0, 2.5], [1, 2.5], [1, 3.0], [2, 3.0], [2, 0.5],
                          [1, 0.5], [1, 0.25]]
    # rows that meet only at a real endpoint are one part with 8, two with 4
    Y = RunSet.from_rows([0, 1], [0.0, 1.5], [1.5, 2.0])
    assert len(CT.contours(Y)) == 1 and len(CT.contours(Y, connectivity=4)) == 2


def test_family_extent_and_refusals():
    a = RunSet.from_rows([0], [0], [2], extent=((0, 1), (0, 2)))
    (P,) = CT.contours(a)
    assert P.tolist() == [[0, 0], [0, 2], [1, 2], [1, 0]]   # the extent plays no part
    F = R.family_of(a, RunSet.empty(2, extent=((0, 1), (0, 2))))
    each = CT.contours(F, family="each")
    assert len(each) == 2 and each[1] == []
    assert len(CT.contours(F, family="union")) == 1
    with pytest.raises(Exception):
        CT.contours(F)
    with pytest.raises(ValueError, match="2-D"):
        CT.contours(RunSet.from_dense(np.ones((2, 2, 2), bool)))
    with pytest.raises(ValueError, match="connectivity"):
        CT.contours(a, connectivity=6)
    with pytest.raises(TypeError):
        CT.contours(np.ones((2, 2)))
    assert CT.polygon_area(np.zeros((0, 2))) == 0.0
