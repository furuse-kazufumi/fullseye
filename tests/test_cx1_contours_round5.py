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


def test_distance_sl_crossings_and_legacy_contract():
    assert g2.distance_sl(0, 0, 10, 0, 5, -1, 5, 1) == 0.0
    assert g2.distance_sl(0, 0, 10, 0, -1, 5, 1, 5) == pytest.approx(5.0)
    assert g2.distance_sl(0, 0, 10, 0, 0, 1e-6, 0, 2e-6) == 0.0
    assert g2.distance_sl(0, 0, 10, 0, 0, 1e6, 0, 2e6) == 0.0
    assert g2.distance_sl(0, 0, 10, 0, -1, 0, 1, 0) == 0.0
    assert g2.distance_sl(0, 2, 0, 3, -1, 0, 1, 0) == pytest.approx(2.0)
    assert g2.distance_sl(0, 0, 0, 0, -1, 0, 1, 0) == pytest.approx(0.0)
    assert math.isnan(g2.distance_sl(np.nan, 0, 1, 0, -1, 0, 1, 0))
    with pytest.raises(ValueError, match="coincide"):
        g2.distance_sl(0, 0, 1, 0, 2, 2, 2, 2)


def test_distance_lc_detects_edges_and_preserves_point_distance_behavior():
    crossing = {"cs": [np.array([[0.0, 0.0], [10.0, 0.0]])]}
    assert g2.distance_lc(5, -1, 5, 1, crossing) == 0.0
    assert g2.distance_lc(-1, 0, 1, 0, crossing) == 0.0
    separated = {"cs": [np.array([[0.0, 0.0], [10.0, 0.0]])]}
    assert g2.distance_lc(-2, 0, -2, 1, separated) == pytest.approx(2.0)
    assert g2.distance_lc(2, 0, 2, 1, np.array([[0.0, 0.0]])) == pytest.approx(2.0)
    assert g2.distance_lc(0, 0, 1, 0, {"cs": []}) == 0.0
    assert math.isnan(g2.distance_lc(0, 0, 1, 0, {"cs": [np.array([[np.nan, 0]])]}))


def test_xld_point_has_no_scale_dependent_denominator_floor():
    tiny = {"cs": [np.array([[0.0, 0.0], [0.0, 1e-12],
                            [1e-12, 1e-12], [1e-12, 0.0], [0.0, 0.0]])]}
    assert cx.test_xld_point(tiny, -1.3e-13, 8.2e-13) == [False]
    square = {"cs": [np.array([[0.0, 0.0], [0.0, 10.0],
                              [10.0, 10.0], [10.0, 0.0], [0.0, 0.0]])]}
    assert cx.test_xld_point(square, 5.0, 5.0) == [True]
    assert cx.test_xld_point(square, -1.0, 5.0) == [False]
    assert cx.test_xld_point({"cs": [np.array([[0.0, 0.0], [1.0, 1.0]])]}, 0.5, 0.5) == [False]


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


def test_cocircular_union_is_orientation_and_order_independent():
    def arc(start, stop):
        t = np.linspace(start, stop, 20)
        return np.column_stack([50.0 + 20.0 * np.sin(t), 50.0 + 20.0 * np.cos(t)])

    first, second = arc(0.0, 1.0), arc(1.2, 2.2)
    lengths = []
    for parts in ([first, second], [first, second[::-1]], [second, first]):
        result = cx2.union_cocircular_contours_xld({"shape": (100, 100), "cs": parts}, max_radius_diff=1)
        assert len(result["cs"]) == 1
        lengths.append(_polyline_length(result["cs"][0]))
    assert lengths == pytest.approx([43.98872002056135] * 3)


def test_curvature_flow_stops_at_t_end_without_changing_divisible_steps():
    yy, xx = np.mgrid[:32, :32]
    phi = np.hypot(yy - 16.0, xx - 16.0) - 8.0
    for t_end, dt in ((0.3, 0.2), (1.05, 0.15), (0.07, 0.01), (1.11, 0.01)):
        result = sc.curvature_flow(phi, t_end=t_end, dt=dt)
        times = result["times"]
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
