"""P1 sweep regressions for fractional counts and non-finite physical inputs.

P1 探針で見つかった入力契約を、各修正モジュールの代表 op と正常系で固定する。
"""
from __future__ import annotations

import numpy as np
import pytest


def test_bspline_and_conngraph_integer_contracts():
    from bspline_surf import fit_bspline_curve
    from conngraph import reservoir_encode

    pts = np.column_stack([np.linspace(0.0, 1.0, 8), np.linspace(0.0, 1.0, 8) ** 2])
    with pytest.raises(ValueError, match="integer"):
        fit_bspline_curve(pts, k=2.5)
    assert len(fit_bspline_curve(pts, k=2)) == 3

    W = np.eye(2)
    X = np.ones((4, 2))
    with pytest.raises(ValueError, match="integer"):
        reservoir_encode(W, X, steps=2.5)
    assert reservoir_encode(W, X, steps=2).shape == (4, 2)


def test_dem_and_terrain_numeric_contracts():
    from demops import dem_aspect
    from terrain import elevation_step_edges, elevation_traversability, foothold_score, ground_plane

    dem = np.arange(25.0).reshape(5, 5)
    with pytest.raises(ValueError, match="finite"):
        dem_aspect(dem, 1.0, flat_tol=np.nan)
    assert dem_aspect(dem, 1.0).shape == dem.shape

    grid = np.zeros((5, 5), dtype=float)
    with pytest.raises(ValueError, match="finite"):
        elevation_step_edges(grid, min_rise=np.inf)
    with pytest.raises(ValueError, match="finite"):
        elevation_traversability(grid, cell=np.nan)
    with pytest.raises(ValueError, match="integer"):
        foothold_score(grid, window=2.5)
    with pytest.raises(ValueError, match="integer"):
        ground_plane(grid, iters=2.5)
    assert foothold_score(grid).shape == grid.shape


def test_drive_and_noise_seed_contracts():
    from drivedecide import flash_frequency
    from drivejapan import osm_synthetic
    from driveterrain import fbm_params, material_params, perlin2, terrain_params

    with pytest.raises(ValueError, match="integer"):
        flash_frequency(np.sin(np.linspace(0, 4 * np.pi, 32)), 30.0, pad=2.5)
    assert "frequency" in flash_frequency(np.sin(np.linspace(0, 4 * np.pi, 32)), 30.0, pad=2)
    with pytest.raises(ValueError, match="integer"):
        osm_synthetic(n=2.5)
    with pytest.raises(ValueError, match="非有限"):
        osm_synthetic(origin=(np.nan, 139.0))
    assert "<node " in osm_synthetic(n=2)

    for fn, kwargs in (
        (perlin2, {"x": 0.0, "y": 0.0}),
        (fbm_params, {}),
        (terrain_params, {}),
        (material_params, {}),
    ):
        with pytest.raises(ValueError, match="integer"):
            fn(seed=2.5, **kwargs)
    assert np.isfinite(perlin2(0.0, 0.0)["value"])
    assert fbm_params(seed=2)["seed"] == 2


def test_edges_fly_gicp_and_measure_integer_contracts():
    from edges3d import gradient3d, log_zero_crossings
    from flyvision import fly_hex_quantize
    from gicp import estimate_covariances
    from measure import fit_curve_principal_axis

    vol = np.zeros((5, 5, 5), dtype=float)
    with pytest.raises(ValueError, match="finite"):
        gradient3d(vol, sigma=np.inf)
    with pytest.raises(ValueError, match="finite"):
        log_zero_crossings(vol, sigma=np.nan)
    gmag, gvec = gradient3d(vol, sigma=0.0)
    assert gmag.shape == vol.shape and gvec.shape == vol.shape + (3,)
    with pytest.raises(ValueError, match="integer"):
        fly_hex_quantize(np.ones(8), bits=2.5)
    assert fly_hex_quantize(np.ones(8), bits=2).shape == (8,)

    points = np.array([[i, (i * i) % 5, 0.1 * i] for i in range(8)], dtype=float)
    with pytest.raises(ValueError, match="integer"):
        estimate_covariances(points, k=2.5)
    assert estimate_covariances(points, k=4).shape == (8, 3, 3)
    planar_points = points[:, :2]
    with pytest.raises(ValueError, match="integer"):
        fit_curve_principal_axis(planar_points, degree=2.5)
    assert fit_curve_principal_axis(planar_points, degree=2)["axes"].shape == (2, 2)


