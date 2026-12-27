# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Outside review of 2026-12-25, optics item 7. Truth: the spot itself, evaluated at -T, 0, +T and over the whole tolerance range."""
import math
import numpy as np
import pytest
import lenstol as LT
import raytrace as RT

INF = math.inf


def lens(t=96.0):
    return RT.lens_system([{"R": 51.68, "t": 5.0, "n": 1.5168, "ap": 12.5}, {"R": INF, "t": t, "n": 1.0}], stop=0)


def spot(s, i=None, **pose):
    surf = [dict(q) for q in s["surfaces"]]
    if i is not None:
        surf[i].update(pose)
    return RT.spot_stats(RT.lens_system(surf, stop=0), rings=6, pupil_fill=0.99)["rms_radius"]


@pytest.mark.parametrize("i", [0, 1])
def test_change_per_tolerance_on_axis(i):
    s, T, D = lens(), 1.0, 0.2
    rows = {(r["surface"], r["parameter"]): r for r in
            RT.tolerance_analysis(s, {"tilt_deg": T, "decenter_mm": D}, trials=1)["sensitivity"]}
    want = spot(s, i, tilt=(T, 0.0)) - spot(s)
    assert want > 1e-5
    assert rows[i, "tilt"]["d_rms_spot"] == pytest.approx(want, rel=1e-6) and rows[i, "tilt"]["quadratic"]
    if i == 0:
        assert rows[i, "decenter"]["d_rms_spot"] == pytest.approx(spot(s, i, decenter=(0.0, D)) - spot(s), rel=1e-6)


@pytest.mark.parametrize("dist", ["uniform", "normal", "truncated_normal"])
def test_std_and_inverse_tolerance(dist):
    s, T = lens(), 1.0
    row = [{"kind": "tilt_deg", "surface": 1, "tolerance": T, "distribution": dist}]
    r = LT.tolerance_sensitivity(s, row, LT.tolerance_criteria(rms_spot=True), allowed_degradation={"rms_spot": 0.001})
    x = np.linspace(-1.0, 1.0, 41) * (T if dist != "normal" else 5 * T / 3)
    w = np.ones(41) if dist == "uniform" else np.exp(-0.5 * (x / (T / 3)) ** 2)
    w[[0, -1]] *= 0.5
    y = np.array([spot(s, 1, tilt=(v, 0.0)) for v in x])
    std = math.sqrt(np.average((y - np.average(y, weights=w)) ** 2, weights=w))
    assert r["rss_std"]["rms_spot"] == pytest.approx(std, rel=0.05)
    limit = r["rows"][0]["inverse_sensitivity"]["rms_spot"]
    assert spot(s, 1, tilt=(limit, 0.0)) - spot(s) == pytest.approx(0.001, rel=0.05)


def test_linear_parameter_is_the_central_difference():
    s = lens()
    r = [q for q in RT.tolerance_analysis(s, trials=1)["sensitivity"] if q["parameter"] == "R"][0]
    lo, hi = spot(s, 0, R=51.68 * 0.995), spot(s, 0, R=51.68 * 1.005)
    assert r["d_rms_spot"] == (hi - lo) / 2.0 and not r["quadratic"]


def test_compensated_reference():
    """A compensator that improves the nominal lens is no sensitivity: with a vanishing tolerance nothing changes."""
    s = lens(97.0)
    row = [{"kind": "tilt_deg", "surface": 1, "tolerance": 1e-3}]
    r = LT.tolerance_sensitivity(s, row, LT.tolerance_criteria(rms_spot=True, rings=2), LT.tolerance_compensators("t1"))
    assert r["rss_std"]["rms_spot"] < 1e-6

