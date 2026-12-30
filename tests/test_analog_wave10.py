# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Sampling limits and noisy slow transitions. / 標本化の限界と雑音のある緩やかな遷移。"""

import numpy as np
import pytest

import fullseye as fs


def _train(t, period, width, rise, fall, phase):
    """Build trapezoids with prescribed half-height crossings. / 半値交点を指定して台形波を作る。"""
    x = (t + phase) % period
    y = np.zeros_like(x)
    for offset in (-period, 0., period):
        y += np.clip((x + offset + rise / 2) / rise, 0., 1.)
        y -= np.clip((x + offset - width + fall / 2) / fall, 0., 1.)
    return y


def test_period_sample_cutoff_across_400_records():
    rng = np.random.default_rng(1094892)
    rate = 1000.
    for period in np.r_[np.linspace(2.5, 7.96, 192), np.linspace(8., 12., 208)]:
        sparse = period < 8
        duty = rng.uniform(.39, .61) if sparse else rng.uniform(.43, .57)
        t = np.arange(round(36 * period))
        limit = 1.4 if sparse else .9
        y = _train(t, period, duty * period, rng.uniform(.1, limit), rng.uniform(.1, limit),
                   rng.uniform(0, period))
        noise = rng.uniform(0, .06 if sparse else .025)
        result = fs.waveform_edges((t / rate, -2.8 + 2 * (y + rng.normal(0, noise, t.size))))
        if sparse:
            assert result["transition_count"] == dict(value=None, lower=None, upper=None)
            for name in ("period", "frequency", "width", "duty"):
                assert result[name] is None
                assert name in result["unavailable"]
                assert name not in result["repeatability"]
            assert result["samples_per_period"] == pytest.approx(period, abs=.04)
            assert result["minimum_sample_rate_hz"] == pytest.approx(8 * rate / period, rel=.015)
            assert "samples per period" in result["reason"] and "Hz" in result["reason"]
        else:
            assert result["period"]["value"] * rate == pytest.approx(period, rel=.04)
            assert result["period"]["lower"] <= period / rate <= result["period"]["upper"]


def test_slow_ramps_recover_timing_without_narrowing_away_the_truth():
    t = np.arange(1400.)
    period, width = 247.4, 115.6
    rise, fall = 37., 51.
    ideal = _train(t, period, width, rise, fall, 98.2)
    result = fs.waveform_edges((t, -2.8 + 2 * (ideal + np.random.default_rng(10).normal(0, .05, t.size))))
    assert "three-level" not in result["shape"]
    assert result["low"]["value"] == pytest.approx(-2.8, abs=.05)
    assert result["high"]["value"] == pytest.approx(-.8, abs=.05)
    for key, truth in (("period", period), ("width", width), ("duty", width / period),
                       ("rise_time", .8 * rise), ("fall_time", .8 * fall)):
        estimate = result[key]
        assert estimate["value"] == pytest.approx(truth, rel=.05)
        assert estimate["lower"] <= truth <= estimate["upper"]


def test_slow_edges_with_a_real_repeating_middle_plateau_keep_three_states():
    t = np.arange(1680.)
    x = (t + 53.3) % 280
    y = np.interp(x, [0, 25, 50, 77, 135, 160, 185, 212, 280],
                  [0, .48, .48, 1, 1, .48, .48, 0, 0])
    noise = np.random.default_rng(111).normal(0, .04, t.size)
    result = fs.waveform_edges((t, -2.8 + 2 * (y + noise)))
    expected = [-.8, -1.84, -2.8, -1.84] * 6
    assert any(fit.get("levels_seen") == 3
               and [item["value"] for item in fit["levels"]] == pytest.approx(expected, abs=.09)
               for fit in result.get("candidate_details", [result]))
    assert result["period"] is result["width"] is result["duty"] is None
