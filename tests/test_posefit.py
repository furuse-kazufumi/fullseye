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
    kw = dict(uv_order="column_row", of="part", seen_from="camera", unit="mm")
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
    kw = dict(uv_order="column_row", of="part", seen_from="camera", unit="mm")
    with pytest.raises(ValueError, match="7 or more"):
        pf.frame_from_marks(MARKS[:6], marks_uv()[:6], K, **kw)
    assert pf.frame_from_marks(MARKS[:6], marks_uv()[:6], K, pixel_sd=0.1, **kw)["n_free"] == 6
    with pytest.raises(ValueError):
        pf.frame_from_marks(np.c_[np.arange(8.0), np.zeros((8, 2))], marks_uv(), K, **kw)
    with pytest.raises(ValueError, match="of must be"):
        pf.frame_from_marks(MARKS, marks_uv(), K, uv_order="column_row", seen_from="camera", unit="mm")
    swapped = marks_uv()
    swapped[[0, 7]] = swapped[[7, 0]]                          # 取り違えは残差に出る
    with pytest.raises(ValueError, match="do not fit the picture"):
        pf.frame_from_marks(MARKS, swapped, K, pixel_sd=0.1, **kw)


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
    assert b["matrix"] == pytest.approx(a["matrix"], abs=2e-5)       # mm; 1/5000 of the noise of 0.1 mm (the solver stops there)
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


# --- 独立の点検(12/27)で見つかった物 ------------------------------------------------------ #
KW = dict(uv_order="column_row", of="part", seen_from="camera", unit="mm")
FLAT = np.array([[x, y, 0.0] for x in (-15, 0, 15) for y in (-15, 0, 15)])


def flat_uv(M, rng=None, sd=0.2, points=FLAT):
    h = (points @ M[:3, :3].T + M[:3, 3]) @ K.T
    uv = h[:, :2] / h[:, 2:]
    return uv if rng is None else uv + rng.normal(0, sd, uv.shape)


@pytest.mark.filterwarnings("ignore:frame_from_marks")
@pytest.mark.parametrize("sd", [None, 0.2])
def test_flat_marks_far_away_have_two_answers_and_say_so(sd):
    """直す前: 300 回中 68 回が言った誤差の 5 倍の外で、知らせは無かった。"""
    M, wrong, unsure = T([160, 0, 30], [5, 5, 1500]), 0, 0
    for k in range(60):
        r = pf.frame_from_marks(FLAT, flat_uv(M, np.random.default_rng(k)), K, pixel_sd=sd, **KW)
        if r["covariance"] is None:
            unsure += r["ambiguous"]
            best = min(np.linalg.norm(off(c["matrix"], M)[3:]) for c in r["candidates"])
            assert best < np.radians(12) and all(c["covariance"] is not None for c in r["candidates"])
        else:
            z = np.abs(off(r["matrix"], M)) / np.sqrt(np.diag(r["covariance"]))
            wrong += z.max() > 5
    assert unsure > 45 and wrong <= 2
    with pytest.warns(RuntimeWarning, match="neither can be called right"):
        r = pf.frame_from_marks(FLAT, flat_uv(M, np.random.default_rng(0)), K, pixel_sd=0.2, **KW)
    tree = pt.frame_tree([r], unit="mm")                       # 木では「誤差不明」、選べば共分散つき
    assert pt.frame_lookup(tree, of="part", seen_from="camera")["covariance"] is None
    assert pt.frame_lookup(pt.frame_tree([r["candidates"][1]], unit="mm"), of="part", seen_from="camera")["covariance"] is not None


def test_flat_marks_seen_close_have_one_answer():
    M = T([160, 0, 30], [5, 5, 300])
    for k in range(40):
        r = pf.frame_from_marks(FLAT, flat_uv(M, np.random.default_rng(k)), K, **KW)
        assert not r["ambiguous"] and r["note"] == "" and r["covariance"] is not None
        assert np.degrees(np.linalg.norm(off(r["matrix"], M)[3:])) < 1.5


