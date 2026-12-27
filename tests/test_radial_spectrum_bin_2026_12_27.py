"""Truth: a cosine with c periods in n pixels has the frequency c/n."""
import numpy as np
import pytest
import synth


@pytest.mark.parametrize("n, c", [(128, 16), (256, 32), (256, 64), (512, 100), (255, 40)])
def test_peak_is_at_the_known_frequency(n, c):
    img = np.cos(2 * np.pi * c * np.arange(n) / n)[None, :] * np.ones((n, 1))
    for f, p in (synth.radial_power_spectrum(img),
                 (lambda d: (d["radial_freqs"], d["radial_power"]))(synth.learn_features(0.5 + 0.4 * img))):
        assert abs(f[np.argmax(p)] - c / n) * n <= 0.5


def test_oblique_waves_are_read_within_half_a_bin():
    n = 128
    y, x = np.mgrid[:n, :n]
    for cy in range(1, 40, 3):
        for cx in range(1, 40, 4):
            f, p = synth.radial_power_spectrum(np.cos(2 * np.pi * (cy * y + cx * x) / n))
            assert abs(f[np.argmax(p)] - np.hypot(cy, cx) / n) <= 0.5 * (f[1] - f[0]) * (1 + 1e-9)
