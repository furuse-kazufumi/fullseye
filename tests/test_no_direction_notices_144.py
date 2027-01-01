"""An angle without a direction and a depth without camera movement: the value of 1.4.3 stays, and the reason is said."""
from __future__ import annotations

import warnings

import numpy as np
import pytest

import backend_safe
import camera
import contours_xld
import geometry2d
import match3d
import measure
import tools_geom
import twoview

Z, X, Y = np.zeros(3), np.array([1.0, 0, 0]), np.array([0, 2.0, 0])
P0 = np.c_[np.eye(3), Z]
P1 = np.c_[np.eye(3), [-1.0, 0, 0]]
UV = np.array([[0.1, 0.2], [0.3, 0.1]])


def _tangent(points):
    return contours_xld.get_contour_angle_xld({"cs": [np.array(points, float)]})[0]


# name: (the undetermined call, its value in 1.4.3, the same function where the answer exists)
CASES = {
    "angle": (lambda: measure.angle((3, 4), (3, 4)), 0.0, lambda: measure.angle((0, 0), (0, 5))),
    "angle, ref": (lambda: measure.angle((0, 0), (0, 0), 90), 0.0, lambda: measure.angle((0, 0), (1, 0), 90)),
    "angle_lx": (lambda: geometry2d.angle_lx(2, 1, 2, 1), 0.0, lambda: geometry2d.angle_lx(0, 0, 0, 1)),
    "angle_ll first": (lambda: geometry2d.angle_ll(0, 0, 0, 0, 0, 0, 1, 1), np.pi / 4, lambda: geometry2d.angle_ll(0, 0, 0, 1, 0, 0, 1, 0)),
    "angle_ll second": (lambda: geometry2d.angle_ll(0, 0, 0, 1, 5, 5, 5, 5), 0.0, lambda: geometry2d.angle_ll(0, 0, 0, 1, 0, 0, 0, 2)),
    "line_orientation": (lambda: tools_geom.line_orientation(1, 1, 1, 1), 0.0, lambda: tools_geom.line_orientation(0, 0, 3, 0)),
    "line_position": (lambda: tools_geom.line_position(1, 1, 1, 1)["phi"], 0.0, lambda: tools_geom.line_position(0, 0, 0, 3)["phi"]),
    "angle_3points a": (lambda: match3d.angle_3points(X, X, Y), 90.0, lambda: match3d.angle_3points(X, Z, Y)),
    "angle_3points c": (lambda: match3d.angle_3points(Y, X, X), 90.0, lambda: match3d.angle_3points(X, Z, X)),
    "angle_between_lines": (lambda: match3d.angle_between_lines(Z, X), 90.0, lambda: match3d.angle_between_lines(X, Y)),
    "angle_between_planes": (lambda: match3d.angle_between_planes(X, Z), 90.0, lambda: match3d.angle_between_planes(X, Y)),
    "angle_line_plane": (lambda: match3d.angle_line_plane(Z, X), 0.0, lambda: match3d.angle_line_plane(X, Y)),
    "line_from_2points": (lambda: match3d.line_from_2points(X, X)[1], Z, lambda: match3d.line_from_2points(Z, 1e-9 * X)),
    "plane_from_3points": (lambda: match3d.plane_from_3points(Z, X, 2 * X)[1], Z, lambda: match3d.plane_from_3points(Z, 1e-9 * X, 1e-9 * Y)),
    "get_contour_angle_xld": (lambda: _tangent(np.ones((4, 2))), np.zeros(4), lambda: _tangent([[0, 0], [0, 1], [0, 2]])),
    "camera.triangulate": (lambda: camera.triangulate(UV, UV, P0, P0), np.full((2, 3), np.nan), lambda: camera.triangulate(UV, UV - [0.1, 0], P0, P1)),
    "twoview.triangulate": (lambda: twoview.triangulate(UV, UV, P0, P0), np.full((2, 3), np.nan), lambda: twoview.triangulate(UV, UV - [0.1, 0], P0, P1)),
}


def test_the_sweep_does_not_shrink():
    assert len(CASES) >= 17


@pytest.mark.parametrize("name", CASES)
def test_value_stays_and_the_reason_is_said(name):
    call, value, determined = CASES[name]
    backend_safe.clear_fallbacks(reset_warnings=True)
    with pytest.warns(backend_safe.FullseyeFallbackWarning, match="cannot be measured"):
        got = call()
    np.testing.assert_allclose(got, value, rtol=0, atol=1e-15)
    backend_safe.clear_fallbacks(reset_warnings=True)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        determined()


def test_a_caller_who_asks_for_the_mask_is_not_told_twice():
    backend_safe.clear_fallbacks(reset_warnings=True)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        for f in (camera.triangulate, twoview.triangulate):
            assert f(UV, UV, P0, P0, return_mask=True)[1].all()
