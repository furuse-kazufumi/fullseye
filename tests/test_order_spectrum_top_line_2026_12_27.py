"""Truth: a cosine of amplitude 1 reads 1 at every order, the highest one included."""
import acoustics
import numpy as np
import pytest


@pytest.mark.parametrize("order", [2, 7, 8])
def test_unit_component(order):
    rate, rpm = 6400.0, 600.0
    theta = 2 * np.pi * (rpm / 60) * np.arange(4 * 6400) / rate
    r = acoustics.order_spectrum(np.cos(order * theta), rate, rpm, samples_per_rev=16)
    assert r["magnitude"][np.argmin(np.abs(r["orders"] - order))] == pytest.approx(1.0, abs=0.01)


def test_envelope_spectrum_nyquist_bin_obeys_parseval():
    import dsp
    x = np.random.default_rng(3).standard_normal(64)
    r = acoustics.envelope_spectrum(x, 1000.0, 100.0, 450.0, order=2)
    e = dsp.envelope(dsp.bandpass(x, 1000.0, 100.0, 450.0, order=2))
    m = r["magnitude"]
    # variance of the envelope: half the squares of the two-sided lines, the full square at Nyquist
    assert 0.5 * (m[1:-1] ** 2).sum() + m[-1] ** 2 == pytest.approx(e.var(), rel=1e-12)


def test_last_bin_of_an_odd_record_is_two_sided():
    import dsp
    x = np.random.default_rng(3).standard_normal(65)
    m = acoustics.envelope_spectrum(x, 1000.0, 100.0, 450.0, order=2)["magnitude"]
    e = dsp.envelope(dsp.bandpass(x, 1000.0, 100.0, 450.0, order=2))
    assert 0.5 * (m[1:] ** 2).sum() == pytest.approx(e.var(), rel=1e-12)
