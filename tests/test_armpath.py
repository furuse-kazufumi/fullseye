# -*- coding: utf-8 -*-
"""armpath(線 → 関節角の列)と strokefont(線の文字)の試験。真値 = 紙の上の元の線、手計算の配置、360 度の数え上げ。"""
from __future__ import annotations

import math

import numpy as np
import pytest

import armkin as AK
import armpath as AP
import strokefont as SF

DOWN = (0.0, 0.0, -1.0)


def _sheet(tilt_deg=30.0, at=(0.45, 0.17, 0.12)):
    a = math.radians(tilt_deg)
    x, y = np.array([0, -1, 0.0]), np.array([math.cos(a), 0, math.sin(a)])
    H = np.eye(4)
    H[:3, :3] = np.column_stack([x, y, np.cross(x, y)])
    H[:3, 3] = at
    return H


def _pen(**kw):
    return AK.arm_with_tool(AK.arm_preset(), 0.15, **kw)


def _circle(radius, turns, n, z=0.2):
    a = np.linspace(0, 2 * math.pi * turns, n)
    return np.column_stack([radius * np.cos(a), radius * np.sin(a), np.full(n, z)])


# ---------------------------------------------------------------- letters
def test_letters_have_their_height_and_places():
    r = SF.text_strokes("lT", 0.02)
    l_, *rest = r["strokes"]
    assert l_[:, 0] == pytest.approx([l_[0, 0]] * len(l_)) and sorted(l_[[0, -1], 1]) == pytest.approx([0, 0.02])
    assert r["char_index"].tolist() == [0, 1, 1] and r["source"] == ("hershey", "hershey")
    assert min(s[:, 0].min() for s in rest) > l_[0, 0] and r["width_m"] > max(s[:, 0].max() for s in rest)
    assert all(len(SF._simplex(chr(c))[0]) > 0 for c in range(33, 127)) and SF._simplex(" ")[0] == []


def test_a_letter_that_is_not_there_is_refused():
    with pytest.raises(ValueError, match="font_path"):
        SF.text_strokes("視", 0.02)
    for bad in (("", 1), ("a\nb", 1), ("a", 0), ("a", float("nan")), (3, 1)):
        with pytest.raises(ValueError):
            SF.text_strokes(*bad)


def test_thinning_a_drawn_figure():
    """輪郭の無い十字と輪: 十字は 2 本、輪は閉じた 1 本になる。"""
    sk = np.zeros((101, 101), bool)
    sk[50, 10:91] = sk[10:91, 50] = True
    lines = SF._trace(sk, spur=5)
    assert len(lines) == 2
    assert sorted(float(np.linalg.norm(p[-1] - p[0])) for p in lines) == pytest.approx([80, 80], abs=1)
    morph = pytest.importorskip("skimage.morphology")
    r, c = np.indices((101, 101)) - 50
    ring = SF._trace(morph.skeletonize(np.abs(np.hypot(r, c) - 30) < 3), spur=5)
    assert len(ring) == 1 and np.allclose(ring[0][0], ring[0][-1])
    assert np.hypot(*(ring[0] - 50).T) == pytest.approx(30, abs=1.2)


# ---------------------------------------------------------------- sheet
def test_path_on_a_tilted_sheet():
    H = _sheet()
    w = AP.arm_writing_path([[(0, 0), (0.01, 0)], [(0.02, 0), (0.02, 0.01)]], H, lift_m=0.008, step_m=0.001)
    local = (w["points_m"] - H[:3, 3]) @ H[:3, :3]
    on = w["pen_down"]
    assert np.abs(local[on, 2]).max() < 1e-15 and local[~on, 2].min() > 0 and local[:, 2].max() == pytest.approx(0.008)
    assert w["direction"] == pytest.approx(-H[:3, 2])
    assert [int((w["stroke"] == k).sum()) for k in (0, 1)] == [11, 11]
    assert np.linalg.norm(np.diff(w["points_m"], axis=0), axis=1).max() <= 0.005 + 1e-12


# ---------------------------------------------------------------- the path of the joints
def test_a_word_is_written_where_it_should_be():
    arm, H = _pen(), _sheet()
    w = AP.arm_writing_path(SF.text_strokes("Fe", 0.03)["strokes"], H, step_m=0.002)
    r = AP.arm_path(arm, w["points_m"], w["direction"])
    assert r["ok"] and r["problems"] == []
    f = AK.arm_fk(arm, r["q_rad"])
    assert f["within_limits"].all()
    assert f["tip"][:, :3, 2] == pytest.approx(np.tile(w["direction"], (len(f["tip"]), 1)), abs=1e-9)
    e = AP.arm_path_error(arm, r["q_rad"], w["points_m"], pen_down=w["pen_down"], paper_pose=H)
    assert e["at_points_max_mm"] < 1e-6 and 0 < e["between_max_mm"] < 0.01
    assert max(e["above_mm"], e["below_mm"]) <= e["between_max_mm"] + 1e-6
    # time: never above the pace asked for, nor above the limit of a joint
    dt = np.diff(r["time_s"])
    assert (np.linalg.norm(np.diff(w["points_m"], axis=0), axis=1) / dt).max() <= 0.05 * (1 + 1e-9)
    assert r["speed_ratio"].max() <= 1 + 1e-9
    fast = AP.arm_path(arm, w["points_m"], w["direction"], tip_speed_m_s=100.0, speed_scale=0.5)
    assert fast["slowed"].all() and fast["speed_ratio"].max() == pytest.approx(0.5)


