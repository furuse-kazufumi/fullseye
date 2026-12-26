"""sigma_image averages the neighbours that are close to the CENTRE pixel (Lee 1983); eliminate_sp is unchanged.

Truth: a plain double loop from the definition in the text."""
import numpy as np
import pytest
from scipy import ndimage

import fullseye as fs


def by_hand(x, k, tol):
    r, out = k // 2, np.empty_like(x)
    p = np.pad(x, r, mode="symmetric")
    for i in range(x.shape[0]):
        for j in range(x.shape[1]):
            w = p[i:i + k, j:j + k]
            out[i, j] = w[np.abs(w - x[i, j]) < tol].mean()
    return out


@pytest.mark.parametrize("a,k", [(0.0, 3), (0.9, 9)])
@pytest.mark.parametrize("b", [0.0, 1.0])
def test_definition(a, k, b):
    x = np.random.default_rng(3).random((22, 25)) * 0.3
    x[:, 12:] += 0.6                                           # an edge far higher than the tolerance
    got = fs.apply(x, "sigma_image", a=a, b=b, on_error="raise")
    assert np.abs(got - by_hand(x, k, 0.05 + 0.35 * b)).max() < 1e-12
    if b == 1.0:
        assert got[:, :12].max() <= 0.3 and got[:, 12:].min() >= 0.6


def test_everything_close_is_the_plain_mean_to_the_last_bit():
    x = 0.5 + 0.04 * np.random.default_rng(4).random((30, 30))
    assert np.array_equal(fs.apply(x, "sigma_image", a=0.5, b=0.5), ndimage.uniform_filter(x, 7))


def test_eliminate_sp_still_removes_a_spike():
    x = np.full((21, 21), 0.5)
    x[10, 10] = 1.0
    assert abs(fs.apply(x, "eliminate_sp", a=0.5, b=0.0)[10, 10] - 0.5) < 0.02
