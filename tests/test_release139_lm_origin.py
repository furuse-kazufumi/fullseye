import fullseye as fs
import numpy as np
import pytest
from scipy.spatial.transform import Rotation


@pytest.mark.parametrize("datum,stereo_start", [([3e6, -8e6], "intrinsics"), ([-4e9, 2e9], "poses")])
def test_calibration_lm_preserves_board_frame_and_stereo_baseline(datum, stereo_start):
    obj = np.array([(x, y) for y in range(-30, 46, 15) for x in range(-60, 61, 20)], float)
    xyz = np.column_stack([obj, np.zeros(len(obj))])
    k = np.array([[832, 0, 312], [0, 904, 252], [0, 0, 1.0]])
    left, right, camera_xyz, left_poses, right_poses = [], [], [], [], []
    relative = Rotation.from_rotvec([0.022, -0.014, 0.031]).as_matrix()
    baseline = np.array([-78.0, 2.0, -4.0])
    for i, (rx, ry) in enumerate([(-0.35, 0.12), (0.22, -0.27), (0.33, 0.18),
                                   (-0.13, -0.38), (0.07, 0.32), (0.18, 0.1)]):
        r = Rotation.from_rotvec([rx, ry, 0.11 - i * 0.04]).as_matrix()
        t = np.array([18 - i * 9, -27 + i * 13, 610 + 35 * i])
        local = xyz @ r.T + t
        camera_xyz.append(local)
        for views, poses, r_cam, t_cam in (
            (left, left_poses, r, t), (right, right_poses, relative @ r, relative @ t + baseline)
        ):
            p = xyz @ r_cam.T + t_cam
            views.append(((p @ k[:2].T) / p[:, 2, None])[:, ::-1])
            pose = np.eye(4)
            pose[:3, :3], pose[:3, 3] = r_cam, t_cam - r_cam @ [*datum, 0.0]
            poses.append(pose)
    shifted = obj + datum
    shifted_xyz = np.column_stack([shifted, np.zeros(len(obj))])
    mono = fs.ledger.camera_calibration_lm(shifted, left, "none", (504, 624))
    np.testing.assert_allclose(mono["K"], k, atol=1e-7, rtol=0)
    np.testing.assert_array_equal(mono["object_points"], shifted)
    np.testing.assert_array_equal(mono["tvecs"], [p[:3, 3] for p in mono["poses"]])
    assert mono["reproj_rms"] < 1e-5
    cl, cr = {"K": k, "dist": np.zeros(5)}, {"K": k, "dist": np.zeros(5)}
    if stereo_start == "poses":
        cl["poses"], cr["poses"] = left_poses, right_poses
    stereo = fs.ledger.stereo_calibration_lm(
        shifted, left, right, "none", fix_intrinsics=True, calib_left=cl, calib_right=cr
    )
    np.testing.assert_allclose(stereo["R"], relative, atol=1e-10, rtol=0)
    np.testing.assert_allclose(stereo["T"], baseline, atol=1e-7, rtol=0)
    assert stereo["reproj_rms"] < 1e-5
    for i, expected in enumerate(camera_xyz):
        for p in (mono["poses"][i], stereo["poses_left"][i]):
            np.testing.assert_allclose(shifted_xyz @ p[:3, :3].T + p[:3, 3], expected, atol=3e-6, rtol=0)
