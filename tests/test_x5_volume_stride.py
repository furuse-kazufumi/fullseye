import numpy as np

import volops


def test_volume_downsample_stride_drops_trailing_partial_blocks():
    volume = np.arange(125, dtype=np.float64).reshape(5, 5, 5)
    out = volops.volume_downsample(volume, 2, mode="stride")
    expected = volume[:4:2, :4:2, :4:2]
    assert out.shape == (2, 2, 2)
    assert np.array_equal(out, expected)
    assert out[-1, -1, -1] == 62.0
