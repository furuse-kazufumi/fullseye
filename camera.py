"""Pinhole camera geometry — the 2-D <-> 3-D backbone of the perception stack.

Everything else in the perception modules hangs off this: :mod:`stereo` needs a
rectified pair and a focal length to turn disparity into metric depth,
:mod:`pointcloud`/:mod:`registration` need a way to lift a depth frame into a
camera-frame cloud, and object 6-DoF pose (grasping) needs to solve where a known
3-D model sits from its 2-D projection. This module supplies those primitives with
no learned model and no product code — just the classical projective geometry.

Frame convention (right-handed, OpenCV-style): the camera sits at the origin
looking down **+Z**, image ``u`` grows right, ``v`` grows down. A world point ``X``
maps to the camera frame by ``X_cam = R @ X_world + t`` and projects to
``u = fx*X/Z + cx``, ``v = fy*Y/Z + cy``. The intrinsic matrix is
``K = [[fx, s, cx], [0, fy, cy], [0, 0, 1]]`` and the 3x4 projection is
``P = K @ [R | t]``.

Pixel-centre convention (**one convention, library-wide — never add 0.5**): the
centre of pixel ``(row=r, col=c)`` **is** the continuous image coordinate
``(u, v) = (c, r)``, exactly. Columns are ``u = 0 .. W-1``, rows are
``v = 0 .. H-1``, a pixel covers ``[c-0.5, c+0.5) x [r-0.5, r+0.5)`` and the image
spans ``[-0.5, W-0.5] x [-0.5, H-0.5]``, so the image centre is at
``((W-1)/2, (H-1)/2)``. :func:`depth_to_points`'s ``v, u = np.mgrid[0:H, 0:W]``
are those pixel centres. :mod:`cadmap`, :mod:`visualhull`, :mod:`render3d` and the
calibration modules all agree with this. The competing OpenGL convention — pixel
*corners* at integers, centres at ``index + 0.5`` — is **not** used anywhere in
this library; mixing the two does not raise, it silently biases every measurement
by half a pixel.

Handedness note: :mod:`render3d` shares this pixel-centre convention and the same
``K``, but its *camera-space axes* are OpenGL-handed (``+Y`` up, ``-Z`` forward).
Its ``depth`` map is already the positive ``+Z`` this module expects, so
``depth_to_points(view["depth"], K)`` is correct as-is; the returned cloud is in
this module's y-down frame, and ``(x, y, z)_here = (x, -y, -z)_render3d`` converts
between the two camera spaces.

References (all public literature — reimplemented, not derived from any product):
- Hartley & Zisserman, *Multiple View Geometry in Computer Vision*, 2nd ed. 2004
  (linear triangulation §12.2, DLT camera resection §7.1, normalized 8-point
  fundamental §11.2, essential decomposition §9.6.2, cheirality §9.6.3).
- Hartley, "In Defense of the Eight-Point Algorithm", PAMI 1997 (normalization).
- Brown, "Close-Range Camera Calibration", 1971 (radial-tangential distortion).
- Fusiello, Trucco & Verri, "A compact algorithm for rectification of stereo
  pairs", Machine Vision and Applications 2000 (calibrated stereo rectification).
"""
from __future__ import annotations

import math
import warnings

import numpy as np

from geometry_validation import check_rotation, integral_value, _notice_one_centre
from arrayform import distant_origin, no_masked as _no_masked, points_n3 as _pts3, refuse_masked

__all__ = [
    "intrinsic_matrix", "decompose_intrinsics", "projection_matrix",
    "project_points", "backproject", "depth_to_points", "normals_from_depth",
    "normals_from_depth_edgeaware",
    "triangulate", "reprojection_error", "solve_pnp",
    "rodrigues", "rotation_log",
    "fundamental_matrix", "essential_matrix", "essential_from_fundamental",
    "decompose_essential", "recover_pose", "epipolar_lines",
    "distort_points", "undistort_points", "stereo_rectify",
]


# --- small helpers ---------------------------------------------------------- #
def _pts2(a) -> np.ndarray:
    a = np.asarray(a, np.float64)
    if a.ndim != 2 or a.shape[1] != 2:
        raise ValueError("expected (N, 2) pixel coordinates, got shape %r" % (a.shape,))
    return a


def _K3(K) -> np.ndarray:
    K = np.asarray(K, np.float64)
    if K.shape != (3, 3):
        raise ValueError("intrinsic matrix K must be 3x3, got %r" % (K.shape,))
    return K


@_no_masked
def rodrigues(rvec) -> np.ndarray:
    """Axis-angle rotation vector (3,) -> rotation matrix (3, 3) (Rodrigues 1840).

    The vector's direction is the rotation axis and its norm the angle in radians.
    Inverse of :func:`rotation_log`. Used to parameterize pose during PnP refinement
    (a minimal 3-DoF representation that stays a valid rotation under +/- updates)."""
    r = np.asarray(rvec, np.float64).ravel()
    if r.size != 3:
        raise ValueError("rotation vector must have 3 elements")
    theta = float(np.linalg.norm(r))
    if theta < 1e-12:
        return np.eye(3)
    k = r / theta
    K = np.array([[0.0, -k[2], k[1]], [k[2], 0.0, -k[0]], [-k[1], k[0], 0.0]])
    return np.eye(3) + np.sin(theta) * K + (1.0 - np.cos(theta)) * (K @ K)


@_no_masked
def rotation_log(R) -> np.ndarray:
    """Rotation matrix (3, 3) -> axis-angle vector (3,). Inverse of :func:`rodrigues`."""
    R = check_rotation(R, "rotation_log", proper=True)
    # ★2026-11-04(外部監査 v0.9.0 F5): 角は arccos でなく atan2(sinθ, cosθ)(arccos は π の近くで桁落ちし、π−1e-9 で
    #   角を 1e-8 外した)。π の近くの軸は対称部 (R+Rᵀ)/2 − cosθ I = (1−cosθ) a aᵀ の最大対角の列から取り、
    #   向きは歪対称部 sinθ·a から取る(以前は向きを見ず、θ < π では逆向きの軸 = 別の回転を返しえた)。
    #   ちょうど π では a と −a は同じ回転で、どちらを返しても rodrigues(·) は R に戻る。
    sv = 0.5 * np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]])   # = sinθ · a
    s = float(np.linalg.norm(sv))
    c = float((np.trace(R) - 1.0) / 2.0)
    theta = float(np.arctan2(s, c))
    if theta < 1e-12:
        return np.zeros(3)
    if np.pi - theta >= 1e-3:
        return theta * sv / s
    aa = (0.5 * (R + R.T) - c * np.eye(3)) / (1.0 - c)                              # = a aᵀ
    i = int(np.argmax(np.diag(aa)))
    a = aa[:, i] / np.sqrt(max(float(aa[i, i]), 1e-300))
    a = a / np.linalg.norm(a)
    if float(a @ sv) < 0.0:
        a = -a
    return theta * a


def _project_camframe(Xc: np.ndarray, K: np.ndarray):
    """Project camera-frame points (N,3) with K -> (uv (N,2), depth (N,))."""
    z = Xc[:, 2]
    bad = ~np.isfinite(z) | (np.abs(z) <= 1e-12)
    if np.any(bad):
        count = int(np.count_nonzero(bad))
        raise ValueError(
            "project_points: %d point(s) have non-finite or zero depth; image is at infinity"
            % count
        )
    xh = Xc @ K.T
    uv = xh[:, :2] / z[:, None]
    if not np.isfinite(uv).all():
        raise ValueError("project_points: projected image coordinates are non-finite")
    return uv, z


# --- intrinsics / projection matrices --------------------------------------- #
@_no_masked
def intrinsic_matrix(fx, fy=None, cx=0.0, cy=0.0, skew=0.0) -> np.ndarray:
    """Assemble a pinhole intrinsic matrix K (3, 3).

    ``fy`` defaults to ``fx`` (square pixels). ``skew`` is the axis-skew term
    (0 for almost every real sensor)."""
    fx = float(fx)
    fy = fx if fy is None else float(fy)
    return np.array([[fx, float(skew), float(cx)],
                     [0.0, fy, float(cy)],
                     [0.0, 0.0, 1.0]])


@_no_masked
def decompose_intrinsics(K) -> dict:
    """Pull ``fx, fy, cx, cy, skew`` back out of a K (3, 3)."""
    K = _K3(K)
    return {"fx": float(K[0, 0]), "fy": float(K[1, 1]),
            "cx": float(K[0, 2]), "cy": float(K[1, 2]), "skew": float(K[0, 1])}


@_no_masked
def projection_matrix(K, R=None, t=None) -> np.ndarray:
    """Build ``P = K @ [R | t]`` from a finite orthonormal ``R``.

    ``R``/``t`` default to the identity pose (camera at the world origin looking
    down +Z).  ``R`` is required to be orthonormal, but det=−1 is accepted for
    coordinate-system changes used by projection paths.
    """
    K = _K3(K)
    R = np.eye(3) if R is None else check_rotation(R, "projection_matrix", proper=False)
    t = np.zeros(3) if t is None else np.asarray(t, np.float64).ravel()
    if R.shape != (3, 3) or t.size != 3:
        raise ValueError("R must be 3x3 and t length-3")
    return K @ np.hstack([R, t[:, None]])


# --- projection / back-projection ------------------------------------------- #
def _pose_offset(R, origin, t):
    """大きな並進の相殺を正確に計算 / Round R @ origin + t only after cancellation."""
    from fractions import Fraction

    anchor = [Fraction(float(x)) for x in origin]
    return np.array([float(sum(Fraction(float(a)) * b for a, b in zip(row, anchor))
                           + Fraction(float(d))) for row, d in zip(R, t)])


def _check_pose_export(local, returned, op):
    """座標系復元に伴う投影ずれを検査 / Check the pixel drift caused by re-expressing the pose."""
    drift = np.max(np.linalg.norm(returned - local, axis=-1))
    rms = np.sqrt(np.mean(np.sum(local * local, axis=-1)))
    if not np.isfinite(drift) or drift > 0.01 * max(1.0, rms):
        raise ValueError(f"{op}: pose cannot be represented at this datum (pixel drift {drift:.6g}); "
                         "supply points in a local coordinate frame")


