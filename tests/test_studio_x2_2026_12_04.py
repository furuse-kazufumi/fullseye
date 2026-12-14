"""Regression tests for the twelve Studio X2 fixes.

各テストは、壊れた入力または保存途中の失敗で fail-closed になる契約を確認する。
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import time

import numpy as np
import pytest

import imgio
import studio
import studio_batch
import studio_display
import defs_io
import studio_layout
import studio_params_model as params
import studio_pyedit_values as values
import studio_roundtrip


def test_export_text_keeps_old_file_when_replace_fails(tmp_path, monkeypatch):
    target = tmp_path / "export.py"
    target.write_text("KEEP_ME = True\n", encoding="utf-8")
    real_replace = defs_io.os.replace

    def fail_replace(source, destination):
        if Path(destination).resolve() == target.resolve():
            raise OSError("simulated disk full")
        return real_replace(source, destination)

    monkeypatch.setattr(defs_io.os, "replace", fail_replace)
    with pytest.raises(OSError, match="simulated disk full"):
        studio._atomic_write_text(str(target), "replacement\n")
    assert target.read_text(encoding="utf-8") == "KEEP_ME = True\n"
    assert list(tmp_path.iterdir()) == [target]


def test_batch_image_write_keeps_old_file_when_encoder_fails(tmp_path, monkeypatch):
    input_dir = tmp_path / "in"; input_dir.mkdir()
    output_dir = tmp_path / "out"; output_dir.mkdir()
    source = input_dir / "a.png"; source.write_bytes(b"input")
    target = output_dir / "a.png"; target.write_bytes(b"OLD IMAGE")
    plan = studio_batch.BatchPlan([source], output_dir, "overwrite", folder=input_dir)

    def fail_save(path, _value, *args, **kwargs):
        Path(path).write_bytes(b"PARTIAL")
        raise OSError("simulated disk full")

    monkeypatch.setattr(imgio, "save", fail_save)
    result = studio_batch.run_batch(
        plan, lambda _path: {"final_image": np.zeros((2, 2), np.uint8)},
        should_stop=lambda: False, on_progress=lambda *_: None)
    assert result.statuses[source] == "failed"
    assert target.read_bytes() == b"OLD IMAGE"


def test_batch_summary_keeps_old_file_when_replace_fails(tmp_path, monkeypatch):
    input_dir = tmp_path / "inputs"; input_dir.mkdir()
    source = input_dir / "input.png"; source.write_bytes(b"input")
    output_dir = tmp_path / "out"; output_dir.mkdir()
    summary = output_dir / "summary.csv"; summary.write_bytes(b"OLD SUMMARY\n")
    plan = studio_batch.BatchPlan([source], output_dir, "skip", folder=input_dir,
                                  what_to_save={"final_image": False, "numeric_csv": True})
    real_replace = defs_io.os.replace

    def fail_replace(src, dst):
        if Path(dst).resolve() == summary.resolve():
            raise OSError("simulated disk full")
        return real_replace(src, dst)

    monkeypatch.setattr(defs_io.os, "replace", fail_replace)
    with pytest.raises(OSError, match="simulated disk full"):
        studio_batch.run_batch(plan, lambda _path: {"numeric": {"score": 1}},
                               should_stop=lambda: False, on_progress=lambda *_: None)
    assert summary.read_bytes() == b"OLD SUMMARY\n"


def test_batch_rejects_existing_file_as_output_folder(tmp_path):
    source = tmp_path / "input.png"; source.write_bytes(b"input")
    output = tmp_path / "not-a-folder"; output.write_text("x", encoding="utf-8")
    with pytest.raises(ValueError, match="existing file"):
        studio_batch.BatchPlan([source], output, folder=tmp_path)


def test_display_png_write_keeps_old_file_when_encoder_fails(tmp_path, monkeypatch):
    stem = tmp_path / "shown"
    target = stem.with_suffix(".png"); target.write_bytes(b"OLD DISPLAY")

    def fail_save(path, _value, *args, **kwargs):
        Path(path).write_bytes(b"PARTIAL")
        raise OSError("simulated disk full")

    monkeypatch.setattr(imgio, "save", fail_save)
    with pytest.raises(OSError, match="simulated disk full"):
        studio_display.save_outputs(np.zeros((2, 2), np.uint8),
                                    studio_display.DisplayRange(), stem, "display",
                                    overwrite=True)
    assert target.read_bytes() == b"OLD DISPLAY"


def test_parameter_save_follows_top_level_file_symlink(tmp_path):
    real = tmp_path / "real.json"; real.write_text('{"value": 1}\n', encoding="utf-8")
    link = tmp_path / "opened.json"
    try:
        os.symlink(real, link)
    except (AttributeError, NotImplementedError, OSError) as exc:
        pytest.skip("file symlinks unavailable: %s" % exc)
    model = params.ParamsModel()
    assert model.add_file(link).ok
    assert model.set_value(0, "value", "2").ok
    assert model.save(0).ok
    assert link.is_symlink()
    assert params.read_bundle(real)["value"] == 2


def test_xml_rejects_non_whitespace_text_between_elements(tmp_path):
    path = tmp_path / "broken.xml"
    path.write_text("<params><param name='a'>1</param>JUNK<param name='b'>2</param></params>",
                    encoding="utf-8")
    with pytest.raises(Exception, match="non-whitespace text"):
        params.read_bundle(path)


def test_roundtrip_promotes_uint8_before_measuring_error():
    report = studio_roundtrip.compare_results({0: np.array([0], np.uint8)},
                                              {0: np.array([255], np.uint8)},
                                              atol=0, rtol=0)
    stage = report.stages[0]
    assert not stage.values_ok
    assert stage.max_abs_error == 255.0
    assert stage.max_rel_error == pytest.approx(1.0)


def test_layout_rejects_non_object_and_incomplete_focus_state():
    for text in ("[]", '{"mode":"build","focus_image":true}'):
        with pytest.raises(ValueError):
            studio_layout.from_json(text)
    safe = studio_layout.toggle_focus_image(
        studio_layout.LayoutState(focus_image=True, previous=None))
    assert not safe.focus_image and safe.previous is None


def test_async_watch_restores_environment_after_timeout():
    key = "FULLSEYE_X2_WATCH_LEAK"
    os.environ.pop(key, None)
    evaluator = values.WatchEvaluator({"os": os}, timeout_s=0.03)
    job = evaluator.start("(os.environ.__setitem__('FULLSEYE_X2_WATCH_LEAK', 'leaked'), [i for i in iter(int, 1)])[-1]")
    deadline = time.monotonic() + 2
    while job.poll() is None and time.monotonic() < deadline:
        time.sleep(0.01)
    try:
        assert job.result is not None and job.result.timed_out
        assert os.environ.get(key) is None
    finally:
        os.environ.pop(key, None)


def test_successful_batch_can_be_run_again_from_same_dialog(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    previous_confirm = studio.CONFIRM_HOOK
    studio.CONFIRM_HOOK = lambda *args: True
    # 2 回目は既存の出力の上書きになり、確認の窓(CONFIRM_ACTION_HOOK)が出る。答えないと黙って
    # 取り消され、worker は起きない —— 以前の表明は 1 回目の値でそれを素通りしていた。
    asked = []
    monkeypatch.setattr(studio, "CONFIRM_ACTION_HOOK", lambda *args: (asked.append(args[1:2]), True)[1])
    input_dir = tmp_path / "images"; input_dir.mkdir()
    imgio.save(str(input_dir / "a.png"), np.zeros((2, 2), np.uint8))
    # 2 回目のクリックで worker が本当に起きたかを数える(12/05 巡回 tests_weakness: 1 回目の
    # 完了値 "done" とボタンの有効が残るので、2 回目が何もしなくても表明が通っていた)。
    import studio_batch
    starts = []
    real_run_batch = studio_batch.run_batch
    def counted_run_batch(*args, **kwargs):
        starts.append(1)
        return real_run_batch(*args, **kwargs)
    monkeypatch.setattr(studio_batch, "run_batch", counted_run_batch)
    win, _model = studio.build_window()
    _model.stages = [["gaussian", 0.5, 0.5]]
    win._update_actions()
    try:
        win._show_batch_dialog(); app.processEvents()
        fields = win._batch_dialog_fields
        fields["folder"].setText(str(input_dir)); fields["patterns"].setText("*.png")
        fields["output"].setText(str(tmp_path / "out"))
        deadline = time.monotonic() + 1
        while not fields["execute"].isEnabled() and time.monotonic() < deadline:
            app.processEvents(); time.sleep(0.01)
        fields["execute"].click()
        deadline = time.monotonic() + 3
        while win._run_controller.running and time.monotonic() < deadline:
            app.processEvents(); time.sleep(0.01)
        app.processEvents()
        assert win._run_outcome == "done" and fields["execute"].isEnabled()
        assert len(starts) == 1
        win._run_outcome = None                 # 1 回目の値が残って 2 回目の表明を素通りさせない
        fields["execute"].click()
        deadline = time.monotonic() + 3
        while win._run_controller.running and time.monotonic() < deadline:
            app.processEvents(); time.sleep(0.01)
        app.processEvents()
        assert win._run_outcome == "done" and fields["execute"].isEnabled()
        assert len(starts) == 2, "2 回目のクリックで batch の worker が起きていない"
        assert len(asked) == 1, "上書きの確認は 2 回目の 1 回だけ出るはず"
    finally:
        studio.CONFIRM_HOOK = previous_confirm
        win.close_guard = lambda: True
        win.quiesce(); win.close(); app.processEvents()


def test_csv_mapping_list_is_ignored_and_batch_worker_reenables_button(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    ini = tmp_path / "studio.ini"
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(ini))
    csv_path = tmp_path / "input.csv"
    csv_path.write_text("part,operator,value\nA,gaussian,1.0\n", encoding="utf-8")
    win, _model = studio.build_window()
    _model.stages = [["gaussian", 0.5, 0.5]]
    win._update_actions()
    try:
        dialog = win._open_ledger_runner("msa_gauge_rr")
        signature = studio.csv_header_signature(studio.csv_table(csv_path))
        studio._settings().setValue("input_assign/msa_gauge_rr/" + signature, "[]")
        dialog._load_csv(str(csv_path))

        win._show_batch_dialog()
        app.processEvents()
        fields = win._batch_dialog_fields
        input_dir = tmp_path / "images"; input_dir.mkdir()
        imgio.save(str(input_dir / "a.png"), np.zeros((2, 2), np.uint8))
        fields["folder"].setText(str(input_dir)); fields["patterns"].setText("*.png")
        fields["output"].setText(str(tmp_path / "out"))
        monkeypatch.setattr(studio_batch, "run_batch", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("worker boom")))
        deadline = time.monotonic() + 1
        while not fields["execute"].isEnabled() and time.monotonic() < deadline:
            app.processEvents(); time.sleep(0.01)
        fields["execute"].click()
        deadline = time.monotonic() + 3
        while win._run_controller.running and time.monotonic() < deadline:
            app.processEvents(); time.sleep(0.01)
        app.processEvents()
        assert not win._run_controller.running
        assert fields["execute"].isEnabled()
        assert win._run_outcome == "failed"
    finally:
        win.close_guard = lambda: True
        win.quiesce(); win.close(); app.processEvents()


def test_selected_leading_blank_keeps_editor_error_line(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "studio.ini"))
    from PySide6 import QtGui, QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    win, _model = studio.build_window(start_mode="python")
    try:
        pm = win._pymode; edit = win._program["edit"]
        edit.setPlainText("# python\n\nraise ValueError('selected line')\n")
        start = edit.document().findBlockByNumber(1)
        end = edit.document().findBlockByNumber(2)
        cursor = QtGui.QTextCursor(start)
        cursor.setPosition(end.position() + end.length() - 1, QtGui.QTextCursor.KeepAnchor)
        edit.setTextCursor(cursor)
        assert pm.run_selection()
        deadline = time.monotonic() + 3
        while pm.job is not None and time.monotonic() < deadline:
            app.processEvents(); time.sleep(0.01)
        assert "line 3:" in pm.output.toPlainText()
    finally:
        win.close_guard = lambda: True
        win.quiesce(); win.close(); app.processEvents()
