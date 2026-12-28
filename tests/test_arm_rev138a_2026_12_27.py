# -*- coding: utf-8 -*-
"""公開前の点検 REV138A の腕の 3 件。部品は名前でなく番号で見分ける、工具も URDF に形として出る、整数の並べ替えは整数のまま。

真値はここで別に計算する(DH の積、凸な距離の三分探索、書き出した XML の順運動学)。腕のモジュールの幾何の関数は使わない。
"""
from __future__ import annotations

import json
import math
import xml.etree.ElementTree as ET

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

import armcell as AC
import armkin as AK
import armmoveit as M
import armpath as AP
import armplan as PL
import armreach as AR

NAMES = ("cargo 0", "cargo", "cargo 1", "cargo 0 (held)", "tool", "tool mount", "world", "World", "WORLD", "floor", "sheet", "base", "base_link", "link_1",
         "flange", "tip", "joint 1 - 2", "joint ", "", " ", "a", "A", "a 0", "a 0 0", "tool 0", "部品", "部品 0", "工具", "guard", "guard 0", "x - y", "0", "1")


# ---------------------------------------------------------------- the truth
def _place(rpy, xyz):
    T = np.eye(4)
    T[:3, :3], T[:3, 3] = Rotation.from_euler("xyz", rpy).as_matrix(), xyz
    return T


def _fk(rows, slide, q):
    """Base and links of a standard DH table, (rows of q, links + 1, 4, 4)."""
    out = []
    for x in np.atleast_2d(q):
        T = [np.eye(4)]
        for (th, d, a, al), s, v in zip(rows, slide, x):
            th, d = (th, d + v) if s else (th + v, d)
            c, k, ca, sa = math.cos(th), math.sin(th), math.cos(al), math.sin(al)
            T.append(T[-1] @ np.array([[c, -k * ca, k * sa, a * c], [k, c * ca, -c * sa, a * k], [0, sa, ca, d], [0, 0, 0, 1]]))
        out.append(T)
    return np.array(out)


def _least(f, n):
    """Smallest value of a function that is convex on 0..1, for n cases at once."""
    lo, hi = np.zeros(n), np.ones(n)
    for _ in range(60):
        a, b = lo + (hi - lo) / 3, hi - (hi - lo) / 3
        left = f(a) <= f(b)
        lo, hi = np.where(left, lo, a), np.where(left, b, hi)
    return np.min([f(lo), f(hi), f(np.zeros(n)), f(np.ones(n))], axis=0)


def _to_box(a, b, T, size):
    a, b = ((x - T[:3, 3]) @ T[:3, :3] for x in (a, b))
    return _least(lambda t: np.linalg.norm(np.maximum(np.abs(a + t[:, None] * (b - a)) - np.asarray(size) / 2, 0), axis=1), len(a))


def _to_line(a, b, c, d):
    v = d - c
    vv = np.maximum((v * v).sum(1), 1e-300)

    def f(t):
        p = a + t[:, None] * (b - a) - c
        return np.linalg.norm(p - np.clip((p * v).sum(1) / vv, 0, 1)[:, None] * v, axis=1)
    return _least(f, len(a))


def _ends(F, rod):
    link, a, b, r = rod
    return *(F[:, link, :3, :3] @ np.asarray(p, float) + F[:, link, :3, 3] for p in (a, b)), r


# ---------------------------------------------------------------- arms at random
def make(rng):
    """A random arm with a body, a hand, a tool and something in the hand, the things around it, and its rods as told by what was put in."""
    n = int(rng.integers(1, 4))
    slide = rng.random(n) < 0.3
    rows = np.column_stack([rng.uniform(-1, 1, n), rng.uniform(-.1, .3, n), rng.uniform(-.3, .3, n), rng.uniform(-1.6, 1.6, n)])
    lim = np.where(slide[:, None], (0.0, 0.4), (-2.5, 2.5))
    ends = rng.uniform(-.2, .2, (n + 2, 2, 3))
    body = [(int(rng.integers(0, n + 1)), e[0], e[1] if rng.random() < .8 else e[0], float(rng.uniform(.005, .03))) for e in ends]
    tool = (float(rng.uniform(.03, .25)), rng.normal(size=3), rng.uniform(-.1, .1, 3) * (rng.random() < .6)) if rng.random() < .75 else None
    hand = [(*rng.uniform(-.06, .06, (2, 3)), float(rng.uniform(.004, .015))) for _ in range(int(rng.integers(0, 3)))]
    held = (rng.uniform(.01, .12, 3), _place(rng.uniform(-3, 3, 3), rng.uniform(-.15, .15, 3))) if rng.random() < .75 else None
    F = _fk(rows, slide, rng.uniform(lim[:, 0], lim[:, 1]))
    around = F[0, rng.integers(0, n + 1, 3), :3, 3] + rng.uniform(-.25, .25, (3, 3))
    things = [(rng.uniform(.01, .15, 3), _place(rng.uniform(-3, 3, 3), p)) for p in around]
    q = rng.uniform(lim[:, 0], lim[:, 1], (2, n))
    return dict(n=n, rows=rows, slide=slide, lim=lim, body=body, tool=tool, hand=hand, held=held, things=things, q=q, z=float(rng.uniform(-.6, 0)),
                sheet=_place(rng.uniform(-3, 3, 3), rng.uniform(-.4, .4, 3)))


