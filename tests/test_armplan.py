# -*- coding: utf-8 -*-
"""道の途中のすき間と、ぶつからない道筋: 細かく刻んだ独立の計算(arm_clearance)と比べる。"""
from __future__ import annotations

import math

import numpy as np
import pytest

import armcell as AC
import armkin as AK
import armpath as AP
import armplan as PL

D = np.radians


def _arm():
    return AK.arm_with_tool(AK.arm_preset("ur5e"), 0.12)


def _at(x, y, z):
    T = np.eye(4)
    T[:3, 3] = x, y, z
    return T


def _least(arm, q, **kw):
    c = AP.arm_clearance(arm, q, **kw)
    return min(c[k]["gap_m"] for k in ("floor", "sheet", "self", "things") if c[k])


def _dense(q, step=0.004):
    t = np.arange(len(q))
    fine = np.unique(np.concatenate([np.linspace(i, i + 1, 2 + int(np.abs(q[i + 1] - q[i]).max() / step)) for i in t[:-1]]))
    return np.stack([np.interp(fine, t, q[:, j]) for j in range(q.shape[1])], 1)


CELL = {"floor_z_m": 0.0, "mounted": ("base",),
        "things": {"wall": {"box": (.5, .04, .6), "pose": _at(.65, 0, .3)}, "scan": {"points": [[-.3, .4, .5], [.2, .5, .9]], "radius_m": .02}}}


def _slider():
    return AK.arm_from_dh([(0, .1, .3, 90), (0, .2, 0, 0), (0, 0, .45, 0), (0, .1, .2, 30)], convention="standard", length_unit="m",
                          angle_unit="deg", prismatic=[False, True, False, False], limits=[(-180, 180), (0, .6), (-170, 170), (-170, 170)])


def test_no_gap_shrinks_faster_than_the_rate_says():
    rng = np.random.default_rng(0)
    held = AC.arm_with_rods(_arm(), {"part": ((.05, 0, .02), (-.05, 0, .02), .02)})
    tight = 0
    for arm, radius in ((held, None), (_arm(), .04), (_slider(), .03)):
        a = rng.uniform(-1.5, 1.5, (400, arm["n"]))
        a[:, arm["prismatic"]] = np.abs(a[:, arm["prismatic"]]) / 3
        d = rng.normal(size=a.shape) * 0.02 * (rng.random(a.shape) < .4)
        kw = {**CELL, "mounted": ()}
        cell = PL._cell(arm, np.concatenate([a, a + d]), 0.0, kw["things"], (), (), .005, radius)
        A, B = cell.gaps(a), cell.gaps(a + d)
        both = np.isfinite(A) & np.isfinite(B)
        change, most = np.abs(np.where(both, A, 0) - np.where(both, B, 0)), cell.move(a, a + d)
        assert (change <= most + 1.1e-5).all()          # 0.01 mm: the accuracy for points
        tight = max(tight, (change[most > 1e-3] / most[most > 1e-3]).max())
    assert tight > 0.5                                 # and it is not idly large


def test_the_proved_value_lies_below_every_place_of_the_motion():
    rng, arm = np.random.default_rng(1), _arm()
    for _ in range(5):
        q = np.cumsum(rng.normal(size=(4, 6)) * .5, axis=0) + D([0, -90, 90, -90, -90, 0])
        r = PL.arm_motion_clearance(arm, q, **CELL)
        least = _least(arm, _dense(q), **CELL)
        assert r["proved_m"] <= least + 1e-12 and r["gap_m"] <= least + 1e-3
        assert 0 <= r["gap_m"] - r["proved_m"] <= 1e-3 + 1e-12
        k = min(int(r["at"]), 2)
        here = q[k] + (r["at"] - k) * (q[k + 1] - q[k])
        assert _least(arm, here, **CELL) == pytest.approx(r["gap_m"], abs=1e-9)


def test_a_thin_plate_between_two_free_rows():
    arm = _arm()
    q = np.stack([D([140, -60, 80, -110, -90, 0]), D([220, -60, 80, -110, -90, 0])])
    plate = {"plate": {"box": (.3, .001, 1.), "pose": _at(.6, 0, .5)}}
    assert _least(arm, q, things=plate) > .05
    r = PL.arm_motion_clearance(arm, q, things=plate)
    assert r["gap_m"] < 0 and 0 < r["at"] < 1 and r["parts"][1] == "plate"
    assert len(r["notes"]) > 0
    assert any("no floor" in x for x in r["notes"])


