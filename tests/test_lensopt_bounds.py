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
    assert bounded["status"] == "converged"
    assert bounded["converged"] is True


@pytest.mark.parametrize("cap, expected_r, expected_merit", [
    (20.0, 51.69948619, 1.12495752197890),
    (33.3, 51.69831590, 1.07146443104810),
    (60.0, 51.69607017, 0.96799503141037),
    (150.0, 51.68952234, 0.65781114899174),
    (300.0, 51.68212893, 0.27339330063098),
    (500.0, 51.67914729, 0.01918860455173),
    (560.0, 51.67978750, 0.00055840224908),
    (None, 51.68000084, 0.00002409116724),
])
def test_singlet_converges_to_independent_optimum(device, cap, expected_r, expected_merit):
    # 固定厚みのスカラー探索と、上限なしの Nelder–Mead 解。 / Scalar minimization at the cap and unbounded Nelder–Mead.
    result = LO.optimize_lens(RT.example_system("singlet"), ["R0", "t0"], max_thickness=cap, device=device)
    assert result["merit_final"] < result["merit_initial"]
    assert result["merit_final"] == pytest.approx(expected_merit, abs=1e-9)
    radius, thickness = result["variables"]
    assert radius["final"] == pytest.approx(expected_r, abs=2e-5)
    assert thickness["final"] == (cap if cap is not None else pytest.approx(572.02731756, abs=2e-3))
    assert result["status"] == "converged"
    assert result["converged"] is True


@pytest.mark.parametrize("cap, reference, reference_merit", [
    (3.0, [61.20821258484, -43.47260942965, -129.60792545871, 3.0, 3.0], 0.03222073205),
    (4.0, [53.48140759822, -44.09959639712, -173.39160922595, 4.0, 4.0], 0.00046548252),
    (5.0, [55.35261766458, -43.09940877109, -155.49191253182, 5.0, 5.0], 0.00046619464),
    (6.0, [52.58053514168, -43.59965631667, -180.76388686074, 6.0], 0.00046721095),
    (None, [52.58053510221, -43.59965632902, -180.76388729237, 6.0], 0.00046721095),
])
def test_doublet_with_feasible_descent_does_not_report_convergence(device, cap, reference, reference_merit):
    system = RT.example_system("doublet")
    variables = ["R0", "R1", "R2", "t0", "t1"][:len(reference)]
    result = LO.optimize_lens(system, variables, max_thickness=cap, device=device)

    def merit(values):
        surfaces = [dict(surface) for surface in system["surfaces"]]
        for name, value in zip(variables, values):
            surfaces[int(name[1])][name[0]] = value
        candidate = RT.lens_system(surfaces, stop=system["stop"], field=system["field"])
        return LO.merit_function(candidate, efl_target=RT.paraxial_trace(system)["efl"])["merit"]

    # レビューの実行可能解に向かう微小ステップ。 / A small feasible step toward the reviewer's comparison lens.
    assert merit(reference) == pytest.approx(reference_merit, abs=1e-10)
    end = np.array([v["final"] for v in result["variables"]])
    assert end[3:].max() <= (cap if cap is not None else np.inf)
    final_merit = result["merit_final"]
    assert final_merit == pytest.approx(merit(end), abs=1e-10)
    if final_merit > reference_merit + 1e-9:
        assert merit(end + 1e-3 * (reference - end)) < final_merit - 1e-5
        assert result["status"] == "stalled"
        assert result["converged"] is False


def test_doublet_with_fixed_thicknesses_still_converges(device):
    result = LO.optimize_lens(RT.example_system("doublet"), ["R0", "R1", "R2"], max_thickness=6.0, device=device)
    # 曲率のみを動かしたレビューの比較解。 / Review reference varying only the curvatures.
    assert result["merit_final"] == pytest.approx(0.00046721095, abs=2e-8)
    assert result["status"] == "converged"
    assert result["converged"] is True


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


def _separate_pair():
    return RT.lens_system([{"R": 40.0, "t": 4.0, "n": 1.52, "ap": 8.0}, {"R": -30.0, "t": 1.5, "n": 1.0},
                           {"R": -45.0, "t": 3.0, "n": 1.62}, {"R": 60.0, "t": 55.0, "n": 1.0}])


