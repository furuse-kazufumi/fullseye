"""残 genuine 最終: 自己校正・MLP/SVM 分類・Sojka コーナー・凸包表面積
(HALCON 複数 chapter genuine, numpy).

いずれも本物のアルゴリズムで実装。学習型(MLP/SVM)は小規模 numpy 実装。
"""
from __future__ import annotations

import warnings

import numpy as np
from backend_safe import FullseyeFallbackWarning, _clipping_details, _warn_clipping


def _img(a):
    return np.asarray(a, dtype=np.float64)


def _check_limit(value, name, op):
    if value is None:
        return None
    try:
        n = int(value)
        negative = value < 0
    except (TypeError, ValueError, OverflowError):
        raise ValueError("%s: %s must be non-negative (int() conversion is used), got %r" %
                         (op, name, value)) from None
    if negative or n < 0:
        raise ValueError("%s: %s must be non-negative (int() conversion is used), got %r" %
                         (op, name, value))
    return n


# ── 自己校正 ─────────────────────────────────────────────────────────────────── #
def radial_distortion_self_calibration(line_points, cx, cy, kappa_range=(-1e-4, 1e-4)):
    """本来直線であるべき点列の残差を最小化して半径歪み kappa を推定(plumb-line 法)
    (radial_distortion_self_calibration)。line_points: 直線ごとの (N,2) 点列リスト。"""
    def undistort(pts, k):
        y = pts[:, 0] - cy; x = pts[:, 1] - cx
        r2 = x * x + y * y
        f = 1 + k * r2
        return np.column_stack([cy + y * f, cx + x * f])

    def straightness_cost(k):
        cost = 0.0
        for pts in line_points:
            u = undistort(np.asarray(pts, float), k)
            c = u.mean(0); d = u - c
            _, s, _ = np.linalg.svd(d, full_matrices=False)
            cost += s[1] ** 2                                   # 2 番目の特異値=直線からの広がり
        return cost
    ks = np.linspace(kappa_range[0], kappa_range[1], 401)
    costs = [straightness_cost(k) for k in ks]
    return {"kappa": float(ks[int(np.argmin(costs))]), "cost": float(min(costs))}


def radiometric_self_calibration(images, exposures, *, on_error=None):
    """異なる露光の画像群からカメラ応答関数(逆応答 LUT)を推定
    (radiometric_self_calibration)。Debevec 風の相互性拘束の簡易版。

    [0, 1] 外の画素は警告の上でクリップする。 / Materially out-of-range
    pixels warn before clipping to [0, 1].
    露光がゼロの画像があると、厳格モードでは ValueError、通常は知らせと従来の応答を返す。
    A zero exposure raises ValueError in strict mode or returns the legacy response with a notice.
    ``on_error`` は apply と同じ設定に従う / ``on_error`` follows the same policy as apply.
    """
    levels, clipped = [], []
    L = 256
    for i, im in enumerate(images):
        x = _img(im)
        # Exposure bins stay fixed across iterations / 再反復でも露光ごとの階級は同じ。
        if x.size:
            lo, hi = x.min(), x.max()
            if 0 <= lo and hi <= 1:
                levels.append((x * (L - 1)).astype(int))
                continue
            if lo < 0 or hi > 1:
                clipped.append((f"image {i}", _clipping_details(x, (lo, hi))))
        levels.append(np.clip((np.clip(x, 0, 1) * (L - 1)).astype(int), 0, L - 1))
    exp = np.asarray(exposures, float)
    zero_exposure = exp.ndim > 0 and np.any(exp[:len(levels)] == 0)
    if zero_exposure or on_error is not None:
        from api import _policy

        on_error = _policy(on_error)
    if zero_exposure:
        reason = "radiometric_self_calibration: zero exposure leaves the response undefined"
        if on_error == "raise":
            raise ValueError(reason)
        with np.errstate(divide="ignore", invalid="ignore"):
            result = _radiometric_response(levels, exp, L)
        warnings.warn(f"{reason}. Returned the legacy response. Use images with positive exposures.",
                      FullseyeFallbackWarning, stacklevel=2)
        return result
    if clipped:
        _warn_clipping("radiometric_self_calibration", "Scale all exposures to [0, 1] with a common intensity scale.", clipped)
    return _radiometric_response(levels, exp, L)


