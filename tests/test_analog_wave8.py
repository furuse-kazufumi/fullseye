# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Presence, partial measurements and local crossings. / 存在判定、部分計測と局所交点。"""

import numpy as np
import pytest

import fullseye as fs


def test_noise_has_no_pulse_or_harmonic_to_measure():
    rng = np.random.default_rng(14725)
    t = np.arange(320.)
    white = rng.normal(size=t.size)
    spectrum = np.fft.rfft(white)
    spectrum[1:] /= np.sqrt(np.arange(1, spectrum.size))
    signals = (white, np.fft.irfft(spectrum), np.rint(white), white.cumsum(),
               .02 * white + (t / t.size) ** 2, .02 * white + np.sin(.83 * t),
               np.where(t == 193, 1., .02 * white))
    for y in signals:
        with pytest.raises(ValueError, match="no two plateau states.+scan threshold"):
            fs.waveform_edges((t, y))
    with pytest.raises(ValueError, match="no measurable tone.+1%"):
        fs.waveform_harmonics(white, rate=1., harmonic_count=3)


def test_alternating_heights_report_ordered_levels():
    t = np.arange(350.)
    y = np.interp(t, [36, 44, 87, 95, 136, 144, 187, 195, 236, 244, 287, 295],
                  [-2, 2, 2, -2, -2, .2, .2, -2, -2, 2, 2, -2])
    result = fs.waveform_edges((t, y))
    assert result["levels_seen"] == 3
    assert [item["value"] for item in result["levels"]] == pytest.approx([-2, 2, -2, .2, -2, 2, -2])
    assert [edge["time"] for edge in result["edges"]] == pytest.approx([40, 91, 140, 191, 240, 291])
    assert result["period"] is result["width"] is result["duty"] is None


def test_truncated_edge_keeps_only_the_reached_plateau():
    y = np.r_[np.full(80, -2.), np.linspace(-2, -.5, 25)]
    result = fs.waveform_edges((np.arange(y.size), y))
    assert result["shape"] == "truncated pulse"
    assert result["low"]["value"] == -2
    assert result["high"] is result["rise_time"] is result["period"] is None
    assert result["transitions"] == 0


def test_rc_crossing_interval_stays_local():
    t = np.arange(380.)
    tau, start = 8., 60.4
    y = -2 + 3 * -np.expm1(-np.maximum(0., t - start) / tau)
    result = fs.waveform_edges((t, y))
    rise = result["rise_time"]
    truth = tau * np.log(9.)
    assert rise["value"] == pytest.approx(truth, abs=.2)
    assert rise["lower"] <= truth <= rise["upper"] < truth + 3.


def test_envelope_leads_with_the_reachable_bound():
    t = np.arange(32.)
    good = {"time": t, **{str(i): np.sin(t) + i * .1 for i in range(5)}}
    result = fs.waveform_envelope_check(good, (t, np.sin(t)))
    assert next(iter(result)) == "false_alarm_bound"
    assert result["false_alarm_bound"] == .25 and not result["target_met"]
    assert result["summary"].startswith("Reachable false alarm bound 25.0%")
