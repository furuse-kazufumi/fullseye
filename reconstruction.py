"""ステレオ/深度の 3D 再構成(HALCON "3D Reconstruction" chapter の genuine core, numpy).

視差 <-> 距離 <-> 3D 点 の幾何変換、行列間変換。実センサ handle でなく純粋な幾何式を本物で実装。
"""
from __future__ import annotations


import numpy as np
from argcheck import _divisors, _unit_vectors
from backend_safe import _notice
from geometry_validation import _notice_same_centre

_INF = float("inf")
_DEFAULT_FOCAL, _DEFAULT_BASELINE = 500.0, 0.1


def _notice_calibration(op, focal, baseline):
    """非物理的な校正を知らせる。Warn about nonphysical stereo calibration."""
    try:
        valid = 0 < focal < _INF and 0 < baseline < _INF
    except (TypeError, ValueError):
        try:
            f, b = np.asarray(focal), np.asarray(baseline)
        except (TypeError, ValueError):
            return
        if f.dtype.kind not in "biuf" or b.dtype.kind not in "biuf":
            return
        valid = ((f > 0) & (f < _INF)).all() and ((b > 0) & (b < _INF)).all()
    if not valid:
        _notice(op, "focal and baseline must be positive and finite to measure depth or disparity.",
                slot="calibration")


def _notice_infinite_disparity(op):
    """無限大の視差を知らせる。Warn about infinite disparity."""
    _notice(op, "infinite disparity can produce zero depth. Mark those disparities NaN before converting.",
            slot="disparity")


def disparity_to_distance(disparity, focal: float = _DEFAULT_FOCAL, baseline: float = _DEFAULT_BASELINE):
    """視差 d を距離 Z = f*baseline/d に変換(disparity_to_distance)。

    Use finite signed disparities and positive, finite focal length and baseline.
    Infinite disparity or invalid calibration warns. 無限大の視差、不正な焦点距離・基線は警告する。
    """
    d = np.asarray(disparity, dtype=np.float64)
    magnitude = np.abs(d)
    if np.fmin.reduce(magnitude, axis=None, initial=_INF) < 1e-9:
        d = np.where(magnitude < 1e-9, np.nan, d)
    result = focal * baseline / d
    if focal is not _DEFAULT_FOCAL or baseline is not _DEFAULT_BASELINE:
        _notice_calibration("disparity_to_distance", focal, baseline)
    if np.fmax.reduce(magnitude, axis=None, initial=0.0) == _INF:
        _notice_infinite_disparity("disparity_to_distance")
    return result


def distance_to_disparity(distance, focal: float = 500.0, baseline: float = 0.1):
    """距離 Z を視差 d = f*baseline/Z に変換(distance_to_disparity)。

    Focal length and baseline must be positive and finite for a calibrated result;
    invalid calibration warns. 焦点距離と基線には有限の正の値を使う。不正な校正値は警告する。
    """
    z = np.asarray(distance, dtype=np.float64)
    small = np.abs(z) < 1e-9
    result = focal * baseline / (np.where(small, np.nan, z) if small.any() else z)
    _notice_calibration("distance_to_disparity", focal, baseline)
    return result


def disparity_to_point_3d(row, col, disparity, focal: float = 500.0,
                          baseline: float = 0.1, cx: float = 0.0, cy: float = 0.0):
    """画像点 (row,col) と視差 disparity から 3D 点 (X,Y,Z) を計算(disparity_to_point_3d)。

    Use finite disparity and positive, finite focal length and baseline. This one-point function does not
    warn: infinite disparity gives depth 0, which is not a measured point. ``disparity_to_distance`` warns.
    有限の視差と、有限の正の焦点距離・基線を使う。この 1 点用の関数は警告しない。視差が無限大だと奥行き 0 に
    なるが、測った点ではない。``disparity_to_distance`` は警告する。
    """
    d = float(disparity)
    if abs(d) < 1e-9:
        return np.array([np.nan, np.nan, np.nan])
    z = focal * baseline / d
    x = (col - cx) * baseline / d
    y = (row - cy) * baseline / d
    return np.array([x, y, z])


def essential_to_fundamental_matrix(E, K1, K2=None) -> np.ndarray:
    """基本行列 F = K2^-T E K1^-1 を本質行列 E から計算(essential_to_fundamental_matrix)。"""
    E = np.asarray(E, dtype=np.float64)
    K1 = np.asarray(K1, dtype=np.float64)
    K2 = K1 if K2 is None else np.asarray(K2, dtype=np.float64)
    return np.linalg.inv(K2).T @ E @ np.linalg.inv(K1)