def _across():
    """Start and goal on the two sides of the wall, with the same bend of the arm."""
    q = D([167, -70, 100, -120, -90, 0])
    return q + D([-45, 0, 0, 0, 0, 0]), q + D([45, 0, 0, 0, 0, 0])


def test_a_way_round_the_wall():
    arm = _arm()
    arm["limits"] = arm["limits"].copy()
    arm["limits"][0] = D([80, 280])                  # not round the back: it has to go over
    a, b = _across()
    assert _least(arm, np.stack([a, b]), **CELL) > .02
    assert PL.arm_motion_clearance(arm, np.stack([a, b]), **CELL)["gap_m"] < 0
    for seed in range(2):
        r = PL.arm_free_path(arm, a, b, clearance_m=.015, seed=seed, **CELL)
        assert r["ok"] and r["why"] == "ok" and r["nodes"] > 0 and len(r["corners"])
        q = r["q_rad"]
        assert np.array_equal(q[0], a) and np.allclose(q[-1], b, atol=1e-15) and np.abs(np.diff(q, axis=0)).max() <= D(2) + 1e-9
        assert (q >= arm["limits"][:, 0]).all() and (q <= arm["limits"][:, 1]).all()
        least = _least(arm, _dense(q), **CELL)
        assert least >= r["proved_m"] >= .015 - 1e-9 and r["gap_m"] >= least - 1e-3
        again = PL.arm_free_path(arm, a, b, clearance_m=.015, seed=seed, **CELL)
        assert np.array_equal(again["q_rad"], q) and again["rows_checked"] == r["rows_checked"]


def test_the_straight_way_is_taken_when_free_and_the_nearest_goal():
    arm = _arm()
    a = D([120, -70, 90, -110, -90, 0])
    goals = np.stack([a + D([-60, 0, 0, 0, 0, 0]), a + D([-20, 0, 0, 0, 0, 0]), D([0, 90, 0, 0, 0, 0])])
    r = PL.arm_free_path(arm, a, goals, **CELL)
    assert r["ok"] and r["goal"] == 1 and r["nodes"] == 0 and not len(r["corners"])


def test_not_found_is_said_as_such():
    arm = _arm()
    arm["limits"] = arm["limits"].copy()
    arm["limits"][0] = D([80, 280])
    a, b = _across()
    # two joints in a plane, a post beside the first link: joint 1 cannot get past it, whatever joint 2 does
    flat = AK.arm_from_dh([(0, 0, .5, 0), (0, 0, .3, 0)], convention="standard", length_unit="m", angle_unit="rad", limits=[(-3, 3)] * 2)
    post = {"post": {"box": (.02, .02, 1.), "pose": _at(.3 * np.cos(1), .3 * np.sin(1), 0)}}
    r = PL.arm_free_path(flat, [0, 1], [2, 1], things=post, radius_m=.02, max_nodes=300)
    assert not r["ok"] and r["why"] == "not_found" and r["q_rad"].shape == (0, 2) and r["goal"] is None and r["nodes"] >= 300
    assert "no proof" in PL.arm_free_path.__doc__
    r = PL.arm_free_path(arm, a, D([167, -70, 100, -120, -90, 0]), **CELL)
    assert r["why"] == "goal" and r["parts"][1] == "wall" and r["gap_m"] < .01
    r = PL.arm_free_path(arm, D([167, -70, 100, -120, -90, 0]), a, **CELL)
    assert r["why"] == "start"
    r = PL.arm_free_path(arm, a, a + D([-90, 0, 0, 0, 0, 0]), **CELL)
    assert r["why"] == "goal" and "range" in r["parts"][0]


def test_refused():
    arm = _arm()
    a, b = _across()
    for bad, match in (({"clearance_m": 0}, "clearance_m"), ({"max_nodes": 1.5}, "max_nodes"), ({"seed": -1}, "seed"), ({"step_deg": np.nan}, "step_deg")):
        with pytest.raises(ValueError, match=match):
            PL.arm_free_path(arm, a, b, **bad)
    with pytest.raises(ValueError, match="goal_rad"):
        PL.arm_free_path(arm, a, [0, 0])
    with pytest.raises(ValueError, match="radius_m"):
        PL.arm_motion_clearance(_slider(), [[0, 0, 0, 0]])


