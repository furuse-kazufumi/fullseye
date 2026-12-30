# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Waveform acquisition precision regressions. / 波形の取得精度の回帰試験。"""

import numpy as np
import pytest

import fullseye as fs


def test_alignment_accepts_the_one_percent_clock_limits():
    for ticks in (99, 101):
        t = np.arange(193) * ticks / 5000
        result = fs.align_signals((t, t), (t, -t), rate_a=50, rate_b=50)
        assert result["a"] == pytest.approx(result["time"])
        assert result["b"] == pytest.approx(-result["time"])
    t = np.arange(193) * 98.9 / 5000
    with pytest.raises(ValueError, match="declared sample clock"):
        fs.align_signals((t, t), (t, -t), rate_a=50, rate_b=50)


def test_alignment_accepts_jitter_across_omitted_samples():
    t = np.arange(12) / 50
    ticks = np.array([0, 1, 2, 5, 6, 7, 10, 11])
    jitter = np.array([0, 0, -0.004, 0.012, 0.006, 0, 0, 0]) / 50
    result = fs.align_signals((t, t), (t[ticks] + jitter, -ticks), rate_a=50, rate_b=50)
    assert result["b"][3:6] == [None, None, None]
    assert result["b"][8:11] == [None, None, -10.0]


def test_epoch_rounding_does_not_fill_a_missing_sample():
    t = np.arange(12) / 3_000_000
    keep = [0, 1, 2, 4, 5, 6, 7, 8, 9, 10, 11]
    elapsed = fs.align_signals((t, t), (t[keep], keep), rate_a=3_000_000, rate_b=3_000_000)
    assert elapsed["b"][2:5] == [2.0, None, 4.0]
    t = 1.7e9 + t
    with pytest.raises(ValueError, match="Timestamp rounding.*integer device ticks"):
        fs.align_signals((t, t), (t[keep], keep), rate_a=3_000_000, rate_b=3_000_000)


def test_epoch_rounding_does_not_report_stuck_or_an_edge_time():
    t = np.arange(9) * 2**-22
    options = dict(unit="bar", output_low=-10, output_high=20, stuck_duration=9 * 2**-22)
    assert fs.scale_sensor_signal((t, np.full(9, 8)), **options)["status"] == ["ok"] * 9
    with pytest.raises(ValueError, match="Timestamp rounding.*integer device ticks"):
        fs.scale_sensor_signal((t + 1.7e9, np.full(9, 8)), **options)
    pulse = np.r_[np.zeros(20), np.linspace(0, 1, 7), np.ones(20), np.linspace(1, 0, 7), np.zeros(20)]
    t = np.arange(pulse.size) * 2**-22
    assert fs.waveform_edges((t, pulse))["rise_time"]["value"] == pytest.approx(4.8 * 2**-22)
    with pytest.raises(ValueError, match="Timestamp rounding.*integer device ticks"):
        fs.waveform_edges((t + 1.7e9, pulse))


def test_envelope_refuses_coarse_time_on_either_grid():
    start = 1.7e9
    coarse = start + np.arange(9) * 2**-17
    fine = start + np.arange(257) * 2**-22
    for axis, candidate in ((fine, coarse), (coarse, fine)):
        good = {"time": axis, **{str(i): np.ones(axis.size) for i in range(20)}}
        result = fs.waveform_envelope_check(good, (candidate, np.ones(candidate.size)))
        assert result["status"] == "cannot_tell"
        assert "Timestamp rounding" in result["reason"] and "integer device ticks" in result["reason"]


def test_zero_envelope_adc_step_is_opt_in_and_for_separate_grids():
    t = np.arange(9) / 8
    shifted = t.copy()
    shifted[4] += 1 / 64
    good = {"time": t, **{str(i): np.ones(t.size) for i in range(20)}}
    y = np.ones(t.size)
    y[4] -= 0.125
    strict = fs.waveform_envelope_check(good, (shifted, y))
    assert strict["status"] == "fail" and strict["intervals"][0]["side"] == -1
    result = fs.waveform_envelope_check(good, (shifted, y), adc_step=0.125)
    assert result["status"] == "pass" and result["half_width"] == 0
    assert np.all(result["lower"] == 0.875)
    assert fs.waveform_envelope_check(good, (t, y), adc_step=0.125)["status"] == "fail"
    y[4] -= 0.0625
    result = fs.waveform_envelope_check(good, (shifted, y), adc_step=0.125)
    assert result["intervals"][0] == dict(start=t[4], end=t[5], side=-1, peak_excess=0.0625)


def test_sensor_refuses_an_endpoint_lost_to_cancellation():
    with pytest.raises(ValueError, match="calibration endpoints.*cancel"):
        fs.scale_sensor_signal(([0, 1], [4, 20]), unit="bar", output_low=1e16, output_high=-1)
    result = fs.scale_sensor_signal(([0, 1], [4, 20]), unit="bar", output_low=1e16, output_high=-10_000)
    assert result["value"] == [1e16, -10_000]
