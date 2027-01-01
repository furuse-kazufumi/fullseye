"""カメラ校正/投影/ハンドアイ(HALCON "Calibration" chapter の genuine 実装, numpy).

投影・平面ホモグラフィ(image<->world plane)・Zhang 内部校正・Tsai-Lenz ハンドアイ。
実センサ handle でなく純粋な多視点幾何を本物で実装。
cam_par = {"fx","fy","cx","cy"}(またはピンホール 3x3 K)。pose = 4x4 剛体変換。
"""
from __future__ import annotations

import warnings

import numpy as np

from geometry_validation import check_rigid_pose, _notice_flat_normalized


# 平面俯瞰の格子を作る 2 つの公開 op が同じ投影を使うための共通核。
# Shared projection kernel for the grayscale and RGB-preserving top-view ops.
PLANE_TOPVIEW_MIN_SIZE = 8
PLANE_TOPVIEW_MAX_SIZE = 4096
CAMERA_MATRIX_MAX_CONDITION = 1.0e12
ROTATION_ORTHOGONALITY_TOLERANCE = 1.0e-7
ROTATION_DETERMINANT_TOLERANCE = 1.0e-7


def _validated_plane_camera(Km, Rm, op):
    """Fail closed on non-camera matrices before making a BEV / BEV前に校正行列を検査。"""
    if (np.linalg.matrix_rank(Km) != 3 or not np.isfinite(np.linalg.cond(Km))
            or np.linalg.cond(Km) > CAMERA_MATRIX_MAX_CONDITION
            or Km[0, 0] <= 0.0 or Km[1, 1] <= 0.0):
        raise ValueError("%s: K must be nonsingular with positive finite focal lengths" % op)
    gram_error = float(np.max(np.abs(Rm.T @ Rm - np.eye(3))))
    determinant = float(np.linalg.det(Rm))
    if (gram_error > ROTATION_ORTHOGONALITY_TOLERANCE
            or abs(determinant - 1.0) > ROTATION_DETERMINANT_TOLERANCE):
        raise ValueError("%s: R must be an orthogonal proper rotation (determinant +1)" % op)


def _plane_topview_projection(image_shape, K, R, t, *, z=0.0, centre=(0.0, 0.0),
                              extent=0.02, res=0.05e-3, op="plane_topview"):
    """Project a world-plane grid into an image (shared private implementation).

    返り値は出力画素ごとの入力 ``row/col``、有効 mask、世界 ``x/y`` と
    ``pixel_to_world``。サンプリングは呼び手が濃淡/RGBのまま行う。
    The caller samples gray or RGB values without duplicating the camera geometry.
    """
    try:
        ih, iw = (int(image_shape[0]), int(image_shape[1]))
    except (TypeError, ValueError, IndexError):
        raise ValueError("%s: image_shape must be (height, width)" % op) from None
    Km, Rm = np.asarray(K, np.float64), np.asarray(R, np.float64)
    tv = np.asarray(t, np.float64).reshape(-1)
    if (ih < 2 or iw < 2 or Km.shape != (3, 3) or Rm.shape != (3, 3)
            or tv.shape != (3,) or not np.all(np.isfinite(Km))
            or not np.all(np.isfinite(Rm)) or not np.all(np.isfinite(tv))):
        raise ValueError("%s: image must be at least 2x2; K and R must be finite 3x3; t must have 3 components" % op)
    _validated_plane_camera(Km, Rm, op)
    ex, rs = float(extent), float(res)
    ctr = np.asarray(centre, np.float64).reshape(-1)
    if (not np.isfinite(ex) or not np.isfinite(rs) or ex <= 0.0 or rs <= 0.0
            or ctr.shape != (2,) or not np.all(np.isfinite(ctr)) or not np.isfinite(float(z))):
        raise ValueError("%s: extent and res must be positive finite values; centre and z must be finite" % op)
    size = int(round(ex / rs))
    if size < PLANE_TOPVIEW_MIN_SIZE or size > PLANE_TOPVIEW_MAX_SIZE:
        raise ValueError("%s: extent/res gives %d px (need %d..%d)"
                         % (op, size, PLANE_TOPVIEW_MIN_SIZE, PLANE_TOPVIEW_MAX_SIZE))
    c = (size - 1) / 2.0
    rows, cols = np.mgrid[0:size, 0:size].astype(np.float64)
    world_x = ctr[0] + (cols - c) * rs
    world_y = ctr[1] - (rows - c) * rs
    world = np.stack([world_x, world_y, np.full_like(world_x, float(z))], -1).reshape(-1, 3)
    camera = world @ Rm.T + tv
    camera_z = camera[:, 2]
    with np.errstate(divide="ignore", invalid="ignore"):
        image_col = Km[0, 0] * camera[:, 0] / camera_z + Km[0, 1] * camera[:, 1] / camera_z + Km[0, 2]
        image_row = Km[1, 0] * camera[:, 0] / camera_z + Km[1, 1] * camera[:, 1] / camera_z + Km[1, 2]
    valid = (camera_z > 0.0) & np.isfinite(image_col) & np.isfinite(image_row)
    valid &= (image_col >= 0.0) & (image_col <= iw - 1) & (image_row >= 0.0) & (image_row <= ih - 1)
    pixel_to_world = np.array([[rs, 0.0, ctr[0] - c * rs],
                               [0.0, -rs, ctr[1] + c * rs],
                               [0.0, 0.0, 1.0]], np.float64)
    if np.linalg.matrix_rank(pixel_to_world) != 3:
        raise ValueError("%s: derived pixel_to_world mapping is singular" % op)
    return {"shape": (size, size),
            "image_row": image_row.reshape(size, size),
            "image_col": image_col.reshape(size, size),
            "valid": valid.reshape(size, size),
            "world_x": world_x, "world_y": world_y,
            "pixel_to_world": pixel_to_world,
            "world_to_pixel": np.linalg.inv(pixel_to_world)}


# ── 入口の検査(fail-closed、2026-10-23 に台帳 opscalib へ載せる便で追加)────────── #
# 非有限・空・形の合わない入力は ValueError で拒否する。以前は NaN の点が NaN の画素に、
# 欠けた鍵が KeyError に、視線と平行な点が inf になって黙って下流へ流れていた。
def _finite_array(a, name, op, cols=None, min_rows=1):
    """有限な float64 配列 ``(N, cols)``(``cols`` 指定時)を返す。空・非有限・形違いは拒否。"""
    if isinstance(a, (str, bytes)):
        raise ValueError("%s: %s is a string — expected an array of numbers" % (op, name))
    try:
        arr = np.asarray(a, dtype=np.float64)
    except (TypeError, ValueError) as e:
        raise ValueError("%s: %s is not numeric (%s)" % (op, name, e)) from None
    if cols is not None:
        if arr.size % cols:
            raise ValueError("%s: %s has %d values, not a multiple of %d (expected (N, %d))"
                             % (op, name, arr.size, cols, cols))
        arr = arr.reshape(-1, cols)
    if arr.size == 0 or (arr.ndim >= 1 and len(arr) < min_rows):
        raise ValueError("%s: %s is empty or has fewer than %d row(s) — nothing to compute on"
                         % (op, name, min_rows))
    if not np.isfinite(arr).all():
        raise ValueError("%s: %s has %d non-finite value(s) — refused rather than propagated"
                         % (op, name, int((~np.isfinite(arr)).sum())))
    return arr