def _project_points_impl(points, K, R=None, t=None):
    """Unchecked projection implementation for trusted solver-internal calls."""
    P = _pts3(points)
    K = _K3(K)
    R = np.eye(3) if R is None else np.asarray(R, np.float64)
    t = np.zeros(3) if t is None else np.asarray(t, np.float64).ravel()
    if not np.isfinite(P).all() or not np.isfinite(K).all():
        raise ValueError("project_points: points and intrinsic matrix must be finite")
    if not np.isfinite(R).all() or not np.isfinite(t).all():
        raise ValueError("project_points: pose must be finite")
    origin, _ = distant_origin(P) if len(P) else (None, 0)
    Xc = P @ R.T + t if origin is None else (P - origin) @ R.T + _pose_offset(R, origin, t)
    return _project_camframe(Xc, K)


@_no_masked
def project_points(points, K, R=None, t=None):
    """Project world points (N, 3) to pixels. Returns ``(uv (N,2), depth (N,))``.

    ``uv`` is **(x, y)** = (col, row), as in OpenCV. ``camera_calibration`` and ``camera_calibration_lm`` take
    **(row, col)**: give them ``uv[:, ::-1]``. / 画素は (x, y)。較正の関数は (row, col) なので並べ替えて渡す。

    ``depth`` is the camera-frame Z of each point (negative = behind the camera —
    the pixel is still returned but is not physically visible; callers that need
    only visible points should filter on ``depth > 0``)."""
    if R is not None:
        R = check_rotation(R, "project_points", proper=False)
    return _project_points_impl(points, K, R, t)


@_no_masked
def backproject(pixels, depth, K) -> np.ndarray:
    """Lift pixels (N, 2) at camera-frame ``depth`` (scalar or (N,)) to camera-frame
    points (N, 3). Inverse of :func:`project_points` at the identity pose.

    Signed depths place points in front of or behind the camera. Zero depth warns
    and gives the camera origin; for a depth map with missing values, use
    :func:`depth_to_points`. 符号付きの深度を受け取る。深度 0 は警告し、原点を返す。
    欠測を含む深度画像には :func:`depth_to_points` を使う。
    """
    uv = _pts2(pixels)
    K = _K3(K)
    z = np.broadcast_to(np.asarray(depth, np.float64), (uv.shape[0],))
    if (z == 0).any():
        from backend_safe import _notice

        _notice("backproject", "zero depth gives the camera origin. "
                "For depth maps with missing values, use camera.depth_to_points.")
    Kinv = np.linalg.inv(K)
    rays = np.hstack([uv, np.ones((uv.shape[0], 1))]) @ Kinv.T   # (N,3), 3rd col ~1
    rays = rays / rays[:, 2:3]
    return rays * z[:, None]


@_no_masked
def depth_to_points(depth, K, organized: bool = False):
    """Back-project a full depth map (H, W) to a camera-frame point cloud.

    ``depth`` holds metric Z per pixel; non-finite or ``<= 0`` values are treated
    as "no return". With ``organized=False`` (default) returns the finite points
    (M, 3); with ``organized=True`` returns an (H, W, 3) grid with ``NaN`` where the
    depth is invalid (so it lines up pixel-for-pixel with the image, which
    :func:`normals_from_depth` needs).

    **Pixel centres are at integer coordinates**: ``depth[r, c]`` is taken to be
    the depth at the continuous image point ``(u, v) = (c, r)``, *not* at
    ``(c + 0.5, r + 0.5)`` — hence the plain integer ``np.mgrid[0:H, 0:W]`` below.
    Any depth map handed to this function must have been sampled on that same
    grid (``render3d.render_mesh`` and :mod:`cadmap` both are). Feeding a depth map
    rendered on the OpenGL half-integer grid biases the whole cloud by half a
    pixel, which shows up as a *systematic* offset from the true surface (measured
    on a tilted plane at ``fx = 241.4``: every point 3.9e-4 world units off, all on
    the same side) rather than as noise — so it will not look like an error."""
    Z = np.asarray(depth, np.float64)
    if Z.ndim != 2:
        raise ValueError("depth must be a 2-D (H, W) map")
    K = _K3(K)
    H, W = Z.shape
    fx, fy = K[0, 0], K[1, 1]
    cx, cy, s = K[0, 2], K[1, 2], K[0, 1]
    if organized is True and Z.size and np.isfinite(K).all():
        valid = np.isfinite(Z) & (Z > 0.0)
        v = (np.arange(H, dtype=np.float64)[:, None] - cy) / fy
        u = np.arange(W, dtype=np.float64) - cx
        out = np.empty((H, W, 3), dtype=np.float64)
        x = out[..., 0]
        # 演算順を保ち、各座標を出力へ直接書く。
        # Keep the arithmetic order and write each coordinate into the output.
        np.subtract(u, s * v, out=x)
        np.divide(x, fx, out=x)
        for ray, coord in ((x, x), (v, out[..., 1])):
            np.multiply(ray, Z, out=coord)
        out[..., 2] = Z
        np.copyto(out, np.nan, where=~valid[..., None])
        return out
    v, u = np.mgrid[0:H, 0:W].astype(np.float64)
    valid = np.isfinite(Z) & (Z > 0.0)
    # invert the upper-triangular K on the pixel grid (handles skew)
    y = (v - cy) / fy
    x = (u - cx - s * y) / fx
    grid = np.stack([x * Z, y * Z, Z], axis=-1)
    if organized:
        out = grid.copy()
        out[~valid] = np.nan
        return out
    return grid[valid]


@_no_masked
def normals_from_depth(depth, K, smooth: int = 0) -> np.ndarray:
    """Per-pixel surface normal (H, W, 3) from an organized depth map.

    Back-projects the depth to a point grid, takes tangent vectors by central
    differences along image rows/columns and normals as their cross product, then
    orients every normal toward the camera (``-Z``). This is the organized-cloud
    shortcut to :func:`pointcloud.estimate_normals` — no neighbour search needed
    because the depth grid already encodes adjacency. Normals are ``NaN`` where the
    depth itself is invalid (non-finite or ``<= 0``), where a neighbour it needs is
    invalid, and on the one-pixel image border. Every finite normal satisfies
    ``n · X <= 0`` (faces the camera). Central differences straddle depth steps, so
    the one-pixel band along a step (box edge over a floor) gets a wrong normal —
    about 80 deg off in the box-on-floor probe; use
    :func:`normals_from_depth_edgeaware` when steps matter. ``smooth`` optionally box-blurs the
    depth first to tame stereo noise. Feeds grasp approach directions and terrain
    foothold scoring."""
    Z = np.asarray(depth, np.float64)
    if Z.ndim != 2:
        raise ValueError("depth must be a 2-D (H, W) map")
    if smooth and smooth > 1:
        from scipy import ndimage
        Zf = Z.copy()
        m = np.isfinite(Zf) & (Zf > 0)
        Zf[~m] = np.nan
        Zf = ndimage.uniform_filter(np.nan_to_num(Zf), int(smooth)) / np.maximum(
            ndimage.uniform_filter(m.astype(float), int(smooth)), 1e-9)
        Z = np.where(m, Zf, Z)
    grid = depth_to_points(Z, K, organized=True)              # (H,W,3), NaN invalid
    du = np.full_like(grid, np.nan)
    dv = np.full_like(grid, np.nan)
    du[:, 1:-1] = grid[:, 2:] - grid[:, :-2]                   # d/dx (central)
    dv[1:-1, :] = grid[2:, :] - grid[:-2, :]                   # d/dy (central)
    n = np.cross(du, dv)
    norm = np.linalg.norm(n, axis=-1, keepdims=True)
    # ★1.0 前の修正 2026-11-05 abs-floor: 以前は ``norm < 1e-12`` を無効にしていた。外積の長さは長さ² なので、深度 1e-3 m・
    #   fx 5000 px の顕微系では全画素が NaN になった。無効の判定は接線の長さの積に対する
    #   相対量(= 2 本の接線のなす角の正弦が 1e-12 以下)。
    tang = (np.linalg.norm(du, axis=-1) * np.linalg.norm(dv, axis=-1))[..., None]
    n = n / np.where(norm > 1e-12 * tang, norm, np.nan)
    # orient toward the camera centre (origin): a visible surface normal must point
    # back toward the viewpoint, i.e. n . X <= 0 (the ray to the point). Testing
    # only the Z sign is wrong once the surface is viewed obliquely enough that the
    # lateral normal components dominate (a steeply-slanted wall past ~55 deg).
    dotp = np.einsum("...i,...i->...", n, grid)
    flip = dotp > 0
    n[flip] *= -1.0
    # ★2026-11-09 敵対的点検: 中心差分は左右・上下の隣しか使わないので、無効画素
    #   (NaN / 0)そのものにも有限の法線が出ていた。しかも向き合わせの n·X > 0 は
    #   X = NaN で False になり反転されず、穴の画素は全部カメラと逆向きだった
    #   (傾き平面・1 % の穴で 735 画素中 696 画素)。docstring の約束どおり NaN にする。
    n[~np.isfinite(grid).all(axis=-1)] = np.nan
    return n


