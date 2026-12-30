"""Content above the highest order is told, and can be taken out / 最高の次数より上の成分を黙って折り返さない。"""
import warnings

import numpy as np
import pytest

import acoustics

RATE = 8000.0


def _tone():
    return np.sin(2 * np.pi * 2000.0 * np.arange(4000) / RATE)


def _run_up(order, seconds=4.0):
    """A line at one shaft order while the shaft goes from 1500 to 3000 rpm."""
    t = np.arange(int(seconds * RATE)) / RATE
    rpm = 1500.0 + 1500.0 * t / seconds
    turns = np.concatenate([[0.0], np.cumsum(0.5 * (rpm[1:] + rpm[:-1]) / 60.0 / RATE)])
    return np.sin(2 * np.pi * order * turns), rpm


def test_a_tone_above_the_highest_order_is_told_and_the_value_stays():
    with pytest.warns(RuntimeWarning, match=r"above order 32.*samples_per_rev=(8[2-9]|9\d) or more") as told:
        r = acoustics.order_spectrum(_tone(), RATE, 3000.0)
    assert len(told) == 1
    assert r["peak_order"] == pytest.approx(24.0)                     # as in 1.3: only the silence ends


@pytest.mark.parametrize("samples", [92, 128])
def test_enough_samples_give_the_order_without_a_warning(samples):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        r = acoustics.order_spectrum(_tone(), RATE, 3000.0, samples_per_rev=samples)
    assert r["peak_order"] == pytest.approx(40.0, abs=0.05)


def test_the_number_in_the_warning_is_enough():
    with pytest.warns(RuntimeWarning) as told:
        acoustics.order_spectrum(_tone(), RATE, 3000.0)
    samples = int(str(told[0].message).split("Use samples_per_rev=")[1].split()[0])
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert acoustics.order_spectrum(_tone(), RATE, 3000.0, samples_per_rev=samples)["peak_order"] == pytest.approx(40.0, abs=0.05)


def test_a_changing_speed():
    x, rpm = _run_up(40.0)
    with pytest.warns(RuntimeWarning, match="above order 32"):
        assert acoustics.order_spectrum(x, RATE, rpm)["peak_order"] == pytest.approx(24.0, abs=0.05)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert acoustics.order_spectrum(x, RATE, rpm, samples_per_rev=128)["peak_order"] == pytest.approx(40.0, abs=0.05)
        low, rpm = _run_up(10.0)
        assert acoustics.order_spectrum(low, RATE, rpm)["peak_order"] == pytest.approx(10.0, abs=0.05)


def test_a_fixed_tone_counts_where_the_shaft_is_slow():
    _x, rpm = _run_up(1.0)
    tone = np.sin(2 * np.pi * 1000.0 * np.arange(rpm.size) / RATE)     # order 40 at 1500 rpm, order 20 at 3000 rpm
    with pytest.warns(RuntimeWarning, match="above order 32"):
        acoustics.angular_resample(tone, RATE, rpm)


def test_antialias_takes_the_folded_line_out_and_keeps_the_rest():
    high, rpm = _run_up(40.0)
    low, _ = _run_up(10.0)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        clean = acoustics.order_spectrum(low, RATE, rpm)
        r = acoustics.order_spectrum(low + high, RATE, rpm, antialias=True)
    at = np.argmin(np.abs(r["orders"] - 24.0))
    assert r["peak_order"] == pytest.approx(10.0, abs=0.05)
    assert r["peak_amplitude"] == pytest.approx(clean["peak_amplitude"], rel=0.01)
    assert r["magnitude"][at - 5:at + 6].max() < 0.01


def test_a_weak_line_and_silence_are_not_told():
    low, rpm = _run_up(10.0)
    high, _ = _run_up(40.0)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        acoustics.angular_resample(low + 0.01 * high, RATE, rpm)       # 1e-4 of the power
        acoustics.angular_resample(np.zeros(4000), RATE, 3000.0)
        acoustics.angular_resample(np.zeros(4000), RATE, 3000.0, antialias=True)
    with pytest.warns(RuntimeWarning):
        acoustics.angular_resample(low + 0.1 * high, RATE, rpm)        # 1e-2 of the power
