"""Truth: Parseval. Every bin between the outer edges is in exactly one band."""
import acoustics
import numpy as np
import pytest


@pytest.mark.parametrize("rate", [16000, 44100, 48000])
def test_tone_on_a_band_edge_is_counted(rate):
    r = acoustics.octave_spectrum(np.sin(2 * np.pi * 1000 * np.arange(rate) / rate), rate, fraction=4)
    assert r["powers"].sum() == pytest.approx(0.5, abs=1e-9)
    assert (r["powers"] > 0.49).sum() == 1


@pytest.mark.parametrize("fraction", [1, 2, 3, 4, 6, 8, 12, 24])
def test_every_bin_is_in_one_band(fraction):
    rate = 48000
    r = acoustics.octave_spectrum(np.random.default_rng(0).standard_normal(rate), rate, fraction=fraction)
    f = np.arange(rate // 2 + 1)
    tol = 1e-9
    inside = ((f >= r["lower"][0] * (1 + tol)) & (f <= r["upper"][-1] * (1 - tol))).sum()
    assert inside <= r["narrow_bands"].sum() <= inside + 2