@_no_masked
def normals_from_depth_edgeaware(depth, K, max_jump_rel: float = 0.02) -> np.ndarray:
    """Per-pixel surface normal (H, W, 3) that does not straddle depth steps.

    Same geometry and conventions as :func:`normals_from_depth` (points from
    :func:`depth_to_points`, tangents along image columns/rows, normal = their
    cross product, oriented so that ``n · X <= 0``), but each tangent is chosen
    per pixel:

    * central difference ``X[c+1] - X[c-1]`` when neither neighbour jumps;
    * a one-sided difference (``X[c+1] - X[c]`` or ``X[c] - X[c-1]``) when only
      one side jumps or is invalid / off the image;
    * ``NaN`` when both sides jump (an isolated pixel, a one-pixel-wide sliver).

    A neighbour "jumps" when ``|Z_nb - Z| > max_jump_rel · Z`` (relative depth
    step, so the same value works at any range and unit). Invalid depth
    (non-finite or ``<= 0``) gives ``NaN``.

    Measured (2026-11-09, box top z=0.8 m on a floor z=1.0 m, 320x240,
    fx=300): :func:`normals_from_depth` is ~80 deg off on the 716-pixel band
    along the edge; this function puts every band pixel within 2 deg (or NaN).
    On a step-free surface it equals :func:`normals_from_depth` to ``1e-12``
    in the interior and additionally fills the one-pixel image border.

    Limits: a surface seen so obliquely that consecutive pixels differ by more
    than ``max_jump_rel`` in depth is treated as a step (raise the threshold for
    grazing views); a real fold without a depth jump is not detected; no
    smoothing is applied (pre-filter the depth, e.g. bilateral, for noisy
    stereo).

    Raises:
        ValueError: ``depth`` is not 2-D, or ``max_jump_rel`` is not a finite
            positive number.
    """
    Z = np.asarray(depth, np.float64)
    if Z.ndim != 2:
        raise ValueError("depth must be a 2-D (H, W) map")
    try:
        thr = float(max_jump_rel)
    except (TypeError, ValueError) as exc:
        raise ValueError("max_jump_rel must be a positive number") from exc
    if not np.isfinite(thr) or thr <= 0.0:
        raise ValueError("max_jump_rel must be a finite positive number, got %r" % (max_jump_rel,))
    grid = depth_to_points(Z, K, organized=True)              # (H,W,3), NaN invalid
    valid = np.isfinite(grid).all(axis=-1)
    Zv = np.where(valid, Z, np.nan)

    def _tangent(axis):
        # neighbours along ``axis`` (+1 / -1); off-image neighbours are NaN
        P = grid
        nxt = np.full_like(P, np.nan)
        prv = np.full_like(P, np.nan)
        zn = np.full_like(Zv, np.nan)
        zp = np.full_like(Zv, np.nan)
        sl_a = [slice(None)] * 2
        sl_b = [slice(None)] * 2
        sl_a[axis] = slice(0, -1)
        sl_b[axis] = slice(1, None)
        nxt[tuple(sl_a)] = P[tuple(sl_b)]
        prv[tuple(sl_b)] = P[tuple(sl_a)]
        zn[tuple(sl_a)] = Zv[tuple(sl_b)]
        zp[tuple(sl_b)] = Zv[tuple(sl_a)]
        with np.errstate(invalid="ignore"):
            ok_n = np.isfinite(zn) & (np.abs(zn - Zv) <= thr * Zv)
            ok_p = np.isfinite(zp) & (np.abs(zp - Zv) <= thr * Zv)
        t = np.full_like(P, np.nan)
        both = ok_n & ok_p
        t[both] = nxt[both] - prv[both]
        only_n = ok_n & ~ok_p
        t[only_n] = nxt[only_n] - P[only_n]
        only_p = ok_p & ~ok_n
        t[only_p] = P[only_p] - prv[only_p]
        return t

    du = _tangent(1)                                           # d/dx (columns)
    dv = _tangent(0)                                           # d/dy (rows)
    n = np.cross(du, dv)
    norm = np.linalg.norm(n, axis=-1, keepdims=True)
    tang = (np.linalg.norm(du, axis=-1) * np.linalg.norm(dv, axis=-1))[..., None]
    with np.errstate(invalid="ignore"):
        n = n / np.where(norm > 1e-12 * tang, norm, np.nan)
    dotp = np.einsum("...i,...i->...", n, grid)
    n[dotp > 0] *= -1.0
    n[~valid] = np.nan
    return n


# --- triangulation ---------------------------------------------------------- #
_TRIANGULATION_REL_TOL = 1e-12


def _exact_echelon(rows, columns):
    """Eliminate the specified columns exactly / 指定列を有理数で消去する。"""
    pivots = []
    for col in range(columns):
        pivot = next((row for row in rows if row[col]), None)
        if pivot is None:
            continue
        rows.remove(pivot)
        pivot = [value / pivot[col] for value in pivot]
        for row in rows:
            factor = row[col]
            if factor:
                row[col:] = [a - factor * b for a, b in zip(row[col:], pivot[col:])]
        pivots.append((col, pivot))
    return pivots


def _shared_camera_centre(P1, P2):
    """Both projections annihilate a common homogeneous point / 2 台の射影中心が一致する。"""
    if np.array_equal(P1[:, :3], P2[:, :3]):
        if np.array_equal(P1[:, 3], P2[:, 3]):
            return True
        # A shared invertible left block makes distinct offsets sufficient, even far from the origin.
        # 左ブロックが共通で可逆なら、原点から遠くても並進項の差で中心を区別できる。
        if np.linalg.matrix_rank(P1[:, :3]) == 3:
            return False
    stacked = np.concatenate((P1, P2))
    if np.linalg.matrix_rank(stacked) == 4:
        return False
    from fractions import Fraction

    return len(_exact_echelon([[Fraction(x) for x in row] for row in stacked], 4)) < 4


def _triangulation_limit(a, b, P1, P2, X):
    """Resolve a weak DLT system / 条件の悪い DLT 系で平行かを厳密に判定する。"""
    from fractions import Fraction

    rows = []
    for uv, P in ((a, P1), (b, P2)):
        last = list(map(Fraction, P[2]))
        for px, row in zip(uv, P[:2]):
            px = Fraction(px)
            rows.append([px * z - Fraction(v) for z, v in zip(last, row)])
    pivots = _exact_echelon(rows, 3)
    if len(pivots) < 3:
        return None
    if X[3]:
        with np.errstate(over="ignore"):
            return X[:3] / X[3]
    # The homogeneous weight rounded to zero / 丸めで同次座標の分母がゼロになった。
    xyz = [Fraction(0)] * 3
    for col, row in reversed(pivots):
        xyz[col] = -row[3] - sum(row[j] * xyz[j] for j in range(col + 1, 3))
    try:
        return np.array(xyz, dtype=float)
    except OverflowError:
        return None


@_no_masked
def triangulate(uv1, uv2, P1, P2, return_mask=False) -> np.ndarray:
    """Linear (DLT) triangulation of matched pixels from two views (H&Z §12.2).

    ``uv1``/``uv2`` are (N, 2) corresponding pixels; ``P1``/``P2`` the 3x4
    projection matrices (see :func:`projection_matrix`). Returns the reconstructed
    world points (N, 3). Near-parallel rays can yield poorly conditioned finite points.
    Identical cameras, or cameras
    with the same centre, return NaN in every row because depth is undefined.
    Individual rows become NaN when the point is at infinity, indeterminate, or
    outside the finite output range. If ``return_mask=True``, it
    returns ``(points, degenerate_mask)`` where true marks those rows.

    :func:`reconstruction.triangulate_points` can instead warn and return the
    origin for coincident cameras. 射影中心が一致すると
    :func:`reconstruction.triangulate_points` は警告して原点を返すことがある。

    射影中心が一致するカメラでは奥行きが求まらず、全点を NaN として退化を示す。
    平行に近い有限点は返すが、その位置は誤差に敏感になる。
    Raises ``ValueError`` for malformed or non-finite points/projection matrices.
    """
    a = _pts2(uv1)
    b = _pts2(uv2)
    if a.shape != b.shape:
        raise ValueError("uv1 and uv2 must have the same shape")
    if not np.isfinite(a).all() or not np.isfinite(b).all():
        raise ValueError("uv1 and uv2 must contain only finite values")
    P1 = np.asarray(P1, np.float64)
    P2 = np.asarray(P2, np.float64)
    if P1.shape != (3, 4) or P2.shape != (3, 4):
        raise ValueError("P1/P2 must be 3x4 projection matrices")
    if not np.isfinite(P1).all() or not np.isfinite(P2).all():
        raise ValueError("P1/P2 must contain only finite values")
    return _triangulate_dlt(a, b, P1, P2, return_mask)


def _triangulate_dlt(a, b, P1, P2, return_mask):
    """Triangulate checked inputs / 検査済みの入力を三角測量する。"""
    N = a.shape[0]
    out = np.full((N, 3), np.nan)
    if N and _shared_camera_centre(P1, P2):
        if return_mask:                                  # the mask tells it
            return out, np.ones(N, dtype=bool)
        _notice_one_centre("triangulate", "every point is NaN")
        return out
    degenerate = np.zeros(N, dtype=bool)
    for i in range(N):
        A = np.stack([
            a[i, 0] * P1[2] - P1[0],
            a[i, 1] * P1[2] - P1[1],
            b[i, 0] * P2[2] - P2[0],
            b[i, 1] * P2[2] - P2[1],
        ])
        _, s, Vt = np.linalg.svd(A, full_matrices=True)
        X = Vt[-1]
        if abs(X[3]) <= _TRIANGULATION_REL_TOL or s[-2] <= s[0] * _TRIANGULATION_REL_TOL:
            point = _triangulation_limit(a[i], b[i], P1, P2, X)
        else:
            point = X[:3] / X[3]
        if point is not None and np.isfinite(point).all():
            out[i] = point
        else:
            degenerate[i] = True
    return (out, degenerate) if return_mask else out


@_no_masked
def reprojection_error(points3d, uv, K, R=None, t=None) -> np.ndarray:
    """Per-point reprojection error in pixels: ``||project(X; R,t) - uv||`` (N,).

    Small errors mean the pose projects close to the observations. Several poses
    can give equally small errors. Large errors can indicate outliers or a wrong pose.
    誤差が小さくても姿勢が一意に定まるとは限らない。"""
    uv = _pts2(uv)
    proj, _ = project_points(points3d, K, R, t)
    return np.linalg.norm(proj - uv, axis=1)


