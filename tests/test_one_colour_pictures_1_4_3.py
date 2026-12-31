"""A picture of one level has no region, and a colour picture of one level is treated like any other colour picture.

``segment_image_mser``, ``sk_chan_vese`` and ``sk_niblack`` marked hundreds of pixels in an empty grey picture. The shortcut
that ends this must not come before the check of the channels: for a while a plain colour picture gave (H, W, 3) zeros without
a word. / 一色の灰色の絵は空の領域。カラーは一色でも、ふつうのカラーと同じ断り・知らせ・形にする。
"""
import warnings

import numpy as np
import pytest

import fullseye
from lazy_optional import module_available

NEEDS = {"segment_image_mser": ("cv2", "skimage"), "sk_chan_vese": ("skimage",), "sk_niblack": ("skimage",)}
SHAPES = {"grey": (40, 48), 1: (40, 48, 1), 2: (40, 48, 2), 3: (40, 48, 3), 4: (40, 48, 4)}


def _answer(picture, name, policy):
    """Shape and dtype or the error, and the kinds of notices / 形と型(か例外)と、知らせの種類。"""
    fullseye.clear_fallbacks(reset_warnings=True)
    with warnings.catch_warnings(record=True) as told:
        warnings.simplefilter("always")
        try:
            value = np.asarray(fullseye.apply(picture, name, on_error=policy))
            result = value.shape, str(value.dtype)
        except ValueError as exc:
            value, result = None, ("ValueError", str(exc))
    return value, result, {w.category.__name__ for w in told if "ullseye" in w.category.__name__}


def test_the_noise_estimate_of_a_plain_colour_picture_is_still_told_like_any_other():
    pytest.importorskip("skimage")
    pytest.importorskip("pywt")
    for channels in (3, 4):
        plain = _answer(np.full(SHAPES[channels], 0.3), "xsk3_estimate_sigma", "raise")
        assert 0 < plain[0] < 1e-20 and plain[2] == {"FullseyeFallbackWarning"}, plain         # as in 1.4.2
    grey = _answer(np.full(SHAPES["grey"], 0.3), "xsk3_estimate_sigma", "raise")
    assert grey[0] == 0 and not grey[2]


@pytest.mark.parametrize("policy", ["raise", "fallback"])
@pytest.mark.parametrize("name", NEEDS)
def test_a_plain_picture_has_no_region_and_channels_are_not_skipped(name, policy):
    for package in NEEDS[name]:
        if not module_available(package):
            pytest.skip(package + " is not installed")
    noise = np.random.default_rng(1)
    for level in (0.0, 0.3, 0.5, 1.0):
        value, result, told = _answer(np.full(SHAPES["grey"], level), name, policy)
        assert result == ((40, 48), "float64") and not value.any() and not told, (level, result, told)
    assert _answer(noise.random(SHAPES["grey"]), name, policy)[0].any()
    for channels in (1, 2, 3, 4):
        _, plain, plain_told = _answer(np.full(SHAPES[channels], 0.4), name, policy)
        _, other, other_told = _answer(noise.random(SHAPES[channels]), name, policy)
        assert plain == other and plain_told == other_told, (channels, plain, other, plain_told, other_told)
        if name != "sk_niblack":                              # refuses channels; a fallback says so and is a grey-sized picture
            assert plain[0] == "ValueError" if policy == "raise" else plain[0] == (40, 48) and plain_told, (channels, plain)
