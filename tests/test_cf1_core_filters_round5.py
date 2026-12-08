"""Regression tests for CF1 core filter boundary fixes."""

import numpy as np
import pytest

import annotate
import color_pca
import filters_arith
import filters_freq
import final_genuine
import fit_transform
import glyphops
import imagemorph
import motion
import morph_minkowski
import regions_setops
import terrain
import transforms
import visualhull


def test_cf1_gaussian_boundaries_and_normal_path():
    expected = np.array([[0.25, 0.25], [0.25, 0.25]])
    np.testing.assert_array_equal(filters_freq.gen_gauss_filter(0.0, size=2), expected)
    assert filters_freq.gen_gauss_filter(0.0).shape == (1, 1)

    sigma = 1.0
    axis = np.arange(3) - 1.0
    old = np.exp(-(axis[:, None] ** 2 + axis[None, :] ** 2) / (2 * sigma * sigma))
    old /= old.sum()
    np.testing.assert_array_equal(filters_freq.gen_gauss_filter(sigma, size=3), old)

    old_x = np.linspace(-4 * sigma, 4 * sigma, 5)
    old_density = np.exp(-old_x ** 2 / (2 * sigma ** 2)) / (np.sqrt(2 * np.pi) * sigma)
    np.testing.assert_array_equal(filters_freq.gauss_distribution(sigma, n=5), old_density)
    np.testing.assert_array_equal(
        filters_freq.gen_gauss_filter(1e-300, size=3),
        np.array([[0.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 0.0]]),
    )
    for bad in (-1.0, np.nan, np.inf):
        with pytest.raises(ValueError):
            filters_freq.gen_gauss_filter(bad, size=3)
    for bad in (0.0, -1.0, 1e-320):
        with pytest.raises(ValueError):
            filters_freq.gauss_distribution(bad, n=5)
    with pytest.raises(ValueError):
        filters_freq.gauss_distribution(1.0, n=1)


def test_cf2_sp_distribution_is_a_probability_distribution():
    p_salt, p_pepper, n = 0.05, 0.05, 256
    old = np.full(n, (1 - p_salt - p_pepper) / max(1, n - 2))
    old[0] = p_pepper
    old[-1] = p_salt
    np.testing.assert_array_equal(filters_freq.sp_distribution(p_salt, p_pepper, n), old)
    np.testing.assert_array_equal(filters_freq.sp_distribution(0.2, 0.8, 2), [0.8, 0.2])
    for args in ((0.8, 0.5, 8), (-0.1, 0.1, 8), (np.nan, 0.1, 8),
                 (1.1, 0.0, 8), (0.3, 0.3, 2), (0.1, 0.1, 1),
                 (0.1, 0.1, 256.7)):
        with pytest.raises(ValueError):
            filters_freq.sp_distribution(*args)
    assert filters_freq.sp_distribution(0.1, 0.2, np.int64(8)).min() >= 0.0


def test_cf3_empty_interpolation_regions_return_copies():
    image = np.arange(9, dtype=float).reshape(3, 3)
    empty = np.zeros_like(image, dtype=bool)
    out = filters_freq.harmonic_interpolation(image, empty)
    np.testing.assert_array_equal(out, image)
    assert not np.shares_memory(out, image)
    with pytest.raises(ValueError):
        filters_freq.harmonic_interpolation(image, np.zeros((2, 2), dtype=bool))

    region = np.zeros_like(image, dtype=bool)
    region[1, 1] = True
    expected = image.copy()
    for _ in range(500):
        avg = 0.25 * (np.roll(expected, 1, 0) + np.roll(expected, -1, 0)
                      + np.roll(expected, 1, 1) + np.roll(expected, -1, 1))
        new = np.where(region, avg, expected)
        if np.abs(new - expected)[region].max() < 1e-6:
            expected = new
            break
        expected = new
    np.testing.assert_array_equal(filters_freq.harmonic_interpolation(image, region), expected)

    color = np.arange(12, dtype=float).reshape(2, 2, 3)
    color_out = color_pca.inpainting_mcf(color, np.zeros_like(color, dtype=bool))
    np.testing.assert_array_equal(color_out, color)
    assert not np.shares_memory(color_out, color)