def test_the_order_of_the_picture_points_must_be_said():
    """直す前: 平らな印を (行, 列) で渡すと、向きが 100 度違うのに残差 0。"""
    M = T([160, 10, 30], [10, 5, 400])
    uv = flat_uv(M, np.random.default_rng(0))
    with pytest.raises(ValueError, match="uv_order.*column"):
        pf.frame_from_marks(FLAT, uv, K, of="part", seen_from="camera", unit="mm")
    a = pf.frame_from_marks(FLAT, uv, K, **KW)
    b = pf.frame_from_marks(FLAT, uv[:, ::-1], K, **{**KW, "uv_order": "row_column"})
    assert np.array_equal(a["matrix"], b["matrix"])


def test_a_pixel_sd_that_the_picture_denies():
    """直す前: 残差が pixel_sd の 240 倍でも、奥行きの誤差 0.09 mm と言った(実際は 6.8 mm)。"""
    M = T([160, 10, 30], [10, 5, 400])
    uv = flat_uv(M, points=MARKS)
    uv[[0, 1]] = uv[[1, 0]]
    with pytest.raises(ValueError, match="times pixel_sd, and mark [0-7] is off by"):
        pf.frame_from_marks(MARKS, uv, K, pixel_sd=0.1, **KW)
    noisy = flat_uv(M, np.random.default_rng(1), 0.2, MARKS)
    real = pf.frame_from_marks(MARKS, noisy, K, **KW)["pixel_sd"]
    with pytest.warns(RuntimeWarning, match="the larger one is used"):
        r = pf.frame_from_marks(MARKS, noisy, K, pixel_sd=real / 2.6, **KW)
    assert r["pixel_sd"] == pytest.approx(real)


def turned(n, span, axes, rng, fixed=False, hand=(0.05, 0.02), board=(0.1, 0.05), move=80):
    H = [LOOK @ T(rng.uniform(-span, span, 3) * axes, rng.uniform(-move, move, 3)) for _ in range(n)]
    B = [np.linalg.inv(CAM) @ (h if fixed else np.linalg.inv(h)) @ BOARD for h in H]
    return ([pt.frame_pose(shaken(h, *hand, rng), of="hand", seen_from="base", **MM) for h in H],
            [pt.frame_pose(shaken(b, *board, rng), of="board", seen_from="camera", **MM) for b in B])


@pytest.mark.parametrize("fixed", [False, True])
@pytest.mark.parametrize("axes,word", [((0, 0, 1), "by 20 to 40 deg"), ((1, 0, 0), "by 20 to 40 deg"),
                                       ((0, 0, 0), "hardly turned")])
def test_turning_about_one_direction_is_refused_with_noise_too(axes, word, fixed):
    """直す前: 150 回中 0 回しか断らず、z が 464 mm 違うのに 78 mm と言った。"""
    for k in range(8):
        hands, boards = turned(12, 30, axes, np.random.default_rng(k), fixed)
        with pytest.raises(ValueError, match="cannot be told.*" + word):
            pf.frame_hand_eye(hands, boards, camera="camera", mounted_on="base" if fixed else "hand", unit="mm")


def test_the_refusal_names_the_direction_and_two_poses_repeated_are_not_enough():
    hands, boards = turned(12, 30, (0, 0, 1), np.random.default_rng(0))
    with pytest.raises(ValueError, match=r"place along \(0\.00, 0\.00, 1\.00\) cannot be told.*turned about \(0\.00, 0\.00, 1\.00\)"):
        pf.frame_hand_eye(hands, boards, camera="camera", mounted_on="hand", unit="mm")
    rng = np.random.default_rng(0)
    two = [LOOK @ T(rng.uniform(-30, 30, 3), rng.uniform(-80, 80, 3)) for _ in range(2)] * 6
    with pytest.raises(ValueError, match="cannot be told"):
        pf.frame_hand_eye([pt.frame_pose(shaken(h, 0.05, 0.02, rng), of="hand", seen_from="base", **MM) for h in two],
                          [pt.frame_pose(shaken(np.linalg.inv(h @ CAM) @ BOARD, 0.1, 0.05, rng), of="board",
                                         seen_from="camera", **MM) for h in two],
                          camera="camera", mounted_on="hand", unit="mm")


