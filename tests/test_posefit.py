# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""測った物から姿勢と共分散を出す(posefit)。真値 = 作った場面、共分散はモンテカルロ。"""
import numpy as np
import pytest
from scipy.spatial.transform import Rotation

import camera
import posefit as pf
import posetree as pt

MM = dict(layout="matrix", unit="mm")
K = np.array([[1800.0, 0, 640], [0, 1800, 480], [0, 0, 1]])
MARKS = np.array([[x, y, z] for x in (-30, 30) for y in (-20, 20) for z in (0, 15)], float)


def T(angles_deg, t):
    M = np.eye(4)
    M[:3, :3] = Rotation.from_euler("xyz", angles_deg, degrees=True).as_matrix()
    M[:3, 3] = t
    return M


PART = T([170, 20, 30], [20, -10, 400])
CAM, BOARD, LOOK = T([2, -3, 91], [30, -20, 80]), T([1, 2, 10], [600, 0, 0]), T([180, 0, 0], [600, 40, 450])


def off(A, B):
    return np.r_[A[:3, 3] - B[:3, 3], Rotation.from_matrix(A[:3, :3] @ B[:3, :3].T).as_rotvec()]


def shaken(M, mm, deg, rng):
    e = np.r_[mm * rng.normal(size=3), np.radians(deg) * rng.normal(size=3)]
    out = M.copy()
    out[:3, :3] = Rotation.from_rotvec(e[3:]).as_matrix() @ M[:3, :3]
    out[:3, 3] += e[:3]
    return out


def within_the_error(errors, covs):
    """誤差² を共分散で割った平均は、合っていれば 6(自由度)。"""
    return np.mean([e @ np.linalg.solve(C, e) for e, C in zip(errors, covs)])


# --- 印から ---------------------------------------------------------------------- #
def marks_uv(rng=None, sd=0.0):
    uv = camera.project_points(MARKS, K, PART[:3, :3], PART[:3, 3])[0]
    return uv if rng is None else uv + rng.normal(0, sd, uv.shape)


def test_marks_give_the_pose_of_solve_pnp_with_its_spread():
    rng, es, Cs, sds = np.random.default_rng(0), [], [], []
    kw = dict(of="part", seen_from="camera", unit="mm")
    for _ in range(300):
        uv = marks_uv(rng, 0.1)
        r = pf.frame_from_marks(MARKS, uv, K, **kw)
        es.append(off(r["matrix"], PART))
        Cs.append(r["covariance"])
        sds.append(r["pixel_sd"])
    R, t, rms = camera.solve_pnp(MARKS, uv, K)
    assert np.allclose(r["matrix"][:3, 3], t) and r["residual_rms"] == pytest.approx(rms, rel=1e-6)
    ratio = np.sqrt(np.mean([np.diag(C) for C in Cs], axis=0) / np.mean(np.square(es), axis=0))
    assert np.all((ratio > 0.85) & (ratio < 1.18)), ratio
    assert np.sqrt(np.mean(np.square(sds))) == pytest.approx(0.1, rel=0.05)
    known = [pf.frame_from_marks(MARKS, marks_uv(rng, 0.1), K, pixel_sd=0.1, **kw) for _ in range(200)]
    assert within_the_error([off(r["matrix"], PART) for r in known], [r["covariance"] for r in known]) == pytest.approx(6, abs=0.9)


def test_marks_that_cannot_answer():
    kw = dict(of="part", seen_from="camera", unit="mm")
    with pytest.raises(ValueError, match="7 or more"):
        pf.frame_from_marks(MARKS[:6], marks_uv()[:6], K, **kw)
    assert pf.frame_from_marks(MARKS[:6], marks_uv()[:6], K, pixel_sd=0.1, **kw)["n_free"] == 6
    with pytest.raises(ValueError):
        pf.frame_from_marks(np.c_[np.arange(8.0), np.zeros((8, 2))], marks_uv(), K, **kw)
    with pytest.raises(ValueError, match="of must be"):
        pf.frame_from_marks(MARKS, marks_uv(), K, seen_from="camera", unit="mm")
    swapped = marks_uv()
    swapped[[0, 7]] = swapped[[7, 0]]                          # 取り違えは残差に出る
    try:
        assert pf.frame_from_marks(MARKS, swapped, K, **kw)["residual_max"] > 20
    except ValueError:
        pass


# --- カメラの取り付け --------------------------------------------------------------- #
def pairs(n, rng, hand=(0.0, 0.0), board=(0.0, 0.0), fixed=False, seed=9):
    """fixed=False: 手先のカメラ・台に固定の板。fixed=True: 台に固定のカメラ・手先に固定の板。"""
    r0 = np.random.default_rng(seed)
    H = [LOOK @ T(r0.uniform(-30, 30, 3), r0.uniform(-80, 80, 3)) for _ in range(n)]
    B = [np.linalg.inv(CAM) @ (h if fixed else np.linalg.inv(h)) @ BOARD for h in H]
    return ([pt.frame_pose(shaken(h, *hand, rng), of="hand", seen_from="base", **MM) for h in H],
            [pt.frame_pose(shaken(b, *board, rng), of="board", seen_from="camera", **MM) for b in B])


