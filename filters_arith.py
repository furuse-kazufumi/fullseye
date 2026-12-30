"""画素算術/ビット/N 画像統計フィルタ(HALCON "Filters" chapter の genuine 実装, numpy).

2 画像間演算と、画像スタックにわたる統計。image = 2D float64 [0,1]。
"""
from __future__ import annotations

import numpy as np

from backend_safe import require_int_param, require_positive_finite


def _img(a):
    return np.asarray(a, dtype=np.float64)


def _stack(images):
    return np.stack([_img(i) for i in images], axis=0)


def add_image(image1, image2, mult=1.0, add=0.0):
    """(image1+image2)*mult+add(add_image)。"""
    return (_img(image1) + _img(image2)) * mult + add


def sub_image(image1, image2, mult=1.0, add=0.0):
    """(image1-image2)*mult+add(sub_image)。"""
    return (_img(image1) - _img(image2)) * mult + add


def mult_image(image1, image2, mult=1.0, add=0.0):
    """image1*image2*mult+add(mult_image)。"""
    return _img(image1) * _img(image2) * mult + add


def div_image(image1, image2, mult=1.0, add=0.0):
    """image1/image2*mult+add(div_image)。0 除算の出力は 0。Zero divisors produce 0."""
    b = _img(image2)
    with np.errstate(divide="ignore", invalid="ignore"):
        result = _img(image1) / b * mult + add
    return np.where(b == 0.0, 0.0, result)


def abs_diff_image(image1, image2, mult=1.0):
    """|image1-image2|*mult(abs_diff_image)。"""
    return np.abs(_img(image1) - _img(image2)) * mult


def max_image(image1, image2):
    """画素ごとの最大(max_image)。"""
    return np.maximum(_img(image1), _img(image2))


def min_image(image1, image2):
    """画素ごとの最小(min_image)。"""
    return np.minimum(_img(image1), _img(image2))


def atan2_image(image1, image2):
    """2 枚の画像の画素ごとの ``atan2(image1, image2)`` をラジアンで返す(atan2_image)。

    勾配の成分から向きを求めるのに使う。値は ``-pi .. pi``。
    空の入力(``image1`` が 0 要素)は ValueError。
    """
    a, b = _img(image1), _img(image2)
    if a.size == 0 or b.size == 0:
        raise ValueError("atan2_image: image1/image2 are empty — pass at least one pixel")
    if a.shape != b.shape:
        raise ValueError("atan2_image: shapes differ, %r vs %r" % (a.shape, b.shape))
    if not (np.isfinite(a).all() and np.isfinite(b).all()):
        raise ValueError("atan2_image: images have NaN/inf pixels")
    return np.arctan2(a, b)


def _to_int(a, bits=8):
    return np.clip((_img(a) * ((1 << bits) - 1)).round().astype(np.int64), 0, (1 << bits) - 1)


def bit_and(image1, image2, bits=8):
    """整数化した画素のビット AND(bit_and)。"""
    return (_to_int(image1, bits) & _to_int(image2, bits)) / ((1 << bits) - 1)


def bit_or(image1, image2, bits=8):
    """ビット OR(bit_or)。"""
    return (_to_int(image1, bits) | _to_int(image2, bits)) / ((1 << bits) - 1)


def bit_xor(image1, image2, bits=8):
    """ビット XOR(bit_xor)。"""
    return (_to_int(image1, bits) ^ _to_int(image2, bits)) / ((1 << bits) - 1)


def bit_not(image, bits=8):
    """ビット反転(bit_not)。"""
    return ((~_to_int(image, bits)) & ((1 << bits) - 1)) / ((1 << bits) - 1)


def mean_n(images):
    """画像スタックの画素平均(mean_n)。"""
    return _stack(images).mean(axis=0)


def deviation_n(images):
    """画像スタックの画素標準偏差(deviation_n)。"""
    return _stack(images).std(axis=0)


def min_max_gray_n(images):
    """スタックの画素最小/最大(min_image/max_image の N 版)。"""
    s = _stack(images)
    return {"min": s.min(axis=0), "max": s.max(axis=0)}


def midrange_image(image, mask_size=3):
    """局所 (min+max)/2 の midrange フィルタ(midrange_image)。

    mask_size は 1 以上の整数。
    """
    from scipy.ndimage import minimum_filter, maximum_filter
    im = _img(image); k = require_int_param(mask_size, "mask_size", "midrange_image", minimum=1)
    return (minimum_filter(im, k) + maximum_filter(im, k)) / 2.0


def rank_n(images, rank=None):
    """画像スタックの画素 rank 値(順位統計、rank_n)。既定は中央値。"""
    s = _stack(images)
    n = s.shape[0]
    r = n // 2 if rank is None else int(np.clip(rank, 0, n - 1))
    s.partition(r, axis=0)
    return s[r]


def _rank_image_numpy(image, size, index):
    """Select a rank in reflected windows / 反射境界の窓から指定順位を選ぶ。"""
    pad = (size // 2, (size - 1) // 2)
    padded = np.pad(image, (pad, pad), mode="symmetric")
    windows = np.lib.stride_tricks.sliding_window_view(padded, (size, size))
    result = np.empty(image.shape, dtype=image.dtype)
    for row, band in enumerate(windows):
        samples = band.reshape(image.shape[1], size * size)
        result[row] = np.partition(samples, index, axis=-1)[:, index]
    return result


def rank_image(image, mask_size=3, rank=None):
    """局所ウィンドウの順位統計フィルタ(rank_image)。既定は中央値。

    mask_size は 1 以上の整数。境界は反射。負の rank は末尾から数える。
    Select a local rank with reflected borders and a positive square window size.
    The default is the upper median. Negative ranks count from the end.
    """
    im = _img(image)
    k = int(require_positive_finite(mask_size, "mask_size", "rank_image"))
    if k < 1:
        raise ValueError("rank_image: mask_size must be at least 1")
    if im.ndim == 2 and k > min(im.shape) and im.size:
        # SciPy can read outside the image when the window exceeds an axis.
        # 窓が画像の一辺を超えると SciPy が画像範囲外を読むことがある。
        count = k * k
        index = count // 2 if rank is None else int(rank)
        if not -count <= index < count:
            raise RuntimeError("rank not within filter footprint size")
        return _rank_image_numpy(im, k, index % count)

    from scipy.ndimage import median_filter as scipy_median_filter, rank_filter

    if im.size <= 1024:
        # Small images already fall through to SciPy. Skip the kernel dispatch.
        # 小さい画像は SciPy にフォールバックするため、カーネル選択を省く。
        if rank is None:
            return scipy_median_filter(im, size=k)
        return rank_filter(im, rank=int(rank), size=k)

    from rank_window import median_filter, select

    if rank is None:
        return median_filter(im, k)
    index = int(rank)
    selected = select(im, (k, k), (index % (k * k),)) if -k * k <= index < k * k else None
    return rank_filter(im, rank=index, size=k) if selected is None else selected.images[0]


def scale_image(image, mult=1.0, add=0.0):
    """線形スケーリング image*mult+add(scale_image)。"""
    return _img(image) * mult + add


def invert_image(image):
    """グレー反転 1-image(invert_image)。"""
    return 1.0 - _img(image)
