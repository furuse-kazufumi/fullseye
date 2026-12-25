"""R136 NORMAL-SIGN: a flat neighbourhood gets its normal sign from a fixed rule.

Where the centroid lies in the tangent plane the orientation test is zero
but for rounding, and the sign used to come from the eigenvector that the
LAPACK build returned, so a plane moved or turned could flip its normals.
"""
import numpy as np
import pytest

import fullseye

OPS = ["tb_estimate_point_normals", "tb_estimate_normals"]


def _plane(angle, shift, normal_axis=2):
    yy, xx = np.mgrid[0:6, 0:7]
    p = np.c_[xx.ravel(), yy.ravel(), np.zeros(42)].astype(float)
    c, s = np.cos(angle), np.sin(angle)
    rot = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])
    p = p @ rot.T + shift
    return np.roll(p, normal_axis - 2, axis=1)


@pytest.mark.parametrize("op", OPS)
@pytest.mark.parametrize("axis", [0, 1, 2])
def test_plane_normals_follow_the_fixed_rule_in_every_pose(op, axis):
    pytest.importorskip("scipy.spatial")
    want = np.zeros(3)
    want[axis] = 1.0
    for angle in (0.0, 0.3, 1.1, 2.0, -0.7):
        for shift in ([0.0, 0.0, 0.0], [0.1, 0.2, 0.3], [-5.0, 3.0, 2.5]):
            n = np.asarray(fullseye.apply(_plane(angle, shift, axis), op, a=0.5, b=0.5, on_error="raise"))
            np.testing.assert_allclose(n, np.tile(want, (len(n), 1)), atol=1e-9)


@pytest.mark.parametrize("op", OPS)
def test_curved_surfaces_keep_the_outward_rule(op):
    pytest.importorskip("scipy.spatial")
    rng = np.random.default_rng(3)
    q = rng.normal(size=(200, 3))
    q /= np.linalg.norm(q, axis=1, keepdims=True)
    n = np.asarray(fullseye.apply(q * 2.0 + 1.0, op, a=0.5, b=0.5, on_error="raise"))
    assert np.all(np.einsum("ni,ni->n", n, q) > 0.9)