def _finite_scalar(v, name, op, positive=False):
    """有限な実数(``positive`` なら正)を返す。bool・文字列・NaN・Inf は拒否。"""
    if isinstance(v, (bool, np.bool_, str, bytes)) or np.ndim(v) != 0:
        raise ValueError("%s: %s must be a real number, got %r" % (op, name, v))
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ValueError("%s: %s must be a real number, got %r" % (op, name, v)) from None
    if not np.isfinite(f) or (positive and f <= 0.0):
        raise ValueError("%s: %s must be a %sfinite number, got %r"
                         % (op, name, "positive " if positive else "", v))
    return f


def _shape2(shape, op):
    """``(H, W)`` の正の整数 2 つを返す。"""
    try:
        h, w = shape
    except (TypeError, ValueError):
        raise ValueError("%s: shape must be (H, W), got %r" % (op, shape)) from None
    out = []
    for v in (h, w):
        if isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, np.integer)) or int(v) < 1:
            raise ValueError("%s: shape must be two positive integers, got %r" % (op, shape))
        out.append(int(v))
    return tuple(out)


def _pose_matrix(pose, op, name="pose"):
    """有限な 4x4(または 3x4)の剛体変換を 4x4 で返す。"""
    P = _finite_array(pose, name, op)
    if P.shape == (3, 4):
        P = np.vstack([P, [0.0, 0.0, 0.0, 1.0]])
    if P.shape != (4, 4):
        raise ValueError("%s: %s must be a 4x4 (or 3x4) transform, got shape %r"
                         % (op, name, P.shape))
    return P


def _rigid_pose_matrix(pose, op, name="pose", *, proper=False):
    """Validate a pose at a rigid-pose API boundary; keep hom_mat3d APIs general.

    剛体姿勢の入口だけを検査し、一般の射影行列を受ける兄弟 API の契約は変えない。
    """
    return check_rigid_pose(_pose_matrix(pose, op, name), op, name, proper=proper)


def _checked_div(num, den, op, what):
    """同次座標の割り算。分母 0(視線・地平線上の点)で inf を返さず拒否する。"""
    with np.errstate(divide="ignore", invalid="ignore"):
        out = num / den
    bad = ~np.isfinite(out)
    if bad.any():
        n = int(bad.any(axis=-1).sum()) if bad.ndim > 1 else int(bad.sum())
        raise ValueError("%s: %d point(s) have a zero homogeneous coordinate (%s) — "
                         "their image is at infinity" % (op, n, what))
    return out


def _K(cam_par, op="camera"):
    """``cam_par``({"fx","fy","cx","cy"} または 3x3 K)→ 有限な 3x3 K。"""
    if isinstance(cam_par, dict):
        missing = [k for k in ("fx", "fy", "cx", "cy") if k not in cam_par]
        if missing:
            raise ValueError("%s: cam_par is missing %s (expected keys fx, fy, cx, cy)"
                             % (op, ", ".join(missing)))
        fx = _finite_scalar(cam_par["fx"], "cam_par['fx']", op, positive=True)
        fy = _finite_scalar(cam_par["fy"], "cam_par['fy']", op, positive=True)
        cx = _finite_scalar(cam_par["cx"], "cam_par['cx']", op)
        cy = _finite_scalar(cam_par["cy"], "cam_par['cy']", op)
        skew = _finite_scalar(cam_par["skew"], "cam_par['skew']", op) if "skew" in cam_par else 0.0
        return np.array([[fx, skew, cx], [0, fy, cy], [0, 0, 1.0]])
    K = _finite_array(cam_par, "cam_par", op)
    if K.shape != (3, 3):
        raise ValueError("%s: cam_par must be a dict {fx, fy, cx, cy} or a 3x3 K, got shape %r"
                         % (op, K.shape))
    return K


def project_3d_point(points_3d, cam_par, pose=None):
    """3D 点をカメラへ透視投影し画素 (row, col) を返す(project_3d_point)。

    校正表の ``skew`` を使う。省略時は 0。 / Calibration tables can supply ``skew``, which defaults to zero.
    """
    op = "project_3d_point"
    P = _finite_array(points_3d, "points_3d", op, cols=3)
    K = _K(cam_par, op)
    if pose is not None:
        pose = _rigid_pose_matrix(pose, op)
        P = (P @ pose[:3, :3].T) + pose[:3, 3]
    uvw = P @ K.T
    uv = _checked_div(uvw[:, :2], uvw[:, 2:3], op, "z = 0 in the camera frame")
    return np.column_stack([uv[:, 1], uv[:, 0]])          # (row=y, col=x)


def project_point_hom_mat3d(points_3d, hom_mat3d):
    """4x4 or 3x4 射影行列 P=K[R|t] で 3D 点を投影し画素 (row, col) を返す(project_point_hom_mat3d)。

    ``project_3d_point`` と同じ (row, col) 規約
    (2026-09-02 以前は (x, y) を返しており兄弟 API と食い違っていた)。"""
    op = "project_point_hom_mat3d"
    P = _finite_array(points_3d, "points_3d", op, cols=3)
    Hm = _pose_matrix(hom_mat3d, op, "hom_mat3d")[:3]
    out = (np.column_stack([P, np.ones(len(P))]) @ Hm.T)
    uv = _checked_div(out[:, :2], out[:, 2:3], op, "w = 0")
    return np.column_stack([uv[:, 1], uv[:, 0]])


def project_hom_point_hom_mat3d(points_hom, hom_mat3d):
    """同次 3D 点 (4,) を 3x4/4x4 射影行列で投影し画素 (row, col) を返す(project_hom_point_hom_mat3d)。"""
    op = "project_hom_point_hom_mat3d"
    P = _finite_array(points_hom, "points_hom", op, cols=4)
    Hm = _pose_matrix(hom_mat3d, op, "hom_mat3d")[:3]
    out = P @ Hm.T
    uv = _checked_div(out[:, :2], out[:, 2:3], op, "w = 0")
    return np.column_stack([uv[:, 1], uv[:, 0]])


def _hartley_T(p):
    """Hartley 正規化(重心を原点、重心からの平均距離 √2)の 3x3 相似変換。"""
    c = p.mean(0)
    d = float(np.mean(np.linalg.norm(p - c, axis=1)))
    s = np.sqrt(2.0) / d if d > 0 else 1.0
    return np.array([[s, 0.0, -s * c[0]], [0.0, s, -s * c[1]], [0.0, 0.0, 1.0]])


