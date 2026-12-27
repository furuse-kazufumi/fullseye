# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""pose の型と補間: 黙って違う答えを返さない事。真値は scipy の回転。"""
import warnings

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

import pose_quat as pq

TYPES = ("xyz", "abg", "gba", "rodriguez")


def _matrix(numbers, kind):
    """scipy だけで作る真値。HALCON の gba は R = Rx Ry Rz(動く軸の XYZ)、abg は R = Rz Ry Rx(固定の軸の xyz)。"""
    r = np.asarray(numbers, float)
    if kind == "rodriguez":
        n = np.linalg.norm(r)
        return Rotation.from_rotvec(r / n * 2 * np.arctan(n) if n else r).as_matrix()
    return Rotation.from_euler("XYZ" if kind == "gba" else "xyz", r).as_matrix()


@pytest.mark.parametrize("a", TYPES)
@pytest.mark.parametrize("b", TYPES)
def test_the_numbers_change_and_the_motion_does_not(a, b):
    rng = np.random.default_rng(0)
    for _ in range(50):
        p = np.r_[rng.normal(size=3), rng.uniform(-1.4, 1.4, 3)]
        out = pq.convert_pose_type(p, b, from_order=a)
        assert out["type"] == b and np.array_equal(out["pose"][:3], p[:3])
        assert _matrix(out["pose"][3:], b) == pytest.approx(_matrix(p[3:], a), abs=1e-12)
        back = pq.convert_pose_type(out, a)                    # 辞書は自分の型を言う
        assert _matrix(back["pose"][3:], a) == pytest.approx(_matrix(p[3:], a), abs=1e-12)
        if {a, b} <= {"xyz", "abg"}:
            assert np.array_equal(out["pose"], p)              # 既定の答えは前と同じ


def test_the_two_poses_of_the_halcon_manual_are_one_motion():
    """手引きの例: (30, 90, 54) と (17, 90, 67) は 'gba' では同じ回転(特異な所)。"""
    a, b = (pq.convert_pose_type(np.r_[0, 0, 0, np.radians(v)], "abg", from_order="gba")["pose"]
            for v in ((30, 90, 54), (17, 90, 67)))
    assert pq.pose_to_hom_mat3d_local(a) == pytest.approx(pq.pose_to_hom_mat3d_local(b), abs=1e-12)
    assert _matrix(np.radians([30, 90, 54]), "gba") == pytest.approx(pq.pose_to_hom_mat3d_local(a)[:3, :3], abs=1e-12)


def test_what_cannot_be_converted_is_refused():
    p = [0, 0, 0, 0.1, 0.2, 0.3]
    for bad in ("zyx", "quaternion", None, 0):
        with pytest.raises(ValueError, match="cannot convert the pose type"):
            pq.convert_pose_type(p, bad)
    with pytest.raises(ValueError, match="180 deg"):
        pq.convert_pose_type([0, 0, 0, np.pi, 0, 0], "rodriguez")
    with pytest.raises(ValueError, match="says its type"):
        pq.convert_pose_type(pq.convert_pose_type(p, "gba"), "abg", from_order="rodriguez")
    with pytest.raises(ValueError, match="no pose type"):
        pq.convert_pose_type(np.eye(4), "abg", from_order="gba")


def test_get_pose_type():
    p = [0, 0, 0, 0.1, 0.2, 0.3]
    assert pq.get_pose_type(p) == "point_3d_and_euler_xyz"
    assert pq.get_pose_type(pq.convert_pose_type(p, "gba")) == "gba"


