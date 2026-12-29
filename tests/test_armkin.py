# -*- coding: utf-8 -*-
"""armkin(関節が一列に並ぶ腕の運動学)の試験。

真値は 4 つ: 手計算の 2 軸・3 軸、公表値(UR5e の DH とメーカーの URDF の値、Franka の形の 7 軸)、このファイルの中の別の実装
(math だけの DH の積・差分のヤコビ行列)、FK∘IK の往復。
"""
from __future__ import annotations

import math
import time

import numpy as np
import pytest

import armkin as AK

H = math.pi / 2
UR5E_DH = [(0.1625, 0, H), (0, -0.425, 0), (0, -0.3922, 0), (0.1333, 0, H), (0.0997, 0, -H), (0.0996, 0, 0)]  # d, a, alpha
# UniversalRobots/Universal_Robots_ROS2_Description, config/ur5e/default_kinematics.yaml(x y z roll pitch yaw)
UR5E_URDF = [((0, 0, 0.1625), (0, 0, 0)), ((0, 0, 0), (1.570796327, 0, 0)), ((-0.425, 0, 0), (0, 0, 0)),
             ((-0.3922, 0, 0.1333), (0, 0, 0)), ((0, -0.0997, -2.044881182297852e-11), (1.570796327, 0, 0)),
             ((0, 0.0996, -2.042830148012698e-11), (1.570796326589793, math.pi, math.pi))]


def _urdf(joints, extra="", kind="revolute", tail=""):
    links = "".join('<link name="l%d"/>' % i for i in range(len(joints) + 1))
    js = "".join('<joint name="j%d" type="%s"><parent link="l%d"/><child link="l%d"/><origin xyz="%r %r %r" rpy="%r %r %r"/>'
                 '<axis xyz="0 0 1"/><limit lower="-6.2831853" upper="6.2831853" velocity="3.14" effort="1"/>%s</joint>'
                 % ((i, kind, i, i + 1) + tuple(map(float, xyz + rpy)) + (tail,)) for i, (xyz, rpy) in enumerate(joints))
    return '<robot name="t">%s%s%s</robot>' % (links, js, extra)


def _puma():
    """PUMA 560 の公表 DH(Corke, Robotics Toolbox の値): 肩のずれ 0.15005 と肘のずれ 0.0203 のある球面手首。"""
    return AK.arm_from_dh([(0, 0, 0, 90), (0, 0, 431.8, 0), (0, 150.05, 20.3, -90), (0, 431.8, 0, 90), (0, 0, 0, -90),
                           (0, 0, 0, 0)], convention="standard", length_unit="mm", angle_unit="deg",
                          limits=[(-180, 180)] * 6)


def _franka():
    return AK.arm_from_dh([(0, .333, 0, 0), (0, 0, 0, -H), (0, .316, 0, H), (0, 0, .0825, H), (0, .384, -.0825, -H),
                           (0, 0, 0, H), (0, 0, .088, H)], convention="modified", length_unit="m", angle_unit="rad",
                          limits=[(-2.8973, 2.8973), (-1.7628, 1.7628), (-2.8973, 2.8973), (-3.0718, -.0698),
                                  (-2.8973, 2.8973), (-.0175, 3.7525), (-2.8973, 2.8973)])


def _planar(n, **kw):
    return AK.arm_from_dh([(0, 0, 1, 0)] * n, convention="standard", length_unit="m", angle_unit="deg", **kw)


def _dh_by_hand(q):
    """別の実装: numpy を使わず、4x4 の積を書き下す。"""
    T = [[float(i == j) for j in range(4)] for i in range(4)]
    for t, (d, a, al) in zip(q, UR5E_DH):
        c, s, ca, sa = math.cos(t), math.sin(t), math.cos(al), math.sin(al)
        A = [[c, -s * ca, s * sa, a * c], [s, c * ca, -c * sa, a * s], [0, sa, ca, d], [0, 0, 0, 1]]
        T = [[sum(T[i][k] * A[k][j] for k in range(4)) for j in range(4)] for i in range(4)]
    return np.array(T)


def test_two_and_three_joints_by_hand():
    r = AK.arm_fk(_planar(2), np.radians([30, 60]))
    assert r["joint_positions"] == pytest.approx(np.array([[0, 0, 0], [math.sqrt(3) / 2, .5, 0]]), abs=1e-15)
    assert r["tip"][:3, 3] == pytest.approx([math.sqrt(3) / 2, 1.5, 0], abs=1e-15)
    r = AK.arm_fk(_planar(3), np.radians([90, -90, -90]))
    assert r["skeleton"][:, :2] == pytest.approx(np.array([[0, 0], [0, 1], [1, 1], [1, 0], [1, 0]]), abs=1e-15)


