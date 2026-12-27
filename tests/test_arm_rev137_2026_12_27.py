# -*- coding: utf-8 -*-
"""1.3.7 の公開前の点検(REV137)の 1・6・7・19 の回帰試験。直す前の値は各試験の説明に書く。"""
from __future__ import annotations

import math

import numpy as np
import pytest

import armkin as AK
import armpath as AP

DOWN = (0, 0, -1)


def _link(length=0.3, height=0.2, **kw):
    base = np.eye(4)
    base[2, 3] = height
    return AK.arm_from_dh([(0, 0, length, 0)], convention="standard", length_unit="m", angle_unit="rad", base_pose=base, **kw)


def _points(a, b, k=1501):
    return a + (b - a) * np.linspace(0, 1, k)[:, None]


# ---------------------------------------------------------------- 1: a tool beside the flange
def test_1_a_tool_that_starts_below_the_floor_is_seen():
    """直す前: +0.145 m(flange から先端までの斜めの棒)。本当は始点が床の 0.15 m 下。"""
    arm = AK.arm_with_tool(_link(), 0.3, offset_m=(0, 0, -0.35))
    r = AP.arm_clearance(arm, [0.0], floor_z_m=0.0, radius_m=0.01, tool_radius_m=0.005)
    assert r["floor"]["gap_m"] == pytest.approx(-0.155, rel=1e-12) and r["floor"]["parts"] == "tool"
    assert r["parts"] == ("joint 1 - 2", "tool", "tool mount") and r["self_complete"]


def test_1_the_gaps_are_those_of_points_along_the_true_tool():
    """床・紙・自分の体のそれぞれで、別に置いた点の総当たりと比べる(道具は横にずれ、斜めを向く)。"""
    rng = np.random.default_rng(5)
    base = AK.arm_preset()
    signs = {"floor": set(), "sheet": set(), "self": set()}
    for _ in range(60):
        off, u, L = rng.uniform(-0.3, 0.3, 3), rng.normal(size=3), rng.uniform(0.05, 0.4)
        u /= np.linalg.norm(u)
        arm, q = AK.arm_with_tool(base, L, direction=u, offset_m=off), rng.uniform(-2.7, 2.7, 6)
        links = AK.arm_fk(AK.arm_with_tool(base, 0.0), q)["tip"]
        a, b = links[:3, :3] @ off + links[:3, 3], links[:3, :3] @ (off + L * u) + links[:3, 3]
        assert AK.arm_fk(arm, q)["tip"][:3, 3] == pytest.approx(b, abs=1e-12)
        tool, mount = _points(a, b), _points(links[:3, 3], a)
        z = min(tool[:, 2].min(), mount[:, 2].min()) - 0.005 + rng.uniform(-0.05, 0.05)
        H = np.eye(4)
        H[:3, 3] = 0.5 * (links[:3, 3] + a) + rng.uniform(-0.03, 0.03, 3)     # a small sheet at the mount
        size = ((-0.02, 0.02), (-0.02, 0.02))
        alone = dict(arm, body=(("far", 0, (0, 0, 50), (0, 0, 50), 0.01),), apart=())
        r = AP.arm_clearance(alone, q, floor_z_m=z, sheet_pose=H, sheet_size_m=size)
        want = {"floor": min(tool[:, 2].min(), mount[:, 2].min()) - 0.005 - z}
        p = mount - H[:3, 3]
        near = np.column_stack([np.clip(p[:, :2], -0.02, 0.02), np.zeros(len(p))])
        want["sheet"] = np.linalg.norm(p - near, axis=1).min() - 0.005
        assert r["floor"]["gap_m"] == pytest.approx(want["floor"], abs=1e-12)
        assert want["sheet"] - 1e-4 < r["sheet"]["gap_m"] <= want["sheet"] + 1e-12
        # a ball that stands with the base, near the middle of the tool: the distance to the arm itself
        s = 0.5 * (a + b) + rng.uniform(-0.05, 0.05, 3)
        ball = dict(arm, body=(("ball", 0, tuple(s), tuple(s), 0.02),), apart=())
        got = AP.arm_clearance(ball, q)["self"]["gap_m"]
        true = min(np.linalg.norm(tool - s, axis=1).min(), np.linalg.norm(mount - s, axis=1).min()) - 0.025
        assert true - 1e-5 < got <= true + 1e-12
        for key, g in (("floor", r["floor"]["gap_m"]), ("sheet", r["sheet"]["gap_m"]), ("self", got)):
            signs[key].add(g < 0)
    assert signs == {key: {True, False} for key in ("floor", "sheet", "self")}


