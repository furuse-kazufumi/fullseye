"""Regression tests for the CX1 contours and 2-D geometry fixes."""
from __future__ import annotations

import math
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import contours_xld as cx  # noqa: E402
import contours_xld2 as cx2  # noqa: E402
import geometry2d as g2  # noqa: E402
import segcontour as sc  # noqa: E402


def _reference_point_segment_distance(point, start, end):
    delta = end - start
    denominator = float(np.dot(delta, delta))
    if denominator == 0.0:
        return float(np.linalg.norm(point - start))
    fraction = np.clip(np.dot(point - start, delta) / denominator, 0.0, 1.0)
    return float(np.linalg.norm(point - (start + fraction * delta)))


def _reference_distance_ss(first_start, first_end, second_start, second_end):
    def orient(a, b, c):
        ab, ac = b - a, c - a
        return float(ab[0] * ac[1] - ab[1] * ac[0])

    def on_segment(a, b, p):
        return (min(a[0], b[0]) <= p[0] <= max(a[0], b[0]) and
                min(a[1], b[1]) <= p[1] <= max(a[1], b[1]))

    first_turns = (orient(first_start, first_end, second_start),
                   orient(first_start, first_end, second_end))
    second_turns = (orient(second_start, second_end, first_start),
                    orient(second_start, second_end, first_end))
    intersects = ((first_turns[0] == 0.0 and on_segment(first_start, first_end, second_start)) or
                  (first_turns[1] == 0.0 and on_segment(first_start, first_end, second_end)) or
                  (second_turns[0] == 0.0 and on_segment(second_start, second_end, first_start)) or
                  (second_turns[1] == 0.0 and on_segment(second_start, second_end, first_end)) or
                  (first_turns[0] * first_turns[1] < 0.0 and
                   second_turns[0] * second_turns[1] < 0.0))
    if intersects:
        return 0.0
    return min(_reference_point_segment_distance(first_start, second_start, second_end),
               _reference_point_segment_distance(first_end, second_start, second_end),
               _reference_point_segment_distance(second_start, first_start, first_end),
               _reference_point_segment_distance(second_end, first_start, first_end))


def test_distance_ss_crossings_and_legacy_non_crossing_values():
    for scale in (1.0, 100.0, 1e-6, 1e6):
        assert g2.distance_ss(0, 0, 10 * scale, 10 * scale,
                              0, 10 * scale, 10 * scale, 0) == 0.0
    assert g2.distance_ss(0, 0, 0, 10, -5, 3.3, 5, 3.3) == pytest.approx(0.0)
    assert g2.distance_ss(0, 0, 0, 10, 5, 1, 5, 9) == pytest.approx(5.0)
    assert g2.distance_ss(0, 0, 0, 10, 20, 20, 30, 30) == pytest.approx(math.sqrt(500))
    assert g2.distance_ss(0, 0, 0, 10, -1, 0, -1, 10) == pytest.approx(1.0)
    assert g2.distance_ss(0, 0, 0, 0, -1, 0, 1, 0) == pytest.approx(0.0)
    assert g2.distance_ss(0, 0, 0, 1, np.nan, 0, 1, 0) != g2.distance_ss(0, 0, 0, 1, np.nan, 0, 1, 0)
    assert g2.distance_ss(0, 0, 0, 10, 0, 4, 0, 6) == 0.0  # collinear overlap
    assert g2.distance_ss(0, 0, 10, 0, 5, 0, 5, 3) == 0.0  # T contact

    rng = np.random.default_rng(20261206)
    for _ in range(64):
        first = rng.uniform(-20.0, 20.0, size=(2, 2))
        second = rng.uniform(-20.0, 20.0, size=(2, 2))
        expected = _reference_distance_ss(first[0], first[1], second[0], second[1])
        actual = g2.distance_ss(*first[0], *first[1], *second[0], *second[1])
        swapped = g2.distance_ss(*second[0], *second[1], *first[0], *first[1])
        assert actual == pytest.approx(expected, rel=1e-13, abs=1e-13)
        assert swapped == pytest.approx(actual, rel=0, abs=1e-13)