def test_the_sheet_is_measured_exactly():
    """直す前: 棒を 101 点に刻んだ値で、すき間が大きめに出た。"""
    arm, rng = _arm(), np.random.default_rng(3)
    for q in rng.uniform(-1.5, 1.5, (20, 6)):
        H = _at(*rng.uniform(-.4, .4, 3))
        size = ((-.02, .05), (-.01, .03))
        thin = {"s": {"box": (.07, .04, 1e-12), "pose": H @ _at(.015, .01, 0)}}
        c = AP.arm_clearance(arm, q, sheet_pose=H, sheet_size_m=size, things=thin, leave_out=[("tool", "s")])
        assert c["sheet"]["gap_m"] == pytest.approx(c["things"]["gap_m"], abs=1e-11)


def test_the_example_with_boxes_holds_at_every_place(monkeypatch):
    """見本の動きの全部を、道筋の計算を通らない細かい刻みで見直す。"""
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "examples"))
    import arm_picks_box as E
    p = E.plan(1)
    names = ["box %d" % i for i in range(len(p["boxes"]))]
    every = {**p["cell"], **{n: {"box": s, "pose": T} for n, (s, T) in zip(names, p["boxes"])}}
    mine = names[p["box"]]
    rest = {n: x for n, x in every.items() if n != mine}
    put = {**rest, mine: {"box": p["boxes"][p["box"]][0], "pose": p["put"]}}
    base, tool = [("base", "table")], [("tool", n) for n in names]
    down_on = [(n, "table") for n in {a for a, _ in p["touch"]}]
    for arm, q, things, skip, r in ((p["wide"], p["there"]["q_rad"], every, base, p["there"]), (p["wide"], p["down"], every, base + tool, p["near"]),
                                    (p["full"], p["up"], rest, base + p["touch"], p["lift"]), (p["full"], p["carry"]["q_rad"], rest, base, p["carry"]),
                                    (p["full"], p["drop"], rest, base + down_on, p["into"]), (p["wide"], p["drop"], put, base + [("tool", mine)], p["away"])):
        least = _least(arm, _dense(q, .01), things=things, leave_out=skip, tool_radius_m=1e-4)
        assert least >= r["proved_m"] > 0 and least >= r["gap_m"] - 1e-3
    for q, skip, r in ((p["up"], p["touch"], p["lift"]), (p["drop"][::-1], down_on, p["into"])):      # the box and what it lies on, on their own
        alone = {n: rest[n] for _, n in skip}
        only = {**p["full"], "body": [b for b in p["full"]["body"] if b[0].startswith("part")]}
        far = np.array([AP.arm_clearance(only, y, things=alone, tool_radius_m=1e-4, leave_out=[("tool", n) for n in alone])["things"]["gap_m"]
                        for y in _dense(q, .004)])
        k = int(np.argmax(far >= .003 + 1e-3))
        assert k > 0 and far[k:].min() >= r["proved_m"] and far[:k].min() >= far[0] - 1e-3
    for q, r, things in ((p["down"][-1], p["close"], every), (p["drop"][0], p["let_go"], put)):
        some_ = np.linspace(E.OPENING, p["width"], 12)
        assert len(some_) > 0
        for w in some_:       # exact shapes on the way, not the straight pieces between eight
            c = AP.arm_clearance(AC.arm_with_rods(p["arm"], E.gripper(w)), q, things=things, tool_radius_m=1e-4, leave_out=base + tool + [
                (n, mine) for n in E.gripper(w) if "pad" in n])
            assert c["things"]["gap_m"] >= r["proved_m"] - 1e-4 and c["self"]["gap_m"] > 0
    # the legs follow each other without a jump, and the box is wholly inside its rods and in the tray
    for a, b in ((p["there"]["q_rad"], p["down"]), (p["up"], p["carry"]["q_rad"]), (p["carry"]["q_rad"], p["drop"])):
        assert np.allclose(a[-1], b[0], atol=1e-9)
    size, B = p["boxes"][p["box"]]
    corner = (np.stack(np.meshgrid(*[[-.5, .5]] * 3), -1).reshape(-1, 3) * size) @ B[:3, :3].T + B[:3, 3]
    cover = AP.arm_clearance(p["full"], p["up"][0], things={"corner %d" % k: {"points": c[None]} for k, c in enumerate(corner)})
    some_ = cover["each"].values()
    assert len(some_) > 0
    assert all(x["gap_m"] <= 2e-5 and x["part"].startswith("part") for x in some_)
    at = corner @ (p["put"] @ np.linalg.inv(B))[:3, :3].T + (p["put"] @ np.linalg.inv(B))[:3, 3]
    assert (np.abs(at[:, :2] - E.TRAY) < np.array(E.TRAY_SIZE[:2]) / 2).all() and at[:, 2].min() == pytest.approx(0, abs=1e-9)


