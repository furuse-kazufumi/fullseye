"""What the input does not determine is said aloud; the value stays that of 1.4.3, and good input stays silent."""
from __future__ import annotations

import warnings

import numpy as np
import pytest

import backend_safe
import balltrack
import calib
import camera
import fit_transform
import match3d
import mosaic
import omni360
import ops
import pcseg
import pipeline3d
import ransac_fit
import reconstruction
import spc
import transforms

SRC = np.array([[0, 0], [50, 50], [100, 100], [0, 80.0]])                 # three on one line
DST = np.array([[1, 2], [3, 4], [5, 7], [0, 9.0]])                        # not on one line
GOOD = np.array([[0, 0], [100, 0], [100, 80], [0, 80.0]])
LINE = np.outer(np.linspace(0, 1, 50), [1, 2, 3.0])
FLAT = np.c_[np.random.default_rng(0).normal(size=(50, 2)), np.zeros(50)]
K = np.array([[800, 0, 320.0], [0, 800, 240], [0, 0, 1]])
P1 = camera.projection_matrix(K)
TURN = camera.projection_matrix(K, camera.rodrigues([0, 0.1, 0]), np.zeros(3))
MOVE = camera.projection_matrix(K, camera.rodrigues([0, 0.1, 0]), np.array([0.1, 0, 0]))


def _see(P):
    h = P @ [0.1, 0.2, 3.0, 1.0]
    return (h[:2] / h[2])[None]


def _triangulate(P2):
    return reconstruction.triangulate_points(P1, P2, _see(P1), _see(P2) + 0.1)


def _balltrack(move):
    poses, uv = [np.eye(4), np.eye(4)], []
    poses[1] = np.eye(4)
    poses[1][:3, :3] = camera.rodrigues([0, 0.1, 0])
    poses[1][:3, 3] = move
    for pose in poses:
        h = balltrack._projection_matrix(pose, K) @ [0.1, 0.2, -3.0, 1.0]
        uv.append(h[:2] / h[2] + 0.1 * len(uv))
    return balltrack.triangulate_dlt(uv, poses, [K, K])


def _gauge(operators):
    part, oper, rep = np.indices((5, operators, 3)).reshape(3, -1)
    noise = np.random.default_rng(0).normal(0, 0.1, part.size)
    return spc.msa_gauge_rr(dict(part=part, operator=oper, value=part + noise))


PICTURE = np.random.default_rng(0).random((16, 16))
CASES = {                      # name: (undetermined input, ordinary input, words of the notice)
    "vector_to_proj_hom_mat2d": (lambda: transforms.vector_to_proj_hom_mat2d(SRC, DST), lambda: transforms.vector_to_proj_hom_mat2d(GOOD, DST), "projective map"),
    "distortion": (lambda: transforms.vector_to_proj_hom_mat2d_distortion(SRC, DST), lambda: transforms.vector_to_proj_hom_mat2d_distortion(GOOD, DST), "projective map"),
    "calib": (lambda: calib.vector_to_hom_mat2d(SRC, DST), lambda: calib.vector_to_hom_mat2d(GOOD, DST), "projective map"),
    "fit_transform": (lambda: fit_transform.hom_vector_to_proj_hom_mat2d(SRC, DST), lambda: fit_transform.hom_vector_to_proj_hom_mat2d(GOOD, DST), "projective map"),
    "mosaic": (lambda: mosaic.proj_match_points_ransac(SRC, DST), lambda: mosaic.proj_match_points_ransac(GOOD, DST), "projective map"),
    "pcseg.fit_plane": (lambda: pcseg.fit_plane(LINE), lambda: pcseg.fit_plane(FLAT), "one line"),
    "pcseg.fit_plane, one point": (lambda: pcseg.fit_plane(np.ones((9, 3))), lambda: pcseg.fit_plane(FLAT + 1e6), "same point"),
    "pcseg.fit_plane_ransac": (lambda: pcseg.fit_plane_ransac(LINE), lambda: pcseg.fit_plane_ransac(FLAT), "one line"),
    "ransac_plane": (lambda: ransac_fit.ransac_plane(LINE, 0.01), lambda: ransac_fit.ransac_plane(FLAT, 0.01), "one line"),
    "fit_plane_3d": (lambda: match3d.fit_plane_3d(LINE), lambda: match3d.fit_plane_3d(FLAT), "one line"),
    "measure_plane": (lambda: pipeline3d.measure_plane(LINE), lambda: pipeline3d.measure_plane(FLAT), "one line"),
    "triangulate_points": (lambda: _triangulate(TURN), lambda: _triangulate(MOVE), "same place"),
    "triangulate_dlt": (lambda: _balltrack([0, 0, 0]), lambda: _balltrack([0.3, 0, 0]), "same place"),
    "undistort_points": (lambda: camera.undistort_points([[1.4055, 0]], np.eye(3), [-0.3, 0, 0, 0]),
                         lambda: camera.undistort_points([[0.5, 0.1], [0, 0]], np.eye(3), [-0.3, 0, 0, 0]), "no undistorted position|nothing"),
    "msa_gauge_rr": (lambda: _gauge(1), lambda: _gauge(3), "one operator"),
    "ops.psnr": (lambda: ops.psnr(PICTURE, PICTURE[:, :1]), lambda: ops.psnr(PICTURE, PICTURE * 0.9), "different shapes"),
    "ws_psnr": (lambda: omni360.ws_psnr(PICTURE, PICTURE[:, :1]), lambda: omni360.ws_psnr(PICTURE, PICTURE * 0.9), "different shapes"),
}


def test_enough_places_are_looked_at():
    assert len(CASES) >= 17


@pytest.mark.parametrize("name", CASES)
def test_notice(name):
    bad, good, words = CASES[name]
    backend_safe.clear_fallbacks(reset_warnings=True)
    with warnings.catch_warnings():
        warnings.simplefilter("error", backend_safe.FullseyeFallbackWarning)
        good()
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        bad()
    said = [str(w.message) for w in seen if issubclass(w.category, backend_safe.FullseyeFallbackWarning)]
    assert len(said) == 1 and any(w in said[0] for w in words.split("|")), said
    assert not backend_safe.fallbacks()                                    # a notice, not a fallback


def test_values_are_those_of_1_4_3():
    assert ops.psnr(PICTURE, PICTURE) == 99.0
    assert _triangulate(TURN)[0] == pytest.approx([0, 0, 0], abs=1e-9)
    got = _gauge(1)
    assert got["variance"][list(got["component"]).index("reproducibility")] == 0.0


def test_matrix_of_mosaic_is_for_x_y():
    p = np.array([[0, 0], [0, 50], [30, 50], [30, 0.0]])                   # (row, col), moved 5 columns to the right
    H = mosaic.proj_match_points_ransac(p, p + [0, 5])["H"]
    assert transforms.projective_trans_point_2d(H, 30.0, 10.0) == pytest.approx([35, 10])


def test_strong_but_valid_perspective_is_silent():
    backend_safe.clear_fallbacks(reset_warnings=True)
    narrow = np.array([[0, 0], [100, 0], [50.5, 100], [49.5, 100.0]])
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        transforms.vector_to_proj_hom_mat2d(GOOD, narrow)
        transforms.vector_to_proj_hom_mat2d(GOOD + 1e6, narrow * 1e-3)


def test_index_zero_is_refused_with_a_reason():
    with pytest.raises(ValueError, match="eta2 is 0"):
        match3d.fresnel_reflectance(1.0, 1.0, 0.0)
    assert match3d.fresnel_reflectance(1.0) == pytest.approx(0.04)
