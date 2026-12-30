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


def test_calibration_warns_about_repeated_extremes_below_the_declared_rail():
    clipped = np.clip(CAL - 0.02, -0.25, 0.25)
    result = fs.calibrate_sound_pressure(MEASUREMENT, clipped, RATE, TONE_HZ, 92, min_tone_snr_db=10)
    assert result["valid"] and result["pa_per_unit"] > 0
    assert "samples share an extreme value" in result["warnings"][0]
    assert "Possible clipping below clip_level" in result["warnings"][0]
    refused = fs.calibrate_sound_pressure(MEASUREMENT, clipped, RATE, TONE_HZ, 92, clip_level=0.25)
    assert not refused["valid"] and "pressure_pa" not in refused
    clean = fs.calibrate_sound_pressure(MEASUREMENT, CAL, RATE, TONE_HZ, 92)
    assert clean["valid"] and not clean.get("warnings")


def test_broadband_calibration_bounds_tone_and_retains_refusals():
    rng = np.random.default_rng(529462)
    noise = rng.normal(0, 0.05, CAL.size)
    options = dict(calibrator_uncertainty_db=0.2)

    def calibrate(cal, **kwargs):
        return fs.calibrate_sound_pressure(MEASUREMENT, cal, RATE, TONE_HZ, 92, **options, **kwargs)

    np.testing.assert_equal(calibrate(CAL), calibrate(CAL, allow_broadband_noise=True))
    noisy = CAL + noise
    assert not calibrate(noisy)["valid"]
    recovered = calibrate(noisy, allow_broadband_noise=True)
    lo, hi = recovered["tone_rms_interval"]
    assert lo < 0.3 / np.sqrt(2) < hi
    assert recovered["valid"] and recovered["pressure_pa"][0] < 0 < recovered["pressure_pa"][2]
    assert recovered["uncertainty_db"] > calibrate(CAL)["uncertainty_db"]
    for rejected in (np.r_[noisy[:-1], -1], np.where(TIME >= 0.5, 1.2 * CAL, CAL) + noise,
                     noisy + 0.15 * np.cos(2 * np.pi * 821 * TIME), noise):
        result = calibrate(rejected, allow_broadband_noise=True)
        assert not result["valid"] and "pressure_pa" not in result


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


def test_intervals_drop_short_peaks_and_measure_noise_separation():
    pairs = [(0, 54), (0.5, 63), (1.25, 54), (1.33, 62), (1.42, 54), (2, 54)]
    settings = dict(upper=60, max_gap=0.1, min_duration=0.2)
    old = fs.signal_level_intervals(pairs, **settings)
    clean = fs.signal_level_intervals(pairs, **settings, drop_short_first=True, quiet_span_s=(0.15, 0.45))
    np.testing.assert_array_equal(old["end"], [1.42])
    np.testing.assert_array_equal(clean["start"], [0.5])
    np.testing.assert_array_equal(clean["end"], [1.25])
    np.testing.assert_array_equal(clean["above_noise_db"], [9])
    np.testing.assert_array_equal(clean["uncertain"], [False])

    ramp = [(0, 55), (0.1, 57), (0.3, 58), (0.5, 59.8), (0.9, 60), (1.3, 72)]
    options = dict(upper=58, noise_level_db=57)
    weak = fs.signal_level_intervals(ramp, **options)
    np.testing.assert_array_equal(weak["start"], [0.5])
    np.testing.assert_allclose(weak["above_noise_db"], [10 * np.log10((10 ** 0.28 + 10 ** 0.3) / 2)], atol=1e-13)
    np.testing.assert_array_equal(weak["uncertain"], [True])
    on_boundary = fs.signal_level_intervals([(0, 60), (1, 55)], **options)
    np.testing.assert_array_equal(on_boundary["uncertain"], [False])

    opposite = [(0, 65), (1, 40), (1.1, 65), (2.1, 0)]
    split = fs.signal_level_intervals(opposite, lower=52, drop_short_first=True, **settings)
    np.testing.assert_array_equal(split["end"], [1, 2.1])
    with pytest.raises(ValueError, match="inside the record"):
        fs.signal_level_intervals(ramp, upper=58, quiet_span_s=(0, 2))


def test_raised_floor_equality_short_and_opposite_runs():
    data = np.array([[0, -3], [1, -9], [1.25, -2], [2.25, -4], [3, 0]])
    separated = fs.signal_level_intervals(data, lower=-8, upper=-4, max_gap=0.5, min_duration=1)
    np.testing.assert_array_equal(separated["start"], [0, 1.25])
    np.testing.assert_array_equal(separated["end"], [1, 2.25])
    assert fs.signal_level_intervals(data, upper=0)["start"].size == 0
    assert fs.signal_level_intervals(data, upper=-4, min_duration=2.5)["start"].size == 0


