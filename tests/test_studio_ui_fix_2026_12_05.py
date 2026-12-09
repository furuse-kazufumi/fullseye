"""Regression tests for the 2026-12-05 Studio UI fixes.

2026-12-05 Studio UI の再現試験 / Reproduction tests for the busy guard and
language-switch tree-state regression.
"""

import os
import threading
import time

import numpy as np
import pytest

import studio


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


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


def _window(tmp_path, monkeypatch, stages=1):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "studio.ini"))
    app = _app()
    model = studio.PipelineModel(np.ones((16, 16)))
    model.stages = [["gaussian", 0.37, 0.43] for _ in range(stages)]
    win, built_model = studio.build_window(model=model)
    assert built_model is model
    win.show()
    app.processEvents()
    return win


def test_repro_1_busy_guard_keeps_step_out_of_the_running_worker(tmp_path, monkeypatch):
    """The offscreen repro never overlaps a synchronous Step with the worker."""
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
    try:
        win._start_run_async()
        _wait(entered.is_set)
        assert win._run_controller.running
        assert not win._buttons["step"].isEnabled()
        assert not win._actions["step"].isEnabled()
        assert not win._actions["dbg_step"].isEnabled()

        before = len(events)
        win._do_step()  # keyboard/debugger path, even if called directly
        assert events[before:] == []
        assert max_active == 1
        assert win._run_ui["status"].text() == (
            "A pipeline run is in progress: wait for it or press Request stop")

        release.set()
        _wait(lambda: not win._run_controller.running)
        assert max_active == 1
        assert win._buttons["step"].isEnabled()
        assert win._actions["step"].isEnabled()
        assert win._actions["dbg_step"].isEnabled()
    finally:
        release.set()
        studio.api._pipeline_steps = original_steps
        _close(win)


def test_repro_2_language_switch_preserves_project_tree_state(tmp_path, monkeypatch):
    """Language changes update labels in place and preserve path-based tree state."""
    win = _window(tmp_path, monkeypatch, stages=0)
    root = tmp_path / "project"
    (root / "images").mkdir(parents=True)
    (root / "images" / "sample.png").write_bytes(b"placeholder")
    (root / "pipelines").mkdir()
    (root / "pipelines" / "pipe.json").write_text("{}", encoding="utf-8")

    try:
        from PySide6 import QtCore

        project = win._project
        assert project["open_dir"](str(root))
        _app().processEvents()
        tree = project["tree"]
        folder_index = tree.model().index(0, 0)
        tree.expand(folder_index)
        _app().processEvents()
        file_index = tree.model().index(0, 0, folder_index)
        tree.setCurrentIndex(file_index)
        _app().processEvents()

        before_selected = project["selected"]()
        before_current_path = tree.currentIndex().data(QtCore.Qt.UserRole)
        before_expanded = tree.isExpanded(folder_index)
        before_item = tree.model().itemFromIndex(tree.currentIndex())

        win._apply_language("ja")
        _app().processEvents()

        after_index = tree.currentIndex()
        after_item = tree.model().itemFromIndex(after_index)
        assert project["selected"]() == before_selected
        assert after_index.isValid()
        assert after_index.data(QtCore.Qt.UserRole) == before_current_path
        assert tree.isExpanded(folder_index) == before_expanded
        assert after_item is before_item
        assert tree.model().item(0).text() == "images — 画像"
    finally:
        _close(win)
