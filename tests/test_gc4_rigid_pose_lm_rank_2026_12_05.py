"""GC4 regressions: rigid-pose contracts and unit-invariant LM observability."""
import numpy as np
import pytest

import calib
import calib_lm
import camera
import mathestimation
import pose_quat
import transforms


def test_non_rigid_inputs_fail_closed_at_rigid_pose_boundaries():
    K = {"fx": 100.0, "fy": 100.0, "cx": 0.0, "cy": 0.0}
    H = np.eye(4)
    H[0, 0] = 2.0
    R = H[:3, :3]
    with pytest.raises(ValueError, match="orthonormal"):
        calib.project_3d_point([[1.0, 0.0, 5.0]], K, H)
    with pytest.raises(ValueError, match="orthonormal"):
        calib.image_points_to_world_plane(K, H, [[0.0, 20.0]])
    with pytest.raises(ValueError, match="orthonormal"):
        calib.hand_eye_calibration([H, np.eye(4), np.eye(4)], [np.eye(4)] * 3)
    with pytest.raises(ValueError, match="orthonormal"):
        camera.project_points([[1.0, 0.0, 5.0]], camera.intrinsic_matrix(100.0), R, [1.0, 0.0, 0.0])
    with pytest.raises(ValueError, match="orthonormal"):
        camera.projection_matrix(camera.intrinsic_matrix(100.0), R, [1.0, 0.0, 0.0])
    with pytest.raises(ValueError, match="orthonormal"):
        camera.rotation_log(R)
    with pytest.raises(ValueError, match="orthonormal"):
        camera.stereo_rectify(camera.intrinsic_matrix(100.0), camera.intrinsic_matrix(100.0), R, [1, 0, 0])
    for fn in (pose_quat.hom_mat3d_to_pose_local, transforms.hom_mat3d_to_pose, pose_quat.pose_invert,
               pose_quat.pose_to_quat, pose_quat.pose_to_hom_mat3d_local, pose_quat.pose_to_dual_quat):
        with pytest.raises(ValueError, match="orthonormal"):
            fn(H)


def test_projective_matrix_remains_available_as_general_hom_mat3d():
    K = np.diag([100.0, 100.0, 1.0])
    P = K @ np.hstack([np.diag([2.0, 1.0, 1.0]), np.zeros((3, 1))])
    got = calib.project_point_hom_mat3d([[1.0, 0.0, 5.0]], P)
    assert np.allclose(got, [[0.0, 40.0]])
    with pytest.raises(ValueError, match="orthonormal"):
        calib.project_3d_point([[1.0, 0.0, 5.0]], {"fx": 100, "fy": 100, "cx": 0, "cy": 0}, P)


def test_projection_boundaries_accept_reflections_and_rounded_rotations():
    K = camera.intrinsic_matrix(100.0)
    R = np.diag([-1.0, 1.0, 1.0])
    points = np.array([[1.0, 0.0, 5.0]])
    uv, _ = camera.project_points(points, K, R, [0.0, 0.0, 0.0])
    assert np.allclose(uv, [[-20.0, 0.0]])
    H = np.eye(4)
    H[:3, :3] = R
    H[2, 3] = 5.0
    assert np.allclose(calib.project_3d_point(points, {"fx": 100, "fy": 100, "cx": 0, "cy": 0}, H), [[0.0, -10.0]])
    assert np.allclose(calib.image_points_to_world_plane({"fx": 100, "fy": 100, "cx": 0, "cy": 0}, H,
                                                          [[0.0, -20.0]]), [[1.0, 0.0]])
    assert np.allclose(camera.projection_matrix(K, R, [0, 0, 0]), K @ np.hstack([R, np.zeros((3, 1))]))

    R0 = camera.rodrigues([0.2, -0.1, 0.3])
    for R_in in (R0.astype(np.float32), np.round(R0, 6)):
        camera.rotation_log(R_in)
        camera.project_points(points, K, R_in, [0, 0, 0])
        H_in = np.eye(4)
        H_in[:3, :3] = R_in
        pose_quat.hom_mat3d_to_pose_local(H_in)


