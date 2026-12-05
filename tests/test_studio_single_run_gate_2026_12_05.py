"""Regression coverage for Studio's one-worker execution gate.

Studio の全実行入口を同じ関門で守る回帰試験 / Table-driven regression tests
for the single busy gate shared by every Studio pipeline entry.
"""

import threading
import time

import numpy as np
import pytest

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


def _close(win):
    try:
        win.quiesce()
        win.close_guard = None
        win.close()
        win.deleteLater()
    finally:
        _app().processEvents()


def _window(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "studio.ini"))
    app = _app()
    model = studio.PipelineModel(np.ones((16, 16)))
    model.stages = [["gaussian", 0.37, 0.43]]
    win, built_model = studio.build_window(model=model)
    assert built_model is model
    win.show()
    app.processEvents()
    return win


def _entries(win, tmp_path):
    """Return the maintained inventory of pipeline-starting UI entry points.

    入口を増やす時はこの表にも追加する / Adding a pipeline entry requires a
    row here, so the same active-worker assertion covers the new path.
    """
    batch_input = tmp_path / "batch-input.png"
    batch_input.write_bytes(b"not-read-by-the-busy-path")
    batch_plan = studio_batch.BatchPlan([batch_input], tmp_path / "batch-output", "skip")

    # The round-trip action opens its dialog; the actual Compare button is found
    # through Qt's widget class in the callable below to keep this table declarative.
    def run_roundtrip():
        from PySide6 import QtWidgets

        win._actions["verify_exported"].trigger()
        dialog = win._roundtrip_dlg
        button = next(b for b in dialog.findChildren(QtWidgets.QPushButton)
                      if b.text() == "Compare")
        button.click()

    def run_batch_preview():
        win._show_batch_dialog()
        win._batch_dialog_fields["preview"]["first"].click()

    return (
        ("Run all button/menu", lambda: win._do_run_all_async()),
        ("Debugger F5", lambda: win._do_run_all()),
        ("Run with current settings", lambda: win._run_ui["run_current"].clicked.emit()),
        ("Step button/F6", lambda: win._do_step()),
        ("Program Apply", lambda: win._program["apply"]()),
        ("Program Run", lambda: win._program["run"](True)),
        ("Program Step", lambda: win._program["step"]()),
        ("Program Continue", lambda: win._program["continue"]()),
        ("Program Run from line", lambda: win._program["run_from"](1)),
        ("Program Run selected lines", lambda: win._program["run_selection"]()),
        ("Run once preview", lambda: win._run_op_once("gaussian", np.ones((16, 16)))),
        ("Batch worker", lambda: win._start_batch_async(batch_plan)),
        ("Batch preview", run_batch_preview),
        ("Knob auto-tune", lambda: (win._strip["toggle"].setChecked(True),
                                     win._strip["refresh"]())),
        ("Round-trip verification", run_roundtrip),
        ("Holdout validation", lambda: win._show_holdout()),
    )


@pytest.mark.parametrize("entry_name", [
    "Run all button/menu", "Debugger F5", "Run with current settings", "Step button/F6",
    "Program Apply", "Program Run", "Program Step", "Program Continue", "Program Run from line",
    "Program Run selected lines", "Run once preview", "Batch worker", "Batch preview",
    "Knob auto-tune", "Round-trip verification", "Holdout validation",
])
def test_every_studio_entry_refuses_overlap_with_active_worker(
        entry_name, tmp_path, monkeypatch):
    """Calling any listed entry during a run never creates a second pipeline call."""
    win = _window(tmp_path, monkeypatch)
    original_steps = studio.api._pipeline_steps
    lock = threading.Lock()
    entered = threading.Event()
    release = threading.Event()
    active = 0
    max_active = 0
    events = []

    def slow_steps(*args, **kwargs):
        nonlocal active, max_active
        generated = original_steps(*args, **kwargs)
        with lock:
            active += 1
            max_active = max(max_active, active)
            events.append(("enter", threading.get_ident(), active))
        entered.set()
        if not release.wait(5):
            raise RuntimeError("test worker was not released")
        try:
            yield next(generated)
        finally:
            with lock:
                events.append(("exit", threading.get_ident(), active))
                active -= 1

    monkeypatch.setattr(studio.api, "_pipeline_steps", slow_steps)
    dialogs = []
    try:
        win._start_run_async()  # lower-level helper starts only the test's worker
        _wait(entered.is_set)
        _app().processEvents()  # settle the worker-started status before invoking an entry
        assert win._run_controller.running
        before = len(events)

        entries = dict(_entries(win, tmp_path))
        entries[entry_name]()
        dialogs.extend([getattr(win, name, None) for name in ("_roundtrip_dlg", "_batch_dlg")])

        assert len(events) == before
        assert active == 1
        assert max_active == 1
        assert win._run_ui["status"].text() == (
            "A pipeline run is in progress: wait for it or press Request stop")
    finally:
        release.set()
        _wait(lambda: not win._run_controller.running)
        for dialog in dialogs:
            if dialog is not None:
                dialog.close()
        _close(win)