def _validate_homography_correspondences(src, dst, op):
    """Validate finite, sufficiently numerous, non-degenerate 2-D correspondences."""
    try:
        src = np.asarray(src, dtype=np.float64)
        dst = np.asarray(dst, dtype=np.float64)
    except (TypeError, ValueError):
        raise ValueError("%s: point correspondences must be numeric (N, 2) arrays" % op) from None
    if src.ndim != 2 or dst.ndim != 2 or src.shape[1:] != (2,) or dst.shape[1:] != (2,):
        raise ValueError("%s: point correspondences must have shape (N, 2)" % op)
    if src.shape != dst.shape:
        raise ValueError("%s: source and destination correspondences must have the same shape" % op)
    if src.shape[0] < 4:
        raise ValueError("%s: at least 4 point correspondences are required" % op)
    if not np.isfinite(src).all() or not np.isfinite(dst).all():
        raise ValueError("%s: point correspondences must contain only finite values" % op)
    Ts, Td = _hartley_T(src), _hartley_T(dst)
    sn = src @ Ts[:2, :2].T + Ts[:2, 2]
    dn = dst @ Td[:2, :2].T + Td[:2, 2]
    rows = []
    for (x, y), (u, v) in zip(sn.tolist(), dn.tolist()):
        rows.append([-x, -y, -1, 0, 0, 0, u * x, u * y, u])
        rows.append([0, 0, 0, -x, -y, -1, v * x, v * y, v])
    if np.linalg.matrix_rank(np.asarray(rows)) < 8:
        raise ValueError("%s: point correspondences are rank-deficient" % op)
    return src, dst


def _validate_affine_correspondences(src, dst, op):
    """Validate finite 2-D affine pairs with a rank-3 source design matrix."""
    try:
        src = np.asarray(src, dtype=np.float64)
        dst = np.asarray(dst, dtype=np.float64)
    except (TypeError, ValueError):
        raise ValueError("%s: point correspondences must be numeric (N, 2) arrays" % op) from None
    if src.ndim != 2 or dst.ndim != 2 or src.shape[1:] != (2,) or dst.shape[1:] != (2,):
        raise ValueError("%s: point correspondences must have shape (N, 2)" % op)
    if src.shape != dst.shape:
        raise ValueError("%s: source and destination correspondences must have the same shape" % op)
    if src.shape[0] < 3:
        raise ValueError("%s: at least 3 point correspondences are required" % op)
    if not np.isfinite(src).all() or not np.isfinite(dst).all():
        raise ValueError("%s: point correspondences must contain only finite values" % op)
    centered = src - src.mean(axis=0)
    singular = np.linalg.svd(centered, compute_uv=False)
    ratio = singular[-1] / singular[0] if singular[0] > 0.0 else 0.0
    if ratio <= 1e-12:
        raise ValueError("%s: src point correspondences are affine-rank deficient" % op)
    return src, dst


def _homography_dlt(src, dst, op=None):
    """4+ 点対応から正規化 DLT でホモグラフィ H (dst = H src) を推定。

    ★2026-11-05(敵対的検証 geometry、未再現の疑いを確認): 以前は Hartley 正規化なしの DLT で、
    物体座標が原点から離れている(mm で 0〜1000 等)と条件が悪く、雑音 0.05 px の Zhang 校正で
    fx 誤差の中央値が正規化ありの 3 倍(2.4 % 対 0.75 %)になった。Zhang の K は平面の原点の
    取り方に依らない(h1, h2 が変わらない)はずなのに、原点をずらすだけで K が変わっていた。
    両側を Hartley 正規化してから解き、逆正規化する(Hartley 1997)。"""
    src, dst = _validate_homography_correspondences(src, dst, "vector_to_hom_mat2d")
    Ts, Td = _hartley_T(src), _hartley_T(dst)
    sn = src @ Ts[:2, :2].T + Ts[:2, 2]
    dn = dst @ Td[:2, :2].T + Td[:2, 2]
    A = []
    for (x, y), (u, v) in zip(sn.tolist(), dn.tolist()):
        A.append([-x, -y, -1, 0, 0, 0, u * x, u * y, u])
        A.append([0, 0, 0, -x, -y, -1, v * x, v * y, v])
    A = np.asarray(A)
    _, _, Vt = np.linalg.svd(A, full_matrices=A.shape[0] < A.shape[1])
    H = np.linalg.inv(Td) @ Vt[-1].reshape(3, 3) @ Ts
    scale = float(H[2, 2])
    if not np.isfinite(H).all() or not np.isfinite(scale):
        raise ValueError("vector_to_hom_mat2d: estimated homography is non-finite")
    if abs(scale) <= np.finfo(np.float64).eps:
        scale = float(np.linalg.norm(H))
        if not np.isfinite(scale) or scale <= 0.0:
            raise ValueError("vector_to_hom_mat2d: estimated homography cannot be normalized")
    if not np.isfinite(scale):
        raise ValueError("vector_to_hom_mat2d: estimated homography cannot be normalized")
    if op is not None:
        _notice_flat_normalized(op, Vt[-1].tolist())
    return H / scale


def vector_to_hom_mat2d(src_points, dst_points):
    """点対応から 2D ホモグラフィを推定(vector_to_hom_mat2d)。

    Rank-deficient correspondences such as collinear points raise ``ValueError``.
    With points concentrated in a narrow strip, a small transfer error there can coexist
    with large errors away from the strip. Use pairs spread over the region to be mapped.
    共線などで階数不足の対応は拒否する。対応が細い帯に集中すると、帯内の誤差が小さくても離れた所で大きくずれ得る。
    """
    return _homography_dlt(src_points, dst_points, "vector_to_hom_mat2d")


def image_to_world_plane(image_points, homography):
    """画像点を平面ホモグラフィで world 平面(z=0)へ写す(image_to_world_plane)。

    規約に依らず ``homography`` を点に **そのまま** 適用する: H を (x=col, y=row)
    で推定したなら点も (col, row) で渡す(``camera_calibration`` の
    ``homographies`` は (x,y)→(col,row) なので、その逆行列をこの向きで使う)。"""
    op = "image_to_world_plane"
    p = _finite_array(image_points, "image_points", op, cols=2)
    H = _finite_array(homography, "homography", op)
    if H.shape != (3, 3):
        raise ValueError("%s: homography must be 3x3, got shape %r" % (op, H.shape))
    h = np.column_stack([p, np.ones(len(p))]) @ H.T
    return _checked_div(h[:, :2], h[:, 2:3], op, "the point maps to the horizon")


