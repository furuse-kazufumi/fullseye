import numpy as np
import pytest

from stereo import (
    disparity_census,
    disparity_confidence,
    disparity_map,
    disparity_subpixel,
)


def _pair_with_one_missing_pixel():
    rng = np.random.default_rng(0)
    left = rng.random((16, 32))
    right = np.zeros_like(left)
    right[:, 3:] = left[:, :-3]
    left[8, 16] = np.nan
    return left, right


@pytest.mark.parametrize("fn", [disparity_map, disparity_subpixel, disparity_census])
def test_stereo_matchers_preserve_nonfinite_input_as_invalid_disparity(fn):
    left, right = _pair_with_one_missing_pixel()
    out = fn(left, right, max_disp=8)
    assert np.isnan(out[8, 16])


def test_stereo_confidence_is_zero_at_a_nonfinite_input_pixel():
    left, right = _pair_with_one_missing_pixel()
    out = disparity_confidence(left, right, max_disp=8)
    assert out[8, 16] == 0.0


@pytest.mark.parametrize("fn", [disparity_map, disparity_subpixel,
                                 disparity_census, disparity_confidence])
def test_stereo_matchers_reject_an_image_with_no_finite_pixels(fn):
    left, right = _pair_with_one_missing_pixel()
    left[:] = np.nan
    with pytest.raises(ValueError, match="no finite pixel"):
        fn(left, right, max_disp=8)
