# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""3-D Euler number (26 and 6) and the exact 3-D convex hull of real-run regions."""
import itertools

import numpy as np
import pytest

import realrun as R
from realrun.family import RunFamily
from realrun.hull import convex_hull3, convexity, hull_volume
from realrun.region import _euler_cells
from realrun.runset import RunSet


def _brute_euler(v, closed):
    """26: V - E + F - C of the closed cubical complex (a cell is in when any voxel around
    it is set).  6: the dual count, voxels - shared faces + full 2x2 squares - full 2x2x2
    blocks (a cell is in when all voxels around it are set, signed by those voxels)."""
    p = np.pad(v, 1)
    tot = 0
    for dims in itertools.product((0, 1), repeat=3):      # 1 = the cell is open on that axis
        sl = []
        for d in dims:
            sl.append([0] if d else [0, 1])
        acc = None
        for sh in itertools.product(*sl):
            w = p[tuple(slice(s, s + p.shape[a] - 1) for a, s in enumerate(sh))]
            acc = w if acc is None else ((acc | w) if closed else (acc & w))
        tot += (-1) ** (sum(dims) if closed else 3 - sum(dims)) * int(acc.sum())
    return tot


def _runs_to_dense(rows, s, e, shape, upp):
    out = np.zeros(shape[:2] + (shape[2] * upp,), bool)
    for (a, b), x0, x1 in zip(rows, s, e):
        out[a, b, int(round(x0 * upp)):int(round(x1 * upp))] = True
    return out


@pytest.mark.parametrize("seed", range(8))
def test_euler_matches_the_voxel_complex(seed):
    rng = np.random.default_rng(seed)
    v = rng.random((6, 7, 8)) < [0.3, 0.5, 0.7][seed % 3]
    X = RunSet.from_dense(v)
    assert R.euler_number(X) == _brute_euler(v, True)
    assert R.euler_number(X, 26) == _brute_euler(v, True)
    assert R.euler_number(X, 6) == _brute_euler(v, False)


@pytest.mark.parametrize("seed", range(6))
def test_euler_on_quarter_pixel_endpoints(seed):
    rng = np.random.default_rng(100 + seed)
    rows, s, e = [], [], []
    for a in range(5):
        for b in range(5):
            x = 0.0
            while True:
                x += rng.integers(1, 6) / 4
                w = rng.integers(1, 7) / 4
                if x + w > 6 or rng.random() < 0.2:
                    break
                rows.append((a, b))
                s.append(x)
                e.append(x + w)
                x += w
    X = RunSet.from_rows(np.array(rows), s, e, quantum=0.25)
    d = _runs_to_dense(X.rows(), X.ustarts * 0.25, X.uends * 0.25, (5, 5, 7), 4)
    assert R.euler_number(X) == _brute_euler(d, True)
    assert R.euler_number(X, 6) == _brute_euler(d, False)


def test_known_shapes():
    v = np.zeros((7, 7, 7), bool)
    v[1:6, 1:6, 1:6] = True
    assert R.euler_number(RunSet.from_dense(v)) == 1
    v[3, 3, 3] = False                                   # a cavity
    assert R.euler_number(RunSet.from_dense(v)) == 2
    t = np.zeros((7, 7, 7), bool)
    t[1:6, 1:6, 3] = True
    t[2:5, 2:5, 3] = False                               # a ring: one tunnel
    assert R.euler_number(RunSet.from_dense(t)) == 0
    d = np.zeros((4, 4, 4), bool)
    d[1, 1, 1] = d[2, 2, 2] = True                       # corner contact
    assert R.euler_number(RunSet.from_dense(d), 26) == 1
    assert R.euler_number(RunSet.from_dense(d), 6) == 2
    assert R.euler_number(RunSet.from_dense(np.zeros((3, 3, 3), bool))) == 0