def get_line_of_sight(row, col, K):
    """画素 (row,col) の視線方向(正規化 3D ベクトル)を返す(get_line_of_sight)。"""
    Kinv = np.linalg.inv(np.asarray(K, dtype=np.float64))
    v = Kinv @ np.array([col, row, 1.0])
    return _unit_vectors(v)


def gen_structured_light_pattern(width: int = 64, height: int = 48, period: int = 8, phase: float = 0.0):
    """正弦波の構造化光パターン画像を生成(gen_structured_light_pattern)。"""
    x = np.arange(int(width))
    row = 0.5 + 0.5 * np.cos(2 * np.pi * x / period + phase)
    return np.tile(row, (int(height), 1))


def _fund_8pt(p1, p2):
    """正規化 8-point で基礎行列 F を推定。"""
    def norm(p):
        c = p.mean(0); s = np.sqrt(2) / (np.std(p - c) + 1e-12)
        T = np.array([[s, 0, -s * c[0]], [0, s, -s * c[1]], [0, 0, 1.0]])
        ph = (T @ np.column_stack([p, np.ones(len(p))]).T).T
        return ph[:, :2], T
    q1, T1 = norm(p1); q2, T2 = norm(p2)
    A = np.column_stack([q2[:, 0] * q1[:, 0], q2[:, 0] * q1[:, 1], q2[:, 0],
                         q2[:, 1] * q1[:, 0], q2[:, 1] * q1[:, 1], q2[:, 1],
                         q1[:, 0], q1[:, 1], np.ones(len(q1))])
    _, _, Vt = np.linalg.svd(A, full_matrices=A.shape[0] < A.shape[1])
    F = Vt[-1].reshape(3, 3)
    U, S, Vt2 = np.linalg.svd(F); S[2] = 0
    F = U @ np.diag(S) @ Vt2
    return T2.T @ F @ T1


def _sampson(F, p1, p2):
    h1 = np.column_stack([p1, np.ones(len(p1))])
    h2 = np.column_stack([p2, np.ones(len(p2))])
    Fx1 = (F @ h1.T).T
    Ftx2 = (F.T @ h2.T).T
    num = np.add.reduce(h2 * Fx1, axis=1) ** 2
    den = Fx1[:, 0] ** 2 + Fx1[:, 1] ** 2 + Ftx2[:, 0] ** 2 + Ftx2[:, 1] ** 2
    return num / np.where(den > 0, den, 1e-12)


def match_fundamental_matrix_ransac(points1, points2, thresh: float = 1.0, iters: int = 200, seed: int = 0):
    """点対応から RANSAC で基礎行列 F とインライアを推定(match_fundamental_matrix_ransac)。

    返す ``inliers`` / ``num_inliers`` は返す ``F`` で数え直した内れ値(Sampson 距離 < ``thresh``²。
    再推定前の仮説のものではない。2026-11-05 敵対的検証 G1b)。

    Raises ``ValueError``: 対応が 8 組未満 / 点数不一致 / 非有限 / 全標本で当てはめ失敗
    (以前は 8 組未満で ``F`` = 単位行列を返していた。G8)。
    """
    p1 = np.asarray(points1, float).reshape(-1, 2)
    p2 = np.asarray(points2, float).reshape(-1, 2)
    n = len(p1)
    # ★2026-11-05(敵対的検証 G8): 8 点未満で F = 単位行列(rank 3 で基礎行列ではない)を
    # num_inliers なしで返していた(E 側は KeyError 'num_inliers')。模型を捏造せず拒否する。
    if len(p2) != n:
        raise ValueError("match_fundamental_matrix_ransac: points1 and points2 have different "
                         f"lengths ({n} vs {len(p2)})")
    if n < 8:
        raise ValueError(f"match_fundamental_matrix_ransac: the 8-point algorithm needs >= 8 "
                         f"correspondences, got {n}")
    if not (np.isfinite(p1).all() and np.isfinite(p2).all()):
        raise ValueError("match_fundamental_matrix_ransac: points contain non-finite values")
    rng = np.random.default_rng(seed)
    best_in, best_F = None, None
    for _ in range(iters):
        idx = rng.choice(n, 8, replace=False)
        try:
            F = _fund_8pt(p1[idx], p2[idx])
        except Exception:
            continue
        inl = _sampson(F, p1, p2) < thresh ** 2
        if best_in is None or inl.sum() > best_in.sum():
            best_in, best_F = inl, F
    if best_in is None:
        raise ValueError("match_fundamental_matrix_ransac: every 8-point sample failed to fit "
                         "(degenerate correspondences)")
    # ★2026-11-05(敵対的検証 G1b): 以前は内れ値で再推定した F を返しながら、inliers は
    # 再推定前の 8 点仮説のものを返していた(返した F で数え直すと 138 → 185 点)。
    # featmatch._refit_keeping_consensus と同じ規則: 返す inliers は常に返す F の内れ値。
    # 再推定で合意が仮説より減るなら、合意の多い仮説の F を返す(RANSAC の目的)。
    F, inl = best_F, best_in
    if best_in.sum() >= 8:
        try:
            F2 = _fund_8pt(p1[best_in], p2[best_in])       # インライアで再推定
        except Exception:
            F2 = None
        if F2 is not None and np.isfinite(F2).all():
            inl2 = _sampson(F2, p1, p2) < thresh ** 2
            if inl2.sum() >= best_in.sum():
                F, inl = F2, inl2
    return {"F": F, "inliers": inl, "num_inliers": int(inl.sum())}


