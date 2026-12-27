# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""座標の木(posetree)。真値 = scipy の回転、直接の行列の積、モンテカルロ。"""
import numpy as np
import pytest
from scipy.spatial.transform import Rotation

import posetree as pt


def T(angles_deg, t):
    M = np.eye(4)
    M[:3, :3] = Rotation.from_euler("xyz", angles_deg, degrees=True).as_matrix()
    M[:3, 3] = t
    return M


HAND, CAM, PART = T([170, 5, 30], [600, 100, 400]), T([2, -3, 91], [30, -20, 80]), T([20, -35, 50], [40, 25, 350])


def link(M, of, seen_from, **kw):
    return pt.frame_pose(M, of=of, seen_from=seen_from, layout="matrix", unit=kw.pop("unit", "mm"), **kw)


def chain(**kw):
    return [link(HAND, "hand", "base", **kw), link(CAM, "camera", "hand", **kw), link(PART, "part", "camera", **kw)]


# --- 姿勢 1 つ -------------------------------------------------------------------- #
def test_the_way_back_and_every_layout():
    p = link(PART, "part", "camera")
    ways = [("matrix", {}), ("rotation_translation", {})]
    ways += [(a, dict(quaternion=q)) for a in ("translation_quaternion", "quaternion_translation") for q in ("wxyz", "xyzw")]
    ways += [(a, dict(angle_unit=u)) for a in ("translation_rotvec", "rotvec_translation") for u in ("deg", "rad")]
    ways += [(a, dict(order=o, angle_unit=u)) for a in ("translation_euler", "euler_translation")
             for o in ("xyz", "XYZ", "zyx", "ZXZ") for u in ("deg", "rad")]
    for layout, kw in ways:
        v = pt.frame_pose_as(p, layout, unit="m", **kw)
        q = pt.frame_pose(v, of="part", seen_from="camera", layout=layout, unit="m", **kw)
        assert q["matrix"][:3, :3] == pytest.approx(PART[:3, :3], abs=1e-12), (layout, kw)
        assert q["matrix"][:3, 3] * 1000 == pytest.approx(PART[:3, 3], rel=2.3e-10)


def test_the_layouts_are_those_of_the_other_functions():
    import pose_graph
    import pose_quat
    import transforms

    p = link(PART, "part", "camera")
    e = dict(order="xyz", angle_unit="rad")
    assert pt.frame_pose_as(p, "translation_euler", unit="mm", **e) == pytest.approx(pose_quat.hom_mat3d_to_pose_local(PART))
    assert pt.frame_pose_as(p, "euler_translation", unit="mm", **e) == pytest.approx(transforms.hom_mat3d_to_pose(PART))
    r = pt.frame_pose_as(p, "rotvec_translation", unit="mm", angle_unit="rad")
    assert pose_graph.rvec_to_R(r[:3]) == pytest.approx(PART[:3, :3], abs=1e-12)
    q = pt.frame_pose_as(p, "quaternion_translation", unit="mm", quaternion="wxyz")
    assert np.asarray(pose_quat.quat_to_hom_mat3d(q[:4]))[:3, :3] == pytest.approx(PART[:3, :3], abs=1e-12)


@pytest.mark.parametrize("change,word", [
    (dict(of=None), "of must be"), (dict(seen_from=None), "seen_from must be"), (dict(seen_from="part"), "both"),
    (dict(layout=None), "layout"), (dict(unit=None), "unit"), (dict(unit="inch"), "unit"),
    (dict(quaternion=None), "w first"), (dict(order="xyz"), "no meaning"), (dict(sd_axis_length=1.0), "both"),
    (dict(sd_axis_length=-1.0, sd_axis_deg=0), ">= 0"), (dict(covariance=np.eye(6)), "covariance_axes"),
    (dict(value=[1, 2, 3, 1, 1, 0, 0]), "length"), (dict(value=[1, 2, 3, 1, 0, 0]), "shape"),
])
def test_what_is_not_said_is_refused(change, word):
    kw = dict(value=[1, 2, 3, 1, 0, 0, 0], of="part", seen_from="camera", layout="translation_quaternion", unit="mm",
              quaternion="wxyz")
    pt.frame_pose(**kw)
    with pytest.raises(ValueError, match=word):
        pt.frame_pose(**{**kw, **change})