def _radiometric_response(levels, exp, L):
    """階級から応答を推定する / Estimate the response from the intensity bins."""
    # 各露光比での輝度対応から単調な応答 g を最小二乗推定(256 レベル)
    g = np.linspace(0, 1, L)                                    # 初期=線形
    for _ in range(20):
        # 参照露光 0 に対する期待輝度
        E = np.zeros(levels[0].shape, dtype=float)
        for lev, e in zip(levels, exp):
            E += g[lev] / e
        E /= len(levels)
        # g 更新: level ごとに観測輝度の平均へ
        acc = np.zeros(L); cnt = np.zeros(L)
        for lev, e in zip(levels, exp):
            lev = lev.ravel()
            np.add.at(acc, lev, (E * e).ravel())
            np.add.at(cnt, lev, 1)
        newg = np.where(cnt > 0, acc / np.maximum(cnt, 1), g)
        newg = np.maximum.accumulate(newg)                     # 単調性強制
        if np.abs(newg - g).max() < 1e-6:
            g = newg; break
        g = newg
    return {"response": g / (g.max() + 1e-12)}


def _sym_basis():
    """対称 3x3 の 6 基底行列(パラメータ w=[w11,w12,w13,w22,w23,w33] に対応)。"""
    B = []
    for (i, j) in [(0, 0), (0, 1), (0, 2), (1, 1), (1, 2), (2, 2)]:
        M = np.zeros((3, 3)); M[i, j] = 1; M[j, i] = 1
        B.append(M)
    return B


def stationary_camera_self_calibration(homographies):
    """回転のみの無限遠ホモグラフィ H = K R K^-1 から内部行列 K を推定
    (stationary_camera_self_calibration)。DIAC ω*=KK^T は H ω* H^T = ω* を満たす拘束を解く。"""
    basis = _sym_basis()
    upper = [(0, 0), (0, 1), (0, 2), (1, 1), (1, 2), (2, 2)]
    A = []
    for H in homographies:
        H = np.asarray(H, float)
        for (i, j) in upper:                                   # 各 H から 6 個の線形拘束
            row = [((H @ B @ H.T) - B)[i, j] for B in basis]
            A.append(row)
    A = np.asarray(A)
    _, _, Vt = np.linalg.svd(A, full_matrices=A.shape[0] < A.shape[1])
    w = Vt[-1]
    Ws = np.array([[w[0], w[1], w[2]], [w[1], w[3], w[4]], [w[2], w[4], w[5]]])
    if Ws[2, 2] < 0:
        Ws = -Ws
    Ws = Ws / Ws[2, 2]                                          # ω* = KK^T (最終要素 1 に正規化)
    try:
        K = np.linalg.cholesky(Ws)                             # 下三角 = K(上三角形式へ)
        # cholesky は下三角 L で Ws=L L^T。K は上三角なので RQ 的に整える
        K = K / K[2, 2]
    except np.linalg.LinAlgError:
        K = np.eye(3)
    # KK^T の Cholesky(下三角)から上三角 K を得るには転置反転が必要 → 直接パラメータ抽出
    cx = Ws[0, 2]; cy = Ws[1, 2]
    fx2 = Ws[0, 0] - cx ** 2; fy2 = Ws[1, 1] - cy ** 2
    fx = float(np.sqrt(fx2)) if fx2 > 0 else float("nan")
    fy = float(np.sqrt(fy2)) if fy2 > 0 else float("nan")
    Kmat = np.array([[fx, 0, cx], [0, fy, cy], [0, 0, 1.0]])
    return {"fx": fx, "fy": fy, "cx": float(cx), "cy": float(cy), "K": Kmat}


# ── MLP / SVM 分類(小規模 genuine 学習)──────────────────────────────────────── #
def _standardise_fit(X):
    """特徴ごとの平均と標準偏差(定数の列は 1 にして割り算を守る)。

    2026-10-02: 学習も分類も生の特徴をそのまま使っていたため、特徴の大きさが ~4 を超えると
    MLP の tanh が飽和して 3 クラスで正答率 0.69、SVM は 0.04 や 400 の尺度で 0.33〜0.75 に落ちた
    (HALCON の train_class_mlp にも前処理 'normalization' がある)。モデルに mu/sd を持たせ、
    分類側でも同じ変換をかける。mu/sd を持たない古いモデルはそのまま通す。
    """
    mu = X.mean(0)
    sd = X.std(0)
    sd = np.where(sd > 0, sd, 1.0)
    return mu, sd


def _standardise_apply(X, model):
    if "mu" in model:
        return (X - model["mu"]) / model["sd"]
    return X


