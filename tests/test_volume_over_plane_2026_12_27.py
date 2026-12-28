# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Volume above a plane: points on the plane count, a cut body is announced."""
import itertools
import warnings
import numpy as np
import pytest
import objmodel3d as o

CUBE = np.array(list(itertools.product((0.0, 1.0), repeat=3)))
vol = o.volume_object_model_3d_relative_to_plane


@pytest.mark.parametrize("origin,u,v,rise,normal", [
    ((2**20, -2**20, 2**20), (8, 8, 0), (5, 0, -5), 0.75, (1, -1, 1)),
    ((-2**20, 2**20, 2**20), (6, 4, 0), (0, 3, -3), 0.875, (2, -3, -3)),
])
def test_slanted_lid_preserves_resolved_height(origin, u, v, rise, normal):
    origin, u, v = map(np.asarray, (origin, u, v))
    rise = np.array([0, 0, rise if normal[2] > 0 else -rise])
    lid = origin + np.array([0 * u, u, v, u + v]) + rise
    assert np.array_equal(lid, lid.astype(np.float32))
    with pytest.warns(UserWarning, match="thin surface"):
        actual = vol(lid.astype(np.float32), (*normal, -origin.dot(normal)))
    assert actual == pytest.approx(abs(np.cross(u, v) @ rise), rel=1e-12)


@pytest.mark.parametrize("axis,datum,sides,height", [
    (2, 2**21, (10, 6), 0.375), (0, -(2**22), (14, 5), 0.75),
])
def test_tangential_float32_datum_does_not_hide_a_lid(axis, datum, sides, height):
    points = np.array(list(itertools.product((0, sides[0]), (0, sides[1]), (height,))), np.float32)
    points[:, :2] += datum
    points = np.roll(points, axis - 2, axis=1)
    plane = (*(np.arange(3) == axis).astype(float), 0.0)
    with warnings.catch_warnings(record=True) as seen:
        got = vol(points, plane)
    print(got, [str(w.message) for w in seen])
    assert got == pytest.approx(sides[0] * sides[1] * height, rel=1e-12)
    assert any("thin surface" in str(w.message) for w in seen)


@pytest.mark.parametrize("size", [(1, 1, 1), (2, 3, 5), (0.002, 0.003, 0.005)])
def test_box_standing_on_the_plane(size):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert vol(CUBE * size) == pytest.approx(np.prod(size), rel=1e-12)      # length x width x height


def test_tilted_plane_with_rounding():
    # the same 2x3x5 box and its ground plane, both turned; "on the plane" is then only true to 1e-16
    a, b = 0.7, 0.4
    R = (np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
         @ np.array([[np.cos(b), 0, np.sin(b)], [0, 1, 0], [-np.sin(b), 0, np.cos(b)]]))
    shift = np.array([10.0, -20.0, 30.0])
    n = R[:, 2]
    assert vol((CUBE * [2, 3, 5]) @ R.T + shift, (*(3 * n), -3 * n @ shift)) == pytest.approx(30, rel=1e-9)


def test_cut_body_tells_both_numbers():
    with pytest.warns(UserWarning, match="= 0[.].*has 1[.]"):                 # half of a 1x1x2 box is 1
        vol(CUBE * [1, 1, 2] - [0, 0, 1])


def test_ground_around_the_object_is_not_added_to_it():
    x = np.linspace(-10, 10, 21)
    ground = np.array([[a, b, 0.0] for a in x for b in x])
    box = np.array([[a, b, c] for a in (0.5, 2.5) for b in (0.5, 3.5) for c in np.linspace(0, 5, 101)])
    with pytest.warns(UserWarning, match="ground"):
        assert vol(np.vstack([box, ground])) == pytest.approx(30, rel=0.02)      # 2 x 3 x 5


def test_cone_on_its_base_is_silent():
    a = np.linspace(0, 2 * np.pi, 200, endpoint=False)
    z = np.linspace(0, 1, 11)
    P = np.array([[(1 - h) * np.cos(t), (1 - h) * np.sin(t), 3 * h] for h in z for t in a])
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert vol(P) == pytest.approx(np.pi, rel=1e-3)                          # pi r^2 h / 3


def test_body_clear_of_the_plane_is_silent():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert vol(CUBE + [0, 0, 3]) == pytest.approx(1, rel=1e-12)
        assert vol(CUBE - [0, 0, 3]) == 0.0
        assert vol(CUBE - [0, 0, 1]) == 0.0                           # hangs below, touches the plane


# float32 clouds on a tilted plane, and bodies wider at the base, given by their corners.
vol = o.volume_object_model_3d_relative_to_plane
CUBE = np.array(list(itertools.product((0.0, 1.0), repeat=3)))


def turned(P):
    q, _ = np.linalg.qr(np.array([[1.0, 2, 3], [-2, 1, 0.5], [0.3, -1, 2]]))
    q *= np.sign(np.linalg.det(q))
    s = np.array([10.0, -20.0, 30.0])
    return P @ q.T + s, (*q[:, 2], -q[:, 2] @ s)


def test_float32_box_on_a_tilted_plane():
    P, plane = turned(CUBE * [2, 3, 5])
    assert vol(P.astype(np.float32), plane) == pytest.approx(30, rel=1e-4)      # 2 x 3 x 5


def test_frustum_and_pyramid_from_their_corners():
    F = CUBE * [4, 4, 1]
    F[F[:, 2] > 0, :2] = F[F[:, 2] > 0, :2] / 4 + 1.5                            # top 1x1, base 4x4
    A = np.array([[0.0, 0, 0], [3, 0, 0], [3, 2, 0], [0, 2, 0], [1, 1, 5]])
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert vol(F) == pytest.approx((16 + 1 + 4) / 3)                         # h/3 (A + B + sqrt(AB))
        assert vol(A) == pytest.approx(3 * 2 * 5 / 3)
        assert vol(*turned(F)) == pytest.approx(7)