def match_essential_matrix_ransac(points1, points2, K, thresh: float = 1.0, iters: int = 200, seed: int = 0):
    """点対応と内部行列 K から RANSAC で本質行列 E を推定(match_essential_matrix_ransac)。

    返り値のキーは ``E`` / ``inliers`` / ``num_inliers``(:func:`match_fundamental_matrix_ransac`
    と同じ内れ値)。8 組未満などは ``match_fundamental_matrix_ransac`` と同じく ``ValueError``。

    A planar scene or pure rotation can give many inliers with an ambiguous relative pose.
    :func:`twoview.recover_pose` checks for that geometry. 平面・純回転では内れ値が多くても相対姿勢が定まらない。
    """
    r = match_fundamental_matrix_ransac(points1, points2, thresh, iters, seed)
    K = np.asarray(K, float)
    E = K.T @ r["F"] @ K
    U, _, Vt = np.linalg.svd(E)
    E = U @ np.diag([1, 1, 0]) @ Vt                        # 本質行列の特異値制約
    return {"E": E, "inliers": r["inliers"], "num_inliers": r["num_inliers"]}


# ── 勾配積分 / 光源からの形状復元(Shape-from-X)─────────────────────────────── #
def reconstruct_height_field_from_gradient(grad_row, grad_col):
    """勾配場 (dz/dr, dz/dc) を Frankot-Chellappa で積分し高さ場 z を復元
    (reconstruct_height_field_from_gradient)。周期境界の最小二乗解。"""
    p = np.asarray(grad_col, float)      # dz/dx (列方向)
    q = np.asarray(grad_row, float)      # dz/dy (行方向)
    H, W = p.shape
    wx = 2 * np.pi * np.fft.fftfreq(W)[None, :]
    wy = 2 * np.pi * np.fft.fftfreq(H)[:, None]
    denom = wx ** 2 + wy ** 2
    denom[0, 0] = 1.0
    P = np.fft.fft2(p); Q = np.fft.fft2(q)
    Z = (-1j * wx * P - 1j * wy * Q) / denom
    Z[0, 0] = 0.0
    z = np.fft.ifft2(Z).real
    return z - z.min()


def photometric_stereo(images, light_dirs, chunk=None):
    """複数照明画像(Lambertian)から法線と反射率を復元(photometric_stereo)。
    images: (K,H,W)、light_dirs: (K,3) 正規化光源方向。"""
    I = np.stack([np.asarray(im, float) for im in images], axis=0)  # (K,H,W)
    L = np.asarray(light_dirs, float)                               # (K,3)
    K, H, W = I.shape
    Ivec = I.reshape(K, -1)                                         # (K, HW)
    if chunk is None:
        G = np.linalg.lstsq(L, Ivec, rcond=None)[0]                 # (3, HW) = albedo*normal
    else:
        chunk = int(chunk)
        if chunk < 1:
            raise ValueError("photometric_stereo: chunk must be >= 1")
        # 分解は一度だけ、右辺は画素ブロックごとに解いてピークメモリを抑える。
        Q, R = np.linalg.qr(L, mode="reduced")
        G = np.empty((3, H * W), dtype=np.float64)
        for start in range(0, H * W, chunk):
            stop = min(start + chunk, H * W)
            G[:, start:stop] = np.linalg.solve(R, Q.T @ Ivec[:, start:stop])
    albedo = np.sqrt(np.add.reduce(G * G))
    normals = G / _divisors(albedo)
    return {"normals": normals.T.reshape(H, W, 3),
            "albedo": albedo.reshape(H, W)}


