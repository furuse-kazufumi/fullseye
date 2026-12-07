"""UX-S6 regression tests for fail-closed Program parsing and its Studio feedback."""

import os

import pytest

import studio


NAMES = {"gaussian", "invert"}


@pytest.mark.parametrize(
    ("program", "expected"),
    [
        ("gaussian (0.2, 0.3, 0.4)", "at most 2"),
        ("gaussian (0,2, 0,3)", "."),
        ("gaussian (0.2, 0.3", "missing ')'"),
        ("gaussian (abc, 0.5)", "argument a"),
    ],
)
def test_program_parser_rejects_ambiguous_or_malformed_arguments(program, expected, monkeypatch):
    monkeypatch.setitem(studio._UI_LANG, "code", "en")
    stages, errors = studio.parse_hdev_program(program, NAMES)

    assert stages == []
    assert len(errors) == 1
    assert expected in errors[0]


def test_program_parser_keeps_nonconstant_if_block_like_1_2_5(monkeypatch):
    """1.2.5 compatibility: a non-constant condition keeps its block (measured on 1.2.5)."""
    monkeypatch.setitem(studio._UI_LANG, "code", "en")
    for condition in ("threshold > 3", "use_blur"):
        stages, errors = studio.parse_hdev_program(
            "if %s\ngaussian (0.2, 0.3)\nendif" % condition, NAMES)
        assert [stage[0] for stage in stages] == ["gaussian"]
        assert errors == []

    for condition in ("1", "2 > 1"):
        stages, errors = studio.parse_hdev_program(
            "if %s\ngaussian (0.2, 0.3)\nendif" % condition, NAMES)
        assert [stage[0] for stage in stages] == ["gaussian"]
        assert errors == []


def test_program_error_strings_are_localised_in_japanese_ui():
    old_language = studio._UI_LANG["code"]
    studio._UI_LANG["code"] = "ja"
    try:
        cases = (
            ("gausian (0.2, 0.3)", "不明な op"),
            ("gaussian (abc, 0.5)", "引数 a"),
        )
        for program, japanese_text in cases:
            _stages, errors = studio.parse_hdev_program(program, NAMES)
            assert errors and japanese_text in errors[0]
            assert not any(source in errors[0] for source in (
                "unknown op", "argument a is not a number", "constant condition"))
    finally:
        studio._UI_LANG["code"] = old_language


def test_offscreen_program_status_shows_the_localised_error(monkeypatch, tmp_path):
    pytest.importorskip("PySide6")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    settings = tmp_path / "studio.ini"
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(settings))
    for name in ("USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA"):
        value = tmp_path / name.lower()
        value.mkdir()
        monkeypatch.setenv(name, str(value))
    assert os.environ["FULLSEYE_STUDIO_SETTINGS"] == str(settings)
    assert all(os.environ[name] == str(tmp_path / name.lower())
               for name in ("USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA"))
    from PySide6 import QtWidgets

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    monkeypatch.setattr(studio, "ERROR_HOOK", lambda *args: None)
    win, _model = studio.build_window(studio.PipelineModel(studio.demo_image(32)))
    win.show()
    old_language = studio._UI_LANG["code"]
    try:
        win._apply_language("ja")
        win._program["edit"].setPlainText("gaussian (0.2, 0.3\n")
        win._program["apply"]()
        status = win._program["status"]().text()
        assert "Showing the previous result" not in status
        assert "missing" not in status
        assert "ありません" in status
    finally:
        win._apply_language(old_language)
        win.close_guard = lambda: True
        win.quiesce()
        win.close()
        app.processEvents()
