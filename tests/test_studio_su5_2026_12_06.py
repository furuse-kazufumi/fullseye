"""SU5 Studio lifecycle regressions / SU5 Studio の窓寿命回帰試験。"""

import os
import json
import subprocess
import sys
import textwrap
import time

import pytest

import studio
from clockkit import rounds_until


def _visible(win):
    """Check visibility before or after deferred deletion. / 遅延破棄の前後で表示を確認する。"""
    from shiboken6 import isValid

    return isValid(win) and win.isVisible()


def _app():
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _pump(app, seconds=0.2):
    end = time.monotonic() + seconds
    for _ in rounds_until(end):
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


def _wait_process(app, proc, timeout=30.0):
    from PySide6 import QtCore

    # 起動を待つ: Running になるまで回す(1.2.4 の PR #393 の Linux CI では Starting のまま 0 秒で抜けて落ちた)。
    deadline = time.monotonic() + timeout
    while proc.state() != QtCore.QProcess.Running and time.monotonic() < deadline:
        _pump(app, 0.02)
    assert proc.state() == QtCore.QProcess.Running, "child process did not start in time"


def _pid_is_running(pid):
    """Check a PID without sending a signal / シグナルを送らず PID の生存を調べる。"""
    assert pid > 0
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel32.GetExitCodeProcess.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            exit_code = wintypes.DWORD()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                return False
            return exit_code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _start_example_sleep(app, win, monkeypatch, kind, script):
    """Open one Examples gallery and replace its selected path with a sleep script.

    2-D/3-D の実行経路を保ったまま、選択中の例だけを短い待機台本へ差し替える。
    """
    if kind == "2d":
        import examples2d as examples
        action = win._act_2d_examples
        attr = "_ex2d_dlg"
    else:
        import examples3d as examples
        action = win._act_3d_examples
        attr = "_ex3d_dlg"
    monkeypatch.setattr(examples, "path", lambda _name: str(script))
    action.trigger()
    dlg = getattr(win, attr)
    buttons = {button.text(): button for button in dlg.findChildren(_qt_widgets().QPushButton)}
    buttons["Run"].click()
    proc = dlg._proc
    assert proc is not None
    _wait_process(app, proc)
    return dlg, proc


def _qt_widgets():
    from PySide6 import QtWidgets
    return QtWidgets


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
        _wait_process(app, proc)

        win.close_guard = lambda: True
        assert win.close()
        assert proc.state() == QtCore.QProcess.NotRunning
        assert not list(tmp_path.glob("fullseye_studio/scratch_*.py"))
        assert not _visible(win._pyedit_dlg)
        _pump(app, 0.3)
        assert not hook_calls
    finally:
        from shiboken6 import isValid
        if proc is not None and isValid(proc) and proc.state() == QtCore.QProcess.Running:
            proc.kill()
            proc.waitForFinished(2000)
        if _visible(win):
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


@pytest.mark.parametrize("kind", ["2d", "3d"])
def test_accepted_close_stops_examples_process_and_hides_dialog(tmp_path, monkeypatch, kind):
    """Accepted Studio close stops both Examples galleries while their widgets live.

    Studio を閉じる確定経路だけが 2-D/3-D Examples の子を止め、窓を隠す。
    """
    from PySide6 import QtCore

    monkeypatch.setattr(studio.tempfile, "tempdir", str(tmp_path))
    hook_calls = []
    monkeypatch.setattr(sys, "excepthook", lambda *args: hook_calls.append(args))
    script = tmp_path / ("sleep_%s.py" % kind)
    script.write_text("import time\ntime.sleep(30)\n", encoding="utf-8")
    app, win = _launch(tmp_path, monkeypatch)
    proc = None
    try:
        dlg, proc = _start_example_sleep(app, win, monkeypatch, kind, script)
        win.close_guard = lambda: True
        assert win.close()
        assert proc.state() == QtCore.QProcess.NotRunning
        assert not _visible(dlg)
        _pump(app, 0.3)
        assert not hook_calls
    finally:
        from shiboken6 import isValid
        if proc is not None and isValid(proc) and proc.state() == QtCore.QProcess.Running:
            proc.kill(); proc.waitForFinished(2000)
        if _visible(win):
            _close(app, win)


