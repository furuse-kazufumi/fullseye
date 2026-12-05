import numpy as np
import pytest

import volops


def test_volume_downsample_rejects_fractional_factor_instead_of_truncating():
    volume = np.arange(125, dtype=np.float64).reshape(5, 5, 5)
    with pytest.raises(ValueError, match="integer"):
        volops.volume_downsample(volume, 1.5)


def test_volume_downsample_accepts_integer_valued_real_factor():
    volume = np.arange(125, dtype=np.float64).reshape(5, 5, 5)
    out = volops.volume_downsample(volume, np.float64(2.0))
    assert out.shape == (2, 2, 2)
    assert np.array_equal(out, volume[:4, :4, :4].reshape(2, 2, 2, 2, 2, 2).mean(axis=(1, 3, 5)))
