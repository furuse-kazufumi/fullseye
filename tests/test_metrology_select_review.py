"""独立レビューで挙がった計測の例。 / Metrology cases from the independent review."""

import math
import warnings

import numpy as np
import pytest
from scipy.ndimage import binary_dilation, binary_erosion, gaussian_filter
from scipy.special import ndtr

import metrology as mt
from measuring1d import gen_measure_rectangle2, measure_pos


SELECT = mt.apply_metrology_model_select
SHAPE = (136, 150)
KINDS = ("circle", "ellipse", "line", "rect")
TRUTH = {
    "circle": (63.38, 72.67, 31.42),
    "ellipse": (66.64, 76.31, -0.37, 37.26, 21.67),
    "line": (68.37, 72.32, 0.38, 43.285),
    "rect": (67.52, 76.18, 0.31, 37.81, 20.16),
}
ADDER = {
    "circle": mt.add_metrology_object_circle_measure,
    "ellipse": mt.add_metrology_object_ellipse_measure,
    "line": mt.add_metrology_object_line_measure,
    "rect": mt.add_metrology_object_rectangle2_measure,
}
HALF, SIGMA, CONTRAST = 12.0, 0.9, 0.13


def axis(phi):
    return np.array([np.sin(phi), np.cos(phi)])


def across(phi):
    return np.array([np.cos(phi), -np.sin(phi)])


def model_params(kind, geometry, taught):
    center = np.asarray(geometry[:2])
    if taught:
        center = center + [0.42, -0.38]
    if kind == "circle":
        return (*center, geometry[2] + (0.57 if taught else 0))
    phi = geometry[2] + (0.011 if taught else 0)
    if kind == "line":
        span = geometry[3] * axis(phi)
        return (*(center - span), *(center + span))
    a, b = geometry[3:]
    return (*center, phi, a + (0.46 if taught else 0), b - (0.53 if taught else 0))


def model_for(kind, geometry=None, n=72, taught=False):
    if geometry is None:
        geometry = TRUTH[kind]
    model = mt.create_metrology_model()
    ADDER[kind](model, *model_params(kind, geometry, taught), n=n)
    return model


def outside(kind, geometry, distance, y, x):
    y = y - geometry[0]
    x = x - geometry[1]
    if kind == "circle":
        return np.hypot(y, x) >= geometry[2] + distance
    phi = geometry[2]
    u = y * np.sin(phi) + x * np.cos(phi)
    v = y * np.cos(phi) - x * np.sin(phi)
    if kind == "line":
        return -v >= distance
    a, b = np.asarray(geometry[3:]) + distance
    if kind == "ellipse":
        return (u / a) ** 2 + (v / b) ** 2 >= 1
    return (np.abs(u) >= a) | (np.abs(v) >= b)


def outline(kind, geometry):
    center = np.asarray(geometry[:2])
    if kind == "line":
        return center + np.linspace(-geometry[3], geometry[3], 2048)[:, None] * axis(geometry[2])
    if kind == "rect":
        p = geometry[3] * axis(geometry[2])
        q = geometry[4] * across(geometry[2])
        vertices = [(p + q), (p - q), (-p - q), (-p + q), (p + q)]
    else:
        t = np.linspace(0, math.tau, 8193)
        a, b, phi = (geometry[2], geometry[2], 0) if kind == "circle" else (*geometry[3:], geometry[2])
        vertices = a * np.cos(t)[:, None] * axis(phi) + b * np.sin(t)[:, None] * across(phi)
    vertices = np.asarray(vertices)
    dist = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(vertices, axis=0), axis=1))]
    s = np.linspace(0, dist[-1], 8192, endpoint=False)
    return center + np.column_stack([np.interp(s, dist, vertices[:, i]) for i in range(2)])


