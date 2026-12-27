"""varmodel_score on a displaced image: a defect in the overlap is found, and what was not looked at is counted."""
import warnings

import numpy as np
import pytest

from varmodel import varmodel_calibrate, varmodel_fit, varmodel_score

H, W = 64, 80
STEP = 1 / 256


def _part():
    y, x = np.ogrid[:H, :W]
    base = np.full((H, W), 0.25)
    base[(y >= 17) & (y < 42) & (x >= 20) & (x < 63)] = 0.75
    base[(y >= 28) & (y < 50) & (x >= 40) & (x < 55)] -= 0.125
    base[(y >= 19) & (y < 23) & (x >= 16) & (x < 30)] += 0.125
    return base


def _moved(im, dr, dc):
    out = np.full_like(im, 0.25)
    out[max(dr, 0):H + min(dr, 0), max(dc, 0):W + min(dc, 0)] = im[max(-dr, 0):H - max(dr, 0), max(-dc, 0):W - max(dc, 0)]
    return out


@pytest.fixture(scope="module")
def model():
    base = _part()
    return varmodel_fit(np.stack([base - STEP, base, base + STEP]), spread="std", far=0.01)


@pytest.mark.parametrize("shift", [(0, 4), (0, -4), (3, 0), (-3, 0), (2, -5), (0, 0)])
def test_every_pixel_of_the_overlap_is_scored(model, shift):
    dr, dc = shift
    im = _moved(_part(), dr, dc)
    rows = range(max(dr, 0), H + min(dr, 0))                   # the part of the image that the model also shows
    cols = range(max(dc, 0), W + min(dc, 0))
    want = np.zeros((H, W), bool)
    want[np.ix_(rows, cols)] = True
    for r in (rows[0], rows[-1]):
        for c in (cols[0], cols[-1]):
            im[r, c] += 0.25
    r = varmodel_score(im, model, align="translate")
    assert np.allclose(r["offset"], shift)
    assert np.array_equal(r["valid"], want)
    assert r["n_valid"] == want.sum() and r["n_unseen"] == (~want).sum()
    assert np.argwhere(r["exceed"]).tolist() == [[a, b] for a in (rows[0], rows[-1]) for b in (cols[0], cols[-1])]


def test_a_mask_by_the_border_finds_its_defect(model):
    im = _part()
    im[2, 24] += 0.125
    roi = np.zeros((H, W), bool)
    roi[1:4, 27:30] = True
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        r = varmodel_score(_moved(im, 0, 4), model, mask=roi, align="translate")
    assert (r["n_valid"], r["n_exceed"], r["n_unseen"]) == (9, 1, 0) and r["exceed"][2, 28]


def test_a_mask_outside_the_overlap(model):
    im = _moved(_part(), 0, 4)
    roi = np.zeros((H, W), bool)
    roi[10:20, 0:4] = True                                     # the model does not show these columns
    with pytest.raises(ValueError, match="none of the 40 pixels"):
        varmodel_score(im, model, mask=roi, align="translate")
    roi[10:20, 4:6] = True
    with pytest.warns(RuntimeWarning, match="40 of the 60 pixels"):
        r = varmodel_score(im, model, mask=roi, align="translate")
    assert (r["n_valid"], r["n_unseen"]) == (20, 40)
    with pytest.raises(ValueError, match="none of the 0 pixels"):
        varmodel_score(_part(), model, mask=np.zeros((H, W), bool))


def test_registered_good_images_lose_only_what_a_shift_hides():
    base = _part()
    rng = np.random.default_rng(3)
    stack = np.stack([_moved(base, *s) + rng.normal(0, STEP, base.shape) for s in [(0, 0), (0, 3), (0, 2), (0, 0), (0, 1)]])
    m = varmodel_fit(stack, align="translate", far=0.01)
    seen = np.flatnonzero(m["valid"].all(axis=0))
    off = m["alignment"]["registered_offset"][:, 1]
    assert W - len(seen) <= np.ptp(off) + 4 and m["valid"][5:-5].any()
    cal = varmodel_calibrate(m, stack, far=0.01)
    assert cal["calibration_n_pixels"] >= 5 * 0.85 * H * W