# --- PnP: object 6-DoF pose from 2-D<->3-D correspondences ------------------ #
def _pnp_dlt(X: np.ndarray, uv: np.ndarray, K: np.ndarray):
    """DLT resection giving an initial (R, t) with known K (H&Z §7.1).

    Solves for [R|t] (up to sign/scale) in normalized image coordinates, then
    projects the 3x3 block back onto SO(3) with an SVD and fixes scale + cheirality.
    """
    Kinv = np.linalg.inv(K)
    m = np.hstack([uv, np.ones((uv.shape[0], 1))]) @ Kinv.T     # normalized rays
    m = m[:, :2] / m[:, 2:3]
    N = X.shape[0]
    A = np.zeros((2 * N, 12))
    Xh = np.hstack([X, np.ones((N, 1))])
    A[0::2, :4] = Xh
    A[1::2, 4:8] = Xh
    A[0::2, 8:] = -m[:, 0, None] * Xh
    A[1::2, 8:] = -m[:, 1, None] * Xh
    _, _, Vt = np.linalg.svd(A, full_matrices=False)
    M = Vt[-1].reshape(3, 4)

    def extract(Mm):
        U, S, Vt2 = np.linalg.svd(Mm[:, :3])
        Rr = U @ Vt2
        if np.linalg.det(Rr) < 0:
            Rr = -Rr
        scale = 1.0 / np.mean(S)
        tt = Mm[:, 3] * scale
        return Rr, tt

    best = None
    for sign in (1.0, -1.0):
        R0, t0 = extract(sign * M)
        # the sign of t is tied to the sign of M; pick the (R, t) whose points sit
        # in front of the camera (positive depth) with the lower reprojection error
        depth = (X @ R0.T + t0)[:, 2]
        front = float((depth > 0).mean())
        err = float(np.mean(reprojection_error(X, uv, K, R0, t0)))
        score = (front, -err)
        if best is None or score > best[0]:
            best = (score, R0, t0)
    return best[1], best[2]


def _coplanar(X: np.ndarray, tol: float = 1e-6) -> bool:
    """True if the 3-D points lie (near-)coplanar — where general DLT resection is
    rank-deficient and returns garbage. Ratio of the smallest to largest spread."""
    c = X - X.mean(0)
    s = np.linalg.svd(c, compute_uv=False)
    return bool(s[-1] <= tol * s[0])


def _pnp_planar(X: np.ndarray, uv: np.ndarray, K: np.ndarray):
    """Pose init for a coplanar target via the plane->image homography (H&Z §8.1.1).

    General DLT resection is degenerate for planar points; instead fit a homography
    from the model's own in-plane coordinates to the normalized image points and
    decompose it into (R, t). Returns an initial (R, t) for the LM refinement."""
    c = X.mean(0)
    Xc = X - c
    _, _, Vt = np.linalg.svd(Xc, full_matrices=False)  # full_matrices=False: U は捨てるのに (N,N) を確保していた(2026-09-06 実測 20000 点で 3.73 s / 3.2 GB → 0.88 ms、Vt はビット一致)
    B = Vt.T                                        # columns: 2 in-plane axes + normal
    if np.linalg.det(B) < 0:                        # SVD basis may be a reflection;
        B[:, 2] = -B[:, 2]                          # flip the (unused) normal -> det +1
    p2 = Xc @ B[:, :2]                              # (N,2) planar model coords
    Kinv = np.linalg.inv(K)
    m = np.hstack([uv, np.ones((uv.shape[0], 1))]) @ Kinv.T
    m = m[:, :2] / m[:, 2:3]
    # homography DLT: p2 (homogeneous) -> m, on Hartley-normalised coordinates
    # (H&Z Alg. 4.2). Without the normalisation the 3 outliers of a 20-point
    # board pulled the start to t_z = 0 (true 2.5) and LM never recovered
    # (median translation error 90 %, cv2.solvePnP 5.5 %; 2026-11-09 audit).
    N = X.shape[0]
    p2h, T1 = _normalize_2d(p2)
    mh, T2 = _normalize_2d(m)
    A = np.zeros((2 * N, 9))
    for i in range(N):
        x, y = p2h[i, :2]
        u, v = mh[i, :2]
        A[2 * i] = [-x, -y, -1, 0, 0, 0, u * x, u * y, u]
        A[2 * i + 1] = [0, 0, 0, -x, -y, -1, v * x, v * y, v]
    _, _, Vt2 = np.linalg.svd(A, full_matrices=A.shape[0] < A.shape[1])
    H = np.linalg.inv(T2) @ Vt2[-1].reshape(3, 3) @ T1
    best = None
    for s in (1.0, -1.0):
        lam = s / max(0.5 * (np.linalg.norm(H[:, 0]) + np.linalg.norm(H[:, 1])), 1e-12)
        r1, r2, t_h = lam * H[:, 0], lam * H[:, 1], lam * H[:, 2]
        r3 = np.cross(r1, r2)
        U, _, Vt3 = np.linalg.svd(np.stack([r1, r2, r3], 1))
        Rh = U @ Vt3
        if np.linalg.det(Rh) < 0:
            Rh = -Rh
        R_full = Rh @ B.T                           # plane-frame -> original model frame
        t_full = t_h - R_full @ c
        err = float(np.mean(reprojection_error(X, uv, K, R_full, t_full)))
        front = float(((X @ R_full.T + t_full)[:, 2] > 0).mean())
        score = (front, -err)
        if best is None or score > best[0]:
            best = (score, R_full, t_full)
    return best[1], best[2]


# General DLT resection is rank-deficient long before the exact-coplanarity gate
# (1e-6) fires: on a 0.6 m board with sub-millimetre relief (thickness ratio
# 4e-6 .. 4e-2) it returned translations 90-100 % wrong (2026-11-09 audit,
# 20 points / 0.5 px noise / 30 poses: 30/30, 27/30, 12/30 failures at ratios
# 4e-6, 4e-4, 4e-3; cv2.solvePnP 0/30). The first fix tried the planar start only
# below a thickness ratio of 0.1, which left a step at the switch (independent
# review 2026-11-09: 8 points, ratios 0.11-0.36, 1 of 30 poses lost per cell; with
# 3 outliers the median translation error jumped from 0.044 to 0.48). The planar
# start is now always a candidate; the cost is one extra LM run.


def _thickness_ratio(X: np.ndarray) -> float:
    """Smallest / largest singular value of the centred 3-D points (0 = planar)."""
    c = X - X.mean(0)
    s = np.linalg.svd(c, compute_uv=False)
    return float(s[-1] / s[0]) if s[0] > 0 else 0.0


def _pnp_init(X: np.ndarray, uv: np.ndarray, K: np.ndarray):
    """Initial pose for PnP: homography-based for coplanar targets, DLT otherwise.

    Single-candidate start kept for callers that want one guess; :func:`solve_pnp`
    itself refines every pose from :func:`_pnp_candidates`."""
    if _coplanar(X):
        return _pnp_planar(X, uv, K)
    return _pnp_dlt(X, uv, K)


def _pnp_candidates(X: np.ndarray, uv: np.ndarray, K: np.ndarray, *, coplanar: bool):
    """Initial poses to refine. Exactly coplanar -> planar only; otherwise both the
    DLT start and the planar (best-fit plane homography) start, whatever the
    thickness — the caller keeps the refined pose with the lower cost, so there is
    no switch point at which the accuracy steps."""
    if coplanar:
        return [_pnp_planar(X, uv, K)]
    cands = []
    try:
        cands.append(_pnp_dlt(X, uv, K))
    except np.linalg.LinAlgError:
        pass
    cands.append(_pnp_planar(X, uv, K))
    return cands


def _pnp_refine(X, uv, K, R0, t0, iters):
    """Levenberg-Marquardt refinement of the reprojection error from (R0, t0).
    Returns (R, t, cost) with cost = sum of squared pixel residuals."""
    xi = np.concatenate([rotation_log(R0), t0])                # (6,)
    lam = 1e-3

    def residual(xi):
        R = rodrigues(xi[:3])
        t = xi[3:]
        proj, _ = _project_points_impl(X, K, R, t)
        return (proj - uv).ravel()

    r = residual(xi)
    cost = float(r @ r)
    for _ in range(int(iters)):
        # numeric Jacobian (2N x 6) via forward differences
        J = np.empty((r.size, 6))
        eps = 1e-6
        for j in range(6):
            dxi = xi.copy()
            dxi[j] += eps
            J[:, j] = (residual(dxi) - r) / eps
        H = J.T @ J
        g = J.T @ r
        # Levenberg-Marquardt damped step
        step = np.linalg.solve(H + lam * np.diag(np.diag(H) + 1e-12), -g)
        xi_new = xi + step
        r_new = residual(xi_new)
        cost_new = float(r_new @ r_new)
        if cost_new < cost:
            xi, r, cost, lam = xi_new, r_new, cost_new, max(lam * 0.5, 1e-9)
            if np.linalg.norm(step) < 1e-10:
                break
        else:
            lam = min(lam * 4.0, 1e6)
    return rodrigues(xi[:3]), xi[3:], cost


def _pnp_deepest(X, R, t, cost, refine_from):
    """A flat (or nearly flat) model fits a picture almost equally well when it is mirrored
    about the line of sight, and a refinement can stop in either valley, or on a shallow one
    beside them. Mirror the answer, refine again, and keep the result when it is clearly
    lower; repeat from there. ``refine_from(R, t, n) -> (R, t, cost)`` takes ``n`` steps;
    ``cost`` in px^2."""
    middle = X.mean(0)
    _, spread, axes = np.linalg.svd(X - middle, full_matrices=False)
    if spread[2] > 0.3 * spread[1]:                            # a solid model has one valley
        return R, t, cost
    flat = np.eye(3) - 2.0 * np.outer(axes[2], axes[2])
    enough = 1e-12 * X.shape[0]

    def settle(R0, t0, cost0):
        """The valley floor can be long: go on while a few more steps still lower the cost."""
        for _ in range(10):
            R1, t1, cost1 = refine_from(R0, t0, 5)
            if not cost1 < cost0 * (1.0 - 1e-6) - enough:
                break
            R0, t0, cost0 = refine_from(R1, t1, 30)
        return R0, t0, cost0

    R, t, cost = settle(R, t, cost)
    at_R, at_t = R, t
    for _ in range(3):
        c = at_R @ middle + at_t
        size = float(np.linalg.norm(c))
        if not size > 0.0:
            break
        sight = c / size
        R1 = (np.eye(3) - 2.0 * np.outer(sight, sight)) @ at_R @ flat
        at_R, at_t, cost1 = settle(*refine_from(R1, c - R1 @ middle, 30))
        if (np.isfinite(cost1) and cost1 < cost * (1.0 - 1e-6) - enough
                and np.all((X @ at_R.T + at_t)[:, 2] > 0)):
            R, t, cost = at_R, at_t, cost1
    return R, t, cost


