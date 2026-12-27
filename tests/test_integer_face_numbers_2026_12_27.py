# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Vertex number 1.9 is refused, not read as 1."""
import numpy as np
import pytest
import driveterrain
import driveworld
import fileio
import geodesic3d
import geompred

V = np.array([[0.0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]])
F = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])            # outward, volume 1/6
CALLS = {
    "ply_ascii": lambda f: fileio.mesh_write_ply({"vertices": V, "faces": f}, binary=False),
    "ply_binary": lambda f: fileio.mesh_write_ply({"vertices": V, "faces": f}, binary=True),
    "geodesic": lambda f: geodesic3d.geodesic_mesh(V, f, 0).tolist(),
    "polytope": lambda f: geompred.point_in_convex_polytope([0.1, 0.1, 0.1], V, f),
    "orientation": lambda f: geompred.mesh_orientation_consistent(f),
    "volume": lambda f: driveterrain.mesh_signed_volume(V, f),
    "world": lambda f: driveworld.world_add(driveworld._empty_world(), V, f, 1, (1, 1, 1)),
}


@pytest.mark.parametrize("name", CALLS)
def test_fraction_refused_whole_numbers_kept(name):
    call = CALLS[name]
    for bad in (F + 0.9, F.astype(float) + [0, 0, 0.5]):
        with pytest.raises(ValueError, match="integer"):
            call(np.minimum(bad, 2.9))
    assert call(F.astype(float)) == call(F) == call(F.tolist())


def test_values():
    assert CALLS["volume"](F) == pytest.approx(1 / 6) and CALLS["polytope"](F) == 1
    assert CALLS["geodesic"](F) == [0, 1, 1, 1]


# Whole numbers in an object array were accepted before and still are; fractions in one are not.
@pytest.mark.parametrize("name", CALLS)
def test_object_array(name):
    assert CALLS[name](F.astype(object)) == CALLS[name](F)
    bad = F.astype(object)
    bad[0, 0] = 0.5
    with pytest.raises(ValueError, match="integer"):
        CALLS[name](bad)
