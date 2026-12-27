# -*- coding: utf-8 -*-
"""arm_reach: 答えの全部の枝を 1 本ずつ数え上げた独立の答えと比べる。"""
from __future__ import annotations

import math

import numpy as np
import pytest

import armkin as AK
import armpath as AP
from armreach import arm_reach

D = np.radians
FLOOR = {"floor_z_m": 0.0, "mounted": ("base",)}


def _arm():
    return AK.arm_with_tool(AK.arm_preset("ur5e"), 0.12)


def _poses(arm, n, seed=0):
    q = np.random.default_rng(seed).uniform(-2.2, 2.2, (n, 6))
    return AK.arm_fk(arm, q)["tip"]


def _seven():
    return AK.arm_from_dh([(0, .34, 0, -90), (0, 0, 0, 90), (0, .4, 0, 90), (0, 0, 0, -90), (0, .4, 0, -90), (0, 0, 0, 90),
                           (0, .126, 0, 0)], convention="standard", length_unit="m", angle_unit="deg", limits=[(-170, 170)] * 7)


def _by_hand(arm, T, q, near=None):
    """The columns of one answer, each by another way than in the module."""
    c = AP.arm_clearance(arm, q, **FLOOR)
    lo, hi = np.degrees(arm["limits"]).T
    room = np.minimum(np.degrees(q) - lo, hi - np.degrees(q))
    return {"smallest": AK.arm_manipulability(arm, q)["smallest"], "margin_deg": room.min(), "floor_m": c["floor"]["gap_m"],
            "self_m": c["self"]["gap_m"], "gap_m": min(c["floor"]["gap_m"], c["self"]["gap_m"])}


def test_the_condition_is_asked_of_every_answer_and_the_best_that_fits_is_shown():
    arm = _arm()
    T = np.concatenate([_poses(arm, 60), _poses(arm, 1) + np.array([[0, 0, 0, 3.0]] + [[0] * 4] * 3)])
    r = arm_reach(arm, T, "margin_deg > 25 and gap_m > 0.03", sort="-smallest", **FLOOR)
    t, kept = r["table"], set(r["poses"].tolist())
    differs = 0
    for i, pose in enumerate(T):
        every = [_by_hand(arm, pose, q) for q in AK.arm_ik(arm, pose)["q_rad"] if not np.isnan(q[0])]
        assert t["answers"][i] == len(every) and t["reachable"][i] == bool(every)
        fit = [a for a in every if a["margin_deg"] > 25 and a["gap_m"] > 0.03]
        assert (i in kept) == bool(fit)
        if not every:
            assert np.isnan(r["q_rad"][i]).all() and np.isnan(t["smallest"][i]) and t["why"][i] == "unreachable"
            continue
        clear = [a for a in every if a["gap_m"] >= 0]
        best = max(fit or clear or every, key=lambda a: a["smallest"])
        differs += bool(fit) and best["smallest"] < max(a["smallest"] for a in every) - 1e-9
        some_ = _by_hand(arm, pose, r["q_rad"][i]).items()
        assert len(some_) > 0
        for k, v in some_:
            assert t[k][i] == pytest.approx(v, rel=1e-9, abs=1e-12)
        assert t["smallest"][i] == pytest.approx(best["smallest"], rel=1e-7)
        assert np.allclose(AK.arm_fk(arm, r["q_rad"][i])["tip"], pose, atol=1e-9)
    assert 0 < len(kept) < 60 and differs             # some would be lost if only the first choice were judged
    assert list(np.argsort(-t["smallest"][r["poses"]], kind="stable")) == list(range(len(kept)))
    assert r["best"] == r["poses"][0] and set(r["dropped"].tolist()) == set(range(61)) - kept == set(r["reasons"])


def test_ranking_steps_speak_of_poses_and_keep_their_numbers():
    arm = _arm()
    T = _poses(arm, 40, 1)
    score = np.random.default_rng(3).permutation(40).astype(float)
    r = arm_reach(arm, T, "gap_m > 0 then top(score, 5)", sort="-score", values={"score": score}, **FLOOR)
    free = arm_reach(arm, T, "gap_m > 0", **FLOOR)["poses"]
    assert 5 < len(free) < 40
    assert r["poses"].tolist() == sorted(free.tolist(), key=lambda i: -score[i])[:5]
    assert "top(score, 5)" in "".join(r["reasons"].values())
    k = int(free[3])
    near = arm_reach(arm, T, "gap_m > 0 then nearest(%d, 3, score)" % k, values={"score": score}, **FLOOR)
    assert set(near["poses"].tolist()) == set(sorted(free.tolist(), key=lambda i: abs(score[i] - score[k]))[:3])
    lost = int(np.setdiff1d(np.arange(40), free)[0])
    with pytest.raises(ValueError, match="value"):    # a dropped pose cannot be the sample
        arm_reach(arm, T, "gap_m > 0 then nearest(%d, 3, gap_m)" % lost, **FLOOR)


def test_full_turns_nearest_to_where_the_arm_stands():
    arm = _arm()
    q = D([200, -70, 90, -110, -90, 10])
    r = arm_reach(arm, AK.arm_fk(arm, q)["tip"], sort="move_deg", start_rad=q)
    assert r["table"]["move_deg"][0] == pytest.approx(0, abs=1e-6) and np.allclose(r["q_rad"][0], q)
    assert r["table"]["margin_deg"][0] == pytest.approx(70)      # elbow 160 - 90
    assert r["table"]["margin_joint"][0] == arm["joint_names"][2]


