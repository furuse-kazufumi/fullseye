# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Waveform uncertainty regressions. / 波形の不確かさの回帰試験。"""

import numpy as np
import pytest
from scipy.optimize import brentq

import fullseye as fs


def test_settling_covers_a_late_ringing_peak_between_samples():
    t = np.arange(1200.)
    start, duration = 75.07623, 23.16014
    elapsed = np.maximum(t - start - duration, 0.)

    def ring(x):
        return .06673245 * np.exp(-x / 20.70809) * np.sin(2 * np.pi * x / 4.26544)

    ideal = np.clip((t - start) / duration, 0, 1) + ring(elapsed)
    measured = ideal + np.random.default_rng(0).normal(0., .00060, t.size)
    truth = duration / 2 + brentq(lambda x: abs(ring(x)) - .05, 5.4, 5.6)
    result = fs.waveform_edges((t, measured))["rise_settling_time"]
    assert result["lower"] <= truth <= result["upper"]


def test_quiet_two_code_pulse_bounds_signed_levels_and_zero_overshoot():
    t = np.arange(250.)
    low, high, code = -.234, .701, .0041
    ideal = np.where((t >= 40) & (t < 170), high, low)
    result = fs.waveform_edges((t, code * np.rint(ideal / code)))
    for key, truth in (("low", low), ("high", high)):
        assert result[key]["lower"] < truth < result[key]["upper"]
    assert result["overshoot"]["lower"] == 0


def test_slow_noisy_ramp_has_a_crossing_and_sine_has_no_dwells():
    t = np.arange(1600.)
    ideal = np.interp(t, [85, 685, 1220, 1390], [0, 1, 1, 0])
    measured = ideal + np.random.default_rng(19).normal(0, .04, t.size)
    result = fs.waveform_edges((t, measured))["rise_time"]
    assert result["lower"] <= .8 * (685 - 85) <= result["upper"]
    with pytest.raises(ValueError, match=r"continuously without two flat plateau states\. Capture both pulse dwells"):
        fs.waveform_edges((t, np.sin(2 * np.pi * t / 180)))


def test_clean_eight_bit_tone_has_frequency_and_amplitude_bounds():
    t = np.arange(423.)
    f, amplitude = .08840556847314669, .5084027250002168
    ideal = .0032346718573959057 + amplitude * np.sin(2 * np.pi * f * t - 1.4061644720275526)
    result = fs.waveform_harmonics(np.rint(127.5 * ideal) / 127.5, rate=1.)
    for estimate, truth in ((result["fundamental"], f), (result["harmonics"][0]["amplitude"], amplitude)):
        assert estimate["lower"] < truth < estimate["upper"]


def test_baseline_slope_message_names_the_cause_and_next_step():
    t = np.arange(600.)
    tone = np.sin(2 * np.pi * .063 * t)
    with pytest.raises(ValueError, match=r"baseline slope.+Remove the slope"):
        fs.waveform_harmonics(tone + np.linspace(-.1, .1, t.size), rate=1.)
    assert fs.waveform_harmonics(tone, rate=1.)["fundamental"]["value"] == pytest.approx(.063)


def test_envelope_returns_reachable_rate_and_signed_excursion():
    t = np.arange(10.)
    good = {"time": t, **{str(i): t + offset for i, offset in enumerate((0., .1, -.2))}}
    result = fs.waveform_envelope_check(good, (t, t - 1), fit_count=1)
    assert result["status"] == "fail" and not result["target_met"]
    assert result["false_alarm_bound"] == pytest.approx(1 / 3)
    assert result["half_width"] == pytest.approx(.2)
    assert result["intervals"][0]["side"] == -1
    assert result["intervals"][0]["peak_excess"] == pytest.approx(.8)
