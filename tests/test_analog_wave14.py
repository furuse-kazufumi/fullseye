# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""ADC dwell discrimination and sample limits. / ADC の滞留識別と標本化の限界。"""

import numpy as np
import pytest

import fullseye as fs


@pytest.mark.parametrize("known_resolution", [False, True])
@pytest.mark.parametrize("ringing", [False, True])
def test_adc_edges_stay_two_level(known_resolution, ringing):
    t = np.arange(570.) + .23
    low, high, step = -1.21, .86, .055
    rise, fall = (6., 4.) if ringing else (135., 93.)
    start = 47.2
    stop = start + rise + 126.4
    ideal = np.interp(t, [start, start + rise, stop, stop + fall], [low, high, high, low])
    if ringing:
        for sign, edge_end in [(1, start + rise), (-1, stop + fall)]:
            age = np.maximum(0., t - edge_end)
            ideal += sign * .34 * np.exp(-age / 11) * np.sin(2 * np.pi * age / 15)
    samples = step * np.rint((ideal + np.random.default_rng(740).normal(0., .003, t.size)) / step)
    result = fs.waveform_edges((t, samples), adc_step=step if known_resolution else None)
    assert [edge["direction"] for edge in result["edges"]] == ["rise", "fall"]
    for name, truth in (("low", low), ("high", high), ("width", stop + fall / 2 - start - rise / 2),
                        ("rise_time", .8 * rise), ("fall_time", .8 * fall)):
        estimate = result[name]
        assert estimate["lower"] <= truth <= estimate["upper"]


@pytest.mark.parametrize("noise", [.001, .003])
def test_noisy_eight_bit_shelves_keep_signed_levels(noise):
    t = np.arange(285.) + .41
    levels = np.array([.83, -.32, -1.24])
    step = 3.3 / 255
    ideal = np.interp(t, [55, 68, 139, 153], np.repeat(levels, 2)[1:-1])
    samples = step * np.rint((ideal + np.random.default_rng(139).normal(0., noise * np.ptp(levels), t.size)) / step)
    result = fs.waveform_edges((t, samples))
    assert result["shape"] == "three-level waveform"
    assert result["transitions"] == 2
    assert [level["value"] for level in result["levels"]] == pytest.approx(levels, abs=step)
    assert [edge["change"]["value"] for edge in result["edges"]] == pytest.approx(np.diff(levels), abs=step)
    assert all(result[name] is None for name in ("width", "rise_time", "fall_time"))


def test_downward_subsample_pulse_has_width_and_zero_duration_lower_bounds():
    t = np.arange(140.)
    signal = np.interp(t, [35.75, 36.25, 88.1, 88.6], [1.1, -.9, -.9, 1.1])
    result = fs.waveform_edges((t, signal))
    assert [edge["direction"] for edge in result["edges"]] == ["fall", "rise"]
    for key in ("rise_time", "fall_time"):
        assert result[key]["lower"] == 0 < .4 <= result[key]["upper"]
        assert result["repeatability"][key]["events"][0]["lower"] == 0
    assert result["width"]["lower"] <= 52.35 <= result["width"]["upper"]
    assert result["cautions"] == {}
    assert result["period"] is result["duty"] is None
    assert "repeating signal" in result["unavailable"]["period"]
    assert all("capture" not in reason.lower() for reason in result["unavailable"].values())


@pytest.mark.parametrize("triangle", [False, True])
def test_quantized_continuous_ramps_are_outside_pulse_timing(triangle):
    t = np.arange(540.)
    phase = ((t + 18.9) / 89.1) % 1
    wave = 1 - np.abs(2 * phase - 1) if triangle else phase
    samples = np.rint(170 * wave) / 255
    with pytest.raises(ValueError, match="does not apply.*sustained plateau states"):
        fs.waveform_edges((t, samples))


def test_flat_record_requests_a_changing_signal():
    with pytest.raises(ValueError, match="constant record.*capture a changing signal"):
        fs.waveform_edges((np.arange(80.), np.full(80, -2.)))


@pytest.mark.parametrize("step", [0., -1., np.nan, np.inf, True])
def test_adc_step_requires_positive_finite_resolution(step):
    with pytest.raises(ValueError, match="adc_step"):
        fs.waveform_edges((np.arange(20.), np.repeat([-1., 1.], 10)), adc_step=step)
