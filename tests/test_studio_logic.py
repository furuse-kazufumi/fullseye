"""Regression tests for the 2026-09-02 Studio logic review (findings F1-F11).

Drives ``build_window()`` offscreen with QSettings redirected to a temp dir and the
modal hooks stubbed, the same harness the reviewer's reproducers used."""
import json
import math
import os
import threading
import time

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import api
import studio


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    from PySide6 import QtWidgets
    import os
    # ★旧 setDefaultFormat 方式は Studio の QSettings(org, app) に効かなかった。
    # 本体の入口 studio._settings() を ini に向ける(session 全体)。
    os.environ["FULLSEYE_STUDIO_SETTINGS"] = str(tmp_path_factory.mktemp("qsettings") / "studio.ini")
    a = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    studio.ERROR_HOOK = lambda *a: None
    studio.CONFIRM_HOOK = lambda *a: True
    return a


@pytest.fixture
def win(app):
    w, model = studio.build_window()
    w.show()
    model.set_image(studio.demo_image(64))
    yield w, model
    w._knob_timer.stop()
    w.close()
    app.processEvents()
    assert not w._run_controller.threads
    assert not w._run_controller.finish_bridges


def _apply(win, text):
    ed = win._program["edit"]
    ed.setPlainText(text)
    win._program["apply"]()


def _status(win):
    return win._program["status"]().text()


# ----------------------------------------------------------------- F1 tuples
def test_f1_knob_after_apply_program_edits_model(app, win):
    w, model = win
    _apply(w, "gaussian (0.5, 0.5)\notsu (0.5, 0.5)")
    assert all(isinstance(s, list) for s in model.stages)
    w._step_to(1)
    w._state["dirty"] = False
    sa, _sb = w._knob_sliders
    sa.setValue(90)
    app.processEvents()
    assert model.stages[1][1] == pytest.approx(0.9)
    assert w._state["dirty"] is True


def test_f1_model_normalises_every_loader_to_lists():
    m = studio.PipelineModel(studio.demo_image(32))
    m.stages = [("gaussian", 0.4, 0.5), ("otsu", "0.5", 1)]
    assert m.stages == [["gaussian", 0.4, 0.5], ["otsu", 0.5, 1.0]]
    m.set_knobs(0, a=0.7)                                # no TypeError on a tuple
    assert m.stages[0] == ["gaussian", 0.7, 0.5]


# ----------------------------------------------------------------- F2 line map
def test_f2_breakpoint_and_cursor_use_editor_lines_with_directives(app, win):
    w, model = win
    prog = ("set_system ('thread_num', 0)\ndev_set_color ('cyan')\n"
            "gaussian (0.4, 0.5)\notsu (0.5, 0.5)\ninvert (0.5, 0.5)\n")
    _apply(w, prog)
    ed = w._program["edit"]
    lines = ed.toPlainText().splitlines()
    gauss_line = next(i + 1 for i, l in enumerate(lines) if l.startswith("gaussian"))
    ed.breakpoints = {gauss_line}                         # gutter click on 'gaussian'
    w._program["run"](True)
    app.processEvents()
    assert ed._exec_line == gauss_line
    assert w._stage_list.currentRow() == 0
    assert set(ed.timings) == {gauss_line}                # timings on op lines only
    assert "breakpoint" in _status(w)
    # Continue resumes at the next op line and the cursor lands on an op line
    ed.breakpoints.clear()
    w._program["continue"]()
    assert ed._exec_line == gauss_line + 2
    assert lines[ed._exec_line - 1].startswith("invert")
    # Step from the start lands on the first op line, not on a directive line
    ed.clear_exec()
    w._program["step"]()
    assert ed._exec_line == gauss_line


def test_f2_parser_reports_source_line_per_stage():
    st, errs, lines = studio.parse_hdev_program_lines(
        "* c\ndev_update_off ()\nfor 2\n gaussian 0.5 0.5\nendfor\notsu 0.5 0.5", ["gaussian", "otsu"])
    assert not errs
    assert [s[0] for s in st] == ["gaussian", "gaussian", "otsu"]
    assert lines == [4, 4, 6]


