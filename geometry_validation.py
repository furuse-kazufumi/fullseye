"""Shared validation for rigid geometry and 3-D correspondence inputs.

剛体幾何と 3-D 対応入力で共有する検査関数。/ Shared validators for rigid
geometry and 3-D correspondence inputs.
"""
from __future__ import annotations

import math
import numbers

import numpy as np


ROTATION_ATOL = 1e-3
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


# Notices for measurements that the input does not determine. The value is returned as it is; the caller learns why it means nothing.
def _notice_line_not_plane(op, spreads) -> None:
    """*spreads*: extents of the centred points along their principal axes, largest first (singular values)."""
    if spreads[1] <= 1e-7 * spreads[0] or not spreads[0] > 0:
        from backend_safe import _notice
        what = "lie on one line" if spreads[0] > 0 else "are all the same point"
        _notice(op, f"the points {what}, so they do not determine a plane; the returned normal is one of many. "
                    "Add points beside the line")


def _notice_flat_normalized(op, h) -> None:
    """:func:`_notice_flat_homography` for the 9 numbers *h* of a homography between points brought to the origin and to unit size."""
    a, b, c, d, e, f, g, i, j = h
    size = math.sqrt(a * a + b * b + c * c + d * d + e * e + f * f + g * g + i * i + j * j)
    det = a * (e * j - f * i) - b * (d * j - f * g) + c * (d * i - e * g)
    if abs(det) < 1e-10 * size ** 3 or size == 0.0:
        from backend_safe import _notice
        _notice(op, "these points do not determine a projective map: the matrix sends the whole plane onto one line, and may miss the "
                    "given points. Use at least four pairs with no three points on one line, on both sides")


def _notice_flat_homography(op, H, src, dst) -> None:
    """Say so when *H*, for (x, y), maps the plane onto a line: three of four points on one line on one side only, or all of them on a line.

    *src* and *dst* are (row, col).
    """
    def frame(p):                                               # centre and inverse size of the points
        cy, cx = (np.add.reduce(p) / len(p)).tolist()
        q = (p - (cy, cx)).ravel()
        size = float(q.dot(q))
        return cx, cy, math.sqrt(2.0 * len(p) / size) if size > 0 else 1.0

    (sx, sy, ks), (dx, dy, kd) = frame(src), frame(dst)
    rows = []
    for a, b, c in H.tolist():                                  # times "undo the source frame"
        rows.append((a / ks, b / ks, a * sx + b * sy + c))
    r0, r1, r2 = rows
    _notice_flat_normalized(op, [kd * (u - dx * w) for u, w in zip(r0, r2)] + [kd * (u - dy * w) for u, w in zip(r1, r2)] + list(r2))


def _notice_no_direction(op, returned, what="the two points of a line are the same point, or a direction has length 0") -> None:
    """*returned*: what comes back although the direction does not exist, e.g. ``"0 degrees"``."""
    from backend_safe import _notice
    _notice(op, f"{what}, so there is no direction and the angle cannot be measured. The returned {returned} is only a stand-in. "
                "Check the length before you use the angle")


def _notice_one_centre(op, returned) -> None:
    from backend_safe import _notice
    _notice(op, f"the cameras stand at the same place (they only turn), so the distance to the points cannot be measured; {returned}. "
                "Move the camera between the pictures")


def _notice_same_centre(op, matrices) -> None:
    """Say so when all the 3x4 projection *matrices* have one camera centre, so that no depth can be measured."""
    M = np.asarray(matrices, np.float64)
    try:
        centres = -np.linalg.solve(M[:, :, :3], M[:, :, 3:])[..., 0]
    except np.linalg.LinAlgError:                                 # a camera without a finite centre
        return
    if np.ptp(centres, axis=0).max() <= 1e-12 * np.abs(centres).max():
        _notice_one_centre(op, "the returned positions mean nothing")


def _notice_shapes_differ(op, a, b) -> None:
    from backend_safe import _notice
    _notice(op, f"the two pictures have different shapes, {a.shape} and {b.shape}; the smaller one was repeated to fit, so the number does "
                "not compare the two pictures. Pass pictures of the same size and number of channels")
