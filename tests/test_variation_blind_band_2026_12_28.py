"""The warning "no defect can be flagged" goes by what a photo can show: is there a brightness outside the band?"""
import warnings

import numpy as np
import pytest

from inspection import compare_variation_model


def _blind(image, model, **k):
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        compare_variation_model(image, model, **k)
    return any("no defect can be" in str(x.message) for x in w)


@pytest.mark.parametrize("scale, kind", [(1.0, np.float64), (255.0, np.float64), (255.0, np.uint8), (65535.0, np.uint16)])
def test_dark_photo_can_show_bright_defects(scale, kind):
    model = {"mean": np.full((20, 20), 0.02 * scale), "std": np.full((20, 20), 0.01 * scale), "n": 30}
    photo = np.full((20, 20), 0.02 * scale)
    photo[5, 5] = scale                                        # tells the scale of a photo in floats
    assert not _blind(photo.astype(kind), model)


def test_dark_uint8_photo_without_any_bright_pixel():
    model = {"mean": np.full((20, 20), 5.0), "std": np.full((20, 20), 3.0), "n": 30}
    assert not _blind(np.full((20, 20), 5, np.uint8), model)


@pytest.mark.parametrize("scale", [1.0, 255.0])
def test_band_over_everything_is_still_named(scale):
    model = {"mean": np.full((20, 20), 0.5 * scale), "std": np.full((20, 20), 0.2 * scale), "n": 30}
    photo = np.full((20, 20), 0.5 * scale)
    assert _blind(photo, model)                                # 0.5 +- 0.6
    model["std"] = model["std"] * 0.8                          # 0.5 +- 0.48
    assert not _blind(photo, model)