def fixture(kind, obscured, gap, *, strip=False):
    """段差を細かい格子で積分し、光学のぼけを足す。 / Integrate the step over subpixels and add optical blur."""
    geometry = TRUTH[kind]
    y, x = np.indices(SHAPE, dtype=float)
    normal = axis(3.82)
    if kind == "rect":
        normal = axis(geometry[2] + 0.87)
    rim = outline(kind, geometry)
    projected = rim @ normal
    if strip:
        origin = np.array(geometry[:2]) @ normal
        projected = -np.abs(projected - origin)
    limit = np.quantile(projected, 1 - obscured)

    def clamp(yy, xx):
        t = yy * normal[0] + xx * normal[1]
        if strip:
            t = -np.abs(t - origin)
        return (t > limit) if obscured else np.zeros(SHAPE, dtype=bool)

    image = np.zeros(SHAPE)
    samples = (np.arange(4) + 0.5) / 4 - 0.5
    for dy in samples:
        for dx in samples:
            yy, xx = y + dy, x + dx
            signal = 0.14 + 0.26 * outside(kind, geometry, 0, yy, xx)
            if gap:
                signal += 0.43 * outside(kind, geometry, gap, yy, xx)
            image += np.where(clamp(yy, xx), 0.70 + 0.026 * np.sin((yy - xx) / 4.3), signal)
    image = gaussian_filter(image / 16, 0.64, mode="nearest")
    rng = np.random.default_rng(91001 + KINDS.index(kind))
    illumination = 0.00068 * (x - x.mean()) - 0.00042 * (y - y.mean())
    texture = 0.016 * np.sin(0.43 * x + 0.19 * y) + 0.011 * np.cos(0.32 * y - 0.13 * x)
    image += illumination + texture + rng.normal(0.0, 0.003, SHAPE)
    return image, clamp(y, x), float(np.mean(projected > limit)) if obscured else 0.0


@pytest.mark.parametrize("gap, arc, half", [(7, None, 12), (7, None, 3), (5, (285, 225), 6)])
@pytest.mark.parametrize("sign", [1, -1])
def test_clamped_hole_default_and_signed_contrast(gap, arc, half, sign):
    image, mask, _ = fixture("circle", 0.25, gap)
    byte = np.rint(255 * image).clip(0, 255).astype(np.uint8)
    model = model_for("circle", taught=True)
    options = dict(measure_length=half, sigma=1 if arc else SIGMA, threshold=33,
                   transition="positive" if sign == 1 else "negative",
                   angle_range=None if arc is None else tuple(np.radians(arc)), exclude_mask=mask)
    source = byte if sign == 1 else 255 - byte
    default, = SELECT(model, source, **options)
    nearest, = SELECT(model, source, select="nearest", **options)
    assert default["params"] is not None
    np.testing.assert_array_equal(default["edge_points"], nearest["edge_points"])
    assert default["params"]["radius"] == pytest.approx(TRUTH["circle"][2], abs=0.12)
    assert np.median(default["amplitudes"]) == pytest.approx(sign * (65 if arc else 70), abs=3)
    if half > 3:
        assert default["ambiguity_share"] > 0.15
        assert default["second_candidate_distance_px"] == pytest.approx(gap, abs=0.35)
        wrong, = SELECT(model, source, select="strongest", **options)
        assert wrong["params"]["radius"] > TRUTH["circle"][2] + 4
    else:
        assert default["ambiguity_share"] == 0
        assert default["second_candidate_distance_px"] is None


@pytest.mark.parametrize("kind, cover", [("circle", 0.25), ("ellipse", 0.60)])
def test_three_pixel_edges_report_resolution_limit(kind, cover):
    model = model_for(kind, taught=True)
    sizes = {"circle": ("radius",), "ellipse": ("ra", "rb")}[kind]
    expected = TRUTH[kind][-len(sizes):]
    for gap in (0, 3):
        image, mask, _ = fixture(kind, cover, gap)
        result, = SELECT(model, image, HALF, SIGMA, CONTRAST, transition="positive", exclude_mask=mask)
        assert result["params"] is not None
        error = max(abs(result["params"][key] - truth) for key, truth in zip(sizes, expected))
        if gap == 0:
            assert error < 0.9
        else:
            assert error > 1 and result["rms"] < 0.15
        limit = result["edge_resolution"]
        assert limit["sigma_px"] == SIGMA
        assert limit["caution_below_sigma_ratio"] * SIGMA > 3


