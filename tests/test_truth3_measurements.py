# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Release measurement regressions. / リリースの計測回帰検査。"""

import math
import warnings

import numpy as np
import pytest
from scipy import stats

import fullseye as fs
from backend_safe import FullseyeFallbackWarning, events_since, mark
from converge import mc_sequential_mean
from match3d import distance_line_line
from pod import pod_ahat_fit, pod_decision_tradeoff


def test_sampled_ellipse_retains_the_measured_angle():
    from backends_auto import _region_props

    row, col = np.ogrid[:39, :63]
    y, x = row - 19.35511771582455, col - 30.724634316028457
    angle = 1.0963352203508316
    mask = ((math.cos(angle) * x - math.sin(angle) * y) / 7.6273462015405835) ** 2 + (
        (math.sin(angle) * x + math.cos(angle) * y) / 7.4051904869326055) ** 2 <= 1
    expected = _region_props(mask).orientation + math.pi / 2
    assert math.degrees(expected) == pytest.approx(62.8, abs=0.05)
    with pytest.warns(FullseyeFallbackWarning, match="Returned the measured angle"):
        measured = fs.apply(mask.astype(float), "orientation_region", on_error="raise")
    with pytest.warns(FullseyeFallbackWarning, match="Returned the measured angle"):
        axes = fs.apply(mask.astype(float), "elliptic_axis", on_error="raise")
    assert measured == pytest.approx(expected / math.pi, rel=2.3e-10)
    assert axes[2] == pytest.approx(expected, rel=2.3e-10)


@pytest.mark.parametrize("shape", ["tiny disc", "equilateral triangle"])
def test_sampled_isotropic_shapes_warn(shape):
    row, col = np.ogrid[:39, :63]
    if shape == "tiny disc":
        mask = np.hypot(row - 19.883624927412626, col - 30.49268138557853) <= 0.6921567896808518
    else:
        mask = np.logical_and.reduce([
            (col - 30.26446456547463) * np.cos(t) + (row - 19.52392677532833) * np.sin(t)
            <= 6.251398321740607 / 2 for t in 0.6616850689660683 + np.arange(3) * 2 * np.pi / 3
        ])
    image = mask.astype(float)
    contour = fs.apply(image, "gen_contour_region_xld", on_error="raise")
    start = mark()
    fs.apply(image, "orientation_region", on_error="raise")
    fs.apply(contour, "xg_orientation", on_error="raise")
    events = events_since(start)
    assert [e["name"] for e in events] == ["orientation_region", "xg_orientation"]
    assert all("no identifiable principal direction" in e["notice"]["en"] for e in events)


def test_xld_disc_notice_gives_returned_angle_and_recovery():
    t = np.arange(64) * np.pi / 32
    contour = {"shape": (19, 31), "cs": [np.column_stack((2 * np.sin(t) + 8, 2 * np.cos(t) + 12))]}
    start = mark()
    with pytest.warns(FullseyeFallbackWarning, match="no identifiable principal direction"):
        measured = fs.apply(contour, "xg_orientation", on_error="raise")
    message = events_since(start)[0]["notice"]["en"]
    assert f"Returned the measured angle {float(measured)}" in message
    assert "Use" in message


@pytest.mark.parametrize("op", ["orientation_region", "classify_shape"])
def test_empty_region_warns_once_per_site_and_keeps_events(op):
    image = np.zeros((31, 53))
    start = mark()
    with warnings.catch_warnings(record=True) as logs:
        warnings.simplefilter("always", FullseyeFallbackWarning)
        values = [fs.apply(image, op, on_error="raise") for _ in range(20)]
        values.append(fs.apply(image, op, on_error="raise"))
    assert values == [0.0] * 21
    assert len(logs) == 2
    assert all("foreground" in str(log.message) for log in logs)
    assert len(events_since(start)) == len(values)


def test_pod_limit_inverts_the_noncentral_t_pivot():
    x = np.linspace(1.0, 7.0, 12)
    y = 0.25 + 1.4 * x + np.random.default_rng(17291).normal(size=x.size)
    fit = pod_ahat_fit({"a": x, "ahat": y})
    thresholds = [2.6, 6.0]
    result = pod_decision_tradeoff(fit, [-1.3, -0.3, 0.5, 1.2, 2.5], thresholds)
    upper = result["a90_95"]
    df = x.size - 2
    leverage = np.sqrt(1 / x.size + (upper - x.mean()) ** 2 / np.sum((x - x.mean()) ** 2))
    statistic = (fit["beta0"] + fit["beta1"] * upper - thresholds) / (fit["sigma"] * np.sqrt(x.size / df) * leverage)
    np.testing.assert_allclose(stats.nct.cdf(statistic, df, stats.norm.ppf(0.9) / leverage),
                               0.95, rtol=2.3e-10, atol=0)


def test_pod_censored_bound_is_marked_approximate_and_flat_refuses():
    x = np.linspace(1.0, 6.0, 12)
    noise = np.array([-1.3, -0.3, 0.5, 1.2, 2.5])
    y = 0.25 + 1.4 * x + np.random.default_rng(17291).normal(size=x.size)
    fit = pod_ahat_fit({"a": x, "ahat": np.maximum(y, 3.0)}, censor_low=3.0)
    result = pod_decision_tradeoff(fit, noise, [4.5])
    assert "approximate" in result["a90_bound_method"]
    flat = pod_ahat_fit({"a": x, "ahat": np.tile([2.0, 3.0, 3.0, 2.0], 3)})
    with pytest.raises(ValueError, match="slope"):
        pod_decision_tradeoff(flat, noise, [4.5])


@pytest.mark.parametrize("value", [0.0, 0.1])
def test_mc_cannot_estimate_callable_coverage_from_identical_draws(value):
    result = mc_sequential_mean(lambda rng, n: np.full(n, value), batch=2, max_samples=32,
                                tol=100, on_fail="record")
    assert not result["converged"]
    assert result["ci"] is None and result["half_width"] is None
    assert result["n_samples"] == 32
    assert result["coverage"] == "approximate"
    assert "variation" in result["reason"]


def test_callable_mc_waits_for_a_larger_first_look():
    result = mc_sequential_mean(lambda rng, n: rng.exponential(size=n), batch=2, max_samples=128,
                                tol=100, seed=29)
    assert result["converged"] and 4 < result["n_samples"] < 128
    assert result["ci"][1] > result["ci"][0]
    assert result["coverage"] == "approximate"


@pytest.mark.parametrize("slope", [1e-10, -1e-10, 1e-310])
def test_nearly_parallel_2d_lines_intersect(slope):
    assert distance_line_line([0, 0], [1, 0], [0, 1], [1, slope]) == 0.0
    assert distance_line_line([0, 0], [1, 0], [0, 1], [-2, 0]) == 1.0


def test_bit_depth_help_explains_values_above_one():
    import inspect

    image = np.tile([0, 2**-22, 2**-21], (3, 1))
    want = math.log2(1 + 2**22) / 16
    assert fs.apply(image, "effective_bit_depth", on_error="raise") == pytest.approx(want, rel=2.3e-10)
    coarsest = np.tile([0.0, 1.0], (3, 1))
    finest = np.tile([0.0, np.nextafter(1e-12, np.inf)], (3, 1))
    assert fs.apply(coarsest, "effective_bit_depth", on_error="raise") == 1 / 16
    assert fs.apply(finest, "effective_bit_depth", on_error="raise") == pytest.approx(math.log2(1 + 1e12) / 16)
    assert "can exceed 1" in inspect.getdoc(fs.op.effective_bit_depth)
