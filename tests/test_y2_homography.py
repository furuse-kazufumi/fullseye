import numpy as np
import pytest

import calib
import transforms


@pytest.mark.parametrize("fn", [calib.vector_to_hom_mat2d, transforms.vector_to_proj_hom_mat2d])
def test_homography_requires_four_pairs(fn):
    src = np.array([[0.0, 0.0], [1.0, 0.0], [0.0, 1.0]])
    with pytest.raises(ValueError, match="at least 4"):
        fn(src, src + [10.0, 20.0])


@pytest.mark.parametrize("fn", [calib.vector_to_hom_mat2d, transforms.vector_to_proj_hom_mat2d])
def test_homography_rejects_collinear_pairs(fn):
    src = np.array([[0.0, 0.0], [1.0, 0.0], [2.0, 0.0], [3.0, 0.0]])
    with pytest.raises(ValueError, match="rank-deficient"):
        fn(src, 2.0 * src + [1.0, 4.0])