@pytest.mark.parametrize("gap", [5, 7])
def test_clamped_ellipse_with_resolved_rival(gap):
    model = model_for("ellipse", taught=True)
    image, mask, _ = fixture("ellipse", 0.60, gap)
    result, = SELECT(model, image, HALF, SIGMA, CONTRAST, transition="positive", exclude_mask=mask)
    fit = result["params"]
    np.testing.assert_allclose([fit["row"], fit["col"], fit["ra"], fit["rb"]],
                               [*TRUTH["ellipse"][:2], *TRUTH["ellipse"][3:]], atol=1, rtol=0)
    assert result["second_candidate_distance_px"] == pytest.approx(gap, abs=0.5)


def test_ambiguity_share_counts_only_scanned_probes():
    yy, xx = np.indices((64, 96))
    image = ((yy < 33) * 0.6 + ((yy < 27) & (xx >= 48)) * 0.8).astype(float)
    model = model_for("line", (31, 48, 0, 32), n=9)
    result, = SELECT(model, image, 7, 0, threshold=0.2, exclude_mask=xx < 32)
    assert result["used_sample_indices"].tolist() == list(range(2, 9))
    assert result["ambiguity_share"] == pytest.approx(5 / 7)
    assert result["second_candidate_distance_px"] == pytest.approx(6)
    assert result["edge_resolution"]["closest_candidate_gap_px"] == pytest.approx(6)


@pytest.mark.parametrize("dilation", [0, 1, 2, 3, 5])
@pytest.mark.parametrize("sign", [1, -1])
def test_ellipse_clamp_mask_bounds_support_and_has_no_intensity_influence(dilation, sign):
    image, mask, _ = fixture("ellipse", 0.60, 10)
    if dilation:
        mask = binary_dilation(mask, iterations=dilation)
    model = model_for("ellipse", taught=True)
    opts = dict(transition="positive" if sign == 1 else "negative", exclude_mask=mask)
    original, = SELECT(model, sign * image, HALF, SIGMA, CONTRAST, **opts)
    modified, = SELECT(model, np.where(mask, 100., sign * image), HALF, SIGMA, CONTRAST, **opts)
    np.testing.assert_array_equal(original["edge_points"], modified["edge_points"])
    np.testing.assert_array_equal(original["amplitudes"], modified["amplitudes"])
    assert original["params"] == modified["params"]
    assert len(original["edge_points"]) > 12
    assert any(d["reason"] == "excluded_mask" and d["point"] is not None
               for d in original["dropped_points"])
    fit = original["params"]
    np.testing.assert_allclose([fit[k] for k in ("row", "col", "ra", "rb")],
                               [*TRUTH["ellipse"][:2], *TRUTH["ellipse"][3:]],
                               atol=2 if dilation == 5 else 1.1, rtol=0)


def test_masked_bilinear_pixel_can_reject_an_unmasked_peak():
    yy, xx = np.indices((80, 110))
    image = ((yy < 42) * 0.45 + (yy < 33) * 0.7).astype(float)
    model = model_for("line", (40.25, 50.25, 0, 30), n=9)
    mask = (yy == 44) & (xx == 20)
    result, = SELECT(model, image, HALF, 0, 0.2, transition="positive", exclude_mask=mask)
    np.testing.assert_allclose(result["edge_points"][:, 0], 41.5)
    assert result["used_sample_indices"].tolist() == list(range(1, 9))
    drops = [p for p in result["dropped_points"] if p["sample_index"] == 0]
    assert {p["reason"] for p in drops} == {"excluded_mask", "masked_nearer_edge"}
    assert len(drops) > 0
    assert all(not mt._mask_hit(mask, np.asarray(p["point"])) for p in drops)


@pytest.mark.parametrize("kind", ["circle", "ellipse"])
def test_wrapped_half_turn_and_float32_full_turn(kind):
    image, _, _ = fixture(kind, 0, 0)
    model = model_for(kind, n=16)
    wrapped, = SELECT(model, image, angle_range=(-math.pi / 2, math.pi))
    assert wrapped["used_sample_indices"].tolist() == [0, 1, 2, 3, 12, 13, 14, 15]
    full, = SELECT(model, image, angle_range=(0, math.tau))
    rounded, = SELECT(model, image, angle_range=np.array([0, math.tau], dtype=np.float32))
    assert full["used_sample_indices"].tolist() == list(range(16))
    assert full["params"] == rounded["params"]
    with pytest.raises(ValueError, match="extent"):
        SELECT(model, image, angle_range=(0, np.nextafter(np.float32(math.tau), np.float32(np.inf))))


