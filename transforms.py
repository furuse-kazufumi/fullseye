"""同次変換行列演算(HALCON "Transformations" chapter の genuine 実装, numpy).

hom_mat2d(3x3)/ hom_mat3d(4x4)の生成・合成・逆・分解と点/画素変換。純粋な行列代数=
曖昧さのない genuine 実装。行列は行優先 numpy。"local" 版は右乗算(局所座標系での適用)。
"""
from __future__ import annotations


import numpy as np

from geometry_validation import check_rigid_pose, integral_value, _notice_flat_normalized


def _m(a):
    return np.asarray(a, dtype=np.float64)


def _selector(value, allowed, name):
    """Validate an integer selector before dispatching a transform branch.

    Integer enum values are accepted; booleans, floats, strings, and unknown
    values are rejected so an invalid selector cannot silently choose a default
    transform. / 整数の列挙値だけを受け付け、誤った分岐を黙って実行しない。
    """
    try:
        value = integral_value(value, name)
    except ValueError:
        raise ValueError("%s must be one of %s (got %r)" % (name, tuple(allowed), value))
    if value not in allowed:
        raise ValueError("%s must be one of %s (got %r)" % (name, tuple(allowed), value))
    return value


# ── hom_mat2d(3x3)─────────────────────────────────────────────────────────── #
def hom_mat2d_identity() -> np.ndarray:
    return np.eye(3)


def _t2(tx, ty):
    return np.array([[1, 0, tx], [0, 1, ty], [0, 0, 1.0]])


def _r2(phi):
    c, s = np.cos(phi), np.sin(phi)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])


def _s2(sx, sy):
    return np.array([[sx, 0, 0], [0, sy, 0], [0, 0, 1.0]])


def hom_mat2d_translate(H, tx=0.0, ty=0.0):
    return _t2(tx, ty) @ _m(H)


def hom_mat2d_translate_local(H, tx=0.0, ty=0.0):
    return _m(H) @ _t2(tx, ty)


def hom_mat2d_rotate(H, phi=0.0):
    return _r2(phi) @ _m(H)


def hom_mat2d_rotate_local(H, phi=0.0):
    return _m(H) @ _r2(phi)


def hom_mat2d_scale(H, sx=1.0, sy=1.0):
    return _s2(sx, sy) @ _m(H)


def hom_mat2d_scale_local(H, sx=1.0, sy=1.0):
    return _m(H) @ _s2(sx, sy)


def hom_mat2d_slant(H, theta=0.0):
    S = np.array([[1, np.tan(theta), 0], [0, 1, 0], [0, 0, 1.0]])
    return S @ _m(H)


def hom_mat2d_reflect(H, axis=0):
    axis = _selector(axis, (0, 1), "hom_mat2d_reflect axis")
    R = np.diag([-1.0 if axis == 0 else 1.0, -1.0 if axis == 1 else 1.0, 1.0])
    return R @ _m(H)


def hom_mat2d_invert(H):
    return np.linalg.inv(_m(H))


def hom_mat2d_transpose(H):
    return _m(H).T


def hom_mat2d_determinant(H) -> float:
    return float(np.linalg.det(_m(H)))


def hom_mat2d_compose(H1, H2):
    return _m(H1) @ _m(H2)


def hom_mat2d_to_affine_par(H) -> dict:
    """2D アフィン行列を (sx, sy, phi, theta, tx, ty) に分解。"""
    H = _m(H)
    a, b, tx = H[0]
    c, d, ty = H[1]
    sx = np.hypot(a, c)
    phi = np.arctan2(c, a)
    msy = a * d - b * c
    sy = msy / sx if sx > 0 else 0.0
    theta = np.arctan2(a * b + c * d, sx * sx) if sx > 0 else 0.0
    return {"sx": float(sx), "sy": float(sy), "phi": float(phi),
            "theta": float(theta), "tx": float(tx), "ty": float(ty)}


def affine_trans_point_2d(H, px, py):
    r = _m(H) @ np.array([px, py, 1.0])
    return np.array([r[0], r[1]])


