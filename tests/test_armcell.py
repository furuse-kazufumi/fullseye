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