def uncalibrated_photometric_stereo(images, method="exact"):
    """光源方向未知の photometric stereo(SVD で 3 階数近似、uncalibrated_photometric_stereo)。
    Bas-relief 曖昧性を残したまま法線場を復元。"""
    I = np.stack([np.asarray(im, float) for im in images], axis=0)
    K, H, W = I.shape
    M = I.reshape(K, -1)
    if method == "exact":
        U, S, Vt = np.linalg.svd(M, full_matrices=False)
    elif method == "fast":
        from scipy.sparse.linalg import svds
        U, S, Vt = svds(M, k=3, which="LM")
        order = np.argsort(S)[::-1]
        U, S, Vt = U[:, order], S[order], Vt[order]
    else:
        raise ValueError("uncalibrated_photometric_stereo: method must be 'exact' or 'fast'")
    B = S[:3, None] * Vt[:3]                                   # (3, HW) surface
    albedo = np.sqrt(np.add.reduce(B * B))
    length = albedo
    brightest = S.max(initial=0.0)
    dim = albedo <= 1e-10 * brightest
    if np.count_nonzero(dim):       # A pixel that is 0 in every picture comes out of the SVD as rounding residue, not as 0: it has no normal.
        length = np.where(dim, np.inf, albedo)
        unsure = albedo > 1e-14 * brightest
        if np.count_nonzero(unsure) + np.count_nonzero(dim) > len(albedo):      # in between: look at the pictures, for these few pixels only
            at = np.flatnonzero(dim & unsure)
            at = at[M[:, at].any(axis=0)]
            length[at] = albedo[at]
    normals = (B / length).T.reshape(H, W, 3)
    return {"normals": normals, "albedo": albedo.reshape(H, W)}


def sfs_pentland(image, slant=0.0, tilt=0.0):
    """Pentland の線形化 Shape-from-Shading で高さ場を復元(sfs_pentland)。

    ``slant`` は光源の天頂角、``tilt`` は光源のある方位角 [rad](0 = +列、pi/2 = +行。``hx_shade_height_field`` と
    同じ)。高さは観察側が正。線形化した像 ``I = cos(slant) - sin(slant)*(cos(tilt)*dz/dx + sin(tilt)*dz/dy)`` を
    解く。Pentland の論文は勾配の符号が逆の式で書くので、その式で作った像には符号を反転する。
    光に直交する向きの起伏は像に現れないので 0 に近づける(その近くでは雑音だけが大きくなる)。``slant`` = 0(既定)では像が高さの 1 次を
    含まず解けない: RuntimeWarning を出し、平均を引いた像をそのまま返す(高さではない)。
    """
    im = np.asarray(image, float)
    H, W = im.shape
    wx = 2 * np.pi * np.fft.fftfreq(W)[None, :]
    wy = 2 * np.pi * np.fft.fftfreq(H)[:, None]
    ss = np.sin(slant)
    if not abs(ss) > 1e-6:
        import warnings
        warnings.warn("sfs_pentland: slant=%r (light along the viewing axis) leaves no first-order shading to "
                      "invert; the result is the picture and no height. Pass the slant of the light source in "
                      "radians" % (slant,), RuntimeWarning, stacklevel=2)
    F = np.fft.fft2(im)
    # cos(slant) は像の平均(直流)にだけ入る定数で、分母の項ではない
    denom = -1j * wx * ss * np.cos(tilt) - 1j * wy * ss * np.sin(tilt)
    if abs(ss) > 1e-6:
        # 光に直交する向きの近くで分母が 0 に近づき、わずかな雑音が何百倍にもなる。画像の最低の空間周波数の
        # 1/8 を下限として抑える(画像の大きさ・光の角度・明るさの単位が変わっても効き方は同じ)。
        floor = ss * 2 * np.pi / max(H, W) / 8
        Z = F * np.conj(denom) / (np.abs(denom) ** 2 + floor ** 2)
    else:
        Z = F / np.cos(slant); Z[0, 0] = 0.0                                   # the picture without its mean
    z = np.fft.ifft2(Z).real
    return z - z.min()


