"""Keep defined measurements and consolidate clipping notices / 定義された計測値を保ち、通知をまとめる。"""
import warnings

import numpy as np
import pytest

import camera
import deformreg
import final_genuine2
import fullseye as fs
import image_gray
import imgmetrics
import objmodel3d
import twoview
from backend_safe import events_since, mark


def test_rectangular_region_has_defined_angles_and_projections():
    roi = np.pad(np.ones((9, 10), dtype=bool), 4)
    image = np.where(roi, 0.75, 0.5)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        table = fs.object_table([roi], features=["phi", "rect_angle_deg"])
        assert table["phi"].tobytes() == table["rect_angle_deg"].tobytes() == np.zeros(1).tobytes()
        assert fs.apply(roi, "orientation_region") == 0.0
        projections = image_gray.gray_projections(image, roi)
    np.testing.assert_array_equal(projections["horizontal"], np.where(roi.any(axis=1), 0.75, 0.0))
    np.testing.assert_array_equal(projections["vertical"], np.where(roi.any(axis=0), 0.75, 0.0))
    square = fs.object_table([np.ones((9, 9), dtype=bool)], features=["phi", "rect_angle_deg"])
    assert np.isnan(square["phi"][0]) and np.isnan(square["rect_angle_deg"][0])


@pytest.mark.parametrize("fn", [camera.triangulate, twoview.triangulate])
def test_shifted_triangulation_keeps_the_original_dlt_values(fn):
    shift = np.array([1e8, 0., 0.])
    P = np.column_stack((np.eye(3), -shift))
    Q = np.column_stack((np.eye(3), -shift - [1, 0, 0]))
    a, b = [0.125, 0.0625], [-0.125, 0.0625]
    A = np.stack([a[0] * P[2] - P[0], a[1] * P[2] - P[1],
                  b[0] * Q[2] - Q[0], b[1] * Q[2] - Q[1]])
    X = np.linalg.svd(A)[2][-1]
    actual, invalid = fn([a], [b], P, Q, return_mask=True)
    assert not invalid[0]
    assert actual[0].tobytes() == (X[:3] / X[3]).tobytes()
    np.testing.assert_allclose(actual[0] - shift, [0.5, 0.25, 4], atol=1e-6)


def test_one_representable_step_from_the_epipole_has_a_line():
    F = np.array([[0., 1., -1.], [0., 0., 0.], [1., 0., 0.]])
    points = [[0., 1.], [0., np.nextafter(1., 2.)], [0., np.nextafter(1., 0.)]]
    for scale in (1., 2.**20):
        lines = camera.epipolar_lines(scale * F, points)
        assert np.isnan(lines[0]).all()
        assert lines[1:].tobytes() == np.array([[1., 0., 0.], [-1., 0., 0.]]).tobytes()


@pytest.mark.parametrize("call", [deformreg.residual_ssd,
    lambda a, b: deformreg.demons_register(a, b, iters=1), image_gray.histo_2dim,
    lambda a, b: final_genuine2.radiometric_self_calibration([a, b], [1, 2])])
def test_paired_clipping_warns_once_and_preserves_values(call):
    a = np.array([[1. + 1e-10, 0.5], [0.25, 0.0]])
    b = np.array([[-1e-10, 0.25], [0.75, 0.5]])
    with pytest.warns(RuntimeWarning, match=r"clipped 1 pixel.*clipped 1 pixel") as seen:
        result = call(a, b)
    assert len(seen) == 1
    np.testing.assert_equal(result, call(np.clip(a, 0, 1), np.clip(b, 0, 1)))


def test_ncd_warns_once_about_both_quantized_inputs():
    a, b = np.array([0., 0.25, 1.]), np.array([1., 0.5, 0.])
    with pytest.warns(RuntimeWarning, match=r"quantized a: clipped 1 pixel.*quantized b: clipped 1 pixel") as seen:
        value = imgmetrics.ncd(a, b, compressor="zlib", levels=256, data_range=0.75)
    assert len(seen) == 1
    assert value == imgmetrics.ncd(np.array([0, 85, 255], dtype=np.uint8),
                                   np.array([255, 170, 0], dtype=np.uint8), compressor="zlib")


def test_empty_area_center_has_one_notice():
    start = mark()
    with pytest.warns(RuntimeWarning, match="area_center.*empty") as seen:
        np.testing.assert_array_equal(fs.apply(np.zeros((9, 10)), "area_center"), [0., 4., 4.5])
    assert len(seen) == len(events_since(start)) == 1


@pytest.mark.parametrize("points", [np.empty((0, 3)), np.array([[1., -2., 3.]])])
def test_undefined_sample_covariance_has_one_notice(points):
    with pytest.warns(RuntimeWarning, match="sample covariance") as seen:
        result = objmodel3d.moments_object_model_3d(points)
    assert len(seen) == 1
    expected = points[0] if len(points) else np.full(3, np.nan)
    np.testing.assert_array_equal(result["centroid"], expected)
    assert np.isnan(result["covariance"]).all()