def test_1_a_straight_tool_and_a_bare_tip_answer_as_before():
    """offset が軸に沿う道具は一本の棒と同じ。length_m = 0 は先端だけの指定で、紙に触れてよい。"""
    base, q = AK.arm_preset(), np.radians([[10, -60, 80, -100, -80, 5], [0, 20, 30, -50, -90, 0]])
    H = np.eye(4)
    H[:3, 3] = AK.arm_fk(AK.arm_with_tool(base, 0.2), q[0])["tip"][:3, 3]
    kw = dict(floor_z_m=0.0, mounted="base", sheet_pose=H, sheet_size_m=((-0.2, 0.2), (-0.2, 0.2)))
    whole = AP.arm_clearance(AK.arm_with_tool(base, 0.2), q, **kw)
    bare = AP.arm_clearance(AK.arm_with_tool(base, 0.0, offset_m=(0, 0, 0.2)), q, **kw)
    cut = AP.arm_clearance(AK.arm_with_tool(base, 0.12, offset_m=(0, 0, 0.08)), q, **kw)
    assert whole["parts"][-1] == bare["parts"][-1] == "tool" and cut["parts"][-1] == "tool mount"
    for key in ("floor", "sheet", "self"):
        assert whole[key] == bare[key]
        assert cut[key]["gap_m"] == pytest.approx(whole[key]["gap_m"], abs=1e-12)
    # a tool set by hand, without a start, is a rod from the flange
    by_hand = dict(base, tool=AK.arm_with_tool(base, 0.2)["tool"])
    assert AP.arm_clearance(by_hand, q, **kw)["floor"] == whole["floor"]


@pytest.mark.parametrize("start", (0.008, 0.03, 0.054, 0.1))
def test_1_a_short_mount_at_a_joint_is_no_alarm(start):
    """最後の関節の軸がアームの棒の端にある腕: つなぎ目の分(半径の和)は、取り付け部から道具へ続けて数える。"""
    arm = AK.arm_from_dh([(0, 0, 0.4, 0), (0, 0, 0, math.pi / 2)], convention="standard", length_unit="m", angle_unit="rad")
    along = dict(direction=(1, 0, 0))
    q = np.array([[0.0, 0.0], [0.3, 0.8], [0.3, -1.2], [0.0, 3.0]])
    for row in q:                                      # the last one folds the tool back onto the link
        one = AP.arm_clearance(AK.arm_with_tool(arm, 0.3, **along), row, radius_m=0.05)
        two = AP.arm_clearance(AK.arm_with_tool(arm, 0.3 - start, offset_m=(start, 0, 0), **along), row, radius_m=0.05)
        assert two["self_complete"] and one["self_complete"]
        assert two["self"]["gap_m"] == pytest.approx(one["self"]["gap_m"], abs=1e-12)
        assert (two["self"]["gap_m"] < 0) == (row[1] == 3.0)


# ---------------------------------------------------------------- 6: nearly parallel rods
def test_6_nearly_parallel_rods_that_overlap_at_one_end():
    """直す前: +0.2 µm。棒の端どうしの本当のすき間は -0.2 µm。"""
    arm = AK.arm_from_urdf('<robot name="s"><link name="a"/><link name="b"/><joint name="y" type="prismatic"><parent link="a"/>'
                           '<child link="b"/><axis xyz="0 1 0"/><limit lower="-0.005" upper="0.005" velocity="1"/></joint></robot>')
    for first, last in ((0.0200002, 0.0199998), (0.0199998, 0.0200002), (0.0200003, 0.0200001)):
        arm["body"] = (("still", 0, (0, 0, 0), (1, 0, 0), 0.01), ("slide", 1, (0, first, 0), (1, last, 0), 0.01))
        assert AP.arm_clearance(arm, [0.0])["self"]["gap_m"] == pytest.approx(min(first, last) - 0.02, abs=1e-15)