def _checked_homogeneous_denominator(w, op: str) -> np.ndarray:
    """Reject a point on the projective horizon instead of inventing a finite result."""
    den = np.asarray(w, dtype=np.float64)
    bad = ~np.isfinite(den) | (np.abs(den) <= 1e-12)
    if np.any(bad):
        count = int(np.count_nonzero(bad))
        raise ValueError("%s: %d point(s) have a zero homogeneous coordinate; their image is at infinity"
                         % (op, count))
    return den


def projective_trans_point_2d(H, px, py):
    r = _m(H) @ np.array([px, py, 1.0])
    w = _checked_homogeneous_denominator(r[2], "projective_trans_point_2d")
    return np.array([r[0] / w, r[1] / w])


def affine_trans_pixel(H, row, col):
    """画素 (row,col) にアフィン変換を適用(HALCON は (row,col) 順)。"""
    r = _m(H) @ np.array([col, row, 1.0])
    return np.array([r[1], r[0]])                        # (row, col) で返す


# ── hom_mat3d(4x4)─────────────────────────────────────────────────────────── #
def hom_mat3d_identity() -> np.ndarray:
    return np.eye(4)


def hom_mat3d_translate(H, tx=0.0, ty=0.0, tz=0.0):
    T = np.eye(4)
    T[:3, 3] = [tx, ty, tz]
    return T @ _m(H)


def hom_mat3d_scale(H, sx=1.0, sy=1.0, sz=1.0):
    return np.diag([sx, sy, sz, 1.0]) @ _m(H)


def hom_mat3d_invert(H):
    return np.linalg.inv(_m(H))


def hom_mat3d_transpose(H):
    return _m(H).T


def hom_mat3d_determinant(H) -> float:
    return float(np.linalg.det(_m(H)))


def hom_mat3d_compose(H1, H2):
    return _m(H1) @ _m(H2)


def hom_mat3d_rotate(H, phi=0.0, axis=2):
    """軸周りの右手系回転を左乗算(axis 0=x,1=y,2=z、標準の符号規約)。"""
    axis = _selector(axis, (0, 1, 2), "hom_mat3d_rotate axis")
    c, s = np.cos(phi), np.sin(phi)
    if axis == 0:
        R3 = np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
    elif axis == 1:
        R3 = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])   # y は符号が逆(右手系)
    else:
        R3 = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
    R = np.eye(4)
    R[:3, :3] = R3
    return R @ _m(H)


def _euler_zyx_from_R(R):
    """``R = Rz(rz) · Ry(ry) · Rx(rx)`` の ``(rx, ry, rz)``(ラジアン)。

    ★2026-11-04 外部検証 G3: ``ry = ±90°`` ちょうど(``cos ry = 0``、ジンバルロック)では
    ``R[2,1], R[2,2], R[1,0], R[0,0]`` がすべて 0 になり、``atan2(0, 0) = 0`` で rx と rz の両方を
    失っていた(往復誤差 1.0、``e_y`` が [1,0,0] → [0,1,0])。rx と rz は和・差しか決まらないので、
    ``pose_quat._R_to_euler`` と同じ規約で ``rx = 0`` に固定し、rz を ``R[0,1] = −sin rz`` /
    ``R[1,1] = cos rz``(±90° の両方で成り立つ)から取る。``cos ry`` は ``hypot(R[0,0], R[1,0])``
    で測り、√ε 未満をロックとみなす(この先は汎用式の atan2 が丸め屑を読む)。ry も arcsin でなく
    atan2 で取るので ±90° 近くの精度が落ちない。
    """
    cy = float(np.hypot(R[0, 0], R[1, 0]))
    ry = float(np.arctan2(-R[2, 0], cy))
    if cy < np.sqrt(np.finfo(float).eps):
        return 0.0, ry, float(np.arctan2(-R[0, 1], R[1, 1]))
    return float(np.arctan2(R[2, 1], R[2, 2])), ry, float(np.arctan2(R[1, 0], R[0, 0]))


