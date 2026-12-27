"""Text only: the mask is 1 minus the Butterworth band-reject filter of Gonzalez & Woods (2nd ed., eq. 5.4-2)."""
import filters_flow as ff
import numpy as np
import pytest


@pytest.mark.parametrize("lo, hi, n", [(0.05, 0.20, 2), (0.10, 0.30, 1), (0.02, 0.40, 3)])
def test_formula_in_the_text(lo, hi, n):
    d = np.abs(np.fft.fftfreq(999))[1:]
    d0, w = (lo + hi) / 2, hi - lo
    got = ff.gen_std_bandpass((1, 999), lo, hi, order=n)[0]
    np.testing.assert_allclose(got[1:], 1 - 1 / (1 + (d * w / (d ** 2 - d0 ** 2)) ** (2 * n)), atol=1e-9)
    assert got[0] < 1e-12


def test_text_states_the_half_gain_frequencies():
    assert "W²/4" in ff.gen_std_bandpass.__doc__
    a, b = 0.05, 0.20                                # the recipe for gain 0.5 at a and b
    m = ff.gen_std_bandpass((1, 1000), (a * b) ** 0.5 - (b - a) / 2, (a * b) ** 0.5 + (b - a) / 2)[0]
    assert m[50] == pytest.approx(0.5, abs=1e-9) and m[200] == pytest.approx(0.5, abs=1e-9)
