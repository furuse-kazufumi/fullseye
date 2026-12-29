"""Regression tests for colour-only edge geometry / 色だけで見える境界の回帰試験。"""

import numpy as np
import pytest
from scipy.ndimage import gaussian_filter

import fullseye as fs
from examples.colour_subpixel_edge import half_plane_coverage

COLOR = "edges_color_sub_pix_dizenzo"
GRAY = "edges_sub_pix_step"


@pytest.mark.parametrize("change", [(0.587, -0.299, 0), (0, 0, 0.5), (-0.5, 0.5, 0)])
def test_colour_step_has_subpixel_geometry_and_absolute_strength(change):
    # 垂直半平面の画素面積は右側の長さと等しい。 / Exact area of a vertical half-plane.
    boundary = 20.25
    coverage = np.clip(np.arange(48) + 0.5 - boundary, 0, 1)
    rgb = np.broadcast_to(0.5 + (coverage[:, None] - 0.5) * change, (32, 48, 3))
    contour = fs.apply(rgb, "edges_color_sub_pix_dizenzo", on_error="raise")
    points, = contour["cs"]
    direction, = contour["direction"]
    strength, = contour["strength"]
    snr, = contour["snr"]
    refined, = contour["refined"]
    standard_error, = contour["standard_error"]
    assert contour["shape"] == rgb.shape[:2]
    np.testing.assert_array_equal(points[:, 0], np.arange(32))
    np.testing.assert_allclose(points[:, 1], boundary, atol=0.1)
    np.testing.assert_allclose(direction, np.zeros(32), atol=1e-12)
    # Sobel: 両隣の面積差は 1、行の重みの和は 4。 / The peak spans a unit step with Sobel row weights summing to 4.
    np.testing.assert_allclose(strength, 4 * np.linalg.norm(change) / np.sqrt(3), atol=1e-12)
    assert snr.shape == strength.shape and np.all(np.isfinite(snr)) and np.all(snr > 1)
    # 中間値が一つだけならクリップと区別できない。 / A single transition sample cannot establish both plateaus.
    assert refined.dtype == bool and refined.shape == (len(points),) and not np.any(refined)
    assert standard_error.shape == refined.shape and np.isnan(standard_error).all()
    assert fs.apply(contour, "total_length") == pytest.approx(31)
    fit, = fs.apply(contour, "fit_line_contours")["cs"]
    np.testing.assert_allclose(fit[:, 1], boundary, atol=0.1)


@pytest.mark.parametrize("degrees", [-30, 30])
def test_oblique_edge_reports_signed_axial_normal(degrees):
    angle = np.deg2rad(degrees)
    normal = np.array([np.sin(angle), np.cos(angle)])
    offset = np.array([39.5, 47.5]) @ normal + 0.22
    area = gaussian_filter(half_plane_coverage((80, 96), normal, offset), 0.8)
    rgb = 0.5 + (area[..., None] - 0.5) * np.array([0, -0.5, 0.5])
    out = fs.apply(rgb, "edges_color_sub_pix_dizenzo")
    points, directions = np.concatenate(out["cs"]), np.concatenate(out["direction"])
    interior = (points[:, 0] >= 5) & (points[:, 0] < 75)
    assert np.count_nonzero(interior) >= 60
    np.testing.assert_allclose(points[interior] @ normal, offset, atol=0.25)
    np.testing.assert_allclose(directions[interior], angle, atol=np.deg2rad(5))


def test_global_threshold_can_hide_a_weaker_edge():
    # 二つの垂直境界は 20.25 と 36.25 列。 / Two vertical boundaries at columns 20.25 and 36.25.
    rgb = np.full((32, 48, 3), 0.15)
    rgb[..., 0] += 0.5 * np.clip(np.arange(48) + 0.5 - 20.25, 0, 1)
    rgb[..., 0] += 0.15 * np.clip(np.arange(48) + 0.5 - 36.25, 0, 1)
    op = "edges_color_sub_pix_dizenzo"
    strong, = fs.apply(rgb, op)["cs"]
    both = fs.apply(rgb, op, a=0)["cs"]
    np.testing.assert_allclose(strong[:, 1], 20.25, atol=0.1)
    assert len(both) == 2
    np.testing.assert_allclose(sorted(c[:, 1].mean() for c in both), [20.25, 36.25], atol=0.1)


