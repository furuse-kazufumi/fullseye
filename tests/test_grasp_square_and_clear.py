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
def test_a_noisy_scan_with_a_tolerance_given_by_hand(name):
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
    near = np.array([[0, 0.033, 0.0], [0, 0.02, 0.0]])          # 2 つ目は物の面(手の中に点が無いと「不明」)
    assert grasp.collision_free(_held(), near, gripper_width=0.06) is True
    d = grasp.collision_free(_held(), near, gripper_width=0.06, finger_thickness=0.01, details=True)
    assert d["free"] is False and "1 where the open finger" in d["reason"]


def test_the_table_and_the_side():
    table = np.array([[0, 0.025, -0.015], [0, 0.02, 0.0]])                     # 接近の向きに 15 mm 先
    assert grasp.collision_free(_held(), table, gripper_width=0.06) is False       # 既定は用心する側
    assert grasp.collision_free(_held(), table, gripper_width=0.06, tip_len=0.01) is True
    aside = np.array([[0.05, 0.025, 0.0], [0, 0.02, 0.0]])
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


# --- 許しを点群の雑音から決める ------------------------------------------------------ #
_REAL = dict(gripper_width=0.06, finger_width=0.02)


@pytest.mark.parametrize("name", ["box", "cylinder", "L"])
@pytest.mark.parametrize("noise_mm", [0.0, 0.1, 0.3, 1.0])
def test_the_noise_of_a_cloud_is_measured(name, noise_mm):
    P, _ = _shape(name, np.random.default_rng(0), 4000)
    sd, why = grasp._cloud_noise(P + np.random.default_rng(1).normal(0, noise_mm * 1e-3, P.shape))
    assert sd * 1000 == pytest.approx(noise_mm, rel=0.35, abs=1e-3) and why == ""


@pytest.mark.parametrize("name", ["box", "plate", "cylinder", "L"])
@pytest.mark.parametrize("noise_mm", [0.0, 0.1, 0.3])
def test_the_default_tolerance_follows_the_noise_and_still_sees_a_neighbour(name, noise_mm):
    rng = np.random.default_rng(1)
    P, N = _shape(name, np.random.default_rng(0), 4000)
    P = P + rng.normal(0, noise_mm * 1e-3, P.shape)
    g = grasp.sample_antipodal_grasps(P, N, n_samples=100, width_max=0.05)
    d = [grasp.collision_free(x, P, details=True, **_REAL) for x in g]
    # 雑音の 5 倍が幅の 5.5 % を超えると、点群だけでは薄い隣の板と分けられない: 測った雑音では「空き」と言わない
    told = {} if noise_mm == 0.0 else dict(noise=noise_mm * 1e-3)
    for x, y in zip(g, d):
        if y["contact_tol"] > 0.0551 * x.width:
            assert y["free"] is not True
    known = [grasp.collision_free(x, P, **_REAL, **told) for x in g]
    free = [x for x, y in zip(g, known) if y]
    share = (0.6, 0.85) if noise_mm == 0.0 else (0.4, 0.65)      # 散りが雑音より大きく見える所は「不明」(角の近くなど)
    assert len(free) >= share[name != "L"] * len(g)
    if noise_mm == 0.0:                                        # 雑音が無ければ、許しを 2 % と渡した時と同じ答え
        assert [y["free"] for y in d] == [grasp.collision_free(x, P, contact_tol=0.02 * x.width, **_REAL) for x in g]
        assert len(g) == len(d) > 0
        assert all(y["contact_tol"] <= 0.02 * x.width for x, y in zip(g, d))
    for x in free:                                             # すき間 3 mm の隣の箱は 1 つも見逃さない
        B, _ = _box([0, x.width / 2 + 0.013, 0], [0.03, 0.02, 0.03], 600, np.random.default_rng(2))
        T = grasp.grasp_pose(x)
        B = (B + rng.normal(0, noise_mm * 1e-3, B.shape)) @ T[:3, :3].T + T[:3, 3]
        assert grasp.collision_free(x, np.vstack([P, B]), **_REAL, **told) is False


