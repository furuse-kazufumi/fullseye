"""Truth: the known shift, over the whole inner area and not only its median."""
import warnings

import filters_flow as ff
import numpy as np
import pytest
from scipy.ndimage import gaussian_filter, shift


@pytest.mark.filterwarnings("ignore:optical_flow_mg. not converged")
@pytest.mark.parametrize("d", [(0, 1), (2, 0), (0, 6)])
def test_known_shift_with_the_default_setting(d):
    b = gaussian_filter(np.random.default_rng(0).standard_normal((116, 116)), 3)
    b = (b - b.min()) / np.ptp(b)
    c, m = slice(10, 106), (slice(20, -20),) * 2
    r = ff.optical_flow_mg(b[c, c], shift(b, d, order=3)[c, c], levels=3)
    size = np.hypot(*d)
    assert np.hypot(np.median(r["row"][m]) - d[0], np.median(r["col"][m]) - d[1]) < 0.1 * size
    assert np.sqrt(np.mean((r["row"][m] - d[0]) ** 2 + (r["col"][m] - d[1]) ** 2)) < 0.15 * size


def test_fixed_count_is_still_available_and_a_limit_is_reported():
    a = gaussian_filter(np.random.default_rng(1).random((40, 40)), 2)
    b = np.roll(a, 1, 1)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        ff.optical_flow_mg(a, b, iterations=5, tol=None)
    with pytest.warns(RuntimeWarning, match="not converged"):
        ff.optical_flow_mg(a, b, iterations=5, max_iterations=6)


def test_no_motion_stays_zero():
    a = np.random.default_rng(2).random((40, 40))
    r = ff.optical_flow_mg(a, a)
    assert not r["row"].any() and not r["col"].any()


def test_the_finish_reaches_the_limit_of_the_plain_iteration():
    b = gaussian_filter(np.random.default_rng(3).random((52, 60)), 3)
    b = (b - b.min()) / np.ptp(b)
    p, q = b[4:-4, 4:-4], np.roll(b, 2, 1)[4:-4, 4:-4]
    want = ff.optical_flow_mg(p, q, iterations=30000, tol=None)
    got = ff.optical_flow_mg(p, q, tol=1e-8)
    assert max(np.abs(got[k] - want[k]).max() for k in want) < 1e-5


def test_default_converges_without_a_warning():
    b = gaussian_filter(np.random.default_rng(4).random((128, 128)), 3)
    b = (b - b.min()) / np.ptp(b)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        ff.optical_flow_mg(b, np.roll(b, 3, 0))
