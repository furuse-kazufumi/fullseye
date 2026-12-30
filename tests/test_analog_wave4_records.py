# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Waveform clock and envelope boundaries. / 波形の時刻と許容帯の境界。"""

import numpy as np
import pytest

import fullseye as fs


@pytest.mark.parametrize(("origin", "period"), [(0.0, 0.01), (31 / 37, 4 / 37), (1.7e9, 1 / 8192)])
def test_stuck_timer_keeps_a_timestamp_tie_and_rejects_a_real_shortfall(origin, period):
    t = origin + np.arange(7) * period
    t[4] = np.nextafter(t[4], -np.inf)
    y = [11, 11, 11, 11, 11, 13, 14]
    options = dict(unit="bar", output_low=-20, output_high=60, stuck_duration=4 * period)
    assert fs.scale_sensor_signal((t, y), **options)["status"] == ["stuck"] * 5 + ["ok"] * 2
    t[4] -= period / 20
    assert fs.scale_sensor_signal((t, y), **options)["status"] == ["ok"] * 7


@pytest.mark.parametrize(("origin", "rate"), [(0.0, 16), (1.7e9, 65536)])
def test_gap_edge_rounding_keeps_the_sample_without_filling_the_gap(origin, rate):
    t = origin + np.arange(9) / rate
    keep = [0, 1, 2, 6, 7, 8]
    source = t[keep]
    source[3] = np.nextafter(source[3], np.inf)
    y = -np.arange(len(source), dtype=float)
    options = dict(rate_a=rate, rate_b=rate)
    result = fs.align_signals((t, t), (source, y), **options)
    assert result["b"][3:7] == [None, None, None, -3.0]
    source = t[keep] + max(1e-4 / rate, 2 * np.spacing(t[-1]))
    result = fs.align_signals((t, t), (source, y), **options)
    assert result["b"][3:7] == [None] * 4


def test_quadratic_chord_allowance_and_zero_band_excursion():
    t = np.arange(9) / 8
    dense = np.arange(17) / 16
    base = 13 * t**2 - 5 * t + 3
    good = {"time": t, **{str(i): base for i in range(20)}}
    result = fs.waveform_envelope_check(good, (dense, 13 * dense**2 - 5 * dense + 3))
    assert result["status"] == "pass" and result["half_width"] == 0
    assert result["upper"][1] - result["template"][1] == pytest.approx(13 / 256)
    base = np.where(t < 0.5, 0.0, 1e12)
    good = {"time": t, **{str(i): base for i in range(20)}}
    changed = base.copy()
    changed[1] += 0.001
    result = fs.waveform_envelope_check(good, (t, changed))
    assert result["status"] == "fail"
    assert result["intervals"] == [dict(start=0.125, end=0.25, side=1, peak_excess=0.001)]