@pytest.mark.parametrize("lens, variables, limit, iterations, merit", [
    ("catalog_doublet", ["R0", "R1", "t0"], 6.0, 40, 0.0529614786),
    (None, ["R0", "R1", "R2", "R3", "t0", "t1", "t2"], 5.0, 400, 0.1071033493),
    (None, ["R0", "R1", "R2", "R3", "t0", "t1", "t2"], 5.5, 400, 0.0332144528),
])
def test_a_minimum_next_to_lost_rays_is_converged(device, lens, variables, limit, iterations, merit):
    """片側へ動かすと光線が欠ける最適点。差分の傾きは大きいが、実際にはどちらへも下がらない。

    Rays are lost on one side of this minimum: the difference quotient is steep there, yet no move lowers the merit.
    """
    system = _separate_pair() if lens is None else RT.example_system(lens)
    result = LO.optimize_lens(system, variables, max_thickness=limit, iterations=iterations, device=device)
    assert result["merit_final"] == pytest.approx(merit, rel=1e-6)
    assert result["status"] == "converged"
    assert result["converged"] is True

    end, final = result["system"], result["merit_final"]
    for name in variables:
        index, key = int(name[1]), name[0]
        value = end["surfaces"][index][key]
        for size in np.logspace(-10, -2, 9):
            for moved in (value * (1.0 - size), value * (1.0 + size)):
                if key == "t" and not 0.5 <= moved <= limit:
                    continue
                surfaces = [dict(s) for s in end["surfaces"]]
                surfaces[index][key] = moved
                trial = LO.merit_function(dict(end, surfaces=surfaces), efl_target=result["efl_target"])["merit"]
                assert trial > final * (1.0 - 1e-7), (name, size)


@pytest.mark.parametrize("name, variables, limits, merit, status", [
    ("singlet", ["R0", "t0"], {"max_thickness": 12.0}, 1.15775878, "converged"),            # 厚みは上限の上 / on the limit
    ("singlet", ["R0", "R1", "t0"], {"max_thickness": 9.0}, 0.989944178, "converged"),
    ("catalog_doublet", ["R0", "R1", "t0"], {"max_thickness": 6.0}, 0.0529614786, "converged"),
    ("doublet", ["R0", "R1", "R2", "t0"], {}, 0.0542565779, "stalled"),                      # 続ければ 0.0003 未満まで下がる
])
def test_operands_say_converged_under_the_same_rule_as_optimize_lens(name, variables, limits, merit, status):
    system = RT.example_system(name)
    result = LM.optimize_lens_operands(system, variables=variables, **limits)
    assert result["merit_final"] == pytest.approx(merit, rel=1e-6)
    assert result["status"] == LO.optimize_lens(system, variables, **limits)["status"] == status
    assert result["converged"] is (status == "converged")
    if status == "stalled":
        assert LO.optimize_lens(result["system"], variables, damping=1e-6, iterations=200)["merit_final"] < 3e-4


@pytest.mark.parametrize("answer", [True, False])
def test_the_convergence_test_changes_only_the_status(monkeypatch, answer):
    """判定の答えがどちらでも、レンズ・評価値・反復の数・減衰は同じ / Only the status follows the answer of the test."""
    args = dict(variables=["R0", "R1", "t0", "g0"], max_thickness=9.0, glass_candidates=[(1.52, 64.2), (1.62, 36.4)])
    plain = LM.optimize_lens_operands(RT.example_system("singlet"), **args)
    calls = []
    monkeypatch.setattr(LO, "_no_single_gain", lambda *a: calls.append(1) or answer)
    forced = LM.optimize_lens_operands(RT.example_system("singlet"), **args)
    assert calls and forced["converged"] is answer
    assert forced["status"] == ("converged" if answer else "stalled")
    assert {**plain, "status": 0, "converged": 0} == {**forced, "status": 0, "converged": 0}


def test_the_convergence_test_has_a_bounded_cost():
    """変数 1 つにつき多くても 33 回。 / At most 33 evaluations per variable, also when nothing ever settles."""
    count = []

    def residual_at(x):
        count.append(1)
        return np.array([1.0 + 10.0 + len(count)])                 # いつも大きく悪化する / always much worse

    x = np.zeros(3)
    wide = np.full(3, 1.0)
    assert LO._no_single_gain(np.ones((1, 3)), np.array([1.0]), 1.0, x, -wide, wide, 1e-7,
                              lambda x_now, j: 1e-3, residual_at, lambda: False)
    assert len(count) == 3 * 33


