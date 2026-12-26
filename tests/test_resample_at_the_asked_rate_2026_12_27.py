"""Truth: the signal itself, evaluated at k / new_rate."""
import dsp
import numpy as np
import pytest
from scipy.signal import resample


@pytest.mark.parametrize("n, r0, r1", [(1000, 44100, 48000), (1001, 48000, 44100), (999, 8000, 12345.6),
                                       (44101, 44100, 48000), (1000, 48000, 7001)])
def test_samples_lie_at_multiples_of_the_new_period(n, r0, r1):
    def burst(t):                                     # band-limited, silent at both ends
        return np.sin(2 * np.pi * 0.1 * min(r0, r1) * t) * np.exp(-((t - n / r0 / 2) / (n / r0 / 12)) ** 2)
    y, rate = dsp.resample(burst(np.arange(n) / r0), r0, r1)
    assert rate == r1 and len(y) == round(n * r1 / r0)
    assert np.abs(y - burst(np.arange(len(y)) / rate)).max() < 1e-7


def test_constant_stays_constant():
    for n in (100, 101):
        assert np.abs(dsp.resample(np.ones(n), 44100, 48000)[0] - 1).max() < 1e-12


@pytest.mark.parametrize("n, r0, r1", [(4410, 44100, 48000), (1000, 8000, 16000), (999, 48000, 16000), (500, 8000, 8000)])
def test_whole_ratios_are_bit_identical(n, r0, r1):
    x = np.random.default_rng(0).standard_normal(n)
    y, rate = dsp.resample(x, r0, r1)
    assert rate == r1 and np.array_equal(y, resample(x, n * r1 // r0))


def test_lines_above_the_new_nyquist_are_removed():
    n, r0, r1 = 1000, 48000, 7001                    # length 145.85: the new path
    t = np.arange(n) / r0
    assert np.abs(dsp.resample(np.cos(2 * np.pi * 9600 * t), r0, r1)[0]).max() < 1e-10
