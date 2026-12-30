# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Noise-aware waveform estimates with known truth. / 真値付きの雑音波形推定。"""

import numpy as np
import pytest

import fullseye as fs


def _pulse(t, rise):
    return np.minimum(np.clip(t / rise, 0, 1), np.clip((76 - t) / 10, 0, 1))


def test_noisy_repeated_pulses_reduce_mean_error():
    rng = np.random.default_rng(1591)
    t = np.arange(960)
    y = -4 + 6 * (_pulse((t + .3) % 120 - 15, 20) + rng.uniform(-.10, .10, t.size))
    single = fs.waveform_edges((t[:120], y[:120]))
    many = fs.waveform_edges((t, y))
    for key, truth in (("low", -4), ("high", 2), ("rise_time", 16), ("fall_time", 8)):
        estimate = many[key]
        assert estimate["lower"] <= truth <= estimate["upper"]
        assert estimate["upper"] - estimate["lower"] < single[key]["upper"] - single[key]["lower"]
    stats = many["repeatability"]["rise_time"]
    assert stats["spread"] > stats["standard_error"] > 0
    assert len(stats["events"]) == 8
    assert many["reason"].endswith(".")


def test_disagreeing_edges_return_individual_times():
    t = np.arange(480)
    y = _pulse((t + .3) % 120 - 15, np.repeat([10, 25, 10, 25], 120))
    result = fs.waveform_edges((t, y))
    assert result["rise_time"] is None
    stats = result["repeatability"]["rise_time"]
    assert stats["spread"] == pytest.approx(np.std([8, 20, 8, 20], ddof=1))
    assert [item["value"] for item in stats["events"]] == pytest.approx([8, 20, 8, 20])


def test_correlated_plateau_noise_counts_fewer_independent_samples():
    rng = np.random.default_rng(403)
    t = np.arange(960)
    y = _pulse((t + .3) % 120 - 15, 20)
    noise = np.repeat(rng.uniform(-.06, .06, t.size // 8), 8)
    result = fs.waveform_edges((t, y + noise))
    independent = fs.waveform_edges((t, y + rng.permutation(noise)))
    assert result["plateau_noise"]["low"]["lag1_correlation"] > .5
    assert result["plateau_noise"]["low"]["effective_samples"] < independent["plateau_noise"]["low"]["effective_samples"]
    assert result["low"]["upper"] - result["low"]["lower"] > independent["low"]["upper"] - independent["low"]["lower"]


def test_correlated_residual_exposes_frequency_uncertainty():
    from scipy.signal import lfilter

    rng = np.random.default_rng(2940)
    t = np.arange(192)
    rate, frequency = 1024, 34.9
    y = np.sin(2 * np.pi * frequency / rate * t + .39)
    noise = lfilter([1], [1, -.85], rng.normal(0, .03, t.size))
    result = fs.waveform_harmonics(y + noise, rate=rate, harmonic_count=3)
    interval = result["fundamental"]
    assert interval["lower"] <= frequency <= interval["upper"]
    assert result["residual_lag1_correlation"] > .5
    assert "correlation" in result["reason"]


def test_known_adc_rails_refuse_a_clipped_level():
    t = np.arange(120)
    y = -4 + 6 * _pulse(t - 15, 20)
    with pytest.raises(ValueError, match="clips a plateau; reacquire"):
        fs.waveform_edges((t, y.clip(-6, 1)), clip_limits=(-6, 1))
    result = fs.waveform_edges((t, y), clip_limits=(-6, 3))
    assert result["low"]["value"] == -4
    assert result["high"]["value"] == 2
