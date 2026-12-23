# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""上限での差分の回帰テスト。 / Regression tests for finite differences at upper bounds."""

import numpy as np
import pytest

import lensmerit as LM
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


@pytest.mark.parametrize("start", [0.5, 1.0])
def test_crossing_a_bound_recomputes_the_coupled_step(start):
    matrix = np.array([[2.0, 1.0], [1.0, 2.0]])
    gradient = np.array([4.0, -1.0])
    x = np.array([start, 0.0])
    upper = np.array([1.0, np.inf])
    # 第1変数は下限、第2変数はそこでの停留点。 / At the first variable's lower bound, set the second gradient component to zero.
    delta = LO._damped_step(matrix, gradient, x, np.array([0.0, -np.inf]), upper)
    assert delta == pytest.approx([-start, (1.0 + start) / 2.0])


@pytest.mark.parametrize("limit, min_radius, expected", [
    (5.0, 1.0, 0.19730419), (10.0, 40.0, 0.17496552), (12.0, 1.0, 0.14318759),
])
def test_coupled_thickness_limits_converge_with_default_iterations(device, limit, min_radius, expected):
    system = _air_gap(40.0)
    result = LO.optimize_lens(system, ["R0", "R1", "R2", "R3", "t0", "t1", "t2"],
                              min_radius=min_radius, max_thickness=limit, device=device)
    # レビューの独立解。 / Reference from the independent review.
    assert result["merit_final"] == pytest.approx(expected, abs=3e-7)
    assert result["status"] == "converged"
    thicknesses = [s["t"] for s in result["system"]["surfaces"][:3]]
    assert len(thicknesses) == 3
    assert all(0.5 <= value <= limit for value in thicknesses)


def test_optimum_on_the_upper_bound_stays_there(device):
    opts = dict(variables=["t1"], efl_target=0, device=device)
    free = LO.optimize_lens(_air_gap(25.0), **opts)
    bounded = LO.optimize_lens(_air_gap(25.0), max_thickness=25.0, **opts)
    assert free["variables"][0]["final"] > 25.0
    assert bounded["variables"][0]["final"] == 25.0
    assert bounded["merit_final"] == bounded["merit_initial"]


@pytest.mark.parametrize("limit, expected", [(6.0, 0.228843), (6.5, 0.163106), (8.0, 0.049028)])
def test_outward_thickness_does_not_block_doublet_bending(device, limit, expected):
    system = RT.lens_system([
        {"R": 61.47, "t": 6.0, "n": 1.5168, "ap": 12.5},
        {"R": -44.64, "t": 2.5, "n": 1.6477},
        {"R": -129.94, "t": 90.0, "n": 1.0},
    ], stop=0, field=2.0)
    # 厚み固定で曲率だけを最適化したレビューの基準値。 / Review reference with thickness fixed.
    result = LO.optimize_lens(system, ["R0", "R1", "R2", "t0"], max_thickness=limit, device=device)
    assert result["variables"][-1]["initial"] == 6.0
    assert result["variables"][-1]["final"] == limit
    assert result["merit_final"] == pytest.approx(expected, abs=2e-6)
    assert result["status"] == "converged"


@pytest.mark.parametrize("surfaces, field, variables, bounds, expected", [
    ([{"R": 35.0, "t": 5.0, "n": 1.62, "ap": 6.0}, {"R": -80.0, "t": 12.0, "n": 1.0, "ap": 6.0},
      {"R": 25.0, "t": 4.0, "n": 1.5168, "ap": 5.0}, {"R": -90.0, "t": None, "n": 1.0, "ap": 5.0}],
     3.0, ["t1", "R0", "R3"], {"max_thickness": 12.0}, 2.149374),
    ([{"R": 40.0, "t": 3.0, "n": 1.5168, "ap": 4.0}, {"R": -40.0, "t": 30.0, "n": 1.0, "ap": 4.0},
      {"R": 20.0, "t": 3.0, "n": 1.5168, "ap": 4.0}, {"R": -200.0, "t": None, "n": 1.0}],
     2.0, ["R0", "R1", "R2", "R3"], {"min_radius": 20.0}, 0.040220),
])
def test_optimum_with_one_fixed_variable(device, surfaces, field, variables, bounds, expected):
    result = LO.optimize_lens(RT.lens_system(surfaces, stop=0, field=field), variables,
                              iterations=60, device=device, **bounds)
    constrained = next(v for v in result["variables"] if v["name"] in ("t1", "R2"))
    assert constrained["final"] == constrained["initial"] == next(iter(bounds.values()))
    assert result["merit_final"] == pytest.approx(expected, abs=2e-6)


@pytest.mark.parametrize("iterations, tolerance", [(30, 1e-7), (200, 0.0)])
def test_default_operands_can_move_an_air_gap_off_the_bound(iterations, tolerance):
    system = _air_gap(40.0)
    operands = LM.merit_default(system)
    kwargs = dict(fields=operands["fields"], iterations=iterations, tolerance=tolerance)
    free = LM.optimize_lens_operands(system, operands["operands"], ["t1"], **kwargs)
    assert LM.optimize_lens_operands(system, operands["operands"], ["t1"], max_thickness=40.5, **kwargs) == free
    bounded = LM.optimize_lens_operands(system, operands["operands"], ["t1"], max_thickness=40.0, **kwargs)
    assert bounded["variables"][0]["final"] == pytest.approx(39.9982, abs=2e-4)
    assert bounded["merit_final"] == pytest.approx(0.688045, abs=4e-6)


def test_default_operands_can_move_curvature_off_the_bound():
    system = RT.lens_system([{"R": 10.0, "t": 2.0, "n": 1.5168, "ap": 2.0},
                             {"R": -30.0, "t": None, "n": 1.0}], stop=0)
    operands = LM.merit_default(system)
    for min_radius in (1.0, 10.0):
        result = LM.optimize_lens_operands(system, operands["operands"], ["R0"],
                                           min_radius=min_radius, fields=operands["fields"])
        assert result["variables"][0]["final"] > 10.00005
        assert result["merit_final"] == pytest.approx(0.0372179, abs=4e-7)


@pytest.mark.parametrize("max_thickness", [None, 40.0])
def test_thickness_operand_reaches_its_analytic_target(max_thickness):
    operands = [{"op": "TTHI", "surf1": 1, "surf2": 2, "target": 31.0, "weight": 1.0}]
    result = LM.optimize_lens_operands(_air_gap(40.0), operands, ["t1"], max_thickness=max_thickness)
    assert result["variables"][0]["final"] == pytest.approx(31.0, abs=1e-9)
    assert result["merit_final"] < 1e-18


def test_coupled_thickness_operands_can_leave_one_of_two_active_bounds():
    system = RT.lens_system([{"R": 50.0, "t": 4.0, "n": 1.5168, "ap": 5.0},
                             {"R": -50.0, "t": 4.0, "n": 1.0},
                             {"R": -40.0, "t": None, "n": 1.0}], stop=0)
    operands = [{"op": "TTHI", "surf1": 0, "surf2": 2, "target": 6.0, "weight": 1.0},
                {"op": "TTHI", "surf1": 0, "surf2": 1, "target": 5.0, "weight": 1.0}]
    result = LM.optimize_lens_operands(system, operands, ["t0", "t1"], max_thickness=4.0)
    assert [v["final"] for v in result["variables"]] == pytest.approx([4.0, 2.0], abs=1e-8)
    assert result["merit_final"] == pytest.approx(1.0)
