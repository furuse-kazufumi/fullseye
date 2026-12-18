"""Shadows, sections and extrusion on real runs (:mod:`realrun.nd`), and the 3-D
diameter."""

import itertools

import numpy as np
import pytest

import realrun as R
from realrun.runset import RunSet


def _rand(seed, shape, p=0.3):
    return np.random.default_rng(seed).random(shape) < p


@pytest.mark.parametrize("seed", range(5))
def test_project_and_slice_3d(seed):
    m = _rand(seed, (5, 6, 7))
    X = RunSet.from_dense(m)
    for a in range(3):
        P = R.project(X, a)
        assert P.ndim == 2
        assert np.array_equal(P.to_dense(), m.any(axis=a))
    for c in range(6):
        assert np.array_equal(R.slice_at(X, 1, c).to_dense(), m[:, c, :])
    for c in range(5):
        assert np.array_equal(R.slice_at(X, 0, c).to_dense(), m[c])
    for x in range(7):
        assert np.array_equal(R.slice_at(X, -1, x + 0.5).to_dense(), m[:, :, x])


def test_project_4d():
    m = _rand(9, (3, 4, 5, 6))
    X = RunSet.from_dense(m)
    for a in range(4):
        assert np.array_equal(R.project(X, a).to_dense(), m.any(axis=a))


def test_real_endpoints_kept():
    X = RunSet.from_rows([[0, 1], [2, 1], [2, 3]], [0.25, 1.5, 4.0], [1.25, 3.75, 4.5],
                         ndim=3)
    P = R.project(X, 0)
    assert np.allclose(P.starts, [0.25, 1.5, 4.0]) and np.allclose(P.ends, [1.25, 3.75, 4.5])
    S = R.slice_at(X, 0, 2)
    assert np.allclose(S.starts, [1.5, 4.0])
    # on the last axis a run counts when start <= x < end
    assert R.slice_at(X, 2, 1.25).area() == 0
    assert R.slice_at(X, 2, 1.24).area() == 1 and R.slice_at(X, 2, 0.25).area() == 1
    E = R.extrude(R.slice_at(X, 0, 2), -1, 2)
    assert E.ndim == 3 and np.isclose(E.area(), 3 * (2.25 + 0.5))
    assert np.allclose(E.starts, [1.5, 4.0] * 3)


def test_extrude_axes_and_extent():
    m = _rand(3, (4, 5))
    X = RunSet.from_dense(m)
    E = R.extrude(X, 2, 5)
    want = np.zeros((5, 4, 5), bool)
    want[2:5] = m
    assert np.array_equal(E.to_dense(box=((0, 5), (0, 4), (0, 5))), want)
    assert E.extent == ((2, 5), (0, 4), (0.0, 5.0))
    E1 = R.extrude(X, 0, 3, axis=1)
    assert np.array_equal(E1.to_dense(), np.repeat(m[:, None, :], 3, axis=1))
    assert R.project(E1, 1).equals(X)
    assert R.extrude(X, 1, 1).area() == 0
    m3 = _rand(4, (3, 4, 5))
    Y = RunSet.from_dense(m3)
    assert np.array_equal(R.extrude(Y, 0, 2, axis=2).to_dense(),
                          np.repeat(m3[:, :, None, :], 2, axis=2))


def test_family_and_errors():
    m = np.zeros((4, 5, 6), bool)
    m[0, 0, 0:2] = True
    m[3, 4, 3:6] = True
    F = R.connection(RunSet.from_dense(m))
    G = R.project(F, 0, family="each")
    assert R.count(G) == 2 and [R.area(g) for g in G] == [2, 3]
    assert R.project(F, 0, family="union").area() == 5
    with pytest.raises(TypeError):
        R.project(F, 0)
    X = RunSet.from_dense(m)
    with pytest.raises(ValueError):
        R.project(RunSet.from_dense(m[0]), 0)
    with pytest.raises(ValueError):
        R.project(X, 3)
    with pytest.raises(ValueError):
        R.slice_at(X, 0, 1.5)
    with pytest.raises(ValueError):
        R.extrude(X, 2, 1)
    with pytest.raises(ValueError):
        R.extrude(X, 0, 1, axis=3)
    assert R.project(RunSet.empty(3), 2).area() == 0


@pytest.mark.parametrize("seed", range(4))
def test_diameter_3d(seed):
    m = _rand(seed, (4, 5, 6), 0.15)
    X = RunSet.from_dense(m)
    pts = []
    for z, y, x in zip(*np.nonzero(m)):
        pts += list(itertools.product((z, z + 1), (y, y + 1), (x, x + 1)))
    P = np.array(pts, float)
    best = max(np.linalg.norm(a - b) for a in P for b in P[::7]) if len(P) else 0
    d = R.diameter(X)
    full = max(np.max(np.linalg.norm(P - p, axis=1)) for p in P)
    assert np.isclose(d["length"], full) and d["length"] >= best
    assert np.isclose(np.linalg.norm(d["p0"] - d["p1"]), full)
    F = R.connection(X)
    each = R.diameter(F, family="each")
    assert len(each) == R.count(F)
    assert np.isnan(R.diameter(RunSet.empty(3))["length"])