def build(c, body, hand, held, things):
    arm = AK.arm_from_dh(c["rows"], convention="standard", length_unit="m", angle_unit="rad", prismatic=c["slide"], limits=c["lim"], speed=np.ones(c["n"]))
    if c["tool"]:
        arm = AK.arm_with_tool(arm, c["tool"][0], direction=c["tool"][1], offset_m=c["tool"][2])
    arm["body"] = (("free name of a rod", 0, (0, 0, 9), (0, 0, 9), .01),)
    if c["hand"]:
        arm = AC.arm_with_rods(arm, {"h%d" % i: x for i, x in enumerate(c["hand"])})
    arm["body"] = tuple((name, *x) for name, x in zip(body, c["body"])) + tuple((name, *x[1:]) for name, x in zip(hand, arm["body"][1:]))
    arm["rods"] = tuple(hand)
    if c["held"]:
        arm = AC.arm_attach(arm, held, {"box": tuple(c["held"][0])}, c["held"][1], fit_m=.03)
    return arm, {k: {"box": tuple(s), "pose": T} for k, (s, T) in zip(things, c["things"])}


def rods_of(c, arm, r_tool=.005):
    """(link, start, end, radius); the held part as the rods it was given."""
    n, out = c["n"], list(c["body"])
    tip = np.eye(4)
    if c["tool"]:
        L, u, at = c["tool"]
        u = u / np.linalg.norm(u)
        x = np.cross(np.eye(3)[int(np.argmin(np.abs(u)))], u)
        x /= np.linalg.norm(x)
        tip[:3, :3], tip[:3, 3] = np.column_stack([x, np.cross(u, x), u]), at + L * u
    assert np.allclose(tip, arm["tool"], atol=1e-12)
    out += [(n, tip[:3, :3] @ a + tip[:3, 3], tip[:3, :3] @ b + tip[:3, 3], r) for a, b, r in c["hand"]]
    for x in arm.get("attached", {}).values():
        out += [(k, a, b, r) for _, k, a, b, r in x["rods"]]
    if c["tool"]:
        out.append((n, at, tip[:3, 3], r_tool))
        if np.linalg.norm(at) > 1e-9:
            out.append((n, np.zeros(3), at, r_tool))
    return out


def truth(c, rods, q):
    """Smallest gap per row to the things (rows, things), and between parts on different links."""
    F = _fk(c["rows"], c["slide"], q)
    E = [_ends(F, r) for r in rods]
    out = np.stack([np.min([_to_box(a, b, T, s) - r for a, b, r in E], axis=0) for s, T in c["things"]], axis=1)
    own = [_to_line(*E[i][:2], *E[j][:2]) - E[i][2] - E[j][2] for i in range(len(E)) for j in range(i + 1, len(E)) if rods[i][0] != rods[j][0]]
    return out, np.min(own, axis=0) if own else np.full(len(F), np.inf)


def picked(rng, n, apart_from=()):
    """Names that may be there twice, for the parts of the body."""
    return [str(x) for x in rng.choice([x for x in NAMES if x not in apart_from], n)]


def names_at_random(rng, c):
    body = picked(rng, len(c["body"]))
    hand = [str(x) for x in rng.permutation([x for x in NAMES if x and x not in body])[:len(c["hand"])]]
    held = str(rng.choice([x for x in NAMES if x and x not in (*body, *hand, "tool", "tool mount", "floor", "sheet")]))
    return body, hand, held, [str(x) for x in rng.permutation(NAMES)[:3]]


