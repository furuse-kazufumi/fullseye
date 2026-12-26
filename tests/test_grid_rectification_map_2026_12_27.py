"""Truth: linear interpolation reproduces an affine distortion exactly, at every output pixel."""
import numpy as np
import mosaic as mo


def test_affine_distortion_on_a_non_square_picture():
    H, W = 37, 53
    r, c = np.meshgrid(np.linspace(0, H - 1, 6), np.linspace(0, W - 1, 6), indexing="ij")
    f = lambda r, c: 3 + 0.9 * r + 0.05 * c
    g = lambda r, c: 7 - 0.02 * r + 0.8 * c
    m = mo.gen_grid_rectification_map(f(r, c), g(r, c), (H, W))
    R, C = np.mgrid[:H, :W]
    assert np.abs(m["row_map"] - f(R, C)).max() < 1e-9
    assert np.abs(m["col_map"] - g(R, C)).max() < 1e-9


def test_missing_mark_gives_nan_not_pixel_zero():
    r, c = np.meshgrid(np.linspace(0, 40, 5), np.linspace(0, 40, 5), indexing="ij")
    r = r.copy(); r[2, 2] = np.nan
    m = mo.gen_grid_rectification_map(r, c, (41, 41))["row_map"]
    assert np.isnan(m[20, 20]) and m[5, 5] == 5