def test_angles_go_on_past_180_degrees():
    """基部のまわりを 1.5 周: 関節 1 は 540 度回る。±360 度の範囲に収まり、どこでも飛ばない。"""
    arm, P = _pen(), _circle(0.5, 1.5, 270)
    r = AP.arm_path(arm, P, DOWN, rolls=12)
    assert r["ok"]
    assert abs(np.ptp(r["q_rad"][:, 0])) == pytest.approx(3 * math.pi, abs=0.2)
    assert np.abs(np.diff(r["q_rad"], axis=0)).max() < 0.1
    assert AK.arm_fk(arm, r["q_rad"])["within_limits"].all()
    r = AP.arm_path(arm, _circle(0.5, 2.5, 300), DOWN, rolls=4)     # 900 degrees do not fit into 720
    assert not r["ok"] and r["problems"][0]["why"] == "jump" and np.isnan(r["q_rad"]).all()


def test_full_turns_as_part_of_the_search_agree_with_the_cheap_way():
    arm = _pen()
    C = AK.arm_ik_pen(arm, _circle(0.5, 0.75, 60), DOWN, rolls=2)["candidates_rad"]
    node = np.where(np.isnan(C[:, :, 0]), np.inf, 0.0)
    w = np.ones(6)
    pick, _ = AP._cheapest(arm, C, node, 0.5, w)
    q, misfit = AP._unroll(arm, C[np.arange(60), pick])
    (pick2, q2), _, _ = AP._with_turns(arm, C, node, 0.5, w)
    assert misfit == []
    assert np.sum(np.diff(q2, axis=0) ** 2) == pytest.approx(np.sum(np.diff(q, axis=0) ** 2), rel=1e-9)
    assert AK.arm_fk(arm, q2)["within_limits"].all()
    # one joint cannot turn as far as the cheap answer wants: the other way has to be found, or none
    tight = dict(arm, limits=arm["limits"].copy())
    tight["limits"][0] = q[:, 0].min() + 0.5, q[:, 0].min() + 0.5 + 2 * math.pi
    got, _, _ = AP._with_turns(tight, C, node, 0.5, w)
    if got is not None:
        assert AK.arm_fk(tight, got[1])["within_limits"].all() and np.abs(np.diff(got[1], axis=0)).max() <= 0.5


def test_points_out_of_reach_are_named():
    P = np.column_stack([np.linspace(0.6, 1.4, 41), np.zeros(41), np.full(41, 0.2)])
    r = AP.arm_path(_pen(), P, DOWN, rolls=8)
    index = [p["index"] for p in r["problems"]]
    assert not r["ok"] and index == list(range(index[0], 41)) and {p["why"] for p in r["problems"]} == {"unreachable"}


def test_singular_positions_are_named_or_avoided_with_the_free_turn():
    """ペンが軸 6 に沿うと、軸まわりに回しても手首の特異姿勢(軸 6 が軸 4 に平行)から逃げられない。傾けて持てば逃げられる。"""
    one_side = {"limits": np.array([[-1.0, 1.0]] + [[-2 * math.pi, 2 * math.pi]] * 5)}     # else the other shoulder helps
    straight = dict(_pen(), **one_side)
    q = np.array([0.0, -1.2, 1.5, -0.8, 0.0, 0.2])                    # joint 5 at zero
    T = AK.arm_fk(straight, q)["tip"]
    P = T[:3, 3] + np.linspace(-0.02, 0.02, 21)[:, None] * [0, 0, 1.0]
    r = AP.arm_path(straight, P, T[:3, 2], rolls=8)
    assert not r["ok"] and [p["index"] for p in r["problems"]] == list(range(21))
    assert len(r["problems"]) == 21
    assert all("singular" in p["reasons"] for p in r["problems"])
    bent = dict(_pen(direction=(1, 0, 1)), **one_side)
    r2 = AP.arm_path(bent, P, T[:3, 2])
    assert r2["ok"] and r2["problems"] == [] and r2["smallest"].min() >= 0.01


