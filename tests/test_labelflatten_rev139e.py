"""The findings of the independent review of 1.3.9, part E: every photo and outline here is made from own formulas."""
import math

import numpy as np
import pytest

import labelflatten as lf


def frame(A, d):
    """Unit axis, the way to the camera across it, and the right-hand side for an axis that runs down."""
    A, d = np.asarray(A, float), np.asarray(d, float) / np.linalg.norm(d)
    n = -(A - (A @ d) * d)
    n = n / np.linalg.norm(n)
    return A, d, n, np.cross(n, d)


def pix(P, K, bend=lambda x, y: (x, y)):
    x, y = bend(P[..., 0] / P[..., 2], P[..., 1] / P[..., 2])
    return np.stack([K[1, 1] * y + K[1, 2], K[0, 0] * x + K[0, 2]], -1)


def tangent(A, d, R, K, s, tau=0.0, **kw):
    """The two outlines of the surface with radius R + s tau, at the lengths s (one array, or one for each side)."""
    A, d, n, r = frame(A, d)
    out = []
    for sg, ss in zip((-1, 1), s if isinstance(s, tuple) else (s, s)):
        ss = np.asarray(ss, float)
        # normal . (surface point) = 0 with the normal n cos + r sin - tau d; the radius cancels but for the apex
        apex = A - (R / tau) * d if tau else A
        h = -(apex - (apex @ d) * d) @ n
        c = (R / h) if not tau else -tau * (apex @ d) / h
        ph = sg * math.acos(c)
        out.append(pix(A + ss[:, None] * d + (R + ss * tau)[:, None] * (math.cos(ph) * n + math.sin(ph) * r), K, **kw))
    return out


def cam(f, h, w):
    return np.array([[f, 0, w / 2], [0, f, h / 2], [0, 0, 1.0]])


# ---- 12. the axis point nearest the camera may lie behind it --------------------------------------------------------------------

@pytest.mark.parametrize("A,d,R", [((10.0, 90.0, 150.0), (0.0, -0.2, -0.95), 14.0), ((-120.0, 20.0, 170.0), (0.35, 0.1, -0.9), 12.0)])
def test_12_a_part_whose_nearest_axis_point_is_behind_the_camera(A, d, R):
    K = cam(500, 900, 1100)
    A, d, *_ = frame(A, d)
    near = A - (A @ d) * d
    assert near[2] < 0
    can = lf.cylinder_from_edges(tangent(A, d, R, K, np.linspace(-20, 20, 12)), K, R)
    assert can["axis_point_mm"] == pytest.approx(near, abs=1e-6) and abs(can["axis_dir_mm"] @ d) == pytest.approx(1, abs=1e-9)
    s0 = float((A - can["axis_point_mm"]) @ can["axis_dir_mm"])
    flat = lf.cylinder_flatten(np.zeros((900, 1100)), K, can["axis_point_mm"], can["axis_dir_mm"], R, mm_per_px=0.5,
                               s_range_mm=(s0 - 15, s0 + 15), phi_range_deg=(-20, 20))
    assert (flat["flags"] < 3).all()


# ---- 13. edges that cross --------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("left,right", [(((100, 300), (700, 520)), ((90, 500), (710, 280))), (((300, 100), (420, 800)), ((420, 120), (290, 790)))])
def test_13_edges_that_cross_are_refused(left, right):
    K = cam(1000, 800, 900)
    ed = [np.linspace(*map(np.array, e), 10) for e in (left, right)]
    with pytest.raises(ValueError, match="cross"):
        lf.cylinder_from_edges(ed, K, 25.0)
    # the same slopes, further apart: the lines would meet outside the points, as a cup's do
    assert lf.cylinder_from_edges([ed[0] + (0, -300) if left[0][0] == 100 else ed[0] + (-150, 0), ed[1]], K, 25.0)["distance_mm"] > 0
