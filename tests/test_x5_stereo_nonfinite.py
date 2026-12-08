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


@pytest.mark.parametrize("fn", [disparity_map, disparity_subpixel, disparity_confidence])
@pytest.mark.parametrize("block", [4, 8])
def test_stereo_accepts_even_positive_block_sizes(fn, block):
    """Even positive windows remain compatible / 偶数の正の窓幅も互換とする。"""
    left = np.tile(np.linspace(0.0, 1.0, 32), (16, 1))
    right = np.roll(left, 3, axis=1)
    out = fn(left, right, max_disp=8, block=block)
    assert out.shape == left.shape
    assert np.isfinite(out).all()


@pytest.mark.parametrize("block", [0, -1, 4.5, 33])
def test_stereo_rejects_nonpositive_nonintegral_or_oversized_blocks(block):
    """Invalid windows fail closed / 不正な窓幅は明示的に拒否する。"""
    left = np.zeros((16, 32), dtype=float)
    right = left.copy()
    with pytest.raises(ValueError, match="block"):
        disparity_map(left, right, max_disp=1, block=block)


@pytest.mark.parametrize("fn", [disparity_map, disparity_subpixel,
                                 disparity_census, disparity_confidence])
def test_stereo_matchers_reject_an_image_with_no_finite_pixels(fn):
    left, right = _pair_with_one_missing_pixel()
    left[:] = np.nan
    with pytest.raises(ValueError, match="no finite pixel"):
        fn(left, right, max_disp=8)
