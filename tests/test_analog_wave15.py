# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Record-derived edge measurement conditions. / 波形から測るエッジ計測の適用条件。"""

import numpy as np
import pytest

import fullseye as fs
from fsi18n import get_language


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
    assert not result["within_contract"] and "Sample faster to distinguish it from a slow edge." in result["notice"]
    interval = result["transition_count"]
    assert interval["lower"] <= interval["value"] <= interval["upper"]
    assert any(fit["edges"] for fit in result.get("candidate_details", [result]))


def test_long_shelf_notice_reports_three_levels():
    time = np.arange(350.)
    signal = np.interp(time, [46.4, 56.4, 80.4, 93.4], [-1.8, -.4, -.4, 1.2])
    result = fs.waveform_edges((time, signal))
    assert result["shape"] == "three-level waveform"
    assert result["conditions"]["shelf"]["value"] == 24
    assert "three levels" in result["notice"]
    assert "Sample faster" not in result["notice"]
    assert [edge["change"]["value"] for edge in result["edges"]] == pytest.approx([1.4, 1.6])


def test_clean_two_level_pulses_with_settling_are_rarely_marked():
    rng = np.random.default_rng(38697)
    marked = 0
    for index in range(500):
        before, dwell, after = rng.integers(40, 101, size=3)
        rise, fall = rng.uniform(1.5, 6., size=2)
        onset = before + rng.uniform(0., 1.)
        time = np.arange(before + dwell + after + 13, dtype=float)
        shape = np.zeros_like(time)
        # The end of each ramp approaches its plateau exponentially. / 各ランプの終端は台地へ指数的に近づく。
        for start, length, direction in ((onset, rise, 1), (onset + rise + dwell, fall, -1)):
            age = np.maximum(time - start - length, 0.)
            tail = rng.uniform(.025, .12)
            decay = rng.uniform(3., 13.)
            ramp = (1 - tail) * np.clip((time - start) / length, 0., 1.)
            shape += direction * (ramp - tail * np.expm1(-age / decay))
        baseline = rng.uniform(-2., 2.)
        step = rng.uniform(.5, 4.) * (-1 if index % 2 else 1)
        noise = rng.uniform(.0005, .006)
        signal = baseline + step * (shape + rng.normal(0., noise, time.size))
        result = fs.waveform_edges((time, signal))
        marked += not result["within_contract"]
    assert marked <= 50, f"{marked} of 500 clean records were marked"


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


def test_weak_ringing_keeps_normal_width_interval():
    time = np.arange(195.)
    level = np.interp(time, [34, 38, 127, 133], [-1., 2., 2., -1.])
    age = np.maximum(0., time - 38)
    code = .01
    signal = np.rint((level + .08 * np.exp(-age / 13) * np.sin(2 * np.pi * age / 8)) / code) * code
    result = fs.waveform_edges((time, signal), adc_step=code)
    ringing = result["conditions"]["ringing"]
    assert 0 < ringing["value"] < ringing["limit"] == .05
    assert ringing["met"] is True
    assert result["within_contract"] is True
    width = result["width"]
    assert width["lower"] <= 94 <= width["upper"]
    assert width["upper"] - width["lower"] < .6


@pytest.mark.parametrize(("gain", "offset"), [(1., 0.), (1., 1e12), (1e-16, 0.), (1e-320, 0.)])
def test_condition_fractions_use_the_resolved_step(gain, offset):
    time = np.arange(150.)
    signal = np.interp(time, [26.2, 29.8, 86.9, 91.1], [-1., 1., 1., -1.])
    result = fs.waveform_edges((time, offset + gain * signal))
    assert result["within_contract"] is True
    assert result["low"]["value"] == offset - gain
    assert result["high"]["value"] == offset + gain
    for key in ("noise", "ringing"):
        assert result["conditions"][key]["value"] == 0.
        assert result["conditions"][key]["limit"] == .05


@pytest.mark.parametrize(("gain", "offset"), [(1., 0.), (1., 1e12), (1e-250, 0.)])
def test_truncated_record_with_one_plateau_has_no_step_fractions(gain, offset):
    time = np.arange(70.)
    signal = np.clip((time - 30) / 31, 0, 1) + np.random.default_rng(29).normal(0, .02, time.size)
    result = fs.waveform_edges((time, offset + gain * signal))
    assert result["shape"] == "truncated pulse"
    assert result["transitions"] == 0
    assert not result["within_contract"]
    assert result["conditions"]["two_levels"]["value"] == 1
    for key in ("noise", "ringing", "baseline_drift"):
        assert result["conditions"][key]["met"] is None
        assert result["conditions"][key]["value"] is None


@pytest.mark.parametrize("step", [0., np.spacing(1.)])
def test_no_resolvable_step_is_refused(step):
    time = np.arange(200.)
    with pytest.raises(ValueError, match="constant record"):
        fs.waveform_edges((time, 1 + step * (time >= 70)))


@pytest.mark.parametrize(("lang", "action"), [
    ("en", "Capture at least 10 samples"),
    ("ja", "少なくとも10標本"),
    ("zh", "至少采集 10 个点"),
    ("tw", "至少擷取 10 個點"),
    ("ko", "샘플을 10개 이상 수집"),
    ("de", "mindestens 10 Abtastwerte"),
    ("hi", "कम से कम 10 नमूने"),
])
def test_short_flat_notice_gives_measured_length_and_action(monkeypatch, lang, action):
    monkeypatch.setenv("FULLSEYE_LANG", lang)
    assert get_language() == lang
    time = np.arange(71.)
    signal = np.where((time >= 27) & (time < 33), 1.25, -2.25)
    result = fs.waveform_edges((time, signal))
    assert result["conditions"]["short_flat"]["value"] == 6
    assert not result["within_contract"]
    assert "6" in result["notice"] and action in result["notice"]


def test_drift_and_high_noise_keep_a_complete_pulse():
    time = np.arange(450.)
    truth = np.interp(time, [125, 129, 306, 313], [-3., -1., -1., -3.])
    noise = np.random.default_rng(74103).normal(0, .025, time.size)
    signal = truth + np.linspace(-.12, .12, time.size) + noise
    result = fs.waveform_edges((time, signal))
    drift = result["conditions"]["baseline_drift"]
    assert 0 < drift["value"] < drift["limit"] == .05
    assert drift["met"] is True and result["within_contract"]
    assert result["width"]["lower"] <= 182.5 <= result["width"]["upper"]

    signal = truth + np.linspace(-.3, .3, time.size) + noise
    result = fs.waveform_edges((time, signal))
    drift = result["conditions"]["baseline_drift"]
    assert drift["met"] is False and drift["value"] > drift["limit"] == .05
    assert "baseline drift" in result["notice"] and "larger of the noise and 5% of the step" in result["notice"]
    assert result["width"]["lower"] <= 182.5 <= result["width"]["upper"]
    loud = truth + np.random.default_rng(74103).normal(0, .16, time.size)
    result = fs.waveform_edges((time, loud))
    assert result["conditions"]["noise"]["met"] is False
    assert result["conditions"]["ringing"]["limit"] == result["conditions"]["noise"]["value"] > .05
    assert result["conditions"]["baseline_drift"]["limit"] > .05
    assert result["width"]["lower"] <= 182.5 <= result["width"]["upper"]