def _rise(arm, start, to, n=9):
    """Joint values that move the tip straight from ``start`` by ``to``."""
    T = np.tile(AK.arm_fk(arm, start)["tip"], (n, 1, 1))
    T[:, :3, 3] += np.linspace(0, 1, n)[:, None] * np.array(to)
    out = [np.asarray(start, float)]
    for t in T[1:]:
        a = AK.arm_ik(arm, t)["q_rad"]
        a = AK._nearest_turns(arm, a[~np.isnan(a[:, 0])], out[-1])
        out.append(a[np.argmin(np.abs(a - out[-1]).max(axis=1))])
    return np.array(out)


def test_a_part_that_is_lifted_is_compared_once_it_has_left():
    q0 = D([167, -70, 100, -120, -90, 0])
    arm = AC.arm_with_rods(_arm(), {"part": ((-.02, 0, .02), (.02, 0, .02), .02)})
    tip = AK.arm_fk(arm, q0)["tip"][:3, 3]
    below = {"below": {"box": (.3, .3, .1), "pose": _at(*(tip - [0, 0, .04 + .05]))}}     # the part lies on it, gap 0
    up = _rise(arm, q0, (0, 0, .08))
    pair = ("part", "below")
    assert PL.arm_motion_clearance(arm, up, things=below)["gap_m"] == pytest.approx(0, abs=1e-6)
    r = PL.arm_motion_clearance(arm, up, things=below, leaving=[pair])
    x = r["leaving"][0]
    assert x["parts"] == pair and x["start_gap_m"] == pytest.approx(0, abs=1e-9) and x["pressed_m"] == 0
    assert x["gap_m"] == pytest.approx(.003, abs=1e-3) and 0 < x["left_at"] < 1 and x["proved_m"] > .0015
    assert r["proved_m"] <= x["proved_m"] and not any("apart" in n for n in r["notes"])
    # it comes back to the thing later: this is seen, though the pair touched at the start
    back = np.concatenate([up, up[::-1][1:]])
    r = PL.arm_motion_clearance(arm, back, things=below, leaving=[pair])
    assert r["gap_m"] == pytest.approx(0, abs=1e-6) and r["parts"] == pair and r["at"] == pytest.approx(len(back) - 1)
    # pushed down first, and never leaving
    down = _rise(arm, q0, (0, 0, -.01))
    r = PL.arm_motion_clearance(arm, np.concatenate([down, down[::-1][1:], up[1:]]), things=below, leaving=[pair])
    assert r["leaving"][0]["pressed_m"] == pytest.approx(.01, abs=1.1e-3) and any("closer" in n for n in r["notes"])
    side = _rise(arm, q0, (0, .02, 0))
    r = PL.arm_motion_clearance(arm, side, things=below, leaving=[pair])
    assert r["leaving"][0]["left_at"] is None and any("never came apart" in n for n in r["notes"])
    for bad in ([("part", "x")], [("prt", "below")]):
        with pytest.raises(ValueError, match="leaving"):
            PL.arm_motion_clearance(arm, up, things=below, leaving=bad)