def hom_mat3d_to_pose(H):
    """4x4 変換行列を pose [rx,ry,rz(ZYX euler), tx,ty,tz] に分解。

    ``ry = ±90°``(ジンバルロック)では rx と rz は和・差しか決まらないので ``rx = 0`` に固定する
    (:func:`pose_to_hom_mat3d` で戻すと元の行列になる)。HALCON と違い、剛体でない行列は
    受け付けない。倍率入りの行列は、先に極分解などで回転を取り出して渡すこと。"""
    H = check_rigid_pose(H, "hom_mat3d_to_pose", proper=True)
    R, t = H[:3, :3], H[:3, 3]
    rx, ry, rz = _euler_zyx_from_R(R)
    return np.array([rx, ry, rz, t[0], t[1], t[2]])


def pose_to_hom_mat3d(pose):
    """pose [rx,ry,rz(rad), tx,ty,tz] を 4x4 変換行列に(hom_mat3d_to_pose の逆)。"""
    rx, ry, rz, tx, ty, tz = (float(x) for x in pose)
    Rx = hom_mat3d_rotate(np.eye(4), rx, 0)
    Ry = hom_mat3d_rotate(np.eye(4), ry, 1)
    Rz = hom_mat3d_rotate(np.eye(4), rz, 2)
    H = Rz @ Ry @ Rx
    H[:3, 3] = [tx, ty, tz]
    return H


def projective_trans_point_3d(H, px, py, pz):
    r = _m(H) @ np.array([px, py, pz, 1.0])
    w = _checked_homogeneous_denominator(r[3], "projective_trans_point_3d")
    return r[:3] / w


# ── local 変種(右乗算)+ 追加 ─────────────────────────────────────────────── #
def hom_mat2d_slant_local(H, theta=0.0):
    S = np.array([[1, np.tan(theta), 0], [0, 1, 0], [0, 0, 1.0]])
    return _m(H) @ S


def hom_mat2d_reflect_local(H, axis=0):
    axis = _selector(axis, (0, 1), "hom_mat2d_reflect_local axis")
    R = np.diag([-1.0 if axis == 0 else 1.0, -1.0 if axis == 1 else 1.0, 1.0])
    return _m(H) @ R


def hom_mat3d_rotate_local(H, phi=0.0, axis=2):
    axis = _selector(axis, (0, 1, 2), "hom_mat3d_rotate_local axis")
    return _m(H) @ hom_mat3d_rotate(np.eye(4), phi, axis)


def hom_mat3d_translate_local(H, tx=0.0, ty=0.0, tz=0.0):
    T = np.eye(4)
    T[:3, 3] = [tx, ty, tz]
    return _m(H) @ T


def hom_mat3d_scale_local(H, sx=1.0, sy=1.0, sz=1.0):
    return _m(H) @ np.diag([sx, sy, sz, 1.0])




def hom_mat3d_project(H, px, py, pz):
    """4x4 の透視投影行列で 3D 点を 2D 画像点へ(hom_mat3d_project)。"""
    r = _m(H) @ np.array([px, py, pz, 1.0])
    w = _checked_homogeneous_denominator(r[2], "hom_mat3d_project")
    return np.array([r[0] / w, r[1] / w])


def projective_trans_pixel(H, row, col):
    """画素 (row,col) に射影変換を適用(HALCON (row,col) 順)。"""
    r = _m(H) @ np.array([col, row, 1.0])
    w = _checked_homogeneous_denominator(r[2], "projective_trans_pixel")
    return np.array([r[1] / w, r[0] / w])


def dual_quat_to_hom_mat3d(dq):
    """単位二重四元数 [qr(4), qd(4)] を 4x4 剛体変換に(dual_quat_to_hom_mat3d)。"""
    dq = np.asarray(dq, dtype=np.float64)
    qr, qd = dq[:4], dq[4:8]
    w, x, y, z = qr
    R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                  [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                  [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])
    t = 2 * np.array([
        -qd[0] * qr[1] + qd[1] * qr[0] - qd[2] * qr[3] + qd[3] * qr[2],
        -qd[0] * qr[2] + qd[1] * qr[3] + qd[2] * qr[0] - qd[3] * qr[1],
        -qd[0] * qr[3] - qd[1] * qr[2] + qd[2] * qr[1] + qd[3] * qr[0]])
    H = np.eye(4)
    H[:3, :3] = R
    H[:3, 3] = t
    return H


