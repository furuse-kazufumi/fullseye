"""line_defects: a light and a dark line side by side, with the ground between them, are two lines, and neither is in the depth of the other."""
import numpy as np
import pytest
from scipy.ndimage import gaussian_filter
from scipy.special import erf

import linedefects as L

R, C = np.indices((150, 210), float)


def _bar(x, width, blur=0.6):
    return 0.5 * (erf((x + width / 2) / (blur * 2 ** 0.5)) - erf((x - width / 2) / (blur * 2 ** 0.5)))


def _pair(gap, angle, second=1.0, noise=0.8, lengths=(118, 118)):
    """Two bars (dark, light), ``gap`` px of ground between them -> image, score, depths (gray level x px)."""
    a = np.radians(angle)
    t = -(R - 74.6) * np.sin(a) + (C - 104.3) * np.cos(a)
    d = (R - 74.6) * np.cos(a) + (C - 104.3) * np.sin(a)
    off = (gap + 3.2) / 2
    one, two = _bar(t, lengths[0]) * _bar(d + off, 3.1), _bar(t, lengths[1]) * _bar(d - off, 3.3)
    img = 137 - 48 * one + 46 * second * two + np.random.default_rng(3).normal(0, noise, R.shape)
    return img, np.maximum(gaussian_filter(one, 3.5), gaussian_filter(two, 3.5)), (48 * 3.1, 46 * second * 3.3)


def _lines(img, score, **kw):
    r = L.line_defects(img, score_map=score, threshold=0.11, min_length_px=24, **kw)["lines"]
    assert not any(q["note"].startswith("not settled") for q in r)
    return {q["polarity"]: q for q in r}, len(r)


@pytest.mark.parametrize("angle", [0, 33, 104])
@pytest.mark.parametrize("gap", [4.0, 6.2, 8.0])
def test_both_lines_are_read_with_their_own_depth(gap, angle):
    img, score, depth = _pair(gap, angle)
    got, n = _lines(img, score, polarity="both")
    assert n == 2 and set(got) == {"dark", "light"}
    for name, want in zip(("dark", "light"), depth):
        assert got[name]["depth_px"] == pytest.approx(want, abs=2 * got[name]["depth_err_px"])
        assert got[name]["length_px"] == pytest.approx(118, abs=4)


@pytest.mark.parametrize("name, k", [("dark", 0), ("light", 1)])
def test_the_line_that_was_not_asked_for_stays_out_of_the_depth(name, k):
    img, score, depth = _pair(4.0, 20)
    got, n = _lines(img, score, polarity=name)
    assert n == 1 and got[name]["depth_px"] == pytest.approx(depth[k], abs=2 * got[name]["depth_err_px"])


def test_a_neighbour_half_as_long_is_a_line_too():
    img, score, _ = _pair(5.0, 60, lengths=(118, 60))
    got, n = _lines(img, score, polarity="both")
    assert n == 2 and got["light"]["length_px"] == pytest.approx(60, abs=5)


@pytest.mark.parametrize("angle", [0, 33, 104])
def test_the_lip_that_touches_a_scratch_is_no_second_line(angle):
    img, score, _ = _pair(0.0, angle, second=0.6)
    assert set(_lines(img, score, polarity="both")[0]) == {"dark"}


def test_a_line_alone_stays_one_line():
    img, score, depth = _pair(6.0, 48, second=0.0)
    got, n = _lines(img, score, polarity="both")
    assert n == 1 and got["dark"]["depth_px"] == pytest.approx(depth[0], abs=2 * got["dark"]["depth_err_px"])
