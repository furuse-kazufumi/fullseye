"""Growing the elements of a family on real runs (:mod:`realrun.grow`)."""

import numpy as np
import pytest

import realrun as R
from realrun.runset import RunSet


def _box(shape):
    return tuple((0, s) for s in shape)


def _shifts(ndim, connectivity):
    offs = []
    for o in np.ndindex(*(3,) * ndim):
        o = tuple(v - 1 for v in o)
        if not any(o):
            continue
        if connectivity in (4, 2 * ndim) and sum(map(abs, o)) != 1:
            continue
        offs.append(o)
    return offs


def _ref(labels, allowed, iterations, connectivity):
    lab = labels.copy()
    blocked = lab > 0
    front = [lab == k for k in range(1, lab.max() + 1)]
    offs = _shifts(lab.ndim, connectivity)
    n = 0
    while iterations is None or n < iterations:
        hits = np.zeros(lab.shape, np.int64)
        reach = []
        for f in front:
            d = np.zeros_like(f)
            p = np.pad(f, 1)
            for o in offs:
                sl = tuple(slice(1 - v, 1 - v + s) for v, s in zip(o, f.shape))
                d |= p[sl]
            d &= allowed & ~blocked
            reach.append(d)
            hits += d
        if not hits.any():
            break
        reach = [d & (hits == 1) for d in reach]
        for k, d in enumerate(reach, 1):
            lab[d] = k
        blocked |= hits > 0
        front = reach
        n += 1
    return lab


def _seeds(seed, shape, k):
    rng = np.random.default_rng(seed)
    lab = np.zeros(shape, np.int64)
    for i in range(1, k + 1):
        c = tuple(rng.integers(0, s) for s in shape)
        lab[c] = i
        if rng.random() < 0.5:
            sl = tuple(slice(max(0, v - 1), v + 1) for v in c)
            lab[sl] = np.where(lab[sl] == 0, i, lab[sl])
    return lab


@pytest.mark.parametrize("seed", range(8))
@pytest.mark.parametrize("connectivity", [4, 8])
def test_against_brute_force_2d(seed, connectivity):
    shape = (23, 31)
    lab = _seeds(seed, shape, 5)
    rng = np.random.default_rng(100 + seed)
    allowed = rng.random(shape) < 0.85
    F = R.from_labels(lab, count=lab.max())
    M = RunSet.from_dense(allowed)
    for it in (0, 1, 3, None):
        G = R.expand_regions(F, M, it, connectivity)
        assert R.count(G) == R.count(F)
        assert np.array_equal(R.to_labels(G, box=_box(shape)), _ref(lab, allowed, it,
                                                               connectivity))


@pytest.mark.parametrize("seed", range(3))
def test_against_brute_force_3d(seed):
    shape = (7, 9, 11)
    lab = _seeds(seed, shape, 4)
    allowed = np.ones(shape, bool)
    allowed[3, 2:7, :] = False
    F = R.from_labels(lab, count=lab.max())
    for conn in (6, 26):
        G = R.expand_regions(F, RunSet.from_dense(allowed), None, conn)
        assert np.array_equal(R.to_labels(G, box=_box(shape)), _ref(lab, allowed, None, conn))


def test_extent_default_and_zones():
    m = np.zeros((10, 12), bool)
    m[2, 2] = m[7, 9] = True
    F = R.connection(RunSet.from_dense(m))
    Z = R.influence_zones(F)
    lab = R.to_labels(Z)
    assert np.array_equal(lab, _ref(R.to_labels(F, box=_box((10, 12))), np.ones((10, 12), bool),
                                    None, 4))
    assert (lab == 0).sum() == 10
    assert R.is_disjoint(Z)


def test_real_endpoints_and_no_extent():
    A = RunSet.from_rows([0], [0.25], [1.25], ndim=2)
    B = RunSet.from_rows([0], [6.25], [7.25], ndim=2)
    F = R.family_of(A, B)
    G = R.expand_regions(F, iterations=2, connectivity=8)
    assert np.isclose(R.area(G[0]), 25) and np.isclose(R.area(G[1]), 25)
    assert np.allclose(G[0].starts, -1.75) and np.allclose(G[0].ends, 3.25)
    H = R.expand_regions(F, iterations=3, connectivity=4)
    # the elements meet: the points reached by both at step 3 stay free
    assert R.is_disjoint(H)
    with pytest.raises(ValueError):
        R.expand_regions(F)


def test_points_outside_mask_and_errors():
    m = np.zeros((6, 8), bool)
    m[0, 0] = True
    F = R.connection(RunSet.from_dense(m))
    M = RunSet.from_dense(np.pad(np.ones((4, 6), bool), 1))
    G = R.expand_regions(F, M)
    d = G[0].to_dense(box=_box((6, 8)))
    assert d[0, 0] and d.sum() == 1          # the seed has no allowed neighbour
    with pytest.raises(TypeError):
        R.expand_regions(RunSet.from_dense(m))
    with pytest.raises(TypeError):
        R.expand_regions(F, F)
    with pytest.raises(ValueError):
        R.expand_regions(F, M, 1.5)
    with pytest.raises(ValueError):
        R.expand_regions(F, M, connectivity=6)
    assert R.count(R.expand_regions(R.RunFamily.empty(0, 2), M)) == 0


@pytest.mark.parametrize("native", ["auto", "off"])
@pytest.mark.parametrize("connectivity", [4, 8])
def test_long_corridors_against_brute_force(native, connectivity):
    """Fronts that run for many steps along walls and meet late (the step only checks
    the last two fronts and the shared points)."""
    shape = (41, 45)
    allowed = np.ones(shape, bool)
    allowed[4:37:4, 2:43] = False         # walls with gaps at alternating ends
    allowed[4:37:8, 2:5] = True
    allowed[8:37:8, 40:43] = True
    lab = np.zeros(shape, np.int64)
    lab[0, 0], lab[40, 44], lab[20, 22], lab[2, 30] = 1, 2, 3, 4
    F = R.from_labels(lab, count=4)
    M = RunSet.from_dense(allowed)
    for it in (5, 40, None):
        G = R.expand_regions(F, M, it, connectivity, native=native)
        assert np.array_equal(R.to_labels(G, box=_box(shape)),
                              _ref(lab, allowed, it, connectivity))