def test_ur5e_published_dh_other_code_and_the_urdf_of_the_maker():
    arm = AK.arm_preset("ur5e")
    # q = 0: x = a2 + a3, y = -(d4 + d6), z = d1 - d5
    assert AK.arm_fk(arm, np.zeros(6))["tip"][:3, 3] == pytest.approx([-0.8172, -0.2329, 0.0628], abs=1e-12)
    q = np.random.default_rng(0).uniform(-6, 6, (50, 6))
    T = AK.arm_fk(arm, q)["tip"]
    assert T == pytest.approx(np.array([_dh_by_hand(v) for v in q]), abs=1e-13)
    urdf = AK.arm_from_urdf(_urdf(UR5E_URDF))
    assert AK.arm_fk(urdf, q)["tip"] == pytest.approx(T, abs=2e-9)     # the file rounds pi / 2 to 10 digits


def test_standard_and_modified_differ_and_have_to_be_named():
    rows = [(0, 1, 2, 90), (0, 1, 2, 90)]
    kw = {"length_unit": "m", "angle_unit": "deg"}
    a, b = (AK.arm_fk(AK.arm_from_dh(rows, convention=c, **kw), [0, 0])["tip"][:3, 3] for c in ("standard", "modified"))
    assert a == pytest.approx([4, -1, 1], abs=1e-12)
    assert b == pytest.approx([4, -1, -1], abs=1e-12)      # (2, -1, 0) + Rx(90) (2, -1, 0)
    for bad in ({"convention": "DH"}, {"length_unit": "cm"}, {"angle_unit": "degree"}):
        with pytest.raises(ValueError, match=next(iter(bad))):
            AK.arm_from_dh(rows, **{"convention": "standard", **kw, **bad})
    with pytest.raises(TypeError):
        AK.arm_from_dh(rows, **kw)


@pytest.mark.parametrize("make", [AK.arm_preset, _puma, _franka])
def test_jacobian_agrees_with_differences(make):
    arm = AK.arm_with_tool(make(), 0.15, direction=(1, 0, 2), offset_m=(0, 0.01, 0))
    q = np.random.default_rng(1).uniform(-1, 1, arm["n"])
    J, h = AK.arm_jacobian(arm, q), 1e-6
    for k in range(arm["n"]):
        a, b = (AK.arm_fk(arm, q + s * h * np.eye(arm["n"])[k])["tip"] for s in (-1, 1))
        W = (b[:3, :3] - a[:3, :3]) @ a[:3, :3].T / (2 * h)
        assert J[:, k] == pytest.approx(np.r_[(b - a)[:3, 3] / (2 * h), W[2, 1], W[0, 2], W[1, 0]], abs=1e-5)


def test_sliding_joint_and_its_unit():
    arm = AK.arm_from_dh([(0, 0, 0, 0), (0, 100, 0, 0)], convention="standard", length_unit="mm", angle_unit="deg",
                         prismatic=[False, True], limits=[(-90, 90), (0, 50)], speed=[180, 200])
    assert arm["limits"] == pytest.approx(np.array([[-H, H], [0, 0.05]]))
    assert arm["speed"] == pytest.approx([math.pi, 0.2])
    assert AK.arm_fk(arm, [0, 0.03])["tip"][2, 3] == pytest.approx(0.13)
    assert AK.arm_jacobian(arm, [0, 0.03])[:, 1] == pytest.approx([0, 0, 1, 0, 0, 0])


def test_manipulability_sees_the_singular_positions_of_ur5e():
    arm = AK.arm_preset()
    assert AK.arm_manipulability(arm, [0.3, -1.2, 1.5, -.8, -1.4, .2])["smallest"] > 0.05
    for q in ([.3, -1.2, 1.5, -.8, 0, .2], [.3, -1.2, 0, -.8, -1.4, .2]):       # wrist, stretched elbow
        assert AK.arm_manipulability(arm, q)["smallest"] < 1e-9


@pytest.mark.parametrize("make,tool", [(lambda: AK.arm_preset(elbow_deg=360), (0.3, 0, 1)), (_puma, (0, 0, 1))])
def test_ten_thousand_poses_there_and_back(make, tool):
    arm = AK.arm_with_tool(make(), 0.15, direction=tool)
    q = np.random.default_rng(3).uniform(-math.pi, math.pi, (10000, 6))
    T = AK.arm_fk(arm, q)["tip"]
    best = min(_timed(arm, T) for _ in range(2))
    r = AK.arm_ik(arm, T)
    assert best < 10.0                               # about 0.3 s on a desktop; the margin is for a busy CI machine
    assert (r["why"] == "ok").all() and set(np.unique(r["count"])) <= {2, 4, 6, 8}
    i, b = np.nonzero(r["ok"])
    back = AK.arm_fk(arm, r["q_rad"][i, b])["tip"]
    assert np.abs(back - T[i]).max() < 1e-9
    diff = np.abs((r["q_rad"] - q[:, None] + math.pi) % (2 * math.pi) - math.pi).max(axis=2)
    assert np.nanmin(np.where(np.isnan(diff), 9.0, diff), axis=1).max() < 1e-7     # the angles we started from are there


