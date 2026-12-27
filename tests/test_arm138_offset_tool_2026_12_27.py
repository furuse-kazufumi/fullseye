# -*- coding: utf-8 -*-
"""横にずれた工具(``offset_m``)と、範囲の無い関節(None)を、ほかの物・動きの途中・MoveIt の形でも正しく扱うか。"""
from __future__ import annotations

import json
import math

import numpy as np
import pytest

import armcell as AC
import armkin as AK
import armmoveit as M
import armpath as AP
import armplan as PL
import armreach as AR

FAR = ("far", 0, (0, 0, 50), (0, 0, 50), 0.01)


def _tooled(off, u, L, body=(FAR,)):
    return dict(AK.arm_with_tool(AK.arm_preset(), L, direction=u, offset_m=off), body=body, apart=())


def _lines(arm, q, k=1201):
    """工具と取り付け部の上の点 (行, 2 k, 3)。始点は最後のリンクの姿勢から別に求める。"""
    F = AK.arm_fk(AK.arm_with_tool(AK.arm_preset(), 0.0), np.atleast_2d(q))["tip"]
    begin, tip = F[:, :3, :3] @ arm["tool_start"] + F[:, :3, 3], AK.arm_fk(arm, np.atleast_2d(q))["tip"][:, :3, 3]
    f = np.linspace(0, 1, k)[None, :, None]
    return np.concatenate([a[:, None] + (b - a)[:, None] * f for a, b in ((begin, tip), (F[:, :3, 3], begin))], axis=1)


def _box(P, T, half):
    p = (P - T[:3, 3]) @ T[:3, :3]
    return np.linalg.norm(p - np.clip(p, -half, half), axis=-1)


def test_the_gap_to_things_is_from_the_true_tool_and_its_mount():
    rng, signs = np.random.default_rng(4), []
    for _ in range(80):
        off, u, L = rng.uniform(-0.3, 0.3, 3), rng.normal(size=3), rng.uniform(0.05, 0.3)
        arm, q = _tooled(off, u, L), rng.uniform(-2.7, 2.7, 6)
        P = _lines(arm, q)[0]
        T, half = np.eye(4), rng.uniform(0.01, 0.05, 3)
        T[:3, 3] = P[rng.integers(len(P))] + rng.uniform(-0.06, 0.06, 3)
        s = P[rng.integers(len(P))] + rng.uniform(-0.03, 0.03, (4, 3))
        c = np.array([[0, 0, 0], [0.05, 0, 0], [0, 0.05, 0]]) + s[0]
        r = AP.arm_clearance(arm, q, things={"box": {"box": tuple(2 * half), "pose": T}, "scan": {"points": s, "radius_m": 0.002},
                                             "sheet": {"vertices": c, "faces": [[0, 1, 2]]}})["each"]
        want = {"box": _box(P, T, half).min(), "scan": np.linalg.norm(P[:, None] - s, axis=2).min() - 0.002}
        for name, w in want.items():
            assert w - 0.005 - 3e-4 < r[name]["gap_m"] <= w - 0.005 + 1e-12
            signs.append(r[name]["gap_m"] < 0)
        corner = np.linalg.norm(P[:, None] - c, axis=2).min() - 0.005
        assert r["sheet"]["gap_m"] <= corner + 1e-12
    assert len(signs) == 160 and set(signs) == {True, False}


@pytest.mark.parametrize("off, u, L", (((0.25, 0, 0), (-1, 0, 0), 0.24), ((0, -0.3, 0.05), (0, 1, 0.1), 0.2), ((0.1, 0.1, 0), (0, 0, 1), 0.2)))
def test_a_thing_passed_on_the_way_is_seen(off, u, L):
    """始点が先端より遠い工具: 先端の届く長さで動きを見積もると、途中で始点がぶつかる物を見落とす。"""
    arm, rng, hits = _tooled(off, u, L), np.random.default_rng(8), 0
    reach = PL._cell(AK._check_arm(arm), np.zeros((1, 6)), None, {"p": {"points": [[9, 9, 9]], "radius_m": 0.01}}, (), (), 0.005, None)
    lever = dict(zip(reach.names, reach._levers()))
    assert lever["tool"][5] >= np.linalg.norm(off) - 1e-12 and lever["tool mount"][5] >= np.linalg.norm(off) - 1e-12
    for _ in range(12):
        a = rng.uniform(-2.5, 2.5, 6)
        b = a + rng.uniform(-1.2, 1.2, 6)
        P = _lines(arm, a + (b - a) * np.linspace(0, 1, 801)[:, None], 101)
        T, half = np.eye(4), np.full(3, 0.01)
        T[:3, 3] = P[400, rng.integers(P.shape[1])] + rng.uniform(-0.02, 0.02, 3)
        true = _box(P, T, half).min() - 0.005
        r = PL.arm_motion_clearance(arm, np.stack([a, b]), things={"box": {"box": (0.02, 0.02, 0.02), "pose": T}})
        assert r["complete"] and r["proved_m"] <= true + 1e-12 and r["gap_m"] <= true + 1e-3
        hits += true < 0
    assert hits >= 3