def test_angles_need_their_order_and_unit():
    kw = dict(of="a", seen_from="b", layout="translation_euler", unit="m")
    with pytest.raises(ValueError, match="angle_unit"):
        pt.frame_pose(np.zeros(6), order="xyz", **kw)
    for bad in (None, "xyy", "xYz"):
        with pytest.raises(ValueError, match="order"):
            pt.frame_pose(np.zeros(6), angle_unit="deg", order=bad, **kw)


def test_matrices_that_are_not_a_pose():
    mirror, scale, last = PART.copy(), PART.copy(), PART.T
    mirror[:3, 0] *= -1
    scale[:3, :3] *= 1.01
    for M, word in ((mirror, "mirrors"), (scale, "not a rotation"), (last, "last row"), (PART * np.nan, "finite")):
        with pytest.raises(ValueError, match=word):
            link(M, "part", "camera")
    rounded = link(np.round(PART, 5), "part", "camera")["matrix"][:3, :3]     # 丸めの分は近い回転に直す
    assert rounded @ rounded.T == pytest.approx(np.eye(3), abs=1e-14)


def test_the_rotation_tolerance_only_accepts_or_refuses():
    coarse = PART.copy()
    coarse[:3, :3] = np.round(PART[:3, :3], 2)                 # 小数 2 桁まで丸めた行列
    with pytest.raises(ValueError, match="not a rotation"):
        link(coarse, "part", "camera")
    a, b = (link(coarse, "part", "camera", rotation_tol=t)["matrix"] for t in (0.02, 0.04))
    assert np.array_equal(a, b)
    assert np.abs(a[:3, :3] - PART[:3, :3]).max() < 0.01


def test_gimbal_lock_is_refused_on_the_way_out():
    p = link(T([0, 90, 20], [0, 0, 0]), "a", "b")
    with pytest.raises(ValueError, match="gimbal"):
        pt.frame_pose_as(p, "translation_euler", unit="mm", order="xyz", angle_unit="deg")
    for order, angles in (("XYZ", [10, 90, 20]), ("zxz", [10, 0, 20])):
        p = pt.frame_pose([0, 0, 0] + angles, of="a", seen_from="b", unit="m", layout="translation_euler", order=order,
                          angle_unit="deg")
        with pytest.raises(ValueError, match="gimbal"):
            pt.frame_pose_as(p, "translation_euler", unit="mm", order=order, angle_unit="deg")


# --- よその関数の答え --------------------------------------------------------------- #
def test_answers_of_other_functions_go_in_as_they_are():
    import calib
    import camera
    from types import SimpleNamespace

    rng = np.random.default_rng(0)
    A = [T(rng.uniform(-40, 40, 3), rng.uniform(-200, 200, 3)) for _ in range(6)]
    world = T([1, 2, 3], [500, 0, 0])
    B = [np.linalg.inv(world) @ a @ CAM for a in A]                           # カメラを板から見た姿勢(PnP の答えの逆)
    X = calib.hand_eye_calibration(A, B)
    K = np.array([[900.0, 0, 320], [0, 900, 240], [0, 0, 1]])
    P = rng.uniform(-40, 40, (12, 3))
    uv = camera.project_points(P, K, PART[:3, :3], PART[:3, 3])[0]
    seen = dict(of="part", seen_from="camera", layout="rotation_translation", unit="mm")
    hand_eye = pt.frame_pose(X, of="camera", seen_from="hand", layout="matrix", unit="mm")
    found = {"R": PART[:3, :3], "t": PART[:3, 3], "found": True}
    for value in (camera.solve_pnp(P, uv, K), found, SimpleNamespace(R=PART[:3, :3], t=PART[:3, 3], unit="mm")):
        tree = pt.frame_tree([link(HAND, "hand", "base"), hand_eye, pt.frame_pose(value, **seen)], unit="mm")
        got = pt.frame_lookup(tree, of="part", seen_from="base")["matrix"]
        assert got == pytest.approx(HAND @ CAM @ PART, abs=1e-4)
    with pytest.raises(ValueError, match="not found.*contradicts"):
        pt.frame_pose({**found, "found": False, "reason": "the scene contradicts"}, **seen)
    with pytest.raises(ValueError, match="its unit is 'm'"):
        pt.frame_pose(SimpleNamespace(R=np.eye(3), t=np.zeros(3), unit="m"), **seen)