def _timed(arm, T):
    t = time.process_time()                          # the work itself: a busy machine does not count
    AK.arm_ik(arm, T)
    return time.process_time() - t


def test_the_eight_answers_differ():
    arm = AK.arm_preset()
    r = AK.arm_ik(arm, AK.arm_fk(arm, [0.3, -1.2, 1.5, -.8, -1.4, .2])["tip"])
    assert r["count"] == 8 and r["kind"] == "ur"
    assert len({tuple(np.round(v, 6)) for v in r["q_rad"]}) == 8


def test_no_answer_comes_with_the_reason():
    arm = AK.arm_preset()
    far = np.eye(4)
    far[0, 3] = 2.0
    r = AK.arm_ik(arm, far)
    assert (r["why"], r["count"]) == ("unreachable", 0) and np.isnan(r["q_rad"]).all()
    r = AK.arm_ik(arm, AK.arm_fk(arm, [0, -1, 1, .3, 0, 0])["tip"])
    assert "singular" in r["reason"] and not r["ok"][r["reason"] == "singular"].any()
    tight = dict(arm, limits=np.tile([-0.01, 0.01], (6, 1)))
    r = AK.arm_ik(tight, AK.arm_fk(arm, [0.3, -1.2, 1.5, -.8, -1.4, .2])["tip"])
    assert r["why"] == "limit" and r["limit_joints"].any() and np.isnan(r["q_rad"]).all()


def test_closed_form_refuses_an_arm_it_does_not_fit():
    with pytest.raises(ValueError, match="arm_ik_numeric"):
        AK.arm_ik(_franka(), np.eye(4))
    rows = [(0, .1625, 0, H), (0, 0, -.425, 0), (0, 0, -.3922, .1), (0, .1333, 0, H), (0, .0997, .05, -H), (0, .0996, 0, 0)]
    with pytest.raises(ValueError, match="do not meet"):
        AK.arm_ik(AK.arm_from_dh(rows, convention="standard", length_unit="m", angle_unit="rad"), np.eye(4))


@pytest.mark.parametrize("task", ["pose", "axis", "position"])
def test_seven_joints_by_search(task):
    arm = AK.arm_with_tool(_franka(), 0.2)
    q = np.random.default_rng(4).uniform(arm["limits"][:, 0], arm["limits"][:, 1], (25, 7))
    T = AK.arm_fk(arm, q)["tip"]
    r = AK.arm_ik_numeric(arm, T, task=task)
    assert (r["why"] == "ok").all()
    f = AK.arm_fk(arm, r["q_rad"])
    assert f["within_limits"].all()
    assert np.linalg.norm(f["tip"][:, :3, 3] - T[:, :3, 3], axis=1).max() < 1e-7
    if task != "position":
        assert np.abs(f["tip"][:, :3, 2] - T[:, :3, 2]).max() < 1e-6
    if task == "pose":
        assert np.abs(f["tip"] - T).max() < 1e-6


def test_search_says_why_there_is_no_answer():
    arm = _planar(2, limits=[(0, 90), (0, 150)])

    def at(*p):
        T = np.eye(4)
        T[:3, 3] = p
        return AK.arm_ik_numeric(arm, T, task="position")
    assert np.degrees(at(1, 1, 0)["q_rad"]) == pytest.approx([0, 90], abs=1e-4)
    assert [at(*p)["why"] for p in ((3, 0, 0), (-1, -1, 0), (2, 0, 0), (1, 1, .5))] == \
        ["unreachable", "limit", "ok", "not_found"]                    # stretched to (2, 0): reached, and singular
    assert at(2, 0, 0)["smallest"] < 1e-3
    assert at(3, 0, 0)["error_m"] == pytest.approx(1.0, abs=1e-3) and np.isnan(at(3, 0, 0)["q_rad"]).all()


@pytest.mark.parametrize("make", [AK.arm_preset, _franka])
def test_pen_uses_the_free_turn(make):
    arm = AK.arm_with_tool(make(), 0.15)
    P = np.array([[.45, .1, .1], [.5, -.1, .15]])
    d = np.array([.2, .1, -1])
    r = AK.arm_ik_pen(arm, P, d)
    assert r["ok"].all()
    tip = AK.arm_fk(arm, r["q_rad"])["tip"]
    assert tip[:, :3, 3] == pytest.approx(P, abs=1e-7)
    assert tip[:, :3, 2] == pytest.approx(np.tile(d / np.linalg.norm(d), (2, 1)), abs=1e-6)
    near = AK.arm_ik_pen(arm, P[0], d, near_rad=r["q_rad"][0])
    assert np.abs(near["q_rad"] - r["q_rad"][0]).max() < 1e-6
    assert AK.arm_ik_pen(arm, [5, 0, 0], d)["why"] == "unreachable"


