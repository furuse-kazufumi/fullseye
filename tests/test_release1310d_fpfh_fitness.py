import numpy as np
import pytest
from scipy.spatial import cKDTree

from feat_fpfh import register_fpfh


@pytest.mark.parametrize("seed,size", [(21, 79), (77, 99)])
def test_fpfh_fitness_matches_returned_pose(seed, size):
    rng = np.random.default_rng(seed)
    source = rng.uniform(-2.0, 2.0, (size, 3))
    normals = rng.normal(size=source.shape)
    normals /= np.linalg.norm(normals, axis=1)[:, None]
    target = source + [3.0, -2.0, 0.5] + rng.normal(0, 0.06, source.shape)
    cutoff = 0.112
    R, t, info = register_fpfh(source, target, normals, normals, voxel_size=0,
                               feature_k=18, inlier_thr=cutoff, ratio=None, ransac_iters=350, seed=seed)
    moved = source @ np.asarray(R).T + np.asarray(t)
    expected = np.mean(cKDTree(target).query(moved)[0] < cutoff)
    print("reported and measured fitness", info["fitness"], expected)
    assert expected > 0.5
    assert info["fitness"] == expected
    assert info["fpfh_bin_convention"] == "theta-pi-last_zero-upper"
