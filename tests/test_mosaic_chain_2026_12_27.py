"""Truth: cameras placed by known homographies; picture j maps to picture 0 by G[j]."""
import numpy as np
import pytest
import mosaic as mo

P = np.array([[r, c] for r in (0., 30, 60, 90) for c in (0., 40, 80, 120)])


def place(k):
    a = 0.05 * k
    return np.array([[np.cos(a), -np.sin(a), 25. * k], [np.sin(a), np.cos(a), -4. * k], [1e-4 * k, 0, 1]])


def pair(i, j):                                             # the same world points seen in pictures i and j
    return mo._apply_h(np.linalg.inv(place(i)), P), mo._apply_h(np.linalg.inv(place(j)), P)


def test_chain_reaches_every_picture():
    matches = {(0, 1): pair(0, 1), (2, 1): pair(2, 1), (2, 3): pair(2, 3)}
    H = mo.bundle_adjust_mosaic([0, 1, 2, 3], matches)
    for k in range(4):
        q = pair(0, k)[1]
        assert np.abs(mo._apply_h(H[k], q) - P).max() < 1e-5


def test_unconnected_picture_is_refused():
    with pytest.raises(ValueError, match=r"\[2\]"):
        mo.bundle_adjust_mosaic([0, 1, 2], {(0, 1): pair(0, 1)})
    with pytest.raises(ValueError, match=r"\[1\]"):         # 3 points cannot fix a homography
        mo.bundle_adjust_mosaic([0, 1], {(0, 1): tuple(p[:3] for p in pair(0, 1))})


def test_the_best_supported_pair_is_used():
    bad = pair(0, 2); g = np.random.default_rng(0)
    m = {(0, 1): pair(0, 1), (1, 2): tuple(p[:5] + g.normal(0, .5, (5, 2)) for p in pair(1, 2)),
         (0, 3): pair(0, 3), (3, 2): pair(3, 2)}
    q = bad[1]
    assert np.abs(mo._apply_h(mo.bundle_adjust_mosaic([0] * 4, m)[2], q) - P).max() < 1e-5


def test_views_behind_picture_0_keep_a_rotation():
    K = np.array([[300., 0, 50], [0, 300, 60], [0, 0, 1]])
    def turn(d):
        a = np.radians(d); return np.array([[np.cos(a), 0, -np.sin(a)], [0, 1, 0], [np.sin(a), 0, np.cos(a)]])
    m = {(k, k + 1): (mo._apply_h(K @ turn(20) @ np.linalg.inv(K), P), P) for k in range(6)}
    H = mo.bundle_adjust_mosaic([0] * 7, m)
    for k in range(7):
        A = np.linalg.inv(K) @ H[k] @ K
        A = A / np.cbrt(np.linalg.det(A))
        assert np.abs(A - turn(20 * k)).max() < 1e-5         # 120 degrees at the end; no change of sign