def test_fingers_that_close_are_compared_on_the_way():
    arm, q = _arm(), D([167, -70, 100, -120, -90, 0])
    T = AK.arm_fk(arm, q)["tip"]

    def shape(w, z=0.0):
        return {"left": ((-w, 0, -.06), (-w, 0, z), .006), "right": ((w, 0, -.06), (w, 0, z), .006)}
    post = {"post": {"box": (.004, .004, .02), "pose": T @ _at(.03, 0, 0)}, "part": {"box": (.03, .03, .03), "pose": T}}
    ends = [shape(.05), shape(.0151)]
    for s in ends:                                     # free of the post in both shapes
        c = AP.arm_clearance(AC.arm_with_rods(arm, s), q, things={"post": post["post"]}, leave_out=[("tool", "post")])
        assert c["each"]["post"]["gap_m"] > .005
    r = PL.arm_gripper_clearance(arm, q, ends, things=post, leave_out=[("left", "part"), ("right", "part")])
    assert r["gap_m"] < 0 and r["parts"] == ("right", "post") and r["at"] == pytest.approx(20 / 34.9, abs=.15)
    assert any("not compared with the arm" in n for n in r["notes"]) and any("right - part" in n for n in r["notes"])
    rng = np.random.default_rng(0)                     # against many shapes on the way
    for _ in range(10):
        a, b = ({"f": (rng.uniform(-.1, .1, 3), rng.uniform(-.1, .1, 3), rng.uniform(.005, .02))} for _ in range(2))
        thing = {"b": {"box": rng.uniform(.01, .1, 3), "pose": _at(*(T[:3, 3] + rng.uniform(-.15, .15, 3)))}}
        r = PL.arm_gripper_clearance(arm, q, [a, b], things=thing, floor_z_m=-.1)
        least = np.inf
        for s in np.linspace(0, 1, 101):
            mix = {"f": tuple((1 - s) * np.asarray(u) + s * np.asarray(v) for u, v in zip(a["f"], b["f"]))}
            c = AP.arm_clearance(AC.arm_with_rods(arm, {"f": (*mix["f"][:2], float(mix["f"][2]))}), q, things=thing, floor_z_m=-.1,
                                 leave_out=[(p, "b") for p in AP.arm_clearance(arm, q)["parts"]], mounted=AP.arm_clearance(arm, q)["parts"])
            least = min(least, c["things"]["gap_m"], c["floor"]["gap_m"])
        assert r["proved_m"] <= least + 1e-12 and r["gap_m"] <= least + 1e-3 and r["gap_m"] - r["proved_m"] <= 1e-3 + 1e-12
    for bad, match in ((ends[0], "two shapes"), ([ends[0], {"left": ends[1]["left"]}], "other rods")):
        with pytest.raises(ValueError, match=match):
            PL.arm_gripper_clearance(arm, q, bad, things=post)
    with pytest.raises(ValueError, match="leave_out"):
        PL.arm_gripper_clearance(arm, q, ends, things=post, leave_out=[("thumb", "part")])


def test_the_gripper_of_the_example_has_the_printed_dimensions(monkeypatch):
    """手引き(2F-85_2F-140_General_PDF_20210623)の図 5-1・5-2 の数字: 開いて 149.3 mm・幅 152.4、閉じて 162.8・126.4。"""
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "examples"))
    import arm_picks_box as E
    for width, height, wide in ((.085, 149.3, 152.4), (0, 162.8, 126.4)):
        rods, more = E.robotiq_2f85(width)
        assert 149.3 + 1e3 * more == pytest.approx(height, abs=.15)
        pads = [r for n, r in rods.items() if "pad" in n]
        ends = np.array([[a, b] for a, b, _ in rods.values()])
        r = np.array([r for *_, r in rods.values()])[:, None]
        assert wide <= 2e3 * (np.abs(ends[..., 0]) + r).max() < wide + 12       # enclosed, by less than 6 mm on each side
        assert height <= 1e3 * (ends[..., 2] + r).max() + 149.3 < height + 6 and min(abs(a[0]) for a, *_ in pads) > width / 2


# ---------------------------------------------------------------- 4 回目の点検(REPORT_4.md)、番号は同じ
def test_r4_1_a_slide_without_limits_is_never_said_to_be_free_when_it_is_not():
    arm = AK.arm_from_dh([(0, .2, 0, 90), (90, 0, 0, 90), (0, 0, 0, 0)], convention="standard", length_unit="m", angle_unit="deg",
                         prismatic=[False, False, True])
    arm["body"] = [("carriage", 3, (0, 0, 0), (0, 0, .02), .02)]
    wall = [[r * math.cos(.6), r * math.sin(.6), z] for r in np.arange(.12, .6, .04) for z in np.arange(-.6, 1, .04)]
    for seed in (4, 18, 36, 54):                       # these went through something
        g = np.random.default_rng(seed)
        balls = []
        for _ in range(60):
            v = g.normal(size=3)
            v /= np.linalg.norm(v)
            balls.append(v * g.uniform(.65, 1.4) + [0, 0, .2])
        things = {"wall": {"points": wall, "radius_m": .03}, "balls": {"points": balls, "radius_m": .05}}
        r = PL.arm_free_path(arm, [0, 0, .3], [1.2, 0, .3], things=things, clearance_m=.005, seed=seed, max_nodes=400)
        assert r["ok"] and r["proved_m"] >= .005 * (1 - 1e-6)
        assert _least(arm, _dense(r["q_rad"]), things=things) >= r["proved_m"]