def test_distance_sl_crossings_and_legacy_contract():
    assert g2.distance_sl(0, 0, 10, 0, 5, -1, 5, 1) == 0.0
    assert g2.distance_sl(0, 0, 10, 0, -1, 5, 1, 5) == pytest.approx(5.0)
    assert g2.distance_sl(0, 0, 10, 0, 0, 1e-6, 0, 2e-6) == 0.0
    assert g2.distance_sl(0, 0, 10, 0, 0, 1e6, 0, 2e6) == 0.0
    assert g2.distance_sl(0, 0, 10, 0, -1, 0, 1, 0) == 0.0
    assert g2.distance_sl(0, 2, 0, 3, -1, 0, 1, 0) == pytest.approx(2.0)
    assert g2.distance_sl(0, 0, 0, 0, -1, 0, 1, 0) == pytest.approx(0.0)
    assert math.isnan(g2.distance_sl(np.nan, 0, 1, 0, -1, 0, 1, 0))
    assert g2.distance_sl(0, 1e-200, 1, 1e-200,
                          1e-200, 0, 2e-200, 0) == pytest.approx(1e-200, rel=0, abs=0)
    assert g2.distance_sl(0, 2e-200, 1, 2e-200,
                          1e-200, 0, 2e-200, 0) == pytest.approx(2e-200, rel=0, abs=0)
    with pytest.raises(ValueError, match="coincide"):
        g2.distance_sl(0, 0, 1, 0, 2, 2, 2, 2)


def test_distance_lc_detects_edges_and_preserves_point_distance_behavior():
    crossing = {"cs": [np.array([[0.0, 0.0], [10.0, 0.0]])]}
    assert g2.distance_lc(5, -1, 5, 1, crossing) == 0.0
    assert g2.distance_lc(-1, 0, 1, 0, crossing) == 0.0
    separated = {"cs": [np.array([[0.0, 0.0], [10.0, 0.0]])]}
    assert g2.distance_lc(-2, 0, -2, 1, separated) == pytest.approx(2.0)
    assert g2.distance_lc(2, 0, 2, 1, np.array([[0.0, 0.0]])) == pytest.approx(2.0)
    fragments = np.array([[[0.0, 0.0], [0.0, 4.0]],
                          [[10.0, 4.0], [10.0, 0.0]]])
    assert g2.distance_lc(5, 0, 5, 1, fragments) == pytest.approx(5.0)
    assert g2.distance_lc(0, 0, 1, 0, {"cs": []}) == math.inf     # 0.0 until 1.3.4, which reads as contact
    assert math.isnan(g2.distance_lc(0, 0, 1, 0, {"cs": [np.array([[np.nan, 0]])]}))
    assert math.isnan(g2.distance_lc(np.nan, 0, 1, 0, np.array([[0.0, 0.0]])))
    with pytest.raises(ValueError, match="coincide"):
        g2.distance_lc(0, 0, 0, 0, np.array([[2.0, 2.0]]))
    with pytest.raises(ValueError, match="shape"):
        g2.distance_lc(0, 0, 1, 0, np.array([0.0, 0.0, 1.0, 1.0]))


def test_xld_point_has_no_scale_dependent_denominator_floor():
    tiny = {"cs": [np.array([[0.0, 0.0], [0.0, 1e-12],
                            [1e-12, 1e-12], [1e-12, 0.0], [0.0, 0.0]])]}
    assert cx.test_xld_point(tiny, -1.3e-13, 8.2e-13) == [False]
    square = {"cs": [np.array([[0.0, 0.0], [0.0, 10.0],
                              [10.0, 10.0], [10.0, 0.0], [0.0, 0.0]])]}
    assert cx.test_xld_point(square, 5.0, 5.0) == [True]
    assert cx.test_xld_point(square, -1.0, 5.0) == [False]
    assert cx.test_xld_point({"cs": [np.array([[0.0, 0.0], [1.0, 1.0]])]}, 0.5, 0.5) == [False]
    assert cx.test_xld_point(cx.gen_rectangle2_contour_xld(0, 64, 2 * np.pi, 0.75, 40),
                             41, 64.75) == [False]
    assert cx.test_xld_point(cx.gen_rectangle2_contour_xld(6000, 6000, -np.pi, 3000, 2000),
                             0, 3000) == [False]
    assert cx.test_xld_point(cx.gen_rectangle2_contour_xld(700, 5000, np.pi / 2, 100, 100),
                             800.5, 5000.0) == [False]


def _polyline_length(points):
    return float(np.linalg.norm(np.diff(points, axis=0), axis=1).sum())