def _pnp_normal_ratio(offsets, R, image, depth, K):
    """正規行列の最小/最大固有値比。 / Smallest/largest eigenvalue ratio of J.T @ J."""
    # 重心まわりに回し、並進の単位を点群の幅にそろえる。
    # Rotate about the centroid and measure translation in units of the target span.
    arms = (offsets - offsets.mean(axis=0)) @ R.T
    # 共通倍率は固有値比を変えない。 / Common factors cancel in the eigenvalue ratio.
    scale = max(np.max(np.abs(K[:2])), np.max(np.abs(image)))
    if scale == 0.0:
        return 0.0
    gradient = np.broadcast_to(K[:2] / scale, (len(offsets), 2, 3)).copy()
    gradient[:, :, 2] -= image / scale
    gradient *= (np.min(np.abs(depth)) / depth)[:, None, None]
    jacobian = np.concatenate((np.cross(arms[:, None, :], gradient), gradient), axis=2).reshape(-1, 6)
    # J の特異値から求め、J.T @ J の丸めで弱い方向を失わない。
    # Use J's singular values to resolve weak directions without forming J.T @ J.
    s = np.linalg.svd(jacobian, compute_uv=False)
    return float((s[-1] / s[0]) ** 2) if s[0] > 0 else 0.0


@_no_masked
def solve_pnp(points3d, uv, K, iters: int = 30, refine: bool = True):
    """Recover object/camera 6-DoF pose ``(R, t)`` from >=6 3-D<->2-D matches.

    Given a known 3-D model (``points3d``, N>=6) and where its points land in the
    image (``uv``) under a calibrated camera (``K``), returns the rotation ``R``
    (3, 3) and translation ``t`` (3,) that map the model into the camera frame
    (``X_cam = R @ X_model + t``). This is the "perspective-n-point" problem — the
    2-D-to-6-DoF step a robot uses to know where a recognised object sits before
    grasping it. DLT initialisation (H&Z §7.1) followed by Gauss-Newton /
    Levenberg-Marquardt refinement of the reprojection error.

    Returns ``(R, t, rms)`` where ``rms`` is the final RMS reprojection error in
    pixels. A small ``rms`` means the returned pose projects close to the
    input pixels. Several poses can fit those pixels about equally well.
    ``rms`` は入力画素とのずれを示す。ずれが小さくても姿勢が一意に定まるとは限らない。

    Collinear or coincident model points raise ``ValueError``: rotation about
    the line is undetermined. An ill-conditioned reprojection normal matrix
    at the returned fit (smallest/largest eigenvalue ratio at most 1e-12)
    emits ``RuntimeWarning`` and the pose is still returned. The check uses
    rotations about the model centroid and translations scaled by the target span.
    モデル点が一直線上または一点にある場合は拒否する。解での再投影の正規行列が悪条件なら、
    姿勢を返した上で ``RuntimeWarning`` で知らせる。

    遠い原点では局所座標で解き、返す姿勢で再投影誤差を測る。 / At a distant datum,
    the fit uses local coordinates and RMS measures the returned pose in the original frame.
    A datum that changes camera visibility or shifts a projection by over 0.01 px
    (or 1% of the local fit RMS, if larger) raises ``ValueError``.

    Initialisation: exactly coplanar models use the plane->image homography;
    every other model gets *both* the homography of its best-fit plane and the
    DLT start, each refined, and the pose with the lower reprojection cost
    (points in front of the camera first) is returned. (Thin models — a machined
    plate with sub-millimetre relief, a planar marker with height error — are
    where DLT alone fails; trying both everywhere avoids a step at any
    thickness threshold.)
    Before 2026-11-09 thin models went to DLT alone, which is rank-deficient
    there and returned translations 90-100 % wrong with rms 500-2000 px
    (cv2.solvePnP was correct on the same input).

    Flat models: the picture of a small, distant or nearly face-on plane fits two
    poses about equally well (mirrored about the line of sight). Both are refined
    and the one with the lower error is returned; with noise that can still be the
    wrong one, and ``rms`` does not tell. ``frame_from_marks`` gives both poses, says when
    they cannot be told apart, and adds the error of the pose: use it for flat marks.

    Limits (read ``rms``):

    - Not robust to outliers: this is plain least squares. With mismatched
      correspondences use :func:`pnp3d.pnp_ransac` (``fs.pnp_ransac``). A
      ``rms`` far above the measurement noise (several px for sub-pixel
      corners) means the pose is not trustworthy.
    - Raises ``ValueError`` for non-finite ``points3d`` / ``uv`` / ``K``,
      mismatched lengths or fewer than 6 points."""
    X = _pts3(points3d)
    uv = _pts2(uv)
    K = _K3(K)
    if X.shape[0] != uv.shape[0]:
        raise ValueError("points3d and uv must have the same length")
    if X.shape[0] < 6:
        raise ValueError("PnP needs at least 6 correspondences, got %d; for 4 or 5 marks in one plane, such as the "
                         "corners of a board, use frame_from_marks with pixel_sd" % X.shape[0])
    if not (np.isfinite(X).all() and np.isfinite(uv).all() and np.isfinite(K).all()):
        raise ValueError("solve_pnp: points3d, uv and K must be finite (NaN/inf found)")
    origin, world_span = distant_origin(X)
    span = world_span
    if origin is not None:
        world = X
        X = (X - origin) / span
        span = 1.0
    # 一度の SVD で共線性と平面性を調べる。 / Use one SVD for the line and plane tests.
    spread = np.linalg.svd(X - X.mean(0), compute_uv=False)
    if spread[1] <= np.finfo(X.dtype).eps * max(X.shape) * spread[0]:
        raise ValueError("solve_pnp: the 3-D model points are collinear or coincident, which leaves the rotation about "
                         "the line undetermined. Add points that are not on the line, for example a corner of the part, "
                         "and call it again")
    best = None
    for R0, t0 in _pnp_candidates(X, uv, K, coplanar=spread[-1] <= 1e-6 * spread[0]):
        if refine:
            R, t, cost = _pnp_refine(X, uv, K, R0, t0, iters)
        else:
            R, t = R0, t0
            cost = float(np.sum(reprojection_error(X, uv, K, R, t) ** 2))
        front = float(((X @ R.T + t)[:, 2] > 0).mean())
        score = (front, -cost)
        if best is None or score > best[0]:
            best = (score, R, t)
    R, t = best[1], best[2]
    if refine and best[0][0] == 1.0:
        def refine_from(R1, t1, n):                            # small turns from R1: a rotation vector near 180 deg stalls
            turn, t2, cost = _pnp_refine(X @ R1.T, uv, K, np.eye(3), t1, n)
            return turn @ R1, t2, cost

        R, t, _ = _pnp_deepest(X, R, t, -best[0][1], refine_from)
    if origin is not None:
        image, depth = _project_camframe(X @ R.T + t, K)
        try:
            t = _pose_offset(R, -origin, world_span * t)
            exported, exported_depth = _project_points_impl(world, K, R, t)
        except (OverflowError, ValueError) as exc:
            raise ValueError(f"solve_pnp: pose cannot be represented at this datum ({exc})") from exc
        if np.any((depth > 0) != (exported_depth > 0)):
            raise ValueError("solve_pnp: pose cannot be represented at this datum (point visibility changes)")
        _check_pose_export(image - uv, exported - uv, "solve_pnp")
        residual = exported - uv
    else:
        image, depth = _project_points_impl(X, K, R, t)
        residual = image - uv
    rms = float(np.sqrt(np.mean(np.linalg.norm(residual, axis=1) ** 2)))
    normal_ratio = _pnp_normal_ratio((X - X[0]) / span, R, image, depth, K)
    if normal_ratio <= 1e-12:
        warnings.warn(f"solve_pnp: rotation is poorly determined for a nearly collinear model. "
                      f"The fit has an ill-conditioned reprojection normal matrix (eigenvalue ratio {normal_ratio:.2g}). "
                      "Use model points that spread away from a line and cover the image", RuntimeWarning, stacklevel=3)
    return R, t, rms


# --- epipolar geometry ------------------------------------------------------ #
def _normalize_2d(pts: np.ndarray):
    """Hartley isotropic normalization: translate to centroid, scale mean dist to
    sqrt(2). Returns (normalized pts (N,3 homog), transform T (3,3))."""
    c = pts.mean(0)
    d = np.sqrt(((pts - c) ** 2).sum(1)).mean()
    s = np.sqrt(2.0) / d if d > 1e-12 else 1.0
    T = np.array([[s, 0, -s * c[0]], [0, s, -s * c[1]], [0, 0, 1.0]])
    ph = np.hstack([pts, np.ones((pts.shape[0], 1))]) @ T.T
    return ph, T


@_no_masked
def fundamental_matrix(uv1, uv2) -> np.ndarray:
    """Fundamental matrix F (3, 3) from >=8 correspondences by the normalized
    eight-point algorithm (Hartley 1997), with the rank-2 constraint enforced.

    F relates matched pixels across two *uncalibrated* views: ``x2^T F x1 = 0``
    for homogeneous pixels ``x1, x2``."""
    a = _pts2(uv1)
    b = _pts2(uv2)
    if a.shape != b.shape or a.shape[0] < 8:
        raise ValueError("need >= 8 equal-count correspondences")
    if not np.isfinite(a).all() or not np.isfinite(b).all():
        raise ValueError("correspondences must contain only finite values")
    ah, T1 = _normalize_2d(a)
    bh, T2 = _normalize_2d(b)
    u1, v1 = ah[:, 0], ah[:, 1]
    u2, v2 = bh[:, 0], bh[:, 1]
    A = np.stack([u2 * u1, u2 * v1, u2, v2 * u1, v2 * v1, v2, u1, v1, np.ones_like(u1)], 1)
    _, sA, Vt = np.linalg.svd(A, full_matrices=A.shape[0] < A.shape[1])
    rank_ratio = sA[7] / sA[0] if sA[0] > 0.0 else 0.0
    if not np.isfinite(rank_ratio) or rank_ratio <= 1e-12:
        raise ValueError(
            "degenerate correspondences: eight-point design matrix has "
            "insufficient rank (rank < 8)"
        )
    F = Vt[-1].reshape(3, 3)
    U, S, Vt2 = np.linalg.svd(F)                # enforce rank 2
    S[2] = 0.0
    F = U @ np.diag(S) @ Vt2
    F = T2.T @ F @ T1                           # denormalize
    scale = F[2, 2] if abs(F[2, 2]) > 1e-12 else np.linalg.norm(F)
    if not np.isfinite(scale) or abs(scale) <= np.finfo(float).tiny:
        raise ValueError("degenerate correspondences: fundamental matrix has no finite scale")
    return F / scale