def test_a_point_near_the_end_of_the_reach_is_returned_and_named():
    arm = _pen()
    x = np.linspace(0.5, 1.2, 1401)
    P = np.column_stack([x, np.zeros(1401), np.full(1401, 0.2)])
    far = AP.arm_path(arm, P[::20], DOWN, rolls=4)["problems"][0]["index"] * 20
    ok = AK.arm_ik_pen(arm, P[:far + 1], DOWN, rolls=4)["ok"]
    last = int(np.flatnonzero(ok)[-1])
    r = AP.arm_path(arm, P[last - 40:last + 1], DOWN, rolls=4, near_singular=0.05)
    assert r["ok"] and r["problems"] and {p["why"] for p in r["problems"]} == {"near_singular"}
    assert r["problems"][-1]["index"] == 40 and r["smallest"][40] < 0.05


def test_an_arm_without_a_closed_form():
    h = math.pi / 2
    arm = AK.arm_from_dh([(0, .333, 0, 0), (0, 0, 0, -h), (0, .316, 0, h), (0, 0, .0825, h), (0, .384, -.0825, -h),
                          (0, 0, 0, h), (0, 0, .088, h)], convention="modified", length_unit="m", angle_unit="rad",
                         limits=[(-2.8973, 2.8973), (-1.7628, 1.7628), (-2.8973, 2.8973), (-3.0718, -.0698),
                                 (-2.8973, 2.8973), (-.0175, 3.7525), (-2.8973, 2.8973)])
    arm = AK.arm_with_tool(arm, 0.2)
    P = np.column_stack([np.full(15, 0.5), np.linspace(-0.03, 0.03, 15), np.full(15, 0.2)])
    r = AP.arm_path(arm, P, DOWN)
    assert r["ok"] and AK.arm_fk(arm, r["q_rad"])["within_limits"].all()
    assert AP.arm_path_error(arm, r["q_rad"], P)["at_points_max_mm"] < 1e-3


def test_error_by_hand():
    """2 軸の腕を 90 度回すと、先端は弦でなく弧を描く: 弦からの最大のずれ = r (1 - cos 45)。"""
    arm = AK.arm_from_dh([(0, 0, 1, 0)], convention="standard", length_unit="m", angle_unit="deg")
    q = np.radians([[0.0], [90.0]])
    e = AP.arm_path_error(arm, q, [[1, 0, 0], [0, 1, 0]], between=99)
    assert e["at_points_max_mm"] < 1e-12
    assert e["between_max_mm"] == pytest.approx(1000 * (1 - math.sqrt(0.5)), rel=1e-6)


# ---------------------------------------------------------------- going through things
def test_distance_of_two_rods():
    a = np.random.default_rng(0).uniform(-1, 1, (200, 4, 3))
    f = np.linspace(0, 1, 201)
    assert len(a) == 200
    for p in a[:40]:
        x, y = (p[k] + (p[k + 1] - p[k]) * f[:, None] for k in (0, 2))
        brute = np.linalg.norm(x[:, None] - y[None], axis=2).min()
        assert brute - 0.01 < float(AP._segments(*p)) <= brute + 1e-12
    assert float(AP._segments(*np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0.0]]))) == pytest.approx(1)


def test_going_through_the_floor_a_sheet_and_itself_is_seen():
    arm = _pen()
    up = np.radians([0, -90, 0, 0, 0, 0.0])
    r = AP.arm_clearance(arm, up, floor_z_m=0.0, mounted=("base",))
    assert r["floor"]["gap_m"] > 0 and r["self"]["gap_m"] > 0 and r["sheet"] is None
    assert AP.arm_clearance(arm, np.radians([0, 20, 0, 0, 0, 0.0]), floor_z_m=0.0, mounted="base")["floor"]["gap_m"] < 0
    H = np.eye(4)
    H[2, 3] = 0.35                                                     # a sheet through the upper arm
    s = AP.arm_clearance(arm, up, sheet_pose=H, sheet_size_m=((-1, 1), (-1, 1)))["sheet"]
    assert s["gap_m"] < 0 and s["parts"] == "upper arm"
    folded = AP.arm_clearance(arm, np.radians([0, -90, 175, 0, 90, 0.0]))["self"]
    assert folded["gap_m"] < 0
    plain = AK.arm_from_dh([(0, 0, 1, 0)] * 2, convention="standard", length_unit="m", angle_unit="deg")
    with pytest.raises(ValueError, match="radius_m"):
        AP.arm_clearance(plain, [0, 0])


def test_wrong_input_is_refused():
    arm, P = _pen(), _circle(0.5, 0.1, 5)
    for call in (lambda: AP.arm_path(arm, P[:1], DOWN), lambda: AP.arm_path(arm, P, (0, 0, 0)),
                 lambda: AP.arm_path(arm, P, DOWN, speed_scale=1.5), lambda: AP.arm_path(arm, P, DOWN, rolls=0),
                 lambda: AP.arm_writing_path([], np.eye(4)), lambda: AP.arm_writing_path([[(0, 0)]], np.eye(4)),
                 lambda: AP.arm_path_error(arm, np.zeros((5, 6)), P, pen_down=np.zeros(5, bool)),
                 lambda: AP.arm_clearance(arm, np.zeros(6), sheet_pose=np.eye(4))):
        with pytest.raises(ValueError):
            call()
