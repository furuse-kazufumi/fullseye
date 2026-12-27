# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""get_rectangle_pose. Truth: a real rectangle is turned about the optical axis in 3-D and projected with a
pinhole camera; the function must give back that very rotation."""
import numpy as np
import contours_xld as cx
import transforms as tf

F, CX, CY, Z = 800.0, 310.0, 245.0, 500.0
K = np.array([[F, 0, CX], [0, F, CY], [0, 0, 1.0]])


def rotation_error_deg(phi, l1=40.0, l2=20.0):
    c, s = np.cos(phi), np.sin(phi)
    R = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])                     # x (col) turns towards y (row)
    X = (R @ np.array([[l1 * Z / F, 0, 0], [0, 0, 0]]).T).T + [0, 0, Z]    # tip of the long axis, centre
    tip, mid = [(CY + F * p[1] / p[2], CX + F * p[0] / p[2]) for p in X]
    seen_phi = np.arctan2(tip[0] - mid[0], tip[1] - mid[1])               # what an image measurement reports
    P = tf.get_rectangle_pose(CY, CX, seen_phi, l1, l2, K)
    return float(np.degrees(np.arccos(np.clip((np.trace(P[:3, :3] @ R.T) - 1) / 2, -1, 1))))


def test_rotation_is_recovered():
    for phi in (-1.2, -0.4, 0.0, 0.4, 1.0):
        assert rotation_error_deg(phi) < 1e-4


def test_corners_agree_with_the_package_contour():
    P = tf.get_rectangle_pose(200, 300, 0.7, 50, 15, K)
    X = np.array([[-50, -15, 0, 1], [50, -15, 0, 1], [50, 15, 0, 1], [-50, 15, 0, 1.0]]) @ P.T
    got = np.c_[CY + F * X[:, 1] / X[:, 2], CX + F * X[:, 0] / X[:, 2]]
    assert np.allclose(got, cx.gen_rectangle2_contour_xld(200, 300, 0.7, 50, 15)["cs"][0][:4], atol=1e-6)
