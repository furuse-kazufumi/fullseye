# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Thinning, thickening and Golay letters on real runs (realrun.thin) against the same
operations written on pixel masks: a hit-or-miss transform that ignores positions
outside the image, applied letter rotation by rotation."""
import numpy as np
import pytest

import realrun as R
from realrun import thin as T
from realrun.runset import RunSet

_RING = ((0, 0), (0, 1), (0, 2), (1, 2), (2, 2), (2, 1), (2, 0), (1, 0))
_ROWS = {"l": ("000", ".1.", "111"), "e": ("...", "010", "000"), "i": ("000", "010", "000")}


def _grid(letter, k):
    g = [list(r) for r in _ROWS[letter]]
    vals = [g[a][b] for a, b in _RING]
    vals = vals[-k:] + vals[:-k] if k else vals
    for (a, b), v in zip(_RING, vals):
        g[a][b] = v
    return g


def _hmt(m, g):
    """Dense hit-or-miss, positions outside the image ignored."""
    H, W = m.shape
    out = np.zeros_like(m)
    for y in range(H):
        for x in range(W):
            ok = True
            for a in range(3):
                for b in range(3):
                    c = g[a][b]
                    yy, xx = y + a - 1, x + b - 1
                    if c == "." or not (0 <= yy < H and 0 <= xx < W):
                        continue
                    if (c == "1") != bool(m[yy, xx]):
                        ok = False
            out[y, x] = ok
    return out


def _dense_pass(m, letter, thick=False):
    n = 8 if letter != "i" else 1
    for k in range(n):
        g = _grid(letter, k)
        if thick:
            g = [["0" if c == "1" else "1" if c == "0" else "." for c in row] for row in g]
            m = m | _hmt(m, g)
        else:
            m = m & ~_hmt(m, g)
    return m


def _dense_seq(m, letter, thick=False, iterations=None):
    k = 0
    while iterations is None or k < iterations:
        n = _dense_pass(m, letter, thick)
        k += 1
        if np.array_equal(n, m):
            break
        m = n
    return m


def _masks():
    rng = np.random.default_rng(5)
    out = []
    for i in range(24):
        h, w = int(rng.integers(3, 13)), int(rng.integers(3, 13))
        if i % 3 == 0:
            m = np.zeros((h, w), bool)
            m[1:h - 1, 1:w - 1] = True
            m[rng.random((h, w)) < 0.15] = False
        else:
            m = rng.random((h, w)) < 0.55
        out.append(m)
    return out


MASKS = _masks()


def test_elements_rotate_the_ring():
    hit, miss = T.golay_elements("l", 0)
    assert np.array_equal(hit.footprint()[0], [[0, 0, 0], [0, 1, 0], [1, 1, 1]])
    assert np.array_equal(miss.footprint()[0], [[1, 1, 1], [0, 0, 0], [0, 0, 0]])
    hit, miss = T.golay_elements("l", 1)
    assert np.array_equal(hit.footprint()[0], [[0, 0, 0], [1, 1, 0], [1, 1, 0]])
    assert np.array_equal(miss.footprint()[0], [[0, 1, 1], [0, 0, 1], [0, 0, 0]])
    assert T.GOLAY_LETTERS == ("e", "i", "l")


@pytest.mark.parametrize("i", range(len(MASKS)))
@pytest.mark.parametrize("letter", ["l", "e", "i"])
def test_passes_match_pixel_masks(i, letter):
    m = MASKS[i]
    X = RunSet.from_dense(m)
    assert np.array_equal(T.thinning_golay(X, letter).to_dense(), _dense_pass(m, letter))
    assert np.array_equal(T.thickening_golay(X, letter).to_dense(),
                          _dense_pass(m, letter, True))
    r = 3 if letter != "i" else 0
    exp = m & ~_hmt(m, _grid(letter, r))
    assert np.array_equal(T.thinning_golay(X, letter, r).to_dense(), exp)


@pytest.mark.parametrize("i", range(len(MASKS)))
def test_sequences_match_pixel_masks(i):
    m = MASKS[i]
    X = RunSet.from_dense(m)
    assert np.array_equal(T.thinning_seq(X, "l").to_dense(), _dense_seq(m, "l"))
    assert np.array_equal(T.thinning_seq(X, "e", 2).to_dense(), _dense_seq(m, "e", False, 2))
    assert np.array_equal(T.thickening_seq(X, "l", 2).to_dense(),
                          _dense_seq(m, "l", True, 2))
    assert T.thinning_seq(X, "l", 0).equals(X)


def test_skeleton_of_a_bar_is_a_line():
    m = np.zeros((9, 20), bool)
    m[2:7, 2:18] = True
    S = T.thinning_seq(RunSet.from_dense(m), "l")
    d = S.to_dense()
    assert d[4, 4:16].all() and d.sum() <= 30     # the line and short corner spurs
    assert R.is_connected(S)
    assert T.thinning_seq(S, "l").equals(S)


def test_generic_pair_and_family():
    m = MASKS[1]
    X = RunSet.from_dense(m)
    hit, miss = T.golay_elements("e", 2)
    assert T.thinning(X, hit, miss).equals(R.difference(X, R.hit_or_miss(X, hit, miss)))
    assert T.thickening(X, miss, hit).equals(R.union(X, R.hit_or_miss(X, miss, hit)))
    F = R.connection(X)
    assert len(F) > 0
    each = T.thinning_seq(F, "l", family="each")
    assert each.count() == F.count()
    for a, b in zip(each, F):
        assert a.equals(T.thinning_seq(b, "l"))
    assert T.thinning_golay(F, "l", family="union").equals(T.thinning_golay(X, "l"))
    with pytest.raises(Exception):
        T.thinning_golay(F)


def test_refusals():
    X = RunSet.from_dense(np.ones((3, 3), bool))
    with pytest.raises(ValueError, match="letter"):
        T.golay_elements("q")
    with pytest.raises(ValueError, match="rotations"):
        T.golay_elements("i", 1)
    with pytest.raises(ValueError, match="rotation"):
        T.thinning_golay(X, "l", "some")
    with pytest.raises(ValueError, match="iterations"):
        T.thinning_seq(X, "l", -1)
    with pytest.raises(ValueError, match="2-D"):
        T.thinning_golay(RunSet.from_dense(np.ones((2, 2, 2), bool)))
    with pytest.raises(ValueError, match="extent"):
        T.thinning_golay(RunSet.from_rows([0], [0], [3]))
    with pytest.raises(TypeError):
        T.thinning_golay(np.ones((2, 2)))


def _zhang_suen(m):
    """Zhang and Suen (1984) on a mask padded with background."""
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


@pytest.mark.parametrize("i", range(len(MASKS)))
def test_skeleton_matches_zhang_suen(i):
    m = MASKS[i]
    X = RunSet.from_dense(m)
    S = T.skeleton(X)
    assert np.array_equal(S.to_dense(), _zhang_suen(m))
    assert S.extent == X.extent
    assert T.skeleton(S).equals(S)


def test_skeleton_shapes_and_family():
    yy, xx = np.mgrid[:41, :41]
    disc = ((yy - 20) ** 2 + (xx - 20) ** 2) <= 15 ** 2
    S = T.skeleton(RunSet.from_dense(disc))
    assert np.array_equal(S.to_dense(), _zhang_suen(disc))
    assert S.area() <= 4 and S.to_dense()[19:22, 19:22].any()
    bar = np.zeros((9, 30), bool)
    bar[2:7, 1:29] = True
    B = T.skeleton(RunSet.from_dense(bar))
    assert R.is_connected(B) and B.to_dense()[4, 5:25].all()
    F = R.connection(RunSet.from_dense(MASKS[2]))
    assert len(F) > 0
    each = T.skeleton(F, family="each")
    assert each.count() == F.count()
    for a, b in zip(each, F):
        assert a.equals(T.skeleton(b))
    assert T.skeleton(RunSet.from_dense(bar), max_iterations=0).equals(RunSet.from_dense(bar))
    real = RunSet.from_rows([0, 1, 2], [0.25, 0.25, 0.25], [6.5, 6.5, 6.5],
                            extent=((0, 3), (0, 8)))
    assert R.is_connected(T.skeleton(real))
    with pytest.raises(ValueError, match="max_iterations"):
        T.skeleton(RunSet.from_dense(bar), max_iterations=-1)
    with pytest.raises(Exception):
        T.skeleton(F)