@pytest.mark.parametrize("seed", range(5))
def test_the_cell_count_agrees_with_the_2d_definition(seed):
    rng = np.random.default_rng(200 + seed)
    rows = np.repeat(np.arange(9), 3)
    s = np.sort(rng.integers(0, 40, rows.size).reshape(9, 3), axis=1).reshape(-1) / 4
    e = s + rng.integers(1, 5, rows.size) / 4
    X = RunSet.from_rows(rows, s, e, quantum=0.25)
    assert _euler_cells(X, True) == R.euler_number(X, 8)
    assert _euler_cells(X, False) == R.euler_number(X, 4)


def test_euler_refusals():
    X = RunSet.from_dense(np.ones((2, 2, 2), bool))
    with pytest.raises(ValueError, match="26 or 6"):
        R.euler_number(X, 18)
    with pytest.raises(TypeError):
        R.euler_number(RunFamily.from_runsets([X], ndim=3))


def _corners(X):
    out = []
    q = X.quantum
    for (a, b), s, e in zip(X.rows(), X.ustarts * q, X.uends * q):
        for da, db, x in itertools.product((0, 1), (0, 1), (s, e)):
            out.append((a + da, b + db, x))
    return np.array(out)


@pytest.mark.parametrize("seed", range(6))
def test_hull_is_exact(seed):
    rng = np.random.default_rng(300 + seed)
    v = rng.random((6, 7, 8)) < 0.15
    v[rng.integers(0, 6), rng.integers(0, 7), :3] = True   # never flat
    X = RunSet.from_dense(v)
    V, F = convex_hull3(X)
    C = _corners(X)
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    n = np.cross(b - a, c - a)
    assert np.all(np.einsum("ij,kj->ik", n, C) - np.einsum("ij,ij->i", n, a)[:, None]
                  <= 1e-9)                               # every corner inside every face
    directions = rng.normal(size=(200, 3))
    assert directions.size
    for u in directions:
        assert np.isclose((V @ u).max(), (C @ u).max())  # same support: same hull
    ed = {}
    for f in F.tolist():
        for k in range(3):
            ed[(f[k], f[(k + 1) % 3])] = ed.get((f[k], f[(k + 1) % 3]), 0) + 1
    assert all(n == 1 and ed.get((j, i)) == 1 for (i, j), n in ed.items())
    assert len(V) - len(ed) // 2 + len(F) == 2
    assert hull_volume(X) > 0
    assert 0 < convexity(X) <= 1


def test_hull_of_boxes_and_fractions():
    v = np.zeros((6, 6, 6), bool)
    v[1:4, 2:5, 0:3] = True
    X = RunSet.from_dense(v)
    V, F = convex_hull3(X)
    assert len(V) == 8 and len(F) == 12
    assert hull_volume(X) == 27.0 and convexity(X) == 1.0
    Y = RunSet.from_rows(np.array([[0, 0], [1, 1]]), [0.25, 2.5], [1.75, 3.0], quantum=0.25)
    V, F = convex_hull3(Y)
    assert np.all(V[:, 2] * 4 == np.round(V[:, 2] * 4))
    assert set(map(tuple, V)) <= set(map(tuple, _corners(Y)))


def test_hull_family_empty_and_errors():
    v = np.zeros((6, 6, 6), bool)
    v[0:2, 0:2, 0:2] = True
    w = np.zeros((6, 6, 6), bool)
    w[3:6, 3:6, 3:6] = True
    fam = RunFamily.from_runsets([RunSet.from_dense(v), RunSet.from_dense(w)], ndim=3)
    assert [hull_volume(r) for r in fam] == hull_volume(fam, family="each") == [8.0, 27.0]
    assert convexity(fam, family="each") == [1.0, 1.0]
    V, F = convex_hull3(RunSet.from_dense(np.zeros((2, 2, 2), bool)))
    assert V.shape == (0, 3) and F.shape == (0, 3)
    with pytest.raises(ValueError, match="3-D"):
        convex_hull3(RunSet.from_dense(np.ones((3, 3), bool)))
    with pytest.raises(TypeError):
        hull_volume(fam)
