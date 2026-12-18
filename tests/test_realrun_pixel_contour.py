# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The outer contour through border pixel centres (get_region_contour's form)."""
import numpy as np
import pytest

import realrun as R
from realrun.runset import RunSet


def _component(rng, h, w):
    """A random 8-connected pixel mask (the largest component of a noisy blob)."""
    m = rng.random((h, w)) < 0.55
    X = RunSet.from_dense(m).with_extent(None)
    F = R.connection(X, 8)
    areas = [R.area(R.only(R.select(F, [k]))) for k in range(R.count(F))]
    C = R.only(R.select(F, [int(np.argmax(areas))]))
    return C.to_dense(box=((0, h), (0, w)))


def _outer_border(m):
    """Pixels of the hole-filled mask with a 4-neighbour outside it."""
    h, w = m.shape
    f = R.fill_up(RunSet.from_dense(m).with_extent(None), 8).to_dense(box=((0, h), (0, w)))
    p = np.pad(f, 1)
    out = ~p[1:-1, 1:-1]
    nb = ~p[:-2, 1:-1] | ~p[2:, 1:-1] | ~p[1:-1, :-2] | ~p[1:-1, 2:]
    return f & nb & ~out


@pytest.mark.parametrize("seed", range(30))
def test_contour_runs_over_the_outer_border(seed):
    rng = np.random.default_rng(seed)
    m = _component(rng, 9 + seed % 5, 11 + seed % 7)
    r, c = R.pixel_contour(RunSet.from_dense(m))
    assert r[0] == r[-1] and c[0] == c[-1]
    top = np.flatnonzero(m.any(axis=1))[0]
    assert r[0] == top and c[0] == np.flatnonzero(m[top])[-1]
    st = np.abs(np.diff(r)) | np.abs(np.diff(c))
    assert np.all((np.abs(np.diff(r)) <= 1) & (np.abs(np.diff(c)) <= 1)) and np.all(st > 0)
    b = _outer_border(m)
    seen = np.zeros_like(m)
    seen[r, c] = True
    assert np.array_equal(seen, b)


def test_clockwise_and_single_pixels():
    m = np.zeros((4, 5), bool)
    m[1:3, 1:4] = True
    r, c = R.pixel_contour(RunSet.from_dense(m))
    assert list(zip(r.tolist(), c.tolist())) == [(1, 3), (2, 3), (2, 2), (2, 1), (1, 1),
                                                 (1, 2), (1, 3)]
    one = RunSet.from_rows([7], [4], [5])
    r, c = R.pixel_contour(one)
    assert r.tolist() == [7, 7] and c.tolist() == [4, 4]
    line = RunSet.from_rows([2], [3], [6])
    r, c = R.pixel_contour(line)
    assert list(zip(r.tolist(), c.tolist())) == [(2, 5), (2, 4), (2, 3), (2, 4), (2, 5)]


def test_holes_are_ignored_and_input_is_checked():
    m = np.ones((5, 5), bool)
    m[2, 2] = False
    r, _ = R.pixel_contour(RunSet.from_dense(m))
    assert len(r) == 17
    with pytest.raises(ValueError, match="one 8-connected"):
        R.pixel_contour(RunSet.from_rows([0, 3], [0, 0], [1, 1]))
    with pytest.raises(ValueError, match="pixel boundaries"):
        R.pixel_contour(RunSet.from_rows([0], [0.5], [3]))
    r, c = R.pixel_contour(RunSet.from_rows([], [], []))
    assert len(r) == 0 and len(c) == 0
    diag = RunSet.from_rows([0, 1], [0, 1], [1, 2])
    r, c = R.pixel_contour(diag)
    assert list(zip(r.tolist(), c.tolist())) == [(0, 0), (1, 1), (0, 0)]


def test_family_each():
    a = RunSet.from_rows([0, 1], [0, 0], [3, 3])
    b = RunSet.from_rows([5], [2], [4])
    out = R.pixel_contour(R.family_of(a, b), family="each")
    assert out[1][1].tolist() == [3, 2, 3]
