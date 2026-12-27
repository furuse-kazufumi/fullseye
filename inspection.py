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
_BLIND_WARN = 0.10            # share of pixels whose band is wider than the whole brightness above which compare warns
_WIDE_WARN = 3.0              # band widened by more than this factor over k std: compare warns (4 good images or fewer at k = 3)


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
    while hi < 1e150 and _t_sf(hi, nu) > tail:                  # beyond that no image reaches the band anyway
        hi *= 2.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if _t_sf(mid, nu) > tail:
            lo = mid
        else:
            hi = mid
    q = 0.5 * (lo + hi)
    return q * math.sqrt(1.0 + 1.0 / n) * math.sqrt(n / (n - 1.0))


def _threshold(model, k, widen=True):
    """k std of the model, widened for a model of few images (when it records n >= 2 and ``widen``)."""
    n = model.get("n")
    std = np.asarray(model["std"], dtype=np.float64)
    if not widen or n is None or int(n) < 2 or not math.isfinite(float(k)) or float(k) <= 0.0:
        return k * std + 1e-6
    return _band_factor(float(k), int(n)) * std + 1e-6


def _check_compare(img, model, flagged, op, band, k):
    """Warn when the band is too wide to flag a defect, and when the flagged pixels come from the whole image."""
    mean = np.asarray(model["mean"], dtype=np.float64)
    n = model.get("n")
    blind = float(np.mean(band >= max(float(np.max(np.abs(mean))), float(np.max(np.abs(img))))))
    if blind > _BLIND_WARN:
        warnings.warn("%s: at %.0f %% of the pixels the band is wider than the whole brightness, so no defect can be "
                      "flagged there (n = %s good images, k = %g; use more good images or a smaller k)"
                      % (op, 100 * blind, "?" if n is None else n, k), RuntimeWarning, stacklevel=3)
    else:
        std = np.asarray(model["std"], dtype=np.float64)
        ratio = float(np.max(band)) / max(abs(k) * float(np.max(std)) + 1e-6, 1e-300)
        if ratio > _WIDE_WARN:
            warnings.warn("%s: with only %s good images the band is %.1f times k std; defects inside it are not flagged "
                          "(use more good images, or widen=False for k std with more false pixels)" % (op, n, ratio),
                          RuntimeWarning, stacklevel=3)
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


def compare_variation_model(image, model, k: float = 3.0, *, widen: bool = True):
    """画像を variation model と比較し |image-mean| が帯(k と良品の数から)を超える欠陥領域を返す(compare_variation_model)。

    ``k`` は画素ごとの両側の幅。既知の正規分布の ``k`` σ と同じ誤検出率(``k = 3`` で 0.27 %)になるよう、モデルの
    良品の枚数 ``n`` に合わせて帯を広げる(予測区間: 標本標準偏差に ``t_{n−1}`` の分位点 × √(1 + 1/n)。``k = 3`` で
    n = 3・10・30 なら母標準偏差の 27.2・4.53・3.39 倍)。``widen=False`` は広げずに ``k × std``(1.3.7 までの動き。
    ``n`` を持たない古いモデルも同じ)。

    **代償**: 良品が少ないと帯が広く、傷を見逃す。作り物の部品(雑音 0.01)で濃さ 0.1 の 6 × 6 画素の傷が出る割合は、
    3 枚のモデルで 100 % → 19 %、10 枚からは 100 % のまま。実写(VisA の 3 品種、1/6 に縮小、位置合わせあり)で
    傷の 2 割以上が出た割合は、広げない時 → 広げた時で 3 枚 77〜98 → 1〜42 %、10 枚 58〜87 → 34〜84 %、30 枚
    57〜86 → 50〜84 %(良品で出る画素は 3 枚 16〜29 → 0.3〜2.3 %、30 枚 1.2〜12.9 → 0.7〜11.0 %)。良品は 10 枚、
    できれば 30 枚から。帯が ``k × std`` の 3 倍を超える時(``k = 3`` で 4 枚以下)と、帯が絵の明るさより広くて何も出ない
    画素が 1 割を超える時(少ない良品に大きい ``k``)は RuntimeWarning。

    **当てにならない条件**: 雑音が正規分布でない(裾の重いラプラス・t 分布の雑音で、30 枚でも 1.5 %)、位置のずれ・回転
    (縁が出る)、明るさの違い(10 % で、部品と地の割合により画像の 3〜5 割)。明るさが 3 % を超えて違う時と、出た画素が 10 % を超える時も
    RuntimeWarning。画像全体ではほぼ必ずどこかの画素が出る(4 万画素で約 100 画素)ので、出た画素の塊の大きさで決める。
    誤検出率を宣言して使う形は ``varmodel``。
    """
    img = np.asarray(image, dtype=np.float64)
    dev = np.abs(img - model["mean"])
    band = _threshold(model, k, widen)
    out = (dev > band).astype(np.float64)
    _check_compare(img, model, out, "compare_variation_model", band, k)
    return out


def compare_ext_variation_model(image, model, k: float = 3.0, abs_thresh: float = 0.05, *, widen: bool = True):
    """拡張比較: 相対(k と良品の数からの帯)と絶対(abs_thresh)の両閾値を満たす画素を欠陥に(compare_ext_variation_model)。

    帯の広げ方、``widen=False``、良品が少ない時の見逃し、警告は ``compare_variation_model`` と同じ。
    """
    img = np.asarray(image, dtype=np.float64)
    dev = np.abs(img - model["mean"])
    band = _threshold(model, k, widen)
    out = ((dev > band) & (dev > abs_thresh)).astype(np.float64)
    _check_compare(img, model, out, "compare_ext_variation_model", band, k)
    return out
