"""外観検査(HALCON "Inspection" chapter の genuine core, numpy 自作).

variation model = 良品画像群の画素毎 mean±std。compare = 偏差が閾値超えの画素=欠陥領域。
古典的で明快な検査アルゴリズムを本物で実装する。画像は [0,1] の 2D float64。
"""
from __future__ import annotations

import math
import warnings

import numpy as np

from pixel_scale import _check_scale, _scale_of


_ZERO_SPREAD_WARN = 0.01      # share of pixels with no spread in the good images above which create warns
_GAIN_WARN = 0.03             # overall brightness change against the model above which compare warns
_FLAGGED_WARN = 0.10          # share of flagged pixels above which compare warns
_BLIND_WARN = 0.10            # share of pixels whose band covers the whole range of brightness above which compare warns
_FEW_IMAGES = 10              # fewer good images than this: compare warns that k std flags good pixels too
_WIDE_WARN = 3.0              # band widened by more than this factor over k std: compare warns (4 good images or fewer at k = 3)


def create_variation_model(images) -> dict:
    """良品画像群から画素毎の平均・標準偏差の variation model を作る(create_variation_model)。

    Learn per-pixel mean and population standard deviation from good images.
    The model records the pixel scale from the finite samples for ``compare_variation_model``.

    返り値は ``mean``, ``std``, ``n`` と画素尺度(``std`` は母標準偏差、``n`` は画像の数)。``compare_variation_model``
    は ``n`` が 10 未満なら警告し、``widen=True`` なら ``n`` を見て帯を広げる(同じ説明を見る)。良品の間でまったく変わらない画素が 1 % を超える時は RuntimeWarning
    (そこでは雑音でも欠陥になる)。誤検出率を宣言して使う形は ``varmodel``。
    """
    source = images if isinstance(images, np.ndarray) else tuple(images)
    reuse_stack = (type(source) is np.ndarray and source.ndim == 3 and source.size > 4096
                   and source.dtype == np.float64 and source.flags.c_contiguous)
    stack = source if reuse_stack else np.stack([np.asarray(im, dtype=np.float64) for im in source], axis=0)
    unread = int(np.count_nonzero(~np.isfinite(stack).all(axis=0)))
    if unread:
        warnings.warn("create_variation_model: %d of %d pixels are unreadable (NaN or infinite) in at least one of the good "
                      "images; the model has no value there, and the compare functions mark them as not inspected"
                      % (unread, stack[0].size), RuntimeWarning, stacklevel=2)
    input_range = None
    mean = None
    with np.errstate(invalid="ignore"):
        if reuse_stack and not unread and np.geterr()["under"] == "ignore":
            input_range = (float(stack.min()), float(stack.max()))
            # オーバーフローでの警告順は従来どおり。 / Keep the old warning order for overflowing reductions.
            if max(map(abs, input_range)) <= math.sqrt(np.finfo(float).max / (8 * len(stack))):
                mean = stack.mean(0)
        std = stack.std(0) if mean is None else stack.std(0, mean=mean[None])
    same = np.all(stack == stack[0], axis=0)                   # equal samples: the rounding of their mean is no spread
    std = np.where(same, 0.0, std)
    zero = float(np.mean(std == 0.0))
    if zero > _ZERO_SPREAD_WARN:
        warnings.warn("create_variation_model: %.0f %% of the pixels do not vary across the %d good images; "
                      "compare_variation_model flags any change there, noise included (use images with their own "
                      "noise, or compare_ext_variation_model with abs_thresh)" % (100 * zero, len(stack)),
                      RuntimeWarning, stacklevel=2)
    with np.errstate(invalid="ignore"):
        mean = np.where(same, stack[0], stack.mean(0) if mean is None else mean)
    return {"mean": mean, "std": std, "n": int(len(stack)),
            **_scale_of(stack, source, allow_unread=bool(unread), input_range=input_range)}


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


def _threshold(model, k, widen=False):
    """k std of the model, widened for a model of few images (when it records n >= 2 and ``widen``)."""
    n = model.get("n")
    std = np.asarray(model["std"], dtype=np.float64)
    if not widen or n is None or int(n) < 2 or not math.isfinite(float(k)) or float(k) <= 0.0:
        return k * std + 1e-6
    return _band_factor(float(k), int(n)) * std + 1e-6


