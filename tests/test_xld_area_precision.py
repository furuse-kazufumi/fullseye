"""回帰: 符号なし座標と遠い原点 / Regression: unsigned and translated contours."""

import numpy as np
import pytest

import fullseye as fs
from contours_xld import _signed_area


@pytest.mark.parametrize("dtype,row,col,width,height", [
    ("u1", 131, 101, 21, 17), (">u2", 35_000, 48_000, 317, 149),
])
def test_unsigned_contour_metrics(dtype, row, col, width, height):
    points = np.array([(row, col), (row, col + width), (row + height, col + width),
                       (row + height, col), (row, col)], dtype=dtype)
    contour = {"shape": (65_536, 65_536), "cs": [points]}
    result = fs.apply(contour, "area_center_xld")
    length = fs.apply(contour, "length_xld")
    print(dtype, result, length)
    assert result == pytest.approx([width * height, row + height / 2, col + width / 2])
    assert length == 2 * (height + width)
    for op in ("compactness_xld", "circularity_xld", "convexity_xld"):
        reference = {"shape": contour["shape"], "cs": [points.astype(float)]}
        assert fs.apply(contour, op) == pytest.approx(fs.apply(reference, op), rel=2.3e-10)


@pytest.mark.parametrize("row,col,width,height", [
    (2.0**30, -(2.0**30), 13, 5), (2.0**33, 2.0**32, 29, 12),
])
def test_translated_contour_metrics(row, col, width, height):
    # 直角三角形 / Right triangle.
    points = np.array([(row, col), (row, col + width), (row + height, col), (row, col)])
    contour = {"shape": (1, 1), "cs": [points]}
    result = fs.apply(contour, "area_center_xld")
    summed = fs.apply(contour, "xg_area_center")
    print(result, summed)
    assert result[0] == width * height / 2
    assert result[1] == row + height / 3
    assert result[2] == col + width / 3
    assert summed == width * height / 2
    assert _signed_area(points) == width * height / 2
    assert _signed_area(points[::-1]) == -width * height / 2
    local = {"shape": (1, 1), "cs": [points - points[0]]}
    for op in ("compactness_xld", "circularity_xld", "convexity_xld"):
        assert fs.apply(contour, op) == pytest.approx(fs.apply(local, op), rel=2.3e-10)