def sfs_orig_lr(image, **kw):
    """Shape-from-Shading(原法 linear、sfs_orig_lr)。Pentland 実装を共用(``slant`` は必須)。"""
    return sfs_pentland(image, kw.get("slant", 0.0), kw.get("tilt", 0.0))


def sfs_mod_lr(image, **kw):
    """Shape-from-Shading(改良 linear、sfs_mod_lr)。Pentland 実装を共用(``slant`` は必須)。"""
    return sfs_pentland(image, kw.get("slant", 0.0), kw.get("tilt", 0.0))


def depth_from_focus(images, focus_positions=None):
    """フォーカススタックから画素ごと最良合焦位置=深度を推定(depth_from_focus)。

    合焦度は 5x5 窓の modified-Laplacian 応答を使い、最大の画像番号を ``index``、
    対応する ``focus_positions`` (省略時は番号)を ``depth``、最大応答を
    ``sharpness`` として返す。同点は従来どおり最初の画像を選ぶ。テクスチャが無い
    領域では合焦位置を決められず、番号 0 を返すので ``sharpness`` を信頼度として
    必ず併用する。

    出典: S. K. Nayar and Y. Nakagawa, “Shape from Focus,” IEEE Trans. Pattern
    Anal. Mach. Intell. 16(8), 824–831 (1994), doi:10.1109/34.308479.
    """
    from scipy.ndimage import laplace, uniform_filter
    stack = np.stack([np.asarray(im, float) for im in images], axis=0)
    K = stack.shape[0]
    sharpness = uniform_filter(np.abs(laplace(stack[0])), 5)
    best = np.zeros(sharpness.shape, dtype=np.intp)
    for k in range(1, K):
        candidate = uniform_filter(np.abs(laplace(stack[k])), 5)
        # np.argmax は最初の NaN を選び、同値なら最初の番号を保つ。
        update = ~np.isnan(sharpness) & (np.isnan(candidate) | (candidate > sharpness))
        sharpness[update] = candidate[update]
        best[update] = k
    if focus_positions is not None:
        fp = np.asarray(focus_positions, float)
        depth = fp[best]
    else:
        depth = best.astype(float)
    return {"depth": depth, "index": best, "sharpness": sharpness}


# ── 相対姿勢 / 三角測量 ──────────────────────────────────────────────────────── #
def rel_pose_to_fundamental_matrix(R, t, K1, K2=None):
    """相対姿勢 (R,t) と内部行列から基礎行列 F を計算(rel_pose_to_fundamental_matrix)。"""
    R = np.asarray(R, float); t = np.asarray(t, float).ravel()
    K1 = np.asarray(K1, float); K2 = K1 if K2 is None else np.asarray(K2, float)
    tx = np.array([[0, -t[2], t[1]], [t[2], 0, -t[0]], [-t[1], t[0], 0]])
    E = tx @ R
    return np.linalg.inv(K2).T @ E @ np.linalg.inv(K1)


def triangulate_points(P1, P2, pts1, pts2):
    """2 台のカメラ行列 (3x4) と対応点から 3D 点を DLT 三角測量(triangulate_points)。

    With coincident camera centres, this DLT can warn and return arbitrary coordinates
    such as the origin, or return NaN or infinity. Use :func:`camera.triangulate` or
    :func:`twoview.triangulate` for NaN rows with an optional true degeneracy mask.
    射影中心が一致すると警告とともに原点など任意の座標を返すことがあり、NaN や無限大もあり得る。
    退化行を NaN（マスクを要求すれば True）で受け取るには
    :func:`camera.triangulate` または :func:`twoview.triangulate` を使う。
    """
    P1 = np.asarray(P1, float); P2 = np.asarray(P2, float)
    pts1 = np.asarray(pts1, float); pts2 = np.asarray(pts2, float)
    if pts1.ndim != 2 or pts1.shape[1] != 2 or pts2.ndim != 2 or pts2.shape[1] != 2:
        raise ValueError("triangulate_points: pts1 and pts2 must both have shape (N, 2)")
    if len(pts1) != len(pts2):
        raise ValueError("triangulate_points: pts1 and pts2 must contain the same number of points")
    if len(pts1) == 0:
        return np.empty((0, 3), dtype=float)
    # 点ごとの 4x4 設計行列を一度に組み、SVD も一括で(点ごとの SVD と同じ LAPACK 呼び出し)
    A = np.empty((len(pts1), 4, 4), dtype=np.float64)
    depth = P1[2]
    A[:, :2] = pts1[:, :, None] * depth - P1[:2]
    A[:, 2:] = pts2[:, :, None] * P2[2] - P2[:2]
    _u, s, Vh = np.linalg.svd(A)
    X = Vh[:, -1]
    # A common camera centre solves every row, so the smallest singular value is 0; the centre itself has depth 0, and a whole ray
    # that fits makes the second smallest 0 too. Only then are the centres worked out. / 基線 0 の疑いがある時だけ中心を計算する。
    small = 1e-9 * s.item(0)
    if s.item(3) <= small and (s.item(2) <= small or depth.dot(X[0]) ** 2 <= 1e-18 * depth.dot(depth)):
        _notice_same_centre("triangulate_points", [P1, P2])
    return X[:, :3] / X[:, 3, None]


