import fullseye as fs
import numpy as np
import pytest
from scipy.spatial.transform import Rotation


@pytest.mark.parametrize("seed,datum", [(71, [8e6, -3e6, 5e6]), (92, [-2e8, 4e8, 6e8])])
@pytest.mark.parametrize("gated", [False, True])
@pytest.mark.parametrize("reproducible", [False, True])
def test_point_to_plane_uses_local_rotation_lever_arms(seed, datum, gated, reproducible):
    rng = np.random.default_rng(seed)
    cloud = rng.uniform(-30, 30, size=(87, 3))
    normals = rng.normal(size=cloud.shape)
    normals /= np.linalg.norm(normals, axis=1, keepdims=True)
    datum = np.array(datum)
    rotation = Rotation.from_rotvec([0.019, -0.037, 0.026]).as_matrix()
    shift = np.array([-1.1, 0.6, 0.3])
    src = cloud + datum
    dst = cloud @ rotation.T + shift + datum
    initial_rotation = Rotation.from_rotvec([0.012, -0.031, 0.020]).as_matrix()
    init = (initial_rotation, datum - initial_rotation @ datum)
    options = dict(dst_normals=normals, init=init, reproducible=reproducible)
    if gated:
        got_r, got_t, aligned, rms, fitness = fs.point_to_plane_icp_gated(src, dst, 7.0, **options)
        assert fitness == 1.0
    else:
        got_r, got_t, aligned, rms = fs.point_to_plane_icp(src, dst, **options)
    np.testing.assert_allclose(aligned, dst, atol=4 * np.spacing(np.max(np.abs(datum))), rtol=0)
    np.testing.assert_allclose(got_r, rotation, atol=4e-10, rtol=0)
    np.testing.assert_allclose(src @ got_r.T + got_t, aligned, atol=8 * np.spacing(np.max(np.abs(datum))), rtol=0)
    assert rms < 2e-7