def plain_names(c):
    return ["p%d" % i for i in range(len(c["body"]))], ["f%d" % i for i in range(len(c["hand"]))], "load", ["t0", "t1", "t2"]


# ---------------------------------------------------------------- 1: names
def test_the_rod_that_was_lost_is_seen():
    """本体の ``cargo 0`` と持ち物 ``cargo`` の棒。前は +0.2804 m を「証明済み」と返した。真値は -0.02 m。"""
    arm = AK.arm_from_dh([[0, 0, 0, 0]], convention="standard", length_unit="m", angle_unit="rad", prismatic=[True], limits=[[0, .4]])
    arm["body"] = [("pedestal", 0, (0, 0, 1), (0, 0, 1), .01)]
    arm = AC.arm_with_rods(arm, {"cargo 0": ((0, 0, 0), (0, 0, 0), .02)})
    held = AC.arm_attach(arm, "cargo", {"box": (.01,) * 3}, _place((0, 0, 0), (.3, 0, 0)))
    things = {"guard": {"box": (.02,) * 3, "pose": _place((0, 0, 0), (0, 0, .2))}}
    c = AP.arm_clearance(held, [.2], things=things)
    assert c["things"]["gap_m"] == pytest.approx(-.02, abs=1e-12) and c["things"]["parts"] == ("cargo 0", "guard")
    assert c["parts"] == ("pedestal", "cargo 0", "cargo 0 (held)")
    m = PL.arm_motion_clearance(held, [[0], [.4]], things=things)
    assert m["gap_m"] == pytest.approx(-.02, abs=1e-12) and m["proved_m"] <= -.02 and m["parts"] == ("cargo 0", "guard")
    assert not PL.arm_free_path(held, [0], [.4], things=things, max_nodes=50)["ok"]
    # the name that was given means the part it was given to, not the rod that was made; the held part is still compared
    one = AP.arm_clearance(held, [.2], things=things, leave_out=[("cargo 0", "guard")])
    assert one["things"]["parts"] == ("cargo 0 (held)", "guard") and one["leave_out"] == (("cargo 0", "guard"),)
    assert AP.arm_clearance(held, [.2], things=things, leave_out=[("cargo", "guard")])["things"]["gap_m"] == pytest.approx(-.02, abs=1e-12)
    s = M.arm_scene_write(held, things, [.2], leave_out=[("cargo 0", "guard")])
    assert ("cargo_0", "guard") in M.arm_scene_read(s)["allowed"] and ("cargo", "guard") not in M.arm_scene_read(s)["allowed"]


def _answers(c, names, deep):
    arm, things = build(c, *names)
    body, hand, held, _ = names
    kw = dict(things=things, floor_z_m=c["z"])
    out = []
    for q in (c["q"], c["q"][:1]):
        r = AP.arm_clearance(arm, q, sheet_pose=c["sheet"], sheet_size_m=((-.2, .2), (-.1, .3)), **kw)
        out += [None if r[k] is None else (r[k]["gap_m"], r[k]["index"]) for k in ("floor", "sheet", "self", "things")]
        out += [(x["gap_m"], x["index"]) for x in r["each"].values()] + [r["pairs"], len(r["fixed"]), len(r["left_out"]), len(r["parts"]), r["self_complete"]]
    if deep:
        m = PL.arm_motion_clearance(arm, c["q"], **kw)
        out += [m[k] for k in ("gap_m", "proved_m", "at", "complete", "rows_checked")] + [len(m["left_out"])]
        w = ET.fromstring(M.arm_urdf_write(arm)["urdf"])
        out += [sorted(json.dumps([(x.tag, sorted(x.attrib.items())) for x in e.iter()]) for e in w.iter("collision"))]
        T = AK.arm_fk(arm, c["q"])["tip"]
        t = AR.arm_reach(arm, T, sort="-gap_m", **kw)
        out += [t["poses"].tolist(), t["table"]["gap_m"].tolist()]
    return out


def test_other_names_give_the_same_answers():
    rng = np.random.default_rng(138)
    clash = 0
    for i in range(1000):
        c = make(rng)
        names = names_at_random(rng, c)
        clash += len(set(names[0])) < len(names[0]) or "tool" in names[0] or any(x.startswith(names[2] + " ") for x in names[0] + names[1])
        deep = i % 8 == 0
        assert str(_answers(c, names, deep)) == str(_answers(c, plain_names(c), deep)), (i, names)
    assert clash > 300


