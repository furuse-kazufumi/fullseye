import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from feat_fpfh import compute_fpfh
from pointcloud import fpfh


@pytest.mark.parametrize("seed,angles", [(12, (19, -35, 68)), (28, (-64, 51, 17))])
@pytest.mark.parametrize("describe", [compute_fpfh, fpfh])
def test_fpfh_antiparallel_normals_stay_in_one_theta_bin(seed, angles, describe):
    rng = np.random.default_rng(seed)
    points = rng.normal(size=(23, 3))
    normals = np.zeros_like(points)
    normals[:, 2] = np.where(np.arange(len(points)) % 2, -1.0, 1.0)
    R = Rotation.from_euler("xyz", angles, degrees=True).as_matrix()
    reference = describe(points, normals, k=9)
    rotated = describe(points @ R.T, normals @ R.T, k=9)
    delta = np.max(np.abs(reference - rotated))
    print("largest bin difference", delta)
    assert reference[:, -1].min() > 0.0
    np.testing.assert_array_equal(reference[:, 22], 0.0)
    np.testing.assert_allclose(rotated, reference, atol=1e-11, rtol=0)
