# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Outside review of 2026-12-25, optics item 11. Truth: turning a group is the same as turning the ray the other way through the untouched group."""
import math
import numpy as np
import pytest
import lenstol as LT
import raytrace as RT


def turn(axis, deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]]) if axis == "y" else np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


P = np.array([[0.0, 0.0, -10.0], [1.0, -2.0, -10.0], [-1.5, 0.5, -10.0]])
D = np.array([[0.0, 0.0, 1.0], [0.01, 0.02, 1.0], [0.0, -0.03, 1.0]])
D = D / np.linalg.norm(D, axis=1, keepdims=True)


def exit_ray(tr, i, z):
    p, d = tr["points"][:, i + 1], tr["dirs"][:, i + 1]
    return p + ((z - p[:, 2]) / d[:, 2])[:, None] * d, d


@pytest.mark.parametrize("axis", ["x", "y"])
@pytest.mark.parametrize("surfaces", [
    [{"R": 50.0, "t": 20.0, "n": 1.5, "ap": 9.0}, {"R": -50.0, "t": 40.0, "n": 1.0}],
    [{"R": 50.0, "t": 6.0, "n": 1.5, "ap": 9.0}, {"R": -40.0, "t": 3.0, "n": 1.7, "tilt": (0.4, -0.3), "decenter": (0.1, -0.2)},
     {"R": 90.0, "t": 40.0, "n": 1.0}],
    [{"R": 80.0, "t": 6.0, "n": 1.5, "ap": 9.0}, {"R": -90.0, "t": 6.0, "n": 1.5, "mirror": True}, {"R": 80.0, "t": 40.0, "n": 1.0}]])
def test_group_turns_as_one_body(axis, surfaces):
    s = RT.lens_system(surfaces, stop=0)
    n, z = len(surfaces) - 1, RT._vertex_z(s, len(surfaces) - 1)
    g = LT._apply_row(s, {"kind": "group_tilt_deg", "surfaces": list(range(n + 1)), "axis": axis, "id": "g"}, 1.0)
    p, d = exit_ray(RT.trace_rays(g, P, D), n, z)
    Q = turn(axis, 1.0)                                          # pivot = first vertex = origin
    tr = RT.trace_rays(s, P @ Q, D @ Q)
    tr = {"points": tr["points"] @ Q.T, "dirs": tr["dirs"] @ Q.T}
    p2, d2 = exit_ray(tr, n, z)
    assert np.allclose(p, p2, atol=1e-10, rtol=0) and np.allclose(d, d2, atol=1e-12, rtol=0)


def test_rest_of_the_lens_stays_in_place():
    s = RT.lens_system([{"R": math.inf, "t": 5.0, "n": 1.0, "ap": 9.0}, {"R": 50.0, "t": 20.0, "n": 1.5}, {"R": -50.0, "t": 8.0, "n": 1.0},
                        {"R": 70.0, "t": 30.0, "n": 1.5}, {"R": math.inf, "t": 9.0, "n": 1.0}], stop=0, image_mm=9.0)
    row = {"kind": "group_tilt_deg", "surfaces": [1, 2], "axis": "y", "id": "g"}
    g = LT._apply_row(s, row, 2.0)
    assert [RT._vertex_z(g, i) for i in (0, 1, 3, 4)] == pytest.approx([0.0, 5.0, 33.0, 63.0], abs=1e-12)
    assert RT._vertex_z(g, 2) == pytest.approx(5.0 + 20.0 * math.cos(math.radians(2.0)), abs=1e-12)
    last = LT._apply_row(s, dict(row, surfaces=[3, 4]), 2.0)
    assert RT.trace_rays(last, P[:1], D[:1])["z_image_global"] == pytest.approx(72.0, abs=1e-12)

