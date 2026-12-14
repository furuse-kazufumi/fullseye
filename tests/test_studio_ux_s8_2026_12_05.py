"""UX-S8 Studio/i18n regression coverage.

UX-S8 の日本語メニュー・パレット・コンボを、Qt の offscreen 窓で確認する。
These checks keep translated display labels separate from stable internal keys.
"""

import os
import re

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
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "studio.ini"))
    _app()
    model = studio.PipelineModel(np.ones((12, 12)))
    model.stages = [["gaussian", 0.25, 0.5]]
    window, built = studio.build_window(model=model)
    assert built is model
    window.show()
    _app().processEvents()
    try:
        yield window
    finally:
        window._apply_language("en")
        window.quiesce()
        window.close_guard = None
        window.close()
        window.deleteLater()
        _app().processEvents()


def _combo_labels(combo):
    return [combo.itemText(i) for i in range(combo.count())]


def _combo_sources(combo, QtCore):
    return [combo.itemData(i, QtCore.Qt.UserRole + 1) for i in range(combo.count())]


def _expected_labels(sources, lang):
    return [studio.STRINGS_I18N.get(source, {}).get(lang, source) for source in sources]


def _palette_search(win, query):
    from PySide6 import QtCore

    captured = []

    def drive():
        palette = win._palette
        palette["edit"].setText(query)
        _app().processEvents()
        captured.extend(palette["list"].item(i).text() for i in range(palette["list"].count()))
        palette["edit"].window().done(0)

    QtCore.QTimer.singleShot(0, drive)
    win._actions["palette"].trigger()
    return captured


def test_japanese_context_labels_and_action_ampersands(win):
    """Right-click labels use the specified Japanese rows and QAction ampersands stay literal."""
    win._apply_language("ja")
    win._stage_list.setCurrentRow(0)
    stage = [label for label, _ in win._ctx["pipeline"]() if label != "---"]
    assert stage[:3] == ["ここまで実行", "ここから実行", "ブレークポイントまで／最後まで続ける"]
    assert stage[-3:] == ["段を削除", "段を上へ", "段を下へ"]

    variables = win._variables["list"]
    variables.setCurrentRow(0)
    var = [label for label, _ in win._ctx["variables"]() if label != "---"]
    assert var == ["ポップアップで調べる…", "表示 → 今の窓", "表示 → 新しい窓", "調べる(パネル)"]

    assert win._actions["samples"].data() == "Samples && code…"
    source_actions = [a.data() for a in win.findChildren(type(win._actions["samples"]))
                      if isinstance(a.data(), str)]
    assert "Files you can open (drag && drop)…" in source_actions
    assert "Samples && code…" in source_actions
    assert source_actions
    assert not any(re.search(r"(?<!&)&(?!&)", source) for source in source_actions)


def test_japanese_palette_search_uses_english_action_sources(win):
    """Localized palette labels remain searchable by English action names."""
    win._apply_language("ja")
    zoom = _palette_search(win, "zoom")
    save = _palette_search(win, "save")
    assert zoom
    assert any(item == "▸ 拡大" for item in zoom)
    assert save
    assert any("保存" in item for item in save)
    assert win._palette["edit"].placeholderText() == "アクションまたは演算子を入力…  (Enterで実行)"


def test_dynamic_combos_retranslate_without_changing_keys(win):
    """All six dynamic combos relocalize labels while item data stays stable."""
    from PySide6 import QtCore

    combos = [win._strip["which"], win._strip["count"], win._ab_controls["mode"],
              win._ab_controls["difference"], win._display_combo, win._perception["mode"]]
    sources = [_combo_sources(combo, QtCore) for combo in combos]
    for lang in ("en", "ja", "en"):
        win._apply_language(lang)
        for combo, before in zip(combos, sources):
            assert _combo_sources(combo, QtCore) == before
            assert _combo_labels(combo) == _expected_labels(before, lang)

    win._apply_language("ja")
    win._set_display_mode("region overlay")
    _app().processEvents()
    assert win._display_combo.currentData() == "region overlay"
    assert win._display_combo.currentText() == studio.STRINGS_I18N["region overlay"]["ja"]
