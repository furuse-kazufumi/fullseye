# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Pulse evidence, shape and uncertainty regressions. / パルスの検出、形状、不確かさの回帰試験。"""

import numpy as np
import pytest

import analog_waveforms
import fullseye as fs


def _train(period, count, noise):
    t = np.arange(period * count, dtype=float)
    phase = (t + .84 * period) % period
    on = np.clip((phase + 2.5) / 5, 0., 1.) - np.clip((phase - .45 * period + 2.5) / 5, 0., 1.)
    on += np.clip((phase - period + 2.5) / 5, 0., 1.)
    return t, -2.8 + 2 * (on + np.random.default_rng(932).normal(0, noise, size=t.size))


@pytest.mark.parametrize("period", [20, 30, 40, 50])
@pytest.mark.parametrize("noise", [0., .005])
def test_fast_trapezoids_have_observed_plateaus_and_period(period, noise):
    result = fs.waveform_edges(_train(period, 10, noise))
    assert result["transitions"] >= 16
    assert result["period"]["value"] == pytest.approx(period, abs=.12)
    assert result["low"]["value"] == pytest.approx(-2.8, abs=.05)
    assert result["high"]["value"] == pytest.approx(-.8, abs=.05)


def test_short_repeat_can_leave_shape_and_crossings_unresolved():
    t = np.arange(48, dtype=float)
    y = np.tile([-2., -2., -2., -2., -2., -2., 1., 1.], 6)
    result = fs.waveform_edges((t, y))
    assert "Several shapes fit" in result["reason"]
    assert result["period"] is None
    assert result["rise_time"] is result["width"] is None


def test_ramp_and_random_walk_report_unsupported_pulse_evidence():
    t = np.arange(320, dtype=float)
    for seed, kind in ((0, "ramp"), (30, "walk")):
        noise, innovations = np.random.default_rng(seed).normal(size=(2, t.size))
        signal = noise + 12 * t / t.size if kind == "ramp" else innovations.cumsum()
        with pytest.raises(ValueError, match="wandering baseline and a pulse can be indistinguishable"):
            fs.waveform_edges((t, signal))


def test_per_edge_processing_only_visits_local_dwells(monkeypatch):
    lengths = []
    original = analog_waveforms._edge_crossings

    def record_length(t, z, *args):
        lengths.append(z.size)
        return original(t, z, *args)

    monkeypatch.setattr(analog_waveforms, "_edge_crossings", record_length)
    t, y = _train(200, 24, .008)
    result = fs.waveform_edges((t, y))
    assert result["period"]["value"] == pytest.approx(200., abs=.12)
    assert len(lengths) >= 45
    assert sum(lengths) < 3 * t.size


def test_quiet_sag_and_ringing_retain_the_rising_edge():
    t = np.arange(440, dtype=float)
    x = (t - 56.4) / 14.
    elapsed = np.maximum(0., x - 1)
    after = np.clip(x, 0., 1.)
    ringing = after + .15 * np.exp(-.055 * elapsed) * np.sin(4.5 * elapsed)
    sag = np.interp(t, [56.4, 77., t[-1]], [0., 1., .85])
    for y in (ringing, sag):
        result = fs.waveform_edges((t, y))
        assert result["low"]["value"] == 0.
        assert .88 < result["high"]["value"] < 1.04
        assert result["transitions"] == 1
        assert result["edges"][0]["direction"] == "rise"
        assert result["period"] is None
        assert set(result["provisional"]) == {
            "overshoot", "undershoot", "rise_settling_time", "fall_settling_time"
        }


def test_noisy_middle_shelf_has_distinct_levels_and_transitions():
    t = np.arange(440, dtype=float)
    ideal = np.interp(t, [35, 39, 53, 58, 164, 169, 183, 187], [0, .52, .52, 1, 1, .52, .52, 0])
    result = fs.waveform_edges((t, ideal + np.random.default_rng(1).normal(0, .07, t.size)))
    assert "three-level" in result["shape"]
    assert [item["value"] for item in result["levels"]] == pytest.approx([0., .52, 1., .52, 0.], abs=.07)
    assert [edge["direction"] for edge in result["edges"]] == ["rise", "rise", "fall", "fall"]
    assert result["period"] is result["width"] is None


def test_alternating_heights_keep_short_visits_and_withhold_period():
    t = np.arange(680, dtype=float)
    phase = (t + 40) % 120
    heights = np.where(((t + 40) // 120) % 2, .41, 1.)
    ideal = heights * np.clip(np.minimum(phase / 7, (65 - phase) / 7), 0, 1)
    y = ideal + np.random.default_rng(7).normal(0, .065, t.size)
    result = fs.waveform_edges((t, y))
    expected = [1., 0., .41, 0.] * 3
    assert any(fit.get("levels_seen") == 3
               and [item["value"] for item in fit["levels"]] == pytest.approx(expected, abs=.06)
               for fit in result.get("candidate_details", [result]))
    assert result["period"] is result["width"] is result["duty"] is None


def test_noisy_cut_edge_does_not_create_a_third_complete_transition():
    t = np.arange(199, dtype=float)
    y = np.interp(t, [42, 49, 100, 108, 191, 214], [0, 1, 1, 0, 0, 1])
    y += np.random.default_rng(0).normal(0, .065, t.size)
    result = fs.waveform_edges((t, y))
    assert "truncated pulse" in result["shape"]
    assert result["transitions"] == 2
    assert [edge["direction"] for edge in result["edges"]] == ["rise", "fall"]
    assert result["period"] is None


def test_rise_intervals_tighten_without_losing_coverage():
    t = np.arange(400, dtype=float)
    rng = np.random.default_rng(67325)
    widths = []
    covered = 0
    for _ in range(60):
        duration = rng.uniform(14, 26)
        ideal = np.clip((t - rng.uniform(63, 64)) / duration, 0, 1)
        truth = .8 * duration
        estimate = fs.waveform_edges((t, ideal + rng.normal(0, .045, t.size)))["rise_time"]
        if estimate is None:
            continue
        widths.append((estimate["upper"] - estimate["lower"]) / truth)
        covered += estimate["lower"] <= truth <= estimate["upper"]
    assert covered >= 57
    assert np.median(widths) < .40


def test_harmonics_checks_coloured_background_before_fitting():
    rng = np.random.default_rng(0)
    _, innovations = rng.normal(size=(2, 320))
    spectrum = np.fft.rfft(innovations)
    spectrum[1:] /= np.sqrt(np.arange(1, spectrum.size))
    pink = np.fft.irfft(spectrum)
    with pytest.raises(ValueError, match="no measurable tone.+wandering background"):
        fs.waveform_harmonics(pink, rate=1., harmonic_count=3)
    for background in (pink, innovations.cumsum()):
        t = np.arange(background.size, dtype=float)
        y = np.sin(2 * np.pi * .093 * t) + .02 * background / np.std(background)
        result = fs.waveform_harmonics(y, rate=1., harmonic_count=3)
        assert result["fundamental"]["value"] == pytest.approx(.093, abs=.0002)