# --- 木 ------------------------------------------------------------------------- #
def test_any_direction_any_order_any_unit():
    cam = pt.frame_pose_as(link(np.linalg.inv(CAM), "hand", "camera"), "matrix", unit="m")
    poses = [link(PART, "part", "camera"), link(cam, "hand", "camera", unit="m"), link(HAND, "hand", "base")]
    for order in ([0, 1, 2], [2, 0, 1], [1, 2, 0]):
        tree = pt.frame_tree([poses[i] for i in order], unit="cm")
        a = pt.frame_lookup(tree, of="part", seen_from="base")
        S = np.diag([1, 1, 1, 1.0])
        S[:3, 3] = 0.1 * (HAND @ CAM @ PART)[:3, 3]
        assert a["matrix"][:3, 3] == pytest.approx(S[:3, 3], rel=2.3e-10)
        assert a["matrix"][:3, :3] == pytest.approx((HAND @ CAM @ PART)[:3, :3], abs=1e-12)
        assert a["path"] == ["base", "hand", "camera", "part"]
        b = pt.frame_lookup(tree, of="base", seen_from="part")
        assert a["matrix"] @ b["matrix"] == pytest.approx(np.eye(4), abs=1e-12)
    same = pt.frame_lookup(tree, of="hand", seen_from="hand")
    assert np.array_equal(same["matrix"], np.eye(4)) and same["sd_total_length"] == 0.0


def test_not_connected_and_unknown_names():
    tree = pt.frame_tree([link(HAND, "hand", "base"), link(PART, "part", "camera")], unit="mm")
    with pytest.raises(ValueError, match="not connected.*'camera'"):
        pt.frame_lookup(tree, of="part", seen_from="base")
    with pytest.raises(ValueError, match="no frame is called 'tool'"):
        pt.frame_lookup(tree, of="tool", seen_from="base")


def test_a_loop_or_a_pair_given_twice():
    off = T([0, 0, 1], [3, 4, 0])
    loop = chain() + [link(HAND @ CAM @ PART @ off, "part", "base")]
    with pytest.raises(ValueError, match="closes a loop through base - hand - camera - part.*differ by 5 mm and 1 deg"):
        pt.frame_tree(loop, unit="mm")
    tree = pt.frame_tree(loop, unit="mm", on_mismatch="report")
    (m,) = tree["mismatches"]
    assert (m["of"], m["seen_from"], m["through"]) == ("part", "base", ["base", "hand", "camera", "part"])
    assert (m["length"], m["deg"]) == (pytest.approx(5.0), pytest.approx(1.0))
    a = pt.frame_lookup(tree, of="part", seen_from="base")
    assert a["matrix"] == pytest.approx(HAND @ CAM @ PART) and "disagree" in a["note"]

    twice = [link(CAM, "camera", "hand"), link(np.linalg.inv(CAM @ off), "hand", "camera")]
    with pytest.raises(ValueError, match="given twice.*differ by 5 mm and 1 deg"):
        pt.frame_tree(twice, unit="mm")
    assert pt.frame_tree(twice, unit="mm", on_mismatch="report")["mismatches"][0]["length"] == pytest.approx(5.0)
    # 同じ値なら 1 つに。誤差は言っている方
    both = [link(CAM, "camera", "hand"), link(np.linalg.inv(CAM), "hand", "camera", sd_axis_length=1, sd_axis_deg=0)]
    tree = pt.frame_tree(both, unit="mm")
    assert len(tree["links"]) == 1 and tree["links"][0]["samples"][0]["covariance"] is not None


# --- 誤差 ------------------------------------------------------------------------ #
def random_cov(rng, sd):
    A = rng.normal(size=(6, 6))
    C = A @ A.T
    d = np.sqrt(np.diag(C))
    return C / np.outer(d, d) * np.outer(sd, sd)


def shake(M, C, rng, n):
    e = rng.multivariate_normal(np.zeros(6), C, n)
    out = np.repeat(M[None], n, 0)
    out[:, :3, :3] = Rotation.from_rotvec(e[:, 3:]).as_matrix() @ M[:3, :3]
    out[:, :3, 3] += e[:, :3]
    return out


