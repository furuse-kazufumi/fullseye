# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Regression oracles for the truth audit. / 数値監査の回帰検査。"""

import math

import numpy as np
import pytest
from scipy import stats

import fullseye as fs
from converge import mc_sequential_mean
from match3d import distance_line_line
from pod import pod_ahat_fit, pod_decision_tradeoff

TRIALS = 2000
LINE = np.array([[5.25, 3.5], [8.25, 7.5], [11.25, 11.5], [14.25, 15.5], [17.25, 19.5]])


@pytest.mark.parametrize("batch", [2, 64])
def test_sequential_coverage(batch):
    def sample(rng, n):
        return rng.normal(2.0, 1.0, n)

    covered, widths = 0, []
    for seed in range(TRIALS):
        record = mc_sequential_mean(sample, batch=batch, max_samples=32 * batch, tol=5, seed=seed)
        lo, hi = record["ci"]
        covered += lo <= 2.0 <= hi
        widths.append(hi - lo)
    print(f"mean batch={batch}: {covered}/{TRIALS}, mean width={np.mean(widths):.6f}")
    assert covered >= 0.95 * TRIALS


@pytest.mark.parametrize("n", [12, 128])
def test_pod_bound_coverage(n):
    sizes = np.linspace(1, 8, n)
    noise = np.array([-2, -1, 0, 1, 2], dtype=float)
    threshold = 8.0
    truth = (threshold - 1.0 + stats.norm.ppf(0.9)) / 2.0
    rng = np.random.default_rng(421)
    covered, margins = 0, []
    for _ in range(TRIALS):
        fit = pod_ahat_fit({"a": sizes, "ahat": 1 + 2 * sizes + rng.normal(size=n)})
        result = pod_decision_tradeoff(fit, noise, [threshold])
        upper = result["a90_95"][0]
        assert math.isfinite(upper)
        covered += upper >= truth
        margins.append(upper - result["a90"][0])
    print(f"POD n={n}: {covered}/{TRIALS}, mean margin={np.mean(margins):.6f}")
    lo, hi = stats.binom.interval(0.99, TRIALS, 0.95)
    assert lo <= covered <= hi


def test_line_cannot_define_an_ellipse():
    pytest.importorskip("cv2")
    with pytest.raises(ValueError, match="line|collinear"):
        fs.apply({"shape": (43, 69), "cs": [LINE]}, "elliptic_axis_xld", on_error="raise")


def test_line_distance_stand_in_is_announced():
    with pytest.warns(RuntimeWarning, match="zero direction"):
        value = distance_line_line([0, 0, 1], [0, 0, 0], [2, 0, 5], [0, 3, 0])
    assert value == math.sqrt(20)


def test_two_grey_levels_have_one_spacing():
    image = np.where(np.indices((43, 69))[1] < 21, 0.15, 0.35)
    assert fs.apply(image, "effective_bit_depth", on_error="raise") == pytest.approx(math.log2(6) / 16)


def test_grey_channel_count_on_both_cpu_routes():
    image = np.zeros((43, 69))
    assert fs.apply(image, "count_channels", on_error="raise") == 1
    assert fs.run_pipeline(image, ["count_channels"], on_error="raise") == 1
    assert fs.run_pipeline(image, ["gaussian", "count_channels"], on_error="raise") == 1
    assert fs.apply(np.repeat(image[..., None], 4, axis=2), "count_channels", on_error="raise") == 4


@pytest.mark.parametrize(("operation", "source", "expected", "reason"), [
    ("orientation_region", np.zeros((43, 69)), 0.0, "empty"),
    ("circularity_xld", {"shape": (43, 69), "cs": []}, 0.0, "empty"),
    ("compactness_xld", {"shape": (43, 69), "cs": [LINE]}, 1.0, "zero area"),
])
def test_stand_in_warns_at_each_call_site(monkeypatch, operation, source, expected, reason):
    import backends_auto

    monkeypatch.setattr(backends_auto, "_HAS_CV", False)
    with pytest.warns(RuntimeWarning, match=reason) as notices:
        value = fs.apply(source, operation, on_error="raise")
        again = fs.apply(source, operation, on_error="raise")
    assert value == again == expected
    assert len(notices) == 2


