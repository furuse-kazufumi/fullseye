import numpy as np
import pytest

import mesh
import mesh_decimate
import mesh_smooth


V = np.array([
    [0.0, 0.0, 0.0],
    [1.0, 0.0, 0.0],
    [0.0, 1.0, 0.0],
    [0.0, 0.0, 1.0],
])
F_FRACTIONAL = np.array([
    [0.0, 1.0, 2.9],
    [0.0, 1.0, 3.0],
    [0.0, 2.0, 3.0],
    [1.0, 2.0, 3.0],
])


@pytest.mark.parametrize("call", [
    lambda path: mesh.write_mesh(path, V, F_FRACTIONAL),
    lambda path: mesh.sample_surface(V, F_FRACTIONAL, 4),
    lambda path: mesh.voxelize(V, F_FRACTIONAL, 0.25),
    lambda path: mesh_decimate.decimate_qem_manifold(V, F_FRACTIONAL, 4),
    lambda path: mesh_smooth.laplacian_smooth((V, F_FRACTIONAL), iters=1),
])
def test_fractional_face_indices_are_rejected(tmp_path, call):
    with pytest.raises(ValueError, match="integer"):
        call(tmp_path / "fractional.obj")