def test_6_any_angle_between_two_segments():
    """角度 1e-14〜1 rad・長さ 1e-3〜10 で、片方の点を細かく動かした最小(点と線分の距離)と同じ。"""
    rng = np.random.default_rng(6)
    n = 3000
    a, u = rng.uniform(-1, 1, (n, 3)), rng.normal(size=(n, 3)) * 10 ** rng.uniform(-3, 0, (n, 1))
    turn = 10 ** rng.uniform(-14, 0, (n, 1)) * (np.arange(n) % 10 > 0)[:, None]
    v = (u + turn * np.linalg.norm(u, axis=1, keepdims=True) * rng.normal(size=(n, 3))) * rng.choice([-1, 1], (n, 1)) * 10 ** rng.uniform(-1, 1, (n, 1))
    c = a + u * rng.uniform(-1, 2, (n, 1)) + rng.normal(size=(n, 3)) * 10 ** rng.uniform(-3, 0, (n, 1))
    s, w, best = np.full(n, 0.5), 0.5, np.full(n, np.inf)
    for _ in range(22):                                # convex along a: the neighbours of the best place enclose the smallest distance
        x = np.clip(s[:, None] + w * np.linspace(-1, 1, 17), 0, 1)
        p = (a - c)[:, None] + u[:, None] * x[..., None]
        t = np.clip(np.einsum("nkj,nj->nk", p, v) / np.sum(v * v, axis=1)[:, None], 0, 1)
        d = np.linalg.norm(p - v[:, None] * t[..., None], axis=2)
        k = d.argmin(axis=1)
        best, s, w = np.minimum(best, d[np.arange(n), k]), x[np.arange(n), k], 0.2 * w
    got = AP._segments(a, a + u, c, c + v)
    assert got.shape == best.shape == (n,)
    assert np.abs(got - best).max() < 1e-12
    point = AP._segments(a, a, c, c + v)               # a rod without a length, and two of them
    assert (point >= got - 1e-15).all() and AP._segments(a, a, c, c) == pytest.approx(np.linalg.norm(a - c, axis=1), abs=1e-15)


# ---------------------------------------------------------------- 7: the pace of the tip between the points
def _pace(arm, r, k=400):
    q, dt = r["q_rad"], np.diff(r["time_s"])
    out = []
    for a, b, t in zip(q[:-1], q[1:], dt):
        p = AK.arm_fk(arm, a + (b - a) * np.linspace(0, 1, k + 1)[:, None])["tip"][:, :3, 3]
        out.append(np.linalg.norm(np.diff(p, axis=0), axis=1).max() * k / t)
    return np.array(out)


def test_7_a_turning_link_keeps_the_pace_on_its_arc():
    """直す前: 0.0503 m/s(弦の長さで時間を決めていた)。円弧 0.2 m を 0.05 m/s なら 4 s。"""
    arm = _link(0.5, 0.0, speed=[1.0])
    r = AP.arm_path(arm, [[0.5, 0, 0], [0.5 * math.cos(0.4), 0.5 * math.sin(0.4), 0]], (0, 0, 1), start_rad=[0], tip_speed_m_s=0.05)
    assert r["ok"] and 4.0 - 1e-6 <= r["time_s"][-1] < 4.001


@pytest.mark.parametrize("count", (12, 60))
def test_7_coarse_and_fine_paths_keep_the_pace(count):
    arm = AK.arm_with_tool(AK.arm_preset(), 0.15, direction=(0.3, 0, 1), offset_m=(0.05, 0, 0))
    t = np.linspace(0, 2.0, count)
    r = AP.arm_path(arm, np.column_stack([0.5 * np.cos(t), 0.5 * np.sin(t), 0.1 + 0 * t]), DOWN, rolls=8, tip_speed_m_s=0.05)
    pace = _pace(arm, r)
    assert r["ok"] and pace.shape == (count - 1,) and (~r["slowed"]).any()
    assert pace.max() <= 0.05 * (1 + 1e-9)
    assert pace[~r["slowed"]].min() > 0.05 * (1 - 3e-4)          # and it is not slower than needed


