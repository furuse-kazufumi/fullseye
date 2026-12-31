# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""pnp3d — Perspective-n-Point: 3D-2D 対応からカメラ姿勢を復元(射影の逆問題)。

match3d.project_points が順方向(3D → 2D)なら、pnp3d はその逆(既知の 3D 点とその 2D 投影 +
内部行列 K から回転 R・並進 t を復元)。Physical AI の物体姿勢推定・hand-eye・AR の核。

手順(:func:`pnp_pose` / :func:`dlt_pose`):
  1. **正規化** — 画素は ``K⁻¹`` で正規化画像座標(光線)へ、3D 点は重心を原点・平均距離を
     ``√3`` へ(Hartley 正規化)。素の画素座標・世界座標で DLT を組むと係数行列の条件数が
     焦点距離や世界原点からの距離に比例して悪化する(2026-09-02 実測: 世界原点を
     (100,200,0) ずらすだけでカメラ中心誤差 0.02 → 2.1、再投影 4.5 → 106 px)。
  2. **初期姿勢** — 非共平面なら DLT(``x ≅ P X`` を SVD で解き ``M=K⁻¹P`` を正規直交化)、
     共平面/準共平面(:func:`coplanarity_ratio` < :data:`_COPLANAR_TOL`)なら平面→画像の
     ホモグラフィを分解する平面 PnP(H&Z §8.1.1)。準共平面でも DLT は組めるので両方を
     試し、精密化後の再投影 RMS が小さい方を採る。
  3. **精密化** — 再投影誤差の Levenberg-Marquardt(解析ヤコビアン)。DLT は代数誤差の
     最小化で、ノイズ下では幾何誤差最小の解から系統的にずれる(0.5 px ノイズで回転誤差
     0.35° → 精密化後 0.06°、camera.solve_pnp と同等)。

外れ値には pnp_ransac。GT 検証 = 既知姿勢で投影 → 復元 → pose_error ~0・再投影 ~0。

