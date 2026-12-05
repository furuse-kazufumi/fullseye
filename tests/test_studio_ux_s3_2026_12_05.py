"""UX-S3 regressions: file failures, missing saved inputs, arrays, Run status and Problems."""

import ast
import errno
import json
import os

import numpy as np

import studio
import studio_errors


def _app():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _window(tmp_path, monkeypatch, *, stages=()):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "studio.ini"))
    _app()
    model = studio.PipelineModel(np.ones((8, 8)))
    model.stages = [list(stage) for stage in stages]
    win, built = studio.build_window(model=model)
    assert built is model
    win.show(); _app().processEvents()
    return win, model


def _close(win):
    if getattr(win, "_pyedit", None):
        win._pyedit["dlg"].close()
    win.close_guard = lambda: True
    win.quiesce(); win.close(); _app().processEvents()


def test_file_failures_are_classified_with_path_reason_and_next_step(tmp_path):
    existing = tmp_path / "out.json"
    existing.write_text("x", encoding="utf-8")
    cases = [
        (PermissionError(errno.EACCES, "Permission denied", str(existing)), {"save_path": str(existing)}, "permission"),
        (FileNotFoundError(errno.ENOENT, "No such file or directory", str(tmp_path / "missing" / "out.json")),
         {"save_path": str(tmp_path / "missing" / "out.json")}, "destination folder"),
        (OSError(errno.ENOSPC, "No space left on device"), {"save_path": str(existing)}, "disk space"),
        (json.JSONDecodeError("Expecting value", "{", 1), {"open_path": str(existing), "file_kind": "pipeline"}, "pipeline JSON"),
    ]
    for exc, kwargs, reason in cases:
        info = studio_errors.explain_failure(exc, **kwargs)
        assert info["class"] != "generic"
        assert str(kwargs.get("save_path") or kwargs.get("open_path")) .split(os.sep)[-1] in info["cause"]["en"]
        assert reason.lower() in (info["cause"]["en"] + studio_errors.format_failure(info, "en")).lower()
        assert "What you can do next" in studio_errors.format_failure(info, "en")


def test_unreadable_file_wording_uses_file_kind(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("not json", encoding="utf-8")
    for kind, word in (("pipeline", "pipeline"), ("python", "Python file"), ("params", "parameter file"), ("result", "result file")):
        info = studio_errors.explain_failure(ValueError("bad format"), open_path=str(path), file_kind=kind)
        assert info["class"] == "unreadable_file"
        assert word.lower() in info["cause"]["en"].lower()
        assert "not an image" not in info["cause"]["en"].lower()


def test_report_error_file_calls_use_context_not_formatted_path_strings():
    source = open(os.path.join(os.path.dirname(studio.__file__), "studio.py"), encoding="utf-8").read()
    tree = ast.parse(source)
    calls = []
    formatted_path_calls = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name) or node.func.id != "report_error":
            continue
        calls.append(node)
        if len(node.args) >= 2 and isinstance(node.args[1], ast.BinOp) and isinstance(node.args[1].op, ast.Mod):
            text = ast.unparse(node.args[1])
            if "\\n\\n%s" in text:
                formatted_path_calls.append((node.lineno, text))
    contextual = [node for node in calls if any(k.arg in {"open_path", "save_path"} for k in node.keywords)]
    assert len(contextual) >= 11
    assert formatted_path_calls == []


def test_saved_missing_input_names_file_and_disables_read(tmp_path, monkeypatch):
    image = tmp_path / "part.png"
    image.write_bytes(b"saved bytes")
    model = studio.PipelineModel(np.ones((8, 8)))
    model.input_path = str(image)
    pipeline = tmp_path / "pipeline.json"
    pipeline.write_text(json.dumps(model.to_dict()), encoding="utf-8")
    image.unlink()
    win, _ = _window(tmp_path, monkeypatch)
    try:
        win._open_pipe_path(str(pipeline))
        assert win._state["input_pending"]
        assert "part.png" in win._current_view().notice_text()
        assert win._input_confirm["read"]() is False
        assert "part.png" in win._current_view().notice_text()
        assert "Choose another image" in win._current_view().notice_text()
        from PySide6 import QtWidgets
        assert not win.findChild(QtWidgets.QPushButton, "input_confirm_read").isEnabled()
    finally:
        _close(win)


def test_array_drop_reports_colour_and_nonfinite_changes(tmp_path, monkeypatch):
    win, model = _window(tmp_path, monkeypatch)
    try:
        colour = tmp_path / "red.npy"
        np.save(colour, np.dstack([np.ones((4, 4)), np.zeros((4, 4)), np.zeros((4, 4))]))
        win.drop_handler([str(colour)])
        assert model.image.shape == (4, 4)
        assert "colour file" in win.statusBar().currentMessage()
        assert "greyscale" in win.statusBar().currentMessage()
        nan_path = tmp_path / "nan.npy"
        arr = np.ones((4, 4)); arr[1, 1] = np.nan
        np.save(nan_path, arr)
        win.drop_handler([str(nan_path)])
        assert not np.isnan(model.image).any()
        assert "NaN/Inf 1 pixels were set to 0" in win.statusBar().currentMessage()
    finally:
        _close(win)


def test_interpreter_missing_does_not_leave_editor_running(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "studio.ini"))
    _app()
    settings = studio._settings()
    settings.setValue("pyedit/interpreter", str(tmp_path / "gone-python.exe"))
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(16)))
    try:
        win._act_pyedit.trigger()
        win._pyedit["editor"]().setPlainText("print('hi')")
        win._pyedit["run"]()
        status = win._pyedit["status"].text()
        assert "Not run: interpreter not found" in status
        assert "Tools ▸ System settings ▸ Python Editor interpreter" in status
        assert "running…" not in status
    finally:
        _close(win)


def test_problems_clear_and_success_remove_stage_row(tmp_path, monkeypatch):
    win, _model = _window(tmp_path, monkeypatch, stages=(("gaussian", 0.5, 0.5),))
    try:
        win._report_error("Run", RuntimeError("stage failed"), stage_index=0, op_name="gaussian", show_modal=False)
        assert win._state["structured_errors"]
        win._clear_problems()
        assert win._state["structured_errors"] == []
        win._report_error("Run", RuntimeError("stage failed again"), stage_index=0, op_name="gaussian", show_modal=False)
        win._program["run"](False)
        assert not any(info.get("place", {}).get("stage") == 0 for info in win._state["structured_errors"])
    finally:
        _close(win)