def test_close_guard_false_keeps_editor_process_running(tmp_path, monkeypatch):
    """A vetoed close leaves the Editor child untouched.

    close_guard が閉じる操作を拒否した時、Editor の台本は走り続ける。
    """
    from PySide6 import QtCore

    monkeypatch.setattr(studio.tempfile, "tempdir", str(tmp_path))
    app, win = _launch(tmp_path, monkeypatch)
    proc = None
    try:
        win._act_pyedit.trigger(); _pump(app, 0.05)
        win._pyedit["editor"]().setPlainText("import time\ntime.sleep(30)\n")
        win._pyedit["run"](); proc = win._pyedit_dlg._proc
        _wait_process(app, proc)
        win.close_guard = lambda: False
        win.close(); _pump(app, 0.1)
        assert proc.state() == QtCore.QProcess.Running
        assert win.isVisible()
    finally:
        if proc is not None and proc.state() == QtCore.QProcess.Running:
            win.close_guard = lambda: True
            win.close(); _pump(app, 0.2)
        if _visible(win):
            _close(app, win)


def test_quiesce_false_keeps_editor_process_running_and_window_open(tmp_path, monkeypatch):
    """A failed run-worker quiesce vetoes close without stopping child code.

    _quiesce_runs が False の時は Studio も Editor の台本も止めない。
    """
    from PySide6 import QtCore

    monkeypatch.setattr(studio.tempfile, "tempdir", str(tmp_path))
    app, win = _launch(tmp_path, monkeypatch)
    proc = None
    try:
        win._act_pyedit.trigger(); _pump(app, 0.05)
        win._pyedit["editor"]().setPlainText("import time\ntime.sleep(30)\n")
        win._pyedit["run"](); proc = win._pyedit_dlg._proc
        _wait_process(app, proc)
        original = win.quiesce
        win.quiesce = lambda: False
        win.close_guard = lambda: True
        win.close(); _pump(app, 0.1)
        assert proc.state() == QtCore.QProcess.Running
        assert win.isVisible()
        win.quiesce = original
    finally:
        if proc is not None and proc.state() == QtCore.QProcess.Running:
            win.close_guard = lambda: True
            win.close(); _pump(app, 0.2)
        if _visible(win):
            _close(app, win)


def test_closing_only_examples_dialog_keeps_example_process_running(tmp_path, monkeypatch):
    """Closing an Examples child window does not stop its running example.

    Examples 窓だけを閉じても、その例の子プロセスは Studio が閉じるまで走る。
    """
    from PySide6 import QtCore

    monkeypatch.setattr(studio.tempfile, "tempdir", str(tmp_path))
    script = tmp_path / "sleep_examples.py"
    script.write_text("import time\ntime.sleep(30)\n", encoding="utf-8")
    app, win = _launch(tmp_path, monkeypatch)
    proc = None
    try:
        dlg, proc = _start_example_sleep(app, win, monkeypatch, "2d", script)
        dlg.close(); _pump(app, 0.1)
        assert proc.state() == QtCore.QProcess.Running
    finally:
        if proc is not None and proc.state() == QtCore.QProcess.Running:
            win.close_guard = lambda: True
            win.close(); _pump(app, 0.2)
        if _visible(win):
            _close(app, win)


def test_mid_run_quiesce_keeps_editor_process_running(tmp_path, monkeypatch):
    """Run-worker quiesce alone does not stop an Editor child.

    Studio の途中の quiesce は worker だけを静止し、Editor は閉じるまで残す。
    """
    from PySide6 import QtCore

    monkeypatch.setattr(studio.tempfile, "tempdir", str(tmp_path))
    app, win = _launch(tmp_path, monkeypatch)
    proc = None
    try:
        win._act_pyedit.trigger(); _pump(app, 0.05)
        win._pyedit["editor"]().setPlainText("import time\ntime.sleep(30)\n")
        win._pyedit["run"](); proc = win._pyedit_dlg._proc
        _wait_process(app, proc)
        assert win.quiesce() is True
        _pump(app, 0.1)
        assert proc.state() == QtCore.QProcess.Running
    finally:
        if proc is not None and proc.state() == QtCore.QProcess.Running:
            win.close_guard = lambda: True
            win.close(); _pump(app, 0.2)
        if _visible(win):
            _close(app, win)


