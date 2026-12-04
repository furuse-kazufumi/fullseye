"""Regression checks for the SW3 P1 contract sweep."""

import math

import numpy as np
import pytest

import ballistics
import ballworld
import converge
import depth_bilateral
import driveinf
import fiberoptics
import granular
import image_gray
import lidarsim
import materials
import measure3d
import mvimage
import mvstereo
import optscene
import pcl_augment
import pcl_filter
import perpetual
import printpath
import recon3d
import render3d
import roverslip
import spc
import spectralrad
import tactorque
import textregion


def test_ballistics_rejects_nonfinite_physics_and_fractional_count():
    assert ballistics.apex_sequence(1.0, 0.5, 2.0).shape == (3,)
    with pytest.raises(ValueError):
        ballistics.apex_sequence(1.0, 0.5, 2.5)
    with pytest.raises(ValueError):
        ballistics.apex_sequence(math.nan, 0.5, 2)
    with pytest.raises(ValueError):
        ballistics.ball_params(radius=math.inf)


def test_ballworld_rejects_nonfinite_dimensions_and_preserves_mesh():
    assert ballworld.icosphere(1.0, 1.0)[0].shape[1] == 3
    with pytest.raises(ValueError):
        ballworld.icosphere(math.nan, 1)
    with pytest.raises(ValueError):
        ballworld.table_params(length=math.inf)


def test_converge_rejects_fractional_batch():
    rec = converge.mc_sequential_mean("pi", tol=0.5, batch=8.0, max_samples=64)
    assert rec["n_samples"] >= 16
    with pytest.raises(ValueError):
        converge.mc_sequential_mean("pi", tol=0.5, batch=2.5, max_samples=64)


def test_depth_bilateral_rejects_fractional_chunk():
    d = np.ones((5, 5))
    assert depth_bilateral.bilateral_filter_depth(d, 1.0, 1.0, chunk=2.0).shape == d.shape
    assert depth_bilateral.joint_bilateral(d, d, 1.0, 1.0, chunk=2.0).shape == d.shape
    with pytest.raises(ValueError):
        depth_bilateral.bilateral_filter_depth(d, 1.0, 1.0, chunk=2.5)
    with pytest.raises(ValueError):
        depth_bilateral.joint_bilateral(d, d, 1.0, 1.0, chunk=math.inf)


def test_driveinf_indices_and_tile_parameters_are_strict():
    assert driveinf.tile_hash(1.0, 2, 3, 0) == driveinf.tile_hash(1, 2, 3, 0)
    assert driveinf.pose_normalize(0.0, 0, 1.0, 2.0, 10.0)[0] == 0
    assert driveinf.tile_params(cells=8.0)["cells"] == 8
    with pytest.raises(ValueError):
        driveinf.tile_hash(1.5, 2, 3)
    with pytest.raises(ValueError):
        driveinf.pose_normalize(0, 0, 1.0, 2.0, math.nan)
    with pytest.raises(ValueError):
        driveinf.tile_params(cells=2.5)
    with pytest.raises(ValueError):
        driveinf.tile_params(tile=math.inf)


def test_fiberoptics_rejects_fractional_n_points():
    out = fiberoptics.material_group_index("SILICA", 1549.0, 1551.0, 3.0)
    assert out.shape == (3, 2)
    with pytest.raises(ValueError):
        fiberoptics.material_group_index("SILICA", 1549.0, 1551.0, 2.5)
    with pytest.raises(ValueError):
        fiberoptics.material_gvd("SILICA", 1549.0, 1551.0, math.inf)


def test_granular_counts_are_strict():
    out = granular.heap_synth_cone(30.0, 12.0, margin_px=2.0, supersample=2.0)
    assert out["side"].ndim == 2
    with pytest.raises(ValueError):
        granular.heap_synth_cone(30.0, 12.0, margin_px=2.5)
    with pytest.raises(ValueError):
        granular.spheres_to_silhouette([[0, 0, 0]], 1.0, 1.0, 3.0, 3.0, supersample=math.nan)


def test_gray_histo_rejects_fractional_bins():
    out = image_gray.gray_histo(np.full((3, 3), 0.5), bins=4.0)
    assert out["absolute"].sum() == 9
    with pytest.raises(ValueError):
        image_gray.gray_histo(np.full((3, 3), 0.5), bins=4.5)


def test_lidar_spec_rejects_fractional_beams_and_nonfinite_fov():
    assert lidarsim.lidar_spec(n_beams=4.0, azimuth_res_deg=90.0)["n_beams"] == 4
    with pytest.raises(ValueError):
        lidarsim.lidar_spec(n_beams=4.5)
    with pytest.raises(ValueError):
        lidarsim.lidar_spec(v_fov_deg=(math.nan, 15.0))


def test_material_grid_counts_are_strict():
    assert materials.material_dispersion("N-BK7", 500.0, 600.0, 3.0).shape == (3, 2)
    with pytest.raises(ValueError):
        materials.material_absorption("SI", 1000.0, 1100.0, 2.5)
    with pytest.raises(ValueError):
        materials.material_xray_attenuation("CU", 10.0, 20.0, math.inf)


def test_measurement_and_mvimage_integer_parameters_are_strict():
    x, y = np.meshgrid(np.linspace(0, 10, 4), np.linspace(0, 1, 3))
    p = np.column_stack([x.ravel(), y.ravel(), 0.1 * x.ravel() + 0.2 * y.ravel()])
    assert measure3d.fit_surface_principal_axes(p, degree=1.0)["coefficients"].size == 3
    with pytest.raises(ValueError):
        measure3d.fit_surface_principal_axes(p, degree=1.5)
    assert mvimage.points_lepetit(np.zeros((16, 16)), radius=3.0).shape[1] == 2
    with pytest.raises(ValueError):
        mvimage.points_lepetit(np.zeros((16, 16)), radius=3.5)


