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
