"""選択計測の真値・拒否・互換性。 / Ground truth, refusals and compatibility for edge selection."""

import numpy as np
import pytest
from scipy.optimize import brentq
from scipy.special import ellipeinc

import fullseye as fs
import metrology as mt


SELECT = mt.apply_metrology_model_select


def _scene(kind):
    """既知の境界、隠れ、偽エッジ、雑音を描く。 / Draw known boundaries, occlusion, a rival and noise."""
    rr, cc = np.indices((220, 240), dtype=float)
    row, col, phi = 109.6, 119.7, 0.23
    x = (cc - col) * np.cos(phi) + (rr - row) * np.sin(phi)
    y = -(cc - col) * np.sin(phi) + (rr - row) * np.cos(phi)
    if kind == "circle":
        dims = (48.2,)
        d = np.hypot(x, y) - dims[0]
        angle = np.arctan2(rr - row, cc - col) % (2 * np.pi)
        ref = (row + 0.3, col - 0.4, dims[0] + 0.2)
    elif kind == "ellipse":
        dims = (62.2, 36.3)
        u, v = x / dims[0], y / dims[1]
        angle = np.arctan2(v, u) % (2 * np.pi)
        d = (np.hypot(u, v) - 1) / np.hypot(np.cos(angle) / dims[0], np.sin(angle) / dims[1])
        ref = (row + 0.3, col - 0.4, phi + 0.007, dims[0] + 0.2, dims[1] + 0.1)
    elif kind == "rect":
        dims = (65.2, 21.3)
        d = np.maximum(np.abs(x) - dims[0], np.abs(y) - dims[1])
        ref = (row + 0.3, col - 0.4, phi + 0.007, dims[0] + 0.2, dims[1] + 0.1)
    else:
        d = row - rr
        dims = (40., 200.)
        ref = (row + 0.3, dims[0], row + 0.3, dims[1])

    if kind in ("circle", "ellipse"):
        turn = 2 * np.pi
        hidden_end = 0.3 * turn
        if kind == "ellipse":
            # 楕円の周長の割合を角度に換算。 / Convert ellipse perimeter fraction to parameter angle.
            m = 1 - (dims[0] / dims[1]) ** 2
            hidden_end = brentq(lambda t: ellipeinc(t, m) - 0.3 * ellipeinc(turn, m), 0, turn)
        hidden = angle < hidden_end
        defect = (angle > 3.7) & (angle < 3.88)
        options = {"angle_range": (hidden_end + 0.01 * turn, turn - hidden_end - 0.02 * turn)}
    elif kind == "rect":
        hidden = (y > 0) & (np.abs(x) < 0.3 * 2 * sum(dims))
        defect = (y < 0) & (np.abs(x + 12) < 3)
        options = {"exclude_mask": (y > 0) & (np.abs(x) < 0.3 * 2 * sum(dims) + 2)}
    else:
        hidden = (cc >= 70) & (cc < 118)
        defect = (cc >= 156) & (cc < 161)
        options = {"exclude_mask": (cc >= 68) & (cc < 120)}

    def step(z):
        return np.clip(z + 0.5, 0, 1)

    image = 0.42 * step(d - np.where(defect, 2.6, 0)) + 0.90 * step(d - 5.2)
    image[hidden] = (1.1 * step(d + 3.4))[hidden]
    image += np.random.default_rng(414).normal(0, 0.015, image.shape)
    model = mt.create_metrology_model()
    mt.add_metrology_object_generic(model, kind, ref, n=120)
    return model, image, options, (row, col, phi, dims)


def _truth_error(kind, p, truth):
    """全視野での形状誤差 [px]。 / Shape error across the entire taught dimension in pixels."""
    row, col, phi, dims = truth
    if kind == "line":
        width = p["col2"] - p["col1"]
        rr = p["row1"] + (np.array(dims) - p["col1"]) * (p["row2"] - p["row1"]) / width
        err = rr - row
    elif kind == "circle":
        ang = np.linspace(0, 2 * np.pi, 360, endpoint=False)
        rr, cc = row + dims[0] * np.sin(ang), col + dims[0] * np.cos(ang)
        err = np.hypot(rr - p["row"], cc - p["col"]) - p["radius"]
    else:
        a, b = dims
        if kind == "ellipse":
            ang = np.linspace(0, 2 * np.pi, 360, endpoint=False)
            x, y = a * np.cos(ang), b * np.sin(ang)
        else:
            t = np.linspace(-1, 1, 90)
            x, y = a * np.r_[t, t, -np.ones_like(t), np.ones_like(t)], b * np.r_[
                np.ones_like(t), -np.ones_like(t), t, t]
        rr = row + x * np.sin(phi) + y * np.cos(phi) - p["row"]
        cc = col + x * np.cos(phi) - y * np.sin(phi) - p["col"]
        u = cc * np.cos(p["phi"]) + rr * np.sin(p["phi"])
        v = -cc * np.sin(p["phi"]) + rr * np.cos(p["phi"])
        if kind == "ellipse":
            radius = np.hypot(u / p["ra"], v / p["rb"])
            err = np.hypot(u, v) * (1 - 1 / radius)
        else:
            du, dv = np.abs(u) - p["l1"], np.abs(v) - p["l2"]
            err = np.where((du > 0) | (dv > 0), np.hypot(du.clip(0), dv.clip(0)), np.maximum(du, dv))
    return np.sqrt(np.mean(err ** 2))


