"""R134 DSP-SOS: Butterworth filters run as second-order sections.

The polynomial form of a narrow or high-order filter loses its poles to
rounding: tb_bandpass at a = 1 returned values up to 1e23 for an input in
[0, 1], and the value depended on the SciPy version and the CPU.
"""
import numpy as np
import pytest

pytest.importorskip("scipy.signal")

import dsp
import fullseye


def _signal(n=512, seed=0):
    return np.random.default_rng(seed).random(n)


@pytest.mark.parametrize("op", ["tb_lowpass", "tb_highpass", "tb_bandpass"])
@pytest.mark.parametrize("a", [0.0, 0.25, 0.5, 0.75, 1.0])
def test_tb_filters_stay_in_the_range_of_their_input(op, a):
    x = _signal()
    y = np.asarray(fullseye.apply(x, op, a=a, b=1.0, on_error="raise"), np.float64)
    assert np.all(np.isfinite(y))
    # A zero-phase Butterworth filter of a signal in [0, 1] stays well inside [-2, 3].
    assert np.max(np.abs(y)) < 3.0


def test_narrow_high_order_band_matches_its_own_frequency_response():
    # Order 8 band-pass at 0.05 .. 0.2 Hz, rate 100 Hz (the setting of tb_bandpass at a = 1).
    n = 20000                                      # 200 s: the slowest pole needs about 27 s to settle
    t = np.arange(n) / 100.0
    inside = np.sin(2 * np.pi * 0.1 * t)          # in the pass band
    outside = np.sin(2 * np.pi * 5.0 * t)         # far above it
    y = dsp.bandpass(inside + outside, 100.0, 0.05, 0.2, order=8)
    mid = slice(n // 4, 3 * n // 4)                # away from the ends
    assert np.max(np.abs(y[mid] - inside[mid])) < 0.1


def test_well_conditioned_filter_agrees_with_the_polynomial_form():
    from scipy.signal import butter, filtfilt
    x = np.sin(np.arange(500, dtype=np.float64) * 0.1) + 0.3 * np.cos(np.arange(500) * 0.9)
    b, a = butter(4, 20.0 / 50.0, btype="low")
    np.testing.assert_allclose(dsp.lowpass(x, 100.0, 20.0), filtfilt(b, a, x), rtol=0, atol=1e-12)


@pytest.mark.parametrize("kind, pad", [("low", 15), ("high", 15), ("band", 27)])
def test_shortest_accepted_signal_is_unchanged(kind, pad):
    # The polynomial form padded 3 * (filter order + 1) samples; the sections keep that limit.
    call = {
        "low": lambda x: dsp.lowpass(x, 100.0, 10.0),
        "high": lambda x: dsp.highpass(x, 100.0, 10.0),
        "band": lambda x: dsp.bandpass(x, 100.0, 5.0, 20.0),
    }[kind]
    with pytest.raises(ValueError, match="needs more than %d" % pad):
        call(_signal(pad))
    assert np.all(np.isfinite(call(_signal(pad + 1))))