# --- 補間の範囲の外 ----------------------------------------------------------------- #
def test_outside_the_range_the_answer_stays_and_a_warning_comes():
    a, b = np.array([1.0, 0, 0, 0]), pq.axis_angle_to_quat(0, 0, 1, np.pi / 2)
    with warnings.catch_warnings():
        warnings.simplefilter("error")                         # 範囲の中(両端も)は静か
        for t in (0, 0.25, 1, 1.0):
            assert pq.quat_interpolate(a, b, t) == pytest.approx(pq.axis_angle_to_quat(0, 0, 1, t * np.pi / 2))
            pq.dual_quat_interpolate(pq.pose_to_dual_quat(np.zeros(6)), pq.pose_to_dual_quat([1, 0, 0, 0, 0, 1]), t)
    for t in (-0.5, 1.5):
        with pytest.warns(RuntimeWarning, match="quat_interpolate: t = .* outside 0 to 1") as seen:
            q = pq.quat_interpolate(a, b, t)
        assert q == pytest.approx(pq.axis_angle_to_quat(0, 0, 1, t * np.pi / 2))
        assert len(seen) == 1 and seen[0].filename == __file__
        with pytest.warns(RuntimeWarning, match="dual_quat_interpolate") as seen:
            d = pq.dual_quat_interpolate(pq.pose_to_dual_quat(np.zeros(6)), pq.pose_to_dual_quat([1, 0, 0, 0, 0, 1]), t)
        assert len(seen) == 1 and pq.dual_quat_to_pose(d) == pytest.approx([t, 0, 0, 0, 0, t])


# --- w が先か後か ------------------------------------------------------------------- #
@pytest.mark.parametrize("name", ["quat_normalize", "quat_conjugate", "quat_compose", "quat_to_hom_mat3d",
                                  "quat_rotate_point_3d", "quat_interpolate", "quat_to_pose", "axis_angle_to_quat",
                                  "pose_to_quat"])
def test_the_help_says_that_w_comes_first(name):
    doc = getattr(pq, name).__doc__
    assert "(w, x, y, z)" in "".join(doc.splitlines()[:3]) and "np.roll(q, 1)" in doc


def test_the_advice_for_w_last_is_right():
    r = Rotation.from_rotvec([0.3, -0.5, 0.7])
    assert pq.quat_to_hom_mat3d(np.roll(r.as_quat(), 1))[:3, :3] == pytest.approx(r.as_matrix(), abs=1e-12)
    q = pq.pose_to_quat(pq.quat_to_pose(np.roll(r.as_quat(), 1)))
    assert Rotation.from_quat(np.roll(q, -1)).as_matrix() == pytest.approx(r.as_matrix(), abs=1e-12)


# --- HALCON の 7 個組 ---------------------------------------------------------------- #
def test_seven_numbers_are_a_halcon_pose_with_its_type_and_degrees():
    """直す前: 型の番号を捨て、度をラジアンと読んだ。"""
    p = [0.1, 0.2, 0.3, 40, 50, 60]
    for code, kind in ((0, "gba"), (2, "abg")):
        out = pq.convert_pose_type(p + [code], "abg")
        assert _matrix(out["pose"][3:], "abg") == pytest.approx(_matrix(np.radians(p[3:]), kind), abs=1e-12)
        assert out["pose"].shape == (6,) and np.array_equal(out["pose"][:3], p[:3])
        assert pq.convert_pose_type(p + [code], kind)["pose"] == pytest.approx(np.r_[p[:3], np.radians(p[3:])])
    r = pq.convert_pose_type([0, 0, 0, 0.1, 0.2, 0.3, 4], "abg")["pose"]
    assert _matrix(r[3:], "abg") == pytest.approx(_matrix([0.1, 0.2, 0.3], "rodriguez"), abs=1e-12)
    for code in (1, 8, 11, 0.5):
        with pytest.raises(ValueError, match="type code"):
            pq.convert_pose_type(p + [code], "abg")
    with pytest.raises(ValueError, match="quaternion"):
        pq.convert_pose_type([0.1, 0.2, 0.3, 1, 0, 0, 0], "abg")
    with pytest.raises(ValueError, match="says 'gba'"):
        pq.convert_pose_type(p + [0], "abg", from_order="abg")
