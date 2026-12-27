"""R087 RING-DOC: ring_artifact_remove states that a ring which changes during the scan stays."""
import numpy as np

import tomography


def test_the_docstring_states_the_limit():
    assert "drifts during" in tomography.ring_artifact_remove.__doc__


def test_a_ring_that_changes_with_the_angle_is_only_partly_removed():
    rng = np.random.default_rng(0)
    n_ang, n_det = 180, 64
    x = np.linspace(-1.0, 1.0, n_det)
    sino = np.tile(np.sqrt(np.clip(1.0 - x * x, 0.0, None)), (n_ang, 1))
    constant = sino.copy()
    constant[:, 30] += 0.05
    drifting = sino.copy()
    drifting[:, 30] += 0.05 * np.linspace(0.0, 2.0, n_ang)         # the same mean, but it grows during the scan
    left_constant = np.abs(tomography.ring_artifact_remove(constant) - sino)[:, 30].mean()
    left_drifting = np.abs(tomography.ring_artifact_remove(drifting) - sino)[:, 30].mean()
    assert left_constant < 0.05 * 0.05
    assert left_drifting > 0.3 * 0.05