def test_cf4_tps_rejects_degenerate_destination_geometry_only_for_2d_images():
    image = np.linspace(0.0, 1.0, 64).reshape(8, 8)
    src = np.array([[1.0, 1.0], [2.0, 1.0], [3.0, 1.0]])
    dst = np.array([[1.0, 2.0], [2.0, 2.0], [3.0, 2.0]])
    with pytest.raises(ValueError, match="add_frame_corners"):
        imagemorph.warp_tps_image(image, src, dst)

    one_row = np.linspace(0.0, 1.0, 8).reshape(1, 8)
    one_row_out = imagemorph.warp_tps_image(one_row, src, dst)
    grid = np.stack(np.mgrid[0:1, 0:8], axis=-1).reshape(-1, 2)[:, ::-1].astype(float)
    old_model = imagemorph._tps_fit_2d(dst, src)
    old_source = imagemorph._tps_eval(old_model, grid)
    old_expected = imagemorph._sample(one_row, old_source[:, 0].reshape(1, 8),
                                      old_source[:, 1].reshape(1, 8), order=1)
    np.testing.assert_array_equal(one_row_out, old_expected)

    corners = imagemorph.add_frame_corners(np.array([[2.0, 2.0]]), image.shape)
    corners_out = imagemorph.warp_tps_image(image, corners, corners)
    grid = np.stack(np.mgrid[0:8, 0:8], axis=-1).reshape(-1, 2)[:, ::-1].astype(float)
    old_model = imagemorph._tps_fit_2d(corners, corners)
    old_source = imagemorph._tps_eval(old_model, grid)
    old_expected = imagemorph._sample(image, old_source[:, 0].reshape(8, 8),
                                      old_source[:, 1].reshape(8, 8), order=1)
    np.testing.assert_array_equal(corners_out, old_expected)

    almost = np.array([[1.0, 1.0], [2.0, 1.1], [3.0, 1.2], [4.0, 1.30036]])
    almost_out = imagemorph.warp_tps_image(image, almost, almost)
    assert np.isfinite(almost_out).all()

    affine_src = np.array([[0.0, 0.0], [1.0, 0.0], [0.0, 1.0]])
    affine_dst = affine_src + [2.0, -1.0]
    np.testing.assert_allclose(
        fit_transform.vector_to_hom_mat2d(affine_src, affine_dst),
        [[1.0, 0.0, 2.0], [0.0, 1.0, -1.0], [0.0, 0.0, 1.0]],
        atol=1e-12,
    )
    np.testing.assert_allclose(
        transforms.vector_to_aniso(affine_src, affine_dst),
        [[1.0, 0.0, 2.0], [0.0, 1.0, -1.0], [0.0, 0.0, 1.0]],
        atol=1e-12,
    )
    flat_src = [0.0, 0.0, 1.0, 0.0, 0.0, 1.0]
    flat_dst = [0.0, 0.0, 2.0, 0.0, 0.0, 2.0]
    np.testing.assert_allclose(
        fit_transform.vector_to_hom_mat2d(flat_src, flat_dst),
        [[2.0, 0.0, 0.0], [0.0, 2.0, 0.0], [0.0, 0.0, 1.0]],
        atol=1e-12,
    )
    np.testing.assert_allclose(
        transforms.vector_to_aniso(np.asarray([flat_src]).reshape(1, 3, 2),
                                   np.asarray([flat_dst]).reshape(1, 3, 2)),
        [[2.0, 0.0, 0.0], [0.0, 2.0, 0.0], [0.0, 0.0, 1.0]],
        atol=1e-12,
    )
    collinear = np.array([[0.0, 0.0], [1.0, 1.0], [2.0, 2.0]])
    for fn in (fit_transform.vector_to_hom_mat2d, transforms.vector_to_aniso):
        with pytest.raises(ValueError):
            fn(collinear, collinear)


def test_cf5_kernel_sizes_fail_closed_and_preserve_valid_paths():
    np.testing.assert_array_equal(filters_freq.gen_gauss_filter(1.0, size=0),
                                  filters_freq.gen_gauss_filter(1.0, size=None))
    np.testing.assert_array_equal(filters_freq.gen_psf_motion(0), [[1.0]])
    np.testing.assert_array_equal(filters_freq.gen_psf_defocus(0), [[1.0]])
    np.testing.assert_array_equal(filters_freq.gen_psf_motion(7.5),
                                  filters_freq.gen_psf_motion(7))
    np.testing.assert_array_equal(filters_freq.gen_psf_defocus(2.5),
                                  filters_freq.gen_psf_defocus(2))
    np.testing.assert_array_equal(filters_freq.gen_mean_filter(1), [[1.0]])
    for fn, bad in ((filters_freq.gen_gauss_filter, (1.0, -1)),
                    (filters_freq.gen_gauss_filter, (1.0, 0.5)),
                    (filters_freq.gen_mean_filter, (0,)),
                    (filters_freq.gen_psf_motion, (-1,)),
                    (filters_freq.gen_psf_defocus, (-1,))):
        with pytest.raises(ValueError):
            fn(*bad)
    with pytest.raises(ValueError, match="psf"):
        filters_freq.wiener_filter(np.ones((2, 2)), np.empty((0, 0)))