def _brightness_range(kind, mean, img):
    """The darkest and the brightest value a photo of this kind can have: of its integer type (``kind``), or else of the usual scale
    (0..1, 0..255, 10 to 16 bit) that holds the values seen."""
    low = min(0.0, float(np.min(mean)), float(np.min(img)))
    top = max(float(np.max(mean)), float(np.max(img)))
    if kind == np.uint8:
        return low, 255.0
    scales = (255.0, 1023.0, 4095.0, 16383.0, 65535.0)
    if not np.issubdtype(kind, np.integer):
        scales = (1.0,) + scales
    # noise and resampling may pass the end of a scale by a little
    return low, next((max(s, top) for s in scales if top <= 1.2 * s), top)


def _check_compare(img, model, flagged, op, band, k, widen, kind):
    """Warn when the band is too wide to flag a defect, and when the flagged pixels come from the whole image."""
    mean = np.asarray(model["mean"], dtype=np.float64)
    n = model.get("n")
    low, high = _brightness_range(kind, mean, img)
    blind = float(np.mean((mean - band <= low) & (mean + band >= high)))      # neither black nor full brightness leaves the band
    if blind > _BLIND_WARN:
        warnings.warn("%s: at %.0f %% of the pixels the band covers the whole range of brightness, so no defect can be "
                      "flagged there (n = %s good images, k = %g; use more good images or a smaller k)"
                      % (op, 100 * blind, "?" if n is None else n, k), RuntimeWarning, stacklevel=3)
    elif widen:
        std = np.asarray(model["std"], dtype=np.float64)
        ratio = float(np.max(band)) / max(abs(k) * float(np.max(std)) + 1e-6, 1e-300)
        if ratio > _WIDE_WARN:
            warnings.warn("%s: with only %s good images the band is %.1f times k std; defects inside it are not flagged "
                          "(use more good images, or widen=False)" % (op, n, ratio),
                          RuntimeWarning, stacklevel=3)
    elif n is not None and int(n) < _FEW_IMAGES:
        warnings.warn("%s: %s good images are too few for k std: good parts get flagged as well (16 to 29 %% of the pixels with "
                      "3 images on photographs, k = 3); use 10 or more, better 30 (widen=True keeps the false rate of k but "
                      "misses more defects)" % (op, n), RuntimeWarning, stacklevel=3)
    lit = mean > 0.1 * max(float(np.max(mean)), 1e-12)
    if np.any(lit):
        ratios = img[lit]
        ratios /= mean[lit]
        gain = float(np.median(ratios, overwrite_input=True))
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


def _only(a, seen):
    return np.broadcast_to(np.asarray(a, dtype=np.float64), seen.shape)[seen]