def test_a_path_does_not_depend_on_names():
    rng, found = np.random.default_rng(5), 0
    for i in range(12):
        c = make(rng)
        r = [PL.arm_free_path(arm, *c["q"], things=things, max_nodes=100, clearance_m=.003) for arm, things in (build(c, *n) for n in (names_at_random(rng, c), plain_names(c)))]
        assert (r[0]["ok"], r[0]["why"], r[0]["rows_checked"]) == (r[1]["ok"], r[1]["why"], r[1]["rows_checked"]) and np.array_equal(r[0]["q_rad"], r[1]["q_rad"])
        found += r[0]["ok"]
    assert found


def test_a_name_that_means_two_things_is_refused():
    arm = AK.arm_with_tool(AK.arm_preset(), .1)
    arm["body"] = (("tool", 0, (0, 0, 0), (0, 0, .1), .05), *arm["body"][1:])
    box = {"b": {"box": (.1, .1, .1), "pose": _place((0, 0, 0), (1, 1, 1))}}
    q = np.radians([[10, -60, 80, -100, -80, 5], [12, -60, 80, -100, -80, 5]])
    for f in (lambda: AP.arm_clearance(arm, q, floor_z_m=0., mounted="tool"), lambda: AP.arm_clearance(arm, q, things=box, leave_out=[("tool", "b")]),
              lambda: PL.arm_motion_clearance(arm, q, things=box, leaving=[("tool", "b")]), lambda: M.arm_scene_write(arm, box, leave_out=[("tool", "b")]),
              lambda: AC.arm_attach(arm, "x", {"box": (.01,) * 3}, np.eye(4), touch="tool")):
        with pytest.raises(ValueError, match="a part of the body and also the tool"):
            f()
    with pytest.raises(ValueError, match="leave_out"):
        AP.arm_clearance(arm, q, things=box, leave_out=[(3, "b")])      # a number is no name
    fingers = [{"base": ((x, 0, 0), (x, 0, 0), .01), "tool": ((-x, 0, 0), (-x, 0, 0), .01)} for x in (.05, .02)]
    assert PL.arm_gripper_clearance(arm, q[0], fingers, floor_z_m=0.)["gap_m"] > 0


def test_a_link_without_a_length_at_the_start_is_still_compared():
    """``radius_m`` と直動軸: 長さ 0 の姿勢だけを聞くと棒が消え、途中の衝突を見落とした(真値 -0.01 m、前は +0.0816 m を「証明済み」と返した)。"""
    arm = AK.arm_from_dh([[0, 0, 0, math.pi / 2], [0, 0, 0, 0]], convention="standard", length_unit="m", angle_unit="rad", prismatic=[False, True],
                         limits=[[-2, 2], [0, .4]])
    things = {"guard": {"box": (.02,) * 3, "pose": _place((0, 0, 0), (.15 * math.sin(.75), -.15 * math.cos(.75), 0))}}      # half way round
    r = PL.arm_motion_clearance(arm, [[0, 0], [1.5, .4]], things=things, radius_m=.01)
    assert r["gap_m"] == pytest.approx(-.01, abs=1e-3) and r["proved_m"] <= -.01


def test_no_collision_is_missed():
    assert _against_the_truth()["moving_hits"] > 0


