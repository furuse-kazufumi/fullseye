# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Independent trials for industrial records. / 工業波形の独立試験。"""

import numpy as np
import pytest

import fullseye as fs

CASES = 200


def test_envelope_held_out_false_alarm_and_shifted_defect():
    rng = np.random.default_rng(712)
    x = np.linspace(0, 1, 101)
    model = 90 * np.maximum(x - 0.2, 0) ** 2
    references = {"stroke": x, **{f"part_{i}": model + offset
                                  for i, offset in enumerate(rng.normal(0, 0.4, 80))}}
    options = dict(axis_key="stroke", max_shift=0, false_alarm_target=0.1)
    good = 0
    held_out = rng.normal(0, 0.4, CASES)
    assert held_out.size == CASES
    for offset in held_out:
        result = fs.waveform_envelope_check(references, (x, model + offset), **options)
        good += result["status"] == "pass"
        expected = np.all((model[:-1] + offset >= result["lower"][:-1]) &
                          (model[:-1] + offset <= result["upper"][:-1]))
        assert (result["status"] == "pass") == expected
    print(f"envelope good-part simultaneous coverage: {good}/{CASES}; false alarms: {CASES - good}/{CASES}")
    assert good >= 165

    shift = 0.02
    defect = np.where((x >= 0.58) & (x < 0.68), -10, 0)
    # Extend both ends so the complete shift search is observed. / ずれ候補の全域を測る。
    result = fs.ledger.waveform_envelope_check(
        references, (np.r_[0, x + shift, 1.02 + shift], np.r_[model[0], model + defect, model[-1]]),
        **dict(options, max_shift=0.03))
    assert result["shift"] == pytest.approx(shift, abs=0.002)
    assert result["status"] == "fail" and len(result["intervals"]) == 1
    excursion = result["intervals"][0]
    assert excursion["side"] == -1
    assert excursion["start"] == pytest.approx(0.58, abs=0.011)
    assert excursion["end"] == pytest.approx(0.68, abs=0.011)
    assert excursion["peak_excess"] == pytest.approx(10 - result["half_width"], abs=0.25)
    assert fs.waveform_envelope_check({"time": x, "one": model}, (x, model))["status"] == "cannot_tell"
    assert fs.waveform_envelope_check(references, (x[3:], model[3:]), **options)["status"] == "cannot_tell"


def test_sensor_bounds_cover_signed_affine_truth():
    rng = np.random.default_rng(713)
    hits = 0
    for i in range(CASES):
        mode, lo, hi = [("4-20ma", 4, 20), ("0-10v", 0, 10), ("two-point", -3, 8)][i % 3]
        start, stop = rng.uniform(-100, 100, 2)
        t = np.arange(12) / 8
        truth = rng.uniform(lo + 0.3, hi - 0.3, t.size)
        error = rng.uniform(0.01, 0.25)
        reading = truth + rng.uniform(-error, error, t.size)
        endpoints = dict(input_low=lo, input_high=hi) if mode == "two-point" else {}
        result = fs.scale_sensor_signal((t, reading), unit="kN", output_low=start, output_high=stop,
                                        mode=mode, input_uncertainty=error, **endpoints)
        expected = (1 - (truth - lo) / (hi - lo)) * start + ((truth - lo) / (hi - lo)) * stop
        hits += np.all((expected >= result["lower"]) & (expected <= result["upper"]))
        assert result["gain"] == pytest.approx((stop - start) / (hi - lo))
        assert set(result["status"]) == {"ok"}
    print(f"sensor full-record propagated interval coverage: {hits}/{CASES}")
    assert hits == CASES


def test_sensor_faults_precedence_and_zero_volts():
    t = np.arange(11) / 2
    x = [0, 3.6, 3.95, 4, 12, 12.01, 12.0, 12.00, 19.9, 20, 22]
    result = fs.ledger.scale_sensor_signal((t, x), unit="bar", output_low=-10, output_high=70,
                                          stuck_duration=1, stuck_tolerance=0.011)
    assert result["status"] == ["broken_wire", "below_range", "below_range", "ok", "stuck", "stuck",
                                "stuck", "stuck", "ok", "ok", "above_range"]
    assert result["value"][0] is result["lower"][0] is result["upper"][0] is None
    assert result["value"][3] == -10
    assert result["value"][-1] == 80
    volts = fs.scale_sensor_signal((t, np.zeros_like(t)), unit="Pa", output_low=12, output_high=5, mode="0-10v")
    assert volts["value"] == [12] * t.size and volts["status"] == ["ok"] * t.size
    with pytest.raises(ValueError, match="broken_below"):
        fs.scale_sensor_signal((t, x), unit="bar", output_low=-10, output_high=70, broken_below=5)


def test_alignment_covers_curved_truth_and_preserves_every_gap():
    rng = np.random.default_rng(714)
    hits = 0
    for _ in range(CASES):
        ra, rb, target = rng.uniform([70, 25, 30], [120, 55, 65])
        start_a, start_b = rng.uniform(-1, 1), rng.uniform(-0.08, 0.08)
        start_b += start_a
        xa, xb = start_a + np.arange(80) / ra, start_b + np.arange(45) / rb
        keep_a, keep_b = rng.integers(8, 30, 2)
        a = np.delete(xa, slice(keep_a, keep_a + 4))
        b = np.delete(xb, slice(keep_b, keep_b + 5))
        result = fs.align_signals((a, 5 * a ** 2 - 3), (b, -3 * b ** 2 + 1),
                                  rate_a=ra, rate_b=rb, target_rate_hz=target, bandwidth_a=ra * 0.4)
        tape_ok = True
        for key, source, kept, missing, coefficient, offset, rate in (("a", xa, a, 4, 5, -3, ra),
                                                                      ("b", xb, b, 5, -3, 1, rb)):
            start = keep_a if key == "a" else keep_b
            grid = result["time"]
            supported = ((grid >= source[0] - 1e-12) & (grid <= source[-1] + 1e-12)
                         & ~((grid > source[start - 1] + 1e-12) & (grid < source[start + missing] - 1e-12)))
            np.testing.assert_array_equal(result[f"valid_{key}"], supported)
            values = np.array(result[key], dtype=float)
            assert np.isnan(values[~supported]).all()
            # Linear interpolation error is bounded by max |y''| h²/8. / 線形補間の誤差上界。
            error = abs(coefficient) / (4 * rate ** 2)
            actual = coefficient * grid[supported] ** 2 + offset
            tape_ok &= np.all(np.abs(values[supported] - actual) <= error + 1e-12)
            assert kept.size == source.size - missing
        assert result["alias_a"] == ("alias_risk" if ra * 0.4 >= target / 2 else "band_within_nyquist")
        assert result["alias_b"] == ("unknown" if target < rb else "not_downsampled")
        hits += tape_ok
    print(f"alignment full-record interpolation interval coverage: {hits}/{CASES}")
    assert hits == CASES


def test_alignment_refuses_wrong_clock_and_keeps_endpoints():
    a, b = ([0.0, 0.1, 0.3], [-2.0, -1.0, 1.0]), ([0.1, 0.3, 0.5], [3, 5, 7])
    result = fs.ledger.align_signals(a, b, rate_a=10, rate_b=5)
    assert result["a"] == [-2.0, -1.0, None, 1.0, None, None]
    assert result["b"][0] is None
    np.testing.assert_allclose(result["b"][1:], [3, 4, 5, 6, 7], atol=1e-14)
    with pytest.raises(ValueError, match="declared sample clock"):
        fs.align_signals(a, b, rate_a=9, rate_b=5)