@pytest.mark.parametrize("kind", ["circle", "ellipse", "line", "rect"])
def test_hidden_noisy_shape_with_stronger_rival(kind):
    model, image, options, truth = _scene(kind)
    before = mt.apply_metrology_model(model, image, 7, threshold=0.14)[0]
    selected = SELECT(model, image, 7, threshold=0.14, transition="positive", select="nearest", **options)[0]
    after = SELECT(model, image, 7, threshold=0.14, transition="positive", select="nearest",
                   outlier_tolerance=0.9, **options)[0]
    assert before["params"] is not None, before.get("error")
    assert selected["params"] is not None, selected.get("error")
    assert after["params"] is not None, after.get("error")
    errors = [_truth_error(kind, result["params"], truth) for result in (before, selected, after)]
    print(f"{kind}: {errors[0]:.4f} -> {errors[1]:.4f} -> {errors[2]:.4f} px")
    assert errors[0] > 1.0
    assert errors[2] < min(errors[1], 0.18)
    assert len(after["edge_points"]) > 50
    assert np.all(after["amplitudes"] > 0.25)
    reasons = {row["reason"] for row in after["dropped_points"]}
    assert {"outlier", "not_selected", "outside_angle_range" if "angle_range" in options else "excluded_mask"} <= reasons
    for drop in after["dropped_points"]:
        if drop["reason"] == "outlier":
            assert drop["sample_index"] not in after["used_sample_indices"]
            assert drop["residual"] > 0.9
            assert drop["point"] is not None


@pytest.fixture
def two_edges():
    r = np.indices((64, 64))[0]
    image = ((r < 33) * 0.4 + (r < 27) * 0.9).astype(float)
    model = mt.create_metrology_model()
    mt.add_metrology_object_line_measure(model, 31, 12, 31, 52, n=9)
    return model, image


@pytest.mark.parametrize("select, row, amplitude", [
    ("first", 32.5, 0.4), ("last", 26.5, 0.9), ("strongest", 26.5, 0.9), ("nearest", 32.5, 0.4),
])
def test_rank_and_signed_amplitude(two_edges, select, row, amplitude):
    model, image = two_edges
    got = fs.ledger.apply_metrology_model_select(model, image, 7, 0, select=select, transition="positive")[0]
    np.testing.assert_allclose(got["edge_points"][:, 0], row, atol=1e-12)
    np.testing.assert_allclose(got["amplitudes"], amplitude, atol=1e-12)
    assert len(got["dropped_points"]) == len(got["edge_points"]) == 9
    assert all(p["reason"] == "not_selected" for p in got["dropped_points"])
    flipped = SELECT(model, -image, 7, 0, select=select, transition="negative")[0]
    np.testing.assert_array_equal(flipped["edge_points"], got["edge_points"])
    np.testing.assert_array_equal(flipped["amplitudes"], -got["amplitudes"])


def test_mask_and_polarity_filter_before_ranking(two_edges):
    model, image = two_edges
    row = np.indices(image.shape)[0]
    mask = row == 27
    masked = SELECT(model, image, 7, 0, exclude_mask=mask)[0]
    np.testing.assert_allclose(masked["edge_points"][:, 0], 32.5)
    assert {p["reason"] for p in masked["dropped_points"]} == {"excluded_mask"}
    assert {p["sample_index"] for p in masked["dropped_points"]} == set(range(9))
    reverse_rival = image - 1.8 * (row < 27)
    dark_to_light = SELECT(model, reverse_rival, 7, 0, transition="positive")[0]
    np.testing.assert_allclose(dark_to_light["edge_points"][:, 0], 32.5)
    assert all(p["reason"] == "wrong_transition" and p["amplitude"] < -0.89 for p in dark_to_light["dropped_points"])
    under = SELECT(model, image, 7, 0, threshold=0.7, select="first")[0]
    np.testing.assert_allclose(under["edge_points"][:, 0], 26.5)
    assert all(p["reason"] == "below_threshold" for p in under["dropped_points"])