def test_inclusive_decimal_duration_and_gap_with_timestamp_precision():
    duration = [(0.2, -2), (0.3, 0)]
    kept = fs.signal_level_intervals(duration, lower=-1, min_duration=0.1)
    np.testing.assert_array_equal(kept["start"], [0.2])
    np.testing.assert_array_equal(kept["peak"], [-2])
    assert not fs.signal_level_intervals(duration, lower=-1, min_duration=0.100001)["start"].size

    pairs = [(8.1, 2), (8.2, 0), (8.3, 3), (8.5, 0)]
    joined = fs.signal_level_intervals(pairs, upper=1, max_gap=0.1)
    np.testing.assert_array_equal(joined["end"], [8.5])
    np.testing.assert_array_equal(joined["peak"], [3])
    split = fs.signal_level_intervals(pairs, upper=1, max_gap=0.099999)
    np.testing.assert_array_equal(split["end"], [8.2, 8.5])
    next_time = np.nextafter(1.0, 2.0)
    near = fs.signal_level_intervals([(0, 2), (1, 0), (next_time, 3), (2, 0)], upper=1)
    np.testing.assert_array_equal(near["end"], [1, 2])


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

    def rpc(tool, *, raw=False, **arguments):
        reply = dispatch({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                          "params": {"name": tool, "arguments": arguments}}, catalog, store)
        assert "error" not in reply, reply
        result = reply["result"]
        assert not result.get("isError"), result
        return result if raw else result["structuredContent"]

    search = rpc("fullseye_find_ops", query=name, executable_only=True, limit=5)
    assert name in {row["name"] for row in search["ops"]}
    card, = rpc("fullseye_op_cards", names=[name])["cards"]
    assert card["executable"]
    units = {row["name"]: row["unit"] for row in card["parameters"]}
    samples, params = opassist.sample_input(name)
    kinds = ["signal", "signal"] if name == "calibrate_sound_pressure" else ["pairs"]
    handles = [rpc("fullseye_import_json", envelope=fs.to_jsonable(sample, kind))["handle"]
               for sample, kind in zip(samples, kinds, strict=True)]
    pipeline = rpc("fullseye_pipeline", handle=handles[0], vision="none",
                   stages=[dict(op=name, inputs=handles, params=params)])
    result = store.get(pipeline["stages"][0]["value_handle"])[1]
    if name == "calibrate_sound_pressure":
        assert card["input_names"] == ["x", "calibration"]
        assert units["rate"] == "Hz" and units["level_db_spl"] == "dB SPL"
        assert result["valid"] is True
        expected = samples[0] * (20e-6 * 10 ** (94 / 20)) / (0.25 / np.sqrt(2))
        np.testing.assert_allclose(result["pressure_pa"], expected, rtol=1e-13, atol=0)
        interval_line, fit_line = pipeline["notices"][-2:]
        assert "tone_rms_interval" in interval_line and "95%" in interval_line
        assert "fit_uncertainty_db" in fit_line and "wider" in fit_line
        bad = rpc("fullseye_pipeline", vision="none", raw=True,
                  stages=[dict(op=name, inputs=handles, params=dict(params, tone_hz=130.0))])
        assert bad["content"][0]["text"].startswith("Calibration invalid: ")
        value = bad["structuredContent"]["stages"][0]["value"]
        assert value["valid"] is False and "pressure_pa" not in value
    else:
        assert units["max_gap"] == units["min_duration"] == "s"
        assert pipeline["stages"][0]["units"]["duration"] == "s"
        assert pipeline["stages"][0]["units"]["peak"] == "input level"
        with pytest.raises(ValueError, match="last axis of 2"):
            fs.to_jsonable(np.zeros((2, 3)), "pairs")
        np.testing.assert_array_equal(result["start"], [1])
        np.testing.assert_array_equal(result["end"], [3])
        np.testing.assert_array_equal(result["peak"], [-18])
        np.testing.assert_array_equal(result["mean"], [-19])


def test_comparison_reports_tail_and_refuses_a_different_sample_rate():
    from examples.machine_sound_changes import MACHINE_BANDS, RATE, compare_recordings

    before = np.random.default_rng(1).normal(0, 0.03, RATE * 4)
    tail = 0.3 * np.cos(2 * np.pi * 930 * np.arange(2400) / RATE)
    after = np.r_[before, tail]
    result = compare_recordings(before, after, **MACHINE_BANDS)
    assert result["analyzed_span_s"] == {"before": (0.0, 4.0), "after": (0.0, 4.0)}
    assert result["omitted_tail_s"] == {"before": 0.0, "after": 0.30}
    assert not result["changed"].any()
    with pytest.raises(ValueError, match="fullseye.resample"):
        compare_recordings(before, after, after_rate=12000, **MACHINE_BANDS)


