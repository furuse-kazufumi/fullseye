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
    measured = fs.apply(mask.astype(float), "orientation_region", on_error="raise")
    axes = fs.apply(mask.astype(float), "elliptic_axis", on_error="raise")
    assert measured == pytest.approx(expected / math.pi, rel=2.3e-10)
    assert axes[2] == pytest.approx(expected, rel=2.3e-10)
