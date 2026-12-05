"""Small validation helpers shared by 3-D geometry entry points.

The helpers avoid importing one geometry module from another. / 3-D 幾何の入口が
共有する小さな検査関数。モジュール間の循環 import を避ける。
"""
from __future__ import annotations

import numpy as np


def usable_normal_rows(normals, *, name: str, expected_rows: int | None = None):
    """Return float64 normals and a mask for finite, nonzero rows.

    Zero-norm and non-finite rows are unavailable correspondences; fewer than
    three usable rows is an error. / 零・非有限の行は対応から外し、残りが
    3 行未満なら断る。
    """
    try:
        array = np.asarray(normals, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise ValueError("%s must be a numeric (N, 3) normal array" % name) from exc
    if array.ndim != 2 or array.shape[1] != 3:
        raise ValueError("%s must be an (N, 3) normal array; got shape %r"
                         % (name, array.shape))
    if expected_rows is not None and array.shape[0] != expected_rows:
        raise ValueError("%s must pair one normal with each point (got %d normals for %d points)"
                         % (name, array.shape[0], expected_rows))
    row_norms = np.linalg.norm(array, axis=1)
    valid = np.isfinite(array).all(axis=1) & np.isfinite(row_norms) & (row_norms != 0.0)
    invalid_count = int((~valid).sum())
    # Preserve the pre-existing behavior for an otherwise valid small cloud;
    # the three-row gate is about what remains after filtering bad rows.
    if invalid_count and int(valid.sum()) < 3:
        raise ValueError(
            "%s has %d zero/non-finite normal row(s) out of %d; fewer than 3 usable "
            "correspondences remain. Re-estimate the normals or omit dst_normals"
            % (name, invalid_count, array.shape[0]))
    return array, valid


def validate_intrinsics(K, *, name: str = "K", zero_tolerance: float = 1e-12):
    """Validate finite 3x3 K with nonzero signed focal lengths.

    Negative focal lengths are valid coordinate conventions; only zero within
    the tolerance is rejected. / 負の焦点距離は有効で、絶対値が極小の fx/fy
    だけを断る。
    """
    array = np.asarray(K, dtype=np.float64)
    if array.shape != (3, 3):
        raise ValueError("%s must be 3x3 intrinsic matrix; got shape %r" % (name, array.shape))
    if not np.isfinite(array).all():
        raise ValueError("%s must contain only finite values" % name)
    fx, fy = float(array[0, 0]), float(array[1, 1])
    if abs(fx) < zero_tolerance or abs(fy) < zero_tolerance:
        raise ValueError(
            "%s has degenerate focal length fx=%g, fy=%g; %s[0,0] and %s[1,1] "
            "are focal lengths in pixels. Check for a transposed K or swapped rows"
            % (name, fx, fy, name, name))
    return array
