import fullseye as fs
import numpy as np
import pytest
from scipy.spatial.transform import Rotation


@pytest.mark.parametrize("seed,planar,size,datum", [
    (124, False, 0.125, [2e9, -3e9, 1e9]),
    (865, True, 0.03125, [-1e9, 2e9, 1e9]),
])
def test_solve_pnp_uses_a_local_object_frame(seed, planar, size, datum):
    points = np.random.default_rng(seed).integers(-75, 76, size=(32, 3)) * size
    if planar:
        points[:, 2] = 0
    camera = np.array([[810, -21, 320], [0, 1040, 260], [0, 0, 1.0]])
    rotation = Rotation.from_rotvec([-0.29, 0.24, -0.12]).as_matrix()
    xyz = points @ rotation.T + size * np.array([28, -19, 321])
    uv = (xyz @ camera[:2].T) / xyz[:, 2, None]
    shifted = points + datum
    for refine in (True, False):
        r, t, rms = fs.solve_pnp(shifted, uv, camera, refine=refine)
        projected, _ = fs.project_points(shifted, camera, r, t)
        assert rms == np.sqrt(np.mean(np.linalg.norm(projected - uv, axis=1) ** 2))
        assert rms < 1e-4, (rms, refine)
        np.testing.assert_allclose(r, rotation, atol=1e-10, rtol=0)
        np.testing.assert_allclose(shifted @ r.T + t, xyz, atol=2e-6, rtol=0)
