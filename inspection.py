"""外観検査(HALCON "Inspection" chapter の genuine core, numpy 自作).

variation model = 良品画像群の画素毎 mean±std。compare = 偏差が閾値超えの画素=欠陥領域。
古典的で明快な検査アルゴリズムを本物で実装する。画像は [0,1] の 2D float64。
"""
from __future__ import annotations

import warnings

import numpy as np


_ZERO_SPREAD_WARN = 0.01      # share of pixels with no spread in the good images above which create warns
_GAIN_WARN = 0.03             # overall brightness change against the model above which compare warns
_FLAGGED_WARN = 0.10          # share of flagged pixels above which compare warns


def create_variation_model(images) -> dict:
    """良品画像群から画素毎の平均・標準偏差の variation model を作る(create_variation_model)。

    返り値は ``{"mean", "std", "n"}``(``std`` は母標準偏差、``n`` は画像の数)。良品の数が少ないと
    ``std`` が小さく出る画素が多く、``compare_variation_model`` の ``k`` は宣言どおりの誤検出率にならない
    (同じ説明を見る)。良品の間でまったく変わらない画素が 1 % を超える時は RuntimeWarning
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

    **誤検出率**: ``k`` は画素ごとの両側の幅で、良品の雑音がガウスでも、画像全体ではほぼ必ずどこかの画素が出る
    (``k = 3`` で画素あたり 0.27 %、4 万画素なら約 100 画素)。「1 画素でも出たら不良」とせず、出た画素の塊の
    大きさで決める。良品が少ないと ``std`` が小さく出るので、画素あたりの誤検出は宣言より多い(作り物の部品、
    雑音 0.01、良品 3・10・30 枚で 16.7・2.36・0.68 %、各 20 回)。位置のずれ・回転は縁を出し(10 枚の
    モデルで、ずれ無し 2.4 %、1 px のずれ 5.4 %、1 度 5.5 %)、明るさが 10 % 違うと全体の約 64 % が出る。明るさが 3 % を超えて
    違う時と、出た画素が 10 % を超える時は RuntimeWarning。誤検出率を宣言して使う形は ``varmodel``。
    """


def compare_variation_model(image, model, k: float = 3.0):
    """画像を variation model と比較し |image-mean| > k*std の欠陥領域を返す(compare_variation_model)。"""
    img = np.asarray(image, dtype=np.float64)
    dev = np.abs(img - model["mean"])
    thr = k * model["std"] + 1e-6
    out = (dev > thr).astype(np.float64)
    _check_compare(img, model, out, "compare_variation_model")
    return out


def compare_ext_variation_model(image, model, k: float = 3.0, abs_thresh: float = 0.05):
    """拡張比較: 相対(k*std)と絶対(abs_thresh)の両閾値を満たす画素を欠陥に(compare_ext_variation_model)。"""
    img = np.asarray(image, dtype=np.float64)
    dev = np.abs(img - model["mean"])
    out = ((dev > k * model["std"] + 1e-6) & (dev > abs_thresh)).astype(np.float64)
    _check_compare(img, model, out, "compare_ext_variation_model")
    return out


compare_variation_model.__doc__ += _COMPARE_NOTE
compare_ext_variation_model.__doc__ += _COMPARE_NOTE