def image_points_to_world_plane(cam_par, pose, image_points, scale=1.0):
    """カメラ内部/外部から画素を world 平面 z=0 へ逆投影(image_points_to_world_plane)。

    返り値は (N,2) の world 座標 × ``scale``。視線が z=0 平面とカメラの**前**で交わらない画素
    (地平線より上など、交点がカメラの後ろ)は平面上の点を見ていないので、その行は ``nan``。
    視線が平面と平行な画素は ``ValueError``。

    校正表の ``skew`` を使う。省略時は 0。 / Calibration tables can supply ``skew``, which defaults to zero.

    ★2026-11-05(敵対的検証 geometry、未再現の疑いを確認): 以前は交点の係数 lam < 0(カメラの
    後ろ)でも有限の world 点を返していた(深度 −6.7 の点が「見えている点」として返った)。
    """
    op = "image_points_to_world_plane"
    K = _K(cam_par, op); pose = _rigid_pose_matrix(pose, op)
    sc = _finite_scalar(scale, "scale", op, positive=True)
    R = pose[:3, :3]; t = pose[:3, 3]
    ray_transform = R.T @ np.linalg.inv(K)
    o = -R.T @ t
    p = _finite_array(image_points, "image_points", op, cols=2)
    rays = np.column_stack((p[:, 1], p[:, 0], np.ones(len(p)))) @ ray_transform.T
    lam = _checked_div(-o[2], rays[:, 2], op, "the viewing ray is parallel to the z = 0 plane")
    lam = np.where(lam > 0, lam, np.nan)          # 交点がカメラの後ろ → 平面上の点ではない
    return (o[None, :2] + lam[:, None] * rays[:, :2]) * sc


def contour_to_world_plane_xld(contour, homography):
    """XLD 輪郭(dict {cs:[Nx2]})を world 平面へ写す(contour_to_world_plane_xld)。"""
    op = "contour_to_world_plane_xld"
    if not isinstance(contour, dict) or not contour.get("cs"):
        raise ValueError("%s: contour must be an XLD dict with a non-empty 'cs' list of (N, 2) "
                         "arrays, got %r" % (op, type(contour).__name__))
    out = {"shape": contour.get("shape"), "cs": []}
    for arr in contour["cs"]:
        out["cs"].append(image_to_world_plane(arr, homography))
    return out


def gen_radial_distortion_map(cam_par, kappa, shape):
    """半径歪みの逆マップ(row_map, col_map)を生成(gen_radial_distortion_map)。

    出力の画素 (row, col) → 入力の座標。模型は**一次の多項式**: 主点からの画素 ``(x, y)``、
    ``r^2 = x^2 + y^2`` に対し ``入力 = 主点 + (x, y) * (1 + kappa r^2)``(``kappa`` の単位は
    1/画素²、``cam_par`` の fx/fy は使わない)。
    ★除算模型(``mvimage.distort_division`` / ``undistort_division``、``u = d / (1 + kappa |d|^2)``)
    の厳密な逆ではなく、その一次近似にあたる。同じ ``kappa`` を両方に使うと黙って食い違う:
    640x480・主点 (320, 240) で ``kappa = -5e-7`` なら最大 4.28 px、``-2e-6`` なら最大 46.73 px
    (2026-11-09 実測)。除算模型の厳密な歪み除去には ``mvimage.change_radial_distortion_image``
    (``cam_out`` の ``kappa`` を 0)を使う。
    """
    op = "gen_radial_distortion_map"
    K = _K(cam_par, op); H, W = _shape2(shape, op)
    kappa = _finite_scalar(kappa, "kappa", op)
    cx = K[0, 2]; cy = K[1, 2]
    rr, cc = np.mgrid[0:H, 0:W].astype(float)
    x = cc - cx; y = rr - cy
    r2 = x * x + y * y
    f = 1 + kappa * r2
    return {"row_map": cy + y * f, "col_map": cx + x * f}


# ── Zhang の平面校正(内部行列推定)────────────────────────────────────────────── #
def _vij(H, i, j):
    return np.array([H[0, i] * H[0, j],
                     H[0, i] * H[1, j] + H[1, i] * H[0, j],
                     H[1, i] * H[1, j],
                     H[2, i] * H[0, j] + H[0, i] * H[2, j],
                     H[2, i] * H[1, j] + H[1, i] * H[2, j],
                     H[2, i] * H[2, j]])


#: 雑音込みの退化の門(2026-11-09 op 監査 g2_calib_ct)。観測の残差から見積もった雑音で
#: 画像点を揺らして閉形式を解き直し、内部パラメータの相対標準偏差(fx, fy, cx, cy を
#: 焦点距離で割った値)のどれかがこれを超えたら「配置が K を決めていない」として拒否する。
#: ★5 % は先に 2 % を試し、既存テストの正当な配置(tests/test_calib.py の 4 視点・雑音 0.2 px、
#: 広がり 3.3 %、fx 誤差 < 1 %)と tests/test_calibration_loop.py(2.9 %)が落ちたあとに選んだ値で、
#: 理論から導いた線ではない(後付けの選択であることを開示する)。
_K_REL_STD_MAX = 0.05
#: 揺らす回数と乱数の種(同じ入力なら同じ判定になる)。★32 回の見積もり自体が ±25 % ほど揺れるので、
#: 広がりが 5 % 近くの配置では、入力(雑音の実現)や種を少し変えるだけで判定が反転する
#: (独立レビュー 2026-11-09: 歪みなし 0.05 px・2 度で種 40 個中 7 個が通過、k1=−0.18・6 度で 26/40、
#: 0.2 px・4 度で 3/40)。回数を 4 倍にしても揺れは半分にしかならず、反転は無くならない。
_K_MC_TRIALS = 32
_K_MC_SEED = 0


def _zhang_views(object_points, image_points_list):
    """入口検査: (N,2) 物体点と、各視点の (N,2) 画素 (row, col) を返す。"""
    obj = _finite_array(object_points, "object_points", "camera_calibration", cols=2)
    views = [np.asarray(ip, float).reshape(-1, 2) for ip in image_points_list]
    if len(views) < 3:
        raise ValueError(f"camera_calibration needs >= 3 views (got {len(views)}); "
                         "Zhang's method solves 5 intrinsics from 2 constraints per view")
    for k, ip in enumerate(views):
        if len(ip) != len(obj) or len(ip) < 4:
            raise ValueError(f"view {k}: {len(ip)} image points vs {len(obj)} object points "
                             "(need equal counts, >= 4)")
        if not np.all(np.isfinite(ip)):
            raise ValueError(f"view {k}: non-finite image points")
    return obj, views


