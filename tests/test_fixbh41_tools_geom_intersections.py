"""公開交点演算の FIXBH41 回帰試験。/ FIXBH41 public-intersection regressions."""
from __future__ import annotations

from collections import Counter
from fractions import Fraction
import math

import numpy as np
import pytest

import geometry2d
import tools_geom


PARAMETER_TOLERANCE = Fraction(1, 10**9)
POSITION_TOLERANCE = 1e-6


def _exact_parameters(first, second):
    """float64 直線の厳密な交点位置。/ Exact dyadic parameters for two float64 lines."""
    ar0, ac0, ar1, ac1 = map(Fraction, first)
    br0, bc0, br1, bc1 = map(Fraction, second)
    adr, adc = ar1 - ar0, ac1 - ac0
    bdr, bdc = br1 - br0, bc1 - bc0
    denominator = adr * bdc - adc * bdr
    if denominator == 0:
        return None
    delta_r, delta_c = br0 - ar0, bc0 - ac0
    first_t = (delta_r * bdc - delta_c * bdr) / denominator
    second_t = (delta_r * adc - delta_c * adr) / denominator
    point = (ar0 + first_t * adr, ac0 + first_t * adc)
    return first_t, second_t, point


def _contract_parallel(first, second):
    """文書どおりの平行判定。/ Mirror the documented relative 1e-12 decision."""
    ar0, ac0, ar1, ac1 = map(Fraction, first)
    br0, bc0, br1, bc1 = map(Fraction, second)
    adr, adc = ar1 - ar0, ac1 - ac0
    bdr, bdc = br1 - br0, bc1 - bc0
    denominator = adr * bdc - adc * bdr
    first_length = math.hypot(float(adr), float(adc))
    second_length = math.hypot(float(bdr), float(bdc))
    return (first_length == 0.0 or second_length == 0.0 or
            abs(float(denominator)) <= 1e-12 * first_length * second_length)


def _within_segment(parameter):
    return -PARAMETER_TOLERANCE <= parameter <= 1 + PARAMETER_TOLERANCE


def test_intersection_lines_builds_the_point_from_local_coordinates():
    """絶対座標の積で辺から外れた内部交点。/ Absolute products moved this hit off-edge."""
    edge = (40000.0, 60000.0, 40000.001, 60000.0)
    theta = 0.1
    direction = np.array([math.cos(theta), math.sin(theta)])
    midpoint = np.array([40000.0005, 60000.0])
    line = tuple(float(value) for value in (*(midpoint - 5.0 * direction),
                                             *(midpoint + 5.0 * direction)))
    exact = _exact_parameters(edge, line)
    assert exact is not None
    expected = np.array([float(value) for value in exact[2]])

    np.testing.assert_allclose(tools_geom.intersection_lines(edge, line), expected,
                               rtol=0.0, atol=1e-10)


@pytest.mark.parametrize("theta", [1e-2, 1e-3, 1e-4, 1e-5])
def test_intersection_lines_builds_from_the_nearer_start_in_either_order(theta):
    """遠い第1始点を避ける。/ Build from the nearer start in either argument order."""
    short = (0.0, 0.0, 1e-3, 0.0)
    far = 1e6
    direction = np.array([math.cos(theta), math.sin(theta)])
    long_line = (0.5e-3 - far * direction[0], -far * direction[1],
                 0.5e-3 + 1e-3 * direction[0], 1e-3 * direction[1])
    exact = _exact_parameters(short, long_line)
    assert exact is not None
    expected = np.array([float(value) for value in exact[2]])

    first = tools_geom.intersection_lines(long_line, short)
    second = tools_geom.intersection_lines(short, long_line)
    np.testing.assert_array_equal(first, second)
    assert np.linalg.norm(first - expected) / 1e-3 < 1e-6


@pytest.mark.parametrize("operator", [
    tools_geom.intersection_segment_line,
    tools_geom.intersection_segments,
])
def test_segment_operators_reject_a_crisp_outside_hit(operator):
    """許容の 110 倍外を拒む。/ Reject a hit 110 times beyond the 1e-9 tolerance."""
    edge = (-22822.492132779284, -54976.48949352183,
            -22822.491752052105, -54976.48978713041)
    line = (-22821.78067481583, -54978.35911031388,
            -22823.202829288293, -54974.620463947016)
    exact = _exact_parameters(edge, line)
    assert exact is not None and exact[0] - 1 > 100 * PARAMETER_TOLERANCE

    assert operator(edge, line) is None


