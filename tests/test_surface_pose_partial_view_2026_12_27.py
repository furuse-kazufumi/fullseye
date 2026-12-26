# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""find_surface_pose on one-sided views: the pose is right, and a missing object is reported."""
import numpy as np
import pytest

import ppf

PLATE = [((0, 0, 0), (60, 40, 20)), ((42, 24, 20), (54, 36, 45))]
HOOK = [((0, 0, 0), (10, 14, 60)), ((10, 0, 50), (40, 14, 60)), ((32, 0, 30), (40, 14, 50)), ((0, 0, 0), (24, 14, 8))]
KEYS = {"R", "t", "rmse", "votes", "inlier_fraction", "found", "score", "visible_fraction", "reason"}


def surface(boxes, n, seed=0):
    g, out = np.random.default_rng(seed), []
    for lo, hi in np.asarray(boxes, float):
        s = hi - lo
        face = np.array([s[1] * s[2], s[0] * s[2], s[0] * s[1]])
        m = int(n * face.sum() / 1500)
        axis = g.choice(3, m, p=face / face.sum())
        p = g.uniform(0, 1, (m, 3))
        p[np.arange(m), axis] = g.integers(0, 2, m)
        out.append(lo + p * s)
    p = np.vstack(out)
    for lo, hi in np.asarray(boxes, float):
        p = p[~((p > lo + 1e-9) & (p < hi - 1e-9)).all(1)]
    return p[g.choice(len(p), n, replace=False)]


def cast(boxes, o, D):
    best = np.full(len(D), np.inf)
    for lo, hi in np.asarray(boxes, float):
        a, b = (lo - o) / D, (hi - o) / D
        near, far = np.minimum(a, b).max(1), np.maximum(a, b).min(1)
        best = np.minimum(best, np.where(near <= far, near, np.inf))
    return best


def view(boxes, seed, share=0.6, there=True):
    """One depth camera: the object, a floor and a box beside it; a card hides 1 - share of the object."""
    g = np.random.default_rng(seed)
    q = np.linalg.qr(g.normal(size=(3, 3)))[0]
    R = q * np.sign(np.linalg.det(q))
    model = surface(boxes, 2000)
    t = g.normal(size=3) * 30
    X = model @ R.T + t
    c, floor = X.mean(0), X[:, 2].min() - 0.5
    v = np.array([0.45, 0.35, 0.82]) / np.linalg.norm([0.45, 0.35, 0.82])
    cam = c + 450 * v
    e = np.cross(v, [0, 0, 1.0])
    e /= np.linalg.norm(e)
    u, w = (a.ravel() for a in np.meshgrid(np.linspace(-80, 80, 85), np.linspace(-80, 80, 85)))
    D = c + u[:, None] * e + w[:, None] * np.cross(e, v) - cam
    D /= np.linalg.norm(D, axis=1)[:, None]
    thing = cast(boxes, (cam - t) @ R, D @ R) if there else np.full(len(D), np.inf)
    depth = np.minimum(thing, (floor - cam[2]) / D[:, 2])
    depth = np.minimum(depth, cast([((0, 0, 0), (30, 22, 26))], cam - np.array([c[0] + 45, c[1] - 60, floor]), D))
    if there:
        card = (u > np.quantile(u[np.isfinite(thing)], share)) & (np.hypot(u, w) < 45)
        depth[card] = 370.0
    return model, cam + (depth + g.normal(0, 0.12, len(D)))[:, None] * D, R, t, cam


@pytest.mark.parametrize("boxes", [PLATE, HOOK], ids=["plate", "hook"])
def test_sixty_percent_of_one_view(boxes):
    right = 0
    for seed in range(4):
        model, scene, R, t, cam = view(boxes, seed)
        out = ppf.find_surface_pose(model, scene, viewpoint=cam)
        assert KEYS <= set(out)
        off = np.linalg.norm(model @ (out["R"] - R).T + out["t"] - t, axis=1).mean()
        right += off < 3.0
    assert right >= 3                                       # 0 before


def test_a_missing_object_is_not_found():
    claimed = 0
    for seed in range(4):
        model, scene, _R, _t, cam = view(HOOK, seed, there=False)
        out = ppf.find_surface_pose(model, scene, viewpoint=cam)
        claimed += out["found"]
        assert out["found"] or out["reason"]
    assert claimed == 0


def test_same_answer_every_time():
    model, scene, _R, _t, cam = view(HOOK, 1)
    a, b = (ppf.find_surface_pose(model, scene, viewpoint=cam) for _ in range(2))
    assert np.array_equal(a["R"], b["R"]) and np.array_equal(a["t"], b["t"]) and a["score"] == b["score"]


def test_bad_viewpoint_is_refused():
    p = surface(PLATE, 1200)
    for bad in ([0, 0], [0, 0, np.nan]):
        with pytest.raises(ValueError, match="viewpoint"):
            ppf.find_surface_pose(p, p, viewpoint=bad)


def test_peak_selection_is_the_full_sort():
    g = np.random.default_rng(0)
    a = g.integers(0, 5, (40, 30))                          # many ties
    full = ppf._accumulator_local_peaks(a, a.size)
    for n in (1, 2, 7, 50):
        assert ppf._accumulator_local_peaks(a, n) == full[:n]


def test_the_example_runs():
    from examples.find_pose_partial_view import main
    out, none, off = main([])
    assert out["found"] and off < 1.0 and not none["found"] and none["reason"]