def _narrow_rear(ap):
    return RT.lens_system([dict(R=70, t=5, n=1.6, ap=7), dict(R=-350, t=None, n=1.0, ap=ap)], stop=0)


def _both(system, variables, rings=3, efl_target=None, fields=None, **limits):
    """2 つの関数を、同じ視野・同じ輪数の評価で走らせる / Both functions on the same fields and rings."""
    table = LM.merit_default(system, rings=rings, efl_target=efl_target, fields=fields)
    return (LO.optimize_lens(system, variables, rings=rings, efl_target=efl_target, fields=fields, **limits),
            LM.optimize_lens_operands(system, table, variables, **limits))


@pytest.mark.parametrize("variables", [["c0"], ["c0", "c1"]])
def test_a_lens_that_keeps_only_the_chief_ray_is_not_converged(variables):
    direct, table = _both(_narrow_rear(1.5), variables, rings=2, efl_target=20.0, min_radius=60.0)
    assert direct["rays_lost"] == 18
    assert [row["rays_lost"] for row in table["table_after"]["table"] if "rays_lost" in row] == [18]
    for result in (direct, table):
        assert (result["status"], result["converged"]) == ("stalled", False)


def _side_stop(ap):
    """軸外の光束だけが後ろの絞り板で欠ける / Only the off-axis beams lose rays, at a plate far behind the stop."""
    return RT.lens_system([dict(R=60.0, t=4.0, n=1.6, ap=4.0), dict(R=-150.0, t=30.0, n=1.0),
                           dict(R=np.inf, t=35.0, n=1.0, ap=ap)], stop=0)


def _rows_lost(result):
    return [row["rays_lost"] for row in result["table_after"]["table"] if "rays_lost" in row]


@pytest.mark.parametrize("weights, status", [(None, "stalled"), ([1.0, 1.0, 0.0], "converged")])
@pytest.mark.parametrize("variables", [["c0"], ["c0", "c1"]])
def test_one_lost_field_out_of_three_is_enough(variables, weights, status):
    """3 視野のうち 1 つだけが主光線のみ。重み 0 の視野は評価に入らないので数えない / A field of weight 0 is no part of the merit."""
    factors = [dict(field=0.0, vcx=0.85, vcy=0.85), dict(field=1.0, vcx=0.85, vcy=0.85), dict(field=3.0, vcx=0.0, vcy=0.0)]
    system = RT.lens_system([dict(R=70, t=5, n=1.6, ap=7), dict(R=-350, t=70, n=1.0, ap=1.5)], stop=0, vignetting=factors)
    fields = [0.0, 1.0, 3.0]
    common = dict(rings=3, fields=fields, field_weights=weights)
    direct = LO.optimize_lens(system, variables, efl_target=0, min_radius=60.0, **common)
    table = LM.optimize_lens_operands(system, LM.merit_default(system, **common), variables, min_radius=60.0)
    assert [int((~RT.ray_bundle(direct["system"], field=f, rings=3)["valid"]).sum()) for f in fields] == [0, 0, 36]
    assert _rows_lost(table) == [0, 0, 36]
    for result in (direct, table):
        assert (result["status"], result["converged"]) == (status, status == "converged")


def test_a_vignetted_lens_at_its_optimum_is_converged():
    system, fields = _side_stop(4.0), [0.0, 2.0, 4.0]
    direct, table = _both(system, ["R0"], fields=fields)
    assert all(0 < lost < 36 for lost in _rows_lost(table)[2:]) and 0 < direct["rays_lost"] < 36
    for result in (direct, table):
        assert (result["status"], result["converged"]) == ("converged", True)


@pytest.mark.parametrize("op", ["RSCE", "RSCH", "TRAN", "OPDW"])
def test_every_row_that_samples_a_pupil_is_checked(op):
    """主光線 1 本の RMS は 0 なので、判定が無ければ「完全な像」に見える / One ray has a spot of zero."""
    system = _narrow_rear(0.01)
    rows = [dict({"op": op, "rings": 2, "weight": 1.0}, **({"target": 0.0} if op.startswith("RSC") else {}))]
    for variables in (["R0"], ["g0"]):
        result = LM.optimize_lens_operands(system, rows, variables, iterations=60,
                                           glass_candidates=[(1.6, 50.0)] if variables == ["g0"] else None)
        assert result["status"] in ("stalled", "iterations")
        assert result["converged"] is False
