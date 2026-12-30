# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""MCP cards and CSV-to-answer execution. / MCP カードと CSV から結果までの実行。"""

from html import unescape
from pathlib import Path

import numpy as np
import pytest

import fullseye as fs
import opassist
from fullseye.mcp.catalog import Catalog
from fullseye.mcp.handles import HandleError, HandleStore
from fullseye.mcp.server import dispatch
from fullseye.mcp.tables import read_csv_text

KINDS = {
    "waveform_edges": ["pairs"],
    "waveform_harmonics": ["signal"],
    "waveform_envelope_check": ["table", "pairs"],
    "scale_sensor_signal": ["pairs"],
    "align_signals": ["pairs", "pairs"],
}


@pytest.fixture(scope="module")
def catalog():
    return Catalog.load()


@pytest.fixture()
def mcp(tmp_path, catalog):
    store = HandleStore(roots=[str(tmp_path)], thumb_dir=str(tmp_path))

    def rpc(tool, **arguments):
        reply = dispatch({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                          "params": {"name": tool, "arguments": arguments}}, catalog, store)
        assert "error" not in reply, reply
        result = reply["result"]
        assert not result.get("isError"), result
        return result["structuredContent"]

    return rpc, store


def test_cards_agree_with_executed_measurements(mcp, tmp_path):
    rpc, store = mcp
    names = list(KINDS)
    cards = rpc("fullseye_op_cards", names=names, budget_tokens=10000)
    assert not cards["missing"]
    assert {card["name"] for card in cards["cards"]} == set(names)
    for card in cards["cards"]:
        name = card["name"]
        assert card["executable"] is True
        kinds = KINDS[name]
        assert card["inputs"] == kinds and card["output"] == "table"
        samples, params = opassist.sample_input(name)
        if name == "waveform_envelope_check":
            params["adc_step"] = 0.125
        if name == "waveform_edges":
            params["clip_limits"] = [-100, 100]
            spec = next(p for p in opassist.param_spec(name) if p["name"] == "clip_limits")
            assert spec["container"]["shape"] == (2,)
        assert params.keys() <= {parameter["name"] for parameter in card["parameters"]}
        handles = []
        for sample, kind in zip(samples, kinds, strict=True):
            if kind == "table":
                path = tmp_path / "references.csv"
                path.write_text(fs.table_write_csv(sample, units={col: "s" if col == "time" else "N" for col in sample},
                                                   meta=dict(source="synthetic", generated_at="2000-01-01",
                                                             coordinate_meaning="elapsed seconds")), encoding="utf-8")
                source = rpc("fullseye_load_image", path=str(path), kind="text", vision="none")
                parsed = rpc("fullseye_pipeline", handle=source["handle"], vision="none",
                             stages=[dict(op="table_read_csv")])
                handles.append(parsed["stages"][0]["value_handle"])
            else:
                handles.append(rpc("fullseye_import_json", envelope=fs.to_jsonable(sample, kind))["handle"])
        pipeline = rpc("fullseye_pipeline", handle=handles[0], vision="none",
                       stages=[dict(op=name, inputs=handles, params=params)])
        result = store.get(pipeline["stages"][0]["value_handle"])[1]
        reference = getattr(fs.ledger, name)(*samples, **params)
        assert fs.to_jsonable(result, "table") == fs.to_jsonable(reference, "table")


def test_sensor_card_reports_floating_open_wire_limit_at_default_budget(mcp):
    rpc, _ = mcp
    result = rpc("fullseye_op_cards", names=["scale_sensor_signal"])
    assert not result["missing"]
    summary = result["cards"][0]["summary"]
    assert "In-range open wires can read ok." in summary
    assert "well-conditioned calibration endpoints" in summary