def test_f2_capped_stage_setter_keeps_unrolled_source_line_map(app, win):
    """上限付き setter を通しても Apply の worker は Program 行を消さない。

    The capped normalising setter must not let Apply's worker erase Program lines.
    """
    w, model = win
    prog = ("dev_set_color ('cyan')\nfor 2\n"
            "gaussian (0.4, 0.5)\nendfor\notsu (0.5, 0.5)\n")
    _apply(w, prog)
    # 上限用の generator 経路は段のリストを作り直すが、Apply 所有のソース行マップは残す。
    # The cap's generator route rebuilds the stage list while Apply's source-line map remains.
    model.stages = (tuple(stage) for stage in model.stages)
    app.processEvents()
    ed = w._program["edit"]
    assert ed.toPlainText().splitlines() == prog.splitlines()
    assert w._state["stage_lines"] == [3, 3, 5]
    ed.breakpoints = {3}
    w._program["run"](True)
    app.processEvents()
    assert ed._exec_line == 3 and w._stage_list.currentRow() == 0


def test_f2_quiesce_keeps_ownership_on_timeout_then_retires_the_apply_worker(app, win, monkeypatch):
    """閉じる時は、停止できない段の QThread を捨てず、停止後に GUI 側で片付ける。

    Closing must retain a worker that exceeds its bounded wait, then retire it on
    the GUI thread as soon as its current non-interruptible stage returns.
    """
    w, _model = win
    entered, release = threading.Event(), threading.Event()

    def held(value, _stages, **_kwargs):
        entered.set()
        assert release.wait(5), "test worker was not released"
        return value

    monkeypatch.setattr(studio.api, "run_pipeline", held)
    _apply(w, "gaussian (0.5, 0.5)")
    deadline = time.monotonic() + 5.0
    while not entered.is_set() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.005)
    assert entered.is_set(), "Apply worker did not start"
    try:
        assert w.quiesce(timeout_ms=1) is False
        assert w._run_controller.threads
        assert w._run_controller.finish_bridges
    finally:
        release.set()
    assert w.quiesce(timeout_ms=5000) is True
    assert not w._run_controller.threads
    assert not w._run_controller.finish_bridges


# ----------------------------------------------------------------- F3 knobs
def test_f3_slider_b_leaves_knob_a_untouched(app, win):
    w, model = win
    model.stages = [["gaussian", 0.29, 0.57]]
    w._step_to(0)
    sa, sb = w._knob_sliders
    ra = w._knob_rows[0]
    assert sa.value() == ra.knob_to_pos(0.29) == 78       # σ = 0.3 + 2.7·0.29 -> position 78 (step 0.01)
    assert ra.pos_to_knob(sa.value()) == pytest.approx(0.29, abs=0.002)   # round, not truncate
    sb.setValue(60)
    app.processEvents()
    assert model.stages[0][1] == 0.29
    assert model.stages[0][2] == pytest.approx(0.60)


def test_f3_spin_a_leaves_precise_b_untouched(app, win):
    from PySide6 import QtWidgets
    w, model = win
    model.stages = [["gaussian", 0.5, 0.12345]]
    w._step_to(0)
    spa = [s for s in w.findChildren(QtWidgets.QDoubleSpinBox)
           if s.decimals() == 3 and s.maximum() == 1.0][0]
    spa.setValue(0.6)
    app.processEvents()
    assert model.stages[0] == ["gaussian", 0.6, 0.12345]


# ----------------------------------------------------------------- F4 raising stage
def _raising_pair():
    img = studio.demo_image(64)
    for c in [o.name for o in api._ops.REGISTRY if o.out_sort == "contour"][:12]:
        try:
            api.run_pipeline(img, [(c, .5, .5)])              # stage 1 itself must work
        except Exception:
            continue
        for second in ("gaussian", "otsu", "invert"):
            try:
                api.run_pipeline(img, [(c, .5, .5), (second, .5, .5)])
            except Exception:
                return c, second                              # stage 2 is the one that raises
    pytest.skip("no raising stage pair in this registry")


def test_f4_run_reports_failing_stage_and_stops_there(app, win):
    w, model = win
    c, second = _raising_pair()
    _apply(w, "%s (0.5, 0.5)\n%s (0.5, 0.5)\ninvert (0.5, 0.5)" % (c, second))
    ed = w._program["edit"]
    w._program["run"](True)
    app.processEvents()
    st = _status(w)
    assert st.startswith("✕") and second in st and "line 2" in st
    assert ed._exec_line == 2                             # cursor stops at the failing line
    assert 3 not in ed.timings                            # nothing past it was "run"
    pl = w._problems_list
    probs = [pl.item(i).text() for i in range(pl.count())]
    assert any(second in p and "✕" in p for p in probs)
    # Step also names the failure instead of silently threading the stale value
    ed.clear_exec()
    w._program["step"](); w._program["step"]()
    assert _status(w).startswith("✕") and second in _status(w)


