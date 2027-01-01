"""Areas, centres, volumes and inertia must not depend on where the shape lies."""
from __future__ import annotations

import warnings

import numpy as np
import pytest

import cadplane
import contours_xld
import diabolo
import drivecourse
import drivedecide
import drivejapan
import driveplateau
import driveterrain
import driveworld
import ductflow
import geompred
import goodshape
import kendamaworld
import locomotion
import mesh_props
import meshrepair
import planeconv
import stepmesh

L_SHAPE = np.array([[0, 0], [6, 0], [6, 2], [2, 2], [2, 5], [0, 5.0]])           # area 18
SHIFTS = [(0.0, 0.0), (5e5, 4e6), (1e8, 1e8), (1e9, -1e9)]
AREAS = {
    "drivecourse.polygon_area": drivecourse.polygon_area,
    "driveplateau.polygon_area": driveplateau.polygon_area,
    "driveplateau._shoelace_latlon": driveplateau._shoelace_latlon,
    "drivedecide._area": drivedecide._area,
    "drivejapan._signed_area": drivejapan._signed_area,
    "driveworld._signed_area": driveworld._signed_area,
    "kendamaworld._profile_area": kendamaworld._profile_area,
    "cadplane._area": cadplane._area,
    "contours_xld._signed_area": contours_xld._signed_area,
    "planeconv._area": planeconv._area,
    "ductflow._area": ductflow._area,
    "goodshape._area": goodshape._area,
    "stepmesh._area2": lambda p: stepmesh._area2(p) / 2,
    "geompred._signed_ring_area": geompred._signed_ring_area,
    "diabolo._poly_moments": lambda p: diabolo._poly_moments(p)[0],
}


def test_enough_places_are_looked_at():
    assert len(AREAS) >= 15


@pytest.mark.parametrize("name", AREAS)
def test_area_is_the_same_everywhere(name):
    for shift in SHIFTS:
        assert abs(AREAS[name](L_SHAPE + shift)) == 18.0, shift


def test_small_outline_on_map_coordinates():
    rng = np.random.default_rng(0)
    for _ in range(50):
        a = np.sort(rng.uniform(0, 2 * np.pi, 5))
        p = np.c_[np.cos(a), np.sin(a)] * 0.05 + (5e5, 4e6)
        near = p - p[0]                                                 # exact: the points lie within a factor of two
        assert driveplateau.polygon_area(p) == pytest.approx(driveplateau.polygon_area(near), rel=2.3e-10)


def test_orientation_and_empty_outline():
    assert driveplateau.polygon_area(L_SHAPE + 1e9) == 18.0
    assert driveplateau.polygon_area(L_SHAPE[::-1] + 1e9) == -18.0
    assert geompred._signed_ring_area(np.zeros((0, 2))) == 0.0


def test_centres_and_second_moments():
    square = np.array([[0, 0], [1, 0], [1, 1], [0, 1.0]])
    for shift in SHIFTS:
        assert np.array_equal(locomotion.support_polygon(square + shift)["centroid"], np.add(shift, 0.5))
        _, cx, cy, sxx, sxy, syy = diabolo._poly_moments(square + shift)
        assert (cx, cy) == (shift[0] + 0.5, shift[1] + 0.5)
        assert (sxx, sxy, syy) == pytest.approx((1 / 12, 0.0, 1 / 12), rel=2.3e-10, abs=1e-15)
    assert geompred._ring_centroid(np.zeros((3, 2))) == (0.0, None)


def _box():
    v = np.array([[x, y, z] for x in (0, 1.0) for y in (0, 2.0) for z in (0, 4.0)])
    f = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1],
                  [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]])
    return v, f


@pytest.mark.parametrize("shift", [(0, 0, 0), (1000, 2000, 50), (5e5, 4e6, 10), (1e9, 1e9, 1e9)])
def test_volume_and_inertia_of_a_box(shift):
    v, f = _box()
    p = v + np.asarray(shift, float)
    for volume in (mesh_props.mesh_volume((p, f)), driveterrain.mesh_signed_volume(p, f), meshrepair._signed_volume(p, f)):
        assert volume == pytest.approx(8.0, rel=2.3e-10)
    assert mesh_props.mesh_volume((p, f[:, ::-1])) == pytest.approx(-8.0, rel=2.3e-10)
    got = meshrepair.inertia_tensor(p, f)
    assert got["com"] == pytest.approx(np.add(shift, (0.5, 1.0, 2.0)), rel=2.3e-10)
    assert got["inertia"] == pytest.approx(8 / 12 * np.diag([20.0, 17.0, 5.0]), rel=2.3e-10, abs=1e-9)


def test_open_mesh_still_counts_from_the_origin():
    v, f = _box()
    p, f = v + 10.0, f[1:]
    direct = float(np.einsum("ij,ij->i", p[f[:, 0]], np.cross(p[f[:, 1]], p[f[:, 2]])).sum() / 6)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        assert mesh_props.mesh_volume((p, f)) == pytest.approx(direct, rel=2.3e-10)
