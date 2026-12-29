import numpy as np
from scipy import ndimage
from backends_auto import _k
from speed3_support import check_registry, rank_cases


def old_impl(v, a, b):
    x = np.asarray(v, np.float64)
    return ndimage.median_filter(x, size=(_k(a), _k(b)))


def test_median_rect_matches_original():
    cases = list(rank_cases())
    check_registry("median_rect", old_impl, cases)
    check_registry("median_rect", old_impl, cases[:4], pipeline=True)
