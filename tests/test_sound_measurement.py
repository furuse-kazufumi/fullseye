# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Calibrator and time-limit truth gates. / 校正器と時間区間の真値検査。"""

import numpy as np
import pytest

import fullseye as fs

RATE, TONE_HZ = 4096, 687.75
TIME = np.arange(RATE + 91) / RATE
CAL = 0.3 * np.cos(2 * np.pi * TONE_HZ * TIME + 0.43) + 0.02
MEASUREMENT = np.array([-0.13, 0, 0.17])


def test_calibrate_off_bin_keeps_sign_and_reports_uncertainty():
    result = fs.ledger.calibrate_sound_pressure(
        MEASUREMENT, CAL, RATE, TONE_HZ, 92, calibrator_uncertainty_db=0.2)
    rms = 0.3 / np.sqrt(2)
    gain = 20e-6 * 10 ** (92 / 20) / rms
    assert result["valid"] and result["tone_found"] and result["steady_gain"]
    assert not result["clipped"] and not result["recording_clipped"]
    assert result["tone_rms"] == pytest.approx(rms, rel=1e-13)
    assert result["pa_per_unit"] == pytest.approx(gain, rel=1e-13)
    np.testing.assert_allclose(result["pressure_pa"], MEASUREMENT * gain, rtol=1e-13, atol=0)
    assert result["uncertainty_db"] == pytest.approx(0.2, abs=1e-12)
    unknown = fs.calibrate_sound_pressure(MEASUREMENT, CAL, RATE, TONE_HZ, 92)
    assert unknown["valid"] and unknown["uncertainty_db"] is None


@pytest.mark.parametrize(("recording", "reason", "flag"), [
    (np.zeros_like(CAL), "tone not found", None),
    (0.3 * np.sin(2 * np.pi * (TONE_HZ + 0.5) * TIME), "tone not found", None),
    (CAL + 0.15 * np.cos(2 * np.pi * 821 * TIME), "tone not found", None),
    (np.where(TIME >= 0.5, 1.2 * CAL, CAL), "gain is not steady", "tone_found"),
    (np.r_[CAL[:-1], -1], "clipped", "clipped"),
    (CAL[:512], "too short", None),
])
def test_calibration_refuses_failed_checks(recording, reason, flag):
    result = fs.calibrate_sound_pressure(MEASUREMENT, recording, RATE, TONE_HZ, 92)
    assert not result["valid"]
    assert reason in result["reason"]
    assert "pressure_pa" not in result and "pa_per_unit" not in result
    if flag is not None:
        assert result[flag]


def test_calibration_checks_target_rail_and_bad_parameters():
    clipped = fs.calibrate_sound_pressure([-0.9, 0.2], CAL, RATE, TONE_HZ, 92, clip_level=0.9)
    assert not clipped["valid"] and clipped["recording_clipped"]
    with pytest.raises(ValueError, match="Nyquist"):
        fs.calibrate_sound_pressure(MEASUREMENT, CAL, RATE, RATE / 2, 92)
    with pytest.raises(ValueError, match="standard|uncertainty"):
        fs.calibrate_sound_pressure(MEASUREMENT, CAL, RATE, TONE_HZ, 92, calibrator_uncertainty_db=-1)
    with pytest.raises(ValueError, match="numeric range"):
        fs.calibrate_sound_pressure(MEASUREMENT, CAL, RATE, TONE_HZ, 1e308)
    with pytest.raises(ValueError, match="unmasked real"):
        fs.signal_level_intervals(np.ma.array([[0, 1], [1, 2]], mask=[[False, True], [False, False]]), upper=1)


