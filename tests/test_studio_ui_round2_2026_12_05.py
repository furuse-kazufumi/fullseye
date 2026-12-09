"""Regression tests for the second 2026-12-05 Studio UI round.

2026-12-05 Studio UI の第 2 巡目の回帰試験 / Regression tests for batch
busy-state sharing and paired raw/display saves.
"""

import time
import threading

import numpy as np
import pytest

import imgio
import studio
import studio_batch
import studio_display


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


def _close(win, dialogs):
    try:
        for dialog in dialogs:
            dialog.close()
        win.quiesce()
        win.close_guard = None
        win.close()
        win.deleteLater()
    finally:
        _app().processEvents()


def test_batch_busy_guard_covers_open_dialogs_and_direct_entry(tmp_path, monkeypatch):
    """A second batch cannot start and every open Execute stays disabled."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = _app()
    input_dir = tmp_path / "images"
    input_dir.mkdir()
    imgio.save(str(input_dir / "a.png"), np.zeros((2, 2), np.uint8))
    output_dir = tmp_path / "output"
    model = studio.PipelineModel(np.ones((2, 2)))
    model.stages = [["gaussian", 0.5, 0.5]]
    win, _model = studio.build_window(model=model)
    dialogs = []
    started = []
    release = threading.Event()

    def slow_run_batch(plan, *_args, **_kwargs):
        started.append(plan)
        release.wait(5)
        return studio_batch.BatchResult(0, [], False, {}, {}, {}, None)

    monkeypatch.setattr(studio_batch, "run_batch", slow_run_batch)

    def open_batch_dialog():
        win._show_batch_dialog()
        dialog = win._batch_dlg
        fields = win._batch_dialog_fields
        dialogs.append(dialog)
        fields["folder"].setText(str(input_dir))
        fields["folder"].editingFinished.emit()
        app.processEvents()
        fields["output"].setText(str(output_dir))
        return fields

    try:
        fields1 = open_batch_dialog()
        fields2 = open_batch_dialog()
        fields1["execute"].click()
        _wait(lambda: len(started) == 1)
        assert win._run_controller.running
        assert not fields1["execute"].isEnabled()
        assert not fields2["execute"].isEnabled()

        plan = win._batch_plan_from_dialog()
        before_generation = win._run_controller.generation
        assert win._start_batch_async(plan) is None
        assert win._run_controller.generation == before_generation
        assert win._run_ui["status"].text() == (
            "A pipeline run is in progress: wait for it or press Request stop")

        release.set()
        _wait(lambda: not win._run_controller.running)
        assert fields1["execute"].isEnabled()
        assert fields2["execute"].isEnabled()
    finally:
        release.set()
        _close(win, dialogs)


def test_both_save_failure_preserves_both_original_files(tmp_path, monkeypatch):
    """A display encoder failure cannot commit a new raw file by itself."""
    stem = tmp_path / "pair"
    old_raw = np.array([[1.0]])
    np.save(stem.with_suffix(".npy"), old_raw)
    old_display = b"OLD_DISPLAY"
    stem.with_suffix(".png").write_bytes(old_display)

    def fail_display_save(_path, _value, *_args, **_kwargs):
        raise OSError("simulated encoder failure")

    monkeypatch.setattr(studio_display.imgio, "save", fail_display_save)
    with pytest.raises(OSError, match="simulated encoder failure"):
        studio_display.save_outputs(
            np.array([[2.0]]),
            studio_display.DisplayRange("manual", 0.0, 2.0),
            stem,
            "both",
            overwrite=True,
        )

    np.testing.assert_array_equal(np.load(stem.with_suffix(".npy")), old_raw)
    assert stem.with_suffix(".png").read_bytes() == old_display
