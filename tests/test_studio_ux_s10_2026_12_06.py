"""UX-S10 regression checks for Studio's figures, save feedback, and i18n.
Studio の Figures・保存通知・i18n に対する UX-S10 回帰検査。
"""

import json
import os
import re

import pytest

import studio_batch


_CJK = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")


def _app(monkeypatch, tmp_path):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "studio.ini"))
    from PySide6 import QtWidgets

    import studio

    # another test in the same process may leave its language behind; these tests read English labels
    monkeypatch.setitem(studio._UI_LANG, "code", "en")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _figure_dir(tmp_path):
    from PySide6 import QtGui

    image = QtGui.QImage(8, 6, QtGui.QImage.Format_RGB32)
    image.fill(QtGui.QColor("white"))
    image.save(str(tmp_path / "a.png"))
    (tmp_path / "data.tsv").write_text("x\t1\n", encoding="utf-8")
    (tmp_path / "data.csv").write_text("x,1\n", encoding="utf-8")
    (tmp_path / "figures.json").write_text(json.dumps([{
        "name": "example",
        "caption": "caption",
        "file": "a.png",
        "tsv": "data.tsv",
        "csv": "data.csv",
    }]), encoding="utf-8")


def _all_text(root, QtWidgets, QtGui):
    values = [root.windowTitle()]
    for w in root.findChildren(QtWidgets.QWidget):
        if not (w.property("muted") or w.property("hint")):
            values.append(getattr(w, "text", lambda: "")())
        values.append(w.toolTip())
        if hasattr(w, "placeholderText"):
            values.append(w.placeholderText())
        if isinstance(w, QtWidgets.QTabWidget):
            values.extend(w.tabText(i) for i in range(w.count()))
    return [v for v in values if v]


def _close_windows(win, dialogs):
    for dlg in dialogs:
        if dlg is not None:
            dlg.close()
    win.close_guard = lambda: True
    win.quiesce()
    win.close()


def test_figures_save_reports_failure_and_success(monkeypatch, tmp_path):
    pytest.importorskip("PySide6")
    from PySide6 import QtCore, QtGui, QtWidgets

    _app(monkeypatch, tmp_path)
    _figure_dir(tmp_path)
    area, show = __import__("studio")._figures_tab(
        QtWidgets, QtCore, QtGui,
        error_hook=lambda parent, title, message: QtWidgets.QMessageBox.warning(
            parent, title, message),
    )
    status = QtWidgets.QLabel()
    area._save_status = status
    assert show(str(tmp_path)) == 1

    selected = [str(tmp_path / "saved.png")]
    warnings = []
    monkeypatch.setattr(
        QtWidgets.QFileDialog, "getSaveFileName",
        staticmethod(lambda *args: (selected[0], "PNG (*.png)")))
    monkeypatch.setattr(
        QtWidgets.QMessageBox, "warning",
        staticmethod(lambda parent, title, message: warnings.append((title, message))))
    save_png = next(b for b in area.findChildren(QtWidgets.QPushButton) if b.text() == "Save PNG…")
    save_png.click()
    assert (tmp_path / "saved.png").exists()
    assert status.text() == "saved saved.png"

    selected[0] = str(tmp_path / "missing" / "out.png")
    save_png.click()
    assert len(warnings) == 1
    assert warnings[0][0] == "Could not save"
    assert warnings[0][1].startswith(selected[0] + "\n\n")

    import builtins
    original_open = builtins.open
    tsv = str(tmp_path / "data.tsv")

    def denied_open(path, *args, **kwargs):
        if os.fspath(path) == tsv:
            raise OSError("permission denied")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", denied_open)
    excel = next(b for b in area.findChildren(QtWidgets.QPushButton) if b.text() == "Copy for Excel")
    excel.click()
    assert len(warnings) == 2
    assert warnings[1][0] == "Could not copy"
    assert warnings[1][1].startswith(tsv + "\n\n")


def test_batch_summary_keeps_the_1_2_4_default(tmp_path):
    input_dir = tmp_path / "input"
    input_dir.mkdir()
    source = input_dir / "input.png"
    source.write_bytes(b"not an image, only a plan fixture")
    plan = studio_batch.BatchPlan([source], tmp_path / "results", "skip", folder=input_dir)
    assert plan.summary() == "Batch: 1 image(s), output folder results/, same-name policy: do not overwrite"


def test_lazy_studio_windows_use_one_language(monkeypatch, tmp_path):
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets, QtGui
    import studio

    _app(monkeypatch, tmp_path)
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(32)))
    win._actions["samples"].trigger()
    win._act_3d_ops.trigger()
    win._act_3d_examples.trigger()
    win._act_2d_examples.trigger()
    win._act_pyedit.trigger()
    viewer = win._show_image_viewer()
    dialogs = [win._samples_dlg, win._ops3d_dlg, win._ex3d_dlg,
               win._ex2d_dlg, win._pyedit_dlg, viewer]
    assert len(dialogs) == 6
    assert all(d is not None for d in dialogs)
    dialog_texts = [_all_text(dlg, QtWidgets, QtGui) for dlg in dialogs]
    assert len(dialog_texts) == 6
    assert all(dialog_texts)
    assert not any(_CJK.search(value) for values in dialog_texts for value in values)
    assert win._ex2d_dlg.findChildren(QtWidgets.QLineEdit)[0].placeholderText().startswith("filter by")
    _close_windows(win, dialogs)

    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(32)))
    win._apply_language("ja")
    win._actions["samples"].trigger()
    win._act_3d_ops.trigger()
    win._act_3d_examples.trigger()
    win._act_2d_examples.trigger()
    win._act_pyedit.trigger()
    viewer = win._show_image_viewer()
    dialogs = [win._samples_dlg, win._ops3d_dlg, win._ex3d_dlg,
               win._ex2d_dlg, win._pyedit_dlg, viewer]
    assert len(dialogs) == 6
    assert all(d is not None for d in dialogs)
    assert win._ex2d_dlg.findChildren(QtWidgets.QLineEdit)[0].placeholderText() == studio.tr(
        "filter by name / task / data…")
    editor_outputs = [w.placeholderText() for w in win._pyedit_dlg.findChildren(QtWidgets.QPlainTextEdit)
                      if w.placeholderText()]
    assert editor_outputs == [studio.tr(
        "Run (F5) executes the CURRENT tab with the repo on PYTHONPATH; output streams here")]
    assert viewer.findChildren(QtWidgets.QPushButton)[0].text() == studio.tr("Fit (F)")
    dialog_texts = [_all_text(dlg, QtWidgets, QtGui) for dlg in dialogs]
    assert len(dialog_texts) == 6
    assert all(dialog_texts)
    assert any(_CJK.search(value) for values in dialog_texts for value in values)
    win._apply_language("en")
    _close_windows(win, dialogs)
