# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Closed-form truth, coverage and refusal gates. / 閉形式の真値、包含率、拒否条件。"""

import math

import numpy as np
import pytest

import fullseye as fs

CASES = 200


def covers(estimate, truth, tolerance=1e-12):
    return estimate["lower"] - tolerance <= truth <= estimate["upper"] + tolerance


def test_edge_intervals_cover_analytic_pulses():
    rng = np.random.default_rng(710)
    fields = ("low", "high", "rise_time", "fall_time", "width", "period", "duty",
              "overshoot", "undershoot", "rise_settling_time", "fall_settling_time")
    hits = dict.fromkeys(fields, 0)
    for _ in range(CASES):
        period, rising, falling = rng.uniform([0.08, 0.004, 0.006], [0.13, 0.009, 0.012])
        high_start = period * rng.uniform(0.36, 0.53)
        low, high = rng.uniform(-9, -2), rng.uniform(1, 7)
        swing = high - low
        peak = rng.uniform(0.09, 0.20)
        dt = rng.uniform(0.00018, 0.00045)
        t = np.arange(0, 4 * period, dt) + rng.uniform(0, dt)
        x = (t + 0.2 * period) % period
        y = np.interp(x, [0, rising, rising + 0.002, rising + 0.006, high_start,
                          high_start + falling, high_start + falling + 0.006, period],
                      [0, 1, 1 + peak, 1, 1, 0, 0, 0])
        result = fs.waveform_edges((t, low + swing * (y + rng.normal(0, 0.001, t.size))))
        width = high_start + (falling - rising) / 2
        truths = (low, high, 0.8 * rising, 0.8 * falling, width, period, width / period,
                  peak, 0, rising / 2 + 0.006 - 0.004 * 0.05 / peak, 0.45 * falling)
        assert result["transitions"] >= 7
        for name, truth in zip(fields, truths, strict=True):
            hits[name] += covers(result[name], truth)
    print("edges coverage:", hits)
    assert min(hits.values()) >= 185


@pytest.mark.parametrize("signal", [
    np.zeros(400),
    np.linspace(-1, 1, 400),
    np.sin(np.linspace(0, 9 * np.pi, 400)),
    np.r_[np.zeros(399), 10],
])
def test_edges_require_two_sampled_states(signal):
    with pytest.raises(ValueError, match="states|plateaus"):
        fs.waveform_edges((np.arange(signal.size), signal))


def test_single_transition_has_no_period_and_keeps_sign():
    t = np.arange(100) * 0.002
    y = np.interp(t, [0.04, 0.06], [-5, -2])
    result = fs.ledger.waveform_edges((t, y))
    assert result["low"]["value"] == -5 and result["high"]["value"] == -2
    assert result["rise_time"]["value"] == pytest.approx(0.016)
    assert result["fall_time"] is result["period"] is result["width"] is result["duty"] is None


def test_harmonic_intervals_cover_off_bin_gaussian_trials():
    rng = np.random.default_rng(711)
    counts = dict(frequency=0, fundamental=0, third=0, fifth=0)
    for _ in range(CASES):
        rate = rng.uniform(900, 1300)
        f = rate * rng.uniform(0.11, 0.137)
        n = rng.integers(170, 370)
        phase = 2 * np.pi * f * np.arange(n) / rate
        a, b, c = rng.uniform([1, 0.07, 0.03], [2, 0.23, 0.14])
        sigma = rng.uniform(0.013, 0.034)
        p, q, r = rng.uniform(-np.pi, np.pi, 3)
        y = -0.7 + a * np.sin(phase + p) - b * np.cos(3 * phase + q) + c * np.sin(5 * phase + r)
        result = fs.waveform_harmonics(y + rng.normal(0, sigma, n), rate=rate)
        rows = result["harmonics"]
        counts["frequency"] += covers(result["fundamental"], f)
        for key, index, level in (("fundamental", 0, a), ("third", 2, b), ("fifth", 4, c)):
            counts[key] += covers(rows[index]["amplitude"], level)
        assert rows[4]["above_nyquist"] is True
        assert rows[4]["folded_hz"] == pytest.approx(rate - 5 * f, abs=0.4)
        assert result["dc"] == pytest.approx(-0.7, abs=0.01)
        thd = math.hypot(b, c) / a
        signal_power, harmonic_power = a * a / 2, (b * b + c * c) / 2
        assert result["thd"] == pytest.approx(thd, abs=0.013)
        assert result["snr_db"] == pytest.approx(10 * math.log10(signal_power / sigma ** 2), abs=2.2)
        assert result["sinad_db"] == pytest.approx(10 * math.log10(signal_power / (harmonic_power + sigma ** 2)),
                                                 abs=1.8)
        assert result["enob"] == pytest.approx((result["sinad_db"] - 1.7609) / 6.0206)
    print("harmonics coverage:", counts)
    assert min(counts.values()) >= 177


def test_harmonics_nyquist_collisions_and_short_records():
    rate = 1000
    t = np.arange(100) / rate
    x = np.cos(2 * np.pi * 200 * t) + 0.2 * np.cos(2 * np.pi * 800 * t)
    result = fs.ledger.waveform_harmonics(x, rate=rate, fundamental_hz=200, harmonic_count=4)
    assert result["harmonics"][0]["amplitude"] is None
    assert result["harmonics"][3]["folded_hz"] == 200
    assert result["thd"] is result["sinad_db"] is None
    f = 8.5
    signal = -2 + 3 * np.sin(2 * np.pi * f * t)
    result = fs.waveform_harmonics(signal, rate=rate, fundamental_hz=f, harmonic_count=2)
    assert result["dc"] == pytest.approx(-2)
    assert result["harmonics"][0]["amplitude"]["value"] == pytest.approx(3)
    with pytest.raises(ValueError, match="insufficient observation length"):
        fs.waveform_harmonics(signal, rate=rate, fundamental_hz=0.01)
    with pytest.raises(ValueError, match="no measurable tone"):
        fs.waveform_harmonics(np.ones(100), rate=rate)
    with pytest.raises(ValueError, match="Nyquist"):
        fs.waveform_harmonics(signal, rate=rate, fundamental_hz=rate / 2)
