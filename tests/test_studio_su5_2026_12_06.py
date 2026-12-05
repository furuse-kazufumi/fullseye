"""SU5 Studio lifecycle regressions / SU5 Studio の窓寿命回帰試験。"""

import os
import sys
import time

import pytest

import studio


def _app():
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _pump(app, seconds=0.2):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)


def _launch(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_NO_SHORTCUTS", "1")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "studio.ini"))
    app = _app()
    win, _model = studio.build_window()
    win.show()
    _pump(app)
    return app, win


def _close(app, win):
    win.close_guard = lambda: True
    win.close()
    _pump(app, 0.2)


def test_closing_studio_stops_editor_process_and_cleans_scratch(tmp_path, monkeypatch):
    """An accepted close stops the editor child while its output widget is alive."""
    from PySide6 import QtCore

    monkeypatch.setattr(studio.tempfile, "tempdir", str(tmp_path))
    hook_calls = []
    monkeypatch.setattr(sys, "excepthook", lambda *args: hook_calls.append(args))
    app, win = _launch(tmp_path, monkeypatch)
    proc = None
    try:
        win._act_pyedit.trigger()
        _pump(app, 0.1)
        editor = win._pyedit["editor"]()
        editor.setPlainText("import time\ntime.sleep(30)\n")
        win._pyedit["run"]()
        deadline = time.monotonic() + 2.0
        while win._pyedit_dlg._proc is None and time.monotonic() < deadline:
            _pump(app, 0.02)
        proc = win._pyedit_dlg._proc
        assert proc is not None
        assert proc.state() == QtCore.QProcess.Running

        win.close_guard = lambda: True
        win.close()
        _pump(app, 0.3)

        assert proc.state() == QtCore.QProcess.NotRunning
        assert not list(tmp_path.glob("fullseye_studio/scratch_*.py"))
        assert not hook_calls
        assert not win._pyedit_dlg.isVisible()
    finally:
        if proc is not None and proc.state() == QtCore.QProcess.Running:
            proc.kill()
            proc.waitForFinished(2000)
        if win.isVisible():
            _close(app, win)


def test_find_panel_replaces_hidden_dialog_without_growing_localization_tables(tmp_path, monkeypatch):
    """Hidden Find panels are deleted; an open one is still reused."""
    from PySide6 import QtCore, QtWidgets, QtTest

    app, win = _launch(tmp_path, monkeypatch)
    try:
        first = win._find_panel_dialog()
        _pump(app, 0.05)
        assert win._find_panel_dialog() is first
        label_count = len(win._label_en)
        tooltip_count = len(win._tt_en)
        first.close()

        for cycle in range(20):
            dialog = win._find_panel_dialog()
            _pump(app, 0.02)
            if cycle % 3 == 0:
                dialog.accept()                    # Enter/reveal path
            elif cycle % 3 == 1:
                QtTest.QTest.keyClick(dialog, QtCore.Qt.Key_Escape)
            else:
                dialog.close()                      # title-bar close path
            _pump(app, 0.02)
            QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
            app.processEvents()
            assert len(win._label_en) == label_count
            assert len(win._tt_en) == tooltip_count

        find_children = [child for child in win.findChildren(QtWidgets.QDialog)
                         if child.windowTitle() == "Find panel"]
        assert len(find_children) <= 1
        assert sum(not child.isVisible() for child in find_children) <= 1
    finally:
        _close(app, win)
