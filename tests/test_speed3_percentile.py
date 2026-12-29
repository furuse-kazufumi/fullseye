from scipy import ndimage
from ops import _k
from speed3_support import check_registry, rank_cases


def old_impl(v, a, b):
    return ndimage.percentile_filter(v, percentile=int(5 + 90 * b), size=_k(a))


def test_percentile_matches_original():
    cases = list(rank_cases())
    check_registry("percentile", old_impl, cases)
    check_registry("percentile", old_impl, cases[:4], pipeline=True)