def test_r4_2_a_rod_that_is_too_short_at_the_ends_is_compared_in_between():
    arm = AK.arm_from_dh([(0, 0, 0, 90), (0, 0, 0, 90), (0, 0, .45, 0)], convention="standard", length_unit="m", angle_unit="deg",
                         prismatic=[False, True, False], limits=[(-180, 180), (0, .6), (-180, 180)])
    pair = ("joint 2 - 3", "joint 3 - 4")
    q = np.array([[0, .03, math.radians(-170)], [0, .45, math.radians(80)]])
    r = PL.arm_motion_clearance(arm, q, radius_m=.03)
    assert r["gap_m"] == pytest.approx(-.06, abs=1e-3) and r["proved_m"] <= -.06
    assert r["complete"] is False and r["left_out"][0]["parts"] == pair and r["left_out"][0]["from"] == 0 and 0 < r["left_out"][0]["to"] < .3
    rng = np.random.default_rng(3)
    for _ in range(40):
        q = rng.uniform([-3, 0, -3], [3, .6, 3], (2, 3))
        r = PL.arm_motion_clearance(arm, q, radius_m=.03)
        c = AP.arm_clearance(arm, q[0] + np.linspace(0, 1, 2001)[:, None] * (q[1] - q[0]), radius_m=.03)
        assert c["self"] is None or r["proved_m"] <= c["self"]["gap_m"] + 1e-12
        assert not r["complete"] or c["self_complete"]        # what was left out is said
        f = PL.arm_free_path(arm, q[0], q[1], radius_m=.03, clearance_m=.01, max_nodes=400)
        if f["ok"]:
            c = AP.arm_clearance(arm, _dense(f["q_rad"][math.ceil(f["clear_from"]):]), radius_m=.03)
            assert f["proved_m"] >= .01 * (1 - 1e-6) and (c["self"] is None or c["self"]["gap_m"] >= f["proved_m"] - 1e-12)
    still = PL.arm_motion_clearance(arm, [[0, .01, 0], [1, .02, 1]], radius_m=.03)       # never long enough
    assert math.isnan(still["proved_m"]) and still["complete"] is False


def test_r4_4_a_motion_that_leaves_the_joint_ranges_is_compared_and_named():
    arm = AK.arm_from_dh([(0, 0, 0, 0), (0, 0, 0, 0)], convention="standard", length_unit="m", angle_unit="deg", limits=[(-180, 180), (-80, 80)])
    arm["body"] = [("post", 1, (.1, 0, 0), (.5, 0, 0), .02), ("lever", 2, (0, 0, .03), (-.5, 0, .03), .02)]
    r = PL.arm_motion_clearance(arm, [[0, 0], [0, math.pi]], floor_z_m=-1.0)
    assert r["proved_m"] <= -.01 and r["parts"] == ("post", "lever") and any("outside the joint ranges" in n for n in r["notes"])


def _up_from_a_box(spare):
    arm, q0 = AK.arm_with_tool(AK.arm_preset(), .15), D([0, -90, 90, -90, -90, 0])
    T = AK.arm_fk(arm, q0)["tip"]
    U = T.copy()
    U[2, 3] += .1
    g = AK.arm_ik(arm, U)
    g = AK._nearest_turns(arm, g["q_rad"][g["ok"]], q0)
    # the tool is 5 mm thick; ``spare`` is what is left of the gap
    box = {"b": {"box": (.1, .1, .1), "pose": _at(*(T[:3, 3] - [0, 0, .05 + .005 + spare]))}}
    return arm, q0, g[np.abs(g - q0).max(axis=1).argmin()], {"things": box, "floor_z_m": 0.0, "mounted": "base"}


