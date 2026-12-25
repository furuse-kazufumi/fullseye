"""sk_tv_bregman on an image with a side of 1: the input's shape, no memory from outside the image."""
import numpy as np
import pytest

pytest.importorskip("skimage.restoration")

import fullseye

SHAPES = [(1, 1), (1, 2), (2, 1), (1, 7), (7, 1), (1, 31), (31, 1), (1, 200)]


def _op(x, a=0.5):
    return np.asarray(fullseye.apply(x, "sk_tv_bregman", a=a, b=0.5, on_error="raise"))


@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.parametrize("a", [0.0, 0.5, 1.0])
def test_a_constant_image_keeps_its_shape_and_value(shape, a):
    y = _op(np.full(shape, 0.3), a)
    assert y.shape == shape
    np.testing.assert_allclose(y, 0.3, rtol=0, atol=1e-9)


@pytest.mark.parametrize("shape", SHAPES)
def test_the_result_is_repeatable_and_smooths(shape):
    x = np.random.default_rng(1225).random(shape)
    y = _op(x)
    assert y.shape == shape
    for _ in range(5):
        np.random.default_rng(1).random(4096)      # other contents in freed memory
        np.testing.assert_array_equal(_op(x), y)
    assert x.min() - 1e-9 <= y.min() and y.max() <= x.max() + 1e-9
    assert np.ptp(y) <= np.ptp(x)


def test_other_images_are_scikit_images_result():
    from skimage import restoration
    for shape in ((2, 2), (2, 9), (40, 33)):
        x = np.random.default_rng(3).random(shape)
        np.testing.assert_array_equal(_op(x), np.clip(restoration.denoise_tv_bregman(x, weight=5.0), 0, 1))