@pytest.mark.parametrize("operator", [
    tools_geom.intersection_segment_line,
    tools_geom.intersection_segments,
])
def test_segment_operators_keep_a_crisp_inside_hit(operator):
    """内側 1.39e-7 の交点を保つ。/ Keep a hit inside by 1.39e-7 edge lengths."""
    edge = (41293.48903019315, 10731.2700044123,
            41293.48970936264, 10731.270243786212)
    line = (41293.52791019378, 10729.270608645336,
            41293.45150853132, 10733.269878927022)
    exact = _exact_parameters(edge, line)
    assert exact is not None and exact[0] < 1 - 100 * PARAMETER_TOLERANCE
    expected = np.array([float(value) for value in exact[2]])

    np.testing.assert_allclose(operator(edge, line), expected, rtol=0.0, atol=1e-10)


@pytest.mark.parametrize("half_span", [1.0, 1e2, 1e4, 1e5, 5e5])
@pytest.mark.parametrize("operator", [
    tools_geom.intersection_segment_line,
    tools_geom.intersection_segments,
])
def test_control_segment_membership_does_not_depend_on_line_point_spacing(operator, half_span):
    """対照: 直線の点間隔に依らない。/ Control: reject the same miss at every span."""
    edge = (0.0, 0.0, 1e-3, 0.0)
    direction = np.array([0.6, 0.8])
    outside = np.array([1e-3 * (1.0 + 1e-6), 0.0])
    line = tuple(float(value) for value in (*(outside - half_span * direction),
                                             *(outside + half_span * direction)))
    exact = _exact_parameters(edge, line)
    assert exact is not None and exact[0] > 1 + 100 * PARAMETER_TOLERANCE

    assert operator(edge, line) is None


@pytest.mark.parametrize("operator", [
    tools_geom.intersection_segment_line,
    tools_geom.intersection_segments,
])
def test_control_segment_operators_keep_an_exact_endpoint(operator):
    """対照: 端点を含む。/ Control: keep the inclusive endpoint contract."""
    edge = (0.0, 0.0, 1e-3, 0.0)
    line = (1e-3, -5e5, 1e-3, 5e5)
    np.testing.assert_array_equal(operator(edge, line), [1e-3, 0.0])


@pytest.mark.parametrize("operator", [
    tools_geom.intersection_segment_line,
    tools_geom.intersection_segments,
])
def test_segment_operators_keep_a_far_represented_exact_endpoint(operator):
    """R5: 遠い始点の直線でも厳密な端点を保つ。/ R5: keep the exact endpoint."""
    segment = (-0.0005261794765201167, -0.42369068977962665,
               -0.0005260909959817072, -0.42369072089997056)
    line = (65290.119271932286, -55158.75022059484,
            -0.0005260909959817072, -0.42369072089997056)
    expected = np.array(segment[2:])
    np.testing.assert_array_equal(operator(segment, line), expected)


@pytest.mark.parametrize("operator", [
    tools_geom.intersection_segment_line,
    tools_geom.intersection_segments,
])
def test_segment_operators_reject_far_represented_r6_outside_hit(operator):
    """R6: 厳密に t=1.0256 の交点を返さない。/ R6: reject the exact t=1.0256 hit."""
    segment = (-918.4016690344174, 443.74507754999973,
               -918.4016690627706, 443.74507755353244)
    line = (206737.13880372522, -25249.614310776124,
            -918.4016690650897, 443.74507755382)
    exact = _exact_parameters(segment, line)
    assert exact is not None and exact[0] > 1 + 100 * PARAMETER_TOLERANCE
    assert float(exact[0]) == pytest.approx(1.025553362934508)
    assert operator(segment, line) is None


def test_v122_supported_ordinary_intersection_uses_still_work():
    """1.2.2 の通常入力を保つ。/ Keep ordinary public calls exercised by FullSeYe 1.2.2."""
    vertical = (0.0, 3.0, 4.0, 3.0)
    horizontal = (2.0, 0.0, 2.0, 6.0)
    np.testing.assert_array_equal(tools_geom.intersection_lines(vertical, horizontal),
                                  [2.0, 3.0])
    np.testing.assert_array_equal(tools_geom.intersection_segment_line(vertical, horizontal),
                                  [2.0, 3.0])
    np.testing.assert_array_equal(tools_geom.intersection_segments(vertical, horizontal),
                                  [2.0, 3.0])