def test_the_mount_has_a_name_that_can_be_used_and_not_taken():
    arm = AK.arm_with_tool(AK.arm_preset(), 0.1, offset_m=(0.1, 0, 0))
    with pytest.raises(ValueError, match="taken"):
        AC.arm_with_rods(arm, {"tool mount": ((0, 0, 0), (0, 0, 0), 0.01)})
    part = np.eye(4)
    part[:3, 3] = -0.05, 0, -0.1                       # a box on the mount, 0.1 m behind the tip
    q = np.radians([10, -60, 80, -100, -80, 5])
    free = AC.arm_attach(arm, "part", {"box": (0.02, 0.02, 0.02)}, part, touch=("tool", "tool mount"))
    seen = AC.arm_attach(arm, "part", {"box": (0.02, 0.02, 0.02)}, part, touch=("tool",))
    said = "part: goes through tool mount in the hand, which is not named in touch"
    assert AP.arm_clearance(free, q)["notes"].count(said) == 0
    assert AP.arm_clearance(seen, q)["notes"].count(said) == 1
    things = {"wall": {"box": (0.01, 1, 1), "pose": np.eye(4)}}
    assert AP.arm_clearance(arm, q, things=things, leave_out=(("tool mount", "wall"),))["leave_out"] == (("tool mount", "wall"),)


def test_moveit_there_and_back_with_an_offset_tool():
    arm = AK.arm_with_tool(AK.arm_preset(), 0.12, direction=(1, 0.2, 0.5), offset_m=(0.08, -0.05, 0.02))
    part = np.eye(4)
    part[:3, 3] = 0.01, 0.02, 0.03
    held = AC.arm_attach(arm, "part", {"box": (0.02, 0.04, 0.03)}, part, touch=("tool", "tool mount"))
    w = M.arm_urdf_write(held)
    assert w["links"]["tool mount"] == w["links"]["tool"] and any(n.startswith("tool and tool mount: written") for n in w["notes"])
    back = AK.arm_from_urdf(w["urdf"], tip_link=w["links"]["tool"])
    q = np.random.default_rng(1).uniform(-2.5, 2.5, (200, 6))
    assert np.abs(AK.arm_fk(back, q)["tip"] - AK.arm_fk(arm, q)["tip"]).max() < 1e-12
    T = np.eye(4)
    T[:3, 3] = 0.4, 0.1, 0.2
    s = M.arm_scene_write(held, {"box": {"box": (0.1, 0.2, 0.3), "pose": T}}, q[0], leave_out=(("tool mount", "box"),))
    r = M.arm_scene_read(json.loads(json.dumps(s["msg"])))
    assert r["things"]["box"]["box"] == pytest.approx((0.1, 0.2, 0.3)) and np.allclose(r["things"]["box"]["pose"], T, atol=1e-12)
    x = r["attached"]["part"]
    assert np.allclose(np.linalg.inv(arm["tool"]) @ x["pose"], part, atol=1e-12)
    assert x["touch"].count(w["links"]["tool"]) == 1


def test_joints_without_a_range_or_a_speed_go_through_every_op():
    """``limits`` の None(無制限)を直接読んで TypeError になっていた。inf と同じ答えになる。"""
    a = AK.arm_with_tool(AK.arm_preset(), 0.1, offset_m=(0.05, 0, 0))
    lim, spd = a["limits"].astype(object), a["speed"].astype(object)
    lim[0], lim[5], spd[0] = None, None, None
    none = dict(a, limits=lim, speed=spd)
    inf = AK._check_arm(none)
    q = np.radians([[10, -60, 80, -100, -80, 5], [40, -70, 90, -110, -80, 30]])
    T = AK.arm_fk(a, q)["tip"]
    box = np.eye(4)
    box[:3, 3] = 0.9, 0.9, 0.5
    kw = dict(things={"box": {"box": (0.1, 0.1, 0.1), "pose": box}})

    def answers(arm):
        w = M.arm_urdf_write(arm)
        return [PL.arm_motion_clearance(arm, q, **kw)["gap_m"], PL.arm_free_path(arm, q[0], q[1], **kw)["q_rad"].tolist(),
                AR.arm_reach(arm, T, **kw)["poses"].tolist(), w["urdf"], w["notes"], M.arm_scene_write(arm, kw["things"], q[0])["msg"]]
    got, want = answers(none), answers(inf)
    assert len(got) == 6 and str(got) == str(want) and 'type="continuous"' in got[3]


@pytest.mark.parametrize("text", ("", "   ", "<robot", "<robot><group></robot>"))
def test_an_empty_srdf_says_so(text):
    with pytest.raises(ValueError, match="arm_srdf_read: the text is empty or not well-formed"):
        M.arm_srdf_read(text)


def test_the_lever_is_never_too_short():
    """動きの見積もり(てこの長さ)は、小さな動きで工具の点が実際に動く長さより小さくならない。"""
    rng, ratio = np.random.default_rng(2), []
    for _ in range(40):
        arm = _tooled(rng.uniform(-0.3, 0.3, 3), rng.normal(size=3), rng.uniform(0.02, 0.4))
        cell = PL._cell(AK._check_arm(arm), np.zeros((1, 6)), 0.0, None, (), (), 0.005, None)
        a, d = rng.uniform(-math.pi, math.pi, 6), rng.normal(size=6) * 1e-4
        P = _lines(arm, np.stack([a, a + d]), 50)
        way = np.linalg.norm(P[1] - P[0], axis=1)
        for name, part in (("tool", way[:50]), ("tool mount", way[50:])):
            ratio.append(part.max() / float(np.abs(d) @ cell._levers()[cell.names.index(name)]))
    assert len(ratio) == 80 and max(ratio) <= 1
