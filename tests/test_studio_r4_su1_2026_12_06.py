"""R4_SU1 Studio regressions / R4_SU1 Studio の回帰試験。"""

import threading
import time

import numpy as np
import pytest

import studio
from clockkit import limit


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
        assert "A pipeline run is in progress" not in win.statusBar().currentMessage()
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
        assert "A pipeline run is in progress" in win.statusBar().currentMessage()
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
        win._strip_timer.stop()                                       # Avoid a queued/manual race / 手動 emit と競合させない
        win._strip_timer.timeout.emit()
        assert ctl.generation == before
        assert win.statusBar().currentMessage() == before_status
    finally:
        win._run_controller.sync_evaluation = False
        _close(win)


def test_run_snapshot_keeps_only_last_cached_value(tmp_path, monkeypatch):
    """A partial cached prefix is represented by one value and an index.

    部分キャッシュのスナップショットは末尾の配列だけを保持し、中間配列を複製しない。
    """
    model = studio.PipelineModel(np.ones((256, 256)))
    model.stages = [["gaussian", 0.37, 0.43] for _ in range(6)]
    model.result_upto(4)
    snap = studio._run_snapshot(model, 1)
    assert snap["cached_prefix_len"] == 5
    assert len(snap["cached_prefix"]) == 1
    assert isinstance(snap["cached_prefix"][0], np.ndarray)


def test_run_snapshots_release_arrays_after_repeated_runs(tmp_path, monkeypatch):
    """Repeated partial-cache runs do not accumulate input or prefix arrays.

    部分キャッシュで何度実行しても、完了後の run_snapshots が画像配列を蓄積しない。
    """
    win, model = _window(tmp_path, monkeypatch, stages=6)
    try:
        model.result_upto(4)
        retained = []
        for i in range(8):
            model.set_knobs(5, b=0.2 + i * 0.01)
            generation = win._start_run_async()
            assert generation is not None
            _wait(lambda: not win._run_controller.running, timeout=15)
            arrays = [value for snap in win._run_snapshots.values()
                      for value in (snap.get("image"), *snap.get("cached_prefix", ()))
                      if isinstance(value, np.ndarray)]
            retained.append(sum(int(value.nbytes) for value in arrays))
        assert len(retained) == 8
        assert retained == [0] * 8
        assert len(win._run_snapshots) <= 1
    finally:
        _close(win)


def test_quiescing_stage_failure_is_recorded_without_error_hook(tmp_path, monkeypatch):
    """A stage failure delivered during quiesce is non-modal but remains in errors.

    quiesce 中の段失敗は上限内で戻り、state のエラーだけを更新する。
    """
    win, _model = _window(tmp_path, monkeypatch)
    entered = threading.Event()
    release = threading.Event()
    hook_calls = []

    def fail_pipeline(*_args, **_kwargs):
        entered.set()
        release.wait(5)
        raise RuntimeError("stage exploded")

    monkeypatch.setattr(studio.api, "run_pipeline", fail_pipeline)
    monkeypatch.setattr(studio, "ERROR_HOOK", lambda *args: hook_calls.append(args))
    try:
        assert win._start_run_async() is not None
        _wait(entered.is_set)
        release.set()
        started = time.monotonic()
        assert win.quiesce(20_000) is True                    # 終われば戻る。上限は混んだ機械でも届かない長さに
        elapsed = time.monotonic() - started
        _app().processEvents()
        assert elapsed < limit(2.0, most=20.0)
        assert any("stage exploded" in str(text) for _title, text in win._state["errors"])
        assert hook_calls == []
    finally:
        _close(win)


