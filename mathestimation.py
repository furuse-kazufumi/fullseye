# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""mathestimation — 推定と統計の古典(割当・分布の距離・仮説検定・Cramér–Rao 下界・Kalman 平滑化・行列の指数と対数)。

2026-10-03 の棚卸しで、どの層にも op として無かった有名な道具(numpy + scipy だけ):

* **割当問題(Hungarian 法)** —— 追跡で「前のコマのどの点が今のどの点か」を、総コスト最小で 1 対 1 に結ぶ。
* **分布の距離**(KL・Jensen–Shannon・Bhattacharyya・Hellinger・χ²)—— ヒストグラムどうしを比べる物差し。
* **仮説検定**(対応のある t / Welch の t / Kolmogorov–Smirnov / χ² 適合度)—— 「その差は偶然で出る大きさか」。
* **Cramér–Rao 下界** —— 雑音のある計測で、**どんな不偏推定でもこれより精度は上がらない**という分散の下限。
  サブピクセル位置決めや校正の「これ以上は無理」の根拠。
* **Kalman フィルタと RTS 平滑化** —— 線形ガウスの状態空間モデルで、時系列から状態を逐次に推定する。
  平滑化の結果は、全データを一度に使う最小二乗と**厳密に同じ**になる(門。P0 が極端に大きくない時)。
* **行列の指数と対数、SE(3)** —— 回転と剛体運動を「速度ベクトル」と行き来する(姿勢の補間・平均・誤差の表し方)。