# ----------------------------------------------------------------- F5 aliases
def test_f5_alias_loaded_from_json_is_canonical_and_runs(app, win):
    w, model = win
    al = [(o.name, o.halcon) for o in api._ops.REGISTRY if o.halcon and o.halcon != o.name]
    name, alias = al[0]
    model.load_dict({"stages": [[alias, 0.5, 0.5]]})
    assert model.stages[0][0] == name                     # canonical name stored
    txt = w._program["text"]()
    assert name in txt
    _stages, errs = w._program["parse"](txt)
    assert not errs
    _apply(w, txt)
    w._program["run"](True)
    assert w._program["edit"]._exec_line == 1 and _status(w).startswith("ran 1")
    m = studio.PipelineModel()
    assert m.add_stage(alias) == 0 and m.stages[0][0] == name


# ----------------------------------------------------------------- F6 knob range
def test_f6_validator_rejects_out_of_range_and_non_finite():
    for bad in (1.5, -0.1, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            studio.validate_pipeline_dict({"stages": [["gaussian", bad, 0.5]]})
        with pytest.raises(ValueError):
            studio.validate_pipeline_dict({"stages": [["gaussian", 0.5, bad]]})


def test_f6_full_precision_round_trip(app, win):
    w, model = win
    model.load_dict({"stages": [["gaussian", 0.12345, 0.5]]})
    txt = w._program["text"]()
    assert "0.12345" in txt
    st, errs = w._program["parse"](txt)
    assert not errs and st[0][1] == 0.12345
    assert "0.12345" in model.export_python()


# ----------------------------------------------------------------- F7 directive errors
def test_f7_bad_set_system_is_reported(app, win):
    w, model = win
    n0 = len(w._state["errors"])
    _apply(w, "set_system ('bogus_param', 1)\ngaussian (0.5, 0.5)")
    errs = w._state["errors"][n0:]
    assert errs and any("bogus_param" in t for _, t in errs)
    assert [s[0] for s in model.stages] == ["gaussian"]   # the pipeline itself still applied


# ----------------------------------------------------------------- F8 undo during debounce
def test_f8_undo_inside_knob_debounce_keeps_history_consistent(app, win, monkeypatch):
    w, model = win
    _apply(w, "gaussian (0.5, 0.5)")
    w._step_to(0)
    sa, _sb = w._knob_sliders
    undo0 = len(w._undo_stack)
    # ★2026-11-30: この試験は「つまみを動かし、確定を待つタイマーが切れる前に Undo する」場面を作る。待ち時間は
    # 160 ms(studio.KNOB_DEBOUNCE_MS)。遅い機械では、つまみを動かした中の描画と processEvents の間に 160 ms が過ぎて
    # タイマーが先に切れる。すると変更が Undo の山に確定してから Undo することになり、山は undo0 - 1 でなく undo0 に戻る。
    # master の全量の CI で 2 回続けて赤になった(py3.12 と py3.14 の片 3、``assert 1 == (1 - 1)``)。手元でも
    # つまみを動かした後に 0.3 秒待たせると同じ形で落ちる。本体の誤りではなく、試験が場面を作り損ねていた。
    # この試験の間だけ待ち時間を十分に長くして、Undo の直前にタイマーが動いていること(= 試験したい場面)を確かめる。
    monkeypatch.setattr(studio, "KNOB_DEBOUNCE_MS", 600_000)
    sa.setValue(80); app.processEvents()                  # drag tick, timer pending
    assert w._knob_timer.isActive(), "Undo の前にタイマーが切れている(確定待ちの間の Undo になっていない)"
    w._undo()                                             # Ctrl+Z within the debounce
    assert len(w._redo_stack) == 1
    assert not w._knob_timer.isActive()
    w._knob_timer.timeout.emit(); app.processEvents()     # a late tail must be a no-op
    assert len(w._redo_stack) == 1
    assert len(w._undo_stack) == undo0 - 1


# ----------------------------------------------------------------- F9 '#' in quotes
def test_f9_hash_inside_quoted_directive_is_not_a_comment():
    d = studio.extract_dev_directives("dev_disp_text ('#1 coin', 14, 14)  # trailing")
    assert d == [("dev_disp_text", ["#1 coin", 14.0, 14.0])]
    assert studio._hdev_strip_comment("gaussian (0.5, 0.5) # note") == "gaussian (0.5, 0.5)"


# ----------------------------------------------------------------- F10 save raw
def test_f10_save_result_writes_pipeline_output_not_the_view(app, win, tmp_path, monkeypatch):
    from PySide6 import QtWidgets
    import imgio
    w, model = win
    _apply(w, "otsu (0.5, 0.5)")
    w._set_display_mode("region overlay")
    # Apply の描画が終わってから確認する。 / Inspect the view after the Apply worker finishes.
    deadline = time.monotonic() + 5
    while w._run_controller.running and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(.01)
    assert not w._run_controller.running
    st = w._state
    assert st["result"].shape != st["raw"].shape          # the view is RGB, the output 2-D
    out = tmp_path / "r.png"
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(out), "")))
    w._actions["save_result"].trigger()
    saved = imgio.load(str(out))
    assert saved.shape == st["raw"].shape
    view = tmp_path / "v.png"
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(view), "")))
    w._actions["save_view"].trigger()
    assert imgio.load(str(view), color=True).ndim == 3


