"""Pixels that cannot be read (NaN, infinite) must not come back as "no difference" from the variation-model compare."""
import warnings

import numpy as np
import pytest

from inspection import compare_ext_variation_model, compare_variation_model, create_variation_model

COMPARES = [compare_variation_model, compare_ext_variation_model]
HOLE = np.s_[18:24, 30:38]                                     # 48 pixels


def _good():
    y, x = np.ogrid[:48, :64]
    centre = np.where((y >= 12) & (y < 35) & (x >= 16) & (x < 49), 0.6875, 0.1875)
    return centre, [centre + d / 256 for d in [-1, 1] * 5]


def _run(f, *a, **k):
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        out = f(*a, **k)
    return out, [str(x.message) for x in w]


@pytest.mark.parametrize("compare", COMPARES)
@pytest.mark.parametrize("bad", [np.nan, np.inf, -np.inf])
def test_unreadable_pixels_in_the_photo_are_not_clean(compare, bad):
    centre, good = _good()
    photo = centre.copy()
    photo[HOLE] = bad
    photo[2, 3] += 0.25                                        # one real defect elsewhere
    want = np.zeros(centre.shape)
    want[HOLE] = 1
    want[2, 3] = 1
    out, notes = _run(compare, photo, create_variation_model(good))
    assert np.array_equal(out, want)
    assert len(notes) == 1 and "48 of 3072 pixels were not inspected" in notes[0] and "1 are flagged" in notes[0]


@pytest.mark.parametrize("compare", COMPARES)
def test_unreadable_pixels_in_one_good_photo_are_not_clean(compare):
    centre, good = _good()
    good[4] = good[4].copy()
    good[4][HOLE] = np.nan
    model, notes = _run(create_variation_model, good)
    assert len(notes) == 1 and "48 of 3072" in notes[0]
    out, notes = _run(compare, centre, model)
    want = np.zeros(centre.shape)
    want[HOLE] = 1
    assert np.array_equal(out, want)
    assert any("48 of 3072 pixels were not inspected" in n for n in notes)


@pytest.mark.parametrize("compare", COMPARES)
def test_a_photo_with_nothing_readable(compare):
    centre, good = _good()
    out, notes = _run(compare, np.full(centre.shape, np.nan), create_variation_model(good))
    assert out.all() and "3072 of 3072" in notes[0]


@pytest.mark.parametrize("compare", COMPARES)
def test_readable_photos_answer_as_before(compare):
    """The plain definition, |image - mean| > k std + 1e-6 (and > abs_thresh), bit for bit, without a word on reading."""
    rng = np.random.default_rng(5)
    good = [rng.normal(0.5, 0.02, (40, 50)) for _ in range(12)]
    photo = rng.normal(0.5, 0.03, (40, 50))
    model, notes = _run(create_variation_model, good)
    assert not notes
    assert np.array_equal(model["mean"], np.stack(good).mean(0)) and np.array_equal(model["std"], np.stack(good).std(0))
    dev = np.abs(photo - np.stack(good).mean(0))
    want = dev > 3.0 * np.stack(good).std(0) + 1e-6
    if compare is compare_ext_variation_model:
        want &= dev > 0.05
    out, notes = _run(compare, photo, model)
    assert want.any() and np.array_equal(out, want.astype(np.float64))
    assert not any("not inspected" in n for n in notes)