def test_wrapped_endpoint_and_mixed_model():
    image, _, _ = fixture("circle", 0, 0)
    circle = model_for("circle")
    two, = SELECT(circle, image, angle_range=tuple(np.radians([350, 10])))
    assert two["used_sample_indices"].tolist() == [70, 71]
    assert two["params"] is None and two["rms"] == np.inf and "3 points" in two["error"]
    line = model_for("line", n=8)
    mixed = {"objects": circle["objects"] + line["objects"]}
    c, l = SELECT(mixed, image, angle_range=(-math.pi / 2, math.pi))
    baseline, = SELECT(line, image)
    assert c["params"] is not None
    assert len(c["used_sample_indices"]) == 36
    np.testing.assert_array_equal(l["used_sample_indices"], baseline["used_sample_indices"])
    np.testing.assert_array_equal(l["edge_points"], baseline["edge_points"])
    assert l["params"] == baseline["params"]
    assert all(d["reason"] != "outside_angle_range" for d in l["dropped_points"])


@pytest.mark.parametrize("dtype, pedestal", [(np.uint64, 2**53), (np.uint64, 2**64 - 2),
                                           (np.int64, -2**63), (np.int64, 2**63 - 2)])
def test_one_dn_integer_step_with_unsigned_coordinates(dtype, pedestal):
    yy = np.indices((96, 118))[0]
    step = (yy >= 43).astype(dtype)
    image = step + dtype(pedestal)
    # 遠くの画素が全体の値域を広げる。 / A distant pixel makes the global intensity range large.
    image[0, 0] = 0
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        model = mt.create_metrology_model()
        ADDER["line"](model, *np.array([42, 98, 42, 20], dtype=np.uint16), n=9)
        actual, = SELECT(model, image, threshold=0.5, transition="positive")
    clean, = SELECT(model, step, threshold=0.5, transition="positive")
    reverse, = SELECT(model_for("line", (42, 59, 0, 39), n=9), image,
                      threshold=0.5, transition="negative")
    np.testing.assert_array_equal(actual["edge_points"], clean["edge_points"])
    np.testing.assert_array_equal(actual["amplitudes"], clean["amplitudes"])
    np.testing.assert_allclose(actual["edge_points"][:, 0], 42.5, rtol=0, atol=1e-12)
    np.testing.assert_allclose(actual["amplitudes"], 0.99, atol=0.002)
    np.testing.assert_allclose(reverse["amplitudes"], -actual["amplitudes"], atol=1e-12)


@pytest.mark.parametrize("choice", [None, "first", "last", "strongest", "nearest"])
def test_flat_gradient_is_one_edge_like_measure_pos(choice):
    yy = np.indices((96, 118))[0]
    ramp = np.clip((46.25 - yy) / 8, 0, 1)
    model = model_for("line", (42.25, 59, 0, 39), n=9)
    result, = SELECT(model, ramp, HALF, 0, 0.2, transition="positive", select=choice)
    probe = gen_measure_rectangle2(42.25, 59, -math.pi / 2, HALF, 1, ramp.shape)
    reference, = measure_pos(ramp, probe, sigma=0, threshold=0.2)
    np.testing.assert_allclose(result["edge_points"][:, 0], 42.25)
    np.testing.assert_allclose(result["edge_points"][:, 0], reference["row"])
    np.testing.assert_allclose(result["amplitudes"], 1)
    assert len(result["edge_points"]) == 9 and not result["dropped_points"]
    assert result["second_candidate_distance_px"] is None
    old, = mt.apply_metrology_model(model, ramp, HALF, 0, 0.2)
    assert old["params"]["row1"] == pytest.approx(43.75)