def test_a_small_tilt_is_enough_when_the_noise_is_smaller():
    for k in range(6):
        hands, boards = turned(12, 30, (1 / 30, 1 / 30, 1), np.random.default_rng(k))
        r = pf.frame_hand_eye(hands, boards, camera="camera", mounted_on="hand", unit="mm")
        assert np.all(np.abs(off(r["matrix"], CAM)) < 5 * np.sqrt(np.diag(r["covariance"])))


@pytest.mark.parametrize("which", ["boards", "hands"])
def test_a_label_the_wrong_way_round_is_named(which):
    """直す前: 警告も無く、(313, 271, -291) mm 違う答え。"""
    hands, boards = turned(12, 30, (1, 1, 1), np.random.default_rng(0))

    def wrong(p):
        return pt.frame_pose(p["matrix"], of=p["seen_from"], seen_from=p["of"], **MM)

    given = ([wrong(p) for p in hands], boards) if which == "hands" else (hands, [wrong(p) for p in boards])
    with pytest.raises(ValueError, match="taken the other way round.*swapped in hands or in boards"):
        pf.frame_hand_eye(*given, camera="camera", mounted_on="hand", unit="mm")
    with pytest.raises(ValueError, match="also with the directions swapped"):
        pf.frame_hand_eye(hands, boards[1:] + boards[:1], camera="camera", mounted_on="hand", unit="mm")


def test_pairs_must_be_of_one_moment():
    hands, boards = turned(8, 30, (1, 1, 1), np.random.default_rng(0))
    hands = [dict(p, time=float(i)) for i, p in enumerate(hands)]
    boards = [dict(p, time=i + 0.02) for i, p in enumerate(boards)]
    kw = dict(camera="camera", mounted_on="hand", unit="mm")
    with pytest.raises(ValueError, match="not of one moment.*0.02 s apart"):
        pf.frame_hand_eye(hands, boards, **kw)
    a, b = (pf.frame_hand_eye(hands, boards, time_tol=tol, **kw) for tol in (0.05, 5.0))
    assert a["n_free"] == 6 and np.array_equal(a["matrix"], b["matrix"])          # 受けた答えは変わらない


def test_a_residual_far_above_the_stated_error_is_said():
    hands, boards = turned(12, 30, (1, 1, 1), np.random.default_rng(0))

    def say(poses, k):
        return [pt.frame_pose(p["matrix"], of=p["of"], seen_from=p["seen_from"], sd_axis_length=a * k,
                              sd_axis_deg=d * k, **MM) for p in poses for a, d in [((0.05, 0.02) if p["of"] == "hand" else (0.1, 0.05))]]

    kw = dict(camera="camera", mounted_on="hand", unit="mm")
    assert pf.frame_hand_eye(say(hands, 1), say(boards, 1), **kw)["note"] == ""
    with pytest.warns(RuntimeWarning, match="more than 3 times the error the poses say"):
        pf.frame_hand_eye(say(hands, 0.1), say(boards, 0.1), **kw)


# --- 2 回目の点検(12/27) --------------------------------------------------------------- #
def tilted(size, distance, tilt, seed, sd=0.2):
    """正方形の印 9 点を、向きを変えて見る。"""
    rng = np.random.default_rng(seed)
    turn = [Rotation.from_euler(a, v, degrees=True) for a, v in
            (("z", rng.uniform(0, 360)), ("x", 180 - tilt), ("z", rng.uniform(0, 360)))]
    M = np.eye(4)
    M[:3, :3], M[:3, 3] = (turn[0] * turn[1] * turn[2]).as_matrix(), [20, 10, distance]
    P = FLAT * size / 30
    return P, M, flat_uv(M, rng, sd, P)


