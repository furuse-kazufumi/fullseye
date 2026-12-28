"""Regression tests for colour-only edge geometry / 色だけで見える境界の回帰試験。"""

import numpy as np
import pytest
from scipy.ndimage import gaussian_filter

import fullseye as fs
from examples.colour_subpixel_edge import half_plane_coverage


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
    assert contour["shape"] == rgb.shape[:2]
    np.testing.assert_array_equal(points[:, 0], np.arange(32))
    np.testing.assert_allclose(points[:, 1], boundary, atol=0.1)
    np.testing.assert_allclose(direction, np.zeros(32), atol=1e-12)
    # Sobel: 両隣の面積差は 1、行の重みの和は 4。 / The peak spans a unit step with Sobel row weights summing to 4.
    np.testing.assert_allclose(strength, 4 * np.linalg.norm(change) / np.sqrt(3), atol=1e-12)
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
def test_gray_geometry_matches_legacy_bit_for_bit(layout):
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
    for actual, expected in zip(got["cs"], want["cs"]):
        np.testing.assert_array_equal(actual, expected)


def test_flat_picture_and_invalid_input():
    op = "edges_color_sub_pix_dizenzo"
    flat = np.broadcast_to([0.1, 0.5, 0.9], (16, 32, 3))
    assert fs.apply(flat, op) == {"shape": (16, 32), "cs": [], "direction": [], "strength": []}
    for image in (flat[..., :2], flat[:0], np.full_like(flat, np.nan), flat + 1):
        with pytest.raises(ValueError, match=op):
            fs.apply(image, op)
    with pytest.raises(ValueError, match=f"{op}: a must be"):
        fs.apply(flat, op, a=-0.1)
