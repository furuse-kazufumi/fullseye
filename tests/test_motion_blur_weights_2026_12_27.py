"""iv_motion_deblur assumes uniform motion.

Truth: the length of the line inside each pixel (exact overlap of two intervals), and a simulated exposure."""
import numpy as np
import pytest

from backends_inverse import _motion_psf, iv_motion_deblur


@pytest.mark.parametrize("length", range(3, 14))
def test_weight_is_the_line_length_in_the_pixel(length):
    k = _motion_psf(length, 0.0)
    x = np.arange(k.shape[1]) - k.shape[1] // 2
    overlap = np.clip(np.minimum(x + 0.5, length / 2.0) - np.maximum(x - 0.5, -length / 2.0), 0.0, None) / length
    assert np.abs(k[k.shape[0] // 2] - overlap).max() < 1e-12
    assert np.abs(_motion_psf(length, 90.0)[:, k.shape[0] // 2] - overlap).max() < 1e-12


def test_exposure_during_uniform_motion_is_undone():
    sharp = np.full((40, 120), 0.2)
    sharp[:, 50:56] = 0.8                                      # a bar; it moves over 5 pixels
    blurred = np.mean([np.roll(sharp, s, 1) for s in range(-2, 3)], axis=0)
    got = iv_motion_deblur(blurred, 0.2, 0.0)
    rms = lambda z: float(np.sqrt(((z - sharp) ** 2).mean()))
    assert rms(got) < 0.5 * rms(blurred)
