"""The edge-blur cap of detect_shapes is 1/8 of the short side (review 078, R121_SHAPE-07, m04)."""
import math

import numpy as np

import shapefeat as S


def _blurred_disc(n, radius, sd):
    yy, xx = np.mgrid[0:n, 0:n]
    r = np.hypot(yy - n / 2, xx - n / 2)
    return 0.5 * (1.0 - np.vectorize(math.erf)((r - radius) / (math.sqrt(2.0) * sd)))


def test_a_disc_blurred_past_an_eighth_of_the_short_side_is_a_gradient_not_a_shape():
    assert S.detect_shapes(_blurred_disc(256, 70, 45))["shapes"] == []       # 1/8 of 256 = 32 px


def test_a_disc_blurred_within_the_cap_is_still_a_circle():
    shapes = S.detect_shapes(_blurred_disc(256, 70, 10))["shapes"]
    assert len(shapes) == 1 and shapes[0]["type"] == "circle"