def test_repeated_measurement_at_one_line_is_recorded_every_time():
    from backend_safe import events_since, mark

    start = mark()
    with pytest.warns(RuntimeWarning, match="empty"):
        values = [fs.run_pipeline(np.zeros((43, 69)), ["orientation_region"], on_error="raise") for _ in range(3)]
    assert values == [0.0] * 3
    assert [e["notice"]["en"].split(":")[0] for e in events_since(start)] == ["orientation_region"] * 3


def test_grey_weighted_centroid_and_empty_plane_have_notice():
    from image_gray import area_center_gray, moments_gray_plane

    image = np.zeros((43, 69))
    with pytest.warns(RuntimeWarning, match="grey weight"):
        assert area_center_gray(image) == {"area": 0.0, "row": 0.0, "column": 0.0}
    with pytest.warns(RuntimeWarning, match="do not determine a plane"):
        fit = moments_gray_plane(image, image.astype(bool))
    assert fit["alpha"] == fit["beta"] == 0.0
    assert math.isnan(fit["mean"])


@pytest.mark.parametrize("shape", ["circle", "square"])
def test_region_and_contour_both_report_an_unresolved_axis(shape):
    from backend_safe import events_since, mark
    from backends_auto import _region_props

    pytest.importorskip("cv2")
    pytest.importorskip("skimage")
    y, x = np.ogrid[:81, :101]
    y, x = y - 40.3, x - 55.6
    if shape == "circle":
        inside = np.hypot(y, x) <= 19.2
    else:
        theta = 0.347
        u = x * math.cos(theta) + y * math.sin(theta)
        v = y * math.cos(theta) - x * math.sin(theta)
        inside = np.maximum(np.abs(u), np.abs(v)) <= 19.2
    region = inside.astype(float)
    contour = fs.apply(region, "gen_contour_region_xld", on_error="raise")
    start = mark()
    want = (_region_props(inside).orientation + np.pi / 2) / np.pi
    assert fs.apply(region, "orientation_region", on_error="raise") == pytest.approx(want)
    assert 0.0 <= fs.apply(contour, "orientation_xld", on_error="raise") < 1.0
    assert 0.0 <= fs.apply(contour, "xg_orientation", on_error="raise") < 1.0
    events = events_since(start)
    assert [e["name"] for e in events] == ["orientation_region", "orientation_xld", "xg_orientation"]
    assert all("no identifiable principal direction" in e["notice"]["en"] for e in events)


def test_length_and_circle_help_match_the_measurements():
    import inspect

    from fullseye.opsearch import op_cards

    xld = {"shape": (43, 69), "cs": [LINE]}
    for name in ("length_xld", "total_length"):
        assert fs.apply(xld, name, on_error="raise") == 20.0
        assert "px" in inspect.getdoc(getattr(fs.op, name))
    circle = {"shape": (43, 69), "cs": [np.array([[0, -2], [0, 2], [-3, 0], [3, 0]]) + 10.25]}
    assert fs.apply(circle, "hx_smallest_circle_xld", on_error="raise") == pytest.approx(3 / 69)
    fitted_radius = math.sqrt((2**2 + 3**2) / 2)
    rms = math.sqrt(((2 - fitted_radius)**2 + (3 - fitted_radius)**2) / 2)
    assert fs.apply(circle, "hx_fit_circle_contour", on_error="raise") == pytest.approx(rms / 69)
    cards = op_cards(["hx_smallest_circle_xld", "hx_fit_circle_contour"], budget_tokens=3000)["cards"]
    assert "longer side" in cards[0]["summary"]
    assert "RMS residual" in cards[1]["summary"]
    for lang in ("ja", "zh", "tw", "ko", "de", "hi"):
        local = op_cards(["hx_smallest_circle_xld", "hx_fit_circle_contour"], budget_tokens=3000, lang=lang)["cards"]
        assert len(local) == 2
        assert all(a["summary"] != b["summary"] for a, b in zip(local, cards))