def test_r4_5_a_start_with_little_or_too_little_room_may_be_left():
    for spare in (.0051, .0053, .0060):                # just enough: refused before
        arm, a, b, kw = _up_from_a_box(spare)
        r = PL.arm_free_path(arm, a, b, clearance_m=.005, **kw)
        assert r["ok"] and r["proved_m"] >= .005 * (1 - 1e-6) and r["clear_from"] == 0 and r["start_gap_m"] == pytest.approx(spare)
        assert PL.arm_free_path(arm, b, a, clearance_m=.005, **kw)["ok"]
    for spare in (.0004, .003):                        # too little: only away from it
        arm, a, b, kw = _up_from_a_box(spare)
        r = PL.arm_free_path(arm, a, b, clearance_m=.005, **kw)
        assert r["ok"] and r["start_gap_m"] == pytest.approx(spare) and 0 < r["clear_from"] < len(r["q_rad"]) - 1
        assert r["proved_m"] >= .005 * (1 - 1e-6)
        q = r["q_rad"]
        t = np.linspace(0, len(q) - 1, 3000)
        g = np.array([AP.arm_clearance(arm, x[None], **kw)["things"]["gap_m"] for x in
                      np.stack([np.interp(t[:400], np.arange(len(q)), q[:, j]) for j in range(6)], 1)])
        assert g.min() >= spare - 1.1e-4 and (g[t[:400] >= r["clear_from"]] >= .005).all()
        # downwards there is no way
        assert PL.arm_free_path(arm, b, a, clearance_m=.005, **kw)["why"] == "goal"
    arm, a, b, kw = _up_from_a_box(-.001)
    assert PL.arm_free_path(arm, a, b, clearance_m=.005, **kw)["why"] == "start"


def test_r4_6_the_search_can_be_limited():
    flat = AK.arm_from_dh([(0, 0, .5, 0), (0, 0, .3, 0)], convention="standard", length_unit="m", angle_unit="rad", limits=[(-3, 3)] * 2)
    post = {"post": {"box": (.05, .05, .5), "pose": _at(.4 * math.cos(1.0), .4 * math.sin(1.0), 0)}}
    kw = dict(things=post, radius_m=.02, max_nodes=300)
    assert PL.arm_free_path(flat, [0, 1], [2, 1], **kw)["why"] == "not_found"
    r = PL.arm_free_path(flat, [0, 1], [2, 1], max_rows=100, **kw)
    assert r["why"] == "max_rows" and not r["ok"] and len(r["q_rad"]) == 0 and any("stopped by max_rows" in n for n in r["notes"])
    assert PL.arm_free_path(flat, [0, 1], [2, 1], max_s=1e-9, **kw)["why"] == "max_s"
    for bad in ({"max_rows": 0}, {"max_s": 0}):
        with pytest.raises(ValueError):
            PL.arm_free_path(flat, [0, 1], [2, 1], things=post, radius_m=.02, **bad)


def test_r4_8_and_9_the_notes_say_what_was_not_compared():
    arm, q = _arm(), D([0, -90, 90, -90, -90, 0])
    wall, level = np.eye(4), np.eye(4)
    wall[:3, :3], wall[0, 3] = [[0, 0, -1], [0, 1, 0], [1, 0, 0]], .9
    assert any("no floor" in n for n in PL.arm_motion_clearance(arm, q, things={"wall": {"plane": wall}})["notes"])
    assert not any("no floor" in n for n in PL.arm_motion_clearance(arm, q, things={"table": {"plane": level}})["notes"])
    parts = AP.arm_clearance(arm, q)["parts"]
    notes = PL.arm_motion_clearance(arm, q, things={}, floor_z_m=0.0, mounted=parts)["notes"]
    assert any("mounted" in n and "forearm" in n for n in notes)


def test_a_held_part_is_looked_at_all_along_the_motion():
    arm, q = _arm(), D([167, -70, 100, -120, -90, 0])
    T = AK.arm_fk(arm, q)["tip"]
    held = AC.arm_attach(arm, "bar", {"box": (.3, .03, .03)}, np.eye(4))
    way = _rise(arm, q, (0, 0, .1))
    post = {"post": {"box": (.02, .02, .02), "pose": _at(*(T[:3, 3] + T[:3, 0] * .13 + [0, 0, .05]))}}
    r = PL.arm_motion_clearance(held, way, things=post)
    assert r["gap_m"] < 0 and r["parts"][0].startswith("bar") and PL.arm_motion_clearance(arm, way, things=post)["gap_m"] > .05
    assert _least(held, _dense(way), things=post) >= r["proved_m"]
    assert len(r["notes"]) > 0
    assert not any("arm holds" in n for n in r["notes"])
    for x in (PL.arm_motion_clearance(arm, way, things=post), PL.arm_free_path(arm, way[0], way[-1], things=post)):
        assert any("what the arm holds was not looked at" in n for n in x["notes"])
    assert "only numpy" in PL.arm_free_path.__doc__ and "weight" in AC.arm_attach.__doc__
    # lifted off what it lies on, by the name of the part
    low = {"below": {"box": (.4, .4, .1), "pose": _at(*(T[:3, 3] - [0, 0, .015 + .05]))}}
    r = PL.arm_motion_clearance(held, way, things=low, leaving=[("bar", "below")])
    assert all(x["left_at"] is not None and not x["pressed_m"] for x in r["leaving"]) and r["proved_m"] > 0


