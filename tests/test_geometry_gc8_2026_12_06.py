"""Regression tests for GC8 degenerate geometry handling."""

import warnings

import numpy as np
import pytest

import caltab
import transforms


def test_vector_field_requires_a_two_by_two_or_larger_grid():
    with pytest.raises(ValueError, match="at least 2 rows and 2 columns"):
        transforms.vector_field_to_hom_mat2d(np.zeros((1, 4)), np.zeros((1, 4)))
    with pytest.raises(ValueError, match="at least 2 rows and 2 columns"):
        transforms.vector_field_to_hom_mat2d(np.zeros((4, 1)), np.zeros((4, 1)))
    with pytest.raises(ValueError, match="same shape"):
        transforms.vector_field_to_hom_mat2d(np.zeros((2, 2)), np.zeros((2, 3)))
    with pytest.raises(ValueError, match="finite"):
        transforms.vector_field_to_hom_mat2d(
            np.zeros((2, 2)), np.array([[0.0, np.nan], [0.0, 0.0]]))


def test_vector_field_keeps_the_smallest_valid_grid():
    rr, cc = np.mgrid[0:2, 0:2]
    vr = 0.25 * rr - 0.5 * cc + 2.0
    vc = -0.75 * rr + 0.125 * cc - 1.0
    got = transforms.vector_field_to_hom_mat2d(vr, vc)
    expected = np.array([[1.125, -0.75, -1.0], [-0.5, 1.25, 2.0], [0, 0, 1]])
    assert np.allclose(got, expected)


@pytest.mark.parametrize(
    "dir_src, dir_dst",
    [([0.0, 0.0], [1.0, 0.0]), ([1.0, 0.0], [0.0, 0.0]),
     ([-0.0, -0.0], [1.0, 0.0]), ([1.0, 0.0], [np.nan, 1.0]),
     ([1.0, 0.0], [np.inf, 1.0])],
)
def test_point_line_rejects_undefined_directions(dir_src, dir_dst):
    with pytest.raises(ValueError, match="dir_(src|dst)"):
        transforms.point_line_to_hom_mat2d((1, 2), dir_src, (4, 5), dir_dst)


def test_point_line_accepts_tiny_and_homogeneous_directions():
    H = transforms.point_line_to_hom_mat2d(
        (1, 2), (1e-300, 1e-300, 0), (4, 5), (1, 0, 0))
    assert np.allclose(H[:2, :2], [[2**-0.5, 2**-0.5], [-2**-0.5, 2**-0.5]])
    with pytest.raises(ValueError, match="p_src"):
        transforms.point_line_to_hom_mat2d([np.nan, 2], [1, 0], [4, 5], [1, 0])


def test_find_marks_and_pose_rejects_a_collinear_plate_without_warnings():
    image = np.zeros((120, 120), dtype=float)
    for row, col in ((30, 30), (30, 90), (90, 90), (90, 30)):
        image[row - 1:row + 2, col - 1:col + 2] = 1.0
    plate = {"points": np.array([[-1, 0], [0, 0], [1, 0], [2, 0]], dtype=float)}
    camera = {"fx": 100.0, "fy": 100.0, "cx": 60.0, "cy": 60.0}
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("error")
        with pytest.raises(ValueError, match="plate points are collinear"):
            caltab.find_marks_and_pose(image, camera, plate, max_reproj_rms=None)
    assert caught == []


def test_find_marks_and_pose_keeps_the_one_row_corner_message():
    camera = {"fx": 100.0, "fy": 100.0, "cx": 60.0, "cy": 60.0}
    plate = caltab.create_caltab(1, 6, spacing=2.0)
    pose = np.eye(4)
    pose[2, 3] = 40.0
    simulated = caltab.sim_caltab(plate, camera, pose, image_size=120, mark_radius=1.0)
    with pytest.raises(ValueError, match="could not identify 4 distinct plate corners"):
        caltab.find_marks_and_pose(simulated["image"], camera, plate)


def test_find_marks_and_pose_keeps_a_regular_plate_working():
    camera = {"fx": 500000.0, "fy": 500000.0, "cx": 64.0, "cy": 64.0}
    plate = caltab.create_caltab(3, 3, spacing=0.001)
    pose = np.eye(4)
    pose[2, 3] = 100.0
    simulated = caltab.sim_caltab(plate, camera, pose, image_size=128, mark_radius=1.0)
    result = caltab.find_marks_and_pose(simulated["image"], camera, plate)
    assert result["n_marks"] == 9
    assert np.isfinite(result["reproj_rms"])
