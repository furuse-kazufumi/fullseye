"""Truth: tile positions written down by hand; the other two settings must announce that they do nothing."""
import warnings
import numpy as np
import pytest
import color_pca as cp
import image_channels as ic
import mosaic as mo


def test_tile_order():
    im = np.stack([np.full((2, 3), k) for k in range(1, 6)], -1)
    corner = lambda **kw: ic.tile_channels(im, 2, **kw)[::2, ::3].tolist()
    assert corner() == corner(mode="horizontal") == [[1, 2], [3, 4], [5, 0]]
    assert corner(mode="vertical") == [[1, 4], [2, 5], [3, 0]]
    with pytest.raises(ValueError, match="mode"):
        ic.tile_channels(im, 2, "nonsense")


def test_settings_without_effect_warn():
    im = np.random.default_rng(0).random((12, 12)); hole = np.zeros((12, 12), bool); hole[5:7, 5:7] = True
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        cp.inpainting_texture(im, hole)
    with pytest.warns(RuntimeWarning, match="no effect"):
        cp.inpainting_texture(im, hole, patch=9)
    with pytest.warns(RuntimeWarning, match="planar"):
        mo.gen_spherical_mosaic([im], [np.eye(3)])