# ── 点対応からの変換推定・分解・pose 変換 ────────────────────────────────────── #
def vector_to_hom_mat3d(src_points, dst_points):
    """3D 点対応から剛体変換(回転+並進、4x4)を最小二乗推定(Kabsch/Umeyama、倍率なし)(vector_to_hom_mat3d)。

    ``dst ≈ R src + t`` の ``R``(det = +1)と ``t`` を返す。**倍率は推定しない**(剛体のみ)。
    HALCON の同名 op は ``TransformationType``('rigid' / 'similarity' / 'affine' / 'projective')
    を引数に取るが、この関数は 'rigid' に当たる。倍率込みの相似変換が要るなら
    ``odometry.umeyama_align(src, dst, with_scale=True)``(→ ``(s, R, t)``、``dst ≈ s R src + t``)を使う。

    ★2026-11-05(敵対的検証 G6): 以前の docstring は「剛体/相似」と書いていたが、実装は
    倍率を推定しない(dst = 2 R src + t を渡すと残差 2.6 のまま)。仕様は剛体として明記した。
    """
    def points(value, name):
        try:
            raw = np.asarray(value)
        except (TypeError, ValueError):
            raise ValueError("vector_to_hom_mat3d: %s must be a numeric (N, 3) array" % name) from None
        if raw.ndim != 2 or raw.shape[1] != 3 or raw.shape[0] < 3:
            raise ValueError("vector_to_hom_mat3d: %s must have shape (N, 3) with N >= 3" % name)
        if raw.dtype.kind not in "biuf":
            raise ValueError("vector_to_hom_mat3d: %s must contain real numbers" % name)
        out = raw.astype(np.float64, copy=False)
        if not np.isfinite(out).all():
            raise ValueError("vector_to_hom_mat3d: %s contains NaN or inf" % name)
        return out

    P = points(src_points, "src_points")
    Q = points(dst_points, "dst_points")
    if P.shape != Q.shape:
        raise ValueError("vector_to_hom_mat3d: src_points and dst_points must have the same shape")
    mp = P.mean(0); mq = Q.mean(0)
    Pc = P - mp; Qc = Q - mq
    for name, centered in (("src_points", Pc), ("dst_points", Qc)):
        singular = np.linalg.svd(centered, compute_uv=False)
        if singular[0] <= 0.0 or singular[1] <= 1e-9 * singular[0]:
            raise ValueError("vector_to_hom_mat3d: %s must span a non-collinear 3-D set" % name)
    H = Pc.T @ Qc / len(P)
    U, S, Vt = np.linalg.svd(H)
    D = np.eye(3)
    if np.linalg.det(U @ Vt) < 0:
        D[2, 2] = -1
    R = Vt.T @ D @ U.T
    t = mq - R @ mp
    T = np.eye(4); T[:3, :3] = R; T[:3, 3] = t
    return T


