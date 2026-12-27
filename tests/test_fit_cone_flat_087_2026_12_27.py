"""R087 FIT-CONE: a very flat cone seen a quarter of the way round keeps its axis.

Nine synthetic points on a cone of full angle 168 degrees, three on each of three circles, cover
90 degrees of the circle. The old start values used the radius measured from a line through the
centroid, which is far from the axis here, and the fit settled with the axis 7 to 10 degrees off.
"""
import numpy as np
import pytest

pytest.importorskip("scipy")

import fit_primitives_ext as FE


def _flat_quarter_cone(seed, full_angle=168.0, cover=90.0, noise=2e-5):
    rng = np.random.default_rng(seed)
    axis = rng.normal(size=3)
    axis /= np.linalg.norm(axis)
    e1 = np.cross(axis, [1.0, 0.0, 0.0] if abs(axis[0]) < 0.9 else [0.0, 1.0, 0.0])
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(axis, e1)
    h = np.radians(full_angle / 2.0)
    apex = rng.uniform(-1.0, 1.0, 3)
    points = []
    for r in (0.70, 0.90, 1.10):
        for a in np.radians((0.0, cover / 2.0, cover)):
            a = a + np.radians(rng.uniform(-3.0, 3.0)) * (0.0 < a < np.radians(cover))
            u = np.cos(a) * e1 + np.sin(a) * e2
            normal = np.cos(h) * u - np.sin(h) * axis
            points.append(apex + r * u + r / np.tan(h) * axis + rng.normal(0.0, noise) * normal)
    return np.array(points), axis, apex, h


# 14 to 130: the linear start was right, but the first step of the fit left it for another valley (13 of 200
# seeds, axis 7 to 10 degrees off) while the axis was three free numbers instead of two tilts.
@pytest.mark.parametrize("seed", [*range(6), 14, 67, 74, 87, 96, 98, 116, 130])
def test_flat_quarter_cone_keeps_its_axis(seed):
    P, axis, apex, h = _flat_quarter_cone(seed)
    q = FE.fit_cone(P)
    v = np.asarray(q["axis"], dtype=float)
    off = np.degrees(np.arctan2(np.linalg.norm(np.cross(v, axis)), abs(v @ axis)))
    d = (P - apex) @ axis
    rho = np.linalg.norm(P - apex - np.outer(d, axis), axis=1)
    true_residual = np.sqrt(np.mean((d * np.sin(h) - rho * np.cos(h)) ** 2))
    assert off < 0.5
    assert abs(np.degrees(q["half_angle"]) - 84.0) < 0.05
    assert q["residual"] <= 2.0 * true_residual