@pytest.mark.parametrize("bad", [float("inf"), float("-inf"), float("nan")])
@pytest.mark.parametrize("operator", [
    tools_geom.intersection_lines,
    tools_geom.intersection_segment_line,
    tools_geom.intersection_segments,
])
def test_intersection_operators_fail_soft_for_nonfinite_coordinates(operator, bad):
    """非有限座標は例外でなく None。/ Non-finite coordinates fail soft to ``None``."""
    first = (0.0, 0.0, bad, 0.0)
    second = (0.0, 1.0, 1.0, 0.0)
    assert operator(first, second) is None


@pytest.mark.parametrize("operator", [
    tools_geom.intersection_lines,
    tools_geom.intersection_segment_line,
    tools_geom.intersection_segments,
])
def test_intersection_operators_fail_soft_when_finite_products_overflow(operator):
    """有限な巨大座標も例外でなく None。/ Huge finite coordinates fail soft to ``None``."""
    first = (0.0, 0.0, 1e300, 1e300)
    second = (0.0, 1e300, 1e300, 0.0)
    assert operator(first, second) is None


@pytest.mark.parametrize("operator", [
    tools_geom.intersection_lines,
    tools_geom.intersection_segment_line,
    tools_geom.intersection_segments,
])
def test_intersection_operators_preserve_python_integers_beyond_float_precision(operator):
    """2^53 超の整数差を保つ。/ Preserve integer differences beyond float precision."""
    first = (10**20, 0, 10**20 + 4, 4)
    second = (10**20, 4, 10**20 + 4, 0)
    np.testing.assert_array_equal(operator(first, second), [1e20, 2.0])


def test_geometry2d_distance_pl_uses_a_local_residual():
    """大きな座標でも端点距離は 0。/ An endpoint stays on-line at a large offset."""
    start = (47251.785744923516, 94491.46951508994)
    end = (47251.78556658168, 94491.46942267226)
    assert geometry2d.distance_pl(*start, *start, *end) == 0.0
    assert geometry2d.distance_pl(*end, *start, *end) == 0.0


def test_geometry2d_distance_sl_detects_an_endpoint_touch():
    """線分の端点接触は距離 0。/ A segment touching a line at an endpoint has zero distance."""
    line_start = (47251.785744923516, 94491.46951508994)
    line_end = (47251.78556658168, 94491.46942267226)
    segment_end = (47251.7858173277, 94491.46937536889)
    assert geometry2d.distance_sl(*line_start, *segment_end,
                                  *line_start, *line_end) == 0.0


def test_geometry2d_distance_lc_detects_a_contour_endpoint_touch():
    """輪郭の端点接触は距離 0。/ A contour touching a line at an endpoint has zero distance."""
    line_start = (47251.785744923516, 94491.46951508994)
    line_end = (47251.78556658168, 94491.46942267226)
    contour_end = (47251.7858173277, 94491.46937536889)
    assert geometry2d.distance_lc(*line_start, *line_end,
                                  [line_start, contour_end]) == 0.0


def test_v122_supported_ordinary_distance_uses_still_work():
    """1.2.2 の通常距離入力を保つ。/ Keep ordinary FullSeYe 1.2.2 distance calls."""
    assert geometry2d.distance_pl(0.3, 2.0, 0.0, 0.0, 1.0, 0.0) == pytest.approx(2.0)
    assert geometry2d.distance_sl(0.0, 2.0, 1.0, 2.0,
                                  0.0, 0.0, 1.0, 0.0) == pytest.approx(2.0)
    assert geometry2d.distance_lc(0.0, 0.0, 1.0, 0.0,
                                  [(0.0, 2.0), (1.0, 2.0)]) == pytest.approx(2.0)


