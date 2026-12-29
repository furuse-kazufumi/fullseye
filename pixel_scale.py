"""学習画像の画素尺度を検査する。 / Shared scale checks for learned image models."""
from __future__ import annotations

import numpy as np


def _integer_input(x):
    """整数の画像か判定する。

    Whether the images come as an integer dtype (uint8 / uint16 …) — the scale the model was fitted on."""
    first = x[0] if isinstance(x, (list, tuple)) and len(x) else x
    return np.asarray(first).dtype.kind in "iu"


def _magnitudes(x):
    """絶対値の分位点を求める。 / Quantiles of absolute values (from about a million pixels at most)."""
    v = np.asarray(x, dtype=np.float64).ravel()
    magnitudes = np.abs(v[::max(1, v.size // 1000000)])
    return np.quantile(magnitudes, (np.arange(100) + 0.5) / 100.0, overwrite_input=True)


def _scale_of(st, images, *, allow_unread=False, input_range=None):
    """良品画像の画素尺度を記録する。 / Store the training images' pixel scale."""
    if allow_unread:
        finite = np.isfinite(st)
        if not finite.all():
            st = st[finite]
        if not st.size:
            return {}
    first = images[0] if isinstance(images, (list, tuple)) else images
    if input_range is None:
        input_range = (float(st.min()), float(st.max()))
    return {"input_range": input_range, "input_integer": _integer_input(images),
            "input_dtype": str(np.asarray(first).dtype), "input_quantiles": tuple(float(q) for q in _magnitudes(st))}


def _check_scale(image, img, model, op, same_dtype_family=True, *, preserve_exposure=False):
    """良品画像と画素尺度が違えば拒否する。

    Refuse an image on another pixel scale than the good images; True when it is seen to be on theirs, False when that cannot be told.

    A mix-up multiplies every pixel; a defect moves some. So 100 quantiles of the absolute value are compared one by one with those of the good images
    (one that is 0 there says nothing), never only the extremes: one bright scratch on a quiet ground is the very thing to be found.

    * **True**: half of them or more are within half to twice those of the good ones (no two usual scales are closer than 4 times), or both are uint8.
    * **Refused**: most are far off *and* the values cannot be on the scale of the good ones: above its full scale (1, 255, 1023, 4095, 65535),
      all below 1/170 of it, whole numbers against 0..1, or a dtype that cannot hold the values of the other (12 bit in uint16 against uint8).
      Where the pixels that are off are the smaller part of the picture (a dark field), a defect there looks much the same, so they must also all be
      off by one and the same large factor.
    * **False**: anything else, such as 12 bit against 8 bit as floats, which a sixteenth of the light gives too. The image is scored.

    ``same_dtype_family=False`` accepts the same values as integers or floats. A model without scale metadata is scored.
    ``preserve_exposure`` lets variation models judge near-black images unless their quantiles indicate a scale conversion.
    """
    if "input_range" not in model:                      # 旧モデル。 / A legacy model has no scale to compare.
        return False
    integer_in, integer_was = _integer_input(image), bool(model.get("input_integer"))
    dtype = np.asarray(image).dtype
    if same_dtype_family and integer_was != integer_in:
        raise ValueError("%s: the model was fitted on %s images but this image is %s — convert it to the "
                         "training scale first (e.g. uint8 -> float: / 255)"
                         % (op, "integer" if integer_was else "float", dtype))
    lo, hi = (float(v) for v in model["input_range"])
    span = max(hi - lo, 1e-12)
    vlo, vhi = float(img.min()), float(img.max())
    sure = False
    if "input_quantiles" in model:
        good, here = np.asarray(model["input_quantiles"], dtype=np.float64), _magnitudes(img)
        ratio = here[good > 0] / good[good > 0]
        n = max(ratio.size, 1)
        top, was = max(abs(vlo), abs(vhi)), max(abs(lo), abs(hi))
        full = next((f for f in (1.0, 255.0, 1023.0, 4095.0, 65535.0) if was <= 1.5 * f), was)
        dtype_was = np.dtype(model["input_dtype"]) if "input_dtype" in model else None
        unit = not integer_was and was <= 1.5 and bool((good % 1 != 0).any())             # 0..1, not a few grey levels as floats
        eight_bit = integer_in and was <= 255 and top <= 255 and not unit                 # bytes against bytes: bright or dark, no mix-up
        sure = 2 * int(((ratio >= 0.5) & (ratio <= 2.0)).sum()) >= n and ratio.size > 0
        sure = (sure or dtype == dtype_was == np.uint8 and top > 1) and not (unit and integer_in and top > 1)
        n_up, n_down = int((ratio > 8.0).sum()), int(((ratio < 1.0 / 64.0) & (ratio > 0)).sum())
        some = ratio[ratio > 0]
        steady = some.size > 0 and float(np.quantile(some, 0.9)) < 4.0 * float(np.quantile(some, 0.1))
        most = 2 * n >= good.size                       # the pixels that tell something are most of the picture
        one_factor = steady and not (integer_in and dtype == dtype_was)
        up = (2 * n_up > n and top > 1.5 * full and (2 * n_up > good.size or one_factor and 2 * int((ratio > 64.0).sum()) > n)
              or n_up > 0.95 * n and top > full and most)
        down = 4 * n_down > some.size and top <= 1.5 * full / 255.0 and (most or one_factor)
        up, down = up and not eight_bit, down and not eight_bit
        up |= unit and integer_in and top > 1
        # 値を保持できない型。 / A dtype that cannot hold what the other one held.
        if integer_in and was > 1.5 * np.iinfo(dtype).max:
            down |= 2 * int((ratio < 0.5).sum()) > n
        if integer_in and dtype_was is not None and dtype_was.kind in "iu" and top > np.iinfo(dtype_was).max:
            up |= 2 * int((ratio > 2.0).sum()) > n
        if preserve_exposure:
            # 暗い像は検査対象。 / A dark exposure is scored unless the levels suggest a scale conversion.
            if vlo == vhi:
                down = False
            elif down and (not integer_in or dtype == dtype_was):
                median = float(np.median(some)) if steady else 0.0
                down = steady and any(0.5 <= median * factor <= 2.0 for factor in (255.0, 65535.0))
    else:                                               # model from before 2026-12-27: only its range is known
        up, down = 2 * int(((img < lo - span) | (img > hi + span)).sum()) > img.size, False
    if up or down:
        raise ValueError("%s: image values span [%g, %g] but the good images spanned [%g, %g] — a different "
                         "pixel scale (dtype or normalisation) would make every image an anomaly; rescale "
                         "the image to the training scale" % (op, vlo, vhi, lo, hi))
    return bool(sure)