def _train_mlp(X, y, hidden=8, epochs=300, lr=0.5, seed=0):
    rng = np.random.default_rng(seed)
    classes = np.unique(y); K = len(classes)
    Y = np.eye(K)[np.searchsorted(classes, y)]
    D = X.shape[1]
    W1 = rng.normal(0, 0.5, (D, hidden)); b1 = np.zeros(hidden)
    W2 = rng.normal(0, 0.5, (hidden, K)); b2 = np.zeros(K)
    losses = np.empty(epochs)
    rows = np.arange(len(X)); cols = np.searchsorted(classes, y)
    for it in range(epochs):
        h = np.tanh(X @ W1 + b1)
        o = h @ W2 + b2
        p = np.exp(o - o.max(1, keepdims=True)); p /= p.sum(1, keepdims=True)
        losses[it] = -np.mean(np.log(np.maximum(p[rows, cols], 1e-300)))   # loss before this step (R087 item 07)
        dO = (p - Y) / len(X)
        dW2 = h.T @ dO; db2 = dO.sum(0)
        dh = (dO @ W2.T) * (1 - h ** 2)
        dW1 = X.T @ dh; db1 = dh.sum(0)
        W1 -= lr * dW1; b1 -= lr * db1; W2 -= lr * dW2; b2 -= lr * db2
    out = {"W1": W1, "b1": b1, "W2": W2, "b2": b2, "classes": classes}
    if epochs >= 10:
        # R087 item 07: say whether the loss had settled. Plain gradient steps fall slowly, and at the default 300 the
        # network is often still learning (test accuracy 77 % where the same net reaches 84 % after 10000 steps).
        k = epochs // 10
        # as a share of the loss of a guess, ln(classes): on classes that can be told apart the loss itself goes to 0 like
        # 1 / steps, so a share of the last loss would never settle (39 of 40 runs on four public tables warned)
        drop = float((losses[-k] - losses[-1]) / np.log(max(len(classes), 2)))
        out["loss"] = float(losses[-1])
        out["loss_drop_last_tenth"] = drop
        out["settled"] = bool(drop < _MLP_SETTLED)
    return out


#: The training loss counts as settled when, over the last tenth of the steps, it fell by less than this share of ln(classes).
_MLP_SETTLED = 0.005


def classify_image_class_mlp(feature_images, model):
    """学習済み MLP で多チャネル特徴画像を画素分類(classify_image_class_mlp)。"""
    F = feature_images
    if isinstance(F, (list, tuple)):
        F = np.stack([_img(f) for f in F], axis=-1)
    F = _img(F); H, W, D = F.shape
    X = _standardise_apply(F.reshape(-1, D), model)
    h = np.tanh(X @ model["W1"] + model["b1"])
    o = h @ model["W2"] + model["b2"]
    return model["classes"][o.argmax(1)].reshape(H, W)


def _class_rows(features, labels, op):
    """学習の入口の検査: 空・行数違い・非有限は ValueError。(N, D) の float を返す。"""
    if len(features) == 0:
        raise ValueError("%s: features are empty — pass at least one row" % op)
    X = np.asarray(features, float).reshape(len(features), -1)
    if np.asarray(labels).ravel().size != X.shape[0] or not np.isfinite(X).all():
        raise ValueError("%s: features must be finite with one label per row" % op)
    return X