def test_cf6_local_filter_windows_require_integers_at_least_one():
    image = np.arange(25, dtype=float).reshape(5, 5)
    np.testing.assert_array_equal(filters_arith.midrange_image(image, 1), image)
    np.testing.assert_array_equal(filters_arith.rank_image(image, 1), image)
    for bad in (0, -1, 0.5, 1.9, False, np.nan):
        with pytest.raises(ValueError):
            filters_arith.midrange_image(image, bad)
    for valid in (1.9, 2.5):
        np.testing.assert_array_equal(
            filters_arith.rank_image(image, valid),
            filters_arith.rank_image(image, int(valid)),
        )
    np.testing.assert_array_equal(
        terrain.traversability(image, window=2.5),
        terrain.traversability(image, window=2),
    )
    np.testing.assert_array_equal(
        glyphops.edge_transition_width(image, window=2.5),
        glyphops.edge_transition_width(image, window=2),
    )
    for bad in (0, -1, 0.5, False, np.nan):
        with pytest.raises(ValueError):
            filters_arith.rank_image(image, bad)
    for fn in (terrain.traversability, terrain.foothold_score, terrain.roughness_map,
               terrain.step_edges, terrain.foothold_candidates):
        with pytest.raises(ValueError):
            fn(image, window=0)
    with pytest.raises(ValueError):
        final_genuine.create_texture_inspection_model([image, image], patch=0)
    with pytest.raises(ValueError):
        glyphops.edge_transition_width(image, window=0)


def test_cf7_iterations_and_zero_distance_are_explicit():
    point = np.zeros((9, 9), dtype=bool)
    point[4, 4] = True
    se = np.ones((3, 3), dtype=bool)
    np.testing.assert_array_equal(
        morph_minkowski.minkowski_add2(point, se, 1),
        morph_minkowski.minkowski_add2(point, se, 1.0),
    )
    for fn in (morph_minkowski.minkowski_add2, morph_minkowski.minkowski_sub2):
        for bad in (0, -1, 0.5, "0", False):
            with pytest.raises(ValueError):
                fn(point, se, bad)

    a = np.zeros((7, 7), dtype=bool)
    b = np.zeros((7, 7), dtype=bool)
    a[3, 3] = True
    b[3, 3] = True
    c = np.zeros((7, 7), dtype=bool)
    c[3, 4] = True
    assert regions_setops.find_neighbors([a, b], max_distance=0) == [(0, 1)]
    assert regions_setops.find_neighbors([a, c], max_distance=0) == []
    with pytest.raises(ValueError):
        regions_setops.find_neighbors([a, b], max_distance=-1)

    base = np.zeros((5, 5, 3), dtype=float)
    mask = np.zeros((5, 5), dtype=bool)
    mask[2, 2] = True
    # outline keeps the integer contract from 1.2.3 (master test_p1_contract_sweep): 1.5 is refused.
    with pytest.raises(ValueError):
        annotate.overlay_mask(base, mask, outline=1.5)
    outlined = annotate.overlay_mask(base, mask, outline=2)
    assert outlined.shape == base.shape

    K = np.eye(3)
    points = np.array([[0.0, 0.0, 2.0], [1.0, 0.0, 2.0], [0.0, 1.0, 2.0]])
    sil = visualhull.synthesize_silhouette(points, K, np.eye(3), np.zeros(3), (5, 5), dilate=0.5)
    assert sil.shape == (5, 5)
    u = np.zeros((5, 5)); v = np.zeros((5, 5)); u[2, 2] = 2.0
    mask, _ = motion.motion_segments(u, v, threshold=1.0, subtract_dominant=False, smooth=0.4)
    assert mask.shape == u.shape
