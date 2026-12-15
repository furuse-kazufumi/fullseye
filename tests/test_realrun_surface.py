"""Iso-surface area, enclosed volume and sphericity of 3-D real-run regions."""
import math
from collections import Counter

import numpy as np
import pytest

import realrun as R
from realrun import RunSet
from realrun import surface as S


def _box(a, b, c, x0=0.0):
    rows = np.array([[i, j] for i in range(a) for j in range(b)])
    return RunSet.from_rows(rows, [x0] * len(rows), [x0 + c] * len(rows), ndim=3)


def _rand(rng, n=60, real=False):
    rows = rng.integers(0, 6, (n, 2))
    s = rng.integers(0, 12, n).astype(float)
    e = s + rng.integers(1, 6, n)
    if real:
        s = s + rng.integers(0, 256, n) / 256.0
        e = e + rng.integers(0, 256, n) / 256.0
    return RunSet.from_rows(rows, s, e, ndim=3)


def test_single_voxel_is_an_octahedron():
    X = _box(1, 1, 1)
    assert R.surface_area(X) == pytest.approx(math.sqrt(3))
    assert R.mesh_volume(X) == pytest.approx(1 / 6)
    assert R.sphericity(X) == pytest.approx(math.pi ** (1 / 3) / math.sqrt(3))


@pytest.mark.parametrize("a, b, c", [(1, 1, 4), (2, 3, 4), (5, 5, 5), (7, 2, 9)])
def test_box_closed_form(a, b, c):
    X = _box(a, b, c, x0=3.0)
    p, q, r = a - 1, b - 1, c - 1
    A = 2 * (p * q + q * r + p * r) + 2 * math.sqrt(2) * (p + q + r) + math.sqrt(3)
    V = p * q * r + (p * q + q * r + p * r) + (p + q + r) / 2 + 1 / 6
    assert R.surface_area(X) == pytest.approx(A, rel=1e-12)
    assert R.mesh_volume(X) == pytest.approx(V, rel=1e-12)


@pytest.mark.parametrize("seed", range(20))
def test_surface_is_closed_and_outward(seed):
    rng = np.random.default_rng(seed)
    X = _rand(rng, real=bool(seed % 2))
    T = S.iso_surface(X)
    key = np.round(T * 2 ** 20).astype(np.int64)
    edges = Counter()
    for t in key:
        for i in range(3):
            a, b = tuple(t[i]), tuple(t[(i + 1) % 3])
            edges[(a, b)] += 1
    for (a, b), n in edges.items():
        assert n == edges[(b, a)]
    assert R.mesh_volume(X) > 0
    assert R.sphericity(X) <= 1.0


@pytest.mark.parametrize("seed", range(10))
def test_axis_symmetry_on_pixel_boundaries(seed):
    rng = np.random.default_rng(100 + seed)
    X = _rand(rng)
    D = X.to_dense(((0, 6), (0, 6), (0, 20)), rule="center")
    A = R.surface_area(X)
    V = R.mesh_volume(X)
    for perm in [(2, 1, 0), (0, 2, 1), (1, 0, 2)]:
        for flip in [(), (0,), (1, 2)]:
            E = np.transpose(D, perm)
            if flip:
                E = np.flip(E, flip)
            Y = RunSet.from_dense(E.copy(), extent=False)
            assert R.surface_area(Y) == pytest.approx(A, rel=1e-12)
            assert R.mesh_volume(Y) == pytest.approx(V, rel=1e-12)


def test_real_endpoints_are_hit_exactly():
    X = RunSet.from_rows(np.array([[0, 0]]), [77 / 256], [5.75], ndim=3)
    T = S.iso_surface(X)
    assert T[..., 2].min() == pytest.approx(77 / 256)
    assert T[..., 2].max() == pytest.approx(5.75)
    # a whole-pixel shift moves the surface rigidly
    Y = R.translate(X, (3, -2, 1.0))
    assert R.surface_area(Y) == pytest.approx(R.surface_area(X), rel=1e-12)


def _ball(r):
    rows, s, e = [], [], []
    n = int(math.ceil(r)) + 1
    for i in range(-n, n):
        for j in range(-n, n):
            d = r * r - (i + 0.5) ** 2 - (j + 0.5) ** 2
            if d > 0:
                rows.append((i, j))
                s.append(-math.sqrt(d))
                e.append(math.sqrt(d))
    return RunSet.from_rows(np.array(rows), s, e, ndim=3)