def _k_rel_std(obj, views, base):
    """観測雑音での K の相対標準偏差を、画像点を揺らした解き直しで見積もる。

    各視点の雑音 σ はホモグラフィ残差 ``reproj_rms`` から(1 成分あたり、自由度 2N−8 で補正)。
    返り値 ``(rel_std dict, n_fail)``。点が 4 個の視点があると残差の自由度が 0 で雑音が
    見積もれないので、全部 nan・失敗 0 を返す(門は効かない)。"""
    n = len(obj)
    keys = ("fx", "fy", "cx", "cy")
    if n <= 4:
        return {k: float("nan") for k in keys}, 0
    dof = 1.0 - 8.0 / (2.0 * n)
    sig = [r / np.sqrt(2.0) / np.sqrt(dof) for r in base["reproj_rms"]]
    rng = np.random.default_rng(_K_MC_SEED)
    ks, n_fail = [], 0
    for _ in range(_K_MC_TRIALS):
        pv = [v + rng.normal(scale=s, size=v.shape) for v, s in zip(views, sig)]
        try:
            o = _zhang_closed_form(obj, pv)
        except ValueError:
            n_fail += 1
            continue
        ks.append([o[k] for k in keys])
    f = 0.5 * (base["fx"] + base["fy"])
    if len(ks) < 2:
        return {k: float("inf") for k in keys}, n_fail
    sd = np.std(np.asarray(ks), axis=0) / f
    return {k: float(v) for k, v in zip(keys, sd)}, n_fail


#: R080 CALIB-DIST: smooth (systematic) homography residual that sets off the warning of camera_calibration, in px,
#: and as a fraction of the estimated noise. Without distortion the estimate stays under 0.013 px at 0.05 px noise and
#: under 0.26 of the noise at 0.5 to 1 px (20 sets of 10 views each); with k1 = -0.05 it is 0.09 to 0.12 px.
_SYSTEMATIC_PX = 0.05
_SYSTEMATIC_OF_NOISE = 0.5


def _systematic_residual(obj, views, out):
    """R080 CALIB-DIST: the part of the homography residuals that varies smoothly over the target (lens distortion
    and the like), in px, and the noise, in px per point. Each view's residual is fitted by a cubic polynomial of the
    target coordinates; what the polynomial leaves is noise (corrected for the polynomial's 20 and the homography's
    8 parameters), and the rest of the residual is systematic. Returns ``(systematic, noise)``; both 0 when the
    views have too few points for the split."""
    u = (obj - obj.mean(0)) / max(float(np.ptp(obj, 0).max()), 1e-300)
    X = np.column_stack([u[:, 0] ** i * u[:, 1] ** j for i in range(4) for j in range(4 - i)])
    n, m = len(obj), X.shape[1]
    if 2 * n <= 2 * m + 8:
        return 0.0, 0.0
    sys_ = noise = 0.0
    for ip, H in zip(views, out["homographies"]):
        r = ip[:, ::-1] - image_to_world_plane(obj, H)
        c, *_ = np.linalg.lstsq(X, r, rcond=None)
        n2 = float(np.sum((r - X @ c) ** 2)) / (2 * n - 2 * m)
        sys_ += float(np.sum(r * r)) - n2 * (2 * n - 8)
        noise += n2
    k = len(views)
    return float(np.sqrt(max(sys_, 0.0) / (n * k))), float(np.sqrt(2.0 * noise / k))