規約: 同次投影 x ≅ K (R X + t)、u=x0/x2, v=x1/x2(match3d.project_points と一致)。
"""
import numpy as np


def _as_image_points(points_2d, name="points_2d"):
    """画像平面の点列を (N,2) float へ。**fail-closed**: 画像や 3-D 点は明示拒否。

    ここが緩かったために「2-D 点列を要求する引数へ 32x32 の画像を渡す」使い方が
    生の ``IndexError`` になっていた(2026-09-01 実測)。何が悪いかを名指しする
    ``ValueError`` にすると、呼び手は入力を直せる — 素の IndexError では
    「この op の契約の穴」なのか「入力が悪い」のか区別できない。
    """
    x = np.asarray(points_2d, float)
    if x.ndim != 2 or x.shape[1] != 2:
        raise ValueError(
            f"{name} must be (N, 2) image-plane points, got shape {x.shape}"
            + (" — this looks like an image, not a point list;"
               " project 3-D points with match3d.project_points first"
               if x.ndim == 2 and x.shape[1] > 3 else "")
        )
    if not np.all(np.isfinite(x)):
        raise ValueError(f"{name} contains non-finite values (NaN/Inf)")
    return x


def _project(X, K, R, t):
    """3D 点 (n,3) → 2D (n,2)。x = K(RX+t)、透視除算。"""
    Xc = (R @ np.asarray(X, float).T).T + np.asarray(t, float)
    x = (np.asarray(K, float) @ Xc.T).T
    with np.errstate(divide="ignore", invalid="ignore"):
        return x[:, :2] / x[:, 2:3]


def _relative_depth_mask(Xc):
    """姿勢の尺度に対して有限・非零な深度を返す。 / Keep finite non-zero depths relative to pose scale."""
    Xc = np.asarray(Xc, float)
    scale = max(float(np.max(np.abs(Xc))), np.finfo(float).tiny)
    tol = 1e-12 * scale
    return np.isfinite(Xc).all(axis=1) & (np.abs(Xc[:, 2]) > tol)


def reprojection_error(points_3d, points_2d, K, R, t):
    """再投影誤差(RMS ピクセル)。姿勢の当てはまり評価。→ scalar。

    Raises ValueError: points_2d が (N,2) でない / 点数不一致 / 非有限。

    計算: 各 3D 点を ``x = K (R X + t)`` で投影して ``u = x0/x2``, ``v = x1/x2`` を取り、観測 2D 点とのユークリッド距離 d_i [px] の RMS ``sqrt(mean(d_i²))`` を返す。

    - ``points_3d`` (N,3)、``points_2d`` (N,2)(画素座標、``project_points`` と同じ規約)、``K`` (3,3)、``R`` (3,3)、``t`` (3,)。R, t は world → camera(``Xc = R X + t``)。
    - 深度 ``x2`` が負の点(カメラ後方)もそのまま割って投影するので、誤った姿勢では前後反転した点が「近く」に見えることがある。``x2 = 0`` は除算で inf/NaN になり検査しない。
    - 単位は画素。対応が正しく K が合っていれば画素ノイズ程度(サブピクセル)。
    - 典型: ``dlt_pose`` / ``pnp_ransac`` の結果を評価する。``pnp_ransac`` の ``info["rms"]`` は同じ量(inlier 集合上)。GT 姿勢との比較は ``pose_error``。
    """
    x = _as_image_points(points_2d)
    proj = _project(points_3d, K, R, t)
    if len(proj) != len(x):
        raise ValueError(
            f"3D and 2D point counts do not match ({len(proj)} vs {len(x)})")
    d = np.linalg.norm(proj - x, axis=1)
    return float(np.sqrt(np.mean(d ** 2)))


def _orthonormalize(M3):
    """3x3 行列を最近傍の回転行列へ(SVD、det=+1 を強制)。→ R。"""
    U, S, Vt = np.linalg.svd(M3)
    D = np.diag([1.0, 1.0, np.sign(np.linalg.det(U @ Vt))])
    return U @ D @ Vt, S


def coplanarity_ratio(points_3d):
    """3D 点集合の非平面度 = 共分散の最小/最大固有値比の平方根
    (= RMS 垂直偏差 / RMS 面内広がり、スケール不変)。

    0 に近いほど共平面(全点が 1 平面に載る)。DLT は非共平面点を要するため
    この比が小さい入力は縮退する。→ float(>= 0)。全点一致(退化)なら 0。
    """
    X = np.asarray(points_3d, float)
    Xc = X - X.mean(axis=0)
    cov = (Xc.T @ Xc) / len(Xc)          # 3x3 共分散(主軸方向の分散)
    w = np.clip(np.linalg.eigvalsh(cov), 0.0, None)   # 昇順・非負
    if w[-1] <= 0.0:
        return 0.0                        # 面内の広がりも 0 = 全点一致
    return float(np.sqrt(w[0] / w[-1]))


# 一般 DLT だけでは信頼できない共平面性の閾値(RMS 厚み / RMS 面内広がり)。
# この比を下回る入力は平面 PnP(ホモグラフィ分解)も初期姿勢の候補に加える。
# 旧値 1e-6 は「厳密に平面」しか捕まえられず、厚み比 5e-2 でも 0.3 px ノイズで
# 素の DLT が 170° 級に破綻していた(2026-09-02 実測)。
_COPLANAR_TOL = 0.05

# 全点が一直線/一点(2 番目の広がりも 0)なら姿勢は定まらない → fail-closed。
_DEGENERATE_TOL = 1e-9


def _rodrigues(w):
    """回転ベクトル (3,) → 回転行列。"""
    w = np.asarray(w, float)
    th = float(np.linalg.norm(w))
    if th < 1e-12:
        return np.eye(3)
    k = w / th
    Kx = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(th) * Kx + (1.0 - np.cos(th)) * Kx @ Kx


def _normalized_rays(x, K):
    """画素 (N,2) → K⁻¹ 正規化画像座標 (N,2)。"""
    Kinv = np.linalg.inv(np.asarray(K, float))
    m = np.hstack([x, np.ones((len(x), 1))]) @ Kinv.T
    return m[:, :2] / m[:, 2:3]


def _hartley_3d(X):
    """3D Hartley 正規化: 重心→原点、平均距離→√3。→ (T (4x4), X_n)。"""
    c = X.mean(0)
    md = float(np.mean(np.linalg.norm(X - c, axis=1)))
    s = np.sqrt(3.0) / md if md > np.finfo(float).tiny else 1.0
    T = np.eye(4)
    T[:3, :3] *= s
    T[:3, 3] = -s * c
    return T, (X - c) * s


def _hartley_2d(m):
    """2D Hartley 正規化: 重心→原点、平均距離→√2。→ (T (3x3), m_n)。"""
    c = m.mean(0)
    md = float(np.mean(np.linalg.norm(m - c, axis=1)))
    s = np.sqrt(2.0) / md if md > np.finfo(float).tiny else 1.0
    T = np.array([[s, 0.0, -s * c[0]], [0.0, s, -s * c[1]], [0.0, 0.0, 1.0]])
    return T, (m - c) * s


def _pose_from_M(M, X):
    """M ≅ λ[R|t](正規化座標での射影)から (R, t) を符号・scale 込みで確定。"""
    depth = M[2, :3] @ X.T + M[2, 3]
    if np.mean(depth) < 0:                  # 点がカメラ前方(depth>0)になる符号
        M = -M
    R, S = _orthonormalize(M[:, :3])
    t = M[:, 3] / np.mean(S)                # λ を除く
    return R, t


def _dlt_init(X, m):
    """一般 DLT(正規化座標)。X (N,3) 世界点、m (N,2) 正規化画像座標。→ (R, t)。"""
    T3, Xn = _hartley_3d(X)
    T2, mn = _hartley_2d(m)
    n = len(Xn)
    A = np.zeros((2 * n, 12))
    for i in range(n):
        Xi = np.append(Xn[i], 1.0)
        u, v = mn[i]
        A[2 * i, 4:8] = -Xi
        A[2 * i, 8:12] = v * Xi
        A[2 * i + 1, 0:4] = Xi
        A[2 * i + 1, 8:12] = -u * Xi
    _, _, Vt = np.linalg.svd(A, full_matrices=A.shape[0] < A.shape[1])
    Pn = Vt[-1].reshape(3, 4)
    M = np.linalg.inv(T2) @ Pn @ T3         # 正規化を戻す: m ≅ T2⁻¹ Pn T3 X
    return _pose_from_M(M, X)


def _planar_init(X, m):
    """平面 PnP: 最小二乗平面の面内座標→正規化画像のホモグラフィを分解(H&Z §8.1.1)。

    面内基底 B[:, :2] で ``X = c + B p``(p は (N,2) 面内座標)とし、``m ≅ H [p;1]`` を
    DLT で解いて ``H ≅ [r1 r2 t]`` から R・t を復元する。準共平面入力でも
    最良平面のホモグラフィが初期値として十分で、あとは精密化が面外成分を拾う。
    """
    c = X.mean(0)
    Xc = X - c
    _, _, Vt = np.linalg.svd(Xc, full_matrices=False)  # full_matrices=False: U は捨てるのに (N,N) を確保していた(2026-09-06 実測 20000 点で 3.73 s / 3.2 GB → 0.88 ms、Vt はビット一致)
    B = Vt.T                                # 列: 面内 2 軸 + 法線
    if np.linalg.det(B) < 0:
        B[:, 2] = -B[:, 2]
    p2 = Xc @ B[:, :2]
    Tp, pn = _hartley_2d(p2)
    Tm, mn = _hartley_2d(m)
    n = len(X)
    A = np.zeros((2 * n, 9))
    for i in range(n):
        x, y = pn[i]
        u, v = mn[i]
        A[2 * i] = [-x, -y, -1, 0, 0, 0, u * x, u * y, u]
        A[2 * i + 1] = [0, 0, 0, -x, -y, -1, v * x, v * y, v]
    _, _, Vt2 = np.linalg.svd(A, full_matrices=A.shape[0] < A.shape[1])
    H = np.linalg.inv(Tm) @ Vt2[-1].reshape(3, 3) @ Tp
    best = None
    for s in (1.0, -1.0):
        lam = s / max(0.5 * (np.linalg.norm(H[:, 0]) + np.linalg.norm(H[:, 1])), 1e-12)
        r1, r2, t_h = lam * H[:, 0], lam * H[:, 1], lam * H[:, 2]
        Rh, _ = _orthonormalize(np.stack([r1, r2, np.cross(r1, r2)], 1))
        R = Rh @ B.T                        # 面内フレーム → 世界フレーム
        t = t_h - R @ c
        front = float((((X @ R.T) + t)[:, 2] > 0).mean())
        proj = X @ R.T + t
        if _relative_depth_mask(proj).all():
            proj = _project(X, np.eye(3), R, t)
            err = float(np.mean(np.linalg.norm(proj - m, axis=1)))
        else:
            err = np.inf
        score = (front, -err)
        if best is None or score > best[0]:
            best = (score, R, t)
    return best[1], best[2]


def _refine_lm(X, x, K, R, t, iters=30):
    """再投影誤差の Levenberg-Marquardt 精密化(解析ヤコビアン、左乗の微小回転)。→ (R, t)。"""
    K = np.asarray(K, float)
    N = len(X)
    # Parametrise the rotation about the point centroid, not the world origin:
    # X_c = R (X - c) + t'. With a far world origin (|X| ~ 1e2..1e3) a rotation
    # update about the origin moves the points by |X|·δω and t must undo it, an
    # ill-conditioned coupling on which LM stalled (offset (1000,0,0): 110 px rms
    # after 300 iterations, 2026-09-02). Centred, the two are nearly decoupled.
    c = X.mean(0)
    X = X - c
    t = t + R @ c

    if not _relative_depth_mask(X @ R.T + t).all():
        return R, t - R @ c

    def residual(R, t):
        return (_project(X, K, R, t) - x).ravel()

    r = residual(R, t)
    cost = float(r @ r)
    lam = 1e-3
    for _ in range(int(iters)):
        Xr = X @ R.T                                            # (N,3)
        Xc = Xr + t
        # d Xc / d[δω, δt] = [ -[R X]x | I ]  (R ← exp(δω) R, t ← t + δt)
        # ★2026-10-07 レビュー修正: 旧式は回転ブロックに -[Xc]x(= t も回す更新の微分)を使い、
        # 実際の更新(t は回さない)と食い違っていた。初期値が良いほど収束が線形に遅くなり、
        # 30 反復で最小に届かないことがあった(重心中心化した DLT 初期値で 50 反復要した)。
        J3 = np.zeros((N, 3, 6))
        J3[:, 0, 1] = Xr[:, 2]; J3[:, 0, 2] = -Xr[:, 1]
        J3[:, 1, 0] = -Xr[:, 2]; J3[:, 1, 2] = Xr[:, 0]
        J3[:, 2, 0] = Xr[:, 1]; J3[:, 2, 1] = -Xr[:, 0]
        J3[:, 0, 3] = J3[:, 1, 4] = J3[:, 2, 5] = 1.0
        A = np.einsum("ij,njk->nik", K, J3)                     # d(K Xc)/dξ (N,3,6)
        p = Xc @ K.T                                            # (N,3)
        if not _relative_depth_mask(Xc).all() or not np.isfinite(p).all():
            break
        z = p[:, 2]
        Ju = (A[:, 0, :] * z[:, None] - p[:, 0:1] * A[:, 2, :]) / (z ** 2)[:, None]
        Jv = (A[:, 1, :] * z[:, None] - p[:, 1:2] * A[:, 2, :]) / (z ** 2)[:, None]
        J = np.empty((2 * N, 6))
        J[0::2] = Ju
        J[1::2] = Jv
        H = J.T @ J
        g = J.T @ r
        try:
            diagonal = np.maximum(np.diag(H), np.finfo(float).tiny)
            step = np.linalg.solve(H + lam * np.diag(diagonal), -g)
        except np.linalg.LinAlgError:
            break
        R_new = _rodrigues(step[:3]) @ R
        t_new = t + step[3:]
        r_new = residual(R_new, t_new)
        cost_new = float(r_new @ r_new) if np.isfinite(r_new).all() else np.inf
        if cost_new < cost:
            R, t, r, cost, lam = R_new, t_new, r_new, cost_new, max(lam * 0.5, 1e-9)
            scale = max(float(np.max(np.abs(X))), float(np.max(np.abs(t))),
                        np.finfo(float).tiny)
            step_size = max(float(np.linalg.norm(step[:3])),
                            float(np.linalg.norm(step[3:])) / scale)
            if step_size < 1e-12:
                break
        else:
            lam = min(lam * 4.0, 1e6)
    return R, t - R @ c


def _check_inputs(points_3d, points_2d, name):
    X = np.asarray(points_3d, float)
    x = _as_image_points(points_2d)
    n = len(X)
    if X.ndim != 2 or X.shape[1] != 3:
        raise ValueError(f"points_3d must be (N, 3), got shape {X.shape}")
    if not np.all(np.isfinite(X)):
        raise ValueError("points_3d contains non-finite values (NaN/Inf)")
    if n < 6:
        raise ValueError(f"{name} requires at least 6 points")
    if len(x) != n:
        raise ValueError(
            f"3D and 2D point counts do not match ({n} vs {len(x)})")
    return X, x


def pnp_pose(points_3d, points_2d, K, refine=True, iters=30):
    """正規化 DLT / 平面 PnP 初期化 + LM 精密化で姿勢を復元。→ (R (3,3), t (3,), rms)。

    :func:`dlt_pose` の完全版(モジュール docstring の手順 1〜3)。``rms`` は返した姿勢の
    再投影 RMS 誤差 [px](小さいほど当てはまりが良い; 対応が正しく K が合っていれば
    画素ノイズ程度)。``refine=False`` で初期姿勢のみ(RANSAC の最小標本など速度優先時)。

    平らな物は、裏返した向きもほぼ同じだけ合い、``rms`` では見分けられない。見分けと誤差が要るなら ``frame_from_marks``。
    ほぼ一直線上の点では、再投影誤差が小さくても軸まわりの回転の拘束が弱い。
    Nearly collinear points can fit the image with small RMS while leaving the turn
    about the line poorly determined. :func:`camera.solve_pnp` warns on an ill-conditioned fit.

    Raises ValueError: 形状不正 / 6 点未満 / 点数不一致 / 非有限 / 全点が一直線か
        一点(姿勢が定まらない)。
    """
    X, x = _check_inputs(points_3d, points_2d, "pnp_pose")
    K = np.asarray(K, float)
    sv = np.linalg.svd(X - X.mean(0), compute_uv=False)
    if sv[0] <= 0.0 or sv[1] <= _DEGENERATE_TOL * sv[0]:
        raise ValueError(
            "PnP requires 3D points spanning at least a plane "
            "(all points collinear/coincident: pose is not determined)")
    # ★2026-10-07 レビュー修正: 世界原点から遠い点群(オフセット 1e4、画素ノイズ 0.5 px)で
    # DLT の脱正規化 M = T2⁻¹·Pn·T3 の並進列が桁落ちし、t が壊れた初期値から LM が
    # 回転誤差 175° の別解へ落ちていた。入口で重心 c を引いて解き、最後に t − R·c で戻す
    # (Xc = R(X − c) + t' = R X + (t' − R c))。
    c_world = X.mean(0)
    X = X - c_world
    m = _normalized_rays(x, K)
    candidates = []
    planar = coplanarity_ratio(X) < _COPLANAR_TOL
    if not (planar and sv[2] <= _DEGENERATE_TOL * sv[0]):   # exactly planar: DLT is pure noise
        candidates.append(_dlt_init(X, m))
    if planar:
        candidates.append(_planar_init(X, m))
    best = None
    for R0, t0 in candidates:
        if refine:
            R0, t0 = _refine_lm(X, x, K, R0, t0, iters=iters)
        rms = reprojection_error(X, x, K, R0, t0)
        front = float(((X @ R0.T + t0)[:, 2] > 0).mean())
        score = (front, -rms)
        if best is None or score > best[0]:
            best = (score, R0, t0, rms)
    _, R, t, rms = best
    if refine and best[0][0] == 1.0:                           # 平らな物は、裏返した向きにも谷がある
        from camera import _pnp_deepest

        def refine_from(R1, t1, n):
            R1, t1 = _refine_lm(X, x, K, R1, t1, iters=n)
            return R1, t1, float(reprojection_error(X, x, K, R1, t1)) ** 2 * X.shape[0]

        R, t, cost = _pnp_deepest(X, R, t, float(rms) ** 2 * X.shape[0], refine_from)
        rms = np.sqrt(cost / X.shape[0])
    return R, t - R @ c_world, float(rms)


def dlt_pose(points_3d, points_2d, K):
    """DLT で 3D-2D 対応からカメラ姿勢を復元(K 既知)。→ (R (3,3), t (3,))。6 点以上必要。

    :func:`pnp_pose` の (R, t) 部分(正規化 DLT + 平面 PnP 分岐 + LM 精密化)。再投影
    RMS も要るなら :func:`pnp_pose` を使う。共平面入力(チェッカーボード等)は平面 PnP へ
    自動で振り分ける(旧実装は fail-closed で拒否していたが、正しく解けるので解く)。

    手順(モジュール関数 ``pnp3d.pnp_pose`` を ``refine=True`` で呼ぶ):
    - 画素を ``K⁻¹`` で正規化画像座標へ、3D 点は Hartley 正規化(重心を原点、平均距離 √3)して DLT(12 未知数の SVD)を解く。
    - 共平面度(共分散の最小/最大固有値比の平方根)が 0.05 未満なら平面 PnP(ホモグラフィ分解)も候補に加え、厳密に平面(3 番目の広がりが 0)なら DLT を省く。
    - 各候補を再投影誤差の Levenberg-Marquardt(最大 30 反復)で精密化し、前方点(深度 > 0)の割合が最大、同点なら再投影 RMS が最小の候補を採る。

    返り値: ``R`` (3,3) 回転(det=+1)、``t`` (3,)(世界座標と同じ単位)。規約 ``Xc = R X + t``、``x ≅ K Xc``。

    Raises ``ValueError``: ``points_2d`` が (N,2) でない(画像を渡した場合は名指しで拒否)/ ``points_3d`` が (N,3) でない / 非有限 / 6 点未満 / 点数不一致 / 全点が一直線か一点。

    ほぼ一直線上の点では軸まわりの回転の拘束が弱い。 / Pose resection from nearly collinear
    points can leave the turn about their line poorly determined even with a small pixel residual.

    注意: 外れ値には無防備(全点を等しく使う)。誤対応があるなら ``pnp_ransac``。決定論的(乱数なし)。評価は ``reprojection_error``、GT との比較は ``pose_error``。
    """
    R, t, _ = pnp_pose(points_3d, points_2d, K, refine=True)
    return R, t


def pnp_ransac(points_3d, points_2d, K, thresh=2.0, iters=300, seed=0):
    """外れ値に頑健な PnP(RANSAC + 最終 DLT リフィット)。→ (R, t, inlier_mask, info)。

    6 点の最小サンプルで DLT(精密化なし)→ 再投影誤差 < thresh の inlier 最大化 →
    inlier 全体で :func:`pnp_pose`(精密化あり)リフィット。

    Raises ValueError: points_2d が (N,2) でない / points_3d が (N,3) でない /
        点数不一致 / 6 点未満 / 非有限。

    引数:
    - ``thresh``: 再投影誤差のしきい値 [px](ユークリッド距離、既定 2.0)。これ未満を inlier とする。
    - ``iters``: 反復数(既定 300)。早期終了はせず必ずこの回数回す。各反復は 6 点を非復元抽出し初期姿勢だけを解く(縮退した標本は捨てて次へ)。
    - ``seed``: ``numpy.random.default_rng(seed)`` に渡す。同じ入力と seed なら結果は再現する。

    返り値: ``R`` (3,3)、``t`` (3,)(規約 ``Xc = R X + t``)、``inlier_mask`` bool (N,)、``info`` dict。
    ``info`` のキーは ``n_inliers`` / ``inlier_ratio`` / ``iters`` / ``rms``(最終姿勢の再投影 RMS [px]、inlier 集合上)。
    返す ``inlier_mask`` / ``n_inliers`` / ``inlier_ratio`` / ``rms`` はすべて**返す姿勢**で数え直した値
    (最良仮説のものではない。2026-11-05 敵対的検証 G1)。

    - 最良標本の inlier が 6 未満のときは全点で解き直す fallback に入り、``info["fallback"] = True`` が付く。このとき ``inlier_mask`` は fallback 姿勢で数え直した実測値なので、``inlier_ratio`` が小さいまま返ることがある(合意を捏造しない)。fallback も失敗すれば ``ValueError``。
    - inlier 数の比較は「より多い」だけを更新するので、同数なら先に見つかった標本が残る。
    - 最終姿勢は inlier 全体でのリフィット(LM 精密化あり)。リフィットで合意(内れ値の数)が仮説より減るなら、仮説の姿勢を返す。
    - Raises ``ValueError``: 形状不正 / 6 点未満 / 点数不一致 / 非有限(``dlt_pose`` と同じ入口検査)。
    - 評価は ``reprojection_error``、GT 比較は ``pose_error``。
    """
    X, x = _check_inputs(points_3d, points_2d, "PnP")
    n = len(X)
    rng = np.random.default_rng(seed)
    best_inliers = None
    best_count = -1
    best_pose = None
    for _ in range(iters):
        idx = rng.choice(n, 6, replace=False)
        try:
            R, t, _ = pnp_pose(X[idx], x[idx], K, refine=False)
        except (ValueError, np.linalg.LinAlgError):
            continue
        proj = _project(X, K, R, t)
        err = np.linalg.norm(proj - x, axis=1)
        inliers = err < thresh
        c = int(inliers.sum())
        if c > best_count:
            best_count = c
            best_inliers = inliers
            best_pose = (R, t)
    if best_inliers is None or best_count < 6:
        # RANSAC が最小合意(6 inlier)に届かず → 全点 PnP で fallback。
        # 旧実装は inlier_ratio=1.0・n_inliers=n を無条件で載せ「100% コンセンサス」を
        # 詐称していた。ここでは実測の再投影誤差で inlier を数え直し honest に報告する。
        try:
            R, t, rms = pnp_pose(X, x, K)
        except (ValueError, np.linalg.LinAlgError) as e:
            # 縮退など PnP 不能。姿勢を捏造せず fail-closed で失敗を明示する。
            raise ValueError(
                f"pnp_ransac: RANSAC consensus insufficient and full-point PnP fallback also failed: {e}"
            ) from e
        proj = _project(X, K, R, t)
        err = np.linalg.norm(proj - x, axis=1)
        mask = err < thresh
        info = {
            "n_inliers": int(mask.sum()),
            "inlier_ratio": float(mask.mean()),
            "iters": iters,
            "fallback": True,
            "rms": rms,
        }
        return R, t, mask, info
    # ★2026-11-05(敵対的検証 G1): 以前は当てはめ直した姿勢を返しながら、inlier_mask /
    # n_inliers / inlier_ratio は「最良の 6 点仮説」のものを返していた(返した姿勢で数え直すと
    # 74 → 107 点、35 点が食い違う)。featmatch._refit_keeping_consensus と同じ規則で、
    # 返す inliers は常に返す姿勢の内れ値、rms も返す姿勢・返す mask の上で測る。
    # 当てはめ直しで合意が仮説より減るなら、合意の多い仮説の姿勢を返す(RANSAC の目的)。
    try:
        R, t, _ = pnp_pose(X[best_inliers], x[best_inliers], K)
        mask = np.linalg.norm(_project(X, K, R, t) - x, axis=1) < thresh
        if int(mask.sum()) < best_count:
            raise ValueError("refit lost consensus")
    except (ValueError, np.linalg.LinAlgError):
        R, t = best_pose
        mask = np.linalg.norm(_project(X, K, R, t) - x, axis=1) < thresh
    err = np.linalg.norm(_project(X[mask], K, R, t) - x[mask], axis=1)
    rms = float(np.sqrt(np.mean(err ** 2)))
    cnt = int(mask.sum())
    info = {"n_inliers": cnt, "inlier_ratio": cnt / n, "iters": iters, "rms": rms}
    return R, t, mask, info
