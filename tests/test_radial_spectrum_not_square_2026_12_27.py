"""Truth: known frequency per axis; no frequency above sqrt(0.5) cycles/pixel exists."""
import numpy as np
import pytest
import synth


@pytest.mark.parametrize("shape", [(128, 128), (128, 256), (128, 512), (512, 128), (1, 256)])
def test_known_frequency_on_either_axis(shape):
    for axis in (0, 1):
        if shape[axis] < 16:
            continue
        img = np.cos(2 * np.pi * np.mgrid[:shape[0], :shape[1]][axis] / 16)
        f, p = synth.radial_power_spectrum(img)
        # 1.01 bins, so that this test does not depend on fix_07 (rounding to the bin)
        assert abs(f[np.argmax(p)] - 1 / 16) <= 1.01 * (f[1] - f[0])
        assert f[1] - f[0] < 1.05 / max(shape)
        assert f[-1] <= np.sqrt(0.5) + 1e-12


def test_no_empty_bin():
    f, p = synth.radial_power_spectrum(np.random.default_rng(0).random((64, 300)))
    assert (p[2:] > 0).all()