def reconstruct_points_stereo(pts_left, pts_right, focal=500.0, baseline=0.1, cx=0.0, cy=0.0):
    """左右対応点(行一致)から視差経由で 3D 点群を復元(reconstruct_points_stereo)。

    Use finite pixel coordinates and positive, finite focal length and baseline.
    Infinite disparity or invalid calibration warns. 無限大の視差、不正な焦点距離・基線は警告する。
    """
    pl = np.asarray(pts_left, float).reshape(-1, 2)
    pr = np.asarray(pts_right, float).reshape(-1, 2)
    disp = pl[:, 1] - pr[:, 1]
    magnitude = np.abs(disp)
    _notice_calibration("reconstruct_points_stereo", focal, baseline)
    if np.fmax.reduce(magnitude, initial=0.0) == _INF:
        _notice_infinite_disparity("reconstruct_points_stereo")
    disp[magnitude < 1e-9] = np.nan
    Z = focal * baseline / disp
    X = (pl[:, 1] - cx) * baseline / disp
    Y = (pl[:, 0] - cy) * baseline / disp
    return np.column_stack([X, Y, Z])


def _pose_in_front(E, pts1, pts2, K, op):
    """本質行列 E の 4 つの候補 (R, ±t) から、点が両カメラの前に来る姿勢を選ぶ。

    E だけでは 4 候補を区別できない(Hartley & Zisserman 9.6.3)。対応点を三角測量し、両カメラで
    深度 > 0 になる点が最も多い候補を採る(同数なら先の候補)。1 点も前に来なければ ``ValueError``。
    """
    U, _, Vt = np.linalg.svd(E)
    if np.linalg.det(U) < 0: U[:, -1] *= -1
    if np.linalg.det(Vt) < 0: Vt[-1] *= -1
    W = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1.0]])
    P1 = K @ np.hstack([np.eye(3), np.zeros((3, 1))])
    best_n, best = 0, None
    for R in (U @ W @ Vt, U @ W.T @ Vt):
        for t in (U[:, 2], -U[:, 2]):
            with np.errstate(divide="ignore", invalid="ignore"):      # 無限遠の点は数えない
                X = triangulate_points(P1, K @ np.hstack([R, t.reshape(3, 1)]), pts1, pts2)
                n = int(((X[:, 2] > 0) & (X @ R[2] + t[2] > 0)).sum())
            if n > best_n:
                best_n, best = n, (R, t)
    if best is None:
        raise ValueError(f"{op}: no relative pose puts any point in front of both cameras "
                         "(no baseline / pure rotation, or wrong correspondences)")
    return best


def reconst3d_from_fundamental_matrix(pts1, pts2, K):
    """基礎行列経由で相対姿勢を分解し対応点を三角測量(reconst3d_from_fundamental_matrix)。

    点はカメラ 1 の座標系で、長さの単位は 2 台のカメラの間隔(``|t| = 1``)。4 つの分解のうち、
    内れ値の点が両カメラの前に来るものを使う。
    """
    pts1 = np.asarray(pts1, float); pts2 = np.asarray(pts2, float)
    if pts1.ndim != 2 or pts1.shape[1] != 2 or pts2.ndim != 2 or pts2.shape[1] != 2:
        raise ValueError("reconst3d_from_fundamental_matrix: point arrays must have shape (N, 2)")
    if len(pts1) != len(pts2):
        raise ValueError("reconst3d_from_fundamental_matrix: point counts must match")
    K = np.asarray(K, float)
    r = match_fundamental_matrix_ransac(pts1, pts2)
    F = r["F"]; E = K.T @ F @ K
    R, t = _pose_in_front(E, pts1[r["inliers"]], pts2[r["inliers"]], K,
                          "reconst3d_from_fundamental_matrix")
    P1 = K @ np.hstack([np.eye(3), np.zeros((3, 1))])
    P2 = K @ np.hstack([R, t.reshape(3, 1)])
    X = triangulate_points(P1, P2, pts1, pts2)
    return {"points_3d": X, "R": R, "t": t, "F": F}


