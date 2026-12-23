# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""上限での差分の回帰テスト。 / Regression tests for finite differences at upper bounds."""

import pytest

import lensopt as LO
import raytrace as RT


@pytest.fixture(params=[None, "cpu"], ids=["scalar", "tensor-cpu"])
def device(request):
    if request.param is not None:
        pytest.importorskip("torch")
    return request.param


def _air_gap(t):
    return RT.lens_system([
        {"R": 50.0, "t": 10.0, "n": 1.5168, "ap": 5.0},
        {"R": -50.0, "t": t, "n": 1.0, "ap": 8.0},
        {"R": 40.0, "t": 3.0, "n": 1.5168, "ap": 8.0},
        {"R": -40.0, "t": None, "n": 1.0, "ap": 8.0},
    ], stop=0, field=5.0)


@pytest.mark.parametrize("start", [40.0, 45.0])
def test_an_air_gap_can_move_inward_from_its_upper_bound(device, start):
    opts = dict(variables=["t1"], efl_target=0, device=device)
    free = LO.optimize_lens(_air_gap(40.0), **opts)
    bounded = LO.optimize_lens(_air_gap(start), max_thickness=40.0, **opts)
    assert bounded["variables"][0]["initial"] == 40.0
    assert bounded["variables"][0]["final"] == pytest.approx(30.417, abs=0.01)
    assert bounded["variables"][0]["final"] == pytest.approx(free["variables"][0]["final"], abs=0.01)
    assert bounded["merit_final"] == pytest.approx(free["merit_final"], abs=1e-7)


def test_positive_curvature_can_move_inward_from_its_upper_bound(device):
    system = RT.lens_system([
        {"R": 10.0, "t": 2.0, "n": 1.5168, "ap": 2.0},
        {"R": -30.0, "t": None, "n": 1.0},
    ], stop=0)
    opts = dict(variables=["R0"], efl_target=0, device=device)
    free = LO.optimize_lens(system, min_radius=1.0, **opts)
    bounded = LO.optimize_lens(system, min_radius=10.0, **opts)
    assert bounded["variables"][0]["final"] == pytest.approx(-82.97, abs=0.1)
    assert bounded["variables"][0]["final"] == pytest.approx(free["variables"][0]["final"], abs=0.1)
    assert bounded["merit_final"] == pytest.approx(free["merit_final"], abs=1e-7)


def test_inactive_bound_preserves_every_accepted_merit(device):
    system = _air_gap(40.0)
    opts = dict(variables=["t1"], efl_target=0, device=device)
    assert LO.optimize_lens(system, max_thickness=60.0, **opts) == LO.optimize_lens(system, **opts)


def test_optimum_on_the_upper_bound_stays_there(device):
    opts = dict(variables=["t1"], efl_target=0, device=device)
    free = LO.optimize_lens(_air_gap(25.0), **opts)
    bounded = LO.optimize_lens(_air_gap(25.0), max_thickness=25.0, **opts)
    assert free["variables"][0]["final"] > 25.0
    assert bounded["variables"][0]["final"] == 25.0
    assert bounded["merit_final"] == bounded["merit_initial"]
