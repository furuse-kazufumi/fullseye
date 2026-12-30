# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Pixel-centre sampling of regions / 領域の画素中心サンプリング。"""
import numpy as np
import pytest

import backends_auto as auto
import ops
from backend_safe import events_since, mark


def test_only_a_shape_without_an_axis_is_reported():
    """Equal second moments leave no axis; a disc between the pixels keeps its measured angle. / 等方な形だけを知らせる。"""
    yy, xx = np.ogrid[:100, :140]
    centred, between = np.hypot(yy - 47, xx - 88) <= 21.2, np.hypot(yy - 47.3, xx - 88.6) <= 21.2
    start = mark()
    assert ops.RT["orientation_region"](centred, 0.5, 0.5) == 0.5
    assert ops.RT["elliptic_axis"](centred, 0.5, 0.5)[2] == pytest.approx(np.pi / 4)
    assert [e["name"] for e in events_since(start)] == ["orientation_region", "elliptic_axis"]
    start = mark()
    measured = auto._region_props(between).orientation + np.pi / 2
    assert ops.RT["orientation_region"](between, 0.5, 0.5) == pytest.approx(measured / np.pi)
    assert ops.RT["elliptic_axis"](between, 0.5, 0.5)[2] == pytest.approx(measured - np.pi if measured > np.pi / 2 else measured)
    assert events_since(start) == []


def test_the_help_states_how_far_the_angle_of_a_nearly_round_shape_can_be_off():
    """Half axes 10 and 10.5 px: about one angle in 20 is off by more than 10 degrees. / help の数を確かめる。"""
    rng = np.random.default_rng(0)
    yy, xx = np.mgrid[:40, :40]
    off = []
    for _ in range(400):
        turn, (y0, x0) = rng.uniform(0, np.pi), rng.uniform(19, 21, 2)
        u = (xx - x0) * np.cos(turn) + (yy - y0) * np.sin(turn)
        v = (yy - y0) * np.cos(turn) - (xx - x0) * np.sin(turn)
        got = ops.RT["orientation_region"]((u / 10.5) ** 2 + (v / 10) ** 2 <= 1, 0.5, 0.5) * np.pi
        off.append(abs((-turn - got + np.pi / 2) % np.pi - np.pi / 2))
    assert 0.02 < np.mean(np.degrees(off) > 10) < 0.1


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
