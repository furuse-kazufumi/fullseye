"""RC2 report-copy and CSV quoting checks (レポート用コピーと CSV quoting の回帰試験)."""

import csv
import io
import os

import numpy as np
import pytest

import studio


class _ReportModel:
    """Small headless model used to exercise failure-safe report rendering."""

    def __init__(self):
        self.image = np.array([[0.0, np.nan], [np.inf, -0.0]], dtype=np.float32)
        self.stages = [["日本,<&", np.nan, -np.inf]]

    def step_states(self):
        return [{"state": {"kind": "image", "shape": (2, 2)},
                 "status": "ready", "bypass": False}]

    def cached_times(self):
        return [1.25]

    def output(self):
        return self.image


def test_feature_table_csv_quotes_special_cells_and_preserves_simple_shape():
    text = studio.feature_table_csv(["name", "value"], [["a,b\"c\nx", 1.25]])
    assert list(csv.reader(io.StringIO(text))) == [["name", "value"], ["a,b\"c\nx", "1.25"]]
    assert studio.feature_table_csv(["#", "area"], [[1.0, 2.5]]) == "#,area\n1,2.5"


def test_report_snapshot_is_qt_free_and_redacts_path_and_user_name():
    model = _ReportModel()
    snapshot = studio.report_snapshot(
        model, problems=[{"stage": 1, "severity": "warning", "message": "bad <value>"}],
        display_range={"mode": "fixed", "lo": -1.0, "hi": 1.0},
        input_path=r"C:\Users\alice\images\日本,raw.png", version="1.2.9",
        timestamp="2026-12-08T01:02:03+00:00")
    html = studio.report_html(snapshot)
    plain = studio._report_plain_text(snapshot)
    assert snapshot["input_basename"] == "日本,raw.png"
    assert "alice" not in html and "C:\\Users" not in html
    assert "alice" not in plain and "C:\\Users" not in plain
    assert "日本,raw.png" in html and "日本,raw.png" in plain
    assert "display_range" in html and "fixed" in plain
    assert "日本,&lt;&amp;" in html
    assert "nan" in plain and "-inf" in plain
    assert "Problems" in plain and "bad &lt;value&gt;" in html


def test_report_redacts_every_text_field_but_keeps_basenames(monkeypatch, tmp_path):
    profile = str(tmp_path / "profile-secret")
    home = str(tmp_path / "home-secret")
    monkeypatch.setenv("USERPROFILE", profile)
    monkeypatch.setenv("HOME", home)
    monkeypatch.setenv("USERNAME", "RC2bSecretUser")
    monkeypatch.setenv("USER", "RC2bSecretUser")

    win_path = r"C:\Users\RC2bSecretUser\private\win.png"
    posix_path = "/home/RC2bSecretUser/private/posix.png"
    unc_path = r"\\server\share\RC2bSecretUser\unc.png"
    model = _ReportModel()
    model.stages = [[win_path, profile, -np.inf]]
    states = [{"state": {"kind": "error", "message": "cannot read %s" % posix_path},
               "status": "error", "bypass": False}]
    snapshot = studio.report_snapshot(
        model, states=states,
        problems=[{"severity": "error", "message": "cannot read %s" % unc_path},
                  RuntimeError("failed for %s" % home)],
        display_range={"mode": "fixed", "note": "owner RC2bSecretUser; C: is ordinary text"},
        input_path=home + r"\raw.png", version="RC2bSecretUser 1.2.9",
        timestamp="2026-12-08T01:02:03+00:00")
    html = studio.report_html(snapshot)
    plain = studio._report_plain_text(snapshot)
    combined = repr(snapshot) + html + plain

    for secret in ("RC2bSecretUser", profile, home, "C:\\Users", "/home/", "/Users/",
                   "\\\\server\\share"):
        assert secret not in combined
    for basename in ("win.png", "posix.png", "unc.png", "raw.png"):
        assert basename in combined
    assert "C: is ordinary text" in combined
    assert model.stages[0][0] == win_path
    assert states[0]["state"]["message"] == "cannot read %s" % posix_path


def test_report_mime_data_contains_explicit_png_html_and_tsv():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    del app
    snapshot = studio.report_snapshot(
        _ReportModel(), problems=[], timestamp="2026-12-08T01:02:03+00:00")
    mime = studio.report_mime_data(snapshot)
    assert {"image/png", "text/html", "text/plain"}.issubset(set(mime.formats()))
    assert bytes(mime.data("image/png")).startswith(b"\x89PNG\r\n\x1a\n")
    assert "pipeline-stages" in bytes(mime.data("text/html")).decode("utf-8")
    assert "stage\tname" in bytes(mime.data("text/plain")).decode("utf-8")


def test_window_registers_report_shortcut_and_table_context_actions():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    model = studio.PipelineModel(studio.demo_image(24))
    model.add_stage("invert")
    win, _ = studio.build_window(model)
    action = win._actions["copy_report"]
    assert action.shortcut().toString() == "Ctrl+Shift+C"
    assert "Copy for report" in action.text()
    win._stage_list.setCurrentRow(0)
    assert any("Copy table" in label for label, _ in win._ctx["pipeline"]())
    assert any("Copy table" in label for label, _ in win._ctx["problems"]())
    action.trigger()
    app.processEvents()
    clipboard = QtWidgets.QApplication.clipboard()
    assert "text/html" in clipboard.mimeData().formats()
    # The offscreen Windows clipboard backend retains QMimeData until cleared.
    # / offscreen の Windows clipboard は終了時まで QMimeData を保持する。
    clipboard.clear()
