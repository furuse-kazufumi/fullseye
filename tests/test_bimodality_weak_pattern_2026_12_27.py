"""local_bimodality does not depend on contrast and brightness.

Truth: exact integer arithmetic. The image is offset + integer * 2^-k, so every central moment of a window is a ratio of
Python integers and has no rounding at all."""
from fractions import Fraction

import numpy as np
import pytest

from ops import _local_bimodality


def exact(window):
    v = [int(t) for t in window.ravel()]
    n, s = len(v), sum(v)
    m2, m3, m4 = (Fraction(sum((n * t - s) ** p for t in v), n) for p in (2, 3, 4))
    return float((m3 * m3 / m2 ** 3 + 1) / (m4 / m2 ** 2))


@pytest.mark.parametrize("bits", [4, 8, 12, 14])
@pytest.mark.parametrize("dark_object", [False, True])
def test_against_integers(bits, dark_object):
    rng = np.random.default_rng(bits)
    n = rng.integers(0, 4, (40, 40)) + 3 * (rng.random((40, 40)) < 0.3)
    x = 0.875 + n * 2.0 ** -bits / 8
    if dark_object:
        x[:, :8] = 0.0                                         # large contrast in the same rows, outside the windows
    got = _local_bimodality(x, 0.0, 0.0)
    for i, j in ((6, 14), (20, 20), (33, 30)):
        assert abs(got[i, j] - exact(n[i - 4:i + 5, j - 4:j + 5])) < 1e-3


def test_floor_and_large_window():
    dust = 0.5 + 1e-9 * np.random.default_rng(0).random((48, 48))
    assert _local_bimodality(dust, 0.0, 0.0).max() == 0.0      # below the documented floor
    y, x = np.mgrid[:60, :60]
    weak = 0.9 + 2e-4 * ((x + y) % 2)
    assert np.abs(_local_bimodality(weak, 1.0, 0.0)[25:35, 25:35] - 1.0).max() < 1e-2