def train_class_mlp(features, labels, hidden=8, epochs=300):
    """MLP 分類器を学習(train_class_mlp)。

    ``features`` は (N, D)、``labels`` は (N,)。特徴は学習データの平均・標準偏差で標準化し、
    その値をモデル(``mu`` / ``sd``)に残す —— ``classify_image_class_mlp`` が同じ変換をかける。
    戻り値は ``classify_image_class_mlp`` にそのまま渡せる dict。
    空の入力(``features`` が 0 要素)は ValueError。

    学習は素の勾配降下で ``epochs`` 回(既定 300)。**回数が足りずに学習が終わっていないことがある**
    (R087 の 11 件の 07): 10 クラス・32 特徴・4000 行の作り物で、300 回の損失 0.58・正解率 77 %、
    10000 回で 0.35・84 %。戻り値の ``loss``(最後の損失)、``loss_drop_last_tenth``(最後の 1 割の回で
    損失が下がった量を、当てずっぽうの損失 ln(クラス数) で割った値)、``settled``(それが 0.5 % 未満なら True)で確かめられ、``settled`` が False の
    ときは RuntimeWarning で ``epochs`` を増やすよう知らせる(``epochs`` が 10 未満なら確かめない)。
    """
    X = _class_rows(features, labels, "train_class_mlp")
    mu, sd = _standardise_fit(X)
    model = _train_mlp((X - mu) / sd, np.asarray(labels).ravel(), hidden, epochs)
    model["mu"], model["sd"] = mu, sd
    if model.get("settled") is False:
        warnings.warn("train_class_mlp: the training loss still fell by %.1f %% of the loss of a guess over the last %d of %d steps, so the "
                      "network has not finished learning; pass a larger epochs (the loss is %.4g)"
                      % (100.0 * model["loss_drop_last_tenth"], epochs // 10, epochs, model["loss"]),
                      RuntimeWarning, stacklevel=2)
    return model


def train_class_svm(features, labels, C=1.0, epochs=300, lr=0.01):
    """線形 SVM(hinge 損失, one-vs-rest)を学習(train_class_svm)。

    特徴は標準化してから学習し、``mu`` / ``sd`` をモデルに残す(``classify_image_class_svm`` が使う)。
    one-vs-rest の線形分離なので、一直線に並んだ 3 クラスの真ん中のような配置は苦手(既知の限界)。
    空の入力(``features`` が 0 要素)は ValueError。
    """
    X = _class_rows(features, labels, "train_class_svm")
    mu, sd = _standardise_fit(X)
    X = (X - mu) / sd
    y = np.asarray(labels).ravel(); classes = np.unique(y)
    D = X.shape[1]; Ws = []
    for c in classes:
        t = np.where(y == c, 1.0, -1.0)
        w = np.zeros(D); b = 0.0
        for _ in range(epochs):
            margin = t * (X @ w + b)
            mask = margin < 1
            dw = w - C * (X[mask] * t[mask, None]).sum(0)
            db = -C * t[mask].sum()
            w -= lr * dw; b -= lr * db
        Ws.append((w, b))
    return {"weights": Ws, "classes": classes, "mu": mu, "sd": sd}


def classify_image_class_svm(feature_images, model):
    """学習済み線形 SVM で多チャネル特徴画像を画素分類(classify_image_class_svm)。"""
    F = feature_images
    if isinstance(F, (list, tuple)):
        F = np.stack([_img(f) for f in F], axis=-1)
    F = _img(F); H, W, D = F.shape
    X = _standardise_apply(F.reshape(-1, D), model)
    scores = np.column_stack([X @ w + b for w, b in model["weights"]])
    return model["classes"][scores.argmax(1)].reshape(H, W)


# ── Sojka サブピクセルコーナー ──────────────────────────────────────────────── #
def points_sojka(image, sigma=1.0, thresh_rel=0.01, max_points=500):
    """Sojka の勾配共分散に基づくコーナー応答でサブピクセルコーナーを抽出
    (points_sojka)。構造テンソルの最小固有値をコーナー強度とする。"""
    max_points = _check_limit(max_points, "max_points", "points_sojka")
    from scipy.ndimage import gaussian_filter, maximum_filter
    im = _img(image)
    gy, gx = np.gradient(gaussian_filter(im, sigma))
    Axx = gaussian_filter(gx * gx, sigma); Ayy = gaussian_filter(gy * gy, sigma)
    Axy = gaussian_filter(gx * gy, sigma)
    tmp = np.sqrt((Axx - Ayy) ** 2 + 4 * Axy ** 2)
    lam_min = 0.5 * (Axx + Ayy - tmp)                          # 最小固有値=コーナー強度
    mx = maximum_filter(lam_min, 3)
    peaks = (lam_min == mx) & (lam_min > thresh_rel * lam_min.max())
    ys, xs = np.where(peaks)
    if len(ys) == 0:
        return np.zeros((0, 2))
    order = np.argsort(lam_min[ys, xs])[::-1][:max_points]
    # サブピクセル: 局所 2 次当てはめ
    out = []
    for y, x in zip(ys[order], xs[order]):
        if 0 < y < im.shape[0] - 1 and 0 < x < im.shape[1] - 1:
            dy = 0.5 * (lam_min[y + 1, x] - lam_min[y - 1, x]) / \
                (lam_min[y + 1, x] - 2 * lam_min[y, x] + lam_min[y - 1, x] - 1e-12)
            dx = 0.5 * (lam_min[y, x + 1] - lam_min[y, x - 1]) / \
                (lam_min[y, x + 1] - 2 * lam_min[y, x] + lam_min[y, x - 1] - 1e-12)
            out.append([y - np.clip(dy, -0.5, 0.5), x - np.clip(dx, -0.5, 0.5)])
        else:
            out.append([y, x])
    return np.asarray(out)


# ── 凸包表面積(3D Object Model)────────────────────────────────────────────── #
def area_object_model_3d(points):
    """面を持つ物は三角形の面積の和、点群は表面積の推定を返す(area_object_model_3d)。

    中身と決まりは ``objmodel3d.area_object_model_3d`` と同じ(平らな点群は片面の面積。1.3.4 までは 0)。
    閉じた薄い物は、厚さが差し渡しの約 1e-6 倍以下になると 1 枚の面とみなされ、答えが表裏の和から片面へ半分になる。
    そのような物は面のある入力で渡すこと。"""
    from objmodel3d import area_object_model_3d as area
    return area(points)
