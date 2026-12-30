# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Signed waveform levels and competing fits. / 波形の符号付きレベルと競合する当てはめ。"""

import numpy as np
import pytest

import fullseye as fs


@pytest.mark.parametrize("size", [200, 2000, 20000])
def test_sampled_stair_keeps_four_levels(size):
    time = np.arange(size, dtype=float)
    levels = [0., .27, .69, 1.]
    ideal = np.interp(time / size, [0, .185, .25, .43, .49, .67, .72, 1], np.repeat(levels, 2))
    values = ideal + np.random.default_rng(23609).normal(0, .007, size)
    result = fs.waveform_edges((time, values))
    assert result["transitions"] == 3
    assert result["reason"] == "levels seen: 4"
    assert [level["value"] for level in result["levels"]] == pytest.approx(levels, abs=.015)
    assert [edge["change"]["value"] for edge in result["edges"]] == pytest.approx(np.diff(levels), abs=.02)
    assert all(result[name] is None for name in ("low", "high", "width", "period", "duty", "rise_time"))


def test_clean_turning_stair_reports_temporal_order_and_signed_changes():
    levels = [0., .32, .78, 1., .46, 0.]
    spans = np.cumsum([0, 29, 2.8, 17, 7.2, 23, 4.1, 21, 3.3, 14, 5.6, 32])
    time = np.arange(spans[-1]) - .12
    values = np.interp(time, spans, np.repeat(levels, 2))
    result = fs.waveform_edges((time, values))
    assert result["reason"] == "levels seen: 5"
    assert [item["value"] for item in result["levels"]] == pytest.approx(levels, abs=.015)
    assert [edge["change"]["value"] for edge in result["edges"]] == pytest.approx(np.diff(levels), abs=.02)
    assert all(result[name] is None for name in ("low", "high", "width", "period", "duty", "rise_time"))


def test_competing_counts_include_signed_measurements_and_evidence():
    time = np.arange(440.)
    values = np.interp(time, [55., 70., 73., 88.], [-1., -.08, -.08, 1.])
    result = fs.waveform_edges((time, values))
    assert result["transitions"] is None
    assert result["candidates"] == [1, 2]
    assert "sample faster" in result["reason"]
    single, shelf = result["candidate_details"]
    assert [level["value"] for level in single["levels"]] == pytest.approx([-1., 1.], abs=.03)
    assert [level["value"] for level in shelf["levels"]] == pytest.approx([-1., -.08, 1.], abs=.03)
    assert [edge["change"]["value"] for edge in shelf["edges"]] == pytest.approx([.92, 1.08], abs=.03)
    assert all(candidate["evidence"]["dwells"] for candidate in (single, shelf))
