# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""twoview — 2視点エピポーラ幾何(基礎行列 F・本質行列 E・三角測量・相対姿勢復元)。

pnp3d が単視点(既知 3D → 姿勢)なら、twoview は**2 枚の画像の対応点だけ**から相対姿勢と
シーン構造を復元する(Structure-from-Motion / Visual Odometry の核)。正規化 8 点法で F を解き、
K 既知なら E=K2ᵀF K1 に変換、E を分解して 4 つの (R,t) 候補を得、cheirality(全点 depth>0)で
一意化する。三角測量は DLT。並進 t はスケール不定(単眼の本質的曖昧性)なので単位ベクトルで扱う。

規約: 同次座標 x=(u,v,1)、エピポーラ拘束 x2ᵀ F x1 = 0。P=K[R|t]。cam1 は [I|0] 基準。
GT 検証 = 合成 2 カメラで投影 → F 拘束残差 ~0・R 誤差<1°・t 方向誤差<1°・三角測量再投影<1e-6。

用途: 単眼 SfM/VO、ステレオ較正の確認、多視点再構成の初期化(Physical AI の空間認識)。
"""
import numpy as np

from camera import _shared_camera_centre

#: 有限点にするには精度が足りない DLT の相対条件数しきい値(:func:`triangulate`)。
_TRIANGULATION_REL_TOL = 1e-12


def _to_homog(pts):
    """2D 点 (N,2) → 同次 (N,3)。"""
    p = np.asarray(pts, float)
    return np.hstack([p, np.ones((len(p), 1))])


def _require_pts2d(pts, name):
    """2D 対応点 (N,2) の入口検証(fail-closed)。

    形状の嘘は深部で無関係な例外に化ける(連鎖ファザー wave-5 実測: (N,1) の
    列ベクトルが _normalize_points の重心 c[1] で生 IndexError)。契約は入口で
    ValueError として明示する。"""
    p = np.asarray(pts, float)
    if p.ndim != 2 or p.shape[1] != 2:
        raise ValueError("%s must be (N, 2) image points, got shape %r"
                         % (name, np.shape(pts)))
    if not np.isfinite(p).all():
        raise ValueError("%s has non-finite value(s) (NaN/Inf)" % (name,))
    return p


def _normalize_points(pts):
    """Hartley 正規化: 重心を原点・平均距離 √2 に。→ (正規化点 (N,2), 変換 T (3,3))。"""
    p = np.asarray(pts, float)
    c = p.mean(axis=0)
    mean_dist = np.mean(np.linalg.norm(p - c, axis=1))
    s = np.sqrt(2.0) / (mean_dist + 1e-12)
    T = np.array([[s, 0, -s * c[0]],
                  [0, s, -s * c[1]],
                  [0, 0, 1.0]])
    pn = (T @ _to_homog(p).T).T
    return pn[:, :2], T


def fundamental_8point(pts1, pts2):
    """正規化 8 点法で基礎行列 F を推定(rank-2 強制)。→ F (3,3)。8 点以上必要。

    Raises ValueError: 点が (N,2) でない/非有限/8 点未満/対応数不一致/8 点以上でも
        設計行列の rank が 8 未満(共線・重複・平面退化)。

    手順: 両画像の点を Hartley 正規化(重心を原点、平均距離 √2)→ 9 列の係数行列の最小特異ベクトルを F とする → 特異値の 3 番目を 0 にして rank-2 に強制 → ``T2ᵀ F T1`` で逆正規化 → ``F[2,2]`` で割って正規化(それがほぼ 0 なら Frobenius ノルムで割る)。

    - 対応点は画素座標 (x, y) の (N,2)。規約は ``x2ᵀ F x1 = 0``(x1 が pts1、x2 が pts2)。
    - F はスケール不定(定数倍しても同じ幾何)で符号も一意ではない。
    - 全点を等しく使う最小二乗で、外れ値には無防備。誤対応が混じる対応は本 op の前に除くか、``sampson_distance`` で残差を見て選別してから再フィットする。
    - 平面シーンや純回転では対応点が 1 つのホモグラフィで説明でき F は一意に決まらない。この退化は設計行列の rank 検査で拒否する。
    - 決定論的。後段は ``essential_8point`` / ``recover_pose`` / ``sampson_distance``。
    """
    p1 = _require_pts2d(pts1, "pts1")
    p2 = _require_pts2d(pts2, "pts2")
    if len(p1) < 8 or len(p2) < 8:
        raise ValueError("8-point algorithm requires at least 8 points")
    if len(p1) != len(p2):
        raise ValueError("correspondence point counts do not match")
    n1, T1 = _normalize_points(p1)
    n2, T2 = _normalize_points(p2)
    x1, y1 = n1[:, 0], n1[:, 1]
    x2, y2 = n2[:, 0], n2[:, 1]
    A = np.stack([x2 * x1, x2 * y1, x2,
                  y2 * x1, y2 * y1, y2,
                  x1, y1, np.ones_like(x1)], axis=1)
    _, sA, Vt = np.linalg.svd(A, full_matrices=A.shape[0] < A.shape[1])
    rank_ratio = sA[7] / sA[0] if sA[0] > 0.0 else 0.0
    if not np.isfinite(rank_ratio) or rank_ratio <= 1e-12:
        raise ValueError(
            "degenerate correspondences: eight-point design matrix has "
            "insufficient rank (rank < 8)"
        )
    F = Vt[-1].reshape(3, 3)
    # rank-2 強制(基礎行列の性質: det F = 0)
    U, S, Vt2 = np.linalg.svd(F)
    S[2] = 0.0
    F = U @ np.diag(S) @ Vt2
    # 逆正規化: x2ᵀ (T2ᵀ F_n T1) x1 = 0
    F = T2.T @ F @ T1
    scale = F[2, 2] if abs(F[2, 2]) > 1e-12 else np.linalg.norm(F)
    if not np.isfinite(scale) or abs(scale) <= np.finfo(float).tiny:
        raise ValueError("degenerate correspondences: fundamental matrix has no finite scale")
    return F / scale


def sampson_distance(F, pts1, pts2):
    """エピポーラ拘束の Sampson 距離(1 次幾何誤差、各対応)。→ (N,)。

    Raises ValueError: 点が (N,2) でない/非有限/対応数不一致。

    計算: 同次座標 x1=(u1,v1,1)、x2=(u2,v2,1) で ``(x2ᵀ F x1)² / ((F x1)_0² + (F x1)_1² + (Fᵀ x2)_0² + (Fᵀ x2)_1² + 1e-12)``。

    - **単位は画素の 2 乗**(距離の 2 乗)。画素で閾値を切るなら ``sqrt`` を取るか、閾値側を 2 乗する。
    - F は ``fundamental_8point`` の規約 ``x2ᵀ F x1 = 0``(pts1 → x1、pts2 → x2)。順序を入れ替えるなら F を転置する。
    - 分母に 1e-12 を足しているので F=0 でも例外にはならず 0 を返す(F の検査は行わない)。
    - 返り値は float64 (N,)。決定論的。(N,2) でない・非有限・点数不一致は ``ValueError``。
    - 典型: ``fundamental_8point`` の当てはまり確認、誤対応(大きい値)の選別、``recover_pose`` 前の前処理。
    """
    F = np.asarray(F, float)
    p1 = _require_pts2d(pts1, "pts1")
    p2 = _require_pts2d(pts2, "pts2")
    if len(p1) != len(p2):
        raise ValueError("correspondence point counts do not match")
    x1 = _to_homog(p1)
    x2 = _to_homog(p2)
    Fx1 = (F @ x1.T).T       # (N,3)
    Ftx2 = (F.T @ x2.T).T    # (N,3)
    num = np.sum(x2 * Fx1, axis=1) ** 2
    den = Fx1[:, 0] ** 2 + Fx1[:, 1] ** 2 + Ftx2[:, 0] ** 2 + Ftx2[:, 1] ** 2
    return num / (den + 1e-12)


def essential_from_fundamental(F, K1, K2=None):
    """基礎行列 → 本質行列 E = K2ᵀ F K1(特異値を (1,1,0) に整形)。→ E (3,3)。"""
    F = np.asarray(F, float)
    if F.shape != (3, 3) or not np.isfinite(F).all():
        raise ValueError("F must be a finite 3x3 fundamental matrix")
    s = np.linalg.svd(F, compute_uv=False)
    if s[0] <= 0.0 or s[1] <= 1e-12 * s[0]:
        raise ValueError("degenerate fundamental matrix: rank < 2")
    K1 = np.asarray(K1, float)
    K2 = K1 if K2 is None else np.asarray(K2, float)
    E = K2.T @ F @ K1
    U, _, Vt = np.linalg.svd(E)
    return U @ np.diag([1.0, 1.0, 0.0]) @ Vt


def essential_8point(pts1, pts2, K1, K2=None):
    """対応点 + K から本質行列 E を直接。→ E (3,3)。

    手順: ``fundamental_8point(pts1, pts2)`` で F を推定し、``E = K2ᵀ F K1`` を作ってから SVD で特異値を (1, 1, 0) に置き換える(本質行列の性質。結果の Frobenius ノルムは √2 に固定される)。

    - ``K1`` (3,3) は画像 1 の内部行列、``K2`` を省略すると ``K1`` を両画像に使う(同一カメラの前提)。
    - 対応点は画素座標 (N,2)。検証と例外は ``fundamental_8point`` と同じ(8 点未満・点数不一致・非有限・(N,2) でない入力は ``ValueError``)。
    - E の符号は不定で、(R, t) は 4 候補に分かれる。分解と cheirality による一意化までまとめて行うのが ``recover_pose``。
    - 外れ値に無防備。平面・純回転の退化は共有する 8 点法の rank 検査で拒否する。決定論的。
    """
    F = fundamental_8point(pts1, pts2)
    return essential_from_fundamental(F, K1, K2)


def decompose_essential(E):
    """本質行列 E を 4 つの (R,t) 候補に分解(t は単位ベクトル)。→ [(R,t),...] 長さ 4。"""
    U, _, Vt = np.linalg.svd(np.asarray(E, float))
    if np.linalg.det(U) < 0:
        U = -U
    if np.linalg.det(Vt) < 0:
        Vt = -Vt
    W = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1.0]])
    R1 = U @ W @ Vt
    R2 = U @ W.T @ Vt
    t = U[:, 2]
    return [(R1, t), (R1, -t), (R2, t), (R2, -t)]


def triangulate(pts1, pts2, P1, P2, return_mask=False):
    """DLT 三角測量: 2 視点の対応点 + 射影行列 → 3D 点。→ (N,3)。

    **無限遠・数値的に退化した点は ``NaN`` で返す**(``±inf`` にはしない)。同次座標の
    第 4 成分が 0 = 2 本の視線が平行で、その対応は有限の 3-D 点を決めない。
    DLT の有効特異値による条件数も検査する。以前はそのまま割って ``±inf`` を出していたが、
    それだと下流の cheirality 判定 ``depth > 0`` が **``inf`` を「カメラ前方」として数える**
    (``inf > 0`` は ``True``)。
    :func:`recover_pose` は 4 つの (R, t) 候補のうち前方点が最多のものを選ぶので、
    無限遠点が票を持つと候補選択が静かに歪む。``NaN`` なら比較が ``False`` になり、
    数えられずに済む(2026-09-02、chain_fuzz が到達して発覚)。
    同じカメラなど射影中心が一致する場合も全行が NaN になる。
    Identical cameras or cameras with coincident centres return NaN in every row because depth is undefined.

    ``return_mask=True`` なら ``(points, degenerate_mask)`` を返す。mask の true は
    NaN にした退化対応を示すので、下流の cheirality/RANSAC は票から除外できる。

    Raises ValueError: 点が (N,2) でない/非有限/対応数不一致。

    補足:
    - ``P1``, ``P2`` は (3,4) の射影行列(``K[R|t]``)。対応点はその P と同じ画素座標系の (N,2)。cam1 を基準にするなら ``P1 = K1[I|0]``。
    - 各点ごとに 4×4 の係数行列を SVD する Python ループ(点数に比例)。返り値は float64 (N,3)。
    - 深度の正負(cheirality)は検査しない。前後判定が要るなら結果の z と ``R X + t`` の z を見る(``recover_pose`` が内部で行う)。
    - 解の単位は P の並進 t と同じ。``recover_pose`` 由来の P なら |t|=1 のスケール。
    - 決定論的。(N,2) でない・非有限・点数不一致は ``ValueError``。
    """
    p1 = _require_pts2d(pts1, "pts1")
    p2 = _require_pts2d(pts2, "pts2")
    if len(p1) != len(p2):
        raise ValueError("correspondence point counts do not match")
    P1 = np.asarray(P1, float)
    P2 = np.asarray(P2, float)
    if P1.shape != (3, 4) or P2.shape != (3, 4):
        raise ValueError("P1/P2 must be 3x4 projection matrices")
    if not np.isfinite(P1).all() or not np.isfinite(P2).all():
        raise ValueError("P1/P2 must contain only finite values")
    out = np.full((len(p1), 3), np.nan)
    if len(p1) and _shared_camera_centre(P1, P2):
        return (out, np.ones(len(p1), dtype=bool)) if return_mask else out
    degenerate = np.zeros(len(p1), dtype=bool)
    for i in range(len(p1)):
        x1, y1 = p1[i]
        x2, y2 = p2[i]
        A = np.stack([x1 * P1[2] - P1[0],
                      y1 * P1[2] - P1[1],
                      x2 * P2[2] - P2[0],
                      y2 * P2[2] - P2[1]])
        _, s, Vt = np.linalg.svd(A, full_matrices=True)
        X = Vt[-1]
        w = X[3]
        effective_condition = (s[0] / s[-2]
                               if s[0] > 0.0 and s[-2] > 0.0 else np.inf)
        at_infinity = abs(w) <= _TRIANGULATION_REL_TOL * max(
            np.linalg.norm(X[:3]), np.finfo(float).tiny)
        ill_conditioned = effective_condition >= 1.0 / _TRIANGULATION_REL_TOL
        if (not np.isfinite(X).all() or at_infinity or ill_conditioned):
            degenerate[i] = True
            continue
        point = X[:3] / w
        if np.isfinite(point).all():
            out[i] = point
        else:
            degenerate[i] = True
    return (out, degenerate) if return_mask else out


def _projection_matrices(R, t, K1, K2):
    """cam1=K1[I|0], cam2=K2[R|t] の射影行列。→ (P1, P2)。"""
    P1 = K1 @ np.hstack([np.eye(3), np.zeros((3, 1))])
    P2 = K2 @ np.hstack([R, np.asarray(t, float).reshape(3, 1)])
    return P1, P2


def _cheirality_count(R, t, pts1, pts2, K1, K2):
    """候補 (R,t) で三角測量し、両カメラ前方(depth>0)の点数を数える。→ (count, X)。"""
    P1, P2 = _projection_matrices(R, t, K1, K2)
    X, degenerate = triangulate(pts1, pts2, P1, P2, return_mask=True)
    z1 = X[:, 2]
    z2 = ((R @ X.T).T + np.asarray(t, float))[:, 2]
    valid = (~degenerate) & np.isfinite(X).all(axis=1)
    return int(np.sum(valid & (z1 > 0) & (z2 > 0))), X


def _homography_dlt(pts1, pts2):
    """正規化 DLT でホモグラフィ H (pts1→pts2) を推定。→ H (3,3)。平面退化検出に使う。

    平面シーン/純回転では対応点が単一 H を厳密に満たす。4 点以上必要(通常は 8 点法と同数)。
    """
    p1 = np.asarray(pts1, float)
    p2 = np.asarray(pts2, float)
    n1, T1 = _normalize_points(p1)
    n2, T2 = _normalize_points(p2)
    rows = []
    for (x, y), (u, v) in zip(n1, n2):
        rows.append([0, 0, 0, -x, -y, -1, v * x, v * y, v])
        rows.append([x, y, 1, 0, 0, 0, -u * x, -u * y, -u])
    rows = np.asarray(rows, float)
    _, _, Vt = np.linalg.svd(rows, full_matrices=rows.shape[0] < rows.shape[1])
    H = Vt[-1].reshape(3, 3)
    H = np.linalg.inv(T2) @ H @ T1     # 逆正規化
    denom = H[2, 2] if abs(H[2, 2]) > 1e-12 else (np.linalg.norm(H) + 1e-12)
    return H / denom


def _planar_shape_ratio(pts1, pts2):
    """H の対称転送残差の中央値 / 点の広がり。→ float(小=平面的)。**視差に比例する**。

    2026-11-05 まで ``recover_pose`` の平面判定そのものだった量。基線(視差)に比例するので、
    非平面でも基線が小さいと平面と誤判定した(敵対的検証 G11)。いまは F の残差から雑音の尺度が
    取れない 8 点ちょうどの入力でだけ使う(従来どおりの判定を保つため)。
    """
    p1 = np.asarray(pts1, float)
    p2 = np.asarray(pts2, float)
    try:
        H = _homography_dlt(p1, p2)
        Hi = np.linalg.inv(H)
    except np.linalg.LinAlgError:
        return 0.0   # H が特異=極度の退化。fail-closed で平面扱い
    fwd = (H @ _to_homog(p1).T).T
    fwd = fwd[:, :2] / fwd[:, 2:3]
    bwd = (Hi @ _to_homog(p2).T).T
    bwd = bwd[:, :2] / bwd[:, 2:3]
    resid = np.linalg.norm(fwd - p2, axis=1) + np.linalg.norm(bwd - p1, axis=1)
    scale = (np.mean(np.linalg.norm(p1 - p1.mean(axis=0), axis=1))
             + np.mean(np.linalg.norm(p2 - p2.mean(axis=0), axis=1)))
    return float(np.median(resid) / (scale + 1e-12))


def _planar_degeneracy_ratio(pts1, pts2):
    """平面度 = ホモグラフィの当てはまり / 基礎行列の当てはまり(自由度で補正した RMS の比)。→ float(小=平面的)。

    平面(共平面 3D)/純回転シーンでは 1 つの H が全対応を(雑音の範囲で)満たすため、本質行列分解は
    退化する(F は 2 パラメータ族に縮退)。非平面なら H では説明できない視差が残り、F だけが当たる。
    そこで両方を当てはめ、残差を自由度で割った尺度を比べる(Torr の模型選択と同じ考え方):

    - ``σ_H² = Σ |H p1 − p2|² / (2N − 8)``(正規化 DLT の H、前向き転送誤差 [px²])
    - ``σ_F² = Σ Sampson(F) / (N − 7)``(正規化 8 点法の F、Sampson 距離 [px²])
    - 返り値 ``σ_H / max(σ_F, 1e-9 × 点の広がり)``

    平面・純回転では H も F も雑音だけを残すので比は約 √2(H の転送誤差は 2 次元、Sampson は 1 次元。
    実測 N=60 で 1.2〜1.9、N=20 で 0.6〜3.3)。非平面では視差 / 雑音に比例して大きくなる。雑音が
    ないなら非平面は基線 0.2 % でも 1e5 超、平面は 1e-6 程度で、**基線(視差)の大きさに依らず**
    分かれる。視差が雑音と同程度しかないときは平面と区別できず(比 1.5〜3)、そのとき 8 点法の
    並進方向も 10〜160° 狂うことを実測で確認した(拒否するのが正しい側)。

    三角測量後の構造ではなく **入力対応点** で判定するのは、退化時に復元姿勢が誤るため三角測量済み
    構造が平面性を保たない(スケール不変な共分散比でも seed により 0.003〜0.44 と散らばり分離不能)
    ことを実測で確認したため。8 点ちょうどでは F が全点を通り σ_F が測れないので ``nan`` を返す
    (``recover_pose`` は 8 点では :func:`_planar_shape_ratio` で判定する)。

    ★2026-11-05(敵対的検証 G11): 以前は H 残差の中央値を点の広がりで割った量(いまの
    :func:`_planar_shape_ratio`)で、これは視差に比例するため、非平面でも基線 0.05 で拒否していた
    (同じデータを ``camera.recover_pose`` は誤差 5e-16 で解く)。
    """
    p1 = np.asarray(pts1, float)
    p2 = np.asarray(pts2, float)
    n = len(p1)
    if n < 9:
        return float("nan")
    try:
        H = _homography_dlt(p1, p2)
    except np.linalg.LinAlgError:
        return 0.0   # H が特異=極度の退化。fail-closed で平面扱い
    with np.errstate(divide="ignore", invalid="ignore"):
        fwd = (H @ _to_homog(p1).T).T
        fwd = fwd[:, :2] / fwd[:, 2:3]
    if not np.isfinite(fwd).all():
        return 0.0   # 点が無限遠へ飛ぶ H は退化。fail-closed で平面扱い
    sigma_h = np.sqrt(np.sum((fwd - p2) ** 2) / (2 * n - 8))
    try:
        F = fundamental_8point(p1, p2)
    except ValueError:
        # A rank-deficient eight-point design is itself proof of this
        # degeneracy; let recover_pose turn the zero ratio into its explicit
        # fail-closed ValueError rather than selecting an arbitrary F.
        return 0.0
    F = F / np.linalg.norm(F)
    sigma_f = np.sqrt(np.sum(sampson_distance(F, p1, p2)) / (n - 7))
    spread = (np.mean(np.linalg.norm(p1 - p1.mean(axis=0), axis=1))
              + np.mean(np.linalg.norm(p2 - p2.mean(axis=0), axis=1)))
    return float(sigma_h / max(sigma_f, 1e-9 * spread, np.finfo(float).tiny))


def recover_pose(pts1, pts2, K1, K2=None, planar_tol=3.0):
    """対応点 + K から相対姿勢 (R,t) と 3D 構造を復元(cheirality で一意化)。→ (R, t_unit, points3d)。

    t はスケール不定なので単位ベクトル。points3d は cam1 座標系(|t|=1 に対応するスケール)。

    fail-closed: 平面(共平面 3D)/純回転シーンは本質行列分解の**退化配置**で、Sampson 残差 ~0 の
    まま並進方向を誤って返す(見かけは完璧)。そうした入力は姿勢を復元できないため ValueError で
    明示拒否する(ホモグラフィ分解を使うこと)。`planar_tol` は視差・尺度に依らない平面度しきい値
    (`_planar_degeneracy_ratio` = H と F の当てはまりの比がこれ未満なら退化と判定。既定 3.0)。

    手順:
    - 入口検査(8 点以上、点数一致、(N,2) かつ有限)。
    - 平面度: 正規化 DLT のホモグラフィ H と正規化 8 点法の F を両方当て、自由度で割った残差の尺度の比 ``σ_H / σ_F`` を出す(:func:`_planar_degeneracy_ratio`)。これが ``planar_tol``(既定 3.0)未満なら ``ValueError``。平面・純回転は約 √2、非平面は視差 / 雑音に比例して大きい。H が特異なら比 0 として同じく拒否。8 点ちょうどは F の残差から雑音が測れないので、従来の判定(H 残差の中央値 / 点の広がり < 1e-2、視差に比例)を使う。
    - ★2026-11-05(敵対的検証 G11): 以前の比(H 残差 / 点の広がり、既定 1e-2)は視差に比例し、非平面でも基線が小さいと拒否していた(``camera.recover_pose`` は同じデータを解く)。逆に雑音が大きいと平面でも通していた(σ = 2 px で比 1e-2 超)。どちらも新しい比で直る。
    - ``essential_8point`` → 4 候補 ``(R, ±t)`` へ分解 → 各候補で ``triangulate`` し、両カメラで深度 > 0 の点数が最大の候補を採る(同数なら先の候補)。

    返り値: ``R`` (3,3)、``t`` (3,) 単位ベクトル、``points3d`` (N,3)。規約は cam1 = K1[I|0]、cam2 = K2[R|t] で ``X2 = R X1 + t``。``points3d`` は cam1 座標系で |t|=1 のスケール。視線が平行な対応は NaN 行になる。

    - ``K2`` 省略時は ``K1`` を両画像に使う。
    - 外れ値に無防備(RANSAC は行わない)。前段で誤対応を除く。
    - 決定論的。GT 検証は ``pose_error``、残差は ``sampson_distance``。
    """
    K1 = np.asarray(K1, float)
    K2 = K1 if K2 is None else np.asarray(K2, float)
    p1 = _require_pts2d(pts1, "pts1")
    p2 = _require_pts2d(pts2, "pts2")
    if len(p1) < 8 or len(p2) < 8:
        raise ValueError("8-point algorithm requires at least 8 points")
    if len(p1) != len(p2):
        raise ValueError("correspondence point counts do not match")
    if len(p1) == 8:
        ratio, tol = _planar_shape_ratio(p1, p2), 1e-2
    else:
        ratio, tol = _planar_degeneracy_ratio(p1, p2), float(planar_tol)
    if not ratio >= tol:
        raise ValueError(
            "planar (coplanar 3D) / pure-rotation scenes degenerate the essential-matrix "
            f"decomposition, so recover_pose cannot recover relative pose "
            f"(planarity ratio={ratio:.2e} < tol={tol:g}; the homography explains the "
            "correspondences about as well as the fundamental matrix, i.e. the parallax is not "
            "distinguishable from the noise). "
            "Use homography decomposition (H = K2^-1 * (image homography) * K1) for this layout instead."
        )
    E = essential_8point(pts1, pts2, K1, K2)
    best = None
    for R, t in decompose_essential(E):
        cnt, X = _cheirality_count(R, t, pts1, pts2, K1, K2)
        if best is None or cnt > best[0]:
            best = (cnt, R, t, X)
    if best is None or best[0] == 0:
        raise ValueError(
            "degenerate correspondences: no triangulated point is in front "
            "of both cameras"
        )
    _, R, t, X = best
    return R, t, X
