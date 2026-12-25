"""R135 NLM-SHAPE: sk_nlm returns an image of the input's shape.

scikit-image's denoise_nl_means drops an axis of length 1, so a 1 x 31 image
came back with shape (31,) and a 1 x 1 image with shape ().
"""
import numpy as np
import pytest

pytest.importorskip("skimage.restoration")

import fullseye


@pytest.mark.parametrize("shape", [(1, 31), (31, 1), (1, 1), (2, 7), (9, 8)])
def test_sk_nlm_keeps_the_shape(shape):
    x = np.random.default_rng(1225).random(shape)
    y = np.asarray(fullseye.apply(x, "sk_nlm", a=0.5, b=0.5, on_error="raise"))
    assert y.shape == shape


def test_sk_nlm_values_are_those_of_scikit_image():
    from skimage import restoration
    x = np.random.default_rng(7).random((1, 31))
    y = np.asarray(fullseye.apply(x, "sk_nlm", a=0.5, b=0.5, on_error="raise"))
    want = restoration.denoise_nl_means(x, patch_size=5, h=0.02 + 0.2 * 0.5)
    np.testing.assert_array_equal(y.ravel(), np.ravel(want))