def test_transverse_channel_ramp_keeps_the_principal_gradient():
    # 赤の段差と緑の直交ランプで固有値が二つになる。 / A red step and a transverse green ramp give two eigenvalues.
    row, col = np.ogrid[:32, :48]
    rgb = np.full((32, 48, 3), 0.5)
    rgb[..., 0] = 0.2 + 0.5 * np.clip(col + 0.5 - 20.25, 0, 1)
    rgb[..., 1] = 0.1 + 0.02 * row
    out = fs.apply(rgb, "edges_color_sub_pix_dizenzo")
    points, = out["cs"]
    direction, = out["direction"]
    strength, = out["strength"]
    assert len(points) == 32
    np.testing.assert_allclose(direction, 0, atol=1e-12)
    np.testing.assert_allclose(strength, 2 / np.sqrt(3), atol=1e-12)


@pytest.mark.parametrize("layout", ["gray", "one", "rgb", "rgba"])
def test_gray_layouts_match_and_fallback_stays_in_frame(layout):
    gray = np.random.default_rng(12).random((33, 46))
    image = {
        "gray": gray,
        "one": gray[..., None],
        "rgb": np.repeat(gray[..., None], 3, axis=2),
        "rgba": np.dstack((gray, gray, gray, np.ones_like(gray))),
    }[layout]
    want = fs.apply(gray, "edges_sub_pix", on_error="raise")
    got = fs.apply(image, "edges_color_sub_pix_dizenzo", on_error="raise")
    assert want["cs"] and len(got["cs"]) == len(want["cs"])
    gray_step = fs.apply(gray, GRAY, on_error="raise")
    bound = np.array(gray.shape) - 1
    assert len(got["cs"]) > 0
    for actual, expected, gray_points in zip(got["cs"], want["cs"], gray_step["cs"], strict=True):
        inside = ((expected >= 0) & (expected <= bound)).all(axis=1)
        np.testing.assert_array_equal(actual[inside], expected[inside])
        assert (actual >= 0).all() and (actual <= bound).all()
        np.testing.assert_array_equal(actual, gray_points)


def test_flat_picture_and_invalid_input():
    flat = np.broadcast_to([0.1, 0.5, 0.9], (16, 32, 3))
    out = fs.apply(flat, COLOR)
    assert [e["code"] for e in out.pop("reasons")] == ["no_contour"]
    assert out == {"shape": (16, 32), "cs": [], "direction": [], "strength": [], "snr": [],
                   "refined": [], "standard_error": []}
    assert not fs.apply(flat * 1e12, COLOR, on_error="raise")["cs"]
    for image in (flat[..., :2], flat[:0], np.full_like(flat, np.nan), flat - 1):
        with pytest.raises(ValueError, match=COLOR):
            fs.apply(image, COLOR)
    with pytest.raises(ValueError, match=GRAY):
        fs.apply(flat, GRAY, on_error="raise")
    assert not fs.apply(flat[..., 0], GRAY, on_error="raise")["cs"]


def step(shape, degrees, phase, sigma):
    angle = np.deg2rad(degrees)
    normal = np.array([np.sin(angle), np.cos(angle)])
    major = np.argmax(np.abs(normal))
    anchor = np.array(shape, dtype=float) // 2
    anchor[major] += phase
    offset = anchor @ normal
    area = gaussian_filter(half_plane_coverage(shape, normal, offset), sigma, mode="nearest")
    return area, normal, offset


@pytest.mark.parametrize("op", [COLOR, GRAY])
@pytest.mark.parametrize("phase", [0.13, 0.31, 0.5, 0.74])
def test_one_crossing_and_length_at_each_degree(op, phase):
    shape = (87, 117)
    for degrees in range(91):
        area, normal, offset = step(shape, degrees, phase, 0.72)
        image = 0.5 + (area[..., None] - 0.5) * [0.587, -0.299, 0.0] if op == COLOR else area
        points, = fs.apply(image, op, on_error="raise")["cs"]
        tangent = np.array([normal[1], -normal[0]])
        anchor = normal * offset
        axes = np.abs(tangent) > 1e-12
        sides = (np.array([[0, 0], np.array(shape) - 1])[:, axes] - anchor[axes]) / tangent[axes]
        start, stop = sides.min(axis=0).max(), sides.max(axis=0).min()
        ends = anchor + np.array([start, stop])[:, None] * tangent
        scan_axis = 0 if degrees <= 45 else 1
        lo, hi = np.sort(ends[:, scan_axis])
        crossings = int(np.floor(hi + 1e-9) - np.ceil(lo - 1e-9) + 1)
        assert len(points) == crossings, degrees
        length = np.linalg.norm(np.diff(points, axis=0), axis=1).sum()
        assert length == pytest.approx(stop - start, rel=0.01), degrees
        assert np.percentile(np.abs(points @ normal - offset), 95) < 0.02, degrees