@_no_masked
def essential_matrix(uv1, uv2, K, K2=None) -> np.ndarray:
    """Essential matrix E (3, 3) from >=8 correspondences of a *calibrated* pair.

    Normalizes the pixels by ``K`` (and ``K2`` for the second camera, default
    ``K``), runs the eight-point algorithm on the normalized rays, then forces the
    two non-zero singular values equal (the essential-matrix constraint, H&Z §11.7).
    ``x2n^T E x1n = 0`` for normalized rays ``xn = K^-1 x``.

    Exact planar or pure-rotation correspondences can make the eight-point design rank deficient
    and raise ``ValueError``. With noise, a small epipolar residual can still leave relative pose
    ambiguous. Use :func:`twoview.recover_pose` to check for planar or pure-rotation degeneracy.
    平面・純回転の対応で設計行列が階数不足になると ``ValueError``。雑音があると残差が小さくても相対姿勢が不定になり得る。
    """
    a = _pts2(uv1)
    b = _pts2(uv2)
    if a.shape != b.shape:
        raise ValueError("need equal-count correspondences")
    if a.shape[0] < 8:
        raise ValueError("need >= 8 correspondences")
    if not np.isfinite(a).all() or not np.isfinite(b).all():
        raise ValueError("correspondences must contain only finite values")
    K = _K3(K)
    K2 = K if K2 is None else _K3(K2)
    Ki1, Ki2 = np.linalg.inv(K), np.linalg.inv(K2)
    an = (np.hstack([a, np.ones((a.shape[0], 1))]) @ Ki1.T)[:, :2]
    bn = (np.hstack([b, np.ones((b.shape[0], 1))]) @ Ki2.T)[:, :2]
    ah, T1 = _normalize_2d(an)
    bh, T2 = _normalize_2d(bn)
    u1, v1 = ah[:, 0], ah[:, 1]
    u2, v2 = bh[:, 0], bh[:, 1]
    A = np.stack([u2 * u1, u2 * v1, u2, v2 * u1, v2 * v1, v2, u1, v1, np.ones_like(u1)], 1)
    _, sA, Vt = np.linalg.svd(A, full_matrices=A.shape[0] < A.shape[1])
    rank_ratio = sA[7] / sA[0] if sA[0] > 0.0 else 0.0
    if not np.isfinite(rank_ratio) or rank_ratio <= 1e-12:
        raise ValueError(
            "degenerate correspondences: essential eight-point design matrix "
            "has insufficient rank (rank < 8)"
        )
    E = Vt[-1].reshape(3, 3)
    E = T2.T @ E @ T1
    U, S, Vt2 = np.linalg.svd(E)
    s = (S[0] + S[1]) / 2.0
    E = U @ np.diag([s, s, 0.0]) @ Vt2
    return E


@_no_masked
def essential_from_fundamental(F, K, K2=None) -> np.ndarray:
    """``E = K2^T @ F @ K`` — convert a fundamental matrix to essential given the
    intrinsics of both cameras (``K2`` defaults to ``K``)."""
    F = np.asarray(F, np.float64)
    if F.shape != (3, 3) or not np.isfinite(F).all():
        raise ValueError("F must be a finite 3x3 fundamental matrix")
    s = np.linalg.svd(F, compute_uv=False)
    if s[0] <= 0.0 or s[1] <= 1e-12 * s[0]:
        raise ValueError("degenerate fundamental matrix: rank < 2")
    K = _K3(K)
    K2 = K if K2 is None else _K3(K2)
    return K2.T @ F @ K


@_no_masked
def decompose_essential(E):
    """Factor an essential matrix into the four possible relative poses (H&Z §9.6.2).

    Returns ``(R1, R2, t)``: the two rotation candidates and a unit translation
    direction. The physical pose is one of ``(R1, +t), (R1, -t), (R2, +t),
    (R2, -t)`` — :func:`recover_pose` picks it by cheirality."""
    E = np.asarray(E, np.float64)
    U, _, Vt = np.linalg.svd(E)
    if np.linalg.det(U) < 0:
        U = -U
    if np.linalg.det(Vt) < 0:
        Vt = -Vt
    W = np.array([[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]])
    R1 = U @ W @ Vt
    R2 = U @ W.T @ Vt
    t = U[:, 2]
    return R1, R2, t / max(np.linalg.norm(t), 1e-12)


@_no_masked
def recover_pose(E, uv1, uv2, K, K2=None):
    """Select the physically valid relative pose from an essential matrix.

    Tries all four ``decompose_essential`` candidates, triangulates the
    correspondences for each, and returns the ``(R, t, mask)`` under which the most
    points lie in front of both cameras (cheirality, H&Z §9.6.3). ``R, t`` map the
    first camera frame to the second (``X2 = R @ X1 + t``); ``mask`` marks the
    triangulated points that are in front of both.

    Raises ``ValueError`` when *no* candidate puts a single point in front of both
    cameras: the pair is degenerate (zero baseline / pure rotation, all-identical
    correspondences) and the cheirality test cannot pick a pose, so returning the
    arbitrary best-of-four would be a silent fabrication."""
    a = _pts2(uv1)
    b = _pts2(uv2)
    K = _K3(K)
    K2 = K if K2 is None else _K3(K2)
    # 縮退の第一関門(視差の存在検定): 純回転ペアでは両画像の視線ベクトル集合が
    # 「単一の回転」で厳密に重なる(視差ゼロ)。Kabsch で最適回転を当て、残差角の
    # 中央値が実質ゼロなら、三角測量に基づくどんな後段判定too不安定
    # (無限遠点は再投影が正確に一致してしまう — CI の BLAS 差で実証)なので、
    # ここで幾何学的に拒否する。健全な並進ペアは視差が視野内で変化するため、
    # どの単一回転でも残差が残る。
    # First degeneracy gate — a parallax-existence test. For a pure-rotation
    # pair the two bearing-ray sets align EXACTLY under one rotation (Kabsch
    # residual ~ 0). Triangulation-based gates are unreliable here because
    # points at infinity reproject perfectly (seen across CI BLAS builds), so
    # the rejection must happen before triangulation.
    r1 = np.column_stack([a, np.ones(len(a))]) @ np.linalg.inv(K).T
    r2 = np.column_stack([b, np.ones(len(b))]) @ np.linalg.inv(K2).T
    r1 /= np.linalg.norm(r1, axis=1, keepdims=True)
    r2 /= np.linalg.norm(r2, axis=1, keepdims=True)
    U, _, Vt = np.linalg.svd(r2.T @ r1)
    S = np.diag([1.0, 1.0, np.sign(np.linalg.det(U @ Vt))])
    R_fit = U @ S @ Vt                               # 最良の r1→r2 回転
    resid = np.linalg.norm(r2 - r1 @ R_fit.T, axis=1)
    if float(np.median(resid)) < 1e-9:               # 視差ゼロ = 純回転/ゼロ基線
        raise ValueError("degenerate correspondences (zero baseline / pure "
                         "rotation): the bearing rays align under a single "
                         "rotation — there is no parallax to triangulate")
    R1, R2, t = decompose_essential(E)
    P1 = projection_matrix(K)                                  # [I | 0]
    best = None
    for R in (R1, R2):
        for sign in (1.0, -1.0):
            tt = sign * t
            P2 = projection_matrix(K2, R, tt)
            X, degenerate = triangulate(a, b, P1, P2, return_mask=True)
            z1 = X[:, 2]
            z2 = (X @ R.T + tt)[:, 2]
            valid = (~degenerate) & np.isfinite(X).all(axis=1)
            infront = valid & (z1 > 0) & (z2 > 0)
            n = int(infront.sum())
            if best is None or n > best[0]:
                best = (n, R, tt, infront)
    if best[0] == 0:                            # cheirality decided nothing
        raise ValueError("degenerate correspondences (zero baseline / pure "
                         "rotation): no pose puts any point in front of both cameras")
    # 縮退の第二関門(BLAS 頑健化): 純回転ペアでは三角測量が幾何と整合しないため、
    # 「前方に来た点」の再投影が大きく外れる。best==0 の厳密ゼロ判定は丸め方向で
    # すり抜ける(CI の OpenBLAS で実測)ので、勝者候補の再投影誤差でも判定する。
    # Second degeneracy gate: with a pure-rotation pair the triangulation is
    # geometrically inconsistent, so even the winning candidate reprojects far
    # off. The exact best==0 test can be defeated by rounding direction (seen
    # on CI's OpenBLAS); a healthy pose reprojects to sub-pixel here.
    n_best, R, tt, infront = best
    if n_best > 0:
        Xw, degenerate = triangulate(
            a, b, P1, projection_matrix(K2, R, tt), return_mask=True
        )
        valid = infront & ~degenerate & np.isfinite(Xw).all(axis=1)
        Xw = Xw[valid]
        uvr, _ = _project_points_impl(Xw, K2, R, tt)
        err = np.linalg.norm(uvr - b[valid], axis=1)
        if float(np.median(err)) > 10.0:        # px — 健全ペアは合成でも実写でも桁下
            raise ValueError("degenerate correspondences (zero baseline / pure "
                             "rotation): triangulated points do not reproject "
                             "(median error %.1f px)" % float(np.median(err)))
    return best[1], best[2], best[3]


