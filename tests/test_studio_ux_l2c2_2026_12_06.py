"""UX-L2c2 translation and diagnostic-boundary checks / 訳と診断区切りの実窓検査。"""

import json
import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import studio


def _app():
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def win(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_NO_SHORTCUTS", "1")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "studio.ini"))
    for name in ("USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA"):
        path = tmp_path / name.lower()
        path.mkdir()
        monkeypatch.setenv(name, str(path))
    assert os.environ["FULLSEYE_STUDIO_SETTINGS"] == str(tmp_path / "studio.ini")
    assert all(os.environ[name] == str(tmp_path / name.lower())
               for name in ("USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA"))
    app = _app()
    model = studio.PipelineModel(np.ones((24, 24)))
    model.stages = [["gaussian", 0.25, 0.5]]
    window, built = studio.build_window(model=model)
    assert built is model
    window.show()
    app.processEvents()
    try:
        yield window
    finally:
        window._apply_language("en")
        window.quiesce()
        window.close_guard = None
        window.close()
        window.deleteLater()
        app.processEvents()


def test_program_rows_have_real_translations_and_matching_fields():
    """Program diagnostics are translated and retain every printf field."""
    path = os.path.join(os.path.dirname(studio.__file__), "studio_assets", "i18n.json")
    with open(path, encoding="utf-8") as handle:
        strings = json.load(handle)["strings"]
    expected = {
        "line %d: argument %s is not a number: %r": {
            "zh": "第 %d 行：参数 %s 不是数字：%r",
            "de": "Zeile %d: Argument %s ist keine Zahl: %r",
            "hi": "पंक्ति %d: आर्ग्यूमेंट %s संख्या नहीं है: %r",
        },
        "line %d: %s takes at most 2 arguments (a, b), got %d%s": {
            "zh": "第 %d 行：%s 最多接受 2 个参数 (a, b)，但收到 %d 个%s",
            "de": "Zeile %d: %s akzeptiert höchstens 2 Argumente (a, b), erhalten: %d%s",
            "hi": "पंक्ति %d: %s अधिकतम 2 आर्ग्यूमेंट (a, b) लेता है, %d मिले%s",
        },
    }
    for key, rows in expected.items():
        for lang, value in rows.items():
            assert strings[key][lang] == value
            assert value != key


@pytest.mark.parametrize("lang, expected", [
    ("en", "✕ line 1: gaussian takes at most 2 arguments (a, b), got 3. Use '.' for decimal points."),
    ("ja", "✕ 行 1: gaussian の引数は最大 2 個 (a, b) です。3 個指定されました。小数点は . で書いてください。"),
    ("zh", "✕ 第 1 行：gaussian 最多接受 2 个参数 (a, b)，但收到 3 个。请用 '.' 表示小数。"),
    ("de", "✕ Zeile 1: gaussian akzeptiert höchstens 2 Argumente (a, b), erhalten: 3. Verwenden Sie '.' als Dezimaltrennzeichen."),
    ("hi", "✕ पंक्ति 1: gaussian अधिकतम 2 आर्ग्यूमेंट (a, b) लेता है, 3 मिले। दशमलव के लिए '.' का उपयोग करें।"),
])
def test_real_program_apply_uses_one_localized_boundary(win, lang, expected):
    """Click the real Apply button and inspect its real status label."""
    from PySide6 import QtCore, QtTest, QtWidgets

    win._apply_language(lang)
    win._program["edit"].setPlainText("gaussian (0.2, 0,3)")
    apply_button = next(button for button in win.findChildren(QtWidgets.QToolButton)
                        if button.accessibleName().startswith("Apply → parse the code"))
    assert apply_button.isEnabled()
    QtTest.QTest.mouseClick(apply_button, QtCore.Qt.LeftButton)
    QtWidgets.QApplication.processEvents()
    status = win._program["status"]().text()
    assert status == expected, status
    separator = {"en": ". ", "de": ". ", "ja": "。", "zh": "。", "hi": "। "}[lang]
    assert status.count(separator) >= 1
    assert separator + separator not in status


@pytest.mark.parametrize("lang, expected", [
    ("zh", ["运行到此处", "从此处运行", "继续（到断点/结束）", "删除阶段"]),
    ("de", ["Bis hier ausführen", "Ab hier ausführen", "Fortsetzen (bis Haltepunkt / Ende)", "Stufe entfernen"]),
    ("hi", ["यहाँ तक चलाएँ", "यहाँ से चलाएँ", "जारी रखें (ब्रेकपॉइंट/अंत तक)", "चरण हटाएँ"]),
])
def test_real_pipeline_context_menu_and_display_combo_are_localized(win, lang, expected):
    """Use the real stage-menu builder and real display combo / 本物の部品を使う。"""
    from PySide6 import QtWidgets

    win._apply_language(lang)
    win._stage_list.setCurrentRow(0)
    seen = [label for label, _callback in win._ctx["pipeline"]()
            if label != "---"]
    assert all(item in seen for item in expected), seen

    combo_texts = [combo.itemText(i) for combo in win.findChildren(QtWidgets.QComboBox)
                   for i in range(combo.count())]
    assert {"zh": "区域叠加", "de": "Regionsüberlagerung", "hi": "क्षेत्र ओवरले"}[lang] in combo_texts