def test_broad_blur_reaches_the_border_with_correct_signed_normal():
    area, normal, offset = step((87, 117), -46, 0.31, 2)
    image = 0.21 + 0.59 * area
    contour, = fs.apply(image, GRAY, on_error="raise")["cs"]
    result = fs.apply(image, COLOR, on_error="raise")
    np.testing.assert_array_equal(contour, result["cs"][0])
    np.testing.assert_allclose(result["direction"][0], np.deg2rad(-46), atol=0.002, rtol=0)
    np.testing.assert_allclose(contour @ normal, offset, atol=0.02, rtol=0)


@pytest.mark.parametrize("levels", [1, 2, 4, 8])
def test_noisy_gray_refines_the_edge_and_estimates_picture_noise(levels):
    sd = levels / 255
    area, normal, offset = step((87, 117), 43, 0.31, 0.72)
    image = 0.21 + 0.59 * area + np.random.default_rng(26).normal(0, sd, area.shape)
    old = fs.apply(image, "edges_sub_pix", on_error="raise")["cs"]
    new = fs.apply(image, GRAY, on_error="raise")
    after, = new["cs"]
    refined, = new["refined"]
    strength, = new["strength"]
    snr, = new["snr"]
    standard_error, = new["standard_error"]
    before = np.concatenate(old)
    np.testing.assert_array_equal(np.sort(np.rint(after[:, 0])), np.arange(len(area)))
    assert np.all(snr > 0)
    np.testing.assert_allclose(strength / snr, np.sqrt(12) * sd, rtol=0.1)
    assert np.count_nonzero(refined) > len(after) / 2
    assert np.all(np.isfinite(standard_error[refined]) & (standard_error[refined] > 0))
    error = after @ normal - offset
    old_error = before @ normal - offset
    assert abs(error.mean()) < 0.04
    assert np.percentile(abs(error), 95) < np.percentile(abs(old_error), 95)


def test_noisy_colour_step_on_a_lighting_ramp():
    area, normal, offset = step((96, 128), -37, 0.31, 1.2)
    rows = np.arange(len(area))[:, None, None] - (len(area) - 1) / 2
    noise = np.random.default_rng(139).normal(0, 2 / 255, (*area.shape, 3))
    rgb = 0.5 + (area[..., None] - 0.5) * [0.587, -0.299, 0.25] + rows * 0.3 / 255 + noise
    result = fs.apply(rgb, COLOR, on_error="raise")
    points, direction = np.concatenate(result["cs"]), np.concatenate(result["direction"])
    interior = (5 <= points[:, 0]) & (points[:, 0] < len(area) - 5)
    assert interior.sum() > 80
    error = points[interior] @ normal - offset
    assert abs(error.mean()) < 0.01
    assert np.percentile(abs(error), 95) < 0.04
    np.testing.assert_allclose(direction[interior], np.deg2rad(-37), atol=0.04, rtol=0)


@pytest.mark.parametrize("polarity", [-1, 1])
def test_close_parallel_edges_keep_both_legacy_contours(polarity):
    normal = np.array([0.0, 1.0])
    shape = (63, 67)
    first = half_plane_coverage(shape, normal, 31.25)
    second = half_plane_coverage(shape, normal, 34.25)
    image = gaussian_filter(0.2 + 0.25 * (first + polarity * second), 0.72)
    before = fs.apply(image, "edges_sub_pix", on_error="raise")["cs"]
    after = fs.apply(image, GRAY, on_error="raise")["cs"]
    assert len(after) == 2
    for c, want in zip(after, before, strict=True):
        np.testing.assert_array_equal(c, want)
    np.testing.assert_allclose(sorted(c[:, 1].mean() for c in after), [31.25, 34.25], atol=0.2)


