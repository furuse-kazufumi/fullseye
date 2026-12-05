"""R4_SU1 Studio regressions / R4_SU1 Studio の回帰試験。"""

import threading
import time

import numpy as np
import pytest

import studio


def _app():
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _wait(predicate, timeout=5.0):
    app = _app()
    deadline = time.monotonic() + timeout
    while not predicate() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()
    assert predicate()


def _close(win):
    win.quiesce()
    win.close_guard = None
    win.close()
    _app().processEvents()


def _window(tmp_path, monkeypatch, *, mode="pipeline", stages=1):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "studio.ini"))
    app = _app()
    model = studio.PipelineModel(np.ones((12, 12)))
    model.stages = [["gaussian", 0.37, 0.43] for _ in range(stages)]
    win, built = studio.build_window(model=model, start_mode=mode)
    assert built is model
    win.show()
    app.processEvents()
    return win, model


def test_python_debugger_actions_run_with_no_pipeline_stages(tmp_path, monkeypatch):
    """Python F5/F6/Reset stay active when the image pipeline has zero stages.

    段が無い Python モードでもデバッガー操作を有効に保つ。
    """
    win, model = _window(tmp_path, monkeypatch, mode="python", stages=0)
    try:
        actions = win._actions
        assert actions["dbg_run"].isEnabled()
        assert actions["dbg_step"].isEnabled()
        assert actions["dbg_reset"].isEnabled()
        edit = win._program["edit"]
        edit.setPlainText("x = 1 + 1\n")
        before = win._pymode.state.get("pymode_runs", 0)
        actions["dbg_run"].trigger()
        _wait(lambda: not win._pymode.running, timeout=10)
        assert win._pymode.state.get("pymode_runs", 0) == before + 1
        assert len(model.stages) == 0
    finally:
        _close(win)


def test_f5_worker_completion_reports_validity(tmp_path, monkeypatch):
    """The worker path leaves the same final validity sentence as synchronous Run all.

    worker 経路でも完了後の判定文を状態欄に残す。
    """
    win, _model = _window(tmp_path, monkeypatch)
    try:
        win._do_run_all()
        _wait(lambda: not win._run_controller.running, timeout=10)
        assert "Run: done / Result:" in win.statusBar().currentMessage()
    finally:
        _close(win)


def test_apply_worker_is_waited_by_program_step_and_user_worker_is_refused(tmp_path, monkeypatch):
    """Apply-owned work is awaited; a user-owned run remains fail-closed.

    Apply が始めた worker は待ち、利用者の worker には重複実行を拒否する。
    """
    win, model = _window(tmp_path, monkeypatch)
    original = studio.api._pipeline_steps
    entered = threading.Event()
    release = threading.Event()
    lock = threading.Lock()
    active = 0
    max_active = 0

    def slow_steps(*args, **kwargs):
        nonlocal active, max_active
        generated = original(*args, **kwargs)
        with lock:
            active += 1
            max_active = max(max_active, active)
        entered.set()
        release.wait(5)
        try:
            yield next(generated)
        finally:
            with lock:
                active -= 1

    monkeypatch.setattr(studio.api, "_pipeline_steps", slow_steps)
    try:
        win._program["edit"].setPlainText("gaussian (0.41, 0.43)\n")
        apply_generation = win._program["apply"]()
        assert apply_generation is not None
        _wait(entered.is_set)
        threading.Timer(0.05, release.set).start()
        win._program["step"]()
        assert max_active == 1
        assert "stop it first" not in win.statusBar().currentMessage()
        assert not win._run_controller.running

        # A normal worker is not an Apply worker and must still refuse Run.
        release.clear()
        entered.clear()
        model._cache_clear()
        win._start_run_async()
        _wait(entered.is_set)
        before = win._run_controller.generation
        win._program["run"](True)
        assert win._run_controller.generation == before
        assert "stop it first" in win.statusBar().currentMessage()
        release.set()
        _wait(lambda: not win._run_controller.running)
    finally:
        release.set()
        studio.api._pipeline_steps = original
        _close(win)


def test_compare_reentry_is_busy_and_automatic_strip_is_silent(tmp_path, monkeypatch):
    """GUI-thread evaluation blocks queued Run-all, while timer refresh is silent.

    GUI 同期評価中の再入を止め、自動更新では拒否文を上書きしない。
    """
    win, _model = _window(tmp_path, monkeypatch)
    try:
        ctl = win._run_controller
        before = ctl.generation
        ctl.sync_evaluation = True
        win._do_run_all_async()
        assert ctl.generation == before
        assert "stop it first" in win.statusBar().currentMessage()
        ctl.sync_evaluation = False

        win._strip["toggle"].setChecked(True)
        ctl.sync_evaluation = True
        before_status = win.statusBar().currentMessage()
        win._strip_timer.timeout.emit()
        assert ctl.generation == before
        assert win.statusBar().currentMessage() == before_status
    finally:
        win._run_controller.sync_evaluation = False
        _close(win)
