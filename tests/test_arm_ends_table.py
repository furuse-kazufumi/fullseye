# -*- coding: utf-8 -*-
"""離れていく組(leaving)と道の端の余りの表。期待は手で計算できる腕(直動 2 軸、縦の棒)で、直す前に全部書いた。

縦の棒(半径 R)の先が、高さ 0 の面の上 h にある。始めのすき間 g0 = h - R(h = 0 は軸の先が面の上 = ペンが触れて始まる形)。
動きの列は (横 x, 縦 z) で、単位は m。真の答え:
  離れる           押し込み 0。負にしない。
  1.5 mm 近づく     触れて始まる: 押し込み 1.5 mm = 負。触れずに始まる: 本当のすき間 g0 - 1.5 mm(負とは限らない)。
  30 mm 刺して抜く  負。押し込みは「少なくとも」。
  突き抜けて戻る    負。同じ。
  横へずれて外れる  押し込み 0。負にしない。触れたまま(重なり tol_m 以上)動いた分は判断できないので complete は False(7 回目の点検)。
"""
from __future__ import annotations

import math

import numpy as np
import pytest

import armcell as AC
import armkin as AK
import armplan as PL

R, TOL, LEAVE = .005, 2e-4, .003


def _gantry():
    """x と z に真っすぐ動き、棒は真下へ 0.3 m。z = 0、x = 0 で棒の先が原点。"""
    arm = AK.arm_from_dh([(0, 0, 0, math.pi / 2), (0, 0, 0, 0)], convention="standard", length_unit="m", angle_unit="rad", prismatic=[True, True],
                         limits=[(-1, 1), (-1, 1)], speed=[1, 1])
    arm["pre"][0] = AK._hom(AK._z_to(np.array([1., 0, 0])))
    arm["post"][0] = np.eye(4)
    arm["pre"][1] = np.linalg.inv(arm["pre"][0])
    arm["post"][1] = np.eye(4)
    arm["body"] = (("pin", 2, (0, 0, 0), (0, 0, .3), R),)
    assert AK.arm_fk(arm, [.1, .2])["tip"][:3, 3] == pytest.approx([.1, 0, .2])
    return arm


def _box(x, y, z):
    T = np.eye(4)
    T[2, 3] = -z / 2
    return {"box": (x, y, z), "pose": T}


def _tube(n=48, r1=.03, r2=.02, h=.1):
    """縦の管。上の縁の幅は 10 mm、x = 0 が縁の真ん中。"""
    t = np.arange(n) * 2 * np.pi / n
    V = np.concatenate([np.stack([r * np.cos(t) - .025, r * np.sin(t), 0 * t + z], 1) for r in (r1, r2) for z in (-h, 0)])
    i = np.arange(n)
    j = (i + 1) % n
    F = [np.stack(x, 1) for a, b, c, d in ((i, j, n + j, n + i), (2 * n + j, 2 * n + i, 3 * n + i, 3 * n + j), (n + i, n + j, 3 * n + j, 3 * n + i),
                                         (j, i, 2 * n + i, 2 * n + j)) for x in ((a, b, c), (a, c, d))]
    return {"vertices": V, "faces": np.concatenate(F)}


S = .05
THINGS = {"ball": {"points": np.array([[0, 0, -.015]]), "radius_m": .015}, "thin bar": _box(.004, .1, .004), "box": _box(.05, .05, .04), "tube": _tube(),
          "thin plate": _box(.05, .05, .0005),
          "sheet": {"vertices": np.array([[-S, -S, 0], [S, -S, 0], [S, S, 0], [-S, S, 0]]), "faces": np.array([[0, 1, 2], [0, 2, 3]])}}
STARTS = {"axis on the surface": -R, "just touching": 0., "0.01 mm": 1e-5, "0.03 mm": 3e-5, "0.05 mm": 5e-5, "2.5 mm": .0025, "far enough": .005}
MOVES = {"away": [(0, 0), (0, .05)], "nearer": [(0, 0), (0, -.0015), (0, .05)], "stab": [(0, 0), (0, -.03), (0, .05)],
         "through": [(0, 0), (0, -.12), (0, .05)], "sideways": [(0, 0), (.09, 0), (.09, .05)]}


