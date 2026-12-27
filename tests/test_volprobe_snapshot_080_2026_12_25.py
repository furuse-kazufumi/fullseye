"""Review 080 VOLPROBE-STALE: a prepared probe with spline coefficients does not mix old and new values."""
import numpy as np
import pytest

import volprobe


def _vol():
    z, y, x = np.mgrid[0:16, 0:16, 0:16]
    return np.sin(0.4 * x) + 0.1 * y + 0.05 * z


@pytest.mark.parametrize("order", [1, 3])
def test_writes_after_prepare_do_not_reach_any_order(order):
    vol = _vol()
    prepared = volprobe.prepare_vol_probe(vol, spline_orders=(3,))
    before = volprobe.vol_profile_line(prepared, (2, 3, 1), (12, 11, 14), n=30, order=order)[1].copy()
    vol += 0.638
    after = volprobe.vol_profile_line(prepared, (2, 3, 1), (12, 11, 14), n=30, order=order)[1]
    assert np.array_equal(before, after)


def test_orders_agree_on_the_prepared_volume_after_a_write():
    vol = _vol()
    prepared = volprobe.prepare_vol_probe(vol, spline_orders=(3,))
    vol[:] = 0.0
    a = volprobe.vol_profile_line(prepared, (2, 3, 1), (12, 11, 14), n=30, order=1)[1]
    b = volprobe.vol_profile_line(prepared, (2, 3, 1), (12, 11, 14), n=30, order=3)[1]
    assert np.max(np.abs(a - b)) < 0.05