def test_too_much_noise_is_said_and_not_allowed():
    P, _ = _shape("box", np.random.default_rng(0), 4000)
    noisy = P + np.random.default_rng(1).normal(0, 0.001, P.shape)
    d = grasp.collision_free(_held(), noisy, details=True)     # 開きは幅の 1.2 倍 = すき間 4 mm、要る許しは約 5 mm
    assert d["free"] is None and "too large" in d["reason"] and d["noise"] == pytest.approx(0.001, rel=0.2)
    blob = np.random.default_rng(0).normal(0, 0.02, (4000, 3))                 # 面の無い点の塊
    d = grasp.collision_free(_held(), blob, details=True)
    assert d["free"] is None and "cannot be measured" in d["reason"] and d["noise"] is None
    d = grasp.collision_free(_held(), noisy, contact_tol=0.0039, details=True)  # 自分で決めた許しは、そのまま使う
    assert d["contact_tol"] == 0.0039 and d["noise"] is None


# --- 独立の点検(12/27)で見つかった物 ------------------------------------------------------ #
def _wall(y, rng, n=2000):
    return np.c_[rng.uniform(-0.05, 0.05, n), np.full(n, y), rng.uniform(-0.015, 0.015, n)]


def _hollow(rng, noise=0.0):
    """板厚 1 mm の筒の側面(表と裏の点)。外の幅は 40 mm。"""
    P = np.vstack([_wall(y, rng) for y in (-0.02, -0.019, 0.019, 0.02)])
    return P + rng.normal(0, noise, P.shape)


HAND = dict(gripper_width=0.06, finger_len=0.025, tip_len=0.008, finger_width=0.01)


@pytest.mark.parametrize("gap", [0.0005, 0.001, 0.002])
@pytest.mark.parametrize("noise", [0.0, 0.00005, 0.0001])
def test_the_thickness_of_a_sheet_is_not_noise(gap, noise):
    """直す前: 雑音 0 の板厚 1 mm を雑音 0.54 mm と読み、すき間 0.5 mm の隣の板を見逃した。"""
    rng = np.random.default_rng(0)
    part = _hollow(rng, noise)
    beside = np.vstack([_wall(0.02 + gap, rng), _wall(0.021 + gap, rng)])
    d = grasp.collision_free(_held(), np.vstack([part, beside + rng.normal(0, noise, beside.shape)]), details=True, **HAND)
    assert d["free"] is False and d["contact_tol"] < 0.0011
    alone = grasp.collision_free(_held(), part, details=True, **HAND)
    assert alone["free"] is True and grasp._cloud_noise(part)[0] == pytest.approx(noise, rel=0.3, abs=1e-6)


def test_a_sheet_that_cannot_be_told_from_noise_is_said():
    noise, why = grasp._cloud_noise(_hollow(np.random.default_rng(0), 0.0002))
    assert noise is None and "surfaces so close together" in why


def test_a_surface_nearer_than_the_tolerance_is_named():
    rng = np.random.default_rng(0)
    cloud = np.vstack([_wall(y, rng) for y in (-0.02, 0.02, 0.0205)])          # 許しの 2 % = 0.8 mm より近い 1 枚の板
    d = grasp.collision_free(_held(), cloud, details=True, **HAND)
    assert d["free"] is False and "another surface stands only 0.0005 beyond" in d["reason"]
    assert grasp.collision_free(_held(), cloud, contact_tol=0.0008, **HAND) is True             # 自分で決めた許しはそのまま


@pytest.mark.parametrize("again", ["all", "part", "patch"])
def test_repeated_and_crowded_points_do_not_tilt_the_grasps(again):
    """直す前: 同じ点を 2 回入れると、通る候補が 160/168 から 25/168 になった。"""
    P, N = _box([0, 0, 0], [0.10, 0.04, 0.03], 2000, np.random.default_rng(0))
    if again == "patch":                                       # 上の面の真ん中だけ点が込んでいる
        q = np.c_[np.random.default_rng(1).uniform(-0.003, 0.003, (3000, 2)), np.full(3000, 0.015)]
        cloud, normals = np.vstack([P, q]), np.vstack([N, np.tile([0, 0, 1.0], (3000, 1))])
    else:
        k = len(P) if again == "all" else 1300
        cloud, normals = np.vstack([P, P[:k]]), np.vstack([N, N[:k]])
    g = grasp.sample_antipodal_grasps(cloud, normals, n_samples=300, width_max=0.06)
    tilt = [np.degrees(np.arccos(min(1.0, np.abs(x.axis).max()))) for x in g]
    assert len(g) > 50 and np.mean([grasp.collision_free(x, cloud) is True for x in g]) > 0.85 and np.median(tilt) < 0.01


