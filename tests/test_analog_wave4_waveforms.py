# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Ambiguous transitions and harmonic bases. / 曖昧な遷移と基本波。"""

import numpy as np
import pytest

import fullseye as fs


def test_ramp_restart_includes_the_first_ten_percent_crossing():
    t = np.arange(100) / 1000
    knots = np.array([20, 22, 24, 25, 31, 36, 62, 68]) / 1000
    y = np.interp(t, knots, [0, .16, .075, .075, .3, 1, 1, 0])
    result = fs.waveform_edges((t, y))
    first = (20 + 2 * .1 / .16) / 1000
    last = (31 + 5 * (.9 - .3) / .7) / 1000
    assert result["rise_time"]["lower"] <= last - first <= result["rise_time"]["upper"]


def test_resolved_adc_codes_bound_both_plateau_levels():
    t = np.arange(100) / 1000
    low, high = -1.13, 1.61
    y = np.interp(t, [.012, .021, .060, .068], [low, high, high, low])
    code = .25
    result = fs.waveform_edges((t, code * np.rint(y / code)))
    for key, truth in (("low", low), ("high", high)):
        item = result[key]
        assert item["lower"] <= truth <= item["upper"]
        assert item["upper"] - item["lower"] == code


def test_drifting_record_does_not_report_the_third_subharmonic():
    rng = np.random.default_rng(367248201)
    n = int(rng.integers(39, 166))
    rate = rng.uniform(800, 2500)
    f = rate * rng.uniform(.055, .14)
    phases = rng.uniform(-np.pi, np.pi, 3)
    offset, amplitude = rng.uniform(-3, 3), rng.uniform(.4, 2.)
    y = offset + amplitude * np.sin((2 * np.pi * f / rate) * np.arange(n) + phases[0])
    y += amplitude * rng.uniform(.02, .5) * np.linspace(-1, 1, n)
    try:
        result = fs.waveform_harmonics(y, rate=rate, harmonic_count=3)
    except ValueError as error:
        assert "fundamental" in str(error) or "baseline slope" in str(error)
    else:
        bound = result["fundamental"]
        assert bound["lower"] <= f <= bound["upper"]


@pytest.mark.parametrize("phase", [-1.1, .2, 2.7])
def test_near_nyquist_interval_with_conjugate_leakage(phase):
    n, rate = 73, 1024
    f = rate * (.5 - .045 / n)
    y = np.sin(2 * np.pi * f / rate * np.arange(n) + phase)
    result = fs.waveform_harmonics(y, rate=rate, harmonic_count=3)
    bound = result["fundamental"]
    assert bound["lower"] <= f <= bound["upper"] < rate / 2


def test_phase_reversal_refuses_a_stationary_harmonic_fit():
    t = np.arange(127) / 1024
    y = np.sin(2 * np.pi * 114.7 * t + .37)
    y[63:] *= -1
    with pytest.raises(ValueError, match="amplitude or phase|extra tone or changing frequency|competing fundamental"):
        fs.waveform_harmonics(y, rate=1024, harmonic_count=3)
