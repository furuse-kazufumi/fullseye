# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""台帳フォームの引数の読み取り / Parsing typed ledger forms."""

import numpy as np
import pytest

import studio
from test_mcp_ledger_params import _spec
from test_studio_ledger_runner import _app


@pytest.mark.parametrize(("op", "name", "text"), [
    ("lens_catalog", "maker", "Fujinon"),
    ("sensor_catalog", "maker", "Sony"),
    ("glass_catalog", "name", "N-BK7"),
    ("overlay_mask", "style", "hatch"),
])
def test_studio_preserves_optional_text(op, name, text):
    assert studio.parse_ledger_param(_spec(op, name), text) == text


def test_studio_preserves_integer_hop_when_the_default_is_none():
    from acoustics import stft

    hop = studio.parse_ledger_param(_spec("stft", "hop"), "128")
    assert type(hop) is int and hop == 128
    signal = np.sin(np.arange(4096) * 0.1)
    np.testing.assert_array_equal(stft(signal, 8000.0, hop=hop)["spectra"],
                                  stft(signal, 8000.0, hop=128)["spectra"])


def test_studio_still_validates_numeric_fields_with_declared_types():
    real = _spec("bessel", "order")
    assert studio.parse_ledger_param(real, "0.5") == 0.5
    with pytest.raises(ValueError, match="expected number"):
        studio.parse_ledger_param(real, "abc")
    with pytest.raises(ValueError, match="expected int"):
        studio.parse_ledger_param(_spec("stft", "win"), "1.5")
    with pytest.raises(ValueError, match="expected number"):
        studio.parse_ledger_param(_spec("psd_welch", "segment_s"), "abc")


def test_studio_reads_structured_ledger_parameters():
    assert studio.parse_ledger_param(_spec("metrics_table", "order"), "psnr, ssim") == ["psnr", "ssim"]
    formats = _spec("read_symbols_zxing", "formats")
    assert studio.parse_ledger_param(formats, "QRCode") == "QRCode"
    assert studio.parse_ledger_param(formats, "QRCode, EAN13") == ["QRCode", "EAN13"]
    material = _spec("scene_plane", "material")
    assert studio.parse_ledger_param(material, '{"kind": "lambert", "albedo": 0.6}') == {
        "kind": "lambert", "albedo": 0.6,
    }
    with pytest.raises(ValueError, match="expected mapping"):
        studio.parse_ledger_param(material, "12")


@pytest.mark.parametrize(("op", "name", "text", "expected"), [
    ("noncoaxial_system", "stop", "3", 3),
    ("noncoaxial_system", "stop", "M1", "M1"),
    ("ball_params", "cd", "0.25", 0.25),
    ("ball_params", "cd", "sphere", "sphere"),
    ("load_asset", "paint", "0.74, 0.09, 0.11", (0.74, 0.09, 0.11)),
    ("load_asset", "paint", "red", "red"),
])
def test_studio_preserves_both_forms_of_mixed_parameters(op, name, text, expected):
    actual = studio.parse_ledger_param(_spec(op, name), text)
    assert type(actual) is type(expected) and actual == expected


def test_studio_runs_and_emits_the_named_ledger_calls(monkeypatch):
    import fullseye as fs

    qt, app = _app()
    monkeypatch.setattr(qt.QDialog, "show", lambda self: None)
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    try:
        dlg = win._open_ledger_runner("glass_catalog")
        dlg._state["widgets"]["name"].setText("N-BK7")
        result = dlg._run()
        assert result is not None, dlg._state["error"]
        assert result["name"] == "N-BK7" and result["nd"] == pytest.approx(1.5168)
        ns = {"fs": fs}
        exec(dlg._code.toPlainText(), ns)
        assert ns["result"] == result == fs.ledger.glass_catalog("N-BK7")

        assert dlg._select("load_asset")
        assert dlg._state["widgets"]["name"].text() == "sedan"
        result = dlg._run()
        assert result is not None, dlg._state["error"]
        exec(dlg._code.toPlainText(), ns)
        expected = fs.ledger.load_asset("sedan")
        assert result["name"] == "sedan"
        np.testing.assert_allclose(np.ptp(result["V"], axis=0), [4.5, 1.8, 1.45])
        assert result["V"][:, 2].min() == 0
        np.testing.assert_array_equal(result["V"], expected["V"])
        np.testing.assert_array_equal(ns["result"]["V"], expected["V"])
    finally:
        win.close()


def test_studio_builds_and_uses_the_ledger_widgets_without_showing_them(monkeypatch):
    qt, app = _app()
    monkeypatch.setattr(qt.QDialog, "show", lambda self: None)
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(48)))
    try:
        dlg = win._open_ledger_runner("lens_catalog")
        maker = dlg._state["widgets"]["maker"]
        assert isinstance(maker, qt.QLineEdit) and not dlg.isVisible()
        maker.setText("Fujinon")
        result = dlg._run()
        assert result and all(key.startswith("Fujinon ") for key in result), dlg._state["error"]

        assert dlg._select("stft")
        hop = dlg._state["widgets"]["hop"]
        assert isinstance(hop, qt.QLineEdit)
        dlg._state["widgets"]["rate"].setText("8000")
        hop.setText("128")
        result = dlg._run()
        assert result and result["hop"] == 128, dlg._state["error"]
    finally:
        win.close()
