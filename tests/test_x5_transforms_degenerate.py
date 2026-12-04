import numpy as np
import pytest

from transforms import vector_to_hom_mat3d


def test_vector_to_hom_mat3d_rejects_collinear_correspondences():
    source = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [2.0, 0.0, 0.0]])
    target = source + np.array([3.0, 4.0, 5.0])
    with pytest.raises(ValueError, match="non-collinear"):
        vector_to_hom_mat3d(source, target)


def test_vector_to_hom_mat3d_still_fits_a_non_collinear_rigid_set():
    source = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
    rotation = np.array([[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]])
    translation = np.array([3.0, 4.0, 5.0])
    transform = vector_to_hom_mat3d(source, source @ rotation.T + translation)
    assert np.allclose(transform[:3, :3], rotation)
    assert np.allclose(transform[:3, 3], translation)