def decode_structured_light_pattern(phase_images, periods):
    """位相シフト構造化光の画像列から**折り返した位相** [-π, π] を復号(decode_structured_light_pattern)。

    phase_images: N 枚の等間隔位相シフト画像。返る位相は縞 1 本ごとに同じ値へ戻るので、**絶対位相
    (=対応)ではない**: 1 つの周期の縞だけからは、何本目の縞かは決まらない。``periods`` は計算に使わない
    (呼び出しの互換のため残す)。絶対位相が要るときは ``fringe`` の位相接続か、複数周期の撮影を使う。

    Returns the **wrapped** phase; the fringe number cannot be known from one period."""
    imgs = np.stack([np.asarray(im, float) for im in phase_images], axis=0)
    N = imgs.shape[0]
    k = np.arange(N)
    num = (imgs * np.sin(2 * np.pi * k / N)[:, None, None]).sum(0)
    den = (imgs * np.cos(2 * np.pi * k / N)[:, None, None]).sum(0)
    phase = np.arctan2(-num, den)
    return phase


# ── 相対姿勢 / 歪み F / ステレオ面復元 ─────────────────────────────────────────── #
def vector_to_rel_pose(points1, points2, K, thresh=1.0, iters=200, seed=0):
    """点対応と内部行列から相対姿勢 (R,t) を推定(本質行列分解)(vector_to_rel_pose)。

    ``X2 = R @ X1 + t``、``t`` は単位長(長さは画像だけでは決まらない)。4 つの分解のうち、内れ値の点が
    両カメラの前に来るものを返す。どの分解でも 1 点も前に来なければ ``ValueError``。
    """
    K = np.asarray(K, float)
    r = match_essential_matrix_ransac(points1, points2, K, thresh, iters, seed)
    inl = r["inliers"]
    R, t = _pose_in_front(r["E"], np.asarray(points1, float).reshape(-1, 2)[inl],
                          np.asarray(points2, float).reshape(-1, 2)[inl], K, "vector_to_rel_pose")
    return {"R": R, "t": t, "E": r["E"], "inliers": r["inliers"]}


def rel_pose_to_essential_matrix(R, t):
    """相対姿勢 (R,t) から本質行列 E = [t]x R(rel_pose_to_essential_matrix)。"""
    R = np.asarray(R, float); t = np.asarray(t, float).ravel()
    tx = np.array([[0, -t[2], t[1]], [t[2], 0, -t[0]], [-t[1], t[0], 0]])
    return tx @ R


def vector_to_fundamental_matrix_distortion(points1, points2, thresh=1.0, iters=200, seed=0):
    """歪み込みで基礎行列を RANSAC 推定(歪みは小と仮定し正規化 8-point)
    (vector_to_fundamental_matrix_distortion)。"""
    return match_fundamental_matrix_ransac(points1, points2, thresh, iters, seed)


def match_fundamental_matrix_distortion_ransac(points1, points2, thresh=1.0, iters=200, seed=0):
    """歪み込み基礎行列の RANSAC 推定(match_fundamental_matrix_distortion_ransac)。"""
    return match_fundamental_matrix_ransac(points1, points2, thresh, iters, seed)


def match_rel_pose_ransac(points1, points2, K, thresh=1.0, iters=200, seed=0):
    """点対応から相対姿勢を RANSAC 推定(match_rel_pose_ransac)。"""
    return vector_to_rel_pose(points1, points2, K, thresh, iters, seed)


