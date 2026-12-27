# -*- coding: utf-8 -*-
"""腕と周りの物のすき間: 式の答えを、棒を細かく刻んだ計算・最適化・別の表し方(箱 = 12 枚の三角形)と比べる。"""
from __future__ import annotations

import numpy as np
import pytest

import armcell as AC
import armkin as AK
import armpath as AP
from armreach import arm_reach

D = np.radians
Q = D([20, -70, 90, -110, -90, 10])
CORNERS = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float) / 2
FACES = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4],
                  [1, 5, 7], [1, 7, 3]])


def _pose(rng, spread=0.3):
    from scipy.spatial.transform import Rotation
    T = np.eye(4)
    T[:3, :3], T[:3, 3] = Rotation.random(random_state=int(rng.integers(1 << 30))).as_matrix(), rng.uniform(-spread, spread, 3)
    return T


def _rods(rng, n):
    a = rng.uniform(-0.6, 0.6, (n, 3))
    b = a + rng.normal(size=(n, 3)) * rng.choice([0, 1e-3, 0.2, 0.6], (n, 1))
    b[: n // 8] = a[: n // 8] + np.array([0, 0, 0.4])      # along an axis: divisions by zero
    return a, b


def _ask(a, b, thing):
    return AC._to_thing(a, b, AC._check_things({"x": thing})[0]["x"])


def test_box_against_a_finely_cut_rod_and_against_its_triangles():
    rng = np.random.default_rng(0)
    for k in range(6):
        T, size = (np.eye(4) if k == 0 else _pose(rng)), (np.full(3, 0.4) if k == 0 else rng.uniform(0.02, 0.5, 3))
        a, b = _rods(rng, 200)
        got = _ask(a, b, {"box": size, "pose": T})
        t = np.linspace(0, 1, 4001)[:, None]
        p = ((a[:, None] + t * (b - a)[:, None]) - T[:3, 3]) @ T[:3, :3]
        cut = np.linalg.norm(np.maximum(np.abs(p) - size / 2, 0), axis=2).min(axis=1)
        step = np.linalg.norm(b - a, axis=1) / 4000
        assert (got <= cut + 1e-12).all() and (got >= cut - step).all()
        V = (CORNERS * size) @ T[:3, :3].T + T[:3, 3]
        mesh = AC._check_things({"x": {"vertices": V, "faces": FACES}})[0]["x"]
        assert [how for how, _ in mesh["solid"]] == ["turned"]
        assert np.allclose(AC._to_thing(a, b, mesh), got, atol=1e-9)
        assert k > 0 or ((got == 0).any() and (got > 0.1).any())


def test_a_rod_wholly_inside_a_closed_surface_is_not_free():
    T = np.eye(4)
    a, b = np.array([[-.1, 0, 0.]]), np.array([[.1, 0, 0.]])
    V = CORNERS.copy()
    for F in (FACES, FACES[:, ::-1]):                  # turned outward or inward
        assert _ask(a, b, {"vertices": V, "faces": F})[0] == 0
    assert _ask(a, b, {"vertices": V[FACES].reshape(-1, 3), "faces": np.arange(36).reshape(-1, 3)})[0] == 0   # as from an STL
    things, notes = AC._check_things({"lid off": {"vertices": V, "faces": FACES[:-1]}})
    assert AC._to_thing(a, b, things["lid off"])[0] == pytest.approx(0.4) and "lid off" in notes[0] and "inside" in notes[0]
    assert _ask(a, b, {"box": (1, 1, 1), "pose": T})[0] == 0


def test_triangles_against_an_optimiser_and_against_all_of_them():
    from scipy.optimize import minimize
    rng = np.random.default_rng(1)
    P = rng.uniform(-0.5, 0.5, (60, 3, 3))
    a, b = _rods(rng, 60)
    got = AC._to_triangle(a, b, P)
    for i in range(60):
        def f(x):
            d = a[i] + x[0] * (b[i] - a[i]) - (P[i, 0] + x[1] * (P[i, 1] - P[i, 0]) + x[2] * (P[i, 2] - P[i, 0]))
            return 100 * d @ d
        best = min((minimize(f, x0, method="SLSQP", bounds=[(0, 1)] * 3, options={"ftol": 1e-15, "maxiter": 300},
                             constraints={"type": "ineq", "fun": lambda x: 1 - x[1] - x[2]}) for x0 in ([.5, .3, .3], [0, 0, 0], [1, 0, 1])),
                   key=lambda r: r.fun)
        assert got[i] == pytest.approx(np.sqrt(max(best.fun, 0) / 100), abs=2e-5)
    # the search through the tree leaves none out: small and large triangles together
    V = np.concatenate([P[:20].reshape(-1, 3), (P[20:] * 0.05 + rng.uniform(-.5, .5, (40, 1, 3))).reshape(-1, 3)])
    F = np.arange(180).reshape(-1, 3)
    every = np.min([AC._to_triangle(a, b, np.broadcast_to(t, (60, 3, 3))) for t in V[F]], axis=0)
    assert np.allclose(_ask(a, b, {"vertices": V, "faces": F}), every, atol=1e-12)


def test_points_against_all_of_them():
    rng = np.random.default_rng(2)
    a, b = _rods(rng, 150)
    g = np.stack(np.meshgrid(*[np.linspace(-.4, .4, 60)] * 2), -1).reshape(-1, 2)
    for P in (rng.uniform(-.5, .5, (3000, 3)), np.c_[g, np.zeros(len(g))], np.zeros((1, 3))):
        ab, L = b - a, np.maximum(((b - a) ** 2).sum(1), 1e-300)
        t = np.clip(((P[None] - a[:, None]) * ab[:, None]).sum(2) / L[:, None], 0, 1)
        every = np.linalg.norm(a[:, None] + t[..., None] * ab[:, None] - P[None], axis=2).min(axis=1)
        got = _ask(a, b, {"points": P, "radius_m": 0.01}) + 0.01
        assert (got <= every + 1e-12).all() and (got >= every - AC.POINTS_TOL_M - 1e-12).all()   # never too large


def _arm():
    return AK.arm_with_tool(AK.arm_preset("ur5e"), 0.12)


def test_the_arm_and_named_things():
    arm = _arm()
    tip = AK.arm_fk(arm, Q)["tip"][:3, 3]
    box = np.eye(4)
    box[:3, 3] = tip - [0, 0, 0.06]
    table = np.eye(4)
    things = {"table": {"plane": table}, "part": {"box": (.1, .1, .1), "pose": box}}
    c = AP.arm_clearance(arm, [Q, Q + 0.3], things=things, leave_out=[("base", "table")])
    assert c["each"]["part"]["part"] == "tool" and c["each"]["part"]["gap_m"] == pytest.approx(0.01 - 0.005)
    assert c["each"]["part"]["index"] == 0 and c["things"]["parts"][1] in things
    assert c["things"]["gap_m"] == min(x["gap_m"] for x in c["each"].values())
    floor = AP.arm_clearance(arm, [Q, Q + 0.3], floor_z_m=0.0, mounted="base")["floor"]
    assert c["each"]["table"]["gap_m"] == pytest.approx(floor["gap_m"], abs=1e-12)
    assert c["leave_out"] == (("base", "table"),)
    c = AP.arm_clearance(arm, Q, things={"table": things["table"]}, leave_out=[(p, "table") for p in c["parts"]])
    assert c["things"] is None and c["each"] == {"table": None} and len(c["leave_out"]) == len(c["parts"])


def test_a_carried_part_moves_with_the_tip():
    arm = AK.arm_with_tool(AK.arm_preset("ur5e"), 0.12, offset_m=(0.02, 0, 0), direction=(0, 1, 1))
    held = AC.arm_with_rods(arm, {"part": ((0, 0, 0.03), (0.02, 0, 0.03), 0.03)})
    assert "part" not in [b[0] for b in arm["body"]]
    T = AK.arm_fk(arm, Q)["tip"]
    ends = np.array([[0, 0, .03, 1], [.02, 0, .03, 1]]) @ T.T
    wall = np.eye(4)
    wall[:3, 3] = [0, 0, -1]
    c = AP.arm_clearance(held, Q, things={"low": {"plane": wall}}, leave_out=[(p, "low") for p in AP.arm_clearance(held, Q)["parts"] if p != "part"])
    assert c["each"]["low"]["gap_m"] == pytest.approx(ends[:, 2].min() + 1 - .03)
    assert len(c["fixed"]) > 0
    assert any("part" in x["parts"] and "wrist 3" in x["parts"] for x in c["fixed"])


def test_the_table_of_poses_sees_the_things():
    arm = _arm()
    T = AK.arm_fk(arm, np.random.default_rng(4).uniform(-2, 2, (30, 6)))["tip"]
    pose = np.eye(4)
    pose[:3, 3] = [.4, .2, .3]
    things = {"pillar": {"box": (.4, .4, 1.5), "pose": pose}, "scan": {"points": [[2., 2, 2]]}}
    r = arm_reach(arm, T, "things_m > 0.1", things=things)
    free = arm_reach(arm, T)
    assert 0 < len(r["poses"]) < len(free["poses"])
    assert len(r["poses"]) > 0
    for i in r["poses"]:
        assert AP.arm_clearance(arm, r["q_rad"][i], things=things)["things"]["gap_m"] == pytest.approx(r["table"]["things_m"][i], abs=1e-9)
    assert any("scan" in x and "between" in x for x in r["notes"]) and any("no other things" in x for x in free["notes"])


def test_refused():
    arm, T = _arm(), np.eye(4)
    ok = {"box": (1, 1, 1), "pose": T}
    for things, match in (([ok], "mapping"), ({"a": {"box": (1, 1, 1)}}, "pose is missing"), ({"a": {**ok, "colour": 1}}, "colour"),
                          ({"a": {"box": (1, 0, 1), "pose": T}}, "above 0"), ({"a": {"points": np.zeros((0, 3))}}, "at least one"),
                          ({"a": {"points": [[np.nan, 0, 0]]}}, "points"), ({"a": {"plane": T, **ok}}, "one of"),
                          ({"a": {"vertices": np.eye(3), "faces": [[0, 1, 3]]}}, "do not exist"),
                          ({"a": {"vertices": np.eye(3), "faces": [[0, 1, 2.]]}}, "whole")):
        with pytest.raises(ValueError, match=match):
            AP.arm_clearance(arm, Q, things=things)
    with pytest.raises(ValueError, match="leave_out"):
        AP.arm_clearance(arm, Q, things={"a": ok}, leave_out=[("basis", "a")])
    with pytest.raises(ValueError, match="no things"):
        AP.arm_clearance(arm, Q, leave_out=[("base", "a")])
    for rods in ({}, {"tool": ((0, 0, 0), (0, 0, 1), .1)}, {"x": ((0, 0, 0), .1)}, {"x": ((0, 0, 0), (0, 0, 1), -1)}):
        with pytest.raises(ValueError):
            AC.arm_with_rods(arm, rods)


# ---------------------------------------------------------------- 4 回目の点検(REPORT_4.md)、番号は同じ
def test_r4_3_inside_is_found_however_the_faces_are_turned():
    V, F = CORNERS * .3, np.asarray(FACES)
    p = np.random.default_rng(0).uniform(-.3, .3, (400, 3))
    truth = (np.abs(p) < .15).all(axis=1)
    mixed = F.copy()
    mixed[::3] = mixed[::3, ::-1]
    for faces in (F, F[:, ::-1], mixed, np.concatenate([F, F]), np.concatenate([F, F[:, ::-1]]), np.concatenate([mixed, F])):
        t, notes = AC._check_things({"x": {"vertices": V, "faces": faces}})
        d = AC._to_thing(p, p + 1e-4, t["x"])
        assert ((d == 0) >= truth).all() and (d[(np.abs(p) > .151).any(axis=1)] > 0).all() and notes == []
    far = np.array([.3, 0, 0])
    two = np.concatenate([V, V + far])                 # two boxes side by side; the wall between them is there twice
    for faces, sure in ((np.concatenate([F, F + 8]), True), (np.concatenate([F, F[:, ::-1], F + 8, F[:, ::-1] + 8]), False)):
        t, notes = AC._check_things({"x": {"vertices": two, "faces": faces}})
        d = AC._to_thing(np.concatenate([p, p + far]), np.concatenate([p, p + far]) + 1e-5, t["x"])
        assert (d[np.concatenate([truth, truth])] == 0).all() and (notes == []) == sure
        if not sure:
            assert "cannot be told" in notes[0]
    # one box within another, turned the other way: a hollow or a mistake
    t, notes = AC._check_things({"x": {"vertices": np.concatenate([V, V / 3]), "faces": np.concatenate([F, F[:, ::-1] + 8])}})
    assert "opposite ways" in notes[0] and AC._to_thing(np.zeros((1, 3)), np.full((1, 3), 1e-3), t["x"])[0] == 0
    for faces in (F[:-1], np.concatenate([F[:-1], F[:-1, ::-1]])):      # open, also when given from both sides
        t, notes = AC._check_things({"x": {"vertices": V, "faces": faces}})
        assert "not closed" in notes[0] and AC._to_thing(np.zeros((1, 3)), np.full((1, 3), 1e-3), t["x"])[0] > .1


def test_r4_7_millimetres_are_noticed():
    arm, q = AK.arm_preset(), np.radians([0, -90, 90, -90, -90, 0])
    T = np.eye(4)
    T[:3, 3] = 400, 0, 50
    for thing in ({"box": (300, 200, 100), "pose": T}, {"points": [[400, 0, 50]]}, {"plane": T}, {"vertices": CORNERS * 300, "faces": FACES}):
        said = any("not mm" in n for n in AP.arm_clearance(arm, q, things={"x": thing})["notes"])
        assert said is ("plane" not in thing)          # a plane 50 m below is not far beyond the reach
    U = np.eye(4)
    U[:3, 3] = .4, 0, .05
    assert AP.arm_clearance(arm, q, things={"x": {"box": (.3, .2, .1), "pose": U}})["notes"] == []


def test_r4_10_a_tool_put_on_after_the_rods_is_warned_about():
    held = AC.arm_with_rods(AK.arm_preset(), {"finger": ((0, 0, 0), (0, 0, .05), .01)})
    with pytest.warns(UserWarning, match="finger"):
        AK.arm_with_tool(held, .3)


# ---------------------------------------------------------------- what the arm holds
def _shapes(size, rng):
    """The same box three ways, with places all over it."""
    p = rng.uniform(-.5, .5, (6000, 3))
    p[np.arange(3000), rng.integers(0, 3, 3000)] = rng.choice([-.5, .5], 3000)
    p = np.concatenate([p, CORNERS / np.abs(CORNERS).max() / 2]) * size
    return p, ({"box": size}, {"points": p}, {"points": p, "radius_m": .002}, {"vertices": CORNERS / np.abs(CORNERS).max() / 2 * size, "faces": FACES})


def test_the_rods_of_a_held_part_enclose_it_and_say_how_much_larger_they_are():
    rng, arm = np.random.default_rng(0), AK.arm_with_tool(AK.arm_preset(), .16)
    u = rng.normal(size=(5000, 3))
    u /= np.linalg.norm(u, axis=1)[:, None]
    assert np.arccos(np.clip(u @ AC._ball().T, -1, 1).max(axis=1)).max() < .08
    for size in ((.3, .04, .04), (.05, .06, .1), (.2, .15, .003)):
        size = np.array(size)
        p, shapes = _shapes(size, rng)
        H = AK.arm_fk(arm, rng.uniform(-2, 2, 6))["tip"]     # any turn and shift
        for shape in shapes:
            h = AC.arm_attach(arm, "bar", shape, H)["attached"]["bar"]
            w = (p @ H[:3, :3].T + H[:3, 3]) @ arm["tool"][:3, :3].T + arm["tool"][:3, 3]
            d = np.min([AP._segments(np.tile(a, (len(w), 1)), np.tile(b, (len(w), 1)), w, w) - r for _, _, a, b, r in h["rods"]], axis=0)
            assert d.max() <= -shape.get("radius_m", 0) + 1e-9      # wholly inside
            # the skin of the rods, against the box itself
            back = np.linalg.inv(arm["tool"] @ H)
            out = 0
            for _, _, a, b, r in h["rods"]:
                q = np.concatenate([a + r * AC._ball(), b + r * AC._ball(), (np.array(a) + b) / 2 + r * AC._ball()]) @ back[:3, :3].T + back[:3, 3]
                out = max(out, np.linalg.norm(np.maximum(np.abs(q) - size / 2, 0), axis=1).max())
            assert out <= h["oversize_m"] + shape.get("radius_m", 0) + 1e-9 and h["oversize_m"] < .03
    # a U of points stays open in the middle
    x = np.linspace(-.1, .1, 81)
    U = np.concatenate([np.stack([x, 0 * x, 0 * x], 1), *(np.stack([0 * x + e, 0 * x, (x + .1) / 2], 1) for e in (-.1, .1))])
    h = AC.arm_attach(AK.arm_preset(), "u", {"points": U}, np.eye(4))["attached"]["u"]
    c = np.array([[0, 0, .07]])
    assert min(float(AP._segments(np.array([a]), np.array([b]), c, c)[0]) - r for _, _, a, b, r in h["rods"]) > .02


def test_a_part_that_may_slip_needs_more_room_the_longer_it_is():
    rng, arm = np.random.default_rng(1), AK.arm_with_tool(AK.arm_preset(), .16)
    p, _ = _shapes(np.array([.3, .04, .04]), rng)
    H = np.eye(4)
    H[:3, 3] = 0, 0, -.01
    h = AC.arm_attach(arm, "bar", {"box": (.3, .04, .04)}, H, slip_m=.002, slip_deg=5)["attached"]["bar"]
    grown = {tuple(np.round(a, 3)): r for _, _, a, _, r in h["rods"]}
    assert max(grown.values()) - min(grown.values()) > .008 and h["slip_extra_m"] == pytest.approx(.002 + 2 * np.sin(np.radians(2.5)) * .16, rel=.15)
    rods = [(np.array(a), np.array(b), r) for _, _, a, b, r in h["rods"]]
    for _ in range(60):                                # any turn about the tip and shift within these limits stays inside
        u, v = rng.normal(size=(2, 3))
        u, v = u / np.linalg.norm(u), v / np.linalg.norm(v)
        K = np.array([[0, -u[2], u[1]], [u[2], 0, -u[0]], [-u[1], u[0], 0]])
        t = np.radians(5) * rng.choice([1, rng.random()])
        R = np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * K @ K
        w = (p + H[:3, 3]) @ R.T + .002 * v + arm["tool"][:3, 3]
        assert np.min([AP._segments(np.tile(a, (len(w), 1)), np.tile(b, (len(w), 1)), w, w) - r for a, b, r in rods], axis=0).max() <= 1e-9


def test_grasp_carry_release_moves_a_thing_from_the_cell_to_the_arm_and_back():
    arm = AC.arm_with_rods(AK.arm_with_tool(AK.arm_preset(), .16), {"left": ((.026, 0, -.05), (.026, 0, .01), .008), "right": ((-.026, 0, -.05), (-.026, 0, .01), .008)})
    q, q2 = np.radians([170, -80, 100, -110, -90, 0]), np.radians([100, -80, 100, -110, -90, 30])
    T = AK.arm_fk(arm, q)["tip"]
    away = np.eye(4)
    away[:3, 3] = T[:3, 3] + [0, 0, -.5]
    for thing in ({"box": (.04, .3, .04), "pose": T}, {"points": CORNERS * [.04, .3, .04] / np.ptp(CORNERS) @ T[:3, :3].T + T[:3, 3]},
                  {"vertices": CORNERS * [.04, .3, .04] / np.ptp(CORNERS) @ T[:3, :3].T + T[:3, 3], "faces": FACES}):
        cell = {"bar": thing, "block": {"box": (.1, .1, .1), "pose": away}}
        g = AC.arm_grasp(arm, cell, "bar", q, touch=("left", "right", "tool"))
        assert set(g["things"]) == {"block"} and set(cell) == {"bar", "block"} and "attached" not in arm
        c = AP.arm_clearance(g["arm"], [q, q2], things=g["things"])
        n = len(g["arm"]["attached"]["bar"]["rods"])
        assert c["notes"] == [] and any(p.startswith("bar") for p in c["parts"])
        assert c["pairs"]["allowed"] == n * (n - 1) // 2 + 3 * n and sum(c["pairs"][k] for k in ("compared", "fixed", "apart", "allowed", "left_out")) == c["pairs"]["all"]
        back = AC.arm_release(g["arm"], g["things"], "bar", q2)
        assert set(back["things"]) == {"bar", "block"} and not back["arm"]["attached"]
        here = AC.arm_release(g["arm"], g["things"], "bar", q)["things"]["bar"]
        for k in thing:
            assert np.allclose(here[k], thing[k], atol=1e-12)
        # not named in touch: said
        c = AP.arm_clearance(AC.arm_grasp(arm, cell, "bar", q)["arm"], q)
        assert any("bar: goes through left in the hand" in x for x in c["notes"]) or "points" in thing      # 8 corners: nothing between
    # the held part is compared with the arm itself, the floor and the things, also for an arm of plain lines
    line = AC.arm_attach(AK.arm_with_tool(AK.arm_preset(), .16), "bar", {"box": (.02, .02, 1.0)}, np.eye(4))      # back through the wrist
    same = AC.arm_with_rods(AK.arm_with_tool(AK.arm_preset(), .16), {"rod": ((0, 0, -.49), (0, 0, .49), line["attached"]["bar"]["rods"][0][4])})
    assert AP.arm_clearance(line, [q, q2])["self"]["gap_m"] == pytest.approx(AP.arm_clearance(same, [q, q2])["self"]["gap_m"], abs=1e-9)
    # on the axis of the last joint its distance to wrist 2 never changes: no gap of a motion, but it is said
    some_ = AP.arm_clearance(line, q)["notes"]
    assert len(some_) > 0
    assert any("bar: goes through wrist 2" in x for x in some_)
    across = AC.arm_attach(AK.arm_with_tool(AK.arm_preset(), .16), "bar", {"box": (2.0, .02, .02)}, np.eye(4))
    many = np.random.default_rng(5).uniform(-2.5, 2.5, (300, 6))
    for kw in ({}, {"radius_m": .03}):
        rows = [AP.arm_clearance(across, x, floor_z_m=-5, things={"block": cell["block"]}, **kw) for x in many[:60]]
        assert any(c["self"]["gap_m"] < 0 and any(p.startswith("bar") for p in c["self"]["parts"]) for c in rows)
        assert all(c["floor"]["gap_m"] < 5 for c in rows)
    left = AP.arm_clearance(line, q, things={"block": cell["block"]}, leave_out=[("bar", "block")])["leave_out"]
    assert len(left) == len(line["attached"]["bar"]["rods"])
    for bad, match in (({"name": "tool"}, "taken"), ({"touch": "thumb"}, "touch"), ({"slip_m": -1}, "slip"), ({"shape": {"plane": np.eye(4)}}, "shape")):
        with pytest.raises(ValueError, match=match):
            AC.arm_attach(**{"arm": arm, "name": "bar", "shape": {"box": (.1, .1, .1)}, "pose": np.eye(4), **bad})
    with pytest.raises(ValueError, match="no thing"):
        AC.arm_grasp(arm, cell, "cup", q)
    with pytest.raises(ValueError, match="does not hold"):
        AC.arm_release(arm, {}, "bar", q)


# ---------------------------------------------------------------- 5 回目の点検(REPORT_5.md)、番号は同じ
def test_r5_1_a_held_part_stays_where_it_is_when_the_tool_is_changed():
    arm, q, q2 = AK.arm_with_tool(AK.arm_preset(), .2), np.radians([0, -90, 90, -90, -90, 0]), np.radians([30, -80, 70, -60, -90, 40])
    T = AK.arm_fk(arm, q)["tip"].copy()
    T[2, 3] -= .05
    g = AC.arm_grasp(arm, {"x": {"box": (.1, .05, .1), "pose": T}}, "x", q, touch="tool")["arm"]
    other = AK.arm_with_tool(g, .3, direction=(1, 0, 0))
    assert np.allclose(AC.arm_release(other, {}, "x", q)["things"]["x"]["pose"], T, atol=1e-12)
    a, b = (AC.arm_release(x, {}, "x", q2)["things"]["x"]["pose"] for x in (g, other))
    assert np.allclose(a, b, atol=1e-12) and np.allclose(AK.arm_fk(other, q2)["tip"] @ other["attached"]["x"]["pose"], a, atol=1e-12)


def test_r5_4_a_wall_is_no_floor_for_arm_reach_either():
    arm, W, L = AK.arm_preset(), np.eye(4), np.eye(4)
    W[:3, :3], W[1, 3] = [[0, 1, 0], [0, 0, 1], [1, 0, 0]], -.9
    T = AK.arm_fk(arm, np.radians([[0, -90, 90, -90, -90, 0]]))["tip"]
    assert any("no floor" in n for n in arm_reach(arm, T, things={"w": {"plane": W}})["notes"])
    assert not any("no floor" in n for n in arm_reach(arm, T, things={"w": {"plane": L}})["notes"])


def test_r5_6_the_tool_that_goes_through_a_held_part_is_said():
    arm, q = AK.arm_with_tool(AK.arm_preset(), .15), np.radians([0, -90, 90, -90, -90, 0])
    for touch, said in (((), True), ("tool", False)):
        c = AP.arm_clearance(AC.arm_attach(arm, "p", {"box": (.05, .05, .2)}, np.eye(4), touch=touch), q)
        assert any("goes through tool" in n for n in c["notes"]) is said


def test_r5_7_a_fine_surface_is_attached_with_few_questions(monkeypatch):
    n = 80
    t = np.arange(n) * 2 * np.pi / n
    V = np.concatenate([np.stack([r * np.cos(t), r * np.sin(t), 0 * t + z], 1) for r in (.05, .045) for z in (-.1, .1)])
    i = np.arange(n)
    j = (i + 1) % n
    F = np.concatenate([np.stack(x, 1) for a, b, c, d in ((i, j, n + j, n + i), (2 * n + j, 2 * n + i, 3 * n + i, 3 * n + j),
                                                         (n + i, n + j, 3 * n + j, 3 * n + i), (j, i, 2 * n + i, 2 * n + j)) for x in ((a, b, c), (a, c, d))])
    asked, real = [], AC._to_mesh
    monkeypatch.setattr(AC, "_to_mesh", lambda a, b, x: asked.append(len(a)) or real(a, b, x))
    h = AC.arm_attach(AK.arm_preset(), "tube", {"vertices": V, "faces": F}, np.eye(4))["attached"]["tube"]
    assert sum(asked) < 60_000                         # 40 s before, when every place on the rods was asked
    p = V[F].mean(axis=1)
    d = np.min([AP._segments(np.tile(a, (len(p), 1)), np.tile(b, (len(p), 1)), p, p) - r for _, _, a, b, r in h["rods"]], axis=0)
    assert d.max() <= 1e-9 and h["oversize_m"] < .025
