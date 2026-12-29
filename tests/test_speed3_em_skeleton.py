import numpy as np
from scipy import ndimage

import fullseye as fs
from backends_regions2 import _as_mask, _em_simple_lut
from speed3_support import assert_same, check_registry, legacy_registry, region_cases


def old_impl(v, a, b):
    x = _as_mask(v).astype(bool)
    if not x.any():
        return np.zeros(x.shape, np.float64)
    lut = _em_simple_lut()
    cross = np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], dtype=bool)
    # 環順 (N,NE,E,SE,S,SW,W,NW) の (dy, dx)
    offs = [(-1, 0), (-1, 1), (0, 1), (1, 1),
            (1, 0), (1, -1), (0, -1), (-1, -1)]

    def shifted(arr, dy, dx):
        """value[P] = arr[P + (dy,dx)](外は背景=False)。"""
        p = np.zeros((arr.shape[0] + 2, arr.shape[1] + 2), dtype=arr.dtype)
        p[1:-1, 1:-1] = arr
        return p[1 + dy:1 + dy + arr.shape[0], 1 + dx:1 + dx + arr.shape[1]]

    while True:
        interior = ndimage.binary_erosion(x, structure=cross, border_value=0)
        code = np.zeros(x.shape, dtype=np.int64)
        for k, (dy, dx) in enumerate(offs):
            code |= shifted(x, dy, dx).astype(np.int64) << k
        simple = lut[code]
        perfect = np.zeros_like(x)
        for k in (0, 2, 4, 6):                       # 強(4)方向のみ
            dy, dx = offs[k]
            oy, ox = offs[(k + 4) % 8]
            perfect |= shifted(interior, dy, dx) & ~shifted(x, oy, ox)
        delete = x & ~interior & simple & perfect
        if not delete.any():
            break
        x = x & ~delete
    return x.astype(np.float64)


def test_em_skeleton_matches_original():
    check_registry("em_skeleton", old_impl, region_cases())


def test_em_skeleton_preserves_order_on_fortran_masks():
    for height in (1, 3):
        mask = np.zeros((128, 128), dtype=bool, order="F")
        mask[11:11 + height, 19:22] = True
        with legacy_registry("em_skeleton", old_impl):
            expected = fs.apply(mask, "em_skeleton", fast=False, on_error="raise")
        actual = fs.apply(mask, "em_skeleton", fast=False, on_error="raise")
        assert_same(actual, expected, height)
        assert actual.flags.c_contiguous == expected.flags.c_contiguous
        assert actual.flags.f_contiguous == expected.flags.f_contiguous
