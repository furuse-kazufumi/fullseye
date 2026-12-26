"""Truth: in two dimensions a normal sample lies farther out than d with the probability exp(-d^2 / 2)."""
import numpy as np
import pytest
import final_genuine as fg


def test_gmm_rejection():
    d = np.linspace(0, 5, 26); F = np.stack([d * 0.6, d * 0.8], -1)[None]        # distance d from class 0
    means, covs = [[0, 0], [100, 100]], [np.eye(2), np.eye(2)]
    for t in (0.0, 1e-3, 0.5, 1.0):
        want = np.where(np.exp(-d * d / 2) < t, -1, 0)
        assert np.array_equal(fg.classify_image_class_gmm(F, means, covs, None, t)[0], want)
    assert (fg.classify_image_class_gmm(F, means, covs) == 0).all()
    with pytest.raises(ValueError):
        fg.classify_image_class_gmm(F, means, covs, None, 3.0)
