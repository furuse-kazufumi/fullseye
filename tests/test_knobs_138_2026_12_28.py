# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Parameters of the operators of 1.3.8 that the ledger probe cannot see change the answer; here each of them does.

台帳の探り(tools/ledger_gaps.py)の見本では答えが変わらない引数が、効く場面では答えを変えることを 1 つずつ確かめる。
"""
from __future__ import annotations

import json
import math

import numpy as np
import pytest

import armkin
import armmoveit
import armplan
import armreach
import colorconstancy as cc
import inspectdrift
import liquidvessel
import surfacegrow


def _at(x, y, z):
    T = np.eye(4)
    T[:3, 3] = x, y, z
    return T


@pytest.fixture(scope="module")
def flat():
    return armkin.arm_from_dh([(0, 0, .5, 0), (0, 0, .3, 0)], convention="standard", length_unit="m", angle_unit="rad", limits=[(-3, 3)] * 2)


@pytest.fixture(scope="module")
def tool():
    return armkin.arm_with_tool(armkin.arm_preset("ur5e"), .2)


POST = {"post": {"box": (.05, .05, .5), "pose": _at(.75 * math.cos(1.0), .75 * math.sin(1.0), 0)}}


def test_free_path_limits(flat):
    kw = dict(things=POST, radius_m=.02)
    far, near = (armplan.arm_free_path(flat, [0, 0], [2, 0], clearance_m=c, **kw) for c in (.02, .001))
    assert far["ok"] and near["ok"] and far["gap_m"] >= .02 - 1e-9
    assert not np.array_equal(far["q_rad"], near["q_rad"]) or near["gap_m"] < .02
    assert armplan.arm_free_path(flat, [0, 0], [2, 0], max_nodes=1, **kw)["why"] == "not_found"
    assert armplan.arm_free_path(flat, [0, 0], [2, 0], max_rows=50, **kw)["why"] == "max_rows"
    assert armplan.arm_free_path(flat, [0, 0], [2, 0], max_s=1e-9, **kw)["why"] == "max_s"


def test_a_thicker_tool_is_nearer(tool):
    q = np.array([0., -1.2, 1.6, -1.97, -1.5707963, 0.])
    tip = armkin.arm_fk(tool, q)["tip"]
    wall = {"wall": {"box": (.02, .2, .02), "pose": tip @ _at(.03, 0, -.05)}}
    still = np.stack([q, q])
    gaps = [armplan.arm_motion_clearance(tool, still, things=wall, tool_radius_m=r)["gap_m"] for r in (.005, .015)]
    assert gaps == pytest.approx([.015, .005], abs=1e-6)
    reach = [armreach.arm_reach(tool, tip[None], things=wall, start_rad=q, sort="move_deg", tool_radius_m=r)["table"]["things_m"][0] for r in (.005, .015)]
    assert reach[0] - reach[1] == pytest.approx(.01, abs=1e-6)
    assert [armplan.arm_free_path(tool, q, q, things=wall, clearance_m=.01, tool_radius_m=r)["ok"] for r in (.005, .015)] == [True, False]
    arm = armkin.arm_with_tool(armkin.arm_from_urdf(armmoveit.arm_urdf_write(armkin.arm_preset("ur5e"))["urdf"], tip_link="flange"), .2)
    said = [" ".join(armmoveit.arm_scene_write(arm, wall, q, tool_radius_m=r)["notes"]) for r in (.005, .015)]
    assert "radius 5 mm" in said[0] and "radius 15 mm" in said[1]


def test_reach_rolls_and_reasons():
    arm = armkin.arm_preset("ur5e")
    T = np.tile(np.diag([1., -1., -1., 1.]), (4, 1, 1))
    T[:, :3, 3] = [[.4, .2, .1], [.5, 0, .2], [1.5, 0, .2], [1.6, 0, .2]]
    assert [len(armreach.arm_reach(arm, T, reasons=n)["reasons"]) for n in (0, 1, 100)] == [0, 1, 2]
    few, many = (armreach.arm_reach(arm, T[:2], task="axis", rolls=n)["table"]["answers"] for n in (1, 12))
    assert np.all(many > few)


def test_leaving_gap(flat):
    near = {"b": {"box": (.02, .02, .02), "pose": _at(.8, -.03, 0)}}
    left = [armplan.arm_motion_clearance(flat, np.stack([[0, 0], [.3, 0]]), things=near, leaving=[("joint 2 - 3", "b")], leave_gap_m=g,
                                         radius_m=.02)["leaving"][0]["left_at"] for g in (.003, .05)]
    assert left[0] < left[1]


def test_light_estimates():
    rng = np.random.default_rng(0)
    img = np.clip(rng.random((64, 64, 3)) ** 2 * [1, .8, .5] * np.linspace(.3, 1, 64)[None, :, None], 0, 1)
    light = [cc.illuminant_estimate(img, m, **k)["illuminant"] for m, k in (("shades_of_gray", dict(p=2.)), ("shades_of_gray", dict(p=6.)),
                                                                          ("gray_edge", dict(sigma=1.)), ("gray_edge", dict(sigma=2.)))]
    assert np.abs(light[0] - light[1]).max() > 1e-3 and np.abs(light[2] - light[3]).max() > 1e-3
    two = np.full((64, 64, 3), .5)
    two[:, :32] *= [1, .8, .6]
    two[:, 32:] *= [.9, .85, .7]
    assert [cc.illuminant_estimate(two, mixed_deg=d)["mixed"]["detected"] for d in (3., 30.)] == [True, False]


def test_surface_levels_and_drain_steps():
    s = surfacegrow.grow_surface(["turning", {"part": "rust"}], (64, 64), 10., seed=1)
    a, b = (surfacegrow.surface_image(s, levels=n) for n in (2, 16))
    assert np.abs(a - b).max() > 1e-6
    coarse, fine = (liquidvessel.tank_drain([0., 60., 120.], .5, 1e-4, lambda h: .1 * (1 + 3 * np.sin(20 * h) ** 2), n_steps=k) for k in (2, 400))
    assert json.dumps(coarse, default=lambda v: np.asarray(v).tolist()) != json.dumps(fine, default=lambda v: np.asarray(v).tolist())


def test_nothing_to_read_is_refused():
    with pytest.raises(ValueError, match="arm_scene_read: .*empty"):
        armmoveit.arm_scene_read({})
    for nothing in ([], "", ["", "  "]):
        with pytest.raises(ValueError, match="drift_audit_check: .*empty"):
            inspectdrift.drift_audit_check(nothing)