@pytest.mark.parametrize("backwards", [False, True])
def test_the_error_of_the_chain_against_monte_carlo(backwards):
    """相関のある共分散 3 つ・逆向きのつなぎ 1 つ。60,000 回ふって比べる(標準偏差の統計の誤差は約 0.3 %)。"""
    rng = np.random.default_rng(5)
    sds = [np.r_[np.full(3, 0.1), np.full(3, np.radians(0.02))], np.r_[np.full(3, 0.4), np.full(3, np.radians(0.1))],
           np.r_[0.3, 0.3, 1.0, np.radians([0.4, 0.4, 0.2])]]
    Ms, Cs = [HAND, np.linalg.inv(CAM), PART], [random_cov(rng, s) for s in sds]
    kw = lambda C: dict(covariance=C, covariance_axes="seen_from")            # noqa: E731
    tree = pt.frame_tree([link(Ms[0], "hand", "base", **kw(Cs[0])), link(Ms[1], "hand", "camera", **kw(Cs[1])),
                          link(Ms[2], "part", "camera", **kw(Cs[2]))], unit="mm")
    n = 60_000
    S = [shake(M, C, rng, n) for M, C in zip(Ms, Cs)]
    all_ = S[0] @ np.linalg.inv(S[1]) @ S[2]
    of, seen = ("base", "part") if backwards else ("part", "base")
    if backwards:
        all_ = np.linalg.inv(all_)
    a = pt.frame_lookup(tree, of=of, seen_from=seen)
    e = np.c_[all_[:, :3, 3] - a["matrix"][:3, 3],
              Rotation.from_matrix(all_[:, :3, :3] @ a["matrix"][:3, :3].T).as_rotvec()]
    C = e.T @ e / n
    d = np.sqrt(np.diag(C))
    assert np.sqrt(np.diag(a["covariance"])) == pytest.approx(d, rel=0.015)
    assert a["covariance"] / np.outer(d, d) == pytest.approx(C / np.outer(d, d), abs=0.02)
    assert a["sd_total_length"] == pytest.approx(np.sqrt((e[:, :3] ** 2).sum(1).mean()), rel=0.01)
    assert a["sd_total_deg"] == pytest.approx(np.degrees(np.sqrt((e[:, 3:] ** 2).sum(1).mean())), rel=0.01)


def test_the_largest_part_is_named_with_its_lever():
    """傾き 0.1 度でも、先が 1000 mm あれば 1 軸 1.75 mm。位置に一番効くのは台の側の傾き。"""
    straight = lambda z: T([0, 0, 0], [0, 0, z])                              # noqa: E731
    tree = pt.frame_tree([link(straight(500), "hand", "base", sd_axis_length=0.0, sd_axis_deg=0.1),
                          link(straight(1000), "camera", "hand", sd_axis_length=0.5, sd_axis_deg=0.0),
                          link(straight(0), "part", "camera", sd_axis_length=0.0, sd_axis_deg=0.2)], unit="mm")
    a = pt.frame_lookup(tree, of="part", seen_from="base")
    lever = 1000 * np.radians(0.1)
    assert a["sd_axis_length"] == pytest.approx([np.hypot(lever, 0.5)] * 2 + [0.5])
    assert a["main_link_length"] == ("hand", "base") and a["main_link_deg"] == ("part", "camera")
    assert a["by_link"][0]["sd_total_length"] == pytest.approx(lever * np.sqrt(2))
    # 台に近い座標をたずねれば、傾きは効かない
    assert pt.frame_lookup(tree, of="hand", seen_from="base")["sd_total_length"] == 0.0


def test_covariance_axes():
    C = np.diag([1.0, 4, 9, 1e-4, 4e-4, 9e-4])
    turned = T([0, 0, 90], [0, 0, 0])
    p = link(turned, "a", "b", covariance=C, covariance_axes="of")
    assert np.diag(p["covariance"]) == pytest.approx([4.0, 1, 9, 4e-4, 1e-4, 9e-4])
    with pytest.raises(ValueError, match="negative"):
        link(turned, "a", "b", covariance=-C, covariance_axes="of")


