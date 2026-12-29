import numpy as np

import fullseye as fs
from imgmetrics import D65_WHITE, rgb_to_xyz, xyz_to_lab
from speed3_support import assert_same, outcome


def old_impl(rgb, white=D65_WHITE):
    if (len(rgb) if isinstance(rgb, (list, tuple)) else np.asarray(rgb).size) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("rgb_to_lab: rgb is empty — pass at least one element")
    return xyz_to_lab(rgb_to_xyz(rgb), white=white)


def test_rgb_to_lab_matches_original():
    rng = np.random.default_rng(1482)
    for i in range(224):
        shape = (79 + i % 13, 67 + i % 11, 3) if i < 96 else (1 + i % 27, 1 + i % 31, 3)
        rgb = rng.integers(0, 256, shape, dtype=np.uint8)
        mode = i % 8
        if mode == 0:
            rgb = np.resize(np.arange(256, dtype=np.uint8), shape)
        elif mode == 1:
            rgb = rgb[::-1, ::-1, ::-1]
        elif mode == 2:
            rgb = np.asfortranarray(rgb)
        elif mode == 3:
            rgb = rgb.reshape(-1, 3)
        elif mode == 4:
            rgb = rgb.astype(np.uint16) * 257
        elif mode == 5:
            rgb = rgb.astype(np.float64) / 255.0
        if i % 11 == 0:
            rgb.flags.writeable = False
        white = (0.96422, 1.0, .82521) if i % 3 else D65_WHITE
        assert_same(outcome(fs.rgb_to_lab, rgb, white), outcome(old_impl, rgb, white), i)

    byte = rng.integers(0, 256, (67, 75, 3), dtype=np.uint8)
    extra = ((byte[:0], D65_WHITE), (byte[..., :2], D65_WHITE), (np.nan, D65_WHITE),
             (byte, (1.0, 0.0, 1.0)), (byte, (1.0, 1.0)), (byte, (np.nan, 1.0, 1.0)),
             (np.ma.array(byte, mask=byte == 0), D65_WHITE), ([1.0, 0.2, 0.0], D65_WHITE))
    for i, (rgb, white) in enumerate(extra):
        assert_same(outcome(fs.rgb_to_lab, rgb, white), outcome(old_impl, rgb, white), ("extra", i))


def test_rgb_to_lab_preserves_order_on_fortran_batches():
    rgb = np.empty((2, 2, 1024, 3), dtype=np.uint8, order="F")
    rgb[...] = (1, 128, 1)
    expected = old_impl(rgb)
    actual = fs.rgb_to_lab(rgb)
    assert_same(actual, expected, "Fortran RGB batch")
    assert actual.flags.c_contiguous == expected.flags.c_contiguous
    assert actual.flags.f_contiguous == expected.flags.f_contiguous