def test_hidden_line_end_and_rectangle_sides():
    image, mask, _ = fixture("line", 0.60, 0)
    model = model_for("line", taught=True)
    options = dict(transition="positive", exclude_mask=mask)
    line, = SELECT(model, image, HALF, SIGMA, CONTRAST, **options)
    fit = line["params"]
    assert line["visible_span_px"] == pytest.approx(31.7, abs=0.3)
    assert line["visible_span_px"] < TRUTH["line"][3]
    midpoint_error = abs((np.array(TRUTH["line"][:2]) - [fit["row1"], fit["col1"]])
                         @ across(math.radians(fit["angle_deg"])))
    assert midpoint_error < 0.05
    assert "length" not in fit
    model = model_for("rect", taught=True)
    for strip in (False, True):
        image, mask, _ = fixture("rect", 0.60, 0, strip=strip)
        rectangle, = SELECT(model, image, HALF, SIGMA, CONTRAST, **(options | {"exclude_mask": mask}))
        if strip:
            fit = rectangle["params"]
            np.testing.assert_allclose([fit["l1"], fit["l2"]], TRUTH["rect"][3:], atol=0.16, rtol=0)
        else:
            assert rectangle["params"] is None and rectangle["rms"] == np.inf
            assert "sides" in rectangle["error"]


def test_mask_5_65_px_from_clean_edge_keeps_all_probes():
    yy = np.indices((96, 116))[0]
    edge = 42.35
    image = ndtr((edge - yy) / 0.65)
    mask = yy >= 48
    model = model_for("line", (edge, 58, 0, 36), n=65)
    baseline, = SELECT(model, image, 8, 1, 0.2, transition="positive")
    masked, = SELECT(model, np.where(mask, 70., image), 8, 1, 0.2,
                     transition="positive", exclude_mask=mask)
    assert masked["point_count"] == 65
    assert masked["params"]["row1"] == pytest.approx(edge, abs=0.025)
    np.testing.assert_allclose(masked["edge_points"], baseline["edge_points"], atol=0.002, rtol=0)


@pytest.mark.parametrize("mask_shift", [-1, 0, 1])
def test_rectangle_clamp_recovers_each_mask_variant(mask_shift):
    image, mask, _ = fixture("rect", 0.73, 0, strip=True)
    if mask_shift:
        transform = binary_erosion if mask_shift < 0 else binary_dilation
        mask = transform(mask, structure=np.ones((3, 3), bool))
    model = model_for("rect", taught=True)
    result, = SELECT(model, image, HALF, SIGMA, CONTRAST, transition="positive", exclude_mask=mask)
    assert result["params"] is not None, result.get("error")
    assert all(n > 0 for n in result["side_point_counts"])
    assert sum(result["side_point_counts"]) == result["point_count"]
    np.testing.assert_allclose([result["params"][key] for key in ("row", "col", "l1", "l2")],
                               [*TRUTH["rect"][:2], *TRUTH["rect"][3:]], atol=0.3, rtol=0)


@pytest.mark.parametrize("kind, n, start, width", [("circle", 64, 0, 16), ("ellipse", 64, 4, 43)])
def test_short_arc_returns_fit_and_low_determination(kind, n, start, width):
    image, _, _ = fixture(kind, 0, 0)
    model = model_for(kind, n=n, taught=True)
    result, = SELECT(model, image, HALF, SIGMA, CONTRAST, transition="positive",
                     angle_range=tuple(np.radians([start, width])))
    assert result["params"] is not None, result.get("error")
    assert result["rms"] < 0.15
    assert result["well_determined"] is False
    assert "uncertainty exceeds limit" in result["determination_reason"]
    assert result["point_count"] == (3 if kind == "circle" else 8)
    assert 0 < result["angular_span_rad"] < np.radians(width)
    assert set(result["standard_uncertainty"]) == set(result["params"])
    assert result["params"]["radius" if kind == "circle" else "ra"] < TRUTH[kind][2 if kind == "circle" else 3] - 1.
    if kind == "circle":
        assert result["point_noise_px"] == 0.1