@pytest.mark.parametrize("move", MOVES)
@pytest.mark.parametrize("start", STARTS)
@pytest.mark.parametrize("thing", THINGS)
def test_leaving(thing, start, move):
    g0, way = STARTS[start], np.array(MOVES[move], float)
    q = way + [0, g0 + R]
    r = PL.arm_motion_clearance(_gantry(), q, things={"it": THINGS[thing]}, leaving=[("pin", "it")], tol_m=TOL)
    x, = r["leaving"]
    touching, apart = g0 <= 0, g0 >= LEAVE
    fuzz = 1.01 * AC.POINTS_TOL_M if thing == "ball" else 1e-9      # the gap to points is known to that, and never too large
    assert x["start_gap_m"] == pytest.approx(g0, abs=fuzz) and x["left_at"] is not None
    along = move == "sideways" and g0 < -TOL           # overlaps and moves on: not judged
    assert r["complete"] is not along and any("not judged" in n for n in r["notes"]) is along
    assert r["proved_m"] <= r["gap_m"] + 1e-12 and np.isfinite(r["proved_m"])
    if move in ("away", "sideways"):
        assert x["pressed_m"] == 0 and x["pressed_capped"] is False and r["proved_m"] > 0
        assert r["gap_m"] == pytest.approx(g0, abs=fuzz) if apart else r["gap_m"] >= LEAVE - 1e-9
        assert len(r["notes"]) > 0
        assert not any("pushed" in n or "cannot be told" in n for n in r["notes"])
    elif apart:                                        # compared from the start on, like any other pair
        assert x["pressed_m"] == 0
        assert r["gap_m"] == pytest.approx(g0 - .0015, abs=fuzz) if move == "nearer" else r["gap_m"] < -.004
    elif move == "nearer":
        # a sheet or plate is thinner than that: more than nothing, but only the least it can be
        thin = thing in ("thin plate", "sheet")
        want = max(g0, 0) - .0015
        if touching and thin and g0 < 0:
            assert r["proved_m"] < 0 and x["pressed_capped"] is True and x["pressed_m"] > 0
        else:
            assert r["gap_m"] == pytest.approx(want, abs=max(fuzz, 1e-6)) and want - TOL - fuzz <= r["proved_m"] <= r["gap_m"]
            assert x["pressed_m"] == pytest.approx(.0015, abs=TOL)
    else:
        assert r["gap_m"] < -5e-4 and r["proved_m"] < -5e-4 and x["pressed_m"] > 5e-4 and x["pressed_capped"] is True
        assert len(r["notes"]) > 0
        assert any("at least" in n for n in r["notes"])


def test_leaving_on_a_plane_knows_the_depth_exactly():
    for g0 in (-R, 0., 1e-5):
        q = np.array(MOVES["stab"]) + [0, g0 + R]
        r = PL.arm_motion_clearance(_gantry(), q, things={"it": {"plane": np.eye(4)}}, leaving=[("pin", "it")], tol_m=TOL)
        assert r["gap_m"] == pytest.approx(max(g0, 0) - .03, abs=1e-9) and r["leaving"][0]["pressed_capped"] is False


def test_a_part_that_starts_deep_inside_is_said_to_be_unknown():
    r = PL.arm_motion_clearance(_gantry(), [[0, -.02], [0, .05]], things={"it": THINGS["box"]}, leaving=[("pin", "it")], tol_m=TOL)
    x, = r["leaving"]
    assert x["pressed_m"] == 0 and x["pressed_capped"] is True and r["complete"] is False and any("cannot be told" in n for n in r["notes"])


def test_a_pair_that_only_slides_along_says_how_far():
    # the pin passes 4 mm beside a bar 4 mm wide: it overlaps by 3 mm at the start and all the way down
    r = PL.arm_motion_clearance(_gantry(), [[.004, 0], [.004, -.03], [.004, .05]], things={"it": THINGS["thin bar"]}, leaving=[("pin", "it")], tol_m=TOL)
    x, = r["leaving"]
    assert x["pressed_m"] == 0 and x["slid_m"] == pytest.approx(.03, abs=TOL) and any("beside" in n for n in r["notes"])