def vector_to_proj_hom_mat2d(src_points, dst_points):
    """2D 点対応から射影変換(ホモグラフィ 3x3)を正規化 DLT 推定(vector_to_proj_hom_mat2d)。

    両側の点を Hartley 正規化(重心を原点、平均距離 √2)してから解き、逆正規化する
    (2026-11-05 敵対的検証 geometry: calib._homography_dlt と同じく、正規化なしでは座標が原点から
    遠いと条件が悪かった)。"""
    from calib import _validate_homography_correspondences

    src, dst = _validate_homography_correspondences(
        src_points, dst_points, "vector_to_proj_hom_mat2d")

    def hartley(p):
        c = p.mean(0)
        d = float(np.mean(np.linalg.norm(p - c, axis=1)))
        k = np.sqrt(2.0) / d if d > 0 else 1.0
        return np.array([[k, 0.0, -k * c[0]], [0.0, k, -k * c[1]], [0.0, 0.0, 1.0]])

    Ts, Td = hartley(src), hartley(dst)
    sn = src @ Ts[:2, :2].T + Ts[:2, 2]
    dn = dst @ Td[:2, :2].T + Td[:2, 2]
    A = []
    for (x, y), (u, v) in zip(sn.tolist(), dn.tolist()):
        A.append([-x, -y, -1, 0, 0, 0, u * x, u * y, u])
        A.append([0, 0, 0, -x, -y, -1, v * x, v * y, v])
    A = _m(A)
    _, _, Vt = np.linalg.svd(A, full_matrices=A.shape[0] < A.shape[1])
    H = np.linalg.inv(Td) @ Vt[-1].reshape(3, 3) @ Ts
    scale = float(H[2, 2])
    if not np.isfinite(H).all() or not np.isfinite(scale):
        raise ValueError("vector_to_proj_hom_mat2d: estimated homography is non-finite")
    if abs(scale) <= np.finfo(np.float64).eps:
        scale = float(np.linalg.norm(H))
        if not np.isfinite(scale) or scale <= 0.0:
            raise ValueError("vector_to_proj_hom_mat2d: estimated homography cannot be normalized")
    if not np.isfinite(scale):
        raise ValueError("vector_to_proj_hom_mat2d: estimated homography cannot be normalized")
    _notice_flat_normalized("vector_to_proj_hom_mat2d", Vt[-1].tolist())
    return H / scale


def vector_to_aniso(src_points, dst_points):
    """2D 点対応から異方性(非等方スケール)アフィン変換を推定(vector_to_aniso)。"""
    from calib import _validate_affine_correspondences
    try:
        src = _m(src_points).reshape(-1, 2)
        dst = _m(dst_points).reshape(-1, 2)
    except (TypeError, ValueError):
        raise ValueError("vector_to_aniso: point correspondences must be numeric pairs") from None
    src, dst = _validate_affine_correspondences(src, dst, "vector_to_aniso")
    A = np.column_stack([src, np.ones(len(src))])
    coef, *_ = np.linalg.lstsq(A, dst, rcond=None)
    H = np.eye(3); H[0, :] = coef[:, 0]; H[1, :] = coef[:, 1]
    return H


def point_line_to_hom_mat2d(p_src, dir_src, p_dst, dir_dst):
    """点+方向の対応から 2D 剛体変換を推定(point_line_to_hom_mat2d)。

    返す ``H`` (3,3) は ``H[:2,:2] @ p_src + H[:2,2] = p_dst`` かつ回転 ``H[:2,:2]`` が
    ``dir_src`` を ``dir_dst`` と同じ向きに重ねる剛体変換。点と方向は同じ成分順で与える
    (どちらの順でも、回転は与えた成分順の上で効く)。

    ★2026-11-05(敵対的検証 G3): 以前は角度を ``arctan2(d[0], d[1])``(第 2 軸から測る角)
    で取っていたため回転の向きが逆で、(0,1)→(1,0) が 180° ずれた。第 1 軸から測る
    ``arctan2(d[1], d[0])`` に直した。

    Raises ``ValueError`` if either direction has fewer than two components,
    non-finite components, or no non-zero used component, or if either point
    contains a non-finite coordinate.
    """
    def direction(value, name):
        try:
            d = _m(value).reshape(-1)
        except (TypeError, ValueError):
            raise ValueError(f"point_line_to_hom_mat2d: {name} must contain at least two numeric components") from None
        if d.size < 2:
            raise ValueError(f"point_line_to_hom_mat2d: {name} must contain at least two components")
        d = d[:2]
        if not np.isfinite(d).all() or not np.any(d != 0.0):
            raise ValueError(f"point_line_to_hom_mat2d: {name} must be a finite non-zero 2-D direction")
        return d

    def finite_point(value, name):
        try:
            p = _m(value)
        except (TypeError, ValueError):
            raise ValueError(f"point_line_to_hom_mat2d: {name} must contain finite numeric coordinates") from None
        if not np.isfinite(p).all():
            raise ValueError(f"point_line_to_hom_mat2d: {name} must contain finite coordinates")
        return p

    ds = direction(dir_src, "dir_src"); dd = direction(dir_dst, "dir_dst")
    ps = finite_point(p_src, "p_src"); pd = finite_point(p_dst, "p_dst")
    a = np.arctan2(dd[1], dd[0]) - np.arctan2(ds[1], ds[0])
    c, s = np.cos(a), np.sin(a)
    R = np.array([[c, -s], [s, c]])
    t = pd - R @ ps
    H = np.eye(3); H[:2, :2] = R; H[:2, 2] = t
    return H