def test_a_singular_pose_is_reachable_and_says_so():
    arm = _arm()
    arm["limits"] = arm["limits"].copy()
    arm["limits"][0] = D([-60, 60])                    # the other shoulder, which is not singular, is out of range
    T = AK.arm_fk(arm, D([20, -70, 90, -110, 0, 10]))["tip"]     # axis 4 parallel to axis 6
    k = AK.arm_ik(arm, T)
    assert k["why"] == "limit" and "singular" in k["reason"]     # "limit" alone would hide the answer
    r = arm_reach(arm, T)
    assert r["found"] and r["table"]["smallest"][0] < 1e-5
    assert np.allclose(AK.arm_fk(arm, r["q_rad"][0])["tip"], T, atol=1e-5)
    r = arm_reach(arm, T, "smallest > 0.01")
    assert not r["found"] and r["best"] is None and "smallest" in r["reasons"][0]


def test_turning_about_the_tool_reaches_more():
    arm = AK.arm_with_tool(AK.arm_from_dh(
        [(0, .1625, 0, 90), (0, 0, -.425, 0), (0, 0, -.3922, 0), (0, .1333, 0, 90), (0, .0997, 0, -90), (0, .0996, 0, 0)],
        convention="standard", length_unit="m", angle_unit="deg", limits=[(-180, 180)] * 5 + [(-20, 20)]), .12)
    T = _poses(arm, 40, 2)
    a, b = arm_reach(arm, T), arm_reach(arm, T, task="axis", rolls=36)
    assert set(a["poses"].tolist()) < set(b["poses"].tolist())
    lost = [a["reasons"][i] for i in a["dropped"].tolist() if a["table"]["why"][i] == "limit"]
    assert len(lost) > 0
    assert any("joint6" in x for x in lost)
    tip = AK.arm_fk(arm, b["q_rad"][b["poses"]])["tip"]
    assert np.allclose(tip[:, :3, 2:], T[b["poses"], :3, 2:], atol=1e-9)


def test_an_arm_without_a_closed_form_and_without_a_body():
    arm = _seven()
    T = AK.arm_fk(arm, np.random.default_rng(5).uniform(-1.5, 1.5, (4, 7)))["tip"]
    T = np.concatenate([T, T[:1] + np.array([[0, 0, 0, 5.0]] + [[0] * 4] * 3)])
    r = arm_reach(arm, T)
    assert set(r["poses"].tolist()) == {0, 1, 2, 3} and r["table"]["why"][4] == "unreachable"
    assert "gap_m" not in r["table"] and any("no body" in x for x in r["notes"]) and any("no proof" in x for x in r["notes"])
    again = arm_reach(arm, T[::-1])                   # the answer of a pose does not hang on its neighbours
    assert np.array_equal(again["q_rad"][::-1], r["q_rad"], equal_nan=True)
    r = arm_reach(arm, T, "gap_m > -1", radius_m=.05)
    assert len(r["poses"]) == 4 and r["table"]["gap_complete"][4] is None
    with pytest.raises(ValueError, match="radius_m"):
        arm_reach(arm, T, floor_z_m=0.0)


def test_sliding_joints_have_their_own_columns():
    arm = AK.arm_from_dh([(0, 0, .3, 0), (0, 0, .3, 0), (0, 0, 0, 0)], convention="standard", length_unit="m",
                         angle_unit="rad", prismatic=[False, False, True], limits=[(-2, 2), (-2, 2), (0, .4)])
    q = np.array([.3, .5, .1])
    r = arm_reach(arm, AK.arm_fk(arm, q)["tip"], start_rad=q)
    assert r["table"]["margin_m"][0] == pytest.approx(.1, abs=1e-6)
    assert r["table"]["margin_deg"][0] == pytest.approx(math.degrees(1.5), abs=1e-4)
    assert r["table"]["move_m"][0] == pytest.approx(0, abs=1e-6)


def test_what_was_not_looked_at_is_said():
    arm = _arm()
    T = _poses(arm, 5)
    r = arm_reach(arm, T)
    assert len(r["notes"]) > 0
    assert any("no floor" in x for x in r["notes"])
    r = arm_reach(arm, T, floor_z_m=0.0)              # the base stands on the floor and was not named
    assert len(r["notes"]) > 0
    assert any(x.startswith("base:") and "mounted" in x for x in r["notes"])
    assert all(r["table"]["gap_m"] < 0) and any("go through" in x for x in r["notes"])


def test_no_answer_at_all_and_refused_input():
    arm = _arm()
    T = _poses(arm, 3)
    T[:, 0, 3] += 5
    r = arm_reach(arm, T, "gap_m > 0 then top(smallest, 2)", **FLOOR)
    assert not r["found"] and r["best"] is None and len(r["poses"]) == 0 and len(r["reasons"]) == 3
    for bad, match in (({"where": "smalest > 1"}, "smallest"), ({"sort": "why"}, "sort"), ({"sort": "--smallest"}, "sort"),
                       ({"task": "position"}, "task"), ({"values": {"gap_m": [1, 2, 3]}}, "gap_m"),
                       ({"values": {"score": [1, 2]}}, "score"), ({"rolls": 0}, "rolls"), ({"reasons": True}, "reasons"),
                       ({"start_rad": [0, 0]}, "start_rad")):
        with pytest.raises(ValueError, match=match):
            arm_reach(arm, T, **bad)
