# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Record-derived edge measurement conditions. / 波形から測るエッジ計測の適用条件。"""

import numpy as np
import pytest

import fullseye as fs


@pytest.mark.parametrize("samples", [9, 10])
def test_measured_flat_samples_and_subsample_edges(samples):
    time = np.arange(71.)
    signal = np.where((time >= 27) & (time < 27 + samples), 1.25, -2.25)
    result = fs.waveform_edges((time, signal))
    assert result["conditions"]["short_flat"]["value"] == samples
    assert result["conditions"]["short_flat"]["met"] is (samples == 10)
    assert result["within_contract"] is (samples == 10)
    assert result["low"]["value"] == -2.25
    assert result["high"]["value"] == 1.25
    assert result["width"]["lower"] <= samples <= result["width"]["upper"]
    assert result["period"] is None
    assert result["rise_time"]["lower"] == result["fall_time"]["lower"] == 0


def test_slow_edge_with_available_signed_levels_and_width():
    time = np.arange(183.)
    points = [42, 91, 107, 134]
    result = fs.waveform_edges((time, np.interp(time, points, [-2, 1, 1, -2])))
    check = result["conditions"]["slow_edge"]
    assert check["met"] is False and check["value"] > 2
    assert not result["within_contract"] and "edge longer" in result["notice"]
    assert result["low"]["value"] == pytest.approx(-2, abs=.01)
    assert result["high"]["value"] == pytest.approx(1, abs=.01)
    assert result["width"]["lower"] <= 54 <= result["width"]["upper"]


@pytest.mark.parametrize("samples", range(3, 10))
def test_short_shelf_appears_in_conditions_even_when_the_count_competes(samples):
    time = np.arange(350.)
    signal = np.interp(time, [46.4, 56.4, 56.4 + samples, 69.4 + samples], [-1.8, -.4, -.4, 1.2])
    rng = np.random.default_rng(152069 + samples)
    signal = np.round((signal + rng.normal(0, .002, time.size)) / .01) * .01
    result = fs.waveform_edges((time, signal), adc_step=.01)
    assert result["conditions"]["shelf"]["met"] is False
    assert result["conditions"]["shelf"]["value"] >= 3
    assert not result["within_contract"] and "shelf" in result["notice"]
    interval = result["transition_count"]
    assert interval["lower"] <= interval["value"] <= interval["upper"]
    assert any(fit["edges"] for fit in result.get("candidate_details", [result]))


def test_ringing_reports_noise_and_ambiguous_crossing_count():
    time = np.arange(195.)
    signal = np.interp(time, [34, 38, 127, 133], [-1., 2., 2., -1.])
    age = np.maximum(0, time - 38)
    signal += 3.5 * np.exp(-age / 10) * np.sin(2 * np.pi * age / 8)
    result = fs.waveform_edges((time, signal))
    assert result["conditions"]["ringing"]["met"] is False
    assert result["conditions"]["ringing"]["value"] > .08
    assert not result["within_contract"] and "ringing" in result["notice"]
    interval = result["transition_count"]
    assert interval["lower"] <= 2 <= interval["upper"]
    assert interval["lower"] < interval["upper"]


def test_drift_and_high_noise_keep_a_complete_pulse():
    time = np.arange(450.)
    truth = np.interp(time, [125, 129, 306, 313], [-3., -1., -1., -3.])
    signal = truth + np.linspace(-.18, .18, time.size) + np.random.default_rng(74103).normal(0, .025, time.size)
    result = fs.waveform_edges((time, signal))
    drift = result["conditions"]["baseline_drift"]
    assert drift["met"] is False and drift["value"] > drift["limit"]
    assert "baseline drift" in result["notice"]
    assert result["width"]["lower"] <= 182.5 <= result["width"]["upper"]
    loud = truth + np.random.default_rng(74103).normal(0, .16, time.size)
    result = fs.waveform_edges((time, loud))
    assert result["conditions"]["noise"]["met"] is False
    assert result["width"]["lower"] <= 182.5 <= result["width"]["upper"]
