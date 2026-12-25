"""R134 PLATEAU: persistence_map gives every pixel of a level the same answer.

Pixels of equal value used to enter one by one, in the order of the sort, and
each took the component it touched first. All but one pixel of a flat peak
showed 0, and which peak a pixel at a saddle level joined depended on the order
of the equal values, which NumPy's sort kernels choose by CPU.
"""
import os
import subprocess
import sys

import numpy as np
import pytest

import fullseye


def _pm(img, b=0.0):
    return np.asarray(fullseye.apply(img, "persistence_map", a=0.0, b=b, on_error="raise"))


def test_every_pixel_of_a_flat_peak_gets_its_height():
    img = np.zeros((6, 9))
    img[1:4, 1:5] = 0.6          # a flat peak, 12 pixels
    img[4, 7] = 1.0              # the highest point
    out = _pm(img)
    np.testing.assert_allclose(out[1:4, 1:5], 0.6)
    assert out[4, 7] == 1.0


def test_equal_peaks_keep_the_raster_order():
    # Two peaks of the same height joined at 0.5: the peak whose top comes first
    # in raster order is the elder one; the other dies at the saddle.
    img = np.full((3, 7), 0.5)
    img[0, 1] = 1.0
    img[2, 5] = 1.0
    img[1, 3] = 0.0              # the minimum, so the 0.5 ring is not background
    out = _pm(img)
    assert out[0, 1] == 1.0
    assert abs(out[2, 5] - 0.5) < 1e-12
    # The saddle level joins the elder peak.
    assert np.all(out[img == 0.5] == 1.0)


def test_the_order_of_equal_values_does_not_matter(monkeypatch):
    rng = np.random.default_rng(1225)
    img = np.round(rng.random((12, 15)) * 3) / 3
    want = _pm(img)
    real = np.argsort

    def shuffled(arr, *args, **kwargs):
        p = np.random.default_rng(arr.size).permutation(arr.size)
        return p[real(np.asarray(arr)[p], kind="stable")]

    monkeypatch.setattr(np, "argsort", shuffled)
    np.testing.assert_array_equal(_pm(img), want)


_NON_FINITE = """
import numpy as np, ops
g = np.random.default_rng(0).random((12, 13))
one, plus, minus = g.copy(), g.copy(), g.copy()
one[2, 3], plus[2, 3], minus[2, 3] = np.nan, np.inf, -np.inf
some = g.copy()
some[0, 0], some[7, 7:9] = np.inf, np.nan
cases = [np.full((12, 13), f) for f in (np.nan, np.inf, -np.inf)] + [one, plus, minus, some]
with np.errstate(all="ignore"):
    for x in cases:
        for b in (0.0, 1.0):
            assert ops._persistence_map(x, 0.0, b).shape == (12, 13)
print("ended", len(cases))
"""


def test_nan_and_infinite_input_end():
    # NaN equals nothing, itself included: the loop over the levels never moved
    # on. In a process of its own, because a loop without end cannot be caught.
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    done = subprocess.run([sys.executable, "-c", _NON_FINITE], cwd=root, timeout=120,
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert done.stdout.split() == ["ended", "7"]


@pytest.mark.parametrize("value", [np.nan, np.inf, -np.inf])
def test_nan_and_infinite_input_are_refused_like_elsewhere(value):
    img = np.random.default_rng(0).random((8, 8))
    img[2, 3] = value
    with pytest.raises(ValueError, match="NaN or infinity"):
        _pm(img)