def test_intervals_merge_then_use_duration_and_signed_levels():
    t = [0, 1, 1.5, 1.75, 2.75, 3, 4, 6, 7]
    y = [-5, -1, -4, 2, -4, -10, -12, -4, 100]
    result = fs.ledger.signal_level_intervals((t, y), lower=-8, upper=-4, min_duration=1, max_gap=0.25)
    np.testing.assert_array_equal(result["start"], [1, 3])
    np.testing.assert_array_equal(result["end"], [2.75, 6])
    np.testing.assert_array_equal(result["direction"], [1, -1])
    np.testing.assert_array_equal(result["peak"], [2, -12])
    np.testing.assert_allclose(result["mean"], [0.5 / 1.75, -34 / 3], rtol=2e-16, atol=1e-15)
    np.testing.assert_array_equal(result["duration"], [1.75, 3])


def test_raised_floor_equality_short_and_opposite_runs():
    data = np.array([[0, -3], [1, -9], [1.25, -2], [2.25, -4], [3, 0]])
    separated = fs.signal_level_intervals(data, lower=-8, upper=-4, max_gap=0.5, min_duration=1)
    np.testing.assert_array_equal(separated["start"], [0, 1.25])
    np.testing.assert_array_equal(separated["end"], [1, 2.25])
    assert fs.signal_level_intervals(data, upper=0)["start"].size == 0
    assert fs.signal_level_intervals(data, upper=-4, min_duration=2.5)["start"].size == 0


@pytest.mark.parametrize("pairs, options", [
    ([(0, 1), (0, 3)], {"upper": 0}),
    ([(0, 1), (1, np.nan)], {"upper": 0}),
    ([(0, 1), (1, 3)], {}),
    ([(0, 1), (1, 3)], {"lower": 2, "upper": 1}),
    ([(0, 1), (1, 3)], {"upper": 1, "max_gap": -1}),
])
def test_intervals_reject_invalid_time_levels_or_settings(pairs, options):
    with pytest.raises(ValueError):
        fs.signal_level_intervals(pairs, **options)


@pytest.mark.parametrize("name", ["calibrate_sound_pressure", "signal_level_intervals"])
def test_mcp_sample_is_executable_and_keeps_the_measurement(name, tmp_path):
    import opassist
    from fullseye.mcp.catalog import Catalog
    from fullseye.mcp.handles import HandleStore
    from fullseye.mcp.server import dispatch

    catalog = Catalog.load()
    store = HandleStore(roots=[str(tmp_path)], thumb_dir=str(tmp_path))

    def rpc(tool, **arguments):
        reply = dispatch({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                          "params": {"name": tool, "arguments": arguments}}, catalog, store)
        assert "error" not in reply, reply
        result = reply["result"]
        assert not result.get("isError"), result
        return result["structuredContent"]

    search = rpc("fullseye_find_ops", query=name, executable_only=True, limit=5)
    assert name in {row["name"] for row in search["ops"]}
    samples, params = opassist.sample_input(name)
    kinds = ["signal", "signal"] if name == "calibrate_sound_pressure" else ["pairs"]
    handles = [rpc("fullseye_import_json", envelope=fs.to_jsonable(sample, kind))["handle"]
               for sample, kind in zip(samples, kinds, strict=True)]
    pipeline = rpc("fullseye_pipeline", handle=handles[0], vision="none",
                   stages=[dict(op=name, inputs=handles, params=params)])
    result = store.get(pipeline["stages"][0]["value_handle"])[1]
    if name == "calibrate_sound_pressure":
        assert result["valid"] is True
        expected = samples[0] * (20e-6 * 10 ** (94 / 20)) / (0.25 / np.sqrt(2))
        np.testing.assert_allclose(result["pressure_pa"], expected, rtol=1e-13, atol=0)
    else:
        with pytest.raises(ValueError, match="last axis of 2"):
            fs.to_jsonable(np.zeros((2, 3)), "pairs")
        np.testing.assert_array_equal(result["start"], [1])
        np.testing.assert_array_equal(result["end"], [3])
        np.testing.assert_array_equal(result["peak"], [-18])
        np.testing.assert_array_equal(result["mean"], [-19])