@pytest.mark.parametrize("fixed", [False, True])
def test_exact_pairs_give_the_exact_mount_for_both_arrangements(fixed):
    hands, boards = pairs(6, np.random.default_rng(0), fixed=fixed)
    r = pf.frame_hand_eye(hands, boards, camera="camera", mounted_on="base" if fixed else "hand", unit="mm")
    assert (r["of"], r["seen_from"]) == ("camera", "base" if fixed else "hand")
    assert r["matrix"] == pytest.approx(CAM, abs=1e-7) and r["board"] == pytest.approx(BOARD, abs=1e-6)
    assert r["residual_max_length"] < 1e-7 and r["residual_max_deg"] < 1e-8


def test_direction_and_unit_do_not_matter():
    hands, boards = pairs(8, np.random.default_rng(1), (0.05, 0.01), (0.1, 0.02))
    a = pf.frame_hand_eye(hands, boards, camera="camera", mounted_on="hand", unit="mm")

    def other_way(p):
        M = np.linalg.inv(p["matrix"])
        M[:3, 3] /= 1000
        return pt.frame_pose(M, of=p["seen_from"], seen_from=p["of"], layout="matrix", unit="m")

    b = pf.frame_hand_eye([other_way(p) for p in hands], [other_way(p) for p in boards], camera="camera",
                          mounted_on="hand", unit="mm")
    assert b["matrix"] == pytest.approx(a["matrix"], abs=1e-6)
    assert b["covariance"] == pytest.approx(a["covariance"], rel=1e-3, abs=1e-9)


@pytest.mark.parametrize("hand,board", [((0.0, 0.0), (0.1, 0.05)), ((0.05, 0.02), (0.1, 0.05))])
def test_the_covariance_of_the_mount_against_monte_carlo(hand, board):
    import calib

    rng, es, Cs, old = np.random.default_rng(1), [], [], []
    for _ in range(100):
        hands, boards = pairs(12, rng, hand, board)
        r = pf.frame_hand_eye(hands, boards, camera="camera", mounted_on="hand", unit="mm")
        es.append(off(r["matrix"], CAM))
        Cs.append(r["covariance"])
        X = calib.hand_eye_calibration([p["matrix"] for p in hands], [np.linalg.inv(p["matrix"]) for p in boards])
        old.append(off(X, CAM))
    real, said = np.mean(np.square(es), axis=0), np.mean([np.diag(C) for C in Cs], axis=0)
    # 100 回の実測の標準偏差は ±7 %(3 倍で ±21 %)
    assert np.all((np.sqrt(said / real) > 0.72) & (np.sqrt(said / real) < 1.3)), np.sqrt(said / real)
    for part in (slice(0, 3), slice(3, 6)):                    # 詰めた答えは、始めの答えより散らばらない
        assert real[part].sum() < 0.5 * np.mean(np.square(old), axis=0)[part].sum()


def test_the_worst_pair_is_named():
    hands, boards = pairs(12, np.random.default_rng(3), (0, 0), (0.05, 0.02))
    boards[7] = pt.frame_pose(shaken(boards[7]["matrix"], 5.0, 0.0, np.random.default_rng(0)), of="board",
                              seen_from="camera", **MM)
    r = pf.frame_hand_eye(hands, boards, camera="camera", mounted_on="hand", unit="mm")
    assert r["worst"] == 7 and r["residual_max_length"] > 2


def test_pairs_that_cannot_answer():
    rng = np.random.default_rng(0)
    hands, boards = pairs(8, rng, (0, 0), (0.1, 0.05))
    kw = dict(camera="camera", mounted_on="hand", unit="mm")
    for h, b, change, word in ((hands[:4], boards[:4], {}, "5 or more"), (hands, boards[:7], {}, "must be pairs"),
                               (hands, boards, dict(camera="eye"), "none of them is the camera"),
                               (hands, boards, dict(mounted_on="tool"), "mounted_on"),
                               (hands, boards, dict(unit=None), "unit"),
                               (hands, [boards[0]] * 7 + [hands[0]], {}, "same two frames")):
        with pytest.raises(ValueError, match=word):
            pf.frame_hand_eye(h, b, **{**kw, **change})
    flat = [LOOK @ T([0, 0, 10 * i], [10 * i, 0, 0]) for i in range(6)]      # 1 方向だけに回す
    with pytest.raises(ValueError):
        pf.frame_hand_eye([pt.frame_pose(h, of="hand", seen_from="base", **MM) for h in flat],
                          [pt.frame_pose(np.linalg.inv(h @ CAM) @ BOARD, of="board", seen_from="camera", **MM) for h in flat],
                          **kw)