def _against_the_truth(cases=60, rows=300, seed=11):
    """名前がぶつかる例と工具つきを混ぜ、独立の順運動学と距離で、静止の姿勢と動きの途中を比べる。"""
    rng = np.random.default_rng(seed)
    count = dict(static=0, static_hits=0, moving=0, moving_hits=0, only_between=0, tight=0)
    for i in range(cases):
        c = make(rng)
        arm, things = build(c, *(names_at_random(rng, c) if i % 4 else plain_names(c)))
        rods = rods_of(c, arm)
        q = c["q"][0] + (c["q"][1] - c["q"][0]) * np.linspace(0, 1, rows)[:, None]
        far, own = truth(c, rods, q)
        for k in range(0, rows, rows // 6):
            r = AP.arm_clearance(arm, q[k], things=things)
            got = [x["gap_m"] for x in r["each"].values()]
            assert got == pytest.approx(far[k], abs=1e-9), i
            assert not r["left_out"], i
            if r["self"] is None:                      # no pair of parts can come nearer to each other
                assert np.isinf(own).all() or np.ptp(own) < 1e-7, i
            else:
                assert r["self"]["gap_m"] == pytest.approx(own[k], abs=1e-9), i
            count["static"] += 4
            count["static_hits"] += int((far[k] < 0).sum() + (own[k] < 0))
        if c["held"]:                                  # the true part, not its rods: points on its skin are never nearer than said
            s, T = c["held"]
            P = np.stack(np.meshgrid(*[np.linspace(-.5, .5, 7)] * 3), -1).reshape(-1, 3) * s @ T[:3, :3].T + T[:3, 3]
            P = P @ arm["tool"][:3, :3].T + arm["tool"][:3, 3]
            F = _fk(c["rows"], c["slide"], q[::rows // 6])[:, -1]
            for k, G in enumerate(F):
                X = P @ G[:3, :3].T + G[:3, 3]
                seen = [np.linalg.norm(np.maximum(np.abs((X - B[:3, 3]) @ B[:3, :3]) - np.asarray(z) / 2, 0), axis=1).min() for z, B in c["things"]]
                assert (far[k * (rows // 6)] <= np.array(seen) + 1e-9).all()
        m = PL.arm_motion_clearance(arm, c["q"], things=things)
        least = float(far.min())
        assert m["proved_m"] <= least + 1e-9, i
        assert m["gap_m"] - m["proved_m"] <= 1e-3 + 1e-9
        assert m["complete"] and m["proved_m"] <= (math.inf if r["self"] is None else float(own.min())) + 1e-9, i
        step = float(np.abs(c["q"][1] - c["q"][0]).sum()) / rows * 1.5      # what the samples can have missed; nothing is refused without a reason
        assert m["gap_m"] >= min(least, float(own.min())) - step - 1e-9
        count["moving"] += 1
        count["moving_hits"] += least < 0
        count["only_between"] += least < 0 <= far[[0, -1]].min()
        count["tight"] += abs(least) < .01
    assert min(count["static_hits"], count["moving_hits"], count["only_between"]) > 0
    return count


# ---------------------------------------------------------------- 3: the tool in the URDF
def _shapes_in_the_world(text, names, q):
    """Every collision shape of a URDF, from the XML alone: capsule ends (or a ball) and radius, per link."""
    root = ET.fromstring(text)

    def at(e):
        o = e.find("origin")
        return np.eye(4) if o is None else _place([float(x) for x in o.get("rpy", "0 0 0").split()], [float(x) for x in o.get("xyz", "0 0 0").split()])
    T, todo = {"world": np.eye(4)}, root.findall("joint")
    while todo:
        j = next(j for j in todo if j.find("parent").get("link") in T)
        todo.remove(j)
        X = T[j.find("parent").get("link")] @ at(j)
        if j.get("type") != "fixed":
            u, v = np.array([float(x) for x in j.find("axis").get("xyz").split()]), q[names.index(j.get("name"))]
            X = X @ (_place((0, 0, 0), u * v) if j.get("type") == "prismatic" else _place(Rotation.from_rotvec(u * v).as_euler("xyz"), (0, 0, 0)))
        T[j.find("child").get("link")] = X
    out = []
    for link in root.findall("link"):
        for e in link.findall("collision"):
            X, g = T[link.get("name")] @ at(e), e.find("geometry")[0]
            half = X[:3, 2] * float(g.get("length", 0)) / 2
            out.append((g.tag, X[:3, 3] - half, X[:3, 3] + half, float(g.get("radius"))))
    return out


def test_the_written_urdf_collides_where_the_arm_does():
    rng, hits, by_tool = np.random.default_rng(3), 0, 0
    for i in range(80):
        c = make(rng)
        c["held"] = None
        arm, things = build(c, *names_at_random(rng, c))
        w = M.arm_urdf_write(arm, tool_radius_m=.007)
        rods = rods_of(c, arm, .007)
        for q in c["q"]:
            some = _shapes_in_the_world(w["urdf"], list(w["joint_names"]), q)
            assert sum(x[0] == "sphere" for x in some) + sum(x[0] == "cylinder" for x in some) == len(some)
            a, b, r = (np.array(x) for x in list(zip(*some))[1:])
            # a cylinder reaches at most as far as the capsule round it, and with its two balls it is that capsule
            there = np.stack([_to_box(a, b, T, s) - r for s, T in c["things"]]).min(axis=1)
            want = truth(c, rods, q)[0][0]
            assert there == pytest.approx(want, abs=1e-9), i
            got = [x["gap_m"] for x in AP.arm_clearance(arm, q, things=things, tool_radius_m=.007)["each"].values()]
            assert got == pytest.approx(there, abs=1e-9)
            hits += int((there < 0).sum())
            if c["tool"]:
                bare = truth(c, rods[:len(c["body"]) + len(c["hand"])], q)[0][0]
                by_tool += int(((bare > 0) & (there < 0)).sum())
        assert any(n.startswith("tool") and "tool_radius_m" in n for n in w["notes"]) == bool(c["tool"])
    assert hits > 20 and by_tool > 3


def test_a_tool_on_the_axis_is_in_the_file_and_no_collision_for_ever():
    arm = AK.arm_with_tool(AK.arm_preset(), .2)
    w = M.arm_urdf_write(arm)
    tip = ET.fromstring(w["urdf"]).find("link[@name='tip']").findall("collision")
    assert sorted(e.find("geometry")[0].tag for e in tip) == ["cylinder", "sphere", "sphere"]
    pairs = {frozenset(p[:2]) for p in M.arm_srdf_read(w["srdf"])["disabled"]}
    assert frozenset(("link_6", "tip")) in pairs and frozenset(("link_3", "tip")) not in pairs
    short = AK.arm_from_dh([[0, 0, 0, 0], [0, 0, 0, 1.5], [0, 0, 0, 0]], convention="standard", length_unit="m", angle_unit="rad", limits=[[-2, 2]] * 3)
    short["body"] = (("arm", 1, (0, 0, -.2), (0, 0, 0), .01),)      # its end is always where the tool begins
    w = M.arm_urdf_write(AK.arm_with_tool(short, .1))
    assert ("link_1", "tip", "Default") in M.arm_srdf_read(w["srdf"])["disabled"] and any("arm and tool share a joint" in n for n in w["notes"])
    # a file that knows nothing of the tool: said by name
    one = AK.arm_with_tool(AK.arm_from_urdf('<robot name="r"><link name="b"/><link name="e"/><joint name="j" type="revolute"><parent link="b"/><child link="e"/>'
                                            '<axis xyz="0 0 1"/><limit lower="-1" upper="1" velocity="1" effort="1"/></joint></robot>', tip_link="e"), .1)
    some_ = M.arm_scene_write(one)["notes"]
    assert len(some_) > 0
    assert any(n.startswith("tool (radius 5 mm): no part of the file") for n in some_)


# ---------------------------------------------------------------- 6: whole numbers
@pytest.mark.parametrize("kind", ["list", "int64", "uint64", "gap", "beyond"])
def test_whole_numbers_are_sorted_as_whole_numbers(kind):
    arm = AK.arm_from_dh([[0, 0, 0, 0]], convention="standard", length_unit="m", angle_unit="rad", prismatic=[True], limits=[[0, 1]], speed=[1])
    T = np.tile(np.eye(4), (4, 1, 1))
    T[:, 2, 3] = .2, .4, .6, .8
    t = [10 ** 18 + 2, 10 ** 18, 10 ** 18 + 3, 10 ** 18 + 1]
    v = {"list": t, "int64": np.array(t), "uint64": np.array(t, np.uint64) + np.uint64(2 ** 63), "gap": [*t[:2], None, t[3]], "beyond": [x + 2 ** 70 for x in t]}[kind]
    up = [1, 3, 0] if kind == "gap" else [1, 3, 0, 2]

    def poses(where=None, sort="t"):
        return AR.arm_reach(arm, T, where, sort=sort, values={"t": v})["poses"].tolist()
    assert [p for p in poses() if kind != "gap" or p != 2] == up and [p for p in poses(sort="-t") if kind != "gap" or p != 2] == up[::-1]
    if kind != "beyond":
        assert poses("margin_m > 0 then top(t, 1)") == [up[-1]] and poses("margin_m > 0 then bottom(t, 2)") == up[:2]
        assert poses("top(t, 1)") == [up[-1]]


def test_other_columns_are_sorted_as_before():
    v = {"a": np.array([.5, np.nan, -1., 2.]), "b": np.array([True, False, True, False]), "c": np.array([3, 1, 3, 2], np.int8)}
    assert AR._sort_key("a", v, 4).tolist() == [.5, math.inf, -1., 2.] and AR._sort_key("-a", v, 4).tolist() == [-.5, math.inf, 1., -2.]
    assert np.argsort(AR._sort_key("-b", v, 4), kind="stable").tolist() == [0, 2, 1, 3] and np.argsort(AR._sort_key("c", v, 4), kind="stable").tolist() == [1, 3, 0, 2]
