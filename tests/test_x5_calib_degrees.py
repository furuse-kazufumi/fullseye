import numpy as np
import pytest

from calib_lm import camera_calibration_lm


def _project(points, pose, K):
    cam = points @ pose[:, :3].T + pose[:, 3]
    pix = cam @ K.T
    uv = pix[:, :2] / pix[:, 2:3]
    return uv[:, ::-1]


def test_camera_calibration_rejects_nonpositive_covariance_degrees_of_freedom():
    obj = np.array([[0.0, 0.0], [30.0, 0.0], [0.0, 30.0], [30.0, 30.0]])
    points_3d = np.column_stack([obj, np.zeros(len(obj))])
    K = np.array([[800.0, 0.0, 320.0], [0.0, 780.0, 240.0], [0.0, 0.0, 1.0]])
    poses = [
        np.array([[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 1000.0]]),
        np.array([[0.99875026, 0.0, 0.04997917, 40.0], [0.00498959, 0.99500417, -0.09970865, -20.0],
                  [-0.04972948, 0.09983342, 0.99376067, 1100.0]]),
        np.array([[0.99500417, -0.01983384, 0.0978434, -30.0], [0.0, 0.98006658, 0.19866933, 25.0],
                  [-0.09983342, -0.19767681, 0.97517033, 1200.0]]),
    ]
    image_points = [_project(points_3d, pose, K) for pose in poses]
    with pytest.raises(ValueError, match="degrees of freedom"):
        camera_calibration_lm(obj, image_points)