def test_angle_wrap_uses_half_open_range():
    model, image, _, _ = _scene("circle")
    cut = SELECT(model, image, angle_range=(-np.pi / 2, np.pi), select="nearest")[0]
    outside = {p["sample_index"] for p in cut["dropped_points"] if p["reason"] == "outside_angle_range"}
    assert outside == set(range(30, 90))
    assert set(cut["used_sample_indices"]) == set(range(120)) - outside
    assert cut["params"] is not None


@pytest.mark.parametrize("kind", ["circle", "ellipse", "line", "rect"])
def test_default_and_none_match_explicit_nearest(kind):
    model, image, _, _ = _scene(kind)
    nearest, = SELECT(model, image, select="nearest")
    assert nearest["params"] is not None
    for options in ({}, {"select": None}):
        actual, = SELECT(model, image, **options)
        np.testing.assert_array_equal(actual["edge_points"], nearest["edge_points"])
        np.testing.assert_array_equal(actual["amplitudes"], nearest["amplitudes"])
        assert actual["params"] == nearest["params"]


@pytest.mark.parametrize("bad, good, message", [
    ({"select": "middle"}, {"select": "nearest"}, "select"),
    ({"transition": []}, {"transition": "positive"}, "transition"),
    ({"measure_length": 0}, {"measure_length": 7}, "measure_length"),
    ({"sigma": -1}, {"sigma": 0}, "sigma"),
    ({"sigma": np.nan}, {"sigma": 0}, "sigma"),
    ({"sigma": np.complex128(0.5 + 1j)}, {"sigma": 0.5}, "sigma"),
    ({"threshold": np.nan}, {"threshold": 0}, "threshold"),
    ({"threshold": np.bool_(True)}, {"threshold": 0.5}, "threshold"),
    ({"outlier_tolerance": 0}, {"outlier_tolerance": 0.5}, "outlier_tolerance"),
    ({"max_uncertainty_px": 0}, {"max_uncertainty_px": 0.5}, "max_uncertainty_px"),
    ({"max_uncertainty_rad": np.inf}, {"max_uncertainty_rad": 0.1}, "max_uncertainty_rad"),
    ({"exclude_mask": np.zeros((64, 64))}, {"exclude_mask": np.zeros((64, 64), bool)}, "exclude_mask"),
    ({"exclude_mask": np.zeros((64, 64), dtype=np.uint8)}, {}, "exclude_mask"),
    ({"exclude_mask": np.zeros((3, 3), bool)}, {"exclude_mask": np.zeros((64, 64), bool)}, "exclude_mask"),
    ({"angle_range": (0, np.pi)}, {}, "angle_range"),
    ({"angle_range": (0,)}, {}, "angle_range"),
    ({"angle_range": (0, -1)}, {}, "angle_range"),
    ({"angle_range": (0, 7)}, {}, "angle_range"),
])
def test_invalid_options_alongside_valid_use(two_edges, bad, good, message):
    model, image = two_edges
    with pytest.raises(ValueError, match=message):
        SELECT(model, image, **bad)
    assert SELECT(model, image, **good)[0]["params"] is not None


@pytest.mark.parametrize("image", [np.empty((0, 2)), np.zeros((3, 3, 2)), [[1j]], [[np.inf]]])
def test_invalid_image_alongside_valid_use(two_edges, image):
    model, good = two_edges
    with pytest.raises(ValueError, match="image"):
        SELECT(model, image)
    assert SELECT(model, good, select="first")[0]["params"] is not None


@pytest.mark.parametrize("bad_model, message", [
    ({}, "objects"),
    ({"objects": [None]}, "type"),
    ({"objects": [{"type": "circle", "p": (32, 32, 5), "n": 4.5}]}, "n must be"),
    ({"objects": [{"type": "circle", "p": (32, 32, np.inf), "n": 40}]}, "finite"),
    ({"objects": [{"type": "ellipse", "p": (32, 32, 0, 5, 0), "n": 40}]}, "positive"),
])
def test_invalid_model_alongside_valid_use(two_edges, bad_model, message):
    model, image = two_edges
    with pytest.raises(ValueError, match=message):
        SELECT(bad_model, image)
    assert SELECT(model, image, select="first")[0]["params"] is not None


def test_partial_rectangle_with_missing_side_has_no_fit():
    model, image, options, _ = _scene("rect")
    visible = SELECT(model, image, select="nearest", **options)[0]
    assert visible["params"] is not None
    mask = np.indices(image.shape)[0] > 113
    missing = SELECT(model, image, select="nearest", exclude_mask=mask)[0]
    assert missing["params"] is None and missing["rms"] == np.inf
    assert "sides" in missing["error"]
    assert len(missing["edge_points"]) > 5
