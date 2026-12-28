"""回帰: 遠い座標での外接矩形 / Regression: bounding rectangles at a distant origin."""

import numpy as np
import pytest

from measure import fit_rectangle2


@pytest.mark.parametrize("cy,cx,scale,a,b", [
    (2.0**30, -(2.0**30), 2.0**-21, 21, 4),
    (2.0**32, 2.0**31, 2.0**-18, 37, 9),
    (2.0**13, 2.0**14, 2.0**-36, 23, 7),
])
def test_bounding_rectangle_projects_in_local_coordinates(cy, cx, scale, a, b):
    # 3-4-5 の回転を、丸めずに平行移動できる整数座標で表す。
    # Use integer coordinates for a 3-4-5 rotation with exact translation.
    rc = np.array([[-a, -b], [-a, b], [a, b], [a, -b]]) @ [[3, 4], [4, -3]]
    local = rc * scale
    points = local + [cy, cx]
    np.testing.assert_array_equal(points - [cy, cx], local)
    fit = fit_rectangle2(points)
    print(fit["l1"], fit["l2"], fit["rms"])
    assert (fit["cy"], fit["cx"]) == (cy, cx)
    assert (fit["l1"], fit["l2"]) == pytest.approx((5*a*scale, 5*b*scale), abs=0, rel=2.3e-10)
    assert fit["rms"] <= 1e-12 * scale