def test_comparable_rim_warns_only_when_near_tied_and_material():
    yy = np.indices((83, 101))[0]
    image = ((yy < 40) * 0.8 + (yy < 34) * 0.8).astype(float)
    for ref, warning in ((38., False), (36.52, True)):
        model = model_for("line", (ref, 48, 0, 30), n=13)
        result, = SELECT(model, image, 8, 1, 0.2, transition="positive")
        assert result["params"]["row1"] == pytest.approx(39.5, abs=0.02)
        assert result["ambiguity_share"] == 1.
        assert result["second_candidate_distance_px"] == pytest.approx(6., abs=0.03)
        assert result["ambiguity_warning"] is warning
    relaxed, = SELECT(model, image, 8, 1, 0.2, transition="positive", max_uncertainty_px=7.)
    assert relaxed["ambiguity_warning"] is False
    weak, = SELECT(model, ((yy < 40) * 0.8 + (yy < 34) * 0.3).astype(float),
                   8, 1, 0.2, transition="positive")
    assert weak["ambiguity_warning"] is False


def test_weak_inner_rim_can_bias_measurement_with_both_checks_quiet():
    y, x = np.indices(SHAPE)
    row, col, radius = 63.4, 72.6, 29.78
    distance = np.hypot(y - row, x - col) - radius
    image = 0.04 * ndtr(distance / 0.65) + ndtr((distance - 7.4) / 0.65)
    model = model_for("circle", (row, col, radius), n=80)
    result, = SELECT(model, image, 10, 1, 0.12, transition="positive")
    assert result["params"]["radius"] - radius == pytest.approx(7.4, abs=0.06)
    assert result["rms"] < 0.06 and result["ambiguity_share"] == 0
    assert result["well_determined"] is True and result["ambiguity_warning"] is False


def test_line_uncertainty_has_radian_angle_and_propagated_endpoints():
    image, _, _ = fixture("line", 0, 0)
    model = model_for("line", taught=True, n=27)
    result, = SELECT(model, image, transition="positive")
    tight, = SELECT(model, image, transition="positive", max_uncertainty_rad=1e-5)
    assert tight["params"] == result["params"]
    assert result["well_determined"] is True and tight["well_determined"] is False
    unc = result["standard_uncertainty"]
    assert set(unc) == {"row1", "col1", "row2", "col2", "angle_rad"}
    angle = np.radians(result["params"]["angle_deg"])
    pts = result["edge_points"]
    along = (pts - pts.mean(axis=0)) @ axis(angle)
    assert unc["angle_rad"] == pytest.approx(result["point_noise_px"] / np.linalg.norm(along))
    assert "angle_rad" in tight["determination_reason"]


def test_empty_and_unusable_scans_audit_probe_reasons():
    image, _, _ = fixture("circle", 0, 0)
    model = model_for("circle", n=8)
    assert SELECT(mt.create_metrology_model(), image) == []
    with pytest.raises(ValueError, match="objects"):
        SELECT({}, image)
    corrupted = image.copy()
    corrupted[0, 0] = np.nan
    mask = np.zeros_like(image, dtype=bool)
    mask[0, 0] = True
    with pytest.raises(ValueError, match="finite"):
        SELECT(model, corrupted, exclude_mask=mask)
    for reason, options in (
        ("excluded_mask", {"exclude_mask": np.ones_like(mask)}),
        ("outside_angle_range", {"angle_range": (0.1, 0.2)}),
        ("outlier", {"outlier_tolerance": 1e-12}),
    ):
        result, = SELECT(model, image, **options)
        assert result["params"] is None and result["rms"] == np.inf and result["error"]
        assert result["standard_uncertainty"] is None and result["point_noise_px"] is None
        assert result["well_determined"] is False and result["determination_reason"] == "fit failed"
        assert result["point_count"] == 0 and result["angular_span_rad"] == 0.
        assert len(result["edge_points"]) == 0
        assert {p["sample_index"] for p in result["dropped_points"] if p["reason"] == reason} == set(range(8))


@pytest.mark.parametrize("flat", [False, True])
def test_flat_or_wrong_polarity_has_no_fit(flat):
    yy = np.indices((61, 79))[0]
    image = np.zeros_like(yy, dtype=float) if flat else (yy < 34).astype(float)
    model = model_for("line", (33.5, 39, 0, 18), n=7)
    result, = SELECT(model, image, transition="negative")
    assert result["params"] is None and result["rms"] == np.inf and result["error"]
    assert result["well_determined"] is False and result["visible_span_px"] is None
    assert {p["reason"] for p in result["dropped_points"]} == {"no_edge" if flat else "wrong_transition"}
