"""Minkowski 形態学(HALCON "Morphology" chapter genuine, numpy/scipy).

Minkowski 和/差 と erosion2/dilation2(参照点つき構造要素)を本物の形態学で実装。
region = bool 2D、構造要素 se = bool 2D。
"""
from __future__ import annotations

import numpy as np
from lazy_scipy import ndimage

from backend_safe import require_int_param


def _r(x):
    return np.asarray(x, dtype=bool)


def _se(x, op):
    """空の構造要素を名指しで断る。Reject a structuring element with no active pixel."""
    mask = np.asarray(x, dtype=bool)
    if np.count_nonzero(mask) == 0:
        raise ValueError(f"{op}: structuring element must contain at least one active pixel")
    return mask


def minkowski_add1(region, se):
    """Minkowski 和。全 False の構造要素は拒否する。Minkowski sum; an all-false element is invalid."""
    return ndimage.binary_dilation(_r(region), structure=_se(se, "minkowski_add1"))


def minkowski_add2(region, se, iterations=1):
    """反復 Minkowski 和(minkowski_add2)。

    iterations は 1 以上の整数。全 False の構造要素は拒否する。
    """
    count = require_int_param(iterations, "iterations", "minkowski_add2", minimum=1)
    return ndimage.binary_dilation(
        _r(region), structure=_se(se, "minkowski_add2"), iterations=count
    )


def minkowski_sub1(region, se):
    """Minkowski 差。全 False の構造要素は拒否する。Minkowski difference; an all-false element is invalid."""
    return ndimage.binary_erosion(_r(region), structure=_se(se, "minkowski_sub1"))


def minkowski_sub2(region, se, iterations=1):
    """反復 Minkowski 差(minkowski_sub2)。

    iterations は 1 以上の整数。全 False の構造要素は拒否する。
    """
    count = require_int_param(iterations, "iterations", "minkowski_sub2", minimum=1)
    return ndimage.binary_erosion(
        _r(region), structure=_se(se, "minkowski_sub2"), iterations=count
    )


def _reference_origin(se, row, col, op):
    """参照点の組を検査する。Validate a complete in-mask reference point."""
    if (row is None) != (col is None):
        raise ValueError(f"{op}: row and col must be provided together")
    if row is None:
        return (0, 0)
    r = require_int_param(row, "row", op, minimum=0)
    c = require_int_param(col, "col", op, minimum=0)
    if r >= se.shape[0] or c >= se.shape[1]:
        raise ValueError(
            f"{op}: reference point ({r}, {c}) must lie inside structuring "
            f"element shape {se.shape}"
        )
    return (r - se.shape[0] // 2, c - se.shape[1] // 2)


def erosion2(region, se, row=None, col=None):
    """参照点つき収縮。row/col は両方指定し、全 False の構造要素は拒否する。Both coordinates are required together; an all-false element is invalid."""
    se = _se(se, "erosion2")
    origin = _reference_origin(se, row, col, "erosion2")
    return ndimage.binary_erosion(_r(region), structure=se, origin=origin)


def dilation2(region, se, row=None, col=None):
    """参照点つき膨張。row/col は両方指定し、全 False の構造要素は拒否する。Both coordinates are required together; an all-false element is invalid."""
    se = _se(se, "dilation2")
    origin = _reference_origin(se, row, col, "dilation2")
    return ndimage.binary_dilation(_r(region), structure=se, origin=origin)