def test_a_hand_with_no_points_in_it_is_unknown():
    P, _ = _shape("box", np.random.default_rng(0))
    for cloud, word in ((np.zeros((0, 3)), "no point"), (P + 1.0, "no point"), (P / 1000, "whole cloud")):
        assert grasp.collision_free(_held(), cloud) is None
        d = grasp.collision_free(_held(), cloud, details=True)
        assert d["free"] is None and word in d["reason"]
    d = grasp.collision_free(_held(), P, details=True)
    assert d["free"] is True and d["n_points"] > 100


@pytest.mark.parametrize("name", ["box", "cylinder", "plate"])
def test_two_points_of_one_noisy_face_come_last(name):
    P, _ = _shape(name, np.random.default_rng(0), 12000)
    P = P + np.random.default_rng(1).normal(0, 0.0003, P.shape)
    g = grasp.sample_antipodal_grasps(P, n_samples=800, width_max=0.06)
    narrow = np.array([x.width < 0.002 for x in g])            # どの形も 6 mm より薄い所は無い
    assert narrow.any() and not narrow[: len(g) // 2].any()
    assert len(g) == len(narrow) > 0
    assert all(x.quality == 0 for x, y in zip(g, narrow) if y)


# --- 2 回目の点検(12/27) --------------------------------------------------------------- #
def _thin_scene(kind, th, gap, noise, seed, n=1500):
    """幅 40 mm の部品(板厚 th の筒か、中身の見えない箱)と、gap だけ離れた板厚 th の板。長さは m。"""
    rng = np.random.default_rng(seed)
    walls = [-0.02, 0.02] + ([-0.02 + th, 0.02 - th] if kind == "tube" else [])
    walls += [] if gap is None else [0.02 + gap, 0.02 + gap + th]
    P = np.vstack([_wall(y, rng, n) for y in walls])
    return P + rng.normal(0, noise, P.shape)


@pytest.mark.parametrize("kind", ["tube", "box"])
@pytest.mark.parametrize("noise", [0.00005, 0.0001, 0.0002, 0.0003, 0.0005])
def test_a_thin_neighbour_is_never_passed_over_in_silence(kind, noise):
    """直す前: 板厚 1 mm・雑音 0.2 mm・すき間 0.5 mm で 30 回中 30 回「空き」と言った。"""
    for th in (0.0005, 0.001, 0.002, 0.003):
        for gap in (0.0003, 0.0005, 0.001, 0.002):
            P = _thin_scene(kind, th, gap, noise, 0)
            d = grasp.collision_free(_held(), P, details=True, **HAND)
            assert d["free"] is not True and d["reason"]


def test_the_noise_you_give_is_the_noise_used():
    d = grasp.collision_free(_held(), _thin_scene("box", 0.001, None, 0.0005, 0), noise=0.0005, details=True, **HAND)
    assert d["free"] is True and d["noise"] == 0.0005 and d["contact_tol"] == pytest.approx(0.0025)
    with pytest.raises(ValueError, match="noise"):
        grasp.collision_free(_held(), _thin_scene("box", 0.001, None, 0, 0), noise=-1.0)


def test_a_cloud_without_the_part_can_be_said_to_be_so():
    far = _wall(0.15, np.random.default_rng(0))
    d = grasp.collision_free(_held(), far, details=True, **HAND)
    assert d["free"] is None and d["n_hits"] == 0 and "0 points are in the way" in d["reason"]
    assert grasp.collision_free(_held(), far, nothing_there=True, **HAND) is True
    assert grasp.collision_free(_held(), np.vstack([far, _wall(0.025, np.random.default_rng(1))]), nothing_there=True, **HAND) is False
    with pytest.raises(ValueError, match="nothing_there"):
        grasp.collision_free(_held(), far, nothing_there="yes")


def _wide(width, th, gap, noise, seed):
    """幅 ``width`` の箱(上の面つき)と、そばの薄い板。部品の点は板よりずっと疎。長さは mm。"""
    rng = np.random.default_rng(seed)
    n = int(20 * width)
    P = [np.c_[rng.uniform(-50, 50, n), np.full(n, y), rng.uniform(-15, 15, n)] for y in (-width / 2, width / 2)]
    P.append(np.c_[rng.uniform(-50, 50, 2 * n), rng.uniform(-width / 2, width / 2, 2 * n), np.full(2 * n, 15.0)])
    if gap is not None:
        P += [np.c_[rng.uniform(-50, 50, 3000), np.full(3000, width / 2 + y), rng.uniform(-15, 15, 3000)] for y in (gap, gap + th)]
    P = np.vstack(P)
    return P + rng.normal(0, noise, P.shape)


@pytest.mark.parametrize("width", [100.0, 200.0, 300.0])
@pytest.mark.parametrize("noise", [0.0, 0.1, 0.3])
def test_the_tolerance_does_not_grow_with_the_part(width, noise):
    """直す前: 幅 200 mm では許しが 4 mm になり、雑音 0 でもすき間 0.3 mm の板を「空き」と言った。"""
    g = grasp.Grasp(np.zeros(3), np.array([0, 1.0, 0]), np.array([0, 0, -1.0]), width, 1.0, np.array([[0, -width / 2, 0], [0, width / 2, 0]]))
    hand = dict(gripper_width=width + 20, finger_len=25, tip_len=8, finger_width=10)
    for th in (0.5, 2.0):
        for gap in (0.3, 1.0, 2.0):
            assert grasp.collision_free(g, _wide(width, th, gap, noise, 1), **hand) is not True
    alone = [grasp.collision_free(g, _wide(width, 1.0, None, noise, s), **hand) for s in range(6)]
    assert alone.count(True) >= 4 and False not in alone


def test_a_tolerance_given_by_hand_is_used_and_what_it_hides_is_said():
    d = grasp.collision_free(_held(), _thin_scene("box", 0.001, 0.001, 0.0, 0), contact_tol=0.003, details=True, **HAND)
    assert d["free"] is True and d["n_within"] > 100 and "another surface 0.001" in d["note"]
    d = grasp.collision_free(_held(), _thin_scene("box", 0.001, None, 0.0, 0), contact_tol=0.003, details=True, **HAND)
    assert d["free"] is True and d["n_within"] == 0 and d["note"] == ""
    d = grasp.collision_free(_held(), _thin_scene("box", 0.001, None, 0.0002, 0), details=True, **HAND)
    assert d["blind_within"] == pytest.approx(0.00044, rel=0.2)


@pytest.mark.parametrize("noise", [0.0, 0.1])
def test_a_curved_part_with_few_points_is_not_taken_for_two_surfaces(noise):
    """断りすぎの見張り: 点が疎な円柱と球(1000 点)だけの場面。"""
    rng = np.random.default_rng(3)
    a = rng.uniform(0, 2 * np.pi, 1000)
    ball = rng.normal(size=(1000, 3))
    for P in (np.c_[20 * np.cos(a), 20 * np.sin(a), rng.uniform(-40, 40, 1000)],
              15 * ball / np.linalg.norm(ball, axis=1)[:, None]):
        P = P + rng.normal(0, noise, P.shape)
        g = grasp.sample_antipodal_grasps(P, n_samples=60, width_max=60)
        free = [grasp.collision_free(x, P, gripper_width=x.width + 15, finger_len=20, tip_len=8, finger_width=10) for x in g]
        assert free.count(True) >= 0.7 * len(g)


# --- カメラから見えない所(12/27、ITODD の実物で 66 件の「空き」が全部見えない所だった) ------------------ #
_K = np.array([[1500.0, 0, 640], [0, 1500, 480], [0, 0, 1]])


def _seen_box(x0, near=900.0, floor=1000.0, neighbour=None):
    """x0 を中心に幅 40 の箱(上の面が z = near)を、原点のカメラから見た深さの画像と点群。"""
    col, row = np.meshgrid(np.arange(1280.0) + (x0 / 920 * 1500), np.arange(960.0))
    K = _K.copy()
    K[0, 2] -= x0 / 920 * 1500                                  # 箱が画面の中央に来るよう、画像の中心だけをずらす
    a, b = (col - 640) / 1500, (row - 480) / 1500
    Z = np.full(a.shape, floor)
    side = np.where(a > 0, (x0 - 20) / np.where(a > 0, a, 1), 1e9)         # カメラに近い側の横の面
    Z = np.where((side > near) & (side < floor) & (np.abs(b * side) <= 50), side, Z)
    Z = np.where((np.abs(a * near - x0) <= 20) & (np.abs(b * near) <= 50), near, Z)
    if neighbour is not None:
        z, lo, hi = neighbour
        Z = np.where((a * z >= x0 + lo) & (a * z <= x0 + hi) & (np.abs(b * z) <= 50) & (Z > z), z, Z)
    r, c = np.mgrid[0:960:4, 0:1280:4]
    P = np.stack([a[r, c] * Z[r, c], b[r, c] * Z[r, c], Z[r, c]], axis=-1).reshape(-1, 3)
    g = grasp.Grasp(np.array([x0, 0, 920.0]), np.array([1.0, 0, 0]), np.array([0, 0, 1.0]), 40.0, 1.0,
                    np.array([[x0 - 20, 0, 920.0], [x0 + 20, 0, 920.0]]))
    return dict(depth=Z, K=K), P, g


_JAW = dict(gripper_width=60, finger_len=25, tip_len=20, finger_width=10, details=True)


def test_the_share_of_the_path_behind_the_part_is_right():
    view, P, g = _seen_box(0.0)
    d = grasp.collision_free(g, P, view=view, **_JAW)
    assert d["free"] is True and d["path"]["unseen"] < 0.02 and d["path"]["seen_empty"] > 0.95
    view, P, g = _seen_box(600.0)
    d = grasp.collision_free(g, P, view=view, **_JAW)
    # 答え: 遠い側の指の点 (x, z) は、z > 900 で、カメラからの線が上の面(x <= 620)を通る時に隠れる
    rng = np.random.default_rng(0)
    x, z = rng.uniform(620 + 0.8, 630, 200000), rng.uniform(895, 940, 200000)
    truth = np.mean((z > 900) & (x * 900 / z <= 620))
    assert 0.5 < truth < 1.0 and d["path"]["unseen"] == pytest.approx(truth, abs=0.06)
    assert d["path_fingers"][1]["unseen"] < 0.05                  # カメラに近い側の指は見えている
    assert d["free"] is True and "%.0f %%" % (100 * d["path"]["unseen"]) in d["view_note"]
    rough = grasp.collision_free(g, P, view=(0, 0, 0), **_JAW)    # 位置だけでも、ほぼ同じ
    assert rough["path"]["unseen"] == pytest.approx(truth, abs=0.15)


def test_max_unseen_is_the_only_thing_that_changes_the_answer():
    view, P, g = _seen_box(600.0)
    plain = grasp.collision_free(g, P, **_JAW)
    assert plain["free"] is True and plain["path"] is None and "nobody knows" in plain["view_note"]
    assert grasp.collision_free(g, P, view=view, max_unseen=1.0, **_JAW)["free"] is True
    d = grasp.collision_free(g, P, view=view, max_unseen=0.3, **_JAW)
    assert d["free"] is None and "did not see" in d["reason"]
    short = {k: v for k, v in _JAW.items() if k != "details"}
    assert grasp.collision_free(g, P, view=view, max_unseen=0.3, **short) is None
    view, P, g = _seen_box(0.0, neighbour=(905.0, 23.0, 40.0))    # 当たる物は、境に関わらず「当たる」のまま
    d = grasp.collision_free(g, P, view=view, max_unseen=0.0, **_JAW)
    assert d["free"] is False and d["path"]["occupied"] > 0


def test_holes_and_places_outside_the_picture_are_unseen():
    view, P, g = _seen_box(0.0)
    Z = view["depth"].copy()
    Z[:, 675:] = np.nan
    assert grasp.collision_free(g, P, view=dict(depth=Z, K=view["K"]), **_JAW)["path"]["unseen"] > 0.9
    Z = view["depth"][:, :660]
    d = grasp.collision_free(g, P, view=dict(depth=Z, K=view["K"]), **_JAW)
    assert d["path"]["unseen"] == 1.0 and min(f["unseen"] for f in d["path_fingers"]) < 0.05


def test_the_pose_of_the_camera_carries_the_view_to_another_frame():
    from scipy.spatial.transform import Rotation

    view, P, g = _seen_box(600.0)
    R, t = Rotation.from_rotvec([0.3, -0.7, 0.2]).as_matrix(), np.array([10.0, -400, 70])
    M = np.eye(4)
    M[:3, :3], M[:3, 3] = R, t
    h = grasp.Grasp(R @ g.center + t, R @ g.axis, R @ g.approach, g.width, 1.0, g.contacts @ R.T + t)
    a = grasp.collision_free(g, P, view=view, **_JAW)["path"]
    b = grasp.collision_free(h, P @ R.T + t, view=dict(view, pose=M), **_JAW)["path"]
    assert all(a[k] == pytest.approx(b[k], abs=0.02) for k in a)


def _from_above():
    """手先のカメラが作業台を見下ろす置き方(少し傾く)。``(view, 箱の近くの点群, 把持)``、点群は台の座標。"""
    from scipy.spatial.transform import Rotation

    view, P, g = _seen_box(0.0)
    M = np.eye(4)
    M[:3, :3], M[:3, 3] = Rotation.from_rotvec([np.pi + 0.1, 0.25, 0.1]).as_matrix(), [20.0, -30, 990]
    R, t = M[:3, :3], M[:3, 3]
    h = grasp.Grasp(R @ g.center + t, R @ g.axis, R @ g.approach, g.width, 1.0, g.contacts @ R.T + t)
    return dict(view, pose=M), P[np.abs(P[:, :2]).max(axis=1) < 200] @ R.T + t, h


def test_an_inverted_pose_and_the_k_of_another_image_size_are_refused():
    view, P, g = _from_above()
    assert grasp.collision_free(g, P, view=view, **_JAW)["view_match"] == 1.0
    small = _K * [[0.5], [0.5], [1.0]]
    box = P[np.linalg.norm(P - g.center, axis=1) < 90]           # 箱と、まわりの台(平らな台だけなら、K が違っても面に載る)
    for cloud, bad in ((P, dict(view, pose=np.linalg.inv(view["pose"]))), (box, dict(view, K=small))):
        with pytest.raises(ValueError, match="not its inverse"):
            grasp.collision_free(g, cloud, view=bad, **_JAW)
        with pytest.raises(ValueError, match="K belongs"):
            grasp.collision_free(g, cloud, view=bad, max_unseen=1.0, **{**_JAW, "details": False})


def test_a_cloud_merged_from_several_views_can_still_be_used():
    view, P, g = _from_above()
    under = P - [0.0, 0, 150.0]                                  # この画像には写らない、別の向きからの点
    both = np.vstack([P, under, under, under])
    with pytest.raises(ValueError, match="min_match"):
        grasp.collision_free(g, both, view=view, **_JAW)
    d = grasp.collision_free(g, both, view=dict(view, min_match=0.2), **_JAW)
    assert d["view_match"] == pytest.approx(0.25, abs=0.02) and "25 %" in d["view_note"]
    two = np.vstack([P, under[::2]])                             # 境より上でも、低ければ知らせる
    assert "of the cloud lies on the surface" in grasp.collision_free(g, two, view=view, **_JAW)["view_note"]
    with pytest.warns(UserWarning, match="of the cloud lies"):
        grasp.collision_free(g, two, view=view, max_unseen=1.0, **{**_JAW, "details": False})
    with pytest.raises(ValueError, match="0 to 1"):
        grasp.collision_free(g, P, view=dict(view, min_match=20), **_JAW)


@pytest.mark.parametrize("bad,word", [
    (dict(view=(0, 0)), "position"), (dict(view=dict(depth=np.ones((4, 4)))), "depth, K"), (dict(max_unseen=0.5), "needs view"),
    (dict(view=dict(depth=np.ones((4, 4)), K=np.eye(3), Pose=1)), "Pose"),
    (dict(view=dict(depth=np.full((960, 1280), 0.9), K=_K)), "units"), (dict(view=(0, 0, 0), max_unseen=30), "0 to 1"),
    (dict(view=dict(depth=np.ones((4, 4)), K=_K, pose=np.ones((4, 4)))), "pose")])
def test_a_view_that_cannot_be_right_is_refused(bad, word):
    _, P, g = _seen_box(0.0)
    with pytest.raises(ValueError, match=word):
        grasp.collision_free(g, P, **_JAW, **bad)
