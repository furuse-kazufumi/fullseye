"""lines_gauss with b >= 0.75: every point lies on the line it belongs to, for dark and for bright lines.

Before, points at the ends of a dark line lay up to 4 px beside it, and a bright line came back as the two flanks next
to it, up to 6 px away.
"""
from __future__ import annotations

import math

import numpy as np
import pytest

pytest.importorskip("skimage")
from scipy import ndimage  # noqa: E402

import api  # noqa: E402


def _segment(p, q, width, sign, shape=(128, 128)):
    """A line drawn by its distance function, slightly blurred: the truth is the segment p-q."""
    yy, xx = np.mgrid[:shape[0], :shape[1]].astype(float)
    p, q = np.asarray(p, float), np.asarray(q, float)
    d = q - p
    t = np.clip(((yy - p[0]) * d[0] + (xx - p[1]) * d[1]) / (d @ d), 0, 1)
    r = np.hypot(yy - p[0] - t * d[0], xx - p[1] - t * d[1])
    return 0.5 + 0.4 * sign * ndimage.gaussian_filter(np.clip(width / 2 + 0.5 - r, 0, 1), 0.7)


def _lines(x, a=0.5):
    return api.apply(x, "lines_gauss", a, 1.0, on_error="raise")["cs"]


def _length(cs):
    return sum(float(np.hypot(*np.diff(c, axis=0).T).sum()) for c in cs)


@pytest.mark.parametrize("sign", [1, -1], ids=["bright", "dark"])
@pytest.mark.parametrize("width", [2, 3, 5])
@pytest.mark.parametrize("end", [(60, 100), (30, 100), (90, 70), (100, 33)])
def test_every_point_lies_on_the_line(end, width, sign):
    p = np.array((30.0, 25.0))
    cs = _lines(_segment(p, end, width, sign))
    assert 1 <= len(cs) <= 2
    d = np.array(end, float) - p
    truth = float(np.hypot(*d))
    d /= truth
    c = np.concatenate(cs)
    assert np.abs((c - p) @ np.array((-d[1], d[0]))).max() < 0.25            # beside the line
    along = (c - p) @ d
    assert along.min() > -width and along.max() < truth + width              # not past its rounded ends
    assert abs(_length(cs) - truth) < 0.5 + width / 2


@pytest.mark.parametrize("sign", [1, -1], ids=["bright", "dark"])
@pytest.mark.parametrize("width", [2, 4])
@pytest.mark.parametrize("noise", [0.0, 0.02])
def test_a_ring_is_one_closed_centre_line(width, sign, noise):
    yy, xx = np.mgrid[:160, :160].astype(float)
    r = np.hypot(yy - 80, xx - 80)
    x = 0.5 + 0.3 * sign * np.clip(width / 2 + 0.5 - np.abs(r - 50), 0, 1)
    cs = _lines(x + noise * np.random.default_rng(0).standard_normal(r.shape))
    assert len(cs) == 1
    assert np.abs(np.hypot(*(cs[0] - 80).T) - 50).max() < 0.25
    assert _length(cs) == pytest.approx(2 * math.pi * 50, rel=0.01)


def test_a_dark_and_a_bright_line_in_one_picture():
    x = _segment((30, 30), (110, 95), 3, -1) + _segment((30, 110), (50, 110), 3, 1) - 0.5
    cs = _lines(x)
    assert len(cs) == 2
    assert sorted(round(_length([c])) for c in cs) == pytest.approx([20, 103], abs=3)


def test_a_plain_picture_has_no_line():
    assert _lines(np.full((64, 64), 0.3)) == []