def epipolar_lines(F, uv, which: int = 2) -> np.ndarray:
    """Epipolar lines induced by points through a fundamental matrix.

    ``which=2`` (default): lines ``l2 = F @ x1`` in image 2 for points ``uv`` in
    image 1. ``which=1``: lines ``l1 = F^T @ x2`` in image 1 for points in image 2.
    Each returned row ``[a, b, c]`` is the line ``a*u + b*v + c = 0``, normalized so
    ``a^2 + b^2 = 1```, independent of the scale of ``F`` up to the sign of the
    coefficients. An epipole or a line at infinity has no finite unit normal
    and produces an all-NaN row. Non-finite input raises ``ValueError``.

    基礎行列の尺度にかかわらず法線を単位長にする。エピポールや無限遠直線の行は NaN。
    """
    if type(which) is not int:
        refuse_masked(which, "epipolar_lines: which")
        try:
            which = integral_value(which, "epipolar_lines which")
        except ValueError:
            raise ValueError("epipolar_lines which must be 1 or 2 (got %r)" % (which,)) from None
    if which not in (1, 2):
        raise ValueError("epipolar_lines which must be 1 or 2 (got %r)" % (which,))
    if type(F) is not np.ndarray:
        refuse_masked(F, "epipolar_lines: F")
    if type(uv) is not np.ndarray:
        refuse_masked(uv, "epipolar_lines: uv")
    F = np.asarray(F, np.float64)
    p = _pts2(uv)
    if F.shape != (3, 3):
        raise ValueError("epipolar_lines: F must be a finite 3x3 matrix")
    if p.flags.c_contiguous:
        xh = np.empty((len(p), 3))
        xh[:, :2], xh[:, 2] = p, 1.0
    else:
        # 保持した配列順序で従来と同じ行列積を使う。 / Keep the original layout for the matrix product.
        xh = np.hstack([p, np.ones((len(p), 1))])
    M = F if which == 2 else F.T

    with np.errstate(over="ignore", invalid="ignore", under="ignore", divide="ignore"):
        lines = xh @ M.T
        nrm = np.sqrt(lines[:, 0] ** 2 + lines[:, 1] ** 2)
        # 通常の行は従来と同じ除算。 / Keep the historical division for ordinary rows.
        result = lines / nrm[:, None]
    if (len(p) and nrm.min() >= 1e-12 and math.isfinite(nrm.max()) and np.isfinite(result[:, 2]).all()):
        return result
    if not np.isfinite(F).all() or not np.isfinite(p).all():
        raise ValueError("epipolar_lines: F and uv must be finite")
    fragile = (nrm < 1e-12) | ~np.isfinite(nrm) | ~np.isfinite(result[:, 2])
    if fragile.any():
        # 行列を一度だけ換算し、残った相殺だけを厳密に確かめる。 / Rescale once; resolve remaining cancellation exactly.
        scale = np.max(np.abs(M))
        if not scale:
            return np.full_like(lines, np.nan)
        for i in np.flatnonzero(fragile):
            result[i] = _normalize_weak_epipolar_line(xh[i], M, scale)
    return result


def _normalize_weak_epipolar_line(point, matrix, scale):
    """Distinguish exact cancellation from a short normal / 真の相殺を短い法線と区別する。"""
    p = point / max(abs(point[0]), abs(point[1]), 1.0)
    unit = matrix / scale
    a, b, c = unit @ p
    n = math.hypot(a, b)
    if n > 1e-12:
        return a / n, b / n, c / n

    from fractions import Fraction

    p = list(map(Fraction, point))
    line = [sum(Fraction(x) * y for x, y in zip(row, p)) for row in matrix]
    m = max(abs(line[0]), abs(line[1]))
    if m:
        try:
            a, b, c = (float(value / m) for value in line)
            n = math.hypot(a, b)
            return a / n, b / n, c / n
        except OverflowError:
            pass
    return np.nan


# --- lens distortion (Brown-Conrady) ---------------------------------------- #
def _dist_coeffs(dist):
    """Accept [k1,k2,p1,p2(,k3)] (OpenCV order) -> (k1,k2,k3,p1,p2)."""
    d = np.asarray(dist, np.float64).ravel()
    if d.size == 4:
        k1, k2, p1, p2 = d
        k3 = 0.0
    elif d.size == 5:
        k1, k2, p1, p2, k3 = d
    else:
        raise ValueError("dist must be [k1,k2,p1,p2] or [k1,k2,p1,p2,k3]")
    return k1, k2, k3, p1, p2


def _pixels_to_normalized(uv, K):
    """Convert pixels to normalized rays, retaining a non-zero K skew term.

    画素を完全な内部行列の逆行列で正規化する。Zero-skew keeps the historical
    scalar operation order so the established result remains bit-for-bit stable.
    """
    if K[0, 1] == 0.0:
        return ((uv[:, 0] - K[0, 2]) / K[0, 0],
                (uv[:, 1] - K[1, 2]) / K[1, 1])
    q = np.column_stack([uv, np.ones(len(uv))]) @ np.linalg.inv(K).T
    q = q[:, :2] / q[:, 2:3]
    return q[:, 0], q[:, 1]


def _normalized_to_pixels(x, y, K):
    """Project normalized coordinates through the complete intrinsic matrix.

    正規化座標を同じ K で画素へ戻す。The zero-skew branch preserves the
    historical scalar operation order for exact backwards compatibility.
    """
    if K[0, 1] == 0.0:
        return np.stack([K[0, 0] * x + K[0, 2], K[1, 1] * y + K[1, 2]], 1)
    q = np.column_stack([x, y, np.ones(len(x))]) @ K.T
    return q[:, :2] / q[:, 2:3]


@_no_masked
def distort_points(uv, K, dist) -> np.ndarray:
    """Apply radial-tangential lens distortion to ideal pixels (Brown 1971).

    Forward model: ideal pinhole pixels ``uv`` -> where they actually land on a
    distorted image. ``dist = [k1, k2, p1, p2(, k3)]`` (OpenCV order). Inverse of
    :func:`undistort_points`.

    ``uv`` and the result are **(x, y)** = (col, row), as in OpenCV. ``camera_calibration`` and
    ``camera_calibration_lm`` take **(row, col)**: give them ``uv[:, ::-1]``. / 画素は (x, y)。較正の関数は (row, col)。"""
    uv = _pts2(uv)
    K = _K3(K)
    k1, k2, k3, p1, p2 = _dist_coeffs(dist)
    x, y = _pixels_to_normalized(uv, K)
    r2 = x * x + y * y
    radial = 1.0 + k1 * r2 + k2 * r2 ** 2 + k3 * r2 ** 3
    dx = 2 * p1 * x * y + p2 * (r2 + 2 * x * x)
    dy = p1 * (r2 + 2 * y * y) + 2 * p2 * x * y
    xd = x * radial + dx
    yd = y * radial + dy
    return _normalized_to_pixels(xd, yd, K)


@_no_masked
def undistort_points(uv, K, dist, iters: int = 10) -> np.ndarray:
    """Remove radial-tangential distortion — the inverse of :func:`distort_points`.

    Solves the non-linear forward model in normalized coordinates: *iters* steps of the
    fixed-point iteration (the standard OpenCV approach), then Newton steps for the points
    that do not yet distort back onto the input within 1e-12. With strong distortion ten
    fixed-point steps alone left errors of several pixels (until 1.3.3). Returns ideal
    pinhole pixels. A point no ideal pixel distorts to (outside the fold of a strong barrel
    distortion) has no inverse; the closest point found is returned for it.

    ``uv`` and the result are **(x, y)** = (col, row). Points made for ``camera_calibration``, which are
    **(row, col)**, go in as ``rc[:, ::-1]``. / 画素は (x, y)。較正の関数の点は (row, col) なので並べ替えて渡す。"""
    uv = _pts2(uv)
    K = _K3(K)
    k1, k2, k3, p1, p2 = _dist_coeffs(dist)
    xd, yd = _pixels_to_normalized(uv, K)
    x, y = xd.copy(), yd.copy()
    # track the best iterate by how well it re-distorts back onto the input, so a
    # non-contractive fixed point (extreme distortion where |g'|>1 gives a period-2
    # cycle) returns the closest inverse found rather than an arbitrary cycle member.
    best_x, best_y = x.copy(), y.copy()
    best_res = np.full(x.shape, np.inf)

    def fwd_res(xx, yy):
        r2 = xx * xx + yy * yy
        rad = 1.0 + k1 * r2 + k2 * r2 ** 2 + k3 * r2 ** 3
        ddx = 2 * p1 * xx * yy + p2 * (r2 + 2 * xx * xx)
        ddy = p1 * (r2 + 2 * yy * yy) + 2 * p2 * xx * yy
        return np.hypot(xx * rad + ddx - xd, yy * rad + ddy - yd)

    for _ in range(int(iters)):
        r2 = x * x + y * y
        radial = 1.0 + k1 * r2 + k2 * r2 ** 2 + k3 * r2 ** 3
        dx = 2 * p1 * x * y + p2 * (r2 + 2 * x * x)
        dy = p1 * (r2 + 2 * y * y) + 2 * p2 * x * y
        x = (xd - dx) / radial
        y = (yd - dy) / radial
        res = fwd_res(x, y)
        upd = res < best_res
        best_res = np.where(upd, res, best_res)
        best_x = np.where(upd, x, best_x)
        best_y = np.where(upd, y, best_y)

    # Newton on what is left. A step is halved until the residual falls, so it cannot run off; a point is moved
    # only while the model keeps its orientation there (det > 0), so it stays on the branch around the centre.
    left = np.flatnonzero(~(best_res.ravel() < 1e-12) & np.isfinite(xd.ravel()) & np.isfinite(yd.ravel()))
    X, Y, Rs = best_x.ravel().copy(), best_y.ravel().copy(), best_res.ravel().copy()
    XD, YD = xd.ravel(), yd.ravel()

    def model(xx, yy, i):
        r2 = xx * xx + yy * yy
        rad = 1.0 + k1 * r2 + k2 * r2 ** 2 + k3 * r2 ** 3
        g = 2.0 * k1 + 4.0 * k2 * r2 + 6.0 * k3 * r2 ** 2        # d(rad)/dx = g x, d(rad)/dy = g y
        ex = xx * rad + 2 * p1 * xx * yy + p2 * (r2 + 2 * xx * xx) - XD[i]
        ey = yy * rad + p1 * (r2 + 2 * yy * yy) + 2 * p2 * xx * yy - YD[i]
        a = rad + g * xx * xx + 2 * p1 * yy + 6 * p2 * xx
        b = g * xx * yy + 2 * p1 * xx + 2 * p2 * yy
        d = rad + g * yy * yy + 6 * p1 * yy + 2 * p2 * xx
        return ex, ey, a, b, d, a * d - b * b

    for _ in range(50):
        if not left.size:
            break
        px, py = X[left], Y[left]
        ex, ey, a, b, d, det = model(px, py, left)
        good = det > 1e-12
        det = np.where(good, det, 1.0)
        sx, sy = (d * ex - b * ey) / det, (a * ey - b * ex) / det
        moved = np.zeros(left.size, bool)
        t = 1.0
        for _half in range(12):
            nx, ny = px - t * sx, py - t * sy
            fx, fy, *_rest, nd = model(nx, ny, left)
            res = np.hypot(fx, fy)
            take = good & ~moved & (res < Rs[left]) & (nd > 0)
            X[left[take]], Y[left[take]], Rs[left[take]] = nx[take], ny[take], res[take]
            moved |= take
            t *= 0.5
        left = left[moved & (Rs[left] >= 1e-15)]
    missed = int(np.count_nonzero(Rs * abs(K[0, 0]) > 0.01) - np.count_nonzero(~np.isfinite(Rs) & ~np.isfinite(XD + YD)))
    if missed > 0:
        from backend_safe import _notice
        _notice("undistort_points", f"{missed} of {Rs.size} points lie where this lens model puts nothing (outside its fold), so they "
                "have no undistorted position; the nearest point found is returned for them. Leave them out, or check dist")
    return _normalized_to_pixels(X.reshape(best_x.shape), Y.reshape(best_y.shape), K)


