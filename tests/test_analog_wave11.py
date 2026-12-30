# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Noisy edge counts and timing cautions. / 雑音下の遷移数と時間計測の注意事項。"""

import numpy as np
import pytest

import fullseye as fs


@pytest.mark.parametrize(("smooth", "falling", "seed"), [(True, True, 31), (False, False, 1)])
def test_noisy_slow_edge_is_one_transition(smooth, falling, seed):
    t = np.arange(310.)
    ramp = np.clip((t - 115.3) / 50 + .5, 0., 1.)
    if smooth:
        ramp = (1 - np.cos(np.pi * ramp)) / 2
    ideal = 1 - ramp if falling else ramp
    y = -2.8 + 2 * (ideal + np.random.default_rng(seed).normal(0, .075, t.size))
    result = fs.waveform_edges((t, y))
    assert result["transitions"] == 1
    edge, = result["edges"]
    assert edge["direction"] == ("fall" if falling else "rise")
    assert edge["crossing"]["lower"] <= 115.3 <= edge["crossing"]["upper"]
    assert result["high"]["value"] - result["low"]["value"] == pytest.approx(2., abs=.08)


def test_noisy_pulse_with_crossings_eight_samples_apart_keeps_both_edges():
    t = np.arange(310.)
    x = np.clip((t - 115.3) / 4 + .5, 0., 1.) - np.clip((t - 123.3) / 4 + .5, 0., 1.)
    y = -2.8 + 2 * (x + np.random.default_rng(11).normal(0, .075, t.size))
    result = fs.waveform_edges((t, y))
    assert result["transitions"] == 2
    assert [edge["direction"] for edge in result["edges"]] == ["rise", "fall"]
    assert result["width"]["lower"] <= 8 <= result["width"]["upper"]


@pytest.mark.parametrize(("ramp", "wide_edges"), [(8., False), (28., True)])
def test_width_and_duty_caution_follows_the_measured_edge_span(ramp, wide_edges):
    t = np.arange(600.)
    x = (t + 20) % 100
    y = np.interp(x, [20 - ramp / 2, 20 + ramp / 2, 60 - ramp / 2, 60 + ramp / 2], [-2.8, -.8, -.8, -2.8])
    result = fs.waveform_edges((t, y))
    for name, truth in (("width", 40.), ("duty", .4), ("period", 100.)):
        estimate = result[name]
        assert estimate["lower"] <= truth <= estimate["upper"]
    assert ("width_and_duty" in result["cautions"]) == wide_edges
    if wide_edges:
        assert "5%" in result["cautions"]["width_and_duty"]


def test_known_rail_voltage_flags_clipping():
    t = np.arange(101.)
    y = np.interp(t, [20, 30, 70, 80], [-2.8, 5.2, 5.2, -2.8]).clip(-4, 1.2)
    result = fs.waveform_edges((t, y))
    assert result["low"]["value"] == pytest.approx(-2.8)
    assert result["high"]["value"] == pytest.approx(1.2)
    assert result["cautions"] == {}
    with pytest.raises(ValueError, match="ADC rail clips a plateau"):
        fs.waveform_edges((t, y), clip_limits=(-4, 1.2))


@pytest.mark.parametrize(("lang", "flat_samples", "interval"), [
    ("ja", "平坦部に各3標本", "判定には区間"),
    ("en", "3 flat samples", "intervals to decide"),
    ("zh", "平台各至少需要 3 个采样点", "依据区间"),
    ("tw", "平臺各至少需要 3 個取樣點", "依區間判斷"),
    ("ko", "각각 샘플이 최소 3개", "구간을 사용"),
    ("de", "3 auf dem Plateau", "Intervalle für die Entscheidung"),
    ("hi", "कम से कम 3 नमूने", "निर्णय के लिए अंतराल"),
])
def test_result_cautions_follow_the_library_language(monkeypatch, lang, flat_samples, interval):
    monkeypatch.setenv("FULLSEYE_LANG", lang)
    t = np.arange(600.)
    x = (t + 20) % 100
    y = np.interp(x, [6, 34, 46, 74], [-2.8, -.8, -.8, -2.8])
    cautions = fs.waveform_edges((t, y))["cautions"]
    assert set(cautions) == {"width_and_duty"}
    assert interval in cautions["width_and_duty"]
    fast = fs.waveform_edges((np.arange(40.), np.tile([-2., -2., 1., 1., 1.], 8)))
    assert flat_samples in fast["cautions"]["period"]
