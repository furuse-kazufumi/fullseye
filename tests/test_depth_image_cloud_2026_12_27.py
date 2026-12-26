# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The surface search on a depth image puts the cloud where the camera saw it, without stray warnings."""
import warnings

import numpy as np
import pytest

import matching3d


def test_empty_pixels_are_silent_and_the_centre_is_used():
    depth = np.zeros((240, 320))
    depth[100:141, 140:181] = 300.0
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        cloud = matching3d._depth_image_cloud(depth, 500.0, 0.1, 160, 120, "test")
    assert cloud.shape == (41 * 41, 3)
    assert cloud.mean(0) == pytest.approx([0, 0, 300], abs=1e-9)
    assert np.ptp(cloud[:, 0]) == pytest.approx(40 * 300 / 500, rel=1e-9)