@pytest.mark.filterwarnings("ignore:frame_from_marks")
@pytest.mark.parametrize("sd", [None, 0.2])
def test_every_valley_is_looked_at_before_an_answer_is_given(sd):
    """直す前: 種 117 で、向きの誤差 37 度の答えを、標準偏差 1.2 度と言って返した(正しい谷を見ていなかった)。"""
    for seed in (117, 288, *range(60)):
        P, M, uv = tilted(30, 1000, 20, seed)
        r = pf.frame_from_marks(P, uv, K, pixel_sd=sd, **KW)
        turns = [np.degrees(np.linalg.norm(off(c["matrix"], M)[3:])) for c in r["candidates"]]
        assert min(turns) < 15
        if r["covariance"] is not None:
            assert turns[0] < 4 * np.degrees(np.sqrt(np.trace(r["covariance"][3:, 3:])))


@pytest.mark.filterwarnings("ignore:frame_from_marks")
@pytest.mark.parametrize("size,distance,tilt", [(30, 600, 0), (60, 1000, 0), (60, 1000, 5)])
def test_the_error_near_a_face_on_view_is_not_too_small(size, distance, tilt):
    """直す前: 正面に近いと、実際の誤差が言った値の 1.5〜2.1 倍。"""
    real, said = [], []
    for seed in range(120):
        P, M, uv = tilted(size, distance, tilt, seed)
        r = pf.frame_from_marks(P, uv, K, pixel_sd=0.2, **KW)
        if r["covariance"] is not None:
            real.append(np.sum(off(r["matrix"], M)[3:] ** 2))
            said.append(np.trace(r["covariance"][3:, 3:]))
    assert len(real) > 30 and np.sqrt(np.mean(real) / np.mean(said)) < 1.3


@pytest.mark.parametrize("points", [MARKS, FLAT])
@pytest.mark.parametrize("distance", [300, 1500])
def test_a_computed_picture_fits_exactly(points, distance):
    """直す前: 雑音 0 で共分散が「不明」になり、立体の印にも「平らでない印を使え」と言った。"""
    import warnings

    M = T([160, 10, 30], [5, 5, distance])
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        r = pf.frame_from_marks(points, flat_uv(M, points=points), K, **KW)
    assert not r["covariance"].any() and "pass pixel_sd" in r["note"] and r["matrix"] == pytest.approx(M, abs=1e-6)
    if distance == 300:
        assert np.all(np.diag(pf.frame_from_marks(points, flat_uv(M, points=points), K, pixel_sd=0.1, **KW)["covariance"]) > 0)


def test_times_that_differ_by_rounding_are_one_moment():
    hands, boards = turned(8, 30, (1, 1, 1), np.random.default_rng(0))
    kw = dict(camera="camera", mounted_on="hand", unit="mm")

    def ask(start, late, **more):
        return pf.frame_hand_eye([dict(p, time=start + i) for i, p in enumerate(hands)],
                                 [dict(p, time=start + i + late) for i, p in enumerate(boards)], **kw, **more)

    ask(0.0, 1e-12)
    ask(1.79e9, 2.4e-7)                                        # 1970 年からの秒: 1 目盛りが 2.4e-7 秒
    ask(0.1, 1e-3, time_tol=1e-3)
    for start, late, more in ((0.0, 1e-12, dict(time_tol=0)), (0.0, 1e-6, {}), (0.1, 1.1e-3, dict(time_tol=1e-3))):
        with pytest.raises(ValueError, match="not of one moment"):
            ask(start, late, **more)


