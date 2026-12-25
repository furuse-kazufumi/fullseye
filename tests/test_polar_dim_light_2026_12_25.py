"""R084 OPEX-DIM: light that a polariser nearly extinguished is not refused at float32.

The rounding of a float32 input is relative to the light that came in, but the
pull back to DoP 1 allowed only a share of the light left over, so a float32
[1, 1, 0, 0] through a polariser at 89 deg came out with DoP 1 + 2e-5 and the
next element refused it as unphysical.
"""
import numpy as np
import pytest

import optics as O


@pytest.mark.parametrize("angle", [89.0, 89.9, 89.99, 60.0])
@pytest.mark.parametrize("second", [("polarizer", 30.0, 90.0), ("quarter_wave", 30.0, 90.0),
                                    ("retarder", 30.0, 40.0)])
def test_a_dim_float32_result_goes_into_the_next_element(angle, second):
    s = np.array([1.0, 1.0, 0.0, 0.0], np.float32)
    m1 = O.mueller_element("polarizer", angle).astype(np.float32)
    m2 = O.mueller_element(*second).astype(np.float32)
    out = O.mueller_apply(m2, O.mueller_apply(m1, s).astype(np.float32))
    assert np.all(np.isfinite(out))
    field = np.tile(s, (3, 2, 1))
    out = O.mueller_apply(m2, O.mueller_apply(m1, field).astype(np.float32))
    assert out.shape == (3, 2, 4)


def test_the_pull_stays_within_the_rounding():
    """A matrix that is not physical still gives a result with DoP above 1 (it is not pulled back)."""
    m = np.diag([1.0, 1.5, 1.5, 1.5]).astype(np.float32)
    out = O.mueller_apply(m, np.array([1.0, 1.0, 0.0, 0.0], np.float32))
    assert np.hypot(out[1], np.hypot(out[2], out[3])) > 1.4 * out[0]


def test_float64_results_are_as_computed():
    s = np.array([1.0, 1.0, 0.0, 0.0])
    m = O.mueller_element("polarizer", 89.0)
    np.testing.assert_array_equal(O.mueller_apply(m, s), m @ s)