# ----------------------------------------------------------------- F11 save_pipe
def test_f11_save_pipe_is_atomic_and_persists_directives(app, win, tmp_path, monkeypatch):
    from PySide6 import QtWidgets
    w, model = win
    _apply(w, "dev_set_color ('cyan')\nset_system ('thread_num', 0)\ngaussian (0.5, 0.5)")
    out = tmp_path / "p.json"
    out.write_text("OLD", encoding="utf-8")
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(out), "")))
    import builtins
    real_open = builtins.open

    def failing_open(path, *a, **k):
        if str(path) == str(out):                           # the final path is never opened
            raise AssertionError("save must write a temp file, then os.replace")
        return real_open(path, *a, **k)
    monkeypatch.setattr(builtins, "open", failing_open)
    w._actions["save_pipeline"].trigger()
    monkeypatch.setattr(builtins, "open", real_open)
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["directives"] == ["dev_set_color ('cyan')", "set_system ('thread_num', 0)"]
    assert not [f for f in os.listdir(tmp_path) if f != "p.json"]   # no temp file left
    # reload into a fresh window: the editor shows exactly the saved program
    _apply(w, "dev_update_off ()\notsu (0.5, 0.5)")
    w._open_pipe_path(str(out))
    txt = w._program["edit"].toPlainText()
    assert "dev_set_color" in txt and "dev_update_off" not in txt and "gaussian" in txt
    # an old file without the key still loads; a malformed key is rejected
    m = studio.PipelineModel()
    m.load_dict({"stages": [["gaussian", 0.5, 0.5]]})
    assert m.directives == []
    with pytest.raises(ValueError):
        m.load_dict({"stages": [["gaussian", 0.5, 0.5]], "directives": "dev_set_color ('cyan')"})
    with pytest.raises(ValueError):
        m.load_dict({"stages": [["gaussian", 0.5, 0.5]], "directives": ["gaussian (0.5, 0.5)"]})


def test_f11_opening_json_without_directives_clears_stale_editor_lines(app, win, tmp_path):
    w, model = win
    _apply(w, "dev_set_color ('cyan')\ngaussian (0.5, 0.5)")
    pj = tmp_path / "other.json"
    pj.write_text(json.dumps({"fullseye_pipeline": 1, "stages": [["otsu", 0.5, 0.5]]}), encoding="utf-8")
    w.drop_handler([str(pj)]); app.processEvents()
    assert "dev_set_color" not in w._program["edit"].toPlainText()
    assert "directives" not in model.to_dict()             # old-shape file stays old-shape


# ----------------------------------------------------------------- except census
def test_example_preview_shows_read_error():
    class _EX:
        @staticmethod
        def code(i):
            raise OSError("boom")
    txt = studio._example_code_or_error(_EX, "ex1")
    assert "boom" in txt and "ex1" in txt


def test_atomic_write_keeps_old_file_on_failure(tmp_path, monkeypatch):
    p = tmp_path / "pipe.json"
    p.write_text("OLD", encoding="utf-8")
    studio._atomic_write_text(str(p), "NEW")
    assert p.read_text(encoding="utf-8") == "NEW"
    monkeypatch.setattr(os, "replace", lambda *a: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        studio._atomic_write_text(str(p), "NEWER")
    assert p.read_text(encoding="utf-8") == "NEW"
    assert os.listdir(tmp_path) == ["pipe.json"]               # temp file cleaned up