def test_the_example_with_the_bar_shows_both_ways(monkeypatch):
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "examples"))
    import arm_carries_bar as E
    p = E.plan()
    blind, seen = p["ways"]["blind"], p["ways"]["seen"]
    assert blind["path"]["ok"] and blind["path"]["proved_m"] > 0 and blind["real"]["gap_m"] < 0
    assert seen["real"]["proved_m"] >= .004 and E.GATE < E.BAR[0] and E.turned(p, seen["path"]["q_rad"]).max() > 60
    # the bar itself, without rods: its places against the walls
    x = np.stack(np.meshgrid(*[np.linspace(-.5, .5, n) for n in (61, 9, 9)]), -1).reshape(-1, 3) * E.BAR
    hold = np.linalg.inv(AK.arm_fk(p["arm"], p["start"])["tip"]) @ E.FROM
    for way, hits in ((blind, True), (seen, False)):
        T = AK.arm_fk(p["arm"], _dense(way["path"]["q_rad"], .02))["tip"] @ hold
        w = np.einsum("nij,mj->nmi", T[:, :3, :3], x) + T[:, None, :3, 3]
        inside = [(np.abs(w - b["pose"][:3, 3]) < np.array(b["box"]) / 2).all(axis=2).any() for b in p["cell"].values() if "box" in b]
        assert any(inside) is hits
    assert np.allclose(p["put"][:3, 3], E.TO[:3, 3], atol=1e-9)


# ---------------------------------------------------------------- 5 回目の点検(REPORT_5.md)、番号は同じ
def test_r5_3_a_pair_that_is_pushed_in_is_no_free_motion():
    arm, q = _arm(), D([167, -70, 100, -120, -90, 0])
    T = AK.arm_fk(arm, q)["tip"]
    held = AC.arm_attach(arm, "part", {"box": (.1, .1, .05)}, np.eye(4), touch="tool", fit_m=.004)
    low = {"low": {"box": (.1, .1, .05), "pose": T @ _at(0, 0, .0505)}}
    up, down = _rise(arm, q, (0, 0, .0025), 3), _rise(arm, q, (0, 0, -.004), 3)
    r = PL.arm_motion_clearance(held, np.concatenate([up, up[::-1][1:], down[1:]]), things=low, leaving=[("part", "low")])
    assert r["complete"] is False and r["proved_m"] <= -.003 and r["gap_m"] <= -.003 and any("pushed" in n for n in r["notes"])
    r = PL.arm_motion_clearance(held, _rise(arm, q, (0, 0, -.06), 13), things=low, leaving=[("part", "low")])
    assert r["complete"] is False and r["proved_m"] < 0 and any("at least" in n for n in r["notes"])
    assert max((x for x in r["leaving"]), key=lambda x: x["pressed_m"])["pressed_capped"] is True
    r = PL.arm_motion_clearance(held, up, things=low, leaving=[("part", "low")])          # too little to have left
    assert r["complete"] is False and all(not x["pressed_m"] for x in r["leaving"])


def test_r5_5_a_start_or_goal_on_the_very_edge():
    for spare in (-1e-4, 0, 1e-6, 1e-5, 3e-5, 1e-4):
        arm, a, b, kw = _up_from_a_box(.005 + spare)
        r = PL.arm_free_path(arm, a, b, clearance_m=.005, **kw)
        assert r["ok"], spare
        r = PL.arm_free_path(arm, b, a, clearance_m=.005, **kw)
        assert r["ok"] if spare >= 0 else r["why"] == "goal"      # the 6th review: a way that is there is not refused


def test_r5_2_the_back_of_a_thicker_finger_tip_is_enclosed(monkeypatch):
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "examples"))
    import arm_picks_box as E
    # places that stuck out by 4 mm (from the tips of the open gripper), as reported
    for width, x, z in ((.085, .0562, -.0115), (.041, .0343, -.0002), (0, .0139, .0018)):
        p = np.array([[x, 0, z], [-x, 0, z]])
        assert np.min([AP._segments(np.tile(a, (2, 1)), np.tile(b, (2, 1)), p, p) - r for a, b, r in E.robotiq_2f85(width)[0].values()], axis=0).max() <= 0