@pytest.mark.parametrize("r", [10, 20])
def test_ball_area_and_volume(r):
    X = _ball(r)
    A = R.surface_area(X) / (4 * math.pi * r * r)
    V = R.mesh_volume(X) / (4 / 3 * math.pi * r ** 3)
    assert 1.04 < A < 1.08          # the known excess of a 0.5 iso-surface of samples
    assert abs(V - 1) < 2e-3
    assert 0.93 < R.sphericity(X) < 0.96


def test_empty_family_and_errors():
    E = RunSet.empty(3)
    assert R.surface_area(E) == 0.0
    assert math.isnan(R.sphericity(E))
    a, b = _box(1, 1, 1), _box(2, 2, 2, x0=5.0)
    F = R.RunFamily.from_runsets([a, b], ndim=3)
    with pytest.raises(TypeError, match="family"):
        R.surface_area(F)
    got = R.surface_area(F, family="each")
    assert got == pytest.approx([R.surface_area(a), R.surface_area(b)])
    with pytest.raises(ValueError, match="3-D"):
        R.sphericity(RunSet.from_rows([0], [0.0], [1.0], ndim=2))


def _crofton_box(a, b, c):
    """Closed form of the 13-direction Crofton estimate on an axis-aligned box."""
    tot = 0.0
    for v in S._CROFTON_DIRS:
        k = sum(map(abs, v))
        keep = (a - abs(v[0])) * (b - abs(v[1])) * (c - abs(v[2]))
        tot += S._CROFTON_W[k - 1] * 2 * (a * b * c - keep) / math.sqrt(k)
    return 2 * tot


@pytest.mark.parametrize("a, b, c", [(1, 1, 1), (2, 3, 4), (7, 2, 9), (20, 20, 20)])
def test_crofton_box_closed_form(a, b, c):
    assert R.surface_area_crofton(_box(a, b, c, x0=1.5)) == pytest.approx(_crofton_box(a, b, c))


def test_crofton_weights_average_planes_exactly():
    assert sum(S._CROFTON_W[sum(map(abs, v)) - 1] for v in S._CROFTON_DIRS) == pytest.approx(1)
    rng = np.random.default_rng(0)
    N = rng.normal(size=(20000, 3))
    N /= np.linalg.norm(N, axis=1)[:, None]
    est = 0.0
    for v in S._CROFTON_DIRS:
        k = sum(map(abs, v))
        est = est + 2 * S._CROFTON_W[k - 1] * np.abs(N @ np.array(v, float)) / math.sqrt(k)
    assert est.mean() == pytest.approx(1, abs=5e-3)
    assert est.min() > 0.92 and est.max() < 1.03


def _ball_runs(r, c):
    L = int(2 * r + 4)
    rows, s, e = [], [], []
    for i in range(L):
        for j in range(L):
            h = r * r - (i + .5 - c[0]) ** 2 - (j + .5 - c[1]) ** 2
            if h > 0:
                t = math.sqrt(h)
                rows.append((i, j))
                s.append(round((c[2] - t) * 256) / 256)
                e.append(round((c[2] + t) * 256) / 256)
    return RunSet.from_rows(np.array(rows), s, e, ndim=3)


@pytest.mark.parametrize("r, tol", [(10, 1e-2), (20, 2e-3), (30, 1e-3)])
def test_crofton_ball_converges(r, tol):
    X = _ball_runs(r, (r + 2.3, r + 1.9, r + 2.1))
    assert R.surface_area_crofton(X) / (4 * math.pi * r * r) == pytest.approx(1, abs=tol)
    assert R.sphericity_crofton(X) == pytest.approx(1, abs=2 * tol)


def test_crofton_is_rigid_under_lattice_moves_and_reproducible():
    rng = np.random.default_rng(5)
    X = _rand(rng, real=True)
    a = R.surface_area_crofton(X)
    assert R.surface_area_crofton(X) == a
    assert R.surface_area_crofton(R.translate(X, (3, -2, 5.0))) == pytest.approx(a, rel=1e-12)
    assert R.surface_area_crofton(R.mirror(X, 2)) == pytest.approx(a, rel=1e-12)


def test_crofton_family_empty_and_refusals():
    X = _box(2, 2, 3)
    F = R.family_of(X, R.translate(X, (5, 0, 0.0)))
    assert R.surface_area_crofton(F, family="each") == pytest.approx([_crofton_box(2, 2, 3)] * 2)
    with pytest.raises(TypeError):
        R.surface_area_crofton(F)
    assert R.surface_area_crofton(RunSet.empty(3)) == 0
    assert math.isnan(R.sphericity_crofton(RunSet.empty(3)))
    with pytest.raises(ValueError):
        R.surface_area_crofton(RunSet.empty(2))