def test_blurred_same_polarity_stairs_keep_the_old_p95():
    shape = (117, 129)
    normal = np.array([0.0, 1.0])
    errors = [[], []]
    for i, phase in enumerate([0.17, 0.37, 0.63, 0.83]):
        edges = shape[1] // 2 + 1 - phase + np.array([-1.5, 1.5])
        coverage = sum(half_plane_coverage(shape, normal, x) for x in edges) / 2
        noise = np.random.default_rng(3028 + i).standard_normal(shape) * (2 / 255)
        image = 0.205 + 0.59 * gaussian_filter(coverage, 2) + noise
        legacy = fs.apply(image, "edges_sub_pix", a=0.25, on_error="raise")
        result = fs.apply(image, GRAY, a=0.25, on_error="raise")
        assert result["cs"] and not np.concatenate(result["refined"]).any()
        assert np.isnan(np.concatenate(result["standard_error"])).all()
        for found, contour in zip(errors, (legacy, result), strict=True):
            points = np.concatenate(contour["cs"])
            interior = ((points >= 5) & (points <= np.array(shape) - 6)).all(axis=1)
            found.extend(abs(points[interior, 1, None] - edges).min(axis=1))
    assert min(map(len, errors)) > 100
    old_p95, new_p95 = (np.percentile(found, 95) for found in errors)
    assert new_p95 <= old_p95 + 0.01


def test_asymmetric_clipping_has_no_local_step_correction():
    area, _, _ = step((96, 128), 43, 0.31, 1.2)
    noise = np.random.default_rng(77).standard_normal(area.shape) * (2 / 255)
    image = (0.65 + 1.45 * (area - 0.5) + noise).clip(0, 1)
    legacy = fs.apply(image, "edges_sub_pix", on_error="raise")
    result = fs.apply(image, GRAY, on_error="raise")
    assert result["cs"] and not np.any(np.concatenate(result["refined"]))
    for pts, expected in zip(result["cs"], legacy["cs"], strict=True):
        np.testing.assert_array_equal(pts, expected)


@pytest.mark.parametrize("op", [GRAY, COLOR])
@pytest.mark.parametrize("rail, bounds", [(1, (0.18, 1.14)), (255, (-0.12, 0.78)), (65535, (0.18, 0.76)),
                                         (613.4, (0.13, 0.74))])
def test_rails_at_multiple_gains_require_a_tapered_plateau(op, rail, bounds):
    for degrees in (0, 23, 44, 71, 90):
        area, _, _ = step((69, 89), degrees, 0.41, 1.56)
        image = area if op == GRAY else 0.5 + (area[..., None] - 0.5) * [1, -0.41, 0.27]
        image = rail * np.clip((image - bounds[0]) / (bounds[1] - bounds[0]), 0, 1)
        if rail == 613.4:
            image += 46.7
        out = fs.apply(image, op, on_error="raise")
        assert out["cs"] and not np.concatenate(out["refined"]).any()
        assert np.isnan(np.concatenate(out["standard_error"])).any()


@pytest.mark.parametrize("op", [GRAY, COLOR])
def test_gain_preserves_positions_uncertainty_and_strength_units(op):
    area, _, _ = step((73, 93), -36, 0.37, 0.94)
    image = 0.19 + 0.59 * area if op == GRAY else 0.49 + (area[..., None] - 0.5) * [0.59, -0.35, 0.24]
    image += np.random.default_rng(410).normal(0, 2 / 255, image.shape)
    expected = fs.apply(image, op, on_error="raise")
    assert expected["cs"]
    for gain in (1e-12, 0.31, 1e12):
        out = fs.apply(image * gain, op, on_error="raise")
        for key in ("cs", "direction", "strength", "snr", "standard_error", "refined"):
            for actual, want in zip(out[key], expected[key], strict=True):
                np.testing.assert_allclose(actual / gain if key == "strength" else actual, want, atol=1e-10, rtol=1e-10)


def test_unavailable_point_error_can_flow_to_contour_ops():
    area, _, _ = step((45, 64), 0, 0.32, 1.35)
    edges = fs.apply(np.maximum(area - 0.3, 0), GRAY, on_error="raise")
    assert edges["cs"] and np.isnan(edges["standard_error"][0]).all()
    assert fs.apply(edges, "total_length", on_error="raise") == pytest.approx(area.shape[0] - 1)
    edges["cs"][0][0, 0] = np.nan
    with pytest.raises(ValueError, match="input contains NaN"):
        fs.apply(edges, "total_length", on_error="raise")


