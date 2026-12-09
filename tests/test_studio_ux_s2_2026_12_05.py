"""UX-S2 regressions for Studio batch input and empty-pipeline gates."""

import threading
import time

import numpy as np
import pytest

import imgio
import studio
import studio_batch


def _app():
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _wait(predicate, timeout=5000):
    from PySide6 import QtTest

    end = time.monotonic() + timeout / 1000.0
    while time.monotonic() < end:
        _app().processEvents()
        if predicate():
            return
        QtTest.QTest.qWait(10)
    assert predicate(), "condition was not reached before timeout"


def _window(tmp_path, monkeypatch, *, stages=()):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "studio.ini"))
    _app()
    model = studio.PipelineModel(np.ones((8, 8)))
    model.stages = [list(stage) for stage in stages]
    win, built_model = studio.build_window(model=model)
    assert built_model is model
    win.show()
    _app().processEvents()
    return win, model


def _close(win):
    win.close_guard = lambda: True
    win.quiesce()
    win.close()
    _app().processEvents()


def _save_image(path):
    imgio.save(str(path), np.zeros((2, 2), np.uint8))


def test_list_inputs_rejects_blank_folder():
    for folder in ("", "   "):
        with pytest.raises(ValueError, match="^choose an input folder first$"):
            studio_batch.list_inputs(folder)


def test_empty_input_starts_disabled_and_never_creates_cwd_results(tmp_path, monkeypatch):
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    _save_image(cwd / "in.png")
    win, _model = _window(tmp_path, monkeypatch)
    try:
        monkeypatch.chdir(cwd)
        win._show_batch_dialog()
        fields = win._batch_dialog_fields
        assert fields["folder"].text() == ""
        assert fields["output"].text() == ""
        assert fields["count"].text() == "Please choose an input folder first"
        assert not fields["execute"].isEnabled()
        fields["execute"].click()
        _app().processEvents()
        assert not (cwd / "results").exists()
    finally:
        _close(win)


def test_empty_pipeline_batch_entries_report_and_write_nothing(tmp_path, monkeypatch):
    source = tmp_path / "input"
    source.mkdir()
    _save_image(source / "in.png")
    output = tmp_path / "output"
    win, model = _window(tmp_path, monkeypatch)
    try:
        win._show_batch_dialog()
        fields = win._batch_dialog_fields
        fields["folder"].setText(str(source))
        fields["folder"].editingFinished.emit()
        fields["output"].setText(str(output))
        assert not fields["execute"].isEnabled()

        # Emit the signal directly as a regression check for the handler as well
        # as the disabled-button check above.
        fields["execute"].clicked.emit()
        fields["preview"]["first"].click()
        plan = studio_batch.BatchPlan([source / "in.png"], output, folder=source)
        assert win._start_batch_async(plan) is None
        expected = "Nothing to run yet: add an operator first"
        assert fields["execute"].isEnabled() is False
        assert fields["count"].text() == "1 image(s) to process"
        assert fields["output"].text() == str(output)
        assert win._batch_summary_label.text().startswith(expected)
        assert win.statusBar().currentMessage().startswith(expected)
        assert win._run_ui["status"].text().startswith(expected)
        assert not output.exists()
        assert model.stages == []
    finally:
        _close(win)


def test_batch_summary_has_english_source_and_japanese_ui_translation(tmp_path, monkeypatch):
    source = tmp_path / "input"
    source.mkdir()
    image = source / "in.png"
    _save_image(image)
    plan = studio_batch.BatchPlan([image], tmp_path / "output", folder=source)
    summary = plan.summary()
    assert summary
    assert not any("\u3000" <= char <= "\u9fff" for char in summary)

    started = threading.Event()
    release = threading.Event()

    def hold_batch(*_args, **_kwargs):
        started.set()
        release.wait(5)
        return studio_batch.BatchResult(1, [], False, {}, {}, {}, None)

    monkeypatch.setattr(studio_batch, "run_batch", hold_batch)
    win, _model = _window(tmp_path, monkeypatch, stages=(("gaussian", 0.5, 0.5),))
    try:
        win._apply_language("ja")
        win._show_batch_dialog()
        fields = win._batch_dialog_fields
        fields["folder"].setText(str(source))
        fields["folder"].editingFinished.emit()
        fields["output"].setText(str(tmp_path / "output"))
        fields["execute"].click()
        _wait(started.is_set)
        assert "対象 1 画像" in win._batch_summary_label.text()
    finally:
        release.set()
        _wait(lambda: not win._run_controller.running)
        _close(win)