def proj_hom_mat2d_to_pose(H, K):
    """ホモグラフィと内部行列から平面の姿勢(R,t)を分解(proj_hom_mat2d_to_pose)。

    ``H ∝ K [r1 r2 t]`` を分解して 4x4 姿勢を返す。``H`` の倍率・符号には依らず、
    板(z=0 平面)がカメラの前(``t_z > 0``)に来る符号を選ぶ。``H`` と ``K`` は有限な
    rank 3 の 3x3 行列でなければならず、退化した homography は ``ValueError`` で断る。

    ``H`` and ``K`` must be finite rank-3 3x3 matrices; degenerate homographies
    raise ``ValueError`` instead of being replaced by a plausible pose."""
    op = "proj_hom_mat2d_to_pose"
    H = np.asarray(H, dtype=np.float64)
    K = np.asarray(K, dtype=np.float64)
    if H.shape != (3, 3):
        raise ValueError(f"{op}: H must be a finite 3x3 homography")
    if K.shape != (3, 3):
        raise ValueError(f"{op}: K must be a finite 3x3 camera matrix")
    try:
        L = np.linalg.solve(K, H)
    except np.linalg.LinAlgError:
        raise ValueError(f"{op}: K must have rank 3; singular camera matrix") from None
    norm_r1 = float(np.linalg.norm(L[:, 0]))
    if not np.isfinite(norm_r1) or norm_r1 == 0.0:
        # 異常入力だけを詳しく調べる / Keep the detailed finite checks off the normal hot path.
        if not np.isfinite(K).all():
            raise ValueError(f"{op}: K must be a finite 3x3 camera matrix")
        if not np.isfinite(H).all():
            raise ValueError(f"{op}: H must be a finite 3x3 homography")
        raise ValueError(f"{op}: H has a zero or non-finite first rotation column")
    lam = 1.0 / norm_r1
    # ★2026-11-05(敵対的検証 G7): H と −H は同じ射影だが、符号を正規化していなかったので
    # −H を渡すと板がカメラの後ろ(t_z < 0)になる姿勢を返した。板が前に来る符号を選ぶ。
    if L[2, 2] * lam < 0:
        lam = -lam
    r1 = L[:, 0] * lam; r2 = L[:, 1] * lam; t = L[:, 2] * lam
    r3 = np.cross(r1, r2)
    rank_measure = float(np.dot(r3, t))
    if not np.isfinite(rank_measure):
        if not np.isfinite(K).all():
            raise ValueError(f"{op}: K must be a finite 3x3 camera matrix")
        if not np.isfinite(H).all():
            raise ValueError(f"{op}: H must be a finite 3x3 homography")
        raise ValueError(f"{op}: H must have rank 3; degenerate homography")
    if rank_measure == 0.0:
        raise ValueError(f"{op}: H must have rank 3; degenerate homography")
    R = np.column_stack([r1, r2, r3])
    U, _, Vt = np.linalg.svd(R)
    R = U @ Vt
    T = np.eye(4); T[:3, :3] = R; T[:3, 3] = t
    return T


def projective_trans_hom_point_3d(points_hom, hom_mat):
    """同次 3D 点に 4x4 射影変換を適用(projective_trans_hom_point_3d)。"""
    P = _m(points_hom).reshape(-1, 4)
    out = P @ _m(hom_mat).T
    den = _checked_homogeneous_denominator(out[:, 3], "projective_trans_hom_point_3d")
    result = out / den[:, None]
    if not np.isfinite(result).all():
        raise ValueError("projective_trans_hom_point_3d: transformed points are non-finite")
    return result