門は ``tests/test_mathestimation.py``(閉じた式・定理・第 2 実装)。
"""
from __future__ import annotations

import itertools
import math
import warnings

import numpy as np
from lazy_scipy import linalg
from lazy_optional import lazy_module

optimize = lazy_module("scipy.optimize")
stats = lazy_module("scipy.stats")
from backend_safe import require_positive_finite

from jacobian_stats import scaled_jacobian_covariance

__all__ = [
    "assign_hungarian",
    "hist_distance",
    "stat_ttest_paired", "stat_ttest_welch", "stat_ks_test", "stat_chi2_gof",
    "crlb_gaussian",
    "kalman_smooth",
    "mat_expm", "mat_logm", "se3_exp", "se3_log",
]


# ---------------------------------------------------------------------------- #
# 割当
# ---------------------------------------------------------------------------- #
def assign_hungarian(cost, *, maximize: bool = False) -> dict:
    """コスト行列 (n, m) の割当問題を解く(Kuhn 1955 / Munkres 1957 の Hungarian 法、scipy の実装)。

    行と列を 1 対 1 に結び、選んだコストの総和を最小(``maximize=True`` で最大)にする。n != m なら短い側が全部結ばれる。
    返り値 ``{"rows", "cols", "total", "pairs"}``。門: 小さな行列で全順列の総当たりと一致する。
    """
    C = np.asarray(cost, dtype=np.float64)
    if C.ndim != 2 or C.size == 0:
        raise ValueError("assign_hungarian: コストは空でない 2-D 行列")
    if not np.all(np.isfinite(C)):
        raise ValueError("assign_hungarian: コストに NaN/inf がある(禁止の組は大きな有限値で表す)")
    r, c = optimize.linear_sum_assignment(C, maximize=bool(maximize))
    return {"rows": r, "cols": c, "total": float(C[r, c].sum()), "pairs": np.stack([r, c], axis=1)}


def _assign_bruteforce(C, maximize=False):
    """門のための総当たり(n <= 8)。"""
    n, m = C.shape
    best = None
    if n <= m:
        for perm in itertools.permutations(range(m), n):
            v = sum(C[i, perm[i]] for i in range(n))
            if best is None or (v > best if maximize else v < best):
                best = v
    else:
        best = _assign_bruteforce(C.T, maximize)
    return float(best)


# ---------------------------------------------------------------------------- #
# 分布の距離
# ---------------------------------------------------------------------------- #
def hist_distance(p, q, metric: str = "kl", *, eps: float = 1e-12) -> float:
    """2 つのヒストグラム(非負、和で正規化する)の距離・発散。

    * ``"kl"`` —— Kullback–Leibler D(p‖q) = Σ p log(p/q)(非対称。q が 0 で p が正だと無限大 → eps で床)。
    * ``"js"`` —— Jensen–Shannon(対称、0..log 2、平方根は距離の公理を満たす)。
    * ``"bhattacharyya"`` —— −log Σ √(pq)。 ``"hellinger"`` —— √(1 − Σ √(pq))(0..1)。
    * ``"chi2"`` —— ½ Σ (p−q)²/(p+q)。
    門: 正規分布どうしの KL の閉じた式 / KL ≥ 0 で等号は同一分布 / MI = KL(p_xy ‖ p_x p_y)。
    """
    p = np.asarray(p, dtype=np.float64).ravel()
    q = np.asarray(q, dtype=np.float64).ravel()
    if p.shape != q.shape or p.size == 0:
        raise ValueError("hist_distance: p と q は同じ長さ(1 以上)")
    if np.any(p < 0) or np.any(q < 0) or not (np.all(np.isfinite(p)) and np.all(np.isfinite(q))):
        raise ValueError("hist_distance: ヒストグラムは有限な非負")
    e = require_positive_finite(eps, "eps", "hist_distance")
    sp, sq = p.sum(), q.sum()
    if sp <= 0 or sq <= 0:
        raise ValueError("hist_distance: 和が 0 のヒストグラムは比べられない")
    p, q = p / sp, q / sq
    if metric == "kl":
        # ★床(eps)は q が**ちょうど 0** の所だけに掛ける。最初は q 全体を np.maximum(q, eps) で床上げしていて、
        #   1e-49 のような小さな q が 1e-12 に持ち上がり p より大きくなって、KL(p‖p) が −3e-10(負!)になった
        #   (KL ≥ 0 の門で 2026-10-03 に捕まえた)。
        m = p > 0
        qm = np.where(q[m] > 0, q[m], e)
        # KL ≥ 0 は定理。床を直したあとに残る負は丸め(~1e-16)だけなので 0 で切る。
        return float(max(0.0, np.sum(p[m] * (np.log(p[m]) - np.log(qm)))))
    if metric == "js":
        mm = 0.5 * (p + q)
        return 0.5 * hist_distance(p, mm, "kl") + 0.5 * hist_distance(q, mm, "kl")
    bc = float(np.sum(np.sqrt(p * q)))
    if metric == "bhattacharyya":
        return float(-math.log(max(bc, e)))
    if metric == "hellinger":
        return float(math.sqrt(max(0.0, 1.0 - bc)))
    if metric == "chi2":
        s = p + q
        m = s > 0
        return float(0.5 * np.sum((p[m] - q[m]) ** 2 / s[m]))
    raise ValueError("hist_distance: metric は kl / js / bhattacharyya / hellinger / chi2(得たのは %r)" % (metric,))


# ---------------------------------------------------------------------------- #
# 仮説検定
# ---------------------------------------------------------------------------- #
def _sample(x, name, n_min=2):
    a = np.asarray(x, dtype=np.float64).ravel()
    if a.size < n_min or not np.all(np.isfinite(a)):
        raise ValueError("%s: 有限な標本が %d 個以上要る" % (name, n_min))
    return a


def stat_ttest_paired(x, y) -> dict:
    """対応のある t 検定: 同じ対象を 2 回測った差 d = x − y の平均が 0 か。

    t = mean(d) / (sd(d)/√n)、自由度 n−1、両側の p 値。返り値 ``{"t", "df", "p", "mean_diff"}``。
    """
    x, y = _sample(x, "stat_ttest_paired"), _sample(y, "stat_ttest_paired")
    if x.shape != y.shape:
        raise ValueError("stat_ttest_paired: 対応のある標本は同じ長さ")
    d = x - y
    n = d.size
    sd = float(np.std(d, ddof=1))
    if sd == 0:
        raise ValueError("stat_ttest_paired: 差がすべて同じ(分散 0)で t が定義されない")
    t = float(d.mean() / (sd / math.sqrt(n)))
    return {"t": t, "df": n - 1, "p": float(2 * stats.t.sf(abs(t), n - 1)), "mean_diff": float(d.mean())}


def stat_ttest_welch(x, y) -> dict:
    """Welch の t 検定: 分散が等しいと仮定しない 2 群の平均の差(自由度は Welch–Satterthwaite)。"""
    x, y = _sample(x, "stat_ttest_welch"), _sample(y, "stat_ttest_welch")
    vx, vy = np.var(x, ddof=1) / x.size, np.var(y, ddof=1) / y.size
    if vx + vy == 0:
        raise ValueError("stat_ttest_welch: 両群とも分散 0")
    t = float((x.mean() - y.mean()) / math.sqrt(vx + vy))
    df = float((vx + vy) ** 2 / (vx ** 2 / (x.size - 1) + vy ** 2 / (y.size - 1)))
    return {"t": t, "df": df, "p": float(2 * stats.t.sf(abs(t), df)), "mean_diff": float(x.mean() - y.mean())}


def stat_ks_test(x, y=None, *, dist: str = "norm") -> dict:
    """Kolmogorov–Smirnov 検定。``y`` を与えれば 2 標本(同じ分布から来たか)、無ければ標準正規分布との適合。

    D = 経験分布関数どうしの最大の差。p 値は scipy(厳密/漸近を自動で選ぶ)。
    """
    x = _sample(x, "stat_ks_test")
    if y is None:
        if dist != "norm":
            raise ValueError("stat_ks_test: 1 標本の比較先は 'norm'(標準正規)だけ")
        r = stats.kstest(x, "norm")
    else:
        r = stats.ks_2samp(x, _sample(y, "stat_ks_test"))
    return {"D": float(r.statistic), "p": float(r.pvalue)}


def stat_chi2_gof(observed, expected=None) -> dict:
    """χ² 適合度検定: 度数 ``observed`` が期待度数(既定は一様)に合うか。自由度 = 区分数 − 1。

    期待度数が 5 未満の区分があると近似が悪い(``low_expected`` に数を返す)。
    """
    o = _sample(observed, "stat_chi2_gof")
    if np.any(o < 0):
        raise ValueError("stat_chi2_gof: 度数は非負")
    e = np.full_like(o, o.sum() / o.size) if expected is None else _sample(expected, "stat_chi2_gof")
    if e.shape != o.shape or np.any(e <= 0):
        raise ValueError("stat_chi2_gof: 期待度数は同じ長さで正")
    e = e * (o.sum() / e.sum())
    chi2 = float(np.sum((o - e) ** 2 / e))
    df = o.size - 1
    return {"chi2": chi2, "df": df, "p": float(stats.chi2.sf(chi2, df)), "low_expected": int(np.sum(e < 5))}


# ---------------------------------------------------------------------------- #
# Cramér–Rao 下界
# ---------------------------------------------------------------------------- #
_MODELS = {
    # 名前 → f(x, θ)(θ は配列)。計測でよく当てはめる形。
    "constant": lambda x, th: np.full_like(x, th[0], dtype=np.float64),
    "line": lambda x, th: th[0] + th[1] * x,
    "gaussian_peak": lambda x, th: th[0] * np.exp(-0.5 * ((x - th[1]) / th[2]) ** 2),
    "exp_decay": lambda x, th: th[0] * np.exp(-th[1] * x),
    "sinusoid": lambda x, th: th[0] * np.sin(2 * math.pi * th[1] * x + th[2]),
}


def _step_scale(model: str, k: int, x, th) -> float:
    """θ_k がどれだけ動くとモデルの形が変わるか(中心差分の幅の物差し、x と同じ単位で動く)。

    線形なパラメータはどの幅でも差分が厳密なので inf(従来の幅のまま)。
    """
    if model == "gaussian_peak" and k in (1, 2):
        s = abs(float(th[2]))                          # 位置 μ と幅 s はどちらも幅 s が物差し
        return s if s > 0 else math.inf
    if (model, k) in (("exp_decay", 1), ("sinusoid", 1)):
        top = float(np.max(np.abs(x)))                 # k·x と 2π f·x が 1 変わる量
        return 1.0 / (top * (2 * math.pi if model == "sinusoid" else 1.0)) if top > 0 else math.inf
    return math.inf


def crlb_gaussian(x, theta, sigma: float = 1.0, *, model: str = "gaussian_peak") -> dict:
    """白色ガウス雑音(標準偏差 sigma)の下での Cramér–Rao 下界。

    y_i = f(x_i; θ) + ε_i、ε ~ N(0, σ²) のとき Fisher 情報行列 I = JᵀJ / σ²(J = ∂f/∂θ、中心差分)、
    **どんな不偏推定量の共分散も I⁻¹ 以上**。``std`` は各パラメータの標準偏差の下限 √diag(I⁻¹)。
    x の単位(m か µm か)を変えても、下界は同じ比で換算されるだけ(差分の幅をモデルの長さに合わせる)。
    ``model``: ``constant``(c)/ ``line``(a + bx)/ ``gaussian_peak``(A, μ, s)/ ``exp_decay``(A, k)/ ``sinusoid``(A, f, φ)。
    門: 定数の平均なら σ²/n。直線の最小二乗(効率的な推定量)のモンテカルロ分散が下界に一致する。
    """
    x = _sample(x, "crlb_gaussian", 1)
    th = np.asarray(theta, dtype=np.float64).ravel()
    if model not in _MODELS:
        raise ValueError("crlb_gaussian: model は %s(得たのは %r)" % (sorted(_MODELS), model))
    sigma = float(sigma)
    if not sigma > 0:
        raise ValueError("crlb_gaussian: sigma は正")
    f = _MODELS[model]
    J = np.empty((x.size, th.size))
    for k in range(th.size):
        h = 1e-6 * max(1.0, abs(th[k]))
        scale = _step_scale(model, k, x, th)
        too_wide = h > 1e-3 * scale          # 差分の幅がモデルの変わる長さに対して大きすぎる
        if too_wide:
            h = 1e-5 * scale
        tp, tm = th.copy(), th.copy()
        tp[k] += h
        tm[k] -= h
        width = tp[k] - tm[k] if too_wide else 2 * h      # |θ| ≫ h では丸めた後の実際の幅で割る
        J[:, k] = (f(x, tp) - f(x, tm)) / width
    info = J.T @ J / sigma ** 2
    if not np.isfinite(info).all():
        raise ValueError("crlb_gaussian: Fisher information is non-finite")
    try:
        _rank, cov = scaled_jacobian_covariance(
            J, sigma ** 2, parameter_names=["theta[%d]" % k for k in range(th.size)],
            op="crlb_gaussian"
        )
    except ValueError as exc:
        detail = str(exc)
        prefix = "crlb_gaussian: "
        if detail.startswith(prefix):
            detail = detail[len(prefix):]
        raise ValueError("crlb_gaussian: Fisher information is degenerate (%s)" % detail) from None
    return {"fisher": info, "cov": cov, "std": np.sqrt(np.diag(cov)), "model": model}


# ---------------------------------------------------------------------------- #
# Kalman フィルタと RTS 平滑化
# ---------------------------------------------------------------------------- #
def _unsolvable(what, k, P0, R):
    """解けない共分散の理由と直し方。 / Why a covariance of kalman_smooth cannot be solved, and what to change."""
    large = float(np.abs(np.asarray(P0, dtype=np.float64)).max()) > 1e12 * float(np.abs(R).max())
    return np.linalg.LinAlgError(
        "kalman_smooth: the %s of row %d cannot be solved: it is not positive definite. %s" % (
            what, k, "P0 is so large against R that the digits are used up; about 1e8 times R already means 'start unknown'"
            if large else "A state without any uncertainty does this: give P0 and the diagonal of Q (and R) small positive values"))


def _warn_half_rows(z, op, stacklevel=3) -> None:
    """一部の成分だけ NaN の行があれば知らせる(1.4.x は行ごと飛ばす)。 / Announce rows of which only a part is NaN."""
    gone = np.isnan(z)
    half = int((gone.any(axis=1) & ~gone.all(axis=1)).sum())
    if half:
        warnings.warn("%s: %d of %d rows are NaN in some components only. The whole row is skipped, so the values measured in it "
                      "are not used. 2.0.0 will use them; set the whole row to NaN to keep skipping it" % (op, half, len(z)),
                      RuntimeWarning, stacklevel=stacklevel)


def kalman_smooth(z, F, H, Q, R, x0, P0, *, store_predictions: bool = True,
                  method: str = "exact") -> dict:
    """線形ガウス状態空間モデル x_{k+1} = F x_k + w(w ~ N(0,Q))、z_k = H x_k + v(v ~ N(0,R))の
    Kalman フィルタ(前向き)と Rauch–Tung–Striebel 平滑化(後ろ向き)。

    ``z`` は (T, m) の観測(NaN の行は欠測として更新を飛ばす)。返り値 ``{"x_filt", "P_filt", "x_smooth", "P_smooth", "nll"}``。
    一部の成分だけ NaN の行も、行ごと飛ばす(残りの成分の観測も使わない)。その時は ``RuntimeWarning`` で行数を知らせる。
    2.0.0 では、ある成分だけで更新する。
    門: 平滑化の結果は、全観測と事前分布を一度に使う最小二乗(一括の MAP)と厳密に一致する。ただし P0 が R よりずっと
    大きいと桁が落ちる: 測った例では P0 = 1e8 R で相対 1e-9、1e12 R で 1e-5 ほどずれ、1e16 R では解けずに断る。
    解けない共分散(P0 が大きすぎる、Q と P0 がともに 0 など)は、理由を書いた ``numpy.linalg.LinAlgError``(``ValueError`` の一種)。
    ``store_predictions=False`` recomputes each one-step prediction during the
    backward pass, reducing peak memory while preserving the return contract.
    The default retains prediction histories and is unchanged.
    ``method="cholesky"`` shares one factorization between the gain and
    likelihood. On a measured 100,000-step case it preserved states and changed
    accumulated NLL by 1.75e-10. ``"exact"`` retains the original arithmetic.
    """
    z = np.atleast_2d(np.asarray(z, dtype=np.float64))
    if z.shape[0] == 1 and z.shape[1] > 1 and np.asarray(H).ndim == 2 and np.asarray(H).shape[0] == 1:
        z = z.T
    F, H, Q, R = (np.atleast_2d(np.asarray(a, dtype=np.float64)) for a in (F, H, Q, R))
    x = np.asarray(x0, dtype=np.float64).ravel()
    P = np.atleast_2d(np.asarray(P0, dtype=np.float64))
    n, m, T = x.size, H.shape[0], z.shape[0]
    if F.shape != (n, n) or H.shape != (m, n) or Q.shape != (n, n) or R.shape != (m, m) or P.shape != (n, n):
        raise ValueError("kalman_smooth: 行列の形が合わない(状態 %d、観測 %d)" % (n, m))
    if z.shape[1] != m:
        raise ValueError("kalman_smooth: 観測は (T, %d)" % m)
    if method not in ("exact", "cholesky"):
        raise ValueError("kalman_smooth: method must be 'exact' or 'cholesky'")
    if np.isinf(z).any():
        # ★2026-10-07: ±inf は欠測(NaN)と区別する。以前は黙って欠測扱いで更新を飛ばしていた。
        raise ValueError("kalman_smooth: 観測に ±inf がある(欠測は NaN で表す)")
    _warn_half_rows(z, "kalman_smooth")
    xf, Pf = np.empty((T, n)), np.empty((T, n, n))
    xp = np.empty((T, n)) if store_predictions else None
    Pp = np.empty((T, n, n)) if store_predictions else None
    nll = 0.0
    for k in range(T):
        if k > 0:
            x = F @ x
            P = F @ P @ F.T + Q
        if store_predictions:
            xp[k], Pp[k] = x, P
        if np.all(np.isfinite(z[k])):
            S = H @ P @ H.T + R
            try:
                if method == "cholesky":
                    factor = linalg.cho_factor(S, lower=True, check_finite=False)
                    K = linalg.cho_solve(factor, H @ P, check_finite=False).T
                else:
                    K = linalg.solve(S, H @ P, assume_a="pos").T
            except np.linalg.LinAlgError as exc:
                raise _unsolvable("innovation covariance H P H' + R", k, P0, R) from exc
            r = z[k] - H @ x
            x = x + K @ r
            P = (np.eye(n) - K @ H) @ P
            P = 0.5 * (P + P.T)
            if method == "cholesky":
                solved_r = linalg.cho_solve(factor, r, check_finite=False)
                logdet = 2.0 * np.log(np.diag(factor[0])).sum()
                nll += 0.5 * float(r @ solved_r + logdet + m * math.log(2 * math.pi))
            else:
                nll += 0.5 * float(r @ linalg.solve(S, r) + np.linalg.slogdet(2 * math.pi * S)[1])
        xf[k], Pf[k] = x, P
    xs, Ps = xf.copy(), Pf.copy()
    for k in range(T - 2, -1, -1):
        xp_next = xp[k + 1] if store_predictions else F @ xf[k]
        Pp_next = Pp[k + 1] if store_predictions else F @ Pf[k] @ F.T + Q
        try:
            C = linalg.solve(Pp_next, F @ Pf[k], assume_a="pos").T
        except np.linalg.LinAlgError as exc:
            raise _unsolvable("predicted covariance F P F' + Q", k + 1, P0, R) from exc
        xs[k] = xf[k] + C @ (xs[k + 1] - xp_next)
        Ps[k] = Pf[k] + C @ (Ps[k + 1] - Pp_next) @ C.T
    return {"x_filt": xf, "P_filt": Pf, "x_smooth": xs, "P_smooth": Ps, "nll": nll}


# ---------------------------------------------------------------------------- #
# 行列の指数と対数、SE(3)
# ---------------------------------------------------------------------------- #
def mat_expm(A) -> np.ndarray:
    """行列の指数関数 e^A(Padé 近似 + scaling-and-squaring、scipy)。

    線形 ODE x' = A x の解 x(t) = e^{At} x(0)。歪対称 3×3 なら回転行列(Rodrigues の公式と一致)。
    """
    A = np.asarray(A, dtype=np.float64)
    if A.ndim != 2 or A.shape[0] != A.shape[1] or not np.all(np.isfinite(A)):
        raise ValueError("mat_expm: 有限な正方行列")
    return linalg.expm(A)


def mat_logm(A) -> np.ndarray:
    """行列の主対数 log A(e^X = A となる X のうち固有値の虚部が (−π, π] のもの、scipy)。

    負の実固有値を持つ行列は実の主対数を持たない → ValueError(複素数を黙って返さない)。
    """
    A = np.asarray(A, dtype=np.float64)
    if A.ndim != 2 or A.shape[0] != A.shape[1] or not np.all(np.isfinite(A)):
        raise ValueError("mat_logm: 有限な正方行列")
    ev = np.linalg.eigvals(A)
    if np.any((np.abs(ev.imag) < 1e-12) & (ev.real <= 0)):
        raise ValueError("mat_logm: 0 か負の実固有値がある(実の主対数が無い)")
    L = linalg.logm(A)
    return np.real_if_close(L, tol=1e6).astype(np.float64) if np.iscomplexobj(L) else L


def _hat(w):
    return np.array([[0.0, -w[2], w[1]], [w[2], 0.0, -w[0]], [-w[1], w[0], 0.0]])


def se3_exp(xi) -> np.ndarray:
    """SE(3) の指数写像: 6 次元のねじれ ξ = (v, ω)(並進速度 v、回転ベクトル ω)→ 4×4 の剛体変換。

    閉じた式(Rodrigues + 左ヤコビアン): R = I + sinθ/θ ω̂ + (1−cosθ)/θ² ω̂²、t = V v、
    V = I + (1−cosθ)/θ² ω̂ + (θ−sinθ)/θ³ ω̂²。θ → 0 は級数で。門: 4×4 の生成元の mat_expm と一致。
    """
    xi = np.asarray(xi, dtype=np.float64).ravel()
    if xi.size != 6 or not np.all(np.isfinite(xi)):
        raise ValueError("se3_exp: ξ は有限な 6 成分 (v, ω)")
    v, w = xi[:3], xi[3:]
    th = float(np.linalg.norm(w))
    W = _hat(w)
    if th <= 1e-3:
        # Taylor series in q=theta^2.  The first omitted terms are below
        # 1e-32 here, comfortably below binary64 relative precision.
        q = th * th
        A = 1.0 + q * (-1.0 / 6.0 + q * (1.0 / 120.0 - q / 5040.0))
        B = 0.5 + q * (-1.0 / 24.0 + q * (1.0 / 720.0 - q / 40320.0))
        Cc = 1.0 / 6.0 + q * (-1.0 / 120.0 + q * (1.0 / 5040.0 - q / 362880.0))
    else:
        A, B, Cc = math.sin(th) / th, (1 - math.cos(th)) / th ** 2, (th - math.sin(th)) / th ** 3
    R = np.eye(3) + A * W + B * W @ W
    V = np.eye(3) + B * W + Cc * W @ W
    T = np.eye(4)
    T[:3, :3], T[:3, 3] = R, V @ v
    return T


def se3_log(T) -> np.ndarray:
    """SE(3) の対数写像: 4×4 の剛体変換 → 6 次元のねじれ ξ = (v, ω)(回転角 < π)。門: se3_log(se3_exp(ξ)) = ξ。"""
    T = np.asarray(T, dtype=np.float64)
    if T.shape != (4, 4) or not np.all(np.isfinite(T)):
        raise ValueError("se3_log: 4×4 の有限な剛体変換")
    R, t = T[:3, :3], T[:3, 3]
    if np.abs(R @ R.T - np.eye(3)).max() > 1e-6 or abs(np.linalg.det(R) - 1) > 1e-6:
        raise ValueError("se3_log: 左上 3×3 が回転行列でない")
    # ★2026-10-07: acos は π の近くで桁落ち(π−1.5e-6 で ω の誤差 4e-4 rad)→ 角は atan2(sinθ, cosθ)、
    # π の近くの軸は対称部 (R+Rᵀ)/2 = cosθ I + (1−cosθ) a aᵀ の最大対角の列から、符号は歪対称部から取る。
    sv = 0.5 * np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]])   # = sinθ · a
    s = float(np.linalg.norm(sv))
    c = float((np.trace(R) - 1) / 2)
    th = math.atan2(s, c)
    if th < math.pi - 0.1:
        w = np.zeros(3) if s == 0.0 else (th / s) * sv
    else:
        if s < 1e-12:                       # θ = π(丸めの範囲): ω と −ω の区別が付かない(定義域は θ < π)
            raise ValueError("se3_log: 回転角が π に近く軸の向きが定まらない")
        aa = (0.5 * (R + R.T) - c * np.eye(3)) / (1.0 - c)     # = a aᵀ
        i = int(np.argmax(np.diag(aa)))
        a = aa[:, i] / math.sqrt(aa[i, i])
        a = a / np.linalg.norm(a)
        if float(a @ sv) < 0:
            a = -a
        w = th * a
    W = _hat(w)
    th = float(np.linalg.norm(w))
    if th <= 1e-3:
        # Bernoulli series: D=1/12+q/720+q^2/30240+q^3/1209600.
        q = th * th
        D = 1.0 / 12.0 + q * (1.0 / 720.0 + q * (1.0 / 30240.0 + q / 1209600.0))
        Vinv = np.eye(3) - 0.5 * W + D * W @ W
    else:
        Vinv = np.eye(3) - 0.5 * W + (1 / th ** 2) * (1 - th * math.sin(th) / (2 * (1 - math.cos(th)))) * W @ W
    return np.concatenate([Vinv @ t, w])