def camera_calibration(object_points, image_points_list):
    """[部分対応] Zhang 法で平面ターゲット多視点から内部行列 K だけを推定(camera_calibration)。画像点は (row, col) の順。

    する: Zhang の閉形式で K(fx, fy, cx, cy, skew)を求める。視点不足・退化・非有限は ``ValueError``。
    しない: レンズ歪みの推定と、K・歪み・外部パラメータの同時の非線形最適化(HALCON の
    camera_calibration の仕事)。歪みは ``camera.estimate_distortion`` で別に求める。HALCON 対応の
    数え方では「部分対応」で、対応済みには数えない(``halcon_coverage.PARTIAL``)。

    [Partial HALCON analogue] Closed-form K only; no distortion, no joint non-linear refinement.

    ``object_points``: (N,2) 平面ターゲット座標 **(x, y)**(z=0 平面、ワールド単位)。
    ``image_points_list``: 各視点の (N,2) 画素対応。**(row, col)** — このモジュールの
    他 API(``project_3d_point`` の戻り値、``image_points_to_world_plane`` の入力)と
    同じ規約。内部で (x=col, y=row) に並べ替えてから解くので、``fx``/``cx`` は
    col 軸、``fy``/``cy`` は row 軸の値になる(2026-09-02 以前は (x,y) として
    扱っており fx↔fy, cx↔cy が入れ替わっていた)。
    ★``camera_project_points``・``distort_points``・``undistort_points``・OpenCV の画素は逆の **(x, y)** = (col, row)。
    その点を渡す時は ``uv[:, ::-1]`` と並べ替える。並べ替えを忘れると ``fx`` と ``fy``、``cx`` と ``cy`` が入れ替わり、
    再投影 RMS は小さいままなので数字からは気づけない。

    ``image_points_list`` holds **(row, col)** pixels. :func:`camera.project_points` (``camera_project_points``),
    ``distort_points``, ``undistort_points`` and OpenCV use **(x, y)** = (col, row): pass ``uv[:, ::-1]`` of theirs.
    In the wrong order fx and fy, cx and cy trade places while the reprojection RMS stays small.

    戻り値の ``K`` は 3x3 の ``[[fx, skew, cx], [0, fy, cy], [0, 0, 1]]``。上の (x, y) の関数にそのまま渡せる。 /
    ``K`` is the 3x3 matrix made of the returned numbers, ready for the (x, y) functions above.

    fail-closed: 視点が 3 未満、すべての視点が正面平行(回転不足)で解が定まらない、
    または K が非有限/非正になる場合は ``ValueError``(NaN を返さない)。戻り値の
    ``homographies`` は (x,y)→(x=col,y=row) の 3x3、``reproj_rms`` は各視点の
    ホモグラフィ再投影 RMS [px](対応づけの健全性チェックに使う)。

    ``orientation_rank_ratio`` は視点の向きが内部パラメータをどれだけ拘束して
    いるか(``sv[-2]/sv[0]``、大きいほど良い)。**再投影誤差は配置の良し悪しを
    映さない** —— 2026-09-06 の実測で、同じ 10 視点・同じ雑音 0.05 px で板の
    傾きだけを 32 度から 2 度に変えると、再投影 RMS は 0.0690 と 0.0688 で
    比 1.00 倍のまま、fx の誤差は 0.026 % から **7.33 %(281 倍)**になった。
    この比のほうは 129 倍動く。ただし**歪み補正前の点では意味を持たない**
    (下の門の注記を見よ)。

    **雑音込みの退化の門(2026-11-09)**: 上の比の門(``<= 1e-8``)は雑音ゼロでしか鳴らない。
    歪みなしでも観測雑音 0.05 px があると、全視点が正面平行(傾き 0 度)で比が 1.7e-7 になって
    門を抜け、fx を真値の 33 倍(+3222 %)にした K を例外なしで返していた。そこで閉形式を
    解いたあと、各視点のホモグラフィ残差から雑音 σ を見積もり、画像点を σ で揺らして
    解き直す(32 回、種は固定で同じ入力なら同じ判定)。fx, fy, cx, cy の標準偏差を焦点距離で
    割った値のどれかが 5 % を超えるか、揺らした解き直しが 1 回でも非有限/非正の K になったら
    ``ValueError``(「この配置と雑音では K が決まらない」)。実測(10 視点 9x6 格子、歪みなし、
    雑音 0.05 px): 傾き 0 度 → 拒否(相対標準偏差 65 %、32 回中 10 回が非正の K)、2 度 → 拒否
    (5.1 %、実際の fx 誤差 −6.6 %)、5 度 → 通過(0.8 %、誤差 −1.3 %)、30 度 → 通過(0.04 %、
    誤差 −0.03 %)。雑音 0.2 px では 2 度で 65 %(誤差 +28 %)→ 拒否、5 度で 3.4 %(誤差 −4.7 %)
    → 通過。見積もりは戻り値の ``intrinsics_rel_std`` に入る。**これは 1σ の広がりで、上限では
    ない**: 視点の種を 10 個変えると、通過した組の実際の fx 誤差は歪みなしでも最大 14.7 %
    (0.05 px・2 度、10 個中 4 個が通過)、0.2 px・5 度で最大 10.7 % になる。精度の保証が要るなら
    ``calib_lm.camera_calibration_lm`` の共分散を見る。しきい値 5 % の由来と、境目では判定が
    種・入力で反転することは定数 ``_K_REL_STD_MAX`` / ``_K_MC_TRIALS`` の注記を見よ(5 % は 2 % で
    既存テストが落ちたあとに選んだ値)。限界: (1) 歪みのある点では残差が歪みの合わなさを含み、
    それを雑音として扱う(k1=−0.18・0.05 px では 5 度で 10 個中 1 個だけ通過、8 度以上は全部通過)。
    偏り(歪みを無視したことによる系統誤差)は測らない: 視点の種 10 個で、通過した組の fx 誤差は
    8 度で最大 20.0 %(中央値 9.3 %)、10 度で最大 13.8 %、30 度でも最大 7.2 %(cv2 は歪み込みで
    8 度でも最大 0.51 %)。歪みのあるレンズの K は ``calib_lm.camera_calibration_lm`` で求める。(2) 視点の点が 4 個だと残差の
    自由度が 0 で雑音を見積もれず、``intrinsics_rel_std`` は nan で門は効かない(``reproj_rms``
    も 0 になり健全性を映さない)。(3) 閉形式を 33 回解くぶん遅い(10 視点 54 点で門の前
    2.4 ms、門の後 13〜80 ms。計算機の混み具合で振れる)。

    **歪みの警告(R080 CALIB-DIST)**: 各視点のホモグラフィ残差を標的の座標の 3 次式で当てはめ、
    式で表せる滑らかな部分(歪みなど)を雑音と分けて ``systematic_residual_px`` に返す。これが
    0.05 px を超え、かつ雑音の半分を超えたら ``RuntimeWarning`` を出す(K の偏りは
    ``intrinsics_rel_std`` に入らないため)。歪みなしでは雑音 0.05 px で 0.013 px 以下、
    k1=−0.05 で 0.09〜0.12 px(10 視点の組 20 個)。

    **スキューは自由に推定する**(5 自由度)。cv2.calibrateCamera はスキューを 0 に固定する。
    歪みのあるレンズでは、歪みを無視した閉形式のしわ寄せがスキューと主点に出る: 傾き 30 度・
    k1=−0.18, k2=0.03 の 10 視点で skew −6.5 px、cx +8.2 px、fy +0.98 %(cv2 は歪み込みで
    fx −0.08 %、cx +0.15 px)。歪みなしでは skew 0.09 px と良い。スキュー 0 固定・歪み込みの
    cv2 相当の答えが要るなら、これを初期値に使う ``calib_lm.camera_calibration_lm``
    (K のスキューは 0、歪み 5 係数と全姿勢を同時に詰める)を使う。
    """
    obj, views = _zhang_views(object_points, image_points_list)
    out = _zhang_closed_form(obj, views)
    rel, n_fail = _k_rel_std(obj, views, out)
    worst = max(rel.values())
    if n_fail > 0 or worst > _K_REL_STD_MAX:
        raise ValueError(
            "camera_calibration: the views do not determine K at the observed noise level "
            f"(re-solving with image points perturbed by the measured residual: {n_fail}/"
            f"{_K_MC_TRIALS} non-finite/non-positive K, relative std fx {rel['fx']:.1%} "
            f"fy {rel['fy']:.1%} cx {rel['cx']:.1%} cy {rel['cy']:.1%} of the focal length, "
            f"limit {_K_REL_STD_MAX:.0%}; rank ratio {out['orientation_rank_ratio']:.2e}) — "
            "tilt the target more between views (>= 5-10 degrees) or add views")
    out["intrinsics_rel_std"] = rel
    out["K"] = np.array([[out["fx"], out["skew"], out["cx"]], [0.0, out["fy"], out["cy"]], [0.0, 0.0, 1.0]])
    sys_px, noise_px = _systematic_residual(obj, views, out)
    out["systematic_residual_px"] = sys_px
    if sys_px > _SYSTEMATIC_PX and sys_px > _SYSTEMATIC_OF_NOISE * noise_px:
        warnings.warn(
            f"camera_calibration: the image points depart from a plane-to-image homography by {sys_px:.3g} px "
            f"(rms) in a smooth pattern, more than the noise ({noise_px:.3g} px) explains: the lens likely has "
            "distortion, which this closed form ignores, so K is biased and intrinsics_rel_std does not cover it. "
            "Use calib_lm.camera_calibration_lm, which fits K and the distortion together", RuntimeWarning,
            stacklevel=2)
    return out


