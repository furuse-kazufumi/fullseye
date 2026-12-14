"""Regression tests for the PC9 point-cloud and TSDF boundary fixes."""

import numpy as np
import pytest
from scipy.spatial import cKDTree

import match3d
import ppf
import registration
import render_shadow
import sceneflow
import tsdf_fusion
import visualhull


def _icp_cloud():
    src = np.array([
        [0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0],
        [1.0, 1.0, 0.2], [0.5, 0.2, 0.4],
    ])
    return src, src + np.array([0.2, -0.1, 0.5])


def test_zero_normals_are_rejected_at_all_point_to_plane_entries():
    src, dst = _icp_cloud()
    normals = np.zeros_like(dst)
    with pytest.raises(ValueError, match="zero/non-finite"):
        registration.point_to_plane_icp(src, dst, normals, max_iter=2)
    with pytest.raises(ValueError, match="zero/non-finite"):
        registration.point_to_plane_icp_gated(src, dst, 10.0, normals, max_iter=2)
    with pytest.raises(ValueError, match="zero/non-finite"):
        match3d.icp_point2plane(src, dst, normals, iters=2)


def test_invalid_normal_rows_are_filtered_before_trim_and_gate():
    src, dst = _icp_cloud()
    normals = np.tile([0.0, 0.0, 1.0], (len(dst), 1))
    normals[1] = 0.0
    normals[2] = np.nan
    results = [
        registration.point_to_plane_icp(src, dst, normals, max_iter=2),
        registration.point_to_plane_icp_gated(src, dst, 10.0, normals, max_iter=2),
        match3d.icp_point2plane(src, dst, normals, iters=2),
    ]
    assert len(results) == 3
    for result in results:
        assert np.isfinite(result[3])


def test_valid_small_registration_and_nonunit_normals_keep_old_path():
    point = np.array([[0.0, 0.0, 0.0]])
    normal = np.array([[3.0, 0.0, 0.0]])
    result = registration.point_to_plane_icp(point, point, normal, max_iter=0)
    assert result[3] == 0.0


def _ppf_case():
    model_points = np.array([
        [0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0],
        [0.0, 0.0, 1.0], [1.0, 1.0, 1.0], [2.0, 0.0, 1.0],
    ])
    normals = np.tile([0.0, 0.0, 1.0], (len(model_points), 1))
    return model_points, normals, ppf.ppf_model(model_points, normals, angle_bins=12)


def test_surface_match_refine_false_reports_independent_finite_rmse():
    model_points, normals, descriptor = _ppf_case()
    result = ppf.surface_match(descriptor, model_points, normals,
                               ref_fraction=1.0, topk=1, refine=False, seed=0)
    moved = model_points @ result["R"].T + result["t"]
    expected = float(np.sqrt(np.mean(cKDTree(model_points).query(moved)[0] ** 2)))
    assert np.isfinite(result["rmse"])
    assert result["rmse"] >= 0.0
    assert result["rmse"] == expected


def test_find_surface_pose_refine_false_inherits_finite_rmse():
    model_points, normals, _descriptor = _ppf_case()
    result = ppf.find_surface_pose(model_points, model_points, normals, normals,
                                   angle_bins=12, ref_fraction=1.0,
                                   topk=1, refine=False, seed=0)
    assert result["votes"] > 0
    assert np.isfinite(result["rmse"])


def _tsdf_inputs():
    K = np.array([[1.0, 0.0, 2.0], [0.0, 1.0, 2.0], [0.0, 0.0, 1.0]])
    depth = np.full((5, 5), 1.25)
    return K, depth


@pytest.mark.parametrize("dtype", [np.int32, np.int64, np.uint8, np.int8, np.bool_])
def test_integrate_rejects_nonfloating_tsdf_without_mutation(dtype):
    K, depth = _tsdf_inputs()
    tsdf = np.ones((2, 2, 2), dtype=dtype)
    weight = np.zeros((2, 2, 2), dtype=np.int32)
    before = tsdf.copy()
    with pytest.raises(ValueError, match="tsdf.*floating"):
        tsdf_fusion.integrate(tsdf, weight, depth, K, np.eye(3), np.zeros(3), trunc=0.5)
    assert np.array_equal(tsdf, before)
    assert np.array_equal(weight, np.zeros_like(weight))


@pytest.mark.parametrize("dtype", [np.float16, np.float32, np.float64])
def test_integrate_preserves_supported_tsdf_dtypes(dtype):
    K, depth = _tsdf_inputs()
    tsdf = np.ones((2, 2, 2), dtype=dtype)
    weight = np.zeros((2, 2, 2), dtype=np.int32)
    assert tsdf_fusion.integrate(tsdf, weight, depth, K, np.eye(3), np.zeros(3), trunc=0.5) is None
    assert np.isclose(float(tsdf[0, 0, 1]), -0.5)
    assert weight.sum() > 0