def _sweep_cases(seed=20261214, count=6000):
    """指定範囲を掃引する。/ Cover the coordinate, length, span and crossing ranges."""
    rng = np.random.default_rng(seed)
    modes = ("endpoint", "near_out", "near_in", "interior", "near_parallel", "parallel")
    for index in range(count):
        mode = modes[index % len(modes)]
        offset = (np.zeros(2) if index % 10 == 0 else
                  rng.uniform(-1e5, 1e5, size=2))
        edge_length = 10.0 ** rng.uniform(-4.0, 3.0)
        edge_angle = rng.uniform(-math.pi, math.pi)
        edge_direction = np.array([math.cos(edge_angle), math.sin(edge_angle)])
        start = offset
        end = start + edge_length * edge_direction

        if mode == "endpoint":
            target_t = float(rng.integers(2))
        elif mode == "near_out":
            delta = 10.0 ** rng.uniform(-7.0, -3.0)
            target_t = -delta if rng.integers(2) == 0 else 1.0 + delta
        elif mode == "near_in":
            delta = 10.0 ** rng.uniform(-7.0, -3.0)
            target_t = delta if rng.integers(2) == 0 else 1.0 - delta
        else:
            target_t = rng.uniform(0.05, 0.95)

        if mode == "parallel":
            crossing_angle = rng.choice((-1.0, 1.0)) * 10.0 ** rng.uniform(-15.0, -13.0)
        elif mode == "near_parallel":
            crossing_angle = rng.choice((-1.0, 1.0)) * 10.0 ** rng.uniform(-11.0, -5.0)
        else:
            crossing_angle = rng.uniform(0.2, math.pi - 0.2)
        line_angle = edge_angle + crossing_angle
        line_direction = np.array([math.cos(line_angle), math.sin(line_angle)])
        half_span = 10.0 ** rng.uniform(0.0, math.log10(5e5))
        target = start + target_t * (end - start)
        line_start = target - half_span * line_direction
        line_end = target + half_span * line_direction
        edge = tuple(float(value) for value in (*start, *end))
        line = tuple(float(value) for value in (*line_start, *line_end))
        yield mode, edge_length, edge, line


def _fraction_sweep_results(module=tools_geom):
    """厳密真値との誤りを数える。/ Count exact-truth errors in the seeded sweep."""
    errors = Counter()
    crisp_errors = Counter()
    cases = Counter()
    for mode, edge_length, edge, line in _sweep_cases():
        errors_before = errors.copy()
        exact = _exact_parameters(edge, line)
        parallel = _contract_parallel(edge, line)
        cases[mode] += 1

        line_hit = module.intersection_lines(edge, line)
        if exact is None or parallel:
            if line_hit is not None:
                errors[("intersection_lines", mode, "unexpected_hit")] += 1
            continue
        first_t, second_t, exact_point = exact
        expected = np.array([float(value) for value in exact_point])
        if line_hit is None:
            errors[("intersection_lines", mode, "lost_hit")] += 1
        elif mode not in ("near_parallel", "parallel"):
            position_error = float(np.linalg.norm(line_hit - expected))
            if position_error > POSITION_TOLERANCE * edge_length:
                errors[("intersection_lines", mode, "position")] += 1

        expected_segment_line = _within_segment(first_t)
        segment_line_hit = module.intersection_segment_line(edge, line)
        if (segment_line_hit is not None) != expected_segment_line:
            kind = "false_hit" if segment_line_hit is not None else "lost_hit"
            errors[("intersection_segment_line", mode, kind)] += 1
        elif segment_line_hit is not None and mode not in ("near_parallel", "parallel"):
            position_error = float(np.linalg.norm(segment_line_hit - expected))
            if position_error > POSITION_TOLERANCE * edge_length:
                errors[("intersection_segment_line", mode, "position")] += 1

        expected_segments = expected_segment_line and _within_segment(second_t)
        segments_hit = module.intersection_segments(edge, line)
        if (segments_hit is not None) != expected_segments:
            kind = "false_hit" if segments_hit is not None else "lost_hit"
            errors[("intersection_segments", mode, kind)] += 1
        elif segments_hit is not None and mode not in ("near_parallel", "parallel"):
            position_error = float(np.linalg.norm(segments_hit - expected))
            if position_error > POSITION_TOLERANCE * edge_length:
                errors[("intersection_segments", mode, "position")] += 1

        if mode in ("near_out", "near_in", "interior"):
            crisp_errors.update(errors - errors_before)
    return cases, errors, crisp_errors


def test_fraction_sweep_has_no_crisp_count_or_position_errors():
    """6,000 件を厳密真値で検査する。/ Check 6,000 full-range cases against exact truth."""
    cases, errors, crisp_errors = _fraction_sweep_results()
    assert cases == Counter({mode: 1000 for mode in (
        "endpoint", "near_out", "near_in", "interior", "near_parallel", "parallel")})
    assert crisp_errors == Counter()
    assert not any(key[0] == "intersection_lines" for key in errors)
