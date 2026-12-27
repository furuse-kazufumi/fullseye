# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""片側だけ見えた場面での姿勢: ``viewpoint`` を渡すと、見えるモデル点だけで詰める。

ITODD の実物の深さでは、渡さないと答えが中央値で 4 mm カメラの側へずれていた(真値の姿勢と CAD で照合)。
"""
import warnings

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

import ppf


def _part(n, rng):
    """段のある部品(80 x 50 x 20 の台 + 30 x 50 x 30 の柱)の表面の点。mm。"""
    out = []
    for lo, hi in (((0, 0, 0), (80, 50, 20)), ((0, 0, 20), (30, 50, 50))):
        lo, hi = np.array(lo, float), np.array(hi, float)
        size = hi - lo
        for k in range(3):
            a, b = [j for j in range(3) if j != k]
            for end in (lo[k], hi[k]):
                m = int(n * size[a] * size[b] / 18000)
                P = lo + rng.random((m, 3)) * size
                P[:, k] = end
                out.append(P)
    P = np.vstack(out)
    inside = (P[:, 2] == 20) & (P[:, 0] < 30)                   # 台と柱の継ぎ目は表面ではない
    return P[~inside] - [40, 25, 25]


def _one_side(P, R, t):
    """原点のカメラから見える点だけ(細かい画素に分け、手前の点を残す)。"""
    X = P @ R.T + t
    cell = np.floor(X[:, :2] / X[:, 2:] * 500).astype(int)
    order = np.lexsort((X[:, 2], cell[:, 1], cell[:, 0]))
    _, first = np.unique(cell[order], axis=0, return_index=True)
    front = {tuple(c): z for c, z in zip(cell[order][first], X[order][first][:, 2])}
    return X[X[:, 2] <= np.array([front[tuple(c)] for c in cell]) + 1.5]


def _case(seed):
    rng = np.random.default_rng(seed)
    R = Rotation.random(random_state=rng).as_matrix()
    t = np.array([rng.uniform(-50, 50), rng.uniform(-50, 50), 700.0])
    S = _one_side(_part(40000, rng), R, t)
    S = S[rng.choice(len(S), 700, replace=False)] + rng.normal(0, 0.1, (700, 3))
    return ppf.ppf_model(_part(500, np.random.default_rng(99))), S, R, t


def test_the_hidden_back_no_longer_pulls_the_pose_to_the_camera():
    before, after, shift = [], [], []
    P = _part(2000, np.random.default_rng(5))
    for seed in range(8):
        model, S, R, t = _case(seed)
        for out, kw in ((before, {}), (after, dict(viewpoint=(0, 0, 0)))):
            r = ppf.surface_match(model, S, ref_fraction=0.15, **kw)
            d = (P @ r["R"].T + r["t"]) - (P @ R.T + t)
            out.append(np.sqrt((d ** 2).sum(axis=1).mean()))
        shift.append(d.mean(axis=0)[2])
    assert np.median(after) < 1.5 and np.median(after) < 0.5 * np.median(before)
    assert abs(np.median(shift)) < 0.7


def test_which_points_are_visible_does_not_depend_on_the_sign_of_the_normals():
    rng = np.random.default_rng(0)
    g = rng.uniform(-30, 30, (900, 2))
    P = np.vstack([np.c_[g[:450], np.full(450, 500.0)], np.c_[g[450:], np.full(450, 503.0)]])     # 厚さ 3 mm の板
    N = np.tile([0.0, 0, 1], (900, 1)) * rng.choice([-1.0, 1.0], (900, 1))
    see = ppf._visible_rows(P, N, 2.0, np.zeros(3))
    assert np.count_nonzero(see < 450) > 430 and np.count_nonzero(see >= 450) < 45


def test_without_a_viewpoint_nothing_changes_and_wrong_ones_are_refused():
    model, S, _, _ = _case(0)
    kw = dict(ref_fraction=0.05, topk=1)
    a, b = ppf.surface_match(model, S, **kw), ppf.surface_match(model, S, viewpoint=None, **kw)
    assert np.array_equal(a["R"], b["R"]) and np.array_equal(a["t"], b["t"]) and a["rmse"] == b["rmse"]
    r = ppf.find_surface_pose(S, model, viewpoint=(0, 0, 0), **kw)
    assert np.isfinite(r["rmse"]) and 0 < r["inlier_fraction"] <= 1
    assert set(r) - set(a) == {"rmse_visible", "inlier_fraction_visible", "fitted_on", "viewpoint_note"}
    for bad in ((0, 0), (0, 0, np.nan)):
        with pytest.raises(ValueError, match="viewpoint"):
            ppf.surface_match(model, S, viewpoint=bad, **kw)
    with pytest.raises(ValueError, match="refine=True"):
        ppf.surface_match(model, S, viewpoint=(0, 0, 0), refine=False, **kw)


def test_rmse_and_inlier_fraction_keep_their_meaning_with_a_viewpoint():
    from registration import icp

    model, S, _, _ = _case(1)
    r = ppf.surface_match(model, S, ref_fraction=0.15, viewpoint=(0, 0, 0))
    P = model["points"]
    d = np.sqrt((((P @ r["R"].T + r["t"])[:, None] - S) ** 2).sum(axis=2)).min(axis=1)           # 総当たりで数え直す
    assert r["inlier_fraction"] == pytest.approx((d <= 2 * model["dist_step"]).mean(), abs=1e-12)
    assert r["rmse"] == pytest.approx(np.sqrt(np.mean(np.sort(d)[:round(0.8 * len(d))] ** 2)), rel=1e-9)
    same = icp(P @ r["R"].T + r["t"], S, max_iter=0, init=(np.eye(3), np.zeros(3)), trim=0.2)[3]      # 渡さない時と同じ測り方
    assert r["rmse"] == pytest.approx(same, rel=1e-9)
    assert r["fitted_on"] == "visible" and r["viewpoint_note"] == ""
    assert r["rmse_visible"] < 0.6 * r["rmse"] and r["inlier_fraction_visible"] > r["inlier_fraction"]


def test_a_viewpoint_on_the_wrong_side_is_told():
    told = 0
    for seed in range(6):
        model, S, _, t = _case(seed)
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            r = ppf.surface_match(model, S, ref_fraction=0.15, viewpoint=2 * t)
        assert bool(r["viewpoint_note"]) == any("another side" in str(x.message) for x in w)
        told += bool(r["viewpoint_note"])
        with warnings.catch_warnings():
            warnings.simplefilter("error")                       # 正しい位置では何も言わない
            ppf.surface_match(model, S, ref_fraction=0.15, viewpoint=(0, 0, 0))
    assert told >= 5


def test_it_says_when_the_viewpoint_could_not_be_used(monkeypatch):
    model, S, _, _ = _case(0)
    kw = dict(ref_fraction=0.05, topk=1)
    a = ppf.surface_match(model, S, **kw)
    monkeypatch.setattr(ppf, "_visible_rows", lambda P, N, spacing, eye: np.arange(3))
    with pytest.warns(UserWarning, match="too few model points"):
        r = ppf.surface_match(model, S, viewpoint=(0, 0, 0), **kw)
    assert r["fitted_on"] == "all" and np.array_equal(r["R"], a["R"]) and r["rmse"] == a["rmse"]
