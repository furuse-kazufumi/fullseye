import numpy as np
import pytest

import transforms


H2 = np.array([[1.0, 0.0, 0.0],
               [0.0, 1.0, 0.0],
               [1.0, 0.0, 1.0]])
H3 = np.eye(4)
H3[3, :] = [1.0, 0.0, 0.0, 1.0]
H3P = np.eye(4)
H3P[2, :] = [1.0, 0.0, 0.0, 1.0]


@pytest.mark.parametrize("call", [
    lambda: transforms.projective_trans_point_2d(H2, -1.0, 2.0),
    lambda: transforms.projective_trans_pixel(H2, 2.0, -1.0),
    lambda: transforms.projective_trans_point_3d(H3, -1.0, 2.0, 3.0),
    lambda: transforms.hom_mat3d_project(H3P, -1.0, 2.0, 3.0),
    lambda: transforms.projective_trans_hom_point_3d(
        np.array([[-1.0, 2.0, 3.0, 1.0]]), H3),
])
def test_projective_transform_rejects_point_at_infinity(call):
    with pytest.raises(ValueError, match="infinity"):
        call()


def test_warp_map_rejects_horizon_pixel():
    with pytest.raises(ValueError, match="infinity"):
        transforms.gen_image_warp_map(H2, (3, 3))