@pytest.mark.parametrize("op", [GRAY, COLOR])
def test_tiny_frame_keeps_edge_points_inside(op):
    area, _, _ = step((2, 7), 64, 0.39, 0.9)
    image = 0.16 + 0.61 * area if op == GRAY else 0.52 + (area[..., None] - 0.5) * [0.64, -0.32, 0.15]
    result = fs.apply(image, op, on_error="raise")
    points = np.concatenate(result["cs"])
    assert len(points) >= 3 and np.isfinite(points).all()
    assert (points >= 0).all() and (points <= np.array(area.shape) - 1).all()


def test_gray_pipeline_to_color_detector_and_nearby_wrong_sort():
    from engine import diagnose_stages
    from graphengine import FullseyeGraph

    image, _, _ = step((51, 57), 43, 0.31, 0.72)
    blurred = fs.apply(image, "gaussian", on_error="raise")
    direct = fs.apply(blurred, COLOR, on_error="raise")
    piped = fs.run_pipeline(image, ["gaussian", COLOR], on_error="raise")
    assert direct["cs"]
    for key in ("cs", "direction", "strength", "snr", "refined", "standard_error"):
        for actual, expected in zip(piped[key], direct[key], strict=True):
            np.testing.assert_array_equal(actual, expected)
    assert fs.explain_pipeline(["gaussian", COLOR], image.shape)["type_breaks"] == []
    assert diagnose_stages(["gaussian", COLOR]) == []
    graph = FullseyeGraph()
    graph.add("blur", "gaussian", ["$in"])
    graph.add("boundaries", COLOR, ["blur"])
    assert graph.validate() == []
    np.testing.assert_array_equal(graph.run(image, terminal="boundaries")["cs"][0], direct["cs"][0])
    with pytest.raises(ValueError, match="type mismatch at stage 2"):
        fs.run_pipeline(image, ["threshold", COLOR])


def test_finite_knobs_clamp_and_strict_knobs_refuse():
    image, _, _ = step((51, 57), 43, 0.31, 0.72)
    strict = fs.apply(image, COLOR, a=0, b=1, on_error="raise")
    clamped = fs.apply(image, COLOR, a=-0.1, b=1.03, on_error="fallback")
    assert strict["cs"]
    for actual, expected in zip(clamped["cs"], strict["cs"], strict=True):
        np.testing.assert_array_equal(actual, expected)
    with pytest.raises(ValueError, match="outside 0..1"):
        fs.apply(image, COLOR, a=-0.1, on_error="raise")
    with pytest.raises(ValueError, match="non-finite"):
        fs.apply(image, COLOR, a=np.nan, on_error="fallback")


@pytest.mark.parametrize("gain", [2 ** -32, 0.99e-8 / 4, 1.01e-8 / 4])
def test_relative_threshold_retains_small_resolved_step(gain):
    image = np.broadcast_to(0.25 + gain * np.clip(np.arange(37) - 18, 0, 1), (23, 37))
    points, = fs.apply(image, COLOR, on_error="raise")["cs"]
    np.testing.assert_allclose(points, np.column_stack((np.arange(23), np.full(23, 18.5))), atol=1e-9)


def test_catalog_serves_the_bilingual_contract_before_regeneration():
    from fullseye.mcp.catalog import Catalog

    result = Catalog.load().help(COLOR)
    assert result["found"] and result["body"]
    assert "孤立した直線段差" in result["body"] and "relative to the image maximum" in result["body"]
    assert "standard_error" in result["body"] and "held-out photos" in result["body"]


def test_a_contour_with_nan_from_elsewhere_is_refused_as_before():
    """段差の op の出力だけが NaN の誤差を持てる。 / Only the output of the step operators may hold NaN errors."""
    other = dict(shape=(2, 2), cs=[np.zeros((1, 2))], standard_error=[np.array([np.nan])])
    with pytest.raises(ValueError, match="non-finite"):
        fs.apply(other, "length_xld", on_error="raise", show=False)
    image = np.zeros((40, 40))
    image[:, 20:] = 1.0
    own = fs.apply(image, "edges_sub_pix_step", on_error="raise", show=False)
    assert np.isnan(np.concatenate(own["standard_error"])).any()
    assert fs.apply(own, "length_xld", on_error="raise", show=False) > 30