@pytest.mark.parametrize("op", [
    cx2.union_collinear_contours_xld,
    cx2.union_collinear_contours_ext_xld,
    cx2.union_straight_contours_xld,
    cx2.union_cotangential_contours_xld,
])
def test_collinear_union_uses_the_nearest_endpoint_orientation(op):
    a = np.array([[5.0, 1.0], [5.0, 3.0]])
    b = np.array([[5.0, 5.0], [5.0, 7.0]])
    variants = ((a, b), (a, b[::-1]), (a[::-1], b), (b, a), (b[::-1], a[::-1]))
    for first, second in variants:
        result = op({"shape": (16, 16), "cs": [first, second]}, max_dist=3.1, max_angle=0.01)
        assert len(result["cs"]) == 1
        assert _polyline_length(result["cs"][0]) == pytest.approx(6.0)

    separated = op({"shape": (16, 16), "cs": [a, np.array([[5.0, 8.0], [5.0, 9.0]])]},
                   max_dist=0.5, max_angle=0.01)
    assert len(separated["cs"]) == 2

    chain = [np.array([[5.0, 1.0], [5.0, 19.0]]),
             np.array([[5.0, 21.0], [5.0, 39.0]]),
             np.array([[5.0, 41.0], [5.0, 59.0]])]
    chain_result = op({"shape": (16, 64), "cs": chain}, max_dist=3.1, max_angle=0.01)
    assert len(chain_result["cs"]) == 1
    assert _polyline_length(chain_result["cs"][0]) == pytest.approx(58.0)


def test_collinear_union_uses_the_requested_tie_order():
    result = cx2.union_collinear_contours_xld(
        {"shape": (16, 16), "cs": [np.array([[0.0, 0.0], [0.0, 4.0]]),
                                     np.array([[0.0, 1.0], [0.0, 3.0]])]},
        max_dist=3.0, max_angle=0.01)
    np.testing.assert_array_equal(result["cs"][0],
                                  np.array([[0.0, 0.0], [0.0, 1.0], [0.0, 3.0], [0.0, 4.0]]))


def test_collinear_union_handles_all_tilted_orders_and_fifteen_fragments():
    direction = np.array([1.0, 0.35])
    axis = direction / np.linalg.norm(direction)
    starts = np.arange(0.0, 60.0, 20.0)
    fragments = [np.vstack([np.array([12.0, 7.0]) + axis * start,
                            np.array([12.0, 7.0]) + axis * (start + 18.0)])
                 for start in starts]
    expected_length = 58.0
    from itertools import permutations, product
    for order in permutations(range(3)):
        for reverse in product((False, True), repeat=3):
            parts = [fragments[index][::-1] if reverse[index] else fragments[index]
                     for index in order]
            result = cx2.union_collinear_contours_xld(
                {"shape": (64, 64), "cs": parts}, max_dist=2.1, max_angle=0.01)
            assert len(result["cs"]) == 1
            points = result["cs"][0]
            assert _polyline_length(points) == pytest.approx(expected_length)
            projection_delta = np.diff(points @ axis)
            assert projection_delta.size
            assert (np.all(projection_delta >= -1e-12) or
                    np.all(projection_delta <= 1e-12))

    rng = np.random.default_rng(1206)
    short = [np.vstack([np.array([2.0, 3.0]) + axis * start,
                        np.array([2.0, 3.0]) + axis * (start + 3.0)])
             for start in np.arange(0.0, 60.0, 4.0)]
    rng.shuffle(short)
    result = cx2.union_collinear_contours_xld(
        {"shape": (64, 64), "cs": short}, max_dist=1.1, max_angle=0.01)
    assert len(result["cs"]) == 1
    projection_delta = np.diff(result["cs"][0] @ axis)
    assert projection_delta.size
    assert (np.all(projection_delta >= -1e-12) or
            np.all(projection_delta <= 1e-12))


def test_cocircular_union_is_orientation_and_order_independent():
    def arc(start, stop):
        t = np.linspace(start, stop, 20)
        return np.column_stack([50.0 + 20.0 * np.sin(t), 50.0 + 20.0 * np.cos(t)])

    first, second = arc(0.0, 1.0), arc(1.2, 2.2)
    lengths = []
    for reverse_first in (False, True):
        for reverse_second in (False, True):
            for swap in (False, True):
                parts = [first[::-1] if reverse_first else first,
                         second[::-1] if reverse_second else second]
                if swap:
                    parts.reverse()
                result = cx2.union_cocircular_contours_xld(
                    {"shape": (100, 100), "cs": parts}, max_radius_diff=1)
                assert len(result["cs"]) == 1
                lengths.append(_polyline_length(result["cs"][0]))
    assert lengths == pytest.approx([43.98872002056135] * 8)

    crossing_first, crossing_second = arc(2.6, 3.4), arc(3.6, 4.4)
    crossing_lengths = []
    for reverse_first in (False, True):
        for reverse_second in (False, True):
            for swap in (False, True):
                parts = [crossing_first[::-1] if reverse_first else crossing_first,
                         crossing_second[::-1] if reverse_second else crossing_second]
                if swap:
                    parts.reverse()
                result = cx2.union_cocircular_contours_xld(
                    {"shape": (100, 100), "cs": parts}, max_radius_diff=1)
                assert len(result["cs"]) == 1
                crossing_lengths.append(_polyline_length(result["cs"][0]))
    assert crossing_lengths == pytest.approx([35.99097291400859] * 8)

    overlap = cx2.union_cocircular_contours_xld(
        {"shape": (100, 100), "cs": [arc(0.0, 1.0), arc(0.5, 1.5)]},
        max_radius_diff=1)
    assert len(overlap["cs"]) == 1
    assert _polyline_length(overlap["cs"][0]) <= 49.9