def test_integrate_accepts_integer_weights_until_the_next_increment():
    K, depth = _tsdf_inputs()
    dtypes = (np.int32, np.int64)
    assert len(dtypes) == 2
    for dtype in dtypes:
        tsdf = np.ones((2, 2, 2), dtype=np.float32)
        weight = np.zeros((2, 2, 2), dtype=dtype)
        tsdf_fusion.integrate(tsdf, weight, depth, K, np.eye(3), np.zeros(3), trunc=0.5)
        assert weight.sum() > 0
    tsdf = np.ones((2, 2, 2), dtype=np.float32)
    weight = np.full((2, 2, 2), 255, dtype=np.uint8)
    before = tsdf.copy()
    with pytest.raises(ValueError, match="overflow"):
        tsdf_fusion.integrate(tsdf, weight, depth, K, np.eye(3), np.zeros(3), trunc=0.5)
    assert np.array_equal(tsdf, before)


def test_integrate_requires_inplace_ndarrays_and_accepts_memmap(tmp_path):
    K, depth = _tsdf_inputs()
    with pytest.raises(ValueError, match="ndarrays"):
        tsdf_fusion.integrate([[1.0]], [[0.0]], depth, K, np.eye(3), np.zeros(3), trunc=0.5)
    tsdf = np.memmap(tmp_path / "tsdf.dat", dtype=np.float32, mode="w+", shape=(2, 2, 2))
    weight = np.memmap(tmp_path / "weight.dat", dtype=np.int32, mode="w+", shape=(2, 2, 2))
    tsdf[:] = 1.0
    weight[:] = 0
    tsdf_fusion.integrate(tsdf, weight, depth, K, np.eye(3), np.zeros(3), trunc=0.5)
    assert weight.sum() > 0


@pytest.mark.parametrize("K", [
    np.array([[0.0, 0.0, 2.0], [0.0, 1.0, 2.0], [0.0, 0.0, 1.0]]),
    np.array([[1.0, 0.0, 2.0], [0.0, 0.0, 2.0], [0.0, 0.0, 1.0]]),
])
def test_zero_focal_lengths_are_rejected_without_changing_volume(K):
    bounds = ((-1.0, 1.0), (-1.0, 1.0), (1.0, 3.0))
    depth = np.ones((5, 5))
    tsdf, weight = tsdf_fusion.new_volume(bounds, 4)
    before = (tsdf.copy(), weight.copy())
    with pytest.raises(ValueError, match="focal length"):
        tsdf_fusion.integrate(tsdf, weight, depth, K, np.eye(3), np.zeros(3),
                              trunc=0.5, bounds=bounds)
    assert np.array_equal(tsdf, before[0])
    assert np.array_equal(weight, before[1])


def test_tsdf_keeps_valid_scaled_rotation_negative_and_tiny_focal_cases():
    bounds = ((-1.0, 1.0), (-1.0, 1.0), (1.0, 3.0))
    depth = np.ones((5, 5))
    cases = ((np.eye(3), np.diag([2.0, 1.0, 1.0])),
             (np.array([[1e-9, 0.0, 2.0], [0.0, -1.0, 2.0], [0.0, 0.0, 1.0]]),
              np.eye(3)))
    assert len(cases) == 2
    for K, R in cases:
        tsdf, weight = tsdf_fusion.new_volume(bounds, 4)
        tsdf_fusion.integrate(tsdf, weight, depth, K, R, np.zeros(3),
                              trunc=0.5, bounds=bounds)
        assert np.isfinite(tsdf).all()


def test_zero_focal_lengths_are_rejected_by_sibling_camera_paths():
    K = np.array([[0.0, 0.0, 1.0], [0.0, 1.0, 1.0], [0.0, 0.0, 1.0]])
    with pytest.raises(ValueError, match="focal length"):
        visualhull.synthesize_silhouette(np.array([[0.0, 0.0, 1.0]]), K,
                                         np.eye(3), np.zeros(3), (3, 3))
    with pytest.raises(ValueError, match="focal length"):
        visualhull.carve([np.ones((3, 3), dtype=bool)], [K], [np.eye(3)],
                         [np.zeros(3)], ((-1.0, 1.0),) * 3, 2)
    with pytest.raises(ValueError, match="focal length"):
        render_shadow.unproject_to_world(np.ones((2, 2)), np.eye(4), K)
    flow = np.arange(9, dtype=float).reshape(3, 3)
    with pytest.raises(ValueError, match="focal length"):
        sceneflow.ego_translation_from_flow(flow, np.flipud(flow), K)
