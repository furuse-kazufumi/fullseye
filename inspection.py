"""外観検査(HALCON "Inspection" chapter の genuine core, numpy 自作).

variation model = 良品画像群の画素毎 mean±std。compare = 偏差が閾値超えの画素=欠陥領域。
古典的で明快な検査アルゴリズムを本物で実装する。画像は [0,1] の 2D float64。
"""
from __future__ import annotations

import math
import warnings

import numpy as np


_ZERO_SPREAD_WARN = 0.01      # share of pixels with no spread in the good images above which create warns
_GAIN_WARN = 0.03             # overall brightness change against the model above which compare warns
_FLAGGED_WARN = 0.10          # share of flagged pixels above which compare warns


def create_variation_model(images) -> dict:
    """良品画像群から画素毎の平均・標準偏差の variation model を作る(create_variation_model)。

    返り値は ``{"mean", "std", "n"}``(``std`` は母標準偏差、``n`` は画像の数)。``compare_variation_model``
    は ``n`` を見て帯を広げ、良品が少なくても ``k`` の誤検出率を守る(同じ説明を見る)。良品の間でまったく変わらない画素が 1 % を超える時は RuntimeWarning
    (そこでは雑音でも欠陥になる)。誤検出率を宣言して使う形は ``varmodel``。
    """
    stack = np.stack([np.asarray(im, dtype=np.float64) for im in images], axis=0)
    std = stack.std(0)
    zero = float(np.mean(std == 0.0))
    if zero > _ZERO_SPREAD_WARN:
        warnings.warn("create_variation_model: %.0f %% of the pixels do not vary across the %d good images; "
                      "compare_variation_model flags any change there, noise included (use images with their own "
                      "noise, or compare_ext_variation_model with abs_thresh)" % (100 * zero, len(stack)),
                      RuntimeWarning, stacklevel=2)
    return {"mean": stack.mean(0), "std": std, "n": int(len(stack))}


def _betacf(a, b, x):
    """Continued fraction of the regularized incomplete beta function (modified Lentz)."""
    tiny = 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c if abs(1.0 + aa / c) > tiny else tiny
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c if abs(1.0 + aa / c) > tiny else tiny
        de = d * c
        h *= de
        if abs(de - 1.0) < 1e-15:
            break
    return h


def _t_sf(t, nu):
    """Upper tail P(T > t) of Student's t with nu degrees of freedom, t >= 0."""
    x = nu / (nu + t * t)
    a, b = 0.5 * nu, 0.5
    lbeta = math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)
    front = math.exp(a * math.log(x) + b * math.log1p(-x) - lbeta)
    if x < (a + 1.0) / (a + b + 2.0):
        ib = front * _betacf(a, b, x) / a
    else:
        ib = 1.0 - front * _betacf(b, a, 1.0 - x) / b
    return 0.5 * ib


def _band_factor(k, n):
    """The factor on the population std of n good images that gives the same two-sided false rate per pixel as k
    standard deviations of a known normal spread: the prediction interval t_{n-1} x sqrt(1 + 1/n), on the sample std."""
    tail = 0.5 * math.erfc(k / math.sqrt(2.0))              # one side of the normal at k
    nu = n - 1.0
    lo, hi = 0.0, max(2.0 * k, 1.0)
    while _t_sf(hi, nu) > tail:
        hi *= 2.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if _t_sf(mid, nu) > tail:
            lo = mid
        else:
            hi = mid
    q = 0.5 * (lo + hi)
    return q * math.sqrt(1.0 + 1.0 / n) * math.sqrt(n / (n - 1.0))


def _threshold(model, k):
    """k std of the model, widened for a model of few images (when it records n >= 2)."""
    n = model.get("n")
    std = np.asarray(model["std"], dtype=np.float64)
    if n is None or int(n) < 2 or not math.isfinite(float(k)) or float(k) <= 0.0:
        return k * std + 1e-6
    return _band_factor(float(k), int(n)) * std + 1e-6


def _check_compare(img, model, flagged, op):
    """Warn when the flagged pixels come from the whole image rather than from defects."""
    mean = np.asarray(model["mean"], dtype=np.float64)
    lit = mean > 0.1 * max(float(np.max(mean)), 1e-12)
    if np.any(lit):
        gain = float(np.median(img[lit] / mean[lit]))
        if abs(gain - 1.0) > _GAIN_WARN:
            warnings.warn("%s: the image is %+.0f %% brighter than the model overall; the flagged pixels come "
                          "mostly from that, not from defects (match the lighting or normalise first)"
                          % (op, 100 * (gain - 1.0)), RuntimeWarning, stacklevel=3)
            return
    share = float(np.mean(flagged))
    if share > _FLAGGED_WARN:
        warnings.warn("%s: %.0f %% of the pixels are flagged; the image is probably not aligned with the model, or "
                      "the model has too few good images for this k (n = %s)" % (op, 100 * share, model.get("n", "?")),
                      RuntimeWarning, stacklevel=3)


_COMPARE_NOTE = """

    **誤検出率**: ``k`` は画素ごとの両側の幅で、既知の正規分布の ``k`` σ と同じ誤検出率(``k = 3`` で
    0.27 %)になるよう、モデルの良品の枚数 ``n`` に合わせて帯を広げる(予測区間: 標本標準偏差に
    ``t_{n−1}`` の分位点 × √(1 + 1/n)、``k = 3`` で n = 3・10・30 なら母標準偏差の 27.2・4.53・3.39 倍)。
    ``n`` を持たない古いモデルは前のまま ``k × std``。画像全体ではほぼ必ずどこかの画素が出る(4 万画素で
    約 100 画素)ので、「1 画素でも出たら不良」とせず、出た画素の塊の大きさで決める。良品が少ないと帯が
    広く、小さい傷は見えにくい(作り物の部品、雑音 0.01、2 × 2 画素で濃さ 0.1 の点を、3・10・30 枚の
    モデルで 20 回中 13・20・20 回)。位置のずれ・回転は縁を出し(10 枚のモデルで、ずれ無し 0.3 %、
    1 px のずれ 3.3 %、1 度 2.8 %)、明るさが 10 % 違うと全体の約 55 % が出る。明るさが 3 % を超えて違う時と、
    出た画素が 10 % を超える時は RuntimeWarning。誤検出率を宣言して使う形は ``varmodel``。
    """


def compare_variation_model(image, model, k: float = 3.0):
    """画像を variation model と比較し |image-mean| が帯(k と良品の数から)を超える欠陥領域を返す(compare_variation_model)。"""
    img = np.asarray(image, dtype=np.float64)
    dev = np.abs(img - model["mean"])
    out = (dev > _threshold(model, k)).astype(np.float64)
    _check_compare(img, model, out, "compare_variation_model")
    return out


def compare_ext_variation_model(image, model, k: float = 3.0, abs_thresh: float = 0.05):
    """拡張比較: 相対(k と良品の数からの帯)と絶対(abs_thresh)の両閾値を満たす画素を欠陥に(compare_ext_variation_model)。"""
    img = np.asarray(image, dtype=np.float64)
    dev = np.abs(img - model["mean"])
    out = ((dev > _threshold(model, k)) & (dev > abs_thresh)).astype(np.float64)
    _check_compare(img, model, out, "compare_ext_variation_model")
    return out


compare_variation_model.__doc__ += _COMPARE_NOTE
compare_ext_variation_model.__doc__ += _COMPARE_NOTE