def test_an_unknown_error_stays_unknown():
    poses = chain(sd_axis_length=0.3, sd_axis_deg=0.05)
    poses[1] = link(CAM, "camera", "hand")
    a = pt.frame_lookup(pt.frame_tree(poses, unit="mm"), of="part", seen_from="base")
    assert a["covariance"] is None and a["sd_total_length"] is None and a["sd_total_deg"] is None and a["main_link_length"] is None
    assert a["unknown_links"] == [("camera", "hand")] and "'camera' seen from 'hand' is unknown" in a["note"]
    exact = list(poses)
    exact[1] = link(CAM, "camera", "hand", sd_axis_length=0, sd_axis_deg=0)
    b = pt.frame_lookup(pt.frame_tree(exact, unit="mm"), of="part", seen_from="base")
    assert a["known_sd_total_length"] == pytest.approx(b["sd_total_length"]) and b["sd_total_length"] > 0
    # 答えを次の木に入れても、不明は不明のまま
    again = pt.frame_tree([a, link(np.eye(4), "tip", "part", sd_axis_length=0, sd_axis_deg=0)], unit="mm")
    assert pt.frame_lookup(again, of="tip", seen_from="base")["covariance"] is None


# --- 時刻 ------------------------------------------------------------------------ #
def moving(times, **kw):
    return [link(T([0, 0, 90 * t], [100 * t, 0, 0]), "hand", "base", time=t, **kw) for t in times]


def test_between_two_times_and_never_outside():
    tree = pt.frame_tree(moving([1.0, 0.0], sd_axis_length=1, sd_axis_deg=0) + [link(CAM, "camera", "hand")], unit="mm", root="base")
    a = pt.frame_lookup(tree, of="hand", seen_from="base", time=0.25)
    assert a["matrix"] == pytest.approx(T([0, 0, 22.5], [25, 0, 0]), abs=1e-12)
    assert a["sd_axis_length"] == pytest.approx([1, 1, 1])                    # 誤差は間で小さくならない
    assert pt.frame_lookup(tree, of="hand", seen_from="base", time=1.0)["matrix"] == pytest.approx(T([0, 0, 90], [100, 0, 0]))
    for t, far in ((-0.5, "0.5"), (1.25, "0.25")):
        with pytest.raises(ValueError, match=far + " s outside"):
            pt.frame_lookup(tree, of="camera", seen_from="base", time=t)
    with pytest.raises(ValueError, match="say the time"):
        pt.frame_lookup(tree, of="camera", seen_from="base")
    assert pt.frame_lookup(tree, of="camera", seen_from="hand")["time"] is None   # 動かない道には時刻は要らない


def test_gaps_half_turns_and_mixed_times():
    with pytest.raises(ValueError, match="longer than max_gap"):
        pt.frame_lookup(pt.frame_tree(moving([0, 1]), unit="mm", root="base", max_gap=0.1), of="hand", seen_from="base", time=0.5)
    with pytest.raises(ValueError, match="180 deg"):
        pt.frame_lookup(pt.frame_tree(moving([0, 2]), unit="mm", root="base"), of="hand", seen_from="base", time=0.5)
    with pytest.raises(ValueError, match="with and without"):
        pt.frame_tree(moving([0, 1]) + [link(HAND, "hand", "base")], unit="mm", root="base")
    with pytest.raises(ValueError, match="twice for the time"):
        pt.frame_tree(moving([0, 1, 1]), unit="mm", root="base")
    closing = [link(CAM, "camera", "hand"), link(HAND, "camera", "base")]
    with pytest.raises(ValueError, match="moving frames"):
        pt.frame_tree(moving([0, 1]) + closing, unit="mm", root="base", on_mismatch="report")


def test_inputs_are_not_changed_and_wrong_types_are_refused():
    p = link(PART, "part", "camera", sd_axis_length=1, sd_axis_deg=1)
    before = p["matrix"].copy(), p["covariance"].copy()
    a = pt.frame_lookup(pt.frame_tree([p], unit="m"), of="camera", seen_from="part")
    a["matrix"][:] = 0
    assert np.array_equal(p["matrix"], before[0]) and np.array_equal(p["covariance"], before[1])
    for call in (lambda: pt.frame_tree([PART], unit="mm"), lambda: pt.frame_tree([], unit="mm"),
                 lambda: pt.frame_lookup({}, of="a", seen_from="b"), lambda: pt.frame_tree([p])):
        with pytest.raises(ValueError):
            call()