def test_cocircular_union_handles_three_arcs_full_circle_and_opposite_side():
    def arc(start, stop, n=20):
        t = np.linspace(start, stop, n)
        return np.column_stack([50.0 + 20.0 * np.sin(t), 50.0 + 20.0 * np.cos(t)])

    arcs = [arc(0.0, 0.8), arc(1.0, 1.8), arc(2.0, 2.8)]
    expected_length = 55.98312770394944
    from itertools import permutations, product
    orders = list(permutations(range(3)))
    reversals = list(product((False, True), repeat=3))
    assert orders
    assert reversals
    for order in orders:
        for reverse in reversals:
            parts = [arcs[index][::-1] if reverse[index] else arcs[index]
                     for index in order]
            result = cx2.union_cocircular_contours_xld(
                {"shape": (100, 100), "cs": parts}, max_radius_diff=1)
            assert len(result["cs"]) == 1
            assert _polyline_length(result["cs"][0]) == pytest.approx(expected_length)

    full = arc(-np.pi, np.pi, n=80)
    opposite = arc(0.2 + np.pi, 0.7 + np.pi)
    result = cx2.union_cocircular_contours_xld(
        {"shape": (100, 100), "cs": [full, opposite]}, max_radius_diff=1)
    assert len(result["cs"]) == 1
    assert len(result["cs"][0]) == len(full) + len(opposite)


def _legacy_curvature_observables(phi, t_end, dt):
    p = phi.copy()
    n = math.ceil(t_end / dt)
    times = [0.0]
    areas = [sc._area_from_phi(p)]
    for step in range(n):
        q = np.pad(p, 1, mode="edge")
        px = 0.5 * (q[1:-1, 2:] - q[1:-1, :-2])
        py = 0.5 * (q[2:, 1:-1] - q[:-2, 1:-1])
        pxx = q[1:-1, 2:] - 2 * p + q[1:-1, :-2]
        pyy = q[2:, 1:-1] - 2 * p + q[:-2, 1:-1]
        pxy = 0.25 * (q[2:, 2:] - q[2:, :-2] - q[:-2, 2:] + q[:-2, :-2])
        numerator = pxx * py * py - 2 * px * py * pxy + pyy * px * px
        p = p + dt * numerator / (px * px + py * py + 1e-8)
        times.append((step + 1) * dt)
        areas.append(sc._area_from_phi(p))
    return np.array(times), np.array(areas), p < 0


def test_curvature_flow_divisible_steps_match_the_1_2_2_observables():
    yy, xx = np.mgrid[:32, :32]
    phi = np.hypot(yy - 16.0, xx - 16.0) - 8.0
    for t_end in (50.0, 300.0, 150.0, 20.0, 10.0):
        result = sc.curvature_flow(phi, t_end=t_end, dt=0.2)
        expected_times, expected_areas, expected_mask = _legacy_curvature_observables(phi, t_end, 0.2)
        assert np.array_equal(result["times"], expected_times)
        assert np.array_equal(result["areas"], expected_areas)
        assert np.array_equal(result["mask"], expected_mask)


def test_curvature_flow_stops_at_t_end_without_changing_divisible_steps():
    yy, xx = np.mgrid[:32, :32]
    phi = np.hypot(yy - 16.0, xx - 16.0) - 8.0
    for t_end, dt in ((0.3, 0.2), (1.05, 0.15), (0.07, 0.01), (1.11, 0.01)):
        result = sc.curvature_flow(phi, t_end=t_end, dt=dt)
        times = result["times"]
        assert times.size
        assert times[-1] == t_end
        assert np.all(np.diff(times) <= dt)
        assert result["n_steps"] == math.ceil(t_end / dt)
    divisible = sc.curvature_flow(phi, t_end=0.4, dt=0.2)
    assert np.array_equal(divisible["times"], np.array([0.0, 0.2, 0.4]))
    short = sc.curvature_flow(phi, t_end=0.1, dt=0.2)
    assert short["n_steps"] == 1
    assert math.isfinite(short["area_rate"])
    with pytest.raises(ValueError):
        sc.curvature_flow(phi, t_end=0.0, dt=0.2)
    with pytest.raises(ValueError):
        sc.curvature_flow(phi, t_end=0.2, dt=0.3)