def _scaled_calibration_views(scale):
    K = np.array([[800.0, 0.0, 320.0], [0.0, 800.0, 240.0], [0.0, 0.0, 1.0]])
    rows, cols = np.mgrid[0:6, 0:7]
    obj = np.column_stack([cols.ravel() * 0.01, rows.ravel() * 0.01]) * scale
    rvecs = ([np.array([0.08, -0.04, 0.02]), np.array([-0.12, 0.07, 0.05]),
              np.array([0.05, 0.11, -0.08]), np.array([-0.09, -0.06, 0.12])])
    translations = (np.array([-0.03, 0.02, 1.2]), np.array([0.05, -0.04, 1.35]),
                    np.array([-0.08, 0.03, 1.1]), np.array([0.02, 0.07, 1.5]))
    views = []
    for rv, t in zip(rvecs, translations):
        R = camera.rodrigues(rv)
        Xc = np.column_stack([obj, np.zeros(len(obj))]) @ R.T + t * scale
        q = Xc @ K.T
        views.append(np.column_stack([q[:, 1] / q[:, 2], q[:, 0] / q[:, 2]]))
    return obj, views


def _scaled_stereo_views(scale):
    obj, left = _scaled_calibration_views(scale)
    rvecs = ([np.array([0.08, -0.04, 0.02]), np.array([-0.12, 0.07, 0.05]),
              np.array([0.05, 0.11, -0.08]), np.array([-0.09, -0.06, 0.12])])
    translations = (np.array([-0.03, 0.02, 1.2]), np.array([0.05, -0.04, 1.35]),
                    np.array([-0.08, 0.03, 1.1]), np.array([0.02, 0.07, 1.5]))
    K = np.array([[800.0, 0.0, 320.0], [0.0, 800.0, 240.0], [0.0, 0.0, 1.0]])
    right = []
    for rv, t in zip(rvecs, translations):
        R = camera.rodrigues(rv)
        Xc = np.column_stack([obj, np.zeros(len(obj))]) @ R.T + t * scale
        Xc[:, 0] += 0.1 * scale
        q = Xc @ K.T
        right.append(np.column_stack([q[:, 1] / q[:, 2], q[:, 0] / q[:, 2]]))
    return obj, left, right


def test_calibration_rank_is_invariant_to_coordinate_units():
    results = []
    for scale in (1.0e-6, 1.0, 1.0e10):
        obj, views = _scaled_calibration_views(scale)
        results.append(calib_lm.camera_calibration_lm(obj, views, dist_model="none"))
    assert np.allclose([[r["fx"], r["fy"]] for r in results], [[800.0, 800.0]] * 3, atol=1e-5)
    assert np.allclose([r["reproj_rms"] for r in results], 0.0, atol=1e-8)


@pytest.mark.parametrize("fix_intrinsics", [False, True])
def test_stereo_calibration_rank_is_invariant_to_coordinate_units(fix_intrinsics):
    for scale in (1.0e-6, 1.0e10):
        obj_s, left_s, right_s = _scaled_stereo_views(scale)
        result = calib_lm.stereo_calibration_lm(
            obj_s, left_s, right_s, dist_model="none", fix_intrinsics=fix_intrinsics
        )
        assert np.isfinite(result["reproj_rms"])


@pytest.mark.parametrize("length", [1.0e8, 1.0e9])
def test_crlb_rank_is_invariant_to_x_units(length):
    result = mathestimation.crlb_gaussian(np.linspace(0.0, 1.0, 50) * length,
                                          [1.0, 1.0 / length], sigma=0.1, model="line")
    assert np.all(np.isfinite(result["std"]))
    assert result["std"][0] == pytest.approx(0.02786522, rel=1e-6)


def test_rank_gate_still_rejects_an_unobservable_jacobian():
    with pytest.raises(ValueError, match="rank deficient|unobservable"):
        mathestimation.crlb_gaussian(np.ones(20), [1.0, 0.0], sigma=0.1, model="line")
