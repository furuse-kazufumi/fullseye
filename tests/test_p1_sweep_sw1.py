"""P1 sweep regression checks / P1 スイープの入口契約回帰試験。"""

import numpy as np
import pytest

import carlabridge
import curvature3d
import drivecrossing
import drivettc
import feat_shot
import feat_spin
import glassmirror
import mathestimation
import mathnumerics
import mathops
import measuring1d
import moirealign
import omni360
import pegfail
import pegsym
import range_image
import sdf_ops
import segeval
import shapestats
import spherical_proj
import symrender
import varmodel


def test_integer_parameters_reject_fractional_values_and_keep_integral_floats():
    """Fractional counts fail closed while integral floats retain the old contract."""
    with pytest.raises(ValueError):
        carlabridge.carla_intrinsics(90.0, 16.5, 8)
    assert carlabridge.carla_intrinsics(90.0, 16.0, 8.0).shape == (3, 3)

    points = np.random.default_rng(0).normal(size=(12, 3))
    with pytest.raises(ValueError):
        curvature3d.estimate_normals(points, k=4.5)
    assert curvature3d.estimate_normals(points, k=4.0).shape == points.shape

    signal = np.sin(np.linspace(0.0, 2.0 * np.pi, 32, endpoint=False))
    with pytest.raises(ValueError):
        drivecrossing.lamp_pair_phase(signal, -signal, 30.0, pad=2.5)
    assert drivecrossing.lamp_pair_phase(signal, -signal, 30.0, pad=2.0)["frequency"] >= 0.0

    with pytest.raises(ValueError):
        drivettc.label_extent(np.array([[0, 1]]), 1.5)
    assert drivettc.label_extent(np.array([[0, 1]]), 1.0)["n"] == 1

    with pytest.raises(ValueError):
        glassmirror.metal_mirror_rgb(samples=10.5)
    assert glassmirror.metal_mirror_rgb(samples=10.0).shape == (3,)

    with pytest.raises(ValueError):
        mathnumerics.gauss_quadrature(3.5)
    assert mathnumerics.gauss_quadrature(3.0)["nodes"].size == 3

    with pytest.raises(ValueError):
        mathops.wave_mode_frequencies(count=3.5)
    assert mathops.wave_mode_frequencies(count=3.0).size == 3

    with pytest.raises(ValueError):
        moirealign.moire_phase_crlb(n_rows=8.5)
    assert moirealign.moire_phase_crlb(n_rows=8.0)["n_pixels"] > 0

    with pytest.raises(ValueError):
        omni360.s_psnr(np.zeros((2, 2)), np.zeros((2, 2)), n=10.5)
    assert np.isinf(omni360.s_psnr(np.zeros((2, 2)), np.zeros((2, 2)), n=10.0))

    with pytest.raises(ValueError):
        pegfail.insertion_stall_detect(np.arange(8.0), window=2.5)
    assert pegfail.insertion_stall_detect(np.arange(8.0), window=2.0)["window"] == 2

    with pytest.raises(ValueError):
        pegsym.search_expected_tries(3, 0.1, estimate_sigma=np.inf)
    assert pegsym.search_expected_tries(3, 0.1, estimate_sigma=0.1)["expected_with_estimate"] > 0.0

    with pytest.raises(ValueError):
        spherical_proj.project_spherical(np.array([[1.0, 0.0, 0.0]]), h_res=16.5)
    assert spherical_proj.project_spherical(np.array([[1.0, 0.0, 0.0]]), h_res=16.0).shape == (64, 16)

    with pytest.raises(ValueError):
        segeval.seg_confusion_table(np.array([[0]]), np.array([[0]]), background=0.5)


def test_physical_parameters_reject_nonfinite_values():
    """Physical scalars reject NaN/Inf at the public boundary / 物理量を入口で有限値に限定する。"""
    with pytest.raises(ValueError):
        feat_shot.iss_keypoints(np.zeros((3, 3)), radius=np.nan)
    with pytest.raises(ValueError):
        feat_shot.register_shot(np.zeros((3, 3)), np.zeros((3, 3)), radius=np.inf)
    with pytest.raises(ValueError):
        feat_spin.register_spin(np.zeros((3, 3)), np.zeros((3, 3)), support_radius=np.nan)
    with pytest.raises(ValueError):
        mathestimation.hist_distance([1.0, 2.0], [1.0, 2.0], eps=np.nan)
    with pytest.raises(ValueError):
        mathops.ifs_similarity_dimension(tol=np.inf)
    with pytest.raises(ValueError):
        mathops.wave_grating_orders(orders=[-1.0, 1.5])
    with pytest.raises(ValueError):
        measuring1d.gen_measure_arc(4.0, 4.0, np.inf, 0.0, 1.0, 1.0, (16, 16))
    with pytest.raises(ValueError):
        omni360.s_psnr(np.zeros((2, 2)), np.zeros((2, 2)), data_range=np.nan)
    with pytest.raises(ValueError):
        drivettc.ttc_from_flow(np.ones((2, 2)), np.zeros((2, 2)), np.nan, foe=(0.0, 0.0))
    with pytest.raises(ValueError):
        drivettc.ttc_from_flow(np.ones((2, 2)), np.zeros((2, 2)), 1.0,
                               foe=(0.0, 0.0), at_first_frame=2.5)
    with pytest.raises(ValueError):
        drivettc.ttc_from_range(np.inf, 1.0)
    with pytest.raises(ValueError):
        range_image.occlusion_edges(np.ones((3, 3)), rel_thresh=np.nan)
    with pytest.raises(ValueError):
        sdf_ops.sdf_smooth_union(np.zeros(2), np.ones(2), np.inf)
    with pytest.raises(ValueError):
        shapestats.shape_perturb(np.zeros((4, 3)), amplitude=np.nan)
    with pytest.raises(ValueError):
        shapestats.shape_synth_family(n_shapes=2, n_points=4, mode_scale=np.nan)
    with pytest.raises(ValueError):
        spherical_proj.project_spherical(np.array([[1.0, 0.0, 0.0]]), v_fov=(np.nan, 10.0))
    with pytest.raises(ValueError):
        symrender.capture_degrade(np.ones((2, 2)), seed=np.inf)
    with pytest.raises(ValueError):
        varmodel.varmodel_fit(np.ones((3, 2, 2)), chunk=np.inf)


def test_zero_and_positive_boundary_contracts_remain_explicit():
    """Zero is allowed only where the operator documents a boundary value."""
    assert measuring1d.gen_measure_arc(4.0, 4.0, 0.0, 0.0, 1.0, 1.0, (16, 16))["spacing"] == 0.0
    assert drivettc.ttc_from_range(0.0, 1.0) == 0.0
    assert np.array_equal(sdf_ops.sdf_smooth_union(np.array([0.0]), np.array([1.0]), 1.0), np.array([0.0]))
