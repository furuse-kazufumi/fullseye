import numpy as np
from scipy import ndimage

from ops import _bin
from speed3_support import check_registry, region_cases


def old_impl(v, a, b):
    return ndimage.binary_fill_holes(_bin(v)).astype(np.float64)


def test_fill_holes_matches_original():
    check_registry("fill_holes", old_impl, region_cases())