def reconstruct_surface_stereo(disparity, focal=500.0, baseline=0.1, cx=0.0, cy=0.0):
    """視差画像の有効な画素を 3-D の点へ写す(reconstruct_surface_stereo)。

    ``Z = focal * baseline / d``、``X = (col - cx) * baseline / d``、``Y = (row - cy) * baseline / d``。
    NaN と inf と 0 の視差は無効として落とす。有効な画素が無いと (0, 3) の空を返す(理由: 無効の
    画素は点を作らない)。空の入力(``disparity`` が 0 要素)は ValueError。
    """
    d = np.asarray(disparity, float)
    if d.size == 0:
        raise ValueError("reconstruct_surface_stereo: disparity is empty — pass at least one pixel")
    if d.ndim != 2:
        raise ValueError("reconstruct_surface_stereo: disparity must be 2-D, got %r" % (d.shape,))
    if not (np.isfinite([focal, baseline, cx, cy]).all() and focal > 0 and baseline > 0):
        raise ValueError("reconstruct_surface_stereo: focal and baseline must be positive and finite")
    H, W = d.shape
    rr, cc = np.mgrid[0:H, 0:W]
    valid = np.isfinite(d) & (np.abs(d) > 1e-6)
    dd = np.where(valid, d, np.nan)
    Z = focal * baseline / dd
    X = (cc - cx) * baseline / dd
    Y = (rr - cy) * baseline / dd
    pts = np.column_stack([X[valid], Y[valid], Z[valid]])
    return pts


def gen_binocular_proj_rectification(F, shape):
    """基礎行列からステレオ平行化のためのエピポール整列変換を推定
    (gen_binocular_proj_rectification)。右画像のホモグラフィ H2 を返す。"""
    F = np.asarray(F, float); H, W = shape
    U, S, Vt = np.linalg.svd(F.T)
    e2 = U[:, -1]; e2 = e2 / (e2[2] + 1e-12)                # 右エピポール
    T = np.array([[1, 0, -W / 2], [0, 1, -H / 2], [0, 0, 1.0]])
    ex, ey = (T @ e2)[:2]
    alpha = 1.0 if ex >= 0 else -1.0
    n = np.hypot(ex, ey) + 1e-12
    Rr = np.array([[alpha * ex / n, alpha * ey / n, 0],
                   [-alpha * ey / n, alpha * ex / n, 0], [0, 0, 1.0]])
    f = (Rr @ T @ e2)[0]
    G = np.array([[1, 0, 0], [0, 1, 0], [-1.0 / (f + 1e-12), 0, 1]])
    return np.linalg.inv(T) @ G @ Rr @ T


def select_grayvalues_from_channels(image_stack, index_image):
    """index 画像に従い多チャネルスタックから画素ごとにグレー値を選ぶ
    (select_grayvalues_from_channels)。焦点スタックからの合成に。"""
    if isinstance(image_stack, np.ndarray):
        stack = np.asarray(image_stack, dtype=float)
    else:
        stack = np.stack([np.asarray(im, float) for im in image_stack], axis=0)
    idx = np.clip(np.asarray(index_image, int), 0, stack.shape[0] - 1)
    H, W = idx.shape
    rr, cc = np.mgrid[0:H, 0:W]
    return stack[idx, rr, cc]


def reconstruct_surface_structured_light(phase_images, periods, focal=500.0, baseline=0.1):
    """構造化光の位相復号 → 視差 → 3D サーフェス復元(reconstruct_surface_structured_light)。

    ``視差 = 位相 / 2π × 周期``(位相は [0, 2π) で読む)。位相は折り返しているので、**位相がそのまま視差を表し、
    視差が全画素で 1 周期より小さい**ときだけ正しい。隣の画素との差が半周期を超える所があれば、折り返しか深さの
    段差なので ``UserWarning`` を出す(画像全体が同じ縞の番号だけずれた場合は検出できない)。縞の本数をまたぐ
    場合は、位相接続した視差を ``reconstruct_surface_stereo`` に渡す。
    """
    phase = decode_structured_light_pattern(phase_images, periods)
    period = periods if np.isscalar(periods) else periods[0]
    disparity = phase / (2 * np.pi) * period
    # 視差は正なので、負の位相(π を超えた分)は 1 周期を足した値。0 とみなす幅は reconstruct_surface_stereo と同じ
    disparity = np.where(disparity < -1e-6, disparity + period, disparity)
    jumps = sum(int((np.abs(np.diff(disparity, axis=k)) > 0.5 * abs(period)).sum()) for k in (0, 1))
    if jumps:
        import warnings
        warnings.warn("reconstruct_surface_structured_light: the disparity jumps by more than half a period "
                      "between neighbouring pixels at %d places. If it exceeds one period the phase is wrapped "
                      "and these depths are wrong: unwrap it and pass the disparity to "
                      "reconstruct_surface_stereo" % jumps, UserWarning, stacklevel=2)
    return reconstruct_surface_stereo(disparity, focal, baseline)