def test_7_the_bound_holds_for_any_arm():
    rng = np.random.default_rng(7)
    for g in range(20):
        n = int(rng.integers(1, 8))
        rows = np.column_stack([rng.uniform(-3, 3, n), rng.uniform(-0.4, 0.4, n), rng.uniform(-0.5, 0.5, n), rng.choice([0, 1.57, 0.7], n)])
        arm = AK.arm_with_tool(AK.arm_from_dh(rows, convention=("standard", "modified")[g % 2], length_unit="m", angle_unit="rad",
                                              prismatic=rng.random(n) < 0.3), 0.2, offset_m=(0.1, 0, 0))
        q = np.cumsum(rng.normal(size=(6, n)) * 10 ** rng.uniform(-2, -0.3), axis=0)
        got = AP._fastest(AK._check_arm(arm), q)
        seen = _pace(arm, {"q_rad": q, "time_s": np.arange(6.0)}, 1000)
        assert seen.shape == got.shape == (5,)
        assert (seen <= got + 1e-10).all() and (got <= seen * 1.001 + 1e-6).all()


# ---------------------------------------------------------------- 19: joints that turn many times
@pytest.mark.parametrize("first", (745.0, -745.0, 385.0, -5000.0, 25.0))
def test_19_an_answer_in_any_turn_of_the_range(first):
    """直す前: 範囲が 1 回転より遠いと「limit」で答えなし。"""
    q = np.radians([first, -70, 90, -50, -80, 10])
    arm = AK.arm_preset()
    arm["limits"] = np.column_stack([q - math.radians(1), q + math.radians(1)])
    T = AK.arm_fk(arm, q)["tip"]
    r = AK.arm_ik(arm, T)
    assert r["count"] == 1 and r["why"] == "ok" and r["q_rad"][r["ok"]][0] == pytest.approx(q, abs=1e-9)
    assert AK.arm_ik_pen(arm, T[:3, 3], T[:3, 2], rolls=1, near_rad=q)["q_rad"] == pytest.approx(q, abs=1e-9)
    # a range that holds no turn of it stays without an answer
    arm["limits"][0] += math.radians(5)
    r = AK.arm_ik(arm, T)
    assert r["count"] == 0 and r["why"] == "limit" and r["limit_joints"][:, 0].any()


def test_19_the_turn_is_moved_no_further_than_needed():
    arm, q = AK.arm_preset(), np.radians([30, -70, 90, -50, -80, 10])
    T = AK.arm_fk(arm, q)["tip"]
    was = AK.arm_ik(arm, T)["q_rad"]
    assert np.nanmax(np.abs(was)) <= math.pi + 1e-12
    for lo, hi, want in ((-math.inf, math.inf, 30), (-3600, 3600, 30), (100, math.inf, 390), (-math.inf, -700, -1050), (400, 1200, 750)):
        arm["limits"][0] = np.radians([lo, hi])
        r = AK.arm_ik(arm, T)
        k = np.nanargmin(np.abs(r["q_rad"][:, 1:] - q[1:]).max(axis=1))
        assert r["q_rad"][k, 0] == pytest.approx(math.radians(want), abs=1e-9)


@pytest.mark.parametrize("turns", ((10.2, 10.95), (-10.95, -10.2), (3.2, 3.95)))
def test_19_a_path_in_a_range_many_turns_away(turns):
    """直す前: 10.2〜10.95 回転の範囲の中の道が見つからない(0 から 4 回転までしか数えなかった)。"""
    arm = AK.arm_with_tool(AK.arm_preset(), 0.15)
    arm["limits"][0] = 2 * math.pi * np.array(turns)
    q = np.tile(np.radians([0, -70, 90, -110, -90, 10.0]), (100, 1))
    q[:, 0] = 2 * math.pi * (np.mean(turns) + np.linspace(-0.35, 0.35, 100))
    H = AK.arm_fk(arm, q)["tip"]
    r = AP.arm_path(arm, H[:, :3, 3], H[0, :3, 2], rolls=4)
    assert r["q_rad"].shape == q.shape
    assert r["ok"] and AK.arm_fk(arm, r["q_rad"])["within_limits"].all() and not r["turns_capped"][0]