# --- 独立の点検(12/27)で見つかった物 ------------------------------------------------------ #
def test_a_motion_does_not_depend_on_the_direction_or_the_order_it_was_given_in():
    """直す前: 台から見た手先で渡すと (500, 150)、逆向きで渡すと (459.6, 106.1)。"""
    A, B = T([0, 0, 0], [500, 0, 0]), T([0, 0, 90], [500, 300, 0])
    kw = dict(sd_axis_length=0.1, sd_axis_deg=0.05)
    there = [link(A, "hand", "base", time=0.0, **kw), link(B, "hand", "base", time=1.0, **kw)]
    back = [pt.frame_pose(pt._inverse(p["matrix"]), of="base", seen_from="hand", layout="matrix", unit="mm",
                          time=p["time"], covariance=pt._sample(p, "mm", True)["covariance"],
                          covariance_axes="seen_from") for p in there]
    for given in (there, back, [there[0], back[1]], [back[1], there[0]], [back[0], there[1]], there[::-1]):
        a = pt.frame_lookup(pt.frame_tree(given, unit="mm", root="base"), of="hand", seen_from="base", time=0.5)
        assert a["matrix"] == pytest.approx(T([0, 0, 45], [500, 150, 0]), abs=1e-9)
        assert a["covariance"] == pytest.approx(np.diag([0.01] * 3 + [np.radians(0.05) ** 2] * 3), abs=1e-12)
    far = [link(CAM, "camera", "cart"), link(np.linalg.inv(CAM), "cart", "base")] + back        # 動かない側が先にある
    assert pt.frame_lookup(pt.frame_tree(far, unit="mm", root="camera"), of="hand", seen_from="base",
                           time=0.5)["matrix"][:3, 3] == pytest.approx([500, 150, 0])


def test_a_moving_frame_needs_the_root():
    two = [link(np.eye(4), "hand", "base", time=0.0), link(CAM, "hand", "base", time=1.0)]
    with pytest.raises(ValueError, match="Say root"):
        pt.frame_tree(two, unit="mm")
    with pytest.raises(ValueError, match="no frame is called 'world'"):
        pt.frame_tree(two, unit="mm", root="world")
    with pytest.raises(ValueError, match="not connected to the root 'table'"):
        pt.frame_tree(two + [link(CAM, "part", "table")], unit="mm", root="table")


def test_the_same_pose_the_other_way_round_is_the_same_pose():
    rng = np.random.default_rng(0)
    for _ in range(20):
        p = link(T(rng.uniform(-80, 80, 3), rng.normal(size=3) * 500), "a", "b", sd_axis_length=0.1, sd_axis_deg=0.05)
        q = pt.frame_lookup(pt.frame_tree([p], unit="mm"), of="b", seen_from="a")
        assert len(pt.frame_tree([p, q], unit="mm")["links"]) == 1
    other = link(p["matrix"], "a", "b", sd_axis_length=0.1001, sd_axis_deg=0.05)
    with pytest.raises(ValueError, match="different errors"):
        pt.frame_tree([other, q], unit="mm")


def test_the_error_per_axis_can_be_given_back():
    p = link(CAM, "a", "b", sd_axis_length=1, sd_axis_deg=2)
    a = pt.frame_lookup(pt.frame_tree([p], unit="mm"), of="a", seen_from="b")
    assert a["sd_total_length"] == pytest.approx(np.sqrt(3)) and a["sd_axis_length"] == pytest.approx([1, 1, 1])
    q = link(a["matrix"], "a", "b", sd_axis_length=a["sd_axis_length"], sd_axis_deg=a["sd_axis_deg"])
    assert q["covariance"] == pytest.approx(p["covariance"])


