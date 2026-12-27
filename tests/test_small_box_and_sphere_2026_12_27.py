# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Smallest box / sphere do not depend on the unit of length."""
import numpy as np
import pytest
import measure3d

g = np.random.default_rng(3)


def rotated_box():
    P = (g.random((12, 3)) - 0.5) * [6, 4, 2]
    P = np.vstack([P, np.array([[x, y, z] for x in (-3, 3) for y in (-2, 2) for z in (-1, 1)])])
    q, _ = np.linalg.qr(np.array([[1.0, 2, 3], [-2, 1, 0.5], [0.3, -1, 2]]))
    return P @ q.T


BOX = rotated_box()
BLOB = g.normal(size=(14, 3)) * [1.5, 1.2, 1.0]
u = g.normal(size=(12, 3))
u /= np.linalg.norm(u, axis=1)[:, None]
TETRA = np.array([[1, 1, 1], [1, -1, -1], [-1, 1, -1], [-1, -1, 1]]) / np.sqrt(3)
SPHERE = np.vstack([TETRA, 0.9 * u, 0.5 * u]) * 2.5          # the 4 corners fix the sphere: radius 2.5


@pytest.mark.parametrize("unit", [1e3, 1.0, 1e-6])
def test_box_of_known_size(unit):
    r = measure3d.smallest_box3(BOX * unit)
    assert r["volume"] / unit ** 3 == pytest.approx(48, rel=1e-6)          # 6 * 4 * 2
    assert np.allclose(np.asarray(r["size"]) / unit, [6, 4, 2], rtol=1e-6)


def test_box_of_a_blob_is_the_same_in_every_unit():
    v = [measure3d.smallest_box3(BLOB * u)["volume"] / u ** 3 for u in (1.0, 1e-3, 1e-5, 1e-6)]
    assert np.allclose(v, v[0], rtol=1e-6)


@pytest.mark.parametrize("unit", [1e3, 1.0, 1e-3, 1e-6, 1e-7, 1e-9])
def test_sphere_of_known_radius(unit):
    r = measure3d.smallest_sphere3(SPHERE * unit)
    assert r["r"] / unit == pytest.approx(2.5, rel=1e-6)
