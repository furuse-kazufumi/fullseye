"""外観検査(HALCON "Inspection" chapter の genuine core, numpy 自作).

variation model = 良品画像群の画素毎 mean±std。compare = 偏差が閾値超えの画素=欠陥領域。
古典的で明快な検査アルゴリズムを本物で実装する。画像は [0,1] の 2D float64。
"""
from __future__ import annotations

import warnings

import numpy as np


def create_variation_model(images) -> dict:
    """良品画像群から画素毎の平均・標準偏差の variation model を作る(create_variation_model)。"""
    stack = np.stack([np.asarray(im, dtype=np.float64) for im in images], axis=0)
    unread = int(np.count_nonzero(~np.isfinite(stack).all(axis=0)))
    if unread:
        warnings.warn("create_variation_model: %d of %d pixels are unreadable (NaN or infinite) in at least one of the good "
                      "images; the model has no value there, and the compare functions mark them as not inspected"
                      % (unread, stack[0].size), RuntimeWarning, stacklevel=2)
    with np.errstate(invalid="ignore"):
        return {"mean": stack.mean(0), "std": stack.std(0)}


def _mark_unread(out, dev, band, op):
    """Set the pixels that could not be compared (NaN or infinite in the image or the model) to 1 in ``out``, in place,
    and warn with their number; returns the mask of the pixels that were compared, or None when that is all of them."""
    unread = ~np.isfinite(dev) | np.isnan(band)
    n = int(np.count_nonzero(unread))
    if n == 0:
        return None
    seen = ~unread
    flagged = int(np.count_nonzero(out[seen]))
    out[unread] = 1.0
    warnings.warn("%s: %d of %d pixels were not inspected (NaN or infinite in the image or in the model); they are set to 1 "
                  "in the result, like defects. Among the pixels that were read, %d are flagged" % (op, n, out.size, flagged),
                  RuntimeWarning, stacklevel=3)
    return seen


def compare_variation_model(image, model, k: float = 3.0):
    """画像を variation model と比較し |image-mean| > k*std の欠陥領域を返す(compare_variation_model)。

    読めない画素(写真かモデルが NaN・無限大)は比べられないので、欠陥と同じ 1 にして、その数を RuntimeWarning で知らせる。
    """
    img = np.asarray(image, dtype=np.float64)
    with np.errstate(invalid="ignore"):
        dev = np.abs(img - model["mean"])
    thr = k * model["std"] + 1e-6
    out = (dev > thr).astype(np.float64)
    _mark_unread(out, dev, thr, "compare_variation_model")
    return out


def compare_ext_variation_model(image, model, k: float = 3.0, abs_thresh: float = 0.05):
    """拡張比較: 相対(k*std)と絶対(abs_thresh)の両閾値を満たす画素を欠陥に(compare_ext_variation_model)。

    読めない画素(写真かモデルが NaN・無限大)は比べられないので、欠陥と同じ 1 にして、その数を RuntimeWarning で知らせる。
    """
    img = np.asarray(image, dtype=np.float64)
    with np.errstate(invalid="ignore"):
        dev = np.abs(img - model["mean"])
    thr = k * model["std"] + 1e-6
    out = ((dev > thr) & (dev > abs_thresh)).astype(np.float64)
    _mark_unread(out, dev, thr, "compare_ext_variation_model")
    return out
