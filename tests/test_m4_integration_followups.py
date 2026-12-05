"""Regression tests for the M4 integration follow-ups."""

import math

import numpy as np
import pytest


def test_filter_by_volume_keeps_fractional_threshold_semantics():
    import regionprops3d

    vol = np.zeros((1, 1, 7), dtype=bool)
    vol[0, 0, 0:2] = True
    vol[0, 0, 3:6] = True
    kept = regionprops3d.filter_by_volume(vol, min_voxels=2.5, connectivity=6)
    assert int(kept.sum()) == 3
    with pytest.raises(ValueError):
        regionprops3d.filter_by_volume(vol, min_voxels=math.nan)
    with pytest.raises(ValueError):
        regionprops3d.filter_by_volume(vol, min_voxels=math.inf)


def test_graycode_threshold_must_be_finite_but_need_not_be_normalized():
    import fringe

    bits = np.array([[[0.0, 0.0, 3.0, 3.0]], [[0.0, 3.0, 0.0, 3.0]]])
    out = fringe.graycode_decode(bits, thresh=2.5)
    assert out.shape == (1, 4)
    with pytest.raises(ValueError):
        fringe.graycode_decode(bits, thresh=math.nan)
    with pytest.raises(ValueError):
        fringe.graycode_decode(bits, thresh=-math.inf)


def test_pixel_shapes_and_iteration_counts_do_not_truncate_fractions():
    import medial
    import residue
    import surfacelib

    for fn in (
        surfacelib.corrosion_mask,
        surfacelib.metallic_flake_normals,
        surfacelib.weave_normals,
        surfacelib.wood_grain,
    ):
        with pytest.raises(ValueError):
            fn((4.5, 4))

    volume = np.zeros((5, 5, 5), dtype=bool)
    with pytest.raises(ValueError):
        medial.skeleton_prune3d(volume, length=1.5)
    with pytest.raises(ValueError):
        medial.skeleton_branches3d(volume, min_length=1.5)

    image = np.zeros((8, 8), dtype=float)
    with pytest.raises(ValueError):
        residue.crt_displacement(image, image, refine=1.5)


def test_boolean_and_continuous_followup_inputs_are_fail_closed():
    import hdrfusion
    import lensopt

    image = np.ones((2, 2), dtype=float)
    with pytest.raises(ValueError):
        hdrfusion.hdr_radiance_error(image, image, fit_scale=math.nan)
    with pytest.raises(ValueError):
        hdrfusion.hdr_radiance_error(image, image, fit_scale=math.inf)

    result = lensopt.bend_singlet(shape_factor=2.5)
    assert math.isfinite(result["rms_spot"])
