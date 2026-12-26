# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""find_surface_pose with thousands of points: the known pose of six shapes, in seconds and not minutes."""
import time

import numpy as np
import pytest

import ppf

SHAPES = {
    "bracket": [((0, 0, 0), (60, 30, 6)), ((0, 0, 0), (6, 30, 45))],
    "steps": [((0, 0, 0), (50, 30, 10)), ((0, 0, 10), (30, 30, 22)), ((0, 0, 22), (15, 18, 35))],
    "lug": [((0, 0, 0), (70, 12, 12)), ((20, 12, 0), (34, 45, 12)), ((55, 0, 12), (65, 8, 30))],
    "hook": [((0, 0, 0), (10, 14, 60)), ((10, 0, 50), (40, 14, 60)), ((32, 0, 30), (40, 14, 50)),
             ((0, 14, 0), (10, 30, 10))],
    "pin": [((0, 0, 0), (60, 40, 20)), ((42, 24, 20), (54, 36, 45))],
    "corner": [((0, 0, 0), (50, 8, 8)), ((0, 8, 0), (8, 35, 8)), ((0, 0, 8), (8, 8, 22))],
}


def surface(boxes, n, seed):
    """n points on the outside of a union of boxes, uniform by area."""
    g = np.random.default_rng(seed)
    out = []
    for lo, hi in np.asarray(boxes, float):
        s = hi - lo
        face = np.array([s[1] * s[2], s[0] * s[2], s[0] * s[1]])
        m = int(2 * n * face.sum() / 1000)
        axis = g.choice(3, m, p=face / face.sum())
        p = g.uniform(0, 1, (m, 3))
        p[np.arange(m), axis] = g.integers(0, 2, m)
        out.append(lo + p * s)
    p = np.vstack(out)
    for lo, hi in np.asarray(boxes, float):
        p = p[~((p > lo + 1e-9) & (p < hi - 1e-9)).all(1)]
    return p[g.choice(len(p), n, replace=False)]


def turned(seed):
    v = np.random.default_rng(seed).normal(size=3)
    x, y, z = v / np.linalg.norm(v)
    K = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    a = np.radians(40 + 25 * seed)
    return np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K


@pytest.mark.parametrize("name", sorted(SHAPES))
def test_known_pose(name):
    k = sorted(SHAPES).index(name)
    model, scene = surface(SHAPES[name], 2000, 1), surface(SHAPES[name], 2000, 2)     # two different samplings
    R, t = turned(k), np.array([30.0, -20, 45])
    scene = scene @ R.T + t + np.random.default_rng(k).normal(0, 0.1, scene.shape)
    start = time.process_time()
    out = ppf.find_surface_pose(model, scene)
    assert time.process_time() - start < 40                                            # 140 s and more before
    off = np.linalg.norm((model @ out["R"].T + out["t"]) - (model @ R.T + t), axis=1).mean()
    assert off < 0.5 and out["inlier_fraction"] > 0.95 and out["rmse"] < 1.5


def test_unit_and_given_normals():
    model = surface(SHAPES["hook"], 1500, 1) * 1e-3
    R, t = turned(2), np.array([5.0, 0, 1])
    from normals_orient import estimate_oriented_normals
    N = estimate_oriented_normals(model, k=16)
    out = ppf.find_surface_pose(model, model @ R.T + t, model_normals=N, scene_normals=N @ R.T)
    assert np.allclose(model @ out["R"].T + out["t"], model @ R.T + t, atol=1e-6)


def test_small_clouds_take_the_old_way():
    model = surface(SHAPES["lug"], 300, 1)
    scene = surface(SHAPES["lug"], 300, 2) @ turned(1).T
    a = ppf.find_surface_pose(model, scene)
    b = ppf.surface_match(ppf.ppf_model(model), scene)
    assert np.array_equal(a["R"], b["R"]) and np.array_equal(a["t"], b["t"])


@pytest.mark.parametrize("bad", ["shape", "nan"])
def test_bad_input_is_still_refused(bad):
    p = surface(SHAPES["pin"], 1200, 1)
    q = p[:, :2] if bad == "shape" else np.where(np.arange(3) == 1, np.nan, p)
    with pytest.raises(ValueError):
        ppf.find_surface_pose(p, q)
