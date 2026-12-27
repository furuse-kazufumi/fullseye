"""create / compare_variation_model: the cases that flag the whole image are warned about; the masks are the same as
before (R094 item 2)."""
import math
import warnings

import numpy as np
import pytest

import inspection as I

H, W = 64, 80
RR, CC = np.mgrid[0:H, 0:W].astype(float)


def _part(gain=1.0, dc=0.0):
    plate = np.clip(np.minimum(24 - np.abs(RR - 32), 30 - np.abs(CC - 40 - dc)) + 0.5, 0, 1)
    return gain * (0.2 + 0.6 * plate)


def _good(n, seed=0):
    rng = np.random.default_rng(seed)
    return [_part(dc=rng.normal(0, 0.1)) + rng.normal(0, 0.01, (H, W)) for _ in range(n)]


def _old_mask(img, model, k=3.0):
    return (np.abs(img - model["mean"]) > k * model["std"] + 1e-6).astype(np.float64)


def test_a_model_without_n_gives_the_masks_of_before():
    m = I.create_variation_model(_good(10))
    assert m["n"] == 10
    m = {"mean": m["mean"], "std": m["std"]}
    for img in (_part() + np.random.default_rng(5).normal(0, 0.01, (H, W)), _part(gain=1.1), _part(dc=1.0)):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            assert np.array_equal(I.compare_variation_model(img, m), _old_mask(img, m))
            ext = I.compare_ext_variation_model(img, m, abs_thresh=0.05)
        assert np.array_equal(ext, ((np.abs(img - m["mean"]) > 3 * m["std"] + 1e-6)
                                    & (np.abs(img - m["mean"]) > 0.05)).astype(np.float64))


def test_a_good_image_against_enough_good_images_gives_no_warning():
    m = I.create_variation_model(_good(30))
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        I.compare_variation_model(_part() + np.random.default_rng(7).normal(0, 0.01, (H, W)), m)


def test_other_lighting_is_named():
    m = I.create_variation_model(_good(30))
    with pytest.warns(RuntimeWarning, match=r"\+10 % brighter"):
        I.compare_variation_model(_part(gain=1.1), m)
    with pytest.warns(RuntimeWarning, match=r"-10 % brighter"):
        I.compare_ext_variation_model(_part(gain=0.9), m)


def test_a_model_without_spread_is_named():
    with pytest.warns(RuntimeWarning, match="do not vary"):
        I.create_variation_model([_part()] * 5)


def test_a_misaligned_image_is_named():
    m = I.create_variation_model(_good(30))
    with pytest.warns(RuntimeWarning, match="not aligned"):
        I.compare_variation_model(np.roll(_part(), 6, axis=1) + np.random.default_rng(8).normal(0, 0.01, (H, W)), m)