def _zhang_closed_form(obj, views):
    """Zhang の閉形式の本体(入口検査済みの obj, views を受け取る)。

    退化の比の門と、K が非有限/非正の門だけを持つ。雑音込みの門は :func:`camera_calibration`
    の側(非線形最適化の初期値に使う ``calib_lm`` はこちらを直接呼ぶ)。"""
    Hs, reproj = [], []
    for ip in views:
        xy = ip[:, ::-1]                                   # (row,col) -> (x=col, y=row)
        H = _homography_dlt(obj, xy)
        Hs.append(H)
        pr = image_to_world_plane(obj, H)                  # obj -> pixels (x,y)
        reproj.append(float(np.sqrt(np.mean(np.sum((pr - xy) ** 2, axis=1)))))
    V = []
    for H in Hs:
        # ★2026-11-05(敵対的検証 geometry): H は H[2,2] = 1 に揃えてあるが、H[2,2] は平面座標の
        # 原点の取り方で変わる(原点をずらすと h3 だけが変わる)。そのまま V に積むと視点ごとの
        # 行の重みが原点で変わり、K も退化判定の比も原点の取り方に依存した(物体座標に 1000 mm
        # 足しただけで「退化」と拒否)。原点に依らない h1, h2 の長さで各 H の倍率を揃える。
        Hv = H / np.sqrt(np.linalg.norm(H[:, 0]) * np.linalg.norm(H[:, 1]))
        V.append(_vij(Hv, 0, 1))
        V.append(_vij(Hv, 0, 0) - _vij(Hv, 1, 1))
    V = np.asarray(V)
    _, sv, Vt = np.linalg.svd(V, full_matrices=V.shape[0] < V.shape[1])
    # 正面平行ばかりの視点では零空間が 2 次元以上になり b が定まらない(Zhang 1999 §3.3)。
    #
    # ★ この門が**実カメラでは発火しない**ことを 2026-09-06 に実測した。歪みの
    #   無い合成では設計どおり働く(傾き 0 度で比 3.8e-14、0.05 度で 8.6e-10、
    #   どちらも拒否)。ところが現実的な樽型歪み k1=-0.18 を入れると、平面
    #   ホモグラフィのモデルがそもそも合わなくなり、比が**傾きに関係なく
    #   1.9e-06 前後に張り付く**(0 度 1.916e-06 / 0.05 度 1.935e-06 /
    #   0.2 度 2.005e-06)。
    #   ★ 条件は 2 つ揃ったときだけ: **歪みがある**ことと、**視点間で板が横に
    #   動く**こと。どちらか片方なら門は設計どおり鳴る(切り分けは
    #   tests/test_calib.py の 3 本)。そして実際の校正セッションは、板を手で
    #   動かして撮るのだから必ず両方が揃う。
    #   しきい値を上げれば済む話でもない —— 歪みありでは
    #   完全退化 1.92e-06 と傾き 2 度 4.42e-06 の差が 2.3 倍しかなく、
    #   分ける線が引けない。よって:
    #     * しきい値はそのまま(歪み補正済みの点なら正しく効く)
    #     * 比そのものを ``orientation_rank_ratio`` として**返す**
    #     * 実際に止めている後段の門に「板を傾けよ」を言わせる(下)
    #   直せない代わりに、判断材料を利用者に渡す。
    rank_ratio = float(sv[-2] / sv[0]) if sv[0] > 0.0 else 0.0
    if rank_ratio <= 1e-8:
        raise ValueError("degenerate calibration views: the plane orientations do not "
                         "constrain the intrinsics (all views fronto-parallel or only "
                         "rotated about the optical axis) — tilt the target between views")
    b = Vt[-1]
    B = np.array([[b[0], b[1], b[3]], [b[1], b[2], b[4]], [b[3], b[4], b[5]]])
    den = B[0, 0] * B[1, 1] - B[0, 1] ** 2
    with np.errstate(all="ignore"):
        cy = (B[0, 1] * B[0, 2] - B[0, 0] * B[1, 2]) / den
        lam = B[2, 2] - (B[0, 2] ** 2 + cy * (B[0, 1] * B[0, 2] - B[0, 0] * B[1, 2])) / B[0, 0]
        fx = np.sqrt(lam / B[0, 0])
        fy = np.sqrt(lam * B[0, 0] / den)
        skew = -B[0, 1] * fx * fx * fy / lam
        cx = skew * cy / fy - B[0, 2] * fx * fx / lam
    out = np.array([fx, fy, cx, cy, skew], float)
    if not np.all(np.isfinite(out)) or fx <= 0 or fy <= 0:
        raise ValueError("camera_calibration produced a non-finite or non-positive K "
                         f"(fx={fx}, fy={fy}, cx={cx}, cy={cy}); check the point "
                         "correspondences ((x,y) object / (row,col) image) and view "
                         "geometry — **the usual cause is that the target is not tilted "
                         "enough between views**, which the degeneracy check above cannot "
                         f"see once lens distortion is present (rank ratio {rank_ratio:.2e}; "
                         "distortion pins it near 2e-06 whatever the tilt)")
    return {"fx": float(fx), "fy": float(fy), "cx": float(cx), "cy": float(cy),
            "skew": float(skew), "homographies": Hs, "reproj_rms": reproj,
            # 視点の向きが内部パラメータをどれだけ拘束しているか(大きいほど良い)。
            # **歪み補正前の点では意味を持たない** —— 上の注記の実測を見よ。
            "orientation_rank_ratio": rank_ratio}


def calibrate_cameras(object_points, image_points_list):
    """Zhang 法カメラ校正(calibrate_cameras)。camera_calibration の別名。画像点は (row, col) の順。"""
    return camera_calibration(object_points, image_points_list)


# ── Tsai-Lenz ハンドアイ校正(AX = XB)──────────────────────────────────────────── #
#: 相対運動の回転角がこれより π に近いとき「半回転の近く」とみなす [rad]。そこでは歪対称部
#: sinθ·a が小さく(ちょうど π で 0)、軸の向きは回転行列だけからは決まらない。
_HALF_TURN_TOL = 1e-3


def _rot_to_axis(R):
    """回転行列から回転ベクトル(軸*角)を返す。

    ★2026-11-04(外部監査 v0.9.0 F5): 以前は ``ax / (2 sin θ) · θ`` だけで、ちょうど 180° では歪対称部が 0 なので
    **零ベクトル**を返していた(半回転の運動が「回っていない」扱いになり、軸の違う半回転 2 つを含む
    正しい姿勢列が「単一軸」として拒否された)。π の近くは :func:`camera.rotation_log`
    (対称部から軸、歪対称部から向き)。ちょうど π の向きは呼ぶ側(:func:`hand_eye_calibration`)が揃える。
    """
    ang = np.arccos(np.clip((np.trace(R) - 1) / 2, -1, 1))
    if ang < 1e-9:
        return np.zeros(3)
    if np.pi - ang < _HALF_TURN_TOL:
        import camera                                  # numpy だけのモジュール(循環しない)
        return camera.rotation_log(R)
    ax = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]])
    return ax / (2 * np.sin(ang)) * ang


def _rx_linear(rels):
    """``Ra Rx = Rx Rb`` を Rx の 9 成分の線形方程式として積み、最小特異ベクトルを SO(3) へ射影する。

    ``vec(Ra Rx − Rx Rb) = (I ⊗ Ra − Rbᵀ ⊗ I) vec(Rx)``(列優先の vec)。回転軸の符号を使わないので
    半回転でも定義どおりに効く(Andreff, Horaud & Espiau 2001 の回転部)。ここでは半回転の軸の向きを
    揃えるための初期値にだけ使い、Rx そのものは従来どおり Park-Martin の Procrustes で解く。

    返り値 ``(Rx0, ratio)``。``ratio`` = 2 番目に小さい特異値 / 最大の特異値。解の空間が 1 次元でない
    (``ratio`` ≈ 0)なら Rx はデータから決まらない —— 半回転だけの組では、半回転の軸がどれも垂直な
    向き n のまわりの π 回転 Q が ``Q a = ±a`` を満たし、``Q Rx`` も同じデータを説明する。
    """
    I3 = np.eye(3)
    K = np.vstack([np.kron(I3, Ma[:3, :3]) - np.kron(Mb[:3, :3].T, I3) for Ma, Mb in rels])
    _, sv, Vt = np.linalg.svd(K)
    X0 = Vt[-1].reshape(3, 3, order="F")
    if np.linalg.det(X0) < 0:
        X0 = -X0
    U, _, Wt = np.linalg.svd(X0)
    ratio = float(sv[-2] / sv[0]) if sv[0] > 0 else 0.0
    return U @ np.diag([1.0, 1.0, np.sign(np.linalg.det(U @ Wt))]) @ Wt, ratio


