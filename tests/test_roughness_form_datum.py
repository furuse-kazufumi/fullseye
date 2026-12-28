"""回帰: 高さの基準と形状除去 / Regression: height datum in form removal."""

import numpy as np
import pytest

from roughness import surface_form_remove


@pytest.mark.parametrize("datum,shape", [(2.0**31, (17, 27)), (-(2.0**32), (21, 31))])
@pytest.mark.parametrize("order", [1, 2])
@pytest.mark.parametrize("method", ["ls", "ransac"])
def test_form_removal_is_independent_of_height_datum(datum, shape, order, method):
    y, x = np.indices(shape, dtype=float)
    x -= x.shape[1] // 2
    y -= y.shape[0] // 2
    coef = [datum + 9, -0.375, 0.25]
    local = 9 - 0.375*x + 0.25*y
    if order == 2:
        coef += [0.0625, -0.125, -0.03125]
        local += 0.0625*x*x - 0.125*x*y - 0.03125*y*y
    values = local + datum
    np.testing.assert_array_equal(values - datum, local)
    residual, measured = surface_form_remove(values, 1, order=order, method=method,
                                              thresh=0.001, iters=20, seed=13)
    print(method, order, datum, np.max(np.abs(residual)), measured[1:].tolist())
    assert measured[0] == coef[0]
    np.testing.assert_allclose(measured[1:], coef[1:], rtol=2.3e-10, atol=0)
    np.testing.assert_allclose(residual, 0, rtol=0, atol=1e-12)


def test_exact_shifted_form_can_use_the_default_ransac_threshold():
    y, x = np.indices((13, 15), dtype=float)
    datum = 2.0**30
    residual, coeff = surface_form_remove(datum + (x-7)/4 - (y-6)/8, 1, method="ransac")
    np.testing.assert_allclose(coeff, [datum, 0.25, -0.125], rtol=2.3e-10)
    np.testing.assert_allclose(residual, 0, rtol=0, atol=1e-12)