def test_geometry_finish_motion_and_occupancy_contracts():
    from lenstol import tolerance_compensators
    from mathgeometry import geodesic_heat_grid, nurbs_curve
    from metalfinish import tangent_field
    from motion_seg3d import segment_rigid_motions
    from occupancy import esdf, occupancy_grid

    with pytest.raises(ValueError, match="integer"):
        tolerance_compensators(iterations=2.5)
    assert tolerance_compensators(iterations=2)["iterations"] == 2

    mask = np.ones((4, 4), dtype=bool)
    with pytest.raises(ValueError, match="非有限"):
        geodesic_heat_grid(mask, spacing=np.nan)
    controls = np.array([[0.0, 0.0], [0.5, 1.0], [1.0, 0.0], [1.5, 1.0]])
    with pytest.raises(ValueError, match="integer"):
        nurbs_curve(controls, degree=2.5)
    assert nurbs_curve(controls, degree=2, n=8)["points"].shape == (8, 2)

    with pytest.raises(ValueError, match="integer"):
        tangent_field((4.5, 4))
    assert tangent_field((4, 4)).shape == (4, 4, 3)

    pts = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0],
                    [1.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 0.0, 1.0]])
    with pytest.raises(ValueError, match="integer"):
        segment_rigid_motions(pts, pts, 0.1, max_bodies=1.5)
    assert "labels" in segment_rigid_motions(pts, pts, 0.1, n_iter=1, k_sample=3)

    bounds = ((0.0, 1.0), (0.0, 1.0), (0.0, 1.0))
    with pytest.raises(ValueError, match="integer"):
        occupancy_grid(pts, bounds, (2, 2, 2), chunk=2.5)
    assert occupancy_grid(pts, bounds, (2, 2, 2), chunk=2).shape == (2, 2, 2)
    with pytest.raises(ValueError, match="非有限"):
        esdf(np.zeros((3, 3), dtype=float), voxel_size=np.inf)


def test_pegsim_piv_plsim_and_segmentation_contracts():
    from pegsim import peg_measure_overlay
    from pivops import piv_error_stats, piv_line_integral_convolution, piv_quiver
    from plsim import pl_image_simulate
    from segmentation import check_difference, class_2dim_unsup, expand_gray, regiongrowing_n

    rgb = np.zeros((80, 80, 3), dtype=np.uint8)
    uv = np.array([[40.0, 40.0]])
    with pytest.raises(ValueError, match="integer"):
        peg_measure_overlay(rgb, uv, uv, size=2.5)
    assert peg_measure_overlay(rgb, uv, uv, size=2, zoom=2, crop=10).dtype == np.uint8

    flow = np.ones((2, 16, 16), dtype=float)
    with pytest.raises(ValueError, match="integer"):
        piv_error_stats(flow, flow, trim=1.5)
    with pytest.raises(ValueError, match="integer"):
        piv_line_integral_convolution(flow, length=2.5)
    with pytest.raises(ValueError, match="integer"):
        piv_quiver(flow, upsample=2.5)
    assert piv_error_stats(flow, flow, trim=1)["rms"] == 0.0

    with pytest.raises(ValueError, match="integer"):
        pl_image_simulate(np.ones((4, 4)), seed=2.5)
    assert pl_image_simulate(np.ones((4, 4)), seed=2).shape == (4, 4)

    image = np.zeros((4, 4), dtype=float)
    with pytest.raises(ValueError, match="finite"):
        check_difference(image, image, tol=np.nan)
    with pytest.raises(ValueError, match="integer"):
        class_2dim_unsup(image, image, n_clusters=2.5)
    with pytest.raises(ValueError, match="finite"):
        expand_gray(image, np.ones_like(image, bool), tol=np.inf)
    with pytest.raises(ValueError, match="integer"):
        regiongrowing_n(image, min_size=1.5)


def test_segcontour_segment3d_semsim_tacslip_and_visualhull_contracts():
    from segcontour import gvf_field
    from segment3d import euclidean_cluster, region_growing
    from semsim import sem_line_profile, sem_render, sem_yield_curve
    from tacslip import slip_entropy
    from visualhull import synthesize_silhouette

    image = np.zeros((8, 8), dtype=float)
    with pytest.raises(ValueError, match="integer"):
        gvf_field(image, n_iter=2.5)
    assert gvf_field(image, n_iter=1)["u"].shape == image.shape

    points = np.array([[0.0, 0.0, 0.0], [0.1, 0.0, 0.0], [0.0, 0.1, 0.0], [0.1, 0.1, 0.0]])
    with pytest.raises(ValueError, match="finite"):
        euclidean_cluster(points, tol=np.inf)
    with pytest.raises(ValueError, match="integer"):
        region_growing(points, k=2.5)
    assert euclidean_cluster(points, tol=0.2, min_size=1).shape == (4,)

    with pytest.raises(ValueError, match="integer"):
        sem_render(np.zeros((8, 8)), seed=2.5)
    assert sem_render(np.zeros((8, 8)), seed=2).shape == (8, 8)
    with pytest.raises(ValueError, match="integer"):
        sem_yield_curve(energies_kev=[0.5, 1.0, 2.0], n_electrons=2.5)
    with pytest.raises(ValueError, match="integer"):
        sem_line_profile(x_half_range_nm=2.0, x_step_nm=2.0, electrons_per_point=2.5)

    with pytest.raises(ValueError, match="integer"):
        slip_entropy(np.ones(8), bins=4.5)
    assert 0.0 <= slip_entropy(np.ones(8), bins=4) <= 1.0

    K = np.array([[10.0, 0.0, 4.0], [0.0, 10.0, 4.0], [0.0, 0.0, 1.0]])
    R = np.eye(3)
    t = np.array([0.0, 0.0, 3.0])
    with pytest.raises(ValueError, match="非有限"):
        synthesize_silhouette([[np.nan, 0.0, 0.0]], K, R, t, (8, 8))
    out = synthesize_silhouette([[0.0, 0.0, 0.0], [0.1, 0.0, 0.0], [0.0, 0.1, 0.0]], K, R, t, (8, 8))
    assert out.shape == (8, 8) and out.dtype == bool