def test_urdf_opens_nothing_and_refuses_what_it_cannot_follow(tmp_path):
    ok = _urdf(UR5E_URDF[:2], extra='<link name="m"><visual><geometry><mesh filename="file:///no/such.stl"/></geometry>'
                                    '</visual></link>')
    assert AK.arm_from_urdf(ok)["ignored"] == ("file:///no/such.stl",)
    (tmp_path / "a.urdf").write_text(ok, encoding="utf-8")
    assert AK.arm_from_urdf(tmp_path / "a.urdf")["n"] == 2
    bad = {"DOCTYPE|DTD": '<!DOCTYPE robot [<!ENTITY x SYSTEM "file:///c:/x">]>' + ok,
           "not followed": _urdf(UR5E_URDF[:2], extra='<include filename="other.urdf"/>'),
           "mimic": _urdf(UR5E_URDF[:2], tail='<mimic joint="j0"/>'),
           "not supported": _urdf(UR5E_URDF[:2], kind="planar"),
           "name tip_link": _urdf(UR5E_URDF[:1], extra='<link name="z"/><joint name="k" type="fixed"><parent link="l0"/>'
                                                       '<child link="z"/></joint>'),
           "two parents": _urdf(UR5E_URDF[:2], extra='<joint name="k" type="fixed"><parent link="l0"/><child link="l2"/></joint>'),
           "finite": ok.replace("0.1625", "nan")}
    for words, text in bad.items():
        with pytest.raises(ValueError, match=words):
            AK.arm_from_urdf(text)


def test_urdf_axis_fixed_and_sliding_joints():
    text = ('<robot name="r"><link name="a"/><link name="b"/><link name="c"/><link name="d"/>'
            '<joint name="s" type="prismatic"><parent link="a"/><child link="b"/><axis xyz="0 2 0"/>'
            '<limit lower="0" upper="1" velocity="0.5" effort="1"/></joint>'
            '<joint name="f" type="fixed"><parent link="b"/><child link="c"/><origin xyz="0 0 1" rpy="0 0 1.5707963267948966"/></joint>'
            '<joint name="t" type="continuous"><parent link="c"/><child link="d"/><origin xyz="1 0 0"/><axis xyz="1 0 0"/></joint></robot>')
    with pytest.warns(UserWarning, match="'t'"):
        arm = AK.arm_from_urdf(text)
    assert arm["joint_names"] == ("s", "t") and arm["limits"][1].tolist() == [None, None]
    r = AK.arm_fk(arm, [0.25, H])
    assert r["tip"][:3, 3] == pytest.approx([0, 1.25, 1], abs=1e-15)
    assert r["joint_axes"] == pytest.approx(np.array([[0, 1, 0], [0, 1, 0]]), abs=1e-15)
    assert r["tip"][:3, 1] == pytest.approx([0, 0, 1], abs=1e-15)
    assert AK.arm_from_urdf(text, tip_link="b")["n"] == 1


def test_wrong_input_is_refused():
    arm = AK.arm_preset()
    for call in (lambda: AK.arm_fk(arm, [0] * 5), lambda: AK.arm_fk(arm, [np.nan] * 6), lambda: AK.arm_fk({}, [0] * 6),
                 lambda: AK.arm_ik(arm, np.diag([1, 1, -1, 1.0])), lambda: AK.arm_ik(arm, 2 * np.eye(4)),
                 lambda: AK.arm_with_tool(arm, -1), lambda: AK.arm_with_tool(arm, 1, direction=(0, 0, 0)),
                 lambda: AK.arm_ik_numeric(arm, np.eye(4), task="pen"), lambda: AK.arm_preset("ur5")):
        with pytest.raises(ValueError):
            call()


def test_names_are_marked_as_provisional_in_the_ledger():
    import opsdrive
    import armpath
    import armcell
    import armmoveit
    import armplan
    import armreach
    import jointeffort
    import strokefont
    names = [n for m in (AK, armpath, armreach, armcell, armplan, armmoveit, strokefont, jointeffort) for n in m.__all__]
    assert set(opsdrive.list_ops("armkin")) == set(names)
    assert all(opsdrive.OPSDRIVE[n]["provisional"] for n in names)


def test_the_example_in_the_module_text_runs():
    text = AK.__doc__.split("::\n", 1)[1].split("The names in this module")[0]
    ns: dict = {}
    exec("\n".join(line[4:] for line in text.splitlines()), ns)
    assert ns["back"]["count"] == 8 and ns["down"]["why"] == "ok"
    assert np.nanmin(np.abs(ns["back"]["q_rad"] - ns["q"]).max(axis=1)) < 1e-9