@pytest.mark.parametrize(("name", "review_sentence"), [
    ("waveform_edges",
     "Noise widens intervals. Agreeing edges are averaged. Read individual results in repeatability when edges disagree. "
     "Specify known ADC saturation limits with clip_limits."),
    ("waveform_harmonics",
     "The approximate joint 95% bounds for frequency and fundamental amplitude account for residual degrees of freedom, "
     "lag-one correlation and detectable quantization. Assess sample clock error separately."),
    ("waveform_envelope_check",
     "Use matching acquisition grids for pass/fail decisions at ADC-count resolution, "
     "where separate grids can turn quantization differences into false alarms."),
    ("scale_sensor_signal",
     "When timestamp rounding approaches the sample period, convert integer device ticks "
     "to elapsed seconds before converting them to floating point."),
])
def test_acquisition_caution_in_help_and_card_in_each_language(mcp, name, review_sentence):
    rpc, _ = mcp
    help_dir = Path(__file__).resolve().parents[1] / "studio_assets" / "op_help" / "oned"
    english = rpc("fullseye_op_cards", names=[name])["cards"][0]
    assert review_sentence in english["cautions"]
    translations = set()
    for lang in ("ja", "en", "zh", "tw", "ko", "de", "hi"):
        card, = rpc("fullseye_op_cards", names=[name], lang=lang)["cards"]
        note = card["cautions"][-1]
        help_name = f"{name}.html" if lang == "ja" else f"{name}.{lang}.html"
        html = unescape((help_dir / help_name).read_text(encoding="utf-8"))
        assert note in html
        translations.add(note)
        if name == "waveform_envelope_check":
            assert any(parameter["name"] == "adc_step" for parameter in card["parameters"])
    assert len(translations) == 7


@pytest.mark.parametrize("plain", [False, True])
def test_csv_to_motor_harmonics_via_mcp(mcp, tmp_path, plain):
    rpc, store = mcp
    rate, tone = 800, 61.25
    time = np.arange(173) / rate
    phase = 2 * np.pi * time * tone
    current = -2 + 8 * np.sin(phase) + 1.4 * np.cos(3 * phase)
    text = fs.table_write_csv({"time": time, "current": current}, units={"time": "s", "current": "A"},
                              meta=dict(rate_hz=str(rate), source="synthetic motor current",
                                        generated_at="2000-01-01", coordinate_meaning="elapsed seconds"))
    cards = rpc("fullseye_op_cards", names=["table_read_csv", "waveform_harmonics"], budget_tokens=1500)["cards"]
    csv_card, harmonic_card = cards
    assert any("plain=true" in note for note in csv_card["cautions"])
    assert any("# units:,s,V" in note and "generated_at" in note for note in csv_card["cautions"])
    assert any("Uniform sampling" in note for note in harmonic_card["cautions"])
    assert next(p for p in harmonic_card["parameters"] if p["name"] == "rate")["unit"] == "Hz"
    if plain:
        text = "time,current\n" + "\n".join(f"{t},{a}" for t, a in zip(time, current, strict=True))
    path = tmp_path / "motor.csv"
    path.write_text(text, encoding="utf-8")
    csv = rpc("fullseye_load_image", path=str(path), kind="text", vision="none")
    steps = [{"op": "table_read_csv", "params": {"plain": True} if plain else {}},
             {"op": "table_field_signal", "params": {"key": "current"}},
             {"op": "waveform_harmonics", "params": {"rate": rate}}]
    pipe = rpc("fullseye_pipeline", handle=csv["handle"], stages=steps, vision="none")
    loaded = store.get(pipe["stages"][0]["value_handle"])[1]
    if plain:
        assert loaded["units"] == loaded["meta"] == {}
    else:
        assert loaded["units"]["current"] == "A" and loaded["meta"]["rate_hz"] == "800"
    value = store.get(pipe["stages"][-1]["value_handle"])[1]
    assert value["dc"] == pytest.approx(-2, abs=1e-8)
    assert value["fundamental"]["value"] == pytest.approx(tone, abs=1e-7)
    assert value["thd"] == pytest.approx(0.175, abs=1e-8)


@pytest.mark.parametrize(("name", "body", "reason"), [
    ("samples.txt", b"time,current", "requires a .csv file"),
    ("samples.csv", b"\xff\xfe", "UTF-8"),
    ("samples.csv", b"time,current\n" * 8, "byte limit"),
])
def test_csv_handle_refuses_bad_file(name, body, reason, tmp_path):
    path = tmp_path / name
    path.write_bytes(body)
    store = HandleStore(roots=[str(tmp_path)], max_bytes=48, thumb_dir=str(tmp_path))
    with pytest.raises(HandleError, match=reason):
        read_csv_text(store, str(path))
