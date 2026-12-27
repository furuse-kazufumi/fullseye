"""R087, 11 findings, item 05: varmodel_score says when a good image no longer fits the model as a whole.

The declared false-alarm rate holds for images taken as the model's were. A light that changes by 5 % across a good part
flags 5.4 % of its pixels against a declared 0.1 %, and the score said nothing. It now returns ``z_trend`` (a plane
fitted to z on the in-band pixels) and warns above 1 sigma when the count is off too; a local defect does not move the plane.
"""
import warnings

import numpy as np
import pytest

pytest.importorskip("scipy")
import varmodel as V

S, H, W = 0.01, 64, 64
yy, xx = np.mgrid[0:H, 0:W]
BASE = 0.5 + 0.2 * np.sin(xx / 5.0) * np.cos(yy / 7.0)
DRIFT = (xx / (W - 1) - 0.5) * 2.0


def _lot(seed, n, gain):
    return BASE * (1.0 + gain * DRIFT) + np.random.default_rng(seed).normal(0.0, S, (n, H, W))


@pytest.fixture(scope="module")
def model():
    return V.varmodel_fit(_lot(1, 20, 0.0), far=1e-3)


def test_a_good_image_of_the_same_lot_is_silent(model):
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        r = V.varmodel_score(_lot(5, 1, 0.0)[0], model, align="translate")
    assert r["z_trend"] < 0.2


def test_a_new_light_warns_that_far_does_not_hold(model):
    with pytest.warns(RuntimeWarning, match="does not hold"):
        r = V.varmodel_score(_lot(5, 1, 0.05)[0], model, align="translate")
    assert r["z_trend"] > 2.0 and r["n_exceed"] > 10 * r["expected_false"]


def test_a_local_defect_does_not_move_the_plane(model):
    img = _lot(7, 1, 0.0)[0]
    img[20:40, 20:40] += 0.05
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        r = V.varmodel_score(img, model, align="translate")
    assert r["n_exceed"] > 300 and r["z_trend"] < 0.2


def test_a_large_trend_with_the_declared_count_does_not_warn(model):
    # an image that sits between 1 and 3 sigma as a whole but has no more pixels out of band than declared
    mid = np.asarray(model["center"], float)
    img = mid + 1.5 * np.asarray(model["spread"], float)
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        r = V.varmodel_score(img, model, align="check")
    assert r["z_trend"] > 1.0 and r["n_exceed"] == 0