# --- 1.3.7 の点検で見つかった物: 平らな印 4 点 ------------------------------------------------ #
BOARD4 = np.array([[-50.0, -30, 0], [50, -30, 0], [50, 30, 0], [-50, 30, 0]])


@pytest.mark.filterwarnings("ignore:frame_from_marks")
def test_four_corners_that_fit_exactly():
    """直す前: 残差 0 の姿勢があるのに「6 点要る」と断った。"""
    k = np.array([[800.0, 0, 320], [0, 1000, 240], [0, 0, 1]])
    r = pf.frame_from_marks(BOARD4, np.array([[160.0, 40], [560, 40], [560, 340], [160, 340]]), k, pixel_sd=0.1, **KW)
    assert r["n_free"] == 2 and len(r["candidates"]) >= 1
    assert min(np.abs(c["matrix"] - T([0, 0, 0], [10, -10, 200])).max() for c in r["candidates"]) < 1e-3


@pytest.mark.filterwarnings("ignore:frame_from_marks")
@pytest.mark.parametrize("points", [BOARD4, BOARD4 @ Rotation.from_euler("xyz", [30, 50, 10], degrees=True).as_matrix().T + [900, 40, -70],
                                    np.array([[-30.0, -20, 0], [30, -20, 0], [15, 25, 0], [-20, 18, 0], [3, 2, 0]])], ids=["corners", "moved", "five"])
@pytest.mark.parametrize("sizes", [4, 60])
def test_a_second_pose_that_fits_as_well_is_always_said(points, sizes):
    """4 点では 2 つの答えがある。違う方を黙って返さない。"""
    middle, wrong, unsure = points.mean(axis=0), 0, 0
    far = sizes * np.linalg.norm(np.ptp(points, axis=0))         # 印の大きさの何倍離れているか
    for i in range(40):
        rng = np.random.default_rng(i)
        M = T([180 + rng.uniform(-50, 50), rng.uniform(-50, 50), rng.uniform(0, 360)], [0, 0, 0])
        M[:3, 3] = [rng.uniform(-0.1, 0.1) * far, rng.uniform(-0.1, 0.1) * far, far] - M[:3, :3] @ middle
        r = pf.frame_from_marks(points, flat_uv(M, rng, 0.1, points), K, pixel_sd=0.1, **KW)
        if r["ambiguous"]:
            unsure += 1
            assert len(r["candidates"]) == 2 and r["covariance"] is None and "two poses fit" in r["note"]
        chosen = r["candidates"] if r["ambiguous"] else [r]
        wrong += min(np.linalg.norm(off(c["matrix"], M)[3:]) for c in chosen) > np.radians(20 if sizes == 60 else 4)
    assert wrong == 0 and (unsure > 20 if sizes == 60 else unsure < 5), (wrong, unsure)


def test_which_few_marks_still_cannot_answer():
    M = T([160, 10, 30], [10, 5, 400])
    for points, word in ((BOARD4[:3], "at least 4 marks"), (MARKS[[0, 1, 2, 4, 7]], "not in one plane"),
                         (np.c_[np.arange(4.0), np.zeros((4, 2))], "on one line"),
                         (np.array([[-30.0, 0, 0], [0, 0, 0], [30, 0, 0], [0, 25, 0]]), "three of these 4 marks are on one line"),
                         (BOARD4[[0, 1, 2, 2]], "three of these 4 marks")):
        with pytest.raises(ValueError, match=word):
            pf.frame_from_marks(points, flat_uv(M, points=points), K, pixel_sd=0.1, **KW)
    with pytest.raises(ValueError, match="say pixel_sd"):
        pf.frame_from_marks(BOARD4, flat_uv(M, points=BOARD4), K, **KW)
    with pytest.raises(ValueError, match="at least 6 correspondences.*frame_from_marks"):
        camera.solve_pnp(BOARD4, flat_uv(M, points=BOARD4), K)
