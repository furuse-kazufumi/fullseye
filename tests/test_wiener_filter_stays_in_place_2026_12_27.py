"""wiener_filter / wiener_filter_ni: the restored image stays where the input was.

Truth: a PSF whose spectrum has no zeros can be undone. Without noise the filter must give back the ORIGINAL image,
pixel for pixel. The PSF is not symmetric, so a flipped or displaced answer cannot pass."""
import numpy as np
import pytest
from scipy import ndimage

import color_pca
import filters_freq

PSF = np.outer([1.0, 7.0, 2.0], [0.0, 1.0, 8.0, 2.0, 0.0]) / 110.0


@pytest.mark.parametrize("fn", [filters_freq.wiener_filter, color_pca.wiener_filter_ni])
def test_gives_back_the_original(fn):
    sharp = np.random.default_rng(1).random((31, 40))
    blurred = ndimage.convolve(sharp, PSF, mode="wrap")        # PSF centre = middle pixel
    assert np.abs(fn(blurred, PSF, noise=1e-12) - sharp).max() < 1e-6


def test_one_pixel_psf_changes_nothing():
    x = np.random.default_rng(2).random((16, 16))
    assert np.abs(filters_freq.wiener_filter(x, [[1.0]], noise=0.0) - x).max() < 1e-12