def test_normal_stage_failure_calls_error_hook_once(tmp_path, monkeypatch):
    """The same failure outside quiesce still follows the normal error hook path.

    通常実行中の段失敗は従来どおり ERROR_HOOK を一度だけ呼ぶ。
    """
    win, _model = _window(tmp_path, monkeypatch)
    hook_calls = []

    def fail_pipeline(*_args, **_kwargs):
        raise RuntimeError("normal stage failure")

    monkeypatch.setattr(studio.api, "run_pipeline", fail_pipeline)
    monkeypatch.setattr(studio, "ERROR_HOOK", lambda *args: hook_calls.append(args))
    try:
        assert win._start_run_async() is not None
        _wait(lambda: not win._run_controller.running, timeout=10)
        _app().processEvents()
        assert len(hook_calls) == 1
        assert any("normal stage failure" in str(text) for _title, text in win._state["errors"])
    finally:
        _close(win)


def test_failed_next_run_keeps_displayed_generation_attribution(tmp_path, monkeypatch):
    """A failed newest run keeps metadata for the older displayed result.

    最新世代が失敗しても、画面に残る旧世代の設定帰属と結果表示導線を保つ。
    """
    win, model = _window(tmp_path, monkeypatch)

    def fail_pipeline(*_args, **_kwargs):
        raise RuntimeError("next run failed")

    try:
        assert win._start_run_async() is not None
        _wait(lambda: not win._run_controller.running, timeout=10)
        assert model.displayed_generation == 1

        model.set_knobs(0, a=0.41)
        monkeypatch.setattr(studio.api, "run_pipeline", fail_pipeline)
        assert win._start_run_async() == 2
        _wait(lambda: not win._run_controller.running, timeout=10)
        _app().processEvents()

        assert model.displayed_generation == 1
        assert 1 in win._run_snapshots
        assert win._run_ui["attribution"].text() == (
            "Current settings: changed / displayed result: generation 1")

        # A later edit must still find the old completed result and restore its
        # banner/show path; this is the metadata the failed run must not erase.
        model.set_knobs(0, a=0.42)
        assert win._run_ui["banner"].isVisible()
        assert win._run_ui["show_result"].isVisible()
    finally:
        _close(win)


def test_f5_while_run_is_active_reports_busy_gate_not_empty_pipeline(tmp_path, monkeypatch):
    """The F5 handler refuses an active run with the busy message.

    実行中の F5 は空パイプライン案内ではなく、二重評価の拒否を表示する。
    """
    win, _model = _window(tmp_path, monkeypatch)
    original = studio.api._pipeline_steps
    entered = threading.Event()
    release = threading.Event()

    def slow_steps(*args, **kwargs):
        generated = original(*args, **kwargs)
        entered.set()
        release.wait(5)
        yield next(generated)

    monkeypatch.setattr(studio.api, "_pipeline_steps", slow_steps)
    try:
        assert win._start_run_async() is not None
        _wait(entered.is_set)
        win._do_run_all_async()                 # the F5/Ctrl+R handler
        assert "A pipeline run is in progress" in win.statusBar().currentMessage()
        assert "nothing to run" not in win.statusBar().currentMessage().lower()
        release.set()
        _wait(lambda: not win._run_controller.running, timeout=10)
    finally:
        release.set()
        _close(win)


def test_dirty_program_is_not_applied_by_f5_during_user_run(tmp_path, monkeypatch):
    """F5 during a user-owned run leaves edits dirty and starts no second evaluation.

    利用者の worker 中の F5 は Apply を始めず、未適用編集と評価一本性を保つ。
    """
    win, _model = _window(tmp_path, monkeypatch)
    original = studio.api._pipeline_steps
    entered = threading.Event()
    release = threading.Event()
    active = 0
    max_active = 0
    lock = threading.Lock()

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
        assert win._start_run_async() is not None
        _wait(entered.is_set)
        before = win._run_controller.generation
        win._program["edit"].setPlainText("gaussian (0.41, 0.43)\n")
        assert win._state["code_dirty"] is True
        win._do_run_all_async()
        assert win._state["code_dirty"] is True
        assert win._run_controller.generation == before
        assert max_active == 1
        release.set()
        _wait(lambda: not win._run_controller.running, timeout=10)
    finally:
        release.set()
        _close(win)
