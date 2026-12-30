# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Transition counts across noise levels. / 雑音レベルを変えたときの遷移数。"""

import numpy as np
import pytest

import fullseye as fs


def _record(levels, width, dwell, style, offset):
    """Construct sampled plateaus and known crossings. / 台地と既知の交点を標本化する。"""
    tail = 16 if style == "ringing" else 0
    starts = 83 + offset + np.arange(len(levels) - 1) * (width + dwell + tail)
    time = np.arange(np.ceil(starts[-1] + width + tail + 103))
    values = np.full(time.shape, levels[0])
    for start, jump in zip(starts, np.diff(levels), strict=True):
        progress = np.clip((time - start) / width, 0., 1.)
        if style == "smooth":
            progress = (1 - np.cos(np.pi * progress)) / 2
        if style == "ringing":
            age = np.clip(time - start - width, 0, tail)
            progress += .17 * np.exp(-age / 5) * np.sin(age * np.pi / 4)
        values += jump * progress
    return time, values, starts + width / 2


@pytest.mark.parametrize(("width", "spacing"), [(20, 80), (50, 80), (3, 20)])
def test_quiet_stairs_do_not_merge(width, spacing):
    time = np.arange(600.)
    levels = [.2, -.3, -.8]
    values = levels[0] - .5 * (np.clip((time - 250) / width + .5, 0, 1)
                              + np.clip((time - 250 - spacing) / width + .5, 0, 1))
    rng = np.random.default_rng(129019 + width)
    for noise in (0, .001, .005, .01, .02, .03, .05):
        result = fs.waveform_edges((time, values + rng.normal(0, noise, time.size)))
        assert result["transitions"] == 2
        assert [edge["direction"] for edge in result["edges"]] == ["fall", "fall"]
        assert [level["value"] for level in result["levels"]] == pytest.approx(levels, abs=.035)


def test_sparse_slow_pulse_keeps_both_transitions():
    time = np.arange(600.)
    expected = np.interp(time, [225, 275, 305, 355], [-2., 1., 1., -2.])
    rng = np.random.default_rng(122434)
    for amount in (0, .001, .005, .01, .02, .03, .05):
        result = fs.waveform_edges((time, expected + rng.normal(0, 3 * amount, time.size)))
        assert result["transitions"] == 2
        assert [edge["direction"] for edge in result["edges"]] == ["rise", "fall"]
        assert [edge["time"] for edge in result["edges"]] == pytest.approx([250., 330.], abs=2.5)


def test_undersampled_shelf_returns_competing_counts():
    time = np.arange(440.)
    values = np.interp(time, [55., 70., 73., 88.], [-1., -.08, -.08, 1.])
    result = fs.waveform_edges((time, values))
    assert result["status"] == result["shape"] == "undecided"
    assert result["transitions"] is None
    assert result["candidates"] == [1, 2]
    assert result["edges"] == []
    assert result["rise_time"] is None
    assert "transitions" in result["unavailable"]


def test_exact_samples_resolve_a_small_middle_step():
    time = np.arange(205.)
    expected = np.repeat([1., .01, 0.], [100, 5, 100])
    result = fs.waveform_edges((time, expected))
    assert result["transitions"] == 2
    assert [edge["direction"] for edge in result["edges"]] == ["fall", "fall"]
    assert [level["value"] for level in result["levels"]] == pytest.approx([1., .01, 0.])


@pytest.mark.parametrize("style", ["linear", "smooth", "ringing"])
def test_counts_across_noise_on_stairs_pulses_and_trains(style):
    rng = np.random.default_rng(128051 + len(style))
    families = [(-1., 1.), (-1., 0., 1.), (1., .22, -1.), (-1., -1/3, 1/3, 1.),
                (1., .63, -.1, -1.), (-1., -.5, 0., .5, 1.), (1., .75, .08, -.32, -1.),
                (-1., 1., -1.), (-1., 1., -1., 1., -1., 1., -1.)]
    for i, levels in enumerate(families):
        direction = ["rise" if jump > 0 else "fall" for jump in np.diff(levels)]
        for width, dwell in ((1, 5), (3, 8), (12, 17), (30, 36), (60, 66)):
            time, values, crossings = _record(levels, width, dwell, style, rng.uniform(.15, .85))
            maximum = min(.05 * np.ptp(levels), np.min(np.abs(np.diff(levels))) / 10)
            for fraction in (0, .02, .1, .2, .4, .6, 1.):
                result = fs.waveform_edges((time, values + rng.normal(0, fraction * maximum, time.size)))
                context = (style, i, width, dwell, fraction)
                outside = len(set(levels)) > 2 or style == "ringing" or (len(levels) > 2 and dwell < 10)
                fits = result.get("candidate_details", [result])
                correct = any(fit["transitions"] == len(direction)
                              and [edge["direction"] for edge in fit["edges"]] == direction
                              and [edge["time"] for edge in fit["edges"]] == pytest.approx(
                                  crossings, abs=max(1.5, .21 * width)) for fit in fits)
                if outside and (not correct or not result["within_contract"]):
                    assert result["within_contract"] is False and result["notice"].startswith("Outside"), context
                    assert result["transition_count"]["value"] >= 1, context
                else:
                    assert correct, context