def set_origin_pose(pose, dx, dy, dz):
    """姿勢の原点を局所オフセットだけ移動(set_origin_pose)。"""
    T = _m(pose).copy()
    T[:3, 3] = T[:3, 3] + T[:3, :3] @ np.array([dx, dy, dz], float)
    return T


def _validate_affine_vector_field(vfield_row, vfield_col, op):
    """Validate the finite, two-dimensional grid required by affine fitting."""
    values = []
    for value, name in ((vfield_row, "vfield_row"), (vfield_col, "vfield_col")):
        try:
            arr = _m(value)
        except (TypeError, ValueError):
            raise ValueError(f"{op}: {name} must be a numeric 2-D vector field") from None
        if arr.ndim != 2:
            raise ValueError(f"{op}: {name} must be a 2-D vector field")
        if not np.isfinite(arr).all():
            raise ValueError(f"{op}: {name} must contain only finite values")
        values.append(arr)
    vr, vc = values
    if vr.shape != vc.shape:
        raise ValueError(f"{op}: vfield_row and vfield_col must have the same shape")
    if vr.shape[0] < 2 or vr.shape[1] < 2:
        raise ValueError(f"{op}: vector fields must have at least 2 rows and 2 columns")
    return vr, vc


def vector_field_to_hom_mat2d(vfield_row, vfield_col):
    """ベクトル場全体に最も合うアフィン変換(2x3)を最小二乗推定(vector_field_to_hom_mat2d)。

    Raises ``ValueError`` if the fields do not have the same finite 2-D shape,
    or if either grid dimension has fewer than two samples. Such a grid does
    not determine all affine coefficients.
    """
    vr, vc = _validate_affine_vector_field(vfield_row, vfield_col,
                                           "vector_field_to_hom_mat2d")
    H, W = vr.shape
    rr, cc = np.mgrid[0:H, 0:W]
    src = np.column_stack([cc.ravel(), rr.ravel(), np.ones(H * W)])
    dst_c = (cc + vc).ravel(); dst_r = (rr + vr).ravel()
    cx, *_ = np.linalg.lstsq(src, dst_c, rcond=None)
    cy, *_ = np.linalg.lstsq(src, dst_r, rcond=None)
    M = np.eye(3); M[0] = cx; M[1] = cy
    return M


def get_rectangle_pose(row, col, phi, l1, l2, K):
    """画像上の矩形から平面姿勢を推定(4 角対応 → homography → pose)(get_rectangle_pose)。

    ``phi`` [rad] は ``l1`` 辺の向きで、この repo の他の矩形(``gen_rectangle2_contour_xld`` /
    ``fit_rectangle2`` / ``add_metrology_object_rectangle2_measure``)と同じく col 軸から
    row 軸(画像下向き)へ、つまり **画面上で時計回り** が正。HALCON の Phi(反時計回り)を
    渡すときは ``phi = -Phi``。
    ``phi`` is clockwise on screen, as in the other rectangle functions of this package;
    negate a HALCON Phi."""
    corners_img = np.array([[row - l2, col - l1], [row - l2, col + l1],
                            [row + l2, col + l1], [row + l2, col - l1]], float)
    ca, sa = np.cos(phi), np.sin(phi)
    R2 = np.array([[ca, -sa], [sa, ca]])
    rel = corners_img - [row, col]
    # rel は (row, col) の順。(x, y) 用の回転 R2 を行ベクトルの (row, col) に掛けるときは
    # R2.T でなく R2(転置すると角の符号が逆になる)。
    corners_img = (rel @ R2) + [row, col]
    world = np.array([[-l1, -l2], [l1, -l2], [l1, l2], [-l1, l2]], float)
    H = vector_to_proj_hom_mat2d(world, corners_img[:, ::-1])
    return proj_hom_mat2d_to_pose(H, K)


