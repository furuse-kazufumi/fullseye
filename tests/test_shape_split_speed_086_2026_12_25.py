"""Review 086 SHAPE-SPEED: _split costs every pair of grid points in one call; the breakpoints stay the same."""
import math

import numpy as np

import shapefeat as S


def _chain(seed, n=2000):
    rng = np.random.default_rng(seed)
    t = np.linspace(0.0, 1.0, n)
    x = 400.0 * t
    y = np.where(t < 0.4, 0.0, np.where(t < 0.7, 60.0 * np.sin((t - 0.4) / 0.3 * math.pi), 20.0 * (t - 0.7)))
    return np.column_stack([x, y]) + rng.normal(0.0, 0.05, (n, 2))


def _reference(P, s, trim, min_len, pen_line=9.0, pen_arc=14.0):
    """The search as one call per end point (the code before Review 086)."""
    n = len(P)
    M = S._Moments(P)

    def cost(i, j):
        ii = np.minimum(i + trim, (i + j) // 2)
        jj = np.minimum(np.maximum(j - trim, ii + 1), j)
        ls, cs, r, sag = M.fit(ii, jj)
        cl = ls / (s * s) + pen_line
        ca = np.where((sag > s) & (r > 1.0), cs / (s * s) + pen_arc, np.inf)
        return np.minimum(cl, ca), ca < cl

    step = max(1, n // 240)
    b = np.unique(np.append(np.arange(0, n, step), n))
    K = len(b)
    best = np.full(K, np.inf)
    best[0] = 0.0
    back = np.zeros(K, np.int64)
    for k in range(1, K):
        i = np.nonzero(b[k] - b[:k] >= min_len)[0]
        if len(i) == 0:
            continue
        c = best[i] + cost(b[i], np.full(len(i), b[k]))[0]
        m = int(np.argmin(c))
        best[k], back[k] = c[m], i[m]
    cut = [K - 1]
    while cut[-1] > 0:
        cut.append(int(back[cut[-1]]))
    br = [int(b[k]) for k in cut[::-1]]
    for _ in range(2 if step > 1 else 0):
        for k in range(1, len(br) - 1):
            t = np.arange(max(br[k - 1] + min_len, br[k] - step), min(br[k + 1] - min_len, br[k] + step) + 1)
            if len(t):
                c = cost(np.full(len(t), br[k - 1]), t)[0] + cost(t, np.full(len(t), br[k + 1]))[0]
                br[k] = int(t[int(np.argmin(c))])
    i, j = np.array(br[:-1]), np.array(br[1:])
    return br, float(np.sum(cost(i, j)[0]))


def test_split_gives_the_same_breakpoints_and_cost():
    for seed in range(5):
        P = _chain(seed)
        assert S._split(P, 0.4, 2, 9) == _reference(P, 0.4, 2, 9)


def test_split_does_not_cost_each_end_point_separately(monkeypatch):
    calls = []
    fit = S._Moments.fit
    monkeypatch.setattr(S._Moments, "fit", lambda self, i, j: calls.append(1) or fit(self, i, j))
    S._split(_chain(0), 0.4, 2, 9)
    assert len(calls) < 40


def test_path_within_decides_as_the_largest_distance_does():
    """_along_outlines asks only whether an open line stays near an outline; the answer is the one of _path_dev."""
    t = np.linspace(0.0, 2.0 * math.pi, 1500)
    ring = np.column_stack([200.0 + 150.0 * np.cos(t), 200.0 + 150.0 * np.sin(t)])
    answers = []
    for shift in (0.0, 0.5, 3.0, 6.5, 40.0, 900.0):
        for part in (slice(0, 200), slice(100, 900), slice(None)):
            P = ring[part] + [shift, 0.0]
            for limit in (0.2, 2.0, 5.9, 6.0, 30.0, 1000.0):
                want = bool(np.max(S._path_dev(P, ring)) <= limit)
                assert S._path_within(P, ring, limit) is want, (shift, part, limit)
                answers.append(want)
    assert len(answers) == 108 and True in answers and False in answers


def test_path_within_stops_at_the_first_far_block(monkeypatch):
    calls = []
    dist = S._dist_to_path
    monkeypatch.setattr(S, "_dist_to_path", lambda *a: calls.append(1) or dist(*a))
    x = np.arange(2000.0)
    assert not S._path_within(np.column_stack([x, x * 0 + 4.0]), np.column_stack([x, x * 0]), 2.0)
    assert len(calls) == 1                                            # 8 blocks, the first one decides
    assert not S._path_within(np.column_stack([x, x * 0 + 50.0]), np.column_stack([x, x * 0]), 2.0)
    assert len(calls) == 1                                            # nothing near: no distance at all