def test_editor_stop_reports_stopped_without_closing_studio(tmp_path, monkeypatch):
    """Editor Stop reports stopped and leaves Studio open.

    Editor の Stop は stopped を表示し、Studio 自体は表示したままにする。
    """
    monkeypatch.setattr(studio.tempfile, "tempdir", str(tmp_path))
    app, win = _launch(tmp_path, monkeypatch)
    try:
        win._act_pyedit.trigger(); _pump(app, 0.05)
        win._pyedit["editor"]().setPlainText("import time\ntime.sleep(30)\n")
        win._pyedit["run"](); proc = win._pyedit_dlg._proc
        _wait_process(app, proc)
        win._pyedit["stop"]()
        deadline = time.monotonic() + 3
        while win._pyedit_dlg._proc is not None and time.monotonic() < deadline:
            _pump(app, 0.02)
        assert win._pyedit_dlg._proc is None
        assert win._pyedit["status"].text() == "stopped"
        assert win.isVisible()
    finally:
        if _visible(win):
            _close(app, win)


def test_close_without_child_dialogs_logs_nothing(tmp_path, monkeypatch):
    """Closing a fresh Studio does not invoke child-process failure logging.

    Editor/Examples を一度も開かずに閉じても、子プロセス停止のログは出さない。
    """
    app, win = _launch(tmp_path, monkeypatch)
    soft_failures = []
    monkeypatch.setattr(studio, "_log_soft_failure", lambda *args: soft_failures.append(args))
    try:
        win.close_guard = lambda: True
        win.close(); _pump(app, 0.1)
        assert soft_failures == []
    finally:
        if _visible(win):
            _close(app, win)


def test_real_child_exit_flow_cleans_scratch_without_hook_or_child_pid(tmp_path, monkeypatch):
    """A child Python process can close Studio through app.exec without residue.

    子 Python の build_window→show→QTimer close→app.exec 経路でも、scratch・hook・子 PID を残さない。
    """
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_NO_SHORTCUTS", "1")
    monkeypatch.setenv("PYTHONPATH", os.getcwd())
    marker = tmp_path / "exit.json"
    child = textwrap.dedent(
        """
        import glob, json, os, sys
        from pathlib import Path
        from PySide6 import QtCore, QtWidgets
        import studio

        marker = Path(%r)
        hooks = []
        sys.excepthook = lambda *args: hooks.append(args)
        app = QtWidgets.QApplication([])
        win, _ = studio.build_window()
        win.show()
        app.processEvents()
        win._act_pyedit.trigger()
        win._pyedit["editor"]().setPlainText("import time\\ntime.sleep(30)\\n")
        win._pyedit["run"]()

        def close_later():
            proc = win._pyedit_dlg._proc
            pid = int(proc.processId()) if proc is not None else 0
            if pid <= 0:
                QtCore.QTimer.singleShot(25, close_later)
                return
            marker.with_name("child_pid").write_text(str(pid), encoding="utf-8")
            win.close_guard = lambda: True
            win.close()

        QtCore.QTimer.singleShot(0, close_later)
        rc = app.exec()
        scratch = glob.glob(str(Path(os.environ["TEMP"]) / "fullseye_studio" / "scratch_*.py"))
        marker.write_text(json.dumps({"rc": rc, "hooks": len(hooks), "scratch": scratch}), encoding="utf-8")
        """ % str(marker)
    )
    env = os.environ.copy()
    env.update({name: str(tmp_path) for name in
                ("TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA")})
    env["FULLSEYE_STUDIO_SETTINGS"] = str(tmp_path / "studio.ini")
    result = subprocess.run([sys.executable, "-c", child], cwd=os.getcwd(), env=env,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    data = json.loads(marker.read_text(encoding="utf-8"))
    pid = int((tmp_path / "child_pid").read_text(encoding="utf-8"))
    assert data == {"rc": 0, "hooks": 0, "scratch": []}
    assert pid > 0
    if _pid_is_running(pid):
        pytest.fail("Editor child PID is still alive: %s" % pid)
