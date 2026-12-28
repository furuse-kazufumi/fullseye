"""The second independent review of 1.3.9, part E: photos and outlines from own formulas."""
import math

import numpy as np
import pytest

import labelflatten as lf
from test_labelflatten_rev139e import _around, _rim, cam, frame, pix, tangent


# ---- 1. pixels that are not square -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("fx,fy,d", [(1600.0, 700.0, (0.6, -0.8, 0.05)), (600.0, 1500.0, (-0.75, 0.5, 0.1))])
def test_1_down_or_right_is_told_in_pixels(fx, fy, d):
    """The axis runs right (or down) in the pixels though up (or left) more in space."""
    K, R = np.array([[fx, 0, 450], [0, fy, 450], [0, 0, 1.0]]), 20.0
    A, d, n, _ = frame((2.0, 3.0, 260.0), d)
    assert d[0] + d[1] < 0
    can = lf.cylinder_from_edges(tangent(A, d, R, K, np.linspace(-20, 20, 11)), K, R)
    step = np.diff(pix(np.array([A + R * n, A + 5 * can["axis_dir_mm"] + R * n]), K), axis=0)[0]
    assert step.sum() > 0 and can["axis_dir_mm"] @ d == pytest.approx(1, abs=1e-9)
    apex, half = A - 150 * d, math.radians(5)
    cup = lf.cone_flatten(np.zeros((900, 900)), K, apex, d, 5.0, mm_per_px=0.5, slant_range_mm=(130, 170), phi_range_deg=(-20, 20))
    i = np.unravel_index(np.argmin(np.hypot(cup["rho_mm"] - 150 / math.cos(half), cup["phi_deg"])), cup["rho_mm"].shape)
    way = cup["image_rc"][:, i[0] + 8, i[1]] - cup["image_rc"][:, i[0] - 8, i[1]]
    assert way.sum() > 0                                               # further down the flat picture is further down or right in the photo
