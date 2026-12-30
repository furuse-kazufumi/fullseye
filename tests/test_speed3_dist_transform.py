import numpy as np
from scipy import ndimage

import ops
import tilestat
from ops import _bin, _norm, _require_finite_image
from speed3_support import assert_same, check_registry, region_cases


def old_impl(v, a, b):
    _require_finite_image(v, "dist_transform")
    m = _bin(v)
    if m.size and m.all():
        return np.ones(m.shape, np.float64)       # 背景なし -> どこも最遠 = 正規化 1.0
    return _norm(ndimage.distance_transform_edt(m))


def test_dist_transform_matches_original():
    check_registry("dist_transform", old_impl, region_cases())


def test_dist_transform_preserves_the_tile_statistics_coordinates():
    image = np.zeros((91, 85))
    image[11:42, 15:48] = 1.0
    shapes = []

    class Stats:
        def stat(self, kind, args, values, reduce):
            assert kind == "max"
            shapes.append(values.shape)
            return reduce(values[5:-5, 5:-5])

    with tilestat.active(Stats()):
        expected = old_impl(image, .5, .5)
        actual = ops._dist_transform(image, .5, .5)
    assert shapes == [image.shape, image.shape]
    assert_same(actual, expected, "tile statistics")
