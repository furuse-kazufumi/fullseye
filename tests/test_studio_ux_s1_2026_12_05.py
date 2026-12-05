"""UX-S1 regressions for Studio's insertion and execution feedback."""

import time

import numpy as np
import pytest

import studio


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


def _window(tmp_path, monkeypatch, *, mode="pipeline", stages=()):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "studio.ini"))
    _app()
    model = studio.PipelineModel(np.ones((16, 16)))
    model.stages = [list(stage) for stage in stages]
    win, built_model = studio.build_window(model=model, start_mode=mode)
    assert built_model is model
    win.show()
    _app().processEvents()
    return win, model


def _close(win):
    win.close_guard = lambda: True
    win.quiesce()
    win.close()
    _app().processEvents()


def _select_gaussian(win):
    assert win._select_op_in_list("gaussian")
    item = win._op_list.currentItem()
    assert item is not None
    return item


def test_python_mode_insert_writes_executable_assignment(tmp_path, monkeypatch):
    win, model = _window(tmp_path, monkeypatch, mode="auto")
    try:
        assert win._pymode.active
        _select_gaussian(win)
        win._op_buttons["insert"].click()
        text = win._program["edit"].toPlainText()
        assert "img = gaussian(img, 0.5)" in text
        assert model.stages == []
        assert "Python mode: write the op as a statement" in win._op_param.text()
        assert "Python mode: write the op as a statement" in win.statusBar().currentMessage()
    finally:
        _close(win)


def test_first_pipeline_insert_reveals_panel_and_next_values(tmp_path, monkeypatch):
    win, model = _window(tmp_path, monkeypatch, mode="pipeline")
    try:
        dock = win._docks["pipeline"]
        dock.hide()
        _select_gaussian(win)
        win._op_buttons["insert"].click()
        assert len(model.stages) == 1
        assert dock.isVisible()
        assert not win._op_hint.isHidden()
        assert "Next stage values: a=0.5, b=0.5" in win._op_hint.text()
        assert "Stage added." in win.statusBar().currentMessage()
    finally:
        _close(win)


def test_every_pipeline_completion_reports_the_result(tmp_path, monkeypatch):
    win, _model = _window(tmp_path, monkeypatch, mode="pipeline",
                           stages=(("gaussian", 0.5, 0.5),))
    try:
        win._do_run_all_async()
        _wait(lambda: not win._run_controller.running)
        assert win.statusBar().currentMessage().startswith("Run: done / Result:")
    finally:
        _close(win)


def test_step_on_empty_pipeline_explains_how_to_start(tmp_path, monkeypatch):
    win, _model = _window(tmp_path, monkeypatch, mode="pipeline")
    try:
        win._do_step()
        assert win.statusBar().currentMessage().startswith("Nothing to run yet: add an operator first")
    finally:
        _close(win)


def test_busy_pipeline_entry_points_name_request_stop(tmp_path, monkeypatch):
    win, _model = _window(tmp_path, monkeypatch, mode="pipeline",
                           stages=(("gaussian", 0.5, 0.5),))
    try:
        win._run_controller.threads[1] = (object(), object())
        assert not win._run_gate()
        assert win._run_ui["status"].text() == (
            "A pipeline run is in progress: wait for it or press Request stop")
        assert "Ctrl+F2" not in win.statusBar().currentMessage()
    finally:
        win._run_controller.threads.clear()
        _close(win)
