"""GC3 regression gates for calibration axes and full-K lens distortion.

校正軸と完全な内部行列を、非対称な真値で固定する回帰試験。
"""

import numpy as np

import calib
import caltab
import camera


def _rot_pose():
    pose = np.eye(4)
    pose[:3, :3] = camera.rodrigues([0.21, -0.17, 0.13])
    pose[:3, 3] = [13.0, -9.0, 620.0]
    return pose


def test_image_to_world_plane_map_keeps_x_y_columns_for_rotated_non_square_grid():
    """The map keys match the reference (x, y) columns, not row/column order."""
    K = {"fx": 410.0, "fy": 690.0, "cx": 37.0, "cy": 29.0}
    shape = (2, 5)
    pose = _rot_pose()
    rr, cc = np.mgrid[0:shape[0], 0:shape[1]]
    pixels = np.column_stack([rr.ravel(), cc.ravel()])
    reference = calib.image_points_to_world_plane(K, pose, pixels)
    out = caltab.gen_image_to_world_plane_map(K, pose, shape)

    assert out["x_map"].shape == shape and out["y_map"].shape == shape
    assert np.allclose(out["x_map"], reference[:, 0].reshape(shape))
    assert np.allclose(out["y_map"], reference[:, 1].reshape(shape))
    assert not np.allclose(reference[:, 0], reference[:, 1])


def _full_k_brown_distort(uv, K, dist):
    """Independent full-K Brown-Conrady ground truth for the regression."""
    uv = np.asarray(uv, dtype=float)
    K = np.asarray(K, dtype=float)
    xyn = np.column_stack([uv, np.ones(len(uv))]) @ np.linalg.inv(K).T
    x, y = xyn[:, 0] / xyn[:, 2], xyn[:, 1] / xyn[:, 2]
    k1, k2, p1, p2, k3 = np.asarray(dist, dtype=float)
    r2 = x * x + y * y
    radial = 1.0 + k1 * r2 + k2 * r2 ** 2 + k3 * r2 ** 3
    xd = x * radial + 2.0 * p1 * x * y + p2 * (r2 + 2.0 * x * x)
    yd = y * radial + p1 * (r2 + 2.0 * y * y) + 2.0 * p2 * x * y
    q = np.column_stack([xd, yd, np.ones(len(uv))]) @ K.T
    return q[:, :2] / q[:, 2:3]


def test_distortion_points_use_full_k_skew_forward_and_inverse():
    """The repro's non-zero-skew forward and inverse errors are gone."""
    K = camera.intrinsic_matrix(800.0, 820.0, 320.0, 240.0, skew=80.0)
    dist = np.array([-0.2, 0.04, 0.002, -0.001, 0.01])
    ideal = np.array([[100.0, 80.0], [320.0, 240.0], [540.0, 400.0], [200.0, 350.0]])

    expected = _full_k_brown_distort(ideal, K, dist)
    actual = camera.distort_points(ideal, K, dist)
    recovered = camera.undistort_points(expected, K, dist, iters=30)

    assert np.allclose(actual, expected, atol=1e-12)
    assert np.allclose(recovered, ideal, atol=1e-8)


def test_full_k_skew_propagates_through_image_field_and_estimator():
    """Image remapping and line-based estimation use the corrected point model."""
    K = camera.intrinsic_matrix(480.0, 530.0, 80.0, 65.0, skew=24.0)
    dist = np.array([-0.12, 0.025, 0.001, -0.0007, 0.0])
    h, w = 120, 140
    ys, xs = np.mgrid[0:h, 0:w]
    grid = np.column_stack([xs.ravel(), ys.ravel()]).astype(float)

    for forward in (False, True):
        dx, dy = camera._distortion_field((h, w), K, dist, forward=forward)
        mapped = camera.undistort_points(grid, K, dist) if forward else camera.distort_points(grid, K, dist)
        assert np.allclose(np.column_stack([xs.ravel() - dx.ravel(), ys.ravel() - dy.ravel()]), mapped)

    span = np.linspace(15.0, 125.0, 24)
    lines = [camera.distort_points(np.column_stack([span, np.full_like(span, y)]), K, dist)
             for y in (25.0, 60.0, 95.0)]
    lines += [camera.distort_points(np.column_stack([np.full_like(span, x), span]), K, dist)
              for x in (25.0, 60.0, 95.0)]
    estimated = camera.estimate_distortion(lines, K, radial=2, tangential=True)
    assert np.allclose(estimated, dist, atol=1e-6)


def test_zero_skew_distortion_result_is_bit_for_bit_unchanged():
    """The established zero-skew point results stay exact after the full-K fix."""
    K = camera.intrinsic_matrix(500.0, 450.0, 320.0, 240.0)
    dist = np.array([-0.2, 0.04, 0.002, -0.001, 0.01])
    uv = np.array([[100.0, 80.0], [320.0, 240.0], [540.0, 400.0], [200.0, 350.0]])
    expected = np.array([
        [113.06681394458178, 89.90752601132323],
        [320.0, 240.0],
        [526.8517440801096, 390.8420206553434],
        [202.51482042404427, 347.74657889112814],
    ])
    distorted = camera.distort_points(uv, K, dist)
    assert np.array_equal(distorted, expected)
    assert np.array_equal(camera.undistort_points(distorted, K, dist, iters=30), uv)