def test_comparison_abstains_by_band_count_and_independent_frames():
    from examples.machine_sound_changes import MACHINE_BANDS, RATE

    edges = MACHINE_BANDS["edges_hz"]
    options = dict(rate=RATE, after_rate=RATE)
    rng = np.random.default_rng(729)
    a, b = rng.normal(0, 0.03, (2, 4 * RATE))
    missing = fs.compare_recordings(a[:3 * RATE], b[:3 * RATE], edges_hz=edges, **options)
    assert missing["status"] == "cannot_tell" and missing["required_duration_s"] == 4
    assert missing["independent_frames"] == {"before": 6, "after": 6}
    assert not missing["changed"].any() and np.isnan(missing["excess_interval_db"]).all()
    limited = fs.compare_recordings(a[:3 * RATE], b[:3 * RATE], edges_hz=edges[68:80], **options)
    assert limited["status"] == "ok" and limited["required_duration_s"] == 3
    spaced = fs.compare_recordings(a, b, edges_hz=edges, frame_stride=2, **options)
    assert spaced["status"] == "cannot_tell" and spaced["required_duration_s"] == 7.5
    no_frame = fs.compare_recordings(a[:100], b[:100], edges_hz=edges, **options)
    assert no_frame["status"] == "cannot_tell" and no_frame["frames_used_per_recording"] == 0


def test_comparison_signed_changes_and_intervals():
    from examples.machine_sound_changes import MACHINE_BANDS, RATE, TONE_BAND, TONE_HZ

    rng = np.random.default_rng(61)
    before, after = rng.normal(0, 0.03, (2, 4 * RATE))
    with_tone = after + 0.06 * np.cos(2 * np.pi * TONE_HZ * np.arange(after.size) / RATE)
    rise = fs.compare_recordings(before, with_tone, **MACHINE_BANDS)
    fall = fs.compare_recordings(with_tone, before, **MACHINE_BANDS)
    assert rise["rise"][TONE_BAND] and fall["changed"][TONE_BAND] and not fall["rise"][TONE_BAND]
    assert rise["excess_interval_db"][TONE_BAND, 0] > 0 and fall["excess_interval_db"][TONE_BAND, 1] < 0
    np.testing.assert_array_equal(rise["excess_interval_db"], -fall["excess_interval_db"][:, ::-1])
    gain = fs.compare_recordings(before, 1.35 * before, **MACHINE_BANDS)
    assert gain["common_changed"] and not gain["changed"].any()
    assert "No change found" in gain["summary"] and "not proof" in gain["summary"]
    assert gain["common_interval_db"][0] < 20 * np.log10(1.35) < gain["common_interval_db"][1]
    assert gain["common_db"] == pytest.approx(20 * np.log10(1.35), abs=1e-12)


def test_comparison_notices_slow_band_drift():
    from examples.machine_sound_changes import MACHINE_BANDS, RATE

    t = np.arange(4 * RATE) / RATE
    noise = np.random.default_rng(520).normal(0, 0.03, t.size)
    carrier = np.cos(2 * np.pi * 240 * t)
    steady = noise + 0.12 * carrier
    drifting = noise + 0.025 * 10 ** (t / 4) * carrier
    control = fs.compare_recordings(steady, steady, **MACHINE_BANDS)
    assert "notice" not in control
    for before, after in [(steady, drifting), (drifting, steady)]:
        result = fs.compare_recordings(before, after, **MACHINE_BANDS)
        assert "slowly moving hum" in result["notice"] and "6 s" in result["notice"]


