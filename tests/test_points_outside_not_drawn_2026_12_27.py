# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Points outside the image or behind the camera are not drawn."""
import numpy as np
import objmodel3d as o
import misc_vision

CAM = dict(fx=100, fy=100, cx=32, cy=20)                  # column = 100 x/z + 32, row = 100 y/z + 20
SEEN = np.array([[0.1, 0.05, 1.0], [-0.32, -0.2, 1.0], [0.62, 0.54, 2.0]])
WANT = {(25, 42), (0, 0), (47, 63)}
UNSEEN = np.array([[10.0, 0, 1], [0, -9, 1], [0.1, 0.1, -1], [0.0, 0.0, -2], [0.32, 0, 1.0]])


def drawn(img):
    return set(map(tuple, np.argwhere(img > 0).tolist()))


def test_project_shape_model():
    r = o.project_shape_model_3d(np.vstack([SEEN, UNSEEN]), CAM, None, (48, 64))
    assert drawn(r["image"]) == WANT and len(r["projected"]) == 8


def test_with_a_pose():
    pose = np.eye(4)
    pose[2, 3] = 5.0                                      # 5 in front; model points reach z = -6
    P = np.vstack([SEEN, UNSEEN]) - [0, 0, 5]
    assert drawn(o.project_shape_model_3d(P, CAM, pose, (48, 64))["image"]) == WANT


def test_render_skips_points_behind_the_camera():
    img = o.render_object_model_3d(np.array([[0.0, 0, 1], [0.1, 0, 2], [0.1, 0.1, -1]]), CAM, None, (48, 64), 0)
    assert img[10, 22] == 0 and img[20, 32] > 0           # (10, 22) is the mirror image of the third point


def test_contour_leaving_the_image():
    c = {"cs": [np.array([[1.0, 1.0], [2.0, 3.0], [2.0, 50.0], [-9.0, 2.0]])]}
    assert drawn(misc_vision.paint_xld(np.zeros((6, 6)), c)) == {(1, 1), (2, 3)}


# A point behind the camera changes nothing in the picture, not even the shading.
CAM = dict(fx=100, fy=100, cx=32, cy=20)


def test_shading_ignores_hidden_points():
    P = np.array([[0.0, 0, 1], [0.1, 0, 2], [0.2, 0.1, 3]])
    a = o.render_object_model_3d(P, CAM, None, (48, 64), 0)
    b = o.render_object_model_3d(np.vstack([P, [0, 0, -9]]), CAM, None, (48, 64), 0)
    assert np.array_equal(a, b) and a[20, 32] == 1.0
    assert not o.render_object_model_3d(P - [0, 0, 9], CAM, None, (48, 64), 0).any()
