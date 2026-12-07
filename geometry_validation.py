"""Shared validation for rigid geometry and 3-D correspondence inputs.

剛体幾何と 3-D 対応入力で共有する検査関数。/ Shared validators for rigid
geometry and 3-D correspondence inputs.
"""
from __future__ import annotations

import numbers

import numpy as np


ROTATION_ATOL = 1e-5
HOMOGENEOUS_ROW_ATOL = 1e-9


def integral_value(value, name: str) -> int:
    """Return a scalar integer-valued parameter, rejecting ambiguous values.

    真偽値・小数・非有限値は断り、整数値を表す実数は受け付ける。/
    Reject booleans, fractional and non-finite values while accepting integral reals.
    """
    if isinstance(value, (bool, np.bool_)):
        raise ValueError("%s must be an integer (got %r)" % (name, value))
    if isinstance(value, numbers.Integral):
        return int(value)
    if isinstance(value, numbers.Real):
        numeric = float(value)
        if np.isfinite(numeric) and numeric.is_integer():
            return int(numeric)
    raise ValueError("%s must be an integer (got %r)" % (name, value))


def _repair_hint(name: str, *, projective: bool) -> str:
    hint = "pass the nearest rotation from an SVD (U @ Vt)"
    if projective:
        hint += "; for a general projective matrix use project_point_hom_mat3d"
    return hint


def check_rotation(R, op: str, name: str = "R", *, proper: bool = False) -> np.ndarray:
    """Validate and return a finite 3x3 rotation matrix.

    有限性と直交性を確認し、不正な幾何は近似せず失敗させる。/
    Validate finiteness and orthogonality; invalid geometry fails closed without projection.
    """
    try:
        out = np.asarray(R, dtype=np.float64)
    except (TypeError, ValueError):
        raise ValueError("%s: %s must be a finite 3x3 rotation matrix" % (op, name)) from None
    if out.shape != (3, 3):
        raise ValueError("%s: %s must be a 3x3 rotation matrix, got shape %r" % (op, name, out.shape))
    if not np.isfinite(out).all():
        raise ValueError("%s: %s must contain only finite values" % (op, name))
    orth_error = float(np.max(np.abs(out.T @ out - np.eye(3))))
    if orth_error > ROTATION_ATOL:
        raise ValueError(
            "%s: %s is not orthonormal (max|R.T @ R - I|=%.9g > %.1e); %s"
            % (op, name, orth_error, ROTATION_ATOL, _repair_hint(name, projective=False))
        )
    if proper:
        determinant = float(np.linalg.det(out))
        det_error = abs(determinant - 1.0)
        if det_error > ROTATION_ATOL:
            raise ValueError(
                "%s: %s must be a proper rotation (det(R)=%.9g, |det(R)-1|=%.9g > %.1e); %s"
                % (op, name, determinant, det_error, ROTATION_ATOL,
                   _repair_hint(name, projective=False))
            )
    return out


def check_rigid_pose(T, op: str, name: str = "pose", *, proper: bool = False) -> np.ndarray:
    """Validate and return a finite 4x4 rigid pose from a 3x4 or 4x4 input.

    3x4入力には標準の最終行を補い、射影行列は断る。/
    Complete a 3x4 input with the standard final row and reject projective matrices.
    """
    try:
        out = np.asarray(T, dtype=np.float64)
    except (TypeError, ValueError):
        raise ValueError("%s: %s must be a finite 4x4 (or 3x4) rigid pose" % (op, name)) from None
    if out.shape == (3, 4):
        out = np.vstack([out, [0.0, 0.0, 0.0, 1.0]])
    elif out.shape != (4, 4):
        raise ValueError("%s: %s must be a 4x4 (or 3x4) rigid pose, got shape %r" % (op, name, out.shape))
    if not np.isfinite(out).all():
        raise ValueError("%s: %s must contain only finite values" % (op, name))
    row_error = float(np.max(np.abs(out[3] - [0.0, 0.0, 0.0, 1.0])))
    if row_error > HOMOGENEOUS_ROW_ATOL:
        raise ValueError(
            "%s: %s has invalid homogeneous row (max error=%.9g > %.1e); %s"
            % (op, name, row_error, HOMOGENEOUS_ROW_ATOL, _repair_hint(name, projective=True))
        )
    check_rotation(out[:3, :3], op, "%s[:3, :3]" % name, proper=proper)
    return out


def usable_normal_rows(normals, *, name: str, expected_rows: int | None = None):
    """Return float64 normals and a mask for finite, nonzero rows.

    零・非有限の行は除外し、3 行未満なら断る。/ Exclude zero and non-finite
    rows and fail when fewer than three usable correspondences remain.
    """
    try:
        array = np.asarray(normals, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise ValueError("%s must be a numeric (N, 3) normal array" % name) from exc
    if array.ndim != 2 or array.shape[1] != 3:
        raise ValueError("%s must be an (N, 3) normal array; got shape %r" % (name, array.shape))
    if expected_rows is not None and array.shape[0] != expected_rows:
        raise ValueError("%s must pair one normal with each point (got %d normals for %d points)"
                         % (name, array.shape[0], expected_rows))
    row_norms = np.linalg.norm(array, axis=1)
    valid = np.isfinite(array).all(axis=1) & np.isfinite(row_norms) & (row_norms != 0.0)
    invalid_count = int((~valid).sum())
    if invalid_count and int(valid.sum()) < 3:
        raise ValueError(
            "%s has %d zero/non-finite normal row(s) out of %d; fewer than 3 usable "
            "correspondences remain. Re-estimate the normals or omit dst_normals"
            % (name, invalid_count, array.shape[0]))
    return array, valid


def validate_intrinsics(K, *, name: str = "K", zero_tolerance: float = 1e-12):
    """Validate finite 3x3 K with nonzero signed focal lengths.

    負の焦点距離は有効で、ゼロに近い値だけを断る。/
    Negative focal lengths are valid; reject only values close to zero.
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
