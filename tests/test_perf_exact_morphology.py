import numpy as np
import pytest
from scipy import ndimage

import fast
import ops


@pytest.mark.parametrize("new,old", [
    (ops._open_g, ndimage.grey_opening), (ops._close_g, ndimage.grey_closing),
    (ops._erode_g, ndimage.grey_erosion), (ops._dilate_g, ndimage.grey_dilation),
])
@pytest.mark.parametrize("without_cv2", [False, True])
def test_flat_morphology_matches_scipy(monkeypatch, new, old, without_cv2):
    monkeypatch.setenv("FULLSEYE_FILTERS_BACKEND", "python")
    if without_cv2:
        monkeypatch.setattr(fast, "_HAS_CV2", False)
    rng = np.random.default_rng(1312)
    for i in range(28):
        image = rng.standard_normal((71 + i % 7, 81))
        if i == 0:
            image = image[:0]
        elif i == 1:
            image = image[:1, :1]
        elif i == 2:
            image[4, 6] = np.nan
        elif i == 3:
            image[4, 6] = -np.inf
        elif i == 4:
            image = image.astype(">f8")
        elif i == 5:
            image = image[::-1, ::-1]
        elif i == 6:
            image[1::2, :30] = -0.0
            image[::2, :30] = 0.0
        elif i == 7:
            image = (image > 0).astype(float)
        if i % 3 == 0:
            image.setflags(write=False)
        a, b = (i % 4) / 4, 0.5 if i < 24 else rng.uniform(0.5, 1.0)
        k = 3 + 2 * (i % 4)
        footprint = ops._se(b, k)
        expected = old(image, size=k) if footprint is None else old(image, footprint=footprint)
        actual = new(image, a, b)
        assert actual.dtype == expected.dtype
        np.testing.assert_array_equal(actual.view(np.uint64), expected.view(np.uint64))
