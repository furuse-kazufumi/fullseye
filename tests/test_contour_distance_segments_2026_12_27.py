# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Truth: O(N*M) point/segment formula in psd below; HALCON names the two modes of distance_contours_xld, default point_to_point."""
import time
import numpy as np, pytest
import geometry2d as G
from clockkit import limit



def psd(P, A, B):
    d = B - A
    dd = (d * d).sum(-1)
    t = ((P[:, None] - A) * d).sum(-1) / np.where(dd > 0, dd, 1)
    t = np.clip(np.where(dd > 0, t, 0), 0, 1)
    return np.hypot(*np.moveaxis(P[:, None] - A - t[..., None] * d, -1, 0))



def segs(c):
    return (np.concatenate([p[:-1] if len(p) > 1 else p for p in c]), np.concatenate([p[1:] if len(p) > 1 else p for p in c]))



def crossing(a, b):
    A0, A1 = segs(a)
    B0, B1 = segs(b)
    cr = lambda u, v: u[..., 0] * v[..., 1] - u[..., 1] * v[..., 0]
    d1 = cr(B1 - B0, A0[:, None] - B0)
    d2 = cr(B1 - B0, A1[:, None] - B0)
    d3 = cr((A1 - A0)[:, None], B0 - A0[:, None])
    d4 = cr((A1 - A0)[:, None], B1 - A0[:, None])
    return bool(((d1 * d2 < 0) & (d3 * d4 < 0)).any())



def test_random_polylines():
    g = np.random.default_rng(0)
    for _ in range(150):
        a, b = [[np.cumsum(g.normal(0, g.choice([0.5, 20]), (int(g.integers(1, 30)), 2)), 0) + g.uniform(-20, 20, 2) for _ in range(k)] for k in g.integers(1, 4, 2)]
        A, B = ({'cs': a}, {'cs': b})
        pa, pb = (np.concatenate(a), np.concatenate(b))
        D = psd(pa, *segs(b))
        assert G.distance_contours_xld(A, B, 'point_to_segment') == pytest.approx(D.min(1).max(), abs=1e-09)
        assert G.distance_contours_xld(A, B) == pytest.approx(np.hypot(*np.moveaxis(pa[:, None] - pb, -1, 0)).min(1).max(), abs=1e-09)
        w = 0.0 if crossing(a, b) else min(D.min(), psd(pb, *segs(a)).min())
        r = G.distance_cc_min_points(A, B)
        assert r['distance'] == pytest.approx(w, abs=1e-09) and np.hypot(*r['p1'] - r['p2']) == pytest.approx(w, abs=1e-09)



def test_one_long_side_does_not_make_all_pairs():
    t = np.linspace(0, 6.28, 5000)
    c = np.c_[500 + 300 * np.sin(t), 500 + 300 * np.cos(t)]
    s = time.perf_counter()
    G.distance_cc_min_points(c * 1.03, np.r_[c, [[500, 5000.0]]])
    assert time.perf_counter() - s < limit(5.0)     # comparing all pairs takes far longer



def test_bad_mode():
    with pytest.raises(ValueError):
        G.distance_contours_xld([[0, 0.0]], [[1, 1.0]], 'segment')
