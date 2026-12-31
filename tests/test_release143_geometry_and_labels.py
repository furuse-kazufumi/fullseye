"""Geometry and label contract regressions / 幾何とラベルの契約の回帰検査。"""

import warnings

import numpy as np
import pytest

import camera
import fullseye as fs
import pose_quat


@pytest.mark.parametrize("coincident", [False, True])
def test_solve_pnp_refuses_points_on_a_line(coincident):
    x = np.zeros(8) if coincident else np.linspace(-0.5, 0.5, 8)
    X = np.column_stack((x, 0.5 * x, np.full_like(x, 6)))
    K = camera.intrinsic_matrix(800, 800, 320, 240)
    uv, _ = camera.project_points(X, K)
    with pytest.raises(ValueError, match="collinear.*rotation about the line"):
        camera.solve_pnp(X, uv, K)


def test_solve_pnp_warns_about_nearly_free_rotation_and_returns_its_fit():
    x = np.linspace(-3, 3, 7)
    X = np.column_stack((x, 0.5 * x, np.full_like(x, 6)))
    X[3, 1] += 1e-6
    K = camera.intrinsic_matrix(1000)
    uv, _ = camera.project_points(X, K)
    with pytest.warns(RuntimeWarning, match="rotation is poorly determined.*normal matrix"):
        R, t, rms = fs.solve_pnp(X, uv, K)
    np.testing.assert_allclose(R.T @ R, np.eye(3), atol=1e-14)
    assert np.linalg.det(R) == pytest.approx(1.0)
    assert rms < 1e-3
    residual = camera.reprojection_error(X, uv, K, R, t)
    assert rms == pytest.approx(np.sqrt(np.mean(residual ** 2)))


@pytest.mark.parametrize("planar", [False, True])
def test_solve_pnp_does_not_warn_for_well_spread_targets(planar):
    rng = np.random.default_rng(772)
    X = rng.uniform(-1, 1, (16, 3))
    if planar:
        X[:, 2] = 0
    K = camera.intrinsic_matrix(900, 850, 320, 240, skew=12)
    R = camera.rodrigues([0.3, -0.2, 0.1])
    t = [-0.6, 0.4, 6.0]
    uv, _ = camera.project_points(X, K, R, t)
    uv += rng.normal(0, 0.3, uv.shape)
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        actual_R, actual_t, _ = fs.solve_pnp(X, uv, K)
    np.testing.assert_allclose(actual_R, R, atol=0.01)
    np.testing.assert_allclose(actual_t, t, atol=0.02)


def test_zero_quaternion_warns_and_still_maps_a_point_to_the_origin():
    point = [-3, 1, 5]
    q = np.zeros(4)
    with pytest.warns(FutureWarning, match=r"zero quaternion.*2\.0\.0"):
        np.testing.assert_array_equal(fs.quat_rotate_point_3d(q, *point), [0, 0, 0])
    with pytest.raises(ValueError, match="zero length"):
        pose_quat.quat_normalize(q)
    with pytest.raises(ValueError, match="zero length"):
        pose_quat.quat_to_hom_mat3d(q)
    with pytest.raises(ValueError, match="zero length"):
        pose_quat.dual_quat_trans_point_3d(np.zeros(8), *point)
    np.testing.assert_array_equal(fs.quat_rotate_point_3d([2, 0, 0, 0], *point), [-12, 4, 20])


@pytest.mark.parametrize("measure", [lambda x: fs.object_table(x),
                                    lambda x: fs.object_select(x, "area >= 1"),
                                    lambda x: fs.object_suggest(x, good=[1], bad=[2]),
                                    lambda x: fs.annotation_make(x, "object", image="source.png")])
def test_threshold_masks_get_the_same_labeling_hint_as_boolean_masks(measure):
    mask = fs.apply(np.array([[0.0, 0.9, 0.0, 0.9]]), "threshold")
    assert mask.dtype == np.float64
    with pytest.raises(ValueError, match=r"this is a mask.*blob_label\(mask\)") as error_bool:
        measure(mask.astype(bool))
    with pytest.raises(ValueError) as error_float:
        measure(mask)
    assert str(error_float.value) == str(error_bool.value)


@pytest.mark.parametrize("ndim", [2, 3])
def test_whole_float_labels_give_the_int32_table(ndim):
    lab = np.array([[0, 2, 2], [2147483647, 2147483647, 0]], dtype=np.int32)
    if ndim == 3:
        lab = np.stack([np.zeros_like(lab), lab])
    actual = fs.object_table(lab.astype(np.float64), features="basic")
    expected = fs.object_table(lab, features="basic")
    assert actual["label"].tolist() == [2, 2147483647]
    assert len(expected["columns"]) > 1
    for name in expected["columns"]:
        assert actual[name].tobytes() == expected[name].tobytes(), name
    selected = fs.object_select(lab.astype(np.float64), "label == 2147483647")
    np.testing.assert_array_equal(selected["regions"], np.where(lab == 2147483647, lab, 0))


@pytest.mark.parametrize("bad, message", [
    (np.nextafter(2.0, 3.0), "whole numbers"), (np.nan, "finite"), (np.inf, "finite"),
    (-2.0, "negative labels"), (2147483648.0, "int32 range"), (np.float32(2147483647), "int32 range"),
])
def test_invalid_float_labels_are_refused_without_rounding_or_overflow(bad, message):
    with pytest.raises(ValueError, match=message):
        fs.object_table(np.array([[0.0, 2.0, bad]], dtype=type(bad)))