def test_mcp_comparison_leads_with_pair_specific_signed_limits(tmp_path):
    from fullseye.mcp.catalog import Catalog
    from fullseye.mcp.handles import HandleStore
    from fullseye.mcp.server import call_tool

    store = HandleStore(roots=[str(tmp_path)], thumb_dir=str(tmp_path))
    catalog = Catalog.load()
    rate = 1000
    recording = np.random.default_rng(3).normal(0, 0.03, size=4 * rate)
    handle = store.put(recording, data_kind="signal", provenance=[])["handle"]
    args = dict(before=handle, after=handle, rate=rate, edges_hz=[0, 10, 20, 30])
    reply = call_tool("fullseye_compare_recordings", args, catalog, store)
    lines = reply["content"][0]["text"].splitlines()
    assert lines[0] == "No change found in the monitored bands. This is not proof of no change."
    assert lines[1] == "No common shift found."
    assert "smallest resolvable rise / fall" in lines[2]
    out = store.get(reply["structuredContent"]["value_handle"])[1]
    for idx, line in enumerate(lines[3:6]):
        band, thresholds = line.split(" | ")
        assert band == f"{args['edges_hz'][idx]}–{args['edges_hz'][idx + 1]}"
        rise, fall = thresholds.split(" / ")
        assert rise.startswith("> +") and fall.startswith("< -")
        assert float(rise[2:]) == pytest.approx(out["rise_limit_db"][idx], rel=1e-8)
        assert float(fall[2:]) == pytest.approx(out["fall_limit_db"][idx], rel=1e-8)
    short = store.put(recording[:rate], data_kind="signal", provenance=[])["handle"]
    reply = call_tool("fullseye_compare_recordings", dict(args, before=short, after=short), catalog, store)
    assert reply["content"][0]["text"].startswith("Cannot tell.")
    assert "0–10 | unavailable" in reply["content"][0]["text"]


@pytest.mark.parametrize(("seconds", "hint"), [(5, "sample counts"), (4, "Two strong bands")])
def test_comparison_warns_about_an_unreported_rate_without_changing_values(seconds, hint, recwarn):
    from examples.machine_sound_changes import MACHINE_BANDS, RATE, compare_recordings

    rng = np.random.default_rng(8)

    def recording(n, rate):
        t = np.arange(n) / rate
        return 0.25 * np.cos(2 * np.pi * 400 * t) + 0.3 * np.cos(2 * np.pi * 1000 * t) + rng.normal(0, 0.03, n)

    before = recording(4 * RATE, RATE)
    after = recording(seconds * RATE, 10000)
    with pytest.warns(UserWarning, match=hint + ".*Possible sample rate mismatch"):
        result = compare_recordings(before, after, **MACHINE_BANDS)
    declared_same_rate = compare_recordings(before, after, after_rate=RATE, **MACHINE_BANDS)
    np.testing.assert_equal(result, declared_same_rate)
    gain = compare_recordings(before, before * 1.25, **MACHINE_BANDS)
    assert not gain["changed"].any()
    assert not recwarn


@pytest.mark.parametrize(("query", "function"), [
    ("compare two calibrated machine sound recordings", "compare_recordings"),
    ("measure an air leak interval from a recording", "measure_leak"),
    ("when does a pneumatic hiss begin and end", "measure_leak"),
    ("compare a machine's recordings", "compare_recordings"),
])
def test_find_sound_worked_example(query, function, tmp_path):
    from fullseye.mcp.catalog import Catalog
    from fullseye.mcp.handles import HandleStore
    from fullseye.mcp.server import call_tool

    catalog = Catalog.load()
    store = HandleStore(roots=[str(tmp_path)], thumb_dir=str(tmp_path))
    example = call_tool("fullseye_find_ops", {"query": query, "lang": "en"}, catalog, store)
    named = call_tool("fullseye_op_cards", {"names": [function]}, catalog, store)
    worked = {"name": "machine_sound_changes", "function": function, "runner": "python",
              "path": "examples/machine_sound_changes.py"}
    assert worked in example["structuredContent"]["examples"]
    assert named["structuredContent"]["examples"] == [worked]
    assert named["structuredContent"]["missing"] == []
    if function == "compare_recordings":
        card, = named["structuredContent"]["cards"]
        assert card["mcp_tool"] == "fullseye_compare_recordings"
        assert "6 s" in card["mcp_usage"] and "100 bands" in named["content"][0]["text"]
        help_reply = call_tool("fullseye_op_help", {"name": function}, catalog, store)
        assert "8.4%" in help_reply["content"][0]["text"]


def test_a_tone_that_drifts_is_refused_beyond_the_allowed_spread():
    """The level of the tone rises by 0.6 dB. / 校正音の大きさが 0.6 dB 上がる。"""
    t = np.arange(48000 * 4) / 48000
    tone = 0.1 * np.sin(2 * np.pi * 1000 * t) * (1 + (10 ** (0.6 / 20) - 1) * t / 4)
    for allowed, valid in ((0.2, False), (1.0, True)):
        result = fs.calibrate_sound_pressure(tone, tone, 48000, 1000, 94, max_gain_spread_db=allowed)
        assert result["valid"] is valid and ("pressure_pa" in result and result["pressure_pa"] is not None) is valid


def test_an_empty_path_is_named():
    with pytest.raises(ValueError, match="path is empty"):
        fs.read_wav_channels("")
