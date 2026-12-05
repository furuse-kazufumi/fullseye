"""Regression tests for the GC2 geometry/calibration/stereo fixes."""

import numpy as np
import pytest

import calib_lm
import camera
import stereo
import transforms


@pytest.mark.parametrize(
    "call",
    [
        lambda: transforms.hom_mat2d_reflect(np.eye(3), axis=2),
        lambda: transforms.hom_mat2d_reflect_local(np.eye(3), axis=2),
        lambda: transforms.hom_mat3d_rotate(np.eye(4), phi=np.pi / 2, axis=3),
        lambda: transforms.hom_mat3d_rotate_local(np.eye(4), phi=np.pi / 2, axis=3),
        lambda: camera.epipolar_lines(np.eye(3), np.array([[2.0, 3.0]]), which=3),
    ],
)
def test_geometry_selectors_reject_unknown_values(call):
    """Unknown selectors must not silently select a different transform."""
    with pytest.raises(ValueError):
        call()


def test_sim_checkerboard_uses_intrinsic_skew_for_corners_and_rays():
    """Rendered corners are the same full-K projection used as ground truth."""
    K = np.array([[220.0, 80.0, 159.5], [0.0, 220.0, 119.5], [0.0, 0.0, 1.0]])
    pose = np.eye(4)
    pose[:3, 3] = [-30.0, -20.0, 500.0]
    result = calib_lm.sim_checkerboard(
        pattern_size=(4, 3), square_size=20.0, K=K, dist=np.zeros(5),
        pose=pose, image_shape=(240, 320), supersample=1, noise_sigma=0.0,
    )
    obj = result["object_points"]
    expected_uv, _ = camera.project_points(
        np.column_stack([obj, np.zeros(len(obj))]), K, pose[:3, :3], pose[:3, 3]
    )
    assert np.allclose(result["corners"], expected_uv[:, ::-1], atol=1e-12)
    assert np.isfinite(result["image"]).all()


@pytest.mark.parametrize("fn", [stereo.disparity_map, stereo.disparity_subpixel,
                                 stereo.disparity_confidence])
def test_stereo_matchers_reject_even_block_at_shared_boundary(fn):
    """All matchers using the common cost volume require an odd centred window."""
    left = np.random.default_rng(1205).random((12, 16))
    right = left.copy()
    with pytest.raises(ValueError, match="positive odd integer"):
        fn(left, right, max_disp=4, block=4)