def _axis_to_rot(v):
    ang = np.linalg.norm(v)
    if ang < 1e-12:
        return np.eye(3)
    ax = v / ang
    K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]])
    return np.eye(3) + np.sin(ang) * K + (1 - np.cos(ang)) * (K @ K)


def hand_eye_calibration(poses_a, poses_b):
    """一連の運動対から AX=XB を解き X(4x4)を推定(hand_eye_calibration)。

    fail-closed: 姿勢が 3 未満・組の数が合わない・非有限・相対運動の回転軸が 1 方向にしか
    散っていない(X の回転が決まらない)ときは ``ValueError``。

    poses_a/poses_b: 4x4 剛体変換のリスト。隣接運動から相対運動を構成。

    **向き**(カメラを手先に付けた場合): ``poses_a[i]`` は手先 → ベース(手先座標の点をベース座標へ写す)、
    ``poses_b[i]`` は **カメラ → 校正板**。返る X はカメラ → 手先。``solve_pnp`` や OpenCV が返すのは
    逆向きの校正板 → カメラなので、``np.linalg.inv`` で反転して渡す。
    With the camera on the gripper: ``poses_a`` = gripper to base, ``poses_b`` = camera to target
    (the inverse of what a PnP solver returns), X = camera to gripper.

    AX=XB の回転の残差が運動の回転の 10 % を超えると ``RuntimeWarning`` を出す(X は返す)。
    向きの取り違え・組の順番違い・大きな雑音のどれか。

    Nearly parallel motion axes can leave the solution weakly constrained even with
    a small AX=XB residual. Use motions about well separated axes. :func:`posefit.frame_hand_eye`
    also checks weak directions against the residual noise.
    運動の回転軸がほぼ平行だと、残差が小さくても解の拘束が弱い。離れた向きの軸を使う。
    """
    op = "hand_eye_calibration"
    A = [_rigid_pose_matrix(p, op, "poses_a[%d]" % i, proper=True)
         for i, p in enumerate(poses_a)]
    B = [_rigid_pose_matrix(p, op, "poses_b[%d]" % i, proper=True)
         for i, p in enumerate(poses_b)]
    if len(A) != len(B):
        raise ValueError("%s: poses_a and poses_b must pair up, got %d and %d poses"
                         % (op, len(A), len(B)))
    if len(A) < 3:
        raise ValueError("%s: needs >= 3 poses (>= 2 relative motions with different rotation "
                         "axes) to fix the rotation, got %d" % (op, len(A)))
    # 回転: 相対運動の回転軸から最小二乗で Rx を解く(修正 Rodrigues)
    Msum = np.zeros((3, 3)); bsum = np.zeros(3)
    rels, axes, near_pi = [], [], []
    for i in range(len(A) - 1):
        Ma = np.linalg.inv(A[i]) @ A[i + 1]
        Mb = np.linalg.inv(B[i]) @ B[i + 1]
        rels.append((Ma, Mb))
        alpha = _rot_to_axis(Ma[:3, :3]); beta = _rot_to_axis(Mb[:3, :3])
        axes.append((alpha, beta))
        near_pi.append(max(np.linalg.norm(alpha), np.linalg.norm(beta)) > np.pi - _HALF_TURN_TOL)
    # 半回転の近くでは alpha と beta の向きがそれぞれ勝手に決まる(ちょうど π では alpha と −alpha が
    # 同じ回転)。Park-Martin は alpha ≈ Rx beta の向きまで使うので、向きの違う組は Procrustes を壊す。
    # 軸の向きを使わない線形解 Rx0 で beta を写し、alpha をその向きに揃える(半回転の無い組は触らない)。
    if any(near_pi):
        Rx0, ratio = _rx_linear(rels)
        if ratio <= 1e-9:
            raise ValueError("%s: the relative motions include half-turns (180 deg) whose axis sign is "
                             "free, and with them the rotation of X is not determined (a 180 deg turn "
                             "of X about a common normal fits the same data); add a motion that is not "
                             "a half-turn, about a different axis" % op)
        axes = [((-al if (np_ and float(al @ (Rx0 @ be)) < 0.0) else al), be)
                for (al, be), np_ in zip(axes, near_pi)]
    for alpha, beta in axes:
        # Park-Martin/Procrustes: Rx beta ~= alpha なので M = sum(alpha beta^T)
        Msum += np.outer(alpha, beta)
    U, S, Vt = np.linalg.svd(Msum)
    # 回転軸が 1 方向にしか散っていないと Procrustes の行列がランク落ちし、
    # 軸まわりの回転が決まらない(それでも行列は返る = 静かな誤り)。手前で拒む。
    if S[0] <= 0.0 or S[1] <= 1e-9 * S[0]:
        raise ValueError("%s: the relative motions rotate about a single axis (or not at all) — "
                         "the rotation of X is not determined; move about >= 2 different axes"
                         % op)
    d = np.sign(np.linalg.det(U @ Vt))
    Rx = U @ np.diag([1, 1, d]) @ Vt
    # 逆向きの poses_b でも X は必ず出る。モデルに合っているかは残差でしか分からない。
    turn = np.linalg.norm([al for al, _ in axes])
    miss = np.linalg.norm([_rot_to_axis(Ma[:3, :3].T @ Rx @ Mb[:3, :3] @ Rx.T) for Ma, Mb in rels])
    if miss > 0.1 * turn:
        warnings.warn("%s: the poses do not satisfy AX = XB (rotation residual %.0f%% of the motion). "
                      "poses_a must be gripper-to-base and poses_b camera-to-target; invert poses_b if "
                      "it comes from a PnP solver (target-to-camera), and check that the poses are "
                      "paired" % (op, 100.0 * miss / turn), RuntimeWarning, stacklevel=2)
    # 並進: (Ra - I) tx = Rx tb - ta
    Ct = []; dt = []
    for Ma, Mb in rels:
        Ct.append(Ma[:3, :3] - np.eye(3))
        dt.append(Rx @ Mb[:3, 3] - Ma[:3, 3])
    tx, *_ = np.linalg.lstsq(np.vstack(Ct), np.concatenate(dt), rcond=None)
    X = np.eye(4); X[:3, :3] = Rx; X[:3, 3] = tx
    return X


def calibrate_hand_eye(poses_a, poses_b):
    """ハンドアイ校正。運動軸がほぼ平行だと残差が小さくても解の拘束が弱い。

    Alias of :func:`hand_eye_calibration`. Use motions about well separated axes.
    """
    return hand_eye_calibration(poses_a, poses_b)