def test_an_interpolation_over_a_gap_is_said():
    two = [link(np.eye(4), "hand", "base", time=0.0), link(CAM, "hand", "base", time=3600.0)]
    where = dict(of="hand", seen_from="base")
    tree = pt.frame_tree(two, unit="mm", root="base")
    assert "gap of 3600 s" in pt.frame_lookup(tree, time=1800.0, **where)["note"]
    assert "gap" not in pt.frame_lookup(tree, time=0.0, **where)["note"]
    limited = pt.frame_tree(two, unit="mm", root="base", max_gap=4000)
    assert "gap" not in pt.frame_lookup(limited, time=1800.0, **where)["note"]


def test_a_loop_that_closes_exactly_is_not_a_disagreement():
    loop = [link(CAM, "camera", "hand"), link(PART, "part", "camera"), link(CAM @ PART, "part", "hand")]
    tree = pt.frame_tree(loop, unit="mm", on_mismatch="report")
    assert tree["mismatches"] == [] and "disagree" not in pt.frame_lookup(tree, of="part", seen_from="hand")["note"]


@pytest.mark.parametrize("tol", [float("nan"), -1.0, 5.0])
def test_a_tolerance_that_checks_nothing_is_refused(tol):
    with pytest.raises(ValueError, match="rotation_tol"):
        pt.frame_pose(np.diag([1.5, 1.5, 1.5, 1]), of="a", seen_from="b", layout="matrix", unit="mm", rotation_tol=tol)


@pytest.mark.parametrize("sd", [(0, 0.1), (0.1, 0), (0, 0), (0.001, 5), ((0, 1, 0), (0, 0, 0.1))])
def test_the_other_way_round_with_no_error_in_one_part(sd):
    """直す前: 位置の誤差 0・角の誤差ありで、必ず「違う誤差」と断った。"""
    rng = np.random.default_rng(1)
    for _ in range(30):
        p = link(T(rng.uniform(-80, 80, 3), rng.normal(size=3) * 500), "a", "b", sd_axis_length=sd[0], sd_axis_deg=sd[1])
        q = pt.frame_lookup(pt.frame_tree([p], unit="mm"), of="b", seen_from="a")
        assert len(pt.frame_tree([p, q], unit="mm")["links"]) == 1
    if sd == (0, 0.1):
        with pytest.raises(ValueError, match="different errors"):
            pt.frame_tree([q, link(p["matrix"], "a", "b", sd_axis_length=0.001, sd_axis_deg=0.1)], unit="mm")


# --- 1.3.7 の点検で見つかった物 ----------------------------------------------------------- #
def cov6(C, **kw):
    return link(np.eye(4), "a", "b", covariance=C, covariance_axes="seen_from", **kw)["covariance"]


@pytest.mark.parametrize("scale", [1.0, 1e-8, 1e6])
@pytest.mark.parametrize("i,j", [(0, 1), (3, 5), (2, 4)])
def test_a_covariance_with_a_negative_variance_is_refused(i, j, scale):
    """直す前: 対角 1・相関 1.0000005 を受け取り、その向きの不確かさを 0 と見せた。"""
    for over in (5e-7, 1e-3):
        C = np.eye(6)
        C[i, j] = C[j, i] = 1.0 + over
        with pytest.raises(ValueError, match="negative variance"):
            cov6(C * scale)
    C = np.eye(6)
    C[i, i] = -1e-3
    with pytest.raises(ValueError, match="negative variance"):
        cov6(C * scale)


def test_the_rounding_of_a_covariance_passes_and_leaves_no_negative_variance():
    rng, clipped = np.random.default_rng(0), 0
    for k in range(200):
        A = rng.normal(size=(6, 1 + k % 6)) * np.repeat([10.0 ** rng.uniform(-3, 3), 10.0 ** rng.uniform(-5, 0)], 3)[:, None]
        for C in (A @ A.T, (A @ A.T).astype(np.float32)):                       # 階数の足りない物は、丸めで負に落ちる
            got, C = cov6(C), np.asarray(C, float)
            s = np.sqrt(np.diag(C))
            assert np.linalg.eigvalsh(got / np.outer(s, s))[0] > -2e-14 and np.abs((got - C) / np.outer(s, s)).max() < 1e-6
            clipped += not np.array_equal(got, 0.5 * (C + C.T))
    assert clipped > 50
    C = np.diag([1.0, 1.0, -1e-16, 1e-6, 1e-6, 0.0])                            # 誤差の無い軸に残った屑
    assert cov6(C)[2, 2] >= 0
    assert np.array_equal(cov6(np.diag([1.0, 0, 0, 0, 0, 0])), np.diag([1.0, 0, 0, 0, 0, 0]))