def test_mvstereo_rejects_nonfinite_penalties_and_count():
    left = np.zeros((8, 16))
    right = np.zeros_like(left)
    with pytest.raises(ValueError):
        mvstereo.binocular_disparity_ms(left, right, max_disp=4.5)
    with pytest.raises(ValueError):
        mvstereo.binocular_disparity_ms(left, right, max_disp=4, P1=math.nan)
    with pytest.raises(ValueError):
        mvstereo.binocular_distance_ms(left, right, 100.0, 0.1, max_disp=math.inf)


def test_optscene_counts_are_strict():
    assert optscene.light_spec(n=4.0)["emitters"].shape == (4, 3)
    assert optscene.sensor_spec(bit_depth=8.0)["bit_depth"] == 8
    with pytest.raises(ValueError):
        optscene.light_spec(n=4.5)
    with pytest.raises(ValueError):
        optscene.sensor_spec(bit_depth=8.5)
    with pytest.raises(ValueError):
        optscene.sensor_capture(np.ones((2, 2)), bit_depth=math.inf)


def test_pcl_augment_rejects_fractional_seed_and_nonfinite_angle():
    points = np.zeros((4, 3))
    assert pcl_augment.jitter(points, 0.0, seed=2.0).shape == points.shape
    with pytest.raises(ValueError):
        pcl_augment.jitter(points, 0.0, seed=2.5)
    with pytest.raises(ValueError):
        pcl_augment.random_rotation(points, max_angle=math.nan)


def test_pcl_filter_rejects_fractional_counts_and_nonfinite_sizes():
    points = np.arange(12, dtype=float).reshape(4, 3)
    assert pcl_filter.statistical_outlier_removal(points, k=2.0)[0].shape[1] == 3
    with pytest.raises(ValueError):
        pcl_filter.statistical_outlier_removal(points, k=2.5)
    with pytest.raises(ValueError):
        pcl_filter.mls_smooth(points, radius=math.nan)
    with pytest.raises(ValueError):
        pcl_filter.voxel_grid_downsample(points, voxel_size=math.inf)


def test_perpetual_rejects_nonfinite_ratio():
    assert perpetual.perpetual_chaos_game(points=100, size=32, sub=1).shape == (32, 32, 3)
    with pytest.raises(ValueError):
        perpetual.perpetual_chaos_game(points=100, size=32, ratio=math.nan)
    with pytest.raises(ValueError):
        perpetual.perpetual_chaos_game(points=100, size=32, ratio=math.inf)


def test_printpath_rejects_fractional_levels():
    with pytest.raises(ValueError):
        printpath.hatch_field(np.full((8, 8), 0.5), levels=2.5)


def test_reconstruction_and_render_counts_are_strict():
    points = np.array([[x, y, z] for x in (0.0, 1.0) for y in (0.0, 1.0) for z in (0.0, 1.0)])
    with pytest.raises(ValueError):
        recon3d.alpha_shape_boundary(points, math.nan)
    assert render3d.geodesic_dome(frequency=2.0, radius=1.0)[0].shape[1] == 3
    with pytest.raises(ValueError):
        render3d.geodesic_dome(frequency=2.5)


def test_roverslip_rejects_nonfinite_smoothing():
    x = np.linspace(0.0, 1.0, 10)
    y = 0.2 * x + 0.01
    assert roverslip.slip_quantile_fit(x, y, n_knots=4.0, iters=2, calibrate=0.0)["n"] == 10
    with pytest.raises(ValueError):
        roverslip.slip_quantile_fit(x, y, n_knots=4.5, calibrate=0.0)
    with pytest.raises(ValueError):
        roverslip.slip_quantile_fit(x, y, smooth=math.inf, calibrate=0.0)


def test_spc_rejects_infinite_threshold():
    data = np.arange(12, dtype=float).reshape(6, 2)
    assert spc.spc_mt_distance(data, threshold=3.0)["threshold"] == 3.0
    with pytest.raises(ValueError):
        spc.spc_mt_distance(data, threshold=math.inf)


def test_spectral_grids_reject_fractional_counts():
    assert spectralrad.blackbody_spectrum(n_points=3.0).shape == (3, 2)
    with pytest.raises(ValueError):
        spectralrad.cie_illuminant_a(n_points=3.5)
    with pytest.raises(ValueError):
        spectralrad.led_spectrum(n_points=math.inf)


def test_tactorque_rejects_nonfinite_moment_and_fractional_subgrid():
    X, Y = np.meshgrid(np.linspace(-0.1, 0.1, 3), np.linspace(-0.1, 0.1, 3))
    assert np.isfinite(tactorque.punch_pressure(X, Y, 1.0, P=1.0, sub=2.0)).all()
    with pytest.raises(ValueError):
        tactorque.punch_pressure(X, Y, 1.0, P=1.0, M1=(math.nan, 0.0))
    with pytest.raises(ValueError):
        tactorque.punch_pressure(X, Y, 1.0, P=1.0, sub=2.5)


def test_textregion_rejects_nonfinite_sigma_and_candidate_ratio():
    image = np.zeros((12, 12), dtype=float)
    with pytest.raises(ValueError):
        textregion.swt_map(image, sigma=math.nan)
    with pytest.raises(ValueError):
        textregion.text_candidates(np.ones((4, 4)), max_var_ratio=math.inf)
