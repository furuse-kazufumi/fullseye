# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Pixel-centre sampling of regions / 領域の画素中心サンプリング。"""
import numpy as np
import pytest

import backends_auto as auto
import ops
from backend_safe import events_since, mark


def _polygon(y, x, sides, radius, phase):
    """Regular polygon of given circumradius / 外接円半径から正多角形を作る。"""
    normals = phase + np.arange(sides) * (2 * np.pi / sides)
    return np.logical_and.reduce([
        y * np.sin(a) + x * np.cos(a) <= radius * np.cos(np.pi / sides)
        for a in normals
    ])


@pytest.mark.parametrize("sides", [0, 4, 5, 7, 12])
def test_isotropic_outlines_at_subpixel_centres(sides):
    yy, xx = np.ogrid[:100, :140]
    y, x = yy - 47.3, xx - 88.6
    region = np.hypot(y, x) <= 21.2 if sides == 0 else _polygon(y, x, sides, 21.2, 0.347)
    measured = auto._region_props(region).orientation + np.pi / 2
    start = mark()
    assert ops.RT["orientation_region"](region, 0.5, 0.5) == pytest.approx(measured / np.pi)
    axes = ops.RT["elliptic_axis"](region, 0.5, 0.5)
    assert axes[2] == pytest.approx(measured - np.pi if measured > np.pi / 2 else measured)
    assert [e["name"] for e in events_since(start)] == ["orientation_region", "elliptic_axis"]


@pytest.mark.parametrize("ratio", [1.01, 1.03, 1.3])
def test_resolved_ellipse_keeps_the_old_angle_bits(ratio):
    yy, xx = np.ogrid[-64:65, -64:65]
    y, x = yy - 0.3, xx - 0.6
    angle = 0.477
    major = x * np.cos(angle) - y * np.sin(angle)
    minor = x * np.sin(angle) + y * np.cos(angle)
    region = (major / 60) ** 2 + (minor / (60 / ratio)) ** 2 <= 1
    old = np.float64((auto._region_props(region).orientation + np.pi / 2) / np.pi)
    assert abs(old * np.pi - angle) < np.deg2rad(2)
    assert np.float64(ops.RT["orientation_region"](region, 0.5, 0.5)).tobytes() == old.tobytes()


def test_tables_report_missing_directions_for_a_sampled_disc():
    from contourfeat import contour_features
    from objtable import object_table

    yy, xx = np.ogrid[:100, :140]
    mask = np.hypot(yy - 47.3, xx - 88.6) <= 21.2
    names = ["orientation_deg", "direction_deg", "phi", "orientation", "rect_angle_deg", "rect2_phi", "phi_gray"]
    table = object_table(mask.astype(np.int32), image=mask.astype(float), features=names)
    contour = ops.RT["gen_contour_region_xld"](mask, 0.5, 0.5)
    xld = contour_features(contour, ["orientation_deg", "rect_angle_deg", "line_angle_deg"])
    assert np.isnan(table["phi"][0])
    for name in names:
        assert np.isnan(table[name][0]), name
        assert table["missing"][name][0]["labels"].tolist() == [1]
    assert all(np.isnan(xld[k][0]) for k in xld)


@pytest.mark.parametrize("device", ["cpu", "cuda"])
def test_label_backend_uses_the_same_fallback_and_angle_bits(device):
    torch = pytest.importorskip("torch")
    if device == "cuda" and not torch.cuda.is_available():
        pytest.skip("CUDA unavailable")
    from accel_label import table

    yy, xx = np.ogrid[-36:37, -36:37]
    y, x = yy - 0.3, xx - 0.6
    disc = np.hypot(y, x) <= 21.2
    bar = (abs(x + y / 2) <= 4) & (abs(y - x / 2) <= 24)
    masks = np.stack((disc, bar))
    t = torch.as_tensor(masks[:, None], dtype=torch.float64, device=device)
    for name in ("orientation_region", "elliptic_axis"):
        run = table()["lbl_" + name][0]
        result = run(t, 0.5, 0.5, device)
        want = [ops.RT[name](m, 0.5, 0.5) for m in masks]
        assert np.asarray(result).tobytes() == np.asarray(want).tobytes()


def test_standalone_c_codegen_marks_orientation_as_unsupported():
    from codegen import _OPMAP

    assert _OPMAP["orientation_region"].c_stmt is None
    assert _OPMAP["elliptic_axis"].c_stmt is None