@pytest.mark.parametrize("tol", [TOL, 1e-3])
@pytest.mark.parametrize("mm, said", [(1, None), (4, True), (30, True)])
def test_passing_beside_is_not_judged_however_short_it_is(mm, said, tol):
    """脇に 3 mm 重なったまま下りる。まっすぐ離れる動き(脇 5 mm 以内なら 0.45 mm + tol_m)より長ければ、短くても注。"""
    said = mm * 1e-3 > 4.5e-4 + tol if said is None else said
    q = [[.004, 0], [.004, -mm * 1e-3], [.004, .05]]
    r = PL.arm_motion_clearance(_gantry(), q, things={"it": _box(.004, .1, .1)}, leaving=[("pin", "it")], tol_m=tol)
    assert r["leaving"][0]["pressed_m"] == 0 and r["complete"] is not said and any("not judged" in n for n in r["notes"]) is said


@pytest.mark.parametrize("tol", [TOL, 1e-3])
def test_lifting_straight_off_the_side_of_something_is_judged(tol):
    for x in (0., .002, .004, .0065):                  # the pin stands beside a plate that is 4 mm wide, 5 mm deep, and is pulled out upwards
        r = PL.arm_motion_clearance(_gantry(), [[x, 0], [x, .05]], things={"it": _box(.004, .1, .1)}, leaving=[("pin", "it")], tol_m=tol)
        assert r["complete"] is True and r["proved_m"] > 0, x


def test_moving_along_a_plane_is_judged_whole():
    r = PL.arm_motion_clearance(_gantry(), MOVES["sideways"], things={"it": {"plane": np.eye(4)}}, leaving=[("pin", "it")], tol_m=TOL)
    assert r["complete"] is True and r["leaving"][0]["slid_m"] >= .09


def test_the_only_pair_that_never_leaves_has_a_value():
    r = PL.arm_motion_clearance(_gantry(), [[0, R], [0, -.03]], things={"it": THINGS["box"]}, leaving=[("pin", "it")], tol_m=TOL)
    assert r["proved_m"] <= r["gap_m"] < 0 and r["complete"] is False
    r = PL.arm_motion_clearance(_gantry(), [[0, 0], [0, .001]], things={"it": THINGS["box"]}, leaving=[("pin", "it")], tol_m=TOL)
    assert math.isnan(r["proved_m"]) and r["complete"] is False      # touches all the time and was not pushed: there is nothing to say


# ---------------------------------------------------------------- 道の端の余り
SPARE = (-1e-3, -1e-5, -1e-6, 0., 1e-6, 1e-5, 3e-5, 3.9e-5, 4.1e-5, 1e-4, 2e-3)


@pytest.mark.parametrize("spare", SPARE)
@pytest.mark.parametrize("kind", ["down to it", "level", "up from it"])
@pytest.mark.parametrize("clear", [.008, 1e-4])
def test_the_spare_of_an_end(spare, kind, clear):
    """端の余り(すき間 - 望みのすき間)。0 以上なら、まっすぐ行ける動きは必ず見つかる。負の終わりは断り、負の始めは離れるなら通す。"""
    low, high = R + clear + spare, .1
    a, b = {"down to it": ((0, high), (0, low)), "level": ((0, low), (.3, low)), "up from it": ((0, low), (0, high))}[kind]
    if low <= R + 1e-9:                                # touches: refused, whatever the way
        want = "start" if kind != "down to it" else "goal"
    else:
        want = "ok" if spare >= 0 or kind == "up from it" else "goal"
    r = PL.arm_free_path(_gantry(), a, b, floor_z_m=0., clearance_m=clear)
    assert r["why"] == want and r["ok"] is (want == "ok")
    if r["ok"]:
        assert len(r["corners"]) == 0 and r["q_rad"][-1] == pytest.approx(b)
        least = clear if spare >= 4e-5 or spare < 0 else clear - min(2e-5, clear / 2)
        assert least * (1 - 1e-6) <= r["proved_m"] <= r["gap_m"] + 1e-12
        assert r["gap_m"] >= clear - 1e-9
    assert any("to spare" in n for n in r["notes"]) is (r["ok"] and 0 <= spare < 4e-5)
