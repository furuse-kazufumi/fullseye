"""回帰: 返した矩形の残差 / Regression: residuals of the returned rectangle."""

import numpy as np
import pytest

from measure import fit_rectangle2_lsq


@pytest.mark.parametrize("cy,cx,l1,l2", [(-11, 7, 34, 12), (8, -2, 17, 6)])
def test_rectangle_statistics_follow_a_single_update(cy, cx, l1, l2):
    t = np.linspace(-0.8, 0.8, 13)
    points = np.vstack([np.c_[cy - l2 + 0*t, cx + l1*t],
                        np.c_[cy + l2 + 0*t, cx + l1*t],
                        np.c_[cy + l2*t, cx - l1 + 0*t],
                        np.c_[cy + l2*t, cx + l1 + 0*t]])
    fit = fit_rectangle2_lsq(points, max_iter=1, init=dict(
        cy=cy - 0.2, cx=cx + 0.35, l1=l1 - 0.12, l2=l2 + 0.11, angle_deg=0,
    ))
    print(fit["rms"], fit["inlier_fraction"])
    assert [fit[k] for k in ("cy", "cx", "l1", "l2")] == pytest.approx([cy, cx, l1, l2])
    assert fit["rms"] == pytest.approx(0, abs=1e-12)
    assert fit["inlier_fraction"] == 1.0