def test_the_answer_of_a_lookup_can_always_be_given_back():
    for k in range(60):
        rng = np.random.default_rng(k)
        A = T(rng.uniform(-90, 90, 3), rng.uniform(-3000, 3000, 3))
        a = link(A, "a", "b", sd_axis_length=0 if k % 2 else 1e-4, sd_axis_deg=[0.5, 0, 0])
        r = pt.frame_lookup(pt.frame_tree([a], unit="mm"), of="b", seen_from="a")
        back = link(r["matrix"], "b", "a", covariance=r["covariance"], covariance_axes="seen_from")
        again = pt.frame_lookup(pt.frame_tree([back], unit="mm"), of="a", seen_from="b")
        assert again["sd_axis_deg"] == pytest.approx([0.5, 0, 0], abs=1e-6)
        link(again["matrix"], "a", "b", covariance=again["covariance"], covariance_axes="seen_from")


@pytest.mark.parametrize("order", ["xyz", "zyx", "XYZ", "ZYX", "yzx", "zxz", "ZYZ"])
def test_angles_close_to_the_gimbal_lock_are_given_as_long_as_they_are_determined(order):
    """直す前: 89.99995 度を特異と言って断った。"""
    lock = 0.0 if order[0] == order[2] else 90.0
    away = 1.0 if lock == 0 else -1.0
    kw = dict(unit="mm", order=order, angle_unit="deg")
    for off in (5e-5, 1e-4, 1e-2, 3.0):
        want = [20.0, lock + away * off, -30.0]
        p = link(np.eye(4), "a", "b")
        p["matrix"][:3, :3] = Rotation.from_euler(order, want, degrees=True).as_matrix()
        got = pt.frame_pose_as(p, "euler_translation", **kw)[:3]
        assert got == pytest.approx(want, abs=1e-6)
        assert Rotation.from_euler(order, got, degrees=True).as_matrix() == pytest.approx(p["matrix"][:3, :3], abs=1e-14)
    p["matrix"][:3, :3] = Rotation.from_euler(order, [20.0, lock, -30.0], degrees=True).as_matrix()
    for M in (p["matrix"], p["matrix"].astype(np.float32)):                     # 単精度で持っていた特異な姿勢も、丸めを角と読まない
        with pytest.raises(ValueError, match="gimbal"):
            pt.frame_pose_as(link(M, "a", "b"), "euler_translation", **kw)


@pytest.mark.parametrize("order", ["xyz", "ZYX", "zxz"])
def test_the_uncertainty_of_the_angles_near_the_gimbal_lock_is_said(order):
    import warnings
    mid = 1.0 if order == "zxz" else 89.0
    M = np.eye(4)
    M[:3, :3] = Rotation.from_euler(order, [20, mid, -30], degrees=True).as_matrix()
    kw = dict(layout="euler_translation", unit="mm", order=order, angle_unit="deg")
    with pytest.warns(RuntimeWarning, match="1 deg from the gimbal lock"):
        a = pt.frame_pose_as(link(M, "a", "b", sd_axis_length=0, sd_axis_deg=0.5), **kw)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        for more in ({}, dict(sd_axis_length=0, sd_axis_deg=0.01)):
            assert np.array_equal(pt.frame_pose_as(link(M, "a", "b", **more), **kw), a)
    C = np.diag(np.radians([0.02, 0.05, 0.03]) ** 2)                            # 1 次の式をモンテカルロで
    e = np.random.default_rng(0).normal(size=(40000, 3)) * np.sqrt(np.diag(C))
    seen = Rotation.from_matrix(Rotation.from_rotvec(e).as_matrix() @ M[:3, :3]).as_euler(order, degrees=True).std(0)
    k = order.lower() if order.islower() else order.lower()[::-1]
    full = np.zeros((6, 6))
    full[3:, 3:] = C
    said = pt._euler_sd(k, Rotation.from_matrix(M[:3, :3]).as_euler(k), full)
    assert (said if order.islower() else said[::-1]) == pytest.approx(seen, rel=0.04)
