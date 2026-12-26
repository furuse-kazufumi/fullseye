# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""つかむ候補が面に垂直で、物の自分の面で落ちない事 / grasps are square to the faces and not blocked by the part itself.

前の答え: 箱 1 個だけの場面でも、候補の全部を collision_free が落とした(軸が 2 点を結ぶ線で傾いていたため)。
"""
from dataclasses import replace

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

import grasp


def _box(center, size, n, rng):
    size = np.asarray(size, float)
    area = np.array([size[1] * size[2], size[0] * size[2], size[0] * size[1]])
    P, N = [], []
    for a in range(3):
        for sign in (-1.0, 1.0):
            k = max(4, int(n * area[a] / area.sum() / 2))
            q = rng.uniform(-0.5, 0.5, (k, 3))
            q[:, a] = 0.5 * sign
            m = np.zeros((k, 3))
            m[:, a] = sign
            P.append(q * size + center)
            N.append(m)
    return np.vstack(P), np.vstack(N)


def _shape(name, rng, n=2000):
    if name == "box":
        return _box([0, 0, 0], [0.10, 0.04, 0.03], n, rng)
    if name == "plate":
        return _box([0, 0, 0], [0.12, 0.08, 0.006], n, rng)
    if name == "cylinder":                                     # 半径 20 mm、長さ 80 mm、ふた付き
        t = rng.uniform(0, 2 * np.pi, n)
        d = np.c_[np.cos(t), np.sin(t), 0 * t]
        side = 0.02 * d + np.c_[0 * t, 0 * t, rng.uniform(-0.04, 0.04, n)]
        k = n // 4
        r, a = 0.02 * np.sqrt(rng.uniform(0, 1, k)), rng.uniform(0, 2 * np.pi, k)
        z = np.where(np.arange(k) % 2, 0.04, -0.04)
        return (np.vstack([side, np.c_[r * np.cos(a), r * np.sin(a), z]]),
                np.vstack([d, np.c_[0 * a, 0 * a, np.sign(z)]]))
    A, NA = _box([0, 0, 0], [0.10, 0.03, 0.02], n, rng)        # L 字: 重ならない 2 本の腕
    B, NB = _box([-0.035, 0.035, 0], [0.03, 0.04, 0.02], n, rng)
    seam_a = (np.abs(A[:, 1] - 0.015) < 1e-9) & (np.abs(A[:, 0] + 0.035) < 0.015)
    seam_b = np.abs(B[:, 1] - 0.015) < 1e-9
    return np.vstack([A[~seam_a], B[~seam_b]]), np.vstack([NA[~seam_a], NB[~seam_b]])


@pytest.mark.parametrize("name,share", [("box", 0.9), ("plate", 0.9), ("cylinder", 0.9), ("L", 0.6)])
@pytest.mark.parametrize("tilted", [False, True])
def test_a_part_alone_is_not_in_its_own_way(name, share, tilted):
    P, N = _shape(name, np.random.default_rng(0))
    R = Rotation.from_euler("xyz", [25, -35, 50], degrees=True).as_matrix() if tilted else np.eye(3)
    P, N = P @ R.T + [0.3, 0.1, 0.5], N @ R.T
    g = grasp.sample_antipodal_grasps(P, N, n_samples=200, width_max=0.06)
    assert len(g) > 50
    free = [x for x in g if grasp.collision_free(x, P)]
    assert len(free) >= share * len(g)
    # 軸は両方の面に垂直: 幅は形の厚みのどれか(L 字の角をまたぐ組も含めて、斜めに長くならない)
    thick = {"box": [0.03, 0.04], "plate": [0.006], "cylinder": [0.04], "L": [0.02, 0.03]}[name]
    square = [min(abs(x.width - t) for t in thick) < 2e-4 for x in free]
    assert np.mean(square) > 0.95


@pytest.mark.parametrize("name", ["box", "plate", "cylinder", "L"])
def test_a_noisy_scan_needs_the_tolerance(name):
    rng = np.random.default_rng(3)
    P, N = _shape(name, rng)
    P = P + rng.normal(0, 0.0003, P.shape)
    g = grasp.sample_antipodal_grasps(P, N, n_samples=200, width_max=0.05)
    real = dict(gripper_width=0.06)                            # 実際の開き。隙間は許しよりずっと広い
    strict = sum(grasp.collision_free(x, P, contact_tol=0.0, **real) for x in g)
    tolerant = sum(grasp.collision_free(x, P, contact_tol=0.0015, **real) for x in g)
    assert strict < 0.1 * len(g) and tolerant > 0.4 * len(g)


def _held(approach=(0, 0, -1.0)):
    return grasp.Grasp(center=np.zeros(3), axis=np.array([0, 1.0, 0]), approach=np.array(approach), width=0.04,
                       quality=1.0, contacts=np.array([[0, -0.02, 0], [0, 0.02, 0]]))


def test_a_neighbour_blocks_and_the_reason_names_its_points():
    P, _ = _shape("box", np.random.default_rng(0))
    near, _ = _box([0, 0.045, 0], [0.10, 0.04, 0.03], 500, np.random.default_rng(1))   # すき間 5 mm
    both = np.vstack([P, near])
    size = dict(gripper_width=0.06, finger_width=0.02)
    assert grasp.collision_free(_held(), P, **size) is True
    d = grasp.collision_free(_held(), both, details=True, **size)
    assert d["free"] is False and d["n_hits"] > 0 and "in the way" in d["reason"]
    assert np.all(d["hits"] >= len(P))                         # 当たるのは隣の点だけ
    # 長手方向からつかめば隣は邪魔でない
    along = replace(_held(), axis=np.array([1.0, 0, 0]), width=0.10, pose=None)
    assert grasp.collision_free(along, both, gripper_width=0.12, finger_width=0.02) is True


def test_a_neighbour_just_outside_the_opening_is_seen_with_the_finger_thickness():
    near = np.array([[0, 0.033, 0.0]])
    assert grasp.collision_free(_held(), near, gripper_width=0.06) is True
    d = grasp.collision_free(_held(), near, gripper_width=0.06, finger_thickness=0.01, details=True)
    assert d["free"] is False and "1 where the open finger" in d["reason"]


def test_the_table_and_the_side():
    table = np.array([[0, 0.025, -0.015]])                     # 接近の向きに 15 mm 先
    assert grasp.collision_free(_held(), table, gripper_width=0.06) is False       # 既定は用心する側
    assert grasp.collision_free(_held(), table, gripper_width=0.06, tip_len=0.01) is True
    aside = np.array([[0.05, 0.025, 0.0]])
    assert grasp.collision_free(_held(), aside, gripper_width=0.06) is False
    assert grasp.collision_free(_held(), aside, gripper_width=0.06, finger_width=0.02) is True


def test_an_opening_smaller_than_the_part_is_not_free():
    d = grasp.collision_free(_held(), np.zeros((0, 3)), gripper_width=0.03, details=True)
    assert d["free"] is False and "too small" in d["reason"]


@pytest.mark.parametrize("bad", [dict(gripper_width=0.0), dict(finger_width=-1.0), dict(contact_tol=-1e-3),
                                 dict(tip_len=float("nan"))])
def test_bad_sizes_are_refused(bad):
    with pytest.raises(ValueError, match=next(iter(bad))):
        grasp.collision_free(_held(), np.zeros((1, 3)), **bad)