def compare_variation_model(image, model, k: float = 3.0, *, widen: bool = False):
    """画像を variation model と比較し |image-mean| が帯(k × std)を超える欠陥領域を返す(compare_variation_model)。

    Compare an image against the learned band and return a defect mask.
    Use the training dtype and pixel scale. The check raises ``ValueError`` for detected scale mismatches.
    It can reject a lossless cast or miss a scale mismatch.
    Models without scale metadata are compared as before.
    学習時と同じ型と画素尺度を使う。画素値が同じでも型の変換が拒否される場合や、尺度の違いを見逃す場合がある。

    帯は ``k × std``。``k = 3`` は正規分布の雑音で画素あたり 0.27 % のつもりの幅だが、良品が少ないと ``std`` が小さく出て、
    良品でも多く出る(作り物の雑音で 3・10・30 枚なら 16.8・2.4・0.7 %)。``widen=True`` は、枚数 ``n`` に合わせて帯を広げて
    0.27 % を守る(予測区間: 標本標準偏差に ``t_{n−1}`` の分位点 × √(1 + 1/n)。``k = 3`` で n = 3・10・30 なら ``std`` の
    27.2・4.53・3.39 倍。``n`` を持たない古いモデルは広げない)。**広げると傷を見逃す**ので、既定は広げない。

    実写(VisA の pcb1・pcb4・cashew、1/6 に縮小、位置合わせあり、``k = 3``。3 品種の最小〜最大、%):

    ======  ==========================  ==========================  ==============================
    良品    良品で出る画素              傷の 2 割以上が出た割合     不良品の見逃し(20 画素の塊なし)
    枚数    既定 / widen=True           既定 / widen=True           既定 / widen=True
    ======  ==========================  ==========================  ==============================
    3       16〜29 / 0.3〜2.3           77〜98 / 1〜42              0 / 0〜79
    10      2.9〜15 / 0.7〜9.0          58〜87 / 34〜84             0 / 0〜16
    30      1.2〜13 / 0.7〜11           57〜86 / 50〜84             0〜7 / 0〜16
    ======  ==========================  ==========================  ==============================

    良品は 10 枚、できれば 30 枚から。10 枚未満は RuntimeWarning。``widen=True`` で帯が ``k × std`` の 3 倍を超える時
    (``k = 3`` で 4 枚以下)と、帯が明るさの範囲(整数の絵はその型、小数の絵は値の入る 0〜1・0〜255 など)を上下とも
    覆って何も出ない画素が 1 割を超える時も RuntimeWarning。

    **当てにならない条件**: 雑音が正規分布でない(裾の重いラプラス・t 分布の雑音で、30 枚でも 1.5 %)、位置のずれ・回転
    (縁が出る)、明るさの違い(10 % で、部品と地の割合により画像の 4〜6 割)。明るさが 3 % を超えて違う時と、出た画素が 10 % を超える時も
    RuntimeWarning。画像全体ではほぼ必ずどこかの画素が出る(4 万画素で約 100 画素)ので、出た画素の塊の大きさで決める。
    誤検出率を宣言して使う形は ``varmodel``。

    **読めない画素**(写真かモデルが NaN・無限大)は比べられないので、欠陥と同じ 1 にして、その数を RuntimeWarning で
    知らせる(読めた画素のうち出た数も書く)。きれいな図が返るのは、全部の画素を比べた時だけ。

    >>> good = [np.full((4, 4), v, dtype=np.uint8) for v in (99, 100, 101) for _ in range(4)]
    >>> model = create_variation_model(good)
    >>> compare_variation_model(np.full((4, 4), 101.0), model).sum().item()
    0.0
    """
    op = "compare_variation_model"
    img = np.asarray(image, dtype=np.float64)
    with np.errstate(invalid="ignore"):
        dev = np.abs(img - model["mean"])
    band = _threshold(model, k, widen)
    out = (dev > band).astype(np.float64)
    seen = _mark_unread(out, dev, band, op)
    if seen is None:
        _check_scale(image, img, model, op, same_dtype_family=False, preserve_exposure=True)
        _check_compare(img, model, out, op, band, k, widen, np.asarray(image).dtype)
    elif seen.any():                                           # the other warnings go by the pixels that were read
        part = dict(model, mean=_only(model["mean"], seen), std=_only(model["std"], seen))
        readable = _only(img, seen)
        _check_scale(image, readable, model, op, same_dtype_family=False, preserve_exposure=True)
        _check_compare(readable, part, out[seen], op, _only(band, seen), k, widen, np.asarray(image).dtype)
    return out


def compare_ext_variation_model(image, model, k: float = 3.0, abs_thresh: float = 0.05, *, widen: bool = False):
    """拡張比較: 相対(k × std)と絶対(abs_thresh)の両閾値を満たす画素を欠陥に(compare_ext_variation_model)。

    ``widen=True`` で帯を広げる事、良品が少ない時の数、警告、読めない画素を 1 にする事は ``compare_variation_model`` と同じ。
    """
    img = np.asarray(image, dtype=np.float64)
    with np.errstate(invalid="ignore"):
        dev = np.abs(img - model["mean"])
    band = _threshold(model, k, widen)
    out = ((dev > band) & (dev > abs_thresh)).astype(np.float64)
    seen = _mark_unread(out, dev, band, "compare_ext_variation_model")
    if seen is None:
        _check_compare(img, model, out, "compare_ext_variation_model", band, k, widen, np.asarray(image).dtype)
    elif seen.any():                                           # the other warnings go by the pixels that were read
        part = dict(model, mean=_only(model["mean"], seen), std=_only(model["std"], seen))
        _check_compare(_only(img, seen), part, out[seen], "compare_ext_variation_model",
                       _only(band, seen), k, widen, np.asarray(image).dtype)
    return out
