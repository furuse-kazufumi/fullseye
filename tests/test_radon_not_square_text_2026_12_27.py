"""A non-square slice: the forward operator squeezes its diagonal into W columns, and its text says so."""
import backends_tomo
import numpy as np


def test_the_text_tells_what_to_do():
    assert "Pad the slice to a square" in " ".join(backends_tomo.tm_radon_forward.__doc__.split())


def test_the_padded_slice_comes_back_in_place():
    z = np.zeros((80, 128))
    z[36:44, 90:98] = 1.0                                        # centre (39.5, 93.5)
    sq = np.pad(z, ((24, 24), (0, 0)))
    r = backends_tomo.tm_fbp_reconstruct(backends_tomo.tm_radon_forward(sq, 1.0, 0.5), 0.5, 0.0)[24:-24]
    r = np.where(r > 0.5 * r.max(), r, 0.0)
    y, x = np.indices(r.shape)
    assert abs((r * y).sum() / r.sum() - 39.5) < 1.0 and abs((r * x).sum() / r.sum() - 93.5) < 1.0
