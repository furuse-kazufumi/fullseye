# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Geodesic dilation, erosion and reconstruction (realrun.geodesic) against the same
loops on pixel masks (3 x 3 box or cross, positions outside the image ignored)."""
import numpy as np
import pytest

import realrun as R
from realrun import geodesic as G
from realrun import se as S
from realrun.runset import RunSet


def _shift_or(m, fp):
    H, W = m.shape
    out = np.zeros_like(m)
    for a, b in np.argwhere(fp):
        dy, dx = a - 1, b - 1
        src = m[max(0, -dy):H - max(0, dy), max(0, -dx):W - max(0, dx)]
        out[max(0, dy):H - max(0, -dy), max(0, dx):W - max(0, -dx)] |= src
    return out


def _erode(m, fp):
    H, W = m.shape
    out = m.copy() if fp[1, 1] else np.ones_like(m)
    for a, b in np.argwhere(fp):
        dy, dx = a - 1, b - 1
        sh = np.ones_like(m)                      # outside the image: ignored
        src = m[max(0, dy):H - max(0, -dy), max(0, dx):W - max(0, -dx)]
        sh[max(0, -dy):H - max(0, dy), max(0, -dx):W - max(0, dx)] = src
        out &= sh
    return out


BOX = np.ones((3, 3), bool)
CROSS = np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], bool)


def _cases():
    rng = np.random.default_rng(3)
    out = []
    for _ in range(30):
        h, w = int(rng.integers(2, 14)), int(rng.integers(2, 14))
        mask = rng.random((h, w)) < 0.6
        marker = rng.random((h, w)) < 0.08
        out.append((marker, mask))
    return out


CASES = _cases()


@pytest.mark.parametrize("i", range(len(CASES)))
def test_against_pixel_loops(i):
    mk, ms = CASES[i]
    A, M = RunSet.from_dense(mk), RunSet.from_dense(ms)
    for fp, se, conn in ((BOX, None, 8), (CROSS, S.cross((1, 1)), 4)):
        y = mk & ms
        for n in range(1, 4):
            y = _shift_or(y, fp) & ms
            assert np.array_equal(G.geodesic_dilate(A, M, se, n).to_dense(), y)
        while True:
            z = _shift_or(y, fp) & ms
            if np.array_equal(z, y):
                break
            y = z
        assert np.array_equal(G.geodesic_dilate(A, M, se, None).to_dense(), y)
        assert np.array_equal(G.reconstruct(A, M, conn).to_dense(), y)
        assert np.array_equal(G.reconstruct(A, M, se=se or S.box((1, 1))).to_dense(), y)
        e = mk | ms
        for n in range(1, 3):
            e = _erode(e, fp) | ms
            assert np.array_equal(G.geodesic_erode(A, M, se, n).to_dense(), e)


def test_real_runs_and_refusals():
    mask = RunSet.from_rows([0, 1, 1, 2], [0.25, 0.25, 3.0, 2.5], [2.0, 1.0, 5.5, 5.5],
                            extent=((0, 3), (0, 6)))
    marker = RunSet.from_rows([0], [0.5], [0.75], extent=((0, 3), (0, 6)))
    rec = G.reconstruct(marker, mask)
    comps = R.connection(mask)
    expect = [c for c in comps if len(R.intersection(c, marker))]
    assert rec.equals(R.union_all(R.family_of(*expect)))
    empty = G.reconstruct(RunSet.empty(2, extent=((0, 3), (0, 6))), mask)
    assert not len(empty) and empty.extent == mask.extent
    assert G.geodesic_dilate(marker, mask, iterations=0).equals(R.intersection(marker, mask))
    with pytest.raises(ValueError, match="iterations"):
        G.geodesic_dilate(marker, mask, iterations=-1)
    with pytest.raises(ValueError, match="connectivity"):
        G.reconstruct(marker, mask, 6)
    with pytest.raises(TypeError):
        G.reconstruct(R.family_of(marker), mask)
    with pytest.raises(ValueError, match="dimension"):
        G.reconstruct(marker, RunSet.from_dense(np.ones((2, 2, 2), bool)))
