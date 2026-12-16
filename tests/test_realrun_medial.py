"""Medial axis and the split of touching blobs on real runs."""
import numpy as np
import pytest

import realrun as R
from realrun import RunSet


def _balls(shape, centres):
    g = np.indices(shape)
    m = np.zeros(shape, bool)
    for *c, r in centres:
        m |= sum((a - v) ** 2 for a, v in zip(g, c)) < r * r
    return m


def _rand_mask(rng, shape, p=0.6):
    m = rng.random(shape) < p
    for _ in range(2):  # close small gaps so that the shapes are blob-like
        m = m | (np.roll(m, 1, -1) & np.roll(m, -1, -1))
    return m


@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("border", ["ignore", "background"])
def test_reconstruct_is_exact_2d(seed, border):
    rng = np.random.default_rng(seed)
    m = _rand_mask(rng, (17, 23))
    m[0, 0] = False
    X = RunSet.from_dense(m)
    M, D2 = R.medial_axis(X, border=border, return_distance=True, squared=True)
    assert len(R.difference(M, X)) == 0
    assert np.array_equal(R.medial_axis_reconstruct(M, D2, squared=True).to_dense(), m)
    M1, D = R.medial_axis(X, border=border, return_distance=True)
    assert M1.equals(M)
    assert np.array_equal(R.medial_axis_reconstruct(M1, D).to_dense(), m)


@pytest.mark.parametrize("seed", range(3))
def test_reconstruct_is_exact_3d(seed):
    rng = np.random.default_rng(100 + seed)
    m = _rand_mask(rng, (6, 7, 9))
    m[0, 0, 0] = False
    X = RunSet.from_dense(m)
    M, D2 = R.medial_axis(X, return_distance=True, squared=True)
    assert np.array_equal(R.medial_axis_reconstruct(M, D2, squared=True).to_dense(), m)


def test_axis_is_needed_and_reproducible():
    m = _balls((40, 60), [(20, 18, 11), (20, 40, 14)])
    X = RunSet.from_dense(m)
    M, D2 = R.medial_axis(X, return_distance=True, squared=True)
    assert len(M) < X.area() / 20
    assert M.equals(R.medial_axis(X))
    # the centre of each disc is a ball that nothing else covers
    assert R.contains(M, (20, 18.5)) and R.contains(M, (20, 40.5))


def test_real_endpoints_are_read_at_centres():
    X = RunSet.from_rows(np.array([[r] for r in range(1, 6)]), [2.25] * 5, [9.75] * 5,
                         ndim=2, extent=((0, 7), (0, 12)))
    M, D2 = R.medial_axis(X, return_distance=True, squared=True)
    want = X.to_dense(((0, 7), (0, 12)), rule="center")
    got = R.medial_axis_reconstruct(M, D2, squared=True).to_dense(((0, 7), (0, 12)))
    assert np.array_equal(got, want)


def test_family_and_refusals():
    m = _balls((30, 50), [(15, 12, 8), (15, 36, 9)])
    F = R.connection(RunSet.from_dense(m))
    each = R.medial_axis(F, family="each")
    assert each.count() == 2
    assert R.medial_axis(F, family="union").equals(R.union(*list(each)))
    with pytest.raises(TypeError):
        R.medial_axis(F)
    with pytest.raises(ValueError):
        R.medial_axis(F, family="each", return_distance=True)
    full = RunSet.from_dense(np.ones((5, 6), bool))
    with pytest.raises(ValueError, match="outside"):
        R.medial_axis(full)
    assert len(R.medial_axis(full, border="background")) > 0


def _check_pieces(X, F):
    pieces = list(F)
    assert pieces
    for i, a in enumerate(pieces):
        assert len(R.difference(a, X)) == 0
        for b in pieces[i + 1:]:
            assert len(R.intersection(a, b)) == 0
    return pieces


def test_two_touching_discs_split_at_the_neck():
    m = _balls((50, 80), [(25, 25, 12), (25, 50, 15)])
    X = RunSet.from_dense(m)
    assert R.connection(X).count() == 1
    F = R.split_touching(X)
    a, b = _check_pieces(X, F)
    # the cut is near the neck: each piece keeps its own disc
    assert a.bbox()[-1][1] <= 40 and b.bbox()[-1][0] >= 34
    assert abs(a.area() - np.pi * 144) < 40 and abs(b.area() - np.pi * 225) < 60
    # the cut line is one pixel wide and only there
    left = X.area() - a.area() - b.area()
    assert 0 < left <= 15


def test_h_merges_shallow_peaks_and_keeps_single_blobs():
    one = RunSet.from_dense(_balls((40, 40), [(20, 20, 14)]))
    F = R.split_touching(one)
    assert F.count() == 1 and list(F)[0].equals(one)
    m = _balls((50, 80), [(25, 25, 12), (25, 50, 15)])
    assert R.split_touching(RunSet.from_dense(m), h=20).count() == 1
    assert R.split_touching(RunSet.from_dense(m), h=0).count() >= 2


def test_three_d_balls():
    m = _balls((24, 24, 40), [(12, 12, 11, 8), (12, 12, 26, 9)])
    X = RunSet.from_dense(m)
    F = R.split_touching(X)
    assert F.count() == 2
    _check_pieces(X, F)


def test_real_endpoints_kept_and_reproducible():
    m = _balls((50, 80), [(25, 25, 12), (25, 50, 15)])
    X = RunSet.from_dense(m)
    rows = X.rows()
    s, e = X.starts.copy(), X.ends.copy()
    e[rows[:, 0] == 25] -= 0.25
    Y = RunSet.from_rows(rows, s, e, ndim=2, extent=X.extent)
    F = R.split_touching(Y)
    G = R.split_touching(Y)
    assert len(F) > 0
    assert len(G) > 0
    assert all(a.equals(b) for a, b in zip(F, G))
    right = max(F, key=lambda p: p.bbox()[-1][1])
    assert right.ends[right.rows()[:, 0] == 25].max() == pytest.approx(64.75)


def test_separate_blobs_split_as_if_alone():
    # blobs that do not touch are cut on their own: the joint split is the union of the
    # splits of each blob in the same box (the order follows the markers' scan order)
    for shape, groups in (((60, 90), [[(15, 15, 9), (15, 30, 10)], [(40, 60, 11), (45, 75, 8)],
                                      [(45, 15, 7)]]),
                          ((20, 20, 40), [[(6, 6, 8, 5), (6, 6, 17, 6)], [(14, 14, 30, 5)]])):
        X = RunSet.from_dense(_balls(shape, [c for g in groups for c in g]))
        for conn in (None, 4 if len(shape) == 2 else 6):
            F = list(R.split_touching(X, connectivity=conn))
            alone = [p for g in groups for p in
                     R.split_touching(RunSet.from_dense(_balls(shape, g)), connectivity=conn)]
            assert len(F) == len(alone)
            for p in alone:
                assert sum(p.equals(q) for q in F) == 1


def test_split_refusals():
    X = RunSet.from_dense(_balls((20, 20), [(10, 10, 6)]))
    with pytest.raises(ValueError):
        R.split_touching(X, connectivity=6)
    with pytest.raises(ValueError):
        R.split_touching(X, h=-1)
    with pytest.raises(TypeError):
        R.split_touching(R.connection(X))
    assert R.split_touching(RunSet.empty(2, extent=((0, 4), (0, 4)))).count() == 0
