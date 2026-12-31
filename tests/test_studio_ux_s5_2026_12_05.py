"""UX-S5 Studio save/open wording and folder guidance checks.

S5 の保存・開く窓を offscreen で操作し、表示文と既定フォルダを実測する。
The tests exercise the visible Qt controls and the dialog arguments, not just source text.
"""

import ast
from pathlib import Path

import numpy as np

import studio


def _app():
    from PySide6 import QtWidgets

    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _window(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "studio.ini"))
    app = _app()
    win, model = studio.build_window(model=studio.PipelineModel(np.ones((8, 8))))
    win.show()
    app.processEvents()
    return app, win, model


def _close(app, win):
    win.close_guard = lambda: True
    win.quiesce()
    win.close()
    app.processEvents()
    studio._UI_LANG["code"] = "en"


def test_save_button_and_menu_explain_the_file_that_will_be_written(tmp_path, monkeypatch):
    """Ctrl+S and its ▼ menu state the raw/displayed output and extensions.

    Ctrl+S と ▼ メニューが、生の配列・表示画像・拡張子をそれぞれ説明する。
    """
    app, win, _model = _window(tmp_path, monkeypatch)
    try:
        win._apply_language("ja")
        app.processEvents()
        save_action = win._actions["save_result"]
        assert win._save_button.toolTip() == save_action.toolTip()
        assert "処理手順の出力" in win._save_button.toolTip()
        assert "Ctrl+S" in win._save_button.toolTip()
        assert "▼" in win._save_button.toolTip()

        expected = {
            "raw": ("元の数値を保存 (.npy)…", ".npy"),
            "display": ("表示のまま保存 (.png)…", ".png"),
            "both": ("両方を保存…", ".npy"),
        }
        for key, (label, extension) in expected.items():
            action = win._save_output_actions[key]
            assert action.text() == label
            assert not action.isCheckable()
            assert extension in action.toolTip()
            assert action.statusTip() == action.toolTip()
    finally:
        _close(app, win)


def test_image_folder_is_the_default_for_projectless_pipeline_and_result_paths(tmp_path, monkeypatch):
    """An opened image anchors projectless dialog defaults beside itself.

    プロジェクトが無い場合も、開いた画像の隣を pipeline/result の既定位置にする。
    """
    app, win, _model = _window(tmp_path, monkeypatch)
    try:
        image = tmp_path / "sub" / "part.png"
        image.parent.mkdir()
        win._state["image_path"] = str(image)
        assert win._proj_path("pipeline", "pipeline.json") == str(image.parent / "pipeline.json")
        assert win._proj_path("result", "result.png") == str(image.parent / "result.png")
        assert win._proj_path("pipeline") == str(image.parent)
    finally:
        _close(app, win)


def test_japanese_file_dialog_titles_and_image_filter_are_translated(tmp_path, monkeypatch):
    """The five first-use file dialogs use Japanese titles and a translated filter.

    初回に触る画像・結果・表示・pipeline の五つの窓が、日本語の題と画像フィルターを使う。
    """
    from PySide6 import QtWidgets

    app, win, _model = _window(tmp_path, monkeypatch)
    calls = []

    def fake_open(*args, **kwargs):
        calls.append(("open", args[1], args[3] if len(args) > 3 else ""))
        return "", ""

    def fake_save(*args, **kwargs):
        calls.append(("save", args[1], args[3] if len(args) > 3 else ""))
        return "", ""

    try:
        monkeypatch.setattr(QtWidgets.QFileDialog, "getOpenFileName", staticmethod(fake_open))
        monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", staticmethod(fake_save))
        win._state["raw"] = np.ones((8, 8))
        win._state["result"] = np.ones((8, 8))
        win._actions["open_image"].setEnabled(True)
        win._actions["save_result"].setEnabled(True)
        win._actions["save_view"].setEnabled(True)
        win._actions["save_pipeline"].setEnabled(True)
        win._actions["open_pipeline"].setEnabled(True)
        win._apply_language("ja")
        app.processEvents()
        win._buttons["save_pipeline"].setEnabled(True)

        for key in ("open_image", "save_result", "save_view", "save_pipeline", "open_pipeline"):
            action = win._actions[key]
            if key == "save_pipeline":
                win._buttons["save_pipeline"].click()
            else:
                action.trigger()
            app.processEvents()

        assert [(kind, title) for kind, title, _filter in calls] == [
            ("open", "画像を開く"),
            ("save", "結果を保存(処理手順の出力)"),
            ("save", "表示のまま保存"),
            ("save", "処理手順を保存"),
            ("open", "処理手順を開く"),
        ]
        assert calls[0][2].startswith("画像 (")
        assert "Images (" not in calls[0][2]
    finally:
        _close(app, win)


def test_application_studio_file_dialog_titles_are_not_raw_literals():
    """Every application ``studio*.py`` QFileDialog title passes through a helper.

    アプリケーションの studio*.py に、翻訳を通らない QFileDialog の題を残さない。
    """
    calls = []
    raw_titles = []
    root = Path(__file__).resolve().parents[1]
    for path in sorted([*root.glob("studio*.py"), root / "_studio_viewer3d.py"]):   # the 3-D viewer moved there in 1.4.3
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
                continue
            if node.func.attr not in {"getOpenFileName", "getSaveFileName", "getExistingDirectory", "getOpenFileNames"}:
                continue
            assert len(node.args) >= 2, (path, node.lineno)
            calls.append((str(path), node.lineno, node.args[1]))
            if isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, str):
                raw_titles.append((str(path), node.lineno, node.args[1].value))
    assert len(calls) >= 32, len(calls)       # f-strings and concatenated titles count too
    assert raw_titles == []


def test_all_project_path_callers_use_the_single_default_location_helper():
    """The six current Studio file operations route their default through ``_proj_path``.

    現在の六つの保存・開く入口が、共通の既定位置関数を通ることを AST で数える。
    """
    root = Path(__file__).resolve().parents[1]
    tree = ast.parse((root / "studio.py").read_text(encoding="utf-8"))
    calls = []
    for path in sorted(root.glob("studio*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            if isinstance(node.func, ast.Name) and node.func.id == "_proj_path":
                calls.append(node)
                continue
            if (isinstance(node.func, ast.Attribute) and node.func.attr == "get"
                    and isinstance(node.func.value, ast.Attribute)
                    and isinstance(node.func.value.value, ast.Name)
                    and node.func.value.value.id == "self"
                    and isinstance(node.args[0], ast.Constant)
                    and node.args[0].value == "proj_path"):
                calls.append(node)                     # Python mode's ctx.get("proj_path") path
                continue
            if (isinstance(node.func, ast.Subscript)
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "ctx"
                    and isinstance(node.func.slice, ast.Constant)
                    and node.func.slice.value == "proj_path"):
                calls.append(node)                     # also count a direct ctx["proj_path"] call
    assert len(calls) >= 10, len(calls)