def gen_image_warp_map(hom_mat2d, shape):
    """2D ホモグラフィから画素ワープマップ(逆写像)を生成(gen_image_warp_map)。"""
    H = np.linalg.inv(_m(hom_mat2d))
    Hh, Ww = shape
    rr, cc = np.mgrid[0:Hh, 0:Ww]
    hom = np.column_stack([cc.ravel(), rr.ravel(), np.ones(Hh * Ww)]) @ H.T
    den = _checked_homogeneous_denominator(hom[:, 2], "gen_image_warp_map")
    xy = hom[:, :2] / den[:, None]
    if not np.isfinite(xy).all():
        raise ValueError("gen_image_warp_map: transformed coordinates are non-finite")
    return {"row_map": xy[:, 1].reshape(Hh, Ww), "col_map": xy[:, 0].reshape(Hh, Ww)}


def vector_to_proj_hom_mat2d_distortion(src_points, dst_points):
    """射影変換を推定する。**レンズ歪みは推定しない**(vector_to_proj_hom_mat2d_distortion)。

    歪みは小さいと仮定して無視し、``vector_to_proj_hom_mat2d`` と同じ DLT を解く。返り値の
    ``kappa`` は推定値ではなく仮定の値で、常に 0.0。歪みのある点ではその分が ``H`` に入る
    (k1 = -0.2、f = 800 px、640x480 で最大 7 px)。歪みを測るなら ``camera_calibration_lm`` で
    内部パラメータと一緒に求め、点の歪みを戻してから ``vector_to_proj_hom_mat2d`` に渡す。
    Lens distortion is NOT estimated: ``kappa`` is always 0.0."""
    H = vector_to_proj_hom_mat2d(src_points, dst_points)
    return {"H": H, "kappa": 0.0}


def _unit(v, what: str) -> np.ndarray:
    """v / ‖v‖(床なし)。‖v‖ が 0 か非有限なら ValueError。"""
    n = float(np.linalg.norm(v))
    if not np.isfinite(n) or n == 0.0:
        raise ValueError(f"{what} must be a finite non-zero vector")
    return v / n


def point_pluecker_line_to_hom_mat3d(point, pluecker, target_point, target_dir):
    """点+Plücker 直線の対応から 3D 剛体変換を推定(point_pluecker_line_to_hom_mat3d)。

    回転は ``direction`` を ``target_dir`` に重ねる最小回転(反平行なら直交軸まわりの半回転)、
    並進は ``point`` を ``target_point`` に写す。"""
    # 方向は床なしで正規化する(2026-11-05 敵対的検証 N1 の兄弟: + 1e-12 の床で、長さ 1e-6 の方向
    # から det = 0.999996 の非直交な R を返した)。長さ 0 の方向は ValueError。
    d1 = _unit(_m(pluecker["direction"]), "pluecker direction")
    d2 = _unit(_m(target_dir), "target_dir")
    v = np.cross(d1, d2); s = np.linalg.norm(v); c = d1 @ d2
    if s < 1e-9 and c > 0:
        R = np.eye(3)
    elif s < 1e-9:
        # ★2026-11-05(敵対的検証 G4): 反平行(180°)で単位行列を返していた(R·d1 = d1 ≠ d2)。
        # d1 に直交する任意の軸 a まわりの半回転 R = 2 a aᵀ − I で d1 を −d1 = d2 に重ねる。
        ref = np.eye(3)[int(np.argmin(np.abs(d1)))]
        a = np.cross(d1, ref); a = a / np.linalg.norm(a)
        R = 2.0 * np.outer(a, a) - np.eye(3)
    else:
        vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
        R = np.eye(3) + vx + vx @ vx * ((1 - c) / (s ** 2))
    t = _m(target_point) - R @ _m(point)
    T = np.eye(4); T[:3, :3] = R; T[:3, 3] = t
    return T


def dual_quat_trans_line_3d(dual_quat, line_point, line_dir):
    """双四元数で 3D 直線を変換(点と方向を剛体変換)(dual_quat_trans_line_3d)。

    ★2026-11-05(敵対的検証 G5): 以前は ``pose_quat`` から ``dual_quat_to_hom_mat3d`` を
    import しようとして常に ImportError だった(関数はこのモジュールにある)。
    """
    T = dual_quat_to_hom_mat3d(dual_quat)
    p = T[:3, :3] @ _m(line_point) + T[:3, 3]
    d = T[:3, :3] @ _m(line_dir)
    return {"point": p, "direction": _unit(d, "line_dir")}
