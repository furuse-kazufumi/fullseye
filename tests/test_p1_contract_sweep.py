"""Regression checks for the P1 invalid-input contract sweep."""

import numpy as np
import pytest

import annotate
import blob2d
import filmoptics
import gratinginterf
import imagemorph
import locomotion
import match3d
import mathtransforms
import meshres
import normals_orient
import photoncount
import reprconv
import scene_flow3d
import segworld
import volops


def test_integer_parameters_reject_fractional_values_and_keep_integral_floats():
    with pytest.raises(ValueError):
        filmoptics.film_color(n_points=2.5)
    assert filmoptics.film_color(n_points=3.0)["thickness_nm"].size == 3

    labels = np.array([[0, 1], [1, 2]], dtype=np.int32)
    with pytest.raises(ValueError):
        blob2d.blob_select_largest(labels, count=1.5)
    assert blob2d.blob_select_largest(labels, count=1.0).shape == labels.shape

    with pytest.raises(ValueError):
        segworld.world_blobs_touching(n=2.5, size=(32, 32), radius=4.0)
    with pytest.raises(ValueError):
        segworld.world_blobs_touching(n=3, seed=2.5, size=(32, 32), radius=4.0)


def test_scalar_and_array_nonfinite_values_are_rejected_at_entry():
    image = np.zeros((8, 8), dtype=np.float64)
    mask = np.zeros((8, 8), dtype=np.float64)

    with pytest.raises(ValueError):
        annotate.overlay_mask(image, mask, outline=2.5)
    with pytest.raises(ValueError):
        annotate.annotate_invert(image, mask, bits=2.5)
    with pytest.raises(ValueError):
        imagemorph.blend(image, image, np.nan)
    with pytest.raises(ValueError):
        locomotion.support_polygon(np.array([[0.0, 0.0], [np.nan, 1.0], [1.0, 0.0]]))
    with pytest.raises(ValueError):
        volops.vol_local_maxima(np.zeros((5, 5, 5)), 1, threshold=np.nan)


def test_real_only_contracts_reject_complex_inputs():
    points = np.array([[0.0, 0.0, 1.0], [1.0, 0.0, 1.0], [0.0, 1.0, 1.0]])
    with pytest.raises(ValueError):
        match3d.project_points(points.astype(np.complex128), np.eye(3))
    with pytest.raises(ValueError):
        mathtransforms.dwt_transform(np.ones((4, 4), dtype=np.complex128))
    with pytest.raises(ValueError):
        mathtransforms.hankel_transform(np.array([0.1, 0.2]), np.array([1.0 + 1.0j, 2.0]),
                                        r_max=1.0, n=8)
    with pytest.raises(ValueError):
        meshres.pc_poisson_disk(points, 0.5, seed=1.5)
    with pytest.raises(ValueError):
        reprconv.points_to_gaussians(points.astype(np.complex128))
    with pytest.raises(ValueError):
        scene_flow3d.rigid_flow(points, points, max_iter=2.5)
    with pytest.raises(ValueError, match=r"input\[0\]"):
        photoncount.tcspc_background_subtract(np.array([1.0 + 1.0j, 2.0]))


def test_remaining_integer_contracts_reject_fractional_values():
    points = np.arange(24, dtype=np.float64).reshape(8, 3)
    with pytest.raises(ValueError):
        normals_orient.estimate_oriented_normals(points, k=2.5)
    with pytest.raises(ValueError):
        match3d.polar_unwrap(np.ones((8, 8)), r_in=np.nan)
    with pytest.raises(ValueError):
        mathtransforms.wavelet_filters(order=2.5)
    # 1 周期のステップ数は実数(推定した 22.3 などを渡す)。整数に限るのは誤りだった(12/05、
    # poc_grating_interferometry が CI で赤)。非有限と 0 以下だけを断る。
    with pytest.raises(ValueError):
        gratinginterf.grating_three_image_retrieve(np.ones((3, 4, 4)),
                                                   steps_per_period_sample=float("nan"))
    with pytest.raises(ValueError):
        gratinginterf.grating_three_image_retrieve(np.ones((3, 4, 4)),
                                                   steps_per_period_sample=0.0)
