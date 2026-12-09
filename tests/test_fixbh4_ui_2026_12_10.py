"""FIXBH4 live-dialog language regression / 遅延ダイアログの言語切替回帰試験。"""
from __future__ import annotations

import numpy as np
import pytest

import studio


def _app():
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    return QtWidgets, QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _button(dialog, text):
    from PySide6 import QtWidgets
    return next(button for button in dialog.findChildren(QtWidgets.QPushButton)
                if button.text() == text)


def test_six_transient_dialogs_switch_english_japanese_english_and_unregister():
    QtWidgets, app = _app()
    model = studio.PipelineModel(np.zeros((12, 12), dtype=float))
    model.stages = [["gaussian", 0.25, 0.5]]
    win, _ = studio.build_window(model)
    win._apply_language("en")
    baseline = (len(win._tt_en), len(win._label_en), len(win._label_shown))
    dialogs = []
    try:
        win._run_problem_action("open_log", {}, {"raw": "valid log"})
        dialogs.append(win._last_error_log_dialog)
        win._actions["export"].setEnabled(True)
        win._actions["export"].trigger()
        dialogs.append(win._export_dlg)
        win._actions["verify_exported"].trigger()
        dialogs.append(win._roundtrip_dlg)
        win._show_batch_dialog()
        dialogs.append(win._batch_dlg)
        dialogs.append(win._show_drop_formats())
        dialogs.append(win._open_ledger_runner())
        app.processEvents()

        assert [dialog.windowTitle() for dialog in dialogs] == [
            "Detailed log", "Export", "Verify exported Python",
            "Apply this pipeline to a folder", "Files you can open", "Run a ledger op",
        ]
        assert _button(dialogs[1], "Copy") and _button(dialogs[1], "Save .py…")
        assert _button(dialogs[2], "Compare")
        assert _button(dialogs[3], "Run batch")
        assert _button(dialogs[5], "Run")

        win._apply_language("ja")
        app.processEvents()
        assert [dialog.windowTitle() for dialog in dialogs] == [
            "詳細ログ", "書き出し", "エクスポートしたPythonを検証",
            "この処理手順をフォルダーへ適用", "開けるファイル", "台帳の op を実行",
        ]
        assert _button(dialogs[1], "コピー") and _button(dialogs[1], ".py を保存…")
        assert _button(dialogs[2], "比べる")
        assert _button(dialogs[3], "一括実行")
        assert _button(dialogs[5], "実行")

        win._apply_language("en")
        app.processEvents()
        assert [dialog.windowTitle() for dialog in dialogs] == [
            "Detailed log", "Export", "Verify exported Python",
            "Apply this pipeline to a folder", "Files you can open", "Run a ledger op",
        ]
        assert _button(dialogs[1], "Copy") and _button(dialogs[1], "Save .py…")
        assert _button(dialogs[2], "Compare")
        assert _button(dialogs[3], "Run batch")
        assert _button(dialogs[5], "Run")

        for dialog in dialogs:
            dialog.close()
        app.processEvents()
        app.sendPostedEvents(None, 0)
        app.processEvents()
        assert win._last_error_log_dialog is None
        assert win._export_dlg is None
        assert win._roundtrip_dlg is None
        assert win._batch_dlg is None
        assert win._last_formats_help is None
        assert win._last_ledger_runner is None
        assert (len(win._tt_en), len(win._label_en), len(win._label_shown)) == baseline
    finally:
        for dialog in dialogs:
            try:
                dialog.close()
            except RuntimeError:
                pass
        win.quiesce()
        win.close_guard = None
        win.close()
        win.deleteLater()
        app.processEvents()