def _distortion_field(shape, K, dist, *, forward):
    """The ``(fx, fy)`` displacement field for :func:`deformreg.warp_by_field` so the
    output samples the input at the mapped location. ``forward=False`` -> undistort
    (each ideal output pixel samples the distorted input at ``distort_points`` of it);
    ``forward=True`` -> distort (each distorted output pixel samples the ideal input at
    ``undistort_points`` of it). ``warp_by_field`` uses ``out[y,x]=img[y-fy,x-fx]``, so
    the field is ``grid - mapped``."""
    h, w = int(shape[0]), int(shape[1])
    ys, xs = np.mgrid[0:h, 0:w]
    grid = np.stack([xs.ravel(), ys.ravel()], 1).astype(np.float64)
    mapped = undistort_points(grid, K, dist) if forward else distort_points(grid, K, dist)
    fx = (grid[:, 0] - mapped[:, 0]).reshape(h, w)
    fy = (grid[:, 1] - mapped[:, 1]).reshape(h, w)
    return fx, fy


@_no_masked
def undistort_image(image, K, dist):
    """Remove radial-tangential lens distortion from a whole IMAGE (Brown 1971).

    For each pixel of the corrected (ideal pinhole) output, samples the distorted
    *image* where that ideal ray actually landed — the backward map that keeps the
    result hole-free (Wolberg 1990; the image-domain form Discorpy applies after it
    has fitted the coefficients). ``K`` is the 3x3 intrinsics (its principal point is
    the distortion centre), ``dist = [k1, k2, p1, p2(, k3)]`` (OpenCV order). Inverse
    of :func:`distort_image`. Bilinear, edge-clamped; grey ``(H, W)`` or colour
    ``(H, W, 3)`` in ``[0, 1]``."""
    from deformreg import warp_by_field                          # lazy: heavy import

    a = np.asarray(image, dtype=np.float64)
    fx, fy = _distortion_field(a.shape, K, dist, forward=False)
    return warp_by_field(a, fx, fy)


@_no_masked
def distort_image(image, K, dist):
    """Apply radial-tangential lens distortion to a whole IMAGE (Brown 1971) — make a
    distorted picture from an ideal one (e.g. synthetic test data, or to preview a
    lens). Inverse of :func:`undistort_image`: each distorted output pixel samples the
    ideal *image* at :func:`undistort_points` of its location. Same conventions and
    coefficient order as :func:`undistort_image`."""
    from deformreg import warp_by_field                          # lazy: heavy import

    a = np.asarray(image, dtype=np.float64)
    fx, fy = _distortion_field(a.shape, K, dist, forward=True)
    return warp_by_field(a, fx, fy)


@_no_masked
def estimate_distortion(lines, K, *, radial=2, tangential=True, iters=200):
    """Estimate Brown-Conrady distortion coefficients from lines that are straight
    in the world (the plumb-line method: Brown 1971; Devernay-Faugeras 2001).

    Each element of ``lines`` is an ``(N_i, 2)`` array of pixels ``(x=col, y=row)``
    sampled along something that is straight in the scene (a printed line, a
    building edge, a rule) but appears curved through the lens. **No correspondences,
    no calibration board, no known spacing** are needed -- only that each line is
    straight (the line-pattern idea Discorpy uses, here in this repo's own
    ``(x, y)`` convention). ``K`` is the 3x3 intrinsics; its principal point is the
    distortion centre and is held fixed (this method cannot separate the centre
    from ``p1, p2``). Returns ``dist = [k1, k2, p1, p2, k3]`` (OpenCV order), ready
    to hand straight to :func:`undistort_image` / :func:`undistort_points`.

    It minimizes, over the coefficients, the summed perpendicular scatter of the
    *undistorted* lines: a line that is straight in the world becomes straight once
    the distortion is removed, so its points collapse onto their best-fit line. The
    forward/inverse model is :func:`undistort_points` itself (one implementation of
    Brown-Conrady in this module, not a second copy). ``radial`` in ``{1, 2, 3}``
    frees ``k1``; ``k1, k2``; or ``k1, k2, k3``. ``tangential`` frees ``p1, p2``.

    fail-closed: needs >= 2 lines (one line cannot tell a bend from a tilt), each
    with >= 3 points; raises ``ValueError`` otherwise. Requires SciPy (as the other
    calibration refiners in this package do)."""
    from scipy.optimize import least_squares                     # lazy: as caltab does

    K = _K3(K)
    pts_list = [_pts2(p) for p in lines]
    if len(pts_list) < 2:
        raise ValueError("estimate_distortion needs >= 2 lines (a single line cannot "
                         "distinguish lens bending from a tilt); got %d" % len(pts_list))
    for i, p in enumerate(pts_list):
        if len(p) < 3:
            raise ValueError("line %d has %d points; each line needs >= 3" % (i, len(p)))
    r = int(radial)
    if r not in (1, 2, 3):
        raise ValueError("radial must be 1, 2 or 3 (got %r)" % (radial,))
    # free-parameter slots into dist = [k1, k2, p1, p2, k3]
    free = [0]                                                   # k1 always
    if r >= 2:
        free.append(1)                                          # k2
    if r >= 3:
        free.append(4)                                          # k3
    if tangential:
        free += [2, 3]                                          # p1, p2

    def perp_residuals(params):
        dist = np.zeros(5)
        dist[free] = params
        res = []
        for p in pts_list:
            u = undistort_points(p, K, dist)
            d = u - u.mean(0)
            # normal of the best-fit line = 2nd right singular vector; the signed
            # projection onto it is each point's perpendicular distance to the line.
            _, _, Vt = np.linalg.svd(d, full_matrices=False)
            res.append(d @ Vt[1])
        return np.concatenate(res)

    x0 = np.zeros(len(free))
    sol = least_squares(perp_residuals, x0, method="lm",
                        xtol=1e-12, ftol=1e-12, max_nfev=int(iters))
    dist = np.zeros(5)
    dist[free] = sol.x
    return dist


# --- calibrated stereo rectification (Fusiello et al. 2000) ----------------- #
@_no_masked
def stereo_rectify(K1, K2, R, t):
    """Compute rectifying rotations for a calibrated stereo pair (Fusiello 2000).

    Given the two intrinsics and the relative pose of the second camera in the
    first camera's frame (``X2 = R @ X1 + t``), returns
    ``(R_rect1, R_rect2, K_new)`` — the rotations that turn each camera so their
    image planes are coplanar with a common horizontal baseline, plus the shared
    intrinsic matrix. Warp each image by the homography ``H_i = K_new @ R_recti @
    K_i^-1`` and the pair becomes row-aligned, so :func:`stereo.disparity_map` (which
    assumes rectified input) applies. For an already-rectified pair (``R = I``,
    ``t`` along -x) the rotations come back ~identity."""
    K1 = _K3(K1)
    K2 = _K3(K2)
    R = check_rotation(R, "stereo_rectify", proper=True)
    t = np.asarray(t, np.float64).ravel()
    if R.shape != (3, 3) or t.size != 3:
        raise ValueError("R must be 3x3 and t length-3")
    # optical centres in the first camera's frame: c1 = 0, c2 = -R^T t
    c2 = -R.T @ t
    # new x-axis: the baseline direction (from cam1 to cam2)
    v1 = c2
    if np.linalg.norm(v1) < 1e-12:
        raise ValueError("degenerate baseline (cameras coincide)")
    v1 = v1 / np.linalg.norm(v1)
    # new y-axis: orthogonal to new-x and the *old* left optical axis z=[0,0,1]
    oldz = np.array([0.0, 0.0, 1.0])
    v2 = np.cross(oldz, v1)
    if np.linalg.norm(v2) < 1e-6:
        # baseline (nearly) parallel to the optical axis = forward-motion stereo:
        # the epipole is inside the image and planar rectification is undefined
        # (it needs polar rectification). Refuse rather than return inf/NaN pixels.
        raise ValueError("baseline is parallel to the optical axis (forward-motion "
                         "stereo); planar rectification is undefined here")
    v2 = v2 / np.linalg.norm(v2)
    v3 = np.cross(v1, v2)
    Rn = np.stack([v1, v2, v3])                    # world(cam1)-> rectified rows
    # rectifying rotation applied to each camera frame
    R_rect1 = Rn                                   # cam1 old frame is the reference
    R_rect2 = Rn @ R.T                             # map cam2 frame -> rectified
    Knew = (K1 + K2) / 2.0
    Knew[0, 1] = 0.0                               # drop skew in the rectified rig
    return R_rect1, R_rect2, Knew
