import warnings

import numpy as np
import pytest
from scipy import ndimage

import fast
import fullseye


def _previous_median(image, a, b):
    size = (3, 5, 7, 9)[min(3, int(a * 4))]
    mode = "reflect" if b <= 0.5 else ("nearest", "constant", "wrap")[min(2, int((b - 0.5) * 6))]
    return ndimage.median_filter(image.astype(np.float64) / 255.0, size=size, mode=mode)


@pytest.mark.parametrize("without_cv2", [False, True])
def test_byte_median_matches_previous_rank_selection(monkeypatch, without_cv2):
    monkeypatch.setenv("FULLSEYE_FILTERS_BACKEND", "python")
    if without_cv2:
        monkeypatch.setattr(fast, "_HAS_CV2", False)
    rng = np.random.default_rng(1312)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", fullseye.FullseyeFallbackWarning)
        for i in range(32):
            height, width = rng.integers(64, 101, size=2)
            image = rng.integers(0, 256, (height, 2 * width), dtype=np.uint8)[:, ::2]
            if i in (0, 14):
                image = image[:1, :1]
            if i in (4, 18):
                image = image[:1, :]
            if i % 4 == 1:
                image = (image > 128).astype(np.uint8) * 255
            if i % 2 == 0:
                image.setflags(write=False)
            a = [0.0, 0.25, 0.5, 1.0][i % 4]
            b = [0.5, 0.6, 0.75, 1.0][(i // 4) % 4]
            expected = _previous_median(image, a, b)
            for actual in (fullseye.apply(image, "median", a, b, on_error="fallback", fast=False),
                           fullseye.run_pipeline(image, [("median", a, b)], on_error="fallback", fast=False)):
                assert actual.dtype == expected.dtype
                np.testing.assert_array_equal(actual.view(np.uint64), expected.view(np.uint64))


def test_byte_median_can_warn_or_refuse_integer_input():
    image = np.array([[1, 9], [200, 255]], dtype=np.uint8)
    with pytest.warns(fullseye.FullseyeFallbackWarning, match="uint8 -> float64"):
        fullseye.apply(image, "median", on_error="warn", fast=False)
    with pytest.raises(ValueError, match="got dtype uint8"):
        fullseye.apply(image, "median", on_error="raise", fast=False)
